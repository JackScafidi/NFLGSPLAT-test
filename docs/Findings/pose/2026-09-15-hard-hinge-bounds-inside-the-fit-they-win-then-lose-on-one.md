---
type: findings
date: 2026-09-15
subject: pose
play: play 1 unless it says otherwise
---

# Hard hinge bounds inside the fit: they win, then lose on one-view bodies

Moved word for word. [Pose](../pose.md) · part 12 of 32 of one long entry · [before](../motion/2026-09-15-the-21-live-play-hops-three-mechanisms-and-08t-to-a-fixpoint.md) · [after](2026-09-15-a-stronger-per-camera-pose-model-nlf-rejected.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Hard hinge bounds INSIDE the fit beat the post-hoc clamp (2026-09-15, commit after 94b0be9).** The
soft range prior had lost to the reprojection twice; a box bound on the optimiser's parameters
(scipy trf `bounds`: knees/elbows flexion [-5, 150] deg, off-axis +-25) cannot. A/B on play 1's six
worst ids (9, 4, 165, 17, 13, 162; 05p --one-view-only, same keypoints, 993 frames each), scored on the
392 live keyframes -- violations on the RAW fits, jitter and reprojection after the shipped clamp +
Gaussian (px, sideline p50/p90; the endzone column is the one-view fit's own placement, ~60 px for
both, and only its direction counts):

    A shipped fit         hyperext 3.8 %  off-axis 27.7 %   jit 0.033/0.221/0.77   spd p90 0.27   side 13.4/23.9   end 64.9/95.2
    B hard hinges         hyperext 0.0 %  off-axis  3.7 %   jit 0.031/0.187/0.72   spd p90 0.24   side  9.4/18.8   end 53.5/94.1

Better on every ruler, INCLUDING the sideline reprojection by 4-5 px: a legal pose fits the keypoints
better than an illegal one clamped afterwards, because the other joints compensate while the fit
runs. `Mono2DConfig.hard_hinges` defaults to True (05p --no-hard-hinges to disable); the render-side
clamp stays as a belt for caches fitted before it. The whole play is being refitted with it
(poses_refit.json.pre_hard is the cache before).

**The whole-play hard-hinge refit: limbs win, root loses (07l v45 -> v46, 2026-09-15 20:43).** 5182
frames on 69 players in 26 min, reprojection median 16.4 -> 2.7 px. On the timeline: joint jitter p90
0.102 -> 0.090, p99 0.69 -> 0.55, speed p90 0.152 -> 0.135, hinges 0 / 0, census 1.66 -> 1.65 -- and
live steps > 0.25 m/frame 9 -> 19, root jitter live p50 0.0021 -> 0.0038, p90 0.0137 -> 0.0210 (id 11
walks 1.6 m over 403-407). Mechanism: place_from_refit moves each body to the refit's per-frame
pelvis, and the bounded fit's pelvis is noisier from frame to frame -- transl is solved per frame with
no memory, while a root moves smoothly. Not shipped as is: the pose gain must not ride on a root loss.
Being measured: per-id Gaussian on the refit's transl along its keyframe runs (s2, s4), an outlier
veto (> 0.5 m from the +-6-frame median), and placement off, on the four placement rulers.

**Scored where the render places it, the one-view hard-hinge cache LOSES (2026-09-15 21:05).** The
refit A/B had placed bodies at the fit's own transl (~60 px off in the endzone) and could not see this.
Same eight worst ids, live window, bodies at the TIMELINE's xy, both cameras (scratch
probe_cache_in_timeline):

    shipped (pre_hard)   hinges 6.4 % / 23.0 %   joint jit p90 0.34   root p90 0.022   endzone lower 16.4 / 32.1 px   sideline limbs 16.7 / 33.2
    hard1 one-view       hinges 0.0 % /  3.7 %   joint jit p90 0.27   root p90 0.033   endzone lower 52.5 / 70.1 px   sideline limbs 10.2 / 18.9

A bounded knee cannot fake the foreshortening a leg pointed at the sideline camera produces, so the
fit lays the leg along the ray instead -- invisible to the sideline, three times worse in the endzone.
The pelvis itself moved only 0.06 m (p50) between caches; it is the legs. "Place off" leaves the
endzone at 22 / 53 px, so no placement smoothing fixes it. poses_refit.json is back to the v45 cache
(the hard-hinge one kept as poses_refit.json.hard1). The bound stays on by default in the FIT because
the same experiment with the endzone in the objective (05p --two-view --endzone-weight 0.3, refit C)
is the one that can resolve the along-ray ambiguity; it is being scored the same way. If C loses too,
hard_hinges goes back to opt-in.
