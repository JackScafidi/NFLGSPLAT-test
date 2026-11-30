"""Remote runs: the disconnect gate's cases, run one after another without the owner."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote import cli, gate, gate_all
from nfl_gsplat.remote import transport as tr


class Sim:
    """A PC, a laptop and a clock. A job takes 190 s; the same kind always gives the same value."""

    def __init__(self, monkeypatch):
        self.now, self.jobs, self.values = 0.0, [], {}
        self.offline = False                # the laptop's Wi-Fi is off
        self.wifi_works, self.wifi_returns_after, self.reconnects = True, None, True
        self.window_opens, self.window_closes = True, True
        self.window = None
        self.events, self.off_since, self.asked_while_off = [], None, 0
        self.interrupt_at = None
        monkeypatch.setattr(gate_all, "sleep", self.sleep)
        monkeypatch.setattr(gate_all, "clock", lambda: self.now)

    def sleep(self, s):
        self.now += max(s, 0.001)
        if self.interrupt_at is not None and self.now >= self.interrupt_at:
            self.interrupt_at = None
            raise KeyboardInterrupt

    # --- the PC ---

    def _refresh(self):
        for j in self.jobs:
            if j["state"] == "running" and self.now >= j["t"] + 190:
                j.update(state=j.pop("then", "done"), published=j.pop("pub", True))

    def start(self, kind, case):
        self._reach()
        self.events.append(("start", kind, case, self.now))
        n = len(self.jobs)
        self.jobs.append({"id": f"20261130-{n:06d}-abcdef0", "play": f"gate-{kind}-{case}", "state": "running",
                          "published": False, "t": self.now, **self.values.get(("job", kind, case), {})})

    def _reach(self):
        if self.offline and self.wifi_returns_after is not None and self.now - self.off_since >= self.wifi_returns_after:
            self.offline = False
        if self.offline:
            self.asked_while_off += 1
            raise tr.Unreachable("the PC does not answer.")

    def call(self, command, payload=None):
        self._reach()
        self._refresh()
        if command == "status":
            return {"jobs": [dict(j) for j in self.jobs[::-1]]}
        if command == "stop":
            next(j for j in self.jobs if j["id"] == payload["job"])["state"] = "stopped"
        return {}

    def follow(self, job):
        self.events.append(("follow", job, self.now))
        self.sleep(195)

    def rows(self):
        self._reach()
        self._refresh()
        return gate.judge(self.jobs, lambda j: self.values.get(j["play"], 1.0 if "-gpu-" in j["play"] else "same"))[0]

    # --- the laptop ---

    def wifi_off(self):
        self.events.append(("off", self.now))
        if self.wifi_works:
            self.offline, self.off_since = True, self.now

    def wifi_on(self):
        self.events.append(("on", self.now))
        if self.reconnects:
            self.offline = False

    def open(self, kind, case, follow):
        self.events.append(("open", kind, case, follow, self.now))
        self.window = True
        if self.window_opens:
            self.start(kind, case)
        return "window"

    def is_open(self, handle):
        return bool(self.window)

    def close(self, handle):
        self.events.append(("close", self.now))
        if self.window_closes:
            self.window = None
        return self.window is None

    def steps(self):
        return gate_all.Steps(self.call, self.start, self.follow, self.rows)

    def latest(self, play):
        return [j for j in self.jobs if j["play"] == play][-1]


@pytest.fixture
def sim(monkeypatch):
    return Sim(monkeypatch)


@pytest.fixture
def go(sim, tmp_path):
    def go(order=None):
        if order is not None:
            return gate_all.run_all(sim.steps(), sim, tmp_path / "gate.json", order)
        return gate_all.run_all(sim.steps(), sim, tmp_path / "gate.json")
    return go


BASE = [("fake", "connected")]


def test_every_case_but_the_shutdowns_runs(sim, go):
    go()
    ran = [j["play"] for j in sim.jobs]
    want = {f"gate-{k}-{c}" for k in gate.KINDS for c in ("connected", "window-early", "window-mid", "network-early", "network-mid")}
    assert set(ran) == want | {"gate-gpu-connected-2"} and len(ran) == len(set(ran))
    assert all(r.verdict in ("pass", "not run") for r in sim.rows())
    assert {r.case for r in sim.rows() if r.verdict == "not run"} == {"shutdown-early", "shutdown-mid"}


def test_the_connected_runs_come_first(sim, go):
    go()
    plays = [j["play"] for j in sim.jobs]
    assert plays[:3] == ["gate-fake-connected", "gate-gpu-connected", "gate-gpu-connected-2"]


def test_one_job_at_a_time(sim, go):
    go()
    for a, b in zip(sim.jobs, sim.jobs[1:]):
        assert b["t"] >= a["t"] + 190


def test_a_connected_case_is_followed_to_its_end(sim, go):
    go(BASE)
    assert [e[0] for e in sim.events] == ["start", "follow"]


@pytest.mark.parametrize("case, earliest, latest", [("network-early", 0, 15), ("network-mid", 80, 100)])
def test_the_wifi_goes_off_when_the_case_says_and_stays_off_past_the_end(sim, go, case, earliest, latest):
    go([*BASE, ("fake", case)])
    job = sim.latest(f"gate-fake-{case}")
    off = [e[1] for e in sim.events if e[0] == "off"][-1]
    on = [e[1] for e in sim.events if e[0] == "on"][-1]
    assert earliest <= off - job["t"] <= latest
    assert on >= job["t"] + 190 and sim.asked_while_off > 5 and not sim.offline


@pytest.mark.parametrize("case, earliest, latest, follow", [("window-early", 0, 15, False), ("window-mid", 80, 100, True)])
def test_the_window_closes_when_the_case_says(sim, go, case, earliest, latest, follow):
    go([*BASE, ("fake", case)])
    job = sim.latest(f"gate-fake-{case}")
    assert [e for e in sim.events if e[0] == "open"][0][1:4] == ("fake", case, follow)
    closed = [e[1] for e in sim.events if e[0] == "close"][0]
    assert earliest <= closed - job["t"] <= latest


# --- a disconnect that did not happen must not count ---

def test_the_wifi_is_tried_before_any_job_starts(sim, go):
    sim.wifi_works = False
    with pytest.raises(SetupError, match="cable"):
        go()
    assert sim.jobs == [] and not sim.offline


def test_wifi_that_does_not_come_back_is_found_before_any_job_starts(sim, go):
    sim.reconnects = False
    with pytest.raises(SetupError, match="turn the Wi-Fi on"):
        go()
    assert sim.jobs == []


def test_no_wifi_case_left_means_the_wifi_is_left_alone(sim, go):
    go([*BASE, ("fake", "window-early")])
    assert not [e for e in sim.events if e[0] in ("off", "on")]


def failed(sim, go, order, match):
    with pytest.raises(SetupError, match=match):
        go(order)
    assert sim.jobs[-1]["state"] == "stopped", "an unconfirmed disconnect could count as a pass"
    assert not sim.offline


def test_wifi_that_stays_on_fails_the_case(sim, go, monkeypatch):
    monkeypatch.setattr(gate_all, "try_wifi", lambda *a: None)
    sim.wifi_works = False
    failed(sim, go, [*BASE, ("fake", "network-early")], "still answers")


def test_wifi_that_returns_while_the_job_runs_fails_the_case(sim, go, monkeypatch):
    monkeypatch.setattr(gate_all, "try_wifi", lambda *a: None)
    sim.wifi_returns_after = 60
    failed(sim, go, [*BASE, ("fake", "network-early")], "came back")


def test_wifi_that_returns_after_the_job_ended_is_fine(sim, go, monkeypatch):
    monkeypatch.setattr(gate_all, "try_wifi", lambda *a: None)
    sim.wifi_returns_after = 215
    go([*BASE, ("fake", "network-early")])
    assert sim.jobs[-1]["state"] == "done"


def test_a_window_that_does_not_close_fails_the_case(sim, go):
    sim.window_closes = False
    failed(sim, go, [*BASE, ("fake", "window-mid")], "did not close")


def test_a_window_that_closed_by_itself_fails_the_case(sim, go):
    real = sim.open

    def open_(*a):
        h = real(*a)
        sim.window = None
        return h
    sim.open = open_
    failed(sim, go, [*BASE, ("fake", "window-mid")], "closed by itself")


def test_a_window_that_starts_no_job_fails(sim, go):
    sim.window_opens = False
    with pytest.raises(SetupError, match="no job"):
        go([*BASE, ("fake", "window-early")])


def test_a_job_that_ended_before_the_disconnect_fails(sim, go, monkeypatch):
    monkeypatch.setattr(gate, "SECONDS", 100)            # mid-run is then at 200 s, after the job's 190
    with pytest.raises(SetupError, match="before the disconnect"):
        go([*BASE, ("fake", "window-mid")])
    assert not [e for e in sim.events if e[0] == "close"]


# --- failures stop it, and it can start again ---

@pytest.mark.parametrize("change, words", [({"then": "failed"}, "failed"), ({"pub": False}, "not published")])
def test_a_job_that_ends_badly_stops_the_run(sim, go, change, words):
    sim.values[("job", "fake", "window-early")] = change
    with pytest.raises(SetupError, match=words):
        go([*BASE, ("fake", "window-early"), ("fake", "window-mid")])
    assert len(sim.jobs) == 2


def test_a_different_result_stops_the_run(sim, go):
    sim.values["gate-fake-window-early"] = "other"
    with pytest.raises(SetupError, match="differs"):
        go([*BASE, ("fake", "window-early"), ("fake", "window-mid")])
    assert len(sim.jobs) == 2


def test_starting_again_skips_what_passed(sim, go):
    order = [*BASE, ("fake", "window-early"), ("fake", "window-mid")]
    sim.values[("job", "fake", "window-mid")] = {"then": "failed"}
    with pytest.raises(SetupError):
        go(order)
    del sim.values[("job", "fake", "window-mid")]
    go(order)
    assert [j["play"] for j in sim.jobs] == ["gate-fake-connected", "gate-fake-window-early", "gate-fake-window-mid",
                                             "gate-fake-window-mid"]


def test_a_case_the_runner_did_not_see_is_run_again(sim, go):
    """A done and published job says nothing about whether the laptop ever disconnected."""
    sim.start("fake", "window-early")
    sim.now += 200
    go([*BASE, ("fake", "window-early")])
    assert [j["play"] for j in sim.jobs].count("gate-fake-window-early") == 2


def test_a_newer_run_of_a_passed_case_is_run_again(sim, go):
    order = [*BASE, ("fake", "window-early")]
    go(order)
    sim.start("fake", "window-early")
    sim.now += 200
    go(order)
    assert [j["play"] for j in sim.jobs].count("gate-fake-window-early") == 3


def test_ctrl_c_stops_the_job_and_turns_the_wifi_on(sim, go):
    sim.interrupt_at = 300                                # the Wi-Fi case, while off
    with pytest.raises(KeyboardInterrupt):
        go([*BASE, ("fake", "network-early")])
    assert not sim.offline and sim.jobs[-1]["state"] == "stopped"
    go([*BASE, ("fake", "network-early")])
    assert [j["play"] for j in sim.jobs] == ["gate-fake-connected", "gate-fake-network-early", "gate-fake-network-early"]


def test_a_damaged_progress_file_is_refused(go, tmp_path):
    (tmp_path / "gate.json").write_text("{")
    with pytest.raises(SetupError, match="gate.json"):
        go()


def test_a_running_job_is_not_disturbed(sim, go):
    sim.start("fake", "window-mid")
    with pytest.raises(SetupError, match="is running"):
        go()
    assert len(sim.jobs) == 1 and sim.jobs[0]["state"] == "running" and not [e for e in sim.events if e[0] == "off"]


# --- through the command, with real jobs ---

@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not on PATH")
def test_the_command_runs_real_jobs(tmp_path, monkeypatch, capsys):
    from tests.test_remote_cli import Bench
    b = Bench(tmp_path)

    class Cable:
        off = False

        def call(self, *a):
            if self.off:
                raise tr.Unreachable("the PC does not answer.")
            return b.t.call(*a)

        def put(self, *a): b.t.put(*a)
        def get(self, *a): b.t.get(*a)

    cable = Cable()

    class FakeLaptop:
        def __init__(self, wifi): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def wifi_off(self): cable.off = True
        def wifi_on(self): cable.off = False

    monkeypatch.setattr(gate, "SECONDS", 1)
    monkeypatch.setattr(gate, "EXTRA_FILES", {
        "imageio_ffmpeg.py": f"def get_ffmpeg_exe():\n    return {shutil.which('ffmpeg')!r}\n"})
    for k, v in {"EARLY": 0, "MARGIN": 12, "STEP": 0.2, "ORDER": [*BASE, ("fake", "network-early")],
                 "Laptop": FakeLaptop}.items():
        monkeypatch.setattr(gate_all, k, v)
    try:
        assert b("gate", "run-all", t=cable) == 0
        out = capsys.readouterr().out
        assert [j["play"]["name"] for j in b.jobs()] == ["gate-fake-connected", "gate-fake-network-early"]
        assert all(j["state"] == "done" and j["published"] for j in b.jobs())
        assert "shutdown-early" in out and "by hand" in out
        assert set(json.loads((b.results / "gate.json").read_text())) == {"fake connected", "fake network-early"}
        assert b("gate", "run-all", t=cable) == 0 and len(b.jobs()) == 2
    finally:
        b.run.cleanup()


# --- the real laptop ---

def test_the_runner_is_for_windows_only(monkeypatch):
    monkeypatch.setattr(gate_all, "WINDOWS", False)
    with pytest.raises(SetupError, match="Windows"):
        gate_all.Laptop(None).__enter__()


class Netsh:
    """Answers for PowerShell and netsh, by the words in the command."""

    def __init__(self, monkeypatch, adapters, profiles):
        self.adapters, self.profiles, self.ran = adapters, profiles, []
        monkeypatch.setattr(gate_all, "_tool", self.tool)

    def tool(self, argv):
        self.ran.append(argv)
        if argv[0] == "powershell":
            return 0, json.dumps(self.adapters)
        if "show" in argv:
            return (0 if argv[argv.index("profile") + 1] in {f"name={p}" for p in self.profiles} else 1), ""
        return 0, ""


@pytest.mark.parametrize("network, saved", [("Home", "Home"), ("Home 2", "Home"), ("Sam’s phone", "Sam’s phone")])
def test_the_wifi_is_reconnected_by_its_saved_name(monkeypatch, network, saved):
    n = Netsh(monkeypatch, [{"adapter": "Wi-Fi", "network": network}], [saved])
    laptop = gate_all.Laptop(None)
    laptop.wifi_off()
    laptop.wifi_on()
    assert n.ran[-2:] == [["netsh", "wlan", "disconnect", "interface=Wi-Fi"],
                          ["netsh", "wlan", "connect", f"name={saved}", "interface=Wi-Fi"]]


def test_a_named_wifi_wins(monkeypatch):
    n = Netsh(monkeypatch, [{"adapter": "Wi-Fi", "network": "Home"}], ["Home", "Guest"])
    laptop = gate_all.Laptop("Guest")
    laptop.wifi_off()
    laptop.wifi_on()
    assert "name=Guest" in n.ran[-1]


@pytest.mark.parametrize("adapters, words", [([], "not on Wi-Fi"), ([{"adapter": "Wi-Fi", "network": "Cafe"}], "--wifi")])
def test_wifi_it_could_not_reconnect_is_never_turned_off(monkeypatch, adapters, words):
    n = Netsh(monkeypatch, adapters, ["Home"])
    with pytest.raises(SetupError, match=words):
        gate_all.Laptop(None).wifi_off()
    assert not [a for a in n.ran if "disconnect" in a]


def test_turning_the_wifi_on_tries_again_until_windows_accepts(monkeypatch):
    n = Netsh(monkeypatch, [{"adapter": "Wi-Fi", "network": "Home"}], ["Home"])
    laptop = gate_all.Laptop(None)
    laptop.wifi_off()
    answers, real = [1, 1, 0], n.tool
    monkeypatch.setattr(gate_all, "sleep", lambda s: None)
    monkeypatch.setattr(gate_all, "_tool", lambda a: (answers.pop(0), "") if "connect" in a else real(a))
    laptop.wifi_on()
    assert answers == []


@pytest.mark.slow
@pytest.mark.skipif(os.name != "nt", reason="Windows console windows")
def test_a_real_window_runs_both_commands_and_closes_with_everything_in_it(tmp_path, monkeypatch):
    folder = tmp_path / "a folder"                          # spaces, and a path at the very end of the line
    folder.mkdir()
    pid, first, script = folder / "pid.txt", folder / "first.py", folder / "wait.py"
    first.write_text("print('first')\n")
    script.write_text(f"import os, time\nopen({str(pid)!r}, 'w').write(str(os.getpid()))\ntime.sleep(120)\n")
    monkeypatch.setattr(gate_all, "_window_line", lambda kind, case, follow:
                        f'"{sys.executable}" "{first}" && "{sys.executable}" "{script}"')
    laptop = gate_all.Laptop(None)
    handle = laptop.open("fake", "window-mid", True)
    from tests.remote_fakes import wait_for
    wait_for(lambda: pid.exists() and pid.read_text())
    child = pid.read_text()
    assert laptop.is_open(handle)
    assert laptop.close(handle) is True and not laptop.is_open(handle)
    listed = subprocess.run(["tasklist", "/fi", f"pid eq {child}", "/nh"], capture_output=True, text=True).stdout
    assert child not in listed


def test_the_window_runs_the_command_and_then_the_log():
    line = gate_all._window_line("gpu", "window-mid", True)
    assert "-m nfl_gsplat.remote gate run gpu window-mid" in line and line.endswith("-m nfl_gsplat.remote logs -f")
    assert "logs" not in gate_all._window_line("gpu", "window-early", False)


def test_a_real_run_all_starts_from_the_command_line():
    a = cli._parser().parse_args(["gate", "run-all", "--wifi", "Home"])
    assert a.what == "run-all" and a.wifi == "Home"
