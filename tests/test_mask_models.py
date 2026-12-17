"""Mask models: SAM crops must land back on the right image pixels, Mask R-CNN detections must go to
the right tracked boxes, and scripts/05w must fill and resume the cache. No weights, no GPU: SAM is
a fake predictor, the script's model a fake model."""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.segment import mask_models as mm
from nfl_gsplat.segment import person_masks as pm

# ----------------------------------------------------------------------------- fakes


def coord_image(H, W):
    """RGB uint8 image whose red channel is x and green channel is y (W, H <= 256), so a crop reveals
    where it was cut from."""
    yy, xx = np.mgrid[0:H, 0:W]
    return np.stack([xx, yy, np.zeros_like(xx)], -1).astype(np.uint8)


def disc_logit(H, W, box, inside=5.0, outside=-5.0, x0=0, y0=0):
    """Logits over an ``H x W`` array at image offset ``(x0, y0)``: a disc centred on ``box``'s centre
    with radius a third of its height."""
    cx, cy = 0.5 * (box[0] + box[2]), 0.5 * (box[1] + box[3])
    r = (box[3] - box[1]) / 3.0
    yy, xx = np.mgrid[0:H, 0:W]
    return np.where((xx + x0 - cx) ** 2 + (yy + y0 - cy) ** 2 <= r * r, inside, outside).astype(np.float32)


class FakePredictor:
    """SAM's image-predictor interface over a coord_image: logits are a disc per box, drawn in IMAGE
    coordinates (recovered from the crop's pixels), returned in SAM's shapes (N = 1 squeezed)."""

    def __init__(self):
        self.crops = []
        self.calls = []

    def set_image(self, crop):
        assert crop.dtype == np.uint8 and crop.ndim == 3
        self.crop = crop
        self.origin = (int(crop[0, 0, 0]), int(crop[0, 0, 1]))
        self.crops.append((self.origin, crop.shape[:2]))

    def predict(self, box, multimask_output, return_logits):
        assert multimask_output is False and return_logits is True
        box = np.asarray(box, float)
        assert box.ndim == 2 and box.shape[1] == 4
        self.calls.append(len(box))
        h, w = self.crop.shape[:2]
        ox, oy = self.origin
        masks = np.stack([disc_logit(h, w, b + [ox, oy, ox, oy], x0=ox, y0=oy)[None] for b in box])
        iou = np.linspace(0.9, 0.8, len(box))[:, None].astype(np.float32)
        low = np.zeros((len(box), 1, 256, 256), np.float32)
        if len(box) == 1:
            return masks[0], iou[0], low[0]
        return masks, iou, low


# ----------------------------------------------------------------------------- geometry


def test_pad_window_pads_by_box_height_and_clips():
    assert mm.pad_window((100, 100, 120, 200), (1080, 1920)) == (85, 85, 135, 215)   # 15% of 100
    assert mm.pad_window((10, 10, 20, 20), (1080, 1920)) == (4, 4, 26, 26)           # at least 6 px
    assert mm.pad_window((-30, 1070, 5, 1100), (1080, 1920)) == (0, 1064, 11, 1080)
    x0, y0, x1, y1 = mm.pad_window((3000, 10, 3100, 50), (1080, 1920))
    assert x1 <= x0                                                                  # outside: empty


def test_overlapping_windows_cluster_transitively_and_far_ones_stay_apart():
    windows = [(0, 0, 10, 10), (8, 0, 18, 10), (16, 0, 26, 10),   # chain 0-1-2
               (100, 100, 110, 110),                              # alone
               (5, 5, 5, 9)]                                      # empty: left out
    assert mm.cluster_windows(windows) == [[0, 1, 2], [3]]
    # touching edges (zero-area overlap) do not join
    assert mm.cluster_windows([(0, 0, 10, 10), (10, 0, 20, 10)]) == [[0], [1]]


