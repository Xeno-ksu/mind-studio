"""Copy current verified MP4s to a user-selected project folder."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from config import job_directory
from model_endpoint import desktop_mode

router = APIRouter(prefix="/api/jobs", tags=["export folders"])
_dialog_lock = threading.Lock()


def safe_name(label: str, fallback: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", label).strip(" .")[:60].rstrip(" .") or fallback


def choose_parent() -> Path | None:
    if not desktop_mode() or os.name != "nt":
        raise HTTPException(409, "Open MindCut Studio as a Windows app to choose an export folder.")
    from webview import FileDialog, windows

    if not windows:
        raise HTTPException(409, "Wait for the MindCut window to open, then try again.")
    if not _dialog_lock.acquire(blocking=False):
        raise HTTPException(409, "Finish choosing the open folder first.")
    try:
        from System import Func, String

        window = windows[0]
        form = window.gui.BrowserView.instances.get(window.uid) if window.gui else None
        if form is None:
            raise HTTPException(409, "Wait for the MindCut window to open, then try again.")
        videos = Path.home() / "Videos"

        def pick():
            selection = window.create_file_dialog(FileDialog.FOLDER, directory=str(videos))
            return str(selection[0]) if selection else None

        # WinForms file dialogs use COM and must open on the window's STA thread.
        selected = form.Invoke(Func[String](pick))
        return Path(str(selected)) if selected else None
    finally:
        _dialog_lock.release()


def make_export_folder(parent: Path, job: dict) -> Path:
    root = parent.resolve(strict=True)
    folder = root / f"MindCut - {safe_name(job['name'], 'Project')} [{job['id'][:8]}]"
    folder.mkdir(exist_ok=True)
    if folder.resolve(strict=True) != folder:
        raise ValueError("Choose a parent folder with a regular project directory.")
    return folder


def _file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _publish_copy(source: Path, folder: Path, stem: str) -> bool:
    """Commit a full copy without replacing any user file or earlier revision."""
    size = source.stat().st_size
    if not size:
        raise ValueError("The verified export file is empty. Render it again.")
    pending = None
    digest = None
    try:
        for index in range(1, 1000):
            suffix = f" ({index})" if index > 1 else ""
            destination = folder / f"{stem}{suffix}.mp4"
            if destination.exists() or destination.is_symlink():
                if not destination.is_symlink() and destination.is_file() and destination.stat().st_size == size:
                    digest = digest or _file_hash(source)
                    if digest == _file_hash(destination):
                        return False
                continue
            if pending is None:
                descriptor, name = tempfile.mkstemp(prefix=".mindcut-copy-", dir=folder)
                pending = Path(name)
                with os.fdopen(descriptor, "wb") as target, source.open("rb") as original:
                    shutil.copyfileobj(original, target)
                    target.flush()
                    os.fsync(target.fileno())
            try:
                if os.name == "nt":
                    pending.rename(destination)
                else:
                    os.link(pending, destination)
                return True
            except FileExistsError:
                if destination.is_symlink() or not destination.is_file() or destination.stat().st_size != size:
                    continue
                digest = digest or _file_hash(pending)
                if digest == _file_hash(destination):
                    return False
        raise ValueError("Too many files already use this export name. Choose another folder.")
    finally:
        if pending:
            pending.unlink(missing_ok=True)


def sync_saved_exports(store, job_id: str) -> int:
    job = store.get(job_id)
    root = job.get("_export_folder")
    if not root:
        return 0
    folder = Path(root)
    if not folder.is_dir() or folder.resolve() != folder:
        raise ValueError("The export folder is unavailable. Choose it again from the project.")
    project = job_directory(job_id).resolve()
    copied = 0
    for clip in job["clips"]:
        filename = clip.get("_export_file")
        qa = clip.get("export_qa") or clip.get("qa") or {}
        if not filename or clip.get("export_revision") != clip["revision"] or qa.get("passed") is not True:
            continue
        source = (project / filename).resolve()
        if not source.is_relative_to(project) or source.suffix.lower() != ".mp4" or not source.is_file():
            raise ValueError("A verified export file is missing. Render the affected clip again.")
        title = safe_name(clip.get("title") or "", "Clip")
        stem = f"{title} [{clip['id'][:8]}]-r{clip['revision']}"
        copied += _publish_copy(source, folder, stem)
    return copied


def _set_folder(store, job_id: str, folder: Path | None) -> None:
    def set_path(job):
        if job["status"] in {"running", "queued"}:
            raise HTTPException(409, "Wait for the project to finish processing before changing the export folder.")
        job["_export_folder"] = str(folder) if folder else None

    store.mutate(job_id, set_path)


@router.post("/{job_id}/export-folder")
def save_folder(request: Request, job_id: str):
    store = request.app.state.store
    job = store.get(job_id)
    if job["status"] in {"running", "queued"}:
        raise HTTPException(409, "Wait for the project to finish processing before changing the export folder.")
    parent = choose_parent()
    if parent is None:
        return {"cancelled": True}
    try:
        folder = make_export_folder(parent, job)
    except OSError as exc:
        raise ValueError("MindCut could not create the export folder. Choose a writable location.") from exc
    _set_folder(store, job_id, folder)
    try:
        return {"folder": str(folder), "copied": sync_saved_exports(store, job_id)}
    except (OSError, ValueError):
        return {"folder": str(folder), "warning": "Folder selected. Some copies could not be saved. Check folder access, available space, and the current renders."}


@router.delete("/{job_id}/export-folder")
def clear_folder(request: Request, job_id: str):
    _set_folder(request.app.state.store, job_id, None)
    return {"folder": None}


@router.post("/{job_id}/export-folder/open")
def open_saved_folder(request: Request, job_id: str):
    path = request.app.state.store.get(job_id).get("_export_folder")
    if not path or not Path(path).is_dir():
        raise ValueError("The export folder is unavailable. Choose it again from the project.")
    if not desktop_mode() or os.name != "nt":
        return {"ok": False, "message": f"Open this folder on the computer running MindCut: {path}"}
    try:
        os.startfile(path)
    except OSError as exc:
        raise ValueError("Windows could not open the export folder.") from exc
    return {"ok": True, "message": "Opened the saved videos folder."}
