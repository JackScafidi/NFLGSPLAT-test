---
type: findings
date: 2026-09-24
subject: placement
play: play 1 unless it says otherwise
---

# The rider rule asks the boxes: v106

Moved word for word. [Placement on the field](../placement.md) · part 3 of 6 of one long entry · [before](../pose/2026-09-24-the-vposer-term-in-the-fit-and-pose-ft2-trained-and-gated.md) · [after](../motion/2026-09-24-the-sprinters-jitter-located-v107.md) · [untouched original](../../Archive/findings-2026-09/pose.md)

**06:20 -- the rider rule asks the boxes (timeline.RIDER_BOX_CONT 0.5).** Id 167 = 8 sideline boxes at 411-420,
57-98 % inside KC 76's or BAL 4's boxes (two engaged men), and the distance test read him 0.46-0.67 m from 76:
dropped under the live records' pelvis, kept under ft2's (a 10 cm shift). With the refit placement forced off he
is kept too, so the live verdict was luck. A frame now also counts as riding when the fragment's own sideline box
lies half inside another drawn id's box, either team. Measured: the copy with the ft2 cache census 0.207 -> 0.16
(167 gone), live 0.16 -> 0.16, steps 2 / hops 0 both; the rider list grew by 8, 25, 165 (clip-edge sideline
fragments never drawn) and 23, 158, 177 (moved over from the unreadable-kit rule). Nothing drawn was lost.
PORT: play_001/poses_refit.json <- the copy's poses_refit_lkft2.json (the ft2 two-view + one-view refit on the
live keys; the previous cache saved as poses_refit.json.v105; keypoints_2d_ft2.parquet beside the live table, the
loader keeps keypoints_2d.parquet); chain v106 = v105 tables + this cache + the rider box rule.

**06:40 -- v106 chain (v105 tables + the ft2 refit cache on the live keys + the rider box rule), 07l:** steps 2 /
hops 0 / census 0.16 (KC 11.02, BAL 11.06), planted 11 % of 713 moving frames (v105 12 %), full-clip steps 42 (v105
42). Placement equal to v105; the pose rulers and the film follow from the hifi render and the view locks.
v106 09d (joints_v106, 395-607): hinge jerk 2 (v105 5), trunk 0 (v105 2), sideways legs L 4.6 % / R 3.0 % (v105
6.2 / 3.9; id 5's crouch reads sideways in both, 45 vs 40 frames), arms 7.9 / 9.8 % (football, unchanged).

**07:10 -- v106 = CURRENT BEST, film-checked.** Strips against v105 from the sideline-view render: the sprinter
id 9 410-422 upright with the arms pumping (v105 leaned 60 deg, arms flung back) -- the fine-tune's win, now in
the play; the back id 5 450-462 keeps his crouch behind the quarterback; the receiver 74 at the catch 556-568
reaches up for the ball at 556 and gathers it at 560 (v105 held the arms at the waist); whole scene at 450/500/562
on the film, counts right. Rulers: steps 2 / hops 0 / census 0.16 / planted 11 % (= v105); 09d jerk 2 (5), trunk 0
(2), sideways legs 4.6 / 3.0 % (6.2 / 3.9). Renders: diag/play_001_v106_hifi_720.mp4, _sideline_blend.mp4,
_sideline_sbs.mp4; the endzone view lock finishing. What v106 is: v105 tables + the pose cache from the RETRAINED
per-play 2D detector (pose_ft2: 05n/05f/05p on its keypoints, merged onto the live keys) + the rider rule's box
condition. Not shipped: the VPoser shift (SHIFT off) and the prior inside the fit (measured mixed on ft2 keypoints).
Open: jitter p99 0.245 vs v105 0.185 (the one-view fits' tail); the fine-tune port recipe for the next play
(09g --lo even, 09h, the confidence gate, 05m --out ft table, 05n/05p --keypoints, merge onto the live keys).
v106 endzone blend at 450/500/562 = v105's (depth unchanged; the pile bodies on the film). The jitter p99 rise
(0.185 -> 0.245) is ONE id: the sprinter 9, joint jitter p90 0.135 -> 0.228 with joint speed p90 0.218 -> 0.330
(07l's per-id table); every other id flat or better (3: 0.109 -> 0.112, 17: 0.099 -> 0.103). His arms now pump
(v105 held them flung back, still): fast real motion or a one-view zigzag -- the per-frame wrist trace decides
($S/wrist_trace.py).
Wrist trace 405-425 (per frame, pelvis-relative): v106's arms swing smoothly (left wrist +0.25 -> +0.30 -> +0.14
-> +0.38 m over 20 frames, no zigzag); the jitter spikes are single frames at the FEET (joints 7/8/10/11) in both
versions, and in this window v105 has 12 frames over 0.1 against v106's 4. The sprinter's p90 rise must sit
elsewhere in his run; the whole-run trace is being read ($S/wrist_v10{5,6}_full.log).
**Shift probe on v106 (row-gated, 8-12, sigma 3):** 191 body-frames moved (none fully), mean joint move 0.056 rad;
VPoser p99 10.95 -> 9.42, over-8 share 0.022 -> 0.021, jitter p99 0.245 -> 0.268 (worse); the tail is the sprinter
alone (per-id p90 13.9 -> 10.8; 395-397 at 18 = his stance at the snap, 441 at 16). SHIFT stays OFF: with the
fine-tuned fit the prior has nothing left to correct that the film would notice, and it costs jitter.
