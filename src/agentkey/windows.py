"""Minimal Windows current-user data protection and per-user storage location."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import sys

from . import Problem


class Buffer(c.Structure):
    _fields_ = [("size", w.DWORD), ("start", c.c_void_p)]


def require_windows():
    if sys.platform != "win32":
        raise Problem("Windows with current-user DPAPI is required.")


def database_path():
    require_windows()
    folder = c.create_unicode_buffer(260)
    # The Windows shell supplies Local AppData independently of the launching project.
    if c.WinDLL("shell32").SHGetFolderPathW(None, 28, None, 0, folder):
        raise Problem("Local AppData is unavailable.")
    return Path(folder.value, "AgentKey Local", "profiles.sqlite3")


def protect(value: bytes, purpose: bytes, *, unlock=False) -> bytes:
    require_windows()
    crypt = c.WinDLL("crypt32")
    free = c.WinDLL("kernel32").LocalFree
    free.argtypes = [c.c_void_p]
    free.restype = c.c_void_p
    transform = crypt.CryptUnprotectData if unlock else crypt.CryptProtectData
    ref = c.POINTER(Buffer)
    transform.argtypes = [ref, c.c_void_p, ref, c.c_void_p, c.c_void_p, w.DWORD, ref]
    transform.restype = w.BOOL
    memory = bytearray(value + purpose)
    base = c.addressof(c.c_char.from_buffer(memory))
    output = Buffer()
    try:
        # UI_FORBIDDEN only. The machine-wide protection flag is never used.
        ok = transform(Buffer(len(value), base), None, Buffer(len(purpose), base + len(value)),
                       None, None, 1, output)
        if not ok:
            raise Problem("Windows could not open or protect this record for the current user.")
        return c.string_at(output.start, output.size)
    finally:
        c.memset(base, 0, len(memory))
        if output.start:
            c.memset(output.start, 0, output.size)
            free(output.start)
