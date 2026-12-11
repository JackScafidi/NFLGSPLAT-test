---
type: findings
date: 2026-09-10
subject: pipeline-and-versions
play: play 1 unless it says otherwise
---

# Open items on 10 September

Moved word for word from `STATE.md` on 2026-12-11, where it was the last section ([decision 0029](../../Decisions/0029-wiki-lookup.md)). [Pipeline runs and versions](../pipeline-and-versions.md) · "The v122 list above" is [STATE.md's play 1 at v122](../../STATE.md).

## Open items as listed on 2026-09-10 (word for word)

Kept from HANDOFF.md for its measurements. Several items are done or have
moved on since; the v122 list above is newer.


0. Twin tracks: DONE 2026-09-10 (scripts/08o, tracking.twins) -- see the
   entry below. Play 1 folded the left tackle (18 & 19) and the
   quarterback (16 & 22); 148 ids -> 146. Do NOT lower the 20-frame
   minimum to catch more: at 6 frames the rule folds ids 21 & 28 (0.02 m
   at the feet over 8 frames) and 14 & 32 (0.05 m over 6), and the footage
   shows 21 & 28 to be two Baltimore players one behind the other -- with
   few ankle frames the filled tracks agree by construction. The margin
   that makes the rule safe is many frames, not a tighter distance.
0b. Left/right label flips: the detector swaps a limb group's labels for
   one to four frames (play 1's motion man at 267, arms and legs at once).
   pose.keypoint_filter.fix_lr_flips catches those frames but swaps 3 % of
   all (player, group, frame) decisions and 13-24 % for the players who run
   at the camera, because the shoulders are only 16 px apart at the median
   -- the test runs at the noise level. MEASURED 2026-09-10 (05p --fix-lr,
   ids 9 and 12): the runner's arm speed p90 in the body frame fell 8.91 ->
   7.66 m/s and his reprojection p90 rose 16.5 -> 21.6 px (the fit stops
   following the flipped frames, so that ruler is biased against it); the
   lineman did not move at all; on the footage strips the arms are no
   better. Still off. Gate it on the pair's separation, or decide the flip
   in 3-D where the body's orientation is known.

1. Two-view coverage: 9-10 of 22 players a frame are paired; the rest
   stand on one camera's box point (0.5 m from a triangulated pelvis at
   the median) with a one-view pose (heading within 21 deg of the two-view
   fit at the p50, 3 % facing the wrong way). Measured 2026-09-08 (v22's
   tracks): of 30 sideline tracks of 30+ frames without a partner, 17 have
   no endzone track within 4 m and sit OUTSIDE the endzone image on 100 %
   of their frames (staff on the near sideline, excluded from the render
   anyway), 5 face another kit at their nearest endzone track, 4 are
   eligible but their partner is taken by a longer overlapping fragment, 2
   overlap no endzone track for 6 frames. The pairing is at its ceiling
   for what both cameras see; the ceiling is the endzone camera's 4-6 deg
   lens (frames 125-634 only, and it never holds the wide receivers) and
   the fragments. The regressed pose is a weak cue (18 % top-1); pair
   truth exists only on the helmet set.
2. Fragments: 73 sideline tracks for ~29 people; every stitching cue
   measured is a dead end (position, colour, betas, kit+number vetoes);
   the visible cost is small (one avatar swap at a track end within 30
   frames and 80 px on play 1) but each fragment is a separate identity.
3. Officials inside the field are not tracked as separate bodies (the
   detector/linker folds them in); boundary staff and the sideline
   official are excluded by position and stripes.
4. Compute hygiene: DONE 2026-09-11 with the user's go-ahead -- the 30
   superseded render_hifi_* directories and render_abs were deleted (play_001
   16 GB -> 765 MB); only render_hifi (v31) is kept, and every delivered
   version's 720p clip stays in C:\Users\sumedh\diag\play_001_vNN_hifi_720.mp4.
   appearance_v1/v2 (26 MB) were left. A render script that moves render_hifi
   aside before rendering should delete the old one once the new clip is sent.
   The 05d render is opt-in (RENDER_ABS=1).
5. Plumbing: 08c's --kicking-play is manual (the pipeline does not pass
   it); a kickoff/punt/field-goal play needs it or its specialists render
   unnamed.
6. Generalise across the ~160 downloaded play pairs (paint-solve dead zone
   35-55 deg handled by --vertical-deg 45; expect new failure classes) --
   NOT before play 1 is signed off (the standing directive).
