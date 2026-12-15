"""[S5] KF ``kang_fallback``와 KT ``kang_timer``(명세 `docs/research/proposal/20261215_s5_baseline_fidelity_spec.md` 3.2절 13개,
3.3절 16개 시험).

실패 사건은 두 갈래로 만든다. (1) ``_on_direct_outcome``에 사건을 직접 넣는다(진입 신호, 계수, 만료처럼 사건 열이 정확해야 하는
시험. 사건 시각은 직전 ``enqueue``의 시각 ``f.now``이며 실제 정산과 같다). (2) 실제 정산 경로(``_settle_all``)로 만든다. 지도 메시지의
송신을 막는 대역 전송 변형(``Hole``)은 첫 전송부터 프레임을 내보내지 않아 응답 대기 시간 초과가 예약되지 않으므로 메시지가 계속 미결로 남고
정지 문턱(``stall_floor_s`` 5 s)에 ``transport.abandon``으로 포기되어 'stall'로 정산된다. 모든 프레임을 링크에서 잃게 하면(``_lossy``)
응답 대기 2 s에 소진되어 'exhausted'로 정산된다(``max_retries=0``). 교대, 전달 종료, 요약, 부분 성분처럼 정책 전체 경로가 필요한 시험과
``test_*_reaches_r_through_real_*``가 이 경로를 쓰고 ``_spy``로 정산 종류를 확인한다. 링크가 없는 장면에서는 송신이 없으므로 미결
집합(U_i)과 계수를 손으로 정확히 통제한다. 사건이 정산된 마이크로스텝의 모드는 그대로이고 다음 ``enqueue``의 모드에 반영된다(C9).
"""
from dataclasses import replace

import pytest

from sim2d import comm as _comm
from sim2d_gen3.share import HYBRID_SHARE, make_policy, validate_options

from .baseline_fake import SHUT
from .test_share_hybrid import HFake, _comp

MAP, PLAN = _comm.MessageKind.MAP_DELTA, _comm.MessageKind.PLAN
KF, KT = "kang_fallback", "kang_timer"
PREFIX = {KF: "kf", KT: "kt"}


# ------------------------------------------------------------------------------------------------ 도우미
class Hole:
    """지정한 (출발, 수신) 쌍의 ``kind`` 메시지를 첫 전송부터 내보내지 않는다(응답 대기 장부에는 남아 소진된다)."""

    def __init__(self, transport, pairs, kind=MAP):
        self.on, self.pairs, self.kind = True, set(pairs), kind
        raw = transport._send

        def send(message, encoded, attempt, generated=False):
            if self.on and message.kind == self.kind and (message.origin, message.receiver) in self.pairs:
                return False
            return raw(message, encoded, attempt, generated)
        transport._send = send


def _mk(name, n=3, links=(), sense=None, hole=None, **opts):
    """링크와 센싱을 정하고 첫 ``enqueue``(t = 0)까지 마친 대역 환경. 손실 없는 e2e, 재시도 0, 응답 대기 2 s.
    ``hole``은 지도 메시지를 막을 (출발, 수신) 쌍(첫 ``enqueue`` 전에 건다)이고 ``f.hole``에 둔다."""
    f = HFake(n, protocol="e2e_message_arq", rate=1e5, max_retries=0, ack_timeout_s=2.0)
    f._gen3_share = make_policy(name, n, **opts)
    f.links(list(links))
    f.hole = Hole(f.transport, hole) if hole else None
    for i, cells in (sense or {}).items():
        f.sense(i, cells)
    f.open()
    return f


def _tick(f, dt=1.0):
    """마이크로스텝 길이 ``dt``로 한 번 진행(``micro_step_s``도 맞춘다)."""
    f.micro_step_s = dt
    f.now = round(f.now + dt, 6)
    f.transport.advance(f.now)
    f._gen3_apply_delivered()
    f._gen3_enqueue(_comp(f.wire_state.adjacency), f.now)


def _to(f, t, dt=1.0):
    while f.now < t - 1e-9:
        _tick(f, dt)


def _fail(f, pair, kind="exhausted", t=None):
    """로봇 ``pair[0]``의 현재 센싱 칸 전부를 실은 D 메시지가 ``kind``로 정산된 것과 같은 사건을 넣는다."""
    i = pair[0]
    f.policy._on_direct_outcome(f, pair, kind, list(range(len(f._own_log[i]))), f.now if t is None else t)


def _done(f, pair):
    f.policy._on_direct_outcome(f, pair, "done", [], f.now)


def _modes(f, i=0):
    return f.policy.mode[i]


def _walk(f, until, i=0, dt=1.0):
    """``until``까지 한 걸음씩 가며 (시각, 모드) 목록을 모은다."""
    out = []
    while f.now < until - 1e-9:
        _tick(f, dt)
        out.append((f.now, f.policy.mode[i]))
    return out


def _flips(rows, start):
    """모드가 바뀐 시각 목록. ``start``는 첫 줄 이전의 모드."""
    out, prev = [], start
    for t, m in rows:
        if m != prev:
            out.append((t, m))
            prev = m
    return out


def _keys(cells):
    return {(x << 16) | y for x, y in cells}


def _undeliv(pol):
    """U_0의 칸 수(합집합, 부작용 없이 센다. 능력은 여기서 모두 참인 장면만 쓴다)."""
    union = set()
    for pair, cells in pol.failed.items():
        union |= cells - pol.has.get(pair, set())
    return len(union)


def _signature(f):
    return [(int(m.kind), m.origin, m.sender, m.receiver, m.seq, float(m.created_tick), repr(m.payload),
             tuple(sorted((k, repr(v)) for k, v in kw.items()))) for m, kw in f.sent]


A_CELLS = [(x, 3) for x in range(1, 20)]


def _episode(policy, steps=40):
    """실패가 없는 에피소드(링크 고정, 센싱이 시간에 따라 늘어난다). 같은 장면을 어느 정책에든 쓴다."""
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


