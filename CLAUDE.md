# NFLGSPLAT

Two synced broadcast clips of an NFL play (sideline + endzone) in. Out: a clean
3D recreation, plus play data locating every player's body, head, hands and
feet, the ball and the referees on every frame.

Status: [docs/STATE.md](docs/STATE.md). Notes: [docs/Home.md](docs/Home.md).
Plan: [Foundations plan](https://claude.ai/artifact/K7SoiabWPzAFs2HgP2Ekpz).

## Layout

- `nfl_gsplat/`: the package. `pipeline/` is the new runner (no stages yet);
  `remote/` runs plays from the laptop on the PC
  ([how](docs/Reference/remote-runs.md)); `remote/pc/` is standard library only.
- `scripts/`: numbered stages. `pipeline_play.sh` is the working pipeline; the
  README's conda/SLURM path is out of date.
- `tests/`, `viewer/`, `docs/` (an Obsidian vault), `data/` (gitignored).

## Commands (PowerShell, repo root; ffmpeg on PATH)

```powershell
.\.venv\Scripts\Activate.ps1
pytest -m "not gpu and not slow and not real_video" -n 4
ruff check nfl_gsplat tests scripts
```

## Reading and writing notes

- Before writing a note, read [docs/CLAUDE.md](docs/CLAUDE.md).
- Open the question's index, then one note. In `docs/`: state and next,
  `STATE.md`; tried yet, `Findings/Findings.md` (before an idea,
  `*-did-not-work.md`); why, `Decisions/Decisions.md`; how to, `Home.md`; a
  play, `Plays/Plays.md`. Open no note over 2,000 words whole (`wc -w`
  first). Skip `docs/Archive/` in searches.
- Write each decision, measurement, finding or state change to its note in the
  same turn; journal each milestone.
- Every PR updates each note it makes false: `STATE.md`, concepts' "Today",
  statuses, indexes.
- [Machine settings](docs/Reference/machine-settings.md),
  [plugins](docs/Reference/claude-plugins.md).

## Hard rules

- Never commit NFL footage, frames or diagnostic images. Pasted images go to
  `docs/_attachments/`, which is gitignored.
- Never print or commit secrets: the Roboflow key, the NFL login and the Kaggle
  token. Secrets never go in `local.yaml` or `remote.yaml`.
- Everything runs locally on this PC (RTX 2060, 12 GB). No PACE, no SLURM.
- Commit/push via PR unasked; merge/force-push only when asked.
- Never write a machine path into code. Use `settings.get()`, or add a setting.
- Don't run `pip install -e .` in the two pipeline environments (`nflgsplat`,
  NumPy 2; `smplx312`, NumPy 1.26). The project pins NumPy below 2.
- Fail loudly with a pointer to the fix; no silent fallbacks.
- A correction must beat what it corrects, measured, before it is applied.
