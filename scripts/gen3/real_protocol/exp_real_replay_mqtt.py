"""MQTT(QoS 0, 1, 2) 개방 루프 재생: 순수 파이썬 브로커(amqtt)와 paho-mqtt 클라이언트, TCP 위에서.

토폴로지: 발행자 --(링크 모사기, TCP 바이트열 중계)--> 브로커 + 구독자(브로커와 같은 쪽, 루프백 직결).
TCP와 같은 한계가 있다: 패킷 손실은 모사하지 못하므로 ``loss30``과 프로필의 오류율은 적용하지 않는다.
메시지 번호는 페이로드 앞 4바이트이며 페이로드 길이는 궤적의 ``bytes``와 같다(MQTT 고정 헤더와 주제 이름은 별도 오버헤드).
paho의 QoS 1, 2 비행 중 한도는 기본값(20)이고 발행 큐는 무제한이다.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import socket
import struct
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_real_linkemu as emu  # noqa: E402
from lib_real_metrics import DEFAULT_DRAIN_S, summarize  # noqa: E402
from lib_real_trace import load_trace  # noqa: E402

import paho.mqtt.client as mqtt  # noqa: E402

TOPIC = "t"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class BrokerThread(threading.Thread):
    def __init__(self, port):
        super().__init__(daemon=True)
        self.port, self.ready, self.stop_ev = port, threading.Event(), None
        self.loop = None

    def run(self):
        from amqtt.broker import Broker
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        cfg = {"listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{self.port}"}},
               "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}}
        async def main():
            broker = Broker(cfg)
            await broker.start()
            self.ready.set()
            self.stop_ev = asyncio.Event()
            await self.stop_ev.wait()
            await broker.shutdown()
        self.loop.run_until_complete(main())

    def stop(self):
        if self.loop and self.stop_ev:
            self.loop.call_soon_threadsafe(self.stop_ev.set)


def new_client(cid):
    return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid, protocol=mqtt.MQTTv311)


def replay_once(rows, params, time_scale, drain_s, qos, cap_bytes=None):
    port = free_port()
    broker = BrokerThread(port)
    broker.start()
    if not broker.ready.wait(20):
        raise RuntimeError("broker did not start")
    scaled = replace(params.scaled(time_scale), loss=0.0, per_ref=0.0, overhead_bytes=0)
    handle = emu.spawn_tcp(scaled, ("127.0.0.1", port))
    recv_wall, state = {}, {"done_bytes": 0}
    sub = new_client("sub")
    got_sub = threading.Event()

    def on_connect_sub(c, u, f, rc, p):
        c.subscribe(TOPIC, qos)

    def on_subscribe(c, u, mid, rcs, p):
        got_sub.set()

    def on_message(c, u, msg):
        idx = struct.unpack("!I", msg.payload[:4])[0]
        if idx not in recv_wall:
            recv_wall[idx] = time.perf_counter()
            state["done_bytes"] += len(msg.payload)

    sub.on_connect, sub.on_subscribe, sub.on_message = on_connect_sub, on_subscribe, on_message
    sub.connect("127.0.0.1", port, keepalive=600)
    sub.loop_start()
    if not got_sub.wait(20):
        raise RuntimeError("subscriber did not subscribe")
    pub = new_client("pub")
    connected = threading.Event()
    pub.on_connect = lambda c, u, f, rc, p: connected.set()
    pub.max_queued_messages_set(0)
    pub.max_inflight_messages_set(20)
    pub.connect(*handle.addr, keepalive=600)
    pub.loop_start()
    if not connected.wait(30):
        raise RuntimeError("publisher did not connect through the link")
    t_end_sim = max((r["t_s"] for r in rows), default=0.0) + drain_s
    emu._timer_resolution_1ms()
    t0 = time.perf_counter()
    lag, dropped, sent_bytes = 0.0, 0, 0
    for idx, r in enumerate(rows):
        due = t0 + r["t_s"] / time_scale
        wait = due - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
        lag = max(lag, (time.perf_counter() - due) * time_scale)
        size = max(4, r["bytes"])
        if cap_bytes is not None and sent_bytes - state["done_bytes"] + size > cap_bytes:
            dropped += 1
            continue
        sent_bytes += size
        pub.publish(TOPIC, struct.pack("!I", idx) + bytes(size - 4), qos=qos)
    remaining = t0 + t_end_sim / time_scale - time.perf_counter()
    if remaining > 0:
        time.sleep(remaining)
    t_stop = time.perf_counter()
    for c in (pub, sub):
        try:
            c.loop_stop()
            c.disconnect()
        except Exception:
            pass
    stats = handle.finish()
    broker.stop()
    delivered = {k: (w - t0) * time_scale for k, w in recv_wall.items() if k < len(rows)}
    wire = emu.started_bytes(stats.pop("tx_log"), t0 + t_end_sim / time_scale)   # 청크마다 TCP/IP 헤더 40바이트(추정)
    extra = {"time_scale": time_scale, "replay_max_lag_sim_s": lag, "dropped_app_cap": dropped, "qos": qos,
             "link_stats": stats, "wire_offered_bytes": stats["bytes_in"], "wire_bytes_is_estimate": True, "wall_s": t_stop - t0, "app_cap_bytes": cap_bytes}
    return summarize(rows, delivered, wire, t_end_sim, extra)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", required=True)
    ap.add_argument("--condition", required=True)
    ap.add_argument("--link-json", required=True)
    ap.add_argument("--qos", type=int, default=1, choices=(0, 1, 2))
    ap.add_argument("--seeds", default="0-4")
    ap.add_argument("--time-scale", type=float, default=5.0)
    ap.add_argument("--drain-s", type=float, default=DEFAULT_DRAIN_S)
    ap.add_argument("--cap-bytes", type=int, default=None)
    ap.add_argument("--src", type=int, default=None)
    ap.add_argument("--t-max", type=float, default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.condition == "loss30":
        raise SystemExit("TCP-based stacks cannot drop packets in the user-space emulator: loss30 is not supported")
    header, rows = load_trace(a.trace, a.src)
    if a.t_max is not None:
        rows = [r for r in rows if r["t_s"] <= a.t_max]
    params = emu.LinkParams(**json.loads(Path(a.link_json).read_text(encoding="utf-8"))[a.condition]["params"])
    lo, _, hi = a.seeds.partition("-")
    results = []
    for seed in range(int(lo), int(hi or lo) + 1):
        r = replay_once(rows, params, a.time_scale, a.drain_s, a.qos, a.cap_bytes)
        r.update(stack=f"mqtt_qos{a.qos}", condition=a.condition, seed=seed, map_id=header["map_id"], src_filter=a.src)
        results.append(r)
        print(f"{r['stack']} {a.condition} seed {seed}: delivered {r['delivery_ratio']:.3f} lat_mean "
              f"{r['latency_mean_s']} p95 {r['latency_p95_s']} lag {r['replay_max_lag_sim_s']:.2f}s", flush=True)
    Path(a.out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
