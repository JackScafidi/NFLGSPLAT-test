---
type: findings
date: 2026-09-18
subject: ball-and-play-events
play: play 1 unless it says otherwise
---

# v76 is invalid: the film reader's junk flight, and v77

Moved word for word. [Ball and play events](../ball-and-play-events.md) · part 5 of 8 of one long entry · [before](../identity-and-teams/2026-09-18-v74-v75-and-the-quarterbacks-endzone-rows-named-on-the-film.md) · [after](../identity-and-teams/2026-09-19-thuney-and-the-kansas-city-surplus-named-on-the-film-v78-v79.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**v76 is INVALID: the film reader fed a junk flight into the render (21:40 machine clock).** After the 170 -> 79 fold
the film reader named "release 520 from 197, catch 557 by 79" -- a 2.1 m, 4 m/s "flight" from a lineman's box into
the quarterback's own -- and 08y --from-film took it, so v76's ball goes to the quarterback. Why: the fold dropped
170's sideline boxes on 74 frames (the lineman twin), which had been masking a region beside the quarterback; the
slow blobs there (3-5 px/frame, a wandering cloud over 521-567) grew into 15-24-inlier tracks with a box at each
end and outscored the real flight (7 inliers, 353 px) on inliers. Fixes (tracking/ball_film.py, 08y): a grown
track keeps only if its own speed is a ball's (6-60 px/frame); a flight must cover MIN_LENGTH_PX 100; with a box
at each end the LONGEST track wins, then inliers; and 08y refuses a flight under MIN_SPEED 8 m/s. On the current
data the reader now picks 540-558 (353 px) -> 79/80 to 74 again. The lesson is the same as the day's: a reader
that names a receiver must be gated on what a pass IS (long, fast, hand to hand), not on how many blobs agree.
v77 (chain_v77b.sh, running) = v75 + the quarterback's endzone rows + one quarterback id with Mahomes' identity and
build + the ball from the corrected reader; v76 is discarded.

**The reader's second failure and fix (22:05 machine clock).** With the length ranking the reader found the right
flight again (540-558, 353 px) but walked its start into BAL 198's box (Madubuike leaning into the pocket, a
smaller box than the quarterback's at 530) and, by the passer's-teammate rule, named BAL 55 the receiver -- the
defender draped on 74. Fix: name_ends takes the offence (09a: the team with the most linemen by 08n's roles, KC 11
to BAL 1 on play 1) and both ends prefer an offence box within the walk; 08y refuses a receiver who is not on the
offence. Now: leaves 80 at 530, enters 74 at 562 (55 also at the point). v77 chain relaunched (chain_v77b.sh):
09a, 08y --from-film, 08x, dump, 07l, render, sideline blend.

**v77 = CURRENT BEST (22:55 machine clock).** diag/play_001_v77_hifi_720.mp4 (215-615) with _sideline_blend.mp4 /
_sideline_sbs.mp4; the endzone view and blend rendering. = v75 + the quarterback's endzone rows after the throw
(170's from 516, film-named) + one quarterback id for the play (79 folded into 80) wearing Mahomes' identity and
build (jersey 15, 1.87 m, 212 lb, from the endzone OCR fragment 93; the OL build of P79 is gone) + the ball from the
film reader with its gates (release 530, catch 562, passer 80, receiver 74; 25.8 m/s; no passer chain). Rulers on
395-607: steps 5, hops 0, census 1.12 (KC 11.08 / BAL 10.80; v73/v75 read 1.25 -- the quarterback's twin is gone),
root jitter p90 0.027. Film checks: diag/catch/pocket_check_v77.png (the pocket 500-560 through the sideline camera:
the quarterback's avatar on number 15 through the throw) and catch_check_v77.png (528-614: route, catch, wrap, pile
as in v75). Two reader failures were caught on the way and gated (above); v76 was discarded.

**v77 from the endzone camera (23:10 machine clock; diag/catch/ez_pocket_v77.png, diag/play_001_v77_endzone_blend.mp4).**
The quarterback's avatar sits on number 15 at 500, 520, 540 and 560 -- the half-body-width offset of v72-v75 at 540
is gone, which is what the 170 -> 79 -> 80 folds were for. What remains in the pocket from this camera: the linemen
and a BAL rusher half a body-width ACROSS at 500-520 (the sideline-only bodies' blind axis: Thuney's endzone track
139 has no sideline partner, so his sideline id is drawn without depth) -- the pairing thread, per stretch, is the
next placement lead; 08r_pair_by_rays exists and could be re-run now that the pocket ids are cleaner.
