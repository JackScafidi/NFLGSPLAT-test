"""joint_sync: both cameras and the sub-frame clip offset from cross-view feet, on synthetic plays.

The scene: a fixed-mount sideline camera and an endzone camera, both panning and zooming to follow a
play, standing players and runners in eight directions (diagonals included, where a ray-miss offset
cannot tell a runner's along-ray motion), ankle midpoints seen in both clips with pixel noise, and the
endzone clip started ``delta`` frames late (endzone time = sideline frame + delta)."""
from __future__ import annotations

import numpy as np
import pytest

from nfl_gsplat.calibration import joint_sync as js
from nfl_gsplat.calibration.cameras_io import CameraTrack
from nfl_gsplat.calibration.ptz_path import PathConfig, PtzPath, ground_slide_px
from nfl_gsplat.calibration.track_interp import _so3_exp
from nfl_gsplat.errors import CalibrationError

FPS = 59.94


def _look_at(C, tgt):
    fwd = (tgt - C) / np.linalg.norm(tgt - C)
    right = np.cross(fwd, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(fwd, right), fwd])


def _focus(t):
    return np.array([-10.0 + 0.05 * t, 2.0 * np.sin(t / 60.0), 0.0])


def _track(C, f0, zoom, T, time_of):
    C = np.asarray(C, float)
    K, R, t = [], [], []
    for j in range(T):
        tm = time_of(j)
        Rj = _look_at(C, _focus(tm))
        f = f0 * np.exp(zoom * tm)
        K.append([[f, 0, 960], [0, f, 540], [0, 0, 1]])
        R.append(Rj)
        t.append(-Rj @ C)
    return CameraTrack(K=np.array(K), R=np.array(R), t=np.array(t), conf=np.ones(T), width=1920, height=1080)


def _players(n_run, n_stand, rng):
    P = [(rng.uniform(-20, 10, 2) * [1, 0.6], np.zeros(2)) for _ in range(n_stand)]
    for k in range(n_run):
        ang = np.radians([45, 135, -45, -135, 0, 90, 30, 60][k % 8])
        P.append((rng.uniform(-20, 0, 2) * [1, 0.5], 8.0 / FPS * np.array([np.cos(ang), np.sin(ang)])))
    return P


def _observe(track, P, time_of, noise, rng):
    fr, pid, uv = [], [], []
    for j in range(len(track.conf)):
        tm = time_of(j)
        for k, (x0, v) in enumerate(P):
            X = np.r_[x0 + v * tm, js.ANKLE_Z_M]
            xc = track.R[j] @ X + track.t[j]
            u = track.K[j] @ (xc / xc[2])
            if 0 < u[0] < 1920 and 0 < u[1] < 1080:
                fr.append(j)
                pid.append(k)
                uv.append(u[:2] + rng.normal(0, noise, 2))
    return js.Feet(np.array(fr), np.array(pid), np.array(uv, float))


def _perturb(track, rot_deg, f_rel, rng):
    T = len(track.conf)
    R = _so3_exp(rng.normal(0, np.radians(rot_deg), (T, 3))) @ track.R
    K = track.K.copy()
    K[:, 0, 0] *= np.exp(rng.normal(0, f_rel, T))
    K[:, 1, 1] = K[:, 0, 0]
    C = -np.einsum("nji,nj->ni", track.R, track.t)
    return CameraTrack(K=K, R=R, t=-np.einsum("nij,nj->ni", R, C), conf=track.conf.copy(), width=1920,
                       height=1080)


