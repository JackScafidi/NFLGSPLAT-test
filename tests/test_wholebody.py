"""Whole-body foot keypoints (pose.wholebody, scripts/05m_keypoints_feet.py) with a fake model."""
import importlib.util
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.pose import wholebody as wb

_SPEC = importlib.util.spec_from_file_location(
    "keypoints_feet", Path(__file__).resolve().parents[1] / "scripts" / "05m_keypoints_feet.py")
feet_stage = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(feet_stage)


def person(dx=0.0, dy=0.0, conf=0.9):
    """A standing player's 133 keypoints: shins 30 px, feet pointing +x."""
    k = np.zeros((133, 2))
    s = np.full(133, conf)
    pts = {13: (100, 300), 15: (100, 330), 19: (96, 334), 17: (112, 336), 18: (110, 338),
           14: (120, 300), 16: (120, 330), 22: (116, 334), 20: (132, 336), 21: (130, 338),
           11: (100, 240), 12: (120, 240)}
    for j, xy in pts.items():
        k[j] = xy
    k += (dx, dy)
    return k, s


# --- layout ------------------------------------------------------------------------------------

def test_foot_ids_follow_coco_wholebody_and_the_fitters_foot_points():
    assert wb.FOOT_IDS == (17, 18, 19, 20, 21, 22)
    assert [wb.FOOT_NAMES[j] for j in wb.FOOT_IDS] == [
        "left_big_toe", "left_small_toe", "left_heel", "right_big_toe", "right_small_toe", "right_heel"]
    # the fitter's FOOT_POINTS: 17-19 hang off SMPL-X left foot (10), 20-22 off the right (11)
    left, right = wb.SIDES
    assert left[0] == 15 and set(left[2]) == {17, 18, 19}
    assert right[0] == 16 and set(right[2]) == {20, 21, 22}
    assert len(wb.BODY_IDS) + 6 + len(wb.FACE_IDS) + len(wb.LEFT_HAND_IDS) + len(wb.RIGHT_HAND_IDS) == 133


def test_foot_rows_format_and_index_mapping():
    k, s = person()
    s[17] = 1.4                                       # unnormalised SimCC score
    rows = wb.foot_rows(7, "sideline", 23, k, s)
    assert [r[3] for r in rows] == list(wb.FOOT_IDS)
    df = pd.DataFrame(rows, columns=list(wb.COLUMNS))
    assert list(df.columns) == ["frame", "cam", "global_player_id", "joint", "x", "y", "conf"]
    assert df.frame.eq(7).all() and df.cam.eq("sideline").all() and df.global_player_id.eq(23).all()
    assert df.loc[df.joint == 19, ["x", "y"]].to_numpy().tolist() == [[96.0, 334.0]]
    assert df.conf.max() == 1.0                       # clipped to 05m's [0, 1]
    keep = np.array([1, 0, 1, 0, 0, 1], bool)
    assert [r[3] for r in wb.foot_rows(7, "sideline", 23, k, s, keep)] == [17, 19, 22]
    assert len(wb.body_rows(7, "endzone", 23, k, s)) == 17


def test_foot_rows_refuse_wrong_shapes():
    with pytest.raises(ValueError, match="133"):
        wb.foot_rows(0, "sideline", 1, np.zeros((17, 2)), np.zeros(17))
    k, s = person()
    with pytest.raises(ValueError, match="keep"):
        wb.foot_rows(0, "sideline", 1, k, s, keep=np.ones(3, bool))


# --- consistency -------------------------------------------------------------------------------

def test_plausible_feet_pass():
    k, s = person()
    assert wb.foot_consistency(k, s).tolist() == [True, True]
    assert wb.foot_keep_mask(k, s).all()


def test_a_heel_a_shin_below_the_ankle_fails_that_side_only():
    k, s = person()
    k[19] = (100, 360)
    assert wb.foot_consistency(k, s).tolist() == [False, True]


