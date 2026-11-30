---
type: findings
date: 2026-09-19
subject: identity-and-teams
play: play 1 unless it says otherwise
---

# Thuney and the Kansas City surplus named on the film (v78, v79)

Moved word for word. [Identity and teams](../identity-and-teams.md) · part 6 of 8 of one long entry · [before](../ball-and-play-events/2026-09-18-v76-is-invalid-the-film-readers-junk-flight-and-v77.md) · [after](../tracking-and-pairing/2026-09-19-v80-rejected-the-twin-stretch-rule-asks-both-cameras-v81.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Thuney, named by both films (23:20 machine clock; diag/pocket/sl_boxes_linemen.png, ez_boxes_qb.png).** 08r's
one rejected candidate that mattered was "sideline 197 <- endzone 139, rays 0.31 m" (its gate is 0.30, and the
endzone camera's wander is in that number). The sideline film: 197's box is on number 62 through 500-560 (the
jersey reads inside the box at 520; identity had him as "Bryan Cook" from a misread). The endzone film: 139's box
is on number 62 at 500-540 and identity names it Joe Thuney from the endzone OCR. Same man, two cameras, never
paired. v78 chain (chain_v78.sh, running): `08z --keep 139 --drop 197` (no overlap: one camera each; 139's
identity and roster build survive), 08x, dump, 07l, render, both blends. 86 (Thuney's pre-snap endzone track,
125-377) is left alone: a two-view id with endzone-only pre-snap rows would be drawn from the endzone alone there
and double the sideline's lineman. 211 (Suamataia by OCR) has its sideline box on a white jersey at 520 -- another
identity mess in the pocket, unchased.

**v78 delivered (00:15 machine clock, 2026-09-19).** diag/play_001_v78_hifi_720.mp4 + _sideline_blend / _endzone_blend.
= v77 + Thuney (139 <- 197). From the endzone camera (diag/catch/ez_pocket_v78.png) the left guard's avatar now
sits ON number 62 at 500-560 where v77 had it half a body-width to his right; the quarterback stays on 15. The
film reader AGREES with ball.json on all three (release 530, catch 562, receiver 74). Rulers 395-607: steps 5,
hops 0, census 1.18 (KC 11.23, up from 11.08 in v77): 197's sideline track ends at 565 and 139 is then drawn from
the endzone alone to ~590 while the sideline ids 157 (566-572, 1.2-1.4 m off) and 37 (578-608, 1.4-1.7 m off,
the camera's +1 m wander inside those numbers) stand near him -- one of them may be Thuney's later sideline
fragment and the other a neighbour; the sideline film decides (diag/pocket/sl_boxes_thuney_tail.png).
The sideline film after 565 (diag/pocket/sl_boxes_thuney_tail.png): Thuney (the red lineman engaged with BAL 98) has NO
sideline box at 572-614 -- 157, 37, 205 and 211 sit on other red men. So 139 drawn from the endzone alone on 566-590
is right, not a twin; v77 was missing him there. The KC 11.23 surplus is elsewhere and the film, id by id, is the
only ruler for it. **v78 = CURRENT BEST.** Suite 1243 passed; tree clean; everything pushed.

**The KC surplus, id by id on the film (00:40 machine clock; diag/pocket/kc_boxes_play.png, sl_boxes_66_49.png).** Frames
with 12 or more KC bodies: 61 of 213, all after the throw. The KC sideline boxes drawn on the film at 460/500/540/580:
every box on a red man except (a) 66, a 21-row fragment whose boxes sit at x 1913 -- the frame's right edge -- with
kit votes against KC (a stranger clipped at the border; the edge rule let it through), and (b) 12, whose late boxes
(581-609) sit on the same lineman as 76's (both boxes on one man at 590 and 604; 12's box is the upper part). 49 and
76 are two men (checked at 576). The bench people 51/47/52 carry KC labels but the off-field rules already drop them.
v79 chain (chain_v79.sh, running): 66 teamless (the loader drops teamless fragments), `08z --keep 76 --drop 12
--frames 581 609`, 08x, dump, 07l, render, sideline blend. Expected: census KC 11.23 -> about 11.0.

**v79 = CURRENT BEST (02:45 machine clock).** diag/play_001_v79_hifi_720.mp4 + _sideline_blend.mp4. = v78 + 66 dropped
(teamless) + 12 folded into 76 on 581-609. Rulers 395-607: steps 5, hops 0, census 0.99 (KC 10.93 / BAL 10.80) --
under 1.0 for the first time. Film checks (diag/catch/pocket_check_v79.png at 540/580/600, catch_check_v79.png at
562/608/614): every avatar on its man, Thuney beside 98 at 580, the pile as before; the reader agrees with ball.json.
The KC count by frame: 11 on 112 frames, 12 on 44 (395-434, right after the snap: 3 5 9 11 12 17 19 37 38 74 80 204
-- 17 the centre ends at 420 while 204 runs on, so the two are twins over 395-420; 19 and 166 are 6- and 8-frame
fragments), 10 on 51 and 9 on 5 (runs 435-442, 455-474, 501-508, 534-547, 602-607: a KC man missing). Next, in
this order, each against the film: 17/204 at the snap, the 19/166 fragments, then who is missing on the under-11 runs.

**The centre's post-snap twins (03:00 machine clock; diag/pocket/sl_boxes_centre.png).** At 396, 408 and 420 the boxes
of 17 (the centre, sideline to 420), 204 (sideline 210-499; pre-snap he is the quarterback's twin that qb_hold takes
out) and 166 (sideline 291-431) all sit on the same red lineman -- the centre after the snap; at 440 only 204 is
left on him. 19 (to 400) is the neighbouring lineman's fragment. v80 chain (chain_v80.sh, running): `08z --keep 17
--drop 204 --frames 395 499` and `--drop 166 --frames 395 431` (17 keeps the centre's identity and 08y's centre pick
at the snap), 08x, dump, 07l, render, blend. Expected: the 12-KC frames right after the snap go to 11.
