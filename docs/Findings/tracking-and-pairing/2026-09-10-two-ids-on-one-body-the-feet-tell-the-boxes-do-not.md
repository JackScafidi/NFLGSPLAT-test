---
type: findings
date: 2026-09-10
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# Two ids on one body: the feet tell, the boxes do not

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

## Two ids on one body: the feet tell, the boxes do not (2026-09-10)

The render stood two avatars on one man in play 1's trenches. The sideline
tracker held the left tackle as ids 18 and 19 for 139 frames and the quarterback
as 16 and 22 for 58, which shows structurally too: six interior linemen on a
five-man line, two quarterbacks under centre.

Box geometry cannot find them. From the sideline the line of scrimmage is seen
end-on, so two men standing a metre apart in depth overlap in the image exactly
as a duplicate does: ids 14 and 27 (two Baltimore players, one behind the other
in the footage) sit 0.19 box heights apart with IoU 0.66 and any box rule flags
them. The ankle keypoints' rays taken to the turf resolve depth and separate the
two cases cleanly -- over play 1's same-team sideline pairs the duplicates sit
0.03 and 0.11 m apart and the next pair 0.80 m. Each id's ankle track is filled
across gaps of up to 4 frames first: the pose detector suppresses one of two
overlapping boxes, so a twin pair carries ankles on the same frame only 3 times
in 58, and the raw test (both ankles, same frame) read 18 & 19 as 1.30 m apart
off those three frames alone.

`tracking.twins` + `scripts/08o_merge_twins.py`: same team, no disagreeing
jersey numbers, feet within 0.20 m, boxes overlapping 0.3 IoU, 20+ frames
judged. 0.35 m was the first threshold and it folded the endzone's quarterback
into the lineman beside him (0.29 m at the feet, two men in the footage) --
that is the calibration of this rule. The merge is per BODY, not per camera:
ids are global, so a merge found in one camera moves the other camera's rows too
(the first cut folded endzone 113 into 22 while the sideline folded 22 into 16,
splitting one person's two views). Where the merge leaves two boxes of one
camera on a frame, the less confident is dropped, so the merged id holds one box
per frame. The stage runs between the repair and the roles, under numpy 1, and
08c --from-cache follows it.
