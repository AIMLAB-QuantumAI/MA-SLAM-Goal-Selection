"""[Gen.3.8] ``hybrid_rah`` 모드 규칙의 모듈 L(손실 인지 R 전환), G(직접 도달 D 허용), B(로봇별 바이트 예산).

사전등록 ``docs/research/proposal/20261207_gen38_prereg.md`` 3.3~3.5절과 6.2절. 세 클래스는 순수 상태 기계다: 환경과 전송을
읽거나 쓰지 않고 난수를 쓰지 않는다. 정책(``sim2d_gen3.share.HybridRahPolicy``)이 관측을 넣고(``observe_*``) 결정을 묻고
(``filter_mode``, ``allows``) 기록을 읽는다(``summary``).

상태 ``on``은 결정을 바꾸고, ``shadow``는 "켰다면 했을 일"만 기록한다. ``locked``(``mode_lock``)인 L, G는 ``on``이어도
``shadow``처럼 기록만 한다. 기록의 가중치는 로봇-초(``enqueue``의 dt)다.
"""
from __future__ import annotations

import math
from collections import deque
from typing import Any, Deque, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np

#: 6.2절 가상 걸쇠의 φ 문턱 {0.050, 0.075, ..., 0.500}.
PHI_GRID = tuple((50 + 25 * k) / 1000 for k in range(19))
#: 6.2절 G 가상 발동의 κ 문턱 {0.50, 0.55, ..., 1.00}.
KAPPA_GRID = tuple((10 + k) / 20 for k in range(11))
#: 6.2절 B 가상 초과 계수의 β 격자.
BETA_GRID = (1.15, 1.05)
#: 가상 걸쇠 "해제" 설정의 ψ_lo(사전등록 3.3절 고정값).
VIRTUAL_PSI_LO = 0.10
#: [0, 1] 신호 막대그림 칸 수. ρ̂ 막대그림은 [0, 5] 500칸과 넘침 1칸.
UNIT_BINS = 100
RHO_BINS = 500


def unit_bin(v: float) -> int:
    """[0.00, 0.01), ..., [0.99, 1.00]의 칸 번호(1.0은 마지막 칸). 칸 경계의 부동소수 오차(0.29 x 100)를 흡수한다."""
    return min(int(v * 100 + 1e-9), UNIT_BINS - 1)


def rho_bin(v: float) -> int:
    return RHO_BINS if v > 5.0 else min(int(v * 100 + 1e-9), RHO_BINS - 1)


class _Latch:
    """걸쇠 하나. ``since``는 해제로 창을 비운 시점의 결과 누계다(그 뒤의 결과만 창으로 본다)."""
    __slots__ = ("phi", "unlatch", "psi_lo", "latched", "since")

    def __init__(self, n: int, phi: float, unlatch: bool, psi_lo: float) -> None:
        self.phi, self.unlatch, self.psi_lo = float(phi), bool(unlatch), float(psi_lo)
        self.latched = [False] * n
        self.since = [0] * n


