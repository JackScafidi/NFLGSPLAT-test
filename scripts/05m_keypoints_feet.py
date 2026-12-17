"""05m (feet): heel and toe keypoints per tracked box (RTMW whole-body, top-down).

WHY. 05m's YOLOv8-pose gives COCO-17, which stops at the ankle: a planted
heel and the foot's yaw can't be seen, so the fitter guesses them. A
COCO-WholeBody model adds big toe, small toe and heel per foot (indices
17-22). This stage is optional; it adds a file and changes nothing else.

WHAT. For each camera, reads the video frame by frame and runs a top-down
whole-body model (RTMW ONNX export, onnxruntime) on every tracked box of
that frame (tracks.parquet, read with 05m's helpers), so each detection
already carries its global player id. Each foot is kept only if it passes
``pose.wholebody.foot_consistency`` (plausible against the same model's knee
and ankle) and, unless --no-reference-check, if the model's ankle agrees
with 05m's ankle for the same player and frame (a crop that locked onto a
neighbour's legs fails). Writes ``<play>/keypoints_2d_feet.parquet``
(frame, cam, global_player_id, joint 17-22, x, y, conf), atomically.
--also-body also writes the model's COCO-17 body points to
``<play>/keypoints_2d_wholebody_body.parquet`` to compare with 05m.

USAGE (smplx312 environment, with onnxruntime-gpu):
  python scripts/05m_keypoints_feet.py --play-dir data/all22/<game>/play_001
  python scripts/05m_keypoints_feet.py --play-dir ... --model <folder or end2end.onnx> --limit 60
"""
from __future__ import annotations

import argparse
import importlib.util
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from nfl_gsplat import settings
from nfl_gsplat.errors import SetupError
from nfl_gsplat.pose import wholebody as wb
from nfl_gsplat.utils.io import atomic_write_bytes
from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)

_spec = importlib.util.spec_from_file_location("keypoints_2d_05m", Path(__file__).with_name("05m_keypoints_2d.py"))
k05m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(k05m)

FEET_FILE = "keypoints_2d_feet.parquet"
BODY_FILE = "keypoints_2d_wholebody_body.parquet"
MIN_BOX_PX = 4.0


def default_model() -> Path:
    """Where the default RTMW export is unzipped: ``<data_root>/models/rtmw/<name>``."""
    return settings.get().data_root / "models" / "rtmw" / wb.DEFAULT_MODEL_NAME


def reference_lookup(kdf: pd.DataFrame) -> dict:
    """``{(frame, cam, pid): (xy [17, 2], conf [17])}`` from 05m's
    keypoints_2d.parquet (joints it lacks stay at conf 0)."""
    need = {"frame", "cam", "global_player_id", "joint", "x", "y", "conf"}
    missing = need - set(kdf.columns)
    if missing:
        raise SetupError(f"keypoints_2d.parquet lacks columns {sorted(missing)}; rerun 05m_keypoints_2d.py")
    out = {}
    for key, g in kdf.groupby(["frame", "cam", "global_player_id"], sort=False):
        xy = np.zeros((17, 2))
        conf = np.zeros(17)
        j = g["joint"].to_numpy(int)
        ok = (j >= 0) & (j < 17)
        xy[j[ok]] = g[["x", "y"]].to_numpy(float)[ok]
        conf[j[ok]] = g["conf"].to_numpy(float)[ok]
        out[(int(key[0]), str(key[1]), int(key[2]))] = (xy, conf)
    return out


