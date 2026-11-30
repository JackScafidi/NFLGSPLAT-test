---
type: findings
date: 2026-09-21
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The two missing Ravens after 434 were in the tables (v90 in progress)

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

## 2026-09-21 evening -- the two missing Ravens after 434 were in the tables (v90 in progress)

**Read off the film with 09b (both cameras, 400-600):**
- **id 15 = id 168** (the rusher on KC id 37): 168 is born at 470 as the taller of two boxes on one body, the twin rule
  dropped it 470-481, and 15's own track ended at 485 (so the census read 10 there). Folded 15 <- 168: one body 395-637.
- **id 4 (the rusher on KC 65, jersey 92 Madubuike by the endzone film)** is hidden behind 65 from the sideline camera
  from 448 (65 is between the camera and him; at 24 deg elevation a man 1 m behind another is three-quarters hidden), and
  the endzone camera -- BEHIND the offence, the OL's backs to it -- boxes him under three endzone-only ids in turn:
  198 (to 478; ground points agree with 4's sideline to 0.5 m on 400-442, id 40 stands 3 m away), 136 (479-507, going
  down beside 65), 112 (524-607, up again, between 65 and the right tackle). Folded all three into 4 --cam endzone.
- **id 1 (chip-blocked by the tight end 400-424)** is boxed by NO camera after 428: hidden behind id 40's man / the right
  tackle from the sideline, unboxed in the endzone (03e at 2560 px on the endzone 420-520: 36 candidates, no run of 12).
  Honest gap, like man B (157, 501-546).
- **id 194** was a second box on id 40's man 467-504 and four frames on 4's man 505-509; removed (08za). Folding its
  505-509 into 4 extended 4's sideline span to 509 and turned his REAL endzone stretch 444-503 into a hole the hole
  rule extrapolated to a 5 m hump (steps 2 -> 14): a fold that adds frames at the END of a span changes what the span
  rules see in between.
- **id 4's one stray sideline box at 465** (the tracker re-associated another man's detection 22 frames after the loss)
  was the join the beyond-span rule measured (2.73 m) and dropped his 38 real endzone frames with; `08za_drop_rows`
  (new) removes a row, keypoints follow. Corrections must beat what they correct: the 198 fold measured WORSE (steps
  2 -> 7) until this box was found.
- **id 212 = id 40's track pair continuing (sideline 45, endzone 45)** but its boxes are merged with 65 in the sideline
  and overlap 4's in the endzone: folding it in made the same-body test drop 4 again (census 0.728 -> 0.779). Reverted;
  40 still vanishes 593-607.

