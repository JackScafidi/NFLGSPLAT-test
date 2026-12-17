"""Leg refit over a whole play: reprojection, foot skate and ground terms (fix chunk F09).

WHY. The fits the render draws (05f, 05p) solve each frame on its own, or pull only toward the frame
before, and nothing in them knows that a planted foot stays where it was planted: the renderer then
paints legs on top (render/gait.py synthesises them above 0.08 m/frame, render/foot_lock.py guesses
stances from the fit's own hip angles). This module refits the LEGS of a fitted sequence against both
cameras' 2D keypoints at once, with the contacts from 05w (pose.contacts) holding a planted ankle still
and at ankle height, and a hinge keeping feet out of the turf. The upper body and the orientation are
kept as fitted; only the hip and knee rotations and a small pelvis shift move.

HOW. One sparse nonlinear least-squares problem per player over all of its records (scipy
``least_squares``, trust-region reflective, with the Jacobian's sparsity given so finite differences
cost about 45 forward passes per iteration whatever the length), wrapped in iteratively reweighted
least squares so a bad keypoint is down-weighted the Huber way instead of dragging the leg. Residuals,
each in units of "one tolerated error":

- reprojection of knees, ankles, shoulders, elbows and wrists in every camera, weighted by detector
  confidence; the COCO hips are left out, as SPIN's SMPLify leaves out OpenPose's, because the COCO
  hip is not where the SMPL-X hip joint is;
- a prior pulling the hips, knees and pelvis toward the input fit;
- the knee hinge: no hyperextension and little twist (SMPLify's bending prior, linearised);
- contact: on a planted frame the ankle sits at ankle height and does not slide between consecutive
  planted records (the foot-skate term of Rempe et al. 2020 and WHAM's contact-driven refinement);
- ground: no ankle below the turf on any frame (a one-sided hinge, so the flight phase of a sprint
  is still possible: the fits' old equality term put a foot on the turf on every frame);
- smoothness: small second differences of knee and ankle positions across records.

Sources: SMPLify (Bogo et al. 2016, https://arxiv.org/abs/1607.08128) and SPIN's fitting code
(https://github.com/nkolot/SPIN/blob/master/smplify/smplify.py, which ignores the hip joints);
Rempe et al. 2020, contact and skate terms (https://arxiv.org/abs/2007.11678); WHAM (Shin et al.
2024, https://arxiv.org/abs/2312.07531); Triggs et al., bundle adjustment's sparse Jacobians
(https://doi.org/10.1007/3-540-44480-7_21).

Pure numpy and scipy: it needs the SMPL-X rest skeleton (pose.forward_kinematics.load_smplx_skeleton)
only to be called on a real play; the tests run it on a synthetic skeleton.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares
from scipy.sparse import coo_matrix

from nfl_gsplat.pose.forward_kinematics import NUM_BODY_JOINTS, SMPLX_BODY_PARENTS, axis_angle_to_matrix

# body_pose rows (joint - 1) that the refit moves: left hip, right hip, left knee, right knee.
LEG_ROWS: tuple[int, ...] = (0, 1, 3, 4)
KNEE_ROWS: tuple[int, ...] = (3, 4)
ANKLES: tuple[int, ...] = (7, 8)                     # SMPL-X left, right ankle (feet order L, R)
SMOOTH_JOINTS: tuple[int, ...] = (4, 5, 7, 8)        # knees and ankles
# Joints compared with the keypoints: knees, ankles, shoulders, elbows, wrists (no hips: see the docstring).
REPROJ_JOINTS: tuple[int, ...] = (4, 5, 7, 8, 16, 17, 18, 19, 20, 21)
LEG_REPROJ: tuple[int, ...] = (4, 5, 7, 8)
N_VAR = 3 * len(LEG_ROWS) + 3                        # per record: hip and knee axis-angles, pelvis shift


@dataclass(frozen=True)
class LegRefitConfig:
    """Weights are reciprocals of the error each term tolerates per unit of cost."""

    sigma_px: float = 6.0            # keypoint error worth one unit
    huber_k: float = 2.0             # IRLS: a keypoint further than this many sigma is down-weighted
    irls_iters: int = 3
    prior_pose_rad: float = 0.5      # leg rotation away from the input fit worth one unit
    prior_transl_m: float = 0.05     # pelvis shift worth one unit
    knee_twist_rad: float = 0.3      # knee rotation off its hinge axis worth one unit
    knee_hyper_rad: float = 0.05     # knee hyperextension worth one unit
    contact_p: float = 0.5           # contact probability above which a foot counts as planted
    ankle_z_m: float = 0.08          # ankle height of a planted foot
    contact_z_m: float = 0.02        # planted ankle height error worth one unit
    skate_m: float = 0.005           # planted ankle slide between records worth one unit
    ground_z_m: float = 0.06         # an ankle lower than this is in the turf
    ground_m: float = 0.005          # penetration worth one unit
    smooth_m: float = 0.03           # second difference of a knee or ankle (per frame^2) worth one unit
    max_gap: int = 4                 # records further apart (frames) get no skate or smoothness term
    max_nfev: int = 60


@dataclass
class LegObservations:
    """Per record ``t`` and camera ``v``: intrinsics, world-to-camera pose (x_c = R X + t) and the
    keypoints in SMPL-X body order (pose.coco.coco_to_body); ``conf`` 0 where missing or no camera."""

    K: np.ndarray        # [T, V, 3, 3]
    R: np.ndarray        # [T, V, 3, 3]
    t: np.ndarray        # [T, V, 3]
    uv: np.ndarray       # [T, V, 22, 2]
    conf: np.ndarray     # [T, V, 22]


@dataclass
class LegRefitResult:
    body_pose: np.ndarray            # [T, 21, 3]
    transl: np.ndarray               # [T, 3]
    stats: dict = field(default_factory=dict)


def fk_joints_batch(rest_joints, rot_mats, transl, parents=SMPLX_BODY_PARENTS) -> np.ndarray:
    """World joint positions ``[T, J, 3]`` for rotations ``[T, J, 3, 3]`` and pelvis offsets ``[T, 3]``:
    pose.forward_kinematics.posed_joint_positions over a whole sequence at once."""
    rest = np.asarray(rest_joints, float)
    J = rest.shape[0]
    Rm = np.asarray(rot_mats, float)
    T = Rm.shape[0]
    G = np.empty((T, J, 3, 3))
    P = np.empty((T, J, 3))
    G[:, 0] = Rm[:, 0]
    P[:, 0] = rest[0][None, :] + np.asarray(transl, float).reshape(T, 3)
    for i in range(1, J):
        p = parents[i]
        G[:, i] = G[:, p] @ Rm[:, i]
        P[:, i] = P[:, p] + G[:, p] @ (rest[i] - rest[p])
    return P


def project(K, R, t, X):
    """Pixels ``[..., N, 2]`` of world points ``X [..., N, 3]`` and their camera depth ``[..., N]``."""
    xc = np.einsum("...ij,...nj->...ni", R, X) + t[..., None, :]
    z = xc[..., 2]
    zs = np.where(z > 1e-6, z, 1.0)
    uvh = np.einsum("...ij,...nj->...ni", K, xc / zs[..., None])
    return uvh[..., :2], z


class _Problem:
    """Residuals and their sparsity for one player's sequence."""

    def __init__(self, rest, frames, body_pose, global_orient, transl, obs: LegObservations,
                 p_contact, cfg: LegRefitConfig):
        self.rest = np.asarray(rest, float)
        self.frames = np.asarray(frames, int)
        self.T = len(self.frames)
        self.bp0 = np.asarray(body_pose, float).reshape(self.T, NUM_BODY_JOINTS - 1, 3)
        self.go = np.asarray(global_orient, float).reshape(self.T, 3)
        self.tr0 = np.asarray(transl, float).reshape(self.T, 3)
        self.obs = obs
        self.cfg = cfg
        self.V = obs.K.shape[1]
        self.jr = np.array(REPROJ_JOINTS)
        self.uv_obs = np.asarray(obs.uv, float)[:, :, self.jr]                       # [T, V, nJ, 2]
        self.conf = np.where(np.isfinite(self.uv_obs).all(-1), np.asarray(obs.conf, float)[:, :, self.jr], 0.0)
        self.uv_obs = np.nan_to_num(self.uv_obs)
        self.robust = np.ones_like(self.conf)
        pc = np.zeros((self.T, 2)) if p_contact is None else np.nan_to_num(np.asarray(p_contact, float))
        self.planted = np.where(pc > cfg.contact_p, pc, 0.0)                           # [T, 2]
        gaps = np.diff(self.frames)
        self.gap1 = gaps                                                               # [T-1]
        near = (gaps >= 1) & (gaps <= cfg.max_gap)
        self.skate_w = np.sqrt(self.planted[:-1] * self.planted[1:]) * near[:, None] / cfg.skate_m
        if self.T >= 3:
            g0, g1 = gaps[:-1], gaps[1:]
            self.smooth_ok = ((g0 >= 1) & (g0 <= cfg.max_gap) & (g1 >= 1) & (g1 <= cfg.max_gap)).astype(float)
        else:
            self.smooth_ok = np.zeros(0)
        self.leg0 = self.bp0[:, list(LEG_ROWS)].reshape(self.T, -1)
        self.x0 = np.concatenate([self.leg0, np.zeros((self.T, 3))], axis=1).ravel()

    # ---- the model -------------------------------------------------------------------------
    def unpack(self, x):
        x = x.reshape(self.T, N_VAR)
        bp = self.bp0.copy()
        bp[:, list(LEG_ROWS)] = x[:, :3 * len(LEG_ROWS)].reshape(self.T, len(LEG_ROWS), 3)
        return bp, self.tr0 + x[:, 3 * len(LEG_ROWS):]

    def joints(self, x):
        bp, tr = self.unpack(x)
        aa = np.concatenate([self.go[:, None], bp], axis=1)                            # [T, 22, 3]
        return fk_joints_batch(self.rest, axis_angle_to_matrix(aa), tr)

    def reproj_error(self, J):
        """Pixel residual ``[T, V, nJ, 2]`` and a mask of the terms that count."""
        X = np.broadcast_to(J[:, None, self.jr], (self.T, self.V, len(self.jr), 3))
        uv, z = project(self.obs.K, self.obs.R, self.obs.t, X)
        ok = (z > 1e-6) & (self.conf > 0)
        return np.where(ok[..., None], uv - self.uv_obs, 0.0), ok

    def residuals(self, x):
        c = self.cfg
        J = self.joints(x)
        xr = x.reshape(self.T, N_VAR)
        e, ok = self.reproj_error(J)
        w = np.sqrt(self.conf * self.robust) * ok / c.sigma_px
        r_rep = (e * w[..., None]).ravel()
        r_pose = ((xr[:, :3 * len(LEG_ROWS)] - self.leg0) / c.prior_pose_rad).ravel()
        r_tr = (xr[:, 3 * len(LEG_ROWS):] / c.prior_transl_m).ravel()
        bp, _ = self.unpack(x)
        knee = bp[:, list(KNEE_ROWS)]                                                  # [T, 2, 3]
        r_knee = np.concatenate([np.maximum(0.0, -knee[..., :1]) / c.knee_hyper_rad,
                                 knee[..., 1:] / c.knee_twist_rad], axis=-1).ravel()
        az = J[:, list(ANKLES), 2]                                                     # [T, 2]
        r_ground = (np.maximum(0.0, c.ground_z_m - az) / c.ground_m).ravel()
        r_height = (np.sqrt(self.planted) * (az - c.ankle_z_m) / c.contact_z_m).ravel()
        axy = J[:, list(ANKLES), :2]                                                   # [T, 2, 2]
        r_skate = (np.diff(axy, axis=0) * self.skate_w[..., None]).ravel()
        if self.T >= 3:
            S = J[:, list(SMOOTH_JOINTS)]
            g0 = self.gap1[:-1].astype(float)[:, None, None]
            g1 = self.gap1[1:].astype(float)[:, None, None]
            acc = 2.0 * ((S[2:] - S[1:-1]) / np.maximum(g1, 1) - (S[1:-1] - S[:-2]) / np.maximum(g0, 1)) \
                / np.maximum(g0 + g1, 1)
            r_smooth = (acc * self.smooth_ok[:, None, None] / c.smooth_m).ravel()
        else:
            r_smooth = np.zeros(0)
        return np.concatenate([r_rep, r_pose, r_tr, r_knee, r_ground, r_height, r_skate, r_smooth])

    def sparsity(self):
        """Which variables each residual can depend on, in the order :meth:`residuals` stacks them."""
        T, nJ = self.T, len(self.jr)
        blocks = [
            (self.V * nJ * 2, 0, T),           # reprojection: frame t
            (3 * len(LEG_ROWS), 0, T),         # pose prior
            (3, 0, T),                         # pelvis prior
            (2 * 3, 0, T),                     # knee hinge
            (2, 0, T),                         # ground
            (2, 0, T),                         # planted height
            (2 * 2, 1, max(T - 1, 0)),         # skate: t, t+1
            (len(SMOOTH_JOINTS) * 3, 2, max(T - 2, 0)),  # smoothness: t, t+1, t+2
        ]
        rows, cols, row = [], [], 0
        for n, span, cnt in blocks:
            if cnt == 0:
                continue
            r = row + np.arange(cnt * n).reshape(cnt, n)                               # [cnt, n]
            c = (np.arange(cnt)[:, None] * N_VAR + np.arange((span + 1) * N_VAR)[None, :])  # [cnt, m]
            rows.append(np.repeat(r[:, :, None], c.shape[1], axis=2).ravel())
            cols.append(np.repeat(c[:, None, :], n, axis=1).ravel())
            row += cnt * n
        rows = np.concatenate(rows) if rows else np.zeros(0, int)
        cols = np.concatenate(cols) if cols else np.zeros(0, int)
        return coo_matrix((np.ones(len(rows), int), (rows, cols)), shape=(row, T * N_VAR)).tocsr()

    def update_robust(self, x):
        """IRLS weights (Huber): 1 within ``huber_k`` sigma, ``k / r`` beyond."""
        e, ok = self.reproj_error(self.joints(x))
        r = np.linalg.norm(e, axis=-1) / self.cfg.sigma_px
        k = self.cfg.huber_k
        self.robust = np.where(ok & (r > k), k / np.maximum(r, 1e-9), 1.0)


