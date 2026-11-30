---
type: findings
date: 2026-09-09
subject: rulers
play: play 1 unless it says otherwise
---

# The footage as the ruler

Moved word for word. [Rulers (how results are measured)](../rulers.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

## The footage as the ruler (2026-09-09)

The user on v24: still jittery, arms all over the place, compare against
the All-22 footage. `scripts/05q_overlay_footage.py` projects the timeline's
bodies (the states 05k renders, placed the same way) through the sideline
camera onto the footage as skeletons, with the 2-D keypoints as dots;
`--player ID --start F --count N --step S` gives one body over consecutive
frames. `diag/overlay_v24/`. What it showed at once:

- Refit-placed bodies 1.5-3 m toward the camera on some frames (ids 2, 4:
  feet 50-76 px below the real ones): `place_from_refit` accepted a
  record's pelvis up to 3 m from the box point; MAX_REFIT_SHIFT_M is 1.0
  now (the box point sits 0.52 m from a right pelvis at the median).
  Median over all states: ankles 13 px above the box bottom, pelvis 0.24 m
  beyond it.
- A lineman in his stance (id 12, frames 130-151): the sideline keypoints
  do not move, the skeleton's torso and arms swing frame to frame. The
  fused refit reprojects into the sideline camera at p50 8.4 px, p90 15
  (arms p90 19) -- the triangulation's own level, 10 cm on a 140 px body
  -- and the 3-D fit follows every spike of it. The keypoints are the
  stable signal; fitting them directly in both cameras with the temporal
  term, instead of triangulate-then-refit, is the next step.
- The QB (id 5, frames 180-201, standing still in the shotgun): the
  keypoints sit on him, the skeleton's feet reach 40 px below his shoes --
  the two-view refit places him 0.2-0.5 m toward the camera, because the
  endzone track paired to him is Pacheco's (the pairing's ~1 m ambiguity
  between two backfield players), so both his triangulated pose and his
  placement mix two people. The one-view fit would put him on his own box
  point (unbiased against a right pelvis, 0.52 m at the median).

Two experiments, judged on the same rulers (sideline reprojection per
record, the merged cache's jitter, the boundary ruler, and the id 12 /
id 5 strips): `05p --two-view` (every two-camera player fitted straight
to both cameras' keypoints, 05f's records replaced; probe on ids 12 and 5:
sideline 8.1 px, endzone 8.5 -- the views disagree by that much through
the calibration, no fit hugs both) and `05p --one-view-only` (every body
from the sideline alone; the render camera sits on the sideline's side,
where the one-view depth error is foreshortened). Results:

- two-view direct fit (00:19-00:48): 23 players, only 1440 of 1976 frames
  under the 20 px gate (the two views disagree past it on a quarter of the
  frames), sideline 8.6 px / endzone 8.7 -- the same as 05f's chain; the
  id 12 strip is pixel-for-pixel the v24 one: the wobble is the two views'
  disagreement, and averaging the views cannot remove it. Not adopted.
- one-view only (00:48-01:18): 52 players, 5166 records, sideline
  reprojection p50 2.0 px, p90 4.8. The strips (`diag/overlay_oneview/`):
  the lineman's skeleton holds still on him, the QB stands on his own feet;
  a walking corner (id 2) still had his skeleton 60 px below his feet --
  the timeline placed him on the two-camera AVERAGE (1.9 m endzone offset
  on that pair) and refused the record's pelvis against it, and the fit
  itself let the reprojection drag the pelvis 0.38 m off the box point
  along the ray (place_weight 1). ADOPTED with two changes: the timeline
  places every id the sideline sees on the sideline's own point (100 % of
  records placed, median shift 0.38 -> ?), and place_weight 10 holds the
  pelvis on the box point (the run with it, 03:07-03:28: 5166 records at
  1.9 px p50 / 4.7 p90; the corner's skeleton now stands on his shoes,
  `diag/overlay_oneview2/player_2_f300.jpg`). Pipeline: ONE_VIEW=1
  (05p --one-view-only); the triangulation and 05f stay as the validation
  reference. The two-view depth is given up where the pair was right; the
  render camera on the sideline's side foreshortens that error.
