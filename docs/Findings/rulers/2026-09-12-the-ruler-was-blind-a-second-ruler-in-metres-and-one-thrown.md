---
type: findings
date: 2026-09-12
subject: rulers
play: play 1 unless it says otherwise
---

# The ruler was blind: a second ruler in metres, and one thrown away

Moved word for word. [Rulers (how results are measured)](../rulers.md) · part 1 of 4 of one long entry · [after](../tracking-and-pairing/2026-09-12-fragmentation-is-the-wrong-word-a-cross-camera-bookkeeping.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

## The ruler was blind, and the gate preferred it (2026-09-12)

Every placement ruler used so far scores a body against the keypoints of the camera it was fitted
to. That is blind by construction: depth along the camera ray and rotation about it are exactly what
one view cannot constrain, so the number cannot rise however wrong the 3-D is. `05t`
(`scripts/05t_cross_view_error.py`) scores the same cached bodies in the OTHER camera and is now the
standing ruler for placement.

    v34 cache, the same 1812 body-frames both cameras see     sideline (fitted)   endzone
    rms p50                                                          7.6 px        8.7 px
    rms p90                                                         14.3          25.8
    rms p99                                                          --          341.5
    over  20 px                                                       6 (0.3 %)   197 (10.9 %)
    over 100 px                                                       0           129 ( 7.1 %)

Across all 5099 sideline body-frames the cache reads p50 3.4 px, p90 11.0, 0.3 % over 20 px. By the
fitted camera's ruler play 1 is finished; by the other camera 7 % of it is over 100 px wrong. **The
sideline footage overlay (05q) shares this blindness** -- red skeletons sit on green keypoints while
the body stands a metre downrange -- so it cannot show what a free-viewpoint render will.

**The worst player, and a second ruler in metres.** id 19: 4.0 px sideline, 142.2 px endzone (p90
339.5) over 107 paired frames, his hips 149 px sideways from his own endzone box and 16 px down.
Sideways in the endzone is depth along the sideline ray, so the defect was measured again in metres
against where the two cameras' ankle rays actually cross:

    id (ankle-ray miss p50)   gap from the triangulated feet   along the ray   across it
    id 30 (0.03 m)                      0.01-0.03 m               -0.01 m       0.02 m
    id  5 (0.17-0.22 m)                 0.01-0.03 m               +0.02 m       0.00 m
    id 19 (0.33-0.38 m)                 0.89-1.10 m               +0.89..+1.10  0.02 m

Nine sampled frames of id 19, every one a metre out along the ray and 2 cm across it. A pure depth
slide is the signature of a body placed by one camera.

**That decomposition is also an identity test, and it clears the pairing.** Splitting every paired
body's gap from the triangulated crossing into along-ray and across-ray over the whole cache -- 23
players with 15+ paired frames -- gives |along| p50 **0.01 m** and |across| p50 **0.02 m**. Not one
player exceeds 0.25 m ACROSS the ray (the worst is id 6 at 0.16 m), which is what a wrong-man pairing
would look like, so no mis-pairing survives among the paired ids. Exactly one player exceeds 0.5 m
along it: id 19 at 1.04 m, the next worst being id 17 at 0.25 m. The entire metric placement defect
of the paired population is one man -- which is why the endzone p99 of 341 px reads like carnage: it
is his 107 frames.

**And the blind spot this ruler cannot reach.** Only 1832 of the cache's 5103 body-frames have a
second view on that frame. 3271 (64 %) are sideline-only, and 1165 of those belong to ids the endzone
never sees at all. Their depth is not unconstrained -- an ankle ray meets the turf at exactly one
point, so one camera plus the ground plane does fix a position -- it carries the error of the
feet-on-ground assumption, and that error is **smaller than it looks**: measured against the
triangulated feet on the 1719 frames where truth exists, the ankle-turf depth is out by **p50 0.19 m,
p90 0.56 m**. (An earlier line here said ~0.4 m; that was id 5's pre-snap figure, one player, and the
population number is half it.) The depth snap reached 610 of the 3271 sideline-only body-frames
(moving them p50 0.25 m, p90 0.95, max 2.46 against its 2.5 m cap), leaving 2661 (52 % of the cache)
on the turf estimate alone -- which is decent, not dire.

**A ruler for those frames was designed, calibrated and thrown away the same hour.** A player's
standing height is fixed by his build (the 51 ids span 1.75-1.96 m, p50 1.87), so his box height in
pixels measures his range independently of the ankle ray, and two disagreeing estimates would localise
a bad placement with no second camera at all. It does not work, and the numbers say why:

    1719 paired frames, error against the triangulated feet   p50      p90
    ankle ray meets the turf (what the fit uses)              0.19 m   0.56 m
    box height against known standing height                  6.73 m  59.44 m
    the same, upright boxes only (857 frames)                  3.27 m  10.08 m

and the disagreement between the two carries no information: bucketing by it, from under 0.5 m to
over 5 m, |ankle - truth| stays flat at 0.13-0.21 m p50. The cause is geometry, not implementation:
at the median range of **112 m**, depth from apparent size inherits the box's RELATIVE error, so ten
pixels of slop on a 140 px box is eight metres of depth. Intersecting a ray with the turf is far
better conditioned. Do not re-propose depth-from-apparent-size at All-22 ranges; it is unusable
whatever the pose gating.

**So why does the depth snap reach so few of the blind bodies?** Its own docstring measures it firing
on 69 % of frames, but that was the PAIRED population; on the bodies that actually need it, it fires
on 19 %. Counting the refusals by reason:

    reason                                          paired (1907)   blind (3196)
    SNAPPED                                          1260 (66 %)     614 (19 %)
    no endzone bodies that frame at all                  0          1278 (40 %)
    no endzone body within LATERAL_M 0.6 m of the ray   112           492 (15 %)
    a body is on the ray but beyond MAX_MOVE_M 2.5 m     86           433 (14 %)
    two candidates within MARGIN_M: refused            449 (24 %)    379 (12 %)
    the team gate left no candidate                      0             0

A suspicion of mine died here: `snap_ground` filters candidates to `teams.get(q) == side`, which
drops a candidate whose team is UNKNOWN whenever the sideline body's team is known (the docstring
only promises leniency for an unknown sideline id). It costs nothing on play 1 -- all 90 endzone ids
carry a team label, 0 candidate-slots were dropped for an unknown team, and that bucket is empty in
both populations.

The largest bucket is not a gate. **1278 of the 3196 blind body-frames (40 %) have no endzone ground
points at that instant**, because the endzone camera is solved on 510 frames (sideline 140-649) while
the play is rendered over roughly 14-660: before frame ~140 there is no second view by construction.
That is calibration coverage, not a threshold, and it is the ceiling on everything two-view --
including 05t's own reach. Nor is loosening the gates attractive: the blind bodies' nearest candidate
sits p50 0.28 m and p90 1.44 m off the ray against 0.16 m and 0.51 m for paired ones, so the endzone
track frequently does not hold that man at all (the same fragmentation as the census problem) and a
wider `LATERAL_M` would mostly buy wrong matches. With the turf estimate already at 0.19 m p50 the
snap's remaining upside is small. The two levers that are left are extending the endzone camera solve
and fixing fragmentation -- not tuning this rule.
