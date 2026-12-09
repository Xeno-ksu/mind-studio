"""Process startup shared by the browser and native Windows application."""
from __future__ import annotations

import os
import subprocess
import sys


def no_window_flags() -> int:
    """Hide Windows console children without changing their pipe semantics."""
    return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0


def worker_python_executable(executable: str | None = None, windows: bool | None = None) -> str:
    executable = executable or sys.executable
    windows = os.name == "nt" if windows is None else windows
    if windows and os.path.basename(executable).lower() == "pythonw.exe":
        console_python = os.path.join(os.path.dirname(executable), "python.exe")
        if not os.path.isfile(console_python):
            raise RuntimeError("The bundled worker runtime is missing. Repair the MindCut Studio installation.")
        return console_python
    return executable
