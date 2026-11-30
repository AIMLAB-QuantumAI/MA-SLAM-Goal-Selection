"""사용자 공간 링크 모사기(127.0.0.1 전용). 관리자 권한이나 드라이버가 필요 없다.

모형(방향마다 독립): 직렬 송신기(속도 ``rate_bps``)가 패킷을 도착 순서대로 한 번에 하나씩 내보내고, 송신 시작 전
대기 바이트가 ``queue_bytes``를 넘으면 그 패킷을 꼬리 폐기한다(송신 중 패킷은 대기에 세지 않는다. 시뮬레이터 전송 계층의
큐 정의와 같다). 송신이 끝난 뒤 확률 ``loss``로 폐기한다(공기시간은 이미 소비된 뒤다). 폐기되지 않으면 ``delay_s``
뒤에 전달한다. 속도 계산에는 패킷마다 ``overhead_bytes``(IP+UDP 28바이트)를 더한다.

시간 압축 ``time_scale``: 속도를 배로 늘리고 전파 지연을 배로 줄인다(비율 보존). 재생 쪽 스택의 내부 타이머(예: QUIC의
초기 RTT, PTO)는 압축되지 않으므로 압축이 클수록 스택이 보는 링크는 상대적으로 "빠르고 짧은" 링크가 된다(문서에 적는다).

구성
* ``Shaper``: 시계가 없는 순수 논리(결정적, 단위 시험 대상).
* ``UdpLinkEmulator``: 두 UDP 소켓과 한 스레드. ``front_addr``로 클라이언트가 보내면 ``server_addr``로 전달하고
  응답을 반대로 전달한다.
* ``TcpLinkEmulator``: 바이트열 중계. 패킷 폐기 없이 속도, 지연, 대기열 한도(역압)만 모사한다.
* ``spawn_udp``/``spawn_tcp``: 별도 프로세스로 띄운다(재생기와 GIL을 나누지 않기 위해).
"""
from __future__ import annotations

import heapq
import multiprocessing as mp
import random
import select
import socket
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, replace
from typing import Optional

LOCALHOST = "127.0.0.1"


@dataclass(frozen=True)
class LinkParams:
    rate_bps: float
    delay_s: float = 0.0
    loss: Optional[float] = None            # 크기와 무관한 고정 손실(프로필 fixed_frame_loss). None이면 per_ref 규칙
    per_ref: float = 0.0                    # 기준 길이 per_ref_bytes 프레임의 오류율
    per_ref_bytes: int = 1500
    queue_bytes: int = 1_000_000
    overhead_bytes: int = 28
    mac_efficiency: float = 1.0
    seed: int = 0

    def scaled(self, time_scale: float) -> "LinkParams":
        return replace(self, rate_bps=self.rate_bps * time_scale, delay_s=self.delay_s / time_scale)

    def loss_probability(self, size_bytes: int) -> float:
        if self.loss is not None:
            return float(self.loss)
        return 1.0 - (1.0 - self.per_ref) ** (size_bytes / self.per_ref_bytes)

    @property
    def effective_bps(self) -> float:
        return self.rate_bps * self.mac_efficiency


