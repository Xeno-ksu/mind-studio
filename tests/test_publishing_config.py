"""Protect the credential boundary and explicit autopilot enablement."""
import tempfile
import os
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import publishing_config as cfg


class PublishingConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mindcut-publishing-config-")
        self.root = Path(self.temp.name)
        self.override = patch.object(cfg, "DATA_DIR", self.root)
        self.override.start()

    def tearDown(self):
        self.override.stop()
        self.temp.cleanup()

    def configured(self):
        return cfg.save_config({
            "buffer_api_key": "only-a-test-buffer-secret",
            "storage_access_key": "only-a-test-access-key",
            "storage_secret_key": "only-a-test-storage-secret",
            "storage_bucket": "test-clips",
            "storage_public_url": "https://media.example.org",
            "storage_endpoint": "https://storage.example.org",
        })

    def test_credentials_never_leave_private_boundary(self):
        public = self.configured()
        self.assertTrue(public["buffer_configured"])
        self.assertTrue(public["buffer_key_persisted"])
        self.assertTrue(public["buffer_key_saved_at"])
        self.assertTrue(public["storage_configured"])
        self.assertFalse(public["autopilot_ready"])
        for secret_field in cfg.SECRET_FIELDS:
            self.assertNotIn(secret_field, public)
        cipher = (self.root / "publishing.enc").read_bytes()
        self.assertNotIn(b"only-a-test", cipher)
        self.assertEqual(cfg.get_config()["buffer_api_key"], "only-a-test-buffer-secret")
        self.assertNotIn("only-a-test", cfg.redact("failed only-a-test-buffer-secret only-a-test-storage-secret"))

    def test_empty_form_preserves_secret_and_explicit_clear_removes(self):
        self.configured()
        cfg.save_config({"buffer_api_key": "", "timezone": "America/New_York"})
        self.assertTrue(cfg.public_config()["buffer_configured"])
        cfg.save_config({"clear_buffer_api_key": True})
        self.assertFalse(cfg.public_config()["buffer_configured"])
        self.assertTrue(cfg.public_config()["storage_configured"])

    def test_key_only_save_is_independent_of_storage_and_survives_fresh_process(self):
        public = cfg.save_config({"buffer_api_key": "  pasted-test-key  "})
        self.assertTrue(public["buffer_configured"])
        self.assertFalse(public["storage_configured"])
        self.assertNotIn("buffer_api_key", public)
        script = ("from pathlib import Path; import publishing_config as c; "
                  "c.DATA_DIR=Path(__import__('os').environ['MINDCUT_TEST_DATA']); "
                  "assert c.get_config()['buffer_api_key']=='pasted-test-key'; "
                  "print(__import__('json').dumps(c.public_config()))")
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                                env={**os.environ, "MINDCUT_TEST_DATA": str(self.root)}, check=True)
        refreshed = json.loads(result.stdout)
        self.assertTrue(refreshed["buffer_configured"])
        self.assertTrue(refreshed["buffer_key_persisted"])
        self.assertEqual(refreshed["buffer_key_saved_at"], public["buffer_key_saved_at"])
        self.assertNotIn("pasted-test-key", result.stdout)
        self.assertNotIn("pasted-test-key", result.stderr)

    def test_whitespace_only_secret_keeps_the_saved_key(self):
        self.configured()
        cfg.save_config({"buffer_api_key": " \r\n ", "storage_secret_key": "  "})
        self.assertEqual(cfg.get_config()["buffer_api_key"], "only-a-test-buffer-secret")
        self.assertEqual(cfg.get_config()["storage_secret_key"], "only-a-test-storage-secret")

    def test_key_save_is_not_blocked_by_unrelated_invalid_legacy_configuration(self):
        self.configured()
        legacy = cfg.get_config()
        legacy.update(storage_public_url="https://media.example.org/old?expired=true", timezone="Old/InvalidZone")
        cfg._private_write(self.root / "publishing.enc", cfg._cipher().encrypt(json.dumps(legacy).encode()))
        # A full edit still detects the invalid legacy fields.
        with self.assertRaisesRegex(ValueError, "Media base URL"):
            cfg.validate_config({"min_gap_hours": 25}, dict(legacy))
        public = cfg.save_config({"buffer_api_key": "replacement-test-key"})
        self.assertTrue(public["buffer_key_persisted"])
        self.assertEqual(cfg.get_config()["buffer_api_key"], "replacement-test-key")
        for field in ("storage_public_url", "timezone"):
            self.assertEqual(cfg.get_config()[field], legacy[field])
        self.assertNotIn("replacement-test-key", json.dumps(public))

    def test_failed_write_and_readback_never_report_the_replacement_as_saved(self):
        self.configured()
        original = cfg.get_config()
        with patch.object(cfg, "_private_write", side_effect=PermissionError("synthetic failure")):
            with self.assertRaisesRegex(ValueError, "could not save the Buffer key"):
                cfg.save_config({"buffer_api_key": "never-written-test-key"})
        self.assertEqual(cfg.get_config(), original)
        with patch.object(cfg, "_private_write", return_value=None):
            with self.assertRaisesRegex(ValueError, "not confirmed saved"):
                cfg.save_config({"buffer_api_key": "never-written-test-key"})
        self.assertEqual(cfg.get_config(), original)

    def test_public_receipt_cannot_forge_timestamp_and_clear_resets_it(self):
        public = self.configured()
        stamp = public["buffer_key_saved_at"]
        public.update(buffer_configured=False, buffer_key_persisted=False, buffer_key_saved_at="1900-01-01T00:00:00Z")
        saved = cfg.save_config(public)
        self.assertTrue(saved["buffer_key_persisted"])
        self.assertEqual(saved["buffer_key_saved_at"], stamp)
        with self.assertRaisesRegex(ValueError, "Unknown publishing"):
            cfg.save_config({"invented_setting": True})
        cleared = cfg.save_config({"clear_buffer_api_key": True})
        self.assertFalse(cleared["buffer_key_persisted"])
        self.assertIsNone(cleared["buffer_key_saved_at"])

    def test_key_only_path_still_requires_disabling_active_autopilot(self):
        self.configured()
        cfg.save_config({"autopilot_enabled": True, "autopilot_account_ids": ["channel"], "autopilot_consent": True})
        for payload in ({"buffer_api_key": "replacement-key"}, {"clear_buffer_api_key": True}):
            with self.assertRaisesRegex(ValueError, "Turn off autopilot"):
                cfg.save_config(payload)
        self.assertEqual(cfg.get_config()["buffer_api_key"], "only-a-test-buffer-secret")
        updated = cfg.save_config({"autopilot_enabled": False, "buffer_api_key": "replacement-key"})
        self.assertFalse(updated["autopilot_enabled"])
        self.assertTrue(updated["buffer_key_persisted"])

    def test_bad_secret_type_or_length_does_not_replace_the_saved_key(self):
        self.configured()
        for value in (None, False, 0, [], {}, "x" * 4097, "key\ninvalid", "Bearer key", "bad\x00key"):
            with self.subTest(value_type=type(value).__name__), self.assertRaises(ValueError):
                cfg.save_config({"buffer_api_key": value})
        self.assertEqual(cfg.get_config()["buffer_api_key"], "only-a-test-buffer-secret")

    def test_autopilot_requires_config_accounts_and_explicit_consent(self):
        with self.assertRaises(ValueError):
            cfg.save_config({"autopilot_enabled": True})
        self.configured()
        with self.assertRaises(ValueError):
            cfg.save_config({"autopilot_enabled": True, "autopilot_account_ids": ["channel"]})
        value = cfg.save_config({"autopilot_enabled": True, "autopilot_account_ids": ["channel"], "autopilot_consent": True})
        stamp = value["autopilot_enabled_at"]
        self.assertTrue(stamp)
        unchanged = cfg.save_config({"min_gap_hours": 25, "autopilot_enabled_at": "2000-01-01T00:00:00Z"})
        self.assertEqual(stamp, unchanged["autopilot_enabled_at"])
        self.assertTrue(unchanged["autopilot_ready"])

    def test_missing_key_never_silently_resets_credentials(self):
        self.configured()
        (self.root / "publishing.key").unlink()
        with self.assertRaisesRegex(ValueError, "matching publishing.key"):
            cfg.get_config()
        self.assertFalse((self.root / "publishing.key").exists())

    def test_invalid_timezone_public_url_and_nonfinite_settings_rejected(self):
        for values in ({"timezone": "Invented/Zone"}, {"storage_public_url": "http://example.org"},
                       {"storage_public_url": "https://127.0.0.1"}, {"storage_endpoint": "https://user:password@example.org"},
                       {"storage_public_url": "https://media.example.org/?secret=test"},
                       {"min_gap_hours": float("nan")}, {"experiment_hours": [25]},
                       {"autopilot_payload": {"made_for_kids": "false"}}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                cfg.save_config(values)
        self.assertFalse((self.root / "publishing.enc").exists())


if __name__ == "__main__":
    unittest.main()
