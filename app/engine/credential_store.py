"""Windows current-user protected credential storage; no plaintext persistence."""
import os
import ctypes
from ctypes import wintypes
class Blob(ctypes.Structure):
    _fields_=[('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
def unprotect(raw):
    source=ctypes.create_string_buffer(raw);input_blob=Blob(len(raw),ctypes.cast(source,ctypes.POINTER(ctypes.c_ubyte)));output=Blob()
    crypt=ctypes.WinDLL('crypt32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    crypt.CryptUnprotectData.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    crypt.CryptUnprotectData.restype=wintypes.BOOL;kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    if not crypt.CryptUnprotectData(ctypes.byref(input_blob),None,None,None,None,1,ctypes.byref(output)):raise OSError('Saved credential cannot be unlocked for this Windows user. Reconfigure it in CALM Setup.')
    try:return ctypes.string_at(output.data,output.size)
    finally:
        ctypes.memset(output.data,0,output.size);kernel.LocalFree(output.data)
def load_credential(path):
    if os.name!='nt' or not path.exists():return None
    try:return unprotect(path.read_bytes()).decode('utf-8')
    except (OSError,UnicodeError):return None  # Treat unavailable/corrupt saved credentials as missing; local analysis still works.
