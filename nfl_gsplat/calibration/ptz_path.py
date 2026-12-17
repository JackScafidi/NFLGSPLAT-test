"""A broadcast camera's whole path as one smooth pan, tilt and zoom on a fixed mount.

WHY. Every frame's camera is solved on its own (joint_solve._rescue_refit for the sideline,
08e's refit to the paint, 08l's endzone refit): an independent noisy estimate of rotation and
focal per frame, with no tie to its neighbours. A ground point then lands on a slightly different
pixel every frame, so a foot that stands still in the footage moves on the field (feet slide), and
the frames between solved ones are filled entry by entry (run_autocalib.assemble_track_from_results:
K, R and t interpolated independently, then a causal 1-euro filter with 99.7 px of pan lag). The
smoothing in joint_solve's staged solve only ever fixes the tripod centre; it never reaches the
cameras that are written.

WHAT. One robust least-squares problem over every frame of one camera:

    x = [C (3)] + per frame [w_i (3), l_i]         R_i = exp(w_i) R_ref,  f_i = exp(l_i)

* data: for each solved frame, field points that the MEASURED camera sees (ground grid, plus a
  plane at head height) are projected through the measured camera and through x; the residual is
  their pixel difference over ``sigma_px``. It weights every direction by how much it moves the
  image, so pan/zoom trades that the paint cannot tell apart cost nothing, and it is in the unit
  feet slide is seen in. Frames are down-weighted by IRLS on their own RMS (a frame whose solve
  jumped is an outlier frame, not a few outlier pixels): full weight up to ``huber_k`` sigma, then
  (k / rms)^2, the Cauchy loss's tail, whose pull falls as 1 / rms. A Huber tail (``loss="huber"``)
  keeps a constant pull: on a synthetic 1 degree jump in one frame it moved the neighbouring frames
  by 2.5 px against 0.45 px for the Cauchy tail, with the clean path unchanged
  (tests/test_ptz_path.py).
* prior: second differences of w (degrees per frame squared) and of log f (zoom fraction per
  frame squared), i.e. a constant-velocity (white-noise acceleration) motion model. Solved as a
  batch this is the MAP smoother, the same estimate a Rauch-Tung-Striebel smoother gives for that
  model (Barfoot, State Estimation for Robotics, ch. 3; Anderson et al., arXiv:1412.0630) and the
  offline counterpart of PTZ-SLAM's constant-velocity EKF (Lu, Chen and Little, BMVC 2019).
* the centre: one C for the whole play (``centre="shared"``: a tripod, as in PTZ-Calib,
  arXiv:2502.09075, and the two-point method, arXiv:1801.09005) or each frame's measured centre held
  (``centre="measured"``).

Unsolved frames (conf <= 0) carry no data term, so the prior fills them like a cubic spline; their
conf stays 0 in the output, so strict readers still skip them. The output keeps each frame's
principal point and pixel aspect.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from nfl_gsplat.calibration.track_interp import _so3_exp, _so3_log
from nfl_gsplat.errors import CalibrationError


@dataclass(frozen=True)
class PathConfig:
    sigma_px: float | None = None       # pixel noise of a solved frame's camera; None: measured from the
                                        # track's own frame-to-frame jitter (see estimate_sigma_px)
    rot_acc_deg: float = 0.005          # 1 sigma of rotation acceleration, degrees / frame^2 (per axis):
                                        # a pan reaching 10 deg/s over half a second at 59.94 fps
    zoom_acc: float = 2e-4              # 1 sigma of log-focal acceleration / frame^2: a 1.5x zoom in 1 s
    huber_k: float = 3.0                # frame RMS (in sigma) above which a frame is down-weighted
    loss: str = "cauchy"                # tail above huber_k: "cauchy" (weight (k/rms)^2) or "huber" (k/rms)
    irls_rounds: int = 3
    grid_m: float = 4.0                 # ground grid pitch for the data points
    heights: tuple[float, ...] = (0.0, 1.8)
    points_per_frame: int = 24
    field_half: tuple[float, float] = (65.0, 35.0)   # |x|, |y| of the sampled area (m), incl. benches
    max_iter: int = 30                  # damped Gauss-Newton iterations per IRLS round
    centre: str = "shared"              # "shared" (tripod) or "measured" (each frame's centre held)
    extra: dict = field(default_factory=dict)


# ----------------------------------------------------------------------------------------- geometry

def project(X, R, C, f, aspect, cx, cy):
    """Project points ``X`` [N, P, 3] through N cameras (R [N,3,3], C [N,3] or [3], f/aspect/cx/cy [N])
    -> ([N, P, 2] pixels, [N, P] depth)."""
    Xc = np.einsum("nij,npj->npi", R, X - np.asarray(C)[..., None, :] if np.ndim(C) == 2 else X - C)
    z = Xc[..., 2]
    zs = np.where(z > 1e-6, z, 1e-6)
    u = f[:, None] * Xc[..., 0] / zs + cx[:, None]
    v = (f * aspect)[:, None] * Xc[..., 1] / zs + cy[:, None]
    return np.stack([u, v], -1), z


def _centres(track) -> np.ndarray:
    return -np.einsum("nji,nj->ni", np.asarray(track.R, float), np.asarray(track.t, float))


def _field_grid(cfg: PathConfig, pitch: float) -> np.ndarray:
    gx = np.arange(-cfg.field_half[0], cfg.field_half[0] + 1e-9, pitch)
    gy = np.arange(-cfg.field_half[1], cfg.field_half[1] + 1e-9, pitch)
    G = np.stack(np.meshgrid(gx, gy, indexing="ij"), -1).reshape(-1, 2)
    return np.concatenate([np.c_[G, np.full(len(G), h)] for h in cfg.heights])


def sample_points(track, frames, cfg: PathConfig, rng_seed: int = 0) -> np.ndarray:
    """[len(frames), P, 3] world points each frame's measured camera sees inside its image.

    A fixed field grid at each height in ``cfg.heights``, kept where it projects inside the image
    with a 5 % margin and in front of the camera, then ``points_per_frame`` spread evenly over the
    kept ones (sorted along the image diagonal so they span the view). A frame zoomed in so far that
    the ``grid_m`` grid gives it fewer than ``points_per_frame`` points takes a grid of half the pitch,
    down to 1/16 of it (a 4 m grid left a sideline camera at f = 20000 with 3 points). A frame that
    still sees fewer than four points raises: it cannot carry a data term."""
    K = np.asarray(track.K, float)
    R = np.asarray(track.R, float)
    C = _centres(track)
    grids = {}
    P = cfg.points_per_frame
    out = np.empty((len(frames), P, 3))
    mw, mh = 0.05 * track.width, 0.05 * track.height
    for k, i in enumerate(frames):
        f, a = K[i, 0, 0], K[i, 1, 1] / K[i, 0, 0]
        for level in range(5):
            if level not in grids:
                grids[level] = _field_grid(cfg, cfg.grid_m / 2 ** level)
            W = grids[level]
            uv, z = project(W[None], R[i][None], C[i], np.array([f]), np.array([a]),
                            np.array([K[i, 0, 2]]), np.array([K[i, 1, 2]]))
            uv, z = uv[0], z[0]
            ok = (z > 1.0) & (uv[:, 0] > mw) & (uv[:, 0] < track.width - mw) & (uv[:, 1] > mh) \
                & (uv[:, 1] < track.height - mh)
            idx = np.flatnonzero(ok)
            if len(idx) >= P:
                break
        if len(idx) < 4:
            raise CalibrationError(
                f"frame {i}: the measured camera sees {len(idx)} field points inside the image even on a "
                f"{cfg.grid_m / 16:g} m grid; its camera is broken there (set its conf to 0 or fix the solve) "
                "before smoothing")
        order = idx[np.argsort(uv[idx, 0] + uv[idx, 1], kind="mergesort")]
        out[k] = W[order[np.linspace(0, len(order) - 1, P).round().astype(int)]]
    return out


def _skew(v):
    S = np.zeros(v.shape[:-1] + (3, 3))
    S[..., 0, 1], S[..., 0, 2] = -v[..., 2], v[..., 1]
    S[..., 1, 0], S[..., 1, 2] = v[..., 2], -v[..., 0]
    S[..., 2, 0], S[..., 2, 1] = -v[..., 1], v[..., 0]
    return S


def left_jacobian(w):
    """SO(3) left Jacobian [N,3,3]: exp(w + dw) = exp(J_l(w) dw) exp(w) to first order."""
    th = np.linalg.norm(w, axis=-1)[..., None, None]
    W = _skew(w)
    small = th < 1e-8
    ths = np.where(small, 1.0, th)
    a = np.where(small, 0.5, (1 - np.cos(ths)) / ths ** 2)
    b = np.where(small, 1.0 / 6.0, (ths - np.sin(ths)) / ths ** 3)
    return np.eye(3) + a * W + b * (W @ W)


def projection_jacobian(X, R, C, f, aspect, w):
    """d(pixel)/d(w, log f) [N,P,2,4] and d(pixel)/dC [N,P,2,3] for ``project`` with R = exp(w) R_ref.

    Xc = R (X - C); a rotation perturbation dw moves Xc by -[Xc]x J_l(w) dw."""
    D = X - (np.asarray(C)[..., None, :] if np.ndim(C) == 2 else C)
    Xc = np.einsum("nij,npj->npi", R, D)
    z = np.where(Xc[..., 2] > 1e-6, Xc[..., 2], 1e-6)
    fx = f[:, None]
    fy = (f * aspect)[:, None]
    dpi = np.zeros(Xc.shape[:-1] + (2, 3))                     # d(u, v)/d(Xc)
    dpi[..., 0, 0] = fx / z
    dpi[..., 0, 2] = -fx * Xc[..., 0] / z ** 2
    dpi[..., 1, 1] = fy / z
    dpi[..., 1, 2] = -fy * Xc[..., 1] / z ** 2
    dXc_dw = -_skew(Xc) @ left_jacobian(w)[:, None]            # [N,P,3,3]
    J = np.empty(Xc.shape[:-1] + (2, 4))
    J[..., :3] = dpi @ dXc_dw
    J[..., 0, 3] = fx * Xc[..., 0] / z
    J[..., 1, 3] = fy * Xc[..., 1] / z
    JC = dpi @ (-R)[:, None]                                    # [N,P,2,3]
    return J, JC


# ------------------------------------------------------------------------------------------- model

class PtzPath:
    """The parameter block of one camera over ``T`` frames: per frame (w, log f), plus C.

    ``x`` holds C (3 values, absent when ``centre="measured"``) then T rows of (w0, w1, w2, l)."""

    def __init__(self, track, cfg: PathConfig = PathConfig()):
        if cfg.centre not in ("shared", "measured"):
            raise ValueError(f"centre must be 'shared' or 'measured', got {cfg.centre!r}")
        if cfg.loss not in ("cauchy", "huber"):
            raise ValueError(f"loss must be 'cauchy' or 'huber', got {cfg.loss!r}")
        self.track, self.cfg = track, cfg
        conf = np.asarray(track.conf, float)
        self.T = len(conf)
        self.solved = np.flatnonzero(conf > 0)
        if len(self.solved) < 2:
            raise CalibrationError(f"camera track has {len(self.solved)} solved frames; a path needs 2+")
        K = np.asarray(track.K, float)
        R = np.asarray(track.R, float)
        self.cx, self.cy = K[:, 0, 2].copy(), K[:, 1, 2].copy()
        self.aspect = K[:, 1, 1] / K[:, 0, 0]
        self.weight = np.clip(conf, 0.0, 1.0)
        mid = self.solved[len(self.solved) // 2]
        self.R_ref = R[mid].copy()
        self.C_meas = _centres(track)
        # Every frame's centre: measured where solved, interpolated in gaps (only used for "measured").
        for d in range(3):
            self.C_meas[:, d] = np.interp(np.arange(self.T), self.solved, self.C_meas[self.solved, d])
        self.n_c = 3 if cfg.centre == "shared" else 0
        self.n = self.n_c + 4 * self.T
        self.sigma_px = float(cfg.sigma_px) if cfg.sigma_px is not None else estimate_sigma_px(track, cfg)

    # -- packing
    def x0(self) -> np.ndarray:
        R = np.asarray(self.track.R, float)
        f = np.asarray(self.track.K, float)[:, 0, 0]
        s = self.solved
        w = _so3_log(R[s] @ self.R_ref.T)
        wl = np.c_[w, np.log(f[s])]
        allf = np.arange(self.T)
        rows = np.stack([np.interp(allf, s, wl[:, d]) for d in range(4)], 1)
        parts = [np.median(self.C_meas[s], axis=0)] if self.n_c else []
        return np.concatenate(parts + [rows.ravel()])

    def unpack(self, x):
        rows = x[self.n_c:].reshape(self.T, 4)
        C = x[:3] if self.n_c else self.C_meas
        return C, rows[:, :3], rows[:, 3]

    def cameras(self, x, frames=None):
        """(R [N,3,3], C [N,3] or [3], f [N]) at integer ``frames`` (default all)."""
        C, w, lf = self.unpack(x)
        if frames is None:
            frames = np.arange(self.T)
        R = _so3_exp(w[frames]) @ self.R_ref
        Cf = C if self.n_c else C[frames]
        return R, Cf, np.exp(lf[frames])

    def cameras_at(self, x, times):
        """Cameras at fractional ``times`` [N] (inside [0, T-1]): w and log f linear between frames
        (exponential coordinates about R_ref, so this is the geodesic to first order), centre shared
        or interpolated. Returns (R, C [N,3], f, aspect, cx, cy, i0, a)."""
        C, w, lf = self.unpack(x)
        t = np.asarray(times, float)
        i0 = np.clip(np.floor(t).astype(np.int64), 0, self.T - 2)
        a = t - i0
        wi = (1 - a)[:, None] * w[i0] + a[:, None] * w[i0 + 1]
        li = (1 - a) * lf[i0] + a * lf[i0 + 1]
        R = _so3_exp(wi) @ self.R_ref
        if self.n_c:
            Ci = np.broadcast_to(C, (len(t), 3))
        else:
            Ci = (1 - a)[:, None] * C[i0] + a[:, None] * C[i0 + 1]

        def lerp(q):
            return (1 - a) * q[i0] + a * q[i0 + 1]
        return R, Ci, np.exp(li), lerp(self.aspect), lerp(self.cx), lerp(self.cy), i0, a

    # -- residual blocks
    def prior_rows(self) -> int:
        return 4 * max(self.T - 2, 0)

    def prior_residuals(self, x) -> np.ndarray:
        _C, w, lf = self.unpack(x)
        if self.T < 3:
            return np.zeros(0)
        d2w = (w[2:] - 2 * w[1:-1] + w[:-2]) / np.radians(self.cfg.rot_acc_deg)
        d2l = (lf[2:] - 2 * lf[1:-1] + lf[:-2]) / self.cfg.zoom_acc
        return np.c_[d2w, d2l].ravel()

    def prior_jacobian(self, ncols: int, col0: int = 0):
        """The (constant) sparse Jacobian of ``prior_residuals``, columns offset by ``col0``."""
        from scipy.sparse import coo_matrix

        m = max(self.T - 2, 0)
        k = np.repeat(np.arange(m), 4)
        d = np.tile(np.arange(4), m)
        rows = np.repeat(4 * k + d, 3)
        cols = col0 + self.n_c + 4 * (np.repeat(k, 3) + np.tile([0, 1, 2], 4 * m)) + np.repeat(d, 3)
        scale = np.where(d < 3, 1.0 / np.radians(self.cfg.rot_acc_deg), 1.0 / self.cfg.zoom_acc)
        vals = np.repeat(scale, 3) * np.tile([1.0, -2.0, 1.0], 4 * m)
        return coo_matrix((vals, (rows, cols)), shape=(4 * m, ncols)).tocsr()

    def frame_cols(self, col0: int, i: int) -> slice:
        return slice(col0 + self.n_c + 4 * i, col0 + self.n_c + 4 * i + 4)


class _MeasuredData:
    """The data term: measured cameras' pixels of sampled field points, per solved frame."""

    def __init__(self, path: PtzPath, rng_seed: int = 0):
        self.path = path
        cfg = path.cfg
        tr = path.track
        s = path.solved
        self.X = sample_points(tr, s, cfg, rng_seed)                       # [S, P, 3]
        K = np.asarray(tr.K, float)[s]
        uv, _ = project(self.X, np.asarray(tr.R, float)[s], path.C_meas[s], K[:, 0, 0],
                        path.aspect[s], path.cx[s], path.cy[s])
        self.uv = uv
        self.w_frame = np.sqrt(path.weight[s])                             # conf as a precision weight
        self.irls = np.ones(len(s))

    @property
    def rows(self) -> int:
        return self.X.shape[0] * self.X.shape[1] * 2

    def residuals(self, x, unweighted: bool = False) -> np.ndarray:
        p = self.path
        s = p.solved
        R, C, f = p.cameras(x, s)
        uv, _ = project(self.X, R, C, f, p.aspect[s], p.cx[s], p.cy[s])
        r = (uv - self.uv) / p.sigma_px                                # [S, P, 2]
        if unweighted:
            return r
        return (r * (self.w_frame * np.sqrt(self.irls))[:, None, None]).ravel()

    def jacobian(self, x, ncols: int, col0: int = 0):
        from scipy.sparse import coo_matrix

        p = self.path
        s = p.solved
        C, w, _l = p.unpack(x)
        R, Cf, f = p.cameras(x, s)
        J, JC = projection_jacobian(self.X, R, Cf, f, p.aspect[s], w[s])
        scale = (self.w_frame * np.sqrt(self.irls))[:, None, None, None] / p.sigma_px
        J, JC = J * scale, JC * scale
        S, P = len(s), self.X.shape[1]
        row = np.arange(S * P * 2).reshape(S, P, 2)
        rows = [np.repeat(row[..., None], 4, -1).ravel()]
        cols = [(col0 + p.n_c + 4 * s[:, None, None, None] + np.arange(4)).repeat(P, 1).repeat(2, 2).ravel()]
        vals = [J.ravel()]
        if p.n_c:
            rows.append(np.repeat(row[..., None], 3, -1).ravel())
            cols.append(np.broadcast_to(col0 + np.arange(3), JC.shape).ravel())
            vals.append(JC.ravel())
        return coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                          shape=(self.rows, ncols)).tocsr()

    def reweight(self, x) -> np.ndarray:
        """IRLS weights per frame from its RMS residual in sigma units (``cfg.loss``); returns the RMS."""
        r = self.residuals(x, unweighted=True)
        rms = np.sqrt(np.mean(np.sum(r ** 2, -1), -1))
        k = self.path.cfg.huber_k
        tail = k / np.maximum(rms, 1e-12)
        self.irls = np.where(rms <= k, 1.0, tail ** 2 if self.path.cfg.loss == "cauchy" else tail)
        return rms


