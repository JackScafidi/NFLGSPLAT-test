---
type: findings
date: 2026-09-08
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# V21: a wrong pair sawtoothed by a metre a frame

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

## v21: a wrong pair sawtoothed by a metre a frame (2026-09-08)

Ruler: second differences of the timeline's state xy per frame.
Box-placed ids p90 18 mm (smooth_xy does its job); record-placed ids p90
27 mm but p99 1365 mm -- 250 of the 253 triples over 0.5 m belong to id 9.
Id 9 is a WRONG PAIR: the sideline track runs 28 m along y (a receiver),
the endzone track stands still; the two cameras' ground points sit 14 m
apart at the median. The pairing accepted it as a number match because
its offset statistic is the mean difference vector over the overlap,
which averages out when tracks cross (mean 2 m, per-frame up to 15 m);
the fused refit then triangulated two different people, the timeline
averaged the two cameras' points (7 m from either), refused the refit's
placement against that average, and interpolated between refused
records at the odd frames: a 1 m sawtooth every frame, and the avatar
named Noah Gray (#83 read on the endzone track). 27 two-camera ids: median
distance p50 1.04 m; 4 over 2 m, 2 over 3 m (ids 9 at 14.2, 37 at 4.2).
Now: `pair_by_appearance` gates on the median per-frame distance
(MAX_MEDIAN_DIST_M 4.0; the test has crossing tracks with a shared
number); `render.pair_rule.mispaired_ids` guards a play-dir paired before
the gate (the timeline drops the id's endzone rows and says so);
`place_from_refit` interpolates only between records it accepted. Play 1:
ids 9 and 37 dropped from the fused cache and refit one-view (05p; the
fused cache rebuilt by 05f under numpy 1 first -- a copy written from the
numpy-2 venv does not load in the smplx venv). Result: the timeline's xy
second differences for record-placed ids p99 1365 -> 115 mm, one triple
over 0.5 m instead of 253; the merged cache's jitter p99 260 -> 213 mm,
hands/feet p90 103 -> 94 (the wrong pair's triangulated poses were among
the worst). v21 = v20 + this (10:58, `diag/play_001_v21_hifi_720.mp4`,
sent to the user; stills against v20 in `diag/p1_v20_v21_strip.jpg`: id 9,
the receiver, now stands where the sideline sees it; the rest identical).
**v21 is the deliverable and the pipeline's reproducible baseline** --
every rule above is in the script. PROVEN by v22 (11:00-18:04 with a
power-off in between; `scripts/pipeline_play.sh` resumed at the render):
the script from the link stage with all of today's rules -- per-camera
link, OCR 33 of 151 ids, 27 pairs with the median gate (25 two-camera ids,
0 cross-kit, 9 paired a frame), identity 21 named with the same three
demotions and the kicker vetoed, 22 players triangulated at 66 % / 8.4 px,
damped refit 0.096 m, 3609 one-view records at 3.5 px, 23 bodies a frame,
4 default-posed. `diag/play_001_v22_hifi_720.mp4`; stills against v21 in
`diag/p1_v21_v22_strip.jpg` are the same formation. **v22 is the
baseline** (v21 was assembled on v14's caches; v22 is the script).
