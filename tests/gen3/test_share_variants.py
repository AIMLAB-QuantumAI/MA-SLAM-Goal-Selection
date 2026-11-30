"""Gen.3.6 M2: ``neighbor_relay_cap`` / ``_dedup`` / ``_prio`` on the small stand-in environment of the M1 tests."""
import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d_gen3.share import SHARE_POLICIES, make_policy

from .test_share_neighbor_relay import Fake, _cells

ROW = [(x, 1) for x in range(1, 11)]          # 10 cells


def _run(policy, pairs, cells_by_robot, seconds=40.0, n=3, positions=None, **opts):
    env = Fake(n, policy=policy, **opts)
    if positions is not None:
        env.agent_positions = np.array(positions)
    env.links(pairs)
    for i, cells in cells_by_robot.items():
        env.sense(i, cells)
    env.tick(0.5)
    env.tick(seconds)
    return env


def test_names_are_registered():
    for name in ("neighbor_relay_cap", "neighbor_relay_dedup", "neighbor_relay_prio"):
        assert name in SHARE_POLICIES
        assert make_policy(name, 4).n == 4
    with pytest.raises(ValueError):
        make_policy("all_pairs", 4, cap=3)               # options only for the capped variants


def test_cap_limits_message_size_and_acked_advance():
    env = _run("neighbor_relay_cap", [(0, 1)], {0: ROW}, n=2, cap=3)
    sizes = [len(m.payload) for m in env.sent]
    assert max(sizes) <= 3 and sum(sizes) == len(ROW) and len(sizes) == 4
    assert [tuple(c[:2]) for c in env.sent[0].payload] == ROW[:3]          # oldest first
    assert env.known(1) == set(ROW) and env.policy.pending[(0, 1)] == []   # everything acknowledged, nothing resent
    assert env.policy.stats.cells_duplicate == 0


def test_cap_without_limit_equals_neighbor_relay():
    a = _run("neighbor_relay", [(0, 1), (1, 2)], {0: ROW, 2: [(8, 8)]})
    b = _run("neighbor_relay_cap", [(0, 1), (1, 2)], {0: ROW, 2: [(8, 8)]}, cap=None)
    assert [(m.origin, m.receiver, m.payload) for m in a.sent] == [(m.origin, m.receiver, m.payload) for m in b.sent]
    assert a.policy.stats.summary("x") == b.policy.stats.summary("x")


def test_cap_rewinds_exhausted_message():
    env = Fake(2, policy="neighbor_relay_cap", cap=3)
    env.links([(0, 1)])
    env.sense(0, ROW)
    env.tick(0.5)
    env.links([])
    env.tick(20.0)
    assert env.policy.stats.rewinds == 1 and len(env.policy.pending[(0, 1)]) == len(ROW)
    env.links([(0, 1)])
    env.tick(40.0)
    assert env.known(1) == set(ROW)


def test_dedup_does_not_send_what_the_neighbour_has():
    env = Fake(2, policy="neighbor_relay_dedup", cap=50)
    env.sense(0, [(1, 1), (2, 1)])
    told = _comm.Message(_comm.MessageKind.MAP_DELTA, 1, 1, 0, 99, 0.0, [[1, 1, 1]])   # B tells A about (1, 1)
    env._gen3_share.on_delivered(env, told, [])
    env.links([(0, 1)])
    env.tick(0.5)
    assert [_cells(m) for m in env.sent if m.origin == 0] == [{(2, 1)}]


def test_triangle_suppression_and_fallback():
    near = [[0, 0], [6, 0], [12, 0]]   # 0.4 m cells; own link distances are 5 m; A-B 2.4 m, B-C 2.4 m, A-C 4.8 m <= 5 m: estimated neighbours
    plain = _run("neighbor_relay", [(0, 1), (1, 2), (0, 2)], {0: ROW}, positions=near)
    dedup = _run("neighbor_relay_dedup", [(0, 1), (1, 2), (0, 2)], {0: ROW}, positions=near, cap=50, hold_s=100.0)
    assert plain.known(2) == dedup.known(2) == set(ROW)
    assert not any(m.origin == 1 and m.receiver == 2 for m in dedup.sent)          # B leaves it to A
    assert dedup.policy.stats.cells_duplicate < plain.policy.stats.cells_duplicate
    assert dedup.policy.stats.cells_duplicate == 0
    # A-C is not a real link although the positions suggest it: B relays after the hold time
    lost = Fake(3, policy="neighbor_relay_dedup", cap=50, hold_s=3.0)
    lost.agent_positions = np.array(near)
    lost.links([(0, 1), (1, 2)])
    lost.sense(0, ROW)
    lost.tick(2.0)
    assert lost.known(1) == set(ROW) and lost.known(2) == set()                      # still held back
    lost.tick(30.0)
    assert lost.known(2) == set(ROW)


def test_prio_sends_cells_near_the_neighbour_first_then_recent():
    cells = [(50, 50), (51, 50), (1, 1), (2, 1), (60, 60)]
    env = Fake(2, policy="neighbor_relay_prio", cap=2, near_cells=3.0)
    env.agent_positions = np.array([[0, 0], [0, 0]])
    env.links([(0, 1)])
    env.sense(0, cells)
    env.tick(0.5)
    env.tick(40.0)
    got = [[tuple(c[:2]) for c in m.payload] for m in env.sent if m.origin == 0]
    assert got[0] == [(2, 1), (1, 1)] or set(got[0]) == {(1, 1), (2, 1)}             # near cells first
    assert got[1] == [(60, 60), (51, 50)] and got[2] == [(50, 50)]                   # then the most recent
    assert env.known(1) == set(cells)


def test_conditions_accept_the_variant_names():
    from sim2d_gen3.experiment import levels
    for name in ("neighbor_relay_cap", "neighbor_relay_dedup", "neighbor_relay_prio"):
        cond = levels.register_condition(f"t_{name}", "rate1e4", "e2e_message_arq", share=name, deep=False, replace=True)
        assert cond.as_dict()["share"] == name and cond.key()[-1] == name
        levels.LEVELS.pop(f"t_{name}")
