"""Durable editor drafts, independent of the desktop window's loopback port."""
from __future__ import annotations

import json
import re
import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from config import atomic_json, job_directory, read_json
from schemas import ClipPatch

router = APIRouter(prefix="/api/jobs", tags=["editor drafts"])
_lock = threading.RLock()


class RecoveryDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_revision: int = Field(ge=0)
    patch: ClipPatch


def _draft_path(request: Request, job_id: str, clip_id: str):
    if not re.fullmatch(r"[a-f0-9]{16}", clip_id):
        raise HTTPException(404, "Clip not found.")
    job = request.app.state.store.get(job_id)
    if not any(clip["id"] == clip_id for clip in job["clips"]):
        raise HTTPException(404, "Clip not found.")
    return job_directory(job_id) / "drafts" / f"{clip_id}.json"


@router.get("/{job_id}/clips/{clip_id}/draft")
def read_draft(request: Request, job_id: str, clip_id: str):
    with _lock:
        return {"draft": read_json(_draft_path(request, job_id, clip_id))}


@router.put("/{job_id}/clips/{clip_id}/draft")
def save_draft(request: Request, job_id: str, clip_id: str, value: RecoveryDraft):
    data = value.model_dump(mode="json", exclude_none=True)
    data["patch"].pop("expected_edit_revision", None)
    if len(json.dumps(data).encode("utf-8")) > 256 * 1024:
        raise HTTPException(413, "The recovery draft is too large. Save your edits in smaller groups.")
    with _lock:
        atomic_json(_draft_path(request, job_id, clip_id), data)
    return {"saved": True}


@router.delete("/{job_id}/clips/{clip_id}/draft")
def clear_draft(request: Request, job_id: str, clip_id: str):
    with _lock:
        _draft_path(request, job_id, clip_id).unlink(missing_ok=True)
    return {"cleared": True}
