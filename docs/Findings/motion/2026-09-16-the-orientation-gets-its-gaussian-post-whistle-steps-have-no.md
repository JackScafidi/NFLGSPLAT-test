---
type: findings
date: 2026-09-16
subject: motion
play: play 1 unless it says otherwise
---

# The orientation gets its Gaussian; post-whistle steps have no one cause

Moved word for word. [Motion and smoothness](../motion.md) · part 17 of 32 of one long entry · [before](../rulers/2026-09-16-bodies-per-sideline-box-the-pile-counted-without-a-radius.md) · [after](../pose/2026-09-16-fit-sweeps-and-knobs-at-the-timelines-placement.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**The orientation gets its Gaussian too (2026-09-16 02:50, 07l v47 -> v48).** global_orient had kept
the 7-frame median after body_pose got sigma 2 -- never measured. A/B on the drawn live play, all ids
(joint jitter max over joints; yaw second difference; limbs reprojected in both cameras):

    median 7 (shipped)     joint jit 0.019 / 0.090 / 0.44   yaw jit p90 2.73 deg   side limbs 6.8 / 15.0   endzone lower 11.3 / 18.8
    gauss sigma 2          0.013 / 0.062 / 0.41   1.32   6.8 / 15.6   11.3 / 19.6
    gauss sigma 4          0.013 / 0.058 / 0.27   0.53   7.1 / 16.0   11.4 / 19.9     <- ORIENT_SMOOTH_SIGMA
    median 7 + gauss 2     0.013 / 0.063 / 0.41   1.15   6.8 / 15.7   11.3 / 19.4

Same trade curve as the limbs (~0.3 px of p90 per 0.01 of jitter), and the p99 -- where the twitching
lives -- drops 38 % at sigma 4 for ~1 px on either camera's p90 with the p50s untouched. Whole
timeline (v48): joints p50 0.019 -> 0.013, p90 0.090 -> 0.058, p99 0.44 -> 0.27; steps, root jitter,
census and hinges identical. Render v43 (in flight) carries v47; the next render carries this.

**The post-whistle steps have no single mechanism (2026-09-16 02:55).** 141 steps over 0.25 m/frame
after frame 470; the top 30 traced by stage: gap fill / endzone-only 9, raw sideline hop 9 (the box
point itself moving 0.4-1.1 m/frame in the crowd -- the detector's box sliding between milling men),
placement / smoothing 7, handover 4, snap toggle 1 -- in five clusters (170 @515-521, 37 @569-577,
185 @651-656, 79 @542-544, 212 @602). Nothing generic to fix; every one is the crowd after the play.
The clean product decision is to END THE RENDER at the tackle (~frame 500 on play 1: the play is
over, the crowd's artefacts are the worst in the clip) -- not taken unilaterally; the whole clip is
still rendered. (scratch probe_postwhistle_steps.py)
