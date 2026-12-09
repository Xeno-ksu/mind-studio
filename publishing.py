"""Durable, opt-in publishing through a confirmed cloud scheduling provider.

The local queue is transactional. A remote mutation is attempted at most once
unless the user first resolves/cancels it. Uncertain submissions remain visible
for review rather than risking a duplicate social post after a crash.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import sqlite3
import statistics
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from config import job_directory

STATUSES = {"queued", "uploading", "scheduled", "published", "draft", "failed", "needs_review", "cancelled", "stale"}
SECRET_FIELDS = {"buffer_api_key", "storage_access_key", "storage_secret_key"}
MIN_LEAD = timedelta(minutes=30)
METRIC_TOLERANCE = timedelta(minutes=30)
POLL_BACKOFF = (600, 1800, 3600, 10800, 21600, 43200, 86400)


class PublishingError(ValueError):
    """An actionable local publishing precondition or queue error."""


class DuplicatePostError(PublishingError):
    """A clip already has an unresolved or accepted post for this channel."""


class StaleExportError(PublishingError):
    """The queued snapshot no longer matches the current verified export."""


def _utc(value: str | datetime, label="Time") -> datetime:
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError, OverflowError) as exc:
        raise PublishingError(f"{label} must be an ISO timestamp with a timezone offset.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise PublishingError(f"{label} must include an explicit timezone offset.")
    return parsed.astimezone(timezone.utc)


def _iso(value: datetime | None = None) -> str:
    return (value or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _safe_error(error: Exception | str, config: dict) -> str:
    text = str(error)
    for key in SECRET_FIELDS:
        secret = config.get(key)
        if isinstance(secret, str) and secret:
            text = text.replace(secret, "[redacted]")
    text = re.sub(r"(?i)(bearer\s+)[^\s,\"'}]+", r"\1[redacted]", text)
    return text[:1200]


def post_provider(post: dict) -> str:
    return "youtube" if post.get("_account", {}).get("provider") == "youtube" else "buffer"


def can_reschedule_post(post: dict) -> bool:
    return (
        post.get("status") == "queued" and post.get("_stage") == "queued"
        and not any(post.get(key) for key in ("remote_id", "_remote_may_exist", "_native_session", "_cancel_requested"))
        and not (post_provider(post) == "youtube" and post.get("_payload", {}).get("privacy") == "private")
    )


def _active_guard(post: dict) -> int:
    if post["status"] == "cancelled":
        return 0
    if post["status"] == "failed" and not post.get("remote_id") and not post.get("_remote_may_exist"):
        return 0
    return 1


def _occupies_slot(post: dict) -> bool:
    if post.get("status") in {"cancelled", "stale"}:
        return False
    return not (post.get("status") == "failed" and not post.get("remote_id") and not post.get("_remote_may_exist"))


class PublishingStore:
    """SQLite-backed channel cache, outbox and comparable metric observations."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as con:
            con.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS publishing_accounts(id TEXT PRIMARY KEY, record TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS publishing_posts(
                    id TEXT PRIMARY KEY, job_id TEXT NOT NULL, clip_id TEXT NOT NULL, account_id TEXT NOT NULL,
                    status TEXT NOT NULL, due_at TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    dedupe_active INTEGER NOT NULL, record TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS publishing_unique_active_clip
                    ON publishing_posts(job_id, clip_id, account_id) WHERE dedupe_active=1;
                CREATE INDEX IF NOT EXISTS publishing_queue ON publishing_posts(status, due_at, created_at);
                CREATE TABLE IF NOT EXISTS publishing_metrics(
                    id TEXT PRIMARY KEY, account_id TEXT NOT NULL, platform TEXT NOT NULL,
                    published_at TEXT NOT NULL, window_hours REAL NOT NULL, record TEXT NOT NULL,
                    UNIQUE(account_id, platform, published_at, window_hours)
                );
            """)

    @contextmanager
    def _connection(self):
        con = sqlite3.connect(self.path, timeout=30)
        con.execute("PRAGMA busy_timeout=30000")
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    @staticmethod
    def _read(con, post_id):
        row = con.execute("SELECT record FROM publishing_posts WHERE id=?", (post_id,)).fetchone()
        if row is None:
            raise KeyError("Publishing entry not found.")
        return json.loads(row[0])

    @staticmethod
    def _save(con, post):
        if post.get("status") not in STATUSES:
            raise PublishingError("Unknown publishing status.")
        post["updated_at"] = _iso()
        con.execute("UPDATE publishing_posts SET status=?, due_at=?, updated_at=?, dedupe_active=?, record=? WHERE id=?", (
            post["status"], post["due_at"], post["updated_at"], _active_guard(post), json.dumps(post, allow_nan=False), post["id"],
        ))
        return copy.deepcopy(post)

    def accounts(self) -> list[dict]:
        with self._connection() as con:
            rows = con.execute("SELECT record FROM publishing_accounts ORDER BY id").fetchall()
        return sorted((json.loads(row[0]) for row in rows), key=lambda account: (account.get("platform", ""), account.get("name", "")))

    def replace_accounts(self, rows: list[dict], provider=None):
        cleaned = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or row.get("platform") not in {"youtube", "tiktok"} or not isinstance(row.get("id"), str) or not row["id"]:
                raise PublishingError("Only actual supported provider channel records can be cached.")
            if row["id"] in seen:
                raise PublishingError("The provider returned a duplicate channel ID.")
            seen.add(row["id"])
            cleaned.append(copy.deepcopy(row))
            cleaned[-1]["last_synced_at"] = _iso()
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            if provider is None:
                con.execute("DELETE FROM publishing_accounts")
            elif provider == "buffer":
                con.execute("DELETE FROM publishing_accounts WHERE coalesce(json_extract(record,'$.provider'),'buffer') = 'buffer'")
            con.executemany("INSERT OR REPLACE INTO publishing_accounts(id,record) VALUES(?,?)", [(row["id"], json.dumps(row, allow_nan=False)) for row in cleaned])
        return cleaned

    def posts(self, limit=2000) -> list[dict]:
        with self._connection() as con:
            rows = con.execute("SELECT record FROM publishing_posts ORDER BY created_at DESC, id DESC LIMIT ?", (max(1, min(int(limit), 100000)),)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def get(self, post_id: str) -> dict:
        with self._connection() as con:
            return self._read(con, post_id)

    def has_history(self, job_id, clip_id, account_id) -> bool:
        with self._connection() as con:
            return con.execute("SELECT 1 FROM publishing_posts WHERE job_id=? AND clip_id=? AND account_id=? LIMIT 1", (job_id, clip_id, account_id)).fetchone() is not None

    def add(self, post: dict) -> dict:
        return self.add_many([post])[0]

    def add_many(self, posts: list[dict], min_gap_hours: float | None = None) -> list[dict]:
        if not posts or len(posts) > 20:
            raise PublishingError("Queue between 1 and 20 channel posts at a time.")
        prepared = []
        for raw in posts:
            value = copy.deepcopy(raw)
            for key in ("job_id", "clip_id", "account_id", "platform"):
                if not isinstance(value.get(key), str) or not value[key]:
                    raise PublishingError(f"A publishing entry requires {key}.")
            if value["platform"] not in {"youtube", "tiktok"}:
                raise PublishingError("Only YouTube and TikTok channels are supported.")
            value.setdefault("id", uuid.uuid4().hex)
            value.setdefault("status", "queued")
            value.setdefault("created_at", _iso())
            value["updated_at"] = _iso()
            value["due_at"] = _iso(_utc(value.get("due_at"), "Scheduled time"))
            value.setdefault("remote_id", None)
            value.setdefault("url", None)
            value.setdefault("error", None)
            value.setdefault("_stage", "queued")
            value.setdefault("_remote_may_exist", False)
            if value["status"] not in STATUSES:
                raise PublishingError("Unknown publishing status.")
            prepared.append(value)
        try:
            with self._connection() as con:
                con.execute("BEGIN IMMEDIATE")
                existing = [json.loads(row[0]) for row in con.execute("SELECT record FROM publishing_posts").fetchall()] if min_gap_hours is not None else []
                for value in prepared:
                    if min_gap_hours is not None:
                        due = _utc(value["due_at"])
                        for other in existing:
                            if other["account_id"] == value["account_id"] and _occupies_slot(other) and abs((due - _utc(other["due_at"])).total_seconds()) < float(min_gap_hours) * 3600 - .01:
                                raise PublishingError("That channel already has a nearby post. Choose another time or refresh the automatic recommendations.")
                    con.execute("INSERT INTO publishing_posts VALUES(?,?,?,?,?,?,?,?,?,?)", (
                        value["id"], value["job_id"], value["clip_id"], value["account_id"], value["status"], value["due_at"], value["created_at"], value["updated_at"], _active_guard(value), json.dumps(value, allow_nan=False),
                    ))
                    existing.append(value)
        except sqlite3.IntegrityError as exc:
            raise DuplicatePostError("This clip already has a queued, accepted or unresolved post for that channel. Review or cancel it before creating another.") from exc
        return prepared

    def update(self, post_id: str, **values) -> dict:
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            post = self._read(con, post_id)
            if any(key in values and values[key] != post.get(key) for key in ("id", "job_id", "clip_id", "account_id")):
                raise PublishingError("A publishing entry's source and channel identity cannot change.")
            post.update(copy.deepcopy(values))
            return self._save(con, post)

    def reschedule(self, post_id: str, due_at: datetime, min_gap_hours: float) -> dict:
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            post = self._read(con, post_id)
            if not can_reschedule_post(post):
                raise PublishingError("Only a local post that has not begun uploading can be rescheduled here.")
            rows = con.execute("SELECT record FROM publishing_posts WHERE account_id=? AND id<>?",
                               (post["account_id"], post_id)).fetchall()
            for (record,) in rows:
                other = json.loads(record)
                if _occupies_slot(other) and abs((due_at - _utc(other["due_at"])).total_seconds()) < min_gap_hours * 3600 - .01:
                    raise PublishingError("That channel already has a nearby post. Choose another time.")
            when = _iso(due_at)
            post.update(due_at=when, _requested_due_at=when, reason="Time explicitly changed by you.",
                        confidence="user_selected")
            return self._save(con, post)

    def claim_next(self) -> dict | None:
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT id FROM publishing_posts WHERE status='queued' ORDER BY due_at, created_at, id LIMIT 1").fetchone()
            if row is None:
                return None
            post = self._read(con, row[0])
            post.update(status="uploading", _stage="validating", _claimed_at=_iso())
            return self._save(con, post)

    def begin_submission(self, post_id: str) -> dict | None:
        """Atomically arbitrate cancellation versus the first remote mutation."""
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            post = self._read(con, post_id)
            resumable = post.get("_native_session") and post.get("_account", {}).get("provider") == "youtube"
            if post["status"] != "uploading" or post.get("_cancel_requested") or (post.get("_remote_may_exist") and not resumable):
                return None
            post.update(_stage="submitting", _submission_started_at=_iso(), _remote_may_exist=True)
            return self._save(con, post)

    def request_cancel(self, post_id: str) -> dict:
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            post = self._read(con, post_id)
            if post["status"] == "published":
                raise PublishingError("This post is already published. Manage published content on the social platform itself.")
            if post["status"] == "cancelled":
                return post
            post["_cancel_requested"] = True
            if not post.get("remote_id") and not post.get("_remote_may_exist"):
                post.update(status="cancelled", error=None, _stage="cancelled_local")
            elif not post.get("remote_id"):
                post["error"] = "Cancellation requested. A remote submission may already exist; wait for confirmation or review the channel in Buffer."
            return self._save(con, post)

    def begin_cancellation(self, post_id: str) -> dict | None:
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            post = self._read(con, post_id)
            if (post["status"] in {"published", "cancelled"} or not post.get("remote_id")
                    or post.get("_stage") in {"cancelling", "cancellation_uncertain"}):
                return None
            post.update(_stage="cancelling", _cancellation_attempt=uuid.uuid4().hex)
            return self._save(con, post)

    def apply_inspection(self, post_id: str, expected_cancel_attempt: str | None = None, **values) -> dict:
        """A late read cannot undo a newer cancellation or publication."""
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            post = self._read(con, post_id)
            if (post["status"] == "cancelled" or post.get("_stage") == "cancelling"
                    or post.get("_cancellation_attempt") != expected_cancel_attempt):
                return post
            if post["status"] == "published" and values.get("status") not in (None, "published"):
                values["status"] = "published"
                values["_next_refresh_at"] = None
            post.update(copy.deepcopy(values))
            return self._save(con, post)

    def recover(self) -> int:
        recovered = 0
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            # A cancellation may also have been interrupted after cloud acceptance.
            candidates = con.execute("""
                SELECT id FROM publishing_posts
                WHERE status='uploading' OR (
                    status NOT IN ('published','cancelled') AND json_extract(record,'$._stage')='cancelling'
                )
            """).fetchall()
            for (post_id,) in candidates:
                post = self._read(con, post_id)
                if post.get("_stage") == "cancelling":
                    post.update(status="needs_review", _stage="cancellation_uncertain", _next_refresh_at=None,
                                error="Cancellation was interrupted. Refresh this post at its provider before trying again.",
                                _recovered_at=_iso())
                elif post["status"] == "uploading" and post.get("_native_session") and not post.get("_cancel_requested"):
                    post.update(status="queued", error=None, _stage="upload_resuming", _recovered_at=_iso())
                else:
                    post.update(status="needs_review", error="The local process stopped during publishing. Completed upload checkpoints were preserved. Review or refresh the provider before retrying.", _recovered_at=_iso())
                self._save(con, post)
                recovered += 1
        return recovered

    def metrics(self, limit=5000) -> list[dict]:
        with self._connection() as con:
            rows = con.execute("SELECT record FROM publishing_metrics ORDER BY published_at DESC LIMIT ?", (max(1, min(int(limit), 100000)),)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def add_metric(self, values: dict) -> dict:
        value = copy.deepcopy(values)
        account = next((item for item in self.accounts() if item["id"] == value.get("account_id")), None)
        if account is None or account["platform"] != value.get("platform"):
            raise PublishingError("Choose a connected channel matching this observation's platform.")
        value["published_at"] = _iso(_utc(value.get("published_at"), "Actual publication time"))
        window = value.get("window_hours")
        if type(window) not in (int, float) or not math.isfinite(window) or not 1 <= window <= 720:
            raise PublishingError("Observation window must be between 1 and 720 hours.")
        value["window_hours"] = float(window)
        if _utc(value["published_at"]) + timedelta(hours=float(window)) > datetime.now(timezone.utc) + METRIC_TOLERANCE:
            raise PublishingError("This observation window has not elapsed yet.")
        for key in ("views", "likes", "comments", "shares"):
            metric = value.get(key)
            if metric is not None and (type(metric) is not int or not 0 <= metric <= 10**15):
                raise PublishingError(f"{key} must be a nonnegative count, or unknown.")
            value[key] = metric
        value["source"] = value.get("source", "manual")
        if value["source"] not in {"manual", "buffer_experimental"}:
            raise PublishingError("Unknown observation source.")
        if value.get("observed_at"):
            value["observed_at"] = _iso(_utc(value["observed_at"], "Observation time"))
            if _utc(value["observed_at"]) < _utc(value["published_at"]):
                raise PublishingError("An observation cannot precede publication.")
        if value.get("metrics_updated_at"):
            collected = _utc(value["metrics_updated_at"], "Metrics collection time")
            value["metrics_updated_at"] = _iso(collected)
            value["elapsed_hours"] = round((collected - _utc(value["published_at"])).total_seconds() / 3600, 4)
        if value["source"] == "buffer_experimental":
            if not value.get("metrics_updated_at"):
                raise PublishingError("Automatic observations need the provider's actual metrics collection time.")
            if abs(value["elapsed_hours"] - window) > .5 + 1e-6:
                raise PublishingError("The provider's metrics were not collected within the selected observation window.")
        value.setdefault("id", uuid.uuid4().hex)
        value.setdefault("created_at", _iso())
        value["updated_at"] = _iso()
        with self._connection() as con:
            con.execute("BEGIN IMMEDIATE")
            prior = con.execute("SELECT record FROM publishing_metrics WHERE account_id=? AND platform=? AND published_at=? AND window_hours=?", (value["account_id"], value["platform"], value["published_at"], window)).fetchone()
            if prior:
                previous = json.loads(prior[0])
                if previous.get("source") == "manual" and value["source"] != "manual":
                    return previous
                value["id"], value["created_at"] = previous["id"], previous["created_at"]
                con.execute("UPDATE publishing_metrics SET record=? WHERE id=?", (json.dumps(value, allow_nan=False), value["id"]))
            else:
                con.execute("INSERT INTO publishing_metrics VALUES(?,?,?,?,?,?)", (value["id"], value["account_id"], value["platform"], value["published_at"], window, json.dumps(value, allow_nan=False)))
        return value


def _valid_channel(account: dict):
    if not account.get("connected"):
        raise PublishingError("Reconnect this channel in Buffer before scheduling.")
    if account.get("paused"):
        raise PublishingError("This channel's publishing queue is paused in Buffer.")
    if not account.get("automatic"):
        raise PublishingError("This channel uses reminder notifications. Enable automatic publishing in Buffer before scheduling from MindCut.")
    if account.get("platform") not in {"youtube", "tiktok"}:
        raise PublishingError("Choose a supported YouTube or TikTok channel.")


def recommend_slots(accounts, entries, existing_posts, config, count=1, now=None) -> list[dict]:
    """Return ``count`` future experiments per channel without mixing metrics."""
    current = _utc(now or datetime.now(timezone.utc))
    earliest = current + MIN_LEAD
    try:
        audience_zone = ZoneInfo(config.get("timezone", "Asia/Manila"))
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise PublishingError("Choose a valid IANA audience timezone for scheduling.") from exc
    count = max(1, min(int(count), 10))
    configured_hours = config.get("experiment_hours", [12, 18, 21])
    if not isinstance(configured_hours, list) or not configured_hours or any(type(hour) is not int or not 0 <= hour <= 23 for hour in configured_hours):
        raise PublishingError("Choose valid experiment hours from 0 to 23.")
    experiment_hours = list(dict.fromkeys(configured_hours))
    window = float(config.get("metric_window_hours", 48))
    gap_seconds = float(config.get("min_gap_hours", 24)) * 3600
    if not math.isfinite(window) or not math.isfinite(gap_seconds) or gap_seconds < 3600:
        raise PublishingError("Use a valid observation window and at least a one-hour posting gap.")
    result = []
    for account in accounts:
        _valid_channel(account)
        comparable = []
        seen = set()
        for entry in entries:
            if entry.get("account_id") != account["id"] or entry.get("platform") != account["platform"]:
                continue
            try:
                if abs(float(entry.get("window_hours", -1)) - window) > 1e-6:
                    continue
                published = _utc(entry["published_at"])
            except (ValueError, KeyError, TypeError):
                continue
            views = entry.get("views")
            if type(views) is not int or views < 0 or published > current:
                continue
            if published + timedelta(hours=window) > current + METRIC_TOLERANCE:
                continue
            if entry.get("source") == "buffer_experimental":
                try:
                    elapsed = _utc(entry["metrics_updated_at"]) - published
                except (ValueError, KeyError):
                    continue
                if abs(elapsed.total_seconds() / 3600 - window) > .5 + 1e-6 or (views == 0 and entry.get("zero_value_caveat")):
                    continue
            identity = _iso(published)
            if identity in seen:
                continue
            seen.add(identity)
            comparable.append((published.astimezone(audience_zone).hour, views))
        by_hour = {}
        for hour, views in comparable:
            by_hour.setdefault(hour, []).append(views)
        tested_hours = {hour: values for hour, values in by_hour.items() if len(values) >= 3}
        evidence_ready = len(tested_hours) >= 2 and sum(len(values) for values in tested_hours.values()) >= 12
        ranked_hours = sorted(tested_hours, key=lambda hour: (-statistics.median(tested_hours[hour]), hour)) if evidence_ready else experiment_hours
        same_channel = [post for post in existing_posts if post.get("account_id") == account["id"] and _occupies_slot(post)]
        reserved = []
        for post in same_channel:
            try:
                reserved.append(_utc(post.get("due_at")))
            except ValueError:
                continue
        rotation = len(same_channel) % len(ranked_hours)
        for index in range(count):
            preferred = ranked_hours if evidence_ready else ranked_hours[(rotation + index) % len(ranked_hours):] + ranked_hours[:(rotation + index) % len(ranked_hours)]
            chosen = None
            chosen_hour = None
            # Honor the ranked/rotated hour before considering an alternate;
            # selecting the first chronological hour would never rotate trials.
            for hour in preferred:
                for offset in range(31):
                    day = current.astimezone(audience_zone).date() + timedelta(days=offset)
                    naive = datetime.combine(day, time(hour))
                    candidates = []
                    for fold in (0, 1):
                        local = naive.replace(tzinfo=audience_zone, fold=fold)
                        stamp = local.astimezone(timezone.utc)
                        if stamp.astimezone(audience_zone).replace(tzinfo=None) == naive:
                            candidates.append(stamp)
                    for stamp in sorted(set(candidates)):
                        if stamp < earliest or stamp > current + timedelta(days=30):
                            continue
                        if any(abs((stamp - busy).total_seconds()) < gap_seconds - .01 for busy in reserved):
                            continue
                        chosen, chosen_hour = stamp, hour
                        break
                    if chosen:
                        break
                if chosen:
                    break
            if chosen is None:
                raise PublishingError("No suitable slot is available in the next 30 days. Adjust the channel gap or experiment hours.")
            reserved.append(chosen)
            if evidence_ready:
                sample = len(tested_hours[chosen_hour])
                reason = f"This channel's {sample} comparable {window:g}-hour observations at {chosen_hour:02d}:00 had a median of {statistics.median(tested_hours[chosen_hour]):g} views. Compared only this channel, platform and measurement window. This is an observational timing experiment, not a guaranteed best time."
                confidence = "medium"
            else:
                sample = len(comparable)
                reason = f"Starting experiment at {chosen_hour:02d}:00 {audience_zone}: {sample} comparable {window:g}-hour observations are available for this channel. Rotate the configured hours until there are at least 12 observations with at least three per tested hour; no universal best time is assumed."
                confidence = "low"
            result.append({"account_id": account["id"], "platform": account["platform"], "due_at": _iso(chosen), "timezone": str(audience_zone), "reason": reason, "confidence": confidence, "sample_size": sample})
    return result


class PublishManager:
    def __init__(self, pstore, jobs, config_getter, provider_factory=None):
        if provider_factory is None:
            from publishing_provider import BufferProvider
            provider_factory = BufferProvider
        self.pstore, self.jobs, self.config_getter = pstore, jobs, config_getter
        self.provider_factory = provider_factory
        self._stop = threading.Event()
        self._tick_lock = threading.Lock()
        self._thread = None
        self.last_error = None
        self._last_autopilot_scan = None

    @property
    def thread(self):
        return self._thread

    @property
    def worker_running(self):
        return bool(self._thread and self._thread.is_alive())

    def start(self):
        if self.worker_running:
            return
        self.pstore.recover()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="mindcut-publishing", daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _loop(self):
        while not self._stop.is_set():
            self.tick()
            self._stop.wait(5)

    def _config(self):
        return dict(self.config_getter())

    def _provider(self, config, account):
        if account.get("provider") == "youtube":
            from native_youtube import YouTubeProvider
            return YouTubeProvider()
        return self.provider_factory(config)

    @staticmethod
    def _ready(config, account=None):
        if account and account.get("provider") == "youtube":
            return
        if not config.get("buffer_api_key"):
            raise PublishingError("Save a Buffer API key and connect your social channels first.")
        if not all(config.get(key) for key in ("storage_bucket", "storage_access_key", "storage_secret_key", "storage_public_url")):
            raise PublishingError("Configure the approved public media storage before scheduling a video.")

    def _export(self, job_id, clip_id, expected_revision=None, expected_file=None, expected_hash=None):
        job = self.jobs.get(job_id)
        clip = next((clip for clip in job["clips"] if clip["id"] == clip_id), None)
        if clip is None:
            raise StaleExportError("This clip was removed from its project.")
        if clip.get("export_revision") != clip.get("revision") or not clip.get("_export_file"):
            raise StaleExportError("Render the current clip version before scheduling.")
        if expected_revision is not None and clip["revision"] != expected_revision:
            raise StaleExportError("This clip changed after it was queued. Review and schedule the new export explicitly.")
        qa = clip.get("export_qa") or clip.get("qa") or {}
        if not qa.get("passed"):
            raise StaleExportError("The current final export has not passed media verification.")
        media = qa.get("media", {})
        checks = qa.get("checks", {})
        if (media.get("width") != 1080 or media.get("height") != 1920 or not media.get("has_audio")
                or media.get("video_codec") != "h264" or media.get("audio_codec") != "aac"
                or not all(checks.get(name) is True for name in ("video", "audio", "duration", "codecs", "full_decode"))):
            raise StaleExportError("Scheduling requires the verified 1080×1920 final video, not a preview.")
        filename = clip["_export_file"]
        if filename != Path(filename).name or "\\" in filename:
            raise StaleExportError("The export reference is invalid.")
        directory = job_directory(job_id).resolve()
        path = (directory / filename).resolve()
        if not path.is_relative_to(directory) or path.suffix.lower() != ".mp4" or not path.is_file() or path.stat().st_size == 0:
            raise StaleExportError("The verified final MP4 is no longer available in the project folder.")
        if expected_file is not None and path != Path(expected_file).resolve():
            raise StaleExportError("The current export no longer matches the queued file.")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        sha256 = digest.hexdigest()
        if expected_hash is not None and sha256 != expected_hash:
            raise StaleExportError("The exported video changed on disk after approval. Render and review it again.")
        return job, clip, path, sha256

    @staticmethod
    def _payload(clip, account, overrides):
        metadata = clip.get("metadata", {})
        payload = {
            "title": metadata.get("youtube_title") or clip.get("title", ""),
            "description": metadata.get("youtube_description", ""),
            "caption": metadata.get("tiktok_caption", ""),
            "hashtags": metadata.get("hashtags", []),
            "privacy": "public",
        }
        allowed = {"title", "description", "caption", "hashtags", "privacy", "made_for_kids", "is_ai_generated", "category_id", "disable_comments", "allow_duet", "allow_stitch"}
        if overrides:
            if not isinstance(overrides, dict) or set(overrides) - allowed:
                raise PublishingError("Unknown publishing payload option.")
            payload.update(copy.deepcopy(overrides))
        if account["platform"] == "youtube" and type(payload.get("made_for_kids")) is not bool:
            raise PublishingError("Choose explicitly whether this YouTube Short is made for kids before scheduling.")
        return payload

    def enqueue(self, job_id, clip_id, account_id, due_at=None, consent=False, payload_overrides=None):
        return self.enqueue_many(job_id, clip_id, [account_id], due_at=due_at, consent=consent, payload_overrides=payload_overrides)[0]

    def reschedule(self, post_id, due_at):
        current = datetime.now(timezone.utc)
        due = _utc(due_at, "Scheduled time")
        if not current + MIN_LEAD <= due <= current + timedelta(days=30):
            raise PublishingError("Choose a publishing time between 30 minutes and 30 days from now.")
        return self.pstore.reschedule(post_id, due, float(self._config().get("min_gap_hours", 24)))

    def enqueue_many(self, job_id, clip_id, account_ids, due_at=None, consent=False, payload_overrides=None):
        if consent is not True:
            raise PublishingError("Confirm permission to upload and publish this clip before scheduling.")
        if not isinstance(account_ids, list) or not 1 <= len(account_ids) <= 20 or len(set(account_ids)) != len(account_ids):
            raise PublishingError("Choose 1–20 distinct connected channels.")
        config = self._config()
        current = datetime.now(timezone.utc)
        accounts = {account["id"]: account for account in self.pstore.accounts()}
        selected = []
        for account_id in account_ids:
            account = accounts.get(account_id)
            if account is None:
                raise PublishingError("A selected channel is not connected. Refresh accounts before scheduling.")
            _valid_channel(account)
            self._ready(config, account)
            selected.append(account)
        job, clip, path, digest = self._export(job_id, clip_id)
        if due_at is None:
            slots = {slot["account_id"]: slot for slot in recommend_slots(selected, self.pstore.metrics(), self.pstore.posts(), config, count=1, now=current)}
        else:
            selected_time = _utc(due_at, "Scheduled time")
            if selected_time < current + MIN_LEAD:
                raise PublishingError("Choose a publishing time at least 30 minutes in the future.")
            if selected_time > current + timedelta(days=30):
                raise PublishingError("Choose a publishing time within the next 30 days.")
            slots = {account["id"]: {"due_at": _iso(selected_time), "timezone": config.get("timezone", "Asia/Manila"), "reason": "Time explicitly chosen by you.", "confidence": "user_selected"} for account in selected}
        posts = []
        for account in selected:
            provider = self._provider(config, account)
            payload = self._payload(clip, account, payload_overrides)
            validate = getattr(provider, "validate_payload", None)
            if callable(validate):
                validate(account, payload)
            slot = slots[account["id"]]
            posts.append({
                "id": uuid.uuid4().hex, "job_id": job_id, "clip_id": clip_id,
                "account_id": account["id"], "platform": account["platform"], "account_name": account.get("name", account["id"]),
                "title": clip.get("title", "Untitled clip"), "due_at": slot["due_at"], "timezone": slot["timezone"],
                "status": "queued", "reason": slot["reason"], "confidence": slot["confidence"], "revision": clip["revision"],
                "_file": str(path), "_file_sha256": digest, "_payload": payload, "_account": copy.deepcopy(account),
                "_media": None, "_stage": "queued", "_consent_at": _iso(current), "_metric_window_hours": config.get("metric_window_hours", 48),
                "_remote_may_exist": False, "_requested_due_at": slot["due_at"],
            })
        return self.pstore.add_many(posts, min_gap_hours=float(config.get("min_gap_hours", 24)))

    def _process(self, post, config):
        from publishing_provider import ProviderError
        try:
            account = post["_account"]
            native = account.get("provider") == "youtube"
            draft = native and post["_payload"].get("privacy") == "private"
            self._ready(config, account)
            provider = self._provider(config, account)
            self._export(post["job_id"], post["clip_id"], post["revision"], post["_file"], post.get("_file_sha256"))
            if not draft and not post.get("_native_session") and _utc(post["due_at"]) <= datetime.now(timezone.utc) + timedelta(minutes=1):
                raise StaleExportError("The chosen time is too close or has passed while this computer was offline. Choose a new future schedule.")
            _valid_channel(account)
            validate = getattr(provider, "validate_payload", None)
            if callable(validate):
                validate(account, post["_payload"])
            latest = self.pstore.get(post["id"])
            if latest["status"] == "cancelled":
                return
            media = latest.get("_media")
            if not native and not media:
                self.pstore.update(post["id"], _stage="uploading")
                media = provider.upload_media(Path(post["_file"]), post["id"])
                if not isinstance(media, dict) or not isinstance(media.get("url"), str) or not media["url"].startswith("https://"):
                    raise PublishingError("Storage did not confirm a public HTTPS media asset.")
                self.pstore.update(post["id"], _media=media, _stage="uploaded")
            if self.pstore.get(post["id"])["status"] == "cancelled":
                return
            self._export(post["job_id"], post["clip_id"], post["revision"], post["_file"], post.get("_file_sha256"))
            if not draft and not latest.get("_native_session") and _utc(post["due_at"]) <= datetime.now(timezone.utc) + timedelta(minutes=1):
                raise StaleExportError("Upload finished too close to the chosen time. Select a later schedule.")
            if self.pstore.begin_submission(post["id"]) is None:
                return
            try:
                if native:
                    result = provider.submit(account, Path(post["_file"]), post["_payload"], post["due_at"],
                                             latest.get("_native_session"),
                                             lambda session: self.pstore.update(post["id"], _native_session=session))
                else:
                    result = provider.schedule(account, media, post["_payload"], post["due_at"])
            except ProviderError as exc:
                uncertain = bool(getattr(exc, "uncertain", False))
                self.pstore.update(post["id"], status="needs_review" if uncertain else "failed", _stage="submission_uncertain" if uncertain else "submission_rejected", _remote_may_exist=uncertain, error=_safe_error(exc, config))
                return
            except Exception as exc:
                self.pstore.update(post["id"], status="needs_review", _stage="submission_uncertain", error="Cloud submission returned an unexpected result; it may have been accepted. Review the provider before trying again. " + _safe_error(exc, config))
                return
            if not isinstance(result, dict) or not result.get("remote_id") or result.get("state") not in {"scheduled", "draft", "published"}:
                known_id = result.get("remote_id") if isinstance(result, dict) and isinstance(result.get("remote_id"), str) else None
                self.pstore.update(post["id"], status="needs_review", remote_id=known_id, _stage="submission_uncertain", error="The provider did not confirm a remote post ID and state. Review the provider; the post will not be resubmitted automatically.")
                return
            status = result["state"]
            values = {
                "status": status, "remote_id": str(result["remote_id"]), "url": result.get("url"),
                "_stage": "cloud_accepted", "_remote_may_exist": True, "_accepted_at": _iso(),
                "error": "The provider saved a draft. Automatic scheduling was not confirmed." if status == "draft" and not draft else None,
                "_native_session": None,
                "_next_refresh_at": _iso(_utc(post["due_at"]) + timedelta(minutes=2)) if status == "scheduled" else None,
                "_refresh_attempts": 0,
            }
            if result.get("published_at"):
                values["published_at"] = _iso(_utc(result["published_at"], "Actual publication time"))
            if status == "scheduled":
                try:
                    actual_due = _utc(result.get("due_at"), "Confirmed cloud schedule")
                except ValueError:
                    actual_due = None
                if actual_due is not None:
                    values["due_at"] = _iso(actual_due)
                    values["_next_refresh_at"] = _iso(actual_due + timedelta(minutes=2))
                if actual_due is None or abs((actual_due - _utc(post["due_at"])).total_seconds()) > 2:
                    values.update(status="needs_review", error="The provider did not confirm the requested publishing time. Review or refresh this remote post before proceeding.", _next_refresh_at=None)
            updated = self.pstore.update(post["id"], **values)
            if updated.get("_cancel_requested") and status != "published":
                self.cancel(post["id"])
        except StaleExportError as exc:
            if self.pstore.get(post["id"])["status"] != "cancelled":
                self.pstore.update(post["id"], status="stale", error=_safe_error(exc, config))
        except Exception as exc:
            current = self.pstore.get(post["id"])
            if current["status"] == "cancelled":
                return
            uncertain = bool(current.get("_remote_may_exist"))
            self.pstore.update(post["id"], status="needs_review" if uncertain else "failed", error=_safe_error(exc, config))

    def cancel(self, post_id):
        from publishing_provider import ProviderError
        post = self.pstore.request_cancel(post_id)
        if post["status"] == "cancelled" or not post.get("remote_id"):
            return post
        config = self._config()
        previous = post["status"]
        claimed = self.pstore.begin_cancellation(post_id)
        if claimed is None:
            return self.pstore.get(post_id)
        try:
            result = self._provider(config, post["_account"]).cancel(post["_account"], post["remote_id"])
            if not isinstance(result, dict) or not (result.get("state") == "cancelled" or result.get("cancelled") is True):
                return self.pstore.update(post_id, status="needs_review", error="The provider did not confirm cancellation. Refresh the post to check its status.", _stage="cancellation_uncertain", _next_refresh_at=None)
            return self.pstore.update(post_id, status="cancelled", error=None, _stage="cancelled_remote", _cancelled_at=_iso())
        except ProviderError as exc:
            if not exc.uncertain:
                return self.pstore.update(post_id, status=previous, error=_safe_error(exc, config), _stage="cloud_accepted")
            return self.pstore.update(post_id, status="needs_review", error=_safe_error(exc, config),
                                      _stage="cancellation_uncertain", _next_refresh_at=None)
        except Exception as exc:
            return self.pstore.update(post_id, status="needs_review", error=_safe_error(exc, config),
                                      _stage="cancellation_uncertain", _next_refresh_at=None)

    def refresh(self, post_id, _automatic=False):
        post = self.pstore.get(post_id)
        if post["status"] == "cancelled" or post.get("_stage") == "cancelling":
            return post
        if not post.get("remote_id"):
            provider_name = "YouTube Studio" if post_provider(post) == "youtube" else "Buffer"
            raise PublishingError(f"No confirmed remote ID is available. Review the post in {provider_name}.")
        attempt = post.get("_cancellation_attempt")
        reconciling = post.get("_stage") == "cancellation_uncertain"
        config = self._config()
        current = datetime.now(timezone.utc)
        attempts = int(post.get("_refresh_attempts", 0)) + int(_automatic)
        refresh_day = current.date().isoformat()
        daily_count = (int(post.get("_refresh_day_count", 0)) if post.get("_refresh_day") == refresh_day else 0) + int(_automatic)
        try:
            result = self._provider(config, post["_account"]).inspect(post["_account"], post["remote_id"])
            if not isinstance(result, dict) or result.get("remote_id") != post["remote_id"] or result.get("state") not in {"scheduled", "published", "failed", "draft", "cancelled", "unknown"}:
                raise PublishingError("Provider status could not be verified.")
            state = result["state"]
            # Once a real published result was confirmed, a partial API response
            # must never reopen this row for submission or erase that fact.
            if post["status"] == "published" and state != "published":
                state = "published"
            values = {"status": "needs_review" if state == "unknown" else state, "url": result.get("url") or post.get("url"), "_last_refreshed_at": _iso(current), "_refresh_attempts": attempts, "_refresh_day": refresh_day, "_refresh_day_count": daily_count, "_stage": "cloud_accepted", "error": _safe_error(result["error"], config) if result.get("error") else None}
            if reconciling and state == "unknown":
                values.update(_stage="cancellation_uncertain", error=values["error"] or
                              "The provider could not confirm the result of cancellation. Review the existing post.")
            elif state == "cancelled":
                values.update(_stage="cancelled_remote", _cancelled_at=_iso(current))
            elif reconciling:
                # A confirmed provider status clears the prior request before any new cancellation.
                values["_cancel_requested"] = False
            if result.get("published_at"):
                values["published_at"] = _iso(_utc(result["published_at"], "Actual publication time"))
            if result.get("due_at"):
                actual_due = _utc(result["due_at"], "Confirmed cloud schedule")
                values["due_at"] = _iso(actual_due)
                requested = _utc(post.get("_requested_due_at") or post["due_at"])
                if state == "scheduled" and abs((actual_due - requested).total_seconds()) > 2:
                    values["error"] = "The cloud schedule time differs from the original request. The displayed time is the provider's current confirmed time."
            if state == "scheduled" and attempts < 8:
                values["_next_refresh_at"] = _iso(current + timedelta(seconds=POLL_BACKOFF[min(max(0, attempts - 1), len(POLL_BACKOFF) - 1)]))
            else:
                values["_next_refresh_at"] = None
                if state == "scheduled":
                    values["error"] = "Automatic status checks are paused after bounded retries. Refresh manually to check the provider's schedule."
            return self.pstore.apply_inspection(post_id, expected_cancel_attempt=attempt, **values)
        except Exception as exc:
            return self.pstore.apply_inspection(post_id, expected_cancel_attempt=attempt, error=_safe_error(exc, config), _last_refreshed_at=_iso(current), _refresh_attempts=attempts, _refresh_day=refresh_day, _refresh_day_count=daily_count,
                                      _next_refresh_at=_iso(current + timedelta(seconds=POLL_BACKOFF[min(max(0, attempts - 1), len(POLL_BACKOFF) - 1)])) if attempts < 8 and not reconciling else None)

    def _autopilot(self, config, current):
        if not config.get("autopilot_enabled") or not config.get("autopilot_consent"):
            if self.last_error and self.last_error.startswith("Autopilot:"):
                self.last_error = None
            return
        enabled_at = config.get("autopilot_enabled_at")
        if not enabled_at:
            return
        enabled = _utc(enabled_at, "Autopilot enable time")
        if self._last_autopilot_scan and current - self._last_autopilot_scan < timedelta(seconds=30):
            return
        self._last_autopilot_scan = current
        target_ids = config.get("autopilot_account_ids", [])
        if not target_ids:
            return
        queued = 0
        errors = []
        for job in reversed(self.jobs.list(limit=200)):
            if _utc(job["created_at"]) < enabled:
                continue
            for clip in job.get("clips", []):
                if not clip.get("export_verified_at") or _utc(clip["export_verified_at"]) < enabled:
                    continue
                if clip.get("export_revision") != clip.get("revision") or not (clip.get("export_qa") or clip.get("qa") or {}).get("passed"):
                    continue
                # A cancelled or failed attempt remains history: autopilot must
                # not silently retry it or post a later re-render of the same clip.
                pending_accounts = [account_id for account_id in target_ids if not self.pstore.has_history(job["id"], clip["id"], account_id)]
                if not pending_accounts:
                    continue
                try:
                    self.enqueue_many(job["id"], clip["id"], pending_accounts, consent=True, payload_overrides=config.get("autopilot_payload", {}))
                    queued += 1
                except Exception as exc:
                    errors.append(f"{clip.get('title', 'Untitled clip')}: {_safe_error(exc, config)}")
                if queued >= 3:
                    break
            if queued >= 3:
                break
        self.last_error = "Autopilot: " + " | ".join(errors[:3]) if errors else None

    def _poll_one(self, config, current):
        candidates = []
        for post in self.pstore.posts():
            if post["status"] not in {"scheduled", "needs_review"} or not post.get("remote_id") or not post.get("_next_refresh_at"):
                continue
            if _utc(post["due_at"]) + timedelta(minutes=2) > current or _utc(post["_next_refresh_at"]) > current:
                continue
            if int(post.get("_refresh_attempts", 0)) >= 8:
                continue
            if post.get("_refresh_day") == current.date().isoformat() and int(post.get("_refresh_day_count", 0)) >= 6:
                continue
            candidates.append(post)
        if candidates:
            post = min(candidates, key=lambda item: item["_next_refresh_at"])
            self.refresh(post["id"], _automatic=True)

    def _capture_one_metric(self, config, current):
        candidates = []
        for post in self.pstore.posts():
            if post["status"] != "published" or post.get("metrics_status") in {"captured", "unsupported", "missed_window", "unknown_values", "unavailable"}:
                continue
            if not post.get("published_at"):
                if post.get("metrics_status") != "needs_publish_time":
                    self.pstore.update(post["id"], metrics_status="needs_publish_time", metrics_note="The provider has not supplied an actual publication timestamp; a comparable observation cannot be inferred from the planned time.")
                continue
            published = _utc(post["published_at"])
            window = float(post.get("_metric_window_hours", config.get("metric_window_hours", 48)))
            target = published + timedelta(hours=window)
            if current < target - METRIC_TOLERANCE:
                continue
            if current > target + METRIC_TOLERANCE:
                self.pstore.update(post["id"], metrics_status="missed_window", metrics_note=f"No verified provider snapshot was captured within the {window:g}-hour ±30-minute window. Later lifetime counts will not be labeled as this observation.")
                continue
            if int(post.get("_metric_attempts", 0)) >= 5:
                self.pstore.update(post["id"], metrics_status="unavailable", metrics_note="Bounded snapshot checks finished without comparable data. Buffer's daily refresh may not align with this window; manual observations remain available.")
                continue
            if post.get("_next_metric_check_at") and _utc(post["_next_metric_check_at"]) > current:
                continue
            candidates.append(post)
        if not candidates:
            return
        post = min(candidates, key=lambda item: item["published_at"])
        provider = self._provider(config, post["_account"])
        reader = getattr(provider, "read_metrics", None)
        if not callable(reader):
            self.pstore.update(post["id"], metrics_status="unsupported", metrics_note="This provider connection does not expose verified post metrics. Add a manual observation instead.")
            return
        attempts = int(post.get("_metric_attempts", 0)) + 1
        self.pstore.update(post["id"], _metric_attempts=attempts, _next_metric_check_at=_iso(current + timedelta(minutes=15)))
        try:
            metric = reader(post["_account"], post["remote_id"])
            if not metric:
                self.pstore.update(post["id"], metrics_status="awaiting_snapshot", metrics_note="Experimental provider metrics are not available yet. Only bounded checks inside the observation window will continue; manual observations remain available.")
                return
            if (metric.get("account_id") not in (None, post["account_id"]) or metric.get("platform") not in (None, post["platform"]) or metric.get("remote_id") not in (None, post["remote_id"])):
                raise PublishingError("The provider metric identifiers do not match the scheduled channel and post.")
            published = _utc(metric.get("published_at") or post["published_at"], "Actual publication time")
            collected_raw = metric.get("metrics_updated_at")
            if not collected_raw:
                self.pstore.update(post["id"], metrics_status="awaiting_snapshot", metrics_note="The provider did not report when these metrics were collected. Query time cannot substitute for a measurement timestamp.")
                return
            collected = _utc(collected_raw, "Metrics collection time")
            if collected > current + timedelta(minutes=1):
                self.pstore.update(post["id"], metrics_status="awaiting_snapshot", metrics_note="The provider returned a future collection timestamp. It has not been accepted as a measured observation.")
                return
            window = float(post.get("_metric_window_hours", config.get("metric_window_hours", 48)))
            if abs((collected - published).total_seconds() / 3600 - window) > .5 + 1e-6:
                self.pstore.update(post["id"], metrics_status="awaiting_snapshot", metrics_note="Buffer's latest daily snapshot falls outside this observation window. It has not been treated as comparable timing evidence.")
                return
            views = metric.get("views")
            if type(views) is not int or views < 0 or (views == 0 and metric.get("zero_value_caveat")):
                self.pstore.update(post["id"], metrics_status="unknown_values", metrics_note="Views are missing or an ambiguous provider default; unknown values are not treated as zero or used for timing rankings.")
                return
            self.pstore.add_metric({
                "account_id": post["account_id"], "platform": post["platform"], "published_at": _iso(published),
                "window_hours": window, "views": views,
                **{field: (None if metric.get(field) == 0 and metric.get("zero_value_caveat") else metric.get(field)) for field in ("likes", "comments", "shares")},
                "source": "buffer_experimental", "observed_at": metric.get("observed_at") or _iso(current),
                "metrics_updated_at": _iso(collected), "post_id": post["id"], "remote_id": post["remote_id"],
                "zero_value_caveat": bool(metric.get("zero_value_caveat")),
            })
            self.pstore.update(post["id"], metrics_status="captured", metrics_note=f"Captured a provider snapshot within {window:g} hours ±30 minutes of actual publication. Other platforms and channels remain separate.")
        except Exception as exc:
            self.pstore.update(post["id"], metrics_status="awaiting_snapshot", metrics_note="Metrics could not be verified: " + _safe_error(exc, config))

    def tick(self):
        if not self._tick_lock.acquire(blocking=False):
            return
        config = {}
        try:
            config = self._config()
            current = datetime.now(timezone.utc)
            try:
                self._autopilot(config, current)
            except Exception as exc:
                self.last_error = _safe_error(exc, config)
            post = self.pstore.claim_next()
            if post:
                self._process(post, config)
            self._poll_one(config, datetime.now(timezone.utc))
            self._capture_one_metric(config, datetime.now(timezone.utc))
        except Exception as exc:
            self.last_error = _safe_error(exc, config)
        finally:
            self._tick_lock.release()
