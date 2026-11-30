---
type: findings
date: 2026-09-13
subject: identity-and-teams
play: play 1 unless it says otherwise
---

# The run surplus, second pass: all six flagged ids are real men

Moved word for word. [Identity and teams](../identity-and-teams.md) · part 6 of 32 of one long entry · [before](../tracking-and-pairing/2026-09-13-the-dedupe-fix-half-shipped-half-reverted-then-closed-on-two.md) · [after](../rulers/2026-09-13-where-the-play-ends-and-where-play-1s-body-count-stood.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**The run surplus is an identity fault, and it splits into two faults needing opposite fixes (2026-09-13).**
Of 17 jersey-carrying drawn ids on play 1, 11 are consistent with the play and 6 are not, covering **1798 of
14445 body-frames (12.4 %)**. Kansas City has the ball, so KC ids should carry offensive numbers:

    id 39  KC  jersey  6 = DB (Bryan Cook)      233 frames   nearest body p50 0.60 m, 70 % inside 0.95 -> DUPLICATE
    id 42  BAL jersey 76 = OL (Dalcourt)        196 frames   nearest body p50 0.60 m, 84 % inside      -> DUPLICATE
    id  3  KC  jersey 18 = not on the roster    623 frames   p50 2.72 m,  0 % inside                   -> distinct
    id 38  KC  jersey 55 = LB (Uche/Bozeman)    172 frames   p50 1.47 m, 15 % inside                   -> distinct
    id 78  BAL jersey  4 = WR (Zay Flowers)     167 frames   p50 4.17 m,  0 % inside                   -> distinct
    id 19  KC  jersey 67 = not on the roster    407 frames   p50 1.21 m, 41 % inside                   -> BIMODAL

A wrong jersey does not make a body false: the distinct ones are real men whose LABEL is wrong, and deleting
them would delete players. The two duplicates are extra bodies. Note `dedupe_frames` cannot remove them --
a state the sideline detected that frame is never a duplicate (the 2026-09-08 rule) and these are
sideline-detected -- so whatever fixes this is a different mechanism, not a radius.

**Two corrections to claims I already committed.** id 39 was called "a distinct real body, not a duplicate"
on the strength of the cross-team probe, which measured **frames 380-440 only** (nearest same-team 1.20 m);
over the whole clip it sits 0.60 m from something 70 % of the time. Same id, different window, opposite
answer. And id 19's "distinct" verdict is an artifact of reading a median: p50 1.21 m with 41 % of frames
inside 0.95 m is bimodal, not distinct. Seventh and eighth instances tonight of a number read without its
population.

**None of them is a duplicate: the "count fault" half is wrong and withdrawn (2026-09-13).** Asking WHICH
body each flagged id sits on, rather than how often something is near it:

    id 39  162 close frames  partners id 25 x74 (46 %), 80 x22, 42 x21, 84 x13   -> rotating
    id 42  164 close frames  partners id 25 x43 (26 %), 15 x37, 39 x35, 37 x20   -> rotating
    id 19  166 close frames  partners id 25 x79 (48 %), 33 x39, 20 x24           -> rotating
    id  3    0 close frames  p50 2.72 m from anything                            -> distinct
    id 78    0 close frames  p50 4.17 m from anything                            -> distinct

No twin tracks. The "70 % within 0.95 m" figure measured CONGESTION, not duplication -- id 25 (Suamataia, an
interior lineman) is the commonest neighbour of three different ids because everyone near the pile is near
him. The earlier "DUPLICATE (count fault)" verdict on ids 39 and 42 rested on a proximity share without ever
asking whether the neighbour was the same body, and it is withdrawn. Ninth instance tonight of a number read
without its population.

So all six flagged ids are **real bodies carrying wrong labels**, removing any of them deletes a man, and the
census cannot be improved by removal at all.

**What that sharpens.** id 3 is drawn on **623 of 647 frames** (KC, jersey 18, not on the 2024 roster)
standing p50 2.72 m clear of everyone, and id 19 on **407 frames** (KC, jersey 67, also not on the roster).
A near-permanent body that no roster number matches is the shape of an official or a staff member that
`sideline_dwellers` / `striped_ids` / `behind_the_offence` did not catch -- which would explain the run
surplus better than anything tested tonight, and would be a bounded fix rather than a threshold. The footage
decides it; proximity statistics demonstrably do not.

**The footage kills both remaining explanations: they are all real players (2026-09-13).** id 3 is a Kansas
City man in full uniform in a three-point stance at the line, on two separate frames -- so the "officials the
off-field rules missed" idea is dead, and the biggest flagged id (623 frames) is correctly counted with only
its jersey misread. Detection status settles the rest:

    id 19  drawn 407  detected 380  interpolated 27 (7 %)   frame 500 interpolated
    id 78  drawn 167  detected 167 (100 %)                  frame 500 DETECTED (sideline)
    id  3  drawn 623  detected 622                          frames 400 and 500 detected

**And my "phantom on empty grass" reading was a sampling error.** I cropped id 19 at frame 500 -- one of its
27 interpolated frames, 7 % of its life -- and read it as evidence about the id as a whole. id 78 is 100 %
detected including that frame, so its cross belongs to a real player in the crop (most likely the Baltimore
man above right) with the ground point placed low, not to a body on bare turf. Tenth instance tonight of
sampling the rare case and generalising from it.

So there are no phantoms and nothing to remove: **all six flagged ids are real detected bodies with wrong
labels**, and the count-fault half of the identity thread is dead alongside the officials idea.

**What is left is the one assumption never tested: that truth is eleven in that window.** If the whistle
falls before frame 460, the tail of the "run" window is people walking on -- exactly the error already
corrected once in this document, when the census was scoring 200 frames of aftermath. The end of the play
has never actually been located; it was assumed from the window bounds.
