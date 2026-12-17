---
type: findings
date: 2026-12-16
subject: render-and-viewer
---

# Antialiased splatting and the gsplat backend: thin limbs, the field's coverage, the window cap

The Mip-Splatting 2-D filter ("antialiased") conserves each splat's coverage to 1.7 % where classic adds
eps2d's area, and narrows a 4-px limb from 6.81 to 6.37 px with no holes; but it leaves the drawn field only
84-89 % opaque (classic 93-100 %). splat_torch's 40-px window cap never bites at 05k's cameras.

## Tried

`splat_torch.render` gained `rasterize_mode` ("classic", unchanged and the default; "antialiased") and
`eps2d`. Antialiased scales each opacity by `sqrt(det(S) / det(S + eps2d I))` of the undilated 2-D
covariance, Mip-Splatting's eq. 10 (Yu et al., CVPR 2024, [arXiv 2311.16493](https://arxiv.org/abs/2311.16493)),
which their sec. 4 gives as the fix for 3DGS's dilation "accumulating more light than what physically
reaches the pixel"; gsplat's `rasterize_mode="antialiased"` is the same formula. 05k got `--backend
{torch,gsplat}`, `--rasterize-mode`, `--eps2d` through `compositing.frame_renderer`. All on CPU, no footage:
synthetic splats and tubes (tests), and `scripts/05w_compare_backends.py` (the procedural field at 0.12 m and
22 tube-and-sphere bodies of ~9.7k splats each, 1.9 m tall, 05k's default camera).

## Measured

**Coverage of one splat** (sum of alpha over the crop, opacity 0.5): sigma 1 px, antialiased 3.108 against
2 pi s^2 = 3.142, classic 4.054 against 2 pi (s^2 + 0.3) = 4.084; sigma 0.5 px, 0.772 vs 0.785 and 1.718 vs
1.728; sigma 3 px, 28.04 vs 28.27 and 28.99 vs 29.22. The 1/255 alpha cut and the 3-sigma window drop the rest.

**A thin limb** (a tube from `mesh_to_gaussians`, ~1 px vertex spacing, half-max width of alpha averaged over
10 sub-pixel offsets; truth is the tube's width):

| Truth | eps2d 0 (no filter) | classic 0.3 | antialiased 0.3 | antialiased 0.1 |
| --- | --- | --- | --- | --- |
| 3 px | 4.74 | 5.91 | 5.51 | 5.04 |
| 4 px | 5.49 | 6.81 | 6.37 | 5.85 |
| 5 px | 6.38 | 7.77 | 7.32 | 6.77 |

Interior alpha never fell below 0.9999 in any mode: no holes. Antialiasing takes back ~0.45 px of the
dilation's ~1.35 px; alpha compositing of overlapping opaque splats is not linear, so conserving each splat's
integral does not conserve the silhouette. The 1.5-1.7 px left at eps2d 0 is the splats' own size
(`mesh_to_gaussians`: sigma 0.75 x the edge length, ~0.85 px here), which no mode changes.

**The field** (alpha of the field alone, 960x540, rows 160 / 340 / 520 of the frame, mean, min): classic
0.999 / 0.958 / 0.927, min 0.878 near the camera (the visible texel stipple: `texture_to_gaussians`' sigma is
0.5 x the texel, so a texel's corner gets ~0.84 from its four neighbours); antialiased 0.843 / 0.874 / 0.893,
min 0.836; antialiased eps2d 0.1, 0.868 / 0.895 / 0.902. The background shows through, so the antialiased
field's green channel averages 0.44 against classic's 0.50. Field sigma x 1.5: classic >= 0.995, antialiased
0.985-0.995; x 2: 1.000 in both.

**The whole frame** (960x540 on a 4-core CPU, not the PC): torch classic 9.10 s, antialiased 8.64 s; classic
vs antialiased mean abs 0.021, max 0.749, PSNR 28.9 dB, almost all of it the field's coverage.

**splat_torch's window cap** (`MAX_WINDOW_PX` 40 on the 3-sigma radius, 1920x1080, splats whose window reaches
the frame): 05k's default camera (eye offset 2, -34, 13, fov 55): field max 16.9 px, bodies 3.7 px, none
capped. A broadcast-like camera (75 m back, 30 m up) at fov 20 / 8: field 15.5 / 33.9 px, none capped. A
close camera (0, -12, 4 from the target, fov 55): 371 field splats capped, max radius 45.7 px, the worst
losing 1.6 % of its weight. The pipeline's follow camera (2, -26, 10, fov 50): 24 capped, ground splats
behind and below the eye at depth 0.10-0.16 m whose linearised footprint (radius up to 1.8M px) would lay up
to 0.20 alpha over 56 % of the frame; the cap hides them, by accident.

## Learned

- Antialiased is right for bodies at 05k's scale and wrong for the field as built: before it becomes a
  default, the field needs wider texels (sigma >= 0.75 x the texel) or its own mode. That changes the field's
  look and must be judged on a frame first.
- The real limb bloat is the splats' size; eps2d 0.1 instead of 0.3 recovers as much as antialiasing does.
- Raising or removing the window cap needs frustum culling first (gsplat clamps the projection to 1.3 x the
  field of view for the same floaters).
- gsplat samples pixel centres at +0.5; the repo's OpenCV intrinsics put them at integers. Every gsplat call
  before this sat half a pixel off; `render_gsplat.gsplat_K` shifts K.

## In the code today

`compositing/splat_torch.py` (`rasterize_mode`, `eps2d`, `SceneParams.cat`), `compositing/render_gsplat.py`
(`GsplatScene`, `render_frame`, the half-pixel K, a SetupError naming the prebuilt-wheel install),
`compositing/frame_renderer.py`, 05k's flags (default output byte for byte as before), `scripts/05w_compare_backends.py`,
`tests/test_splat_torch_antialias.py`, `tests/test_render_gsplat.py` (a gpu parity test, not yet run),
`tests/test_frame_renderer.py`. gsplat itself was not run: no GPU here.

## Related

- [Render and viewer](../render-and-viewer.md) · **Concepts:** [Render and viewer](../../Concepts/render-and-viewer.md)
