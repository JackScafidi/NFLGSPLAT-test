"""Remote runs: the footage-free render and the public measures."""
import json
import math
import shutil
from pathlib import Path

import pytest

from nfl_gsplat.remote.pc import results as rs
from tests.remote_fakes import REPORT, FakeRun, LocalTransport, fake_pc

REPO = Path(__file__).resolve().parents[1]


def value(cmd, flag):
    return cmd[cmd.index(flag) + 1]


def test_public_render_command(tmp_path):
    cmd = rs.render_command("py", tmp_path, {})
    assert cmd[:2] == ["py", "scripts/05k_render_hifi.py"]
    assert "--field-texture" not in cmd
    for flag in ("--no-resume", "--uniforms", "--numbers", "--helmets", "--follow", "--gait"):
        assert flag in cmd
    assert value(cmd, "--play-dir") == str(tmp_path)
    assert value(cmd, "--out-dir") == str(tmp_path / "render_public")
    assert "--gait" not in rs.render_command("py", tmp_path, {"GAIT": "0"})
    rs.check_render(cmd, "timeline: 300 frames\n")


def test_the_public_render_is_the_scripts_own_call_without_the_footage(tmp_path):
    """If the script's hi-fi call gains or loses an option, this one must follow."""
    script = (REPO / "scripts" / "pipeline_play.sh").read_text(encoding="utf-8")
    line = next(ln for ln in script.splitlines() if '"$PYS" scripts/05k_render_hifi.py' in ln)
    theirs = {w for w in line.split("2>&1")[0].split() if w.startswith("--")}
    ours = {w for w in rs.render_command("py", tmp_path, {"GAIT": "0"}) if w.startswith("--")}
    assert theirs - ours == {"--field-texture"} and ours - theirs == {"--no-resume"}


def test_every_option_exists_in_the_renderer(tmp_path):
    src = (REPO / "scripts" / "05k_render_hifi.py").read_text(encoding="utf-8")
    for flag in (w for w in rs.render_command("py", tmp_path, {}) if w.startswith("--")):
        assert f'"{flag}"' in src, flag
    assert 'print(f"field from footage' in src              # the words check_render looks for


@pytest.mark.parametrize("extra, log", [(["--field-texture", "x.npz"], ""), (["--field-texture=x.npz"], ""),
                                        (["--view-camera", "sideline"], ""), ([], "field from footage: x.npz")])
def test_a_footage_field_in_the_command_or_log_is_unsafe(tmp_path, extra, log):
    with pytest.raises(rs.Unsafe):
        rs.check_render([*rs.render_command("py", tmp_path, {}), *extra], log)


@pytest.mark.parametrize("flag", ["--uniforms", "--no-resume"])
def test_a_safeguard_missing_from_the_command_is_unsafe(tmp_path, flag):
    cmd = rs.render_command("py", tmp_path, {})
    cmd.remove(flag)
    with pytest.raises(rs.Unsafe):
        rs.check_render(cmd, "")


def test_the_renderer_loads_no_colours_fitted_from_footage():
    """The public render's colours are kits by team: 05k has no fitted-appearance path to load footage from."""
    src = (REPO / "scripts" / "05k_render_hifi.py").read_text(encoding="utf-8")
    assert "appearance_" not in src and '"--appearance"' not in src


def test_measures_keep_only_named_whole_play_fields():
    pct = {"p50": 0.1, "p90": 0.2, "p99": float("nan")}
    got = rs.public_measures({
        "play": "x", "tag": "latest", "window": [1, 2], "ids_drawn": 22, "body_frames": 100,
        "hops": {"full": 1, "live": 0, "worst_live": [{"pid": 3}]},
        "steps": {"full_over_step": 2, "live_handover": 1, "worst": [{"pid": 4}], "live_over_hard": "C:/x"},
        "root_jitter": {"full": pct, "live": pct, "worst_live": []},
        "census": {"live": 0.5, "full": 0.7, "live_teams": {"KC": 11}},
        "skating": {"n": 5, "ratio_p50": 0.3, "planted": 0.2, "worst": []},
        "joint_limits": {"n": 9, "hyperextended": 0.0, "off_axis": True},
        "joints": {"ids": 20, "jitter": pct, "speed": pct, "worst": []}, "surprise": 1})
    assert got == {
        "ids_drawn": 22, "body_frames": 100, "hops": {"full": 1, "live": 0},
        "steps": {"full_over_step": 2, "live_handover": 1},
        "root_jitter": {"full": {"p50": 0.1, "p90": 0.2, "p99": None}, "live": {"p50": 0.1, "p90": 0.2, "p99": None}},
        "census": {"live": 0.5, "full": 0.7}, "skating": {"n": 5, "ratio_p50": 0.3, "planted": 0.2},
        "joint_limits": {"n": 9, "hyperextended": 0.0},
        "joints": {"ids": 20, "jitter": {"p50": 0.1, "p90": 0.2, "p99": None},
                   "speed": {"p50": 0.1, "p90": 0.2, "p99": None}}}
    assert not any(isinstance(v, float) and math.isnan(v) for v in json.loads(json.dumps(got, allow_nan=False)).values())