class LossSwitch:
    """L(3.3절): D 모드 종단 실패율 f̂_D와 1홉 시도 손실률 q̂_1로 R 걸쇠를 걸고 푼다."""

    def __init__(self, num_agents: int, state: str, *, phi_hi: float, window: int, min_n: int, rho_max: float,
                 psi_lo: float, unlatch: bool, q_window_s: float, q_min_n: int, locked: bool = False) -> None:
        n = int(num_agents)
        self.state = str(state)
        self.acts = self.state == "on" and not locked
        self.window, self.min_n, self.rho_max = int(window), int(min_n), float(rho_max)
        self.q_window_s, self.q_min_n = float(q_window_s), int(q_min_n)
        self.outcomes: List[Deque[bool]] = [deque(maxlen=self.window) for _ in range(n)]
        self.total = [0] * n                                    # 창에 넣은 결과 누계
        self._queued: List[List[Tuple[int, int, bool]]] = [[] for _ in range(n)]
        self._snapshots: List[Deque[Tuple[float, np.ndarray, np.ndarray]]] = [deque() for _ in range(n)]
        self.main = _Latch(n, phi_hi, unlatch, psi_lo)           # 설정값의 걸쇠(on이면 실제 걸쇠)
        self.virtual: Dict[str, List[_Latch]] = {} if self.acts else {
            "unlatch": [_Latch(n, v, True, VIRTUAL_PSI_LO) for v in PHI_GRID],
            "nounlatch": [_Latch(n, v, False, VIRTUAL_PSI_LO) for v in PHI_GRID]}
        self.virtual_s = {name: [0.0] * len(PHI_GRID) for name in self.virtual}
        self.changed_p_robot_s = 0.0
        self.reason_switches = self.latch_count = self.unlatch_count = 0
        self.hist_fd = [0.0] * UNIT_BINS
        self.hist_q1 = [0.0] * UNIT_BINS

    # ------------------------------------------------------------------ 관측
    def observe_outcome(self, i: int, j: int, seq: int, failed: bool) -> None:
        """로봇 i의 D 모드 지도 메시지 하나의 결과를 대기열에 넣는다(``flush``가 창에 넣는다)."""
        self._queued[i].append((int(j), int(seq), bool(failed)))

    def flush(self) -> None:
        """대기열을 (수신자, 메시지 순번) 오름차순으로 창에 넣는다."""
        for i, queued in enumerate(self._queued):
            if not queued:
                continue
            for _j, _seq, failed in sorted(queued):
                self.outcomes[i].append(failed)
            self.total[i] += len(queued)
            queued.clear()

    def observe_snapshot(self, i: int, t: float, timeouts: np.ndarray, samples: np.ndarray) -> None:
        """자기 연결 (i, j) 전체의 (``timeouts``, ``samples``) 누계 사본. 기준 사본보다 오래된 것은 버린다."""
        snaps = self._snapshots[i]
        snaps.append((float(t), np.array(timeouts, dtype=np.int64), np.array(samples, dtype=np.int64)))
        while len(snaps) > 1 and snaps[1][0] <= t - self.q_window_s:
            snaps.popleft()

    # ------------------------------------------------------------------ 신호
    def fail_rate(self, i: int, since: Optional[int] = None) -> Optional[float]:
        """f̂_D: 최근 N_L개 결과(걸쇠 해제로 비운 뒤의 것)의 실패 비율. m_L개 미만이면 None. ``since``를 생략하면 실제 창(``on``은
        설정 걸쇠가 비운 창, 그 밖에는 비우지 않은 창)이다."""
        if since is None:
            since = self.main.since[i] if self.acts else 0
        window = self.outcomes[i]
        k = min(len(window), self.total[i] - since)
        if k < self.min_n:
            return None
        return sum(window[-1 - m] for m in range(k)) / k

    def loss_ratio(self, i: int, t: float, neighbours: np.ndarray) -> Optional[float]:
        """q̂_1: 지금 1홉 이웃에 대한 최근 T_q초의 Δtimeouts / (Δtimeouts + Δsamples). 분모가 m_q 미만이면 None."""
        snaps = self._snapshots[i]
        if not snaps or len(neighbours) == 0:
            return None
        _t, timeouts, samples = snaps[-1]
        d_out, d_sample = timeouts[neighbours], samples[neighbours]
        if snaps[0][0] <= t - self.q_window_s:                  # 기준 사본(없으면 (0, 0))
            d_out, d_sample = d_out - snaps[0][1][neighbours], d_sample - snaps[0][2][neighbours]
        num = int(d_out.sum())
        den = num + int(d_sample.sum())
        return num / den if den >= self.q_min_n else None

    # ------------------------------------------------------------------ 결정
    def _advance(self, latch: _Latch, i: int, p: str, rho: Optional[float], kappa: Optional[float],
                 q1: Optional[float]) -> Optional[bool]:
        """한 번의 갱신은 한 방향만 본다. 걸었으면 True, 풀었으면 False, 그대로면 None."""
        if latch.latched[i]:
            if latch.unlatch and q1 is not None and q1 <= latch.psi_lo:
                latch.latched[i] = False
                latch.since[i] = self.total[i]
                return False
            return None
        if p != "D" or rho is None or not rho <= self.rho_max or kappa is None or not kappa < 1.0:
            return None
        f = self.fail_rate(i, latch.since[i])
        if f is not None and f >= latch.phi:
            latch.latched[i] = True
            return True
        return None

    def filter_mode(self, i: int, p: str, rho: Optional[float], kappa: Optional[float], q1: Optional[float],
                    dt: float) -> Tuple[str, Optional[str]]:
        """3.2절 4단계. 돌려주는 값은 (제안 모드, 사유 'loss' 또는 None)."""
        f = self.fail_rate(i)
        if f is not None and p == "D":
            self.hist_fd[unit_bin(f)] += dt
        if q1 is not None:
            self.hist_q1[unit_bin(q1)] += dt
        change = self._advance(self.main, i, p, rho, kappa, q1)
        if change is True:
            self.latch_count += 1
        elif change is False:
            self.unlatch_count += 1
        for name, latches in self.virtual.items():
            acc = self.virtual_s[name]
            for k, latch in enumerate(latches):
                self._advance(latch, i, p, rho, kappa, q1)
                if latch.latched[i] and p == "D":
                    acc[k] += dt
        if not self.main.latched[i]:
            return p, None
        if p != "R":
            self.changed_p_robot_s += dt
        return ("R", "loss") if self.acts else (p, None)

    # ------------------------------------------------------------------ 기록
    def summary(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"changed_p_robot_s": float(self.changed_p_robot_s),
                               "reason_switches": int(self.reason_switches), "latch_count": int(self.latch_count),
                               "unlatch_count": int(self.unlatch_count), "hist_fD": list(self.hist_fd),
                               "hist_q1": list(self.hist_q1)}
        if self.virtual:
            out["virtual"] = {name: {f"{v:.3f}": float(s) for v, s in zip(PHI_GRID, acc)}
                              for name, acc in self.virtual_s.items()}
        return out


