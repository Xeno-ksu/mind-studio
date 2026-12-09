"""MindCut Studio's same-origin localhost API and frontend."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.background import BackgroundTask
from starlette.middleware.trustedhost import TrustedHostMiddleware

from config import DATA_DIR, MAX_UPLOAD_BYTES, ROOT, VERSION, atomic_json, job_directory, public_settings, read_json, redact_error, runtime_settings, save_runtime
from job_store import JobStore
from schemas import AnalysisMode, ClipAction, ClipPatch, ManualClip, Metadata, PerformanceEntry, PresetInput, RetryAction, Settings
from workflow import JobManager, new_clip
from export_folders import router as export_folder_router
from draft_recovery import router as draft_router
from publishing import PublishingStore, PublishManager
from publishing_api import router as publishing_router
from publishing_config import get_config as publishing_settings, redact as redact_publishing
from publishing_provider import ProviderError
from model_endpoint import containerized, local_model_host, desktop_mode
from assistant_studio import AssistantService, router as assistant_router
from cache_manager import get_cache
from workstation_health import ResourceSampler

resources = ResourceSampler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.store = JobStore()
    app.state.manager = JobManager(app.state.store)
    app.state.publishing_store = PublishingStore(DATA_DIR / "publishing.sqlite3")
    app.state.publisher = PublishManager(app.state.publishing_store, app.state.store, publishing_settings)
    app.state.assistant = AssistantService(app.state.store, app.state.publishing_store, manager=app.state.manager)
    app.state.manager.start()
    app.state.publisher.start()
    app.state.assistant.start()
    try:
        yield
    finally:
        app.state.assistant.close()
        app.state.publisher.close()
        app.state.manager.close()


app = FastAPI(title="MindCut Studio", version=VERSION, lifespan=lifespan)
allowed_hosts = [s.strip() for s in os.environ.get("MINDCUT_ALLOWED_HOSTS", "127.0.0.1,localhost,[::1],testserver").split(",") if s.strip()]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)


@app.middleware("http")
async def local_request_guard(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("X-MindCut-Client") != "studio":
            return JSONResponse({"detail": "Open MindCut Studio to make changes."}, status_code=403)
        origin = request.headers.get("origin")
        if origin:
            try:
                origin_host = urlsplit(origin).netloc
            except ValueError:
                origin_host = ""
            if origin_host != request.headers.get("host"):
                return JSONResponse({"detail": "Cross-origin changes are not allowed."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ValueError)
async def value_error(request, exc):
    return JSONResponse({"detail": redact_publishing(redact_error(exc))}, status_code=400)


@app.exception_handler(ProviderError)
async def publishing_error(request, exc):
    return JSONResponse({"detail": redact_publishing(str(exc)), "uncertain": bool(getattr(exc, "uncertain", False))}, status_code=502)


@app.exception_handler(KeyError)
async def missing(request, exc):
    return JSONResponse({"detail": str(exc).strip("'")}, status_code=404)


@app.exception_handler(ValidationError)
async def schema_error(request, exc):
    return JSONResponse({"detail": "; ".join(str(e["msg"]) for e in exc.errors())}, status_code=422)


def store() -> JobStore:
    return app.state.store


def manager() -> JobManager:
    return app.state.manager


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if not k.startswith("_")}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def media_url(job_id, filename):
    return f"/api/jobs/{job_id}/media/{quote(filename)}" if filename else None


def public_clip(clip):
    value = clean(clip)
    value.setdefault("edit_revision", 0)
    for kind in ("preview", "export", "thumbnail"):
        value[f"{kind}_url"] = media_url(clip["job_id"], clip.get(f"_{kind}_file"))
    value["subtitle_url"] = media_url(clip["job_id"], clip.get("_srt_file"))
    value["manual"] = clip.get("_manual", False)
    value["metadata_error"] = clip.get("_metadata_error")
    value["preview_stale"] = clip.get("preview_revision") != clip["revision"]
    value["export_stale"] = clip.get("export_revision") != clip["revision"]
    return value


def public_job(job, detail=True):
    value = clean(job)
    value["clips"] = [public_clip(c) for c in job["clips"]]
    value["manual"] = job.get("_manual", False)
    value["detail"] = job.get("_detail", "")
    value["last_progress_at"] = job.get("_progress_at")
    source = Path(job["_source_path"]) if job.get("_source_path") else None
    value["source_missing"] = source is not None and not source.is_file()
    value["source_video_url"] = media_url(job["id"], source.name) if source and not value["source_missing"] else None
    value["export_folder"] = job.get("_export_folder")
    value["transcript_url"] = f"/api/jobs/{job['id']}/transcript" if job["word_count"] else None
    value["events"] = store().events(job["id"]) if detail else []
    return value


def idle_job(job_id):
    job = store().get(job_id)
    check_idle(job)
    return job


def check_idle(job):
    if job["status"] in ("running", "queued"):
        raise HTTPException(409, "Wait for this operation to finish or cancel it before editing.")


def word_range(job_id, start_id, end_id):
    data = read_json(job_directory(job_id) / "transcript.json")
    if not data:
        raise ValueError("The transcript is not ready yet.")
    words = data["words"]
    positions = {w["id"]: i for i, w in enumerate(words)}
    if start_id not in positions or end_id not in positions:
        raise ValueError("Clip boundaries must reference real transcript words.")
    start, end = positions[start_id], positions[end_id]
    if end < start:
        raise ValueError("End word must follow the start word.")
    if words[end]["end"] - words[start]["start"] > 180:
        raise ValueError("Select a clip of at most three minutes.")
    return words, words[start:end + 1]


@app.get("/api/health")
def health():
    from processor import youtube_runtime
    cfg = runtime_settings()
    ffmpeg, ffprobe = bool(shutil.which("ffmpeg")), bool(shutil.which("ffprobe"))
    transcription = importlib.util.find_spec("faster_whisper") is not None
    downloader = importlib.util.find_spec("yt_dlp") is not None
    ejs = importlib.util.find_spec("yt_dlp_ejs") is not None
    js_runtime = youtube_runtime()
    local = local_model_host(urlsplit(cfg["base_url"]).hostname)
    return {
        "ok": ffmpeg and ffprobe, "version": VERSION, "ffmpeg": ffmpeg, "ffprobe": ffprobe,
        "transcription_installed": transcription, "downloader_installed": downloader,
        "youtube_ready": downloader and ejs and js_runtime["ok"],
        "provider": cfg["provider"], "model": cfg["model"], "local_mode": local, "containerized": containerized(),
        "desktop_mode": desktop_mode(),
        "data_dir": str(DATA_DIR), "active_jobs": sum(j["status"] in ("running", "queued") for j in store().list()),
        "checks": [
            {"name": "FFmpeg", "ok": ffmpeg, "message": "Ready for encoding" if ffmpeg else "Install FFmpeg and add its bin folder to PATH."},
            {"name": "ffprobe", "ok": ffprobe, "message": "Ready for media verification" if ffprobe else "Install ffprobe together with FFmpeg."},
            {"name": "Transcription", "ok": transcription, "message": "Local transcription installed; a Whisper model downloads on first use." if transcription else "Install dependencies from requirements.txt."},
            {"name": "URL downloads", "ok": downloader, "message": "yt-dlp installed" if downloader else "Install yt-dlp to enable source URLs."},
            {"name": "YouTube support", "ok": downloader and ejs and js_runtime["ok"], "message": f"Automatic link downloads ready · {js_runtime['name']} {js_runtime.get('version', '')}" if downloader and ejs and js_runtime["ok"] else "Rerun setup to install yt-dlp, its EJS scripts and the Deno runtime."},
        ],
    }


@app.get("/api/workstation/health")
def workstation_health():
    jobs = store().list()
    active = next((job for job in jobs if job["status"] == "running"), None)
    return {
        **resources.sample(DATA_DIR),
        "job_worker": manager().thread.is_alive(),
        "queued_jobs": sum(job["status"] == "queued" for job in jobs),
        "last_render_speed": next((job["last_render_speed"] for job in jobs if "last_render_speed" in job), None),
        "active_job": (
            {"id": active["id"], "stage": active["stage"], "detail": active.get("_detail"),
             "last_progress_at": active.get("_progress_at")} if active else None),
        "errors": [{"id": job["id"], "stage": job["stage"], "message": job["error"]}
                   for job in jobs if job.get("error")][:3],
    }


@app.get("/api/settings")
def get_settings():
    return public_settings()


@app.put("/api/settings")
def put_settings(values: dict = Body(...)):
    # Status-only API fields are tolerated when the UI resubmits its settings form.
    for key in ("api_key_configured", "local_mode"):
        values.pop(key, None)
    return save_runtime(values)


@app.post("/api/settings/test")
def test_settings():
    from llm_client import LLMClient, LLMError
    cfg = runtime_settings()
    cfg["timeout"] = min(cfg["timeout"], 12)
    try:
        return LLMClient(cfg).health()
    except LLMError as exc:
        return {"ok": False, "message": str(exc)}


@app.post("/api/settings/models")
def list_provider_models():
    from llm_client import LLMClient, LLMError
    try:
        return LLMClient(runtime_settings(), require_model=False).list_models()
    except LLMError as exc:
        return {"ok": False, "message": str(exc), "models": [], "selected_model": "", "selected_available": None}


@app.post("/api/settings/test-generation")
def test_provider_generation():
    from llm_client import LLMClient, LLMError
    cfg = runtime_settings()
    cfg["timeout"] = min(cfg["timeout"], 45)
    cfg["max_tokens"] = 256
    try:
        return LLMClient(cfg, total_budget=3).probe()
    except LLMError as exc:
        return {"ok": False, "message": str(exc), "calls_used": 0, "warnings": []}


@app.get("/api/youtube/preview")
def youtube_link_preview(url: str = Query(min_length=1, max_length=4096)):
    from youtube_preview import video_preview
    return video_preview(url)


@app.get("/api/jobs")
def jobs():
    return {"jobs": [public_job(job, detail=False) for job in store().list()]}


@app.get("/api/jobs/{job_id}")
def job_detail(job_id: str):
    return public_job(store().get(job_id))


@app.post("/api/jobs", status_code=202)
async def create_job(file: UploadFile | None = File(default=None), url: str | None = Form(default=None), name: str = Form(default=""), settings: str = Form(default="{}"), transcript: UploadFile | None = File(default=None), manual: bool = Form(default=False)):
    if bool(file and file.filename) == bool(url and url.strip()):
        raise ValueError("Choose one video file or one supported video URL.")
    try:
        supplied = json.loads(settings)
    except json.JSONDecodeError:
        raise ValueError("Project settings are not valid JSON.")
    opts = Settings.model_validate({**runtime_settings()["defaults"], **supplied}).model_dump()
    url = url.strip() if url else None
    if url:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Use a public HTTP(S) video URL without embedded credentials.")
        if len(url) > 4000:
            raise ValueError("The source URL is too long.")
    source_name = Path((file.filename or "source.mp4").replace("\\", "/")).name if file else urlsplit(url).hostname
    suffix = Path(source_name).suffix.lower() if file else ""
    if file and suffix not in (".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi"):
        raise ValueError("Choose MP4, MKV, MOV, WebM, M4V or AVI media.")
    job = store().create(name.strip(), source_name, "upload" if file else "url", opts, source_url=url, _manual=manual, _name_custom=bool(name.strip()))
    folder = job_directory(job["id"])
    folder.mkdir(parents=True, exist_ok=True)
    try:
        if file:
            target = folder / ("source" + suffix)
            size = 0
            with target.open("wb") as stream:
                while block := await file.read(1024 * 1024):
                    size += len(block)
                    if size > MAX_UPLOAD_BYTES:
                        raise ValueError(f"This file exceeds the configured {MAX_UPLOAD_BYTES // (1024**2)} MB upload limit.")
                    stream.write(block)
            if not size:
                raise ValueError("The uploaded file is empty.")
            store().update(job["id"], _source_path=str(target))
        if transcript:
            data = await transcript.read(25 * 1024 * 1024 + 1)
            if len(data) > 25 * 1024 * 1024:
                raise ValueError("Imported word timings must be smaller than 25 MB.")
            try:
                parsed = json.loads(data)
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ValueError("Import a JSON array of timestamped words or an object with a words array.")
            atomic_json(folder / "imported-transcript.json", parsed)
            store().update(job["id"], _transcript_input_file="imported-transcript.json")
        manager().submit(job["id"])
    except Exception as exc:
        store().update(job["id"], status="failed", error=redact_error(exc))
        if file and 'target' in locals() and target.exists() and target.stat().st_size > MAX_UPLOAD_BYTES:
            target.unlink()
        raise
    finally:
        if file:
            await file.close()
        if transcript:
            await transcript.close()
    return public_job(store().get(job["id"]))


@app.get("/api/jobs/{job_id}/transcript")
def transcript(job_id: str):
    job = store().get(job_id)
    folder = job_directory(job_id)
    data = read_json(folder / "transcript.json")
    if not data:
        raise HTTPException(409, "The transcript is not ready yet.")
    return {"words": data["words"], "waveform": read_json(folder / "waveform.json", []), "duration": job["source_info"]["duration"]}


@app.post("/api/jobs/{job_id}/cancel")
def cancel(job_id: str):
    manager().cancel(job_id)
    return public_job(store().get(job_id))


@app.post("/api/jobs/{job_id}/resume", status_code=202)
def resume(job_id: str):
    job = idle_job(job_id)
    manager().submit(job_id, job.get("_action", "analyze"), job.get("_target_clips"))
    return public_job(store().get(job_id))


@app.post("/api/jobs/{job_id}/relink")
def relink_source(job_id: str, file: UploadFile = File()):
    """Attach an exact copy of the original media without changing the edit timeline."""
    folder = job_directory(job_id)
    temporary = None
    try:
        job = idle_job(job_id)
        original = job.get("_source_path")
        expected_hash = job.get("_source_hash")
        if not expected_hash:
            raise HTTPException(409, "This project has no verified source to match. Import this video as a new project.")
        if original and Path(original).is_file():
            raise HTTPException(409, "The original video is already available.")
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in (".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi"):
            raise ValueError("Choose the original MP4, MKV, MOV, WebM, M4V or AVI file.")
        folder.mkdir(parents=True, exist_ok=True)
        temporary = folder / f".relink-{uuid.uuid4().hex}.tmp"
        final = folder / f"source-restored-{uuid.uuid4().hex[:12]}{suffix}"
        size = 0
        digest = hashlib.sha256()
        with temporary.open("xb") as stream:
            for block in iter(lambda: file.file.read(1024 * 1024), b""):
                size += len(block)
                if size > MAX_UPLOAD_BYTES:
                    raise ValueError(f"This file exceeds the configured {MAX_UPLOAD_BYTES // (1024**2)} MB upload limit.")
                digest.update(block)
                stream.write(block)
        if not size or digest.hexdigest() != expected_hash:
            raise HTTPException(409, "This file does not match the original video. Choose the original to keep its timings and edits.")

        def replace_source(current):
            check_idle(current)
            if current.get("_source_path") != original or current.get("_source_hash") != expected_hash:
                raise HTTPException(409, "The project source changed. Reopen the project before trying again.")
            if original and Path(original).is_file():
                raise HTTPException(409, "The original video is already available.")
            os.replace(temporary, final)
            current["_source_path"] = str(final)

        try:
            restored = store().mutate(job_id, replace_source)
        except Exception:
            final.unlink(missing_ok=True)
            raise
        store().event(job_id, "ingest", "Restored the original local video. Existing edits and timings are available.")
        return public_job(restored)
    finally:
        file.file.close()
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@app.post("/api/jobs/{job_id}/analysis-mode", status_code=202)
def change_analysis_mode(job_id: str, mode: AnalysisMode = Body(embed=True)):
    job = idle_job(job_id)
    manager().submit(job["id"], analysis_mode=mode)
    return public_job(store().get(job_id))


@app.post("/api/jobs/{job_id}/retry", status_code=202)
def retry(job_id: str, action: RetryAction = Body(default_factory=RetryAction)):
    job = idle_job(job_id)
    stage = action.stage or job.get("_action", "analyze")
    if stage in ("prepare", "review"):
        stage = "preview" if job["clips"] else "analyze"
    if stage in ("ingest", "transcribe", "scout", "critic"):
        # A completed checkpoint is retained; failed stages have no valid checkpoint.
        stage = "analyze"
    if stage not in ("analyze", "preview", "render", "metadata"):
        raise ValueError("Choose analyze, preview, render or metadata to retry.")
    ids = [action.clip_id] if action.clip_id else None
    validate_action(job, ids, require_clips=stage != "analyze")
    manager().submit(job_id, stage, ids)
    return public_job(store().get(job_id))


def validate_action(job, clip_ids, require_clips=True):
    available = {c["id"] for c in job["clips"]}
    if require_clips and not available:
        raise ValueError("Select a transcript passage to create a clip first.")
    if clip_ids is not None and (not clip_ids or len(set(clip_ids)) != len(clip_ids) or not set(clip_ids) <= available):
        raise ValueError("Select one or more existing clip IDs without duplicates.")


@app.post("/api/jobs/{job_id}/render", status_code=202)
def render(job_id: str, action: ClipAction = Body(default_factory=ClipAction)):
    job = idle_job(job_id)
    validate_action(job, action.clip_ids)
    manager().submit(job_id, "render", action.clip_ids)
    return public_job(store().get(job_id))


@app.post("/api/jobs/{job_id}/preview", status_code=202)
def preview(job_id: str, action: ClipAction = Body(default_factory=ClipAction)):
    job = idle_job(job_id)
    validate_action(job, action.clip_ids)
    manager().submit(job_id, "preview", action.clip_ids)
    return public_job(store().get(job_id))


@app.post("/api/jobs/{job_id}/metadata", status_code=202)
def metadata(job_id: str, action: ClipAction = Body(default_factory=ClipAction)):
    job = idle_job(job_id)
    validate_action(job, action.clip_ids)
    manager().submit(job_id, "metadata", action.clip_ids)
    return public_job(store().get(job_id))


@app.post("/api/jobs/{job_id}/clips", status_code=201)
def add_clip(job_id: str, value: ManualClip):
    job = idle_job(job_id)
    if len(job["clips"]) >= 30:
        raise ValueError("A project supports up to 30 clips.")
    words, selected = word_range(job_id, value.start_word_id, value.end_word_id)
    candidate = {**value.model_dump(), "theme": "Manual selection", "evidence": " ".join(w["text"] for w in selected)}
    clip = new_clip(job, candidate, words, manual=True)
    def change(j):
        check_idle(j)
        if len(j["clips"]) >= 30:
            raise ValueError("A project supports up to 30 clips.")
        j["clips"].append(clip)
        j["status"], j["stage"], j["strategy"] = "review", "review", None
    store().mutate(job_id, change)
    store().event(job_id, "review", "Added a manual transcript selection.")
    return public_clip(clip)


@app.patch("/api/jobs/{job_id}/clips/{clip_id}")
def update_clip(job_id: str, clip_id: str, patch: ClipPatch):
    job = idle_job(job_id)
    original = next((c for c in job["clips"] if c["id"] == clip_id), None)
    if not original:
        raise KeyError("Clip not found.")
    edit_revision = original.get("edit_revision", 0)
    conflict = "This clip changed after you opened it. Reload the saved clip before trying again."
    if patch.expected_edit_revision is not None and patch.expected_edit_revision != edit_revision:
        raise HTTPException(409, conflict)
    clip = dict(original)
    changes = patch.model_dump(exclude_none=True)
    for key in ("start_word_id", "end_word_id"):
        if key in changes:
            clip[key] = changes[key]
    words, selected = word_range(job_id, clip["start_word_id"], clip["end_word_id"])
    selected_ids = {w["id"] for w in selected}
    if "settings" in changes:
        clip["settings"] = Settings.model_validate({**clip["settings"], **changes["settings"]}).model_dump()
    if "metadata" in changes:
        clip["metadata"] = Metadata.model_validate({**clip["metadata"], **changes["metadata"]}).model_dump()
        if clip["metadata"] != original["metadata"]:
            clip["_metadata_user_edited"] = True
            clip["_metadata_done"] = True
    if "word_overrides" in changes:
        overrides = changes["word_overrides"]
        if not set(overrides) <= {w["id"] for w in words}:
            raise ValueError("Caption edits must reference actual transcript words.")
        if any(not text.strip() or len(text) > 100 or len(text.strip().split()) != 1 for text in overrides.values()):
            raise ValueError("Each caption correction must remain one word. Select different boundaries to change the passage.")
        clip["word_overrides"] = {k: v.strip() for k, v in overrides.items()}
    if "excluded_word_ids" in changes:
        excluded = changes["excluded_word_ids"]
        if not set(excluded) <= selected_ids or len(excluded) != len(set(excluded)):
            raise ValueError("Removed words must be distinct IDs inside this clip.")
        if set(excluded) == selected_ids:
            raise ValueError("Keep at least one spoken word in the clip.")
        clip["excluded_word_ids"] = excluded
    else:
        clip["excluded_word_ids"] = [w for w in clip["excluded_word_ids"] if w in selected_ids]
    render_keys = {"caption_preset", "framing", "output_aspect", "crop_x", "crop_y",
                   "camera_share", "camera_crop", "gameplay_crop", "captions", "hook_overlay",
                   "remove_silence", "silence_threshold", "silence_keep", "zoom", "normalize_audio",
                   "font_size", "safe_bottom", "accent_color"}
    content_changed = any(clip[k] != original[k] for k in ("start_word_id", "end_word_id", "word_overrides", "excluded_word_ids"))
    old_settings = Settings.model_validate(original["settings"]).model_dump()
    clip["settings"] = Settings.model_validate(clip["settings"]).model_dump()
    style_changed = any(clip["settings"][k] != old_settings[k] for k in render_keys)
    hook_changed = clip["metadata"]["hook"] != original["metadata"]["hook"] and clip["settings"]["hook_overlay"]
    if content_changed or style_changed or hook_changed:
        clip["revision"] += 1
        clip["status"] = "pending"
        clip["qa"] = None
        clip["error"] = None
    clip["source_start"], clip["source_end"] = selected[0]["start"], selected[-1]["end"]
    if content_changed:
        clip["_metadata_done"] = False
        clip["editorial_stale"] = True
        message = "This passage changed. Review its meaning and copy before publishing."
        if message not in clip["warnings"]:
            clip["warnings"] = [*clip["warnings"], message]
    # Compute the changed duration immediately without re-transcribing or rendering.
    from processor import build_edit_plan
    from workflow import transcript_for_clip
    plan = build_edit_plan(transcript_for_clip(words, clip), clip["start_word_id"], clip["end_word_id"], clip["settings"], excluded_word_ids=clip["excluded_word_ids"], silences=(read_json(job_directory(job_id) / "silences.json", {}) or {}).get("silences"))
    clip["duration"] = plan["duration"]
    clip["edit_revision"] = edit_revision + 1

    def replace(j):
        check_idle(j)
        index = next((i for i, value in enumerate(j["clips"]) if value["id"] == clip_id), None)
        if index is None:
            raise KeyError("Clip not found.")
        if j["clips"][index] != original:
            raise HTTPException(409, conflict)
        j["clips"][index] = clip
        if content_changed or style_changed or hook_changed:
            j["status"], j["stage"] = "review", "review"
        if content_changed or clip["metadata"] != original["metadata"]:
            j["strategy"] = None
    store().mutate(job_id, replace)
    store().event(job_id, "review", "Saved clip edits. " + ("Preview and export need regeneration." if content_changed or style_changed or hook_changed else "Video is unchanged."))
    return public_clip(clip)


@app.delete("/api/jobs/{job_id}/clips/{clip_id}")
def remove_clip(job_id: str, clip_id: str):
    job = idle_job(job_id)
    if not any(c["id"] == clip_id for c in job["clips"]):
        raise KeyError("Clip not found.")
    def remove(j):
        check_idle(j)
        j["clips"] = [c for c in j["clips"] if c["id"] != clip_id]
        j["strategy"] = None
    store().mutate(job_id, remove)
    return {"ok": True}


@app.get("/api/jobs/{job_id}/media/{filename}")
def media(job_id: str, filename: str):
    job = store().get(job_id)
    if filename != Path(filename).name or "\\" in filename:
        raise HTTPException(404, "File not found.")
    permitted = {Path(job["_source_path"]).name} if job.get("_source_path") else set()
    for clip in job["clips"]:
        permitted.update(clip.get(key) for key in ("_preview_file", "_thumbnail_file") if clip.get(key))
        if clip.get("export_revision") == clip["revision"]:
            permitted.update(clip.get(key) for key in ("_export_file", "_srt_file", "_ass_file") if clip.get(key))
    if filename not in permitted:
        raise HTTPException(409, "This export is out of date or unavailable. Render the current version.")
    path = (job_directory(job_id) / filename).resolve()
    if not path.is_relative_to(job_directory(job_id).resolve()) or not path.is_file():
        raise HTTPException(404, "File not found.")
    return FileResponse(path, media_type="video/mp4" if path.suffix == ".mp4" else None)


@app.get("/api/jobs/{job_id}/manifest")
def manifest(job_id: str):
    return project_manifest(store().get(job_id))


def project_manifest(job):
    provenance = {c["id"]: c.get("_metadata_provenance") for c in job["clips"] if c.get("_metadata_provenance")}
    project = public_job(job)
    project.pop("export_folder", None)
    return {"format": "mindcut-project", "version": 1, "application_version": VERSION, "source_sha256": job.get("_source_hash"), "project": project, "stage_records": job.get("_stages", {}), "metadata_provenance": provenance, "note": "Edit recipe and copy; source video is stored separately in the project folder."}


@app.get("/api/jobs/{job_id}/bundle")
def bundle(job_id: str):
    job = idle_job(job_id)
    clips = [c for c in job["clips"] if c.get("export_revision") == c["revision"] and c.get("_export_file")
             and (c.get("export_qa") or c.get("qa") or {}).get("passed") is not False]
    if not clips:
        raise HTTPException(409, "Render at least one current, verified export first.")
    folder = job_directory(job_id).resolve()
    missing_export = "A current MP4 is missing or empty. Render the affected clip again before downloading the bundle."
    exports = []
    for clip in clips:
        path = (folder / clip["_export_file"]).resolve()
        if not path.is_relative_to(folder) or path.suffix.lower() != ".mp4" or not path.is_file() or not path.stat().st_size:
            raise HTTPException(409, missing_export)
        exports.append((clip, path))
    temporary = folder / f".bundle-{uuid.uuid4().hex}.zip"
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            for index, (clip, path) in enumerate(exports, 1):
                safe_title = re.sub(r"[^A-Za-z0-9 _-]", "", clip["title"])[:55].strip() or clip["id"]
                basename = f"{index:02d}-{safe_title}"
                archive.write(path, basename + ".mp4", compress_type=zipfile.ZIP_STORED)
                for key, extension in (("_srt_file", ".srt"), ("_ass_file", ".ass"), ("_plan_file", "-edits.json")):
                    if clip.get(key):
                        attachment = (folder / clip[key]).resolve()
                        if attachment.is_relative_to(folder) and attachment.is_file():
                            archive.write(attachment, basename + extension)
                archive.writestr(basename + "-copy.json", json.dumps(clip["metadata"], ensure_ascii=False, indent=2))
                copy_text = f"ON-SCREEN HOOK\n{clip['metadata']['hook']}\n\nTIKTOK\n{clip['metadata']['tiktok_caption']}\n{' '.join(clip['metadata']['hashtags'])}\n\nYOUTUBE SHORTS\n{clip['metadata']['youtube_title']}\n\n{clip['metadata']['youtube_description']}\n\nTags: {', '.join(clip['metadata']['youtube_tags'])}\n"
                archive.writestr(basename + "-copy.txt", copy_text)
            archive.writestr("project.json", json.dumps(project_manifest(job), ensure_ascii=False, indent=2))
            if job.get("strategy"):
                archive.writestr("posting-plan.json", json.dumps(job["strategy"], ensure_ascii=False, indent=2))
    except FileNotFoundError as exc:
        temporary.unlink(missing_ok=True)
        raise HTTPException(409, missing_export) from exc
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return FileResponse(temporary, filename="MindCut-Exports.zip", media_type="application/zip",
                        background=BackgroundTask(temporary.unlink, missing_ok=True))


@app.post("/api/jobs/{job_id}/open-folder")
def open_folder(job_id: str):
    store().get(job_id)
    folder = job_directory(job_id)
    try:
        if os.name == "nt":
            os.startfile(str(folder))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            return {"ok": False, "message": f"Open this folder on the computer running MindCut: {folder}"}
    except OSError:
        return {"ok": False, "message": f"Open this folder on the computer running MindCut: {folder}"}
    return {"ok": True, "message": "Opened the project folder on the computer running MindCut."}


@app.get("/api/presets")
def presets():
    return {"presets": store().presets()}


@app.post("/api/presets", status_code=201)
def save_preset(value: PresetInput):
    return store().save_preset(value.model_dump())


@app.delete("/api/presets/{preset_id}")
def delete_preset(preset_id: str):
    store().delete_preset(preset_id)
    return {"ok": True}


@app.get("/api/analytics")
def analytics():
    entries = store().analytics()
    by_platform = {}
    for platform in ("tiktok", "youtube"):
        subset = [e for e in entries if e["platform"] == platform]
        by_platform[platform] = {"entries": len(subset), "views": sum(e["views"] for e in subset), "likes": sum(e["likes"] for e in subset), "comments": sum(e["comments"] for e in subset), "shares": sum(e["shares"] for e in subset)}
    return {"entries": entries, "summary": {"entries": len(entries), "platforms": by_platform, "note": "Manual observations. Compare the same platform and consistent measurement windows; small samples are tentative."}}


@app.post("/api/analytics", status_code=201)
def add_analytics(value: PerformanceEntry):
    return store().add_analytics(value.model_dump(mode="json"))


@app.get("/api/cache/stats")
def cache_stats():
    """Get cache storage statistics for the dashboard."""
    cache = get_cache()
    return cache.get_cache_stats()


@app.post("/api/cache/clean")
def cache_clean(max_age_days: int = Query(default=30, ge=0, le=3650)):
    """Clean expired cache entries. Returns cleanup statistics."""
    cache = get_cache()
    sources = [job["_source_path"] for job in store().list(limit=-1) if job.get("_source_path")]
    return cache.clean_expired(max_age_days, protected_paths=sources)


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/guide/publishing")
def publishing_guide():
    return FileResponse(ROOT / "static" / "publishing-guide.html")


app.include_router(publishing_router)
app.include_router(assistant_router)
app.include_router(export_folder_router)
app.include_router(draft_router)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
