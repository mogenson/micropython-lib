"""
ctypes - A foreign function library for MicroPython.

This module provides C compatible data types and allows calling functions
in shared libraries. It is implemented using MicroPython's ffi and uctypes
modules.

This implementation aims to be compatible with CPython's ctypes module API
for unix platforms.
"""

import ffi
import uctypes
import sys

# Determine platform-specific sizes
_SIZEOF_PTR = 8 if sys.maxsize > 2**32 else 4
_SIZEOF_LONG = 8 if sys.platform == "darwin" or sys.maxsize > 2**32 else 4
_SIZEOF_SIZE_T = _SIZEOF_PTR


def _get_ffi_type_code(ctype):
    """Get the FFI type code for a ctypes type."""
    if hasattr(ctype, "_ffi_type_code_"):
        return ctype._ffi_type_code_
    if hasattr(ctype, "_base_") and hasattr(ctype._base_, "_ffi_type_code_"):
        return ctype._base_._ffi_type_code_
    if isinstance(ctype, type) and hasattr(ctype, "_ffi_type_code_"):
        return ctype._ffi_type_code_
    # Pointer types
    if isinstance(ctype, type) and issubclass(ctype, _Pointer):
        return "p"
    if isinstance(ctype, _CFuncPtrType):
        return "p"
    if isinstance(ctype, type) and issubclass(ctype, Array):
        return "p"
    raise TypeError("Cannot determine FFI type code for %s" % ctype)


class _CData:
    """Base class for all ctypes data types."""

    _value_ = None

    @classmethod
    def from_buffer(cls, source, offset=0):
        """Create a ctypes instance from a buffer object (shares memory)."""
        if not hasattr(source, "__len__"):
            raise TypeError("expected a buffer object")
        addr = uctypes.addressof(source) + offset
        instance = object.__new__(cls)
        instance._buffer_ = source
        instance._addr_ = addr
        instance._offset_ = offset
        return instance

    @classmethod
    def from_buffer_copy(cls, source, offset=0):
        """Create a ctypes instance from a buffer object (copies memory)."""
        if hasattr(cls, "_length_"):
            size = cls._length_ * sizeof(cls._type_)
        else:
            size = sizeof(cls)
        data = bytearray(source[offset : offset + size])
        return cls.from_buffer(data, 0)


