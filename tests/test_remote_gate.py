"""Remote runs: the disconnect gate and its stand-in job."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from nfl_gsplat.remote import cli, gate
from tests.remote_fakes import wait_for
from tests.test_remote_cli import Bench

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not on PATH")
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def b(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "sleep", lambda s: None)
    monkeypatch.setattr(gate, "SECONDS", 1)
    # The stand-in asks the PC's Python for ffmpeg; this machine's may lack the package.
    monkeypatch.setattr(gate, "EXTRA_FILES", {
        "imageio_ffmpeg.py": f"def get_ffmpeg_exe():\n    return {shutil.which('ffmpeg')!r}\n"})
    bench = Bench(tmp_path)
    yield bench
    bench.run.cleanup()


def result(job):
    return json.loads((Path(job["run_dir"]) / "result.json").read_text())


def test_the_stand_in_goes_through_the_real_path(b, capsys):
    assert b("gate", "run", "fake", "connected") == 0
    out = capsys.readouterr().out
    job = b.done()
    assert job["state"] == "done", (b.pc.root / "jobs" / job["id"] / "log.txt").read_text()
    assert job["play"]["name"] == "gate-fake-connected" and job["published"] is True
    assert job["stages"] == ["one", "two", "three", "hifi"]
    assert job["checks"] == "passed" and len(result(job)["value"]) == 64
    assert job["id"] in out and "leave this window open" in out.lower()


def test_the_same_code_gives_the_same_result_every_time(b):
    b("gate", "run", "fake", "connected")
    first = b.done()
    b("gate", "run", "fake", "window-early")
    second = b.done()
    assert first["id"] != second["id"] and first["run_dir"] != second["run_dir"]
    assert result(first) == result(second) and first["snapshot"] == second["snapshot"]


def test_running_a_case_again_is_a_new_run(b):
    b("gate", "run", "fake", "connected")
    b.done()
    assert b("gate", "run", "fake", "connected") == 0
    assert len(b.jobs()) == 2 and b.done()["state"] == "done"


def test_resume_continues_an_interrupted_case(b):
    from tests.test_remote_jobs import kill_worker
    gate.SECONDS = 20
    b("gate", "run", "fake", "power")
    first = b.jobs()[-1]["id"]
    wait_for(lambda: b.pc.read_job(first)["child"])
    kill_worker(b.pc.read_job(first))
    wait_for(lambda: not b.pc.is_locked("gpu"))
    assert b("gate", "run", "fake", "power", "--resume") == 0
    assert b.jobs()[-1]["resumes"] == first
    b("stop")
    b.done()


@pytest.mark.parametrize("argv", [["fake", "nope"], ["nope", "connected"]])
def test_unknown_kinds_and_cases_are_refused(b, argv):
    with pytest.raises(SystemExit):
        b("gate", "run", *argv)


def test_the_gpu_kind_uses_the_gpu_or_fails_loudly(b):
    torch = pytest.importorskip("torch")
    b("gate", "run", "gpu", "connected")
    job = b.done()
    log = (b.pc.root / "jobs" / job["id"] / "log.txt").read_text()
    if torch.cuda.is_available():
        assert job["state"] == "done" and 0 < result(job)["value"] < 10
    else:
        assert job["state"] == "failed" and "needs CUDA" in log


def test_weights_in_the_checkout_survive_a_stand_in_run(b):
    """The stand-in is another project in the same checkout; it must not clean the real one's downloads."""
    b("run", "fake-play")
    b.done()
    (b.pc.root / "checkout" / "yolov8m.pt").write_bytes(b"downloaded")
    b("gate", "run", "fake", "connected")
    b.done()
    assert (b.pc.root / "checkout" / "yolov8m.pt").read_bytes() == b"downloaded"


def test_a_real_run_still_works_after_a_stand_in(b):
    b("gate", "run", "fake", "connected")
    b.done()
    b("run", "fake-play")
    job = b.done()
    assert job["state"] == "done" and not (b.pc.root / "checkout" / "stage.py").exists()


def test_the_stand_in_touches_nothing_of_the_owners(b):
    def state():
        def git(*a):
            return subprocess.run(["git", *a], cwd=b.run.repo, capture_output=True, check=True).stdout
        return git("for-each-ref"), git("status", "--porcelain"), sorted(p.name for p in b.run.data.rglob("*"))
    before = state()
    b("gate", "run", "fake", "connected")
    b.done()
    assert state() == before


def test_the_stand_in_publishes_no_made_up_measures(b):
    b("gate", "run", "fake", "connected")
    job = b.done()
    assert json.loads((b.pc.root / "jobs" / job["id"] / "measures.json").read_text()) == {"missing": True}


