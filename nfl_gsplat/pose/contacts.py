"""Foot contacts from the film: per player, per frame, the probability that each foot is planted.

WHY. The render's legs are synthetic where it matters (render/gait.py, render/foot_lock.py) because
"no fit to [the ankle keypoints] can plant a foot". The foot lock's rhythm mode finds a stance from
the FITTED hip's flexion maxima, which is the fit judging itself; nothing in the pipeline asks the
film whether a foot is on the turf. A leg refit with a foot-skate term (pose/leg_refit.py, F09)
needs that answer as an input, and analysis wants it as data (steps, cadence, ground contact time).

WHAT. Three observations per foot and frame, each optional:

  ray speed      each camera's ankle keypoint (COCO 15 / 16) carried along its ray to the plane
                 z = ``ankle_z_m`` (the same construction as render.play_timeline.ankle_ground, but
                 per foot instead of the mean of the two), differenced over +-``half_window`` frames.
                 Working in WORLD metres takes the broadcast camera's pan out of the image speed. A
                 planted foot's point stands still up to keypoint noise; a swinging foot's moves at
                 about twice the body's speed, and its lifted ankle's ray point moves even faster.
  body speed     the reference the swing speed scales with: the pelvis path if given (the
                 timeline's ground positions), else the per-frame median of the ankle ray points.
  height         the triangulated ankle's height (05n's poses_tri, SMPL-X joints 7 / 8) where both
                 cameras saw it: a planted ankle sits at ``ankle_z_m``.

Each observation's log-likelihood under "contact" and "swing" is mixed with a small uniform outlier
term (the ankle keypoints jump 0.2-15 px on a sprinter; one spike must not decide a state) and
weighted by the keypoint's confidence. The two states form a hidden Markov model with minimum
durations (a chain of ``min_contact`` / ``min_swing`` sub-states before the self-loop), so a contact
lasts at least a few frames and the state does not flicker on noisy speeds. Forward-backward gives
``p_contact``; Viterbi gives the state sequence.

References: explicit-duration HMMs (Yu, "Hidden semi-Markov models", Artificial Intelligence
174(2), 2010, https://doi.org/10.1016/j.artint.2009.11.011); contact as a per-frame probability
used to stop the foot (WHAM, Shin et al. CVPR 2024, https://arxiv.org/abs/2312.07531; Rempe et al.
ECCV 2020, https://arxiv.org/abs/2007.11678); footskate cleanup from contact labels (Kovar,
Schreiner and Gleicher, SCA 2002, https://research.cs.wisc.edu/graphics/Gallery/kovar.vol/Cleanup).

Pure numpy and pandas; the camera track only has to expose ``K``, ``R``, ``t`` and ``conf`` arrays
indexed by frame (calibration.cameras_io.CameraTrack does).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

COCO_ANKLE = {"L": 15, "R": 16}
FEET = ("L", "R")
SMPLX_ANKLE = {"L": 7, "R": 8}


@dataclass(frozen=True)
class ContactConfig:
    fps: float = 59.94
    ankle_z_m: float = 0.08          # the ankle joint above the sole (pose.fit_mono2d.ANKLE_ABOVE_SOLE_M)
    min_conf: float = 0.3            # keypoints under this are no evidence
    half_window: int = 2             # speed = displacement over +-this many frames / (2 * this)
    noise_m: float = 0.03            # spread of a planted ankle's ray-point speed (m per frame)
    swing_min_m: float = 0.035       # a swinging foot's speed when the body hardly moves (m per frame)
    swing_ratio: float = 2.0         # a swinging foot moves at about this times the body's speed
    swing_rel_sd: float = 0.5        # the swing speed's spread as a share of its mean
    height_sd_m: float = 0.05        # a planted ankle's triangulated height spread
    swing_height_m: float = 0.15     # a swinging ankle's mean height above ankle_z_m, and its spread
    outlier: float = 0.05            # share of each observation drawn from the uniform outlier term
    max_speed_m: float = 1.0         # the outlier term's range (m per frame)
    max_height_m: float = 1.0
    min_contact: int = 3             # frames a contact lasts at least (0.05 s at 60 fps)
    min_swing: int = 4               # frames a swing lasts at least
    mean_contact: float = 14.0       # mean contact duration, frames (a jog's ~0.23 s at 60 fps)
    mean_swing: float = 16.0         # mean swing duration, frames
    p_contact0: float = 0.5          # prior on the first frame


# --------------------------------------------------------------------------------------------- observations

def ray_plane_points(uv, K, R, t, z: float) -> np.ndarray:
    """World ``[N, 2]`` (x, y) where the rays through pixels ``uv [N, 2]`` of camera (K, R, t) meet the
    plane ``z``; NaN where a ray is parallel to the plane or meets it behind the camera."""
    uv = np.asarray(uv, float).reshape(-1, 2)
    C = -np.asarray(R, float).T @ np.asarray(t, float)
    d = (np.asarray(R, float).T @ (np.linalg.inv(np.asarray(K, float)) @ np.c_[uv, np.ones(len(uv))].T)).T
    out = np.full((len(uv), 2), np.nan)
    ok = np.abs(d[:, 2]) > 1e-9
    s = np.full(len(uv), np.nan)
    s[ok] = (z - C[2]) / d[ok, 2]
    ok &= s > 0
    out[ok] = C[None, :2] + s[ok, None] * d[ok, :2]
    return out


def ankle_plane_tracks(kdf: pd.DataFrame, tracks, *, cfg: ContactConfig = ContactConfig(),
                       frame_shift: dict | None = None) -> pd.DataFrame:
    """Per foot: ``DataFrame[pid, frame, cam, foot, x, y, conf]``. ``kdf`` is 05m's keypoint table
    (cam, global_player_id, joint, frame, x, y, conf) in each camera's own clip frames; the camera pose
    is that clip frame's. ``frame_shift`` ``{cam: n}`` moves a camera's output frames by ``-n`` onto the
    timeline (the endzone clip's offset from clip_offset.json: its clip frame ``fe`` is timeline frame
    ``fe - offset``). Camera frames outside the track, or with ``conf <= 0``, are dropped, never clamped."""
    k = kdf[kdf["joint"].isin(list(COCO_ANKLE.values())) & (kdf["conf"] >= cfg.min_conf)]
    foot_of = {v: s for s, v in COCO_ANKLE.items()}
    parts = []
    for (cam, f), g in k.groupby(["cam", "frame"], sort=False):
        cam, f = str(cam), int(f)
        if cam not in tracks:
            continue
        tr = tracks[cam]
        if f < 0 or f >= len(tr.conf) or tr.conf[f] <= 0:
            continue
        xy = ray_plane_points(g[["x", "y"]].to_numpy(float), tr.K[f], tr.R[f], tr.t[f], cfg.ankle_z_m)
        parts.append(pd.DataFrame({
            "pid": g["global_player_id"].to_numpy(int),
            "frame": f - int((frame_shift or {}).get(cam, 0)),
            "cam": cam,
            "foot": [foot_of[int(j)] for j in g["joint"].to_numpy(int)],
            "x": xy[:, 0], "y": xy[:, 1],
            "conf": g["conf"].to_numpy(float),
        }))
    cols = ["pid", "frame", "cam", "foot", "x", "y", "conf"]
    if not parts:
        return pd.DataFrame(columns=cols)
    out = pd.concat(parts, ignore_index=True)
    out = out[np.isfinite(out["x"]) & np.isfinite(out["y"])]
    return out.sort_values(["pid", "cam", "foot", "frame"]).reset_index(drop=True)[cols]


def track_speed(frames, xy, *, half_window: int) -> np.ndarray:
    """Speed (m per frame) of a point track at each of its frames: the displacement between the
    observations ``half_window`` frames before and after over the frames between; nearer pairs stand
    in where the far ones are missing, and a frame with no neighbour on one side gets NaN."""
    f = np.asarray(frames, int)
    xy = np.asarray(xy, float)
    pos = {int(fr): i for i, fr in enumerate(f)}
    v = np.full(len(f), np.nan)
    for i, fr in enumerate(f):
        for k in range(int(half_window), 0, -1):
            a, b = pos.get(int(fr) - k), pos.get(int(fr) + k)
            if a is not None and b is not None:
                v[i] = float(np.linalg.norm(xy[b] - xy[a])) / (2 * k)
                break
    return v


def body_path_from_plane(plane: pd.DataFrame, *, smooth: int = 2) -> dict:
    """``{pid: {frame: (x, y)}}``: a body path from the ankle ray points alone, for when no pelvis path
    is at hand -- per frame the median over cameras of the mean of both feet (a foot alone where only
    one is seen), then a centred moving average over +-``smooth`` frames. Stance and swing feet average
    to about the body's ground point over a stride, which is all the swing-speed scale needs."""
    out: dict = {}
    if plane is None or not len(plane):
        return out
    per_cam = plane.groupby(["pid", "cam", "frame"])[["x", "y"]].mean().reset_index()
    per_frame = per_cam.groupby(["pid", "frame"])[["x", "y"]].median().reset_index()
    for pid, g in per_frame.groupby("pid"):
        g = g.sort_values("frame")
        fr = g["frame"].to_numpy(int)
        xy = g[["x", "y"]].to_numpy(float)
        sm = xy.copy()
        if smooth > 0 and len(fr) > 1:
            pos = {int(f): i for i, f in enumerate(fr)}
            for i, f in enumerate(fr):
                nb = [pos[int(f) + k] for k in range(-smooth, smooth + 1) if int(f) + k in pos]
                sm[i] = xy[nb].mean(axis=0)
        out[int(pid)] = {int(f): (float(a), float(b)) for f, (a, b) in zip(fr, sm)}
    return out