class ReachAdmit:
    """G(3.4절): 직접 도달 비 κ가 κ_min 이상이면 R 제안을 D로 바꾼다."""

    def __init__(self, state: str, *, kappa_min: float, design_a: bool, locked: bool = False) -> None:
        self.state = str(state)
        self.acts = self.state == "on" and not locked
        self.kappa_min, self.design_a = float(kappa_min), bool(design_a)
        self.changed_p_robot_s = 0.0
        self.reason_switches = 0
        self.hist_kappa = [0.0] * UNIT_BINS
        self.virtual_s = [0.0] * len(KAPPA_GRID)

    @staticmethod
    def ratio(adjacency_row: np.ndarray, comp: np.ndarray, endpoint: np.ndarray, i: int) -> Optional[float]:
        """κ_i = |N_i| / |M_i|. M_i는 같은 성분의 끝점 구성원, N_i는 그중 자기 링크 행의 1홉 이웃."""
        if comp[i] < 0:
            return None
        members = (comp == comp[i]) & np.asarray(endpoint, dtype=bool)
        members[i] = False
        count = int(members.sum())
        if count == 0:
            return None
        return int((members & np.asarray(adjacency_row, dtype=bool)).sum()) / count

    def filter_mode(self, p: str, kappa: Optional[float], dt: float) -> Tuple[str, Optional[str]]:
        """3.2절 3단계. 돌려주는 값은 (제안 모드, 사유 'reach' 또는 None)."""
        if p != "R" or kappa is None:
            return p, None
        self.hist_kappa[unit_bin(kappa)] += dt
        if not self.design_a:
            return p, None
        for k, v in enumerate(KAPPA_GRID):
            if kappa >= v:
                self.virtual_s[k] += dt
        if not kappa >= self.kappa_min:
            return p, None
        self.changed_p_robot_s += dt
        return ("D", "reach") if self.acts else (p, None)

    def summary(self) -> Dict[str, Any]:
        return {"changed_p_robot_s": float(self.changed_p_robot_s), "reason_switches": int(self.reason_switches),
                "hist_kappa": list(self.hist_kappa),
                "virtual": {f"{v:.2f}": float(s) for v, s in zip(KAPPA_GRID, self.virtual_s)}}


