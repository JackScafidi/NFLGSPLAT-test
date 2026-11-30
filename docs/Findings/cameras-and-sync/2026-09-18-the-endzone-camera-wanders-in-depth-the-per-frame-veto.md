---
type: findings
date: 2026-09-18
subject: cameras-and-sync
play: play 1 unless it says otherwise
---

# The endzone camera wanders in depth; the per-frame veto rejected

Moved word for word. [Cameras and clip sync](../cameras-and-sync.md) · part 3 of 8 of one long entry · [before](../ball-and-play-events/2026-09-18-v72-v73-and-the-ball-read-off-the-film.md) · [after](../identity-and-teams/2026-09-18-v74-v75-and-the-quarterbacks-endzone-rows-named-on-the-film.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**The endzone camera wanders in depth during the play (19:00 machine clock; scratchpad/probe_mispair_dist.py).** For
every (frame, id) with rows in both cameras, the sideline's ankle-ground point against the endzone's: pre-snap
d p50 0.40 m (|dx| 0.23, |dy| 0.23); the play p50 0.98 m, |dx| p50 0.81, |dy| p50 0.32, and the x offset is a
COMMON-MODE bias that walks with time: dx (endzone minus sideline) -0.6 m at the snap, -1.1 m over 435-515, +0.2 at
515-545, +1.4 at 545-575, +0.9 to the end -- the same for the slow bodies (< 1.2 m/s) as for the fast ones in every
bin, so it is not a time offset (a time error gives a still body no offset; the whole-play slope of dx on velocity
is confounded by the bins) but the endzone camera's pose: its depth axis is the field's x, and while it pans the
paint solve walks along its tilt-zoom valley by up to 1.4 m (conf 1.0 throughout, as with the sideline's tail).
The sideline's x is trusted (the sideline blend puts every avatar on its player to a few px), and the loader lets the
sideline's point override on two-view frames, so the damage is confined to the endzone-only bodies (placed up to
1.4 m off in x on those frames), the endzone ankle ruler used above to rank "mispairs" (contaminated in dv), and
whatever the two-view refit's pelvis inherits. The y disagreements are smaller and id-specific: 211 (+0.91 m over
523-607), 40 (-0.87), 11 (+0.71), 37 (+0.68), 81 (+0.57), 76 (+0.53) -- each either a mispaired endzone row or the
sideline's blind-axis error, which only the film can say; 05q overlays of the pocket frames (diag/pocket/) are
running to adjudicate before any veto is written. A per-frame common-mode x correction of the endzone ground
points from the two-view bodies (the players as the ruler, as for the sideline's lens) is the candidate fix for the
endzone-only placements.

**The pocket on the film (19:05 machine clock; diag/pocket/, 05q overlays on both cameras at 480-600).** Through
the endzone camera the fitted skeletons sit on their players in the pocket through the throw; at 540 two red
skeletons stand around Mahomes: 79 (his id after 511) half a body-width to his left and 170 on him. The per-id
offsets say why: 170's endzone rows are another man's (endzone minus sideline +2 to +3 m in x over 520-568, far
beyond the frame's common mode of +0.2 to +1.4), and 79 has NO endzone rows after the throw at all, so his y is
the sideline's blind axis with nothing to correct it. The receiver's endzone skeleton is on number 83 at
500-580, and the v73 endzone catch sheet (diag/catch/ez_catch_v73.png) has the avatar on him by 562. The
SkyCam is in the endzone footage (the black cable camera between the pocket and the receiver): the "dark ball
with spikes" noted on the v72 endzone blend was it, not the render's ball.

**Per-frame endzone-row veto (pair_rule.mispaired_frames, MISPAIR_FRAME_M 1.0; under A/B, not yet adopted).** For
each (frame, id) in both cameras the endzone-minus-sideline vector less the frame's median over its pairs (the
camera's wander) is the row's own disagreement; over 1.0 m the endzone row is dropped for that frame and the
refit's pelvis is not used there (place_from_refit skip). Tests in test_pair_rule. A/B (scratchpad/
probe_mispair_frames_ab.py: None / 1.0 / 0.7 on the play-window motion rulers and the ankle rulers through both
cameras) is running; v74 (the tacklers' fall) loaded the loader with the veto on by default -- if the A/B rejects
it, the constant goes to None and v75 re-renders.

**Per-frame veto: MEASURED AND REJECTED (19:20 machine clock).** A/B on the play window 395-607, three loads of the
loader (scratchpad/probe_mispair_frames_ab.py): off -> endzone ankle ruler du p50 35.3 / p90 104.2 px, sideline
1.7 / 9.4, steps 5, hops 0, census 1.254; MISPAIR_FRAME_M 1.0 -> endzone 35.4 / 102.1 (unmoved), steps 15, census
1.277. Vetoing frame by frame flips a body between its two-view and its sideline-only placement and every flip is
a step along the sideline's depth. The thirteenth correction that lost to what it corrected (memory). The constant
is None (opt-in), the code and tests stay. NOTE on the ruler: the endzone ankle ruler keyed on the TIMELINE frame
(the keypoints table's endzone rows already sit on the timeline clock) reads 35 px at p50 -- about half a body-width
across, what the endzone blend shows -- where the earlier probe (keyed 15 frames off) read 6.7 px; the earlier
number was the wrong ruler. v74 (rendering) loaded the loader with the veto ON; v75 is queued behind it with the
veto off and is the candidate for current best; v74 serves only the tacklers' review.

**The quarterback after the throw has no endzone rows (scratchpad/probe_qb_endzone.py).** 80's endzone track ends at
496; 79 (511-657) has none. The nearest endzone-only KC id to 79 after 512 is 164 (0.85-2.7 m, consistent with
the camera's wander), but 164's own track stands on the CENTRE's spot pre-snap (x -23.6..-22.8, y 0 over 220-360),
is absent 380-500, and reappears in the pocket at 520 -- an endzone track that switched men. 08z --frames LO HI
exists now to fold such a stretch alone; not applied: the film has not named 164's post-520 rows as Mahomes and
the QB's half-body-width y error after the throw is a secondary figure once the ball is gone. Open.
Third arm, MISPAIR_FRAME_M 0.7: endzone 35.9 / 105.4, steps 15, census 1.352 -- worse again (703 body-frames vetoed on 33
ids; at 1.0 m 367 on 32, most on 170, 9, 2, 27, 40). Closed.
Id 170 is a chimera (probe_qb_endzone.py, third block): its sideline point is 197's twin at 524 (0.3 m), then walks
to the quarterback's area by 604 (1.4 m from 79 -- a third man, since the sideline sees x well), while its endzone
rows sit on someone at x -18.8..-18.1 over 524-540 (the quarterback's spot, 2-3 m from 170's own sideline point)
and on 170's own man from 556. Neither a fold nor a veto describes that; a per-stretch identity check against the
film is the tool it needs. Open; the pocket after the throw is a secondary figure once the ball is gone.
