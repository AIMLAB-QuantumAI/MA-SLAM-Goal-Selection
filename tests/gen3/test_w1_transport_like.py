"""Gen.3.6 산업형 전송 기준선(tcp_like, dds_reliable_like) 시험과 기존 규약 불변 시험."""
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from sim2d.comm import Message, MessageKind, encode_message
from sim2d_gen3.experiment import levels
from sim2d_gen3.link_model import LinkState
from sim2d_gen3.link_profiles import get_profile
from sim2d_gen3.transport import (ProtocolConfig, RealisticTransport, TcpConnection, protocol_record)

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).parent / "fixtures" / "w1_classic_rows.json"


def msg(seq=0, receiver=1, sender=0, payload=None):
    return Message(MessageKind.MAP_DELTA, sender, sender, receiver, seq, 0.,
                   [[1, 2, -1]] if payload is None else payload)


def state(n=2, rate=1e6, per=0., edges=None):
    rates = np.full((n, n), rate)
    np.fill_diagonal(rates, 0)
    if edges is not None:
        rates[:] = 0
        for u, v, r in edges:
            rates[u, v] = rates[v, u] = r
    return LinkState(0., np.ones((n, n)), np.zeros((n, n), int), np.zeros((n, n)), rates,
                     np.full((n, n), per), rates > 0)


def make(name, n=2, per=0., rate=1e6, edges=None, **kw):
    p = replace(get_profile('wifi5_office'), max_link_retries=0, mac_efficiency=1., cs_range_m=0.,
                per_ref_bytes=len(encode_message(msg())))
    t = RealisticTransport(n, ProtocolConfig(name, **kw), p, 17)
    t.set_link_state(state(n, rate, per, edges))
    return t


# ------------------------------------------------------------------------------------------ 설정과 등록
def test_names_registered_and_validated():
    for name in ("tcp_like", "dds_reliable_like"):
        assert name in levels.PROTOCOL_NAMES
        ProtocolConfig(name)
    assert levels.get_condition("proto_tcp_like").profile == "wifi5_office"
    assert levels.get_condition("proto_dds_reliable_like").protocol == "dds_reliable_like"
    with pytest.raises(ValueError):
        ProtocolConfig("tcp_liek")
    with pytest.raises(ValueError):
        ProtocolConfig("tcp_like", tcp_min_rto_s=5., tcp_max_rto_s=1.)
    with pytest.raises(ValueError):
        ProtocolConfig("dds_reliable_like", history_depth=0)
    levels.verify_levels(deep=True)


def test_legacy_overrides_for_new_protocols():
    assert levels.protocol_overrides("rate1e4") == {"ack_timeout_s": 10.0}
    assert levels.protocol_overrides("rate1e4", "tcp_like") == {"tcp_initial_rto_s": 10.0}
    assert levels.protocol_overrides("rate1e4", "dds_reliable_like") == {"heartbeat_s": 10.0}
    assert levels.protocol_overrides("wifi5_office", "tcp_like") == {}
    assert levels.protocol_config(levels.get_condition("legacy_rate100")).ack_timeout_s == 10.0
    cond = levels.LinkCondition("x", "rate1e4", "tcp_like")
    assert levels.protocol_config(cond).tcp_initial_rto_s == 10.0


def test_harness_make_protocol_accepts_new_names():
    sys.path.insert(0, str(ROOT / "scripts" / "gen3"))
    import eval_suite as es
    args = es.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0",
                                        "--protocol", "tcp_like,dds_reliable_like"])
    assert tuple(args.protocol.split(",")) == ("tcp_like", "dds_reliable_like")
    assert es.make_protocol(args, "tcp_like", "rate1e4").tcp_initial_rto_s == 10.0
    assert es.make_protocol(args, "dds_reliable_like", "rate1e4").heartbeat_s == 10.0
    assert es.make_protocol(args, "dds_reliable_like").heartbeat_s == 1.0
    assert es.make_protocol(args, "e2e_message_arq", "rate1e4").ack_timeout_s == 10.0


