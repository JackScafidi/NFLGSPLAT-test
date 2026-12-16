"""Remote runs: the laptop's remote.yaml and the play files."""
import subprocess
from pathlib import Path

import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote.config import PLAY_OPTIONS, load_play, load_remote

REPO = Path(__file__).resolve().parents[1]

PLAY = """\
game: bal_at_kc_2024_wk1
play: play_001
sideline: s.mp4
endzone: e.mp4
los_yards: 24
"""
REMOTE = """\
host: nflpc
pc_root: C:/nflg
pc_python: C:/Python311/python.exe
results_dir: results
results_url: https://example.com/r.git
"""


def _play(tmp_path, text):
    (tmp_path / "p.yaml").write_text(text, encoding="utf-8")
    return load_play("p", tmp_path)


def _remote(tmp_path, text):
    (tmp_path / "remote.yaml").write_text(text, encoding="utf-8")
    return load_remote(tmp_path / "remote.yaml")


def test_play_1_loads():
    p = load_play("bal-at-kc-2024-wk1-play-001")
    assert (p.game, p.play, p.los_yards, p.from_paint) == ("bal_at_kc_2024_wk1", "play_001", 24, True)
    assert p.sideline == "001_Sideline_KC_2-20_BLT_24.mp4"
    assert p.endzone == "002_Endzone_KC_2-20_BLT_24.mp4"
    assert p.options == {"RED": "KC", "WHITE": "BAL", "OFFENCE": "KC", "SEASON": "2024", "WEEK": "1"}


def test_the_defaults_and_the_dict_form(tmp_path):
    p = _play(tmp_path, PLAY)
    assert p.from_paint is True and p.options == {}
    assert p.as_dict() == {"name": "p", "game": "bal_at_kc_2024_wk1", "play": "play_001", "sideline": "s.mp4",
                           "endzone": "e.mp4", "los_yards": 24, "from_paint": True, "options": {}}


def test_option_values_become_strings(tmp_path):
    assert _play(tmp_path, PLAY + "options: {GAIT: 0, RED: KC, GRID_PX: 2.5}\n").options == {"GAIT": "0", "RED": "KC", "GRID_PX": "2.5"}


@pytest.mark.parametrize("line, named", [("typo_key: 1", "typo_key"), ("options: {NFLG_DATA_ROOT: x}", "NFLG_DATA_ROOT")])
def test_unknown_play_keys_and_options_stop(tmp_path, line, named):
    with pytest.raises(SetupError, match=named):
        _play(tmp_path, PLAY + line + "\n")


@pytest.mark.parametrize("key", ["game", "play", "sideline", "endzone", "los_yards"])
def test_a_missing_play_key_is_named(tmp_path, key):
    text = "".join(line + "\n" for line in PLAY.splitlines() if not line.startswith(key + ":"))
    with pytest.raises(SetupError, match=key):
        _play(tmp_path, text)


@pytest.mark.parametrize("bad", ["../x", "a/b.mp4", "C:/x.mp4", "a\\b.mp4", ""])
@pytest.mark.parametrize("key", ["game", "play", "sideline", "endzone"])
def test_names_in_a_play_file_cannot_leave_their_folder(tmp_path, key, bad):
    lines = [f"{key}: '{bad}'" if line.startswith(key + ":") else line for line in PLAY.splitlines()]
    with pytest.raises(SetupError, match=key):
        _play(tmp_path, "\n".join(lines) + "\n")


@pytest.mark.parametrize("value", ["true", "abc"])
def test_los_yards_must_be_a_number(tmp_path, value):
    with pytest.raises(SetupError, match="los_yards"):
        _play(tmp_path, PLAY.replace("los_yards: 24", f"los_yards: {value}"))


def test_an_unknown_play_lists_the_plays(tmp_path):
    (tmp_path / "other.yaml").write_text(PLAY, encoding="utf-8")
    with pytest.raises(SetupError, match="other"):
        load_play("nope", tmp_path)


def test_every_option_the_script_reads_is_allowed():
    script = (REPO / "scripts" / "pipeline_play.sh").read_text(encoding="utf-8")
    assert {o for o in PLAY_OPTIONS if "${" + o not in script} == set()


def test_remote_yaml_loads(tmp_path):
    c = _remote(tmp_path, REMOTE)
    assert (c.host, c.pc_root, c.pc_python) == ("nflpc", "C:/nflg", "C:/Python311/python.exe")
    assert c.results_dir.is_absolute() and c.results_url == "https://example.com/r.git"


def test_missing_remote_yaml_points_at_the_example(tmp_path):
    with pytest.raises(SetupError, match="remote.example.yaml"):
        load_remote(tmp_path / "remote.yaml")


@pytest.mark.parametrize("key, value", [("pc_root", "C:/my root"), ("pc_python", "C:/Program Files/python.exe"),
                                        ("host", "-oProxyCommand=x"), ("pc_root", "C:/a&b")])
def test_values_unsafe_on_a_command_line_are_refused(tmp_path, key, value):
    lines = [f"{key}: '{value}'" if line.startswith(key + ":") else line for line in REMOTE.splitlines()]
    with pytest.raises(SetupError, match=key):
        _remote(tmp_path, "\n".join(lines) + "\n")


@pytest.mark.parametrize("line, named", [("host:", "host"), ("extra: 1", "extra")])
def test_missing_and_unknown_remote_keys_are_named(tmp_path, line, named):
    text = REMOTE.replace("host: nflpc", line) if line == "host:" else REMOTE + line + "\n"
    with pytest.raises(SetupError, match=named):
        _remote(tmp_path, text)


def test_the_example_has_every_key(tmp_path):
    import yaml
    example = yaml.safe_load((REPO / "remote.example.yaml").read_text(encoding="utf-8"))
    assert set(example) == set(yaml.safe_load(REMOTE))


def test_remote_yaml_is_ignored_by_git():
    assert subprocess.run(["git", "check-ignore", "-q", "remote.yaml"], cwd=REPO).returncode == 0


@pytest.mark.parametrize("value", ["NO", "true", "off", "", "[1]"])
def test_a_yaml_word_that_is_not_text_is_refused_not_guessed(tmp_path, value):
    """Unquoted, YAML reads NO (New Orleans) as false."""
    with pytest.raises(SetupError, match="RED.*quote"):
        _play(tmp_path, PLAY + f"options:\n  RED: {value}\n")


def test_a_quoted_team_is_fine(tmp_path):
    assert _play(tmp_path, PLAY + "options: {RED: 'NO'}\n").options == {"RED": "NO"}


@pytest.mark.parametrize("value", ["'no'", "1", "'true'"])
def test_from_paint_must_be_true_or_false(tmp_path, value):
    with pytest.raises(SetupError, match="from_paint"):
        _play(tmp_path, PLAY + f"from_paint: {value}\n")


def test_from_paint_false_is_refused_with_the_reason(tmp_path):
    with pytest.raises(SetupError, match="from_paint.*recon.npz"):
        _play(tmp_path, PLAY + "from_paint: false\n")


def test_seed_from_is_refused_with_the_reason(tmp_path):
    with pytest.raises(SetupError, match="SEED_FROM.*remote"):
        _play(tmp_path, PLAY + "options: {SEED_FROM: x}\n")


@pytest.mark.parametrize("key", ["game", "play", "sideline", "endzone"])
def test_names_must_be_text(tmp_path, key):
    lines = [f"{key}: 001" if line.startswith(key + ":") else line for line in PLAY.splitlines()]
    with pytest.raises(SetupError, match=f"{key}.*quote"):
        _play(tmp_path, "\n".join(lines) + "\n")