# ------------------------------------------------------------------------------------------------ KF 3.2절
def test_kf_starts_in_d_and_counts_only_d_outcomes():
    # (a) 부하가 높아도 첫 enqueue 뒤 모두 D(하이브리드 기본이면 같은 장면에서 R로 시작한다)
    def scene(policy):
        f = HFake(3, protocol="e2e_message_arq", rate=1e4, max_retries=0, ack_timeout_s=2.0)
        f._gen3_share = policy
        f.links([(0, 1), (1, 2), (0, 2)])
        for i in range(3):
            f.sense(i, [(x, 10 * i + 3) for x in range(1, 61)])
        f.open()
        return f
    ctrl = scene(make_policy(HYBRID_SHARE, 3))
    assert "R" in ctrl.policy.mode                                  # 대조: 같은 부하에서 하이브리드의 ρ̂ 시작은 R이다
    f = scene(make_policy(KF, 3))
    assert f.policy.mode == ["D", "D", "D"] and f.policy.mode_switches == 0
    # (b) 요약 메시지의 소진은 세지 않는다: 요약(PLAN)을 막고 전송 계층이 포기시켜 소진 상태로 만든다
    g = HFake(2, protocol="e2e_message_arq", rate=1e5, max_retries=0, ack_timeout_s=2.0)
    g._gen3_share = make_policy(KF, 2, sync_period=1.0)
    g.links([(0, 1)])
    Hole(g.transport, {(0, 1), (1, 0)}, kind=PLAN)
    g.sense(0, A_CELLS)
    g.open()
    for k in range(40):
        g.tick()
        for m, _kw in g.controls_sent():
            key = g.transport._key(m)
            if g.transport.message_state(key) == "pending" and g.transport.abandon(key, wait_for_source=False):
                assert g.transport.message_state(key) == "exhausted"
        if k == 10:
            g.sense(1, [(40, 40)])
    summaries = [m for m, _kw in g.controls_sent()]
    assert len(summaries) >= 3 and g.policy.sync_messages == len(summaries)
    assert all(g.transport.message_state(g.transport._key(m)) in ("exhausted", "pending") for m in summaries)
    assert sum(g.transport.message_state(g.transport._key(m)) == "exhausted" for m in summaries) >= 2
    assert g.policy.fail_events == 0 and g.policy.fail_count == {} and g.policy.mode == ["D", "D"]
    # (c) R 모드의 정산은 세지 않는다(KF8): 실제 소진(D 실패로 R에 든 뒤 R 지도 메시지도 막혀 소진된다)과 직접 넣은 사건 모두
    h = _mk(KF, 2, links=[(0, 1)], sense={0: A_CELLS}, hole={(0, 1)}, retry_s=5.0, fail_limit=2, phase_s=200.0)
    pol = h.policy
    _walk(h, 60)
    assert _modes(h) == "R" and pol.r_entries == 1 and pol.fail_count == {}
    events, counted, rewinds = pol.fail_events, pol.counted_failures, pol.stats.rewinds
    _walk(h, 120)
    assert _modes(h) == "R" and pol.stats.rewinds > rewinds         # R 모드 지도 메시지가 막혀 소진된다
    _fail(h, (0, 1))
    assert (pol.fail_events, pol.counted_failures, pol.fail_count) == (events, counted, {})


def test_kf_pair_three_spaced_failures_switch_to_r():
    f = _mk(KF, 4)                                                  # retry_s 20, fail_limit 3
    pol = f.policy
    _fail(f, (0, 1))                                                # t = 0: 센다
    _to(f, 10)
    _fail(f, (0, 1))                                                # t = 10: 간격 안, 세지 않는다
    assert pol.fail_count[(0, 1)] == 1 and pol.fail_events == 2 and pol.counted_failures == 1
    _to(f, 20)
    _fail(f, (0, 1))                                                # t = 20: 두 번째
    assert pol.fail_count[(0, 1)] == 2
    _to(f, 40)
    assert _modes(f) == "D"
    _fail(f, (0, 1))                                                # t = 40: 세 번째
    assert pol.fail_count[(0, 1)] == 3 and _modes(f) == "D"         # 정산한 마이크로스텝의 모드는 그대로(C9)
    _tick(f)
    assert _modes(f) == "R" and f.policy.mode[1:] == ["D", "D", "D"] and pol.r_entries == 1 and pol.fail_count == {}
    # 서로 다른 쌍의 실패 1건씩은 쌓이지 않는다
    g = _mk(KF, 4)
    for j in (1, 2, 3):
        _fail(g, (0, j))
    assert g.policy.fail_count == {(0, 1): 1, (0, 2): 1, (0, 3): 1}
    for _ in range(30):
        _tick(g)
    assert _modes(g) == "D" and g.policy.r_entries == 0


def test_kf_pair_done_resets_only_that_pair():
    f = _mk(KF, 3)
    pol = f.policy
    _fail(f, (0, 1))
    _fail(f, (0, 2))
    _to(f, 20)
    _fail(f, (0, 1))
    assert pol.fail_count == {(0, 1): 2, (0, 2): 1}
    _to(f, 25)
    _done(f, (0, 1))
    assert pol.fail_count == {(0, 2): 1} and (0, 1) not in pol.last_fail_t and pol.nonzero_clears == 1
    _to(f, 40)
    _fail(f, (0, 1))
    _to(f, 60)
    _fail(f, (0, 1))
    assert pol.fail_count[(0, 1)] == 2                              # 0에서 다시 쌓인다: 지운 뒤 두 건
    _tick(f)
    assert _modes(f) == "D" and pol.r_entries == 0


def test_kf_other_member_success_does_not_clear_pair_failures():
    f = _mk(KF, 3)
    pol = f.policy
    _fail(f, (0, 1))
    _to(f, 20)
    _fail(f, (0, 1))
    _to(f, 25)
    for _ in range(3):                                              # 구성원 2에 대한 done이 여러 번
        _done(f, (0, 2))
    _to(f, 28)
    _done(f, (0, 2))
    assert pol.fail_count[(0, 1)] == 2 and pol.nonzero_clears == 0
    _to(f, 40)
    _fail(f, (0, 1))
    assert pol.fail_count[(0, 1)] == 3
    _tick(f)
    assert _modes(f) == "R" and pol.r_entries == 1


def test_kf_scope_robot_any_done_resets():
    results = {}
    for scope in ("pair", "robot"):
        f = _mk(KF, 3, scope=scope)
        pol = f.policy
        _fail(f, (0, 1))
        _to(f, 20)
        _fail(f, (0, 1))
        _to(f, 25)
        _done(f, (0, 2))
        if scope == "robot":
            assert pol.fail_count == {} and pol.nonzero_clears == 1
        _to(f, 40)
        _fail(f, (0, 1))
        _tick(f)
        results[scope] = (_modes(f), pol.nonzero_clears)
    assert results == {"pair": ("R", 0), "robot": ("D", 1)}


