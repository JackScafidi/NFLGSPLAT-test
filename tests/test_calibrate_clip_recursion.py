"""candidates_for_video: one quarter-turn retry, then a loud failure.

The orientations used to be popped inside the attempt loop, so attempts after
the first fell back to upright and the quarter-turn fallback recursed until
RecursionError on a clip nothing could solve. The expensive inner call
(calibrate_candidates, which runs the detector and the pooled solves) is
replaced here by a recorder, so nothing decodes video or loads YOLO.
"""

import sys
import types

import numpy as np
import pytest

from nfl_gsplat.calibration import calibrate_clip as cc
from nfl_gsplat.errors import CalibrationError

ATTEMPTS = 3


@pytest.fixture
def recorder(monkeypatch):
    """Stub the frame sampler, the player detector and the per-attempt solve.

    ``recorder.results`` maps an attempt number to what calibrate_candidates
    returns for it; anything not listed returns no camera.
    """
    calls = []

    def fake_sample(path, n_frames, offset=0):
        return {i: None for i in range(12)}, 1280, 720, 100

    def fake_candidates(images, width, height, *, orientations, **kwargs):
        calls.append(tuple(orientations))
        return [dict(c) for c in recorder.results.get(len(calls) - 1, [])]

    monkeypatch.setattr(cc, "sample_frames", fake_sample)
    monkeypatch.setattr(cc, "detect_players", lambda model, images: {})
    monkeypatch.setattr(cc, "calibrate_candidates", fake_candidates)
    # candidates_for_video imports YOLO before it looks at ``model``.
    monkeypatch.setitem(sys.modules, "ultralytics",
                        types.SimpleNamespace(YOLO=lambda *_a, **_k: None))
    recorder = types.SimpleNamespace(calls=calls, results={})
    return recorder


def _run(**kwargs):
    return cc.candidates_for_video("clip.mp4", attempts=ATTEMPTS,
                                   model=object(), **kwargs)


def _cand(centre, cost=0.3, rms=1.0):
    return {"centre": centre,
            "quality": {"player_cost": cost, "rms_px": rms}}


def test_every_first_pass_attempt_uses_the_callers_orientations(recorder):
    with pytest.raises(CalibrationError):
        _run(orientations=("upright",))
    assert recorder.calls[:ATTEMPTS] == [("upright",)] * ATTEMPTS


def test_default_first_pass_is_upright_on_every_attempt(recorder):
    with pytest.raises(CalibrationError):
        _run()
    assert recorder.calls[:ATTEMPTS] == [("upright",)] * ATTEMPTS


def test_quarter_turn_fallback_runs_exactly_once(recorder):
    with pytest.raises(CalibrationError):
        _run()
    assert recorder.calls == ([("upright",)] * ATTEMPTS
                              + [("quarter-turn",)] * ATTEMPTS)


def test_unsolvable_clip_raises_calibration_error_not_recursion(recorder):
    with pytest.raises(CalibrationError) as info:
        _run()
    assert not isinstance(info.value, RecursionError)
    msg = str(info.value)
    assert "clip.mp4" in msg
    assert "upright then quarter-turn" in msg
    assert len(recorder.calls) == 2 * ATTEMPTS


@pytest.mark.parametrize("orientations", [
    ("quarter-turn",),
    ("upright", "quarter-turn"),
])
def test_caller_with_quarter_turn_gets_no_second_pass(recorder, orientations):
    with pytest.raises(CalibrationError):
        _run(orientations=orientations)
    assert recorder.calls == [orientations] * ATTEMPTS


def test_first_attempt_success_returns_as_before(recorder):
    recorder.results = {0: [_cand((0.0, -60.0, 20.0), cost=0.5),
                            _cand((0.0, -61.0, 20.0), cost=0.2),
                            _cand((40.0, -90.0, 30.0), cost=0.4)]}
    kept = _run()
    # No fallback: upright found something.
    assert recorder.calls == [("upright",)] * ATTEMPTS
    # Best player cost first, the near-duplicate centre dropped.
    assert [c["quality"]["player_cost"] for c in kept] == [0.2, 0.4]
    assert all(c["attempt"] == 0 for c in kept)
    assert np.allclose(kept[0]["centre"], (0.0, -61.0, 20.0))


def test_quarter_turn_success_returns_its_cameras(recorder):
    recorder.results = {ATTEMPTS + 1: [_cand((10.0, -80.0, 25.0))]}
    kept = _run()
    assert len(recorder.calls) == 2 * ATTEMPTS
    assert len(kept) == 1 and kept[0]["attempt"] == 1