def test_an_ankle_behind_the_heel_fails():
    k, s = person()
    k[19], k[17], k[18] = (106, 334), (118, 336), (116, 338)
    assert wb.foot_consistency(k, s).tolist() == [False, True]


def test_a_foot_pointing_the_other_way_still_passes():
    k, s = person()
    k[19], k[17], k[18] = (104, 334), (88, 336), (90, 338)
    assert wb.foot_consistency(k, s).tolist() == [True, True]


def test_feet_swapped_between_the_legs_fail():
    k, s = person()
    k[[17, 18, 19, 20, 21, 22]] = k[[20, 21, 22, 17, 18, 19]].copy()
    assert wb.foot_consistency(k, s).tolist() == [False, False]


def test_a_heel_nearer_the_other_ankle_fails_even_within_the_distance_limit():
    k, s = person()
    k[19] = (114, 334)                       # 0.47 shin from its ankle, 0.2 from the right one
    k[17], k[18] = (126, 336), (124, 338)
    assert wb.foot_consistency(k, s).tolist() == [False, True]


def test_unverifiable_or_empty_sides_fail():
    k, s = person()
    s[13] = 0.1                                       # left knee not seen
    s[[20, 21, 22]] = 0.1                             # no right foot point
    assert wb.foot_consistency(k, s).tolist() == [False, False]


def test_low_confidence_points_are_not_kept_but_do_not_fail_the_side():
    k, s = person()
    s[18] = 0.1
    k[18] = (400, 900)                                # garbage where the model is unsure
    assert wb.foot_consistency(k, s).tolist() == [True, True]
    assert wb.foot_keep_mask(k, s).tolist() == [True, False, True, True, True, True]


def test_consistency_is_vectorised_over_people():
    a, sa = person()
    b, sb = person(dx=300)
    b[22] = (420, 420)
    out = wb.foot_consistency(np.stack([a, b]), np.stack([sa, sb]))
    assert out.tolist() == [[True, True], [True, False]]


def test_agreement_with_05m_ankles():
    k, s = person()
    ref = k[:17].copy()
    rc = np.full(17, 0.8)
    assert wb.agrees_with_reference(k, s, ref, rc).tolist() == [True, True]
    ref[15] += (20, 0)                                # 0.67 shin away: another player's leg
    assert wb.agrees_with_reference(k, s, ref, rc).tolist() == [False, True]
    rc[15] = 0.0                                      # 05m didn't see it: no evidence against
    assert wb.agrees_with_reference(k, s, ref, rc).tolist() == [True, True]


# --- top-down plumbing ---------------------------------------------------------------------------

def test_simcc_decode_takes_the_arg_max_and_the_smaller_axis_score():
    sx = np.zeros((1, 2, 20)); sy = np.zeros((1, 2, 30))
    sx[0, 0, 9], sy[0, 0, 13] = 0.8, 0.6
    locs, vals = wb.simcc_decode(sx, sy, 2.0)
    assert locs[0, 0].tolist() == [4.5, 6.5]
    assert vals[0, 0] == pytest.approx(0.6)
    assert locs[0, 1].tolist() == [-1, -1] and vals[0, 1] == 0


def test_box_crop_matches_the_models_aspect_and_round_trips():
    center, size = wb.box_center_scale((100, 200, 160, 350), (288, 384))
    assert center.tolist() == [130, 275]
    assert size[0] / size[1] == pytest.approx(288 / 384)
    assert size[1] == pytest.approx(150 * 1.25)
    m = wb.crop_affine(center, size, (288, 384))
    assert (m @ [130, 275, 1]).tolist() == pytest.approx([144, 192])
    corner = np.array([center[0] - size[0] / 2, center[1] - size[1] / 2, 1])
    assert (m @ corner).tolist() == pytest.approx([0, 0])