def body_speed_from_xy(frames, xy, *, half_window: int) -> dict:
    """``{frame: speed}`` (m per frame) from a body path (the pelvis or the ground point)."""
    v = track_speed(frames, xy, half_window=half_window)
    return {int(f): float(s) for f, s in zip(frames, v) if np.isfinite(s)}


# --------------------------------------------------------------------------------------------- likelihoods

def _log_mix(ll, outlier: float, span: float):
    """log((1 - e) exp(ll) + e / span), stable."""
    a = np.log1p(-outlier) + ll
    b = np.full_like(a, np.log(outlier / span))
    m = np.maximum(a, b)
    return m + np.log(np.exp(a - m) + np.exp(b - m))


def speed_loglik(speed, body_speed, cfg: ContactConfig):
    """``(ll_contact, ll_swing)`` of ankle speeds (m per frame) given the body's speed."""
    v = np.asarray(speed, float)
    vb = np.nan_to_num(np.asarray(body_speed, float), nan=0.0)
    sc = cfg.noise_m
    ll_c = np.log(2.0 / (sc * np.sqrt(2 * np.pi))) - 0.5 * (v / sc) ** 2          # half-normal at 0
    mu = np.maximum(cfg.swing_ratio * vb, cfg.swing_min_m)
    ss = cfg.swing_rel_sd * mu + sc
    ll_s = -np.log(ss * np.sqrt(2 * np.pi)) - 0.5 * ((v - mu) / ss) ** 2
    return _log_mix(ll_c, cfg.outlier, cfg.max_speed_m), _log_mix(ll_s, cfg.outlier, cfg.max_speed_m)


