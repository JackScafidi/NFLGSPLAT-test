"""Schema definitions, coercion, metadata construction and validation for play data."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from typing import Any

import numpy as np
import pandas as pd

from nfl_gsplat.errors import PipelineError

FORMAT_VERSION = "1.0"

BODY_JOINTS: tuple[str, ...] = (
    "pelvis",
    "left_hip",
    "right_hip",
    "spine1",
    "left_knee",
    "right_knee",
    "spine2",
    "left_ankle",
    "right_ankle",
    "spine3",
    "left_foot",
    "right_foot",
    "neck",
    "left_collar",
    "right_collar",
    "head",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
)
BALL_JOINT = "ball"
JOINTS: tuple[str, ...] = BODY_JOINTS + (BALL_JOINT,)
BALL_OBJECT_ID = -1

CAMERAS: tuple[str, ...] = ("sideline", "endzone")
OBJECT_KINDS: tuple[str, ...] = ("player", "official", "ball")
STEP_KINDS: tuple[str, ...] = ("read", "weigh", "rule")
EVENT_SOURCES: tuple[str, ...] = ("film", "typed", "worked_out")
HEADING_PATTERNS: tuple[str, ...] = ("nose_both_ears", "nose_one_ear", "both_ears_no_nose")
LABELS: tuple[str, ...] = ("Unknown", "Replaced", "Measured", "Estimated", "Bridged", "Inferred")
DEFAULT_LABEL_LIMITS: dict[str, float] = {"measured_level": 0.95, "moved_m": 0.01}

COV_COLUMNS: tuple[str, ...] = ("cov_xx", "cov_xy", "cov_xz", "cov_yy", "cov_yz", "cov_zz")
GAP_COLUMNS: tuple[str, ...] = ("gap_dx", "gap_dy", "gap_dz")
GAP_COV_COLUMNS: tuple[str, ...] = (
    "gap_cov_xx",
    "gap_cov_xy",
    "gap_cov_xz",
    "gap_cov_yy",
    "gap_cov_yz",
    "gap_cov_zz",
)
FIELD_FRAME = "metres; origin at the centre of the field; +x toward the home end zone; +z up; turf at z = 0"

REQUIRED_FILES: tuple[str, ...] = ("meta.json", "objects.parquet", "joints.parquet")
OPTIONAL_TABLES: tuple[str, ...] = ("names", "shares", "moves", "events", "headings")
ALLOWED_EXTRA_FILES: tuple[str, ...] = ("cameras.npz",)

OBJECTS_COLUMNS: dict[str, str] = {
    "object_id": "int64",
    "kind": "string",
    "team": "string",
}

JOINTS_COLUMNS: dict[str, str] = {
    "frame": "int64",
    "object_id": "int64",
    "joint": "string",
    "path": "int64",
    "path_weight": "float64",
    "x": "float64",
    "y": "float64",
    "z": "float64",
    **{col: "float64" for col in COV_COLUMNS},
    "read_sideline": "boolean",
    "read_endzone": "boolean",
    **{col: "float64" for col in GAP_COLUMNS},
    **{col: "float64" for col in GAP_COV_COLUMNS},
    "filled_by": "string",
}

NAMES_COLUMNS: dict[str, str] = {
    "object_id": "int64",
    "roster_id": "string",
    "name": "string",
    "jersey": "Int64",
    "share": "float64",
}

SHARES_COLUMNS: dict[str, str] = {
    "frame": "int64",
    "object_id": "int64",
    "joint": "string",
    "path": "int64",
    "source": "string",
    "share": "float64",
}

MOVES_COLUMNS: dict[str, str] = {
    "frame": "int64",
    "object_id": "int64",
    "joint": "string",
    "path": "int64",
    "step": "string",
    "dx": "float64",
    "dy": "float64",
    "dz": "float64",
}

EVENTS_COLUMNS: dict[str, str] = {
    "event": "string",
    "frame": "float64",
    "error_frames": "float64",
    "source": "string",
}

HEADINGS_COLUMNS: dict[str, str] = {
    "frame": "int64",
    "object_id": "int64",
    "camera": "string",
    "heading_rad": "float64",
    "pattern": "string",
    "keypoint_score": "float64",
    "error_rad": "float64",
}

TABLE_COLUMNS: dict[str, dict[str, str]] = {
    "objects": OBJECTS_COLUMNS,
    "joints": JOINTS_COLUMNS,
    "names": NAMES_COLUMNS,
    "shares": SHARES_COLUMNS,
    "moves": MOVES_COLUMNS,
    "events": EVENTS_COLUMNS,
    "headings": HEADINGS_COLUMNS,
}

NULLABLE_COLUMNS: dict[str, frozenset[str]] = {
    "objects": frozenset({"team"}),
    "joints": frozenset({
        "path_weight",
        *COV_COLUMNS,
        "read_sideline",
        "read_endzone",
        *GAP_COLUMNS,
        *GAP_COV_COLUMNS,
        "filled_by",
    }),
    "names": frozenset({"roster_id", "jersey", "share"}),
    "shares": frozenset(),
    "moves": frozenset(),
    "events": frozenset({"error_frames"}),
    "headings": frozenset({"camera", "pattern", "keypoint_score", "error_rad"}),
}

_META_KEYS: tuple[str, ...] = (
    "format_version",
    "play",
    "fps",
    "first_frame",
    "last_frame",
    "field",
    "joints",
    "cameras",
    "clip_offset_frames",
    "line_of_scrimmage_x",
    "steps",
    "label_limits",
    "source",
)


class PlayDataError(PipelineError):
    """Raised when play data violates the format schema or I/O rules."""


@dataclass
class PlayData:
    """In-memory bundle of a play's metadata and Parquet tables."""

    meta: dict[str, Any]
    objects: pd.DataFrame
    joints: pd.DataFrame
    names: pd.DataFrame | None = None
    shares: pd.DataFrame | None = None
    moves: pd.DataFrame | None = None
    events: pd.DataFrame | None = None
    headings: pd.DataFrame | None = None


