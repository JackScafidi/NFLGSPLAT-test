"""Render profiles (nfl_gsplat.render.profiles) and 05k's broadcast camera on the endzone clock."""
from __future__ import annotations

import importlib.util
import types
from pathlib import Path

import numpy as np
import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.render import profiles

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def k05():
    spec = importlib.util.spec_from_file_location("render_hifi_05k", REPO / "scripts" / "05k_render_hifi.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse(k05, argv):
    ap = k05.build_parser()
    name = profiles.apply_profile(ap, argv)
    return name, ap.parse_args(argv)


BASE = ["--play-dir", "P", "--out-dir", "O"]
EQUIV = {
    "follow": ["--follow", "--eye-offset", "2", "-26", "10", "--fov", "50"],
    "skycam": ["--follow", "--eye-offset", "18", "-3", "7", "--fov", "55"],
    "broadcast_sideline": ["--view-camera", "sideline", "--width", "1280", "--height", "720"],
    "broadcast_endzone": ["--view-camera", "endzone", "--width", "1280", "--height", "720"],
}
LOOK = ["--uniforms", "--numbers", "--helmets", "--pads", "--gait", "--ball", "--sky", "--shade", "--stride", "1"]


@pytest.mark.parametrize("name", sorted(EQUIV))
def test_every_profile_is_its_flags(k05, name):
    got_name, got = parse(k05, [*BASE, "--profile", name])
    _, want = parse(k05, [*BASE, *LOOK, *EQUIV[name]])
    assert got_name == name
    g, w = vars(got), vars(want)
    g.pop("profile")
    w.pop("profile")
    assert {k: tuple(v) if isinstance(v, list) else v for k, v in g.items()} == \
           {k: tuple(v) if isinstance(v, list) else v for k, v in w.items()}


def test_the_profiles_file_names_exactly_these(k05):
    assert set(profiles.load_profiles()) == set(EQUIV)


def test_no_profile_leaves_the_defaults_alone(k05):
    name, a = parse(k05, BASE)
    _, b = parse(k05, list(BASE))
    assert name is None and a.stride == 2 and not a.uniforms and vars(a) == vars(b)


def test_the_command_line_beats_the_profile(k05):
    _, a = parse(k05, [*BASE, "--profile", "follow", "--stride", "3", "--fov", "40"])
    assert a.stride == 3 and a.fov == 40.0 and a.uniforms and a.follow


@pytest.mark.parametrize("body, msg", [
    ("x:\n  nonsense_flag: 1\n", "not a 05k option"),
    ("x:\n  uniforms: 1\n", "switch"),
    ("x:\n  eye_offset: [1, 2]\n", "3 values"),
    ("x:\n  view_camera: overhead\n", "not one of"),
    ("x:\n  stride: fast\n", "stride"),
])
def test_a_bad_profile_fails_loudly(k05, tmp_path, body, msg):
    f = tmp_path / "p.yaml"
    f.write_text(body)
    with pytest.raises(SetupError, match=msg):
        parse(k05, [*BASE, "--profile", "x", "--profiles-file", str(f)])


def test_an_unknown_profile_or_file_fails(k05, tmp_path):
    with pytest.raises(SetupError, match="no render profile"):
        parse(k05, [*BASE, "--profile", "nope"])
    with pytest.raises(SetupError, match="not found"):
        parse(k05, [*BASE, "--profile", "x", "--profiles-file", str(tmp_path / "none.yaml")])


def track(conf, w=1920, h=1080):
    n = len(conf)
    K = np.tile(np.array([[1000.0, 0, 960], [0, 1000.0, 540], [0, 0, 1]]), (n, 1, 1))
    R = np.tile(np.eye(3), (n, 1, 1))
    t = np.arange(n, dtype=float)[:, None] * np.array([1.0, 0, 0])
    return types.SimpleNamespace(conf=np.asarray(conf, float), K=K, R=R, t=t, width=w, height=h)


def test_the_endzone_camera_is_read_on_its_own_clock(k05):
    tr = track([1.0] * 20)
    *_, g = k05.broadcast_camera(tr, 5, 7, 1920, 1080)
    assert g == 12                                  # timeline frame 5 is endzone frame 5 + offset
    K, R, t, g0 = k05.broadcast_camera(tr, 5, 0, 960, 540)
    assert g0 == 5 and t[0] == 5.0 and K[0, 0] == 500.0 and K[1, 2] == 270.0


def test_unsolved_frames_walk_back_and_none_at_all_fails(k05):
    tr = track([0, 1, 1, 0, 0, 1])
    assert k05.broadcast_camera(tr, 4, 0, 1920, 1080)[3] == 2
    with pytest.raises(ValueError, match="no solved camera frame"):
        k05.broadcast_camera(tr, 0, 0, 1920, 1080)


def test_frames_outside_the_clip_are_refused_and_trimmed(k05):
    tr = track([1.0] * 6)
    for f, off in ((6, 0), (40, 0), (2, -3), (3, 3)):
        with pytest.raises(ValueError, match="outside its clip"):
            k05.broadcast_camera(tr, f, off, 1920, 1080)
    assert k05.broadcast_camera(tr, 5, 0, 1920, 1080)[3] == 5
    assert k05.frames_in_clip(range(10), 0, 6) == [0, 1, 2, 3, 4, 5]
    assert k05.frames_in_clip(range(10), -3, 6) == [3, 4, 5, 6, 7, 8]
    assert k05.frames_in_clip(range(10), 7, 6) == []