def test_kf_pair_counter_chain_expiry():
    # (1) 마지막으로 센 실패에서 2 x retry_s를 넘으면 지워지고 다음 실패는 계수 1이다. 정확히 2 x retry_s는 잇는다
    f = _mk(KF, 3)
    pol = f.policy
    _fail(f, (0, 1))
    _to(f, 20)
    _fail(f, (0, 1))
    _to(f, 60)                                                      # 20 + 40: 아직 사슬이다
    assert pol.fail_count[(0, 1)] == 2 and pol.chain_expiries == 0
    _tick(f)                                                        # t = 61: 경과 41 s > 40 s
    assert pol.fail_count == {} and pol.last_fail_t == {} and pol.chain_expiries == 1
    _fail(f, (0, 1))
    assert pol.fail_count[(0, 1)] == 1
    _to(f, 100)
    assert _modes(f) == "D"
    g = _mk(KF, 3)                                                  # 정확히 2 x retry_s 뒤의 실패는 이어 센다
    _fail(g, (0, 1))
    _to(g, 20)
    _fail(g, (0, 1))
    _to(g, 60)
    _fail(g, (0, 1))
    assert g.policy.fail_count[(0, 1)] == 3 and g.policy.chain_expiries == 0
    _tick(g)
    assert _modes(g) == "R"
    # (2) 구성원이 성분 밖이 되거나 능력을 잃어도 계수는 남고, 이탈로 정산되는 진행 중 메시지의 실패가 사슬을 이어 R로 간다
    h = _mk(KF, 3, links=[(0, 1)])
    _fail(h, (0, 1))
    _to(h, 20)
    _fail(h, (0, 1))
    h.links([])                                                     # 1이 성분 밖이 된다
    h.status[1] = SHUT                                              # can_send_map(0, 1)도 거짓이 된다
    _to(h, 35)
    assert h.policy.fail_count == {(0, 1): 2} and h.policy.chain_expiries == 0 and _modes(h) == "D"
    _to(h, 40)
    _fail(h, (0, 1))                                                # 이탈 때문에 정산되는 진행 중 메시지의 실패
    _tick(h)
    assert _modes(h) == "R" and h.policy.r_entries == 1
    # (3) 같은 _rule_mode에서 진입 판정이 만료 검사보다 먼저다(retry_s 0.25: 만료 경계 0.5 s가 한 마이크로스텝보다 짧다)
    e = _mk(KF, 3, retry_s=0.25)
    for t in (-0.2, 0.1, 0.4):                                      # 간격 0.3 s: 센 실패 3건, 마지막은 t = 0.4
        e.policy._on_direct_outcome(e, (0, 1), "exhausted", [], t)
    assert e.policy.fail_count[(0, 1)] == 3 and e.policy.chain_expiries == 0
    _tick(e)                                                        # t = 1.0: 마지막 실패에서 0.6 s > 0.5 s
    assert _modes(e) == "R" and e.policy.r_entries == 1 and e.policy.chain_expiries == 0
    e2 = _mk(KF, 3, retry_s=0.25)                                   # 같은 시각이라도 계수 2이면 만료가 지운다
    for t in (-0.2, 0.1):
        e2.policy._on_direct_outcome(e2, (0, 1), "exhausted", [], t)
    _tick(e2)
    assert e2.policy.fail_count == {} and e2.policy.chain_expiries == 1 and _modes(e2) == "D"
    # (4) scope = robot에는 만료가 없다
    r = _mk(KF, 3, scope="robot")
    _fail(r, (0, 1))
    _to(r, 20)
    _fail(r, (0, 1))
    _to(r, 200)
    assert r.policy.fail_count == {0: 2} and r.policy.chain_expiries == 0
    _fail(r, (0, 2))
    _tick(r)
    assert _modes(r) == "R"


def test_kf_returns_to_d_after_phase_s():
    f = _mk(KF, 3, phase_s=10.0, retry_s=5.0, fail_limit=2)
    pol = f.policy
    _fail(f, (0, 1))
    _to(f, 5)
    _fail(f, (0, 1))
    _tick(f)
    t_e = f.now
    assert _modes(f) == "R" and pol.since[0] == t_e and pol.fail_count == {}
    rows = _walk(f, t_e + 10)
    assert all(m == "R" for t, m in rows[:-1]) and rows[-1] == (t_e + 10, "D")       # 직전까지 R, t_e + phase_s에 D
    assert pol.fail_count == {} and pol.r_entries == 1
    _fail(f, (0, 1))                                                # 복귀 뒤 새 실패 하나로는 R로 가지 않는다
    for _ in range(5):
        _tick(f)
    assert _modes(f) == "D" and pol.fail_count == {(0, 1): 1}


def test_kf_no_load_rule():
    seq = {}
    for label, rho in (("high", 9.9), ("low", 0.0), ("mid", 0.2)):
        f = _mk(KF, 3, retry_s=5.0, fail_limit=2, phase_s=20.0)
        f.policy.rho_hat = lambda env, cs, i, rho=rho: (rho, {"n_dom": 1})
        rows = []
        for t in range(80):
            if t in (0, 5):
                _fail(f, (0, 1))
            _tick(f)
            rows.append("".join(f.policy.mode))
        seq[label] = rows
    assert seq["high"] == seq["low"] == seq["mid"]
    flat = seq["high"]
    assert flat[0] == "DDD" and "RDD" in flat and flat[-1] == "DDD"          # R는 실패로만 들어가고 시간으로만 나온다
    assert flat.count("RDD") == 20 and f.policy.mode_switches == 2


def test_kf_options_and_modules_guard():
    bad = {"theta_hi": 0.3, "theta_lo": 0.1, "dwell_s": 10.0, "mode_lock": "direct", "mod_loss": "on", "mod_reach": "on",
           "mod_budget": "on", "anchor": 1}
    for key, value in bad.items():
        with pytest.raises(ValueError):
            make_policy(KF, 3, **{key: value})
        with pytest.raises(ValueError):
            validate_options(KF, {key: value})
    for scope in ("pair", "robot"):
        assert make_policy(KF, 3, scope=scope).scope == scope
    with pytest.raises(ValueError):
        make_policy(KF, 3, scope="group")
    for key, value in (("retry_s", 0.0), ("fail_limit", 0), ("phase_s", -1.0)):
        with pytest.raises(ValueError):
            make_policy(KF, 3, **{key: value})
    pol = make_policy(KF, 3, retry_s=10.0, fail_limit=2)
    assert (pol.retry_s, pol.fail_limit, pol.phase_s, pol.scope) == (10.0, 2, 60.0, "pair")
    assert pol.options == {"retry_s": 10.0, "fail_limit": 2}


