---
type: findings
date: 2026-09-21
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The left of the KC line: two men, four crossed ids, and a fold per camera (v89)

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

## 2026-09-21 (02:40): the left of the KC line -- two men, four crossed ids, and a fold per camera (v89)

KC read 12 on 54 play frames of v88; the closest pairs were 205/211, 37/211, 211/157, 139/204 (the lock's projection
beside Thuney) and 80/204. The film (`diag/pocket/sl_37_early.png`, `sl_37_hole.png`, `sl_211_205.png`): two linemen on
the left of the line carry four ids that CROSS at 523 -- man A is 37 to 523, then 211, then 205 from 574; man B is 211
to 522, then 157 from 529, then 37 from 574. First attempt, four whole-id folds (157 <- 37 from 574, 157 <- 211 to 522,
37 <- 211 from 523, 37 <- 205 from 574): steps 5 -> 2, census 1.02 -> 0.94, A one id -- but man B vanished 501-547: a
global id is one sideline track joined to one endzone track, and 211's endzone track (25) had stayed on B from 500 to
610 while its sideline track walked onto A at 523, so "211 from 523 into 37" dragged B's endzone rows onto A, and B's
own sideline boxes there are six. Restored to before the second fold (backups .pre_fold.25 / .pre08v.14 / .18) and
08z got --cam / --track-id (fold_ids: one camera's rows, or one camera track's rows, of the dropped ids; keypoints and
poses follow through the (cam, frame, track_id) join): 157 <- 37 --cam endzone --track-id 25 (B's endzone track back
to B), 157 <- 211 (B's early sideline rows). Commit 8d46c64.

**Result on the play window:** A (37) drawn 395-637 as one id; live steps 5 -> 2 (157's three steps at 553-556 were the
crossed ids), hops 0, census 1.023 -> 0.944. Man B is drawn 500 and 547-637 and NOT 501-546: the sideline has six boxes
on him there, his endzone track starts at 532 and the loader's hole rule drops the middle of a 46-frame hole. Before
today he read as drawn on those frames only because 211's sideline track had walked onto A -- a ghost twin of A, not
B. The honest count shows the gap; the fix is the same as the centre's (a re-detection at 2560 px on those frames
with 03e, then a fold) and is the next step for this man. v89 chain launched.

**Man B's gap re-detected, nothing found (03:05).** 03e on the sideline 496-550 at 2560 px, conf 0.25: 0 candidates with
the duplicate test at IoU 0.15, 6 single-frame candidates at IoU 0.45, no run of 8. YOLO does not separate him from the
pile there either (his six existing boxes on those frames are what it sees). A detection hole in both cameras, like
BAL 1's; the honest count stands.

**v89 rendered (03:40 machine clock): `diag/play_001_v89_hifi_720.mp4` + `_sideline_blend` / `_sideline_sbs` / `_endzone_blend`.
CURRENT BEST by the rulers.** 07l on 395-607: live steps 2 (from 5), hops 0, census 0.94 (KC 11.12 / BAL 10.60). Tables and
pose caches snapshotted as `*.v89`; the Film Room republished on v89 (Version 4). Film check of the left of the line in
`diag/pocket/left_v89_check.png` (500-600).
Read: the left of the line matches the film at every strip frame 500-600 (man A engaged with his rusher through 600, man B
drawn from 547, BAL 14 / 21 and the right-edge pair in place). Remaining honest gaps: man B 501-546, BAL id 1 after 434.