def test_classic_record_omits_new_fields():
    rec = protocol_record(ProtocolConfig("e2e_message_arq"))
    assert set(rec) == {"name", "mtu", "ack_timeout_s", "max_retries", "queue_capacity_bytes", "routing", "encoding"}
    assert "heartbeat_s" in protocol_record(ProtocolConfig("dds_reliable_like"))


# ------------------------------------------------------------------------------------------ tcp_like 순수 상태 기계
def test_rto_converges_for_constant_rtt():
    c = TcpConnection(ProtocolConfig("tcp_like", tcp_clock_granularity_s=0.1))
    assert c.rto == 1.0
    for _ in range(60):
        c.rtt_sample(3.0)
    assert c.srtt == pytest.approx(3.0)
    assert c.rttvar == pytest.approx(0., abs=1e-6)
    assert c.rto == pytest.approx(3.0 + 0.1, abs=1e-5)
    c2 = TcpConnection(ProtocolConfig("tcp_like"))
    c2.rtt_sample(0.01)                       # 최소 1초로 끌어올린다
    assert c2.rto == 1.0
    c3 = TcpConnection(ProtocolConfig("tcp_like"))
    c3.rtt_sample(2.0)                        # 첫 표본: SRTT = R, RTTVAR = R/2, RTO = R + 4 R/2 = 3R
    assert (c3.srtt, c3.rttvar, c3.rto) == (2.0, 1.0, 6.0)


def test_rto_doubles_on_each_timeout_and_stops_at_maximum():
    c = TcpConnection(ProtocolConfig("tcp_like", tcp_initial_rto_s=1.0))
    seen, t = [], 0.
    for _ in range(9):
        t += 100.                              # 매번 새 손실 창(타이머 시작이 직전 손실 뒤)
        assert c.on_timeout(now=t, timer_start=t-1.)
        seen.append(c.rto)
    assert seen == [2., 4., 8., 16., 32., 60., 60., 60., 60.]
    assert not c.on_timeout(now=t+1, timer_start=t-0.5)      # 같은 손실 창은 다시 세지 않는다
    assert c.rto == 60.
    c.rtt_sample(1.0)                          # 새 표본이 오면 배수 후퇴가 풀린다
    assert c.rto < 60.


def test_cwnd_slow_start_exponential_then_linear_then_collapse():
    c = TcpConnection(ProtocolConfig("tcp_like", tcp_mss_bytes=100, tcp_initial_cwnd_mss=2))
    mss = 100
    c.ssthresh = 16*mss
    seen = [c.cwnd/mss]
    for _ in range(3):                         # 한 왕복 시간 = 창 안의 모든 조각의 확인
        for _ in range(int(c.cwnd/mss)):
            c.on_acked(mss)
        seen.append(c.cwnd/mss)
    assert seen == [2, 4, 8, 16]               # 슬로 스타트: 왕복 시간마다 2배
    linear = []
    for _ in range(3):                         # 혼잡 회피: 왕복 시간마다 약 1 MSS
        before = c.cwnd
        for _ in range(int(c.cwnd/mss)):
            c.on_acked(mss)
        linear.append((c.cwnd-before)/mss)
    assert all(0.9 < d <= 1.0 for d in linear)
    c.outstanding = int(c.cwnd)
    flight = c.outstanding
    assert c.on_timeout(now=10., timer_start=5.)
    assert c.cwnd == mss and c.ssthresh == max(flight/2, 2*mss)


# ------------------------------------------------------------------------------------------ tcp_like 전송 계층
def test_send_queue_holds_messages_beyond_cwnd_and_releases_in_order():
    t = make("tcp_like", tcp_mss_bytes=50, tcp_initial_cwnd_mss=1)
    for i in range(4):
        assert t.enqueue(msg(i))
    conn = t.tcp_connection(0, 1)
    assert len(conn.inflight) == 1 and len(conn.waiting) == 3      # 미결 0이면 하나는 허용, 나머지는 cwnd 초과
    assert t.metrics()['tcp_held_messages'] == 3
    t.advance(60.)
    got = t.apply_delivered()
    assert [m.seq for m in got] == [0, 1, 2, 3]
    m = t.metrics()
    assert not conn.waiting and conn.outstanding == 0 and not t._pending
    assert m['tcp_rtt_samples'] == 4 and m['retry_count'] == 0
    assert conn.cwnd > 50                                           # 확인이 오면 창이 자란다