def test_kf_equals_direct_h37_without_failure():
    kf, kf_modes = _episode(make_policy(KF, 3))
    h37, _ = _episode(make_policy(HYBRID_SHARE, 3, mode_lock="direct"))
    assert kf.policy.fail_events == 0 and kf.policy.stats.rewinds == 0 and set(kf_modes) == {"DDD"}
    assert len(kf.maps_sent()) >= 4 and kf.sent and _signature(kf) == _signature(h37)
    assert kf.policy.sync_messages == h37.policy.sync_messages >= 2


def test_kf_time_in_seconds():
    seen = {}
    for dt in (1.0, 0.5):
        f = _mk(KF, 3, retry_s=5.0, fail_limit=3, phase_s=10.0)
        f.micro_step_s = dt
        pol = f.policy
        stamps = []
        for t in (0.0, 5.0, 10.0):                                  # 초 단위로 같은 사건 열
            _to(f, t, dt)
            _fail(f, (0, 1))
            stamps.append(f.now)
        settled = f.now
        assert _modes(f) == "D"
        _tick(f, dt)                                                # 다음 enqueue에서 R(한 마이크로스텝 지연)
        t_e = f.now
        assert _modes(f) == "R" and pol.since[0] == t_e and t_e == settled + dt
        rows = _walk(f, t_e + 10.0 + 2 * dt, dt=dt)
        back = [t for t, m in rows if m == "D"][0]
        assert back == t_e + 10.0                                   # 복귀는 t_e + phase_s(마이크로스텝의 배수)
        assert all(m == "R" for t, m in rows if t < back)
        seen[dt] = t_e
    assert abs(seen[1.0] - seen[0.5]) <= 1.0 and seen[1.0] - seen[0.5] == 0.5


def test_kf_one_microstep_delay():
    # 실제 정산: 막힌 링크의 지도 메시지가 소진되어 세 번째 실패가 생긴 마이크로스텝의 모드는 D, 다음 enqueue에서 R이다
    f = _mk(KF, 2, links=[(0, 1)], sense={0: A_CELLS}, hole={(0, 1)}, retry_s=5.0, fail_limit=3, phase_s=30.0)
    pol = f.policy
    rows = []
    for _ in range(60):
        _tick(f)
        rows.append((f.now, pol.fail_count.get((0, 1), 0), pol.r_entries, pol.mode[0]))
    third = [r for r in rows if r[1] == 3][0]                       # 세 번째 센 실패가 장부에 오른 마이크로스텝
    assert third[3] == "D" and third[2] == 0
    nxt = [r for r in rows if r[0] == third[0] + 1.0][0]
    assert nxt[3] == "R" and nxt[2] == 1 and nxt[1] == 0            # 다음 enqueue에서 R, 계수는 진입에서 지워진다
    assert all(r[3] == "D" for r in rows if r[0] <= third[0])


def _spy(pol):
    """``_settle_all``가 정책에 넘기는 D 모드 지도 메시지의 정산 결과를 (시각, 쌍, 종류, 칸 수, 그때의 모드)로 모은다(동작은 그대로).
    이 파일의 실제 정산 시험은 정책 훅을 직접 부르지 않으므로 여기에 모인 것은 전부 ``_settle_all``이 만든 사건이다."""
    seen, raw = [], pol._on_direct_outcome

    def spy(env, pair, kind, positions, t):
        seen.append((t, tuple(pair), kind, len(positions), pol.mode[pair[0]]))
        return raw(env, pair, kind, positions, t)
    pol._on_direct_outcome = spy
    return seen


def _lossy(f):
    """모든 프레임이 링크에서 사라지는 장면: 지도 메시지는 정지 문턱(5 s)보다 먼저 응답 대기(2 s)로 소진된다."""
    f.transport.profile = replace(f.transport.profile, provenance={}, fixed_frame_loss=1.0, max_link_retries=0)


def test_kf_reaches_r_through_real_stall_settlement():
    """막힌 링크의 D 지도 메시지가 정지 문턱 5 s에 포기되면(``_settle_all``의 stall 경로) 세 번째 센 실패 다음 enqueue에서 R로 들어가고,
    R 중의 정산은 세지 않으며, ``phase_s`` 뒤 D로 돌아와 계수가 0에서 다시 쌓인다."""
    f = _mk(KF, 2, links=[(0, 1)], sense={0: A_CELLS}, hole={(0, 1)}, retry_s=5.0, fail_limit=3, phase_s=30.0)
    pol, tr = f.policy, f.transport
    seen = _spy(pol)
    _walk(f, 15)
    assert [(t, kind, n, m) for t, _p, kind, n, m in seen] == [(5.0, "stall", len(A_CELLS), "D"), (10.0, "stall", len(A_CELLS), "D"),
                                                               (15.0, "stall", len(A_CELLS), "D")]
    assert tr.metrics()["drop_reasons"]["abandoned"] == pol.stall_abandons == pol.stats.rewinds == 3     # 전송 계층이 포기한 것
    assert pol.fail_count == {(0, 1): 3} and pol.mode == ["D", "D"] and pol.r_entries == 0          # C9: 정산한 마이크로스텝은 D
    _tick(f)
    assert f.now == 16.0 and pol.mode == ["R", "D"] and pol.r_entries == 1 and pol.fail_count == {} and pol.mode_switches == 1
    assert (pol.fail_events, pol.counted_failures) == (3, 3)
    # R 중에 정산되는 D 메시지(t = 20)는 세지 않는다(KF8): 사건이 정책에 오지만 계수와 사건 수는 그대로다
    _walk(f, 21)
    assert seen[3] == (20.0, (0, 1), "stall", len(A_CELLS), "R")
    assert (pol.fail_events, pol.counted_failures, pol.fail_count) == (3, 3, {}) and pol.mode[0] == "R"
    # 진입 시각 16에서 phase_s = 30 뒤인 t = 46에 D로 돌아온다
    rows = _walk(f, 46)
    assert [m for t, m in rows if t < 46.0] == ["R"] * 24 and rows[-1] == (46.0, "D")           # t = 22..45
    # 돌아온 D에서 계수는 0부터 쌓이고(51, 56, 61) 두 번째 진입은 t = 62다
    _walk(f, 61)
    assert [(t, k, m) for t, _p, k, _n, m in seen[4:]] == [(51.0, "stall", "D"), (56.0, "stall", "D"), (61.0, "stall", "D")]
    assert pol.fail_count == {(0, 1): 3} and pol.mode[0] == "D"
    _tick(f)
    assert pol.mode[0] == "R" and pol.r_entries == 2
    s = pol.extra_summary()
    assert (s["kf_fail_events"], s["kf_counted_failures"], s["kf_r_entries"]) == (6, 6, 2)
    assert {k for _t, _p, k, _n, _m in seen} == {"stall"}


