---
type: findings
date: 2026-09-17
subject: placement
play: play 1 unless it says otherwise
---

# Ghosts from the endzone lead-in, the join-jump hold (v54)

Moved word for word. [Placement on the field](../placement.md) · part 2 of 8 of one long entry · [before](../ball-and-play-events/2026-09-17-the-snap-was-never-at-300-the-live-window-retracted-the-crowd.md) · [after](2026-09-17-bodies-on-the-ground-box-containment-the-snap-aware-hold.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Ghosts from the endzone lead-in, confirmed on the footage (17:05-17:40).** The census surplus on
Baltimore (11.53 on 300-483) is not kit-vs-label (only 37 of 5689 confident live detections
disagree with their id's team, all on endzone-only ids 91/42 that are never drawn). It is (a) the
30-frame reach before/after an id's sideline span, drawn from the endzone alone: id 198 at 453-482
stands on EMPTY TURF beside the tackle 2.4 m from its man (diag/census_v53/player_198_f453.jpg), id
40 at 368-396 a phantom defender 1-2.7 m beside the real one; the smoother turns the 2.4-2.7 m jump
at the join into a glide, so the hop ruler (3-frame excess) never saw it; and (b) fragments on men
already drawn under another id in the pile (194/40 at 0.20-0.25 m, 168/15, 84/13; 37/166 41 frames,
19/166, 19/37 in the KC line) -- real men, doubled, below the twin rule's 0.2 m / 8 frames; no radius
separates them from engaged linemen (thread open, the 09-13 finding stands). Held real men: 37 and
38 drawn 30 frames before their sideline spans join within 0.27-0.55 m and stand on their men.

**Rule (render/endzone_only_rule.py `hold_m`, HOLD_M).** For each side of a two-view id's sideline
span, the jump between the endzone's point at the frame adjacent to the span and the sideline's
own first (last) point for the man; over ``hold_m`` the whole side is dropped. First cut compared
every beyond frame to the join point and read a man's own running over a long lead-in as drift
(74: median 1.29 m over 314 frames, mostly his 125-390 pre-snap stretch) -- replaced by the join jump
before shipping. A/B on 300-483 with the per-frame cut, hold off -> 0.8 m: KC 10.82 -> 10.79, BAL
11.53 -> 11.21, frames at exactly 11/11 50 -> 69, frames with BAL >= 12 75 -> 33, pile pairs 9 -> 9,
live hops 5 -> 6 (74 at 418, 0.225 m: its lead-in now ends where the sideline starts). Join-jump A/B
below.

**Join-jump A/B (18:05), hold off -> 0.8 m on 300-483:** KC 10.82 -> 10.73, BAL 11.53 -> 11.36, exactly
11/11 50 -> 56 frames, BAL >= 12 75 -> 62, live hops 5 -> 4 (74's 0.228 m at 419 gone), pile pairs
9 -> 9. Dropped whole-play: 198 (jump 1.55 m, 43 frames, the ghost on the turf), 40 (1.55, 27: the
phantom defender's lead-in), 74 (1.14, 270: its pre-snap endzone stretch -- in the live window only
the 16 frames 366-369/409-420 that flickered between two old-rule drops, so KC -0.09 and one pop
fewer), 164 (1.22, 80), 170 (4.34, 58), 186/212/206. Held: 37 (0.31), 38 (0.50), 17 (0.41), 27, 30,
171. The per-frame cut dropped more (BAL 11.21, exact 69) by also dropping men for their own running;
the join jump is the honest version and ships: **HOLD_M = 0.8** (render/endzone_only_rule.py).

**v54 delivered (19:20): diag/play_001_v54_hifi_720.mp4 = v53 + the join-jump hold + the real snap
and the whole play (timeline 213-660 at stride 2, 224 frames, 7.5 s at 29.97).** The run sheet
(scratchpad/review_v54/run_sheet.png, 380-640) shows the line firing at 400, the pocket at 440-520,
the routes at 540-600 and a white body down on the turf at 640. Strips: 198 ABSENT at 452-480 (the
ghost on the turf is gone); the tackler 184 renders prone with arms forward at 640-652 and then
stands up at 654-658 while the footage still has him down; 55 dives plausibly at 604-638.

**The join-jump hold misses a GLIDING ghost (19:50).** Id 40's lead-in 368-397 is still drawn: its
lead-in joins the sideline within 0.67 m (kept), the 1.55 m jump the report showed was its TAIL
(527-553, dropped 27). The footage strip has 40 standing 1-1.5 m beside the real defender at
368-383 and on him at 398: the endzone's placement slides 2.7 m onto the man over the 30 frames,
and the join test only sees the last step. The per-frame test caught it and misread running men;
the join test passes it. What separates them is not metres at all: a real man is always under
SOME sideline detection box (even a merged one, as 37/38 were), empty turf never is -- the test
belongs in the sideline image (project the endzone point, ask whether a sideline box covers it).
Measured next.