def frame_rows(frame, cam, pids, kpts, scores, *, check: wb.FootCheck, reference: dict | None,
               stats: Counter, also_body: bool = False) -> tuple[list, list]:
    """Feet rows (and, with ``also_body``, COCO-17 body rows) for the
    whole-body detections ``kpts [N, 133, 2]``, ``scores [N, 133]`` of the
    tracked players ``pids [N]`` in one camera frame. ``stats`` counts boxes,
    sides kept, sides failing the consistency check and sides vetoed by 05m."""
    feet, body = [], []
    if not len(pids):
        return feet, body
    kpts = np.asarray(kpts, float)
    scores = np.asarray(scores, float)
    sides = wb.foot_consistency(kpts, scores, check)                         # [N, 2]
    has_foot = (scores[:, list(wb.FOOT_IDS)] >= check.min_conf).reshape(-1, 2, 3).any(-1)
    point_conf = scores[:, list(wb.FOOT_IDS)] >= check.min_conf              # [N, 6]
    for n, pid in enumerate(pids):
        pid = int(pid)
        ok = sides[n].copy()
        stats["boxes"] += 1
        stats["sides_no_foot"] += int((~has_foot[n]).sum())
        stats["sides_inconsistent"] += int((has_foot[n] & ~ok).sum())
        if reference is not None:
            ref = reference.get((int(frame), str(cam), pid))
            if ref is None:
                stats["boxes_without_reference"] += 1
            else:
                agree = wb.agrees_with_reference(kpts[n], scores[n], ref[0], ref[1], min_conf=check.min_conf)
                stats["sides_vetoed_by_05m"] += int((ok & ~agree).sum())
                ok &= agree
        stats["sides_kept"] += int(ok.sum())
        keep = point_conf[n] & np.repeat(ok, 3)
        feet.extend(wb.foot_rows(frame, cam, pid, kpts[n], scores[n], keep))
        if also_body:
            body.extend(wb.body_rows(frame, cam, pid, kpts[n], scores[n]))
    return feet, body


def usable_boxes(boxes, pids) -> tuple[np.ndarray, np.ndarray]:
    """Drop degenerate track boxes (narrower or shorter than ``MIN_BOX_PX``)."""
    boxes = np.asarray(boxes, float).reshape(-1, 4)
    ok = ((boxes[:, 2] - boxes[:, 0]) >= MIN_BOX_PX) & ((boxes[:, 3] - boxes[:, 1]) >= MIN_BOX_PX)
    return boxes[ok], np.asarray(pids)[ok]


def write_parquet_atomic(rows, out: Path) -> pd.DataFrame:
    """Write ``rows`` (``wb.COLUMNS``) to ``out`` through a temporary file
    (``utils.io.atomic_write_bytes``), so a crash never leaves a half-written table."""
    out = Path(out)
    df = pd.DataFrame(rows, columns=list(wb.COLUMNS))
    df = df.astype({"frame": "int64", "global_player_id": "int64", "joint": "int64",
                    "x": "float64", "y": "float64", "conf": "float64"})
    atomic_write_bytes(out, df.to_parquet(index=False))
    return df


def default_keypoints(play_dir: Path) -> Path:
    """The keypoint table the fits read: the per-play fine-tuned detector's (09h,
    keypoints_2d_ft2.parquet) when it exists, else 05m's, as pipeline_play.sh chooses."""
    ft2 = Path(play_dir) / "keypoints_2d_ft2.parquet"
    return ft2 if ft2.is_file() else Path(play_dir) / "keypoints_2d.parquet"