def test_kf_reaches_r_through_real_exhausted_settlement():
    """같은 규칙이 응답 대기 소진('exhausted', 정지 문턱 전에 끝나는 정산)에도 적용된다: 소진 사건을 넣는 코드를 부르지 않고 링크 손실로 만든다."""
    f = _mk(KF, 2, links=[(0, 1)], sense={0: A_CELLS}, retry_s=2.5, fail_limit=3, phase_s=30.0)
    _lossy(f)
    pol = f.policy
    seen = _spy(pol)
    _walk(f, 9)
    assert [(t, k, m) for t, _p, k, _n, m in seen] == [(3.0, "exhausted", "D"), (6.0, "exhausted", "D"), (9.0, "exhausted", "D")]
    assert pol.stall_abandons == 0 and f.transport.metrics()["drop_reasons"].get("abandoned", 0) == 0
    assert pol.fail_count == {(0, 1): 3} and pol.mode[0] == "D"
    _tick(f)
    assert pol.mode[0] == "R" and pol.r_entries == 1 and pol.fail_count == {}
    _walk(f, 13)
    assert seen[3][:3] == (12.0, (0, 1), "exhausted") and seen[3][4] == "R"      # R 중의 소진도 세지 않는다
    assert (pol.fail_events, pol.counted_failures) == (3, 3)


def test_kt_reaches_r_through_real_stall_settlement():
    """KT도 같은 실제 정산 경로로 진입한다. stall 정산의 칸 위치가 실패한 칸(U_i)이 되고, 교대 중의 정산은 사건 수에만 들어가며, R 위상에서
    전달이 확인되면 교대가 끝난다."""
    f = _mk(KT, 2, links=[(0, 1)], sense={0: A_CELLS}, hole={(0, 1)}, retry_s=5.0, fail_limit=3, phase_s=30.0)
    pol, hole = f.policy, f.hole
    seen = _spy(pol)
    _walk(f, 5)
    assert seen == [(5.0, (0, 1), "stall", len(A_CELLS), "D")] and pol.failed == {(0, 1): _keys(A_CELLS)}   # 정산 위치가 칸 키가 된다
    _walk(f, 15)
    assert [k for _t, _p, k, _n, _m in seen] == ["stall"] * 3 and pol.fail_count == {(0, 1): 3} and pol.mode[0] == "D"
    _tick(f)
    assert pol.mode[0] == "R" and pol.r_entries == 1 and pol._alt == {0: {"t_e": 16.0, "k": 0}} and pol.alt_phases == 1
    assert pol.fail_count == {} and _undeliv(pol) == len(A_CELLS)
    _walk(f, 21)                                                    # t = 20의 정산은 교대 중이라 진입 계수를 세지 않는다
    assert seen[3][2:] == ("stall", len(A_CELLS), "R") and (pol.fail_events, pol.counted_failures, pol.fail_count) == (4, 3, {})
    rows = _walk(f, 80)                                             # 위상 경계: 16 + 30 k
    assert _flips(rows, "R") == [(46.0, "D"), (76.0, "R")] and pol.alt_phases == 3 and pol.alt_phases_out_comp == 0
    assert pol.stops == 0 and pol.failed == {(0, 1): _keys(A_CELLS)} and {k for _t, _p, k, _n, _m in seen} == {"stall"}
    hole.on = False                                                 # 링크가 풀리면 R 위상의 지도 메시지가 확인되어 교대가 끝난다
    for _ in range(12):
        _tick(f)
    assert pol.stops == 1 and pol._alt == {} and pol.failed == {} and pol.mode[0] == "D" and _keys(A_CELLS) <= pol.has[(0, 1)]
    s = pol.extra_summary()
    assert (s["kt_r_entries"], s["kt_alt_phases"], s["kt_stops"]) == (1, 3, 1) and s["kt_fail_events"] == pol.fail_events


def test_kt_reaches_r_through_real_exhausted_settlement():
    f = _mk(KT, 2, links=[(0, 1)], sense={0: A_CELLS}, retry_s=2.5, fail_limit=3, phase_s=30.0)
    _lossy(f)
    pol = f.policy
    seen = _spy(pol)
    _walk(f, 9)
    assert [(t, k, m) for t, _p, k, _n, m in seen] == [(3.0, "exhausted", "D"), (6.0, "exhausted", "D"), (9.0, "exhausted", "D")]
    assert pol.stall_abandons == 0 and pol.failed == {(0, 1): _keys(A_CELLS)} and pol.fail_count == {(0, 1): 3}
    _tick(f)
    assert pol.mode[0] == "R" and pol.r_entries == 1 and pol._alt[0]["t_e"] == 10.0
    _walk(f, 13)
    assert seen[3][2] == "exhausted" and (pol.fail_events, pol.counted_failures) == (4, 3)


def test_kf_failure_counters_reported():
    f = _mk(KF, 3, phase_s=10.0)
    pol = f.policy
    _fail(f, (0, 1))                                                # t = 0: 센다
    _to(f, 5)
    _fail(f, (0, 1), kind="stall")                                  # t = 5: 간격 안, 세지 않는다(stall도 실패 사건)
    _to(f, 20)
    _fail(f, (0, 1))                                                # t = 20: 센다
    _to(f, 25)
    _done(f, (0, 1))                                                # 0이 아닌 계수를 done이 지운다
    _to(f, 30)
    _fail(f, (0, 1))
    _to(f, 71)                                                      # 30 + 41: 만료
    assert pol.chain_expiries == 1
    _to(f, 80)
    _fail(f, (0, 1))
    _to(f, 100)
    _fail(f, (0, 1))
    _to(f, 120)
    _fail(f, (0, 1))
    _to(f, 135)
    s = pol.extra_summary()
    assert (s["kf_fail_events"], s["kf_counted_failures"], s["kf_r_entries"], s["kf_nonzero_clears"],
            s["kf_chain_expiries"]) == (7, 6, 1, 1, 1)
    assert s["kf_fail_events"] >= s["kf_counted_failures"] and not any(k.startswith("kt_") for k in s)
    # R 시간은 기존 장부: 로봇 3대의 직접 + 중계 시간의 합은 3 x 경과 시간이다
    assert abs(s["relay_robot_s"] + s["direct_robot_s"] - 3 * f.now) < 1e-6
    assert s["relay_robot_s"] == pytest.approx(10.0, abs=1e-6)


