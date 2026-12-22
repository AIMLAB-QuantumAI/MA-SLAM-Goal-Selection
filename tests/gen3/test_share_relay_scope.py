"""[Gen.3.10] S6 중계 범위(``relay_scope``) 시험. 설계 초안 `docs/research/proposal/20261221_s6_design_draft.md` 2절, 4절.

* 메타 태그 7(출처 구간)의 부호와 해독, 형식 오류.
* 기본값('all')의 무변경: 기록 키, 새 기준선 스키마.
* 'origin'(P6): 출처가 성분 밖인 칸만 중계하고 태그 7을 단다, 성분 안 출처 칸은 미뤄 두었다가 출처가 떠나면 되돌린다, 자기 칸은
  D 경로로 보낸다, 출처 목록 길이 불변식, 예산 초과 때 이월, 정보 경계.
* 한 성분 에피소드에서 'origin'과 'split'이 D 고정(``mode_lock='direct'``)과 같은 믿음과 전송을 만든다.
"""
import struct

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d_gen3.env import Gen3Env
from sim2d_gen3.share import HYBRID_SHARE, option_schema, validate_options
from sim2d_gen3.share_baselines.common import META_TAGS, unpack_meta
from sim2d_gen3.transport import (COM3_ORIGIN_TAG, COM3_REPR_SHI_R, Com3DecodeError, ProtocolConfig, check_com3_meta,
                                  decode_com3, encode_com3, origin_runs, pack_origin_runs)

from .baseline_fake import SHUT, BaselineFake
from .test_share_hybrid import SMALL, BoundaryError, _guard_policy, _Owned, _row_owner, _steps

MAP = _comm.MessageKind.MAP_DELTA


def _map(payload, origin=0, receiver=1, seq=1):
    return _comm.Message(MAP, origin, origin, receiver, seq, 0.0, payload)


# ------------------------------------------------------------------------------------------------ 메타 태그 7
def test_origin_meta_round_trip():
    payload = [[3, 4, 1], [5, 4, -1], [9, 9, 1]]
    meta = pack_origin_runs([(2, 2), (7, 1)])
    assert meta == bytes([COM3_ORIGIN_TAG, 2]) + struct.pack("!BH", 2, 2) + struct.pack("!BH", 7, 1)
    assert META_TAGS["origin_runs"] == (COM3_ORIGIN_TAG, None)
    check_com3_meta(meta)
    message, back = decode_com3(encode_com3(_map(payload), meta))
    assert back == meta and message.payload == payload                     # compact는 칸 순서를 지킨다
    assert origin_runs(back, cells=3, nodes=8) == [(2, 2), (7, 1)]
    assert unpack_meta(meta) == ("origin_runs", (meta[1:],))


@pytest.mark.parametrize("meta", [
    bytes([COM3_ORIGIN_TAG]),                                              # 구간 수 없음
    bytes([COM3_ORIGIN_TAG, 0]),                                           # 구간 0개
    bytes([COM3_ORIGIN_TAG, 2]) + struct.pack("!BH", 1, 1),                # 길이 부족
    bytes([COM3_ORIGIN_TAG, 1]) + struct.pack("!BH", 1, 0),                # 빈 구간
    bytes([COM3_ORIGIN_TAG, 1]) + struct.pack("!BH", 1, 1) + b"\x00",      # 남는 바이트
])
def test_origin_meta_bad_layout(meta):
    with pytest.raises(Com3DecodeError):
        check_com3_meta(meta)


def test_origin_meta_count_and_node_checks():
    payload = [[3, 4, 1], [5, 4, -1]]
    with pytest.raises(Com3DecodeError):                                   # 구간 칸 수 합 3 != 본문 칸 2
        decode_com3(encode_com3(_map(payload), pack_origin_runs([(1, 3)])))
    with pytest.raises(Com3DecodeError):
        origin_runs(pack_origin_runs([(9, 2)]), cells=2, nodes=4)          # 출처가 그래프 밖
    with pytest.raises(ValueError):                                        # 상자 표현은 칸 순서를 바꾼다
        encode_com3(_map(payload), pack_origin_runs([(1, 2)]), COM3_REPR_SHI_R)
    with pytest.raises(ValueError):
        pack_origin_runs([])
    with pytest.raises(ValueError):
        pack_origin_runs([(1, 0)])


