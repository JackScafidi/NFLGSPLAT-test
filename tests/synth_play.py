"""A synthetic two-camera NFL play with ground truth, for the whole-play pose fitter (pose-temporal).

WHY. The fitter is judged on what it does to a play: joint error, planted feet that do not slide,
jitter, ankles out of the turf, agreement with the keypoints. A real play has no ground truth, so this
module builds one that is hard in the ways a broadcast play is hard, and runs the CURRENT pipeline on
it (:func:`baseline_fit`) so a new fitter has a "before" number on the same data.

WHAT. :func:`make_synthetic_play` returns a :class:`SyntheticPlay`:

- players: the test skeleton of tests/test_leg_refit.py (SMPL-X's tree, y up, z forward, x to the
  body's left) scaled by a stature factor in [0.95, 1.08], with heel and toe points (``foot_rest``,
  FOOT_POINTS order: L big toe, L small toe, L heel, R big toe, R small toe, R heel);
- motion at 59.94 fps: per player a jog (2-3 m/s), a sprint (6-8 m/s, with a flight phase) or a jog
  that accelerates into a sprint, and often a cut (the heading turns over ten frames, the body leans
  into the turn). Footsteps come from a gait phase whose cadence and duty factor follow the speed; a
  planted ankle is put on its target by analytic two-bone inverse kinematics and the foot is held
  flat at the plant's heading, so planted ankles, heels and toes are EXACTLY still; arms swing
  against the opposite thigh, the torso leans with speed and counter-rotates the pelvis;
- two broadcast cameras: a sideline camera high up (~45-60 m, 15-25 m up) and an endzone camera
  behind the end line (~55-80 m, elevated), focal length chosen so a player is ~100-150 px tall at
  1920x1080, both panning (and slowly zooming) to follow the players' centroid with a lag;
- keypoints as a COCO-17 detector mapped by pose.coco.coco_to_body would give them: only the joints
  COCO has (limbs 1, 2, 4, 5, 7, 8, 16-21; the pelvis from the two hips, the neck from the shoulders,
  the head from the face) carry confidence; the COCO "hips" are 4 cm below and 3 cm outside the
  SMPL-X hip joints; Gaussian noise, heavy-tailed outliers (15-60 px, some with confident scores),
  left/right label swaps of a whole limb pair in one view for 1-4 frames, dropouts, missed detections
  and occlusion runs (one view loses a player's legs for 5-15 frames); confidences under 0.3 are
  zeroed (coco_to_body's gate). Foot keypoints (COCO-WholeBody 17-22) the same way.
- ``p_contact``: the true stance smoothed, delayed 0-3 frames at its transitions, 0.8-0.95 planted
  and 0.05-0.2 in the air, with a few wrong frames (what 05w gives).

:func:`baseline_fit` is the current pipeline on these keypoints: 05n (keypoint_filter.reject_outliers
per joint track, then pose.triangulate.triangulate_joints_two_view with the 0.3 confidence gate and
the 20 px reprojection gate, frames with >= 6 joints, players with >= 8 frames) and 05f as
pipeline_play.sh runs it (pose.refit_fused.refit_player with SMPLXFitConfig(max_iter=50,
min_valid_joints=6, min_frame_validity_frac=0.5, temporal_weight=0.3, f_scale=0.1)), on the player's
true rest skeleton (the betas are known). The one thing 05f has that this does not is the sideline
network's first-frame body pose as a warm start; here it starts from zeros.

:func:`metrics` scores joints (and optionally foot points) against the truth.

Pure numpy and scipy.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation

from nfl_gsplat.pose.forward_kinematics import NUM_BODY_JOINTS, SMPLX_BODY_PARENTS, axis_angle_to_matrix
from nfl_gsplat.pose.leg_refit import LegObservations, project

FPS = 59.94
WIDTH, HEIGHT = 1920, 1080
CAMS = ("sideline", "endzone")
GRAVITY = 9.81

# Rest skeleton of tests/test_leg_refit.py (SMPL-X frame: y up, z forward, x to the body's left), metres.
REST = np.array([
    [0.00, 0.00, 0.0],                                   # 0 pelvis
    [0.09, -0.08, 0.0], [-0.09, -0.08, 0.0],             # 1, 2 hips
    [0.00, 0.10, 0.0],                                   # 3 spine1
    [0.10, -0.48, 0.0], [-0.10, -0.48, 0.0],             # 4, 5 knees
    [0.00, 0.23, 0.0],                                   # 6 spine2
    [0.10, -0.88, 0.0], [-0.10, -0.88, 0.0],             # 7, 8 ankles
    [0.00, 0.35, 0.0],                                   # 9 spine3
    [0.10, -0.94, 0.12], [-0.10, -0.94, 0.12],           # 10, 11 feet
    [0.00, 0.55, 0.0],                                   # 12 neck
    [0.08, 0.47, 0.0], [-0.08, 0.47, 0.0],               # 13, 14 collars
    [0.00, 0.70, 0.0],                                   # 15 head
    [0.18, 0.47, 0.0], [-0.18, 0.47, 0.0],               # 16, 17 shoulders
    [0.20, 0.20, 0.0], [-0.20, 0.20, 0.0],               # 18, 19 elbows
    [0.20, -0.05, 0.0], [-0.20, -0.05, 0.0],             # 20, 21 wrists
])
ANKLE_SOLE = 0.08            # ankle height above the sole at stature 1 (the heel is this far below the ankle)

# FOOT_POINTS of the fitter (COCO-WholeBody index, name, parent SMPL-X joint), in this order.
FOOT_POINTS = ((17, "L_bigtoe", 10), (18, "L_smalltoe", 10), (19, "L_heel", 7),
               (20, "R_bigtoe", 11), (21, "R_smalltoe", 11), (22, "R_heel", 8))
FOOT_PARENTS = tuple(p for _i, _n, p in FOOT_POINTS)
FOOT_OF_SIDE = ((0, 1, 2), (3, 4, 5))                    # foot points of the left, right foot

ANKLES = (7, 8)
COCO_LIMBS = (1, 2, 4, 5, 7, 8, 16, 17, 18, 19, 20, 21)  # SMPL-X joints a COCO keypoint maps to (1, 2 offset)
OBSERVED = COCO_LIMBS + (0, 12, 15)                      # plus pelvis (hips), neck (shoulders), head (face)
LEG_JOINTS = (1, 2, 4, 5, 7, 8, 10, 11)
ARM_JOINTS = (16, 17, 18, 19, 20, 21)
TORSO_JOINTS = (0, 3, 6, 9, 12, 13, 14, 15)
LIMB_REPROJ = (4, 5, 7, 8, 16, 17, 18, 19, 20, 21)       # keypoints that sit on their joint (no hips, no derived)
LEG_SWAP = ((1, 2), (4, 5), (7, 8))
ARM_SWAP = ((16, 17), (18, 19), (20, 21))
LEG_KP = (0, 1, 2, 4, 5, 7, 8)                           # lost with the legs in an occlusion run
MIN_CONF = 0.3                                           # coco_to_body / 05n gate

# Mean detector confidence per observed joint (wrists least sure, as on play 1).
_CONF_MEAN = {1: 0.86, 2: 0.86, 4: 0.82, 5: 0.82, 7: 0.76, 8: 0.76, 15: 0.85,
              16: 0.88, 17: 0.88, 18: 0.76, 19: 0.76, 20: 0.66, 21: 0.66}
_FEET_CONF_MEAN = 0.72

# body_pose rows (joint - 1)
_ROW = {"hip": (0, 1), "spine1": 2, "knee": (3, 4), "spine2": 5, "ankle": (6, 7), "spine3": 8,
        "foot": (9, 10), "neck": 11, "head": 14, "shoulder": (15, 16), "elbow": (17, 18)}


@dataclass
class SyntheticPlay:
    rest: np.ndarray          # [P, 22, 3] per-player rest skeleton (SMPL-X frame, y up)
    foot_rest: np.ndarray     # [P, 6, 3] heel/toe rest points (FOOT_POINTS order)
    frames: np.ndarray        # [T] timeline frames 0..T-1
    body_pose: np.ndarray     # [P, T, 21, 3] ground truth
    global_orient: np.ndarray  # [P, T, 3]
    transl: np.ndarray        # [P, T, 3]
    joints: np.ndarray        # [P, T, 22, 3] ground-truth world joints
    feet: np.ndarray          # [P, T, 6, 3] ground-truth world foot points
    stance: np.ndarray        # [P, T, 2] bool, true planted (L, R)
    K: np.ndarray             # [T, V, 3, 3]
    R: np.ndarray             # [T, V, 3, 3]
    t: np.ndarray             # [T, V, 3]
    uv: np.ndarray            # [P, T, V, 22, 2] noisy keypoints in SMPL-X body order (0 where unknown)
    conf: np.ndarray          # [P, T, V, 22] 0 where missing
    uv_feet: np.ndarray       # [P, T, V, 6, 2] noisy foot keypoints
    conf_feet: np.ndarray     # [P, T, V, 6]
    p_contact: np.ndarray     # [P, T, 2] noisy contact probability (as 05w would give)
    # extras (not in the SPEC's list; handy for tests and reports)
    kinds: tuple = ()         # per player: "jog", "sprint" or "accel"
    cut_frame: np.ndarray = field(default_factory=lambda: np.zeros(0))   # [P] frame of the cut, -1 for none
    speed: np.ndarray = field(default_factory=lambda: np.zeros(0))       # [P, T] m/s
    cams: tuple = CAMS
    width: int = WIDTH
    height: int = HEIGHT
    fps: float = FPS

    @property
    def n_players(self) -> int:
        return int(self.rest.shape[0])

    @property
    def n_frames(self) -> int:
        return int(len(self.frames))

    def camera_tracks(self) -> dict:
        """``{cam: calibration.cameras_io.CameraTrack}`` over the play's frames."""
        from nfl_gsplat.calibration.cameras_io import CameraTrack

        return {cam: CameraTrack(K=self.K[:, v].copy(), R=self.R[:, v].copy(), t=self.t[:, v].copy(),
                                 conf=np.ones(self.n_frames), width=self.width, height=self.height)
                for v, cam in enumerate(self.cams)}

    def observations(self, p: int) -> LegObservations:
        """Player ``p``'s keypoints in pose.leg_refit's form."""
        return LegObservations(K=self.K, R=self.R, t=self.t, uv=self.uv[p], conf=self.conf[p])