class BrightestPixel:
    """A fake RTMW: every keypoint at the brightest pixel of input channel 0."""

    def __init__(self, input_wh, split=2.0, swap=False):
        self.input_wh, self.split, self.swap, self.calls = input_wh, split, swap, []

    def __call__(self, batch):
        self.calls.append(len(batch))
        b, _, h, w = batch.shape
        assert (w, h) == self.input_wh and batch.dtype == np.float32
        sx = np.zeros((b, 133, int(w * self.split)), np.float32)
        sy = np.zeros((b, 133, int(h * self.split)), np.float32)
        for i in range(b):
            v, u = np.unravel_index(np.argmax(batch[i, 0]), (h, w))
            sx[i, :, int(round(u * self.split))] = 0.9
            sy[i, :, int(round(v * self.split))] = 0.9
        return (sy, sx) if self.swap else (sx, sy)


def red_dot_frame(x, y):
    img = np.zeros((1080, 1920, 3), np.uint8)
    img[y - 1:y + 2, x - 1:x + 2, 2] = 255            # red in BGR
    return img


@pytest.mark.parametrize("swap", [False, True])
def test_keypoints_come_back_in_frame_pixels(swap):
    model = wb.TopDownWholebody(BrightestPixel((288, 384), swap=swap), (288, 384), to_rgb=True)
    img = red_dot_frame(1203, 641)
    kpts, scores = model(img, [(1180, 560, 1240, 690)])
    assert kpts.shape == (1, 133, 2) and scores.shape == (1, 133)
    assert np.abs(kpts[0, 19] - (1203, 641)).max() < 1.0
    assert scores[0, 19] == pytest.approx(0.9)


def test_colour_order_is_applied_before_normalising():
    img = np.zeros((100, 100, 3), np.uint8)
    img[..., 2] = 255                                 # pure red, BGR
    rgb = wb.TopDownWholebody(None, (192, 256), to_rgb=True).crop(img, (20, 20, 80, 80))[0]
    bgr = wb.TopDownWholebody(None, (192, 256), to_rgb=False).crop(img, (20, 20, 80, 80))[0]
    assert rgb[0, 128, 96] == pytest.approx((255 - 123.675) / 58.395)
    assert bgr[0, 128, 96] == pytest.approx((0 - 123.675) / 58.395)


def test_boxes_are_batched_up_to_the_limit():
    fake = BrightestPixel((192, 256))
    model = wb.TopDownWholebody(fake, (192, 256), to_rgb=True, max_batch=2)
    boxes = [(100 * i, 100, 100 * i + 50, 250) for i in range(1, 6)]
    kpts, _ = model(red_dot_frame(5, 5), boxes)
    assert fake.calls == [2, 2, 1] and kpts.shape == (5, 133, 2)
    assert model(red_dot_frame(5, 5), np.zeros((0, 4)))[0].shape == (0, 133, 2)


def test_a_model_with_the_wrong_bins_or_keypoints_fails_loudly():
    def small(batch):                                  # bins of a 192x256 model behind a 288x384 input
        return np.zeros((len(batch), 133, 384), np.float32), np.zeros((len(batch), 133, 512), np.float32)
    with pytest.raises(SetupError, match="bins"):
        wb.TopDownWholebody(small, (288, 384), to_rgb=True)(red_dot_frame(5, 5), [(0, 0, 50, 150)])

    def coco17(batch):
        return np.zeros((len(batch), 17, 384), np.float32) + 0.5, np.zeros((len(batch), 17, 512)) + 0.5
    with pytest.raises(SetupError, match="133"):
        wb.TopDownWholebody(coco17, (192, 256), to_rgb=True)(red_dot_frame(5, 5), [(0, 0, 50, 150)])


def test_a_missing_model_names_the_download(tmp_path):
    with pytest.raises(SetupError, match="download.openmmlab.com"):
        wb.resolve_onnx(tmp_path / "nope")
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    (tmp_path / "a" / "x.onnx").write_bytes(b""); (tmp_path / "b" / "y.onnx").write_bytes(b"")
    with pytest.raises(SetupError, match="exactly one"):
        wb.resolve_onnx(tmp_path)
    (tmp_path / "b" / "end2end.onnx").write_bytes(b"")
    assert wb.resolve_onnx(tmp_path).name == "end2end.onnx"


