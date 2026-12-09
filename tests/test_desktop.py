"""Desktop bootstrap contracts; Windows GUI/mutex execution is not simulated as QA."""
import http.client
import logging
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

import desktop


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mindcut-desktop-tests-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.app_dir = self.root / "Programs" / "MindCut Studio" / "app"
        self.env = {"LOCALAPPDATA": str(self.root / "LocalAppData"), "PATH": str(self.root / "existing-tools")}

    def test_first_launch_keeps_data_outside_program_files(self):
        paths = desktop.prepare_environment(self.app_dir, self.env)
        expected = self.root / "LocalAppData" / "MindCut Studio"
        self.assertEqual(paths.data, expected / "data")
        self.assertEqual(paths.models, expected / "models")
        self.assertEqual(paths.log_file, expected / "logs" / "desktop.log")
        self.assertEqual(paths.webview, expected / "webview")
        self.assertFalse(paths.data.is_relative_to(paths.install))
        for folder in (paths.data, paths.models, paths.logs, paths.webview):
            self.assertTrue(folder.is_dir())
        self.assertEqual(self.env["MINDCUT_DESKTOP"], "1")
        self.assertEqual(self.env["LLM_PROVIDER"], "openai_compatible")
        self.assertEqual(self.env["LLM_BASE_URL"], "http://127.0.0.1:31415/v1")
        self.assertEqual(self.env["LLM_MODEL"], "auto")
        self.assertEqual(self.env["LLM_RESPONSE_MODE"], "json_object")

    def test_explicit_user_configuration_and_key_are_preserved(self):
        self.env.update({
            "MINDCUT_DATA_DIR": str(self.root / "custom-data"),
            "HF_HOME": str(self.root / "custom-models"),
            "LLM_BASE_URL": "https://my-router.example/v1", "LLM_MODEL": "custom-chain",
            "LLM_RESPONSE_MODE": "prompt_json", "LLM_API_KEY": "test-only-existing-key",
            "WHISPER_DEVICE": "cuda", "WHISPER_COMPUTE_TYPE": "float16",
        })
        supplied = dict(self.env)
        paths = desktop.prepare_environment(self.app_dir, self.env)
        for key in supplied:
            if key != "PATH":
                self.assertEqual(self.env[key], supplied[key], key)
        self.assertEqual(paths.data, self.root / "custom-data")
        self.assertEqual(paths.models, self.root / "custom-models")

    def test_ollama_override_does_not_get_a_freellmapi_endpoint(self):
        self.env["LLM_PROVIDER"] = "ollama"
        desktop.prepare_environment(self.app_dir, self.env)
        self.assertEqual(self.env["LLM_BASE_URL"], "http://127.0.0.1:11434")
        self.assertEqual(self.env["LLM_MODEL"], "llama3.2:3b")
        self.assertEqual(self.env["LLM_RESPONSE_MODE"], "auto")

    def test_bundled_tools_are_preferred_without_losing_existing_path(self):
        desktop.prepare_environment(self.app_dir, self.env)
        first = self.env["PATH"]
        desktop.prepare_environment(self.app_dir, self.env)
        self.assertEqual(self.env["PATH"], first)
        entries = first.split(os.pathsep)
        runtime = self.app_dir.parent / "runtime"
        self.assertEqual(entries[:3], [str(runtime / "bin"), str(runtime), str(runtime / "Scripts")])
        self.assertIn(str(self.root / "existing-tools"), entries)


class LoggingStreamTests(unittest.TestCase):
    def test_consoleless_text_is_buffered_by_line_and_flushed(self):
        logger = Mock()
        stream = desktop.LoggingStream(logger, logging.WARNING)
        self.assertEqual(stream.write("first "), 6)
        logger.log.assert_not_called()
        stream.write("line\nsecond line")
        logger.log.assert_called_once_with(logging.WARNING, "first line")
        stream.flush()
        self.assertEqual(logger.log.call_args_list[-1].args, (logging.WARNING, "second line"))
        self.assertFalse(stream.isatty())
        self.assertEqual(stream.encoding, "utf-8")

    def test_progress_output_cannot_grow_buffer_indefinitely(self):
        logger = Mock()
        stream = desktop.LoggingStream(logger, logging.INFO)
        stream.write("x" * 9000)
        self.assertLessEqual(len(stream.pending), 8192)
        logger.log.assert_called_once()


