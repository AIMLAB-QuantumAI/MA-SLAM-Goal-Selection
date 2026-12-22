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

``hybrid_rah`` ([Gen.3.7] S3 제안, ``HybridRahPolicy``)
    로봇마다 자기가 아는 값만으로 국소 부하 비 ρ̂를 계산해 중계 모드(``neighbor_relay_syncb``의 선택 규칙)와 직접 모드(자기
    칸을 같은 성분의 구성원에게 직접 보내고 확인 장부로 되감는 방식)를 히스테리시스로 전환한다. 두 모드 모두 이웃별 창, 늦은
    묶음 관문, 정지 상한과 포기, 적응 타이머, 보류 시간 분리(설계 A)를 쓴다. 명세
    ``docs/research/proposal/20261202_s3_hybrid_spec.md``.

기록
----
``ShareStats``: 보낸 메시지 수, 되감기 횟수, 받은 칸 수, 이미 알던 칸 수(중복), 송신자 -> 수신자 쌍별 보낸 응용 바이트.
``Gen3Env``가 ``info["gen2"]["share"]``와 에피소드 요약에 넣는다.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .rah_modules import RHO_BINS, ByteBudget, LossSwitch, ReachAdmit, rho_bin

#: [Gen.3.7] 기존 다중 로봇 지도 공유 방법 기준선(``sim2d_gen3.share_baselines``). 이름만 여기 두고 구현은 지연 임포트한다.
BASELINE_SHARE_POLICIES = ("delta_crdt", "no_map", "marble_diff", "mocha_pull", "shi_ogm_sync")
#: [Gen.3.7] S3 제안 정책(용량 적응 하이브리드, 명세 `docs/research/proposal/20261202_s3_hybrid_spec.md`). 기준선 등록부가
#: 아니라 이 모듈의 ``HybridRahPolicy``다.
HYBRID_SHARE = "hybrid_rah"
#: [S5] ``HybridRahPolicy``의 하위 클래스인 새 기준선 세 종(KF, KT, IK, 명세 ``20261215_s5_baseline_fidelity_spec.md`` C6).
#: 기준선 등록부(``share_baselines.REGISTRY``)가 아니라 이 모듈에 직접 등록하고, 클래스는 지연 임포트한다.
S5_SHARE_POLICIES = ("kang_fallback", "kang_timer", "iknap_dist")
#: 하이브리드 계열(계약 C1, C4를 지키는 ``strict_callbacks`` 정책): S3 제안 정책과 S5의 하위 클래스 기준선.
PROPOSAL_SHARE_POLICIES = (HYBRID_SHARE,) + S5_SHARE_POLICIES
SHARE_POLICIES = ("all_pairs", "neighbor_relay", "neighbor_relay_cap", "neighbor_relay_dedup", "neighbor_relay_prio",
                  "neighbor_relay_sync", "neighbor_relay_syncb") + BASELINE_SHARE_POLICIES + PROPOSAL_SHARE_POLICIES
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


# ================================================================================================ [Gen.3.7] S3 하이브리드
#: 국소 부하 비 ρ̂의 메시지 크기를 재는 메시지(S1 판정기 ``benchmark_s1_judge.message_sizes``와 같은 메시지와 인코더).
def hybrid_message_sizes(cells: int) -> Tuple[int, int]:
    """세로로 이어진 칸 ``cells``개의 compact 지도 메시지와 그 전송 ACK의 인코딩 바이트 수(명세 5.1절 S_msg, S_ack)."""
    from sim2d.comm import Message, MessageKind, encode_message
    from .transport import encode_compact
    msg = Message(MessageKind.MAP_DELTA, 3, 3, 7, 12345, 123.0, [[100, 50 + k, 1] for k in range(int(cells))])
    ack = Message(MessageKind.ACK, 7, 7, 3, 12345, 123.0, [3, 7, int(MessageKind.MAP_DELTA), 12345, 1])
    return len(encode_compact(msg)), len(encode_message(ack))


def rho_hat_value(n_dom: float, fanout: float, rate_bps: float, mac_efficiency: float, msg_bytes: int, ack_bytes: int,
                  dt_s: float) -> float:
    """명세 5.1절 식 ρ̂ = n̂_dom x 8 x F̂ x (S_msg + S_ack) / Δt / (r̂ x η). 연산 순서는 S1 판정기 ``load_ratio``와 같다
    (수요 = 8 F (S_msg + S_ack) / Δt를 먼저 구하고 n_dom을 곱한 뒤 r x η로 나눈다)."""
    demand = 8.0 * float(fanout) * (int(msg_bytes) + int(ack_bytes)) / float(dt_s)
    return float(n_dom) * demand / (float(rate_bps) * float(mac_efficiency))


def rah_mode_start(rho: Optional[float], theta_hi: float) -> str:
    """명세 6절 시작 규칙: 첫 ``enqueue``에서 ρ̂가 정의되고 θ_hi 이상이면 'R', 아니면 'D'."""
    return "R" if (rho is not None and rho >= theta_hi) else "D"


def rah_mode_step(mode: str, since: float, rho: Optional[float], t: float, theta_hi: float, theta_lo: float,
                  dwell_s: float) -> Tuple[str, float]:
    """명세 6절 상태 기계 한 단계. ρ̂가 정의되지 않았거나 체류 시간이 지나지 않았으면 그대로, D에서 ρ̂ ≥ θ_hi면 R, R에서
    ρ̂ ≤ θ_lo면 D(전환 시각 = t), 그 밖은 그대로. 돌려주는 값은 (모드, 마지막 전환 시각)."""
    if rho is None or t - since < dwell_s:
        return mode, since
    if mode == "D" and rho >= theta_hi:
        return "R", float(t)
    if mode == "R" and rho <= theta_lo:
        return "D", float(t)
    return mode, since


def rah_serialization_s(rate_bps: float, mac_efficiency: float, s_max_bytes: int, n_domain: int) -> float:
    return 8.0 * s_max_bytes * n_domain / (rate_bps * mac_efficiency) + 1.0


def rah_stall_timer(rtt: Optional[Tuple[float, float]], kappa: float, floor_s: float, cap_s: float,
                    rate_bps: Optional[float], mac_efficiency: float, s_max_bytes: int = 1500,
                    *, n_domain: int = 1) -> float:
    """명세 10.3절의 표본 기반 타이머와 공유 채널 직렬화 대체식."""
    if rtt is not None:
        base = float(rtt[0]) + 4.0 * float(rtt[1])
    elif rate_bps is not None and rate_bps > 0:
        base = rah_serialization_s(rate_bps, mac_efficiency, s_max_bytes, n_domain)
    else:
        return float(cap_s)
    return float(min(max(float(kappa) * base, float(floor_s)), float(cap_s)))


def rah_frame_fit(n_cells: int, cap: int, mtu: int, size_of: Any, ladder: Sequence[int] = (300, 200, 100)) -> int:
    """명세 8.1절 1프레임 맞춤: 앞에서부터 ``min(k, n_cells)``칸으로 만든 메시지의 인코딩 크기(``size_of(n)``)가 MTU 이하인 첫
    k를 고른다. k는 ``cap``, 그다음 ``ladder``에서 ``cap``보다 작은 값의 순서(기본 400, 300, 200, 100). 모두 넘으면 마지막 값."""
    steps = [int(cap)] + [int(k) for k in ladder if int(k) < int(cap)]
    for k in steps:
        n = min(k, int(n_cells))
        if size_of(n) <= int(mtu):
            return n
    return min(steps[-1], int(n_cells))


class _LazyOptionSchema:
    """처음 읽을 때 한 번 만드는 클래스 속성(``share_baselines.common``의 순환 임포트 회피, 명세 11절)."""

    def __init__(self, build: Any) -> None:
        self.build, self.value = build, None

    def __get__(self, obj: Any, owner: Any) -> Dict[str, Any]:
        if self.value is None:
            self.value = self.build()
        return self.value