def height_loglik(height, cfg: ContactConfig):
    """``(ll_contact, ll_swing)`` of triangulated ankle heights (m)."""
    h = np.asarray(height, float)
    sd = cfg.height_sd_m
    ll_c = -np.log(sd * np.sqrt(2 * np.pi)) - 0.5 * ((h - cfg.ankle_z_m) / sd) ** 2
    # a swinging ankle is mostly well above the turf: a normal centred swing_height_m above a planted
    # one (a half-normal from the turf up put as much density at the turf as the contact model did)
    ss = cfg.swing_height_m
    ll_s = -np.log(ss * np.sqrt(2 * np.pi)) - 0.5 * ((h - cfg.ankle_z_m - ss) / ss) ** 2
    return _log_mix(ll_c, cfg.outlier, cfg.max_height_m), _log_mix(ll_s, cfg.outlier, cfg.max_height_m)


# --------------------------------------------------------------------------------------------- the HMM

def _transitions(cfg: ContactConfig):
    """Log transition matrix over the expanded states: contact sub-states 0..m-1, then swing sub-states
    m..m+n-1. Sub-state i < last steps to i + 1; the last one stays with the probability that gives the
    configured mean duration, else enters the other state's first sub-state."""
    m, n = max(1, int(cfg.min_contact)), max(1, int(cfg.min_swing))
    S = m + n
    A = np.zeros((S, S))
    for first, k, mean in ((0, m, cfg.mean_contact), (m, n, cfg.mean_swing)):
        other = m if first == 0 else 0
        for i in range(k - 1):
            A[first + i, first + i + 1] = 1.0
        extra = max(float(mean) - (k - 1), 1.0 + 1e-6)                 # mean frames spent in the last sub-state
        stay = 1.0 - 1.0 / extra
        A[first + k - 1, first + k - 1] = stay
        A[first + k - 1, other] = 1.0 - stay
    with np.errstate(divide="ignore"):
        return np.log(A), m, n


