---
type: findings
date: 2026-09-23
subject: motion
play: play 1 unless it says otherwise
---

# The release stretch: v104, v105 and the foot lock's final form

Moved word for word. [Motion and smoothness](../motion.md) · part 12 of 14 of one long entry · [before](2026-09-23-the-foot-lock-in-v101-v102-and-v103.md) · [after](../pose/2026-09-23-the-vposer-ruler-over-play-1.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**The release stretch, mechanism found (machine ~12:00, `$S/reach_probe.py` on the DB id 0, v103 lock):** through
the stance 567-575 the pin runs from +0.24 m ahead of the hip to -0.40 behind (the fit's own ankle -0.28), and over
the RELEASE 576-581 the target still blends toward the fixed pin while the pelvis moves on: the pin reads -0.47 ->
-0.65 m and drags the foot back (the fit's ankle sits at -0.31 -> -0.34) -- the stretch on the film at 578. Two more
of his "stances" (509-511, 515-518) began with the foot already 0.24-0.33 m BEHIND the hip along the motion (the
fit's flexion maximum with the foot behind the body): no strike, and the release then pulled them to -0.77. Fixes:
the released foot keeps its pelvis-relative offset from the stance's last frame and swings from there to the fit
(never farther behind than at the stance's end); a strike needs the foot at least MIN_REACH0 (0.0 m) ahead of the
hip. Arms MAX_BACK 0.35 / default control running for the record.
Release2 arm (the release from the stance-end offset + MIN_REACH0 0.0; commit 68f28ed / 9893301): 21 stances / 279
frames on 14 ids -- MIN_REACH0 refused 16 of 37 stances; band planted 14 % (A 9 %), ratio 0.74, ankle 6.4 / 19.3 px,
jitter p90 0.0632 (A 0.0604, +5 %) / p99 0.185. Cheaper and smaller. WHY so many strikes with the foot behind the
hip: the strike is the HIP FLEXION maximum, and at that moment the knee is still bent from the swing, so the ankle
sits under or behind the hip; the foot's true forward extreme (the strike) comes as the knee extends. Next: the
strike from the ANKLE's forward reach relative to the pelvis in the motion plane (ankle_world_xy, no flexion), the
stance from there -- the foot lands ahead by construction and the back-reach at the stance's end shrinks.
Reach-signal arm (the strike = the ankle's forward-reach maximum from the pelvis in the motion plane, MIN_SWEEP_M
0.15; run on a patched COPY of the module while the v104 chain held the repo's -- `$S/jog_ab_mod.py` +
FOOTLOCK_PATH): 28 stances / 421 frames on 12 ids (flexion + MIN_REACH0: 21 / 279); band planted 17 % (A 9 %), ratio
0.74, ankle 6.8 / 18.6 px (the best p90 of any arm; A 6.0 / 17.3), knee 6.4 / 15.0; jitter p90 0.0644 (A 0.0604,
+7 %) / p99 0.188. The foot lands ahead of the hip by construction; the stances survive. v105 = this, after v104
lands (module edits wait for the chain).

**v104 rendered (machine clock 12:49): the release from the stance-end offset + MIN_REACH0, flexion strikes; 07l: 22
stances on 298 body-frames.** Film (`$S/lock_diff_strip2.py --a v103 --b v104`, the DB id 0 566-580): the only change
is the release 576-580 -- the trailing leg no longer stretches at 578 (the foot sits under him as the film's does);
the stance 567-575 identical to v103; whole scene 450 / 500 / 562 unchanged. v104 is an improvement on v103's one
open defect but with fewer stances (the flexion strikes). v105 chain launched (machine ~13:00) with the reach-signal
strike (commit f5ef27e, 32 tests): the film decides between v103 / v104 / v105 -- v105 expected best (28 stances,
the foot ahead of the hip by construction, no stretch).
PAUSE (user powering off, machine ~13:20): the v105 chain was mid-render (`$S/chain_v105.sh`, log `$S/chain_v105.log`).
ON RESUME: re-run `nohup bash $S/chain_v105.sh > $S/chain_v105.log 2>&1 < /dev/null &` (05k resumes from existing
frames in render_hifi_v105 / render_view_v105 / render_ezview_v105), then the strips: id 0 561-577 + 583-597, id 2
541-557, id 30 447-463, id 28 521-537 (`lock_diff_strip2.py --a v103 --b v105`), the whole scene 450 / 500 / 562, then
the v105 verdict, the joints export + viewer, the write-up. Repo at f5ef27e (reach-signal strike default).

**Resume (machine ~15:50-16:20).** v105 chain relaunched after the power-off; the hifi + sideline blend finished, the
endzone view crawled (39 / 201) beside two of the user's `uv` Python 3.12 processes holding 11.9 of 12.3 GB; on the
user's word both were killed (pids 15600 / 54304) and the endzone view relaunched (05k resumes from its frames).
VPoser V02_05 (user's download) moved to `data/body_models/vposer/V02_05/` (snapshots epoch 08 / 13 ckpt + yaml;
gitignored). TRAP: `pip install git+human_body_prior` into smplx312 swapped torch for 2.13.0+cpu (CUDA gone; the
running endzone render died, exit 127); restored `torch==2.11.0 --index-url .../whl/cu128` (cuda True; the package
still imports under its version complaint). Next unit: the VPoser ruler (pose/pose_prior.py + 09j): the latent norm
per drawn body-frame as the plausibility score, the projection decode(encode(pose)) as the correction, gated on the
keypoint residual; scored on 09d / 07l / the film.

**v105 rendered (hifi + sideline blend machine ~16:05; the endzone blend re-rendering after the GPU clearing): v100
tables + the foot lock's final form -- reach-signal strikes, the release from the stance-end offset, the box +
distance engagement gate (commit f5ef27e; module defaults). CURRENT BEST, film-checked on the sideline.** 07l: 39
stances on 587 body-frames. Film (`--a v103 --b v105`): the DB id 0's second stance 584-596 holds the right foot on
the turf through 586-592 where v103 slid it, the swing at 594-596 as the film's; the backpedalling DB 30 (448-462)
and the shuffling LB 28 (522-536) read as planted steps where v103 glided; the whole scene 450 / 500 / 562
unchanged. Band rulers (gated, reach): planted 9 -> 17 %, ratio 0.76 -> 0.74, ankle 6.0 -> 6.8 / 17.3 -> 18.6 px,
jitter p90 +7 %. Viewer Version 20 = v105 joints (export running). The lock unit is CLOSED at this form; open
only if more plays show a new failure mode.
