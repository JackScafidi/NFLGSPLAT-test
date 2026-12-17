from __future__ import annotations

import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.utils.meta import PlayMeta, load_meta, load_play_meta, main, shell_exports

_VALID = """\
season: 2024
week: 1
home_team: ATL
away_team: "NO"
fps: 30.0
gsis_play_id: 36
"""


def test_load_meta_valid(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID)
    m = load_meta(p)
    assert isinstance(m, PlayMeta)
    assert m.season == "2024"
    assert m.week == 1
    assert m.game_teams == ("ATL", "NO")
    assert m.fps == 30.0
    assert m.gsis_play_id == "36"


def test_load_meta_missing_file(tmp_path):
    with pytest.raises(SetupError, match="meta.yaml"):
        load_meta(tmp_path / "nope.yaml")


def test_load_meta_boolean_team_abbrev(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text("season: 2024\nweek: 1\nhome_team: ATL\naway_team: NO\nfps: 30\n")
    with pytest.raises(SetupError, match="quote"):
        load_meta(p)


def test_load_meta_missing_required(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text("season: 2024\nweek: 1\nhome_team: ATL\nfps: 30\n")
    with pytest.raises(SetupError, match="away_team"):
        load_meta(p)


def test_load_meta_parses_calib_hints(tmp_path):
    from nfl_gsplat.utils.meta import load_meta
    p = tmp_path / "meta.yaml"
    p.write_text(
        'season: 2025\nweek: 4\nhome_team: AZ\naway_team: "SEA"\nfps: 59.94\n'
        "calib_hints:\n"
        "  sideline: {ref_frame: 0, ref_x: 866, yard: 30, side: away, increasing: right}\n"
        "  endzone:  {ref_frame: 5, ref_x: 540, yard: 50, side: mid, increasing: left}\n"
    )
    m = load_meta(p)
    assert set(m.calib_hints) == {"sideline", "endzone"}
    h = m.calib_hints["sideline"]
    assert (h.ref_frame, h.ref_x, h.yard, h.side, h.increasing) == (0, 866.0, 30, "away", "right")
    assert m.calib_hints["endzone"].side == "mid"


def test_calib_hints_default_empty(tmp_path):
    from nfl_gsplat.utils.meta import load_meta
    p = tmp_path / "meta.yaml"
    p.write_text('season: 2025\nweek: 4\nhome_team: AZ\naway_team: "SEA"\nfps: 30\n')
    assert load_meta(p).calib_hints == {}


def test_calib_hint_bad_side_raises(tmp_path):
    import pytest
    from nfl_gsplat.errors import SetupError
    from nfl_gsplat.utils.meta import load_meta
    p = tmp_path / "meta.yaml"
    p.write_text(
        'season: 2025\nweek: 4\nhome_team: AZ\naway_team: "SEA"\nfps: 30\n'
        "calib_hints:\n  sideline: {ref_frame: 0, ref_x: 5, yard: 30, side: nope, increasing: right}\n"
    )
    with pytest.raises(SetupError, match="side"):
        load_meta(p)


def test_calib_hint_bad_increasing_raises(tmp_path):
    import pytest
    from nfl_gsplat.errors import SetupError
    from nfl_gsplat.utils.meta import load_meta
    p = tmp_path / "meta.yaml"
    p.write_text(
        'season: 2025\nweek: 4\nhome_team: AZ\naway_team: "SEA"\nfps: 30\n'
        "calib_hints:\n  sideline: {ref_frame: 0, ref_x: 5, yard: 30, side: away, increasing: diagonal}\n"
    )
    with pytest.raises(SetupError, match="increasing"):
        load_meta(p)


def test_endzone_anchor_absent_is_none(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID)
    assert load_meta(p).endzone_anchor is None


def test_endzone_anchor_parses_two_lines(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(
        _VALID + "endzone_anchor:\n  lines:\n"
        "    - {point_px: [120, 340], world_x_m: -18.288}\n"
        "    - {point_px: [520, 340], world_x_m: 0.0}\n"
    )
    m = load_meta(p)
    assert m.endzone_anchor == {
        "lines": [
            {"point_px": [120.0, 340.0], "world_x_m": -18.288},
            {"point_px": [520.0, 340.0], "world_x_m": 0.0},
        ]
    }


def test_endzone_anchor_wrong_count_raises(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(
        _VALID + "endzone_anchor:\n  lines:\n"
        "    - {point_px: [120, 340], world_x_m: -18.288}\n"
    )
    with pytest.raises(SetupError, match="TWO"):
        load_meta(p)


def test_endzone_anchor_missing_lines_key_raises(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID + "endzone_anchor: {}\n")
    with pytest.raises(SetupError, match="lines"):
        load_meta(p)


def test_coloured_kit_loads_and_kit_helpers(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID + "coloured_kit: ATL\n")
    m = load_meta(p)
    assert m.coloured_kit == "ATL"
    assert m.white_kit == "NO"
    assert m.kit_team(True) == "ATL"
    assert m.kit_team(False) == "NO"
    assert m.teams == ("ATL", "NO")


def test_coloured_kit_boolean_raises(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID + "coloured_kit: NO\n")
    with pytest.raises(SetupError, match="quote"):
        load_meta(p)


def test_coloured_kit_unknown_team_raises(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID + "coloured_kit: KC\n")
    with pytest.raises(SetupError) as exc_info:
        load_meta(p)
    msg = str(exc_info.value)
    assert "ATL" in msg and "NO" in msg


def test_offence_loads(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID + "offence: NO\n".replace("NO", '"NO"'))
    assert load_meta(p).offence == "NO"


def test_offence_is_optional_and_has_no_default(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID)
    assert load_meta(p).offence is None


def test_offence_boolean_raises(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID + "offence: NO\n")
    with pytest.raises(SetupError, match="quote"):
        load_meta(p)


def test_offence_unknown_team_raises(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID + "offence: KC\n")
    with pytest.raises(SetupError) as exc_info:
        load_meta(p)
    msg = str(exc_info.value)
    assert "ATL" in msg and "NO" in msg


def test_white_kit_without_coloured_kit_raises(tmp_path):
    p = tmp_path / "meta.yaml"
    p.write_text(_VALID)
    m = load_meta(p)
    assert m.coloured_kit is None
    with pytest.raises(SetupError, match="coloured_kit:"):
        _ = m.white_kit
    with pytest.raises(SetupError, match="coloured_kit:"):
        m.kit_team(True)
    with pytest.raises(SetupError, match="coloured_kit:"):
        m.kit_team(False)


def test_load_play_meta(tmp_path):
    (tmp_path / "meta.yaml").write_text(_VALID)
    m = load_play_meta(tmp_path)
    assert m.teams == ("ATL", "NO")


def test_load_play_meta_missing_names_path(tmp_path):
    expected = tmp_path / "meta.yaml"
    with pytest.raises(SetupError) as exc_info:
        load_play_meta(tmp_path)
    assert str(expected) in str(exc_info.value)


def test_shell_exports():
    base = PlayMeta(season="2024", week=1, home_team="ATL", away_team="NO", fps=30.0)
    assert shell_exports(base) == [
        "export NFLG_SEASON=2024",
        "export NFLG_WEEK=1",
        "export NFLG_HOME=ATL",
        "export NFLG_AWAY=NO",
        "export NFLG_FPS=30.0",
    ]
    with_kit = PlayMeta(
        season="2024 fall", week=1, home_team="ATL", away_team="NO",
        fps=30.0, coloured_kit="ATL",
    )
    assert shell_exports(with_kit) == [
        "export NFLG_SEASON='2024 fall'",
        "export NFLG_WEEK=1",
        "export NFLG_HOME=ATL",
        "export NFLG_AWAY=NO",
        "export NFLG_FPS=30.0",
        "export NFLG_COLOURED_KIT=ATL",
        "export NFLG_WHITE_KIT=NO",
    ]


def test_shell_exports_offence_only_when_set():
    base = PlayMeta(season="2024", week=1, home_team="ATL", away_team="NO", fps=30.0)
    assert not any("OFFENCE" in line for line in shell_exports(base))
    with_off = PlayMeta(season="2024", week=1, home_team="ATL", away_team="NO", fps=30.0,
                        coloured_kit="ATL", offence="NO")
    assert shell_exports(with_off)[-1] == "export NFLG_OFFENCE=NO"


def test_main_shell_and_human(tmp_path, capsys):
    (tmp_path / "meta.yaml").write_text(_VALID + "coloured_kit: ATL\n")
    main(["--shell", str(tmp_path)])
    assert capsys.readouterr().out.splitlines() == [
        "export NFLG_SEASON=2024",
        "export NFLG_WEEK=1",
        "export NFLG_HOME=ATL",
        "export NFLG_AWAY=NO",
        "export NFLG_FPS=30.0",
        "export NFLG_COLOURED_KIT=ATL",
        "export NFLG_WHITE_KIT=NO",
    ]
    main([str(tmp_path)])
    out = capsys.readouterr().out
    assert "ATL" in out and "NO" in out


def test_main_missing_meta_exits_1(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc_info:
        main([str(tmp_path)])
    assert exc_info.value.code == 1
    assert str(tmp_path / "meta.yaml") in capsys.readouterr().err
