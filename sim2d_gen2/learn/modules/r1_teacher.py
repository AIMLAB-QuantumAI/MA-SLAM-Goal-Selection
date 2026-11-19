"""R1 교사: ``scripts/posttraining_frontier.py``의 R1(로컬 창 frontier 점수)을 **같은 결과로** 재현하고, 고른 목표 칸까지의
경로 칸 목록을 함께 돌려준다(M2a, M2b, M2c가 공유한다. 문서 ``docs/research/proposal/20261118_m2_guidance_notes.md``).

R1의 정의(원본 소스 docstring과 코드를 그대로 옮긴 것, 원본은 "충실한 Yamauchi 재현이 아니다"라고 스스로 밝힌다)
--------------------------------------------------------------------------------------------------------------
* 입력은 정책 관측 ``obs[:, 0:5]``(채널 0 장애물, 채널 1 빈 칸, 둘 다 0이면 미지)과 환경 ``action_mask``뿐이다.
  보조 입력·KNN 채널은 쓰지 않는다. 환경에 접근하지 않는다.
* 창 중심 ``(c, c)``에서 관측된 빈 칸만 지나는 4연결 BFS 거리 ``dist``. 이웃 순서 ``(-1,0), (0,-1), (0,1), (1,0)``.
* 유효 칸 ``a``(행 우선 번호 ``y * W + x``)의 점수 = 창 안 4이웃 중 미지 칸 수 - ``distance_weight`` x ``dist``.
  도달 불가 칸은 건너뛴다. 동점은 낮은 번호(첫 최댓값). 기본 ``distance_weight = 0.1``(원본의 조정하지 않은 대리값).
* 유효 칸이 하나면 그 칸. 도달 가능한 유효 칸이 없으면 가장 낮은 유효 번호.

이 파일에서 더한 것
--------------------
* 경로: 같은 BFS의 "처음 발견한 부모"를 따라 중심에서 목표까지의 칸 번호 목록(양 끝 포함). R1이 쓰는 최단 경로 계산과
  같은 정의다. 목표가 도달 불가이거나(대체 칸) 유효 칸이 없으면 빈 목록과 이유 코드.
* 이유 코드: ``REASON_OK``(점수로 고름), ``REASON_SINGLE``(유효 칸 하나), ``REASON_UNREACHABLE``(도달 가능한 유효 칸 없음,
  가장 낮은 유효 번호), ``REASON_EMPTY``(유효 칸 없음, 목표 -1). 원본은 빈 마스크에서 ``ValueError``를 내지만 교사는 행
  단위로 표시하고 계속한다(학습 버퍼에서 한 행 때문에 전체가 멈추지 않게).
* 비용 측정 훅: 호출마다 걸린 초를 ``last_seconds``·``total_seconds``·``calls``·``rows``에 쌓고, ``from_context``는
  ``ctx.meter.planner(meter_name, 초)``로 학습기 용량 기록(F6)에 남긴다.

E17: 교사는 환경을 읽지도 바꾸지도 않는다. ``from_context``는 ``ctx.obs``와 ``ctx.info["action_mask"]``(이미 만들어진
관측)만 읽는다. 같은 결정 안에서 관측·info 조회 함수를 다시 부르지 않는다.

계산은 numba 커널이다(파이썬 원본은 로봇당 약 1 ms, PPO 미니배치 재계산에서는 너무 느림). 원본 함수와의 동일성은
``reference_select``(원본 임포트)로 시험한다(``tests/gen2/test_m2_guidance.py``).
"""
from __future__ import annotations

import importlib
import importlib.util
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional

import numba as nb
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[3]
R1_SOURCE = PROJECT_ROOT / "scripts" / "posttraining_frontier.py"
TEACHER_NAME = "r1_local_window"
DEFAULT_DISTANCE_WEIGHT = 0.1      # 원본 기본값(조정하지 않은 대리값)

REASON_OK, REASON_SINGLE, REASON_UNREACHABLE, REASON_EMPTY = 0, 1, 2, 3
REASON_NAMES = {REASON_OK: "ok", REASON_SINGLE: "single_valid", REASON_UNREACHABLE: "unreachable_fallback",
                REASON_EMPTY: "empty_mask"}


