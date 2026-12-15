"""[S5] Chari 계열 분산 배낭 기준선 IK(``iknap_dist``)와 절제 변형 IK-B(``iknap_dist`` + ``ik_cap = 'budget'``).

명세: ``docs/research/proposal/20261215_s5_baseline_fidelity_spec.md`` 2.2절(C1~C9), 3.4절(IK1~IK16, IKB1~IKB4).

``HybridRahPolicy``의 하위 클래스이며 모드는 D로 고정한다(``mode_lock = 'direct'``). 메시지 구성, 창, 관문, stall 포기와 되감기,
요약은 하이브리드의 ``_send_direct``가 그대로 맡고, 이 클래스는 **어떤 칸을 보낼지**만 정한다(명세 C8의 훅 네 개).

* ``_direct_plan``: 풀이 주기(``period_s``, ``floor(t / period_s)``가 커진 첫 ``enqueue``)마다 같은 성분 구성원 j에게 줄 선택지를
  만든다. 선택지 k는 후보 칸(대기 칸에서 미결과 수신자가 가진 칸을 뺀 로그 순서 열)의 앞 k묶음(``ik_bundle``칸)이고 효용은 칸 수,
  비용은 그 접두를 기본 D 루프가 낼 메시지 열(``rah_frame_fit``)로 나눠 ``encode_compact``로 부호화한 바이트 합이다(머리 49 B는
  메시지마다 한 번). 다중 선택 배낭(수신자마다 선택지 하나, 합 비용이 용량 이하)을 16 B 올림 가중치와 내림 용량의 동적 계획법으로
  풀어 고른 접두를 ``carry``에 둔다. 모두 들어가면 동적 계획법을 건너뛴다(같은 단위로 판정).
* ``_direct_candidates``: ``carry``에서 미결 칸을 건너뛰고 수신자가 가진 칸은 ``drop``으로 돌려준다(기본 동작과 같은 규칙).
* ``_direct_admit``: 제출 시점에 실제 메시지 길이로 용량을 다시 검사한다(IK15). ``_direct_submitted``: 제출한 칸을 ``carry``에서 빼고
  실제 부호화 바이트를 ``ik_used``에 더한다.

용량은 ``ik_cap = 'rate'``(IK5)이면 ``c x r̂_i x η x period_s / (8 x n̂_dom)`` 바이트, ``'budget'``(IK-B)이면 모듈 B의 남은 허용량
``ByteBudget.remaining(i)``다. IK-B는 ``BUDGET_STRICT``를 참으로 둬 보호 송신 예외와 첫 송신 칸 축소를 끈다(IKB2). 난수를 쓰지 않는다(C5).
"""
from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..share import (HybridRahPolicy, _LazyOptionSchema, rah_frame_fit, s5_base_option_schema, s5_common_cross_check,
                     validate_options)

#: 이 모듈이 더하는 옵션 키.
IK_KEYS = ("ik_cap", "c", "period_s", "ik_bundle", "ik_lookahead", "ik_dp_max_units")
#: 동적 계획법 가중치 단위(바이트)와 용량 단위 수 상한(IK7). 5.5절 (b)의 대체 단계는 상한을 1024로 낮춘다. ``DP_MAX_UNITS``는 옵션
#: ``ik_dp_max_units``의 기본값이고(허용값 ``DP_MAX_UNITS_CHOICES``), 옵션을 주지 않으면 풀이 경로는 상수 4096일 때와 같다.
UNIT_BYTES = 16
DP_MAX_UNITS = 4096
DP_MAX_UNITS_CHOICES = (4096, 1024)
_VARINT_THRESHOLDS = tuple(1 << (7 * k) for k in range(1, 9))
_SHIFT = 1 << 40                                  # 효용을 앞에, 실제 바이트를 뒤에 두는 사전식 비교용 키의 자리 수
_header_cache: List[int] = []


def _vlen(z: np.ndarray) -> np.ndarray:
    """부호 없는 varint(7비트 묶음)의 바이트 수."""
    n = np.ones(z.shape, dtype=np.int64)
    for thr in _VARINT_THRESHOLDS:
        n += (z >= thr)
    return n


def _zigzag(d: np.ndarray) -> np.ndarray:
    return np.where(d >= 0, 2 * d, -2 * d - 1)


def header_bytes() -> int:
    """칸 0개 MAP_DELTA 메시지의 ``encode_compact`` 길이(봉투 45 B + 칸 수 4 B = 49 B). 메시지마다 한 번 든다."""
    if not _header_cache:
        from sim2d import comm as _comm
        from ..transport import encode_compact
        _header_cache.append(len(encode_compact(_comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 0, 0.0, []))))
    return _header_cache[0]


