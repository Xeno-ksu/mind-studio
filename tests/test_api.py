"""API contracts and edit invalidation. Fixtures are confined to tests."""
import copy
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

_test_data = tempfile.TemporaryDirectory(prefix="mindcut-api-tests-")
os.environ["MINDCUT_DATA_DIR"] = _test_data.name

from fastapi.testclient import TestClient
from config import atomic_json, job_directory
from main import app
from schemas import Settings
from workflow import new_clip, source_hash

HEADERS = {"X-MindCut-Client": "studio"}


class APIContracts(unittest.TestCase):
    def setUp(self):
        self.context = TestClient(app)
        self.client = self.context.__enter__()
        self.store = app.state.store
        self.job = self.store.create("Test project", "fixture.mp4", "upload", Settings().model_dump())
        self.folder = job_directory(self.job["id"])
        self.folder.mkdir(parents=True)
        self.words = [{"id": f"w{i:03}", "start": i * .8, "end": i * .8 + .45, "text": text} for i, text in enumerate("Pause before you accept a claim and inspect the evidence".split())]
        atomic_json(self.folder / "transcript.json", {"words": self.words})
        (self.folder / "source.mp4").write_bytes(b"test-only-not-decodable")
        self.store.update(self.job["id"], status="review", stage="review", source_info={"duration": 10, "width": 1280, "height": 720, "fps": 30, "has_audio": True}, _source_path=str(self.folder / "source.mp4"), word_count=len(self.words))

    def tearDown(self):
        self.context.__exit__(None, None, None)

    def add_clip(self):
        response = self.client.post(f"/api/jobs/{self.job['id']}/clips", json={"start_word_id": "w000", "end_word_id": "w009", "title": "Pause and inspect"}, headers=HEADERS)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_mutations_require_same_origin_client(self):
        response = self.client.post("/api/presets", json={"name": "No header", "settings": {}})
        self.assertEqual(response.status_code, 403)
        response = self.client.post("/api/presets", headers={**HEADERS, "Origin": "https://unrelated.example"}, json={"name": "No origin", "settings": {}})
        self.assertEqual(response.status_code, 403)

    def test_manual_clip_unknown_word_rejected_and_no_invented_score(self):
        response = self.client.post(f"/api/jobs/{self.job['id']}/clips", json={"start_word_id": "invented", "end_word_id": "w009"}, headers=HEADERS)
        self.assertEqual(response.status_code, 400)
        clip = self.add_clip()
        self.assertIsNone(clip["score"])
        self.assertTrue(clip["manual"])

    def test_plain_copy_edit_preserves_export_caption_change_invalidates(self):
        clip = self.add_clip()
        export_file = f"{clip['id']}-r1-export.mp4"
        (self.folder / export_file).write_bytes(b"test-only-placeholder")
        self.store.clip(self.job["id"], clip["id"], export_revision=1, preview_revision=1, _export_file=export_file)
        endpoint = f"/api/jobs/{self.job['id']}/clips/{clip['id']}"
        response = self.client.patch(endpoint, json={"metadata": {"tiktok_caption": "New copy"}}, headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["revision"], 1)
        self.assertFalse(response.json()["export_stale"])
        response = self.client.patch(endpoint, json={"word_overrides": {"w000": "Wait"}}, headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["revision"], 2)
        self.assertTrue(response.json()["export_stale"])
        self.assertEqual(self.client.get(f"/api/jobs/{self.job['id']}/media/{export_file}").status_code, 409)
        self.assertEqual(json.loads((self.folder / "transcript.json").read_text())["words"][0]["text"], "Pause")

    def test_hook_edit_and_boundary_change_invalidate_preview(self):
        clip = self.add_clip()
        endpoint = f"/api/jobs/{self.job['id']}/clips/{clip['id']}"
        result = self.client.patch(endpoint, json={"metadata": {"hook": "Pause Before You Accept Claims"}}, headers=HEADERS).json()
        self.assertEqual(result["revision"], 2)
        result = self.client.patch(endpoint, json={"start_word_id": "w001"}, headers=HEADERS).json()
        self.assertEqual(result["revision"], 3)
        self.assertTrue(result["editorial_stale"])

    def test_older_clip_keeps_current_preview_until_layout_changes(self):
        clip = self.add_clip()
        absent = {"output_aspect", "crop_y", "camera_share", "camera_crop", "gameplay_crop"}
        old_settings = {key: value for key, value in clip["settings"].items() if key not in absent}
        self.store.clip(self.job["id"], clip["id"], settings=old_settings, preview_revision=1, export_revision=1)
        endpoint = f"/api/jobs/{self.job['id']}/clips/{clip['id']}"
        same = self.client.patch(endpoint, json={"metadata": {"youtube_title": "Same layout"}}, headers=HEADERS)
        self.assertEqual(same.status_code, 200, same.text)
        self.assertEqual(same.json()["revision"], 1)
        layout = {"framing": "split", "output_aspect": "landscape",
                  "camera_crop": {"x": .1, "y": .1, "width": .2, "height": .3}}
        changed = self.client.patch(endpoint, json={"settings": layout}, headers=HEADERS)
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(changed.json()["revision"], 2)
        self.assertTrue(changed.json()["preview_stale"] and changed.json()["export_stale"])
        self.assertEqual(changed.json()["settings"]["camera_crop"], layout["camera_crop"])

    def test_word_segmentation_change_and_empty_selection_rejected(self):
        clip = self.add_clip()
        endpoint = f"/api/jobs/{self.job['id']}/clips/{clip['id']}"
        response = self.client.patch(endpoint, json={"word_overrides": {"w000": "two words"}}, headers=HEADERS)
        self.assertEqual(response.status_code, 400)
        response = self.client.patch(endpoint, json={"excluded_word_ids": [w["id"] for w in self.words]}, headers=HEADERS)
        self.assertEqual(response.status_code, 400)

    def test_backend_key_is_never_returned(self):
        response = self.client.put("/api/settings", json={"api_key": "test-secret-not-real"}, headers=HEADERS)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("test-secret-not-real", response.text)
        self.assertTrue(response.json()["api_key_configured"])
        self.assertNotIn("test-secret-not-real", self.client.get("/api/health").text)
        self.client.put("/api/settings", json={"clear_api_key": True}, headers=HEADERS)

    def test_running_projects_are_immutable(self):
        clip = self.add_clip()
        self.store.update(self.job["id"], status="running")
        response = self.client.patch(f"/api/jobs/{self.job['id']}/clips/{clip['id']}", json={"metadata": {"hook": "Try a new hook here"}}, headers=HEADERS)
        self.assertEqual(response.status_code, 409)

    def test_stale_edit_is_rejected_without_invalidating_render(self):
        clip = self.add_clip()
        endpoint = f"/api/jobs/{self.job['id']}/clips/{clip['id']}"
        first = self.client.patch(endpoint, json={"expected_edit_revision": 0, "metadata": {"tiktok_caption": "First save"}}, headers=HEADERS)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["edit_revision"], 1)
        self.assertEqual(first.json()["revision"], clip["revision"])
        stale = self.client.patch(endpoint, json={"expected_edit_revision": 0, "metadata": {"tiktok_caption": "Stale save"}}, headers=HEADERS)
        self.assertEqual(stale.status_code, 409)
        current = self.store.get(self.job["id"])["clips"][0]
        self.assertEqual(current["metadata"]["tiktok_caption"], "First save")

    def test_edit_does_not_replace_job_queued_after_validation(self):
        from processor import build_edit_plan

        clip = self.add_clip()
        endpoint = f"/api/jobs/{self.job['id']}/clips/{clip['id']}"

        def overlapping_job(*args, **kwargs):
            plan = build_edit_plan(*args, **kwargs)
            self.store.update(self.job["id"], status="queued", _task_id="pending-render")
            return plan

        with patch("processor.build_edit_plan", side_effect=overlapping_job):
            response = self.client.patch(endpoint, json={"metadata": {"hook": "New opening"}}, headers=HEADERS)
        self.assertEqual(response.status_code, 409)
        current = self.store.get(self.job["id"])
        self.assertEqual(current["status"], "queued")
        self.assertEqual(current["_task_id"], "pending-render")
        self.assertEqual(current["clips"][0]["revision"], clip["revision"])

    def test_relink_requires_identical_original_and_preserves_existing_edits(self):
        clip = self.add_clip()
        original = self.folder / "source.mp4"
        original_bytes = original.read_bytes()
        self.store.update(self.job["id"], _source_hash=source_hash(original))
        self.store.checkpoint(self.job["id"], "transcribe", {"status": "complete", "input_version": "original"})
        original.unlink()
        endpoint = f"/api/jobs/{self.job['id']}/relink"
        wrong = self.client.post(endpoint, files={"file": ("source.mp4", b"another video")}, headers=HEADERS)
        self.assertEqual(wrong.status_code, 409)
        self.assertFalse(list(self.folder.glob(".relink-*")))
        correct = self.client.post(endpoint, files={"file": ("original.mp4", original_bytes)}, headers=HEADERS)
        self.assertEqual(correct.status_code, 200, correct.text)
        self.assertFalse(correct.json()["source_missing"])
        self.assertEqual(correct.json()["clips"][0], clip)
        saved = self.store.get(self.job["id"])
        self.assertEqual(saved["_stages"]["transcribe"]["input_version"], "original")
        self.assertEqual(self.client.get(correct.json()["source_video_url"]).content, original_bytes)

    def test_bundle_requires_a_real_current_mp4(self):
        clip = self.add_clip()
        self.store.clip(self.job["id"], clip["id"], export_revision=clip["revision"], _export_file="final.mp4")
        endpoint = f"/api/jobs/{self.job['id']}/bundle"
        self.assertEqual(self.client.get(endpoint).status_code, 409)
        export = self.folder / "final.mp4"
        export.touch()
        self.assertEqual(self.client.get(endpoint).status_code, 409)
        export.write_bytes(b"verified fixture")
        response = self.client.get(endpoint)
        self.assertEqual(response.status_code, 200, response.text if response.status_code != 200 else "")
        with ZipFile(BytesIO(response.content)) as bundle:
            mp4 = [name for name in bundle.namelist() if name.endswith(".mp4")]
            self.assertEqual(len(mp4), 1)
            self.assertEqual(bundle.read(mp4[0]), b"verified fixture")

    def test_resume_keeps_completed_checkpoints(self):
        self.store.checkpoint(self.job["id"], "transcribe", {"status": "complete", "input_version": "verified-fixture"})
        self.store.update(self.job["id"], status="cancelled")
        with patch.object(app.state.manager, "submit") as submit:
            response = self.client.post(f"/api/jobs/{self.job['id']}/resume", headers=HEADERS)
        self.assertEqual(response.status_code, 202)
        submit.assert_called_once()
        self.assertIn("transcribe", self.store.get(self.job["id"])["_stages"])

    def test_interrupted_job_recovery_does_not_mark_exports_failed(self):
        clip = self.add_clip()
        self.store.clip(self.job["id"], clip["id"], status="rendered", export_revision=1)
        self.store.update(self.job["id"], status="running")
        self.store.recover_interrupted()
        recovered = self.store.get(self.job["id"])
        self.assertEqual(recovered["status"], "interrupted")
        self.assertEqual(recovered["clips"][0]["status"], "rendered")
        self.assertEqual(recovered["clips"][0]["export_revision"], 1)

    def test_performance_requires_real_observation_window(self):
        entry = {"platform": "youtube", "posted_at": "2026-11-25T10:00:00+08:00", "measured_at": "2026-11-24T10:00:00+08:00", "views": 10}
        response = self.client.post("/api/analytics", json=entry, headers=HEADERS)
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
