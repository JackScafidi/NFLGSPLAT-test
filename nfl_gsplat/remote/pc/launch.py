"""Processes that outlive the SSH session, and trees that end together.

Windows' SSH server ends everything a session started when it disconnects. A
worker asked for through WMI is started by Windows itself, outside the session.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

# The agent needs no packages, so a venv's launcher process can be skipped.
PYTHON = getattr(sys, "_base_executable", None) or sys.executable

_CREATE = """\
$ErrorActionPreference = 'Stop'
$s = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ShowWindow = [uint16]0}
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
  CommandLine = $env:NFLG_LAUNCH; CurrentDirectory = $env:NFLG_LAUNCH_IN; ProcessStartupInformation = $s }
if ($r.ReturnValue -ne 0) { throw "Win32_Process.Create returned $($r.ReturnValue)" }
"""


def start(argv: list[str], cwd: Path) -> None:
    """Start a process that does not end with this one, or with its session."""
    if os.name == "nt":
        shell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        r = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command", _CREATE],
                           env={**os.environ, "NFLG_LAUNCH": subprocess.list2cmdline(argv), "NFLG_LAUNCH_IN": str(cwd)},
                           capture_output=True, stdin=subprocess.DEVNULL)
        if r.returncode:
            raise OSError(f"Windows did not start the job: {r.stderr.decode(errors='replace').strip()}")
    else:
        subprocess.Popen(argv, cwd=cwd, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


_job = None         # the job object's handle: Windows ends the tree when it closes, so it lives as long as we do


def die_together() -> None:
    """From now on, everything this process starts ends when it does (Windows)."""
    global _job
    if os.name != "nt" or _job is not None:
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

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.GetCurrentProcess.restype = wintypes.HANDLE
    job = k.CreateJobObjectW(None, None)
    info = Extended()
    info.Basic.LimitFlags = 0x2000                              # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (job and k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
            and k.AssignProcessToJobObject(job, k.GetCurrentProcess())):
        raise ctypes.WinError(ctypes.get_last_error())
    _job = job


def child(agent: Path, argv: list[str], **kw) -> subprocess.Popen:
    """Run a command whose whole tree ``kill`` can end: a small guard process
    starts it, and Windows ends the guard's tree with the guard."""
    return subprocess.Popen([PYTHON, str(agent), "guard", *argv], stdin=subprocess.DEVNULL,
                            start_new_session=os.name != "nt", **kw)


def guard(argv: list[str]) -> int:
    die_together()
    return subprocess.run(argv, stdin=subprocess.DEVNULL).returncode


def kill(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            proc.kill()
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    proc.wait()
