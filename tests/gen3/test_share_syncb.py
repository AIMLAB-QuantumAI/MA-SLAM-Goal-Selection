"""Gen.3.6 M4: ``neighbor_relay_syncb`` (block summaries) on the stand-in environment of the M1 tests."""
import base64

import numpy as np

from sim2d import comm as _comm

from .test_share_neighbor_relay import Fake, H, W, _cells
from .test_share_sync import X, Y, _key

BLOCK_CELLS = [(x, y) for x in range(8, 16) for y in range(8, 16)]      # exactly the 8 x 8 block (1, 1)
PARTIAL = [(x, y) for x in range(16, 24) for y in range(8, 15)]         # block (2, 1) minus its last row


def _block_msg(env, origin, receiver, cells, b=8):
    """A block summary built by the sender policy itself from a belief that contains ``cells``."""
    env.beliefs[origin][:] = 0
    for x, y in cells:
        env.beliefs[origin, y, x] = 1
    payload = env._gen3_share._summary_payload(env, origin) if hasattr(env._gen3_share, "_summary_payload") else None
    return _comm.Message(_comm.MessageKind.PLAN, origin, origin, receiver, 950 + origin, 0.0, payload)


def test_only_complete_blocks_correct_has():
    env = Fake(2, policy="neighbor_relay_syncb", cap=50, block=8, sync_period=1e6)
    pol = env.policy
    env._gen3_share.on_other(env, _block_msg(env, 1, 0, BLOCK_CELLS + PARTIAL))
    has = pol.has[(0, 1)]
    assert {_key(c) for c in BLOCK_CELLS} <= has                       # the complete block is used
    assert not ({_key(c) for c in PARTIAL} & has)                      # the partial block is not
    assert len(has) == 64


def test_summary_is_about_one_over_b_squared_of_the_cell_summary():
    full = Fake(2, policy="neighbor_relay_sync", cap=50, sync_period=1e6)
    blk = Fake(2, policy="neighbor_relay_syncb", cap=50, block=8, sync_period=1e6)
    for env in (full, blk):
        env.links([(0, 1)])
        env.sense(0, X)
        env.tick(0.5)
    a = full.policy.sync_bytes
    b = blk.policy.sync_bytes
    assert full.policy.sync_messages == blk.policy.sync_messages == 2
    raw_full = len(base64.b64decode(full._gen3_share._summary_payload(full, 0)["s"]))
    raw_blk = len(base64.b64decode(blk._gen3_share._summary_payload(blk, 0)["s"]))
    assert raw_full == H * W // 8 and raw_blk == (H // 8) * (W // 8) // 8        # 512 -> 8 bytes (1/64)
    assert b < a / 4                                                    # header and JSON keys remain on the wire


def test_summary_corrects_and_skips_cells_like_sync():
    env = Fake(2, policy="neighbor_relay_syncb", cap=100, block=8, sync_period=1e6)
    pol = env.policy
    env.sense(0, BLOCK_CELLS + Y)
    summary = _block_msg(Fake(2, policy="neighbor_relay_syncb", block=8), 1, 0, BLOCK_CELLS)
    env._gen3_share.on_other(env, summary)
    env.links([(0, 1)])
    env.tick(0.5)
    data = [m for m in env.sent if m.origin == 0 and m.kind == _comm.MessageKind.MAP_DELTA]
    assert len(data) == 1 and _cells(data[0]) == set(Y)
    assert pol.sync_corrections == len(BLOCK_CELLS)
    assert pol.options["block"] == 8 and "sync_period" in pol.options


def test_exchange_rules_are_those_of_sync_and_off_equals_prio():
    env = Fake(2, policy="neighbor_relay_syncb", cap=50, block=8, sync_period=1e6)
    pol = env.policy
    env.links([(0, 1)])
    env.sense(0, X)
    env.tick(10.0)
    assert pol.sync_messages == 2 and env.known(1) == set(X)
    env.links([])
    env.tick(3.0)
    env.links([(0, 1)])
    env.tick(0.5)
    assert pol.sync_messages == 4                                       # immediate exchange on reconnect

    def run(policy, **opts):
        e = Fake(3, policy=policy, cap=5, **opts)
        e.agent_positions = np.array([[0, 0], [6, 0], [12, 0]])
        e.links([(0, 1), (1, 2)])
        e.sense(0, X + Y)
        e.tick(0.5)
        e.tick(40.0)
        return e
    a, b = run("neighbor_relay_prio"), run("neighbor_relay_syncb", sync_period=0)
    assert [(m.origin, m.receiver, m.payload) for m in a.sent] == [(m.origin, m.receiver, m.payload) for m in b.sent]


def test_default_options_work_without_share_options():
    from sim2d_gen3.share import DEFAULT_BLOCK, DEFAULT_BLOCK_PERIOD, make_policy
    pol = make_policy("neighbor_relay_syncb", 3)
    assert pol.block == DEFAULT_BLOCK and pol.sync_period == DEFAULT_BLOCK_PERIOD
