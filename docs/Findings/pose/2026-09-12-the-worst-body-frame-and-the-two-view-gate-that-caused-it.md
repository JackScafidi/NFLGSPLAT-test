---
type: findings
date: 2026-09-12
subject: pose
play: play 1 unless it says otherwise
---

# The worst body-frame, and the two-view gate that caused it

Moved word for word. [Pose](../pose.md) · part 31 of 32 of one long entry · [before](../motion/2026-09-15-local-repair-by-hold-through-rejected-a-false-bug-report.md) · [after](2026-09-12-the-two-view-gate-on-the-whole-play-v35-and-what-it-did-not.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**The sideline DETECTOR's share of the deficit is closed**: those men cannot be separated in that view.
What is not closed -- and what an earlier version of this section asserted too broadly -- is that the last
geometric route is gone. A render can also delete a body it already holds, which is a different mechanism
from a camera that never resolved one, and `dedupe_frames` above is exactly that and still unmeasured.
Play 1's honest body-count error is 1.98 a frame over the play.

**And the "worst body-frame" is not a fit or pairing fault at all.** id 17 has records on only frames 458
and 460 in that entire stretch: an isolated two-frame island where the sideline ground point (-26.3,
+3.9) sits **4 m** from the endzone's (-22.9, -1.2), with the cached translation matching the sideline
exactly. The sideline track produced a ground point on those two frames only, and produced a wrong one.
A tracking artifact, already excluded from the ruler by the 0.6 m ray-miss gate -- not something the
fits or the joins can repair.

Three times now the geometry has proposed something the footage refused -- a body supposedly drawn on
the camera rig (it was a drone in the plate), players supposedly cut off by the sideline crop (nothing
was clipped), and now the endzone supposedly over-segmenting the line. **Look at the frame before
believing a count.**

Baltimore's 15-18 is the other half, and two new faults sit in it. **Officials are voted onto a team**: id 85
stands motionless at (-10.1, +5.2) through frames 300-400, 8.6 m from any sideline body, and id 87 at
(-51.7, -0.4) is 17.7 m behind everyone -- officials wear white, so the saturation vote reads them as
Baltimore. And **one body can carry different teams in the two cameras**: endzone id 86 (KC) is sideline id
82 (BAL) at 0.55 m, endzone 99 (KC) is sideline 6 (BAL) at 0.49 m, endzone 91 (BAL) is sideline 3 (KC) at
0.68 m. The kit vote is per camera and per id, so nothing forces the two views of one man to agree; the vote
belongs on the merged id, after pairing, not before it.

**The cause is the two-view gate.** Simulating `two_view_pass`'s filters per player showed the
cross-view error is monotone in the fraction of a player's frames that got the triangulated ankle
anchor:

    id 12  187 frames reach the two-view fit, 180 anchored (96 %)  ->  endzone   9.3 px
    id  5  118                              , 116         (98 %)  ->  endzone  16.2
    id 17   62                              ,  31         (50 %)  ->  endzone  20.1
    id 25   34                              ,  12         (35 %)  ->  endzone  14.5
    id 19   93                              ,   4         ( 4 %)  ->  endzone 142.2

But id 19 *did* reach the two-view fit on 93 frames, and the fit is innocent: on these five players
its own medians were **sideline 14.6 px and endzone 4.9 px** -- better in the second view than the
first. `_two_view_job` gated validity on `first_rms`, the fitted camera alone, at
`--reproj-px-max 20`. 126 of 328 frames failed that sideline gate with excellent endzone error, and
**not one of id 19's 93 frames survived it**, so all 170 of his frames fell through to the one-view
pass, which reported `id 19: 170/170 frames, reproj 13.1 -> 4.0 px`. That four-fold "improvement" IS
the defect: `merge_into_refit` skips a frame whose `valid` is False, so it is absent from the cache,
counts as uncovered, and the one-view pass refits it to the sideline alone -- where 4 px is trivially
reachable by sliding the body along the ray that camera cannot see. The gate's own comment records
the original reasoning ("a weak second view's residuals are large by design, endzone 17 px at weight
0.3"), which inverted when the endzone became an equal partner at weight 1.0. Nobody re-measured the
rule when its premise changed.

`--two-view-gate first|worst|mean` now exposes it, default unchanged. Note that **`worst` is
stricter and would reject id 19 too**; `mean` is the setting that keeps a frame whose second view is
good. And pixels are not comparable between these cameras -- the endzone's px per metre differs from
the sideline's, so 4.9 px there may be metrically better than 14.6 px here -- which means the
principled form of this gate is metric, not pixel. The deeper fix may be simpler still: a frame the
two-view pass attempted should never be handed to the one-view pass, because a one-view fit is
strictly worse in 3-D whatever its pixels say.

**Measured, on five players, with the harness validated first.** The baseline arm (`--refit
<nonexistent>`, otherwise v34's invocation) reproduces the v34 cache under 05t to the last digit, so
a difference in any arm belongs to the flag. Then:

    five players, 05t                     baseline   --anchor-max-miss 0.6   --two-view-px-max 40
    two-view frames kept                   202/328          201/328               327/328
    frames anchored on the ankles          179/328          290/328               179/328
    endzone p50 / p90 / p99 (px)      17.4/150.8/382.6   17.4/150.9/382.7      16.2/ 24.9/153.7
    endzone frames over 100 px          118 (34.8 %)     118 (34.9 %)            15 ( 4.3 %)
    id 19 endzone p50 (px)                 142.2            142.2                  16.5
    sideline p50 / p90 (px)              3.8 / 13.8       3.8 / 13.8            5.6 / 30.5

`--anchor-max-miss 0.6` is a **null result** and an instructive one: it anchored 111 more frames on
the point both cameras agree about and moved nothing that survives -- the anchor decides how often a
player is exposed to the gate, not what the gate does. `--two-view-px-max 40` collapses the
catastrophic tail, and the sideline pixels rise, which is the correct trade rather than a cost: that
number was never evidence, it was the symptom of a body placed to satisfy one camera.
