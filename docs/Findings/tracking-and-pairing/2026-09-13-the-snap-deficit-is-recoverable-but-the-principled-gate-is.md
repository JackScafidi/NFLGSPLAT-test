---
type: findings
date: 2026-09-13
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The snap deficit is recoverable, but the principled gate is rejected

> **Corrected later:** the snap is not at frame 300: the 'snap' deficit at 300-344 is the set formation before it. See [The snap was never at 300: the live window retracted, the crowd as ruler](../ball-and-play-events/2026-09-17-the-snap-was-never-at-300-the-live-window-retracted-the-crowd.md).

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 3 of 32 of one long entry · [before](2026-09-13-snap-deficit-the-ghost-rule-and-dedupe-measured-and-rejected.md) · [after](../identity-and-teams/2026-09-13-the-run-surplus-first-pass-wrong-jerseys-not-geometry-or-cross.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**THE SNAP DEFICIT IS RECOVERABLE, and two claims above are now wrong (2026-09-13).** Two rules were each
masking the other, which is why every single-rule measurement read as a no-op:

  - `beyond_sideline_span` drops ids 74/38/22 at the snap, so they never reach dedupe. Measuring dedupe
    alone therefore showed 0 Kansas City states killed by the one-view box and no sensitivity to its
    radius -- true of the shipped configuration, FALSE of the mechanism. The claim above that the box
    "binds nowhere on this play" holds only while the span rule deletes its inputs first.
  - Give the span rule its same-body test and those 751 body-frames reach dedupe, where the one-view box
    kills every one (id 74 by id 1 on 65 of 65 frames, id 38 by id 4, id 22 by id 13; `n_duplicates`
    500 -> 1585). That is why the span fix alone measured +0.00.

Corrected together, the census moves for the first time. Kansas City at the snap 8.9 -> 10.8, frames
exactly eleven-a-side at the snap 0 -> 23, and Baltimore never moves (11.7), so the change is targeted:

    configuration          snap   play    run  after   full
    baseline (shipped)     2.82   1.98   1.79   3.44   2.89
    span fix only          2.82   2.03   1.86   3.53   2.90
    span fix + across 1.0  1.20   1.73   2.00   3.57   2.52
    span fix + across 0.8  0.93   1.67   2.01   3.66   2.43

**The footage and a control group say ids 74 and 38 are real men, and 22 and 86 are not.** Paired Kansas
City ids agree between cameras at p50 **0.42 m** (n = 380 rows in 280-345). Ids 74 and 38 stand **1.44** and
**1.24 m** from the nearest sideline body, and the gap is mostly ACROSS the field (|dy| p50 1.19 m for
both), which is the direction a formation's linemen separate -- not along the endzone's blind depth axis.
Ids 22 and 86 come in at 0.65 m, inside the control distribution, and contributed only 1 and 10 frames.
Zoomed crops agree: box 12 plainly spans two to three Kansas City players with a single ground point inside
it, the merged box this document describes.

**NOT SHIPPED, because the fix as swept is a blanket threshold and it over-admits.** The run window
regresses 1.79 -> 2.01 with Kansas City at 12.1, over eleven: a smaller dedupe box recovers real men at the
line and admits copies once the players spread out. The principled form is the same-body test INSIDE the
one-view box -- an endzone-only state is a copy only where the sideline actually has a body -- rather than
a narrower box, which is the same lesson as `beyond_sideline_span` carrying `side_ground`. Measure that
before changing any constant.

**And that principled gate is measured and REJECTED -- it is worse than the blanket threshold (2026-09-13).**
Requiring the sideline to have a body within `same_body` before calling an endzone-only state a copy
regresses the run to 2.24-2.50 against a baseline of 1.79 (the blanket radius gave 2.00), and it breaks what
the blanket never touched: Baltimore goes 11.7 -> 12.7 at EVERY window, a whole extra body a frame, with
frames exactly eleven-a-side collapsing to 2-3 where the blanket at 0.8 gave 41. Whole clip 2.98-3.21
against 2.89 baseline, a net loss.

The reason, plain in hindsight: the gate replaced "near a kept state" with "the sideline has a body nearby",
so a state FAR from any sideline body is kept -- which is exactly the play-2 endzone ghosts strung along x
that `ONE_VIEW_DEPTH_M` was built to kill. The rule I called principled readmitted the precise failure the
box exists for. Ninth entry in corrections-must-beat-what-they-correct. A second tell, worth remembering:
`box AND sideline` and `sideline only` print identical numbers at every threshold, so once the same-body
test is added the 4.0 x 1.5 m box never binds -- the two conditions are not independent and pairing them
buys nothing.

So the only configuration that helps Kansas City without disturbing Baltimore is still the blanket
`span fix + across ~1.0`, and its run regression (1.79 -> 2.00) is the open question. Diagnose which bodies
that window gains before shipping anything: if they are copies, a discriminator exists; if the control test
calls them real men while truth is still eleven, something else is wrong.
