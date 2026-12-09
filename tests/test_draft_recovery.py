from types import SimpleNamespace

from draft_recovery import RecoveryDraft, clear_draft, read_draft, save_draft
from job_store import JobStore


def test_draft_survives_a_new_store_and_leaves_committed_edits_unchanged(tmp_path, monkeypatch):
    store = JobStore(tmp_path / "studio.sqlite3")
    job = store.create("Sample", "source.mp4", "upload", {})
    clip_id = "a" * 16
    clip = {"id": clip_id, "metadata": {"hook": "Saved text"}}
    store.update(job["id"], clips=[clip])
    monkeypatch.setattr("draft_recovery.job_directory", lambda _job_id: tmp_path / "project")
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(store=store)))
    value = RecoveryDraft(base_revision=2, patch={"metadata": {"hook": "Recovery text"}})
    assert save_draft(request, job["id"], clip_id, value) == {"saved": True}

    restarted = JobStore(store.path)
    request.app.state.store = restarted
    assert read_draft(request, job["id"], clip_id)["draft"] == value.model_dump(exclude_none=True)
    assert restarted.get(job["id"])["clips"] == [clip]
    assert clear_draft(request, job["id"], clip_id) == {"cleared": True}
    assert read_draft(request, job["id"], clip_id) == {"draft": None}
