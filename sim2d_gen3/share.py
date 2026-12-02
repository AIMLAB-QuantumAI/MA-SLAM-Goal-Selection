"""지도 변화분 공유 정책(Gen.3.6).

``Gen3Env``는 정보 구조 I0에서 이웃 위치, 목표, 경로, 고장 정보를 같은 성분 안에서 즉시 공유하고 지도 칸만 패킷으로
보낸다. 이 모듈은 그 지도 칸을 **누구에게 무엇을 언제 보내는가**를 고르는 정책이다. 정책은 환경 대신 전송 계층에
메시지를 넣고(``enqueue``), 도착한 메시지 처리 뒤에 부름(``on_delivered``)을 받는다. 믿음 갱신 자체는 환경이 한다.

정책
----
``all_pairs`` (기본, 기존 동작)
    같은 성분의 모든 순서쌍 (i, j)에 i가 직접 센싱한 칸(``_own_log[i]``)을 따로 보낸다. 송신 지점 ``_sent_upto[i, j]``는
    보낼 때 앞으로 가며, 폐기된 묶음은 다시 보내지 않는다. 메시지는 보낼 때 정한 다중 홉 경로를 따라가다 중간 링크가
    끊기면 사라진다. 이 클래스는 ``Gen3Env._gen3_enqueue``에 있던 본문을 그대로 옮긴 것이며 결과가 비트 단위로 같다.

``neighbor_relay``
    정보를 **직접 연결된 이웃**에게만(1홉) 보내고 받은 칸도 다음 이웃에게 중계한다.

    * 로봇 i는 아는 칸의 로그 ``know[i]``를 가진다. 항목은 (x, y, 값, 출처)이고, 칸이 믿음에서 미지였다가 처음 채워질 때
      한 번씩 추가된다(자기 센싱이면 출처는 i, 받았으면 보낸 이웃).
    * 이웃 j마다 확인 지점 ``acked[i, j]``(로그 위치)를 둔다. 새 칸이 있으면 ``acked``부터 로그 끝까지를 한 메시지로 묶어
      j에게 보낸다. 한 메시지에 여러 출처의 칸이 섞인다(집계). j가 준 칸은 j에게 돌려보내지 않는다(되울림 방지).
    * 이웃별로 동시에 미결인 메시지는 최대 1개다(창 1). 종단 확인 응답이 있는 규약(``e2e_message_arq``,
      ``fragment_selective_repeat``)에서 ``transport.message_state(key)``가 ``"done"``이면 ``acked``를 메시지 끝으로
      옮기고, ``"exhausted"``(재전송 소진)면 ``acked``를 그대로 둔다. 다음 전송이 같은 칸을 다시 싣는 것이 되감기다.
      ``"pending"``인 동안은 그 이웃에게 새 메시지를 보내지 않는다.
    * 이웃 연결이 끊겼다가 다시 생기면 ``acked``부터 이어 보낸다(보낸 지점은 따로 두지 않고 미결 메시지만 추적한다).
    * 종단 확인 응답이 없는 규약(``hop_arq_only``, ``unreliable``)은 전달 여부를 알 수 없으므로 **낙관 모드**로 동작한다.
      보낸 즉시 ``acked``를 끝으로 옮긴다. 한계: 전달에 실패한 칸은 되감기지 않고, 그 칸을 다른 경로로 다시 받을 때까지
      해당 이웃은 모른 채 남는다.
    * 보내는 쪽은 무전 끝점이면서 저장 내보내기 능력(``can_export_storage``)이 있어야 하고, 이웃은 무전 끝점이어야 한다.
      SHUTDOWN 로봇은 링크가 끊겨 이웃이 되지 않는다. ACTUATOR_FAILED 로봇은 무전, 내보내기, 중계 능력이 남아 있으므로
      전파에 참여한다. 이웃 판정은 환경이 전송 계층에 넣은 링크 상태(``wire_state.adjacency``)의 인접행렬이다.

기록
----
``ShareStats``: 보낸 메시지 수, 되감기 횟수, 받은 칸 수, 이미 알던 칸 수(중복), 송신자 -> 수신자 쌍별 보낸 응용 바이트.
``Gen3Env``가 ``info["gen2"]["share"]``와 에피소드 요약에 넣는다.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

#: [Gen.3.7] 기존 다중 로봇 지도 공유 방법 기준선(``sim2d_gen3.share_baselines``). 이름만 여기 두고 구현은 지연 임포트한다.
BASELINE_SHARE_POLICIES = ("delta_crdt", "no_map", "marble_diff", "mocha_pull", "shi_ogm_sync")
SHARE_POLICIES = ("all_pairs", "neighbor_relay", "neighbor_relay_cap", "neighbor_relay_dedup", "neighbor_relay_prio",
                  "neighbor_relay_sync", "neighbor_relay_syncb") + BASELINE_SHARE_POLICIES
DEFAULT_SHARE = "all_pairs"

#: 종단 확인 응답이 있어 ``message_state``가 전달 여부를 알려 주는 규약.
ACKED_PROTOCOLS = ("e2e_message_arq", "fragment_selective_repeat", "tcp_like")
#: [Gen.3.7] 제안 계열(``RelayVariantPolicy``)의 지도 표현 옵션 ``representation``: 'compact'(기본, 기존 바이트), 'shi_r'(S-REP-P).
RELAY_REPRESENTATIONS = ("compact", "shi_r")


#: [Gen.3.7] 정책 콜백 단계 이름(계약 C1). ``Gen3Env``가 이 단계 동안 전송 제출을 막는다.
CALLBACK_PHASES = ("accept_map", "on_delivered", "on_other")


class ShareContractError(RuntimeError):
    """[Gen.3.7] 기준선 공유 정책이 공통 계약을 어겼다(C1 콜백 송신, 전송 ACK 생성, C4 능력 밖 발행). 환경과 공통 발행 도우미가
    **부작용 전에** 낸다. 기존 시험과의 호환을 위해 ``RuntimeError``의 하위 클래스다."""


def check_share(name: str) -> str:
    if name not in SHARE_POLICIES:
        raise ValueError(f"share policy {name!r} is unknown; choose from {SHARE_POLICIES}")
    return name


class ShareStats:
    """에피소드 누적 기록. 정책과 무관하게 같은 방식으로 센다."""

    def __init__(self) -> None:
        self.messages = 0
        self.rewinds = 0
        self.cells_sent = 0
        self.cells_received = 0
        self.cells_duplicate = 0
        self.pair_bytes: Dict[Tuple[int, int], int] = {}

    def sent(self, transport: Any, message: Any, cells: int) -> None:
        self.messages += 1
        self.cells_sent += int(cells)
        size = transport._sizes.get(transport._key(message))
        if size is not None:
            pair = (int(message.origin), int(message.receiver))
            self.pair_bytes[pair] = self.pair_bytes.get(pair, 0) + int(size)

    def received(self, total: int, added: int) -> None:
        self.cells_received += int(total)
        self.cells_duplicate += int(total) - int(added)

    def brief(self, policy: str) -> Dict[str, Any]:
        """결정 단위 info에 넣는 누적 요약."""
        return {"policy": policy, "messages": int(self.messages), "rewinds": int(self.rewinds),
                "duplicate_cells": int(self.cells_duplicate)}

    def summary(self, policy: str) -> Dict[str, Any]:
        recv = max(1, self.cells_received)
        return {"policy": policy, "messages": int(self.messages), "rewinds": int(self.rewinds),
                "cells_sent": int(self.cells_sent), "cells_received": int(self.cells_received),
                "duplicate_cells": int(self.cells_duplicate),
                "duplicate_fraction": (self.cells_duplicate / recv) if self.cells_received else 0.0,
                "max_pair_bytes_sent": int(max(self.pair_bytes.values(), default=0)),
                "pair_bytes_total": int(sum(self.pair_bytes.values()))}


class SharePolicy:
    name = ""
    #: [Gen.3.7] 계약 C1: True면 세 콜백(``accept_map``, ``on_delivered``, ``on_other``) 동안 환경이 전송 제출을 부작용 전에
    #: 막고 ``ShareContractError``를 낸다(기준선 정책).
    strict_callbacks = False
    #: [Gen.3.7] True면 환경이 에피소드 요약의 ``share.accept``에 수용 장부를 적는다(기준선 정책).
    report_accept = False
    #: [Gen.3.7] 계약 C4: True면 환경이 발행(``enqueue`` 동안의 전송 제출)과 수신(도착 반영)에서 끝점·내보내기 능력을 집행하고,
    #: 정책이 전송 ACK를 만들지 못하게 한다(기준선 정책). 기본 False면 기존 경로 그대로다.
    enforce_capabilities = False

    def __init__(self, num_agents: int, **options: Any) -> None:
        if options:
            raise ValueError(f"policy {self.name!r} takes no options, got {sorted(options)}")
        self.n = int(num_agents)
        self.stats = ShareStats()
        self.options: Dict[str, Any] = {}

    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:       # pragma: no cover - interface
        raise NotImplementedError

    def accept_map(self, env: Any, message: Any) -> bool:
        """[Gen.3.7] 계약 C3: 도착한 지도 메시지를 믿음에 병합하기 **전에** 부른다. False면 병합하지 않고 ``on_delivered``도
        부르지 않는다(수용 장부에 거부로 남는다). 기본은 True(기존 동작)."""
        return True

    def on_other(self, env: Any, message: Any) -> None:
        """지도 변화분이 아닌 메시지가 도착했을 때(요약 교환 정책만 쓴다). 기본은 무시."""

    def extra_summary(self) -> Dict[str, Any]:
        """정책 고유 기록(``gen2.share``에 더해진다). 기본은 비어 있어 기존 기록이 바뀌지 않는다."""
        return {}

    def on_delivered(self, env: Any, message: Any, added: List[Tuple[int, int, int]]) -> None:
        """도착한 지도 메시지 하나를 믿음에 반영한 직후. ``added``는 그 메시지가 새로 채운 칸 (x, y, 값)."""
        self.stats.received(len(message.payload), len(added))


class AllPairsPolicy(SharePolicy):
    """기존 동작. 본문은 ``Gen3Env._gen3_enqueue``에서 옮겼다(순서, 시퀀스 번호, 송신 지점 갱신이 같다)."""
    name = "all_pairs"

    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        from sim2d import comm as _comm
        from sim2d.component_maps import _CAP_ENDPOINT, _CAP_EXPORT
        caps = env._capability_table()
        transport = env._ensure_transport()
        endpoint = caps[:, _CAP_ENDPOINT]
        comp = comm_state.component_id
        senders = np.flatnonzero(endpoint & caps[:, _CAP_EXPORT] & (comp >= 0))
        for i in senders:
            i = int(i)
            log = env._own_log[i]
            if not log:
                continue
            for j in np.flatnonzero((comp == comp[i]) & endpoint):
                j = int(j)
                if j == i:
                    continue
                start = int(env._sent_upto[i, j])
                if start >= len(log):
                    continue
                payload = [list(entry) for entry in log[start:]]
                env._msg_seq += 1
                env._sent_upto[i, j] = len(log)
                message = _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, env._msg_seq, float(t_s), payload)
                transport.enqueue(message)
                self.stats.sent(transport, message, len(payload))


class NeighborRelayPolicy(SharePolicy):
    name = "neighbor_relay"

    def __init__(self, num_agents: int) -> None:
        super().__init__(num_agents)
        self.know: List[List[Tuple[int, int, int, int]]] = [[] for _ in range(self.n)]
        self.own_ptr = [0] * self.n
        self.acked = np.zeros((self.n, self.n), dtype=np.int64)
        #: (i, j) -> (메시지 키, 그 메시지가 덮는 로그 끝). 이웃별 미결은 최대 1개.
        self.outstanding: Dict[Tuple[int, int], Tuple[tuple, int]] = {}

    def on_delivered(self, env: Any, message: Any, added: List[Tuple[int, int, int]]) -> None:
        super().on_delivered(env, message, added)
        r, src = int(message.receiver), int(message.origin)
        self.know[r].extend((x, y, v, src) for x, y, v in added)

    def _absorb_own(self, env: Any) -> None:
        for i in range(self.n):
            log = env._own_log[i]
            p = self.own_ptr[i]
            if len(log) > p:
                self.know[i].extend((x, y, v, i) for x, y, v in log[p:])
                self.own_ptr[i] = len(log)

    def _settle(self, transport: Any) -> None:
        for pair, (key, end) in list(self.outstanding.items()):
            state = transport.message_state(key)
            if state == "pending":
                continue
            if state == "done":
                self.acked[pair] = end
            else:                                  # exhausted: acked stays, the next send carries the cells again
                self.stats.rewinds += 1
            del self.outstanding[pair]

    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        from sim2d import comm as _comm
        from sim2d.component_maps import _CAP_ENDPOINT, _CAP_EXPORT
        caps = env._capability_table()
        transport = env._ensure_transport()
        wire = env.wire_state
        endpoint, export = caps[:, _CAP_ENDPOINT], caps[:, _CAP_EXPORT]
        track = env.protocol.name in ACKED_PROTOCOLS
        self._absorb_own(env)
        self._settle(transport)
        for i in range(self.n):
            if not (endpoint[i] and export[i]):
                continue
            know = self.know[i]
            end = len(know)
            for j in np.flatnonzero(wire.adjacency[i] & endpoint):
                j = int(j)
                if j == i or (i, j) in self.outstanding:
                    continue
                start = int(self.acked[i, j])
                if start >= end:
                    continue
                payload = [[x, y, v] for x, y, v, src in know[start:end] if src != j]
                if not payload:                    # only cells j itself gave us: nothing to tell it
                    self.acked[i, j] = end
                    continue
                env._msg_seq += 1
                message = _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, env._msg_seq, float(t_s), payload)
                transport.enqueue(message)
                self.stats.sent(transport, message, len(payload))
                if track:
                    self.outstanding[(i, j)] = (transport._key(message), end)
                else:
                    self.acked[i, j] = end         # optimistic mode: no end-to-end acknowledgement to wait for


#: Defaults of the capped variants. K was chosen on the train_v2 maps (``handoff/share/tune_M2.md``), not on val_v2.
DEFAULT_CAP = 400
DEFAULT_NEAR_CELLS = 40.0
DEFAULT_BLOCK = 16                   # syncb block size; period chosen on train_v2 (handoff/share/tune_M4.md)
DEFAULT_BLOCK_PERIOD = 20.0


class RelayVariantPolicy(NeighborRelayPolicy):
    """``neighbor_relay`` with a size cap and, cumulatively, duplicate suppression and priority (Gen.3.6, M2).

    Unlike the base class this one keeps, per neighbour j, a list of **pending** log positions (cells not yet
    acknowledged by j) instead of one acknowledged position, because suppression and priority send subsets.

    * ``neighbor_relay_cap``: at most ``cap`` cells per message, oldest first, window of one. Exhausted messages leave
      their cells pending (rewind). With ``cap=None`` the behaviour equals ``neighbor_relay``.
    * ``neighbor_relay_dedup``: (a) ``has[(i, j)]`` is what i knows that j already has: every cell j sent to i (also the
      ones i already knew) and every cell of a message to j that was acknowledged. Those cells are not sent to j. (b)
      triangle suppression: a cell that i received from neighbour A is not relayed to neighbour C when A and C are
      estimated to be neighbours of each other, because A sends it to C itself. The estimate uses only information I0
      allows: the positions of A and C (shared inside a component) and i's own measured link distances (its own row of
      the link distance matrix; the farthest of its current links is the range estimate). The A-C entry of the link
      matrix or the adjacency is never read. Because the estimate can be wrong (walls, shadowing) and i cannot observe
      whether A reached C, a suppressed cell is relayed anyway once it has been held ``hold_s`` seconds (default: the
      protocol's acknowledgement timeout). That fallback stands in for "A->C was exhausted": no transport outcome of
      other robots is read.
    * ``neighbor_relay_prio``: among the pending cells of a neighbour the cap keeps cells within ``near_cells`` of the
      neighbour's position (I0) first, then the most recent ones. The neighbour's frontier is approximated by its
      position because i does not know j's belief.
    """

    def __init__(self, num_agents: int, cap: Optional[int] = DEFAULT_CAP, dedup: bool = False, prio: bool = False,
                 near_cells: float = DEFAULT_NEAR_CELLS, hold_s: Optional[float] = None,
                 i0_positions: bool = True, position_receive_prob: float = 1.0, sort_cells: bool = False,
                 representation: str = "compact") -> None:
        super().__init__(num_agents)
        self.cap, self.dedup, self.prio = (None if cap is None else int(cap)), bool(dedup), bool(prio)
        self.near_cells, self.hold_s = float(near_cells), hold_s
        self.options = {"cap": self.cap, "near_cells": self.near_cells, "hold_s": hold_s}
        # [Gen.3.7] 민감도 스위치(명세 13.1절). 기본값이면 기존 동작과 같고 options 기록에도 나타나지 않는다.
        #   i0_positions=False: S-I0, 삼각 억제와 이웃 근처 우선을 끈다(근처 우선 대신 최근 칸 먼저).
        #   position_receive_prob<1: S-I0b, 다른 로봇 위치를 로봇별 복사본으로 읽고 마이크로스텝마다 이 확률로만 갱신한다.
        #   sort_cells=True: S-ORD, 선택된 메시지 칸을 (y, x) 정렬해 싣는다(선택은 그대로).
        #   representation='shi_r': S-REP-P, 묶음을 Shi형 꾸러미처럼 COM3 Shi-R 표현(태그 1, 메타 태그 5 = 송신 로봇과
        #   로봇별 묶음 번호 u16)으로 싣는다. compact 인코딩 전용. 선택과 칸은 그대로이고 바이트와 해독 칸 순서만 다르다.
        self.i0_positions = bool(i0_positions)
        self.position_receive_prob = float(position_receive_prob)
        if not 0.0 < self.position_receive_prob <= 1.0:
            raise ValueError("position_receive_prob must be in (0, 1]")
        self.sort_cells = bool(sort_cells)
        if not self.i0_positions:
            self.options["i0_positions"] = False
        if self.position_receive_prob < 1.0:
            self.options["position_receive_prob"] = self.position_receive_prob
        if self.sort_cells:
            self.options["sort_cells"] = True
        if representation not in RELAY_REPRESENTATIONS:
            raise ValueError(f"representation must be one of {RELAY_REPRESENTATIONS}, got {representation!r}")
        self.representation = str(representation)
        if self.representation != "compact":
            self.options["representation"] = self.representation
            self._bundle_no = [0] * self.n                      # [Gen.3.7] S-REP-P 메타의 로봇별 묶음 번호(u16 순환)
            #: 실제로 실은 지도 표현의 수(팔 식별자 대조 ``arm.check_arm_runtime``). S-REP-P에서만 만든다.
            self.map_representations: Dict[str, int] = {}
        self._pos_view: Optional[np.ndarray] = None     # [Gen.3.7] S-I0b: [i, k, 2] 로봇 i가 아는 로봇 k의 위치(NaN = 미상)
        self._pos_rngs: Optional[List[np.random.Generator]] = None
        self.seen: Dict[Tuple[int, int], int] = {}                 # (i, j) -> log entries already queued for j
        self.pending: Dict[Tuple[int, int], List[int]] = {}        # (i, j) -> log positions not yet acknowledged
        self.has: Dict[Tuple[int, int], set] = {}                  # (i, j) -> cells j is known to have
        self.sent_idx: Dict[Tuple[int, int], List[int]] = {}       # outstanding message -> log positions it carries
        self.stamp: List[List[float]] = [[] for _ in range(self.n)]  # arrival time of each log entry

    # --- log ---
    def _absorb_own(self, env: Any) -> None:
        for i in range(self.n):
            log = env._own_log[i]
            p = self.own_ptr[i]
            if len(log) > p:
                self.know[i].extend((x, y, v, i) for x, y, v in log[p:])
                self.stamp[i].extend([env.transport_clock_s] * (len(log) - p))
                self.own_ptr[i] = len(log)

    def on_delivered(self, env: Any, message: Any, added: List[Tuple[int, int, int]]) -> None:
        SharePolicy.on_delivered(self, env, message, added)
        r, src = int(message.receiver), int(message.origin)
        self.know[r].extend((x, y, v, src) for x, y, v in added)
        self.stamp[r].extend([env.transport_clock_s] * len(added))
        if self.dedup:                                           # src has every cell it sent, whether or not r knew it
            self.has.setdefault((r, src), set()).update((x << 16) | y for x, y, _ in message.payload)

    def _settle(self, transport: Any) -> None:
        for pair, (key, _end) in list(self.outstanding.items()):
            state = transport.message_state(key)
            if state == "pending":
                continue
            idx = self.sent_idx.pop(pair)
            if state == "done":
                self._acknowledge(pair, idx)
            else:
                self.stats.rewinds += 1                          # the positions stay pending and go out again
            del self.outstanding[pair]

    def _acknowledge(self, pair: Tuple[int, int], idx: List[int]) -> None:
        gone = set(idx)
        self.pending[pair] = [p for p in self.pending.get(pair, []) if p not in gone]
        if self.dedup:
            know = self.know[pair[0]]
            self.has.setdefault(pair, set()).update((know[p][0] << 16) | know[p][1] for p in idx)

    # --- selection ---
    def _dropped(self, pair: Tuple[int, int], positions: List[int]) -> None:
        """Hook: pending positions removed because the neighbour is known to have the cell."""

    def _queue_new(self, i: int, j: int) -> None:
        pair = (i, j)
        know = self.know[i]
        start = self.seen.get(pair, 0)
        if start < len(know):
            self.pending.setdefault(pair, []).extend(p for p in range(start, len(know)) if know[p][3] != j)
            self.seen[pair] = len(know)

    def _update_position_view(self, env: Any, comm_state: Any) -> None:
        """[Gen.3.7] S-I0b: 같은 성분의 다른 로봇 위치를 마이크로스텝마다 확률 ``position_receive_prob``로만 복사한다. 첫 표본 전은
        NaN(위치 미상)이며 정답 위치를 대신 읽지 않는다. 난수는 로봇별 독립 생성기(전송 난수와 분리)."""
        n = self.n
        if self._pos_view is None:
            self._pos_view = np.full((n, n, 2), np.nan)
            seed = int(getattr(env, "_gen3_transport_seed", 0))
            self._pos_rngs = [np.random.default_rng([seed, 0x10, i]) for i in range(n)]
        pos = np.asarray(env.agent_positions, dtype=np.float64)
        if comm_state is not None:
            comp = np.asarray(comm_state.component_id)
        else:
            from sim2d_gen3.share_baselines.common import components_of
            comp = components_of(np.asarray(env.wire_state.adjacency, dtype=bool))
        for i in range(n):
            draws = self._pos_rngs[i].random(n)
            for k in range(n):
                if k == i:
                    self._pos_view[i, k] = pos[i]
                elif comp[i] >= 0 and comp[k] == comp[i] and draws[k] < self.position_receive_prob:
                    self._pos_view[i, k] = pos[k]

    @staticmethod
    def _near_estimate(env: Any, i: int, nbrs: np.ndarray, positions: Optional[np.ndarray] = None):
        """Estimated neighbour relation among i's neighbours (I0 information only, see the class docstring).
        [Gen.3.7] ``positions``(S-I0b의 로봇 i 복사본)를 주면 그 위치를 쓴다(NaN 위치의 쌍은 이웃이 아닌 것으로 본다)."""
        pos = (np.asarray(env.agent_positions, dtype=np.float64) if positions is None else positions)[nbrs]
        cell = float(env.link_profile.cell_size_m)
        reach = float(np.max(env.wire_state.dist_m[i, nbrs]))      # i's own measured link distances
        d = np.hypot(pos[:, None, 0] - pos[None, :, 0], pos[:, None, 1] - pos[None, :, 1]) * cell
        return {int(a): k for k, a in enumerate(nbrs)}, d <= reach

    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        from sim2d import comm as _comm
        from sim2d.component_maps import _CAP_ENDPOINT, _CAP_EXPORT
        caps = env._capability_table()
        transport = env._ensure_transport()
        wire = env.wire_state
        endpoint, export = caps[:, _CAP_ENDPOINT], caps[:, _CAP_EXPORT]
        track = env.protocol.name in ACKED_PROTOCOLS
        hold = float(env.protocol.ack_timeout_s) if self.hold_s is None else float(self.hold_s)
        self._absorb_own(env)
        self._settle(transport)
        pos = np.asarray(env.agent_positions)
        lossy = self.position_receive_prob < 1.0                   # [Gen.3.7] S-I0b(기본 꺼짐)
        if lossy:
            self._update_position_view(env, comm_state)
        for i in range(self.n):
            if not (endpoint[i] and export[i]):
                continue
            nbrs = np.flatnonzero(wire.adjacency[i] & endpoint)
            if nbrs.size == 0:
                continue
            index, near = (self._near_estimate(env, i, nbrs, self._pos_view[i] if lossy else None)
                           if (self.dedup and self.i0_positions) else (None, None))
            know, stamp = self.know[i], self.stamp[i]
            for j in nbrs:
                j = int(j)
                pair = (i, j)
                if pair in self.outstanding:
                    continue
                self._queue_new(i, j)
                pend = self.pending.get(pair)
                if not pend:
                    continue
                has = self.has.get(pair) if self.dedup else None
                cand, drop = [], []
                for p in pend:
                    x, y, _v, src = know[p]
                    if has is not None and ((x << 16) | y) in has:
                        drop.append(p)                           # j already has it
                        continue
                    if (index is not None and src != i and src in index and near[index[src], index[j]]
                            and t_s - stamp[p] < hold):
                        continue                                  # triangle: src is expected to tell j itself
                    cand.append(p)
                if drop:
                    self._dropped(pair, drop)
                    gone = set(drop)
                    self.pending[pair] = [p for p in pend if p not in gone]
                if not cand:
                    continue
                if self.cap is not None and len(cand) > self.cap:
                    if self.prio:
                        pj = self._pos_view[i, j] if lossy else pos[j]
                        px, py = float(pj[0]), float(pj[1])
                        if not self.i0_positions or (lossy and not (np.isfinite(px) and np.isfinite(py))):
                            cand.sort(key=lambda p: -p)          # [Gen.3.7] S-I0, 위치 미상: 최근 칸 먼저
                        else:
                            r2 = self.near_cells ** 2
                            cand.sort(key=lambda p: ((know[p][0] - px) ** 2 + (know[p][1] - py) ** 2 > r2, -p))
                    cand = cand[: self.cap]
                payload = [[know[p][0], know[p][1], know[p][2]] for p in cand]
                if self.sort_cells:                                  # [Gen.3.7] S-ORD: 선택 뒤 칸 순서만 바꾼다
                    payload.sort(key=lambda c: (c[1], c[0]))
                env._msg_seq += 1
                message = _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, env._msg_seq, float(t_s), payload)
                if self.representation == "compact":
                    transport.enqueue(message)
                else:
                    self._enqueue_shi_r(env, transport, message, i)
                self.stats.sent(transport, message, len(payload))
                if track:
                    self.outstanding[pair] = (transport._key(message), 0)
                    self.sent_idx[pair] = cand
                else:
                    self._acknowledge(pair, cand)


    def _enqueue_shi_r(self, env: Any, transport: Any, message: Any, i: int) -> None:
        """[Gen.3.7] S-REP-P: Shi-R 표현으로 싣는다(명세 13.1절, 9.4절 부호기, 20.1절 메타 태그 5)."""
        from .share_baselines.common import pack_meta
        from .transport import COM3_REPR_SHI_R
        if env.protocol.encoding != "compact":
            raise ValueError("representation='shi_r' (S-REP-P) needs the compact encoding (COM3, spec 20.1)")
        meta = pack_meta("shi_package", int(i), self._bundle_no[i] % 65536)
        self._bundle_no[i] += 1
        transport.enqueue(message, meta=meta, representation=COM3_REPR_SHI_R)
        self.map_representations["com3:1"] = self.map_representations.get("com3:1", 0) + 1


class SyncRelayPolicy(RelayVariantPolicy):
    """``neighbor_relay_prio`` plus periodic summary exchange (Gen.3.6, M3, S4).

    Each robot i sends neighbour j a **summary**: a bit map of the cells i knows (belief != UNKNOWN) at the send time,
    ``ceil(H*W/8)`` bytes packed with ``numpy.packbits``, carried in an ordinary transport message (kind ``PLAN``, which
    the sealed enum offers and nothing else in gen3 uses; the canonical JSON envelope carries the bytes base64-coded,
    about 4/3 of the raw size). The message goes through the same queues, links, retransmissions and byte ledger as map
    cells and is only effective when it arrives. When j receives it, j adds the summarised cells to ``has[(j, i)]``
    (union only: the map is a snapshot of the send time, so cells i learnt later are simply not in it) and stops
    offering i those cells. A summary that is exhausted is not rewound: the next period sends a fresh one.

    When: immediately when a neighbour appears or reappears (link new or restored), otherwise every ``sync_period``
    decisions, and then only if i knows more cells than at its previous summary to that neighbour.

    I0: the summary reaches j only as a packet. Nobody reads another robot's belief. The sender reads its own belief,
    the receiver reads the packet it was given. Everything else is as in ``neighbor_relay_prio``.
    """

    SUMMARY_KIND = 3                                            # MessageKind.PLAN

    def __init__(self, num_agents: int, sync_period: float = 40.0, **kw: Any) -> None:
        kw.setdefault("dedup", True)
        kw.setdefault("prio", True)
        super().__init__(num_agents, **kw)
        self.sync_period = float(sync_period)
        self.options["sync_period"] = self.sync_period
        self.sync_messages = self.sync_bytes = self.sync_corrections = 0
        self.has_sync: Dict[Tuple[int, int], set] = {}
        self.sync_out: Dict[Tuple[int, int], tuple] = {}         # (i, j) -> key of the summary in flight
        self.last_sync_t: Dict[Tuple[int, int], float] = {}
        self.last_sync_known: Dict[Tuple[int, int], int] = {}
        self.was_neighbour: set = set()

    def extra_summary(self) -> Dict[str, Any]:
        return {"sync_messages": int(self.sync_messages), "sync_bytes": int(self.sync_bytes),
                "sync_corrections": int(self.sync_corrections)}

    def _dropped(self, pair: Tuple[int, int], positions: List[int]) -> None:
        mine = self.has_sync.get(pair)
        if mine:
            know = self.know[pair[0]]
            self.sync_corrections += sum(1 for p in positions if ((know[p][0] << 16) | know[p][1]) in mine)

    def on_other(self, env: Any, message: Any) -> None:
        if int(message.kind) != self.SUMMARY_KIND or not isinstance(message.payload, dict) or "s" not in message.payload:
            return
        import base64
        j, i = int(message.receiver), int(message.origin)       # j learns which cells i had
        h, w = int(message.payload["h"]), int(message.payload["w"])
        bits = np.unpackbits(np.frombuffer(base64.b64decode(message.payload["s"]), dtype=np.uint8))[: h * w]
        ys, xs = np.divmod(np.flatnonzero(bits), w)
        keys = set(((xs << 16) | ys).tolist())
        has = self.has.setdefault((j, i), set())
        fresh = keys - has
        self.has_sync.setdefault((j, i), set()).update(fresh)
        has |= fresh                                             # union only

    def _summary_payload(self, env: Any, i: int) -> Dict[str, Any]:
        import base64
        belief = env.beliefs[i]
        packed = np.packbits((belief != env.UNKNOWN).ravel())
        return {"h": int(belief.shape[0]), "w": int(belief.shape[1]),
                "s": base64.b64encode(packed.tobytes()).decode("ascii")}

    def _send_summary(self, env: Any, i: int, j: int, t_s: float, known: int) -> None:
        from sim2d import comm as _comm
        payload = self._summary_payload(env, i)
        transport = env._ensure_transport()
        env._msg_seq += 1
        message = _comm.Message(_comm.MessageKind(self.SUMMARY_KIND), i, i, j, env._msg_seq, float(t_s), payload)
        transport.enqueue(message)
        key = transport._key(message)
        size = int(transport._sizes.get(key, 0))
        self.sync_messages += 1
        self.sync_bytes += size
        self.stats.pair_bytes[(i, j)] = self.stats.pair_bytes.get((i, j), 0) + size
        self.last_sync_t[(i, j)] = float(t_s)
        self.last_sync_known[(i, j)] = known
        if env.protocol.name in ACKED_PROTOCOLS:
            self.sync_out[(i, j)] = key

    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        from sim2d.component_maps import _CAP_ENDPOINT, _CAP_EXPORT
        super().enqueue(env, comm_state, t_s)
        if self.sync_period <= 0:                               # 0 switches the summaries off (equals neighbor_relay_prio)
            return
        transport = env._ensure_transport()
        for pair, key in list(self.sync_out.items()):
            if transport.message_state(key) != "pending":
                del self.sync_out[pair]                          # done, or exhausted (not rewound)
        caps = env._capability_table()
        endpoint, export = caps[:, _CAP_ENDPOINT], caps[:, _CAP_EXPORT]
        period_s = self.sync_period * int(getattr(env, "max_travel_per_decision", 1)) * float(
            getattr(env, "micro_step_s", 1.0))
        now_nbrs = set()
        for i in range(self.n):
            if not (endpoint[i] and export[i]):
                continue
            nbrs = np.flatnonzero(env.wire_state.adjacency[i] & endpoint)
            if nbrs.size == 0:
                continue
            known = int(np.count_nonzero(env.beliefs[i] != env.UNKNOWN))
            for j in nbrs:
                j = int(j)
                pair = (i, j)
                now_nbrs.add(pair)
                if pair in self.sync_out:
                    continue
                fresh_link = pair not in self.was_neighbour
                due = (t_s - self.last_sync_t.get(pair, -1e18) >= period_s
                       and known > self.last_sync_known.get(pair, -1))
                if fresh_link or due:
                    self._send_summary(env, i, j, t_s, known)
        self.was_neighbour = now_nbrs


class SyncBlockPolicy(SyncRelayPolicy):
    """``neighbor_relay_syncb``: the summary of ``neighbor_relay_sync`` shrunk to a block bit map (Gen.3.6, M4).

    The map is cut into ``block`` x ``block`` cells. A block bit is 1 only when **every** cell of the block is known to the
    sender (cells outside the map count as known, so edge blocks can be complete). The bit map has ceil(H/B) x ceil(W/B)
    bits, about 1/B^2 of the cell bit map, packed with ``numpy.packbits`` and base64-coded in the JSON envelope of an
    ordinary transport message, like the cell summary. The receiver adds only the cells of complete blocks to
    ``has[(j, i)]`` (union only, partial blocks are not used). Timing (new or restored link at once, otherwise every
    ``sync_period`` decisions), no rewinding of exhausted summaries and I0 handling are those of ``SyncRelayPolicy``: the
    sender reads its own belief, the receiver reads the packet.
    """

    def __init__(self, num_agents: int, block: int = DEFAULT_BLOCK, sync_period: float = DEFAULT_BLOCK_PERIOD,
                 **kw: Any) -> None:
        super().__init__(num_agents, sync_period=sync_period, **kw)
        self.block = int(block)
        if self.block < 1:
            raise ValueError("block must be >= 1")
        self.options["block"] = self.block

    def _summary_payload(self, env: Any, i: int) -> Dict[str, Any]:
        import base64
        known = np.asarray(env.beliefs[i]) != env.UNKNOWN
        h, w = known.shape
        b = self.block
        gh, gw = -(-h // b), -(-w // b)
        padded = np.ones((gh * b, gw * b), dtype=bool)
        padded[:h, :w] = known
        full = padded.reshape(gh, b, gw, b).all(axis=(1, 3))
        return {"h": int(h), "w": int(w), "b": b,
                "s": base64.b64encode(np.packbits(full.ravel()).tobytes()).decode("ascii")}

    def on_other(self, env: Any, message: Any) -> None:
        if int(message.kind) != self.SUMMARY_KIND or not isinstance(message.payload, dict) or "b" not in message.payload:
            return
        import base64
        j, i = int(message.receiver), int(message.origin)
        h, w, b = (int(message.payload[k]) for k in ("h", "w", "b"))
        gh, gw = -(-h // b), -(-w // b)
        bits = np.unpackbits(np.frombuffer(base64.b64decode(message.payload["s"]), dtype=np.uint8))[: gh * gw]
        cells = np.kron(bits.reshape(gh, gw), np.ones((b, b), dtype=np.uint8))[:h, :w]
        ys, xs = np.nonzero(cells)
        keys = set(((xs << 16) | ys).tolist())
        has = self.has.setdefault((j, i), set())
        fresh = keys - has
        self.has_sync.setdefault((j, i), set()).update(fresh)
        has |= fresh                                             # union only


def _variant(**kw):
    return lambda n, **opts: RelayVariantPolicy(n, **{**kw, **opts})


_POLICIES = {"all_pairs": AllPairsPolicy, "neighbor_relay": NeighborRelayPolicy,
             "neighbor_relay_cap": _variant(),
             "neighbor_relay_dedup": _variant(dedup=True),
             "neighbor_relay_prio": _variant(dedup=True, prio=True),
             "neighbor_relay_sync": lambda n, **opts: SyncRelayPolicy(n, **opts),
             "neighbor_relay_syncb": lambda n, **opts: SyncBlockPolicy(n, **opts)}


def make_policy(name: str, num_agents: int, **options: Any) -> SharePolicy:
    if check_share(name) in BASELINE_SHARE_POLICIES:     # [Gen.3.7] 기준선은 지연 임포트(순환 의존 방지)
        from .share_baselines import make_baseline
        return make_baseline(name, num_agents, **options)
    policy = _POLICIES[name](num_agents, **options)
    policy.name = name
    return policy


#: [Gen.3.7] 기존 정책의 옵션 형(명세 C2). 값은 (형, 허용 None 여부). 평가 하니스는 기존 정책에 대해 이전과 같은 형 변환
#: (``cap``만 정수, 나머지는 실수)을 쓰므로 이 표는 검증에만 쓴다.
_LEGACY_OPTION_TYPES: Dict[str, Dict[str, tuple]] = {
    "neighbor_relay_cap": {"cap": (int, True), "near_cells": (float, False), "hold_s": (float, True)},
    "neighbor_relay_dedup": {"cap": (int, True), "near_cells": (float, False), "hold_s": (float, True)},
    "neighbor_relay_prio": {"cap": (int, True), "near_cells": (float, False), "hold_s": (float, True)},
    "neighbor_relay_sync": {"cap": (int, True), "near_cells": (float, False), "hold_s": (float, True),
                            "sync_period": (float, False)},
    "neighbor_relay_syncb": {"cap": (int, True), "near_cells": (float, False), "hold_s": (float, True),
                             "sync_period": (float, False), "block": (int, False)},
}
for _n in _LEGACY_OPTION_TYPES:
    _LEGACY_OPTION_TYPES[_n].update({"i0_positions": (bool, False), "position_receive_prob": (float, False),
                                     "sort_cells": (bool, False), "representation": (str, False)})
#: [Gen.3.7] 기존 정책의 열거 옵션이 받는 값(``validate_options``가 대조). 스키마 표는 (형, None 허용) 쌍을 유지한다.
_LEGACY_OPTION_CHOICES: Dict[str, tuple] = {"representation": RELAY_REPRESENTATIONS}


def option_schema(name: str) -> Dict[str, Any]:
    """[Gen.3.7] 정책 ``name``의 옵션 스키마. 기준선은 정책 클래스의 ``OPTION_SCHEMA``(이름 -> ``OptionSpec``), 기존 정책은
    ``_LEGACY_OPTION_TYPES``. 옵션이 없는 정책은 빈 사전."""
    check_share(name)
    if name in BASELINE_SHARE_POLICIES:
        from .share_baselines import policy_class
        return dict(policy_class(name).OPTION_SCHEMA)
    return dict(_LEGACY_OPTION_TYPES.get(name, {}))


def requires_raw_obs(name: str, options: Optional[Dict[str, Any]]) -> bool:
    """[Gen.3.7] 이 공유 설정이 원시 관측 기록(``Gen3Env(raw_obs=True)``의 ``raw_log``, 명세 4.2절 S-OBS)을 자료원으로 읽는가.
    기준선은 정책 클래스의 선언(``BaselinePolicy.requires_raw_obs``), 기존 정책은 읽지 않는다."""
    if check_share(name) in BASELINE_SHARE_POLICIES:
        from .share_baselines import policy_class
        return bool(policy_class(name).requires_raw_obs(validate_options(name, dict(options or {}))))
    return False


def validate_options(name: str, options: Dict[str, Any]) -> Dict[str, Any]:
    """[Gen.3.7] 옵션을 스키마로 검사하고 정규화한 사전을 돌려준다(키 정렬). 모르는 키, 형이나 범위가 틀린 값은 ``ValueError``.

    정책 옵션의 **유일한 정규화 경로**다(명세 C2, 감사 A-I1 B3). 평가 하니스의 ``--share-opts``(문자열), 조건(``levels``),
    계획, 팔 식별자가 모두 이 함수의 반환값을 쓴다. 형 규칙: 불은 ``bool``(문자열은 true/false/1/0), 정수는 ``int``(정수인
    실수와 문자열 허용, 불 거부), 실수는 유한 ``float``(불 거부), 열거는 정해진 문자열. 기존 정책의 ``None`` 허용 옵션은
    ``None`` 또는 문자열 none."""
    schema = option_schema(name)
    if name in BASELINE_SHARE_POLICIES:
        from .share_baselines import normalize_options
        return normalize_options(name, schema, options)
    unknown = sorted(set(options) - set(schema))
    if unknown:
        raise ValueError(f"policy {name!r} does not take options {unknown}; known: {sorted(schema)}")
    out = {}
    for k in sorted(options):
        typ, nullable = schema[k]
        v = options[k]
        if nullable and (v is None or (isinstance(v, str) and v.strip().lower() == "none")):
            out[k] = None
            continue
        try:
            if typ is bool:
                if isinstance(v, str) and v.strip().lower() in ("true", "false", "1", "0"):
                    out[k] = v.strip().lower() in ("true", "1")
                elif isinstance(v, (bool, np.bool_)):
                    out[k] = bool(v)
                else:
                    raise ValueError
            elif typ is int:
                if isinstance(v, (bool, np.bool_)) or not float(v).is_integer():
                    raise ValueError
                out[k] = int(float(v))
            elif typ is str:
                if not isinstance(v, str) or v not in _LEGACY_OPTION_CHOICES.get(k, (v,)):
                    raise ValueError
                out[k] = v
            else:
                if isinstance(v, (bool, np.bool_)):
                    raise ValueError
                out[k] = float(v)
                if not np.isfinite(out[k]):
                    raise ValueError
        except (TypeError, ValueError, OverflowError):
            choices = f" in {_LEGACY_OPTION_CHOICES[k]}" if k in _LEGACY_OPTION_CHOICES else ""
            raise ValueError(f"option {k!r} of {name!r} must be {typ.__name__}{choices}"
                             f"{' or None' if nullable else ''}, got {v!r}") from None
    return out
