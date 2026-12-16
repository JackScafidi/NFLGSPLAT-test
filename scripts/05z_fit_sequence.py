#!/usr/bin/env python
"""05z: fit each player's body over the whole play at once against both cameras (pose.sequence_fit).

WHY. 05e/05f fit one frame at a time (pose/fuse_smplx.py runs scipy least_squares per frame, tied to
the frame before only by a pull toward its parameters, temporal_weight), so joints jitter, planted
feet slide, a frame the solver drops is simply missing, and the legs are fitted to triangulated
points rather than to the film. This stage solves one torch problem per player over every record of the play: SMPL-X pose,
root and translation at each record against both cameras' keypoints (robust, confidence-weighted),
with acceleration priors, a pose prior, a one-sided ground term and 05w's foot contacts (a planted
foot holds its height and does not slide). 05m_keypoints_feet's heel and toe points are used when
they exist.

    python scripts/05w_foot_contacts.py --play-dir <play>
    python scripts/05m_keypoints_feet.py --play-dir <play>          # optional, needs the RTMW model
    python scripts/05z_fit_sequence.py --play-dir <play>
    python scripts/05k_render_hifi.py --play-dir <play> --poses-refit <play>/poses_refit_seq.json ...

Writes <play-dir>/poses_refit_seq.json (the same pickle format as poses_refit.json, with a "sequence"
key). Nothing reads it unless 05k is pointed at it, so the default render is unchanged. Runs in the
smplx env (it needs the SMPL-X body model for each player's rest skeleton and foot points).
"""
from __future__ import annotations

import argparse
import pickle
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nfl_gsplat import settings  # noqa: E402
from nfl_gsplat.calibration.cameras_io import load_camera_track  # noqa: E402
from nfl_gsplat.pose.keypoint_filter import reject_outliers  # noqa: E402
from nfl_gsplat.pose.leg_refit import contact_matrix, keypoint_lookup, observations_for  # noqa: E402
from nfl_gsplat.pose.sequence_fit import (PlayerSequence, SequenceFitConfig, feet_lookup,  # noqa: E402
                                          fit_sequences, foot_observations, interpolate_init,
                                          load_smplx_shape, vposer_energy)

MIN_RECORDS = 3


def player_frames(rec_frames: list[int], stride: int, has_kp) -> list[int]:
    """The frames to fit for one player: its cache records, plus every ``stride``-th frame between its
    first and last record where a camera saw it (``has_kp(frame)``). The per-frame fit drops frames it
    could not solve; the whole-play fit puts them back from the film and its neighbours."""
    fs = set(int(f) for f in rec_frames)
    lo, hi = min(fs), max(fs)
    fs.update(f for f in range(lo, hi + 1, max(1, stride)) if has_kp(f))
    return sorted(fs)


def default_keypoints(play_dir: Path) -> Path:
    """The keypoint table the fits read: the per-play fine-tuned detector's (09h,
    keypoints_2d_ft2.parquet) when it exists, else 05m's, as pipeline_play.sh chooses."""
    ft2 = Path(play_dir) / "keypoints_2d_ft2.parquet"
    return ft2 if ft2.is_file() else Path(play_dir) / "keypoints_2d.parquet"


def build_blob(blob: dict, fitted: dict, meta: dict) -> dict:
    """The output cache: ``blob`` with each fitted player's records replaced (and new frames added) by
    ``fitted[pid] = (frames, betas, body_pose [T, 21, 3], global_orient [T, 3], transl [T, 3])``;
    players not fitted keep their records."""
    frames_out = {int(f): {int(p): dict(r) for p, r in recs.items()} for f, recs in blob["frames"].items()}
    for pid, (fs, betas, bp, go, tr) in fitted.items():
        for i, f in enumerate(fs):
            frames_out.setdefault(int(f), {})[int(pid)] = {
                "betas": np.asarray(betas, np.float32).copy(),
                "body_pose": np.asarray(bp[i], np.float32).reshape(-1),
                "global_orient": np.asarray(go[i], np.float32).reshape(3),
                "transl": np.asarray(tr[i], np.float32).reshape(3),
            }
    out = dict(blob)
    out["frames"] = dict(sorted(frames_out.items()))
    out["sequence"] = meta
    return out


