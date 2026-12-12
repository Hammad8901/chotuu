"""Run helper programs (clipper, uploader...) so they stop when Chotuu stops.

Windows doesn't end a program's children when the program ends: restarting Chotuu used to leave a clipper running in the
background (it even finished and made videos nobody asked for). Here every child is put in a Windows "job" that is closed
when Chotuu exits, which stops the child and everything it started (yt-dlp, ffmpeg...)."""

import ctypes
import subprocess
import sys
from ctypes import wintypes

_job = None


def _make_job():
    k = ctypes.windll.kernel32

    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class IO(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class EXT(ctypes.Structure):
        _fields_ = [("Basic", BASIC), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    handle = k.CreateJobObjectW(None, None)
    info = EXT()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    k.SetInformationJobObject(handle, 9, ctypes.byref(info), ctypes.sizeof(info))
    return handle


def run(cmd, timeout=None, **kw):
    """subprocess.run(capture_output=True, text=True) whose child dies with Chotuu"""
    global _job
    kw.setdefault("stdout", subprocess.PIPE)
    kw.setdefault("stderr", subprocess.PIPE)
    kw.setdefault("text", True)
    kw.setdefault("encoding", "utf-8")
    kw.setdefault("errors", "replace")
    proc = subprocess.Popen(cmd, **kw)
    if sys.platform == "win32":
        try:
            if _job is None:
                _job = _make_job()
            ctypes.windll.kernel32.AssignProcessToJobObject(_job, int(proc._handle))
        except Exception:
            pass  # still works, just without the stop-with-Chotuu safety
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
