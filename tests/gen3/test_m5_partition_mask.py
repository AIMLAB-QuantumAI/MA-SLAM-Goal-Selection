"""M5m 영역 분할 마스크(``voronoi_mask``) 시험: R3와 같은 거리 정의, 서로소성, 폴백, 혼자인 로봇, 끄면 B0."""
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from sim2d.faults import AgentStatus
from sim2d_gen3.baselines import _Context
from sim2d_gen3.learn.assembly import assemble
from sim2d_gen3.learn.modules.m5_partition_mask import METRICS, VoronoiMask
from sim2d_gen3.learn.protocols import StepContext
from sim2d_gen3.learn.testing import (FakeEntry, FakeRegistry, assert_buffer_roundtrip, assert_deterministic,
                                      assert_info_class_honest, assert_mask_valid, assert_off_equals_b0,
                                      assert_policy_matches_b0, assert_state_roundtrip, make_collector, small_spec)

torch.set_num_threads(2)
ACTIVE = int(AgentStatus.ACTIVE)


def _fake_env(positions, comps, grid=None, h=24, w=24, window=9, status=None, grids=None):
    """R3 ``_Context``가 읽는 속성만 가진 가짜 환경. 기본 지도는 모두 자유(1), 마스크는 창 안 지도 칸 전체."""
    pos = np.asarray(positions, dtype=np.int64)
    n = len(pos)
    grid = np.ones((h, w), np.int8) if grid is None else grid
    plannings = grids if grids is not None else [grid.copy() for _ in range(n)]
    status = np.full(n, ACTIVE, np.int8) if status is None else np.asarray(status, np.int8)
    half = window // 2
    masks = np.zeros((n, window * window), bool)
    for i in range(n):
        for c in range(window * window):
            cy, cx = divmod(c, window)
            gx, gy = pos[i, 0] + cx - half, pos[i, 1] + cy - half
            masks[i, c] = 0 <= gx < w and 0 <= gy < h and plannings[i][gy, gx] == 1
    derived = SimpleNamespace(masks=masks, status=status)
    return SimpleNamespace(obs_mode="local", num_agents=n, local_window=window, agent_positions=pos,
                           frontier_min_gain=1, map_height=h, map_width=w, _ensure_derived=lambda: derived,
                           _group_planning=plannings, _agent_group=np.arange(n), _belief_ig=np.zeros((n, h, w), np.int16),
                           _comm_members=[np.asarray(c, dtype=np.int64) for c in comps]), masks


def _ctx(env, masks):
    n = masks.shape[0]
    return StepContext(env=env, obs=np.zeros((n, 5, env.local_window, env.local_window), np.float32), mask=masks,
                       aux=None, info={}, rng=np.random.default_rng(0), agent_active=np.ones(n, bool))


def _global(env, i, row):
    half = env.local_window // 2
    cy, cx = np.divmod(np.flatnonzero(row), env.local_window)
    gx = env.agent_positions[i, 0] + cx - half
    gy = env.agent_positions[i, 1] + cy - half
    return set(zip(gx.tolist(), gy.tolist()))


@pytest.mark.parametrize("metric", METRICS)
def test_disjoint_within_component(metric):
    env, masks = _fake_env([(5, 5), (9, 6), (7, 10), (20, 20)], comps=[[0, 1, 2], [3]])
    vm = VoronoiMask(metric=metric)
    out = assert_mask_valid(vm, _ctx(env, masks), masks)
    sets = [_global(env, i, out[i]) for i in range(4)]
    for a in range(3):
        for b in range(a + 1, 3):
            assert not sets[a] & sets[b], (a, b)
        assert (int(env.agent_positions[a, 0]), int(env.agent_positions[a, 1])) in sets[a]   # 자기 칸은 자기 영역
    np.testing.assert_array_equal(out[3], masks[3])     # 혼자인 로봇은 그대로
    assert vm.last["overlap_cells"] == 0 and vm.last["fallbacks"] == 0
    assert out[:3].sum() < masks[:3].sum()


def test_belief_path_owner_equals_r3_partition():
    """belief_path 소유자 = R3 ``_voronoi``의 분할 식(같은 _Context BFS, argmin, 낮은 인덱스 동점)."""
    grid = np.ones((24, 24), np.int8)
    grid[3:20, 12] = -1                                  # 벽: 경로 거리와 유클리드가 갈린다
    env, masks = _fake_env([(9, 8), (14, 8), (9, 14)], comps=[[0, 1, 2]], grid=grid)
    view = _Context(env, True)
    vm = VoronoiMask(metric="belief_path")
    comp = view.components[0]
    big = np.iinfo(np.int32).max
    for i in comp:
        i = int(i)
        stack = []
        for j in comp:
            dj = view.bfs(i, int(view.pos[j, 0]), int(view.pos[j, 1]))
            stack.append(np.where(dj >= 0, dj, big))
        r3_owner = comp[np.argmin(np.stack(stack), axis=0)]          # baselines._voronoi와 같은 식
        ys, xs = np.nonzero(grid == 1)
        np.testing.assert_array_equal(vm.owners(view, i, comp, xs, ys), r3_owner[ys, xs])
    out_path = vm(masks.copy(), _ctx(env, masks))
    out_euc = VoronoiMask(metric="euclidean")(masks.copy(), _ctx(env, masks))
    assert not np.array_equal(out_path, out_euc)        # 벽 때문에 두 척도의 분할이 다르다


