"""Heel and toe keypoints from a top-down COCO-WholeBody model (RTMW).

WHY. The 2-D detector (05m, YOLOv8-pose) gives COCO-17: the ankle is the
lowest point it sees. A foot's yaw and pitch, and whether the heel is down,
are unobserved, so the fitter can only guess them. COCO-WholeBody adds six
foot points (indices 17-22): big toe, small toe and heel per foot.

WHAT. Constants for the 133-point layout, the rows of
``<play>/keypoints_2d_feet.parquet`` (``foot_rows``), a pure-numpy
plausibility gate for a detected foot against the same model's knee and
ankle (``foot_consistency``), a cross-check against 05m's ankles
(``agrees_with_reference``) and ``TopDownWholebody``, which runs an RTMW /
DWPose ONNX model on the tracked boxes with onnxruntime (imported only when
a model is loaded, so nothing else in the package needs it).

The pre- and post-processing follow MMPose's top-down SimCC pipeline:
box -> centre and size, size x 1.25, widened or heightened to the model's
aspect ratio, an affine crop to the input size, mean/std normalisation, then
the arg-max of each 1-D SimCC distribution divided by the split ratio, and
as the score the smaller of the two axis maxima (MMPose's
``get_simcc_maximum``).
"""
from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nfl_gsplat.errors import SetupError

# --- COCO-WholeBody layout (MMPose configs/_base_/datasets/coco_wholebody.py)
N_WHOLEBODY = 133
BODY_IDS = tuple(range(17))                 # 0-16: identical to COCO-17
L_BIG_TOE, L_SMALL_TOE, L_HEEL = 17, 18, 19
R_BIG_TOE, R_SMALL_TOE, R_HEEL = 20, 21, 22
FOOT_IDS = (L_BIG_TOE, L_SMALL_TOE, L_HEEL, R_BIG_TOE, R_SMALL_TOE, R_HEEL)
FOOT_NAMES = {L_BIG_TOE: "left_big_toe", L_SMALL_TOE: "left_small_toe", L_HEEL: "left_heel",
              R_BIG_TOE: "right_big_toe", R_SMALL_TOE: "right_small_toe", R_HEEL: "right_heel"}
FACE_IDS = tuple(range(23, 91))
LEFT_HAND_IDS = tuple(range(91, 112))
RIGHT_HAND_IDS = tuple(range(112, 133))
COCO_L_KNEE, COCO_R_KNEE, COCO_L_ANKLE, COCO_R_ANKLE = 13, 14, 15, 16

# side -> (ankle, knee, (big toe, small toe, heel)); index 0 = L, 1 = R
SIDES = ((COCO_L_ANKLE, COCO_L_KNEE, (L_BIG_TOE, L_SMALL_TOE, L_HEEL)),
         (COCO_R_ANKLE, COCO_R_KNEE, (R_BIG_TOE, R_SMALL_TOE, R_HEEL)))

# same columns as 05m's keypoints_2d.parquet
COLUMNS = ("frame", "cam", "global_player_id", "joint", "x", "y", "conf")

# MMPose RTMPose / RTMW data_preprocessor (ImageNet mean/std, RGB order)
IMAGENET_MEAN = (123.675, 116.28, 103.53)
IMAGENET_STD = (58.395, 57.12, 57.375)
SIMCC_SPLIT_RATIO = 2.0
BOX_PADDING = 1.25

# The ONNX SDK export the feet stage expects by default (MMPose model zoo,
# projects/rtmpose/README.md, "Cocktail14"): RTMW-l, 384x288, COCO-WholeBody
# val AP 70.1 whole / 79.3 foot (arXiv 2407.08634 table 2).
DEFAULT_MODEL_NAME = "rtmw-dw-x-l_simcc-cocktail14_270e-384x288"
DEFAULT_MODEL_URL = ("https://download.openmmlab.com/mmpose/v1/projects/rtmw/onnx_sdk/"
                     "rtmw-dw-x-l_simcc-cocktail14_270e-384x288_20231122.zip")


def _check_shapes(kpts, scores):
    kpts = np.asarray(kpts, float)
    scores = np.asarray(scores, float)
    if kpts.shape[-2:] != (N_WHOLEBODY, 2) or scores.shape != kpts.shape[:-1]:
        raise ValueError(f"expected keypoints [..., {N_WHOLEBODY}, 2] and scores [..., {N_WHOLEBODY}], "
                         f"got {kpts.shape} and {scores.shape}")
    return kpts, scores


