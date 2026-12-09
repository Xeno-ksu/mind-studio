"""Keep the Windows worker's stdin pipe when the GUI uses pythonw."""
from pathlib import Path
import tempfile
import unittest

from runtime_process import worker_python_executable


class WorkerInterpreterTests(unittest.TestCase):
    def test_gui_uses_paired_console_runtime_for_parent_watch_pipe(self):
        with tempfile.TemporaryDirectory() as folder:
            gui = Path(folder) / "pythonw.exe"
            console = Path(folder) / "python.exe"
            gui.touch()
            console.touch()
            self.assertEqual(worker_python_executable(str(gui), windows=True), str(console))

    def test_missing_paired_runtime_fails_instead_of_starting_gui_as_worker(self):
        with tempfile.TemporaryDirectory() as folder:
            gui = Path(folder) / "pythonw.exe"
            gui.touch()
            with self.assertRaisesRegex(RuntimeError, "worker runtime is missing"):
                worker_python_executable(str(gui), windows=True)

    def test_normal_interpreter_is_preserved(self):
        self.assertEqual(worker_python_executable("/opt/python/bin/python3", windows=False), "/opt/python/bin/python3")


if __name__ == "__main__":
    unittest.main()
