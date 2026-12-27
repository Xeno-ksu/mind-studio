"""Build a native Windows installer from verified dependency archives.

prepare: verify/download locked inputs, vendor the private runtime and wheels.
assemble: refresh application sources after tests; compile the launcher/installer.
verify: inspect PE headers and the exact installed payload without executing it.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import email
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent
sys.path.insert(0, str(PROJECT))
from version import VERSION
PYTHON = "3.14.10"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified(path: Path, checksum: str, size: int | None) -> bool:
    return path.is_file() and (size is None or path.stat().st_size == size) and sha256(path) == checksum


def build_proxy_tools_wheel(source: Path, destination: Path) -> None:
    """Recreate a minimal pure-Python wheel from the verified upstream archive."""
    distribution = "proxy_tools-0.1.0.dist-info"
    with tarfile.open(source, "r:gz") as archive:
        members = archive.getmembers()
        payload = {}
        for suffix, target in (
            ("/proxy_tools/__init__.py", "proxy_tools/__init__.py"),
            ("proxy_tools-0.1.0/PKG-INFO", f"{distribution}/METADATA"),
        ):
            matches = [member for member in members if member.isfile() and member.name.endswith(suffix)]
            if len(matches) != 1:
                raise RuntimeError(f"The verified proxy_tools source is missing {suffix}.")
            with archive.extractfile(matches[0]) as stream:
                payload[target] = stream.read()
    payload[f"{distribution}/WHEEL"] = b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    rows = []
    for name, content in payload.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode()
        rows.append(f"{name},sha256={digest},{len(content)}")
    record = f"{distribution}/RECORD"
    payload[record] = ("\n".join(rows + [f"{record},,"]) + "\n").encode()
    with zipfile.ZipFile(destination, "w") as wheel:
        for name, content in payload.items():
            wheel.writestr(zipfile.ZipInfo(name), content)


def fetch(urls: tuple[str, ...], destination: Path, expected: str, size: int, *,
          offline: bool, timeout: float, attempts: int = 3) -> None:
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or size <= 0:
        raise ValueError(f"{destination.name}: expected a pinned SHA-256 and positive byte count.")
    if verified(destination, expected, size):
        return
    temporary = destination.with_suffix(destination.suffix + ".part")
    if verified(temporary, expected, size):
        temporary.replace(destination)
        return
    details = f"{destination.name} ({size:,} bytes, SHA-256 {expected})"
    if offline:
        raise RuntimeError(f"Missing or invalid offline input: {details}; sources: {', '.join(urls)}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    failures = []
    for url in urls:
        for attempt in range(attempts):
            position = temporary.stat().st_size if temporary.is_file() else 0
            if position >= size:
                temporary.unlink()
                position = 0
            headers = {"Accept-Encoding": "identity"}
            if position:
                headers["Range"] = f"bytes={position}-"
            print(f"Downloading {details} from {url} (attempt {attempt + 1}, offset {position:,})", flush=True)
            try:
                request = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    if response.status == 206:
                        content_range = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
                        if not content_range or int(content_range[1]) != position or int(content_range[3]) != size:
                            temporary.unlink(missing_ok=True)
                            raise ValueError("Server returned an unexpected Content-Range")
                    elif response.status == 200:
                        position = 0
                        length = response.headers.get("Content-Length")
                        if length and int(length) != size:
                            raise ValueError(f"Server advertises {length} bytes")
                    else:
                        raise ValueError(f"Unexpected HTTP status {response.status}")
                    last_report = time.monotonic()
                    with temporary.open("ab" if position else "wb") as stream:
                        while block := response.read(1024 * 1024):
                            position += len(block)
                            if position > size:
                                raise ValueError("Response exceeds the locked byte count")
                            stream.write(block)
                            if time.monotonic() - last_report >= 2:
                                print(f"  {destination.name}: {position:,}/{size:,} bytes ({position / size:.0%})", flush=True)
                                last_report = time.monotonic()
                if position != size:
                    raise OSError(f"Incomplete response: {position:,}/{size:,} bytes")
                if not verified(temporary, expected, size):
                    temporary.unlink()
                    raise ValueError("SHA-256 mismatch")
                temporary.replace(destination)
                print(f"Verified {destination.name} ({size:,} bytes)", flush=True)
                return
            except urllib.error.HTTPError as exc:
                failures.append(f"{url}: HTTP {exc.code}")
                if exc.code == 416:
                    temporary.unlink(missing_ok=True)
                elif exc.code not in {408, 425, 429, 500, 502, 503, 504}:
                    break
            except (OSError, ValueError, HTTPException) as exc:
                failures.append(f"{url}: {exc}")
            if attempt + 1 < attempts:
                time.sleep(min(8, 2 ** attempt))
    raise RuntimeError(f"Could not retrieve {details}: {'; '.join(failures)}")


def safe_member(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or any(":" in part or "\\" in part for part in path.parts):
        raise RuntimeError(f"Unsafe archive member: {name!r}")
    return path


def unpack_zip(path: Path, destination: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            member = safe_member(info.filename)
            if info.is_dir():
                continue
            target = destination.joinpath(*member.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("wb") as stream:
                shutil.copyfileobj(source, stream)


def wheel_metadata(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as archive:
        entry = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
        metadata = email.message_from_bytes(archive.read(entry))
    return str(metadata["Name"]), str(metadata["Version"])


def create_download_lock(build: Path) -> dict:
    """Capture exact versions/hashes after the initial pip resolution."""
    sources = json.loads((build / "downloads/primary-manifest.json").read_text())
    for name in ("ffmpeg-manifest.json", "webview2-manifest.json"):
        sources.append(json.loads((build / "downloads" / name).read_text()))

    def inspect(path: Path) -> dict:
        name, version = wheel_metadata(path)
        url = f"https://pypi.org/pypi/{name}/{version}/json"
        with urllib.request.urlopen(url, timeout=45) as response:
            metadata = json.load(response)
        digest = sha256(path)
        remote = next((f for f in metadata["urls"] if f["filename"] == path.name), None)
        result = {"name": name, "version": version, "filename": path.name, "sha256": digest, "bytes": path.stat().st_size, "metadata_url": url}
        if remote:
            if remote["digests"]["sha256"] != digest:
                raise RuntimeError(f"PyPI hash mismatch: {path.name}")
            result["url"] = remote["url"]
        elif name.lower().replace("-", "_") == "proxy_tools":
            source = next(f for f in metadata["urls"] if f["packagetype"] == "sdist")
            result["built_from"] = {"url": source["url"], "sha256": source["digests"]["sha256"], "filename": source["filename"]}
            result["build_note"] = "Pure Python wheel built from this PyPI source with pip wheel --no-deps."
        else:
            raise RuntimeError(f"Wheel origin not found: {path.name}")
        return result

    with ThreadPoolExecutor(max_workers=10) as pool:
        wheels = list(pool.map(inspect, sorted((build / "wheels").glob("*.whl"))))
    result = {"app_version": VERSION, "python": PYTHON, "platform": "win_amd64", "sources": sources, "wheels": wheels}
    (HERE / "downloads.lock.json").write_text(json.dumps(result, indent=2) + "\n")
    (HERE / "windows-dependencies.lock").write_text("# Resolved Windows package versions; archives are SHA-256 pinned in downloads.lock.json.\n" + "\n".join(sorted(f"{w['name']}=={w['version']}" for w in wheels)) + "\n")
    return result


def load_inputs(build: Path, *, offline: bool = False, timeout: float = 60, attempts: int = 3) -> dict:
    lock = json.loads((HERE / "downloads.lock.json").read_text(encoding="utf-8"))
    if lock["app_version"] != VERSION or lock["python"] != PYTHON or lock["platform"] != "win_amd64":
        raise RuntimeError("The dependency lock does not match this Windows release.")
    errors = []
    for folder, entries in (("downloads", lock["sources"]), ("wheels", lock["wheels"])):
        for entry in entries:
            filename = entry["filename"]
            destination = build / folder / filename
            if filename.endswith(".deb"):
                continue  # The Windows build uses the installed native NSIS compiler.
            try:
                if "url" not in entry:
                    if verified(destination, entry["sha256"], entry["bytes"]):
                        continue
                    recipe = entry["built_from"]
                    rebuilt = entry["verified_rebuild"]
                    if not verified(destination, rebuilt["sha256"], rebuilt["bytes"]):
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        archive = build / "downloads" / recipe["filename"]
                        fetch((recipe["url"],), archive, recipe["sha256"], recipe["bytes"],
                              offline=offline, timeout=timeout, attempts=attempts)
                        temporary = destination.with_suffix(".whl.rebuild")
                        try:
                            build_proxy_tools_wheel(archive, temporary)
                            if not verified(temporary, rebuilt["sha256"], rebuilt["bytes"]):
                                raise RuntimeError("Deterministically rebuilt proxy_tools wheel does not match its lock.")
                            temporary.replace(destination)
                        finally:
                            temporary.unlink(missing_ok=True)
                    entry.update(rebuilt)
                    continue
                urls = tuple(dict.fromkeys(filter(None, (entry.get("resolved_url"), entry["url"], *entry.get("fallback_urls", [])))))
                fetch(urls, destination, entry["sha256"], entry["bytes"], offline=offline, timeout=timeout, attempts=attempts)
            except RuntimeError as exc:
                errors.append(str(exc))
    if errors:
        raise RuntimeError("Windows dependency preparation failed:\n" + "\n".join(errors))
    return lock


def prepare(build: Path, *, offline: bool = False, timeout: float = 60, attempts: int = 3) -> None:
    lock = load_inputs(build, offline=offline, timeout=timeout, attempts=attempts)
    stage = build / "stage"
    runtime = stage / "runtime"
    if runtime.exists():
        shutil.rmtree(runtime)
    runtime.mkdir(parents=True)
    unpack_zip(build / "downloads" / f"python-{PYTHON}-embed-amd64.zip", runtime)
    packages = runtime / "Lib/site-packages"
    packages.mkdir(parents=True)
    binary_dir = runtime / "bin"
    binary_dir.mkdir()
    for wheel in lock["wheels"]:
        with zipfile.ZipFile(build / "wheels" / wheel["filename"]) as archive:
            for info in archive.infolist():
                member = safe_member(info.filename)
                if info.is_dir():
                    continue
                parts = member.parts
                if len(parts) >= 3 and parts[0].endswith(".data"):
                    if parts[1] in ("purelib", "platlib"):
                        target = packages.joinpath(*parts[2:])
                    elif parts[1] == "scripts":
                        target = binary_dir.joinpath(*parts[2:])
                    elif parts[1] == "data":
                        target = runtime.joinpath(*parts[2:])
                    else:
                        continue
                else:
                    target = packages.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, target.open("wb") as stream:
                    shutil.copyfileobj(source, stream)
    (runtime / "python314._pth").write_text("python314.zip\n.\nLib/site-packages\n../app\nimport site\n", encoding="utf-8")
    shutil.copy2(HERE / "validate_install.py", runtime / "validate_install.py")
    licenses = stage / "licenses"
    licenses.mkdir(exist_ok=True)
    shutil.copy2(runtime / "LICENSE.txt", licenses / "Python-LICENSE.txt")
    with zipfile.ZipFile(build / "downloads/ffmpeg-release-essentials.zip") as archive:
        for info in archive.infolist():
            member = safe_member(info.filename)
            if info.is_dir():
                continue
            if member.name in ("ffmpeg.exe", "ffprobe.exe"):
                target = binary_dir / member.name
            elif member.name.lower().startswith(("license", "readme")):
                target = licenses / ("FFmpeg-" + member.name)
            else:
                continue
            with archive.open(info) as source, target.open("wb") as stream:
                shutil.copyfileobj(source, stream)
    (licenses / "FFmpeg-SOURCES.txt").write_text(
        "FFmpeg and ffprobe are unmodified Gyan Doshi Windows essentials binaries, version 9.1.\n"
        "License: GNU GPL version 3. The included FFmpeg license applies to these separate executables.\n"
        "Binary origin and dependency/build information: https://www.gyan.dev/ffmpeg/builds/\n"
        "Binary archive: https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip\n"
        "Upstream source revision: https://github.com/FFmpeg/FFmpeg/commit/74e4393595\n"
        "Build project and support: https://github.com/GyanD/codexffmpeg\n"
        "Libraries include libass, libfreetype, libx264 and other components listed on the build page.\n"
        "MindCut invokes these tools as separate processes. Consult the upstream source/build and license information before further redistribution.\n"
    )
    nsis_copyright = Path(r"C:\Program Files (x86)\NSIS\COPYING")
    if nsis_copyright.is_file():
        shutil.copy2(nsis_copyright, licenses / "NSIS-COPYRIGHT.txt")
    write_release_metadata(stage, lock)
    print(f"Prepared private Windows runtime: {len(lock['wheels'])} wheels", flush=True)


def write_release_metadata(stage: Path, lock: dict | None = None) -> None:
    """Refresh versioned notices even when reusing a prepared Windows runtime."""
    if lock is None:
        lock = json.loads((stage / "dependency-origins.json").read_text())
    lock = dict(lock, app_version=VERSION)
    (stage / "THIRD_PARTY_NOTICES.txt").write_text(
        f"MindCut Studio {VERSION} bundles Python, Windows Python packages, FFmpeg/ffprobe and Deno.\n"
        "Python and FFmpeg notices are under licenses/. Python package licenses and metadata remain\n"
        "in runtime/Lib/site-packages/*dist-info/. Deno's license is retained there too.\n"
        "Exact package versions, download origins, sizes and SHA-256 hashes are in dependency-origins.json.\n"
        "The Microsoft WebView2 bootstrapper is used only after consent when the runtime is absent.\n"
        "Microsoft Visual C++ runtime files are not bundled. If required, Setup asks before downloading\n"
        "the signed Microsoft installer directly and lets you review Microsoft's license.\n"
        "Models are downloaded separately on first use, under their respective model licenses.\n"
    )
    (stage / "dependency-origins.json").write_text(json.dumps(lock, indent=2) + "\n")
    (stage / "mindcut-install.marker").write_text(f"MindCut Studio managed application files\nversion={VERSION}\n")


def nsis_escape(value: str) -> str:
    return value.replace("$", "$$").replace('"', '$\\"').replace("\r", "").replace("\n", "$\\n")


def assemble(build: Path) -> None:
    stage = build / "stage"
    previous = json.loads((stage / "dependency-origins.json").read_text(encoding="utf-8"))
    current = load_inputs(build, offline=True)
    for key in ("sources", "wheels"):
        if ({item["filename"]: item["sha256"] for item in previous[key]}
                != {item["filename"]: item["sha256"] for item in current[key]}):
            raise RuntimeError("The prepared runtime uses different archived inputs. Run prepare again.")
    write_release_metadata(stage, current)
    app = stage / "app"
    if app.exists():
        shutil.rmtree(app)
    app.mkdir()
    for source in PROJECT.glob("*.py"):
        shutil.copy2(source, app / source.name)
    for name in ("static", "docs", "examples"):
        shutil.copytree(PROJECT / name, app / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("README.md", "requirements.txt", "LICENSE"):
        shutil.copy2(PROJECT / name, app / name)
    shutil.copytree(PROJECT / "windows/assets", app / "windows/assets", dirs_exist_ok=True)
    shutil.copy2(HERE / "validate_install.py", stage / "runtime/validate_install.py")
    shutil.copy2(HERE / "credential_selfcheck.py", stage / "runtime/credential_selfcheck.py")
    compiler = Path(os.environ.get("MINDCUT_MAKENSIS", r"C:\Program Files (x86)\NSIS\makensis.exe"))
    if not compiler.is_file():
        raise RuntimeError(r"NSIS not found at C:\Program Files (x86)\NSIS\makensis.exe")
    env = dict(os.environ, NSISDIR=str(compiler.resolve().parent))
    icon = PROJECT / "windows/assets/mindcut.ico"
    subprocess.run([str(compiler), "-V2", f"-DOUTPUT={stage / 'MindCut-Studio.exe'}", f"-DICON={icon}", str(HERE / "launcher.nsi")], env=env, check=True)
    payload_files = sorted(p for p in stage.rglob("*") if p.is_file() and p != stage / "installed-files.json")
    manifest = [{"path": p.relative_to(stage).as_posix(), "bytes": p.stat().st_size, "sha256": sha256(p)} for p in payload_files]
    (stage / "installed-files.json").write_text(json.dumps(manifest, indent=2) + "\n")
    payload_files.append(stage / "installed-files.json")
    directories = sorted({p.parent for p in stage.rglob("*")}, key=lambda p: len(p.parts), reverse=True)
    uninstall = build / "uninstall-files.nsh"
    lines = ['Delete "$INSTDIR\\' + nsis_escape(p.relative_to(stage).as_posix().replace("/", "\\")) + '"' for p in payload_files]
    lines.extend('RMDir "$INSTDIR\\' + nsis_escape(p.relative_to(stage).as_posix().replace("/", "\\")) + '"' for p in directories if p != stage)
    uninstall.write_text("\n".join(lines) + "\n")
    # Invoke an inline, auditable PowerShell command; do not change execution policy,
    # load a downloaded script, suppress certificate errors, or bypass signature checks.
    ps = (HERE / "install_vc_runtime.ps1").read_text()
    ps = "\n".join(line for line in ps.splitlines() if not line.lstrip().startswith("#"))
    if '"' in ps:
        raise RuntimeError("Use single-quoted PowerShell strings so inline command quoting remains unambiguous.")
    command = '"$SYSDIR\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -NonInteractive -Command "& {' + ps.strip() + '}"'
    # Standard NSIS uses a 1024-character stack string. Reserve a full 260-character
    # system-directory expansion instead of measuring only the short build token.
    maximum_expanded_length = len(command.replace("$SYSDIR", "X" * 260))
    if maximum_expanded_length >= 1024:
        raise RuntimeError(f"VC runtime command exceeds the NSIS stack limit: {maximum_expanded_length}")
    escaped = nsis_escape(command).replace("$$SYSDIR", "$SYSDIR")
    vc_command = build / "vc-runtime-command.nsh"
    vc_command.write_text('nsExec::ExecToLog "' + escaped + '"\n')
    output = build / "MindCut-Studio-Setup.exe"
    candidate = build / "MindCut-Studio-Setup.building.exe"
    subprocess.run([str(compiler), "-V2", f"-DOUTPUT={candidate}", f"-DSTAGE={stage}", f"-DICON={icon}", f"-DBOOTSTRAPPER={build / 'downloads/MicrosoftEdgeWebview2Setup.exe'}", f"-DUNINSTALL_FILES={uninstall}", f"-DVC_COMMAND={vc_command}", str(HERE / "installer.nsi")], env=env, check=True)
    nsis_crc(candidate)
    candidate.replace(output)
    verify(build)


def pe_info(path: Path) -> dict:
    with path.open("rb") as stream:
        if stream.read(2) != b"MZ":
            raise RuntimeError(f"Not a PE executable: {path}")
        stream.seek(0x3C)
        offset = struct.unpack("<I", stream.read(4))[0]
        stream.seek(offset)
        if stream.read(4) != b"PE\0\0":
            raise RuntimeError(f"Invalid PE signature: {path}")
        machine = struct.unpack("<H", stream.read(2))[0]
    return {"filename": path.name, "bytes": path.stat().st_size, "sha256": sha256(path), "pe_machine": hex(machine)}


def nsis_crc(path: Path) -> str:
    """Unsigned NSIS output carries CRC32 from byte 512 through its final dword."""
    size = path.stat().st_size
    crc = 0
    with path.open("rb") as stream:
        stream.seek(512)
        remaining = size - 512 - 4
        while remaining:
            block = stream.read(min(1024 * 1024, remaining))
            if not block:
                raise RuntimeError(f"Truncated installer: {path.name}")
            crc = zlib.crc32(block, crc)
            remaining -= len(block)
        expected = struct.unpack("<I", stream.read(4))[0]
    if crc != expected:
        raise RuntimeError(f"NSIS archive CRC mismatch: {path.name}")
    return f"{crc:08x}"


def verify(build: Path) -> None:
    stage = build / "stage"
    for path in (stage / "runtime/python.exe", stage / "runtime/pythonw.exe", stage / "runtime/bin/ffmpeg.exe", stage / "runtime/bin/ffprobe.exe", stage / "runtime/bin/deno.exe"):
        if pe_info(path)["pe_machine"] != "0x8664":
            raise RuntimeError(f"Expected Windows AMD64 binary: {path.name}")
    sources = [*PROJECT.glob("*.py"), PROJECT / "README.md", PROJECT / "requirements.txt", PROJECT / "LICENSE"]
    for directory in ("static", "docs", "examples", "windows/assets"):
        sources.extend(path for path in (PROJECT / directory).rglob("*")
                       if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc")
    for source in sources:
        relative = source.relative_to(PROJECT)
        if sha256(stage / "app" / relative) != sha256(source):
            raise RuntimeError(f"Staged application is stale: {relative}")
    for file in ("validate_install.py", "credential_selfcheck.py"):
        if sha256(stage / "runtime" / file) != sha256(HERE / file):
            raise RuntimeError(f"Staged installer check is stale: {file}")
    manifest = json.loads((stage / "installed-files.json").read_text())
    for item in manifest:
        if sha256(stage / item["path"]) != item["sha256"]:
            raise RuntimeError(f"Payload hash changed: {item['path']}")
    receipt = {
        "version": VERSION, "python": PYTHON, "windows_executed": False,
        "checks": ["Windows PE signatures and AMD64 runtime/tool architecture", "NSIS archive CRC32 checks for installer and launcher", "SHA-256 verification of the staged payload", "current application source matches the staged files", "NSIS installer and named launcher compiled successfully"],
        "installer": pe_info(build / "MindCut-Studio-Setup.exe"),
        "launcher": pe_info(stage / "MindCut-Studio.exe"),
        "installer_crc32": nsis_crc(build / "MindCut-Studio-Setup.exe"),
        "launcher_crc32": nsis_crc(stage / "MindCut-Studio.exe"),
        "payload_files": len(manifest),
        "payload_bytes": sum(x["bytes"] for x in manifest),
        "limitations": "This receipt covers build-time integrity; consult TEST_REPORT.md for runtime verification. Setup performs actual dependency/tool, icon, isolated credential persistence, bundled timezone and shortcut identity checks on Windows before its completion screen."
    }
    (build / "build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "assemble", "verify"))
    parser.add_argument("--build-dir", type=Path, default=PROJECT / "..desktop-build")
    parser.add_argument("--offline", action="store_true", help="Use only verified cached dependency archives")
    parser.add_argument("--download-timeout", type=float, default=60, help="Connection and read timeout in seconds")
    parser.add_argument("--download-attempts", type=int, default=3, choices=range(1, 7))
    args = parser.parse_args()
    args.build_dir.mkdir(parents=True, exist_ok=True)
    build = args.build_dir.resolve()
    if args.action == "prepare":
        if not 1 <= args.download_timeout <= 600:
            parser.error("--download-timeout must be between 1 and 600 seconds")
        prepare(build, offline=args.offline, timeout=args.download_timeout, attempts=args.download_attempts)
    elif args.action == "assemble":
        assemble(build)
    else:
        verify(build)


if __name__ == "__main__":
    main()
