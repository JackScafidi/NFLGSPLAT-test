"""ptz_path: one smooth fixed-mount pan/tilt/zoom over a whole camera track (P01/E05).

A synthetic tripod camera on the sideline pans and zooms smoothly; each frame's "solve" is the
truth plus independent noise (rotation ~0.03 deg per axis, focal ~0.4 %), as a per-frame refit
gives."""
import numpy as np
import pytest

from nfl_gsplat.calibration.cameras_io import CameraTrack
from nfl_gsplat.calibration.ptz_path import (PathConfig, PtzPath, _centres, _MeasuredData,
                                             estimate_sigma_px, ground_slide_px, project,
                                             sample_points, smooth_track, track_jitter_px)
from nfl_gsplat.calibration.track_interp import _so3_exp
from nfl_gsplat.errors import CalibrationError

CENTRE = np.array([0.0, -75.0, 22.0])
F0 = 3500.0
T = 120


def look_at(centre, target):
    centre, target = np.asarray(centre, float), np.asarray(target, float)
    fwd = (target - centre) / np.linalg.norm(target - centre)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(fwd, right), fwd])


def cam_at(time, centre=CENTRE, f0=F0):
    """A tripod camera that pans and zooms smoothly: the truth at any real-valued time."""
    tgt = np.array([-20.0 + 0.12 * time, 3.0 * np.sin(time / 25.0), 0.0])
    R = look_at(centre, tgt)
    f = f0 * np.exp(0.003 * time)
    K = np.array([[f, 0, 960.0], [0, f, 540.0], [0, 0, 1]])
    return K, R, -R @ np.asarray(centre, float)


def make_track(K, R, C, conf=None):
    t = -np.einsum("nij,nj->ni", R, C)
    return CameraTrack(K=np.asarray(K, float), R=np.asarray(R, float), t=t,
                       conf=np.ones(len(R)) if conf is None else np.asarray(conf, float),
                       width=1920, height=1080)


def truth(n=T):
    Ks, Rs, _ = zip(*(cam_at(i) for i in range(n)))
    return make_track(Ks, Rs, np.tile(CENTRE, (n, 1)))


def noisy(tr, *, rot_deg=0.03, focal=0.004, seed=0, conf=None):
    rng = np.random.default_rng(seed)
    n = tr.num_frames
    R = _so3_exp(np.radians(rot_deg) * rng.standard_normal((n, 3))) @ tr.R
    K = tr.K.copy()
    s = np.exp(focal * rng.standard_normal(n))
    K[:, 0, 0] *= s
    K[:, 1, 1] *= s
    return make_track(K, R, _centres(tr), tr.conf if conf is None else conf)


def error_jitter_px(a, truth_track):
    """Per frame, the RMS second difference over frames of a's image error against the truth, at
    fixed ground points the truth's middle frame sees: how much a still foot jitters."""
    mids = np.arange(1, truth_track.num_frames - 1)
    X = sample_points(truth_track, mids, PathConfig(heights=(0.0,)))
    err = []
    for d in (-1, 0, 1):
        f = mids + d
        uv = []
        for tr in (a, truth_track):
            K = tr.K[f]
            uv.append(project(X, tr.R[f], _centres(tr)[f], K[:, 0, 0], K[:, 1, 1] / K[:, 0, 0],
                              K[:, 0, 2], K[:, 1, 2])[0])
        err.append(uv[0] - uv[1])
    d2 = err[2] - 2 * err[1] + err[0]
    return np.sqrt(np.mean(np.sum(d2 ** 2, -1), -1))


@pytest.fixture(scope="module")
def tr_true():
    return truth()


@pytest.fixture(scope="module")
def tr_noisy(tr_true):
    return noisy(tr_true)


@pytest.fixture(scope="module")
def res_noisy(tr_noisy):
    return smooth_track(tr_noisy)


# ------------------------------------------------------------------------------- what it is for

def test_smoothing_cuts_ground_jitter_and_slide(tr_true, tr_noisy, res_noisy):
    # measured: jitter 8.6 -> 0.48 px/frame^2, slide against the truth 3.5 -> 1.4 px (median)
    j_in = np.median(error_jitter_px(tr_noisy, tr_true))
    j_out = np.median(error_jitter_px(res_noisy.track, tr_true))
    assert j_out < j_in / 2
    assert j_out < j_in / 10                                     # in fact far more than 2x
    s_in = np.median(ground_slide_px(tr_noisy, tr_true))
    s_out = np.median(ground_slide_px(res_noisy.track, tr_true))
    assert s_out < s_in / 2
    assert len(res_noisy.downweighted) == 0                     # gaussian noise holds no outlier frame


def test_noise_free_track_comes_back_unchanged(tr_true):
    res = smooth_track(tr_true, PathConfig(sigma_px=1.0))
    assert ground_slide_px(res.track, tr_true).max() < 0.05
    res = smooth_track(tr_true)                                 # sigma measured (floors at 0.1 px)
    assert ground_slide_px(res.track, tr_true).max() < 0.05