def skate_per_frame(J, frames, p_contact, *, contact_p: float = 0.5, max_gap: int = 4) -> float:
    """Mean horizontal ankle slide (metres per frame) between consecutive planted records; NaN when none."""
    J = np.asarray(J, float)
    f = np.asarray(frames, int)
    pc = np.asarray(p_contact, float)
    out = []
    for k, j in enumerate(ANKLES):
        for a in range(len(f) - 1):
            g = f[a + 1] - f[a]
            if 1 <= g <= max_gap and pc[a, k] > contact_p and pc[a + 1, k] > contact_p:
                out.append(np.linalg.norm(J[a + 1, j, :2] - J[a, j, :2]) / g)
    return float(np.mean(out)) if out else float("nan")


def reprojection_px(prob: _Problem, x, joints=LEG_REPROJ) -> float:
    """Confidence-weighted RMS pixel error over ``joints`` (unrobust, for reporting)."""
    e, ok = prob.reproj_error(prob.joints(x))
    sel = np.isin(prob.jr, joints)
    d2 = (e[:, :, sel] ** 2).sum(-1)
    w = prob.conf[:, :, sel] * ok[:, :, sel]
    return float(np.sqrt((w * d2).sum() / w.sum())) if w.sum() > 0 else float("nan")


def refit_legs(rest_joints, frames, body_pose, global_orient, transl, obs: LegObservations,
               p_contact=None, cfg: LegRefitConfig = LegRefitConfig()) -> LegRefitResult:
    """Refit the hips, knees and pelvis offset of one player's sequence. ``frames`` are the records'
    timeline frames (increasing; gaps over ``cfg.max_gap`` cut the skate and smoothness terms),
    ``p_contact [T, 2]`` the per-foot contact probability (left, right) or None for no contact terms."""
    prob = _Problem(rest_joints, frames, body_pose, global_orient, transl, obs, p_contact, cfg)
    if prob.T == 0:
        raise ValueError("refit_legs needs at least one record")
    sparsity = prob.sparsity()
    x = prob.x0.copy()
    J0 = prob.joints(x)
    stats = {"reproj_px_before": reprojection_px(prob, x),
             "skate_m_before": skate_per_frame(J0, prob.frames, prob.planted, contact_p=0.0, max_gap=cfg.max_gap)}
    nfev = 0
    for _ in range(max(1, cfg.irls_iters)):
        sol = least_squares(prob.residuals, x, jac_sparsity=sparsity, method="trf", x_scale="jac",
                            max_nfev=cfg.max_nfev, xtol=1e-8, ftol=1e-8)
        x = sol.x
        nfev += int(sol.nfev)
        prob.update_robust(x)
    J = prob.joints(x)
    bp, tr = prob.unpack(x)
    stats.update({"reproj_px_after": reprojection_px(prob, x),
                  "skate_m_after": skate_per_frame(J, prob.frames, prob.planted, contact_p=0.0, max_gap=cfg.max_gap),
                  "min_ankle_z": float(J[:, list(ANKLES), 2].min()),
                  "nfev": nfev, "cost": float(sol.cost)})
    return LegRefitResult(body_pose=bp, transl=tr, stats=stats)


