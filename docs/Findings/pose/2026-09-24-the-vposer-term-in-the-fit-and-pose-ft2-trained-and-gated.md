---
type: findings
date: 2026-09-24
subject: pose
play: play 1 unless it says otherwise
---

# The VPoser term in the fit, and pose_ft2 trained and gated

Moved word for word. [Pose](../pose.md) · part 2 of 6 of one long entry · [before](2026-09-24-the-fine-tunes-confidence-head-collapsed-on-the-endzone.md) · [after](../placement/2026-09-24-the-rider-rule-asks-the-boxes-v106.md) · [untouched original](../../Archive/findings-2026-09/pose.md)

**07:20 -- the VPoser term in the fit, weight 0.01, on the first fine-tune's keypoints (lkvp001, live keys,
canonical ruler):** steps 2 / hops 0 / census 0.16 / vanish 171 only; 09d jerk 3 (v105 5, lkft 6, weight 0.003: 4),
trunk 0; VPoser p50/p90/p99 3.42/5.07/7.68, over 8: 0.009 (lkft 0.024, live 0.068); jitter p90/p99 0.0602/0.229
(lkft 0.253, live 0.185). Worst: the sprinter 9 at 406-409 (9.8), 28 at 495-498 (9.3), 139 at 453-458 (9.2).
Sideways-leg share 3.9 % with id 5 (the back) at 20 frames -- new; the prior may be pulling his crouch legs. The
prior in the fit wins every pose ruler at 0.01; its film is owed (the sprinter, the back) once the GPU is free.
Queued after the ft2 chain and film: the same term on the RETRAINED detector's keypoints ($S/after_ft2.sh ->
lkft2vp), the real candidate.

**07:45 -- the four arms on the live keys, canonical ruler (play window 395-607, n 4704 body-frames):**

| arm | VPoser p50/p90/p99 | over 8 | 09d jerk | trunk | jitter p90/p99 | steps/hops/census |
|---|---|---|---|---|---|---|
| live v105 | 4.22/6.71/15.87 | 0.068 | 5 | 2 | 0.0644/0.185 | 2/0/0.16 |
| fine-tuned fit (lkft) | 3.60/5.61/9.66 | 0.024 | 6 | 0 | 0.0604/0.253 | 2/0/0.16 |
| + prior in the fit 0.003 | 3.53/5.42/8.56 | 0.015 | 4 | 0 | 0.0594/0.230 | 2/0/0.16 |
| + prior in the fit 0.01 | 3.42/5.07/7.68 | 0.009 | 3 | 0 | 0.0602/0.229 | 2/0/0.16 |

Monotone in the prior's weight on every pose ruler; placement untouched (same keys, same rules); the jitter p99
stays above live in every fine-tuned arm (the one-view sideline fits shake at the tail). All three use the FIRST
fine-tune's keypoints (endzone lost); the same arms on the retrained detector's keypoints are the decision.

**08:05 -- pose_ft2 trained (30 epochs, 0.69 h) on the fixed dataset.** Held-out, PCK@10 pretrained -> fine-tuned
(first fine-tune in brackets): endzone fit_cross 0.7 -> 66.1 % (72.4), median 20.4 -> 7.3 px; endzone fit_self 83.2
-> 92.3 (90.4); sideline fit_cross 50.7 -> 87.5 (85.8), 9.6 -> 4.1 px; sideline fit_self 97.0 -> 96.9; the det
classes lose 4-8 points as before (the label IS the pretrained point there). Same label-ruler gains as the first;
the decision is the confidence table on the re-detected copy, then the refit and the film ($S/ft2_chain.log).

**08:10 -- the confidence gate PASSES on pose_ft2.** Re-detected copy (keypoints_2d_ft2.parquet): endzone
body-frames with median confidence >= 0.3: 9,347 (pretrained 9,306; the first fine-tune 5,193); per-joint median
confidence on the body joints 0.93-1.00 (pretrained 0.82-1.00), the ears 0.83-0.93 (0.62-0.69), the nose and eyes
0.01-0.02 (helmets: the head now says "not visible" instead of guessing). Sideline the same: body joints 0.96-1.00
(0.79-0.99), 10,371 body-frames >= 0.3 (10,302). The dataset defect was the whole story of the endzone collapse.
Chain continues: 05n -> 05f -> 05p on the ft2 keypoints, onto the live keys, rulers, film.

**08:45 -- pose_ft2 downstream on the copy (lkft2 = the ft2 refit on the live keys).** 05n: 28 players
triangulated, 90 % of the observable joints, 1.6 px (the endzone is back); 05f 28 players / 489 frames, rms
0.051 m; 05p 2,596 one-view records, reprojection 14.7 -> 2.1 px. Rulers: steps 2 / hops 0 / census 0.207 (v105
0.16), vanish 167 421-607 + 171; 09d jerk 2 (v105 5), trunk 0 (v105 2), sideways legs L 4.7 % (id 5 45 frames);
VPoser p50/p90/p99 3.61/5.81/11.94, over 8: 0.024 (live 0.068), worst 167 at 411-414 (31) and 9 at 395-397 (18);
jitter p90/p99 0.0609/0.245 (live 0.0644/0.185). FILM (vft2diff_id9/id5, vft2_check): the sprinter id 9 410-422
upright with the arms pumping = the film (v105 leans 60 deg, arms flung back) -- the first fine-tune's win kept;
the back id 5 450-462 keeps his crouch behind the quarterback (the first fine-tune had straightened him: the
endzone was gone) -- the loss undone; whole scene at 450/500/562 on the film. The census 0.207 is one id: 167, the
KC-kit fragment, whose live records the loader drops as "riding another body" but whose ft2 records (garbage in
both caches: score 31 / 19, rotation vectors of norm 13-14) place him 0.1 m elsewhere and the rider test flips.

**06:10 (machine clock; the stamps above from 05:30 on ran ahead of it by up to two hours) -- the prior in the
fit on the RETRAINED keypoints (lkft2vp = ft2 two-view + 05p --vposer-weight 0.01, live keys):** VPoser
p50/p90/p99 3.41/5.11/8.77, over 8: 0.014 (lkft2 11.94 / 0.024, but lkft2's tail is id 167's garbage records at
31); worst 9 at 395 (14.0) and 458-459 (13.2); 09d jerk 4 (lkft2 2), trunk 0; jitter p90/p99 0.0583/0.280 (lkft2
0.0609/0.245); sideways legs L 5.1 % (id 5 44); steps 2 / hops 0 / census 0.207 (167 again). Mixed: the tail
better, jerk and jitter p99 worse. The plain ft2 fit (lkft2) is the port candidate; the prior term stays a
measured option (film not cut). Next: the rider rule's box condition (167), measured on the copy and on live, then
the port of lkft2 and the v106 chain.
