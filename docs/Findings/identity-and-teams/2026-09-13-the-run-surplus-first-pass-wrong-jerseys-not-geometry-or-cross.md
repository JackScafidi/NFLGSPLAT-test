---
type: findings
date: 2026-09-13
subject: identity-and-teams
play: play 1 unless it says otherwise
---

# The run surplus, first pass: wrong jerseys, not geometry or cross-team doubles

> **Corrected later:** the run surplus is looked at again; the flagged ids are real men with wrong labels. See [The run surplus, second pass: all six flagged ids are real men](2026-09-13-the-run-surplus-second-pass-all-six-flagged-ids-are-real-men.md).

Moved word for word. [Identity and teams](../identity-and-teams.md) · part 4 of 32 of one long entry · [before](../tracking-and-pairing/2026-09-13-the-snap-deficit-is-recoverable-but-the-principled-gate-is.md) · [after](../tracking-and-pairing/2026-09-13-the-dedupe-fix-half-shipped-half-reverted-then-closed-on-two.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Measured: the run regression is NOT caused by the change, and the census is the broken instrument there
(2026-09-13).** The bodies that window gains under `span fix + across 1.0` come to 41 body-frames over 121
frames -- **0.34 a frame** -- and by the control test most are real men: id 74 for 33 frames at |gap| 1.40 m
with |dy| 1.30 (the same man the snap analysis found), plus ids 38, 54 and 19 for one or two frames each.
Only ids 11 and 25 are copies, 4 frames between them at 0.26 and 0.19 m, inside the control distribution.

The arithmetic that matters: baseline Kansas City in the run window is already **11.79** against a truth of
eleven, so roughly **0.8 phantom Kansas City bodies a frame exist before any change**. Adding 0.34
mostly-real men lifts |KC - 11| from 0.79 to 1.13, which reads as a regression while the render is getting
MORE correct. A census cannot referee a change that adds true bodies to a count that is already too high.

So the run is not a reason to withhold the dedupe fix -- but it is not yet a reason to ship it either,
because the pre-existing surplus is unexplained and could share a cause with the bodies being added. Find
the phantom first: which drawn Kansas City bodies in 340-460 stand within the control's 0.95 m of another
drawn Kansas City body, and whether any id labelled KC is misassigned. Note the surplus is phase-specific --
8.89 at the snap (a deficit), 11.07 over the play, 11.79 in the run -- so it grows as the players spread
out, which is the opposite of what a merged-box fault would do.

**First attempt at that measurement was invalid, in two ways worth recording.** It counted PAIRS of drawn
Kansas City bodies closer than 0.95 m and got 2.31 a frame, which cannot be compared with a 0.79 surplus:
pairs overlap -- (17, 25), (25, 33) and (19, 25) all share id 25 -- and the phantom count is bodies minus
CLUSTERS, not pairs. Second, 0.95 m was the p90 of the CROSS-CAMERA control (the same id seen by both
cameras), which is not a "two different teammates" radius at all; teammates legitimately stand about a metre
apart, so that test declares real players duplicates. It is the 0.6 m clustering artifact from earlier in
this document wearing a different hat. Any cluster radius here has to be one below which two real players
cannot both stand (~0.4-0.5 m), and even then same-team clustering during a run is a weak instrument.

**What does survive: fourteen ids are drawn as Kansas City in the run window.** Nine run near-continuously
(111-121 of 121 frames: ids 3, 5, 9, 12, 37, 11, 25, 38, 17) and five are partial -- 80 (84 frames), 33
(83), 19 (75), 39 (69), 74 (52). With truth at eleven, the surplus rides on the partial ids, which is the
signature of fragments rather than of a threshold.

Two leads, neither yet confirmed:
  - id 39 carries jersey 6 and a roster name that is a DEFENSIVE back. Kansas City has the ball on this
    play, so a safety cannot be on the field; if the roster confirms the position, that is 69 frames of a
    body that should not exist. Verify against the pipeline's roster rather than from memory.
  - id 74's "defence side of the line" flag is an artifact: its mean x is 0.69 m past the line of scrimmage,
    which is where a tight end on the line stands. Not evidence, and not a reason to doubt the footage and
    control-group verdict that id 74 is a real man.

**The run surplus is localised and it is an IDENTITY fault, not a geometry one (2026-09-13).** Counting
clusters rather than pairs: bodies 11.79 a frame, clusters 11.56 at 0.40 m and 11.29 at 0.50 m, so only
~0.2-0.5 of the surplus is one man counted twice and the rest stand genuinely apart. (At 0.95 m clusters
read **9.69**, below truth -- independent proof that radius merges real men and that the earlier pair-based
reading was invalid.) The surplus is not spread across the window either: frames 340-380 read 10-11 bodies,
correct, and it climbs to 13-14 across **390-430**. Two ids carry it: id 39 adds +1.41 bodies a frame when
present and id 80 adds +1.52, against 74 (+0.75), 19 (+0.50) and 33 (+0.26).

Checked against the 2024 roster, those ids' jerseys do not belong on the field:

    id 39  jersey  6  Bryan Cook          DB   -- defence, and Kansas City has the ball
    id 38  jersey 55  Uche / Bozeman      LB   -- defence (Bozeman is practice squad, status DEV)
    id 19  jersey 67  no Kansas City player wore 67 in 2024
    id 80  jersey  0  P80  -- NO jersey was read for this id at all (corrected below)
    id 74  jersey 83  Noah Gray           TE   -- correct
    id 25  jersey 76  Kingsley Suamataia  OL   -- correct
    id  5  jersey 10  Isiah Pacheco       RB   -- correct

**A wrong jersey does not make a body false, and the two failures need separating.** id 38 was validated as
a real man by the control group and the footage; what is wrong there is its identity, not its existence. But
a real body with a wrong TEAM label corrupts the census directly, because the census counts by team -- so
team labelling is now a third suspect instrument, alongside the pair-versus-cluster error and the borrowed
radius. Before trusting any census number by team again, establish how often the team label is wrong.

**Cross-team double-drawing is NOT the explanation, and the census-by-team survives (2026-09-13).** At frame
420 the id-39 cross sat beside Baltimore body id 4, which would mean one man drawn under two team labels --
inflating BOTH counts, matching KC 11.79 and BAL 11.84 both sitting over eleven, and invisible to a dedupe
that never looks at team. Measured over 380-440 it is false: id 39's nearest opposite-team body is **p50
1.89 m** (id 4 is its commonest neighbour but on 23 of 54 frames at ~1.9 m), and id 80's is **p50 3.16 m,
min 3.06 m** -- nowhere near a Baltimore body. The picture was single-frame proximity, not co-location.

Across the whole clip, cross-team pairs closer than 0.30 m are **1.0 %** of 14 397 drawn body-frames and
closer than 0.40 m **1.4 %**. That is not systemic, so every census-by-team figure in this document stands,
**including the snap 8.9 -> 10.8 result**. It also cannot explain a 0.79-a-frame surplus, which would need
~6.7 % of the Kansas City bodies.

What the same probe did find: **id 19's nearest SAME-team body is p50 0.58 m, min 0.17 m** -- inside the
control distribution, so that one is a genuine double. Accounting for the 0.79 surplus so far: same-team
near-duplicates account for ~0.2-0.5 of it (clusters 11.56 at 0.40 m, 11.29 at 0.50 m against 11.79 bodies),
leaving ~0.3-0.5 as bodies standing genuinely apart. The remaining candidate is officials or staff drawn as
players -- a failure mode already recorded on this play, where three officials and a field marker were drawn
as Baltimore players and one got a roster name.

**Where this leaves the dedupe fix.** Its two supporting rulers -- the cross-camera control group (paired ids
agree at p50 0.42 m, so ids 74 and 38 at 1.24-1.44 m with |dy| ~1.19 m are real men) and the footage -- are
both independent of team labels, so neither depends on the census being sound. The run regression is now
explained as a pre-existing census error the fix does not cause. `ONE_VIEW_ACROSS_M` also has a data-driven
justification rather than a census-fitted one: the same man reads <= 0.95 m across cameras, real separate men
read >= 1.19 m, so a radius of 1.0 m sits between the two populations.
