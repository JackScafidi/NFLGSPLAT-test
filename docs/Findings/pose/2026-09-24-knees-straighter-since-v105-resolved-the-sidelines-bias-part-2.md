---
type: findings
date: 2026-09-24
subject: pose
play: play 1 unless it says otherwise
---

# Knees straighter since v105: resolved, the sideline's bias (part 2)

> **Corrected later:** the two label rules kept here (SELF_LABEL det, CROSS_JOINTS arms) are reverted. See [Label rules reverted](2026-09-24-label-rules-reverted.md).

Moved word for word. [Pose](../pose.md) · part 6 of 6 of one long entry · [before](2026-09-24-knees-straighter-since-v105-the-hunt-part-1.md) · [untouched original](../../Archive/findings-2026-09/pose.md)

Elbows too, on the detectors (vs the pretrained, toward the shoulder-wrist line): ft2 sideline +1.9 px (74 %),
endzone +0.8; ft3 +0.9 / +1.0. The arm labels stay the fit's across cameras (the sprinter's win); the elbow mean
joins the knee ruler as the second check on the fourth detector.
**pose_ft4 (14:05):** held-out PCK@10 pretrained -> fine-tuned: endzone fit_cross (arms only now, n 1,073) 1.0 ->
48.2 %, 21.2 -> 10.3 px; sideline fit_cross 51.6 -> 85.4; endzone det 99.4 -> 93.7 (ft2 90.8, ft3 89.4: the legs
are det labels now, so the det class holds better); fit_self 99.8 -> 94.8. Confidence gate PASS. 05n: 29 players,
89 % of the observable joints, median reprojection 3.8 px (ft2 1.6: the legs no longer agree with the fit by
construction); 05f 29 players / 488 frames, rms 0.065 m. 05p, rulers, film and the knee/elbow ruler follow.
**14:25 -- the label hypotheses are falsified TWICE.** lkft4 (arms-only fit_cross, legs = the pretrained
detector's points): steps 2 / hops 0 / census 0.16; jerk 4; VPoser p99 17.5 (the sprinter); jitter 0.0623/0.227;
knee mean 131.6, elbow mean 126.8 -- identical to v107 (131.6 / 126.6) and lkft3 (132.2). Three detectors with three
label rules give the same straightening against v105 (124.9 / 118.8), so the labels are not the carrier. What all
three chains share and v105 does not: the FIT CODE. v105's cache is the v100 merge -- old two-view records from
earlier 05f runs plus a 09-23 one-view refit on the endzone-blind frames -- while every chain refits EVERYTHING with
today's 05f and 05p. Test running: the PRETRAINED keypoints through today's 05n/05f only, merged onto the live keys
(one-view frames keep v105's records), knee/elbow ruler ($S/live_05f_test.log). If the knees come out ~131, the
straightening is today's two-view fit against the old records, and the film question is which fit is right on the
quarterback and the rushers -- not the detector.
**14:50 -- CONFIRMED: the knee straightening is the FIT CHAIN's, not the detector's.** The PRETRAINED keypoints
through today's 05n/05f (two-view only, the copy chain's thresholds 6 / 0.5), merged onto the live keys: knee mean
132.1, elbow 125.8 -- v107's numbers (131.6 / 126.6), the same ids on top (80 +15.3, 15 +15.2, 74 +14.6, 12, 28,
76, 37, 204), 15 of 22 straighter by > 5 deg against v105. The three fine-tunes and their three label rules were
innocent; every chain refitted the two-view frames with today's 05n + 05f, while v105's two-view records date from
09-09/09-11 (poses_refit_fused 09-09, poses_tri 09-11). 05f's code has not changed since (git: only the VPoser
option), so the difference is 05n's input (the cameras, the triangulation) and/or the copy chain's looser
--min-valid-joints 6 --min-frame-frac 0.5 (defaults 10 / 0.7: frames with six triangulated joints get two-view
records whose LEGS the L2 prior straightens). The default-threshold variant is running ($S/live_05f_default.log).
The 09-11 two-view refit ALSO ran with --min-valid-joints 6 --min-frame-frac 0.5 (HANDOFF line 244), so the
thresholds are not it either. What changed since 09-11 in 05n's inputs: cameras.npz (09-18 03:13, the sideline
tail fix) and the keypoint table (09-22, the id folds). The two-view fit today triangulates with the 09-18 cameras;
the endzone camera is known to be ~8 px off (the 09i refinement was right but never ported). Next test: 05n/05f
on play_copy_b (the refined endzone camera), merged onto the live keys, knee ruler -- if the knees come back to
~125, the straightening is the endzone camera's bias in the triangulation, and the port of the refined camera FOR
THE FIT ONLY is the fix (as the fine-tuned keypoints are for the fit only).
Default thresholds (10 / 0.7): knee mean 131.7, elbow 125.6 -- the same; thresholds innocent (26 players fitted,
9 and 17 skipped). The refined endzone camera triangulates far tighter: 05n median reprojection 2.6 px against 5.4
with the live camera (28 players, 86 % of the observable joints); its knee ruler is running.
**15:20 -- the old two-view records were sideline-dominated fits.** Same 2,396 (frame, id) records, the fit's
legs/arms projected against the pretrained detector's confident keypoints (live cameras): v105's records read
legs 2.9 / 6.2 px (p50 / p90) on the SIDELINE and 14.1 / 29.8 on the ENDZONE, arms 2.3 / 12.8; today's 05f records
read legs 7.7 / 8.4, arms 6.7 / 7.4 -- balanced between the cameras. The old fit followed the sideline detector's
bent knees; the new one honours an endzone camera known to sit ~8 px off, and the compromise straightens the legs.
So the "regression" is two-view geometry, not a detector, and the candidate fix is the refined endzone camera
(09i) for the FIT: its triangulation already reads 2.6 px against 5.4. Measuring the residual table under the
refined camera and the knee ruler on its records.
Refined endzone camera in the two-view fit: knee mean 132.3 -- no change (legs 6.3 / 8.1 px against the two
detectors under it; the old records 2.9 / 10.2). The camera pose is not the lever. 05f fits the TRIANGULATED joints
(05n), not the cameras, so the straightening sits in the triangulation's inputs (the endzone knee/ankle keypoints,
foreshortened from behind) or in the fit's prior on those joints. Next: the triangulated knees themselves, old
poses_tri.json (09-11) against today's -- are the raw 3D knees straighter before any fit?
**15:45 -- the raw triangulation is UNCHANGED since 09-11.** Raw triangulated knee angles (SMPL-X tree, 395-607):
old poses_tri 124.4 mean, today's 123.6 (live camera) / 123.8 (refined) / 126.7 (ft2); on 1,101 shared knees today
vs old delta +0.0 deg. So 05n gives the same 3D knees and the straightening happens between the triangulation and
the record: today's 05f turns 124-deg triangulated knees into 132-deg records, while v105's records on those keys
sit at 125 -- and read 2.9 px on the sideline / 14 px on the endzone, the signature of a sideline ONE-VIEW fit.
Suspicion: v105's "two-view" keys are mostly earlier 05p one-view records that overwrote the 05f ones (v81-v100
passes), i.e. the play has been rendered from sideline-only fits for weeks, and today's chains are the first true
two-view fits on those frames. Checking the cache's mono record list; the endzone film judges the knees
(endzone_knees.png: the quarterback 480/500, Oweh 440/460, v105 vs v107).