class Shaper:
    """한 방향의 결정적 링크 논리. ``offer(t, size)``는 (결과, 전달 시각)을 돌려준다."""

    def __init__(self, params: LinkParams, direction_seed: int = 0):
        self.p = params
        self.rng = random.Random((params.seed << 1) ^ direction_seed)
        self.free_at = 0.0
        self.waiting = deque()               # (송신 시작 시각, 바이트)
        self.waiting_bytes = 0
        self.log = []                        # (송신 시작 시각, 바이트): 공기시간을 쓰기 시작한 패킷(손실 폐기 포함)
        self.stats = dict(packets_in=0, bytes_in=0, packets_out=0, bytes_out=0, dropped_queue=0, dropped_loss=0,
                          bytes_dropped_queue=0, bytes_dropped_loss=0, airtime_s=0.0)

    def offer(self, t: float, size: int):
        p, s = self.p, self.stats
        s["packets_in"] += 1
        s["bytes_in"] += size
        while self.waiting and self.waiting[0][0] <= t:
            _, b = self.waiting.popleft()
            self.waiting_bytes -= b
        wire = size + p.overhead_bytes
        if self.waiting_bytes + size > p.queue_bytes:
            s["dropped_queue"] += 1
            s["bytes_dropped_queue"] += size
            return "queue", None
        start = max(t, self.free_at)
        air = 8.0 * wire / p.effective_bps
        finish = start + air
        s["airtime_s"] += air
        self.log.append((start, size))
        if start > t:
            self.waiting.append((start, size))
            self.waiting_bytes += size
        self.free_at = finish
        if self.rng.random() < p.loss_probability(size):
            s["dropped_loss"] += 1
            s["bytes_dropped_loss"] += size
            return "loss", None
        s["packets_out"] += 1
        s["bytes_out"] += size
        return "ok", finish + p.delay_s


def started_bytes(tx_log, t_cut, overhead_per_item=0):
    """``t_cut``(``time.perf_counter`` 기준) 전에 송신을 시작한 바이트 합. 모든 방향의 로그를 더한다."""
    return sum(size + overhead_per_item for log in tx_log.values() for start, size in log if start <= t_cut)


def _timer_resolution_1ms():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.winmm.timeBeginPeriod(1)
        except Exception:
            pass


class UdpLinkEmulator:
    """``front_addr``(클라이언트가 보낼 곳)와 ``server_addr``(서버 실제 주소) 사이의 양방향 UDP 중계."""

    def __init__(self, params: LinkParams, server_addr):
        self.params, self.server_addr = params, tuple(server_addr)
        self.front = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.back = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        for s in (self.front, self.back):
            s.bind((LOCALHOST, 0))
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 << 20)
            if sys.platform == "win32":
                try:                                  # ICMP 포트 도달불가가 recv를 깨뜨리는 윈도 동작 차단
                    s.ioctl(socket.SIO_UDP_CONNRESET, False)
                except Exception:
                    pass
        self.front_addr, self.back_addr = self.front.getsockname(), self.back.getsockname()
        self.client_addr = None
        self.up, self.down = Shaper(params, 1), Shaper(params, 2)
        self._heap, self._seq = [], 0
        self._stop = threading.Event()
        self._thread = None
        self.t0 = None

    def start(self):
        self.t0 = time.perf_counter()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self.front.close()
        self.back.close()

    def stats(self):
        return {"up": dict(self.up.stats), "down": dict(self.down.stats),
                "tx_log": {"up": list(self.up.log), "down": list(self.down.log)}}

    def _loop(self):
        _timer_resolution_1ms()
        while not self._stop.is_set():
            now = time.perf_counter()
            while self._heap and self._heap[0][0] <= now:
                _, _, sock, data, addr = heapq.heappop(self._heap)
                try:
                    sock.sendto(data, addr)
                except OSError:
                    pass
                now = time.perf_counter()
            timeout = 0.05 if not self._heap else max(0.0, min(0.05, self._heap[0][0] - now))
            try:
                ready, _, _ = select.select([self.front, self.back], [], [], timeout)
            except OSError:
                return
            for sock in ready:
                try:
                    data, addr = sock.recvfrom(65535)
                except OSError:
                    continue
                t = time.perf_counter()
                if sock is self.front:
                    self.client_addr = addr
                    verdict, due = self.up.offer(t, len(data))
                    out_sock, dest = self.back, self.server_addr
                else:
                    if self.client_addr is None:
                        continue
                    verdict, due = self.down.offer(t, len(data))
                    out_sock, dest = self.front, self.client_addr
                if verdict == "ok":
                    self._seq += 1
                    heapq.heappush(self._heap, (due, self._seq, out_sock, data, dest))


