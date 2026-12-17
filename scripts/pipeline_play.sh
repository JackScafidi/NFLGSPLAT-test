#!/bin/bash
# One All-22 play, end to end, RESUMABLE. Every stage leaves a marker in the
# play-dir (.done_<stage>) and is skipped when the marker exists; --fresh
# wipes the markers and the stage outputs first. The machine this runs on
# is switched off from time to time, so a run that dies mid-stage costs
# that stage only: re-run the same command and it continues.
#
#   bash scripts/pipeline_play.sh <play-dir> <sideline.mp4> <endzone.mp4> <los-yards> [--fresh] [--from-paint]
#
# Stages (play-dir relative):
#   paint     scripts/08 (full paint solve of the sideline + endzone)  -> recon.npz     [--from-paint only]
#   export    scripts/08b                                             -> cameras.npz, tracks.parquet
#   refine    scripts/08e (every frame's camera to the paint)     -> cameras.npz
#   shift     scripts/08d --no-rows --apply                           -> cameras.npz in the field frame
#   endzone   scripts/08 --sideline-from (mirror check)               -> recon_abs.npz, then 08b again
#   check     scripts/08d --los-yards (prints rulers, LOS)            -> field_offset.json
#   endzone_paint scripts/08l (the endzone camera on ITS paint: yard lines, hash columns, mount solved) -> cameras.npz
#             (the from-players camera sat 40-85 px off the paint on play 1; original kept as cameras_endzone_players.npz)
#   smooth    scripts/08zb --apply (each camera's path as one smooth pan/tilt/zoom on one tripod centre)
#             -> cameras.npz (original kept as cameras_before_smooth.npz)  [SMOOTH_CAMERAS=1 only; a measured
#             refusal leaves the cameras as solved and the chain goes on; not yet measured on a play]
#   link      scripts/08b --cameras --pairing track --pair-gap 0       -> tracks.parquet (camera tracks keep ids)
#   split     scripts/08k per-camera tracks cut where the kit changes for good -> tracks.parquet (+ _unsplit kept)
#   identity  scripts/08c OCR -> 08i pairing by number/kit -> 08c --from-cache  -> tracks_identity.parquet, identity_resolved.pkl
#             (before the pose stages: pairing changes the ids and the pose caches are keyed by id)
#   pose_s    scripts/05c sideline (resumes per frame)                -> poses_sideline.json
#   pose_e    scripts/05c endzone --match-frames                      -> poses_endzone.json
#   keypoints scripts/05m (YOLOv8-pose per tracked person, both views)  -> keypoints_2d.parquet
#   offset    scripts/05o (the endzone clip's frame offset from the players who MOVE) -> clip_offset.json
#             (play 1: -15 frames where +3 had been assumed; a runner is 2 m from himself in 15 frames)
#   joint     scripts/08zc --apply (both cameras' smooth paths and the sub-frame offset solved together from the
#             same players' feet in both views) -> cameras.npz (original kept as cameras_before_joint.npz),
#             clip_offset.json  [JOINT_CAMERAS=1 only; a measured refusal leaves both as they were and the chain
#             goes on; not yet measured on a play]
#   repair    08i --lag <offset> re-pairs the camera tracks, 08m carries the keypoints and pose caches to the
#             new ids by their boxes, 08c --from-cache names them            -> tracks.parquet, identity_resolved.pkl
#   twins     scripts/08o (two tracker ids on one body folded into one, by their ankle rays)
#             then 08c --from-cache again                                -> tracks.parquet
#   roles     scripts/08n (the pre-snap formation gives each unnamed id its position group's
#             roster height and weight)                                 -> identity_resolved.pkl
#   tri       scripts/05n (joints triangulated with both cameras)       -> poses_tri.json
#   fuse      scripts/05e (monocular joints fused) -- OPT-IN, FUSE=1; 2.6-3.4x worse than tri
#   refit     scripts/05f                                             -> poses_refit.json
#   refit_mono scripts/05p one-view bodies refit to the sideline keypoints -> poses_refit.json (+ _fused.json kept)
#   refit_ez  scripts/05r bodies only the endzone sees, refit to its keypoints (snap to the play's end, after
#             play_end; REFIT_EZ=0 skips)                                   -> poses_refit.json
#   field     scripts/05l footage warped onto the ground plane        -> <play-dir>/field_texture.npz (+PNG in diag)
#   teams     scripts/08f team per id from torso colour (bimodal only) -> <play-dir>/team_by_colour.json
#   play_end  scripts/08x when the play is dead (the carrier stops)   -> <play-dir>/play_end.json
#   measure   scripts/07l plausibility rulers on the timeline 05k draws -> $DIAG/<play>_latest_plausibility.json
#             (steps, root + joint jitter, census; CPU, ~3 min; re-run every time, never marked done)
#   hifi      scripts/05k 1080p GPU render on the footage field        -> <play-dir>/render_hifi/
#   render    scripts/05d world mode, footage colours -- OPT-IN, RENDER_ABS=1 (11 min of GPU
#             per run for a render nobody looks at; the hi-fi render is the deliverable)
#
# Environments: nflgsplat for calibration/identity, smplx312 for pose/fuse/refit/render
# (pickles written under numpy 2 do not load under numpy 1 -- keep it that way).
set -u
# KICKING=1 for a kickoff, punt or field goal: kickers, punters and long snappers
# may be named (08c vetoes them on scrimmage downs; play 1 named the kicker twice).
KICK_FLAG=""; [ "${KICKING:-0}" = "1" ] && KICK_FLAG="--kicking-play"
# The two-camera players are fitted to BOTH cameras' keypoints at ENDZONE_WEIGHT
# now that the endzone camera is on its paint (08l) and the clip offset measured
# (05o). Default 0.3 (was 1.0): measured 2026-09-16 with the hard hinge bounds on
# play 1's eight worst ids, at the TIMELINE's placement in both cameras -- one-view
# + bounds laid the legs along the sideline ray (endzone lower joints 52 px);
# two-view at 0.3 gave joint jitter p90 0.34 -> 0.20, sideline limbs 16.7 -> 9.5 px,
# endzone 16.4/32.1 -> 20.0/28.7 (07l v45 -> v47 on the whole play: joints p90
# 0.102 -> 0.090, p99 0.69 -> 0.44, root and census not worse). ONE_VIEW=1 fits
# every body to the sideline alone (the v25 mode, right while the endzone camera
# was 40-85 px off its paint; wrong now).
EZW="${ENDZONE_WEIGHT:-0.3}"
if [ "${ONE_VIEW:-0}" = "1" ] || [ "$EZW" = "0" ]; then ONE_VIEW_FLAG="--one-view-only"; else ONE_VIEW_FLAG="--two-view --endzone-weight $EZW"; fi
# A stage is a python run piped through grep for the log; without pipefail
# the grep decided the stage's fate and a traceback that contained the
# word "shift" passed the shift stage (play 2, 2026-09-03).
set -o pipefail
# The repo is wherever this script sits (pwd -W: a C:/ path the Windows
# interpreters understand, under Git Bash). The machine's settings -- the two
# environments' interpreters and the diagnostics folder -- come from
# nfl_gsplat/settings.py: environment variables, then local.yaml, then
# defaults. A relative play-dir is taken from the repo root, as before.
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && { pwd -W 2>/dev/null || pwd; })"
cd "$REPO" || exit 1
export PYTHONIOENCODING=utf-8 PYTHONPATH="$REPO"
BOOT="${NFLG_PY_NFLGSPLAT:-${NFLG_PYTHON:-python}}"   # any interpreter with PyYAML reads the settings
SETTINGS="$("$BOOT" -m nfl_gsplat.settings --shell)" || {
  echo "cannot read the machine settings with '$BOOT' (nfl_gsplat/settings.py; set NFLG_PYTHON to an interpreter with PyYAML)"; exit 1; }
