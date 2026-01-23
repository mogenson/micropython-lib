"""ctypes for MicroPython unix port.

This is a small compatibility layer implemented on top of MicroPython's
`ffi` (ports/unix/modffi.c) and `uctypes` (extmod/moductypes.c).

It implements a subset of the CPython `ctypes` API sufficient for typical
unix FFI use and for the bundled examples.

Windows support and ctypes.util are intentionally not provided.
"""

import sys

try:
    import ffi
except ImportError:
    raise ImportError("ctypes requires the unix 'ffi' module")

import uctypes


_SIZEOF_VOID_P = 8 if sys.maxsize > 0xFFFF_FFFF else 4


def _read_c_string(addr, max_len=4096):
    if not addr:
        return None
    b = uctypes.bytearray_at(addr, max_len)
    n = 0
    while n < max_len and b[n] != 0:
        n += 1
    return bytes(b[:n])


class CValue:
    def __init__(self, ctype, value=0, _obj=None):
        self._ctype = ctype
        self._obj = _obj  # ffivar
        self._value = value
        self._buf = None  # backing buffer for c_char_p

    @property
    def value(self):
        if self._obj is not None:
            return self._obj.get()
        return self._value

    @value.setter
    def value(self, v):
        if self._obj is not None:
            self._obj.set(v)
        else:
            self._value = v
        self._buf = None

    def _as_parameter_(self):
        # Used by _convert_arg
        if self._ctype is c_char_p:
            v = self._value
            if v is None:
                return None
            if isinstance(v, str):
                v = v.encode()
            if isinstance(v, (bytes, bytearray, memoryview)):
                if isinstance(v, memoryview):
                    v = v.tobytes()
                if isinstance(v, bytearray):
                    v = bytes(v)
                if not v or v[-1] != 0:
                    v = v + b"\x00"
                self._buf = bytearray(v)
                return self._buf
        return self.value


class CType:
    def __init__(self, typecode, size, name=None):
        self._type_ = typecode
        self._sizeof = size
        self.__name__ = name or typecode

    def __call__(self, value=0):
        return CValue(self, value)

    def __mul__(self, length):
        return ArrayType(self, int(length))

    def in_dll(self, lib, name):
        var = lib._mod.var(self._type_, name)
        return CValue(self, 0, _obj=var)


class ArrayType:
    def __init__(self, base_type, length):
        self._type_ = base_type
        self._length_ = int(length)

    @classmethod
    def from_buffer(cls, buf):
        # For unix ffi, passing a buffer object passes a pointer to its data.
        return buf


class _Pointer:
    def __init__(self, addr, base_type):
        self._addr = int(addr) if addr is not None else 0
        self._base_type = base_type

    def __int__(self):
        return self._addr

    def __getitem__(self, idx):
        addr = self._addr + idx * sizeof(self._base_type)
        if self._base_type is c_char:
            b = uctypes.bytearray_at(addr, 1)
            return bytes(b[:1])

        # Generic scalar read.
        t = self._base_type._type_
        u = {
            "b": uctypes.INT8,
            "B": uctypes.UINT8,
            "h": uctypes.INT16,
            "H": uctypes.UINT16,
            "i": uctypes.INT32,
            "I": uctypes.UINT32,
            "l": uctypes.INT64 if _SIZEOF_VOID_P == 8 else uctypes.INT32,
            "L": uctypes.UINT64 if _SIZEOF_VOID_P == 8 else uctypes.UINT32,
            "q": uctypes.INT64,
            "Q": uctypes.UINT64,
        }[t]
        s = uctypes.struct(addr, {"v": u | 0}, uctypes.NATIVE)
        return s.v


class PointerType:
    def __init__(self, base_type):
        self._type_ = "p"
        self._base_type_ = base_type

    def __call__(self, value=0):
        return _Pointer(value, self._base_type_)


def POINTER(base_type):
    return PointerType(base_type)


def sizeof(ctype):
    if isinstance(ctype, CValue):
        ctype = ctype._ctype

    if isinstance(ctype, ArrayType):
        return ctype._length_ * sizeof(ctype._type_)

    if isinstance(ctype, PointerType):
        return _SIZEOF_VOID_P

    if isinstance(ctype, CType):
        if ctype._type_ in ("p", "P", "s", "C"):
            return _SIZEOF_VOID_P
        return ctype._sizeof

    raise NotImplementedError("sizeof for type")