class RoutedUdpLinkEmulator:
    """여러 UDP 포트를 한 링크로 묶는 중계(고정 포트를 쓰는 RTPS용). ``routes``는 ``(방향, 듣는 주소, 전달 주소)`` 목록이며
    방향 ``"up"``과 ``"down"``은 각각 하나의 ``Shaper``를 공유한다(같은 속도, 대기열에 경쟁한다). 방향 이름은 임의 표시일 뿐이다."""

    def __init__(self, params: LinkParams, routes):
        self.params = params
        self.shapers = {"up": Shaper(params, 1), "down": Shaper(params, 2)}
        self.socks = {}                           # 듣는 소켓 -> (방향, 전달 주소)
        self.out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        for d, listen, dest in routes:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind(tuple(listen))
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
            if sys.platform == "win32":
                try:
                    s.ioctl(socket.SIO_UDP_CONNRESET, False)
                except Exception:
                    pass
            self.socks[s] = (d, tuple(dest))
        if sys.platform == "win32":
            try:
                self.out.ioctl(socket.SIO_UDP_CONNRESET, False)
            except Exception:
                pass
        self._heap, self._seq = [], 0
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        for s in list(self.socks) + [self.out]:
            s.close()

    def stats(self):
        out = {k: dict(v.stats) for k, v in self.shapers.items()}
        out["tx_log"] = {k: list(v.log) for k, v in self.shapers.items()}
        return out

    def _loop(self):
        _timer_resolution_1ms()
        listen = list(self.socks)
        while not self._stop.is_set():
            now = time.perf_counter()
            while self._heap and self._heap[0][0] <= now:
                _, _, data, dest = heapq.heappop(self._heap)
                try:
                    self.out.sendto(data, dest)
                except OSError:
                    pass
                now = time.perf_counter()
            timeout = 0.05 if not self._heap else max(0.0, min(0.05, self._heap[0][0] - now))
            try:
                ready, _, _ = select.select(listen, [], [], timeout)
            except OSError:
                return
            for sock in ready:
                try:
                    data, _ = sock.recvfrom(65535)
                except OSError:
                    continue
                direction, dest = self.socks[sock]
                verdict, due = self.shapers[direction].offer(time.perf_counter(), len(data))
                if verdict == "ok":
                    self._seq += 1
                    heapq.heappush(self._heap, (due, self._seq, data, dest))


def _routed_proc(params, routes, ready, stop, result):
    emu = RoutedUdpLinkEmulator(params, routes).start()
    ready.put(True)
    stop.wait()
    result.put(emu.stats())
    emu.stop()


def spawn_routed_udp(params: LinkParams, routes) -> _Handle:
    return _Handle(_routed_proc, (params, [tuple(r) for r in routes]))


def _udp_proc(params, server_addr, ready, stop, result):
    emu = UdpLinkEmulator(params, server_addr).start()
    ready.put(emu.front_addr)
    stop.wait()
    result.put(emu.stats())
    emu.stop()


class _Handle:
    def __init__(self, target, args):
        ctx = mp.get_context("spawn")
        self.ready, self.stop_ev, self.result = ctx.Queue(), ctx.Event(), ctx.Queue()
        self.proc = ctx.Process(target=target, args=args + (self.ready, self.stop_ev, self.result), daemon=True)
        self.proc.start()
        self.addr = self.ready.get(timeout=30)

    def finish(self):
        self.stop_ev.set()
        try:
            stats = self.result.get(timeout=30)
        finally:
            self.proc.join(timeout=10)
        return stats


def spawn_udp(params: LinkParams, server_addr) -> _Handle:
    return _Handle(_udp_proc, (params, tuple(server_addr)))


