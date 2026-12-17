"""Stage outputs are written atomically (utils.io), so a crash never truncates an input.

The pipeline rewrites its own inputs in place (tracks.parquet by about eight
stages, cameras.npz by four, identity_resolved.pkl by many) and runs on a PC
that is switched off from time to time. A plain ``pickle.dump(x, open(p, "wb"))``
truncates ``p`` first, so a power cut mid-write leaves the next stage nothing
to read and the resume logic cannot tell. This test keeps new direct writes
out of the package and the stage scripts.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

DIRECT = re.compile(r"pickle\.dump\(|\.to_parquet\(|np\.savez(_compressed)?\(")

# Writers allowed to stay direct, each with its reason.
ALLOWED = {
    "nfl_gsplat/utils/io.py": "the atomic writers themselves",
    "scripts/05c_pose_play.py": "its checkpoint is sharded and atomic on its own",
    "nfl_gsplat/play_data/io.py": "play_data.write commits its whole file set all or nothing on its own",
    "scripts/03d_resolve_identity.py": "retired single-clip bring-up stage, not in pipeline_play.sh",
}


def _sources():
    for folder in ("nfl_gsplat", "scripts"):
        for p in sorted((REPO / folder).rglob("*.py")):
            yield p.relative_to(REPO).as_posix(), p.read_text(encoding="utf-8")


def test_no_direct_writes_outside_the_atomic_helpers():
    found = []
    for rel, text in _sources():
        if rel in ALLOWED:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            code = line.split("#", 1)[0]
            if DIRECT.search(code):
                found.append(f"{rel}:{n}: {line.strip()}")
    assert not found, ("write through nfl_gsplat.utils.io (atomic_pickle, atomic_parquet, atomic_npz):\n"
                       + "\n".join(found))


def test_every_allowance_still_exists():
    for rel in ALLOWED:
        assert (REPO / rel).exists(), f"{rel} is gone; drop it from ALLOWED"
