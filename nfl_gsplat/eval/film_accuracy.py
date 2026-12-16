"""Accuracy ruler: how far the DRAWN bodies are from the film, in pixels, per camera, player and frame.

WHY. Every other ruler in the repo scores plausibility (census, hops, surges, jitter) or the pose
caches before the render's rules touch them (05t). Neither says whether the video matches the
footage: the gait, the throw / catch / fall poses, the depth snap and the hold-to-end all move
bodies AFTER the fit, and can improve the plausibility scores while moving further from the film.
This ruler scores what 05k actually draws: the 22 world joints 05k exports per body and frame
(``--export-joints``, all rules applied), projected through each frame's solved broadcast camera
and compared with the 2-D keypoints the pose detector found in that camera's film (05m,
``keypoints_2d.parquet``). It is the pass/fail number for every render change (review V05, F03).

WHAT. Per (camera, frame, player): the reprojection error of each COCO body joint that has a
SMPL-X counterpart (shoulders, elbows, wrists, hips, knees, ankles; ``pose.coco.COCO_TO_SMPLX``),
counted only where the detector's confidence is at least ``min_conf``. Rows carry the median,
mean and max error in pixels, the ankle error (the foot-to-turf contact that the gait and the
foot lock rewrite), the drawn body's height in pixels, the median error divided by that height
(scale-free, so a far player and a near one compare), and PCK@0.1, the share of joints within a
tenth of the body height (the PCK convention of the 2-D pose benchmarks, e.g. Andriluka et al.,
CVPR 2014). ``summarise`` gives p50 / p90 by camera, team and for live frames (snap to down), and
coverage: drawn bodies the detector never saw, and detected ids the render never drew.

Caveat, measured nowhere yet: SMPL-X hip JOINTS sit inside the pelvis, COCO hip KEYPOINTS on the
surface a few centimetres out and up. The per-joint signed residuals (``dx_*``, ``dy_*``) are
kept so that a constant per-joint bias shows up as a bias and is not mistaken for noise.

Pure numpy / pandas: it needs neither SMPL-X nor torch, so it runs on the CPU from the export.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from nfl_gsplat.pose.coco import COCO_TO_SMPLX
from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)

N_COCO = 17
MIN_CONF = 0.5
MIN_JOINTS = 4
PCK_FRACTION = 0.1
MIN_DEPTH_M = 0.1
COCO_NAMES = ("nose", "l_eye", "r_eye", "l_ear", "r_ear", "l_shoulder", "r_shoulder", "l_elbow", "r_elbow",
              "l_wrist", "r_wrist", "l_hip", "r_hip", "l_knee", "r_knee", "l_ankle", "r_ankle")
SCORED = tuple(sorted(COCO_TO_SMPLX))                      # COCO indices with a SMPL-X body joint
ANKLES = (15, 16)


@dataclass(frozen=True)
class View:
    """One camera at one frame: ``x_cam = R x_world + t``, pixels ``K x_cam``."""
    K: np.ndarray
    R: np.ndarray
    t: np.ndarray


def project(view: View, X) -> tuple[np.ndarray, np.ndarray]:
    """``(uv [N, 2], depth [N])`` of world points ``X [N, 3]``; uv is NaN behind the camera."""
    X = np.asarray(X, float).reshape(-1, 3)
    Xc = X @ np.asarray(view.R, float).T + np.asarray(view.t, float).reshape(1, 3)
    z = Xc[:, 2]
    p = Xc @ np.asarray(view.K, float).T
    with np.errstate(divide="ignore", invalid="ignore"):
        uv = p[:, :2] / p[:, 2:3]
    uv[z <= MIN_DEPTH_M] = np.nan
    return uv, z


def view_at(track, frame: int) -> View | None:
    """The camera at ``frame`` of a ``CameraTrack``, or None where the frame is out of the clip or unsolved.
    No clamping and no walking back to an earlier solved frame: a ruler must not score against a stale camera."""
    f = int(frame)
    if f < 0 or f >= len(track.conf) or not np.isfinite(track.conf[f]) or track.conf[f] <= 0:
        return None
    return View(np.asarray(track.K[f], float), np.asarray(track.R[f], float), np.asarray(track.t[f], float))


def keypoint_sets(kdf: pd.DataFrame, cam: str) -> dict:
    """``{(camera frame, player id): (xy [17, 2], conf [17])}`` from 05m's long table (columns ``cam, frame,
    global_player_id, joint, x, y, conf``). Where one id has several boxes on a frame (a merged duplicate
    track), the box with the highest summed confidence is kept; a box missing joints keeps them at conf 0."""
    need = {"cam", "frame", "global_player_id", "joint", "x", "y", "conf"}
    missing = need - set(kdf.columns)
    if missing:
        raise ValueError(f"keypoint table lacks columns {sorted(missing)}; expected 05m's keypoints_2d.parquet")
    k = kdf[kdf["cam"] == cam]
    k = k[k["global_player_id"].notna()]
    out: dict = {}
    if k.empty:
        return out
    frame = k["frame"].to_numpy(np.int64)
    pid = k["global_player_id"].to_numpy(np.int64)
    joint = k["joint"].to_numpy(np.int64)
    xy = k[["x", "y"]].to_numpy(float)
    conf = k["conf"].to_numpy(float)
    # a "box" is a run of rows of one (frame, id) in table order; a repeated joint index starts a new box
    order = np.lexsort((np.arange(len(k)), pid, frame))
    best: dict = {}
    cur_key, cur_xy, cur_c, seen = None, None, None, set()

    def flush():
        if cur_key is None:
            return
        prev = best.get(cur_key)
        if prev is None or cur_c.sum() > prev[1].sum():
            best[cur_key] = (cur_xy, cur_c)

    for i in order:
        key = (int(frame[i]), int(pid[i]))
        j = int(joint[i])
        if key != cur_key or j in seen:
            flush()
            cur_key, seen = key, set()
            cur_xy, cur_c = np.full((N_COCO, 2), np.nan), np.zeros(N_COCO)
        if 0 <= j < N_COCO:
            cur_xy[j] = xy[i]
            cur_c[j] = conf[i] if np.isfinite(conf[i]) else 0.0
            seen.add(j)
    flush()
    out.update(best)
    return out


def body_errors(joints, view: View, xy, conf, *, min_conf: float = MIN_CONF):
    """Score one drawn body against one detection in one camera.

    ``joints`` are the body's world joints in SMPL-X order (at least the 22 body joints). Returns
    ``(err [17], resid [17, 2], body_px)``: per COCO joint the pixel distance (NaN where not scored),
    the signed residual drawn minus detected, and the drawn body's projected height in pixels."""
    J = np.asarray(joints, float)
    uv, depth = project(view, J[:22])
    err = np.full(N_COCO, np.nan)
    resid = np.full((N_COCO, 2), np.nan)
    xy = np.asarray(xy, float)
    conf = np.asarray(conf, float)
    for c in SCORED:
        s = COCO_TO_SMPLX[c]
        if conf[c] >= min_conf and np.isfinite(xy[c]).all() and np.isfinite(uv[s]).all():
            resid[c] = uv[s] - xy[c]
            err[c] = float(np.hypot(*resid[c]))
    ok = np.isfinite(uv).all(axis=1)
    body_px = float(np.ptp(uv[ok, 1])) if ok.sum() >= 2 else np.nan
    return err, resid, body_px


