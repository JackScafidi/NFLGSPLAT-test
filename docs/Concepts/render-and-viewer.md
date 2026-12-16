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
- A [remote run](../Reference/remote-runs.md) makes two renders: one on the footage's field, which stays on the PC, and one on the drawn field, which is published. Built, not yet run on a real play.
- 05k lights and blends gamma-encoded colours by default; `--linear` does it in linear light (no dark fringe at edges), not yet judged on a play ([finding](../Findings/render-and-viewer/2026-12-16-colour-in-linear-light.md)).
- `viewer/play_room.html` reads a joints file and offers any angle and a first-person view; it is hardcoded to play 1.

## Where in the code

- `scripts/05k_render_hifi.py`
- `nfl_gsplat/compositing/splat_torch.py`: the GPU rasteriser
- `nfl_gsplat/render/`: `shade.py`, `colour.py`, `sky.py`, `uniform.py`, `helmet.py`
- `viewer/play_room.html`

## Notes

- **Findings:** [Render and viewer](../Findings/render-and-viewer.md), [Pipeline runs and versions](../Findings/pipeline-and-versions.md)
- **Decisions:** [0002: Layers 1 and 4 first](../Decisions/0002-layers-1-and-4-first.md), [0019: Run plays from the laptop](../Decisions/0019-remote-runs.md)
- **Related:** [Play data](play-data.md), [Head](head.md), [Ball](ball.md)

## Next

Make the render and viewer read only the play data; make the viewer load any play. See the [Foundations plan](https://claude.ai/artifact/K7SoiabWPzAFs2HgP2Ekpz).
