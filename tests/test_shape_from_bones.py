"""Tests for shape from triangulated bone lengths (pose.shape_from_bones).

A synthetic linear joint model stands in for SMPL-X: the real model is
licence-gated, and the fit only ever sees ``J0 + S @ beta`` anyway.
"""
from __future__ import annotations

import numpy as np
import pytest

from nfl_gsplat.pose.forward_kinematics import NUM_BODY_JOINTS
from nfl_gsplat.pose.shape_from_bones import (
    BONES,
    BoneObservations,
    ShapeFromBonesConfig,
    fit_betas_to_bones,
    linear_joint_model,
    mesh_stature,
    model_bone_lengths,
    observed_bone_lengths,
    stature_fn_from_mesh,
)

# A rough standing skeleton (y up, metres) for the joints the bones use;
# the rest sit near the pelvis and are never measured.
_REST = {
    4: (0.10, 0.50, 0.0), 5: (-0.10, 0.50, 0.0),      # knees
    7: (0.10, 0.08, 0.0), 8: (-0.10, 0.08, 0.0),      # ankles
    16: (0.19, 1.40, 0.0), 17: (-0.19, 1.40, 0.0),    # shoulders
    18: (0.45, 1.40, 0.0), 19: (-0.45, 1.40, 0.0),    # elbows (T-pose)
    20: (0.70, 1.40, 0.0), 21: (-0.70, 1.40, 0.0),    # wrists
}


def _model(n_betas=4, seed=0):
    rng = np.random.default_rng(seed)
    J0 = np.tile([0.0, 0.95, 0.0], (NUM_BODY_JOINTS, 1)) + rng.normal(0, 0.01, (NUM_BODY_JOINTS, 3))
    for j, p in _REST.items():
        J0[j] = p
    S = rng.normal(0, 0.01, (NUM_BODY_JOINTS, 3, n_betas))     # ~1 cm per unit beta
    return J0, S


def _posed_sequence(J0, S, beta, T=40, seed=1, noise=0.0):
    """Rest joints at ``beta`` under a random rigid motion per frame (bone lengths kept)."""
    from scipy.spatial.transform import Rotation

    rng = np.random.default_rng(seed)
    rest = J0 + S @ beta
    out = np.empty((T, NUM_BODY_JOINTS, 3))
    for t in range(T):
        R = Rotation.random(random_state=rng.integers(1 << 30)).as_matrix()
        out[t] = rest @ R.T + rng.normal(0, 5.0, 3) + rng.normal(0, noise, rest.shape)
    return out


def _cfg(**kw):
    base = dict(n_betas=4, prior_sd=1.0, sd_floor_m=1e-4)
    base.update(kw)
    return ShapeFromBonesConfig(**base)


def test_recovers_known_betas_from_noiseless_bones():
    J0, S = _model()
    truth = np.array([1.2, -0.8, 0.5, 0.3])
    seq = _posed_sequence(J0, S, truth)
    cfg = _cfg(prior_sd=1e3)
    obs = observed_bone_lengths(seq, cfg)
    np.testing.assert_allclose(obs.length, model_bone_lengths(J0, S, truth), atol=1e-9)
    beta, rep = fit_betas_to_bones(J0, S, obs, cfg=cfg)
    np.testing.assert_allclose(beta, truth, atol=1e-3)
    assert rep["success"]
    for b in rep["bones"].values():
        assert abs(b["residual_after_m"]) < 1e-5


def test_outlier_frames_do_not_move_the_fit():
    J0, S = _model()
    truth = np.array([0.9, 0.4, -0.6, 0.2])
    seq = _posed_sequence(J0, S, truth, T=50, noise=0.002)
    rng = np.random.default_rng(7)
    bad = rng.choice(50, size=10, replace=False)                 # 20 % of frames
    seq[bad] += rng.normal(0, 0.3, (10, NUM_BODY_JOINTS, 3))     # wild triangulations
    seq[3, 7] = np.nan                                           # a missing ankle
    cfg = _cfg(prior_sd=1e3, sd_floor_m=0.002)
    obs = observed_bone_lengths(seq, cfg)
    assert obs.n[0] == 49                                        # l_shin skips the NaN frame
    np.testing.assert_allclose(obs.length, model_bone_lengths(J0, S, truth), atol=0.006)
    beta, _rep = fit_betas_to_bones(J0, S, obs, cfg=cfg)
    after = model_bone_lengths(J0, S, beta)
    np.testing.assert_allclose(after, model_bone_lengths(J0, S, truth), atol=0.006)
    # a plain mean over the same frames would be several centimetres off
    mean_shin = np.nanmean(np.linalg.norm(seq[:, 7] - seq[:, 4], axis=-1))
    assert abs(mean_shin - model_bone_lengths(J0, S, truth)[0]) > 0.02


