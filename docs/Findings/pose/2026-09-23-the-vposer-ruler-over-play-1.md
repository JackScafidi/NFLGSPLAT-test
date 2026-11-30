---
type: findings
date: 2026-09-23
subject: pose
play: play 1 unless it says otherwise
---

# The VPoser ruler over play 1

Moved word for word. [Pose](../pose.md) · part 13 of 14 of one long entry · [before](../motion/2026-09-23-the-release-stretch-v104-v105-and-the-foot-locks-final-form.md) · [after](2026-09-23-the-2d-fine-tune-baseline-training-and-the-morning-after.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**VPoser ruler over play 1 as rendered (v105 lock; `$S/prior_ab.py`; 4,704 body-frames on 395-607; machine ~20:40):**
latent-norm score p50 4.22 / p90 6.71 / p99 15.9, 6.8 % over 8.0 (Gaussian-noise poses score 10-16, the rest pose
3.4); hinge-violation share 0 (the fit's hard hinges); the score barely correlates with the sideline keypoint residual
(0.06) -- it sees something the residual does not. Worst: id 9 (KC, the sprinting receiver) at 415-418 scoring
21-22, id 5 (KC) 526-542 at 17-18, then 19, 139; per-id p90: 5 16.5, 9 13.1, 19 10.4, 139 9.7, the rest under 8.
Film strips of those cut; the shift arm (--apply 8 12: blend toward the projection from score 8, fully at 12) running.
Shift arm (blend toward the projection from score 8, full at 12, per frame): 321 body-frames moved (138 fully), mean
joint move 0.16 rad; score p99 15.9 -> 9.7, over 8.0 6.8 -> 5.0 % (a projected pose does not land under 8: the decoder
is not idempotent); keypoint residual p50 6.3 -> 6.7, p90 14.0 -> 15.5 px; hinge-violation share 0 -> 0.002; joint
jitter p90 0.064 -> 0.062 but p99 0.185 -> 0.224 -- a per-frame weight makes edges between moved and unmoved frames.
Next: the weight smoothed along each man's run (pose_prior.shift_timeline, SHIFT_SIGMA 3), then a sideline-view
render with the shift for the film (the sprinter id 9 at 414-418: the film has an upright sprint with pumping arms,
the fit leans far forward with the arms flung back -- VPoser 22, the keypoint residual silent).
v105 endzone blend done (machine ~20:15; the render checked at the pocket: bodies on the footage's men). Viewer
Version 20 = v105 joints. The VPoser shift wired into 05k / 07l after the foot lock behind pose_prior.SHIFT (off;
commit 90cb916); the smoothed-weight arm (sigma 3) running; a sideline-view render with SHIFT on (with_flag) follows
for the film check of the sprinter id 9 (414-418) and id 5 (526-542).
Smoothed-weight arm (blend 8 -> 12, the weight Gaussian-smoothed along each man's run, sigma 3): 550 body-frames
moved (46 fully), mean joint move 0.093 rad; score p99 15.9 -> 9.8, over 8.0 6.8 -> 5.4 %; keypoint residual p50
6.3 -> 6.6, p90 14.0 -> 15.4 px; hinge-violation share 0.001; joint jitter p90 0.0644 -> 0.0599 and p99 0.185 -> 0.174
-- BOTH better than as drawn (the per-frame blend had p99 0.224). Three rulers up, the keypoints down a little; the
film decides (the sideline-view probe render v106p with SHIFT on is running).
Film on the ruler's tail (v105 strips): id 9 (KC 1, the sprinter) 414-418 -- the film has an upright sprint with
pumping arms, the fit leans far forward with both arms flung back: a REAL defect the keypoint residual never
flagged (VPoser 21-22). id 5 (the KC back) 450-462 -- a low pass-protection crouch beside the quarterback, on its
keypoints; VPoser 11 because crouches are rare in mocap: a legitimate posture the shift would straighten. So the
shift needs the film's say: pose_prior.support_weights -- a body-frame whose sideline keypoint residual is under
8 px is not moved, over 16 px moved in full, linear between, no keypoints = full (SUPPORT_LO / HI; shift_timeline
takes ``support`` {(pid, frame): px}). Arm running (--support).
Support-gated arm (blend 8 -> 12, sigma 3, the body's median sideline residual as the support): 509 body-frames
moved, none fully, mean move 0.038 rad; score p99 15.9 -> 14.9 (the sprinter 22 -> 18 only: his body-median residual
sits under 16 px because the legs are on their keypoints and the median hides the arms), over 8.0 6.4 %; keypoint
resid 6.3 -> 6.4 / 14.0 -> 14.5; jitter p90 0.0644 -> 0.0612, p99 0.185 -> 0.180 (both better than as drawn); the
back's crouch kept (right). Next form: the support PER JOINT ROW -- each body_pose row gated by the residual of the
joint at the end of its bone (shoulder row <- elbow, elbow <- wrist, hip <- knee, knee <- ankle; the spine / neck /
collar rows take the body median), so the sprinter's arms move while his legs stay.
**Probe render v106p (sideline view, the shift ungated, sigma 3; 1,491 body-frames moved of 13,510) on film:** the
sprinter id 9 at 410-422 stands up with the arms carried forward and bent -- the film's upright sprint with pumping
arms, where v105 leaned 60 deg with both arms flung back (a win, if a touch too upright); the back id 5 at 450-462
is straightened out of his real low crouch (a loss: the film has him bent over in pass protection). The per-row
support gate is the form for both; `scripts/09j_pose_support.py` writes `<play-dir>/pose_support.json` (per body-frame
the 21-row residuals through each bone's child keypoint + the VPoser score) and 05k / 07l read it under SHIFT.
Per-row support arm (blend 8 -> 12, sigma 3, each body_pose row gated by its bone's child keypoint residual): 718
body-frames moved (4 fully), mean move 0.030 rad; score p99 15.9 -> 14.7 (the sprinter 22 -> 18: his arm rows move
part way, the wrist / elbow residuals sit in the 8-16 px ramp); keypoint residual p50 6.3 = 6.3, p90 14.0 -> 14.5;
jitter p90 0.0644 -> 0.0608, p99 0.185 -> 0.180 (both better than as drawn); the back's crouch kept. 09j
(pose_support.json) running; then the row-gated probe render v107p and the film.
09j on the play (215-615): 5,890 of 8,818 body-frames carry sideline keypoints (the rest -- endzone-only men, low
confidence -- get the ungated weight). The sprinter's arm rows at 414-418: L shoulder 1.5-8 px, R shoulder 12-22,
L elbow 15-20, R elbow 4-28 -- his LEFT shoulder reads film-supported while the arm is visibly flung back: the
detector's elbow keypoint sits on the flung-back position (motion blur on a 100-px sprinter's arms; the fit followed
the detector, the detector was wrong). So the per-row gate frees the right arm and holds the left; the film on
v107p decides; if it reads odd, the arm rows take a looser ramp than the legs (the arm keypoints are the least
reliable on blurred sprinters) or the plausibility score alone judges the arms.
