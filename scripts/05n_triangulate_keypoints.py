"""05n: joints triangulated from detector keypoints in both calibrated views.

WHY. The 3-D joints have come from a monocular regressor per view, with
the calibrated cameras used only afterwards to place two depth guesses
and take a compromise. With the sideline and endzone cameras nearly
orthogonal and lenses of ~9000 px focal length, a 4 px keypoint error at
100 m is ~4 cm: geometry can do what the prior guesses at.

WHAT. Reads 05m's keypoints (COCO-17 per tracked person per view), maps
them onto the SMPL-X body tree (12 limb joints; pelvis from the hips,
neck from the shoulders, head from the face; NaN elsewhere), solves the
endzone frame offset that makes the two views agree best (the clips are
synchronised only to a frame or two), and triangulates per player with
pose.triangulate.triangulate_joints_two_view. Writes a blob in the
fused-joints format so 05f_refit_fused.py fits SMPL-X parameters to it
unchanged. Runs in the SMPL-X env (numpy 1 pickles).

--weighted-dlt (off by default) switches the solver to
TriangulationConfig(method="weighted"): normalised, confidence- and
depth-weighted DLT over all frames at once, an explicit depth > 0 test, and
a per-frame left/right label check between the views (the detector's L/R
flips otherwise triangulate between the legs). It prints the frames swapped
and the pooled median reprojection of the plain DLT next to the weighted one.

USAGE:
  python scripts/05n_triangulate_keypoints.py --play-dir data/all22/<game>/play_001
  python scripts/05n_triangulate_keypoints.py --play-dir P --weighted-dlt --out P/poses_tri_weighted.json
  python scripts/05f_refit_fused.py --play-dir P --fused P/poses_tri.json \\
      --poses P/poses_sideline.json --identity P/identity_resolved.pkl --out P/poses_refit_tri.json
"""
from __future__ import annotations

import argparse
import dataclasses
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nfl_gsplat.calibration.cameras_io import load_camera_track  # noqa: E402
from nfl_gsplat.pose.triangulate import TriangulationConfig, triangulate_joints_two_view  # noqa: E402
from nfl_gsplat.utils.io import atomic_pickle  # noqa: E402
from nfl_gsplat.utils.logging import get_logger  # noqa: E402

_LOG = get_logger(__name__)

# COCO -> SMPL-X body order lives in pose.coco (shared with the one-view refit, 05p)
from nfl_gsplat.pose.coco import coco_to_body  # noqa: E402

OFFSETS = range(-10, 11)   # play 1 with the paint-refined endzone camera sat at the old range's edge (-3)


def per_player_views(kdf, *, min_conf: float):
    """``{pid: {cam: {frame: (uv [22, 2], conf [22])}}}``."""
    out: dict = {}
    for (pid, cam, f), g in kdf.groupby(["global_player_id", "cam", "frame"]):
        g = g.sort_values("joint")
        xy = g[["x", "y"]].to_numpy(float)
        conf = g["conf"].to_numpy(float)
        if len(xy) != 17:
            continue
        out.setdefault(int(pid), {}).setdefault(cam, {})[int(f)] = coco_to_body(xy, conf, min_conf=min_conf)
    return out


def stack_pair(views, cam_a, cam_b, offset):
    """Frames both views have (endzone shifted by ``offset``) -> arrays for the triangulator."""
    fa = set(views.get(cam_a, {}))
    fb = {f - offset for f in views.get(cam_b, {})}
    frames = sorted(fa & fb)
    if not frames:
        return [], None
    uv_a = np.stack([views[cam_a][f][0] for f in frames])
    c_a = np.stack([views[cam_a][f][1] for f in frames])
    uv_b = np.stack([views[cam_b][f + offset][0] for f in frames])
    c_b = np.stack([views[cam_b][f + offset][1] for f in frames])
    return frames, {cam_a: {"uv": uv_a, "conf": c_a}, cam_b: {"uv": uv_b, "conf": c_b}}


