---
type: concept
kind: stage
status: working
updated: 2026-12-16
---

# Cameras

Both cameras' position, orientation and lens on every frame, and the time offset between the two clips. Every 3D position goes through them.

**Pipeline stage** · status: **working**

## Today

- The sideline camera is solved from the painted yard lines, then refined frame by frame.
- The endzone camera is solved on its own paint (`scripts/08l`).
- The endzone clip is offset from the sideline clip (play 1: -15 frames), measured from moving players (`scripts/05o`).
- `05o` also writes a sub-frame offset (`offset_frames`) with a 90% interval; nothing uses it unless asked (`05n --fractional-offset`). Not yet measured on a real play.
- Cameras are pinhole unless `08e --lens` measures the lens's radial distortion from the painted yard lines (plumb lines; off by default, not yet measured on footage). The lens is stored per clip, following each frame's zoom, in `cameras.npz` and `lens.json`, and every projection path reads it (`utils/lens.py`).
- The joint solve keeps the camera at least 1 m above the field, so a mirrored hash labeling can't fit a camera under the turf ([0015](../Decisions/0015-camera-above-the-field.md)).
- Each frame's camera is still solved on its own, so a still foot jitters with the per-frame noise. An opt-in smoother (`ptz_path.smooth_track`) fits each camera's whole path as one smooth pan, tilt and zoom on one tripod centre. Run it with `python scripts/08zb_smooth_cameras.py --play-dir <play-dir>` (prints the measurement; `--apply` writes, keeping `cameras_before_smooth.npz`), or `SMOOTH_CAMERAS=1` in the pipeline. It writes only if, for both cameras, the smoother predicts held-out frames better than reading between their neighbours (every 4th solved frame left out in turn) and the median ground slide stays under 3 px. On synthetic footage, which follows the smoother's own model and so is a best case, it cut ground-point jitter 8.6 to 0.5 px/frame² and the slide against the truth 3.5 to 1.4 px; not yet measured on a real play.
- The endzone camera is solved with the clips paired at lag 0, and `05o` measures the offset through it. An opt-in joint solve (`joint_sync.solve_joint`) re-solves both cameras' smooth paths and the sub-frame offset together from the same players' ankles seen in both views. Run it with `python scripts/08zc_joint_cameras.py --play-dir <play-dir>` (prints the measurement; `--apply` writes, keeping `cameras_before_joint.npz` and rewriting `clip_offset.json`'s `offset_frames`), or `JOINT_CAMERAS=1` in the pipeline, after `05o`. A fifth of the players are left out of the solve, and it writes only if their transfer error drops with the new cameras and offset, the offset's 95% interval is under half a frame and each camera's median ground slide stays under 3 px. On a synthetic 90-frame play, which follows the solve's own model and so is a best case, it found an offset of -3.4 frames to 0.01 frame; not yet measured on a real play.

## Where in the code

- `nfl_gsplat/calibration/`: `from_paint.py`, `endzone_paint.py`, `joint_solve.py`, `cameras_io.py`, `ptz_path.py`, `joint_sync.py`, `lens_fit.py`
- `nfl_gsplat/utils/lens.py`: the lens model
- `scripts/08_reconstruct_all22.py`, `08e_refine_cameras.py`, `08d_field_offset.py`, `08l_endzone_paint.py`, `08zb_smooth_cameras.py`, `08zc_joint_cameras.py`
- `nfl_gsplat/pose/clip_offset.py`: the clip offset

## Notes

- **Findings:** [Cameras and clip sync](../Findings/cameras-and-sync.md), [Rulers](../Findings/rulers.md)
- **Decisions:** [0009: Don't refine per-frame cameras to the yard lines alone](../Decisions/0009-no-per-frame-camera-refine-to-yard-lines-alone.md), [0010: Don't refine the endzone camera to its own paint](../Decisions/0010-endzone-camera-not-refined-to-its-paint.md), [0011: Don't set the endzone pitch from the ankle ruler alone](../Decisions/0011-endzone-pitch-not-from-ankle-ruler.md), [0012: Don't seed the joint solve with another play's mount](../Decisions/0012-no-seeding-joint-solve-from-another-play.md), [0013: Bound the paint reader's implied lens](../Decisions/0013-bound-implied-lens-in-paint-labelling.md), [0015: The joint solve keeps the camera above the field](../Decisions/0015-camera-above-the-field.md)
- **Journal:** [2026-11-24: CI and the joint solve](../Journal/2026-11-24-ci-and-joint-solve.md)
- **Related:** [Tracking](tracking.md), [Placement](placement.md), [Reprojection error](reprojection-error.md)

## Next

Measure the cameras on real footage on this PC, once play 1's inputs are here. See the [Foundations plan](https://claude.ai/artifact/K7SoiabWPzAFs2HgP2Ekpz).
