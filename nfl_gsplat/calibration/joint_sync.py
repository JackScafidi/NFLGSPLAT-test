"""Both broadcast cameras and the clip offset, solved together (E01, E02, E04).

WHY. Today the endzone camera is solved assuming the two clips start together (08, 08h and
cross_cam_calib all pair the views at lag 0), and the offset is measured afterwards THROUGH that
camera (05o), on ids that 08i paired at lag 0. A runner at 8 m/s is 2 m from himself in play 1's
15 frames, and that error is fitted into the endzone's pointing before the offset is ever measured:
the measurement is circular. 05o's ruler is also blind in one direction: it scores the miss between
two 3-D rays, and near-horizontal, near-perpendicular rays always meet in plan view, so a runner
moving diagonally to both cameras shows 0.011 m of miss for 2 m of sync error (E02).

WHAT. One robust least-squares problem over

    x = [sideline path (C_s, per frame w, log f)] + [endzone path (C_e, ...)] + [delta]

with three kinds of rows:

* each camera's own data and prior, exactly as ptz_path's smoother: its measured (paint-solved)
  per-frame cameras as an image-space prior, and constant-velocity smoothness (so both cameras come
  out smoothed too);
* cross-view rows: the same player's ankle midpoint, seen by the sideline at frame ``f`` and by the
  endzone at time ``f + delta`` (the endzone pixel and camera both read between its frames, the
  interpolated-trajectory model of Albl et al., CVPR 2017, arXiv:1704.06843). Feet are on the
  ground, so the two views are related by the ground-plane homography of that instant; the residual
  is the SYMMETRIC TRANSFER error (Hartley and Zisserman, 2nd ed., ch. 4): sideline pixel -> ground
  -> endzone pixel against the observed endzone pixel, and the reverse, in pixels over the keypoint
  sigma. A sync error moves the transferred point by the player's whole ground displacement in
  both images, whichever way he runs, so diagonal runners count as much as any;
* nothing else: delta is continuous and shared by every pair.

Pairs are re-weighted by a Cauchy IRLS (a mismatched pair or a foot in the air is an outlier pair),
and the solve runs in rounds: delta moves at most ``window`` frames inside a round (so the frames
each row reads stay fixed), then the window is re-centred, and with ``match="ground"`` the pairs are
re-matched per frame by Hungarian assignment on ground distance at the new delta, so the solve never
trusts ids paired at lag 0 (Lee, Nishino and Nobuhara, arXiv:2502.12546, iterate re-association
with the offset the same way). An integer scan on ground distance gives the start when no offset is
known. The interval on delta is a bootstrap over players with the cameras held at the solution.

Units: sideline frame ``f`` sits beside endzone time ``f + delta`` (05o's convention).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from nfl_gsplat.calibration.ptz_path import (
    PathConfig,
    PtzPath,
    _MeasuredData,
    gauss_newton,
    project,
)
from nfl_gsplat.errors import CalibrationError

MISS_SIGMA: float = 10.0           # residual (sigma units) of a transfer that misses the plane
ANKLE_Z_M: float = 0.08            # the ankle joint above the turf (fit_mono2d.ANKLE_ABOVE_SOLE_M)


@dataclass(frozen=True)
class SyncConfig:
    path_s: PathConfig = PathConfig()
    path_e: PathConfig = PathConfig()
    sigma_feet_px: float = 4.0         # pixel noise of an ankle midpoint, both views
    kernel_frames: float = 1.0         # Gaussian read of each view's foot track (sd, frames); _kernel
    foot_z: float = ANKLE_Z_M
    window: float = 0.5                # delta moves at most this many frames inside one round
    rounds: int = 8
    irls_k: float = 3.0                # pair residual (sigma units) above which a pair is down-weighted
    gn_iter: int = 15
    match: str = "ids"                 # "ids": same id in both views; "ground": Hungarian per frame
    gate_m: float = 1.5                # ground-match gate (m)
    scan_range: tuple[int, int] | None = (-40, 10)   # integer scan when no offset is given
    speed_min: float = 3.0             # m/s: the scan scores the sideline's movers only
    min_pairs: int = 200
    n_boot: int = 200
    extra: dict = field(default_factory=dict)


@dataclass
class Feet:
    """One view's ankle-midpoint observations: ``frame`` [N] int, ``pid`` [N] int, ``uv`` [N, 2]."""

    frame: np.ndarray
    pid: np.ndarray
    uv: np.ndarray

    def __post_init__(self):
        self.frame = np.asarray(self.frame, np.int64)
        self.pid = np.asarray(self.pid, np.int64)
        self.uv = np.asarray(self.uv, float).reshape(-1, 2)
        if not (len(self.frame) == len(self.pid) == len(self.uv)):
            raise ValueError("Feet: frame, pid and uv must have the same length")
        key = self.frame * (1 << 32) + self.pid
        if len(np.unique(key)) != len(key):
            raise CalibrationError("Feet: a (frame, id) appears twice; one foot point per player per frame")