def score(bodies: dict, tracks: dict, keypoints: dict, offsets: dict, *, min_conf: float = MIN_CONF,
          min_joints: int = MIN_JOINTS, members: dict | None = None, teams: dict | None = None):
    """Score every drawn body in every camera.

    ``bodies`` ``{timeline frame: {player id: joints [>=22, 3]}}`` (05k's export). ``tracks``
    ``{cam: CameraTrack}``. ``keypoints`` ``{cam: keypoint_sets(...)}``. ``offsets`` ``{cam: camera frame
    minus timeline frame}`` (sideline 0, endzone clip_offset). ``members`` maps a stitched id to the
    detector ids it joined (a body matches a detection of any of them). Returns ``(rows, coverage)``:
    one DataFrame row per scored (cam, frame, player), and per camera the counts of drawn bodies with
    no usable detection and of detected ids not drawn on a frame the camera sees."""
    members = members or {}
    teams = teams or {}
    rows = []
    coverage = {}
    for cam, track in tracks.items():
        if cam not in keypoints:
            continue
        kp = keypoints[cam]
        off = int(offsets.get(cam, 0))
        drawn_no_kp, kp_not_drawn, unsolved = 0, 0, 0
        kp_ids_by_frame: dict = {}
        for (cf, p) in kp:
            kp_ids_by_frame.setdefault(cf, set()).add(p)
        for f in sorted(bodies):
            cf = int(f) + off
            view = view_at(track, cf)
            if view is None:
                unsolved += 1
                continue
            drawn_ids = set()
            for pid, J in bodies[f].items():
                ids = [int(m) for m in members.get(int(pid), [pid])]
                drawn_ids.update(ids)
                cands = [kp[(cf, m)] for m in ids if (cf, m) in kp]
                if not cands:
                    drawn_no_kp += 1
                    continue
                xy, c = max(cands, key=lambda e: float(e[1].sum()))
                err, resid, body_px = body_errors(J, view, xy, c, min_conf=min_conf)
                good = np.isfinite(err)
                if good.sum() < min_joints:
                    drawn_no_kp += 1
                    continue
                e = err[good]
                med = float(np.median(e))
                ank = err[list(ANKLES)]
                row = {"cam": cam, "frame": int(f), "cam_frame": cf, "pid": int(pid),
                       "team": teams.get(int(pid), ""), "n_joints": int(good.sum()),
                       "median_px": med, "mean_px": float(e.mean()), "max_px": float(e.max()),
                       "ankle_px": float(np.nanmean(ank)) if np.isfinite(ank).any() else np.nan,
                       "body_px": body_px,
                       "norm_median": med / body_px if body_px and np.isfinite(body_px) and body_px > 0 else np.nan,
                       "pck10": (float(np.mean(e < PCK_FRACTION * body_px))
                                 if np.isfinite(body_px) and body_px > 0 else np.nan)}
                for c in SCORED:
                    row[f"e_{COCO_NAMES[c]}"] = err[c]
                    row[f"dx_{COCO_NAMES[c]}"] = resid[c, 0]
                    row[f"dy_{COCO_NAMES[c]}"] = resid[c, 1]
                rows.append(row)
            kp_not_drawn += len(kp_ids_by_frame.get(cf, set()) - drawn_ids)
        coverage[cam] = {"drawn_without_detection": drawn_no_kp, "detected_not_drawn": kp_not_drawn,
                         "frames_without_camera": unsolved}
    return pd.DataFrame(rows), coverage


