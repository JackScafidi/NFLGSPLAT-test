"""Per-frame camera calibration I/O.

Calibration is per-frame (cameras pan/tilt/zoom during a play). A
:class:`CameraTrack` holds per-frame K/R/t for one camera; ``cameras.npz`` packs
all cameras of a play. ``.at(frame)`` returns the (CameraIntrinsics, CameraPose)
for a given frame (clamped to range, since the two synced clips may differ by a
frame). Produced by scripts/02_autocalibrate.py (or the manual 02b fallback); consumed by every 3D stage.

LENS. A track may carry a :class:`~nfl_gsplat.utils.lens.LensModel`: the clip's
radial distortion as a function of focal length, so each frame's (k1, k2)
follows that frame's zoom (``.dist``, ``.at()``). It is stored in cameras.npz as
``<cam>_lens`` and, because several stages rebuild cameras.npz from a pinhole
solve (08b re-exports), also in a ``lens.json`` beside it that
:func:`load_camera_track` applies to a camera whose npz has none. No lens
anywhere is the pinhole camera every earlier file describes.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nfl_gsplat.errors import SetupError
from nfl_gsplat.utils.geometry import CameraIntrinsics, CameraPose
from nfl_gsplat.utils.io import atomic_write_bytes
from nfl_gsplat.utils.lens import LensModel
from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)
LENS_JSON: str = "lens.json"


@dataclass(frozen=True)
class CameraTrack:
    K: np.ndarray        # [T, 3, 3]
    R: np.ndarray        # [T, 3, 3]
    t: np.ndarray        # [T, 3]
    conf: np.ndarray     # [T]
    width: int
    height: int
    lens: LensModel | None = None    # None: pinhole (every file before distortion existed)

    @property
    def num_frames(self) -> int:
        return int(self.K.shape[0])

    @property
    def has_distortion(self) -> bool:
        return self.lens is not None and not self.lens.is_zero

    def distortion(self, frame: int) -> tuple[float, float] | None:
        """``(k1, k2)`` at ``frame`` (clamped like :meth:`at`), or None for a pinhole
        track: the ``dist`` argument of ``utils.geometry``'s projection helpers."""
        if not self.has_distortion:
            return None
        i = max(0, min(int(frame), self.num_frames - 1))
        return self.lens.k(float(self.K[i][0, 0]), self.width, self.height)

    @property
    def dist(self) -> np.ndarray:
        """Per-frame ``[T, 2]`` (k1, k2); zeros for a pinhole track."""
        if not self.has_distortion:
            return np.zeros((self.num_frames, 2))
        return np.array([self.lens.k(float(k[0, 0]), self.width, self.height) for k in self.K])

    def at(self, frame: int) -> tuple[CameraIntrinsics, CameraPose]:
        i = max(0, min(int(frame), self.num_frames - 1))
        K = self.K[i]
        k1, k2 = self.distortion(i) or (0.0, 0.0)
        intr = CameraIntrinsics(
            fx=float(K[0, 0]), fy=float(K[1, 1]), cx=float(K[0, 2]), cy=float(K[1, 2]),
            width=int(self.width), height=int(self.height), k1=float(k1), k2=float(k2),
        )
        return intr, CameraPose(R=self.R[i].astype(np.float64), t=self.t[i].astype(np.float64))


