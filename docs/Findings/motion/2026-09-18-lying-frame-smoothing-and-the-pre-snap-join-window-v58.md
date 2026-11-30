---
type: findings
date: 2026-09-18
subject: motion
play: play 1 unless it says otherwise
---

# Lying-frame smoothing and the pre-snap join window (v58)

Moved word for word. [Motion and smoothness](../motion.md) · part 6 of 8 of one long entry · [before](../tracking-and-pairing/2026-09-17-box-twins-an-official-drawn-as-a-raven-and-the-despike-v56-v57.md) · [after](../tracking-and-pairing/2026-09-18-guessed-teams-on-short-fragments-and-the-men-missing-before.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Bodies on the ground flail between sparse records: a wider pose Gaussian on lying frames (01:30).**
The one real flail left on the play was the diving tackler 184 at 655-658 (joint acceleration p90
0.43 m/frame^2, records on 7 of 19 frames). timeline.build_timeline: frames the box calls lying
(lying_frames, aspect 0.7) take the pose Gaussian at LYING_SIGMA_MULT x sigma, blended in over
LYING_BLEND 3 frames either side of a lying run. Without the blend, swapping the values on the
lying frames alone made a seam: id 1's isolated lying frames went p90 0.08 -> 0.55. With it, on
393-660 (55 lying body-frames, ids 1/28/34/35/36/55/82/184/206): lying p90 0.189 -> 0.079 (x3) /
0.031 (x5); 184 0.42 -> 0.09 / 0.03; 28 0.19 -> 0.02 / 0.04; 1 0.08 -> 0.15 / 0.19; all-frames p99
0.105 -> 0.098. LYING_SIGMA_MULT = 3.0 ships (the seam cost on 1 is the reason not 5). Footage strip
of 184 with it: diag/lying_smooth/player_184_f646.jpg.
The tackler's footage strip with the smoothing (01:40, diag/lying_smooth/player_184_f646.jpg): the
skeleton lies along the man from 646 to 660 -- he no longer rises at 654-658. v59 (queued behind
v58) carries it.

**Pre-snap per-frame hold only when the join is at the snap (01:55).** A join deep in the play is
where a man who has since run stands, and says nothing about where he stood set: 74 (join at
snap+28, 1.14 m off) and 164 were real linemen dropped for the whole pre-snap. PRESNAP_JOIN_MAX 10:
the per-frame test applies when the join is within 10 frames of the snap (40's phantom joins at
snap+5 and stays caught: 1 frame on 360-397), otherwise only the same-body test stands. Measured
on 300-483: KC pre-snap 10.32 -> 10.37, exactly 11/11 69 -> 68, BAL >= 12 33 -> 35, pile pairs 9,
hops 2 (0 live). A wash in numbers -- 74's pre-snap frames were mostly the OLD rule's (a sideline
body within 1.2 m in the line) -- kept because it is the right question to ask. Tests updated.

**v58 delivered (02:20): diag/play_001_v58_hifi_720.mp4 = v57 + long-hole middles out + heading
backfill + box twins.** Id 37's strip: absent 558-570, present from 574, no flicker, no glide
(scratchpad/review_v58/strips/render_37_f558.png); sheets as v57. v59 (lying-frame smoothing,
pre-snap join window) next.

**The evening against the 21:30 baseline (02:45), 07l on 393-660 with the gait, v59's timeline
(play_001_v59_plausibility.json):** steps > 0.25 m/frame 114 -> 53, hops 25 -> 2, handovers 7 -> 0,
skating planted 13 -> 17 %, census 2.55 -> 2.13 (KC 11.04 -> 10.95, BAL 11.49 -> 11.21), joints
jitter p50 0.026 -> 0.023, p90 0.156 -> 0.136, p99 0.58 -> 0.39 (the p99 is the gait's leg swing).
What did it: the despike (hops), the span/hole holds (steps, handovers), box twins and the dweller
line (census), the lying-frame smoothing and the heading backfill (jitter). What is left on the
play: two hops (79 at 544, 194 at 503), BAL +0.2 from fragments (201/177/75, strips in
diag/fragments_v59/), KC -0.05, the pile depth of 37/166.
