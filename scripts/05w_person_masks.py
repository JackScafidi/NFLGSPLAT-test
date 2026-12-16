"""Person masks for every tracked player in the film: one exclusive mask per box per camera frame,
cached under <play-dir>/person_masks/<model>/<cam>/<frame:06d>.npz (nfl_gsplat.segment.person_masks).

  05w_person_masks.py --play-dir P [--model sam2|maskrcnn] [--model-id facebook/sam2.1-hiera-large]
      [--device cuda] [--cams sideline endzone] [--stride 1] [--start F] [--end F]
      [--min-box-px 12] [--frames-from SILHOUETTE_DIR] [--no-resume] [--limit N]

Boxes come from P/tracks.parquet (rows with track_id < 0 dropped; the player is global_player_id;
frames are each camera's OWN frame numbers). Frames come from P/<cam>.mp4, decoded forward once
(no per-frame seeks, which are slow and not frame-exact for every codec). For each frame the model
gives each box's log-odds over its padded window (nfl_gsplat.segment.mask_models) and
exclusive_masks resolves the overlaps, with an uncertain set where two players' claims are close.

SAM 2 runs on crops around clusters of players, not on the whole frame (the module docstring says
why); Mask R-CNN is the torchvision cross-check. The run resumes by default: frames already in the
cache are skipped. --limit caps the frames segmented per camera (for timing a model). --frames-from
segments exactly the camera frames a 05k --export-silhouettes run drew, which the silhouette ruler
(scripts/07o) scores; the endzone's are the timeline frames plus the clip offset, off the --stride grid.

Writes only P/person_masks/. Check on the PC:
  python scripts/05w_person_masks.py --play-dir P --model sam2 --stride 6 --limit 20
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np

from nfl_gsplat.errors import SetupError
from nfl_gsplat.segment import mask_models
from nfl_gsplat.segment.person_masks import FrameMasks, MaskCache

TRACK_COLUMNS = ("cam", "frame", "track_id", "global_player_id", "bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2")


def load_boxes(play_dir: Path, cam: str, *, start=None, end=None, stride: int = 1,
               min_box_px: float = 12.0) -> tuple[dict[int, tuple[np.ndarray, np.ndarray]], dict]:
    """``{frame: (pids [N] int64, boxes [N, 4] float64)}`` for ``cam`` from tracks.parquet: tracked rows
    only, frames in ``[start, end]`` on the ``stride`` grid counted from ``start`` (0 if None), boxes at
    least ``min_box_px`` tall. A frame whose boxes are all too small keeps an empty entry (it is still
    segmented: an empty cache file says so). Also returns counts of what was dropped."""
    import pandas as pd

    path = play_dir / "tracks.parquet"
    if not path.exists():
        raise SetupError(f"{path} not found; 05w reads the tracked boxes from it "
                         "(the tracking stages, scripts/03b-03d, write it).")
    df = pd.read_parquet(path)
    missing = [c for c in TRACK_COLUMNS if c not in df.columns]
    if missing:
        raise SetupError(f"{path} has no column(s) {missing}; 05w needs {list(TRACK_COLUMNS)}")
    df = df[(df["cam"] == cam) & (df["track_id"] >= 0)]
    if df.empty:
        raise SetupError(f"{path} has no tracked rows for camera {cam!r}; pass --cams with the cameras "
                         f"it has ({sorted(pd.read_parquet(path, columns=['cam'])['cam'].unique())})")
    if df["global_player_id"].isna().any():
        raise SetupError(f"{path}: {int(df['global_player_id'].isna().sum())} tracked {cam} rows have no "
                         "global_player_id; resolve identities first (scripts/03d_resolve_identity.py)")
    f = df["frame"].astype(np.int64)
    s0 = 0 if start is None else int(start)
    keep = (f >= s0) & ((f - s0) % max(int(stride), 1) == 0)
    if end is not None:
        keep &= f <= int(end)
    df = df[keep]
    stats = {"small": 0, "duplicate": 0}
    out: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for frame, g in df.groupby("frame", sort=True):
        boxes = g[["bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"]].to_numpy(np.float64)
        pids = g["global_player_id"].to_numpy().astype(np.int64)
        tall = (boxes[:, 3] - boxes[:, 1]) >= float(min_box_px)
        stats["small"] += int((~tall).sum())
        boxes, pids = boxes[tall], pids[tall]
        if len(set(pids.tolist())) != len(pids):
            # two tracks under one global id in one frame: a tracking fault; masks are keyed by pid,
            # so keep the larger box and count the rest (printed in the summary)
            area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
            order = np.lexsort((-area, pids))
            first = np.ones(len(order), bool)
            first[1:] = pids[order][1:] != pids[order][:-1]
            sel = np.sort(order[first])
            stats["duplicate"] += len(pids) - len(sel)
            boxes, pids = boxes[sel], pids[sel]
        out[int(frame)] = (pids, boxes)
    return out, stats


def iter_frames(video: Path, wanted):
    """Yield ``(frame, rgb uint8 [H, W, 3])`` for each frame number in ``wanted`` (ascending), decoding
    the video forward from frame 0 once: frames not wanted are grabbed, not converted."""
    import cv2

    if not video.exists():
        raise SetupError(f"{video} not found; the play directory needs <cam>.mp4 for each --cams camera")
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise SetupError(f"OpenCV could not open {video}; check the file plays (ffprobe) and that this "
                         "OpenCV build has an mp4 decoder")
    try:
        wanted = sorted(set(int(f) for f in wanted))
        pos = 0
        for f in wanted:
            while pos < f:
                if not cap.grab():
                    raise SetupError(f"{video} ends at frame {pos}, but tracks.parquet has boxes on frame "
                                     f"{f}; the tracks were made from another cut of this video")
                pos += 1
            ok, bgr = cap.read()
            if not ok:
                raise SetupError(f"{video} has no frame {f}, but tracks.parquet has boxes on it; the "
                                 "tracks were made from another cut of this video")
            pos += 1
            yield f, np.ascontiguousarray(bgr[..., ::-1])
    finally:
        cap.release()


def build_model(name: str, model_id, device: str):
    kw = {"device": device}
    if model_id:
        if name != "sam2":
            raise SystemExit(f"--model-id is for --model sam2, not {name}")
        kw["model_id"] = model_id
    return mask_models.make_model(name, **kw)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--model", choices=sorted(mask_models.MASK_MODELS), default="sam2")
    ap.add_argument("--model-id", default=None,
                    help=f"SAM 2 checkpoint id (default {mask_models.SAM2_DEFAULT_ID}); another id caches "
                         "under its own folder")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--cams", nargs="+", default=["sideline", "endzone"])
    ap.add_argument("--stride", type=int, default=1, help="every n-th camera frame, counted from --start")
    ap.add_argument("--start", type=int, default=None, help="first camera frame")
    ap.add_argument("--end", type=int, default=None, help="last camera frame (inclusive)")
    ap.add_argument("--min-box-px", type=float, default=12.0,
                    help="skip boxes shorter than this (px); nothing usable is segmented below it")
    ap.add_argument("--frames-from", type=Path, default=None,
                    help="segment exactly the camera frames a 05k --export-silhouettes DIR holds (for 07o), "
                         "instead of the --stride grid")
    ap.add_argument("--no-resume", action="store_true", help="re-segment frames already in the cache")
    ap.add_argument("--limit", type=int, default=0, help="segment at most this many frames per camera")
    args = ap.parse_args(argv)
    if args.stride < 1:
        raise SystemExit("--stride must be at least 1")

    play_dir = args.play_dir
    exported = None
    if args.frames_from is not None:
        from nfl_gsplat.eval.silhouette import load_index

        try:
            exported = load_index(args.frames_from)["frames"]
        except (FileNotFoundError, ValueError) as exc:
            raise SetupError(str(exc)) from exc
    plan = {}
    for cam in args.cams:  # read every camera's boxes before loading a model: fail fast on bad input
        by_frame, stats = load_boxes(play_dir, cam, start=args.start, end=args.end,
                                     stride=1 if exported is not None else args.stride, min_box_px=args.min_box_px)
        if exported is not None:
            want = {int(f) for f in exported.get(cam, {})}
            if not want:
                raise SetupError(f"{args.frames_from} holds no {cam} frames; pass --cams with the cameras it has "
                                 f"({sorted(exported)})")
            by_frame = {f: v for f, v in by_frame.items() if f in want}
        plan[cam] = (by_frame, stats)
    model = build_model(args.model, args.model_id, args.device)
    cache = MaskCache(play_dir, model.name)
    print(f"mask model {model.name} on {args.device}; cache {cache.root}")

    total = {"frames": 0, "players": 0, "mask_px": 0, "unc_px": 0, "seconds": 0.0, "skipped": 0}
    for cam, (by_frame, stats) in plan.items():
        todo = sorted(by_frame)
        if not args.no_resume:
            done = set(cache.frames(cam))
            total["skipped"] += sum(1 for f in todo if f in done)
            todo = [f for f in todo if f not in done]
        if args.limit > 0:
            todo = todo[:args.limit]
        print(f"{cam}: {len(todo)} frames to segment ({len(by_frame)} on the grid; "
              f"{stats['small']} boxes under {args.min_box_px:g} px and {stats['duplicate']} duplicate-id "
              "boxes left out)")
        if not todo:
            continue
        t_cam, n_cam = time.perf_counter(), 0
        for frame, rgb in iter_frames(play_dir / f"{cam}.mp4", todo):
            pids, boxes = by_frame[frame]
            t0 = time.perf_counter()
            masks = mask_models.segment_frame(model, rgb, boxes, pids)
            total["seconds"] += time.perf_counter() - t0
            cache.write(FrameMasks(cam=cam, frame=frame, shape=rgb.shape[:2], model=model.name, masks=masks))
            n_cam += 1
            total["frames"] += 1
            total["players"] += len(masks)
            for m in masks.values():
                total["mask_px"] += int(m.mask.sum())
                total["unc_px"] += int(m.uncertain.sum()) if m.uncertain is not None else 0
            if n_cam % 25 == 0 or n_cam == len(todo):
                dt = time.perf_counter() - t_cam
                print(f"  {cam} frame {frame}: {n_cam}/{len(todo)} ({dt / n_cam:.2f} s/frame)", flush=True)

    n = total["frames"]
    claimed = total["mask_px"] + total["unc_px"]
    print(f"done: {n} frames written, {total['skipped']} already cached")
    if n:
        print(f"  players per frame {total['players'] / n:.1f}; model time {total['seconds'] / n:.3f} s/frame; "
              f"uncertain {100.0 * total['unc_px'] / max(claimed, 1):.1f}% of claimed pixels "
              f"({total['unc_px']} of {claimed})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
