---
type: reference
date: 2026-11-25
---

# Play 1's inputs: re-download checklist

Play 1 can't run on this PC until these are here. The owner chose to download
them again (2026-11-25) rather than copy them from the previous machine.
Paths are relative to the repo root, which is also the default `data_root`
(see `local.example.yaml`).

With [remote runs](remote-runs.md), these live on the laptop, in the same
layout, and a run sends them to the PC. `configs/remote_inputs.yaml` is the
list it checks.

On the laptop (2026-12-17): items 2, 3, 4 and 6 are in place and every
required row of `configs/remote_inputs.yaml` is found; the SMPL-X files pass
`00b`'s load check, both VPoser checkpoints load with torch, and
`smplest_x_h.pth.tar` (8,246,417,153 bytes) matches Hugging Face's SHA-256
`80f8273c…59c6f`. The PC's environment is ready (7). Still missing: the two
clips (1).

Downloads that need your login or a licence are marked **you**. Never commit
any of these files: `data/` and `third_party/` are gitignored.

## 1. The two clips (you, NFL+ Premium)

- [ ] `data/all22/bal_at_kc_2024_wk1/001_Sideline_KC_2-20_BLT_24.mp4`
- [ ] `data/all22/bal_at_kc_2024_wk1/002_Endzone_KC_2-20_BLT_24.mp4`

BAL at KC, 2024 week 1. The play is KC 2nd and 20 at the BLT 24. Clips pair
by play description, not by number.

The download scripts, `scripts/06_download_all22.py` and
`scripts/06c_download_game_auto.py`, drive a Chrome window you've logged into.
Start Chrome with its own profile outside the repo, as their docstrings say:

```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="$env:USERPROFILE\chrome-nfl-profile"
```

Log in to pro.nfl.com in that window and open the game's film room. Then run
the script. The NFL+ licence is for personal viewing.

## 2. SMPL-X body model (you, licence)

- [x] Register and accept the licence at https://smpl-x.is.tue.mpg.de/ and
  download the SMPL-X model zip (the `.npz` release). Non-commercial research
  use only.
- [x] Install it: `python scripts/00b_install_body_models.py`. It scans
  `~/Downloads`, or takes the zip paths. It writes
  `data/body_models/smplx/SMPLX_NEUTRAL.npz` (and the other genders) and
  checks each file loads.

## 3. VPoser checkpoint (you, licence)

- [x] From the same MPI site family (https://smpl-x.is.tue.mpg.de/), download
  VPoser v2.0 (`V02_05`).
- [x] Unpack to `data/body_models/vposer/V02_05/`, with the `snapshots/`
  folder (epoch checkpoints) and the `.yaml` beside it. `tests/test_pose_prior.py`
  runs once it's there.

## 4. SMPLest-X (code and weights)

- [x] The repo: `scripts/01_download_models.sh` clones
  `https://github.com/wqyin/SMPLest-X` to `third_party/SMPLest-X`.
- [x] Its pretrained model: `smplest_x_h.pth.tar` and `config_base.py`, into
  `third_party/SMPLest-X/pretrained_models/smplest_x_h/`. The SMPLest-X README
  links the release. Stage `pose_s` / `pose_e` (05c) runs it.

## 5. Detector weights (automatic, mostly)

- `yolov8m.pt` (08, 08b), `yolov8x.pt` (tracking) and `yolov8x-pose.pt`
  (05m): ultralytics downloads these by name on first use, into the
  working folder (the repo root).
- easyocr downloads its models on first use.
- `data/body_models/ball_yolov8.pt`: optional. The ball is placed from the
  bodies today, so play 1 doesn't need it.
- The fine-tuned pose detector behind `keypoints_2d_ft2.parquet` (`pose_ft2`):
  it was trained on play 1 on the previous machine and isn't in any download.
  `scripts/09h_finetune_pose.py` retrains it from play 1's own pseudo-labels
  (about 40 minutes there). Whether it becomes a stage is still open (runner
  spec, question 1).

## 6. Rosters (automatic)

- [x] `python scripts/fetch_nflverse_rosters.py --season 2024` writes
  `data/rosters/2024/rosters.parquet` and `roster_weekly.parquet` from
  nflverse. Identity (08c) needs them.

## 7. Settings and environment

- [x] Build the environment ([decision 0016](../Decisions/0016-one-numpy-2-environment.md):
  one NumPy 2 environment; the trial at `C:\Users\jacks\venvs\np2trial` is a
  start). On the PC it exists, `C:\nflg\pc.json` names it for both
  interpreters, and CUDA sees the RTX 2060. SMPLest-X's model code needs
  `einops` and `timm`, which the trial's import walk missed; added there
  2026-12-17 (`pip install einops timm==1.0.14`, nothing else upgraded).
  `pip check` still reports human_body_prior's `loguru` and `transforms3d`
  and its torch pin: only its `tools.model_loader` needs them, and
  `pose_prior.py` doesn't use it.
- [ ] Copy `local.example.yaml` to `local.yaml` and set `python_nflgsplat` and
  `python_smplx` to that environment's `python.exe` (both the same while
  trying one environment).
- [ ] Write the play's game facts to
  `data/all22/bal_at_kc_2024_wk1/play_001/meta.yaml`
  ([0030](../Decisions/0030-one-source-for-game-facts.md)):

  ```yaml
  season: 2024
  week: 1
  home_team: "KC"
  away_team: "BAL"
  coloured_kit: "KC"
  # offence: "KC" or "BAL"   <- the team with the ball on play 1; the owner fills this in
  fps: 59.94
  ```

  `offence` is the team with the ball. This note does not record which team
  that is, so the owner fills it in (the pipeline stops without it, unless
  `OFFENCE` is set in the environment).

  Check it with `python -m nfl_gsplat.utils.meta data/all22/bal_at_kc_2024_wk1/play_001`.
  Remote runs send these as the play file's `RED`, `WHITE`, `OFFENCE`, `SEASON`
  and `WEEK` options instead. If both give a value and they differ, the
  pipeline stops and names both.

## Then

```powershell
bash scripts/pipeline_play.sh data/all22/bal_at_kc_2024_wk1/play_001 001_Sideline_KC_2-20_BLT_24.mp4 002_Endzone_KC_2-20_BLT_24.mp4 24 --from-paint
```

`--from-paint` is needed on a fresh play-dir: without it the export stage
stops unless the play-dir already holds its `recon.npz`. The play's teams,
season and week have no defaults; `meta.yaml` (above) supplies them, or set
them first (PowerShell:
`$env:RED="KC"; $env:WHITE="BAL"; $env:OFFENCE="KC"; $env:SEASON="2024"; $env:WEEK="1"`,
or `configs/plays/bal-at-kc-2024-wk1-play-001.yaml` for a remote run).
Compare the result with v122 in [STATE.md](../STATE.md).

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Pose](../Concepts/pose.md)
- **Play:** [BAL at KC 2024 wk1, play 001](../Plays/bal-at-kc-2024-wk1-play-001.md)
