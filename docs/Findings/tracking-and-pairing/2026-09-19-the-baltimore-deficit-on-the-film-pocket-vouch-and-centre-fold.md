---
type: findings
date: 2026-09-19
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The Baltimore deficit on the film; pocket vouch and centre fold rejected

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 8 of 8 of one long entry · [before](2026-09-19-v80-rejected-the-twin-stretch-rule-asks-both-cameras-v81.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**The BAL deficit, id by id on the film (04:25 machine clock; diag/pocket/bal_boxes_play.png; yellow boxes drawn,
red boxes not).** BAL counts 395-607: 11 on 126 frames, 10 on 43, 9 on 15, 12 on 26. The under-eleven runs: 489-495
(198 not drawn -- rightly, its box coincides with 40's and 194's on one rusher, IoU 0.66-0.75), 530-563 (171 dropped
as 55's twin over 331-566 -- one man, the defender on the receiver), 588-599 (84, 206). At 492 the sideline film
shows eleven Ravens and the timeline's ten drawn ids sit on ten distinct men: the eleventh has NO sideline box at
all -- a rusher hidden behind a lineman in the pocket. At 546 the same: 180 dropped at the far numeral (a hole rule)
and an unboxed rusher at the pocket's edge. So the BAL deficit is mostly DETECTION (occlusion in the pocket), not
identity. The endzone camera sees the pocket rushers side by side; the pre-snap line_vouch (an endzone-only body on
the line with no sideline-backed teammate within 0.7 m across is drawn) is the shape of the fix for the play
window: vouch an endzone-only body in the pocket region during the play when no sideline-backed body of its team
stands within the across radius. Next experiment, measured on the census and the film.

**Pocket vouch: MEASURED AND REJECTED (05:00 machine clock).** endzone_only_rule.pocket_vouch (line_vouch's test on the
play frames in the pocket region, a revival at 10 vouched frames) on v81's data: across 0.7 m -> census 0.92 -> 1.085
(263 body-frames vouched on 25 ids, revived 111, 112, 113, 140, 145, 170 -- KC copies among them: 170's endzone rows
are Mahomes', 111 is a lineman's second endzone id -- so Kansas City gains ghosts while the unboxed Raven is still
not among the endzone ids that survive the region test); across 1.0 m -> 0.93, revived 112, 145, 170, nothing gained.
Steps 5 and hops 0 either way. The fifteenth correction that lost. The constant stays None; the code and test stay.
The eleventh Raven at 492 and 546 is a DETECTION hole in the pocket: the fix is a detector that finds a man behind
another (or the endzone rows paired to their men, so the two-view id carries him), not a rule on the timeline.

**State at the end of the night (05:00 machine clock, 2026-09-19).** CURRENT BEST v81: diag/play_001_v81_hifi_720.mp4
with _sideline_blend / _sideline_sbs / _endzone_blend. Play window 395-607: steps 5, hops 0, census 0.92 (KC 11.05 /
BAL 10.81). Suite 1245 passed. Tree clean, everything pushed. Since the user's question: the ball to the right man
(three ids folded), the film reader (09a) with its gates and 08y --from-film, the tackle (carrier and tacklers), the
quarterback's endzone rows and identity, Thuney paired across cameras, the edge fragment and a late twin out, the
twin-stretch rule asking both cameras. Rejected with numbers: the per-frame endzone veto, the centre fold (until
the twin rule is fixed for it), the pocket vouch. Open, in value order: (1) the sideline detector's occlusion in the
pocket (a Raven unboxed at 492 and 546); (2) the 12-KC frames right after the snap (17/204/166 are one man; fold
them once the twin rule's loser choice cannot punish the neighbour -- re-measure now that the two-camera gate is in);
(3) the endzone camera's play-time depth wander; (4) the pile's lying poses are synthesised.

**The centre fold re-tried with the two-camera gate: still rejected (04:30 machine clock).** chain_v82.sh folded 204
(395-499) and 166 (395-431) into 17 on v81's data, measured, and restored on its own gate: live steps 5 -> 11 (two
handovers: the joins at 395 and 431, where 204's box and 17's box on the same man sit a few tenths apart and the
fold makes that offset a step), census 0.92 -> 0.94 (KC 11.05 -> 10.92: the 12-count frames after the snap are
gone, but the loss of the joins' frames and the twin rule's other drops leave him under). The gate no longer
punishes the neighbour (139 is not in the twin list), so what remains is the join itself: a fold of two ids on one
man needs the boxes reconciled at the seam (an offset blend over a few frames), not a cut. Tables restored to v81.
Note: with the two-camera twin gate on, 08x's motion-detected snap reads 393 (v79's tables read 395 without it -- the
drawn set at the line changed by two frames); v81 was rendered on snap 395 / start 215 and ball.json's snap segment
is 395, so play_end.json is pinned back with `08x --snap 395` to keep the state coherent with v81.
