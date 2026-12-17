#!/usr/bin/env python
"""05y (opt-in): SMPL-X shape per player from triangulated bone lengths plus the roster height.

WHY. The roster build (render.roster_shape, used by 05p and the timeline) sets size and girth
from height and weight, and cannot see limb proportions; a player with no roster entry keeps
the mean body. 05n triangulates shins, arms and the shoulder span on every frame both cameras
saw, which is exactly the evidence the proportions need.

WHAT. For each player in <play>/poses_tri.json: robust bone lengths over the frames
(pose.shape_from_bones.observed_bone_lengths), then a regularised least-squares fit of the
first --n-betas SMPL-X shape coefficients to those lengths, the roster stature where one is
known (vertex-based, from the .npz arrays, no torch) and SMPLify's unit-normal shape prior
(pose.shape_from_bones.fit_betas_to_bones). Writes <play>/shape_bones.json (plain JSON):
betas and a per-bone before/after report per player. NOTHING in the pipeline reads it yet.

Roster heights come from <play>/identity_resolved.pkl (render.roster_shape.heights_from_identity,
the same source 05p uses) when it exists, or from --heights {pid: metres} JSON, which wins.
--no-roster fits the bones and the prior alone.

USAGE:
  python scripts/05y_shape_from_bones.py --play-dir data/all22/<game>/play_001
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nfl_gsplat import settings  # noqa: E402
from nfl_gsplat.errors import SetupError  # noqa: E402
from nfl_gsplat.pose.shape_from_bones import (  # noqa: E402
    ShapeFromBonesConfig,
    fit_betas_to_bones,
    linear_joint_model,
    observed_bone_lengths,
    stature_fn_from_mesh,
)


def load_model_arrays(body_models: Path, gender: str):
    """``(J_regressor, v_template, shapedirs)`` from the SMPL-X ``.npz`` (as load_smplx_skeleton reads it)."""
    path = Path(body_models) / "smplx" / f"SMPLX_{gender.upper()}.npz"
    if not path.exists():
        raise SetupError(f"SMPL-X model not found at {path}. See SETUP.md §2 (license-gated download), "
                         "or pass --body-models.")
    data = np.load(path, allow_pickle=True)
    return (np.asarray(data["J_regressor"], np.float64), np.asarray(data["v_template"], np.float64),
            np.asarray(data["shapedirs"], np.float64))


def load_heights(args, P: Path) -> dict[int, float]:
    if args.no_roster:
        return {}
    if args.heights is not None:
        if not args.heights.exists():
            raise SetupError(f"--heights {args.heights} does not exist (expected JSON {{pid: metres}})")
        return {int(k): float(v) for k, v in json.loads(args.heights.read_text()).items()}
    ident = P / "identity_resolved.pkl"
    if not ident.exists():
        print(f"no roster heights: {ident} is missing (run 03d / 08c, or pass --heights, or --no-roster)")
        return {}
    from nfl_gsplat.render.roster_shape import heights_from_identity

    with open(ident, "rb") as fh:
        merged = pickle.load(fh).get("merged", {})
    return heights_from_identity(merged)


def joints_sequence(per_frame: dict) -> np.ndarray:
    frames = sorted(per_frame)
    return np.stack([np.asarray(per_frame[f], np.float64) for f in frames])


def _rms(bones: list, key: str) -> float:
    return float(np.sqrt(np.mean([b[key] ** 2 for b in bones]))) if bones else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--tri", type=Path, default=None, help="default <play-dir>/poses_tri.json (05n)")
    ap.add_argument("--out", type=Path, default=None, help="default <play-dir>/shape_bones.json")
    ap.add_argument("--body-models", type=Path, default=settings.get().body_models)
    ap.add_argument("--gender", default="neutral")
    ap.add_argument("--heights", type=Path, default=None,
                    help="JSON {pid: metres}; overrides identity_resolved.pkl")
    ap.add_argument("--no-roster", action="store_true", help="fit bones and the prior only")
    d = ShapeFromBonesConfig()
    ap.add_argument("--n-betas", type=int, default=d.n_betas)
    ap.add_argument("--prior-sd", type=float, default=d.prior_sd)
    ap.add_argument("--stature-sd", type=float, default=d.stature_sd_m, help="metres")
    ap.add_argument("--sd-floor", type=float, default=d.sd_floor_m, help="metres")
    ap.add_argument("--min-frames", type=int, default=d.min_frames)
    ap.add_argument("--no-shoulder-width", action="store_true",
                    help="drop the shoulder span (COCO shoulder keypoints sit outside SMPL-X's joint centres)")
    args = ap.parse_args()
    P = args.play_dir

    bones = d.bones
    if args.no_shoulder_width:
        bones = tuple(b for b in bones if b[0] != "shoulder_width")
    cfg = ShapeFromBonesConfig(n_betas=args.n_betas, prior_sd=args.prior_sd, stature_sd_m=args.stature_sd,
                               sd_floor_m=args.sd_floor, min_frames=args.min_frames, bones=bones)

    tri_path = args.tri or P / "poses_tri.json"
    if not tri_path.exists():
        raise SetupError(f"{tri_path} not found: run scripts/05n_triangulate_keypoints.py first")
    with open(tri_path, "rb") as fh:
        fused = pickle.load(fh)["fused"]
    Jr, vt, sdirs = load_model_arrays(args.body_models, args.gender)
    J0, S = linear_joint_model(Jr, vt, sdirs, cfg.n_betas)
    stature = stature_fn_from_mesh(vt, sdirs, cfg.n_betas)
    heights = load_heights(args, P)

    players: dict = {}
    skipped: dict = {}
    for pid in sorted(fused):
        try:
            obs = observed_bone_lengths(joints_sequence(fused[pid]), cfg)
            h = heights.get(int(pid))
            betas, rep = fit_betas_to_bones(J0, S, obs, height_m=h, stature_fn=stature, cfg=cfg)
        except ValueError as exc:
            skipped[str(int(pid))] = str(exc)
            print(f"  pid {pid}: skipped -- {exc}")
            continue
        players[str(int(pid))] = {"betas": [float(x) for x in betas], "height_m": h, "report": rep}
        used = [b for b in rep["bones"].values() if b["used"]]
        print(f"  pid {pid}: {len(used)} bones, rms bone error {100 * _rms(used, 'residual_before_m'):.1f} -> "
              f"{100 * _rms(used, 'residual_after_m'):.1f} cm, stature {rep['stature_before_m']:.3f} -> "
              f"{rep['stature_after_m']:.3f} m" + (f" (roster {h:.3f})" if h is not None else " (no roster)")
              + (" [a coefficient at its bound]" if rep["at_bound"] else ""))
    if not players:
        raise SetupError(f"no player in {tri_path} had enough triangulated frames to fit a shape "
                         f"({len(skipped)} skipped; see the reasons above)")

    out = args.out or P / "shape_bones.json"
    blob = {"source": "05y shape from bones", "tri": tri_path.name, "gender": args.gender,
            "config": {"n_betas": cfg.n_betas, "prior_sd": cfg.prior_sd, "stature_sd_m": cfg.stature_sd_m,
                       "sd_floor_m": cfg.sd_floor_m, "min_frames": cfg.min_frames,
                       "bones": [list(b) for b in cfg.bones]},
            "players": players, "skipped": skipped}
    out.write_text(json.dumps(blob, indent=1))
    print(f"fitted {len(players)} players ({len(skipped)} skipped, {len(heights)} roster heights) -> {out}")


if __name__ == "__main__":
    main()
