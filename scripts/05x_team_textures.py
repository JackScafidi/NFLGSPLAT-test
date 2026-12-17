#!/usr/bin/env python
"""Pool each team's kit from the film into one per-vertex texture (F05; compositing.team_texture).

Every drawn body is placed on every --stride-th timeline frame exactly as 05k places it
(render.play_timeline: load_play_timeline + placed_vertices), z-buffered through each broadcast camera's
solved pose, and every film pixel that (a) the z-buffer gives to a body, (b) the person masks give to that
body's player (eroded 1 px) and (c) faces the camera goes, in linear light, to that player's TEAM texture,
weighted by cos^2 x mask score x blur. A per-texel weighted median (streamed through fixed histograms)
outvotes whoever ran in front; the number window is left to the per-player decals; unseen texels are
filled by the mirror, diffusion within the uniform region, then the kit colour. module docstring: why.

Inputs in the play-dir: cameras.npz, sideline.mp4 / endzone.mp4, tracks.parquet, identity_resolved.pkl
(teams), the pose caches the timeline reads, person_masks/<MODEL>/ (scripts/05w_person_masks.py, stride 1
or a grid that covers the frames used here). Camera frames: the timeline runs on sideline frames; the
endzone's own frame is timeline frame + clip_offset.json, and the masks and the video are read there.

Teams come from identity (identity_resolved.pkl merged[pid].team, as 05k). Bodies the timeline draws in
the play's default stance (no pose of their own) occlude but are not pooled (--include-default pools them).

Two passes over the frames: the first reads only the film and the mask boxes for the blur measure's
median per (camera, team) (--no-blur-weight skips it), the second places the bodies and pools.

Out: <out>/team_<TEAM>.npz per team (colour [V, 3] display-encoded for mesh_to_gaussians, colour_linear,
weight [V], fill_source [V]: 0 seen, 1 mirror, 2 diffusion, 3 kit, 4 number window; meta JSON). Render
with 05k --team-texture <out>.

Runs in the smplx env (SMPL-X forward; CPU is enough).

    python scripts/05x_team_textures.py --play-dir <P> --masks sam2
"""
from __future__ import annotations

import argparse
import json
import pickle
import time
from pathlib import Path

import numpy as np

from nfl_gsplat import settings
from nfl_gsplat.errors import SetupError


class ForwardReader:
    """Frames of one video in ascending order, decoded forward (grab past the unwanted ones), RGB uint8."""

    def __init__(self, path: Path):
        import cv2

        if not path.exists():
            raise SetupError(f"{path} not found; the play-dir needs the clip it was solved on")
        self.path = path
        self.cap = cv2.VideoCapture(str(path))
        self.pos = 0
        self.last: tuple[int, np.ndarray] | None = None

    def get(self, frame: int) -> np.ndarray:
        frame = int(frame)
        if self.last is not None and self.last[0] == frame:
            return self.last[1]
        if frame < self.pos:
            raise ValueError(f"{self.path.name}: frame {frame} requested after {self.pos - 1}")
        while self.pos < frame:
            if not self.cap.grab():
                raise SetupError(f"{self.path.name} ends at frame {self.pos}, before frame {frame}")
            self.pos += 1
        ok, img = self.cap.read()
        if not ok:
            raise SetupError(f"{self.path.name} has no frame {frame}")
        self.pos += 1
        self.last = (frame, np.ascontiguousarray(img[..., ::-1]))
        return self.last[1]