# ---- rotations and kinematics -----------------------------------------------------------------

def _rx(a):
    a = np.asarray(a, float)
    c, s = np.cos(a), np.sin(a)
    out = np.zeros(a.shape + (3, 3))
    out[..., 0, 0] = 1.0
    out[..., 1, 1], out[..., 1, 2], out[..., 2, 1], out[..., 2, 2] = c, -s, s, c
    return out


def _ry(a):
    a = np.asarray(a, float)
    c, s = np.cos(a), np.sin(a)
    out = np.zeros(a.shape + (3, 3))
    out[..., 1, 1] = 1.0
    out[..., 0, 0], out[..., 0, 2], out[..., 2, 0], out[..., 2, 2] = c, s, -s, c
    return out


def _rz(a):
    a = np.asarray(a, float)
    c, s = np.cos(a), np.sin(a)
    out = np.zeros(a.shape + (3, 3))
    out[..., 2, 2] = 1.0
    out[..., 0, 0], out[..., 0, 1], out[..., 1, 0], out[..., 1, 1] = c, -s, s, c
    return out


def _rotvec(M):
    M = np.asarray(M, float)
    return Rotation.from_matrix(M.reshape(-1, 3, 3)).as_rotvec().reshape(M.shape[:-2] + (3,))


def _body_to_world(heading):
    """Rotation taking the SMPL-X frame (y up, z forward) to the world (z up) facing ``heading``
    (radians from world +x, counter-clockwise)."""
    return _rz(np.asarray(heading, float) + np.pi / 2) @ _rx(np.full(np.shape(heading), np.pi / 2))


def fk_global(rest, rot_mats, transl, parents=SMPLX_BODY_PARENTS):
    """Global rotations ``G [T, J, 3, 3]`` and positions ``P [T, J, 3]`` (pelvis at rest[0] + transl)."""
    rest = np.asarray(rest, float)
    Rm = np.asarray(rot_mats, float)
    T, J = Rm.shape[:2]
    G = np.empty((T, J, 3, 3))
    P = np.empty((T, J, 3))
    G[:, 0] = Rm[:, 0]
    P[:, 0] = rest[0] + np.asarray(transl, float).reshape(T, 3)
    for i in range(1, J):
        p = parents[i]
        G[:, i] = G[:, p] @ Rm[:, i]
        P[:, i] = P[:, p] + G[:, p] @ (rest[i] - rest[p])
    return G, P


def foot_points_world(rest, foot_rest, G, P):
    """World foot points ``[T, 6, 3]``: G_parent @ (foot_rest - rest[parent]) + P_parent."""
    rest = np.asarray(rest, float)
    out = np.empty(G.shape[:1] + (len(FOOT_PARENTS), 3))
    for k, par in enumerate(FOOT_PARENTS):
        out[:, k] = P[:, par] + G[:, par] @ (np.asarray(foot_rest, float)[k] - rest[par])
    return out


