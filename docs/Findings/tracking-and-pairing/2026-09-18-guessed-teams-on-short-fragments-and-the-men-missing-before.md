---
type: findings
date: 2026-09-18
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# Guessed teams on short fragments, and the men missing before the snap (v60)

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 7 of 8 of one long entry · [before](../motion/2026-09-18-lying-frame-smoothing-and-the-pre-snap-join-window-v58.md) · [after](2026-09-18-the-quarterback-is-five-ids-and-none-of-them-covers-the-snap.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Short fragments with an unreadable kit wear a guessed team (03:10).** Footage strips
(diag/fragments_v59/): 201 (26 frames, kit margin -0.05, no jersey, no role) is a white skeleton
standing on Kansas City linemen's legs; 177 (36 frames, -0.10) the same on the lineman beside the
Baltimore rusher; 75 (49 frames, -0.30) is a real man. Rule (timeline.unreadable_kit_ids, WEAK_KIT_MARGIN
0.2, at most RIDER_MAX_FRAMES 40 frames, and identity gave the id neither a jersey nor a role): left
out. Live window: drops 23, 67, 158, 177, 201 (106 body-frames); KC 10.95 -> 10.86, BAL 11.21 ->
10.98, exactly 11/11 41 -> 49, BAL >= 12 100 -> 60, pile pairs 16 -> 15, hops 2, steps 53. Ships;
v60 carries it (v59 had loaded its timeline).
75's strip (03:15, diag/fragments_v59/player_75_f528.jpg) is NOT a real man after all: a white
skeleton on a red Kansas City player for 528-584, kit margin -0.30 -- under the kit module's own
carry bar (KIT_MARGIN 0.4, |margin| below it = unknown) but over this rule's 0.2, and 49 frames
against the 40-frame limit. Measuring 0.4 and 60 next, with strips of the ids they would add
(186 KC 47 frames -0.07; 66 KC 32 frames 0.23, the default-posed runner).
Measured (03:35): 0.2/40 (shipped) KC 10.86 / BAL 10.98, exactly 11/11 49; 0.4/40 drops 8, 66, 71,
185 as well (213 body-frames): KC 10.60, exactly 49 -> 44, and 66's strip shows a real red man under
the skeleton; 0.4/60 adds 75: BAL 10.79, exactly 45. The kit module's bar is too greedy here:
0.2/40 stays, 75 remains a known wrong-team fragment (49 frames).

**The 53 steps over 0.25 m/frame left on the play are real men sliding, not switches (03:55).**
Worst: 185 at 650-657 (0.33-0.40 for eight frames) is a Kansas City receiver sprinting along the
sideline with the skeleton on him throughout (diag/steps_v59/player_185_f639.jpg) -- his placement
slides three metres while he runs; 79 at 543-544 is the scrambling quarterback with a two-frame
jump. A rule for runs of impossible steps (timeline.impossible_runs, 0.2 m/frame for 4+ frames,
drop the frames) measured: steps 53 -> 3 and hops 2 -> 1, but 97 body-frames of ten ids go (5, 28,
38, 71, 78, 79, 157, 180, 185, 212), KC 10.86 -> 10.66, BAL 10.98 -> 10.82, exactly 11/11 49 -> 47:
it empties real bodies at the end of the play, where the camera pans and the depth is worst.
IMPOSSIBLE_M = None (opt-in). The slides themselves are a placement-depth problem for a later day.

**v59 delivered (04:10): diag/play_001_v59_hifi_720.mp4 = v58 + the lying-frame smoothing + the pre-snap
join window.** The tackler 184 stays prone 640-660 (scratchpad/review_v59/strips/render_184_f640.png),
the second Baltimore man 28 arrives lying at 654; sheets as v58. v60 (unreadable-kit fragments out)
next.

**Before the snap Kansas City has nine or ten men, and the quarterback is one of the missing (04:40).**
Census on 213-383 (the clip's first three seconds): KC 9.64 / BAL 11.00, exactly 11/11 on 32 of 171
frames, KC <= 10 on 132. The zoomed both-camera overlay at 260 (diag/presnap_v60/formation_260_zoom.jpg)
shows Mahomes (15) behind the centre with endzone keypoints and no body: the sideline camera sees
him on five frames (id 33, role QB, 281-288) behind the line, and his endzone-only ids are dropped
as ghosts because the spot is inside the sideline image. The line itself is drawn by fragments
that come and go (19, 31, 82, 166; 82 drawn 300-307) while every man stands still.
Rule tried: formation_hold (endzone_only_rule) -- a man whose pre-snap sideline points stay within
still_m of their median is drawn there from the clip start to snap-10 wherever the sideline missed
him. First cut (0.3 m): KC 9.64 -> 10.04 (33 held 166 frames: the QB), but BAL 11.00 -> 12.05 --
fragment 32, a rider on another man, held for 152 frames became a long duplicate the rider rule
no longer sees. Keeping the endzone-only ids on top added nothing (10.08 / 12.24, pops 14 -> 28).
Second cut: only an EMPTY spot is filled (no sideline body within 0.8 m that frame). Numbers below.
Measured (04:50): empty-spot hold at 0.3 / 0.5 m: KC 9.64 -> 9.64 (the QB's spot is 0.7 m behind the
centre, never "empty"), BAL 11.00 -> 11.79 (32, 34, 36, 171 still extended: fragments a metre from
the men they double), exactly 11/11 32 -> 0. REJECTED both ways; FORMATION_STILL_M = None (the code
stays as the measured alternative). The pre-snap deficit is the quarterback occluded from the
sideline plus a line drawn by fragments, and the honest fix is in identity/pairing (an endzone-only
id at the spot the roles call the QB's, paired to 33's five frames), not in the timeline.

**v60 delivered (05:15): diag/play_001_v60_hifi_720.mp4 = v59 + short unreadable-kit fragments out.
This is the current best.** 07l on 393-660 with the gait (play_001_v60_plausibility.json): steps >
0.25 m/frame 53 (0 handovers), hops 2, planted 17 % of 1069 moving body-frames, census 2.06 (KC
10.86, BAL 10.98), joints jitter p50 0.023 / p90 0.135 / p99 0.39 (54 ids). Against 21:30's
baseline on the same window: steps 114, hops 25, handovers 7, planted 13 %, census 2.55, jitter
p99 0.58. Side by side for the video verdict: diag/play_001_v53_vs_v60_snap.mp4 (timeline 393-513,
the snap to the throw; v53 left, v60 right; v53 is the last render the user was shown, cut at 513).

**Where play 1 stands (05:20).** Shipped tonight, each on a ruler and a strip: the crowd-motion snap
and clip end; the span-edge hold (per frame before the snap when the join is at the snap, the join
jump otherwise); the hole hold with long-hole middles out; the despike; the dweller line at 23.0;
the heading backfill; box twins; the lying-frame pose smoothing; unreadable-kit fragments out.
Measured and left opt-in: the lying fit prior, the jog-band gait, box containment, pre-snap
hold-at-join, impossible-speed runs, the formation hold, the 0.4 kit bar. Open, in order of what
the viewer sees: Kansas City is nine or ten men before the snap (the quarterback occluded from the
sideline, the line drawn by fragments -- identity/pairing work, not the timeline); real men slide
at the end of the play where the camera pans (53 steps over 0.25 m/frame); two ids on one lineman
by depth (37/166); 75, a 49-frame wrong-team fragment.
