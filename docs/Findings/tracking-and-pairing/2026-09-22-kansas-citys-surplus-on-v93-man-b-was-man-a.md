---
type: findings
date: 2026-09-22
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# Kansas City's surplus on v93: man B was man A

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 2 of 5 of one long entry · [before](2026-09-21-v92-and-v93-the-film-true-ids-ported.md) · [after](2026-09-22-the-centres-tail-is-a-merged-box-and-it-moves-the-quarterback.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

**KC's +0.15 on v93 (33 frames at 12-13 in six short runs, 06:40):** read on the film, not twins: the centre (204) and the
quarterback 0.2-0.5 m apart at 547-556 are two men standing together after the throw; the centre and Thuney (139) 0.2 m
apart at 436-440 are two men side by side on the nose tackle whose boxes overlap (the ground points coincide, the men are
0.7 m apart along the camera's line of sight). The twelfth KC body at 547-556 is one of {3, 5, 11, 12, 37, 74, 76, 77, 80,
139, 157, 204}: eleven roles (5 OL, 2 TE, 2 WR, RB, QB) and man B (157) -- so either 157 doubles one of the linemen or a
WR id is a second box; needs the KC jerseys read in the endzone film at 547-556 the way the Ravens' were. Not done.
A "successor must be newborn" hold rule tried and left off (it disarms the box-twin protection); "a teammate inside the
twin radius is not an exempt neighbour" measured neutral on play 1 and kept on (principled, no cost).
**Lead on the twelfth KC body at 547-556 (07:00):** the endzone frame at 550 boxes the LEFT TACKLE (76 Suamataia) as id
157, and the centre (52 Humphrey) is hidden behind Mahomes there; the sideline frame draws 204 on the red man beside
Thuney (the centre) and 157 on the man engaged with Oweh (99); the timeline puts 37 at y -3.6 (the tackle's spot), 157
at -1.0 and 204 at -0.5. So 37 and 157 may be one man (the tackle) under a sideline id and an endzone id, and 204's
stored name "Suamataia 76" is a wrong jersey vote (it is the centre). Same recipe as the Ravens: per-camera tracks,
jerseys in the endzone film, fold per camera, measure on a copy first. Not done.

**07:45 -- man B was man A.** Per-camera tracks at 538-562: id 37 = sideline track 25 (y -4.5) + endzone track 37 (y -4.1);
id 157 = endzone track 25 on the SAME spot (y -3.6) + sideline track 37 whose boxes are fragments (72-111 px of a 150 px
man) with bottoms that put him at y -1.0. One man, the left tackle (76 Suamataia, boxed 157 in the endzone frame at 550);
the second body between the guard and the centre from 547 was a phantom, and his 501-546 "hole" a phantom too. Folded
37 <- 157: vanishings on the window drop to 171 (8) and 139 (1), but the census goes 0.305 -> 0.498 because the centre
(204) then loses 557-607: hidden behind Mahomes for the endzone camera, his nearest sideline body becomes the QB 0.5 m
away and the gap-branch same-body test (same_body_gap_m) drops his endzone tail. 157 was, by accident, the body that
kept him. A span-length gate on the same-body test measured worse (0.671). LIVE TABLES RESTORED TO v93 (the phantom
stays, the centre stays); the folded state is on `$S/play_copy2` for the next step: the gap-branch test needs the id's
OWN last sideline point against the neighbour's -- the sideline had the centre and the QB 0.5-1.1 m apart at 556, two
men -- before it calls the endzone tail a copy. Also 204's stored name is a wrong vote (he is the centre, not Suamataia).
