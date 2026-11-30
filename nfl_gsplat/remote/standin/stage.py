"""One stage of the disconnect gate's stand-in job.

    stage.py <fake|gpu> <seconds> <run folder> <stage>

Each stage does a fixed amount of work, spread over the seconds, on what the
stage before left. The same start always gives the same result.
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

STEPS = 20
kind, seconds, run, stage = sys.argv[1], float(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
state = run / "state.json"
before = json.loads(state.read_text()) if state.exists() else {}
done = ["one", "two", "three", "hifi"].index(stage)
start = before.get(str(done - 1)) if done else None


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    os.replace(tmp, path)


def wait(step):
    print(f"{stage} {step + 1}/{STEPS}", flush=True)
    time.sleep(seconds / STEPS)


if kind == "fake":
    value = start or "stand-in"
    for step in range(STEPS):
        for _ in range(1000):
            value = hashlib.sha256(value.encode()).hexdigest()
        wait(step)
else:
    import torch
    if not torch.cuda.is_available():
        sys.exit("the GPU stand-in needs CUDA, and this Python sees none")
    print(torch.cuda.get_device_name(0), flush=True)
    g = torch.Generator(device="cuda").manual_seed(7)
    a = torch.randn(3000, 3000, device="cuda", generator=g) / 100
    x = torch.full((3000, 64), float(start or 1.0), device="cuda")
    for step in range(STEPS):
        for _ in range(50):
            x = torch.tanh(a @ x) + 0.1
        torch.cuda.synchronize()
        wait(step)
    value = float(x.double().abs().mean())

write(state, {**before, str(done): value})
if stage == "hifi":
    (run / "render_hifi").mkdir(exist_ok=True)
    (run / "render_hifi" / "play.mp4").write_text("stand-in")
    write(run / "result.json", {"kind": kind, "value": value})
