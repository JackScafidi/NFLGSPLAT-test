---
type: index
updated: 2026-11-30
---

# Findings

What was tried and measured, by subject. Each subject has an index of small dated
notes, and a list of what was tried and did not work. Text moved from HANDOFF.md is
word for word; the untouched originals are in the [Archive](../Archive/Archive.md).

| Subject | Covers | Notes |
| --- | --- | --- |
| [Cameras and clip sync](cameras-and-sync.md) | How the sideline and endzone cameras are solved on every frame, and how the two clips are lined up in time | 9 |
| [Calibration attempts (June to August)](calibration-attempts.md) | Every camera-calibration design before September: tried, measured, learned | 15 |
| [Tracking and pairing](tracking-and-pairing.md) | Detections, tracks, and which sideline track and endzone track are the same person: pairing, folding two IDs into one, and splitting one ID that holds two people | 37 |
| [Identity and teams](identity-and-teams.md) | Who each track is: team from kit colour, jersey number, roster name and position role | 9 |
| [Placement on the field](placement.md) | Where each body stands on every frame: ground points, depth along a camera's line of sight, who is drawn, and how gaps are bridged | 18 |
| [Motion and smoothness](motion.md) | Hops and teleports, limb jitter, smoothing and turns, gait, foot lock and skating feet | 20 |
| [Pose](pose.md) | Each body's joints: 2D keypoints, triangulation, SMPL-X refits, priors and fine-tuned detectors | 22 |
| [Ball and play events](ball-and-play-events.md) | The snap, the release and the catch, the ball's path, and when the play is dead | 8 |
| [Render and viewer](render-and-viewer.md) | The 3D render and the browser viewer: first-person view, gear and the stadium backdrop | 6 |
| [Rulers](rulers.md) | The measurements used to judge a change: plausibility rulers, the count of bodies per team (census), overlays, and the footage as the final judge | 11 |
| [Pipeline runs and versions](pipeline-and-versions.md) | Pipeline runs and stage order, and play 1's version history with each version's measured state | 16 |
| [Tooling](tooling.md) | What the coding agents that do the work can and cannot do, and their usage limits | 2 |

- **Find something:** search this folder for a term, or sort file names by date. Skip
  `Archive/`: it holds the same text again.
- **Trust a note:** one marked "corrected" opens with what was withdrawn and where.
- Older results: [first end-to-end results](../RESULTS_first_end_to_end.md).
