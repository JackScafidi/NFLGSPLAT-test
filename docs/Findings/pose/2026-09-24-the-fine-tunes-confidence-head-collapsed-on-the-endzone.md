---
type: findings
date: 2026-09-24
subject: pose
play: play 1 unless it says otherwise
---

# The fine-tune's confidence head collapsed on the endzone

Moved word for word. [Pose](../pose.md) · part 1 of 6 of one long entry · [after](2026-09-24-the-vposer-term-in-the-fit-and-pose-ft2-trained-and-gated.md) · [untouched original](../../Archive/findings-2026-09/pose.md)

## 2026-09-24 05:30 -- the copy's census loss explained: the fine-tune's confidence head collapsed on the endzone

Per-frame diff of the drawn ids (copy vs v105): the copy draws id 17 (the centre) 442-474 and id 167 412-420, live
neither; that is the whole census 0.16 -> 0.385. Both are body-frames whose pose RECORDS the copy's refit cache lacks
(live's cache has 17 at 432-486 and 167 at 416/420; the copy's has none): with a record present the loader's rules
drop those bodies, with no record it draws them. The records are missing because the fine-tuned detector's ENDZONE
keypoints came out with median confidence 0.01 (live 0.95; every joint), so 05n/05f/05p rejected them: endzone
body-frames with median confidence >= 0.3 went 9306 -> 5193, and the "fine-tuned fit" was mostly a one-view
sideline fit (which is also why the back's crouch straightened). The sideline body joints are fine (0.79 p50,
3.1 px p50 from the live detector's points) but its face joints collapsed too (0.00-0.02).

Cause, in the dataset: 09g wrote every tracked box without a fit record as a box-only instance with all 17
keypoints at visibility 0 -- 54 % of the endzone instances (2373 of 4398), 40 % of the sideline's -- and
ultralytics' keypoint-objectness loss (loss.py: `kpt_mask = gt_kpt[..., 2] != 0`, `bce(pred_kpt[..., 2], kpt_mask)`)
trains the confidence head toward 0 on every v=0 joint. The face joints are v=0 in 73-96 % of instances for the
same reason (the fit has no face; the detector's helmet face is under 0.5). Also 20 endzone images were dropped by
ultralytics as corrupt (a box or joint outside the image, written unclipped). Fix: box-only instances take the
detector's own confident keypoints (pseudo_labels.detector_labels; fewer than 4 -> left out), the YOLO line clips
the box and drops out-of-image joints; dataset rebuilt as pose_ds2, retrain as pose_ft2, then the copy chain again
with --keypoints. Meanwhile the three refit arms (fine-tuned fit, VPoser weight 0.003 / 0.01) are being measured
on the LIVE cache's keys (content only, coverage held): $S/livekeys_rulers.log.

**06:40 -- the dataset rebuilt and retraining; the VPoser ruler's wrapped-rotation artefact.** pose_ds2 (09g with
--lo 214 --hi 616 --stride 2, after cc4512c / cb57c04 / 1d6578c): 395 images, 6,764 instances, no all-unlabelled
instance, no out-of-bounds coordinate, body-joint v=0 share 0.07 (was 0.54 endzone / 0.40 sideline); fit_cross
13,841 as before. pose_ft2 training (30 epochs, ~40 min); then $S/ft2_chain.sh on the copy: 05m -> the confidence
table gate ($S/conf_table.py; endzone body-frames >= 0.3 must reach 85 % of live's 9,306) -> 05n/05f/05p with
--keypoints -> merged onto the live keys -> rulers. The three earlier refit arms measured on the LIVE cache's keys
(content only; $S/livekeys_rulers.log, but its steps/census lines were stale -- read steps_copy_<tag>.log): the
fine-tuned fit lkft steps 2 / hops 0 / census 0.16 / vanish 171 only (= v105), 09d jerk 6 (v105 5), trunk 0
(v105 2); VPoser weight 0.003 in the fit (lkvp0003) the same placement, jerk 4, VPoser share over 8 0.044 vs 0.054,
jitter p99 0.230 vs 0.253; weight 0.01 pending. Both arms' VPoser p99 read 25.9 from ONE body: id 139 held
556-596 with a left-hip rotation vector of norm 5.62 -- the timeline unwraps rotvecs for continuity and holds the
last record forward, and VPoser (trained on canonical vectors) scored the wrapped form 27.3 where the same rotation
reads 6.3. Fixed f8ca9e7: pose_prior.canonical folds every vector under pi at every entry (encode, the numpy
encoder in the fit, blend). Every earlier VPoser number (live p99 15.9, the probes) carries the artefact on held
bodies past a half-turn; the live reference and the arms are being rescored ($S/prior_*_canon.log).

**07:00 -- canonical VPoser rescoring.** Live (v105 config): p50/p90/p99 4.22/6.71/15.87, over 8: 0.068 -- the
artefact barely touched live (15.94 before); its tail is real: the sprinter id 9 at 415-418 (22.5) and the back id 5
at 526-542 (17.9, the crouch); per-id p90: 5 16.5, 9 13.1, 19 10.4, 139 9.5. The fine-tuned fit on live keys
(lkft): 3.60/5.61/9.66, over 8: 0.024; worst 9 at 395-396 (14.9) and 489-490 (12.4), 28 at 495-498 (9.3); id 5
p90 16.5 -> 5.1 (the crouch straightened: a LOSS on film, the endzone camera was gone from that fit). Jitter p90
0.0644 -> 0.0604 but p99 0.1851 -> 0.2534: the one-view fits shake more at the tail. Keypoint residual 8.7 px is
against the LIVE detector's points, not this fit's, so it is not a ruler here; the film and the cross-view are.
