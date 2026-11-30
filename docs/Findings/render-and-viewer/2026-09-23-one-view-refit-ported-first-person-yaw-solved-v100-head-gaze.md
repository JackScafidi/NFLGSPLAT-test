---
type: findings
date: 2026-09-23
subject: render-and-viewer
play: play 1 unless it says otherwise
---

# One-view refit ported, first-person yaw solved (v100), head gaze not wired

Moved word for word. [Render and viewer](../render-and-viewer.md) · part 8 of 14 of one long entry · [before](../cameras-and-sync/2026-09-23-the-refined-endzone-camera-downstream-v99-not-ported.md) · [after](../placement/2026-09-23-placement-re-tuned-on-the-corrected-endzone-camera-closed-no.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**One-view refit PORTED (2026-09-23 ~08:05).** 05p with today's fit code (hard hinges, temporal weight 3) on the copy: 53
players, 2,591 one-view frames fitted, reprojection median 16.5 -> 3.0 px, body-frame joint speed p50 0.19 -> 0.39 m/s.
Swapped into the legacy cache on its own keys (2,588 records; two-view records untouched): loader rulers 2 / 0 / 0.16
unchanged; 09d jerk 10 -> 5, L leg 6.4 -> 5.8 %, R leg 4.2 -> 3.9 %, trunk 0 -> 2 (84 at 404-406, a rusher's stance
to check), arms 5.8 -> 8.3 / 11.0 -> 11.3 (the football ruler). Live poses_refit.json replaced (backups .v99 and
.pre_mono; the full 05p output kept as poses_refit_mono_2026-09-23.json). v100 chain launched. Film checks after:
the arms at 420-500, id 84 at 404-406, the tail.
Film check of id 84 at 400-410 (diag/lean_84_404.png): a Raven driving low into the KC line, bent ~70 deg -- REAL; the
new one-view records catch a lean the legacy ones missed. Viewer Version 17 = the v100 joints (the copy's export,
same config as live now).

**The first-person yaw, resolved on the film (2026-09-23 ~08:40):** the triangulated shoulders of the QB face 97 deg at
500 with a normal 0.38 m gap and match both cameras' left/right labels (sideline 9 px as-labelled vs 54 swapped;
endzone 34 vs 39, shoulders overlapping in that view). Film strips (diag/qb_shoulders_side.png, _end.png): the
sideline camera sees the "15" on his BACK at 470-500 and the endzone camera his profile -- his torso faces the far
sideline; his head turns downfield. The fit is right; the first-person camera needs a HEAD yaw, not a torso yaw.
Next: head yaw from the COCO face keypoints (nose against the ears' midpoint, one visible ear = a quarter turn) per
camera, into the export as a per-body gaze; the viewer uses it where present, the play-derived gaze elsewhere.
head_yaw on play 1: sideline 2,234 body-frames / 37 ids, endzone 6,786 (a coarse instrument: "away" = pi, one ear = 0.35
pi). QB: 103 deg (away from the sideline camera) at 480/520, -140 at 528, -180 at 540 (endzone) = downfield for the throw.
Next: 05k exports {pid: {frame: [heading, conf]}} as "gaze"; the viewer's first person uses it where conf >= 0.5, held
and smoothed, else the play-derived gaze.

**v100 rendered (machine clock 2026-09-23 07:04): `diag/play_001_v100_hifi_720.mp4` + `_sideline_blend` / `_sideline_sbs`
/ `_endzone_blend`.** v99 + the one-view refit with today's fit code on the endzone-blind frames. Film check: pocket
420-500 and whole field 420/500/580 as v99 (no regressions), the one-view bodies more articulated. v100 = CURRENT BEST
(tables *.v96; poses_refit.json = the same-keys merge, backups .v99 / .pre_mono). Next: the gaze export into the
viewer (Version 18), then the placement re-tune on the corrected endzone camera as the next unit.

**Head gaze from the face keypoints: measured, NOT wired (2026-09-23 ~09:45).** `pose/head_yaw.py` + 05k's `gaze` export
(27 ids, 6,417 readings on v100). Ruler: fast men (> 3 m/s) look where they run; 78 readings on both cameras. Heads
are 8 px (sideline) / 21 px (endzone) nose-to-ear and the keypoints sit on helmets: sideline one-ear 118 deg off
(median, n 28), endzone "both ears no nose = facing away" 94 deg off (n 18; a helmet's ear holes show from behind and
from the side); only the sideline facing-away (8 deg, n 14) and the endzone one-ear (26 deg, n 17) read. On the
quarterback (film strips both cameras 430-520): 430-450 is the PLAY-ACTION FAKE -- he faces his own end zone, the
endzone one-ear reading (63 deg, backward-right) is right and the play-derived gaze (attack direction) wrong; 480-520
he looks downfield and the sideline facing-away reading says the far sideline (103 deg) -- exactly the "faces the
sideline" the user reported, re-created. Net: the viewer keeps the play-derived gaze (Version 17 rule), the export
stays as raw material. Two cancelling sign errors fixed in head_yaw (world heading facing+yaw; the one-ear side): the
play's readings are unchanged, the three-point case (1 reading on the play) flips. Viewer Version 18 = v100 joints.