def message_size(xy: np.ndarray) -> int:
    """메시지 하나(칸 순서 ``xy``, 정수 (n, 2))의 ``encode_compact`` 길이. 첫 칸의 차분은 원점 기준이다."""
    n = len(xy)
    prev = np.vstack([np.zeros((1, 2), dtype=np.int64), xy[:-1]]) if n else xy
    coords = int(_vlen(_zigzag(xy - prev)).sum()) if n else 0
    return header_bytes() + coords + (n + 3) // 4


def prefix_costs(xy: np.ndarray, bundle: int, lookahead: int, cap_direct: int, mtu: int,
                 ladder: Sequence[int] = HybridRahPolicy.FRAME_LADDER, sort_cells: bool = False
                 ) -> Tuple[List[int], List[int]]:
    """후보 칸 열 ``xy``(로그 순서, 정수 (n, 2))의 앞 k묶음 접두(k = 1 ... L, L = min(lookahead, ceil(n / bundle)))마다
    (칸 수, 비용) 목록을 돌려준다. 인덱스 0은 k = 0(보내지 않음)이다. 비용은 접두를 ``rah_frame_fit``으로 앞에서부터 자른 메시지
    열의 ``encode_compact`` 길이 합이며 k마다 처음부터 다시 자른다(IK4). 칸 정렬(``sort_cells``)은 메시지마다 (y, x)로 정렬한 뒤 센다."""
    n = len(xy)
    top = min(int(lookahead), -(-n // int(bundle))) if n else 0
    header = header_bytes()
    if sort_cells:
        def size(a: int, b: int) -> int:
            sub = xy[a:b]
            return message_size(sub[np.lexsort((sub[:, 0], sub[:, 1]))])
    else:
        prev = np.vstack([np.zeros((1, 2), dtype=np.int64), xy[:-1]]) if n else xy
        step = (_vlen(_zigzag(xy[:, 0] - prev[:, 0])) + _vlen(_zigzag(xy[:, 1] - prev[:, 1]))) if n else np.zeros(0, np.int64)
        origin = (_vlen(_zigzag(xy[:, 0])) + _vlen(_zigzag(xy[:, 1]))) if n else np.zeros(0, np.int64)
        step[:1] = 0
        cum = np.concatenate([[0], np.cumsum(step)]).tolist()
        origin_l = origin.tolist()

        def size(a: int, b: int) -> int:                     # 머리 + 첫 칸(원점 기준) + 나머지 차분 + 값 2비트
            return header + origin_l[a] + (cum[b] - cum[a + 1]) + (b - a + 3) // 4
    cells, costs = [0], [0]
    for k in range(1, top + 1):
        m = min(k * int(bundle), n)
        a, total = 0, 0
        while a < m:
            take = rah_frame_fit(m - a, cap_direct, mtu, lambda nn, a=a: size(a, a + nn), ladder)
            total += size(a, a + take)
            a += take
        cells.append(m)
        costs.append(total)
    return cells, costs


def dp_units(capacity_bytes: float, unit: int = UNIT_BYTES, max_units: int = DP_MAX_UNITS) -> Tuple[int, int]:
    """(가중치 단위 바이트 u, 용량 단위 수 floor(B / u)). 단위 수가 ``max_units``를 넘으면 u를 ``unit``의 배수 중 단위 수가
    ``max_units`` 이하가 되는 최소값으로 키운다(IK7)."""
    raw = int(math.floor(float(capacity_bytes) / unit))
    mult = raw // (int(max_units) + 1) + 1
    u = unit * mult
    return u, int(math.floor(float(capacity_bytes) / u))


def solve_mckp(weights: Sequence[Sequence[int]], values: Sequence[Sequence[int]], reals: Sequence[Sequence[int]],
               capacity: int) -> List[int]:
    """다중 선택 배낭: 수신자 r마다 선택지 k = 0 ... L_r(``weights[r][k]`` 정수 가중치, ``values[r][k]`` 효용, ``reals[r][k]`` 실제 바이트,
    k = 0은 모두 0) 중 하나를 골라 가중치 합이 ``capacity`` 이하인 범위에서 효용 합을 최대로 한다. 같은 효용에서는 실제 바이트 합이
    작은 쪽, 그다음 앞선 수신자(``weights`` 목록 순서)에게 더 큰 k를 준 쪽(IK8). 접미 동적 계획법과 앞에서부터의 역추적(큰 k 먼저)이다."""
    m, cap = len(weights), int(capacity)
    keys = [[int(v) * _SHIFT - int(b) for v, b in zip(values[r], reals[r])] for r in range(m)]
    dp = [None] * m + [np.zeros(cap + 1, dtype=np.int64)]
    for r in range(m - 1, -1, -1):
        nxt = dp[r + 1]
        cur = nxt.copy()                                   # k = 0
        for k in range(1, len(weights[r])):
            w = int(weights[r][k])
            if w <= cap:
                np.maximum(cur[w:], nxt[:cap + 1 - w] + keys[r][k], out=cur[w:])
        dp[r] = cur
    chosen, c = [], cap
    for r in range(m):
        target = int(dp[r][c])
        for k in range(len(weights[r]) - 1, -1, -1):
            w = int(weights[r][k])
            if w <= c and keys[r][k] + int(dp[r + 1][c - w]) == target:
                chosen.append(k)
                c -= w
                break
    return chosen


def _iknap_schema() -> Dict[str, Any]:
    from .common import OptionSpec as S
    base = HybridRahPolicy.OPTION_SCHEMA
    schema = s5_base_option_schema()
    schema.update({
        "ik_cap": S("str", "rate", choices=("rate", "budget")),
        "c": S("float", 0.5, lo=0.0, hi=1.0, lo_open=True),
        "period_s": S("float", 5.0, lo=0.0, hi=600.0, lo_open=True),
        "ik_bundle": S("int", 50, lo=1, hi=1000),
        "ik_lookahead": S("int", 8, lo=1, hi=8),
        # 파일럿 (b)가 고르는 동적 계획법 용량 단위 수 상한(IK7). 기본 4096이면 옵션이 없던 때와 같다.
        "ik_dp_max_units": S("int", DP_MAX_UNITS, choices=DP_MAX_UNITS_CHOICES),
        # IK-B만 모듈 B를 받는다(명세 C2의 예외). 켜면 ik_cap = 'budget'과 짝이다.
        "mod_budget": S("str", "off", choices=("off", "on")),
        "budget_beta": base["budget_beta"],
        "budget_burst_bytes": base["budget_burst_bytes"],
    })
    return schema


class IKnapPolicy(HybridRahPolicy):
    """``iknap_dist``(IK)와 ``iknap_dist`` + ``ik_cap='budget'``(IK-B). 명세 3.4절."""

    POLICY = "iknap_dist"
    S5_SCHEMA = _LazyOptionSchema(_iknap_schema)

    @classmethod
    def cross_check(cls, given: Dict[str, Any]) -> None:
        s5_common_cross_check(cls.POLICY, given)
        budget = given.get("mod_budget", "off") == "on"
        if given.get("ik_cap", "rate") == "budget" and not budget:
            raise ValueError(f"options of {cls.POLICY!r}: ik_cap='budget' needs mod_budget='on'")
        if budget and given.get("ik_cap", "rate") != "budget":
            raise ValueError(f"options of {cls.POLICY!r}: mod_budget='on' needs ik_cap='budget'")
        extra = sorted(k for k in given if k.startswith("budget_"))
        if extra and not budget:
            raise ValueError(f"options of {cls.POLICY!r}: {extra} need mod_budget='on'")

    def __init__(self, num_agents: int, **options: Any) -> None:
        given = validate_options(self.POLICY, options)
        hybrid = {k: v for k, v in given.items() if k not in IK_KEYS}
        hybrid["mode_lock"] = "direct"                      # D 고정(IK10)
        super().__init__(num_agents, **hybrid)
        self.options = dict(given)
        val = {k: spec.default for k, spec in self.S5_SCHEMA.items() if k in IK_KEYS}
        val.update({k: v for k, v in given.items() if k in IK_KEYS})
        self.ik_cap = str(val["ik_cap"])
        self.c = float(val["c"])
        self.period_s = float(val["period_s"])
        self.ik_bundle = int(val["ik_bundle"])
        self.ik_lookahead = int(val["ik_lookahead"])
        self.ik_dp_max_units = int(val["ik_dp_max_units"])
        self.BUDGET_STRICT = self.ik_cap == "budget"        # IK-B: 보호 송신 예외와 첫 송신 칸 축소를 끈다(IKB2)
        self.carry: Dict[Tuple[int, int], List[int]] = {}   # 이번 풀이 주기에 고른, 아직 내지 못한 칸 위치(로그 순서)
        self.ik_used: Dict[int, int] = {}                   # 이번 풀이 주기에 제출한 부호화 바이트
        self._cap_bytes: Dict[int, float] = {}              # 이번 풀이 주기의 용량 B_i
        self._period_idx: Dict[int, int] = {}
        self._solve_no: Dict[int, int] = {}
        self.ik_solves = self.ik_all_fit_solves = self.ik_zero_capacity_solves = 0
        self.ik_items = self.ik_selected_items = self.ik_selected_cells = 0
        self.ik_cap_bound_periods = self.ik_blocked_cells = self.ik_admit_blocks = 0
        self.ik_used_bytes = 0
        self.ik_capacity_bytes = 0.0
        #: 5.5절 (b) 시운전용: 리스트를 넣으면 풀이마다 (벽시계 초, 동적 계획법 단위 수 W, 단축이면 0)을 덧붙인다. 행에는 쓰지 않는다.
        self.solve_log: Optional[List[Tuple[float, int]]] = None

    # ------------------------------------------------------------------ 훅(명세 C8)
    def _direct_plan(self, env: Any, transport: Any, i: int, t: float, comp: np.ndarray) -> None:
        from .common import BaselinePolicy
        own = env._own_log[i]
        members = [int(j) for j in np.flatnonzero(comp == comp[i])
                   if int(j) != i and BaselinePolicy.can_send_map(env, i, int(j))]
        for j in members:
            self._queue_new_direct(i, j, len(own))
        idx = int(math.floor(t / self.period_s + 1e-9))
        if idx <= self._period_idx.get(i, -1):              # IK6: floor(t / period_s)가 커진 첫 enqueue에서만 푼다
            return
        self._period_idx[i] = idx
        started = time.perf_counter() if self.solve_log is not None else 0.0
        units = self._solve(env, i, members, own)
        if self.solve_log is not None and units is not None:
            self.solve_log.append((time.perf_counter() - started, int(units)))

    def _direct_candidates(self, pair: Tuple[int, int], own: Any, pend: List[int], busy: set,
                           has: Any) -> Tuple[List[int], List[int]]:
        carried = self.carry.get(pair)
        if not carried:
            return [], []
        cand: List[int] = []
        drop: List[int] = []
        for p in carried:
            if p in busy:
                continue
            if ((own[p][0] << 16) | own[p][1]) in has:
                drop.append(p)
                continue
            cand.append(p)
            if len(cand) >= self.cap_direct:
                break
        if drop:
            gone = set(drop)
            self.carry[pair] = [p for p in carried if p not in gone]
        return cand, drop

    def _direct_admit(self, i: int, j: int, t: float, payload: list) -> bool:
        cap = self._cap_bytes.get(i)
        if cap is None:
            return True
        from sim2d import comm as _comm
        from ..transport import encode_compact
        size = len(encode_compact(_comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, 0, t, payload)))
        if self.ik_used.get(i, 0) + size > cap:             # IK15: 풀이 뒤 구성이 달라져 용량을 넘는 제출은 이월한다
            self.ik_admit_blocks += 1
            return False
        return True

    def _direct_submitted(self, pair: Tuple[int, int], cand: List[int], nbytes: int, t: float) -> None:
        carried = self.carry.get(pair)
        if carried:
            gone = set(cand)
            self.carry[pair] = [p for p in carried if p not in gone]
        self.ik_used[pair[0]] = self.ik_used.get(pair[0], 0) + int(nbytes)
        self.ik_used_bytes += int(nbytes)

    # ------------------------------------------------------------------ 풀이
    def capacity(self, env: Any, i: int) -> Optional[float]:
        """풀이 주기 용량 B_i(바이트). IK5: ``c x r̂_i x η x period_s / (8 x n̂_dom)``, IK-B(IKB1): 모듈 B의 남은 허용량. 이웃이 없으면 None."""
        if self.ik_cap == "budget":
            return float(self.budget.remaining(i))
        rate = self.robot_rate(env, i)
        if rate is None or rate <= 0:
            return None
        return self.c * float(rate) * self._eta * self.period_s / (8.0 * max(1, int(self._domains.get(i, 1))))

    def _candidates(self, i: int, members: List[int], own: Any) -> List[Tuple[int, List[int]]]:
        """IK1: 수신자 j마다 후보 칸 위치(대기 칸에서 미결과 수신자가 가진 칸을 뺀 로그 순서 열, 최대 ``ik_lookahead x ik_bundle``칸).
        수신자가 가진 칸은 기본 동작처럼 대기에서 지운다. 후보 상한이 후보를 잘랐으면 ``ik_cap_bound_periods``를 올린다."""
        limit = self.ik_lookahead * self.ik_bundle
        out: List[Tuple[int, List[int]]] = []
        bound = False
        for j in members:
            pair = (i, j)
            pend = self.pending_D.get(pair)
            if not pend:
                continue
            busy = {p for _k, ps, _t in self.out_D.get(pair, []) for p in ps}
            has = self.has.get(pair, ())
            pos: List[int] = []
            drop: List[int] = []
            for p in pend:
                if p in busy:
                    continue
                if ((own[p][0] << 16) | own[p][1]) in has:
                    drop.append(p)
                    continue
                if len(pos) >= limit:
                    bound = True
                    break
                pos.append(p)
            if drop:
                self._dropped_direct(pair, own, drop)
                gone = set(drop)
                self.pending_D[pair] = [p for p in pend if p not in gone]
            if pos:
                out.append((j, pos))
        if bound:
            self.ik_cap_bound_periods += 1
        return out

    def _solve(self, env: Any, i: int, members: List[int], own: Any) -> Optional[int]:
        """한 풀이 주기: 옛 ``carry``와 ``ik_used``를 버리고 새로 고른다. 풀었으면 동적 계획법 단위 수(단축이면 0), 아니면 None."""
        for j in range(self.n):
            old = self.carry.pop((i, j), None)
            if old:
                self.ik_blocked_cells += len(old)           # 주기 경계에서 버린 칸은 pending_D에 남아 다시 경쟁한다
        self.ik_used[i] = 0
        if not members:
            return None
        cap = self.capacity(env, i)
        if cap is None:                                     # 이웃이 없으면 풀지 않는다
            return None
        cands = self._candidates(i, members, own)
        if not cands:
            return None
        mtu = int(env.protocol.mtu)
        cells: List[List[int]] = []
        costs: List[List[int]] = []
        for _j, pos in cands:
            xy = np.array([[own[p][0], own[p][1]] for p in pos], dtype=np.int64)
            c_k, w_k = prefix_costs(xy, self.ik_bundle, self.ik_lookahead, self.cap_direct, mtu, self.FRAME_LADDER,
                                    self.sort_cells)
            cells.append(c_k)
            costs.append(w_k)
        u, cap_units = dp_units(cap, max_units=self.ik_dp_max_units)
        weights = [[-(-b // u) for b in w] for w in costs]
        k_no = self._solve_no.get(i, 0)
        self._solve_no[i] = k_no + 1
        order = sorted(range(len(cands)), key=lambda r: (cands[r][0] - i - k_no) % self.n)   # IK8 동점 회전
        units = 0
        if sum(w[-1] for w in weights) <= cap_units:        # IK7 단축: 모두 들어가면 모든 수신자에게 최대 선택지
            chosen = {r: len(weights[r]) - 1 for r in range(len(cands))}
            self.ik_all_fit_solves += 1
        else:
            picked = solve_mckp([weights[r] for r in order], [cells[r] for r in order], [costs[r] for r in order], cap_units)
            chosen = {r: k for r, k in zip(order, picked)}
            units = cap_units
        self.ik_solves += 1
        self.ik_items += len(cands)
        self.ik_capacity_bytes += float(cap)
        self._cap_bytes[i] = float(cap)
        taken = 0
        for r, (j, pos) in enumerate(cands):
            k = chosen[r]
            if k > 0:
                self.carry[(i, j)] = pos[:cells[r][k]]
                self.ik_selected_items += 1
                self.ik_selected_cells += cells[r][k]
                taken += 1
        if taken == 0:
            self.ik_zero_capacity_solves += 1
        return units

    # ------------------------------------------------------------------ 기록(IK16)
    def extra_summary(self) -> Dict[str, Any]:
        out = super().extra_summary()
        out.update({"ik_solves": int(self.ik_solves), "ik_all_fit_solves": int(self.ik_all_fit_solves),
                    "ik_zero_capacity_solves": int(self.ik_zero_capacity_solves), "ik_items": int(self.ik_items),
                    "ik_selected_items": int(self.ik_selected_items), "ik_selected_cells": int(self.ik_selected_cells),
                    "ik_cap_bound_periods": int(self.ik_cap_bound_periods), "ik_blocked_cells": int(self.ik_blocked_cells),
                    "ik_admit_blocks": int(self.ik_admit_blocks), "ik_used_bytes": int(self.ik_used_bytes),
                    "ik_capacity_bytes": float(self.ik_capacity_bytes),
                    "ik_cap_fill_ratio": (float(self.ik_used_bytes / self.ik_capacity_bytes)
                                          if self.ik_capacity_bytes > 0 else None)})
        return out