**16:00 -- RESOLVED: the knee "drift" was the sideline's own bias; v107's straighter knees are RIGHT.** The
endzone film (endzone_knees.png) settles it: the quarterback at 480 and 500 stands in the pocket with a modest
knee bend and an upright torso -- v107 has exactly that, v105 crouches deep with the torso folded (a fit that put
the knee bend toward the sideline camera, where flexion is invisible, and matched the sideline at 2.9 px by
over-bending). Oweh at 440/460 reads as a wash from the endzone. The 3D picture: the old records on the two-view
keys were sideline-dominated fits (2.9 px sideline / 14 px endzone); today's chains are the first true two-view
fits on those frames (7.7 / 8.4), and a two-view fit is straighter because the endzone sees the flexion the
sideline cannot. My "v105 closer" verdicts from the sideline strips were the sideline's bias -- the other camera
is the pose ruler as it is the placement ruler. Thread closed with no fix owed; v107 stays CURRENT BEST.
Innocent along the way: the fine-tune, its three label rules, the copy chain's thresholds, the endzone camera
pose. Kept (measured on their own rulers): SELF_LABEL det (the sideline detector's knee drift against the
pretrained +1.3 -> +0.5 px) and CROSS_JOINTS arms-only (endzone det PCK@10 90.8 -> 93.7); the rendered rulers are
neutral to them. Next-play recipe note: label from the PRETRAINED fit (09g --refit), judge the pose on BOTH cameras.
The refined endzone camera in the triangulation (05n 5.4 -> 2.6 px; the two-view legs 7.7 / 8.4 -> 6.3 / 8.1) is
the next candidate: v108 = v107 + the refined camera for the FIT only (ft2 keypoints on play_copy_b's cameras).
