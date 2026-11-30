"""QUIC(aioquic) 개방 루프 재생: 궤적의 메시지를 시각에 맞춰 단방향 스트림 하나씩으로 보낸다.

링크는 ``lib_real_linkemu``의 UDP 모사기(별도 프로세스)이며 속도, 지연, 손실, 대기열은 시뮬레이터 프로필 값이다.
시간 압축 ``time_scale``: 재생 시계, 링크 속도, 전파 지연을 같은 배율로 줄이고 aioquic의 ``initial_rtt``도 같은 배율로
줄인다. aioquic의 나머지 내부 타이머(예: 1 ms 단위의 PTO 하한 granularity, ``max_ack_delay`` 25 ms)는 압축되지 않는다.
이 파일은 가상환경(aioquic, numpy)에서 실행되며 저장소의 시뮬레이터를 가져오지 않는다.

실행 예: python exp_real_replay_quic.py --trace T.jsonl --condition rate1e4 --seeds 0-4 --time-scale 10 --out R.json
조건의 링크 값은 ``--link-json``(``exp_real_make_links.py``가 시뮬레이터 쪽에서 만든 파일)에서 읽는다.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_real_linkemu as emu  # noqa: E402
from lib_real_metrics import DEFAULT_DRAIN_S, summarize  # noqa: E402

from aioquic.asyncio import QuicConnectionProtocol, connect, serve  # noqa: E402
from aioquic.quic.configuration import QuicConfiguration  # noqa: E402
from aioquic.quic.events import ConnectionTerminated, StreamDataReceived  # noqa: E402


def ensure_cert(directory: Path):
    cert, key = directory / "cert.pem", directory / "key.pem"
    if cert.exists() and key.exists():
        return cert, key
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    k = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
         .not_valid_after(now + datetime.timedelta(days=30)).sign(k, hashes.SHA256()))
    directory.mkdir(parents=True, exist_ok=True)
    cert.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    return cert, key


class Shared:
    def __init__(self):
        self.closed = []             # (역할, 오류 코드, 이유) 연결 종료 이벤트
        self.recv_wall = {}          # stream_id -> 수신 완료 벽시계(초)
        self.sizes = {}
        self.done_bytes = 0


class SinkProtocol(QuicConnectionProtocol):
    shared: Shared = None
    max_streams_uni: int = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.max_streams_uni is not None:           # 동시 단방향 스트림 한도(aioquic 기본 128)를 올린다
            self._quic._local_max_streams_uni.value = self.max_streams_uni

    def quic_event_received(self, event):
        if isinstance(event, ConnectionTerminated):
            self.shared.closed.append(("server", int(event.error_code), str(event.reason_phrase), time.perf_counter()))
        if isinstance(event, StreamDataReceived):
            sh = self.shared
            sh.sizes[event.stream_id] = sh.sizes.get(event.stream_id, 0) + len(event.data)
            if event.end_stream:
                sh.recv_wall[event.stream_id] = time.perf_counter()
                sh.done_bytes += sh.sizes[event.stream_id]


async def replay_once(rows, params, time_scale, seed, drain_s, cert_dir, cap_bytes=None, congestion="reno",
                      max_streams=None):
    shared = Shared()

    class Proto(SinkProtocol):
        pass
    Proto.shared = shared
    Proto.max_streams_uni = max_streams
    cert, key = ensure_cert(cert_dir)
    scfg = QuicConfiguration(is_client=False, alpn_protocols=["rp"], congestion_control_algorithm=congestion,
                             initial_rtt=0.1 / time_scale)
    scfg.load_cert_chain(str(cert), str(key))
    server = await serve("127.0.0.1", 0, configuration=scfg, create_protocol=Proto)
    server_addr = server._transport.get_extra_info("sockname")
    scaled = params.scaled(time_scale)
    from dataclasses import replace
    handle = emu.spawn_udp(replace(scaled, seed=seed), server_addr)
    class ClientProto(QuicConnectionProtocol):
        def quic_event_received(self, event):
            if isinstance(event, ConnectionTerminated):
                shared.closed.append(("client", int(event.error_code), str(event.reason_phrase), time.perf_counter()))
    ccfg = QuicConfiguration(is_client=True, alpn_protocols=["rp"], verify_mode=0,
                             congestion_control_algorithm=congestion, initial_rtt=0.1 / time_scale)
    t_end_sim = max((r["t_s"] for r in rows), default=0.0) + drain_s
    sent_stream, dropped_cap, lag = {}, 0, 0.0
    sent_bytes = 0
    try:
        async with connect(*handle.addr, configuration=ccfg, create_protocol=ClientProto) as client:
            quic = client._quic
            t0 = time.perf_counter()
            k = 0
            n = len(rows)
            while k < n:
                now = time.perf_counter()
                sim_now = (now - t0) * time_scale
                if sim_now >= t_end_sim:
                    break
                sent_any = False
                while k < n and rows[k]["t_s"] <= sim_now:
                    size = rows[k]["bytes"]
                    lag = max(lag, sim_now - rows[k]["t_s"])
                    # 응용 대기열 한도 변형: 아직 수신 완료되지 않은 바이트가 한도를 넘으면 그 메시지를 버린다
                    if cap_bytes is not None:
                        if sent_bytes - shared.done_bytes + size > cap_bytes:
                            dropped_cap += 1
                            k += 1
                            continue
                    sid = quic.get_next_available_stream_id(is_unidirectional=True)
                    quic.send_stream_data(sid, bytes(size), end_stream=True)
                    sent_stream[sid] = k
                    sent_bytes += size
                    k += 1
                    sent_any = True
                if sent_any:
                    client.transmit()
                nxt = rows[k]["t_s"] if k < n else t_end_sim
                wait = max(0.0, min((nxt - sim_now) / time_scale, 0.02))
                await asyncio.sleep(wait)
            # 마감까지 기다린다
            remaining = t_end_sim / time_scale - (time.perf_counter() - t0)
            if remaining > 0:
                await asyncio.sleep(remaining)
            t_stop = time.perf_counter()
    finally:
        stats = handle.finish()
        server.close()
    delivered = {}
    for sid, k in sent_stream.items():
        w = shared.recv_wall.get(sid)
        if w is not None and shared.sizes.get(sid) == rows[k]["bytes"]:
            delivered[k] = (w - t0) * time_scale
    t_cut = t0 + t_end_sim / time_scale
    wire = emu.started_bytes(stats.pop("tx_log"), t_cut)
    extra = {"seed": seed, "time_scale": time_scale, "replay_max_lag_sim_s": lag, "dropped_app_cap": dropped_cap,
             "link_stats": stats, "wire_offered_bytes": stats["up"]["bytes_in"] + stats["down"]["bytes_in"], "emulator_dropped_bytes": stats["up"]["bytes_dropped_loss"] + stats["up"]["bytes_dropped_queue"],
             "congestion_control": congestion, "closed_events": [(r, c, p, round((t - t0) * time_scale, 2)) for r, c, p, t in shared.closed], "max_streams_uni": max_streams or 128, "app_cap_bytes": cap_bytes,
             "wall_s": t_stop - t0}
    return summarize(rows, delivered, wire, t_end_sim, extra)


def parse_seeds(text):
    out = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", required=True)
    ap.add_argument("--condition", required=True)
    ap.add_argument("--link-json", required=True, help="조건별 LinkParams 사전(exp_real_make_links.py)")
    ap.add_argument("--seeds", default="0-4")
    ap.add_argument("--time-scale", type=float, default=10.0)
    ap.add_argument("--drain-s", type=float, default=DEFAULT_DRAIN_S)
    ap.add_argument("--cap-bytes", type=int, default=None)
    ap.add_argument("--src", type=int, default=None, help="이 출발지의 메시지만 재생(-1: 가장 많이 보낸 출발지)")
    ap.add_argument("--t-max", type=float, default=None, help="이 시각(시뮬레이션 초) 이후의 메시지는 버린다(시험용)")
    ap.add_argument("--congestion", default="reno")
    ap.add_argument("--max-streams", type=int, default=None, help="서버의 동시 단방향 스트림 한도(기본 aioquic 128)")
    ap.add_argument("--cert-dir", default=str(Path(__file__).resolve().parent / ".." / ".." / ".." / ".tmp_cert"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        emu._timer_resolution_1ms()
    from lib_real_trace import load_trace
    header, rows = load_trace(a.trace, a.src)
    if a.t_max is not None:
        rows = [r for r in rows if r["t_s"] <= a.t_max]
    link = json.loads(Path(a.link_json).read_text(encoding="utf-8"))[a.condition]
    params = emu.LinkParams(**link["params"])
    results = []
    for seed in parse_seeds(a.seeds):
        r = asyncio.run(replay_once(rows, params, a.time_scale, seed, a.drain_s, Path(a.cert_dir),
                                    a.cap_bytes, a.congestion, a.max_streams))
        r.update(stack="quic" if a.cap_bytes is None else "quic_cap", condition=a.condition,
                 map_id=header["map_id"], src_filter=a.src)
        results.append(r)
        print(f"{r['stack']} {a.condition} seed {seed}: delivered {r['delivery_ratio']:.3f} lat_mean "
              f"{r['latency_mean_s']} p95 {r['latency_p95_s']} wire/app {r['wire_to_app_ratio']:.2f} "
              f"lag {r['replay_max_lag_sim_s']:.2f}s", flush=True)
    Path(a.out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
