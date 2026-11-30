---
type: findings
topic: calibration-attempts
notes: 15
---

# Calibration attempts (June to August 2026)

Every camera-calibration design before the working pipeline of September: what
was tried, what was measured, what was learned, and what the code still uses.
Written on 2026-11-30 from the specs, the commits and the
[first end-to-end results](../RESULTS_first_end_to_end.md). "Not recorded" means no
result was found. Today's cameras come from the paint solve
([the pipeline](../Reference/pipeline.md)); what happened from September on is in
[Cameras and clip sync](cameras-and-sync.md).

**Concepts:** [Cameras](../Concepts/cameras.md), [Reprojection error](../Concepts/reprojection-error.md)


**Before trying something:** [what was tried and did not work](calibration-attempts/calibration-attempts-did-not-work.md)

| Date | Attempt | Outcome |
| --- | --- | --- |
| 2026-06-12 | [Per-play season tree (data layout)](calibration-attempts/2026-06-12-per-play-season-tree.md) | built, then replaced |
| 2026-06-21 | [Per-frame calibration by tracked keyframes](calibration-attempts/2026-06-21-per-frame-calibration.md) | built, not scaled |
| 2026-06-21 | [Automatic registration: classical detection and number reading](calibration-attempts/2026-06-21-auto-field-registration.md) | failed: numbers unreadable |
| 2026-06-22 | [One yardage hint per play](calibration-attempts/2026-06-22-hinted-field-registration.md) | failed: wrong labels |
| 2026-06-23 | [Hash rows crossed with yard lines](calibration-attempts/2026-06-23-hash-row-intersection-correspondences.md) | partial: exact points, wrong names |
| 2026-06-23 | [Labelling lines by homography consensus](calibration-attempts/2026-06-23-homography-consensus-labeling.md) | worked on clean frames only |
| 2026-06-26 | [A learned field-landmark detector](calibration-attempts/2026-06-26-field-landmark-detector.md) | built, never trained on real labels that shipped |
| 2026-07-04 | [A pretrained model names the lines, classical vision measures them](calibration-attempts/2026-07-04-pretrained-hybrid-field-registration.md) | worked per frame; assembly failed |
| 2026-07-06 | [One fixed camera centre for the whole play](calibration-attempts/2026-07-06-fixed-center-joint-solve.md) | worked: first full-play camera |
| 2026-07-08 | [Endzone camera: rotate the view by 90 degrees](calibration-attempts/2026-07-08-endzone-rotate90-calibration.md) | failed on coverage |
| 2026-07-12 | [Mask the players before finding hash marks](calibration-attempts/2026-07-12-player-masks-for-calibration.md) | kept; not enough for the endzone |
| 2026-07-15 | [Endzone camera from players seen by both cameras](calibration-attempts/2026-07-15-cross-camera-endzone-calibration.md) | failed on real footage |
| 2026-07-17 | [The missing 90-degree roll in the cross-camera start](calibration-attempts/2026-07-17-cross-camera-bootstrap-roll-fix.md) | fixed the bug, not the problem |
| 2026-07-22 | [Endzone camera from jersey identity](calibration-attempts/2026-07-22-jersey-identity-endzone-calibration.md) | correct pairs, far too few |
| 2026-08-17 | [Endzone camera from paint gathered over the whole clip](calibration-attempts/2026-08-17-endzone-static-mosaic-calibration.md) | worked in part; its pieces live on |