def feet_from_keypoints(kdf, cam: str, *, min_conf: float = 0.5, id_col: str = "global_player_id") -> Feet:
    """Ankle midpoints (COCO 15, 16, both at ``min_conf``) of one camera from keypoints_2d.parquet."""
    k = kdf[(kdf["cam"] == cam) & kdf["joint"].isin((15, 16)) & (kdf["conf"] >= min_conf) & (kdf[id_col] >= 0)]
    if k.duplicated(["frame", id_col, "joint"]).any():
        raise CalibrationError(f"keypoints: the {cam} view has a (frame, id, joint) twice; rerun 05m")
    g = k.groupby(["frame", id_col])
    both = g["joint"].transform("size") == 2
    m = k[both].groupby(["frame", id_col])[["x", "y"]].mean().reset_index()
    return Feet(m["frame"].to_numpy(), m[id_col].to_numpy(), m[["x", "y"]].to_numpy(float))


# ----------------------------------------------------------------------------------------- geometry

def _rays_to_plane(R, C, f, aspect, cx, cy, uv, z):
    """Ground points (at height ``z``) of pixels ``uv`` [N,2] through per-row cameras; NaN where the
    ray does not reach the plane in front of the camera."""
    d_cam = np.stack([(uv[:, 0] - cx) / f, (uv[:, 1] - cy) / (f * aspect), np.ones(len(uv))], 1)
    d = np.einsum("nji,nj->ni", R, d_cam)                   # R^T d_cam
    C = np.broadcast_to(C, d.shape)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = (z - C[:, 2]) / d[:, 2]
    X = C + s[:, None] * d
    X[~(np.isfinite(s) & (s > 0))] = np.nan
    return X


def _project_rows(X, R, C, f, aspect, cx, cy):
    uv, z = project(X[:, None, :], R, C if np.ndim(C) == 2 else np.broadcast_to(C, X.shape),
                    f, aspect, cx, cy)
    uv = uv[:, 0]
    uv[z[:, 0] <= 1e-6] = np.nan
    return uv


# --------------------------------------------------------------------------------------------- pairs

def _kernel_radius(h: float) -> int:
    return max(1, int(np.ceil(3.0 * h)))


def _kernel(t: np.ndarray, j_first: np.ndarray, count: int, h: float) -> np.ndarray:
    """[N, count] normalised Gaussian weights (sd ``h`` frames) of samples ``j_first + k`` read at time t.

    WHY not linear interpolation: reading a noisy track between two frames averages two noise draws,
    so its variance is ((1-a)^2 + a^2) sigma^2, half as large at a half frame as on a frame. A
    least-squares offset then drifts to the half frame (measured: 3.4 solved as 3.49) because the
    noise floor moves far more than a 0.1-frame signal does. A Gaussian read of sd >= 1 frame has a
    noise gain that is flat in the fraction to about 1e-4 (Poisson summation: the ripple is
    exp(-pi^2 h^2)), and, being symmetric, it does not shift time."""
    d = t[:, None] - (j_first[:, None] + np.arange(count)[None, :])
    w = np.exp(-0.5 * (d / h) ** 2)
    return w / w.sum(axis=1, keepdims=True)


@dataclass
class _Pairs:
    """Cross-view pairs for one round: sideline frame ``f`` and the player's sideline pixels at frames
    ``f - r .. f + r`` (``Us``), his endzone pixels at frames ``e0 .. e0 + n - 1`` (``U``) for the
    whole window the round can read, and his sideline id (the bootstrap unit)."""

    f: np.ndarray
    uv_s: np.ndarray
    e0: np.ndarray
    U: np.ndarray
    pid: np.ndarray
    Us: np.ndarray | None = None
    h: float = 1.0

    def __len__(self):
        return len(self.f)

    def take(self, keep) -> "_Pairs":
        k = np.asarray(keep)
        return _Pairs(f=self.f[k], uv_s=self.uv_s[k], e0=self.e0[k], U=self.U[k], pid=self.pid[k],
                      Us=None if self.Us is None else self.Us[k], h=self.h)

    def side_pixel(self) -> np.ndarray:
        """[N, 2] the sideline foot read through the same kernel at its own (integer) frame."""
        if self.Us is None or not len(self.f):
            return self.uv_s
        r = (self.Us.shape[1] - 1) // 2
        w = _kernel(self.f.astype(float), self.f - r, self.Us.shape[1], self.h)
        return np.einsum("nk,nkc->nc", w, self.Us)

    def end_pixel(self, g: np.ndarray) -> np.ndarray:
        """[N, 2] the endzone foot read at fractional endzone time ``g``."""
        w = _kernel(g, self.e0, self.U.shape[1], self.h)
        return np.einsum("nk,nkc->nc", w, self.U)


