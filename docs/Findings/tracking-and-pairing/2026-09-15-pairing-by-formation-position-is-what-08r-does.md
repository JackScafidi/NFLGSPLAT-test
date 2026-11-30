---
type: findings
date: 2026-09-15
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# Pairing by formation position is what 08r does

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 14 of 32 of one long entry · [before](../pose/2026-09-15-a-stronger-per-camera-pose-model-nlf-rejected.md) · [after](../pose/2026-09-16-refit-c-two-view-with-hard-hinges-wins-v47-ships.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Pairing by formation position (the user's question, 2026-09-15 21:15).** It is what 08r does. At the
snap (frames 296-304, median ground points, same team) 13 of 22 are already paired at 0.43 m p50 and
every one of them is CLEAR by position alone (best <= 1 m, runner-up >= 2x further); position finds ONE
more, BAL sideline 4 <- endzone 198 (0.42 m, clear both ways), which 08r rejects as a re-pairing
(endzone 4 already holds a track on 29 of those frames -- --allow-repairing --give-up-incumbent would
apply it). Everything else is the KC interior (9, 19, 37, 38, 74, 86, 97, 164, 166, 204 at x -22..-23,
y -5..5): ratios 1.0-1.3 at 0.5-1.5 m -- the line stacked along the sideline's depth axis, where each
camera's blind-axis error (0.3-0.5 m sideline, ~1 m endzone) exceeds the spacing. No label changes
that. Scratch probe_snap_pairing.py.