def test_transport_drops_origin_outside_graph():
    """출처가 노드 수 이상인 태그 7 메시지는 재조립 직후 해독 오류로 버린다."""
    f = BaselineFake(2, policy="hybrid_rah", protocol="tcp_like")
    f.lidar_radius = 15
    f.links([(0, 1)])
    tr = f.transport
    f.now = 1.0
    tr.advance(f.now)
    m = _map([[1, 1, 1]], 0, 1, 99)
    tr.enqueue(m, meta=pack_origin_runs([(5, 1)]))
    f.now += 1.0
    tr.advance(f.now)
    assert tr._drops["decode_error"] == 1                     # 첫 도착을 재조립 직후 버린다
    assert tr._key(m) not in tr._seen and tr.delivered_meta(tr._key(m)) is None
    for _ in range(12):                                       # 종단 간 재전송도 같은 방식으로 버린다
        f.now += 1.0
        tr.advance(f.now)
    assert tr._drops["decode_error"] >= 2
    assert not [d for d in tr.apply_delivered() if d.kind == MAP]


# ------------------------------------------------------------------------------------------------ 기본값과 스키마
def test_relay_scope_option_and_default_record():
    assert validate_options(HYBRID_SHARE, {"relay_scope": "origin"}) == {"relay_scope": "origin"}
    with pytest.raises(ValueError):
        validate_options(HYBRID_SHARE, {"relay_scope": "everything"})
    for name in ("kang_fallback", "kang_timer", "iknap_dist"):
        assert "relay_scope" not in option_schema(name)                    # 새 기준선 스키마는 Gen.3.9와 같다
    f = BaselineFake(3, policy="hybrid_rah", protocol="tcp_like")
    f.lidar_radius = 15
    assert f.policy.org is None and "scope" not in f.policy.extra_summary()


def test_relay_scope_cross_checks():
    """직접 고정과 함께 준 범위, 출처 범위가 아닌데 준 중계 먼저는 거절한다. 새 기준선 스키마에는 범위 키가 없다."""
    with pytest.raises(ValueError):
        validate_options(HYBRID_SHARE, {"relay_scope": "origin", "mode_lock": "direct"})
    with pytest.raises(ValueError):
        validate_options(HYBRID_SHARE, {"relay_scope": "split", "scope_relay_first": True})
    with pytest.raises(ValueError):
        validate_options(HYBRID_SHARE, {"scope_relay_first": True})
    assert validate_options(HYBRID_SHARE, {"relay_scope": "own", "scope_relay_first": True}) == {
        "relay_scope": "own", "scope_relay_first": True}
    assert validate_options(HYBRID_SHARE, {"relay_scope": "origin", "mode_lock": "relay"})
    for name in ("kang_fallback", "kang_timer", "iknap_dist"):
        assert not [k for k in option_schema(name) if k.startswith("scope_")]
    from sim2d_gen3.share_baselines.arm import arm_traits
    assert arm_traits(HYBRID_SHARE, {"relay_scope": "origin"}, "compact") == {"representation": "compact",
                                                                              "direct": False}
    with pytest.raises(ValueError):
        arm_traits(HYBRID_SHARE, {"relay_scope": "origin"}, "json")


# ------------------------------------------------------------------------------------------------ 'origin' 동작
def _fake(n, scope="origin", **opts):
    f = BaselineFake(n, policy="hybrid_rah", protocol="tcp_like", mode_lock="relay", relay_scope=scope, **opts)
    f.lidar_radius = 15
    return f


def _relay_maps(f, sender):
    """(메시지, 출처 구간) 중 송신자가 ``sender``인 태그 7 메시지."""
    out = []
    for m, kw in f.maps_sent():
        meta = kw.get("meta")
        if int(m.origin) == sender and meta is not None and meta[0] == COM3_ORIGIN_TAG:
            out.append((m, origin_runs(meta, cells=len(m.payload))))
    return out


