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
    assert job["exit_code"] == 0 and job["started"] <= job["ended"]
    assert job["stages"] == ["one", "two", "hifi"]


def test_fresh_is_never_passed(run):
    job = run.finish(run.start())
    assert "--fresh" not in (Path(job["run_dir"]) / "args.txt").read_text()


@pytest.mark.parametrize("change, named", [({"from_paint": False}, "from_paint"), ({"options": {"SEED_FROM": "x"}}, "SEED_FROM"),
                                           ({"options": {"RED": False}}, "RED")])
def test_what_cannot_work_remotely_is_refused_on_the_pc_too(run, t, change, named):
    req = run.request()
    req["play"].update(change)
    with pytest.raises(SetupError, match=named):
        t.call("start", req)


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
    assert (Path(job["run_dir"]) / "ran.txt").read_text().split() == ["one", "two", "two", "hifi"]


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


# --- after a power cut ---

def _break(path, how):
    if how == "lock":
        (path / "index.lock").touch()
    elif how == "empty index":
        (path / "index").write_bytes(b"")
    elif how == "zeroed index":
        (path / "index").write_bytes(bytes((path / "index").stat().st_size))
    elif how == "empty HEAD":
        (path / "HEAD").write_bytes(b"")


@pytest.mark.parametrize("how", ["lock", "empty index", "zeroed index", "empty HEAD"])
def test_a_checkout_damaged_by_a_power_cut_is_rebuilt(run, pc, how):
    run.finish(run.start())
    weights = pc.root / "checkout" / "yolov8m.pt"
    weights.write_bytes(b"downloaded")
    _break(pc.root / "checkout" / ".git", how)
    run.edit("label.txt", "next\n")
    job = run.finish(run.start())
    assert job["state"] == "done", job["error"]
    assert (Path(job["run_dir"]) / "label.txt").read_text() == "next\n"
    assert weights.read_bytes() == b"downloaded"


@pytest.mark.parametrize("damage", ["empty folder", "empty HEAD", "empty objects"])
def test_damaged_code_storage_is_rebuilt(run, pc, damage):
    import shutil
    run.finish(run.start())
    code = pc.root / "code.git"
    if damage == "empty folder":
        inp_rm(code)
        code.mkdir()
    elif damage == "empty HEAD":
        (code / "HEAD").write_bytes(b"")
    else:
        shutil.copytree(code / "objects", pc.root / "spare")
        for f in (code / "objects").rglob("*"):
            if f.is_file():
                f.chmod(0o666)
                f.write_bytes(b"")
    run.edit("label.txt", "next\n")
    job = run.finish(run.start())
    assert job["state"] == "done", job["error"]


def inp_rm(path):
    from nfl_gsplat.remote.pc.receive import remove_tree
    remove_tree(path)


def test_a_damaged_list_of_attachments_does_not_stop_the_next_job(run, pc):
    run.finish(run.start())
    (pc.root / "placed.json").write_bytes(b"")
    run.edit("label.txt", "next\n")
    assert run.finish(run.start())["state"] == "done"


def test_git_never_acts_on_a_repository_above_the_checkout(run, pc):
    """A broken .git must not make Git climb to another repository and reset that."""
    import subprocess
    above = pc.root
    subprocess.run(["git", "init", "-q"], cwd=above, check=True)
    (above / "theirs.txt").write_text("keep me")
    run.finish(run.start())
    (above / "checkout" / ".git" / "HEAD").write_bytes(b"")
    run.edit("label.txt", "next\n")
    assert run.finish(run.start())["state"] == "done"
    assert (above / "theirs.txt").read_text() == "keep me" and (above / "pc.json").exists()


PNG = b"\x89PNG\r\n\x1a\n" + b"data" + b"\x00\x00\x00\x00IEND\xaeB`\x82"


def test_resuming_drops_damaged_clips_and_frames_and_keeps_good_ones(run, pc, t):
    run.hold("two")
    first = run.start()
    wait_for(lambda: "one" in pc.read_job(first)["stages"])
    d = Path(pc.read_job(first)["run_dir"])
    (d / "sideline.mp4").write_bytes(b"si")                     # cut short
    (d / "endzone.mp4").write_bytes(b"end")                     # whole
    frames = d / "render_hifi"
    frames.mkdir()
    for name, data in (("frame_00001.png", PNG), ("frame_00002.png", PNG[:-6]), ("frame_00003.png", bytes(len(PNG))),
                       ("frame_00004.png", b"")):
        (frames / name).write_bytes(data)
    kill_worker(pc.read_job(first))
    wait_for(lambda: not pc.is_locked("gpu"))
    run.hold("hifi")
    run.release("two")
    second = run.start()
    wait_for(lambda: "two" in pc.read_job(second)["stages"])
    assert not (d / "sideline.mp4").exists() and (d / "endzone.mp4").read_bytes() == b"end"
    assert [p.name for p in sorted(frames.iterdir())] == ["frame_00001.png"]
    run.release("hifi")
    assert run.finish(second)["state"] == "done"


def test_received_files_reach_the_disk_before_they_are_trusted(pc, monkeypatch):
    from nfl_gsplat.remote.pc import receive
    part = pc.root / "incoming" / "u.part"
    part.write_bytes(b"x")
    synced = []
    monkeypatch.setattr(receive.os, "fsync", lambda fd: synced.append(fd))
    receive._take(pc, "incoming/u.part", receive.sha256_file(part), "x")
    assert synced


# --- inputs the laptop no longer has (I7) ---

def test_an_input_removed_on_the_laptop_is_set_aside_on_the_pc(run, pc):
    run.listing.write_text('[{root: data_root, glob: "models/**/*", required: false}]')
    run.put_input("models/prior.pt", b"prior")
    run.put_input("models/kept.pt", b"kept")
    run.finish(run.start())
    data = Path(pc.settings["data_root"])
    assert (data / "models/prior.pt").exists()
    (run.data / "models/prior.pt").unlink()
    job = run.finish(run.start())
    assert job["state"] == "done"
    assert not (data / "models/prior.pt").exists() and (data / "models/kept.pt").exists()
    kept = list((pc.root / "replaced").rglob("prior.pt"))
    assert len(kept) == 1 and kept[0].read_bytes() == b"prior"


def test_only_listed_inputs_are_set_aside(run, pc):
    run.listing.write_text('[{root: data_root, glob: "models/**/*", required: false}]')
    data = Path(pc.settings["data_root"])
    other = data / "all22/other_game/clip.mp4"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"clip")
    run.finish(run.start())
    assert other.exists()


@pytest.mark.parametrize("glob", ["../**/*", "/x/*", "C:/x/*", "a/../../*"])
def test_a_listing_cannot_reach_outside_its_folder(run, t, glob):
    req = run.request()
    req["listing"] = [{"root": "data_root", "glob": glob}]
    with pytest.raises(SetupError, match="plain"):
        t.call("start", req)


def test_a_snapshot_with_one_damaged_file_is_sent_again(run, pc, t):
    run.request()
    pack = next((pc.root / "code.git" / "objects").rglob("*.pack"))
    data = bytearray(pack.read_bytes())
    data[-30] ^= 0xFF                               # inside the last object; the commit itself still reads
    pack.chmod(0o666)
    pack.write_bytes(bytes(data))
    snap = sn.make(run.repo)
    assert t.call("missing", {"items": [], "snapshot": snap.sha})["snapshot"] is False
    assert inp.send_bundle(t, run.repo, snap) is True
    assert t.call("missing", {"items": [], "snapshot": snap.sha})["snapshot"] is True