class DesktopServerTests(unittest.TestCase):
    def test_prebound_loopback_server_serves_and_runs_shutdown_lifespan(self):
        events = []

        async def application(scope, receive, send):
            if scope["type"] == "lifespan":
                event = await receive()
                self.assertEqual(event["type"], "lifespan.startup")
                events.append("startup")
                await send({"type": "lifespan.startup.complete"})
                event = await receive()
                self.assertEqual(event["type"], "lifespan.shutdown")
                events.append("shutdown")
                await send({"type": "lifespan.shutdown.complete"})
            elif scope["type"] == "http":
                await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/plain")]})
                await send({"type": "http.response.body", "body": b"native desktop test"})

        server = desktop.DesktopServer(application, startup_timeout=3, shutdown_timeout=3)
        self.addCleanup(server.stop, force_on_timeout=True)
        selected_port = server.port
        # The actual port is already reserved before server startup.
        self.assertEqual(server.socket.getsockname(), ("127.0.0.1", selected_port))
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as contender:
            with self.assertRaises(OSError):
                contender.bind(("127.0.0.1", selected_port))
        self.assertEqual(server.start(), f"http://127.0.0.1:{selected_port}/")
        connection = http.client.HTTPConnection("127.0.0.1", selected_port, timeout=3)
        try:
            connection.request("GET", "/")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), b"native desktop test")
        finally:
            connection.close()
        self.assertTrue(server.stop())
        self.assertEqual(events, ["startup", "shutdown"])
        self.assertFalse(server.thread.is_alive())
        self.assertEqual(server.socket.fileno(), -1)

    def test_failed_application_lifespan_never_reports_ready(self):
        async def application(scope, receive, send):
            await receive()
            await send({"type": "lifespan.startup.failed", "message": "test-only startup failure"})

        server = desktop.DesktopServer(application, startup_timeout=1, shutdown_timeout=1)
        self.addCleanup(server.stop, force_on_timeout=True)
        with self.assertLogs(level=logging.ERROR):
            with self.assertRaisesRegex(RuntimeError, "start"):
                server.start()
        self.assertFalse(server.thread.is_alive())
        self.assertEqual(server.socket.fileno(), -1)

    def test_startup_wait_is_bounded_and_requests_shutdown(self):
        class NeverReady:
            def __init__(self, configuration):
                self.started = False
                self.should_exit = False
                self.force_exit = False

            def run(self, *, sockets):
                while not self.should_exit:
                    time.sleep(.005)

        with patch("uvicorn.Server", NeverReady):
            server = desktop.DesktopServer(object(), startup_timeout=.1, shutdown_timeout=1)
        started = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, "ready"):
            server.start()
        self.assertLess(time.monotonic() - started, 2)
        self.assertTrue(server.server.should_exit)
        self.assertFalse(server.thread.is_alive())
        self.assertEqual(server.socket.fileno(), -1)


class WindowLifecycleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mindcut-window-tests-")
        self.addCleanup(temporary.cleanup)
        app_dir = Path(temporary.name) / "app"
        icon = app_dir / "windows" / "assets" / "mindcut.ico"
        icon.parent.mkdir(parents=True)
        icon.write_bytes(b"test fixture; the mocked window does not decode this icon")
        self.paths = desktop.DesktopPaths(
            app=app_dir, install=Path("install"), data=Path("data"),
            models=Path("models"), logs=Path("logs"), webview=Path("profile"),
        )
        self.backend = Mock()
        self.backend.start.return_value = "http://127.0.0.1:45678/"
        self.backend.stop.return_value = True
        self.webview = Mock()
        self.webview.settings = {}
        self.factory = Mock(return_value=self.backend)

    def test_window_opens_after_backend_and_normal_close_is_graceful(self):
        order = []
        self.backend.start.side_effect = lambda: order.append("backend-ready") or "http://127.0.0.1:45678/"
        self.webview.create_window.side_effect = lambda *args, **kwargs: order.append("window-created")
        self.webview.start.side_effect = lambda **kwargs: order.append("window-loop")
        self.backend.stop.side_effect = lambda **kwargs: order.append("backend-stopped") or True
        desktop.run_window(object(), self.paths, self.webview, self.factory)
        self.assertEqual(order, ["backend-ready", "window-created", "window-loop", "backend-stopped"])
        self.assertTrue(self.webview.settings["ALLOW_DOWNLOADS"])
        self.assertTrue(self.webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"])
        options = self.webview.create_window.call_args.kwargs
        self.assertEqual(options["url"], "http://127.0.0.1:45678/")
        self.assertTrue(options["confirm_close"])
        self.assertEqual(self.webview.start.call_args.kwargs["gui"], "edgechromium")
        self.assertFalse(self.webview.start.call_args.kwargs["debug"])
        self.assertEqual(self.webview.start.call_args.kwargs["storage_path"], "profile")
        self.assertEqual(self.webview.start.call_args.kwargs["icon"], str(self.paths.icon))
        self.backend.stop.assert_called_once_with(force_on_timeout=False)

    def test_missing_icon_fails_before_starting_backend(self):
        self.paths.icon.unlink()
        with self.assertRaisesRegex(FileNotFoundError, "icon is missing"):
            desktop.run_window(object(), self.paths, self.webview, self.factory)
        self.factory.assert_not_called()
        self.webview.create_window.assert_not_called()

    def test_backend_failure_does_not_open_an_empty_window(self):
        self.backend.start.side_effect = RuntimeError("test startup failure")
        with self.assertRaisesRegex(RuntimeError, "startup failure"):
            desktop.run_window(object(), self.paths, self.webview, self.factory)
        self.webview.create_window.assert_not_called()
        self.backend.stop.assert_called_once_with(force_on_timeout=True)

    def test_gui_failure_still_stops_background_processing(self):
        self.webview.start.side_effect = RuntimeError("test missing WebView2")
        with self.assertRaisesRegex(RuntimeError, "WebView2"):
            desktop.run_window(object(), self.paths, self.webview, self.factory)
        self.backend.stop.assert_called_once_with(force_on_timeout=True)

    def test_window_cannot_be_started_on_a_worker_thread(self):
        failures = []

        def other_thread():
            try:
                desktop.run_window(object(), self.paths, self.webview, self.factory)
            except Exception as exc:
                failures.append(exc)

        thread = threading.Thread(target=other_thread)
        thread.start()
        thread.join(timeout=2)
        self.assertEqual(len(failures), 1)
        self.assertIsInstance(failures[0], RuntimeError)
        self.factory.assert_not_called()

    def test_duplicate_launch_does_not_import_or_start_another_window(self):
        instance = Mock()
        instance.acquire.return_value = False
        order = []
        with patch("desktop.sys.platform", "win32"), patch("dotenv.load_dotenv"), \
             patch("desktop.set_process_app_id", side_effect=lambda: order.append("identity")), \
             patch("desktop.prepare_environment", return_value=self.paths), \
             patch("desktop.WindowsInstanceLock", return_value=instance), \
             patch("desktop.configure_logging") as logs, \
             patch("desktop.run_window") as run, \
             patch("desktop.show_message", side_effect=lambda *args: order.append("dialog")) as message:
            self.assertEqual(desktop.main(), 0)
        run.assert_not_called()
        logs.assert_not_called()
        self.assertIn("already running", message.call_args.args[0])
        instance.close.assert_called_once()
        self.assertEqual(order, ["identity", "dialog"])


if __name__ == "__main__":
    unittest.main()