@nb.njit(cache=False)
def _r1_kernel(occ, free, mask, weight, goals, reasons, path_cells, path_len):  # pragma: no cover - numba
    n, w, _ = occ.shape
    c = w // 2
    cells = w * w
    dist = np.empty((w, w), np.int32)
    parent = np.empty((w, w), np.int32)
    qy = np.empty(cells, np.int32)
    qx = np.empty(cells, np.int32)
    dys = np.array([-1, 0, 0, 1], np.int32)
    dxs = np.array([0, -1, 1, 0], np.int32)
    for i in range(n):
        path_len[i] = 0
        nvalid = 0
        first = -1
        for a in range(cells):
            if mask[i, a]:
                if first < 0:
                    first = a
                nvalid += 1
        if nvalid == 0:
            goals[i] = -1
            reasons[i] = 3
            continue
        for y in range(w):
            for x in range(w):
                dist[y, x] = -1
                parent[y, x] = -1
        if free[i, c, c] == 1.0:
            dist[c, c] = 0
            head = 0
            tail = 0
            qy[tail] = c
            qx[tail] = c
            tail += 1
            while head < tail:
                y = qy[head]
                x = qx[head]
                head += 1
                for k in range(4):
                    ny = y + dys[k]
                    nx = x + dxs[k]
                    if 0 <= ny < w and 0 <= nx < w and free[i, ny, nx] == 1.0 and dist[ny, nx] < 0:
                        dist[ny, nx] = dist[y, x] + 1
                        parent[ny, nx] = y * w + x
                        qy[tail] = ny
                        qx[tail] = nx
                        tail += 1
        if nvalid == 1:
            goals[i] = first
            reasons[i] = 1
        else:
            best = first
            best_score = -np.inf
            found = False
            for a in range(cells):
                if not mask[i, a]:
                    continue
                y = a // w
                x = a % w
                if dist[y, x] < 0:
                    continue
                gain = 0
                for k in range(4):
                    ny = y + dys[k]
                    nx = x + dxs[k]
                    if 0 <= ny < w and 0 <= nx < w and occ[i, ny, nx] == 0.0 and free[i, ny, nx] == 0.0:
                        gain += 1
                score = gain - weight * dist[y, x]
                if score > best_score:
                    best = a
                    best_score = score
                    found = True
            goals[i] = best
            reasons[i] = 0 if found else 2
        g = goals[i]
        gy = g // w
        gx = g % w
        if dist[gy, gx] >= 0:
            length = dist[gy, gx] + 1
            cur = g
            for k in range(length - 1, -1, -1):
                path_cells[i, k] = cur
                cy = cur // w
                cx = cur % w
                cur = parent[cy, cx]
            path_len[i] = length


@dataclass
class TeacherOutput:
    """교사 한 번의 결과. ``goals``: int64 [N](환경 로컬 창 평면 칸, 유효 칸 없음 -1), ``reasons``: int8 [N],
    ``path_cells``: int64 [N, W*W](앞 ``path_len[i]``개가 중심에서 목표까지의 칸, 나머지 -1), ``seconds``: 걸린 초."""

    goals: np.ndarray
    reasons: np.ndarray
    path_cells: np.ndarray
    path_len: np.ndarray
    width: int
    seconds: float

    def path(self, i: int) -> List[int]:
        return [int(v) for v in self.path_cells[i, : int(self.path_len[i])]]

    def goal_map(self) -> np.ndarray:
        """float32 [N, W, W]: 목표 칸 원핫(유효 칸 없음이면 0)."""
        n, w = self.goals.shape[0], self.width
        out = np.zeros((n, w * w), np.float32)
        rows = np.flatnonzero(self.goals >= 0)
        out[rows, self.goals[rows]] = 1.0
        return out.reshape(n, w, w)

    def path_map(self, include_start: bool = True) -> np.ndarray:
        """float32 [N, W, W]: 경로 위 칸 1(``include_start=False``면 시작 칸, 즉 로봇이 있는 창 중심을 뺀다)."""
        n, w = self.goals.shape[0], self.width
        out = np.zeros((n, w * w), np.float32)
        start = 0 if include_start else 1
        for i in range(n):
            k = int(self.path_len[i])
            if k > start:
                out[i, self.path_cells[i, start:k]] = 1.0
        return out.reshape(n, w, w)

    def reason_names(self) -> List[str]:
        return [REASON_NAMES[int(r)] for r in self.reasons]


def _as_numpy(x: Any) -> np.ndarray:
    if hasattr(x, "detach"):
        x = x.detach().cpu().numpy()
    return np.asarray(x)


