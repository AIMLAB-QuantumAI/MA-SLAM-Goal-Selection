"""[Gen.3.7] Shi형 기준선(Shi 외, IROS 2024 "Real-time Bandwidth-efficient Occupancy Grid Map Synchronization for
Multi-Robot Systems", 명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` 9절 v3.1).

원문 대응(9.1절 SH1~SH10)과 우리가 정한 값(9.2절 SQ1~SQ10)
-------------------------------------------------------------
* SQ1 꾸러미: 로봇마다 지역 자료원(기본 ``env._own_log``, S-OBS-S는 ``env.raw_log``)에 새 칸이 있고 (미포장 칸 ≥ 600) 또는
  (직전 꾸러미 뒤 ``package_s`` 경과)이면 미포장 칸 전부를 한 꾸러미로 묶어 다음 번호(1부터 u16)를 붙여 자기 저장소에 넣는다.
  첫 꾸러미는 직전 꾸러미가 없으므로 새 칸이 생기는 즉시 만든다.
* 번호 상태(SQ5): (출처, 번호)마다 보유(꾸러미 바이트를 가짐, 중계 가능), 덮임(스냅샷으로 칸만 병합, 중계 불가, 요청 안 함),
  없음. 로봇마다 출처별 ``held``(보유)와 ``known``(보유 ∪ 덮임) 구간 집합을 둔다.
* SQ2 요청: 각 로봇은 ``request_s``마다(새 직접 간선이면 즉시 한 번) 1홉 이웃마다 ``PLAN`` ``{"b": "sh", "t": "req",
  "z"}``를 direct로 보낸다. 자기 아닌 모든 출처를 싣고(수신 이력이 없으면 빈 기록 (1, 0, 1, 0)), 창은 출처마다 직전 창 끝
  다음 번호에서 시작해 8구간까지, 최대 번호를 포함한 창에 마지막 표시를 달고 다음 요청은 1번부터 다시 돈다
  (``shi_codec.request_window``).
* SQ3, SQ4 응답: 요청을 받은 모든 이웃이 응답한다. 출처마다 누락 = 창 안 빈 번호 ∪ (마지막이면 창 끝 뒤 번호)이고 응답자가
  **보유**한 번호와의 교집합만 센다. 그 합이 ``theta_fb``("8", "32", "inf")를 넘으면 꾸러미 대신 현재 믿음 전체(스냅샷, 메타
  태그 6과 증명된 덮개)를 보낸다.
* SQ6 지연 억제: 응답자는 요청자마다 직전 회차에 보낸 집합 L과 보류한 집합 W를 기억하고, 누락 p가 p ∈ L, p ∉ W면 이번에는
  보류한다. 회차 끝에 L = 이번에 보낸 것, W = 이번에 보류한 것(후퇴 회차와 빈 회차는 둘 다 빈 집합).
* SQ7 송신 속도 제어: 로봇마다 노드 전체 FIFO 하나(``NodePacer``). 토큰은 초당 β/8 바이트(β = 0.5 x r_floor bit/s, r_floor는
  프로필 속도표의 0보다 큰 최솟값 x ``mac_efficiency``)로 쌓이고, 머리 사본의 바이트 수만큼 토큰이 모이면 발행한다(뒤 사본은
  추월하지 않는다). 같은 요청자의 같은 꾸러미, 같은 대기 스냅샷은 한 번만 넣는다. 요청자의 직접 간선이 사라지면 그 요청자의
  대기 사본을 버리고 센다. 대기열이 비면 토큰은 1초분으로 자른다. 스냅샷 내용과 덮개는 대기열에 넣을 때 고정한다.
* SQ8 표현: ``representation`` = "compact"(Shi-C, 주 비교) 또는 "shi_r"(Shi-R, ``transport`` 표현 태그 1, 9.4절).
* SQ9 융합: 단조 믿음이라 생략. SQ10 전송: 하니스의 규약을 그대로 쓴다(T1 e2e, T2 unreliable).
* 수용(C3): ``accept_map``은 받은 바이트의 메타(태그 5 출처·번호, 태그 6 덮개 형식)만 검사한다.
* 교환 완료율(12.3절): 지도 응답을 하나 이상 받은 요청 / 발행 요청. 요청과 응답의 대응은 기록용 장부로만 잇고 결정에는 쓰지
  않는다.

옵션(OPTION_SCHEMA, 조정 격자 ``scripts/gen3/tune_select.py``의 ``GRID_KEYS``): ``request_s``(T_r), ``theta_fb``, ``package_s``
(t_l). 민감도 팔 옵션: ``representation``(Shi-R), ``source``(S-OBS-S, ``Gen3Env(raw_obs=True)`` 필요).

저장: 받은 꾸러미의 칸은 로봇마다 int16 배열로 보관한다(받은 바이트에서 해독한 칸 그대로).
"""
from __future__ import annotations