def keypoint_lookup(kdf) -> dict:
    """``{(cam, pid, clip_frame): (xy [17, 2], conf [17])}`` from 05m's keypoint table
    (cam, global_player_id, joint, frame, x, y, conf)."""
    cam = kdf["cam"].astype(str).to_numpy()
    pid = kdf["global_player_id"].to_numpy(int)
    fr = kdf["frame"].to_numpy(int)
    j = kdf["joint"].to_numpy(int)
    xy = kdf[["x", "y"]].to_numpy(float)
    cf = kdf["conf"].to_numpy(float)
    out: dict = {}
    for i in range(len(kdf)):
        if not 0 <= j[i] < 17:
            continue
        key = (cam[i], int(pid[i]), int(fr[i]))
        if key not in out:
            out[key] = (np.zeros((17, 2)), np.zeros(17))
        out[key][0][j[i]] = xy[i]
        out[key][1][j[i]] = cf[i]
    return out


def observations_for(pid: int, frames, kp: dict, tracks: dict, shifts: dict, *, min_conf: float = 0.3,
                     cams=("sideline", "endzone")) -> LegObservations:
    """The cameras and keypoints of one player at its record ``frames`` (timeline frames). A camera's
    clip frame is ``frame + shifts[cam]`` (the endzone's clip_offset); a camera frame outside its
    track, or with no calibration, contributes nothing (conf 0), never a clamped neighbour."""
    from nfl_gsplat.pose.coco import coco_to_body

    cams = [c for c in cams if c in tracks]
    T, Vn = len(frames), len(cams)
    K = np.tile(np.eye(3), (T, Vn, 1, 1))
    R = np.tile(np.eye(3), (T, Vn, 1, 1))
    t = np.zeros((T, Vn, 3))
    t[..., 2] = 1.0
    uv = np.zeros((T, Vn, NUM_BODY_JOINTS, 2))
    conf = np.zeros((T, Vn, NUM_BODY_JOINTS))
    for a, f in enumerate(frames):
        for v, cam in enumerate(cams):
            tr = tracks[cam]
            fc = int(f) + int(shifts.get(cam, 0))
            if fc < 0 or fc >= len(tr.conf) or tr.conf[fc] <= 0:
                continue
            rec = kp.get((cam, int(pid), fc))
            if rec is None:
                continue
            K[a, v], R[a, v], t[a, v] = tr.K[fc], tr.R[fc], tr.t[fc]
            uv[a, v], conf[a, v] = coco_to_body(rec[0], rec[1], min_conf=min_conf)
    return LegObservations(K=K, R=R, t=t, uv=uv, conf=conf)


def contact_matrix(contacts, pid: int, frames) -> np.ndarray:
    """``[T, 2]`` contact probability (left, right) of one player from 05w's contacts table; 0 where
    05w has no row (no contact term there)."""
    out = np.zeros((len(frames), 2))
    c = contacts[contacts["pid"] == pid]
    if c.empty:
        return out
    pos = {int(f): i for i, f in enumerate(frames)}
    for f, foot, p in zip(c["frame"].to_numpy(int), c["foot"].astype(str), c["p_contact"].to_numpy(float)):
        i = pos.get(int(f))
        if i is not None and foot in ("L", "R"):
            out[i, 0 if foot == "L" else 1] = p
    return out
