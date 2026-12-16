"""render.gait's geodesic blend (GEODESIC_BLEND): slerp_rotvecs meets both ends as rotations, halves the angle on one
axis, and stays on the shortest arc across the pi wrap where the linear axis-angle mix swings through a large spurious
rotation; gait_sequence is unchanged with the flag off and differs only on ramp frames with it on."""
import numpy as np
from scipy.spatial.transform import Rotation

from nfl_gsplat.render import gait


def _dist(x, y):
    """Rotation angle (rad) between axis-angle arrays, per row."""
    x = np.asarray(x, float).reshape(-1, 3)
    y = np.asarray(y, float).reshape(-1, 3)
    return (Rotation.from_rotvec(x).inv() * Rotation.from_rotvec(y)).magnitude()


def test_slerp_rotvecs_meets_both_ends_and_halves_one_axis():
    rng = np.random.default_rng(3)
    a = rng.normal(0.0, 1.0, (5, 4, 3))
    b = rng.normal(0.0, 1.0, (5, 4, 3))
    assert _dist(gait.slerp_rotvecs(a, b, 0.0), a).max() < 1e-9
    assert _dist(gait.slerp_rotvecs(a, b, 1.0), b).max() < 1e-9
    w = rng.uniform(0.0, 1.0, (5, 1))                              # broadcast per frame over the joints
    out = gait.slerp_rotvecs(a, b, w)
    assert out.shape == a.shape
    ww = np.broadcast_to(w, (5, 4)).reshape(-1)
    d_ab = _dist(a, b)
    assert np.allclose(_dist(a, out), ww * d_ab, atol=1e-9)        # constant rate along the arc
    assert np.allclose(_dist(out, b), (1 - ww) * d_ab, atol=1e-9)  # ... and on it
    n = np.array([0.3, -0.8, 0.5]) / np.linalg.norm([0.3, -0.8, 0.5])
    half = gait.slerp_rotvecs(0.2 * n, 1.4 * n, 0.5)
    assert np.allclose(half, 0.8 * n, atol=1e-12)                  # the half angle about the shared axis


def test_geodesic_blend_crosses_the_pi_wrap_on_the_short_arc():
    """a = 3.0 rad about +y, b = 3.1 rad about +y written the other way round (2 pi - 3.1 about -y): 5.7 deg apart.
    The linear mix of the two vectors passes near the zero vector, ~150 deg from both."""
    n = np.array([0.0, 1.0, 0.0])
    a, b = 3.0 * n, -(2 * np.pi - 3.1) * n
    d_ab = float(_dist(a, b)[0])
    assert abs(np.degrees(d_ab) - np.degrees(0.1)) < 1e-6
    ws = np.linspace(0.0, 1.0, 21)
    geo = _dist(np.repeat(a[None], len(ws), 0), gait.slerp_rotvecs(np.repeat(a[None], len(ws), 0),
                                                                   np.repeat(b[None], len(ws), 0), ws))
    lin = _dist(np.repeat(a[None], len(ws), 0), (1 - ws)[:, None] * a + ws[:, None] * b)
    assert np.all(np.diff(geo) >= -1e-12) and geo.max() <= d_ab + 1e-9
    assert lin.max() > 2.0 and np.any(np.diff(lin) < 0)              # ~145 deg out and back
    # 143 deg about +x and 143 deg about an axis 160 deg away (nearly -x): 83 deg apart as rotations, but their vectors
    # point nearly opposite ways and the linear mix swings through the zero vector, 180 deg from a
    m = -np.array([np.cos(np.radians(20.0)), np.sin(np.radians(20.0)), 0.0])
    p, q = 2.5 * np.array([1.0, 0.0, 0.0]), 2.5 * m
    d_pq = float(_dist(p, q)[0])
    assert 80.0 < np.degrees(d_pq) < 86.0
    P, Q = np.repeat(p[None], len(ws), 0), np.repeat(q[None], len(ws), 0)
    geo = _dist(P, gait.slerp_rotvecs(P, Q, ws))
    assert np.all(np.diff(geo) >= -1e-12) and abs(geo[-1] - d_pq) < 1e-9 and geo.max() <= d_pq + 1e-9
    assert np.allclose(geo, ws * d_pq, atol=1e-9)
    lin = _dist(P, (1 - ws)[:, None] * p + ws[:, None] * q)
    assert lin.max() > 2.0 * d_pq and np.any(np.diff(lin) < 0)        # 178 deg out and back on this grid


def _runner(seed=0, T=90):
    """A runner who accelerates through RUN_M and slows again, fitted legs and arms off the gait's (hips flexed,
    abducted and twisted, noise on the rest), so the ramps have something to blend."""
    rng = np.random.default_rng(seed)
    sp = np.concatenate([np.linspace(0.0, 0.14, 30), np.full(30, 0.14), np.linspace(0.14, 0.0, 30)])
    xy = np.stack([np.cumsum(sp), np.zeros(T)], 1)
    go = (Rotation.from_rotvec([0.0, 0.0, -np.pi / 2]) * Rotation.from_rotvec([np.pi / 2, 0.0, 0.0])).as_rotvec()
    seq = []
    for t in range(T):
        bp = 0.15 * rng.standard_normal((21, 3))
        bp[0] = [-0.5 * np.sin(t / 6.0) - 0.2, 0.3, 0.2]
        bp[1] = [0.5 * np.sin(t / 6.0) - 0.2, -0.3, -0.2]
        seq.append((xy[t], bp, go))
    return seq


def test_gait_sequence_is_the_linear_formula_with_the_flag_off_and_differs_only_on_ramps_with_it_on(monkeypatch):
    seq = _runner()
    fit = np.array([s[1] for s in seq])
    for arms in (False, True):
        monkeypatch.setattr(gait, "ARMS", arms)
        rows = [0, 1, 3, 4, 6, 7] + ([15, 16, 17, 18] if arms else [])
        monkeypatch.setattr(gait, "GEODESIC_BLEND", False)
        target, rep1 = gait.gait_sequence(seq, blend=1)            # w = the on flags: the gait's own rotations
        lin, rep = gait.gait_sequence(seq, blend=10)
        on = np.zeros(len(seq), bool)
        on[np.flatnonzero(np.any(target != fit, axis=(1, 2)))] = True
        assert rep["on"] == rep1["on"] == on.sum() > 20
        w = gait.blend_weights(on, blend=10)
        ramp = (w > 0) & (w < 1)
        assert ramp.sum() == 18
        expect = fit.copy()                                        # the linear formula, written out here
        for t in np.flatnonzero(w > 0):
            expect[t, rows] = (1 - w[t]) * fit[t, rows] + w[t] * target[t, rows]
        assert np.array_equal(lin, expect)
        monkeypatch.setattr(gait, "GEODESIC_BLEND", True)
        geo, rep_g = gait.gait_sequence(seq, blend=10)
        assert rep_g == rep
        d = _dist(lin, geo).reshape(len(seq), 21)
        assert d[~ramp].max() < 1e-9                               # off frames and full-on frames: the same rotations
        assert d[ramp][:, rows].max() > 1e-3                       # the ramps: the geodesic, not the mix
        assert d[:, [r for r in range(21) if r not in rows]].max() == 0.0
        ts = np.flatnonzero(ramp)
        assert np.allclose(_dist(geo[ts][:, rows], gait.slerp_rotvecs(fit[ts][:, rows], target[ts][:, rows],
                                                                      w[ts][:, None])), 0.0, atol=1e-9)