# ------------------------------------------------------------------------------------------------ KT 3.3절
def _kt_real(links=((0, 1),), n=2, sense=None, cells=A_CELLS, **opts):
    """로봇 0이 1에게 보내는 지도 메시지가 영구히 소진되는 장면(실제 정산 경로)."""
    base = dict(retry_s=5.0, fail_limit=2, phase_s=30.0)
    base.update(opts)
    f = _mk(KT, n, links=links, sense=sense if sense is not None else {0: cells}, hole={(0, 1)}, **base)
    return f, f.hole


def test_kt_enters_r_on_same_signal_as_kf():
    for scope in ("pair", "robot"):
        seqs = {}
        for name in (KF, KT):
            f = _mk(name, 3, sense={0: A_CELLS}, scope=scope)
            rows = []
            for t in range(50):
                if t in (0, 20, 40):
                    _fail(f, (0, 1))
                _tick(f)
                rows.append(f.policy.mode[0])
            seqs[name] = rows
        assert seqs[KF] == seqs[KT]
        assert seqs[KT][40] == "R" and seqs[KT][39] == "D"          # 세 번째 사건 다음 enqueue(t = 41)
    # 신호가 서도 미결 집합이 비어 있으면(실을 칸이 없는 실패) KT만 진입하지 않는다
    res = {}
    for name in (KF, KT):
        f = _mk(name, 3)                                            # 센싱한 칸이 없다
        for t in (0, 20, 40):
            _to(f, t)
            _fail(f, (0, 1))
        _tick(f)
        res[name] = f.policy.mode[0]
    assert res == {KF: "R", KT: "D"}


def test_kt_entry_skipped_when_undelivered_empty_at_entry():
    f = _mk(KT, 3, sense={0: A_CELLS})
    pol = f.policy
    for t in (0, 20, 40):
        _to(f, t)
        _fail(f, (0, 1))
    assert pol.fail_count[(0, 1)] == 3 and _undeliv(pol) == len(A_CELLS)
    pol.has.setdefault((0, 1), set()).update(_keys(A_CELLS))        # 정산과 다음 enqueue 사이에 받은 지도나 요약이 채운다
    _tick(f)
    assert _modes(f) == "D" and pol.r_entries == 0 and pol.entry_skipped == 1
    assert pol.fail_count == {} and pol.failed == {} and pol._alt == {}
    assert pol.extra_summary()["kt_entry_skipped"] == 1
    for _ in range(40):                                             # 이후 교대도 없다
        _tick(f)
    assert _modes(f) == "D" and pol.alt_phases == 0


def test_kt_failure_settled_during_r_phase_enters_failed():
    f = _mk(KT, 3, sense={0: A_CELLS})
    pol = f.policy
    for t in (0, 20, 40):
        _to(f, t)
        _fail(f, (0, 1))
    _tick(f)
    assert _modes(f) == "R" and 0 in pol._alt
    events, counted = pol.fail_events, pol.counted_failures
    extra = [(x, 9) for x in range(1, 6)]
    _to(f, 45)
    f.sense(0, extra)                                               # R 위상 중에 새로 센 칸을 실은 진행 중 D 메시지가 정산된다
    pol._on_direct_outcome(f, (0, 2), "exhausted", list(range(len(A_CELLS), len(A_CELLS) + len(extra))), f.now)
    assert pol.failed[(0, 2)] == _keys(extra) and pol.failed[(0, 1)] == _keys(A_CELLS)
    assert _undeliv(pol) == len(A_CELLS) + len(extra)
    assert pol.fail_events == events + 1 and pol.counted_failures == counted     # 교대 중에는 진입 계수를 세지 않는다
    assert pol.fail_count == {}
    _tick(f)
    assert _modes(f) == "R"
    pol.has.setdefault((0, 1), set()).update(_keys(A_CELLS))
    _tick(f)
    assert _modes(f) == "R" and pol.stops == 0                       # 새 칸이 아직 미결이라 교대가 이어진다
    pol.has.setdefault((0, 2), set()).update(_keys(extra))
    _tick(f)
    assert _modes(f) == "D" and pol.stops == 1 and pol.failed == {}


def test_kt_no_alternation_without_failure():
    kt, kt_modes = _episode(make_policy(KT, 3))
    h37, _ = _episode(make_policy(HYBRID_SHARE, 3, mode_lock="direct"))
    assert set(kt_modes) == {"DDD"} and kt.policy.fail_events == 0 and kt.policy.alt_phases == 0
    assert len(kt.maps_sent()) >= 4 and _signature(kt) == _signature(h37)
    assert kt.policy.failed == {} and kt.policy.extra_summary()["kt_stops"] == 0


