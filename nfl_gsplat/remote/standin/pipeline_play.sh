#!/bin/bash
# The disconnect gate's stand-in for scripts/pipeline_play.sh (nfl_gsplat/remote/gate.py).
# Same arguments, markers and exit code; no footage.
P="$1"; mkdir -p "$P"
KIND="$(cat kind.txt)"; SECONDS_EACH="$(cat seconds.txt)"
for s in one two three hifi; do
  [ -f "$P/.done_$s" ] && continue
  echo "=== $(date +%H:%M:%S) stage $s"
  "$NFLG_PY_SMPLX" stage.py "$KIND" "$SECONDS_EACH" "$P" "$s" || { echo "FAILED at $s"; exit 1; }
  date +%s > "$P/.done_$s"
done
echo "PLAY DONE"