def test_a_missing_report_says_so():
    assert rs.public_measures(None) == {"missing": True}


def test_the_measures_named_here_are_the_ones_07l_writes():
    src = (REPO / "nfl_gsplat" / "render" / "motion_rulers.py").read_text(encoding="utf-8")
    for group in rs.MEASURES:
        assert f'"{group}"' in src or group == "joint_limits", group


JOB = {"id": "20261130-010203-abcdef0", "state": "failed", "stage": "tri", "stages": ["export", "tri"],
       "play": {"name": "fake-play"}, "base": "b" * 40, "changed": ["a.py", "b.py"], "started": "2026-11-30T01:02:03Z",
       "ended": None, "resumes": None, "failed_after": "tri", "checks": "passed",
       "error": r"C:\Users\someone\x.py failed", "hashes": {"render.mp4": "c" * 64}, "video": "published"}


def test_status_page_round_trips():
    page = rs.status_page(JOB)
    s = rs.parse_status(page)
    assert s["state"] == "failed" and s["stage"] == "tri" and s["play"] == "fake-play"
    assert s["base"] == "b" * 40 and s["edited files"] == "2" and s["failed after"] == "tri"
    assert s["job"] == JOB["id"] and s["render.mp4 sha256"] == "c" * 64 and s["checks"] == "passed"
    assert "ended" not in s


def test_the_status_page_never_shows_an_error_or_a_file_name():
    page = rs.status_page(JOB)
    assert "someone" not in page and "a.py" not in page
    rs.check_text(page)


@pytest.mark.parametrize("bad", [r"C:\Users\x", "in C:/nflg/a", "/home/x/a", "/Users/x", "a@b.com", r"\\server\share",
                                 "/mnt/c/x", "(d:/x)"])
def test_paths_and_emails_are_unsafe(bad):
    with pytest.raises(rs.Unsafe):
        rs.check_text(f"- state: {bad}\n")


@pytest.mark.parametrize("ok", ["- started: 2026-11-30T01:02:03Z", "see https://github.com/x/y", "- checks: passed",
                                '{"p50": 0.1}'])
def test_ordinary_text_is_safe(ok):
    rs.check_text(ok)


# --- in a job ---

@pytest.fixture
def run(tmp_path):
    pc = fake_pc(tmp_path)
    r = FakeRun(tmp_path, pc, LocalTransport(pc.root))
    yield r
    r.cleanup()


needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not on PATH")


@needs_ffmpeg
def test_the_worker_makes_both_renders_and_a_720p_copy(run):
    job = run.finish(run.start())
    assert job["state"] == "done", run.log(job)
    d, j = Path(job["run_dir"]), run.pc.root / "jobs" / job["id"]
    assert (d / "render_hifi/play.mp4").exists() and (d / "render_public/play.mp4").exists()
    assert (j / "public_720.mp4").read_bytes()[4:8] == b"ftyp"
    assert json.loads((j / "measures.json").read_text()) == rs.public_measures(REPORT)
    assert job["checks"] == "passed" and job["video"] == "made"


@needs_ffmpeg
def test_a_render_that_used_footage_is_kept_but_marked(run):
    run.edit("say_footage.txt", "x")
    job = run.finish(run.start())
    assert job["state"] == "done" and job["checks"].startswith("failed") and job["video"] == "held"
    assert not (run.pc.root / "jobs" / job["id"] / "public_720.mp4").exists()


@needs_ffmpeg
def test_no_measures_is_not_a_failure(run):
    run.edit("report.json", "not json")
    job = run.finish(run.start())
    assert job["state"] == "done"
    assert json.loads((run.pc.root / "jobs" / job["id"] / "measures.json").read_text()) == {"missing": True}


@needs_ffmpeg
def test_a_failed_public_render_fails_the_job_and_resumes_there(run):
    run.edit("label.txt", "x")
    run.fail("public")
    job = run.finish(run.start())
    assert job["state"] == "failed" and job["failed_after"] == "public_render"
    run.unfail("public")
    again = run.finish(run.start())
    assert again["state"] == "done" and again["run_dir"] == job["run_dir"]
    assert (Path(job["run_dir"]) / "ran.txt").read_text().split() == ["one", "two", "hifi"]
