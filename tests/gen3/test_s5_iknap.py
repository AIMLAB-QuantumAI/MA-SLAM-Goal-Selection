"""[S5] IK ``iknap_dist``와 절제 변형 IK-B(명세 `docs/research/proposal/20261215_s5_baseline_fidelity_spec.md` 3.4절 IK 24개,
IK-B 4개 시험).

풀이만 따로 보는 시험은 ``_solver``(대역 환경에서 ``_solve``를 직접 부름, 용량은 ``pol.capacity``를 덮어 정확한 바이트로 고정)를, 송신
경로 전체를 보는 시험은 ``_ik``(첫 ``enqueue`` 포함 실제 경로)를 쓴다. 칸 50개 한 묶음(좌표 (0..49, 0))은 부호화 길이가 정확히 162 B
(머리 49 + 좌표 100 + 값 13, 16 B 올림 11단위)이고 100칸은 274 B(18단위), 150칸은 387 B(25단위)다.
"""
import itertools
import math
from types import SimpleNamespace

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d_gen3.env import Gen3Env
from sim2d_gen3.link_profiles import get_profile
from sim2d_gen3.share import HYBRID_SHARE, HybridRahPolicy, make_policy, rah_frame_fit, validate_options
from sim2d_gen3.share_baselines import iknap as K
from sim2d_gen3.share_baselines.iknap import IKnapPolicy
from sim2d_gen3.transport import ProtocolConfig, encode_compact

from .test_share_hybrid import (SMALL, BoundaryError, HFake, _comp, _guard_policy, _maps, _Owned, _rho_env, _row_owner,
                                _steps)

MAP, PLAN = _comm.MessageKind.MAP_DELTA, _comm.MessageKind.PLAN
IK = "iknap_dist"
LADDER = HybridRahPolicy.FRAME_LADDER