def test_fallback_keeps_original_row():
    env, masks = _fake_env([(5, 5), (9, 5)], comps=[[0, 1]])
    custom = np.zeros_like(masks)
    # 로봇 0에게 로봇 1 쪽 칸만 허용: 자기 영역에 후보가 없다 -> 원래 행 유지, 폴백 1회
    half = env.local_window // 2
    for gx in (8, 9):                                    # 창 안(cx <= 8), 로봇 1이 더 가깝다
        custom[0, (5 - 5 + half) * env.local_window + (gx - 5 + half)] = True
    custom[1] = masks[1]
    vm = VoronoiMask(metric="euclidean")
    out = assert_mask_valid(vm, _ctx(env, custom), custom)
    np.testing.assert_array_equal(out[0], custom[0])
    assert vm.last["fallbacks"] == 1 and vm.fallbacks == 1
    assert out[0].any() and out[1].any()


def test_inactive_and_disabled_unchanged():
    status = [ACTIVE, int(AgentStatus.ACTUATOR_FAILED), ACTIVE]
    env, masks = _fake_env([(5, 5), (8, 5), (40 % 24, 20)], comps=[[0, 1], [2]], status=status)
    out = VoronoiMask()(masks.copy(), _ctx(env, masks))
    np.testing.assert_array_equal(out, masks)           # 성분 {0,1}의 활성 로봇은 0 하나뿐: 혼자로 취급
    out2 = VoronoiMask(enabled=False)(masks.copy(), _ctx(env, masks))
    np.testing.assert_array_equal(out2, masks)


def test_rejects_non_cell_action_space():
    env, masks = _fake_env([(5, 5), (8, 5)], comps=[[0, 1]])
    with pytest.raises(NotImplementedError):
        VoronoiMask()(masks[:, :10].copy(), _ctx(env, masks[:, :10]))
    with pytest.raises(ValueError):
        VoronoiMask(metric="manhattan")


def _reg(**kwargs):
    return FakeRegistry([FakeEntry("voronoi_mask", "mask_modifiers", VoronoiMask, factory_kwargs=kwargs)])


def test_off_equals_b0():
    assert_off_equals_b0({"mask_modifiers": []}, registry=_reg())


@pytest.mark.parametrize("metric", METRICS)
def test_in_real_environment(metric):
    # 몰려 출발(clustered)해야 작은 설정에서도 같은 성분에 둘 이상이 있다(무작위 출발은 3대가 서로 닿지 않을 수 있음)
    col, policy, bundle, layout, cfg, factory = make_collector(small_spec(**{"team.spawn_mode": "clustered"}),
                                                               registry=_reg(metric=metric), rollout_steps=4,
                                                               method={"mask_modifiers": ["voronoi_mask"]})
    try:
        vm = bundle.mask_modifiers[0]
        buf, *_ = col.collect()
        assert_mask_valid(vm, col._ctx(), np.asarray(col.info["action_mask"], bool))
        masks = buf.stack("mask")
        assert masks.any(axis=-1).all()
        assert vm.robot_decisions > 0                          # 같은 성분에 둘 이상인 결정이 실제로 있었다(공허한 시험 아님)
        assert col.stats.get("mask_reverts", 0) == 0          # 모듈이 스스로 폴백하므로 코어 안전장치가 쓰이지 않는다
        assert_buffer_roundtrip(policy, layout, buf)
        assert_policy_matches_b0(policy, seed=7)               # 마스크 수정기는 정책 파라미터를 바꾸지 않는다
        assert_info_class_honest(bundle, col.pending)
        if metric == "euclidean":
            assert vm.overlap_cells == 0
        assert_state_roundtrip(vm)
    finally:
        factory.close()


def test_determinism_and_registry():
    def run():
        col, *_r, fac = make_collector(registry=_reg(), rollout_steps=3, method={"mask_modifiers": ["voronoi_mask"]})
        try:
            buf, last, _a, _ro = col.collect()
            return {"mask": buf.stack("mask"), "actions": buf.stack("actions"), "last": last}
        finally:
            fac.close()
    assert_deterministic(run)
    from sim2d_gen3.experiment import registry
    e = registry.get_module("voronoi_mask")
    assert e.status == "implemented" and e.info_class == "self" and registry.resolve("voronoi_mask") is VoronoiMask
    assert assemble({"mask_modifiers": ["voronoi_mask"]}).info_class == "self"
