---
type: findings
date: 2026-09-16
subject: rulers
play: play 1 unless it says otherwise
---

# Hip triangulation, retracted: the endzone side was half a second off

> **Corrected later in this note:** the hip triangulation and its A/Bs are invalid (the retraction is in this note).

Moved word for word. [Rulers (how results are measured)](../rulers.md) · part 25 of 32 of one long entry · [before](../placement/2026-09-16-placement-alone-smoother-lowest-ankle-and-gap-bridge-a-bs.md) · [after](../motion/2026-09-16-the-fill-bridge-pops-classified-and-the-hole-rule-07l-v52-v53.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Hip triangulation vs the timeline (19:45, scratch probe_tri_hips).** 1717 live two-view frames
have a confident hip pair in both cameras; the hip centre triangulated from the two rays lands at
0.77 m (p10 0.60, p90 0.92 -- crouching to standing), the rays pass within 0.13 m of each other at
the median, and the point reprojects onto the hips at 5.3 px (sideline) / 8.4 px (endzone). 1541
(90 %) pass a ray gap < 0.5 m and hip height 0.5-1.4 m. The timeline's point against them, field
metres: dx +0.04 (|dx| p50 0.07, p90 0.18), dy -0.10 (|dy| p50 0.20, p90 0.58); by side of the
line, Baltimore's side dy -0.33 to -0.38 (x < -26), Kansas City's +0.01; worst ids 74 +0.62, 0 -0.49,
7 -0.48, 2 -0.34. So the geometry is fine and the sideline foot point + depth snap is what stands
0.2-0.6 m off along the sideline's depth, one way on the defence's side. Built: render/tri_hips
(triangulated_hips with the two gates, place_on_triangulated_hips), wired into load_play_timeline
behind `tri_hips=` (off until measured), tests. A/B next: endzone pelvis offset (the defect's ruler,
expect 42 -> ~10 px on paired frames), sideline pelvis offset (control), endzone lower joints,
hops, steps, census, root jitter.

First A/B (20:00, scratch probe_tri_ab): 4483 body-frames placed on triangulated hips (median move
0.15 m, p90 0.34) -- and the endzone pelvis offset does NOT move (43.4 -> 43.6 px p50, 121.6 p90),
sideline 4.3 -> 4.3, while live hops go 4 -> 2 and root jitter p90 0.0120 -> 0.0117, census equal.
The ground point is not what is drawn: place_from_refit then replaces it with the refit record's
own transl on every fitted frame within 1 m (5038 body-frames on the clip), and the two-view fit's
transl is what stands 43 px off the endzone hips -- its endzone weight is 0.3 and its place term
pulls toward the OLD ground point it was fitted with. So the triangulated hips only reach the render
where the refit is absent. Next: keep the triangulated point on its frames (skip the refit
placement there) and measure again; the memory says the refit placement halves root jitter, so
that ruler decides with the endzone offset.

Second A/B (20:10, the triangulated point kept through the refit placement; both arms on the new
10-frame bridge): endzone pelvis |d| 43.4 -> 44.2 px (p90 121.6 -> 123.5), sideline 4.3 -> 4.9,
live hops 4 -> 7, steps 5 -> 9, census 1.32 -> 1.43, root jitter p90 0.0116 -> 0.0217. REJECTED
hard: 4483 frames on the triangulated hips beside 2853 on the refit's transl, the two sources 0.2-0.6
m apart, so the run alternates between them wherever a hip pair's confidence dips -- jitter doubles,
and the endzone number cannot fall while half the frames are still the old point and the smoother
blends the halves. Same shape as the ankle-vs-box switching of 09-15, same remedy: not the points but
a windowed MEDIAN offset (triangulated minus placed) per id, applied to every frame
(`tri_hips.anchor_ground_to_tri`, window 15, support 3), after the refit placement. Measuring.

Third A/B (20:25, the anchor): 5872 body-frames shifted by a MEDIAN OF 0.04 m (p90 0.09) -- and the
endzone pelvis offset is still 44.3 px, sideline 4.3 -> 4.9, hops 4 -> 6, steps 5 -> 9, census 1.32
-> 1.40, jitter 0.0116 -> 0.0122. REJECTED (three forms of tri_hips lost; the flag stays off). The
number that matters is the 0.04 m: at the point where the anchor acts (after the depth snap and the
refit placement), the placed ground points already agree with the triangulated hips to 4 cm at the
median -- yet the drawn bodies end 0.2-0.6 m from those hips. So the divergence is made AFTER that
point, inside build_timeline (gap fill, the run smoother, the dedupe) or in how the state's xy is
turned into a drawn pelvis. Capturing the ground handed to build_timeline and comparing it per frame
with the final xy and the triangulated hips for ids 7, 2, 0, 74 (running).

**RETRACTION (20:35): the endzone side of every scratch ruler written tonight was half a second off.**
The probe found ground -> final xy 0.01 m (build_timeline moves nothing) and ground -> triangulated
hip +0.29 m for id 7, i.e. the placed point was already "0.3 m off" -- and the anchor had said 0.04 m.
Reading the frame arithmetic: the trusted tools (05t, 05q, the cross-view scorer probe_cache_in_timeline)
take endzone clip frame = timeline frame + offset (offset = -15); the probes written tonight from
probe_orient_flip2 onward used timeline frame - offset, thirty frames (0.5 s at 59.94 fps) the other
way. A man moving 2 m/s is a metre from where those keypoints say, a standing lineman is not -- which
is exactly the "structure" I read as a defence-side depth bias. INVALID: the endzone columns of the
unwrap A/B and the blind-axis A/Bs (their sideline / jitter / hops / census columns and the render
strips stand), the pelvis-offset table (id 40 "70 px deep"), the bias-vs-scatter analysis, the hip
triangulation and all three tri_hips A/Bs (they compared a body with keypoints from another instant;
the "0.2-0.6 m" was the man's own motion), the lowest-ankle A/B's endzone column, the
id_timeline_reproj endzone column. VALID: the unwrap (sideline, jitter, strips, render), the orphan
rule, the fill bridge, the blind-axis rejection (steps and census), the geodesic and spine-20
decisions (the cross-view scorer indexes correctly), the seen-frame offset bins (sideline only).
Re-measuring with frame + offset: the pelvis offsets, the bias table, the triangulation. The lowest
ankle is re-measured too (its ruler was the broken one). tri_hips stays off and its docstring is
corrected once the numbers are real.

**Corrected numbers (20:50, frame + offset).** Endzone pelvis offset over 2062 live body-frames with
endzone hips: |d| p50 9.8 px, p90 19.0, 92 % within 20 px, 97 % within 40; two-view frames 9.5 / 18.2,
endzone-only frames 15.8 / 60.3 (n 133); no team or field-side structure (dx 0.4, dy 7.4 overall).
Hip triangulation on 1883 two-view frames (all pass the gates): rays meet within 0.06 m, hip height
0.84 m, reprojection 2.6 / 4.1 px, and the timeline's placement is 0.04 m (x) / 0.02 m (y) from it
at the median, 0.08 / 0.05 at p90, no id above 0.10. THE PAIRED PLACEMENT IS RIGHT. The endzone-depth
thread is closed; what remains of it is the endzone-only stretches (133 body-frames, p90 60 px, id
198's eight frames at 67 px), a population too small to chase before play 2. render/tri_hips is kept
as a ruler (the triangulation and its gates, docstring rewritten with these numbers); its placement,
keep-set and anchor code are deleted (commit below). The lowest-ankle A/B is re-run on the corrected
ruler for completeness.

Unwrap A/B re-measured on the corrected ruler (20:55): endzone lower joints p50/p90 12.4 / 21.4 (v49
timeline) -> 12.4 / 20.8 (unwrap), sideline limbs 7.2 / 16.2 -> 7.1 / 15.0, joint jitter p90 0.0354 ->
0.0327 (n 3169 body-frames). The unwrap is better on every valid column, the other camera included;
the earlier "endzone unchanged at 51.8 / 129" was the broken index (its level alone should have
said so: 129 px at p90 is a body length).
