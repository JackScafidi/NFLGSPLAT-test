"""The endzone camera's common-mode offset is measured before the depth snap (review finding L15).

The sideline's own-id snap slides a body along its sideline ray onto the endzone's point for him, so
afterwards sideline-minus-endzone has no component along that ray: the endzone camera's bias along the
sideline's line of sight is invisible to an offset measured on snapped points, and the snap has already
copied it into every body it moved. pair_rule.EZ_COMMON_MODE_BEFORE_SNAP measures it on the unsnapped
points and corrects the endzone's points first (off by default)."""
import numpy as np

from nfl_gsplat.render import pair_rule as pr
from nfl_gsplat.render import play_timeline as pt
from nfl_gsplat.render.depth_snap import snap_ground

BIAS = np.array([0.45, 0.60])          # the endzone camera's ground-point bias (field x, field y), metres
N_BODIES, N_FRAMES = 12, 50


class _Track:
    """The sideline camera: ground centre (0, -60), conf 1 on every frame."""

    def __init__(self, n=N_FRAMES):
        self.R = [np.eye(3)] * n
        self.t = [np.array([0.0, 60.0, 0.0])] * n
        self.conf = np.ones(n)


def _scene(bias, seed=0):
    """``(truth, raw_side, end)``: each frame's true ground points, the sideline's (depth error along its own
    ray, 0.4 m sd, a few cm across) and the endzone's (``bias`` plus a few cm of noise)."""
    rng = np.random.default_rng(seed)
    cam = np.array([0.0, -60.0])
    start = rng.uniform([-20.0, -15.0], [20.0, 15.0], (N_BODIES, 2))
    truth, side, end = {}, {}, {}
    for f in range(N_FRAMES):
        truth[f], side[f], end[f] = {}, {}, {}
        for i in range(N_BODIES):
            p = start[i] + np.array([0.05 * f, 0.0])
            u = (p - cam) / np.linalg.norm(p - cam)
            truth[f][i] = p
            side[f][i] = p + u * rng.normal(0.0, 0.4) + rng.normal(0.0, 0.03, 2)
            end[f][i] = p + np.asarray(bias, float) + rng.normal(0.0, 0.05, 2)
    return truth, side, end


def _median_error(ground, truth):
    return np.median(np.stack([np.asarray(ground[f][i], float) - truth[f][i] for f in truth for i in truth[f]]), axis=0)


def test_common_mode_measured_before_snap():
    truth, side, end = _scene(BIAS)
    # what the loader did: snap first, measure after -- the depth (y) bias is gone from the estimate and in the bodies
    snapped_old, _ = snap_ground(side, end, _Track())
    _per, glob_old = pr.common_mode_offsets(snapped_old, end)
    assert abs(glob_old[1] - (-BIAS[1])) > 0.4
    assert _median_error(snapped_old, truth)[1] > 0.5
    # flag on: measured on the unsnapped points, the endzone corrected, then the snap
    snapped, n, cm_pre = pt._depth_snap_sideline(side, end, _Track(), cm_before_snap=True)
    _per, glob = cm_pre
    assert abs(glob[1] - (-BIAS[1])) < 0.05 and abs(glob[0] - (-BIAS[0])) < 0.05
    assert n > 0.8 * N_BODIES * N_FRAMES
    err = _median_error(snapped, truth)
    assert np.hypot(*err) < 0.1, err
    # the endzone-only bodies take the same offset, no second estimate
    ground = {f: {99: truth[f][0] + BIAS} for f in truth}
    views = {f: {99: ("endzone",)} for f in truth}
    rep = pr.common_mode_shift(ground, views, snapped, None, offsets=cm_pre)
    assert rep["moved"] == N_FRAMES
    assert np.hypot(*_median_error({f: {0: ground[f][99]} for f in ground}, {f: {0: truth[f][0]} for f in truth})) < 0.1


def test_flag_off_is_the_old_path():
    assert pr.EZ_COMMON_MODE_BEFORE_SNAP is False
    _truth, side, end = _scene(BIAS)
    got, n, cm_pre = pt._depth_snap_sideline(side, end, _Track(), cm_before_snap=False)
    want, n_want = snap_ground(side, end, _Track())
    assert cm_pre is None and n == n_want
    assert got.keys() == want.keys()
    for f in want:
        assert got[f].keys() == want[f].keys()
        for pid in want[f]:
            assert np.array_equal(np.asarray(got[f][pid]), np.asarray(want[f][pid]))
    # and the endzone-only shift with no offsets given is the one measured on what it is handed, as before
    ground = {f: {99: np.array([1.0, 2.0, 0.0])} for f in end}
    views = {f: {99: ("endzone",)} for f in end}
    ref = {f: {99: d[99].copy()} for f, d in ground.items()}
    pr.common_mode_shift(ground, views, got, end)
    per, glob = pr.common_mode_offsets(got, end)
    for f in ground:
        o = per.get(f, glob)
        assert np.allclose(ground[f][99], ref[f][99] + np.array([o[0], o[1], 0.0]))
    # the inputs are not changed by the correction
    end_copy = {f: {p: np.asarray(v).copy() for p, v in d.items()} for f, d in end.items()}
    pr.correct_endzone_common_mode(side, end)
    assert all(np.array_equal(end[f][p], end_copy[f][p]) for f in end for p in end[f])


def test_zero_bias_is_the_same_either_way():
    truth, side, end = _scene((0.0, 0.0), seed=1)
    off, n_off, _ = pt._depth_snap_sideline(side, end, _Track(), cm_before_snap=False)
    on, n_on, (_per, glob) = pt._depth_snap_sideline(side, end, _Track(), cm_before_snap=True)
    assert np.hypot(*glob) < 0.05
    assert abs(n_on - n_off) <= 0.02 * n_off
    d = np.stack([np.asarray(on[f][i]) - np.asarray(off[f][i]) for f in off for i in off[f] if i in on[f]])
    # no shift overall; frame to frame the on-path moves by the noise of a 12-body median of the sideline's own
    # depth error (0.4 m sd: ~0.15 m sd per frame, ~0.08 m at the median here), which the snapped estimate never saw
    assert np.hypot(*np.median(d, axis=0)) < 0.03
    assert np.median(np.hypot(d[:, 0], d[:, 1])) < 0.15
    assert np.hypot(*_median_error(on, truth)) < 0.1 and np.hypot(*_median_error(off, truth)) < 0.1
