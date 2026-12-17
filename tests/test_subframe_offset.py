"""C13: the camera track read between frames, and the clip offset refined below a frame."""
import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.calibration.cameras_io import CameraTrack
from nfl_gsplat.calibration.track_interp import frames_ok, interpolate_camera, interpolate_cameras
from nfl_gsplat.errors import CalibrationError
from nfl_gsplat.pose.clip_offset import ground_speeds, miss_by_offset, refine_offset, solve_offset


def look_at(centre, target):
    centre, target = np.asarray(centre, float), np.asarray(target, float)
    fwd = (target - centre) / np.linalg.norm(target - centre)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(fwd, right), fwd])


def cam_at(centre, f0, time):
    """A tripod camera that pans and zooms smoothly: the truth at any real-valued time."""
    tgt = np.array([-20.0 + 0.12 * time, 3.0 * np.sin(time / 25.0), 0.0])
    R = look_at(centre, tgt)
    f = f0 * np.exp(0.003 * time)
    K = np.array([[f, 0, 960.0], [0, f, 540.0], [0, 0, 1]])
    return K, R, -R @ np.asarray(centre, float)


def track(centre, f0, T, conf=None):
    Ks, Rs, ts = zip(*(cam_at(centre, f0, i) for i in range(T)))
    return CameraTrack(K=np.array(Ks), R=np.array(Rs), t=np.array(ts),
                       conf=np.ones(T) if conf is None else conf, width=1920, height=1080)


def test_whole_frames_are_returned_exactly():
    tr = track((88.0, 0.6, 21.0), 15000.0, 20)
    K, R, t = interpolate_cameras(tr, np.arange(20.0))
    assert np.array_equal(K, tr.K) and np.array_equal(R, tr.R) and np.array_equal(t, tr.t)


def test_between_frames_matches_the_smooth_camera():
    centre = (88.0, 0.6, 21.0)
    tr = track(centre, 15000.0, 20)
    times = np.array([0.25, 3.5, 10.9, 18.01])
    K, R, t = interpolate_cameras(tr, times)
    for i, tm in enumerate(times):
        K0, R0, _ = cam_at(centre, 15000.0, tm)
        assert np.allclose(R[i] @ R[i].T, np.eye(3), atol=1e-12) and np.linalg.det(R[i]) == pytest.approx(1.0)
        ang = np.degrees(np.arccos(np.clip((np.trace(R[i].T @ R0) - 1) / 2, -1, 1)))
        assert ang < 1e-3                                       # degrees
        assert K[i, 0, 0] == pytest.approx(K0[0, 0], rel=1e-6)
        assert -R[i].T @ t[i] == pytest.approx(np.array(centre), abs=1e-9)   # stays on the tripod


def test_unsolved_or_out_of_range_neighbours_are_refused():
    conf = np.ones(10)
    conf[4] = 0.0
    tr = track((88.0, 0.6, 21.0), 15000.0, 10, conf)
    assert frames_ok(tr, [3.0, 3.5, 4.5, 5.0, -0.5, 9.0, 9.5]).tolist() == [True, False, False, True, False,
                                                                            True, False]
    with pytest.raises(CalibrationError):
        interpolate_cameras(tr, [3.5])
    with pytest.raises(CalibrationError):
        interpolate_camera(tr, 9.5)
    intr, pose = interpolate_camera(tr, 2.5)
    assert intr.width == 1920 and pose.R.shape == (3, 3)


