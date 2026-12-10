"""Deterministic media tools for MindCut Studio.

No model output is executable. All media commands are assembled here, all edits
share one explicit source-to-output map, and exports are decoded before release.
Heavy functions are called only by the application's cancellable worker process.
"""
from __future__ import annotations

import array
import hashlib
import http.client
import ipaddress
import json
import math
import os
from pathlib import Path
import queue
import re
import shutil
import socket
import ssl
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable
from urllib.parse import parse_qsl, urljoin, urlsplit
from cache_manager import get_cache
from runtime_process import no_window_flags


Progress = Callable[[float, str], None]
MAX_DOWNLOAD_BYTES = 8 * 1024**3
MAX_SOURCE_SECONDS = 4 * 60 * 60
MAX_EDIT_SECONDS = 600
THREADS = max(1, min(4, os.cpu_count() or 2))
# Number of concurrent transcription chunks (respects CPU cores)
TRANSCRIBE_WORKERS = max(1, min(THREADS, 2))


def youtube_runtime() -> dict:
    """Find the dependency-installed runtime even without venv activation."""
    for name, minimum in (("deno", (2, 3)), ("node", (22, 0))):
        local = Path(sys.executable).parent / (name + (".exe" if os.name == "nt" else ""))
        binary = str(local) if local.is_file() else shutil.which(name)
        if not binary:
            continue
        try:
            check = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=5, creationflags=no_window_flags())
            match = re.search(r"(\d+)\.(\d+)", check.stdout)
            if check.returncode == 0 and match and tuple(map(int, match.groups())) >= minimum:
                return {"ok": True, "name": name, "path": binary, "version": match.group(0)}
        except (OSError, subprocess.TimeoutExpired):
            continue
    return {"ok": False, "name": None, "path": None, "message": "Run the setup script to install the YouTube JavaScript runtime (Deno), or install Node.js 22+."}


class MediaError(RuntimeError):
    """An actionable media error suitable for the job's status panel."""