def build_parser() -> argparse.ArgumentParser:
    from nfl_gsplat.compositing import team_texture as tt

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--masks", required=True, metavar="MODEL",
                    help="person mask model: reads <play-dir>/person_masks/MODEL (scripts/05w_person_masks.py)")
    ap.add_argument("--stride", type=int, default=3, help="every n-th timeline frame (59.94 fps: neighbours are "
                                                          "nearly the same picture)")
    ap.add_argument("--cams", nargs="+", default=None, help="default: every camera in cameras.npz")
    ap.add_argument("--out", type=Path, default=None, help="default <play-dir>/team_texture")
    ap.add_argument("--body-models", type=Path, default=settings.get().body_models)
    ap.add_argument("--identity", type=Path, default=None, help="default <play-dir>/identity_resolved.pkl")
    ap.add_argument("--start-frame", type=int, default=None, help="first timeline frame (default the first)")
    ap.add_argument("--end-frame", type=int, default=None, help="last timeline frame (default the last)")
    ap.add_argument("--min-cos", type=float, default=tt.MIN_COS)
    ap.add_argument("--bins", type=int, default=tt.N_BINS, help="histogram bins per channel")
    ap.add_argument("--min-weight", type=float, default=tt.MIN_SEEN_WEIGHT,
                    help="total weight below which a texel is unseen and filled")
    ap.add_argument("--no-blur-weight", dest="blur", action="store_false",
                    help="no blur factor (and no first pass)")
    ap.add_argument("--include-default", action="store_true",
                    help="also pool bodies drawn in the play's default stance")
    ap.add_argument("--keep-number-window", dest="exclude_numbers", action="store_false",
                    help="pool the number window too (default: left out, filled with the pooled jersey colour)")
    return ap


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)

    import pandas as pd
    import smplx

    from nfl_gsplat.compositing import team_texture as tt
    from nfl_gsplat.compositing.appearance import film_masks
    from nfl_gsplat.render import uniform as un
    from nfl_gsplat.render.play_timeline import clip_offset, load_play_timeline, placed_vertices
    from nfl_gsplat.segment.person_masks import MaskCache

    P = args.play_dir
    out_dir = args.out or (P / "team_texture")
    ident = args.identity or (P / "identity_resolved.pkl")
    if not ident.exists():
        raise SetupError(f"{ident} not found: teams come from identity (scripts/08c_identity_all22.py)")
    merged = pickle.load(open(ident, "rb")).get("merged", {})
    team_of = {int(pid): str(p.team) for pid, p in merged.items() if getattr(p, "team", None)}
    if not team_of:
        raise SetupError(f"{ident} names no team for any player")
    model = smplx.create(str(args.body_models), model_type="smplx", gender="neutral", use_pca=False, batch_size=1)
    faces = model.faces.astype(np.int64)
    v_t = model.v_template.detach().cpu().numpy().astype(np.float64)
    j_t = (model.J_regressor @ model.v_template).detach().cpu().numpy().astype(np.float64)
    regions = un.regions(v_t, j_t)
    window = un.number_window(v_t, j_t, regions) if args.exclude_numbers else np.zeros(len(v_t), bool)
    mirror = tt.mirror_map(v_t)
    print(f"template: {len(v_t)} texels, mirror pairs for {int((mirror >= 0).sum())}, "
          f"number window {int(window.sum())} texels {'left out' if args.exclude_numbers else 'pooled'}")

    tl, tracks, _df, _frames_all, _poses = load_play_timeline(P, model)
    cams = args.cams or [c for c in ("sideline", "endzone") if c in tracks]
    missing = [c for c in cams if c not in tracks]
    if missing:
        raise SetupError(f"cameras.npz has no {missing}; it has {sorted(tracks)}")
    offset = clip_offset(P)
    shift = {"endzone": offset}

    def cam_frame(cam, f):
        return int(f) + shift.get(cam, 0)

    cache = MaskCache(P, args.masks)
    for c in cams:
        if not cache.frames(c):
            raise SetupError(f"no {args.masks} person masks for {c} in {cache.root}; run "
                             f"scripts/05w_person_masks.py --play-dir {P} --model {args.masks} --cams {c} first")
    tdf = pd.read_parquet(P / "tracks.parquet", columns=["cam", "frame", "track_id"])
    tdf = tdf[tdf["track_id"] >= 0]
    boxed = {c: set(tdf.loc[tdf["cam"] == c, "frame"].astype(int)) for c in cams}

    frames = sorted(tl.states)
    if args.start_frame is not None:
        frames = [f for f in frames if f >= args.start_frame]
    if args.end_frame is not None:
        frames = [f for f in frames if f <= args.end_frame]
    frames = frames[:: max(1, args.stride)]
    if not frames:
        raise SetupError("no timeline frames in the range asked for")

    def usable(cam, f):
        fc = cam_frame(cam, f)
        tr = tracks[cam]
        return 0 <= fc < len(tr.conf) and tr.conf[fc] > 0

    # pass 1: the blur measure's median per (camera, team), from the film crop in each mask's box
    sharp_g: dict[tuple[str, int, int], float] = {}
    med_g: dict[tuple[str, str], float] = {}
    t0 = time.time()
    if args.blur:
        readers = {c: ForwardReader(P / f"{c}.mp4") for c in cams}
        for f in frames:
            for cam in cams:
                if not usable(cam, f):
                    continue
                fc = cam_frame(cam, f)
                fm = film_masks(cache, cam, fc, boxed_frames=boxed[cam])
                if not fm.masks:
                    continue
                frame_rgb = readers[cam].get(fc)
                tt.check_mask_shape(fm, frame_rgb.shape, cam, fc)
                grey = tt.grey(frame_rgb)
                for pid, m in fm.masks.items():
                    x0, y0, x1, y1 = m.box
                    sharp_g[(cam, fc, pid)] = tt.sharpness(grey[max(y0, 0):y1, max(x0, 0):x1])
        by: dict[tuple[str, str], list[float]] = {}
        for (cam, _fc, pid), g in sharp_g.items():
            if pid in team_of and np.isfinite(g):
                by.setdefault((cam, team_of[pid]), []).append(g)
        med_g = {k: float(np.median(v)) for k, v in by.items()}
        print("blur medians (variance of the Laplacian): " + ", ".join(
            f"{c} {t} {g:.4f} ({len(by[(c, t)])} crops)" for (c, t), g in sorted(med_g.items()))
              + f"; {time.time() - t0:.0f} s")

    # pass 2: place, z-buffer, pool
    texels = tt.VertexTexels(faces, len(v_t))
    pools: dict[str, tt.TeamPool] = {t: tt.TeamPool(texels, n_bins=args.bins) for t in sorted(set(team_of.values()))}
    readers = {c: ForwardReader(P / f"{c}.mp4") for c in cams}
    used = {c: 0 for c in cams}
    n_default = 0
    t0 = time.time()
    for i, f in enumerate(frames):
        states = tl.states.get(f, [])
        if not states or not any(usable(c, f) for c in cams):
            continue
        meshes = [(placed_vertices(s, model), faces) for s in states]
        pids = [int(s.pid) for s in states]
        pool_ids = {int(s.pid) for s in states
                    if int(s.pid) in team_of and (args.include_default or s.source != "default")}
        n_default += sum(1 for s in states if s.source == "default")
        for cam in cams:
            if not usable(cam, f):
                continue
            fc = cam_frame(cam, f)
            tr = tracks[cam]
            img = readers[cam].get(fc)
            if img.shape[:2] != (int(tr.height), int(tr.width)):
                raise SetupError(f"{cam}.mp4 frames are {img.shape[1]}x{img.shape[0]} but cameras.npz was solved "
                                 f"at {int(tr.width)}x{int(tr.height)}")
            fm = film_masks(cache, cam, fc, boxed_frames=boxed[cam])
            tt.check_mask_shape(fm, img.shape, cam, fc)
            sharp = {pid: tt.blur_factor(sharp_g.get((cam, fc, pid), float("nan")),
                                         med_g.get((cam, team_of[pid]), float("nan")))
                     for pid in pool_ids}
            intr, pose = tr.at(fc)
            got = tt.frame_samples(meshes, pids, intr.K(), pose.R, pose.t, tt.srgb_to_linear(img), fm,
                                   pool=pool_ids, sharp=sharp, min_cos=args.min_cos)
            for pid, smp in got.items():
                pools[team_of[pid]].add(smp, exclude=window)
            used[cam] += 1
        if (i + 1) % 25 == 0:
            print(f"  {i + 1}/{len(frames)} frames, {time.time() - t0:.0f} s")
    print(f"pooled {sum(used.values())} camera frames ({', '.join(f'{c} {n}' for c, n in used.items())}); "
          f"{n_default} default-posed body-frames {'pooled' if args.include_default else 'occlude only'}; "
          f"{time.time() - t0:.0f} s")

    written = []
    for team, pool in pools.items():
        if pool.n_body_frames == 0:
            print(f"{team}: no pixel pooled; no texture written")
            continue
        colour, weight = pool.estimate()
        seen = weight >= args.min_weight
        kit_lin = tt.srgb_to_linear(un.dress(regions, un.KITS.get(team, un.DEFAULT_KIT)))
        filled, source, counts = tt.fill_unseen(colour, seen, faces, regions=regions, kit_lin=kit_lin,
                                                mirror=mirror, number_window=window if window.any() else None)
        meta = {"team": team, "frames": len(frames), "stride": args.stride, "cameras": used,
                "clip_offset": offset, "masks": args.masks, "body_frames": pool.n_body_frames,
                "pixels": pool.n_pixels, "fill_counts": counts, "min_cos": args.min_cos, "bins": args.bins,
                "min_weight": args.min_weight, "blur_weight": bool(args.blur),
                "number_window_excluded": bool(args.exclude_numbers), "include_default": bool(args.include_default),
                "kit": team if team in un.KITS else "default", "colour_space": "colour sRGB-encoded; colour_linear linear"}
        path = tt.save_team_texture(out_dir, team, filled, weight, source, meta)
        written.append(path)
        print(f"{team}: {pool.n_body_frames} body-frames, {pool.n_pixels} pixels; texels "
              + ", ".join(f"{k} {v}" for k, v in counts.items()) + f" -> {path}")
    if not written:
        raise SetupError("no team got a single pixel: check the masks' player ids against identity's")
    (out_dir / "summary.json").write_text(json.dumps({p.stem: json.loads(str(np.load(p)["meta"]))
                                                      for p in written}, indent=2))


if __name__ == "__main__":
    main()
