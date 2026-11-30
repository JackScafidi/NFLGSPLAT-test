---
type: findings
date: 2026-09-19
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# v80 rejected; the twin-stretch rule asks both cameras (v81)

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 7 of 8 of one long entry · [before](../identity-and-teams/2026-09-19-thuney-and-the-kansas-city-surplus-named-on-the-film-v78-v79.md) · [after](2026-09-19-the-baltimore-deficit-on-the-film-pocket-vouch-and-centre-fold.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**v80 REJECTED and reverted (03:45 machine clock).** The centre folds (204 and 166 into 17) are true on the film, but the
rulers went the wrong way: live steps 5 -> 11 (139 at 453-457, "handover"), census KC 10.93 -> 10.87, the 12-KC
frames after the snap 44 -> 40 only. What happened: with 17 now the long id through 435-499, the twin-stretch rule
(the shorter-lived of two same-team bodies within 0.4 m loses the stretch) dropped Thuney 139 on 435-442 instead
of the centre 204 on 435-474, and 139's re-entry made the steps. The rule's loser choice is the wound: two
engaged linemen stand 0.4-0.5 m apart on the turf and the depth error pulls them inside 0.4, so whichever is
shorter-lived vanishes for a stretch. The sideline box-overlap gate (TWIN_BOX_IOU_MIN 0.3 / 0.15, A/B on the v80
data: census 0.991 -> 0.981 -> 0.991, steps 11 unchanged) does not separate them either -- a guard and the
centre overlap in the sideline image because they sit at different depths on the same line of sight. Kept
opt-in (None). The fourteenth correction that lost to what it corrected. Restored tracks / keypoints / identity /
pose caches to the v79 state (the .pre_fold.6 and matching .pre08v backups); v79 stays CURRENT BEST. The
right fix is a twin rule that asks the FILM per frame (two boxes, two jersey reads) rather than a distance; until
then the 12-count frames after the snap (395-434) stay.
Restored state re-measured (07l v79r): steps 5, hops 0, census 1.04 (KC 10.88) against v79's 0.99 (KC 10.93) -- the
loader's drop lists match to one frame (204 435-475 vs 435-474), the 11 body-frames of difference sit in the pose
caches restored from the backup taken one remap later; the tables and identity are v79's. Current best stays v79 as
rendered. A two-camera box-overlap gate for the twin-stretch rule (TWIN_BOX_IOU_MIN: any camera seeing the pair's
boxes apart keeps both men -- two engaged linemen overlap in the sideline image but not in the endzone's) is
committed opt-in and under A/B (scratchpad/probe_twinbox_ab.py, None vs 0.3).

**ADOPTED: the twin-stretch rule asks both cameras (04:30 machine clock).** TWIN_BOX_IOU_MIN 0.3: a same-team pair
within 0.4 m is left alone when either camera has boxes for both that overlap less than 0.3. A/B on the v79 data
(scratchpad/probe_twinbox_ab.py): census 1.042 -> 0.920 with steps 5, hops 0, jitter and both ankle rulers
unchanged; the centre 204 is back on 435-475 and 166 keeps 392-409. The sideline-only version had done nothing
(0.991 -> 0.981) because a guard and the centre overlap in that image at different depths; the endzone camera
sees them side by side. Full suite gating the commit; v81 chain (dump, 07l, render, both blends) follows.

**v81 = CURRENT BEST (04:10 machine clock).** diag/play_001_v81_hifi_720.mp4 + _sideline_blend / _sideline_sbs /
_endzone_blend. = v79's data + the two-camera twin gate. Rulers 395-607: steps 5, hops 0, census 0.92 (KC 11.05 /
BAL 10.81), root jitter p90 0.026; the film reader agrees with ball.json. Film checks: diag/catch/line_check_v81.png
(sideline camera, 440/456/472: the engaged line, Kelce 87 and 65 on their players, the centre's cluster whole) and
ez_line_v81.png (endzone camera, 440-500: 62, 52 and 15 on their numbers). Suite 1245 passed, everything pushed.
