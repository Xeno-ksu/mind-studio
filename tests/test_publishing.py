"""Transactional publishing regressions; every provider operation is a test double.

These tests never connect an account, upload an asset or publish a real post.
Temporary databases and files are isolated, and no environment variables change.
"""

from __future__ import annotations

import copy
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import config
from job_store import JobStore
from publishing import DuplicatePostError, PublishManager, PublishingError, PublishingStore, StaleExportError, _iso, _utc, recommend_slots
from publishing_provider import ProviderError
from schemas import Metadata, Settings
from workflow import new_clip


def channel(identity="youtube-one", platform="youtube"):
    return {"id": identity, "platform": platform, "name": identity, "organization_id": "test-organization", "connected": True, "automatic": True, "paused": False}


class SimulatedProcessCrash(BaseException):
    pass


class FakeProvider:
    """Explicitly fake network boundary with inspectable durable side effects."""
    def __init__(self):
        self.uploads = []
        self.submissions = []
        self.cancellations = []
        self.inspections = []
        self.metric_reads = []
        self.schedule_error = None
        self.cancel_error = None
        self.upload_callback = None
        self.schedule_callback = None
        self.cancel_callback = None
        self.schedule_state = "scheduled"
        self.schedule_due_override = None
        self.inspect_result = None
        self.metrics_result = None
        self.invalid_title = None

    def validate_payload(self, account, payload):
        if payload.get("title") == self.invalid_title and self.invalid_title is not None:
            raise ProviderError("This clip's reviewed title is invalid.")

    def upload_media(self, path, post_id):
        self.uploads.append((str(path), post_id))
        if self.upload_callback:
            self.upload_callback(post_id)
        return {"url": f"https://media.example.org/{post_id}.mp4", "key": post_id + ".mp4", "size": Path(path).stat().st_size}

    def schedule(self, account, media, payload, due_at):
        self.submissions.append(copy.deepcopy({"account": account, "media": media, "payload": payload, "due_at": due_at}))
        if self.schedule_callback:
            self.schedule_callback()
        if self.schedule_error:
            raise self.schedule_error
        return {"remote_id": f"remote-{len(self.submissions)}", "state": self.schedule_state, "due_at": self.schedule_due_override or due_at, "url": "https://publish.buffer.com/test-post"}

    def inspect(self, account, remote_id):
        self.inspections.append((account["id"], remote_id))
        return self.inspect_result or {"remote_id": remote_id, "state": "scheduled", "due_at": self.submissions[-1]["due_at"]}

    def cancel(self, account, remote_id):
        self.cancellations.append((account["id"], remote_id))
        if self.cancel_callback:
            self.cancel_callback()
        if self.cancel_error:
            raise self.cancel_error
        return {"remote_id": remote_id, "state": "cancelled"}

    def read_metrics(self, account, remote_id):
        self.metric_reads.append((account["id"], remote_id))
        return copy.deepcopy(self.metrics_result)


class PublishingFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="mindcut-publishing-tests-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        patcher = patch.object(config, "DATA_DIR", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.jobs = JobStore(self.root / "jobs.sqlite3")
        self.store = PublishingStore(self.root / "publishing.sqlite3")
        self.accounts = [channel(), channel("tiktok-one", "tiktok")]
        self.store.replace_accounts(self.accounts)
        self.cfg = {
            "buffer_api_key": "not-a-real-buffer-key", "storage_bucket": "test-media",
            "storage_access_key": "test-access", "storage_secret_key": "test-secret",
            "storage_public_url": "https://media.example.org", "timezone": "Asia/Manila",
            "min_gap_hours": 24, "experiment_hours": [12, 18, 21], "metric_window_hours": 48,
            "autopilot_enabled": False, "autopilot_account_ids": [], "autopilot_consent": False,
            "autopilot_enabled_at": None, "autopilot_payload": {"privacy": "public", "made_for_kids": False},
        }
        self.fake = FakeProvider()
        self.manager = PublishManager(self.store, self.jobs, lambda: self.cfg, provider_factory=lambda cfg: self.fake)
        self.job = self.jobs.create("Publishing fixture", "test.mp4", "upload", Settings().model_dump())
        self.folder = config.job_directory(self.job["id"])
        self.folder.mkdir(parents=True)
        self.words = [{"id": f"w{i}", "start": i, "end": i + .8, "text": token} for i, token in enumerate("Review the context before sharing a claim".split())]
        self.clip = new_clip(self.job, {"start_word_id": "w0", "end_word_id": "w6", "title": "Review the context"}, self.words, manual=True)
        self.qa = {"passed": True, "checks": {name: True for name in ("video", "audio", "duration", "codecs", "full_decode")},
                   "media": {"width": 1080, "height": 1920, "has_audio": True, "video_codec": "h264", "audio_codec": "aac", "duration": 6.8}}
        self.clip.update(export_revision=1, export_qa=copy.deepcopy(self.qa), qa=copy.deepcopy(self.qa), status="rendered", export_verified_at=_iso())
        self.clip["metadata"] = {**Metadata().model_dump(), "youtube_title": "Review the context", "youtube_description": "Read the full explanation. #Shorts", "tiktok_caption": "Check context before sharing.", "hashtags": ["#Psychology"]}
        filename = self.clip["id"] + "-r1-export.mp4"
        # A queue boundary fixture. Actual encoding/decoding is tested separately.
        (self.folder / filename).write_bytes(b"test-only-approved-export-bytes")
        self.clip["_export_file"] = filename
        self.jobs.update(self.job["id"], status="completed", clips=[self.clip])

    def enqueue(self, account_id="youtube-one", **kwargs):
        values = {"consent": True, "payload_overrides": {"made_for_kids": False}}
        values.update(kwargs)
        return self.manager.enqueue(self.job["id"], self.clip["id"], account_id, **values)

    def raw_post(self, **values):
        return {"job_id": self.job["id"], "clip_id": self.clip["id"], "account_id": "youtube-one", "platform": "youtube", "account_name": "Test channel", "title": "Test post", "due_at": _iso(datetime.now(timezone.utc) + timedelta(days=2)), "timezone": "Asia/Manila", "revision": 1, **values}


