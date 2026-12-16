"""The models that turn tracked boxes into per-player logit maps for ``person_masks``.

A mask model answers one question per frame: for each tracked box, the log-odds that each pixel of
a window around the box (the box padded by ``pad_window``) belongs to that box's player. Ownership
between players is then resolved once, by ``person_masks.exclusive_masks``, whichever model made
the logits, so two models' caches differ only in their logits.

SAM 2 (``Sam2BoxModel``) is the boundary model. It is run on CROPS, never on the whole frame:
SAM 2's transform resizes every image to a 1024 x 1024 square without keeping the aspect, and its
mask decoder works on a 256 x 256 grid, so on a 1920 x 1080 frame a 140 x 60 px player is about
33 x 8 logit cells before upsampling; limbs and the arm-torso gap smear away. A crop of side
``crop_px`` (768 by default) around a cluster of nearby players is upsampled to 1024 instead, about
2.5 x the frame's scale along x and 1.4 x along y, and every box in the cluster is decoded from that
crop's one image embedding. Clusters come from union-find on overlapping padded windows; clusters
that fit one crop together are merged, so a spread-out formation costs few encoder passes.

Mask R-CNN (``MaskRCNNModel``, torchvision, BSD-3) is the permissive cross-check. It detects rather
than being prompted, so its person detections are matched to the tracked boxes by box IoU (Hungarian
assignment); a tracked box with no match claims nothing. Its masks are 28 x 28 per instance pasted
into the box, so its boundaries are coarse; use it as a second opinion, not as the boundary truth.

Model weights are not in the repo: SAM 2 comes from the Hugging Face hub through the ``sam2``
package, Mask R-CNN from torchvision's own download. Both are imported only when a model is built,
so this module and its pure helpers need neither torch nor weights.
"""
from __future__ import annotations

import math
from typing import NamedTuple, Protocol

import numpy as np

from nfl_gsplat.errors import SetupError
from nfl_gsplat.segment.person_masks import UNCERTAIN_MARGIN, BoxMask, exclusive_masks

# Window around each box: the box padded on every side by this share of its height, at least
# MIN_PAD_PX. The pad lets a mask reach past a box that clips a hand or a foot.
WINDOW_MARGIN_FRAC: float = 0.15
MIN_PAD_PX: int = 6
# Extra context kept around a cluster's windows inside its SAM crop.
CROP_CONTEXT_PX: int = 16
# Logit given to "certainly not this player" (an unmatched box, a pixel outside a detection's mask).
NO_CLAIM_LOGIT: float = -20.0

SAM2_DEFAULT_ID: str = "facebook/sam2.1-hiera-large"
SAM2_INSTALL = ('pip install "sam2 @ git+https://github.com/facebookresearch/sam2" (plus huggingface_hub '
                "for the weights). Installing it on the PC is Jack's call: it pulls a CUDA build step "
                "into the smplx312 environment.")


class BoxLogits(NamedTuple):
    """One box's log-odds over its window: ``logit [h, w]`` float32 with its top-left pixel at image
    ``(x0, y0)``; ``score`` is the model's confidence in the whole mask (SAM's predicted IoU, Mask
    R-CNN's detection score, 0 for a box that claims nothing)."""
    x0: int
    y0: int
    logit: np.ndarray
    score: float = 1.0


class MaskModel(Protocol):
    """What ``segment_frame`` and scripts/05w need from a mask model."""
    name: str

    def logits(self, image: np.ndarray, boxes: np.ndarray) -> list[BoxLogits]:
        """``image`` uint8 RGB ``[H, W, 3]``; ``boxes`` float ``[N, 4]`` xyxy pixels. One ``BoxLogits``
        per box, in order, over ``pad_window(box)``."""
        ...


# ----------------------------------------------------------------------------- geometry (pure)

