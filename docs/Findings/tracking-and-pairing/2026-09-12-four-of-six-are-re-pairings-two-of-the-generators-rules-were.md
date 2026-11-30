---
type: findings
date: 2026-09-12
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# Four of six are re-pairings; two of the generator's rules were wrong

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 4 of 4 of one long entry · [before](2026-09-12-how-far-each-endzone-only-ids-nearest-sideline-body-is.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Four of six are re-pairings, not additions.** Sideline 7 already carries an endzone track under id 7 on
81 of the same frames, so joining endzone 89 to it means unpairing endzone 7 first -- a different and
riskier operation. The evidence does favour 89 (the existing (7,7) pairing has *zero* frames with
confident ankles in both cameras, while (89,7) has 184 at 0.08 m), but that is a decision to state
explicitly rather than smuggle inside a merge, so 08r proposes clean additions by default and needs
`--allow-repairing` for the rest. Applying any of them must route through
`pair_by_appearance.global_ids_checked`, which refuses the union outright.

**And then the two clean additions turned out not to be worth applying, which is the most useful thing
this thread produced.** Checking what `97 -> 11` would buy: over its 30 frames the one-view cache stands
p50 0.34 m but p90 8.38 m and max 10.27 m along the ray from the two-camera point, with 0.01 m across it.
That looks like a body wandering ten metres in depth. It is not. The 12 frames with over a metre of error
have a ray miss of **p50 1.65 m**, against **0.06 m** for the other 18 -- they are the frames where endzone
97 is not sideline 11's man at all. At frames 360-380 the cached body stands still at (-22.9, -4.5) while
the "two-camera point" walks from (-24.4, +2.5) to (-25.0, +5.5): two different people. Where the rays do
agree (468-510, 628-638, miss 0.02-0.14 m) the one-view placement is **already** 0.04-0.36 m accurate.

So the join buys almost nothing, and the 67 % vote share means something worse than "probably right": the
pairing is **time-localised**, valid over some stretches of the track and wrong over others. A whole-id
merge is therefore the wrong granularity -- it would weld the correct frames together and actively corrupt
the rest by fitting one man's body against another man's keypoints, which is exactly the failure the
two-view work spent this session repairing. Any future version of this has to join per interval, with the
ray miss deciding frame by frame where the join holds, and 08r's `share` must not be read as confidence in
a whole-track identity. The honest state: the cross-camera bookkeeping is real (12 shared ids of 21 and 24
at the snap) but neither ankle rays nor an accumulated assignment can fix it at track granularity, and the
placement upside for the bodies it would join is a fifth of a metre.

**Then the generator got better, and two of its own rules were wrong.** 08r now builds candidates from ONE
global assignment on per-pair MEDIANS -- the median ray miss over every frame two ids share -- instead of
accumulating per-frame votes. A single frame cannot separate neighbours, and votes fail in a way a summary
hides: when the true partner is undetected the assignment must still give the id to somebody, which is how
a referee got proposed onto a player 14.24 m away at 91 % confidence. The median version is validated by
what it leaves alone -- of 25 pairs it keeps **16** exactly as the pipeline has them, including every
pairing independently confirmed good -- and it corroborates six candidates that two other methods found
separately. It still cannot be trusted as a decision, because a complete matching displaces a chain into
worse slots (22 -> 38 at 0.45 m against its current 0.22), so the gate remains what decides.

The second wrong rule was mine: **a relabel is not a union.** A global id spans both cameras, so joining
endzone 19 to sideline 11 can either relabel the endzone track onto 11 -- leaving sideline 19's man, a
different person, alone -- or union ids 11 and 19, which sweeps him in. Only a collision in the OTHER
camera means a track must be given up; an own-camera collision merely dictates that the join is a relabel.
Classifying on the own-camera overlap had rejected `sideline 11 <- endzone 19` (0.14 m over 150 frames) for
"370 sideline frames collide" when its endzone collision was zero. Four candidates now survive on play 1:

    0 <- 102  (0.13 m rays, 0.44 m turf,  35 frames, union)    11 <- 19  (0.14, 0.38, 150, relabel)
   28 <-  21  (0.08 m rays, 0.44 m turf, 138 frames, relabel)  80 <- 22  (0.17, 0.64,  59, union)

held back as re-pairings: `4 <- 45`, `7 <- 89`, `33 <- 37`, `37 <- 139`. The one that hurts is **`7 <- 89`,
0.08 m over 184 frames** -- the strongest pairing evidence in the play -- because taking it means giving up
endzone 7, whose pairing with sideline 7 has *zero* frames with confident ankles in both cameras. That is
very likely right and still needs a deliberate decision. Nothing is merged: applying is a separate step and
its ruler is 05t plus the along-ray gap, never the sideline's own pixels.
