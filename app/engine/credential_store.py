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
def protect(raw):
    """CryptProtectData for the current Windows user (same flags CryptUnprotectData uses above)."""
    source=ctypes.create_string_buffer(raw,len(raw));input_blob=Blob(len(raw),ctypes.cast(source,ctypes.POINTER(ctypes.c_ubyte)));output=Blob()
    crypt=ctypes.WinDLL('crypt32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    crypt.CryptProtectData.argtypes=[ctypes.POINTER(Blob),ctypes.c_wchar_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    crypt.CryptProtectData.restype=wintypes.BOOL;kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    try:
        if not crypt.CryptProtectData(ctypes.byref(input_blob),'CALM API key',None,None,None,1,ctypes.byref(output)):raise OSError('Windows could not protect the key for this user.')
        try:return ctypes.string_at(output.data,output.size)
        finally:kernel.LocalFree(output.data)
    finally:ctypes.memset(source,0,len(raw))
def save_credential(path,value):
    """Write a DPAPI blob atomically. Only the encrypted blob touches disk; the folder is the user's own LOCALAPPDATA."""
    if os.name!='nt':raise OSError('DPAPI storage is Windows-only.')
    blob=protect(value.encode('utf-8'));temp=path.with_name(path.name+'.tmp')
    temp.write_bytes(blob);os.replace(temp,path)
def delete_credential(path):
    if os.name=='nt' and path.exists():path.unlink()
