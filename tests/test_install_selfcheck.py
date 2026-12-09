"""Run the installer's real persistence check, isolated from existing user data."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from windows.packaging import validate_install


PROJECT = Path(__file__).resolve().parents[1]


class InstallerSelfCheckTests(unittest.TestCase):
    def test_real_saves_survive_fresh_process_and_do_not_touch_existing_data(self):
        original_temporary_directory = tempfile.TemporaryDirectory
        selfcheck_directories = []

        def record_temporary(*args, **kwargs):
            directory = original_temporary_directory(*args, **kwargs)
            selfcheck_directories.append(Path(directory.name))
            return directory

        with original_temporary_directory(prefix="mindcut-existing-install-test-") as folder:
            existing = Path(folder) / "real-data"
            existing.mkdir()
            sentinel = existing / "settings.json"
            original = b'{"api_key":"test-only-existing-value","model":"existing-model"}'
            sentinel.write_bytes(original)
            messages = []
            with patch.dict(os.environ, {
                "MINDCUT_DATA_DIR": str(existing), "LLM_API_KEY": "test-only-parent-process-key",
                "LLM_TIMEOUT": "invalid-existing-override", "WHISPER_DEVICE": "invalid-existing-device",
            }), patch.object(validate_install.tempfile, "TemporaryDirectory", side_effect=record_temporary):
                validate_install.check_settings_persistence(PROJECT, messages.append)
            self.assertEqual(sentinel.read_bytes(), original)
            self.assertEqual(sorted(path.name for path in existing.iterdir()), ["settings.json"])
            self.assertEqual(len(messages), 2)
            self.assertIn("write check", messages[0])
            self.assertIn("read check", messages[1])
            self.assertNotIn("test-only-parent-process-key", "\n".join(messages))
        self.assertEqual(len(selfcheck_directories), 1)
        self.assertFalse(selfcheck_directories[0].exists())

    def test_child_rejects_a_directory_not_created_for_the_installer_check(self):
        with tempfile.TemporaryDirectory(prefix="mindcut-actual-data-test-") as folder:
            data = Path(folder) / "data"
            data.mkdir()
            environment = dict(os.environ, MINDCUT_DATA_DIR=str(data), MINDCUT_INSTALL_SELF_CHECK=str(data))
            result = subprocess.run(
                [sys.executable, "-B", str(PROJECT / "windows/packaging/credential_selfcheck.py"), "write", str(data)],
                env=environment, capture_output=True, text=True, timeout=15,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("temporary data directory", result.stderr)
            self.assertEqual(list(data.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
