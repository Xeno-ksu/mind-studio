"""Windows shell identity for the desktop process and its installed shortcuts.

Uses the documented Shell32 / IPropertyStore APIs. It does not alter the private
Python executable. Importing this module is safe on non-Windows build machines.
"""
from __future__ import annotations

import ctypes
from pathlib import Path
import sys
import uuid


# Keep this ID stable across application updates and use it on both .lnk files.
APP_USER_MODEL_ID = "MindCut.Studio.Desktop"
HRESULT = ctypes.c_int32
VT_LPWSTR = 31
GPS_READWRITE = 2


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def from_string(cls, value: str):
        return cls.from_buffer_copy(uuid.UUID(value).bytes_le)


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", ctypes.c_uint32)]


class _CountedPointer(ctypes.Structure):
    _fields_ = [("count", ctypes.c_uint32), ("pointer", ctypes.c_void_p)]


class _PropVariantValue(ctypes.Union):
    # The counted pointer member preserves the native PROPVARIANT union size:
    # 16 bytes on Windows x64, even when the current value is just a string.
    _fields_ = [("pwszVal", ctypes.c_wchar_p), ("uint64", ctypes.c_uint64),
                ("counted", _CountedPointer)]


class PROPVARIANT(ctypes.Structure):
    _anonymous_ = ("value",)
    _fields_ = [("vt", ctypes.c_uint16), ("reserved1", ctypes.c_uint16),
                ("reserved2", ctypes.c_uint16), ("reserved3", ctypes.c_uint16),
                ("value", _PropVariantValue)]


PROPERTY_STORE_IID = GUID.from_string("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")
APP_ID_PROPERTY = PROPERTYKEY(GUID.from_string("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), 5)


def _check_hresult(result: int, operation: str) -> None:
    if HRESULT(result).value < 0:
        raise OSError(f"{operation} failed (HRESULT 0x{result & 0xffffffff:08X}).")


def set_process_app_id() -> None:
    """Call before presenting any UI; every native window inherits this ID."""
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    setter = shell.SetCurrentProcessExplicitAppUserModelID
    setter.argtypes = [ctypes.c_wchar_p]
    setter.restype = HRESULT
    _check_hresult(setter(APP_USER_MODEL_ID), "Setting MindCut's Windows application identity")


def _method(pointer: ctypes.c_void_p, index: int, result_type, *argument_types):
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(result_type, ctypes.c_void_p, *argument_types)
    return prototype(table[index])


def set_shortcut_app_id(path: Path) -> None:
    """Stamp an existing Setup-created .lnk and verify its committed property.

    All COM pointers and native strings are released on the calling thread.
    Setup supplies the exact two shortcuts it just created; no folder scanning
    or changes to other applications' shortcuts are performed.
    """
    path = Path(path).resolve()
    if path.suffix.lower() != ".lnk" or not path.is_file():
        raise ValueError("MindCut's existing Windows shortcut was not found.")
    ole = ctypes.WinDLL("ole32", use_last_error=True)
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    ole.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ole.CoInitializeEx.restype = HRESULT
    ole.CoUninitialize.argtypes = []
    ole.CoUninitialize.restype = None
    ole.PropVariantClear.argtypes = [ctypes.POINTER(PROPVARIANT)]
    ole.PropVariantClear.restype = HRESULT
    opener = shell.SHGetPropertyStoreFromParsingName
    opener.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint32,
                       ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
    opener.restype = HRESULT
    _check_hresult(ole.CoInitializeEx(None, 2), "Starting Windows shortcut registration")
    try:
        # Reopen the property store after Commit: verify what the Shell reads
        # from the saved shortcut, not just the value in the writer's cache.
        for write in (True, False):
            store = ctypes.c_void_p()
            _check_hresult(opener(str(path), None, GPS_READWRITE if write else 0,
                                  ctypes.byref(PROPERTY_STORE_IID), ctypes.byref(store)),
                           "Opening MindCut's shortcut properties")
            if not store.value:
                raise OSError("Windows returned no shortcut property store.")
            try:
                if write:
                    value = PROPVARIANT()
                    value.vt = VT_LPWSTR
                    # Python owns this string for the duration of SetValue;
                    # IPropertyStore copies it. Do not PropVariantClear it.
                    value.pwszVal = APP_USER_MODEL_ID
                    setter = _method(store, 6, HRESULT, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT))
                    _check_hresult(setter(store, ctypes.byref(APP_ID_PROPERTY), ctypes.byref(value)),
                                   "Writing MindCut's shortcut identity")
                    _check_hresult(_method(store, 7, HRESULT)(store), "Saving MindCut's shortcut identity")
                else:
                    value = PROPVARIANT()
                    try:
                        getter = _method(store, 5, HRESULT, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT))
                        _check_hresult(getter(store, ctypes.byref(APP_ID_PROPERTY), ctypes.byref(value)),
                                       "Reading MindCut's shortcut identity")
                        if value.vt != VT_LPWSTR or value.pwszVal != APP_USER_MODEL_ID:
                            raise OSError("Windows did not retain MindCut's shortcut identity.")
                    finally:
                        ole.PropVariantClear(ctypes.byref(value))
            finally:
                _method(store, 2, ctypes.c_uint32)(store)  # IUnknown::Release
    finally:
        ole.CoUninitialize()


def main(arguments=None) -> int:
    paths = sys.argv[1:] if arguments is None else arguments
    if sys.platform != "win32" or len(paths) != 2:
        print("Setup must supply its desktop and Start menu shortcuts on Windows.")
        return 1
    try:
        for path in paths:
            set_shortcut_app_id(Path(path))
        print("MindCut desktop and Start menu shortcuts share the application identity.")
        return 0
    except Exception as exc:
        print(f"MindCut shortcut registration failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
