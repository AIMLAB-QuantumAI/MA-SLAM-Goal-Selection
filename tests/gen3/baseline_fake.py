"""[Gen.3.7] 기준선 공유 정책 시험용 작은 대역 환경(실제 ``RealisticTransport``와 정책, 손으로 만든 링크 상태, 지도와 라이다 없음).

``tests/gen3/test_share_neighbor_relay.py``의 ``Fake``와 같은 방식이며, 기준선이 쓰는 ``enqueue(message, direct=, meta=)``
인자와 수용 장부, 전송 시드를 더 갖는다. MARBLE형, MOCHA형, Shi형 시험도 이 도우미를 쓴다.
"""
import numpy as np

from sim2d import comm as _comm
from sim2d.component_maps import _CAP_ENDPOINT
from sim2d.faults import AgentStatus
from sim2d_gen3.env import Gen3Env
from sim2d_gen3.link_model import LinkState
from sim2d_gen3.link_profiles import get_profile
from sim2d_gen3.share import make_policy
from sim2d_gen3.transport import ProtocolConfig, RealisticTransport

UNKNOWN, FREE, OCC = 0, 1, -1
H = W = 64
DT = 1.0
ACTIVE, SHUT = int(AgentStatus.ACTIVE), int(AgentStatus.SHUTDOWN)
CAPS = {ACTIVE: (True, True, True, True, True), SHUT: (False, False, False, False, False)}


class BaselineFake:
    UNKNOWN, FREE, OCCUPIED = UNKNOWN, FREE, OCC
    # [Gen.3.7] 실제 환경의 도착 반영, 콜백 집행, 발행 경로를 그대로 쓴다(계약 C1, C4: 콜백 송신 차단, 능력 집행, 전송 ACK 금지).
    _gen3_apply_delivered = Gen3Env._gen3_apply_delivered
    _gen3_policy_callback = Gen3Env._gen3_policy_callback
    _gen3_enqueue = Gen3Env._gen3_enqueue

    def __init__(self, n, policy="delta_crdt", protocol="e2e_message_arq", encoding="compact", ack_timeout_s=2.0,
                 max_retries=3, rate=1e5, queue_discipline="fifo", seed=1, transport_seed=7, **opts):
        self.num_agents = n
        self.protocol = ProtocolConfig(protocol, ack_timeout_s=ack_timeout_s, max_retries=max_retries,
                                       encoding=encoding, queue_discipline=queue_discipline)
        self.profile = get_profile("rate1e4")
        self.link_profile = self.profile
        self.beliefs = np.zeros((n, H, W), dtype=np.int8)
        self._own_log = [[] for _ in range(n)]
        self._msg_seq = 0
        self._belief_dirty = False
        self._gen3_drop_rng = None
        self._gen3_map_drop_prob = 0.0
        self._gen3_map_drops = 0
        self._gen3_last_map_rx = np.zeros(n)
        # 능력 차단 항목(cap_blocked 등)은 환경의 도착 반영이 처음 막을 때 더한다(실제 Gen3Env는 처음부터 일곱 항목).
        self._gen3_accept = {"merged": 0, "rejected": 0, "rejected_bytes": 0}
        self._gen3_transport_seed = transport_seed
        self._transport = RealisticTransport(n, self.protocol, self.profile, seed=seed)
        self.status = np.full(n, ACTIVE)
        self.cap_override = {}                           # [Gen.3.7] 로봇 -> {능력 열 번호: bool}(능력 전환 시험용)
        self.rate = rate
        self.now = 0.0
        self.micro_step_s = DT
        self.max_travel_per_decision = 5
        self.wire_state = None
        self.agent_positions = np.array([[10 * k, 0] for k in range(n)])
        self._gen3_share = make_policy(policy, n, **opts)
        self.sent = []                                    # (message, kwargs) handed to the transport
        raw = self._transport.enqueue

        def record(message, **kw):
            self.sent.append((message, kw))
            return raw(message, **kw)
        self._transport.enqueue = record
        self.links([])

    @property
    def transport_clock_s(self):
        return self.now

    @property
    def transport(self):
        return self._transport

    @property
    def policy(self):
        return self._gen3_share

    def _ensure_transport(self):
        return self._transport

    def _capability_table(self):
        caps = np.array([CAPS[int(s)] for s in self.status], dtype=bool)
        for i, cols in self.cap_override.items():
            for col, value in cols.items():
                caps[int(i), int(col)] = bool(value)
        return caps

    def links(self, pairs, rates=None):
        n = self.num_agents
        caps = self._capability_table()
        keep = caps[:, _CAP_ENDPOINT] & (self.status != SHUT)
        rate = np.zeros((n, n))
        for k, (a, b) in enumerate(pairs):
            r = self.rate if rates is None else rates[k]
            rate[a, b] = rate[b, a] = r
        rate = np.where(keep[:, None] & keep[None, :], rate, 0.0)
        zeros = np.zeros((n, n))
        state = LinkState(self.now, zeros + 5.0, zeros.astype(int), zeros + 30.0, rate, zeros, rate > 0)
        self._transport.set_link_state(state)
        self._transport.forwarding_enabled = _comm.forward_mask(caps, n)
        self.wire_state = state

    def sense(self, i, cells, value=FREE):
        for x, y in cells:
            if self.beliefs[i, y, x] == UNKNOWN:
                self.beliefs[i, y, x] = value
                self._own_log[i].append((x, y, value))

    def open(self):
        """t = 0 열기와 같은 첫 ``enqueue``(환경의 발행 경로 ``Gen3Env._gen3_enqueue``)."""
        self._gen3_enqueue(None, self.now)

    def tick(self, seconds=DT):
        for _ in range(int(round(seconds / DT))):
            self.now = round(self.now + DT, 6)
            self._transport.advance(self.now)
            self._gen3_apply_delivered()
            self._gen3_enqueue(None, self.now)

    def known(self, i):
        return {(int(x), int(y)) for y, x in zip(*np.nonzero(self.beliefs[i] != UNKNOWN))}

    def maps_sent(self):
        return [(m, kw) for m, kw in self.sent if m.kind == _comm.MessageKind.MAP_DELTA]

    def controls_sent(self):
        return [(m, kw) for m, kw in self.sent if m.kind == _comm.MessageKind.PLAN]
