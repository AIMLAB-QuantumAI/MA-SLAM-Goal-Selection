"""[Gen.3.7] S3 하이브리드 공유 정책 ``hybrid_rah``와 전송 추가분(명세 `docs/research/proposal/20261202_s3_hybrid_spec.md` 13절
1~26번과 v3 성질 시험).

대부분은 ``BaselineFake``(실제 ``RealisticTransport``와 정책, 실제 환경의 도착 반영·콜백 집행·발행 경로, 손으로 만든 링크)로
결정적으로 돌린다. 17번(설계 A를 끈 중계 모드와 ``neighbor_relay_syncb``의 비트 동일성), 13번 일부, 22·24·25·26번은 작은
실제 ``Gen3Env`` 에피소드를 쓴다.
"""
from dataclasses import replace
import hashlib
import importlib.util
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d.component_maps import _CAP_ENDPOINT, _CAP_EXPORT
from sim2d_gen3.baselines import FrontierBaseline
from sim2d_gen3.env import Gen3Env, _transport_mark
from sim2d_gen3.link_model import LinkState
from sim2d_gen3.link_profiles import get_profile
from sim2d_gen3.share import (CALLBACK_PHASES, HYBRID_SHARE, HybridRahPolicy, ShareContractError, hybrid_message_sizes,
                              make_policy, rah_frame_fit, rah_mode_start, rah_mode_step, rah_stall_timer, rho_hat_value,
                              validate_options)
from sim2d_gen3.transport import ProtocolConfig, RealisticTransport, TcpConnection, encode_compact

from .baseline_fake import SHUT, BaselineFake

ROOT = Path(__file__).resolve().parents[2]
SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)
MAP, PLAN = _comm.MessageKind.MAP_DELTA, _comm.MessageKind.PLAN
PROFILES7 = ("rate1e4", "rate1e5", "loss30", "sub_ghz_lowrate", "cluttered_degraded", "wifi24_office", "wifi5_office")


