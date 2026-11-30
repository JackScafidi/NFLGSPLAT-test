---
type: findings
date: 2026-09-17
subject: motion
play: play 1 unless it says otherwise
---

# A gait for the legs, and v51

Moved word for word. [Motion and smoothness](../motion.md) · part 2 of 3 of one long entry · [before](../ball-and-play-events/2026-09-17-the-clip-ends-when-the-play-is-dead-08x.md) · [after](2026-09-17-v52-and-v53-the-gait-along-the-motion-the-stance-foot-levelled.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Gait (render/gait.py, commit feb29cd; opt-in via 05k --gait / 05q --gait).** Where the pelvis
moves faster than 4.8 m/s the hip and knee rows of both legs are synthesised from a phase that
advances 2 pi per stride of travel along the body's forward axis (a backpedal cycles backwards):
stance with the foot planted by construction (the hip's forward reach runs linearly back over the
stance travel), a cosine swing with the knee to 1.3 rad, blended over 6 frames at the edges; the fit
keeps the torso and arms. First cut used the STEP length as the cycle (2.2 m at a sprint) and ran the
runner at 2.8 cycles/s, twice a sprinter's cadence -- the cycle is two steps, 4.6 m at 9 m/s, and the
ground share falls with speed (0.6 walking to 0.22 sprinting). Fixed before any footage. A/B on the
live play (skating ruler, sideline reprojection, jitter) running; render v51 = v50 + gait + the clip
end follows if it reads well.

Gait A/B, corrected stride (04:40, scratch probe_gait_ab; post-hoc on the live play): 18 ids get the
gait (the runner 148 frames / 3.8 cycles = 3 steps a second; 3, 6, 40, 74 ... for 15-30 frames each).
Skating ruler: slower ankle / pelvis p50 0.94 -> 0.88, planted 1 % -> 11 %. Sideline lower joints
9.9/16.2 -> 17.8/25.4 px (the legs no longer chase the noisy ankle keypoints; expected). Joint jitter
p90 0.062 -> 0.153 (a leg that really swings reverses hard at each end; the ruler was calibrated on
legs that did not). 11 % planted is short of a runner's ~50 %: diagnosing on the runner whether the
plant fails where the body moves across its fitted facing (43 deg median off the velocity on this
play) -- then the legs should swing along the velocity. v51 (gait as is + the clip ending at 523)
is rendering for the footage verdict regardless: a leg cycle that looks like running beats a ruler.

Play end, capped at the carrier's last confident keypoints (05:00): the box tracker outlives the
detector's pose (boxes on 9 to 493, keypoints to 483), so play_end.json now says end 483, clip to 513.
v51 went out under the earlier 523; the next render uses 513.

Plant diagnosis on the runner (scratch probe_gait_plant, 137 moving frames): where the fitted facing
is within 20 deg of the velocity (75 frames) the gait plants 24 % (ratio p50 0.75; the stance dips to
0.08-0.27 every ~15 frames, a 2-cycles-a-second sprint with 0.1-s stances -- physically right; the
< 0.3 criterion misses the stance edges, ~40 % is the ceiling at a sprinter's duty); where the facing
sits 45-90 deg off the velocity (53 frames, 39 % of his run) it plants 0 % -- the legs swung along
the fitted facing, sideways to the motion. The fitted yaw is the unreliable part (43 deg off the
velocity at the median on this play). Fix: the legs' plane turns onto the direction of motion
(`gait.leg_yaw`: a yaw about the pelvis's up axis composed with the hip flexion; a backpedal keeps the
plane and cycles backwards). Re-measuring.

Re-measured with the legs in the plane of the motion (05:20, commit 9f374ab): all moving bodies --
slower ankle / pelvis p50 0.94 -> 0.74, planted 1 % -> 21 %; sideline lower joints 9.9/16.2 ->
15.3/21.6 px (the facing-plane version cost 17.8/25.4: legs that swing where the man goes also sit
nearer his keypoints); joint jitter p90 0.062 -> 0.208 (the ruler now counts real swing reversals;
compare gait renders among themselves on it). The runner: planted 13 -> 27 %, and the stretch where
his fitted facing sat 45-90 deg off his velocity goes 0 -> 26 %. A sprinter's duty caps the
criterion near 40 %. v51 = the facing-plane gait (clip to 523), v52 = this one (clip to 513),
chained; the strips of the runner (326, 400, 470), 40, 0, 2, 6 and 38 decide.

**v51 delivered (15:36; the machine was off from ~05:30 to ~15:00 and the chain resumed): diag/
play_001_v51_hifi_720.mp4 = v50 + the facing-plane gait + the clip ending at 523 (255 rendered
frames, 69 after the play left out); legs synthesised on 2236 body-frames of 65 ids.** Strips: the
runner at 326-340 -- a stride cycle, one leg forward while the other drives back, the knee lifting in
swing, feet flat; at 400-414 the same with a forward lean; at 470-484 running into the tackle, then
wrapped. Id 40 (a Baltimore back) at 378-392 -- alternating legs with a high knee. At strip scale
the legs read as running, not gliding; the video is the user's to judge. v52 (legs along the motion,
clip to 513) is rendering; 07l gains --gait so the report scores what 05k --gait draws.

**07l v57 = v56's timeline with the gait applied (the v52 render's legs).** Skating p50 0.94 -> 0.75,
planted 1 -> 21 % of 244 moving frames; joints jitter p50/p90/p99 0.0106/0.0329/0.069 ->
0.0112/0.0501/0.263 and speed p90 0.085 -> 0.110 (legs that swing and reverse; from here the joint
rulers compare gait renders with gait renders); steps 5, hops 4, root jitter, census 1.19 unchanged
(the gait moves no pelvis).

Gait over the footage (05q --gait, scratch review_gait): the runner at 340-354 -- the synthesised
legs stride while the green keypoints sit within 10-20 px of them; running toward the camera the
swing leg projects as a sideways kick at mid-swing. Id 40 at 380-394 -- the legs stride hard (a
sprinter's 39 deg reach at 0.24 m/frame) on a body that stands the known metre off the man (the
endzone-only placement of 385-394), so the legs look right and the placement wrong. The gait is the
pipeline default from here (pipeline_play.sh: GAIT=0 draws the fitted legs; both 05k and 07l take
it), reversible with one variable.

Gait on the jogging band, measured and DENIED (16:05, scratch probe_gait_jog; RUN_M 0.08 -> 0.05 so
bodies at 3-5 m/s get the gait too): on those 545 live body-frames the fitted legs already plant 9 %
(the detector's legs are usable at a jog) and sit 8.5/14.6 px on the sideline keypoints; the gait
takes planted to 29 % but the legs to 21.4/37.3 px -- a synthesised walk over legs the footage
shows is a loss. RUN_M stays 0.08: the gait replaces legs only where the keypoints cannot carry
them (a sprint). Ankle rows level the stance foot from commit 2b9058b (v53 chained behind v52).