def gauss_newton(fn, jac, x0, *, max_iter: int = 30, tol: float = 1e-10):
    """Damped Gauss-Newton (Levenberg-Marquardt) with a sparse direct solve of the normal equations.

    The problems here are sparse and banded (each frame couples to its two neighbours and the
    centre), so ``J^T J`` factorises in time linear in the frames; scipy's trf with LSMR took 60+
    evaluations to get as far. Returns (x, cost, iterations)."""
    from scipy.sparse import diags
    from scipy.sparse.linalg import spsolve

    x = np.asarray(x0, float).copy()
    r = fn(x)
    cost = 0.5 * float(r @ r)
    lam = 1e-4
    it = 0
    for it in range(1, max_iter + 1):
        J = jac(x)
        g = J.T @ r
        A = (J.T @ J).tocsc()
        dA = A.diagonal()
        improved = False
        for _ in range(12):
            step = -spsolve(A + diags(lam * np.maximum(dA, 1e-12)), g)
            xn = x + step
            rn = fn(xn)
            cn = 0.5 * float(rn @ rn)
            if np.isfinite(cn) and cn < cost:
                improved = True
                break
            lam *= 10.0
        if not improved:
            break
        rel = (cost - cn) / max(cost, 1e-300)
        x, r, cost = xn, rn, cn
        lam = max(lam / 10.0, 1e-9)
        if rel < tol or np.linalg.norm(step) < tol * (1.0 + np.linalg.norm(x)):
            break
    return x, cost, it


