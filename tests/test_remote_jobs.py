"""Remote runs: jobs on the PC that do not depend on the laptop."""
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote import inputs as inp
from nfl_gsplat.remote import snapshot as sn
from tests.remote_fakes import FakeRun, LocalTransport, fake_pc, wait_for

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def pc(tmp_path):
    return fake_pc(tmp_path)


@pytest.fixture
def t(pc):
    return LocalTransport(pc.root)


@pytest.fixture
def run(tmp_path, pc, t):
    r = FakeRun(tmp_path, pc, t)
    yield r
    r.cleanup()


def kill_worker(job):
    """As a crash would: the worker dies with no chance to tidy up."""
    for pid in (job["worker"], job["child"]):
        try:
            if os.name == "nt":
                if pid == job["worker"]:            # only the worker: its whole tree must go with it
                    os.kill(pid, signal.SIGTERM)
            else:
                os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass


def test_a_job_runs_the_snapshots_code_with_the_pc_settings(run, pc, t, monkeypatch):
    monkeypatch.setenv("NFLG_BODY_MODELS", "from-outside")
    monkeypatch.setenv("GRID_PX", "from-outside")
    run.edit("label.txt", "edited on the laptop\n")
    job = run.finish(run.start())
    assert job["state"] == "done", run.log(job)
    d = Path(job["run_dir"])
    assert d.parent == Path(pc.settings["data_root"]) / "all22" / "g"
    assert d.name.startswith(f"play_001__{job['snapshot'][:7]}-")
    env = dict(line.split("=", 1) for line in (d / "env.txt").read_text().splitlines() if "=" in line)
    assert Path(env["NFLG_DATA_ROOT"]) == Path(pc.settings["data_root"])
    assert Path(env["NFLG_THIRD_PARTY"]) == Path(pc.settings["third_party"])
    assert Path(env["NFLG_PY_NFLGSPLAT"]) == Path(env["NFLG_PY_SMPLX"]) == Path(sys.executable)
    assert Path(env["NFLG_DIAG_DIR"]) == pc.root / "jobs" / job["id"] / "diag"
    assert env["RED"] == "KC"
    assert "NFLG_BODY_MODELS" not in env and "GRID_PX" not in env
    assert (d / "label.txt").read_text() == "edited on the laptop\n"
    args = (d / "args.txt").read_text().splitlines()
    assert args[1:] == ["s.mp4", "e 1.mp4", "24", "--from-paint"]
    assert job["exit_code"] == 0 and job["started"] < job["ended"]
    assert job["stages"] == ["one", "two", "hifi"]


def test_fresh_is_never_passed(run):
    job = run.finish(run.start(from_paint=False))
    assert "--fresh" not in (Path(job["run_dir"]) / "args.txt").read_text()
    assert (Path(job["run_dir"]) / "args.txt").read_text().splitlines()[-1] == "24"


def test_start_returns_only_once_the_worker_is_live(run, pc):
    run.hold("one")
    job = pc.read_job(run.start())
    assert pc.is_locked("gpu") and job["state"] == "running" and job["worker"]


def test_the_job_outlives_the_session_that_started_it(run, pc):
    """As Windows SSH does: everything the session started dies with it."""
    run.hold("one")
    req = run.request()
    code = ("import json, subprocess, sys, time; sys.path.insert(0, sys.argv[1])\n"
            "from nfl_gsplat.remote.pc import launch\n"
            "launch.die_together()\n"
            "r = subprocess.run([sys.executable, sys.argv[2], 'start'], input=sys.stdin.buffer.read(), capture_output=True)\n"
            "print(r.stdout.decode().strip().splitlines()[-1], flush=True)\n"
            "time.sleep(60)\n")
    p = subprocess.Popen([sys.executable, "-c", code, str(REPO), str(pc.root / "agent.pyz")], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, start_new_session=os.name != "nt")
    p.stdin.write(json.dumps(req).encode())
    p.stdin.close()
    reply = json.loads(p.stdout.readline())
    assert reply["ok"], reply
    if os.name == "nt":
        p.kill()
    else:
        os.killpg(p.pid, signal.SIGKILL)
    p.wait()
    time.sleep(0.5)
    run.release("one")
    assert run.finish(reply["job"])["state"] == "done"


def test_only_one_job_runs(run, t):
    run.hold("one")
    job = run.start()
    with pytest.raises(SetupError, match=job):
        run.start(again=True)


