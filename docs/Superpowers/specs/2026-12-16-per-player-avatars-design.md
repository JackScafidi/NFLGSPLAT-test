---
type: spec
status: proposed 2026-12-16; not approved, nothing built; waits on the licence decision below
date: 2026-12-16
---

# Per-player avatars: LHM++ and 3DGS-Avatar for 140 px broadcast players

Claude's proposal; nothing here is the owner's choice yet. Each figure links its source.
**[unconfirmed]**: no primary source states it. **[inference]**: reasoning.

## Goal and where it sits

The default look is the pooled team texture (render review F05): one SMPL-X UV texture per team
from every visible pixel of both cameras, with per-player number decals. It costs nothing per
player. A per-player avatar is an **opt-in upgrade on top of it**, for a named player or a play
where individual detail (sleeves, tape, build, hair below the helmet) matters. It replaces the
team texture for that player only, and only once it beats it on the rulers below.

## What the repo has today

`nfl_gsplat/avatars/lhm_wrapper.py` is unrun scaffolding, and its numbers do not match the
published ones:

- **It is LHM, not LHM++.** The docstring says "LHM++" (line 1), but it imports
  `LHM.runners.infer.HumanLRMInferrer` from `third_party/LHM` (lines 88, 188) and calls
  `infer_single_view` (line 252). `third_party/` is not in the repo.
