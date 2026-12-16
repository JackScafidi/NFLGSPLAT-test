#!/usr/bin/env python
"""Compare 05k's rasterisers on a synthetic play: time, image differences, limb width.

No footage and no body models: the procedural field (field.procedural_field at
--field-res-m, as 05k) and --players synthetic bodies built from tubes and a
head sphere (--body-height tall, 1.5 cm vertex spacing: ~9.5k vertices, like SMPL-X's 10,475), turned
into Gaussians by compositing.mesh_to_gaussians. The camera is 05k's default:
--eye-offset from a target 1 m above the scene centre, --fov horizontal.

For every available backend x rasterize mode (compositing.frame_renderer) it
prints the time per frame, the pairwise image differences (mean and max abs,
PSNR) and the width of a thin limb (a tube --limb-px wide on screen, alpha
half-max width against the analytic one), and writes the frames and x8
difference images to --out-dir. It also reports splat_torch's window cap
(MAX_WINDOW_PX): how many on-screen splats need a wider window than it allows.

    python scripts/05w_compare_backends.py --width 1920 --height 1080
    python scripts/05w_compare_backends.py --device cpu --width 960 --height 540

gsplat is used when it imports with its kernels and --device is CUDA; with
--backends gsplat named explicitly it must, or the script fails.
"""
from __future__ import annotations

import argparse
import itertools
import math
import time
from pathlib import Path

import numpy as np

TEAM_RGB = ((0.89, 0.09, 0.22), (0.95, 0.95, 0.95))


def tube(p0, p1, radius, spacing):
    """``(V, F)`` of an open tube from ``p0`` to ``p1``, vertices ``spacing`` apart."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    axis = p1 - p0
    length = float(np.linalg.norm(axis))
    a = axis / length
    ref = np.array([0.0, 0.0, 1.0]) if abs(a[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(a, ref)
    u /= np.linalg.norm(u)
    v = np.cross(a, u)
    n_t = max(8, int(round(2 * np.pi * radius / spacing)))
    n_l = max(2, int(round(length / spacing)) + 1)
    th = np.linspace(0, 2 * np.pi, n_t, endpoint=False)
    s = np.linspace(0, 1, n_l)
    ring = radius * (np.cos(th)[:, None] * u + np.sin(th)[:, None] * v)            # [n_t, 3]
    V = (p0 + s[:, None, None] * axis + ring[None]).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(n_l - 1), np.arange(n_t), indexing="ij")
    a_, b_ = i * n_t + j, i * n_t + (j + 1) % n_t
    c_, d_ = a_ + n_t, b_ + n_t
    F = np.concatenate([np.stack([a_, c_, b_], -1).reshape(-1, 3), np.stack([b_, c_, d_], -1).reshape(-1, 3)])
    return V, F


def sphere(centre, radius, spacing):
    n_lat = max(6, int(round(np.pi * radius / spacing)))
    n_lon = max(8, int(round(2 * np.pi * radius / spacing)))
    lat = np.linspace(0, np.pi, n_lat + 1)[1:-1]
    lon = np.linspace(0, 2 * np.pi, n_lon, endpoint=False)
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    V = np.stack([np.sin(la) * np.cos(lo), np.sin(la) * np.sin(lo), np.cos(la)], -1).reshape(-1, 3)
    V = np.vstack([V, [[0, 0, 1], [0, 0, -1]]]) * radius + np.asarray(centre, float)
    F = []
    for i in range(n_lat - 2):
        for j in range(n_lon):
            a, b = i * n_lon + j, i * n_lon + (j + 1) % n_lon
            F += [[a, a + n_lon, b], [b, a + n_lon, b + n_lon]]
    top, bot = len(V) - 2, len(V) - 1
    last = (n_lat - 2) * n_lon
    for j in range(n_lon):
        F += [[top, (j + 1) % n_lon, j], [bot, last + j, last + (j + 1) % n_lon]]
    return V, np.asarray(F)


def player(xy, yaw, height, colour, spacing=0.015):
    """A ~``height`` m standing figure of tubes and a head, as one GaussianBatch."""
    from nfl_gsplat.compositing.mesh_to_gaussians import merge, mesh_to_gaussians

    k = height / 1.9
    c, s = math.cos(yaw), math.sin(yaw)
    rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

    def at(p):
        return rot @ (np.asarray(p, float) * k) + [xy[0], xy[1], 0.0]

    parts = [
        tube(at([0.10, 0, 0.02]), at([0.10, 0, 0.92]), 0.075 * k, spacing),       # legs
        tube(at([-0.10, 0, 0.02]), at([-0.10, 0, 0.92]), 0.075 * k, spacing),
        tube(at([0, 0, 0.90]), at([0, 0, 1.55]), 0.17 * k, spacing),             # torso
        tube(at([0.22, 0, 1.50]), at([0.30, 0.10, 0.92]), 0.048 * k, spacing),    # arms
        tube(at([-0.22, 0, 1.50]), at([-0.30, -0.05, 0.92]), 0.048 * k, spacing),
        tube(at([0, 0, 1.55]), at([0, 0, 1.66]), 0.06 * k, spacing),             # neck
        sphere(at([0, 0, 1.77]), 0.115 * k, spacing),                            # head
    ]
    return merge([mesh_to_gaussians(V, F, colour=colour) for V, F in parts])


def players(n, centre, height, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        side = i % 2
        x = centre[0] + (1 if side else -1) * rng.uniform(1.0, 8.0)
        y = centre[1] + rng.uniform(-15.0, 15.0)
        out.append(player((x, y), rng.uniform(0, 2 * np.pi), height * rng.uniform(0.95, 1.03), TEAM_RGB[side]))
    return out


def window_report(K, R, t, batch, width, height, device):
    """splat_torch's 3-sigma window radius against MAX_WINDOW_PX, over splats that reach the frame."""
    import torch

    from nfl_gsplat.compositing import splat_torch as st

    with torch.no_grad():
        means, cov, depth = st.project(st.SceneParams.from_batch(batch, device=device), K, R, t)
    sig = torch.sqrt(torch.clamp(torch.maximum(cov[:, 0, 0], cov[:, 1, 1]), min=1e-6))
    r = st.WINDOW_SIGMAS * sig
    m = means
    reach = ((depth > st.MIN_DEPTH) & (m[:, 0] + r >= 0) & (m[:, 0] - r < width)
             & (m[:, 1] + r >= 0) & (m[:, 1] - r < height))
    over = reach & (r > st.MAX_WINDOW_PX)
    r_on = r[reach]
    # energy outside a (2 x 40 + 1)-px square for an isotropic splat of that sigma
    lost = 0.0
    if bool(over.any()):
        s_max = float(sig[over].max())
        lost = 1.0 - math.erf((st.MAX_WINDOW_PX + 0.5) / (s_max * math.sqrt(2))) ** 2
    return {"reach": int(reach.sum()), "r_max": float(r_on.max()) if r_on.numel() else 0.0,
            "r_p99": float(torch.quantile(r_on, 0.99)) if r_on.numel() else 0.0,
            "over": int(over.sum()), "max_energy_lost": lost}


