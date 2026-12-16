"""pose.clip_offset.load_clip_offset: the one strict reader of clip_offset.json (C03)."""
import json
import re
from pathlib import Path

import pytest

from nfl_gsplat.errors import CalibrationError, SetupError
from nfl_gsplat.pose.clip_offset import OFFSET_FILE, load_clip_offset, write_clip_offset

REPO = Path(__file__).resolve().parents[1]


def test_present_file_is_read(tmp_path):
    (tmp_path / OFFSET_FILE).write_text(json.dumps({"offset": -15, "fps": 59.94}))
    assert load_clip_offset(tmp_path) == -15


def test_whole_float_is_accepted(tmp_path):
    (tmp_path / OFFSET_FILE).write_text(json.dumps({"offset": -15.0}))
    assert load_clip_offset(tmp_path) == -15


def test_missing_file_raises_with_the_fix(tmp_path):
    with pytest.raises(SetupError, match="05o_clip_offset.py"):
        load_clip_offset(tmp_path)


@pytest.mark.parametrize("text", [
    "{not json",
    "[]",
    json.dumps({"curve": {}}),
    json.dumps({"offset": "-15"}),
    json.dumps({"offset": None}),
    json.dumps({"offset": True}),
    json.dumps({"offset": -14.5}),
    '{"offset": NaN}',
])
def test_malformed_file_raises(tmp_path, text):
    (tmp_path / OFFSET_FILE).write_text(text)
    with pytest.raises(CalibrationError):
        load_clip_offset(tmp_path)


def test_writer_round_trips_and_keeps_extras(tmp_path):
    path = write_clip_offset(tmp_path, -7, fps=59.94, curve={"-7": [0.1, 60]})
    assert load_clip_offset(tmp_path) == -7
    assert json.loads(path.read_text())["fps"] == 59.94


def test_writer_refuses_a_fraction(tmp_path):
    with pytest.raises(TypeError):
        write_clip_offset(tmp_path, -14.5)


def test_play_timeline_reader_no_longer_defaults_to_zero(tmp_path):
    from nfl_gsplat.render.play_timeline import clip_offset

    with pytest.raises(SetupError):
        clip_offset(tmp_path)
    write_clip_offset(tmp_path, 3)
    assert clip_offset(tmp_path) == 3


def test_no_other_code_parses_the_file():
    """Every reader goes through load_clip_offset: grep the package and the scripts for a direct parse,
    or for the file's path built by hand (``P / "clip_offset.json"``), which a two-line read
    (``off = P / "clip_offset.json"`` then ``json.loads(off.read_text())``) needs and the one-line
    pattern alone does not see."""
    pattern = re.compile(r"clip_offset\.json.*(read_text|json\.load|open\()|(read_text|json\.load|open\().*clip_offset\.json"
                         r"|/\s*([\"'])clip_offset\.json\3")
    offenders = []
    for root in ("nfl_gsplat", "scripts"):
        for path in (REPO / root).rglob("*.py"):
            if path.name == "clip_offset.py" and path.parent.name == "pose":
                continue
            for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if pattern.search(line):
                    offenders.append(f"{path.relative_to(REPO)}:{i}")
    assert not offenders, offenders