def test_clusters_that_fit_one_crop_are_merged():
    windows = [(0, 0, 20, 40), (60, 0, 80, 40), (500, 0, 520, 40)]
    assert mm.cluster_windows(windows) == [[0], [1], [2]]
    # 0 and 1 span 80 px, fitting a 128 crop with 16 px context; 2 is too far
    assert mm.cluster_windows(windows, crop_px=128, context=16) == [[0, 1], [2]]
    assert mm.cluster_windows(windows, crop_px=1000, context=16) == [[0, 1, 2]]
    # a crop that only just does not fit keeps them apart
    assert mm.cluster_windows(windows, crop_px=111, context=16) == [[0], [1], [2]]


@pytest.mark.parametrize("extent", [(0, 0, 30, 60), (1890, 1020, 1920, 1080), (900, 0, 940, 80),
                                    (0, 500, 40, 560)])
def test_crops_sit_inside_the_image_and_hold_the_cluster(extent):
    shape = (1080, 1920)
    x0, y0, x1, y1 = mm.place_crop(extent, shape, crop_px=768, context=16)
    assert 0 <= x0 < x1 <= 1920 and 0 <= y0 < y1 <= 1080
    assert x1 - x0 == 768 and y1 - y0 == 768
    assert x0 <= extent[0] and y0 <= extent[1] and x1 >= extent[2] and y1 >= extent[3]


def test_a_cluster_wider_than_the_crop_gets_a_bigger_crop_capped_by_the_image():
    x0, y0, x1, y1 = mm.place_crop((100, 400, 1100, 560), (1080, 1920), crop_px=768, context=16)
    assert x1 - x0 == 1032 and x0 <= 100 and x1 >= 1100
    assert (y0, y1) == (0, 1032 if 1032 <= 1080 else 1080)
    # wider than the image is tall: the crop takes the whole height
    x0, y0, x1, y1 = mm.place_crop((0, 100, 1500, 300), (1080, 1920), crop_px=768, context=16)
    assert (x1 - x0, y0, y1) == (1532, 0, 1080)
    # and on a tiny image the whole image
    assert mm.place_crop((10, 10, 20, 20), (48, 64), crop_px=768) == (0, 0, 64, 48)


def test_sam_output_squeeze_handles_one_and_many_boxes():
    m, s = mm.squeeze_sam_output(np.zeros((1, 5, 6)), np.array([0.7]), 1)
    assert m.shape == (1, 5, 6) and s.tolist() == pytest.approx([0.7])
    m, s = mm.squeeze_sam_output(np.zeros((3, 1, 5, 6)), np.zeros((3, 1)), 3)
    assert m.shape == (3, 5, 6) and s.shape == (3,)
    with pytest.raises(ValueError, match="multimask_output=False"):
        mm.squeeze_sam_output(np.zeros((3, 3, 5, 6)), np.zeros((3, 3)), 3)


def test_cut_window_fills_what_the_array_does_not_cover():
    arr = np.arange(12, dtype=np.float32).reshape(3, 4)
    out = mm.cut_window(arr, (10, 20), (9, 19, 12, 21))
    assert out.shape == (2, 3)
    assert out[0].tolist() == [-20, -20, -20] and out[1].tolist() == [-20, 0, 1]


# ----------------------------------------------------------------------------- SAM on crops


def test_crop_logits_map_back_to_image_coordinates_for_one_and_three_boxes():
    H, W = 150, 200
    image = coord_image(H, W)
    boxes = np.array([[20, 30, 40, 90],      # a cluster of three overlapping players
                      [35, 35, 55, 95],
                      [50, 28, 70, 88],
                      [160, 80, 175, 120]],  # one alone at the far edge
                     float)
    pred = FakePredictor()
    res = mm.sam_crop_logits(pred, image, boxes, crop_px=64, context=4)
    # two crops (the three overlap; the fourth is too far to share a 64 px crop): N=3 then N=1
    assert sorted(pred.calls) == [1, 3]
    for origin, (ch, cw) in pred.crops:
        assert origin[0] >= 0 and origin[1] >= 0 and origin[0] + cw <= W and origin[1] + ch <= H
    assert any(o != (0, 0) for o, _ in pred.crops)              # crops really are offset
    for b, r in zip(boxes, res):
        wx0, wy0, wx1, wy1 = mm.pad_window(b, (H, W))
        assert (r.x0, r.y0) == (wx0, wy0) and r.logit.shape == (wy1 - wy0, wx1 - wx0)
        expect = disc_logit(wy1 - wy0, wx1 - wx0, b, x0=wx0, y0=wy0)
        assert np.array_equal(r.logit, expect)
        assert 0.79 <= r.score <= 0.91


