---
type: findings
date: 2026-09-15
subject: motion
play: play 1 unless it says otherwise
---

# The teleports, the timeline ruler, and 08v

Moved word for word. [Motion and smoothness](../motion.md) · part 9 of 32 of one long entry · [before](../tracking-and-pairing/2026-09-14-merged-boxes-tiled-inference-ray-miss-and-the-wide-box-rule.md) · [after](2026-09-15-the-jitter-is-in-the-limbs-a-gaussian-on-them-and-joint-limits.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**THE TELEPORTS -- what the user sees, and the census cannot (2026-09-15).** v38 shows players swapping,
teleporting and jittering; a Baltimore man standing in the Chiefs' O-line then snapping back to linebacker.
A plausibility ruler (per-id contiguous step; nobody exceeds 0.20 m/frame = 12 m/s) finds 487 of 14 384
body-frames over the sprint bound and a top speed of 73 m/s. I had this signal a day earlier -- a probe
reported the fastest body at 48 m/s -- and dismissed it as a noisy metric. It was the defect.

Three distinct mechanisms, each found by tracing raw per-camera positions through the pipeline stages:

  1. **A welded tail.** id 19 = a KC sideline track (14-430) with a Baltimore ENDZONE track (483-639)
     stitched onto the same global id. Its kit vote says BAL while the head says KC; three independent
     signals (73 m/s step, live-play colour flip 0.90 -> 0.20, tail's own kit majority) agree. Cut at 430
     -- the sideline span's end, NOT the teleport frame 493, which was interpolation racing toward the tail.
     **Verified: id 19's worst step 1.23 m -> 0.32 m** (74 -> 19 m/s). The tail (id 146, BAL) is
     endzone-only and the ghost rule drops it, correctly -- that linebacker has his own sideline id.
  2. **Interval mispairs.** A pairing right for most of a track and wrong for a stretch: id 17 carries four
     sideline frames (457-460) of a man 6.2 m from its endzone track; id 82's endzone rows from 315 begin
     5.9 m from where its sideline ended; id 5's endzone sits 6.2 m from context for 389-403. mispaired_ids
     misses all of it because it gates on the whole-track MEDIAN. Fix: per-frame cross-camera disagreement
     over the control's 0.95 m for >= 4 frames marks a bad run; the intruder camera is whichever is
     discontinuous with the id's own positions outside the run; its rows move to a fresh id with a team
     from its own kit colour. A margin (intruder >= 1.5 m and >= 2x the other camera) is essential -- without
     it 50 intervals fire, most coin-flips at 0.6 m vs 0.6 m. With it, 13 intervals, 187 rows, every one
     unambiguous. APPLIED; timeline verification running.
  3. **`smooth_xy` averaged ACROSS GAPS -- fixed.** id 21 moved 0.88 m/frame at 240-242 with NO raw
     detection in either camera from 244 to 320 and raw positions at 236/242 only 0.1 m apart. My first
     hypothesis was place_from_refit; the stage trace showed its shift was 0.00 on every detected frame. The
     jump appeared only between build_timeline's input and its states, and only in a segment's last FOUR
     frames -- the smoother's pad width. smooth_xy compacted every finite row into one array before
     convolving, so frame 243 sat beside frame 320 and the 9-frame mean blended one segment's tail with the
     next segment's head, 77 frames and metres away. Now smoothed within each contiguous run only.

  4. **Same-camera track switches** (scripts/08t_cut_track_switches.py). One camera's own track jumps to a
     different man across a short gap: id 82's sideline sat at x = -23.1 to frame 307 and resumed at 315 at
     x = -28.9 -- 5.9 m in 8 frames, which fill_gaps then drew as a body crossing the field. Both cameras
     agree on the NEW man afterwards, so no cross-camera test (08u) can see it. Two things made the detector
     usable: PERSISTENCE (the medians either side of the gap must stay apart -- the endzone's depth noise
     blips ~1 m every frame and fired 90+ times without it) and scoping to the LIVE play by --max-frame,
     because after the whistle tracks legitimately hop between milling bodies. Applied to play 1 with
     END_LIVE=470: 16 cuts, 3524 rows, frames 41-465.

**Progress on the timeline ruler** (contiguous steps over 0.6 m/frame, whole play): v38 **26** -> id 19 cut
22 -> 08u 14 -> smooth_xy fix 3 -> 08t (16 cuts) **1** (id 76 at 637, after the whistle). At the tighter
0.25 m/frame bound (15 m/s), which the corrected smoother makes necessary because it spreads a 4-frame ramp
over 9, 218 steps remain across 30 ids -- mostly 0.3-0.5 m and mostly after the whistle, plus a handover
artifact on fragment 161 at 47-50 where its endzone rows precede its sideline rows by three frames. Census
unchanged by all of it (play 2.01, full 2.90): the cuts moved men, they removed none.

**And 08v** (scripts/08v_remap_poses_after_relabel.py): the pose caches are keyed by global id, so every
fragment 08t/08u/08s creates rendered DEFAULT-POSED until now -- 29 fragments, 900 posed frames on play 1.
The mapping is exact by (cam, frame, track_id) between a snapshot and the result; a pose follows the
SIDELINE row's relabel, because that is where the timeline draws the body. Runs under PYS (numpy-1 pickles). All of it is now a pipeline stage (`switches`, after `pair` so 08c cannot erase the fragment
identities), with 08u and 08t carrying pure, tested planning functions.

Failed calibrations, so nobody rebuilds them: a ratio-to-own-median teleport test flags the STILLEST ids
(median 0.006 m/frame makes any motion a 40x outlier); a colour-flip test over the whole clip flags 21 ids
because the post-whistle crowd occludes torsos -- restricted to the live play it flags 2.

**Team colour is the identity to keep.** kit_margin in tracks.parquet is finite on 96 % of rows and
separates cleanly (BAL 0.09 / KC 0.88 positive share over 68 and 58 ids). Jersey OCR gave 3 of 13 Baltimore
ids a number and the roster path produced defenders drawn on offence. Every fragment created above takes its
team from its own kit majority, never inherited.