def _check_org(pol):
    for i in range(pol.n):
        assert len(pol.org[i]) == len(pol.know[i])
    assert pol.origin_unknown == 0 and pol.origin_decode_errors == 0


def test_origin_relays_only_out_of_component_origins():
    """성분 {0, 1, 2}와 {3}. 로봇 2가 전에 받은 3의 칸은 1홉 이웃 1에게 태그 7로 중계한다. 같은 성분 출처(0)의 칸은 로봇 1이
    2에게 중계하지 않는다(0이 D 경로로 직접 보낸다). 자기 칸은 메타 없는 D 메시지로 나간다."""
    f = _fake(4)
    f.links([(2, 3), (0, 1)])                                              # {0, 1}, {2, 3}
    f.sense(3, [(20, 20), (21, 20), (22, 20)])
    f.sense(0, [(1, 1), (2, 1)])
    f.open()
    for _ in range(4):
        f.tick()
    pol = f.policy
    assert {(20, 20), (21, 20), (22, 20)} <= f.known(2)
    assert all(pol.org[2][p] == 3 for p, e in enumerate(pol.know[2]) if (e[0], e[1]) == (20, 20))
    n_before = len(f.sent)
    f.links([(0, 1), (1, 2)])                                              # {0, 1, 2}, {3}
    for _ in range(6):
        f.tick()
    later = f.sent[n_before:]
    relayed_by_2 = [(m, runs) for m, runs in _relay_maps(f, 2) if any(m is mm for mm, _kw in later)]
    assert relayed_by_2 and all(o == 3 for _m, runs in relayed_by_2 for o, _n in runs)
    assert {(20, 20), (21, 20), (22, 20)} <= f.known(0)                    # 1이 다시 중계(출처 3은 여전히 밖)
    for m, runs in _relay_maps(f, 1):
        assert all(o not in (0, 1, 2) for o, _n in runs)                   # 같은 성분 출처는 중계하지 않는다
    own = [m for m, kw in f.maps_sent() if kw.get("meta") is None]
    assert own and all({(c[0], c[1]) for c in m.payload} <= {(x, y) for x, y, _v in f._own_log[int(m.origin)]}
                       for m in own)                                       # 메타 없는 지도는 자기 칸만
    summ = pol.extra_summary()["scope"]
    assert summ["origin_relay_cells"] > 0 and summ["origin_meta_bytes"] > 0 and summ["origin_skipped"] > 0
    _check_org(pol)


def test_own_scope_relays_in_component_origins():
    """기제 제거 P6a('own'): 같은 성분 출처(0)의 칸도 로봇 1이 2에게 태그 7로 중계한다. 자기 칸만 D 경로다."""
    f = _fake(3, scope="own")
    f.links([(0, 1), (1, 2)])
    f.sense(0, [(5, 5), (6, 5)])
    f.open()
    for _ in range(4):
        f.tick()
    pol = f.policy
    by1 = _relay_maps(f, 1)
    assert by1 and any(o == 0 for _m, runs in by1 for o, _n in runs)
    for i in range(3):
        for _m, runs in _relay_maps(f, i):
            assert all(o != i for o, _n in runs)                           # 자기 칸은 중계하지 않는다
    summ = pol.extra_summary()["scope"]
    assert summ["relay_scope"] == "own" and summ["origin_skipped"] == 0 and not pol.parked.get((1, 2))
    _check_org(pol)


def test_relay_first_orders_relay_before_direct():
    """``scope_relay_first``: 같은 마이크로스텝에서 로봇 2의 태그 7 중계가 자기 칸 D 메시지보다 먼저 큐에 든다."""
    for first in (False, True):
        f = _fake(4, scope_relay_first=first) if first else _fake(4)
        f.links([(2, 3)])
        f.sense(3, [(20, 20), (21, 20)])
        f.open()
        for _ in range(4):
            f.tick()
        f.sense(2, [(30, 30), (31, 30)])
        n_before = len(f.sent)
        f.links([(1, 2)])
        f.tick()
        by2 = [(m, kw.get("meta") is not None) for m, kw in f.sent[n_before:]
               if int(m.origin) == 2 and m.kind == MAP]
        kinds = [tagged for _m, tagged in by2]
        assert True in kinds and False in kinds
        assert kinds.index(True) < kinds.index(False) if first else kinds.index(False) < kinds.index(True)
        gate = f.policy.extra_summary()["scope"]["scope_gate"]
        assert set(gate) == {"D", "R"}
        for k in set(gate["D"]) | set(gate["R"]):
            assert gate["D"].get(k, 0) + gate["R"].get(k, 0) <= f.policy.gate_deferrals[k]


