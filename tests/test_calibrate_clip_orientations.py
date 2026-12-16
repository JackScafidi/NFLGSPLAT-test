"""candidates_for_video: the quarter-turn retry runs once and keeps its orientation."""
import sys
from types import SimpleNamespace

from nfl_gsplat.calibration import calibrate_clip as cc


def test_no_camera_in_either_orientation_returns_instead_of_recursing(monkeypatch):
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=None))     # imported, never called
    seen = []
    monkeypatch.setattr(cc, "sample_frames", lambda path, n, offset=0: (["im"] * 12, 100, 100, 12))
    monkeypatch.setattr(cc, "detect_players", lambda model, images: [])

    def none_found(images, width, height, *, orientations, **kw):
        seen.append(tuple(orientations))
        return []

    monkeypatch.setattr(cc, "calibrate_candidates", none_found)
    assert cc.candidates_for_video("clip.mp4", attempts=2, model=object()) == []
    assert seen == [("upright",)] * 2 + [("quarter-turn",)] * 2