import base64
import binascii
import math
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

import numpy as np

from .common import BaselinePolicy, OptionSpec, canonical_cells, pack_meta, unpack_meta
from .shi_codec import (Runs, compact_com3_size, count_runs, cover_ranges, missing_runs, pack_request,
                        pack_snapshot_meta, request_window, unpack_request, unpack_snapshot_meta)

_EPS = 1e-9
#: SQ1 수량 문턱(칸). compact 약 1 MTU.
PACKAGE_CELLS = 600
#: SQ7 β = 0.5 x r_floor.
PACING_FRACTION = 0.5
_REPRESENTATION_TAG = {"compact": 0, "shi_r": 1}


def r_floor_of(profile: Any) -> float:
    """명세 4.1절 정적 하한 속도(bit/s): 속도표의 0보다 큰 최솟값 x ``mac_efficiency``."""
    rates = [float(r) for _t, r in profile.rate_table if float(r) > 0]
    return min(rates) * float(profile.mac_efficiency)


class NodePacer:
    """SQ7 노드 전체 응답 대기열과 토큰(바이트). 항목은 사전이며 ``key``(중복 판정), ``r``(요청자), ``size``(바이트)를 가진다."""

    def __init__(self, rate_bytes_per_s: float) -> None:
        self.rate = float(rate_bytes_per_s)
        self.tokens = 0.0
        self.t: Optional[float] = None
        self.queue: Deque[Dict[str, Any]] = deque()
        self.index: Dict[tuple, Dict[str, Any]] = {}
        self.by_requester: Dict[int, int] = {}

    def accrue(self, t: float) -> None:
        """시각 ``t``까지 토큰을 쌓는다. 대기열이 비어 있으면 1초분으로 자른다."""
        if self.t is not None and t > self.t:
            self.tokens += (t - self.t) * self.rate
        self.t = t if self.t is None else max(self.t, t)
        if not self.queue:
            self.tokens = min(self.tokens, self.rate)

    def find(self, key: tuple) -> Optional[Dict[str, Any]]:
        return self.index.get(key)

    def push(self, entry: Dict[str, Any]) -> bool:
        """같은 키가 대기 중이면 넣지 않고 False."""
        if entry["key"] in self.index:
            return False
        self.queue.append(entry)
        self.index[entry["key"]] = entry
        self.by_requester[entry["r"]] = self.by_requester.get(entry["r"], 0) + 1
        return True

    def drop_requesters(self, lost: Set[int]) -> List[Dict[str, Any]]:
        """요청자 집합 ``lost``의 대기 사본을 모두 버린다."""
        if not lost or not any(r in self.by_requester for r in lost):
            return []
        dropped = [e for e in self.queue if e["r"] in lost]
        self.queue = deque(e for e in self.queue if e["r"] not in lost)
        for e in dropped:
            del self.index[e["key"]]
        for r in lost:
            self.by_requester.pop(r, None)
        return dropped

    def pop_ready(self) -> List[Dict[str, Any]]:
        """머리부터 토큰이 닿는 사본을 꺼낸다(추월 없음)."""
        out = []
        while self.queue and self.tokens + _EPS >= self.queue[0]["size"]:
            e = self.queue.popleft()
            self.tokens -= e["size"]
            del self.index[e["key"]]
            left = self.by_requester[e["r"]] - 1
            if left:
                self.by_requester[e["r"]] = left
            else:
                del self.by_requester[e["r"]]
            out.append(e)
        if not self.queue:
            self.tokens = max(self.tokens, 0.0)
        return out

    def requesters(self) -> Set[int]:
        return set(self.by_requester)