def test_split_uses_member_count():
    """P6s: 성분 구성원 수가 팀 규모일 때만 D다(끝점 정보는 읽지 않는다). 성분이 나뉘면 R로 돌아간다."""
    f = _fake(3, scope="split")
    f.links([(0, 1), (1, 2)])
    f.sense(0, [(5, 5)])
    f.open()
    f.tick()
    assert f.policy._send_mode == ["D", "D", "D"]
    f.links([(0, 1)])
    f.tick()
    assert f.policy._send_mode == ["R", "R", "R"]


def test_split_frac_threshold_and_shutdown():
    """P6s 문턱 ``scope_split_frac``: 구성원 수가 ceil(frac x n) 이상이면 D. 기본 1.0은 팀 전체라 셧다운 한 대 뒤 늘 R이고,
    frac 0.75(n 4에서 3명)이면 남은 세 대가 한 성분일 때 D다. 살아 있으나 떨어진 로봇도 같은 문턱으로 본다(I0)."""
    with pytest.raises(ValueError):
        validate_options(HYBRID_SHARE, {"scope_split_frac": 0.9})                      # 'split'이 아니면 거절
    for bad in (0.0, 1.2):
        with pytest.raises(ValueError):
            validate_options(HYBRID_SHARE, {"relay_scope": "split", "scope_split_frac": bad})
    assert "scope_split_frac" not in option_schema("kang_fallback")
    for frac, after in ((None, "R"), (0.75, "D")):
        opts = {} if frac is None else {"scope_split_frac": frac}
        f = _fake(4, scope="split", **opts)
        f.links([(0, 1), (1, 2), (2, 3)])
        f.sense(0, [(5, 5)])
        f.open()
        f.tick()
        assert f.policy._send_mode == ["D"] * 4
        f.status[3] = SHUT
        f.links([(0, 1), (1, 2)])
        f.tick()
        assert f.policy._send_mode[:3] == [after] * 3
        f.links([(0, 1)])                                                   # 남은 팀도 나뉘면 R
        f.tick()
        assert f.policy._send_mode[:3] == ["R"] * 3
        summ = f.policy.extra_summary()["scope"]
        if frac is None:
            assert "scope_split_frac" not in summ and f.policy.split_min_members == 4
        else:
            assert summ["scope_split_frac"] == 0.75 and summ["split_min_members"] == 3
    g = _fake(4, scope="split", scope_split_frac=0.75)                     # 셧다운 없이 한 대만 떨어져도 같다
    g.links([(0, 1), (1, 2)])
    g.sense(0, [(5, 5)])
    g.open()
    g.tick()
    assert g.policy._send_mode == ["D", "D", "D", "R"]


def test_origin_parks_and_unparks_positions():
    """출처가 성분 안인 위치는 미뤄 두고(대기 목록에서 빠짐), 출처가 성분을 떠나면 대기 목록으로 돌아온다."""
    f = _fake(3)
    f.links([(0, 1), (1, 2)])
    f.sense(0, [(5, 5), (6, 5)])
    f.open()
    for _ in range(4):
        f.tick()
    pol = f.policy
    assert {(5, 5), (6, 5)} <= f.known(2)
    parked = pol.parked.get((1, 2), {})
    assert all(o == 0 for o in parked)
    pol._scope_filter(1, 2, {1, 2}, set())                                 # 0이 성분을 떠난 것으로 본다
    assert (1, 2) not in pol.parked or 0 not in pol.parked[(1, 2)]
    for p in pol.pending.get((1, 2), []):
        assert pol.org[1][p] == 0
    _check_org(pol)


