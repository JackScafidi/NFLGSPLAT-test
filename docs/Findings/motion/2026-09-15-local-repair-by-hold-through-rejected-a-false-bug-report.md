---
type: findings
date: 2026-09-15
subject: motion
play: play 1 unless it says otherwise
---

# Local repair by hold-through: rejected; a false bug report avoided

Moved word for word. [Motion and smoothness](../motion.md) · part 30 of 32 of one long entry · [before](2026-09-16-the-feet-skate-a-new-ruler-v50-and-where-the-loop-stood.md) · [after](../pose/2026-09-12-the-worst-body-frame-and-the-two-view-gate-that-caused-it.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Local repair step 1, hold-through, measured and REJECTED as a default (2026-09-15).** Stretches
where the raw fit's max joint speed exceeds 0.25 m/frame (merged within 3 frames, padded 2): 85 on
the live play. Replacing a stretch's body_pose by the SLERP between its clean boundary poses, then the
shipped clamp + Gaussian (jitter p50/p90/p99; reprojection sideline p50/p90, endzone p50/p90):

    shipped              0.019/0.144/1.11   9.2/21.0   6.5/15.9   0 frames
    hold <= 12 frames    0.018/0.132/1.11   9.3/21.1   6.5/16.8   418 frames, 31 stretches too long
    hold <= 24           0.018/0.120/1.13   9.4/22.0   6.5/17.3   626, 18 skipped
    hold <= 48           0.018/0.118/1.08   9.4/22.3   6.5/17.5   664, 17 skipped

The same trade curve as the sigma sweep (0.01 of jitter for ~0.5 px), and the p99 does not move: the
garbage is in the LONG stretches (17 of 85 run past 48 frames), where holding is a mannequin. A
post-hoc repair cannot make a good pose from a bad one; the fix belongs in the fit -- a temporal term
across neighbouring keyframes and joint limits inside the optimiser, so the pose that matches the
keypoints is also one a body can hold. That is the next build, not another smoother.

**A false bug report avoided, worth recording.** I suspected this 2024 play had been resolved against the
2025 roster, because `roster.py` reads names only from a `player_name` column (the 2025 schema) while the
2024 file stores them under `full_name`, and yet identities carry names. The check disproved it: "Swayze
Bozeman" is in the 2024 table (KC 55, LB, DEV). My query had printed `player_name` for both files, so the
2024 names were never displayed at all. The schema difference is real; the conclusion drawn from it was not.

Worth recording separately: the probe's baseline census reproduces the ad-hoc figures recorded for v38
(snap 2.82 vs 2.85, play 1.98 vs 1.98, run 1.79 vs 1.79, aftermath 3.44 vs 3.46), so the two instruments
agree and the census numbers in this document are reproducible rather than one-off.