def test_every_stand_in_file_is_sent_with_unix_line_endings():
    files = gate.files("fake")
    assert {"scripts/pipeline_play.sh", "scripts/05k_render_hifi.py", "stage.py", ".gitignore", "kind.txt"} <= set(files)
    assert all("\r" not in text for text in files.values())
    assert files[".gitignore"].replace("\r", "") == (REPO / ".gitignore").read_text(encoding="utf-8").replace("\r", "")


# --- judging ---

def job(case, kind="fake", state="done", published=True, jid="20261130-010203-abcdef0"):
    return {"id": jid, "play": f"gate-{kind}-{case}", "state": state, "published": published}


ALL = ["window-early", "window-mid", "network-early", "network-mid", "shutdown-early", "shutdown-mid"]


def table(jobs, values):
    return gate.judge(jobs, lambda j: values.get(j["play"], "same"))


def test_nothing_run_is_not_a_pass():
    rows, passed = gate.judge([], lambda j: None)
    assert passed is False
    assert {(r.kind, r.case) for r in rows} == {(k, c) for k in ("fake", "gpu") for c in
                                               ([*ALL, "connected"] + (["connected-2"] if k == "gpu" else []))}
    assert all(r.verdict == "not run" for r in rows)


def full(value_fake="same", value_gpu=1.0):
    jobs = [job(c, k) for k in ("fake", "gpu") for c in [*ALL, "connected"]] + [job("connected-2", "gpu")]
    return jobs, {j["play"]: value_gpu if "-gpu-" in j["play"] else value_fake for j in jobs}


def test_everything_matching_passes():
    jobs, values = full()
    rows, passed = table(jobs, values)
    assert passed is True and {r.verdict for r in rows} == {"pass"}


@pytest.mark.parametrize("change, words", [({"state": "failed"}, "failed"), ({"state": "interrupted"}, "interrupted"),
                                           ({"state": "running"}, "running"), ({"published": False}, "not published")])
def test_a_job_that_did_not_end_well_fails_the_gate(change, words):
    jobs, values = full()
    jobs[0].update(change)
    rows, passed = table(jobs, values)
    assert passed is False
    assert words in next(r for r in rows if (r.kind, r.case) == ("fake", "window-early")).verdict


def test_a_different_fake_result_fails():
    jobs, values = full()
    values["gate-fake-network-mid"] = "other"
    rows, passed = table(jobs, values)
    assert passed is False
    assert "differs" in next(r for r in rows if (r.kind, r.case) == ("fake", "network-mid")).verdict


@pytest.mark.parametrize("value, ok", [(1.00005, True), (1.01, False), (float("nan"), False), (None, False)])
def test_gpu_results_are_compared_with_the_connected_runs(value, ok):
    jobs, values = full()
    values["gate-gpu-shutdown-mid"] = value
    assert table(jobs, values)[1] is ok


def test_a_wider_spread_between_connected_gpu_runs_is_allowed_for():
    jobs, values = full()
    values["gate-gpu-connected-2"] = 1.02
    values["gate-gpu-window-mid"] = 1.015
    assert table(jobs, values)[1] is True
    values["gate-gpu-window-mid"] = 1.05
    assert table(jobs, values)[1] is False


def test_the_newest_run_of_a_case_counts():
    jobs, values = full()
    worse = {**jobs[0], "id": "20261130-020203-abcdef0", "state": "failed"}
    assert table([*jobs, worse], values)[1] is False
    assert table([{**jobs[0], "id": "20261130-000000-abcdef0", "state": "failed"}, *jobs], values)[1] is True


def test_a_case_cannot_be_judged_before_its_connected_run():
    rows, passed = table([job("window-early")], {})
    assert passed is False
    assert "connected" in next(r for r in rows if (r.kind, r.case) == ("fake", "window-early")).verdict


def test_check_reads_the_results_from_the_pc(b, capsys):
    b("gate", "run", "fake", "connected")
    b.done()
    b("gate", "run", "fake", "window-early")
    b.done()
    capsys.readouterr()
    assert b("gate", "check") == 1                           # not every case has run
    out = capsys.readouterr().out
    assert "window-early" in out and "pass" in out and "not run" in out and "NOT passed" in out


def test_every_case_tells_you_what_to_do():
    for case in gate.CASES:
        assert len(gate.CASES[case]) > 20


def test_the_stand_in_commit_does_not_depend_on_the_clock(b):
    """--resume, typed later, must reach the same snapshot."""
    with gate.project("fake", "power") as p:
        when = subprocess.run(["git", "log", "-1", "--format=%cI %aI"], cwd=p.repo, capture_output=True, text=True, check=True)
    assert when.stdout.split() == ["2026-01-01T00:00:00Z"] * 2 or when.stdout.split() == ["2026-01-01T00:00:00+00:00"] * 2