def hmm_contacts(ll_contact, ll_swing, cfg: ContactConfig = ContactConfig()):
    """``(p_contact [T], contact [T] bool)`` for one foot's consecutive frames from per-frame
    log-likelihoods (0 / 0 = no evidence). Forward-backward for the probability, Viterbi for the states."""
    llc = np.nan_to_num(np.asarray(ll_contact, float), nan=0.0)
    lls = np.nan_to_num(np.asarray(ll_swing, float), nan=0.0)
    T = len(llc)
    if T == 0:
        return np.zeros(0), np.zeros(0, bool)
    logA, m, n = _transitions(cfg)
    S = m + n
    is_c = np.arange(S) < m
    em = np.where(is_c[None, :], llc[:, None], lls[:, None])          # [T, S]
    pi = np.full(S, -np.inf)
    pi[0] = np.log(max(cfg.p_contact0, 1e-12))
    pi[m] = np.log(max(1.0 - cfg.p_contact0, 1e-12))

    def lse(x, axis):
        mx = np.max(x, axis=axis, keepdims=True)
        mx = np.where(np.isfinite(mx), mx, 0.0)
        with np.errstate(divide="ignore"):
            return np.squeeze(mx, axis=axis) + np.log(np.sum(np.exp(x - mx), axis=axis))

    la = np.empty((T, S))
    la[0] = pi + em[0]
    for t in range(1, T):
        la[t] = lse(la[t - 1][:, None] + logA, axis=0) + em[t]
    lb = np.zeros((T, S))
    for t in range(T - 2, -1, -1):
        lb[t] = lse(logA + (em[t + 1] + lb[t + 1])[None, :], axis=1)
    post = la + lb
    post -= lse(post, axis=1)[:, None]
    p_contact = np.exp(post[:, is_c]).sum(axis=1)

    delta = pi + em[0]
    back = np.zeros((T, S), int)
    for t in range(1, T):
        sc = delta[:, None] + logA
        back[t] = np.argmax(sc, axis=0)
        delta = sc[back[t], np.arange(S)] + em[t]
    path = np.empty(T, int)
    path[-1] = int(np.argmax(delta))
    for t in range(T - 1, 0, -1):
        path[t - 1] = back[t, path[t]]
    return np.clip(p_contact, 0.0, 1.0), is_c[path]


# --------------------------------------------------------------------------------------------- per player

def foot_evidence(frames, plane: pd.DataFrame | None, body_speed: dict | None, heights: dict | None,
                  cfg: ContactConfig):
    """``(ll_contact [T], ll_swing [T], n_obs [T])`` for one foot over ``frames`` (consecutive). ``plane``:
    that foot's ankle_plane_tracks rows (any cameras); ``body_speed`` ``{frame: m per frame}``;
    ``heights`` ``{frame: triangulated ankle z}``. Each camera's speed and the height add their
    log-likelihoods, weighted by keypoint confidence (the height by 1)."""
    frames = np.asarray(frames, int)
    T = len(frames)
    idx = {int(f): i for i, f in enumerate(frames)}
    llc, lls, nobs = np.zeros(T), np.zeros(T), np.zeros(T, int)
    vb = np.array([np.nan if body_speed is None else body_speed.get(int(f), np.nan) for f in frames])
    # no body path: speed_loglik reads NaN as 0, so the swing speed falls back to swing_min_m
    if plane is not None and len(plane):
        for _cam, g in plane.groupby("cam", sort=False):
            g = g.sort_values("frame")
            fr = g["frame"].to_numpy(int)
            v = track_speed(fr, g[["x", "y"]].to_numpy(float), half_window=cfg.half_window)
            w = g["conf"].to_numpy(float)
            for f, s, c in zip(fr, v, w):
                i = idx.get(int(f))
                if i is None or not np.isfinite(s):
                    continue
                a, b = speed_loglik(np.array([s]), np.array([vb[i]]), cfg)
                llc[i] += c * a[0]
                lls[i] += c * b[0]
                nobs[i] += 1
    if heights:
        for f, h in heights.items():
            i = idx.get(int(f))
            if i is None or not np.isfinite(h):
                continue
            a, b = height_loglik(np.array([h]), cfg)
            llc[i] += a[0]
            lls[i] += b[0]
            nobs[i] += 1
    # frames with no evidence carry 0 / 0: the HMM bridges them on its transitions
    return llc, lls, nobs