# ------------------------------------------------------------------------------------------------ TCP(바이트열)
class TcpLinkEmulator:
    """TCP 바이트열 중계. 손실은 모사하지 못한다(사용자 공간에서 TCP 세그먼트를 폐기할 수 없다).

    속도(직렬화), 전파 지연, 대기열 한도(대기 바이트가 ``queue_bytes``에 닿으면 수신을 멈춰 역압을 건다)만 적용한다.
    세그먼트 크기는 ``mss``(기본 1460)로 잘라 직렬화하고 세그먼트마다 ``overhead_bytes``(IP+TCP 40바이트)를 더한다.
    두 방향 모두 같은 규칙이다.
    """

    def __init__(self, params: LinkParams, server_addr, mss: int = 1460, overhead_bytes: int = 40):
        self.p, self.server_addr, self.mss, self.overhead = params, tuple(server_addr), mss, overhead_bytes
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind((LOCALHOST, 0))
        self.listener.listen(8)
        self.front_addr = self.listener.getsockname()
        self._stop = threading.Event()
        self.stats_ = dict(bytes_in=0, bytes_out=0, airtime_s=0.0)
        self.tx_log = []                      # (송신 시작 시각, 바이트+헤더)
        self._lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._accept, daemon=True).start()
        return self

    def stop(self):
        self._stop.set()
        try:
            self.listener.close()
        except OSError:
            pass

    def stats(self):
        with self._lock:
            return dict(self.stats_, tx_log={"all": list(self.tx_log)})

    def _accept(self):
        _timer_resolution_1ms()
        self.listener.settimeout(0.2)
        while not self._stop.is_set():
            try:
                c, _ = self.listener.accept()
            except (socket.timeout, OSError):
                continue
            s = socket.create_connection(self.server_addr)
            for a, b in ((c, s), (s, c)):
                a.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                b.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self._pipe(a, b)

    def _pipe(self, src, dst):
        cv = threading.Condition()
        buf = deque()                          # (전달 시각, 데이터)
        state = {"waiting": 0, "free_at": 0.0, "eof": False}

        def reader():
            while not self._stop.is_set():
                try:
                    data = src.recv(self.mss)
                except OSError:
                    data = b""
                if not data:
                    with cv:
                        state["eof"] = True
                        cv.notify_all()
                    return
                with cv:
                    while state["waiting"] + len(data) > self.p.queue_bytes and not self._stop.is_set():
                        cv.wait(0.05)                # 역압: 대기열이 차면 읽지 않는다
                    t = time.perf_counter()
                    air = 8.0 * (len(data) + self.overhead) / self.p.effective_bps
                    start = max(t, state["free_at"])
                    state["free_at"] = start + air
                    state["waiting"] += len(data)
                    buf.append((start + air + self.p.delay_s, data))
                    with self._lock:
                        self.tx_log.append((start, len(data) + self.overhead))
                        self.stats_["bytes_in"] += len(data)
                        self.stats_["airtime_s"] += air
                    cv.notify_all()

        def writer():
            while not self._stop.is_set():
                with cv:
                    while not buf and not state["eof"] and not self._stop.is_set():
                        cv.wait(0.05)
                    if not buf:
                        if state["eof"]:
                            break
                        continue
                    due, data = buf[0]
                wait = due - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
                try:
                    dst.sendall(data)
                except OSError:
                    break
                with cv:
                    buf.popleft()
                    state["waiting"] -= len(data)
                    cv.notify_all()
                with self._lock:
                    self.stats_["bytes_out"] += len(data)
            try:
                dst.shutdown(socket.SHUT_WR)
            except OSError:
                pass

        threading.Thread(target=reader, daemon=True).start()
        threading.Thread(target=writer, daemon=True).start()


def _tcp_proc(params, server_addr, ready, stop, result):
    emu = TcpLinkEmulator(params, server_addr).start()
    ready.put(emu.front_addr)
    stop.wait()
    result.put(emu.stats())
    emu.stop()


def spawn_tcp(params: LinkParams, server_addr) -> _Handle:
    return _Handle(_tcp_proc, (params, tuple(server_addr)))