def _index(feet: Feet):
    return {(int(fr), int(p)): i for i, (fr, p) in enumerate(zip(feet.frame, feet.pid))}


def _pairs_for(side: Feet, end: Feet, partner, delta0: float, window: float, ok_s, ok_e,
               h: float = 1.0) -> _Pairs:
    """Pairs whose player is seen in every frame the round's kernel reads, in both views.

    ``partner`` [len(side)] is the endzone pid matched to each sideline row (-1: none). The endzone
    read spans ``floor(f + delta0 - window) - r .. ceil(f + delta0 + window) + r`` and the sideline
    read ``f - r .. f + r``, with ``r`` = ceil(3 h)."""
    r = _kernel_radius(h)
    idx_e, idx_s = _index(end), _index(side)
    e0 = np.floor(side.frame + delta0 - window).astype(np.int64) - r
    n_e = int(np.ceil(2 * window)) + 1 + 2 * r
    keep, rows, srows = [], [], []
    for i in range(len(side.frame)):
        p, f = int(partner[i]), int(side.frame[i])
        if p < 0 or not ok_s(f):
            continue
        re = [idx_e.get((int(e0[i]) + d, p)) for d in range(n_e)]
        if any(v is None for v in re) or not all(ok_e(int(e0[i]) + d) for d in range(n_e)):
            continue
        sp = int(side.pid[i])
        rs = [idx_s.get((f + d, sp)) for d in range(-r, r + 1)]
        if any(v is None for v in rs):
            continue
        keep.append(i)
        rows.append(re)
        srows.append(rs)
    keep = np.asarray(keep, np.int64)
    rows = np.asarray(rows, np.int64).reshape(-1, n_e)
    srows = np.asarray(srows, np.int64).reshape(-1, 2 * r + 1)
    return _Pairs(f=side.frame[keep], uv_s=side.uv[keep], e0=e0[keep],
                  U=end.uv[rows] if len(rows) else np.zeros((0, n_e, 2)), pid=side.pid[keep],
                  Us=side.uv[srows] if len(srows) else np.zeros((0, 2 * r + 1, 2)), h=h)


def _ground(feet: Feet, track, z: float) -> np.ndarray:
    """[N, 3] ground points of a view's feet through a CameraTrack (NaN for unsolved frames)."""
    K = np.asarray(track.K, float)
    R = np.asarray(track.R, float)
    C = -np.einsum("nji,nj->ni", R, np.asarray(track.t, float))
    fr = feet.frame
    out = np.full((len(fr), 3), np.nan)
    ok = (fr >= 0) & (fr < len(track.conf))
    ok[ok] &= np.asarray(track.conf)[fr[ok]] > 0
    f = fr[ok]
    out[ok] = _rays_to_plane(R[f], C[f], K[f, 0, 0], K[f, 1, 1] / K[f, 0, 0], K[f, 0, 2], K[f, 1, 2],
                             feet.uv[ok], z)
    return out


def match_by_ground(side: Feet, end: Feet, track_s, track_e, delta: float, *, z: float, gate_m: float):
    """[len(side)] endzone pid matched to each sideline row at endzone frame round(f + delta):
    Hungarian assignment per frame on ground distance, gated at ``gate_m``; -1 for no match."""
    from scipy.optimize import linear_sum_assignment

    Gs = _ground(side, track_s, z)
    Ge = _ground(end, track_e, z)
    by_frame_e: dict[int, np.ndarray] = {}
    for i, fr in enumerate(end.frame):
        by_frame_e.setdefault(int(fr), []).append(i)
    partner = np.full(len(side.frame), -1, np.int64)
    order = np.argsort(side.frame, kind="mergesort")
    bounds = np.flatnonzero(np.diff(side.frame[order])) + 1
    for grp in np.split(order, bounds):
        if not len(grp):
            continue
        fe = int(np.rint(side.frame[grp[0]] + delta))
        cand = np.asarray(by_frame_e.get(fe, []), np.int64)
        a = grp[np.isfinite(Gs[grp, 0])]
        if not len(cand) or not len(a):
            continue
        cand = cand[np.isfinite(Ge[cand, 0])]
        if not len(cand):
            continue
        D = np.linalg.norm(Gs[a, None, :2] - Ge[None, cand, :2], axis=-1)
        ri, ci = linear_sum_assignment(np.minimum(D, 10 * gate_m))
        good = D[ri, ci] <= gate_m
        partner[a[ri[good]]] = end.pid[cand[ci[good]]]
    return partner


