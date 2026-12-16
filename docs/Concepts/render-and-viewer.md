---
type: concept
kind: stage
status: working
updated: 2026-11-30
---

# Render and viewer

Layer 4: the 1080p render and the browser viewer that show the play from any angle.

**Pipeline stage** · status: **working**

## Today

- `scripts/05k_render_hifi.py` renders every body as Gaussians on the GPU, with a procedural field and stadium backdrop.
- The field is one flat Gaussian per texel by default. `--field-mode warp` draws it instead as a texture looked up per pixel through the ground homography (`nfl_gsplat/render/field_warp.py`, mip-mapped), which removes the dark lattice between texels up close and the moire far away; the bodies and ball are splatted over it. Not yet the default.
- A [remote run](../Reference/remote-runs.md) makes two renders: one on the footage's field, which stays on the PC, and one on the drawn field, which is published. Built, not yet run on a real play.
- `viewer/play_room.html` reads a joints file and offers any angle and a first-person view; it is hardcoded to play 1.

## Where in the code

- `scripts/05k_render_hifi.py`
- `nfl_gsplat/compositing/splat_torch.py`: the GPU rasteriser
- `nfl_gsplat/render/`: `shade.py`, `sky.py`, `uniform.py`, `helmet.py`, `field_warp.py`
- `viewer/play_room.html`

## Notes

- **Findings:** [Render and viewer](../Findings/render-and-viewer.md), [Pipeline runs and versions](../Findings/pipeline-and-versions.md)
- **Decisions:** [0002: Layers 1 and 4 first](../Decisions/0002-layers-1-and-4-first.md), [0019: Run plays from the laptop](../Decisions/0019-remote-runs.md)
- **Related:** [Play data](play-data.md), [Head](head.md), [Ball](ball.md)

## Next

Make the render and viewer read only the play data; make the viewer load any play. See the [Foundations plan](https://claude.ai/artifact/K7SoiabWPzAFs2HgP2Ekpz).
