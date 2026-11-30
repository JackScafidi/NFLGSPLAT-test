---
type: findings
date: 2026-09-16
subject: motion
play: play 1 unless it says otherwise
---

# The feet skate (a new ruler), v50, and where the loop stood

Moved word for word. [Motion and smoothness](../motion.md) · part 29 of 32 of one long entry · [before](2026-09-16-v49-delivered-reach-8-and-facing-against-motion.md) · [after](2026-09-15-local-repair-by-hold-through-rejected-a-false-bug-report.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**THE FEET SKATE (22:25, scratch probe_skating -- a new ruler).** On the 244 live body-frames where a
body moves faster than 0.1 m/frame, the slower ankle's WORLD speed is 0.94 of the pelvis speed at the
median and a foot is planted (under 0.3 of it) on 1 % of frames. A real runner plants one foot about
half the time: the foot stands still on the turf while the body passes over it. Every moving body on
the play glides with its legs cycling too little -- the runner 9 (132 frames, ratio 0.93, planted
2 %), 40 (1.00), 19 / 166 / 74 (1.00), 3 (0.86), 11 (0.56 -- the least bad). This is the "moonwalk"
of fitted motion and a viewer sees it without a ruler. Where is the plant lost? Either the sideline
keypoints themselves never plant (the detector on a 100-px blurred sprinter) or they do and the
pipeline damps the legs (the fit's temporal term at 3.0, the stride-2 keyframes with SLERP between,
the sigma-2 Gaussian). Measuring on the runner: each ankle keypoint's image speed against the hips'
image speed, beside the same for the drawn body (scratch probe_plant).

Result on the runner (322-372, 49 frames): the ankle KEYPOINTS' slower foot moves at 0.91 of the hips'
image speed (planted under 0.3 on 8 % of frames); the drawn body's at 0.77 (4 %). The keypoint ankles
jump 0.2 -> 15 px/frame from one frame to the next on a body whose hips move 3-6 px/frame: the
detector's ankles on a blurred 100-px sprinter carry no stance phase, so the fit cannot have one,
and the smoothers do not add or remove one. The skating is a DETECTOR LIMIT of the 2D keypoints;
the remedy is on the gait side: detect stance from the fitted leg cycle (the drawn ankle's world
speed dips to 0.3-0.4 of the pelvis speed every 8-15 frames on the runner) and lock the planted
foot to the turf with a two-bone leg IK while the pelvis keeps its smoothed path -- the leg then
extends behind the body as it passes over the foot, which is what running looks like. Cost to
measure: the sideline lower joints (the locked foot leaves its noisy keypoint by the skate distance,
0.1-0.3 m = 8-24 px), joint jitter; gain: the planted share (1 % -> ~40 %) and the render strip of
the runner. Building it opt-in.

Built (`render/foot_lock.py`, commit fba3c97: stance = the drawn ankle under half the pelvis speed for
2-8 frames, the foot pinned to the segment's median xy, hip and knee re-solved by a numpy-FK
least-squares; tests pass) and measured post-hoc on the live play (scratch probe_footlock_ab): 22
stance segments over all ids, 90 frames, the pinned feet moved 1-6 cm at the median (10 cm at most),
planted share 1 % -> 2 %, ratio p50 0.94 -> 0.94, sideline lower joints 9.9/16.2 -> 9.9/16.2, joint
jitter p90 0.062 -> 0.068. NO EFFECT: the criterion reads stances off dips the drawn legs do not
have -- they hardly cycle -- so it finds a few shallow ones and moves a foot a few centimetres. The
lock is left opt-in as a tool (it does what it says when a stance exists); the defect needs a stance
the data does not contain. That is a gait model: cadence from the body's speed (about 2 Hz at 8 m/s),
alternating stance phases, and leg motion synthesised to plant each foot -- motion synthesis over the
fit, which is a product decision (fitted legs that skate vs animated legs that plant) and a day of
work. Recorded as the next hypothesis class; the skating share goes into 07l as a standing ruler.

07l v56 (same timeline as v55, the skating ruler added to the report, commit 16261e5): skating p50 0.94,
planted 1 % of 244 moving frames; everything else as v55.

**Two decisions for the user (both product, both recorded, neither taken):**
1. Post-whistle: the render runs to frame 647; after ~500 the bodies are the crowd and the pile
   with no mechanism left to fix (the steps over 0.4 m are all after 500). Ending the clip at the
   tackle (05k `--limit` or a frame cap) is one flag.
2. Skating: fitted legs glide (planted 1 % vs ~50 % real). The only fix is a gait model over the
   fit -- cadence from speed, alternating stances, legs synthesised to plant, blended below the
   hips -- i.e. animated legs on fitted bodies. A day's work, and a different kind of footage
   (the legs would no longer follow the detector). Not started without a yes.

**v50 delivered (22:35): diag/play_001_v50_hifi_720.mp4 = v49 + HOLE_REACH 8 (07l v55/v56's
timeline).** Id 11 at 418-432 on the render strip: present on every frame, moving through the scrum
-- the two vanishes of v49 (422, 428) are gone on the footage. AFFIRMED. Delivered clips tonight:
v45 (82 re-teamed, rider rule), v46 (the v49 recipe, the before-footage), v47 (+ the half-turn
unwrap), v48 (+ orphan rule, 10-frame bridge), v49 (+ hole rule, twins), v50 (+ reach 8).

Twins at birth, measured post-hoc (22:45, scratch probe_birth_twins; an id whose first frame stands
within 0.3 m of a same-team body loses its frames while it stays on him): 6 body-frames (80 one
frame, 84 five), census 1.19 -> 1.15, pops 7, hops 4; at 0.4 m 16 frames (197 too), census 1.17.
Measured and NOT adopted: six frames is below what a viewer can see and not worth a rule; revisit
if play 2 shows the class at scale.

**Where the loop stands at 22:45.** Every mechanism the footage named tonight that had a
measurable fix is shipped and affirmed on the render (v47-v50); the rulers that remain on the live
play -- steps 5, hops 4 (all 0.18-0.27 m at source transitions), pops 7, census 1.19, joints p99
0.069, flails 1.8 % (real hands) -- are at the floor of what the rules can reach. What is left is
the two product decisions above (clip end, gait model), the runner's handoff 15 px (ambiguous
between two fits), and the twelfth-man thread (closed 09-13). Next play is the next signal.

