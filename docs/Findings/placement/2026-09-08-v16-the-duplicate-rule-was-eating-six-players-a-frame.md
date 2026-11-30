---
type: findings
date: 2026-09-08
subject: placement
play: play 1 unless it says otherwise
---

# V16: the duplicate rule was eating six players a frame

Moved word for word. [Placement on the field](../placement.md) · [untouched original](../../Archive/findings-2026-09/placement.md)

## v16: the duplicate rule was eating six players a frame (2026-09-08)

Every render since v8 drew 16 bodies a frame and it passed as normal. An
audit of the path from boxes to states on v15's caches: the sideline has
21 boxes a frame, 20 ids after the exclusion rules, 32 ids with a ground
point; the timeline drew 16 and `dedupe_frames` had dropped 7511 states
(11.6 a frame); 47 sideline ids over 4056 id-frames were present and
undrawn. The rule treated any one-view state within its camera's
depth/across radii (4.0 m along the depth axis, 1.5 m across) of a kept
state as the other camera's copy -- built for play 2's endzone ghosts
strung along x -- and for a sideline-only id the depth axis is y, so the
linemen a metre apart along the line of scrimmage were "copies" of each
other. Now (timeline.dedupe_frames): a state whose id the SIDELINE
detected in that frame is never a duplicate (its boxes in one frame are
different people); an id the endzone alone sees that frame dedupes within
the endzone's depth/across radii of a kept state; an interpolated frame
within 0.9 m. Measured: 23 states a frame (p10 20, p90 25), 3396 dropped,
7 sideline id-frames undrawn, nearest-neighbour distance p5 0.47 m.
Render v16 = v15 + this rule (06:19, `diag/play_001_v16_hifi_720.mp4`,
strip `diag/p1_v15_v16_strip.jpg`): median 23 bodies a frame; the whole
offensive line is back at the snap (v15 drew four red bodies at 1.5 s, v16
the pack of eleven) and the 7 s frame shows a full formation. No visible
duplicates in the stills. v16 is the deliverable.

The states the new dedupe keeps that the sideline does not see in that
frame, per frame on v16: 1.1 interpolated (gap fills), 0.9 endzone-seen
PAIRED ids, 0.2 endzone-only ids the frustum test lets through. The paired
ones are one id: 68 = an endzone track of 510 frames (125-634) paired by
08i to a sideline fragment of 18 frames (606-642), drawn 474 frames from
the endzone alone -- a second copy of a player the sideline tracks under
other ids, metres away along x, past the dedupe radii. Id 40 the same
shape (endzone 125-634, sideline 398-526). `endzone_only_rule.
beyond_sideline_span` (in the timeline before the exclusion rules): an
id's frames beyond its sideline span by more than MAX_GAP_FRAMES (30) are
dropped where the sideline could see the spot, kept where it could not
(outside its image). Play 1: 1588 ground frames dropped, 22 bodies a
frame, dedupe drops 3396 -> 1841. v17 = v16 + this + the tilt prior (07:17,
`diag/play_001_v17_hifi_720.mp4`): 22 bodies a frame, tilt-clamped states
1158 -> 73, stills against v16 (`diag/p1_v16_v17_strip.jpg`) the same
formation without the endzone tails; no regression.
