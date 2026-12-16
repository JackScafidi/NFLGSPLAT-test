"""Validated Parquet and JSON I/O for play data folders."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from nfl_gsplat.play_data.schema import (
    ALLOWED_EXTRA_FILES,
    OPTIONAL_TABLES,
    REQUIRED_FILES,
    PlayData,
    PlayDataError,
    validate,
)
from nfl_gsplat.utils.io import atomic_parquet

_DATA_TABLE_FILES: tuple[str, ...] = ("objects.parquet", "joints.parquet") + tuple(
    f"{name}.parquet" for name in OPTIONAL_TABLES
)
_OWNED_FILES: frozenset[str] = frozenset(REQUIRED_FILES) | frozenset(_DATA_TABLE_FILES)
_ALLOWED_FILES: frozenset[str] = _OWNED_FILES | frozenset(ALLOWED_EXTRA_FILES)


def write(data: PlayData, out_dir: Path, *, overwrite: bool = False) -> Path:
    """Validate ``data`` and write its JSON and Parquet files into ``out_dir``."""
    validate(data)
    target = Path(out_dir)

    try:
        meta_text = json.dumps(data.meta, indent=2, allow_nan=False) + "\n"
    except (TypeError, ValueError) as exc:
        raise PlayDataError(
            f"meta.json: cannot serialize metadata to JSON ({exc}). Remove non-JSON or NaN values."
        ) from exc

    if target.exists():
        if not target.is_dir():
            raise PlayDataError(
                f"Output path {target} exists and is not a directory. Pass a directory path."
            )
        if any(target.iterdir()) and not overwrite:
            raise PlayDataError(
                f"Output directory {target} is not empty. Pass overwrite=True or write to a new directory."
            )
        if overwrite:
            for fname in _OWNED_FILES:
                candidate = target / fname
                if candidate.is_file() or candidate.is_symlink():
                    candidate.unlink()

    target.mkdir(parents=True, exist_ok=True)
    (target / "meta.json").write_text(meta_text, encoding="utf-8")

    tables: list[tuple[str, pd.DataFrame | None]] = [
        ("objects", data.objects),
        ("joints", data.joints),
        *((name, getattr(data, name)) for name in OPTIONAL_TABLES),
    ]
    for name, df in tables:
        if df is not None:
            atomic_parquet(df, target / f"{name}.parquet", index=False)

    return target


def _read_parquet(path: Path) -> pd.DataFrame:
    try:
        return pd.read_parquet(path)
    except Exception as exc:
        raise PlayDataError(
            f"{path.name} in {path.parent}: failed to read Parquet ({exc}). "
            "Regenerate the file with play_data.write()."
        ) from exc


def read(play_data_dir: Path) -> PlayData:
    """Read and validate a play data folder, refusing unexpected or pickle files."""
    src = Path(play_data_dir)
    if not src.exists():
        raise PlayDataError(
            f"Play data directory does not exist: {src}. Write play data with play_data.write() first."
        )
    if not src.is_dir():
        raise PlayDataError(
            f"Play data path is not a directory: {src}. Pass a play_data directory."
        )

    for entry in sorted(src.iterdir(), key=lambda p: p.name):
        if entry.suffix.lower() in {".pkl", ".pickle"}:
            raise PlayDataError(
                f"Unexpected file {entry.name!r} in {src}: pickles are not allowed in play data. "
                f"Remove {entry.name!r} and store data in JSON/Parquet only."
            )
        if entry.name not in _ALLOWED_FILES or entry.is_dir():
            raise PlayDataError(
                f"Unexpected entry {entry.name!r} in {src}; allowed files are {sorted(_ALLOWED_FILES)}. "
                f"Remove {entry.name!r} from the play data folder."
            )

    for req in REQUIRED_FILES:
        if not (src / req).is_file():
            raise PlayDataError(
                f"Missing required file {req!r} in {src}. Write a complete play data bundle with play_data.write()."
            )

    try:
        meta: Any = json.loads((src / "meta.json").read_text(encoding="utf-8"))
    except Exception as exc:
        raise PlayDataError(
            f"meta.json in {src}: invalid JSON ({exc}). Rewrite meta.json with schema.make_meta()."
        ) from exc

    objects = _read_parquet(src / "objects.parquet")
    joints = _read_parquet(src / "joints.parquet")
    optional: dict[str, pd.DataFrame | None] = {}
    for name in OPTIONAL_TABLES:
        path = src / f"{name}.parquet"
        optional[name] = _read_parquet(path) if path.is_file() else None

    data = PlayData(
        meta=meta,
        objects=objects,
        joints=joints,
        names=optional["names"],
        shares=optional["shares"],
        moves=optional["moves"],
        events=optional["events"],
        headings=optional["headings"],
    )
    validate(data)
    return data
