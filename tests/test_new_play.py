from __future__ import annotations

import pytest

from nfl_gsplat.season.scaffold import scaffold_play
from nfl_gsplat.utils.meta import load_meta


def test_scaffold_creates_folder_and_meta(tmp_path):
    pd = scaffold_play(tmp_path / "data", season="2024", week=1,
                       away="NO", home="ATL", play="play_001", fps=30.0,
                       gsis_play_id="36")
    assert pd.dir == tmp_path / "data" / "2024" / "week_01" / "NO_at_ATL" / "play_001"
    assert pd.dir.is_dir()
    m = load_meta(pd.meta_yaml)
    assert m.game_teams == ("ATL", "NO")
    assert m.fps == 30.0
    assert m.gsis_play_id == "36"


def test_scaffold_refuses_overwrite(tmp_path):
    scaffold_play(tmp_path / "data", season="2024", week=1, away="NO",
                  home="ATL", play="play_001")
    with pytest.raises(FileExistsError):
        scaffold_play(tmp_path / "data", season="2024", week=1, away="NO",
                      home="ATL", play="play_001")


def test_scaffold_force_overwrites(tmp_path):
    scaffold_play(tmp_path / "data", season="2024", week=1, away="NO",
                  home="ATL", play="play_001", fps=30.0)
    pd = scaffold_play(tmp_path / "data", season="2024", week=1, away="NO",
                       home="ATL", play="play_001", fps=60.0, force=True)
    assert load_meta(pd.meta_yaml).fps == 60.0


def test_scaffold_home_no_and_coloured_kit(tmp_path):
    pd = scaffold_play(tmp_path / "data", season="2024", week=1, away="ATL",
                       home="NO", play="play_001", coloured_kit="NO")
    m = load_meta(pd.meta_yaml)
    assert m.home_team == "NO"
    assert m.away_team == "ATL"
    assert m.coloured_kit == "NO"
    assert m.white_kit == "ATL"


def test_scaffold_rejects_unknown_coloured_kit(tmp_path):
    with pytest.raises(ValueError, match="coloured_kit"):
        scaffold_play(tmp_path / "data", season="2024", week=1, away="ATL",
                      home="NO", play="play_001", coloured_kit="KC")


def test_scaffold_offence(tmp_path):
    pd = scaffold_play(tmp_path / "data", season="2024", week=1, away="ATL",
                       home="NO", play="play_001", coloured_kit="NO", offence="ATL")
    assert load_meta(pd.meta_yaml).offence == "ATL"


def test_scaffold_without_offence_leaves_the_key_out(tmp_path):
    pd = scaffold_play(tmp_path / "data", season="2024", week=1, away="ATL",
                       home="NO", play="play_001")
    assert "offence" not in pd.meta_yaml.read_text()
    assert load_meta(pd.meta_yaml).offence is None


def test_scaffold_rejects_unknown_offence(tmp_path):
    with pytest.raises(ValueError, match="offence"):
        scaffold_play(tmp_path / "data", season="2024", week=1, away="ATL",
                      home="NO", play="play_001", offence="KC")


def test_new_play_script_takes_offence(tmp_path):
    import importlib.util
    from pathlib import Path

    from typer.testing import CliRunner

    path = Path(__file__).resolve().parents[1] / "scripts" / "new_play.py"
    spec = importlib.util.spec_from_file_location("new_play_script", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    res = CliRunner().invoke(mod.app, ["--season", "2024", "--week", "1", "--away", "ATL", "--home", "NO",
                                       "--offence", "ATL", "--data-root", str(tmp_path / "data")])
    assert res.exit_code == 0, res.output
    meta = tmp_path / "data" / "2024" / "week_01" / "ATL_at_NO" / "play_001" / "meta.yaml"
    assert load_meta(meta).offence == "ATL"
