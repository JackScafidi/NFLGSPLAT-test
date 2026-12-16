"""The clip offset's sign depends on the camera a stage starts from (05o: sideline f beside endzone
f + offset). 08r and 08s always added it, so ``--cam endzone`` read the sideline 2 x offset frames off."""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

from nfl_gsplat.pose.clip_frames import other_camera_frame

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), SCRIPTS / name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_other_camera_frame_follows_05o():
    assert other_camera_frame(100, "sideline", -15) == 85
    assert other_camera_frame(85, "endzone", -15) == 100          # and back again
    f = np.arange(5)
    assert np.array_equal(other_camera_frame(other_camera_frame(f, "sideline", 7), "endzone", 7), f)
    with pytest.raises(ValueError, match="neither"):
        other_camera_frame(0, "Sideline", 3)


def test_08s_interval_is_moved_the_right_way_for_each_camera():
    s08 = _load("08s_apply_pairs.py")
    row = {"own_id": 1, "other_id": 2, "frame_from": 100, "frame_to": 200}
    assert s08.interval_of(row, -15) == (85, 185)                  # default: a sideline proposal
    assert s08.interval_of(row, -15, "sideline") == (85, 185)
    assert s08.interval_of(row, -15, "endzone") == (115, 215)


@pytest.mark.parametrize("cam, other, expect", [("sideline", "endzone", 85), ("endzone", "sideline", 115)])
def test_08r_reads_the_other_camera_beside_its_own_frame(monkeypatch, cam, other, expect):
    r08 = _load("08r_pair_by_rays.py")
    seen = []
    monkeypatch.setattr(r08, "cam_of", lambda track, f: (track, int(f)))
    monkeypatch.setattr(r08, "ray_miss", lambda ca, cb, pa, pb: seen.append((ca[1], cb[1])) or 0.1)
    pts = np.zeros((1, 2))
    A = {100: {7: pts}}
    B = {85: {7: pts}, 115: {7: pts}}
    stats, _ = r08.pair_medians(A, B, {}, {}, {cam: cam, other: other}, cam, other, -15, {}, [100], stride=1)
    assert seen == [(100, expect)]
    assert stats[(7, 7)][2] == 1
