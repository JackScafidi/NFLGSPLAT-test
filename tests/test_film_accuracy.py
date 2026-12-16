"""The accuracy ruler (eval.film_accuracy): drawn joints against film keypoints, in pixels."""
import json

import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.calibration.cameras_io import CameraTrack
from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at
from nfl_gsplat.eval import film_accuracy as fa
from nfl_gsplat.pose.coco import COCO_TO_SMPLX

W, H, T = 1280, 720, 6


def _track(eye=(0.0, -40.0, 12.0), unsolved=()):
    K = intrinsics(W, H, fov_deg=40.0)
    R, t = look_at(np.array(eye, float), np.array([0.0, 0.0, 1.0]))
    conf = np.ones(T)
    conf[list(unsolved)] = 0.0
    return CameraTrack(K=np.repeat(K[None], T, 0), R=np.repeat(R[None], T, 0), t=np.repeat(np.asarray(t)[None], T, 0),
                       conf=conf, width=W, height=H)


def _body(x=0.0, y=0.0):
    """22 SMPL-X body joints of a 1.8 m stick figure standing at (x, y)."""
    rng = np.random.default_rng(3)
    J = np.zeros((22, 3))
    J[:, 0] = x + rng.uniform(-0.25, 0.25, 22)
    J[:, 1] = y + rng.uniform(-0.1, 0.1, 22)
    J[:, 2] = np.linspace(0.08, 1.8, 22)
    J[7, 2] = J[8, 2] = 0.08                       # ankles on the turf
    J[15, 2] = 1.8                                 # head
    return J


def _detection(track, f, J, *, shift_px=(0.0, 0.0), conf=0.9):
    view = fa.view_at(track, f)
    uv, _ = fa.project(view, J)
    xy = np.full((17, 2), np.nan)
    c = np.zeros(17)
    for k, s in COCO_TO_SMPLX.items():
        xy[k] = uv[s] + np.asarray(shift_px)
        c[k] = conf
    return xy, c


def _kdf(rows):
    out = []
    for cam, f, pid, xy, c in rows:
        for j in range(17):
            out.append({"cam": cam, "frame": f, "global_player_id": pid, "joint": j,
                        "x": xy[j, 0] if np.isfinite(xy[j]).all() else 0.0,
                        "y": xy[j, 1] if np.isfinite(xy[j]).all() else 0.0, "conf": c[j]})
    return pd.DataFrame(out)


def test_perfect_fit_scores_zero_and_a_known_shift_scores_that_shift():
    track = _track()
    J = _body()
    xy0, c0 = _detection(track, 2, J)
    xy1, c1 = _detection(track, 3, J, shift_px=(3.0, 4.0))
    kp = fa.keypoint_sets(_kdf([("sideline", 2, 5, xy0, c0), ("sideline", 3, 5, xy1, c1)]), "sideline")
    df, cov = fa.score({2: {5: J}, 3: {5: J}}, {"sideline": track}, {"sideline": kp}, {"sideline": 0})
    assert len(df) == 2
    r2 = df[df.frame == 2].iloc[0]
    r3 = df[df.frame == 3].iloc[0]
    assert r2.median_px == pytest.approx(0.0, abs=1e-6)
    assert r2.pck10 == pytest.approx(1.0)
    assert r3.median_px == pytest.approx(5.0, abs=1e-6)          # a 3-4-5 shift
    assert r3.ankle_px == pytest.approx(5.0, abs=1e-6)
    assert r3["dx_l_knee"] == pytest.approx(-3.0, abs=1e-6)      # drawn minus detected
    assert r3.n_joints == len(COCO_TO_SMPLX)
    assert cov["sideline"]["drawn_without_detection"] == 0


def test_low_confidence_joints_are_not_scored():
    track = _track()
    J = _body()
    xy, c = _detection(track, 1, J, shift_px=(50.0, 0.0))
    c[:] = 0.2
    c[[5, 6, 11, 12]] = 0.9                                      # only shoulders and hips are sure
    xy[[5, 6, 11, 12]] -= np.array([50.0, 0.0])                  # and those are exact
    kp = fa.keypoint_sets(_kdf([("sideline", 1, 9, xy, c)]), "sideline")
    df, _ = fa.score({1: {9: J}}, {"sideline": track}, {"sideline": kp}, {"sideline": 0})
    assert df.iloc[0].n_joints == 4
    assert df.iloc[0].median_px == pytest.approx(0.0, abs=1e-6)
    assert np.isnan(df.iloc[0]["e_l_knee"])


def test_too_few_joints_counts_as_drawn_without_detection():
    track = _track()
    J = _body()
    xy, c = _detection(track, 1, J)
    c[:] = 0.0
    c[[5, 6]] = 0.9
    kp = fa.keypoint_sets(_kdf([("sideline", 1, 9, xy, c)]), "sideline")
    df, cov = fa.score({1: {9: J}}, {"sideline": track}, {"sideline": kp}, {"sideline": 0})
    assert df.empty
    assert cov["sideline"]["drawn_without_detection"] == 1


