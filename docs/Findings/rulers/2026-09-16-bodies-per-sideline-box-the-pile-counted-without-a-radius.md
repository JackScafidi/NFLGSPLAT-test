---
type: findings
date: 2026-09-16
subject: rulers
play: play 1 unless it says otherwise
---

# Bodies per sideline box: the pile counted without a radius

Moved word for word. [Rulers (how results are measured)](../rulers.md) · part 16 of 32 of one long entry · [before](../pose/2026-09-16-refit-c-two-view-with-hard-hinges-wins-v47-ships.md) · [after](../motion/2026-09-16-the-orientation-gets-its-gaussian-post-whistle-steps-have-no.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Bodies per sideline box -- the pile counted without a radius (2026-09-16 02:32).** Every drawn
body's pelvis projected into the sideline image and assigned to the smallest detection box holding it:
same-team bodies per box {1: 2890, 2: 251, 3: 40, 4: 9} over the live play, 148 of 161 frames with a
doubled box, 390 surplus body-frames, the surplus ids the KC interior (166, 19, 37, 38, 11, 204).
Removing the surplus takes KC 11.06 -> 8.89 (census 1.65 -> 2.47): the doubled boxes hold two REAL
men, a lineman behind another in the sideline's merged box. So the census's open lead ("KC 13 at f425
while ~10-11 on the plate") is not duplication the box test can find; the drawn count is right within
the box merging. CLOSED. (scratch probe_bodies_per_box.py)