# ------------------------------------------------------------------------------------------------ 도우미
def _row(n, y0=0):
    """64 폭 지도에서 y0행부터 이어 쓴 칸 n개(칸당 좌표 2 B)."""
    return [(k % 64, y0 + k // 64) for k in range(n)]


def _units(w, u=16):
    return -(-int(w) // u)


def _mk_env(n, links, protocol="e2e_message_arq", rate=1e5, **fake):
    f = HFake(n, protocol=protocol, rate=rate, **fake)
    f.links(list(links))
    return f


def _solver(n, cells, **opts):
    """로봇 0이 ``cells``를 센 로그를 가지고 1 ... n-1이 모두 같은 성분 구성원인 상태(첫 ``enqueue`` 없이). 대기 칸은 로그 전체."""
    f = _mk_env(n, [(0, j) for j in range(1, n)])
    f._gen3_share = make_policy(IK, n, **opts)
    f.sense(0, cells)
    pol = f.policy
    members = list(range(1, n))
    for j in members:
        pol._queue_new_direct(0, j, len(f._own_log[0]))
    return f, pol, members


def _solve(f, pol, members, cap):
    pol.capacity = lambda env, i, cap=float(cap): cap
    return pol._solve(f, 0, members, f._own_log[0])


def _ik(n=2, sense=None, links=None, cap=None, rate=1e5, pre=None, **opts):
    """첫 ``enqueue``까지 마친 실제 경로. ``cap``이 있으면 풀이 용량을 그 바이트로 고정하고 ``pre(f)``는 첫 ``enqueue`` 앞에 부른다."""
    f = _mk_env(n, links if links is not None else [(0, j) for j in range(1, n)], rate=rate)
    f._gen3_share = make_policy(IK, n, **opts)
    if cap is not None:
        f.policy.capacity = lambda env, i, cap=float(cap): cap
    for i, cells in (sense or {}).items():
        f.sense(i, cells)
    if pre is not None:
        pre(f)
    f.open()
    return f


def _sent_cells(f, origin=0, receiver=None):
    out = []
    for m in sorted(_maps(f, origin), key=lambda m: m.seq):
        if receiver is None or m.receiver == receiver:
            out.extend((int(x), int(y)) for x, y, _v in m.payload)
    return out


def _signature(f, kind=None):
    return [(int(m.kind), m.origin, m.sender, m.receiver, m.seq, float(m.created_tick), repr(m.payload),
             tuple(sorted((k, repr(v)) for k, v in kw.items()))) for m, kw in f.sent if kind is None or m.kind == kind]


def _episode(policy, steps=40):
    f = HFake(3, protocol="e2e_message_arq", rate=1e5)
    f._gen3_share = policy
    f.links([(0, 1), (1, 2)])
    f.sense(0, [(x, 3) for x in range(1, 30)])
    f.sense(1, [(40, 40), (41, 40)])
    f.open()
    modes = []
    for k in range(steps):
        if k == 5:
            f.sense(0, [(5, 9), (6, 9)])
        if k == 10:
            f.sense(2, [(50, 10), (51, 10)])
        f.tick()
        modes.append("".join(f.policy.mode))
    return f, modes


def _brute(ws, vs, rs, cap):
    best = None
    for combo in itertools.product(*[range(len(w)) for w in ws]):
        if sum(ws[r][k] for r, k in enumerate(combo)) > cap:
            continue
        val = (sum(vs[r][k] for r, k in enumerate(combo)), -sum(rs[r][k] for r, k in enumerate(combo)), tuple(combo))
        if best is None or val[:2] > best[:2] or (val[:2] == best[:2] and val[2] > best[2]):
            best = val
    return best


def _costs_of(cells, bundle, lookahead=8, sort=False, cap_direct=400, mtu=1500):
    xy = np.array([[x, y] for x, y in cells], dtype=np.int64)
    return K.prefix_costs(xy[:lookahead * bundle], bundle, lookahead, cap_direct, mtu, LADDER, sort)


# ------------------------------------------------------------------------------------------------ IK 3.4절
def test_ik_mckp_matches_bruteforce():
    rng = np.random.default_rng(5)
    for _trial in range(300):
        m = int(rng.integers(1, 6))                                  # 수신자 5명 이하
        ws, vs, rs = [], [], []
        for _r in range(m):
            w, v, b = [0], [0], [0]
            for _k in range(int(rng.integers(1, 4))):                # 선택지 4개 이하(k = 0 포함)
                w.append(w[-1] + int(rng.integers(1, 8)))
                v.append(v[-1] + int(rng.integers(1, 60)))
                b.append(b[-1] + int(rng.integers(10, 130)))
            ws.append(w)
            vs.append(v)
            rs.append(b)
        cap = int(rng.integers(0, 25))
        best = _brute(ws, vs, rs, cap)
        got = K.solve_mckp(ws, vs, rs, cap)
        total = (sum(vs[r][k] for r, k in enumerate(got)), -sum(rs[r][k] for r, k in enumerate(got)), tuple(got))
        assert sum(ws[r][k] for r, k in enumerate(got)) <= cap
        assert total[0] == best[0]                                   # 총 효용이 전수 탐색과 같다
        assert total == best                                         # 같은 효용 안의 동점 규칙(바이트, 앞선 수신자)까지 같다


def test_ik_selected_weight_within_capacity():
    # 경계: 한 묶음 162 B = 11단위. B_i 175 B = 10단위이면 바이트로는 들어가나 단위로는 들어가지 않는다
    cells = _row(50)
    c_k, w_k = _costs_of(cells, 50)
    assert c_k == [0, 50] and w_k == [0, 162] and _units(162) == 11
    assert K.solve_mckp([[0, 11]], [[0, 50]], [[0, 162]], 10) == [0]
    assert K.solve_mckp([[0, 11]], [[0, 50]], [[0, 162]], 11) == [1]
    for cap, k_want in ((175, 0), (176, 1)):
        f, pol, members = _solver(2, cells)
        _solve(f, pol, members, cap)
        got = len(pol.carry.get((0, 1), []))
        assert got == (50 if k_want else 0)
        w = w_k[k_want]
        assert _units(w) <= cap // 16 and w <= cap                   # 두 부등식이 모두 성립한다
        assert (pol.ik_all_fit_solves, pol.ik_zero_capacity_solves) == ((1, 0) if k_want else (0, 1))
    # 무작위 다중 수신자: 올림 가중치 합 <= 용량 단위 수, 바이트 합 <= 용량
    rng = np.random.default_rng(11)
    for _trial in range(25):
        n_rec = int(rng.integers(1, 5))
        m = int(rng.integers(20, 350))
        pick = rng.permutation(64 * 64)[:m]
        cells = [(int(v % 64), int(v // 64)) for v in pick]
        bundle = int(rng.choice([25, 50, 100]))
        cap = float(rng.integers(60, 3000))
        f, pol, members = _solver(n_rec + 1, cells, ik_bundle=bundle)
        _solve(f, pol, members, cap)
        c_k, w_k = _costs_of(cells, bundle)
        chosen = [c_k.index(len(pol.carry[(0, j)])) for j in members if (0, j) in pol.carry]
        assert sum(_units(w_k[k]) for k in chosen) <= int(cap // 16) and sum(w_k[k] for k in chosen) <= cap


def test_ik_capacity_formula_no_reservation():
    # (a) 식: c x r x eta x period_s / (8 x n_dom), 풀이가 쓴 용량과 같다
    for c, period, rate in ((0.5, 5.0, 1e4), (0.25, 1.0, 3e4), (1.0, 2.0, 8e3), (0.5, 5.0, 1.5e5)):
        f = _ik(3, sense={0: _row(10)}, rate=rate, c=c, period_s=period)
        pol = f.policy
        want = c * rate * float(f.link_profile.mac_efficiency) * period / (8.0 * pol._domains[0])
        assert pol._domains[0] == 1 and pol.capacity(f, 0) == pytest.approx(want) and pol._cap_bytes[0] == pytest.approx(want)
    # (b) 예약이 없다: 머리 49 + 50칸(162 B)이 정확히 들어가는 용량(176 B)에서 보내고 175 B에서는 보내지 못한다
    sent = {}
    for rate in (1408.0, 1400.0):                                    # c 1.0, 주기 1 s, n_dom 1: B = rate / 8
        f = _ik(2, sense={0: _row(50)}, rate=rate, c=1.0, period_s=1.0)
        assert f.policy._cap_bytes[0] == pytest.approx(rate / 8.0)
        sent[rate] = len(_maps(f, 0))
    assert sent == {1408.0: 1, 1400.0: 0}
    # (c) 이웃이 없으면 풀지 않는다
    g = _ik(2, sense={0: _row(50)}, links=[])
    assert g.policy.ik_solves == 0 and g.policy.capacity(g, 0) is None and not _maps(g)


def test_ik_header_charged_once_per_selected_receiver():
    cells = _row(50)
    sel = {}
    for cap in (176, 351, 352, 486, 527, 528):
        n_rec = 3 if cap >= 486 else 2
        f, pol, members = _solver(n_rec + 1, cells)
        _solve(f, pol, members, cap)
        sel[cap] = sorted(j for (_i, j) in pol.carry)
        assert pol.ik_selected_items == len(sel[cap]) and pol.ik_selected_cells == 50 * len(sel[cap])
    # 한 수신자분(h + 한 묶음 = 11단위)만 들어가는 용량에서 한 명을 고르고(0명이 아니다) 고르지 않은 수신자에는 비용이 없다
    assert sel[176] == [1] and sel[351] == [1]
    assert sel[352] == [1, 2]                                        # 두 수신자분(22단위)이 들어가면 둘
    assert len(sel[527]) == 2 and sel[528] == [1, 2, 3]              # 세 수신자분은 33단위
    # 실제 제출 바이트: 고르지 않은 수신자 몫은 없다
    f = _ik(3, sense={0: cells}, cap=176)
    assert {m.receiver for m in _maps(f, 0)} == {1} and f.policy.ik_used_bytes == 162
    f = _ik(3, sense={0: cells}, cap=352)
    assert {m.receiver for m in _maps(f, 0)} == {1, 2} and f.policy.ik_used_bytes == 324


def test_ik_option_cost_equals_submitted_bytes():
    rng = np.random.default_rng(5)
    checked = 0
    # (a) 순수 함수: 접두 k묶음의 비용이 같은 칸을 기본 D 루프(rah_frame_fit)가 낸 메시지 열의 부호화 길이 합과 같다. 칸 정렬 포함,
    #     cap_direct 초과와 MTU 맞춤(좌표 차분이 큰 표본으로 칸 수가 줄어듦) 표본 포함
    for _trial in range(30):
        n = int(rng.integers(1, 900))
        side = int(rng.choice([64, 512]))
        pts = rng.permutation(side * side)[:n]
        xy = np.array([[v % side, v // side] for v in pts], dtype=np.int64)
        bundle = int(rng.choice([25, 50, 100, 350]))
        for sort in (False, True):
            cells, costs = K.prefix_costs(xy, bundle, 8, 400, 1500, LADDER, sort)
            for k in range(1, len(cells)):
                rows = [[int(x), int(y), 1] for x, y in xy[:cells[k]]]
                a, tot, parts = 0, 0, 0
                while a < len(rows):
                    def size_of(nn, a=a):
                        pl = rows[a:a + nn]
                        if sort:
                            pl = sorted(pl, key=lambda c: (c[1], c[0]))
                        return len(encode_compact(_comm.Message(MAP, 0, 0, 1, 0, 0.0, pl)))
                    take = rah_frame_fit(len(rows) - a, 400, 1500, size_of, LADDER)
                    tot += size_of(take)
                    a += take
                    parts += 1
                assert tot == costs[k]
                checked += parts > 1
    assert checked > 5                                               # 메시지가 둘 이상으로 나뉜 표본이 있다
    # (b) 정책 경로: 선택한 접두의 제출 바이트가 선택지 비용과 같다(cap_direct 초과 700칸 = 400 + 300, 좌표가 큰 지도의 MTU 맞춤)
    for sort in (False, True):
        pick = np.random.default_rng(7).permutation(64 * 64)[:700]
        cells = [(int(v % 64), int(v // 64)) for v in pick]
        f = _ik(2, sense={0: cells}, ik_bundle=350, c=1.0, period_s=1.0, sort_cells=sort)
        _c, w = _costs_of(cells, 350, sort=sort)
        sent = _maps(f, 0)
        assert [len(m.payload) for m in sent] == [400, 300]
        assert sum(len(encode_compact(m)) for m in sent) == w[2] == f.policy.ik_used_bytes
    side = 512
    pick = np.random.default_rng(3).permutation(side * side)[:420]
    cells = [(int(v % side), int(v // side)) for v in pick]
    g = _mk_env(2, [(0, 1)], rate=1e6)
    g.beliefs = np.zeros((2, side, side), dtype=np.int8)
    g._gen3_share = make_policy(IK, 2, ik_bundle=420, c=1.0, period_s=1.0)
    g.sense(0, cells)
    g.open()
    _c, w = _costs_of(cells, 420)
    parts = [len(m.payload) for m in _maps(g, 0)]
    assert len(parts) >= 2 and sum(parts) == 420 and parts[0] < 400                 # MTU 맞춤으로 첫 메시지가 400칸보다 작다
    assert sum(len(encode_compact(m)) for m in _maps(g, 0)) == w[1] and g.policy.ik_admit_blocks == 0


def test_ik_options_are_prefixes_one_per_receiver():
    rng = np.random.default_rng(2)
    pick = rng.permutation(64 * 64)[:300]
    cells = [(int(v % 64), int(v // 64)) for v in pick]
    c_k, w_k = _costs_of(cells, 50)
    assert c_k == [0, 50, 100, 150, 200, 250, 300] and all(a < b for a, b in zip(c_k, c_k[1:]))     # 효용 단조 증가
    assert all(a < b for a, b in zip(w_k, w_k[1:]))                  # 비용도 k에 대해 줄지 않는다
    f, pol, members = _solver(4, cells)
    _solve(f, pol, members, 900)                                     # 일부 수신자만 큰 선택지를 받는 용량
    pend = list(range(len(cells)))
    assert len(pol.carry) <= len(members) and {j for (_i, j) in pol.carry} <= set(members)       # 수신자당 하나
    for (_i, j), pos in pol.carry.items():
        assert pos == pend[:len(pos)] and len(pos) in c_k and len(pos) > 0   # 로그 순서 앞 k묶음의 접두
    assert pol.ik_selected_items == len(pol.carry) and sum(len(p) for p in pol.carry.values()) == pol.ik_selected_cells
    assert sum(w_k[c_k.index(len(p))] for p in pol.carry.values()) <= 900


def test_ik_zero_capacity_counts_and_sends_nothing():
    f = _ik(3, sense={0: _row(50)}, cap=100)                         # w_{j,1} = 162 > 100
    for _ in range(4):
        f.tick()
    pol = f.policy
    assert pol.ik_zero_capacity_solves >= 1 and pol.ik_selected_items == 0 and not pol.carry
    assert not _maps(f, 0) and pol.ik_used_bytes == 0
    assert pol.pending_D[(0, 1)] == list(range(50)) and pol.pending_D[(0, 2)] == list(range(50))
    assert pol.extra_summary()["ik_zero_capacity_solves"] == pol.ik_zero_capacity_solves


def test_ik_target_condition_capacity_arithmetic():
    profiles = {"rate1e4": (1e4,), "loss30": (1e6,), "sub_ghz_lowrate": (0.15e6, 0.30e6)}

    def capacity(name, rate, c, period):
        env = _rho_env(name, 16, rate)
        pol = make_policy(IK, 16, c=c, period_s=period)
        pol._eta = float(env.link_profile.mac_efficiency)
        pol._rate = {}
        _rho, info = pol.rho_hat(env, SimpleNamespace(component_id=np.zeros(16, dtype=int)), 0)
        pol._domains[0] = info["n_dom"]
        return pol.capacity(env, 0)

    # 코드 상수에서 계산한 기준 설정(c 0.5)의 B_i(바이트)
    base = {("rate1e4", 1e4): (3125.0, 1250.0, 625.0), ("loss30", 1e6): (312500.0, 125000.0, 62500.0),
            ("sub_ghz_lowrate", 0.15e6): (1757.8125, 703.125, 351.5625),
            ("sub_ghz_lowrate", 0.30e6): (3515.625, 1406.25, 703.125)}
    for (name, rate), want in base.items():
        got = tuple(capacity(name, rate, 0.5, p) for p in (5.0, 2.0, 1.0))
        assert got == pytest.approx(want)
        assert all(math.floor(b / 16) >= _units(262) for b in got)    # 상한 추정 17단위 이상
    assert [math.floor(capacity("rate1e4", 1e4, 0.5, p) / 16) for p in (5.0, 2.0, 1.0)] == [195, 78, 39]
    assert get_profile("sub_ghz_lowrate").mac_efficiency == 0.60 and get_profile("rate1e4").mac_efficiency == 1.0

    def need(bundle):                                                # 한 묶음 한 메시지: 하한(좌표 2 B), 상한(4 B)
        extra = (bundle + 3) // 4
        return _units(49 + 2 * bundle + extra), _units(49 + 4 * bundle + extra)
    assert [need(b) for b in (50, 25, 100)] == [(11, 17), (7, 10), (18, 30)]
    conditions = [(name, rate) for name, rates in profiles.items() for rate in rates]
    # 가장자리 표의 여섯 줄: 용량 단위 수와 판정
    edges = [((0.25, 1.0, 100), ("sub_ghz_lowrate", 0.15e6), 10, "none"), ((0.25, 1.0, 100), ("rate1e4", 1e4), 19, "lower"),
             ((0.25, 1.0, 100), ("sub_ghz_lowrate", 0.30e6), 21, "lower"),
             ((0.5, 1.0, 100), ("sub_ghz_lowrate", 0.15e6), 21, "lower"),
             ((0.25, 1.0, 50), ("sub_ghz_lowrate", 0.15e6), 10, "none"),
             ((0.25, 2.0, 100), ("sub_ghz_lowrate", 0.15e6), 21, "lower")]
    for (c, period, bundle), (name, rate), units, verdict in edges:
        got_units = math.floor(capacity(name, rate, c, period) / 16)
        lo, hi = need(bundle)
        kind = "full" if got_units >= hi else "lower" if got_units >= lo else "none"
        assert (got_units, kind) == (units, verdict)
    # 경계 사례 (0.25, 1 s, 25)의 sub_ghz_lowrate 0.15는 10단위 대 상한 10단위로 들어간다
    assert math.floor(capacity("sub_ghz_lowrate", 0.15e6, 0.25, 1.0) / 16) == need(25)[1] == 10

    def full_settings(periods):
        n = 0
        for c, period, bundle in itertools.product((0.5, 0.25, 1.0), periods, (50, 25, 100)):
            n += all(math.floor(capacity(name, rate, c, period) / 16) >= need(bundle)[1] for name, rate in conditions)
        return n
    assert full_settings((5.0, 1.0)) == 15 and full_settings((5.0, 2.0)) == 17


def test_ik_tie_break_rotation_deterministic():
    # (a) 같은 효용, 같은 바이트: 수신자를 (j - i - k) mod N 오름차순으로 늘어놓고 앞선 수신자에게 더 큰 선택지, 풀이 번호에 따라 돈다
    f, pol, members = _solver(4, _row(50))
    seq = []
    for _ in range(5):
        _solve(f, pol, members, 352)                                 # 두 수신자분(22단위)
        seq.append(sorted(j for (_i, j) in pol.carry))
    assert seq == [[1, 2], [1, 2], [2, 3], [1, 3], [1, 2]]
    g, gpol, gmembers = _solver(4, _row(50))                         # 같은 입력이면 같은 결과(결정성)
    again = []
    for _ in range(5):
        _solve(g, gpol, gmembers, 352)
        again.append(sorted(j for (_i, j) in gpol.carry))
    assert again == seq
    # (b) 같은 총 효용(100칸)이면 바이트가 작은 쪽이 먼저: 한 수신자에게 두 묶음(머리 하나, 274 B)이 둘에게 한 묶음씩(324 B)보다 낫다.
    #     그 안의 동점은 회전 순서
    h, hpol, hmembers = _solver(3, _row(100))
    got = []
    for _ in range(3):
        _solve(h, hpol, hmembers, 352)                               # 22단위: (2, 0), (0, 2), (1, 1) 모두 효용 100
        got.append({j: len(p) for (_i, j), p in hpol.carry.items()})
    assert got == [{1: 100}, {1: 100}, {2: 100}]
    # (c) 풀이 함수에서의 동점: 같은 효용과 바이트면 목록 앞의 수신자가 더 큰 선택지를 받는다
    assert K.solve_mckp([[0, 4], [0, 4]], [[0, 10], [0, 10]], [[0, 60], [0, 60]], 4) == [1, 0]
    assert K.solve_mckp([[0, 4], [0, 4]], [[0, 10], [0, 10]], [[0, 60], [0, 60]], 8) == [1, 1]
    assert K.solve_mckp([[0, 3, 6], [0, 3, 6]], [[0, 5, 10], [0, 5, 10]], [[0, 50, 90], [0, 50, 100]], 6) == [2, 0]


def test_ik_unselected_stay_pending():
    cells = _row(50)
    f, pol, members = _solver(3, cells)
    _solve(f, pol, members, 176)                                     # 한 수신자분
    assert set(pol.carry) == {(0, 1)}
    assert pol.pending_D[(0, 1)] == list(range(50)) and pol.pending_D[(0, 2)] == list(range(50))     # 선택 여부와 무관하게 대기
    pol._ack_direct(f, (0, 1), list(range(50)))                      # 1은 받았다
    assert pol.pending_D[(0, 1)] == []
    _solve(f, pol, members, 176)
    assert set(pol.carry) == {(0, 2)} and pol.carry[(0, 2)] == list(range(50))      # 다음 풀이에서 새 후보로 다시 만든다
    assert pol.ik_items == 3 and pol.ik_selected_items == 2


def test_ik_acked_cells_not_candidates():
    cells = _row(50)
    f, pol, members = _solver(2, cells)
    keys = [(x << 16) | y for x, y in cells]
    pol.has[(0, 1)] = set(keys[:10])                                 # 수신자가 가진 칸
    pol.out_D[(0, 1)] = [(("fake", 0), list(range(10, 20)), 0.0)]    # 미결(busy) 칸
    got = pol._candidates(0, members, f._own_log[0])
    assert got == [(1, list(range(20, 50)))]
    assert pol.pending_D[(0, 1)] == list(range(10, 50))              # has의 칸은 대기에서 지워지고 미결 칸은 남는다
    pol.has[(0, 1)] |= set(keys[20:50])
    assert pol._candidates(0, members, f._own_log[0]) == []          # 남은 칸이 없으면 후보가 없다


def test_ik_period_gating():
    for period, expect in ((5.0, [1, 1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 4]), (1.0, list(range(2, 17)))):
        f = _ik(2, sense={0: [(0, 20)]}, cap=1e9, period_s=period)
        seen = []
        for t in range(1, 16):
            f.sense(0, [(t, 20)])                                    # 매 마이크로스텝 새 후보가 생긴다
            f.tick()
            seen.append(f.policy.ik_solves)
        assert seen == expect, (period, seen)


def test_ik_bundles_merged_into_frame_fitting_messages():
    cells = _row(150)                                                # 묶음 3개
    f = _ik(2, sense={0: cells}, cap=1e6, ik_bundle=50)
    sent = _maps(f, 0)
    assert len(sent) == 1 and len(sent[0].payload) == 150 and _cells(sent[0]) == cells     # 메시지 하나, 로그 순서
    assert len(f.policy.out_D[(0, 1)]) == 1                          # 창은 메시지를 센다(묶음 3개가 한 칸)
    g = _ik(2, sense={0: _row(700)}, cap=1e6, ik_bundle=350, cap_direct=400)
    parts = [len(m.payload) for m in _maps(g, 0)]
    assert parts == [400, 300] and all(p <= 400 for p in parts) and _sent_cells(g) == _row(700)
    assert len(g.policy.out_D[(0, 1)]) == 2


def _cells(m):
    return [(int(x), int(y)) for x, y, _v in m.payload]


def test_ik_equals_direct_h37_with_unlimited_capacity():
    ik, modes = _episode(make_policy(IK, 3, period_s=1.0, c=1.0))
    h37, _ = _episode(make_policy(HYBRID_SHARE, 3, mode_lock="direct"))
    assert set(modes) == {"DDD"} and ik.policy.ik_solves >= 4 and ik.policy.ik_admit_blocks == 0
    assert len(ik.maps_sent()) >= 4 and _signature(ik) == _signature(h37)
    assert ik.policy.ik_all_fit_solves == ik.policy.ik_solves


def test_ik_window_blocked_items_carry_within_period():
    cells = _row(400)
    f = _ik(2, sense={0: cells}, cap=1e9, ik_bundle=50, cap_direct=50, period_s=100.0)
    pol = f.policy
    assert len(pol.out_D[(0, 1)]) == 3 and len(pol.carry[(0, 1)]) == 250      # 창 3이 150칸을 막고 250칸이 남는다
    most = 3
    for _ in range(14):
        f.tick()
        most = max(most, len(pol.out_D.get((0, 1), [])))
    assert most == 3 and not pol.carry.get((0, 1)) and pol.ik_solves == 1
    assert _sent_cells(f) == cells                                   # 같은 주기 안에서 로그 순서대로 모두 나갔다
    assert pol.ik_blocked_cells == 0 and pol.ik_used_bytes == sum(len(encode_compact(m)) for m in _maps(f, 0))


def test_ik_carry_dropped_at_period_end():
    cells = _row(400)
    f = _ik(2, sense={0: cells}, cap=1e9, ik_bundle=50, period_s=5.0,
            pre=lambda f: setattr(f.policy, "_queue_gate", lambda env, transport, i: False))   # 낼 수 없게 막는다
    pol = f.policy
    for _ in range(4):
        f.tick()
    assert len(pol.carry[(0, 1)]) == 400 and pol.ik_blocked_cells == 0 and pol.ik_solves == 1   # 고른 칸이 carry에 남는다
    pol.capacity = lambda env, i: 0.0                                # 다음 풀이는 아무것도 고르지 못하게
    f.tick()                                                         # t = 5: 주기 경계
    assert (0, 1) not in pol.carry and pol.ik_blocked_cells == 400
    assert pol.pending_D[(0, 1)] == list(range(400)) and pol.ik_solves == 2 and not _maps(f, 0)
    assert pol.extra_summary()["ik_blocked_cells"] == 400


def test_ik_gate_blocked_items_not_charged():
    f = _ik(2, sense={0: _row(150)}, cap=1e9, ik_bundle=50, period_s=100.0, cap_direct=50,
            pre=lambda f: setattr(f.policy, "_queue_gate", lambda env, transport, i: False))     # 큐 관문이 막는다
    pol = f.policy
    for _ in range(3):
        f.tick()
    assert pol.ik_used_bytes == 0 and pol.ik_used[0] == 0 and not _maps(f, 0)
    assert pol.gate_deferrals["queue"] >= 4 and len(pol.carry[(0, 1)]) == 150
    del pol._queue_gate
    pol._connection_gate = lambda transport, i, j, message: False   # 연결 관문이 막아도 마찬가지다
    for _ in range(3):
        f.tick()
    assert pol.ik_used_bytes == 0 and pol.ik_used[0] == 0 and not _maps(f, 0)
    assert pol.gate_deferrals["connection"] >= 3 and len(pol.carry[(0, 1)]) == 150
    del pol._connection_gate
    cells = _row(150)
    pol.has[(0, 1)] = {(x << 16) | y for x, y in cells[:50]}         # 막힌 사이 다른 경로로 수신자가 앞 50칸을 받았다
    f.tick()                                                         # 관문이 풀리면 나가고 그때만 센다
    sent = _maps(f, 0)
    assert _sent_cells(f) == cells[50:] and len(sent) == 2           # 받은 칸은 carry에서 지우고 보내지 않는다
    assert pol.ik_used_bytes == pol.ik_used[0] == sum(len(encode_compact(m)) for m in sent) > 0
    assert not pol.carry.get((0, 1)) and set(pol.pending_D[(0, 1)]) & set(range(50)) == set()


def test_ik_used_bytes_equal_submitted_sizes():
    # 한 주기(carry 전부): ik_used[i]가 제출한 메시지의 부호화 바이트 합과 같다
    f = _ik(2, sense={0: _row(150)}, cap=1e9, ik_bundle=50, cap_direct=50, period_s=100.0)
    for _ in range(8):
        f.tick()
    sent = _maps(f, 0)
    sizes = [len(encode_compact(m)) for m in sent]
    assert len(sent) == 3 and f.policy.ik_used[0] == sum(sizes) == f.policy.ik_used_bytes
    assert sizes == [f.transport._sizes[f.transport._key(m)] for m in sent]
    # 여러 주기: 누적(``ik_used_bytes``)과 지도 메시지 합
    g = _ik(2, sense={0: _row(10)}, cap=1e9, period_s=3.0)
    for t in range(1, 13):
        g.sense(0, [(t, 30)])
        g.tick()
    assert g.policy.ik_solves >= 4 and g.policy.ik_used_bytes == sum(len(encode_compact(m)) for m in _maps(g, 0))
    assert g.policy.extra_summary()["ik_used_bytes"] == g.policy.ik_used_bytes


def test_ik_submit_admit_blocks_over_capacity():
    # 고른 뒤 구성이 달라져(용량을 줄여 모의) 두 번째 메시지가 ik_used + s > B_i가 되는 경우
    f = _mk_env(2, [(0, 1)])
    f._gen3_share = make_policy(IK, 2, ik_bundle=50, cap_direct=50, period_s=100.0, c=1.0)
    pol = f.policy
    f.sense(0, _row(100))
    plan = pol._direct_plan

    def plan_and_shrink(env, transport, i, t, comp):
        plan(env, transport, i, t, comp)
        pol._cap_bytes[i] = 323.0                                    # 두 메시지(162 + 162 = 324 B)가 들어가지 않는 용량
    pol._direct_plan = plan_and_shrink
    f.open()
    assert len(_maps(f, 0)) == 1 and pol.ik_used[0] == 162 and pol.ik_admit_blocks == 1
    assert pol.carry[(0, 1)] == list(range(50, 100))                 # 막힌 칸은 carry에 남아 이월한다
    for _ in range(5):
        f.tick()
        assert pol.ik_used[0] <= pol._cap_bytes[0]                   # 같은 주기의 누적 제출 바이트가 B_i를 넘지 않는다
    assert len(_maps(f, 0)) == 1 and pol.ik_admit_blocks >= 2 and pol.extra_summary()["ik_admit_blocks"] == pol.ik_admit_blocks
    # 검사가 막지 않는 정상 경로: 선택지 비용과 제출 길이가 같으면 막힌 적이 없다
    g = _ik(2, sense={0: _row(150)}, ik_bundle=50, cap=1e6)
    assert g.policy.ik_admit_blocks == 0 and len(_maps(g, 0)) == 1


def test_ik_all_fit_shortcut_equals_dp():
    cells = _row(50)
    # 단위 합 11 > 용량 10단위(B 175 B): 바이트 합(162)은 B 이하이나 단축이 적용되지 않고 선택은 동적 계획법과 같은 k = 0
    f, pol, members = _solver(2, cells)
    units = _solve(f, pol, members, 175)
    assert units == 10 and pol.ik_all_fit_solves == 0 and not pol.carry
    assert K.solve_mckp([[0, 11]], [[0, 50]], [[0, 162]], 10) == [0]
    # 단위 합 11 = 용량 11단위(B 176 B): 단축이 적용되고 선택이 같다(k = 1)
    g, gpol, gmembers = _solver(2, cells)
    units = _solve(g, gpol, gmembers, 176)
    assert units == 0 and gpol.ik_all_fit_solves == 1 and gpol.carry[(0, 1)] == list(range(50))
    assert K.solve_mckp([[0, 11]], [[0, 50]], [[0, 162]], 11) == [1]
    # 다중 수신자: 단위 합이 용량 단위 수 이하이면 동적 계획법의 선택과 같다. 하나 모자라면 동적 계획법으로 간다
    cells = _row(150)
    c_k, w_k = _costs_of(cells, 50)
    weights = [[_units(w) for w in w_k]] * 3
    values, reals = [c_k] * 3, [w_k] * 3
    total = sum(w[-1] for w in weights)
    assert total == 75
    for cap, shortcut in ((total * 16, True), (total * 16 - 16, False)):
        h, hpol, hmembers = _solver(4, cells)
        _solve(h, hpol, hmembers, cap)
        dp = K.solve_mckp(weights, values, reals, cap // 16)
        got = [len(hpol.carry.get((0, j), [])) // 50 for j in hmembers]
        assert got == dp and (hpol.ik_all_fit_solves == 1) is shortcut
        assert (got == [3, 3, 3]) is shortcut


def test_ik_no_relay_has_summaries():
    ik, modes = _episode(make_policy(IK, 3, period_s=1.0, c=1.0))
    h37, _ = _episode(make_policy(HYBRID_SHARE, 3, mode_lock="direct"))
    pol = ik.policy
    assert set(modes) == {"DDD"} and pol.relay_messages == 0 and not pol.out_R and pol.direct_messages > 0
    assert pol.sync_messages >= 2 and pol.sync_messages == h37.policy.sync_messages     # 요약은 P5와 같이 나간다
    assert _signature(ik, PLAN) == _signature(h37, PLAN) and _signature(ik, PLAN)


def test_ik_information_boundary():
    for profile in ("wifi24_office",):
        env = Gen3Env(num_agents=4, link_profile=profile, share_policy=IK, share_options={"period_s": 1.0, "c": 1.0},
                      protocol=ProtocolConfig("tcp_like", encoding="compact", tcp_initial_rto_s=1.0), **SMALL)
        env.reset(seed=3)
        pol = env._gen3_share
        _guard_policy(pol)
        for name in ("carry",):
            setattr(pol, name, _Owned(getattr(pol, name), pol, _row_owner, name))
        for name in ("ik_used", "_cap_bytes", "_period_idx", "_solve_no"):
            setattr(pol, name, _Owned(getattr(pol, name), pol, int, name))
        infos = _steps(env, 10)
        assert infos and pol.stats.messages > 0 and pol.ik_solves > 0
        if profile == "wifi24_office":
            assert pol.direct_messages > 0 and pol.ik_used_bytes > 0
        pol._acting = 0                                              # 대리 객체가 위반을 잡는다
        for bad in (lambda: pol.carry.get((1, 0)), lambda: pol.ik_used.get(1), lambda: pol.has.get((1, 0)),
                    lambda: _EnvProxyOf(env, pol).beliefs[2]):
            with pytest.raises(BoundaryError):
                bad()
        pol._acting = None
        env.close()


def _EnvProxyOf(env, pol):
    from .test_share_hybrid import _EnvProxy
    return _EnvProxy(env, pol)


def test_ik_options_and_modules_guard():
    for key, value in {"mod_loss": "on", "mod_reach": "on", "mod_loss_shadow": "shadow", "theta_hi": 0.3, "theta_lo": 0.1,
                       "dwell_s": 10.0, "mode_lock": "relay", "loss_phi_hi": 0.2, "reach_kappa_min": 0.5}.items():
        key = "mod_loss" if key == "mod_loss_shadow" else key
        with pytest.raises(ValueError):
            make_policy(IK, 3, **{key: value})
        with pytest.raises(ValueError):
            validate_options(IK, {key: value})
    with pytest.raises(ValueError):
        make_policy(IK, 3, ik_cap="budget")                          # mod_budget=on 없이는 오류
    with pytest.raises(ValueError):
        make_policy(IK, 3, mod_budget="on")                          # ik_cap='budget'과 짝이 아니면 오류
    with pytest.raises(ValueError):
        make_policy(IK, 3, budget_beta=1.2)                          # 모듈 없이는 매개변수 오류
    for bad in ({"c": 0.0}, {"c": 1.5}, {"period_s": 0.0}, {"ik_bundle": 0}, {"ik_lookahead": 9}, {"ik_cap": "x"}):
        with pytest.raises(ValueError):
            make_policy(IK, 3, **bad)
    pol = make_policy(IK, 3, c=0.25, period_s=1.0, ik_bundle=25)
    assert (pol.ik_cap, pol.c, pol.period_s, pol.ik_bundle, pol.ik_lookahead) == ("rate", 0.25, 1.0, 25, 8)
    assert pol.mode_lock == "direct" and pol.budget is None and pol.loss is None and pol.reach is None
    assert pol.options == {"c": 0.25, "period_s": 1.0, "ik_bundle": 25} and pol.BUDGET_STRICT is False
    ikb = make_policy(IK, 3, ik_cap="budget", mod_budget="on", budget_beta=1.15, budget_burst_bytes=500)
    assert ikb.BUDGET_STRICT is True and ikb.budget is not None and ikb.budget.acts and ikb.mode_lock == "direct"
    assert isinstance(ikb, IKnapPolicy) and make_policy(HYBRID_SHARE, 3).BUDGET_STRICT is False


def test_ik_dp_max_units_option():
    """감사 n1: 옵션 ``ik_dp_max_units``(허용값 4096, 1024, 기본 4096)가 풀이의 단위 상한이다. 기본 경로는 상수 4096일 때와 같고, 1024는
    용량 단위 수가 1024를 넘는 풀이에서만 단위(u)를 키운다(그 아래에서는 4096과 같다). 4096을 넘는 용량에서는 둘 다 키우되 1024가 더 크게 키운다."""
    assert K.DP_MAX_UNITS == 4096 and K.DP_MAX_UNITS_CHOICES == (4096, 1024)
    # (a) 순수 함수: 단위 u와 용량 단위 수. 기본 인자는 상수 4096이다
    for cap in (0.0, 175.9, 16384.0, 16385.0, 65535.0, 65536.0, 70000.0, 1e6):
        assert K.dp_units(cap) == K.dp_units(cap, max_units=4096) == K.dp_units(cap, K.UNIT_BYTES, K.DP_MAX_UNITS)
    for cap in (100.0, 5000.0, 16384.0):                              # 용량 단위 수가 1024 이하: 두 상한이 같다
        assert int(cap // 16) <= 1024 and K.dp_units(cap, max_units=1024) == K.dp_units(cap, max_units=4096) == (16, int(cap // 16))
    for cap in (16400.0, 30000.0, 65520.0):                           # 1024 초과 4096 이하: 4096은 u = 16 그대로, 1024만 u를 키운다
        raw = int(cap // 16)
        assert 1024 < raw <= 4096
        assert K.dp_units(cap, max_units=4096) == (16, raw)
        u, units = K.dp_units(cap, max_units=1024)
        assert u > 16 and u % 16 == 0 and units <= 1024 and units == int(cap // u)
        assert int(cap // (u - 16)) > 1024                          # 한 배수 작은 단위로는 단위 수가 1024를 넘는다(최소 배수)
    for cap in (70000.0, 1e6):                                        # 4096 초과: 둘 다 키우고 1024가 더 크게(또는 같게) 키운다
        u4, n4 = K.dp_units(cap, max_units=4096)
        u1, n1 = K.dp_units(cap, max_units=1024)
        assert 16 < u4 <= u1 and n4 <= 4096 and n1 <= 1024
    # (b) 옵션 검사: 4096과 1024만 받고 기본은 4096이며 주지 않았으면 효과 설정(``options``)에 키가 생기지 않는다
    for bad in (0, 1, 2048, 8192, "x"):
        with pytest.raises(ValueError):
            make_policy(IK, 3, ik_dp_max_units=bad)
        with pytest.raises(ValueError):
            validate_options(IK, {"ik_dp_max_units": bad})
    default, explicit, small = make_policy(IK, 3), make_policy(IK, 3, ik_dp_max_units=4096), make_policy(IK, 3, ik_dp_max_units=1024)
    assert (default.ik_dp_max_units, explicit.ik_dp_max_units, small.ik_dp_max_units) == (4096, 4096, 1024)
    assert "ik_dp_max_units" not in default.options and explicit.options == {"ik_dp_max_units": 4096}
    assert validate_options(IK, {}) == {} and validate_options(IK, {"ik_dp_max_units": "1024"}) == {"ik_dp_max_units": 1024}
    # (c) 풀이 경로: 수신자 15명, 후보 800칸씩(묶음 100칸 x 8, 최대 선택지가 2개 메시지 약 1.9 kB = 119단위)이라 합이 용량 단위 수보다 커서 동적 계획법이 돈다
    cells, bundle = _row(800), 100
    cap = 20000.0                                                     # 단위 수 1250: 4096이면 u = 16, 1024이면 u = 32(단위 수 625)
    runs = {}
    for name, opts in (("default", {}), ("explicit4096", {"ik_dp_max_units": 4096}), ("units1024", {"ik_dp_max_units": 1024})):
        f, pol, members = _solver(16, cells, ik_bundle=bundle, **opts)
        units = _solve(f, pol, members, cap)
        runs[name] = (units, {k: list(v) for k, v in sorted(pol.carry.items())}, pol.ik_solves, pol.ik_all_fit_solves,
                      pol.ik_selected_items, pol.ik_selected_cells, pol.ik_zero_capacity_solves)
    assert runs["default"][0] == 1250 and runs["units1024"][0] == 625 and runs["default"][3] == 0     # 동적 계획법이 돌았다(단축 아님)
    assert runs["default"] == runs["explicit4096"]                    # 옵션을 주지 않은 경로는 4096과 같다(선택과 계수까지)
    # 용량 단위 수가 1024 이하이면 두 상한의 풀이가 같다(1024는 단위를 키우지 않는다)
    f, pol, members = _solver(16, cells, ik_bundle=bundle, ik_dp_max_units=1024)
    g, pol2, members2 = _solver(16, cells, ik_bundle=bundle)
    assert _solve(f, pol, members, 12000.0) == _solve(g, pol2, members2, 12000.0) == 750
    assert {k: list(v) for k, v in pol.carry.items()} == {k: list(v) for k, v in pol2.carry.items()}
    # 어느 상한에서도 고른 바이트 합은 용량 이하다(올림 가중치와 내림 용량)
    f, pol, members = _solver(16, cells, ik_bundle=bundle, ik_dp_max_units=1024)
    _solve(f, pol, members, cap)
    c_k, w_k = _costs_of(cells, bundle)
    chosen = [c_k.index(len(v)) for v in pol.carry.values()]
    assert chosen and sum(w_k[k] for k in chosen) <= cap and sum(_units(w_k[k], 32) for k in chosen) <= 625


def test_ik_lookahead_cap_counter():
    for n_cells, bound in ((300, 0), (400, 0), (401, 1), (500, 1)):
        f, pol, members = _solver(2, _row(n_cells))                  # 한도 8 x 50 = 400칸
        _solve(f, pol, members, 1e6)
        assert pol.ik_cap_bound_periods == bound, (n_cells, pol.ik_cap_bound_periods)
        assert pol.extra_summary()["ik_cap_bound_periods"] == bound
        assert len(pol.carry[(0, 1)]) == min(n_cells, 400)
    f, pol, members = _solver(2, _row(150), ik_bundle=25, ik_lookahead=4)   # 한도 100칸
    _solve(f, pol, members, 1e6)
    assert pol.ik_cap_bound_periods == 1 and len(pol.carry[(0, 1)]) == 100


# ------------------------------------------------------------------------------------------------ IK-B 3.4절
def _ikb(n=2, sense=None, beta=1.0, burst=0, links=None, accrue=False, **opts):
    f = _mk_env(n, links if links is not None else [(0, j) for j in range(1, n)])
    f._gen3_share = make_policy(IK, n, ik_cap="budget", mod_budget="on", budget_beta=beta, budget_burst_bytes=burst, **opts)
    if not accrue:
        f.policy._update_allowance = lambda *a, **k: None            # 허용량을 손으로 정한다
    for i, cells in (sense or {}).items():
        f.sense(i, cells)
    return f


def test_ikb_cap_equals_remaining_allowance():
    f = _ikb(sense={0: _row(150)}, beta=1.5, burst=300, ik_bundle=50)
    pol = f.policy
    pol.budget.allowance[0], pol.budget.used[0] = 2000, 350
    assert pol.capacity(f, 0) == math.floor(1.5 * 2000 + 300 - 350) == 2950.0 == pol.budget.remaining(0)
    pol.budget.used[0] = 99999
    assert pol.capacity(f, 0) == 0.0                                 # 음수는 0으로 자른다
    pol.budget.used[0] = 350
    seen = []
    raw = pol.budget.remaining
    pol.budget.remaining = lambda i: seen.append((i, pol.budget.beta, pol.budget.allowance[i], pol.budget.burst_bytes,
                                                  pol.budget.used[i], raw(i))) or raw(i)
    f.open()                                                         # 풀이 시점의 용량
    i, beta, allow, burst, used, got = seen[0]
    assert (i, got) == (0, max(0, math.floor(beta * allow + burst - used))) and pol._cap_bytes[0] == got == 2950
    # 허용량이 곧 풀이 용량이라 한 묶음(162 B = 11단위)에 못 미치는 허용량이면 보내지 못한다
    g = _ikb(sense={0: _row(50)}, beta=1.0, burst=0)
    g.policy.budget.allowance[0] = 175
    g.open()
    assert g.policy._cap_bytes[0] == 175 and g.policy.ik_zero_capacity_solves == 1 and not _maps(g, 0)


def test_ikb_submit_passes_compose_kind():
    # 실제 경로(허용량 누적 켬): 모든 제출이 _compose의 종류를 observe_submit에 넘긴다. 막힌 링크로 되감긴 칸은 resend_only다
    f = _ikb(3, sense={0: _row(60), 1: _row(40, 20)}, beta=3.0, burst=0, accrue=True, period_s=1.0, c=1.0)
    pol = f.policy
    from .test_s5_kang import Hole
    f.hole = Hole(f.transport, {(0, 1)})
    kinds = []
    raw = pol.budget.observe_submit

    def watch(i, j, nbytes, kind, own_keys):
        kinds.append(kind)
        return raw(i, j, nbytes, kind, own_keys)
    pol.budget.observe_submit = watch
    f.open()
    for t in range(1, 40):
        f.sense(0, [(t % 64, 50 + t // 64)])
        f.tick()
    assert kinds and None not in kinds and set(kinds) <= {"protected", "summary", "with_relay", "resend_only"}
    assert "protected" in kinds and "resend_only" in kinds           # 첫 송신과 되감긴 재송신
    virt = pol.budget.virtual
    assert sum(cell["n"] for beta in virt.values() for cell in beta.values()) > 0      # 가상 초과를 센다(키 오류 없이)
    assert pol.budget.summary()["virtual"] == virt


def test_ikb_submit_check_keeps_cumulative_within_allowance():
    f = _ikb(sense={0: _row(150)}, beta=1.0, burst=0, ik_bundle=50, cap_direct=150, period_s=100.0)
    pol = f.policy
    pol.budget.allowance[0] = 400                                    # 풀이 용량 400 B(25단위): 150칸(387 B = 25단위)이 들어간다
    spent = []

    def hook(pol_):
        plan = pol_._direct_plan

        def plan_then_use(env, transport, i, t, comp):
            plan(env, transport, i, t, comp)
            if not spent:                                            # 풀이 뒤 요약이 허용량을 먼저 썼다고 모의한다(한 번)
                spent.append(pol_.budget.used[i])
                pol_.budget.used[i] += 50
        pol_._direct_plan = plan_then_use
    hook(pol)
    f.open()
    b = pol.budget
    assert pol._cap_bytes[0] == 400 and len(pol.carry[(0, 1)]) == 150
    base = b.used[0]                                                 # 모의한 50 B와 첫 요약 메시지의 바이트가 든 사용량
    assert base >= 50 and not _maps(f, 0) and b.deferred_map == 1     # base + 387 > 400이라 제출하지 않고 이월한다
    for _ in range(3):
        f.tick()
        assert b.used[0] <= b.beta * b.allowance[0] + b.burst_bytes and not _maps(f, 0)
    assert b.deferred_map == 4 and pol.carry[(0, 1)] == list(range(150))
    b.allowance[0] = 700                                             # 허용량이 늘면 같은 칸이 나간다
    f.tick()
    sent = _maps(f, 0)
    assert len(sent) == 1 and len(sent[0].payload) == 150
    assert b.used[0] >= base + len(encode_compact(sent[0])) and b.used[0] <= b.beta * b.allowance[0] + b.burst_bytes
    # 대조: 보호 송신 예외가 있으면(BUDGET_STRICT 거짓) 같은 장면에서 허용량을 넘겨 나간다
    g = _ikb(sense={0: _row(150)}, beta=1.0, burst=0, ik_bundle=50, cap_direct=150, period_s=100.0)
    g.policy.BUDGET_STRICT = False
    g.policy.budget.allowance[0] = 400
    hook_spent = spent.copy()
    spent.clear()
    hook(g.policy)
    g.open()
    gb = g.policy.budget
    assert len(_maps(g, 0)) == 1 and gb.used[0] > gb.beta * gb.allowance[0] + gb.burst_bytes and hook_spent


def test_ikb_strict_no_protected_exception_no_trim():
    payload = [[x, y, 1] for x, y in _row(50)]
    # (a) _over_budget: 보호 송신(첫 송신 칸만)도 BUDGET_STRICT에서는 검사를 받는다. 기본(거짓)은 예외가 그대로다
    base = make_policy(HYBRID_SHARE, 2, mode_lock="direct", mod_budget="on", budget_beta=1.0, budget_burst_bytes=0)
    assert base.BUDGET_STRICT is False and HybridRahPolicy.BUDGET_STRICT is False
    base.budget.allowance[0] = 100
    assert base._over_budget(0, 1, 0.0, "protected", payload) is False
    assert base._over_budget(0, 1, 0.0, "resend_only", payload) is True
    base.BUDGET_STRICT = True
    assert base._over_budget(0, 1, 0.0, "protected", payload) is True
    # (b) 초과 때 첫 송신 칸 축소: 기본은 새 칸만 줄여 보내고(trimmed_sends) 엄격 모드는 줄이지 않고 이월한다
    outcome = {}
    for strict in (False, True):
        f = _mk_env(2, [(0, 1)])
        f._gen3_share = make_policy(HYBRID_SHARE, 2, mode_lock="direct", mod_budget="on", budget_beta=1.0,
                                    budget_burst_bytes=0)
        pol = f.policy
        pol.BUDGET_STRICT = strict
        pol._update_allowance = lambda *a, **k: None
        f.sense(0, _row(100))
        pol.budget.allowance[0] = 100                                # 100칸 메시지(274 B)는 허용량 100 B를 넘는다
        pol.budget._first[(0, 1)] = {(x << 16) | y for x, y in _row(50)}     # 앞 50칸은 이미 첫 송신을 했다(재송신 구성)
        f.open()
        sent = _maps(f, 0)
        outcome[strict] = (len(sent), [len(m.payload) for m in sent], pol.budget.trimmed_sends, pol.budget.deferred_map)
    assert outcome[False] == (1, [50], 1, 0)                         # P5: 새 50칸만 줄여 보낸다(보호 송신은 상한 검사 밖)
    assert outcome[True] == (0, [], 0, 1)                            # 엄격: 축소도 보호 예외도 없다
    # IK-B 정책은 엄격이다
    ikb = make_policy(IK, 2, ik_cap="budget", mod_budget="on")
    assert ikb.BUDGET_STRICT is True and make_policy(IK, 2).BUDGET_STRICT is False