def test_gaps_are_filled_close_to_the_truth_and_stay_unsolved(tr_true):
    conf = np.zeros(T)
    conf[::5] = 1.0
    conf[-1] = 1.0
    gap = np.flatnonzero(conf == 0)
    clean = make_track(tr_true.K, tr_true.R, _centres(tr_true), conf)
    res = smooth_track(clean, PathConfig(sigma_px=1.0))
    assert ground_slide_px(res.track, tr_true, frames=gap).max() < 0.2     # measured 0.09 px
    assert np.array_equal(res.track.conf, conf)
    # with noise on the solved frames the fill is no worse than a solved frame's own noise
    nz = noisy(tr_true, seed=1, conf=conf)
    res = smooth_track(nz, PathConfig(sigma_px=2.5))
    solved_noise = np.median(ground_slide_px(nz, tr_true))
    assert np.median(ground_slide_px(res.track, tr_true, frames=gap)) < solved_noise
    assert (res.track.conf[gap] == 0).all()


def test_an_outlier_frame_is_down_weighted_and_does_not_drag_its_neighbours(tr_true, tr_noisy, res_noisy):
    i = 60
    R = tr_noisy.R.copy()
    R[i] = _so3_exp(np.radians(np.array([[1.0, 0.0, 0.0]])))[0] @ R[i]
    bad = make_track(tr_noisy.K, R, _centres(tr_noisy))
    res = smooth_track(bad)
    assert i in res.downweighted and len(res.downweighted) == 1
    nb = [i - 2, i - 1, i + 1, i + 2]
    pull = ground_slide_px(res.track, res_noisy.track, frames=nb)
    assert pull.max() < 1.0                                     # measured 0.45 px (Huber tail: 2.5 px)
    assert ground_slide_px(res.track, tr_true, frames=[i])[0] < 5.0   # the jump itself (61 px) is gone
    huber = smooth_track(bad, PathConfig(loss="huber"))
    assert pull.max() < ground_slide_px(huber.track, res_noisy.track, frames=nb).max() / 3


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_shared_centre_recovers_the_tripod(tr_true, seed):
    """Per-frame solves whose centre wanders ~1 m, each re-aimed at the same target (so the image is
    nearly right, as a free-centre refit leaves it), plus rotation noise."""
    rng = np.random.default_rng(seed)
    Cs = CENTRE + rng.standard_normal((T, 3))
    Ks, Rs, _ = zip(*(cam_at(i, centre=Cs[i]) for i in range(T)))
    Rs = _so3_exp(np.radians(0.03) * rng.standard_normal((T, 3))) @ np.array(Rs)
    jt = make_track(Ks, Rs, Cs)
    res = smooth_track(jt, PathConfig(centre="shared"))
    assert np.linalg.norm(res.centre - CENTRE) < 0.5            # measured 0.05-0.37 m
    assert np.allclose(_centres(res.track), res.centre, atol=1e-9)
    assert np.median(ground_slide_px(res.track, tr_true)) < np.median(ground_slide_px(jt, tr_true)) / 2
    held = smooth_track(jt, PathConfig(centre="measured"))
    assert np.allclose(_centres(held.track), Cs, atol=1e-9)


def test_sigma_estimate_matches_the_injected_pixel_noise(tr_true):
    for seed in range(3):
        nz = noisy(tr_true, seed=seed)
        injected = np.sqrt(np.mean(ground_slide_px(nz, tr_true) ** 2) / 2)   # per coordinate
        est = estimate_sigma_px(nz, PathConfig())
        assert est == pytest.approx(injected, rel=0.3)           # measured within 0.5-8 %


def test_output_is_a_well_formed_track(tr_true):
    nz = noisy(tr_true, seed=3)
    K = nz.K.copy()
    K[:, 0, 2] = 950.0 + np.arange(T) * 0.1                       # off-centre, drifting principal point
    K[:, 1, 2] = 545.0
    K[:, 1, 1] = K[:, 0, 0] * 1.002                               # non-square pixels
    tr = make_track(K, nz.R, _centres(nz))
    out = smooth_track(tr).track
    assert out.K.shape == tr.K.shape and out.R.shape == tr.R.shape and out.t.shape == tr.t.shape
    assert out.conf.shape == tr.conf.shape and (out.width, out.height) == (1920, 1080)
    assert np.allclose(np.einsum("nji,njk->nik", out.R, out.R), np.eye(3), atol=1e-12)
    assert np.allclose(np.linalg.det(out.R), 1.0)
    assert np.allclose(out.K[:, :2, 2], K[:, :2, 2])
    assert np.allclose(out.K[:, 1, 1] / out.K[:, 0, 0], 1.002)
    assert np.allclose(out.K[:, 0, 1], 0.0) and np.allclose(out.K[:, 2], [0, 0, 1])


