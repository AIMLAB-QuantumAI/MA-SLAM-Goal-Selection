"""DDS/RTPS(Eclipse Cyclone DDS) 개방 루프 재생. 신뢰(Reliable) QoS, 이력 전체 보존(KeepAll).

발행자와 구독자는 둘 다 이 호스트의 비루프백 주소에 묶이고(``ExternalNetworkAddress``는 루프백 인터페이스에서는 거부된다. 같은
호스트 안의 주소 사이 트래픽은 실제 네트워크로 나가지 않는다) 각자 ``ExternalNetworkAddress``로 다른 루프백 주소
(127.0.0.5, 127.0.0.4)를 광고한다. 상대는 그 광고 주소로 보내므로 RTPS 유니캐스트 패킷(발견 포함, 고정 포트)이 모사기
(``RoutedUdpLinkEmulator``)를 거친다. 멀티캐스트는 끈다. 모사기 한 방향은 하나의 대기열을 공유한다.
이 파일은 두 역할(``--role pub``이 제어, ``--role sub``은 자식 프로세스)로 쓰인다. 가상환경에서 실행한다.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_real_linkemu as emu  # noqa: E402
from lib_real_metrics import DEFAULT_DRAIN_S, summarize  # noqa: E402
from lib_real_trace import load_trace  # noqa: E402

DOMAIN = 0
def host_address():
    """이 호스트의 유일한 비루프백 IPv4 주소(UDP 연결 없이 라우팅 표만 조회, 패킷은 나가지 않는다)."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 9))      # UDP connect는 패킷을 보내지 않는다
        return s.getsockname()[0]
    finally:
        s.close()


PUB_IF = SUB_IF = host_address()
PUB_EXT, SUB_EXT = "127.0.0.5", "127.0.0.4"
# RTPS 기본 포트: 7400 + 250*도메인 + {10(메타), 11(사용자)} + 2*참가자번호
PORTS = {"pub": (7410, 7411), "sub": (7412, 7413)}


def config_xml(role):
    iface, ext, pi, peer = ((PUB_IF, PUB_EXT, 0, SUB_EXT) if role == "pub" else (SUB_IF, SUB_EXT, 1, PUB_EXT))
    return (f'<CycloneDDS><Domain id="any"><General><Interfaces><NetworkInterface address="{iface}"/></Interfaces>'
            f'<AllowMulticast>false</AllowMulticast><ExternalNetworkAddress>{ext}</ExternalNetworkAddress></General>'
            f'<Discovery><ParticipantIndex>{pi}</ParticipantIndex><Peers><Peer address="{peer}"/></Peers></Discovery>'
            f'</Domain></CycloneDDS>')


def routes():
    out = []
    for port in PORTS["sub"]:
        out.append(("up", (SUB_EXT, port), (SUB_IF, port)))
    for port in PORTS["pub"]:
        out.append(("down", (PUB_EXT, port), (PUB_IF, port)))
    return out


def _dds_types(blocking_s=1.0):
    from cyclonedds.domain import Domain, DomainParticipant
    from cyclonedds.topic import Topic
    from cyclonedds.pub import DataWriter
    from cyclonedds.sub import DataReader
    from cyclonedds.qos import Qos, Policy
    from cyclonedds.util import duration
    from lib_real_ddstypes import Msg
    qos = Qos(Policy.Reliability.Reliable(duration(seconds=blocking_s)), Policy.History.KeepAll)
    return Domain, DomainParticipant, Topic, DataWriter, DataReader, Msg, qos


def run_sub(args):
    Domain, DomainParticipant, Topic, DataWriter, DataReader, Msg, qos = _dds_types()
    dom = Domain(DOMAIN, config=config_xml("sub"))
    dp = DomainParticipant(DOMAIN)
    reader = DataReader(dp, Topic(dp, "T", Msg, qos=qos), qos=qos)
    Path(args.ready_file).write_text("ready")
    recv = {}
    stop_at = None
    while True:
        for s in reader.take(N=256):
            if s.idx not in recv:
                recv[s.idx] = time.perf_counter()
        if os.path.exists(args.stop_file):
            break
        time.sleep(0.001)
    Path(args.recv_file).write_text(json.dumps(recv))
    del dom