def stack_pair_frac(views, cam_a, cam_b, offset: float, track_b):
    """stack_pair with a sub-frame offset (C13): sideline frame f meets the endzone at time f + offset,
    its keypoints linearly between the two neighbouring endzone frames (a joint counts only where both
    see it) and only where the endzone camera is solved on both."""
    from nfl_gsplat.calibration.track_interp import frames_ok

    va, vb = views.get(cam_a, {}), views.get(cam_b, {})
    rows = []
    for f in sorted(va):
        te = f + offset
        i0 = int(np.floor(te + 1e-9))
        a = max(0.0, te - i0)
        i1 = i0 + 1 if a > 0 else i0
        if i0 in vb and i1 in vb and frames_ok(track_b, [te])[0]:
            rows.append((f, i0, i1, a))
    if not rows:
        return [], None
    frames = [r[0] for r in rows]
    uv_a = np.stack([va[f][0] for f in frames])
    c_a = np.stack([va[f][1] for f in frames])
    w = np.array([r[3] for r in rows])[:, None]
    uv0, uv1 = np.stack([vb[r[1]][0] for r in rows]), np.stack([vb[r[2]][0] for r in rows])
    c0, c1 = np.stack([vb[r[1]][1] for r in rows]), np.stack([vb[r[2]][1] for r in rows])
    uv_b = (1.0 - w[..., None]) * uv0 + w[..., None] * uv1
    c_b = np.where((c0 > 0) & (c1 > 0), np.minimum(c0, c1), 0.0)
    return frames, {cam_a: {"uv": uv_a, "conf": c_a}, cam_b: {"uv": uv_b, "conf": c_b}}


class FracRowTrack:
    """RowTrack for a sub-frame offset: the camera read between frames (calibration.track_interp)."""

    def __init__(self, track, frames, offset: float):
        self._t, self._frames, self._o = track, [int(f) for f in frames], float(offset)

    def at(self, row):
        from nfl_gsplat.calibration.track_interp import interpolate_camera

        return interpolate_camera(self._t, self._frames[int(row)] + self._o)


