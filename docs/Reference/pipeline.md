---
type: reference
source: docs/HANDOFF.md (moved verbatim 2026-11-24)
---

# The pipeline (All-22, two views)

> Moved word for word from HANDOFF.md, dated 2026-09. Stage order and what each script does. Paths name the previous developer's machine until the settings layer replaces them.

## The pipeline (All-22, two views) — stage order matters

```
paint     scripts/08_reconstruct_all22.py     sideline cameras per frame from the yard-line grid,
                                              lens/distance from player box heights. Candidates are
                                              then judged by THREE independent tests before any
                                              endzone solve (each has caught a camera the other two
                                              passed): paint rulers (hash rows 3.124 m, numeral rows
                                              12.50 m; agree within 10%, scale 0.80-1.25), player
                                              height (1.55-2.15 m; catches the wrong lens branch),
                                              grid-on-paint (calibration.grid_fit: projected 5-yd
                                              lines within 25 px of the detected ones; a skewed
                                              camera reads 149 px, a right one 10). Endzone
                                              reconciliation cannot veto a wrong sideline. Player
                                              cost is a loose 0.75 pre-filter.
refine    scripts/08e_refine_cameras.py       every frame's camera onto the painted yard lines
                                              (calibration.refine_paint: rotation + focal per frame,
                                              centre fixed, deltas smoothed along the track); play 1
                                              grid 9.5 -> 4.0 px, jitter p95 0.10 deg
                                              --lens (off by default): first measures the lens's
                                              radial distortion from the paint, refines on undistorted
                                              paint, writes lens.json (calibration.lens_fit);
                                              --lens-zoom also fits how it changes with zoom
shift     scripts/08d_field_offset.py --no-rows --apply
                                              reads the painted NUMERALS through the camera and
                                              votes the 5-yard shift -> cameras in the rule-book
                                              frame (both views). Validated by the play description
                                              in the clip filename (--los-yards). Also prints two
                                              cross-field rulers (hash rows, numeral rows).
endzone   scripts/08 --sideline-from <play>   endzone camera from the players (from_players):
                                              mount grid (now absolute), lens from boxes, rotation
                                              per frame; the mirrored mount is solved too and the
                                              NUMERALS decide which end the camera is behind.
export    scripts/08b_export_play_dir.py      cameras.npz for every frame + YOLO on every frame,
                                              feet fused across views, linked on the turf
                                              (tracking.link3d) -> tracks.parquet, track_id == player
check     scripts/08d --los-yards N           rulers + line of scrimmage, nothing applied. The
                                              pipeline FAILS the play here on DISAGREE (rulers) or
                                              MISMATCH (formation vs the description's yard line).
pose      scripts/05c_pose_play.py x2         SMPLest-X per view (endzone with --match-frames)
identity  scripts/08c_identity_all22.py       OCR votes per player (both views), roster (nflverse)
fuse      scripts/05e_fuse_views.py           joints both views agree on, placed at the compromise
refit     scripts/05f_refit_fused.py          SMPL-X params refit to the fused joints (FK forward)
refit_mono scripts/05p_refit_mono.py         one-view bodies (no fused record) refit to the sideline's
                                              2-D keypoints, feet on the turf (pose.fit_mono2d); merged
                                              into poses_refit.json, the 05f cache kept as _fused.json
field     scripts/05l_field_from_footage.py   every 4th calibrated frame of each camera warped onto
                                              the ground plane, person boxes and a shadow footprint
                                              round each foot (1.5 m disc + lobes measured from the
                                              play) masked, per-texel shortest half (players and
                                              shadows move out), holes where someone stood all play
                                              filled from the turf around them with the paint redrawn,
                                              procedural field colour-matched where the cameras never
                                              looked -> <play>/field_texture.npz (prints the shadow
                                              azimuths for the key light; --gain-compensate evens the
                                              two cameras, --prefilter anti-aliases near the camera)
                                              and a PNG in diag: LOOK -- the footage's goal line,
                                              numerals and end zone must sit on the drawn ones (this
                                              caught play 2's 80-yard frame error)
hifi      scripts/05k_render_hifi.py          THE DELIVERABLE: render.timeline gives every detected
                                              player a body every frame (fused / single-view / median
                                              stance, SLERP between posed frames, tilt clamped 35 deg,
                                              view-aware de-duplication: a one-view id within 4 m
                                              along its camera's depth axis of a two-view id is the
                                              same man); sparse GPU splatter at 1920x1080 (--backend torch,
                                              splat_torch, default; --backend gsplat needs a prebuilt gsplat
                                              wheel, see compositing/render_gsplat.py; --rasterize-mode classic
                                              | antialiased, --eps2d 0.3), --resume, mp4 out. Pipeline flags:
                                              --field-texture (the footage field), --helmets (team
                                              shell on the head), --follow --eye-offset 2 -26 10
                                              --fov 50 (dolly on the smoothed centroid, ~16 s/frame
                                              before the culled splatter of Dec 16, which drew
                                              the field 15-30x faster on CPU: re-time on the PC;
                                              the 34 m camera is 10 s, a 20 m one 50 s); --uniforms
                                              (synthetic kit by region, THE look); --pads (shoulders
                                              out) judged on a frame: negligible at 150 px, off.
                                              --profile NAME takes a named look from
                                              configs/render_profiles.yaml (flags still win);
                                              --view-camera endzone reads the endzone pose at
                                              timeline frame + clip_offset.json; frames
                                              outside that clip are left out (count printed);
                                              --sky-turf-match ("sky consistency", with --sky: backdrop turf = the
                                              field texture's edge colour, integer pixel centres), off by default.
                                              A frame's bodies go through ONE batched SMPL-X forward
                                              (play_timeline.placed_bodies, --body-batch 64), not one
                                              per body; --body-batch 1 is the old path bit for bit, a
                                              batch differs only by float32 rounding (< 1 um)
render    scripts/05d_render_play.py          preview, world mode: bodies at the fused placement in the
                                              colours sampled from the footage (median); CPU preview
                                              splatter; --ply-dir writes scene PLYs for 05h (gsplat)
```
`bash scripts/pipeline_play.sh <play-dir> <side.mp4> <end.mp4> <los-yards> [--fresh] [--from-paint]`
runs all of it, resumable: each stage leaves `.done_<stage>`, and a stage that runs
again (its marker deleted, or older than an earlier stage's) clears the markers of
every stage after it, so they run again too. A stage's whole output, warnings and
tracebacks included, is appended to `<play-dir>/logs/<stage>.log`; the console shows
the filtered lines. Two environments: `C:\venvs\nflgsplat` (py3.14,
numpy 2; calibration, tracking, identity) and `C:\venvs\smplx312` (py3.12,
numpy 1; pose, fuse, refit, render). **Pickles written under numpy 2 do not load
under numpy 1** — the pose caches (`poses_*.json` are pickles) must be written
in smplx312. `08c --cpu` still opens a CUDA context: treat 08, 08c, 08d and
05c as GPU stages.