class ShiPolicy(BaselinePolicy):
    IMPLEMENTED = True
    METHOD_TAG = "sh"
    RNG_CONST = 0x5E
    OPTION_SCHEMA = {
        "request_s": OptionSpec("float", 5.0, lo=0.0, lo_open=True),
        "theta_fb": OptionSpec("str", "8", choices=("8", "32", "inf")),
        "package_s": OptionSpec("float", 1.0, lo=0.0, lo_open=True),
        "representation": OptionSpec("str", "compact", choices=("compact", "shi_r")),
        "source": OptionSpec("str", "own_log", choices=("own_log", "raw_log")),
    }

    def __init__(self, num_agents: int, **options: Any) -> None:
        super().__init__(num_agents, **options)
        n = self.n
        self.theta = math.inf if self.opt["theta_fb"] == "inf" else int(self.opt["theta_fb"])
        self.repr_tag = _REPRESENTATION_TAG[self.opt["representation"]]
        # 로봇 i의 상태
        self.cells: List[Dict[Tuple[int, int], np.ndarray]] = [{} for _ in range(n)]   # (출처, 번호) -> int16[k, 3]
        self.held: List[List[Runs]] = [[Runs() for _ in range(n)] for _ in range(n)]
        self.known: List[List[Runs]] = [[Runs() for _ in range(n)] for _ in range(n)]
        self.own_seq = [0] * n
        self.own_ptr = [0] * n
        self.last_pkg_t: List[Optional[float]] = [None] * n
        self.cursor: List[Dict[Tuple[int, int], int]] = [{} for _ in range(n)]           # (이웃, 출처) -> 다음 창 시작
        self.next_req = [0.0] * n
        self.prev_nb: List[Set[int]] = [set() for _ in range(n)]
        self.sent_last: List[Dict[int, Set[Tuple[int, int]]]] = [{} for _ in range(n)]   # SQ6 L(요청자 -> 집합)
        self.withheld_last: List[Dict[int, Set[Tuple[int, int]]]] = [{} for _ in range(n)]  # SQ6 W
        self.pacers: Optional[List[NodePacer]] = None
        self.intents: List[Tuple[int, int, Dict[int, Any], Optional[int]]] = []      # (응답자, 요청자, 창, 요청 번호)
        # 기록(결정에는 쓰지 않는다)
        self.counts = {"packages_created": 0, "requests": 0, "requests_received": 0, "invalid_requests": 0,
                       "requests_unanswerable": 0, "requests_answered_empty": 0, "responses": 0,
                       "package_responses": 0, "duplicate_responses": 0, "fallback_decisions": 0, "fallbacks": 0,
                       "fallback_cells": 0, "snapshots_received": 0, "covered_marks": 0, "suppressed_resends": 0,
                       "queued_duplicates": 0, "dropped_queued_responses": 0, "rejected_meta": 0,
                       "missing_meta": 0}
        self.paced_wait_s = 0.0
        self.store_cells = 0
        self.peak_store_cells = 0
        self._req_of_key: Dict[tuple, int] = {}          # 요청 메시지 키 -> 요청 번호
        self._resp_reqs: Dict[tuple, Set[int]] = {}      # 응답 지도 메시지 키 -> 그 응답이 답한 요청 번호
        self._req_done: Set[int] = set()
        self._size_cache: Dict[Tuple[int, int, int], int] = {}   # (보유 로봇, 출처, 번호) -> 바이트

    # ------------------------------------------------------------------ 보관
    def _hold(self, i: int, src: int, seq: int, cells: np.ndarray) -> bool:
        if not self.held[i][src].add(seq):
            return False
        self.known[i][src].add(seq)
        self.cells[i][(src, seq)] = cells
        self.store_cells += len(cells)
        self.peak_store_cells = max(self.peak_store_cells, self.store_cells)
        return True

    @staticmethod
    def _as_array(cells: Any) -> np.ndarray:
        return np.asarray([[int(x), int(y), int(v)] for x, y, v in cells], dtype=np.int16).reshape(-1, 3)

    def _source_log(self, env: Any, i: int):
        if self.opt["source"] == "raw_log":
            if not hasattr(env, "raw_log"):
                raise ValueError("source=raw_log needs Gen3Env(raw_obs=True) (spec 4.2, S-OBS-S)")
            return env.raw_log[i]
        return env._own_log[i]

    # ------------------------------------------------------------------ SQ1 꾸러미
    def _make_package(self, env: Any, i: int, t_s: float) -> None:
        log = self._source_log(env, i)
        pending = len(log) - self.own_ptr[i]
        if pending <= 0:
            return
        due = self.last_pkg_t[i] is None or t_s + _EPS >= self.last_pkg_t[i] + float(self.opt["package_s"])
        if pending < PACKAGE_CELLS and not due:
            return
        cells = self._as_array(canonical_cells(log[self.own_ptr[i]:]))
        self.own_ptr[i] = len(log)
        if len(cells) == 0:
            return
        if self.own_seq[i] >= 0xFFFF:
            raise RuntimeError("Shi package numbers are u16 (spec 20.1 tag 5)")
        self.own_seq[i] += 1
        self.last_pkg_t[i] = float(t_s)
        self._hold(i, i, self.own_seq[i], cells)
        self.counts["packages_created"] += 1

    # ------------------------------------------------------------------ SQ2 요청
    def _request_payload(self, q: int, j: int) -> Dict[str, Any]:
        entries = []
        for s in range(self.n):
            if s == q:
                continue
            (w0, w1, last, ranges), nxt = request_window(self.known[q][s], self.cursor[q].get((j, s), 1))
            self.cursor[q][(j, s)] = nxt
            entries.append((s, w0, w1, last, ranges))
        return {"b": self.METHOD_TAG, "t": "req", "z": base64.b64encode(pack_request(entries)).decode("ascii")}

    def on_other(self, env: Any, message: Any) -> None:
        p = message.payload
        if not (isinstance(p, dict) and p.get("b") == self.METHOD_TAG and p.get("t") == "req"):
            return
        self.counts["requests_received"] += 1
        try:
            windows = unpack_request(base64.b64decode(str(p["z"]), validate=True), self.n)
        except (KeyError, TypeError, ValueError, binascii.Error):
            self.counts["invalid_requests"] += 1
            return
        req_id = self._req_of_key.get(tuple(env._ensure_transport()._key(message)))
        self.intents.append((int(message.receiver), int(message.sender), windows, req_id))   # 응답은 enqueue에서(C1)

    # ------------------------------------------------------------------ SQ3~SQ7 응답
    def _map_size(self, cells: np.ndarray, meta: bytes) -> int:
        if self.repr_tag == 0:
            return compact_com3_size(cells, len(meta))
        from sim2d import comm as _comm
        from sim2d_gen3.transport import encode_com3
        m = _comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 0, 0.0, cells.tolist())
        return len(encode_com3(m, meta, self.repr_tag))

    def _package_entry(self, i: int, r: int, src: int, seq: int, t_s: float) -> Dict[str, Any]:
        meta = pack_meta("shi_package", src, seq)
        cells = self.cells[i][(src, seq)]
        size = self._size_cache.get((i, src, seq))
        if size is None:
            size = self._size_cache[(i, src, seq)] = self._map_size(cells, meta)
        return {"key": (r, "p", src, seq), "r": r, "kind": "package", "cells": cells, "meta": meta, "size": size,
                "t_in": float(t_s), "reqs": set()}

    def _snapshot_entry(self, env: Any, i: int, r: int, t_s: float) -> Dict[str, Any]:
        belief = np.asarray(env.beliefs[i])
        ys, xs = np.nonzero(belief != env.UNKNOWN)
        cells = np.stack([xs, ys, belief[ys, xs]], axis=1).astype(np.int16).reshape(-1, 3)
        cover = {s: cover_ranges(self.known[i][s]) for s in range(self.n) if self.known[i][s]}
        meta = pack_snapshot_meta(cover)
        return {"key": (r, "s"), "r": r, "kind": "snapshot", "cells": cells, "meta": meta,
                "size": self._map_size(cells, meta), "t_in": float(t_s), "reqs": set()}

    def _respond(self, env: Any, i: int, r: int, windows: Dict[int, Any], req_id: Optional[int], t_s: float,
                 can_serve: np.ndarray) -> None:
        if not can_serve[i, r]:
            self.counts["requests_unanswerable"] += 1
            return
        pacer = self.pacers[i]
        missing: List[Tuple[int, int]] = []
        count = 0
        for s, window in windows.items():
            runs = missing_runs(self.held[i][s], window)
            count += count_runs(runs)
            if count <= self.theta:
                missing.extend((s, p) for a, b in runs for p in range(a, b + 1))
        answered = False
        if count > self.theta:                                   # SQ4 전체 지도 후퇴
            self.counts["fallback_decisions"] += 1
            entry = pacer.find((r, "s"))
            if entry is None:
                entry = self._snapshot_entry(env, i, r, t_s)
                pacer.push(entry)
            else:
                self.counts["queued_duplicates"] += 1
            if req_id is not None:
                entry["reqs"].add(req_id)
            answered = True
            sent, held_back = set(), set()
        else:                                                    # SQ6 목록 비교 뒤 꾸러미
            last_sent = self.sent_last[i].get(r, set())
            last_held = self.withheld_last[i].get(r, set())
            sent, held_back = set(), set()
            for s, p in missing:
                if (s, p) in last_sent and (s, p) not in last_held:
                    held_back.add((s, p))
                    self.counts["suppressed_resends"] += 1
                    continue
                sent.add((s, p))
                entry = pacer.find((r, "p", s, p))
                if entry is None:
                    entry = self._package_entry(i, r, s, p, t_s)
                    pacer.push(entry)
                else:
                    self.counts["queued_duplicates"] += 1
                if req_id is not None:
                    entry["reqs"].add(req_id)
                answered = True
        self.sent_last[i][r] = sent
        self.withheld_last[i][r] = held_back
        if not answered:
            self.counts["requests_answered_empty"] += 1

    def _issue(self, env: Any, i: int, entry: Dict[str, Any], t_s: float) -> None:
        from sim2d import comm as _comm
        transport = env._ensure_transport()
        payload = entry["cells"].tolist()
        env._msg_seq += 1
        message = _comm.Message(_comm.MessageKind.MAP_DELTA, int(i), int(i), int(entry["r"]), env._msg_seq,
                                float(t_s), payload)
        if self.repr_tag:
            transport.enqueue(message, direct=True, meta=entry["meta"], representation=self.repr_tag)
        else:
            transport.enqueue(message, direct=True, meta=entry["meta"])
        self.stats.sent(transport, message, len(payload))
        key = tuple(transport._key(message))
        if entry["reqs"]:
            self._resp_reqs[key] = set(entry["reqs"])
        self.counts["responses"] += 1
        if entry["kind"] == "snapshot":
            self.counts["fallbacks"] += 1
            self.counts["fallback_cells"] += len(payload)
        else:
            self.counts["package_responses"] += 1
        self.paced_wait_s += float(t_s) - entry["t_in"]

    # ------------------------------------------------------------------ 수신
    def _meta_of(self, env: Any, message: Any):
        transport = env._ensure_transport()
        kind, values = unpack_meta(transport.delivered_meta(transport._key(message)))
        if kind == "shi_package":
            src, seq = int(values[0]), int(values[1])
            if src < self.n and seq >= 1:
                return kind, (src, seq)
        elif kind == "shi_snapshot":
            try:
                return kind, unpack_snapshot_meta(values[0], self.n)
            except ValueError:
                pass
        return None, None

    def accept_map(self, env: Any, message: Any) -> bool:
        kind, _ = self._meta_of(env, message)
        if kind is None:
            self.counts["rejected_meta"] += 1
            return False
        return True

    def on_delivered(self, env: Any, message: Any, added: List[Tuple[int, int, int]]) -> None:
        super().on_delivered(env, message, added)
        kind, value = self._meta_of(env, message)
        r = int(message.receiver)
        if kind == "shi_package":
            src, seq = value
            if seq in self.held[r][src]:
                self.counts["duplicate_responses"] += 1
            else:
                self._hold(r, src, seq, self._as_array(message.payload))
        elif kind == "shi_snapshot":
            self.counts["snapshots_received"] += 1
            for src, ranges in value.items():                    # 없음만 덮임으로(보유는 그대로)
                known = self.known[r][src]
                for a, b in ranges:
                    for p in range(a, b + 1):
                        if known.add(p):
                            self.counts["covered_marks"] += 1
        else:
            self.counts["missing_meta"] += 1
        reqs = self._resp_reqs.pop(tuple(env._ensure_transport()._key(message)), None)
        if reqs:
            self._req_done.update(reqs)

    # ------------------------------------------------------------------ 주기 동작
    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        self.require_compact(env)
        endpoint, export = self.endpoint_export(env)
        if self.pacers is None:
            rate = PACING_FRACTION * r_floor_of(env.link_profile) / 8.0
            self.pacers = [NodePacer(rate) for _ in range(self.n)]
        for pacer in self.pacers:
            pacer.accrue(float(t_s))
        adj = np.asarray(env.wire_state.adjacency, dtype=bool)
        can_serve = adj & (endpoint & export)[:, None] & endpoint[None, :]
        np.fill_diagonal(can_serve, False)
        for i in range(self.n):                                  # SQ1
            self._make_package(env, i, t_s)
        intents, self.intents = self.intents, []
        for i, r, windows, req_id in intents:                    # SQ3~SQ6(콜백이 기록한 요청)
            self._respond(env, i, r, windows, req_id, t_s, can_serve)
        period = float(self.opt["request_s"])
        for q in range(self.n):                                  # SQ2
            if not endpoint[q]:
                self.prev_nb[q] = set()
                continue
            nbrs = {int(j) for j in self.neighbors(env, q, endpoint)}
            due = t_s + _EPS >= self.next_req[q]
            targets = nbrs if due else nbrs - self.prev_nb[q]
            if due:
                self.next_req[q] = float(t_s) + period
            for j in sorted(targets):
                key = self._send_control(env, q, j, self._request_payload(q, j), t_s, direct=True)
                self._req_of_key[tuple(key)] = self.counts["requests"]
                self.counts["requests"] += 1
            self.prev_nb[q] = nbrs
        for i, pacer in enumerate(self.pacers):                  # SQ7
            lost = {r for r in pacer.requesters() if not can_serve[i, r]}
            dropped = pacer.drop_requesters(lost)
            self.counts["dropped_queued_responses"] += len(dropped)
            for entry in pacer.pop_ready():
                self._issue(env, i, entry, t_s)

    def method_summary(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {k: int(v) for k, v in self.counts.items()}
        out["paced_wait_s"] = float(self.paced_wait_s)
        out["peak_store_cells"] = int(self.peak_store_cells)
        out["queued_at_end"] = int(sum(len(p.queue) for p in (self.pacers or [])))
        out["exchange_completion"] = (len(self._req_done), self.counts["requests"])
        return out