class RowTrack:
    """A CameraTrack indexed by observation ROW: the triangulator reads
    ``cameras[cam].at(row)`` for row 0..T-1, while the rows are an arbitrary
    subset of frames; ``offset`` is the clip's frame shift."""

    def __init__(self, track, frames, offset: int = 0):
        self._t, self._frames, self._o = track, [int(f) for f in frames], int(offset)

    def at(self, row):
        return self._t.at(self._frames[int(row)] + self._o)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--keypoints", type=Path, default=None, help="default <play-dir>/keypoints_2d.parquet")
    ap.add_argument("--out", type=Path, default=None, help="default <play-dir>/poses_tri.json")
    ap.add_argument("--min-conf", type=float, default=0.3)
    ap.add_argument("--reproj-px-max", type=float, default=20.0)
    ap.add_argument("--offset", type=int, default=None,
                    help="endzone frame offset; default: <play-dir>/clip_offset.json (05o), which must exist")
    ap.add_argument("--fractional-offset", action="store_true",
                    help="use 05o's sub-frame offset (offset_frames, C13): endzone keypoints and camera read "
                         "between frames. Off by default until it is measured on the PC.")
    ap.add_argument("--search-offset", action="store_true",
                    help="search the offset by reprojection instead (blind around the snap; diagnostics only)")
    ap.add_argument("--weighted-dlt", action="store_true",
                    help="normalised confidence-weighted DLT with cheirality and L/R label check "
                         "(pose.triangulate, method='weighted'); default: the plain DLT")
    args = ap.parse_args()

    P = args.play_dir
    tracks = load_camera_track(P / "cameras.npz")
    kdf = pd.read_parquet(args.keypoints or P / "keypoints_2d.parquet")
    from nfl_gsplat.pose.keypoint_filter import reject_outliers

    kdf, n_rej = reject_outliers(kdf)
    print(f"keypoint outliers rejected before triangulation: {n_rej}")
    cams = sorted(kdf["cam"].unique())
    if len(cams) != 2:
        raise SystemExit(f"need keypoints from two cameras, got {cams}")
    cam_a, cam_b = ("sideline", "endzone") if set(cams) == {"sideline", "endzone"} else cams
    views = per_player_views(kdf, min_conf=args.min_conf)
    method = "weighted" if args.weighted_dlt else "dlt"
    cfg = TriangulationConfig(reproj_px_max=args.reproj_px_max, conf_min=args.min_conf, method=method)
    t0 = time.time()

    # Frame offset: the shift of the endzone clip that makes the views agree. 05o's
    # clip_offset.json (the players who MOVE) wins over the search below, whose
    # ruler -- every player's reprojection -- is blind around the snap, where
    # players stand still and meet at any offset (play 1: +3 assumed, -15 measured).
    if args.offset is None and not args.search_offset:
        from nfl_gsplat.pose.clip_offset import load_clip_offset

        args.offset = load_clip_offset(P)
        print(f"endzone offset {args.offset:+d} from clip_offset.json (05o)")
    if args.offset is None:
        scores = {}
        for d in OFFSETS:
            errs = []
            for pid, v in views.items():
                frames, obs = stack_pair(v, cam_a, cam_b, d)
                if not frames:
                    continue
                cams_d = {cam_a: RowTrack(tracks[cam_a], frames), cam_b: RowTrack(tracks[cam_b], frames, d)}
                loose = TriangulationConfig(reproj_px_max=np.inf, conf_min=args.min_conf, method=method)
                res = triangulate_joints_two_view(obs, cams_d, loose)
                e = res.reproj[res.valid]
                errs.extend(e.reshape(-1).tolist())
            scores[d] = float(np.median(errs)) if errs else np.nan
        offset = min((d for d in scores if np.isfinite(scores[d])), key=lambda d: scores[d])
        print("frame offset search (median reprojection px): " + ", ".join(
            f"{d:+d}: {scores[d]:.1f}" for d in OFFSETS) + f" -> {cam_b} offset {offset:+d}")
    else:
        offset = args.offset
    frac = None
    if args.fractional_offset:
        from nfl_gsplat.pose.clip_offset import load_clip_offset_frames

        frac = load_clip_offset_frames(P)
        print(f"endzone sub-frame offset {frac:+.2f} (05o offset_frames) replaces {offset:+d}")

    fused: dict = {}
    stats: dict = {}
    n_joints = n_valid = n_obs_joints = 0
    # --weighted-dlt only: the plain DLT on the same input, to say what changed
    n_swaps = n_frames = 0
    reproj_plain: list = []
    reproj_weighted: list = []
    for pid, v in views.items():
        if frac is None:
            frames, obs = stack_pair(v, cam_a, cam_b, offset)
        else:
            frames, obs = stack_pair_frac(v, cam_a, cam_b, frac, tracks[cam_b])
        if not frames:
            continue
        cams_d = {cam_a: RowTrack(tracks[cam_a], frames),
                  cam_b: RowTrack(tracks[cam_b], frames, offset) if frac is None
                  else FracRowTrack(tracks[cam_b], frames, frac)}
        res = triangulate_joints_two_view(obs, cams_d, cfg)
        if args.weighted_dlt:
            plain = triangulate_joints_two_view(obs, cams_d, dataclasses.replace(cfg, method="dlt"))
            reproj_plain.extend(plain.reproj[plain.valid].reshape(-1).tolist())
            reproj_weighted.extend(res.reproj[res.valid].reshape(-1).tolist())
            n_swaps += int(res.lr_swapped.sum())
            n_frames += len(frames)
        per = {}
        for i, f in enumerate(frames):
            if res.valid[i].sum() >= 6:
                per[int(f)] = res.joints3d[i].astype(np.float32)
        if len(per) >= 8:
            fused[int(pid)] = per
            stats[int(pid)] = {"frames": len(per), "valid_joint_frac": float(res.valid.mean()),
                               "reproj_px_median": float(np.nanmedian(res.reproj[res.valid]))}
            if args.weighted_dlt:
                stats[int(pid)]["lr_swaps"] = int(res.lr_swapped.sum())
        n_joints += res.valid.size
        n_valid += int(res.valid.sum())
        # joints COCO-17 can reach at all: confident in either view somewhere on this player
        seen = (obs[cam_a]["conf"] > 0).any(0) | (obs[cam_b]["conf"] > 0).any(0)
        n_obs_joints += int(seen.sum()) * len(frames)
    out = args.out or P / "poses_tri.json"
    blob = {"fused": fused, "stats": stats, "cameras": (cam_a, cam_b), "offset": int(offset), "offset_frames": frac,
            "source": "05n keypoints triangulation"}
    if args.weighted_dlt:
        blob["triangulation"] = "weighted"
    atomic_pickle(blob, out)
    med = float(np.median([s["reproj_px_median"] for s in stats.values()])) if stats else float("nan")
    # 8 of the 22 SMPL-X body joints (spine x3, collars x2, feet x2, and the
    # head only through the face) have no COCO keypoint, so the raw share
    # tops out near 64 %; the share over observable joints is the one that
    # says how the triangulation did (measured 2026-09-07, play 1: 43 % raw,
    # 66 % observable; the loss there is reprojection over 20 px, median 13).
    print(f"triangulated {len(fused)} players ({len(views)} had keypoints), valid joints "
          f"{100 * n_valid / max(1, n_joints):.0f}% of all, {100 * n_valid / max(1, n_obs_joints):.0f}% of the "
          f"COCO-observable ones, median reprojection {med:.1f} px, "
          f"{time.time() - t0:.0f} s -> {out}")
    if args.weighted_dlt:
        def _med(x):
            return float(np.median(x)) if x else float("nan")
        print(f"weighted DLT: view-B left/right labels swapped on {n_swaps} of {n_frames} player-frames; "
              f"median reprojection (all valid joints pooled) plain DLT {_med(reproj_plain):.2f} px "
              f"({len(reproj_plain) // 2} joints) -> weighted {_med(reproj_weighted):.2f} px "
              f"({len(reproj_weighted) // 2} joints)")


if __name__ == "__main__":
    main()
