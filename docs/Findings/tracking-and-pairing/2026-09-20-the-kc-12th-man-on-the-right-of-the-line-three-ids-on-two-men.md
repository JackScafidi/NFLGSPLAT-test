---
type: findings
date: 2026-09-20
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The KC 12th man on the right of the line: three ids on two men, folded on the film (v86)

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

## 2026-09-20 (00:30): the KC 12th man on the right of the line -- three ids on two men, folded on the film (v86)

**The ruler, made honest first.** timeline.vanishings counted every frame after a track's end with no same-team body
within 0.6 m of the last spot; most were re-identifications (6 -> 78, 15 -> 168, 9 -> 77 overlapping 4 frames,
198 -> 206 placed 1.5-2 m apart by the two cameras). A same-team id born within 5 frames of the end whose first body
stands within 2.0 m of the last spot is now a succession (VANISH_SUCCESSOR_REACH / _M): end frames on v85 667 -> 301.
The worst list now leads with BAL 1 (walks off, nobody takes over), 40 (goes on as the OLD id 198 -- no birth test sees
it) and the centre's 166 after 568 (real). Commit bcb5f43.

**KC over 11 on 75 of the 213 play frames (v85).** On those frames the closest same-team pairs are 49/76 (0.1-0.5 m),
38/76, 38/49, 12/49, 205/211, 157/211. The film (`diag/pocket/sl_right_cluster.png`, `sl_38_early.png`): jersey 65
(Trey Smith, RG) is drawn as 38 (375-479 on the sideline, 125-471 on the endzone), then 76 (480-647) AND 49 (551-563);
jersey 74 (the right tackle) is 12 (505-577) and then 49 (569-620, box IoU 0.69 with 12's). So 49 is a third id
hopping between two men, and 38 is 76's earlier name.
- The sideline box-twin gate (BOX_TWIN_IOU 0.6 -> 0.45 / 0.35, probe_boxtwin_ab2.py): never touches 49 (its overlap
  with 76 hovers at 0.34-0.40 while 76 is absent 563-575, so no run of 8), and at 0.35 it starts eating engaged
  neighbours (139 at 475-485, 84 at 577-587): census 1.009 -> 0.986, 49 untouched. Rejected.
- Folds on the film's say-so (08z; backups .pre_fold.14/15/16): 38 and 49 into 76 on 480-563, 49 into 12 on 564-620,
  then all of 38 into 76 (its 375-479 sideline rows are jersey 65 too -- the first partial fold left 38 ending at 486
  and the ruler read a 121-frame false vanishing). Result on the play window: census 1.009 -> 0.887, steps 5, hops 0,
  vanish holes 5/87 -> 4/82, end frames 301 unchanged; 76 drawn 395-637, 12 395-620, 49 only after the play.
  08v carried 50 fused and 17 sideline posed frames to 76. v86 chain launched; film check of the right side next.

**The Raven on the right side of the line: one man under three ids (01:15).** Jersey crops (`diag/pocket/jersey_1_40_198_206.png`)
and the box strip after BAL 1's last box (`sl_1_after.png`): the Raven engaged with jerseys 74/65 from ~445 is id 40, then
198 from 483 (two boxes on him 483-484, 40 going on by endzone rows alone to 526) and 206 from 555/571 -- one man. A
RETRACTION of my first reading: he is NOT BAL 1 re-identified; 1 is another Raven (blocked by Noah Gray at the line at
412-420) who is genuinely unboxed after 434 -- a real vanishing still open. Folds on the film's say-so (backups .pre_fold.17/18):
198 into 40 on 483-660, 206 into 40 on 555-660. 40 drawn 414-592 as one id; steps 5, hops 0; vanish end frames 301 -> 256
(the false ends of 40/198/206 gone); census 0.887 -> 0.948 -- the 483-526 ghost (40 by the endzone plus 198 by the sideline,
two bodies on one man) leaves, and with BAL 1 still missing the count drops to 10 there: the census cannot judge a ghost's
removal while a real man is missing, the film can. v86 chain relaunched on these tables (the first launch was stopped at
its first stage to fold first, so the render and the blends share one state).

**v86 rendered and film-checked (01:50 machine clock): `diag/play_001_v86_hifi_720.mp4` + `_sideline_blend` / `_sideline_sbs` /
`_endzone_blend`. CURRENT BEST.** 07l on 395-607: steps 5, hops 0, census 0.95 (KC 11.25 / BAL 10.85; v85 1.01 with KC 11.37).
Film vs render on the right of the line (`diag/pocket/right_v86_check.png`, 440-590): jerseys 65 and 74 and the Raven on them
drawn as one body each at every checked frame, no double on 65 (the 49/76 twin) and one Raven (40) through 592. Tables
snapshotted as `*.v86` (tracks, keypoints, identity, poses_refit, poses_sideline). Lead for BAL 1 (unboxed after 434): the
wide strip `diag/pocket/sl_1_wide.png` shows a fragment id 153 near him at 434 and 460 -- one of the short fragments the rider
rule drops as riding another body (Noah Gray's, who blocks him); if 153's boxes are his, a fold 153 -> 1 draws him on.

**BAL 1's lead is dead (02:05).** Fragment 153 is six sideline boxes (433-434, 457-460) on team T1 with an unreadable kit, not
the Raven; BAL 1 has no box in either camera after 434 (endzone 376-384 only). A detection hole -- the sideline detector
losing a man Noah Gray blocks, then nothing on him for 173 frames -- open item (1). Pose rulers v81 -> v86 (07l, live):
root jitter p90 0.0261 -> 0.0261, joints jitter p90 0.1095 -> 0.1126, p99 0.364 -> 0.380 (37 ids from 41 after the
folds); the catch strip (review_v86/strips/render_ball_f556.png) reads as v81: the ball to the receiver at 560-562, the
tacklers on him from 564.