def _rows(frame, cam, pid, kpts, scores, ids, keep):
    kpts, scores = _check_shapes(kpts, scores)
    if keep is None:
        keep = np.ones(len(ids), bool)
    keep = np.asarray(keep, bool)
    if keep.shape != (len(ids),):
        raise ValueError(f"keep must have shape ({len(ids)},), got {keep.shape}")
    conf = np.clip(scores, 0.0, 1.0)      # SimCC maxima are unnormalised; 05m's conf is in [0, 1]
    return [(int(frame), str(cam), int(pid), int(j), float(kpts[j, 0]), float(kpts[j, 1]), float(conf[j]))
            for j, k in zip(ids, keep) if k]


def foot_rows(frame, cam, pid, kpts133, scores133, keep=None) -> list[tuple]:
    """Rows of ``keypoints_2d_feet.parquet`` (``COLUMNS``) for one person: one
    per foot point (``FOOT_IDS`` order) where ``keep [6]`` is true (all when None).
    ``joint`` is the COCO-WholeBody index, so 17-22; ``conf`` the model's
    score clipped to [0, 1]."""
    return _rows(frame, cam, pid, kpts133, scores133, FOOT_IDS, keep)


def body_rows(frame, cam, pid, kpts133, scores133) -> list[tuple]:
    """The whole-body model's own COCO-17 body points as 05m-style rows, for
    comparing it with YOLOv8-pose on the same boxes."""
    return _rows(frame, cam, pid, kpts133, scores133, BODY_IDS, None)


# --- plausibility of a detected foot ------------------------------------------------------------

@dataclass(frozen=True)
class FootCheck:
    """Limits for ``foot_consistency``, in units of the shin (knee-to-ankle
    distance in pixels, as seen). Adult proportions (fractions of stature H):
    shin ~0.25 H, ankle to toe tip ~0.12 H (0.47 shin), heel to ankle centre
    ~0.06 H (0.24 shin), foot breadth ~0.055 H (0.22 shin). Projection only
    shortens the foot or the shin; the upper limits leave room for a
    foreshortened shin."""
    min_conf: float = 0.3            # a point below this is neither checked nor kept
    min_shin_px: float = 6.0         # shorter shins can't scale the test (knee on the ankle)
    max_toe_shin: float = 1.0        # |toe - ankle| <= 1.0 shin
    max_heel_shin: float = 0.6       # |heel - ankle| <= 0.6 shin
    max_toe_spread_shin: float = 0.5  # |big toe - small toe| <= 0.5 shin
    min_foot_shin: float = 0.15      # heel-toe shorter than this (foot end-on): skip the order test
    behind_tol_shin: float = 0.15    # slack for "heel behind ankle, toe in front of it"
    min_ankle_gap_shin: float = 0.2  # ankles closer than this: skip the left/right swap test


