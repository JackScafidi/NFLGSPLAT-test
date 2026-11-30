---
type: findings
date: 2026-09-17
subject: placement
play: play 1 unless it says otherwise
---

# Bodies on the ground, box containment, the snap-aware hold

Moved word for word. [Placement on the field](../placement.md) · part 3 of 8 of one long entry · [before](2026-09-17-ghosts-from-the-endzone-lead-in-the-join-jump-hold-v54.md) · [after](2026-09-17-the-real-baseline-the-hole-hold-v55-and-a-gait-threshold.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Bodies on the ground -- measured and NOT adopted (20:10).** Hypothesis: the tackled men are drawn
standing because the fit's tilt prior (weight 10 past 20 deg) forbids lying, so gate it by the box
(sideline h/w under 0.7: linemen's p5 is 0.87, the tackled men 0.46-0.58; 0.9 also caught crouched
linemen 4 and 17 pre-snap on 110 frames each). Built: Mono2DConfig.lying (the lean must be at least
60 deg), 05p --lying-aspect, timeline.lying_frames + build_timeline(lying=) skipping the tilt clamp,
tests/test_lying.py. Probe on ids 184/28/55 (55 has no fit at all: no keypoints pass the filter).
Same-recipe control vs lying prior, world tilt through the timeline, id 184 at 642-660: control
20-36 deg, lying 142/140/115/80/52/46/56 -- past horizontal, the pelvis inverted; the fit's own
upper-body reprojection 16.7 -> 21.2 px, lower unchanged; the footage strips (diag/lying_v54/) look
the same for both: a folded body along the man at 642-651, standing up at 654-657 while he is still
down. The shipped fit ALREADY renders the tackler prone (v54 strip 184 at 640-652) from a folded spine
at 24 deg of pelvis lean: the 24 deg I first read as "standing" was the pelvis, not the body. What
remains wrong is 654-660 (he rises early) in both. The prior ships opt-in (05p default 0); the
timeline's no-clamp on lying frames stays (it never fires on the shipped fits; a gate, not a change).
Also: a first per-frame tilt reading taken on the raw records (24 vs 102 deg) was in the cache's
frame, not the world's -- measure through the timeline's states.

**Box containment is not the ghost test either (20:00).** Endzone-placed lead-in frames projected
into the sideline image, "inside any sideline box dilated a quarter body sideways": 198 0.72 (it
stood beside KC 65 on empty turf: the neighbour's box covers it), 40 0.18, real men 37/38/17 1.00,
74 0.96, 164 0.94, 170 0.47. Nearest box bottom in body heights: ghosts 0.57-0.60, real 0.26-0.48
-- the same 1 m ambiguity as the metres. What does separate 40 is TIME: before the snap a set man
does not move, so a lead-in that stands 2.7 m from where the sideline finds him and slides in is
the endzone's error. Rule: before play_end.json's snap every beyond frame is measured against the
join point (per frame); from the snap on, the join jump. Test added; A/B below.

**Snap-aware hold A/B (20:45), 300-483, hold 0.8 m.** Join-jump only (v54): KC 10.73 / BAL 11.36,
exactly 11/11 on 56 frames, BAL >= 12 on 62, id 40 drawn on 30 of 360-397. Per frame before the
snap + join jump after: KC 10.73 / BAL 11.21 (pre-snap 10.32 / 11.00, live 11.14 / 11.42), exactly
11/11 on 69, BAL >= 12 on 33, id 40 on 1 of 360-397, live hops 4, pile pairs 9. KC pre-snap loses
half a man (74 and 164, real linemen whose endzone depth sat 1.1-1.3 m off their sideline join).
Tried "hold": keep those pre-snap frames AT the sideline's join point instead of dropping them (a
set man has not moved). Rejected: KC pre-snap 10.32 -> 10.39 only, BAL 11.00 -> 11.19, exactly
11/11 69 -> 54, and a new pile pair 1-40 (22 frames): 40's held lead-in lands on the man already
drawn as id 1 -- the lead-in was a second copy, and dropping it was right. PRESNAP = "drop" ships
(endzone_only_rule.PRESNAP; "hold" kept as the measured alternative). v55 launched 20:50 with it.

**The double body on KC 76 (37 + 166, 41 frames within 0.6 m) is a DEPTH error, not two boxes
(21:15).** Every pile id draws within 3-18 px of its OWN sideline hip keypoints (166 13 px, 37 3 px,
19 18, 204 9, 17 11, 1 7): both bodies sit on their detections in the sideline image, and those
detections are 88 px apart -- adjacent linemen stacked along the sideline's depth axis (field y).
The zoomed two-camera crop at 380 (diag/census_v53/line_zoom_380_400.jpg) shows it: in the
sideline 11, 166, 37 are three men in a row; in the endzone 37 is on 76 with keypoints and 166's
skeleton stands a metre beside 76 on turf with nobody under it. 166 is sideline-only there (its
endzone pairing is 472-562), so its y is the sideline's own foot-point depth, off by ~0.5 m in the
line cluster, which puts it inside 37's 0.6 m. Sideline box IoU (0.36) and keypoint distance (88 px)
cannot call it a duplicate because it is not one: it is a man drawn half a metre into his
neighbour. The fix is depth for one-view bodies in the line (an unpaired endzone id for the same
man is among the 68 endzone-only ids left out), i.e. the pairing thread of 09-08/09-10, not a
twin rule. Left open.
