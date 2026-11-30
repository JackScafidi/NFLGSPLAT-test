---
type: findings
date: 2026-09-12
subject: pose
play: play 1 unless it says otherwise
---

# The two-view gate on the whole play (v35), and what it did not move

Moved word for word. [Pose](../pose.md) · part 32 of 32 of one long entry · [before](2026-09-12-the-worst-body-frame-and-the-two-view-gate-that-caused-it.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**The second ruler, in metres, is unambiguous** -- gap from the point both cameras put the feet:

    id (ankle miss)   along-ray p50 base -> px40     across-ray p50
    id 19 (0.36 m)        1.04 m  ->  0.05 m          0.02 -> 0.01
    id  5 (0.19 m)        0.02    ->  0.02            0.00 -> 0.00
    id 17 (0.16 m)        0.25    ->  0.25            0.13 -> 0.13
    id 25 (0.34 m)        0.06    ->  0.06            0.03 -> 0.03
    id 37 (0.19 m)        0.02    ->  0.02            0.02 -> 0.01
    pooled                p50 0.07 -> 0.04, p90 1.12 -> 0.23

The broken player improves twentyfold and **not one other player moves a centimetre**, which is the
adoption test passed: beaten on a ruler that is not the one being optimised, with no regression
elsewhere. v35 applies it to the whole play and re-scores with 05t, the census and both overlays.

**v35, the whole play, and it holds.** The two-view pass now keeps **1787 of 1793 frames across 24
players** (its own medians: sideline 6.7 px, endzone 4.3) instead of throwing the informative ones to a
one-view refit:

    whole play, ~1820 body-frames both cameras see     v34        v35
    endzone p50 / p90 / p99                        8.7/25.3/341.3   8.8/16.7/140.3
    endzone frames over  20 px                       197 (10.9 %)     92 ( 5.0 %)
    endzone frames over  30 px                       178 ( 9.8 %)     55 ( 3.0 %)
    endzone frames over 100 px                       129 ( 7.1 %)     24 ( 1.3 %)
    sideline p50 / p90                                3.4 / 11.0      3.4 / 12.7
    sideline frames over 20 px                         6 ( 0.3 %)    147 ( 8.1 %)

and in metres, over 1680 paired body-frames on 23 players: |along-ray| **p90 0.21 -> 0.05 m, p99
2.51 -> 0.34 m**, id 19 1.04 -> 0.05, and **0 of 23 players worse by more than 0.10 m** -- every other
player identical to the centimetre. The catastrophic tail is cut fivefold, nothing regresses in metres,
and the sideline's own pixels get worse, which is the trade rather than the cost. `TWO_VIEW_PX_MAX = 40`
is now the default in 05p and carries these numbers in its comment.

(08f declined to re-split the teams on the new cache -- "no clear two-way split: largest gap 9 at 189,
123 below, 2 above; refusing" -- so the labels are v34's. Refusing beats guessing, and it is the same
one-sided saturation histogram the kit work has hit before.)

**The census did not move, and that is the useful part.** v35 scores `|KC-11| + |BAL-11| = 3.02` bodies
a frame from the snap against v34's 2.95, with KC mean 11.7 and BAL 12.0 and only 4 frames of 361
exactly eleven and eleven. Placement improved fivefold on its own ruler and the body count got very
slightly worse, which settles that these are independent axes: the two-view bound fixes where a body
stands, not whether the right bodies exist. **The census is now the binding problem.** What the render
threw away on the way to that number:

    frames beyond an id's sideline span left out   2110
    endzone-only ids left out                        34
    edge-clipped one-view ids left out               25
    sideline dwellers left out                       20
    bodies behind the offence (officials)            ids 85, 88, 106, 107

which corrects something written above: the officials that the kit vote labels Baltimore are **already
excluded from the drawn bodies** -- id 85, the motionless referee at (-10.1, +5.2), is in that list. The
vote is still wrong about them (white stripes read as Baltimore) and that wrong label still reaches
anything reading `identity_resolved.pkl` directly, but they were never inflating the census. The surplus
of 15-18 "distinct places" for Baltimore is a count of RAW ids, before these rules.

Note also `endzone-only ids left out: 34` sitting beside the finding above that 2-4 endzone-only ids a
frame are men no sideline body is within 1.5 m of -- the occluded linemen. The rule that drops them is
the same one protecting the count from double-drawing unpaired duplicates, which is exactly why the fix
has to be pairing (join the ids by ankle-ray agreement) rather than relaxing the rule.

**The depth snap is exonerated and re-measured as a win.** It is not the source of the along-ray
error: it never moves id 19 (1.09 m before, 1.09 m after; worse on 3 frames of 107, better on 1).
Where it fires it is strongly right -- id 5 0.40 m -> 0.05 m of along-ray error (better on 115 of
117 frames), id 25 0.60 m -> 0.11 m (better on 19 of 33).

**Two hypotheses killed, and a trap.** `two_view_pass` takes its endzone offset from
`poses_tri.json` rather than `clip_offset`; a disagreement would silently mis-pair every player, and
they agree (both -15). The edge cross-fade of `global_orient` did not fire on the records in question
(the anchor it would blend toward sits at 71 deg while the cache holds -172). And 05p's resume path
reads: if `poses_refit.json` holds "mono", start again from `poses_refit_fused.json` -- a backup only
written when `poses_refit.json` existed at the start, which the pipeline deletes first, so the file
on disk is from 09-09 and a plain re-run would build on a two-day-old two-view cache computed with
the old endzone camera. **Check that backup's mtime before trusting it**; pass `--refit
<nonexistent>` to reproduce the pipeline's empty-blob state.

**Pose, place or facing: how to tell.** `05s` holds a record's `body_pose` and re-solves only what
you allow to move. On id 9's frames 258-270 (rms px): cache 18.7/25.1/29.5/22.9, translation-only
12.2/19.6/26.2/19.1, `global_orient`+translation **3.2/3.2/3.3/3.6**, and a 180 deg turn 28-39. The
limbs were never wrong -- the heading was, drifting +80 deg across twelve frames while the man ran
straight. This is local: only 16 of 5099 frames exceed 20 px in the sideline.

**Measured and rejected before building it:** a velocity-heading prior. 51 % of 1778 body-frames over
1.5 m/s face more than 90 deg from their own travel direction, which looks like a catastrophe and is
mostly correct football -- turning those bodies 180 deg beats the cache on 0-1 % of them. id 12 holds
163 deg while sliding at 85 deg (7.6 px as cached, 49.5 px flipped) because he is a lineman blocking,
and defensive backs backpedal the same way. Such a prior would wreck exactly the players it appears
to save.
