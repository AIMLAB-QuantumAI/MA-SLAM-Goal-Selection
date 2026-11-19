"""측정으로 보정되지 않은 표준 모형 기반 실제형 합성 전송 계층.

F2를 링크 도착 재검사로 고친다. F3은 비교 규약에 보존하고 선택 반복을 추가한다.
F5의 속도, 손실, 경합 및 F9의 초 단위와 부호화를 개선한다. 방송은 없다.
F6은 ACK 실패와 미전달을 구분한다. F7은 홉 지수 후퇴만 개선하며 종단 고정
시간 초과와 혼잡 제어 부재는 보존한다. F12는 고유 응용 봉투 바이트 장부로
보완한다. F17의 단절과 부분 손실을 시험하며 재동기화는 구현하지 않는다.
F1, F4, F8, F10, F11, F13, F14, F15, F16은 환경, 실험, 문서 영역으로 미해결이다.

원본의 _start, advance, _send, enqueue, _complete를 대체한다. 시간은 초다.
경합은 송신 시작 시 감지 범위 내 busy 또는 큐가 있는 다른 송신자 수 k로
공기시간을 (1+k)배 한다. 진행 중 송신 시간을 소급 변경하지 않는 근사다.
routing='etx' 옵션(이름은 하위 호환으로 유지)은 ETX(기대 전송 횟수)가 아니라 **기대 공기시간(ETT 근사)**,
비트당 1/(rate*efficiency*(1-PER_ref)) 초의 합을 최소화한다. 기준 프레임은 ``per_ref_bytes``이고, 프레임 길이 보정
PER, 링크 재시도 상한, 경합은 경로 비용에 넣지 않는다(F1, X307). ``ROUTING_METRICS`` 참고.
큐 용량은 원본처럼 송신 중 프레임을 제외한 노드별 대기 바이트다.

프레임 손실(F1, X302): 프로필 ``fixed_frame_loss``가 있으면 프레임 크기와 무관하게 그 확률(원본 ``loss_probability``
규칙), 없으면 ``1-(1-PER_ref)**(크기/per_ref_bytes)``다. ``frame_loss_probability`` 참고.

홉 재전송 재대기(F1, X3b-03): 링크 손실 뒤 후퇴가 끝난 프레임은 원래 큐 자리(큐 앞)로 돌아가며, 대기 시간 기록과
큐 용량 재검사를 다시 하지 않는다. 같은 홉의 재시도는 한 번 받아들인 프레임의 연속 처리이기 때문이다.

지원하지 않는 원본 기능(F1, X3b-05): ``TransportConfig.propagation_delay``(전파 지연)는 구현하지 않는다(항상 0). 현재
연구 설정(``sim2d/iotj_training.py``)은 0이므로 대조에는 차이가 없다. ``UNSUPPORTED_ORIGINAL_FEATURES`` 참고.

``encode_compact``(F1, X306·X3b-06): 좌표 차분은 부호 있는 64비트 범위 ``[-2**63, 2**63-1]``만 허용하고 밖이면
인코더가 ``ValueError``를 낸다. 셀 값은 파이썬 정수와 넘파이 정수를 모두 받는다. 페이로드가 셀 목록이 아니면(예: None)
``ValueError``다.
"""
from dataclasses import dataclass, replace
import heapq
import math
import struct
import numpy as np
from sim2d.comm import (CommTransport, TransportConfig, Message, MessageKind,
                        encode_message, decode_message, _MESSAGE_HEADER, _FRAGMENT_HEADER)
from .link_profiles import LinkProfile
from .link_model import LinkState


def _varint(n):
    out = bytearray()
    while n >= 128:
        out.append((n & 127) | 128)
        n >>= 7
    out.append(n)
    return out


#: [F1, X306] compact 좌표 차분의 허용 범위(부호 있는 64비트). 밖이면 encode_compact가 ValueError를 낸다.
COMPACT_DELTA_MIN, COMPACT_DELTA_MAX = -(2**63), 2**63-1

