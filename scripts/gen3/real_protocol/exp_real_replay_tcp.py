"""TCP(윈도 커널 스택, 루프백) 개방 루프 재생. 손실 없는 조건에서만 의미가 있다.

링크는 ``lib_real_linkemu.TcpLinkEmulator``(바이트열 중계)이며 속도, 지연, 대기열 한도(역압)만 적용한다. 사용자 공간 프록시는
TCP 세그먼트를 개별로 폐기할 수 없으므로 ``loss30`` 조건과 프로필의 오류율(``nominal``의 0.2 %)은 적용하지 못한다.
메시지는 8바이트 응용 헤더(길이 4 + 번호 4)로 구분해 하나의 연결에 순서대로 쓴다. 헤더 8바이트는 오프셋에 포함된다
(``bytes_offered``는 헤더를 세지 않는다).
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import threading
import time
from collections import deque
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_real_linkemu as emu  # noqa: E402
from lib_real_metrics import DEFAULT_DRAIN_S, summarize  # noqa: E402
from lib_real_trace import load_trace  # noqa: E402

HEADER = struct.Struct("!II")


def replay_once(rows, params, time_scale, drain_s, cap_bytes=None):
    scaled = replace(params.scaled(time_scale), loss=0.0, per_ref=0.0, overhead_bytes=0)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    handle = emu.spawn_tcp(scaled, srv.getsockname())
    recv_wall, state = {}, {"done_bytes": 0}

    def server():
        conn, _ = srv.accept()
        buf = bytearray()
        need = None
        while True:
            try:
                data = conn.recv(1 << 16)
            except OSError:
                break
            if not data:
                break
            buf += data
            while True:
                if need is None:
                    if len(buf) < HEADER.size:
                        break
                    length, idx = HEADER.unpack_from(buf)
                    need = (HEADER.size + length, idx)
                if len(buf) < need[0]:
                    break
                recv_wall[need[1]] = time.perf_counter()
                state["done_bytes"] += need[0] - HEADER.size
                del buf[:need[0]]
                need = None

    th = threading.Thread(target=server, daemon=True)
    th.start()
    client = socket.create_connection(handle.addr)
    client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    queue, cv = deque(), threading.Condition()
    flags = {"feeding_done": False, "dropped": 0, "queued_bytes": 0}
    t_end_sim = max((r["t_s"] for r in rows), default=0.0) + drain_s
    t0 = time.perf_counter()
    lag = {"max": 0.0}

    def writer():
        while True:
            with cv:
                while not queue and not flags["feeding_done"]:
                    cv.wait(0.05)
                if not queue:
                    return
                idx = queue.popleft()
            size = rows[idx]["bytes"]
            try:
                client.sendall(HEADER.pack(size, idx) + bytes(size))
            except OSError:
                return

    def feeder():
        sent_bytes = 0
        for idx, r in enumerate(rows):
            due = t0 + r["t_s"] / time_scale
            wait = due - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            lag["max"] = max(lag["max"], (time.perf_counter() - due) * time_scale)
            if cap_bytes is not None and sent_bytes - state["done_bytes"] + r["bytes"] > cap_bytes:
                flags["dropped"] += 1
                continue
            sent_bytes += r["bytes"]
            with cv:
                queue.append(idx)
                cv.notify()
        flags["feeding_done"] = True
        with cv:
            cv.notify_all()

    emu._timer_resolution_1ms()
    wt, ft = threading.Thread(target=writer, daemon=True), threading.Thread(target=feeder, daemon=True)
    wt.start()
    ft.start()
    ft.join()
    remaining = t0 + t_end_sim / time_scale - time.perf_counter()
    if remaining > 0:
        time.sleep(remaining)
    t_stop = time.perf_counter()
    try:
        client.close()
    except OSError:
        pass
    stats = handle.finish()
    srv.close()
    delivered = {k: (w - t0) * time_scale for k, w in recv_wall.items()}
    wire = emu.started_bytes(stats.pop("tx_log"), t0 + t_end_sim / time_scale)   # 청크마다 TCP/IP 헤더 40바이트(추정)
    extra = {"time_scale": time_scale, "replay_max_lag_sim_s": lag["max"], "dropped_app_cap": flags["dropped"],
             "link_stats": stats, "wire_offered_bytes": stats["bytes_in"], "wire_bytes_is_estimate": True, "wall_s": t_stop - t0, "app_cap_bytes": cap_bytes}
    return summarize(rows, delivered, wire, t_end_sim, extra)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", required=True)
    ap.add_argument("--condition", required=True)
    ap.add_argument("--link-json", required=True)
    ap.add_argument("--seeds", default="0-4")
    ap.add_argument("--time-scale", type=float, default=5.0)
    ap.add_argument("--drain-s", type=float, default=DEFAULT_DRAIN_S)
    ap.add_argument("--cap-bytes", type=int, default=None)
    ap.add_argument("--src", type=int, default=None)
    ap.add_argument("--t-max", type=float, default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.condition == "loss30":
        raise SystemExit("TCP loopback emulation cannot drop packets: loss30 is not supported")
    header, rows = load_trace(a.trace, a.src)
    if a.t_max is not None:
        rows = [r for r in rows if r["t_s"] <= a.t_max]
    params = emu.LinkParams(**json.loads(Path(a.link_json).read_text(encoding="utf-8"))[a.condition]["params"])
    lo, _, hi = a.seeds.partition("-")
    results = []
    for seed in range(int(lo), int(hi or lo) + 1):
        r = replay_once(rows, params, a.time_scale, a.drain_s, a.cap_bytes)
        r.update(stack="tcp" if a.cap_bytes is None else "tcp_cap", condition=a.condition, seed=seed,
                 map_id=header["map_id"], src_filter=a.src)
        results.append(r)
        print(f"{r['stack']} {a.condition} seed {seed}: delivered {r['delivery_ratio']:.3f} lat_mean "
              f"{r['latency_mean_s']} p95 {r['latency_p95_s']} lag {r['replay_max_lag_sim_s']:.2f}s", flush=True)
    Path(a.out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
