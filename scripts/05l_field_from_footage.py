"""05l: the field texture from the footage (field.footage_texture).

WHAT: warps every n-th frame of each calibrated camera onto the ground
plane with the person boxes (tracks.parquet) and a shadow footprint around
each box's feet masked out, takes the per-texel shortest-half estimate over
the play (players and their shadows move out of it), fills the holes where
a player stood the whole time from the neighbouring turf with the paint
redrawn, and composites over the procedural field where the cameras never
looked. Writes ``<play-dir>/field_texture.npz`` (texture, count, res_m,
filled, shadow_template, shadow_azimuths_deg, ...) and a PNG preview.

USAGE:
  python scripts/05l_field_from_footage.py --play-dir data/all22/<game>/play_001
  05k --field-texture <play-dir>/field_texture.npz renders on it.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=None, help="default <play-dir>/field_texture.npz")
    ap.add_argument("--preview", type=Path, default=None, help="PNG of the composite (default next to --out)")
    ap.add_argument("--res-m", type=float, default=0.12, help="texels; 05k's --field-res-m must match")
    ap.add_argument("--stride", type=int, default=4)
    ap.add_argument("--cams", nargs="+", default=["sideline", "endzone"])
    ap.add_argument("--min-count", type=int, default=None)
    ap.add_argument("--min-px2", type=float, default=None)
    ap.add_argument("--shadow-radius-m", type=float, default=None,
                    help="disc masked around every foot point (default footage_texture.SHADOW_RADIUS_M); 0 = none")
    ap.add_argument("--box-gap-frames", type=int, default=None,
                    help="hold a track's box across missed detections up to this many video frames "
                         "(default footage_texture.BOX_GAP_FRAMES, ~1 s); 0 = only the detected boxes")
    ap.add_argument("--no-shadow-template", action="store_true",
                    help="mask only the disc, not the shadow lobes measured around the feet")
    ap.add_argument("--fill-max-m", type=float, default=None,
                    help="fill holes narrower than twice this from the neighbouring turf "
                         "(default footage_texture.FILL_MAX_M); 0 = leave them procedural")
    ap.add_argument("--gain-compensate", action="store_true",
                    help="per-frame, per-channel gains against a first estimate before the final one "
                         "(evens the two cameras' exposure and white balance)")
    ap.add_argument("--prefilter", action="store_true",
                    help="sample each texel from the image pyramid level of its footprint (anti-aliasing "
                         "where a texel covers several pixels, near the endzone camera); ~2.5x slower warp")
    args = ap.parse_args()

    import imageio.v2 as imageio

    from nfl_gsplat.calibration.cameras_io import load_camera_track
    from nfl_gsplat.field import footage_texture as ft
    from nfl_gsplat.field.procedural_field import render_field_texture

    P = args.play_dir
    tracks = load_camera_track(P / "cameras.npz")
    videos = {c: P / f"{c}.mp4" for c in args.cams if (P / f"{c}.mp4").exists() and c in tracks}
    if not videos:
        print(f"no camera of {args.cams} has both a video and a track in {P}", file=sys.stderr)
        sys.exit(2)
    kw = {}
    if args.min_count is not None:
        kw["min_count"] = args.min_count
    if args.min_px2 is not None:
        kw["min_px2"] = args.min_px2
    boxes = None
    if (P / "tracks.parquet").exists():
        import pandas as pd

        df = pd.read_parquet(P / "tracks.parquet")
        n_rows = len(df)
        df = ft.fill_box_gaps(df, max_gap=ft.BOX_GAP_FRAMES if args.box_gap_frames is None else args.box_gap_frames)
        print(f"track gaps: {len(df) - n_rows} boxes interpolated where a track's detection dropped out")
        boxes = {c: {int(f): g[["bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"]].to_numpy().tolist()
                     for f, g in dv.groupby("frame")}
                 for c, dv in df.groupby("cam")}
        print("person boxes masked out of the frames: "
              + ", ".join(f"{c} {len(b)} frames" for c, b in boxes.items()))
    else:
        print(f"no tracks.parquet in {P}: nobody masked, no shadow footprint; run the tracking stage first")
    if args.shadow_radius_m is not None:
        kw["shadow_radius_m"] = args.shadow_radius_m
    min_count = kw.get("min_count", ft.MIN_COUNT)
    t0 = time.time()
    ground = ft.footage_ground(videos, tracks, res_m=args.res_m, stride=args.stride, boxes=boxes,
                               shadow_template_on=not args.no_shadow_template,
                               gain_compensate=args.gain_compensate, prefilter=args.prefilter, **kw)
    median, count = ground.texture, ground.count
    if ground.shadow_template is not None:
        area = float(ground.shadow_template.sum()) * args.res_m ** 2
        print(f"shadow lobes measured around the feet: {area:.1f} m2 "
              f"({100 * ground.shadow_template.mean():.0f}% of the {ft.SHADOW_WINDOW_M:.0f} m window), "
              f"footprint {float(ground.footprint.sum()) * args.res_m ** 2:.1f} m2 per foot")
        for a, ln in zip(ground.shadow_azimuths_deg, ground.shadow_lengths_m):
            print(f"   shadow lobe at azimuth {a:5.1f} deg (from +x toward +y), {ln:.1f} m long: "
                  f"light from {(a + 180) % 360:5.1f} deg, {np.degrees(np.arctan2(1.9, max(ln, 1e-3))):.0f} deg "
                  "up for a 1.9 m player")
    if ground.gains is not None:
        print("per-frame gains (B, G, R): median " + ", ".join(f"{v:.3f}" for v in np.median(ground.gains, axis=0))
              + f", range {ground.gains.min():.3f}-{ground.gains.max():.3f}")
    turf, paint = ft.footage_colours(median, count, min_count=min_count)
    # footage_colours are BGR (the texture's order); render_field_texture takes RGB.
    procedural = (render_field_texture(args.res_m, turf_rgb=turf[::-1], paint_rgb=paint[::-1])
                  if turf is not None else render_field_texture(args.res_m))
    print(f"footage turf {turf}, paint {paint}; the procedural remainder is drawn in them")
    fill_max_m = ft.FILL_MAX_M if args.fill_max_m is None else args.fill_max_m
    footage, filled = ft.fill_holes(median, count, res_m=args.res_m, min_count=min_count,
                                    fill_max_m=fill_max_m, paint_bgr=paint)
    print(f"holes filled from the neighbouring turf: {int(filled.sum())} texels "
          f"({filled.sum() * args.res_m ** 2:.0f} m2, gaps up to {2 * fill_max_m:.0f} m wide)")
    comp = ft.composite(procedural, footage, count, min_count=min_count, filled=filled)
    seen = float((count >= min_count).mean())
    out = args.out or P / "field_texture.npz"
    ft.save_texture(out, comp, count, res_m=args.res_m, filled=filled, extras={
        "shadow_footprint": ground.footprint, "shadow_darkening": ground.shadow_darkening,
        "shadow_template": ground.shadow_template, "shadow_azimuths_deg": ground.shadow_azimuths_deg,
        "shadow_lengths_m": ground.shadow_lengths_m, "gains": ground.gains})
    preview = args.preview or out.with_suffix(".png")
    imageio.imwrite(preview, np.ascontiguousarray(comp[:, :, ::-1]))       # BGR -> RGB for the eye
    print(f"field texture {comp.shape[1]}x{comp.shape[0]} at {args.res_m} m; footage covers "
          f"{100 * seen:.0f}% of the extent (median count where seen "
          f"{np.median(count[count > 0]):.0f} frames); {time.time() - t0:.0f} s -> {out}, preview {preview}")


if __name__ == "__main__":
    main()
