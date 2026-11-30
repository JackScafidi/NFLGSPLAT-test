---
type: findings
date: 2026-09-22
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The pre-snap stretch and the Kansas City line, measured on v95

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 5 of 5 of one long entry · [before](2026-09-22-not-a-merge-but-an-id-swap-at-557-v94-v95.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

**Pre-snap stretch (215-394) and the tail, measured on v95 (the user's clip starts at 215; the rulers only score 395-607):**
exactly 11/11 on 107 of 180 pre-snap frames; KC 10 on 39 (holes of 204 at 220-223/256-257, 76 at 225-230, and 234-250
where id 31's man is gone), KC 12-13 on 28 (291-298 and 377-394: 204 within 0.2-0.4 m of the QB and of 17). The
09c audit says: id 82 (264-307) is a WIDE SHORT box (88 x 66 px) -- the centre crouched over the ball -- while 204's
pre-snap sideline track 25 is a standing 160 px man 60 px to its right, i.e. the quarterback under centre; so pre-snap
204 is the QB's second body and the real centre is 82 (whose "vanish 308-393" is the centre disappearing before the
snap). id 31 (222-228, 71 px) is the right guard's early fragment; 76 has no sideline box at 216-262. The tail 608-619
runs KC 9 / BAL 10 (tracks end after the down). Trying STAND_FROM_CLIP_START (stand_still from the clip start, not the
snap) for the pre-snap holes; the QB/centre pre-snap twin and 82 need the film (a crouched centre's box is half a man).
STAND_FROM_CLIP_START measured: the play window unchanged (steps 2 / hops 0 / census 0.183); pre-snap exactly-eleven
frames 107 -> 112 but KC-12 frames 24 -> 62 -- the holds re-draw the pre-snap twins (31 held 25 frames beside the
guard, 204's standing box 73 frames beside the QB). OFF by default; fold the pre-snap twins first (82 = the crouched
centre; 204's pre-snap track 25 = the QB's second body; 31 = the guard's fragment), then re-measure.
Strip `diag/pocket/presnap_centre_qb.png` (sideline 240-370): the man in id 82's crouched box wears 62 -- Thuney, not
the centre -- so 82 is Thuney's PRE-SNAP id (139 takes him from 435); 166 and 191 are further boxes on the same crouched
men (twins), 19 a box on the man below, and 204's pre-snap track 25 is the standing man behind the line. The set
formation is drawn 11/11 on 107 of 180 frames by the formation hold; the rest is this twin soup. Worth one film session
with 09c + 08z --cam --track-id before the snap (fold 139 <- 82, drop 166/191/19 where they double), then re-measure
STAND_FROM_CLIP_START. Low priority against the play itself.

**Pre-snap KC line, read from one table (every KC sideline id near the line 215-394: span, median ground, box h/w):**
by across-position y: 11 Kelce at -5.4 (33 a 5-frame twin), 19 = the left tackle at -3.6 (127 x 108 crouched; 37 takes
him from 370; 166 a second box on him 291-394), 82 = Thuney at -0.8 (69 x 87 crouched; 139 takes him only from 435, so
he VANISHES 308-434 before the snap), 17 = the centre at +0.5 on the ball (82 x 88 crouched), 204's pre-snap track 25 =
the QUARTERBACK standing behind him (160 tall, x -22.5; 80's own box starts at 377), 31 = the right guard's fragment
218-233 (76's own box from 375, his pre-snap body from the endzone), 12 = the right tackle (137 x 121, the guard merged
in), 3 = the right receiver/tight end at +5.0, 5 Pacheco 7 m deep. Fold set under test on `$S/play_copy4`: 80 <- 204's
pre-snap track 25; 204 <- 17; 37 <- 19; 139 <- 82; drop 166's sideline rows to 435, 33, 31. Ships only if the play
window stays 2 / 0 / 0.18 and the pre-snap exactly-eleven count rises.
**Pre-snap fold set REJECTED (measured on the copy):** whole-id folds: play census 0.183 -> 0.286; restricted to 215-394:
0.211 with post-snap stubs of 17/19 drawn as a twelfth Chief 395-440; stubs dropped: 0.286 again, and the pre-snap
stretch collapsed (exactly eleven on 43 of 180 frames, KC 10 on 122; Thuney's 139 now vanishing 223-263 and 308-354).
Cause: the loader's quarterback-under-centre rule holds 80 at the spot he steps back from and names the CENTRE by id
(17); moving 17's rows to 204 and 204's pre-snap track to 80 pulled that rule's anchors out from under it, and the
"centre" it then removed from the QB's spot was the real centre. The pre-snap ids are load-bearing for that rule.
Leave the pre-snap as v95 (107 of 180 frames exactly eleven); if it is ever revisited, read the film per id AND the
qb-under-centre rule's inputs first. Copy discarded. v95 stands.
**STAND_TO_CLIP_END (on):** stand_still runs to the clip's end (down + tail, 615) instead of the down. Play window unchanged
(2 / 0 / 0.183); the tail 608-615 goes from (KC 9, BAL 10) x6, (9, 11) x2 to (9, 11) x6, (10, 12) x2 -- one more Raven on
six frames, a held twin on the last two. Not worth a render on its own; the next render carries it.
