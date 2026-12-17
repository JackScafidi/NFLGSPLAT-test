#!/usr/bin/env python
"""High-fidelity render of a play: every player, every frame, upright, 1080p.

Replaces the world-mode preview for the deliverable. Per frame:

  timeline   render.timeline: every detected player's ground position (both
             views' feet fused, smoothed, short gaps bridged), pose from the
             fused refit / the single-view pose / the play's median stance,
             SLERP-interpolated to every frame, tilt clamped to 35 degrees
  bodies     SMPL-X forward per player, feet on the turf under the pelvis
  look       the team colour, or its kit by region (--uniforms); the procedural
             field in the rule-book frame
  render     compositing.frame_renderer: --backend torch (compositing.splat_torch,
             sparse front-to-back compositing, no compiled kernels; default) or
             --backend gsplat (gsplat's CUDA kernels from a prebuilt wheel,
             antialiased by default), the whole scene, 1920x1080
  output     PNG per rendered frame and an mp4 at the source rate / stride

Runs in the smplx env (SMPL-X forward; torch with CUDA).

    python scripts/05k_render_hifi.py --play-dir <P> --out-dir <P>/render_hifi
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import pickle
import time
from pathlib import Path

import numpy as np

from nfl_gsplat.utils.logging import get_logger
from nfl_gsplat import settings
from nfl_gsplat.identity.names import has_number, is_named

_LOG = get_logger(__name__)
BODY_RGB = (0.72, 0.62, 0.55)
TEAM_RGB = {"KC": (0.89, 0.09, 0.22), "BAL": (0.95, 0.95, 0.95), "ARI": (0.62, 0.11, 0.22),
            "SEA": (0.11, 0.22, 0.34)}


def play_end_frame(play_dir):
    """The last frame to draw from ``<play-dir>/play_end.json`` (08x: ``{"end": f, "tail": n}``), or None."""
    import json

    f = Path(play_dir) / "play_end.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text())
    return int(d["end"]) + int(d.get("tail", 0))


def play_dead_frame(play_dir):
    """The dead-ball frame itself from ``<play-dir>/play_end.json`` (``"end"``), or None."""
    import json

    f = Path(play_dir) / "play_end.json"
    if not f.exists():
        return None
    return int(json.loads(f.read_text())["end"])


def play_start_frame(play_dir):
    """The first frame to draw from ``<play-dir>/play_end.json`` (``"start"``, 3 s before the snap), or None."""
    import json

    f = Path(play_dir) / "play_end.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text())
    return int(d["start"]) if d.get("start") is not None else None


def broadcast_camera(track, f: int, offset: int, width: int, height: int):
    """``(K, R, t, g)`` of a broadcast camera for timeline frame ``f``: its own clip's frame ``g = f + offset``
    (the endzone clip runs clip_offset.json frames off the sideline's, which the timeline is on), or the last
    solved frame before it, with ``K`` scaled to ``width`` x ``height``. Raises when ``f + offset`` is outside
    the clip, or no solved frame is at or before it, rather than drawing the bodies through a camera from
    another instant (main drops the frames outside the clip first, see frames_in_clip)."""
    g = int(f) + int(offset)
    if not 0 <= g < len(track.conf):
        raise ValueError(f"timeline frame {f} is camera frame {g}, outside its clip [0, {len(track.conf)})")
    while g >= 0 and track.conf[g] <= 0:
        g -= 1
    if g < 0:
        raise ValueError(f"no solved camera frame at or before {int(f) + int(offset)} (timeline {f}, offset {offset})")
    K = np.asarray(track.K[g], float).copy()
    K[0, :] *= width / float(track.width)
    K[1, :] *= height / float(track.height)
    return K, np.asarray(track.R[g], float), np.asarray(track.t[g], float), g


def frames_in_clip(frames, offset: int, n: int):
    """The timeline frames whose camera frame ``f + offset`` is inside a clip of ``n`` frames."""
    return [f for f in frames if 0 <= int(f) + int(offset) < n]


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", default=None,
                    help="a named look from configs/render_profiles.yaml (render.profiles); flags given here win")
    ap.add_argument("--profiles-file", type=Path, default=None, help="another profiles YAML")
    ap.add_argument("--play-dir", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--poses-refit", type=Path, default=None)
    ap.add_argument("--poses-sideline", type=Path, default=None)
    ap.add_argument("--identity", type=Path, default=None)
    ap.add_argument("--body-models", type=Path, default=settings.get().body_models)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--stride", type=int, default=2, help="render every n-th source frame")
    ap.add_argument("--fps", type=float, default=59.94)
    ap.add_argument("--field-res-m", type=float, default=0.12)
    ap.add_argument("--field-texture", type=Path, default=None,
                    help="05l field_texture.npz (the footage's field); default procedural")
    ap.add_argument("--field-mode", default="splat", choices=["splat", "texture"],
                    help="splat: the field as one Gaussian per texel in the splat scene (procedural_field."
                         "texture_to_gaussians); texture: a mip-mapped texture seen through the ground homography "
                         "(render.ground_plane: no lattice between texels up close, filtered far away, an "
                         "anti-aliased edge), drawn as the background the bodies composite over")
    ap.add_argument("--field-tex-res-m", type=float, default=0.03,
                    help="with --field-mode texture: metres per texel of the procedural field (a --field-texture "
                         "npz keeps its own resolution; --field-res-m is the splat mode's)")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--gait", action="store_true",
                    help="synthesise a running gait for the legs of moving bodies (render.gait); the fit keeps the torso")
    ap.add_argument("--gait-arms", action="store_true",
                    help="with --gait: the arms pump opposite the legs too (render.gait ARMS)")
    ap.add_argument("--start-frame", type=int, default=None,
                    help="first timeline frame to draw (default: play_end.json's start, else the first)")
    ap.add_argument("--end-frame", type=int, default=None,
                    help="last timeline frame to draw; default: <play-dir>/play_end.json (08x) end + tail, else all")
    ap.add_argument("--eye-offset", type=float, nargs=3, default=(2.0, -34.0, 13.0),
                    metavar=("DX", "DY", "DZ"),
                    help="virtual camera eye relative to its target, metres "
                         "(x along the field, y across, z up)")
    ap.add_argument("--export-joints", type=Path, default=None,
                    help="write every drawn body's 22 world joints per frame (JSON) for the interactive viewer")
    ap.add_argument("--export-silhouettes", type=Path, default=None,
                    help="write every drawn body's visible silhouette in each solved broadcast camera "
                         "(z-buffered against the other drawn bodies) to DIR for the silhouette ruler "
                         "(scripts/07o); use with --no-render, or --no-resume when rendering")
    ap.add_argument("--no-render", action="store_true",
                    help="build the bodies (poses, gait, throw, catch, carry, fall) but do not rasterise: for --export-joints")
    ap.add_argument("--body-batch", type=int, default=64,
                    help="bodies per SMPL-X forward (play_timeline.placed_bodies): a frame's ~22 bodies in one call. "
                         "1 is the old one-forward-per-body path, bit for bit; a larger batch differs from it only "
                         "by float32 rounding in the batched matmuls (under a micrometre)")
    ap.add_argument("--fov", type=float, default=55.0, help="horizontal field of view, degrees")
    ap.add_argument("--sky", action="store_true",
                    help="a night-stadium backdrop above the field (render.sky: sky gradient to the camera's horizon, a "
                         "band of stands) instead of the flat near-black background")
    ap.add_argument("--shade", action="store_true",
                    help="light the bodies (render.shade: a stadium key light through each splat's own normal) "
                         "instead of the flat kit colours")
    ap.add_argument("--linear", action="store_true",
                    help="colour-managed render (render.colour): every colour decoded from sRGB to linear light, lit "
                         "(--shade, with render.shade.LINEAR_LIGHT) and composited and blurred (--post-blur) in linear, "
                         "encoded to sRGB once at the output; default off (the gamma-space render as before)")
    ap.add_argument("--splat-sigma", type=float, default=1.0,
                    help="multiplier on every splat's in-plane extent (bodies, and the field in --field-mode splat)")
    ap.add_argument("--splat-opacity", type=float, default=None,
                    help="per-splat opacity for bodies and field (default: each builder's own, ~0.99); "
                         "lower with a larger --splat-sigma so neighbouring splats blend per pixel. "
                         "--field-mode texture's field is not splats: neither flag touches it")
    ap.add_argument("--post-blur", type=float, default=0.0,
                    help="Gaussian blur of the rendered frame, sigma in px (0 = none)")
    ap.add_argument("--follow", action="store_true",
                    help="the virtual camera dollies with the play's smoothed centroid (render.camera_path)")
    ap.add_argument("--view-camera", default=None, choices=["sideline", "endzone"],
                    help="render from that broadcast camera's own solved pose per frame (cameras.npz), K scaled to "
                         "--width/--height: the render then overlays the footage frame for frame")
    ap.add_argument("--uniforms", action="store_true",
                    help="every body wears its team's synthetic kit by region (render.uniform)")
    ap.add_argument("--team-by-colour", action="store_true",
                    help="teams from <play-dir>/team_by_colour.json (08f) instead of identity; "
                         "numbers only where identity's team agrees")
    ap.add_argument("--numbers", action="store_true",
                    help="with --uniforms or --team-texture: jersey numbers on ids whose identity is sure")
    ap.add_argument("--team-texture", type=Path, default=None, metavar="DIR",
                    help="05x pooled team textures: a body whose team has DIR/team_<TEAM>.npz wears it (over "
                         "--uniforms and the 05i fits); --numbers and --helmets still apply")
    ap.add_argument("--pads", action="store_true",
                    help="shoulder vertices pushed out and up (render.helmet.wear_pads)")
    ap.add_argument("--helmets", action="store_true",
                    help="head vertices wear the team's helmet colour, inflated 2 cm, with the team's facemask "
                         "on the lower face (render.helmet)")
    ap.add_argument("--ball", action="store_true",
                    help="draw the football from <play-dir>/ball.json (08y_ball_path.py); the holder's arms carry it "
                         "and the passer throws it (render.carry)")
    ap.add_argument("--cm-before-snap", action="store_true",
                    help="measure the endzone camera's common-mode offset on the UNSNAPPED sideline points and correct every "
                         "endzone point by it before the depth snap (pair_rule.EZ_COMMON_MODE_BEFORE_SNAP, L15; off by default)")
    ap.add_argument("--throw-hand", default="R", choices=["R", "L"], help="the passer's throwing hand")
    sky_grp = ap.add_argument_group("sky consistency", "make the --sky backdrop meet the splatted field")
    sky_grp.add_argument("--sky-turf-match", action="store_true",
                         help="with --sky: the backdrop's turf is the field texture's own edge colour "
                              "(render.sky.turf_colour) instead of the darker hand-set TURF, and its pixel centres "
                              "are the splatter's integer ones (pixel_centre 0.0) instead of +0.5")
    ap.add_argument("--shadows", action="store_true",
                    help="cast each body's (and the ball's) shadow from the key light onto the turf, with a contact "
                         "darkening under planted feet (render.shadow); renders the field and the bodies in two passes")
    ap.add_argument("--shadow-opacity", type=float, default=None, help="with --shadows: default render.shadow.OPACITY")
    ap.add_argument("--contact", type=float, default=None, help="with --shadows: default render.shadow.CONTACT")
    ap.add_argument("--no-resume", dest="resume", action="store_false",
                    help="re-render frames whose PNG already exists (default: skip them)")
    ap.add_argument("--backend", default="torch", choices=["torch", "gsplat"],
                    help="rasteriser (compositing.frame_renderer): torch = splat_torch, no compiled kernels; "
                         "gsplat = gsplat's CUDA kernels, needs a prebuilt gsplat wheel and --device cuda")
    ap.add_argument("--rasterize-mode", default=None, choices=["classic", "antialiased"],
                    help="classic: 3DGS, --eps2d px^2 added to every splat's 2-D covariance, which widens thin "
                         "limbs; antialiased: the Mip-Splatting 2-D filter, the same blur with the opacity "
                         "scaled so coverage is conserved. Default: classic for torch (output unchanged), "
                         "antialiased for gsplat")
    ap.add_argument("--eps2d", type=float, default=0.3,
                    help="screen-space low-pass variance, px^2 (3DGS and gsplat 0.3; Mip-Splatting used 0.1)")
    return ap


def main(argv=None) -> None:
    from nfl_gsplat.render.profiles import apply_profile

    ap = build_parser()
    profile = apply_profile(ap, argv)
    args = ap.parse_args(argv)
    if profile:
        print(f"profile: {profile}")
    if args.sky_turf_match and not args.sky:
        ap.error("--sky-turf-match changes the --sky backdrop; pass --sky too")
    if args.body_batch < 1:
        ap.error(f"--body-batch must be >= 1, got {args.body_batch}")
    from nfl_gsplat.compositing import frame_renderer as fr

    # before the body model and the timeline load: an unusable backend fails in a second, not minutes in
    args.rasterize_mode = fr.resolve(args.backend, args.device, args.rasterize_mode, args.eps2d)
    if args.export_joints is not None and args.no_render and args.resume:
        # the export is filled inside the frame loop; resume would skip every frame whose PNG exists and
        # write an empty file over the last good one (2026-09-22, the v95 joints)
        args.resume = False

    import imageio.v2 as imageio
    import smplx
    import torch

    from nfl_gsplat.compositing.merge_ply import batch_from_arrays
    from nfl_gsplat.compositing.mesh_to_gaussians import merge, mesh_to_gaussians
    from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at
    from nfl_gsplat.field.procedural_field import render_field_texture, texture_to_gaussians
    from nfl_gsplat.render import colour as col
    from nfl_gsplat.render import helmet as hm
    from nfl_gsplat.render import shade as shd
    from nfl_gsplat.render import uniform as un
    from nfl_gsplat.render import timeline as tlm
    from nfl_gsplat.render.carry import ball_at_hand, ball_between_hands, carry_body_pose, catch_body_pose, throw_body_pose
    from nfl_gsplat.render.play_timeline import load_play_timeline, placed_bodies
    from nfl_gsplat.render.stance import stance_body_pose, stance_weights

    P = args.play_dir
    model = smplx.create(str(args.body_models), model_type="smplx", gender="neutral",
                         use_pca=False, batch_size=1)
    faces = model.faces.astype(np.int64)
    team_tex: dict[str, np.ndarray] = {}
    if args.team_texture is not None:
        from nfl_gsplat.compositing.team_texture import load_team_textures

        team_tex = load_team_textures(args.team_texture, n_vertices=int(model.v_template.shape[0]))
        print(f"team textures ({args.team_texture}): {', '.join(sorted(team_tex))}")

    team_of: dict[int, str] = {}
    merged: dict = {}
    ident_path = args.identity or (P / "identity_resolved.pkl")
    if ident_path.exists():
        merged = pickle.load(open(ident_path, "rb")).get("merged", {})
        team_of = {int(pid): p.team for pid, p in merged.items() if getattr(p, "team", None)}
    if args.team_by_colour:
        import json

        tbc_path = P / "team_by_colour.json"
        if tbc_path.exists():
            tbc = json.loads(tbc_path.read_text())
            colour_team = {int(k): r["team"] for k, r in tbc["teams"].items()}
            changed = sum(1 for pid, t in colour_team.items() if team_of.get(pid) not in (None, t))
            team_of.update(colour_team)
            print(f"teams by colour: {len(colour_team)} ids (threshold {tbc['threshold']:.0f}), "
                  f"{changed} differ from identity")
        else:
            # 08f refuses when the colours are not bimodal; identity's teams stand.
            print(f"teams by colour: {tbc_path.name} absent (08f refused or not run); identity teams kept")

    tl, tracks, df, frames_all, poses = load_play_timeline(
        P, model, poses_refit=args.poses_refit, poses_sideline=args.poses_sideline,
        cm_before_snap=True if args.cm_before_snap else None)
    if args.gait:
        from nfl_gsplat.render.gait import gait_timeline

        if args.gait_arms:
            import nfl_gsplat.render.gait as _gait

            _gait.ARMS = True
        snap = tlm.pose_snapshot(tl)
        reps = gait_timeline(tl)
        tlm.label_changed(tl, snap, "gait")
        n_on = sum(r["on"] for r in reps.values())
        print(f"gait: legs synthesised on {n_on} body-frames of {sum(1 for r in reps.values() if r['on'])} ids")
        # the foot lock on the jogging band (render.foot_lock rhythm mode, 2026-09-23): the fitted legs' own
        # stances pinned to the turf below the gait's speed; MODE is read at call time, "off" does nothing
        from nfl_gsplat.render import foot_lock as _fl

        if _fl.MODE != "off":
            snap = tlm.pose_snapshot(tl)
            lreps = _fl.foot_lock_timeline(tl, str(args.body_models), team_of=team_of, boxes_df=df)
            tlm.label_changed(tl, snap, "rule")
            print(f"foot lock ({_fl.MODE}): {sum(r['segments'] for r in lreps.values())} stances on "
                  f"{sum(r['frames'] for r in lreps.values())} body-frames of "
                  f"{sum(1 for r in lreps.values() if r['segments'])} ids")
    frames = frames_all[:: max(1, args.stride)]
    end = args.end_frame if args.end_frame is not None else play_end_frame(P)
    if end is not None:
        n0 = len(frames)
        frames = [f for f in frames if f <= end]
        print(f"clip ends when the play is dead: frame {end} ({n0 - len(frames)} of {n0} rendered frames after it left out)")
        # the aftermath: a body drawn up to the dead ball keeps its last state through the tail (timeline.hold_to_end);
        # the renderer's business, so the ball path and the play end see the tracks as they are
        dead = play_dead_frame(P)
        if dead is not None:
            # the ball's carrier is held from wherever the detector lost him (under the tackle) to the end:
            # the ball sits in his hands through the dead ball and must not float where a man was
            from nfl_gsplat.render.carry import load_holders

            holders_ = load_holders(P)
            carrier = holders_[max(holders_)] if holders_ else None
            always = {carrier} if carrier is not None else set()
            lost = {}
            if carrier is not None:
                # the tacklers the detector lost under the pile before the down (render.tackle.lost_tacklers) are
                # held from their last frame too, so the tackle finds them on the down frame
                from nfl_gsplat.render.tackle import lost_tacklers

                lost = lost_tacklers(tl.states, carrier, team_of or {}, dead)
                always |= set(lost)
            n_end = tlm.hold_to_end(tl, dead, end, teams=team_of or None, always=always or None)
            if n_end:
                print(f"aftermath: {n_end} body-frames held through the tail after the dead ball at {dead}"
                      + (f" (the carrier {carrier} from his last frame)" if carrier is not None else "")
                      + (f"; lost tacklers held from their last frame: {lost}" if lost else ""))
    start = args.start_frame if args.start_frame is not None else play_start_frame(P)
    if start is not None:
        n0 = len(frames)
        frames = [f for f in frames if f >= start]
        print(f"clip starts at frame {start} ({n0 - len(frames)} of {n0} rendered frames before it left out)")
    if args.limit:
        frames = frames[: args.limit]
    print(f"timeline: {len(frames_all)} frames, {len(poses)} posed players, "
          f"{tl.n_default} default-posed, {tl.n_clamped} tilt-clamped states; "
          f"teams for {len(team_of)}")

    # Field once; virtual camera on the players' centroid over the play.
    if args.field_texture is not None:
        from nfl_gsplat.field.footage_texture import load_texture

        field_tex, field_res = load_texture(args.field_texture)
        print(f"field from footage: {args.field_texture} "
              f"({field_tex.shape[1]}x{field_tex.shape[0]} at {field_res} m)")
    elif args.field_mode == "texture":
        field_tex, field_res = render_field_texture(res_m=args.field_tex_res_m), args.field_tex_res_m
    else:
        field_tex, field_res = render_field_texture(res_m=args.field_res_m), args.field_res_m
    ground_tex = None
    if args.field_mode == "texture":
        from nfl_gsplat.render.ground_plane import GroundTexture

        ground_tex = GroundTexture(field_tex, field_res, output_linear=args.linear)
        # the splat scene keeps one invisible Gaussian in the field's place, so a frame with no bodies
        # still merges (alpha 1e-13, under the splatter's 1/255 cut: it draws nothing)
        field = batch_from_arrays(np.zeros((1, 3), np.float32), np.array([[1, 0, 0, 0]], np.float32),
                                  np.full((1, 3), -9.0, np.float32), np.array([-30.0], np.float32),
                                  np.zeros((1, 3, 1), np.float32))
        print(f"field as a texture: {field_tex.shape[1]}x{field_tex.shape[0]} at {field_res} m, "
              f"{ground_tex.n_levels} mip levels (render.ground_plane)")
    else:
        f_xyz, f_rot, f_scale, f_opac, f_dc = texture_to_gaussians(field_tex, field_res)
        field = batch_from_arrays(f_xyz, f_rot, f_scale, f_opac, np.asarray(f_dc, np.float32)[:, :, None])
    sky_kw: dict = {}
    if args.sky_turf_match:
        from nfl_gsplat.render import sky as _sky

        sky_kw = {"turf": _sky.turf_colour(field_tex), "pixel_centre": 0.0}
        print("sky turf matched to the field's edge: RGB "
              + ", ".join(f"{255 * c:.0f}" for c in sky_kw["turf"]))

    def tune(batch):
        """--splat-sigma / --splat-opacity applied to a batch in place."""
        if args.splat_sigma != 1.0:
            batch.scale[:, :2] += np.log(args.splat_sigma)
        if args.splat_opacity is not None:
            a = float(np.clip(args.splat_opacity, 1e-4, 1 - 1e-4))
            batch.opacity[:] = np.log(a / (1 - a))
        return batch

    if ground_tex is None:                          # --field-mode texture's field is one invisible splat
        field = tune(field)

    def lit(batch):
        """--linear then --shade on a built batch: decode its colours to linear light, then the stadium key light
        through each splat's normal (the linear light set when --linear). Neither flag: the batch untouched."""
        if args.linear:
            batch = col.batch_to_linear(batch)
        if args.shade:
            batch = shd.lit_batch(batch, **(shd.LINEAR_LIGHT if args.linear else {}))
        return batch

    if args.linear:
        if ground_tex is None:
            field = col.batch_to_linear(field)      # decoded before the one upload FrameRenderer makes
        print("colour: linear light (sRGB decoded on input, shaded and composited linear, sRGB encoded on output)")
    renderer = None if args.no_render else fr.FrameRenderer(
        args.backend, device=args.device, rasterize_mode=args.rasterize_mode, eps2d=args.eps2d, static=field)
    print(f"rasteriser: {args.backend}, {args.rasterize_mode}, eps2d {args.eps2d} px^2")
    centre = np.median(np.concatenate([np.stack([s.xy for s in tl.states[f]])
                                       for f in frames if f in tl.states]), axis=0)
    target = np.array([centre[0], centre[1], 1.0])
    eye = target + np.array(args.eye_offset, float)
    R_v, t_v = look_at(eye, target)
    K_v = intrinsics(args.width, args.height, fov_deg=args.fov)
    print(f"camera on ({centre[0]:.1f}, {centre[1]:.1f}) m")
    view_track = None
    view_offset = 0
    stale_views = 0
    if args.view_camera:
        from nfl_gsplat.calibration.cameras_io import load_camera_track
        from nfl_gsplat.render.play_timeline import clip_offset as _view_offset

        view_track = load_camera_track(P / "cameras.npz")[args.view_camera]
        # the timeline runs on the sideline clock; the endzone film is clip_offset frames off it (05q, the export)
        view_offset = _view_offset(P) if args.view_camera == "endzone" else 0
        print(f"camera: the {args.view_camera} broadcast camera's own pose per frame "
              f"({int(view_track.width)}x{int(view_track.height)} scaled to {args.width}x{args.height}), "
              f"its frame = timeline frame {view_offset:+d}")
        n0 = len(frames)
        frames = frames_in_clip(frames, view_offset, len(view_track.conf))
        if n0 - len(frames):
            print(f"camera: {n0 - len(frames)} of {n0} rendered frames are outside the {args.view_camera} clip "
                  f"and left out")
        if not frames:
            raise SystemExit(f"no rendered frame is inside the {args.view_camera} clip")

    def broadcast_view(f):
        """``(K, R, t, dist)`` of the broadcast camera at timeline frame ``f`` (see broadcast_camera). ``dist`` is its
        lens at that frame (None for a pinhole track): the render lands in the film's own geometry. A radial k1 is in
        normalised coordinates, so scaling K to --width/--height leaves it unchanged."""
        nonlocal stale_views
        K, R, t, g = broadcast_camera(view_track, f, view_offset, args.width, args.height)
        stale_views += int(g != int(f) + view_offset)
        return K, R, t, view_track.distortion(g)

    path = None
    if args.follow:
        from nfl_gsplat.render.camera_path import follow_path

        path = follow_path(frames_all, {f: np.mean([s.xy for s in tl.states[f]], axis=0)
                                        for f in frames_all if tl.states.get(f)},
                           eye_offset=tuple(args.eye_offset))
        print("camera follows the play (smoothed centroid dolly)")

    v_t = model.v_template.detach().cpu().numpy()
    j_t = (model.J_regressor @ model.v_template).detach().cpu().numpy()
    head = hm.head_mask(v_t, j_t)
    face = hm.facemask_mask(v_t, j_t)
    pads = hm.pads_mask(v_t, j_t)
    kit_colours: dict[str, np.ndarray] = {}
    numbered: dict[int, int] = {}
    decal_of: dict[int, tuple] = {}              # pid -> (Decal, number colour)
    if args.uniforms or team_tex:
        masks = un.regions(v_t, j_t)
        kit_colours = {team: un.dress(masks, kit) for team, kit in un.KITS.items()}
        kit_colours[""] = un.dress(masks, un.DEFAULT_KIT)
        # Numbers only where identity is sure: a roster name AND a (team,
        # number) no other id of the play claims (the OCR names several ids
        # after one player; those stay blank rather than wrong).
        named = {int(pid): p for pid, p in merged.items()
                 if is_named(p)
                 and getattr(p, "team", None) in un.KITS
                 and team_of.get(int(pid), getattr(p, "team", None)) == getattr(p, "team", None)}
        claims = collections.Counter((p.team, p.jersey) for p in named.values())
        decal_cache: dict[int, object] = {}
        for pid, p in named.items():
            if not args.numbers:
                break
            if claims[(p.team, p.jersey)] == 1 and p.jersey is not None and 0 <= int(p.jersey) <= 99:
                num = int(p.jersey)
                if num not in decal_cache:
                    decal_cache[num] = un.number_decal(v_t, j_t, faces, masks, num)
                decal_of[pid] = (decal_cache[num], un.KITS[p.team].number)
                numbered[pid] = pid                                   # counted below
        print(("uniforms: " + ", ".join(f"{t or 'unknown'} kit" for t in kit_colours) + "; " if args.uniforms else "")
              + f"numbers on {len(numbered)} sure ids of {len(named)} named")

    hands_at: dict = {}          # frame -> the holder's ball position (render.carry), filled as bodies are built
    stance_w: dict = {}          # (pid, frame) -> weight of the under-centre stance on the quarterback's held frames
    held_by_pid: dict = {}
    for hp, hf in getattr(tl, "held", set()):
        held_by_pid.setdefault(int(hp), []).append(int(hf))
    for hp, hfs in held_by_pid.items():
        for hf, sw_ in stance_weights(hfs).items():
            stance_w[(hp, hf)] = sw_
    if stance_w:
        print(f"stance: the quarterback under centre on {len(stance_w)} held frames of {len(held_by_pid)} ids")

    export: dict | None = {} if args.export_joints else None
    export_ids: dict = {}
    export_src: dict = {}                         # frame -> pid -> {limb group: source} (F10)
    held_set = set(getattr(tl, "held", set()))
    tracks_g = None
    if args.export_joints:
        from nfl_gsplat.calibration.cameras_io import load_camera_track as _lct_g

        tracks_g = _lct_g(P / "cameras.npz")

    def posed_state(s, f):
        """The state as drawn on frame f: the stance, throw, catch, carry and fall poses over its fitted pose."""
        bp_in = s.body_pose
        sw = stance_w.get((int(s.pid), f))
        if sw:                                    # the quarterback held under centre: his stance, not a copied crouch
            s = dataclasses.replace(s, body_pose=stance_body_pose(s.body_pose, sw))
        th = throw_w.get((s.pid, f))
        ca = catch_w.get((s.pid, f))
        w = hold_w.get((s.pid, f), 0.0)
        if th is not None:                        # the passer around the release: the throw over the carry
            s = dataclasses.replace(s, body_pose=throw_body_pose(s.body_pose, th[0], th[1], args.throw_hand))
        elif ca is not None:                      # the receiver around the catch: the reach over the carry
            s = dataclasses.replace(s, body_pose=catch_body_pose(s.body_pose, ca[0], ca[1]))
        elif w > 0:
            s = dataclasses.replace(s, body_pose=carry_body_pose(s.body_pose, w))
        fp = fall_w.get((int(s.pid), f))
        if fp:                                    # the tackle: pitched to the turf, legs curled, the carrier's arms on the ball
            s = dataclasses.replace(s, body_pose=tackled_body_pose(s.body_pose, fp[0]),
                                    global_orient=fall_orient(s.global_orient, fp[0], direction=fp[1]))
        if s.body_pose is not bp_in:              # a rule posed it: label the limbs it changed (F10)
            s = tlm.mark_changed(s, bp_in, "rule")
        return s

    def body_batch(s, f, placed):
        """A posed state's (posed_state) splats from its placed (verts, joints) (placed_bodies)."""
        th = throw_w.get((s.pid, f))
        ca = catch_w.get((s.pid, f))
        w = hold_w.get((s.pid, f), 0.0)
        verts, joints = placed
        if casters is not None:                   # --shadows: what this body casts (posed mesh, ankles)
            casters.append((verts, faces, joints[[7, 8]]))
        if th is not None and f < throw_release and th[0] >= 0.5:
            hands_at[f] = ball_at_hand(joints, args.throw_hand)
        elif ca is not None and f >= catch_frame:
            hands_at[f] = ball_between_hands(joints, tlm.yaw_of(s.global_orient))
        elif th is None and ca is None and w >= 0.5:
            hands_at[f] = ball_between_hands(joints, tlm.yaw_of(s.global_orient))
        team = team_of.get(s.pid, "")
        if export is not None:
            export.setdefault(int(f), []).append([int(s.pid), team, np.round(np.asarray(joints[:22], float), 3).tolist()])
            export_src.setdefault(int(f), {})[int(s.pid)] = tlm.limb_sources(s, held=(int(s.pid), int(f)) in held_set)
            export_ids[int(s.pid)] = team
        wears_tex = team in team_tex
        if wears_tex:                             # the team's kit pooled from the film (05x)
            colour = team_tex[team]
        elif args.uniforms:
            colour = kit_colours.get(team, kit_colours[""])
        else:
            colour = TEAM_RGB.get(team, BODY_RGB)
        if args.pads:
            verts = hm.wear_pads(verts, pads)
        if args.helmets:
            shell = hm.HELMET_RGB.get(team, hm.DEFAULT_HELMET_RGB)
            verts, colour = hm.wear_helmet(verts, colour, head, shell)
            verts, colour = hm.wear_facemask(verts, colour, head, face, hm.FACEMASK_RGB.get(team, hm.DEFAULT_FACEMASK_RGB))
        if sil_verts is not None:                 # --export-silhouettes: the mesh as drawn, pads and helmet on
            if sil_verts and int(f) not in sil_verts:
                flush_silhouettes()               # the previous frame is complete
            sil_verts.setdefault(int(f), {})[int(s.pid)] = np.asarray(verts, np.float64)
            sil_teams[int(s.pid)] = team
        body = lit(tune(mesh_to_gaussians(verts, faces, colour=colour)))   # --linear, then --shade's key light
        if (args.uniforms or wears_tex) and s.pid in decal_of:
            decal, num_rgb = decal_of[s.pid]
            dec = lit(un.decal_gaussians(decal, verts, faces, num_rgb))
            if dec is not None:
                return merge([body, dec])
        return body

    # --export-silhouettes: body_batch holds each drawn body's final vertices per frame; when it moves on to
    # the next frame (and after the loop) the held frame's bodies are z-buffered in every camera solved on
    # it and written for the silhouette ruler (eval.silhouette, scripts/07o)
    sil_verts: dict | None = None
    sil_teams: dict = {}
    if args.export_silhouettes:
        if args.resume and not args.no_render:
            raise SystemExit("--export-silhouettes needs every frame posed: add --no-resume, or use --no-render")
        args.resume = False                       # nothing is rendered, so there is nothing to resume from
        from nfl_gsplat.eval import silhouette as _sil
        from nfl_gsplat.render.play_timeline import clip_offset as _clip_offset_s

        sil_verts = {}
        sil_export = _sil.SilhouetteExport(args.export_silhouettes)
        sil_off = {"sideline": 0, "endzone": int(_clip_offset_s(P))}

    def flush_silhouettes():
        """Each held frame's drawn bodies in every camera solved on it (endzone camera frame = frame + clip
        offset), written to the export and dropped."""
        for sf in sorted(sil_verts):
            meshes = {p_: (v_, faces) for p_, v_ in sil_verts.pop(sf).items()}
            for cam_name, trk in tracks.items():
                fc = sf + sil_off.get(cam_name, 0)
                if fc < 0 or fc >= len(trk.conf) or trk.conf[fc] <= 0:
                    continue
                intr_, pose_ = trk.at(fc)
                shape_ = (int(getattr(trk, "height", 1080)), int(getattr(trk, "width", 1920)))
                drawn_ = _sil.drawn_silhouettes(meshes, np.asarray(intr_.K(), float), np.asarray(pose_.R, float),
                                                np.asarray(pose_.t, float).ravel(), shape_)
                sil_export.write(cam_name, fc, sf, drawn_, shape_)

    ball = {}
    hold_w: dict = {}            # (pid, frame) -> carry-pose weight for the ball's holder
    throw_w: dict = {}           # (passer, frame) -> (phase, weight) of the throw around the release
    catch_w: dict = {}           # (receiver, frame) -> (phase, weight) of the reach and settle around the catch
    fall_w: dict = {}            # (carrier, frame) -> phase of his fall to the turf, ending on the down frame
    throw_release = None
    catch_frame = None
    if args.ball:
        from nfl_gsplat.render.ball import ball_mesh, load_ball
        from nfl_gsplat.render.carry import catch_schedule, holder_weights, load_ball_meta, load_holders, throw_schedule
        from nfl_gsplat.render.tackle import FALL_FRAMES, TACKLER_M, fall_orient, fall_schedule, tackled_body_pose, tacklers

        ball = load_ball(P)
        holders = load_holders(P)
        by_pid: dict = {}
        for hf, pid in holders.items():
            by_pid.setdefault(pid, set()).add(hf)
        drawn: dict = {}
        for tf, sts in tl.states.items():
            for s in sts:
                drawn.setdefault(s.pid, []).append(tf)
        for pid, held in by_pid.items():
            for hf, w in holder_weights(drawn.get(pid, []), held).items():
                hold_w[(pid, hf)] = w
        meta = load_ball_meta(P)
        if meta.get("release") is not None and meta.get("passer") is not None:
            throw_release = int(meta["release"])
            for tf, pw in throw_schedule(throw_release).items():
                throw_w[(int(meta["passer"]), tf)] = pw
        if meta.get("catch") is not None and meta.get("receiver") is not None:
            catch_frame = int(meta["catch"])
            for cf, pw in catch_schedule(catch_frame).items():
                catch_w[(int(meta["receiver"]), cf)] = pw
        if meta.get("down") is not None and meta.get("carrier") is not None:
            # the carrier goes to the ground over the frames ending on the down frame (render.tackle), along
            # the way he ran; the other-team bodies beside him on that frame fall onto him
            down_f, carrier_ = int(meta["down"]), int(meta["carrier"])
            last_drawn = max(drawn.get(carrier_, [down_f]))
            sched = fall_schedule(down_f, last=last_drawn)
            for ff, fp in sched.items():
                fall_w[(carrier_, ff)] = (fp, None)
            who = tacklers(tl.states.get(down_f, []), carrier_, team_of)
            for tp, direction in who.items():
                for ff, fp in sched.items():
                    fall_w[(int(tp), ff)] = (fp, direction)
            print(f"tackle: the carrier {carrier_} falls over {FALL_FRAMES} frames to the down frame {down_f}, lying to "
                  f"{last_drawn}; tacklers {sorted(who)} within {TACKLER_M} m fall onto him")
        print(f"ball: {len(ball)} frames from ball.json; hands on it for {len(by_pid)} holders on {len(hold_w)} body-frames; "
              f"the throw by {meta.get('passer')} ({args.throw_hand}) on {len(throw_w)} frames around {meta.get('release')}"
              if ball else "ball: no ball.json in the play dir")

    def frame_bodies(states, f):
        """Every body of frame f, in state order: one batched SMPL-X forward for the frame (placed_bodies), not one per body."""
        posed = [posed_state(s, f) for s in states]
        return [body_batch(s, f, vj) for s, vj in zip(posed, placed_bodies(posed, model, batch=args.body_batch))]

    def ball_batch(f):
        xyz, v = ball[f]
        if f in hands_at:
            xyz = hands_at[f]                     # in the holder's hands, wherever his arms are
        verts, bfaces, colours = ball_mesh(xyz, v)
        if casters is not None:
            casters.append((verts, bfaces, None))
        b = tune(mesh_to_gaussians(verts, bfaces, colour=colours))
        return col.batch_to_linear(b) if args.linear else b

    casters: list | None = None                   # --shadows: filled per frame by body_batch and ball_batch
    body_renderer = None
    shadow_kw: dict = {}
    if args.shadows:
        from nfl_gsplat.render import shadow as _shadow

        # the bodies' own pass: no static part, drawn over the shadowed field of pass 1
        body_renderer = fr.FrameRenderer(args.backend, device=args.device, rasterize_mode=args.rasterize_mode,
                                         eps2d=args.eps2d)
        if args.shadow_opacity is not None:
            shadow_kw["opacity"] = args.shadow_opacity
        if args.contact is not None:
            shadow_kw["contact"] = args.contact
        print(f"shadows: key light {tuple(round(x, 2) for x in shd.KEY_LIGHT)}, opacity "
              f"{shadow_kw.get('opacity', _shadow.OPACITY)}, contact {shadow_kw.get('contact', _shadow.CONTACT)}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    backdrop = {}                                     # the sky for a camera already drawn (a still camera)
    t0 = time.time()
    written = []
    for i, f in enumerate(frames):
        out = args.out_dir / f"frame_{f:05d}.png"
        if args.resume and out.exists():
            written.append(out)                      # a stalled or interrupted run resumes here
            continue
        states = tl.states.get(f, [])
        if args.no_render:
            frame_bodies(states, f)                       # fills the export and the holder's hands
            continue
        if args.shadows:
            casters = []
        dynamic = frame_bodies(states, f) + ([ball_batch(f)] if f in ball else [])
        if path is not None and f in path:
            R_v, t_v = look_at(*path[f])
        dist_v = None                             # a virtual camera is a pinhole
        if view_track is not None:
            K_v, R_v, t_v, dist_v = broadcast_view(f)
        with torch.no_grad():
            if args.sky:
                from nfl_gsplat.render import sky as _sky

                if dist_v is not None and (args.shadows or ground_tex is not None):
                    raise SystemExit("the broadcast camera has a lens (cameras.npz <cam>_lens or lens.json), and "
                                     "--shadows and --field-mode texture draw through a pinhole: drop them, or delete "
                                     "lens.json for pinhole cameras.")
                cam = tuple(np.asarray(m, float).tobytes() for m in (K_v, R_v, t_v)) + (dist_v,)
                if cam not in backdrop:
                    backdrop.clear()
                    sky_rgb = _sky.backdrop(np.asarray(K_v, float), np.asarray(R_v, float), np.asarray(t_v, float),
                                            args.width, args.height, dist=dist_v, **sky_kw)
                    backdrop[cam] = torch.from_numpy(col.srgb_to_linear(sky_rgb) if args.linear else sky_rgb).to(args.device)
                bg = backdrop[cam]
            else:
                bg = tuple(col.srgb_to_linear(np.array([0.06, 0.06, 0.08])).tolist()) if args.linear else (0.06, 0.06, 0.08)
            if ground_tex is not None:            # --field-mode texture: the field over the backdrop, cached by pose
                bg = torch.from_numpy(ground_tex.over(bg, K_v, R_v, t_v, args.width, args.height)).to(args.device)
            if args.shadows:
                # pass 1 the field over the backdrop, darkened by the shadows on the ground plane; pass 2 the
                # bodies and the ball over that (they stand above z = 0, so always in front of the field)
                ground = renderer.render([], K_v, R_v, t_v, args.width, args.height, background=bg)
                gs = _shadow.shadow_map([(v_, f_) for v_, f_, _a in casters],
                                        ankles=[a for _v, _f, a in casters if a is not None], **shadow_kw)
                ground = _shadow.shade_image(ground, gs, K_v, R_v, t_v)
                img = (body_renderer.render(dynamic, K_v, R_v, t_v, args.width, args.height, background=ground, dist=dist_v)
                       if any(b is not None and b.num_gaussians for b in dynamic) else ground)
            else:
                img = renderer.render(dynamic, K_v, R_v, t_v, args.width, args.height, background=bg, dist=dist_v)
        if args.linear:                              # blur the light, then encode once and round
            frame = img.clamp(0, 1).cpu().numpy().astype(np.float32)
            if args.post_blur > 0:
                import cv2

                frame = cv2.GaussianBlur(frame, (0, 0), args.post_blur)
            frame = col.to_uint8(col.linear_to_srgb(frame))
        else:
            frame = (255 * img.clamp(0, 1).cpu().numpy()).astype(np.uint8)
            if args.post_blur > 0:
                import cv2

                frame = cv2.GaussianBlur(frame, (0, 0), args.post_blur)
        imageio.imwrite(out, frame)
        written.append(out)
        if i % 20 == 0:
            _LOG.info("rendered %d/%d (%d bodies, %.2f s/frame)", i + 1, len(frames), len(states),
                      (time.time() - t0) / (i + 1))
    if export is not None:
        import json

        from nfl_gsplat.render.foot_lock import SMPLX_BODY_PARENTS

        los = None
        try:
            from nfl_gsplat.render.play_timeline import _los
            los = _los(P)
        except Exception:  # noqa: BLE001
            los = None
        ball_out = {}
        for bf in sorted(ball):
            xyz = hands_at.get(bf, ball[bf][0])
            ball_out[int(bf)] = np.round(np.asarray(xyz, float), 3).tolist()
        cams_out: dict = {}
        try:
            from nfl_gsplat.render.play_timeline import clip_offset as _clip_offset
            off = {"sideline": 0, "endzone": int(_clip_offset(P))}
            for cam_name, trk in tracks.items():
                cams_out[cam_name] = {}
                for f in frames:
                    fc = int(f) + off.get(cam_name, 0)
                    if fc < 0 or fc >= len(trk.conf) or trk.conf[fc] <= 0:
                        continue
                    intr_, pose_ = trk.at(fc)
                    K_ = np.asarray(intr_.K(), float)
                    cams_out[cam_name][str(int(f))] = {"K": [float(K_[0, 0]), float(K_[1, 1]), float(K_[0, 2]), float(K_[1, 2])],
                                                       "R": np.round(np.asarray(pose_.R, float), 6).ravel().tolist(),
                                                       "t": np.round(np.asarray(pose_.t, float), 4).ravel().tolist(),
                                                       "wh": [int(getattr(trk, "width", 1920)), int(getattr(trk, "height", 1080))]}
        except Exception as exc:  # noqa: BLE001
            print(f"cameras not exported: {exc}")
        doc = {"play": str(P.name), "fps": float(args.fps) / max(1, args.stride), "stride": int(args.stride),
               "frames": [int(f) for f in frames if int(f) in export], "cameras": cams_out,
               "parents": [int(v) for v in SMPLX_BODY_PARENTS[:22]],
               "teams": {str(k): v for k, v in export_ids.items()},
               # a stitched id's detector ids, so a ruler (eval.film_accuracy) can match it to their keypoints
               "members": {str(k): [int(k)] for k in export_ids},
               "names": {str(k): (f"{int(getattr(merged[k], 'jersey', 0))} {merged[k].player}".strip()
                                   if has_number(merged[k]) else str(merged[k].player))
                         for k in export_ids if k in merged and is_named(merged[k])},
               "los": los, "bodies": {str(k): v for k, v in export.items()},
               "sources": {str(k): {str(p): v for p, v in d.items()} for k, d in export_src.items()},
               "ball": {str(k): v for k, v in ball_out.items()}}
        # where each man LOOKS by the face keypoints (pose.head_yaw: the nose between the ears in a broadcast camera),
        # raw material for the first-person view -- the fitted shoulders are the torso, and the film showed the
        # quarterback's torso facing the sideline while his head turned downfield (2026-09-23). MEASURED and NOT
        # used by the viewer: on helmets 8-21 px tall the readings are wrong more often than the play-derived gaze
        # (see head_yaw's VERDICT); exported so a later head model can be scored against them
        try:
            import pandas as pd

            from nfl_gsplat.pose.head_yaw import head_headings
            from nfl_gsplat.render.play_timeline import clip_offset

            kdf_g = pd.read_parquet(P / "keypoints_2d.parquet")
            off_g = clip_offset(P)
            gaze: dict = {}
            for cam_g, shift_g in (("sideline", 0), ("endzone", off_g)):
                for pid_g, recs in head_headings(kdf_g, tracks_g, cam=cam_g, frame_shift=shift_g).items():
                    if pid_g not in export_ids:
                        continue
                    d = gaze.setdefault(str(pid_g), {})
                    for f_g, (h, c) in recs.items():
                        if str(f_g) not in d or c > d[str(f_g)][1]:
                            d[str(f_g)] = [round(float(h), 4), round(float(c), 3)]
            doc["gaze"] = gaze
            print(f"gaze exported for {len(gaze)} ids, {sum(len(v) for v in gaze.values())} (id, frame) readings")
        except Exception as exc:                                     # the export must never fail for the gaze
            print(f"gaze not exported: {exc}")
        # the first-person look (render.gaze): the drawn torso's facing plus a bounded head turn toward what the man
        # watches (the passer downfield then his receiver, the defence the ball, everyone off the line the ball in
        # flight); the viewer's first-person camera sits at ``eye`` and looks along ``look``. Needs ball.json's events.
        try:
            import json as _json

            from nfl_gsplat.render import gaze as _gaze

            ev = _json.loads((P / "ball.json").read_text())
            bodies_g = {int(f): {int(r[0]): np.asarray(r[2], float) for r in rows} for f, rows in export.items()}
            ball_g = {int(k): tuple(v) for k, v in ball_out.items()}
            los_x = float(los["x"]) if isinstance(los, dict) and "x" in los else None
            if los_x is None:
                raise ValueError("no line of scrimmage")
            look_g, eye_g = _gaze.look_table(bodies_g, ball_g, ev, los_x=los_x,
                                             teams={int(k): v for k, v in export_ids.items()})
            doc["look"] = {str(p): {str(f): [round(x, 4) for x in v] for f, v in d.items()} for p, d in look_g.items()}
            doc["eye"] = {str(p): {str(f): [round(x, 3) for x in v] for f, v in d.items()} for p, d in eye_g.items()}
            print(f"look exported for {len(look_g)} ids, {sum(len(v) for v in look_g.values())} (id, frame) entries")
        except Exception as exc:                                     # the export must never fail for the look
            print(f"look not exported: {exc}")
        args.export_joints.parent.mkdir(parents=True, exist_ok=True)
        args.export_joints.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
        n_bf = sum(len(d) for d in export_src.values())
        if n_bf:
            from collections import Counter

            legs = Counter(v["legs"] for d in export_src.values() for v in d.values())
            print("legs drawn from: " + ", ".join(f"{k} {100 * n / n_bf:.0f} %" for k, n in legs.most_common())
                  + f" of {n_bf} body-frames")
        print(f"exported joints: {sum(len(v) for v in export.values())} body-frames on {len(export)} frames, "
              f"{len(ball_out)} ball frames -> {args.export_joints}")
    if sil_verts is not None:
        flush_silhouettes()
        idx_path = sil_export.finish(teams=sil_teams, members={}, offsets=sil_off)
        n_sil = sum(len(v) for v in sil_export.index["frames"].values())
        print(f"exported silhouettes: {n_sil} camera frames -> {idx_path.parent}")
    if args.no_render:
        return
    if stale_views:
        print(f"camera: {stale_views} frames drew through the last solved {args.view_camera} frame before them "
              f"(their own was unsolved or past the clip)")
    mp4 = args.out_dir / "play.mp4"
    with imageio.get_writer(mp4, fps=args.fps / max(1, args.stride), codec="libx264",
                            quality=8, macro_block_size=None) as w:
        for p in written:
            w.append_data(imageio.imread(p))
    print(f"wrote {len(written)} frames and {mp4} ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
