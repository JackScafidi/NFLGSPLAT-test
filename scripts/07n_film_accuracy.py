#!/usr/bin/env python
"""The accuracy ruler: the render's drawn bodies against the film's keypoints, per camera (review V05, F03).

    python scripts/05k_render_hifi.py --play-dir P --out-dir P/render_hifi --export-joints P/drawn.json --no-render \
        [the same look flags as the render being scored: --gait --ball ...]
    python scripts/07n_film_accuracy.py --play-dir P --joints P/drawn.json [--out DIR] [--tag v123]

Scores exactly what 05k draws (every timeline rule applied), not the pose caches (05t does those).
Writes ``film_accuracy.parquet`` (one row per camera, frame and player) and ``film_accuracy.json`` (the
summary) to ``--out`` (default ``<diag_dir>/<play>[_<tag>]_film_accuracy``) and prints the headline:
median error per body in px p50 / p90 per camera, live frames (snap to down) and the ankles.

Read-only on the play dir. Needs neither the body model nor torch: numpy, pandas and the play's
cameras.npz, clip_offset.json, keypoints_2d.parquet and play_end.json.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from nfl_gsplat import settings
from nfl_gsplat.calibration.cameras_io import load_camera_track
from nfl_gsplat.errors import SetupError
from nfl_gsplat.eval import film_accuracy as fa
from nfl_gsplat.render.play_timeline import clip_offset, play_end, play_snap
from nfl_gsplat.utils.io import atomic_parquet


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--joints", required=True, type=Path, help="05k --export-joints JSON (the drawn bodies)")
    ap.add_argument("--keypoints", type=Path, default=None, help="default <play-dir>/keypoints_2d.parquet")
    ap.add_argument("--cams", nargs="+", default=["sideline", "endzone"])
    ap.add_argument("--min-conf", type=float, default=fa.MIN_CONF)
    ap.add_argument("--min-joints", type=int, default=fa.MIN_JOINTS)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--tag", default="")
    args = ap.parse_args(argv)
    P = args.play_dir

    kpath = args.keypoints or P / "keypoints_2d.parquet"
    if not kpath.exists():
        raise SetupError(f"{kpath} not found: run 05m (keypoints) for this play first")
    if not args.joints.exists():
        raise SetupError(f"{args.joints} not found: run 05k with --export-joints {args.joints} --no-render first")
    bodies, teams, members = fa.bodies_from_export(json.loads(args.joints.read_text(encoding="utf-8")))
    tracks = {c: t for c, t in load_camera_track(P / "cameras.npz").items() if c in args.cams}
    if not tracks:
        raise SetupError(f"none of {args.cams} in {P / 'cameras.npz'}")
    kdf = pd.read_parquet(kpath)
    keypoints = {c: fa.keypoint_sets(kdf, c) for c in tracks}
    offsets = {"sideline": 0, "endzone": clip_offset(P)}
    df, coverage = fa.score(bodies, tracks, keypoints, offsets, min_conf=args.min_conf,
                            min_joints=args.min_joints, members=members, teams=teams)
    if df.empty:
        raise SystemExit("no drawn body could be scored in any camera: check the ids in the export match "
                         "keypoints_2d.parquet's global_player_id and that the cameras are solved")
    snap, down = play_snap(P), play_end(P)
    live = (snap, down) if snap is not None and down is not None else None
    summary = fa.summarise(df, live=live, coverage=coverage)
    summary.update({"play": P.name, "joints": str(args.joints), "min_conf": args.min_conf,
                    "offsets": offsets, "tag": args.tag})

    name = f"{P.name}{'_' + args.tag if args.tag else ''}_film_accuracy"
    out = args.out or Path(settings.get().diag_dir) / name
    out.mkdir(parents=True, exist_ok=True)
    atomic_parquet(df, out / "film_accuracy.parquet", index=False)
    (out / "film_accuracy.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")

    print(f"{len(df)} body-frames scored ({P.name}{' ' + args.tag if args.tag else ''}), min conf {args.min_conf}")
    for cam, d in summary["by_cam"].items():
        m, a = d["median_px"], d["ankle_px"]
        line = (f"  {cam:9s} per-body median px p50 {m.get('p50', float('nan')):6.1f}  p90 {m.get('p90', float('nan')):6.1f}"
                f"  | ankles p50 {a.get('p50', float('nan')):6.1f} p90 {a.get('p90', float('nan')):6.1f}"
                f"  | PCK@0.1 mean {d['pck10'].get('mean', float('nan')):.2f}")
        if "live" in d:
            lm = d["live"]["median_px"]
            line += f"  | live p50 {lm.get('p50', float('nan')):6.1f} p90 {lm.get('p90', float('nan')):6.1f}"
        print(line)
        cov = coverage.get(cam, {})
        print(f"            drawn without a detection {cov.get('drawn_without_detection', 0)}, "
              f"detected but not drawn {cov.get('detected_not_drawn', 0)}, "
              f"frames without a solved camera {cov.get('frames_without_camera', 0)}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