- **Tiers.** `pick_tier` (lines 106-133): free VRAM ≥ 16 GB → `lhm_1b`; 8-16 GB → `lhm_mini`;
  under 8 GB (`vram_floor_gb`, line 85) → `LHMVRAMError` (`nfl_gsplat/errors.py:29-30`, "Insufficient
  VRAM for any LHM++ variant"). `lhm_mini` maps to **LHM-500M** (line 200), not LHM-MINI.
- **Published memory.** The [LHM paper](https://arxiv.org/pdf/2503.10625), Table 2: LHM-0.5B
  2.01 s / **18 GB**, 0.7B 4.13 s / 21 GB, 1B 6.57 s / **24 GB** (GPU not named). The
  [LHM README](https://github.com/aigc3d/LHM): LHM-MINI "16 GB GPUs", the memory-saving build
  "14 GB GPUs". So the 16 GB bar for 1B is 8 GB short, the 8 GB floor is 10 GB short, and a
  12 GB RTX 2060 runs neither tier.
- **fp32 cast.** Line 249 sets `dtype = torch.float32` and line 251 calls `model.model.to(dtype)`,
  forcing full precision on the whole model: about twice the weight memory of half precision.
- **Silent fallbacks.** Line 186 uses `os.environ.setdefault("APP_MODEL_NAME", ...)`, so an
  already-set variable silently overrides the chosen tier. Lines 241-246 replace a failed face
  crop with zeros; under a helmet that is the normal path.
- **One crop.** `generate_avatar` (line 136) takes one reference crop, chosen by
  `select_reference_index` (lines 355-373) on box area × ViTPose confidence: no blur, occlusion
  or view-angle term. Preprocessing resizes toward `max_tgt_size=896` (line 238), a 6-7x upsample.
- **No render path.** `compositing/scene.py:57-77` poses LHM-native avatars through an injected
  `animate_fn` "finalized at GPU bring-up"; no real one exists, and `05k_render_hifi.py` never
  reads the avatar library.
- `configs/avatar.yaml:10` sets `vram_1b_gb: 16.0`, but `LHMConfig` has no such field (16.0 is
  hard-coded at lines 113 and 133). `gdgs_avatar_train.py:1-6` and `avatar.yaml:21`
  (`slurm_only: true`) assume SLURM, which CLAUDE.md rules out.

## Candidates

| | LHM (v1) | LHM++ | 3DGS-Avatar | GaussianAvatar |
| --- | --- | --- | --- | --- |
| Input | one image | 1..N pose-free images ([paper](https://arxiv.org/html/2506.13766v2)) | monocular video, calibrated camera, SMPL fits, masks ([paper](https://arxiv.org/abs/2312.09228)) | video, SMPL/SMPL-X, masks, cameras ([repo](https://github.com/aipixel/GaussianAvatar)) |
| Per player | 2.01-6.57 s ([paper](https://arxiv.org/pdf/2503.10625)) | A100-80G: 8 views 2.09 s, 16 views 3.66 s ([paper](https://arxiv.org/html/2506.13766v2)); README 1.31 s / 2.13 s, GPU not named ([repo](https://github.com/aigc3d/LHM-plusplus)) | ≈30 min (ZJU, 15k it) to 45 min (PeopleSnapshot, 30k it), RTX 3090 ([paper](https://arxiv.org/abs/2312.09228)) | per-subject training; time not stated **[unconfirmed]** |
| GPU memory | 18-24 GB (paper); 14-16 GB (README) | 6.78 GB at 1 view, 7.35 GB at 8, 8.48 GB at 16, 29.5 GB at 64 (paper); "8 GB" for 8 views, LHMPPS-700M 7.3 GB (README) | not stated **[unconfirmed]** | not stated **[unconfirmed]** |
| Fits 12 GB 2060 | **No** | **Probably, ≤ 16 views**; A100 figures, Turing untested **[unconfirmed]** | probably **[unconfirmed]**; 22 players × 30-45 min rules it out | same as 3DGS-Avatar |
| Code licence | Apache-2.0 ([repo](https://github.com/aigc3d/LHM)) | Apache-2.0 ([repo](https://github.com/aigc3d/LHM-plusplus)) | MIT for its own files; the rest from 3DGS ([repo](https://github.com/mikeqzy/3dgs-avatar-release)) | MIT ([repo](https://github.com/aipixel/GaussianAvatar)) |
| Weight licence | LHM-1B card "cc-by-4.0" ([HF](https://huggingface.co/3DAIGC/LHM-1B)) | **CC BY-NC 4.0** ([LICENSE_WEIGHT](https://raw.githubusercontent.com/aigc3d/LHM-plusplus/main/LICENSE_WEIGHT)) | trained per subject | trained per subject |
| Dependencies | Sapiens-1B body encoder ([paper](https://arxiv.org/pdf/2503.10625)), **CC BY-NC 4.0** ([LICENSE](https://raw.githubusercontent.com/facebookresearch/sapiens/main/LICENSE)); SMPL-X | DINOv2; SMPL-X; `diff-gaussian-rasterization` (ashawkey fork), `simple-knn`, `gsplat` 1.4.0, `pointops`, `spconv`, `pytorch3d`, `xformers`, BiRefNet, arcface ([repo](https://github.com/aigc3d/LHM-plusplus)); licences of BiRefNet and arcface weights **[unconfirmed]** | 3DGS code, Inria **non-commercial** ([LICENSE](https://raw.githubusercontent.com/graphdeco-inria/gaussian-splatting/main/LICENSE.md)); SMPL | `diff-gaussian-rasterization` (Inria terms) |

SMPL-X itself is "non-commercial scientific research" only, with commercial licences through
Meshcapade ([licence](https://smpl-x.is.tue.mpg.de/modellicense.html)). The whole pipeline
already depends on it.

LHM++ needs several compiled CUDA extensions on CUDA 12.1 ([repo](https://github.com/aigc3d/LHM-plusplus)).
The appearance design notes there is no CUDA toolkit on the PC
([photometric appearance](../../DESIGN_photometric_appearance.md)), so the build is the first risk.

## Expected quality at 140 px **[inference]**

- LHM-family models are trained on large, sharp human images. Here a player is 120-160 px tall
  in the sideline view, helmeted, often blurred and occluded. Expect a plausible build and
  correct colour blocks, but soft texture, invented detail on unseen sides, and illegible numbers.
- Multi-view helps: the endzone camera sees backs, the sideline profiles. One crop (today's
  wrapper) guesses the back.
- Numbers stay decals in every design, as in F05.
- 3DGS-Avatar and GaussianAvatar assume 512-1080 px subjects and clean masks. On 300-600 small,
  blurred frames they would fit noise.

**How it is measured** (per player, on play 1, against team texture + decals on the same bodies):

1. **Held-out crop L1**, as `scripts/05i_fit_appearance.py` reports it: every 5th posed frame is
   held out, and the avatar is built only from the other frames. 05i calls the median texture
   "a strong baseline at 140-px bodies" (its fits gained 0-6 % on one body of play 2), so the
   bar is high. Report the median over players and the worst player.
2. **Silhouette IoU** (render review F04) with "drawn outside" and "film outside" areas: an LHM
   avatar adds geometry (hair, loose kit), so IoU must not drop.
3. **Film accuracy ruler** (F03, `07n_film_accuracy.py`,
   [PR #18](https://github.com/JackScafidi/NFLGSPLAT-test/pull/18)): posing through LHM's
   animator must not move joints; per-body median px must be unchanged within noise.
4. **Number read rate** on the rendered back, endzone view, as the appearance design asks.

Per CLAUDE.md, an avatar replaces the team texture for a player only if it wins on 1 and
does not lose on 2-4.

## Recommended design, if Jack wants it

- **Model:** LHM++ multi-view, `LHMPP-700M` or `LHMPPS-700M`. A new module next to the old
  wrapper, not edits to `lhm_wrapper.py`. Delete the LHM v1 tier code once LHM++ runs.
- **Crops:** 8 by default, 16 at most, per player, from both cameras across the play. Candidates
  are posed frames whose player is at least 90 % visible under the visibility z-buffer over all
  meshes and the ball (render review N1). Mask each crop with the player's SAM 2 mask (F04). Score by Laplacian sharpness relative to the player's median,
  box height, and mask confidence. Pick greedily for spread of body yaw relative to the camera,
  so front, back and both sides appear. Reject crops cut by the frame edge, and frames where
  identity is uncertain, because a track holding two men would blend them.
- **Shape:** pass the player's frozen betas if LHM++ accepts them; otherwise record LHM++'s own
  estimate beside ours. Whether it accepts external betas is **[unconfirmed]**
  (`use_smplx_shape_estimator` in the README).
- **Flag:** `--avatars <uid,...|all>`, off by default. Run in its own environment; never
  `pip install -e .` into the two pipeline ones.
- **Cache:** one avatar per `player_uid` in the existing library (`avatars/library.py`), keyed
  by the hash of the chosen crops and the model name. A cache hit costs nothing on later plays.
- **Render:** preferred **[inference]**: at build time, bake each Gaussian's skinning weights
  from the SMPL-X query points it attaches to, and store it in the canonical schema that
  `posed_avatar_batch` already drives. 05k then poses it with our own LBS through
  `splat_torch`, with no LHM code at render time. Fallback: implement the real `animate_fn` in
  `scene.py`. Either way the body stays where the pose stage put it.
- **Budget:** 22 players × (crop selection + 2-4 s A100 inference + model load). Turing is slower
  and the factor is unmeasured, so time one player on the PC before planning. If it is 5x, a
  play costs a few minutes once, then nothing per player afterwards.
- **Failure modes, all loud:**
  - weights or extensions missing → `SetupError` naming the step;
  - VRAM short → `LHMVRAMError` with the measured peak and the view count;
  - a named player with fewer than 8 eligible crops → error with the count. With `all`, the
    players below the bar are listed in the run summary and manifest before anything is built;
  - any player whose avatar loses on the rulers keeps the team texture, and the report says so.

  No zero-filled face crops, no environment variable choosing the model, no automatic tier
  downgrade.

## Licence decision Jack must make first

LHM++ weights are CC BY-NC 4.0. Its rasteriser fork carries Inria's non-commercial terms
**[inference: ashawkey's fork of the Inria code]**. SMPL-X is non-commercial too. If
NFLGSPLAT stays non-commercial research, all three are fine. If it might ever be sold or used
commercially, avatars are out, and SMPL-X needs a Meshcapade licence regardless. Record the
answer as a decision before any avatar code lands.

## What not to do

- Per-subject optimisation (3DGS-Avatar, GaussianAvatar) for every player: 22 × 30-45 min is
  11-16.5 h per play on a 3090, before the 2060's slowdown.
- Keep LHM v1 or its 16/8 GB tiers: no 12 GB tier exists.
- Make avatars the default before they beat the team texture on held-out L1.

## Open questions

- Real LHM++ time and peak memory on the 2060 at 8 and 16 views; whether `pointops`, `spconv`
  and the rasteriser build on Windows.
- Does LHM++ have a face or head branch that a helmet breaks, as LHM's does?
- Can LHM++'s Gaussians be baked to per-Gaussian LBS weights without loss?
- Licences of the BiRefNet and arcface priors it downloads.
- 8 or 16 crops at 140 px: measure both on play 1.

## Related

- **Concepts:** [Render and viewer](../../Concepts/render-and-viewer.md), [Player body](../../Concepts/player-body.md), [Identity](../../Concepts/identity.md), [Plausibility rulers](../../Concepts/plausibility-rulers.md)
- **Findings:** [Render and viewer](../../Findings/render-and-viewer.md)
- **Designs:** [Photometric appearance](../../DESIGN_photometric_appearance.md)