def test_sam_model_segments_a_frame_into_exclusive_masks():
    H, W = 150, 200
    image = coord_image(H, W)
    boxes = np.array([[20, 30, 40, 90], [30, 30, 50, 90], [150, 60, 170, 120]], float)
    model = mm.make_model("sam2", predictor=FakePredictor(), crop_px=64)
    assert model.name == "sam2"
    out = mm.segment_frame(model, image, boxes, [7, 8, 9])
    assert set(out) == {7, 8, 9}
    full = [out[p].window(0, 0, W, H) for p in (7, 8, 9)]
    assert not (full[0] & full[1]).any()                       # exclusive where the discs overlap
    assert full[2][90, 160]                                    # the lone player's disc centre
    assert out[7].score == pytest.approx(0.9)
    fm = pm.FrameMasks("sideline", 0, (H, W), model.name, out)
    assert set(np.unique(fm.labels(0, 0, W, H))) <= {pm.NO_OWNER, pm.UNCERTAIN, 7, 8, 9}
    with pytest.raises(ValueError, match="twice"):
        mm.segment_frame(model, image, boxes, [7, 7, 9])


def test_another_sam_checkpoint_caches_under_its_own_name():
    m = mm.Sam2BoxModel("facebook/sam2.1-hiera-tiny", predictor=FakePredictor())
    assert m.name == "sam2_sam2.1-hiera-tiny"
    pm.MaskCache("/tmp", m.name)                                # a valid folder name


# ----------------------------------------------------------------------------- Mask R-CNN matching


def test_detections_match_tracked_boxes_by_hungarian_iou():
    tracked = np.array([[0, 0, 10, 20], [8, 0, 18, 20], [100, 100, 110, 120]], float)
    detected = np.array([[9, 0, 19, 20],      # best for tracked 1
                         [0, 1, 10, 21],      # best for tracked 0
                         [300, 300, 310, 320]], float)
    assert mm.match_detections(tracked, detected).tolist() == [1, 0, -1]
    # one detection between two tracked boxes goes to the one it overlaps more; the other is unmatched
    assert mm.match_detections(tracked[:2], np.array([[1, 0, 11, 20]], float)).tolist() == [0, -1]
    # below the IoU floor nothing is accepted
    assert mm.match_detections(tracked[:1], np.array([[5, 0, 15, 20]], float), min_iou=0.4).tolist() == [-1]
    assert mm.match_detections(tracked, np.zeros((0, 4))).tolist() == [-1, -1, -1]


def test_detection_logits_turn_probabilities_into_log_odds_and_unmatched_claims_nothing():
    H, W = 60, 80
    prob = np.zeros((1, H, W), np.float32)
    prob[0, 10:40, 10:20] = 0.9
    prob[0, 25, 15] = 0.5

    def window(j, x0, y0, x1, y1):
        return prob[j, y0:y1, x0:x1]

    boxes = np.array([[10, 10, 20, 40], [50, 10, 60, 40]], float)
    res = mm.detection_logits(boxes, (H, W), np.array([[10, 10, 20, 40]], float), np.array([0.95]), window)
    a, b = res
    assert a.score == pytest.approx(0.95) and b.score == 0.0
    assert a.logit[25 - a.y0, 15 - a.x0] == pytest.approx(0.0, abs=1e-6)
    assert a.logit[20 - a.y0, 12 - a.x0] == pytest.approx(np.log(9.0), rel=1e-5)
    assert a.logit.min() == -20.0                               # p = 0 clips to -20
    assert (b.logit == -20.0).all() and b.logit.shape == (42, 22)
    out = pm.exclusive_masks([(1, a.x0, a.y0, a.logit), (2, b.x0, b.y0, b.logit)], (H, W))
    assert out[1].mask.sum() == 30 * 10 - 1 and not out[2].mask.any()   # p = 0.5 is not a claim


