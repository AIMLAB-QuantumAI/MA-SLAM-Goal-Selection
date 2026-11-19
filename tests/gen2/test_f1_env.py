"""F1 X305 통합 시험: Gen2Env의 링크 상태 주입 순서와 그래프 출처.

확인하는 계약(env.py 모듈 설명의 "시계와 순서 규약"):
1. 연결 그래프는 링크 모형의 ``LinkState.adjacency``다. 원본 거리 원판(``sim2d.comm.comm_graph``)은 한 번도 계산하지
   않으므로 "원판 ∩ 링크" 교집합이 될 수 없다(comm_graph를 호출하면 실패하도록 바꿔 놓고 reset·step을 돈다).
2. 부모의 ``_transport_share``는 호출되지 않는다(원본처럼 매 _share마다 adjacency를 원판으로 다시 쓰지 않는다).
3. 능력 마스크(radio endpoint, SHUTDOWN)는 링크 상태에 먼저 적용된 뒤 ``set_link_state``로 들어가므로, 주입이
   마스크를 지우지 않는다: ``transport.adjacency == link.adjacency & keep & keep.T``.
"""
from dataclasses import replace

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d.component_maps import _CAP_ENDPOINT, ComponentMapEnv
from sim2d.faults import FaultConfig, FaultInjector
from sim2d_gen2.env import Gen2Env
from sim2d_gen2.link_profiles import get_profile

SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)


def _profile(range_m):
    p = get_profile("legacy_equivalent")
    return replace(p, hard_range_m=float(range_m), provenance={**p.provenance, "legacy_range_m": float(range_m)})


def _stay(env):
    h = env.local_window // 2
    return [(h, h)] * env.num_agents


def _spread(env, gap=6):
    """Move the robots onto free cells at least ``gap`` cells apart (pairwise) and force a rebuild."""
    free = np.argwhere(env.gt_map != -1)
    chosen = []
    for y, x in free:
        if all(abs(int(x)-cx)+abs(int(y)-cy) >= gap for cx, cy in chosen):
            chosen.append((int(x), int(y)))
        if len(chosen) == env.num_agents:
            break
    assert len(chosen) == env.num_agents
    env.agent_positions[:] = np.array(chosen, dtype=env.agent_positions.dtype)
    env._derived = None
    return np.array(chosen)


@pytest.fixture
def no_disc(monkeypatch):
    calls = {"comm_graph": 0, "transport_share": 0}

    def boom(*a, **k):
        calls["comm_graph"] += 1
        raise AssertionError("the distance-disc graph must not be computed in Gen2Env")

    def share(*a, **k):
        calls["transport_share"] += 1
        raise AssertionError("ComponentMapEnv._transport_share must not run in Gen2Env")

    monkeypatch.setattr(_comm, "comm_graph", boom)
    monkeypatch.setattr(ComponentMapEnv, "_transport_share", share)
    return calls


def test_graph_is_the_link_graph_not_disc_intersection(no_disc):
    """comm_range = 1 cell (the disc would cut every pair placed >= 6 cells apart), link range 100 m (joins them)."""
    env = Gen2Env(num_agents=3, link_profile=_profile(100.0), comm_config=_comm.CommConfig(enabled=True, comm_range=1.0),
                  **SMALL)
    env.reset(seed=0)
    pos = _spread(env)
    env.step(_stay(env))
    assert np.array_equal(env.agent_positions, pos)
    off = ~np.eye(3, dtype=bool)
    assert env._gen2_wire_state.adjacency[off].all()
    assert np.array_equal(env._transport.adjacency, env._gen2_wire_state.adjacency)
    assert len(env._comm_members) == 1
    assert no_disc == {"comm_graph": 0, "transport_share": 0}


def test_short_link_cuts_pairs_the_disc_would_join(no_disc):
    env = Gen2Env(num_agents=3, link_profile=_profile(1.0), comm_config=_comm.CommConfig(enabled=True, comm_range=200.0),
                  **SMALL)
    env.reset(seed=0)
    _spread(env)
    env.step(_stay(env))
    assert not env._transport.adjacency.any()
    assert len(env._comm_members) == 3


@pytest.mark.parametrize("how", ["endpoint_override", "shutdown"])
def test_capability_mask_survives_link_state_injection(no_disc, how):
    env = Gen2Env(num_agents=3, link_profile=_profile(100.0), **SMALL)
    env.reset(seed=0)
    _spread(env)
    if how == "endpoint_override":
        if env._faults is None:
            env._faults = FaultInjector(FaultConfig(enabled=False), env.num_agents, np.random.default_rng(0))
        env._faults.set_capability_override(1, radio_endpoint_enabled=False)
        assert not env._capability_table()[1, _CAP_ENDPOINT]
    else:
        env.inject_fault(1, "shutdown")
    sent_before = env._sent_upto.copy()
    for _ in range(2):
        env.step(_stay(env))
    link = env._gen2_link_state(env.agent_positions, env.transport_clock_s)     # same time: geometry only
    assert link.adjacency[0, 1] and link.adjacency[1, 2]                         # the link itself is up
    keep = np.array([True, False, True])
    expected = link.adjacency & keep[:, None] & keep[None, :]
    assert np.array_equal(env._transport.adjacency, expected)
    assert not env._transport.adjacency[1].any() and not env._transport.adjacency[:, 1].any()
    assert env._transport.adjacency[0, 2]
    # nothing new was handed to or from robot 1 after the mask; the others keep exchanging
    assert np.array_equal(env._sent_upto[1], sent_before[1]) and np.array_equal(env._sent_upto[:, 1], sent_before[:, 1])
    assert no_disc == {"comm_graph": 0, "transport_share": 0}


def test_wire_state_is_refreshed_at_every_micro_step_close():
    """The order of the close: advance -> deliver -> link update at t -> set_link_state -> enqueue. After a decision the
    wire state carries the clock of the last close."""
    env = Gen2Env(num_agents=2, link_profile="wifi24_office", **SMALL)
    env.reset(seed=3)
    seen = []
    original = env._gen2_set_wire

    def record(state, status):
        seen.append(float(state.t_s))
        return original(state, status)

    env._gen2_set_wire = record
    env.step(_stay(env))
    m = env.max_travel_per_decision
    assert seen == [pytest.approx(k*env.micro_step_s) for k in range(1, m+1)]
    assert env._gen2_wire_state.t_s == pytest.approx(env.transport_clock_s)