def pose_world(rest, foot_rest, body_pose, global_orient, transl):
    """``(joints [T, 22, 3], feet [T, 6, 3])`` of a pose sequence; rows with any NaN parameter give NaN."""
    bp = np.asarray(body_pose, float).reshape(-1, NUM_BODY_JOINTS - 1, 3)
    go = np.asarray(global_orient, float).reshape(-1, 3)
    tr = np.asarray(transl, float).reshape(-1, 3)
    bad = ~(np.isfinite(bp).all((1, 2)) & np.isfinite(go).all(1) & np.isfinite(tr).all(1))
    aa = np.concatenate([go[:, None], bp], axis=1)
    aa[bad] = 0.0
    G, P = fk_global(rest, axis_angle_to_matrix(aa), np.where(bad[:, None], 0.0, tr))
    feet = foot_points_world(rest, foot_rest, G, P)
    P[bad] = np.nan
    feet[bad] = np.nan
    return P, feet


def joints_from_params(play: SyntheticPlay, body_pose, global_orient, transl, *, with_feet: bool = False):
    """World joints ``[P, T, 22, 3]`` (and feet ``[P, T, 6, 3]``) of fitted parameters on the play's
    rest skeletons; NaN where a frame's parameters are NaN."""
    Pn = play.n_players
    J = np.full((Pn, play.n_frames, NUM_BODY_JOINTS, 3), np.nan)
    F = np.full((Pn, play.n_frames, len(FOOT_PARENTS), 3), np.nan)
    for p in range(Pn):
        J[p], F[p] = pose_world(play.rest[p], play.foot_rest[p], body_pose[p], global_orient[p], transl[p])
    return (J, F) if with_feet else J


# ---- one player's motion ----------------------------------------------------------------------

def _smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _runs(mask):
    """``[(start, stop)]`` of the True runs of a 1-D bool array."""
    m = np.concatenate([[False], np.asarray(mask, bool), [False]])
    d = np.diff(m.astype(int))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def _wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def _player_skeleton(rng):
    s = rng.uniform(0.95, 1.08)
    rest = REST * s
    foot = np.zeros((6, 3))
    toe = rng.uniform(0.15, 0.18)
    heel_back = rng.uniform(0.055, 0.065)
    for side, ankle, sign in ((0, 7, 1.0), (1, 8, -1.0)):        # sign: +x is the left foot's outside
        a = rest[ankle]
        sole = -ANKLE_SOLE * s
        foot[3 * side + 0] = a + s * np.array([-0.015 * sign, 0.0, toe]) + [0, sole, 0]             # big toe
        foot[3 * side + 1] = a + s * np.array([0.035 * sign, 0.0, toe - 0.035]) + [0, sole, 0]      # small toe
        foot[3 * side + 2] = a + s * np.array([0.0, 0.0, -heel_back]) + [0, sole, 0]                # heel
    return s, rest, foot


