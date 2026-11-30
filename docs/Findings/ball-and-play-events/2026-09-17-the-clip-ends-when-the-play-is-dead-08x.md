---
type: findings
date: 2026-09-17
subject: ball-and-play-events
play: play 1 unless it says otherwise
---

# The clip ends when the play is dead (08x)

> **Corrected later:** the play does not end at 483 or 513; those clips stop mid-play. See [The snap was never at 300: the live window retracted, the crowd as ruler](2026-09-17-the-snap-was-never-at-300-the-live-window-retracted-the-crowd.md).

Moved word for word. [Ball and play events](../ball-and-play-events.md) · part 1 of 3 of one long entry · [after](../motion/2026-09-17-a-gait-for-the-legs-and-v51.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

## 2026-09-17 (overnight): the clip ends when the play is dead; a gait for the legs

**Decisions taken by the user (04:00):** end the clip when the play is dead; build and test the gait
model; keep the loop running overnight, hypotheses -> tests -> footage.

**Play end (08x, commit feb29cd/b26fb91).** The share of moving bodies does not mark the death of the
play (scratch probe_play_end: 5-25 % of bodies move faster than 3 m/s DURING the play -- linemen
engaged, backs covering -- and 50-80 % after it, everyone jogging in). The ball carrier stopping does:
he is taken as the id that travels furthest from its snap position over the live window (play 1: id
9, 19.2 m), and the play is dead when he stops for 10 frames, his track ends, or the sideline last
sees him -- the 05q strip of 9 at 480-492 shows him wrapped and going down at 482-486 and on the turf
by 488, while the bridge kept a standing body on him to 493, so the last sighting caps it. 05k reads
<play-dir>/play_end.json and stops at end + a 30-frame tail; pipeline_play.sh runs 08x as a marked
stage before the rulers. Play 1: end 493 by the first rule, re-run with the last-sighting cap pending.
