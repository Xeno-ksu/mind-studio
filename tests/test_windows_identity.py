"""Shell ABI/ownership contracts using fake COM callbacks, not Windows GUI QA."""
import ctypes
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import windows_identity as identity


class FakePropertyStore:
    def __init__(self):
        self.events = []
        self.write_result = 0
        self.read_id = identity.APP_USER_MODEL_ID
        self.native_string = None
        self.ole = Mock()
        self.ole.CoInitializeEx.return_value = 0
        self.ole.PropVariantClear.return_value = 0
        self.shell = Mock()
        self.shell.SHGetPropertyStoreFromParsingName.side_effect = self.open
        pointer = ctypes.c_void_p
        key = ctypes.POINTER(identity.PROPERTYKEY)
        variant = ctypes.POINTER(identity.PROPVARIANT)
        self.callbacks = {
            2: ctypes.CFUNCTYPE(ctypes.c_uint32, pointer)(self.release),
            5: ctypes.CFUNCTYPE(identity.HRESULT, pointer, key, variant)(self.get),
            6: ctypes.CFUNCTYPE(identity.HRESULT, pointer, key, variant)(self.set),
            7: ctypes.CFUNCTYPE(identity.HRESULT, pointer)(self.commit),
        }
        self.table = (ctypes.c_void_p * 8)()
        for index, callback in self.callbacks.items():
            self.table[index] = ctypes.cast(callback, pointer).value
        self.instance = ctypes.c_void_p(ctypes.addressof(self.table))

    def open(self, path, context, flags, iid, result):
        self.events.append(("open", flags))
        ctypes.cast(result, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.addressof(self.instance)
        return 0

    def set(self, this, key, value):
        self.events.append(("set", key.contents.pid, value.contents.vt, value.contents.pwszVal))
        return self.write_result

    def commit(self, this):
        self.events.append(("commit",))
        return 0

    def get(self, this, key, value):
        self.events.append(("get", key.contents.pid))
        self.native_string = ctypes.create_unicode_buffer(self.read_id)
        value.contents.vt = identity.VT_LPWSTR
        value.contents.pwszVal = ctypes.cast(self.native_string, ctypes.c_wchar_p)
        return 0

    def release(self, this):
        self.events.append(("release",))
        return 0


class WindowsIdentityTests(unittest.TestCase):
    def test_shell_structures_use_windows_fixed_width_fields(self):
        self.assertEqual(ctypes.sizeof(identity.GUID), 16)
        self.assertEqual(ctypes.sizeof(identity.PROPERTYKEY), 20)
        self.assertEqual(ctypes.sizeof(identity.HRESULT), 4)
        self.assertEqual(identity.PROPVARIANT.value.offset, 8)
        self.assertEqual(ctypes.sizeof(identity.PROPVARIANT), 24 if ctypes.sizeof(ctypes.c_void_p) == 8 else 16)

    def test_process_identity_uses_wide_string_and_reports_hresult_failure(self):
        shell = Mock()
        setter = shell.SetCurrentProcessExplicitAppUserModelID
        setter.return_value = 0
        with patch.object(identity.ctypes, "WinDLL", return_value=shell, create=True):
            identity.set_process_app_id()
            setter.assert_called_once_with(identity.APP_USER_MODEL_ID)
            self.assertEqual(setter.argtypes, [ctypes.c_wchar_p])
            self.assertIs(setter.restype, identity.HRESULT)
            setter.return_value = 0x80004005
            with self.assertRaisesRegex(OSError, "0x80004005"):
                identity.set_process_app_id()

    def _run_shortcut(self, fake):
        temporary = tempfile.TemporaryDirectory(prefix="mindcut-shortcut-contract-")
        self.addCleanup(temporary.cleanup)
        shortcut = Path(temporary.name) / "MindCut Studio.lnk"
        shortcut.write_bytes(b"Fake shortcut; the mocked Shell does not parse this file.")
        with patch.object(identity.ctypes, "WinDLL", side_effect=lambda name, **kw: fake.ole if name == "ole32" else fake.shell, create=True), \
             patch.object(identity.ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, create=True):
            identity.set_shortcut_app_id(shortcut)

    def test_shortcut_commits_reopens_and_reads_identity_with_balanced_native_cleanup(self):
        fake = FakePropertyStore()
        self._run_shortcut(fake)
        self.assertEqual(fake.events, [
            ("open", identity.GPS_READWRITE),
            ("set", 5, identity.VT_LPWSTR, identity.APP_USER_MODEL_ID),
            ("commit",), ("release",), ("open", 0), ("get", 5), ("release",),
        ])
        fake.ole.PropVariantClear.assert_called_once()
        fake.ole.CoUninitialize.assert_called_once()

    def test_write_error_releases_com_without_freeing_a_python_owned_string(self):
        fake = FakePropertyStore()
        fake.write_result = -2147467259
        with self.assertRaisesRegex(OSError, "Writing.*0x80004005"):
            self._run_shortcut(fake)
        self.assertEqual(fake.events[-1], ("release",))
        self.assertNotIn(("commit",), fake.events)
        fake.ole.PropVariantClear.assert_not_called()
        fake.ole.CoUninitialize.assert_called_once()

    def test_readback_mismatch_is_a_registration_failure_with_cleanup(self):
        fake = FakePropertyStore()
        fake.read_id = "Unexpected.OtherApplication"
        with self.assertRaisesRegex(OSError, "did not retain"):
            self._run_shortcut(fake)
        fake.ole.PropVariantClear.assert_called_once()
        fake.ole.CoUninitialize.assert_called_once()


if __name__ == "__main__":
    unittest.main()