def _hybrid_option_schema() -> Dict[str, Any]:
    from .share_baselines.common import OptionSpec as S
    return {
        "design_a": S("bool", True),
        "mode_lock": S("str", "auto", choices=("auto", "relay", "direct")),
        "theta_hi": S("float", 0.25, lo=0.0, hi=10.0, lo_open=True),
        "theta_lo": S("float", 0.125, lo=0.0, hi=10.0, lo_open=True),
        "dwell_s": S("float", 30.0, lo=0.0, hi=600.0),
        "window": S("int", 3, lo=1, hi=8),
        "stall_floor_s": S("float", 5.0, lo=1.0, hi=60.0),
        "stall_kappa": S("float", 4.0, lo=0.0, hi=20.0, lo_open=True),
        "stall_cap_s": S("float", 30.0, lo=1.0, hi=120.0),
        "queue_limit_s": S("float", 2.0, lo=0.0, hi=60.0, lo_open=True),
        "cap": S("int", DEFAULT_CAP, lo=1, hi=38400),
        "cap_direct": S("int", 400, lo=1, hi=38400),
        "near_cells": S("float", DEFAULT_NEAR_CELLS, lo=0.0, hi=1000.0, lo_open=True),
        "block": S("int", DEFAULT_BLOCK, lo=1, hi=64),
        "sync_period": S("float", DEFAULT_BLOCK_PERIOD, lo=0.0, hi=1200.0, lo_open=True),
        "i0_positions": S("bool", True),
        "position_receive_prob": S("float", 1.0, lo=0.0, hi=1.0, lo_open=True),
        "sort_cells": S("bool", False),
        # [Gen.3.8] 모듈 L, G, B(사전등록 20261207_gen38_prereg.md 3.7절)
        "mod_loss": S("str", "off", choices=MODULE_STATES),
        "mod_reach": S("str", "off", choices=MODULE_STATES),
        "mod_budget": S("str", "off", choices=MODULE_STATES),
        "loss_phi_hi": S("float", 0.15, lo=0.0, hi=1.0, lo_open=True),
        "loss_window": S("int", 40, lo=5, hi=200),
        "loss_min_n": S("int", 20, lo=1, hi=200),
        "loss_rho_max": S("float", 0.05, lo=0.0, hi=1.0),
        "loss_psi_lo": S("float", 0.10, lo=0.0, hi=1.0),
        "loss_unlatch": S("bool", True),
        "loss_q_window_s": S("float", 60.0, lo=0.0, hi=600.0, lo_open=True),
        "loss_q_min_n": S("int", 8, lo=1, hi=1000),
        "reach_kappa_min": S("float", 1.0, lo=0.0, hi=1.0, lo_open=True),
        "budget_beta": S("float", 1.15, lo=1.0, hi=3.0),
        "budget_burst_bytes": S("int", 1000, lo=0, hi=100000),
        # [Gen.3.10] S6 중계 범위(설계 초안 2절). 'all'은 기존 R 송신, 'origin'은 P6, 'split'은 P6s, 'own'은 기제 제거
        # P6a(출처 걸러내기 없이 자기 칸만 D). scope_relay_first는 'origin'·'own'에서 중계를 D보다 먼저 보낸다(감사 M1).
        "relay_scope": S("str", "all", choices=RELAY_SCOPES),
        "scope_relay_first": S("bool", False),
        # [Gen.3.10] 'split'(P6s)의 팀 전체 판정 문턱: 자기 성분 구성원 수가 ceil(frac x n) 이상이면 D. 기본 1.0은 n(팀 전체).
        # 셧다운 로봇은 어느 성분에도 들지 않아 기본값으로는 셧다운 뒤 늘 R이 된다(설계 초안 2.6절의 구멍).
        "scope_split_frac": S("float", 1.0, lo=0.0, hi=1.0, lo_open=True),
    }


#: [Gen.3.10] 규칙이 R을 고른 로봇의 송신 범위.
RELAY_SCOPES = ("all", "origin", "split", "own")
#: [Gen.3.10] 출처 장부(메타 태그 7)를 쓰는 범위.
ORIGIN_SCOPES = ("origin", "own")
#: [Gen.3.8] 모듈 상태와 모듈별 매개변수 키의 접두어.
MODULE_STATES = ("off", "shadow", "on")
_MODULE_PREFIXES = (("mod_loss", "loss_"), ("mod_reach", "reach_"), ("mod_budget", "budget_"))
_MODE_REASONS = ("lock", "loss", "reach", "start", "rho")


def _hybrid_cross_check(given: Dict[str, Any]) -> None:
    """명세 11절 교차 검사: θ_lo < θ_hi, T_lo ≤ T_hi. 한쪽만 주면 나머지는 기본값과 비교한다."""
    v = {k: spec.default for k, spec in HybridRahPolicy.OPTION_SCHEMA.items()}
    v.update(given)
    if not v["theta_lo"] < v["theta_hi"]:
        raise ValueError(f"options of {HYBRID_SHARE!r} need theta_lo < theta_hi, got {v['theta_lo']} and {v['theta_hi']}")
    if not v["stall_floor_s"] <= v["stall_cap_s"]:
        raise ValueError(f"options of {HYBRID_SHARE!r} need stall_floor_s <= stall_cap_s, got {v['stall_floor_s']} "
                         f"and {v['stall_cap_s']}")
    # [Gen.3.8] 3.1절 옵션 기록 규칙과 3.7절 교차 검사
    for module, prefix in _MODULE_PREFIXES:
        extra = sorted(k for k in given if k.startswith(prefix))
        if extra and v[module] == "off":
            raise ValueError(f"options of {HYBRID_SHARE!r}: {extra} need {module} to be shadow or on")
    if v["mod_reach"] == "on" and not v["design_a"]:
        raise ValueError(f"options of {HYBRID_SHARE!r}: mod_reach=on needs design_a")
    if not v["loss_min_n"] <= v["loss_window"]:
        raise ValueError(f"options of {HYBRID_SHARE!r} need loss_min_n <= loss_window, got {v['loss_min_n']} and "
                         f"{v['loss_window']}")
    # [Gen.3.10] 중계 범위는 규칙이 R을 고를 때만 쓰인다(직접 고정과 함께 주면 아무 일도 하지 않는 설정이다).
    if v["relay_scope"] != "all" and v["mode_lock"] == "direct":
        raise ValueError(f"options of {HYBRID_SHARE!r}: relay_scope={v['relay_scope']!r} needs mode_lock auto or relay")
    if v["scope_relay_first"] and v["relay_scope"] not in ORIGIN_SCOPES:
        raise ValueError(f"options of {HYBRID_SHARE!r}: scope_relay_first needs relay_scope in {ORIGIN_SCOPES}")
    if "scope_split_frac" in given and v["relay_scope"] != "split":
        raise ValueError(f"options of {HYBRID_SHARE!r}: scope_split_frac needs relay_scope 'split'")


def s5_base_option_schema() -> Dict[str, Any]:
    """[S5] 새 기준선 세 종의 공통 옵션 스키마(명세 C2): 하이브리드 스키마에서 모듈(``mod_*``, ``loss_*``, ``reach_*``,
    ``budget_*``), 문턱(``theta_*``), ``dwell_s``, ``mode_lock``을 뺀 사본. 하위 클래스가 새 키를 더한다."""
    drop = ("mod_", "loss_", "reach_", "budget_", "theta_")
    # [Gen.3.10] 중계 범위 키(relay_scope, scope_*)도 뺀다(새 기준선의 스키마와 옵션 기록은 Gen.3.9와 같다).
    drop = drop + ("scope_",)
    return {k: v for k, v in HybridRahPolicy.OPTION_SCHEMA.items()
            if not k.startswith(drop) and k not in ("dwell_s", "mode_lock", "relay_scope")}


def s5_common_cross_check(policy: str, given: Dict[str, Any]) -> None:
    """[S5] 공통 교차 검사: ``stall_floor_s <= stall_cap_s``(하이브리드와 같은 규칙, 한쪽만 주면 기본값과 비교)."""
    base = HybridRahPolicy.OPTION_SCHEMA
    floor = given.get("stall_floor_s", base["stall_floor_s"].default)
    cap = given.get("stall_cap_s", base["stall_cap_s"].default)
    if not floor <= cap:
        raise ValueError(f"options of {policy!r} need stall_floor_s <= stall_cap_s, got {floor} and {cap}")


