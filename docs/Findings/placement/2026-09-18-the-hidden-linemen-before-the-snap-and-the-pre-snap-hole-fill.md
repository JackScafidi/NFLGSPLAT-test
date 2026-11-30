---
type: findings
date: 2026-09-18
subject: placement
play: play 1 unless it says otherwise
---

# The hidden linemen before the snap, and the pre-snap hole fill

Moved word for word. [Placement on the field](../placement.md) · part 4 of 8 of one long entry · [before](../ball-and-play-events/2026-09-18-the-dead-ball-v63-hands-on-the-ball-and-the-throw.md) · [after](2026-09-18-lower-ankle-placement-not-adopted-the-depth-snap-onto-the.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**The hidden linemen (04:45): pre-snap KC 9.75 -> 11.18.** The pre-snap deficit was never a missing
detection: the endzone camera, looking along the line, sees the guards side by side on every pre-snap frame
(38 on 169, 37 on 166, 74 on 162), while from the sideline they hide behind the centre and their tracks start
at 345/370. Their endzone-only bodies were deleted by the DEDUPE as copies of the centre (along the sideline's
depth axis they sit inside its box) -- the closed "dedupe-box" thread's inseparable case. What separates them
is the endzone's ACROSS axis: a ghost from the endzone shares its man's across position (the endzone measures
it well), a hidden lineman stands a body's width across from every sideline-backed teammate. New rule
endzone_only_rule.line_vouch (LINE_VOUCH_ACROSS_M 0.7, default on): on the pre-snap frames an endzone-only
body within 2 m along the field of the offence's side of the LOS with no sideline-backed teammate within
0.7 m across is vouched for to the dedupe (build_timeline keep, like the quarterback). Window 213-383: KC
9.75 -> 11.18, exact-eleven frames 28 -> 80, KC <= 10 frames 129 -> 30; 38 vouched 115 frames, 74 157, 86 87
(74 confirmed on the endzone footage, diag/vouch/overlay_f00300_both.jpg). The 61 frames at twelve are the
sideline's own twins that were there before (82/166 on one man 291-307, 204 on the quarterback's spot),
the next pre-snap thread. First tries recorded: a "formation spot hold" for two-view still ids held only two
BAL twins (171, 195: BAL 11.0 -> 11.63) because the guards are not two-view at all -- reverted.

**v64 delivered (04:50): ball in hand, the throw, the clip to the dead ball.** Strips
(scratchpad/review_v64/strips): at the snap the ball leaves the turf under the centre and rides in the
quarterback's hands as he drops (394-402); the throw cocks at 516-518 (the arm swings out wide for two frames
on the way to the ear -- the carry-to-cocked slerp passes through a straight arm), rises 520-524, releases at
526; the receiver's hands close on the ball at 584 and it stays at his chest. diag/play_001_v64_hifi_720.mp4
(218 frames, 213-647). v65 = v64 + the hidden linemen (line_vouch) is rendering.

**The quarterback's double (05:15).** With the guards back, the pre-snap frames at twelve were the sideline's
twins, and the biggest was the quarterback himself: id 204, a 159-px standing box on his spot on 90 of 180
pre-snap frames, is the quarterback under another id (his track switches to 80 at 377), and the QB hold drew
80 beside him. qb_hold now takes out a teammate within QB_SAME_M = 0.5 of the held spot who stands at least
0.3 m behind the centre (a first cut without the behind test took the centre out on 18 frames), so one body
with one pose stands there. Mean |KC - 11| a frame on 213-383: 0.602 -> 0.520; exact-eleven frames 80 -> 91;
at twelve or more 61 -> 34; at ten or fewer 30 -> 46 (204 stood alone on a few frames where 80's held body
is later dropped -- open). Box twins at IoU 0.5 change nothing pre-snap and 0.4 costs real men (exact 80 ->
55): 166 on 19's man (291-392, IoU p50 0.57) stays the remaining pre-snap twin. v66 = v65 + this.

**Pre-snap hole fill: measured and not adopted (05:40).** The left guard (82) is sideline-only with holes on
40 of its 91 pre-snap frames (a 69-px partial box on a man behind the centre; no endzone id -- the endzone
detection of that man carries 166's/82's labels but no separate track). hold_holes moves endzone-filled
frames and has nothing to move here, so endzone_only_rule.fill_presnap_holes draws the line between a set
man's sideline points across any pre-snap hole. It filled 82 on 36 frames but also every twin's holes
(19, 34, 195, 204 ...): |KC-11| 0.520 -> 0.538, exact-eleven 91 -> 82, twelve-or-more 34 -> 52. Opt-in
(PRESNAP_FILL False; loader presnap_fill=True). The pre-snap now stands at 10.9 a frame with the left guard
its remaining hole and 82/166's overlap (291-307) its remaining double.

**Pre-snap hole fill, second cut, ADOPTED (06:00).** The rejected fill filled the twins' holes; the vouched
guard 38 meanwhile flickered in v65 (drawn in seven runs, holes of 3-24 frames: strips render_38_f240.png
"absent" at 240/280/340). fill_presnap_holes now (a) fills a VOUCHED id's holes between its vouched frames
(the filled frames vouched too), then (b) fills any id's pre-snap holes only where the line point is EMPTY --
no same-team body within 0.7 m across and 2 m along (a twin's hole is its man's frame). |KC-11| a frame on
213-383: 0.520 -> 0.462 (a) -> 0.427 (a+b); exact-eleven frames 91 -> 96 -> 102; frames at ten or fewer
46 -> 28; at twelve or more 34 -> 41 (the sideline twins 82/166 and small fragments 98/172 fill too). v67 =
v66 + this. The pre-snap thread stands at |KC-11| 0.43 from 1.25 this morning (9.75 a frame).
