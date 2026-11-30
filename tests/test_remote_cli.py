"""Remote runs: the commands, end to end against a fake PC."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote import cli
from nfl_gsplat.remote import transport as tr
from nfl_gsplat.remote.config import RemoteConfig
from tests.remote_fakes import FakeRun, LocalTransport, fake_pc, wait_for

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not on PATH")

PLAY = """\
game: g
play: play_001
sideline: s.mp4
endzone: e 1.mp4
los_yards: 24
from_paint: true
options: {RED: KC}
"""


class Off:
    """A PC that is off."""

    def call(self, command, payload=None): raise tr.Unreachable("the PC does not answer.")
    put = get = prepare = call


class Bench:
    def __init__(self, tmp_path, **settings):
        self.bare = tmp_path / "results.git"
        self.bare.mkdir()
        subprocess.run(["git", "init", "-q", "--bare"], cwd=self.bare, check=True)
        settings.setdefault("results_url", str(self.bare))
        self.pc = fake_pc(tmp_path, **settings)
        self.t = LocalTransport(self.pc.root)
        self.run = FakeRun(tmp_path, self.pc, self.t)
        plays = tmp_path / "plays"
        plays.mkdir()
        (plays / "fake-play.yaml").write_text(PLAY)
        self.results = tmp_path / "my-results"
        self.ctx = cli.Context(RemoteConfig("nflpc", str(self.pc.root), sys.executable, self.results, str(self.bare)),
                               self.t, self.run.settings, self.run.repo, plays, self.run.listing)

    def __call__(self, *argv, t=None):
        self.ctx.transport = t or self.t
        return cli.main(list(argv), self.ctx)

    def jobs(self):
        return self.pc.jobs()

    def done(self):
        return self.run.finish(self.jobs()[-1]["id"])


@pytest.fixture
def b(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "sleep", lambda s: None)
    bench = Bench(tmp_path)
    yield bench
    bench.run.cleanup()


def test_run_sends_confirms_and_starts(b, capsys):
    b.run.edit("label.txt", "edited\n")
    assert b("run", "fake-play") == 0
    out = capsys.readouterr().out
    job = b.jobs()[0]
    assert job["id"] in out and job["snapshot"][:7] in out
    assert "1 edited file" in out and "2 files sent" in out and "confirmed" in out
    assert b.done()["state"] == "done"


def test_a_second_run_resends_nothing(b, capsys):
    b("run", "fake-play")
    b.done()
    capsys.readouterr()
    assert b("run", "fake-play", "--again") == 0
    assert "0 files sent" in capsys.readouterr().out
    assert b.done()["run_dir"].endswith("-2")


def test_run_stops_before_starting_when_the_pc_has_different_hashes(b, capsys):
    real = b.t.put
    b.t.put = lambda local, remote: (b.pc.root / remote).write_bytes(b"cut short") if remote.endswith(".part") else real(local, remote)
    assert b("run", "fake-play") == 1
    assert "does not match its hash" in capsys.readouterr().err
    assert b.jobs() == []


def test_run_says_at_once_that_a_job_is_running(b, capsys):
    b.run.hold("one")
    b("run", "fake-play")
    b.t.put = lambda *a: pytest.fail("sent files under a running job")
    assert b("run", "fake-play") == 1
    assert b.jobs()[0]["id"] in capsys.readouterr().err


def test_run_needs_the_same_agent(b, capsys, monkeypatch):
    monkeypatch.setattr(tr, "agent_version", lambda: "newer")
    assert b("run", "fake-play") == 1
    assert "remote install" in capsys.readouterr().err


def test_status_shows_jobs_and_free_space(b, capsys):
    b("run", "fake-play")
    b.done()
    capsys.readouterr()
    assert b("status") == 0
    out = capsys.readouterr().out
    assert b.jobs()[0]["id"] in out and "done" in out and "GB free" in out


def test_status_and_fetch_work_from_github_with_the_pc_off(b, capsys):
    b("run", "fake-play")
    job = b.done()
    capsys.readouterr()
    assert b("status", t=Off()) == 0
    out = capsys.readouterr().out
    assert job["id"] in out and "done" in out and "GitHub" in out
    assert b("fetch", t=Off()) == 0
    got = b.results / f"fake-play__{job['id']}"
    assert sorted(p.name for p in got.iterdir()) == ["README.md", "measures.json", "render.mp4"]
    assert (got / "render.mp4").read_bytes() == (b.pc.root / "jobs" / job["id"] / "public_720.mp4").read_bytes()


def test_reading_github_never_touches_the_owners_repository(b):
    b("run", "fake-play")
    b.done()
    def refs():
        return subprocess.run(["git", "for-each-ref"], cwd=b.run.repo, capture_output=True, check=True).stdout
    before = refs()
    b("fetch", t=Off())
    assert refs() == before


def test_fetch_checks_hashes_and_keeps_no_partial_file(b, capsys, tmp_path):
    b("run", "fake-play")
    job = b.done()
    w = tmp_path / "w"
    subprocess.run(["git", "clone", "-q", "-b", f"results/{job['id']}", str(b.bare), str(w)], check=True)
    (w / "render.mp4").write_bytes(b"something else")
    subprocess.run(["git", "-c", "user.name=o", "-c", "user.email=o@example.invalid", "commit", "-qam", "x"], cwd=w, check=True)
    subprocess.run(["git", "push", "-q"], cwd=w, check=True)
    assert b("fetch") == 1
    assert "render.mp4" in capsys.readouterr().err
    got = b.results / f"fake-play__{job['id']}"
    assert not (got / "render.mp4").exists() and not list(got.glob("*.part"))


def test_fetch_with_nothing_published_says_so(b, capsys):
    assert b("fetch") == 1
    assert "no results" in capsys.readouterr().err


def test_fetch_from_pc_brings_the_footage_render_and_data_but_no_frames(b, capsys):
    b.run.edit("label.txt", "edited\n")
    b("run", "fake-play")
    job = b.done()
    (Path(job["run_dir"]) / "sideline.mp4").write_bytes(b"clip copy")
    assert b("fetch", "--from-pc") == 0
    got = b.results / f"fake-play__{job['id']}" / "pc"
    names = {p.relative_to(got).as_posix() for p in got.rglob("*") if p.is_file()}
    assert {"run/render_hifi/play.mp4", "run/tracks.parquet", "run/cameras.npz", "job/log.txt", "job/job.json",
            "job/changes.patch", "job/measures.json", "job/public_720.mp4"} <= names
    assert any(n.startswith("job/diag/") for n in names)
    assert not any("frame_" in n or n.endswith("sideline.mp4") for n in names)
    assert (got / "run/render_hifi/play.mp4").read_text().strip() == "footage render"
    assert list((b.pc.root / "outgoing").iterdir()) == []
    b.t.get = lambda *a: pytest.fail("copied a file it already has")
    assert b("fetch", "--from-pc") == 0


def test_fetch_from_pc_checks_hashes(b, capsys):
    b("run", "fake-play")
    b.done()
    b.t.get = lambda remote, local: Path(local).write_bytes(b"damaged")
    assert b("fetch", "--from-pc") == 1
    assert "hash" in capsys.readouterr().err
    assert [p for p in b.results.rglob("*") if p.is_file()] == []


def test_fetch_from_pc_waits_for_the_job(b, capsys):
    b.run.hold("one")
    b("run", "fake-play")
    assert b("fetch", "--from-pc") == 1
    assert "running" in capsys.readouterr().err


@pytest.mark.parametrize("path", ["run/../../../pc.json", "../pc.json", "job/../../../pc.json", "run/nope"])
def test_the_pc_offers_only_the_jobs_own_files(b, path):
    b("run", "fake-play")
    job = b.done()
    with pytest.raises(SetupError):
        b.t.call("offer", {"job": job["id"], "path": path})


def test_logs_prints_the_log(b, capsys):
    b("run", "fake-play")
    b.done()
    capsys.readouterr()
    assert b("logs") == 0
    assert "stage one" in capsys.readouterr().out


def test_ctrl_c_in_logs_leaves_the_job_running(b, capsys, monkeypatch):
    b.run.hold("two")
    b("run", "fake-play")
    def interrupt(s): raise KeyboardInterrupt
    monkeypatch.setattr(cli, "sleep", interrupt)
    assert b("logs", "-f") == 0
    assert "still running" in capsys.readouterr().out
    assert b.pc.is_locked("gpu")


def test_following_ends_with_the_job(b, capsys):
    b("run", "fake-play")
    assert b("logs", "-f") == 0
    assert "PLAY DONE" in capsys.readouterr().out


def test_stop_stops_the_running_job(b, capsys):
    b.run.hold("one")
    b("run", "fake-play")
    assert b("stop") == 0
    assert b.done()["state"] == "stopped"
    assert b("stop") == 1
    assert "no job is running" in capsys.readouterr().err


def test_publish_retries_the_last_job(b, tmp_path, capsys):
    b.bare.rename(tmp_path / "away")
    b("run", "fake-play")
    assert b.done()["published"] is False
    (tmp_path / "away").rename(b.bare)
    assert b("publish") == 0
    assert b.jobs()[-1]["published"] is True


def test_down_refuses_while_a_job_runs(b, capsys):
    b.run.hold("one")
    b("run", "fake-play")
    for argv in (["down"], ["down", "--anyway"]):
        assert b(*argv) == 1
        assert "running" in capsys.readouterr().err


def test_down_refuses_while_a_result_is_unpublished(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "sleep", lambda s: None)
    flag = tmp_path / "shut"
    b = Bench(tmp_path, shutdown_cmd=[sys.executable, "-c", f"open({str(flag)!r}, 'w')"])
    b.bare.rename(tmp_path / "away")
    b("run", "fake-play")
    b.done()
    assert b("down") == 1
    assert "remote publish" in capsys.readouterr().err and not flag.exists()
    assert b("down", "--anyway", t=OffAfter(b.t, "shutdown")) == 0
    wait_for(flag.exists)


class OffAfter:
    """The PC, until one command; then it is off."""

    def __init__(self, t, last):
        self.t, self.last, self.off = t, last, False

    def call(self, command, payload=None):
        if self.off:
            raise tr.Unreachable("off")
        self.off = command == self.last
        return self.t.call(command, payload)


def test_down_tells_you_to_wait_before_using_the_plug(b, capsys):
    assert b("down", t=OffAfter(b.t, "shutdown")) == 0
    out = capsys.readouterr().out
    assert "another minute" in out and "plug" in out


def test_down_says_when_the_pc_still_answers(b, capsys):
    assert b("down") == 1
    assert "still answers" in capsys.readouterr().err


class Slow:
    def __init__(self, t, fails):
        self.t, self.fails = t, fails

    def call(self, command, payload=None):
        self.fails -= 1
        if self.fails >= 0:
            raise tr.Unreachable("the PC does not answer.")
        return self.t.call(command, payload)


def test_up_waits_and_gives_up_with_the_next_thing_to_check(b, capsys):
    assert b("up", t=Slow(b.t, 3)) == 0
    assert "answers" in capsys.readouterr().out
    assert b("up", t=Off()) == 1
    err = capsys.readouterr().err
    assert "Alexa" in err and "Restore on AC" in err


def test_install_sets_up_an_empty_pc_then_keeps_its_settings(b, capsys, tmp_path):
    shutil.rmtree(b.pc.root)
    assert b("install") == 0
    out = capsys.readouterr().out
    assert "pc.json" in out
    template = json.loads((b.pc.root / "pc.json").read_text())
    assert template["deploy_key"] is None
    (b.pc.root / "pc.json").write_text(json.dumps({**template, "min_free_gb": 33}))
    (b.pc.root / "agent.pyz").write_bytes(b"an older agent")
    assert b("install") == 0
    assert json.loads((b.pc.root / "pc.json").read_text())["min_free_gb"] == 33
    assert tr.require_agent(b.t)


def test_the_template_is_valid_once_its_paths_exist(b):
    shutil.rmtree(b.pc.root)
    b("install")
    from nfl_gsplat.remote.pc.store import AgentError, Store
    try:
        Store(b.pc.root).settings  # noqa: B018
    except AgentError as e:
        assert "full path" in str(e)            # on Linux the Windows examples are not absolute


def test_install_refuses_while_a_job_runs(b, capsys):
    b.run.hold("one")
    b("run", "fake-play")
    before = (b.pc.root / "agent.pyz").read_bytes()
    b.t.put = lambda *a: pytest.fail("replaced the agent under a running job")
    assert b("install") == 1
    assert "running" in capsys.readouterr().err
    assert (b.pc.root / "agent.pyz").read_bytes() == before


def test_every_error_is_one_line_with_a_fix_not_a_traceback(b, capsys):
    for argv in (["run", "no-such-play"], ["publish", "bad-id"], ["logs", "20200101-000000-abcdef0"]):
        assert b(*argv) == 1
        err = capsys.readouterr().err.strip()
        assert err.startswith("remote: ") and "\n" not in err and "Traceback" not in err


def test_the_pc_being_off_says_what_to_do(b, capsys):
    assert b("run", "fake-play", t=Off()) == 1
    assert "remote up" in capsys.readouterr().err


def test_help_lists_the_commands(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    assert all(c in out for c in ("install", "up", "down", "run", "status", "logs", "fetch", "publish", "stop"))


def test_the_module_runs():
    r = subprocess.run([sys.executable, "-m", "nfl_gsplat.remote", "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "run" in r.stdout


def test_ssh_prepare_makes_the_folders(monkeypatch):
    seen = []
    monkeypatch.setattr(tr.subprocess, "run", lambda argv, **kw: seen.append(argv) or subprocess.CompletedProcess(argv, 0, b"", b""))
    tr.SshTransport(RemoteConfig("nflpc", "C:/nflg", "C:/Python311/python.exe", Path("r"), "u")).prepare()
    assert seen[0][-1] == (r"C:\Python311\python.exe" ' -c "import os; '
                           "os.makedirs('C:/nflg/incoming', exist_ok=True)" '"')
