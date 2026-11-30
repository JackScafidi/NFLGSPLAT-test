---
type: findings
date: 2026-09-16
subject: pose
play: play 1 unless it says otherwise
---

# Refit C, two-view with hard hinges, wins: v47 ships

Moved word for word. [Pose](../pose.md) · part 15 of 32 of one long entry · [before](../tracking-and-pairing/2026-09-15-pairing-by-formation-position-is-what-08r-does.md) · [after](../rulers/2026-09-16-bodies-per-sideline-box-the-pile-counted-without-a-radius.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Refit C, two-view + hard hinges, WINS at the timeline's placement (2026-09-15 21:18, last result
before shutdown).** Eight worst ids, live window, bodies at the timeline's xy, both cameras:

    shipped (pre_hard)   hinges 6.4 % / 23.0 %   joint jit p90 0.341   root p90 0.0219   endzone lower 16.4 / 32.1   sideline limbs 16.7 / 33.2
    hard1 one-view       hinges 0.0 % /  3.7 %   joint jit p90 0.271   root p90 0.0334   endzone lower 52.5 / 70.1   sideline limbs 10.2 / 18.9
    C two-view ez0.3     hinges 0.0 % /  2.0 %   joint jit p90 0.204   root p90 0.0174   endzone lower 20.0 / 28.7   sideline limbs  9.5 / 20.7

With the endzone in the objective the bound stops laying legs along the sideline ray: joint jitter
-40 %, root jitter -20 %, sideline limbs -7 px, endzone p90 -3.4 px, for +3.6 px on the endzone p50
(inside the endzone keypoint noise on 60-px bodies). Ship it. hard_hinges stays default on.

**v47 = the whole play refitted two-view (endzone 0.3) with hard hinges (2026-09-16 01:50; 96 min,
2244 two-view frames on 29 players at sideline 2.5 / endzone 12.1 px, 2865 one-view records on 65).**
Against v45 on the timeline: joints p90 0.102 -> 0.090, p99 0.69 -> 0.44, speed p90 0.152 -> 0.127;
root jitter live p90 0.0137 -> 0.0128, p99 0.097 -> 0.081; census 1.66 -> 1.65; hinges 0 / 0; live
steps 9 -> 11 and whole clip 150 -> 154, every new one on fragment 162 (root jitter p90 0.30 -- the
26-frame tail of track 19 that sits 0.07-0.6 m from id 165/196/204 and the ankle-ray twin test cannot
see). Ships if the cross-view scorer agrees (running); 162 is the next thing to remove, not a reason
to hold the cache.

A "short fragment riding another body" rule was measured for 162 and found nothing to drop: at
<= 40 drawn frames, nearest same-team body under 0.6 m on >= 70 % of frames, no id qualifies (162: 53 %,
median 0.57 m to id 11; 39, 153, 167: 0-38 %). Loosening it to catch 162 alone is a rule for one id.
Not built. (scratch probe_short_fragments.py)

**v47 SHIPS (2026-09-16 02:25).** The full two-view cache reproduces C's cross-view numbers on the
worst ids exactly (hinges 0 / 2.0 %, joint jit p90 0.204, root 0.0174, endzone lower 20.0 / 28.7,
sideline limbs 9.5 / 20.7). poses_refit.json = the two-view hard-hinge cache (v45's kept as
.pre_twoview); the pipeline's ENDZONE_WEIGHT default is 0.3; render v43 = report v47.

**Handover level-match REJECTED (2026-09-16 02:30).** Shifting each endzone-only run by the
(sideline - endzone) offset at its join (62 runs, 415 frames; blended when both ends touch): whole-clip
steps 154 -> 154 (handovers 11 -> 7), live 11 -> 12, root p90 0.0257 -> 0.0267, census 1.65, and the
shifted bodies' endzone lower-joint reprojection p90 60 -> 92 px -- the run leaves the endzone's own
view of the man to meet the sideline. The handover jump is the two cameras' honest disagreement; a
constant shift trades a step for a wrong placement. (scratch probe_handover_level.py)
