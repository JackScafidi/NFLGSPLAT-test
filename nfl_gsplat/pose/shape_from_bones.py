"""SMPL-X shape from triangulated bone lengths, with the roster stature as a prior.

WHY. ``fit_shape`` and ``render.roster_shape`` set the size coefficients so the
rest body matches a roster height and weight. A scalar height cannot see limb
PROPORTIONS -- a long-armed receiver and a short-armed one of the same height
get the same arms -- and a player with no roster entry keeps the mean body.
The two-view triangulation (05n) measures limb segments directly, frame after
frame, so the bones can speak for the proportions and the roster can speak for
the overall size.

WHAT. SMPL-X rest joints are linear in the shape coefficients (Pavlakos et al.
2019, SMPL-X, https://arxiv.org/abs/1904.05866; same construction as SMPL,
Loper et al. 2015, https://doi.org/10.1145/2816795.2818013)::

    J(beta) = J_regressor @ (v_template + shapedirs @ beta) = J0 + S @ beta

so a bone length is ``|J_b(beta) - J_a(beta)|``, a cheap closed form. This module

- measures each bone's robust length over a player's frames (median, with a
  MAD-based spread; Rousseeuw & Croux 1993, https://doi.org/10.1080/01621459.1993.10476408),
- and solves the shape coefficients by regularised least squares: per-bone
  residuals in units of their spread, an optional roster-stature residual, and
  a unit-normal prior on beta -- the shape prior SMPLify uses (Bogo et al. 2016,
  https://arxiv.org/abs/1607.08128, Eq. 3's ``E_beta``; SMPL's shape space is
  PCA-whitened, so ``beta ~ N(0, I)`` is the training distribution).

WHICH BONES. Only segments whose BOTH ends are COCO-17 keypoints mapped onto
SMPL-X joints at roughly the same anatomical place (``pose.coco.COCO_TO_SMPLX``):
shins, upper arms, forearms and the shoulder span. Thighs and anything touching
the pelvis are excluded: COCO's hip keypoints sit on the outside of the hip,
SMPL-X's hip joints sit deep in the pelvis, so a COCO thigh or hip width is a
different measurement from the model's. COCO's shoulder keypoints are on the
shoulder surface, a little outside SMPL-X's glenohumeral joint centre, so the
shoulder span reads long; it is in the table because it carries the build
information the limbs do not, and ``ShapeFromBonesConfig.bones`` can drop it.

The per-bone spread is a PER-FRAME spread, not a standard error of the median:
triangulation errors are correlated across neighbouring frames and the
keypoint-vs-joint-centre offset above is a bias averaging does not remove, so
dividing by sqrt(n) would let a long clip overrule the prior on a biased number.

Pure numpy/scipy: no torch, no body-model files. Nothing in the pipeline reads
the result by default (``scripts/05y_shape_from_bones.py`` is opt-in).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from nfl_gsplat.pose.forward_kinematics import NUM_BODY_JOINTS

# (name, SMPL-X joint a, SMPL-X joint b). Joint indices as in
# forward_kinematics.SMPLX_BODY_PARENTS: 4/5 knees, 7/8 ankles, 16/17 shoulders,
# 18/19 elbows, 20/21 wrists. Nothing touching 0 (pelvis), 1 or 2 (hips).
BONES: tuple[tuple[str, int, int], ...] = (
    ("l_shin", 4, 7),
    ("r_shin", 5, 8),
    ("l_upper_arm", 16, 18),
    ("r_upper_arm", 17, 19),
    ("l_forearm", 18, 20),
    ("r_forearm", 19, 21),
    ("shoulder_width", 16, 17),
)
_FORBIDDEN_JOINTS = (0, 1, 2)

# 1.4826 * MAD is a consistent estimate of the standard deviation for normal data.
MAD_TO_SD: float = 1.4826


@dataclass(frozen=True)
class ShapeFromBonesConfig:
    """Knobs for :func:`observed_bone_lengths` and :func:`fit_betas_to_bones`."""

    n_betas: int = 10
    prior_sd: float = 1.0          # beta ~ N(0, prior_sd^2 I); SMPLify's E_beta at 1
    stature_sd_m: float = 0.01     # roster height is listed to the inch (~2.5 cm), so 1 cm is firm
    sd_floor_m: float = 0.01       # no bone is trusted past 1 cm, however steady
    min_frames: int = 8            # 05n keeps a player only from 8 triangulated frames
    beta_bound: float = 5.0        # |beta_i| <= 5: SMPL-X's shape space is unreliable past that
    bones: tuple[tuple[str, int, int], ...] = field(default=BONES)


@dataclass(frozen=True)
class BoneObservations:
    """Per-bone robust lengths; ``length``/``sd`` are NaN for a bone with fewer
    than ``min_frames`` frames (it is then left out of the fit and reported)."""

    bones: tuple[tuple[str, int, int], ...]
    length: np.ndarray   # [K] metres, median
    sd: np.ndarray       # [K] metres, MAD-based, floored
    n: np.ndarray        # [K] frames used

    @property
    def usable(self) -> np.ndarray:
        return np.isfinite(self.length) & np.isfinite(self.sd)


def _check_bones(bones) -> None:
    for name, a, b in bones:
        if a in _FORBIDDEN_JOINTS or b in _FORBIDDEN_JOINTS:
            raise ValueError(
                f"bone {name!r} ({a}-{b}) touches the pelvis or a hip joint: COCO hips are not where "
                "SMPL-X hip joints are, so that length is not the model's (see the module docstring)")
        if not (0 <= a < NUM_BODY_JOINTS and 0 <= b < NUM_BODY_JOINTS) or a == b:
            raise ValueError(f"bone {name!r} has bad joint indices {a}-{b} (body joints are 0-{NUM_BODY_JOINTS - 1})")


def observed_bone_lengths(joints_seq, cfg: ShapeFromBonesConfig | None = None) -> BoneObservations:
    """Robust per-bone lengths from a triangulated sequence ``joints_seq [T, 22, 3]``.

    Frames where either end of a bone is NaN are skipped for that bone. Raises
    ``ValueError`` when fewer than ``cfg.min_frames`` frames measure ANY bone --
    there is nothing to fit then, and the mean body is what the caller already has.
    A single bone under ``min_frames`` gets NaN and is reported as unused.
    """
    cfg = cfg or ShapeFromBonesConfig()
    _check_bones(cfg.bones)
    J = np.asarray(joints_seq, dtype=np.float64)
    if J.ndim != 3 or J.shape[1] < NUM_BODY_JOINTS or J.shape[2] != 3:
        raise ValueError(f"joints_seq must be [T, {NUM_BODY_JOINTS}, 3], got {J.shape}")
    K = len(cfg.bones)
    length = np.full(K, np.nan)
    sd = np.full(K, np.nan)
    n = np.zeros(K, dtype=int)
    any_bone = np.zeros(J.shape[0], dtype=bool)
    for k, (_name, a, b) in enumerate(cfg.bones):
        d = np.linalg.norm(J[:, b] - J[:, a], axis=-1)          # NaN where either end is NaN
        ok = np.isfinite(d)
        any_bone |= ok
        n[k] = int(ok.sum())
        if n[k] < cfg.min_frames:
            continue
        x = d[ok]
        med = float(np.median(x))
        mad = float(np.median(np.abs(x - med)))
        length[k] = med
        sd[k] = max(MAD_TO_SD * mad, cfg.sd_floor_m)
    if int(any_bone.sum()) < cfg.min_frames:
        raise ValueError(
            f"only {int(any_bone.sum())} frames measure any bone (need {cfg.min_frames}); the player was "
            "not triangulated on enough frames -- check 05n's output for this id, or lower min_frames")
    return BoneObservations(bones=tuple(cfg.bones), length=length, sd=sd, n=n)


def linear_joint_model(J_regressor, v_template, shapedirs, n_betas: int):
    """``(J0 [22, 3], S [22, 3, n_betas])`` with rest joints ``J0 + S @ beta``.

    Arrays as in the SMPL-X ``.npz``: ``J_regressor [J, V]``, ``v_template [V, 3]``,
    ``shapedirs [V, 3, B]`` (the first coefficients are the body-shape ones).
    """
    Jr = np.asarray(J_regressor, dtype=np.float64)
    vt = np.asarray(v_template, dtype=np.float64)
    sd = np.asarray(shapedirs, dtype=np.float64)
    if sd.ndim != 3 or sd.shape[:2] != vt.shape or Jr.shape[1] != vt.shape[0]:
        raise ValueError(f"shapes disagree: J_regressor {Jr.shape}, v_template {vt.shape}, shapedirs {sd.shape}")
    if sd.shape[-1] < n_betas:
        raise ValueError(f"the model has {sd.shape[-1]} shape directions, {n_betas} were asked for")
    if Jr.shape[0] < NUM_BODY_JOINTS:
        raise ValueError(f"J_regressor has {Jr.shape[0]} joints, need {NUM_BODY_JOINTS}")
    Jb = Jr[:NUM_BODY_JOINTS]
    J0 = Jb @ vt
    S = np.einsum("jv,vcb->jcb", Jb, sd[..., :n_betas])
    return J0, S


def mesh_stature(v_template, shapedirs, betas) -> float:
    """Rest-pose crown-to-sole height (y extent) of ``v_template + shapedirs @ betas``.

    The same quantity ``fit_shape.template_stature`` reads off the torch model in
    its rest pose, computed from the ``.npz`` arrays alone.
    """
    return stature_fn_from_mesh(v_template, shapedirs, len(np.ravel(betas)))(betas)


def stature_fn_from_mesh(v_template, shapedirs, n_betas: int):
    """``f(betas) -> stature`` for :func:`fit_betas_to_bones`; only the y rows are kept."""
    vy = np.asarray(v_template, dtype=np.float64)[:, 1].copy()
    dy = np.asarray(shapedirs, dtype=np.float64)[:, 1, :n_betas].copy()
    if dy.shape[1] < n_betas:
        raise ValueError(f"the model has {dy.shape[1]} shape directions, {n_betas} were asked for")

    def stature(betas) -> float:
        b = np.asarray(betas, dtype=np.float64).reshape(-1)[:n_betas]
        y = vy + dy[:, : b.shape[0]] @ b
        return float(y.max() - y.min())

    return stature


def model_bone_lengths(J0, S, betas, bones=BONES) -> np.ndarray:
    """``[K]`` bone lengths of the linear joint model at ``betas``."""
    b = np.asarray(betas, dtype=np.float64).reshape(-1)
    J = np.asarray(J0, np.float64) + np.asarray(S, np.float64)[..., : b.shape[0]] @ b
    return np.array([np.linalg.norm(J[jb] - J[ja]) for _n, ja, jb in bones])


def fit_betas_to_bones(J0, S, bone_obs: BoneObservations, *, height_m: float | None = None,
                       stature_fn=None, cfg: ShapeFromBonesConfig | None = None):
    """Regularised nonlinear least squares for the first ``cfg.n_betas`` betas.

    Residuals:
      - per usable bone: ``(model length - observed) / sd``;
      - roster stature, when BOTH ``height_m`` and ``stature_fn`` are given:
        ``(stature_fn(betas) - height_m) / cfg.stature_sd_m``;
      - the shape prior: ``betas / cfg.prior_sd`` (SMPLify's ``E_beta``).

    Returns ``(betas [n_betas], report)``. The report holds, per bone, the
    observation and the model length and residual at beta = 0 and at the fit,
    the stature before/after when a stature function is given, and the solver's
    cost and status. Raises ``ValueError`` when there is neither a usable bone
    nor a height: the prior alone would just return the mean body.
    """
    from scipy.optimize import least_squares

    cfg = cfg or ShapeFromBonesConfig()
    J0 = np.asarray(J0, dtype=np.float64)
    S = np.asarray(S, dtype=np.float64)
    nb = int(cfg.n_betas)
    if J0.shape != (NUM_BODY_JOINTS, 3) or S.ndim != 3 or S.shape[:2] != (NUM_BODY_JOINTS, 3):
        raise ValueError(f"J0 must be [{NUM_BODY_JOINTS}, 3] and S [{NUM_BODY_JOINTS}, 3, B]; got {J0.shape}, {S.shape}")
    if S.shape[2] < nb:
        raise ValueError(f"S has {S.shape[2]} shape directions, cfg.n_betas = {nb}")
    S = S[..., :nb]
    if height_m is not None and not 1.0 < float(height_m) < 2.6:
        raise ValueError(f"height {height_m} m is not a plausible stature -- roster heights are in INCHES")
    use_stature = height_m is not None and stature_fn is not None

    bones = bone_obs.bones
    _check_bones(bones)
    use = np.flatnonzero(bone_obs.usable)
    if not len(use) and not use_stature:
        raise ValueError("no bone has enough frames and no roster height was given: nothing to fit")
    a_idx = np.array([bones[k][1] for k in use], dtype=int)
    b_idx = np.array([bones[k][2] for k in use], dtype=int)
    obs = bone_obs.length[use]
    sd = bone_obs.sd[use]
    D0 = J0[b_idx] - J0[a_idx]                  # [U, 3]
    DS = S[b_idx] - S[a_idx]                    # [U, 3, nb]

    def bone_vecs(beta):
        return D0 + DS @ beta                   # [U, 3]

    def residual(beta):
        parts = [(np.linalg.norm(bone_vecs(beta), axis=-1) - obs) / sd]
        if use_stature:
            parts.append(np.array([(stature_fn(beta) - float(height_m)) / cfg.stature_sd_m]))
        parts.append(beta / cfg.prior_sd)
        return np.concatenate(parts)

    def jacobian(beta):
        rows = []
        v = bone_vecs(beta)
        ln = np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
        rows.append(np.einsum("uc,ucb->ub", v / ln, DS) / sd[:, None])
        if use_stature:
            # stature is a max-minus-min over vertices: piecewise linear, so a
            # central difference over a small step recovers the active slope.
            h = 1e-4
            g = np.empty(nb)
            for i in range(nb):
                e = np.zeros(nb)
                e[i] = h
                g[i] = (stature_fn(beta + e) - stature_fn(beta - e)) / (2 * h)
            rows.append(g[None, :] / cfg.stature_sd_m)
        rows.append(np.eye(nb) / cfg.prior_sd)
        return np.concatenate(rows, axis=0)

    lim = float(cfg.beta_bound)
    sol = least_squares(residual, np.zeros(nb), jac=jacobian, bounds=(-lim, lim),
                        xtol=1e-12, ftol=1e-12, gtol=1e-12, max_nfev=500)
    beta = sol.x

    before = model_bone_lengths(J0, S, np.zeros(nb), bones)
    after = model_bone_lengths(J0, S, beta, bones)
    per_bone = {}
    for k, (name, ja, jb) in enumerate(bones):
        ok = bool(bone_obs.usable[k])
        ob = float(bone_obs.length[k]) if ok else None
        s = float(bone_obs.sd[k]) if ok else None
        per_bone[name] = {
            "joints": [int(ja), int(jb)],
            "frames": int(bone_obs.n[k]),
            "used": ok,
            "observed_m": ob,
            "sd_m": s,
            "model_before_m": float(before[k]),
            "model_after_m": float(after[k]),
            "residual_before_m": float(before[k] - ob) if ok else None,
            "residual_after_m": float(after[k] - ob) if ok else None,
        }
    report = {
        "n_betas": nb,
        "bones": per_bone,
        "cost": float(sol.cost),
        "success": bool(sol.success),
        "status": int(sol.status),
        "message": str(sol.message),
        "at_bound": bool(np.any(np.abs(beta) >= lim - 1e-6)),
    }
    if stature_fn is not None:
        report["stature_before_m"] = float(stature_fn(np.zeros(nb)))
        report["stature_after_m"] = float(stature_fn(beta))
    report["height_m"] = float(height_m) if height_m is not None else None
    report["stature_used"] = bool(use_stature)
    return beta, report