def missing_videos(play_dir: Path, cams) -> list[Path]:
    """The ``<cam>.mp4`` files of ``cams`` that are not in ``play_dir``."""
    return [Path(play_dir) / f"{c}.mp4" for c in cams if not (Path(play_dir) / f"{c}.mp4").exists()]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--model", type=Path, default=None,
                    help=f"unzipped MMPose ONNX SDK folder or its end2end.onnx "
                         f"(default <data_root>/models/rtmw/{wb.DEFAULT_MODEL_NAME})")
    ap.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    ap.add_argument("--channel-order", choices=("rgb", "bgr"), default=None,
                    help="override the colour order read from the export's pipeline.json")
    ap.add_argument("--padding", type=float, default=wb.BOX_PADDING, help="box growth before the crop")
    ap.add_argument("--batch", type=int, default=32, help="crops per model call")
    ap.add_argument("--cams", nargs="+", default=["sideline", "endzone"])
    ap.add_argument("--limit", type=int, default=0, help="frames per camera (0 = all)")
    ap.add_argument("--min-conf", type=float, default=wb.FootCheck.min_conf)
    ap.add_argument("--reference", type=Path, default=None,
                    help="05m's keypoints for the ankle cross-check (default keypoints_2d_ft2.parquet when it "
                         "exists, else keypoints_2d.parquet, as pipeline_play.sh's fits)")
    ap.add_argument("--no-reference-check", action="store_true",
                    help="keep feet without comparing the model's ankles with 05m's")
    ap.add_argument("--also-body", action="store_true", help=f"also write <play-dir>/{BODY_FILE}")
    ap.add_argument("--out", type=Path, default=None, help=f"default <play-dir>/{FEET_FILE}")
    args = ap.parse_args(argv)

    import cv2

    P = args.play_dir
    missing = missing_videos(P, args.cams)
    if missing:
        raise SystemExit(f"{', '.join(map(str, missing))} missing: put the clip in the play directory, "
                         "or leave that camera out with --cams")
    reference = None
    if not args.no_reference_check:
        ref_path = args.reference or default_keypoints(P)
        if not ref_path.is_file():
            raise SystemExit(f"{ref_path} is missing: run scripts/05m_keypoints_2d.py first, or pass "
                             "--no-reference-check to keep feet without the ankle cross-check.")
        reference = reference_lookup(pd.read_parquet(ref_path))
    check = wb.FootCheck(min_conf=args.min_conf)
    model = wb.TopDownWholebody.from_onnx(args.model or default_model(), device=args.device,
                                          channel_order=args.channel_order, padding=args.padding,
                                          max_batch=args.batch)
    _LOG.info("model input %s (w, h), %s, batch %d", model.input_wh, "RGB" if model.to_rgb else "BGR",
              model.max_batch)
    df = k05m.load_tracks(P)
    feet_rows, body_rows = [], []
    stats = Counter()
    t0 = time.time()
    for cam in args.cams:
        video = P / f"{cam}.mp4"
        by_frame = {int(f): g for f, g in df[df["cam"] == cam].groupby("frame")}
        cap = cv2.VideoCapture(str(video))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if args.limit:
            n = min(n, args.limit)
        for f in range(n):
            ok, bgr = cap.read()
            if not ok:
                break
            g = by_frame.get(f)
            if g is None or not len(g):
                continue
            boxes, pids = usable_boxes(*k05m.frame_boxes(g))
            if not len(boxes):
                continue
            kpts, scores = model(bgr, boxes)
            fr, br = frame_rows(f, cam, pids, kpts, scores, check=check, reference=reference,
                                stats=stats, also_body=args.also_body)
            feet_rows += fr
            body_rows += br
        cap.release()
        _LOG.info("%s: %d boxes so far, %.0f s", cam, stats["boxes"], time.time() - t0)
    out = args.out or P / FEET_FILE
    kdf = write_parquet_atomic(feet_rows, out)
    sides = 2 * stats["boxes"]
    print(f"feet: {len(kdf)} points, {stats['sides_kept']} of {sides} feet kept "
          f"({stats['sides_no_foot']} without a confident point, {stats['sides_inconsistent']} implausible, "
          f"{stats['sides_vetoed_by_05m']} disagreeing with 05m's ankle; "
          f"{stats['boxes_without_reference']} boxes had no 05m keypoints) -> {out} ({time.time() - t0:.0f} s)")
    if args.also_body:
        bout = P / BODY_FILE
        bdf = write_parquet_atomic(body_rows, bout)
        print(f"whole-body COCO-17: {len(bdf) // 17} person-frames -> {bout}")


if __name__ == "__main__":
    main()
