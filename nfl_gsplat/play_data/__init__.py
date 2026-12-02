"""Per-play data store: schema, validated Parquet/JSON I/O, labels and adapters.

Design: docs/Superpowers/specs/2026-12-02-play-data-format-design.md.
"""
from __future__ import annotations

from nfl_gsplat.play_data.adapters import from_viewer_json
from nfl_gsplat.play_data.io import read, write
from nfl_gsplat.play_data.labels import error_direction, error_m, labels
from nfl_gsplat.play_data.schema import (
    BODY_JOINTS,
    FORMAT_VERSION,
    HEADING_PATTERNS,
    JOINTS,
    LABELS,
    PlayData,
    PlayDataError,
    coerce,
    empty_table,
    make_meta,
    validate,
)

__all__ = [
    "BODY_JOINTS",
    "FORMAT_VERSION",
    "HEADING_PATTERNS",
    "JOINTS",
    "LABELS",
    "PlayData",
    "PlayDataError",
    "coerce",
    "empty_table",
    "error_direction",
    "error_m",
    "from_viewer_json",
    "labels",
    "make_meta",
    "read",
    "validate",
    "write",
]
