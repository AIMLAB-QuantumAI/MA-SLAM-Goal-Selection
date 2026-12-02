"""[Gen.3.7] 기준선 공통 기반 계약 시험(명세 4.2, 4.3, 5절 C1~C11, 13.1절 S-I0b). 시험 이름은 명세와 같다."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d.coordination import CoordinationConfig
from sim2d_gen3.baselines import FrontierBaseline
from sim2d_gen3.env import Gen3Env
from sim2d_gen3.experiment import levels
from sim2d_gen3.link_model import LinkState
from sim2d_gen3.link_profiles import get_profile
from sim2d_gen3.share_baselines.arm import arm_identity, arm_source_sha256, canonical_json
from sim2d_gen3.share_baselines.common import pack_meta, unpack_meta
from sim2d_gen3.share_baselines.delta_crdt import DeltaCrdtPolicy
from sim2d_gen3.transport import (Com3DecodeError, ProtocolConfig, RealisticTransport, decode_com3, encode_com3,
                                  encode_compact, protocol_record)

from .baseline_fake import BaselineFake

ROOT = Path(__file__).resolve().parents[2]
SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)
RULES_OFF = CoordinationConfig(goal_yield=False, passage_priority=False)
A = [(1, 1), (2, 1), (3, 1)]


def _harness():
    spec = importlib.util.spec_from_file_location("common_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _to_xy(env, flat):
    w = env.action_width
    return [(int(v) % w, int(v) // w) for v in flat]


def _transport(protocol="e2e_message_arq", edges=(), rates=None, n=3, **cfg):
    tr = RealisticTransport(n, ProtocolConfig(protocol, ack_timeout_s=2.0, max_retries=3, encoding="compact", **cfg),
                            get_profile("rate1e4"), seed=3)
    tr.forwarding_enabled = np.ones(n, dtype=bool)
    _links(tr, edges, rates, n)
    tr.routes = []
    raw = tr._queue

    def record(p):
        tr.routes.append((tr._key(p[0]), int(p[0].kind), tuple(int(v) for v in p[2])))
        return raw(p)
    tr._queue = record
    return tr


def _links(tr, edges, rates=None, n=3, t=0.0):
    rate = np.zeros((n, n))
    for k, (a, b) in enumerate(edges):
        rate[a, b] = rate[b, a] = 1e5 if rates is None else rates[k]
    z = np.zeros((n, n))
    tr.set_link_state(LinkState(t, z + 5.0, z.astype(int), z + 30.0, rate, z, rate > 0))


def _msg(kind, origin, receiver, seq, payload, t=0.0):
    return _comm.Message(kind, origin, origin, receiver, seq, t, payload)


def _cells(k=3, base=0):
    return [[base + i, 1, 0] for i in range(k)]


# ------------------------------------------------------------------------------------------------ 4.2 원시 관측, S-ORD
def _raw_env(raw_obs):
    return Gen3Env(num_agents=3, link_profile="wifi24_office", coordination=RULES_OFF, raw_obs=raw_obs, **SMALL)


def test_raw_obs_superset_of_own_log():
    env = _raw_env(True)
    env.reset(seed=4)
    pol = FrontierBaseline("r0_nearest")
    for _ in range(4):
        env.step(_to_xy(env, pol.act(env)))
        for i in range(env.num_agents):
            raw = {(x, y) for x, y, _ in env.raw_log[i]}
            own = {(x, y) for x, y, _ in env._own_log[i]}
            assert own <= raw


def test_raw_obs_equals_sensor_on_empty_belief():
    env = _raw_env(True)
    env.reset(seed=6)
    for i in range(env.num_agents):            # t = 0: the first sweep runs against an all-unknown belief
        raw = {(x, y, v) for x, y, v in env.raw_log[i]}
        own = {(x, y, v) for x, y, v in env._own_log[i]}
        assert raw == own and raw


def _trajectory(raw_obs, seed=8, decisions=4):
    env = _raw_env(raw_obs)
    env.reset(seed=seed)
    pol = FrontierBaseline("r2_distance_advantage")
    out = []
    for _ in range(decisions):
        _, _, te, tr, info = env.step(_to_xy(env, pol.act(env)))
        out.append((round(info["coverage"], 9), env.beliefs.tobytes().hex()[:64], int(np.count_nonzero(env.beliefs))))
        if te or tr:
            break
    return out, env._transport._rng.bit_generator.state


def test_raw_obs_pure():
    a, rng_a = _trajectory(False)
    b, rng_b = _trajectory(True)
    assert a == b and rng_a == rng_b


def test_s_ord_order_only():
    sizes = {}
    for sort in (False, True):
        f = BaselineFake(2, policy="neighbor_relay_prio", encoding="compact", cap=5, sort_cells=sort)
        f.links([(0, 1)])
        f.sense(0, [(9, 9), (2, 7), (30, 3), (1, 1), (5, 20), (11, 2), (4, 4)])
        f.open()
        (m, _), = f.maps_sent()
        sizes[sort] = (m.kind, m.sender, m.receiver, len(m.payload), {(x, y) for x, y, _ in m.payload},
                       [(x, y) for x, y, _ in m.payload], f.transport._sizes[f.transport._key(m)])
    off, on = sizes[False], sizes[True]
    assert off[:5] == on[:5]                    # same kind, ends, cell count and cell set
    assert on[5] == sorted(on[5], key=lambda c: (c[1], c[0]))
    assert off[5] != on[5]


# ------------------------------------------------------------------------------------------------ 4.3 장부
@pytest.mark.parametrize("policy", ["delta_crdt", "hybrid_rah"])
def test_app_ledgers_balance(policy):
    """[S3] 하이브리드 에피소드를 더했다(S3 명세 12.2절 C3, C6)."""
    if policy == "hybrid_rah":
        f = BaselineFake(3, policy="hybrid_rah", protocol="tcp_like", sync_period=1.0)
        f.lidar_radius = 15
    else:
        f = BaselineFake(3, period_s=1.0)
    f.links([(0, 1), (1, 2)])
    f.sense(0, A)
    f.sense(2, [(7, 7), (8, 7)])
    delivered_maps = []
    raw = f.transport.apply_delivered

    def counting():
        out = raw()
        delivered_maps.extend(m for m in out if m.kind == _comm.MessageKind.MAP_DELTA)
        return out
    f.transport.apply_delivered = counting
    f.policy.accept_map = lambda env, m: int(m.receiver) != 2      # robot 2 refuses every map
    f.open()
    for _ in range(6):
        f.tick()
    acc = f._gen3_accept
    assert acc["rejected"] > 0 and acc["merged"] > 0
    assert len(delivered_maps) == acc["merged"] + acc["rejected"] + f._gen3_map_drops
    assert f.known(2) == {(7, 7), (8, 7)}                          # rejected maps never reach the belief
    m = f.transport.metrics()
    assert m["app_bytes_generated"] == m["app_bytes_delivered"] + m["app_bytes_dropped"] + m["app_bytes_in_flight"]
    assert m["bytes_attempted"] > 0


# ------------------------------------------------------------------------------------------------ C1, C2
class _Talkative(DeltaCrdtPolicy):
    def on_other(self, env, message):
        self._send_control(env, int(message.receiver), int(message.sender), {"b": "dc", "t": "x"}, env.now)


def test_callbacks_defer_to_enqueue():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()
    f.now = 1.0
    f.transport.advance(1.0)
    before = f.transport.message_count()
    f._gen3_apply_delivered()                   # delta arrives at 1: the ack is only recorded
    assert f.transport.message_count() == before and f.policy.ack_intents
    f.policy.enqueue(f, None, f.now)            # sent here
    assert any(m.payload.get("t") == "ack" for m, _ in f.controls_sent())
    g = BaselineFake(2)
    g._gen3_share = _Talkative(2)
    g._gen3_share.name = "delta_crdt"
    g.links([(0, 1)])
    g.transport.enqueue(_msg(_comm.MessageKind.PLAN, 0, 1, 50, {"b": "dc", "t": "ack", "n": 1}))
    g.now = 1.0
    g.transport.advance(1.0)
    with pytest.raises(RuntimeError, match="contract C1"):
        g._gen3_apply_delivered()


def test_share_opts_typed_and_dry_run(monkeypatch):
    h = _harness()
    assert h.parse_share_opts("delta_crdt", "period_s=5,gc=off") == {"gc": "off", "period_s": 5.0}
    assert h.parse_share_opts("neighbor_relay_prio", "cap=400,near_cells=40") == {"cap": 400, "near_cells": 40.0}
    for bad in ("period_s=5,period_s=6", "nope=1", "period_s=abc", "gc=sometimes", "period_s=-1", "period_s"):
        with pytest.raises(ValueError):
            h.parse_share_opts("delta_crdt", bad)
    base = ["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0", "--max-maps", "1", "--encoding",
            "compact", "--dry-run"]
    with pytest.raises(ValueError):
        h.run(h.make_parser().parse_args(base + ["--share", "delta_crdt", "--share-opts", "period_s=abc"]))
    assert h.run(h.make_parser().parse_args(base + ["--share", "delta_crdt", "--share-opts", "period_s=5"])) == []
    marble = base + ["--share", "marble_diff", "--share-opts", "advert_s=5,diff_s=10,scope=hop1"]
    assert h.run(h.make_parser().parse_args(marble)) == []
    from sim2d_gen3.share_baselines.marble import MarblePolicy
    monkeypatch.setattr(MarblePolicy, "IMPLEMENTED", False)     # 등록만 된 방법의 경로(방법 이름에 기대지 않는다)
    with pytest.raises(NotImplementedError, match="not implemented yet"):
        h.run(h.make_parser().parse_args(marble))


def test_guard_shared_by_cli_and_levels():
    with pytest.raises(ValueError, match="compact"):
        levels.check_share_protocol("delta_crdt", "e2e_message_arq", "json")
    with pytest.raises(ValueError, match="함께 쓸 수 없다"):
        levels.check_share_protocol("neighbor_relay", "dds_reliable_like", "compact")
    levels.check_share_protocol("delta_crdt", "unreliable", "compact")
    with pytest.raises(ValueError, match="compact"):
        levels.register_condition("dc_json_test", "rate1e4", "e2e_message_arq", share="delta_crdt", deep=False)
    h = _harness()
    with pytest.raises(ValueError, match="compact"):
        h.run(h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0",
                                          "--max-maps", "1", "--share", "delta_crdt", "--dry-run"]))


# ------------------------------------------------------------------------------------------------ C3
def test_accept_map_default_and_reject():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    f.policy.accept_map = lambda env, m: False
    f.open()
    f.tick()
    assert f.known(1) == set() and f._gen3_accept["rejected"] >= 1 and f._gen3_accept["merged"] == 0
    assert f.policy.c[1] == 0                  # on_delivered was not called
    g = BaselineFake(2, policy="neighbor_relay")
    g.links([(0, 1)])
    g.sense(0, A)
    g.open()
    g.tick()
    assert g.known(1) == set(A) and g._gen3_accept["merged"] == 1


# ------------------------------------------------------------------------------------------------ C4 direct
def _routes(tr, key):
    return [r for k, kind, r in tr.routes if k == key]


def test_direct_route():
    tr = _transport(edges=[(0, 1), (1, 2)])
    far = _msg(_comm.MessageKind.MAP_DELTA, 0, 2, 1, _cells())
    tr.enqueue(far, direct=True)
    assert tr._drops["no_route"] == 1 and _routes(tr, tr._key(far)) == []
    plain = _msg(_comm.MessageKind.MAP_DELTA, 0, 2, 2, _cells())
    tr.enqueue(plain)
    assert _routes(tr, tr._key(plain))[0] == (0, 1, 2)
    near = _msg(_comm.MessageKind.MAP_DELTA, 0, 1, 3, _cells())
    tr.enqueue(near, direct=True)
    assert _routes(tr, tr._key(near)) == [(0, 1)]


@pytest.mark.parametrize("protocol", ["e2e_message_arq"])
def test_direct_persists_on_retry_e2e(protocol):
    _retry_case(protocol)


def test_direct_persists_on_retry_fsr():
    _retry_case("fragment_selective_repeat")


def _retry_case(protocol):
    tr = _transport(protocol, edges=[(0, 1), (0, 2), (2, 1)])
    m = _msg(_comm.MessageKind.MAP_DELTA, 0, 1, 1, _cells(800))      # several fragments, slow enough to cut
    key = tr._key(m)
    tr.enqueue(m, direct=True)
    _links(tr, [(0, 2), (2, 1)])                                       # direct edge gone, a two-hop path open
    tr.advance(2.5)                                                    # first retry: no direct edge -> no route
    _links(tr, [(0, 1), (0, 2), (2, 1)], t=2.5)
    for t in range(3, 30):
        tr.advance(float(t))
    assert set(_routes(tr, key)) == {(0, 1)}
    assert tr.message_state(key) == "done"


def test_direct_persists_on_tcp_pump():
    tr = _transport("tcp_like", edges=[(0, 1), (0, 2), (2, 1)], rates=[1e3, 1e6, 1e6],
                    tcp_mss_bytes=200, tcp_initial_cwnd_mss=1)
    keys = []
    for s in range(3):
        m = _msg(_comm.MessageKind.MAP_DELTA, 0, 1, 10 + s, _cells(40, 10 * s))
        keys.append(tr._key(m))
        tr.enqueue(m, direct=True)
    assert tr.tcp_connection(0, 1).waiting                              # later messages wait for the window
    for t in range(1, 120):
        tr.advance(float(t))
    for k in keys:
        assert set(_routes(tr, k)) == {(0, 1)}
        assert tr.message_state(k) == "done"


def test_direct_ack_reverse_edge():
    tr = _transport(edges=[(0, 1), (0, 2), (2, 1)], rates=[1e3, 1e6, 1e6])
    d = _msg(_comm.MessageKind.MAP_DELTA, 0, 1, 1, _cells())
    p = _msg(_comm.MessageKind.MAP_DELTA, 0, 1, 2, _cells(3, 5))
    tr.enqueue(d, direct=True)
    tr.enqueue(p)
    for t in range(1, 10):
        tr.advance(float(t))
    acks = [(k, r) for k, kind, r in tr.routes if kind == int(_comm.MessageKind.ACK)]
    assert _routes(tr, tr._key(d)) == [(0, 1)] and _routes(tr, tr._key(p))[0] == (0, 2, 1)
    assert (1, 0) in [r for _, r in acks] and (1, 2, 0) in [r for _, r in acks]


@pytest.mark.parametrize("protocol", ["e2e_message_arq", "tcp_like"])
def test_direct_no_reroute_when_two_hop_opens(protocol):
    tr = _transport(protocol, edges=[(0, 1)], rates=[1e3])
    m = _msg(_comm.MessageKind.MAP_DELTA, 0, 1, 1, _cells(200))
    key = tr._key(m)
    tr.enqueue(m, direct=True)
    _links(tr, [(0, 2), (2, 1)])
    for t in range(1, 40):
        tr.advance(float(t))
    assert all(r == (0, 1) for r in _routes(tr, key))
    assert tr._drops["no_route"] + tr._drops["link_down"] >= 1
    assert tr.message_state(key) != "done"


# ------------------------------------------------------------------------------------------------ C5
def test_com3_vectors():
    fx = json.loads((Path(__file__).parent / "fixtures" / "com3_vectors.json").read_text(encoding="utf-8"))
    assert fx["schema"] == "com3_vectors_v1" and len(fx["vectors"]) == 5
    for v in fx["vectors"]:
        meta = pack_meta(v["meta_kind"], *v["meta_values"])
        assert meta.hex() == v["meta_hex"]
        m = _comm.Message(_comm.MessageKind.MAP_DELTA, v["origin"], v["origin"], v["receiver"], v["seq"], v["created"],
                          v["cells"])
        data = encode_com3(m, meta)
        assert data.hex() == v["com3_hex"]
        assert len(data) == len(encode_compact(m)) + 1 + 2 + len(meta)
        back, got = decode_com3(data)
        assert back.payload == v["cells"] and got == meta
        assert unpack_meta(got) == (v["meta_kind"], tuple(v["meta_values"]))


def test_com3_decode_errors(monkeypatch):
    m = _msg(_comm.MessageKind.MAP_DELTA, 0, 1, 1, _cells())
    good = encode_com3(m, pack_meta("dcrdt_delta", 3))
    bad = [b"COM2" + good[4:], good[:-1], good + b"\x00", good[:45] + b"\x07" + good[46:]]
    lengthy = bytearray(good)
    lengthy[-6] ^= 0x01                         # metadata length field
    bad.append(bytes(lengthy))
    for data in bad:
        with pytest.raises(Com3DecodeError):
            decode_com3(data)
    tr = _transport(edges=[(0, 1)])
    import sim2d_gen3.transport as T

    def broken(data):
        raise T.Com3DecodeError("injected")
    monkeypatch.setattr(T, "decode_com3", broken)
    tr.enqueue(_msg(_comm.MessageKind.MAP_DELTA, 0, 1, 2, _cells()), meta=pack_meta("dcrdt_delta", 1))
    tr.advance(1.0)
    assert tr._drops["decode_error"] == 1 and tr.apply_delivered() == []


def test_meta_lifetime():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    seen = []
    raw = f.policy.on_delivered

    def spy(env, message, added):
        seen.append(env.transport.delivered_meta(env.transport._key(message)))
        return raw(env, message, added)
    f.policy.on_delivered = spy
    f.open()
    f.tick()
    assert seen and seen[0] is not None and unpack_meta(seen[0])[0] == "dcrdt_delta"
    for m, _ in [x for x in f.maps_sent() if x[0].sender == 0]:
        assert f.transport.delivered_meta(f.transport._key(m)) is None    # gone after the arrival pass


def test_meta_information_boundary():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()                                    # 0 ships with n = 1 in the bytes
    f.policy.c[0] += 100                        # sender-side state changes before the arrival
    f.now = 1.0
    f.transport.advance(1.0)
    f._gen3_apply_delivered()
    assert f.policy.ack_intents == [(1, 0, 1)]  # the receiver read n from the bytes, not from the sender's state


# ------------------------------------------------------------------------------------------------ C7
def test_strict_priority_queue():
    order = {}
    for disc in ("fifo", "strict_priority"):
        tr = _transport(edges=[(0, 1)], rates=[1e4], queue_discipline=disc)
        big = _msg(_comm.MessageKind.MAP_DELTA, 0, 1, 1, _cells(1500))
        tr.enqueue(big)                                               # first frame on air, the rest queued
        tr.enqueue(_msg(_comm.MessageKind.PLAN, 0, 1, 2, {"b": "dc", "t": "x"}))
        back = _msg(_comm.MessageKind.MAP_DELTA, 1, 0, 9, _cells())
        tr._ack(back, list(tr._key(back)))                            # a transport ACK from node 0
        order[disc] = [int(p[0].kind) for _, p in tr._queues[0]]
    M, P, K = (int(_comm.MessageKind.MAP_DELTA), int(_comm.MessageKind.PLAN), int(_comm.MessageKind.ACK))
    assert order["fifo"][-2:] == [P, K] and order["fifo"][0] == M
    assert order["strict_priority"][:2] == [K, P] and set(order["strict_priority"][2:]) == {M}
    tr = _transport(edges=[(0, 1)], rates=[1e4], queue_discipline="strict_priority")
    tr.enqueue(_msg(_comm.MessageKind.MAP_DELTA, 0, 1, 1, _cells(1500)))
    retry = tr._queues[0].popleft()[1]
    tr._queues[0].appendleft((None, retry))                           # a same-hop retry frame stays first
    tr.enqueue(_msg(_comm.MessageKind.PLAN, 0, 1, 2, {"b": "dc", "t": "x"}))
    assert tr._queues[0][0][0] is None and int(tr._queues[0][1][1][0].kind) == P
    full = _transport(edges=[(0, 1)], rates=[1e4], queue_discipline="strict_priority", queue_capacity_bytes=1600)
    full.enqueue(_msg(_comm.MessageKind.MAP_DELTA, 0, 1, 1, _cells(1500)))
    full.enqueue(_msg(_comm.MessageKind.PLAN, 0, 1, 2, {"b": "dc", "t": "y" * 2000}))
    assert full._drops["overflow"] >= 1                               # admission checks capacity first


def test_queue_discipline_cli_and_record():
    assert levels.normalize_protocol_params({"queue_discipline": "strict_priority"}) == \
        (("queue_discipline", "strict_priority"),)
    h = _harness()
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0",
                                       "--protocol-params", '{"queue_discipline": "strict_priority"}'])
    cfg = h.make_protocol(args, "fragment_selective_repeat", "rate1e4")
    assert cfg.queue_discipline == "strict_priority" and protocol_record(cfg)["queue_discipline"] == "strict_priority"
    assert "queue_discipline" not in protocol_record(ProtocolConfig("fragment_selective_repeat"))
    with pytest.raises(ValueError):
        ProtocolConfig("e2e_message_arq", queue_discipline="lifo")


# ------------------------------------------------------------------------------------------------ C9
def test_arm_id_canonical():
    rec = protocol_record(ProtocolConfig("e2e_message_arq", encoding="compact"))
    a = arm_identity(share="delta_crdt", share_options={"period_s": 5.0, "gc": "off"}, protocol_record=rec,
                     profile="rate1e4", profile_hash="abc", source="s")
    b = arm_identity(share="delta_crdt", share_options={"gc": "off", "period_s": 5.0}, protocol_record=rec,
                     profile="rate1e4", profile_hash="abc", source="s")
    c = arm_identity(share="delta_crdt", share_options={"gc": "off", "period_s": 2.0}, protocol_record=rec,
                     profile="rate1e4", profile_hash="abc", source="s")
    assert a == b and a["arm_id"] != c["arm_id"] and len(a["arm_id"]) == 12
    assert " " not in canonical_json(a["identity"]) and a["identity"]["direct"] is True
    assert len(arm_source_sha256()) == 64


def test_default_row_keys_unchanged(tmp_path):
    h = _harness()
    common = ["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0", "--max-maps", "1",
              "--agents", "4", "--horizon", "3", "--link-profile", "rate1e4", "--encoding", "compact"]
    row = h.run(h.make_parser().parse_args(common + ["--out", str(tmp_path / "a.jsonl")]))[0]
    for key in ("arm_id", "share_policy", "share_options"):
        assert key not in row
    assert "checkpoints" not in row["gen2"] and "queue_discipline" not in row["gen2"]["protocol_config"]
    assert "accept" not in row["gen2"]["share"]
    relay = h.run(h.make_parser().parse_args(common + ["--share", "neighbor_relay", "--out", str(tmp_path / "b.jsonl")]))[0]
    assert len(relay["arm_id"]) == 12 and relay["share_policy"] == "neighbor_relay"


# ------------------------------------------------------------------------------------------------ C11
def _cp_run(checkpoints, decisions=4):
    env = Gen3Env(num_agents=3, link_profile="wifi24_office", coordination=RULES_OFF,
                  checkpoint_decisions=checkpoints, **SMALL)
    env.reset(seed=12)
    pol = FrontierBaseline("r0_nearest")
    trace = []
    for _ in range(decisions):
        _, _, te, tr, info = env.step(_to_xy(env, pol.act(env)))
        trace.append(round(info["coverage"], 9))
        if te or tr:
            break
    return env, trace


def test_checkpoint_metrics_pure():
    a, ta = _cp_run(None)
    b, tb = _cp_run((2,))
    assert ta == tb and np.array_equal(a.beliefs, b.beliefs)
    assert a._transport._rng.bit_generator.state == b._transport._rng.bit_generator.state
    sa, sb = a.gen3_summary(), b.gen3_summary()
    assert "checkpoints" not in sa and sb["checkpoints"]["2"]["carried"] is False
    sb.pop("checkpoints")
    assert json.dumps(sa, sort_keys=True, default=str) == json.dumps(sb, sort_keys=True, default=str)


def test_checkpoint_carry_forward():
    env, _ = _cp_run((2, 1000))
    cps = env.gen3_summary()["checkpoints"]
    assert cps["2"]["carried"] is False and cps["2"]["decision"] == 2
    late = cps["1000"]
    assert late["carried"] is True and late["decision"] == 1000
    assert late["app_bytes_generated"] >= cps["2"]["app_bytes_generated"]
    assert 0.0 <= late["min_robot_knowledge"] <= 1.0 and len(late["robot_knowledge"]) == 3


# ------------------------------------------------------------------------------------------------ S-I0b (13.1)
def test_s_i0b_position_buffer():
    plain = BaselineFake(3, policy="neighbor_relay_prio", encoding="compact")
    plain.links([(0, 1), (1, 2)])
    plain.open()
    assert plain.policy._pos_view is None and "position_receive_prob" not in plain.policy.options
    f = BaselineFake(3, policy="neighbor_relay_prio", encoding="compact", position_receive_prob=0.25)
    f.links([(0, 1), (1, 2)])
    state = f.transport._rng.bit_generator.state
    f.policy.enqueue(f, None, 0.0)
    view = f.policy._pos_view
    assert f.transport._rng.bit_generator.state == state            # the policy draws from its own generators
    hits = 0
    trials = 0
    for t in range(1, 400):
        f.agent_positions = f.agent_positions + np.array([[1, 0], [0, 1], [1, 1]])
        prev = view.copy()
        f.policy.enqueue(f, None, float(t))
        for i in range(3):
            for k in range(3):
                if k != i:
                    trials += 1
                    hits += int(not np.array_equal(view[i, k], prev[i, k]))
    assert 0.20 < hits / trials < 0.30
    g = BaselineFake(3, policy="neighbor_relay_prio", encoding="compact", position_receive_prob=0.25)
    g.links([])                                                       # nobody in a component: views stay unknown
    g.policy.enqueue(g, None, 0.0)
    assert np.isnan(g.policy._pos_view[0, 1]).all()
