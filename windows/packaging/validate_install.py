"""Run by the installer with its bundled Windows interpreter; no network requests."""
from __future__ import annotations

import ctypes
import importlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback


def check_settings_persistence(app: Path, report=print) -> None:
    """Exercise actual writes and a fresh-process reload without opening user data."""
    script = Path(__file__).with_name("credential_selfcheck.py")
    with tempfile.TemporaryDirectory(prefix="mindcut-install-check-") as directory:
        data = Path(directory).resolve() / "data"
        data.mkdir()
        # A deterministic test configuration must not inherit credentials or an
        # unrelated user override. Native Windows and DLL environment is kept.
        environment = {key: value for key, value in os.environ.items()
                       if not key.upper().startswith(("MINDCUT_", "LLM_", "WHISPER_", "PYTHON"))}
        environment.update({
            "MINDCUT_DATA_DIR": str(data), "MINDCUT_INSTALL_SELF_CHECK": str(data),
            "MINDCUT_MAX_UPLOAD_MB": "4096", "MINDCUT_MAX_SOURCE_MINUTES": "240",
            "LLM_PROVIDER": "openai_compatible", "LLM_BASE_URL": "http://localhost:31415/v1",
            "LLM_MODEL": "auto", "LLM_API_KEY": "", "LLM_TIMEOUT": "180",
            "LLM_MAX_TOKENS": "4096", "LLM_RESPONSE_MODE": "json_object",
            "WHISPER_MODEL": "base", "WHISPER_DEVICE": "cpu", "WHISPER_COMPUTE_TYPE": "int8",
            "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONTZPATH": "",
            # Useful for the source self-check. The embedded Windows runtime
            # ignores PYTHONPATH and uses its already-configured ../app entry.
            "PYTHONPATH": str(app),
        })
        for phase in ("write", "read"):
            result = subprocess.run(
                [sys.executable, "-B", str(script), phase, str(data)],
                cwd=app, env=environment, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode:
                detail = (result.stderr or result.stdout).strip()[-1600:]
                raise RuntimeError(f"Isolated credential {phase} check failed: {detail}")
            report(result.stdout.strip())


def main() -> int:
    runtime = Path(__file__).resolve().parent
    install = runtime.parent
    logs = Path(os.environ.get("MINDCUT_INSTALL_LOG_DIR") or
                Path(os.environ.get("LOCALAPPDATA", str(install))) / "MindCut Studio" / "logs")
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / "install-check.log"
    os.environ["PATH"] = os.pathsep.join([str(runtime / "bin"), str(runtime), os.environ.get("PATH", "")])
    sys.dont_write_bytecode = True

    def report(message: str) -> None:
        print(message, flush=True)
        with log.open("a", encoding="utf-8") as stream:
            stream.write(message + "\n")

    log.write_text("MindCut Studio installation validation\n", encoding="utf-8")
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        report("This package requires 64-bit Windows and its bundled x64 Python runtime.")
        return 1
    try:
        for filename in ("pythonw.exe", "python314.dll", "bin/ffmpeg.exe", "bin/ffprobe.exe", "bin/deno.exe"):
            if not (runtime / filename).is_file():
                raise FileNotFoundError(f"Required runtime file is missing: {filename}")
        for filename in ("desktop.py", "windows_identity.py", "main.py", "static/index.html", "windows/assets/mindcut.ico"):
            if not (install / "app" / filename).is_file():
                raise FileNotFoundError(f"Required application file is missing: {filename}")
        # CPython's own redistributable DLLs are already included by Python.org.
        # This additional C++ library is required by media/ML wheels.
        try:
            ctypes.WinDLL("msvcp140.dll")
        except OSError:
            report("Microsoft Visual C++ x64 Runtime is missing or cannot be loaded.")
            return 10
        for module in ("numpy", "_cffi_backend", "pydantic_core", "av", "ctranslate2", "onnxruntime", "tokenizers", "cryptography.hazmat.bindings._rust", "fastapi", "uvicorn"):
            try:
                importlib.import_module(module)
            except (ImportError, OSError) as exc:
                report(f"Cannot load {module}: {exc}")
                report(traceback.format_exc())
                # A missing/incompatible DLL may be repaired by the official C++ runtime.
                if "DLL load failed" in str(exc) or getattr(exc, "winerror", None) in (126, 127):
                    return 10
                return 2
        report("Python and native processing dependencies loaded successfully.")
        try:
            import clr
            clr.AddReference("System.Windows.Forms")
            clr.AddReference("System.Drawing")
            from System.Drawing import Icon
            icon = Icon(str(install / "app/windows/assets/mindcut.ico"))
            try:
                if icon.Width <= 0 or icon.Height <= 0:
                    raise ValueError("MindCut's desktop icon could not be decoded.")
            finally:
                icon.Dispose()
            import webview
            lib = Path(webview.__file__).resolve().parent / "lib"
            clr.AddReference(str(lib / "Microsoft.Web.WebView2.Core.dll"))
            clr.AddReference(str(lib / "Microsoft.Web.WebView2.WinForms.dll"))
        except Exception as exc:
            report(f"The Windows desktop components could not be loaded: {exc}")
            report(traceback.format_exc())
            return 20
        report("Windows Forms, Python.NET and WebView2 assemblies loaded successfully.")
        try:
            check_settings_persistence(install / "app", report)
        except Exception:
            report("Local credential storage or bundled timezone validation failed in an isolated temporary directory.")
            report(traceback.format_exc())
            return 5
        for exe, args in (("ffmpeg.exe", ["-version"]), ("ffprobe.exe", ["-version"]), ("deno.exe", ["--version"])):
            result = subprocess.run([str(runtime / "bin" / exe), *args], capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode:
                report(f"{exe} returned {result.returncode}: {result.stderr[:1000]}")
                return 3
            report((result.stdout or result.stderr).splitlines()[0])
        report("Installation checks passed. No model or social-service requests were made.")
        return 0
    except Exception:
        report(traceback.format_exc())
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