def _simulate_player(rng, kind, T, start_xy, heading0, cut, stature, rest, pad=60):
    """Ground-truth motion of one player over ``T`` frames (simulated on a padded timeline so the play
    starts mid-stride). Returns body_pose, global_orient, transl, stance and the speed."""
    n = T + 2 * pad
    tt = np.arange(n) - pad
    dt = 1.0 / FPS
    s = stature

    # speed and heading
    if kind == "jog":
        v = np.full(n, rng.uniform(2.0, 3.0))
    elif kind == "sprint":
        v = np.full(n, rng.uniform(6.0, 8.0))
    elif kind == "accel":
        v0, v1 = rng.uniform(2.0, 3.0), rng.uniform(6.0, 7.5)
        c = rng.uniform(0.25, 0.55) * T
        v = v0 + (v1 - v0) * _smoothstep((tt - c) / 30.0 + 0.5)
    else:
        raise ValueError(f"unknown behaviour {kind!r}")
    h = np.full(n, heading0)
    if cut is not None:
        c0, dh = cut
        h = h + dh * _smoothstep((tt - c0) / 10.0)
    xy = np.cumsum(np.stack([v * np.cos(h), v * np.sin(h)], 1) * dt, axis=0)
    xy = xy - xy[pad] + np.asarray(start_xy, float)
    hdot = np.gradient(np.unwrap(h)) * FPS

    # gait phase: cadence and duty factor follow the speed (running: stance < half the cycle, so both
    # feet leave the turf every step, a long flight in the sprint)
    step_hz = 2.2 + 0.3 * v
    phi = np.cumsum(0.5 * step_hz * dt) + rng.uniform(0, 1)
    duty = 0.42 - 0.025 * v
    stance = np.stack([((phi + 0.5 * k) % 1.0) < duty for k in (0, 1)], axis=1)       # [n, 2] L, R

    # footsteps: each stance run plants the foot under the hip line at mid-stance, flat at the heading
    ankle_h = ANKLE_SOLE * s
    clear = 0.08 + 0.045 * v
    pitch_max = 0.35 + 0.07 * v
    targets = np.zeros((n, 2, 3))
    foot_yaw = np.zeros((n, 2))
    foot_pitch = np.zeros((n, 2))
    for k, lat_sign in ((0, 1.0), (1, -1.0)):
        runs = _runs(stance[:, k])
        plants = []
        for a, b in runs:
            m = 0.5 * (a + b - 1)
            i0 = int(np.floor(m))
            w = m - i0
            i1 = min(i0 + 1, n - 1)
            hm = (1 - w) * h[i0] + w * h[i1]
            pos = (1 - w) * xy[i0] + w * xy[i1]
            left = np.array([-np.sin(hm), np.cos(hm)])
            plants.append((a, b, pos + lat_sign * 0.07 * s * left, hm + lat_sign * 0.08))
        if not plants:
            raise RuntimeError("no footstep in the simulated window")
        for a, b, pos, yaw in plants:
            targets[a:b, k, :2] = pos
            targets[a:b, k, 2] = ankle_h
            foot_yaw[a:b, k] = yaw
        for (a0, b0, p0, y0), (a1, _b1, p1, y1) in zip(plants[:-1], plants[1:]):
            idx = np.arange(b0, a1)
            u = (idx - (b0 - 1)) / (a1 - (b0 - 1))
            sm = _smoothstep(u)[:, None]
            targets[idx, k, :2] = p0 + sm * (p1 - p0)
            targets[idx, k, 2] = ankle_h + clear[idx] * np.sin(np.pi * u ** 0.75)
            foot_yaw[idx, k] = y0 + _wrap(y1 - y0) * sm[:, 0]
            foot_pitch[idx, k] = pitch_max[idx] * np.sin(np.pi * u) * (1.0 - 0.5 * u)
        a_first, _, p_first, y_first = plants[0]
        targets[:a_first, k] = [*p_first, ankle_h]
        foot_yaw[:a_first, k] = y_first
        _, b_last, p_last, y_last = plants[-1]
        targets[b_last:, k] = [*p_last, ankle_h]
        foot_yaw[b_last:, k] = y_last
    G_foot = _body_to_world(foot_yaw) @ _rx(foot_pitch)                                # [n, 2, 3, 3]

    # pelvis: orientation (heading, lean into a turn, gait yaw, forward tilt) and height
    roll = -np.clip(np.arctan(v * hdot / GRAVITY), -0.35, 0.35)
    beta = -(0.06 + 0.01 * v) * np.cos(2 * np.pi * phi)            # pelvis yaw: forward with the forward leg
    tilt = 0.05 + 0.01 * v
    G0 = _body_to_world(h) @ _rz(roll) @ _ry(beta) @ _rx(np.full(n, tilt))
    z_nom = (0.86 - 0.01 * v) * s - 0.025 * np.cos(4 * np.pi * (phi - duty / 2))
    pel = np.concatenate([xy, z_nom[:, None]], axis=1)

    legs = ((1, 4, 7), (2, 5, 8))
    reach = []
    for hip, knee, ankle in legs:
        u1, u2 = rest[knee] - rest[hip], rest[ankle] - rest[knee]
        A = u1[0] * u2[0]
        B = u1[1] * u2[1] + u1[2] * u2[2]
        C = u1[2] * u2[1] - u1[1] * u2[2]
        reach.append((u1, u2, A, B, C, np.sqrt(u1 @ u1 + u2 @ u2 + 2 * (A + np.hypot(B, C)))))
    # lower the pelvis where a planted leg could not reach its plant with a slightly bent knee
    zlim = np.full(n, np.inf)
    for k, (hip, _knee, _ankle) in enumerate(legs):
        off = G0 @ (rest[hip] - rest[0])
        Ph = pel + rest[0] + off
        horiz = np.linalg.norm(targets[:, k, :2] - Ph[:, :2], axis=1)
        rmax = 0.97 * reach[k][5]
        hz_max = targets[:, k, 2] + np.sqrt(np.maximum(rmax ** 2 - horiz ** 2, 0.0))
        lim = pel[:, 2] + hz_max - Ph[:, 2]
        zlim = np.where(stance[:, k], np.minimum(zlim, lim), zlim)
    z = np.minimum(pel[:, 2], zlim)
    z = np.minimum(gaussian_filter1d(z, 1.5, mode="nearest"), zlim)
    pel[:, 2] = z
    transl = pel - rest[0]

    bp = np.zeros((n, 21, 3))
    # torso: forward lean with speed, counter-rotation of the pelvis's gait yaw; head kept level
    lean = 0.06 + 0.03 * v
    for row in (_ROW["spine1"], _ROW["spine2"], _ROW["spine3"]):
        bp[:, row] = _rotvec(_ry(-0.5 * beta) @ _rx(lean / 3.0))
    bp[:, _ROW["neck"], 0] = -0.5 * (lean + tilt)
    bp[:, _ROW["head"], 0] = -0.3 * (lean + tilt)

    # legs: analytic two-bone IK (hip ball joint, knee hinge about x) and the ankle that holds the foot
    thigh = np.zeros((n, 2))
    for k, (hip, _knee, _ankle) in enumerate(legs):
        u1, u2, A, B, C, _ = reach[k]
        Ph = pel + rest[0] + G0 @ (rest[hip] - rest[0])
        wv = np.einsum("nji,nj->ni", G0, targets[:, k] - Ph)                              # pelvis frame
        d = np.linalg.norm(wv, axis=1)
        D = 0.5 * (d ** 2 - u1 @ u1 - u2 @ u2) - A
        rho = np.hypot(B, C)
        q = np.arctan2(C, B) + np.arccos(np.clip(D / rho, -1.0, 1.0))
        Rk = _rx(q)
        vv = u1 + Rk @ u2
        vh = vv / np.linalg.norm(vv, axis=1, keepdims=True)
        w = wv / d[:, None]
        fwd = np.einsum("nji,nj->ni", G0, G_foot[:, k, :, 2])                             # foot forward, pelvis frame
        r1 = fwd - (fwd * w).sum(1, keepdims=True) * w
        r1 /= np.linalg.norm(r1, axis=1, keepdims=True)
        ez = np.array([0.0, 0.0, 1.0])
        r0 = ez - vh[:, 2:3] * vh
        r0 /= np.linalg.norm(r0, axis=1, keepdims=True)
        Fa = np.stack([vh, r0, np.cross(vh, r0)], axis=2)
        Fb = np.stack([w, r1, np.cross(w, r1)], axis=2)
        Rh = Fb @ np.swapaxes(Fa, 1, 2)
        G_knee = G0 @ Rh @ Rk
        Ra = np.swapaxes(G_knee, 1, 2) @ G_foot[:, k]
        bp[:, _ROW["hip"][k]] = _rotvec(Rh)
        bp[:, _ROW["knee"][k]] = _rotvec(Rk)
        bp[:, _ROW["ankle"][k]] = _rotvec(Ra)
        tv = Rh @ u1
        thigh[:, k] = np.arctan2(tv[:, 2], -tv[:, 1])                                     # + = thigh forward

    # arms: each swings against the opposite thigh, elbows bent and bending more as the arm comes forward
    gain = 0.9 + 0.05 * v
    for k in (0, 1):
        opp = thigh[:, 1 - k] - thigh[:, 1 - k].mean()
        sh = -gain * opp
        out = 0.15 if k == 0 else -0.15
        bp[:, _ROW["shoulder"][k]] = _rotvec(_rz(np.full(n, out)) @ _rx(sh))
        bp[:, _ROW["elbow"][k], 0] = -(1.25 + 0.05 * v) - 0.3 * np.maximum(0.0, -sh)

    sl = slice(pad, pad + T)
    return bp[sl], _rotvec(G0[sl]), transl[sl], stance[sl], v[sl], targets[sl]


# ---- cameras ----------------------------------------------------------------------------------

def _look_at(eye, target):
    zc = target - eye
    zc = zc / np.linalg.norm(zc, axis=-1, keepdims=True)
    xc = np.cross(zc, np.array([0.0, 0.0, 1.0]))
    xc = xc / np.linalg.norm(xc, axis=-1, keepdims=True)
    yc = np.cross(zc, xc)
    R = np.stack([xc, yc, zc], axis=-2)
    return R, -np.einsum("...ij,...j->...i", R, eye)


