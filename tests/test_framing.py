from pathlib import Path
import shutil
import subprocess

import pytest

import processor
from schemas import Settings


def test_crop_regions_stay_inside_the_source():
    with pytest.raises(ValueError, match="fit inside the source frame"):
        Settings(camera_crop={"x":.9,"y":0,"width":.25,"height":.2})
    with pytest.raises(ValueError):
        Settings(camera_crop={"x":float("nan"),"y":0,"width":.25,"height":.2})


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="Bundled FFmpeg is needed")
def test_split_uses_two_distinct_regions_in_both_aspect_ratios(tmp_path: Path):
    ffmpeg = shutil.which("ffmpeg")
    source = tmp_path / "two-regions.mp4"
    subprocess.run([
        ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=red:size=160x180:duration=2.5",
        "-f", "lavfi", "-i", "color=blue:size=160x180:duration=2.5",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2.5",
        "-filter_complex", "[0:v][1:v]hstack[v]", "-map", "[v]", "-map", "2:a",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source),
    ], capture_output=True, check=True, timeout=30)
    words = [{"id": "a", "start": .1, "end": .3, "text": "Hello"},
             {"id": "b", "start": 1.5, "end": 2.2, "text": "world"}]
    settings = {
        "framing": "split", "captions": False, "normalize_audio": False,
        "remove_silence": False, "camera_share": .36,
        "camera_crop": {"x":0, "y":0, "width":.49, "height":1},
        "gameplay_crop": {"x":.51, "y":0, "width":.49, "height":1},
    }
    plan = processor.build_edit_plan(words, "a", "b", settings)
    for mode, (width, height) in (("portrait", (360, 640)), ("landscape", (640, 360))):
        path = tmp_path / f"{mode}.mp4"
        result = processor.render_clip(source, plan, path, {**settings, "output_aspect": mode}, {}, preview=True)
        assert result["qa"]["passed"]
        assert [result["qa"]["media"][key] for key in ("width", "height")] == [width, height]
        assert f"PlayResX: {1920 if mode == 'landscape' else 1080}" in path.with_suffix(".ass").read_text(encoding="utf-8")
        raw = subprocess.check_output([ffmpeg, "-v", "error", "-i", str(path), "-frames:v", "1",
                                       "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], timeout=20)
        assert len(raw) == width * height * 3
        a = (width * (height // 6) + width // 6) * 3
        b = (width * (height // 2) + width // 2) * 3
        assert raw[a] > 180 and raw[a+2] < 50
        assert raw[b+2] > 160 and raw[b] < 50

def test_legacy_youtube_project_reuses_local_media(tmp_path, monkeypatch):
    from hashlib import sha256
    import cache_manager
    import config
    import job_store

    for module in (cache_manager, config, job_store):
        monkeypatch.setattr(module, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cache_manager, "_cache_instance", None)
    store = job_store.JobStore()
    video_id = "YE7VzlLtp-4"
    earlier = store.create("Saved video", "Saved video", "url", {},
                           source_url=f"https://www.youtube.com/watch?v={video_id}")
    directory = config.job_directory(earlier["id"])
    directory.mkdir(parents=True)
    path = directory / "source.mp4"
    path.write_bytes(b"example media")
    store.update(earlier["id"], _source_path=str(path), _source_hash=sha256(path.read_bytes()).hexdigest())
    monkeypatch.setattr(processor, "probe_media", lambda _: {"has_audio": True, "height": 1080})
    monkeypatch.setattr(processor, "youtube_runtime", lambda: pytest.fail("Local reuse should skip yt-dlp startup"))
    target = tmp_path / "new-project"
    result = processor.download_video(f"https://youtu.be/{video_id}?t=5", target)
    assert result["from_cache"] and result["title"] == "Saved video"
    assert Path(result["path"]).read_bytes() == path.read_bytes()