class ByteBudget:
    """B(3.5절): 전대전 등가 허용량 A_i, 사용량 S_i, 쌍별 첫 송신 키 집합 F_ij."""

    #: 제출 메시지의 구성. ``protected``는 첫 송신 칸만 실은 지도, 나머지는 예산 송신이다.
    KINDS = ("protected", "summary", "with_relay", "resend_only")

    def __init__(self, num_agents: int, state: str, *, beta: float, burst_bytes: int) -> None:
        n = int(num_agents)
        self.state = str(state)
        self.acts = self.state == "on"
        self.beta, self.burst_bytes = float(beta), int(burst_bytes)
        self.allowance = [0] * n
        self.used = [0] * n
        self._cursor: Dict[Tuple[int, int], int] = {}
        self._first: Dict[Tuple[int, int], Set[int]] = {}
        self.deferred_map = self.deferred_summary = self.trimmed_sends = 0
        self.protected_bytes = self.budget_bytes = 0
        self.virtual = {f"{b:.2f}": {kind: {"n": 0, "bytes": 0} for kind in self.KINDS[1:]} for b in BETA_GRID}

    # ------------------------------------------------------------------ 관측
    def cursor(self, i: int, j: int) -> int:
        return self._cursor.get((i, j), 0)

    def observe_allowance(self, i: int, j: int, nbytes: int, upto: int) -> None:
        """전대전이었다면 (i, j)에 만들었을 메시지의 바이트를 A_i에 더하고 커서를 ``upto``로 옮긴다."""
        self.allowance[i] += int(nbytes)
        self._cursor[(i, j)] = int(upto)

    def first_keys(self, i: int, j: int) -> Set[int]:
        """F_ij: i가 j에게 지도로 한 번이라도 제출한 자기 칸 키."""
        return self._first.get((i, j), set())

    def observe_submit(self, i: int, j: int, nbytes: int, kind: str, own_keys: Iterable[int]) -> None:
        """제출 하나. 가상 초과 계수는 제출 전의 S_i로 센다(6.2절)."""
        if kind == "protected":
            self.protected_bytes += int(nbytes)
        else:
            self.budget_bytes += int(nbytes)
            for beta in BETA_GRID:
                if not self.allows(i, nbytes, beta):
                    cell = self.virtual[f"{beta:.2f}"][kind]
                    cell["n"] += 1
                    cell["bytes"] += int(nbytes)
        self.used[i] += int(nbytes)
        keys = list(own_keys)
        if keys:
            self._first.setdefault((i, j), set()).update(keys)

    # ------------------------------------------------------------------ 결정
    def allows(self, i: int, nbytes: int, beta: Optional[float] = None) -> bool:
        beta = self.beta if beta is None else beta
        return self.used[i] + int(nbytes) <= beta * self.allowance[i] + self.burst_bytes

    def remaining(self, i: int) -> int:
        """[S5] IK-B의 용량 B_i = max(0, floor(β A_i + B0 - S_i)). :meth:`allows`와 같은 허용량 식이다(명세 IKB1)."""
        return max(0, int(math.floor(self.beta * self.allowance[i] + self.burst_bytes - self.used[i])))

    # ------------------------------------------------------------------ 기록
    def summary(self) -> Dict[str, Any]:
        return {"deferred_map": int(self.deferred_map), "deferred_summary": int(self.deferred_summary),
                "trimmed_sends": int(self.trimmed_sends), "protected_bytes": int(self.protected_bytes),
                "budget_bytes": int(self.budget_bytes), "sum_A": int(sum(self.allowance)),
                "sum_S": int(sum(self.used)),
                "virtual": {b: {k: dict(v) for k, v in kinds.items()} for b, kinds in self.virtual.items()}}
