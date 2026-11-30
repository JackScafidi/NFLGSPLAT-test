---
type: findings
date: 2026-09-16
subject: motion
play: play 1 unless it says otherwise
---

# v51, the orphan rule: id 40 and the four live hops

Moved word for word. [Motion and smoothness](../motion.md) · part 23 of 32 of one long entry · [before](2026-09-16-geodesic-residual-no-effect-v47-affirmed-live-hops-on-the.md) · [after](../placement/2026-09-16-placement-alone-smoother-lowest-ankle-and-gap-bridge-a-bs.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**07l v51 = v50 + the orphan rule (18:55).** Live steps > 0.25: 7 -> 5 (203's two gone), every other
ruler identical to v50 (root jitter live p90 0.0119, census 1.50 / 2.51, hinges 0/0, joints p90 0.0326,
p99 0.069). With the hop ruler: hops full 38, LIVE 4 -- id 37 0.27 m (+0.21 over its neighbours) @376,
166 0.25 (+0.18) @300 (the snap), 74 0.23 (+0.17) @419, 17 0.18 (+0.15) @414; id 40's strides are
not among them. Those four frames are the next strips.

Id 40 on the footage, three windows (19:00). Sideline 377-384 (no sideline detection either): the
drawn body stands ~1 m along the field from the real man in every frame. Sideline 395-400: at 395-396
still off him; from 398 the sideline sees him and the body sits on him. ENDZONE 386-393 (where he IS
detected): the green keypoints are on the man and the drawn body is offset ~40 px up-left of them --
further along the endzone's depth and a little across -- so the endzone-only placement does not even
land on the endzone's own keypoints. The ~1 m is made somewhere between the endzone foot point and the
drawn body: the refit placement (place_from_refit, 1 m reach), the run smoother (smooth_xy over a run
that mixes endzone-only and sideline frames), or the foot point itself (a running man's lifted foot).
Measuring per frame at the timeline (both cameras' lower joints, default vs no refit placement).

Result (19:00, scratch probe_id_timeline_reproj): id 40's lower joints reproject 86-112 px off the
ENDZONE keypoints on every frame 374-400, endzone-only and two-view frames alike, and turning the
refit placement off changes nothing (identical to the pixel) -- the offset is in the ground point
itself or the run smoother, not the refit. Isolating placement from the legs' pose next: the drawn
pelvis against the keypoints' hip centre, per camera (scratch probe_pelvis_offset, ids 40 / 37 / 74 / 17).

The four live hops on the footage (05q strips, 19:00): 37 at 372-379 -- a lineman in the pile, the
sideline keypoints steady on him while the drawn body sits 30-40 px off and drifts, the hop at 376
is the drawing moving, not the man (a two-camera id: 41 both / 44 sideline / 36 endzone frames).
74 at 415-422 -- drawn ~60 px left of the pile with no sideline keypoints until 421, then still
60 px off them: an endzone-only stretch handed to the sideline with its offset. 166 at 297-304 -- the
snap, a lineman firing off with the sideline keypoints gone; the body shifts a little. 17 at 410-417
-- keypoints on him to 413, then none; the crop jump at 415 is 05q switching from the box to the
projection for its crop centre, the body moves 0.18 m. All four are placement offsets of 0.2-0.3 m
at camera-source transitions in the line or the pile: the hop population is now four frames of 3600
on the live play, none over 0.3 m. The thread worth pulling is the OFFSET: bodies drawn 30-60 px
off their own sideline keypoints on frames that have them, next to unseen stretches (37, 74). A
population probe is running: sideline-seen body-frames' lower-joint px at the timeline placement,
binned by distance to the id's nearest unseen frame.

Result (19:05, scratch probe_seen_offset; 3185 sideline-seen body-frames on the live play, lower
joints px at the timeline's placement):

    distance to the id's nearest unseen frame    n     p50    p90
    0-2 frames                                  216    10.1   22.7
    3-6                                         231     8.7   14.8
    7-15                                        285     7.9   12.8
    16+                                        1342     6.3   14.1
    the id is never unseen on the play         1111     4.6    8.5

The two frames beside an unseen stretch are twice as far off their own keypoints as a frame of a
body every camera always saw, and the error decays with distance: something carries the unseen
frames' offset into the seen ones. Suspects, in order: the run smoother (timeline.smooth_xy, window
9, averaging seen with unseen points), the gap fill, the ankle anchor window (15). A/B running with
the smoother replaced by the identity (bins, root jitter, hops, census).