def pad_window(box, shape, *, margin_frac: float = WINDOW_MARGIN_FRAC,
               min_pad: int = MIN_PAD_PX) -> tuple[int, int, int, int]:
    """Integer window ``(x0, y0, x1, y1)`` (exclusive end) of ``box`` xyxy padded by
    ``max(min_pad, margin_frac * box height)`` on every side, clipped to the image ``shape`` (H, W).
    A box entirely outside the image gives an empty window (``x1 <= x0`` or ``y1 <= y0``)."""
    H, W = int(shape[0]), int(shape[1])
    x1, y1, x2, y2 = (float(v) for v in box)
    pad = max(float(min_pad), margin_frac * max(y2 - y1, 0.0))
    wx0 = min(max(int(math.floor(x1 - pad)), 0), W)
    wy0 = min(max(int(math.floor(y1 - pad)), 0), H)
    wx1 = max(min(int(math.ceil(x2 + pad)), W), 0)
    wy1 = max(min(int(math.ceil(y2 + pad)), H), 0)
    return wx0, wy0, wx1, wy1


def _overlap(a, b) -> bool:
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def _extent(windows, idx) -> tuple[int, int, int, int]:
    ws = [windows[i] for i in idx]
    return (int(min(w[0] for w in ws)), int(min(w[1] for w in ws)),
            int(max(w[2] for w in ws)), int(max(w[3] for w in ws)))


def cluster_windows(windows, *, crop_px: int | None = None, context: int = CROP_CONTEXT_PX) -> list[list[int]]:
    """Group window indices: windows that overlap (positive area) are in one cluster, transitively
    (union-find). With ``crop_px``, clusters whose joint extent plus ``context`` on each side still
    fits a ``crop_px`` square are then merged greedily, since they share one crop at no loss of scale.
    Empty windows are left out. Clusters and their members are returned sorted."""
    idx = [i for i, w in enumerate(windows) if w[2] > w[0] and w[3] > w[1]]
    parent = {i: i for i in idx}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a_pos, a in enumerate(idx):
        for b in idx[a_pos + 1:]:
            if _overlap(windows[a], windows[b]):
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
    groups: dict[int, list[int]] = {}
    for i in idx:
        groups.setdefault(find(i), []).append(i)
    clusters = [sorted(g) for g in groups.values()]
    if crop_px is not None:
        limit = int(crop_px) - 2 * int(context)
        ext = [_extent(windows, c) for c in clusters]
        while True:
            best = None
            for a in range(len(clusters)):
                for b in range(a + 1, len(clusters)):
                    ea, eb = ext[a], ext[b]
                    side = max(max(ea[2], eb[2]) - min(ea[0], eb[0]), max(ea[3], eb[3]) - min(ea[1], eb[1]))
                    if side <= limit and (best is None or side < best[0]):
                        best = (side, a, b)
            if best is None:
                break
            _, a, b = best
            ea, eb = ext[a], ext[b]
            clusters[a] = sorted(clusters[a] + clusters[b])
            ext[a] = (min(ea[0], eb[0]), min(ea[1], eb[1]), max(ea[2], eb[2]), max(ea[3], eb[3]))
            del clusters[b], ext[b]
    return sorted(clusters, key=lambda c: c[0])


def place_crop(extent, shape, *, crop_px: int, context: int = CROP_CONTEXT_PX) -> tuple[int, int, int, int]:
    """Crop ``(x0, y0, x1, y1)`` for a cluster whose windows span ``extent``: a square of side
    ``max(crop_px, extent + 2 * context)`` centred on the extent and shifted to lie inside the image.
    Where the side exceeds an image dimension the crop takes the whole of that dimension (the crop is
    then not square). The crop always contains ``extent`` (itself inside the image)."""
    H, W = int(shape[0]), int(shape[1])
    ex0, ey0, ex1, ey1 = (int(v) for v in extent)
    side = max(int(crop_px), ex1 - ex0 + 2 * context, ey1 - ey0 + 2 * context)

    def axis(lo, hi, size):
        s = min(side, size)
        start = int(round((lo + hi) / 2.0 - s / 2.0))
        start = min(max(start, 0), size - s)
        return start, start + s

    cx0, cx1 = axis(ex0, ex1, W)
    cy0, cy1 = axis(ey0, ey1, H)
    return cx0, cy0, cx1, cy1