def test_larger_window_admits_in_parallel_and_message_accounting_is_complete():
    t = make("tcp_like", tcp_mss_bytes=1460, tcp_initial_cwnd_mss=10)
    for i in range(5):
        t.enqueue(msg(i))
    assert len(t.tcp_connection(0, 1).waiting) == 0
    t.advance(30.)
    assert len(t.apply_delivered()) == 5
    m = t.metrics()
    assert m['app_bytes_dropped'] == 0 and m['app_bytes_in_flight'] == 0


def test_tcp_timeout_backs_off_and_cuts_window_on_dead_link():
    t = make("tcp_like", edges=[], tcp_initial_rto_s=1.0, tcp_give_up_s=None)    # 횟수 기준(max_retries=3)
    t.enqueue(msg(0))
    t.advance(60.)
    conn = t.tcp_connection(0, 1)
    m = t.metrics()
    assert m['drop_reasons']['retry_exhausted'] == 1
    assert conn.timeouts == 4 and conn.rto == 16.                    # 최초 1초 + 재시도 3회, 시간 초과마다 2배
    assert conn.cwnd == conn.mss and conn.outstanding == 0


def test_tcp_gives_up_by_elapsed_time_not_retry_count():
    t = make("tcp_like", edges=[], tcp_initial_rto_s=1.0, tcp_give_up_s=100.)
    t.enqueue(msg(0))
    t.advance(100.)
    assert t.metrics()['drop_reasons'].get('retry_exhausted', 0) == 0       # 3회를 넘겨도 100초 전에는 포기하지 않는다
    conn = t.tcp_connection(0, 1)
    assert conn.timeouts >= 6 and conn.rto == 60.
    t.advance(300.)
    assert t.metrics()['drop_reasons']['retry_exhausted'] == 1
    assert conn.outstanding == 0 and not t._pending


def test_dds_volatile_does_not_replay_on_join():
    t = make("dds_reliable_like", n=3, edges=[(0, 1, 1e6)], replay_depth=2, durability="volatile")
    for i in range(3):
        t.enqueue(replace(msg(i, receiver=1), payload=[[i, 2, -1]]))
    t.advance(1.)
    assert len(t.apply_delivered()) == 3
    t.set_link_state(state(3, edges=[(0, 1, 1e6), (0, 2, 1e6)]))
    t.advance(3.)
    assert not t.apply_delivered() and t.metrics()['dds_replays'] == 0
    with pytest.raises(ValueError):
        ProtocolConfig("dds_reliable_like", durability="durable")


# ------------------------------------------------------------------------------------------ dds_reliable_like
def lossy_then_clean(**kw):
    t = make("dds_reliable_like", per=1., **kw)
    t.enqueue(msg(0))
    t.advance(0.05)                            # 처음 전송은 손실된다
    assert not t.apply_delivered()
    t.set_link_state(state(per=0.))            # 이후 링크는 정상
    return t


def test_dds_recovers_lost_message_with_heartbeat_and_nack():
    t = lossy_then_clean()
    t.advance(1.1)                             # 하트비트(1.0초)는 갔지만 재전송 지연(0.2초)이 아직이다
    assert not t.apply_delivered()
    t.advance(2.0)
    got = t.apply_delivered()
    assert [m.seq for m in got] == [0]
    m = t.metrics()
    assert m['retry_count'] == 1 and m['dds_resends'] == 1
    assert m['dds_heartbeats'] >= 1 and m['dds_acknacks'] >= 1
    assert m['latency_mean_s'] >= 1.2                                # 하트비트 + 요청 응답 지연 뒤에 도착
    n = t.metrics()['dds_heartbeats']
    t.advance(30.)
    assert t.metrics()['dds_heartbeats'] == n                       # 모두 확인되면 하트비트를 멈춘다


