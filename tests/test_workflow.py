"""Regression tests for editorial/media handoffs and worker recovery.

Each case owns a temporary database and project folder. Model responses and
encoding are mocked only at their external boundaries; transcript editing,
revision updates, persistence and the parent-disconnect watchdog are real.
The test module never changes os.environ or an existing project directory.
"""

from __future__ import annotations

import copy
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from pydantic import ValidationError

import config
import job_store
import main
import workflow
from config import atomic_json, read_json
from job_store import JobStore
from prompts import PROMPT_VERSION
from schemas import ClipPatch, Metadata, ScoreBreakdown, Settings, validate_transcript
from workflow import Runner, new_clip


class WorkflowRegressions(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="mindcut-workflow-tests-")
        self.addCleanup(self.temporary.cleanup)
        self.data = Path(self.temporary.name)
        self.settings = Settings(clip_count=1, remove_silence=False).model_dump()
        self.runtime = {
            "provider": "ollama", "base_url": "http://127.0.0.1:11434", "model": "test-model",
            "api_key": "", "timeout": 15, "max_tokens": 4096, "temperature": 0,
            "whisper_model": "test-whisper", "whisper_device": "cpu", "whisper_compute_type": "int8",
            "defaults": self.settings,
        }
        for module in (config, job_store, workflow):
            patcher = patch.object(module, "DATA_DIR", self.data)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(workflow, "runtime_settings", return_value=self.runtime)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.store = JobStore(self.data / "studio.sqlite3")
        patcher = patch.object(main, "store", return_value=self.store)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.job = self.store.create("Workflow fixture", "fixture.mp4", "upload", self.settings)
        self.folder = config.job_directory(self.job["id"])
        self.folder.mkdir(parents=True)
        self.source = self.folder / "source.mp4"
        # Deliberately not media: encoding and ingest are mocked in tests that
        # use this path. Real FFmpeg tests live in test_processor.py.
        self.source.write_bytes(b"unit-test-only-source")
        sentence = "This old opening will disappear. Pause before accepting a claim and inspect the evidence before you decide."
        self.words = [{"id": f"w{i:03}", "start": round(i * .7, 3), "end": round(i * .7 + .5, 3), "text": token} for i, token in enumerate(sentence.split())]
        atomic_json(self.folder / "transcript.json", {"words": self.words})
        self.candidate = {
            "id": "candidate-test-only", "start_word_id": self.words[0]["id"], "end_word_id": self.words[-1]["id"],
            "title": "Inspect the evidence", "theme": "Cognitive bias", "evidence": "This old opening will disappear.",
            "scores": {"hook": 20, "curiosity": 16, "emotion": 16, "clarity": 12, "payoff": 13},
            "reasons": {key: "Source-grounded test fixture." for key in ("hook", "curiosity", "emotion", "clarity", "payoff")},
            "confidence": "medium", "context_note": "Preserve the speaker's qualifications.",
        }
        self.clip = new_clip(self.job, self.candidate, self.words)
        self.clip.update({
            "revision": 3, "preview_revision": 3, "export_revision": 3,
            "status": "rendered", "qa": {"passed": True}, "_export_file": "previous-verified-export.mp4",
            "metadata": {**Metadata().model_dump(), "hook": "Pause Before You Accept Claims"},
        })
        self.store.update(self.job["id"], status="review", stage="review", clips=[self.clip],
                          source_info={"duration": 20, "width": 1280, "height": 720, "fps": 30, "has_audio": True},
                          _source_path=str(self.source), _source_hash="fixture-sha256", word_count=len(self.words))
        self.runner = Runner(self.job["id"])
        self.engine = MagicMock(name="explicit_test_model_boundary")
        self.runner.engine = self.engine

    def test_missing_link_reuses_exact_original_without_discarding_edits(self):
        identity = workflow.source_hash(self.source)
        media = self.source.read_bytes()
        self.source.unlink()
        self.store.update(self.job["id"], source_type="url", source_url="https://youtu.be/placeholder", _source_hash=identity)
        original_info = self.store.get(self.job["id"])["source_info"]

        def download(url, directory, progress):
            self.assertEqual(url, "https://youtu.be/placeholder")
            recovered = directory / "asset.mp4"
            recovered.write_bytes(media)
            return {"path": str(recovered), "title": "Changed title"}

        with patch("processor.download_video", side_effect=download), patch("processor.probe_media", return_value=original_info):
            restored = self.runner.ingest()
        self.assertEqual(restored.parent, self.folder)
        self.assertEqual(workflow.source_hash(restored), identity)
        current = self.store.get(self.job["id"])
        self.assertEqual(current["clips"][0], self.clip)
        self.assertEqual(current["name"], "Workflow fixture")

    def test_different_download_does_not_become_the_existing_projects_source(self):
        original_path = str(self.source)
        identity = workflow.source_hash(self.source)
        self.source.unlink()
        self.store.update(self.job["id"], source_type="url", source_url="https://youtu.be/placeholder", _source_hash=identity)
        original_info = self.store.get(self.job["id"])["source_info"]

        def download(_url, directory, _progress):
            other = directory / "different.mp4"
            other.write_bytes(b"different video")
            return {"path": str(other)}

        with patch("processor.download_video", side_effect=download), patch("processor.probe_media", return_value=original_info):
            with self.assertRaisesRegex(ValueError, "differs from the original"):
                self.runner.ingest()
        current = self.store.get(self.job["id"])
        self.assertEqual(current["_source_path"], original_path)
        self.assertEqual(current["_source_hash"], identity)
        self.assertEqual(current["clips"][0], self.clip)

    def test_render_copies_current_verified_output_and_keeps_export_if_copy_fails(self):
        output = self.folder / self.clip["_export_file"]
        output.write_bytes(b"already verified export fixture")
        destination = self.data / "saved videos"
        destination.mkdir()
        self.store.update(self.job["id"], _export_folder=str(destination.resolve()), _manual=True)
        self.runner.render("render")
        copies = list(destination.glob("*.mp4"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), output.read_bytes())
        self.assertEqual(self.store.get(self.job["id"])["status"], "completed")

        self.store.update(self.job["id"], _export_folder=str(self.data / "unavailable"))
        self.runner.render("render")
        result = self.store.get(self.job["id"])
        self.assertEqual(result["status"], "completed")
        self.assertTrue(any("could not be saved to the export folder" in warning for warning in result["warnings"]))
        self.assertTrue(output.is_file())

    def current_clip(self):
        return self.store.get(self.job["id"])["clips"][0]

    def generated_copy(self, hook="Look At Evidence Before Deciding"):
        return {
            **Metadata().model_dump(), "hook": hook, "tiktok_caption": "Which assumption would you question?",
            "youtube_title": "Pause and inspect the evidence",
            "model": "test-model", "provider": "ollama", "prompt_version": PROMPT_VERSION,
            "evidence_quote": "Pause before accepting a claim", "hook_support": "The approved passage directly supplies the hook's payoff.",
        }

    def test_generated_hook_invalidates_render_state_and_retains_provenance(self):
        self.engine.write_metadata.return_value = self.generated_copy()
        self.runner.generate_metadata(self.current_clip(), self.words, strict=True)
        updated = self.current_clip()
        self.assertEqual(updated["revision"], 4)
        self.assertEqual(updated["preview_revision"], 3)
        self.assertEqual(updated["export_revision"], 3)
        self.assertEqual(updated["status"], "pending")
        self.assertIsNone(updated["qa"])
        self.assertEqual(updated["_export_file"], "previous-verified-export.mp4")
        self.assertEqual(updated["_metadata_provenance"]["evidence_quote"], "Pause before accepting a claim")
        self.assertEqual(updated["_metadata_provenance"]["prompt_version"], PROMPT_VERSION)
        self.assertEqual(len(updated["_metadata_provenance"]["input_fingerprint"]), 64)
        # The same generated hook must not repeatedly stale the same render.
        self.runner.generate_metadata(updated, self.words, strict=True)
        self.assertEqual(self.current_clip()["revision"], 4)

    def test_generated_copy_does_not_invalidate_video_when_hook_is_not_burned_in(self):
        self.store.clip(self.job["id"], self.clip["id"], settings={**self.settings, "hook_overlay": False})
        self.engine.write_metadata.return_value = self.generated_copy()
        self.runner.generate_metadata(self.current_clip(), self.words, strict=True)
        updated = self.current_clip()
        self.assertEqual(updated["revision"], 3)
        self.assertEqual(updated["export_revision"], 3)
        self.assertEqual(updated["status"], "rendered")
        self.assertEqual(updated["qa"], {"passed": True})

    def test_user_copy_and_selections_survive_interrupted_analysis_until_explicit_regeneration(self):
        self.store.clip(self.job["id"], self.clip["id"], _metadata_done=False, _metadata_error="A previous model request failed.")
        # Saving copy alongside changed boundaries exercises the case in which
        # the new passage marks generated metadata stale after the user edit.
        main.update_clip(self.job["id"], self.clip["id"], ClipPatch(
            start_word_id="w005", metadata={"tiktok_caption": "My own carefully edited copy."}
        ))
        self.assertTrue(self.current_clip()["_metadata_user_edited"])
        self.assertFalse(self.current_clip()["_metadata_done"])
        self.store.update(self.job["id"], status="running", _selection_key="older-analysis-inputs")
        self.store.recover_interrupted()
        self.assertEqual(self.store.get(self.job["id"])["status"], "interrupted")
        with patch.object(self.runner, "ingest", return_value=self.source), \
             patch.object(self.runner, "transcript", return_value=self.words), \
             patch.object(self.runner, "render"), \
             patch.object(self.runner, "strategy"):
            self.runner.analyze()
        updated = self.current_clip()
        self.assertEqual(updated["id"], self.clip["id"])
        self.assertEqual(updated["start_word_id"], "w005")
        self.assertEqual(updated["metadata"]["tiktok_caption"], "My own carefully edited copy.")
        self.engine.write_metadata.assert_not_called()
        self.engine.scout.assert_not_called()
        self.engine.critique.assert_not_called()
        self.assertTrue(any("keeps your existing clip selections" in warning for warning in self.store.get(self.job["id"])["warnings"]))
        self.engine.write_metadata.return_value = self.generated_copy()
        self.runner.generate_metadata(updated, self.words, strict=True)
        self.assertFalse(self.current_clip()["_metadata_user_edited"])
        self.assertEqual(self.current_clip()["metadata"]["tiktok_caption"], "Which assumption would you question?")

    def test_posting_plan_receives_current_retained_words_and_suppresses_stale_score(self):
        main.update_clip(self.job["id"], self.clip["id"], ClipPatch(
            start_word_id="w005", excluded_word_ids=["w007"], word_overrides={"w005": "Wait"}
        ))
        self.engine.posting_plan.return_value = {"summary": "Explicit test plan.", "posts": [], "warnings": []}
        self.runner.strategy()
        self.engine.posting_plan.assert_called_once()
        supplied = self.engine.posting_plan.call_args.args[0][0]
        self.assertEqual(supplied["id"], self.clip["id"])
        self.assertEqual(supplied["evidence"], "Wait before a claim and inspect the evidence before you decide.")
        self.assertNotIn("old opening", supplied["evidence"])
        self.assertNotIn("accepting", supplied["evidence"])
        self.assertIsNone(supplied["score"])
        self.assertEqual(read_json(self.folder / "transcript.json")["words"][5]["text"], "Pause")

    def test_final_render_remains_locked_until_posting_advice_finishes(self):
        self.store.clip(self.job["id"], self.clip["id"], export_revision=None)

        def advice_while_worker_active():
            self.assertEqual(self.store.get(self.job["id"])["status"], "running")
            with self.assertRaises(HTTPException) as caught:
                main.idle_job(self.job["id"])
            self.assertEqual(caught.exception.status_code, 409)

        # Encoding QA is explicitly mocked here; this test verifies status
        # sequencing, not media validity (covered by real FFmpeg tests).
        def render_fixture(_source, _plan, output, *_args, **_kwargs):
            output.write_bytes(b"successful render fixture")
            return {"qa": {"passed": True}, "thumbnail_path": None, "srt_path": None, "subtitle_path": None}

        with patch("processor.render_clip", side_effect=render_fixture), \
             patch.object(self.runner, "strategy", side_effect=advice_while_worker_active) as strategy:
            self.runner.render("render", source=self.source, words=self.words)
        strategy.assert_called_once()
        self.assertEqual(self.store.get(self.job["id"])["status"], "completed")

    def test_clip_handoff_derives_score_and_timestamps_from_validated_source(self):
        candidate = {**copy.deepcopy(self.candidate), "score": 100, "source_start": 999, "source_end": 1000}
        ScoreBreakdown.model_validate(candidate["scores"])
        clip = new_clip(self.job, candidate, self.words)
        self.assertEqual(clip["score"], 77)
        self.assertEqual(clip["source_start"], self.words[0]["start"])
        self.assertEqual(clip["source_end"], self.words[-1]["end"])
        with self.assertRaises(ValidationError):
            ScoreBreakdown.model_validate({**candidate["scores"], "payoff": 16})
        with self.assertRaises(HTTPException):
            self.store.update(self.job["id"], status="running")
            main.update_clip(self.job["id"], self.clip["id"], ClipPatch(start_word_id="invented"))
        self.store.update(self.job["id"], status="review")
        with self.assertRaises(ValueError):
            main.update_clip(self.job["id"], self.clip["id"], ClipPatch(start_word_id="invented"))
        outside_source = [{**self.words[0], "end": 21}]
        with self.assertRaises(ValueError):
            validate_transcript(outside_source, duration=20)