def scene(delta=-3.4, T=120, seed=0, noise=1.5, n_run=8, n_stand=10):
    rng = np.random.default_rng(seed)
    pad = int(np.ceil(abs(delta))) + 12
    tr_s = _track((0.0, -75.0, 22.0), 3500.0, 0.001, T, float)
    tr_e = _track((88.0, 1.0, 21.0), 6000.0, 0.0005, T + 2 * pad, lambda j: float(j - pad) - delta)
    # the endzone clip is cut to start at sideline time -pad (its frame j shows time j - pad - delta) and the
    # solve sees it as endzone frame j: endzone frame = sideline frame + delta + pad
    P = _players(n_run, n_stand, rng)
    side = _observe(tr_s, P, float, noise, rng)
    end = _observe(tr_e, P, lambda j: float(j - pad) - delta, noise, rng)
    return dict(tr_s=tr_s, tr_e=tr_e, side=side, end=end, delta=delta + pad,
                ms=_perturb(tr_s, 0.02, 0.003, rng), me=_perturb(tr_e, 0.02, 0.003, rng))


@pytest.fixture(scope="module")
def play():
    return scene()


def test_the_kernel_read_has_a_flat_noise_gain_and_a_linear_read_does_not():
    a = np.linspace(0.0, 1.0, 41)
    w = js._kernel(10.0 + a, np.full(len(a), 6), 10, 1.0)
    gain = np.sum(w ** 2, axis=1)
    assert np.ptp(gain) / gain.mean() < 1e-3
    linear = (1 - a) ** 2 + a ** 2                       # two-sample read: 1 on a frame, 0.5 halfway
    assert np.ptp(linear) / linear.mean() > 0.5
    # symmetric: the read of a straight track is the track itself (no time shift)
    samples = 3.0 * (6 + np.arange(10))[None, :, None] * np.ones((1, 1, 2))
    p = js._Pairs(f=np.zeros(1, np.int64), uv_s=np.zeros((1, 2)), e0=np.array([6]), U=samples,
                  pid=np.zeros(1, np.int64), h=1.0)
    np.testing.assert_allclose(p.end_pixel(np.array([10.37])), [[31.11, 31.11]], atol=1e-6)


def test_with_true_cameras_and_no_noise_the_cross_cost_is_zero_at_the_true_offset_only():
    sc = scene(noise=0.0)
    cfg = js.SyncConfig()
    ps, pe = PtzPath(sc["tr_s"], PathConfig(sigma_px=1.0)), PtzPath(sc["tr_e"], PathConfig(sigma_px=1.0))
    d0 = np.round(sc["delta"])
    pairs = js._pairs_for(sc["side"], sc["end"], sc["side"].pid, d0, 0.5, js._solved(sc["tr_s"]),
                          js._solved(sc["tr_e"]), cfg.kernel_frames)
    cross = js._Cross(ps, pe, pairs, cfg, d0)
    x = np.concatenate([ps.x0(), pe.x0(), [0.0]])
    cost = {}
    for d in np.round(np.arange(d0 - 0.5, d0 + 0.51, 0.05), 3):
        x[-1] = d
        cost[d] = float(np.sqrt(np.mean(np.sum(cross.raw(x)[0] ** 2, axis=1))))
    best = min(cost, key=cost.get)
    assert abs(best - sc["delta"]) <= 0.025 + 1e-9
    assert cost[best] < 0.02 and max(cost.values()) > 0.3


@pytest.mark.parametrize("match", ["ids", "ground"])
def test_the_joint_solve_recovers_a_sub_frame_offset_and_tightens_both_cameras(play, match):
    r = js.solve_joint(play["ms"], play["me"], play["side"], play["end"], offset0=np.round(play["delta"]),
                       fps=FPS, cfg=js.SyncConfig(match=match, min_pairs=100, n_boot=60))
    assert abs(r.offset - play["delta"]) < 0.1
    assert r.interval[0] < r.offset < r.interval[1] and r.interval[1] - r.interval[0] < 0.3
    assert r.transfer_px_after < r.transfer_px_before
    for meas, est, tru in ((play["ms"], r.track_s, play["tr_s"]), (play["me"], r.track_e, play["tr_e"])):
        assert np.median(ground_slide_px(est, tru)) < np.median(ground_slide_px(meas, tru))