def halfmax_width(col):
    above = np.nonzero(col >= 0.5)[0]
    if len(above) == 0 or above[0] == 0 or above[-1] == len(col) - 1:
        return float("nan")
    i0, i1 = above[0], above[-1]
    lo = i0 - (col[i0] - 0.5) / (col[i0] - col[i0 - 1])
    hi = i1 + (col[i1] - 0.5) / (col[i1] - col[i1 + 1])
    return float(hi - lo)


def limb_width(renderer, width_px, spacing_px=1.0):
    """Mean alpha half-max width (px) and min interior alpha of a white tube ``width_px`` wide."""
    from nfl_gsplat.compositing.mesh_to_gaussians import mesh_to_gaussians

    f, z = 500.0, 10.0
    px = z / f
    V, F = tube([-30 * px, 0, z], [30 * px, 0, z], width_px / 2 * px, spacing_px * px)
    body = mesh_to_gaussians(V, F, colour=(1.0, 1.0, 1.0))
    R, t = np.eye(3), np.zeros(3)
    ws, mins = [], []
    for off in (0.0, 0.25, 0.5, 0.75):
        K = np.array([[f, 0, 50.0], [0, f, 30.0 + off], [0, 0, 1.0]])
        a = renderer.render([body], K, R, t, 100, 60, background=(0.0, 0.0, 0.0))[..., 1].cpu().numpy()
        a = a[:, 35:65]
        ws.append(np.nanmean([halfmax_width(a[:, j]) for j in range(a.shape[1])]))
        inside = np.abs(np.arange(60) - (30.0 + off)) <= width_px / 2 - 1.0
        mins.append(float(a[inside].min()))
    return float(np.mean(ws)), float(min(mins))


