#!/usr/bin/env python
"""The endzone clip's frame offset from the players who move (pose.clip_offset).

    python scripts/05o_clip_offset.py --play-dir <P> [--range -40 10] [--speed-min 3.0]

Writes <play-dir>/clip_offset.json {"offset": int, "offset_frames": float | null, "curve": {...}}:
sideline frame f sits beside endzone frame f + offset; offset_frames is the same offset below a
frame (C13), with a 90% interval, or null with the reason in "subframe_refused". 05n (--offset) and the re-pairing (08i --lag)
read it. Refuses when the curve has no minimum inside the range.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from nfl_gsplat.calibration.cameras_io import load_camera_track
from nfl_gsplat.errors import CalibrationError
from nfl_gsplat.pose.clip_offset import (
    SPEED_MIN_MPS,
    ground_speeds,
    miss_by_offset,
    refine_offset,
    solve_offset,
    write_clip_offset,
)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--range", type=int, nargs=2, default=(-40, 10))
    ap.add_argument("--speed-min", type=float, default=SPEED_MIN_MPS)
    ap.add_argument("--coarse", type=int, default=3, help="first pass stride; the second pass is every frame around the best")
    args = ap.parse_args()
    P = args.play_dir
    tracks = load_camera_track(P / "cameras.npz")
    fps = float(np.load(P / "cameras.npz", allow_pickle=True)["fps"])
    tdf = pd.read_parquet(P / "tracks.parquet")
    kdf = pd.read_parquet(P / "keypoints_2d.parquet")
    moving = ground_speeds(tdf, tracks["sideline"], fps=fps, speed_min=args.speed_min)
    print(f"{len(moving)} (frame, player) with sideline ground speed >= {args.speed_min} m/s")
    lo, hi = args.range
    curve = miss_by_offset(kdf, tracks["sideline"], tracks["endzone"], moving, range(lo, hi + 1, args.coarse))
    best = solve_offset(curve)
    fine = miss_by_offset(kdf, tracks["sideline"], tracks["endzone"], moving, range(best - args.coarse, best + args.coarse + 1))
    curve.update(fine)
    best = solve_offset(curve)
    print("miss by offset (m): " + ", ".join(f"{o:+d}: {curve[o][0]:.3f}" for o in sorted(curve) if np.isfinite(curve[o][0])))
    print(f"endzone clip offset {best:+d} frames ({best / fps:+.3f} s): miss {curve[best][0]:.3f} m over {curve[best][1]} pairs")
    # Sub-frame (C13): the same rays with the endzone read between its frames. Written beside the
    # whole-frame offset, which every stage still uses; stages read offset_frames only when asked
    # (05n --fractional-offset). A refused refinement writes null and says why, never a guess.
    sub = {"offset_frames": None, "offset_frames_interval": None, "subframe_refused": None}
    try:
        frac, (f_lo, f_hi), sub_curve = refine_offset(kdf, tracks["sideline"], tracks["endzone"], moving, best)
        sub.update(offset_frames=frac, offset_frames_interval=[f_lo, f_hi],
                   subframe_curve={f"{o:+.2f}": m for o, m in sub_curve.items()})
        print(f"sub-frame offset {frac:+.2f} frames (90% {f_lo:+.2f} .. {f_hi:+.2f}, bootstrap over players)"
              + ("; holds a whole frame, as genlocked cameras would" if np.floor(f_hi) >= np.ceil(f_lo) else ""))
    except CalibrationError as exc:
        sub["subframe_refused"] = str(exc)
        print(f"sub-frame offset refused: {exc}")
    out = write_clip_offset(P, int(best), fps=fps, speed_min=args.speed_min,
                            curve={str(o): curve[o] for o in sorted(curve)}, **sub)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
