"""Persistent intelligent caching and recovery system for MindCut Studio.

This module provides:
1. Video source caching by YouTube ID with deduplication
2. Stage checkpoint caching in SQLite database
3. Cache invalidation based on input fingerprints
4. Recovery from failures by resuming from last checkpoint
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from config import DATA_DIR, atomic_json, read_json


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def now_dt() -> datetime:
    """Return current UTC datetime for arithmetic operations."""
    return datetime.now(timezone.utc)


class CacheManager:
    """Manages the global cache and per-job stage checkpoints."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or DATA_DIR / "cache.sqlite3"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.executescript("""
                PRAGMA journal_mode=WAL;
                PRAGMA foreign_keys=ON;

                -- Media cache: downloaded videos and extracted audio
                CREATE TABLE IF NOT EXISTS media_cache (
                    id TEXT PRIMARY KEY,
                    source_type TEXT NOT NULL,           -- 'youtube', 'local'
                    source_id TEXT NOT NULL,             -- video ID or file hash
                    format TEXT NOT NULL,                  -- 'mp4', 'wav', etc.
                    resolution TEXT,                     -- '1080p', '720p', 'audio_only'
                    path TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    downloaded_at TEXT NOT NULL,
                    expires_at TEXT,
                    UNIQUE(source_type, source_id, format, resolution)
                );
                CREATE INDEX IF NOT EXISTS media_cache_source ON media_cache(source_type, source_id);
                CREATE INDEX IF NOT EXISTS media_cache_path ON media_cache(path);

                -- Job stage checkpoints
                CREATE TABLE IF NOT EXISTS job_checkpoints (
                    job_id TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    input_fingerprint TEXT NOT NULL,
                    output_paths TEXT NOT NULL,          -- JSON array of paths
                    completed_at TEXT NOT NULL,
                    metadata TEXT,
                    UNIQUE(job_id, stage),
                    PRIMARY KEY(job_id, stage)
                );
                CREATE INDEX IF NOT EXISTS checkpoints_job ON job_checkpoints(job_id, stage);

                -- Storage statistics
                CREATE TABLE IF NOT EXISTS storage_stats (
                    id TEXT PRIMARY KEY,
                    total_bytes INTEGER NOT NULL DEFAULT 0,
                    valid_bytes INTEGER NOT NULL DEFAULT 0,
                    expired_bytes INTEGER NOT NULL DEFAULT 0,
                    last_cleaned TEXT
                );
                INSERT OR IGNORE INTO storage_stats(id, total_bytes, valid_bytes, expired_bytes, last_cleaned)
                    VALUES('global', 0, 0, 0, NULL);
            """)

    @contextmanager
    def _connect(self):
        con = sqlite3.connect(self.db_path, timeout=30)
        try:
            con.execute("PRAGMA busy_timeout=30000")
            con.execute("PRAGMA wal_autocheckpoint=1000")
            yield con
            con.commit()
        finally:
            con.close()

    def get_cache_stats(self) -> dict:
        with self._connect() as con:
            rows = con.execute("SELECT path, size_bytes, expires_at FROM media_cache").fetchall()
            cleaned = con.execute("SELECT last_cleaned FROM storage_stats WHERE id='global'").fetchone()[0]
        current = now()
        sizes = [(size, bool(expiry and expiry <= current)) for path, size, expiry in rows if Path(path).is_file()]
        expired = sum(size for size, is_expired in sizes if is_expired)
        total = sum(size for size, _ in sizes)
        return {"total_bytes": total, "valid_bytes": total - expired, "expired_bytes": expired, "last_cleaned": cleaned}

    def clean_expired(self, max_age_days: int = 30, protected_paths=()) -> dict:
        """Remove expired cache files within the owned media directory."""
        stats = {"removed": 0, "freed_bytes": 0}
        cutoff = (now_dt() - timedelta(days=max_age_days)).isoformat()
        protected = {Path(path).resolve() for path in protected_paths}
        root = (DATA_DIR / "cache" / "media").resolve()
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            for entry_id, path, size in con.execute(
                "SELECT id, path, size_bytes FROM media_cache WHERE expires_at <= ? AND downloaded_at <= ?",
                (now(), cutoff),
            ).fetchall():
                path = Path(path)
                if path.resolve().parent != root or path.resolve() in protected:
                    continue
                try:
                    if path.is_file():
                        # A project may share this inode through its own durable link.
                        shared = path.stat().st_nlink > 1
                        path.unlink()
                        if not shared:
                            stats["freed_bytes"] += size
                except OSError:
                    continue
                con.execute("DELETE FROM media_cache WHERE id=?", (entry_id,))
                stats["removed"] += 1
            con.execute("UPDATE storage_stats SET last_cleaned=? WHERE id='global'", (now(),))
        return stats

    # ==================== Media Cache ====================

    @staticmethod
    def youtube_video_id(url: str) -> str | None:
        """Extract YouTube video ID from various URL formats."""
        patterns = [
            r"youtube\.com/watch\?v=([0-9A-Za-z_-]{11})",
            r"youtube\.com/embed/([0-9A-Za-z_-]{11})",
            r"youtube\.com/v/([0-9A-Za-z_-]{11})",
            r"youtu\.be/([0-9A-Za-z_-]{11})",
            r"youtube\.com/shorts/([0-9A-Za-z_-]{11})",
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None

    def media_exists(self, source_type: str, source_id: str, format: str, resolution: str) -> dict | None:
        """Check if media exists in cache. Returns cache entry if valid."""
        with self._connect() as con:
            row = con.execute(
                "SELECT * FROM media_cache WHERE source_type=? AND source_id=? AND format=? AND resolution=?",
                (source_type, source_id, format, resolution)
            ).fetchone()
            if row:
                cols = ["id", "source_type", "source_id", "format", "resolution", "path",
                        "size_bytes", "sha256", "downloaded_at", "expires_at"]
                result = dict(zip(cols, row))
                if Path(result["path"]).is_file():
                    return result
        return None

    def materialize_media(self, source_id: str, directory: Path, *, verified_path: str | None = None) -> Path | None:
        """Take a project-owned link or copy while cleanup is excluded."""
        directory.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            rows = con.execute("""
                SELECT path, size_bytes FROM media_cache WHERE source_type = 'youtube' AND source_id = ?
                  AND (? IS NULL OR path = ?)
                ORDER BY downloaded_at DESC
            """, (source_id, verified_path, verified_path)).fetchall()
            for filename, size in rows:
                source = Path(filename)
                if not source.is_file() or source.stat().st_size != size:
                    continue
                target = directory / f"source-{source_id}{source.suffix}"
                temporary = directory / f".source-{uuid.uuid4().hex}.part"
                try:
                    try:
                        os.link(source, temporary)
                    except OSError:
                        shutil.copy2(source, temporary)
                    os.replace(temporary, target)
                    return target
                finally:
                    temporary.unlink(missing_ok=True)
        return None

    def save_media(self, source_type: str, source_id: str, format: str, resolution: str,
                   path: Path, expires_days: int | None = 30, *, expected_hash: str | None = None) -> dict:
        """Keep the verified project source and add a durable cache copy or link."""
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if expected_hash and digest.hexdigest() != expected_hash:
            raise ValueError("The saved source has changed since it was downloaded.")
        cache_dir = DATA_DIR / "cache" / "media"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_id = uuid.uuid4().hex
        cached_path = cache_dir / f"{source_id}-{cache_id[:8]}.{format}"
        size = path.stat().st_size
        downloaded_at = now()
        expires_at = (now_dt() + timedelta(days=expires_days)).isoformat() if expires_days else None
        try:
            with self._connect() as con:
                con.execute("BEGIN IMMEDIATE")
                existing = con.execute("""
                    SELECT id, path, sha256, size_bytes FROM media_cache
                    WHERE source_type=? AND source_id=? AND format=? AND resolution=?
                """, (source_type, source_id, format, resolution)).fetchone()
                if existing and expected_hash is None:
                    old_id, old_path, old_digest, old_size = existing
                    if old_digest == digest.hexdigest() and Path(old_path).is_file() and Path(old_path).stat().st_size == old_size:
                        return {"id": old_id, "path": old_path, "sha256": old_digest, "size_bytes": old_size}
                try:
                    os.link(path, cached_path)
                except OSError:
                    shutil.copy2(path, cached_path)
                con.execute("""
                    INSERT OR REPLACE INTO media_cache
                    (id, source_type, source_id, format, resolution, path, size_bytes, sha256, downloaded_at, expires_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (cache_id, source_type, source_id, format, resolution, str(cached_path), size,
                      digest.hexdigest(), downloaded_at, expires_at))
        except (OSError, sqlite3.Error):
            cached_path.unlink(missing_ok=True)
            raise
        return {"id": cache_id, "path": str(cached_path), "sha256": digest.hexdigest(), "size_bytes": size}

    def get_media_path(self, source_type: str, source_id: str, format: str, resolution: str) -> Path | None:
        """Get cached media path if it exists and is valid."""
        entry = self.media_exists(source_type, source_id, format, resolution)
        return Path(entry["path"]) if entry else None


