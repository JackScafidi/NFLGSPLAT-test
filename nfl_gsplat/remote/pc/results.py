"""What may be public: the footage-free render, whole-play measures, a status page."""
from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

from .store import AgentError

_PCT = ("p50", "p90", "p99")
# 07l's whole-play numbers. Nothing else in its report is published.
MEASURES = {
    "ids_drawn": None, "body_frames": None,
    "hops": ("full", "live"),
    "steps": tuple(f"{w}_{k}" for w in ("full", "live") for k in ("over_step", "over_hard", "handover")),
    "root_jitter": {"full": _PCT, "live": _PCT},
    "census": ("live", "full"),
    "skating": ("n", "ratio_p50", "planted"),
    "joint_limits": ("n", "hyperextended", "off_axis"),
    "joints": {"ids": None, "jitter": _PCT, "speed": _PCT},
}

# ffmpeg as scripts/pipeline_play.sh finds and calls it, without metadata.
ENCODE = ("import subprocess, sys, imageio_ffmpeg; "
          "sys.exit(subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error', '-i', sys.argv[1], "
          "'-vf', 'scale=1280:720', '-c:v', 'libx264', '-crf', '20', '-preset', 'medium', '-pix_fmt', 'yuv420p', "
          "'-an', '-map_metadata', '-1', sys.argv[2]]).returncode)")

_PATHS = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/](?!/)|\\\\|/(home|Users|mnt|root|tmp|var)/|[^\s@]+@[^\s@]+\.[^\s@]+")


class Unsafe(AgentError):
    """Something that may not be published."""


# --- the render ---

def render_command(python: str, run: Path, options: dict) -> list[str]:
    """The script's own hi-fi call, on the drawn field and from an empty start."""
    return [python, "scripts/05k_render_hifi.py", "--play-dir", str(run), "--out-dir", str(run / "render_public"),
            "--appearance", str(run / "no_appearance"), "--uniforms", "--numbers", "--helmets", "--follow",
            "--eye-offset", "2", "-26", "10", "--fov", "50", "--no-resume",
            *(["--gait"] if options.get("GAIT", "1") != "0" else [])]


def check_render(argv: list[str], log: str) -> None:
    """Stop unless the command and what it printed show that no footage was drawn."""
    if any(a.startswith(("--field-texture", "--view-camera")) for a in argv):
        raise Unsafe("the public render was given footage.")
    for flag in ("--uniforms", "--no-resume", "--appearance"):
        if flag not in argv:
            raise Unsafe(f"the public render ran without {flag}.")
    if Path(argv[argv.index("--appearance") + 1]).exists():
        raise Unsafe("the public render's appearance folder exists, so colours fitted from footage could be in it.")
    if "field from footage" in log:
        raise Unsafe("the public render drew the footage's field.")


# --- the measures ---

def _number(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return ...
    return v if math.isfinite(v) else None


def _keep(value, shape):
    if shape is None:
        return _number(value)
    if not isinstance(value, dict):
        return ...
    shape = shape if isinstance(shape, dict) else dict.fromkeys(shape)
    got = {k: _keep(value[k], s) for k, s in shape.items() if k in value}
    return {k: v for k, v in got.items() if v is not ...}


def public_measures(report: dict | None) -> dict:
    return _keep(report, MEASURES) if isinstance(report, dict) else {"missing": True}


# --- the status page ---

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def status_page(job: dict) -> str:
    """What anyone may know of a job: no file names, no error text, no paths."""
    rows = {"job": job["id"], "play": job["play"]["name"], "state": job["state"], "stage": job.get("stage"),
            "stages done": len(job.get("stages") or []), "started": job.get("started"), "ended": job.get("ended"),
            "base": job.get("base"), "edited files": len(job.get("changed") or []), "resumes": job.get("resumes"),
            "failed after": job.get("failed_after"), "checks": job.get("checks"), "video": job.get("video"),
            **{f"{name} sha256": h for name, h in (job.get("hashes") or {}).items()}}
    lines = "".join(f"- {k}: {v}\n" for k, v in rows.items() if v is not None)
    return f"# Remote run {job['id']}\n\n{lines}"


def parse_status(text: str) -> dict:
    return dict(re.findall(r"^- ([^:\n]+): (.*)$", text, re.M))


def check_text(text: str) -> None:
    m = _PATHS.search(text)
    if m:
        raise Unsafe(f"the text to publish holds a machine path or an email ({m.group(0)!r}).")