def test_sdk_pipeline_json_gives_colour_order_and_input_size(tmp_path):
    p = tmp_path / "pipeline.json"
    p.write_text('{"pipeline": {"tasks": [{"type": "Task", "transforms": ['
                 '{"type": "TopdownAffine", "input_size": [288, 384]},'
                 '{"type": "Normalize", "mean": [1, 2, 3], "std": [4, 5, 6], "to_rgb": true}]}]}}')
    assert wb.read_sdk_pipeline(p) == {"input_wh": (288, 384), "to_rgb": True,
                                       "mean": (1.0, 2.0, 3.0), "std": (4.0, 5.0, 6.0)}
    assert wb.read_sdk_pipeline(tmp_path / "missing.json") == {}


def test_without_pipeline_json_the_colour_order_must_be_given(tmp_path):
    onnx = tmp_path / "end2end.onnx"
    onnx.write_bytes(b"")
    with pytest.raises(SetupError, match="channel-order"):
        wb.TopDownWholebody.from_onnx(onnx, device="cpu")


def test_without_onnxruntime_the_error_says_what_to_install(tmp_path, monkeypatch):
    onnx = tmp_path / "end2end.onnx"
    onnx.write_bytes(b"")
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    with pytest.raises(SetupError, match="onnxruntime-gpu"):
        wb.TopDownWholebody.from_onnx(onnx, device="cuda", channel_order="rgb")


# --- the stage's helpers ---------------------------------------------------------------------------

def test_05m_track_helpers_are_shared(tmp_path):
    pd.DataFrame({"frame": [0, 0, 1], "cam": ["sideline"] * 3, "track_id": [3, -1, 3],
                  "global_player_id": [11, 12, 11], "bbox_x1": [1.0, 2, 3], "bbox_y1": [1.0, 2, 3],
                  "bbox_x2": [9.0, 9, 9], "bbox_y2": [30.0, 30, 30]}).to_parquet(tmp_path / "tracks.parquet")
    df = feet_stage.k05m.load_tracks(tmp_path)
    assert df.global_player_id.tolist() == [11, 11]
    assert feet_stage.k05m.load_tracks(tmp_path, ids=[12]).empty
    boxes, pids = feet_stage.k05m.frame_boxes(df[df.frame == 0])
    assert boxes.tolist() == [[1, 1, 9, 30]] and pids.tolist() == [11]
    b, p = feet_stage.usable_boxes([[0, 0, 2, 50], [0, 0, 20, 50]], [1, 2])
    assert p.tolist() == [2] and b.shape == (1, 4)


def test_frame_rows_keep_checked_feet_and_count_vetoes():
    a, sa = person()
    b, sb = person(dx=300)
    b[19] = (400, 400)                                       # implausible left heel on player 2
    kdf = pd.DataFrame([(4, "endzone", pid, j, *xy, 0.8)
                        for pid, k in ((1, a), (2, b)) for j, xy in enumerate(k[:17])],
                       columns=list(wb.COLUMNS))
    kdf.loc[(kdf.global_player_id == 1) & (kdf.joint == 16), "x"] += 25   # 05m's right ankle elsewhere
    ref = feet_stage.reference_lookup(kdf)
    stats = Counter()
    feet, body = feet_stage.frame_rows(4, "endzone", [1, 2], np.stack([a, b]), np.stack([sa, sb]),
                                       check=wb.FootCheck(), reference=ref, stats=stats, also_body=True)
    got = {(r[2], r[3]) for r in feet}
    assert got == {(1, 17), (1, 18), (1, 19), (2, 20), (2, 21), (2, 22)}
    assert stats == Counter(boxes=2, sides_kept=2, sides_inconsistent=1, sides_vetoed_by_05m=1,
                            sides_no_foot=0)
    assert len(body) == 34
    stats = Counter()
    feet, _ = feet_stage.frame_rows(5, "endzone", [1], a[None], sa[None], check=wb.FootCheck(),
                                    reference=ref, stats=stats)
    assert len(feet) == 6 and stats["boxes_without_reference"] == 1