class _SimpleCData(_CData):
    """Base class for simple C data types."""

    _ffi_type_code_ = "i"
    _size_ = 4

    def __init__(self, value=0):
        self._buffer_ = bytearray(self._size_)
        self._addr_ = uctypes.addressof(self._buffer_)
        self._offset_ = 0
        self.value = value

    @classmethod
    def in_dll(cls, dll, name):
        """Access a symbol in a shared library as this type.

        Returns an instance that accesses the library's symbol.
        """
        ffi_var = dll._handle_.var(cls._ffi_type_code_, name)
        instance = object.__new__(cls)
        instance._buffer_ = None
        instance._addr_ = None
        instance._offset_ = 0
        instance._ffi_var_ = ffi_var
        return instance

    @property
    def value(self):
        # If this instance wraps an ffi var (from in_dll), use its get method
        if hasattr(self, "_ffi_var_") and self._ffi_var_ is not None:
            return self._ffi_var_.get()
        code = self._ffi_type_code_
        if code == "b":
            v = uctypes.bytearray_at(self._addr_, 1)[0]
            return v if v < 128 else v - 256
        elif code == "B":
            return uctypes.bytearray_at(self._addr_, 1)[0]
        elif code == "h":
            desc = {"v": 0 | uctypes.INT16}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code == "H":
            desc = {"v": 0 | uctypes.UINT16}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code == "i":
            desc = {"v": 0 | uctypes.INT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code == "I":
            desc = {"v": 0 | uctypes.UINT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code == "l":
            if _SIZEOF_LONG == 8:
                desc = {"v": 0 | uctypes.INT64}
            else:
                desc = {"v": 0 | uctypes.INT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code == "L":
            if _SIZEOF_LONG == 8:
                desc = {"v": 0 | uctypes.UINT64}
            else:
                desc = {"v": 0 | uctypes.UINT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code == "q":
            desc = {"v": 0 | uctypes.INT64}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code == "Q":
            desc = {"v": 0 | uctypes.UINT64}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code == "f":
            desc = {"v": 0 | uctypes.FLOAT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code == "d":
            desc = {"v": 0 | uctypes.FLOAT64}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        elif code in ("p", "P"):
            if _SIZEOF_PTR == 8:
                desc = {"v": 0 | uctypes.UINT64}
            else:
                desc = {"v": 0 | uctypes.UINT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            return s.v
        return 0

    @value.setter
    def value(self, val):
        # If this instance wraps an ffi var (from in_dll), use its set method
        if hasattr(self, "_ffi_var_") and self._ffi_var_ is not None:
            self._ffi_var_.set(val)
            return
        code = self._ffi_type_code_
        if code in ("b", "B"):
            uctypes.bytearray_at(self._addr_, 1)[0] = val & 0xFF
        elif code == "h":
            desc = {"v": 0 | uctypes.INT16}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code == "H":
            desc = {"v": 0 | uctypes.UINT16}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code == "i":
            desc = {"v": 0 | uctypes.INT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code == "I":
            desc = {"v": 0 | uctypes.UINT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code == "l":
            if _SIZEOF_LONG == 8:
                desc = {"v": 0 | uctypes.INT64}
            else:
                desc = {"v": 0 | uctypes.INT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code == "L":
            if _SIZEOF_LONG == 8:
                desc = {"v": 0 | uctypes.UINT64}
            else:
                desc = {"v": 0 | uctypes.UINT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code == "q":
            desc = {"v": 0 | uctypes.INT64}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code == "Q":
            desc = {"v": 0 | uctypes.UINT64}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code == "f":
            desc = {"v": 0 | uctypes.FLOAT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code == "d":
            desc = {"v": 0 | uctypes.FLOAT64}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val
        elif code in ("p", "P"):
            if _SIZEOF_PTR == 8:
                desc = {"v": 0 | uctypes.UINT64}
            else:
                desc = {"v": 0 | uctypes.UINT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val if val is not None else 0

    def __repr__(self):
        return "%s(%s)" % (self.__class__.__name__, self.value)


# Pointer types
_pointer_type_cache = {}


class _Pointer(_CData):
    """Base class for pointer types."""

    _type_ = None
    _ffi_type_code_ = "p"

    def __init__(self, value=None):
        self._buffer_ = bytearray(_SIZEOF_PTR)
        self._addr_ = uctypes.addressof(self._buffer_)
        self._offset_ = 0
        self._objects_ = None
        if value is not None:
            self.contents = value

    @property
    def contents(self):
        if _SIZEOF_PTR == 8:
            desc = {"v": 0 | uctypes.UINT64}
        else:
            desc = {"v": 0 | uctypes.UINT32}
        s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
        ptr = s.v
        if ptr == 0:
            raise ValueError("NULL pointer access")
        instance = object.__new__(self._type_)
        instance._addr_ = ptr
        instance._buffer_ = None
        instance._offset_ = 0
        return instance

    @contents.setter
    def contents(self, value):
        if not isinstance(value, self._type_):
            raise TypeError("expected %s instance" % self._type_.__name__)
        self._objects_ = value
        if _SIZEOF_PTR == 8:
            desc = {"v": 0 | uctypes.UINT64}
        else:
            desc = {"v": 0 | uctypes.UINT32}
        s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
        s.v = value._addr_

    def __getitem__(self, index):
        if _SIZEOF_PTR == 8:
            desc = {"v": 0 | uctypes.UINT64}
        else:
            desc = {"v": 0 | uctypes.UINT32}
        s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
        ptr = s.v
        if ptr == 0:
            raise ValueError("NULL pointer access")

        item_size = sizeof(self._type_)
        item_addr = ptr + index * item_size

        instance = object.__new__(self._type_)
        instance._addr_ = item_addr
        instance._buffer_ = None
        instance._offset_ = 0

        if isinstance(instance, _SimpleCData):
            return instance.value
        return instance

    def __setitem__(self, index, value):
        if _SIZEOF_PTR == 8:
            desc = {"v": 0 | uctypes.UINT64}
        else:
            desc = {"v": 0 | uctypes.UINT32}
        s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
        ptr = s.v
        if ptr == 0:
            raise ValueError("NULL pointer access")

        item_size = sizeof(self._type_)
        item_addr = ptr + index * item_size

        instance = object.__new__(self._type_)
        instance._addr_ = item_addr
        instance._buffer_ = None
        instance._offset_ = 0
        instance.value = value

    def __bool__(self):
        if _SIZEOF_PTR == 8:
            desc = {"v": 0 | uctypes.UINT64}
        else:
            desc = {"v": 0 | uctypes.UINT32}
        s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
        return s.v != 0


def POINTER(type_):
    """Create a pointer type for the given ctypes type."""
    # Handle _TypeWithArrayMul wrapped types
    if hasattr(type_, "_base_"):
        type_ = type_._base_

    if type_ in _pointer_type_cache:
        return _pointer_type_cache[type_]

    class Ptr(_Pointer):
        _type_ = type_

    Ptr.__name__ = "LP_%s" % type_.__name__
    _pointer_type_cache[type_] = Ptr
    return Ptr


def pointer(obj):
    """Create a pointer to a ctypes instance."""
    ptr_type = POINTER(type(obj))
    ptr = ptr_type()
    ptr.contents = obj
    return ptr


# Array types
_array_type_cache = {}


class Array(_CData):
    """Base class for array types."""

    _length_ = 0
    _type_ = None

    def __init__(self, *args):
        item_size = sizeof(self._type_)
        self._buffer_ = bytearray(self._length_ * item_size)
        self._addr_ = uctypes.addressof(self._buffer_)
        self._offset_ = 0

        for i, val in enumerate(args):
            if i >= self._length_:
                break
            self[i] = val

    def __len__(self):
        return self._length_

    def __getitem__(self, index):
        if index < 0:
            index = self._length_ + index
        if index < 0 or index >= self._length_:
            raise IndexError("array index out of range")

        item_size = sizeof(self._type_)
        item_addr = self._addr_ + index * item_size

        instance = object.__new__(self._type_)
        instance._addr_ = item_addr
        instance._buffer_ = self._buffer_
        instance._offset_ = index * item_size

        if isinstance(instance, _SimpleCData):
            return instance.value
        return instance

    def __setitem__(self, index, value):
        if index < 0:
            index = self._length_ + index
        if index < 0 or index >= self._length_:
            raise IndexError("array index out of range")

        item_size = sizeof(self._type_)
        item_addr = self._addr_ + index * item_size

        instance = object.__new__(self._type_)
        instance._addr_ = item_addr
        instance._buffer_ = self._buffer_
        instance._offset_ = index * item_size
        instance.value = value

    def __iter__(self):
        for i in range(self._length_):
            yield self[i]

    @classmethod
    def from_buffer(cls, source, offset=0):
        """Create an array from a buffer object."""
        instance = object.__new__(cls)
        instance._buffer_ = source
        instance._addr_ = uctypes.addressof(source) + offset
        instance._offset_ = offset
        return instance


def _create_array_type(element_type, length):
    """Create an array type for the given element type and length."""
    if not isinstance(length, int) or length < 0:
        raise TypeError("array length must be a non-negative integer")

    # Handle wrapped types
    if hasattr(element_type, "_base_"):
        element_type = element_type._base_

    cache_key = (element_type, length)
    if cache_key in _array_type_cache:
        return _array_type_cache[cache_key]

    class Arr(Array):
        _type_ = element_type
        _length_ = length

    Arr.__name__ = "%s_Array_%d" % (element_type.__name__, length)
    _array_type_cache[cache_key] = Arr
    return Arr


# Define simple C types
class _c_byte(_SimpleCData):
    _ffi_type_code_ = "b"
    _size_ = 1


class _c_ubyte(_SimpleCData):
    _ffi_type_code_ = "B"
    _size_ = 1


class _c_char(_SimpleCData):
    _ffi_type_code_ = "b"
    _size_ = 1

    def __init__(self, value=b"\x00"):
        self._buffer_ = bytearray(1)
        self._addr_ = uctypes.addressof(self._buffer_)
        self._offset_ = 0
        if isinstance(value, bytes):
            uctypes.bytearray_at(self._addr_, 1)[0] = value[0] if value else 0
        elif isinstance(value, int):
            uctypes.bytearray_at(self._addr_, 1)[0] = value & 0xFF
        else:
            uctypes.bytearray_at(self._addr_, 1)[0] = ord(value) if value else 0

    @property
    def value(self):
        return bytes(uctypes.bytearray_at(self._addr_, 1))

    @value.setter
    def value(self, val):
        buf = uctypes.bytearray_at(self._addr_, 1)
        if isinstance(val, bytes):
            buf[0] = val[0] if val else 0
        elif isinstance(val, int):
            buf[0] = val & 0xFF
        else:
            buf[0] = ord(val) if val else 0


class _c_short(_SimpleCData):
    _ffi_type_code_ = "h"
    _size_ = 2


class _c_ushort(_SimpleCData):
    _ffi_type_code_ = "H"
    _size_ = 2


class _c_int(_SimpleCData):
    _ffi_type_code_ = "i"
    _size_ = 4


class _c_uint(_SimpleCData):
    _ffi_type_code_ = "I"
    _size_ = 4


class _c_long(_SimpleCData):
    _ffi_type_code_ = "l"
    _size_ = _SIZEOF_LONG


class _c_ulong(_SimpleCData):
    _ffi_type_code_ = "L"
    _size_ = _SIZEOF_LONG


class _c_longlong(_SimpleCData):
    _ffi_type_code_ = "q"
    _size_ = 8


class _c_ulonglong(_SimpleCData):
    _ffi_type_code_ = "Q"
    _size_ = 8


class _c_size_t(_SimpleCData):
    _ffi_type_code_ = "L" if _SIZEOF_SIZE_T == _SIZEOF_LONG else "Q"
    _size_ = _SIZEOF_SIZE_T


class _c_ssize_t(_SimpleCData):
    _ffi_type_code_ = "l" if _SIZEOF_SIZE_T == _SIZEOF_LONG else "q"
    _size_ = _SIZEOF_SIZE_T


class _c_float(_SimpleCData):
    _ffi_type_code_ = "f"
    _size_ = 4


class _c_double(_SimpleCData):
    _ffi_type_code_ = "d"
    _size_ = 8


class _c_void_p(_SimpleCData):
    _ffi_type_code_ = "p"
    _size_ = _SIZEOF_PTR

    def __init__(self, value=None):
        self._buffer_ = bytearray(self._size_)
        self._addr_ = uctypes.addressof(self._buffer_)
        self._offset_ = 0
        self.value = value

    def __bool__(self):
        return self.value != 0 and self.value is not None


class _c_char_p(_SimpleCData):
    _ffi_type_code_ = "s"
    _size_ = _SIZEOF_PTR

    def __init__(self, value=None):
        self._buffer_ = bytearray(self._size_)
        self._addr_ = uctypes.addressof(self._buffer_)
        self._offset_ = 0
        self._string_buffer_ = None
        self.value = value

    @property
    def value(self):
        if _SIZEOF_PTR == 8:
            desc = {"v": 0 | uctypes.UINT64}
        else:
            desc = {"v": 0 | uctypes.UINT32}
        s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
        ptr = s.v
        if ptr == 0:
            return None
        result = bytearray()
        i = 0
        while True:
            b = uctypes.bytearray_at(ptr + i, 1)[0]
            if b == 0:
                break
            result.append(b)
            i += 1
        return bytes(result)

    @value.setter
    def value(self, val):
        if val is None:
            if _SIZEOF_PTR == 8:
                desc = {"v": 0 | uctypes.UINT64}
            else:
                desc = {"v": 0 | uctypes.UINT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = 0
        elif isinstance(val, bytes):
            self._string_buffer_ = bytearray(val + b"\x00")
            ptr = uctypes.addressof(self._string_buffer_)
            if _SIZEOF_PTR == 8:
                desc = {"v": 0 | uctypes.UINT64}
            else:
                desc = {"v": 0 | uctypes.UINT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = ptr
        elif isinstance(val, int):
            if _SIZEOF_PTR == 8:
                desc = {"v": 0 | uctypes.UINT64}
            else:
                desc = {"v": 0 | uctypes.UINT32}
            s = uctypes.struct(self._addr_, desc, uctypes.NATIVE)
            s.v = val


class _c_bool(_SimpleCData):
    _ffi_type_code_ = "B"
    _size_ = 1

    @property
    def value(self):
        return bool(uctypes.bytearray_at(self._addr_, 1)[0])

    @value.setter
    def value(self, val):
        uctypes.bytearray_at(self._addr_, 1)[0] = 1 if val else 0


# Type wrapper that supports multiplication for array creation
class _TypeWithArrayMul:
    """Wrapper that allows type * n syntax for array creation."""

    def __init__(self, base_type):
        self._base_ = base_type
        self._ffi_type_code_ = base_type._ffi_type_code_
        self._size_ = base_type._size_
        self.__name__ = base_type.__name__

    def __call__(self, *args, **kwargs):
        return self._base_(*args, **kwargs)

    def __mul__(self, n):
        return _create_array_type(self._base_, n)

    def __rmul__(self, n):
        return _create_array_type(self._base_, n)

    def from_buffer(self, source, offset=0):
        return self._base_.from_buffer(source, offset)

    def from_buffer_copy(self, source, offset=0):
        return self._base_.from_buffer_copy(source, offset)

    def in_dll(self, dll, name):
        """Access a symbol in a shared library as this type."""
        return self._base_.in_dll(dll, name)


# Export wrapped types
c_byte = _TypeWithArrayMul(_c_byte)
c_ubyte = _TypeWithArrayMul(_c_ubyte)
c_char = _TypeWithArrayMul(_c_char)
c_short = _TypeWithArrayMul(_c_short)
c_ushort = _TypeWithArrayMul(_c_ushort)
c_int = _TypeWithArrayMul(_c_int)
c_uint = _TypeWithArrayMul(_c_uint)
c_long = _TypeWithArrayMul(_c_long)
c_ulong = _TypeWithArrayMul(_c_ulong)
c_longlong = _TypeWithArrayMul(_c_longlong)
c_ulonglong = _TypeWithArrayMul(_c_ulonglong)
c_size_t = _TypeWithArrayMul(_c_size_t)
c_ssize_t = _TypeWithArrayMul(_c_ssize_t)
c_float = _TypeWithArrayMul(_c_float)
c_double = _TypeWithArrayMul(_c_double)
c_void_p = _TypeWithArrayMul(_c_void_p)
c_char_p = _TypeWithArrayMul(_c_char_p)
c_bool = _TypeWithArrayMul(_c_bool)


# Callback function types
class _CFuncPtrType:
    """A callback function type created by CFUNCTYPE."""

    def __init__(self, restype, *argtypes):
        self._restype_ = restype
        self._argtypes_ = argtypes
        self._ffi_type_code_ = "p"

    def __call__(self, func):
        """Wrap a Python function as a C callback."""
        return _CFuncPtr(self, func)


class _CFuncPtr:
    """A C-callable function pointer wrapping a Python function."""

    def __init__(self, functype, func):
        self._functype_ = functype
        self._pyfunc_ = func
        self._ffi_type_code_ = "p"

        restype = functype._restype_
        argtypes = functype._argtypes_

        if restype is None:
            res_code = "v"
        else:
            res_code = _get_ffi_type_code(restype)

        arg_codes = ""
        for at in argtypes:
            arg_codes += _get_ffi_type_code(at)

        # Create wrapper function that converts arguments
        def wrapper(*args):
            converted_args = []
            for i, (arg, atype) in enumerate(zip(args, argtypes)):
                # Check if atype is a pointer type
                is_pointer = False
                actual_type = atype
                if hasattr(atype, "_base_"):
                    actual_type = atype._base_
                if isinstance(actual_type, type) and issubclass(actual_type, _Pointer):
                    is_pointer = True
                    actual_type = actual_type

                if is_pointer:
                    # Wrap raw pointer as pointer object
                    ptr_instance = object.__new__(actual_type)
                    ptr_instance._buffer_ = bytearray(_SIZEOF_PTR)
                    ptr_instance._addr_ = uctypes.addressof(ptr_instance._buffer_)
                    ptr_instance._offset_ = 0
                    if _SIZEOF_PTR == 8:
                        desc = {"v": 0 | uctypes.UINT64}
                    else:
                        desc = {"v": 0 | uctypes.UINT32}
                    s = uctypes.struct(ptr_instance._addr_, desc, uctypes.NATIVE)
                    s.v = arg
                    converted_args.append(ptr_instance)
                else:
                    converted_args.append(arg)
            return func(*converted_args)

        self._callback_ = ffi.callback(res_code, wrapper, arg_codes)

    def __repr__(self):
        return "<CFuncPtr %s>" % self._pyfunc_


def CFUNCTYPE(restype, *argtypes):
    """Create a callback function type."""
    return _CFuncPtrType(restype, *argtypes)


# Library loading
class _FuncProxy:
    """Proxy for a foreign function that allows setting argtypes and restype."""

    def __init__(self, lib, name):
        self._lib_ = lib
        self._name_ = name
        self._func_ = None
        self._argtypes_ = None
        self._restype_ = c_int

    @property
    def argtypes(self):
        return self._argtypes_

    @argtypes.setter
    def argtypes(self, value):
        self._argtypes_ = value
        self._func_ = None

    @property
    def restype(self):
        return self._restype_

    @restype.setter
    def restype(self, value):
        self._restype_ = value
        self._func_ = None

    def _get_func(self):
        if self._func_ is None:
            if self._restype_ is None:
                res_code = "v"
            else:
                res_code = _get_ffi_type_code(self._restype_)

            arg_codes = ""
            if self._argtypes_:
                for at in self._argtypes_:
                    arg_codes += _get_ffi_type_code(at)

            self._func_ = self._lib_._handle_.func(res_code, self._name_, arg_codes)
        return self._func_

    def __call__(self, *args):
        func = self._get_func()

        converted = []
        argtypes = self._argtypes_ or []

        for i, arg in enumerate(args):
            if isinstance(arg, _SimpleCData):
                converted.append(arg.value)
            elif isinstance(arg, _Pointer):
                if _SIZEOF_PTR == 8:
                    desc = {"v": 0 | uctypes.UINT64}
                else:
                    desc = {"v": 0 | uctypes.UINT32}
                s = uctypes.struct(arg._addr_, desc, uctypes.NATIVE)
                converted.append(s.v)
            elif isinstance(arg, Array):
                converted.append(arg._addr_)
            elif isinstance(arg, _CFuncPtr):
                converted.append(arg._callback_)
            elif isinstance(arg, (bytes, bytearray)):
                converted.append(arg)
            else:
                converted.append(arg)

        result = func(*converted)

        # Convert return value based on restype for CPython compatibility
        restype = self._restype_
        if hasattr(restype, "_base_"):
            restype = restype._base_
        if restype is _c_char_p and isinstance(result, str):
            # c_char_p should return bytes, not str
            return result.encode("utf-8") if result else None

        return result


class CDLL:
    """Load a shared library and provide access to its functions."""

    def __init__(self, name):
        self._name_ = name
        self._handle_ = ffi.open(name)
        self._funcs_ = {}

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in self._funcs_:
            self._funcs_[name] = _FuncProxy(self, name)
        return self._funcs_[name]

    def __repr__(self):
        return "<CDLL '%s'>" % self._name_


# Utility functions
def sizeof(obj_or_type):
    """Return the size in bytes of a ctypes type or instance."""
    if hasattr(obj_or_type, "_base_"):
        obj_or_type = obj_or_type._base_
    if isinstance(obj_or_type, type):
        if hasattr(obj_or_type, "_size_"):
            return obj_or_type._size_
        if issubclass(obj_or_type, Array):
            return obj_or_type._length_ * sizeof(obj_or_type._type_)
        if issubclass(obj_or_type, _Pointer):
            return _SIZEOF_PTR
    elif isinstance(obj_or_type, _CData):
        return sizeof(type(obj_or_type))
    elif isinstance(obj_or_type, Array):
        return obj_or_type._length_ * sizeof(obj_or_type._type_)
    raise TypeError("cannot determine size of %s" % obj_or_type)


def addressof(obj):
    """Return the address of a ctypes instance buffer."""
    if isinstance(obj, _CData):
        return obj._addr_
    elif hasattr(obj, "__buffer__") or isinstance(obj, (bytes, bytearray)):
        return uctypes.addressof(obj)
    raise TypeError("expected ctypes instance")


def byref(obj, offset=0):
    """Return a lightweight pointer to a ctypes instance."""
    return obj._addr_ + offset


def cast(obj, typ):
    """Cast a ctypes instance or pointer to a different pointer type."""
    if isinstance(obj, int):
        addr = obj
    elif isinstance(obj, _CData):
        addr = obj._addr_
    elif isinstance(obj, (bytes, bytearray)):
        addr = uctypes.addressof(obj)
    else:
        raise TypeError("cannot cast %s" % type(obj))

    result = object.__new__(typ)
    result._buffer_ = bytearray(_SIZEOF_PTR)
    result._addr_ = uctypes.addressof(result._buffer_)
    result._offset_ = 0

    if _SIZEOF_PTR == 8:
        desc = {"v": 0 | uctypes.UINT64}
    else:
        desc = {"v": 0 | uctypes.UINT32}
    s = uctypes.struct(result._addr_, desc, uctypes.NATIVE)
    s.v = addr

    return result


def string_at(ptr, size=-1):
    """Return bytes at memory address ptr."""
    if isinstance(ptr, int):
        addr = ptr
    elif isinstance(ptr, _CData):
        addr = ptr.value if hasattr(ptr, "_string_buffer_") else ptr._addr_
    else:
        raise TypeError("expected address or ctypes instance")

    if size == -1:
        result = bytearray()
        i = 0
        while True:
            b = uctypes.bytearray_at(addr + i, 1)[0]
            if b == 0:
                break
            result.append(b)
            i += 1
        return bytes(result)
    else:
        return bytes(uctypes.bytearray_at(addr, size))


def create_string_buffer(init_or_size, size=None):
    """Create a mutable character buffer."""
    if isinstance(init_or_size, bytes):
        if size is None:
            size = len(init_or_size) + 1
        buf = (c_char * size)()
        for i, b in enumerate(init_or_size):
            if i >= size - 1:
                break
            buf._buffer_[i] = b
        return buf
    elif isinstance(init_or_size, int):
        return (c_char * init_or_size)()
    else:
        raise TypeError("expected bytes or int")


def memmove(dst, src, count):
    """Copy count bytes from src to dst."""
    if isinstance(dst, int):
        dst_addr = dst
    elif isinstance(dst, _CData):
        dst_addr = dst._addr_
    else:
        dst_addr = uctypes.addressof(dst)

    if isinstance(src, int):
        src_addr = src
    elif isinstance(src, _CData):
        src_addr = src._addr_
    else:
        src_addr = uctypes.addressof(src)

    dst_buf = uctypes.bytearray_at(dst_addr, count)
    src_buf = uctypes.bytearray_at(src_addr, count)
    dst_buf[:] = src_buf[:]


def memset(dst, c, count):
    """Fill memory with byte value c."""
    if isinstance(dst, int):
        dst_addr = dst
    elif isinstance(dst, _CData):
        dst_addr = dst._addr_
    else:
        dst_addr = uctypes.addressof(dst)

    buf = uctypes.bytearray_at(dst_addr, count)
    for i in range(count):
        buf[i] = c & 0xFF


# Structure support
class Structure(_CData):
    """Base class for C structures."""

    _fields_ = []
    _field_info_ = None
    _size_ = 0

    @classmethod
    def _setup_fields(cls):
        """Set up field offsets and size."""
        offset = 0
        cls._field_info_ = {}
        for name, ctype in cls._fields_:
            if hasattr(ctype, "_base_"):
                ctype = ctype._base_
            field_size = sizeof(ctype)
            cls._field_info_[name] = (offset, ctype)
            offset += field_size
        cls._size_ = offset

    def __init__(self, *args, **kwargs):
        if self.__class__._field_info_ is None:
            self.__class__._setup_fields()
        self._buffer_ = bytearray(self._size_)
        self._addr_ = uctypes.addressof(self._buffer_)
        self._offset_ = 0

        for i, (name, _) in enumerate(self._fields_):
            if i < len(args):
                setattr(self, name, args[i])

        for name, value in kwargs.items():
            setattr(self, name, value)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if self.__class__._field_info_ is None:
            raise AttributeError(name)
        if name not in self.__class__._field_info_:
            raise AttributeError(name)
        offset, ctype = self.__class__._field_info_[name]
        field_addr = self._addr_ + offset
        instance = object.__new__(ctype)
        instance._addr_ = field_addr
        instance._buffer_ = self._buffer_
        instance._offset_ = offset
        if isinstance(instance, _SimpleCData):
            return instance.value
        return instance

    def __setattr__(self, name, value):
        if name.startswith("_"):
            object.__setattr__(self, name, value)
            return
        if self.__class__._field_info_ is None:
            object.__setattr__(self, name, value)
            return
        if name not in self.__class__._field_info_:
            object.__setattr__(self, name, value)
            return
        offset, ctype = self.__class__._field_info_[name]
        field_addr = self._addr_ + offset
        instance = object.__new__(ctype)
        instance._addr_ = field_addr
        instance._buffer_ = self._buffer_
        instance._offset_ = offset
        instance.value = value
