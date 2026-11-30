"""The disconnect gate's cases one after another, with nobody there.

A finished job does not show whether the laptop ever disconnected. So a case
counts only when this runner saw the disconnect happen, and one it could not
confirm has its job stopped, so that ``gate check`` cannot read it as a pass.
Shutting the laptop down stays with the owner.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import monotonic as clock
from time import sleep

from nfl_gsplat import settings as st
from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote import gate as gt
from nfl_gsplat.remote.transport import Unreachable

WINDOWS = os.name == "nt"
EARLY, MARGIN, STEP = 5, 60, 10         # seconds: after the start, past the job's end, between looks
GONE, BACK, START, FINISH = 60, 180, 180, 300

ORDER = [("fake", "connected"), ("gpu", "connected"), ("gpu", "connected-2"),
         *((k, c) for k in gt.KINDS for c in ("window-early", "window-mid")),
         *((k, c) for k in gt.KINDS for c in ("network-early", "network-mid"))]
BY_HAND = [(k, c) for k in gt.KINDS for c in ("shutdown-early", "shutdown-mid")]


@dataclass
class Steps:
    """What the runner asks of the PC."""
    call: Callable[..., dict]
    start: Callable[[str, str], None]
    follow: Callable[[str], None]
    rows: Callable[[], list[gt.Row]]


# --- the PC ---

def _jobs(s: Steps) -> dict[str, dict]:
    return {j["id"]: j for j in s.call("status")["jobs"]}


def _answers(s: Steps) -> bool:
    try:
        s.call("hello")
    except Unreachable:
        return False
    except SetupError:                          # it answered, with a complaint
        pass
    return True


def _gone(s: Steps) -> bool:
    end, misses = clock() + GONE, 0
    while clock() < end:
        misses = 0 if _answers(s) else misses + 1
        if misses == 2:
            return True
        sleep(STEP)
    return False


def _back(s: Steps) -> None:
    end = clock() + BACK
    while not _answers(s):
        if clock() > end:
            raise SetupError("the PC did not answer again: turn the Wi-Fi on by hand, then start `gate run-all` again.")
        sleep(STEP)


def _new_job(s: Steps, play: str, known: set[str]) -> str:
    end = clock() + START
    while True:
        for job, j in _jobs(s).items():
            if job not in known and j["play"] == play:
                return job
        if clock() > end:
            raise SetupError(f"no job called {play} started; the window it was started in says why.")
        sleep(STEP)


def _still_running(s: Steps, job: str) -> None:
    if _jobs(s)[job]["state"] != "running":
        raise SetupError(f"job {job} ended before the disconnect, so it shows nothing.")


def _stop(s: Steps, job: str) -> None:
    """An unconfirmed disconnect must not leave a job that looks like a pass."""
    try:
        if _jobs(s)[job]["state"] == "running":
            s.call("stop", {"job": job})
            print(f"Stopped job {job}: it does not count.")
    except SetupError as e:
        print(f"Could not stop job {job} ({e}) It does not count, whatever `gate check` says; run this again.")


# --- the cases ---

def try_wifi(s: Steps, laptop) -> None:
    """Off and on once, before any job depends on it."""
    print("Trying the Wi-Fi: off, then on again...", flush=True)
    laptop.wifi_off()
    try:
        if not _gone(s):
            raise SetupError("the PC still answers with the Wi-Fi off. Unplug the laptop's network cable, then try again.")
    finally:
        laptop.wifi_on()
    _back(s)


def _delay(case: str) -> float:
    return EARLY if case.endswith("-early") else 2 * gt.SECONDS


def _connected(s: Steps, laptop, kind: str, case: str, know: Callable[[str], None], known: set[str]) -> None:
    s.start(kind, case)
    job = _new_job(s, f"gate-{kind}-{case}", known)
    know(job)
    s.follow(job)


def _network(s: Steps, laptop, kind: str, case: str, know: Callable[[str], None], known: set[str]) -> None:
    s.start(kind, case)
    began = clock()
    job = _new_job(s, f"gate-{kind}-{case}", known)
    know(job)
    sleep(_delay(case))
    _still_running(s, job)
    try:
        laptop.wifi_off()
        if not _gone(s):
            raise SetupError("the PC still answers with the Wi-Fi off.")
        while clock() < began + 4 * gt.SECONDS + MARGIN:
            sleep(STEP)
            if _answers(s):
                if _jobs(s)[job]["state"] == "running":
                    raise SetupError("the Wi-Fi came back while the job was still running.")
                break
    finally:
        laptop.wifi_on()
        _back(s)


def _window(s: Steps, laptop, kind: str, case: str, know: Callable[[str], None], known: set[str]) -> None:
    handle = laptop.open(kind, case, case.endswith("-mid"))
    job = _new_job(s, f"gate-{kind}-{case}", known)
    know(job)
    began = clock()
    sleep(_delay(case))
    _still_running(s, job)
    if not laptop.is_open(handle):
        raise SetupError("the window closed by itself, before it was meant to.")
    if not laptop.close(handle):
        raise SetupError("the window did not close.")
    sleep(max(0.0, began + 4 * gt.SECONDS - clock()))


def _run(s: Steps, laptop, kind: str, case: str) -> str:
    job: list[str] = []
    one = {"connected": _connected, "network": _network, "window": _window}[case.split("-")[0]]
    try:
        one(s, laptop, kind, case, job.append, set(_jobs(s)))
        end = clock() + FINISH
        while _jobs(s)[job[0]]["state"] == "running":
            if clock() > end:
                raise SetupError(f"job {job[0]} is still running, long after it should have ended.")
            sleep(STEP)
    except BaseException:
        if job:
            _stop(s, job[0])
        raise
    return job[0]


# --- all of them ---

def _read(record: Path) -> dict[str, str]:
    if not record.is_file():
        return {}
    try:
        data = json.loads(record.read_text(encoding="utf-8"))
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise SetupError(f"{record} is damaged; delete it, and every case runs again.")
    return data


def _passed(row: gt.Row) -> bool:
    return row.verdict == "pass" or (row.case.startswith("connected") and row.verdict.startswith("waiting"))


def run_all(s: Steps, laptop, record: Path, order: list[tuple[str, str]] | None = None) -> None:
    """Every case in order, skipping those this runner already saw through. Stops at the first failure."""
    order = ORDER if order is None else order
    seen = _read(record)
    running = [j for j, v in _jobs(s).items() if v["state"] == "running"]
    if running:
        raise SetupError(f"job {running[0]} is running; start again when it ends.")

    def row(kind: str, case: str) -> gt.Row:
        return next(r for r in s.rows() if (r.kind, r.case) == (kind, case))

    todo = []
    for kind, case in order:
        r = row(kind, case)
        if not (r.job and seen.get(f"{kind} {case}") == r.job and _passed(r)):
            todo.append((kind, case))
    print(f"{len(todo)} of {len(order)} cases to run, about {len(todo) * (4 * gt.SECONDS + MARGIN) // 60 + 1} minutes.")
    if any(case.startswith("network") for _, case in todo):
        try_wifi(s, laptop)
    for n, (kind, case) in enumerate(todo, 1):
        print(f"\n[{n}/{len(todo)}] {kind} {case}", flush=True)
        job = _run(s, laptop, kind, case)
        r = row(kind, case)
        if r.job != job or not _passed(r):
            raise SetupError(f"{kind} {case}: {r.verdict} (job {r.job}). Stopped here; nothing after it has run.")
        seen[f"{kind} {case}"] = job
        record.parent.mkdir(parents=True, exist_ok=True)
        part = record.with_suffix(".part")
        part.write_text(json.dumps(seen, indent=1), encoding="utf-8")
        os.replace(part, record)
        print(f"          {r.verdict}", flush=True)


# --- the laptop ---

_ADAPTERS = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; $a=@(Get-NetAdapter -Physical | "
             "Where-Object { $_.NdisPhysicalMedium -eq 9 -and $_.Status -eq 'Up' } | ForEach-Object { "
             "[pscustomobject]@{adapter=$_.Name; network=(Get-NetConnectionProfile -InterfaceIndex $_.ifIndex "
             "-ErrorAction SilentlyContinue).Name} }); ConvertTo-Json -Compress -InputObject $a")


def _tool(argv: list[str]) -> tuple[int, str]:
    r = subprocess.run(argv, capture_output=True, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout.decode("utf-8-sig", errors="replace")


def _window_line(kind: str, case: str, follow: bool) -> str:
    remote = f'"{sys.executable}" -m nfl_gsplat.remote'
    return f"{remote} gate run {kind} {case}" + (f" && {remote} logs -f" if follow else "")


class Laptop:
    """Windows: its Wi-Fi, its console windows, and staying awake."""

    def __init__(self, wifi: str | None):
        self.named = wifi
        self.link: tuple[str, str] | None = None            # the adapter, and the saved network to return to
        self.windows = 0

    def __enter__(self) -> Laptop:
        if not WINDOWS:
            raise SetupError("`gate run-all` is for a Windows laptop; run the cases one at a time.")
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)          # no sleep while this runs
        return self

    def __exit__(self, *exc) -> None:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)

    def _find(self) -> tuple[str, str]:
        code, out = _tool(["powershell", "-NoProfile", "-NonInteractive", "-Command", _ADAPTERS])
        found = json.loads(out) if code == 0 and out.strip() else []
        if not found:
            raise SetupError("the laptop is not on Wi-Fi. Connect it (and unplug any cable), then try again.")
        adapter, network = found[0]["adapter"], found[0]["network"] or ""
        # Windows adds a number to a network it has met before: "Home 2" is saved as "Home".
        for name in [self.named] if self.named else [network, re.sub(r" \d+$", "", network)]:
            if name and _tool(["netsh", "wlan", "show", "profile", f"name={name}", f"interface={adapter}"])[0] == 0:
                return adapter, name
        raise SetupError(f"no saved Wi-Fi network matches {self.named or network!r}, so it could not be reconnected. "
                         "Give its name with --wifi (see `netsh wlan show profiles`).")

    def wifi_off(self) -> None:
        self.link = self._find()                            # never off without knowing the way back
        _tool(["netsh", "wlan", "disconnect", f"interface={self.link[0]}"])

    def wifi_on(self) -> None:
        if self.link is None:
            return
        adapter, name = self.link
        for _ in range(12):
            if _tool(["netsh", "wlan", "connect", f"name={name}", f"interface={adapter}"])[0] == 0:
                return
            sleep(5)
        raise SetupError("Windows would not turn the Wi-Fi on again: turn it on by hand.")

    def open(self, kind: str, case: str, follow: bool) -> tuple[subprocess.Popen, str]:
        self.windows += 1
        title = f"nflg-gate-{os.getpid()}-{self.windows}"
        # conhost by name: a window of its own, whatever the default terminal is. It mangles quotes, so cmd
        # gets the line from a variable.
        line = {"NFLG_GATE": f"title {title} && {_window_line(kind, case, follow)}"}
        return subprocess.Popen("conhost.exe cmd /k %NFLG_GATE%", cwd=st.REPO_ROOT, env={**os.environ, **line}), title

    def is_open(self, handle: tuple[subprocess.Popen, str]) -> bool:
        return handle[0].poll() is None

    def close(self, handle: tuple[subprocess.Popen, str]) -> bool:
        """What clicking the window's X does."""
        process, title = handle
        user32 = ctypes.windll.user32
        found: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def look(hwnd, _):
            text, kind = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(64)
            user32.GetWindowTextW(ctypes.c_void_p(hwnd), text, 300)
            user32.GetClassNameW(ctypes.c_void_p(hwnd), kind, 64)
            if kind.value == "ConsoleWindowClass" and (text.value + " ").startswith(title + " "):
                found.append(hwnd)
            return True

        user32.EnumWindows(look, None)
        for hwnd in found:
            user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, None, None)      # WM_CLOSE
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            return False
        return True