**RESUME PLAN (machine off 2026-09-16 ~10:10; nothing running that matters).** Shipped state on disk:
poses_refit.json = the two-view hard-hinge cache (v47; .pre_tw3 is its copy), timeline with Gaussian
sigma 2 on body_pose and sigma 4 on orientation (report v48), renders v39..v44 in diag. Scratch caches
for the eight worst ids in `scratch/`: refit_tw3.0.json (temporal 3.0), refit_unseen5.json (unseen-limb
hold 5), refit_tw3u5.json (both).
  1. DONE before the shutdown (10:12): the combination scorer landed. At the timeline's placement,
     eight worst ids: C 0.144 / endzone 19.8-28.0 / sideline 9.8-22.2; temporal 3.0 0.079, off-axis
     0.5 % / 19.9-29.7 / 10.1-24.0; unseen 5 0.114 / 19.8-27.9 / 9.7-21.6; BOTH 0.079 / 19.9-29.7 /
     10.1-24.0 -- identical to temporal 3.0 alone: at that weight the temporal pull already holds an
     unseen limb, and the extra multiplier adds nothing. Winner: `--temporal-weight 3.0` alone.
  2. Whole-play refit with the winner: `PYS scripts/05p_refit_mono.py --play-dir P --two-view
     --endzone-weight 0.3 --temporal-weight 3.0 --workers 6` (~100 min; back
     up poses_refit.json first). Then `07l --tag v49 --joints` and the cross-view scorer with the new
     poses_refit.json as the extra argument; ship if joints improve with steps / root / census / endzone
     not worse than v48 (live 11, root live p90 0.0128, 1.65, endzone lower 19.8 / 28.0 on the worst ids).
  3. If shipped: set Mono2DConfig.temporal_weight default to 3.0 (unseen_temporal_mult stays 1.0),
     commit with the table, render v45 (`scratch/launch_v44.sh` with v45 substituted).
  4. Open product decision for the user: end the render at the tackle (~frame 500); post-whistle steps
     are the crowd and have no mechanism to fix.
