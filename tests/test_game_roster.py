"""08c names numbers from the game's own week, and says what to fetch when it can't."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

from nfl_gsplat.errors import SetupError

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "08c_identity_all22.py"


@pytest.fixture(scope="module")
def load_game_roster():
    spec = importlib.util.spec_from_file_location("identity_all22_08c", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.load_game_roster


def _rosters(tmp_path, weekly=True, season=True):
    d = tmp_path / "2024"
    d.mkdir()
    rows = {"team": ["KC", "KC"], "jersey_number": [10, 10], "full_name": ["A", "B"]}
    if weekly:
        pd.DataFrame({**rows, "week": [1, 9]}).to_parquet(d / "roster_weekly.parquet")
    if season:
        pd.DataFrame(rows).iloc[[1]].to_parquet(d / "rosters.parquet")
    return tmp_path


def test_the_games_week_names_the_number(tmp_path, load_game_roster):
    r = load_game_roster(_rosters(tmp_path), 2024, 1)
    assert list(r["full_name"]) == ["A"]


def test_no_week_is_an_error_not_the_season_file(tmp_path, load_game_roster):
    with pytest.raises(SetupError, match="no --week given.*fetch_nflverse_rosters"):
        load_game_roster(_rosters(tmp_path), 2024, None)


def test_a_missing_weekly_file_is_an_error(tmp_path, load_game_roster):
    with pytest.raises(SetupError, match="roster_weekly.parquet does not exist"):
        load_game_roster(_rosters(tmp_path, weekly=False), 2024, 1)


def test_a_week_the_file_lacks_is_an_error(tmp_path, load_game_roster):
    with pytest.raises(SetupError, match="no rows for week 3"):
        load_game_roster(_rosters(tmp_path), 2024, 3)


def test_the_season_roster_only_on_request(tmp_path, load_game_roster):
    r = load_game_roster(_rosters(tmp_path, weekly=False), 2024, 1, allow_season_roster=True)
    assert list(r["full_name"]) == ["B"]
    with pytest.raises(SetupError, match="rosters.parquet does not exist"):
        load_game_roster(tmp_path / "empty", 2024, None, allow_season_roster=True)


def test_08c_has_no_play_1_defaults():
    src = SCRIPT.read_text(encoding="utf-8")
    assert 'default="KC,BAL"' not in src and "default=2024" not in src