def test_a_tight_zoom_takes_a_finer_grid():
    """A sideline camera at f = 20000 sees 3 points of the 4 m grid; it is not a broken camera."""
    n = 60
    Ks, Rs, _ = zip(*(cam_at(i, f0=20000.0) for i in range(n)))
    tr = make_track(Ks, Rs, np.tile(CENTRE, (n, 1)))
    X = sample_points(tr, np.arange(n), PathConfig())
    assert len(np.unique(X.reshape(-1, 3), axis=0)) > 24          # distinct points, not repeats
    nz = noisy(tr, rot_deg=0.0055, seed=4)                       # ~1.9 px, as 0.03 deg is at f = 3500
    res = smooth_track(nz)
    # 3.1 -> 2.2 px: 0.0055 deg of noise is within the motion prior's 0.005 deg/frame^2, so less comes off
    assert np.median(ground_slide_px(res.track, tr)) < 0.8 * np.median(ground_slide_px(nz, tr))
    sky = make_track(Ks, np.stack([look_at(CENTRE, CENTRE + [0, 50, 30])] * n), np.tile(CENTRE, (n, 1)))
    with pytest.raises(CalibrationError, match="broken"):
        smooth_track(sky)


def test_errors(tr_true):
    conf = np.zeros(T)
    conf[7] = 1.0
    with pytest.raises(CalibrationError, match="solved frames"):
        smooth_track(make_track(tr_true.K, tr_true.R, _centres(tr_true), conf))
    with pytest.raises(ValueError, match="centre"):
        smooth_track(tr_true, PathConfig(centre="median"))
    with pytest.raises(ValueError, match="loss"):
        smooth_track(tr_true, PathConfig(loss="tukey"))


def test_track_jitter_reads_the_noise_from_the_track_alone(tr_true, tr_noisy, res_noisy):
    j_true, j_in, j_out = (track_jitter_px(t) for t in (tr_true, tr_noisy, res_noisy.track))
    assert np.isnan(j_in[[0, -1]]).all() and np.isfinite(j_in[1:-1]).all()
    assert np.nanmedian(j_true) < 0.2                            # a smooth pan and zoom: 0.06 px/frame^2
    injected = np.sqrt(np.mean(ground_slide_px(tr_noisy, tr_true) ** 2) / 2)
    assert np.nanmedian(j_in) == pytest.approx(np.sqrt(12) * injected, rel=0.3)   # 9.0 against 10.2
    assert np.nanmedian(j_out) < np.nanmedian(j_in) / 10         # 9.0 -> 0.49
    conf = np.ones(T)
    conf[50] = 0.0
    gapped = make_track(tr_noisy.K, tr_noisy.R, _centres(tr_noisy), conf)
    j = track_jitter_px(gapped)
    assert np.isnan(j[[49, 50, 51]]).all() and np.isfinite(j[[48, 52]]).all()


# ------------------------------------------------------------------------- the analytic Jacobian

def numeric_jacobian(fn, x, eps=1e-6):
    r0 = fn(x)
    J = np.empty((len(r0), len(x)))
    for j in range(len(x)):
        d = np.zeros_like(x)
        d[j] = eps
        J[:, j] = (fn(x + d) - fn(x - d)) / (2 * eps)
    return J


@pytest.mark.parametrize("centre", ["shared", "measured"])
def test_analytic_jacobian_matches_finite_differences(centre):
    n = 10
    tr = noisy(truth(n), seed=5)
    conf = np.ones(n)
    conf[3] = 0.0                                                 # a gap: no data rows for it
    conf[6] = 0.5                                                 # a weak frame: weighted rows
    tr = make_track(tr.K, tr.R, _centres(tr), conf)
    path = PtzPath(tr, PathConfig(centre=centre, sigma_px=1.7, points_per_frame=6))
    data = _MeasuredData(path)
    data.irls = np.linspace(0.3, 1.0, len(path.solved))           # non-uniform IRLS weights
    rng = np.random.default_rng(0)
    x = path.x0()
    x[path.n_c:] += 0.02 * rng.standard_normal(4 * n)             # w away from 0 so J_l(w) matters
    if path.n_c:
        x[:3] += rng.standard_normal(3)
    Ja = data.jacobian(x, path.n).toarray()
    Jn = numeric_jacobian(data.residuals, x)
    assert np.abs(Ja - Jn).max() < 1e-5 * max(1.0, np.abs(Jn).max())
    assert np.all(Ja[:, path.frame_cols(0, 3)] == 0.0)
    Pa = path.prior_jacobian(path.n).toarray()
    Pn = numeric_jacobian(path.prior_residuals, x)
    assert np.allclose(Pa, Pn, atol=1e-4 * np.abs(Pn).max())
    assert Pa.shape == (path.prior_rows(), path.n)


def test_the_held_out_ruler_prefers_the_smoother_on_noise_and_refuses_a_prior_too_stiff(tr_true, tr_noisy):
    from nfl_gsplat.calibration.ptz_path import holdout_score

    hs = holdout_score(tr_noisy)
    assert hs.n_frames > 100 and hs.smoother_wins
    clean = noisy(tr_true, rot_deg=0.0, focal=0.0)
    stiff = holdout_score(clean, PathConfig(rot_acc_deg=1e-5, zoom_acc=1e-7, sigma_px=1.0))
    assert not stiff.smoother_wins and stiff.baseline_px < 0.1
