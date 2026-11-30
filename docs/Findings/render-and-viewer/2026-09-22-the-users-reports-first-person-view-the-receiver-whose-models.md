---
type: findings
date: 2026-09-22
subject: render-and-viewer
play: play 1 unless it says otherwise
---

# The user's reports: first-person view, the receiver, whose models

Moved word for word. [Render and viewer](../render-and-viewer.md) · part 1 of 14 of one long entry · [after](../motion/2026-09-22-motion-mechanisms-joint-gates-no-effect-the-gaits-knee-snaps.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

## 2026-09-22 (machine clock ~13:00-15:00) -- first-person gaze, the receiver's id, the motion rulers' first two mechanisms, gear

**The user's report on the first-person view:** the quarterback in the pocket "faces the sideline". Measured on the v95
joints: the fitted shoulder line's yaw at 400/440/480/500/520/540 = -68/26/83/97/45/176 deg (0 = +x, downfield for KC =
180) -- the single-camera fit's yaw is off by up to a right angle where the body faces the camera, and the neck-to-head
vector agrees with the shoulders (no independent gaze). Fixed in the VIEWER (artifact Version 11, d5ec371): the gaze
comes from the play -- moving > 1.5 m/s looks along the run; within 3 m of the line at the snap looks across it; the
carrier standing looks his team's way; everyone else looks at the ball. Fit-side (endzone keypoints in the refit, a
yaw prior from the run direction) not started.

**The user's report on the motion receiver "spawning a new player":** id 9 (KC, in motion) meets the Ravens defender id 6
at 480-493. The 09c track table + the sideline film strip (diag/wr_9_77_sideline.png): at 485-488 the detector merged
the two men into one box under id 9; at 489-493 id 9's box (cx 1089, bottom 262, h 94) sits on the WHITE defender while
6's own track ends 488 and his track 78 resumes 494 at the same box; at 494 track 77 is born on the red receiver. Fixed
on the tables (backups .pre_fold.64/65, .pre_drop.11): 77 folded into 9 (steps 2, hops 0, census 0.18 -> 0.16); then
on a copy of the play dir 9's 489-493 sideline rows folded into 6 (08z --cam sideline --track-id 9 --frames 489 493)
and 485-488 dropped (08za) -- rulers unchanged (2 / 0 / 0.16), film-true, ported. presence 9 = 395-628, 6 = 395-637.
Live tables = v96 (not yet snapshotted). Viewer Version 12 carries the v96 joints.

**Which models are ours (the user asked):** everything in play 1's loop is pretrained (YOLOv8x at 2560 px, BoT-SORT,
yolov8x-pose, SMPLest-X init, easyocr, SMPL-X, nerfstudio splatfacto) plus our geometry and rules; the models WE trained
(`data/weights/`: jersey CNN 25 %, ResNet18 jersey reader 42 %, ReID ResNet-18 below the ImageNet trunk at the linking
question) all lost their measurement and none is wired in; the landmark detector has scripts, no training run.
