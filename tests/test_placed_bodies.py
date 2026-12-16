"""play_timeline.placed_bodies: the batched SMPL-X forward 05k draws a frame with gives every body exactly what
placed_body gives it, one at a time, with one model call per batch."""
from types import SimpleNamespace

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from nfl_gsplat.render import timeline as tlm  # noqa: E402
from nfl_gsplat.render.play_timeline import placed_bodies, placed_body  # noqa: E402

_DEFAULTS = {"transl": 3, "jaw_pose": 3, "leye_pose": 3, "reye_pose": 3, "left_hand_pose": 45,
             "right_hand_pose": 45, "expression": 10}


class FakeSMPLX:
    """SMPL-X's call as placed_body uses it: per-sample betas / body_pose / global_orient, and every input it is
    not given taken from the model's own batch-1 parameter (non-zero here, so a batch filled with zeros instead
    would show). Like smplx, every per-sample input must be at the one batch size. The vertices depend on every
    input of their own sample only (a non-linear pose term, so a mixed-up row cannot cancel); the joints are a
    fixed regressor of the vertices, as in SMPL-X."""

    def __init__(self, n_verts=40, n_joints=55, seed=0, default_batch=1):
        g = torch.Generator().manual_seed(seed)
        self.num_betas = 10
        self.num_expression_coeffs = 10
        self.template = torch.randn(n_verts, 3, generator=g)
        self.shape_dirs = torch.randn(10, n_verts * 3, generator=g) * 0.1
        self.pose_dirs = torch.randn(63, n_verts * 3, generator=g) * 0.1
        self.orient_dirs = torch.randn(3, n_verts * 3, generator=g) * 0.2
        self.extra_dirs = {k: torch.randn(d, n_verts * 3, generator=g) * 0.05 for k, d in _DEFAULTS.items() if k != "transl"}
        self.regressor = torch.rand(n_joints, n_verts, generator=g)
        self.regressor /= self.regressor.sum(1, keepdim=True)
        for k, d in _DEFAULTS.items():
            setattr(self, k, torch.nn.Parameter(torch.randn(default_batch, d, generator=g) * 0.3))
        self.calls = []

    def __call__(self, betas=None, body_pose=None, global_orient=None, **kw):
        unknown = set(kw) - set(_DEFAULTS)
        assert not unknown, f"unexpected inputs {unknown}"
        inp = {k: (kw[k] if kw.get(k) is not None else getattr(self, k)) for k in _DEFAULTS}
        sizes = {betas.shape[0], body_pose.shape[0], global_orient.shape[0]} | {v.shape[0] for v in inp.values()}
        assert len(sizes) == 1, f"inputs at different batch sizes {sizes}"
        n = betas.shape[0]
        self.calls.append(n)
        assert betas.dtype == body_pose.dtype == global_orient.dtype == torch.float32
        off = betas @ self.shape_dirs + torch.sin(body_pose) @ self.pose_dirs + torch.cos(global_orient) @ self.orient_dirs
        for k, dirs in self.extra_dirs.items():
            off = off + inp[k] @ dirs
        V = self.template[None] + off.reshape(n, -1, 3) + inp["transl"][:, None, :]
        J = torch.einsum("jv,bvc->bjc", self.regressor, V)
        return SimpleNamespace(vertices=V, joints=J)


def _states(n, seed=1):
    rng = np.random.default_rng(seed)
    return [tlm.PlayerState(pid=i, xy=rng.uniform(-40, 40, 2), body_pose=rng.normal(0, 0.4, (21, 3)),
                            global_orient=rng.normal(0, 0.8, 3), betas=rng.normal(0, 1.0, 10), source="fused")
            for i in range(n)]


def _compare(got, want, atol):
    assert len(got) == len(want)
    for (gv, gj), (wv, wj) in zip(got, want):
        assert gv.dtype == wv.dtype == np.float64 and gj.dtype == wj.dtype == np.float64
        assert gv.shape == wv.shape and gj.shape == wj.shape
        if atol == 0:
            assert np.array_equal(gv, wv) and np.array_equal(gj, wj)
        else:
            np.testing.assert_allclose(gv, wv, rtol=0, atol=atol)
            np.testing.assert_allclose(gj, wj, rtol=0, atol=atol)


def test_batch_one_is_placed_body_bit_for_bit():
    """--body-batch 1 is the old path exactly: the model's own defaults, passed explicitly, are what it used."""
    model = FakeSMPLX()
    states = _states(7)
    _compare(placed_bodies(states, model, batch=1), [placed_body(s, model) for s in states], atol=0)


@pytest.mark.parametrize("batch", [3, 7, 64])
def test_placed_bodies_is_placed_body_for_every_state(batch):
    """A batch of several goes through a float32 matrix product (gemm, not gemv), which rounds differently in the
    last bits: the bodies agree to float32 rounding, far under a micrometre, not bit for bit."""
    model = FakeSMPLX()
    states = _states(7)
    _compare(placed_bodies(states, model, batch=batch), [placed_body(s, model) for s in states], atol=5e-6)


def test_a_row_mix_up_would_show():
    """The tolerance above is far tighter than what a body given another's inputs or a zero default would be off by."""
    model = FakeSMPLX()
    a, b = _states(2)
    va = placed_body(a, model)[0]
    vb_as_a = placed_body(tlm.PlayerState(pid=a.pid, xy=a.xy, body_pose=b.body_pose, global_orient=a.global_orient,
                                          betas=a.betas, source="fused"), model)[0]
    assert np.abs(va - vb_as_a).max() > 1e-2
    model.jaw_pose = torch.nn.Parameter(torch.zeros(1, 3))
    assert np.abs(placed_body(a, model)[0] - va).max() > 1e-3


def test_placed_bodies_places_the_pelvis_over_xy_and_the_feet_on_the_turf():
    model = FakeSMPLX()
    states = _states(5, seed=3)
    for s, (v, j) in zip(states, placed_bodies(states, model, batch=2)):
        np.testing.assert_allclose(j[0, :2], s.xy, atol=1e-9)
        assert abs(v[:, 2].min()) < 1e-9


def test_one_model_call_per_batch():
    model = FakeSMPLX()
    placed_bodies(_states(22), model)                       # a frame's worth: one call at the default batch
    assert model.calls == [22]
    model.calls.clear()
    placed_bodies(_states(10), model, batch=4)
    assert model.calls == [4, 4, 2]


def test_no_states_no_call():
    model = FakeSMPLX()
    assert placed_bodies([], model) == []
    assert model.calls == []


def test_a_bad_batch_or_a_batched_model_fails_loudly():
    with pytest.raises(ValueError, match="batch"):
        placed_bodies(_states(2), FakeSMPLX(), batch=0)
    with pytest.raises(ValueError, match="batch-1 model"):
        placed_bodies(_states(2), FakeSMPLX(default_batch=2))
