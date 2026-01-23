import ctypes

libc = ctypes.CDLL("/usr/lib/libc.dylib")

# int (*compar)(const void *, const void *);
# map 'void *' to 'POINTER(c_char)' because we are sorting characters
CMPFUNC = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.POINTER(ctypes.c_char), ctypes.POINTER(ctypes.c_char)
)


def compar(a, b):
    return ord(a[0]) - ord(b[0])


compar_cb = CMPFUNC(compar)

data = bytearray(b"foobar")
print(f"Original: {data}")

# void qsort(void *base, size_t nmemb, size_t size, int (*compar)(...));
libc.qsort.argtypes = [
    ctypes.c_void_p,  # base (pointer to start of data)
    ctypes.c_size_t,  # nmemb (number of elements)
    ctypes.c_size_t,  # size (size of each element in bytes)
    CMPFUNC,  # compar (the callback function)
]

c_array_type = ctypes.c_char * len(data)
c_array = c_array_type.from_buffer(data)

libc.qsort(
    c_array,  # Pointer to the data
    len(data),  # Number of items (6)
    1,  # Size of each item (1 byte)
    compar_cb,  # The sorting logic
)

print(f"Sorted:   {data}")
