---
type: reference
date: 2026-11-30
---

# Machine settings

Paths and interpreters come from `nfl_gsplat/settings.py`, in this order:

1. An environment variable: `NFLG_DATA_ROOT`, `NFLG_BODY_MODELS`,
   `NFLG_DIAG_DIR`, `NFLG_THIRD_PARTY`, `NFLG_PY_NFLGSPLAT`, `NFLG_PY_SMPLX`.
2. The gitignored `local.yaml` at the repo root (copy `local.example.yaml`).
3. Defaults inside the repo.

`python -m nfl_gsplat.settings` prints what's in effect.

- Never write a machine path into code. Use `settings.get()`, or add a setting.
- Relative paths are taken from the repo root, never the working folder.
- The laptop's remote-run settings are in the gitignored `remote.yaml` (copy
  `remote.example.yaml`).
- Secrets never go in `local.yaml` or `remote.yaml`. Keys stay in environment
  variables or the tool's own location (`~/.kaggle`).
- The `tests/test_field.py` extraction tests fail if ffmpeg is not on PATH.

## Related

- **Decisions:** [0014: Machine settings layer](../Decisions/0014-machine-settings-layer.md)
