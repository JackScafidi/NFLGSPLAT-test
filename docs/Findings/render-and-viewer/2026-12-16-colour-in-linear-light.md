---
type: findings
date: 2026-12-16
subject: render-and-viewer
---

# Colour in linear light (05k --linear): the dark fringe was the colour space, the maroon was the light

05k lit, blended and blurred sRGB-encoded values, so every half-covered pixel (a limb's edge, a numeral's edge,
a player against the turf) carried only 65-81 % of the light it should: dark outlines, and 3-5 px limbs that are
mostly edge read darker than the kit. `--linear` decodes every colour to linear light, lights and composites there
and encodes once on output. It does not by itself make the red brighter: scaling under a power curve keeps the
channels' ratios, so "the reds read maroon" was how dark the light left them, a tuning question.

## Tried

`nfl_gsplat/render/colour.py`: the IEC 61966-2-1 sRGB curves (numpy and torch), `batch_to_linear` for a
degree-0 batch, `to_uint8` that rounds. 05k `--linear` (default off) decodes the field, bodies, decals, ball and
backdrop, lights with `shade.LINEAR_LIGHT`, composites, applies `--post-blur` to the light and encodes once.
`LINEAR_LIGHT` (ambient 0.40, diffuse 0.93, bounce 0.085) is the gamma set's two ends raised to the curve's ~2.2,
so the far side, full light and the underside read as on the 2026-09-26 stills and only the summing of light
changes. All measured on CPU with synthetic splats, no footage; `tests/test_colour.py`.

## Measured

- Edge light at 30-70 % coverage, one splat through `splat_torch`, gamma path against the true mix of the two
  lights (Rec. 709 luminance): KC red over turf 0.685 (min 0.667); a white numeral on KC red 0.689 (min 0.653);
  a white kit over turf 0.812 (min 0.784). The linear path matches the true mix to 0.1 %.
- A KC-red cylinder (0.5 m wide, 1.8 m) under `--shade`, 05k's key light, a sideline-like camera: lit decile
  (0.853, 0.086, 0.211) gamma against (0.882, 0.089, 0.218) linear, the kit being (0.89, 0.09, 0.22); body median
  0.816 against 0.849 in red. Hue is the same in both.
- Every 8-bit value survives decode then encode exactly, so an unlit surface comes out as it went in.
- 05k's default path truncates to 8 bits, `(255 * x).astype(uint8)`: half a level dark on average. Left as is;
  the linear path rounds.
- Both light sets go past 1 on faces turned to the key light (1.14 gamma, 1.33 linear), so a white kit clips
  there either way. An energy-normalised set (ambient + diffuse = 1) would stop that but darkens the
  camera-facing red to ~0.86 of the kit: judge on the stills before changing.

## Not done

The 05i appearance fit compared its render with footage pixels in gamma space; `--linear` decodes its colours
after the fact, which is close but not the fit a linear compositor would have made. Refitting in linear needs the
PC. The footage is BT.709/BT.1886; decoding it with the sRGB curve differs in the shadows, and only the round trip
matters here.

## Related

- [Render and viewer](../render-and-viewer.md) · **Concepts:** [Render and viewer](../../Concepts/render-and-viewer.md)