def _movers(feet: Feet, track, z: float, fps: float, speed_min: float, half: int = 4) -> np.ndarray:
    """Boolean [N]: the row's player moves at least ``speed_min`` m/s on the ground (over +-half)."""
    G = _ground(feet, track, z)
    idx = _index(feet)
    out = np.zeros(len(feet.frame), bool)
    for i, (fr, p) in enumerate(zip(feet.frame, feet.pid)):
        a, b = idx.get((int(fr) + half, int(p))), idx.get((int(fr) - half, int(p)))
        if a is None or b is None:
            continue
        v = np.linalg.norm(G[a, :2] - G[b, :2]) / (2 * half) * fps
        out[i] = np.isfinite(v) and v >= speed_min
    return out


def scan_offset(side: Feet, end: Feet, track_s, track_e, offsets, *, cfg: SyncConfig, fps: float):
    """``{offset: (cost m, n)}``: for each whole-frame offset, the sideline movers' ground distance
    to the same player in the endzone (ids) or to the nearest endzone foot (ground), truncated at
    ``gate_m`` (a pair with no partner counts the full gate). Unlike 05o's ray miss, ground distance
    sees a runner's whole displacement in every direction."""
    mv = _movers(side, track_s, cfg.foot_z, fps, cfg.speed_min)
    S = Feet(side.frame[mv], side.pid[mv], side.uv[mv])
    if len(S.frame) == 0:
        raise CalibrationError(f"clip offset scan: no sideline player moves at {cfg.speed_min} m/s or more")
    Gs = _ground(S, track_s, cfg.foot_z)
    Ge = _ground(end, track_e, cfg.foot_z)
    idx = _index(end)
    out = {}
    for o in offsets:
        if cfg.match == "ids":
            j = np.array([idx.get((int(fr) + int(o), int(p)), -1) for fr, p in zip(S.frame, S.pid)])
            d = np.full(len(j), np.nan)
            h = j >= 0
            d[h] = np.linalg.norm(Gs[h, :2] - Ge[j[h], :2], axis=1)
        else:
            partner = match_by_ground(S, end, track_s, track_e, float(o), z=cfg.foot_z, gate_m=cfg.gate_m)
            d = np.full(len(partner), np.nan)
            for i in np.flatnonzero(partner >= 0):
                d[i] = np.linalg.norm(Gs[i, :2] - Ge[idx[(int(S.frame[i]) + int(o), int(partner[i]))], :2])
            d[partner < 0] = cfg.gate_m
        ok = np.isfinite(d) & np.isfinite(Gs[:, 0])
        out[int(o)] = (float(np.mean(np.minimum(d[ok], cfg.gate_m))) if ok.any() else float("nan"), int(ok.sum()))
    return out


# ----------------------------------------------------------------------------------------- the solve