def replay_once(rows, params, time_scale, drain_s, cert_dir, cap_bytes=None):
    from cyclonedds.core import DDSException
    Domain, DomainParticipant, Topic, DataWriter, DataReader, Msg, qos = _dds_types(max(0.1, 1.0 / time_scale))
    scaled = replace(params.scaled(time_scale), loss=params.loss, per_ref=params.per_ref)
    handle = emu.spawn_routed_udp(scaled, routes())
    cert_dir.mkdir(parents=True, exist_ok=True)
    files = {k: str(cert_dir / f"dds_{os.getpid()}_{k}") for k in ("ready", "stop", "recv")}
    for f in files.values():
        if os.path.exists(f):
            os.remove(f)
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--role", "sub",
                              "--ready-file", files["ready"], "--stop-file", files["stop"],
                              "--recv-file", files["recv"]])
    try:
        while not os.path.exists(files["ready"]):
            if child.poll() is not None:
                raise RuntimeError("subscriber process exited")
            time.sleep(0.05)
        dom = Domain(DOMAIN, config=config_xml("pub"))
        dp = DomainParticipant(DOMAIN)
        writer = DataWriter(dp, Topic(dp, "T", Msg, qos=qos), qos=qos)
        deadline = time.time() + 60
        while not writer.get_matched_subscriptions():
            if time.time() > deadline:
                raise RuntimeError("writer did not match a reader through the link")
            time.sleep(0.05)
        queue, cv = deque(), threading.Condition()
        flags = {"done": False, "dropped": 0, "write_timeouts": 0}
        t_end_sim = max((r["t_s"] for r in rows), default=0.0) + drain_s
        emu._timer_resolution_1ms()
        t0 = time.perf_counter()
        lag = {"max": 0.0}
        written = {"bytes": 0}

        def writer_thread():
            while True:
                with cv:
                    while not queue and not flags["done"]:
                        cv.wait(0.05)
                    if not queue:
                        return
                    idx = queue.popleft()
                try:
                    writer.write(Msg(idx, list(bytes(rows[idx]["bytes"]))))
                except DDSException:           # max_blocking_time 안에 이력 캐시에 자리가 나지 않으면 표본이 거부된다
                    flags["write_timeouts"] += 1
                written["bytes"] += rows[idx]["bytes"]

        def feeder():
            sent = 0
            for idx, r in enumerate(rows):
                due = t0 + r["t_s"] / time_scale
                wait = due - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
                lag["max"] = max(lag["max"], (time.perf_counter() - due) * time_scale)
                if cap_bytes is not None and sent - written["bytes"] + r["bytes"] > cap_bytes:
                    flags["dropped"] += 1
                    continue
                sent += r["bytes"]
                with cv:
                    queue.append(idx)
                    cv.notify()
            flags["done"] = True
            with cv:
                cv.notify_all()

        wt, ft = threading.Thread(target=writer_thread, daemon=True), threading.Thread(target=feeder, daemon=True)
        wt.start()
        ft.start()
        ft.join()
        remaining = t0 + t_end_sim / time_scale - time.perf_counter()
        if remaining > 0:
            time.sleep(remaining)
        t_stop = time.perf_counter()
        Path(files["stop"]).write_text("stop")
        for _ in range(200):
            if os.path.exists(files["recv"]):
                break
            time.sleep(0.05)
        recv = {int(k): v for k, v in json.loads(Path(files["recv"]).read_text()).items()}
        del dom
    finally:
        stats = handle.finish()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
    delivered = {k: (w - t0) * time_scale for k, w in recv.items() if k < len(rows)}
    t_cut = t0 + t_end_sim / time_scale
    wire = emu.started_bytes(stats.pop("tx_log"), t_cut)
    extra = {"time_scale": time_scale, "replay_max_lag_sim_s": lag["max"], "dropped_app_cap": flags["dropped"], "write_timeouts": flags["write_timeouts"],
             "max_blocking_time_wall_s": max(0.1, 1.0 / time_scale),
             "link_stats": stats, "wire_offered_bytes": stats["up"]["bytes_in"] + stats["down"]["bytes_in"], "wall_s": t_stop - t0, "app_cap_bytes": cap_bytes}
    return summarize(rows, delivered, wire, t_end_sim, extra)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", default="pub", choices=("pub", "sub"))
    ap.add_argument("--trace")
    ap.add_argument("--condition")
    ap.add_argument("--link-json")
    ap.add_argument("--seeds", default="0-4")
    ap.add_argument("--time-scale", type=float, default=2.0)
    ap.add_argument("--drain-s", type=float, default=DEFAULT_DRAIN_S)
    ap.add_argument("--cap-bytes", type=int, default=None)
    ap.add_argument("--src", type=int, default=None)
    ap.add_argument("--t-max", type=float, default=None)
    ap.add_argument("--work-dir", default=str(Path(__file__).resolve().parent / ".." / ".." / ".." / ".tmp_dds"))
    ap.add_argument("--out")
    ap.add_argument("--ready-file")
    ap.add_argument("--stop-file")
    ap.add_argument("--recv-file")
    a = ap.parse_args(argv)
    if a.role == "sub":
        run_sub(a)
        return 0
    header, rows = load_trace(a.trace, a.src)
    if a.t_max is not None:
        rows = [r for r in rows if r["t_s"] <= a.t_max]
    params = emu.LinkParams(**json.loads(Path(a.link_json).read_text(encoding="utf-8"))[a.condition]["params"])
    lo, _, hi = a.seeds.partition("-")
    results = []
    for seed in range(int(lo), int(hi or lo) + 1):
        p = replace(params, seed=seed)
        r = replay_once(rows, p, a.time_scale, a.drain_s, Path(a.work_dir), a.cap_bytes)
        r.update(stack="dds_reliable", condition=a.condition, seed=seed, map_id=header["map_id"], src_filter=a.src)
        results.append(r)
        print(f"dds {a.condition} seed {seed}: delivered {r['delivery_ratio']:.3f} lat_mean {r['latency_mean_s']} "
              f"p95 {r['latency_p95_s']} lag {r['replay_max_lag_sim_s']:.2f}s", flush=True)
    Path(a.out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
