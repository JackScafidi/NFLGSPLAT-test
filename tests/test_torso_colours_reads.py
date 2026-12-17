"""identity.torso_colours.detection_colours reads the wanted frames in ONE forward pass.

Seeking with CAP_PROP_POS_FRAMES before every frame decodes from the previous keyframe each time
on H.264 (tens of thousands of decodes for 1,000 frames x 2 cameras) and can land on the wrong
frame on some files (opencv/opencv#9053). The pass must give what an exact seek gives.
"""
import cv2
import numpy as np
import pandas as pd
import pytest

import nfl_gsplat.identity.torso_colours as tc

N_FRAMES = 12


def _frame(i: int) -> np.ndarray:
    """Frame ``i`` is one flat colour whose saturation encodes ``i`` (BGR)."""
    hsv = np.zeros((48, 64, 3), np.uint8)
    hsv[:] = (60, 20 + 18 * i, 200)
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)


def _write_video(path, n=N_FRAMES):
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (64, 48))
    assert vw.isOpened()
    for i in range(n):
        vw.write(_frame(i))
    vw.release()


def _df(frames):
    return pd.DataFrame({"frame": frames, "track_id": range(len(frames)),
                         "bbox_x1": 4.0, "bbox_y1": 2.0, "bbox_x2": 60.0, "bbox_y2": 46.0})


def _by_seeking(df, video):
    """The old read, kept here as the reference: one exact seek per frame (MJPG seeks exactly)."""
    cap = cv2.VideoCapture(str(video))
    out = np.full((len(df), 3), np.nan)
    for r, f in enumerate(df["frame"]):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(f))
        ok, img = cap.read()
        assert ok
        out[r] = tc.dominant_jersey_color(img[int(2 + 0.25 * 44):int(2 + 0.60 * 44), 4:60])
    cap.release()
    return out


def test_a_real_video_gives_what_an_exact_seek_gives(tmp_path):
    video = tmp_path / "clip.avi"
    _write_video(video)
    df = _df([7, 2, 2, 5, 11, 0])                     # out of order, repeated, first and last frame
    got = tc.detection_colours(df, video)
    assert np.isfinite(got).all()
    np.testing.assert_array_equal(got, _by_seeking(df, video))
    assert np.argsort(got[:, 1]).tolist() == np.argsort(df["frame"].to_numpy(), kind="stable").tolist()


class _Cap:
    """Stand-in for cv2.VideoCapture over frames 0..n-1 that records every call."""

    def __init__(self, n):
        self.n, self.pos, self.calls = n, 0, []

    def isOpened(self):
        return True

    def set(self, prop, value):
        self.calls.append(("set", prop, value))
        return True

    def grab(self):
        self.calls.append(("grab", self.pos))
        if self.pos >= self.n:
            return False
        self.pos += 1
        return True

    def read(self):
        self.calls.append(("read", self.pos))
        if self.pos >= self.n:
            return False, None
        self.pos += 1
        return True, _frame(self.pos - 1)

    def release(self):
        return None


def test_no_seek_and_each_frame_decoded_once(monkeypatch):
    cap = _Cap(N_FRAMES)
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_a, **_k: cap)
    tc.detection_colours(_df([7, 2, 2, 5]), "x.mp4")
    assert not [c for c in cap.calls if c[0] == "set" and c[1] == cv2.CAP_PROP_POS_FRAMES]
    assert [c[1] for c in cap.calls if c[0] == "read"] == [2, 5, 7]
    assert [c[1] for c in cap.calls if c[0] == "grab"] == [0, 1, 3, 4, 6]   # skipped, not decoded
    assert cap.pos == 8                                                       # stops after the last wanted


def test_a_video_that_ends_before_a_wanted_frame_fails_loudly(monkeypatch):
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_a, **_k: _Cap(6))
    with pytest.raises(RuntimeError) as err:
        tc.detection_colours(_df([3, 9]), "short.mp4")
    assert "short.mp4" in str(err.value) and "wanted frame 9" in str(err.value)


def test_a_video_that_will_not_open_fails_loudly(tmp_path):
    with pytest.raises(RuntimeError, match="missing.mp4"):
        tc.detection_colours(_df([0]), tmp_path / "missing.mp4")