def test_origin_shutdown_origin_is_outside():
    """셧다운 로봇(성분 번호 음수)이 출처인 칸은 성분 밖으로 보고 중계 후보로 남긴다."""
    f = _fake(3)
    f.links([(0, 1), (1, 2)])
    f.sense(0, [(5, 5)])
    f.open()
    for _ in range(3):
        f.tick()
    f.status[0] = SHUT
    f.links([(0, 1), (1, 2)])                                              # 셧다운 로봇은 링크에서 빠진다
    for _ in range(3):
        f.tick()
    pol = f.policy
    assert all(o != 0 for o in pol.parked.get((1, 2), {}))
    _check_org(pol)


def test_origin_over_budget_defers():
    """예산을 넘는 출처 인지 중계는 남길 자기 칸이 없으므로 이월한다."""
    f = _fake(4, mod_budget="on", budget_beta=1.0, budget_burst_bytes=0)
    f.links([(2, 3)])
    f.sense(3, [(20, 20), (21, 20)])
    f.open()
    for _ in range(4):
        f.tick()
    pol = f.policy
    pol._over_budget = lambda *a, **k: True
    f.links([(1, 2)])
    deferred0 = pol.gate_deferrals["budget"]
    n_before = len(f.sent)
    for _ in range(3):
        f.tick()
    assert pol.gate_deferrals["budget"] > deferred0
    assert not [m for m, kw in f.sent[n_before:] if kw.get("meta") is not None]


# ------------------------------------------------------------------------------------------------ 한 성분 에피소드
def _episode(profile, opts, steps=10):
    env = Gen3Env(num_agents=6, link_profile=profile, share_policy=HYBRID_SHARE, share_options=dict(opts),
                  protocol=ProtocolConfig("tcp_like", encoding="compact", tcp_initial_rto_s=1.0), **SMALL)
    env.reset(seed=3)
    _steps(env, steps)
    pol = env._gen3_share
    out = (np.array(env.beliefs, copy=True), env.transport.metrics()["app_bytes_generated"], pol.direct_messages,
           pol.relay_messages, pol.extra_summary())
    env.close()
    return out


@pytest.mark.parametrize("scope,first", [("origin", False), ("split", False), ("origin", True)])
def test_one_component_equals_direct_lock(scope, first):
    """작은 지도에서 팀이 늘 한 성분이고 rate1e4의 규칙이 R을 고르면, 범위 송신은 D 고정과 같은 믿음과 생성 바이트를 낸다
    (중계 먼저여도 중계할 칸이 없으므로 같다)."""
    base = _episode("rate1e4", {"mode_lock": "direct", "mod_budget": "on"})
    opts = {"relay_scope": scope, "mod_budget": "on"}
    if first:
        opts["scope_relay_first"] = True
    got = _episode("rate1e4", opts)
    assert got[4]["relay_fraction"] == 1.0                                 # 규칙은 R이었다
    assert np.array_equal(base[0], got[0]) and base[1:4] == got[1:4]
    assert got[4]["scope"]["scope_direct_robot_s"] > 0


# ------------------------------------------------------------------------------------------------ 정보 경계
def test_origin_information_boundary():
    env = Gen3Env(num_agents=4, link_profile="rate1e4", share_policy=HYBRID_SHARE,
                  share_options={"relay_scope": "origin"},
                  protocol=ProtocolConfig("tcp_like", encoding="compact", tcp_initial_rto_s=1.0), **SMALL)
    env.reset(seed=3)
    pol = env._gen3_share
    _guard_policy(pol)
    pol.org = _Owned(pol.org, pol, int, "org")
    pol.parked = _Owned(pol.parked, pol, _row_owner, "parked")
    infos = _steps(env, 10)
    assert infos and pol.stats.messages > 0
    pol._acting = 0
    with pytest.raises(BoundaryError):
        pol.org[1]
    with pytest.raises(BoundaryError):
        pol.parked.get((1, 0))
    pol._acting = None
    env.close()