**Rules changed (all A/B'd through the real loader, knobs passed at call time; commits fd6a5a1, 9f57a98):**
- `beyond_sideline_span`: the same-body test asks the endzone's boxes -- a sideline man within 1.2 m is the same man
  unless he has his own endzone box apart from this body's (SAME_BODY_APART_IOU 0.3). Census 0.770 -> 0.728.
- `stand_still`: STAND_BRIDGE_MAX_FRAMES 50 -> 60 (4's hole is 51 frames; 0.728 -> 0.61); a hold inside a hole runs to
  the hole's far end (STAND_HOLE_HOLD_TO_END; 0.61 -> 0.498); the seam's length follows the distance and eases in/out
  (STAND_SEAM_STEP_M 0.15; steps 8 -> 2, hops 1 -> 0). A latent KeyError in the hole-lock's fallback fixed (test).
- **Rejected:** a fragment-box rule (drop sideline boxes far shorter than the track's height; 40's 571-592 boxes are
  35-49 px of a 100 px man with bottoms 2-3 m off): whole-track median 0.5 -> steps 0 but census 0.54 + a hop;
  recent median + rising bottom 0.6 -> steps 5, census 0.549. The fragments are the anchors the holds and same-body
  tests use. 40's 2.5 m swing at 568-592 stays (not a step, not a vanish).

**Rulers 395-607: v89 steps 2 / hops 0 / census 0.944 -> now 2 / 0 / 0.498** (KC and BAL each ~0.25 off eleven).
Remaining vanishings: 1 (435-607) and 157 (501-546), both unboxed by both cameras; 40 (593-607); 139 (596-603).
Tables snapshotted `*.v90`; the v90 render chain launched ~19:40.

**Correction (same evening, before v91):** the endzone-only id 112 (524-607) is NOT id 4's man. Its own identity votes
read jersey 90 (David Ojabo) and the endzone frame at 600 shows the 90 on the man right of the right tackle; the man
on KC 65 from 528 wears 92 (Madubuike = id 4's man; the votes on track 45 read 92, which is why v86 named 198 and 212
"Madubuike"). So from 528 id 40's tracks (sideline 45, endzone 45, and 212 after the cut) are id 4's man, and 112 is
id 40's (Ojabo) -- 40's own tracks (to 526/538) were Ojabo all along, not "Kyle Hamilton": the 14 is id 28. Read the
jerseys in the ENDZONE camera (they face it) before pairing two men 1 m apart. Also on the film: 171 -> 55 (Roquan's
tackle on the tight end; 60 a second box; 55's box on Hamilton from 600), 6 -> 78 (the far-side corner), 84 -> 83 (the
nose tackle), 30 -> 180 (the same track pair). Fold script `$S/folds_v91.sh`, names `fix_names_v91.py`; applied after
the v90 chain ends (the blends re-read the tables).

**v91 (render launched ~19:55):** the film-true untangling of Madubuike (4) and Ojabo (40) from 528 measured WORSE
(steps 12, hops 6, census 0.911): giving id 4 the sideline track-45 rows 528-660 extended his sideline span past his real
endzone stretch 444-527, which the hole rule then treated as a long hole and deleted beyond HOLE_REACH of either end
(452-519 gone) -- the same trap as 194's four frames an hour earlier. Reverted; v91 = v90 + the span-safe folds only:
171 <- 55, 60 (Roquan's tackle; 171's pile fragments 550-570 and 55's rows on Hamilton 600+ dropped first), 6 <- 78,
84 <- 83, 30 <- 180, and the names (4 Madubuike 92, 40 Ojabo 90, 28 Hamilton 14, 15 Oweh 99, 171 Roquan 0, 2 Marcus
Williams 32). Rulers: steps 2 / hops 0 / census 0.465. CAVEAT: after 528 the body drawn as 4 is Ojabo and the body
drawn as 40 is Madubuike (the census and the render are unaffected; the click-to-id names are swapped for those two).

**Candidate for tomorrow, measured on a scratch copy with the film-true folds applied (`$S/probe_holes.py`):** a hold_holes
variant that keeps an endzone track inside a LONG hole where it forms a continuous chain from the hole's near end
(first point within HOLD_M of the sideline's, then <= 0.6 m x gap per step, gaps <= 5): census 0.911 -> 0.714 at steps 2 /
hops 0 (0.3 m / gap 3 kept only 6 frames: the endzone's depth jitter breaks a tight chain). Two more things stand in the
way of the film-true ids: the beyond-span TAIL join is measured against a fragment box (40's 522-526, 70 px of a 100 px
man) and reports lead-in and tail as one entry, so Ojabo's 112 rows die with the pre-snap lead-in; and a hold whose
last box is an ended endzone track dies on the cover test at once (4's 494-519).

**v91 rendered (20:40 machine clock): `diag/play_001_v91_hifi_720.mp4` + `_sideline_blend` / `_sideline_sbs` / `_endzone_blend`.
CURRENT BEST, film-checked.** 07l on 395-607: live steps 2, hops 0, census 0.46 (KC 11.12 / BAL 11.18). The pile checked
against the film at 440-607 (`diag/pocket/pile_v91_check.png`): the Ravens hidden behind KC 65 drawn where the film has
them, the left pile (98, 99, the nose tackle) three white bodies for three white men, Roquan on the tackle. Tables
`*.v91`; the Film Room republished on v91 (Version 5). Next: the three rule refinements in `$S/patch_three_rules.py`
(same-team same-body test, the hold at the start of an over-cap hole, the hole chain) -- A/B via `probe_ab_three.py`
on the live tables and on the film-true scratch copy (`$S/play_copy`, 2.6 GB).

**Three refinements measured alone, live tables (v91) and the film-true scratch copy, 21:10:**
- same-team same-body test (a Raven next to a KC man is not his copy): live census 0.465 -> 0.789, copy 0.826 -> 0.972.
  REJECTED on both: it re-admits endzone-only bodies beside the other team (KC 17's rows 441-471 drawn, id 4's 508-545
  lost to the box-apart test against 40's Ojabo box). The old any-team distance test was doing real work; a principled
  refinement lost twice (23rd case).
- a hold at the start of a hole longer than the bridge cap: live unchanged (no such hole), copy 0.826 -> 0.836 (id 1's
  14 frames at 421 back, nothing else): neutral, kept OFF (STAND_LONG_HOLE_HOLD False, test sets it).
- the endzone chain inside a long hole (HOLE_CHAIN_STEP_M 0.6, gap 5): live unchanged, copy 0.826 -> 0.629 (id 4 drawn
  to 493 instead of 451). ADOPTED (default on); a fold that lengthens a span across a real endzone stretch no longer
  deletes it. The film-true Madubuike/Ojabo assignment still measures 0.629 against v91's 0.465: the beyond-span
  tail join on 40's fragment boxes (522-526) and id 4's dead hold after 493 (an ended endzone track has no cover) remain.
