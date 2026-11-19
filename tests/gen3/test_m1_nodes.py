"""M1(frontier 노드 + 노드 어텐션 정책 + 노드 코덱) 계약 시험. CPU, 시험당 60초 이내."""
from __future__ import annotations

import io
import math

import numpy as np
import pytest
import torch

from sim2d_gen3.learn import state_io
from sim2d_gen3.learn.assembly import B0_METHOD, assemble, batch_layout, build_policy
from sim2d_gen3.learn.modules.m1_nodes import (N_NODE_FEATURES, FrontierNodes, NodeAttentionPolicy, NodeCodec,
                                               NodeParams, b0_param_count, compute_nodes, node_policy_param_count,
                                               resolve_node_params)
from sim2d_gen3.learn.policies import count_trainable
from sim2d_gen3.learn.protocols import StepContext
from sim2d_gen3.learn.testing import (FakeEntry, FakeRegistry, assert_buffer_roundtrip, assert_deterministic,
                                      assert_info_class_honest, assert_off_equals_b0, assert_state_roundtrip,
                                      make_collector, small_spec)

M1_METHOD = {"observation": ["frontier_nodes"], "policy": "node_attention", "decoder": "node_codec"}


def m1_registry() -> FakeRegistry:
    return FakeRegistry([FakeEntry("frontier_nodes", "observation", FrontierNodes),
                         FakeEntry("node_attention", "policy", NodeAttentionPolicy),
                         FakeEntry("node_codec", "decoder", NodeCodec)])


