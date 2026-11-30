---
type: findings
date: 2026-09-13
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# Snap deficit: the ghost rule and dedupe measured and rejected

> **Corrected later:** two claims here are withdrawn: the snap deficit is recoverable. See [The snap deficit is recoverable, but the principled gate is rejected](2026-09-13-the-snap-deficit-is-recoverable-but-the-principled-gate-is.md).

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 2 of 32 of one long entry · [before](../rulers/2026-09-12-the-census-was-scoring-the-aftermath-no-detector-or-pose-model.md) · [after](2026-09-13-the-snap-deficit-is-recoverable-but-the-principled-gate-is.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**And the ghost rule is not what deletes them either -- measured and rejected 2026-09-13.**
`endzone_only_ids` drops an endzone-only id for its WHOLE life on a >= 50 % frustum vote, with no test of
whether the sideline actually has a body there, while its sibling `beyond_sideline_span` carries exactly
that test (`SAME_BODY_M = 1.2`). The asymmetry looked like the snap deficit's cause. It is not. Giving
`endzone_only_ids` the same-body test keeps 13 of 35 ghost ids back and the census gets WORSE on every
window: snap 2.82 -> 3.18, play 1.98 -> 2.23, run 1.79 -> 1.94, aftermath 3.44 -> 4.00, whole clip
2.89 -> 3.21. Kansas City at the snap does not move at all (8.89 either way), because none of the 13 kept
ids live at the snap: 11 of 13 are Baltimore, and the two Kansas City ones begin at frames 457 and 538,
after the play. They add surplus to a team already over eleven (BAL 11.70 -> 12.07). Eighth entry in
corrections-must-beat-what-they-correct.

The negative is the useful part: the six missing Kansas City linemen are NOT excluded as endzone-only
ghosts. Their endzone detections must reach the timeline under ids that also carry sideline rows, so no
endzone-only rule ever classifies them. The per-frame mechanisms that can still delete a body at the snap
are `beyond_sideline_span` (1680 body-frames left out on this play) and the timeline's own `dedupe_frames`:
a state the SIDELINE detected that frame is protected (the 2026-09-08 fix), but a state the ENDZONE alone
sees dedupes against every kept state inside an axis-aligned `ONE_VIEW_DEPTH_M` x `ONE_VIEW_ACROSS_M` =
4.0 x 1.5 m box in FIELD axes. On the line of scrimmage every lineman shares x and they stand about a
metre apart in y, which is inside that box -- the 7th correction-must-beat case recurring in the other
camera, since that fix protected only sideline-detected states. This also fits the 0.6 m number above
rather than contradicting it: a man 1.2 m from the merged body is genuinely "no sideline body within
0.6 m" and still inside the dedupe box.

**That dedupe hypothesis is measured and rejected too (same day).** The one-view box kills ZERO Kansas City
states in the snap window. Of 500 dedupe drops in the clip, 42 fall in 280-345 and every one is the
`interp` branch at `INTERP_DUP_M` = 0.4 m (35 Baltimore, 7 Kansas City) -- a second fragment id standing on
a body the sideline detected, which at 0.4 m is the same man. Sweeping the across-radius 1.5 -> 1.0 -> 0.8
-> 0.6 m changes the drop count not at all (500 every time) and every census window to the digit, so that
branch binds nowhere on this play. The reason is `_nearest_views`: an id with any sideline record within
`MAX_GAP_FRAMES` inherits "sideline" among its views and is then either protected as detected or deduped as
interpolated, so almost nothing reaches the one-view box. The instrument passed its own validity gate --
the instrumented copy of `dedupe_frames` reproduced the real run exactly (0 frames differing, identical id
sets, 500 drops both).

**Both exclusion routes are now closed, and what is left is bookkeeping.** The six men are in the endzone's
detections, are not endzone-only, are not excluded by any rule, and are not deduped -- so their endzone
rows hang off global ids whose SIDELINE rows belong to other men. Because `side_ground` overwrites `ground`
(play_timeline.py:327-329), such a body is drawn where the sideline puts its own man and the endzone's extra
detection adds no body at all: ten endzone men plus eight sideline bodies still render eight. That is the
bookkeeping figure already recorded -- 21 sideline ids and 24 endzone ids at frame 300 sharing only 12 --
and it is the pairing being locally wrong across a window where the track as a whole is right, which
`mispaired_ids` cannot see because it gates on the MEDIAN distance over a whole track and a 60-frame error
does not move a median. Next test: per frame at the snap, the gap between a global id's sideline and
endzone ground points; where it is large the endzone row is a different man and deserves an id of its own.
