"""The frame offset between the two clips, from the players who MOVE.

WHY. The sideline and endzone clips are cut independently (NFL Pro); play 1's
were 15 frames apart (0.25 s). The triangulator's search (05n) scored the
median reprojection over every player, and most players stand still around
the snap: a standing player's rays meet at any offset, so that ruler was
flat-to-monotone across its range and settled on the edge (+3 with the old
endzone camera, -10 with the refined one). A runner at 8 m/s moves 0.13 m a
frame: fifteen frames put him 2 m from himself in the other camera, which is
exactly where every two-view fit of play 1's runner went.

WHAT. For every (frame, player) whose sideline box-bottom ground speed is at
least ``speed_min``, the two cameras' rays through the same hip and shoulder
keypoints (endzone at frame + offset) and their miss distance in metres; the
offset with the smallest median miss over those pairs wins, and the curve
must have a minimum inside the range (a monotone curve is not an offset: it
is a camera bias, and the caller refuses).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from nfl_gsplat.errors import CalibrationError, SetupError
from nfl_gsplat.utils.geometry import undistort_uv
from nfl_gsplat.utils.io import atomic_write_text

JOINTS = (5, 6, 11, 12)          # COCO shoulders and hips: on the torso, seen from both sides
SPEED_MIN_MPS: float = 3.0
MIN_CONF: float = 0.5
SMOOTH_HALF: int = 4
BOX_MARGIN_FRAC: float = 0.078


def _rays(K, R, t, uv, dist=None):
    """Ray centres and unit directions for recorded pixels ``uv`` [N, 2]; K, R, t one camera or one per row.

    ``dist`` is the frame's ``(k1, k2)`` (one camera) or ``[N, 2]`` per row (``None``: pinhole): the
    pixels are undistorted first."""
    K, R, t = np.asarray(K, float), np.asarray(R, float), np.asarray(t, float)
    uv = np.asarray(uv, float)
    if dist is not None:
        if K.ndim == 2:
            uv = undistort_uv(uv, K, dist)
        else:                                                   # per row: undistort each distinct (K, k1, k2) once
            dist = np.asarray(dist, float).reshape(len(uv), 2)
            uv = uv.copy()
            key = np.c_[K.reshape(len(uv), 9), dist]
            _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
            inv = np.asarray(inv).reshape(-1)
            for g, i0 in enumerate(first):
                sel = inv == g
                uv[sel] = undistort_uv(uv[sel], K[i0], dist[i0])
    uv1 = np.c_[uv, np.ones(len(uv))]
    if K.ndim == 2:
        C = -R.T @ t
        d = (R.T @ np.linalg.solve(K, uv1.T)).T
    else:                                                       # [N, 3, 3] per row
        C = -np.einsum("nji,nj->ni", R, t)
        d = np.einsum("nji,nj->ni", R, np.linalg.solve(K, uv1[..., None])[..., 0])
    return C, d / np.linalg.norm(d, axis=1, keepdims=True)


def _miss(C1, d1, C2, d2):
    """Closest distance between ray pairs; C1/C2 one centre [3] or one per row [N, 3]."""
    C1, C2 = np.broadcast_to(C1, d1.shape), np.broadcast_to(C2, d2.shape)
    w = C1 - C2
    a = np.einsum("ij,ij->i", d1, d1)
    b = np.einsum("ij,ij->i", d1, d2)
    c = np.einsum("ij,ij->i", d2, d2)
    d = np.einsum("ij,ij->i", d1, w)
    e = np.einsum("ij,ij->i", d2, w)
    den = a * c - b * b
    s = (b * e - c * d) / den
    tt = (a * e - b * d) / den
    return np.linalg.norm((C1 + s[:, None] * d1) - (C2 + tt[:, None] * d2), axis=1)


def _dist_rows(track, frames: np.ndarray):
    """``[N, 2]`` (k1, k2) of ``track`` at ``frames``, or None for a pinhole track (the pixels are used as recorded)."""
    if not getattr(track, "has_distortion", False):
        return None
    return np.asarray(track.dist, float)[np.asarray(frames, np.int64)]


def _frames_ok(track, frames: np.ndarray) -> np.ndarray:
    """Frames inside the track with a solved camera (conf > 0)."""
    frames = np.asarray(frames, np.int64)
    ok = (frames >= 0) & (frames < len(track.conf))
    ok[ok] = np.asarray(track.conf)[frames[ok]] > 0
    return ok


def _ground_points(track, frames: np.ndarray, uv: np.ndarray) -> np.ndarray:
    """[N, 2] ground (z=0) points of pixels ``uv`` at ``frames``; NaN where the frame is unsolved or
    out of range, or where the ray misses the field (parallel, or the field behind the camera --
    the cases pose.place_on_field.ground_point refuses)."""
    out = np.full((len(frames), 2), np.nan)
    ok = _frames_ok(track, frames)
    if not ok.any():
        return out
    f = np.asarray(frames, np.int64)[ok]
    C, d = _rays(np.asarray(track.K, float)[f], np.asarray(track.R, float)[f], np.asarray(track.t, float)[f],
                 np.asarray(uv, float)[ok], _dist_rows(track, f))
    with np.errstate(divide="ignore", invalid="ignore"):
        s = -C[:, 2] / d[:, 2]
    hit = (np.abs(d[:, 2]) >= 1e-9) & (s > 0)
    xy = C[:, :2] + s[:, None] * d[:, :2]
    xy[~hit] = np.nan
    out[ok] = xy
    return out


def ground_speeds(tracks_df: pd.DataFrame, track, *, fps: float, cam: str = "sideline",
                  speed_min: float = SPEED_MIN_MPS, margin_frac: float = BOX_MARGIN_FRAC,
                  id_col: str = "global_player_id"):
    """``{(frame, id)}`` of the camera's players moving at least ``speed_min`` (box-bottom ground
    speed over +-SMOOTH_HALF of the player's own rows).

    Keyed by ``id_col``, the same id the keypoints carry, so the set lines up with miss_by_offset
    (it was keyed by ``track_id``, which later stages stop keeping equal to the global id: 08s, 08t,
    08u and tracking.fold rewrite ``global_player_id`` only). A (frame, id) that appears twice (two
    boxes given one id) is left out rather than read as a jump."""
    if id_col not in tracks_df.columns:
        raise CalibrationError(f"tracks have no '{id_col}' column; the moving set must use the keypoints' id")
    side = tracks_df[(tracks_df["cam"] == cam) & (tracks_df[id_col] >= 0)]
    dup = side.duplicated(["frame", id_col], keep=False)
    if dup.any():
        _log().warning("ground_speeds: %d %s rows share a (frame, %s) and are left out", int(dup.sum()), cam, id_col)
        side = side[~dup]
    side = side.sort_values([id_col, "frame"], kind="mergesort")
    if side.empty:
        return set()
    fr = side["frame"].to_numpy(np.int64)
    ids = side[id_col].to_numpy(np.int64)
    x1, x2 = side["bbox_x1"].to_numpy(float), side["bbox_x2"].to_numpy(float)
    y1, y2 = side["bbox_y1"].to_numpy(float), side["bbox_y2"].to_numpy(float)
    uv = np.c_[0.5 * (x1 + x2), y2 - margin_frac * (y2 - y1)]
    xy = _ground_points(track, fr, uv)

    k = SMOOTH_HALF
    g = side.groupby(id_col, sort=False)
    n = g["frame"].transform("size").to_numpy()
    pos = g.cumcount().to_numpy()
    i = np.flatnonzero((n >= 2 * k + 4) & (pos >= k) & (pos < n - k))
    if not len(i):
        return set()
    a, b = xy[i + k], xy[i - k]                                 # same id: rows are sorted by id then frame
    ok = np.isfinite(a).all(1) & np.isfinite(b).all(1)
    dt = np.maximum(fr[i + k] - fr[i - k], 1)
    v = np.linalg.norm(a - b, axis=1) / dt * fps
    sel = i[ok & (v >= speed_min)]
    return set(zip(fr[sel].tolist(), ids[sel].tolist()))


def miss_by_offset(keypoints: pd.DataFrame, track_a, track_b, moving, offsets, *, cam_a="sideline",
                   cam_b="endzone", min_conf: float = MIN_CONF):
    """``{offset: (median miss m, n pairs)}`` over the moving (frame, id) pairs.

    Each camera's rays are built once; an offset is one join of the two cameras' rows on
    (frame + offset, id, joint). A (frame, id) counts only with 2+ joints confident in both views and
    a solved camera (conf > 0) on both sides."""
    k = keypoints[(keypoints["conf"] >= min_conf) & keypoints["joint"].isin(JOINTS)]
    cols = ["frame", "global_player_id", "joint"]
    A = k[k["cam"] == cam_a][cols + ["x", "y"]]
    B = k[k["cam"] == cam_b][cols + ["x", "y"]]
    for name, df in ((cam_a, A), (cam_b, B)):
        if df.duplicated(cols).any():
            raise CalibrationError(f"keypoints: the {name} view has a (frame, id, joint) twice; rerun 05m")
    mv = pd.DataFrame(sorted(moving), columns=["frame", "global_player_id"]).astype(np.int64)
    A = A.astype({"frame": np.int64, "global_player_id": np.int64}).merge(mv, on=["frame", "global_player_id"])
    A = A[_frames_ok(track_a, A["frame"].to_numpy())]
    B = B.astype({"frame": np.int64, "global_player_id": np.int64})
    B = B[_frames_ok(track_b, B["frame"].to_numpy())]

    def rays(df, tr):
        f = df["frame"].to_numpy(np.int64)
        return _rays(np.asarray(tr.K, float)[f], np.asarray(tr.R, float)[f], np.asarray(tr.t, float)[f],
                     df[["x", "y"]].to_numpy(float), _dist_rows(tr, f))

    CA, dA = rays(A, track_a)
    CB, dB = rays(B, track_b)
    a_keys = A[cols].assign(ia=np.arange(len(A)))
    b_keys = B[cols].assign(ib=np.arange(len(B)))
    out = {}
    for off in offsets:
        m = a_keys.assign(frame=a_keys["frame"] + int(off)).merge(b_keys, on=cols)
        n_common = m.groupby(["frame", "global_player_id"])["joint"].transform("size").to_numpy()
        m = m[n_common >= 2]
        ia, ib = m["ia"].to_numpy(), m["ib"].to_numpy()
        ms = _miss(CA[ia], dA[ia], CB[ib], dB[ib])
        out[int(off)] = (float(np.median(ms)) if len(ms) else float("nan"), len(ms))
    return out


SUBFRAME_STEP: float = 0.05
N_BOOT: int = 200
SUBFRAME_KERNEL_SD: float = 1.0      # frames; the endzone keypoints are read through this Gaussian
SUBFRAME_KERNEL_R: int = 3           # frames beyond centre +- 1 the read needs: ceil(3 sd)


def _subframe_weights(offset: float, centre: int, sd: float = SUBFRAME_KERNEL_SD,
                      r: int = SUBFRAME_KERNEL_R) -> np.ndarray:
    """[2r + 3] normalised Gaussian weights (sd ``sd`` frames) of the endzone samples at frames
    ``f + centre + d``, d = -1-r .. 1+r, read at endzone time ``f + offset``.

    WHY not a linear read between the two neighbouring frames: that averages two noise draws, so its
    noise variance is ((1-a)^2 + a^2) sigma^2, half as large at a half frame as on a frame, and the
    median miss is lowest at the half frame whatever the true offset (calib-joint J3). A Gaussian
    read of sd 1 frame has a noise gain (sum of squared weights) flat in the fraction to about 1e-4
    (the ripple is exp(-pi^2 sd^2)), and, being symmetric, it does not shift time. An unweighted
    least-squares fit over a fixed window is no cure: its variance grows away from the window's
    middle, which pulls the offset toward whole frames instead."""
    d = centre + np.arange(-1 - r, 2 + r) - float(offset)
    w = np.exp(-0.5 * (d / sd) ** 2)
    return w / w.sum()


def _endzone_pairs(keypoints, track_a, track_b, moving, centre: int, *, cam_a, cam_b, min_conf):
    """The fixed sample set for a sub-frame curve around integer offset ``centre``.

    A (frame f, id, joint) is kept when the sideline has it and the endzone has the same joint at
    every frame f+centre-1-R .. f+centre+1+R (R = SUBFRAME_KERNEL_R, the Gaussian read's reach), all
    with solved cameras, and the (f, id) keeps 2+ such joints. Every fractional offset in [centre-1, centre+1] is then scored on the SAME pairs, so the
    curve moves only with the offset, never with which samples happen to exist."""
    k = keypoints[(keypoints["conf"] >= min_conf) & keypoints["joint"].isin(JOINTS)]
    cols = ["frame", "global_player_id", "joint"]
    A = k[k["cam"] == cam_a][cols + ["x", "y"]].astype({"frame": np.int64, "global_player_id": np.int64})
    B = k[k["cam"] == cam_b][cols + ["x", "y"]].astype({"frame": np.int64, "global_player_id": np.int64})
    for name, df in ((cam_a, A), (cam_b, B)):
        if df.duplicated(cols).any():
            raise CalibrationError(f"keypoints: the {name} view has a (frame, id, joint) twice; rerun 05m")
    mv = pd.DataFrame(sorted(moving), columns=["frame", "global_player_id"]).astype(np.int64)
    A = A.merge(mv, on=["frame", "global_player_id"])
    A = A[_frames_ok(track_a, A["frame"].to_numpy())]
    B = B[_frames_ok(track_b, B["frame"].to_numpy())].set_index(cols)
    m = A.rename(columns={"x": "xa", "y": "ya"})
    for d in range(-1 - SUBFRAME_KERNEL_R, 2 + SUBFRAME_KERNEL_R):
        sh = B.rename(columns={"x": f"x{d:+d}", "y": f"y{d:+d}"})
        m = m.assign(fe=m["frame"] + centre + d).merge(
            sh, left_on=["fe", "global_player_id", "joint"], right_index=True)
    m = m.drop(columns="fe")
    n = m.groupby(["frame", "global_player_id"])["joint"].transform("size").to_numpy()
    return m[n >= 2].reset_index(drop=True)


def _miss_at(pairs, track_a, track_b, offset: float, centre: int):
    """Per-pair miss (m) with the endzone read at sideline frame + ``offset`` (fractional, within
    ``centre`` +- 1): keypoints through the Gaussian read of _subframe_weights, camera by
    track_interp."""
    from nfl_gsplat.calibration.track_interp import interpolate_cameras

    if not centre - 1 <= offset <= centre + 1:
        raise ValueError(f"offset {offset} outside the pair set's range {centre} +- 1")
    f = pairs["frame"].to_numpy(np.int64)
    te = f + float(offset)
    ds = range(-1 - SUBFRAME_KERNEL_R, 2 + SUBFRAME_KERNEL_R)
    w = _subframe_weights(offset, centre)
    uv_b = np.c_[pairs[[f"x{d:+d}" for d in ds]].to_numpy(float) @ w,
                 pairs[[f"y{d:+d}" for d in ds]].to_numpy(float) @ w]
    Kb, Rb, tb = interpolate_cameras(track_b, te)
    CA, dA = _rays(np.asarray(track_a.K, float)[f], np.asarray(track_a.R, float)[f],
                   np.asarray(track_a.t, float)[f], pairs[["xa", "ya"]].to_numpy(float))
    CB, dB = _rays(Kb, Rb, tb, uv_b)
    return _miss(CA, dA, CB, dB)


def refine_offset(keypoints, track_a, track_b, moving, best: int, *, cam_a="sideline", cam_b="endzone",
                  min_conf: float = MIN_CONF, step: float = SUBFRAME_STEP, n_boot: int = N_BOOT,
                  min_pairs: int = 50, seed: int = 0):
    """Sub-frame offset around the integer optimum ``best``.

    Scores offsets best-1 .. best+1 every ``step`` frames on one fixed pair set (see _endzone_pairs),
    taking the median miss, and returns ``(offset, (lo, hi), curve)``: the minimising offset, a 90 %
    interval from a bootstrap over players (a player's frames are correlated, so players are the
    unit), and ``{offset: median miss}``. If the cameras are genlocked the true offset is a whole
    number and the interval should hold it. Raises when the pairs are too few or the minimum sits on
    the edge of the window."""
    pairs = _endzone_pairs(keypoints, track_a, track_b, moving, int(best), cam_a=cam_a, cam_b=cam_b,
                           min_conf=min_conf)
    if len(pairs) < min_pairs:
        raise CalibrationError(f"clip offset: {len(pairs)} moving keypoint pairs see the endzone on all "
                               f"{2 * SUBFRAME_KERNEL_R + 3} frames around {best:+d}; need {min_pairs} "
                               "for a sub-frame offset")
    n_steps = int(round(2.0 / step))
    grid = best - 1.0 + 2.0 * np.arange(n_steps + 1) / n_steps
    miss = np.stack([_miss_at(pairs, track_a, track_b, float(o), int(best)) for o in grid])   # [G, N]
    med = np.median(miss, axis=1)
    i = int(np.argmin(med))
    if i in (0, len(grid) - 1):
        raise CalibrationError(f"clip offset: the sub-frame miss falls to the window's edge ({grid[i]:+.2f}); "
                               "the integer search did not find the minimum")
    pid = pairs["global_player_id"].to_numpy()
    players, inv = np.unique(pid, return_inverse=True)
    rng = np.random.default_rng(seed)
    best_boot = np.empty(n_boot)
    for b in range(n_boot):
        w = np.bincount(rng.integers(0, len(players), len(players)), minlength=len(players))[inv]
        keep = np.repeat(np.arange(len(pid)), w)
        best_boot[b] = grid[int(np.argmin(np.median(miss[:, keep], axis=1)))]
    lo, hi = np.quantile(best_boot, [0.05, 0.95])
    return float(grid[i]), (float(lo), float(hi)), {round(float(o), 4): float(m) for o, m in zip(grid, med)}


def _log():
    from nfl_gsplat.utils.logging import get_logger

    return get_logger(__name__)


def solve_offset(curve: dict, *, min_pairs: int = 50):
    """The offset at the curve's minimum. Raises when the minimum sits on the range's edge
    (no minimum inside: a camera bias, not an offset) or the pairs are too few."""
    offs = sorted(o for o, (m, n) in curve.items() if np.isfinite(m) and n >= min_pairs)
    if len(offs) < 3:
        raise CalibrationError(f"clip offset: only {len(offs)} offsets have {min_pairs}+ moving keypoint pairs")
    best = min(offs, key=lambda o: curve[o][0])
    if best in (offs[0], offs[-1]):
        raise CalibrationError(f"clip offset: the miss keeps falling to the edge of the range ({best:+d}: "
                               f"{curve[best][0]:.3f} m); widen the range or the cameras are biased")
    return best


OFFSET_FILE = "clip_offset.json"


def write_clip_offset(play_dir, offset: int, **extra) -> Path:
    """Write 05o's result: ``{"offset": int, **extra}`` to ``<play_dir>/clip_offset.json``.

    The one writer of the file, so the format is set in one place (load_clip_offset reads it)."""
    if isinstance(offset, bool) or not isinstance(offset, (int, np.integer)):
        raise TypeError(f"clip offset must be a whole number of frames, got {offset!r}")
    path = Path(play_dir) / OFFSET_FILE
    atomic_write_text(path, json.dumps({"offset": int(offset), **extra}, indent=1))
    return path


def load_clip_offset(play_dir) -> int:
    """The endzone clip's frame offset: sideline frame ``f`` sits beside endzone frame ``f + offset``.

    The one reader of ``<play_dir>/clip_offset.json`` (05o writes it). Raises SetupError when the file
    is missing and CalibrationError when it is malformed, instead of a default: a silent 0 or -15 puts
    every endzone observation on the wrong instant, which moves a runner metres along the sideline ray.
    """
    path = Path(play_dir) / OFFSET_FILE
    if not path.exists():
        raise SetupError(
            f"{path} not found: the endzone clip offset is unknown. Run "
            f"`python scripts/05o_clip_offset.py --play-dir {Path(play_dir)}` first (it needs "
            "cameras.npz, tracks.parquet and keypoints_2d.parquet)."
        )
    try:
        doc = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise CalibrationError(f"{path}: not readable JSON ({exc}); rerun scripts/05o_clip_offset.py") from exc
    if not isinstance(doc, dict) or "offset" not in doc:
        raise CalibrationError(f"{path}: no 'offset' key; rerun scripts/05o_clip_offset.py")
    off = doc["offset"]
    if isinstance(off, bool) or not isinstance(off, (int, float)) or not math.isfinite(off) or off != int(off):
        raise CalibrationError(f"{path}: 'offset' must be a whole number of frames, got {off!r}")
    return int(off)


def load_clip_offset_frames(play_dir) -> float:
    """05o's sub-frame offset (``offset_frames``): sideline frame ``f`` sits beside endzone time
    ``f + offset`` with a fractional offset. Raises when 05o has not measured one (an older file, or
    the refinement was refused); the whole-frame ``offset`` is never used in its place."""
    load_clip_offset(play_dir)                              # the file itself must be sound
    path = Path(play_dir) / OFFSET_FILE
    off = json.loads(path.read_text()).get("offset_frames")
    if off is None:
        raise SetupError(f"{path}: no sub-frame offset ('offset_frames'); rerun "
                         f"`python scripts/05o_clip_offset.py --play-dir {Path(play_dir)}` (C13) and read its "
                         "log for why the refinement was refused")
    if isinstance(off, bool) or not isinstance(off, (int, float)) or not math.isfinite(off):
        raise CalibrationError(f"{path}: 'offset_frames' must be a finite number, got {off!r}")
    return float(off)