def diff_stats(a, b):
    d = np.abs(a - b)
    mse = float(np.mean((a - b) ** 2))
    psnr = float("inf") if mse == 0 else 10 * math.log10(1.0 / mse)
    return float(d.mean()), float(d.max()), psnr


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=Path("data/render_backends"))
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fov", type=float, default=55.0, help="horizontal, degrees (05k's default)")
    ap.add_argument("--eye-offset", type=float, nargs=3, default=(2.0, -34.0, 13.0), metavar=("DX", "DY", "DZ"))
    ap.add_argument("--field-res-m", type=float, default=0.12)
    ap.add_argument("--players", type=int, default=22)
    ap.add_argument("--body-height", type=float, default=1.9)
    ap.add_argument("--centre", type=float, nargs=2, default=(0.0, 0.0), metavar=("X", "Y"))
    ap.add_argument("--backends", default="auto", help="comma list of torch,gsplat; auto = every one that runs")
    ap.add_argument("--modes", default="classic,antialiased")
    ap.add_argument("--eps2d", type=float, default=0.3)
    ap.add_argument("--limb-px", type=float, default=4.0, help="on-screen width of the thin-limb test tube")
    ap.add_argument("--repeat", type=int, default=3, help="timed frames per backend x mode (after one warm-up)")
    ap.add_argument("--device", default=None, help="default: cuda when available, else cpu")
    args = ap.parse_args()

    import imageio.v2 as imageio
    import torch

    from nfl_gsplat.compositing import frame_renderer as fr
    from nfl_gsplat.compositing.merge_ply import batch_from_arrays
    from nfl_gsplat.compositing.mesh_to_gaussians import merge
    from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at
    from nfl_gsplat.field.procedural_field import render_field_texture, texture_to_gaussians

    device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    if args.backends == "auto":
        backends = []
        for b in fr.BACKENDS:
            try:
                fr.resolve(b, device, modes[0], args.eps2d)
                backends.append(b)
            except Exception as e:  # noqa: BLE001 -- reported, and an explicit --backends fails
                print(f"backend {b}: not run ({type(e).__name__}: {e})")
    else:
        backends = [b.strip() for b in args.backends.split(",") if b.strip()]
        for b in backends:
            fr.resolve(b, device, modes[0], args.eps2d)

    tex = render_field_texture(res_m=args.field_res_m)
    f_xyz, f_rot, f_scale, f_opac, f_dc = texture_to_gaussians(tex, args.field_res_m)
    field = batch_from_arrays(f_xyz, f_rot, f_scale, f_opac, np.asarray(f_dc, np.float32)[:, :, None])
    bodies = players(args.players, args.centre, args.body_height)
    n_body = sum(b.num_gaussians for b in bodies)
    target = np.array([args.centre[0], args.centre[1], 1.0])
    R, t = look_at(target + np.array(args.eye_offset, float), target)
    K = intrinsics(args.width, args.height, fov_deg=args.fov)
    print(f"scene: field {field.num_gaussians} splats at {args.field_res_m} m, {args.players} bodies "
          f"{n_body} splats; {args.width}x{args.height}, fov {args.fov}, eye offset {tuple(args.eye_offset)}, "
          f"device {device}")

    wr_f = window_report(K, R, t, field, args.width, args.height, device)
    wr_b = window_report(K, R, t, merge(bodies), args.width, args.height, device)
    for name, wr in (("field", wr_f), ("bodies", wr_b)):
        print(f"window ({name}): {wr['reach']} splats reach the frame; 3-sigma radius max {wr['r_max']:.1f} px, "
              f"p99 {wr['r_p99']:.1f} px; {wr['over']} over MAX_WINDOW_PX"
              + (f" (worst loses {100 * wr['max_energy_lost']:.2f} % of its energy)" if wr["over"] else ""))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    images = {}
    for b, m in itertools.product(backends, modes):
        r = fr.FrameRenderer(b, device=device, rasterize_mode=m, eps2d=args.eps2d, static=field)
        times = []
        for k in range(args.repeat + 1):
            if device.startswith("cuda"):
                torch.cuda.synchronize()
            t0 = time.perf_counter()
            img = r.render(bodies, K, R, t, args.width, args.height, background=(0.06, 0.06, 0.08))
            if device.startswith("cuda"):
                torch.cuda.synchronize()
            if k:
                times.append(time.perf_counter() - t0)
            else:
                first = time.perf_counter() - t0
        arr = img.clamp(0, 1).cpu().numpy()
        images[(b, m)] = arr
        imageio.imwrite(args.out_dir / f"{b}_{m}.png", (255 * arr).astype(np.uint8))
        w, amin = limb_width(r, args.limb_px)
        print(f"{b:6s} {m:11s}: {np.mean(times):.3f} s/frame (min {np.min(times):.3f}, first {first:.3f}); "
              f"{args.limb_px:.1f}-px limb drawn {w:.2f} px wide (+{w - args.limb_px:.2f}), "
              f"min interior alpha {amin:.4f}")
    for (ka, a), (kb, b_) in itertools.combinations(images.items(), 2):
        mean, mx, psnr = diff_stats(a, b_)
        print(f"{ka[0]}/{ka[1]} vs {kb[0]}/{kb[1]}: mean abs {mean:.4f}, max abs {mx:.3f}, PSNR {psnr:.2f} dB")
        d = np.clip(8 * np.abs(a - b_), 0, 1)
        imageio.imwrite(args.out_dir / f"diff_{ka[0]}_{ka[1]}_vs_{kb[0]}_{kb[1]}.png", (255 * d).astype(np.uint8))
    print(f"frames and x8 differences in {args.out_dir}")


if __name__ == "__main__":
    main()