class QueueDurabilityTests(PublishingFixture):
    def test_duplicate_guard_survives_revision_changes_but_confirmed_cancel_releases_it(self):
        first = self.store.add(self.raw_post(status="scheduled", remote_id="remote-original", _remote_may_exist=True))
        with self.assertRaises(DuplicatePostError):
            self.store.add(self.raw_post(revision=2))
        self.store.update(first["id"], status="cancelled")
        replacement = self.store.add(self.raw_post(revision=2))
        self.assertNotEqual(first["id"], replacement["id"])

    def test_uncertain_or_remote_failed_post_keeps_duplicate_guard(self):
        first = self.store.add(self.raw_post(status="needs_review", _remote_may_exist=True))
        with self.assertRaises(DuplicatePostError):
            self.store.add(self.raw_post(revision=2))
        self.store.update(first["id"], status="failed")
        with self.assertRaises(DuplicatePostError):
            self.store.add(self.raw_post(revision=3))
        self.store.update(first["id"], _remote_may_exist=False)
        self.store.add(self.raw_post(revision=3))

    def test_batch_insert_rolls_back_every_row_on_duplicate(self):
        self.store.add(self.raw_post())
        with self.assertRaises(DuplicatePostError):
            self.store.add_many([self.raw_post(account_id="tiktok-one", platform="tiktok"), self.raw_post()])
        self.assertEqual(len(self.store.posts()), 1)

    def test_atomic_claim_across_independent_store_instances(self):
        self.store.add(self.raw_post())
        another = PublishingStore(self.store.path)
        barrier = threading.Barrier(2)
        def claim(store):
            barrier.wait(timeout=3)
            return store.claim_next()
        with ThreadPoolExecutor(max_workers=2) as workers:
            answers = list(workers.map(claim, [self.store, another]))
        self.assertEqual(sum(answer is not None for answer in answers), 1)
        self.assertEqual(self.store.posts()[0]["status"], "uploading")

    def test_interrupted_remote_submission_is_not_repeated_after_recovery(self):
        post = self.enqueue()
        self.fake.schedule_error = SimulatedProcessCrash()
        with self.assertRaises(SimulatedProcessCrash):
            self.manager.tick()
        before = self.store.get(post["id"])
        self.assertEqual(before["_stage"], "submitting")
        self.assertTrue(before["_remote_may_exist"])
        self.assertTrue(before["_media"]["url"].startswith("https://"))
        self.assertEqual(self.store.recover(), 1)
        self.assertEqual(self.store.get(post["id"])["status"], "needs_review")
        self.fake.schedule_error = None
        restarted = PublishManager(PublishingStore(self.store.path), self.jobs, lambda: self.cfg, provider_factory=lambda cfg: self.fake)
        restarted.tick()
        self.assertEqual(len(self.fake.submissions), 1)
        self.assertEqual(len(self.fake.uploads), 1)
        with self.assertRaises(DuplicatePostError):
            self.enqueue()

    def test_ambiguous_response_needs_review_and_no_blind_retry(self):
        post = self.enqueue()
        self.fake.schedule_error = ProviderError("The connection ended after submission.", uncertain=True)
        self.manager.tick()
        self.assertEqual(self.store.get(post["id"])["status"], "needs_review")
        self.manager.tick()
        self.manager.tick()
        self.assertEqual(len(self.fake.submissions), 1)
        self.assertNotEqual(self.manager.cancel(post["id"])["status"], "cancelled")
        with self.assertRaises(PublishingError):
            self.manager.refresh(post["id"])

    def test_stale_revision_and_changed_file_stop_before_upload(self):
        post = self.enqueue()
        self.jobs.clip(self.job["id"], self.clip["id"], revision=2)
        self.manager.tick()
        self.assertEqual(self.store.get(post["id"])["status"], "stale")
        self.assertEqual(self.fake.uploads, [])
        self.manager.cancel(post["id"])
        self.jobs.clip(self.job["id"], self.clip["id"], revision=1)
        again = self.enqueue()
        (self.folder / self.clip["_export_file"]).write_bytes(b"changed-on-disk-after-approval")
        self.manager.tick()
        self.assertEqual(self.store.get(again["id"])["status"], "stale")
        self.assertEqual(self.fake.submissions, [])

    def test_edit_during_upload_prevents_remote_schedule(self):
        post = self.enqueue()
        self.fake.upload_callback = lambda post_id: self.jobs.clip(self.job["id"], self.clip["id"], revision=2)
        self.manager.tick()
        self.assertEqual(self.store.get(post["id"])["status"], "stale")
        self.assertTrue(self.store.get(post["id"])["_media"])
        self.assertEqual(self.fake.submissions, [])

    def test_approved_copy_is_snapshotted_and_future_cloud_posts_are_not_polled(self):
        post = self.enqueue()
        metadata = {**self.clip["metadata"], "youtube_description": "A later local copy edit."}
        self.jobs.clip(self.job["id"], self.clip["id"], metadata=metadata)
        self.manager.tick()
        self.assertEqual(self.store.get(post["id"])["status"], "scheduled")
        self.assertEqual(self.fake.submissions[0]["payload"]["description"], self.clip["metadata"]["youtube_description"])
        self.manager.tick()
        self.assertEqual(self.fake.inspections, [])
        self.assertEqual(len(self.fake.submissions), 1)

    def test_confirmed_cloud_time_is_persisted_and_refresh_reconciles_again(self):
        post = self.enqueue()
        changed = _iso(_utc(post["due_at"]) + timedelta(hours=2))
        self.fake.schedule_due_override = changed
        self.manager.tick()
        saved = self.store.get(post["id"])
        self.assertEqual(saved["due_at"], changed)
        self.assertEqual(saved["_requested_due_at"], post["due_at"])
        self.assertEqual(saved["status"], "needs_review")
        changed_again = _iso(_utc(changed) + timedelta(hours=2))
        self.fake.inspect_result = {"remote_id": saved["remote_id"], "state": "scheduled", "due_at": changed_again}
        refreshed = self.manager.refresh(post["id"])
        self.assertEqual(refreshed["due_at"], changed_again)
        self.assertEqual(refreshed["status"], "scheduled")

    def test_published_post_never_reopens_or_resubmits(self):
        post = self.enqueue()
        self.manager.tick()
        remote_id = self.store.get(post["id"])["remote_id"]
        self.fake.inspect_result = {"remote_id": remote_id, "state": "published", "published_at": _iso()}
        self.manager.refresh(post["id"])
        self.fake.inspect_result = {"remote_id": remote_id, "state": "unknown"}
        self.assertEqual(self.manager.refresh(post["id"])["status"], "published")
        with self.assertRaises(PublishingError):
            self.manager.cancel(post["id"])
        self.manager.tick()
        self.assertEqual(len(self.fake.submissions), 1)

    def test_consent_explicit_audience_and_batch_preflight_are_required(self):
        for overrides in ({"consent": False}, {"payload_overrides": {}}):
            with self.assertRaises(PublishingError):
                self.enqueue(**overrides)
        with self.assertRaises(PublishingError):
            self.manager.enqueue_many(self.job["id"], self.clip["id"], ["youtube-one", "unknown"], consent=True, payload_overrides={"made_for_kids": False})
        self.assertEqual(self.store.posts(), [])
        self.assertEqual(self.fake.uploads, [])

    def test_unverified_or_preview_qa_is_not_publishable(self):
        for qa in ({"passed": True}, {**self.qa, "media": {**self.qa["media"], "width": 360, "height": 640}}):
            self.jobs.clip(self.job["id"], self.clip["id"], export_qa=qa, qa=qa)
            with self.assertRaises(StaleExportError):
                self.enqueue()
        self.jobs.clip(self.job["id"], self.clip["id"], export_qa=self.qa, qa={"passed": False})
        self.assertEqual(self.enqueue()["status"], "queued")

    def test_cancellation_during_upload_or_submission_never_resubmits(self):
        post = self.enqueue()
        self.fake.upload_callback = lambda post_id: self.manager.cancel(post_id)
        self.manager.tick()
        self.assertEqual(self.store.get(post["id"])["status"], "cancelled")
        self.assertEqual(self.fake.submissions, [])
        self.fake.upload_callback = None
        second = self.enqueue()
        self.fake.schedule_callback = lambda: self.manager.cancel(second["id"])
        self.manager.tick()
        self.assertEqual(self.store.get(second["id"])["status"], "cancelled")
        self.assertEqual(len(self.fake.submissions), 1)
        self.assertEqual(len(self.fake.cancellations), 1)

    def test_concurrent_remote_cancellation_is_claimed_once(self):
        post = self.enqueue()
        self.manager.tick()
        entered, release = threading.Event(), threading.Event()
        def block():
            entered.set()
            if not release.wait(timeout=4):
                raise RuntimeError("Test cancellation did not unblock.")
        self.fake.cancel_callback = block
        with ThreadPoolExecutor(max_workers=1) as executor:
            first = executor.submit(self.manager.cancel, post["id"])
            self.assertTrue(entered.wait(timeout=2))
            try:
                self.manager.cancel(post["id"])
            finally:
                release.set()
            self.assertEqual(first.result(timeout=3)["status"], "cancelled")
        self.assertEqual(len(self.fake.cancellations), 1)

    def test_restart_during_remote_cancellation_requires_conclusive_status_before_retry(self):
        post = self.enqueue()
        self.manager.tick()
        post_id = post["id"]
        self.fake.cancel_error = SimulatedProcessCrash()
        with self.assertRaises(SimulatedProcessCrash):
            self.manager.cancel(post_id)
        self.assertEqual(self.store.recover(), 1)
        recovered = self.store.get(post_id)
        self.assertEqual(recovered["status"], "needs_review")
        self.assertEqual(recovered["_stage"], "cancellation_uncertain")
        self.assertEqual(recovered["remote_id"], "remote-1")
        self.manager.cancel(post_id)
        self.assertEqual(len(self.fake.cancellations), 1)
        with self.assertRaises(DuplicatePostError):
            self.enqueue()

        self.fake.inspect_result = {"remote_id": "remote-1", "state": "unknown"}
        self.assertEqual(self.manager.refresh(post_id)["_stage"], "cancellation_uncertain")
        self.fake.inspect_result = {"remote_id": "remote-1", "state": "scheduled", "due_at": post["due_at"]}
        self.assertEqual(self.manager.refresh(post_id)["status"], "scheduled")
        self.assertEqual(len(self.fake.cancellations), 1)
        self.fake.cancel_error = None
        self.assertEqual(self.manager.cancel(post_id)["status"], "cancelled")
        self.assertEqual(self.fake.cancellations, [(post["account_id"], "remote-1")] * 2)

    def test_confirmed_publication_resolves_interrupted_cancellation_without_mutation(self):
        post = self.enqueue()
        self.manager.tick()
        self.store.begin_cancellation(post["id"])
        self.assertEqual(self.store.recover(), 1)
        self.fake.inspect_result = {"remote_id": "remote-1", "state": "published"}
        refreshed = self.manager.refresh(post["id"])
        self.assertEqual(refreshed["status"], "published")
        self.assertEqual(refreshed["remote_id"], "remote-1")
        self.assertEqual(self.fake.cancellations, [])
        with self.assertRaises(DuplicatePostError):
            self.enqueue()

    def test_reschedule_changes_only_unclaimed_posts_and_keeps_dedupe_identity(self):
        queued = self.enqueue()
        new_time = _iso(datetime.now(timezone.utc) + timedelta(days=3))
        changed = self.manager.reschedule(queued["id"], new_time)
        self.assertEqual(changed["due_at"], new_time)
        self.assertEqual(changed["_requested_due_at"], new_time)
        self.assertEqual(changed["_file_sha256"], queued["_file_sha256"])
        self.assertEqual(changed["_payload"], queued["_payload"])
        self.assertEqual(changed["id"], queued["id"])
        with self.assertRaises(DuplicatePostError):
            self.enqueue(due_at=_iso(datetime.now(timezone.utc) + timedelta(days=10)))
        self.store.claim_next()
        with self.assertRaisesRegex(PublishingError, "has not begun uploading"):
            self.manager.reschedule(queued["id"], _iso(datetime.now(timezone.utc) + timedelta(days=5)))
        self.assertEqual(self.fake.submissions, [])

    def test_automatic_status_checks_have_daily_and_total_caps(self):
        current = datetime.now(timezone.utc)
        due = _iso(current - timedelta(hours=3))
        post = self.store.add(self.raw_post(status="scheduled", remote_id="bounded-read", _account=self.accounts[0],
                                          due_at=due, _next_refresh_at=due, _refresh_attempts=8, _remote_may_exist=True))
        self.fake.inspect_result = {"remote_id": "bounded-read", "state": "scheduled", "due_at": due}
        self.manager._poll_one(self.cfg, current)
        self.assertEqual(self.fake.inspections, [])
        self.store.update(post["id"], _refresh_attempts=2, _refresh_day=current.date().isoformat(), _refresh_day_count=6)
        self.manager._poll_one(self.cfg, current)
        self.assertEqual(self.fake.inspections, [])
        self.store.update(post["id"], _refresh_day_count=5)
        self.manager._poll_one(self.cfg, current)
        self.assertEqual(len(self.fake.inspections), 1)
        self.assertEqual(self.store.get(post["id"])["_refresh_day_count"], 6)


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 26, 2, tzinfo=timezone.utc)
        self.account = channel()
        self.cfg = {"timezone": "Asia/Manila", "min_gap_hours": 24, "experiment_hours": [12, 18, 21], "metric_window_hours": 48}

    def observations(self, hour, count, views, account_id="youtube-one", platform="youtube", window=48):
        zone = ZoneInfo("Asia/Manila")
        return [{"account_id": account_id, "platform": platform, "published_at": (datetime(2026, 10, 1, hour, tzinfo=zone) + timedelta(days=i)).isoformat(), "window_hours": window, "views": views + i, "source": "manual"} for i in range(count)]

    def test_small_sample_rotates_experiments_and_preserves_channel_gap(self):
        slots = recommend_slots([self.account], [], [], self.cfg, count=3, now=self.now)
        local_hours = [_utc(slot["due_at"]).astimezone(ZoneInfo("Asia/Manila")).hour for slot in slots]
        self.assertEqual(local_hours, [12, 18, 21])
        self.assertTrue(all(slot["confidence"] == "low" for slot in slots))
        self.assertTrue(all(_utc(slot["due_at"]) >= self.now + timedelta(minutes=30) for slot in slots))
        for left, right in zip(slots, slots[1:]):
            self.assertGreaterEqual((_utc(right["due_at"]) - _utc(left["due_at"])).total_seconds(), 24 * 3600)

    def test_ranking_never_mixes_accounts_platforms_or_observation_windows(self):
        unrelated = self.observations(21, 12, 100000, account_id="someone-else") + self.observations(21, 12, 200000, platform="tiktok") + self.observations(21, 12, 300000, window=24)
        slot = recommend_slots([self.account], unrelated, [], self.cfg, now=self.now)[0]
        self.assertEqual(slot["confidence"], "low")
        self.assertEqual(slot["sample_size"], 0)
        qualified = self.observations(12, 6, 100) + self.observations(21, 6, 1000)
        informed = recommend_slots([self.account], qualified + unrelated, [], self.cfg, now=self.now)[0]
        self.assertEqual(informed["confidence"], "medium")
        self.assertEqual(_utc(informed["due_at"]).astimezone(ZoneInfo("Asia/Manila")).hour, 21)
        self.assertEqual(informed["sample_size"], 6)

    def test_twelve_observations_without_per_hour_support_remain_experimental(self):
        entries = sum((self.observations(hour, 2, 100) for hour in (10, 12, 14, 16, 18, 21)), [])
        slot = recommend_slots([self.account], entries, [], self.cfg, now=self.now)[0]
        self.assertEqual(slot["sample_size"], 12)
        self.assertEqual(slot["confidence"], "low")

    def test_duplicate_observations_and_ambiguous_provider_zeros_do_not_create_evidence(self):
        one = self.observations(12, 1, 100)[0]
        entries = [dict(one) for _ in range(12)]
        slot = recommend_slots([self.account], entries, [], self.cfg, now=self.now)[0]
        self.assertEqual(slot["sample_size"], 1)
        self.assertEqual(slot["confidence"], "low")

    def test_daylight_saving_nonexistent_hour_is_not_invented(self):
        cfg = {**self.cfg, "timezone": "America/New_York", "experiment_hours": [2]}
        now = datetime(2026, 3, 8, 5, tzinfo=timezone.utc)
        slot = recommend_slots([self.account], [], [], cfg, now=now)[0]
        local = _utc(slot["due_at"]).astimezone(ZoneInfo("America/New_York"))
        self.assertEqual((local.day, local.hour), (9, 2))


