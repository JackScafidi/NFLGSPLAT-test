"""Cache SMPL-X parameters for every tracked player across a range of frames.

Inference is the expensive stage -- a 0.69B network over thousands of crops --
so it is done ONCE and written to disk. Everything after it (shape fitting,
placement, compositing, rendering, smoothing) is cheap and can be re-run against
the cache without touching the GPU again.

Only frames whose camera VERIFIED are used. A frame with ``conf == 0`` has a
pose filled in from a neighbour, so placing a body through it would inherit a
guess that nothing downstream could detect.

Runs in the SMPL-X env (.venv-smplx).
"""
from __future__ import annotations

import argparse
import pickle
import shutil
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nfl_gsplat.calibration.cameras_io import load_camera_track
from nfl_gsplat.errors import SetupError
from nfl_gsplat.pose.pose_checkpoint import PoseCheckpoint, frame_key, frame_keys_of
from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)

CROP_W, CROP_H = 192, 256
MIN_BOX_W, MIN_BOX_H = 16, 32
# Frames per inference batch. Crops from several frames are pushed through
# together: the model's fixed overhead per call dominates at 20 crops.
FRAMES_PER_BATCH = 8


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--cam", default="sideline")
    ap.add_argument("--stride", type=int, default=6,
                    help="sample every Nth VERIFIED frame")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=10**9)
    ap.add_argument("--match-frames", type=Path, default=None,
                    help="restrict to frames already present in another pose "
                         "cache, so the two cameras can be fused")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--ids", type=int, nargs="*", default=None,
                    help="only these track ids (03e's new tracks): frames already cached are re-visited for them")
    ap.add_argument("--no-resume", dest="resume", action="store_false",
                    help="ignore an existing checkpoint and pose every frame "
                         "again (default: resume from it)")
    args = ap.parse_args()

    import cv2
    import pandas as pd

    from nfl_gsplat.pose.smplestx_infer import SMPLestXConfig, infer_crops
    from nfl_gsplat.utils.video import iter_frames

    play = args.play_dir
    track = load_camera_track(play / "cameras.npz")[args.cam]
    conf = np.asarray(track.conf)
    verified = [int(f) for f in np.flatnonzero(conf > 0)
                if args.start <= f < args.end]
    if args.match_frames is not None:
        # Fusing two views needs the SAME instants in both, and the two cameras
        # verify on different frames -- 816 sideline against 473 endzone, with
        # 364 in common. Striding each feed independently would land on almost
        # no shared frames, so the second camera follows the first's list.
        other = pickle.load(open(args.match_frames, "rb"))["frames"]
        wanted = set(verified) & set(int(f) for f in other)
        _LOG.info("%d verified frames; %d also posed in %s",
                  len(verified), len(wanted), args.match_frames.name)
    else:
        wanted = set(verified[::max(1, args.stride)])
        _LOG.info("%d verified frames in range; posing %d of them at stride %d",
                  len(verified), len(wanted), args.stride)
    if not wanted:
        raise SetupError(
            f"no {args.cam!r} frames to pose in [{args.start}, {args.end}). "
            f"Verified frames run "
            f"{int(np.flatnonzero(conf > 0).min())}..{int(np.flatnonzero(conf > 0).max())}"
            + (f", and none of them appear in {args.match_frames}."
               if args.match_frames is not None
               else f" and stride is {args.stride}."))

    tracks = pd.read_parquet(play / "tracks.parquet")
    cam_rows = tracks[(tracks["cam"] == args.cam) & (tracks["track_id"] >= 0)]
    # What each frame is posed FROM, today. A cached frame whose rows have since
    # changed (link or identity rewrote tracks.parquet) is posed again rather
    # than kept under ids that now name other players.
    current_keys = frame_keys_of(cam_rows)
    df = cam_rows[cam_rows["frame"].isin(wanted)]
    ids_ = set(int(v) for v in args.ids) if args.ids else None
    if ids_:
        df = df[df["track_id"].isin(ids_)]
        wanted = wanted & set(int(f) for f in df["frame"].unique())
        # The frame's key once these ids are posed, and what it must have been for
        # the rest of the frame to still be current: the same rows without them.
        rest_keys = frame_keys_of(cam_rows[cam_rows["frame"].isin(wanted)
                                           & ~cam_rows["track_id"].isin(ids_)])

    cfg = SMPLestXConfig()
    # RESUME. This run checkpoints every batch precisely because it is long, but
    # writing a checkpoint nobody reads is half a feature: an interruption still
    # cost the whole run. Each batch is its own atomic shard (pose_checkpoint),
    # so an interruption costs at most the batch in flight, never the cache.
    ckpt = PoseCheckpoint(args.out, args.cam, args.stride)
    if args.resume:
        ckpt.load()
        if ids_:
            # per (frame, track) for a subset: a cached frame is done only where
            # every asked track is in it
            asked = df.groupby("frame")["track_id"].agg(lambda s: set(int(t) for t in s))
            done = {f for f in wanted if f in ckpt.frames
                    and asked.get(f, set()) <= set(ckpt.frames[f])}
        else:
            counts = ckpt.reconcile(current_keys)
            _LOG.info("checkpoint: %d frames checked against tracks.parquet, %d legacy, "
                      "%d dropped as stale", counts["kept"], counts["unchecked"],
                      counts["stale"] + counts["gone"])
            done = ckpt.done(wanted)
        wanted = wanted - done
        _LOG.info("resuming: %d frames already cached, %d still to pose",
                  len(done), len(wanted))
        if not wanted:
            ckpt.finish()          # fold any shards (and dropped frames) into the file
            _LOG.info("nothing left to do")
            return
    elif ckpt.shard_dir.is_dir():
        shutil.rmtree(ckpt.shard_dir)
    rows_by_frame = {int(f): g for f, g in df.groupby("frame", sort=False)}
    last_wanted = max(wanted, default=-1)
    batch_keys: dict[int, str] = {}
    pending_crops, pending_meta = [], []
    t0 = time.time()
    n_done = 0

    def _flush():
        """Pose the pending crops and write them, with every frame visited since the
        last flush, as one shard."""
        nonlocal pending_crops, pending_meta, batch_keys
        posed: dict[int, dict[int, dict]] = {}
        if not pending_crops:
            if batch_keys:
                ckpt.add_batch({}, batch_keys)
            batch_keys = {}
            return
        out = infer_crops(np.asarray(pending_crops, np.uint8),
                          np.asarray([m["bbox"] for m in pending_meta], float),
                          cfg)
        for i, meta in enumerate(pending_meta):
            posed.setdefault(meta["frame"], {})[meta["track_id"]] = {
                "betas": np.asarray(out["betas"][i], np.float32),
                "body_pose": np.asarray(out["body_pose"][i], np.float32),
                "global_orient": np.asarray(out["global_orient"][i], np.float32),
                "transl": np.asarray(out["transl"][i], np.float32),
                "bbox": np.asarray(meta["bbox"], np.float32),
                # The 2D joints, in ORIGINAL-frame pixels. Cached because
                # placement from a single pixel -- the box's bottom-centre --
                # throws away ~22 observations per view, and it is depth that
                # a foot point cannot carry: measured on play_001, 2.2 m of the
                # 2.9 m cross-camera error lies along the viewing rays, which
                # is exactly what triangulating two views constrains.
                "joints2d": np.asarray(out["joints2d"][i], np.float32),
                "joints3d_cam": np.asarray(out["joints3d_cam"][i], np.float32),
            }
        frames_out = {}
        for f, by_tid in posed.items():
            # --ids adds tracks to a cached frame; a full run replaces the frame
            merged = dict(ckpt.frames.get(f, {})) if ids_ else {}
            merged.update(by_tid)
            frames_out[f] = merged
        args.out.parent.mkdir(parents=True, exist_ok=True)
        ckpt.add_batch(frames_out, batch_keys)
        pending_crops, pending_meta = [], []
        batch_keys = {}

    frames_in_batch = 0
    for idx, rgb in iter_frames(play / f"{args.cam}.mp4", stride=1):
        if idx > last_wanted:
            break                      # the rest of the video holds nothing asked for
        if idx not in wanted:
            continue
        h_img, w_img = rgb.shape[:2]
        rows = rows_by_frame.get(idx)
        if ids_:
            # The frame's key moves to today's only if the rest of it was posed
            # from today's boxes; otherwise the frame stays as checked as it was.
            if ckpt.keys.get(idx) == rest_keys.get(idx, frame_key(())):
                batch_keys[idx] = current_keys.get(idx, frame_key(()))
        else:
            batch_keys[idx] = current_keys.get(idx, frame_key(()))
        for r in (rows.itertuples() if rows is not None else ()):
            x1, y1 = max(0, int(r.bbox_x1)), max(0, int(r.bbox_y1))
            x2, y2 = min(w_img, int(r.bbox_x2)), min(h_img, int(r.bbox_y2))
            if x2 - x1 < MIN_BOX_W or y2 - y1 < MIN_BOX_H:
                continue
            pending_crops.append(cv2.resize(rgb[y1:y2, x1:x2], (CROP_W, CROP_H)))
            pending_meta.append({"frame": idx, "track_id": int(r.track_id),
                                 "bbox": [x1, y1, x2, y2]})
        frames_in_batch += 1
        n_done += 1
        if frames_in_batch >= FRAMES_PER_BATCH:
            _flush()
            frames_in_batch = 0
            rate = n_done / max(1e-6, time.time() - t0)
            _LOG.info("posed %d/%d frames (%.2f frames/s, %.0f s left)",
                      n_done, len(wanted), rate,
                      (len(wanted) - n_done) / max(1e-6, rate))
    _flush()

    ckpt.finish()
    n_poses = sum(len(v) for v in ckpt.frames.values())
    _LOG.info("wrote %s: %d frames, %d poses (%.0f s)", args.out, len(ckpt.frames),
              n_poses, time.time() - t0)


if __name__ == "__main__":
    main()
