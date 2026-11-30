"""사용자 공간 링크 모사기 시험: 설정한 속도, 지연, 손실, 대기열이 허용 오차 안에서 재현되는가."""
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "gen3" / "real_protocol"))
import lib_real_linkemu as emu  # noqa: E402


def P(**kw):
    base = dict(rate_bps=1e6, overhead_bytes=0, queue_bytes=10**9)
    base.update(kw)
    return emu.LinkParams(**base)


def test_shaper_serialization_time_is_exact():
    s = emu.Shaper(P(rate_bps=1e6, delay_s=0.05))
    due = [s.offer(0.0, 1000)[1] for _ in range(100)]
    assert due[0] == pytest.approx(0.008 + 0.05)
    assert due[-1] == pytest.approx(100 * 0.008 + 0.05)


def test_shaper_mac_efficiency_and_overhead_scale_airtime():
    s = emu.Shaper(P(rate_bps=1e6, mac_efficiency=0.5, overhead_bytes=28))
    assert s.offer(0.0, 972)[1] == pytest.approx(8 * 1000 / 5e5)


def test_shaper_idle_link_does_not_accumulate_credit():
    s = emu.Shaper(P(rate_bps=1e6))
    s.offer(0.0, 1000)
    assert s.offer(10.0, 1000)[1] == pytest.approx(10.008)


def test_shaper_tail_drop_counts_waiting_bytes_only():
    s = emu.Shaper(P(rate_bps=1e3, queue_bytes=1000))
    verdicts = [s.offer(0.0, 100)[0] for _ in range(20)]
    assert verdicts.count("ok") == 1 + 10 and verdicts.count("queue") == 9
    assert s.stats["bytes_dropped_queue"] == 900


def test_shaper_queue_drains_with_time():
    s = emu.Shaper(P(rate_bps=8e3, queue_bytes=200))     # 100 B = 0.1 s
    assert [s.offer(0.0, 100)[0] for _ in range(4)] == ["ok", "ok", "ok", "queue"]
    assert s.offer(0.25, 100)[0] == "ok"


@pytest.mark.parametrize("loss", [0.1, 0.3, 0.5])
def test_shaper_fixed_loss_rate_within_tolerance(loss):
    s = emu.Shaper(P(rate_bps=1e9, loss=loss, seed=3))
    n = 20000
    lost = sum(s.offer(i * 1e-3, 500)[0] == "loss" for i in range(n))
    assert abs(lost / n - loss) < 0.01


def test_shaper_length_scaled_loss_follows_reference_rule():
    s = emu.Shaper(P(rate_bps=1e9, per_ref=0.2, per_ref_bytes=1500, seed=5))
    n = 20000
    lost = sum(s.offer(i * 1e-3, 750)[0] == "loss" for i in range(n))
    expected = 1 - 0.8 ** 0.5
    assert abs(lost / n - expected) < 0.012


def test_time_scale_preserves_ratios():
    p = P(rate_bps=1e4, delay_s=0.2).scaled(10)
    assert p.rate_bps == 1e5 and p.delay_s == pytest.approx(0.02)


def _udp_sink(addr_holder, stop, log):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    addr_holder.append(sock.getsockname())
    sock.settimeout(0.05)
    while not stop.is_set():
        try:
            data, _ = sock.recvfrom(65535)
        except socket.timeout:
            continue
        log.append((time.perf_counter(), len(data)))
    sock.close()


def test_udp_emulator_end_to_end_rate_delay_and_loss():
    holder, stop, log = [], threading.Event(), []
    th = threading.Thread(target=_udp_sink, args=(holder, stop, log), daemon=True)
    th.start()
    while not holder:
        time.sleep(0.01)
    link = emu.UdpLinkEmulator(P(rate_bps=400e3, delay_s=0.1, loss=0.2, seed=1), holder[0]).start()
    try:
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        t0 = time.perf_counter()
        n, size = 400, 250                      # 0.8 Mbit 제안 부하 > 400 kbit/s(공기시간 2.0 s)
        for _ in range(n):
            tx.sendto(b"x" * size, link.front_addr)
            time.sleep(0.0005)
        time.sleep(2.6)
        stats = link.stats()["up"]
    finally:
        link.stop()
        stop.set()
        th.join(timeout=2)
    got = len(log)
    # 손실 0.2: 송신기를 지난 패킷 중 약 20 %가 사라진다. 대기열 폐기는 없으므로 전달 + 손실 = 입력.
    assert stats["packets_in"] == n and stats["dropped_queue"] == 0
    assert stats["packets_out"] == got
    assert abs(stats["dropped_loss"] / n - 0.2) < 0.07
    # 첫 패킷은 직렬화 시간 + 지연(0.1 s) 뒤 도착해야 한다(허용 오차 25 ms, 윈도 타이머 해상도).
    first = min(t for t, _ in log) - t0
    assert 0.1 + 8 * size / 400e3 - 0.01 < first < 0.1 + 8 * size / 400e3 + 0.05
    # 처리량: 전달된 패킷의 도착 구간에서 측정한 속도는 (1-손실) x 400 kbit/s 이하이고 그 80 % 이상이다.
    span = max(t for t, _ in log) - min(t for t, _ in log)
    rate = 8 * sum(b for _, b in log) / span
    assert 0.8 * 0.8 * 400e3 < rate < 1.05 * 400e3


def test_tcp_emulator_rate_and_delay():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    got = {}

    def server():
        c, _ = srv.accept()
        total, first = 0, None
        while True:
            d = c.recv(65536)
            if not d:
                break
            first = first or time.perf_counter()
            total += len(d)
            got["last"] = time.perf_counter()
        got.update(total=total, first=first)

    th = threading.Thread(target=server, daemon=True)
    th.start()
    link = emu.TcpLinkEmulator(P(rate_bps=800e3, delay_s=0.05, queue_bytes=20000), srv.getsockname()).start()
    try:
        c = socket.create_connection(link.front_addr)
        t0 = time.perf_counter()
        c.sendall(b"y" * 100000)                # 0.8 Mbit -> 약 1.0 s(헤더 40바이트/1460 포함)
        c.shutdown(socket.SHUT_WR)
        th.join(timeout=10)
    finally:
        link.stop()
        srv.close()
    assert got["total"] == 100000
    elapsed = got["last"] - t0
    expected = 8 * (100000 + 69 * 40) / 800e3 + 0.05
    assert abs(elapsed - expected) < 0.15
    assert got["first"] - t0 > 0.05


def test_started_bytes_counts_packets_whose_airtime_began_before_the_cut():
    s = emu.Shaper(P(rate_bps=8e3))                   # 100 B = 0.1 s
    for _ in range(10):
        s.offer(0.0, 100)                             # 시작 시각 0.0, 0.1, ..., 0.9
    assert emu.started_bytes({"up": s.log}, 0.35) == 400
    assert emu.started_bytes({"up": s.log}, 5.0) == 1000
    assert emu.started_bytes({"up": s.log, "down": s.log}, 0.05, overhead_per_item=40) == 280