def test_kt_alternates_every_phase_s_while_undelivered():
    f, _hole = _kt_real()
    pol = f.policy
    rows = _walk(f, 200)
    flips = _flips(rows, "D")
    t_e = flips[0][0]
    assert flips[0][1] == "R" and t_e > 5
    assert [(t, m) for t, m in flips] == [(t_e + 30 * k, "R" if k % 2 == 0 else "D") for k in range(len(flips))]
    assert len(flips) >= 6 and pol.stops == 0 and pol._alt[0]["t_e"] == t_e
    assert pol.alt_phases == len(flips) and pol.r_entries == 1
    assert pol.extra_summary()["kt_alt_phases"] == pol.alt_phases
    # 직접 사건으로도 같다: 링크가 없는 장면, 사건 둘로 진입, 위상 10 s
    g = _mk(KT, 3, sense={0: A_CELLS}, retry_s=5.0, fail_limit=2, phase_s=10.0)
    _fail(g, (0, 1))
    _to(g, 5)
    _fail(g, (0, 1))
    _tick(g)
    t0 = g.now
    for t, m in _walk(g, t0 + 70):
        k = int((t - t0) // 10)
        assert m == ("R" if k % 2 == 0 else "D")
    assert g.policy.alt_phases == 8 and g.policy.alt_phases_out_comp == 8


def test_kt_stops_alternating_once_delivered():
    f, hole = _kt_real()
    pol = f.policy
    rows = _walk(f, 20)
    assert rows[-1][1] == "R" and pol._alt                            # 첫 R 위상 안
    hole.on = False                                                  # 링크가 되살아나 R 위상의 전달이 확인된다
    seen = []
    for _ in range(8):
        _tick(f)
        seen.append((f.now, _modes(f), _undeliv(pol)))
    ack = [t for t, m, u in seen if u == 0][0]                       # 확인이 장부에 오른 마이크로스텝(정산)
    assert [m for t, m, u in seen if t == ack] == ["R"]               # 그 마이크로스텝의 모드는 R(C9의 지연)
    assert [m for t, m, u in seen if t == ack + 1.0] == ["D"]         # 다음 enqueue에서 D
    assert pol.stops == 1 and pol._alt == {} and pol.fail_count == {} and pol.failed == {} and pol.alt_phases == 1
    after = _walk(f, 200)
    assert all(m == "D" for t, m in after) and pol.alt_phases == 1


def test_kt_summary_has_clears_undelivered():
    # 로봇 0이 1에게 보내는 지도 메시지는 막혀 있다. 로봇 1이 그 칸이 든 블록을 모두 알게 되면(자기 센싱 기록 없이: 지도 메시지가
    # 오지 않는다) 보낸 블록 요약만이 로봇 0의 has를 채운다
    f, _hole = _kt_real(sync_period=1.0)
    pol = f.policy
    _to(f, 78)
    assert _modes(f) == "R" and pol.alt_phases == 3 and _undeliv(pol) == len(A_CELLS) and not pol.has_sync.get((0, 1))
    f.beliefs[1, 0:16, 0:32] = 1                                     # 칸 (1..19, 3)이 든 16 x 16 블록 두 개를 모두 안다
    sync_before = pol.sync_messages
    for _ in range(12):
        _tick(f)
    assert pol.sync_messages > sync_before and pol.has_sync[(0, 1)] >= _keys(A_CELLS)   # 요약 경로로 채워졌다
    assert pol.stops == 1 and pol._alt == {} and _modes(f) == "D" and pol.failed == {}
    assert all(m == "D" for t, m in _walk(f, 200)) and pol.alt_phases == 3


def test_kt_r_ack_and_received_map_clear_undelivered():
    # (a) R 위상 중 막힌 링크가 열려 R 모드 지도 메시지의 ACK가 has를 채운다
    f, hole = _kt_real()
    _to(f, 20)
    assert _modes(f) == "R" and not f.policy.has.get((0, 1))
    hole.on = False
    _to(f, 28)
    assert f.policy.stops == 1 and f.policy._alt == {} and _modes(f) == "D" and _keys(A_CELLS) <= f.policy.has[(0, 1)]
    # (b) R 위상 중 로봇 1이 같은 칸을 센서로 얻어 보낸 지도 메시지(받은 지도)가 has를 채운다. 0 -> 1 방향만 막혀 있다
    g, _hole = _kt_real()
    _to(g, 20)
    assert _modes(g) == "R" and not g.policy.has.get((0, 1))
    g.sense(1, A_CELLS)
    _to(g, 28)
    maps_10 = [m for m, _kw in g.maps_sent() if (m.origin, m.receiver) == (1, 0)]
    assert maps_10 and g.policy.stops == 1 and g.policy._alt == {} and _modes(g) == "D"
    assert _keys(A_CELLS) <= g.policy.has[(0, 1)]


def test_kt_failed_cells_to_partitioned_member_keep_alternation():
    f, hole = _kt_real(n=3, links=[(0, 1)])                          # 로봇 2는 한 번도 같은 성분이 아니다
    pol = f.policy
    rows = _walk(f, 20)
    assert rows[-1][1] == "R" and pol.alt_phases == 1 and pol.alt_phases_out_comp == 0   # 진입 위상은 같은 성분의 칸
    assert set(pol.failed) == {(0, 1)}
    f.links([])                                                      # 1이 성분 밖이 된다
    _walk(f, 200)
    assert set(pol.failed) == {(0, 1)} and (0, 2) not in pol.failed and pol._alt and pol.stops == 0
    assert pol.alt_phases >= 5 and pol.alt_phases_out_comp == pol.alt_phases - 1
    assert pol.extra_summary()["kt_alt_phases_out_comp"] == pol.alt_phases_out_comp
    assert pol.max_undelivered == len(A_CELLS)


def test_kt_incapable_receiver_excluded_from_undelivered():
    f = _mk(KT, 3, sense={0: A_CELLS}, retry_s=5.0, fail_limit=2, phase_s=20.0)
    pol = f.policy
    extra = [(x, 9) for x in range(1, 6)]
    _fail(f, (0, 1))                                                 # 1 앞으로 A 칸 전체
    f.sense(0, extra)
    pol._on_direct_outcome(f, (0, 2), "exhausted", list(range(len(A_CELLS), len(A_CELLS) + len(extra))), f.now)   # 2 앞으로 extra
    _to(f, 5)
    _fail(f, (0, 1))                                                 # 1 앞으로 칸 전체(A + extra), 두 번째 센 실패
    _tick(f)
    assert _modes(f) == "R" and _undeliv(pol) == len(A_CELLS) + len(extra)
    f.status[1] = SHUT                                               # 수신 능력을 잃은 구성원의 칸은 센 칸에서 빠진다
    _to(f, 30)
    comp = _comp(f.wire_state.adjacency).component_id
    assert pol._undelivered(f, comp, 0)[0] == len(extra) and pol.stops == 0 and pol._alt   # 2 앞의 칸만으로 교대가 이어진다
    f.status[2] = SHUT
    _tick(f)
    assert pol.stops == 1 and pol._alt == {} and _modes(f) == "D" and pol.failed == {}
    assert pol.max_undelivered == len(A_CELLS) + len(extra)


def test_kt_ignores_load():
    seq = {}
    for label, rho in (("high", 9.9), ("low", 0.0), ("mid", 0.2)):
        f = _mk(KT, 3, sense={0: A_CELLS}, retry_s=5.0, fail_limit=2, phase_s=10.0)
        f.policy.rho_hat = lambda env, cs, i, rho=rho: (rho, {"n_dom": 1})
        rows = []
        for t in range(60):
            if t in (0, 5):
                _fail(f, (0, 1))
            _tick(f)
            rows.append("".join(f.policy.mode))
        seq[label] = rows
    assert seq["high"] == seq["low"] == seq["mid"] and "RDD" in seq["high"] and "DDD" in seq["high"]
    assert f.policy.alt_phases >= 5


def test_kt_time_in_seconds():
    entered, ended = {}, {}
    for dt in (1.0, 0.5):
        f = _mk(KT, 3, sense={0: A_CELLS}, retry_s=5.0, fail_limit=2, phase_s=10.0)
        f.micro_step_s = dt
        pol = f.policy
        for t in (0.0, 5.0):
            _to(f, t, dt)
            _fail(f, (0, 1))
        settled = f.now
        _tick(f, dt)
        t_e = f.now
        assert _modes(f) == "R" and t_e == settled + dt and pol._alt[0]["t_e"] == t_e    # 진입은 정산 한 마이크로스텝 뒤
        rows = _walk(f, t_e + 25.0, dt=dt)
        assert _flips(rows, "R") == [(t_e + 10.0, "D"), (t_e + 20.0, "R")]               # 경계가 t_e + k phase_s
        assert _modes(f) == "R"                                      # R 위상(t_e + 20 ~ t_e + 30) 안에서 전달이 확인된다
        pol.has.setdefault((0, 1), set()).update(_keys(A_CELLS))
        fill = f.now
        _tick(f, dt)
        assert _modes(f) == "D" and f.now == fill + dt and pol.stops == 1          # 끝냄은 한 마이크로스텝(dt초) 뒤
        entered[dt], ended[dt] = t_e, f.now
    assert entered[1.0] - entered[0.5] == 0.5                        # 진입 시각은 마이크로스텝 길이만큼만 다르다
    assert all(ended[dt] - entered[dt] == 25.0 + dt for dt in (1.0, 0.5))


def test_kt_pair_counter_chain_expiry():
    f = _mk(KT, 3, sense={0: A_CELLS})
    pol = f.policy
    _fail(f, (0, 1))
    _to(f, 20)
    _fail(f, (0, 1))
    _to(f, 60)
    assert pol.fail_count[(0, 1)] == 2 and pol.chain_expiries == 0
    _tick(f)                                                         # t = 61: 경과 41 s > 40 s
    assert pol.fail_count == {} and pol.last_fail_t == {} and pol.chain_expiries == 1
    assert pol.failed[(0, 1)] == _keys(A_CELLS) and _undeliv(pol) == len(A_CELLS)    # 만료와 상관없이 칸은 미결에 남는다
    _fail(f, (0, 1))
    assert pol.fail_count[(0, 1)] == 1
    for _ in range(30):
        _tick(f)
    assert _modes(f) == "D" and pol.r_entries == 0
    # 구성원이 성분 밖(링크 없음)이어도 계수가 남고, 이탈로 정산되는 실패가 사슬을 이어 진입한다
    g = _mk(KT, 3, sense={0: A_CELLS})
    _fail(g, (0, 1))
    _to(g, 20)
    _fail(g, (0, 1))
    _to(g, 35)
    assert g.policy.fail_count == {(0, 1): 2} and g.policy.chain_expiries == 0
    _to(g, 40)
    _fail(g, (0, 1))
    _tick(g)
    assert _modes(g) == "R" and g.policy.r_entries == 1
    # scope = robot에서는 만료가 없다
    r = _mk(KT, 3, sense={0: A_CELLS}, scope="robot")
    _fail(r, (0, 1))
    _to(r, 20)
    _fail(r, (0, 1))
    _to(r, 200)
    assert r.policy.fail_count == {0: 2} and r.policy.chain_expiries == 0 and _modes(r) == "D"
    _fail(r, (0, 1))
    _tick(r)
    assert _modes(r) == "R"


def test_kt_other_member_success_does_not_clear_pair_failures():
    f = _mk(KT, 3, sense={0: A_CELLS})
    pol = f.policy
    _fail(f, (0, 1))
    _to(f, 20)
    _fail(f, (0, 1))
    _to(f, 25)
    for _ in range(3):
        _done(f, (0, 2))
    assert pol.fail_count[(0, 1)] == 2 and pol.nonzero_clears == 0
    _to(f, 40)
    _fail(f, (0, 1))
    _tick(f)
    assert _modes(f) == "R" and pol.r_entries == 1


def test_kt_scope_robot_any_done_resets():
    f = _mk(KT, 3, sense={0: A_CELLS}, scope="robot")
    pol = f.policy
    _fail(f, (0, 1))
    _to(f, 20)
    _fail(f, (0, 1))
    _to(f, 25)
    _done(f, (0, 2))                                                 # 다른 구성원의 done도 로봇 계수를 지운다
    assert pol.fail_count == {} and pol.nonzero_clears == 1
    _to(f, 40)
    _fail(f, (0, 1))
    _tick(f)
    assert _modes(f) == "D" and pol.fail_count == {0: 1} and pol.r_entries == 0
    assert pol.failed[(0, 1)] == _keys(A_CELLS)                      # 칸 기록은 계수와 별개다


def test_kt_options_guard():
    for key, value in {"theta_hi": 0.3, "theta_lo": 0.1, "dwell_s": 10.0, "mode_lock": "direct", "mod_loss": "on",
                       "mod_reach": "on", "mod_budget": "on", "anchor": 0}.items():
        with pytest.raises(ValueError):
            make_policy(KT, 3, **{key: value})
        with pytest.raises(ValueError):
            validate_options(KT, {key: value})
    for scope in ("pair", "robot"):
        assert make_policy(KT, 3, scope=scope).scope == scope
    with pytest.raises(ValueError):
        make_policy(KT, 3, scope="all")
    pol = make_policy(KT, 3, retry_s=10.0, phase_s=30.0, fail_limit=2, scope="robot")
    assert (pol.retry_s, pol.phase_s, pol.fail_limit, pol.scope) == (10.0, 30.0, 2, "robot")
    assert set(pol.extra_summary()) >= {"kt_fail_events", "kt_counted_failures", "kt_r_entries", "kt_nonzero_clears",
                                         "kt_alt_phases", "kt_alt_phases_out_comp", "kt_stops", "kt_max_undelivered",
                                         "kt_chain_expiries", "kt_entry_skipped"}