def cut_window(arr, origin, window, fill: float = NO_CLAIM_LOGIT) -> np.ndarray:
    """``window`` ``(x0, y0, x1, y1)`` in image pixels cut from ``arr [h, w]`` whose top-left pixel is
    image ``origin`` ``(ox, oy)``; pixels of the window that ``arr`` does not cover are ``fill``."""
    ox, oy = int(origin[0]), int(origin[1])
    x0, y0, x1, y1 = (int(v) for v in window)
    out = np.full((max(y1 - y0, 0), max(x1 - x0, 0)), fill, np.float32)
    h, w = arr.shape
    ax0, ay0 = max(x0, ox), max(y0, oy)
    ax1, ay1 = min(x1, ox + w), min(y1, oy + h)
    if ax1 > ax0 and ay1 > ay0:
        out[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = arr[ay0 - oy:ay1 - oy, ax0 - ox:ax1 - ox]
    return out


def squeeze_sam_output(masks, iou, n: int) -> tuple[np.ndarray, np.ndarray]:
    """SAM's ``predict`` output for ``n`` boxes and ``multimask_output=False`` as ``[n, h, w]`` float32
    logits and ``[n]`` scores. SAM drops the leading axis when ``n == 1`` (``(1, h, w)``, ``(1,)``) and
    keeps it otherwise (``(n, 1, h, w)``, ``(n, 1)``)."""
    m = np.asarray(masks, np.float32)
    s = np.asarray(iou, np.float32)
    if m.ndim == 3:
        m = m[None]
    if s.ndim == 1:
        s = s[None]
    if m.ndim != 4 or m.shape[0] != n or m.shape[1] != 1:
        raise ValueError(f"SAM returned masks {np.shape(masks)} for {n} boxes; expected (n, 1, h, w) "
                         "from multimask_output=False (or (1, h, w) for one box)")
    return m[:, 0], s.reshape(n, -1)[:, 0]


def sam_crop_logits(predictor, image: np.ndarray, boxes, *, crop_px: int = 768,
                    margin_frac: float = WINDOW_MARGIN_FRAC, min_pad: int = MIN_PAD_PX,
                    context: int = CROP_CONTEXT_PX) -> list[BoxLogits]:
    """Box-prompted logits from a SAM-like ``predictor`` (``set_image(rgb uint8)``,
    ``predict(box=[n, 4], multimask_output=False, return_logits=True) -> (masks, iou, low_res)``),
    one encoder pass per crop (see the module docstring). The caller sets up inference mode and
    autocast. Boxes whose window is empty (outside the image) get an empty ``BoxLogits``."""
    image = np.asarray(image)
    shape = image.shape[:2]
    boxes = np.asarray(boxes, np.float64).reshape(-1, 4)
    windows = [pad_window(b, shape, margin_frac=margin_frac, min_pad=min_pad) for b in boxes]
    out: list[BoxLogits | None] = [None] * len(boxes)
    for cluster in cluster_windows(windows, crop_px=crop_px, context=context):
        cx0, cy0, cx1, cy1 = place_crop(_extent(windows, cluster), shape, crop_px=crop_px, context=context)
        predictor.set_image(np.ascontiguousarray(image[cy0:cy1, cx0:cx1]))
        local = boxes[cluster] - np.array([cx0, cy0, cx0, cy0], np.float64)
        masks, iou, _ = predictor.predict(box=local, multimask_output=False, return_logits=True)
        logit, score = squeeze_sam_output(masks, iou, len(cluster))
        for k, i in enumerate(cluster):
            w = windows[i]
            out[i] = BoxLogits(w[0], w[1], cut_window(logit[k], (cx0, cy0), w), float(score[k]))
    for i, w in enumerate(windows):
        if out[i] is None:
            out[i] = BoxLogits(w[0], w[1], np.zeros((0, 0), np.float32), 0.0)
    return out  # type: ignore[return-value]


def box_iou(a, b) -> np.ndarray:
    """``[N, M]`` IoU between xyxy boxes ``a [N, 4]`` and ``b [M, 4]``."""
    a = np.asarray(a, np.float64).reshape(-1, 4)
    b = np.asarray(b, np.float64).reshape(-1, 4)
    iw = np.clip(np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    ih = np.clip(np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = iw * ih
    area_a = np.clip(a[:, 2] - a[:, 0], 0, None) * np.clip(a[:, 3] - a[:, 1], 0, None)
    area_b = np.clip(b[:, 2] - b[:, 0], 0, None) * np.clip(b[:, 3] - b[:, 1], 0, None)
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0, inter / np.where(union > 0, union, 1.0), 0.0)


def match_detections(tracked, detected, *, min_iou: float = 0.4) -> np.ndarray:
    """``[N]`` int: the detection each tracked box is assigned (Hungarian on IoU, maximising total
    IoU), or -1 where none is assigned with IoU >= ``min_iou``."""
    from scipy.optimize import linear_sum_assignment

    tracked = np.asarray(tracked, np.float64).reshape(-1, 4)
    detected = np.asarray(detected, np.float64).reshape(-1, 4)
    out = np.full(len(tracked), -1, np.int64)
    if len(tracked) == 0 or len(detected) == 0:
        return out
    iou = box_iou(tracked, detected)
    rows, cols = linear_sum_assignment(-iou)
    for r, c in zip(rows, cols):
        if iou[r, c] >= min_iou:
            out[r] = c
    return out


def prob_to_logit(p) -> np.ndarray:
    """``log(p / (1 - p))`` as float32, clipped to ``[-20, 20]`` (p of exactly 0 or 1 included)."""
    p = np.clip(np.asarray(p, np.float64), 1e-12, 1.0 - 1e-12)
    return np.clip(np.log(p) - np.log1p(-p), NO_CLAIM_LOGIT, -NO_CLAIM_LOGIT).astype(np.float32)


def detection_logits(boxes, shape, det_boxes, det_scores, mask_window, *, min_iou: float = 0.4,
                     margin_frac: float = WINDOW_MARGIN_FRAC, min_pad: int = MIN_PAD_PX) -> list[BoxLogits]:
    """Per-box logits from a detector's person detections: each tracked box takes the mask of the
    detection matched to it (``match_detections``) over its padded window, as log-odds;
    ``mask_window(j, x0, y0, x1, y1)`` returns detection ``j``'s probability mask ``[y1-y0, x1-x0]``
    in [0, 1] over that image window. An unmatched box gets ``NO_CLAIM_LOGIT`` everywhere and score 0."""
    boxes = np.asarray(boxes, np.float64).reshape(-1, 4)
    match = match_detections(boxes, det_boxes, min_iou=min_iou)
    out = []
    for i, b in enumerate(boxes):
        x0, y0, x1, y1 = pad_window(b, shape, margin_frac=margin_frac, min_pad=min_pad)
        h, w = max(y1 - y0, 0), max(x1 - x0, 0)
        j = int(match[i])
        if j < 0 or h == 0 or w == 0:
            out.append(BoxLogits(x0, y0, np.full((h, w), NO_CLAIM_LOGIT, np.float32), 0.0))
            continue
        p = np.asarray(mask_window(j, x0, y0, x1, y1))
        if p.shape != (h, w):
            raise ValueError(f"mask_window returned {p.shape} for a {h} x {w} window")
        out.append(BoxLogits(x0, y0, prob_to_logit(p), float(np.asarray(det_scores)[j])))
    return out


# ----------------------------------------------------------------------------- frame entry point

def segment_frame(model: MaskModel, image: np.ndarray, boxes, pids, *,
                  margin: float = UNCERTAIN_MARGIN) -> dict[int, BoxMask]:
    """Every box's exclusive mask in one frame: ``{pid: BoxMask}`` (``pids [N]`` names ``boxes [N, 4]``).
    Each mask's ``score`` is the model's score for that box."""
    boxes = np.asarray(boxes, np.float64).reshape(-1, 4)
    pids = [int(p) for p in pids]
    if len(pids) != len(boxes):
        raise ValueError(f"{len(pids)} pids for {len(boxes)} boxes")
    if len(set(pids)) != len(pids):
        raise ValueError("a pid appears twice in one frame; masks are keyed by pid")
    if not pids:
        return {}
    res = model.logits(image, boxes)
    if len(res) != len(pids):
        raise ValueError(f"mask model {model.name!r} returned {len(res)} logit maps for {len(pids)} boxes")
    logits = [(pid, r.x0, r.y0, r.logit) for pid, r in zip(pids, res)]
    scores = {pid: float(r.score) for pid, r in zip(pids, res)}
    return exclusive_masks(logits, image.shape[:2], margin=margin, scores=scores)


# ----------------------------------------------------------------------------- models

def _check_device(torch, device: str) -> None:
    if str(device).startswith("cuda") and not torch.cuda.is_available():
        raise SetupError(f"mask model device {device!r} asked for, but torch sees no CUDA device "
                         f"(torch {torch.__version__}). Pass --device cpu, or run in the environment "
                         "with the CUDA build of torch (docs/Reference/machine-settings.md).")


class Sam2BoxModel:
    """SAM 2.1 prompted with each tracked box, run on crops around clusters of players.

    fp16 autocast on CUDA (the RTX 2060 is Turing: no bf16 tensor cores), fp32 on CPU. ``predictor``
    replaces the loaded ``SAM2ImagePredictor`` (tests)."""

    def __init__(self, model_id: str = SAM2_DEFAULT_ID, device: str = "cuda", crop_px: int = 768, *,
                 margin_frac: float = WINDOW_MARGIN_FRAC, min_pad: int = MIN_PAD_PX, predictor=None):
        self.model_id = str(model_id)
        self.device = str(device)
        self.crop_px = int(crop_px)
        self.margin_frac = float(margin_frac)
        self.min_pad = int(min_pad)
        tail = self.model_id.rstrip("/").split("/")[-1]
        # The cache folder: "sam2" for the default checkpoint; another checkpoint gets its own folder
        # so a resumed run never mixes two models' masks.
        self.name = "sam2" if self.model_id == SAM2_DEFAULT_ID else f"sam2_{tail}"
        if predictor is not None:
            self.predictor = predictor
            self._torch = None
            return
        try:
            import torch
            from sam2.sam2_image_predictor import SAM2ImagePredictor
        except ImportError as e:
            raise SetupError(f"the sam2 package is not importable ({e}). Install it with {SAM2_INSTALL} "
                             "Or use --model maskrcnn, which needs only torchvision.") from e
        _check_device(torch, self.device)
        try:
            self.predictor = SAM2ImagePredictor.from_pretrained(self.model_id, device=self.device)
        except Exception as e:  # network, hub cache, config name: all mean the weights are not there
            raise SetupError(f"could not load SAM 2 weights {self.model_id!r} ({type(e).__name__}: {e}). "
                             "The sam2 package fetches them from the Hugging Face hub on first use "
                             "(needs huggingface_hub and internet once; they then sit in the hub cache). "
                             "Valid ids: facebook/sam2.1-hiera-{tiny,small,base-plus,large}.") from e
        self._torch = torch

    def logits(self, image: np.ndarray, boxes: np.ndarray) -> list[BoxLogits]:
        kw = dict(crop_px=self.crop_px, margin_frac=self.margin_frac, min_pad=self.min_pad)
        torch = self._torch
        if torch is None:
            return sam_crop_logits(self.predictor, image, boxes, **kw)
        with torch.inference_mode():
            if self.device.startswith("cuda"):
                with torch.autocast("cuda", dtype=torch.float16):
                    return sam_crop_logits(self.predictor, image, boxes, **kw)
            return sam_crop_logits(self.predictor, image, boxes, **kw)


class MaskRCNNModel:
    """torchvision Mask R-CNN v2 (COCO), person detections matched to the tracked boxes by IoU."""

    name = "maskrcnn"
    PERSON_LABEL = 1

    def __init__(self, device: str = "cuda", min_size: int = 1080, score_thresh: float = 0.5, *,
                 min_iou: float = 0.4, margin_frac: float = WINDOW_MARGIN_FRAC, min_pad: int = MIN_PAD_PX):
        self.device = str(device)
        self.min_iou = float(min_iou)
        self.margin_frac = float(margin_frac)
        self.min_pad = int(min_pad)
        try:
            import torch
            from torchvision.models.detection import (MaskRCNN_ResNet50_FPN_V2_Weights,
                                                      maskrcnn_resnet50_fpn_v2)
        except ImportError as e:
            raise SetupError(f"torchvision is not importable ({e}); Mask R-CNN needs torchvision matching "
                             "the installed torch (pip install torchvision, same CUDA build as torch).") from e
        _check_device(torch, self.device)
        try:
            # max_size must allow the long side to reach min_size * 16/9, or torchvision's resize is
            # capped by the default max_size of 1333 and a 1080p frame is shrunk to 750 rows.
            net = maskrcnn_resnet50_fpn_v2(weights=MaskRCNN_ResNet50_FPN_V2_Weights.COCO_V1,
                                           min_size=int(min_size), max_size=int(math.ceil(min_size * 2)),
                                           box_score_thresh=float(score_thresh), box_detections_per_img=64)
        except Exception as e:
            raise SetupError(f"could not load the Mask R-CNN v2 COCO weights ({type(e).__name__}: {e}). "
                             "torchvision downloads them to the torch hub cache on first use "
                             "(needs internet once).") from e
        self.net = net.eval().to(self.device)
        self._torch = torch

    def logits(self, image: np.ndarray, boxes: np.ndarray) -> list[BoxLogits]:
        torch = self._torch
        image = np.asarray(image)
        with torch.inference_mode():
            x = torch.from_numpy(np.ascontiguousarray(image)).to(self.device).permute(2, 0, 1).float() / 255.0
            det = self.net([x])[0]
            keep = det["labels"] == self.PERSON_LABEL
            det_boxes = det["boxes"][keep].cpu().numpy()
            det_scores = det["scores"][keep].cpu().numpy()
            masks = det["masks"][keep]  # [M, 1, H, W] probabilities, on the device

            def window(j, x0, y0, x1, y1):  # only the matched windows leave the GPU
                return masks[j, 0, y0:y1, x0:x1].float().cpu().numpy()

            return detection_logits(boxes, image.shape[:2], det_boxes, det_scores, window,
                                    min_iou=self.min_iou, margin_frac=self.margin_frac, min_pad=self.min_pad)


MASK_MODELS = {"sam2": Sam2BoxModel, "maskrcnn": MaskRCNNModel}


def make_model(name: str, **kw) -> MaskModel:
    """Build the mask model registered under ``name`` (``MASK_MODELS``) with keyword arguments ``kw``."""
    if name not in MASK_MODELS:
        raise ValueError(f"unknown mask model {name!r}; choices: {', '.join(sorted(MASK_MODELS))}")
    return MASK_MODELS[name](**kw)
