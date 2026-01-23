import ffi
import uctypes

def _get_bytes_at_addr(addr):
    # Scan for null terminator
    sz = 0
    # Process in chunks for better performance than byte-by-byte
    # But for simplicity and correctness with unknown length, byte-by-byte or small chunks is safer.
    # We use byte-by-byte scanning to find 0.
    while True:
        b = uctypes.bytearray_at(addr + sz, 1)
        if b[0] == 0:
            break
        sz += 1
    return bytes(uctypes.bytearray_at(addr, sz))

class _CDataType(type):
    def __mul__(cls, length):
        return Array(cls, length)

    def in_dll(cls, dll, name):
        return _CDataInDll(cls, dll, name)

class _CData:
    def __init__(self):
        self._value = 0

    @property
    def value(self):
        return self._value
    
    @value.setter
    def value(self, v):
        self._value = v
    
    @property
    def _as_parameter_(self):
        return self._value

class _CDataInDll:
    def __init__(self, type_cls, dll, name):
        self._type_cls = type_cls
        self._var = dll._lib.var(type_cls._type_, name)
    
    @property
    def value(self):
        return self._var.get()
    
    @value.setter
    def value(self, v):
        self._var.set(v)

class _SimpleCData(_CData):
    def __init__(self, value=0):
        self._value = value

# Basic types
c_bool = _CDataType('c_bool', (_SimpleCData,), {'_type_': 'b'})
c_byte = _CDataType('c_byte', (_SimpleCData,), {'_type_': 'b'})
c_ubyte = _CDataType('c_ubyte', (_SimpleCData,), {'_type_': 'B'})
c_short = _CDataType('c_short', (_SimpleCData,), {'_type_': 'h'})
c_ushort = _CDataType('c_ushort', (_SimpleCData,), {'_type_': 'H'})
c_int = _CDataType('c_int', (_SimpleCData,), {'_type_': 'i'})
c_uint = _CDataType('c_uint', (_SimpleCData,), {'_type_': 'I'})
c_long = _CDataType('c_long', (_SimpleCData,), {'_type_': 'l'})
c_ulong = _CDataType('c_ulong', (_SimpleCData,), {'_type_': 'L'})
c_longlong = _CDataType('c_longlong', (_SimpleCData,), {'_type_': 'q'})
c_ulonglong = _CDataType('c_ulonglong', (_SimpleCData,), {'_type_': 'Q'})
c_float = _CDataType('c_float', (_SimpleCData,), {'_type_': 'f'})
c_double = _CDataType('c_double', (_SimpleCData,), {'_type_': 'd'})
c_size_t = _CDataType('c_size_t', (_SimpleCData,), {'_type_': 'L'})

def _c_void_p_init(self, value=None):
    if value is None: self._value = 0
    else: self._value = value

c_void_p = _CDataType('c_void_p', (_SimpleCData,), {'_type_': 'p', '__init__': _c_void_p_init})

# c_char
def _c_char_init(self, value=b'\x00'):
    if isinstance(value, int): self._value = bytes([value])
    elif isinstance(value, str): self._value = value.encode()
    else: self._value = value

def _c_char_get_value(self): return self._value
def _c_char_set_value(self, v):
    if isinstance(v, int): v = bytes([v])
    elif isinstance(v, str): v = v.encode()
    self._value = v

def _c_char_as_param(self):
    if isinstance(self._value, bytes) and len(self._value) > 0:
        return self._value[0]
    return self._value

c_char = _CDataType('c_char', (_SimpleCData,), {
    '_type_': 'b',
    '__init__': _c_char_init,
    'value': property(_c_char_get_value, _c_char_set_value),
    '_as_parameter_': property(_c_char_as_param)
})

c_char_p = _CDataType('c_char_p', (_SimpleCData,), {'_type_': 's'})

# Pointer
class _Pointer(_CData):
    _type_ = "p"
    def __init__(self, address=0):
        self._value = address

    def __getitem__(self, key):
         if self._subtype_ == c_char:
              val = uctypes.bytearray_at(self._value + key, 1)
              return bytes(val)
         raise NotImplementedError("Pointer indexing only for c_char")