def make_play(true_off, *, T=160, n_players=8, noise_px=1.0, seed=3, speed=(5.0, 9.0)):
    """Sideline frame f shows time f; endzone frame fe shows time fe - true_off (fractional)."""
    rng = np.random.default_rng(seed)
    side_c, end_c = (-3.7, -101.6, 42.5), (88.0, 0.6, 21.0)
    ta, tb = track(side_c, 9400.0, T), track(end_c, 15000.0, T)
    starts = [(rng.uniform(-40, -10), rng.uniform(-15, 15), rng.uniform(*speed), rng.uniform(0, 2 * np.pi))
              for _ in range(n_players)]

    def body(p, time):
        x0, y0, v, h = starts[p]
        x, y = x0 + v / 59.94 * time * np.cos(h), y0 + v / 59.94 * time * np.sin(h)
        return x, y, np.array([[x, y - 0.2, 0.95], [x, y + 0.2, 0.95], [x, y - 0.2, 1.45], [x, y + 0.2, 1.45]])

    def proj(K, R, t, X):
        q = (K @ (R @ X.T + t[:, None])).T
        return q[:, :2] / q[:, 2:3]

    kp, boxes = [], []
    for p in range(n_players):
        for f in range(T):
            x, y, X = body(p, f)
            uv = proj(ta.K[f], ta.R[f], ta.t[f], X) + rng.normal(0, noise_px, (4, 2))
            kp += [{"frame": f, "cam": "sideline", "global_player_id": p, "joint": j, "x": u, "y": v, "conf": 0.9}
                   for (u, v), j in zip(uv, (11, 12, 5, 6))]
            foot = proj(ta.K[f], ta.R[f], ta.t[f], np.array([[x, y, 0.0]]))[0]
            boxes.append({"frame": f, "cam": "sideline", "track_id": p, "global_player_id": p,
                          "bbox_x1": foot[0] - 20, "bbox_x2": foot[0] + 20, "bbox_y1": foot[1] - 130,
                          "bbox_y2": foot[1] + 0.078 / 0.922 * 130})
            _, _, Xe = body(p, f - true_off)                    # what endzone frame f shows
            uv = proj(tb.K[f], tb.R[f], tb.t[f], Xe) + rng.normal(0, noise_px, (4, 2))
            kp += [{"frame": f, "cam": "endzone", "global_player_id": p, "joint": j, "x": u, "y": v, "conf": 0.9}
                   for (u, v), j in zip(uv, (11, 12, 5, 6))]
    return ta, tb, pd.DataFrame(kp), pd.DataFrame(boxes)


@pytest.mark.parametrize("true_off", [-6.4, -6.0, -5.75])
def test_subframe_offset_is_recovered(true_off):
    ta, tb, kdf, tdf = make_play(true_off)
    moving = ground_speeds(tdf, ta, fps=59.94, speed_min=3.0)
    curve = miss_by_offset(kdf, ta, tb, moving, range(-12, 1))
    best = solve_offset(curve, min_pairs=20)
    assert abs(best - true_off) <= 1
    off, (lo, hi), sub = refine_offset(kdf, ta, tb, moving, best, n_boot=60)
    assert off == pytest.approx(true_off, abs=0.1)
    assert lo - 0.051 <= true_off <= hi + 0.051
    assert len(sub) == 41 and min(sub, key=sub.get) == pytest.approx(off)


def test_too_few_pairs_are_refused():
    ta, tb, kdf, tdf = make_play(-6.4, T=40, n_players=1)
    moving = ground_speeds(tdf, ta, fps=59.94, speed_min=3.0)
    with pytest.raises(CalibrationError, match="sub-frame"):
        refine_offset(kdf, ta, tb, moving, -6, min_pairs=10_000)