def _ffi_code_from_ctype(t):
    if t is None:
        return "v"
    if hasattr(t, "_is_cfunctype"):
        return "p"
    if isinstance(t, PointerType):
        return "p"
    if isinstance(t, ArrayType):
        return "p"
    if isinstance(t, CType):
        return t._type_
    raise TypeError("unknown arg/restype")


def _convert_arg(arg, argtype):
    # Auto-convert Python objects based on the declared argtype.
    if argtype is c_char_p and not isinstance(arg, CValue):
        return c_char_p(arg)._as_parameter_()

    if isinstance(arg, CValue):
        return arg._as_parameter_()

    if hasattr(arg, "_cb"):
        return arg._cb

    if isinstance(arg, _Pointer):
        return int(arg)

    return arg


class _CFunc:
    def __init__(self, lib, name):
        self._lib = lib
        self.__name__ = name
        self.argtypes = None
        self.restype = c_int
        self._ffifunc = None

    def _ensure_bound(self):
        if self._ffifunc is not None:
            return
        if self.argtypes is None:
            raise ValueError("argtypes must be set")
        rettype_code = _ffi_code_from_ctype(self.restype)
        arg_codes = "".join(_ffi_code_from_ctype(t) for t in self.argtypes)
        self._ffifunc = self._lib._mod.func(rettype_code, self.__name__, arg_codes)

    def __call__(self, *args):
        self._ensure_bound()
        conv = []
        for a, t in zip(args, self.argtypes):
            conv.append(_convert_arg(a, t))

        res = self._ffifunc(*conv)

        # Post-process for c_char_p restype (CPython returns bytes).
        if self.restype is c_char_p:
            return _read_c_string(res)
        return res


class CDLL:
    def __init__(self, name):
        self._mod = ffi.open(name)
        self._funcs = {}

    def __getattr__(self, name):
        f = self._funcs.get(name)
        if f is None:
            f = _CFunc(self, name)
            self._funcs[name] = f
        return f


def CFUNCTYPE(restype, *argtypes):
    class _CFuncType:
        _is_cfunctype = True
        _restype_ = restype
        _argtypes_ = argtypes

        def __init__(self, pyfunc):
            def _wrap(*cargs):
                pyargs = []
                for carg, at in zip(cargs, argtypes):
                    if isinstance(at, PointerType):
                        pyargs.append(_Pointer(carg, at._base_type_))
                    else:
                        pyargs.append(carg)
                r = pyfunc(*pyargs)
                return 0 if r is None else r

            rcode = _ffi_code_from_ctype(restype)
            acodes = "".join(_ffi_code_from_ctype(t) for t in argtypes)
            self._cb = ffi.callback(rcode, _wrap, acodes)

        def __call__(self):
            return self._cb

        def __getattr__(self, name):
            return getattr(self._cb, name)

    return _CFuncType


# ---- standard scalar types used by the examples ----

c_int = CType("i", 4, "c_int")
c_uint = CType("I", 4, "c_uint")

c_long = CType("l", 8 if _SIZEOF_VOID_P == 8 else 4, "c_long")
c_ulong = CType("L", 8 if _SIZEOF_VOID_P == 8 else 4, "c_ulong")

c_size_t = CType("L" if _SIZEOF_VOID_P == 8 else "I", _SIZEOF_VOID_P, "c_size_t")

c_void_p = CType("p", _SIZEOF_VOID_P, "c_void_p")

# Note: MicroPython's ffi doesn't have a dedicated "char" typecode; for our
# purposes (array sizing and pointer indexing) 1 byte is sufficient.
c_char = CType("b", 1, "c_char")

# Passed as pointer; conversion ensures NUL-terminated buffer.
c_char_p = CType("p", _SIZEOF_VOID_P, "c_char_p")


__all__ = [
    "CDLL",
    "CFUNCTYPE",
    "POINTER",
    "sizeof",
    "c_int",
    "c_uint",
    "c_long",
    "c_ulong",
    "c_size_t",
    "c_void_p",
    "c_char",
    "c_char_p",
]