# ---------------------------------------------------------------------------------------------------- synthetic
def _window(w: int = 9):
    """창 하나: 왼쪽 절반 알려진 자유, 오른쪽 절반 미지, 맨 윗줄 장애물. 마스크는 자유 칸 전체."""
    obs = np.zeros((1, 5, w, w), dtype=np.float32)
    obs[0, 1, :, : w // 2 + 1] = 1.0
    obs[0, 0, 0, :] = 1.0
    obs[0, 1, 0, :] = 0.0
    obs[0, 2, w // 2, w // 2] = 1.0
    mask = (obs[0, 1] > 0.5).reshape(1, -1)
    return obs, mask


def _ctx(obs, mask, env=None):
    return StepContext(env=env, obs=obs, mask=mask, aux=None, info={"action_mask": mask},
                       rng=np.random.default_rng(0))


def test_frontier_nodes_definition_on_a_synthetic_window():
    obs, mask = _window(9)
    ns = compute_nodes(obs, mask, NodeParams(tile_size=0))
    # frontier cells: the free column x=4 (rows 1..8) borders the unknown half -> one 8-connected piece
    assert ns.n_raw[0] == 1 and ns.exists[0].sum() == 1 and not ns.fallback[0]
    rep = int(ns.cells[0, 0])
    assert rep % 9 == 4 and mask[0, rep]
    f = ns.features[0, 0]
    assert f.shape == (N_NODE_FEATURES,)
    assert f[7] == 1.0                                  # is_frontier
    assert f[8] == 1.0                                  # the centre (4, 4) is the piece centroid cell
    assert f[0] == 0.0 and f[2] == 0.0
    # tiles split the column: 9 rows, tile 3 -> rows 1-2, 3-5, 6-8 -> 3 pieces
    ns3 = compute_nodes(obs, mask, NodeParams(tile_size=3))
    assert ns3.n_raw[0] == 3
    assert all(mask[0, c] for c in ns3.cells[0, ns3.exists[0]])
    # priority: larger piece first (rows 3-5 and 6-8 have 3 cells, rows 1-2 has 2)
    sizes = np.exp(ns3.features[0, ns3.exists[0], 4] * math.log(1 + 81)) - 1
    assert np.all(np.diff(np.round(sizes)) <= 0)


def test_truncation_to_k_keeps_the_priority_order():
    obs, mask = _window(15)
    full = compute_nodes(obs, mask, NodeParams(tile_size=2, max_nodes=32))
    cut = compute_nodes(obs, mask, NodeParams(tile_size=2, max_nodes=3))
    assert full.n_raw[0] > 3 and cut.exists[0].sum() == 3
    assert np.array_equal(cut.cells[0], full.cells[0, :3])
    assert np.array_equal(cut.features[0], full.features[0, :3])


def test_fallback_when_no_frontier_and_single_or_no_candidate():
    w = 9
    obs = np.zeros((3, 5, w, w), dtype=np.float32)
    obs[:, 1] = 1.0                                     # all known free: no frontier anywhere
    mask = np.zeros((3, w * w), dtype=bool)
    mask[0, 10] = True                                  # robot 0: one env-valid cell (the env's fallback goal)
    mask[1, [3, 4, 5, 70]] = True                       # robot 1: a few valid cells, none on a frontier
    # robot 2: no valid cell at all (never produced by the env kernel; must stay safe)
    ns = compute_nodes(obs, mask, NodeParams())
    assert ns.fallback[0] and ns.fallback[1]
    assert ns.exists[0].sum() == 1 and ns.cells[0, 0] == 10 and ns.features[0, 0, 7] == 0.0
    assert set(ns.cells[1, ns.exists[1]]) <= {3, 4, 5, 70} and ns.exists[1].sum() == 2
    assert ns.exists[2].sum() == 0 and (ns.cells[2] == -1).all()
    codec = NodeCodec()
    ctx = _ctx(obs, mask)
    m = codec.mask(ctx)
    assert m.shape == (3, 32) and m[0].sum() == 1 and not m[2].any()
    out = codec.decode(np.array([0, 1, 0]), ctx)
    assert out[0] == 10 and mask[1, out[1]] and out[2] == 0     # robot 2: B0's rule (masked row opens cell 0)
    # the policy opens node 0 for a row without nodes (same rule as policies._masked)
    pol = NodeAttentionPolicy(9, 9, 16, 0, d_model=16)
    batch = {"obs": torch.as_tensor(obs), "mask": torch.as_tensor(m),
             "extras": {f"frontier_nodes.{k}": torch.as_tensor(v) for k, v in
                        (("features", ns.features), ("cells", ns.cells), ("exists", ns.exists))}}
    logits, value = pol(batch)
    assert torch.isfinite(value).all()
    assert int(torch.argmax(logits[2])) == 0 and int(torch.argmax(logits[0])) == 0


def test_features_read_only_observation_channels_0_1_3_and_the_mask():
    obs, mask = _window(11)
    base = compute_nodes(obs, mask)
    other = obs.copy()
    other[:, 2] = np.random.default_rng(1).random(other[:, 2].shape)    # self channel
    other[:, 4] = 0.77                                                  # agent id channel
    again = compute_nodes(other, mask)
    for a, b in zip((base.cells, base.exists, base.features), (again.cells, again.exists, again.features)):
        assert np.array_equal(a, b)
    # a teammate shown in channel 3 changes only the teammate distance feature
    mate = obs.copy()
    mate[0, 3, 2, 2] = 1.0
    m = compute_nodes(mate, mask)
    assert np.array_equal(m.cells, base.cells)
    assert not np.allclose(m.features[..., 6], base.features[..., 6])
    assert np.array_equal(np.delete(m.features, 6, axis=2), np.delete(base.features, 6, axis=2))
    # the module never touches ctx.env (an object that raises on any attribute access)
    class Trap:
        def __getattr__(self, item):
            raise AssertionError(f"module read env.{item}")
    out = FrontierNodes().build(_ctx(obs, mask, env=Trap()))
    assert set(out) == {"frontier_nodes.features", "frontier_nodes.cells", "frontier_nodes.exists"}


def test_window_and_team_size_variations():
    for w in (7, 15, 33):
        obs, mask = _window(w)
        obs = np.repeat(obs, 5, axis=0)
        mask = np.repeat(mask, 5, axis=0)
        ns = compute_nodes(obs, mask)
        assert ns.cells.shape == (5, 32) and ns.features.shape == (5, 32, N_NODE_FEATURES)
        for i in range(5):
            assert mask[i, ns.cells[i, ns.exists[i]]].all()
        pol = NodeAttentionPolicy(w, w, 16, 0, d_model=32)
        batch = {"obs": torch.as_tensor(obs), "mask": torch.as_tensor(ns.exists),
                 "extras": {f"frontier_nodes.{k}": torch.as_tensor(v) for k, v in
                            (("features", ns.features), ("cells", ns.cells), ("exists", ns.exists))}}
        logits, value = pol(batch)
        assert logits.shape == (5, 32) and value.shape == (5,)


def test_node_params_resolution_and_codec_agreement():
    ctx = {"method": {"module_options": {"frontier_nodes": {"max_nodes": 16, "tile_size": 4}}}}
    assert resolve_node_params(ctx) == NodeParams(max_nodes=16, tile_size=4)
    assert resolve_node_params(ctx, max_nodes=8).max_nodes == 8
    with pytest.raises(ValueError):
        resolve_node_params({"method": {"module_options": {"frontier_nodes": {"k": 3}}}})
    fn, codec = FrontierNodes(context=ctx), NodeCodec(context=ctx)
    assert fn.params == codec.params
    obs, mask = _window(15)
    c = _ctx(obs, mask)
    assert codec.n_actions(c) == 16
    out = fn.build(c)
    assert np.array_equal(codec.mask(c), out["frontier_nodes.exists"])
    acts = np.array([int(np.flatnonzero(out["frontier_nodes.exists"][0])[-1])])
    assert codec.decode(acts, c)[0] == out["frontier_nodes.cells"][0, acts[0]]
    # encode: a representative cell maps back to its own node
    assert codec.encode(codec.decode(acts, c), c)[0] == acts[0]


# ---------------------------------------------------------------------------------------------------- policy
def _random_nodes(b=6, k=12, seed=0, extra=0, w=15):
    g = np.random.default_rng(seed)
    feats = g.random((b, k, N_NODE_FEATURES)).astype(np.float32)
    exists = g.random((b, k)) > 0.3
    exists[:, 0] = True
    cells = np.where(exists, g.integers(0, w * w, size=(b, k)), -1)
    obs = torch.rand((b, 5 + extra, w, w), generator=torch.Generator().manual_seed(seed))
    return {"obs": obs, "mask": torch.as_tensor(exists), "aux": torch.rand((b, 46)),
            "extras": {"frontier_nodes.features": torch.as_tensor(feats),
                       "frontier_nodes.cells": torch.as_tensor(cells).long(),
                       "frontier_nodes.exists": torch.as_tensor(exists)}}


def _permute(batch, perm):
    out = dict(batch, mask=batch["mask"][:, perm], extras={k: v[:, perm] for k, v in batch["extras"].items()})
    return out


@pytest.mark.parametrize("extra,use_map", [(0, False), (2, True)])
def test_policy_is_equivariant_to_node_order(extra, use_map):
    torch.manual_seed(3)
    pol = NodeAttentionPolicy(15, 15, 16, 46, extra_channels=extra, use_map_context=use_map, d_model=32)
    for p in pol.parameters():                          # move off the near-uniform start so the test has teeth
        p.data.add_(0.05 * torch.randn_like(p))
    batch = _random_nodes(extra=extra)
    perm = torch.as_tensor(np.random.default_rng(5).permutation(12))
    with torch.no_grad():
        l1, v1 = pol(batch)
        l2, v2 = pol(_permute(batch, perm))
    ok = batch["mask"]
    # equal up to float summation order (the torch thread count set by other tests changes the reduction order)
    assert torch.allclose(l1[:, perm][ok[:, perm]], l2[ok[:, perm]], atol=1e-4, rtol=1e-5)
    assert torch.allclose(v1, v2, atol=1e-4, rtol=1e-5)
    assert float(l1[ok].std()) > 1e-2                   # the logits are not all equal (a real test of the order)


def test_initial_logits_are_near_uniform_and_value_init_follows_b0():
    torch.manual_seed(0)
    pol = NodeAttentionPolicy(33, 33, 96, 46)
    batch = _random_nodes(b=32, k=32, w=33)
    with torch.no_grad():
        logits, _ = pol(batch)
    ent = torch.distributions.Categorical(logits=logits).entropy()
    n = batch["mask"].sum(1).double()
    assert float((ent / torch.log(n)).min()) > 0.999
    assert torch.equal(pol.value_out.bias, torch.zeros(1))
    w = pol.value_out.weight
    assert torch.allclose(w.norm(), torch.tensor(1.0), atol=1e-5)       # orthogonal, gain 1.0, one row


def test_parameter_count_matches_b0_scale_and_formula():
    pol = NodeAttentionPolicy(33, 33, 96, 46)
    own = count_trainable(pol)
    assert own == node_policy_param_count(pol.d_model, n_layers=2, ff_mult=4, in_features=N_NODE_FEATURES, aux_dim=46)
    ratio = own / b0_param_count(33, 33, 96, 46)
    assert 0.5 < ratio < 2.0, ratio                     # F6
    assert pol.d_model % 4 == 0


def test_map_context_and_critic_path_start_from_the_plain_function():
    batch = _random_nodes(extra=0)
    torch.manual_seed(11)
    plain = NodeAttentionPolicy(15, 15, 16, 46, d_model=32)
    torch.manual_seed(11)
    ctx_on = NodeAttentionPolicy(15, 15, 16, 46, d_model=32, use_map_context=True)
    torch.manual_seed(11)
    critic = NodeAttentionPolicy(15, 15, 16, 46, d_model=32, critic_extra_channels=3)
    with torch.no_grad():
        lp, vp = plain(batch)
        lc, vc = ctx_on(batch)
        la = critic.actor_logits(batch)
        with pytest.raises(ValueError):
            critic(batch)
        lcr, vcr = critic(dict(batch, critic_obs=torch.rand((6, 3, 15, 15))))
    assert torch.equal(lp, lc) and torch.equal(vp, vc)
    assert torch.equal(lp, la) and torch.equal(lp, lcr) and torch.allclose(vp, vcr)


# ---------------------------------------------------------------------------------------------------- contract
def test_off_equals_b0_and_assembly():
    reg = m1_registry()
    assert assert_off_equals_b0(dict(B0_METHOD), registry=reg) == 0.0
    bundle = assemble(M1_METHOD, reg)
    assert bundle.info_class == "self" and bundle.extra_channels == 0 and not bundle.is_b0
    layout = batch_layout(bundle)
    assert layout.concat_keys == [] and layout.aux_keys == []
    pol = build_policy(bundle, map_width=33, map_height=33, hidden_dim=96, env_aux_dim=46)
    assert isinstance(pol, NodeAttentionPolicy) and pol.aux_dim == 46


def _collect(n_robots=3, seed=7):
    spec = small_spec(**{"team.n_robots": n_robots})
    col, policy, bundle, layout, cfg, factory = make_collector(spec, registry=m1_registry(), method=M1_METHOD,
                                                               seed=seed)
    try:
        buf, last_values, last_active, roll = col.collect()
    finally:
        factory.close()
    return col, policy, bundle, layout, buf


@pytest.mark.parametrize("n_robots", [2, 4])
def test_collect_buffer_roundtrip_mask_and_info_class(n_robots):
    col, policy, bundle, layout, buf = _collect(n_robots)
    assert {"frontier_nodes.features", "frontier_nodes.cells", "frontier_nodes.exists"} <= set(buf.keys())
    mask = buf.stack("mask")
    exists = buf.stack("frontier_nodes.exists")
    assert mask.shape[1:] == (n_robots, 32)
    assert mask.any(axis=2).all()                       # every robot has at least one node at every step
    assert np.array_equal(mask, exists)
    acts = buf.stack("actions")
    assert np.take_along_axis(mask, acts[..., None], axis=2).all()
    assert_info_class_honest(bundle, col.pending)
    assert assert_buffer_roundtrip(policy, layout, buf) <= 1e-5
    # the decoded cell of every recorded action is the stored representative, and it is env-valid (history)
    cells = buf.stack("frontier_nodes.cells")
    chosen = np.take_along_axis(cells, acts[..., None], axis=2)[..., 0]
    assert not any(buf.dones), "small_spec: the 4-decision rollout ends before the 6-step episode limit"
    assert np.array_equal(chosen, np.stack(col.history))


def test_decoded_cells_are_env_valid_and_match_build():
    spec = small_spec(**{"team.n_robots": 4})
    col, policy, bundle, layout, cfg, factory = make_collector(spec, registry=m1_registry(), method=M1_METHOD)
    try:
        col.start_episode()
        codec = bundle.codec
        for _ in range(3):
            ctx = col._ctx()
            arrays = col.pending
            env_mask = np.asarray(col.info["action_mask"], dtype=bool)
            for a in range(32):
                acts = np.full(env_mask.shape[0], a)
                ok = arrays["frontier_nodes.exists"][:, a]
                cells = codec.decode(acts, ctx)
                assert env_mask[np.arange(len(cells))[ok], cells[ok]].all()
                assert np.array_equal(cells[ok], arrays["frontier_nodes.cells"][ok, a])
            col.rollout_steps = 1                      # advance one decision with the collector itself
            col.collect()
    finally:
        factory.close()


def test_determinism_with_the_same_seed():
    def run():
        _c, _p, _b, _l, buf = _collect(3, seed=13)
        return {k: buf.stack(k) for k in buf.keys()}
    assert_deterministic(run)


def test_module_state_and_checkpoint_roundtrip():
    for m in (FrontierNodes(), NodeCodec()):
        assert_state_roundtrip(m)
    torch.manual_seed(2)
    pol = NodeAttentionPolicy(33, 33, 96, 46)
    buf = io.BytesIO()
    torch.save({"model": pol.state_dict(), "config": state_io.serialize(pol.config())}, buf)
    buf.seek(0)
    payload = torch.load(buf, weights_only=True)
    cfg = state_io.deserialize(payload["config"])
    again = NodeAttentionPolicy(**{k: cfg[k] for k in ("map_width", "map_height", "hidden_dim", "aux_dim",
                                                       "extra_channels", "critic_extra_channels", "d_model",
                                                       "n_layers", "n_heads", "ff_mult", "logit_clip",
                                                       "use_map_context", "max_nodes")})
    again.load_state_dict(payload["model"])
    batch = _random_nodes(b=4, k=32, w=33)
    with torch.no_grad():
        a, va = pol(batch)
        b, vb = again(batch)
    assert torch.equal(a, b) and torch.equal(va, vb)


def test_real_registry_and_preset_assemble_m1():
    from sim2d_gen3.experiment import registry
    from sim2d_gen3.experiment.spec import ExperimentSpec
    for name, cls in (("frontier_nodes", FrontierNodes), ("node_attention", NodeAttentionPolicy),
                      ("node_codec", NodeCodec)):
        e = registry.get_module(name)
        assert e.status == "implemented" and e.info_class == "self"
        assert registry.resolve(name) is cls
    spec = ExperimentSpec.preset("m1_nodes")
    bundle = assemble(spec.to_dict()["method"])
    assert isinstance(bundle.codec, NodeCodec) and [type(m) for m in bundle.observation] == [FrontierNodes]
    assert bundle.policy_factory is NodeAttentionPolicy and bundle.info_class == "self"