def camera_fps(cameras_npz: Path) -> float:
    """The frame rate cameras.npz was written with (02b); 59.94 for an older file without one."""
    with np.load(cameras_npz, allow_pickle=False) as d:
        return float(d["fps"]) if "fps" in d.files else 59.94


def write_atomic(obj, out: Path) -> None:
    tmp = out.with_suffix(out.suffix + ".tmp")
    with open(tmp, "wb") as fh:
        pickle.dump(obj, fh)
    tmp.replace(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--refit", type=Path, default=None,
                    help="pose cache to start from; default <play-dir>/poses_refit.json")
    ap.add_argument("--keypoints", type=Path, default=None,
                    help="default keypoints_2d_ft2.parquet when it exists, else keypoints_2d.parquet "
                         "(pipeline_play.sh's choice for the fits)")
    ap.add_argument("--contacts", type=Path, default=None, help="05w output; default <play-dir>/contacts.parquet")
    ap.add_argument("--no-contacts", action="store_true", help="fit without the contact terms")
    ap.add_argument("--feet", type=Path, default=None,
                    help="05m_keypoints_feet output; default <play-dir>/keypoints_2d_feet.parquet when it exists")
    ap.add_argument("--no-feet", action="store_true", help="ignore the foot keypoints even when they exist")
    ap.add_argument("--offset", type=int, default=None,
                    help="endzone clip offset (sideline f beside endzone f + offset); default clip_offset.json")
    ap.add_argument("--stride", type=int, default=None,
                    help="fit every stride-th frame between a player's records; default the cache's stride")
    ap.add_argument("--out", type=Path, default=None, help="default <play-dir>/poses_refit_seq.json")
    ap.add_argument("--body-models", type=Path, default=settings.get().body_models)
    ap.add_argument("--vposer", action="store_true",
                    help="add VPoser's ||mu(pose)||^2 as the learned pose prior (needs human_body_prior)")
    ap.add_argument("--fit-betas", action="store_true", help="also fit one body shape per player")
    ap.add_argument("--device", default="cpu", help="torch device, e.g. cuda")
    ap.add_argument("--dtype", default=None, choices=("float32", "float64"),
                    help="default float64 on the CPU, float32 on a GPU")
    ap.add_argument("--players-per-batch", type=int, default=SequenceFitConfig.players_per_batch)
    ap.add_argument("--steps", type=int, default=SequenceFitConfig.stage2_steps, help="L-BFGS outer steps, stage 2")
    ap.add_argument("--min-conf", type=float, default=0.3)
    ap.add_argument("--fps", type=float, default=None,
                    help="frame rate for the acceleration report; default cameras.npz's")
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
    feet = None
    if not args.no_feet:
        fpath = args.feet or P / "keypoints_2d_feet.parquet"
        if fpath.exists():
            feet = feet_lookup(pd.read_parquet(fpath))
        elif args.feet is not None:
            raise SystemExit(f"{fpath} is missing: run scripts/05m_keypoints_feet.py first")
        else:
            print(f"no {fpath.name}: fitting without heel and toe points (run 05m_keypoints_feet.py for them)")
    refit_path = args.refit or P / "poses_refit.json"
    with open(refit_path, "rb") as fh:
        blob = pickle.load(fh)
    if not blob.get("world"):
        raise SystemExit(f"{refit_path} is not a world-mode pose cache (05f/05p output): nothing to fit")
    tracks = load_camera_track(P / "cameras.npz")
    fps = args.fps or camera_fps(P / "cameras.npz")
    kp_path = args.keypoints or default_keypoints(P)
    print(f"keypoints: {kp_path.name}")
    kdf = pd.read_parquet(kp_path)
    if not args.no_keypoint_filter:
        kdf, n_rej = reject_outliers(kdf)
        print(f"keypoint outliers rejected: {n_rej}")
    kp = keypoint_lookup(kdf)
    shifts = {"sideline": 0, "endzone": offset}
    stride = int(args.stride or blob.get("stride", 1) or 1)
    seen = {(int(pid), int(fc) - shifts.get(str(cam), 0)) for (cam, pid, fc) in kp}

    cuda = str(args.device).startswith("cuda")
    cfg = SequenceFitConfig(device=args.device, dtype=args.dtype or ("float32" if cuda else "float64"),
                            players_per_batch=args.players_per_batch, stage2_steps=args.steps,
                            fit_betas=args.fit_betas)
    prior_fn = None
    if args.vposer:
        from nfl_gsplat.pose import pose_prior

        vp = pose_prior.load()
        if cuda:
            vp = vp.to(args.device)
        prior_fn = vposer_energy(vp)
    else:
        cfg = replace(cfg, pose_prior_weight=0.0)

    by_pid: dict[int, list[int]] = {}
    for f, recs in blob["frames"].items():
        for pid in recs:
            by_pid.setdefault(int(pid), []).append(int(f))
    seqs, pids, skipped, betas_of, t0 = [], [], [], {}, time.time()
    for pid, rec_fs in sorted(by_pid.items()):
        if args.players and pid not in args.players:
            continue
        rec_fs = sorted(rec_fs)
        if len(rec_fs) < MIN_RECORDS:
            skipped.append((pid, f"{len(rec_fs)} records"))
            continue
        recs = [blob["frames"][f][pid] for f in rec_fs]
        betas = np.mean([np.asarray(r["betas"], float).ravel() for r in recs], axis=0)
        fs = player_frames(rec_fs, stride, lambda f, pid=pid: (pid, f) in seen)
        bp, go, tr = interpolate_init(
            fs, rec_fs,
            np.stack([np.asarray(r["body_pose"], float).reshape(21, 3) for r in recs]),
            np.stack([np.asarray(r["global_orient"], float).reshape(3) for r in recs]),
            np.stack([np.asarray(r["transl"], float).reshape(3) for r in recs]))
        obs = observations_for(pid, fs, kp, tracks, shifts, min_conf=args.min_conf)
        if obs.conf.sum() == 0:
            skipped.append((pid, "no keypoints at its records"))
            continue
        rest, foot_rest, sdirs, fdirs = load_smplx_shape(args.body_models, betas=betas, n_betas=betas.size)
        uvf = cff = None
        if feet is not None:
            uvf, cff = foot_observations(pid, fs, feet, tracks, shifts, min_conf=args.min_conf)
        seqs.append(PlayerSequence(
            frames=np.asarray(fs), rest=rest, body_pose=bp, global_orient=go, transl=tr,
            K=obs.K, R=obs.R, t=obs.t, uv=obs.uv, conf=obs.conf,
            foot_rest=foot_rest, uv_feet=uvf, conf_feet=cff,
            p_contact=contact_matrix(contacts, pid, fs) if contacts is not None else None,
            betas=betas, shape_dirs=sdirs, foot_shape_dirs=fdirs))
        pids.append(pid)
        betas_of[pid] = betas
    if not seqs:
        raise SystemExit("no player to fit; " + "; ".join(f"{p}: {w}" for p, w in skipped))

    results = fit_sequences(seqs, cfg, pose_prior_fn=prior_fn, fps=fps)
    fitted, rows = {}, []
    for pid, s, r in zip(pids, seqs, results):
        betas = r.betas if r.betas is not None else betas_of[pid]
        fitted[pid] = (s.frames, betas, r.body_pose, r.global_orient, r.transl)
        st = {k: v for k, v in r.stats.items() if not isinstance(v, dict)}
        rows.append({"pid": pid, "added": len(s.frames) - len(by_pid[pid]), **st})
    st = pd.DataFrame(rows)
    meta = {"source": "05z whole-play fit", "players": [int(p) for p in st["pid"]], "stride": stride,
            "contacts": contacts is not None, "feet": feet is not None, "vposer": bool(args.vposer),
            "config": {k: v for k, v in asdict(cfg).items() if k != "hinges"}}
    out = args.out or P / "poses_refit_seq.json"
    write_atomic(build_blob(blob, fitted, meta), out)

    def med(col):
        return st[col].median() if col in st else float("nan")

    print(f"fitted {len(st)} players ({len(skipped)} skipped, {int(st['added'].sum())} frames added) "
          f"in {time.time() - t0:.0f} s")
    print(f"limb reprojection p50 {med('reproj_px_before'):.1f} -> {med('reproj_px_after'):.1f} px; "
          f"planted-ankle slide p50 {med('skate_cm_per_frame_before'):.2f} -> "
          f"{med('skate_cm_per_frame_after'):.2f} cm/frame; joint accel p50 {med('accel_ms2_before'):.1f} -> "
          f"{med('accel_ms2_after'):.1f} m/s^2; lowest ankle {st['min_ankle_z_after'].min():.3f} m -> {out}")


if __name__ == "__main__":
    main()