def foot_consistency(kpts133, scores133, check: FootCheck = FootCheck()) -> np.ndarray:
    """``bool [..., 2]`` (left, right): is each detected foot plausible against
    the same detection's knee and ankle?

    A side passes when its knee and ankle are confident, the shin is at least
    ``min_shin_px`` long, and every confident foot point of that side
    - is within ``max_toe_shin`` / ``max_heel_shin`` shins of its ankle;
    - (toes) are within ``max_toe_spread_shin`` of each other;
    - lies along the foot so that the ankle is not behind the heel and the
      toes are not behind the ankle (projections onto the heel-to-toe
      direction, skipped when the foot points at the camera);
    - (heel) is nearer its own ankle than the other ankle (catches feet
      swapped between the legs; skipped when the ankles nearly touch).
    A side with no confident foot point fails: there is nothing to keep.
    Unverifiable sides fail rather than pass."""
    kpts, scores = _check_shapes(kpts133, scores133)
    lead = kpts.shape[:-2]
    kpts = kpts.reshape(-1, N_WHOLEBODY, 2)
    scores = scores.reshape(-1, N_WHOLEBODY)
    conf = scores >= check.min_conf
    out = np.zeros((len(kpts), 2), bool)
    for side, (ankle, knee, (big, small, heel)) in enumerate(SIDES):
        other_ankle = SIDES[1 - side][0]
        a = kpts[:, ankle]
        shin = np.linalg.norm(kpts[:, knee] - a, axis=-1)
        ok = conf[:, ankle] & conf[:, knee] & (shin >= check.min_shin_px)
        shin = np.maximum(shin, 1e-9)
        any_foot = conf[:, big] | conf[:, small] | conf[:, heel]
        ok &= any_foot

        def dist(j, ref=a):
            return np.linalg.norm(kpts[:, j] - ref, axis=-1) / shin

        for j, limit in ((big, check.max_toe_shin), (small, check.max_toe_shin), (heel, check.max_heel_shin)):
            ok &= ~conf[:, j] | (dist(j) <= limit)
        both_toes = conf[:, big] & conf[:, small]
        ok &= ~both_toes | (dist(big, kpts[:, small]) <= check.max_toe_spread_shin)

        # heel -> toe order
        n_toe = conf[:, big].astype(float) + conf[:, small]
        toe = (kpts[:, big] * conf[:, big, None] + kpts[:, small] * conf[:, small, None]) \
            / np.maximum(n_toe, 1)[:, None]
        h = kpts[:, heel]
        d = toe - h
        length = np.linalg.norm(d, axis=-1)
        order = conf[:, heel] & (n_toe > 0) & (length >= check.min_foot_shin * shin)
        u = d / np.maximum(length, 1e-9)[:, None]
        tol = check.behind_tol_shin * shin
        ankle_ahead_of_heel = np.einsum("nk,nk->n", a - h, u) >= -tol
        toe_ahead_of_ankle = np.einsum("nk,nk->n", toe - a, u) >= -tol
        ok &= ~order | (ankle_ahead_of_heel & toe_ahead_of_ankle)

        # heel belongs to this leg
        b = kpts[:, other_ankle]
        swap_test = conf[:, heel] & conf[:, other_ankle] \
            & (np.linalg.norm(b - a, axis=-1) >= check.min_ankle_gap_shin * shin)
        ok &= ~swap_test | (dist(heel) <= dist(heel, b))
        out[:, side] = ok
    return out.reshape(*lead, 2)


def foot_keep_mask(kpts133, scores133, check: FootCheck = FootCheck()) -> np.ndarray:
    """``bool [..., 6]`` in ``FOOT_IDS`` order: the point is confident and its
    side passed ``foot_consistency``."""
    kpts, scores = _check_shapes(kpts133, scores133)
    sides = foot_consistency(kpts, scores, check)
    point_conf = scores[..., list(FOOT_IDS)] >= check.min_conf
    return point_conf & np.repeat(sides, 3, axis=-1)


def agrees_with_reference(kpts133, scores133, ref_xy17, ref_conf17, *, min_conf: float = 0.3,
                          max_shin_frac: float = 0.35) -> np.ndarray:
    """``bool [2]`` (left, right): the whole-body model's ankle is within
    ``max_shin_frac`` shins of 05m's ankle for the same player and frame.

    Top-down on a tracked box trusts the box; in a pile the crop can lock
    onto the neighbour's legs. 05m assigned its detection to this track by
    IoU, so a disagreement means one of the two is on someone else. A side
    whose ankle either model lacks (or whose shin can't be measured) has no
    evidence against it and passes: ``foot_consistency`` already demands
    the whole-body ankle and knee."""
    kpts, scores = _check_shapes(kpts133, scores133)
    if kpts.ndim != 2:
        raise ValueError("agrees_with_reference takes one person's keypoints [133, 2]")
    ref_xy = np.asarray(ref_xy17, float)
    ref_c = np.asarray(ref_conf17, float)
    if ref_xy.shape != (17, 2) or ref_c.shape != (17,):
        raise ValueError(f"reference must be COCO-17 [17, 2] and [17], got {ref_xy.shape} and {ref_c.shape}")
    out = np.ones(2, bool)
    for side, (ankle, knee, _) in enumerate(SIDES):
        if scores[ankle] < min_conf or scores[knee] < min_conf or ref_c[ankle] < min_conf:
            continue
        shin = np.linalg.norm(kpts[knee] - kpts[ankle])
        if shin <= 0:
            continue
        out[side] = np.linalg.norm(kpts[ankle] - ref_xy[ankle]) <= max_shin_frac * shin
    return out


