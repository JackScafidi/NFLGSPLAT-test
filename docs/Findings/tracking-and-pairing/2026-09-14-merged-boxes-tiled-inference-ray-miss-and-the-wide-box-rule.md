---
type: findings
date: 2026-09-14
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# Merged boxes: tiled inference, ray miss and the wide-box rule

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 8 of 32 of one long entry · [before](../rulers/2026-09-13-where-the-play-ends-and-where-play-1s-body-count-stood.md) · [after](../motion/2026-09-15-the-teleports-the-timeline-ruler-and-08v.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Tiled inference does NOT recover the merged players -- rejected on the footage, twice (2026-09-14).**
The full-frame pose pass finds 19-20 people where 22 players plus officials stand, so it under-detects, and
the obvious remedy was tiling: 3x2 overlapping tiles each resized to 1920, merged by NMS. The gate passed
perfectly (every full-frame person reproduced, none lost) and it "recovered" 7/6/9/26 extra people. All of
it collapsed under inspection:

  - **off-field contamination.** At f470, 14 of 26 recoveries are bench and staff at |y| ~26.8 m, which a
    2x resolution now resolves. Recovered is not recovered PLAYER.
  - **truncated boxes.** Recoveries at 0.03-0.14 m from an existing body are the same man re-detected: a
    partial box's bottom edge is at mid-torso, so back-projecting it to the ground lands metres beyond the
    player. The "0.6-1.6 m separation" I read as shoulder-to-shoulder lineman spacing was that artifact.
  - **the height test was necessary but not sufficient.** Back-projecting each box to an implied stature
    (gate: real full-frame boxes read p50 1.78-1.80 m, matching the project's 1.85 m) dropped the slivers at
    0.50-1.38 m and kept 2 per frame at 1.43-2.11 m. The footage then showed all four survivors are narrow
    FULL-HEIGHT strips down men who already have a box. Testing vertical extent never tested width.

So higher resolution yields duplicate boxes of the same men, not the merged ones. The earlier closure --
those bodies overlap genuinely in the image and need instance segmentation rather than more pixels -- now
rests on much stronger evidence, and a future session should not spend a GPU build rediscovering it.

**This also walks back the "pile over-count" reading, in the conservative direction.** The census drawing 24
bodies where the sideline detector sees 20 is NOT evidence of over-counting: the sideline merges 2-4 men and
the endzone legitimately supplies them. The "duplicates" found by matching drawn bodies to sideline skeletons
are that merging, which was already known, not extra bodies.

**The untried feature is cross-camera RAY MISS.** The one-view dedupe box cannot separate play 1's linemen
from play 2's ghosts in (|dx|, |dy|) -- but if an endzone-only state is truly the endzone's copy of a kept
sideline player, their two rays should nearly intersect, while two different men's rays miss by a metre or
more. 05u already computes that quantity and the dedupe rule has never used it.

**Cross-camera ray miss fails too, and backwards (2026-09-14).** The prediction was that an endzone GHOST is
the endzone's copy of a man the sideline also sees, so the two rays nearly intersect, while a merged LINEMAN
is a different man whose ray misses by a metre. Measured over every one-view-box kill on both plays:

    play 1 (merged linemen)  p10 0.28  p25 0.68  p50 0.75  p75 0.81  p90 0.84   under 1.0 m: 100 %
    play 2 (endzone ghosts)  p10 0.28  p25 0.75  p50 0.99  p75 1.31  p90 1.74   under 1.0 m:  51 %

Play 2 sits HIGHER than play 1, the p10s are identical and the sub-0.5 m shares are 14 % against 18 %. No
separation, and the sign is inverted. Two reasons it could never have worked, worth keeping: the
cross-camera control already showed the SAME man disagrees by 0.42 m, so a 0.4-0.5 m noise floor swamps a
signal of this size; and only 514 of 1089 kills on play 1 and 290 of 1267 on play 2 have ankle rays in both
cameras, so it would gate under half the cases even if it separated.

**That is the fifth rejected candidate and the (dx, dy)-style dedupe line is closed permanently** -- ghost
rule, blanket radius, depth-aware exception, any box at all, ray miss. No sixth variant of the same shape.

**What the failures point at is a COUNT, not a distance.** Every rule so far asks "is this endzone state near
a kept sideline state?". The mechanism is the other question: "does the endzone resolve TWO men where the
sideline sees ONE?" A merged lineman should show two endzone detections against one sideline body; a play 2
ghost should show one endzone detection duplicating one sideline man. That uses the endzone's own separation
as evidence, which no rule has done, and it is the last untried shape.

**The wide-killer-box rule is the first one that MECHANICALLY works, and still is not shippable
(2026-09-14).** Rule: in the one-view branch, a killing sideline box that is anomalously wide for its height
holds two men, so the state it would kill is the second man and survives. It measures merging rather than
inferring it from position, which the six earlier candidates all did.

    play 1  threshold   snap    play    run    full   11/11   watch 74/38/22
            off         2.82    2.03   1.86    2.90    10     0/1/0
            0.79        2.49    2.09   2.09    2.97     7     61/26/0
            0.90+       2.82    2.03   1.86    2.90    10     0/1/0     (exact no-op)

    play 2  off 35.10 | 0.79 35.15 | 0.90 35.14 | 0.96 35.14 | 1.05 35.13   bodies a frame

Two genuine firsts. **Play 2 is untouched at every threshold** (+0.03 to +0.05 bodies a frame) -- the first
candidate all session that does not pay for play 1 with play 2's ghosts. And at 0.79 it draws **ids 74 and
38** (61 and 26 frames at the snap), exactly the men the cross-camera control and the footage independently
validated as real.

Rejected as shippable on two pre-committed criteria. There is **no plateau**: only 0.79 acts, and 0.90 upward
are exact no-ops -- mechanically sensible, since skipping one wide killer merely lets a narrower kept body
kill the victim instead, so enough killers must be skipped, which makes the effect fragile. And it is **net
worse**: the snap improves 2.82 -> 2.49 while play, run, aftermath and the whole clip all regress
(2.90 -> 2.97), with exact eleven-a-side frames 10 -> 7.

**The reason is diagnostic, not fatal.** Kansas City rises 8.9 -> 10.2, toward truth. Baltimore rises
11.7 -> 12.7, away from it. The test is not team-aware and Baltimore's defensive linemen are merged in the
same pile, so it recovers real men on BOTH sides -- and Baltimore was already over eleven before any change
of mine. **Baltimore's baseline surplus is what stands between play 1 and a correct census**, and nothing
tonight has examined it: at the snap BAL reads 11.70 against a truth of 11. The relabel experiment cannot
explain it either, since all four flipped ids contribute zero body-frames at the snap.
