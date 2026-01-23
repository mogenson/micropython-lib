import ctypes

libc = ctypes.CDLL("/usr/lib/libc.dylib")

# int open(const char *pathname, int flags);
libc.open.argtypes = [ctypes.c_char_p, ctypes.c_int]
libc.open.restype = ctypes.c_int

# char* strerror(int errnum);
libc.strerror.argtypes = [ctypes.c_int]
libc.strerror.restype = ctypes.c_char_p

errno = ctypes.c_int.in_dll(libc, "errno")

filename = b"does_not_exist.txt"
fd = libc.open(filename, 0)

err_code = errno.value
err_msg = libc.strerror(err_code).decode("utf-8")

print(f"File Descriptor: {fd}")
print(f"Errno Code:      {err_code}")
print(f"Error String:    {err_msg}")
