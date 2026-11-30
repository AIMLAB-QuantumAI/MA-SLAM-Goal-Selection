"""링크 모사기의 정확도 측정: 설정한 속도, 지연, 손실, 대기열과 측정값의 차이를 JSON으로 남긴다(표준 라이브러리만 사용).

UDP 모사기에 실제 소켓으로 부하를 넣어 잰다. 윈도 타이머 해상도 때문에 지연은 수 ms, 처리량은 수 % 안팎의 오차가 남는다.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_real_linkemu as emu  # noqa: E402


def run_case(params, n, size, gap_s, settle_s):
    log, stop, addr = [], threading.Event(), []

    def sink():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        addr.append(s.getsockname())
        s.settimeout(0.05)
        while not stop.is_set():
            try:
                d, _ = s.recvfrom(65535)
            except socket.timeout:
                continue
            log.append((time.perf_counter(), len(d), int.from_bytes(d[:4], "big")))
        s.close()

    th = threading.Thread(target=sink, daemon=True)
    th.start()
    while not addr:
        time.sleep(0.005)
    link = emu.UdpLinkEmulator(params, addr[0]).start()
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    send_t = {}
    t0 = time.perf_counter()
    for i in range(n):
        send_t[i] = time.perf_counter()
        tx.sendto(i.to_bytes(4, "big") + bytes(size - 4), link.front_addr)
        if gap_s:
            end = time.perf_counter() + gap_s
            while time.perf_counter() < end:
                pass
    time.sleep(settle_s)
    stats = link.stats()["up"]
    link.stop()
    stop.set()
    th.join(timeout=2)
    return log, send_t, stats, t0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = {}
    # 처리량: 포화 부하
    out["throughput"] = []
    for rate in (1e5, 5e5, 2e6):
        p = emu.LinkParams(rate_bps=rate, overhead_bytes=28, queue_bytes=10**9)
        n, size = int(rate * 6 / 8 / 1028) + 1, 1000
        log, send_t, stats, t0 = run_case(p, n, size, 0.0, 6.5)
        span = max(t for t, _, _ in log) - min(t for t, _, _ in log)
        got = 8 * sum(b + 28 for _, b, _ in log[1:]) / span
        out["throughput"].append({"rate_bps": rate, "measured_bps": got, "rel_error": got / rate - 1,
                                  "packets": len(log)})
    # 지연: 가벼운 부하
    out["delay"] = []
    for delay in (0.02, 0.1, 0.5):
        p = emu.LinkParams(rate_bps=1e7, delay_s=delay, overhead_bytes=0, queue_bytes=10**9)
        log, send_t, stats, t0 = run_case(p, 50, 200, 0.02, delay + 0.5)
        lat = [t - send_t[i] for t, _, i in log]
        expect = 8 * 200 / 1e7 + delay
        out["delay"].append({"delay_s": delay, "mean_measured_s": sum(lat) / len(lat), "expected_s": expect,
                             "abs_error_s": sum(lat) / len(lat) - expect})
    # 손실
    out["loss"] = []
    for loss in (0.1, 0.3):
        p = emu.LinkParams(rate_bps=1e8, loss=loss, overhead_bytes=0, queue_bytes=10**9)
        log, send_t, stats, t0 = run_case(p, 6000, 100, 0.0002, 1.0)
        out["loss"].append({"loss": loss, "measured": 1 - len(log) / 6000, "sent": 6000})
    # 대기열: 순간 폭주
    p = emu.LinkParams(rate_bps=8e4, overhead_bytes=0, queue_bytes=5000)
    log, send_t, stats, t0 = run_case(p, 100, 500, 0.0, 6.0)
    out["queue"] = {"queue_bytes": 5000, "packet_bytes": 500, "burst": 100, "delivered": len(log),
                    "expected_delivered": 1 + 5000 // 500, "dropped_queue": stats["dropped_queue"]}
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
