---
type: findings
date: 2026-09-17
subject: placement
play: play 1 unless it says otherwise
---

# The real baseline, the hole hold (v55), and a gait threshold denied

Moved word for word. [Placement on the field](../placement.md) · part 4 of 8 of one long entry · [before](2026-09-17-bodies-on-the-ground-box-containment-the-snap-aware-hold.md) · [after](../tracking-and-pairing/2026-09-17-box-twins-an-official-drawn-as-a-raven-and-the-despike-v56-v57.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**The real baseline (21:30): 07l on the live window 393-660 (play_001_v55_plausibility.json,
the v54/v55 timeline).** steps > 0.25 m/frame live 114 (handovers 7), > 0.6 none; hops live 25 (the
old window said 4-5); skating: planted 13 % of 1207 moving body-frames (a runner plants ~50 %);
census live 2.55 (KC 11.04, BAL 11.49); joints (57 ids) jitter p50 0.026, p90 0.156, p99 0.58.
Every "floor" claimed on 300-460/483 was two-thirds pre-snap; the play itself has 25 hops and a
p99 joint jitter of 0.58 m/frame^2. This is the number to beat from here. 07l's window now comes
from play_end.json (a str/Path slip fixed 21:25).

**Hole hold (22:05): endzone-filled holes inside a sideline span follow the sideline's own line.**
The span rule holds a span's edges; inside a span the hole rule (HOLE_REACH 8) draws endzone-placed
frames, and the endzone's ground point is poor along the field: id 37 at 569-576 stepped 0.42-0.44 m
a frame for five frames -- the footage strip (diag/live_v55/player_37_f558.jpg) has him drawn on the
lineman two metres LEFT of the man the sideline resumes on at 573, who stood there throughout.
Rule (endzone_only_rule.hold_holes, HOLE_HOLD_M 0.8): a hole frame farther than 0.8 m from the
sideline's line between the hole's ends (holes up to 17 frames) or from the nearer end's point
carried at the sideline's own velocity over 4 frames (longer holes, the frames within reach 8 of an
end) takes that line. Live window 393-660: 110 frames held (median 1.31 m off, max 3.69); hops 25
-> 23, steps > 0.25 m/frame 114 -> 97, handovers 7 -> 4, KC 11.04 -> 11.10, BAL 11.49 -> 11.38; 37's
run of 0.4 m steps -> 0.03 (one 0.47/0.48 pair remains where the two ends' extrapolations meet
mid-hole). Shipped; v56 carries it.

**v55 delivered (22:35): diag/play_001_v55_hifi_720.mp4 = v54 + the snap-aware hold (id 40's pre-snap
phantom gone; 74's off-line pre-snap stretch gone).** Sheets over the live play at 6-frame steps
(scratchpad/review_v55/sheet_a.png 393-525, sheet_b.png 531-660): the line fires, the pocket holds
to ~520, routes to 600, the tackle at 639-657 with the tackler prone. Nothing standing alone on the
turf. A small black-clad figure deep at the top of 615-633 (an official or a teamless body) to check.

**Gait threshold re-tested on the real window, DENIED again (22:30, scratch probe_gait_runm).** RUN_M
0.08 (shipped): gait on 2135 body-frames, planted 14.2 %, ratio p50 0.79; 0.06: 3205, 18.5 %, 0.76;
0.05: 3860, 18.2 %, 0.78. Four points of planting for a thousand body-frames of synthetic legs on
bodies whose keypoints carry a jog (the 16:05 reprojection cost, 13 px, is unchanged by the window).
RUN_M stays 0.08.

**Next: the sideline's own double tracks.** Same-team id pairs whose SIDELINE boxes coincide (IoU
>= 0.6) on 8+ live frames -- one man, two tracker ids; the memory's "never by boxes" was about
engaged linemen at IoU ~0.4, these are 0.85-0.97 at the p90: 40-198 (27 frames 483-522: the
ghost's sideline track sits on 40's man), 61-64 (BAL, 27, p90 0.95), 197-186 (KC, 14, 0.96), 194-40
(13, 0.93), 12-170 (9, 0.87), 46-56 (9, 0.97), 194-198 (8, 0.85), 211-205 (14, 0.69). Footage strips
of 61/64 and 197/186 next, then a box-twin rule A/B on the live census.