class R1Teacher:
    """R1의 목표와 경로. ``teacher(obs, mask)``: obs [N, C>=5, W, W](앞 5채널이 환경 관측), mask bool [N, W*W].

    ``distance_weight``: R1 점수의 거리 가중치(기본 0.1, 원본 값). 상태가 없으므로 같은 입력이면 같은 출력이다.
    """

    name = TEACHER_NAME
    info_class = "self"           # 교사 자체는 비학습 계획기(레지스트리 R1과 같은 등급). 교사를 쓰는 모듈이 heuristic_guided다.

    def __init__(self, distance_weight: float = DEFAULT_DISTANCE_WEIGHT) -> None:
        weight = float(distance_weight)
        if not np.isfinite(weight) or weight < 0:
            raise ValueError("distance_weight must be finite and nonnegative")
        self.distance_weight = weight
        self.calls = 0
        self.rows = 0
        self.total_seconds = 0.0
        self.last_seconds = 0.0

    def __call__(self, obs: Any, mask: Any) -> TeacherOutput:
        t0 = time.perf_counter()
        a = _as_numpy(obs)
        m = _as_numpy(mask)
        if a.ndim != 4 or a.shape[1] < 5 or a.shape[2] != a.shape[3] or a.shape[2] % 2 == 0:
            raise ValueError(f"obs must have shape [N, >=5, odd W, W], got {a.shape}")
        n, _c, w, _ = a.shape
        if m.shape != (n, w * w):
            raise ValueError(f"mask must have shape {(n, w * w)}, got {m.shape}")
        occ = np.ascontiguousarray(a[:, 0], dtype=np.float32)
        free = np.ascontiguousarray(a[:, 1], dtype=np.float32)
        maskb = np.ascontiguousarray(m.astype(bool, copy=False))
        goals = np.empty(n, np.int64)
        reasons = np.empty(n, np.int8)
        path_cells = np.full((n, w * w), -1, np.int64)
        path_len = np.zeros(n, np.int64)
        if n:
            _r1_kernel(occ, free, maskb, self.distance_weight, goals, reasons, path_cells, path_len)
        seconds = time.perf_counter() - t0
        self.calls += 1
        self.rows += n
        self.total_seconds += seconds
        self.last_seconds = seconds
        return TeacherOutput(goals=goals, reasons=reasons, path_cells=path_cells, path_len=path_len, width=w,
                             seconds=seconds)

    def from_context(self, ctx, *, meter_name: str = TEACHER_NAME) -> TeacherOutput:
        """``StepContext``에서 이미 만들어진 관측과 환경 마스크만 읽는다(E17). 비용은 ``ctx.meter``에 남긴다."""
        env_mask = ctx.info["action_mask"] if ctx.info is not None and "action_mask" in ctx.info else ctx.env_mask
        out = self(ctx.obs, env_mask)
        if getattr(ctx, "meter", None) is not None:
            ctx.meter.planner(meter_name, out.seconds)
        return out

    def stats(self) -> dict:
        return {"calls": self.calls, "rows": self.rows, "total_seconds": self.total_seconds,
                "seconds_per_call": self.total_seconds / self.calls if self.calls else 0.0,
                "seconds_per_row": self.total_seconds / self.rows if self.rows else 0.0}

    def state_dict(self) -> dict:
        return {"calls": int(self.calls), "rows": int(self.rows), "total_seconds": float(self.total_seconds)}

    def load_state_dict(self, state) -> None:
        self.calls = int(state.get("calls", 0))
        self.rows = int(state.get("rows", 0))
        self.total_seconds = float(state.get("total_seconds", 0.0))


def load_reference_select():
    """원본 ``scripts/posttraining_frontier.select_actions``(읽기 전용 임포트, 동일성 시험용)."""
    try:
        return importlib.import_module("scripts.posttraining_frontier").select_actions
    except Exception:  # noqa: BLE001 - scripts가 이름공간 패키지로 잡히지 않는 실행 위치
        name = "sim2d_gen2_r1_reference"
        if name not in sys.modules:
            spec = importlib.util.spec_from_file_location(name, R1_SOURCE)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            sys.modules[name] = module
        return sys.modules[name].select_actions


def reference_select(obs, mask, *, distance_weight: float = DEFAULT_DISTANCE_WEIGHT) -> np.ndarray:
    """원본 R1의 행동(int64 [N]). 원본처럼 obs는 정확히 5채널, 빈 마스크 행이면 ValueError."""
    select = load_reference_select()
    a = _as_numpy(obs)[:, :5]
    return np.asarray(select(a, {"action_mask": _as_numpy(mask)}, distance_weight=distance_weight), dtype=np.int64)


__all__ = ["R1Teacher", "TeacherOutput", "reference_select", "load_reference_select", "TEACHER_NAME",
           "DEFAULT_DISTANCE_WEIGHT", "REASON_OK", "REASON_SINGLE", "REASON_UNREACHABLE", "REASON_EMPTY",
           "REASON_NAMES"]
