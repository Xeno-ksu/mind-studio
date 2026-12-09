"""Low-cost workstation resource readings from the local operating system."""
from __future__ import annotations

import ctypes
import os
import shutil
import threading
from ctypes import wintypes


class MemoryStatus(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
        (name, ctypes.c_ulonglong) for name in (
            "total_physical", "available_physical", "total_page", "available_page",
            "total_virtual", "available_virtual", "available_extended_virtual",
        )
    ]


class ResourceSampler:
    def __init__(self):
        self.previous = None
        self.lock = threading.Lock()

    def sample(self, data_dir):
        disk = shutil.disk_usage(data_dir)
        result = {"cpu_percent": None, "memory_percent": None, "gpu_percent": None,
                  "disk_free_bytes": disk.free, "disk_total_bytes": disk.total}
        if os.name != "nt":
            return result
        kernel = ctypes.windll.kernel32
        memory = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
        if kernel.GlobalMemoryStatusEx(ctypes.byref(memory)):
            result["memory_percent"] = memory.load
        idle, kernel_time, user = (wintypes.FILETIME() for _ in range(3))
        with self.lock:
            if kernel.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel_time), ctypes.byref(user)):
                idle_ticks = self.ticks(idle)
                total = self.ticks(kernel_time) + self.ticks(user)
                if self.previous and total > self.previous[1]:
                    elapsed = total - self.previous[1]
                    busy = elapsed - (idle_ticks - self.previous[0])
                    result["cpu_percent"] = round(max(0, min(100, busy / elapsed * 100)), 1)
                self.previous = idle_ticks, total
        return result

    @staticmethod
    def ticks(value):
        return (value.dwHighDateTime << 32) | value.dwLowDateTime