def test_two_starts_together_start_exactly_one(run, pc, t):
    run.hold("one")
    req = run.request()
    got = []

    def go():
        try:
            got.append(t.call("start", req)["job"])
        except SetupError as e:
            got.append(str(e))

    threads = [threading.Thread(target=go) for _ in range(2)]
    [x.start() for x in threads]
    [x.join() for x in threads]
    assert len(pc.jobs()) == 1
    started = pc.jobs()[0]["id"]
    assert sorted(g == started for g in got) == [False, True]


def test_a_killed_worker_reads_interrupted_and_the_same_run_resumes(run, pc, t):
    run.hold("two")
    first = run.start()
    wait_for(lambda: "one" in pc.read_job(first)["stages"])
    kill_worker(pc.read_job(first))
    wait_for(lambda: not pc.is_locked("gpu"))
    assert t.call("status")["jobs"][0]["state"] == "interrupted"
    run.release("two")
    r = t.call("start", run.request())
    assert r["resumed"] is True and r["job"] != first
    job = run.finish(r["job"])
    assert job["state"] == "done" and job["resumes"] == first
    assert job["run_dir"] == pc.read_job(first)["run_dir"]
    assert (Path(job["run_dir"]) / "ran.txt").read_text().split() == ["one", "two", "hifi"] or \
           (Path(job["run_dir"]) / "ran.txt").read_text().split() == ["one", "two", "two", "hifi"]


def test_a_dead_workers_pipeline_does_not_run_on(run, pc):
    run.hold("two")
    job = run.start()
    wait_for(lambda: run.beats(job) > 2)
    kill_worker(pc.read_job(job))
    run.assert_silent(job)


def test_status_during_a_start_does_not_call_it_interrupted(run, pc, t):
    with pc.lock("start"):                          # a start in progress: the job is written, the worker not yet up
        pc.write_job({"id": "20261130-000000-abcdef0", "state": "running", "stage": None, "play": {"name": "p"}})
        assert t.call("status")["jobs"][0]["state"] == "running"
    assert t.call("status")["jobs"][0]["state"] == "interrupted"


def test_same_code_finished_stops_unless_again(run, t):
    first = run.finish(run.start())
    with pytest.raises(SetupError, match="--again"):
        run.start()
    second = run.finish(run.start(again=True))
    assert second["run_dir"] == first["run_dir"] + "-2"
    third = run.finish(run.start(again=True))
    assert third["run_dir"] == first["run_dir"] + "-3"


def test_changed_code_or_inputs_get_a_new_folder(run):
    dirs = [run.finish(run.start())["run_dir"]]
    run.edit("label.txt", "new code\n")
    dirs.append(run.finish(run.start())["run_dir"])
    run.put_input("all22/g/s.mp4", b"another cut")
    dirs.append(run.finish(run.start())["run_dir"])
    dirs.append(run.finish(run.start(options={"RED": "SF"}))["run_dir"])
    assert len(set(dirs)) == 4


def test_stop_ends_the_whole_tree(run, pc, t):
    run.hold("two")
    job = run.start()
    wait_for(lambda: run.beats(job) > 2)
    t.call("stop", {"job": job})
    assert run.finish(job)["state"] == "stopped"
    run.assert_silent(job)
    assert not pc.is_locked("gpu")


def test_stopping_a_job_that_is_not_running_says_so(run, t):
    job = run.finish(run.start())
    with pytest.raises(SetupError, match="not running"):
        t.call("stop", {"job": job["id"]})


def test_a_stopped_run_resumes(run, t, pc):
    run.hold("two")
    job = run.start()
    wait_for(lambda: "one" in pc.read_job(job)["stages"])
    t.call("stop", {"job": job})
    run.finish(job)
    run.release("two")
    r = t.call("start", run.request())
    assert r["resumed"] and run.finish(r["job"])["state"] == "done"


def test_a_failing_stage_ends_failed_with_its_log(run, t):
    run.fail("two")
    job = run.finish(run.start())
    assert job["state"] == "failed" and job["exit_code"] == 1
    assert job["stages"] == ["one"] and job["failed_after"] == "one"
    assert "stage two" in run.log(job)
    run.unfail("two")
    again = run.finish(run.start())
    assert again["state"] == "done" and again["run_dir"] == job["run_dir"]


def test_the_log_is_read_from_where_you_left_off(run, t):
    job = run.finish(run.start())["id"]
    first = t.call("log", {"job": job, "offset": 0})
    assert "stage one" in first["text"] and first["offset"] > 0
    assert t.call("log", {"job": job, "offset": first["offset"]})["text"] == ""


def test_attachments_are_placed_then_removed_for_the_next_job(run, pc):
    run.edit("art/pic.png", b"attached image")
    job = run.finish(run.start())
    assert (pc.root / "checkout/art/pic.png").read_bytes() == b"attached image"
    assert (Path(job["run_dir"]) / "saw_pic.txt").exists()
    (run.repo / "art/pic.png").unlink()
    run.edit("label.txt", "next\n")
    job = run.finish(run.start())
    assert not (pc.root / "checkout/art/pic.png").exists()
    assert not (Path(job["run_dir"]) / "saw_pic.txt").exists()