def _load_05n():
    import importlib.util
    import sys
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "tri05n", Path(__file__).resolve().parents[1] / "scripts" / "05n_triangulate_keypoints.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tri05n"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_05n_fractional_offset_triangulates_a_runner_where_it_is():
    """A runner at 8 m/s with a -6.4 frame offset: reading the endzone at -6 (the whole frame) puts
    the joints off; reading it between frames puts them where they are."""
    from nfl_gsplat.pose.triangulate import TriangulationConfig, triangulate_joints_two_view

    k05n = _load_05n()
    true_off, T, J = -6.4, 40, 22
    ta, tb = track((-3.7, -101.6, 42.5), 9400.0, T), track((88.0, 0.6, 21.0), 15000.0, T)

    def X_at(time):                                           # 22 joints of a runner moving along +x and +y
        base = np.array([-25.0 + 8.0 / 59.94 * time, -5.0 + 4.0 / 59.94 * time, 0.0])
        return base + np.c_[0.1 * np.arange(J) % 0.5, 0.2 * (np.arange(J) % 3), 0.08 * np.arange(J)]

    def proj(tr, f, X):
        q = (tr.K[f] @ (tr.R[f] @ X.T + tr.t[f][:, None])).T
        return q[:, :2] / q[:, 2:3]

    conf = np.ones(J)
    views = {"sideline": {f: (proj(ta, f, X_at(f)), conf) for f in range(T)},
             "endzone": {f: (proj(tb, f, X_at(f - true_off)), conf) for f in range(T)}}
    cfg = TriangulationConfig(reproj_px_max=np.inf, conf_min=0.3)

    def err(frames, obs, cam_b):
        res = triangulate_joints_two_view(obs, {"sideline": k05n.RowTrack(ta, frames), "endzone": cam_b}, cfg)
        truth = np.stack([X_at(f) for f in frames])
        return float(np.median(np.linalg.norm(res.joints3d - truth, axis=-1)))

    frames, obs = k05n.stack_pair(views, "sideline", "endzone", -6)
    e_int = err(frames, obs, k05n.RowTrack(tb, frames, -6))
    frames, obs = k05n.stack_pair_frac(views, "sideline", "endzone", true_off, tb)
    e_frac = err(frames, obs, k05n.FracRowTrack(tb, frames, true_off))
    assert e_int > 0.02 and e_frac < e_int / 10              # metres
    assert min(frames) == 7 and max(frames) == T - 1          # f - 6.4 needs endzone frames 0 .. T-1


def test_05n_fractional_pairs_need_the_joint_in_both_neighbouring_frames():
    k05n = _load_05n()
    tb = track((88.0, 0.6, 21.0), 15000.0, 10)
    uv = np.zeros((22, 2))
    c_full, c_gap = np.ones(22), np.ones(22)
    c_gap[3] = 0.0
    views = {"sideline": {5: (uv, c_full)}, "endzone": {3: (uv + 10, c_full), 4: (uv + 20, c_gap)}}
    frames, obs = k05n.stack_pair_frac(views, "sideline", "endzone", -1.75, tb)
    assert frames == [5]
    assert obs["endzone"]["uv"][0, 0] == pytest.approx([12.5, 12.5])
    assert obs["endzone"]["conf"][0, 3] == 0.0 and obs["endzone"]["conf"][0, 2] == 1.0


def test_subframe_score_has_no_noise_floor_dip_between_frames():
    """Standing players: no offset fits better than another, so the median miss must be flat in the
    fraction. A linear read between two frames averages two noise draws and dips ~7 % at the half
    frame (calib-joint J3); the Gaussian read must not."""
    from nfl_gsplat.pose.clip_offset import _endzone_pairs, _miss_at

    T, n = 60, 40
    ta, tb, kdf, _ = make_play(-6.0, T=T, n_players=n, noise_px=2.0, seed=0, speed=(0.0, 0.0))
    moving = {(f, p) for f in range(T) for p in range(n)}
    pairs = _endzone_pairs(kdf, ta, tb, moving, -6, cam_a="sideline", cam_b="endzone", min_conf=0.5)
    curve = np.array([np.median(_miss_at(pairs, ta, tb, o, -6)) for o in np.linspace(-7.0, -5.0, 21)])
    assert curve.max() / curve.min() < 1.03


@pytest.mark.slow
@pytest.mark.parametrize("true_off", [-6.8, -6.2])
def test_subframe_offset_is_not_pulled_to_the_half_frame(true_off):
    """Slow runners and 2 px of noise, offsets 0.2 and 0.8 of a frame past -7: the linear read put
    them 0.16-0.18 frame toward -6.5 on every seed; the Gaussian read is unbiased."""
    est = []
    for seed in range(6):
        ta, tb, kdf, tdf = make_play(true_off, T=60, n_players=40, noise_px=2.0, seed=seed, speed=(3.0, 5.0))
        moving = ground_speeds(tdf, ta, fps=59.94, speed_min=1.0)
        est.append(refine_offset(kdf, ta, tb, moving, round(true_off), n_boot=1)[0])
    assert abs(np.mean(est) - true_off) < 0.1