def _cameras(rng, pelvis, all_points, stature_m):
    # stature_m: sole to crown; a player is 120-155 px of it at the start (before the fit-in-frame shrink)
    """Two panning, slowly zooming broadcast cameras following the players' centroid."""
    T = pelvis.shape[1]
    cen = pelvis[..., :2].mean(0)                                                       # [T, 2]
    lag = 4
    follow = np.concatenate([np.repeat(cen[:1], lag, 0), cen[:-lag]], 0) if T > lag else cen
    follow = gaussian_filter1d(follow, 8.0, axis=0, mode="nearest")
    aim = np.concatenate([follow, np.ones((T, 1))], 1)                                  # [T, 3]
    c0 = cen.mean(0)
    eyes = [np.array([c0[0] + rng.uniform(-6, 6), c0[1] - rng.uniform(40, 55), rng.uniform(15, 25)]),
            np.array([c0[0] + rng.uniform(55, 75), c0[1] + rng.uniform(-5, 5), rng.uniform(10, 18)])]
    Ks, Rs, ts = [], [], []
    for eye in eyes:
        R, t = _look_at(np.broadcast_to(eye, aim.shape), aim)
        dist = np.linalg.norm(aim - eye, axis=1)
        f0 = rng.uniform(120, 155) * dist.mean() / stature_m
        f = f0 * (1.0 + rng.uniform(-0.04, 0.04) * _smoothstep(np.arange(T) / max(T - 1, 1)))
        # keep every body point inside 92 % of the frame (a broadcast operator frames the action)
        K = np.zeros((T, 3, 3))
        K[:, 0, 0] = K[:, 1, 1] = f
        K[:, 0, 2], K[:, 1, 2], K[:, 2, 2] = WIDTH / 2, HEIGHT / 2, 1.0
        X = np.swapaxes(all_points, 0, 1).reshape(T, -1, 3)
        uv, z = project(K, R, t, X)
        if (z <= 0).any():
            raise RuntimeError("a body point is behind a camera")
        du = np.abs(uv[..., 0] - WIDTH / 2).max()
        dv = np.abs(uv[..., 1] - HEIGHT / 2).max()
        shrink = min(1.0, 0.92 * (WIDTH / 2) / du, 0.92 * (HEIGHT / 2) / dv)
        K[:, 0, 0] *= shrink
        K[:, 1, 1] *= shrink
        Ks.append(K)
        Rs.append(R)
        ts.append(t)
    return np.stack(Ks, 1), np.stack(Rs, 1), np.stack(ts, 1)


# ---- keypoints and contacts -------------------------------------------------------------------

def _keypoints(rng, P_joints, G_joints, feet, stature, K, R, t, *, noise_px, outlier_frac, dropout,
               swap_rate, miss_rate, occl_runs):
    """Noisy keypoints of all players in both views, in SMPL-X body order, and the foot keypoints."""
    Pn, T = P_joints.shape[:2]
    V = K.shape[1]
    # the points a detector reports: COCO hips 4 cm below and 3 cm outside SMPL-X's hip joints,
    # the head from the face (a little forward of and above the head joint)
    pts = P_joints.copy()
    for j, sign in ((1, 1.0), (2, -1.0)):
        off = np.array([0.03 * sign, -0.04, 0.0])
        pts[:, :, j] = P_joints[:, :, j] + np.einsum("ptij,pj->pti", G_joints[:, :, 0], stature[:, None] * off)
    pts[:, :, 15] = P_joints[:, :, 15] + np.einsum("ptij,pj->pti", G_joints[:, :, 15],
                                                    stature[:, None] * np.array([0.0, 0.02, 0.08]))
    direct = np.array(COCO_LIMBS + (15,))
    uv = np.zeros((Pn, T, V, NUM_BODY_JOINTS, 2))
    conf = np.zeros((Pn, T, V, NUM_BODY_JOINTS))
    X = np.broadcast_to(pts[:, :, None, direct], (Pn, T, V, len(direct), 3))
    uv_d, _ = project(K[None], R[None], t[None], X)
    XF = np.broadcast_to(feet[:, :, None], (Pn, T, V, 6, 3))
    uv_f, _ = project(K[None], R[None], t[None], XF)

    def corrupt(u, mean_conf):
        u = u + rng.normal(0.0, noise_px, u.shape)
        c = np.clip(rng.normal(mean_conf, 0.08, u.shape[:-1]), 0.5, 0.95)
        out = rng.random(c.shape) < outlier_frac
        ang = rng.uniform(0, 2 * np.pi, c.shape)
        mag = rng.uniform(15.0, 60.0, c.shape)
        u = u + (out * mag)[..., None] * np.stack([np.cos(ang), np.sin(ang)], -1)
        low = out & (rng.random(c.shape) < 0.5)                       # half the outliers look unsure
        c = np.where(low, rng.uniform(0.2, 0.55, c.shape), c)
        c = np.where(rng.random(c.shape) < dropout, 0.0, c)
        return u, c

    mean_d = np.array([_CONF_MEAN[j] for j in direct])
    uv_d, c_d = corrupt(uv_d, mean_d)
    uv_f, c_f = corrupt(uv_f, _FEET_CONF_MEAN)
    uv[:, :, :, direct] = uv_d
    conf[:, :, :, direct] = c_d

    # left/right label swaps of a whole limb pair in one view, 1-4 frames at a time
    n_swaps = rng.poisson(swap_rate * Pn * T * V)
    for _ in range(n_swaps):
        p, v = rng.integers(Pn), rng.integers(V)
        a = rng.integers(T)
        b = min(T, a + rng.integers(1, 5))
        pairs = LEG_SWAP if rng.random() < 0.5 else ARM_SWAP
        for i, j in pairs:
            uv[p, a:b, v, [i, j]] = uv[p, a:b, v, [j, i]]
            conf[p, a:b, v, [i, j]] = conf[p, a:b, v, [j, i]]
        if pairs is LEG_SWAP:
            uv_f[p, a:b, v] = uv_f[p, a:b, v][:, [3, 4, 5, 0, 1, 2]]
            c_f[p, a:b, v] = c_f[p, a:b, v][:, [3, 4, 5, 0, 1, 2]]

    # missed detections (a whole player in one view) and occlusion runs (one view loses the legs)
    miss = rng.random((Pn, T, V)) < miss_rate
    conf[miss] = 0.0
    c_f[miss] = 0.0
    for _ in range(occl_runs):
        p, v = rng.integers(Pn), rng.integers(V)
        a = rng.integers(0, max(1, T - 5))
        b = min(T, a + rng.integers(5, 16))
        conf[p, a:b, v, list(LEG_KP)] = 0.0
        c_f[p, a:b, v] = 0.0

    # coco_to_body: pelvis from the hips, neck from the shoulders, the 0.3 gate
    conf = np.where(conf >= MIN_CONF, conf, 0.0)
    c_f = np.where(c_f >= MIN_CONF, c_f, 0.0)
    for dst, (i, j) in ((0, (1, 2)), (12, (16, 17))):
        both = (conf[..., i] > 0) & (conf[..., j] > 0)
        uv[..., dst, :] = np.where(both[..., None], 0.5 * (uv[..., i, :] + uv[..., j, :]), 0.0)
        conf[..., dst] = np.where(both, np.minimum(conf[..., i], conf[..., j]), 0.0)
    uv = np.where(conf[..., None] > 0, uv, 0.0)
    uv_f = np.where(c_f[..., None] > 0, uv_f, 0.0)
    return uv, conf, uv_f, c_f


