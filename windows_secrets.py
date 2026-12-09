"""Protect persisted secrets for the signed-in Windows account with DPAPI."""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

PREFIX = b"dpapi:"


class DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _crypt(data: bytes, decrypt: bool) -> bytes:
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source, target = DataBlob(len(data), buffer), DataBlob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    operation = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    operation.argtypes = [ctypes.POINTER(DataBlob), ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DataBlob)]
    operation.restype = wintypes.BOOL
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        local_free = ctypes.WinDLL("kernel32").LocalFree
        local_free.argtypes = [ctypes.c_void_p]
        local_free.restype = ctypes.c_void_p
        local_free(target.data)


def protect(data: bytes) -> bytes:
    return PREFIX + _crypt(data, decrypt=False) if os.name == "nt" else data


def unprotect(data: bytes) -> bytes:
    if not data.startswith(PREFIX):
        return data
    if os.name != "nt":
        raise ValueError("This secret is protected by the original Windows account.")
    return _crypt(data[len(PREFIX):], decrypt=True)