class HybridRahPolicy(SyncBlockPolicy):
    """``hybrid_rah``: 용량 적응 하이브리드(설계 B)와 이웃별 창(설계 A). 명세 `docs/research/proposal/20261202_s3_hybrid_spec.md`.

    한 번의 ``enqueue``(명세 3절): 자기 센싱 칸 흡수 → 위치 수신 복사본·로봇별 국소 부하 비 ρ̂(B2)와 모드 상태 기계(B3) →
    두 모드의 미결 지도 메시지 정산(``done``이면 확인, ``exhausted``면 되감기)과 정지 검사(A2) → 지도 송신(R 모드는
    1홉 이웃에게 ``neighbor_relay_syncb``의 선택 규칙, D 모드는 같은 성분 구성원에게 자기 센싱 칸만) → 블록
    요약(R은 이웃, D는 구성원). 콜백은 장부만 바꾼다(``strict_callbacks``). 능력은 ``enforce_capabilities``로 환경이 집행하고
    정책도 보내기 전에 ``BaselinePolicy.can_send_map``으로 확인한다. direct 경로는 쓰지 않는다.

    장부(B5): ``has[(i, j)]``(j가 가졌다고 i가 아는 칸)는 두 모드가 공유한다. 대기 목록은 모드별이다. ``pending[(i, j)]``(지식
    로그 위치, 1홉 이웃, 상속)와 ``pending_D[(i, j)]``(자기 로그 위치, 구성원). 미결은 ``out_R``, ``out_D``(쌍마다 (전송 키, 실린
    위치, 제출 시각)의 목록, 최대 W개, 실린 위치는 서로소).

    정보 경계(I0): ρ̂와 타이머는 자기 링크 행(``wire_state``의 i 행), 성분 소속과 구성원 위치, 무전 설정 상수, 자기 센서 반경,
    팀 규모, 인코더, 자기 연결의 전송 상태만 읽는다. 로봇 i를 처리하는 동안 ``self._acting = i``이며, 전송 접근자는 출발지 i의
    키와 연결에만 쓴다(``tests/gen3/test_share_hybrid.py``가 대리 객체로 확인한다).

    ``design_a=False``(제거 팔 HB): W = 1, 관문 (b)·(c)와 정지 상한 없음, 삼각 억제 보류는 규약 ACK 시간. 이때 중계 모드 고정
    (``mode_lock='relay'``)은 ``neighbor_relay_syncb``와 같은 송신을 만든다(명세 7절).
    """

    name = HYBRID_SHARE
    strict_callbacks = True
    report_accept = True
    enforce_capabilities = True
    OPTION_SCHEMA = _LazyOptionSchema(_hybrid_option_schema)
    #: 직접 모드 1프레임 맞춤의 축소 순서(명세 8.1절)와 직렬화 타이머의 프레임 크기(명세 10.3절).
    FRAME_LADDER = (300, 200, 100)
    S_MAX_BYTES = 1500
    #: [S5] 참이면 ``_update_modes``가 모드를 ``_rule_mode`` 훅에 맡긴다(KF, KT). 기본 거짓이면 갈래에 들어가지 않는다.
    RULE_MODE = False
    #: [S5] 참이면 ``_over_budget``이 보호 송신 예외를 두지 않고 직접 모드의 예산 초과가 첫 송신 칸 축소 대신 이월(``_defer_map``
    #: 뒤 ``break``)이 된다(IK-B). 기본 거짓이면 기존 동작이다.
    BUDGET_STRICT = False

    def __init__(self, num_agents: int, **options: Any) -> None:
        given = validate_options(HYBRID_SHARE, options)
        opt = {k: spec.default for k, spec in self.OPTION_SCHEMA.items()}
        opt.update(given)
        super().__init__(num_agents, block=opt["block"], sync_period=opt["sync_period"], cap=opt["cap"],
                         near_cells=opt["near_cells"], hold_s=None, i0_positions=opt["i0_positions"],
                         position_receive_prob=opt["position_receive_prob"], sort_cells=opt["sort_cells"])
        self.options = dict(given)                 # 기록에는 준 옵션만(SyncBlockPolicy가 채운 기본값을 덮는다, 명세 11절)
        self.opt = opt
        self.design_a = bool(opt["design_a"])
        self.mode_lock = str(opt["mode_lock"])
        self.window = int(opt["window"]) if self.design_a else 1
        self.cap_direct = int(opt["cap_direct"])
        self.mode: List[str] = []                  # 로봇별 'R' 또는 'D'(첫 enqueue에서 정한다)
        self.since: List[float] = []
        self.out_R: Dict[Tuple[int, int], List[tuple]] = {}
        self.out_D: Dict[Tuple[int, int], List[tuple]] = {}
        self.pending_D: Dict[Tuple[int, int], List[int]] = {}
        self.seen_D: Dict[Tuple[int, int], int] = {}
        self.sync_deferred: set = set()
        self._acting: Optional[int] = None
        self._last_t: Optional[float] = None
        self._rate: Dict[int, Optional[float]] = {}          # 이번 enqueue의 r̂_i(자기 링크 행)
        self._timer: Dict[Tuple[int, int], float] = {}       # 이번 enqueue의 T_stall(i, j)
        self._domains: Dict[int, int] = {}
        self._summary_cache: Dict[int, Dict[str, Any]] = {}
        self._tcp = False
        self._eta = 1.0
        self._sizes: Optional[Tuple[int, int, int]] = None   # (c, S_msg, S_ack)
        self.relay_robot_s = self.direct_robot_s = 0.0
        self.mode_switches = self.stall_abandons = 0
        self.relay_messages = self.direct_messages = 0
        self.gate_deferrals = {"connection": 0, "queue": 0, "summary": 0}
        self.rho_hat_max: Optional[float] = None
        self._init_modules()
        self._init_scope()

    def _init_scope(self) -> None:
        """[Gen.3.10] 중계 범위(S6 설계 초안 2절). 기본 'all'이면 아무 상태도 만들지 않는다.

        * 'origin'(P6): 규칙이 R을 고른 로봇은 자기 칸을 D 경로로 보내고, 출처가 자기 성분 밖인 지식 로그 칸만 1홉 이웃에게
          중계하며(메타 태그 7), 요약은 성분 구성원에게 보낸다. ``org[i]``는 ``know[i]``와 같은 길이의 출처 목록이다. 출처가
          성분 안인 대기 위치는 ``parked[(i, j)][출처]``에 두었다가 출처가 성분을 떠나면 대기 목록으로 되돌린다.
        * 'split'(P6s): 규칙이 R을 골라도 자기 성분의 구성원 수가 팀 규모 n이면 그 마이크로스텝은 D로 보낸다(감사 M4: 성분
          소속만 읽는다. 셧다운한 로봇은 어느 성분에도 들지 않으므로 그 뒤로는 R이다). ``scope_split_frac``(기본 1.0)을 주면
          문턱이 ceil(frac x n)명이 된다. 예를 들어 n 16, frac 0.9이면 15명이라 셧다운 한 대 뒤에도 남은 팀이 한 성분이면 D다.
        * 'own'(P6a, 기제 제거): 'origin'과 같되 출처가 성분 안인 칸도 중계한다(자기 칸만 D 경로). 'origin'과의 차이는 출처
          걸러내기 하나다(감사 M9).

        ``scope_relay_first``(감사 M1)가 참이면 'origin'·'own'에서 중계를 D보다 먼저 보낸다. 범위 송신의 관문 이월은 D 몫과
        중계 몫을 나누어 ``scope_gate``에 센다(합은 ``gate_deferrals``에 그대로 들어간다).
        """
        self.relay_scope = str(self.opt["relay_scope"])
        self.scope_relay_first = bool(self.opt["scope_relay_first"])
        # [Gen.3.10] 'split'의 팀 전체 판정 문턱(구성원 수). 기본 frac 1.0이면 n이라 예전 판정과 같다.
        self.scope_split_frac = float(self.opt["scope_split_frac"])
        self.split_min_members = int(math.ceil(self.scope_split_frac * self.n - 1e-9))
        self.org: Optional[List[List[int]]] = None
        self._send_mode: List[str] = []            # 이번 마이크로스텝의 송신 방식('R', 'D', 출처 인지 'O')
        self._scope_flag: List[bool] = []          # 이번 마이크로스텝에 규칙 R이지만 D와 같은 송신만 했는가
        if self.relay_scope == "all":
            return
        self.scope_direct_robot_s = 0.0
        self.scope_gate: Dict[str, Dict[str, int]] = {"D": {}, "R": {}}
        if self.relay_scope in ORIGIN_SCOPES:
            self.org = [[] for _ in range(self.n)]
            self.parked: Dict[Tuple[int, int], Dict[int, List[int]]] = {}
            self.origin_relay_cells = self.origin_relay_messages = self.origin_skipped = 0
            self.origin_meta_bytes = self.origin_unknown = self.origin_decode_errors = 0

    def _scope_summary(self) -> Dict[str, Any]:
        """[Gen.3.10] ``gen2.share.scope``(기본 'all'이면 만들지 않는다)."""
        out: Dict[str, Any] = {"relay_scope": self.relay_scope,
                               "scope_direct_robot_s": float(self.scope_direct_robot_s),
                               "scope_gate": {k: dict(sorted(v.items())) for k, v in self.scope_gate.items()}}
        if self.scope_relay_first:
            out["scope_relay_first"] = True
        if self.scope_split_frac != 1.0:                     # 기본값이면 키를 만들지 않는다(기존 행의 키 집합 보존)
            out["scope_split_frac"] = self.scope_split_frac
            out["split_min_members"] = int(self.split_min_members)
        if self.relay_scope in ORIGIN_SCOPES:
            out.update({"origin_relay_cells": int(self.origin_relay_cells),
                        "origin_relay_messages": int(self.origin_relay_messages),
                        "origin_skipped": int(self.origin_skipped), "origin_meta_bytes": int(self.origin_meta_bytes),
                        "origin_unknown": int(self.origin_unknown),
                        "origin_decode_errors": int(self.origin_decode_errors)})
        return out

    def _init_modules(self) -> None:
        """[Gen.3.8] 상태가 ``off``인 모듈은 객체를 만들지 않는다(갈고리가 아무것도 하지 않는다)."""
        opt, locked = self.opt, self.mode_lock != "auto"
        self.loss = None if opt["mod_loss"] == "off" else LossSwitch(
            self.n, opt["mod_loss"], phi_hi=opt["loss_phi_hi"], window=opt["loss_window"], min_n=opt["loss_min_n"],
            rho_max=opt["loss_rho_max"], psi_lo=opt["loss_psi_lo"], unlatch=opt["loss_unlatch"],
            q_window_s=opt["loss_q_window_s"], q_min_n=opt["loss_q_min_n"], locked=locked)
        self.reach = None if opt["mod_reach"] == "off" else ReachAdmit(
            opt["mod_reach"], kappa_min=opt["reach_kappa_min"], design_a=self.design_a, locked=locked)
        self.budget = None if opt["mod_budget"] == "off" else ByteBudget(
            self.n, opt["mod_budget"], beta=opt["budget_beta"], burst_bytes=opt["budget_burst_bytes"])
        self._modules = any(m is not None for m in (self.loss, self.reach, self.budget))
        if self.budget is not None and self.budget.acts:
            self.gate_deferrals["budget"] = 0
        self.reason: List[str] = []                # 로봇별 현재 모드의 사유(3.2절)
        self.reason_robot_s = {k: 0.0 for k in _MODE_REASONS}
        self.rho_hist = [0.0] * (RHO_BINS + 1)

    def _module_summary(self) -> Dict[str, Any]:
        """6.2절 shadow 기록(``gen2.share.modules``)."""
        out: Dict[str, Any] = {
            "states": {"L": self.opt["mod_loss"], "G": self.opt["mod_reach"], "B": self.opt["mod_budget"]},
            "robot_s_total": float(self.relay_robot_s + self.direct_robot_s),
            "reason_robot_s": {k: float(v) for k, v in self.reason_robot_s.items()},
            "rho_hist": list(self.rho_hist)}
        for name, module in (("L", self.loss), ("G", self.reach), ("B", self.budget)):
            if module is not None:
                out[name] = module.summary()
        return out

    # ------------------------------------------------------------------ 기록과 콜백
    def extra_summary(self) -> Dict[str, Any]:
        out = super().extra_summary()
        total = self.relay_robot_s + self.direct_robot_s
        out.update({"relay_robot_s": float(self.relay_robot_s), "direct_robot_s": float(self.direct_robot_s),
                    "relay_fraction": (float(self.relay_robot_s / total) if total > 0 else None),
                    "mode_switches": int(self.mode_switches), "stall_abandons": int(self.stall_abandons),
                    "relay_messages": int(self.relay_messages), "direct_messages": int(self.direct_messages),
                    "gate_deferrals": {k: int(v) for k, v in sorted(self.gate_deferrals.items())},
                    "rho_hat_max": self.rho_hat_max})
        if self._modules:
            out["modules"] = self._module_summary()
        if self.relay_scope != "all":
            out["scope"] = self._scope_summary()
        return out

    def on_delivered(self, env: Any, message: Any, added: List[Tuple[int, int, int]]) -> None:
        self._acting = int(message.receiver)
        try:
            super().on_delivered(env, message, added)
            if self.org is not None and added:
                self._record_origins(env, message, added)
        finally:
            self._acting = None

    def _record_origins(self, env: Any, message: Any, added: List[Tuple[int, int, int]]) -> None:
        """[Gen.3.10] 새로 로그에 든 칸마다 출처를 ``org[r]``에 붙인다(``know[r]``와 같은 순서). 메타가 없는 지도 메시지는
        D 메시지(출처가 자기 칸만 싣는다)이므로 출처가 ``message.origin``이다. 태그 7 메타가 있으면 구간에서 칸별 출처를
        읽는다. 같은 칸이 본문에 두 번 있으면 병합처럼 첫 칸의 출처를 쓴다. 출처를 정하지 못한 칸은 직전 송신자를 출처로
        두고 ``origin_unknown``으로 센다."""
        from .transport import COM3_ORIGIN_TAG, origin_runs
        r = int(message.receiver)
        org = self.org[r]
        transport = env._ensure_transport()
        meta = transport.delivered_meta(transport._key(message))
        if meta is None:
            org.extend([int(message.origin)] * len(added))
            return
        try:
            if meta[0] != COM3_ORIGIN_TAG:
                raise ValueError("not origin metadata")
            runs = origin_runs(meta, cells=len(message.payload), nodes=self.n)
        except ValueError:
            self.origin_decode_errors += 1
            self.origin_unknown += len(added)
            org.extend([int(message.origin)] * len(added))
            return
        first: Dict[Tuple[int, int], int] = {}
        k = 0
        for o, count in runs:
            for row in message.payload[k:k + count]:
                first.setdefault((int(row[0]), int(row[1])), int(o))
            k += count
        for x, y, _v in added:
            o = first.get((int(x), int(y)))
            if o is None:
                self.origin_unknown += 1
                o = int(message.origin)
            org.append(o)

    def on_other(self, env: Any, message: Any) -> None:
        self._acting = int(message.receiver)
        try:
            super().on_other(env, message)
        finally:
            self._acting = None

    # ------------------------------------------------------------------ B2 국소 부하 비
    def _message_sizes(self, env: Any) -> Tuple[int, int, int]:
        c = 2 * int(env.lidar_radius) + 1
        if self._sizes is None or self._sizes[0] != c:
            self._sizes = (c,) + hybrid_message_sizes(c)
        return self._sizes

    def robot_rate(self, env: Any, i: int) -> Optional[float]:
        """r̂_i: 지금 이웃 j(인접하고 속도 > 0)에 대한 자기 링크 행 ``rate_bps[i, j]``의 중앙값. 이웃이 없으면 None."""
        if i not in self._rate:
            row = np.asarray(env.wire_state.rate_bps[i], dtype=np.float64)
            adj = np.asarray(env.wire_state.adjacency[i], dtype=bool)
            nb = np.flatnonzero(adj & (row > 0))
            nb = nb[nb != i]
            self._rate[i] = float(np.median(row[nb])) if nb.size else None
        return self._rate[i]

    def _pair_rate(self, env: Any, i: int, j: int) -> Optional[float]:
        """r̂_ij: 자기 링크 행의 j 항목(직접 이웃일 때), 다중 홉이면 r̂_i(명세 10.3절)."""
        adj = env.wire_state.adjacency[i]
        if bool(adj[j]):
            rate = float(env.wire_state.rate_bps[i][j])
            if rate > 0:
                return rate
        return self.robot_rate(env, i)

    def rho_hat(self, env: Any, comm_state: Any, i: int) -> Tuple[Optional[float], Dict[str, Any]]:
        """명세 5.1절의 ρ̂_i와 그 항(F̂, r̂, n̂_dom). 이웃이 없으면 ρ̂ = None. 로봇 i가 아는 값만 읽는다: 자기 링크 행, 성분 소속,
        같은 성분 구성원의 위치(I0), 무전 설정 상수(MAC 효율, 반송파 감지 범위), 자기 센서 반경, 팀 규모, 지도 크기(자기 믿음의
        모양), 인코더."""
        comp = self._components(env, comm_state)
        members = np.flatnonzero(comp == comp[i]) if comp[i] >= 0 else np.array([i])
        fanout = int(len(members) - 1)
        rate = self.robot_rate(env, i)
        info: Dict[str, Any] = {"fanout": fanout, "rate_bps": rate}
        if rate is None:
            return None, info
        prof = env.link_profile
        cs, cell = float(prof.cs_range_m), float(prof.cell_size_m)
        h, w = np.shape(env.beliefs[i])
        diag = math.hypot(h, w) * cell
        if cs <= 0:
            n_dom = 1
        elif cs >= diag:
            n_dom = self.n
        elif not self.i0_positions:                     # S-I0(위치 미사용): 같은 성분 전원을 상한으로
            n_dom = 1 + fanout
        else:
            pos = (self._pos_view[i] if self.position_receive_prob < 1.0 and self._pos_view is not None
                   else np.asarray(env.agent_positions, dtype=np.float64))
            others = members[members != i]
            d = np.hypot(pos[others, 0] - pos[i, 0], pos[others, 1] - pos[i, 1]) * cell
            n_dom = 1 + int(np.count_nonzero((d <= cs) | ~np.isfinite(d)))
        _c, s_msg, s_ack = self._message_sizes(env)
        rho = rho_hat_value(n_dom, fanout, rate, float(prof.mac_efficiency), s_msg, s_ack, float(env.micro_step_s))
        info.update(n_dom=n_dom, msg_bytes=s_msg, ack_bytes=s_ack)
        return rho, info

    @staticmethod
    def _components(env: Any, comm_state: Any) -> np.ndarray:
        if comm_state is not None:
            return np.asarray(comm_state.component_id)
        from .share_baselines.common import components_of
        return components_of(np.asarray(env.wire_state.adjacency, dtype=bool))

    def _update_modes(self, env: Any, comm_state: Any, t: float) -> None:
        dt = 0.0 if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t
        first = not self.mode
        if first:
            self.mode, self.since = ["D"] * self.n, [t] * self.n
        if self._modules:
            if first:
                self.reason = ["start"] * self.n
            comp, transport, endpoint = None, None, None
            if self.loss is not None or self.reach is not None:
                from .share_baselines.common import BaselinePolicy
                comp = self._components(env, comm_state)
                endpoint = np.asarray(BaselinePolicy.endpoint_export(env)[0], dtype=bool)
                if self.loss is not None:
                    transport = env._ensure_transport()
        for i in range(self.n):
            self._acting = i
            if self.mode[i] == "R":
                self.relay_robot_s += dt
            else:
                self.direct_robot_s += dt
            if self._scope_flag and self._scope_flag[i]:          # [Gen.3.10] 지난 마이크로스텝의 범위 송신
                self.scope_direct_robot_s += dt
            if self._modules:
                self.reason_robot_s[self.reason[i]] += dt
            rho, info = self.rho_hat(env, comm_state, i)
            self._domains[i] = info.get("n_dom", 1)
            if rho is not None and (self.rho_hat_max is None or rho > self.rho_hat_max):
                self.rho_hat_max = float(rho)
            if self._modules:
                self._module_mode(env, transport, comp, endpoint, i, rho, t, dt, first)
            elif self.mode_lock == "relay":
                self.mode[i] = "R"
            elif self.mode_lock == "direct":
                self.mode[i] = "D"
            elif self.RULE_MODE:                                 # [S5] KF, KT: 모드를 실패 규칙 훅이 정한다
                new = self._rule_mode(env, comm_state, i, rho, t, first)
                if new != self.mode[i]:
                    if not first:
                        self.mode_switches += 1
                    self.mode[i], self.since[i] = new, t
            elif first:
                self.mode[i] = rah_mode_start(rho, self.opt["theta_hi"])
            else:
                new, since = rah_mode_step(self.mode[i], self.since[i], rho, t, self.opt["theta_hi"],
                                           self.opt["theta_lo"], self.opt["dwell_s"])
                if new != self.mode[i]:
                    self.mode_switches += 1
                self.mode[i], self.since[i] = new, since
        self._acting = None

    # ------------------------------------------------------------------ [S5] 기본 무동작 훅(명세 2.2절 C8)
    def _rule_mode(self, env: Any, comm_state: Any, i: int, rho: Optional[float], t: float, first: bool) -> str:
        """``RULE_MODE``가 참일 때만 ``_update_modes``가 부른다. 로봇 ``i``의 새 모드('R' 또는 'D')를 돌려준다. 기본은 그대로."""
        return self.mode[i]

    def _on_direct_outcome(self, env: Any, pair: Tuple[int, int], kind: str, positions: List[int], t: float) -> None:
        """``_settle_all``이 D 모드 지도 메시지의 결과 하나를 정산한 직후(``kind``: 'done', 'stall', 'exhausted'). 기본은 무동작."""

    def _direct_plan(self, env: Any, transport: Any, i: int, t: float, comp: np.ndarray) -> None:
        """``_send_direct``가 성분 확인 뒤 구성원 반복 앞에서 부른다. 기본은 무동작."""

    def _direct_candidates(self, pair: Tuple[int, int], own: Any, pend: List[int], busy: set,
                           has: Any) -> Tuple[List[int], List[int]]:
        """D 송신의 후보 선택: 대기 목록 ``pend``에서 미결(``busy``) 칸을 건너뛰고 수신자가 가진(``has``) 칸은 ``drop``으로
        모은다. 후보는 ``cap_direct``칸에서 멈춘다. 돌려주는 값은 (후보 위치, 지울 위치). 기본이 이전 동작이다."""
        cand: List[int] = []
        drop: List[int] = []
        for p in pend:
            if p in busy:
                continue
            if ((own[p][0] << 16) | own[p][1]) in has:
                drop.append(p)                              # j has it: removed from the pending list for good
                continue
            cand.append(p)
            if len(cand) >= self.cap_direct:
                break
        return cand, drop

    def _direct_admit(self, i: int, j: int, t: float, payload: list) -> bool:
        """예산 블록 뒤 연결 관문 앞의 제출 허용 검사. 거짓이면 그 송신을 이월한다(기본 D 루프가 ``break``). 기본은 참."""
        return True

    def _direct_submitted(self, pair: Tuple[int, int], cand: List[int], nbytes: int, t: float) -> None:
        """D 모드 지도 메시지를 제출하고 미결 장부에 올린 직후. ``nbytes``는 전송 계층이 잰 부호화 바이트. 기본은 무동작."""

    def _module_mode(self, env: Any, transport: Any, comp: Any, endpoint: Any, i: int, rho: Optional[float],
                     t: float, dt: float, first: bool) -> None:
        """[Gen.3.8] 3.2절 결합 순서: 고정 → 기존 문턱 규칙의 제안 → G → L → 체류 시간. L, G가 없거나 ``shadow``면 모드는
        ``rah_mode_start``, ``rah_mode_step``과 같다."""
        if rho is not None:
            self.rho_hist[rho_bin(rho)] += dt
        lock = {"relay": "R", "direct": "D"}.get(self.mode_lock)
        if lock is not None:                                                  # 1단계
            p, reason = lock, "lock"
        elif first:                                                           # 2단계
            p, reason = rah_mode_start(rho, self.opt["theta_hi"]), "start"
        else:
            p, _ = rah_mode_step(self.mode[i], -math.inf, rho, t, self.opt["theta_hi"], self.opt["theta_lo"], 0.0)
            reason = "rho"
        if self.loss is not None or self.reach is not None:
            adjacency = np.asarray(env.wire_state.adjacency[i], dtype=bool)
            kappa = ReachAdmit.ratio(adjacency, comp, endpoint, i)
            if self.reach is not None:                                        # 3단계
                p, why = self.reach.filter_mode(p, kappa, dt)
                reason = why or reason
            if self.loss is not None:                                         # 4단계
                timeouts = np.zeros(self.n, dtype=np.int64)
                samples = np.zeros(self.n, dtype=np.int64)
                for j in range(self.n):
                    conn = transport.tcp_connection(i, j) if j != i else None
                    if conn is not None:
                        timeouts[j], samples[j] = conn.timeouts, conn.samples
                self.loss.observe_snapshot(i, t, timeouts, samples)
                neighbours = np.flatnonzero(adjacency & endpoint)
                q1 = self.loss.loss_ratio(i, t, neighbours[neighbours != i])
                p, why = self.loss.filter_mode(i, p, rho, kappa, q1, dt)
                reason = why or reason
        if lock is not None:
            self.mode[i], self.reason[i] = p, reason
        elif first:
            self.mode[i], self.reason[i] = p, reason
        elif p != self.mode[i] and t - self.since[i] >= self.opt["dwell_s"]:   # 5단계
            self.mode_switches += 1
            self.mode[i], self.since[i], self.reason[i] = p, t, reason
            if reason == "loss":
                self.loss.reason_switches += 1
            elif reason == "reach":
                self.reach.reason_switches += 1

    # ------------------------------------------------------------------ A3 타이머, A1 관문
    def stall_timer(self, env: Any, transport: Any, i: int, j: int) -> float:
        """T_stall(i, j)(명세 10.3절, 이번 enqueue에서 한 번 계산)."""
        pair = (i, j)
        if pair not in self._timer:
            rtt = transport.rtt_estimate(i, j) if self._tcp else None
            self._timer[pair] = rah_stall_timer(rtt, self.opt["stall_kappa"], self.opt["stall_floor_s"],
                                                self.opt["stall_cap_s"], self._pair_rate(env, i, j), self._eta,
                                                self.S_MAX_BYTES, n_domain=self._domains.get(i, 1))
        return self._timer[pair]

    def _queue_gate(self, env: Any, transport: Any, i: int) -> bool:
        """관문 (c): 공유 채널 서비스율로 환산한 자기 송신 큐 대기 시간이 τ_q 이하일 때 통과."""
        rate = self.robot_rate(env, i)
        if rate is None or rate <= 0:
            return False
        delay = transport.queued_bytes(i) * 8.0 * self._domains.get(i, 1) / (rate * self._eta)
        return delay <= self.opt["queue_limit_s"]

    def _submit(self, env: Any, transport: Any, message: Any, kind: Optional[str] = None,
                own_keys: Sequence[int] = (), meta: Optional[bytes] = None) -> None:
        """제출 하나. [Gen.3.8] B가 있으면 부호화 바이트를 S_i에 더하고 F_ij를 갱신한다(``kind``는 메시지 구성).
        [Gen.3.10] ``meta``가 있으면 ``COM3`` 봉투로 싣는다(출처 인지 중계)."""
        self._transmit(env, transport, message, meta)
        if self.budget is not None:
            size = int(transport._sizes.get(transport._key(message), 0))
            self.budget.observe_submit(int(message.origin), int(message.receiver), size, kind, own_keys)

    def _compose(self, i: int, j: int, cells: Sequence[Tuple[int, int, int]]) -> Tuple[str, List[int]]:
        """[Gen.3.8] 지도 메시지의 구성(3.5절)과 자기 칸 키. ``cells``는 (x, y, 출처)."""
        first = self.budget.first_keys(i, j)
        keys = [(x << 16) | y for x, y, src in cells if src == i]
        if len(keys) < len(cells):
            return "with_relay", keys
        return ("resend_only" if any(k in first for k in keys) else "protected"), keys

    def _over_budget(self, i: int, j: int, t: float, kind: str, payload: list, meta: Optional[bytes] = None) -> bool:
        """[Gen.3.8] 보호 송신(첫 송신 칸만)은 검사하지 않는다. [S5] ``BUDGET_STRICT``이면 보호 송신도 검사한다.
        [Gen.3.10] ``meta``가 있으면 ``COM3`` 봉투 크기로 잰다."""
        if not self.budget.acts or (kind == "protected" and not self.BUDGET_STRICT):
            return False
        from sim2d import comm as _comm
        message = _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, 0, t, payload)
        return not self.budget.allows(i, self._wire_size(message, meta))

    @staticmethod
    def _wire_size(message: Any, meta: Optional[bytes] = None) -> int:
        """부호화 바이트 수. 메타가 없으면 compact, 있으면 ``COM3``(표현 0)."""
        from .transport import encode_com3, encode_compact
        return len(encode_compact(message) if meta is None else encode_com3(message, meta))

    def _defer_map(self) -> None:
        self.gate_deferrals["budget"] += 1
        self.budget.deferred_map += 1

    def _update_allowance(self, env: Any, t: float, endpoint: np.ndarray, export: np.ndarray,
                          comp: np.ndarray) -> None:
        """[Gen.3.8] A_i: ``all_pairs``였다면 지금 만들었을 지도 메시지의 부호화 바이트. 제출하지 않고 환경의 순번과 송신
        지점을 바꾸지 않는다."""
        from sim2d import comm as _comm
        from .transport import encode_compact
        for i in range(self.n):
            self._acting = i
            if not (endpoint[i] and export[i] and comp[i] >= 0):
                continue
            log = env._own_log[i]
            if not log:
                continue
            sizes: Dict[int, int] = {}                 # 시작 위치 -> 바이트(봉투 머리는 고정 길이라 수신자와 무관)
            for j in np.flatnonzero((comp == comp[i]) & endpoint):
                j = int(j)
                start = self.budget.cursor(i, j)
                if j == i or start >= len(log):
                    continue
                if start not in sizes:
                    payload = [list(entry) for entry in log[start:]]
                    sizes[start] = len(encode_compact(
                        _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, 0, t, payload)))
                self.budget.observe_allowance(i, j, sizes[start], len(log))
        self._acting = None

    def _transmit(self, env: Any, transport: Any, message: Any, meta: Optional[bytes] = None) -> None:
        """자기 연결에 공유 채널 직렬화와 ACK 대기 여유를 전달한다. [Gen.3.10] ``meta``가 있을 때만 메타 인자를 넘긴다."""
        extra = {} if meta is None else {"meta": meta}
        if self.design_a and self._tcp:
            i, j = message.origin, message.receiver
            rate = self._pair_rate(env, i, j)
            if rate is not None:
                serialization = rah_serialization_s(rate, self._eta, self.S_MAX_BYTES, self._domains[i])
                transport.enqueue(message, tcp_rto_floor_s=serialization + self.opt["queue_limit_s"], **extra)
                return
        transport.enqueue(message, **extra)

    def _connection_gate(self, transport: Any, i: int, j: int, message: Any, meta: Optional[bytes] = None) -> bool:
        """관문 (b): ``conn is None or (not conn.waiting and conn.admits(size))``. ``tcp_like``가 아니면 통과. 크기는 순번 0의
        임시 메시지로 잰다(봉투 머리가 고정 길이라 순번과 무관하다). [Gen.3.10] ``meta``가 있으면 ``COM3`` 크기다."""
        if not self._tcp:
            return True
        conn = transport.tcp_connection(i, j)
        if conn is None:
            return True
        if conn.waiting:
            return False
        if conn.outstanding == 0:                  # admits()는 미결 0이면 크기와 무관하게 참(인코딩 생략, 결과 같음)
            return True
        return bool(conn.admits(self._wire_size(message, meta)))

    # ------------------------------------------------------------------ 장부
    def _absorb_own(self, env: Any) -> None:
        for i in range(self.n):
            self._acting = i
            log = env._own_log[i]
            p = self.own_ptr[i]
            if len(log) > p:
                self.know[i].extend((x, y, v, i) for x, y, v in log[p:])
                self.stamp[i].extend([env.transport_clock_s] * (len(log) - p))
                if self.org is not None:                       # [Gen.3.10] 자기 칸의 출처는 자신
                    self.org[i].extend([i] * (len(log) - p))
                self.own_ptr[i] = len(log)
        self._acting = None

    def _ack_direct(self, env: Any, pair: Tuple[int, int], positions: List[int]) -> None:
        gone = set(positions)
        self.pending_D[pair] = [p for p in self.pending_D.get(pair, []) if p not in gone]
        own = env._own_log[pair[0]]
        self.has.setdefault(pair, set()).update((own[p][0] << 16) | own[p][1] for p in positions)

    def _settle_all(self, env: Any, transport: Any, t: float) -> None:
        """2·3단계: 두 모드의 미결 정산과 정지 검사(명세 3절). 모드와 무관하게 모든 미결을 본다."""
        for direct, table in ((False, self.out_R), (True, self.out_D)):
            for pair, outs in list(table.items()):
                self._acting = pair[0]
                keep = []
                for key, positions, t0 in outs:
                    state = transport.message_state(key)
                    observe = self.loss if direct else None      # [Gen.3.8] L: D 모드 메시지의 결과
                    if state == "done":
                        if observe is not None:
                            observe.observe_outcome(*pair, key[3], False)
                        if direct:
                            self._ack_direct(env, pair, positions)
                            self._on_direct_outcome(env, pair, "done", positions, t)       # [S5] 기본 무동작
                        else:
                            self._acknowledge(pair, positions)
                        continue
                    if state == "pending":
                        if self.design_a:
                            stall_s = self.stall_timer(env, transport, *pair)
                            # 제출 나이는 빠른 제외 조건이다. TCP 포기 시점은 전송 장부에서 확인한다.
                            if t - t0 >= stall_s and transport.abandon(
                                    key, wait_for_source=True, tcp_stall_s=stall_s if self._tcp else None):
                                self.stall_abandons += 1
                                self.stats.rewinds += 1          # 위치는 대기에 남아 다시 나간다(되감기)
                                if observe is not None:
                                    observe.observe_outcome(*pair, key[3], True)
                                if direct:
                                    self._on_direct_outcome(env, pair, "stall", positions, t)
                                continue
                        keep.append((key, positions, t0))
                        continue
                    self.stats.rewinds += 1                  # exhausted: 되감기
                    if observe is not None:
                        observe.observe_outcome(*pair, key[3], True)
                    if direct:
                        self._on_direct_outcome(env, pair, "exhausted", positions, t)
                if keep:
                    table[pair] = keep
                else:
                    del table[pair]
        self._acting = None
        if self.loss is not None:
            self.loss.flush()

    # ------------------------------------------------------------------ 송신
    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        from .share_baselines.common import BaselinePolicy
        if env.protocol.name not in ACKED_PROTOCOLS or env.protocol.encoding != "compact":
            raise ValueError(f"share policy {HYBRID_SHARE!r} needs an acknowledged protocol {ACKED_PROTOCOLS} and the "
                             f"compact encoding, got {env.protocol.name!r}/{env.protocol.encoding!r} (spec section 4)")
        if self.opt["mod_loss"] == "on" and env.protocol.name != "tcp_like":
            raise ValueError(f"mod_loss=on of {HYBRID_SHARE!r} needs the tcp_like protocol, got {env.protocol.name!r}")
        t = float(t_s)
        transport = env._ensure_transport()
        self._tcp = env.protocol.name == "tcp_like"
        self._eta = float(env.link_profile.mac_efficiency)
        self._rate, self._timer, self._summary_cache = {}, {}, {}
        endpoint, export = BaselinePolicy.endpoint_export(env)
        self._absorb_own(env)
        lossy = self.position_receive_prob < 1.0
        if lossy:
            self._update_position_view(env, comm_state)
        self._update_modes(env, comm_state, t)
        self._settle_all(env, transport, t)
        comp = self._components(env, comm_state)
        if self.budget is not None:
            self._update_allowance(env, t, endpoint, export, comp)
        scoped = self.relay_scope != "all"
        if scoped:                                               # [Gen.3.10]
            self._send_mode = list(self.mode)
            self._scope_flag = [False] * self.n
        for i in range(self.n):
            self._acting = i
            if not (endpoint[i] and export[i]):
                continue
            if self.mode[i] == "R":
                if scoped:
                    self._send_scoped(env, transport, i, t, endpoint, lossy, comp)
                else:
                    self._send_relay(env, transport, i, t, endpoint, lossy)
            else:
                self._send_direct(env, transport, i, t, comp)
        self._acting = None
        self._send_summaries(env, transport, t, endpoint, export, comp)

    def _send_scoped(self, env: Any, transport: Any, i: int, t: float, endpoint: np.ndarray, lossy: bool,
                     comp: np.ndarray) -> None:
        """[Gen.3.10] 규칙이 R을 고른 로봇 i의 송신(``relay_scope``가 'origin', 'own', 'split'). 정보 경계(I0): 성분 소속만
        읽는다(ρ̂와 D 경로가 이미 읽는 값). 중계의 1홉 이웃 선택은 기존 R 송신과 같다."""
        def direct() -> None:
            before = dict(self.gate_deferrals)
            self._send_direct(env, transport, i, t, comp)
            self._count_scope_gate("D", before)

        def relay(scope: Optional[set]) -> bool:
            before = dict(self.gate_deferrals)
            active_ = self._send_relay(env, transport, i, t, endpoint, lossy, scope=scope)
            self._count_scope_gate("R", before)
            return active_

        if self.relay_scope == "split":
            # 자기 성분이 팀 전체(기본) 또는 ``scope_split_frac`` 문턱 이상. 판정은 자기 성분 구성원 수와 팀 규모만 읽는다(I0).
            if comp[i] >= 0 and int(np.count_nonzero(comp == comp[i])) >= self.split_min_members:
                self._send_mode[i], self._scope_flag[i] = "D", True
                direct()
            else:
                relay(None)
            return
        self._send_mode[i] = "O"
        if self.relay_scope == "own":
            members = {i}                                                # 자기 칸만 걸러낸다
        else:
            members = set(int(k) for k in np.flatnonzero(comp == comp[i])) if comp[i] >= 0 else {i}
        if self.scope_relay_first:
            active = relay(members)
            direct()                                                     # 자기 칸은 D 경로
        else:
            direct()
            active = relay(members)
        self._scope_flag[i] = not active                                 # 중계할 대기 칸이 없었다

    def _count_scope_gate(self, path: str, before: Dict[str, int]) -> None:
        """[Gen.3.10] 범위 송신 한 갈래의 관문 이월을 ``scope_gate[path]``에 더한다(``gate_deferrals``의 증가분)."""
        acc = self.scope_gate[path]
        for k, v in self.gate_deferrals.items():
            d = int(v) - int(before.get(k, 0))
            if d:
                acc[k] = acc.get(k, 0) + d

    def _scope_filter(self, i: int, j: int, members: set, busy: set) -> int:
        """[Gen.3.10] 'origin'의 대기 목록 정리. 자기 칸(출처 i)은 지운다(D 경로가 보낸다). 출처가 성분 안인 위치는 ``parked``로
        옮기고, ``parked``에서 출처가 성분 밖이 된 위치는 대기 목록으로 되돌린다(로그 순서). 미결 메시지에 실린 위치는 옮기지
        않는다(정산이 지우거나 되감는다). 돌려주는 값은 남은 대기 위치 수."""
        pair = (i, j)
        org = self.org[i]
        park = self.parked.setdefault(pair, {})
        back: List[int] = []
        for o in [o for o in park if o not in members]:
            back.extend(park.pop(o))
        keep: List[int] = []
        moved = 0
        for p in self.pending.get(pair, []):
            o = org[p]
            if p in busy:
                keep.append(p)
            elif o == i:
                continue
            elif o in members:
                park.setdefault(o, []).append(p)
                moved += 1
            else:
                keep.append(p)
        if back:
            keep = sorted(keep + back)
        self.pending[pair] = keep
        self.origin_skipped += moved
        return len(keep)

    def _send_relay(self, env: Any, transport: Any, i: int, t: float, endpoint: np.ndarray, lossy: bool,
                    scope: Optional[set] = None) -> bool:
        """중계 모드(명세 7절): ``RelayVariantPolicy.enqueue``의 한 로봇 몫과 같은 선택 규칙(중복·삼각 억제, 상한, 근처 우선)에
        창 W, 관문, 보류 시간(설계 A)을 더했다. [Gen.3.10] ``scope``(성분 구성원 집합)를 주면 출처가 그 밖인 칸만 후보로 삼고
        출처 구간 메타(태그 7)를 단다. 돌려주는 값은 정리 뒤 대기 위치가 있던 이웃이 하나라도 있었는가('origin'의 기록용)."""
        from sim2d import comm as _comm
        from .share_baselines.common import BaselinePolicy
        active = False
        nbrs = np.flatnonzero(env.wire_state.adjacency[i] & endpoint)
        if nbrs.size == 0:
            return active
        org = self.org[i] if scope is not None else None
        index, near = (self._near_estimate(env, i, nbrs, self._pos_view[i] if lossy else None)
                       if (self.dedup and self.i0_positions) else (None, None))
        know, stamp = self.know[i], self.stamp[i]
        hold_default = float(env.protocol.ack_timeout_s)
        pos = np.asarray(env.agent_positions)
        for j in nbrs:
            j = int(j)
            pair = (i, j)
            if not BaselinePolicy.can_send_map(env, i, j):
                continue
            outs = self.out_R.get(pair, [])
            if len(outs) >= self.window:
                continue
            hold = (self.stall_timer(env, transport, i, j) + 1.0) if self.design_a else hold_default
            self._queue_new(i, j)
            if scope is not None and self._scope_filter(i, j, scope, {p for _k, ps, _t in outs for p in ps}):
                active = True                                    # [Gen.3.10] 출처가 성분 밖인 대기 위치가 있다
            pend = self.pending.get(pair)
            if not pend:
                continue
            busy = {p for _k, ps, _t in outs for p in ps}
            has = self.has.get(pair) if self.dedup else None
            cand, drop = [], []
            for p in pend:
                if p in busy:
                    continue
                x, y, _v, src = know[p]
                if has is not None and ((x << 16) | y) in has:
                    drop.append(p)                              # j already has it
                    continue
                if (index is not None and src != i and src in index and near[index[src], index[j]]
                        and t - stamp[p] < hold):
                    continue                                     # triangle: src is expected to tell j itself
                cand.append(p)
            if drop:
                self._dropped(pair, drop)
                gone = set(drop)
                self.pending[pair] = [p for p in pend if p not in gone]
            if not cand:
                continue
            if self.design_a and not self._queue_gate(env, transport, i):
                self.gate_deferrals["queue"] += 1
                continue
            # 창 W의 묶음은 한 번 훑은 후보에서 차례로 자른다. 같은 enqueue 안에서는 has, 보류, 위치가 바뀌지 않으므로 묶음마다
            # 다시 훑는 것(이전 구현)과 같은 칸과 순서다: 남은 후보가 상한보다 많으면 정렬 순서의 다음 상한개, 아니면 남은
            # 후보 전부를 로그 순서로.
            def order(positions: List[int]) -> List[int]:
                if self.cap is None or len(positions) <= self.cap or not self.prio:
                    return positions
                pj = self._pos_view[i, j] if lossy else pos[j]
                px, py = float(pj[0]), float(pj[1])
                if not self.i0_positions or (lossy and not (np.isfinite(px) and np.isfinite(py))):
                    return sorted(positions, key=lambda p: -p)
                r2 = self.near_cells ** 2
                return sorted(positions, key=lambda p: ((know[p][0] - px) ** 2 + (know[p][1] - py) ** 2 > r2, -p))

            def batch(ordered_: List[int], taken_: int) -> Tuple[List[int], list]:
                if self.cap is not None and len(ordered_) - taken_ > self.cap:
                    sel_ = ordered_[taken_: taken_ + self.cap]
                else:
                    sel_ = sorted(ordered_[taken_:])
                if org is not None:                              # [Gen.3.10] 출처별 구간, 구간 안은 선택 순서
                    sel_ = sorted(sel_, key=lambda p: org[p])
                payload_ = [[know[p][0], know[p][1], know[p][2]] for p in sel_]
                if self.sort_cells:
                    if org is None:
                        payload_.sort(key=lambda c: (c[1], c[0]))
                    else:                                        # 구간 안에서만 (y, x)
                        keyed = sorted(zip([org[p] for p in sel_], payload_), key=lambda oc: (oc[0], oc[1][1], oc[1][0]))
                        payload_ = [c for _o, c in keyed]
                return sel_, payload_

            def runs_meta(sel_: List[int]) -> Optional[bytes]:
                if org is None:
                    return None
                from .transport import pack_origin_runs
                runs: List[List[int]] = []
                for p in sel_:
                    if runs and runs[-1][0] == org[p]:
                        runs[-1][1] += 1
                    else:
                        runs.append([org[p], 1])
                return pack_origin_runs(runs)

            ordered = order(cand)
            taken = 0
            while taken < len(ordered):
                if taken and self.design_a and not self._queue_gate(env, transport, i):
                    self.gate_deferrals["queue"] += 1
                    break
                sel, payload = batch(ordered, taken)
                meta = runs_meta(sel)
                kind, keys, trimmed = None, (), False
                if self.budget is not None:                      # [Gen.3.8] 큐 관문 → 예산 → 연결 관문
                    kind, keys = self._compose(i, j, [(know[p][0], know[p][1], know[p][3]) for p in sel])
                    if self._over_budget(i, j, t, kind, payload, *(() if meta is None else (meta,))):
                        first = self.budget.first_keys(i, j)
                        mine = [p for p in cand if know[p][3] == i and ((know[p][0] << 16) | know[p][1]) not in first]
                        if not mine:                             # [Gen.3.10] 'origin'은 자기 칸이 없어 늘 이월
                            self._defer_map()
                            break
                        sel, payload = batch(order(mine), 0)
                        meta = runs_meta(sel)
                        kind, keys = self._compose(i, j, [(know[p][0], know[p][1], i) for p in sel])
                        trimmed = True
                if self.design_a and not self._connection_gate(        # 메타가 없으면 예전과 같은 인자로 부른다
                        transport, i, j, _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, 0, t, payload),
                        *(() if meta is None else (meta,))):
                    self.gate_deferrals["connection"] += 1
                    break
                env._msg_seq += 1
                message = _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, env._msg_seq, t, payload)
                if meta is None:
                    self._submit(env, transport, message, kind, keys)
                else:
                    self._submit(env, transport, message, kind, keys, meta)
                    self.origin_relay_cells += len(payload)
                    self.origin_relay_messages += 1
                    self.origin_meta_bytes += 3 + len(meta)      # 표현 태그 1 B + 메타 길이 2 B + 메타
                self.stats.sent(transport, message, len(payload))
                self.relay_messages += 1
                outs = outs + [(transport._key(message), sel, t)]
                self.out_R[pair] = outs
                if trimmed:                                      # 축소 송신 뒤 이 쌍의 송신을 끝낸다
                    self.budget.trimmed_sends += 1
                    break
                taken += len(sel)
                if len(outs) >= self.window:
                    break
        return active

    def _queue_new_direct(self, i: int, j: int, log_len: int) -> None:
        pair = (i, j)
        start = self.seen_D.get(pair, 0)
        if start < log_len:
            self.pending_D.setdefault(pair, []).extend(range(start, log_len))
            self.seen_D[pair] = log_len

    def _dropped_direct(self, pair: Tuple[int, int], own: Any, positions: List[int]) -> None:
        mine = self.has_sync.get(pair)
        if mine:
            self.sync_corrections += sum(1 for p in positions if ((own[p][0] << 16) | own[p][1]) in mine)

    def _send_direct(self, env: Any, transport: Any, i: int, t: float, comp: np.ndarray) -> None:
        """직접 모드(명세 8.1절): 자기 센싱 칸만, 같은 성분의 끝점 구성원에게, 다중 홉 경로(``direct=False``), 로그 순서로 최대
        ``cap_direct``칸에 1프레임 맞춤. 확인 장부로 되감고, 성분 밖 구성원의 대기분은 지우지 않는다(분할 지속성)."""
        from sim2d import comm as _comm
        from .share_baselines.common import BaselinePolicy
        from .transport import encode_compact
        if comp[i] < 0:
            return
        self._direct_plan(env, transport, i, t, comp)          # [S5] 기본 무동작
        own = env._own_log[i]
        mtu = int(env.protocol.mtu)
        for j in np.flatnonzero(comp == comp[i]):
            j = int(j)
            pair = (i, j)
            if j == i or not BaselinePolicy.can_send_map(env, i, j):
                continue
            outs = self.out_D.get(pair, [])
            if len(outs) >= self.window:
                continue
            self._queue_new_direct(i, j, len(own))
            while len(outs) < self.window:
                pend = self.pending_D.get(pair)
                if not pend:
                    break
                busy = {p for _k, ps, _t in outs for p in ps}
                has = self.has.get(pair, ())
                cand, drop = self._direct_candidates(pair, own, pend, busy, has)
                if drop:
                    self._dropped_direct(pair, own, drop)
                    gone = set(drop)
                    self.pending_D[pair] = [p for p in pend if p not in gone]
                if not cand:
                    break
                if self.design_a and not self._queue_gate(env, transport, i):
                    self.gate_deferrals["queue"] += 1
                    break
                def fit(positions: List[int]) -> Tuple[List[int], list]:
                    rows = [[own[p][0], own[p][1], own[p][2]] for p in positions]

                    def payload_of(k: int) -> list:
                        payload = rows[:k]
                        if self.sort_cells:
                            payload.sort(key=lambda c: (c[1], c[0]))
                        return payload

                    def size_of(k: int) -> int:
                        return len(encode_compact(
                            _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, 0, t, payload_of(k))))

                    k = rah_frame_fit(len(rows), self.cap_direct, mtu, size_of, self.FRAME_LADDER)
                    return positions[:k], payload_of(k)

                cand, payload = fit(cand)
                kind, keys, trimmed = None, (), False
                if self.budget is not None:                      # [Gen.3.8] 큐 관문 → 예산 → 연결 관문
                    kind, keys = self._compose(i, j, [(own[p][0], own[p][1], i) for p in cand])
                    if self._over_budget(i, j, t, kind, payload):
                        if self.BUDGET_STRICT:                   # [S5] IK-B: 축소 없이 이월(보호 송신 예외도 없다)
                            self._defer_map()
                            break
                        first = self.budget.first_keys(i, j)
                        mine = []                                # 대기 목록 전체에서 첫 송신 칸만
                        for p in self.pending_D.get(pair, []):
                            key = (own[p][0] << 16) | own[p][1]
                            if p in busy or key in has or key in first:
                                continue
                            mine.append(p)
                            if len(mine) >= self.cap_direct:
                                break
                        if not mine:
                            self._defer_map()
                            break
                        cand, payload = fit(mine)
                        kind, keys = self._compose(i, j, [(own[p][0], own[p][1], i) for p in cand])
                        trimmed = True
                if not self._direct_admit(i, j, t, payload):     # [S5] 기본 참
                    break
                if self.design_a and not self._connection_gate(
                        transport, i, j, _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, 0, t, payload)):
                    self.gate_deferrals["connection"] += 1
                    break
                env._msg_seq += 1
                message = _comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, env._msg_seq, t, payload)
                self._submit(env, transport, message, kind, keys)
                self.stats.sent(transport, message, len(payload))
                self.direct_messages += 1
                outs = outs + [(transport._key(message), cand, t)]
                self.out_D[pair] = outs
                self._direct_submitted(pair, cand, int(transport._sizes.get(transport._key(message), 0)), t)
                if trimmed:
                    self.budget.trimmed_sends += 1
                    break

    # ------------------------------------------------------------------ 요약
    def _summary_for(self, env: Any, i: int) -> Dict[str, Any]:
        if i not in self._summary_cache:
            self._summary_cache[i] = self._summary_payload(env, i)
        return self._summary_cache[i]

    def _send_summaries(self, env: Any, transport: Any, t: float, endpoint: np.ndarray, export: np.ndarray,
                        comp: np.ndarray) -> None:
        """블록 요약(명세 6단계, 8.1절): R 로봇은 1홉 이웃, D 로봇은 성분 구성원에게. 새 연결이나 새 구성원이면 즉시, 아니면
        ``sync_period`` 결정마다 아는 칸이 늘었을 때. 설계 A에서는 관문 (b)에 걸리면 표시만 남기고 다음 마이크로스텝에 다시 본다.
        송신 능력은 송신자 끝점과 내보내기, 수신자 끝점(``SyncRelayPolicy``와 같은 규칙)."""
        from sim2d import comm as _comm
        for pair, key in list(self.sync_out.items()):
            self._acting = pair[0]
            if transport.message_state(key) != "pending":
                del self.sync_out[pair]                          # done, or exhausted (not rewound)
        period_s = self.sync_period * int(getattr(env, "max_travel_per_decision", 1)) * float(
            getattr(env, "micro_step_s", 1.0))
        now_targets = set()
        mode = self.mode if self.relay_scope == "all" else self._send_mode     # [Gen.3.10] 'O'와 범위 D는 구성원에게
        for i in range(self.n):
            self._acting = i
            if not (endpoint[i] and export[i]):
                continue
            if mode[i] == "R":
                targets = np.flatnonzero(env.wire_state.adjacency[i] & endpoint)
            else:
                targets = (np.flatnonzero((comp == comp[i]) & endpoint) if comp[i] >= 0 else np.array([], dtype=int))
                targets = targets[targets != i]
            if targets.size == 0:
                continue
            known = int(np.count_nonzero(env.beliefs[i] != env.UNKNOWN))
            for j in targets:
                j = int(j)
                pair = (i, j)
                now_targets.add(pair)
                if pair in self.sync_out:
                    continue
                fresh_link = pair not in self.was_neighbour
                due = (t - self.last_sync_t.get(pair, -1e18) >= period_s
                       and known > self.last_sync_known.get(pair, -1))
                if not (fresh_link or due or pair in self.sync_deferred):
                    continue
                payload = self._summary_for(env, i)
                queue_ok = not self.design_a or self._queue_gate(env, transport, i)
                if queue_ok and self.budget is not None and self.budget.acts:     # [Gen.3.8] 요약은 늘 예산 송신
                    from .transport import encode_compact
                    size = len(encode_compact(
                        _comm.Message(_comm.MessageKind(self.SUMMARY_KIND), i, i, j, 0, t, payload)))
                    if not self.budget.allows(i, size):
                        self.sync_deferred.add(pair)
                        self.gate_deferrals["budget"] += 1
                        self.budget.deferred_summary += 1
                        continue
                if not queue_ok or (self.design_a and not self._connection_gate(
                        transport, i, j, _comm.Message(_comm.MessageKind(self.SUMMARY_KIND), i, i, j, 0, t, payload))):
                    self.sync_deferred.add(pair)
                    self.gate_deferrals["summary"] += 1
                    continue
                self.sync_deferred.discard(pair)
                env._msg_seq += 1
                message = _comm.Message(_comm.MessageKind(self.SUMMARY_KIND), i, i, j, env._msg_seq, t, payload)
                self._submit(env, transport, message, "summary")
                key = transport._key(message)
                size = int(transport._sizes.get(key, 0))
                self.sync_messages += 1
                self.sync_bytes += size
                self.stats.pair_bytes[pair] = self.stats.pair_bytes.get(pair, 0) + size
                self.last_sync_t[pair] = t
                self.last_sync_known[pair] = known
                self.sync_out[pair] = key
        self._acting = None
        self.was_neighbour = now_targets