eval "$SETTINGS"
PYN="${NFLG_PY_NFLGSPLAT:-}"; PYS="${NFLG_PY_SMPLX:-}"
[ -n "$PYN" ] && [ -f "$PYN" ] || { echo "python_nflgsplat is not set or does not exist ('$PYN'): set it in local.yaml (copy local.example.yaml) or NFLG_PY_NFLGSPLAT"; exit 1; }
[ -n "$PYS" ] && [ -f "$PYS" ] || { echo "python_smplx is not set or does not exist ('$PYS'): set it in local.yaml (copy local.example.yaml) or NFLG_PY_SMPLX"; exit 1; }
DIAG="$NFLG_DIAG_DIR"; mkdir -p "$DIAG"

P="$1"; SIDE="$2"; END="$3"; LOS="$4"; shift 4
PLAY="$(basename "$P")"
# The play's facts. No defaults: until 2026-12 they defaulted to play 1's (KC, BAL,
# week 1, season 2024, KC on offence), so a second game ran on the wrong rosters and
# printed nothing to say so. configs/plays/<play>.yaml sets them for a remote run, and a
# play-dir's meta.yaml (docs/Decisions/0030) can hold them: loaded first, then checked below.
# A variable set in the environment AND given by meta.yaml must agree (no silent precedence).
from_meta() {   # from_meta VAR VALUE-FROM-META KEY: fill VAR from meta.yaml, or fail when the two disagree
  local var="$1" val="$2" key="$3" cur="${!1:-}"
  [ -n "$val" ] || return 0
  if [ -n "$cur" ] && [ "$cur" != "$val" ]; then
    echo "$var is '$cur' in the environment but $key is '$val' in $P/meta.yaml. Make them agree: unset $var, or fix $key in $P/meta.yaml."
    exit 1
  fi
  printf -v "$var" '%s' "$val"
}
if [ -f "$P/meta.yaml" ]; then
  META_SHELL="$("$PYN" -m nfl_gsplat.utils.meta --shell "$P")" || { echo "$META_SHELL"; exit 1; }
  eval "$META_SHELL"
  from_meta RED "${NFLG_COLOURED_KIT:-}" coloured_kit
  from_meta WHITE "${NFLG_WHITE_KIT:-}" "the other team than coloured_kit"
  from_meta OFFENCE "${NFLG_OFFENCE:-}" offence
  from_meta SEASON "${NFLG_SEASON:-}" season
  from_meta WEEK "${NFLG_WEEK:-}" week
fi
RED="${RED:-}"; WHITE="${WHITE:-}"               # the saturated and the white kit's team codes (08c, 08f, 08t, 08u, render.uniform)
OFFENCE="${OFFENCE:-}"                           # the team with the ball: its formation gives the roles (08n)
SEASON="${SEASON:-}"; WEEK="${WEEK:-}"           # the game's season and week: 08c reads that week's roster
missing=""
for v in RED WHITE OFFENCE SEASON WEEK; do [ -n "${!v}" ] || missing="$missing $v"; done
if [ -n "$missing" ]; then
  echo "the play's options are not set:$missing. Set them in $P/meta.yaml (coloured_kit, offence, season, week), in the environment, or in configs/plays/<play>.yaml"
  echo "under options:, e.g. RED=KC WHITE=BAL OFFENCE=KC SEASON=2024 WEEK=1 for BAL at KC, 2024 week 1."
  exit 1
fi
[ "$OFFENCE" = "$RED" ] || [ "$OFFENCE" = "$WHITE" ] || { echo "OFFENCE=$OFFENCE is neither RED=$RED nor WHITE=$WHITE"; exit 1; }
case "$SEASON$WEEK" in *[!0-9]*) echo "SEASON=$SEASON and WEEK=$WEEK must be numbers"; exit 1;; esac
SEED_FROM="${SEED_FROM:-}"                       # a solved play-dir of the same game: its sideline mount seeds 08
GRID_PX="${GRID_PX:-}"                           # widen 08's grid judge for ONE play (px); printed with the verdict
FRESH=0; FROM_PAINT=0
for a in "$@"; do
  case "$a" in --fresh) FRESH=1;; --from-paint) FROM_PAINT=1;; esac
