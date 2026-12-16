#!/usr/bin/env python
"""05x: refit the legs of the pose cache against both cameras with planted feet held (pose.leg_refit, F09).

WHY. The fitted legs slide on planted feet and the renderer covers that with synthetic gait and a
rhythm-guessed foot lock. This stage refits each player's hips, knees and pelvis offset over the
whole play: both cameras' keypoints, 05w's foot contacts (a planted ankle stays put at ankle height),
a one-sided ground term and smoothness. The upper body and the orientation stay as fitted.

    python scripts/05w_foot_contacts.py --play-dir <play>
    python scripts/05x_refit_legs.py --play-dir <play>
    python scripts/05k_render_hifi.py --play-dir <play> --poses-refit <play>/poses_refit_legs.json ...

Writes <play-dir>/poses_refit_legs.json (the same pickle format as poses_refit.json, with a "legs"
key). Nothing reads it unless 05k is pointed at it, so the default render is unchanged. Runs in the
smplx env (it needs the SMPL-X body model for each player's rest skeleton).
"""
from __future__ import annotations

import argparse
import pickle
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nfl_gsplat import settings  # noqa: E402
from nfl_gsplat.calibration.cameras_io import load_camera_track  # noqa: E402
from nfl_gsplat.pose.forward_kinematics import load_smplx_skeleton  # noqa: E402
from nfl_gsplat.pose.keypoint_filter import reject_outliers  # noqa: E402
from nfl_gsplat.pose.leg_refit import (LegRefitConfig, contact_matrix, keypoint_lookup,  # noqa: E402
                                       observations_for, refit_legs)

MIN_RECORDS = 3


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--refit", type=Path, default=None, help="pose cache to refit; default <play-dir>/poses_refit.json")
    ap.add_argument("--keypoints", type=Path, default=None, help="default <play-dir>/keypoints_2d.parquet")
    ap.add_argument("--contacts", type=Path, default=None, help="05w output; default <play-dir>/contacts.parquet")
    ap.add_argument("--no-contacts", action="store_true",
                    help="refit without contact terms (reprojection, ground and smoothness only)")
    ap.add_argument("--offset", type=int, default=None,
                    help="endzone clip offset (sideline f beside endzone f + offset); default clip_offset.json")
    ap.add_argument("--out", type=Path, default=None, help="default <play-dir>/poses_refit_legs.json")
    ap.add_argument("--body-models", type=Path, default=settings.get().body_models)
    ap.add_argument("--sigma-px", type=float, default=LegRefitConfig.sigma_px)
    ap.add_argument("--min-conf", type=float, default=0.3)
    ap.add_argument("--players", type=int, nargs="*", default=None, help="only these player ids")
    ap.add_argument("--no-keypoint-filter", action="store_true", help="skip pose.keypoint_filter.reject_outliers")
    args = ap.parse_args()

    P = args.play_dir
    offset = args.offset
    if offset is None:
        off_path = P / "clip_offset.json"
        if not off_path.exists():
            raise SystemExit(f"{off_path} is missing: run scripts/05o_clip_offset.py first, or pass --offset")
        from nfl_gsplat.render.play_timeline import clip_offset  # the one reader of clip_offset.json

        offset = clip_offset(P)
    contacts = None
    if not args.no_contacts:
        cpath = args.contacts or P / "contacts.parquet"
        if not cpath.exists():
            raise SystemExit(f"{cpath} is missing: run scripts/05w_foot_contacts.py first, or pass --no-contacts")
        contacts = pd.read_parquet(cpath)
    refit_path = args.refit or P / "poses_refit.json"
    with open(refit_path, "rb") as fh:
        blob = pickle.load(fh)
    if not blob.get("world"):
        raise SystemExit(f"{refit_path} is not a world-mode pose cache (05f/05p output): nothing to refit")
    tracks = load_camera_track(P / "cameras.npz")
    kdf = pd.read_parquet(args.keypoints or P / "keypoints_2d.parquet")
    if not args.no_keypoint_filter:
        kdf, n_rej = reject_outliers(kdf)
        print(f"keypoint outliers rejected: {n_rej}")
    kp = keypoint_lookup(kdf)
    shifts = {"sideline": 0, "endzone": offset}
    cfg = LegRefitConfig(sigma_px=args.sigma_px)

    by_pid: dict[int, list[int]] = {}
    for f, recs in blob["frames"].items():
        for pid in recs:
            by_pid.setdefault(int(pid), []).append(int(f))
    frames_out = {int(f): {int(p): dict(r) for p, r in recs.items()} for f, recs in blob["frames"].items()}
    rows, skipped, t0 = [], [], time.time()
    for pid, fs in sorted(by_pid.items()):
        if args.players and pid not in args.players:
            continue
        fs = sorted(fs)
        if len(fs) < MIN_RECORDS:
            skipped.append((pid, f"{len(fs)} records"))
            continue
        recs = [frames_out[f][pid] for f in fs]
        betas = np.mean([np.asarray(r["betas"], float) for r in recs], axis=0)
        rest, _ = load_smplx_skeleton(args.body_models, betas=betas)
        bp = np.stack([np.asarray(r["body_pose"], float).reshape(21, 3) for r in recs])
        go = np.stack([np.asarray(r["global_orient"], float).reshape(3) for r in recs])
        tr = np.stack([np.asarray(r["transl"], float).reshape(3) for r in recs])
        obs = observations_for(pid, fs, kp, tracks, shifts, min_conf=args.min_conf)
        if obs.conf.sum() == 0:
            skipped.append((pid, "no keypoints at its records"))
            continue
        pc = contact_matrix(contacts, pid, fs) if contacts is not None else None
        res = refit_legs(rest, fs, bp, go, tr, obs, pc, cfg)
        for i, f in enumerate(fs):
            frames_out[f][pid]["body_pose"] = res.body_pose[i].reshape(-1).astype(np.float32)
            frames_out[f][pid]["transl"] = res.transl[i].astype(np.float32)
        rows.append({"pid": pid, "records": len(fs), **res.stats})

    if not rows:
        raise SystemExit("no player refit; " + "; ".join(f"{p}: {w}" for p, w in skipped))
    st = pd.DataFrame(rows)
    out_blob = dict(blob)
    out_blob["frames"] = frames_out
    out_blob["legs"] = {"source": "05x leg refit", "players": [int(p) for p in st["pid"]],
                        "contacts": contacts is not None, "config": asdict(cfg)}
    out = args.out or P / "poses_refit_legs.json"
    tmp = out.with_suffix(".json.tmp")
    with open(tmp, "wb") as fh:
        pickle.dump(out_blob, fh)
    tmp.replace(out)
    print(f"refit the legs of {len(st)} players ({len(skipped)} skipped) in {time.time() - t0:.0f} s")
    print(f"leg reprojection p50 {st['reproj_px_before'].median():.1f} -> {st['reproj_px_after'].median():.1f} px; "
          f"planted-ankle slide p50 {100 * st['skate_m_before'].median():.1f} -> "
          f"{100 * st['skate_m_after'].median():.1f} cm/frame; lowest ankle {st['min_ankle_z'].min():.3f} m -> {out}")


if __name__ == "__main__":
    main()
