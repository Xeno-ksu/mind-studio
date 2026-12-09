"""Publishing API boundaries; no account login, cloud uploads, or real posts."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import config
import job_store
import main
import publishing_config
from config import atomic_json
from schemas import Settings
from workflow import new_clip

HEADERS = {"X-MindCut-Client": "studio"}
ACCOUNT = {"id": "test-channel", "name": "Test YouTube", "platform": "youtube",
           "organization_id": "test-organization", "connected": True, "automatic": True, "paused": False}


class PublishingAPIContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mindcut-publishing-api-")
        self.root = Path(self.temp.name)
        self.patches = [patch.object(module, "DATA_DIR", self.root) for module in (config, job_store, main, publishing_config)]
        self.patches += [patch.object(main.JobManager, "start"), patch.object(main.JobManager, "close"),
                         patch.object(main.PublishManager, "start"), patch.object(main.PublishManager, "close")]
        for item in self.patches:
            item.start()
        self.context = TestClient(main.app)
        self.client = self.context.__enter__()
        self.job = main.app.state.store.create("Publishing boundary test", "test.mp4", "upload", Settings().model_dump())
        folder = config.job_directory(self.job["id"])
        folder.mkdir(parents=True)
        words = [{"id": f"w{i}", "start": i, "end": i+.8, "text": text} for i, text in enumerate("Read the context before sharing a claim".split())]
        atomic_json(folder / "transcript.json", {"words": words})
        self.clip = new_clip(self.job, {"start_word_id": "w0", "end_word_id": "w6", "title": "Read the context"}, words, manual=True)
        name = self.clip["id"] + "-r1-export.mp4"
        # This is deliberately a boundary-only fixture, never claimed as playable media.
        (folder / name).write_bytes(b"unit-test-media-placeholder")
        (folder / "source.mp4").write_bytes(b"unit-test-source-placeholder")
        qa = {"passed": True, "checks": {"video": True, "audio": True, "duration": True, "codecs": True, "full_decode": True},
              "media": {"width": 1080, "height": 1920, "duration": 6.8, "has_audio": True, "video_codec": "h264", "audio_codec": "aac"}}
        self.clip.update(export_revision=1, export_qa=qa, qa=qa, _export_file=name, status="rendered", export_verified_at=datetime.now(timezone.utc).isoformat())
        self.clip["metadata"].update(youtube_title="Read the context", youtube_description="Check the full explanation before sharing.", tiktok_caption="Read the context before sharing a claim.", hashtags=["#Context"])
        main.app.state.store.update(self.job["id"], status="completed", clips=[self.clip], _source_path=str(folder / "source.mp4"))
        self.settings = {"buffer_api_key": "test-key-never-real", "storage_endpoint": "https://storage.example.org",
                         "storage_bucket": "test-publishing", "storage_public_url": "https://media.example.org",
                         "storage_access_key": "test-access", "storage_secret_key": "test-storage-secret"}
        self.client.put("/api/publishing/config", json=self.settings, headers=HEADERS).raise_for_status()
        main.app.state.publishing_store.replace_accounts([ACCOUNT])

    def tearDown(self):
        self.context.__exit__(None, None, None)
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def payload(self, **overrides):
        result = {"job_id": self.job["id"], "clip_id": self.clip["id"], "account_ids": [ACCOUNT["id"]],
                  "mode": "auto", "consent": True, "payload": {"made_for_kids": False}}
        result.update(overrides)
        return result

    def test_secrets_are_redacted_and_account_sync_uses_real_provider_boundary(self):
        response = self.client.get("/api/publishing/config")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("test-key-never-real", response.text)
        self.assertNotIn("storage_secret_key", response.json())
        with patch("publishing_provider.BufferProvider.list_accounts", return_value=[ACCOUNT]) as call:
            response = self.client.post("/api/publishing/connect", headers=HEADERS)
        self.assertEqual(response.json()["accounts"][0]["id"], ACCOUNT["id"])
        call.assert_called_once()

    def test_new_key_applies_before_sync_and_previous_channels_are_invalidated(self):
        response = self.client.put("/api/publishing/config", json={"buffer_api_key": "  new-buffer-test-key  "}, headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["buffer_configured"])
        self.assertTrue(response.json()["buffer_key_persisted"])
        self.assertTrue(response.json()["buffer_key_saved_at"])
        self.assertTrue(response.json()["accounts_invalidated"])
        self.assertNotIn("new-buffer-test-key", response.text)
        self.assertEqual(main.app.state.publishing_store.accounts(), [])
        with patch("publishing_provider.BufferProvider", autospec=True) as provider:
            provider.return_value.list_accounts.return_value = [ACCOUNT]
            synced = self.client.post("/api/publishing/connect", headers=HEADERS)
        self.assertEqual(synced.status_code, 200, synced.text)
        self.assertEqual(provider.call_args.args[0]["buffer_api_key"], "new-buffer-test-key")
        provider.return_value.list_accounts.assert_called_once()

    def test_pasting_the_same_key_does_not_invalidate_synced_channels(self):
        response = self.client.put("/api/publishing/config", json={"buffer_api_key": "  test-key-never-real  "}, headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(response.json()["accounts_invalidated"])
        self.assertEqual(main.app.state.publishing_store.accounts()[0]["id"], ACCOUNT["id"])

    def test_failed_unrelated_storage_save_does_not_lose_a_previously_saved_key(self):
        response = self.client.put("/api/publishing/config", json={"buffer_api_key": "saved-key-test"}, headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.text)
        response = self.client.put("/api/publishing/config", json={"storage_public_url": "incomplete-url"}, headers=HEADERS)
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(publishing_config.get_config()["buffer_api_key"], "saved-key-test")
        self.assertTrue(self.client.get("/api/publishing/config").json()["buffer_configured"])

    def test_legacy_invalid_delivery_settings_do_not_block_a_key_repair(self):
        legacy = publishing_config.get_config()
        legacy.update(storage_public_url="https://media.example.org/old?expired=true", timezone="Old/InvalidZone")
        publishing_config._private_write(self.root / "publishing.enc", publishing_config._cipher().encrypt(json.dumps(legacy).encode()))
        with patch("publishing_provider.BufferProvider", autospec=True) as provider:
            saved = self.client.put("/api/publishing/config", json={"buffer_api_key": "repaired-buffer-test-key"}, headers=HEADERS)
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertTrue(saved.json()["buffer_key_persisted"])
            self.assertNotIn("repaired-buffer-test-key", saved.text)
            # A save never contacts Buffer; only explicit Sync does.
            provider.assert_not_called()
            self.assertEqual(main.app.state.publishing_store.accounts(), [])
            provider.return_value.list_accounts.return_value = [ACCOUNT]
            synced = self.client.post("/api/publishing/connect", headers=HEADERS)
        self.assertEqual(synced.status_code, 200, synced.text)
        self.assertEqual(provider.call_args.args[0]["buffer_api_key"], "repaired-buffer-test-key")
        self.assertEqual(publishing_config.get_config()["storage_public_url"], legacy["storage_public_url"])

    def test_failed_readback_reports_safe_error_without_invalidating_existing_channels(self):
        with patch.object(publishing_config, "_private_write", return_value=None):
            saved = self.client.put("/api/publishing/config", json={"buffer_api_key": "new-key-never-written"}, headers=HEADERS)
        self.assertEqual(saved.status_code, 400, saved.text)
        self.assertIn("not confirmed saved", saved.json()["detail"])
        self.assertNotIn("new-key-never-written", saved.text)
        self.assertEqual(publishing_config.get_config()["buffer_api_key"], self.settings["buffer_api_key"])
        self.assertEqual(main.app.state.publishing_store.accounts()[0]["id"], ACCOUNT["id"])

    def test_no_worker_error_stays_null_for_the_dashboard(self):
        response = self.client.get("/api/publishing/posts")
        self.assertIsNone(response.json()["worker_error"])

    def test_schedule_requires_guard_consent_and_explicit_youtube_audience(self):
        self.assertEqual(self.client.post("/api/publishing/posts", json=self.payload()).status_code, 403)
        self.assertEqual(self.client.post("/api/publishing/posts", json=self.payload(consent=False), headers=HEADERS).status_code, 400)
        self.assertEqual(self.client.post("/api/publishing/posts", json=self.payload(payload={}), headers=HEADERS).status_code, 400)
        self.assertEqual(main.app.state.publishing_store.posts(), [])

    def test_current_export_queues_once_and_private_snapshot_is_hidden(self):
        response = self.client.post("/api/publishing/posts", json=self.payload(), headers=HEADERS)
        self.assertEqual(response.status_code, 202, response.text)
        post = response.json()["posts"][0]
        self.assertEqual(post["status"], "queued")
        self.assertFalse(any(key.startswith("_") for key in post))
        self.assertNotIn(str(self.root), response.text)
        duplicate = self.client.post("/api/publishing/posts", json=self.payload(), headers=HEADERS)
        self.assertIn(duplicate.status_code, (400, 409), duplicate.text)
        self.assertEqual(len(main.app.state.publishing_store.posts()), 1)
        response = self.client.post(f"/api/publishing/posts/{post['id']}/cancel", headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "cancelled")

    def test_stale_export_and_unknown_account_fail_before_any_queue_write(self):
        response = self.client.post("/api/publishing/posts", json=self.payload(account_ids=[ACCOUNT["id"], "unknown"]), headers=HEADERS)
        self.assertEqual(response.status_code, 400)
        main.app.state.store.clip(self.job["id"], self.clip["id"], revision=2)
        response = self.client.post("/api/publishing/posts", json=self.payload(), headers=HEADERS)
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(main.app.state.publishing_store.posts(), [])

    def test_custom_time_is_aware_and_future(self):
        for timestamp in ("2020-01-01T00:00:00+08:00", "2099-01-01T00:00:00", "2099-01-01T00:00:00+08:00"):
            response = self.client.post("/api/publishing/posts", json=self.payload(mode="custom", due_at=timestamp), headers=HEADERS)
            self.assertEqual(response.status_code, 422, response.text)

    def test_autopilot_requires_selected_channel_and_audience(self):
        payload = {"autopilot_enabled": True, "autopilot_consent": True, "autopilot_account_ids": [ACCOUNT["id"]]}
        self.assertEqual(self.client.put("/api/publishing/config", json=payload, headers=HEADERS).status_code, 400)
        payload["autopilot_payload"] = {"made_for_kids": False, "is_ai_generated": False, "privacy": "public", "category_id": "27"}
        response = self.client.put("/api/publishing/config", json=payload, headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["autopilot_enabled_at"])

    def test_observations_cannot_mix_platform_or_future_measurements(self):
        published = datetime.now(timezone.utc) - timedelta(days=3)
        base = {"account_id": ACCOUNT["id"], "published_at": published.isoformat(), "window_hours": 48, "views": 100}
        response = self.client.post("/api/publishing/metrics", json={**base, "platform": "tiktok"}, headers=HEADERS)
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/publishing/metrics", json={**base, "published_at": datetime.now(timezone.utc).isoformat()}, headers=HEADERS)
        self.assertEqual(response.status_code, 422)
        response = self.client.post("/api/publishing/metrics", json=base, headers=HEADERS)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["platform"], "youtube")
        self.assertEqual(response.json()["source"], "manual")


if __name__ == "__main__":
    unittest.main()