- Even with the pelvis held, every skeleton's feet sat ~15 px below the
  shoes (the QB, the corner, the lineman alike). Measured: the detection
  box ends 16.7 px below the lower ankle keypoint at the median (138 px
  boxes); the ankle is 6 px above the sole, so 11 px is the detector's
  margin -- 0.078 of the box height -- and through the camera it is ~0.15
  m toward the lens for every body. `ground_positions` now takes the foot
  at bbox_y2 minus 0.078 of the box height (BOX_MARGIN_FRAC); the fit and
  the timeline share it. Run 3 (the fit on the corrected points, redone
  after a session death): 5166 records at 1.9 px; the corner's and the QB's
  skeletons now sit on their bodies with the feet on the shoes
  (`diag/overlay_oneview3/`). v25 (16:39, `diag/play_001_v25_hifi_720.mp4`,
  sent; strip against v24 `diag/p1_v24_v25_strip.jpg`): 24 bodies a frame,
  postures follow the footage, no arm arcs on the line. **v25 is the
  deliverable**; the pipeline reproduces it with ONE_VIEW=1 (default).

**The runner toward the camera** (2026-09-09 evening, strips on v25's
cache, `diag/overlay_v25b/player_9_f260.jpg`): id 9 running toward the
sideline camera gets a collapsed skeleton from frame 266, legs splayed at
the lens, while the keypoints on him look like a runner. One view cannot
tell short, foreshortened legs from legs pointed at the camera, and
nothing forbade the impossible angles. `pose.pose_bounds`: per-component
body_pose bounds at the 2nd/98th percentile of the two-camera refit
records (2963, 24 players); the one-view records sat outside them on 54 %
of components. As a soft prior (`bounds_weight`): weight 1 does not fix
the runner (the reprojection still wins), weight 10 neither: the legs
still splay (`diag/overlay_bounds_w10/`) -- the two-camera records the
bounds come from allow a hip abduction of 1.0 rad themselves (their own
noise), so the range forbids nothing that matters. Not adopted. The
principled fix is the second camera: the endzone sees motion along y
across its image, exactly where the sideline is blind; at a LOW weight it
would act only where the sideline's constraint is null. Measured (probes
on ids 9 and 12, strips in `diag/overlay_anat/`, `diag/overlay_ez0.3/`):
- anatomical joint limits (hips, knees, ankles, elbows; weight 10): the
  runner straighter for two frames, legs still out from frame 275.
  Insufficient alone.
- the endzone at weight 0.3 in the two-view fit: the runner's legs are
  UNDER him on every frame, the arms a little wide; the lineman holds
  still with legs and torso on the keypoints, but his head is drawn as a
  spike up and back -- the endzone's head keypoint (the back of a helmet)
  pulled it. Only 95 of 194 frames passed the combined 20 px gate (the
  endzone's residuals are 17 px by design at that weight). Two changes:
  the gate is the sideline's reprojection alone, and the second camera
  does not vote on the neck and head. Re-probe: PENDING.

**The keypoints themselves jump.** Sideline wrists (confident ones):
frame-to-frame motion p50 1.6 px, p90 7.5, p99 44 px, max 94 -- a
left/right swap or a miss for one frame -- and 30 % of wrists sit under
0.5 confidence (hips and knees never do). Every fit that follows the
keypoints throws the arm there and back. `pose.keypoint_filter.
reject_outliers`: a confident point further than 18 px from the median of
its neighbours' pairwise midpoints (constant motion of any speed sits on
every midpoint; a one-frame spike does not) gets confidence 0 -- the fit
ignores it and the prior holds the joint. Play 1: 1.4 % of confident
keypoints rejected (wrists 3.3 %), wrist p99 44 -> 17 px, max 94 -> 37.
Applied in 05p (both passes) and 05n.