def write_camera_track(path: Path | str, tracks: dict[str, CameraTrack], *, fps: float) -> Path:
    """Write all cameras to a single cameras.npz."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    arrays: dict[str, np.ndarray] = {
        "cams": np.array(list(tracks.keys())),
        "fps": np.array(float(fps)),
    }
    for cam, tr in tracks.items():
        arrays[f"{cam}_K"] = tr.K.astype(np.float64)
        arrays[f"{cam}_R"] = tr.R.astype(np.float64)
        arrays[f"{cam}_t"] = tr.t.astype(np.float64)
        arrays[f"{cam}_conf"] = tr.conf.astype(np.float64)
        arrays[f"{cam}_wh"] = np.array([tr.width, tr.height], dtype=np.int64)
        if tr.has_distortion:            # a pinhole track writes the same archive as before
            arrays[f"{cam}_lens"] = tr.lens.to_array()
    np.savez(path, **arrays)
    return path


def write_lens_json(path: Path | str, lenses: dict[str, LensModel]) -> Path:
    """Write the clip's lenses (``{cam: LensModel}``) to ``lens.json`` (``path`` is the
    file or the play directory). :func:`load_camera_track` applies them to any cameras.npz
    in that directory whose camera carries no lens of its own."""
    path = Path(path)
    if path.is_dir():
        path = path / LENS_JSON
    # Atomic (temp file + rename): a crash part-way must not leave a truncated lens.json that
    # every later reader of cameras.npz would trip on.
    atomic_write_bytes(path, json.dumps({cam: lm.to_dict() for cam, lm in lenses.items()}, indent=2).encode())
    return path


def read_lens_json(path: Path | str) -> dict[str, LensModel]:
    """``{cam: LensModel}`` from a lens.json (file or play directory); {} if absent."""
    path = Path(path)
    if path.is_dir():
        path = path / LENS_JSON
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text())
        return {str(cam): LensModel.from_dict(d) for cam, d in raw.items()}
    except (ValueError, KeyError, TypeError) as e:
        raise SetupError(f"{path}: unreadable lens file ({e}). Rerun scripts/08e_refine_cameras.py "
                         "--lens, or delete it to go back to pinhole cameras.") from e


def load_camera_track(path: Path | str) -> dict[str, CameraTrack]:
    """Load ``{cam: CameraTrack}`` from a cameras.npz. Raises SetupError if missing."""
    path = Path(path)
    if not path.exists():
        raise SetupError(
            f"cameras.npz not found at {path}. Calibrate keyframes "
            "(scripts/02_calibrate_cameras.py --play-dir <dir> --annotate) then run "
            "scripts/02b_track_calibration.py --play-dir <dir>. See SETUP.md §3."
        )
    d = np.load(path, allow_pickle=False)
    cams = [str(c) for c in d["cams"]]
    sidecar = read_lens_json(path.parent)
    out: dict[str, CameraTrack] = {}
    for cam in cams:
        wh = d[f"{cam}_wh"]
        lens = LensModel.from_array(d[f"{cam}_lens"]) if f"{cam}_lens" in d.files else None
        side = sidecar.get(cam)
        if lens is not None and side is not None and not np.allclose(lens.to_array(), side.to_array()):
            raise SetupError(
                f"{path}: camera {cam!r} has a lens in cameras.npz and a different one in "
                f"{path.parent / LENS_JSON}. Rerun scripts/08e_refine_cameras.py --lens, or delete "
                f"{LENS_JSON} to keep the npz's.")
        if lens is None and side is not None:
            lens = side
            _LOG.info("%s: camera %s takes its lens from %s (lam1 %.4f)", path.name, cam, LENS_JSON,
                      side.lam1)
        out[cam] = CameraTrack(
            K=d[f"{cam}_K"], R=d[f"{cam}_R"], t=d[f"{cam}_t"], conf=d[f"{cam}_conf"],
            width=int(wh[0]), height=int(wh[1]), lens=lens,
        )
    if not out:
        raise SetupError(f"{path}: no cameras found.")
    return out


def constant_track(intr: CameraIntrinsics, pose: CameraPose, num_frames: int,
                   lens: LensModel | None = None) -> CameraTrack:
    """A CameraTrack with one pose repeated — the single-pose shim for testing
    and for static-camera footage."""
    K = np.repeat(intr.K()[None], num_frames, axis=0)
    R = np.repeat(np.asarray(pose.R, float)[None], num_frames, axis=0)
    t = np.repeat(np.asarray(pose.t, float).reshape(1, 3), num_frames, axis=0)
    return CameraTrack(K=K, R=R, t=t, conf=np.ones(num_frames),
                       width=intr.width, height=intr.height, lens=lens)
