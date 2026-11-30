---
type: findings
date: 2026-09-15
subject: pose
play: play 1 unless it says otherwise
---

# A stronger per-camera pose model (NLF): rejected

Moved word for word. [Pose](../pose.md) · part 13 of 32 of one long entry · [before](2026-09-15-hard-hinge-bounds-inside-the-fit-they-win-then-lose-on-one.md) · [after](../tracking-and-pairing/2026-09-15-pairing-by-formation-position-is-what-08r-does.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Hypothesis under test: a stronger per-camera pose model (NLF, NeurIPS'24) instead of the regressor
we refit from (2026-09-15, evening).** Of the multi-camera toolkits the user listed (Pose2Sim, Anipose,
MVPose, VoxelPose, EasyMocap, OpenCap, MeTRAbs...), only two touch what is still wrong on play 1: a
learned pose prior in the fit (EasyMocap's VPoser route; the weights are licence-gated and not on
disk) and a better per-camera 3D initialiser (MeTRAbs/NLF). The rest re-do triangulation and
association, whose ceilings are measured (geometry 0.15 m with identity given, the endzone's 4-6 deg
lens, a 1 m pairing ambiguity in a formation), or are trained on people 2-5 m from the camera.

NLF-L (`data/models/nlf/nlf_l_multi_0.3.2.patch4.torchscript`, 521 MB, noncommercial research
licence, loads under smplx312's torch 2.11 after `import torchvision`) takes OUR boxes and OUR camera
(`estimate_smpl_batched(images, [boxes xywh], intrinsic_matrix, extrinsic_matrix in mm,
world_up_vector, model_name="smplx")`) and returns SMPL-X pose (165), betas, trans, joints3d in world
millimetres, joints2d and per-joint uncertainties. First frame ran: 15 s per box on CPU. One box per
call -- a batch with one degenerate crop went non-finite inside its fitter. Probe
(scratch probe_nlf.py) scores hinge violations, limb reprojection onto the YOLO keypoints and
stride-4 joint jitter on the worst ids against the shipped refit (3.8 % / 27.7 % violations,
13.4 / 23.9 px) and the hard-hinge refit (0 / 3.7 %, 9.4 / 18.8 px). Runs on the GPU after v42.

Session note: the previous session died with three jobs running (v42 at frame 61, the whole-play
hard-hinge refit, the suite); v42 resumed, the refit restarted from scratch (its
`PermissionError: [WinError 5]` was the pool losing its parent, not a bug), the suite is queued.

**NLF, scored the same way: REJECTED as a pose source (2026-09-15 21:05).** On the GPU it is fast
(188 boxes in 69 s after warm-up) and good on the visible men in its own camera (id 4 6.0 px, 9 9.0, 13
8.8 at the p50 against the YOLO keypoints), garbage exactly where ours is (id 17 in the pile: 57 px,
its own uncertainty 1.5 m), and 4.3 % hyperextended knees. At the timeline's placement its legs are
WORSE in the endzone than the shipped fit (lower joints 29.6 / 69.5 px vs 14.5 / 34.0) and no better
in the sideline (17.9 vs 16.3). Same lesson as the hard-hinge cache: a monocular pose at 140 px lays
the legs along the camera ray, and only the other camera can say where they are. Kept as a possible
INIT for the fit (not measured); not a replacement for it.