def test_dds_does_not_retransmit_after_lifespan():
    t = lossy_then_clean(lifespan_s=1.1)
    t.advance(30.)
    assert not t.apply_delivered()
    m = t.metrics()
    assert m['dds_resends'] == 0 and m['dds_expired'] == 1 and m['retry_count'] == 0


def test_dds_history_is_keep_last():
    t = make("dds_reliable_like", per=1., history_depth=2)
    for i in range(5):
        t.enqueue(msg(i))
    t.advance(0.05)
    t.set_link_state(state(per=0.))
    t.advance(30.)
    assert sorted(m.seq for m in t.apply_delivered()) == [3, 4]      # 이력 깊이 2: 마지막 두 개만 복구된다
    assert t.metrics()['dds_evicted'] == 3


def test_dds_replays_recent_history_to_newly_joined_neighbour():
    t = make("dds_reliable_like", n=3, edges=[(0, 1, 1e6)], replay_depth=2)
    for i in range(3):
        t.enqueue(replace(msg(i, receiver=1), payload=[[i, 2, -1]]))
    t.advance(1.)
    assert len(t.apply_delivered()) == 3
    t.set_link_state(state(3, edges=[(0, 1, 1e6), (0, 2, 1e6)]))      # 노드 2가 합류
    t.advance(3.)
    got = t.apply_delivered()
    assert sorted((m.receiver, m.seq) for m in got) == [(2, 1), (2, 2)]    # 최근 2개를 새 이웃에게
    assert t.metrics()['dds_replays'] == 2


def test_dds_replays_unacknowledged_messages_when_link_recovers():
    t = make("dds_reliable_like", per=1., edges=[(0, 1, 1e6)])
    t.enqueue(msg(0))
    t.advance(0.05)
    t.set_link_state(state(edges=[]))                                  # 연결 끊김
    t.advance(0.2)
    t.set_link_state(state(per=0., edges=[(0, 1, 1e6)]))               # 회복: 하트비트 전에 이력을 다시 보낸다
    t.advance(0.5)
    assert [m.seq for m in t.apply_delivered()] == [0]
    assert t.metrics()['dds_replays'] == 1


# ------------------------------------------------------------------------------------------ 기본 동작 불변
def test_classic_protocols_do_not_touch_new_state():
    for name in ("e2e_message_arq", "fragment_selective_repeat", "hop_arq_only", "unreliable"):
        t = make(name)
        t.enqueue(msg(0))
        t.advance(5.)
        m = t.metrics()
        assert not any(k.startswith(("tcp_", "dds_")) for k in m)
        assert not t._tcp_conns and not t._dds_hist and not t._tcp_start


@pytest.mark.parametrize("cond,profile", [("legacy_rate100", "rate1e4"), ("nominal", "wifi5_office")])
def test_classic_episode_matches_recorded_rows_bitwise(cond, profile, tmp_path):
    """기준 행(메인 작업 트리 diag_d1d2_20261124, R1 x 첫 지도)과 같은 조건의 에피소드를 다시 돌려 비교한다."""
    expected = json.loads(FIXTURE.read_text(encoding="utf8"))["rows"][cond]
    out = tmp_path / "row.jsonl"
    cmd = [sys.executable, str(ROOT / "scripts" / "gen3" / "eval_suite.py"), "--split", "val_v2", "--policy",
           "r1_local_window", "--rules", "off", "--link-profile", profile, "--protocol", "e2e_message_arq",
           "--seeds", "0", "--max-maps", "1", "--out", str(out)]
    done = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                          env={**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert done.returncode == 0, done.stderr[-2000:]
    row = json.loads(out.read_text(encoding="utf8").splitlines()[0])
    row["protocol_config_sha256"] = row["conditions"]["protocol_config_sha256"]
    assert {k: row[k] for k in expected} == expected
