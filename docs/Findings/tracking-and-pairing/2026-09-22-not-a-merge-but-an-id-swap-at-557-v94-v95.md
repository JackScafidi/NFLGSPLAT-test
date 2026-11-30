---
type: findings
date: 2026-09-22
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# Not a merge but an id swap at 557 (v94, v95)

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 4 of 5 of one long entry · [before](2026-09-22-the-centres-tail-is-a-merged-box-and-it-moves-the-quarterback.md) · [after](2026-09-22-the-pre-snap-stretch-and-the-kansas-city-line-measured-on-v95.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

**10:50 -- not a merge: an id SWAP at 557 between the quarterback and the centre.** Sideline boxes: 80's track 79 sits
on the QB at 550-556 (x 1505-1513); at 558 80's OTHER sideline track (54) lands on the centre (x 1424, where 204's track
900 ended at 556) and from 570 track 79 continues on the centre (1465 -> 1563 by 607); the real QB runs on under 157's
track 37 (x 1503 -> 1609, 548-607, a second box on him at 548-556). The endzone's 80 (track 54) stays on the QB. So in
v93 the body drawn as 80 from 558 IS the centre (that is why "the QB at x -20" matched the film -- I matched the
centre), the QB is the body drawn as 157, and the centre "vanishes" only by id. Recipe (testing on a fresh copy,
`$S/play_copy3`): 204 <- 80 sideline track 54 (558-566) and track 79 (570-660); 80 <- 157 sideline track 37 (548-660);
37 <- 157 endzone track 25. The ball (08y --qb 80) then follows the right man after the throw. The 41-event "merge"
census still stands for the other cases (the RB's box over the QB at 450, Gray over Roquan at 516).
Measured on the copy: census 0.291 -> 0.235, steps 2 / hops 0, the QB (80) drawn 395-637 on the right man, the centre
(204) 395-634, id 157 gone; vanishings on the window down to 166 (407-420, pre-existing under the successor rule) and
Roquan's tackle (600-607). Ported to the live tables as v94 (render launched ~11:00). Lesson: the "phantom" 157 was two
different men's boxes (the tackle's in the endzone, the quarterback's in the sideline), and the sideline id 80 carried
two tracks that both slid onto the centre after the throw -- a same-camera SWITCH the 08t pass did not cut because the
switch happens where two men stand 0.4 m apart. Read per-camera tracks with x over time (a table, six lines) before
believing any body's id after an engagement.

**v94 rendered (machine clock ~07:30, 2026-09-22): `diag/play_001_v94_hifi_720.mp4` + `_sideline_blend` / `_sideline_sbs` /
`_endzone_blend`. CURRENT BEST, film-checked.** 07l on 395-607: live steps 2, hops 0, census 0.23 (KC 11.10 / BAL 11.06).
Pocket check 550-600 (`diag/pocket/pocket_v94_check.png`): the quarterback's body stands behind the line where the
film's 15 is, the centre is back beside Thuney against 98, no red body missing. Tables `*.v94`; the Film Room on v94
(Version 8). KC names set from the endzone jerseys (204 Humphrey 52, 37 Suamataia 76, 76 Trey Smith 65, 12 Taylor 74,
11 Kelce 87) -- they feed the rendered numbers from the next render on. Remaining on the window: 166 (407-420, the
centre's other id at the snap, 14 frames), Roquan's tackle 600-607 (moving, by design). The 41 grown-box events are the
next data-step candidate; every id in a pile deserves the per-camera x-over-time table before it is trusted.

**v95 rendered (2026-09-22, machine clock ~09:00): `diag/play_001_v95_hifi_720.mp4` + `_sideline_blend` / `_sideline_sbs` /
`_endzone_blend`. CURRENT BEST, film-checked.** v94 + two row drops read off the 09c audit: id 166's sideline rows 395-435
(a second box on the centre at the snap -- KC read 12 at 396-406) and Roquan's fragment boxes 520-528 (61-68 px of a
100 px man, 2 m across; his hole now bridges to his tackle rows). 07l on 395-607: live steps 2, hops 0, census 0.18
(KC 11.05 / BAL 11.06). Film checks: the snap pocket 398-428 (`diag/pocket/snap_v95_check.png`) and the tackle 510-560
(`tackle_v95_check.png`) both match. The vanish list on the window is empty but for Roquan's tackle 600-607 (moving,
by design). Tables `*.v95`; the Film Room on v95 (Version 9).
