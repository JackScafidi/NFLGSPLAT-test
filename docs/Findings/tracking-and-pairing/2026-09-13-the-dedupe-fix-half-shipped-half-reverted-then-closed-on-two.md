---
type: findings
date: 2026-09-13
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The dedupe fix: half shipped, half reverted, then closed on two plays

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 5 of 32 of one long entry · [before](../identity-and-teams/2026-09-13-the-run-surplus-first-pass-wrong-jerseys-not-geometry-or-cross.md) · [after](../identity-and-teams/2026-09-13-the-run-surplus-second-pass-all-six-flagged-ids-are-real-men.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**SHIPPED 2026-09-13.** `play_timeline` now passes `side_ground` to `beyond_sideline_span`, and
`ONE_VIEW_ACROSS_M` is 1.0 (was 1.5), set between the two measured populations -- same man across cameras
<= 0.95 m at the p90, separate men 1.19-1.30 m. Play 1: snap 2.82 -> 1.20, play 1.98 -> 1.73, whole clip
2.89 -> 2.52, frames exactly eleven-a-side 10 -> 33, Kansas City at the snap 8.9 -> 10.8 with Baltimore
unchanged. A test covers the dedupe half (an endzone-only state 1.2 m across is kept; it fails at 1.5).

Verified on the SHIPPED path rather than the prototype: every figure above came from probes that
monkeypatched `beyond_sideline_span` and rebuilt `side_ground`, while production passes the real local that
has been through `snap_ground`. An unpatched `load_play_timeline` reproduces every window exactly. The
discrimination is also sharper than the census alone shows -- body-frames drawn over 280-345 are
**{74: 66, 38: 39, 22: 0}**: the two ids the control group and footage called real men are drawn, and id 22,
which the same control called a copy at 0.65 m (inside the 0.95 m p90), is still dropped. The change admits
exactly what the two non-census rulers vouched for and nothing they rejected.

**The `ONE_VIEW_ACROSS_M` half was REVERTED within the hour: play 2 regresses.** Measured on play 2, of the
123 states 1.0 keeps that 1.5 drops, |dx| to the body they duplicate is **p50 2.87 m** (p90 3.52) -- id 2 on
53 frames at 3.46 m, id 34 at 2.90, id 1 at 2.87 -- the endzone's copy strung along its own depth axis,
exactly the failure that radius exists to prevent. Breaking play 2 to fix play 1 is the thing
corrections-must-beat-what-they-correct forbids, so the constant is back at 1.5 and the test now guards the
play 2 case instead. `side_ground` stays: it is the half that restores the bodies, and it harms nothing on
its own (play 1 +0.00, play 2 unaffected) -- it simply cannot pay off until dedupe stops eating what it
restores.

**But the same measurement hands over the discriminator.** In the marginal band (|dy| 1.0-1.5) the two
populations separate cleanly on |dx|, the axis nobody was looking at:

    play 2 ghosts          |dx| 2.4-3.5 m    the endzone's copy, displaced in DEPTH
    play 1 merged linemen  |dx| 0.38-0.79 m  a different man beside him, at the SAME depth

A copy is displaced along x; a separate man is displaced across y at the same depth. So the fix looked like a
depth-aware exception -- an endzone-only state beside a kept state (|dx| small) but clear of it across
(|dy| >= ~1.0) is a different player -- rather than a wider or narrower box.

**Measured on both plays, and REJECTED (2026-09-13), because the premise was my own measurement error.**
The exception does nothing on play 1: the snap census stays 2.82 at near_depth 0.8, 1.0 and 1.5, with id 74
drawn on 3 frames against 66 under the blanket radius; only 2.0 moves it at all (2.64, 14 frames). On play 2
it newly keeps 54 states at every setting (|dx| p50 0.29) -- the ghosts stay dead, but it is pure cost with
no benefit.

The premise was wrong: **|dx| 0.38-0.79 m was id 74's distance to the nearest SIDELINE BODY** (from the
offset-control probe), not its separation from the kept state that dedupe actually compares against, which
is id 1. Two different relationships; I carried the statistic from one into the other and built a rule on
it. Sixth instance this session of the same error family -- see the standing note about stating the
population before reading a number.

**Measured, and the line is CLOSED (2026-09-13).** Separation from each dropped state to the kept state that
actually kills it:

                     n    |dx| p50   p90     |dy| p50   p90
    play 1 (KC snap)   163     2.07    2.48       1.11    1.39
    play 2 (all)      1267     2.38    3.75       0.70    1.28

    |dx|      p10    p25    p50    p75    p90
    play 1   0.94   1.98   2.07   2.29   2.48
    play 2   0.09   0.77   2.38   3.22   3.75

Play 2's ghosts span 0.09-3.75 m and straddle play 1's entire 0.94-2.48 range, so **no threshold in
(|dx|, |dy|) keeps the linemen and drops the ghosts**. Narrowing the DEPTH reach instead fails for the same
reason: a quarter of play 2's ghosts sit inside 0.77 m.

This also corrects the framing above. id 74's killer is id 1 at **|dx| 2.03**, and id 38's is id 4 at 2.41 --
not a box-mate 0.38-0.79 m away, which was the distance to the nearest sideline BODY. The linemen are
deleted because a body sits ~2.4 m off in depth, so it is the box's 4.0 m depth reach that swallows them,
not the across radius I spent the evening adjusting.

**What would be needed is a different feature, not a better threshold** -- the pair's geometry does not carry
the answer. Candidates never attempted: appearance (do the two states look like the same player?), or
tracking which camera's detection is genuinely unpaired rather than inferring it from distance. Four
replacements for this rule are now measured and rejected. `side_ground` stays on main because it is
measured-neutral and a prerequisite for any future version; the snap gain does not ship.

Two caveats from the original entry, one now discharged. `ONE_VIEW_ACROSS_M` exists for PLAY 2's endzone
ghosts strung along x and only play 1 was measured -- if those ghosts return, this belongs behind a per-play setting rather than in the
constant. And no unit test guards the call-site wiring: a future edit could drop `side_ground` at
play_timeline.py:337 and only the constant's test would still pass.