def test_with_no_start_the_scan_finds_the_whole_frame_and_the_solve_the_fraction(play):
    r = js.solve_joint(play["ms"], play["me"], play["side"], play["end"], offset0=None, fps=FPS,
                       cfg=js.SyncConfig(min_pairs=100, n_boot=40, scan_range=(-5, 30)))
    assert abs(r.scan_best - play["delta"]) <= 1.0
    assert abs(r.offset - play["delta"]) < 0.1


def test_the_cross_jacobian_matches_finite_differences(play):
    cfg = js.SyncConfig()
    ps, pe = PtzPath(play["ms"], PathConfig()), PtzPath(play["me"], PathConfig())
    d0 = float(np.round(play["delta"]))
    pairs = js._pairs_for(play["side"], play["end"], play["side"].pid, d0, 0.5, js._solved(play["ms"]),
                          js._solved(play["me"]), cfg.kernel_frames)
    cross = js._Cross(ps, pe, pairs, cfg, d0)
    x = np.concatenate([ps.x0(), pe.x0(), [d0 + 0.17]])
    J = cross.jacobian(x, cross.n).tocsc()
    rng = np.random.default_rng(1)
    cols = np.r_[rng.choice(cross.n - 1, 25, replace=False), cross.n - 1]
    for c in cols:
        e = np.zeros(cross.n)
        e[c] = 1e-6
        fd = (cross.residuals(x + e) - cross.residuals(x - e)) / 2e-6
        np.testing.assert_allclose(J[:, c].toarray().ravel(), fd, atol=1e-3 * max(1.0, np.abs(fd).max()))


def test_too_few_pairs_is_refused(play):
    keep = play["side"].frame < 8
    few = js.Feet(play["side"].frame[keep], play["side"].pid[keep], play["side"].uv[keep])
    with pytest.raises(CalibrationError):
        js.solve_joint(play["ms"], play["me"], few, play["end"], offset0=np.round(play["delta"]), fps=FPS,
                       cfg=js.SyncConfig(min_pairs=200))


def test_a_duplicate_foot_is_refused():
    with pytest.raises(CalibrationError):
        js.Feet(np.array([0, 0]), np.array([3, 3]), np.zeros((2, 2)))


def test_the_held_out_ruler_scores_the_same_feet_and_prefers_the_true_offset(play):
    held = js.split_players(play["side"], 0.3)
    assert 1 <= len(held) < len(np.unique(play["side"].pid))
    truth = (play["tr_s"], play["tr_e"], play["delta"])
    off = (play["tr_s"], play["tr_e"], play["delta"] + 0.3)
    better = js.holdout_transfer(off, truth, play["side"], play["end"], held)
    worse = js.holdout_transfer(truth, off, play["side"], play["end"], held)
    assert better.improved and not worse.improved and better.n_pairs == worse.n_pairs > 50
    assert better.before_px == pytest.approx(worse.after_px)
    g = js.holdout_transfer(off, truth, play["side"], play["end"], held, js.SyncConfig(match="ground"))
    assert g.improved and g.n_pairs > 50


def test_a_pair_whose_transfer_misses_the_plane_is_an_outlier_not_a_perfect_fit(play):
    cfg = js.SyncConfig()
    ps, pe = PtzPath(play["ms"], PathConfig()), PtzPath(play["me"], PathConfig())
    d0 = float(np.round(play["delta"]))
    pairs = js._pairs_for(play["side"], play["end"], play["side"].pid, d0, 0.5, js._solved(play["ms"]),
                          js._solved(play["me"]), cfg.kernel_frames)
    pairs.Us[0] = -1e7          # a sideline foot far above the horizon: its ray never reaches the field
    cross = js._Cross(ps, pe, pairs, cfg, d0)
    x = np.concatenate([ps.x0(), pe.x0(), [d0]])
    assert not cross.valid(x)[0] and cross.valid(x)[1:].all()
    assert np.all(cross.raw(x)[0][0] == js.MISS_SIGMA)