def _stature_mesh(n_betas=4):
    """Two-vertex 'mesh' whose stature is 1.72 m + 0.098 m per unit beta0 (as SMPL-X neutral)."""
    vt = np.array([[0.0, 0.0, 0.0], [0.0, 1.72, 0.0]])
    sd = np.zeros((2, 3, n_betas))
    sd[1, 1, 0] = 0.098
    sd[1, 1, 1] = -0.01
    return vt, sd


def test_mesh_stature_matches_the_y_extent():
    vt, sd = _stature_mesh()
    assert mesh_stature(vt, sd, np.zeros(4)) == pytest.approx(1.72)
    assert mesh_stature(vt, sd, np.array([1.0, 0, 0, 0])) == pytest.approx(1.818)


def test_roster_stature_pulls_height_when_bones_are_uninformative():
    J0, S = _model()
    seq = _posed_sequence(J0, S, np.zeros(4), noise=0.5)        # half-metre noise: no information
    cfg = _cfg(sd_floor_m=0.01)
    obs = observed_bone_lengths(seq, cfg)
    assert np.all(obs.sd > 0.2)
    vt, sd = _stature_mesh()
    fn = stature_fn_from_mesh(vt, sd, 4)
    beta, rep = fit_betas_to_bones(J0, S, obs, height_m=1.95, stature_fn=fn, cfg=cfg)
    assert rep["stature_used"]
    assert rep["stature_before_m"] == pytest.approx(1.72)
    assert rep["stature_after_m"] == pytest.approx(1.95, abs=0.005)
    assert fn(beta) == pytest.approx(rep["stature_after_m"])


def test_prior_keeps_betas_small_without_evidence():
    J0, S = _model()
    seq = _posed_sequence(J0, S, np.array([3.0, -3.0, 3.0, -3.0]), noise=0.5)
    cfg = _cfg(sd_floor_m=0.01)
    beta, rep = fit_betas_to_bones(J0, S, observed_bone_lengths(seq, cfg), cfg=cfg)
    assert np.linalg.norm(beta) < 0.5                            # truth has norm 6
    assert not rep["stature_used"] and "stature_after_m" not in rep
    # the same prior does not swamp real evidence: steady bones move the fit most of the way
    steady = _posed_sequence(J0, S, np.array([3.0, -3.0, 3.0, -3.0]), noise=0.001)
    cfg2 = _cfg(sd_floor_m=0.002)
    beta2, _ = fit_betas_to_bones(J0, S, observed_bone_lengths(steady, cfg2), cfg=cfg2)
    assert np.linalg.norm(beta2 - [3.0, -3.0, 3.0, -3.0]) < 1.5


def test_too_few_frames_raises():
    J0, S = _model()
    seq = _posed_sequence(J0, S, np.zeros(4), T=5)
    with pytest.raises(ValueError, match="frames"):
        observed_bone_lengths(seq, _cfg())


def test_a_bone_short_of_frames_is_reported_unused():
    J0, S = _model()
    seq = _posed_sequence(J0, S, np.zeros(4), T=20)
    seq[3:, 21] = np.nan                                        # right wrist seen on 3 frames only
    cfg = _cfg()
    obs = observed_bone_lengths(seq, cfg)
    k = [n for n, *_ in BONES].index("r_forearm")
    assert not obs.usable[k] and obs.n[k] == 3
    _beta, rep = fit_betas_to_bones(J0, S, obs, cfg=cfg)
    assert rep["bones"]["r_forearm"]["used"] is False
    assert rep["bones"]["r_forearm"]["residual_after_m"] is None


def test_hip_bones_are_refused():
    seq = np.zeros((10, NUM_BODY_JOINTS, 3))
    with pytest.raises(ValueError, match="hip"):
        observed_bone_lengths(seq, ShapeFromBonesConfig(bones=(("l_thigh", 1, 4),)))


def test_linear_joint_model_matches_the_regressor():
    rng = np.random.default_rng(3)
    V, B = 50, 12
    Jr = rng.random((55, V))
    Jr /= Jr.sum(1, keepdims=True)
    vt = rng.normal(0, 0.5, (V, 3))
    sd = rng.normal(0, 0.01, (V, 3, B))
    J0, S = linear_joint_model(Jr, vt, sd, n_betas=10)
    assert J0.shape == (NUM_BODY_JOINTS, 3) and S.shape == (NUM_BODY_JOINTS, 3, 10)
    beta = rng.normal(0, 1, 10)
    expect = (Jr @ (vt + sd[..., :10] @ beta))[:NUM_BODY_JOINTS]
    np.testing.assert_allclose(J0 + S @ beta, expect, atol=1e-12)
    with pytest.raises(ValueError, match="shape directions"):
        linear_joint_model(Jr, vt, sd, n_betas=20)


def test_no_evidence_and_no_height_raises():
    J0, S = _model()
    k = len(BONES)
    empty = BoneObservations(bones=BONES, length=np.full(k, np.nan), sd=np.full(k, np.nan), n=np.zeros(k, int))
    with pytest.raises(ValueError, match="nothing to fit"):
        fit_betas_to_bones(J0, S, empty, cfg=_cfg())