#: [F1, X307] routing 이름과 실제 경로 비용. 'etx'라는 이름은 하위 호환으로 남기며 의미는 ETT 근사다.
ROUTING_METRICS = {
    'etx': 'expected airtime per bit, sum of 1/(rate*mac_efficiency*(1-PER_ref)) seconds (ETT approximation, '
           'not the ETX transmission count); reference frame per_ref_bytes; frame-length PER, link retry cap and '
           'contention are not in the cost',
    'hops': 'hop count (BFS-equivalent shortest path)',
}

#: [F1, X3b-05] 원본 sim2d.comm.TransportConfig 기능 중 지원하지 않는 것.
UNSUPPORTED_ORIGINAL_FEATURES = {
    'propagation_delay': 'not modelled (always 0 s); the research configuration sim2d/iotj_training.py uses 0',
}


def encode_compact(message: Message) -> bytes:
    """MAP_DELTA: signed delta zigzag varints, packed 2-bit {-1,0,1,2} values.

    COM2 retains every original envelope field and replaces only magic/payload.
    Other message kinds retain their original canonical COM1 encoding.
    """
    if message.kind != MessageKind.MAP_DELTA:
        return encode_message(message)
    payload = message.payload
    # [F1, X3b-06] 셀 목록을 먼저 검사하고 파이썬 정수로 바꾼 뒤 헤더를 만든다(넘파이 정수도 받는다).
    if not isinstance(payload, (list, tuple)):
        raise ValueError('compact MAP_DELTA payload must be a list of [x, y, value] cells')
    rows = []
    for row in payload:
        if (not isinstance(row, (list, tuple, np.ndarray)) or len(row) != 3
                or any(isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) for v in row)):
            raise ValueError('compact cells must be integer triples')
        rows.append([int(v) for v in row])
    original = encode_message(replace(message, payload=rows))
    coords, values = bytearray(), bytearray((len(rows)+3)//4)
    x0 = y0 = 0
    for i, (x, y, v) in enumerate(rows):
        if v not in (-1, 0, 1, 2):
            raise ValueError('compact cell value')
        for delta in (x-x0, y-y0):
            # [F1, X306] 디코더(최대 10바이트 varint)가 받는 범위로 인코더에서 명시적으로 제한한다.
            if not COMPACT_DELTA_MIN <= delta <= COMPACT_DELTA_MAX:
                raise ValueError('compact coordinate delta outside signed 64-bit range')
            coords.extend(_varint(2*delta if delta >= 0 else -2*delta-1))
        values[i//4] |= (v+1) << (2*(i % 4))
        x0, y0 = x, y
    body = struct.pack('!I', len(rows)) + coords + values
    header = list(_MESSAGE_HEADER.unpack(original[:_MESSAGE_HEADER.size]))
    header[0], header[-1] = b'COM2', len(body)
    return _MESSAGE_HEADER.pack(*header) + body


def decode_compact(data: bytes) -> Message:
    if data[:4] == b'COM1':
        return decode_message(data)
    h = _MESSAGE_HEADER.unpack(data[:_MESSAGE_HEADER.size])
    body = data[_MESSAGE_HEADER.size:]
    if h[0] != b'COM2' or h[1] != MessageKind.MAP_DELTA or len(body) != h[-1] or len(body) < 4:
        raise ValueError('invalid compact envelope')
    count = struct.unpack('!I', body[:4])[0]
    offset, x, y, rows = 4, 0, 0, []
    if count > len(body)//2:
        raise ValueError('invalid compact count')
    for _ in range(count):
        ds = []
        for _ in range(2):
            value = shift = 0
            while True:
                if offset >= len(body) or shift > 63:
                    raise ValueError('invalid varint')
                b = body[offset]
                offset += 1
                value |= (b & 127) << shift
                if b < 128:
                    break
                shift += 7
            ds.append(value//2 if value % 2 == 0 else -(value//2)-1)
        x, y = x+ds[0], y+ds[1]
        rows.append([x, y, 0])
    if len(body)-offset != (count+3)//4:
        raise ValueError('invalid packed values')
    for i, row in enumerate(rows):
        row[2] = ((body[offset+i//4] >> (2*(i % 4))) & 3)-1
    return Message(MessageKind(h[1]), *h[2:7], rows, *h[7:11])


@dataclass(frozen=True)
class ProtocolConfig:
    name: str
    mtu: int = 1500
    ack_timeout_s: float = 2.0
    max_retries: int = 3
    queue_capacity_bytes: int = 1_000_000
    routing: str = 'etx'
    encoding: str = 'json'

    def __post_init__(self):
        if self.name not in ('e2e_message_arq', 'fragment_selective_repeat', 'hop_arq_only', 'unreliable'):
            raise ValueError('protocol name')
        if self.routing not in ('etx', 'hops') or self.encoding not in ('json', 'compact'):
            raise ValueError('routing or encoding')
        TransportConfig(mtu=self.mtu, ack_timeout=self.ack_timeout_s,
                        max_retries=self.max_retries, queue_capacity_bytes=self.queue_capacity_bytes)


class RealisticTransport(CommTransport):
    def __init__(self, num_nodes: int, protocol: ProtocolConfig, profile: LinkProfile, seed: int = 0):
        if not isinstance(num_nodes, int) or num_nodes < 1:
            raise ValueError('num_nodes')
        super().__init__(np.zeros((num_nodes, num_nodes), bool),
                         TransportConfig(mtu=protocol.mtu, ack_timeout=protocol.ack_timeout_s,
                                         max_retries=protocol.max_retries,
                                         queue_capacity_bytes=protocol.queue_capacity_bytes, seed=seed))
        self.protocol, self.profile = protocol, profile
        self._state = None
        self._sizes, self._live, self._source_left, self._acked = {}, {}, {}, {}
        self._link_retries = 0
        self._ack_seq = 0
        self._unack_exhausted = set()
        self._contention = 0.
        self._loss_trials = self._loss_failures = 0

    def set_link_state(self, state: LinkState) -> None:
        n = len(self.adjacency)
        arrays = (state.dist_m, state.n_walls, state.snr_db, state.rate_bps, state.per_ref, state.adjacency)
        if any(a.shape != (n,n) for a in arrays):
            raise ValueError('link shape')
        if (not np.all(np.isfinite(state.rate_bps)) or np.any(state.rate_bps < 0)
                or not np.all(np.isfinite(state.per_ref)) or np.any((state.per_ref < 0) | (state.per_ref > 1))
                or not np.array_equal(state.adjacency, state.rate_bps > 0)
                or np.any(np.diag(state.adjacency))
                or not np.array_equal(state.rate_bps, state.rate_bps.T)
                or not np.array_equal(state.per_ref, state.per_ref.T)):
            raise ValueError('invalid symmetric link state')
        self._state = LinkState(state.t_s, *(a.copy() for a in arrays))
        self.adjacency = state.adjacency.copy()

    def _route(self, source, target):
        heap, best = [(0., (source,))], {source: 0.}
        while heap:
            cost, path = heapq.heappop(heap)
            u = path[-1]
            if u == target:
                return path
            if cost > best[u] or (u != source and not self.forwarding_enabled[u]):
                continue
            for v in np.flatnonzero(self.adjacency[u]):
                v = int(v)
                rate = self._state.rate_bps[u,v] if self._state else 0
                if rate <= 0:
                    continue
                weight = 1. if self.protocol.routing == 'hops' else self.expected_airtime_cost(u, v)
                new = cost+weight
                if new < best.get(v, math.inf):
                    best[v] = new
                    heapq.heappush(heap, (new, path+(v,)))
        return ()

    def expected_airtime_cost(self, u: int, v: int) -> float:
        """routing='etx'의 링크 비용: 비트당 기대 공기시간(초/비트, ETT 근사). ETX(기대 전송 횟수)가 아니다."""
        rate = self._state.rate_bps[u, v] if self._state else 0
        if rate <= 0:
            return math.inf
        success = 1-self._state.per_ref[u, v]
        return 1/(rate*self.profile.mac_efficiency*max(success, 1e-12))

    #: 하위 호환 별칭(이름이 ETX로 불리던 비용). 값은 ``expected_airtime_cost``와 같다.
    etx_cost = expected_airtime_cost

    # ------------------------------------------------------------------ [I1] 읽기 전용 공개 접근자(상태를 바꾸지 않는다)
    def queued_bytes(self, node: int) -> int:
        """노드 ``node``의 송신 큐에 대기 중인 바이트(송신 중 프레임 제외). M7b ``queue`` 특징의 출처."""
        return int(self._queued_bytes[int(node)])

    def message_count(self) -> int:
        """지금까지 제출된(ACK가 아닌) 메시지 수. 제출 순서 장부의 길이."""
        return len(self._sizes)

    def message_keys(self, start: int = 0) -> list:
        """제출 순서 장부에서 ``start``번째부터의 메시지 키(``(origin, receiver, kind, seq, version)``) 목록.
        뒤에서부터 읽으므로 비용은 새 키 수에 비례한다."""
        total = len(self._sizes)
        new = total - int(start)
        if new <= 0:
            return []
        from itertools import islice
        return list(islice(reversed(self._sizes), new))[::-1]

    def message_state(self, key) -> str:
        """``"pending"``(종단 ACK 대기), ``"exhausted"``(재전송 소진, ACK 없음), ``"done"``(그 밖: ACK 받음 또는 ACK 없는 규약)."""
        key = tuple(key)
        if key in self._pending:
            return "pending"
        if key in self._unack_exhausted:
            return "exhausted"
        return "done"

    def message_outcomes(self, origin: int) -> tuple:
        """원점 ``origin``이 보낸 메시지의 (ACK 받음, 재전송 소진, 대기) 수. 종단 ACK가 있는 규약
        (``e2e_message_arq``, ``fragment_selective_repeat``)에서만 뜻이 있다(그 밖의 규약은 모두 "ACK 받음"으로 센다)."""
        acked = exhausted = pending = 0
        for key in self._sizes:
            if int(key[0]) != int(origin):
                continue
            state = self.message_state(key)
            if state == "pending":
                pending += 1
            elif state == "exhausted":
                exhausted += 1
            else:
                acked += 1
        return acked, exhausted, pending

    def frame_loss_probability(self, u: int, v: int, size_bytes: int) -> float:
        """한 프레임의 손실 확률. ``profile.fixed_frame_loss``가 있으면 크기 무관 고정값(원본 규칙),
        없으면 ``1-(1-PER_ref)**(size/per_ref_bytes)``."""
        if self.profile.fixed_frame_loss is not None:
            return float(self.profile.fixed_frame_loss)
        return 1-(1-self._state.per_ref[u, v])**(size_bytes/self.profile.per_ref_bytes)

    def _encode(self, message):
        return encode_compact(message) if self.protocol.encoding == 'compact' else encode_message(message)

    def enqueue(self, message: Message) -> bool:
        encoded = self._encode(message)
        if message.fragment_index != 0 or message.fragment_count != 1:
            raise ValueError('enqueue requires complete message')
        if message.created_tick > self.now or message.sender == message.receiver:
            raise ValueError('future creation or same endpoint')
        if not all(0 <= n < len(self.adjacency) for n in (message.origin, message.sender, message.receiver)):
            raise ValueError('node outside graph')
        key = self._key(message)
        if message.kind != MessageKind.ACK:
            if key in self._submitted:
                raise ValueError('message identity already submitted')
            self._submitted.add(key)
            self._sizes[key] = len(encoded)
            if self.protocol.name in ('e2e_message_arq', 'fragment_selective_repeat'):
                self._pending[key] = [message, encoded, 0]
                self._acked[key] = set()
        return self._send(message, encoded, 0, True)

    def _frames(self, encoded):
        if len(encoded) <= self.protocol.mtu:
            return [encoded]
        limit = self.protocol.mtu-12
        chunks = [encoded[i:i+limit] for i in range(0, len(encoded), limit)]
        return [_FRAGMENT_HEADER.pack(b'FRG1', i, len(chunks))+c for i,c in enumerate(chunks)]

    def _send(self, message, encoded, attempt, generated=False):
        key, frames = self._key(message), self._frames(encoded)
        if generated:
            self._generated += sum(map(len, frames))
        indices = [i for i in range(len(frames)) if not (
            self.protocol.name == 'fragment_selective_repeat' and i in self._acked.get(key, set()))]
        route = self._route(message.sender, message.receiver)
        if not route or len(route)-1 > message.ttl:
            self._drops['no_route' if not route else 'ttl'] += 1
            self._schedule_timeout(message, attempt)
            return False
        if message.kind != MessageKind.ACK:
            self._source_left[(key, attempt)] = len(indices)
        accepted = True
        for i in indices:
            packet = (message, frames[i], route, 0, attempt, i, len(frames), 0)
            self._live[key] = self._live.get(key, 0)+1
            if not self._queue(packet):
                accepted = False
        return accepted

    def _schedule_timeout(self, message, attempt):
        if self._key(message) in self._pending:
            self._event(self.now+self.protocol.ack_timeout_s, 'timeout', (self._key(message), attempt))

    def _source_done(self, p):
        if p[3] != 0 or p[0].kind == MessageKind.ACK:
            return
        key = (self._key(p[0]), p[4])
        self._source_left[key] -= 1
        if self._source_left[key] == 0:
            del self._source_left[key]
            self._schedule_timeout(p[0], p[4])

    def _end_packet(self, p):
        key = self._key(p[0])
        self._live[key] -= 1

    def _queue(self, p):
        node, size = p[2][p[3]], len(p[1])
        if self._queued_bytes[node]+size > self.protocol.queue_capacity_bytes:
            self._drops['overflow'] += 1
            self._source_done(p)
            self._end_packet(p)
            return False
        self._queues[node].append((self.now, p))
        self._queued_bytes[node] += size
        self._start(node)
        return True

    def _start(self, node):
        while not self._busy[node] and self._queues[node]:
            queued, p = self._queues[node].popleft()
            size, nxt = len(p[1]), p[2][p[3]+1]
            self._queued_bytes[node] -= size
            if queued is not None:                # None: same-hop retry after backoff, wait already recorded
                self._waits.append(self.now-queued)
            if not self.adjacency[node,nxt] or self._state.rate_bps[node,nxt] <= 0:
                self._drops['link_down'] += 1
                self._source_done(p)
                self._end_packet(p)
                continue
            self._busy[node] = True
            k = sum(j != node and (self._busy[j] or bool(self._queues[j])) and
                    self._state.dist_m[node,j] <= self.profile.cs_range_m
                    for j in range(len(self.adjacency))) if self.profile.cs_range_m > 0 else 0
            base = 8*size/(self._state.rate_bps[node,nxt]*self.profile.mac_efficiency)
            self._contention += base*k
            finish = self.now+base*(1+k)
            per = self.frame_loss_probability(node, nxt, size)
            self._attempted += size
            self._radio.append((self.now, finish))
            self._event(finish, 'finish', (p, per))

    def advance(self, now_s: float) -> None:
        if not math.isfinite(now_s) or now_s < self.now:
            raise ValueError('clock must be finite and monotonic')
        while self._events and self._events[0][0] <= now_s:
            self.now, _, kind, value = heapq.heappop(self._events)
            if kind == 'timeout':
                key, attempt = value
                pending = self._pending.get(key)
                if pending is not None and pending[2] == attempt:
                    if attempt < self.protocol.max_retries:
                        pending[2] += 1
                        self._retries += 1
                        self._send(*pending)
                    else:
                        self._drops['retry_exhausted'] += 1
                        self._unack_exhausted.add(key)
                        del self._pending[key]
                continue
            if kind == 'backoff':
                # [F1, X3b-03] 같은 홉 재시도는 큐 앞으로 돌아간다(순서 보존). 대기 시간 재기록과 용량 재검사는 없다.
                p = value
                node = p[2][p[3]]
                self._busy[node] = False
                self._queues[node].appendleft((None, p))
                self._queued_bytes[node] += len(p[1])
                self._start(node)
                continue
            p, per = value
            message, frame, route, hop, attempt, index, count, retry = p
            node, nxt = route[hop:hop+2]
            self._busy[node] = False
            down = not self.adjacency[node,nxt]
            self._loss_trials += 1
            lost = not down and self._rng.random() < per
            if down:
                self._drops['link_down'] += 1
            elif lost:
                self._drops['loss'] += 1
                self._loss_failures += 1
                if self.protocol.name != 'unreliable' and retry < self.profile.max_link_retries:
                    self._link_retries += 1
                    delay = self.profile.backoff_slot_s * int(self._rng.integers(1, 2**(retry+1)+1))
                    self._busy[node] = True
                    self._event(self.now+delay, 'backoff', p[:-1]+(retry+1,))
                    continue
            self._source_done(p)
            if down or lost:
                self._end_packet(p)
            else:
                self._received += len(frame)
                if hop+1 < len(route)-1:
                    if self.forwarding_enabled[nxt]:
                        self._queue((message, frame, route, hop+1, attempt, index, count, 0))
                    else:
                        self._drops['forwarding_disabled'] += 1
                        self._end_packet(p)
                else:
                    self._arrive(p)
                    self._end_packet(p)
            self._start(node)
        self.now = float(now_s)

    def _ack(self, message, payload):
        # Fragment ACKs must never share reassembly identities across indices.
        self._ack_seq += 1
        ack = Message(MessageKind.ACK, message.receiver, message.receiver, message.sender,
                      self._ack_seq, self.now, payload, message.payload_version, message.ttl)
        self._send(ack, encode_message(ack), 0, True)

    def _arrive(self, p):
        message, frame, route, hop, attempt, index, count, retry = p
        key = self._key(message)
        selective = self.protocol.name == 'fragment_selective_repeat' and message.kind != MessageKind.ACK
        if selective:
            self._ack(message, {'key': list(key), 'index': index, 'count': count})
        partkey = (key, 0 if selective else attempt)
        parts = self._parts.setdefault(partkey, {})
        parts[index] = frame if count == 1 else frame[12:]
        if len(parts) != count:
            return
        encoded = b''.join(parts[i] for i in range(count))
        del self._parts[partkey]
        decoded = decode_compact(encoded)
        if decoded.kind == MessageKind.ACK:
            payload = decoded.payload
            if isinstance(payload, dict):
                target = tuple(payload['key'])
                if target in self._pending or target in self._unack_exhausted:
                    self._acked[target].add(payload['index'])
                    if len(self._acked[target]) == payload['count']:
                        self._pending.pop(target, None)
                        self._unack_exhausted.discard(target)
            else:
                self._pending.pop(tuple(payload), None)
                self._unack_exhausted.discard(tuple(payload))
            return
        if key not in self._seen:
            self._seen.add(key)
            self._goodput += len(encoded)
            self._latencies.append(self.now-decoded.created_tick)
            self._delivered.append(decoded)
        if self.protocol.name == 'e2e_message_arq':
            self._ack(message, list(key))

    def metrics(self) -> dict:
        """응용 봉투 장부: 생성 = 고유 전달 + 최종 폐기 + 미결, ACK/재전송 제외.

        미결은 큐, 송신, 재조립, 종단 재시도 대기를 포함한다. 최종 폐기는
        미전달이고 살아 있는 데이터 사본과 종단 재시도가 모두 없는 경우다.
        원본 wire 지표와 이 장부를 혼합하지 않는다. *_ticks 호환 키도 초다.
        """
        result = super().metrics()
        result['unacknowledged_backlog'] += len(self._unack_exhausted)
        dropped = sum(size for key,size in self._sizes.items()
                      if key not in self._seen and not self._live.get(key, 0) and key not in self._pending)
        generated = sum(self._sizes.values())
        rates = self._state.rate_bps[self.adjacency] if self._state else np.array([])
        pers = self._state.per_ref[self.adjacency] if self._state else np.array([])
        result.update(encoding=self.protocol.encoding, time_unit='seconds',
                      link_rate_bps=sorted(rates.tolist()), mean_per_ref=float(pers.mean()) if len(pers) else 0.,
                      contention_extra_s=self._contention, link_down_drops=self._drops['link_down'],
                      link_retry_count=self._link_retries, loss_trials=self._loss_trials,
                      loss_failures=self._loss_failures, queue_wait_s=list(self._waits),
                      end_to_end_latency_s=list(self._latencies),
                      latency_mean_s=float(np.mean(self._latencies)) if self._latencies else 0.,
                      latency_max_s=max(self._latencies, default=0.),
                      app_bytes_generated=generated, app_bytes_delivered=self._goodput,
                      app_bytes_dropped=dropped, app_bytes_in_flight=generated-self._goodput-dropped,
                      undelivered_bytes=generated-self._goodput)
        return result




