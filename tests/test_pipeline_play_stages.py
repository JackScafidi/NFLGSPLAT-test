"""pipeline_play.sh's resume rules, run for real with both interpreters stubbed.

The stub stands in for the two environments' pythons: ``-m`` and ``-c`` go to
this interpreter (the settings export, the clip offset and the play end are read
that way), and a ``scripts/NN_*.py`` call is logged, writes the small files the
next stage reads, and prints a line every stage's log filter accepts. So the
tests run the script's own control flow -- markers, invalidation, failure and
resume -- in about a second per run, without a GPU, footage or the two envs.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "pipeline_play.sh"

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="runs pipeline_play.sh under bash with a POSIX stub interpreter")

# One line that every stage's `grep -E` keeps, holding none of the words that make
# a stage fail or branch (MISMATCH, DISAGREE, "median grid nan", Error).
OK_LINE = ("stub candidate rulers cameras: linked tracks.parquet grid rewritten shift scrimmage "
           "mount side mirror kits per-camera kit split wrote kept field texture OCR: keypoints: "
           "matched clip offset assignment PROPOSE survive proposals moved intervals rows moved "
           "identit relabels posed frames triangulated median across refit players with bodies "
           "play dead ids with timeline: 0 cuts")

STUB = """#!/bin/bash
case "$1" in -m|-c) exec "{python}" "$@";; esac
script="$(basename "$1")"; shift
echo "$script $*" >> "$STUB_LOG"
if [ -n "${{STUB_FAIL:-}}" ] && [ "$script" = "$STUB_FAIL" ]; then
  echo "Traceback (most recent call last): stub failure"
  echo "ValueError: the line the console filter drops" >&2; exit 1
fi
P=""; prev=""
for a in "$@"; do [ "$prev" = "--play-dir" ] && P="$a"; prev="$a"; done
case "$script" in
  05o_clip_offset.py) echo '{{"offset": -15}}' > "$P/clip_offset.json";;
  08x_play_end.py) echo '{{"snap": 10, "end": 90, "tail": 15}}' > "$P/play_end.json";;
  08r_pair_by_rays.py) echo '{{"rejected": null}}' > "$P/pair_proposal.json";;
