---
type: findings
date: 2026-09-17
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# Box twins, an official drawn as a Raven, and the despike (v56, v57)

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 5 of 8 of one long entry · [before](../placement/2026-09-17-the-real-baseline-the-hole-hold-v55-and-a-gait-threshold.md) · [after](../motion/2026-09-18-lying-frame-smoothing-and-the-pre-snap-join-window-v58.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Box twins, measured and left opt-in (23:00).** timeline.box_twin_frames (same-team drawn ids whose
sideline boxes overlap IoU >= 0.6 on 8+ consecutive frames; the id with fewer sideline boxes loses
them), load_play_timeline(box_twin_iou=). Of the strong pairs, 61/64 and 46/56 are bench people at
the boundary (never drawn: diag/boxtwins/player_61_f578.jpg), so the rule reached 74 body-frames
whole play: 27 at 129-150, 195 at 181-205, 170 at 598-605, 198 at 489-509 (the ghost's sideline
track on 40's man). Live window 393-660: KC 11.10 -> 11.07, BAL 11.38 -> 11.31, exactly 11/11 34 ->
35, BAL >= 12 115 -> 109, pile pairs 18 -> 16 (289 -> 261 frames), hops 23 -> 25, steps > 0.25
97 -> 94. Real duplicates, a handful of frames, and two hops bought by the gaps it leaves.
BOX_TWIN_IOU = None (off); test in tests/test_timeline.py.

**An official drawn as a Baltimore player (23:20).** The small black figure at the top of v55's
615-633 is id 70: on the boundary line at the LOS for its whole 28-frame life (|y| 23.5-24.4,
x -25..-24, 611-638, kit margin -0.31, no jersey, no role), drawn 20 yards behind the play in its
fitted black-and-white appearance. The dweller rule's line was 23.5 m and 70 straddles it.
SIDELINE_M -> 23.0 (offfield_rule): among every id the v53 timeline draws, 70 is the only one with
half its frames beyond 23.0 (every roster-named player stays under 6 m median, none past 23.5).

**Despike (23:30): a median of the +-2 neighbours BEFORE the position Gaussian.** The hops the
rulers count on the live window are single-frame spikes the Gaussian spreads into a hop; a
median sees a spike as the odd one out and a real cut (every later frame moves the same way) as the
trend. timeline.despike_xy (excess DESPIKE_M, symmetric window only, holes left alone), applied in
build_timeline before smooth_xy; knob despike_m on load_play_timeline. Live window 393-660: hops 23
-> 2 (0.15) / 2 (0.25), steps > 0.25 m/frame 97 -> 63 / 65, handovers 4 -> 0, root jitter p90
0.050 -> 0.032 / 0.035; the two left: 79 at 544 (0.36 m) and 194 at 503. Second ruler (the bodies'
hips against their own sideline keypoints, off vs 0.15) below.
Second ruler (23:40): 3024 drawn body-frames with hip keypoints on 393-660, hips vs own keypoints:
off p50 7.3 / p90 16.0 / p99 40.0 px, 70 over 30 px; despike 0.15: 7.3 / 16.2 / 40.3, 68 over 30.
The spikes go and the bodies stay on their keypoints. **DESPIKE_M = 0.15 ships**; v57 carries it
with the dweller line.

**v56 delivered (23:50): diag/play_001_v56_hifi_720.mp4 = v55 + the hole hold.** Sheets as v55. But
id 37's strip (scratchpad/review_v56/strips/render_37_f558.png) flickers: absent 558, drawn 562-568,
absent 570, drawn from 574. Per frame in the current timeline: absent 545-559, drawn 560-568 on
endzone-only views with steps 0.30-0.46 m/frame, absent 569-573, sideline from 574. The hole is 29
frames; the hold moved the frames within reach 8 of the end (566-573) onto the sideline's line and
left 560-565 at the endzone's spot two metres away, so the glide moved rather than went, and the
held frames near the join were then deduped against the man's other id. Fix: in a long hole the
frames beyond reach of BOTH ends are left out (they were the endzone's blind depth with nothing to
hold to). v57 (launched 23:45, despike + dweller line) predates this; v58 carries it.
Measured (00:05, with the despike in): 110 held + 28 left out; live window hops 2, steps > 0.25
m/frame 63 -> 55, handovers 0, KC 11.10 -> 10.98 (the 28 blind frames), BAL 11.31; id 37 absent
until the sideline resumes at 574 and steady after (0.03 m/frame): no glide, no flicker. Ships;
v58 carries it after v57.

**Where the live joint jitter is (00:20).** 07l's "jitter p99 0.58" on 393-660 was measured WITH
the gait: the synthetic legs swing, and that swing is most of the p99 (the 09-16 note already had
0.263 for gait swings). Without the gait, the worst ids by 07l read: 212 p90 0.008, 206 0.000 (nothing
there), 185 0.10, 184 0.43 (the diving tackler at 655-658, interpolated between sparse records),
79 and 5 0.2 at 536-541 (a throw-side arm, real), and 66 0.84 at 581-582 -- a DEFAULT-POSED body
(no fit at all; 66 at 576-607 and 194 at 467-509 are the two on the play) whose heading comes from
its motion and started at the fallback 0 deg until the motion gate opened, then turned 104 deg in
one frame. Across the worst ids the jitter does not sit at view switches (p90 0.032 there vs 0.080
elsewhere) nor differ between record and interpolated frames (0.072 vs 0.081).
Fix: timeline.yaw_from_motion backfills the frames before the first known heading with it and
smooths the heading circularly over 5 frames (YAW_SMOOTH). Test added. Numbers below.
Measured (00:30): id 66 jitter max 0.84 -> 0.08, p90 0.21 -> 0.07; 194 unchanged (0.01). Ships;
v58 (queued behind v57) carries the long-hole fix and this.

**Box twins re-measured with the despike in, and SHIPPED (00:45).** Same rule, same pairs, live
window 393-660: KC 10.98 -> 10.95, BAL 11.31 -> 11.21, exactly 11/11 37 -> 41, BAL >= 12 109 -> 100,
pile pairs 18 -> 16 (285 -> 251 frames), hops 2 -> 2, steps > 0.25 55 -> 53; 82 body-frames left out
whole play (194 490-497 and 198 489-509 on 40's man, 170 598-605, 27 and 195 pre-clip). The two
hops it cost at 23:00 were spikes the despike now removes. BOX_TWIN_IOU = 0.6.

**v57 delivered (01:05): diag/play_001_v57_hifi_720.mp4 = v56 + the despike + the dweller line.** Id 70
(the official) absent on 611-638 (strip); 76 stays with the pile at 628-646 instead of sliding off
it; sheets as v56 otherwise. v58 (long-hole middles out, heading backfill, box twins) rendering.