def _binary(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaError(f"{name} is missing. Install FFmpeg with ffprobe, add it to PATH, and restart MindCut.")
    return path


def _render_graph_args(filters: list[str], *, windows: bool) -> list[str]:
    # The native Windows installer bundles a modern FFmpeg. Keep the timeline
    # graph out of CreateProcess's command line, which can exceed 32,767 chars
    # when the edit contains many cuts. Keep inline mode for older POSIX builds.
    return ["-/filter_complex", "filters.txt"] if windows else ["-filter_complex", ";".join(filters)]


def _local_file(path) -> Path:
    result = Path(path).expanduser().resolve()
    if not result.is_file() or result.stat().st_size == 0:
        raise MediaError("The source media file is missing or empty. Upload it again.")
    return result


def _notify(progress, fraction, message):
    if progress:
        progress(max(0.0, min(1.0, float(fraction))), message)


def _run(args, *, cwd=None, timeout=120, binary=False):
    try:
        result = subprocess.run(
            [str(x) for x in args], cwd=cwd, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
            text=not binary, encoding=None if binary else "utf-8",
            errors=None if binary else "replace", check=False, creationflags=no_window_flags(),
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError("Media processing timed out. Try a shorter source or clip, then retry.") from exc
    except OSError as exc:
        raise MediaError("Could not start the media tool. Check FFmpeg installation and folder permissions.") from exc
    if result.returncode:
        stderr = result.stderr.decode("utf-8", "replace") if binary else result.stderr
        detail = " ".join(stderr.strip().splitlines()[-4:])[:1000]
        raise MediaError(f"Media processing failed: {detail or 'the media decoder returned an error.'}")
    return result.stdout


def probe_media(path) -> dict:
    """Inspect an actual local media container; never infer metadata from a name."""
    source = _local_file(path)
    raw = _run([
        _binary("ffprobe"), "-v", "error", "-protocol_whitelist", "file,pipe",
        "-show_streams", "-show_format", "-of", "json", str(source),
    ])
    try:
        data = json.loads(raw)
        streams = data.get("streams", [])
        video = next(s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic"))
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
        width, height = int(video["width"]), int(video["height"])
        rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"
        numerator, denominator = (float(x) for x in rate.split("/")) if "/" in rate else (float(rate), 1)
        fps = numerator / denominator if denominator else 0
    except (ValueError, TypeError, KeyError, StopIteration) as exc:
        raise MediaError("This file does not contain a readable video stream and duration.") from exc
    if not math.isfinite(duration) or duration <= 0 or width <= 0 or height <= 0:
        raise MediaError("The source has invalid dimensions or duration. Re-encode it as an MP4 and try again.")
    if duration > MAX_SOURCE_SECONDS:
        raise MediaError("This source is longer than the four-hour local processing limit. Split it before importing.")
    rotation = 0
    for side_data in video.get("side_data_list", []):
        rotation = int(side_data.get("rotation", rotation))
    rotation = int(video.get("tags", {}).get("rotate", rotation))
    if abs(rotation) % 180 == 90:
        width, height = height, width
    return {
        "duration": round(duration, 6), "width": width, "height": height,
        "fps": round(fps, 3), "has_audio": audio is not None,
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name") if audio else None,
        "size_bytes": source.stat().st_size,
    }


def _public_address(url: str):
    """Resolve and validate every address; direct downloads connect to this IP."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        raise MediaError("Use a public HTTP(S) video URL without embedded login credentials.")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as exc:
        raise MediaError("The video URL contains an invalid port.") from exc
    if port not in {80, 443}:
        raise MediaError("Video URLs must use standard HTTP or HTTPS ports.")
    host = parts.hostname.encode("idna").decode("ascii")
    try:
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise MediaError("The source host could not be reached. Check the URL and connection.") from exc
    if not addresses:
        raise MediaError("The source host did not resolve to a public address.")
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0].split("%")[0])
        if not ip.is_global or (ip.version == 6 and ip.ipv4_mapped and not ip.ipv4_mapped.is_global):
            raise MediaError("Private, loopback, link-local, and reserved network sources are not allowed.")
    return parts, host, port, addresses[0][4][0]


def _canonical_youtube_url(url: str) -> str | None:
    """Accept only a single video on known YouTube origins, without DNS I/O.

    yt-dlp owns HTTPS transport for this narrowly bounded provider path. Passing
    only the reconstructed URL prevents redirect/playlist/userinfo URLs from
    reaching the extractor, and permits configured HTTP proxies to resolve the
    provider themselves. Other public sources still use IP-pinned downloads.
    """
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except (TypeError, ValueError) as exc:
        raise MediaError("The source URL is invalid. Use a complete public video link.") from exc
    known = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
    if host not in known:
        # Do not let provider-looking host suffixes or unrecognized subdomains
        # fall through as if they were official YouTube links.
        if any(host.rstrip(".").endswith(domain) or host.startswith(domain + ".")
               or f".{domain}." in host for domain in ("youtube.com", "youtu.be")):
            raise MediaError("Use a direct link on youtube.com or youtu.be; this is not a supported YouTube host.")
        return None
    if (not isinstance(url, str) or len(url) > 4096 or re.search(r"[\s\x00-\x1f\x7f\\]", url)
            or parts.scheme not in {"http", "https"}
            or parts.username is not None or parts.password is not None):
        raise MediaError("Use a public HTTP(S) YouTube video link without credentials or invalid characters.")
    try:
        if parts.port not in (None, 443 if parts.scheme == "https" else 80):
            raise ValueError
        query = parse_qsl(parts.query, keep_blank_values=True, max_num_fields=30, errors="strict")
    except (ValueError, UnicodeError) as exc:
        raise MediaError("The YouTube link contains an invalid port or query string.") from exc
    video_values = [value for key, value in query if key.casefold() == "v"]
    if any(key != "v" for key, _ in query if key.casefold() == "v"):
        raise MediaError("Use a YouTube link containing one unambiguous video ID.")
    if host == "youtu.be":
        match = re.fullmatch(r"/([A-Za-z0-9_-]{11})/?", parts.path)
        video_id = match.group(1) if match and not video_values else None
    elif parts.path == "/watch":
        video_id = video_values[0] if len(video_values) == 1 else None
    else:
        match = re.fullmatch(r"/(?:shorts|embed)/([A-Za-z0-9_-]{11})/?", parts.path)
        video_id = match.group(1) if match and not video_values else None
    if not video_id or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise MediaError("Use a direct YouTube watch, Shorts, embed or youtu.be link containing one 11-character video ID.")
    return f"https://www.youtube.com/watch?v={video_id}"


def _download_direct(url, target: Path, progress=None):
    """Bounded redirect-following download with IP pinning against DNS rebinding."""
    started = time.monotonic()
    current = url
    for _ in range(6):
        parts, host, port, address = _public_address(current)
        conn = http.client.HTTPConnection(host, port, timeout=30)
        try:
            sock = socket.create_connection((address, port), timeout=30)
            if parts.scheme == "https":
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            conn.sock = sock
            path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
            host_header = f"[{host}]" if ":" in host else host
            conn.request("GET", path, headers={"Host": host_header, "User-Agent": "MindCut/1.0", "Accept": "video/*,application/octet-stream;q=0.9,*/*;q=0.1"})
            response = conn.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader("Location")
                if not location:
                    raise MediaError("The source returned an invalid redirect.")
                current = urljoin(current, location)
                continue
            if response.status != 200:
                raise MediaError(f"The source returned HTTP {response.status}. Use an accessible video or upload the file.")
            media_type = response.getheader("Content-Type", "").split(";", 1)[0].lower()
            if "html" in media_type or "json" in media_type:
                raise MediaError("This is a webpage, not a direct video. Use a YouTube link or upload the downloaded video.")
            try:
                total = int(response.getheader("Content-Length", "0"))
            except ValueError:
                total = 0
            if total > MAX_DOWNLOAD_BYTES:
                raise MediaError("This source exceeds the 8 GB download limit.")
            written = 0
            with target.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_DOWNLOAD_BYTES or time.monotonic() - started > 3600:
                        raise MediaError("The download exceeded its size or time limit.")
                    output.write(chunk)
                    _notify(progress, written / total if total else 0, f"Downloaded {written / 1024**2:.1f} MB")
            if not written or (total and written != total):
                raise MediaError("The source download was incomplete. Retry the source.")
            return
        except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
            raise MediaError("The video download failed. Check the public URL and connection, or upload the file.") from exc
        finally:
            conn.close()
    raise MediaError("The video URL redirected too many times.")


def recover_project_download(cache, video_id: str, canonical_url: str, directory: Path) -> dict | None:
    """Restore a verified source from projects created before the shared cache."""
    from config import job_directory
    from job_store import JobStore

    for job_id, old_url, filename, checksum, title in JobStore().prior_downloads(video_id):
        try:
            previous = job_directory(job_id).resolve()
            if previous == directory or _canonical_youtube_url(old_url) != canonical_url:
                continue
            path = Path(filename).resolve()
            if not path.is_relative_to(previous) or path.suffix.lower() not in {".mp4", ".mkv", ".webm", ".mov"}:
                continue
            info = probe_media(path)
            if not info["has_audio"]:
                continue
            entry = cache.save_media("youtube", video_id, path.suffix.lstrip("."), str(info["height"]),
                                     path, expected_hash=checksum)
            materialized = cache.materialize_media(video_id, directory, verified_path=entry["path"])
            if materialized:
                return {"path": str(materialized), "title": title or "YouTube source", "from_cache": True}
        except (OSError, sqlite3.Error, ValueError, MediaError):
            continue
    return None


def download_video(url, job_dir, progress=None) -> dict:
    """Download a YouTube source or public direct video, with bounded resources and media caching."""
    source_url = str(url)
    canonical_youtube = _canonical_youtube_url(source_url)
    cache = get_cache()
    directory = Path(job_dir).resolve()

    video_id = cache.youtube_video_id(canonical_youtube) if canonical_youtube else None
    if video_id:
        cached = cache.materialize_media(video_id, directory)
        if cached is not None:
            try:
                info = probe_media(cached)
                if info["has_audio"]:
                    _notify(progress, 1, "Reused the cached YouTube download")
                    return {"path": str(cached), "title": info.get("title") or "YouTube source", "from_cache": True}
            except MediaError:
                pass
        recovered = recover_project_download(cache, video_id, canonical_youtube, directory)
        if recovered:
            _notify(progress, 1, "Reused a verified download from an earlier project")
            return recovered

    if canonical_youtube is None:
        parts, _, _, _ = _public_address(source_url)
    else:
        source_url = canonical_youtube
    directory.mkdir(parents=True, exist_ok=True)
    token = hashlib.sha256(source_url.encode()).hexdigest()[:12]
    if canonical_youtube is not None:
        try:
            import yt_dlp
        except ImportError as exc:
            raise MediaError("YouTube downloads need yt-dlp. Run the dependency installer and restart MindCut.") from exc
        runtime = youtube_runtime()
        if not runtime["ok"]:
            raise MediaError(runtime["message"])
        try:
            import yt_dlp_ejs
        except ImportError as exc:
            raise MediaError("The YouTube helper scripts are missing. Rerun Setup-Windows.ps1 or install the current requirements.txt.") from exc

        def download_progress(data):
            if data.get("status") == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                done = data.get("downloaded_bytes") or 0
                if done > MAX_DOWNLOAD_BYTES:
                    raise MediaError("The source exceeds the 8 GB download limit.")
                _notify(progress, done / total if total else 0, f"Downloading source: {done / 1024**2:.1f} MB")
            elif data.get("status") == "finished":
                _notify(progress, 0.98, "Combining the downloaded audio and video")

        def duration_filter(info, *, incomplete=False):
            if info.get("is_live"):
                return "Live streams are not supported. Use a completed video."
            if (info.get("duration") or 0) > MAX_SOURCE_SECONDS:
                return "The source exceeds the four-hour processing limit."
            return None

        class QuietLogger:
            def debug(self, message): pass
            def warning(self, message): pass
            def error(self, message): pass

        options = {
            "outtmpl": str(directory / f"source-{token}.%(ext)s"),
            "format": "bv*[height<=1080]+ba/b[height<=1080]/b", "merge_output_format": "mp4",
            "noplaylist": True, "playlist_items": "1", "max_filesize": MAX_DOWNLOAD_BYTES,
            "socket_timeout": 30, "retries": 2, "fragment_retries": 2,
            "concurrent_fragment_downloads": 1, "quiet": True, "no_warnings": True,
            "logger": QuietLogger(), "progress_hooks": [download_progress], "match_filter": duration_filter,
            "restrictfilenames": True, "overwrites": False, "continuedl": True,
        }
        options["js_runtimes"] = {runtime["name"]: {"path": runtime["path"]}}
        try:
            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.extract_info(source_url, download=True)
                if not info:
                    raise MediaError("The source was unavailable or exceeded the configured limits.")
                candidates = [Path(info.get("filepath") or downloader.prepare_filename(info))]
                candidates += sorted(directory.glob(f"source-{token}.*"))
                target = next((p for p in candidates if p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"} and p.is_file()), None)
                if target is None:
                    raise MediaError("The download did not produce a video file.")
                title = str(info.get("title") or "YouTube source")[:240]
        except MediaError:
            raise
        except Exception as exc:
            reason = str(exc).lower()
            if any(term in reason for term in ("sign in", "login", "private video", "age-restricted", "members-only")):
                message = "YouTube requires sign-in for this video. Use a public, unrestricted YouTube video link."
            elif any(term in reason for term in ("not available in your country", "geo", "region")):
                message = "YouTube does not make this video available in your region. Try another accessible link."
            elif "429" in reason or "403" in reason or "not a bot" in reason:
                message = "YouTube refused this download. Wait before retrying; the app cannot override YouTube access restrictions."
            elif any(term in reason for term in ("timed out", "timeout", "connection reset", "incomplete read", "remote end closed")):
                message = "The YouTube transfer was interrupted. Retry the download to continue from any saved partial file."
            else:
                message = "YouTube could not deliver this video. Check the link and connection, then update the downloader by rerunning setup."
            raise MediaError(message) from exc

    else:
        suffix = Path(parts.path).suffix.lower()
        if suffix not in {".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi"}:
            suffix = ".mp4"
        target = directory / f"source-{token}{suffix}"
        partial = target.with_suffix(target.suffix + ".part")
        try:
            _download_direct(source_url, partial, progress)
            probe_media(partial)
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)
        title = Path(parts.path).name[:240] or "Video source"
    info = probe_media(target)
    if not info["has_audio"]:
        raise MediaError("This source has no audio track. Choose a video with speech.")
    if video_id:
        try:
            cache.save_media("youtube", video_id, target.suffix.lstrip("."), str(info.get("height") or "unknown"), target)
        except (OSError, sqlite3.Error):
            _notify(progress, .99, "Source saved to the project; shared cache could not be written")
    _notify(progress, 1, "Source downloaded and verified")
    return {"path": str(target.resolve()), "title": title}


def transcribe(path, model="base", device="cpu", compute_type="int8", language=None, progress=None,
               checkpoint_path=None, chunk_seconds=60, overlap=1, parallel_workers=None,
               on_checkpoint=None) -> list[dict]:
    """Decode bounded windows and checkpoint only the contiguous, validated prefix."""
    from concurrent.futures import ThreadPoolExecutor
    from http.client import IncompleteRead
    import wave

    from config import atomic_json, read_json
    from schemas import validate_transcript

    source = _local_file(path)
    _notify(progress, 0, "Inspecting audio and checking for a saved speech checkpoint")
    info = probe_media(source)
    duration = float(info["duration"])
    if not info["has_audio"] or duration <= 0:
        raise MediaError("No playable audio track was found. Choose a video containing speech.")
    if device not in {"cpu", "cuda", "auto"}:
        raise MediaError("Choose CPU, CUDA, or automatic transcription device.")

    chunk_seconds = max(30, min(int(chunk_seconds), 180))
    overlap = max(.5, min(float(overlap), chunk_seconds / 4))
    workers = max(1, min(int(parallel_workers or 1), TRANSCRIBE_WORKERS)) if device == "cpu" else 1
    chunks = math.ceil(duration / chunk_seconds)
    stat = source.stat()
    identity = {"version": 3, "source_size": stat.st_size, "source_mtime_ns": stat.st_mtime_ns,
                "duration": duration, "model": str(model), "language": language, "device": device,
                "compute_type": compute_type, "chunk_seconds": chunk_seconds, "overlap": overlap}
    checkpoint = Path(checkpoint_path) if checkpoint_path else None
    if checkpoint:
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
    words, completed, detected = [], 0, language or None
    if checkpoint:
        try:
            saved = read_json(checkpoint, {}) or {}
            prefix = saved.get("next_chunk")
            if saved.get("identity") == identity and type(prefix) is int and 0 <= prefix <= chunks:
                saved_words = saved["words"]
                validated = validate_transcript(saved_words, duration) if saved_words else []
                if any((word["start"] + word["end"]) / 2 > prefix * chunk_seconds for word in validated):
                    raise ValueError("Checkpoint words exceed the committed chunk boundary.")
                words, completed = validated, prefix
                detected = language or saved.get("detected_language")
        except (ValueError, KeyError, TypeError, AttributeError):
            _notify(progress, 0, "Saved speech checkpoint failed validation; restarting speech decoding")

    if completed == chunks:
        if not words:
            raise MediaError("No speech with usable word timestamps was found in this source.")
        _notify(progress, 1, f"Recovered {len(words):,} words from the completed checkpoint")
        return words
    if on_checkpoint:
        on_checkpoint(len(words), completed, chunks)

    _notify(progress, completed / chunks, f"Loading {model} speech model on {device} ({compute_type}); first use may download weights")
    load_started = time.monotonic()
    try:
        import numpy as np
        from faster_whisper import WhisperModel
        recognizer = WhisperModel(str(model), device=device, compute_type=compute_type,
                                  cpu_threads=max(1, THREADS // workers), num_workers=workers)
    except ImportError as exc:
        raise MediaError("Local transcription could not import faster-whisper or its runtime. Run the installer repair.") from exc
    except Exception as exc:
        raise MediaError(f"Could not load the {model} speech model on {device} ({type(exc).__name__}). Check model download access and available RAM.") from exc
    load_elapsed = time.monotonic() - load_started
    rate = 16000
    first_sample = round(max(0, completed * chunk_seconds - overlap) * rate)

    try:
        with tempfile.TemporaryDirectory(prefix="mindcut-asr-", dir=checkpoint.parent if checkpoint else None) as temp:
            wav = Path(temp) / "speech.wav"
            _notify(progress, completed / chunks, f"Model loaded in {load_elapsed:.1f}s; extracting remaining audio as 16 kHz mono")
            extract_started = time.monotonic()
            _run([_binary("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
                  "-protocol_whitelist", "file,pipe", "-threads", "1", "-ss", str(first_sample / rate),
                  "-i", str(source), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(rate),
                  "-c:a", "pcm_s16le", str(wav)], timeout=max(120, duration / 2))
            extract_elapsed = time.monotonic() - extract_started
            _notify(progress, completed / chunks, f"Audio extracted in {extract_elapsed:.1f}s; decoding chunk {completed + 1}/{chunks}")

            def decode(samples, origin, index, decode_language):
                started = time.monotonic()
                core_start = index * chunk_seconds
                core_end = min(duration, core_start + chunk_seconds)
                for attempt in range(2):
                    try:
                        segments, result = recognizer.transcribe(
                            samples, language=decode_language, word_timestamps=True, vad_filter=True,
                            beam_size=1, best_of=1, condition_on_previous_text=False)
                        found = []
                        for segment in segments:
                            for token in segment.words or []:
                                start = round(max(0., min(duration, origin + float(token.start))), 6)
                                end = round(max(0., min(duration, origin + float(token.end))), 6)
                                text = str(token.word).strip()
                                midpoint = (start + end) / 2
                                if text and start < end and core_start <= midpoint < core_end:
                                    found.append({"start": start, "end": end, "text": text, "display_text": None,
                                                  "confidence": max(0., min(1., float(token.probability or 0)))})
                        return found, result, time.monotonic() - started
                    except (OSError, TimeoutError, IncompleteRead):
                        if attempt:
                            raise

            with wave.open(str(wav), "rb") as audio, ThreadPoolExecutor(max_workers=workers) as executor:
                decode_started = time.monotonic()
                initial = completed
                while completed < chunks:
                    first = completed
                    # Fill a bounded group, then persist each result in timeline order.
                    group = min(workers if detected else 1, chunks - first)
                    pending = []
                    for index in range(first, first + group):
                        begin = max(0, round((index * chunk_seconds - overlap) * rate) - first_sample)
                        end = round((min(duration, (index + 1) * chunk_seconds + overlap)) * rate) - first_sample
                        audio.setpos(min(begin, audio.getnframes()))
                        samples = np.frombuffer(audio.readframes(max(0, end - begin)), dtype="<i2").astype(np.float32) / 32768
                        pending.append(executor.submit(decode, samples, (first_sample + begin) / rate, index, detected)
                                       if samples.size else None)
                    for task in pending:
                        found, result, elapsed = task.result() if task else ([], None, 0.)
                        if not detected and result and result.language_probability >= .8:
                            detected = result.language
                        for word in found:
                            previous = words[-1] if words else None
                            if previous and (word["start"] < previous["start"] or (
                                word["text"].casefold() == previous["text"].casefold()
                                and word["start"] < previous["end"] and word["end"] <= previous["end"] + .25
                            )):
                                continue
                            words.append({"id": f"w{len(words) + 1:06d}", **word})
                        completed += 1
                        save_started = time.monotonic()
                        if checkpoint:
                            atomic_json(checkpoint, {"identity": identity, "next_chunk": completed,
                                                    "detected_language": detected, "words": words})
                        if on_checkpoint:
                            on_checkpoint(len(words), completed, chunks)
                        save_elapsed = time.monotonic() - save_started
                        wall = time.monotonic() - decode_started
                        decoded = min(duration, completed * chunk_seconds) - initial * chunk_seconds
                        speed = decoded / max(.01, wall)
                        _notify(progress, completed / chunks,
                                f"Chunk {completed}/{chunks} decoded in {elapsed:.1f}s; {len(words):,} words; "
                                f"checkpoint {save_elapsed:.2f}s; {speed:.2f}x realtime")
    except MediaError:
        raise
    except Exception as exc:
        raise MediaError(f"Speech decoding failed at chunk {completed + 1}/{chunks} ({type(exc).__name__}). Resume to continue from the saved checkpoint.") from exc
    if not words:
        raise MediaError("No speech with usable word timestamps was found. Check the source audio or try a different language/model.")
    return validate_transcript(words, duration)


def detect_silences(path, threshold=0.4) -> list[dict]:
    source = _local_file(path)
    threshold = max(0.15, min(3.0, float(threshold)))
    info = probe_media(source)
    if not info["has_audio"]:
        return []
    args = [_binary("ffmpeg"), "-hide_banner", "-nostdin", "-protocol_whitelist", "file,pipe", "-i", str(source), "-vn", "-af", f"silencedetect=noise=-36dB:d={threshold:.6f}", "-f", "null", "-"]
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=max(120, min(1200, info["duration"] * 2)), creationflags=no_window_flags())
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MediaError("Silence analysis failed or timed out. Disable silence trimming to continue.") from exc
    if result.returncode:
        raise MediaError("The source audio could not be analyzed. Disable silence trimming or re-encode the source.")
    spans, pending = [], None
    for match in re.finditer(r"silence_(start|end):\s*(-?[\d.]+)", result.stderr):
        kind, value = match.group(1), max(0.0, min(info["duration"], float(match.group(2))))
        if kind == "start":
            pending = value
        elif pending is not None and value > pending:
            spans.append({"start": pending, "end": value})
            pending = None
    if pending is not None and pending < info["duration"]:
        spans.append({"start": pending, "end": info["duration"]})
    return spans


def _validate_words(words):
    if not words:
        raise MediaError("The transcript is empty.")
    ids, previous_start = {}, -1.0
    for index, word in enumerate(words):
        try:
            key = str(word["id"])
            start, end = float(word["start"]), float(word["end"])
        except (KeyError, ValueError, TypeError) as exc:
            raise MediaError("Every transcript word needs an ID and valid start/end timestamps.") from exc
        if not key or key in ids or not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start or start < previous_start:
            raise MediaError("Transcript word IDs and timestamps must be unique, finite, ordered, and within the source.")
        ids[key] = index
        previous_start = start
    return ids


def build_edit_plan(words, start_word_id, end_word_id, settings, excluded_word_ids=None, silences=None) -> dict:
    """Build a non-destructive EDL and map every retained word onto its output."""
    ids = _validate_words(words)
    if start_word_id not in ids or end_word_id not in ids:
        raise MediaError("The clip boundary references a word that is not in this transcript.")
    first, last = ids[start_word_id], ids[end_word_id]
    if last < first:
        raise MediaError("The clip's end must follow its start.")
    excluded = set(excluded_word_ids or [])
    if excluded - ids.keys():
        raise MediaError("An excluded word is not in this transcript. Refresh the editor and try again.")
    indices = [i for i in range(first, last + 1) if words[i]["id"] not in excluded]
    if not indices:
        raise MediaError("A clip must retain at least one spoken word.")
    groups = []
    for i in indices:
        if not groups or i != groups[-1][-1] + 1:
            groups.append([i])
        else:
            groups[-1].append(i)
    threshold = max(0.15, min(3.0, float(settings.get("silence_threshold", 0.4))))
    keep = max(0.08, min(1.5, float(settings.get("silence_keep", 0.2))))
    intervals = []
    max_end = max(float(w["end"]) for w in words)
    for group in groups:
        a, b = group[0], group[-1]
        previous_end = float(words[a - 1]["end"]) if a else 0.0
        following_start = float(words[b + 1]["start"]) if b + 1 < len(words) else max_end
        start = max(0.0, float(words[a]["start"]) - min(0.08, max(0, (float(words[a]["start"]) - previous_end) / 2)))
        end = min(max_end, float(words[b]["end"]) + min(0.12, max(0, (following_start - float(words[b]["end"])) / 2)))
        cuts = []
        if settings.get("remove_silence", True):
            for left, right in zip(group, group[1:]):
                gap_start, gap_end = float(words[left]["end"]), float(words[right]["start"])
                if gap_end - gap_start <= threshold:
                    continue
                spans = silences if silences is not None else [{"start": gap_start, "end": gap_end}]
                for span in spans:
                    cut_start = max(gap_start, float(span["start"])) + keep / 2
                    cut_end = min(gap_end, float(span["end"])) - keep / 2
                    if cut_end - cut_start > 0.08:
                        cuts.append((cut_start, cut_end))
        cursor = start
        for cut_start, cut_end in sorted(cuts):
            cut_start, cut_end = max(start, cut_start), min(end, cut_end)
            if cut_end <= cursor:
                continue
            if cut_start > cursor + 1e-6:
                intervals.append({"start": cursor, "end": cut_start})
            cursor = max(cursor, cut_end)
        if end > cursor + 1e-6:
            intervals.append({"start": cursor, "end": end})
    merged = []
    for span in intervals:
        if merged and span["start"] <= merged[-1]["end"] + 1e-6:
            merged[-1]["end"] = max(merged[-1]["end"], span["end"])
        else:
            merged.append(dict(span))
    output_time = 0.0
    for span in merged:
        span["output_start"] = round(output_time, 6)
        output_time += span["end"] - span["start"]
        span["start"], span["end"] = round(span["start"], 6), round(span["end"], 6)
    if output_time <= 0 or output_time > MAX_EDIT_SECONDS:
        raise MediaError("A clip must be between a fraction of a second and ten minutes long.")
    mapped = []
    for i in indices:
        original = words[i]
        source_start, source_end = float(original["start"]), float(original["end"])
        span = next((s for s in merged if s["start"] - 1e-5 <= source_start and s["end"] + 1e-5 >= source_end), None)
        if span is None:
            raise MediaError("An edit would split a spoken word. Adjust the boundaries or disable silence trimming.")
        word = dict(original)
        word.update({"source_start": source_start, "source_end": source_end, "start": round(span["output_start"] + source_start - span["start"], 6), "end": round(span["output_start"] + source_end - span["start"], 6)})
        mapped.append(word)
    warnings = []
    if settings.get("remove_silence", True) and silences is None:
        warnings.append("Pause cuts use transcript gaps; independent audio silence analysis was unavailable.")
    return {"version": 1, "intervals": merged, "words": mapped, "duration": round(output_time, 6), "source_start": merged[0]["start"], "source_end": merged[-1]["end"], "removed_seconds": round(merged[-1]["end"] - merged[0]["start"] - output_time, 6), "retained_word_ids": [w["id"] for w in mapped], "excluded_word_ids": sorted(excluded), "warnings": warnings}


def _ass_text(value) -> str:
    # ASS treats braces and backslashes as executable subtitle markup. Replace
    # them with visible full-width equivalents rather than trusting backslash escapes.
    value = re.sub(r"[\x00-\x1f\x7f]", " ", str(value))
    return value.replace("\\", "＼").replace("{", "｛").replace("}", "｝").strip()


def _ass_time(seconds):
    centis = max(0, round(float(seconds) * 100))
    hours, rest = divmod(centis, 360000)
    minutes, rest = divmod(rest, 6000)
    sec, cs = divmod(rest, 100)
    return f"{hours}:{minutes:02d}:{sec:02d}.{cs:02d}"


def _srt_time(seconds):
    millis = max(0, round(float(seconds) * 1000))
    hours, rest = divmod(millis, 3600000)
    minutes, rest = divmod(rest, 60000)
    sec, ms = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{sec:02d},{ms:03d}"


def _caption_groups(words, max_chars=30, max_words=5):
    groups, current, chars = [], [], 0
    for word in words:
        text = str(word.get("display_text") if word.get("display_text") is not None else word.get("text", "")).strip()
        if not text:
            continue
        if current and (len(current) >= max_words or chars + len(text) + 1 > max_chars or float(word["start"]) - float(current[-1]["end"]) > 0.7):
            groups.append(current)
            current, chars = [], 0
        current.append({**word, "caption_text": text})
        chars += len(text) + 1
        if text.endswith((".", "?", "!")):
            groups.append(current)
            current, chars = [], 0
    if current:
        groups.append(current)
    return groups


def _subtitle_files(plan, settings, metadata, directory: Path):
    duration = float(plan["duration"])
    accent = str(settings.get("accent_color", "#D8F36A"))
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
        raise MediaError("Caption highlight must be a six-digit hex color.")
    accent_ass = "&H00" + accent[5:7] + accent[3:5] + accent[1:3] + "&"
    preset = settings.get("caption_preset", "impact")
    if preset not in {"impact", "minimal", "editorial"}:
        raise MediaError("Choose a supported caption style.")
    size = max(32, min(110, int(settings.get("font_size", 64))))
    bottom = max(100, min(600, int(settings.get("safe_bottom", 260))))
    play_width, play_height = (1920, 1080) if settings.get("output_aspect") == "landscape" else (1080, 1920)
    hook_size, hook_margin = 74, 245
    if play_width > play_height:
        size, bottom = round(size * .76), round(bottom * .56)
        hook_size, hook_margin = 56, 138
    font = "Georgia" if preset == "editorial" else "Arial"
    bold = 0 if preset == "editorial" else -1
    border = 3 if preset == "impact" else 2
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_width}
PlayResY: {play_height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00101414,&H70000000,{bold},0,0,0,100,100,0,0,1,{border},2,2,90,90,{bottom},1
Style: Hook,Arial,{hook_size},&H00FFFFFF,&H00FFFFFF,&H00101414,&H70000000,-1,0,0,0,100,100,0,0,1,3,2,8,100,100,{hook_margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines, srt = [], []
    groups = _caption_groups(plan["words"], max_chars=28 if preset == "impact" else 34, max_words=5)
    for group_index, group in enumerate(groups):
        start = max(0, float(group[0]["start"]))
        following = float(groups[group_index + 1][0]["start"]) if group_index + 1 < len(groups) else duration
        end = min(duration, following, float(group[-1]["end"]) + 0.07)
        if end <= start:
            raise MediaError("Caption timing is invalid after editing.")
        srt.append(f"{len(srt)+1}\n{_srt_time(start)} --> {_srt_time(end)}\n{' '.join(w['caption_text'] for w in group)}\n")
        if not settings.get("captions", True):
            continue
        for word_index, word in enumerate(group):
            begin = max(start, float(word["start"]))
            finish = min(end, float(group[word_index + 1]["start"]) if word_index + 1 < len(group) else end)
            if finish <= begin + 0.005:
                continue
            pieces = []
            for i, item in enumerate(group):
                text = _ass_text(item["caption_text"])
                if preset == "impact":
                    text = text.upper()
                if i == word_index:
                    text = "{\\c" + accent_ass + "}" + text + "{\\c&HFFFFFF&}"
                pieces.append(text)
            lines.append(f"Dialogue: 0,{_ass_time(begin)},{_ass_time(finish)},Caption,,0,0,0,,{' '.join(pieces)}")
    hook = _ass_text(str(metadata.get("hook", ""))[:250])
    if settings.get("hook_overlay", True) and hook:
        hook_words = hook.split()
        midpoint = len(hook_words) // 2
        if len(hook) > 28 and midpoint:
            hook = " ".join(hook_words[:midpoint]) + "\\N" + " ".join(hook_words[midpoint:])
        lines.append(f"Dialogue: 1,0:00:00.00,{_ass_time(min(3.2, duration))},Hook,,0,0,0,,{{\\fad(120,220)}}{hook}")
    ass_path, srt_path = directory / "captions.ass", directory / "captions.srt"
    ass_path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    srt_path.write_text("\n".join(srt), encoding="utf-8")
    return ass_path, srt_path, bool(lines)


def _render_command(args, cwd, expected_duration, progress=None):
    """Read real FFmpeg progress without allowing a blocked pipe to hang forever."""
    timeout = max(180, min(7200, expected_duration * 90))
    with tempfile.TemporaryFile(mode="w+b") as errors:
        process = subprocess.Popen([str(x) for x in args], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors, text=True, encoding="utf-8", errors="replace", bufsize=1, creationflags=no_window_flags())
        messages = queue.Queue()

        def read_output():
            try:
                for line in process.stdout:
                    messages.put(line.strip())
            finally:
                messages.put(None)

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()
        started = time.monotonic()
        try:
            while True:
                if time.monotonic() - started > timeout:
                    raise MediaError("Rendering timed out. Use a shorter clip or disable zoom and retry.")
                try:
                    line = messages.get(timeout=0.25)
                except queue.Empty:
                    if process.poll() is not None:
                        break
                    continue
                if line is None:
                    break
                if line.startswith("out_time_us="):
                    try:
                        rendered = float(line.split("=", 1)[1]) / 1_000_000
                        _notify(progress, min(0.92, 0.92 * rendered / expected_duration), f"Rendering {min(rendered, expected_duration):.1f} of {expected_duration:.1f} seconds")
                    except ValueError:
                        pass
            process.wait(timeout=10)
            if process.returncode:
                errors.seek(0, os.SEEK_END)
                length = errors.tell()
                errors.seek(max(0, length - 4000))
                detail = errors.read().decode("utf-8", "replace").strip()
                raise MediaError("Rendering failed: " + " ".join(detail.splitlines()[-5:])[:1200])
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
            if process.stdout:
                process.stdout.close()


def speaker_crop(source: Path, start: float, duration: float) -> float | None:
    """Estimate a fixed crop from visible lower-face motion with optional OpenCV."""
    try:
        import cv2
    except ImportError:
        return None
    capture = cv2.VideoCapture(str(source))
    try:
        if not capture.isOpened():
            return None
        detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        tracks = []
        votes = []
        for index in range(12):
            capture.set(cv2.CAP_PROP_POS_MSEC, (start + index * duration / 12) * 1000)
            ok, frame = capture.read()
            if not ok:
                tracks = []
                continue
            height, width = frame.shape[:2]
            gray = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (320, max(1, round(320 * height / width))))
            faces = detector.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(24, 24))
            current = []
            for x, y, w, h in faces:
                center = (x + w / 2) / 320
                mouth = cv2.resize(gray[y + h * 3 // 5:y + h * 9 // 10, x + w // 4:x + w * 3 // 4], (32, 16))
                previous = min(tracks, key=lambda item: abs(item[0] - center), default=None)
                movement = (float(cv2.absdiff(previous[1], mouth).mean())
                            if previous and abs(previous[0] - center) < .09 else 0.)
                current.append((center, mouth, movement, w * h))
            if current:
                center, _, movement, area = max(current, key=lambda item: (item[2], item[3]))
                votes.append((center, max(1., movement) * area))
            tracks = current
        if not votes:
            return None
        center = sum(position * weight for position, weight in votes) / sum(weight for _, weight in votes)
        window = (9 / 16) * height / width
        return max(0., min(1., (center - window / 2) / max(.01, 1 - window)))
    except (cv2.error, OSError):
        return None
    finally:
        capture.release()


def split_frame_filters(settings, width, height):
    from schemas import CropRegion, Settings

    portrait = height > width
    share = float(settings.get("camera_share", .36))
    if not .2 <= share <= .55:
        raise MediaError("Camera size must be between 20% and 55% of the output.")
    axis = height if portrait else width
    camera_size = 2 * round(axis * share / 2)
    default_crops = Settings()
    filters = ["[vcat]split=2[vcamera][vgameplay]"]
    for name, size in (("camera", camera_size), ("gameplay", axis - camera_size)):
        region = CropRegion.model_validate(settings.get(f"{name}_crop", getattr(default_crops, f"{name}_crop")))
        w, h = (width, size) if portrait else (size, height)
        filters.append(
            f"[v{name}]crop=w='max(2,trunc(iw*{region.width:.6f}/2)*2)'"
            f":h='max(2,trunc(ih*{region.height:.6f}/2)*2)'"
            f":x='min(iw-ow,trunc(iw*{region.x:.6f}/2)*2)'"
            f":y='min(ih-oh,trunc(ih*{region.y:.6f}/2)*2)',setsar=1,"
            f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"crop={w}:{h},setsar=1[{name}]"
        )
    transition = "vstack" if portrait else "hstack"
    filters.append(f"[camera][gameplay]{transition}=inputs=2[vframe]")
    return filters


def render_clip(source, plan, output_path, settings, metadata, preview=False, progress=None) -> dict:
    """Render a validated plan to an atomic H.264/AAC MP4 export."""
    source = _local_file(source)
    info = probe_media(source)
    if not info["has_audio"]:
        raise MediaError("The source has no audio track to render.")
    intervals = plan.get("intervals", [])
    duration = float(plan.get("duration", 0))
    if not intervals or len(intervals) > 1000 or not math.isfinite(duration) or not 0 < duration <= MAX_EDIT_SECONDS:
        raise MediaError("The edit plan has invalid duration or too many cuts.")
    actual_duration = 0.0
    prior_end = -1.0
    for span in intervals:
        start, end = float(span["start"]), float(span["end"])
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start or end > info["duration"] + 0.03 or start < prior_end - 1e-5:
            raise MediaError("The edit plan contains invalid or reordered source intervals.")
        if abs(float(span.get("output_start", actual_duration)) - actual_duration) > 0.002:
            raise MediaError("The edit plan's output timeline is inconsistent.")
        actual_duration += end - start
        prior_end = end
    if abs(actual_duration - duration) > 0.002:
        raise MediaError("The edit plan duration does not match its intervals.")
    for word in plan.get("words", []):
        if not 0 <= float(word["start"]) < float(word["end"]) <= duration + 0.002:
            raise MediaError("A caption falls outside the edited clip.")
    width, height = (360, 640) if preview else (1080, 1920)
    if settings.get("output_aspect") == "landscape":
        width, height = height, width
    output = Path(output_path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    crop_x = max(0, min(1, float(settings.get("crop_x", 0.5))))
    crop_y = max(0, min(1, float(settings.get("crop_y", 0.5))))
    framing = settings.get("framing", "blur")
    framing_warning = None
    if framing == "speaker":
        _notify(progress, 0, "Checking visible faces for vertical framing")
        chosen = speaker_crop(source, intervals[0]["start"], intervals[-1]["end"] - intervals[0]["start"])
        if chosen is None:
            framing_warning = "Speaker-aware framing was unavailable; used the fixed crop position."
        else:
            crop_x = chosen
        framing = "crop"
    if framing not in {"blur", "crop", "fit", "split"}:
        raise MediaError("Choose a supported framing layout.")
    with tempfile.TemporaryDirectory(prefix=".mindcut-render-", dir=output.parent) as temporary:
        temp = Path(temporary)
        ass, srt, has_subtitles = _subtitle_files(plan, settings, metadata, temp)
        first_start = float(intervals[0]["start"])
        source_span = float(intervals[-1]["end"]) - first_start
        filters, concat_inputs = [], []
        for index, span in enumerate(intervals):
            a, b = float(span["start"]) - first_start, float(span["end"]) - first_start
            filters.append(f"[0:v:0]trim=start={a:.6f}:end={b:.6f},setpts=PTS-STARTPTS[v{index}]")
            filters.append(f"[0:a:0]atrim=start={a:.6f}:end={b:.6f},asetpts=PTS-STARTPTS[a{index}]")
            concat_inputs.append(f"[v{index}][a{index}]")
        filters.append("".join(concat_inputs) + f"concat=n={len(intervals)}:v=1:a=1[vcat][acat]")
        if framing == "blur":
            filters += [
                "[vcat]split=2[vbg][vfg]",
                f"[vbg]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1,gblur=sigma=22[bg]",
                f"[vfg]scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[fg]",
                "[bg][fg]overlay=(W-w)/2:(H-h)/2:shortest=1[vframe]",
            ]
        elif framing == "fit":
            filters.append(f"[vcat]scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1[vframe]")
        elif framing == "split":
            filters.extend(split_frame_filters(settings, width, height))
        else:
            filters.append(f"[vcat]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}:x=(in_w-out_w)*{crop_x:.6f}:y=(in_h-out_h)*{crop_y:.6f},setsar=1[vframe]")
        if settings.get("zoom", False):
            filters.append(f"[vframe]fps=30,zoompan=z='1+0.035*(1-cos(2*PI*on/150))/2':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s={width}x{height}:fps=30[vzoom]")
        else:
            filters.append("[vframe]fps=30[vzoom]")
        subtitle_filter = "ass=filename=captions.ass," if has_subtitles else ""
        filters.append(f"[vzoom]{subtitle_filter}format=yuv420p[vout]")
        audio_filter = "loudnorm=I=-16:TP=-1.5:LRA=11," if settings.get("normalize_audio", True) else ""
        filters.append(f"[acat]{audio_filter}aresample=48000,apad,atrim=duration={duration:.6f}[aout]")
        (temp / "filters.txt").write_text(";\n".join(filters), encoding="utf-8")
        staged = temp / "render.mp4"
        args = [
            _binary("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-loglevel", "warning",
            "-filter_complex_threads", str(THREADS), "-protocol_whitelist", "file,pipe",
            "-ss", f"{first_start:.6f}", "-t", f"{source_span + 0.1:.6f}", "-i", str(source),
            *_render_graph_args(filters, windows=os.name == "nt"), "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast" if preview else "medium", "-crf", "25" if preview else "19",
            "-threads", str(THREADS), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
            "-movflags", "+faststart", "-map_metadata", "-1", "-t", f"{duration:.6f}",
            "-progress", "pipe:1", "-nostats", str(staged),
        ]
        _notify(progress, 0, "Rendering the edited timeline")
        _render_command(args, temp, duration, progress)
        _notify(progress, 0.94, "Decoding the export to verify picture, sound, and timing")
        qa = verify_media(staged, duration, width, height)
        qa["checks"]["subtitle_timing"] = True
        qa["warnings"] = list(plan.get("warnings", [])) + qa.get("warnings", [])
        if framing_warning:
            qa["warnings"].append(framing_warning)
        if not qa["passed"]:
            raise MediaError("The export did not pass media verification: " + "; ".join(qa.get("warnings", [])))
        thumb = temp / "thumbnail.jpg"
        thumbnail_size = "270:480" if width < height else "480:270"
        _run([_binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{min(1.0, duration / 3):.3f}", "-i", str(staged), "-frames:v", "1", "-vf", f"scale={thumbnail_size}", "-q:v", "3", str(thumb)], timeout=60)
        final_ass, final_srt, final_thumb = output.with_suffix(".ass"), output.with_suffix(".srt"), output.with_suffix(".jpg")
        os.replace(staged, output)
        os.replace(ass, final_ass)
        os.replace(srt, final_srt)
        os.replace(thumb, final_thumb)
    _notify(progress, 1, "Verified preview ready" if preview else "Verified clean MP4 ready")
    return {"path": str(output), "qa": qa, "subtitle_path": str(final_ass), "srt_path": str(final_srt), "thumbnail_path": str(final_thumb)}


def verify_media(path, expected_duration, width, height) -> dict:
    checks, warnings = {}, []
    try:
        info = probe_media(path)
        checks["video"] = info["width"] == int(width) and info["height"] == int(height)
        checks["audio"] = bool(info["has_audio"])
        checks["duration"] = abs(info["duration"] - float(expected_duration)) <= max(0.15, 2 / max(info["fps"], 1))
        checks["codecs"] = info["video_codec"] == "h264" and info["audio_codec"] == "aac"
        _run([
            _binary("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-xerror", "-err_detect", "explode",
            "-protocol_whitelist", "file,pipe", "-i", str(Path(path).resolve()),
            "-map", "0:v:0", "-map", "0:a:0", "-threads", str(THREADS), "-f", "null", "-",
        ], timeout=max(120, min(1800, float(expected_duration) * 8)))
        checks["full_decode"] = True
        for name, passed in checks.items():
            if not passed:
                warnings.append(f"Verification failed: {name}.")
    except MediaError as exc:
        checks["full_decode"] = False
        warnings.append(str(exc))
        info = {}
    return {"passed": bool(checks) and all(checks.values()), "checks": checks, "warnings": warnings, "media": info}


def extract_waveform(path, bins=160) -> list[float]:
    """Extract a compact real RMS envelope; stream audio to bound memory usage."""
    source = _local_file(path)
    info = probe_media(source)
    if not info["has_audio"]:
        return []
    bins = max(20, min(2000, int(bins)))
    sample_rate = 1000
    samples_per_bin = max(1, math.ceil(info["duration"] * sample_rate / bins))
    values = []
    args = [_binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-protocol_whitelist", "file,pipe", "-i", str(source), "-vn", "-ac", "1", "-ar", str(sample_rate), "-f", "s16le", "pipe:1"]
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors, creationflags=no_window_flags())
        try:
            while True:
                raw = process.stdout.read(samples_per_bin * 2)
                if not raw:
                    break
                samples = array.array("h")
                samples.frombytes(raw[:len(raw) - len(raw) % 2])
                if os.sys.byteorder != "little":
                    samples.byteswap()
                rms = math.sqrt(sum(float(x) ** 2 for x in samples) / max(len(samples), 1)) / 32768
                values.append(rms)
            process.wait(timeout=15)
            if process.returncode:
                raise MediaError("The waveform could not be extracted from this audio.")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
            process.stdout.close()
    values = values[:bins]
    peak = max(values, default=0)
    return [round(min(1, value / peak), 4) if peak else 0 for value in values]