def test_endzone_offset_and_unsolved_frames():
    """Timeline frame f is endzone frame f + offset; an unsolved camera frame is skipped, never clamped."""
    side = _track()
    ez = _track(eye=(60.0, 0.0, 15.0), unsolved=(5,))
    J = _body()
    xy, c = _detection(ez, 3, J)                                 # timeline frame 1 + offset 2
    kp = {"endzone": fa.keypoint_sets(_kdf([("endzone", 3, 4, xy, c)]), "endzone")}
    df, cov = fa.score({1: {4: J}, 3: {4: J}}, {"endzone": ez}, kp, {"endzone": 2})
    assert list(df.cam_frame) == [3]
    assert df.iloc[0].median_px == pytest.approx(0.0, abs=1e-6)
    assert cov["endzone"]["frames_without_camera"] == 1          # timeline 3 -> endzone 5, unsolved
    assert fa.view_at(side, T) is None and fa.view_at(side, -1) is None


def test_a_stitched_id_matches_its_members_and_teams_carry_through():
    track = _track()
    J = _body(1.0, 2.0)
    xy, c = _detection(track, 0, J)
    kp = {"sideline": fa.keypoint_sets(_kdf([("sideline", 0, 77, xy, c), ("sideline", 0, 12, xy, c)]), "sideline")}
    df, cov = fa.score({0: {3: J}}, {"sideline": track}, kp, {"sideline": 0}, members={3: [31, 77]},
                       teams={3: "KC"})
    assert len(df) == 1 and df.iloc[0].team == "KC"
    assert cov["sideline"]["detected_not_drawn"] == 1            # id 12 was seen, never drawn


def test_duplicate_boxes_keep_the_most_confident():
    track = _track()
    J = _body()
    good, cg = _detection(track, 0, J, conf=0.95)
    bad, cb = _detection(track, 0, J, shift_px=(40.0, 0.0), conf=0.6)
    kp = fa.keypoint_sets(_kdf([("sideline", 0, 2, bad, cb), ("sideline", 0, 2, good, cg)]), "sideline")
    xy, c = kp[(0, 2)]
    assert np.allclose(c[5], 0.95)
    df, _ = fa.score({0: {2: J}}, {"sideline": track}, {"sideline": kp}, {"sideline": 0})
    assert df.iloc[0].median_px == pytest.approx(0.0, abs=1e-6)


def test_summary_and_export_round_trip():
    track = _track()
    bodies, rows = {}, []
    for f in range(T):
        J = _body(0.2 * f, 0.0)
        bodies[f] = {1: J}
        xy, c = _detection(track, f, J, shift_px=(float(f), 0.0))
        rows.append(("sideline", f, 1, xy, c))
    doc = {"bodies": {str(f): [[1, "BAL", np.round(b[1], 4).tolist()]] for f, b in bodies.items()},
           "members": {"1": [1]}}
    b2, teams, members = fa.bodies_from_export(json.loads(json.dumps(doc)))
    kp = {"sideline": fa.keypoint_sets(_kdf(rows), "sideline")}
    df, cov = fa.score(b2, {"sideline": track}, kp, {"sideline": 0}, teams=teams, members=members)
    s = fa.summarise(df, live=(2, 4), coverage=cov)
    side = s["by_cam"]["sideline"]
    assert side["median_px"]["n"] == T
    assert side["live"]["median_px"]["p50"] == pytest.approx(3.0, abs=1e-2)
    assert side["by_team"]["BAL"]["n"] == T
    assert side["per_joint"]["l_ankle"]["bias_px"][0] == pytest.approx(-2.5, abs=1e-2)
    assert s["worst_players"][0]["pid"] == 1


def test_export_without_bodies_fails_loudly():
    with pytest.raises(ValueError, match="no bodies"):
        fa.bodies_from_export({"bodies": {}})


def test_keypoint_table_must_have_its_columns():
    with pytest.raises(ValueError, match="lacks columns"):
        fa.keypoint_sets(pd.DataFrame({"cam": ["sideline"], "frame": [0]}), "sideline")


def test_cli_writes_the_table_and_summary(tmp_path):
    import importlib.util
    from pathlib import Path

    from nfl_gsplat.calibration.cameras_io import write_camera_track

    P = tmp_path / "play"
    P.mkdir()
    track = _track()
    write_camera_track(P / "cameras.npz", {"sideline": track}, fps=59.94)
    (P / "play_end.json").write_text(json.dumps({"snap": 1, "end": 4, "start": 0, "tail": 0}))
    (P / "clip_offset.json").write_text(json.dumps({"offset": 0}))   # 07n reads it; strict after #23
    rows, doc = [], {"bodies": {}}
    for f in range(T):
        J = _body()
        xy, c = _detection(track, f, J, shift_px=(2.0, 0.0))
        rows.append(("sideline", f, 6, xy, c))
        doc["bodies"][str(f)] = [[6, "KC", J.tolist()]]
    _kdf(rows).to_parquet(P / "keypoints_2d.parquet")
    (P / "drawn.json").write_text(json.dumps(doc))
    script = Path(__file__).resolve().parents[1] / "scripts" / "07n_film_accuracy.py"
    spec = importlib.util.spec_from_file_location("film_accuracy_cli", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path / "out"
    assert mod.main(["--play-dir", str(P), "--joints", str(P / "drawn.json"), "--out", str(out)]) == 0
    s = json.loads((out / "film_accuracy.json").read_text())
    assert s["by_cam"]["sideline"]["median_px"]["p50"] == pytest.approx(2.0, abs=1e-3)
    assert s["by_cam"]["sideline"]["live"]["frames"] == [1, 4]
    assert len(pd.read_parquet(out / "film_accuracy.parquet")) == T