def _triples(track) -> np.ndarray:
    """Frames whose own camera and both neighbours' are solved."""
    conf = np.asarray(track.conf, float)
    return np.flatnonzero((conf[1:-1] > 0) & (conf[:-2] > 0) & (conf[2:] > 0)) + 1


def _second_difference_px(track, mid, cfg: PathConfig) -> np.ndarray:
    """[len(mid), P, 2]: for each frame in ``mid``, the second difference over frames mid-1, mid,
    mid+1 of where the track puts the ground points frame mid sees."""
    c = PathConfig(**{**cfg.__dict__, "heights": (0.0,)})
    X = sample_points(track, mid, c)
    K = np.asarray(track.K, float)
    R = np.asarray(track.R, float)
    C = _centres(track)
    uvs = []
    for d in (-1, 0, 1):
        f = mid + d
        uv, _ = project(X, R[f], C[f], K[f, 0, 0], K[f, 1, 1] / K[f, 0, 0], K[f, 0, 2], K[f, 1, 2])
        uvs.append(uv)
    return uvs[2] - 2 * uvs[1] + uvs[0]


def estimate_sigma_px(track, cfg: PathConfig, default: float = 2.0) -> float:
    """The per-frame pixel noise of a track, from its own jitter.

    For three consecutive solved frames, the second difference of where they put the middle frame's
    field points is the camera noise (6 sigma^2 per coordinate if it is white) plus the true motion's
    acceleration, which over one frame is far smaller. The robust spread (1.4826 MAD) over every such
    triple gives sigma; ``default`` when fewer than 10 triples exist."""
    mid = _triples(track)
    if len(mid) < 10:
        return default
    mid = mid[np.linspace(0, len(mid) - 1, min(len(mid), 200)).round().astype(int)]
    d2 = _second_difference_px(track, mid, PathConfig(**{**cfg.__dict__, "points_per_frame": 8})).reshape(-1)
    mad = np.median(np.abs(d2 - np.median(d2)))
    return float(max(1.4826 * mad / np.sqrt(6.0), 0.1))


