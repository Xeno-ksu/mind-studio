"""SQLite persistence with atomic per-project updates and durable checkpoints."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from config import DATA_DIR
from schemas import JobRecord, Settings


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobStore:
    def __init__(self, path: Path | None = None):
        self.path = path or DATA_DIR / "studio.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, updated_at TEXT NOT NULL, record TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL, created_at TEXT NOT NULL, stage TEXT NOT NULL, message TEXT NOT NULL, level TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS events_job ON events(job_id, seq);
                CREATE TABLE IF NOT EXISTS presets(id TEXT PRIMARY KEY, record TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS analytics(id TEXT PRIMARY KEY, created_at TEXT NOT NULL, record TEXT NOT NULL);
            """)

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=30)
        try:
            con.execute("PRAGMA busy_timeout=30000")
            with con:
                yield con
        finally:
            con.close()

    def create(self, name: str, source_name: str, source_type: str, settings: dict, **extra) -> dict:
        timestamp = now()
        job = {
            "id": uuid.uuid4().hex, "name": name[:150] or source_name[:150],
            "source_name": source_name[:250], "source_type": source_type,
            "source_url": None, "status": "queued", "stage": "ingest", "progress": 0,
            "created_at": timestamp, "updated_at": timestamp,
            "settings": Settings.model_validate(settings).model_dump(),
            "source_info": None, "warnings": [], "error": None, "clips": [],
            "strategy": None, "word_count": 0, "llm_calls": 0, "_stages": {},
            "_manual": False, "_action": "analyze", **extra,
        }
        JobRecord.model_validate(job)
        with self.connect() as con:
            con.execute("INSERT INTO jobs VALUES (?, ?, ?)", (job["id"], timestamp, json.dumps(job, allow_nan=False)))
        self.event(job["id"], "queued", "Project created. Waiting for the local worker.")
        return job

    def get(self, job_id: str) -> dict:
        with self.connect() as con:
            row = con.execute("SELECT record FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            raise KeyError("Project not found.")
        return json.loads(row[0])

    def list(self, limit=100) -> list[dict]:
        with self.connect() as con:
            rows = con.execute("SELECT record FROM jobs ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def prior_downloads(self, video_id: str) -> list[tuple]:
        """Locate prior YouTube projects with verified local source metadata."""
        with self.connect() as con:
            return con.execute("""
                SELECT id, json_extract(record, '$.source_url'), json_extract(record, '$._source_path'),
                       json_extract(record, '$._source_hash'), json_extract(record, '$.source_name')
                FROM jobs
                WHERE json_extract(record, '$.source_type') = 'url'
                  AND instr(json_extract(record, '$.source_url'), ?) > 0
                  AND json_type(record, '$._source_path') = 'text'
                  AND json_type(record, '$._source_hash') = 'text'
                ORDER BY updated_at DESC
            """, (video_id,)).fetchall()

    def mutate(self, job_id: str, change: Callable[[dict], None]) -> dict:
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT record FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                raise KeyError("Project not found.")
            job = json.loads(row[0])
            change(job)
            job["updated_at"] = now()
            JobRecord.model_validate(job)
            con.execute("UPDATE jobs SET record=?, updated_at=? WHERE id=?", (json.dumps(job, allow_nan=False), job["updated_at"], job_id))
        return job

    def update(self, job_id, **values):
        return self.mutate(job_id, lambda job: job.update(values))

    def clip(self, job_id, clip_id, **values):
        def change(job):
            for clip in job["clips"]:
                if clip["id"] == clip_id:
                    clip.update(values)
                    return
            raise KeyError("Clip not found.")
        return self.mutate(job_id, change)

    def checkpoint(self, job_id, stage, value):
        return self.mutate(job_id, lambda job: job.setdefault("_stages", {}).update({stage: value}))

    def event(self, job_id, stage, message, level="info"):
        with self.connect() as con:
            con.execute("INSERT INTO events(job_id, created_at, stage, message, level) VALUES(?,?,?,?,?)", (job_id, now(), stage, str(message)[:1600], level))

    def events(self, job_id, limit=200):
        with self.connect() as con:
            rows = con.execute("SELECT seq, created_at, stage, message, level FROM events WHERE job_id=? ORDER BY seq DESC LIMIT ?", (job_id, limit)).fetchall()
        return [dict(zip(("seq", "created_at", "stage", "message", "level"), row)) for row in reversed(rows)]

    def recover_interrupted(self):
        for job in self.list(limit=100000):
            if job["status"] in ("running", "queued"):
                def change(j):
                    j["status"] = "interrupted"
                    j["operation_finished_at"] = j.get("operation_finished_at") or j.get("updated_at")
                    j["error"] = "The previous run stopped. Resume to continue from the last verified checkpoint."
                    for clip in j["clips"]:
                        if clip["status"] == "rendering":
                            clip["status"] = "pending"
                self.mutate(job["id"], change)
                self.event(job["id"], job["stage"], "Interrupted job recovered; completed exports were preserved.", "warning")

    def presets(self):
        base = Settings().model_dump()
        builtins = [
            {"id": "impact", "name": "Signal", "description": "Bold word highlights, a sharp hook and a soft background.", "settings": {**base, "caption_preset": "impact"}, "builtin": True},
            {"id": "minimal", "name": "Quiet authority", "description": "Clean captions with restrained emphasis and an uncluttered frame.", "settings": {**base, "caption_preset": "minimal", "font_size": 54, "accent_color": "#FFFFFF"}, "builtin": True},
            {"id": "editorial", "name": "The editorial", "description": "Warm accents, generous margins and a close, fixed composition.", "settings": {**base, "caption_preset": "editorial", "accent_color": "#F2B982", "framing": "crop"}, "builtin": True},
        ]
        with self.connect() as con:
            rows = con.execute("SELECT record FROM presets ORDER BY rowid DESC").fetchall()
        return builtins + [json.loads(row[0]) for row in rows]

    def save_preset(self, values):
        preset = {"id": uuid.uuid4().hex, "name": values["name"], "description": values.get("description", ""), "settings": Settings.model_validate({**Settings().model_dump(), **values["settings"]}).model_dump(), "builtin": False}
        with self.connect() as con:
            con.execute("INSERT INTO presets VALUES (?,?)", (preset["id"], json.dumps(preset)))
        return preset

    def delete_preset(self, preset_id):
        if preset_id in ("impact", "minimal", "editorial"):
            raise ValueError("Built-in styles cannot be removed.")
        with self.connect() as con:
            cur = con.execute("DELETE FROM presets WHERE id=?", (preset_id,))
        if not cur.rowcount:
            raise KeyError("Preset not found.")

    def analytics(self):
        with self.connect() as con:
            rows = con.execute("SELECT record FROM analytics ORDER BY created_at DESC LIMIT 2000").fetchall()
        return [json.loads(row[0]) for row in rows]

    def add_analytics(self, value):
        value = {**value, "id": uuid.uuid4().hex, "created_at": now()}
        with self.connect() as con:
            con.execute("INSERT INTO analytics VALUES (?,?,?)", (value["id"], value["created_at"], json.dumps(value, allow_nan=False)))
        return value