def _variant(**kw):
    return lambda n, **opts: RelayVariantPolicy(n, **{**kw, **opts})


#: [S5] 새 이름 -> (모듈, 클래스). ``share_baselines.kang``과 ``iknap``이 이 모듈을 임포트하므로 클래스는 처음 쓸 때 읽는다.
_S5_CLASSES = {"kang_fallback": ("kang", "KangFallbackPolicy"), "kang_timer": ("kang", "KangTimerPolicy"),
               "iknap_dist": ("iknap", "IKnapPolicy")}


def s5_policy_class(name: str):
    """[S5] ``kang_fallback``, ``kang_timer``, ``iknap_dist``의 정책 클래스(지연 임포트)."""
    import importlib
    module, cls = _S5_CLASSES[name]
    return getattr(importlib.import_module(f".share_baselines.{module}", __package__), cls)


def _s5_factory(name: str):
    return lambda n, **opts: s5_policy_class(name)(n, **opts)


_POLICIES = {"all_pairs": AllPairsPolicy, "neighbor_relay": NeighborRelayPolicy,
             "neighbor_relay_cap": _variant(),
             "neighbor_relay_dedup": _variant(dedup=True),
             "neighbor_relay_prio": _variant(dedup=True, prio=True),
             "neighbor_relay_sync": lambda n, **opts: SyncRelayPolicy(n, **opts),
             "neighbor_relay_syncb": lambda n, **opts: SyncBlockPolicy(n, **opts),
             HYBRID_SHARE: HybridRahPolicy,
             **{name: _s5_factory(name) for name in S5_SHARE_POLICIES}}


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
    if name == HYBRID_SHARE:                       # [Gen.3.7] S3: OptionSpec 스키마(명세 11절)
        return dict(HybridRahPolicy.OPTION_SCHEMA)
    if name in S5_SHARE_POLICIES:                  # [S5] 하이브리드 스키마에서 모듈, 문턱, 고정 키를 뺀 사본과 새 키
        return dict(s5_policy_class(name).S5_SCHEMA)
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
    if name == HYBRID_SHARE:                       # [Gen.3.7] S3: 형·열거·범위 정규화 뒤 교차 검사(명세 11절)
        from .share_baselines.common import normalize_option_values
        out = normalize_option_values(name, schema, dict(options))
        _hybrid_cross_check(out)
        return out
    if name in S5_SHARE_POLICIES:                  # [S5] 형·열거·범위 정규화 뒤 클래스의 교차 검사
        from .share_baselines.common import normalize_option_values
        out = normalize_option_values(name, schema, dict(options))
        s5_policy_class(name).cross_check(out)
        return out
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
