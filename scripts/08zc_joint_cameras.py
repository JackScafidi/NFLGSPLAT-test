"""Both broadcast cameras and the sub-frame clip offset, solved together (joint_sync, E01/E02/E04).

WHY. The endzone camera is solved with the two clips paired at lag 0, and 05o then measures the
offset THROUGH that camera, on a ray-miss ruler that is blind to a runner moving diagonally to both
cameras: the measurement is circular. ``joint_sync.solve_joint`` re-solves both cameras' smooth
paths and the continuous offset ``delta`` (sideline frame f beside endzone time f + delta, 05o's
convention) from the same players' ankle midpoints seen by both views, scored by the symmetric
ground-plane transfer error in pixels.

WHAT IT PRINTS: the offset before (clip_offset.json) and after, with the 95 % interval (a bootstrap
over players, cameras held), the number of cross-view pairs, the median transfer error before and
after, and per camera the jitter instrument before and after (``ptz_path.track_jitter_px``, median
px/frame^2) and how far the joint cameras move the ground from the measured ones
(``ptz_path.ground_slide_px``, median and p90).

START. ``--offset`` if given; otherwise clip_offset.json's sub-frame ``offset_frames`` (its
whole-frame ``offset`` when 05o refused the sub-frame one, said so in the output); with no
clip_offset.json the solve scans whole frames on ground distance first.

HELD OUT. A share of the sideline's players (``--holdout-frac``, 20 %) is left out of the solve, and
their feet are scored afterwards on one fixed set of pairs with the old cameras and offset and with the
new ones (``joint_sync.holdout_transfer``). The transfer error of the players the solve did use is
printed too, but it is what the solve minimises, so it drops by construction and decides nothing.

APPLY. The repo rule "a correction must beat what it corrects, measured": ``--apply`` writes only if
the held-out players' median transfer error drops, the interval is narrower than 0.5 frame (a sanity
check: it holds the cameras, so it is a floor, not a bound), and each camera's median ground slide stays
at or below ``--max-slide-px`` (3 px, a safety bound). The written solve is the one the held-out players
scored. Otherwise, or when the solve finds no
answer, it refuses (exit 2, "REFUSED") and leaves every file untouched. On a write the original
cameras.npz is kept as cameras_before_joint.npz (an existing backup is never overwritten), cameras.npz
is replaced atomically (other cameras written back as they were), and clip_offset.json is rewritten
through ``clip_offset.write_clip_offset`` with the new ``offset_frames`` and interval, the whole-frame
``offset`` rounded from it, ``offset_frames_method: "joint"`` and the before values under ``joint``;
its other fields (05o's curve, fps, ...) are kept.

USAGE (nflgsplat env):
  python scripts/08zc_joint_cameras.py --play-dir P [--offset F] [--match ids|ground] [--min-pairs 200]
         [--sigma-feet-px 4] [--max-slide-px 3] [--holdout-frac 0.2] [--apply]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nfl_gsplat.calibration.cameras_io import load_camera_track  # noqa: E402
from nfl_gsplat.calibration.joint_sync import (SyncConfig, feet_from_keypoints, holdout_transfer,  # noqa: E402
                                               solve_joint, split_players, subset)
from nfl_gsplat.calibration.ptz_path import ground_slide_px  # noqa: E402
from nfl_gsplat.errors import CalibrationError, SetupError  # noqa: E402
from nfl_gsplat.pose.clip_offset import (OFFSET_FILE, load_clip_offset, load_clip_offset_frames,  # noqa: E402
                                         write_clip_offset)

BACKUP = "cameras_before_joint.npz"
CAMS = ("sideline", "endzone")
MAX_INTERVAL_FRAMES = 0.5

# 08zb's cameras.npz helpers (fps, entries write_camera_track would drop, atomic rewrite, jitter), shared
# rather than copied so the two camera rewriters cannot drift apart.
_spec = importlib.util.spec_from_file_location("smooth_cameras_08zb", Path(__file__).with_name("08zb_smooth_cameras.py"))
_08zb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_08zb)
read_fps, extra_keys, median_jitter, write_atomic = (_08zb.read_fps, _08zb.extra_keys, _08zb.median_jitter,
                                                     _08zb.write_atomic)


def _offset_before(P: Path):
    """(whole-frame offset, sub-frame offset or None, the file's fields) from clip_offset.json, or
    (None, None, {}) when there is no file. A malformed file raises (load_clip_offset)."""
    if not (P / OFFSET_FILE).exists():
        return None, None, {}
    whole = load_clip_offset(P)
    try:
        frac = load_clip_offset_frames(P)
    except SetupError:
        frac = None                                     # 05o refused the sub-frame offset; printed by the caller
    return whole, frac, json.loads((P / OFFSET_FILE).read_text())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--offset", type=float, default=None,
                    help="start the solve here (frames; endzone time = sideline frame + offset) instead of "
                         "clip_offset.json")
    ap.add_argument("--match", choices=["ids", "ground"], default="ids",
                    help="ids: the same global id in both views; ground: re-matched per frame on ground distance")
    ap.add_argument("--min-pairs", type=int, default=SyncConfig.min_pairs,
                    help="fewest cross-view foot pairs the solve accepts")
    ap.add_argument("--sigma-feet-px", type=float, default=SyncConfig.sigma_feet_px,
                    help="pixel noise of an ankle midpoint, both views")
    ap.add_argument("--max-slide-px", type=float, default=3.0,
                    help="--apply refuses when a camera's median ground slide against the measured cameras "
                         "exceeds this")
    ap.add_argument("--holdout-frac", type=float, default=0.2,
                    help="share of the sideline's players left out of the solve and scored after it")
    ap.add_argument("--apply", action="store_true",
                    help="rewrite cameras.npz (original kept as " + BACKUP + ") and clip_offset.json")
    args = ap.parse_args(argv)
    P = args.play_dir

    path = P / "cameras.npz"
    tracks = load_camera_track(path)
    fps = read_fps(path)
    missing = [c for c in CAMS if c not in tracks]
    if missing:
        raise SetupError(f"{path} has no camera {missing}; it holds {sorted(tracks)}. The joint solve needs both "
                         "the sideline and the endzone camera (scripts/08b, 08l)")
    extra = extra_keys(path)
    if extra and args.apply:
        raise SetupError(f"{path} holds entries write_camera_track does not write ({', '.join(extra)}); they would be "
                         "lost. Teach cameras_io.write_camera_track to carry them before re-solving this play")
    kp_path = P / "keypoints_2d.parquet"
    if not kp_path.exists():
        raise SetupError(f"{kp_path} not found: the joint solve needs both views' ankle keypoints. Run "
                         f"`python scripts/05m_keypoints_2d.py --play-dir {P}` first")
    import pandas as pd

    kdf = pd.read_parquet(kp_path)
    side, end = feet_from_keypoints(kdf, "sideline"), feet_from_keypoints(kdf, "endzone")
    print(f"joint: {len(side.frame)} sideline and {len(end.frame)} endzone ankle midpoints; fps {fps:g}")

    whole0, frac0, doc0 = _offset_before(P)
    if whole0 is None:
        print("joint: offset before: none (no clip_offset.json)")
    else:
        print(f"joint: offset before (clip_offset.json): {whole0:+d} frames, sub-frame "
              + (f"{frac0:+.3f}" if frac0 is not None else "none (05o refused it: "
                 f"{doc0.get('subframe_refused') or 'no offset_frames'})"))
    if args.offset is not None:
        offset0, how = float(args.offset), "--offset"
    elif frac0 is not None:
        offset0, how = frac0, "clip_offset.json offset_frames"
    elif whole0 is not None:
        offset0, how = float(whole0), "clip_offset.json whole-frame offset (no sub-frame offset)"
    else:
        offset0, how = None, f"a whole-frame scan over {SyncConfig.scan_range} on ground distance"
    print(f"joint: start from {how}" + (f" ({offset0:+.3f})" if offset0 is not None else ""))

    cfg = SyncConfig(match=args.match, min_pairs=args.min_pairs, sigma_feet_px=args.sigma_feet_px)
    try:
        held = split_players(side, args.holdout_frac)
        train_s = subset(side, ~np.isin(side.pid, held))
        train_e = subset(end, ~np.isin(end.pid, held)) if args.match == "ids" else end
        print(f"joint: {len(held)} of {len(np.unique(side.pid))} sideline players held out of the solve")
        res = solve_joint(tracks["sideline"], tracks["endzone"], train_s, train_e, offset0=offset0, fps=fps,
                          cfg=cfg)
    except CalibrationError as exc:
        print(f"REFUSED: the joint solve found no answer ({exc}); cameras.npz and clip_offset.json untouched")
        return 2
    lo, hi = res.interval
    if res.scan is not None:
        best = res.scan_best
        print(f"joint: scan best {best:+d} ({res.scan[best][0]:.3f} m over {res.scan[best][1]} movers)")
    for i, (d0, d1, n, px) in enumerate(res.rounds):
        print(f"joint: round {i}: {d0:+.3f} -> {d1:+.3f} frames, {n} pairs, median transfer {px:.2f} px")
    print(f"joint: offset after {res.offset:+.3f} frames ({res.offset / fps:+.4f} s), 95 % {lo:+.3f} .. {hi:+.3f} "
          f"(width {hi - lo:.3f}); {res.n_pairs} cross-view pairs ({args.match})")
    print(f"joint: median symmetric transfer of the solved players {res.transfer_px_before:.2f} -> "
          f"{res.transfer_px_after:.2f} px (what the solve minimises; not the gate)")
    d_old = offset0 if offset0 is not None else float(res.scan_best)
    ho = holdout_transfer((tracks["sideline"], tracks["endzone"], d_old), (res.track_s, res.track_e, res.offset),
                          side, end, held, cfg)
    print(f"joint: held-out players ({ho.n_players}, {ho.n_pairs} pairs): median transfer {ho.before_px:.2f} px "
          f"with the old cameras at {d_old:+.3f} -> {ho.after_px:.2f} px with the new at {res.offset:+.3f}")

    reasons = []
    if ho.n_pairs == 0:
        reasons.append("no held-out player is seen in both views around the offset; the ruler cannot be measured")
    elif not ho.improved:
        reasons.append(f"the held-out players' transfer error did not drop ({ho.before_px:.2f} -> "
                       f"{ho.after_px:.2f} px)")
    if not hi - lo < MAX_INTERVAL_FRAMES:
        reasons.append(f"the offset's 95 % interval is {hi - lo:.3f} frames wide (needs < {MAX_INTERVAL_FRAMES:g})")
    new = {"sideline": res.track_s, "endzone": res.track_e}
    for cam in CAMS:
        slide = ground_slide_px(new[cam], tracks[cam])
        s50 = float(np.median(slide)) if len(slide) else float("nan")
        s90 = float(np.percentile(slide, 90)) if len(slide) else float("nan")
        j0, j1 = median_jitter(tracks[cam]), median_jitter(new[cam])
        print(f"joint {cam}: ground slide vs measured median {s50:.2f} px, p90 {s90:.2f} px; "
              f"jitter {j0:.2f} -> {j1:.2f} px/frame^2")
        if not s50 <= args.max_slide_px:
            reasons.append(f"{cam}: median ground slide {s50:.2f} px is above --max-slide-px {args.max_slide_px:g}")

    if not args.apply:
        print("dry run; cameras.npz and clip_offset.json untouched (--apply to write)"
              + (f"; --apply would refuse: {'; '.join(reasons)}" if reasons else ""))
        return 0
    if reasons:
        print(f"REFUSED: the joint solve does not beat what it corrects ({'; '.join(reasons)}); "
              "cameras.npz and clip_offset.json untouched")
        return 2

    backup = P / BACKUP
    if not backup.exists():
        shutil.copy2(path, backup)
    write_atomic(path, {**tracks, **new}, fps)
    whole1 = int(np.rint(res.offset))
    fields = {k: v for k, v in doc0.items() if k != "offset"}
    fields.setdefault("fps", fps)
    fields.update(
        offset_frames=float(res.offset), offset_frames_interval=[float(lo), float(hi)],
        offset_frames_interval_level=0.95, offset_frames_method="joint", subframe_refused=None,
        joint={"offset_before": whole0, "offset_frames_before": frac0, "start": offset0, "match": args.match,
               "n_pairs": int(res.n_pairs), "transfer_px_before": float(res.transfer_px_before),
               "transfer_px_after": float(res.transfer_px_after), "holdout_players": int(ho.n_players),
               "holdout_pairs": int(ho.n_pairs), "holdout_transfer_px_before": float(ho.before_px),
               "holdout_transfer_px_after": float(ho.after_px)})
    out = write_clip_offset(P, whole1, **fields)
    if whole0 is not None and whole1 != whole0:
        print(f"joint: the whole-frame offset changes {whole0:+d} -> {whole1:+d} (08i --lag reads it)")
    print(f"rewritten cameras.npz (sideline, endzone jointly solved; original in {backup.name}) and {out.name} "
          f"(offset {whole1:+d}, offset_frames {res.offset:+.3f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
