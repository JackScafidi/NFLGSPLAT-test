"""One SMPL-X fit per player over the whole play, against both cameras' 2D keypoints (torch).

WHY. The pose caches the render draws are fitted one frame at a time: 05f (pose.fuse_smplx.fuse_sequence)
runs scipy ``least_squares`` per frame against joints TRIANGULATED by 05n, with at most a pull toward the
previous frame (``temporal_weight``), ``f_scale`` = 0.1 m and a blind ``except Exception`` that drops a
frame; 05p (pose.fit_mono2d) fits one view and one frame at a time. So (a) a keypoint's confidence never
reaches the fit (05n gates each view at 0.3 and drops the joint), (b) a joint seen by one camera only
constrains nothing, (c) nothing couples frames: the legs jitter, a planted foot slides, and the renderer
paints synthetic legs over them (render/gait.py, render/foot_lock.py). The state of the art for this
problem (SLAHMR, Ye et al. 2023; EasyMocap's multi-view smooth fitting; HuMoR's test-time optimisation,
Rempe et al. 2021; the multi-view combat-sports fit, Khoiee et al. 2025) solves the whole sequence at once
against the 2D evidence with motion, contact and ground terms. This module does that for the repo's
kinematic SMPL-X body (pose.forward_kinematics: 22 joints, shape through the rest skeleton).

WHAT. Variables per player: per record, the body pose (21 axis-angles), a tangent update of the root
rotation (``R_t = R0_t exp(d_t)``, so a player facing either way has no axis-angle wrap at pi), the pelvis
translation; per player, optionally, the shape coefficients (rest joints are linear in them). Energy, each
term in units of the error it tolerates (weights are final multipliers, not squared):

- E_2d: confidence-weighted Geman-McClure (SMPLify's robustifier, Bogo et al. 2016) of the reprojection
  of knees, ankles, shoulders, elbows, wrists, the head and (when given) the six COCO-WholeBody foot points
  into EVERY camera through that frame's calibration. The COCO hips and the pelvis/neck built from them are
  left out: the COCO hip is not the SMPL-X hip (SPIN's SMPLify ignores them too).
- E_contact: on a frame where 05w (pose.contacts) says a foot is planted, the ankle sits at ankle height and
  the ankle, heel and toes do not slide between consecutive planted records (Rempe et al. 2020's skate term,
  SLAHMR's contact velocity term).
- E_ground: no ankle below ``ground_z_m`` and no foot point below the turf on any frame (a one-sided squared
  hinge, so a sprinter's flight phase is allowed; the old fits put a foot on the turf every frame).
- E_smooth: second differences (accelerations) of every joint and foot point, of the translation, of the
  root rotation matrix (chordal, no wrap) and of the body pose; gaps longer than ``max_gap`` cut them.
- E_prior: knee/elbow hinge limits (no hyperextension, little twist: SMPLify's bending prior as a hinge), a
  weak pull toward the input fit, a weak pose magnitude term, optionally a learned prior (VPoser's encoder
  mean, see pose.pose_prior) through ``pose_prior_fn``; shape toward its input.

Optimiser: L-BFGS with strong-Wolfe line search in two stages, root and translation first (the pose is
frozen, so smoothness can't fight the data term yet: EasyMocap's staging), then everything. Every tensor
carries a player axis ``B``; players run one problem at a time by default, because one L-BFGS line search
over several players lets the worst player limit every step (``players_per_batch`` > 1 trades that for GPU
throughput).

The tests run it on a synthetic two-camera play with ground truth (tests/synth_play.py); a real play goes
through scripts/05z_fit_sequence.py. Torch only; SMPL-X weights are needed only for the real skeleton.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from nfl_gsplat.pose.forward_kinematics import NUM_BODY_JOINTS, SMPLX_BODY_PARENTS

ANKLES: tuple[int, ...] = (7, 8)
# COCO-WholeBody foot points: (index in its 133 layout, name, SMPL-X joint they move with).
FOOT_POINTS: tuple[tuple[int, str, int], ...] = (
    (17, "L_bigtoe", 10), (18, "L_smalltoe", 10), (19, "L_heel", 7),
    (20, "R_bigtoe", 11), (21, "R_smalltoe", 11), (22, "R_heel", 8),
)
FOOT_PARENTS: tuple[int, ...] = tuple(p for _i, _n, p in FOOT_POINTS)
FOOT_OF_SIDE: tuple[tuple[int, ...], ...] = ((0, 1, 2), (3, 4, 5))
# SMPL-X template vertices of those points (the smplx package's vertex_ids["smplx"], the same OpenPose
# foot correspondences SMPLify-X fits): L big toe, L small toe, L heel, R big toe, R small toe, R heel.
SMPLX_FOOT_VERTICES: tuple[int, ...] = (5770, 5780, 8846, 8463, 8474, 8635)
# Joints whose keypoint sits on the joint: knees, ankles, head (face mean), shoulders, elbows, wrists.
REPROJ_JOINTS: tuple[int, ...] = (4, 5, 7, 8, 15, 16, 17, 18, 19, 20, 21)


@dataclass(frozen=True)
class Hinge:
    """A one-axis joint limit on a body_pose row: ``sign * aa[axis] >= 0`` (flexion), the other two axis
    components near 0."""

    row: int
    axis: int
    sign: float
    hyper_rad: float = 0.05
    twist_rad: float = 0.3


# SMPLify's bending prior on SMPL-X: knees flex about +x; the left elbow about -y, the right about +y
# (rest pose with the arms out). Rows are joint - 1.
SMPLX_HINGES: tuple[Hinge, ...] = (
    Hinge(3, 0, 1.0), Hinge(4, 0, 1.0),
    Hinge(17, 1, -1.0, twist_rad=0.6), Hinge(18, 1, 1.0, twist_rad=0.6),
)


@dataclass(frozen=True)
class SequenceFitConfig:
    """Tolerances: each term's error worth one unit of cost. Set from the research notes in
    swarm/pose-temporal.md (SMPLify-X, EasyMocap, SLAHMR, HuMoR defaults scaled to 100-150 px players)."""

    sigma_px: float = 6.0            # keypoint error worth one unit
    rho_px: float = 15.0             # Geman-McClure scale: about 0.12 x a 120 px body
    head_weight: float = 0.3         # the face mean is a loose stand-in for SMPL-X's head joint
    foot_weight: float = 1.0
    contact_p: float = 0.5           # p_contact above which a foot counts as planted
    ankle_z_m: float = 0.08          # planted ankle height (pose.contacts.ContactConfig.ankle_z_m)
    contact_z_m: float = 0.02
    skate_m: float = 0.005           # planted ankle slide per frame worth one unit
    foot_skate_m: float = 0.01       # planted heel / toe slide (they roll at heel strike and toe off)
    contact_rho: float = 2.0         # contact height and slide are Geman-McClure in units of their tolerance:
                                     # a planted label the film contradicts by more than ~3 tolerances (a
                                     # swinging ankle 05w got wrong) stops pulling instead of dragging it down
    ground_z_m: float = 0.06         # an ankle lower than this is in the turf
    foot_floor_m: float = -0.01      # a foot point lower than this is in the turf
    ground_m: float = 0.005
    smooth_m: float = 0.03           # joint acceleration (m / frame^2) worth one unit
    transl_smooth_m: float = 0.01
    orient_smooth: float = 0.05      # root rotation matrix second difference (Frobenius)
    pose_smooth_rad: float = 0.15    # body pose second difference
    prior_init_rad: float = 1.0      # pull toward the input pose
    prior_init_m: float = 0.5        # pull toward the input translation
    pose_l2_rad: float = 3.0         # pose magnitude
    beta_sd: float = 1.0
    pose_prior_weight: float = 1.0   # multiplier on pose_prior_fn's energy
    hinges: tuple[Hinge, ...] = SMPLX_HINGES
    max_gap: int = 4
    stage1_steps: int = 10           # L-BFGS outer steps on root + translation
    stage2_steps: int = 40           # ... on everything
    lbfgs_iters: int = 20            # inner iterations per step
    history: int = 50
    tol: float = 1e-7                # relative cost change that ends a stage
    multires_levels: int = 5         # hierarchical-basis steps: coarse-in-time updates at 1, 1/2, 1/4, ... rate
    fit_betas: bool = False
    players_per_batch: int = 1
    device: str = "cpu"
    dtype: str = "float64"           # float32 on a GPU


@dataclass
class PlayerSequence:
    """One player's inputs. ``frames`` are timeline frames (increasing; gaps allowed). Cameras and
    keypoints are per record ``t`` and view ``v`` (x_c = R X + t); ``conf`` 0 where missing."""

    frames: np.ndarray               # [T]
    rest: np.ndarray                 # [22, 3] rest joints at ``betas``
    body_pose: np.ndarray            # [T, 21, 3] initial
    global_orient: np.ndarray        # [T, 3]
    transl: np.ndarray               # [T, 3]
    K: np.ndarray                    # [T, V, 3, 3]
    R: np.ndarray                    # [T, V, 3, 3]
    t: np.ndarray                    # [T, V, 3]
    uv: np.ndarray                   # [T, V, 22, 2] SMPL-X body order (pose.coco.coco_to_body)
    conf: np.ndarray                 # [T, V, 22]
    foot_rest: np.ndarray | None = None      # [6, 3] FOOT_POINTS at rest; None: no foot model
    uv_feet: np.ndarray | None = None        # [T, V, 6, 2]
    conf_feet: np.ndarray | None = None      # [T, V, 6]
    p_contact: np.ndarray | None = None      # [T, 2] (left, right)
    betas: np.ndarray | None = None          # [n] (only with shape_dirs)
    shape_dirs: np.ndarray | None = None     # [22, 3, n]: d rest / d betas
    foot_shape_dirs: np.ndarray | None = None  # [6, 3, n]


@dataclass
class SequenceFitResult:
    body_pose: np.ndarray            # [T, 21, 3]
    global_orient: np.ndarray        # [T, 3]
    transl: np.ndarray               # [T, 3]
    betas: np.ndarray | None
    joints: np.ndarray               # [T, 22, 3]
    feet: np.ndarray | None          # [T, 6, 3]
    stats: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------------------- torch kinematics

def _torch():
    import torch

    return torch


def rodrigues(aa):
    """``(..., 3)`` axis-angle -> ``(..., 3, 3)``; smooth at 0 (sin/cos series through a padded angle)."""
    torch = _torch()
    s = (aa * aa).sum(-1, keepdim=True)
    th = torch.sqrt(s + 1e-20)
    small = th < 1e-4
    tc = torch.where(small, torch.full_like(th, 1e-4), th)          # keeps the unused branch's gradient finite
    a = torch.where(small, 1.0 - s / 6.0, torch.sin(tc) / tc)[..., None]
    b = torch.where(small, 0.5 - s / 24.0, (1.0 - torch.cos(tc)) / (tc * tc))[..., None]
    x, y, z = aa[..., 0], aa[..., 1], aa[..., 2]
    o = torch.zeros_like(x)
    Kx = torch.stack([torch.stack([o, -z, y], -1), torch.stack([z, o, -x], -1), torch.stack([-y, x, o], -1)], -2)
    eye = torch.eye(3, dtype=aa.dtype, device=aa.device).expand(Kx.shape)
    return eye + a * Kx + b * (Kx @ Kx)


def fk_torch(rest, rot, transl, foot_rest=None, parents=SMPLX_BODY_PARENTS):
    """World joints ``[..., 22, 3]`` (and foot points ``[..., 6, 3]``) for local rotations
    ``rot [..., 22, 3, 3]``, pelvis offsets ``transl [..., 3]`` and rest joints ``rest [..., 22, 3]``
    (broadcast against the leading axes): pose.forward_kinematics.posed_joint_positions in torch."""
    torch = _torch()
    G = [rot[..., 0, :, :]]
    P = [rest[..., 0, :] + transl]
    for i in range(1, rot.shape[-3]):
        p = parents[i]
        G.append(G[p] @ rot[..., i, :, :])
        P.append(P[p] + (G[p] @ (rest[..., i, :] - rest[..., p, :])[..., None])[..., 0])
    J = torch.stack(P, -2)
    if foot_rest is None:
        return J, None
    feet = [P[p] + (G[p] @ (foot_rest[..., k, :] - rest[..., p, :])[..., None])[..., 0]
            for k, p in enumerate(FOOT_PARENTS)]
    return J, torch.stack(feet, -2)


def project_torch(K, R, t, X):
    """Pixels ``[..., N, 2]`` and depth ``[..., N]`` of world points ``X [..., N, 3]`` (cameras ``[..., 3, 3]``)."""
    torch = _torch()
    xc = (R[..., None, :, :] @ X[..., None])[..., 0] + t[..., None, :]
    z = xc[..., 2]
    zs = torch.where(z > 1e-3, z, torch.ones_like(z))
    uvh = (K[..., None, :, :] @ (xc / zs[..., None])[..., None])[..., 0]
    return uvh[..., :2], z


# ---------------------------------------------------------------------------------------- the problem

def _interp_matrix(T: int, step: int) -> np.ndarray:
    """``[T, n]``: linear interpolation in record index from nodes every ``step`` records."""
    if step <= 1 or T <= 2:
        return np.eye(T)
    nodes = np.arange(0, T - 1 + step, step)
    n = len(nodes)
    M = np.zeros((T, n))
    for i in range(T):
        k = min(i // step, n - 2)
        a = (i - nodes[k]) / step
        M[i, k], M[i, k + 1] = 1.0 - a, a
    return M


def _pairs(frames, max_gap):
    """Per consecutive record pair: gap in frames and whether smoothness / skate may link them."""
    g = np.diff(np.asarray(frames, int))
    return g.astype(float), (g >= 1) & (g <= max_gap)


class _Batch:
    """B players padded to the longest T; masks say which records and pairs exist."""

    def __init__(self, seqs: list[PlayerSequence], cfg: SequenceFitConfig):
        torch = _torch()
        self.cfg = cfg
        dt = torch.float64 if cfg.dtype == "float64" else torch.float32
        dev = torch.device(cfg.device)
        self.B = len(seqs)
        self.T = max(len(s.frames) for s in seqs)
        self.V = max(s.K.shape[1] for s in seqs)
        B, T, V = self.B, self.T, self.V
        self.has_feet = any(s.foot_rest is not None for s in seqs)
        self.has_shape = cfg.fit_betas and all(s.shape_dirs is not None for s in seqs)

        def pad(a, shape, fill=0.0):
            out = np.full(shape, fill, float)
            a = np.asarray(a, float)
            out[tuple(slice(0, n) for n in a.shape)] = a
            return out

        def T_(x):
            return torch.as_tensor(np.asarray(x), dtype=dt, device=dev)

        rec = np.zeros((B, T), bool)
        gap = np.ones((B, max(T - 1, 0)))
        link = np.zeros((B, max(T - 1, 0)), bool)
        K = np.tile(np.eye(3), (B, T, V, 1, 1))
        R = np.tile(np.eye(3), (B, T, V, 1, 1))
        t = np.zeros((B, T, V, 3))
        t[..., 2] = 1.0
        uv = np.zeros((B, T, V, len(REPROJ_JOINTS), 2))
        cf = np.zeros((B, T, V, len(REPROJ_JOINTS)))
        uvf = np.zeros((B, T, V, 6, 2))
        cff = np.zeros((B, T, V, 6))
        pc = np.zeros((B, T, 2))
        bp0 = np.zeros((B, T, 21, 3))
        R0 = np.tile(np.eye(3), (B, T, 1, 1))
        tr0 = np.zeros((B, T, 3))
        rest = np.zeros((B, NUM_BODY_JOINTS, 3))
        frest = np.zeros((B, 6, 3))
        from scipy.spatial.transform import Rotation

        jw = np.ones(len(REPROJ_JOINTS))
        jw[REPROJ_JOINTS.index(15)] = cfg.head_weight
        nb = 0
        if self.has_shape:
            nb = max(int(np.asarray(s.betas).size) for s in seqs)
        beta0 = np.zeros((B, nb))
        sdirs = np.zeros((B, NUM_BODY_JOINTS, 3, nb))
        fdirs = np.zeros((B, 6, 3, nb))
        for b, s in enumerate(seqs):
            n, v = len(s.frames), s.K.shape[1]
            if n == 0:
                raise ValueError("a player sequence needs at least one record")
            if np.any(np.diff(np.asarray(s.frames, int)) <= 0):
                raise ValueError("frames must be strictly increasing")
            rec[b, :n] = True
            if n > 1:
                g, ok = _pairs(s.frames, cfg.max_gap)
                gap[b, :n - 1], link[b, :n - 1] = g, ok
            for name in ("rest", "body_pose", "global_orient", "transl", "K", "R", "t"):
                if not np.isfinite(np.asarray(getattr(s, name), float)).all():
                    raise ValueError(f"player {b}: non-finite {name}; fill the start with interpolate_init "
                                     "(a keypoint may be NaN, it then counts as missing)")
            K[b, :n, :v], R[b, :n, :v], t[b, :n, :v] = s.K, s.R, s.t
            sel = list(REPROJ_JOINTS)
            u = np.asarray(s.uv, float)[:, :, sel]
            c = np.asarray(s.conf, float)[:, :, sel]
            c = np.where(np.isfinite(u).all(-1), c, 0.0)
            uv[b, :n, :v], cf[b, :n, :v] = np.nan_to_num(u), c * jw
            if s.uv_feet is not None and s.foot_rest is not None:
                uf = np.asarray(s.uv_feet, float)
                cfe = np.where(np.isfinite(uf).all(-1), np.asarray(s.conf_feet, float), 0.0)
                uvf[b, :n, :v], cff[b, :n, :v] = np.nan_to_num(uf), cfe * cfg.foot_weight
            if s.p_contact is not None:
                pc[b, :n] = np.nan_to_num(np.asarray(s.p_contact, float))
            bp0[b, :n] = np.asarray(s.body_pose, float).reshape(n, 21, 3)
            R0[b, :n] = Rotation.from_rotvec(np.asarray(s.global_orient, float).reshape(n, 3)).as_matrix()
            tr0[b, :n] = np.asarray(s.transl, float).reshape(n, 3)
            rest[b] = s.rest
            if s.foot_rest is not None:
                frest[b] = s.foot_rest
            elif self.has_feet:
                raise ValueError("either every player in a batch has a foot model or none")
            if self.has_shape:
                k = int(np.asarray(s.betas).size)
                beta0[b, :k] = np.asarray(s.betas, float).ravel()
                sdirs[b, ..., :k] = np.asarray(s.shape_dirs, float)[..., :k]
                if s.foot_shape_dirs is not None:
                    fdirs[b, ..., :k] = np.asarray(s.foot_shape_dirs, float)[..., :k]
        # bodies with no record padding
        for b in range(B):
            n = int(rec[b].sum())
            bp0[b, n:], R0[b, n:], tr0[b, n:] = bp0[b, n - 1], R0[b, n - 1], tr0[b, n - 1]
        planted = np.where(pc > cfg.contact_p, pc, 0.0) * rec[..., None]
        self.rec_np, self.link_np, self.gap_np = rec, link, gap
        self.rec, self.link, self.gap = T_(rec), T_(link), T_(gap)
        self.K, self.R, self.t = T_(K), T_(R), T_(t)
        self.uv, self.cf = T_(uv), T_(cf * rec[..., None, None])
        self.uvf, self.cff = T_(uvf), T_(cff * rec[..., None, None])
        self.planted = T_(planted)
        pair_p = np.sqrt(planted[:, :-1] * planted[:, 1:]) * link[..., None] if T > 1 else np.zeros((B, 0, 2))
        self.pair_p = T_(pair_p)
        if T > 2:
            tri = link[:, :-1] & link[:, 1:]
        else:
            tri = np.zeros((B, 0), bool)
        self.tri = T_(tri)
        self.bp0, self.R0, self.tr0 = T_(bp0), T_(R0), T_(tr0)
        self.rest0, self.frest0 = T_(rest), T_(frest)
        self.beta0, self.sdirs, self.fdirs = T_(beta0), T_(sdirs), T_(fdirs)
        self.seqs = seqs
        self.dtype, self.device = dt, dev
        # Variables: the update of each per-record quantity is a sum over levels of a coarse-in-time
        # signal (level l has a node every 2^l records, linearly interpolated): a hierarchical basis
        # (Szeliski 1990) that preconditions the stiff acceleration terms, which plain L-BFGS on
        # per-frame variables propagates one record per iteration.
        # level 0 is the identity: kept as None so it costs nothing (a dense T x T matmul would be O(T^2))
        self.M = [None] + [T_(_interp_matrix(T, 2 ** lvl)) for lvl in range(1, max(1, cfg.multires_levels))]

        def var(*tail):
            return [torch.zeros((B, T if m is None else m.shape[1]) + tail, dtype=dt, device=dev,
                                requires_grad=True) for m in self.M]
        self.v_bp, self.v_root, self.v_tr = var(21, 3), var(3), var(3)
        self.beta = self.beta0.clone().requires_grad_(True)
        self.pose_prior_fn = None

    def _expand(self, vs):
        torch = _torch()
        return sum(v if m is None else torch.einsum("tn,bn...->bt...", m, v) for m, v in zip(self.M, vs))

    @property
    def bp(self):
        return self.bp0 + self._expand(self.v_bp)

    @property
    def d_root(self):
        return self._expand(self.v_root)

    @property
    def tr(self):
        return self.tr0 + self._expand(self.v_tr)

    # ---- the model ---------------------------------------------------------------------------------
    def forward_vars(self):
        bp, d_root, tr = self.bp, self.d_root, self.tr
        return bp, d_root, tr

    def rest_now(self):
        if not self.has_shape:
            return self.rest0, self.frest0
        torch = _torch()
        r = self.rest0 + torch.einsum("bjcn,bn->bjc", self.sdirs, self.beta - self.beta0)
        f = self.frest0 + torch.einsum("bjcn,bn->bjc", self.fdirs, self.beta - self.beta0)
        return r, f

    def forward(self, bp=None, d_root=None, tr=None):
        torch = _torch()
        if bp is None:
            bp, d_root, tr = self.forward_vars()
        root = self.R0 @ rodrigues(d_root)                                          # [B, T, 3, 3]
        rot = torch.cat([root[:, :, None], rodrigues(bp)], dim=2)                   # [B, T, 22, 3, 3]
        rest, frest = self.rest_now()
        J, F = fk_torch(rest[:, None], rot, tr, frest[:, None] if self.has_feet else None)
        return root, J, F

    @staticmethod
    def _acc(X, gap, tri):
        """Gap-aware second difference ``[B, T-2, ...]`` masked by ``tri``."""
        g0 = gap[:, :-1]
        g1 = gap[:, 1:]
        shp = g0.shape + (1,) * (X.dim() - 2)
        g0, g1 = g0.reshape(shp), g1.reshape(shp)
        acc = 2.0 * ((X[:, 2:] - X[:, 1:-1]) / g1 - (X[:, 1:-1] - X[:, :-2]) / g0) / (g0 + g1)
        return acc * tri.reshape(tri.shape + (1,) * (X.dim() - 2))

    def terms(self):
        """Every energy term as a scalar tensor (summed over the batch)."""
        torch = _torch()
        c = self.cfg
        bp, d_root, tr = self.forward_vars()
        root, J, F = self.forward(bp, d_root, tr)
        out = {}
        relu = torch.nn.functional.relu
        # E_2d
        Xj = J[:, :, None, list(REPROJ_JOINTS)].expand(-1, -1, self.V, -1, -1)
        uvp, z = project_torch(self.K, self.R, self.t, Xj)
        e2 = ((uvp - self.uv) ** 2).sum(-1)
        rho2 = c.rho_px ** 2
        w = self.cf * (z > 1e-3)
        out["reproj"] = (w * rho2 * e2 / (e2 + rho2)).sum() / c.sigma_px ** 2
        if self.has_feet:
            Xf = F[:, :, None].expand(-1, -1, self.V, -1, -1)
            uvf, zf = project_torch(self.K, self.R, self.t, Xf)
            ef = ((uvf - self.uvf) ** 2).sum(-1)
            out["reproj_feet"] = (self.cff * (zf > 1e-3) * rho2 * ef / (ef + rho2)).sum() / c.sigma_px ** 2
        rec = self.rec
        # E_ground
        az = J[:, :, list(ANKLES), 2]
        out["ground"] = ((relu(c.ground_z_m - az) ** 2) * rec[..., None]).sum() / c.ground_m ** 2
        if self.has_feet:
            out["ground"] = out["ground"] + ((relu(c.foot_floor_m - F[..., 2]) ** 2) * rec[..., None]).sum() \
                / c.ground_m ** 2
        # E_contact
        cr2 = c.contact_rho ** 2

        def gm(x2):
            return cr2 * x2 / (x2 + cr2)

        out["contact_z"] = (self.planted * gm(((az - c.ankle_z_m) / c.contact_z_m) ** 2)).sum()
        if self.T > 1:
            g = self.gap[..., None, None]
            v = (J[:, 1:, list(ANKLES), :2] - J[:, :-1, list(ANKLES), :2]) / g             # [B, T-1, 2, 2]
            out["skate"] = (self.pair_p * gm((v ** 2).sum(-1) / c.skate_m ** 2)).sum()
            if self.has_feet:
                vf = (F[:, 1:, :, :2] - F[:, :-1, :, :2]) / g                              # [B, T-1, 6, 2]
                pf = torch.stack([self.pair_p[..., 0]] * 3 + [self.pair_p[..., 1]] * 3, -1)
                out["skate_feet"] = (pf * gm((vf ** 2).sum(-1) / c.foot_skate_m ** 2)).sum()
        # E_smooth
        if self.T > 2:
            Xs = torch.cat([J, F], dim=2) if self.has_feet else J
            out["smooth_joints"] = (self._acc(Xs, self.gap, self.tri) ** 2).sum() / c.smooth_m ** 2
            out["smooth_transl"] = (self._acc(tr, self.gap, self.tri) ** 2).sum() / c.transl_smooth_m ** 2
            out["smooth_orient"] = (self._acc(root, self.gap, self.tri) ** 2).sum() / c.orient_smooth ** 2
            out["smooth_pose"] = (self._acc(bp, self.gap, self.tri) ** 2).sum() / c.pose_smooth_rad ** 2
        # E_prior
        r3 = rec[..., None, None]
        out["prior_init"] = (((bp - self.bp0) ** 2) * r3).sum() / c.prior_init_rad ** 2 \
            + (((tr - self.tr0) ** 2) * rec[..., None]).sum() / c.prior_init_m ** 2
        out["prior_l2"] = ((bp ** 2) * r3).sum() / c.pose_l2_rad ** 2
        hinge = torch.zeros((), dtype=self.dtype, device=self.device)
        for h in c.hinges:
            a = bp[:, :, h.row]                                                        # [B, T, 3]
            flex = h.sign * a[..., h.axis]
            others = [k for k in range(3) if k != h.axis]
            hinge = hinge + ((relu(-flex) ** 2) * rec).sum() / h.hyper_rad ** 2 \
                + ((a[..., others] ** 2) * rec[..., None]).sum() / h.twist_rad ** 2
        out["prior_hinge"] = hinge
        if self.pose_prior_fn is not None:
            e = self.pose_prior_fn(bp.reshape(-1, 63)).reshape(self.B, self.T)
            out["prior_learned"] = c.pose_prior_weight * (e * rec).sum()
        if self.has_shape:
            out["shape"] = ((self.beta - self.beta0) ** 2).sum() / c.beta_sd ** 2
        return out

    def loss(self):
        return sum(self.terms().values())


def _lbfgs_stage(batch: _Batch, params, steps: int, cfg: SequenceFitConfig) -> tuple[int, float]:
    torch = _torch()
    if steps <= 0:
        return 0, float(batch.loss().detach())
    opt = torch.optim.LBFGS(params, lr=1.0, max_iter=cfg.lbfgs_iters, history_size=cfg.history,
                            line_search_fn="strong_wolfe", tolerance_grad=1e-9, tolerance_change=1e-12)
    nfev = [0]

    def closure():
        opt.zero_grad()
        loss = batch.loss()
        loss.backward()
        nfev[0] += 1
        return loss

    prev = float(batch.loss().detach())
    for _ in range(steps):
        opt.step(closure)
        cur = float(batch.loss().detach())
        if not np.isfinite(cur):
            raise FloatingPointError("the sequence fit's cost became non-finite")
        if abs(prev - cur) <= cfg.tol * max(abs(prev), 1.0):
            prev = cur
            break
        prev = cur
    return nfev[0], prev


# ---------------------------------------------------------------------------------------- reporting

def _report(batch: _Batch, b: int, J, F, uv_np, cf_np, fps: float) -> dict:
    """Unrobust diagnostics for player ``b`` from numpy joints ``J [T, 22, 3]`` (feet ``F``)."""
    s = batch.seqs[b]
    n = len(s.frames)
    out = {}
    # reprojection (conf-weighted RMS) of the limbs
    from nfl_gsplat.pose.leg_refit import project

    sel = list(REPROJ_JOINTS)
    X = np.broadcast_to(J[:, None, sel], (n, s.K.shape[1], len(sel), 3))
    uv, z = project(s.K, s.R, s.t, X)
    c = np.where(np.isfinite(np.asarray(s.uv, float)[:, :, sel]).all(-1), np.asarray(s.conf, float)[:, :, sel], 0.0)
    c = c * (z > 1e-3)
    d2 = ((uv - np.nan_to_num(np.asarray(s.uv, float)[:, :, sel])) ** 2).sum(-1)
    out["reproj_px"] = float(np.sqrt((c * d2).sum() / c.sum())) if c.sum() > 0 else float("nan")
    # planted ankle slide (cm / frame) on consecutive planted records, 05w's contacts
    pl = batch.planted.detach().cpu().numpy()[b, :n] > 0
    if n > 1:
        g, ok = _pairs(s.frames, batch.cfg.max_gap)
        both = pl[:-1] & pl[1:] & ok[:, None]
        sl = np.linalg.norm(np.diff(J[:, list(ANKLES), :2], axis=0), axis=-1) / g[:, None]
        out["skate_cm_per_frame"] = float(100 * sl[both].mean()) if both.any() else float("nan")
    else:
        out["skate_cm_per_frame"] = float("nan")
    # acceleration (m/s^2) over unit-gap triples
    if n > 2:
        f = np.asarray(s.frames, int)
        unit = (np.diff(f)[:-1] == 1) & (np.diff(f)[1:] == 1)
        acc = np.linalg.norm(J[2:] - 2 * J[1:-1] + J[:-2], axis=-1)[unit]
        out["accel_ms2"] = float(acc.mean() * fps ** 2) if acc.size else float("nan")
    else:
        out["accel_ms2"] = float("nan")
    out["min_ankle_z"] = float(J[:, list(ANKLES), 2].min())
    if F is not None:
        out["min_foot_z"] = float(F[..., 2].min())
    return out


def fit_sequences(seqs: list[PlayerSequence], cfg: SequenceFitConfig = SequenceFitConfig(), *,
                  pose_prior_fn=None, fps: float = 59.94) -> list[SequenceFitResult]:
    """Fit each player's whole sequence; ``cfg.players_per_batch`` players share one problem.
    ``pose_prior_fn(body_pose [N, 63] torch) -> [N]`` adds a learned pose energy (e.g. VPoser's
    squared encoder mean)."""
    out: list[SequenceFitResult] = []
    step = max(1, int(cfg.players_per_batch))
    for i in range(0, len(seqs), step):
        out.extend(_fit_batch(seqs[i:i + step], cfg, pose_prior_fn, fps))
    return out


def _fit_batch(seqs, cfg, pose_prior_fn, fps) -> list[SequenceFitResult]:
    import time

    torch = _torch()
    from scipy.spatial.transform import Rotation

    t0 = time.perf_counter()
    batch = _Batch(seqs, cfg)
    batch.pose_prior_fn = pose_prior_fn
    with torch.no_grad():
        _root, J0, F0 = batch.forward()
        terms0 = {k: float(v) for k, v in batch.terms().items()}
    J0 = J0.cpu().numpy()
    F0 = None if F0 is None else F0.cpu().numpy()
    n1, _ = _lbfgs_stage(batch, batch.v_root + batch.v_tr, cfg.stage1_steps, cfg)
    params = batch.v_root + batch.v_tr + batch.v_bp + ([batch.beta] if batch.has_shape else [])
    n2, cost = _lbfgs_stage(batch, params, cfg.stage2_steps, cfg)
    with torch.no_grad():
        root, J, F = batch.forward()
        terms1 = {k: float(v) for k, v in batch.terms().items()}
        bp = batch.bp.cpu().numpy()
        tr = batch.tr.cpu().numpy()
    root = root.cpu().numpy()
    J = J.cpu().numpy()
    F = None if F is None else F.cpu().numpy()
    beta = batch.beta.detach().cpu().numpy() if batch.has_shape else None
    seconds = time.perf_counter() - t0
    results = []
    for b, s in enumerate(seqs):
        n = len(s.frames)
        before = _report(batch, b, J0[b, :n], None if F0 is None else F0[b, :n], s.uv, s.conf, fps)
        after = _report(batch, b, J[b, :n], None if F is None else F[b, :n], s.uv, s.conf, fps)
        stats = {f"{k}_before": v for k, v in before.items()}
        stats.update({f"{k}_after": v for k, v in after.items()})
        stats.update({"records": n, "nfev": n1 + n2, "cost": cost, "seconds": seconds / len(seqs)})
        if b == 0:
            stats["terms_before"] = terms0
            stats["terms_after"] = terms1
        results.append(SequenceFitResult(
            body_pose=bp[b, :n].copy(),
            global_orient=Rotation.from_matrix(root[b, :n]).as_rotvec(),
            transl=tr[b, :n].copy(),
            betas=None if beta is None else beta[b, :np.asarray(s.betas).size].copy(),
            joints=J[b, :n].copy(),
            feet=None if F is None else F[b, :n].copy(),
            stats=stats))
    return results


# ---------------------------------------------------------------------------------------- inputs

def interpolate_init(frames_out, frames_in, body_pose, global_orient, transl):
    """The input fit at ``frames_out`` (a superset of ``frames_in``): kept where it exists, root
    rotations slerped, body pose and translation linearly interpolated between the nearest records,
    held beyond the ends. Gives the frames the per-frame fit dropped a start the whole-play fit can
    move from the film."""
    from scipy.spatial.transform import Rotation, Slerp

    from nfl_gsplat.pose.pose_prior import canonical

    fi = np.asarray(frames_in, int)
    fo = np.asarray(frames_out, int)
    bp = canonical(np.asarray(body_pose, float).reshape(len(fi), 21, 3))
    go = np.asarray(global_orient, float).reshape(len(fi), 3)
    tr = np.asarray(transl, float).reshape(len(fi), 3)
    if len(fi) == 1:
        return (np.repeat(bp, len(fo), 0), np.repeat(go, len(fo), 0), np.repeat(tr, len(fo), 0))
    fc = np.clip(fo, fi[0], fi[-1])
    rots = Slerp(fi, Rotation.from_rotvec(go))(fc).as_rotvec()
    lin = [np.stack([np.interp(fc, fi, a[:, k]) for k in range(a.shape[1])], 1)
           for a in (bp.reshape(len(fi), -1), tr)]
    out_bp = lin[0].reshape(len(fo), 21, 3)
    pos = {int(f): i for i, f in enumerate(fi)}
    for j, f in enumerate(fo):
        i = pos.get(int(f))
        if i is not None:
            out_bp[j], rots[j], lin[1][j] = bp[i], go[i], tr[i]
    return out_bp, rots, lin[1]


def feet_lookup(fdf) -> dict:
    """``{(cam, pid, clip_frame): (xy [6, 2], conf [6])}`` in FOOT_POINTS order from 05m's foot table
    (``keypoints_2d_feet.parquet``: cam, global_player_id, joint 17-22, frame, x, y, conf)."""
    ids = {wb: k for k, (wb, _n, _p) in enumerate(FOOT_POINTS)}
    out: dict = {}
    cam = fdf["cam"].astype(str).to_numpy()
    pid = fdf["global_player_id"].to_numpy(int)
    fr = fdf["frame"].to_numpy(int)
    j = fdf["joint"].to_numpy(int)
    xy = fdf[["x", "y"]].to_numpy(float)
    cf = fdf["conf"].to_numpy(float)
    for i in range(len(fdf)):
        k = ids.get(int(j[i]))
        if k is None:
            continue
        key = (cam[i], int(pid[i]), int(fr[i]))
        if key not in out:
            out[key] = (np.zeros((6, 2)), np.zeros(6))
        out[key][0][k] = xy[i]
        out[key][1][k] = cf[i]
    return out


def foot_observations(pid: int, frames, feet: dict, tracks: dict, shifts: dict, *, min_conf: float = 0.3,
                      cams=("sideline", "endzone")):
    """``(uv [T, V, 6, 2], conf [T, V, 6])`` of one player's foot points at its records, with the camera
    order and frame mapping of pose.leg_refit.observations_for."""
    cams = [c for c in cams if c in tracks]
    T, Vn = len(frames), len(cams)
    uv = np.zeros((T, Vn, 6, 2))
    conf = np.zeros((T, Vn, 6))
    for a, f in enumerate(frames):
        for v, cam in enumerate(cams):
            tr = tracks[cam]
            fc = int(f) + int(shifts.get(cam, 0))
            if fc < 0 or fc >= len(tr.conf) or tr.conf[fc] <= 0:
                continue
            rec = feet.get((cam, int(pid), fc))
            if rec is None:
                continue
            ok = rec[1] >= min_conf
            uv[a, v][ok], conf[a, v][ok] = rec[0][ok], rec[1][ok]
    return uv, conf


def load_smplx_shape(body_models_dir: Path | str, gender: str = "neutral", betas=None, n_betas: int = 10):
    """``(rest[22, 3], foot_rest[6, 3], shape_dirs[22, 3, n], foot_shape_dirs[6, 3, n])`` from the SMPL-X
    model at ``betas``: the joints J_regressor (v_template + S beta) of forward_kinematics.load_smplx_skeleton,
    the foot points at SMPLX_FOOT_VERTICES, and their derivatives in beta (both are linear in beta)."""
    from nfl_gsplat.errors import SetupError

    path = Path(body_models_dir) / "smplx" / f"SMPLX_{gender.upper()}.npz"
    if not path.exists():
        raise SetupError(f"SMPL-X model not found at {path}. See SETUP.md section 2 (license-gated download).")
    data = np.load(path, allow_pickle=True)
    v = data["v_template"].astype(np.float64)
    Jr = data["J_regressor"].astype(np.float64)
    S = data["shapedirs"].astype(np.float64)[..., :n_betas]                     # [V, 3, n]
    b = np.zeros(S.shape[-1]) if betas is None else np.asarray(betas, float).ravel()[:S.shape[-1]]
    vb = v + S[..., :b.size] @ b
    Jr = Jr[:NUM_BODY_JOINTS]
    rest = Jr @ vb
    dirs = np.einsum("jv,vcn->jcn", Jr, S)
    fv = list(SMPLX_FOOT_VERTICES)
    return rest, vb[fv], dirs, S[fv]


def vposer_energy(vp):
    """``pose_prior_fn`` for fit_sequences from a loaded VPoser (pose.pose_prior.load): the squared norm of
    the encoder mean, ``||mu(theta)||^2``, on the current body pose. A penalty on the pose itself rather than
    an optimisation over the latent (SMPLify-X), so the whole-play variables stay in axis-angle and the
    term is one more differentiable energy (VPoser, Pavlakos et al. 2019, https://smpl-x.is.tue.mpg.de)."""
    torch = _torch()

    def energy(bp63):
        mu = vp.encode(bp63.to(torch.float32)).mean
        return (mu ** 2).sum(-1).to(bp63.dtype)

    return energy
