---
type: findings
date: 2026-09-09
subject: cameras-and-sync
play: play 1 unless it says otherwise
---

# v26 and v27 on the corrected endzone camera

Moved word for word. [Cameras and clip sync](../cameras-and-sync.md) · part 2 of 2 of one long entry · [before](2026-09-09-the-endzone-camera-was-never-on-its-paint-the-clips-are-15.md) · [untouched original](../../Archive/findings-2026-09/cameras-and-sync.md)

**v26 sent (2026-09-09 20:20)** with the runner strip: the first version with
the runner's legs under him (frames 260-269); 272-281 and 245-257 still
flail. Two-view: 20 players, 1314 records, sideline 7.1 px / endzone 4.8 px;
1221/1546 frames anchored on the triangulated ankles. Probes on the runner
after v26, each judged on the strips against v26's (`diag/overlay_probe_*`):

- Keypoint filter judging by the nearest pair (kept the runner's ankles):
  WORSE -- the detector's left/right labels flip for 2-4 frames on 11 % of
  his frames (arms; legs 8 %) and the window-3 median had been catching
  those. Reverted.
- A refit from the rigid start when the warm-started frame is worse than
  10 px: WORSE -- lower rms with wider legs on one-view frames; the warm
  start is the regulariser the depth ambiguity needs. Off (RESTART_PX inf).
- Anatomical joint-range prior at weight 10 in the two-view fit: WORSE --
  83/222 two-view frames accepted, sideline 24.6 px.
- A flip-aware left/right rule (`keypoint_filter.fix_lr_flips`, 05p
  --fix-lr): swaps a limb group's labels where the swapped ones continue
  the last two frames' prediction and the given ones contradict it; finds
  826 flips on play 1 (the runner 111/441 frames). Probe running.

Also measured: only ~9 of 22 players carry an endzone partner per frame.
15 endzone tracks sit 14-15 m from every sideline track (the bench); 21
endzone tracks clash on kit with every candidate within 2.5 m (BAL #0's
270-frame endzone track has no white sideline track within 2.5 m: the
sideline does not track him there); the rest are fragments. Pairing v27:
numbers outrank a kit clash, a same-person continuation shares the span,
median 2 m / lateral 1.2 m gates on ankle ground points -> 37 pairs, the
worst at 1.33 m but one.

**Later the same evening (v27 running, GPU paused at the user's request at
21:28 with the v27 render at 154/324 frames -- resumable):**

- The side-agnostic left/right residual (Mono2DConfig.lr_symmetric, 05p
  --lr-symmetric): no help on the runner (probe v27sym). His bad frames
  258-270 have bad sideline keypoints (another player covers him; the fit
  cannot reach them, 10-35 px), not flips. Off.
- The 9-frame pose smoothing was a moving MEAN of axis-angle vectors: it
  smeared the runner's legs (limb reprojection 19 -> 25 px p50, 44 p90; a
  leg swung out where the stride turned) while halving a lineman's jitter
  (limb speed in the body frame 1.24 -> 0.50 m/s). Now a moving MEDIAN,
  window 7: the runner as the fit put him (19 px), the lineman 0.66 m/s.
  Ruler: `scratchpad/smooth_ruler.py`.
- The remaining 19 px on the runner: the fit used the regressor's betas
  (~1.72 m) and the timeline rendered the roster build (1.85 m default for
  an unnamed id) -- every rendered body sat ~20 px above its own
  keypoints (`diag/runner_f242_labelled.jpg`). 05p fits with the roster
  build now (render.roster_shape.roster_builds; --no-roster-betas to
  compare). Probe v27roster measures it.
- The pipeline's refit_mono runs the two-view fit by default
  (ENDZONE_WEIGHT=1.0; ONE_VIEW=1 for the v25 mode).

- **The fit put the ankle joint on the turf; the render puts the sole on it.**
  SMPL-X's ankle joint sits 0.08 m above the sole (a pointed toe 0.19 m),
  so every fitted body stood through the turf and the render lifted it
  6-15 px above its own keypoints (`diag/runner_f242_labelled.jpg`: the
  whole skeleton shifted up, the pose identical to the record). The roster
  build was not it (probe v27roster: 20.6 px). `fit_mono2d.sole_height`
  (ankles - 0.08, feet - 0.02) is the ground term and the rigid start's
  placement now: the runner's skeleton sits on him (probe v27sole), the
  lineman's limbs 4.7 -> 2.3 px. The ankle-ray ground anchor (ankle at
  0.08) and the ground term agree at last.
- The pose median holds only where a component turns less than 0.5 rad in
  the window; a fast limb stays raw (runner limbs 17.1 -> 14.7 px).
- A tighter one-view gate (8 px rms, --one-view-px-max): no help -- the
  runner's occluded frames (258-270) pass an all-joint rms gate while their
  arms alone sit 10-35 px off. Gate stays 20.
- **v28 poses (CPU, 22:59-23:24):** two-view 21 players, 1813/1859 frames,
  sideline 5.9 px / endzone 3.9 px (v27: 6.5 / 4.6); one-view 3097 frames at
  2.7 px (3.2). Strips `diag/overlay_v28/`: the lineman (12) and a walking
  BAL player (2) sit on their keypoints to the pixel; the runner (9) is on
  his body except 258-270 (occluded, arms follow bad keypoints). The render
  waits for the GPU (`p1_v28_render.sh`).
- **The runner's 258-270 were the two-view EDGE, not the occlusion.** The
  one-view pass cross-faded its fit toward the bordering two-view record over
  12 frames -- body pose included (w = 1 - d/13) -- and pulled the pose
  toward that record at ten times the usual init weight. A sprinter got a
  stride phase from 0.2 s later: f260 wrists 73 / 59 px off while the fit
  itself sat at 3 px; every probe of the evening (filter, restart, joint
  limits, flip rules, gates, per-joint rejection) looked at those frames and
  could not move them. The edge now carries its HEADING and placement only
  (blend_params(pose=False), EDGE_BLEND_POSE): f260 arms 40 -> 8.5 px, 264
  38 -> 14, 266 36 -> 19 (probe v28edge; the rest is the occlusion, arms
  filtered out and held by the temporal term). Per-joint rejection
  (--joint-reject-px) stays off: no effect there.
- **v28b poses done (01:46):** two-view 21 players, 1813/1859 frames,
  sideline 5.9 px / endzone 3.9 px; one-view 3097 frames at 2.6 px. Strips
  in `diag/overlay_v28/`. `poses_refit.json` is v28b (v28a kept as
  `poses_refit_v28a.json`, v27 as `poses_refit_v27.json`). The hi-fi render
  is the only thing left and needs the GPU: `bash scratchpad/p1_v28_render.sh`
  (~50 min), then send `diag/play_001_v28_hifi_720.mp4` and the runner strip.

- Prepared, CPU only: `scratchpad/p1_v28_poses.sh` (the full 05p with the
  roster build and the sole on the turf, teams, strips) and
  `p1_v28_render.sh` (the GPU render, on request).

Open after this: the one-view anchor from the ankle ray (ruler above);
the pairing's ground points from ankles (its 2 m gate feels the 0.8 m
box bias; ids 14, 25, 73, 78 still 2.5-3 m mis-paired at lag -15); 08c
named 28 ids after the re-pair (check against the previous run); frames
past 510 (the play over, 8-45 pairs) stay poor on every ruler.