def test_files_deleted_on_the_laptop_are_gone_from_the_checkout(run, pc):
    run.edit("extra.txt", "x")
    run.finish(run.start())
    assert (pc.root / "checkout/extra.txt").exists()
    (run.repo / "extra.txt").unlink()
    run.finish(run.start(again=True))
    assert not (pc.root / "checkout/extra.txt").exists()


def test_weights_in_the_checkout_survive_a_code_change(run, pc):
    run.finish(run.start())
    weights = pc.root / "checkout" / "yolov8m.pt"
    weights.write_bytes(b"downloaded")
    run.edit("label.txt", "changed\n")
    run.finish(run.start())
    assert weights.read_bytes() == b"downloaded"


def test_low_disk_space_refuses_to_start(run, pc, t):
    s = json.loads((pc.root / "pc.json").read_text())
    (pc.root / "pc.json").write_text(json.dumps({**s, "min_free_gb": 10 ** 9}))
    with pytest.raises(SetupError, match="GB"):
        run.start()
    assert pc.jobs() == []


def test_a_missing_interpreter_is_named_before_starting(run, pc):
    s = json.loads((pc.root / "pc.json").read_text())
    (pc.root / "pc.json").write_text(json.dumps({**s, "python_smplx": str(pc.root / "nope.exe")}))
    with pytest.raises(SetupError, match="python_smplx"):
        run.start()


def test_inputs_are_checked_again_at_the_start(run, pc, t):
    req = run.request()
    (Path(pc.settings["data_root"]) / "all22/g/s.mp4").write_bytes(b"swapped")
    with pytest.raises(SetupError, match="s.mp4"):
        t.call("start", req)


def test_a_snapshot_that_was_not_sent_is_refused(run, t):
    req = run.request()
    with pytest.raises(SetupError, match="snapshot"):
        t.call("start", {**req, "snapshot": "c" * 40})


@pytest.mark.parametrize("key, value", [("game", "../x"), ("play", "a/b"), ("sideline", "C:/x"), ("game", "")])
def test_play_names_are_checked_on_the_pc_too(run, t, key, value):
    req = run.request()
    req["play"][key] = value
    with pytest.raises(SetupError):
        t.call("start", req)


def test_unknown_options_are_refused_on_the_pc_too(run, t):
    req = run.request()
    req["play"]["options"] = {"PATH": "x"}
    with pytest.raises(SetupError, match="PATH"):
        t.call("start", req)


def test_the_edits_are_kept_with_the_job(run, pc):
    run.edit("label.txt", "edited\n")
    job = run.finish(run.start())
    assert "+edited" in (pc.root / "jobs" / job["id"] / "changes.patch").read_text()


def test_the_fake_uses_the_real_snapshot_and_inputs(run):
    """Guards the fakes: what they send is what `collect` and `make` give."""
    req = run.request()
    assert req["snapshot"] == sn.make(run.repo).sha
    assert {i["path"] for i in req["inputs"]} >= {"all22/g/s.mp4", "all22/g/e 1.mp4"}
    assert inp.Item(**req["inputs"][0])


def test_nothing_inherited_stands_in_for_the_jobs_settings(pc, monkeypatch):
    from nfl_gsplat.remote.pc import worker
    for k in ("NFLG_BODY_MODELS", "GRID_PX", "PYTHONPATH", "GIT_DIR", "RED"):
        monkeypatch.setenv(k, "from-outside")
    monkeypatch.setenv("KEPT", "yes")
    job = {"id": "20261130-010203-abcdef0", "play": {"options": {"RED": "KC"}}}
    env = worker.environment(pc, job)
    assert {k: env.get(k) for k in ("NFLG_BODY_MODELS", "GRID_PX", "PYTHONPATH", "GIT_DIR")} == dict.fromkeys(
        ("NFLG_BODY_MODELS", "GRID_PX", "PYTHONPATH", "GIT_DIR"))
    assert env["RED"] == "KC" and env["KEPT"] == "yes"


def test_an_attachment_the_next_snapshot_ignores_is_still_removed(run, pc):
    run.edit("art/pic.png", b"attached image")
    run.finish(run.start())
    (run.repo / "art/pic.png").unlink()
    run.edit(".gitignore", "*.pt\nart/\n")          # `git clean` leaves ignored files
    run.finish(run.start())
    assert not (pc.root / "checkout/art/pic.png").exists()