def track_jitter_px(track, cfg: PathConfig = PathConfig()) -> np.ndarray:
    """Per frame [T], how much a still ground point jitters in the image, from the track alone.

    The RMS over the ground points frame i sees of the length of the second difference (frames
    i-1, i, i+1) of where the track puts them, in px / frame^2: the part of a fixed point's image
    motion that a camera moving at constant velocity does not explain. White per-frame camera noise
    of sigma px per coordinate reads sqrt(12) sigma; a smooth pan or zoom reads near 0. NaN where
    the frame or a neighbour is unsolved (conf <= 0)."""
    out = np.full(len(np.asarray(track.conf)), np.nan)
    mid = _triples(track)
    if len(mid):
        d2 = _second_difference_px(track, mid, cfg)
        out[mid] = np.sqrt(np.mean(np.sum(d2 ** 2, -1), -1))
    return out


@dataclass
class PathResult:
    track: object                       # the smoothed CameraTrack
    centre: np.ndarray                  # [3] the shared centre, or the median of the held ones
    frame_rms_px: np.ndarray            # [T] RMS of measured vs smoothed over each frame's points (NaN unsolved)
    downweighted: np.ndarray            # solved frames the IRLS gave weight < 1 at the end
    cost: float
    nfev: int
    sigma_px: float                     # the data term's pixel sigma (given or measured)