esac
echo "UserWarning: stub warning from $script" >&2
echo "{ok}"
"""

DEFAULT_ORDER = [
    "08b_export_play_dir.py", "08e_refine_cameras.py", "08d_field_offset.py",
    "08_reconstruct_all22.py", "08b_export_play_dir.py", "08d_field_offset.py",
    "08l_endzone_paint.py", "08b_export_play_dir.py", "08k_split_by_kit.py",
    "05l_field_from_footage.py", "08c_identity_all22.py", "08i_pair_by_appearance.py",
    "08c_identity_all22.py", "05c_pose_play.py", "05c_pose_play.py", "05m_keypoints_2d.py",
    "05o_clip_offset.py", "08i_pair_by_appearance.py", "08m_relabel_caches.py",
    "08c_identity_all22.py", "08o_merge_twins.py", "08c_identity_all22.py",
    "08r_pair_by_rays.py", "08s_apply_pairs.py", "08c_identity_all22.py",
    "08u_unpair_bad_runs.py", "08t_cut_track_switches.py", "08v_remap_poses_after_relabel.py",
    "08n_role_builds.py", "05n_triangulate_keypoints.py", "05f_refit_fused.py",
    "05p_refit_mono.py", "08f_team_by_colour.py", "08x_play_end.py",
    "05r_refit_endzone_only.py", "07l_measure_plausibility.py", "05k_render_hifi.py",
]
DEFAULT_STAGES = ["export", "refine", "shift", "endzone", "check", "endzone_paint", "link",
                  "split", "field", "identity", "pose_s", "pose_e", "keypoints", "offset",
                  "repair", "twins", "pair", "switches", "roles", "tri", "refit", "refit_mono",
                  "teams", "play_end", "refit_ez", "hifi"]


@pytest.fixture
def rig(tmp_path):
    stub = tmp_path / "stub_python"
    stub.write_text(STUB.format(python=sys.executable, ok=OK_LINE), encoding="utf-8")
    stub.chmod(0o755)
    root = tmp_path / "game"
    play = root / "play_001"
    root.mkdir()
    (root / "side.mp4").write_bytes(b"")
    (root / "end.mp4").write_bytes(b"")
    log = tmp_path / "calls.log"
    env = {k: v for k, v in os.environ.items() if not k.startswith("NFLG_")}
    env.update(NFLG_PY_NFLGSPLAT=str(stub), NFLG_PY_SMPLX=str(stub),
               NFLG_DIAG_DIR=str(tmp_path / "diag"), STUB_LOG=str(log),
               RED="KC", WHITE="BAL", OFFENCE="KC", SEASON="2024", WEEK="1")
    play.mkdir()
    (play / "recon.npz").write_bytes(b"")          # the play's own solve (08 --from-paint)

    def run(*extra, fail=None, **opts):
        log.write_text("", encoding="utf-8")
        e = dict(env, **{k: str(v) for k, v in opts.items()})
        e = {k: v for k, v in e.items() if v != "<unset>"}
        if fail:
            e["STUB_FAIL"] = fail
        proc = subprocess.run(["bash", str(SCRIPT), str(play), "side.mp4", "end.mp4", "24", *extra],
                              env=e, capture_output=True, text=True, timeout=120)
        lines = log.read_text(encoding="utf-8").splitlines()
        run.args = lines
        calls = [ln.split()[0] for ln in lines]
        return proc, calls

    def markers():
        return {p.name[len(".done_"):] for p in play.glob(".done_*")}

    def stamp(stage, t):
        (play / f".done_{stage}").write_text(f"{int(t)}\n", encoding="utf-8")

    return run, markers, stamp, play


def test_a_fresh_run_runs_every_default_stage_once_in_order(rig):
    run, markers, _, _ = rig
    proc, calls = run()
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    assert "PLAY DONE" in proc.stdout
    assert calls == DEFAULT_ORDER
    assert markers() == set(DEFAULT_STAGES)


def test_a_finished_play_reruns_only_the_unmarked_measure(rig):
    run, *_ = rig
    run()
    proc, calls = run()
    assert proc.returncode == 0
    assert calls == ["07l_measure_plausibility.py"]


def test_rerunning_a_stage_reruns_every_later_stage(rig):
    """The bug this fixes: link cleared a hand-kept list of seven markers, so after
    it rewrote tracks.parquet the split, repair, twins, pair, switches, roles,
    refit_mono, teams, play_end and hifi stages stayed 'done' on the old ids."""
    run, markers, _, play = rig
    run()
    (play / ".done_link").unlink()
    proc, calls = run()
    assert proc.returncode == 0
    i = DEFAULT_ORDER.index("08b_export_play_dir.py", 7)   # link is the third 08b call
    assert calls == DEFAULT_ORDER[i:]
    assert "link runs again, so these later stages will too: split field identity" in proc.stdout
    assert markers() == set(DEFAULT_STAGES)


def test_a_marker_older_than_an_earlier_one_is_stale(rig):
    """A stage re-run by hand (or by an older version of this script) after later
    stages were marked: those later stages read inputs that have since changed."""
    run, markers, stamp, _ = rig
    run()
    now = time.time()
    for k, s in enumerate(DEFAULT_STAGES):
        stamp(s, now - 1000 + k)
    stamp("roles", now + 5)                  # roles ran again after tri..hifi
    proc, calls = run()
    assert proc.returncode == 0
    assert "the tri marker predates roles's" in proc.stdout
    assert calls[0] == "05n_triangulate_keypoints.py"
    assert "08n_role_builds.py" not in calls


def test_a_marker_made_by_hand_with_touch_is_not_judged_stale(rig):
    run, markers, _, play = rig
    run()
    (play / ".done_teams").write_text("", encoding="utf-8")
    proc, calls = run()
    assert calls == ["07l_measure_plausibility.py"]
    assert markers() == set(DEFAULT_STAGES)


def test_a_failed_stage_stops_the_run_and_leaves_nothing_later_marked(rig):
    run, markers, _, _ = rig
    run()
    # run identity again and kill it: no later stage may look done while its input
    # is half rewritten
    (rig[3] / ".done_identity").unlink()
    proc, calls = run(fail="08i_pair_by_appearance.py")
    assert proc.returncode == 1
    assert "FAILED at identity" in proc.stdout
    assert markers() == {"export", "refine", "shift", "endzone", "check", "endzone_paint",
                         "link", "split", "field"}
    proc, calls = run()
    assert proc.returncode == 0
    assert calls[0] == "08c_identity_all22.py"
    assert markers() == set(DEFAULT_STAGES)


def test_an_opt_in_stage_that_is_off_invalidates_nothing(rig):
    """endzone_track, fuse, fit and render are checked on every run; one that is
    off must not clear the stages after it."""
    run, markers, _, _ = rig
    run()
    proc, calls = run(ENDZONE_TRACK=0, FUSE=0, FIT=0, RENDER_ABS=0)
    assert calls == ["07l_measure_plausibility.py"]
    assert markers() == set(DEFAULT_STAGES)


def test_turning_an_opt_in_stage_on_reruns_what_follows_it(rig):
    run, markers, _, _ = rig
    run()
    proc, calls = run(FUSE=1)
    assert proc.returncode == 0
    assert calls[0] == "05e_fuse_views.py"
    assert calls[1:3] == ["05f_refit_fused.py", "05p_refit_mono.py"]
    assert "fuse" in markers()


def test_the_stage_list_names_every_marked_stage():
    """A stage added to the script but not to STAGES would never be invalidated."""
    import re
    src = SCRIPT.read_text(encoding="utf-8")
    marked = re.findall(r"^\s*mark (\w+)$", src, flags=re.M)
    listed = re.search(r"STAGES=\(([^)]*)\)", src).group(1).split()
    assert marked == listed


def test_each_stage_keeps_its_whole_output(rig):
    """The console filters (grep -v Warning, grep -E keywords, tail -1) threw the
    rest away: a stage that failed left only its last filtered line."""
    run, _, _, play = rig
    proc, _ = run()
    assert "UserWarning" not in proc.stdout
    identity = (play / "logs" / "identity.log").read_text(encoding="utf-8")
    assert identity.count("UserWarning: stub warning from 08c_identity_all22.py") == 2
    assert "UserWarning: stub warning from 08i_pair_by_appearance.py" in identity
    assert "07l_measure" in (play / "logs" / "measure.log").read_text(encoding="utf-8")


def test_a_failure_points_at_the_stage_log_and_it_holds_the_traceback(rig):
    run, _, _, play = rig
    proc, _ = run(fail="05m_keypoints_2d.py")
    assert proc.returncode == 1
    log = play / "logs" / "keypoints.log"
    assert f"the stage's whole output: {log}" in proc.stdout
    assert "ValueError: the line the console filter drops" in log.read_text(encoding="utf-8")


@pytest.mark.parametrize("unset", ["RED", "WHITE", "OFFENCE", "SEASON", "WEEK"])
def test_the_plays_facts_have_no_play_1_defaults(rig, unset):
    """They defaulted to KC, BAL, KC on offence, week 1 and season 2024, so another
    game ran on play 1's rosters without a word."""
    run, markers, _, _ = rig
    proc, calls = run(**{unset: "<unset>"})
    assert proc.returncode == 1
    assert f"not set: {unset}" in proc.stdout
    assert calls == [] and markers() == set()


def test_offence_must_be_one_of_the_two_teams(rig):
    run, *_ = rig
    proc, calls = run(OFFENCE="SEA")
    assert proc.returncode == 1 and "neither RED=KC nor WHITE=BAL" in proc.stdout
    assert calls == []


def test_the_game_reaches_every_identity_and_roles_call(rig):
    run, *_ = rig
    run(RED="SEA", WHITE="ARI", OFFENCE="ARI", SEASON="2025", WEEK="7")
    c08 = [a for a in run.args if a.startswith("08c_identity_all22.py")]
    assert len(c08) == 5
    assert all("--season 2025 --week 7 --teams SEA,ARI --saturated SEA" in a for a in c08)
    (roles,) = [a for a in run.args if a.startswith("08n_role_builds.py")]
    assert "--offence ARI --season 2025" in roles


def test_export_needs_the_plays_own_solve(rig):
    """It fell back to the diagnostics folder's all22_reconstruction.npz: whichever
    play 08 solved last."""
    run, markers, _, play = rig
    (play / "recon.npz").unlink()
    proc, calls = run()
    assert proc.returncode == 1
    assert "run with --from-paint" in proc.stdout and "FAILED at export" in proc.stdout
    assert calls == []