# ==================== Stage Checkpointer ====================

    def stage_checkpoint(self, job_id: str, stage: str, input_fingerprint: str,
                         output_paths: list[Path], metadata: dict | None = None) -> dict:
        """Save a completed stage checkpoint."""
        with self._connect() as con:
            con.execute("""
                INSERT OR REPLACE INTO job_checkpoints
                (job_id, stage, input_fingerprint, output_paths, completed_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (job_id, stage, input_fingerprint, json.dumps([str(p) for p in output_paths]),
                  now(), json.dumps(metadata) if metadata else None))

        return {"stage": stage, "status": "checkpointed", "output_count": len(output_paths)}

    def get_checkpoint(self, job_id: str, stage: str) -> dict | None:
        """Get a checkpoint for a job stage."""
        with self._connect() as con:
            row = con.execute(
                "SELECT * FROM job_checkpoints WHERE job_id=? AND stage=?",
                (job_id, stage)
            ).fetchone()
            if row:
                return {
                    "job_id": row[0], "stage": row[1], "input_fingerprint": row[2],
                    "output_paths": json.loads(row[3]), "completed_at": row[4],
                    "metadata": json.loads(row[5]) if row[5] else None
                }
        return None

    def has_checkpoint(self, job_id: str, stage: str, input_fingerprint: str) -> bool:
        """Check if a valid checkpoint exists for a stage with matching input."""
        checkpoint = self.get_checkpoint(job_id, stage)
        return checkpoint is not None and checkpoint["input_fingerprint"] == input_fingerprint


# ==================== Job Store Extensions ====================

    def job_has_valid_checkpoint(self, job_id: str, stage: str, expected_keys: set[str]) -> Path | None:
        """Check if stage has checkpoint with all expected output files present."""
        checkpoint = self.get_checkpoint(job_id, stage)
        if not checkpoint:
            return None

        for path_str in checkpoint["output_paths"]:
            path = Path(path_str)
            if not path.is_file():
                return None

        return Path(checkpoint["output_paths"][0]) if checkpoint["output_paths"] else None


def fingerprint_for_stage(job: dict, stage: str, additional: dict | None = None) -> str:
    """Generate a fingerprint for cache invalidation."""
    data = {
        "source_hash": job.get("_source_hash"),
        "word_count": job.get("word_count"),
        "settings_version": job.get("settings", {}).get("version", 1),
        **(additional or {})
    }
    if stage in ("transcribe",):
        data["whisper_model"] = job.get("settings", {}).get("whisper_model", "base")
        data["whisper_device"] = job.get("settings", {}).get("whisper_device", "cpu")
    if stage in ("scout", "critic"):
        data["model"] = job.get("settings", {}).get("model")
        data["provider"] = job.get("settings", {}).get("provider")

    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# Global cache instance
_cache_instance = None

def get_cache() -> CacheManager:
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = CacheManager()
    return _cache_instance
