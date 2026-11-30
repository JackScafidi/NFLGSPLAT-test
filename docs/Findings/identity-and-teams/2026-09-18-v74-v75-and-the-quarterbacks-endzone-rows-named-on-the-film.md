---
type: findings
date: 2026-09-18
subject: identity-and-teams
play: play 1 unless it says otherwise
---

# v74, v75, and the quarterback's endzone rows named on the film

Moved word for word. [Identity and teams](../identity-and-teams.md) · part 4 of 8 of one long entry · [before](../cameras-and-sync/2026-09-18-the-endzone-camera-wanders-in-depth-the-per-frame-veto.md) · [after](../ball-and-play-events/2026-09-18-v76-is-invalid-the-film-readers-junk-flight-and-v77.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**v74 reviewed against the film (19:45 machine clock; diag/catch/tackle_check_v74.png, review_v74/strips).** The
tacklers' fall works: 28 and 55 (within 1.5 m of the carrier on the down frame) pitch onto him and the three lie
in a pile on the film's spot, extended the film's way, at 608-614. The timing was early: the render is flat at 604
where the film's three are still upright, going down at 608 and flat by 610 -- "down" as read off the film (the
knee or the body first touching, 08y --down 607) is mid-fall. render/tackle.py FALL_SETTLE 3: the fall ends three
frames after the down frame (committed, tests updated). v74 also carried the rejected per-frame veto (steps 15),
so it is not a candidate; v75 = the tacklers + the settled fall + the veto off, rendering with its sideline blend.

**v75 = CURRENT BEST (20:30 machine clock).** diag/play_001_v75_hifi_720.mp4 (215-615) with diag/play_001_v75_sideline_blend.mp4
/ _sideline_sbs.mp4. = v73's timeline (the veto off) + the tackle: the carrier and the two tacklers within 1.5 m
of him go to the turf with the fall ending three frames after the down frame. Against the film through the
sideline camera (diag/catch/tackle_check_v75.png at 590-614): upright wrap at 590-604 like the film, going down
at 608 with the film, flat on the film's spot and along the film's direction at 612-614. The whole-clip check
(diag/catch/catch_check_v75.png at 300, 420, 528, 562): the formation, the snap, the throw and the catch on
their players. Rulers are v73's (same timeline): play window 395-607 steps 5, hops 0, census 1.25. Suite 1241
passed. The endzone-only body-frames during the play are 150 of 4731 (3.2 %, at most 17 on any id), so the
common-mode correction of the endzone camera's wander would touch little; not built.

**Where the day ends.** The user's question is answered and fixed: the ball goes to Noah Gray, and the film reader
(09a) would now flag a wrong receiver on its own. Open, in value order: (1) the pocket after the throw -- the
quarterback has no endzone rows after 511 and 170 is a chimera (a per-stretch identity check against the film);
(2) the endzone camera's depth wander while panning (a players-as-ruler refit of its pose during the play);
(3) the far-sideline receiver 77's twins after 624 (outside the clip now); (4) the pile's lying poses are
synthesised, not fitted (the detector loses the men on the ground).

**The quarterback's endzone rows, named by the film (20:45 machine clock; diag/pocket/ez_boxes_qb.png).** The endzone
BOXES of the candidates drawn on the endzone frames: 170's box is on number 15 (Mahomes) at 524, 532, 540, 556,
572 and 600 (on a lineman at 500); 164's box is on him at 516 and drifts onto number 52 (Humphrey) by 556; 139 is
Thuney (62) throughout. So 170's endzone track becomes Mahomes at about 516 -- the "chimera" of the last entry is
an endzone track switch, not a sideline one -- and the fix is a range fold: `08z --keep 79 --drop 170 --frames
516 634` (both cameras; 170's sideline rows on frames where 79 has its own are the lineman twin and are dropped,
where 79 has none they are his). Running as chain_v76.sh: the fold, 09a, 08y --from-film, 08x, the dump, 07l, 05q
overlays of 520-580 on both cameras (diag/pocket_v76/), then v76 with its sideline blend. The check: 79's endzone
skeleton on number 15 at 540 with the depth the endzone gives, and the rulers not worse than v73's (steps 5, hops
0, census 1.25).

**The quarterback wears a lineman's build after 511 (20:55 machine clock).** identity_resolved: 80 (377-511) is
'P80' with the default build; 79 (511-657) is 'P79' with role OL and 08n's OL build, 1.96 m / 315 lb -- Mahomes
rendered as a tackle for the second half of the play. Two endzone-only fragments carry his name from the endzone
OCR of number 15: 93 (197-237) and 95 (214-220), with the roster build. Queued as chain_v77.sh after v76: 79
folded into 80 (one quarterback id, no passer chain: 08y --qb 80), 80's identity replaced by 93's (Patrick
Mahomes, 15, the roster build; the OL role dropped), then 08x, the dump, 07l, v77 and its blend. Not folding
93/95's rows in: they sit pre-snap where qb_hold draws him, and a track that "starts" at 197 would silence that rule.
