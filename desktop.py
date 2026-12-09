"""Native Windows entry point for MindCut Studio.

The application still serves its existing UI/API over a private loopback HTTP
socket. The launcher owns that socket and presents it in an EdgeChromium native
window; users never need a browser, a terminal, or a manually entered URL.

Run this file with the application's private Python runtime. It deliberately
does not freeze Python: media workers must retain a real Python interpreter.
No GUI, application configuration, or model service is imported at module load.
"""
from __future__ import annotations

from dataclasses import dataclass
import ctypes
import io
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import socket
import sys
import threading
import time
from typing import MutableMapping

from windows_identity import set_process_app_id
from model_endpoint import FREELLMAPI_BASE_URL


APP_DIR = Path(__file__).resolve().parent
INSTANCE_MUTEX = "Local\\MindCutStudio"
LOG = logging.getLogger("mindcut.desktop")


@dataclass(frozen=True)
class DesktopPaths:
    app: Path
    install: Path
    data: Path
    models: Path
    logs: Path
    webview: Path

    @property
    def log_file(self) -> Path:
        return self.logs / "desktop.log"

    @property
    def icon(self) -> Path:
        return self.app / "windows" / "assets" / "mindcut.ico"


def prepare_environment(
    app_dir: Path = APP_DIR, environ: MutableMapping[str, str] | None = None,
) -> DesktopPaths:
    """Apply first-run defaults before importing config/main; preserve overrides."""
    env = os.environ if environ is None else environ
    app_dir = Path(app_dir).resolve()
    install_dir = app_dir.parent
    local = Path(env.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    user_dir = local / "MindCut Studio"

    def default(name: str, value: str) -> None:
        if not env.get(name, "").strip():
            env[name] = value

    env["MINDCUT_DESKTOP"] = "1"
    default("MINDCUT_DATA_DIR", str(user_dir / "data"))
    default("HF_HOME", str(user_dir / "models"))
    default("LLM_PROVIDER", "openai_compatible")
    ollama = env["LLM_PROVIDER"] == "ollama"
    default("LLM_BASE_URL", "http://127.0.0.1:11434" if ollama else FREELLMAPI_BASE_URL)
    default("LLM_MODEL", "llama3.2:3b" if ollama else "auto")
    default("LLM_RESPONSE_MODE", "auto" if ollama else "json_object")
    default("WHISPER_DEVICE", "cpu")
    default("WHISPER_COMPUTE_TYPE", "int8")
    default("PYTHONUTF8", "1")

    runtime = install_dir / "runtime"
    prefixes = [str(runtime / "bin"), str(runtime), str(runtime / "Scripts")]
    previous = [part for part in env.get("PATH", "").split(os.pathsep) if part]
    # Avoid accumulating repeated entries when a launcher retries in-process.
    unique = list(dict.fromkeys(prefixes + previous))
    env["PATH"] = os.pathsep.join(unique)

    paths = DesktopPaths(
        app=app_dir, install=install_dir,
        data=Path(env["MINDCUT_DATA_DIR"]).expanduser().resolve(),
        models=Path(env["HF_HOME"]).expanduser().resolve(),
        logs=user_dir / "logs", webview=user_dir / "webview",
    )
    for folder in (paths.data, paths.models, paths.logs, paths.webview):
        folder.mkdir(parents=True, exist_ok=True)
    return paths


class LoggingStream(io.TextIOBase):
    """Provide safe text streams when launched by pythonw.exe without a console."""

    def __init__(self, logger: logging.Logger, level: int):
        super().__init__()
        self.logger = logger
        self.level = level
        self.pending = ""
        self.lock = threading.RLock()

    @property
    def encoding(self) -> str:
        return "utf-8"

    def writable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return False

    def write(self, value: str) -> int:
        if not isinstance(value, str):
            raise TypeError("Desktop log streams accept text.")
        with self.lock:
            self.pending += value
            while "\n" in self.pending:
                line, self.pending = self.pending.split("\n", 1)
                if line.rstrip():
                    self.logger.log(self.level, line.rstrip())
            # Bound buffering from progress bars that use carriage returns.
            if len(self.pending) > 8192:
                self.logger.log(self.level, self.pending.rstrip())
                self.pending = ""
        return len(value)

    def flush(self) -> None:
        with self.lock:
            if self.pending.rstrip():
                self.logger.log(self.level, self.pending.rstrip())
            self.pending = ""


def configure_logging(log_file: Path) -> None:
    handler = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    if sys.stdout is None:
        sys.stdout = LoggingStream(logging.getLogger("mindcut.stdout"), logging.INFO)
    if sys.stderr is None:
        sys.stderr = LoggingStream(logging.getLogger("mindcut.stderr"), logging.WARNING)


class WindowsInstanceLock:
    """Hold a Windows named-mutex handle for the entire desktop lifetime.

    The installer also checks INSTANCE_MUTEX before changing program files.
    Initial ownership is false; keeping the handle open is sufficient, and no
    ReleaseMutex call is appropriate because this class never owns the mutex.
    """

    def __init__(self):
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        self.api.CreateMutexW.restype = ctypes.c_void_p
        self.api.CloseHandle.argtypes = [ctypes.c_void_p]
        self.api.CloseHandle.restype = ctypes.c_bool
        self.handle = None

    def acquire(self) -> bool:
        if self.handle is not None:
            raise RuntimeError("The desktop instance lock has already been acquired.")
        ctypes.set_last_error(0)
        handle = self.api.CreateMutexW(None, False, INSTANCE_MUTEX)
        error = ctypes.get_last_error()
        if not handle:
            raise ctypes.WinError(error)
        if error == 183:  # ERROR_ALREADY_EXISTS
            self.api.CloseHandle(handle)
            return False
        self.handle = handle
        return True

    def close(self) -> None:
        if self.handle is not None:
            self.api.CloseHandle(self.handle)
            self.handle = None


class DesktopServer:
    """Own one prebound ephemeral loopback socket and a single Uvicorn server."""

    def __init__(self, app, startup_timeout: float = 30, shutdown_timeout: float = 20):
        import uvicorn

        self.startup_timeout = max(.1, float(startup_timeout))
        self.shutdown_timeout = max(.1, float(shutdown_timeout))
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self.socket.bind(("127.0.0.1", 0))
            self.socket.listen(128)
            self.socket.set_inheritable(False)
            self.port = self.socket.getsockname()[1]
            self.url = f"http://127.0.0.1:{self.port}/"
            configuration = uvicorn.Config(
                app, host="127.0.0.1", port=self.port, workers=1,
                loop="asyncio", lifespan="on", log_config=None,
                access_log=False, timeout_graceful_shutdown=8,
            )
            self.server = uvicorn.Server(configuration)
        except BaseException:
            self.socket.close()
            raise
        self.finished = threading.Event()
        self.failure: BaseException | None = None
        self.thread: threading.Thread | None = None

    def _run(self) -> None:
        try:
            # This exact retained socket is handed off; there is no close/rebind
            # interval in which another process can take the selected port.
            self.server.run(sockets=[self.socket])
        except BaseException as exc:
            self.failure = exc
            LOG.exception("The desktop backend stopped unexpectedly.")
        finally:
            self.finished.set()

    def start(self) -> str:
        if self.thread is not None:
            raise RuntimeError("The desktop backend has already been started.")
        self.thread = threading.Thread(target=self._run, name="mindcut-desktop-server", daemon=True)
        self.thread.start()
        deadline = time.monotonic() + self.startup_timeout
        try:
            while time.monotonic() < deadline:
                if self.failure is not None:
                    raise RuntimeError("The local backend could not start. Check the desktop log.") from self.failure
                if self.finished.is_set():
                    raise RuntimeError("The local backend exited during startup. Check the desktop log.")
                # Uvicorn sets started only after successful ASGI lifespan startup
                # and listener creation. A failed lifespan never opens the UI.
                if self.server.started:
                    return self.url
                self.finished.wait(min(.05, max(0, deadline - time.monotonic())))
            raise RuntimeError(f"The local backend did not become ready within {self.startup_timeout:g} seconds. Check the desktop log.")
        except BaseException:
            self.stop(force_on_timeout=True)
            raise

    def stop(self, force_on_timeout: bool = False) -> bool:
        self.server.should_exit = True
        if self.thread is not None:
            self.thread.join(timeout=self.shutdown_timeout)
            if self.thread.is_alive() and force_on_timeout:
                self.server.force_exit = True
                self.thread.join(timeout=2)
            stopped = not self.thread.is_alive()
        else:
            stopped = True
        if stopped:
            self.socket.close()
        else:
            LOG.error("The desktop backend did not finish shutdown within the allowed time.")
        return stopped


def run_window(app, paths: DesktopPaths, webview_module, server_factory=None) -> None:
    """Run the native window on the calling (main) thread and always stop backend."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("The desktop window must be started on the main thread.")
    if not paths.icon.is_file():
        raise FileNotFoundError("MindCut's desktop icon is missing. Run Setup again to restore it.")
    factory = DesktopServer if server_factory is None else server_factory
    backend = factory(app)
    failed = True
    try:
        url = backend.start()
        webview_module.settings["ALLOW_DOWNLOADS"] = True
        webview_module.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        webview_module.create_window(
            "MindCut Studio", url=url, width=1440, height=940,
            min_size=(960, 680), background_color="#10130f",
            confirm_close=True, text_select=True,
        )
        webview_module.start(
            gui="edgechromium", debug=False, private_mode=False,
            storage_path=str(paths.webview), icon=str(paths.icon),
        )
        failed = False
    finally:
        if not backend.stop(force_on_timeout=failed) and not failed:
            raise RuntimeError("MindCut's background work is still shutting down. Check the desktop log before restarting.")


def show_message(message: str, *, error: bool = False) -> None:
    if sys.platform == "win32":
        api = ctypes.WinDLL("user32", use_last_error=True)
        api.MessageBoxW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        api.MessageBoxW.restype = ctypes.c_int
        api.MessageBoxW(None, message, "MindCut Studio", 0x10 if error else 0x40)
    elif sys.stderr is not None:
        print(message, file=sys.stderr)


def main() -> int:
    if sys.platform != "win32":
        show_message("This desktop launcher is for Windows. Use the normal launcher on this platform.", error=True)
        return 2

    instance = None
    paths = None
    try:
        # Must precede every UI, including duplicate-instance and error dialogs.
        # Setup stamps the same stable ID onto both application shortcuts.
        set_process_app_id()
        # Existing .env values take precedence over first-run desktop defaults;
        # config.py later loads saved settings with its existing precedence.
        try:
            from dotenv import load_dotenv
            load_dotenv(APP_DIR / ".env", override=False)
        except ImportError:
            pass
        paths = prepare_environment()
        instance = WindowsInstanceLock()
        if not instance.acquire():
            show_message("MindCut Studio is already running. Switch to its open window using the taskbar or Alt+Tab.")
            return 0
        configure_logging(paths.log_file)
        LOG.info("Starting MindCut Studio desktop.")
        import webview
        from main import app
        run_window(app, paths, webview)
        LOG.info("MindCut Studio desktop closed cleanly.")
        return 0
    except Exception:
        LOG.exception("MindCut Studio could not open or finish closing.")
        location = str(paths.log_file) if paths is not None else "%LOCALAPPDATA%\\MindCut Studio\\logs\\desktop.log"
        show_message(
            "MindCut Studio could not open or finish closing.\n\n"
            "Run MindCut Studio Setup again if this is a new installation. "
            "The native window requires Microsoft Edge WebView2 Runtime.\n\n"
            "Startup details: " + location + "\n\n"
            "WebView2 help: https://developer.microsoft.com/microsoft-edge/webview2/",
            error=True,
        )
        return 1
    finally:
        if instance is not None:
            instance.close()


if __name__ == "__main__":
    raise SystemExit(main())