# --- top-down inference --------------------------------------------------------------------------

def box_center_scale(box, input_wh, padding: float = BOX_PADDING) -> tuple[np.ndarray, np.ndarray]:
    """``(centre [2], size [2])`` of the crop for an ``x1 y1 x2 y2`` box: the
    box grown by ``padding`` and then widened or heightened (never shrunk) to
    the model's ``w / h`` aspect ratio."""
    x1, y1, x2, y2 = (float(v) for v in box)
    center = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
    w, h = (x2 - x1) * padding, (y2 - y1) * padding
    aspect = input_wh[0] / input_wh[1]
    if w > h * aspect:
        h = w / aspect
    else:
        w = h * aspect
    return center, np.array([w, h])


def crop_affine(center, size, input_wh) -> np.ndarray:
    """2x3 matrix taking image pixels into the ``input_wh`` crop of the box
    ``center +- size / 2`` (no rotation; the same pixel convention as
    MMPose's ``get_warp_matrix``)."""
    s = input_wh[0] / size[0]
    return np.array([[s, 0.0, input_wh[0] / 2 - s * center[0]],
                     [0.0, s, input_wh[1] / 2 - s * center[1]]])


def simcc_decode(simcc_x, simcc_y, split_ratio: float = SIMCC_SPLIT_RATIO) -> tuple[np.ndarray, np.ndarray]:
    """``(locs [N, K, 2] in crop pixels, scores [N, K])`` from SimCC outputs
    ``[N, K, W * split]`` and ``[N, K, H * split]``. Score = min of the two
    axis maxima; a non-positive score gets location -1 (MMPose's convention)."""
    sx = np.asarray(simcc_x, np.float32)
    sy = np.asarray(simcc_y, np.float32)
    if sx.ndim != 3 or sy.ndim != 3 or sx.shape[:2] != sy.shape[:2]:
        raise ValueError(f"SimCC outputs must be [N, K, bins] with matching N, K; got {sx.shape}, {sy.shape}")
    locs = np.stack([sx.argmax(-1), sy.argmax(-1)], axis=-1).astype(np.float64) / split_ratio
    vals = np.minimum(sx.max(-1), sy.max(-1)).astype(np.float64)
    locs[vals <= 0] = -1
    return locs, vals


Runner = Callable[[np.ndarray], Sequence[np.ndarray]]