done
ROOT="$(dirname "$P")"
NAME="$(basename "$P")"
mkdir -p "$P"

log()  { echo; echo "=== $(date +%H:%M:%S) [$NAME] $1"; }
done_() { [ -f "$P/.done_$1" ]; }
mark() { date +%s > "$P/.done_$1"; }
fail() {
  echo "FAILED at $1 -- re-run the same command to resume"
  [ -f "$P/logs/$CUR.log" ] && echo "the stage's whole output: $P/logs/$CUR.log"
  exit 1
}

# Every marked stage, in the order this script runs them. A stage's output is an
# input of every stage after it (they share tracks.parquet, cameras.npz, the
# identity and the pose caches), so a stage that runs again makes every LATER
# marker stale. Each stage clears them as it starts (begin), before it changes
# anything: a run that dies inside the stage leaves no later stage looking done.
# Until 2026-12 each stage cleared a hand-kept subset (link left split, repair,
# twins, pair, switches, roles, refit_mono, teams, play_end and hifi marked done
# after rewriting the tracks under them). A new stage goes into this list.
STAGES=(paint export refine shift endzone check endzone_paint smooth link split field
        identity pose_s pose_e keypoints offset joint repair twins pair switches roles tri fuse refit
        refit_mono teams play_end refit_ez hifi render)
invalidate_after() {
  local s seen=0 cleared=""
  for s in "${STAGES[@]}"; do
    if [ "$seen" = 1 ] && [ -f "$P/.done_$s" ]; then rm -f "$P/.done_$s"; cleared="$cleared $s"; fi
    [ "$s" = "$1" ] && seen=1
  done
  [ -n "$cleared" ] && log "$1 runs again, so these later stages will too:$cleared"
  return 0
}
# Every stage's whole output -- warnings, tracebacks, the lines the console filters
# drop -- is appended to logs/<stage>.log in the play-dir (keep). The console still
# shows the filtered lines, and a stage still fails on its exit code or a filter
# that finds nothing, as before; the log is what to read when it does.
CUR=setup
begin() {
  CUR="$1"; mkdir -p "$P/logs"
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') $2" >> "$P/logs/$1.log"
  log "$2"; invalidate_after "$1"
}
keep() { tee -a "$P/logs/$CUR.log"; }

