---
type: findings
date: 2026-09-15
subject: motion
play: play 1 unless it says otherwise
---

# The jitter is in the limbs: a Gaussian on them, and joint limits measured

Moved word for word. [Motion and smoothness](../motion.md) · part 10 of 32 of one long entry · [before](2026-09-15-the-teleports-the-timeline-ruler-and-08v.md) · [after](2026-09-15-the-21-live-play-hops-three-mechanisms-and-08t-to-a-fixpoint.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**THE JITTER IS IN THE LIMBS, NOT THE ROOT (2026-09-15).** Two hypotheses for the "super jittery" motion
were A/B'd on the drawn timeline (scratch probe_jitter_ab: root-xy second difference, m/frame^2, all
drawn body-frames, plus the census as the guard):

    config              | p50    p90    p99   | census play / full
    default             | 0.0028 0.0294 0.178 | 2.00 / 2.90
    no depth snap       | 0.0028 0.0258 0.157 | 1.98 / 2.94   (id 162 worse: 0.16 -> 0.44)
    no refit placement  | 0.0050 0.0540 0.249 | 2.14 / 2.97   (jitter DOUBLES: the refit pelvis is smoother than the box point)
    neither             | 0.0048 0.0379 0.171 | 2.22 / 3.02

Both rejected. The root's p50 is a real player's value (0.003); the p90 tail is five post-whistle ids
(169, 170, 76, 79 from 483+) and fragment 162. So the root is not what the user sees shaking.

The limbs are (scratch probe_pose_jitter: the renderer's own forward pass, pelvis-relative joints, live
play 300-460, 31 ids): joint jitter p90 **median 0.15 m/frame^2 across ids**, ten times a visible
twitch, with ids 162 / 165 / 9 / 4 at 0.7-0.9 and hands moving 0.4-0.6 m/frame (25-37 m/s) at the p90.
Every one of them is fused-posed, keyframes at **stride 2**, so the timeline is nearly the raw
per-frame fit; smooth_axis_angles (median 7, range-gated at 0.5 rad) keeps any component that turns
more than 0.5 rad in 7 frames RAW -- which is exactly what fit noise on a 5-pixel hand does. The
gate built to save a runner's arm swing also saves the noise. Next: per-joint breakdown (which limbs),
raw keyframes vs drawn (fit or smoother), and a smoother A/B on TWO rulers -- joint jitter and limb
reprojection onto the footage keypoints in both cameras (a frozen mannequin has zero jitter, so jitter
alone would crown the heaviest smoother).

The rulers are now code: `nfl_gsplat/render/motion_rulers.py` (contiguous step, root jitter, census,
joint jitter/speed, handover steps -- pure functions, tested) and `scripts/07l_measure_plausibility.py`
(builds the timeline as 05k renders it, prints one table, writes DIAG/<play>_<tag>_plausibility.json),
so v38 / v39 / v40 are one diff.

**The fix: a Gaussian on the limbs (2026-09-15, commit 5b46e9d).** Per joint the jitter sits at the
extremities (wrists 0.12, feet 0.11, ankles 0.09, elbows 0.07 m/frame^2 at the p90), and the raw stride-2
keyframes carry the same numbers as the drawn frames: the fit itself is noisy on every frame, and the
7-frame median (gated or not) cannot remove noise that is on every frame. Smoother A/B on TWO rulers,
live play, 30 ids -- joint jitter p50/p90/p99 and limb reprojection onto the footage keypoints (px,
sideline p50/p90, endzone p50/p90):

    raw               0.035/0.261/1.38   8.6/20.2   5.9/12.3
    median 7 gated    0.040/0.231/1.38   8.9/20.2   6.1/12.9    (the old default: nothing)
    median 15         0.035/0.159/0.89   9.7/21.0   7.2/15.5
    gauss sigma 2     0.019/0.109/0.69   9.0/20.9   6.4/14.2    <- adopted (POSE_SMOOTH_SIGMA)
    gauss sigma 4     0.013/0.078/0.53   9.9/21.7   7.3/16.7    smear: +1.3 px p50, +4.4 px endzone p90

Verified on the real timeline by 07l (tag v41 vs v40): joints p50 0.037 -> 0.018, p90 0.229 -> 0.108,
p99 1.35 -> 0.69; steps, root jitter and census identical. The reprojection ruler is biased toward the
raw fit (the fit followed the detector's per-frame noise, so any smoother scores slightly worse against
the same noisy keypoints) -- it still separates repair (sigma 2) from smear (sigma 4). The sigma sweep
and the per-joint split (arms heavier than legs) were then measured on both rulers, jitter p90 /
endzone reprojection p90 px: s1.5 0.138 / 13.4, s2 0.109 / 14.2, s2.5 0.098 / 14.7, s3 0.090 / 15.5,
s2 with arms s3 0.099 / 14.7, s2 with arms s4 0.093 / 15.5. One trade curve: each 0.01 of jitter costs
~0.3 px of endzone p90 wherever the sigma goes, so the split buys nothing and sigma 2 stays. CLOSED.

**Renders (`diag/play_001_vNN_hifi_720.mp4`) and the 07l report each carries.** v39 = cut 19 + 08u +
smooth_xy fix. v40 = + 08t (live scope) + 08v + the Gaussian limb smoother = report v41. v41 = + hinge
clamp + ankle anchor + snap veto = report v44. v42 = + 08t to a fixpoint over the whole clip = report
v45. v43 (after the whole-play refit with hard hinges) = report v46, if v46 wins. The report numbers
are the truth about each render; the mp4 is what the user watches.

**"Joints in weird positions" is measurable too (2026-09-15).** On the drawn live play (3676 body-frames,
33 ids, after the Gaussian), the hinges do the impossible: R_knee hyperextended (< -15 deg) on 3.0 % of
frames with a minimum of -104 deg, L_elbow on 5.9 % (min -136), and bent SIDEWAYS (> 35 deg off the hinge
axis) L_knee 11.9 %, R_elbow 14.2 %, L_elbow 7.3 %. Collars turn 146-176 deg at the p99 (a clavicle does
30); spine segments 116-126. It is concentrated on ids 4, 9, 165, 17, 11, 38 -- the same men whose limbs
jitter most, i.e. stretches where the fit is garbage rather than noisy. Hinge axes used: knee flexion
about +x, elbow about y (R +, L -) in SMPL-X's rest pose.

The clamp, measured before the Gaussian on both rulers (jitter p50/p90/p99; limb reprojection px
sideline p50/p90, endzone p50/p90; violation shares after):

    gauss s2 (no clamp)             0.019/0.114/0.73   9.0/20.9   6.4/14.2   2.8 % / 10.4 %
    hinges + collars, off 20        0.018/0.098/0.66   9.7/23.7   7.1/19.4   0 / 0
    hinges + collars, off 30        0.018/0.100/0.66   9.7/23.7   7.0/19.0   0 / 0
    hinges only, off 20             0.019/0.107/0.74   9.3/21.1   6.5/15.9   0 / 0     <- adopted (off 25)

The COLLAR clamp is the smear (+2.8 / +5.2 px at the p90): the regressor places the whole arm through
the clavicle, so a limit there moves the arm off the keypoints. Hinges alone cost +0.2 / +1.7 px at
the p90 with the p50 unchanged and take every backwards or sideways knee and elbow to zero -- a limb
that could not exist is worth two pixels at the tail. `timeline.clamp_hinges` runs before the
Gaussian (which rounds its kinks); `motion_rulers.hinge_violations` reports the shares in 07l. The
collars and spine stay as the fit made them: their repair belongs in the fit (a pose prior), not here.