def _judge():
    spec = importlib.util.spec_from_file_location("s1judge_h", ROOT / "scripts" / "gen3" / "benchmark_s1_judge.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _comp(adjacency):
    from sim2d_gen3.share_baselines.common import components_of
    return SimpleNamespace(component_id=components_of(np.asarray(adjacency, dtype=bool)))


class HFake(BaselineFake):
    """``BaselineFake``에 하이브리드가 읽는 값(센서 반경, 성분)을 더한 대역 환경. 성분은 링크 인접에서 구한다."""

    def __init__(self, n, protocol="tcp_like", rate=1e5, **opts):
        super().__init__(n, policy=HYBRID_SHARE, protocol=protocol, rate=rate, **opts)
        self.lidar_radius = 15
        self._sent_upto = np.zeros((n, n), dtype=np.int64)       # all_pairs 대조용

    def open(self):
        self._gen3_enqueue(_comp(self.wire_state.adjacency), self.now)

    def tick(self, seconds=1.0):
        for _ in range(int(round(seconds))):
            self.now = round(self.now + 1.0, 6)
            self._transport.advance(self.now)
            self._gen3_apply_delivered()
            self._gen3_enqueue(_comp(self.wire_state.adjacency), self.now)


def _hfake(n, mode=None, **opts):
    if mode is not None:
        opts["mode_lock"] = {"R": "relay", "D": "direct"}[mode]
    return HFake(n, **opts)


def _maps(f, origin=None):
    return [m for m, _kw in f.maps_sent() if origin is None or m.origin == origin]


def _cells(m):
    return [(int(x), int(y)) for x, y, _v in m.payload]


def _rho_env(profile, n, rate, positions=None, hw=(160, 240)):
    """ρ̂ 계산에 필요한 값만 가진 정적 환경(모두 연결, 속도 ``rate``)."""
    adj = ~np.eye(n, dtype=bool)
    rates = np.where(adj, float(rate), 0.0)
    wire = SimpleNamespace(rate_bps=rates, adjacency=adj, dist_m=np.full((n, n), 5.0))
    pos = np.zeros((n, 2)) if positions is None else np.asarray(positions, dtype=float)
    return SimpleNamespace(link_profile=get_profile(profile), wire_state=wire, agent_positions=pos, lidar_radius=15,
                           beliefs=np.zeros((n,) + tuple(hw), dtype=np.int8), micro_step_s=1.0)


def _rho(policy, env, i, comp=None):
    policy._rate = {}
    cs = SimpleNamespace(component_id=np.zeros(env.wire_state.adjacency.shape[0], dtype=int) if comp is None
                         else np.asarray(comp))
    return policy.rho_hat(env, cs, i)[0]


# ------------------------------------------------------------------------------------------------ 1~5 ρ̂와 모드
def test_rah_rho_hat_matches_designation_arithmetic():
    J = _judge()
    assert hybrid_message_sizes(31) == J.message_sizes(31) == (120, 60)
    for prof in PROFILES7:
        lr = J.load_ratio(prof)
        got = rho_hat_value(lr["n_domain"], 15, lr["rate_max_bps"], lr["mac_efficiency"], lr["msg_bytes"],
                            lr["ack_bytes"], 1.0)
        assert math.isclose(got, lr["rho_lo"], rel_tol=1e-12, abs_tol=0.0), prof
        # 정책 경로: 16대가 한 성분, 가장 빠른 속도, 구성원이 모두 감지 범위 안(S1 영역 규칙과 같은 n_dom)
        pol = make_policy(HYBRID_SHARE, 16)
        env = _rho_env(prof, 16, lr["rate_max_bps"])
        assert math.isclose(_rho(pol, env, 3), lr["rho_lo"], rel_tol=1e-12, abs_tol=0.0), prof


def test_rah_rho_hat_uses_local_information_only():
    pol = make_policy(HYBRID_SHARE, 4)
    env = _rho_env("cluttered_degraded", 4, 6.5e6, positions=[[0, 0], [10, 0], [20, 0], [400, 0]])
    comp = [0, 0, 0, 0]
    base = _rho(pol, env, 0, comp)
    assert base is not None
    # i 행 밖의 속도·인접, 다른 로봇의 믿음과 정책 사전을 바꿔도 그대로
    env.wire_state.rate_bps[1, 2] = env.wire_state.rate_bps[2, 1] = 1.0
    env.wire_state.adjacency[2, 3] = env.wire_state.adjacency[3, 2] = False
    env.beliefs[1][:] = 1
    pol.know[1].append((1, 1, 1, 1))
    pol.has[(1, 2)] = {123}
    pol.pending[(2, 0)] = [0]
    assert _rho(pol, env, 0, comp) == base
    # i 행을 바꾸면 바뀐다(r̂ 중앙값)
    env.wire_state.rate_bps[0, 1] = env.wire_state.rate_bps[1, 0] = 6.5e5
    env.wire_state.rate_bps[0, 2] = env.wire_state.rate_bps[2, 0] = 6.5e5
    assert _rho(pol, env, 0, comp) != base
    env.wire_state.rate_bps[0, 1:3] = env.wire_state.rate_bps[1:3, 0] = 6.5e6
    assert _rho(pol, env, 0, comp) == base
    # 성분 소속을 바꾸면 바뀐다(F̂와 n̂_dom)
    assert _rho(pol, env, 0, [0, 0, 1, 1]) != base
    # 이웃이 없으면 정의되지 않는다
    env.wire_state.adjacency[0, :] = False
    assert _rho(pol, env, 0, comp) is None


def test_rah_rho_hat_table():
    s_msg, s_ack = hybrid_message_sizes(31)
    k = 8 * (s_msg + s_ack)
    assert k == 1440
    pol = make_policy(HYBRID_SHARE, 16)
    for fan, want in ((1, 0.144), (2, 0.288), (15, 2.160)):
        env = _rho_env("rate1e4", 16, 1e4)
        comp = [0] * (fan + 1) + [1] * (16 - fan - 1)
        assert math.isclose(_rho(pol, env, 0, comp), want, rel_tol=1e-12)
    assert math.isclose(_rho(pol, _rho_env("rate1e5", 16, 1e5), 0), 0.216, rel_tol=1e-12)
    for rate, want in ((3e5, 0.128), (1.5e5, 0.256)):
        comp = [0, 0] + [1] * 14
        assert math.isclose(_rho(pol, _rho_env("sub_ghz_lowrate", 16, rate), 0, comp), want, rel_tol=1e-12)


def test_rah_mode_hysteresis_and_dwell():
    hi, lo, dwell = 0.25, 0.125, 30.0
    seq = [(0.0, 0.3), (10.0, 0.2), (20.0, 0.1), (35.0, None), (40.0, 0.3)]      # 체류 30초 전: 전환 없음
    mode, since = rah_mode_start(seq[0][1], hi), seq[0][0]
    out = [mode]
    for t, rho in seq[1:]:
        mode, since = rah_mode_step(mode, since, rho, t, hi, lo, dwell)
        out.append(mode)
    assert out == ["R", "R", "R", "R", "R"]
    seq = [(0.0, 0.3), (31.0, 0.2), (62.0, 0.1), (93.0, None), (100.0, 0.3), (130.0, 0.2), (140.0, 0.3)]
    mode, since = rah_mode_start(seq[0][1], hi), seq[0][0]
    traj = [(mode, since)]
    for t, rho in seq[1:]:
        mode, since = rah_mode_step(mode, since, rho, t, hi, lo, dwell)
        traj.append((mode, since))
    # 문턱 사이(0.2) 유지, 0.1에서 D, 정의 안 됨 유지, 체류 38초 뒤 0.3에서 R, 다시 문턱 사이 유지, 체류 10초 안 유지
    assert traj == [("R", 0.0), ("R", 0.0), ("D", 62.0), ("D", 62.0), ("R", 100.0), ("R", 100.0), ("R", 100.0)]
    assert rah_mode_start(None, hi) == "D" and rah_mode_start(0.2, hi) == "D"
    # 정책 경로: 같은 수열을 ρ̂로 주면 로봇 모드와 전환 수, 로봇-초가 같다
    pol = make_policy(HYBRID_SHARE, 1)
    vals = iter([r for _t, r in seq])
    pol.rho_hat = lambda env, cs, i: (next(vals), {})
    for t, _r in seq:
        pol._update_modes(None, None, t)
    assert pol.mode == ["R"] and pol.mode_switches == 2
    assert pol.relay_robot_s == 62.0 + 40.0 and pol.direct_robot_s == 38.0


def test_rah_mode_lock():
    for lock, want in (("relay", "R"), ("direct", "D")):
        pol = make_policy(HYBRID_SHARE, 2, mode_lock=lock, dwell_s=0.0)
        vals = iter([0.0, 9.0, 0.0, 9.0, None, 9.0, 0.0, 9.0])
        pol.rho_hat = lambda env, cs, i: (next(vals), {})
        for t in range(4):
            pol._update_modes(None, None, float(t))
            assert pol.mode == [want, want]
        assert pol.mode_switches == 0


# ------------------------------------------------------------------------------------------------ 6~11 직접 모드와 장부
def test_rah_direct_sends_own_cells_to_members():
    f = _hfake(4, mode="D", protocol="e2e_message_arq")
    f.links([(0, 1), (1, 2)])                            # 0-1-2 한 성분, 3은 혼자
    own0 = [(x, 3) for x in range(1, 30)]
    f.sense(0, own0)
    f.sense(1, [(40, 40), (41, 40)])
    f.open()
    for _ in range(5):
        f.tick()
    f.sense(0, [(5, 9)])
    f.tick(2)
    maps0 = _maps(f, 0)
    assert maps0 and {m.receiver for m in maps0} == {1, 2}                 # 같은 성분의 구성원에게만
    for m, kw in [(m, kw) for m, kw in f.maps_sent() if m.origin == 0]:
        assert not kw.get("direct", False) and kw.get("meta") is None      # 다중 홉 경로, 메타 없음
        cells = _cells(m)
        assert set(cells) <= set(own0) | {(5, 9)}                           # 자기 센싱 칸만(받은 칸 제외)
        assert len(cells) == len(set(cells)) <= 400
        assert len(encode_compact(m)) <= f.protocol.mtu
    assert f.known(2) >= set(own0) | {(5, 9)}
    assert all(m.receiver != 3 for m in _maps(f))


def _drop_first_send(transport, keys):
    """``keys``(전송 키 집합)가 처음 보내질 때 프레임을 하나도 큐에 넣지 않는다(손실). 응답 대기 장부에는 남는다."""
    raw = transport._send

    def send(message, encoded, attempt, generated=False):
        if transport._key(message) in keys and attempt == 0:
            keys.discard(transport._key(message))
            return False
        return raw(message, encoded, attempt, generated)
    transport._send = send


def test_rah_direct_rewinds_and_persists():
    # (a) 재전송 소진 뒤 같은 칸이 다시 나간다(e2e, 재시도 0)
    f = _hfake(2, mode="D", protocol="e2e_message_arq", max_retries=0, design_a=False)
    f.links([(0, 1)])
    cells = [(1, 1), (2, 1)]
    f.sense(0, cells)
    f.open()
    first = _maps(f, 0)[0]
    f.links([])                                          # 확인 전에 끊긴다
    f.tick(3)
    assert f.transport.message_state(f.transport._key(first)) == "exhausted"
    f.links([(0, 1)])
    for _ in range(4):
        f.tick()
    again = [m for m in _maps(f, 0) if m is not first and set(_cells(m)) & set(cells)]
    assert again and f.known(1) >= set(cells) and f.policy.stats.rewinds >= 1
    # (b) 정지 상한 포기(설계 A) 뒤 같은 칸이 다시 나간다
    g = _hfake(2, mode="D", protocol="e2e_message_arq", stall_floor_s=2.0, stall_kappa=2.0)
    g.links([(0, 1)])
    g.sense(0, cells)
    lost = set()
    raw_enqueue = g.transport.enqueue

    def enqueue(message, **kw):
        if not lost and message.kind == MAP:
            lost.add(g.transport._key(message))
            _drop_first_send(g.transport, lost)
            lost.add("first map only")
        return raw_enqueue(message, **kw)
    g.transport.enqueue = enqueue
    g.open()
    for _ in range(8):
        g.tick()
    assert g.policy.stall_abandons == 1 and g.transport.metrics()["drop_reasons"]["abandoned"] == 1
    assert len([m for m in _maps(g, 0) if set(_cells(m)) == set(cells)]) == 2 and g.known(1) >= set(cells)
    # (c) 분할 지속성: 보낸 묶음이 경로 단절로 소진되고 수신자가 성분 밖에 있는 동안 대기분은 남고 재합류 뒤 나간다.
    #     같은 장면에서 all_pairs는 보낸 지점을 앞으로 옮겼으므로 다시 보내지 않는다
    results = {}
    for name in (HYBRID_SHARE, "all_pairs"):
        h = HFake(3, protocol="e2e_message_arq", max_retries=0)
        if name == "all_pairs":
            h._gen3_share = make_policy("all_pairs", 3)
        else:
            h._gen3_share = make_policy(HYBRID_SHARE, 3, mode_lock="direct", sync_period=1e3)
        h.links([(0, 1), (1, 2)])
        lost = [(9, 9), (10, 9)]
        h.sense(0, lost)
        h.open()                                         # 0 -> 2 묶음이 나간 직후
        h.links([(0, 1)])                                # 2가 떨어진다(중간 홉에서 끊김)
        later = [(20, 9)]
        h.sense(0, later)                                # 2가 성분 밖일 때 새로 본 칸
        for _ in range(4):
            h.tick()
        assert not (h.known(2) & set(lost + later))
        h.links([(0, 1), (1, 2)])                        # 재합류
        for _ in range(4):
            h.tick()
        results[name] = (set(lost) <= h.known(2), set(later) <= h.known(2))
        if name == HYBRID_SHARE:
            assert h.policy.stats.rewinds >= 1
    assert results == {HYBRID_SHARE: (True, True), "all_pairs": (False, True)}


def test_rah_direct_frame_fit():
    # 순수 규칙: 400 -> 300 -> 200 -> 100 순으로 처음 맞는 수
    assert rah_frame_fit(500, 400, 1500, lambda k: 4 * k) == 300
    assert rah_frame_fit(500, 400, 1500, lambda k: 10 * k) == 100
    assert rah_frame_fit(150, 400, 1500, lambda k: 4 * k) == 150
    assert rah_frame_fit(350, 400, 1500, lambda k: 5 * k) == 300
    # 정책 경로: 흩어진 칸 400개의 인코딩은 MTU를 넘으므로 처음 맞는 칸 수로 줄인다
    rng = np.random.default_rng(3)
    side = 512
    xs = rng.permutation(side * side)[:420]
    scattered = [(int(v % side), int(v // side)) for v in xs]
    f = _hfake(2, mode="D", protocol="e2e_message_arq", rate=1e6)
    f.beliefs = np.zeros((2, side, side), dtype=np.int8)                  # 좌표 차분이 커서 칸당 바이트가 많다
    f.links([(0, 1)])
    f.sense(0, scattered)
    f.open()
    m = _maps(f, 0)[0]
    rows = [[x, y, 1] for x, y in scattered]

    def size(k):
        return len(encode_compact(_comm.Message(MAP, 0, 0, 1, 0, 0.0, rows[:k])))
    assert size(400) > 1500
    want = next(k for k in (400, 300, 200, 100) if size(k) <= 1500)
    assert len(m.payload) == want and _cells(m) == scattered[:want]


def _block_summary(origin, receiver, h, w, b, cells):
    known = np.zeros((h, w), dtype=bool)
    for x, y in cells:
        known[y, x] = True
    pol = make_policy(HYBRID_SHARE, 2, block=b)
    env = SimpleNamespace(beliefs=np.where(known, 1, 0)[None].repeat(2, axis=0), UNKNOWN=0)
    return _comm.Message(PLAN, origin, origin, receiver, 900, 0.0, pol._summary_payload(env, origin))


def test_rah_summary_suppresses_known_blocks():
    block = [(x, y) for x in range(8, 16) for y in range(8, 16)]          # 8 x 8 블록 (1, 1) 전체
    partial = [(x, y) for x in range(16, 24) for y in range(8, 15)]       # 블록 (2, 1)에서 마지막 줄을 뺀 것
    f = _hfake(2, mode="D", protocol="e2e_message_arq", block=8, sync_period=1e3)
    pol = f.policy
    f.sense(0, block + partial)
    f.policy.on_other(f, _block_summary(1, 0, 64, 64, 8, block + partial))
    f.links([(0, 1)])
    f.open()
    sent = {c for m in _maps(f, 0) for c in _cells(m)}
    assert sent == set(partial)                                            # 부분 블록만 남아 나간다
    assert pol.sync_corrections == len(block)
    assert all(((f._own_log[0][p][0] << 16) | f._own_log[0][p][1]) not in {(x << 16) | y for x, y in block}
               for p in pol.pending_D.get((0, 1), []))
    before = set(pol.has[(0, 1)])
    pol.on_other(f, _block_summary(1, 0, 64, 64, 8, []))                   # 빈 요약: 합집합만이라 줄지 않는다
    assert pol.has[(0, 1)] == before


def test_rah_mode_switch_ledger_consistency():
    f = _hfake(2, protocol="e2e_message_arq", dwell_s=0.0)
    pol = f.policy
    modes = {"v": 9.0}
    pol.rho_hat = lambda env, cs, i: (modes["v"], {})
    f.links([(0, 1)])
    first = [(1, 1), (2, 1), (3, 1)]
    f.sense(0, first)
    f.open()                                             # R 모드: 이웃에게 지식 로그
    assert pol.mode[0] == "R" and _maps(f, 0)
    f.tick(3)                                            # 확인 -> has
    assert {(x << 16) | y for x, y in first} <= pol.has[(0, 1)]
    # 중계 메시지 하나가 미결인 채로 다음 enqueue에서 직접 모드로 바뀐다
    pending_cells = [(5, 5)]
    f.sense(0, pending_cells)
    f.tick()
    assert pol.out_R.get((0, 1))                          # 중계 모드 미결
    n_before = len(_maps(f, 0))
    modes["v"] = 0.0
    fresh = [(30, 30)]
    f.sense(0, fresh)
    f.tick()                                              # 정산(이전 모드의 미결) -> 모드 갱신 -> 직접 모드 송신
    assert pol.mode[0] == "D" and not pol.out_R
    assert {(x << 16) | y for x, y in pending_cells} <= pol.has[(0, 1)]
    after = _maps(f, 0)[n_before:]
    assert after and {c for m in after for c in _cells(m)} == set(fresh)   # 확인된 칸은 직접 모드에서 다시 나가지 않는다
    for _ in range(3):
        f.tick()
    assert not pol.out_D and f.known(1) >= set(first) | set(pending_cells) | set(fresh)


def test_rah_mixed_modes_eventually_deliver():
    f = _hfake(3, protocol="e2e_message_arq")
    pol = f.policy
    clock = {"t": 0.0}

    def rho(env, cs, i):
        if i == 1 and clock["t"] < 5.0:
            return 0.0, {}
        return 9.0, {}
    pol.rho_hat = rho
    f.agent_positions = np.array([[0, 0], [300, 0], [600, 0]])            # 삼각 억제가 걸리지 않게 멀리
    f.links([(0, 1), (1, 2)])                                              # 사슬 A(0) - i(1) - C(2)
    cells = [(1, 1), (2, 1)]
    f.sense(0, cells)
    f.open()
    assert pol.mode == ["R", "D", "R"]
    for _ in range(4):
        clock["t"] = f.now + 1
        f.tick()
    assert f.known(1) >= set(cells) and not (f.known(2) & set(cells))      # D인 i는 A의 칸을 중계하지 않는다
    for _ in range(40):
        clock["t"] = f.now + 1
        f.tick()
    assert pol.mode == ["R", "R", "R"] and pol.mode_switches == 1           # 체류 시간 뒤 R로 바뀐다
    assert f.known(2) >= set(cells)                                         # 밀린 칸이 끝 로봇에 도달


# ------------------------------------------------------------------------------------------------ 12~16 설계 A
def test_rah_window_disjoint_positions():
    f = _hfake(2, mode="R", protocol="e2e_message_arq", cap=4, window=3, stall_floor_s=60.0, stall_cap_s=120.0)
    pol = f.policy
    f.links([(0, 1)])
    cells = [(x, 2) for x in range(1, 21)]
    f.sense(0, cells)
    lost = set()
    raw = f.transport.enqueue

    def enqueue(message, **kw):
        if message.kind == MAP and not lost:
            lost.add(f.transport._key(message))
            _drop_first_send(f.transport, lost)
            lost.add("x")
        return raw(message, **kw)
    f.transport.enqueue = enqueue
    f.open()
    outs = pol.out_R[(0, 1)]
    assert len(outs) == 3
    sets = [set(ps) for _k, ps, _t in outs]
    assert all(not (a & b) for k, a in enumerate(sets) for b in sets[k + 1:])        # 서로소
    first_key, first_pos = outs[0][0], set(outs[0][1])
    f.tick(2)
    assert all(len(v) <= 3 for v in pol.out_R.values())
    assert f.transport.message_state(first_key) == "pending"
    acked = {(f._own_log[0][p][0] << 16) | f._own_log[0][p][1] for s in sets[1:] for p in s}
    assert acked <= pol.has[(0, 1)]                                        # 둘째·셋째는 첫째와 무관하게 확인됐다
    assert first_pos <= set(pol.pending[(0, 1)])                           # 첫째 칸은 아직 대기


def _gate_fake(**opts):
    f = _hfake(2, mode="R", protocol="tcp_like", **opts)
    f.links([(0, 1)])
    f.sense(0, [(1, 1), (2, 1)])
    f.open()
    f.tick(2)
    return f


def _ledger(f):
    return (int(f._msg_seq), f.transport.message_count(), f.policy.stats.messages, f.policy.stats.cells_sent,
            dict(f.policy.stats.pair_bytes))


def test_rah_late_binding_gates():
    # 연결이 없으면 관문 (b) 통과(첫 메시지)
    f = _hfake(2, mode="R", protocol="tcp_like")
    f.links([(0, 1)])
    f.sense(0, [(1, 1)])
    assert f.transport.tcp_connection(0, 1) is None
    f.open()
    assert len(_maps(f, 0)) == 1
    # 연결 대기열이 비어 있지 않으면 새 지도 메시지를 만들지 않는다(순번, 전송 장부, 공유 기록 불변)
    for spoil in ("waiting", "admits", "queue"):
        f = _gate_fake(sync_period=1e3)
        conn = f.transport.tcp_connection(0, 1)
        f.sense(0, [(7, 7)])
        saved = (conn.outstanding, conn.cwnd)
        if spoil == "waiting":
            conn.waiting.append(("dummy", None, b"x"))
        elif spoil == "admits":
            conn.outstanding, conn.cwnd = 10_000, 10_001.0
        else:
            f.transport.queued_bytes = lambda node: 10**7                  # 대기 시간 > 2초
        before = _ledger(f)
        f._gen3_enqueue(_comp(f.wire_state.adjacency), f.now)
        assert _ledger(f) == before, spoil
        assert f.policy.gate_deferrals["queue" if spoil == "queue" else "connection"] >= 1
        if spoil == "waiting":
            conn.waiting.clear()
        elif spoil == "admits":
            conn.outstanding, conn.cwnd = saved
        else:
            del f.transport.queued_bytes
        f._gen3_enqueue(_comp(f.wire_state.adjacency), f.now)
        assert (7, 7) in {c for m in _maps(f, 0) for c in _cells(m)}, spoil
    # 요약도 관문 (b)에 걸리면 미뤄지고 다음 마이크로스텝에 다시 본다
    f = _hfake(2, mode="R", protocol="tcp_like", sync_period=1e3)
    f.links([(0, 1)])
    f.sense(0, [(1, 1)])
    f.open()
    f.tick(2)
    f.links([])
    f.tick()
    f.links([(0, 1)])                                    # 다시 이웃: 요약이 즉시 필요
    conn = f.transport.tcp_connection(0, 1)
    conn.waiting.append(("dummy", None, b"x"))

    def plans0():
        return [m for m, _kw in f.controls_sent() if m.origin == 0]
    n_sync = len(plans0())
    f._gen3_enqueue(_comp(f.wire_state.adjacency), f.now)
    assert len(plans0()) == n_sync and (0, 1) in f.policy.sync_deferred
    conn.waiting.clear()
    f.now += 1.0
    f.transport.advance(f.now)
    f._gen3_enqueue(_comp(f.wire_state.adjacency), f.now)
    assert len(plans0()) == n_sync + 1 and (0, 1) not in f.policy.sync_deferred
    # 실제 에피소드: 정책 때문에 연결 대기열에 메시지가 쌓이지 않는다
    env = Gen3Env(num_agents=4, link_profile="rate1e4", share_policy=HYBRID_SHARE,
                  protocol=ProtocolConfig("tcp_like", encoding="compact", tcp_initial_rto_s=1.0), **SMALL)
    raw = env._gen3_enqueue
    waits = []

    def checked(comm_state, t_s):
        raw(comm_state, t_s)
        waits.append(sum(len(c.waiting) for c in env.transport._tcp_conns.values()))
    env._gen3_enqueue = checked
    env.reset(seed=2)
    _steps(env, 12)
    pol = env._gen3_share
    assert waits and max(waits) == 0 and pol.relay_messages + pol.direct_messages > 0
    env.close()


def _steps(env, k):
    pol = FrontierBaseline("r0_nearest")
    w = env.action_width
    out = []
    for _ in range(k):
        obs, _r, term, trunc, info = env.step([(int(v) % w, int(v) // w) for v in pol.act(env)])
        out.append(info)
        if term or trunc:
            break
    return out


def test_rah_stall_cap_abandons_and_rewinds():
    f = _hfake(2, mode="R", protocol="tcp_like", stall_floor_s=2.0, stall_kappa=2.0)
    f.links([(0, 1)])
    cells = [(3, 3), (4, 3)]
    f.sense(0, cells)
    original_profile = f.transport.profile
    f.transport.profile = replace(original_profile, provenance={}, fixed_frame_loss=1.0, max_link_retries=0)
    conn = TcpConnection(f.protocol)
    conn.rtt_sample(0.01)
    conn.rto = 4.0
    f.transport._tcp_conns[(0, 1)] = conn
    f.open()
    key = f.policy.out_R[(0, 1)][0][0]
    assert f.policy.stall_timer(f, f.transport, 0, 1) == 2.0
    f.tick(4)
    assert f.transport.message_state(key) == "pending" and f.policy.stall_abandons == 0
    assert f.transport._pending[key][2] == 0
    f.tick(3)
    assert f.transport._pending[key][2] == 1
    assert f.policy.stall_abandons == 0  # second attempt has waited less than its 3.12 s channel budget
    f.tick(1)
    assert f.policy.stall_abandons == 1 and f.policy.stats.rewinds == 1
    assert f.transport.metrics()["drop_reasons"]["abandoned"] == 1
    assert f.transport.message_state(key) == "exhausted"
    resent = [m for m in _maps(f, 0) if f.transport._key(m) != key]
    assert resent and set(_cells(resent[0])) == set(cells)                 # 같은 칸이 새 메시지로 다시 나갔다
    f.transport.profile = original_profile
    f.tick(12)
    assert f.known(1) >= set(cells) and not f.policy.out_R
    m = f.transport.metrics()
    assert m["app_bytes_generated"] == m["app_bytes_delivered"] + m["app_bytes_dropped"] + m["app_bytes_in_flight"]
    assert m["app_bytes_in_flight"] >= 0 and m["app_bytes_dropped"] >= f.transport._sizes[key]


def test_rah_adaptive_timer():
    assert rah_stall_timer((0.5, 0.25), 4.0, 2.0, 30.0, 1e4, 1.0) == 6.0
    assert rah_stall_timer((0.05, 0.01), 4.0, 2.0, 30.0, 1e4, 1.0) == 2.0              # 하한
    assert rah_stall_timer((5.0, 2.0), 4.0, 2.0, 30.0, 1e4, 1.0) == 30.0               # 상한
    assert math.isclose(rah_stall_timer(None, 4.0, 2.0, 30.0, 1e4, 1.0), 4.0 * (8 * 1500 / 1e4 + 1.0))
    assert math.isclose(rah_stall_timer(None, 2.0, 2.0, 30.0, 1.5e5, 0.6), max(2.0, 2.0 * (8 * 1500 / 9e4 + 1.0)))
    assert rah_stall_timer(None, 4.0, 2.0, 30.0, None, 1.0) == 30.0
    # 후퇴로 커진 RTO는 T_stall에 들어가지 않는다(표본 추정만 읽는다)
    f = _hfake(2, mode="R", protocol="tcp_like", stall_floor_s=1.0, stall_kappa=4.0)
    f.links([(0, 1)])
    conn = TcpConnection(f.protocol)
    f.transport._tcp_conns[(0, 1)] = conn
    conn.rtt_sample(0.2)
    f.policy._tcp, f.policy._eta, f.policy._timer, f.policy._rate = True, 1.0, {}, {}
    t1 = f.policy.stall_timer(f, f.transport, 0, 1)
    rto = conn.rto
    for k in range(4):
        conn.on_timeout(10.0 * (k + 1), 10.0 * (k + 1))
    assert conn.rto > rto
    f.policy._timer = {}
    assert f.policy.stall_timer(f, f.transport, 0, 1) == t1 == 4.0 * (0.2 + 4 * 0.1)


def _relay_time(ack_timeout, design_a):
    """삼각 억제 장면: i(1)가 A(0)에게서 받은 칸을 C(2)에게 처음 중계하는 시각."""
    f = HFake(3, protocol="e2e_message_arq", ack_timeout_s=ack_timeout, rate=1e5)
    f._gen3_share = make_policy(HYBRID_SHARE, 3, mode_lock="relay", design_a=design_a, sync_period=1e3)
    f.agent_positions = np.array([[0, 0], [1, 0], [2, 0]])                # 서로 가까워 A-C가 이웃으로 추정된다
    f.links([(0, 1), (1, 2)])                                              # 실제로는 A-C 링크가 없다
    cell = (6, 6)
    f.sense(0, [cell])
    f.open()
    for _ in range(30):
        f.tick()
        if any(m.origin == 1 and m.receiver == 2 and cell in _cells(m) for m in _maps(f)):
            return f.now
    return None


def test_rah_hold_separated_from_ack_timeout():
    a2, a10 = _relay_time(2.0, True), _relay_time(10.0, True)
    assert a2 is not None and a2 == a10                                    # 설계 A: 보류 = T_stall + 1초
    b2, b10 = _relay_time(2.0, False), _relay_time(10.0, False)
    assert b2 is not None and b10 is not None and b2 < b10                 # 끈 경우: 기존 규칙(규약 ACK 시간)


# ------------------------------------------------------------------------------------------------ 17 설계 A 끔 = syncb
def _rng_state(gen):
    return json.loads(json.dumps(gen.bit_generator.state, default=int))


def _fingerprint(share, options, steps=30, seed=4):
    env = Gen3Env(num_agents=6, link_profile="rate1e4", share_policy=share, share_options=options,
                  protocol=ProtocolConfig("tcp_like", encoding="compact", tcp_initial_rto_s=1.0), **SMALL)
    try:
        env.reset(seed=seed)
        pol = FrontierBaseline("r0_nearest")
        w = env.action_width
        trace = []
        for _ in range(steps):
            _obs, _r, term, trunc, info = env.step([(int(v) % w, int(v) // w) for v in pol.act(env)])
            trace.append(float(info["coverage"]).hex())
            if term or trunc:
                break
        from sim2d_gen3.metrics import d95_with_censoring
        d95 = d95_with_censoring([float.fromhex(v) for v in trace], steps, threshold=0.95)
        m = env.transport.metrics()
        keep = ("app_bytes_generated", "app_bytes_delivered", "app_bytes_dropped", "app_bytes_in_flight",
                "bytes_attempted", "drop_reasons", "retry_count", "link_retry_count")
        return {"trace": trace, "d95": tuple(d95), "transport": {k: m.get(k) for k in keep},
                "transport_rng": _rng_state(env.transport._rng), "env_rng": _rng_state(env.np_random),
                "beliefs": hashlib.sha256(np.ascontiguousarray(env.beliefs).tobytes()).hexdigest(),
                "messages": int(env._gen3_share.stats.messages)}
    finally:
        env.close()


def test_rah_design_a_off_equals_syncb_in_relay_mode():
    a = _fingerprint("neighbor_relay_syncb", {})
    b = _fingerprint(HYBRID_SHARE, {"design_a": False, "mode_lock": "relay"})
    assert a["messages"] > 0
    assert a == b


# ------------------------------------------------------------------------------------------------ 18~20 전송 추가분
def _transport(protocol, n=3, rate=1e5, **kw):
    cfg = ProtocolConfig(protocol, encoding="compact", **kw)
    tr = RealisticTransport(n, cfg, get_profile("rate1e4"), seed=5)
    rates = np.zeros((n, n))
    for a in range(n - 1):
        rates[a, a + 1] = rates[a + 1, a] = rate
    z = np.zeros((n, n))
    tr.set_link_state(LinkState(0.0, z + 5.0, z.astype(int), z + 30.0, rates, z, rates > 0))
    return tr


def _msg(seq, cells=3, origin=0, receiver=1, t=0.0):
    return _comm.Message(MAP, origin, origin, receiver, seq, t, [[k, 1, 1] for k in range(cells)])


def _ledger_ok(tr):
    m = tr.metrics()
    return (m["app_bytes_generated"] == m["app_bytes_delivered"] + m["app_bytes_dropped"] + m["app_bytes_in_flight"]
            and m["app_bytes_in_flight"] >= 0)


def test_rah_shared_channel_queue_and_timer():
    f = _hfake(16, mode="R", rate=1e5)
    f.link_profile = get_profile("sub_ghz_lowrate")
    f.links([(0, 1)])
    f.open()
    eta = f.link_profile.mac_efficiency
    budget = int(2 * 1e5 * eta / (8 * 16))
    f.transport._queued_bytes[0] = budget
    assert f.policy._queue_gate(f, f.transport, 0)
    f.transport._queued_bytes[0] += 1
    assert not f.policy._queue_gate(f, f.transport, 0)
    serial = 8 * 1500 * 16 / (1e5 * eta) + 1
    assert f.policy.stall_timer(f, f.transport, 0, 1) == pytest.approx(4 * serial)


def test_rah_abandon_keeps_window_during_source_transmission():
    tr = _transport("tcp_like", rate=1e3)
    msgs = [_msg(101, receiver=1), _msg(102, receiver=2)]
    for message in msgs:
        tr.enqueue(message)
    key = tr._key(msgs[1])
    conn = tr.tcp_connection(0, 2)
    queued = tr.queued_bytes(0)
    assert queued > 0
    assert not tr.abandon(key, wait_for_source=True)
    assert tr.message_state(key) == "pending"
    assert tr.queued_bytes(0) == queued and conn.outstanding > 0
    tr.advance(tr._events[0][0])
    assert tr.queued_bytes(0) == 0
    assert not tr.abandon(key, wait_for_source=True)  # second frame now on air
    source_finish = next(t for t, _, kind, (packet, *_) in tr._events
                         if kind == "finish" and packet[0] is msgs[1] and packet[3] == 0)
    tr.advance(source_finish)
    assert tr.abandon(key, wait_for_source=True)
    assert conn.outstanding == 0 and _ledger_ok(tr)
    tr.advance(8)
    assert tr.message_state(key) == "done"
    assert conn.samples == 0  # late ACK clears exhausted state without sampling


def test_rah_policy_keeps_window_during_source_backoff():
    f = _hfake(2, mode="R", stall_floor_s=2, stall_kappa=2, window=1)
    f.links([(0, 1)])
    tr = f.transport
    tr.profile = replace(tr.profile, provenance={}, fixed_frame_loss=1.0, max_link_retries=1, backoff_slot_s=10.0)
    f.sense(0, [(1, 2)])
    f.open()
    first = f.policy.out_R[(0, 1)][0]
    f.tick(3)
    assert any(kind == "backoff" and tr._key(packet[0]) == first[0] for _, _, kind, packet in tr._events)
    assert f.policy.out_R[(0, 1)] == [first]
    assert tr.message_state(first[0]) == "pending"
    assert f.policy.stall_abandons == 0
    assert tr.tcp_connection(0, 1).outstanding > 0 and _ledger_ok(tr)


@pytest.mark.parametrize("design_a,protocol,uses_floor", [
    (True, "tcp_like", True), (False, "tcp_like", False), (True, "e2e_message_arq", False),
])
def test_rah_rto_floor_scoped_to_design_a_tcp(design_a, protocol, uses_floor):
    f = _hfake(2, mode="R", protocol=protocol, design_a=design_a)
    f.links([(0, 1)])
    f.sense(0, [(1, 2)])
    f.open()
    kinds = {key[2] for key in f.transport._tcp_rto_floors}
    assert kinds == ({int(MAP), int(PLAN)} if uses_floor else set())
    if uses_floor:
        expected = 8 * 1500 / (1e5 * f.link_profile.mac_efficiency) + 1 + 2
        assert list(f.transport._tcp_rto_floors.values()) == pytest.approx(
            [expected] * len(f.transport._tcp_rto_floors))


def test_rah_direct_sort_cells_preserves_selected_cells_and_mtu():
    f = _hfake(2, mode="D", sort_cells=True)
    f.links([(0, 1)])
    f.sense(0, [(5, 5), (1, 2), (4, 2)])
    f.open()
    message, = _maps(f, 0)
    assert _cells(message) == [(1, 2), (4, 2), (5, 5)]
    assert len(encode_compact(message)) <= f.protocol.mtu


def test_rah_rho_uses_lossy_receiver_position_copy():
    env = _rho_env("cluttered_degraded", 4, 6.5e6,
                   positions=[[0, 0], [1, 0], [1, 0], [1, 0]], hw=(400, 600))
    policy = make_policy(HYBRID_SHARE, 4, position_receive_prob=0.5)
    policy._pos_view = np.full((4, 4, 2), np.nan)
    policy._pos_view[0] = [[0, 0], [1, 0], [400, 0], [np.nan, np.nan]]
    _, info = policy.rho_hat(env, _comp(env.wire_state.adjacency), 0)
    assert info["n_dom"] == 3  # self, near neighbour and unknown position


def test_rah_queue_deferral_counts_only_candidate_maps():
    f = _hfake(2, mode="R")
    f.links([(0, 1)])
    f.transport._queued_bytes[0] = 100_000
    f.open()
    assert f.policy.gate_deferrals["queue"] == 0
    f.sense(0, [(1, 2)])
    f.open()
    assert f.policy.gate_deferrals["queue"] == 1
    assert not _maps(f, 0)


def test_rah_rtt_samples_when_ack_takes_longer_than_initial_rto():
    # A 3-hop no-loss exchange whose ACK cannot return within the initial RTO.
    tr = _transport("tcp_like", n=4, rate=1e3)
    message = _msg(101, cells=50, receiver=3)
    tr.enqueue(message, tcp_rto_floor_s=12.0)
    tr.advance(12)
    assert tr.message_state(tr._key(message)) == "done"
    conn = tr.tcp_connection(0, 3)
    assert conn.samples == 1 and conn.srtt > 1.0 and conn.timeouts == 0
    assert rah_stall_timer(tr.rtt_estimate(0, 3), 2, 2, 30, 1e5, 1) > 5

    # A retransmitted message still has no unambiguous RTT sample.
    retry = _transport("tcp_like", n=4, rate=1e3)
    retry.enqueue(message)
    retry.advance(12)
    assert retry.message_state(retry._key(message)) == "done"
    retry_conn = retry.tcp_connection(0, 3)
    assert retry_conn.timeouts > 0 and retry_conn.samples == 0


def test_transport_v31_rejects_bool_timing_args():
    tr = _transport("tcp_like")
    msg = _msg(101)
    with pytest.raises(ValueError):
        tr.enqueue(msg, tcp_rto_floor_s=True)
    tr.enqueue(msg)
    key = tr._key(msg)
    with pytest.raises(ValueError):
        tr.abandon(key, tcp_stall_s=True)
    with pytest.raises(ValueError):
        tr.abandon(key, tcp_stall_s=-1.0)


@pytest.mark.parametrize("protocol", ["e2e_message_arq", "fragment_selective_repeat", "tcp_like"])
def test_transport_abandon(protocol):
    tr = _transport(protocol)
    m1 = _msg(1)
    tr.enqueue(m1)
    k1 = tr._key(m1)
    assert tr.message_state(k1) == "pending"
    assert tr.abandon(k1) is True and tr.message_state(k1) == "exhausted"
    assert tr.metrics()["drop_reasons"]["abandoned"] == 1
    before = (tr.metrics(), set(tr._pending), set(tr._unack_exhausted))
    assert tr.abandon((0, 1, int(MAP), 999, 1)) is False                    # 모르는 키
    assert tr.abandon(k1) is False                                          # 이미 pending이 아님
    assert (tr.metrics(), set(tr._pending), set(tr._unack_exhausted)) == before
    tr.advance(1.0)                                                         # 늦은 확인이 오면 done
    assert tr.message_state(k1) == "done" and _ledger_ok(tr)
    m2 = _msg(2)
    tr.enqueue(m2)
    tr.advance(2.0)
    k2 = tr._key(m2)
    assert tr.message_state(k2) == "done" and tr.abandon(k2) is False        # 확인된 키
    assert tr.metrics()["drop_reasons"]["abandoned"] == 1


def test_transport_abandon_tcp_waiting_and_inflight():
    tr = _transport("tcp_like", rate=1e4, tcp_initial_cwnd_mss=1)
    big = [_msg(k, cells=600) for k in range(1, 4)]                         # 창 1 MSS: 둘째부터 대기열
    assert 1460 // 2 < len(encode_compact(big[0])) <= 1500
    for m in big:
        tr.enqueue(m)
    conn = tr.tcp_connection(0, 1)
    keys = [tr._key(m) for m in big]
    assert keys[0] in conn.inflight and [w[0] for w in conn.waiting] == keys[1:]
    sent = []
    raw = tr._send
    tr._send = lambda message, *a, **kw: (sent.append(tr._key(message)), raw(message, *a, **kw))[1]
    assert tr.abandon(keys[1]) is True                                      # 대기열에서 지운다
    assert [w[0] for w in conn.waiting] == [keys[2]]
    out0 = conn.outstanding
    assert tr.abandon(keys[0]) is True                                      # 송신 중: 미결 바이트를 풀고 방출
    assert conn.outstanding < out0 or keys[2] in conn.inflight
    assert keys[2] in conn.inflight and not conn.waiting
    tr.advance(30.0)
    assert keys[1] not in sent                                              # 포기된 대기 메시지는 처음 송신이 없다
    assert tr.message_state(keys[1]) == "exhausted"
    assert tr.message_state(keys[2]) == "done" and tr.message_state(keys[0]) == "done"   # 늦은 확인
    assert tr.metrics()["drop_reasons"]["abandoned"] == 2 and _ledger_ok(tr)


def _transport_run(read_rtt):
    tr = _transport("tcp_like", rate=1e5)
    seen = []
    for k in range(1, 9):
        tr.advance(float(k))
        tr.enqueue(_msg(k, cells=20, t=float(k)))
        tr.advance(float(k) + 0.5)
        if read_rtt:
            seen.append(tr.rtt_estimate(0, 1))
            seen.append(tr.rtt_estimate(1, 0))
    return tr, seen


def test_transport_abandon_unused_unchanged():
    a, _ = _transport_run(False)
    b, seen = _transport_run(True)
    ma, mb = a.metrics(), b.metrics()
    assert "abandoned" not in ma["drop_reasons"] and ma == mb
    assert _rng_state(a._rng) == _rng_state(b._rng) and any(s is not None for s in seen)
    base_keys = {"bytes_generated", "bytes_attempted", "drop_reasons", "retry_count", "app_bytes_generated",
                 "app_bytes_dropped", "tcp_timeouts", "tcp_rtt_samples", "tcp_held_messages", "tcp_connections"}
    assert base_keys <= set(ma) and not any("abandon" in k or "rtt_estimate" in k for k in ma)


def test_transport_rtt_estimate_readonly():
    tr = _transport("tcp_like")
    assert tr.rtt_estimate(0, 1) is None                                    # 연결 없음
    tr.enqueue(_msg(1))
    assert tr.rtt_estimate(0, 1) is None                                    # 표본 없음
    tr.advance(1.0)
    conn = tr.tcp_connection(0, 1)
    state = (tr.metrics(), conn.srtt, conn.rttvar, conn.rto, conn.cwnd, conn.samples, tr._serial,
             _rng_state(tr._rng), len(tr._events))
    est = tr.rtt_estimate(0, 1)
    assert est == (conn.srtt, conn.rttvar) and est[0] > 0
    assert tr.rtt_estimate(1, 0) is None
    assert (tr.metrics(), conn.srtt, conn.rttvar, conn.rto, conn.cwnd, conn.samples, tr._serial,
            _rng_state(tr._rng), len(tr._events)) == state
    assert _transport("e2e_message_arq").rtt_estimate(0, 1) is None


# ------------------------------------------------------------------------------------------------ 21~26 계약
@pytest.mark.parametrize("act", ["send", "abandon"])
@pytest.mark.parametrize("phase", CALLBACK_PHASES)
def test_rah_callbacks_do_not_send_or_abandon(phase, act):
    f = _hfake(2, mode="R", protocol="e2e_message_arq", sync_period=1.0)
    f.links([(0, 1)])
    f.sense(0, [(1, 1)])
    f.sense(1, [(9, 9)])
    pol = f.policy
    original = getattr(pol, phase) if phase != "accept_map" else pol.accept_map
    hits = []

    def rogue(env, message, *rest):
        tr = env._ensure_transport()
        hits.append(phase)
        before = (_transport_mark(tr), int(env._msg_seq))
        try:
            if act == "send":
                tr.enqueue(_comm.Message(MAP, 1, 1, 0, 777, env.now, [[2, 2, 1]]))
            else:
                key = next(iter(tr._pending), (0, 1, int(MAP), 1, 1))
                tr.abandon(key)
        finally:
            assert (_transport_mark(tr), int(env._msg_seq)) == before            # 부작용 전에 막혔다
        return original(env, message, *rest)
    setattr(pol, phase, rogue)
    f.open()
    with pytest.raises(ShareContractError, match="contract C1"):
        for _ in range(6):
            f.tick()
    assert hits and not {"enqueue", "_send", "_ack", "abandon"} & set(f.transport.__dict__) - {"enqueue"}


def test_env_callback_mark_covers_abandon():
    for mutate in ("pending", "exhausted"):
        f = _hfake(2, mode="R", protocol="e2e_message_arq")
        f.links([(0, 1)])
        f.sense(0, [(1, 1)])
        f.sense(1, [(9, 9)])
        pol = f.policy
        original = pol.on_delivered

        def sneaky(env, message, added, mutate=mutate):
            tr = env._ensure_transport()
            if mutate == "pending" and tr._pending:
                tr._pending.pop(next(iter(tr._pending)))             # 차단 목록을 우회한 포기
            else:
                tr._unack_exhausted.add(("x",))
            return original(env, message, added)
        pol.on_delivered = sneaky
        f.open()
        with pytest.raises(ShareContractError, match="changed the transport"):
            for _ in range(6):
                f.tick()
    # 기존 기준선 정책의 실제 에피소드는 지문 비교에 걸리지 않는다
    env = Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy="delta_crdt",
                  protocol=ProtocolConfig("e2e_message_arq", encoding="compact"), **SMALL)
    env.reset(seed=1)
    _steps(env, 3)
    env.close()


def test_rah_capabilities_enforced():
    f = _hfake(4, mode="D", protocol="e2e_message_arq", sync_period=1.0)
    f.links([(0, 1), (1, 2), (2, 3)])
    f.cap_override = {2: {_CAP_EXPORT: False}}                             # 2는 내보내기 불가
    for i in range(4):
        f.sense(i, [(i + 1, 1)])
    f.status[3] = SHUT
    f.links([(0, 1), (1, 2), (2, 3)])                                      # 3은 꺼져 링크가 없다
    f.open()
    for _ in range(4):
        f.tick()
    assert not [m for m, _kw in f.sent if m.origin == 2]                    # 지도도 요약도 보내지 않는다
    assert not [m for m, _kw in f.sent if m.receiver == 3]                  # 꺼진 로봇은 대상이 아니다
    assert [m for m, _kw in f.sent if m.origin == 0 and m.kind == PLAN]     # 요약은 끝점 + 내보내기 송신자만
    caps = f._capability_table()
    for m, _kw in f.sent:
        assert caps[m.sender, _CAP_ENDPOINT] and caps[m.sender, _CAP_EXPORT] and caps[m.receiver, _CAP_ENDPOINT]


def test_rah_option_schema_and_guard():
    from sim2d_gen3.experiment.levels import check_share_protocol, normalize_share_options
    from sim2d_gen3.share_baselines.arm import normalized_share_options
    assert validate_options(HYBRID_SHARE, {"mode_lock": "relay"}) == {"mode_lock": "relay"}
    assert validate_options(HYBRID_SHARE, {"window": "3", "design_a": "false", "stall_kappa": 2}) == \
        {"design_a": False, "stall_kappa": 2.0, "window": 3}
    bad = [{"nope": 1}, {"window": "x"}, {"window": True}, {"mode_lock": "fast"}, {"window": 9}, {"window": 0},
           {"theta_hi": 0.0}, {"stall_kappa": 0}, {"theta_lo": 0.3}, {"theta_hi": 0.1},
           {"stall_floor_s": 40.0}, {"stall_cap_s": 3.0}, {"theta_lo": 0.2, "theta_hi": 0.2}, {"hold_s": 2.0},
           {"representation": "shi_r"}, {"position_receive_prob": 0.0}, {"cap_direct": 0}]
    for opts in bad:
        for fn in (lambda o: normalized_share_options(HYBRID_SHARE, o), lambda o: normalize_share_options(HYBRID_SHARE, o),
                   lambda o: make_policy(HYBRID_SHARE, 3, **o)):
            with pytest.raises(ValueError):
                fn(opts)
    assert validate_options(HYBRID_SHARE, {"stall_floor_s": 30.0}) == {"stall_floor_s": 30.0}
    for proto, enc in (("unreliable", "compact"), ("hop_arq_only", "compact"), ("tcp_like", "json"),
                       ("dds_reliable_like", "compact"), ("e2e_message_arq", "json")):
        with pytest.raises(ValueError):
            check_share_protocol(HYBRID_SHARE, proto, enc)
    for proto in ("e2e_message_arq", "fragment_selective_repeat", "tcp_like"):
        check_share_protocol(HYBRID_SHARE, proto, "compact")
    pol = make_policy(HYBRID_SHARE, 3, window=1)
    assert pol.options == {"window": 1} and pol.opt["cap"] == 400 and pol.opt["window"] == 1
    env = Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy=HYBRID_SHARE,
                  share_options={"window": 1.0}, protocol=ProtocolConfig("tcp_like", encoding="compact"), **SMALL)
    env.reset(seed=1)
    _steps(env, 2)
    summary = env.gen3_summary()["share"]
    assert summary["options"] == {"window": 1} == validate_options(HYBRID_SHARE, {"window": 1.0})
    env.close()
    env = Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy=HYBRID_SHARE,
                  protocol=ProtocolConfig("tcp_like", encoding="compact"), **SMALL)
    env.reset(seed=1)
    _steps(env, 2)
    assert "options" not in env.gen3_summary()["share"]                      # 기본값은 기록하지 않는다
    with pytest.raises(ValueError, match="acknowledged protocol"):
        bad_env = Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy=HYBRID_SHARE,
                          protocol=ProtocolConfig("unreliable", encoding="compact"), **SMALL)
        bad_env.reset(seed=1)
    env.close()


def test_rah_arm_identity():
    from sim2d_gen3.link_profiles import profile_hash
    from sim2d_gen3.share_baselines.arm import arm_identity, arm_traits, check_arm_runtime
    from sim2d_gen3.transport import protocol_record
    assert arm_traits(HYBRID_SHARE, {"window": 3}, "compact") == {"representation": "compact", "direct": False}
    proto = ProtocolConfig("tcp_like", encoding="compact", tcp_initial_rto_s=1.0)

    def ident(opts):
        return arm_identity(share=HYBRID_SHARE, share_options=opts, protocol_record=protocol_record(proto),
                            profile="wifi24_office", profile_hash=profile_hash(get_profile("wifi24_office")))
    a, b, c = ident({"window": 3}), ident({"window": 3.0}), ident({"window": 1})
    assert a["arm_id"] == b["arm_id"] != c["arm_id"]
    assert a["identity"]["share_options"] == {"window": 3} and a["identity"]["direct"] is False
    env = Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy=HYBRID_SHARE, share_options={"window": 3},
                  protocol=proto, **SMALL)
    env.reset(seed=1)
    _steps(env, 3)
    assert env._gen3_share.stats.messages > 0
    check_arm_runtime(env, a["identity"])
    env.close()


# ------------------------------------------------------------------------------------------------ 26 정보 경계(대리 객체)
class BoundaryError(AssertionError):
    pass


class _Owned:
    """소유자 검사 대리 객체. ``owner(key)``가 처리 중인 로봇(``policy._acting``)이 아니면 실패한다."""

    def __init__(self, inner, policy, owner, what):
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_policy", policy)
        object.__setattr__(self, "_owner", owner)
        object.__setattr__(self, "_what", what)

    def _check(self, key):
        acting = self._policy._acting
        who = self._owner(key)
        if acting is None or who != acting:
            raise BoundaryError(f"{self._what}[{key!r}] read while acting for {acting}")

    def __getitem__(self, key):
        self._check(key)
        return self._inner[key]

    def __setitem__(self, key, value):
        self._check(key)
        self._inner[key] = value

    def __delitem__(self, key):
        self._check(key)
        del self._inner[key]

    def __contains__(self, key):
        self._check(key)
        return key in self._inner

    def get(self, key, default=None):
        self._check(key)
        return self._inner.get(key, default)

    def setdefault(self, key, default=None):
        self._check(key)
        return self._inner.setdefault(key, default)

    def pop(self, key, *default):
        self._check(key)
        return self._inner.pop(key, *default)

    def items(self):                                     # 정산 순회: 키마다 처리 로봇을 바꾸는 쪽은 정책이다
        return self._inner.items()

    def __iter__(self):
        return iter(self._inner)

    def __len__(self):
        return len(self._inner)

    def __bool__(self):
        return bool(self._inner)


def _row_owner(key):
    return int(key[0]) if isinstance(key, tuple) else int(key)


class _WireProxy:
    def __init__(self, wire, policy):
        self._wire, self._policy = wire, policy

    def __getattr__(self, name):
        value = getattr(self._wire, name)
        if name in ("rate_bps", "adjacency", "dist_m", "per_ref", "snr_db", "n_walls"):
            return _Owned(value, self._policy, _row_owner, f"wire_state.{name}")
        return value


class _TransportProxy:
    def __init__(self, tr, policy):
        self._tr, self._policy = tr, policy

    def _own(self, origin, what):
        if self._policy._acting is None or int(origin) != self._policy._acting:
            raise BoundaryError(f"transport.{what} for origin {origin} while acting for {self._policy._acting}")

    def message_state(self, key):
        self._own(key[0], "message_state")
        return self._tr.message_state(key)

    def abandon(self, key, **kwargs):
        self._own(key[0], "abandon")
        return self._tr.abandon(key, **kwargs)

    def rtt_estimate(self, origin, receiver):
        self._own(origin, "rtt_estimate")
        return self._tr.rtt_estimate(origin, receiver)

    def tcp_connection(self, origin, receiver):
        self._own(origin, "tcp_connection")
        return self._tr.tcp_connection(origin, receiver)

    def queued_bytes(self, node):
        self._own(node, "queued_bytes")
        return self._tr.queued_bytes(node)

    def enqueue(self, message, *a, **kw):
        self._own(message.origin, "enqueue")
        return self._tr.enqueue(message, *a, **kw)

    def __getattr__(self, name):
        if name in ("_pending", "_unack_exhausted", "_tcp_conns", "_queues", "_delivered", "_events"):
            raise BoundaryError(f"transport.{name} is not an accessor")
        return getattr(self._tr, name)


class _EnvProxy:
    def __init__(self, env, policy):
        object.__setattr__(self, "_env", env)
        object.__setattr__(self, "_policy", policy)

    def __getattr__(self, name):
        env, pol = self._env, self._policy
        if name == "wire_state":
            return _WireProxy(env.wire_state, pol)
        if name in ("beliefs", "_own_log"):
            return _Owned(getattr(env, name), pol, int, name)
        if name == "_ensure_transport":
            return lambda: _TransportProxy(env._ensure_transport(), pol)
        if name in ("transport", "_transport", "gt_map", "_gen3_share"):
            raise BoundaryError(f"env.{name} is not policy information")
        return getattr(env, name)

    def __setattr__(self, name, value):
        setattr(self._env, name, value)


def _guard_policy(pol):
    for name in ("know", "stamp", "own_ptr"):
        setattr(pol, name, _Owned(getattr(pol, name), pol, int, name))
    for name in ("has", "pending", "pending_D", "seen", "seen_D", "out_R", "out_D", "has_sync", "sync_out",
                 "last_sync_t", "last_sync_known"):
        setattr(pol, name, _Owned(getattr(pol, name), pol, _row_owner, name))
    cls = type(pol)
    for name in ("enqueue", "on_delivered", "on_other", "accept_map"):
        method = getattr(cls, name)
        setattr(pol, name, (lambda m: (lambda env, *a: m(pol, _EnvProxy(env, pol), *a)))(method))


@pytest.mark.parametrize("profile,lock", [
    ("rate1e4", "auto"), ("wifi24_office", "auto"), ("wifi24_office", "direct"), ("cluttered_degraded", "auto"),
])
def test_rah_information_boundary(profile, lock):
    env = Gen3Env(num_agents=4, link_profile=profile, share_policy=HYBRID_SHARE, share_options={"mode_lock": lock},
                  protocol=ProtocolConfig("tcp_like", encoding="compact", tcp_initial_rto_s=1.0), **SMALL)
    env.reset(seed=3)
    _guard_policy(env._gen3_share)
    infos = _steps(env, 10)
    pol = env._gen3_share
    assert infos and pol.stats.messages > 0 and pol.stats.cells_received > 0
    if profile == "wifi24_office":
        assert pol.direct_messages > 0
    # 대리 객체가 실제로 위반을 잡는다(다른 로봇의 사전, 믿음, 다른 출발지의 전송 상태)
    pol._acting = 0
    with pytest.raises(BoundaryError):
        pol.know[1]
    with pytest.raises(BoundaryError):
        pol.has.get((1, 0))
    with pytest.raises(BoundaryError):
        _EnvProxy(env, pol).beliefs[2]
    with pytest.raises(BoundaryError):
        _EnvProxy(env, pol)._ensure_transport().rtt_estimate(1, 0)
    with pytest.raises(BoundaryError):
        _EnvProxy(env, pol).wire_state.rate_bps[1]
    pol._acting = None
    env.close()
