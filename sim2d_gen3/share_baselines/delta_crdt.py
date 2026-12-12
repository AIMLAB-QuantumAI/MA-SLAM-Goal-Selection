"""[Gen.3.7] δ-CRDT형 기준선(Almeida 외, JPDC 2018, arXiv:1603.01529v1 Algorithm 2, 명세 8절).

원문 대응(Algorithm 2, PDF 12쪽 행 번호)
--------------------------------------
* 상태: 로봇 i마다 순번 c_i, 델타 장부 D_i(순번 -> 칸 목록), 확인 장부 A_i(피어 -> 순번), 발행 장부 sent_max(DD9).
* 지역 연산(17~21행): 마이크로스텝마다 자기 직접 발견 칸(``_own_log``의 새 부분)을 한 델타로 D_i[c_i]에 넣고 c_i += 1(DD5).
* 수신(9~14행): 받은 델타에 새 칸이 있으면(d ⋢ X_i, DD8) **받은 d 전체**를 D_i[c_i]에 넣고 c_i += 1(전이 전파, DD6 기본).
  새 칸이 없어도 확인 (ack, n)을 보낸다(DC4). 확인은 다음 ``enqueue``에서 ``PLAN`` 응용 확인으로 발행한다(C1, DD7).
* 확인 처리(15~16행): 확인은 그 피어에게 실제로 보낸 최대 순번 이하일 때만 A_i(j) = max(A_i(j), n)(DD9, 그 밖은 무시).
* 발행(22~29행): T_s마다 현재 1홉 이웃 중 무작위 하나 j(로봇별 독립 난수, DD4). A_i(j)(장부에 없으면 0) ≥ c_i면 보내지 않는다.
  D_i가 비었거나 min dom D_i > A_i(j)면 **전체 상태**(자기 믿음의 아는 칸 전부), 아니면 A_i(j) ≤ l < c_i 델타의 합집합.
  메타 꼬리에 n = c_i(태그 dcrdt_delta 또는 dcrdt_full). 모든 메시지는 direct(1홉).
* 수거(30~32행): l = min{A_i(k) : k ∈ dom A_i}, 순번 < l 델타 삭제, 장부가 비면 생략(DD2, DD9). 같은 시각이면 수거 뒤 발행.

옵션(OPTION_SCHEMA): ``period_s``(T_s), ``gc``('same' = 발행 시각마다, 'fixed' = ``gc_period_s``마다, 'off'),
``store``('whole' 원문 / 'new' 민감도 S-DCNEW), ``ack``('app' 원문 / 'transport' 민감도 S-DCDONE: 전송 계층 결과로 대신).

확인 검증과 계측([Gen.3.7] 감사 A-I1 M4, A-I2 M5)
------------------------------------------------
* 응용 확인은 ``PLAN`` 종류이고 ``n``이 u32 범위(0 <= n < 2^32)의 정수(불 제외)일 때만 읽는다. 실수, 불, 음수, 숫자 문자열,
  범위 밖 값은 ``invalid_acks``로 센다.
* 교환 완료율(``exchange_completion``)의 분자 ``acked_sends``는 **실제 발행과 짝이 맞는 확인만** 센다. 발행마다 (피어, n)을
  미결 장부에 올리고, 같은 피어에게서 같은 n의 유효한 확인이 오면 하나를 지우며 센다. 짝 없는 유효 확인(같은 n의 중복 등)은
  장부 A에는 반영하되(DD9) ``unpaired_acks``로 따로 센다. 따라서 분자 <= 분모(``delta_sends + full_state_sends``)다.
* ``reissues``(명세 8.4절): 피어 j에게 이미 보낸 순번 구간을 확인 전에 다시 담은 발행 수. 발행 시점에 A_i(j) < sent_max[i][j]이면
  [A_i(j), sent_max) 구간이 다시 실린 것이므로 한 번 센다(손실 뒤 같은 A_i(j)부터 재발행, 8.6절).
* S-DCDONE(``ack='transport'``)은 전송 계층의 done을 확인으로 쓰므로 환경의 수신 측 지도 드롭(``map_drop_prob``)이 0일 때만
  쓸 수 있다(DD7). 드롭이 켜져 있으면 발행 전에 ``ValueError``.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np

from .common import BaselinePolicy, OptionSpec, pack_meta, robot_rng, unpack_meta

_EPS = 1e-9
_U32_MAX = 0xFFFFFFFF


def _pack(cells: Any) -> np.ndarray:
    """델타 장부의 한 항목을 int32 (k, 3) 배열(x, y, v)로 보관한다. 칸당 12 B로, 같은 칸을 ``[x, y, v]`` 목록으로 두는 것(약 100 B)의 1/8이다."""
    return np.asarray(cells, dtype=np.int32).reshape(-1, 3)


def _interval_cells(parts: List[Any]) -> np.ndarray:
    """항목들을 순서대로 이은 합집합. 같은 (x, y)는 먼저 나온 값만 남기고 (y, x) 오름차순으로 돌려준다(``canonical_cells``와 같은 규칙).
    [Gen.3.8 v1.2] int32 (k, 3) 배열로 돌려주어 ``_send_map``의 배열 경로로 보낸다(``tolist()``는 이전 반환값과 같다)."""
    if not parts:
        return np.zeros((0, 3), dtype=np.int32)
    allc = np.concatenate([_pack(p) for p in parts])
    order = np.lexsort((allc[:, 0], allc[:, 1]))                # 안정 정렬: 같은 (y, x)에서는 앞 항목이 먼저 온다
    s = allc[order]
    keep = np.ones(len(s), dtype=bool)
    keep[1:] = (s[1:, 0] != s[:-1, 0]) | (s[1:, 1] != s[:-1, 1])
    return s[keep]


def valid_ack_number(n: Any) -> bool:
    """응용 확인의 ``n``이 u32 정수인가(불, 실수, 문자열 제외)."""
    return isinstance(n, (int, np.integer)) and not isinstance(n, (bool, np.bool_)) and 0 <= int(n) <= _U32_MAX


class DeltaCrdtPolicy(BaselinePolicy):
    IMPLEMENTED = True
    METHOD_TAG = "dc"
    RNG_CONST = 0xDC
    OPTION_SCHEMA = {
        "period_s": OptionSpec("float", 1.0, lo=0.0, lo_open=True),
        "gc": OptionSpec("str", "same", choices=("same", "fixed", "off")),
        "gc_period_s": OptionSpec("float", 30.0, lo=0.0, lo_open=True),
        "store": OptionSpec("str", "whole", choices=("whole", "new")),
        "ack": OptionSpec("str", "app", choices=("app", "transport")),
    }

    def __init__(self, num_agents: int, **options: Any) -> None:
        super().__init__(num_agents, **options)
        n = self.n
        self.c = [0] * n
        self.D: List[Dict[int, List[List[int]]]] = [{} for _ in range(n)]
        self.A: List[Dict[int, int]] = [{} for _ in range(n)]
        self.sent_max: List[Dict[int, int]] = [{} for _ in range(n)]
        self.own_ptr = [0] * n
        self.next_ship = [0.0] * n
        self.next_gc = [0.0] * n
        self.rngs = None
        self.ack_intents: List[Tuple[int, int, int]] = []       # (확인을 보낼 로봇, 받을 피어, n)
        self.out: Dict[tuple, Tuple[int, int, int]] = {}         # ack='transport': 메시지 키 -> (i, j, n)
        self.issued: List[Dict[int, Dict[int, int]]] = [{} for _ in range(n)]   # 확인 짝 장부: 피어 -> n -> 미결 발행 수
        self.counts = {"ship_slots": 0, "ship_eligible": 0, "delta_sends": 0, "full_state_sends": 0,
                       "full_state_cells": 0, "app_acks_sent": 0, "app_acks_received": 0, "invalid_acks": 0,
                       "gc_removed": 0, "acked_sends": 0, "missing_meta": 0, "acks_dropped": 0, "reissues": 0,
                       "unpaired_acks": 0}
        self.peak_store_cells = 0

    # ------------------------------------------------------------------ 확인
    def _apply_ack(self, i: int, j: int, n: int) -> bool:
        if j not in self.sent_max[i] or n > self.sent_max[i][j]:
            self.counts["invalid_acks"] += 1
            return False
        self.A[i][j] = max(self.A[i].get(j, 0), int(n))
        return True

    def _pair_ack(self, i: int, j: int, n: int) -> None:
        """유효한 확인을 실제 발행 하나와 짝짓는다(분자는 짝이 맞는 확인만)."""
        pending = self.issued[i].get(j, {})
        if pending.get(n, 0) > 0:
            pending[n] -= 1
            if not pending[n]:
                del pending[n]
            self.counts["acked_sends"] += 1
        else:
            self.counts["unpaired_acks"] += 1

    def on_other(self, env: Any, message: Any) -> None:
        from sim2d import comm as _comm
        p = message.payload
        if not (isinstance(p, dict) and p.get("b") == self.METHOD_TAG and p.get("t") == "ack"):
            return
        i, j = int(message.receiver), int(message.sender)
        n = p.get("n")
        if message.kind != _comm.MessageKind.PLAN or not valid_ack_number(n):
            self.counts["invalid_acks"] += 1
            return
        n = int(n)
        self.counts["app_acks_received"] += 1
        if self._apply_ack(i, j, n):
            self._pair_ack(i, j, n)

    def on_delivered(self, env: Any, message: Any, added: List[Tuple[int, int, int]]) -> None:
        super().on_delivered(env, message, added)
        transport = env._ensure_transport()
        kind, values = unpack_meta(transport.delivered_meta(transport._key(message)))
        if kind not in ("dcrdt_delta", "dcrdt_full"):
            self.counts["missing_meta"] += 1
            return
        r, j, n = int(message.receiver), int(message.sender), int(values[0])
        if added:                                                # d ⋢ X_r: 새 순번으로 저장(전이 전파)
            cells = message.payload if self.opt["store"] == "whole" else added
            self.D[r][self.c[r]] = _pack(cells)
            self.c[r] += 1
        if self.opt["ack"] == "app":
            self.ack_intents.append((r, j, n))                  # 발행은 enqueue에서(C1)

    # ------------------------------------------------------------------ 주기 동작
    def _full_state(self, env: Any, i: int) -> np.ndarray:
        """자기 믿음의 아는 칸 전부를 int64 (k, 3) 배열(x, y, v)로, (y, x) 오름차순(``np.nonzero``의 행 우선 순서).
        [Gen.3.8 v1.2] ``tolist()``는 이전의 칸 목록과 같다."""
        belief = np.asarray(env.beliefs[i])
        ys, xs = np.nonzero(belief != env.UNKNOWN)
        return np.stack([xs, ys, belief[ys, xs]], axis=1).astype(np.int64)

    def _gc(self, i: int) -> None:
        if not self.A[i]:
            return
        low = min(self.A[i].values())
        stale = [k for k in self.D[i] if k < low]
        for k in stale:
            self.counts["gc_removed"] += len(self.D[i][k])
            del self.D[i][k]

    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        self.require_compact(env)
        if self.opt["ack"] == "transport" and float(getattr(env, "__dict__", {}).get("_gen3_map_drop_prob", 0.0)) > 0.0:
            raise ValueError("delta_crdt ack='transport' (S-DCDONE) needs map_drop_prob = 0: a dropped map still counts as "
                             "done in the transport (spec 8.2 DD7)")
        transport = env._ensure_transport()
        endpoint, export = self.endpoint_export(env)
        if self.rngs is None:
            self.rngs = [robot_rng(env, self.RNG_CONST, i) for i in range(self.n)]
        if self.opt["ack"] == "transport":                     # S-DCDONE: 전송 계층의 done을 확인으로
            for key, (i, j, n) in list(self.out.items()):
                state = transport.message_state(key)
                if state == "pending":
                    continue
                if state == "done" and self._apply_ack(i, j, n):
                    self._pair_ack(i, j, n)                      # 같은 발행의 done 하나(분자 <= 분모)
                del self.out[key]
        for i, j, n in self.ack_intents:                        # 콜백이 기록한 확인 발행
            if endpoint[i] and endpoint[j]:
                self._send_control(env, i, j, {"b": self.METHOD_TAG, "t": "ack", "n": int(n)}, t_s)
                self.counts["app_acks_sent"] += 1
            else:
                self.counts["acks_dropped"] += 1
        self.ack_intents = []
        for i in range(self.n):                                 # 지역 연산(DD5)
            log = env._own_log[i]
            if len(log) > self.own_ptr[i]:
                self.D[i][self.c[i]] = _pack(log[self.own_ptr[i]:])
                self.c[i] += 1
                self.own_ptr[i] = len(log)
        period = float(self.opt["period_s"])
        for i in range(self.n):
            if not (endpoint[i] and export[i]):
                continue
            gc_mode = self.opt["gc"]
            if gc_mode == "fixed" and t_s + _EPS >= self.next_gc[i]:
                self._gc(i)
                self.next_gc[i] = t_s + float(self.opt["gc_period_s"])
            if t_s + _EPS < self.next_ship[i]:
                continue
            self.next_ship[i] = t_s + period
            if gc_mode == "same":                               # 같은 시각이면 수거 뒤 발행
                self._gc(i)
            self.counts["ship_slots"] += 1
            nbrs = self.neighbors(env, i, endpoint)
            if nbrs.size == 0:
                continue
            j = int(nbrs[int(self.rngs[i].integers(nbrs.size))])
            a = self.A[i].get(j, 0)
            if a >= self.c[i]:
                continue
            self.counts["ship_eligible"] += 1
            if not self.D[i] or min(self.D[i]) > a:
                cells = self._full_state(env, i)
                meta = pack_meta("dcrdt_full", self.c[i])
                self.counts["full_state_sends"] += 1
                self.counts["full_state_cells"] += len(cells)
            else:
                cells = _interval_cells([self.D[i][l] for l in range(a, self.c[i]) if l in self.D[i]])
                meta = pack_meta("dcrdt_delta", self.c[i])
                self.counts["delta_sends"] += 1
            if a < self.sent_max[i].get(j, 0):                  # 확인 전 구간을 다시 싣는 재발행(8.4절 reissues)
                self.counts["reissues"] += 1
            key = self._send_map(env, i, j, cells, t_s, meta)
            self.sent_max[i][j] = max(self.sent_max[i].get(j, 0), self.c[i])
            pending = self.issued[i].setdefault(j, {})
            pending[self.c[i]] = pending.get(self.c[i], 0) + 1
            if self.opt["ack"] == "transport":
                self.out[key] = (i, j, self.c[i])
        store = sum(len(v) for d in self.D for v in d.values())
        self.peak_store_cells = max(self.peak_store_cells, store)

    def method_summary(self) -> Dict[str, Any]:
        out = {k: int(v) for k, v in self.counts.items()}
        out["peak_delta_store_cells"] = int(self.peak_store_cells)
        out["exchange_completion"] = (self.counts["acked_sends"],
                                      self.counts["delta_sends"] + self.counts["full_state_sends"])
        return out