def smooth_track(track, cfg: PathConfig = PathConfig()) -> PathResult:
    """The whole camera path as one smooth fixed-mount pan/tilt/zoom (see the module docstring).

    Returns the smoothed track (same frames, K's principal point and aspect, conf) and per-frame
    diagnostics. The solve is sparse (each row touches one or three frames and C), so it scales
    linearly with the number of frames."""
    from scipy.sparse import vstack

    path = PtzPath(track, cfg)
    data = _MeasuredData(path)
    Jp = path.prior_jacobian(path.n)

    def fn(x):
        return np.concatenate([data.residuals(x), path.prior_residuals(x)])

    def jac(x):
        return vstack([data.jacobian(x, path.n), Jp]).tocsr()

    x = path.x0()
    nfev = 0
    cost = np.nan
    for _ in range(max(1, cfg.irls_rounds)):
        x, cost, n_it = gauss_newton(fn, jac, x, max_iter=cfg.max_iter)
        nfev += n_it
        data.reweight(x)
    rms = data.reweight(x) * path.sigma_px
    R, C, f = path.cameras(x)
    Cm = np.broadcast_to(C, (path.T, 3))
    K = np.asarray(track.K, float).copy()
    K[:, 0, 0] = f
    K[:, 1, 1] = f * path.aspect
    t = -np.einsum("nij,nj->ni", R, Cm)
    from nfl_gsplat.calibration.cameras_io import CameraTrack

    out = CameraTrack(K=K, R=R, t=t, conf=np.asarray(track.conf, float).copy(),
                      width=track.width, height=track.height)
    frame_rms = np.full(path.T, np.nan)
    frame_rms[path.solved] = rms
    return PathResult(track=out, centre=np.median(Cm, axis=0), frame_rms_px=frame_rms,
                      downweighted=path.solved[data.irls < 1.0], cost=float(cost), nfev=nfev, sigma_px=path.sigma_px)


