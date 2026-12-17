#!/usr/bin/env python
"""05w: foot contacts from the film, per player, frame and foot (pose.contacts, fix chunk F08).

WHY. The legs the render draws are synthetic where a player runs (render/gait.py) and the foot lock
finds a stance from the fitted legs themselves (render/foot_lock.py, rhythm mode). Nothing asks the
film whether a foot is on the turf. This stage does, so a leg refit can hold a planted foot still
(pose/leg_refit.py, F09) and analysis has steps and ground contact times as data.

WHAT. Each camera's ankle keypoints (05m) carried along their rays to the ankle-height plane, their
world speed against the body's, and the triangulated ankle height (05n) where both cameras saw it,
combined per foot in a two-state hidden Markov model with minimum durations. The endzone's clip
frames are moved onto the sideline's by clip_offset.json (05o).

    python scripts/05w_foot_contacts.py --play-dir data/all22/<game>/play_001

Writes <play-dir>/contacts.parquet (pid, frame, foot, p_contact, contact, n_obs) and prints the share
of moving body-frames with a planted foot (a runner plants one about half the time; the fitted legs
managed 1 % on play 1). Nothing reads it by default: it is an input for 05x (F09) and for analysis.
"""
from __future__ import annotations

import argparse
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nfl_gsplat.calibration.cameras_io import load_camera_track  # noqa: E402
from nfl_gsplat.errors import SetupError  # noqa: E402
from nfl_gsplat.utils.io import atomic_parquet  # noqa: E402
from nfl_gsplat.pose.contacts import (SMPLX_ANKLE, ContactConfig, ankle_plane_tracks,  # noqa: E402
                                      body_path_from_plane, body_speed_from_xy, detect_contacts, planted_share)
from nfl_gsplat.pose.keypoint_filter import reject_outliers  # noqa: E402


def heights_from_tri(path: Path) -> dict:
    """``{pid: {foot: {frame: z}}}`` from 05n's poses_tri.json (a pickle: fused[pid][frame] = joints [22, 3])."""
    with open(path, "rb") as fh:
        blob = pickle.load(fh)
    out: dict = {}
    for pid, per in blob.get("fused", {}).items():
        for f, J in per.items():
            J = np.asarray(J, float)
            for foot, j in SMPLX_ANKLE.items():
                if np.isfinite(J[j]).all():
                    out.setdefault(int(pid), {}).setdefault(foot, {})[int(f)] = float(J[j, 2])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--keypoints", type=Path, default=None, help="default <play-dir>/keypoints_2d.parquet")
    ap.add_argument("--tri", type=Path, default=None,
                    help="05n's poses_tri.json for ankle heights; default <play-dir>/poses_tri.json when present")
    ap.add_argument("--offset", type=int, default=None,
                    help="endzone clip offset (sideline f beside endzone f + offset); default clip_offset.json")
    ap.add_argument("--out", type=Path, default=None, help="default <play-dir>/contacts.parquet")
    ap.add_argument("--min-conf", type=float, default=ContactConfig.min_conf)
    ap.add_argument("--no-keypoint-filter", action="store_true", help="skip pose.keypoint_filter.reject_outliers")
    args = ap.parse_args()

    P = args.play_dir
    if not (P / "cameras.npz").exists():
        raise SetupError(f"{P / 'cameras.npz'} not found: the cameras are not exported for this play. Run the "
                         f"pipeline's export stage (scripts/08b_export_play_dir.py, see scripts/pipeline_play.sh) first.")
    offset = args.offset
    if offset is None:
        # the one reader of clip_offset.json; strict (SetupError naming 05o) once #23 is merged
        from nfl_gsplat.render.play_timeline import clip_offset

        offset = clip_offset(P)
    fps = float(np.load(P / "cameras.npz", allow_pickle=True)["fps"])
    cfg = ContactConfig(fps=fps, min_conf=args.min_conf)
    tracks = load_camera_track(P / "cameras.npz")
    kdf = pd.read_parquet(args.keypoints or P / "keypoints_2d.parquet")
    if not args.no_keypoint_filter:
        kdf, n_rej = reject_outliers(kdf)
        print(f"keypoint outliers rejected: {n_rej}")
    plane = ankle_plane_tracks(kdf, tracks, cfg=cfg, frame_shift={"endzone": offset})
    tri = args.tri or (P / "poses_tri.json")
    heights = heights_from_tri(tri) if tri.exists() else None
    print(f"ankle ray points: {len(plane)} over {plane['pid'].nunique()} players; endzone offset {offset:+d}; "
          f"heights from {tri.name if heights else 'none'}")
    body_xy = body_path_from_plane(plane)
    contacts = detect_contacts(plane, body_xy=body_xy, heights=heights, cfg=cfg)
    out = args.out or P / "contacts.parquet"
    atomic_parquet(contacts, out, index=False)
    speeds = {pid: body_speed_from_xy(sorted(p), np.array([p[f] for f in sorted(p)]), half_window=cfg.half_window)
              for pid, p in body_xy.items()}
    share = planted_share(contacts, speeds, moving_m=1.5 / fps)          # moving = over 1.5 m/s
    n_c = int(contacts["contact"].sum())
    print(f"contacts: {n_c} of {len(contacts)} foot-frames planted; a foot planted on {100 * share:.0f} % of moving "
          f"body-frames -> {out}")


if __name__ == "__main__":
    main()