if [ "$FRESH" = 1 ]; then
  log "fresh: wiping markers and stage outputs"
  rm -f "$P"/.done_* "$P/poses_sideline.json" "$P/poses_endzone.json" "$P/poses_fused.json" \
        "$P/poses_refit.json" "$P/poses_refit_fused.json" "$P/identity_resolved.pkl" "$P/identity_unnamed.pkl" "$P/identity_fused.pkl" \
        "$P/tracks_identity.parquet" "$P/tracks_unsplit.parquet" "$P/cameras_relative.npz" "$P/field_offset.json" \
        "$P/clip_offset.json" "$P/keypoints_2d.parquet" "$P/cameras_before_smooth.npz" "$P/cameras_before_joint.npz"
  rm -rf "$P/poses_sideline.json.shards" "$P/poses_endzone.json.shards"   # 05c's unfinished batches
  # 05k keeps any frame already on disk, so old frames would come out as the new render
  rm -f "$P"/render_hifi/*.png
  # fine-tuned keypoints carry the old track ids, and no stage here remakes them: set aside, not deleted
  if [ -f "$P/keypoints_2d_ft2.parquet" ]; then
    mv -f "$P/keypoints_2d_ft2.parquet" "$P/keypoints_2d_ft2.parquet.prefresh"
    log "keypoints_2d_ft2.parquet moved to .prefresh: it is keyed by the old ids"
  fi
fi

# A marker older than an EARLIER stage's marker was written before that stage last
# ran, so its stage read inputs that have since changed: it and everything after it
# run again. (Markers written by an older version of this script, or a stage re-run
# by hand after deleting its marker.) Ties within a second count as in order; an
# empty marker (touch, to skip a stage by hand) is left alone.
prev=0; prev_stage=""
for s in "${STAGES[@]}"; do
  [ -f "$P/.done_$s" ] || continue
  t="$(head -c 20 "$P/.done_$s" | tr -dc 0-9)"
  [ -n "$t" ] || continue        # a marker made with touch carries no time: not judged
  if [ "$t" -lt "$prev" ]; then
    log "the $s marker predates $prev_stage's: $s and every later stage are stale"
    rm -f "$P/.done_$s"; invalidate_after "$s"; break
  fi
  prev="$t"; prev_stage="$s"
done

if [ "$FROM_PAINT" = 1 ] && ! done_ paint; then
  begin paint "paint solve (08)"
  "$PYN" scripts/08_reconstruct_all22.py --root "$ROOT" --sideline "$SIDE" --endzone "$END" --no-mirror-check ${SEED_FROM:+--seed-from "$SEED_FROM"} ${GRID_PX:+--max-grid-px "$GRID_PX"} \
     --out "$P/recon.npz" 2>&1 | keep | grep -v "Warning\|warn" | grep -E "candidate|rulers|pass the|gap  |reconciled  |player height|Error|Exit|refus" || fail paint
  rm -f "$P/cameras_before_smooth.npz" "$P/cameras_before_joint.npz"   # a backup of cameras the new solve replaces
  mark paint
fi

if ! done_ export; then
  begin export "export (08b)"
  # The play's own solve. It used to fall back to the diagnostics folder's
  # all22_reconstruction.npz, which is whichever play 08 solved last (play 1's).
  RECON="$P/recon.npz"
  [ -f "$RECON" ] || { echo "no $RECON: run with --from-paint to solve this play"; fail export; }
  "$PYN" scripts/08b_export_play_dir.py --recon "$RECON" --root "$ROOT" --sideline "$SIDE" --endzone "$END" --out "$P" \
     2>&1 | keep | grep -v "Warning\|warn" | grep -E "cameras:|linked|tracks.parquet" || fail export
  # Every later stage reads the clips from the play-dir (05l, 08e, 05c,
  # 05m ...); plays 1 and 2 got theirs by hand on 2026-09-02 and play 4 stopped
  # at refine reading an absent file (grid NaN on every frame, 2026-09-05).
  [ -f "$P/sideline.mp4" ] || cp "$ROOT/$SIDE" "$P/sideline.mp4"
  [ -f "$P/endzone.mp4" ] || cp "$ROOT/$END" "$P/endzone.mp4"
  mark export
fi

if ! done_ refine; then
  begin refine "refine every frame's camera to the paint (08e)"
  out="$("$PYN" scripts/08e_refine_cameras.py --play-dir "$P" 2>&1 | keep | grep -v "Warning\|warn")"
  echo "$out" | grep -E "grid|rewritten|Error"
  if echo "$out" | grep -q "median grid nan"; then
    log "refine: the grid instrument read NaN on every sampled frame (no segments) -- cameras kept as solved"
  elif ! echo "$out" | grep -q "rewritten"; then
    echo "$out" | grep -q "did not lower" && log "refine: not better than the solve; cameras kept as solved" || fail refine
  fi
  mark refine
fi

if ! done_ shift; then
  begin shift "shift (08d --no-rows --apply)"
  "$PYN" scripts/08d_field_offset.py --play-dir "$P" --no-rows --apply --los-yards "$LOS" \
     2>&1 | keep | grep -v "Warning\|warn" | grep -E "shift|scrimmage|rewritten" || fail shift
  mark shift
fi

if ! done_ endzone; then
  begin endzone "endzone re-solve in the field frame with the mirror check (08 --sideline-from), then export again"
  "$PYN" scripts/08_reconstruct_all22.py --sideline-from "$P" --root "$ROOT" --sideline "$SIDE" --endzone "$END" ${GRID_PX:+--max-grid-px "$GRID_PX"} \
     --out "$P/recon_abs.npz" 2>&1 | keep | grep -v "Warning\|warn" | grep -E "mount side|mirror|gap  |reconciled  |player height|Error|Exit" || fail endzone
  "$PYN" scripts/08b_export_play_dir.py --recon "$P/recon_abs.npz" --root "$ROOT" --sideline "$SIDE" --endzone "$END" --out "$P" \
     2>&1 | keep | grep -v "Warning\|warn" | grep -E "cameras:|linked|tracks.parquet" || fail endzone-export
  # the pose caches are keyed by the track ids this export just replaced
  rm -f "$P/poses_sideline.json" "$P/poses_endzone.json"
  rm -rf "$P/poses_sideline.json.shards" "$P/poses_endzone.json.shards"   # 05c's unfinished batches
  # cameras.npz is new: the backup of the old cameras (the smooth and joint markers went with begin) is stale
  rm -f "$P/cameras_before_smooth.npz" "$P/cameras_before_joint.npz"
  mark endzone
fi

if ! done_ check; then
  begin check "rulers + line of scrimmage (08d)"
  out="$("$PYN" scripts/08d_field_offset.py --play-dir "$P" --los-yards "$LOS" 2>&1 | keep)" || { echo "$out" | tail -3; fail check; }
  echo "$out" | grep -E "by ruler|agree|DISAGREE|shift|scrimmage"
  echo "$out" | grep -q "MISMATCH" && fail "check: the formation is not at the play description's line of scrimmage"
  if echo "$out" | grep -q "DISAGREE"; then
    # Two of three: the hash ruler is fooled by the midfield logo's white paint
    # (play 4, KC 49: hashes 1.82, numerals 0.99, LOS 48 vs 49, and the footage
    # field through the camera landed every numeral on the drawn one). A
    # disagreement passes only when the numeral ruler reads within 5 % of
    # unity AND the line of scrimmage matched; otherwise it stops the play.
    numerals="$(echo "$out" | grep -oE "numerals [0-9.]+" | tail -1 | awk '{print $2}')"
    los_ok="$(echo "$out" | grep -c "line of scrimmage.*(ok)")"
    if [ -n "$numerals" ] && [ "$los_ok" -ge 1 ] && awk -v n="$numerals" 'BEGIN{exit !(n>=0.95 && n<=1.05)}'; then
      log "check: rulers DISAGREE but numerals $numerals and the line of scrimmage agree -- passing on two of three (hash ruler suspect: logo or ticks)"
    else
      fail "check: the hash and numeral rulers disagree on this calibration and no second witness backs the numerals"
    fi
  fi
  mark check
fi

if ! done_ endzone_paint; then
  begin endzone_paint "the endzone camera on its own paint (08l): yard lines, hash columns, the mount solved; the players judge"
  # At this stage there are no keypoints yet, so 08l writes on the paint alone; the players'
  # verdict (ray miss, ankle height) prints once 05o/05n run. Play 1: paint 55 -> 2.3 px,
  # ray miss 0.213 -> 0.135 m, ankles +0.33 -> +0.05 m, mount (60,0,20) -> (88,1,21).
  "$PYN" scripts/08l_endzone_paint.py --play-dir "$P" --apply 2>&1 | keep | grep -v "Warning\|warn" | grep -E "mount centre|players|rewritten|paint alone|Error|Traceback" || fail endzone_paint
  mark endzone_paint
fi

if ! done_ smooth && [ "${SMOOTH_CAMERAS:-0}" = 1 ]; then
  # OPT-IN (SMOOTH_CAMERAS=1): every frame's camera is solved alone, so a still foot slides with
  # the per-frame noise. 08zb fits one smooth fixed-mount path per camera and writes it only if the
  # jitter drops and the median ground slide against the solved cameras stays under 3 px for both.
  begin smooth "smooth each camera's path on one tripod (08zb --apply; refuses unless the jitter drops)"
  out="$("$PYN" scripts/08zb_smooth_cameras.py --play-dir "$P" --apply 2>&1 | keep | grep -v "Warning\|warn" \
     | grep -E "^smooth|rewritten|REFUSED|Error|Traceback")"
  echo "$out"
  if echo "$out" | grep -q "^rewritten"; then
    # The cameras changed: every later stage reads them, and begin smooth has cleared their markers;
    # the poses are keyed by the old per-camera ids, as after the endzone stage.
    rm -f "$P/poses_sideline.json" "$P/poses_endzone.json"
    rm -rf "$P/poses_sideline.json.shards" "$P/poses_endzone.json.shards"   # 05c's unfinished batches
    log "smoothed cameras written; every later stage runs again"
  elif echo "$out" | grep -q "^REFUSED"; then
    log "smoothing REFUSED (not measured better); the cameras stay as solved"
  else
    fail smooth
  fi
  mark smooth
fi

if ! done_ link; then
  begin link "per-camera tracks with the per-frame cameras (08b --cameras --pairing track --pair-gap 0)"
  cp "$P/tracks.parquet" "$P/tracks_export.parquet"
  "$PYN" scripts/08b_export_play_dir.py --recon "$P/recon.npz" --cameras "$P/cameras.npz" --root "$P" \
     --sideline sideline.mp4 --endzone endzone.mp4 --out "$P" --pairing track --pair-gap 0 \
     2>&1 | keep | grep -v "Warning\|warn" | grep -E "kits|per-camera|linked|tracks.parquet|Error" || fail link
  mark link
fi

if ! done_ split; then
  begin split "per-camera tracks cut where the kit changes for good (08k; a track the linker handed to another player)"
  "$PYN" scripts/08k_split_by_kit.py --play-dir "$P" 2>&1 | keep | grep -v "Warning\|warn" | grep -E "kit split|wrote|kept|Error|Traceback" || fail split
  mark split
fi

if ! done_ field; then
  begin field "field texture from the footage (05l; LOOK at the PNG: paint must land on the drawn field)"
  "$PYN" scripts/05l_field_from_footage.py --play-dir "$P" --preview "$DIAG/${PLAY}_field_texture.png"      2>&1 | keep | grep -v "Warning\|warn\|nanmedian" | grep -E "field texture|footage turf|Error" || fail field
  mark field
fi

if ! done_ identity; then
  begin identity "identity (08c)"
  "$PYN" scripts/08c_identity_all22.py --play-dir "$P" --season "$SEASON" --week "$WEEK" --teams "$RED,$WHITE" --saturated "$RED" $KICK_FLAG 2>&1 | keep | grep -v "Warning\|warn" | grep -E "OCR:|kit split|Error" || fail identity
  # pair the camera tracks by appearance (number, kit) then position (08i), and name the paired ids
  "$PYN" scripts/08i_pair_by_appearance.py --play-dir "$P" 2>&1 | keep | grep -v "Warning\|warn" || fail identity
  cp "$P/tracks_identity.parquet" "$P/tracks.parquet"
  "$PYN" scripts/08c_identity_all22.py --play-dir "$P" --season "$SEASON" --week "$WEEK" --teams "$RED,$WHITE" --saturated "$RED" $KICK_FLAG --from-cache 2>&1 | keep | grep -v "Warning\|warn" | tail -6 || fail identity
  # --saturated: the coloured kit's team is RED by construction (rule D, the
  # kit decides the roster, 2026-09-05); the roster vote prints as a check.
  mark identity
fi

if ! done_ pose_s; then
  begin pose_s "pose sideline (05c, resumes per frame)"
  "$PYS" scripts/05c_pose_play.py --play-dir "$P" --cam sideline --out "$P/poses_sideline.json" \
     2>&1 | keep | grep -v Warning | tail -1 || fail pose_s
  mark pose_s
fi

if ! done_ pose_e; then
  begin pose_e "pose endzone (05c --match-frames)"
  "$PYS" scripts/05c_pose_play.py --play-dir "$P" --cam endzone --match-frames "$P/poses_sideline.json" \
     --out "$P/poses_endzone.json" 2>&1 | keep | grep -v Warning | tail -1 || fail pose_e
  mark pose_e
fi


if ! done_ keypoints; then
  begin keypoints "2-D keypoints per tracked person in both views (05m, YOLOv8-pose)"
  "$PYN" scripts/05m_keypoints_2d.py --play-dir "$P" 2>&1 | keep | grep -v "Warning\|warn" | grep -E "keypoints:|matched|Error" || fail keypoints
  mark keypoints
fi

if ! done_ offset; then
  begin offset "the endzone clip's frame offset from the players who move (05o)"
  "$PYN" scripts/05o_clip_offset.py --play-dir "$P" 2>&1 | keep | grep -v "Warning\|warn" | grep -E "clip offset|wrote|Error|Traceback" || fail offset
  mark offset
fi

if ! done_ joint && [ "${JOINT_CAMERAS:-0}" = 1 ]; then
  # OPT-IN (JOINT_CAMERAS=1): the endzone camera was solved with the clips paired at lag 0 and 05o measured
  # the offset through it. 08zc re-solves both cameras' smooth paths and the sub-frame offset together from
  # the same players' ankles in both views, and writes only if the transfer error drops, the offset's 95 %
  # interval is under half a frame and each camera's median ground slide stays under 3 px.
  begin joint "both cameras and the clip offset solved together (08zc --apply; refuses unless measured better)"
  out="$("$PYN" scripts/08zc_joint_cameras.py --play-dir "$P" --apply 2>&1 | keep | grep -v "Warning\|warn" \
     | grep -E "^joint|rewritten|REFUSED|Error|Traceback")"
  echo "$out"
  if echo "$out" | grep -q "^rewritten"; then
    # The cameras and the offset changed: every later stage reads one or the other (the re-pairing's lag,
    # triangulation, the refits, the renders); begin joint has cleared their markers. The field texture (05l, an earlier stage) keeps the old
    # cameras until it is re-run (delete .done_field).
    log "joint cameras and offset written; every later stage runs again"
  elif echo "$out" | grep -q "^REFUSED"; then
    log "joint solve REFUSED (not measured better); the cameras and the offset stay as they were"
  else
    fail joint
  fi
  mark joint
fi

if ! done_ repair; then
  # The identity stage paired the camera tracks at lag 0 (the offset was unknown); with it
  # known the pairing is redone and the per-id caches (keypoints, poses) follow their boxes
  # to the new ids -- no GPU stage reruns. 08m must run under numpy 1 (the caches are pickles).
  LAG="$("$PYN" -c "import sys; from nfl_gsplat.pose.clip_offset import load_clip_offset; print(load_clip_offset(sys.argv[1]))" "$P")" || fail repair
  begin repair "re-pair the camera tracks at lag $LAG (08i), carry the caches (08m), name the ids (08c --from-cache)"
  "$PYN" scripts/08i_pair_by_appearance.py --play-dir "$P" --tracks "$P/tracks_identity_unpaired.parquet" --lag "$LAG" 2>&1 | keep | grep -v "Warning\|warn" | tail -2 || fail repair
  "$PYS" scripts/08m_relabel_caches.py --play-dir "$P" --old "$P/tracks.parquet" --new "$P/tracks_identity.parquet" 2>&1 | keep | grep -v "Warning\|warn" || fail repair
  cp "$P/tracks_identity.parquet" "$P/tracks.parquet"
  "$PYN" scripts/08c_identity_all22.py --play-dir "$P" --season "$SEASON" --week "$WEEK" --teams "$RED,$WHITE" --saturated "$RED" $KICK_FLAG --from-cache 2>&1 | keep | grep -v "Warning\|warn" | tail -3 || fail repair
  mark repair
fi

if ! done_ twins; then
  # Two tracker ids on ONE body put two avatars on one man (play 1: the left tackle and the
  # quarterback). They are told apart from two men stacked along the sideline's line of sight by
  # their ankle rays on the turf, not by their boxes. The ids change, so 08c names them again.
  begin twins "fold the ids that hold one body (08o), name them again"
  "$PYS" scripts/08o_merge_twins.py --play-dir "$P" 2>&1 | keep | grep -v "Warning\|warn" || fail twins
  "$PYN" scripts/08c_identity_all22.py --play-dir "$P" --season "$SEASON" --week "$WEEK" --teams "$RED,$WHITE" --saturated "$RED" $KICK_FLAG --from-cache 2>&1 | keep | grep -v "Warning\|warn" | tail -2 || fail twins
  mark twins
fi

if ! done_ pair; then
  # The two cameras hold the same man under two global ids -- at play 1's snap the sideline has 21 ids
  # and the endzone 24 with only 12 shared, while the two POOLED see Kansas City in the right 11-12
  # places. 08r proposes joins from one global assignment on per-pair median ankle-ray miss (a per-frame
  # test cannot pick a partner: at ~100 m a neighbour misses almost as little as the right man), gates
  # each on the turf gap, and emits the interval its rays actually agree over; 08s relabels the other
  # camera's rows onto the sideline id INSIDE that interval only, never unioning the global ids.
  # Measured on play 1 (v36-v38): along-ray p90 0.21 -> 0.04 m with no player worse, endzone p99
  # 341 -> 60 px, census 2.95 -> 2.84. It must run BEFORE roles/tri/refit, which all read these tables.
  # v38's gains came FROM the re-pairings (sideline 7 <- endzone 89 at 0.08 m over 184 frames, 25 <- 33),
  # each of which gives up a sitting endzone track to a fresh unused id rather than deleting it. The gate
  # (beat the incumbent on both rulers, turf gap capped) and the interval trim are what make that safe, so
  # they are ON by default -- a pipeline that shipped without them could not reproduce the measured best
  # state. PAIR_ADDITIONS_ONLY=1 restricts to joins that evict nothing.
  if [ "${PAIR_ADDITIONS_ONLY:-0}" = "1" ]; then PAIR_PROPOSE=""; PAIR_APPLY=""
  else PAIR_PROPOSE="--allow-repairing"; PAIR_APPLY="--give-up-incumbent"; fi
  begin pair "join the ids the two cameras hold separately (08r propose, 08s apply inside their intervals)"
  "$PYN" scripts/08r_pair_by_rays.py --play-dir "$P" $PAIR_PROPOSE 2>&1 | keep \
     | grep -v "Warning\|warn" | grep -E "assignment|PROPOSE|survive|Error|Traceback" || fail pair
  if [ -s "$P/pair_proposal.json" ] && grep -q '"rejected": null' "$P/pair_proposal.json"; then
    "$PYN" scripts/08s_apply_pairs.py --play-dir "$P" $PAIR_APPLY 2>&1 | keep \
       | grep -v "Warning\|warn" | grep -E "proposals|moved|gives up|now has|Error|Traceback" || fail pair
    "$PYN" scripts/08c_identity_all22.py --play-dir "$P" --season "$SEASON" --week "$WEEK" --teams "$RED,$WHITE" --saturated "$RED" $KICK_FLAG --from-cache 2>&1 | keep | grep -v "Warning\|warn" | tail -2 || fail pair
  else
    log "pair: no proposal survived the gate; tables unchanged"
  fi
  mark pair
fi

if ! done_ switches; then
  # A global id that holds TWO men is what the viewer sees as a player teleporting (play 1 v38: a Baltimore
  # man in the Chiefs' O-line who snaps back to linebacker). Two shapes, neither visible to mispaired_ids,
  # which gates on a whole-track median: (08u) a pairing right for most of a track and wrong for a stretch
  # -- id 17 carried four sideline frames of a man 6.2 m from its endzone track; (08t) one camera's own track
  # switching men across a short gap -- id 82's sideline sat at x=-23.1 to frame 307 and resumed at 315 at
  # x=-28.9, which fill_gaps drew as a body crossing the field. Each moves the offending rows to a FRESH id
  # with a team from its own kit colour; nothing is deleted. Runs AFTER 08c (inside `pair`), which rebuilds
  # identity_resolved.pkl and would erase the fragment identities if it came later. Measured on play 1
  # (2026-09-15): contiguous steps over 0.6 m/frame 26 -> 3 together with the smooth_xy fix.
  # 08t ran on the LIVE play only at first (END_LIVE), on the argument that post-whistle hops between
  # milling bodies were not worth fragmenting. Measured 2026-09-15 (07l v44 -> v45, the whole clip to
  # a fixpoint): live steps > 0.25 m/frame 15 -> 9, whole clip 186 -> 150, census on the play 1.94 ->
  # 1.66 (four of the post-whistle switches were CROSS-TEAM tails drawn in the head's colour), root
  # jitter p90 down, joints unchanged. The whole clip is the default; CUT_TO_FRAME narrows it.
  begin switches "unpair intervals where the cameras hold different men (08u); cut tracks that switch men (08t)"
  # snapshot first: 08v carries posed frames across every relabel below by joining this table to the
  # result on (cam, frame, track_id), so the caches stop rendering fragments default-posed
  cp "$P/tracks.parquet" "$P/tracks.parquet.preswitches"
  "$PYN" scripts/08u_unpair_bad_runs.py --play-dir "$P" --teams "$RED,$WHITE" --saturated "$RED" --apply 2>&1 | keep \
     | grep -v "Warning\|warn" | grep -E "intervals|rows moved|identit|Error|Traceback" || fail switches
  # 08t reports ONE cut per id (the earliest), and the fragments it creates carry switches of their
  # own: play 1 needed four passes to a fixpoint (25 + 8 + 4 + 0 cuts, six of them inside the live
  # play on first-pass fragments). Loop until a pass cuts nothing.
  for pass in 1 2 3 4 5 6 7 8; do
    out="$("$PYN" scripts/08t_cut_track_switches.py --play-dir "$P" --teams "$RED,$WHITE" --saturated "$RED" --max-frame "${CUT_TO_FRAME:-999999}" --apply 2>&1 | keep \
       | grep -v "Warning\|warn" | grep -E "cuts|rows moved|Error|Traceback")" || fail switches
    log "08t pass $pass: $(echo "$out" | tr '\n' ' ')"
    case "$out" in *Error*|*Traceback*) fail switches;; *" 0 cuts"*) break;; esac
  done
  # the caches are numpy-1 pickles: only PYS may write them
  "$PYS" scripts/08v_remap_poses_after_relabel.py --play-dir "$P" --before tracks.parquet.preswitches --apply 2>&1 | keep \
     | grep -v "Warning\|warn" | grep -E "relabels|posed frames|Error|Traceback" || fail switches
  mark switches
fi

if ! done_ roles; then
  # The jersey OCR names about half the ids and the rest were 1.85 m with no weight, so a
  # defensive lineman and a cornerback came out the same body. The pre-snap formation gives the
  # role, the role gives the position group's roster height and weight (08n) -- read by the fits
  # (05p) and the render, so it must run BEFORE the refit.
  begin roles "builds for the unnamed ids from the pre-snap formation (08n, offence $OFFENCE)"
  "$PYN" scripts/08n_role_builds.py --play-dir "$P" --offence "$OFFENCE" --season "$SEASON" 2>&1 | keep | grep -v "Warning\|warn" | tail -4 || fail roles
  mark roles
fi

# The fits (05n, 05p, 05r) read the per-play fine-tuned detector's keypoints once 09h has written them
# (keypoints_2d_ft2.parquet; play 1 from v106, film-checked), else the pretrained detector's. Until 2026-09-25 the
# stages below read keypoints_2d.parquet whatever existed, while play 1's live caches were fitted on ft2 by hand:
# a re-run from the tri stage would have quietly refitted on the pretrained keypoints.
KP="$P/keypoints_2d.parquet"
[ -f "$P/keypoints_2d_ft2.parquet" ] && KP="$P/keypoints_2d_ft2.parquet"

if ! done_ tri; then
  begin tri "joints triangulated from the keypoints with both cameras (05n; the offset from clip_offset.json; $(basename "$KP"))"
  "$PYS" scripts/05n_triangulate_keypoints.py --play-dir "$P" --keypoints "$KP" 2>&1 | keep | grep -v "Warning\|warn" | grep -E "offset|triangulated|Error" || fail tri
  mark tri
fi

if [ "${FUSE:-0}" = "1" ] && ! done_ fuse; then
  begin fuse "fuse views (05e)"
  "$PYS" scripts/05e_fuse_views.py --play-dir "$P" --poses "$P/poses_sideline.json" "$P/poses_endzone.json" \
     --identity "$P/identity_resolved.pkl" --out "$P/poses_fused.json" 2>&1 | keep | grep -v Warning | grep "median across" || fail fuse
  mark fuse
fi

if ! done_ refit; then
  begin refit "refit SMPL-X to fused joints (05f)"
  "$PYS" scripts/05f_refit_fused.py --play-dir "$P" --fused "$P/poses_tri.json" --poses "$P/poses_sideline.json" \
     --identity "$P/identity_resolved.pkl" --out "$P/poses_refit.json" \
     --min-valid-joints 6 --min-frame-frac 0.5 2>&1 | keep | grep -v Warning | grep "refit" || fail refit
  # 6 joints / half the frames: triangulation passes 23-28 % of joints on plays 2 and 4
  # and the 10 / 0.7 default refit only 9 of 30 and 19 of 43 players; the rest fell
  # back to single-view poses (measured 2026-09-05).
  mark refit
fi

if ! done_ refit_mono; then
  begin refit_mono "one-view bodies refit to the sideline keypoints (05p; feet on the turf, fused records win)"
  # The regressor's poses glide (play 1 v14: 0.21 m/s body-frame joint speed, 34 px off the
  # keypoints); the fit follows the keypoints (2.5 px) and moves (0.55 m/s). Re-runs start
  # from poses_refit_fused.json, the 05f cache kept beside the merged one.
  "$PYS" scripts/05p_refit_mono.py --play-dir "$P" --keypoints "$KP" $ONE_VIEW_FLAG 2>&1 | keep | grep -v "Warning\|warn"      | grep -E "players with|^fitted|wrote|already merged|no fused|Error|Traceback" || fail refit_mono
  mark refit_mono
fi

if ! done_ teams; then
  begin teams "team per id from torso colour where bimodal (08f; refuses otherwise, identity teams stand)"
  "$PYN" scripts/08f_team_by_colour.py --play-dir "$P" --red "$RED" --white "$WHITE" 2>&1 | keep | grep -v "Warning\|warn" | grep -E "split|refusing|nothing to split|wrote|Error|error:|Traceback"
  rc08f="${PIPESTATUS[0]}"
  case "$rc08f" in
    0) ;;
    2|3) log "08f refused (exit $rc08f); the identity teams stand";;
    *) fail teams;;
  esac
  mark teams
fi

# The plausibility score of the timeline the render is about to draw. Not a marked stage: it is cheap
# (CPU, ~3 min with --joints) and its whole point is to be re-read after every data change, so it runs
# on every invocation and the table lands in the log before the 45-minute render starts. The user's
# three complaints about v38 (teleports, jitter, a man in the wrong line) were invisible to the census
# and got dismissed once by a probe that printed 48 m/s and moved on -- this is the ruler that would
# have caught them (docs/HANDOFF.md, 2026-09-15).
# When the play is dead (08x): the ball carrier -- the id that travels furthest from its snap
# position -- stops or his track ends; 05k stops the clip there plus a half-second tail. Marked, and
# re-run after any change to the tracks (delete .done_play_end).
if ! done_ play_end; then
  begin play_end "when the play is dead (08x)"
  "$PYS" scripts/08x_play_end.py --play-dir "$P" ${LIVE_LO:+--snap "$LIVE_LO"} ${END_LIVE:+--live-hi "$END_LIVE"} 2>&1 | keep      | grep -v "Warning\|warn" | grep -E "play dead|wrote|Error|Traceback" || fail play_end
  mark play_end
fi

# Bodies only the endzone camera sees (05r): 05p fits the sideline's keypoints, so a body the sideline has lost had no
# record of its own and the timeline SLERPed across the gap (play 1 v114: Madubuike drawn upright while he crawled,
# #32 and Thuney beside their own keypoints in the endzone film). 05r fits the endzone keypoints there with 05p's fit,
# from the snap to the play's end plus tail, in place (existing records win). Marked: delete .done_refit_ez after a
# refit (the refit and link stages do).
if [ "${REFIT_EZ:-1}" != "0" ] && ! done_ refit_ez; then
  begin refit_ez "bodies only the endzone camera sees refit to its keypoints (05r; the snap to the play's end)"
  read -r EZ_LO EZ_HI <<< "$("$PYN" -c "import json; d=json.load(open(r'$P/play_end.json')); print(d['snap'], d['end'] + d.get('tail', 0))")"
  "$PYS" scripts/05r_refit_endzone_only.py --play-dir "$P" --keypoints "$KP" --frames "$EZ_LO" "$EZ_HI" --lying-aspect 1.3 --out "$P/poses_refit.json" 2>&1 | keep \
     | grep -v "Warning\|warn" | grep -E "ids with|wrote|nothing to fit|Error|Traceback" || fail refit_ez
  mark refit_ez
fi

CUR=measure; mkdir -p "$P/logs"
echo "=== $(date '+%Y-%m-%d %H:%M:%S') 07l" >> "$P/logs/measure.log"
log "plausibility rulers on the timeline 05k will draw (07l)"
GAIT_FLAG=""; [ "${GAIT:-1}" != "0" ] && GAIT_FLAG="--gait"
"$PYS" scripts/07l_measure_plausibility.py --play-dir "$P" --tag latest --teams "$RED,$WHITE" --joints $GAIT_FLAG ${LIVE_LO:+--lo "$LIVE_LO"} ${END_LIVE:+--hi "$END_LIVE"} 2>&1 | keep \
   | grep -v "Warning\|warn" | grep -E "^(steps|root|census|joints|report| +worst)|Error|Traceback" || log "07l failed; the render goes ahead unscored"

if ! done_ hifi; then
  begin hifi "hi-fi render on the footage field (05k; resumable)"
  # GAIT=0 draws the fitted legs (they skate: planted 1 % of moving frames); the default synthesises a
  # running gait for moving bodies (render.gait; planted 21 %, v51/v52 on play 1, 2026-09-17).
  GAIT_FLAG=""; [ "${GAIT:-1}" != "0" ] && GAIT_FLAG="--gait"
  "$PYS" scripts/05k_render_hifi.py --play-dir "$P" --out-dir "$P/render_hifi" --field-texture "$P/field_texture.npz" --uniforms --numbers --helmets --follow --eye-offset 2 -26 10 --fov 50 $GAIT_FLAG 2>&1 | keep | grep -v "Warning\|warn" | grep -E "timeline:|field from|wrote|mispaired|roster heights|left out|beyond|Error" || fail hifi
  # A 720p encode next to the diagnostics, so a play's result is a file to look at.
  FFBIN="$("$PYS" -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")"
  if [ -f "$P/render_hifi/play.mp4" ]; then
    "$FFBIN" -y -loglevel error -i "$P/render_hifi/play.mp4" -vf scale=1280:720 -c:v libx264 -crf 20 -preset medium -pix_fmt yuv420p "$DIAG/${PLAY}_hifi_720.mp4" \
      && log "encoded $DIAG/${PLAY}_hifi_720.mp4" || log "720p encode failed; the 1080p mp4 and frames are in $P/render_hifi"
  fi
  mark hifi
fi

if [ "${RENDER_ABS:-0}" = "1" ] && ! done_ render; then
  begin render "render, world mode (05d)"
  "$PYS" scripts/05d_render_play.py --play-dir "$P" --poses "$P/poses_refit.json" --identity "$P/identity_resolved.pkl" \
     --out-dir "$P/render_abs" 2>&1 | keep | grep -v "Warning\|shape fit\|lb (beta" | grep -E "camera fixed|wrote|tracks survive" || fail render
  mark render
fi

echo; echo "PLAY DONE $NAME"
