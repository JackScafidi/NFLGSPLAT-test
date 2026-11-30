"""The disconnect gate's stand-in for scripts/05k_render_hifi.py: one second of plain green."""
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg

out = Path(sys.argv[sys.argv.index("--out-dir") + 1])
out.mkdir(parents=True, exist_ok=True)
subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                "color=c=green:s=320x180:d=1", "-pix_fmt", "yuv420p", str(out / "play.mp4")], check=True)
print("timeline: stand-in")