def POINTER(cls):
    return _CDataType('PointerInstance', (_Pointer,), {'_subtype_': cls})

# Array
def Array(cls, length):
    def _init(self):
        # Very rough size estimation
        sz = 1
        if cls._type_ in "ihILf": sz = 4
        elif cls._type_ in "qQd": sz = 8
        elif cls._type_ in "pCs": sz = uctypes.sizeof(uctypes.struct(0, {"p": uctypes.PTR | 0}))
        
        self._buffer = bytearray(length * sz)
        self._value = uctypes.addressof(self._buffer)
    
    def _from_buffer(cls_arr, buf):
        inst = cls_arr()
        inst._buffer = buf
        inst._value = uctypes.addressof(buf)
        return inst
        
    def _getitem(self, key):
         return self._buffer[key]
         
    def _setitem(self, key, value):
         self._buffer[key] = value
    
    def _len(self):
        return length

    def _as_param(self):
        return self._value

    return _CDataType('ArrayType', (_CData,), {
        '_length_': length,
        '_type_': 'p',
        '_subtype_': cls,
        '__init__': _init,
        'from_buffer': classmethod(_from_buffer),
        '__getitem__': _getitem,
        '__setitem__': _setitem,
        '__len__': _len,
        '_as_parameter_': property(_as_param)
    })

# CDLL and Func
class CDLL:
    def __init__(self, name):
        self._funcs = {}
        self._lib = ffi.open(name)

    def __getattr__(self, name):
        if name not in self._funcs:
            self._funcs[name] = _FuncPtr(self._lib, name)
        return self._funcs[name]
    
    def __getitem__(self, name):
        return getattr(self, name)

class _FuncPtr:
    def __init__(self, lib, name):
        self._lib = lib
        self._name = name
        self.argtypes = []
        self.restype = c_int
        self._func = None
    
    def __call__(self, *args):
        if self._func is None:
             rt = self.restype._type_
             if self.restype == c_char_p:
                 rt = 'p'
                 
             ats = ""
             for t in self.argtypes:
                 if hasattr(t, "_type_"):
                     ats += t._type_
                 elif hasattr(t, "_as_parameter_"):
                      ats += "C"
                 else:
                      ats += "p"

             self._func = self._lib.func(rt, self._name, ats)
        
        raw_args = []
        for i, arg in enumerate(args):
            if hasattr(arg, "_as_parameter_"):
                raw_args.append(arg._as_parameter_)
            elif isinstance(arg, int) or isinstance(arg, str) or isinstance(arg, float):
                raw_args.append(arg)
            elif isinstance(arg, bytes) or isinstance(arg, bytearray):
                raw_args.append(arg)
            else:
                raw_args.append(arg)
        
        res = self._func(*raw_args)
        
        if self.restype == c_char_p:
             if res == 0: return None
             return _get_bytes_at_addr(res)
             
        return res

def CFUNCTYPE(restype, *argtypes):
    class CFuncPtr:
         _type_ = "C"
         def __init__(self, func):
             self._func = func
             rt = restype._type_
             ats = ""
             for t in argtypes:
                  ats += t._type_
                  
             def wrapper(*args):
                 ct_args = []
                 for i, val in enumerate(args):
                     t = argtypes[i]
                     is_ptr = False
                     try:
                         if issubclass(t, _Pointer):
                             is_ptr = True
                     except TypeError:
                         def check_bases(cls):
                             if not hasattr(cls, "__bases__"): return False
                             for b in cls.__bases__:
                                 if b is _Pointer: return True
                                 if check_bases(b): return True
                             return False
                         if check_bases(t):
                             is_ptr = True
                             
                     if is_ptr:
                          ct_args.append(t(val))
                     else:
                          ct_args.append(val)
                 return func(*ct_args)
             
             self._cb = ffi.callback(rt, wrapper, ats)
         
         @property
         def _as_parameter_(self):
             return self._cb
             
    return CFuncPtr