def _p_contact(rng, stance, wrong_rate=0.03):
    """05w-like contact probability: the true stance delayed 0-3 frames at each transition, smoothed,
    0.8-0.95 planted and 0.05-0.2 in the air, with a few wrong frames."""
    Pn, T, _ = stance.shape
    out = np.zeros((Pn, T, 2))
    for p in range(Pn):
        for k in range(2):
            s = stance[p, :, k].astype(float)
            d = s.copy()
            edges = np.flatnonzero(np.diff(s) != 0) + 1
            for e in edges:
                nxt = edges[edges > e]
                room = (nxt[0] if len(nxt) else T) - e - 1
                lag = min(int(rng.integers(0, 4)), max(room, 0))
                d[e:e + lag] = s[e - 1]
            d = np.convolve(np.pad(d, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
            hi = rng.uniform(0.8, 0.95, T)
            lo = rng.uniform(0.05, 0.2, T)
            pc = lo + d * (hi - lo)
            flip = rng.random(T) < wrong_rate
            out[p, :, k] = np.where(flip, 1.0 - pc, pc)
    return out


# ---- the play ---------------------------------------------------------------------------------

def make_synthetic_play(seed: int = 0, n_players: int = 3, T: int = 96, *, noise_px: float = 3.0,
                        outlier_frac: float = 0.03, dropout: float = 0.1, swap_rate: float = 0.004,
                        miss_rate: float = 0.02, occlusion_runs: int | None = None,
                        contact_wrong: float = 0.03, cut_prob: float = 0.6) -> SyntheticPlay:
    """A seeded synthetic play (see the module docstring). ``swap_rate`` is the expected number of
    left/right swap events per player, view and frame; ``occlusion_runs`` defaults to one per player;
    ``miss_rate`` is the chance a view misses a player in a frame."""
    if n_players < 1 or T < 8:
        raise ValueError("need at least one player and 8 frames")
    rng = np.random.default_rng(seed)
    kinds = list(rng.permutation(["jog", "sprint"]))
    while len(kinds) < n_players:
        kinds.append(str(rng.choice(["jog", "sprint", "accel"])))
    kinds = tuple(str(k) for k in kinds[:n_players])
    base = 0.0 if rng.random() < 0.5 else np.pi                       # the play's direction along the field
    cuts = rng.random(n_players) < cut_prob
    if not cuts.any():
        cuts[rng.integers(n_players)] = True

    Pn = n_players
    rest = np.zeros((Pn, NUM_BODY_JOINTS, 3))
    foot_rest = np.zeros((Pn, 6, 3))
    stature = np.zeros(Pn)
    bp = np.zeros((Pn, T, 21, 3))
    go = np.zeros((Pn, T, 3))
    tr = np.zeros((Pn, T, 3))
    stance = np.zeros((Pn, T, 2), bool)
    speed = np.zeros((Pn, T))
    cut_frame = np.full(Pn, -1)
    for p in range(Pn):
        stature[p], rest[p], foot_rest[p] = _player_skeleton(rng)
        start = np.array([rng.uniform(-4, 4), rng.uniform(-6, 6)])
        heading0 = base + rng.uniform(-0.9, 0.9)
        cut = None
        if cuts[p]:
            c0 = int(rng.integers(int(0.2 * T), int(0.7 * T)))
            ang = np.deg2rad(rng.uniform(15, 35) if kinds[p] == "sprint" else rng.uniform(30, 70))
            cut = (c0, ang * rng.choice([-1.0, 1.0]))
            cut_frame[p] = c0
        bp[p], go[p], tr[p], stance[p], speed[p], _ = _simulate_player(
            rng, kinds[p], T, start, heading0, cut, stature[p], rest[p])

    G = np.zeros((Pn, T, NUM_BODY_JOINTS, 3, 3))
    joints = np.zeros((Pn, T, NUM_BODY_JOINTS, 3))
    feet = np.zeros((Pn, T, 6, 3))
    for p in range(Pn):
        aa = np.concatenate([go[p][:, None], bp[p]], axis=1)
        G[p], joints[p] = fk_global(rest[p], axis_angle_to_matrix(aa), tr[p])
        feet[p] = foot_points_world(rest[p], foot_rest[p], G[p], joints[p])

    allpts = np.concatenate([joints, feet], axis=2)
    K, R, t = _cameras(rng, joints[:, :, 0], allpts, 1.78 * stature.mean())
    uv, conf, uv_f, c_f = _keypoints(
        rng, joints, G, feet, stature, K, R, t, noise_px=noise_px, outlier_frac=outlier_frac,
        dropout=dropout, swap_rate=swap_rate, miss_rate=miss_rate,
        occl_runs=Pn if occlusion_runs is None else int(occlusion_runs))
    pc = _p_contact(rng, stance, contact_wrong)
    return SyntheticPlay(rest=rest, foot_rest=foot_rest, frames=np.arange(T), body_pose=bp, global_orient=go,
                         transl=tr, joints=joints, feet=feet, stance=stance, K=K, R=R, t=t, uv=uv, conf=conf,
                         uv_feet=uv_f, conf_feet=c_f, p_contact=pc, kinds=kinds, cut_frame=cut_frame,
                         speed=speed)


# ---- the current pipeline ---------------------------------------------------------------------

def _reject_outliers(uv, conf):
    """05n's keypoint_filter.reject_outliers on one player's tracks ``uv [T, V, 22, 2]``: per view and
    COCO joint (the head stands in for the face), then the pelvis and neck lose a rejected hip or
    shoulder, as coco_to_body would build them from the filtered table."""
    from nfl_gsplat.pose.keypoint_filter import outlier_mask

    conf = conf.copy()
    T, V = conf.shape[:2]
    frames = np.arange(T)
    for v in range(V):
        for j in COCO_LIMBS + (15,):
            bad = outlier_mask(frames, uv[:, v, j], conf[:, v, j])
            conf[bad, v, j] = 0.0
        for dst, (i, j) in ((0, (1, 2)), (12, (16, 17))):
            conf[:, v, dst] = np.where((conf[:, v, i] > 0) & (conf[:, v, j] > 0), conf[:, v, dst], 0.0)
    return conf


class _FastForward:
    """pose.forward_kinematics.fk_forward's ``forward(params) -> joints [22, 3]`` computed level by level
    of the kinematic tree (2.5x faster, equal to 1e-15): the baseline's per-frame least squares call it
    ~3,500 times a frame for its finite-difference Jacobians."""

    def __init__(self, rest, parents=SMPLX_BODY_PARENTS):
        self.rest = np.asarray(rest, float)
        self.par = np.asarray(parents)
        depth = np.zeros(len(self.par), int)
        for i in range(1, len(self.par)):
            depth[i] = depth[self.par[i]] + 1
        self.levels = [np.flatnonzero(depth == d) for d in range(1, depth.max() + 1)]
        self.off = (self.rest - self.rest[np.maximum(self.par, 0)])[:, :, None]

    def __call__(self, p):
        n = len(self.par)
        aa = np.empty((n, 3))
        aa[0] = p[63:66]
        aa[1:] = p[:63].reshape(n - 1, 3)
        th = np.sqrt((aa * aa).sum(1))
        small = th < 1e-8
        k = aa / np.where(small, 1.0, th)[:, None]
        c, s = np.cos(th), np.sin(th)
        C = 1.0 - c
        x, y, z = k[:, 0], k[:, 1], k[:, 2]
        R = np.empty((n, 3, 3))
        R[:, 0, 0], R[:, 0, 1], R[:, 0, 2] = c + C * x * x, C * x * y - s * z, C * x * z + s * y
        R[:, 1, 0], R[:, 1, 1], R[:, 1, 2] = C * y * x + s * z, c + C * y * y, C * y * z - s * x
        R[:, 2, 0], R[:, 2, 1], R[:, 2, 2] = C * z * x - s * y, C * z * y + s * x, c + C * z * z
        R[small] = np.eye(3)
        G = np.empty((n, 3, 3))
        P = np.empty((n, 3))
        G[0] = R[0]
        P[0] = self.rest[0] + p[66:69]
        for lv in self.levels:
            pp = self.par[lv]
            Gp = G[pp]
            G[lv] = Gp @ R[lv]
            P[lv] = P[pp] + (Gp @ self.off[lv])[:, :, 0]
        return P


def _refit_player(target, rest, cfg, fast: bool):
    """pose.refit_fused.refit_player (05f), step for step; ``fast`` swaps in :class:`_FastForward`
    for fk_forward (same joints, same optimiser)."""
    from nfl_gsplat.pose.fuse_smplx import _pack_params, fuse_sequence
    from nfl_gsplat.pose.refit_fused import refit_player, rigid_start

    if not fast:
        return refit_player(target, rest, cfg=cfg)
    target = np.asarray(target, float)[:, :NUM_BODY_JOINTS]
    valid = np.isfinite(target).all(-1)
    first = int(np.argmax(valid.sum(1) >= cfg.min_valid_joints))
    go0, tr0 = rigid_start(rest, target[first], valid[first])
    init = _pack_params(np.zeros(cfg.body_pose_dim), go0, tr0)
    res = fuse_sequence(target, valid, init, _FastForward(rest), cfg)
    return (res.body_pose.reshape(-1, 21, 3), res.global_orient, res.transl, res.valid_frames,
            res.residual_rms_m)


def _baseline_player(uv, conf, K, R, t, cams, rest, reject, max_iter, fast):
    """05n then 05f for one player; ``(keep, refit outputs or None, why skipped, tri joints)``."""
    from nfl_gsplat.calibration.cameras_io import CameraTrack
    from nfl_gsplat.errors import PoseFusionError
    from nfl_gsplat.pose.fuse_smplx import SMPLXFitConfig
    from nfl_gsplat.pose.triangulate import TriangulationConfig, triangulate_joints_two_view

    T = uv.shape[0]
    tracks = {cam: CameraTrack(K=K[:, v], R=R[:, v], t=t[:, v], conf=np.ones(T), width=WIDTH, height=HEIGHT)
              for v, cam in enumerate(cams)}
    tri_cfg = TriangulationConfig(reproj_px_max=20.0, conf_min=MIN_CONF)
    # 05f as pipeline_play.sh runs it: --min-valid-joints 6 --min-frame-frac 0.5, the script's defaults
    # for the rest (max_iter 50, temporal_weight 0.3, f_scale 0.1, vposer off)
    fit_cfg = SMPLXFitConfig(vposer_weight=0.0, max_iter=max_iter, min_valid_joints=6,
                             min_frame_validity_frac=0.5, temporal_weight=0.3, f_scale=0.1)
    if reject:
        conf = _reject_outliers(uv, conf)
    obs = {cam: {"uv": uv[:, v], "conf": conf[:, v]} for v, cam in enumerate(cams)}
    res = triangulate_joints_two_view(obs, tracks, tri_cfg)
    keep = np.flatnonzero(res.valid.sum(1) >= 6)
    if len(keep) < 8:
        return keep, None, f"{len(keep)} triangulated frames", res.joints3d
    try:
        out = _refit_player(res.joints3d[keep], rest, fit_cfg, fast)
    except PoseFusionError as exc:
        return keep, None, str(exc), res.joints3d
    return keep, out, "", res.joints3d


_ONE_THREAD = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")


def baseline_fit(play: SyntheticPlay, *, reject: bool = True, max_iter: int = 50, fast: bool = True,
                 workers: int | None = None) -> dict:
    """The current pipeline on the play's keypoints: 05n (outlier rejection, two-view DLT with the
    0.3 confidence and 20 px reprojection gates, >= 6 joints a frame, >= 8 frames a player) then 05f
    as pipeline_play.sh runs it. Returns body_pose [P, T, 21, 3], global_orient [P, T, 3],
    transl [P, T, 3] (NaN where not fitted), valid [P, T], plus joints [P, T, 22, 3] (FK of the fit),
    tri_joints [P, T, 22, 3] (05n's output, NaN where gated), rms_m [P, T], skipped {p: why} and
    seconds.

    The players are fitted in ``workers`` fresh (spawned) processes, default one per player up to the
    CPU count, each with single-threaded BLAS: 05f's per-frame least squares spend most of their time
    in the SVD of a 230 x 69 Jacobian, which a multi-threaded BLAS slows tenfold on a busy machine.
    Spawned workers re-import the caller's main module, so a script that calls this needs the
    ``if __name__ == "__main__":`` guard (pytest needs nothing). ``workers=0`` fits in this process
    instead. ``fast=False`` runs refit_player itself (2.5x slower, same result)."""
    import multiprocessing
    import os
    from concurrent.futures import ProcessPoolExecutor

    t0 = time.perf_counter()
    Pn, T = play.n_players, play.n_frames
    args = [(play.uv[p], play.conf[p], play.K, play.R, play.t, play.cams, play.rest[p], reject, max_iter, fast)
            for p in range(Pn)]
    n_workers = min(Pn, os.cpu_count() or 1) if workers is None else int(workers)
    if n_workers > 0:
        saved = {k: os.environ.get(k) for k in _ONE_THREAD}
        os.environ.update({k: "1" for k in _ONE_THREAD})
        try:
            with ProcessPoolExecutor(max_workers=n_workers, mp_context=multiprocessing.get_context("spawn")) as ex:
                results = list(ex.map(_baseline_player, *zip(*args)))
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    else:
        results = [_baseline_player(*a) for a in args]
    bp = np.full((Pn, T, 21, 3), np.nan)
    go = np.full((Pn, T, 3), np.nan)
    tr = np.full((Pn, T, 3), np.nan)
    valid = np.zeros((Pn, T), bool)
    rms = np.full((Pn, T), np.nan)
    tri = np.full((Pn, T, NUM_BODY_JOINTS, 3), np.nan)
    skipped = {}
    for p, (keep, out, why, tri_p) in enumerate(results):
        tri[p] = tri_p
        if out is None:
            skipped[p] = why
            continue
        b, g, tl, ok, r = out
        idx = keep[ok]
        bp[p, idx], go[p, idx], tr[p, idx] = b[ok], g[ok], tl[ok]
        valid[p, idx] = True
        rms[p, idx] = r[ok]
    joints = joints_from_params(play, bp, go, tr)
    return {"body_pose": bp, "global_orient": go, "transl": tr, "valid": valid, "joints": joints,
            "tri_joints": tri, "rms_m": rms, "skipped": skipped, "seconds": time.perf_counter() - t0}


# ---- metrics ----------------------------------------------------------------------------------

def _mean(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(x.mean()) if x.size else float("nan")


def _skate(points, pair):
    """Mean horizontal slide (m/frame) of ``points [P, T, n, 3]`` between consecutive frames where
    ``pair [P, T-1, n]`` holds."""
    d = np.linalg.norm(np.diff(points[..., :2], axis=1), axis=-1)
    return _mean(d[pair & np.isfinite(d)])


def _jitter(X, joints):
    """Per-joint |second difference| ``[P, T-2, n]`` (m/frame^2), NaN where a frame is missing."""
    S = X[:, :, list(joints)]
    acc = S[:, 2:] - 2 * S[:, 1:-1] + S[:, :-2]
    return np.linalg.norm(acc, axis=-1)


def _reproj(play, X, uv, conf):
    """Confidence-weighted RMS pixel error of ``X [P, T, n, 3]`` against keypoints ``uv [P, T, V, n, 2]``."""
    V = play.K.shape[1]
    Xb = np.broadcast_to(X[:, :, None], X.shape[:2] + (V,) + X.shape[2:])
    pred, z = project(play.K[None], play.R[None], play.t[None], np.nan_to_num(Xb))
    ok = (conf > 0) & (z > 1e-6) & np.isfinite(Xb).all(-1)
    w = np.where(ok, conf, 0.0)
    d2 = np.where(ok, ((pred - uv) ** 2).sum(-1), 0.0)
    return float(np.sqrt((w * d2).sum() / w.sum())) if w.sum() > 0 else float("nan")


def metrics(play: SyntheticPlay, joints_est, feet_est=None) -> dict:
    """Scores of estimated joints ``[P, T, 22, 3]`` (NaN where a frame has no estimate) and optionally
    foot points ``[P, T, 6, 3]`` against the truth:

    - ``mpjpe_m`` (and ``_legs``, ``_arms``, ``_torso``, ``ankle_err_m``): mean joint error, metres;
    - ``skate_cm_per_frame``: mean horizontal ankle slide between consecutive TRUE stance frames
      (``skate_gt_cm_per_frame`` the same on the truth, 0);
    - ``jitter``: mean |second difference| of the joints (m/frame^2), ``jitter_gt`` the truth's on the
      same triples and ``jitter_excess`` the difference (also ``jitter_legs``, ``jitter_arms``);
    - ``min_ankle_z``: lowest estimated ankle, metres;
    - ``reproj_px``: confidence-weighted RMS against every observed keypoint (the COCO hips' and the
      derived pelvis/neck biases included), ``reproj_limbs_px`` over knees, ankles and arms only;
    - ``valid_frac``: share of player-frames with all joints estimated.
    With ``feet_est``: ``feet_err_m``, ``skate_feet_cm_per_frame`` (heel and toes of the planted foot),
    ``min_foot_z`` and ``reproj_feet_px``.
    """
    J = play.joints
    E = np.asarray(joints_est, float)
    if E.shape != J.shape:
        raise ValueError(f"joints_est {E.shape} != {J.shape}")
    err = np.linalg.norm(E - J, axis=-1)                                               # [P, T, 22]
    out = {"mpjpe_m": _mean(err),
           "mpjpe_legs_m": _mean(err[..., list(LEG_JOINTS)]),
           "mpjpe_arms_m": _mean(err[..., list(ARM_JOINTS)]),
           "mpjpe_torso_m": _mean(err[..., list(TORSO_JOINTS)]),
           "ankle_err_m": _mean(err[..., list(ANKLES)]),
           "valid_frac": float(np.isfinite(E).all((-1, -2)).mean())}
    pair = play.stance[:, :-1] & play.stance[:, 1:]                                    # [P, T-1, 2]
    out["skate_cm_per_frame"] = 100.0 * _skate(E[:, :, list(ANKLES)], pair)
    out["skate_gt_cm_per_frame"] = 100.0 * _skate(J[:, :, list(ANKLES)], pair)
    all_j = tuple(range(NUM_BODY_JOINTS))
    je, jg = _jitter(E, all_j), _jitter(J, all_j)
    ok = np.isfinite(je)
    out["jitter"] = _mean(je[ok])
    out["jitter_gt"] = _mean(jg[ok])
    out["jitter_excess"] = out["jitter"] - out["jitter_gt"]
    for name, grp in (("legs", LEG_JOINTS), ("arms", ARM_JOINTS)):
        je_g, jg_g = _jitter(E, grp), _jitter(J, grp)
        okg = np.isfinite(je_g)
        out[f"jitter_{name}"] = _mean(je_g[okg])
        out[f"jitter_{name}_excess"] = out[f"jitter_{name}"] - _mean(jg_g[okg])
    az = E[:, :, list(ANKLES), 2]
    out["min_ankle_z"] = float(np.nanmin(az)) if np.isfinite(az).any() else float("nan")
    out["reproj_px"] = _reproj(play, E, play.uv, play.conf)
    lim = list(LIMB_REPROJ)
    out["reproj_limbs_px"] = _reproj(play, E[:, :, lim], play.uv[..., lim, :], play.conf[..., lim])
    if feet_est is not None:
        F = np.asarray(feet_est, float)
        if F.shape != play.feet.shape:
            raise ValueError(f"feet_est {F.shape} != {play.feet.shape}")
        out["feet_err_m"] = _mean(np.linalg.norm(F - play.feet, axis=-1))
        fpair = np.concatenate([np.repeat(pair[..., k:k + 1], 3, axis=-1) for k in (0, 1)], axis=-1)
        out["skate_feet_cm_per_frame"] = 100.0 * _skate(F, fpair)
        fz = F[..., 2]
        out["min_foot_z"] = float(np.nanmin(fz)) if np.isfinite(fz).any() else float("nan")
        out["reproj_feet_px"] = _reproj(play, F, play.uv_feet, play.conf_feet)
    return out