class _Cross:
    """Symmetric-transfer rows of the cross-view pairs, with a column-grouped finite-difference
    Jacobian (each row touches one sideline frame, two consecutive endzone frames, both centres and
    delta, so 4 + 8 + 3 + 3 + 1 grouped evaluations give the whole sparse Jacobian)."""

    def __init__(self, ps: PtzPath, pe: PtzPath, pairs: _Pairs, cfg: SyncConfig, delta0: float):
        self.ps, self.pe, self.p, self.cfg = ps, pe, pairs, cfg
        self.delta0 = delta0
        self.irls = np.ones(len(pairs))
        self.o_e = ps.n
        self.o_d = ps.n + pe.n
        self.n = self.o_d + 1
        self.uv_s = pairs.side_pixel()

    def raw(self, x):
        """[N, 4] unweighted residuals (endzone u, v; sideline u, v) in sigma units, and i0 (endzone).

        A transfer that misses the plane is an outlier, never a perfect fit: pairs that miss at the round's
        start are dropped (``valid``); one that starts missing inside a round costs MISS_SIGMA per coordinate."""
        r, i0 = self._unfilled(x)
        bad = ~np.isfinite(r).all(axis=1)
        r[bad] = MISS_SIGMA
        return r, i0

    def valid(self, x) -> np.ndarray:
        """[N] pairs whose transfer reaches the plane in front of both cameras at ``x``."""
        r, _ = self._unfilled(x)
        return np.isfinite(r).all(axis=1)

    def _unfilled(self, x):
        ps, pe, p, z = self.ps, self.pe, self.p, self.cfg.foot_z
        xs, xe, delta = x[:ps.n], x[self.o_e:self.o_d], x[self.o_d]
        Rs, Cs, fs = ps.cameras(xs, p.f)
        Cs = np.broadcast_to(Cs, (len(p.f), 3))
        As, cxs, cys = ps.aspect[p.f], ps.cx[p.f], ps.cy[p.f]
        g = p.f + delta
        Re, Ce, fe, Ae, cxe, cye, i0, _a = pe.cameras_at(xe, g)
        uv_e = p.end_pixel(g)
        Xs = _rays_to_plane(Rs, Cs, fs, As, cxs, cys, self.uv_s, z)
        r1 = _project_rows(Xs, Re, Ce, fe, Ae, cxe, cye) - uv_e
        Xe = _rays_to_plane(Re, Ce, fe, Ae, cxe, cye, uv_e, z)
        r2 = _project_rows(Xe, Rs, Cs, fs, As, cxs, cys) - self.uv_s
        return np.c_[r1, r2] / self.cfg.sigma_feet_px, i0

    def residuals(self, x):
        r, _ = self.raw(x)
        return (r * np.sqrt(self.irls)[:, None]).ravel()

    def jacobian(self, x, ncols: int):
        from scipy.sparse import coo_matrix

        ps, pe, p = self.ps, self.pe, self.p
        r0, i0 = self.raw(x)
        N = len(p.f)
        w = np.sqrt(self.irls)[:, None]
        rows_all, cols_all, vals_all = [], [], []
        rowid = np.arange(4 * N).reshape(N, 4)

        def add(col_of_pair, h, xs_pert):
            dr = (self.raw(xs_pert)[0] - r0) / h * w
            ok = col_of_pair >= 0
            rows_all.append(rowid[ok].ravel())
            cols_all.append(np.repeat(col_of_pair[ok], 4))
            vals_all.append(dr[ok].ravel())

        steps = (1e-6, 1e-6, 1e-6, 1e-6)
        # sideline per-frame coordinates: each row touches exactly one sideline frame
        for d in range(4):
            xp = x.copy()
            xp[ps.n_c + d:ps.n:4] += steps[d]
            add(ps.n_c + 4 * p.f + d, steps[d], xp)
        # endzone per-frame coordinates, by frame parity (a row touches i0 and i0 + 1)
        for par in (0, 1):
            frames = np.arange(pe.T)
            sel = frames[frames % 2 == par]
            touched = np.where(i0 % 2 == par, i0, i0 + 1)
            for d in range(4):
                xp = x.copy()
                xp[self.o_e + pe.n_c + 4 * sel + d] += steps[d]
                add(self.o_e + pe.n_c + 4 * touched + d, steps[d], xp)
        for o, path in ((0, ps), (self.o_e, pe)):
            for d in range(path.n_c):
                xp = x.copy()
                xp[o + d] += 1e-4
                add(np.full(N, o + d), 1e-4, xp)
        xp = x.copy()
        xp[self.o_d] += 1e-4
        add(np.full(N, self.o_d), 1e-4, xp)
        return coo_matrix((np.concatenate(vals_all), (np.concatenate(rows_all), np.concatenate(cols_all))),
                          shape=(4 * N, ncols)).tocsr()

    def reweight(self, x):
        r, _ = self.raw(x)
        n = np.linalg.norm(r, axis=1) / 2.0
        k = self.cfg.irls_k
        self.irls = np.where(n <= k, 1.0, (k / np.maximum(n, 1e-12)) ** 2)
        return n * self.cfg.sigma_feet_px


@dataclass
class SyncResult:
    track_s: object
    track_e: object
    offset: float                        # endzone time = sideline frame + offset
    interval: tuple[float, float]        # 95 % bootstrap over players, cameras held (a floor, not a bound)
    n_pairs: int
    transfer_px_before: float            # median symmetric transfer (px) with the input cameras and offset
    transfer_px_after: float
    rounds: list = field(default_factory=list)      # (delta0, delta, n_pairs, median transfer px)
    scan: dict | None = None

    @property
    def scan_best(self) -> int | None:
        """The whole-frame offset the scan picked (None when the solve started from a given offset)."""
        if not self.scan:
            return None
        return min((o for o in self.scan if np.isfinite(self.scan[o][0])), key=lambda o: self.scan[o][0])