def _table_spec(name: str) -> dict[str, str]:
    if name not in TABLE_COLUMNS:
        raise PlayDataError(
            f"Unknown play data table {name!r}; expected one of {sorted(TABLE_COLUMNS)}."
        )
    return TABLE_COLUMNS[name]


def empty_table(name: str) -> pd.DataFrame:
    """Return an empty DataFrame with ``name``'s exact columns and dtypes."""
    spec = _table_spec(name)
    return pd.DataFrame({col: pd.Series(dtype=dtype) for col, dtype in spec.items()})


def coerce(name: str, df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of ``df`` with ``name``'s exact column order and dtypes."""
    spec = _table_spec(name)
    if not isinstance(df, pd.DataFrame):
        raise PlayDataError(
            f"{name}.parquet: expected a pandas DataFrame, got {type(df).__name__}. "
            f"Start from schema.empty_table({name!r})."
        )
    if df.columns.duplicated().any():
        dups = df.columns[df.columns.duplicated()].tolist()
        raise PlayDataError(
            f"{name}.parquet: duplicate column names {dups}. Deduplicate columns before calling schema.coerce."
        )
    expected = list(spec)
    missing = [c for c in expected if c not in df.columns]
    extra = [c for c in df.columns if c not in spec]
    if missing or extra:
        parts = []
        if missing:
            parts.append(f"missing columns {missing}")
        if extra:
            parts.append(f"unexpected columns {extra}")
        raise PlayDataError(
            f"{name}.parquet: {', '.join(parts)}. "
            f"Provide exactly columns {expected} (or build from schema.empty_table({name!r}))."
        )

    out = df[expected].copy()
    for col, dtype_str in spec.items():
        series = out[col]
        try:
            # Object columns holding pd.NA fail direct numpy float64 conversion; normalize NAs first.
            if dtype_str == "float64" and series.dtype == object:
                series = series.where(series.notna(), np.nan)
            out[col] = series.astype(dtype_str)
        except (TypeError, ValueError, OverflowError) as exc:
            raise PlayDataError(
                f"{name}.parquet column {col!r}: cannot cast to {dtype_str} ({exc}). "
                f"Fix the values in {col!r} before calling schema.coerce({name!r}, df)."
            ) from exc
    return out


def make_meta(
    *,
    play: str,
    fps: float,
    first_frame: int,
    last_frame: int,
    clip_offset_frames: float | None = None,
    line_of_scrimmage_x: float | None = None,
    steps: Sequence[Mapping[str, Any]] = (),
    label_limits: Mapping[str, float] | None = None,
    source: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a ``meta.json`` dictionary conforming to ``FORMAT_VERSION``."""
    steps_out: list[dict[str, str]] = []
    for idx, step in enumerate(steps):
        if not isinstance(step, Mapping) or "name" not in step or "kind" not in step:
            raise PlayDataError(
                f"meta.json key 'steps'[{idx}]: expected {{'name': str, 'kind': str}}, got {step!r}. "
                f"Provide step dicts with 'name' and 'kind' in {STEP_KINDS}."
            )
        steps_out.append({"name": str(step["name"]), "kind": str(step["kind"])})

    limits_out: dict[str, float] = dict(DEFAULT_LABEL_LIMITS)
    if label_limits is not None:
        limits_out.update(label_limits)

    source_out: dict[str, Any] = {"git_commit": None, "settings": None, "clip_hashes": None}
    if source is not None:
        source_out.update(source)

    return {
        "format_version": FORMAT_VERSION,
        "play": str(play),
        "fps": float(fps),
        "first_frame": int(first_frame),
        "last_frame": int(last_frame),
        "field": FIELD_FRAME,
        "joints": list(JOINTS),
        "cameras": list(CAMERAS),
        "clip_offset_frames": _clip_offset_value(clip_offset_frames),
        "line_of_scrimmage_x": None if line_of_scrimmage_x is None else float(line_of_scrimmage_x),
        "steps": steps_out,
        "label_limits": limits_out,
        "source": source_out,
    }


def _is_real_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _clip_offset_value(val: Any) -> int | float | None:
    """The endzone clip offset as stored: a whole number stays an int (older files read the same), a
    sub-frame offset stays a float. It was cast with int(), which turned -14.5 into -14 silently."""
    if val is None:
        return None
    if isinstance(val, np.generic):
        val = val.item()
    if not _is_real_number(val):
        raise PlayDataError(f"clip_offset_frames: got {val!r}, expected a finite number of frames or None.")
    return int(val) if float(val).is_integer() else float(val)


def _is_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _joint_key(row: pd.Series) -> tuple[int, int, str, int]:
    return (int(row["frame"]), int(row["object_id"]), str(row["joint"]), int(row["path"]))


def _heading_key(row: pd.Series) -> tuple[int, int, str | None]:
    cam = None if pd.isna(row["camera"]) else str(row["camera"])
    return (int(row["frame"]), int(row["object_id"]), cam)


def _cov_matrices(cov_values: np.ndarray) -> np.ndarray:
    """Assemble ``(n, 3, 3)`` symmetric covariance matrices from ``(n, 6)`` columns."""
    mats = np.empty((len(cov_values), 3, 3), dtype=np.float64)
    mats[:, 0, 0] = cov_values[:, 0]
    mats[:, 0, 1] = mats[:, 1, 0] = cov_values[:, 1]
    mats[:, 0, 2] = mats[:, 2, 0] = cov_values[:, 2]
    mats[:, 1, 1] = cov_values[:, 3]
    mats[:, 1, 2] = mats[:, 2, 1] = cov_values[:, 4]
    mats[:, 2, 2] = cov_values[:, 5]
    return mats


def _validate_meta(meta: Any) -> tuple[int, int, set[str]]:
    if not isinstance(meta, dict):
        raise PlayDataError(
            f"meta.json: expected a dict, got {type(meta).__name__}. Build it with schema.make_meta."
        )
    missing = [k for k in _META_KEYS if k not in meta]
    if missing:
        raise PlayDataError(
            f"meta.json: missing required keys {missing}. Build meta with schema.make_meta."
        )
    if meta["format_version"] != FORMAT_VERSION:
        raise PlayDataError(
            f"meta.json key 'format_version': got {meta['format_version']!r}, expected {FORMAT_VERSION!r}. "
            f"Set format_version to {FORMAT_VERSION!r} via schema.make_meta."
        )
    if not isinstance(meta["play"], str):
        raise PlayDataError(
            f"meta.json key 'play': expected str, got {type(meta['play']).__name__}. Pass a string play name."
        )
    if meta["joints"] != list(JOINTS) or not isinstance(meta["joints"], list):
        raise PlayDataError(
            "meta.json key 'joints': does not match list(schema.JOINTS). Set meta['joints'] = list(schema.JOINTS)."
        )
    if meta["cameras"] != list(CAMERAS) or not isinstance(meta["cameras"], list):
        raise PlayDataError(
            "meta.json key 'cameras': does not match list(schema.CAMERAS). "
            "Set meta['cameras'] = list(schema.CAMERAS)."
        )
    if not _is_real_number(meta["fps"]) or meta["fps"] <= 0:
        raise PlayDataError(
            f"meta.json key 'fps': got {meta['fps']!r}, expected a finite number > 0. Set a positive frame rate."
        )
    first_frame = meta["first_frame"]
    last_frame = meta["last_frame"]
    if not _is_int(first_frame) or not _is_int(last_frame):
        raise PlayDataError(
            f"meta.json keys 'first_frame'/'last_frame': got ({first_frame!r}, {last_frame!r}), "
            "expected integers. Pass integer frame bounds."
        )
    if first_frame > last_frame:
        raise PlayDataError(
            f"meta.json keys 'first_frame'/'last_frame': first_frame ({first_frame}) > last_frame ({last_frame}). "
            "Ensure first_frame <= last_frame."
        )
    if meta["clip_offset_frames"] is not None and not _is_real_number(meta["clip_offset_frames"]):
        raise PlayDataError(
            f"meta.json key 'clip_offset_frames': got {meta['clip_offset_frames']!r}, expected a finite "
            "number of frames (fractional allowed, C13) or None."
        )
    if meta["line_of_scrimmage_x"] is not None and not _is_real_number(meta["line_of_scrimmage_x"]):
        raise PlayDataError(
            f"meta.json key 'line_of_scrimmage_x': got {meta['line_of_scrimmage_x']!r}, "
            "expected a finite number or None."
        )

    steps = meta["steps"]
    if not isinstance(steps, (list, tuple)):
        raise PlayDataError(
            f"meta.json key 'steps': expected list of step dicts, got {type(steps).__name__}."
        )
    step_names: set[str] = set()
    for idx, step in enumerate(steps):
        if not isinstance(step, dict) or "name" not in step or "kind" not in step:
            raise PlayDataError(
                f"meta.json key 'steps'[{idx}]: expected {{'name', 'kind'}}, got {step!r}. "
                f"Use dicts with 'name' and 'kind' in {STEP_KINDS}."
            )
        name = step["name"]
        kind = step["kind"]
        if not isinstance(name, str) or not name.strip():
            raise PlayDataError(
                f"meta.json key 'steps'[{idx}] 'name': got {name!r}, expected a non-empty string."
            )
        if name in step_names:
            raise PlayDataError(
                f"meta.json key 'steps': duplicate step name {name!r}. Make every step name unique."
            )
        if kind not in STEP_KINDS:
            raise PlayDataError(
                f"meta.json key 'steps'[{idx}] 'kind': got {kind!r} for step {name!r}; "
                f"expected one of {STEP_KINDS}."
            )
        step_names.add(name)

    limits = meta["label_limits"]
    if not isinstance(limits, dict):
        raise PlayDataError(
            f"meta.json key 'label_limits': expected dict, got {type(limits).__name__}."
        )
    for key in ("measured_level", "moved_m"):
        if key not in limits:
            raise PlayDataError(
                f"meta.json key 'label_limits': missing required limit {key!r}. "
                "Provide DEFAULT_LABEL_LIMITS keys via schema.make_meta."
            )
    level = limits["measured_level"]
    if not _is_real_number(level) or not (0.0 < level < 1.0):
        raise PlayDataError(
            f"meta.json key 'label_limits.measured_level': got {level!r}, "
            "expected a finite number in (0, 1)."
        )
    moved_m = limits["moved_m"]
    if not _is_real_number(moved_m) or moved_m < 0:
        raise PlayDataError(
            f"meta.json key 'label_limits.moved_m': got {moved_m!r}, expected a finite number >= 0."
        )

    if not isinstance(meta["source"], dict):
        raise PlayDataError(
            f"meta.json key 'source': expected dict, got {type(meta['source']).__name__}."
        )
    return first_frame, last_frame, step_names


def _validate_table_shape_and_nulls(name: str, df: pd.DataFrame) -> None:
    if not isinstance(df, pd.DataFrame):
        raise PlayDataError(
            f"{name}.parquet: expected a DataFrame, got {type(df).__name__}. Build it with schema.coerce."
        )
    spec = TABLE_COLUMNS[name]
    expected_cols = list(spec)
    if list(df.columns) != expected_cols:
        missing = [c for c in expected_cols if c not in df.columns]
        extra = [c for c in df.columns if c not in spec]
        if missing or extra:
            raise PlayDataError(
                f"{name}.parquet: column mismatch (missing={missing}, extra={extra}). "
                f"Expected exact columns {expected_cols}; build it with schema.coerce."
            )
        raise PlayDataError(
            f"{name}.parquet: columns are out of order ({list(df.columns)} != {expected_cols}). "
            "Build it with schema.coerce."
        )

    for col, dtype_str in spec.items():
        expected_dtype = pd.api.types.pandas_dtype(dtype_str)
        if df[col].dtype != expected_dtype:
            raise PlayDataError(
                f"{name}.parquet column {col!r}: expected dtype {expected_dtype}, got {df[col].dtype}. "
                "Build it with schema.coerce."
            )

    nullable = NULLABLE_COLUMNS[name]
    for col in expected_cols:
        if col in nullable:
            continue
        null_mask = df[col].isna()
        if null_mask.any():
            bad_pos = int(np.flatnonzero(null_mask.to_numpy(dtype=bool))[0])
            raise PlayDataError(
                f"{name}.parquet column {col!r}: non-nullable column contains null at row {bad_pos}. "
                f"Fill or remove null values in {col!r}."
            )


def _validate_objects(objects: pd.DataFrame) -> None:
    dup = objects["object_id"].duplicated()
    if dup.any():
        bad_id = int(objects.loc[dup, "object_id"].iloc[0])
        raise PlayDataError(
            f"objects.parquet column 'object_id': duplicate object_id {bad_id}. "
            "Keep at most one row per object_id."
        )
    bad_kind = ~objects["kind"].isin(OBJECT_KINDS)
    if bad_kind.any():
        row = objects.loc[bad_kind].iloc[0]
        raise PlayDataError(
            f"objects.parquet column 'kind': invalid kind {str(row['kind'])!r} for object_id "
            f"{int(row['object_id'])}; expected one of {OBJECT_KINDS}."
        )
    bad_ball = (objects["object_id"] == BALL_OBJECT_ID).to_numpy(dtype=bool) != (
        objects["kind"] == "ball"
    ).to_numpy(dtype=bool)
    if bad_ball.any():
        row = objects.iloc[int(np.flatnonzero(bad_ball)[0])]
        raise PlayDataError(
            f"objects.parquet columns ('object_id', 'kind'): object_id {int(row['object_id'])} has kind "
            f"{str(row['kind'])!r}; only BALL_OBJECT_ID ({BALL_OBJECT_ID}) may have kind 'ball', and "
            "BALL_OBJECT_ID must have kind 'ball'."
        )


def _validate_cov_block(joints: pd.DataFrame, cols: tuple[str, ...], label: str) -> np.ndarray:
    cov_arr = joints[list(cols)].to_numpy(dtype=np.float64)
    na_count = np.isnan(cov_arr).sum(axis=1)
    partial = (na_count > 0) & (na_count < len(cols))
    if partial.any():
        row = joints.iloc[int(np.flatnonzero(partial)[0])]
        raise PlayDataError(
            f"joints.parquet columns ({', '.join(cols)}): partial null {label} at key "
            f"{_joint_key(row)}. Set all six {label} columns or leave all six null."
        )
    has_cov = na_count == 0
    if has_cov.any():
        cov_valid = cov_arr[has_cov]
        non_finite = ~np.isfinite(cov_valid).all(axis=1)
        if non_finite.any():
            orig_idx = int(np.flatnonzero(has_cov)[np.flatnonzero(non_finite)[0]])
            row = joints.iloc[orig_idx]
            raise PlayDataError(
                f"joints.parquet columns ({', '.join(cols)}): non-finite {label} at key "
                f"{_joint_key(row)}. Provide finite PSD entries or null all six {label} columns."
            )
        min_eigs = np.linalg.eigvalsh(_cov_matrices(cov_valid))[:, 0]
        bad_psd = min_eigs < -1e-12
        if bad_psd.any():
            local_idx = int(np.flatnonzero(bad_psd)[0])
            orig_idx = int(np.flatnonzero(has_cov)[local_idx])
            row = joints.iloc[orig_idx]
            raise PlayDataError(
                f"joints.parquet columns ({', '.join(cols)}): {label} matrix at key "
                f"{_joint_key(row)} is not positive semi-definite (min eigenvalue "
                f"{float(min_eigs[local_idx]):.6g} < -1e-12). Fix the {label} or null all six columns."
            )
    return has_cov


def _validate_joints(
    joints: pd.DataFrame,
    objects: pd.DataFrame,
    first_frame: int,
    last_frame: int,
) -> None:
    key_cols = ["frame", "object_id", "joint", "path"]
    dup = joints.duplicated(subset=key_cols)
    if dup.any():
        bad_key = _joint_key(joints.loc[dup].iloc[0])
        raise PlayDataError(
            f"joints.parquet key (frame, object_id, joint, path): duplicate key {bad_key}. "
            "Ensure (frame, object_id, joint, path) is unique."
        )

    unknown_obj = ~joints["object_id"].isin(objects["object_id"])
    if unknown_obj.any():
        row = joints.loc[unknown_obj].iloc[0]
        raise PlayDataError(
            f"joints.parquet column 'object_id': object_id {int(row['object_id'])} at key {_joint_key(row)} "
            "is missing from objects.parquet. Add it to objects.parquet or remove its joints rows."
        )

    bad_joint = ~joints["joint"].isin(JOINTS)
    if bad_joint.any():
        row = joints.loc[bad_joint].iloc[0]
        raise PlayDataError(
            f"joints.parquet column 'joint': unknown joint {str(row['joint'])!r} at key {_joint_key(row)}. "
            "Use joint names from schema.JOINTS."
        )

    ball_ids = objects.loc[objects["kind"] == "ball", "object_id"]
    is_ball_row = joints["object_id"].isin(ball_ids)
    is_ball_joint = joints["joint"] == BALL_JOINT
    bad_ball_joint = is_ball_row & (~is_ball_joint)
    if bad_ball_joint.any():
        row = joints.loc[bad_ball_joint].iloc[0]
        raise PlayDataError(
            f"joints.parquet column 'joint': ball object {int(row['object_id'])} used joint "
            f"{str(row['joint'])!r} at key {_joint_key(row)}; ball objects may only use joint {BALL_JOINT!r}."
        )
    bad_nonball_joint = (~is_ball_row) & is_ball_joint
    if bad_nonball_joint.any():
        row = joints.loc[bad_nonball_joint].iloc[0]
        raise PlayDataError(
            f"joints.parquet column 'joint': non-ball object {int(row['object_id'])} used joint "
            f"{BALL_JOINT!r} at key {_joint_key(row)}; use body joints from schema.BODY_JOINTS."
        )

    bad_frame = (joints["frame"] < first_frame) | (joints["frame"] > last_frame)
    if bad_frame.any():
        row = joints.loc[bad_frame].iloc[0]
        raise PlayDataError(
            f"joints.parquet column 'frame': frame {int(row['frame'])} at key {_joint_key(row)} is outside "
            f"[{first_frame}, {last_frame}]. Clamp or adjust meta.json first_frame/last_frame."
        )

    bad_path = joints["path"] < 0
    if bad_path.any():
        row = joints.loc[bad_path].iloc[0]
        raise PlayDataError(
            f"joints.parquet column 'path': negative path {int(row['path'])} at key {_joint_key(row)}. "
            "Use non-negative path indices starting at 0."
        )

    pw = joints["path_weight"]
    pw_present = pw.notna().to_numpy(dtype=bool)
    pw_vals = pw.to_numpy(dtype=np.float64)
    bad_pw = pw_present & (~np.isfinite(pw_vals) | (pw_vals < 0.0) | (pw_vals > 1.0))
    if bad_pw.any():
        row = joints.iloc[int(np.flatnonzero(bad_pw)[0])]
        raise PlayDataError(
            f"joints.parquet column 'path_weight': value {float(row['path_weight'])} at key {_joint_key(row)} "
            "is outside [0, 1]. Set path_weight to null or a finite number in [0, 1]."
        )

    if len(joints) > 0:
        path_counts = joints.groupby(["frame", "object_id", "joint"], sort=False)["path"].transform("size")
        multi = path_counts > 1
        if multi.any():
            missing_pw = multi & pw.isna()
            if missing_pw.any():
                row = joints.loc[missing_pw].iloc[0]
                raise PlayDataError(
                    f"joints.parquet column 'path_weight': null path_weight on multi-path key "
                    f"{_joint_key(row)}. Set non-null path_weight summing to 1 for all paths of a joint."
                )
            sums = joints.loc[multi].groupby(["frame", "object_id", "joint"], sort=False)["path_weight"].sum()
            bad_sums = (sums - 1.0).abs() > 1e-6
            if bad_sums.any():
                bad_k = sums.index[bad_sums][0]
                bad_val = float(sums[bad_sums].iloc[0])
                raise PlayDataError(
                    f"joints.parquet column 'path_weight': weights for (frame, object_id, joint)={bad_k} "
                    f"sum to {bad_val:.6g}, expected 1 within 1e-6. Normalize path_weight."
                )

    for col in ("x", "y", "z"):
        vals = joints[col].to_numpy(dtype=np.float64)
        bad_coord = ~np.isfinite(vals)
        if bad_coord.any():
            row = joints.iloc[int(np.flatnonzero(bad_coord)[0])]
            raise PlayDataError(
                f"joints.parquet column {col!r}: non-finite coordinate at key {_joint_key(row)}. "
                "Provide finite coordinates in metres."
            )

    _validate_cov_block(joints, COV_COLUMNS, "covariance")

    gap_arr = joints[list(GAP_COLUMNS)].to_numpy(dtype=np.float64)
    gap_na = np.isnan(gap_arr).sum(axis=1)
    partial_gap = (gap_na > 0) & (gap_na < len(GAP_COLUMNS))
    if partial_gap.any():
        row = joints.iloc[int(np.flatnonzero(partial_gap)[0])]
        raise PlayDataError(
            f"joints.parquet columns ({', '.join(GAP_COLUMNS)}): partial null gap at key "
            f"{_joint_key(row)}. Set all three gap columns or leave all three null."
        )
    has_gap = gap_na == 0
    if has_gap.any():
        non_finite_gap = ~np.isfinite(gap_arr[has_gap]).all(axis=1)
        if non_finite_gap.any():
            orig_idx = int(np.flatnonzero(has_gap)[np.flatnonzero(non_finite_gap)[0]])
            row = joints.iloc[orig_idx]
            raise PlayDataError(
                f"joints.parquet columns ({', '.join(GAP_COLUMNS)}): non-finite gap at key "
                f"{_joint_key(row)}. Provide finite metres or null all three gap columns."
            )

    rs = joints["read_sideline"].fillna(False).to_numpy(dtype=bool)
    re = joints["read_endzone"].fillna(False).to_numpy(dtype=bool)
    both_read = rs & re
    bad_gap_reads = has_gap & (~both_read)
    if bad_gap_reads.any():
        row = joints.iloc[int(np.flatnonzero(bad_gap_reads)[0])]
        raise PlayDataError(
            f"joints.parquet columns ({', '.join(GAP_COLUMNS)}): non-null gap at key "
            f"{_joint_key(row)} where read_sideline and read_endzone are not both True. "
            "Set gap columns to null unless both cameras read it."
        )

    has_gap_cov = _validate_cov_block(joints, GAP_COV_COLUMNS, "gap covariance")
    bad_gap_cov = has_gap_cov & (~has_gap)
    if bad_gap_cov.any():
        row = joints.iloc[int(np.flatnonzero(bad_gap_cov)[0])]
        raise PlayDataError(
            f"joints.parquet columns ({', '.join(GAP_COV_COLUMNS)}): non-null gap covariance at key "
            f"{_joint_key(row)} without a gap. Set gap covariance columns to null unless gap is set."
        )


def _validate_names(names: pd.DataFrame, objects: pd.DataFrame) -> None:
    unknown_obj = ~names["object_id"].isin(objects["object_id"])
    if unknown_obj.any():
        bad_id = int(names.loc[unknown_obj, "object_id"].iloc[0])
        raise PlayDataError(
            f"names.parquet column 'object_id': object_id {bad_id} is missing from objects.parquet. "
            "Add it to objects.parquet or drop its names rows."
        )

    bad_jersey = names["jersey"].notna().to_numpy(dtype=bool) & (
        names["jersey"].fillna(0).to_numpy(dtype=np.int64) < 0
    )
    if bad_jersey.any():
        row = names.iloc[int(np.flatnonzero(bad_jersey)[0])]
        raise PlayDataError(
            f"names.parquet column 'jersey': negative jersey {int(row['jersey'])} for object_id "
            f"{int(row['object_id'])}. Set jersey >= 0 or null."
        )

    sh = names["share"]
    sh_present = sh.notna().to_numpy(dtype=bool)
    sh_vals = sh.to_numpy(dtype=np.float64)
    bad_sh = sh_present & (~np.isfinite(sh_vals) | (sh_vals < 0.0) | (sh_vals > 1.0))
    if bad_sh.any():
        row = names.iloc[int(np.flatnonzero(bad_sh)[0])]
        raise PlayDataError(
            f"names.parquet column 'share': value {float(row['share'])} for object_id "
            f"{int(row['object_id'])} is outside [0, 1]. Set share to null or in [0, 1]."
        )

    if sh_present.any():
        by_obj = names.loc[sh_present].groupby("object_id", sort=False)["share"].sum()
        bad_obj = by_obj > 1.0 + 1e-6
        if bad_obj.any():
            bad_id = int(by_obj.index[bad_obj][0])
            bad_val = float(by_obj[bad_obj].iloc[0])
            raise PlayDataError(
                f"names.parquet column 'share': shares for object_id {bad_id} sum to "
                f"{bad_val:.6g} (> 1 + 1e-6). Normalize candidate shares per object_id."
            )

        has_roster = names["roster_id"].notna().to_numpy(dtype=bool) & sh_present
        if has_roster.any():
            by_rid = names.loc[has_roster].groupby("roster_id", sort=False)["share"].sum()
            bad_rid = by_rid > 1.0 + 1e-6
            if bad_rid.any():
                rid = str(by_rid.index[bad_rid][0])
                bad_val = float(by_rid[bad_rid].iloc[0])
                raise PlayDataError(
                    f"names.parquet column 'share': shares for roster_id {rid!r} sum to "
                    f"{bad_val:.6g} (> 1 + 1e-6). Normalize candidate shares per roster_id."
                )


def _check_keys_in_joints(table_name: str, df: pd.DataFrame, joints: pd.DataFrame) -> None:
    if len(df) == 0:
        return
    key_cols = ["frame", "object_id", "joint", "path"]
    unique_keys = df[key_cols].drop_duplicates()
    merged = unique_keys.merge(joints[key_cols], on=key_cols, how="left", indicator=True, sort=False)
    missing = merged["_merge"] == "left_only"
    if missing.any():
        row = merged.loc[missing].iloc[0]
        raise PlayDataError(
            f"{table_name}.parquet key (frame, object_id, joint, path): key {_joint_key(row)} does not exist "
            "in joints.parquet. Add the joint row or drop the orphan row."
        )


def _validate_shares(shares: pd.DataFrame, joints: pd.DataFrame) -> None:
    key_cols = ["frame", "object_id", "joint", "path", "source"]
    dup = shares.duplicated(subset=key_cols)
    if dup.any():
        row = shares.loc[dup].iloc[0]
        bad_key = (*_joint_key(row), str(row["source"]))
        raise PlayDataError(
            f"shares.parquet key (frame, object_id, joint, path, source): duplicate key {bad_key}. "
            "Keep at most one share per source on each joint key."
        )

    _check_keys_in_joints("shares", shares, joints)

    sh_vals = shares["share"].to_numpy(dtype=np.float64)
    bad_sh = ~np.isfinite(sh_vals) | (sh_vals < 0.0) | (sh_vals > 1.0)
    if bad_sh.any():
        row = shares.iloc[int(np.flatnonzero(bad_sh)[0])]
        raise PlayDataError(
            f"shares.parquet column 'share': value {float(row['share'])} at key "
            f"{(*_joint_key(row), str(row['source']))} is outside [0, 1]. Set share in [0, 1]."
        )

    if len(shares) > 0:
        sums = shares.groupby(["frame", "object_id", "joint", "path"], sort=False)["share"].sum()
        bad_sums = (sums - 1.0).abs() > 1e-6
        if bad_sums.any():
            bad_k = sums.index[bad_sums][0]
            bad_val = float(sums[bad_sums].iloc[0])
            raise PlayDataError(
                f"shares.parquet column 'share': shares for key {bad_k} sum to "
                f"{bad_val:.6g}, expected 1 within 1e-6. Normalize shares per joint key."
            )


def _validate_moves(moves: pd.DataFrame, joints: pd.DataFrame, step_names: set[str]) -> None:
    key_cols = ["frame", "object_id", "joint", "path", "step"]
    dup = moves.duplicated(subset=key_cols)
    if dup.any():
        row = moves.loc[dup].iloc[0]
        bad_key = (*_joint_key(row), str(row["step"]))
        raise PlayDataError(
            f"moves.parquet key (frame, object_id, joint, path, step): duplicate key {bad_key}. "
            "Keep at most one move per step on each joint key."
        )

    bad_step = ~moves["step"].isin(step_names)
    if bad_step.any():
        row = moves.loc[bad_step].iloc[0]
        raise PlayDataError(
            f"moves.parquet column 'step': unknown step {str(row['step'])!r} at key {_joint_key(row)}; "
            f"expected one of {sorted(step_names)}. Add the step to meta.json 'steps' or fix the step name."
        )

    _check_keys_in_joints("moves", moves, joints)

    for col in ("dx", "dy", "dz"):
        vals = moves[col].to_numpy(dtype=np.float64)
        bad_d = ~np.isfinite(vals)
        if bad_d.any():
            row = moves.iloc[int(np.flatnonzero(bad_d)[0])]
            raise PlayDataError(
                f"moves.parquet column {col!r}: non-finite value at key "
                f"{(*_joint_key(row), str(row['step']))}. Replace NaN/Inf displacement with finite metres."
            )


def _validate_events(events: pd.DataFrame) -> None:
    bad_ev = events["event"].str.strip() == ""
    if bad_ev.any():
        bad_idx = int(np.flatnonzero(bad_ev.to_numpy(dtype=bool))[0])
        raise PlayDataError(
            f"events.parquet column 'event': empty event name at row {bad_idx}. "
            "Provide a non-empty event name."
        )

    fr_vals = events["frame"].to_numpy(dtype=np.float64)
    bad_fr = ~np.isfinite(fr_vals)
    if bad_fr.any():
        row = events.iloc[int(np.flatnonzero(bad_fr)[0])]
        raise PlayDataError(
            f"events.parquet column 'frame': non-finite frame for event {str(row['event'])!r}. "
            "Provide a finite frame number."
        )

    ef = events["error_frames"]
    ef_present = ef.notna().to_numpy(dtype=bool)
    ef_vals = ef.to_numpy(dtype=np.float64)
    bad_ef = ef_present & (~np.isfinite(ef_vals) | (ef_vals < 0.0))
    if bad_ef.any():
        row = events.iloc[int(np.flatnonzero(bad_ef)[0])]
        raise PlayDataError(
            f"events.parquet column 'error_frames': invalid value {float(row['error_frames'])} for event "
            f"{str(row['event'])!r}. Set error_frames to null or a finite number >= 0."
        )

    bad_src = ~events["source"].isin(EVENT_SOURCES)
    if bad_src.any():
        row = events.iloc[int(np.flatnonzero(bad_src.to_numpy(dtype=bool))[0])]
        raise PlayDataError(
            f"events.parquet column 'source': invalid source {str(row['source'])!r} for event "
            f"{str(row['event'])!r}; expected one of {EVENT_SOURCES}."
        )


def _validate_headings(
    headings: pd.DataFrame,
    objects: pd.DataFrame,
    first_frame: int,
    last_frame: int,
) -> None:
    dup = headings.duplicated(subset=["frame", "object_id", "camera"])
    if dup.any():
        row = headings.loc[dup].iloc[0]
        raise PlayDataError(
            f"headings.parquet columns (frame, object_id, camera): duplicate key {_heading_key(row)}. "
            "Keep at most one heading per (frame, object_id, camera)."
        )

    bad_frame = (headings["frame"] < first_frame) | (headings["frame"] > last_frame)
    if bad_frame.any():
        row = headings.loc[bad_frame].iloc[0]
        raise PlayDataError(
            f"headings.parquet column 'frame': frame {int(row['frame'])} at key {_heading_key(row)} "
            f"is outside [{first_frame}, {last_frame}]. Clamp or adjust meta.json first_frame/last_frame."
        )

    unknown_obj = ~headings["object_id"].isin(objects["object_id"])
    if unknown_obj.any():
        row = headings.loc[unknown_obj].iloc[0]
        raise PlayDataError(
            f"headings.parquet column 'object_id': object_id {int(row['object_id'])} at key "
            f"{_heading_key(row)} is missing from objects.parquet. "
            "Add it to objects.parquet or remove its headings rows."
        )

    ball_ids = objects.loc[objects["kind"] == "ball", "object_id"]
    is_ball = headings["object_id"].isin(ball_ids)
    if is_ball.any():
        row = headings.loc[is_ball].iloc[0]
        raise PlayDataError(
            f"headings.parquet column 'object_id': ball object {int(row['object_id'])} at key "
            f"{_heading_key(row)} cannot have a heading. Keep headings for player or official objects only."
        )

    cam = headings["camera"]
    cam_present = cam.notna().to_numpy(dtype=bool)
    bad_cam = cam_present & (~cam.isin(CAMERAS).fillna(False).to_numpy(dtype=bool))
    if bad_cam.any():
        row = headings.iloc[int(np.flatnonzero(bad_cam)[0])]
        raise PlayDataError(
            f"headings.parquet column 'camera': invalid camera {str(row['camera'])!r} at key "
            f"{_heading_key(row)}; expected one of {CAMERAS} or null."
        )

    h_vals = headings["heading_rad"].to_numpy(dtype=np.float64)
    bad_h = ~np.isfinite(h_vals) | (h_vals < -math.pi) | (h_vals > math.pi)
    if bad_h.any():
        row = headings.iloc[int(np.flatnonzero(bad_h)[0])]
        raise PlayDataError(
            f"headings.parquet column 'heading_rad': value {float(row['heading_rad'])} at key "
            f"{_heading_key(row)} is outside [-pi, pi]. Wrap headings to [-pi, pi] in radians."
        )

    pat = headings["pattern"]
    pat_present = pat.notna().to_numpy(dtype=bool)
    bad_pat = pat_present & (~pat.isin(HEADING_PATTERNS).fillna(False).to_numpy(dtype=bool))
    if bad_pat.any():
        row = headings.iloc[int(np.flatnonzero(bad_pat)[0])]
        raise PlayDataError(
            f"headings.parquet column 'pattern': invalid pattern {str(row['pattern'])!r} at key "
            f"{_heading_key(row)}; expected one of {HEADING_PATTERNS} or null."
        )

    ks = headings["keypoint_score"]
    ks_present = ks.notna().to_numpy(dtype=bool)
    ks_vals = ks.to_numpy(dtype=np.float64)
    bad_ks = ks_present & (~np.isfinite(ks_vals) | (ks_vals < 0.0) | (ks_vals > 1.0))
    if bad_ks.any():
        row = headings.iloc[int(np.flatnonzero(bad_ks)[0])]
        raise PlayDataError(
            f"headings.parquet column 'keypoint_score': value {float(row['keypoint_score'])} at key "
            f"{_heading_key(row)} is outside [0, 1]. Set keypoint_score to null or a finite number in [0, 1]."
        )

    er = headings["error_rad"]
    er_present = er.notna().to_numpy(dtype=bool)
    er_vals = er.to_numpy(dtype=np.float64)
    bad_er = er_present & (~np.isfinite(er_vals) | (er_vals < 0.0))
    if bad_er.any():
        row = headings.iloc[int(np.flatnonzero(bad_er)[0])]
        raise PlayDataError(
            f"headings.parquet column 'error_rad': invalid value {float(row['error_rad'])} at key "
            f"{_heading_key(row)}. Set error_rad to null or a finite number >= 0."
        )


def validate(data: PlayData) -> None:
    """Validate ``data`` in full, raising ``PlayDataError`` on the first violation."""
    if not isinstance(data, PlayData):
        raise PlayDataError(
            f"Expected a PlayData instance, got {type(data).__name__}."
        )
    first_frame, last_frame, step_names = _validate_meta(data.meta)

    for req_name in ("objects", "joints"):
        df = getattr(data, req_name)
        if df is None:
            raise PlayDataError(
                f"{req_name}.parquet: required table is None. Build it with schema.empty_table({req_name!r})."
            )
        _validate_table_shape_and_nulls(req_name, df)

    for opt_name in OPTIONAL_TABLES:
        df = getattr(data, opt_name)
        if df is not None:
            _validate_table_shape_and_nulls(opt_name, df)

    _validate_objects(data.objects)
    _validate_joints(data.joints, data.objects, first_frame, last_frame)

    if data.names is not None:
        _validate_names(data.names, data.objects)
    if data.shares is not None:
        _validate_shares(data.shares, data.joints)
    if data.moves is not None:
        _validate_moves(data.moves, data.joints, step_names)
    if data.events is not None:
        _validate_events(data.events)
    if data.headings is not None:
        _validate_headings(data.headings, data.objects, first_frame, last_frame)
