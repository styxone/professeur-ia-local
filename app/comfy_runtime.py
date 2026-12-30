"""Starts and stops the local ComfyUI server that draws Agent 3's pictures.

The server runs only while pictures are being drawn: it needs about 7 GB of RAM and
7.7 of the 8 GB of video memory. It listens on 127.0.0.1 only. A server the app did not
start is used as it is and never stopped.
"""
from __future__ import annotations

import atexit
import os
import subprocess
import threading
import time
from pathlib import Path

from . import comfy_illustrator, diagnostics

START_TIMEOUT_S = 150
_LOCK = threading.RLock()
_PROCESS: list[subprocess.Popen] = []
_JOB = None


def home() -> Path | None:
    raw = (os.getenv("PROFESSEUR_COMFYUI_HOME") or "").strip()
    path = Path(raw) if raw else None
    return path if path and (path / "ComfyUI" / "main.py").is_file() and _python(path).is_file() else None


def _python(root: Path) -> Path:
    return root / "venv" / "Scripts" / "python.exe" if os.name == "nt" else root / "venv" / "bin" / "python"


def installed() -> bool:
    return home() is not None


def owned() -> bool:
    with _LOCK:
        return bool(_PROCESS and _PROCESS[0].poll() is None)


def _bind_lifetime(process: subprocess.Popen) -> None:
    """Windows: the picture server ends with the app, even when the app is killed."""
    global _JOB
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    if _JOB is None:
        handle = kernel.CreateJobObjectW(None, None)
        limits = Extended()
        limits.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        kernel.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits))
        _JOB = handle
    kernel.AssignProcessToJobObject(_JOB, wintypes.HANDLE(int(process._handle)))


def ensure_running(cancelled=lambda: False) -> bool:
    """True when the picture server answers; starts it when needed (background thread only)."""
    if comfy_illustrator.is_comfyui_available(force=True):
        return True
    root = home()
    if root is None:
        return False
    with _LOCK:
        if not owned():
            _PROCESS.clear()
            port = comfy_illustrator.comfyui_url().rsplit(":", 1)[-1]
            log_path = root / "professeur-ia-comfyui.log"
            with log_path.open("w", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [str(_python(root)), "main.py", "--listen", "127.0.0.1", "--port", port, "--fp32-vae",
                     "--disable-auto-launch"],
                    cwd=root / "ComfyUI", stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    env={k: v for k, v in os.environ.items() if not k.endswith("_API_KEY") and k != "PYTHONPATH"},
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
            _bind_lifetime(process)
            _PROCESS.append(process)
            diagnostics.log_event("AGENT3_COMFY", "Picture server starting", pid=process.pid)
    deadline = time.monotonic() + START_TIMEOUT_S
    while time.monotonic() < deadline and owned() and not cancelled():
        if comfy_illustrator.is_comfyui_available(force=True):
            return True
        time.sleep(0.5)
    diagnostics.log_event("AGENT3_COMFY", "Picture server did not start", level="WARNING")
    return False


def stop() -> None:
    """Stop the server only if this app started it."""
    with _LOCK:
        process = _PROCESS.pop() if _PROCESS else None
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
    comfy_illustrator.is_comfyui_available(force=True)
    diagnostics.log_event("AGENT3_COMFY", "Picture server stopped")


atexit.register(stop)
