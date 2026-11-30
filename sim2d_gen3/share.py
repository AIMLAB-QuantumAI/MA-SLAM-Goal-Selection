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

SHARE_POLICIES = ("all_pairs", "neighbor_relay")
DEFAULT_SHARE = "all_pairs"

#: 종단 확인 응답이 있어 ``message_state``가 전달 여부를 알려 주는 규약.
ACKED_PROTOCOLS = ("e2e_message_arq", "fragment_selective_repeat")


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

    def __init__(self, num_agents: int) -> None:
        self.n = int(num_agents)
        self.stats = ShareStats()

    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:       # pragma: no cover - interface
        raise NotImplementedError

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


_POLICIES = {"all_pairs": AllPairsPolicy, "neighbor_relay": NeighborRelayPolicy}


def make_policy(name: str, num_agents: int) -> SharePolicy:
    return _POLICIES[check_share(name)](num_agents)