class TopDownWholebody:
    """A top-down COCO-WholeBody model (RTMW, DWPose) run on given boxes.

    ``runner`` takes a float32 batch ``[B, 3, H, W]`` and returns the two
    SimCC outputs; ``from_onnx`` builds one from an MMPose ONNX SDK export
    with onnxruntime. Tests pass a fake runner.

    Call with a BGR frame (as cv2 reads it) and ``boxes [N, 4]``; returns
    ``(keypoints [N, 133, 2] in frame pixels, scores [N, 133])``."""

    def __init__(self, runner: Runner, input_wh: tuple[int, int], *, to_rgb: bool,
                 mean: Sequence[float] = IMAGENET_MEAN, std: Sequence[float] = IMAGENET_STD,
                 padding: float = BOX_PADDING, split_ratio: float = SIMCC_SPLIT_RATIO, max_batch: int = 32):
        if max_batch < 1:
            raise ValueError("max_batch must be >= 1")
        self.runner = runner
        self.input_wh = (int(input_wh[0]), int(input_wh[1]))
        self.to_rgb = bool(to_rgb)
        self.mean = np.asarray(mean, np.float32)
        self.std = np.asarray(std, np.float32)
        self.padding = float(padding)
        self.split_ratio = float(split_ratio)
        self.max_batch = int(max_batch)

    def crop(self, image_bgr: np.ndarray, box) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """``(input [3, H, W] float32, centre, size)`` for one box."""
        import cv2
        center, size = box_center_scale(box, self.input_wh, self.padding)
        m = crop_affine(center, size, self.input_wh)
        img = cv2.warpAffine(image_bgr, m, self.input_wh, flags=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        if self.to_rgb:
            img = img[..., ::-1]
        img = (img.astype(np.float32) - self.mean) / self.std
        return np.ascontiguousarray(img.transpose(2, 0, 1)), center, size

    def _split_outputs(self, outputs) -> tuple[np.ndarray, np.ndarray]:
        if len(outputs) != 2:
            raise SetupError(f"expected a SimCC model with two outputs (simcc_x, simcc_y), got {len(outputs)}. "
                             "Use an RTMPose / RTMW / DWPose top-down export, not RTMO or a heatmap model.")
        a, b = (np.asarray(o) for o in outputs)
        wx = round(self.input_wh[0] * self.split_ratio)
        hy = round(self.input_wh[1] * self.split_ratio)
        if a.shape[-1] == hy and b.shape[-1] == wx and wx != hy:
            a, b = b, a
        if a.shape[-1] != wx or b.shape[-1] != hy:
            raise SetupError(f"SimCC outputs have {a.shape[-1]} and {b.shape[-1]} bins; an input of "
                             f"{self.input_wh} with split ratio {self.split_ratio} needs {wx} and {hy}.")
        return a, b

    def __call__(self, image_bgr: np.ndarray, boxes) -> tuple[np.ndarray, np.ndarray]:
        boxes = np.asarray(boxes, float).reshape(-1, 4)
        if image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
            raise ValueError(f"expected an H x W x 3 BGR image, got {image_bgr.shape}")
        if not len(boxes):
            return np.zeros((0, N_WHOLEBODY, 2)), np.zeros((0, N_WHOLEBODY))
        crops = [self.crop(image_bgr, b) for b in boxes]
        kpts, scores = [], []
        for i in range(0, len(crops), self.max_batch):
            chunk = crops[i:i + self.max_batch]
            batch = np.stack([c[0] for c in chunk])
            sx, sy = self._split_outputs(self.runner(batch))
            if sx.shape[0] != len(chunk):
                raise SetupError(f"model returned {sx.shape[0]} results for a batch of {len(chunk)}")
            locs, vals = simcc_decode(sx, sy, self.split_ratio)
            center = np.stack([c[1] for c in chunk])[:, None, :]
            size = np.stack([c[2] for c in chunk])[:, None, :]
            xy = locs / np.asarray(self.input_wh, float) * size + center - size / 2
            xy[locs < 0] = np.nan
            kpts.append(xy)
            scores.append(vals)
        kpts = np.concatenate(kpts)
        scores = np.concatenate(scores)
        if kpts.shape[1] != N_WHOLEBODY:
            raise SetupError(f"model has {kpts.shape[1]} keypoints, not the {N_WHOLEBODY} of COCO-WholeBody. "
                             "Use an RTMW or DWPose whole-body export.")
        scores = np.where(np.isfinite(kpts).all(-1), scores, 0.0)
        return np.nan_to_num(kpts, nan=-1.0), scores

    @classmethod
    def from_onnx(cls, model, *, device: str = "cuda", channel_order: str | None = None,
                  padding: float = BOX_PADDING, max_batch: int = 32) -> TopDownWholebody:
        """Load an MMPose ONNX SDK export (``end2end.onnx``, with
        ``pipeline.json`` beside it) with onnxruntime.

        ``model`` is the ``.onnx`` file or the unzipped SDK folder. The input
        size is read from the ONNX input; the colour order from
        ``pipeline.json`` unless ``channel_order`` ("rgb" / "bgr") is given.
        ``device`` "cuda" demands the CUDA execution provider and fails if
        onnxruntime would run on the CPU instead."""
        onnx_path = resolve_onnx(model)
        sdk = read_sdk_pipeline(onnx_path.parent / "pipeline.json")
        if channel_order is None:
            if sdk.get("to_rgb") is None:
                raise SetupError(f"no pipeline.json with a Normalize step beside {onnx_path}, so the colour "
                                 "order is unknown. Unzip the whole SDK archive, or pass --channel-order rgb "
                                 "(MMPose's RTMW configs train with bgr_to_rgb=True).")
            to_rgb = bool(sdk["to_rgb"])
        elif channel_order in ("rgb", "bgr"):
            to_rgb = channel_order == "rgb"
        else:
            raise ValueError(f"channel_order must be 'rgb' or 'bgr', got {channel_order!r}")
        session = _ort_session(onnx_path, device)
        inp = session.get_inputs()[0]
        shape = list(inp.shape)
        if len(shape) != 4 or not all(isinstance(v, int) for v in shape[2:]):
            raise SetupError(f"{onnx_path}: expected a [B, 3, H, W] input with a fixed H and W, got {shape}")
        input_wh = (shape[3], shape[2])
        if sdk.get("input_wh") and tuple(sdk["input_wh"]) != input_wh:
            raise SetupError(f"{onnx_path}: ONNX input is {input_wh} (w, h) but pipeline.json says "
                             f"{tuple(sdk['input_wh'])}")
        if isinstance(shape[0], int) and shape[0] == 1:
            max_batch = 1          # a static batch of one: the export can't batch
        names = [o.name for o in session.get_outputs()]

        def runner(batch):
            return session.run(names, {inp.name: batch.astype(np.float32, copy=False)})

        return cls(runner, input_wh, to_rgb=to_rgb, mean=sdk.get("mean", IMAGENET_MEAN),
                   std=sdk.get("std", IMAGENET_STD), padding=padding, max_batch=max_batch)


def _model_fix() -> str:
    return (f"Download {DEFAULT_MODEL_URL} (MMPose model zoo, projects/rtmpose/README.md), unzip it "
            f"under <data_root>/models/rtmw/ and pass the folder (or its end2end.onnx) with --model.")


def resolve_onnx(model) -> Path:
    """The ``.onnx`` file named by ``model``: the file itself, or the single
    ``end2end.onnx`` (else the single ``*.onnx``) under a folder."""
    p = Path(model)
    if p.is_file():
        if p.suffix.lower() != ".onnx":
            raise SetupError(f"{p} is not an .onnx file. {_model_fix()}")
        return p
    if not p.is_dir():
        raise SetupError(f"whole-body pose model not found at {p}. {_model_fix()}")
    found = sorted(p.rglob("end2end.onnx")) or sorted(p.rglob("*.onnx"))
    if len(found) != 1:
        raise SetupError(f"expected exactly one ONNX model under {p}, found {[str(f) for f in found]}. "
                         "Pass the .onnx file itself with --model.")
    return found[0]


def read_sdk_pipeline(path) -> dict:
    """What the feet stage needs from an MMPose/MMDeploy SDK ``pipeline.json``:
    ``to_rgb``, ``mean``, ``std`` (from the Normalize step) and ``input_wh``
    (from TopdownAffine). Missing file -> {}; keys it lacks are left out."""
    path = Path(path)
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict = {}

    def walk(node):
        if isinstance(node, dict):
            kind = node.get("type")
            if kind == "Normalize":
                if "to_rgb" in node:
                    out["to_rgb"] = bool(node["to_rgb"])
                if "mean" in node:
                    out["mean"] = tuple(float(v) for v in node["mean"])
                if "std" in node:
                    out["std"] = tuple(float(v) for v in node["std"])
            elif kind == "TopdownAffine" and "input_size" in node:
                out["input_wh"] = tuple(int(v) for v in node["input_size"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return out


def _ort_session(onnx_path: Path, device: str):
    try:
        import onnxruntime as ort
    except ImportError as e:
        raise SetupError("the feet stage needs onnxruntime: `pip install \"onnxruntime-gpu>=1.21,<1.27\"` "
                         "in the smplx312 environment (CUDA 12 builds, matching torch cu128), or "
                         "`pip install onnxruntime` for --device cpu.") from e
    if device == "cpu":
        providers = ["CPUExecutionProvider"]
    elif device == "cuda":
        if "CUDAExecutionProvider" not in ort.get_available_providers():
            raise SetupError("onnxruntime has no CUDAExecutionProvider: uninstall `onnxruntime` and install "
                             "`onnxruntime-gpu>=1.21,<1.27`, or run with --device cpu.")
        preload = getattr(ort, "preload_dlls", None)     # onnxruntime-gpu >= 1.21: CUDA/cuDNN DLLs from torch
        if preload is not None:
            preload()
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    else:
        raise ValueError(f"device must be 'cuda' or 'cpu', got {device!r}")
    session = ort.InferenceSession(str(onnx_path), providers=providers)
    if device == "cuda" and session.get_providers()[0] != "CUDAExecutionProvider":
        raise SetupError(f"onnxruntime fell back to {session.get_providers()} for {onnx_path.name}: the CUDA "
                         "provider failed to load (CUDA 12 / cuDNN 9 DLLs). `import torch` first or use "
                         "onnxruntime-gpu >= 1.21 (preload_dlls), or run with --device cpu.")
    return session