class AutopilotAndMetricsTests(PublishingFixture):
    def enable_autopilot(self):
        self.current = datetime.now(timezone.utc)
        self.enabled = self.current - timedelta(minutes=10)
        self.cfg.update(autopilot_enabled=True, autopilot_consent=True, autopilot_enabled_at=_iso(self.enabled), autopilot_account_ids=["youtube-one"])
        self.jobs.update(self.job["id"], created_at=_iso(self.enabled + timedelta(minutes=1)))

    def test_autopilot_excludes_old_projects_and_never_retries_cancelled_history(self):
        self.enable_autopilot()
        self.jobs.update(self.job["id"], created_at=_iso(self.enabled - timedelta(minutes=1)))
        self.manager._autopilot(self.cfg, self.current)
        self.assertEqual(self.store.posts(), [])
        self.jobs.update(self.job["id"], created_at=_iso(self.enabled + timedelta(minutes=1)))
        self.manager._autopilot(self.cfg, self.current + timedelta(seconds=31))
        self.assertEqual(len(self.store.posts()), 1)
        self.manager.cancel(self.store.posts()[0]["id"])
        self.jobs.clip(self.job["id"], self.clip["id"], revision=2, export_revision=2, export_verified_at=_iso())
        self.manager._autopilot(self.cfg, self.current + timedelta(seconds=62))
        self.assertEqual(len(self.store.posts()), 1)

    def test_invalid_autopilot_clip_does_not_block_later_clips_and_error_clears_when_fixed(self):
        self.enable_autopilot()
        bad = copy.deepcopy(self.clip)
        bad["id"] = "another-clip"
        bad["title"] = "Problem clip"
        bad["metadata"]["youtube_title"] = "Reject this title"
        self.fake.invalid_title = "Reject this title"
        self.jobs.update(self.job["id"], clips=[bad, self.clip])
        self.manager._autopilot(self.cfg, self.current)
        self.assertEqual(len(self.store.posts()), 1)
        self.assertEqual(self.store.posts()[0]["clip_id"], self.clip["id"])
        self.assertIn("Problem clip", self.manager.last_error)
        self.jobs.clip(self.job["id"], bad["id"], metadata={**bad["metadata"], "youtube_title": "A valid reviewed title"})
        self.manager._autopilot(self.cfg, self.current + timedelta(seconds=31))
        self.assertEqual(len(self.store.posts()), 2)
        self.assertIsNone(self.manager.last_error)

    def published_post(self):
        current = datetime.now(timezone.utc)
        published = current - timedelta(hours=48)
        return self.store.add(self.raw_post(status="published", remote_id="metric-remote", _account=self.accounts[0], _remote_may_exist=True,
                                           published_at=_iso(published), due_at=_iso(published), _metric_window_hours=48)), current

    def test_metrics_use_actual_collection_time_not_query_time(self):
        post, current = self.published_post()
        self.fake.metrics_result = {"views": 1000, "published_at": post["published_at"], "metrics_updated_at": _iso(current - timedelta(hours=12)), "observed_at": _iso(current)}
        self.manager._capture_one_metric(self.cfg, current)
        self.assertEqual(self.store.metrics(), [])
        self.assertEqual(self.store.get(post["id"])["metrics_status"], "awaiting_snapshot")
        self.fake.metrics_result = {"views": 1200, "likes": 0, "comments": None, "shares": 4, "zero_value_caveat": True,
                                    "published_at": post["published_at"], "metrics_updated_at": _iso(current + timedelta(minutes=14)), "observed_at": _iso(current + timedelta(minutes=16))}
        self.manager._capture_one_metric(self.cfg, current + timedelta(minutes=16))
        metric = self.store.metrics()[0]
        self.assertEqual(metric["source"], "buffer_experimental")
        self.assertEqual(metric["views"], 1200)
        self.assertIsNone(metric["likes"])
        self.assertIsNone(metric["comments"])
        self.assertEqual(metric["shares"], 4)
        self.assertEqual(self.store.get(post["id"])["metrics_status"], "captured")

    def test_unknown_or_ambiguous_zero_views_are_not_fabricated(self):
        post, current = self.published_post()
        self.fake.metrics_result = {"views": 0, "zero_value_caveat": True, "published_at": post["published_at"], "metrics_updated_at": _iso(current)}
        self.manager._capture_one_metric(self.cfg, current)
        self.assertEqual(self.store.metrics(), [])
        self.assertEqual(self.store.get(post["id"])["metrics_status"], "unknown_values")

    def test_unavailable_metrics_are_bounded_and_can_recover_inside_window(self):
        post, current = self.published_post()
        self.fake.metrics_result = None
        self.manager._capture_one_metric(self.cfg, current)
        self.manager._capture_one_metric(self.cfg, current + timedelta(minutes=1))
        self.assertEqual(len(self.fake.metric_reads), 1)
        self.assertEqual(self.store.get(post["id"])["metrics_status"], "awaiting_snapshot")
        self.fake.metrics_result = {"views": 100, "published_at": post["published_at"], "metrics_updated_at": _iso(current + timedelta(minutes=15))}
        self.manager._capture_one_metric(self.cfg, current + timedelta(minutes=16))
        self.assertEqual(len(self.store.metrics()), 1)
        self.assertEqual(len(self.fake.metric_reads), 2)

    def test_old_lifetime_metrics_are_not_relabelled_after_window_missed(self):
        post, current = self.published_post()
        self.manager._capture_one_metric(self.cfg, current + timedelta(hours=2))
        self.assertEqual(self.fake.metric_reads, [])
        self.assertEqual(self.store.get(post["id"])["metrics_status"], "missed_window")

    def test_metric_polling_stops_after_five_attempts_and_rejects_future_snapshots(self):
        post, current = self.published_post()
        target = _utc(post["published_at"]) + timedelta(hours=48)
        for attempt in range(5):
            self.manager._capture_one_metric(self.cfg, target - timedelta(minutes=30) + timedelta(minutes=15 * attempt))
        self.assertEqual(len(self.fake.metric_reads), 5)
        self.manager._capture_one_metric(self.cfg, target + timedelta(minutes=30))
        self.assertEqual(len(self.fake.metric_reads), 5)
        self.assertEqual(self.store.get(post["id"])["metrics_status"], "unavailable")
        self.store.update(post["id"], metrics_status="awaiting_snapshot", _metric_attempts=0, _next_metric_check_at=None)
        self.fake.metrics_result = {"views": 100, "published_at": post["published_at"], "metrics_updated_at": _iso(target + timedelta(minutes=20))}
        self.manager._capture_one_metric(self.cfg, target)
        self.assertEqual(self.store.metrics(), [])
        self.assertIn("future collection", self.store.get(post["id"])["metrics_note"])


if __name__ == "__main__":
    unittest.main()
