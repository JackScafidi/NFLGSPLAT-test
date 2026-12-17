---
type: concept
kind: stage
status: working
updated: 2026-12-16
---

# Render and viewer

Layer 4: the 1080p render and the browser viewer that show the play from any angle.

**Pipeline stage** · status: **working**

## Today

- `scripts/05k_render_hifi.py` renders every body as Gaussians on the GPU, with a procedural field and stadium backdrop.
- 05k rasterises with `splat_torch` (default, classic) or, with `--backend gsplat`, gsplat's kernels from a prebuilt wheel (antialiased by default); gsplat is not yet run on the PC. Antialiased narrows thin limbs but leaves the drawn field 84-89 % opaque ([finding](../Findings/render-and-viewer/2026-12-16-antialiased-splatting-and-the-gsplat-backend.md)).
- A [remote run](../Reference/remote-runs.md) makes two renders: one on the footage's field, which stays on the PC, and one on the drawn field, which is published. Built, not yet run on a real play.
- 05k lights and blends gamma-encoded colours by default; `--linear` does it in linear light (no dark fringe at edges), not yet judged on a play ([finding](../Findings/render-and-viewer/2026-12-16-colour-in-linear-light.md)).
- `05k --profile NAME` draws a named look from `configs/render_profiles.yaml` (`follow`, `skycam`, `broadcast_sideline`, `broadcast_endzone`): the published clips' flags at stride 1. Flags on the command line still win.
- `viewer/play_room.html` reads a joints file and offers any angle and a first-person view; it is hardcoded to play 1.

## Where in the code

- `scripts/05k_render_hifi.py`
- `nfl_gsplat/compositing/frame_renderer.py`: 05k's choice of rasteriser
- `nfl_gsplat/compositing/splat_torch.py`: the torch rasteriser (classic or antialiased)
- `nfl_gsplat/compositing/render_gsplat.py`: the gsplat rasteriser
- `nfl_gsplat/render/`: `shade.py`, `colour.py`, `sky.py`, `uniform.py`, `helmet.py`, `profiles.py`
- `configs/render_profiles.yaml`
- `viewer/play_room.html`

## Notes

- **Findings:** [Render and viewer](../Findings/render-and-viewer.md), [Pipeline runs and versions](../Findings/pipeline-and-versions.md)
- **Decisions:** [0002: Layers 1 and 4 first](../Decisions/0002-layers-1-and-4-first.md), [0019: Run plays from the laptop](../Decisions/0019-remote-runs.md)
- **Related:** [Play data](play-data.md), [Head](head.md), [Ball](ball.md)

## Next

Make the render and viewer read only the play data; make the viewer load any play. See the [Foundations plan](https://claude.ai/artifact/K7SoiabWPzAFs2HgP2Ekpz).