@unittest.skipUnless(os.name == "posix", "This bounded process-group integration test exercises the POSIX watchdog path.")
class ParentDisconnectRegression(unittest.TestCase):
    @staticmethod
    def process_running(pid: int | None) -> bool:
        if not pid:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        proc_stat = Path(f"/proc/{pid}/stat")
        if proc_stat.exists():
            try:
                # A killed orphan may remain a zombie briefly before init reaps it.
                return proc_stat.read_text().rsplit(")", 1)[1].strip().split()[0] != "Z"
            except FileNotFoundError:
                return False
        result = subprocess.run(["ps", "-p", str(pid), "-o", "stat="], capture_output=True, text=True, timeout=3)
        return bool(result.stdout.strip()) and not result.stdout.strip().startswith("Z")

    def test_parent_pipe_disconnect_stops_worker_and_descendant(self):
        with tempfile.TemporaryDirectory(prefix="mindcut-watchdog-test-") as temporary:
            directory = Path(temporary)
            marker = directory / "ready.pid"
            code = """
import os, subprocess, sys, time
from pathlib import Path
import workflow
class WaitingRunner:
    def __init__(self, job_id):
        pass
    def run(self, action, clip_ids):
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(90)'])
        Path(os.environ['MINDCUT_WATCHDOG_MARKER']).write_text(str(child.pid))
        time.sleep(90)
workflow.Runner = WaitingRunner
sys.argv = ['workflow.py', 'a' * 32, 'analyze', '--watch-parent']
workflow.worker_main()
"""
            environment = {**os.environ, "MINDCUT_DATA_DIR": str(directory / "data"), "MINDCUT_WATCHDOG_MARKER": str(marker)}
            child = subprocess.Popen([sys.executable, "-c", code], cwd=str(config.ROOT), env=environment,
                                     stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                     start_new_session=True)
            descendant_pid = None
            try:
                deadline = time.monotonic() + 10
                while not marker.exists() and child.poll() is None and time.monotonic() < deadline:
                    time.sleep(.02)
                if not marker.exists():
                    child.kill()
                    _, error = child.communicate(timeout=3)
                    self.fail("Watchdog fixture did not become ready: " + error.decode(errors="replace")[:800])
                descendant_pid = int(marker.read_text())
                self.assertIsNone(child.poll())
                self.assertTrue(self.process_running(descendant_pid))
                # Closing the coordinator's pipe is exactly what parent death
                # does; it activates the production worker_main watchdog.
                child.stdin.close()
                returncode = child.wait(timeout=8)
                self.assertEqual(returncode, -signal.SIGTERM)
                deadline = time.monotonic() + 4
                while self.process_running(descendant_pid) and time.monotonic() < deadline:
                    time.sleep(.03)
                self.assertFalse(self.process_running(descendant_pid), "A worker descendant survived parent-pipe disconnection.")
            finally:
                if child.poll() is None or self.process_running(descendant_pid):
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
                if child.stdin and not child.stdin.closed:
                    child.stdin.close()
                if child.stderr:
                    child.stderr.close()


if __name__ == "__main__":
    unittest.main()
