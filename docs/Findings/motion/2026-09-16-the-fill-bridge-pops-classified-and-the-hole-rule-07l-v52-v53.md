---
type: findings
date: 2026-09-16
subject: motion
play: play 1 unless it says otherwise
---

# The fill bridge, pops classified, and the hole rule (07l v52, v53)

Moved word for word. [Motion and smoothness](../motion.md) · part 26 of 32 of one long entry · [before](../rulers/2026-09-16-hip-triangulation-retracted-the-endzone-side-was-half-a-second.md) · [after](../tracking-and-pairing/2026-09-16-twins-on-the-live-play-and-ids-that-start-mid-play.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**07l v52 = v51 + the 10-frame fill bridge (21:00; the v48 render's timeline).** Live steps 5, hops
4 (37 @376, 166 @300, 74 @419, 17 @414), root jitter live p90 0.0119 -> 0.0115, census live 1.50 ->
1.32 (KC 10.78, BAL 11.34), whole clip 2.51 -> 2.42, hinges 0/0, joints p50/p90/p99 0.0106 / 0.0327 /
0.0689 unchanged, 13958 body-frames drawn (v51 14127). Render v48 = this timeline on the same cache,
strips auto-cut to scratch review_v48.

**Pops, classified (21:05, scratch probe_pop_classes).** The 32 pops on the live play are all GAP pops
within one id -- absent for 2 frames at the median, back 0.17 m away -- and not one is a fragment
handover (no id end is followed within 6 frames and 1 m by another id's start). They sit on ids in
the line and the pile (166: 5, 40: 4, 11 / 13 / 204: 3 each). Separately, 12 ids START mid-play with
no predecessor (37 @340, 38 @345, 74 @366, 40 @368, 80 @377, 39 @384, 167 @411, 197 @435, 84 @437,
198 @453 ...) and 7 END with no successor -- bodies appearing from nowhere and vanishing for good,
the rules admitting an id late (span, endzone-only, edge) or a fragment ending. A two-frame
absence with the body 0.17 m away is not a detection gap (the bridge is 10 frames): a timeline rule
removes the body on those frames -- the dedupe box when two bodies pass within DUPLICATE_M is the
suspect. Probing which rule and how close the nearest other body stood.

Lowest-ankle foot point on the corrected ruler (21:10): endzone pelvis |d| 9.8 / 19.0 (mean of both
ankles, shipped) -> 10.1 / 20.1 (lowest, endzone) / 10.1 / 19.8 (both cameras); census 1.32 -> 1.37,
root jitter p90 0.0116 -> 0.0122 / 0.0125; hops 4 -> 3, steps 5 -> 4 / 3. Worse on the ruler it was
built for and on census and jitter, better on two counts of small hops: DENIED for good. The mean of
both ankles stays.

Pop cause (21:15, scratch probe_pop_cause; the ground handed to build_timeline captured, then the
drawn states): two classes. (A) 18 pops where the id is NOT in the ground on the missing frames and
both neighbours are sideline-only (1, 11, 13, 19, 195, 82, 166 x5, 167, 197): a 1-5 frame hole in a
long-lived sideline id's detections; the bridge fills it, then dedupe_frames deletes the filled
frame because it is unanchored (no sideline detection of this id on that frame) and another body
stands inside DUPLICATE_M -- the rule built for fragment tails (a second id riding a detected man)
firing on a momentary dropout of the man himself. (B) 14 pops where the id IS in the ground and the
nearest other drawn body is 0.06-0.44 m away on the missing frames (204, 171 for 8 frames, 40, 17):
two ids on one man, the box killing this one on the frames it is filled and sparing it where it is
detected -- twin flicker. Remedy for (A): a filled frame whose id has a sideline detection within a
few frames on BOTH sides is a hole, not a tail, and stays anchored. Remedy for (B) is the twin
question (08o folds twins on the tracks; a stretch-consistent dedupe in the timeline would be the
render-side answer). Building (A) first; rulers = pops, census, hops, steps.

(A) built as `timeline._holes_by_frame` + `dedupe_frames(holes=)` (HOLE_REACH, commit c59c01b): an
interpolated state whose id the sideline detected within 6 frames on both sides is kept outright.
A/B on the live play (21:30, scratch probe_hole_ab): pops 32 -> 10, drawn body-frames 3561 -> 3601,
live hops 4 -> 4, steps 5 -> 5, census 1.32 -> 1.32 (KC 10.78 -> 10.96, BAL 11.34 -> 11.41), root
jitter p90 0.0116 -> 0.0129, p99 0.0606 -> 0.0692, duplicates dropped 1251 -> 1042; reach 12 takes
pops to 4 but the census to 1.45. ADOPTED at 6: twenty-two fewer vanish-and-reappear events per
live play for 1.3 mm/frame^2 of root jitter at p90. 07l v53 and render v49 (chained behind v48)
carry it. The 10 pops left are class (B), the twins.

**07l v53 = v52 + the hole rule (21:40; the v49 render's timeline).** Live steps 5, hops 4 (same
four), root jitter live p90 0.0115 -> 0.0125 (p99 0.0607 -> 0.0680), census live 1.32 (KC 10.96,
BAL 11.41), whole clip 2.42 -> 2.46, hinges 0/0, joints p50/p90/p99 0.0107 / 0.0329 / 0.0689,
14131 body-frames drawn (+173 over v52). The jitter cost is the readmitted filled frames; pops are
the number that moved (32 -> 10) and 07l does not print them yet -- probe_pops does.
