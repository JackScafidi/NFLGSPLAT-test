"""Adapters converting external pipeline exports into PlayData."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from nfl_gsplat.play_data.schema import (
    BALL_JOINT,
    BALL_OBJECT_ID,
    BODY_JOINTS,
    COV_COLUMNS,
    GAP_COLUMNS,
    GAP_COV_COLUMNS,
    PlayData,
    PlayDataError,
    coerce,
    empty_table,
    make_meta,
    validate,
)


def _split_jersey_name(raw_name: str) -> tuple[int | None, str]:
    head, sep, rest = raw_name.partition(" ")
    if sep == " " and head.isascii() and head.isdigit():
        return int(head), rest
    return None, raw_name


def from_viewer_json(doc: dict[str, Any], *, clip_offset_frames: float | None = None) -> PlayData:
    """Convert the JSON written by ``scripts/05k_render_hifi.py --export-joints`` to ``PlayData``."""
    if not isinstance(doc, Mapping):
        raise PlayDataError(
            f"viewer JSON: expected a dict, got {type(doc).__name__}. Pass decoded JSON from --export-joints."
        )
    for req_key in ("play", "fps", "bodies", "teams"):
        if req_key not in doc:
            raise PlayDataError(
                f"viewer JSON: missing required key {req_key!r}. "
                "Export the file with scripts/05k_render_hifi.py --export-joints."
            )

    bodies = doc["bodies"]
    teams_raw = doc["teams"]
    ball_raw = doc.get("ball") or {}
    if not isinstance(bodies, Mapping) or not isinstance(teams_raw, Mapping) or not isinstance(ball_raw, Mapping):
        raise PlayDataError(
            "viewer JSON: 'bodies', 'teams', and 'ball' must be JSON objects."
        )

    all_frames = [int(f) for f in bodies] + [int(f) for f in ball_raw]
    if not all_frames:
        raise PlayDataError(
            "viewer JSON: no frames found in 'bodies' or 'ball'. Provide at least one frame."
        )

    teams_map: dict[int, Any] = {int(k): v for k, v in teams_raw.items()}
    body_teams: dict[int, Any] = {}
    body_frames: list[int] = []
    body_pids: list[int] = []
    body_coords: list[np.ndarray] = []
    n_body_joints = len(BODY_JOINTS)

    for frame_key in sorted(bodies, key=lambda k: int(k)):
        frame_int = int(frame_key)
        for row in bodies[frame_key]:
            if not isinstance(row, (list, tuple)) or len(row) != 3:
                raise PlayDataError(
                    f"viewer JSON bodies frame {frame_int}: expected [id, team, joints], got {row!r}."
                )
            pid_raw, team_raw, joints_raw = row
            pid = int(pid_raw)
            try:
                coords = np.asarray(joints_raw, dtype=np.float64)
            except (TypeError, ValueError) as exc:
                raise PlayDataError(
                    f"viewer JSON bodies frame {frame_int} id {pid}: invalid joints array ({exc}). "
                    f"Expected ({n_body_joints}, 3) coordinates."
                ) from exc
            if coords.shape != (n_body_joints, 3):
                raise PlayDataError(
                    f"viewer JSON bodies frame {frame_int} id {pid}: got joints shape {coords.shape}, "
                    f"expected ({n_body_joints}, 3)."
                )
            body_teams.setdefault(pid, team_raw)
            body_frames.append(frame_int)
            body_pids.append(pid)
            body_coords.append(coords)

    ball_frames: list[int] = []
    ball_coords: list[np.ndarray] = []
    for frame_key in sorted(ball_raw, key=lambda k: int(k)):
        frame_int = int(frame_key)
        try:
            xyz = np.asarray(ball_raw[frame_key], dtype=np.float64)
        except (TypeError, ValueError) as exc:
            raise PlayDataError(
                f"viewer JSON ball frame {frame_int}: invalid coordinates ({exc}). Expected [x, y, z]."
            ) from exc
        if xyz.shape != (3,):
            raise PlayDataError(
                f"viewer JSON ball frame {frame_int}: got shape {xyz.shape}, expected (3,)."
            )
        ball_frames.append(frame_int)
        ball_coords.append(xyz)

    player_ids = sorted(set(teams_map) | set(body_teams))
    obj_ids: list[int] = []
    obj_kinds: list[str] = []
    obj_teams: list[Any] = []
    for pid in player_ids:
        team = teams_map[pid] if teams_map.get(pid) is not None else body_teams.get(pid)
        obj_ids.append(pid)
        obj_kinds.append("player")
        obj_teams.append(team)
    if ball_frames:
        obj_ids.append(BALL_OBJECT_ID)
        obj_kinds.append("ball")
        obj_teams.append(None)

    if obj_ids:
        objects_df = coerce(
            "objects",
            pd.DataFrame({
                "object_id": obj_ids,
                "kind": obj_kinds,
                "team": pd.array(obj_teams, dtype="string"),
            }),
        )
    else:
        objects_df = empty_table("objects")

    frame_chunks: list[np.ndarray] = []
    obj_chunks: list[np.ndarray] = []
    joint_chunks: list[np.ndarray] = []
    xyz_chunks: list[np.ndarray] = []
    if body_frames:
        n_bodies = len(body_frames)
        frame_chunks.append(np.repeat(np.asarray(body_frames, dtype=np.int64), n_body_joints))
        obj_chunks.append(np.repeat(np.asarray(body_pids, dtype=np.int64), n_body_joints))
        joint_chunks.append(np.tile(np.asarray(BODY_JOINTS, dtype=object), n_bodies))
        xyz_chunks.append(np.concatenate(body_coords, axis=0))
    if ball_frames:
        frame_chunks.append(np.asarray(ball_frames, dtype=np.int64))
        obj_chunks.append(np.full(len(ball_frames), BALL_OBJECT_ID, dtype=np.int64))
        joint_chunks.append(np.full(len(ball_frames), BALL_JOINT, dtype=object))
        xyz_chunks.append(np.stack(ball_coords, axis=0))

    if frame_chunks:
        frames_arr = np.concatenate(frame_chunks)
        objs_arr = np.concatenate(obj_chunks)
        joints_arr = np.concatenate(joint_chunks)
        xyz_arr = np.concatenate(xyz_chunks, axis=0)
        n_rows = len(frames_arr)
        joints_df = coerce(
            "joints",
            pd.DataFrame({
                "frame": frames_arr,
                "object_id": objs_arr,
                "joint": joints_arr,
                "path": np.zeros(n_rows, dtype=np.int64),
                "path_weight": np.full(n_rows, np.nan, dtype=np.float64),
                "x": xyz_arr[:, 0],
                "y": xyz_arr[:, 1],
                "z": xyz_arr[:, 2],
                **{col: np.full(n_rows, np.nan, dtype=np.float64) for col in COV_COLUMNS},
                "read_sideline": pd.array([pd.NA] * n_rows, dtype="boolean"),
                "read_endzone": pd.array([pd.NA] * n_rows, dtype="boolean"),
                **{col: np.full(n_rows, np.nan, dtype=np.float64) for col in GAP_COLUMNS},
                **{col: np.full(n_rows, np.nan, dtype=np.float64) for col in GAP_COV_COLUMNS},
                "filled_by": pd.array([pd.NA] * n_rows, dtype="string"),
            }),
        )
    else:
        joints_df = empty_table("joints")

    names_df: pd.DataFrame | None = None
    if "names" in doc and doc["names"] is not None:
        raw_names = doc["names"]
        if not isinstance(raw_names, Mapping):
            raise PlayDataError("viewer JSON: 'names' must be a JSON object when present.")
        valid_ids = set(obj_ids)
        name_obj_ids: list[int] = []
        name_strings: list[str] = []
        name_jerseys: list[Any] = []
        for k in sorted(raw_names, key=lambda x: int(x)):
            pid = int(k)
            if pid not in valid_ids:
                continue
            jersey, name_str = _split_jersey_name(str(raw_names[k]))
            name_obj_ids.append(pid)
            name_strings.append(name_str)
            name_jerseys.append(pd.NA if jersey is None else jersey)
        n_names = len(name_obj_ids)
        if n_names:
            names_df = coerce(
                "names",
                pd.DataFrame({
                    "object_id": name_obj_ids,
                    "roster_id": pd.array([pd.NA] * n_names, dtype="string"),
                    "name": name_strings,
                    "jersey": pd.array(name_jerseys, dtype="Int64"),
                    "share": np.full(n_names, np.nan, dtype=np.float64),
                }),
            )
        else:
            names_df = empty_table("names")

    first_frame = min(all_frames)
    last_frame = max(all_frames)

    headings_df: pd.DataFrame | None = None
    if "gaze" in doc and doc["gaze"] is not None:
        raw_gaze = doc["gaze"]
        if not isinstance(raw_gaze, Mapping):
            raise PlayDataError("viewer JSON: 'gaze' must be a JSON object when present.")
        valid_ids = set(obj_ids)
        g_frames: list[int] = []
        g_obj_ids: list[int] = []
        g_headings: list[float] = []
        g_scores: list[float] = []
        try:
            sorted_ids = sorted(raw_gaze, key=lambda x: int(x))
        except (TypeError, ValueError) as exc:
            raise PlayDataError(f"viewer JSON 'gaze': invalid object id key ({exc}).") from exc
        for id_key in sorted_ids:
            pid = int(id_key)
            if pid not in valid_ids:
                raise PlayDataError(
                    f"viewer JSON: gaze id {pid} is not among the export's objects; "
                    "the export's 'gaze' and 'bodies' disagree. "
                    "Remove unknown ids from 'gaze' or include them in 'bodies'."
                )
            frames_map = raw_gaze[id_key]
            if not isinstance(frames_map, Mapping):
                raise PlayDataError(
                    f"viewer JSON 'gaze'[{id_key!r}]: expected a frame-to-[heading, score] object."
                )
            try:
                sorted_frames = sorted(frames_map, key=lambda x: int(x))
            except (TypeError, ValueError) as exc:
                raise PlayDataError(
                    f"viewer JSON 'gaze' id {pid}: invalid frame key ({exc})."
                ) from exc
            for frame_key in sorted_frames:
                frame_int = int(frame_key)
                if frame_int < first_frame or frame_int > last_frame:
                    raise PlayDataError(
                        f"viewer JSON: gaze frame {frame_int} for id {pid} is outside "
                        f"[{first_frame}, {last_frame}]; the export's 'gaze' and 'bodies' disagree. "
                        "Align frames between 'gaze' and 'bodies'."
                    )
                entry = frames_map[frame_key]
                if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                    raise PlayDataError(
                        f"viewer JSON 'gaze' frame {frame_int} id {pid}: expected [heading, score], got {entry!r}."
                    )
                try:
                    heading_val = float(entry[0])
                    score_val = np.nan if entry[1] is None else float(entry[1])
                except (TypeError, ValueError) as exc:
                    raise PlayDataError(
                        f"viewer JSON 'gaze' frame {frame_int} id {pid}: non-numeric [heading, score] ({exc})."
                    ) from exc
                g_frames.append(frame_int)
                g_obj_ids.append(pid)
                g_headings.append(heading_val)
                g_scores.append(score_val)
        n_headings = len(g_frames)
        if n_headings:
            headings_df = coerce(
                "headings",
                pd.DataFrame({
                    "frame": g_frames,
                    "object_id": g_obj_ids,
                    "camera": pd.array([pd.NA] * n_headings, dtype="string"),
                    "heading_rad": g_headings,
                    "pattern": pd.array([pd.NA] * n_headings, dtype="string"),
                    "keypoint_score": g_scores,
                    "error_rad": np.full(n_headings, np.nan, dtype=np.float64),
                }),
            )
        else:
            headings_df = empty_table("headings")

    los = doc.get("los")
    los_x = float(los["x"]) if isinstance(los, Mapping) and los.get("x") is not None else None
    meta = make_meta(
        play=str(doc["play"]),
        fps=float(doc["fps"]),
        first_frame=first_frame,
        last_frame=last_frame,
        clip_offset_frames=clip_offset_frames,
        line_of_scrimmage_x=los_x,
    )

    result = PlayData(
        meta=meta,
        objects=objects_df,
        joints=joints_df,
        names=names_df,
        shares=None,
        moves=None,
        events=None,
        headings=headings_df,
    )
    validate(result)
    return result