def test_prob_to_logit_is_clipped():
    assert mm.prob_to_logit([0.0, 1.0, 0.5]).tolist() == [-20.0, 20.0, 0.0]


# ----------------------------------------------------------------------------- registry, setup errors


def test_registry_names_its_choices():
    assert set(mm.MASK_MODELS) == {"sam2", "maskrcnn"}
    with pytest.raises(ValueError, match="maskrcnn, sam2"):
        mm.make_model("yolo")


def test_missing_packages_raise_setup_errors_with_the_fix(monkeypatch):
    monkeypatch.setitem(sys.modules, "sam2", None)
    monkeypatch.setitem(sys.modules, "sam2.sam2_image_predictor", None)
    with pytest.raises(SetupError, match="pip install"):
        mm.make_model("sam2", device="cpu")
    monkeypatch.setitem(sys.modules, "torchvision", None)
    monkeypatch.setitem(sys.modules, "torchvision.models", None)
    monkeypatch.setitem(sys.modules, "torchvision.models.detection", None)
    with pytest.raises(SetupError, match="torchvision"):
        mm.make_model("maskrcnn", device="cpu")


# ----------------------------------------------------------------------------- scripts/05w end to end


def _script():
    path = Path(__file__).resolve().parents[1] / "scripts" / "05w_person_masks.py"
    spec = importlib.util.spec_from_file_location("person_masks_script", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeModel:
    """Claims each box (a +5 block over the box, -5 over the rest of its window) and records the
    brightness of every frame it is shown, which names the frame (see _play)."""
    name = "fake"

    def __init__(self):
        self.seen = []

    def logits(self, image, boxes):
        self.seen.append(int(round((float(image.mean()) - 20.0) / 40.0)))
        out = []
        for b in np.asarray(boxes):
            x0, y0, x1, y1 = mm.pad_window(b, image.shape[:2])
            lg = np.full((y1 - y0, x1 - x0), -5.0, np.float32)
            lg[int(b[1]) - y0:int(b[3]) - y0, int(b[0]) - x0:int(b[2]) - x0] = 5.0
            out.append(mm.BoxLogits(x0, y0, lg, 0.5))
        return out


def _play(tmp_path):
    import cv2
    import pandas as pd

    vw = cv2.VideoWriter(str(tmp_path / "sideline.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30, (64, 48))
    assert vw.isOpened()
    for f in range(5):
        vw.write(np.full((48, 64, 3), 40 * f + 20, np.uint8))   # frame f has brightness 40 f + 20
    vw.release()
    rows = []
    for f in range(5):
        rows.append(("sideline", f, 1, 11, 5.0, 5.0, 20.0, 40.0))
        rows.append(("sideline", f, 2, 12, 15.0, 5.0, 30.0, 40.0))     # overlaps player 11
        rows.append(("sideline", f, 3, 13, 40.0, 30.0, 45.0, 36.0))    # 6 px tall: too small
        rows.append(("sideline", f, -1, 99, 0.0, 0.0, 60.0, 45.0))     # untracked: dropped
    rows.append(("endzone", 0, 1, 11, 5.0, 5.0, 20.0, 40.0))
    pd.DataFrame(rows, columns=["cam", "frame", "track_id", "global_player_id",
                                "bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"]).to_parquet(tmp_path / "tracks.parquet")
    return tmp_path


def test_the_script_fills_the_cache_and_resumes(tmp_path, monkeypatch, capsys):
    script = _script()
    play = _play(tmp_path)
    fake = FakeModel()
    monkeypatch.setattr(mm, "make_model", lambda name, **kw: fake)
    assert script.main(["--play-dir", str(play), "--model", "sam2", "--device", "cpu",
                        "--cams", "sideline", "--stride", "2"]) == 0
    assert fake.seen == [0, 2, 4]                               # the right frames, decoded in order
    cache = pm.MaskCache(play, "fake")
    assert cache.frames("sideline") == [0, 2, 4]
    fm = cache.read("sideline", 2)
    assert set(fm.masks) == {11, 12} and fm.shape == (48, 64)
    both = fm.masks[11].window(0, 0, 64, 48) & fm.masks[12].window(0, 0, 64, 48)
    assert not both.any()
    assert fm.masks[11].window(0, 0, 64, 48)[20, 10] and fm.masks[12].window(0, 0, 64, 48)[20, 25]
    assert (fm.labels(0, 0, 64, 48)[5:40, 15:20] == pm.UNCERTAIN).all()   # equal claims: uncertain
    out = capsys.readouterr().out
    assert "3 frames written" in out and "players per frame 2.0" in out

    # resume: nothing left on the stride-2 grid; stride 1 adds only the odd frames
    assert script.main(["--play-dir", str(play), "--cams", "sideline", "--stride", "2"]) == 0
    assert fake.seen == [0, 2, 4]
    assert script.main(["--play-dir", str(play), "--cams", "sideline", "--limit", "1"]) == 0
    assert fake.seen == [0, 2, 4, 1]
    assert script.main(["--play-dir", str(play), "--cams", "sideline", "--start", "1", "--end", "3",
                        "--no-resume"]) == 0
    assert fake.seen == [0, 2, 4, 1, 1, 2, 3]
    assert cache.frames("sideline") == [0, 1, 2, 3, 4]


def test_the_script_fails_loudly_on_missing_input(tmp_path, monkeypatch):
    script = _script()
    play = _play(tmp_path)
    monkeypatch.setattr(mm, "make_model", lambda name, **kw: FakeModel())
    with pytest.raises(SetupError, match="endzone.mp4"):           # endzone has tracks, no video
        script.main(["--play-dir", str(play), "--cams", "endzone"])
    with pytest.raises(SetupError, match="no tracked rows"):
        script.main(["--play-dir", str(play), "--cams", "skycam"])
    with pytest.raises(SetupError, match="tracks.parquet"):
        script.main(["--play-dir", str(tmp_path / "nowhere"), "--cams", "sideline"])
    assert not (play / "person_masks" / "fake" / "endzone").exists()


def test_frames_past_the_end_of_the_video_are_an_error(tmp_path):
    script = _script()
    play = _play(tmp_path)
    frames = script.iter_frames(play / "sideline.mp4", [3, 7])
    assert next(frames)[0] == 3
    with pytest.raises(SetupError, match="ends at frame 5"):
        next(frames)


def test_the_script_segments_exactly_the_frames_a_silhouette_export_drew(tmp_path, monkeypatch):
    from nfl_gsplat.eval.silhouette import SilhouetteExport

    script = _script()
    play = _play(tmp_path)
    fake = FakeModel()
    monkeypatch.setattr(mm, "make_model", lambda name, **kw: fake)
    exp = SilhouetteExport(tmp_path / "sil")
    for cf in (1, 3):
        exp.write("sideline", cf, cf, {}, (48, 64))
    exp.finish(teams={}, members={}, offsets={"sideline": 0})
    assert script.main(["--play-dir", str(play), "--cams", "sideline", "--stride", "2",
                        "--frames-from", str(tmp_path / "sil")]) == 0
    assert fake.seen == [1, 3]                                  # the export's frames, not the stride grid
    with pytest.raises(SetupError, match="no endzone frames"):
        script.main(["--play-dir", str(play), "--cams", "endzone", "--frames-from", str(tmp_path / "sil")])
    with pytest.raises(SetupError, match="--export-silhouettes"):
        script.main(["--play-dir", str(play), "--frames-from", str(tmp_path / "nothing")])