def ground_slide_px(track_a, track_b, frames=None, cfg: PathConfig = PathConfig()) -> np.ndarray:
    """Per frame, the RMS pixel distance between where ``track_a`` and ``track_b`` put the same
    field points (those ``track_b`` sees on the ground). The instrument for feet sliding: a still
    foot moves on the field by this much, measured in the image."""
    tb = track_b
    frames = np.flatnonzero(np.asarray(tb.conf) > 0) if frames is None else np.asarray(frames)
    c = PathConfig(**{**cfg.__dict__, "heights": (0.0,)})
    X = sample_points(tb, frames, c)
    out = []
    for tr in (track_a, tb):
        K = np.asarray(tr.K, float)[frames]
        uv, _ = project(X, np.asarray(tr.R, float)[frames], _centres(tr)[frames], K[:, 0, 0],
                        K[:, 1, 1] / K[:, 0, 0], K[:, 0, 2], K[:, 1, 2])
        out.append(uv)
    return np.sqrt(np.mean(np.sum((out[0] - out[1]) ** 2, -1), -1))


@dataclass
class HoldoutScore:
    """Held-out ruler of a smoother: median ground slide (px) at held-out solved frames between each
    candidate's camera there and the measured one, for the smoother and for the baseline."""

    smooth_px: float
    baseline_px: float
    n_frames: int

    @property
    def smoother_wins(self) -> bool:
        return bool(np.isfinite(self.smooth_px) and np.isfinite(self.baseline_px)
                    and self.smooth_px < self.baseline_px)