def _track_from(path: PtzPath, x, like):
    from nfl_gsplat.calibration.cameras_io import CameraTrack

    R, C, f = path.cameras(x)
    Cm = np.broadcast_to(C, (path.T, 3))
    K = np.asarray(like.K, float).copy()
    K[:, 0, 0] = f
    K[:, 1, 1] = f * path.aspect
    return CameraTrack(K=K, R=R, t=-np.einsum("nij,nj->ni", R, Cm), conf=np.asarray(like.conf, float).copy(),
                       width=like.width, height=like.height)


def _solved(track):
    conf = np.asarray(track.conf, float)
    return lambda fr: 0 <= fr < len(conf) and conf[fr] > 0


def solve_joint(track_s, track_e, side: Feet, end: Feet, *, offset0: float | None = None,
                fps: float, cfg: SyncConfig = SyncConfig()) -> SyncResult:
    """Both cameras' smooth paths and the continuous clip offset, together (module docstring).

    ``offset0`` starts the solve (05o's offset, or None to scan ``cfg.scan_range`` on ground
    distance). Raises CalibrationError when the pairs are too few, the scan has no interior minimum,
    or the offset keeps running to its window's edge (no minimum: a camera bias, not an offset)."""
    from scipy.sparse import vstack

    if cfg.match not in ("ids", "ground"):
        raise ValueError(f"match must be 'ids' or 'ground', got {cfg.match!r}")
    scan = None
    if offset0 is None:
        if cfg.scan_range is None:
            raise ValueError("no offset0 and no scan_range")
        lo, hi = cfg.scan_range
        scan = scan_offset(side, end, track_s, track_e, range(lo, hi + 1), cfg=cfg, fps=fps)
        offs = sorted(o for o, (c, n) in scan.items() if np.isfinite(c) and n >= cfg.min_pairs // 4)
        if len(offs) < 3:
            raise CalibrationError(f"clip offset scan: only {len(offs)} offsets have enough movers")
        best = min(offs, key=lambda o: scan[o][0])
        if best in (offs[0], offs[-1]):
            raise CalibrationError(f"clip offset scan: the ground distance falls to the range's edge ({best:+d})")
        offset0 = float(best)

    ps, pe = PtzPath(track_s, cfg.path_s), PtzPath(track_e, cfg.path_e)
    ds, de = _MeasuredData(ps), _MeasuredData(pe)
    x = np.concatenate([ps.x0(), pe.x0(), [float(offset0)]])
    n = ps.n + pe.n + 1
    Jps = ps.prior_jacobian(n, 0)
    Jpe = pe.prior_jacobian(n, ps.n)
    ok_s, ok_e = _solved(track_s), _solved(track_e)

    def partners(x_now):
        if cfg.match == "ids":
            return side.pid.copy()
        return match_by_ground(side, end, _track_from(ps, x_now[:ps.n], track_s),
                               _track_from(pe, x_now[ps.n:ps.n + pe.n], track_e), float(x_now[-1]),
                               z=cfg.foot_z, gate_m=cfg.gate_m)

    # the input cameras' transfer error at the starting offset (the "before" number)
    x_in = x.copy()
    pairs = _pairs_for(side, end, partners(x_in), x[-1], cfg.window, ok_s, ok_e, cfg.kernel_frames)
    if len(pairs) < cfg.min_pairs:
        raise CalibrationError(f"joint solve: {len(pairs)} cross-view foot pairs at offset {x[-1]:+.2f} "
                               f"(need {cfg.min_pairs}); check the ids (match='ground' re-matches them)")
    c_in = _Cross(ps, pe, pairs, cfg, x[-1])
    before = float(np.median(c_in.reweight(x_in)[c_in.valid(x_in)]))
    rounds = []
    cross = None
    for _r in range(cfg.rounds):
        delta0 = float(x[-1])
        pairs = _pairs_for(side, end, partners(x), delta0, cfg.window, ok_s, ok_e, cfg.kernel_frames)
        if len(pairs) < cfg.min_pairs:
            raise CalibrationError(f"joint solve: {len(pairs)} cross-view foot pairs at offset {delta0:+.2f}")
        cross = _Cross(ps, pe, pairs, cfg, delta0)
        ok = cross.valid(x)
        if not ok.all():
            pairs = pairs.take(np.flatnonzero(ok))
            if len(pairs) < cfg.min_pairs:
                raise CalibrationError(f"joint solve: {len(pairs)} cross-view foot pairs reach the field plane "
                                       f"at offset {delta0:+.2f} (need {cfg.min_pairs})")
            cross = _Cross(ps, pe, pairs, cfg, delta0)
        cross.reweight(x)
        lo_d, hi_d = delta0 - cfg.window, delta0 + cfg.window

        def fn(xx, cross=cross):
            return np.concatenate([ds.residuals(xx[:ps.n]), ps.prior_residuals(xx[:ps.n]),
                                   de.residuals(xx[ps.n:ps.n + pe.n]), pe.prior_residuals(xx[ps.n:ps.n + pe.n]),
                                   cross.residuals(xx)])

        def jac(xx, cross=cross):
            return vstack([ds.jacobian(xx[:ps.n], n, 0), Jps, de.jacobian(xx[ps.n:ps.n + pe.n], n, ps.n), Jpe,
                           cross.jacobian(xx, n)]).tocsr()

        for _irls in range(3):
            x, _cost, _it = gauss_newton(fn, jac, x, max_iter=cfg.gn_iter)
            x[-1] = float(np.clip(x[-1], lo_d, hi_d))
            ds.reweight(x[:ps.n])
            de.reweight(x[ps.n:ps.n + pe.n])
            tr = cross.reweight(x)
        rounds.append((delta0, float(x[-1]), len(pairs), float(np.median(tr))))
        moved = abs(x[-1] - delta0)
        if moved < 0.02 and _r > 0:
            break
        if moved >= cfg.window - 1e-6 and _r == cfg.rounds - 1:
            raise CalibrationError(f"joint solve: the offset kept running to its window's edge ({x[-1]:+.2f}); "
                                   "no minimum (a camera bias, not an offset)")
    after = float(np.median(cross.reweight(x)))
    interval = _bootstrap(cross, x, cfg)
    return SyncResult(track_s=_track_from(ps, x[:ps.n], track_s), track_e=_track_from(pe, x[ps.n:ps.n + pe.n], track_e),
                      offset=float(x[-1]), interval=interval, n_pairs=len(cross.p), transfer_px_before=before,
                      transfer_px_after=after, rounds=rounds, scan=scan)


def _bootstrap(cross: _Cross, x, cfg: SyncConfig, step: float = 0.005, seed: int = 0):
    """95 % interval of delta: the robust cross cost on a grid of delta (cameras held), re-minimised
    over bootstrap resamples of players (a player's frames are correlated, so players are the unit).

    A floor, not a bound: the cameras are held, so their own error is not in it, and on scenes with a
    paint bias it can exclude the truth. Gate a write on the held-out ruler (``holdout_transfer``)."""
    d0 = float(x[-1])
    lo, hi = max(d0 - 0.4, cross.delta0 - cfg.window), min(d0 + 0.4, cross.delta0 + cfg.window)
    grid = np.arange(lo, hi + 1e-9, step)
    k = cfg.irls_k
    cost = []
    for d in grid:
        xx = x.copy()
        xx[-1] = d
        r, _ = cross.raw(xx)
        n2 = np.sum(r ** 2, axis=1) / 4.0
        cost.append(k ** 2 * np.log1p(n2 / k ** 2))               # Cauchy
    cost = np.asarray(cost)                                         # [G, N]
    pid = cross.p.pid
    players, inv = np.unique(pid, return_inverse=True)
    per_player = np.zeros((len(grid), len(players)))
    np.add.at(per_player.T, inv, cost.T)
    rng = np.random.default_rng(seed)
    best = np.empty(cfg.n_boot)
    for b in range(cfg.n_boot):
        w = np.bincount(rng.integers(0, len(players), len(players)), minlength=len(players))
        best[b] = grid[int(np.argmin(per_player @ w))]
    q = np.quantile(best, [0.025, 0.975])
    return float(q[0]), float(q[1])


# ------------------------------------------------------------------------------------- held-out ruler

def subset(feet: Feet, keep: np.ndarray) -> Feet:
    k = np.asarray(keep, bool)
    return Feet(feet.frame[k], feet.pid[k], feet.uv[k])


def split_players(side: Feet, frac: float, seed: int = 0) -> np.ndarray:
    """Sorted sideline ids held out of the solve (a share ``frac`` of them, at least one)."""
    pids = np.unique(side.pid)
    if not 0.0 < frac < 1.0 or len(pids) < 2:
        raise CalibrationError(f"held-out players: need 0 < frac < 1 and two or more ids (frac {frac}, "
                               f"{len(pids)} ids)")
    n = max(1, int(round(frac * len(pids))))
    return np.sort(np.random.default_rng(seed).choice(pids, n, replace=False))


def _cam_rows(track, times):
    """R, C, f, aspect, cx, cy of ``track`` at (fractional) ``times`` through track_interp."""
    from nfl_gsplat.calibration.track_interp import interpolate_cameras

    K, R, t = interpolate_cameras(track, times)
    C = -np.einsum("nji,nj->ni", R, t)
    return R, C, K[:, 0, 0], K[:, 1, 1] / K[:, 0, 0], K[:, 0, 2], K[:, 1, 2]


def transfer_px(track_s, track_e, pairs: _Pairs, delta: float, z: float = ANKLE_Z_M) -> np.ndarray:
    """[N] symmetric transfer (px, the norm of both views' 2-D errors over 2, as the solve's
    ``reweight``) of each pair through two CameraTracks at offset ``delta``; NaN where it misses the plane."""
    f = pairs.f.astype(float)
    Rs, Cs, fs, As, cxs, cys = _cam_rows(track_s, f)
    g = f + delta
    Re, Ce, fe, Ae, cxe, cye = _cam_rows(track_e, g)
    uv_s, uv_e = pairs.side_pixel(), pairs.end_pixel(g)
    r1 = _project_rows(_rays_to_plane(Rs, Cs, fs, As, cxs, cys, uv_s, z), Re, Ce, fe, Ae, cxe, cye) - uv_e
    r2 = _project_rows(_rays_to_plane(Re, Ce, fe, Ae, cxe, cye, uv_e, z), Rs, Cs, fs, As, cxs, cys) - uv_s
    return np.linalg.norm(np.c_[r1, r2], axis=1) / 2.0


@dataclass
class HoldoutTransfer:
    """Median transfer (px) of held-out players' feet with the old cameras and offset, and the new."""

    before_px: float
    after_px: float
    n_pairs: int
    n_players: int

    @property
    def improved(self) -> bool:
        return bool(np.isfinite(self.before_px) and np.isfinite(self.after_px) and self.after_px < self.before_px)


def holdout_transfer(old: tuple, new: tuple, side: Feet, end: Feet, held: np.ndarray,
                     cfg: SyncConfig = SyncConfig()) -> HoldoutTransfer:
    """Score a joint solve on players it never saw (the "beats what it corrects, measured" ruler).

    ``old`` and ``new`` are ``(track_s, track_e, delta)``. One fixed set of pairs of the ``held`` sideline ids
    is read at both offsets (the kernel window covers both), so the two medians are over the same feet.
    With ``match="ground"`` a held foot is paired with the endzone foot ground-matched to it under BOTH
    the old and the new solution (pairs the two disagree on are left out); with ``"ids"``, the same id."""
    (ts0, te0, d0), (ts1, te1, d1) = old, new
    S = subset(side, np.isin(side.pid, held))
    if cfg.match == "ids":
        E = subset(end, np.isin(end.pid, held))
        partner = S.pid.copy()
    else:
        E = end
        p0 = match_by_ground(S, E, ts0, te0, float(d0), z=cfg.foot_z, gate_m=cfg.gate_m)
        p1 = match_by_ground(S, E, ts1, te1, float(d1), z=cfg.foot_z, gate_m=cfg.gate_m)
        partner = np.where(p0 == p1, p1, -1)
    conf = np.minimum(np.asarray(ts0.conf, float), np.asarray(ts1.conf, float))
    conf_e = np.minimum(np.asarray(te0.conf, float), np.asarray(te1.conf, float))

    def ok_s(fr):
        return 0 <= fr < len(conf) and conf[fr] > 0

    def ok_e(fr):
        return 0 <= fr < len(conf_e) and conf_e[fr] > 0

    mid, half = 0.5 * (d0 + d1), 0.5 * abs(d1 - d0) + 0.5
    pairs = _pairs_for(S, E, partner, mid, half, ok_s, ok_e, cfg.kernel_frames)
    if not len(pairs):
        return HoldoutTransfer(float("nan"), float("nan"), 0, len(held))
    a, b = transfer_px(ts0, te0, pairs, d0, cfg.foot_z), transfer_px(ts1, te1, pairs, d1, cfg.foot_z)
    ok = np.isfinite(a) & np.isfinite(b)
    if not ok.any():
        return HoldoutTransfer(float("nan"), float("nan"), 0, len(held))
    return HoldoutTransfer(float(np.median(a[ok])), float(np.median(b[ok])), int(ok.sum()), len(held))