def _runs(frames):
    frames = sorted(int(f) for f in frames)
    if not frames:
        return []
    runs, run = [], [frames[0]]
    for f in frames[1:]:
        if f == run[-1] + 1:
            run.append(f)
        else:
            runs.append(run)
            run = [f]
    runs.append(run)
    return runs


def detect_contacts(plane: pd.DataFrame, *, body_xy: dict | None = None, heights: dict | None = None,
                    frames_of: dict | None = None, cfg: ContactConfig = ContactConfig(),
                    max_gap: int = 6) -> pd.DataFrame:
    """Foot contacts for every player: ``DataFrame[pid, frame, foot, p_contact, contact, n_obs]``.

    ``plane``: ankle_plane_tracks' table. ``body_xy`` ``{pid: {frame: (x, y)}}``, the body path (the
    timeline's ground positions or the fitted pelvis; None = body_path_from_plane); ``heights`` ``{pid: {foot: {frame: z}}}`` from the
    triangulation; ``frames_of`` ``{pid: frames}`` the frames to label (default: every frame with an
    observation, with gaps up to ``max_gap`` filled so the HMM bridges a short occlusion)."""
    rows = []
    if body_xy is None:
        body_xy = body_path_from_plane(plane)
    pids = sorted(set(plane["pid"].astype(int)) | set((frames_of or {}).keys()))
    for pid in pids:
        p_plane = plane[plane["pid"] == pid]
        if frames_of is not None and pid in frames_of:
            want = sorted(int(f) for f in frames_of[pid])
        else:
            seen = sorted(set(p_plane["frame"].astype(int)))
            want = []
            for a, b in zip(seen, seen[1:] + [None]):
                want.append(a)
                if b is not None and 1 < b - a <= max_gap + 1:
                    want.extend(range(a + 1, b))
        bxy = (body_xy or {}).get(pid)
        bspeed = None
        if bxy:
            fs = sorted(bxy)
            bspeed = body_speed_from_xy(fs, np.array([bxy[f] for f in fs], float), half_window=cfg.half_window)
        for run in _runs(want):
            for foot in FEET:
                fp = p_plane[p_plane["foot"] == foot]
                hts = ((heights or {}).get(pid, {}) or {}).get(foot)
                llc, lls, nobs = foot_evidence(run, fp, bspeed, hts, cfg)
                p, state = hmm_contacts(llc, lls, cfg)
                rows.append(pd.DataFrame({"pid": pid, "frame": run, "foot": foot, "p_contact": p,
                                          "contact": state, "n_obs": nobs}))
    cols = ["pid", "frame", "foot", "p_contact", "contact", "n_obs"]
    if not rows:
        return pd.DataFrame(columns=cols)
    return pd.concat(rows, ignore_index=True)[cols]


def contact_segments(frames, contact) -> list[tuple[int, int]]:
    """``[(first, last)]`` frames of each run of ``contact`` True over consecutive ``frames``."""
    out, start = [], None
    frames = list(frames)
    for i, (f, c) in enumerate(zip(frames, contact)):
        if c and start is None:
            start = f
        if start is not None and (not c or i == len(frames) - 1 or frames[i + 1] != f + 1):
            out.append((start, f if c else frames[i - 1]))
            start = None
    return out


def planted_share(contacts: pd.DataFrame, body_speed: dict, *, moving_m: float = 0.06) -> float:
    """Share of moving body-frames (speed over ``moving_m`` per frame) with at least one foot in contact:
    the ruler gait.py's docstring quotes (a runner plants a foot about half the time; the fitted legs
    managed 1 %). ``body_speed`` ``{pid: {frame: m per frame}}``."""
    planted = contacts[contacts["contact"]].groupby(["pid", "frame"]).size()
    moving = [(p, f) for p, sp in body_speed.items() for f, v in sp.items() if v > moving_m]
    if not moving:
        return float("nan")
    hit = sum(1 for k in moving if k in planted.index)
    return hit / len(moving)
