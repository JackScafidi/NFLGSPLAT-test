"""A pretrained pose prior (VPoser): the plausibility ruler, and its encoder as a residual in the fit.

WHY. The user asked for a model that flags implausible joint configurations. Training one on play 1's own fits
would teach it play 1's own mistakes; VPoser (Pavlakos et al. 2019, V02_05 retrained on AMASS for SMPL-X) already
knows what human bodies do. It is a variational autoencoder over the 21-joint SMPL-X body pose (63 axis-angle
numbers) with a 32-d latent and a unit-Gaussian prior, so the latent's distance from the origin scores how far a
pose sits from the mocap manifold (the plausibility ruler) without training.

WHAT. ``load`` reads the checkpoint from data/body_models/vposer/V02_05 (human_body_prior, torch, CPU is enough).
``scores`` gives the latent norm per body-frame; ``encoder`` is the encoder mean in numpy for the fit's opt-in
VPoser residual (fuse_smplx / fit_mono2d ``vposer_weight``, 0 = off). The render-time shift toward the projection
(``decode(encode(pose))``) was measured and rejected (2026-09-25) and removed.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from nfl_gsplat import settings

VPOSER_DIR: str = str(settings.get().body_models / "vposer" / "V02_05")


def load(vposer_dir: str | Path = VPOSER_DIR):
    """The VPoser model (eval, no grad) from its experiment directory (snapshots/*.ckpt + *.yaml). Loaded by hand:
    human_body_prior's load_model splits paths on '/', which on Windows leaves it unable to find the yaml."""
    import glob
    import os

    import torch
    from human_body_prior.models.vposer_model import VPoser
    from omegaconf import OmegaConf

    d = Path(vposer_dir)
    yamls = sorted(glob.glob(str(d / "*.yaml")))
    ckpts = sorted(glob.glob(str(d / "snapshots" / "*.ckpt")), key=os.path.getmtime)
    if not yamls or not ckpts:
        raise FileNotFoundError(f"VPoser needs a *.yaml and snapshots/*.ckpt under {d}")
    cfg = OmegaConf.load(yamls[0])
    vp = VPoser(cfg)
    sd = torch.load(ckpts[-1], map_location="cpu", weights_only=False)["state_dict"]
    sd = {(k[len("vp_model."):] if k.startswith("vp_model.") else k): v for k, v in sd.items()}
    vp.load_state_dict(sd, strict=False)
    for p in vp.parameters():
        p.requires_grad_(False)
    vp.eval()
    return vp


def canonical(body_pose: np.ndarray) -> np.ndarray:
    """The same rotations with every axis-angle vector folded under pi (``r -> r * (|r| - 2 pi) / |r|`` while
    ``|r| > pi``), shape kept. The timeline unwraps rotation vectors along a track for continuity and holds the
    last record forward, so a rendered body can carry ``|r| > pi``; VPoser was trained on canonical vectors and
    read such a hip as 27 where the same rotation reads 6 (2026-09-24). Every entry to the prior goes through
    here."""
    r = np.asarray(body_pose, float)
    out = r.reshape(-1, 3).copy()
    n = np.linalg.norm(out, axis=1)
    for _ in range(4):                                   # |r| < 3 pi in practice; loop for safety
        m = n > np.pi
        if not m.any():
            break
        out[m] *= ((n[m] - 2 * np.pi) / n[m])[:, None]
        n = np.linalg.norm(out, axis=1)
    return out.reshape(r.shape)


def encode(vp, body_pose: np.ndarray) -> np.ndarray:
    """Latent means ``[N, 32]`` for body poses ``[N, 21, 3]`` (or ``[N, 63]``) axis-angle (canonicalised first)."""
    import torch

    bp = canonical(np.asarray(body_pose, np.float32)).astype(np.float32).reshape(-1, 63)
    with torch.no_grad():
        q = vp.encode(torch.from_numpy(bp))
    return q.mean.cpu().numpy()


def scores(vp, body_pose: np.ndarray) -> np.ndarray:
    """The plausibility ruler: the latent mean's norm per pose ``[N]`` (0 = the mean pose; mocap sits mostly under
    ~5; the fits' tail is what the ruler is for)."""
    return np.linalg.norm(encode(vp, body_pose), axis=1)


# ---- the encoder in numpy, for the fit ----------------------------------------------------------------------------
class NumpyEncoder:
    """VPoser's encoder mean as numpy: BatchNorm(63) -> Linear -> LeakyReLU(0.01) -> BatchNorm(512) -> Linear -> Linear
    -> mu. Built once from the torch model's state; a least-squares fit calls it ~70 times an iteration."""

    def __init__(self, vp):
        sd = {k: v.detach().cpu().numpy().astype(np.float64) for k, v in vp.state_dict().items() if k.startswith("encoder_net")}
        def bn(i):
            g, b, m, v = sd[f"encoder_net.{i}.weight"], sd[f"encoder_net.{i}.bias"], sd[f"encoder_net.{i}.running_mean"], sd[f"encoder_net.{i}.running_var"]
            scale = g / np.sqrt(v + 1e-5)
            return scale, b - m * scale
        self.bn1 = bn(1); self.bn4 = bn(4)
        self.w2, self.b2 = sd["encoder_net.2.weight"], sd["encoder_net.2.bias"]
        self.w6, self.b6 = sd["encoder_net.6.weight"], sd["encoder_net.6.bias"]
        self.w7, self.b7 = sd["encoder_net.7.weight"], sd["encoder_net.7.bias"]
        self.wmu, self.bmu = sd["encoder_net.8.mu.weight"], sd["encoder_net.8.mu.bias"]

    def __call__(self, body_pose) -> np.ndarray:
        """Latent means ``[N, 32]`` (or ``[32]`` for one pose) from body poses ``[N, 63]`` / ``[63]`` / ``[N, 21, 3]``."""
        x = canonical(np.asarray(body_pose, np.float64))
        one = x.ndim == 1 or (x.ndim == 2 and x.shape == (21, 3))
        x = x.reshape(-1, 63)
        x = x * self.bn1[0] + self.bn1[1]
        x = x @ self.w2.T + self.b2
        x = np.where(x > 0, x, 0.01 * x)
        x = x * self.bn4[0] + self.bn4[1]
        x = x @ self.w6.T + self.b6
        x = x @ self.w7.T + self.b7
        z = x @ self.wmu.T + self.bmu
        return z[0] if one else z


_ENC = None


def encoder(vposer_dir: str | Path = VPOSER_DIR) -> NumpyEncoder:
    """The module's cached numpy encoder (loaded from the torch checkpoint on first use)."""
    global _ENC
    if _ENC is None:
        _ENC = NumpyEncoder(load(vposer_dir))
    return _ENC