def holdout_score(track, cfg: PathConfig = PathConfig(), every: int = 4) -> HoldoutScore:
    """Score the smoother on frames it never saw (the "beats what it corrects, measured" ruler).

    In ``every`` folds, every ``every``-th solved frame (whose two neighbours are solved and kept) is
    set unsolved, the path is smoothed, and its camera at the held frame is compared with that frame's
    measured camera by ``ground_slide_px``. The baseline is what the pipeline would do without the
    smoother: the held frame read between its two neighbours (``track_interp``, slerp on R, linear on
    K and the centre). The measured camera is truth plus noise independent of both predictions, so
    both medians carry the same noise and the smaller one is the better prediction of the truth.
    A fit's own residuals cannot show this: a constant-velocity smoother lowers jitter by construction."""
    from nfl_gsplat.calibration.cameras_io import CameraTrack
    from nfl_gsplat.calibration.track_interp import interpolate_cameras

    conf = np.asarray(track.conf, float)
    T = len(conf)
    K, R, t = (np.asarray(a, float) for a in (track.K, track.R, track.t))
    sm, bl = [], []
    for k in range(every):
        f = np.arange(k, T, every)
        f = f[(f >= 1) & (f <= T - 2)]
        f = f[(conf[f] > 0) & (conf[f - 1] > 0) & (conf[f + 1] > 0)]
        if not len(f):
            continue
        cmask = conf.copy()
        cmask[f] = 0.0
        masked = CameraTrack(K=K, R=R, t=t, conf=cmask, width=track.width, height=track.height)
        res = smooth_track(masked, cfg)
        sm.append(ground_slide_px(res.track, track, frames=f, cfg=cfg))
        idx = np.stack([f - 1, f + 1], 1).reshape(-1)
        pair = CameraTrack(K=K[idx], R=R[idx], t=t[idx], conf=np.ones(len(idx)), width=track.width,
                           height=track.height)
        Kb, Rb, tb = interpolate_cameras(pair, 2.0 * np.arange(len(f)) + 0.5)
        Kc, Rc, tc = K.copy(), R.copy(), t.copy()
        Kc[f], Rc[f], tc[f] = Kb, Rb, tb
        base = CameraTrack(K=Kc, R=Rc, t=tc, conf=conf, width=track.width, height=track.height)
        bl.append(ground_slide_px(base, track, frames=f, cfg=cfg))
    if not sm:
        return HoldoutScore(float("nan"), float("nan"), 0)
    s, b = np.concatenate(sm), np.concatenate(bl)
    return HoldoutScore(float(np.median(s)), float(np.median(b)), int(len(s)))
