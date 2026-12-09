from pathlib import Path
from types import SimpleNamespace

import export_folders
from job_store import JobStore


def make_job(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "studio.sqlite3")
    job = store.create("Interview: first draft", "source.mp4", "upload", {})
    project = tmp_path / "source"
    project.mkdir()
    monkeypatch.setattr(export_folders, "job_directory", lambda _job_id: project)
    clip = {
        "id": "a" * 16,
        "title": "An opening / strong",
        "revision": 2,
        "export_revision": 2,
        "_export_file": "final.mp4",
        "export_qa": {"passed": True},
    }
    (project / "final.mp4").write_bytes(b"verified video fixture")
    store.update(job["id"], status="review", clips=[clip])
    return store, job, project, clip


def test_choose_parent_creates_project_folder_and_saves_verified_mp4(tmp_path, monkeypatch):
    store, job, _, _ = make_job(tmp_path, monkeypatch)
    parent = tmp_path / "Videos"
    parent.mkdir()
    monkeypatch.setattr(export_folders, "choose_parent", lambda: parent)
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(store=store)))
    response = export_folders.save_folder(request, job["id"])
    folder = Path(response["folder"])
    assert folder.parent == parent.resolve()
    assert response["copied"] == 1
    assert [file.read_bytes() for file in folder.glob("*.mp4")] == [b"verified video fixture"]
    assert store.get(job["id"])["_export_folder"] == str(folder)
    assert export_folders.sync_saved_exports(store, job["id"]) == 0
    assert export_folders.clear_folder(request, job["id"]) == {"folder": None}
    assert list(folder.glob("*.mp4"))


def test_existing_nonmatching_copy_is_preserved_and_latest_revision_is_selected(tmp_path, monkeypatch):
    store, job, project, clip = make_job(tmp_path, monkeypatch)
    folder = export_folders.make_export_folder(tmp_path, job)
    store.update(job["id"], _export_folder=str(folder))
    manual_copy = folder / "An opening   strong [aaaaaaaa]-r2.mp4"
    manual_copy.write_bytes(b"existing user file")
    assert export_folders.sync_saved_exports(store, job["id"]) == 1
    assert manual_copy.read_bytes() == b"existing user file"
    assert export_folders.sync_saved_exports(store, job["id"]) == 0
    store.update(job["id"], clips=[{**clip, "revision": 3}])
    assert export_folders.sync_saved_exports(store, job["id"]) == 0
    (project / "final-r3.mp4").write_bytes(b"new version")
    store.update(job["id"], clips=[{**clip, "revision": 3, "export_revision": 3, "_export_file": "final-r3.mp4"}])
    assert export_folders.sync_saved_exports(store, job["id"]) == 1
    assert len(list(folder.glob("*.mp4"))) == 3
    assert not list(folder.glob(".mindcut-copy-*"))


def test_cancelled_folder_picker_leaves_project_unchanged(tmp_path, monkeypatch):
    store, job, _, _ = make_job(tmp_path, monkeypatch)
    monkeypatch.setattr(export_folders, "choose_parent", lambda: None)
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(store=store)))
    assert export_folders.save_folder(request, job["id"]) == {"cancelled": True}
    assert "_export_folder" not in store.get(job["id"])
