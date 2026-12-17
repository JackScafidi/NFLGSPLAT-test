#!/usr/bin/env python
"""The silhouette ruler: each drawn body's visible silhouette against the film's person mask, per camera
frame and player (review F04). The joint ruler (07n) says where the joints are drawn; this one says
whether the body's extent is right: too fat or thin, a missing limb, a body standing off its man.

    python scripts/05k_render_hifi.py --play-dir P --out-dir P/render_hifi --no-render \
        --export-silhouettes P/silhouettes [the same look flags as the render being scored: --pads --helmets ...]
    python scripts/05w_person_masks.py --play-dir P --model sam2 --frames-from P/silhouettes
    python scripts/07o_silhouette_accuracy.py --play-dir P --silhouettes P/silhouettes --masks sam2 \
        [--masks-ref maskrcnn] [--into DIR/film_accuracy.json] [--out DIR] [--tag v123]

Scores exactly the meshes 05k draws, z-buffered against each other (nfl_gsplat.eval.silhouette says
what is compared and why). Writes ``silhouette.parquet`` (one row per camera, frame and player) and
``silhouette.json`` (the summary) to ``--out`` (default ``<diag_dir>/<play>[_<tag>]_silhouette``) and
prints the headline: IoU, Boundary IoU, precision and recall p50 / p10 per camera over the boxes at
least --min-box-px tall and --min-visible visible. With --masks-ref the two segmenters' agreement is
the noise floor. With --into the summary is added as ``silhouette`` to the joint ruler's JSON.

Read-only on the play dir. Needs neither the body model nor torch: numpy, pandas, OpenCV, the export
and the mask cache.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from nfl_gsplat import settings
from nfl_gsplat.errors import SetupError
from nfl_gsplat.eval import silhouette as sil
from nfl_gsplat.render.play_timeline import play_end, play_snap
from nfl_gsplat.segment.person_masks import MaskCache
from nfl_gsplat.utils.io import atomic_parquet


def _fmt(d: dict, key: str = "p50") -> str:
    v = d.get(key)
    return "  nan" if v is None else f"{v:5.3f}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--silhouettes", required=True, type=Path, help="05k --export-silhouettes DIR (the drawn bodies)")
    ap.add_argument("--masks", default="sam2", help="mask model whose cache (05w) is the film side")
    ap.add_argument("--masks-ref", default=None, help="a second mask model's cache: the segmenters' agreement floor")
    ap.add_argument("--cams", nargs="+", default=["sideline", "endzone"])
    ap.add_argument("--min-box-px", type=float, default=sil.MIN_BOX_PX)
    ap.add_argument("--min-visible", type=float, default=sil.MIN_VISIBLE)
    ap.add_argument("--into", type=Path, default=None,
                    help="07n's film_accuracy.json: add this summary to it as 'silhouette'")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--tag", default="")
    args = ap.parse_args(argv)
    P = args.play_dir

    try:
        index = sil.load_index(args.silhouettes)
    except (FileNotFoundError, ValueError) as exc:
        raise SetupError(str(exc)) from exc
    cams = [c for c in args.cams if index["frames"].get(c)]
    if not cams:
        raise SetupError(f"{args.silhouettes} holds no frames for {args.cams}: was the camera solved on the "
                         "rendered frames?")
    film = MaskCache(P, args.masks)
    for c in cams:
        if not film.frames(c):
            raise SetupError(f"no {args.masks} masks for {c} in {film.root}: run "
                             f"scripts/05w_person_masks.py --play-dir {P} --model {args.masks} "
                             f"--frames-from {args.silhouettes}")
    ref = MaskCache(P, args.masks_ref) if args.masks_ref else None
    if args.into is not None and not args.into.exists():
        raise SetupError(f"{args.into} not found: run scripts/07n_film_accuracy.py first, or leave out --into")

    df, coverage = sil.score(args.silhouettes, film, cams=cams, ref_cache=ref)
    if df.empty:
        raise SystemExit("no drawn body had a film mask on any exported frame: check that the export's ids "
                         "match tracks.parquet's global_player_id and that 05w ran with --frames-from")
    snap, down = play_snap(P), play_end(P)
    live = (snap, down) if snap is not None and down is not None else None
    summary = sil.summarise(df, live=live, coverage=coverage, min_box_px=args.min_box_px,
                            min_visible=args.min_visible)
    summary.update({"play": P.name, "silhouettes": str(args.silhouettes), "masks": args.masks,
                    "masks_ref": args.masks_ref, "offsets": index.get("offsets", {}), "tag": args.tag})

    name = f"{P.name}{'_' + args.tag if args.tag else ''}_silhouette"
    out = args.out or Path(settings.get().diag_dir) / name
    out.mkdir(parents=True, exist_ok=True)
    atomic_parquet(df, out / "silhouette.parquet", index=False)
    (out / "silhouette.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    if args.into is not None:
        doc = json.loads(args.into.read_text(encoding="utf-8"))
        doc["silhouette"] = summary
        args.into.write_text(json.dumps(doc, indent=1), encoding="utf-8")

    print(f"{len(df)} body-frames scored ({P.name}{' ' + args.tag if args.tag else ''}) against {args.masks} masks; "
          f"headline over boxes >= {args.min_box_px:g} px and >= {args.min_visible:.0%} visible")
    for cam, d in summary["by_cam"].items():
        line = (f"  {cam:9s} IoU p50 {_fmt(d['iou'])} p10 {_fmt(d['iou'], 'p10')}"
                f"  | BIoU p50 {_fmt(d['biou'])}  | precision {_fmt(d['precision'])} recall {_fmt(d['recall'])}"
                f"  | height ratio {_fmt(d['height_ratio'])}  ({d['rows']['gated']} of {d['rows']['all']} rows)")
        if "live" in d:
            line += f"  | live IoU p50 {_fmt(d['live']['iou'])}"
        if "segmenter_agreement_iou" in d:
            line += f"  | segmenters agree p50 {_fmt(d['segmenter_agreement_iou'])}"
        print(line)
        cov = coverage.get(cam, {})
        print(f"            frames without masks {cov.get('frames_without_film_masks', 0)}, "
              f"drawn without a mask {cov.get('drawn_without_film_mask', 0)}, "
              f"masks not drawn {cov.get('film_masks_not_drawn', 0)}")
    print(f"IoU dips (below the player's own median by {sil.DIP}): {summary['dips']['n']}")
    print(f"wrote {out}" + (f" and the 'silhouette' block of {args.into}" if args.into else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
