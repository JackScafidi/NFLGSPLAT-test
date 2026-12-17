"""Each broadcast camera's whole path as one smooth pan/tilt/zoom on a fixed mount (ptz_path, P01/E05).

WHY. Every frame's camera is solved on its own, so a still ground point lands on a slightly
different pixel every frame and still feet slide on the field. ``ptz_path.smooth_track`` fits one
smooth path through the per-frame cameras (image-space data term, constant-velocity priors on
rotation and log focal, outlier frames down-weighted, one tripod centre with ``--centre shared``).

WHAT IT PRINTS, per camera: the pixel noise used (measured from the track's own jitter unless
``--sigma-px``), the centre, the frames down-weighted as outliers, how far the smoothed cameras move
the ground from the solved ones (``ground_slide_px``, median and p90) and the jitter instrument
before and after (``track_jitter_px``: median px/frame^2 of a still ground point's image motion that
a constant-velocity camera does not explain; read from the track alone, no truth needed).

APPLY. The repo rule "a correction must beat what it corrects, measured": ``--apply`` writes only
if, for EVERY camera smoothed, the smoother wins the held-out ruler (``ptz_path.holdout_score``:
every 4th solved frame left out in turn, the smoothed camera there against reading between its two
neighbours, both scored against that frame's solved camera) and the median slide against the solved
cameras stays at or below ``--max-slide-px`` (3 px, a safety bound, not evidence). The jitter drop is
printed but not used: a constant-velocity smoother lowers it by construction. Otherwise it refuses (exit 2, "REFUSED") and cameras.npz is untouched.
On a write the original is kept as cameras_before_smooth.npz (an existing backup is never
overwritten) and cameras.npz is replaced atomically. Cameras not named in ``--cams`` are written
back as they were.

USAGE (nflgsplat env):
  python scripts/08zb_smooth_cameras.py --play-dir P [--cams sideline endzone] [--centre shared|measured]
         [--rot-acc-deg 0.005] [--zoom-acc 2e-4] [--sigma-px S] [--max-slide-px 3] [--holdout-every 4] [--apply]
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nfl_gsplat.calibration.cameras_io import load_camera_track, write_camera_track  # noqa: E402
from nfl_gsplat.calibration.ptz_path import (PathConfig, ground_slide_px, holdout_score,  # noqa: E402
                                             smooth_track, track_jitter_px)
from nfl_gsplat.errors import SetupError  # noqa: E402

BACKUP = "cameras_before_smooth.npz"
TRACK_KEYS = ("K", "R", "t", "conf", "wh")


def read_fps(path: Path) -> float:
    with np.load(path, allow_pickle=False) as d:
        if "fps" not in d.files:
            raise SetupError(f"{path} has no 'fps' entry; re-export it with scripts/08b_export_play_dir.py "
                             "(write_camera_track records the clip's frame rate)")
        return float(d["fps"])


def extra_keys(path: Path) -> list[str]:
    """Entries of a cameras.npz that write_camera_track would not write back (they would be lost)."""
    with np.load(path, allow_pickle=False) as d:
        files = set(d.files)
        cams = [str(c) for c in d["cams"]]
    known = {"cams", "fps"} | {f"{c}_{k}" for c in cams for k in TRACK_KEYS}
    return sorted(files - known)


def median_jitter(track) -> float:
    j = track_jitter_px(track)
    return float(np.nanmedian(j)) if np.isfinite(j).any() else float("nan")


def write_atomic(path: Path, tracks, fps: float) -> None:
    """write_camera_track to a temp file in the same folder, then rename over ``path``."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp.npz")
    os.close(fd)
    try:
        write_camera_track(tmp, tracks, fps=fps)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--cams", nargs="+", default=["sideline", "endzone"])
    ap.add_argument("--centre", choices=["shared", "measured"], default="shared",
                    help="shared: one tripod centre for the play; measured: each frame's solved centre held")
    ap.add_argument("--rot-acc-deg", type=float, default=PathConfig.rot_acc_deg,
                    help="1 sigma of rotation acceleration, deg/frame^2 per axis")
    ap.add_argument("--zoom-acc", type=float, default=PathConfig.zoom_acc,
                    help="1 sigma of log-focal acceleration per frame^2")
    ap.add_argument("--sigma-px", type=float, default=None,
                    help="a solved frame's pixel noise (default: measured from the track's own jitter)")
    ap.add_argument("--max-slide-px", type=float, default=3.0,
                    help="--apply refuses when the median ground slide against the solved cameras exceeds this")
    ap.add_argument("--holdout-every", type=int, default=4,
                    help="held-out ruler: leave out every Nth solved frame in turn (N folds)")
    ap.add_argument("--apply", action="store_true", help="rewrite cameras.npz (original kept as " + BACKUP + ")")
    args = ap.parse_args(argv)

    path = args.play_dir / "cameras.npz"
    tracks = load_camera_track(path)
    fps = read_fps(path)
    missing = [c for c in args.cams if c not in tracks]
    if missing:
        raise SetupError(f"{path} has no camera {missing}; it holds {sorted(tracks)}")
    extra = extra_keys(path)
    if extra and args.apply:
        raise SetupError(f"{path} holds entries write_camera_track does not write ({', '.join(extra)}); they would be "
                         "lost. Teach cameras_io.write_camera_track to carry them before smoothing this play")
    cfg = PathConfig(sigma_px=args.sigma_px, rot_acc_deg=args.rot_acc_deg, zoom_acc=args.zoom_acc,
                     centre=args.centre)

    out = dict(tracks)
    reasons = []
    for cam in args.cams:
        tr = tracks[cam]
        res = smooth_track(tr, cfg)
        slide = ground_slide_px(res.track, tr)
        j0, j1 = median_jitter(tr), median_jitter(res.track)
        s50, s90 = float(np.median(slide)), float(np.percentile(slide, 90))
        c = res.centre
        print(f"smooth {cam}: sigma {res.sigma_px:.2f} px ({'given' if args.sigma_px else 'measured'}); "
              f"centre ({c[0]:.2f}, {c[1]:.2f}, {c[2]:.2f}) m [{args.centre}]; "
              f"{len(res.downweighted)} of {int((np.asarray(tr.conf) > 0).sum())} solved frames down-weighted"
              + (f" ({', '.join(map(str, res.downweighted[:12]))}{' ...' if len(res.downweighted) > 12 else ''})"
                 if len(res.downweighted) else ""))
        print(f"smooth {cam}: ground slide vs solved median {s50:.2f} px, p90 {s90:.2f} px; "
              f"jitter {j0:.2f} -> {j1:.2f} px/frame^2")
        hs = holdout_score(tr, cfg, every=args.holdout_every)
        print(f"smooth {cam}: held-out ruler over {hs.n_frames} frames (every {args.holdout_every}th solved frame "
              f"left out, then compared with its solved camera): smoother {hs.smooth_px:.3f} px, "
              f"read between neighbours {hs.baseline_px:.3f} px")
        if hs.n_frames == 0:
            reasons.append(f"{cam}: no solved frame has solved neighbours, the held-out ruler cannot be measured")
        elif not hs.smoother_wins:
            reasons.append(f"{cam}: on held-out frames the smoother ({hs.smooth_px:.3f} px) does not beat reading "
                           f"between neighbours ({hs.baseline_px:.3f} px)")
        if not s50 <= args.max_slide_px:
            reasons.append(f"{cam}: median ground slide {s50:.2f} px is above --max-slide-px {args.max_slide_px:g}")
        out[cam] = res.track

    if not args.apply:
        print("dry run; cameras.npz untouched (--apply to write)" + (f"; --apply would refuse: {'; '.join(reasons)}"
                                                                      if reasons else ""))
        return 0
    if reasons:
        print(f"REFUSED: the smoothed cameras do not beat the solved ones ({'; '.join(reasons)}); cameras.npz untouched")
        return 2
    backup = args.play_dir / BACKUP
    if not backup.exists():
        shutil.copy2(path, backup)
    write_atomic(path, out, fps)
    print(f"rewritten cameras.npz ({', '.join(args.cams)} smoothed, centre {args.centre}); original in {backup.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
