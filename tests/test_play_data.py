"""CPU-only unit tests for nfl_gsplat.play_data."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.play_data import (
    BODY_JOINTS,
    FORMAT_VERSION,
    HEADING_PATTERNS,
    JOINTS,
    LABELS,
    PlayData,
    PlayDataError,
    coerce,
    empty_table,
    error_direction,
    error_m,
    from_viewer_json,
    labels,
    make_meta,
    read,
    validate,
    write,
)
from nfl_gsplat.play_data.schema import COV_COLUMNS, GAP_COLUMNS, GAP_COV_COLUMNS
from nfl_gsplat.pose.forward_kinematics import SMPLX_BODY_PARENTS


def viewer_doc() -> dict:
    """Return a synthetic viewer JSON export matching 05k_render_hifi.py."""
    def _pose(dx: float, dy: float) -> list[list[float]]:
        return [[round(dx + 0.05 * j, 3), round(dy, 3), round(0.8 + 0.02 * j, 3)] for j in range(22)]

    return {
        "play": "play_test_001",
        "fps": 29.97,
        "stride": 2,
        "frames": [390, 392, 394],
        "parents": list(SMPLX_BODY_PARENTS),
        "cameras": {"sideline": {"390": {"K": [1000.0, 1000.0, 960.0, 540.0], "R": [1.0] * 9, "t": [0.0] * 3, "wh": [1920, 1080]}}},
        "gaze": {"15": {"390": [0.15, 0.9]}},
        "teams": {"7": "BAL", "15": "KC"},
        "names": {"15": "15 Patrick Mahomes", "7": "0 Roquan Smith"},
        "los": {"x": 10.5},
        "bodies": {
            "390": [[7, "BAL", _pose(0.0, 2.0)], [15, "KC", _pose(0.0, -2.0)]],
            "392": [[7, "BAL", _pose(0.2, 2.0)], [15, "KC", _pose(0.2, -2.0)]],
            "394": [[7, "BAL", _pose(0.4, 2.0)], [15, "KC", _pose(0.4, -2.0)]],
        },
        "ball": {
            "390": [10.0, 0.0, 1.2],
            "394": [14.5, 1.0, 2.5],
        },
    }


def filter_result() -> PlayData:
    """Return a hand-built PlayData covering all six labels, covariances, multi-path, shares, moves, events."""
    meta = make_meta(
        play="play_filter_001",
        fps=60.0,
        first_frame=100,
        last_frame=106,
        steps=[
            {"name": "kf_update", "kind": "weigh"},
            {"name": "foot_lock", "kind": "rule"},
        ],
    )
    objects = coerce(
        "objects",
        pd.DataFrame({
            "object_id": [1],
            "kind": ["player"],
            "team": ["KC"],
        }),
    )

    # Frame 100 has two paths (0.7, 0.3); frames 100..106 cover all six labels on pelvis path 0.
    iso_gap_cov = (0.01, 0.0, 0.0, 0.01, 0.0, 0.01)
    no_gap = (None, None, None)
    no_gap_cov = (None,) * 6
    rows = [
        (100, 1, "pelvis", 0, 0.7, 1.0, 0.0, 0.9, True, True, (0.04, 0.0, 0.0), iso_gap_cov, None),
        (100, 1, "pelvis", 1, 0.3, 1.2, 0.1, 0.9, True, False, no_gap, no_gap_cov, None),
        (101, 1, "pelvis", 0, None, 1.3, 0.0, 0.9, True, True, (0.35, 0.0, 0.0), iso_gap_cov, None),
        (102, 1, "pelvis", 0, None, 1.6, 0.0, 0.9, True, False, no_gap, no_gap_cov, None),
        (103, 1, "pelvis", 0, None, 1.9, 0.0, 0.9, False, False, no_gap, no_gap_cov, "filter"),
        (104, 1, "pelvis", 0, None, 2.2, 0.0, 0.9, True, True, (0.02, 0.0, 0.0), iso_gap_cov, None),
        (105, 1, "pelvis", 0, None, 2.5, 0.0, 0.9, pd.NA, pd.NA, no_gap, no_gap_cov, None),
        (106, 1, "pelvis", 0, None, 2.8, 0.0, 0.9, False, False, no_gap, no_gap_cov, "body_model"),
    ]
    joints = coerce(
        "joints",
        pd.DataFrame({
            "frame": [r[0] for r in rows],
            "object_id": [r[1] for r in rows],
            "joint": [r[2] for r in rows],
            "path": [r[3] for r in rows],
            "path_weight": [r[4] for r in rows],
            "x": [r[5] for r in rows],
            "y": [r[6] for r in rows],
            "z": [r[7] for r in rows],
            "cov_xx": [0.01] * len(rows),
            "cov_xy": [0.0] * len(rows),
            "cov_xz": [0.0] * len(rows),
            "cov_yy": [0.04] * len(rows),
            "cov_yz": [0.0] * len(rows),
            "cov_zz": [0.09] * len(rows),
            "read_sideline": pd.array([r[8] for r in rows], dtype="boolean"),
            "read_endzone": pd.array([r[9] for r in rows], dtype="boolean"),
            **{col: [r[10][i] for r in rows] for i, col in enumerate(GAP_COLUMNS)},
            **{col: [r[11][i] for r in rows] for i, col in enumerate(GAP_COV_COLUMNS)},
            "filled_by": pd.array([r[12] for r in rows], dtype="string"),
        }),
    )

    names = coerce(
        "names",
        pd.DataFrame({
            "object_id": [1],
            "roster_id": ["00-0033873"],
            "name": ["Patrick Mahomes"],
            "jersey": pd.array([15], dtype="Int64"),
            "share": [0.95],
        }),
    )

    shares = coerce(
        "shares",
        pd.DataFrame({
            "frame": [100, 100, 100, 102, 102],
            "object_id": [1, 1, 1, 1, 1],
            "joint": ["pelvis"] * 5,
            "path": [0, 0, 0, 0, 0],
            "source": ["prediction", "sideline", "endzone", "prediction", "sideline"],
            "share": [0.4, 0.35, 0.25, 0.3, 0.7],
        }),
    )

    moves = coerce(
        "moves",
        pd.DataFrame({
            "frame": [100, 104],
            "object_id": [1, 1],
            "joint": ["pelvis", "pelvis"],
            "path": [0, 0],
            "step": ["kf_update", "foot_lock"],
            "dx": [0.15, 0.03],
            "dy": [0.0, 0.04],
            "dz": [0.0, 0.0],
        }),
    )

    events = coerce(
        "events",
        pd.DataFrame({
            "event": ["snap", "release"],
            "frame": [101.5, 104.25],
            "error_frames": [0.5, None],
            "source": ["worked_out", "film"],
        }),
    )

    data = PlayData(
        meta=meta,
        objects=objects,
        joints=joints,
        names=names,
        shares=shares,
        moves=moves,
        events=events,
    )
    validate(data)
    return data


def test_from_viewer_json_roundtrip_and_labels(tmp_path: Path) -> None:
    doc = viewer_doc()
    data = from_viewer_json(doc)

    assert data.meta["format_version"] == FORMAT_VERSION
    assert data.meta["joints"] == list(JOINTS)
    assert len(BODY_JOINTS) == 22
    assert data.meta["line_of_scrimmage_x"] == pytest.approx(10.5)
    assert len(data.objects) == 3
    assert set(data.objects["object_id"]) == {7, 15, -1}
    assert len(data.joints) == 3 * 2 * 22 + 2

    assert data.names is not None
    names_by_id = data.names.set_index("object_id")
    assert names_by_id.loc[15, "jersey"] == 15
    assert names_by_id.loc[15, "name"] == "Patrick Mahomes"
    assert names_by_id.loc[7, "jersey"] == 0
    assert names_by_id.loc[7, "name"] == "Roquan Smith"

    out_dir = tmp_path / "viewer_play"
    write(data, out_dir)
    reloaded = read(out_dir)

    assert reloaded.meta == data.meta
    pd.testing.assert_frame_equal(reloaded.objects, data.objects)
    pd.testing.assert_frame_equal(reloaded.joints, data.joints)
    assert reloaded.names is not None
    pd.testing.assert_frame_equal(reloaded.names, data.names)
    assert reloaded.shares is None
    assert reloaded.moves is None
    assert reloaded.events is None
    assert data.headings is not None
    assert len(data.headings) == 1
    assert pd.isna(data.headings.loc[0, "camera"])
    assert pd.isna(data.headings.loc[0, "pattern"])
    assert pd.isna(data.headings.loc[0, "error_rad"])
    assert data.headings.loc[0, "heading_rad"] == pytest.approx(0.15)
    assert data.headings.loc[0, "keypoint_score"] == pytest.approx(0.9)
    assert reloaded.headings is not None
    pd.testing.assert_frame_equal(reloaded.headings, data.headings)

    lbls = labels(reloaded)
    assert lbls.dtype == pd.CategoricalDtype(LABELS)
    assert (lbls == "Unknown").all()


def test_filter_result_roundtrip_and_labels(tmp_path: Path) -> None:
    data = filter_result()
    out_dir = tmp_path / "filter_play"
    write(data, out_dir)
    reloaded = read(out_dir)

    assert reloaded.meta == data.meta
    pd.testing.assert_frame_equal(reloaded.objects, data.objects)
    pd.testing.assert_frame_equal(reloaded.joints, data.joints)
    pd.testing.assert_frame_equal(reloaded.names, data.names)
    pd.testing.assert_frame_equal(reloaded.shares, data.shares)
    pd.testing.assert_frame_equal(reloaded.moves, data.moves)
    pd.testing.assert_frame_equal(reloaded.events, data.events)

    pelvis_p0 = reloaded.joints[(reloaded.joints["joint"] == "pelvis") & (reloaded.joints["path"] == 0)]
    lbls = labels(reloaded)
    assert lbls.dtype == pd.CategoricalDtype(LABELS)
    assert lbls.loc[pelvis_p0.index].tolist() == [
        "Measured",
        "Estimated",
        "Estimated",
        "Bridged",
        "Replaced",
        "Unknown",
        "Inferred",
    ]

    lbls_relaxed = labels(reloaded, limits={"measured_level": 0.999})
    assert lbls_relaxed.loc[pelvis_p0.index].tolist() == [
        "Measured",
        "Measured",
        "Estimated",
        "Bridged",
        "Replaced",
        "Unknown",
        "Inferred",
    ]


def test_error_m() -> None:
    data = filter_result()
    joints = data.joints.copy()
    joints.loc[joints.index[-1], ["cov_xx", "cov_xy", "cov_xz", "cov_yy", "cov_yz", "cov_zz"]] = np.nan
    joints.index = [10 + i for i in range(len(joints))]

    errs = error_m(joints)
    assert errs.index.equals(joints.index)
    assert errs.iloc[0] == pytest.approx(0.3)
    assert np.isnan(errs.iloc[-1])


def test_refuses_bad_shares_sum() -> None:
    data = filter_result()
    data.shares.loc[data.shares.index[:3], "share"] = [0.4, 0.3, 0.2]
    with pytest.raises(PlayDataError, match=r"(?s)shares\.parquet.*share"):
        validate(data)


def test_refuses_negative_eigenvalue_covariance() -> None:
    data = filter_result()
    data.joints.loc[data.joints.index[0], "cov_xx"] = -0.05
    with pytest.raises(PlayDataError, match=r"(?s)joints\.parquet.*cov_"):
        validate(data)


def test_refuses_unknown_joint() -> None:
    data = filter_result()
    data.joints.loc[data.joints.index[0], "joint"] = "nose"
    with pytest.raises(PlayDataError, match=r"(?s)joints\.parquet.*joint"):
        validate(data)


def test_refuses_unknown_step_in_moves() -> None:
    data = filter_result()
    data.moves.loc[data.moves.index[0], "step"] = "unknown_step"
    with pytest.raises(PlayDataError, match=r"(?s)moves\.parquet.*step"):
        validate(data)


def test_refuses_duplicate_joints_keys() -> None:
    data = filter_result()
    dup_row = data.joints.iloc[[0]].copy()
    data.joints = coerce("joints", pd.concat([data.joints, dup_row], ignore_index=True))
    with pytest.raises(PlayDataError, match=r"(?s)joints\.parquet.*frame.*object_id.*joint.*path"):
        validate(data)


def test_refuses_bad_multipath_weight_sum() -> None:
    data = filter_result()
    p1_mask = (data.joints["frame"] == 100) & (data.joints["path"] == 1)
    data.joints.loc[p1_mask, "path_weight"] = 0.1
    with pytest.raises(PlayDataError, match=r"(?s)joints\.parquet.*path_weight"):
        validate(data)


def test_refuses_gap_on_single_camera() -> None:
    data = filter_result()
    one_cam = data.joints["frame"] == 102
    data.joints.loc[one_cam, list(GAP_COLUMNS)] = [0.05, 0.0, 0.0]
    with pytest.raises(PlayDataError, match=r"(?s)joints\.parquet.*gap_dx"):
        validate(data)


def test_refuses_pickle_on_read(tmp_path: Path) -> None:
    out_dir = tmp_path / "play_with_pkl"
    write(filter_result(), out_dir)
    (out_dir / "poses_refit.pkl").write_bytes(b"not a real pickle")
    with pytest.raises(PlayDataError, match=r"(?s)poses_refit\.pkl.*pickles are not allowed"):
        read(out_dir)


def test_refuses_missing_joints_on_read(tmp_path: Path) -> None:
    out_dir = tmp_path / "play_missing_joints"
    write(filter_result(), out_dir)
    (out_dir / "joints.parquet").unlink()
    with pytest.raises(PlayDataError, match=r"joints\.parquet"):
        read(out_dir)


def test_refuses_write_to_nonempty_folder_without_overwrite(tmp_path: Path) -> None:
    out_dir = tmp_path / "nonempty"
    data = filter_result()
    write(data, out_dir)
    with pytest.raises(PlayDataError, match=r"not empty|overwrite"):
        write(data, out_dir)


def test_refuses_21_joints_in_viewer_json() -> None:
    doc = viewer_doc()
    doc["bodies"]["390"][1][2] = doc["bodies"]["390"][1][2][:21]
    with pytest.raises(PlayDataError, match=r"(?s)390.*15"):
        from_viewer_json(doc)


def test_refuses_wrong_dtype_frame() -> None:
    data = filter_result()
    data.joints = data.joints.assign(frame=data.joints["frame"].astype("float64"))
    with pytest.raises(PlayDataError, match=r"(?s)joints\.parquet.*frame.*schema\.coerce"):
        validate(data)


def test_overwrite_preserves_unrelated_file_and_read_refuses_it(tmp_path: Path) -> None:
    out_dir = tmp_path / "overwrite_keep_notes"
    write(filter_result(), out_dir)
    notes = out_dir / "notes.txt"
    notes.write_text("unrelated file", encoding="utf-8")

    minimal = from_viewer_json(viewer_doc())
    write(minimal, out_dir, overwrite=True)

    assert notes.read_text(encoding="utf-8") == "unrelated file"
    assert not (out_dir / "events.parquet").exists()
    with pytest.raises(PlayDataError, match=r"notes\.txt"):
        read(out_dir)


def test_empty_optional_tables_and_cameras_npz(tmp_path: Path) -> None:
    data = filter_result()
    data.events = empty_table("events")
    out_dir = tmp_path / "empty_events"
    write(data, out_dir)
    (out_dir / "cameras.npz").write_bytes(b"")

    reloaded = read(out_dir)
    assert reloaded.events is not None
    assert len(reloaded.events) == 0
    pd.testing.assert_frame_equal(reloaded.events, data.events)


def test_from_viewer_json_optional_fields() -> None:
    doc = viewer_doc()
    doc["names"] = {"15": "Patrick Mahomes"}
    del doc["ball"]
    del doc["los"]

    data = from_viewer_json(doc, clip_offset_frames=-15)
    assert data.meta["clip_offset_frames"] == -15
    assert data.meta["line_of_scrimmage_x"] is None
    assert set(data.objects["object_id"]) == {7, 15}
    assert data.names is not None
    assert len(data.names) == 1
    assert pd.isna(data.names.loc[0, "jersey"])
    assert data.names.loc[0, "name"] == "Patrick Mahomes"

    doc_no_names = viewer_doc()
    del doc_no_names["names"]
    data_no_names = from_viewer_json(doc_no_names)
    assert data_no_names.names is None


def _two_cam_play(
    gaps: list[tuple[float | None, float | None, float | None]],
    gap_covs: list[tuple[float | None, ...]],
) -> PlayData:
    n = len(gaps)
    meta = make_meta(play="play_gap_test", fps=60.0, first_frame=1, last_frame=n)
    objects = coerce("objects", pd.DataFrame({"object_id": [1], "kind": ["player"], "team": ["KC"]}))
    joints = coerce(
        "joints",
        pd.DataFrame({
            "frame": list(range(1, n + 1)),
            "object_id": [1] * n,
            "joint": ["pelvis"] * n,
            "path": [0] * n,
            "path_weight": [np.nan] * n,
            "x": [0.0] * n,
            "y": [0.0] * n,
            "z": [1.0] * n,
            **{col: [np.nan] * n for col in COV_COLUMNS},
            "read_sideline": pd.array([True] * n, dtype="boolean"),
            "read_endzone": pd.array([True] * n, dtype="boolean"),
            **{col: [g[i] for g in gaps] for i, col in enumerate(GAP_COLUMNS)},
            **{col: [c[i] for c in gap_covs] for i, col in enumerate(GAP_COV_COLUMNS)},
            "filled_by": pd.array([pd.NA] * n, dtype="string"),
        }),
    )
    data = PlayData(meta=meta, objects=objects, joints=joints)
    validate(data)
    return data


def _headings_play() -> PlayData:
    meta = make_meta(play="play_headings_001", fps=60.0, first_frame=100, last_frame=106)
    objects = coerce(
        "objects",
        pd.DataFrame({
            "object_id": [1, 2, -1],
            "kind": ["player", "official", "ball"],
            "team": pd.array(["KC", pd.NA, pd.NA], dtype="string"),
        }),
    )
    joints = coerce(
        "joints",
        pd.DataFrame({
            "frame": [100, 100],
            "object_id": [1, -1],
            "joint": ["pelvis", "ball"],
            "path": [0, 0],
            "path_weight": [np.nan, np.nan],
            "x": [0.0, 5.0],
            "y": [0.0, 0.0],
            "z": [1.0, 1.5],
            **{col: [np.nan, np.nan] for col in COV_COLUMNS},
            "read_sideline": pd.array([True, True], dtype="boolean"),
            "read_endzone": pd.array([False, False], dtype="boolean"),
            **{col: [np.nan, np.nan] for col in GAP_COLUMNS},
            **{col: [np.nan, np.nan] for col in GAP_COV_COLUMNS},
            "filled_by": pd.array([pd.NA, pd.NA], dtype="string"),
        }),
    )
    headings = coerce(
        "headings",
        pd.DataFrame({
            "frame": [100, 100, 101],
            "object_id": [1, 1, 2],
            "camera": pd.array(["sideline", "endzone", pd.NA], dtype="string"),
            "heading_rad": [0.5, -2.1, np.pi],
            "pattern": pd.array([HEADING_PATTERNS[0], HEADING_PATTERNS[1], HEADING_PATTERNS[2]], dtype="string"),
            "keypoint_score": [0.85, 0.7, np.nan],
            "error_rad": [0.2, np.nan, 0.0],
        }),
    )
    data = PlayData(meta=meta, objects=objects, joints=joints, headings=headings)
    validate(data)
    return data


def test_measured_within_anisotropic_gap_covariance() -> None:
    cov_x_wide = (0.25, 0.0, 0.0, 0.01, 0.0, 0.01)
    data = _two_cam_play(
        gaps=[(0.3, 0.0, 0.0), (0.0, 0.3, 0.0)],
        gap_covs=[cov_x_wide, cov_x_wide],
    )
    assert labels(data).tolist() == ["Measured", "Estimated"]


def test_two_cameras_gap_without_gap_covariance_is_estimated() -> None:
    data = _two_cam_play(gaps=[(0.01, 0.0, 0.0)], gap_covs=[(None,) * 6])
    assert labels(data).tolist() == ["Estimated"]


def test_singular_gap_covariance_range_check() -> None:
    cov_no_z = (0.04, 0.0, 0.0, 0.04, 0.0, 0.0)
    data = _two_cam_play(
        gaps=[(0.01, 0.0, 0.05), (0.01, 0.0, 0.0)],
        gap_covs=[cov_no_z, cov_no_z],
    )
    assert labels(data).tolist() == ["Estimated", "Measured"]


def test_labels_limit_override_leaves_files_untouched(tmp_path: Path) -> None:
    data = _two_cam_play(
        gaps=[(0.3, 0.0, 0.0)],
        gap_covs=[(0.01, 0.0, 0.0, 0.01, 0.0, 0.01)],
    )
    out_dir = tmp_path / "borderline"
    write(data, out_dir)
    before = {p.name: p.read_bytes() for p in out_dir.iterdir()}

    reloaded = read(out_dir)
    assert labels(reloaded).tolist() == ["Estimated"]
    assert labels(reloaded, limits={"measured_level": 0.99}).tolist() == ["Measured"]
    assert {p.name: p.read_bytes() for p in out_dir.iterdir()} == before


def test_refuses_partial_gap() -> None:
    data = filter_result()
    row_mask = (data.joints["frame"] == 100) & (data.joints["path"] == 0)
    data.joints.loc[row_mask, "gap_dy"] = np.nan
    with pytest.raises(PlayDataError, match=r"(?s)joints\.parquet.*gap_dx"):
        validate(data)


def test_refuses_gap_covariance_without_gap() -> None:
    data = filter_result()
    one_cam = data.joints["frame"] == 102
    data.joints.loc[one_cam, list(GAP_COV_COLUMNS)] = [0.01, 0.0, 0.0, 0.01, 0.0, 0.01]
    with pytest.raises(PlayDataError, match=r"(?s)joints\.parquet.*gap_cov_"):
        validate(data)


def test_refuses_non_psd_gap_covariance() -> None:
    data = filter_result()
    row_mask = (data.joints["frame"] == 100) & (data.joints["path"] == 0)
    data.joints.loc[row_mask, "gap_cov_xx"] = -0.05
    with pytest.raises(PlayDataError, match=r"(?s)joints\.parquet.*gap_cov_"):
        validate(data)


@pytest.mark.parametrize("bad_level", [0.0, 1.0, 1.5])
def test_refuses_out_of_range_measured_level(bad_level: float) -> None:
    data = filter_result()
    data.meta["label_limits"]["measured_level"] = bad_level
    with pytest.raises(PlayDataError, match=r"(?s)meta\.json.*measured_level"):
        validate(data)


def test_refuses_legacy_measured_gap_m_in_meta() -> None:
    data = filter_result()
    del data.meta["label_limits"]["measured_level"]
    data.meta["label_limits"]["measured_gap_m"] = 0.10
    with pytest.raises(PlayDataError, match=r"(?s)meta\.json.*measured_level"):
        validate(data)


def test_error_direction() -> None:
    u = np.array([-1.0, 1.0, 0.0]) / np.sqrt(2.0)
    rot_cov = 0.25 * np.outer(u, u) + 0.01 * (np.eye(3) - np.outer(u, u))
    covs = [
        (0.25, 0.0, 0.0, 0.01, 0.0, 0.01),
        (rot_cov[0, 0], rot_cov[0, 1], rot_cov[0, 2], rot_cov[1, 1], rot_cov[1, 2], rot_cov[2, 2]),
        (0.04, 0.0, 0.0, 0.04, 0.0, 0.04),
        (np.nan,) * 6,
    ]
    n = len(covs)
    joints = coerce(
        "joints",
        pd.DataFrame({
            "frame": list(range(1, n + 1)),
            "object_id": [1] * n,
            "joint": ["pelvis"] * n,
            "path": [0] * n,
            "path_weight": [np.nan] * n,
            "x": [0.0] * n,
            "y": [0.0] * n,
            "z": [1.0] * n,
            **{col: [c[i] for c in covs] for i, col in enumerate(COV_COLUMNS)},
            "read_sideline": pd.array([pd.NA] * n, dtype="boolean"),
            "read_endzone": pd.array([pd.NA] * n, dtype="boolean"),
            **{col: [np.nan] * n for col in GAP_COLUMNS},
            **{col: [np.nan] * n for col in GAP_COV_COLUMNS},
            "filled_by": pd.array([pd.NA] * n, dtype="string"),
        }),
    )
    joints.index = [10 + i for i in range(n)]

    dirs = error_direction(joints)
    assert dirs.index.equals(joints.index)
    assert list(dirs.columns) == ["dir_x", "dir_y", "dir_z"]
    assert np.allclose(dirs.iloc[0].to_numpy(), [1.0, 0.0, 0.0])
    rot_dir = dirs.iloc[1].to_numpy()
    assert np.linalg.norm(rot_dir) == pytest.approx(1.0)
    assert rot_dir[0] > 0.0
    assert np.allclose(rot_dir, [1.0 / np.sqrt(2.0), -1.0 / np.sqrt(2.0), 0.0])
    assert dirs.iloc[2].isna().all()
    assert dirs.iloc[3].isna().all()

    empty_dirs = error_direction(empty_table("joints"))
    assert len(empty_dirs) == 0
    assert list(empty_dirs.columns) == ["dir_x", "dir_y", "dir_z"]


def test_headings_roundtrip(tmp_path: Path) -> None:
    data = _headings_play()
    out_dir = tmp_path / "headings_play"
    write(data, out_dir)
    reloaded = read(out_dir)
    assert reloaded.headings is not None
    pd.testing.assert_frame_equal(reloaded.headings, data.headings)


def test_headings_refusals() -> None:
    bad_cases: list[tuple[dict[str, object], str]] = [
        ({"camera": "overhead"}, r"(?s)headings\.parquet.*camera"),
        ({"pattern": "eyebrows"}, r"(?s)headings\.parquet.*pattern"),
        ({"heading_rad": 4.0}, r"(?s)headings\.parquet.*heading_rad"),
        ({"heading_rad": -4.0}, r"(?s)headings\.parquet.*heading_rad"),
        ({"heading_rad": np.inf}, r"(?s)headings\.parquet.*heading_rad"),
        ({"keypoint_score": 1.2}, r"(?s)headings\.parquet.*keypoint_score"),
        ({"keypoint_score": -0.1}, r"(?s)headings\.parquet.*keypoint_score"),
        ({"error_rad": -0.05}, r"(?s)headings\.parquet.*error_rad"),
        ({"error_rad": np.inf}, r"(?s)headings\.parquet.*error_rad"),
        ({"object_id": -1}, r"(?s)headings\.parquet.*object_id"),
        ({"object_id": 999}, r"(?s)headings\.parquet.*object_id"),
        ({"frame": 99}, r"(?s)headings\.parquet.*frame"),
        ({"frame": 107}, r"(?s)headings\.parquet.*frame"),
    ]
    for updates, pattern in bad_cases:
        data = _headings_play()
        assert data.headings is not None
        for col, val in updates.items():
            data.headings.loc[data.headings.index[0], col] = val
        with pytest.raises(PlayDataError, match=pattern):
            validate(data)

    dup_data = _headings_play()
    assert dup_data.headings is not None
    null_row = dup_data.headings.iloc[[2]].copy()
    dup_data.headings = coerce("headings", pd.concat([dup_data.headings, null_row], ignore_index=True))
    with pytest.raises(PlayDataError, match=r"(?s)headings\.parquet.*frame.*object_id.*camera"):
        validate(dup_data)


def test_from_viewer_json_gaze_variants() -> None:
    doc = viewer_doc()
    doc["look"] = {"15": {"390": [1.0, 0.0, 0.0]}}
    doc["eye"] = {"15": {"390": [0.0, 0.0, 1.0]}}
    with_extras = from_viewer_json(doc)
    assert with_extras.headings is not None
    assert len(with_extras.headings) == 1
    row = with_extras.headings.iloc[0]
    assert (int(row["frame"]), int(row["object_id"])) == (390, 15)
    assert row["heading_rad"] == pytest.approx(0.15)
    assert row["keypoint_score"] == pytest.approx(0.9)
    assert pd.isna(row["camera"]) and pd.isna(row["pattern"]) and pd.isna(row["error_rad"])

    doc_absent = viewer_doc()
    del doc_absent["gaze"]
    assert from_viewer_json(doc_absent).headings is None

    doc_empty = viewer_doc()
    doc_empty["gaze"] = {}
    empty_res = from_viewer_json(doc_empty)
    assert empty_res.headings is not None
    assert len(empty_res.headings) == 0

    doc_bad_id = viewer_doc()
    doc_bad_id["gaze"] = {"999": {"390": [0.1, 0.8]}}
    with pytest.raises(PlayDataError, match=r"(?s)999.*gaze.*bodies"):
        from_viewer_json(doc_bad_id)

    doc_bad_frame = viewer_doc()
    doc_bad_frame["gaze"] = {"15": {"389": [0.1, 0.8]}}
    with pytest.raises(PlayDataError, match=r"(?s)389.*gaze.*bodies"):
        from_viewer_json(doc_bad_frame)



# --- all-or-nothing write (review item C16) ---------------------------------

import os  # noqa: E402

import nfl_gsplat.play_data.io as play_data_io  # noqa: E402


class _Crash(Exception):
    pass


def _snapshot(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


def _hidden(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir() if p.name.startswith(".") or p.name.endswith(".tmp"))


def _assert_same(a: PlayData, b: PlayData) -> None:
    assert a.meta == b.meta
    for name in ("objects", "joints", "names", "shares", "moves", "events", "headings"):
        left, right = getattr(a, name), getattr(b, name)
        if left is None or right is None:
            assert left is None and right is None, name
        else:
            pd.testing.assert_frame_equal(left, right)


def test_write_round_trip_leaves_no_staging(tmp_path: Path) -> None:
    out_dir = tmp_path / "play"
    first = filter_result()
    write(first, out_dir)
    _assert_same(read(out_dir), first)
    second = from_viewer_json(viewer_doc())
    write(second, out_dir, overwrite=True)
    _assert_same(read(out_dir), second)
    assert not (out_dir / "events.parquet").exists()  # an owned file the new set lacks is dropped
    assert _hidden(out_dir) == []


def test_crash_while_staging_keeps_old_set_and_leaves_no_temp(tmp_path: Path, monkeypatch) -> None:
    out_dir = tmp_path / "play"
    old = filter_result()
    write(old, out_dir)
    before = _snapshot(out_dir)

    real = pd.DataFrame.to_parquet
    calls = {"n": 0}

    def crash_after_first(self, *args, **kwargs):  # meta.json and objects.parquet land, joints dies
        calls["n"] += 1
        if calls["n"] > 1:
            raise _Crash("disk died after the first table")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pd.DataFrame, "to_parquet", crash_after_first)
    with pytest.raises(_Crash):
        write(from_viewer_json(viewer_doc()), out_dir, overwrite=True)
    monkeypatch.undo()

    assert calls["n"] == 2
    assert _snapshot(out_dir) == before  # old events.parquet kept, nothing half-new
    assert _hidden(out_dir) == []
    _assert_same(read(out_dir), old)


def test_ctrl_c_while_staging_keeps_old_set(tmp_path: Path, monkeypatch) -> None:
    out_dir = tmp_path / "play"
    write(filter_result(), out_dir)
    before = _snapshot(out_dir)

    def interrupted(path, fill):
        raise KeyboardInterrupt

    monkeypatch.setattr(play_data_io, "_write_synced", interrupted)
    with pytest.raises(KeyboardInterrupt):
        write(filter_result(), out_dir, overwrite=True)
    assert _snapshot(out_dir) == before
    assert _hidden(out_dir) == []


def test_crash_while_swapping_is_refused_until_rewritten(tmp_path: Path, monkeypatch) -> None:
    out_dir = tmp_path / "play"
    write(filter_result(), out_dir)

    real_replace = os.replace
    calls = {"n": 0}

    def replace_then_fail(src, dst):
        calls["n"] += 1
        if calls["n"] > 2:  # 1: the commit rename, 2: the first file, 3: crash
            raise PermissionError("file held open by another program")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", replace_then_fail)
    new = from_viewer_json(viewer_doc())
    with pytest.raises(PlayDataError, match=r"(?s)part way.*overwrite=True"):
        write(new, out_dir, overwrite=True)
    monkeypatch.setattr(os, "replace", real_replace)

    with pytest.raises(PlayDataError, match=r"(?s)interrupted while swapping.*overwrite=True"):
        read(out_dir)

    write(new, out_dir, overwrite=True)
    _assert_same(read(out_dir), new)
    assert _hidden(out_dir) == []


def test_leftover_staging_from_a_killed_write_is_ignored_then_cleaned(tmp_path: Path) -> None:
    out_dir = tmp_path / "play"
    old = filter_result()
    write(old, out_dir)
    junk = out_dir / ".play_data.staging-killed"
    junk.mkdir()
    (junk / "meta.json").write_text("{half", encoding="utf-8")

    _assert_same(read(out_dir), old)  # never committed: the old set is still the answer
    write(old, out_dir, overwrite=True)
    assert _hidden(out_dir) == []


def test_first_write_after_a_killed_first_write_needs_no_overwrite(tmp_path: Path) -> None:
    out_dir = tmp_path / "play"
    (out_dir / ".play_data.staging-killed").mkdir(parents=True)
    data = filter_result()
    write(data, out_dir)
    _assert_same(read(out_dir), data)
    assert _hidden(out_dir) == []


def test_leftover_commit_from_a_killed_swap_is_refused_then_cleaned(tmp_path: Path) -> None:
    out_dir = tmp_path / "play"
    data = filter_result()
    write(data, out_dir)
    (out_dir / ".play_data.commit-killed").mkdir()
    with pytest.raises(PlayDataError, match=r"interrupted while swapping"):
        read(out_dir)
    with pytest.raises(PlayDataError, match=r"not empty|overwrite"):
        write(data, out_dir)
    write(data, out_dir, overwrite=True)
    _assert_same(read(out_dir), data)
    assert _hidden(out_dir) == []


def test_owned_name_taken_by_a_folder_is_refused_before_touching_files(tmp_path: Path) -> None:
    out_dir = tmp_path / "play"
    write(filter_result(), out_dir)
    (out_dir / "events.parquet").unlink()
    (out_dir / "events.parquet").mkdir()
    before = _snapshot(out_dir)
    with pytest.raises(PlayDataError, match=r"events\.parquet is a folder"):
        write(filter_result(), out_dir, overwrite=True)
    assert _snapshot(out_dir) == before
    assert _hidden(out_dir) == []


def test_fractional_clip_offset_round_trips(tmp_path) -> None:
    """C13: a sub-frame offset is kept, not cast to int (-14.5 used to come back as -14)."""
    from nfl_gsplat.play_data.schema import PlayDataError

    data = from_viewer_json(viewer_doc(), clip_offset_frames=-14.5)
    assert data.meta["clip_offset_frames"] == -14.5
    out_dir = tmp_path / "frac"
    write(data, out_dir)
    assert read(out_dir).meta["clip_offset_frames"] == -14.5
    whole = from_viewer_json(viewer_doc(), clip_offset_frames=np.float64(-15.0))
    assert whole.meta["clip_offset_frames"] == -15 and isinstance(whole.meta["clip_offset_frames"], int)
    with pytest.raises(PlayDataError):
        from_viewer_json(viewer_doc(), clip_offset_frames=float("nan"))