def _stats(s: pd.Series) -> dict:
    s = s.dropna()
    if s.empty:
        return {"n": 0}
    return {"n": int(len(s)), "p50": round(float(s.median()), 3), "p90": round(float(s.quantile(0.9)), 3),
            "mean": round(float(s.mean()), 3)}


def summarise(df: pd.DataFrame, *, live: tuple | None = None, coverage: dict | None = None) -> dict:
    """p50 / p90 / mean of the per-body error by camera, by camera and team, and over live frames
    (``live = (snap, down)``, timeline frames, inclusive); per-joint median and bias by camera."""
    out: dict = {"metric": "drawn joints vs film keypoints, px (05k export vs 05m)", "by_cam": {}}
    if df.empty:
        out["by_cam"] = {}
        out["coverage"] = coverage or {}
        return out
    for cam, g in df.groupby("cam"):
        d = {"median_px": _stats(g["median_px"]), "ankle_px": _stats(g["ankle_px"]),
             "norm_median": _stats(g["norm_median"]), "pck10": _stats(g["pck10"])}
        if live is not None:
            gl = g[(g["frame"] >= live[0]) & (g["frame"] <= live[1])]
            d["live"] = {"frames": [int(live[0]), int(live[1])], "median_px": _stats(gl["median_px"]),
                         "ankle_px": _stats(gl["ankle_px"])}
        d["by_team"] = {str(t or "unknown"): _stats(gt["median_px"]) for t, gt in g.groupby("team")}
        d["per_joint"] = {}
        for c in SCORED:
            n = COCO_NAMES[c]
            e = g[f"e_{n}"].dropna()
            if len(e):
                d["per_joint"][n] = {"p50": round(float(e.median()), 2),
                                     "bias_px": [round(float(g[f"dx_{n}"].mean()), 2),
                                                 round(float(g[f"dy_{n}"].mean()), 2)]}
        out["by_cam"][str(cam)] = d
    worst = (df.groupby(["cam", "pid"])["median_px"].median().sort_values(ascending=False).head(10))
    out["worst_players"] = [{"cam": str(c), "pid": int(p), "median_px": round(float(v), 2)}
                            for (c, p), v in worst.items()]
    out["coverage"] = coverage or {}
    return out


def bodies_from_export(doc: dict) -> tuple[dict, dict, dict]:
    """``(bodies, teams, members)`` from 05k's ``--export-joints`` JSON: bodies ``{frame: {pid: joints [22, 3]}}``."""
    bodies: dict = {}
    teams: dict = {}
    for f, rows in doc.get("bodies", {}).items():
        d = bodies.setdefault(int(f), {})
        for r in rows:
            pid, team, J = int(r[0]), r[1], np.asarray(r[2], float)
            if J.shape[0] < 22 or J.shape[1] != 3:
                raise ValueError(f"export frame {f} id {pid}: joints {J.shape}, expected [22, 3]")
            d[pid] = J
            teams[pid] = team or ""
    members = {int(k): [int(m) for m in v] for k, v in doc.get("members", {}).items()}
    if not bodies:
        raise ValueError("the export holds no bodies; run 05k with --export-joints (and --no-render to skip drawing)")
    return bodies, teams, members