def test_parquet_is_written_atomically_with_05ms_columns(tmp_path):
    out = tmp_path / "keypoints_2d_feet.parquet"
    out.write_bytes(b"old")
    k, s = person()
    df = feet_stage.write_parquet_atomic(wb.foot_rows(0, "sideline", 5, k, s), out)
    back = pd.read_parquet(out)
    assert list(back.columns) == list(wb.COLUMNS) and len(back) == 6
    pd.testing.assert_frame_equal(back, df)
    assert [p.name for p in tmp_path.iterdir()] == [out.name]
    empty = feet_stage.write_parquet_atomic([], tmp_path / "empty.parquet")
    assert empty.empty and list(pd.read_parquet(tmp_path / "empty.parquet").columns) == list(wb.COLUMNS)


def test_the_stage_end_to_end_with_a_fake_model(tmp_path, monkeypatch):
    cv2 = pytest.importorskip("cv2")
    w, h, n = 320, 240, 3
    vw = cv2.VideoWriter(str(tmp_path / "sideline.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30, (w, h))
    if not vw.isOpened():
        pytest.skip("no mp4 writer in this OpenCV build")
    for _ in range(n):
        vw.write(np.zeros((h, w, 3), np.uint8))
    vw.release()
    pd.DataFrame({"frame": [0, 1, 2], "cam": ["sideline"] * 3, "track_id": [1, 1, 1],
                  "global_player_id": [9, 9, 9], "bbox_x1": [80.0] * 3, "bbox_y1": [220.0] * 3,
                  "bbox_x2": [140.0] * 3, "bbox_y2": [345.0] * 3}).to_parquet(tmp_path / "tracks.parquet")

    class Fake:
        input_wh, to_rgb, max_batch = (288, 384), True, 32

        def __call__(self, img, boxes):
            k, s = person()
            return np.repeat(k[None], len(boxes), 0), np.repeat(s[None], len(boxes), 0)

    monkeypatch.setattr(wb.TopDownWholebody, "from_onnx", classmethod(lambda cls, *a, **kw: Fake()))
    with pytest.raises(SystemExit, match="endzone.mp4 missing"):
        feet_stage.main(["--play-dir", str(tmp_path), "--no-reference-check"])
    feet_stage.main(["--play-dir", str(tmp_path), "--cams", "sideline", "--no-reference-check", "--also-body"])
    feet = pd.read_parquet(tmp_path / "keypoints_2d_feet.parquet")
    assert sorted(feet.frame.unique()) == [0, 1, 2] and set(feet.joint) == set(wb.FOOT_IDS)
    assert len(feet) == 18
    assert len(pd.read_parquet(tmp_path / "keypoints_2d_wholebody_body.parquet")) == 3 * 17
    with pytest.raises(SystemExit, match="05m_keypoints_2d"):
        feet_stage.main(["--play-dir", str(tmp_path), "--cams", "sideline"])


def test_the_ankle_check_reads_the_keypoints_the_fits_read(tmp_path):
    assert feet_stage.default_keypoints(tmp_path) == tmp_path / "keypoints_2d.parquet"
    (tmp_path / "keypoints_2d_ft2.parquet").write_bytes(b"")
    assert feet_stage.default_keypoints(tmp_path) == tmp_path / "keypoints_2d_ft2.parquet"


def test_a_missing_camera_clip_is_named(tmp_path):
    (tmp_path / "sideline.mp4").write_bytes(b"")
    assert feet_stage.missing_videos(tmp_path, ["sideline", "endzone"]) == [tmp_path / "endzone.mp4"]
    assert feet_stage.missing_videos(tmp_path, ["sideline"]) == []
