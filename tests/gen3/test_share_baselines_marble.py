"""[Gen.3.7] MARBLE형 기준선 계약 시험(명세 6.6절 14개). 작은 대역 환경과 실제 전송 계층으로 결정적으로 돈다."""
from dataclasses import replace

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d_gen3.share_baselines import marble as mb
from sim2d_gen3.share_baselines.common import pack_meta, unpack_meta

from .baseline_fake import BaselineFake

POLICY = "marble_diff"


def _fake(n, **opts):
    return BaselineFake(n, policy=POLICY, **opts)


def _block(x0, y0, count, width=30):
    """count개 칸(x0, y0에서 시작하는 width 폭 직사각형 채우기)."""
    return [(x0 + k % width, y0 + k // width) for k in range(count)]


def _cells(m):
    return {(x, y) for x, y, _ in m}


def _controls(f, t, sender=None, receiver=None):
    return [(m, kw) for m, kw in f.controls_sent() if m.payload.get("b") == "mb" and m.payload.get("t") == t
            and (sender is None or m.sender == sender) and (receiver is None or m.receiver == receiver)]


def _requested(f, sender=None, receiver=None):
    """요청 메시지마다 (출처, 순번) 집합."""
    out = []
    for m, _kw in _controls(f, "rq", sender, receiver):
        out.append({(s, k) for s, rs in mb.decode_request(m.payload["z"]) for a, b in rs for k in range(a, b + 1)})
    return out


def _diff_sends(f, sender=None, receiver=None):
    return [(m, unpack_meta(kw.get("meta"))[1]) for m, kw in f.maps_sent()
            if (sender is None or m.sender == sender) and (receiver is None or m.receiver == receiver)]


def _store(f, i, s, seqs, base=40):
    for k in seqs:
        f.policy._store(i, s, k, [[base + k, base, 1]])


def _lossy(f, loss):
    """전송 계층의 프레임 손실을 크기와 무관한 고정값으로(링크는 그대로 열려 있다)."""
    prof = f.transport.profile
    f.transport.profile = replace(prof, fixed_frame_loss=float(loss),
                                  provenance={**prof.provenance, "legacy_per_ref": float(loss)})


def _until(f, cond, limit=400):
    """조건이 참이 될 때까지 1초씩 진행한다(``limit``초 안에 안 되면 실패, 무한 대기 없음)."""
    for _ in range(limit):
        if cond():
            return
        f.tick()
    raise AssertionError(f"condition not reached by t = {f.now}")


def test_marble_diff_seq_and_union():
    f = _fake(1, diff_s=3.0)
    A, B, C = _block(1, 1, 5), _block(1, 10, 4), _block(1, 20, 3)
    f.sense(0, A)
    f.open()                                    # t = 0: initial sensing is diff 1
    f.sense(0, B)
    f.tick(3)                                   # t = 3: diff 2 (t = 1, 2 are not multiples of T_d)
    f.tick(3)                                   # t = 6: nothing new, no diff and no sequence number
    f.sense(0, C)
    f.tick(1)                                   # t = 7: not a multiple
    assert sorted(f.policy.diffs[0][0]) == [1, 2]
    f.tick(2)                                   # t = 9: diff 3
    d = f.policy.diffs[0][0]
    assert sorted(d) == [1, 2, 3] and f.policy.own_seq[0] == 3
    assert [_cells(d[k]) for k in (1, 2, 3)] == [set(A), set(B), set(C)]
    assert set().union(*(_cells(v) for v in d.values())) == {(x, y) for x, y, _ in f._own_log[0]}
    assert f.policy.counts["diffs_created"] == 3


def test_marble_advert_ranges_distinguish_sets():
    zs = []
    for held in ({1, 3, 5}, {2, 4, 5}):
        f = _fake(3, scope="hop1")
        f.links([(0, 1)])
        _store(f, 0, 2, held)
        f.open()                                # 0 advertises source 2 to 1
        adv = _controls(f, "bc", 0, 1)
        assert len(adv) == 1
        zs.append(adv[0][0].payload["z"])
        (s, page, pages, rs), = mb.decode_advert(zs[-1])
        assert (s, page, pages) == (2, 0, 1) and {k for a, b in rs for k in range(a, b + 1)} == held
        f.tick()                                # 1 receives the advert and requests
        assert _requested(f, 1, 0) == [{(2, k) for k in held}]
    assert zs[0] != zs[1]                       # same maximum and count, different bytes


def test_marble_advert_rotates_all_ranges():
    f = _fake(3, scope="hop1", advert_s=1.0)
    f.links([(0, 1)])
    seqs = list(range(1, 40, 2))                # 20 disjoint single ranges -> 3 pages
    _store(f, 0, 2, seqs)
    f.open()
    f.tick()
    f.tick()
    adv = _controls(f, "bc", 0, 1)[:3]
    pages = [mb.decode_advert(m.payload["z"])[0] for m, _ in adv]
    assert [(p[1], p[2]) for p in pages] == [(0, 3), (1, 3), (2, 3)]
    covered = {r for p in pages for r in p[3]}
    assert covered == {(k, k) for k in seqs}
    assert all(len(p[3]) <= mb.PAGE_RANGES for p in pages)
    _store(f, 0, 2, [41, 43, 45, 47, 49])       # 25 ranges -> 4 pages: rotation restarts at page 0
    f.tick()
    last = mb.decode_advert(_controls(f, "bc", 0, 1)[-1][0].payload["z"])[0]
    assert (last[1], last[2]) == (0, 4)


@pytest.mark.parametrize("age, pages, expect", [(11.0, 1, False), (10.0, 1, True), (12.0, 2, True), (15.5, 2, False)])
def test_marble_advert_expiry(age, pages, expect):
    f = _fake(3, scope="hop1", advert_s=5.0)    # T_exp = (pages + 1) x 5
    f.links([(0, 1)])
    f.policy.adverts[1][(0, 2)] = {(1, 3): (-age, pages)}      # remembered from an advert received `age` s ago
    f.open()                                    # 0 holds nothing, so it sends no advert that would refresh it
    assert bool(_requested(f, 1, 0)) is expect
    if not expect:
        assert (0, 2) not in f.policy.adverts[1]


def test_marble_request_only_missing():
    f = _fake(3, scope="hop1")
    f.links([(0, 1)])
    _store(f, 0, 2, range(1, 6))
    _store(f, 1, 2, [3])                        # already held
    f.policy.req_out[1][(2, 4)] = [0, (9, 9, 9, 9, 9), 1e9]      # already outstanding
    f.open()
    f.tick()
    assert _requested(f, 1, 0) == [{(2, 1), (2, 2), (2, 5)}]
    f.tick()
    f.tick()
    assert len(_requested(f, 1, 0)) == 1        # adverts keep arriving, but nothing is asked twice


def test_marble_supplier_switch_after_expiry():
    f = _fake(4, scope="hop1", advert_s=100.0)
    f.links([(0, 1)])
    _store(f, 0, 3, [1])
    _store(f, 2, 3, [1])
    f.open()
    f.tick()                                    # t = 1: 1 asks 0 for (3, 1)
    p = f.policy
    t_req = f.now
    assert p.req_out[1][(3, 1)][0] == 0 and p.req_out[1][(3, 1)][2] == pytest.approx(t_req + p.t_wait(f, 1))
    del p.diffs[0][3][1]                        # 0 can no longer serve it: no response comes
    while f.now < 20:
        f.tick()
    f.links([(0, 1), (1, 2)])                   # new 1-hop edge: 2 advertises at once (newer advert)
    while f.now < t_req + p.t_wait(f, 1) - 1:
        f.tick()
        assert p.req_out[1][(3, 1)][0] == 0     # no switch before the deadline
    _until(f, lambda: p.counts["rerequest_deadline"] > 0)
    assert f.now - (t_req + p.t_wait(f, 1)) < 1.0 and p.counts["rerequests"] == 1
    entry = p.req_out[1][(3, 1)]                # re-requested at once from the newer advert's sender
    assert entry[0] == 2 and entry[2] == pytest.approx(f.now + p.t_wait(f, 1))
    for _ in range(5):
        f.tick()
    assert 1 in p.diffs[1].get(3, {})
    assert [m.sender for m, _ in _diff_sends(f, receiver=1)] == [2]


def test_marble_request_lost_and_response_delayed():
    f = _fake(3, scope="hop1")
    f.links([(0, 1)])
    _store(f, 0, 2, [1])
    f.open()                                    # the advert leaves on a clean link
    _lossy(f, 1.0)                              # then the link stays up but every frame is lost
    f.tick()                                    # t = 1: the request is sent and lost
    p = f.policy
    deadline = p.req_out[1][(2, 1)][2]
    while p.counts["rerequest_exhausted"] == 0:
        f.tick()
        assert f.now < deadline                 # the exhausted request is re-issued before the deadline
    assert p.counts["rerequests"] == 1 and len(_requested(f, 1, 0)) == 2
    _lossy(f, 0.0)
    for _ in range(6):
        f.tick()
    assert 1 in p.diffs[1].get(2, {})

    g = _fake(3, scope="hop1", advert_s=1.0)    # a slow link: the response takes many seconds
    g.links([(0, 1)], rates=[2500.0])
    g.sense(0, _block(1, 1, 900))
    g.open()
    q = g.policy
    _until(g, lambda: _requested(g, 1, 0))
    deadline = q.req_out[1][(0, 1)][2]
    t_req = g.now
    while 1 not in q.diffs[1].get(0, {}):
        g.tick()
        assert g.now < deadline
    assert g.now - t_req > 3                    # delayed, adverts arrived meanwhile, yet one request only
    assert len(_requested(g, 1, 0)) == 1 and q.counts["rerequests"] == 0


def test_marble_progress_resets_deadline():
    f = _fake(4, scope="hop1", advert_s=100.0)
    f.links([(0, 1)], rates=[2000.0])
    p = f.policy
    for k in (1, 2, 3):
        p._store(0, 2, k, [[x, y, 1] for x, y in _block(1, 10 * k, 300)])
    f.open()
    f.tick()                                    # 1 asks 0 for (2, 1..3) in one request
    assert _requested(f, 1, 0) == [{(2, 1), (2, 2), (2, 3)}]
    d0 = p.req_out[1][(2, 2)][2]
    _until(f, lambda: 1 in p.diffs[1].get(2, {}))
    t1 = f.now                                  # first response from the same supplier
    assert 2 not in p.diffs[1][2] and 3 not in p.diffs[1][2]
    assert p.req_out[1][(2, 2)][2] == pytest.approx(t1 + p.t_wait(f, 2))
    assert p.req_out[1][(2, 3)][2] == pytest.approx(t1 + p.t_wait(f, 2))
    assert p.req_out[1][(2, 2)][2] != pytest.approx(d0)
    f.links([(0, 1), (1, 3)], rates=[2000.0, 1e5])
    p._send_map(f, 3, 1, [[5, 5, 1]], f.now, pack_meta("marble_diff", 2, 3))   # another supplier
    p._send_map(f, 3, 1, [[6, 6, 1]], f.now, pack_meta("marble_diff", 2, 1))   # a duplicate of a held seq
    before = p.req_out[1][(2, 2)][2]
    f.tick()
    assert 3 in p.diffs[1][2] and (2, 3) not in p.req_out[1] and 2 not in p.diffs[1][2]
    assert p.req_out[1][(2, 2)][2] == before    # other supplier and duplicate leave the deadline alone
    assert p.counts["duplicate_diffs"] == 1


def test_marble_slow_multihop_deadline():
    f = _fake(16, scope="component", advert_s=5.0)
    f.links([(0, 1), (1, 2), (2, 3), (3, 4), (4, 5)])     # A..F chain, no direct A-F link (rate 0)
    f.sense(5, _block(1, 1, 50))
    f.open()
    p = f.policy
    _until(f, lambda: _requested(f, 0, 5))
    t_req = f.now
    deadline = p.req_out[0][(5, 1)][2]
    bdiff = mb.diff_bound_bytes(10.0)                     # static bound, independent of the (64 x 64) fake map
    assert [mb.diff_bound_bytes(t) for t in (5.0, 10.0, 20.0)] == [20646, 41235, 82401]
    want = 2.0 * 4 + 15 * 8 * bdiff / 1e4 + 1.0          # T_retx_total + H x 8 x B_req / r_floor + 1, H = 15
    assert np.isfinite(deadline) and deadline == pytest.approx(t_req + want)
    while 1 not in p.diffs[0].get(5, {}):
        f.tick()
        assert f.now < deadline
    assert len(_requested(f, 0, 5)) == 1 and p.counts["rerequest_deadline"] == 0
    m, (s, k) = _diff_sends(f, sender=5, receiver=0)[0]
    assert (s, k) == (5, 1)
    assert [kw["direct"] for mm, kw in f.maps_sent() if mm.sender == 5 and mm.receiver == 0][0] is False


def test_marble_large_first_diff():
    f = _fake(2, scope="hop1", rate=1e4)
    f.links([(0, 1)])
    big = _block(0, 0, 1200, width=40)
    f.sense(0, big)
    f.open()                                    # diff 1 = 1,200 cells of initial sensing
    p = f.policy
    assert len(p.diffs[0][0][1]) == 1200
    _until(f, lambda: _requested(f, 1, 0))
    t_req, deadline = f.now, p.req_out[1][(0, 1)][2]
    while 1 not in p.diffs[1].get(0, {}):
        f.tick()
        assert f.now <= deadline
    m, _ = _diff_sends(f, sender=0, receiver=1)[0]
    size = f.transport._sizes[f.transport._key(m)]
    bound = mb.diff_bound_bytes(10.0)
    assert 1488 < size <= bound                 # fragmented, under the conservative bound
    assert _cells(f.policy.diffs[1][0][1]) == set(big) and f.known(1) >= set(big)
    assert f.now - t_req <= p.t_wait(f, 1)


def test_marble_out_of_order_and_relay_chain():
    f = _fake(3, scope="hop1", diff_s=2.0, advert_s=2.0)
    X, Y = _block(1, 1, 6), _block(1, 30, 4)
    f.sense(0, X)
    f.open()                                    # A: diff 1 = X
    f.sense(0, Y)
    f.tick(2)                                   # A: diff 2 = Y
    p = f.policy
    p._store(1, 0, 2, p.diffs[0][0][2])         # B already holds A's diff 2 only
    f.links([(1, 2)])                           # B - C
    for _ in range(6):
        f.tick()
    assert sorted(p.diffs[2].get(0, {})) == [2]                  # C got A's diff 2 first, through B's advert
    f.links([(0, 1), (1, 2)])                   # A - B - C
    for _ in range(12):
        f.tick()
    assert sorted(p.diffs[2][0]) == [1, 2]                       # then diff 1: stored although it came later
    assert _cells(p.diffs[2][0][1]) == set(X) and _cells(p.diffs[2][0][2]) == set(Y)
    to_c = _diff_sends(f, receiver=2)
    assert {m.sender for m, _ in to_c} == {1} and [sk for _, sk in to_c] == [(0, 2), (0, 1)]
    assert f.known(2) >= set(X) | set(Y)


def test_marble_scope_cost():
    out = {}
    for scope in ("hop1", "component"):
        f = _fake(3, scope=scope)
        f.links([(0, 1), (1, 2)])               # chain 0 - 1 - 2
        f.sense(0, _block(1, 1, 3))
        f.open()                                # only 0 holds a diff: its adverts are the only traffic
        adv = _controls(f, "bc", 0)
        sizes = [f.transport._sizes[f.transport._key(m)] for m, _ in adv]
        for t in range(1, 4):                   # deliver without calling the policy again
            f.transport.advance(float(t))
        out[scope] = (len(adv), sorted(m.receiver for m, _ in adv), sizes, f.policy.control_bytes,
                      f.transport.metrics()["bytes_attempted"], [kw["direct"] for _, kw in adv])
    h, c = out["hop1"], out["component"]
    assert h[:2] == (1, [1]) and c[:2] == (2, [1, 2])
    assert h[3] == h[2][0] and c[3] == sum(c[2]) == 2 * h[2][0]                  # one app copy per receiver
    assert h[5] == [True] and c[5] == [False, False]
    assert abs(c[4] - 3 * h[4]) <= 8            # radio: 1 hop for the near copy, 2 hops for the far one (+ ACKs)


def test_marble_meta_from_bytes():
    f = _fake(3, scope="hop1")
    f.links([(0, 1)])
    p = f.policy
    f._msg_seq = 500
    p._send_map(f, 0, 1, [[3, 3, 1], [4, 3, 1]], 0.0, pack_meta("marble_diff", 7, 42))
    m = f.maps_sent()[-1][0]
    assert (m.sender, m.seq) == (0, 501)
    f.tick()
    assert p.diffs[1] == {7: {42: [[3, 3, 1], [4, 3, 1]]}}       # origin and number from the meta tail only
    plain = _comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 900, f.now, [[9, 9, 1]])
    f.transport.enqueue(plain)                  # a map message without the tail is merged but not stored
    f.tick()
    assert p.counts["missing_meta"] == 1 and set(p.diffs[1]) == {7}


@pytest.mark.parametrize("push", [False, True])
def test_marble_push_sensitivity_only(push):
    f = _fake(2, scope="hop1", push=push)
    f.links([(0, 1)])
    f.sense(0, _block(1, 1, 5))
    f.open()
    first_maps = list(f.maps_sent())
    assert bool(first_maps) is push             # only S-PUSH sends a diff at creation
    for _ in range(4):
        f.tick()
    order = [(m.kind, m.sender, m.payload.get("t") if isinstance(m.payload, dict) else None) for m, _ in f.sent]
    if not push:
        first_req = order.index((_comm.MessageKind.PLAN, 1, "rq"))
        first_map = next(k for k, o in enumerate(order) if o[0] == _comm.MessageKind.MAP_DELTA)
        assert first_req < first_map and f.policy.counts["push_sends"] == 0
    else:
        assert f.policy.counts["push_sends"] == 1 and 1 in f.policy.diffs[1].get(0, {})
        assert _requested(f, 1, 0) == []       # nothing left to ask for


def _arm_identity(share_options, protocol, profile="rate1e4", profile_hash=None):
    from sim2d_gen3.share_baselines.arm import arm_identity
    from sim2d_gen3.transport import protocol_record
    return arm_identity(share=POLICY, share_options=share_options, protocol_record=protocol_record(protocol),
                        profile=profile, profile_hash=profile_hash)["identity"]


@pytest.mark.parametrize("scope", ["hop1", "component"])
def test_marble_arm_direct_matches_declaration(scope):
    """C9 팔 선언: 범위마다 direct로 보낸 송신 종류가 ``DIRECT_KINDS``와 같고(hop1 전부, component는 새 1홉 간선 광고만),
    전송의 direct 키가 정책의 direct 송신과 같으며, 선언(direct=True)으로 에피소드 뒤 대조를 통과한다. 부분 사용도 사용이라
    direct=False로 선언하면 대조가 잡아낸다."""
    from sim2d_gen3.share_baselines.arm import arm_traits, check_arm_runtime
    f = _fake(3, scope=scope, advert_s=2.0, diff_s=2.0)
    f.links([(0, 1), (1, 2)])
    f.sense(0, _block(1, 1, 6))
    f.open()
    for _ in range(6):
        f.tick()
    f.links([(0, 1), (1, 2), (0, 2)])           # t = 6 -> 7: a new 1-hop edge 0-2 off the advert period
    for _ in range(6):
        f.tick()
    p = f.policy
    direct = {k for k, (_r, d) in p.sends.items() if d}
    routed = {k for k, (r, _d) in p.sends.items() if r}
    if scope == "hop1":
        assert direct == {"advert", "advert_edge", "request", "response"} and routed == set()
    else:
        assert direct == {"advert_edge"} and routed == {"advert", "request", "response"}
    assert direct <= set(mb.MarblePolicy.DIRECT_KINDS[scope])
    t = f.transport
    sent_direct = {t._key(m) for m, kw in f.sent if kw.get("direct")}
    assert {k for k in t._direct if k[2] != int(_comm.MessageKind.ACK)} == sent_direct
    assert len(sent_direct) == sum(d for _r, d in p.sends.values()) == p.method_summary()["direct_sends"]
    assert 1 in p.diffs[2].get(0, {})            # the diff reached robot 2
    traits = arm_traits(POLICY, {"scope": scope}, "compact")
    assert traits == {"representation": "compact", "direct": True} == mb.MarblePolicy.arm_traits({"scope": scope})
    ident = _arm_identity({"scope": scope}, f.protocol)
    assert ident["direct"] is True and ident["share_options"] == {"scope": scope}
    check_arm_runtime(f, ident)                 # the declaration describes the run
    with pytest.raises(RuntimeError, match="direct=False"):
        check_arm_runtime(f, {**ident, "direct": False})


@pytest.mark.parametrize("scope", ["hop1", "component"])
def test_marble_real_env_runs(scope):
    """작은 실제 환경 몇 결정: 콜백 계약(C1), 장부, 요약 키, 에피소드 뒤 팔 대조(C9)."""
    from sim2d_gen3.baselines import FrontierBaseline
    from sim2d_gen3.env import Gen3Env
    from sim2d_gen3.link_profiles import profile_hash
    from sim2d_gen3.share_baselines.arm import check_arm_runtime
    from sim2d_gen3.transport import ProtocolConfig
    options = {"advert_s": 5.0, "diff_s": 5.0, "scope": scope}
    env = Gen3Env(num_agents=4, link_profile="wifi24_office", share_policy=POLICY,
                  share_options=options, obs_mode="local", local_window=15,
                  neighbor_obs="knn", knn_k=2, aux_obs=True, protocol=ProtocolConfig("e2e_message_arq", encoding="compact"))
    env.reset(seed=3)
    pol = FrontierBaseline("r0_nearest")
    w = env.action_width
    for _ in range(6):
        env.step([(int(v) % w, int(v) // w) for v in pol.act(env)])
    s = env.gen3_summary()
    share = s["share"]
    assert share["accept"]["rejected"] == 0
    for key in ("control_messages", "control_bytes", "diffs_created", "adverts", "requests", "rerequests",
                "stale_requests", "diffs_served", "peak_store_diffs", "peak_store_cells", "exchange_completion",
                "direct_sends", "routed_sends"):
        assert key in share, key
    assert share["diffs_created"] >= 4 and share["adverts"] > 0
    p = env._gen3_share
    used = {k for k, (_r, d) in p.sends.items() if d}
    assert used <= set(mb.MarblePolicy.DIRECT_KINDS[scope])
    if scope == "hop1":
        assert share["routed_sends"] == 0 and share["direct_sends"] > 0
    else:
        assert share["routed_sends"] > 0
    t = env._ensure_transport()
    assert len({k for k in t._direct if k[2] != int(_comm.MessageKind.ACK)}) == share["direct_sends"]
    ident = _arm_identity(options, env.protocol, "wifi24_office", profile_hash(env.link_profile))
    check_arm_runtime(env, ident)
    env.close()


def test_marble_control_sizes_match_table():
    """구현 인코더의 최대 광고·요청(16출처 x 8구간)이 20.2절 표(``tune_select.max_control_sizes``)와 같은 바이트다."""
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("tune_select", root / "scripts" / "gen3" / "tune_select.py")
    ts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ts)
    sizes = ts.max_control_sizes()
    rs = [(65535 - 2 * q - 1, 65535 - 2 * q) for q in range(mb.PAGE_RANGES)]
    adv = {"b": "mb", "t": "bc", "z": mb.encode_advert([(s, 254, 255, rs) for s in range(16)])}
    req = {"b": "mb", "t": "rq", "z": mb.encode_request([(s, rs) for s in range(16)])}

    def size(payload):
        m = _comm.Message(_comm.MessageKind.PLAN, 15, 15, 14, 2 ** 32 - 1, 0.0, payload)
        return len(_comm.encode_message(m))
    assert (size(adv), size(req)) == (sizes["marble_advert"], sizes["marble_request"]) == (839, 799)
    assert mb.decode_advert(adv["z"])[3] == (3, 254, 255, rs) and mb.decode_request(req["z"])[15] == (15, rs)
