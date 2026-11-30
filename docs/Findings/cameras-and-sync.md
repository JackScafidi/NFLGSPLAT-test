---
type: findings
topic: cameras-and-sync
notes: 9
---

# Cameras and clip sync

How the sideline and endzone cameras are solved on every frame, and how the two clips are lined up in time. Every 3D position is placed through these cameras.

Open the one note you need. "(corrected)" notes start with what was withdrawn and
where. Word counts are of the original text.

**Concepts:** [Cameras](../Concepts/cameras.md), [Feet](../Concepts/feet.md), [Reprojection error](../Concepts/reprojection-error.md)
**Decisions:** [0009: Don't refine per-frame cameras to the yard lines alone](../Decisions/0009-no-per-frame-camera-refine-to-yard-lines-alone.md), [0010: Don't refine the endzone camera to its own paint](../Decisions/0010-endzone-camera-not-refined-to-its-paint.md), [0011: Don't set the endzone pitch from the ankle ruler alone](../Decisions/0011-endzone-pitch-not-from-ankle-ruler.md), [0012: Don't seed the joint solve with another play's mount](../Decisions/0012-no-seeding-joint-solve-from-another-play.md), [0013: Bound the paint reader's implied lens to the seed play's](../Decisions/0013-bound-implied-lens-in-paint-labelling.md)


**Before trying something:** [what was tried and did not work](cameras-and-sync/cameras-and-sync-did-not-work.md)

| Date | Note | Words |
| --- | --- | --- |
| 2026-09-05 | [The endzone camera track invents motion; the pairing is the wound](cameras-and-sync/2026-09-05-the-endzone-camera-track-invents-motion-the-pairing-is-the.md) | 540 |
| 2026-09-06 | [08h works once the camera-from-homography step is a ray fit](cameras-and-sync/2026-09-06-08h-works-once-the-camera-from-homography-step-is-a-ray-fit.md) | 261 |
| 2026-09-08 | [The sideline camera through the rendered span](cameras-and-sync/2026-09-08-the-sideline-camera-through-the-rendered-span.md) | 66 |
| 2026-09-08 | [V11, v12, v13: the endzone track decided by triangulation](cameras-and-sync/2026-09-08-v11-v12-v13-the-endzone-track-decided-by-triangulation.md) | 361 |
| 2026-09-09 | [The endzone camera was never on its paint; the clips are 15 frames apart](cameras-and-sync/2026-09-09-the-endzone-camera-was-never-on-its-paint-the-clips-are-15.md) | 784 |
| 2026-09-09 | [v26 and v27 on the corrected endzone camera](cameras-and-sync/2026-09-09-v26-and-v27-on-the-corrected-endzone-camera.md) | 1040 |
| 2026-09-18 | [The end-of-play slides are the sideline camera; tail cameras rejected twice](cameras-and-sync/2026-09-18-the-end-of-play-slides-are-the-sideline-camera-tail-cameras.md) | 755 |
| 2026-09-18 | [The endzone camera wanders in depth; the per-frame veto rejected](cameras-and-sync/2026-09-18-the-endzone-camera-wanders-in-depth-the-per-frame-veto.md) | 1043 |
| 2026-09-23 | [The refined endzone camera downstream (v99): not ported](cameras-and-sync/2026-09-23-the-refined-endzone-camera-downstream-v99-not-ported.md) | 1116 |
