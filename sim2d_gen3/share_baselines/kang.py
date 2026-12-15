"""[S5] Kang and Chung 계열 기준선: KF 실패 폴백(``kang_fallback``)과 KT 전환 규칙(``kang_timer``).

명세: ``docs/research/proposal/20261215_s5_baseline_fidelity_spec.md`` 2.2절(C1~C9), 2.3절(시간), 3.1~3.3절(KF1~KF10, KT1~KT8).

두 정책은 ``HybridRahPolicy``의 하위 클래스다. 송신, 창, 관문, stall 포기와 되감기, ``has`` 장부, 요약은 하이브리드 그대로이고
**모드를 정하는 규칙**만 바꾼다. ``RULE_MODE = True``이므로 ``HybridRahPolicy._update_modes``가 모드를 ``_rule_mode``에 맡기고, D 모드
지도 메시지의 정산 결과(``done``, ``stall``, ``exhausted``)는 ``_on_direct_outcome``으로 들어온다(명세 C8). 모듈 L, G, B와 부하
규칙(θ, 체류)은 없다(C2). 난수를 쓰지 않는다(C5).

시간은 초로 센다(2.3절). 정산은 ``enqueue``에서 ``_update_modes`` 뒤에 일어나므로 사건의 결과는 다음 ``enqueue``의 모드에 반영된다
(한 마이크로스텝 지연, C9). 실패 계수는 쌍 (i, j)마다(``scope='pair'``) 또는 로봇마다(``'robot'``) 두고, 간격이 ``retry_s``
이상인 실패만 센다(KF5). 쌍 계수는 마지막으로 센 실패에서 ``2 x retry_s``를 넘으면 지운다(2.4절 13행). 성분 이탈과 능력 상실로는
지우지 않는다.

* KF: D로 시작해 센 실패가 ``fail_limit``에 차면 R로 가고 진입 시각에서 ``phase_s`` 뒤 D로 돌아온다. R 중의 정산은 세지 않는다.
* KT: 같은 진입 신호이나 미결 집합(실패한 D 메시지의 칸 중 수신자가 아직 확인하지 않은 칸)이 있는 동안만 진입 시각 기준
  ``phase_s`` 간격으로 R과 D를 교대하고, 미결 집합이 비면 D로 돌아가 멈춘다.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from ..share import HybridRahPolicy, _LazyOptionSchema, s5_base_option_schema, s5_common_cross_check, validate_options

#: 이 모듈이 더하는 옵션 키(나머지는 하이브리드 스키마에서 모듈, 문턱, 고정 키를 뺀 사본).
KANG_KEYS = ("retry_s", "fail_limit", "phase_s", "scope")
_EPS = 1e-9


def _kang_schema() -> Dict[str, Any]:
    from .common import OptionSpec as S
    schema = s5_base_option_schema()
    schema.update({
        "retry_s": S("float", 20.0, lo=0.0, hi=3600.0, lo_open=True),
        "fail_limit": S("int", 3, lo=1, hi=100),
        "phase_s": S("float", 60.0, lo=0.0, hi=36000.0, lo_open=True),
        "scope": S("str", "pair", choices=("pair", "robot")),
    })
    return schema


class _KangBase(HybridRahPolicy):
    """KF와 KT가 나누는 실패 계수와 옵션(KF3~KF6, KT1)."""

    RULE_MODE = True
    POLICY = ""
    S5_SCHEMA = _LazyOptionSchema(_kang_schema)

    @classmethod
    def cross_check(cls, given: Dict[str, Any]) -> None:
        s5_common_cross_check(cls.POLICY, given)

    def __init__(self, num_agents: int, **options: Any) -> None:
        given = validate_options(self.POLICY, options)
        super().__init__(num_agents, **{k: v for k, v in given.items() if k not in KANG_KEYS})
        self.options = dict(given)                          # 기록에는 준 옵션만(환경 요약의 ``options``)
        val = {k: spec.default for k, spec in self.S5_SCHEMA.items() if k in KANG_KEYS}
        val.update({k: v for k, v in given.items() if k in KANG_KEYS})
        self.retry_s = float(val["retry_s"])
        self.fail_limit = int(val["fail_limit"])
        self.phase_s = float(val["phase_s"])
        self.scope = str(val["scope"])
        #: 계수(키는 ``scope = pair``이면 쌍 (i, j), ``robot``이면 로봇 i)와 마지막으로 센 실패 시각.
        self.fail_count: Dict[Any, int] = {}
        self.last_fail_t: Dict[Any, float] = {}
        self._keys_of: Dict[int, Set[Any]] = {}              # 로봇 -> 계수가 있는 키
        self.fail_events = self.counted_failures = self.r_entries = 0
        self.nonzero_clears = self.chain_expiries = 0

    # ------------------------------------------------------------------ 계수(KF3~KF6)
    def _key(self, pair: Tuple[int, int]) -> Any:
        return (int(pair[0]), int(pair[1])) if self.scope == "pair" else int(pair[0])

    def _drop_key(self, key: Any) -> None:
        self.fail_count.pop(key, None)
        self.last_fail_t.pop(key, None)
        owner = key[0] if isinstance(key, tuple) else key
        keys = self._keys_of.get(owner)
        if keys is not None:
            keys.discard(key)

    def _expire_key(self, key: Any, t: float) -> None:
        """KF5: ``scope = pair``의 쌍 계수는 마지막으로 센 실패에서 ``2 x retry_s``를 넘으면 지운다(정확히 2 x retry_s는 잇는다)."""
        if self.scope != "pair":
            return
        last = self.last_fail_t.get(key)
        if last is not None and t - last > 2.0 * self.retry_s + _EPS:
            self._drop_key(key)
            self.chain_expiries += 1

    def _expire_robot(self, i: int, t: float) -> None:
        for key in list(self._keys_of.get(i, ())):
            self._expire_key(key, t)

    def _count_failure(self, key: Any, t: float) -> None:
        """KF5: 만료 검사를 먼저 하고, 마지막으로 센 실패에서 ``retry_s`` 이상 지났을 때만(첫 실패는 센다) 계수를 올린다."""
        self._expire_key(key, t)
        last = self.last_fail_t.get(key)
        if last is None or t - last >= self.retry_s - _EPS:
            self.fail_count[key] = self.fail_count.get(key, 0) + 1
            self.last_fail_t[key] = float(t)
            self._keys_of.setdefault(key[0] if isinstance(key, tuple) else key, set()).add(key)
            self.counted_failures += 1

    def _clear_on_done(self, key: Any) -> None:
        if key in self.fail_count:
            if self.fail_count[key] > 0:
                self.nonzero_clears += 1
            self._drop_key(key)

    def _clear_robot(self, i: int) -> None:
        for key in list(self._keys_of.get(i, ())):
            self._drop_key(key)

    def _signal(self, i: int) -> bool:
        """KF6: 어느 키든 센 실패가 ``fail_limit``에 찼는가(쌍 범위는 어느 한 쌍, 로봇 범위는 로봇 계수)."""
        return any(self.fail_count.get(key, 0) >= self.fail_limit for key in self._keys_of.get(i, ()))

    def _is_relay(self, i: int) -> bool:
        return bool(self.mode) and self.mode[i] == "R"

    def _record(self, prefix: str) -> Dict[str, Any]:
        return {f"{prefix}_fail_events": int(self.fail_events), f"{prefix}_counted_failures": int(self.counted_failures),
                f"{prefix}_r_entries": int(self.r_entries), f"{prefix}_nonzero_clears": int(self.nonzero_clears),
                f"{prefix}_chain_expiries": int(self.chain_expiries)}


class KangFallbackPolicy(_KangBase):
    """``kang_fallback``(KF): HSBR형 실패 폴백. 명세 3.2절 KF1~KF10."""

    POLICY = "kang_fallback"

    def _rule_mode(self, env: Any, comm_state: Any, i: int, rho: Optional[float], t: float, first: bool) -> str:
        if first:                                           # KF2: 시작은 D(하이브리드의 ρ̂ 시작 모드를 덮는다)
            return "D"
        if self.mode[i] == "R":                             # KF7: 진입 시각 t_e에서 phase_s초 뒤 D로
            return "D" if t - self.since[i] >= self.phase_s - _EPS else "R"
        if self._signal(i):                                 # KF5, KF6: 진입 판정이 만료 검사보다 먼저
            self.r_entries += 1
            self._clear_robot(i)
            return "R"
        self._expire_robot(i, t)
        return "D"

    def _on_direct_outcome(self, env: Any, pair: Tuple[int, int], kind: str, positions: List[int], t: float) -> None:
        if self._is_relay(pair[0]):                         # KF8: R 중의 정산 결과는 세지 않는다
            return
        key = self._key(pair)
        if kind == "done":                                  # KF4: 성공은 그 계수 단위만 지운다
            self._clear_on_done(key)
            return
        self.fail_events += 1                               # stall 포기 또는 재전송 소진
        self._count_failure(key, t)

    def extra_summary(self) -> Dict[str, Any]:
        out = super().extra_summary()
        out.update(self._record("kf"))
        return out


class KangTimerPolicy(_KangBase):
    """``kang_timer``(KT): Kang 전환 규칙. 명세 3.3절 KT1~KT8."""

    POLICY = "kang_timer"

    def __init__(self, num_agents: int, **options: Any) -> None:
        super().__init__(num_agents, **options)
        #: KT3: 실패한 D 메시지의 칸 키. 모드와 만료와 무관하며 ``has``에 든 칸이 미결 집합에서 빠진다.
        self.failed: Dict[Tuple[int, int], Set[int]] = {}
        #: 교대 중인 로봇 -> {"t_e": 진입 시각, "k": 지금 위상 번호(짝수 R, 홀수 D)}.
        self._alt: Dict[int, Dict[str, Any]] = {}
        self.alt_phases = self.alt_phases_out_comp = self.stops = self.max_undelivered = 0
        self.entry_skipped = 0

    # ------------------------------------------------------------------ 미결 집합(KT3)
    def _undelivered(self, env: Any, comp: np.ndarray, i: int) -> Tuple[int, bool]:
        """U_i의 칸 수와 U_i가 성분 밖 구성원의 칸으로만 이루어졌는지. ``can_send_map(env, i, j)``가 참인 j만 센다."""
        from .common import BaselinePolicy
        union: Set[int] = set()                             # 구성원이 달라도 같은 칸은 한 번만 센다(합집합)
        out_only = True
        for j in range(self.n):
            cells = self.failed.get((i, j))
            if not cells or not BaselinePolicy.can_send_map(env, i, j):
                continue
            left = cells - self.has.get((i, j), set())
            if len(left) != len(cells):                     # 확인된 칸은 다시 세지 않는다(has는 줄지 않는다)
                if left:
                    self.failed[(i, j)] = left
                else:
                    del self.failed[(i, j)]
            if left:
                union |= left
                if comp[i] >= 0 and comp[j] == comp[i]:
                    out_only = False
        total = len(union)
        if total > self.max_undelivered:
            self.max_undelivered = total
        return total, out_only

    def _clear_failed(self, i: int) -> None:
        for j in range(self.n):
            self.failed.pop((i, j), None)

    def _end_alternation(self, i: int) -> None:
        self._alt.pop(i, None)
        self._clear_failed(i)
        self._clear_robot(i)

    def _count_phase(self, out_only: bool) -> None:
        self.alt_phases += 1
        if out_only:
            self.alt_phases_out_comp += 1

    # ------------------------------------------------------------------ 규칙 훅
    def _rule_mode(self, env: Any, comm_state: Any, i: int, rho: Optional[float], t: float, first: bool) -> str:
        if first:                                           # KF2와 같은 D 시작
            return "D"
        alt = self._alt.get(i)
        if alt is not None:                                 # KT5: 미결 집합이 비면 끝내고 D로, 아니면 위상 경계에서 맞바꾼다
            total, out_only = self._undelivered(env, self._components(env, comm_state), i)
            if total == 0:
                self.stops += 1
                self._end_alternation(i)
                return "D"
            k = int(math.floor((t - alt["t_e"]) / self.phase_s + _EPS))
            if k > alt["k"]:                                # KT2, KT4: t_e + k phase_s에서 교대
                alt["k"] = k
                self._count_phase(out_only)
            return "R" if alt["k"] % 2 == 0 else "D"
        if self._signal(i):                                 # KT1: 진입 신호 판정이 먼저
            total, out_only = self._undelivered(env, self._components(env, comm_state), i)
            if total == 0:                                  # 신호가 섰어도 미결이 없으면 진입하지 않는다
                self.entry_skipped += 1
                self._clear_robot(i)
                self._clear_failed(i)
                return "D"
            self.r_entries += 1
            self._alt[i] = {"t_e": float(t), "k": 0}
            self._count_phase(out_only)
            self._clear_robot(i)
            return "R"
        self._expire_robot(i, t)
        return "D"

    def _on_direct_outcome(self, env: Any, pair: Tuple[int, int], kind: str, positions: List[int], t: float) -> None:
        i = int(pair[0])
        key = self._key(pair)
        if kind == "done":
            self._clear_on_done(key)
            return
        self.fail_events += 1                               # KT3: 정산이 어느 모드에서 일어나든 칸을 기록한다
        own = env._own_log[i]
        self.failed.setdefault((i, int(pair[1])), set()).update((own[p][0] << 16) | own[p][1] for p in positions)
        if i not in self._alt:                              # 교대 중에는 진입 계수를 세지 않는다
            self._count_failure(key, t)

    def extra_summary(self) -> Dict[str, Any]:
        out = super().extra_summary()
        out.update(self._record("kt"))
        out.update({"kt_alt_phases": int(self.alt_phases), "kt_alt_phases_out_comp": int(self.alt_phases_out_comp),
                    "kt_stops": int(self.stops), "kt_max_undelivered": int(self.max_undelivered),
                    "kt_entry_skipped": int(self.entry_skipped)})
        return out
