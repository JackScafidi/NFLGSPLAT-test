"""Colour management for the hi-fi render: sRGB-encoded colours in, linear light for lighting and blending, sRGB out.

WHY. Every colour that enters 05k is an sRGB-encoded (display) value: the kit and helmet constants were picked by eye
off the footage, the field texture is footage or a painted 8-bit image divided by 255, the fitted appearance (05i)
was fitted against footage pixels. The render then multiplies those values by a light factor (render.shade), blends
overlapping splats front to back (``C = sum T_i a_i c_i``), blurs the frame (``--post-blur``) and writes the floats
straight to 8 bits. All three are sums of light, which are only right in linear light: averaging two sRGB values
gives a colour darker than the average of the two lights (a red jersey's edge against green turf, or a white
numeral's edge on a red jersey, darkens into a fringe), and a light factor applied to an encoded value falls off
with the encoding's curve rather than the light's.

WHAT. The sRGB transfer functions of IEC 61966-2-1 (the piecewise curve, not a bare 2.2 power), for numpy and torch,
and ``batch_to_linear`` for a degree-0 GaussianBatch's DC colour. The same pair is used in and out, so a surface that
is neither lit nor blended comes out with exactly the 8-bit value it went in with. Broadcast footage is BT.709/BT.1886
encoded; decoding it with the sRGB curve differs from BT.1886 (gamma 2.4) mostly in the shadows, and the round trip,
not the absolute scene radiance, is what the render needs.

05k uses this only behind ``--linear`` (default off: the default output is unchanged).
"""
from __future__ import annotations

import dataclasses

import numpy as np

# IEC 61966-2-1:1999 sRGB transfer function constants.
_A = 0.055
_GAMMA = 2.4
_ENC_KNEE = 0.0031308          # linear value where the encode switches from the line to the power curve
_DEC_KNEE = 0.04045            # encoded value where the decode switches (12.92 * _ENC_KNEE, rounded by the standard)
_SLOPE = 12.92

SH_C0 = 0.28209479177387814


def srgb_to_linear(x):
    """sRGB-encoded values in [0, 1] -> linear light (IEC 61966-2-1 EOTF). numpy arrays or torch tensors; values
    outside [0, 1] are clamped first (an encoded value has no meaning outside it)."""
    if _is_torch(x):
        import torch

        c = x.clamp(0.0, 1.0)
        return torch.where(c <= _DEC_KNEE, c / _SLOPE, ((c + _A) / (1.0 + _A)) ** _GAMMA)
    c = np.clip(_as_float(x), 0.0, 1.0)
    return np.where(c <= _DEC_KNEE, c / _SLOPE, ((c + _A) / (1.0 + _A)) ** _GAMMA).astype(c.dtype)


def linear_to_srgb(x):
    """Linear light in [0, 1] -> sRGB-encoded values (the inverse of ``srgb_to_linear``); clamped to [0, 1] first, so
    an over-bright pixel saturates at white the way a camera clips."""
    if _is_torch(x):
        import torch

        c = x.clamp(0.0, 1.0)
        # clamp_min inside the power: torch evaluates both branches of where, and 0 ** (1/2.4) has an infinite gradient
        return torch.where(c <= _ENC_KNEE, c * _SLOPE, (1.0 + _A) * c.clamp_min(_ENC_KNEE) ** (1.0 / _GAMMA) - _A)
    c = np.clip(_as_float(x), 0.0, 1.0)
    return np.where(c <= _ENC_KNEE, c * _SLOPE,
                    (1.0 + _A) * np.maximum(c, _ENC_KNEE) ** (1.0 / _GAMMA) - _A).astype(c.dtype)


def to_uint8(x) -> np.ndarray:
    """Encoded floats in [0, 1] -> uint8 by ROUNDING. (05k's default path truncates, ``(255 * x).astype(uint8)``,
    which biases every pixel half a level dark; the linear path rounds.)"""
    if _is_torch(x):
        x = x.detach().cpu().numpy()
    return np.clip(np.rint(np.asarray(x, np.float64) * 255.0), 0, 255).astype(np.uint8)


def batch_to_linear(batch):
    """A degree-0 GaussianBatch whose DC colour (sRGB-encoded, the way every builder in this repo stores it) is
    decoded to linear light; everything else is the same. ``None`` and empty batches pass through. A batch with
    view-dependent SH is refused: the higher bands of an sRGB fit have no linear counterpart."""
    if batch is None or not len(batch.xyz):
        return batch
    if batch.sh_degree != 0:
        raise ValueError(f"batch_to_linear: sh_degree {batch.sh_degree}; only degree-0 (diffuse) batches can be "
                         "converted. Refit the appearance in linear light, or render without --linear.")
    rgb = np.clip(batch.sh[:, :, 0].astype(np.float64) * SH_C0 + 0.5, 0.0, 1.0)
    lin = srgb_to_linear(rgb)
    return dataclasses.replace(batch, sh=((lin - 0.5) / SH_C0)[:, :, None].astype(np.float32))


def _as_float(x) -> np.ndarray:
    a = np.asarray(x)
    return a.astype(a.dtype if a.dtype in (np.float32, np.float64) else np.float32)


def _is_torch(x) -> bool:
    return type(x).__module__.startswith("torch")
