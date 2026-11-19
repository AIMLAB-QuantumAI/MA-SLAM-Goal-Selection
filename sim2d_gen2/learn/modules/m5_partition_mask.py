"""M5m 영역 분할 마스크(레지스트리 이름 ``voronoi_mask``, 슬롯 ``mask_modifiers``).

근거 카드: Hu 2020(``hu_2020_voronoi_multirobot_exploration_drl.md``, 이웃 로봇 위치로 동적 Voronoi 분할을 만들고 자기 분할 안의
프런티어만 후보로 삼음, 알고리즘 1), RACER(``zhou_2023_racer_multi_uav.md``, 셀 소유권으로 작업을 나눔). 이 모듈은 Hu 2020의
"자기 분할 안의 후보만"을 학습 정책의 행동 마스크에 옮긴 것이다. RACER의 CVRP 분배와 짝 협상은 구현하지 않는다.

정의
----
로봇 ``i``의 마스크 유효 칸(로컬 창 평면 번호)마다 그 칸의 지도 좌표를 구하고, ``i``와 **같은 통신 성분의 활성 로봇** 중 가장
가까운 로봇을 소유자로 정한다. ``i``는 자기가 소유한 유효 칸만 남긴다.

* 거리 척도 ``metric``:
  - ``belief_path``(기본): R3(``sim2d_gen2.baselines.FrontierBaseline._voronoi``)와 **같은 정의**. 로봇 ``i``의 믿음 계획 지도
    위 4연결 BFS 경로 거리, 각 팀원 칸에서 시작. 닿지 않는 칸은 큰 값, 동점은 낮은 로봇 인덱스. 같은 ``_Context``(R3의 믿음
    쪽 보기, BFS 캐시)를 그대로 쓴다. 차이: R3는 지도 전체의 frontier 칸을 나누고, 이 모듈은 창 안 마스크 유효 칸만 나눈다.
  - ``euclidean``: 지도 칸과 팀원 칸 사이의 유클리드 거리 제곱(믿음 지도를 쓰지 않음, 동점은 낮은 로봇 인덱스).
* 정보: 같은 성분 팀원의 위치는 정보 구조 I0에서 이미 즉시 공유된다. 자기 믿음 지도만 쓴다. 정보 등급 ``self``.
* 혼자인 로봇(성분 크기 1)과 활성이 아닌 로봇은 마스크를 바꾸지 않는다.
* 폴백: 자기 영역에 유효 칸이 하나도 없으면 원래 마스크를 그대로 쓰고 ``fallbacks``를 1 늘린다(코어 안전장치까지 가지 않는다).
* 서로소성: ``euclidean``이면 같은 성분의 로봇들이 남긴 칸은 지도 좌표에서 겹치지 않는다(같은 위치 집합, 같은 거리, 같은 동점
  규칙). ``belief_path``는 로봇마다 **자기 믿음 지도**로 거리를 재므로(전송 모드에서는 믿음이 로봇마다 다름) 겹칠 수 있다.
  믿음이 같으면 겹치지 않는다. 실제 겹침 칸 수를 ``overlap_cells``로 센다(폴백 로봇 제외).

끄기: 방법에서 ``voronoi_mask``를 빼면 B0와 같다. ``enabled=False``로 만들면 입력 마스크를 그대로 돌려준다.
행동 공간: 창 칸(``cell_codec``, 마스크 폭 = 창 넓이)이면 행동 번호가 곧 칸이다. 그 밖의 코덱(M1 ``node_codec``)은 코어가
``ctx.action_cells``(I1, 정책 행동 -> 창 칸, 없는 행동 -1)를 채워 주면 그 칸으로 소유를 판정한다. 노드 공간에서는 같은 성분
로봇들이 남긴 노드의 **대표 칸**이 서로소가 된다(``euclidean``, 또는 믿음이 같을 때의 ``belief_path``). 사상이 없으면 오류.
통계(``stats()``)는 누적 규약이다(체크포인트 상태에 들어 있고 읽어도 0으로 되돌리지 않는다).
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from ..protocols import MaskModifier, StepContext

METRICS = ("belief_path", "euclidean")


class VoronoiMask(MaskModifier):
    """같은 통신 성분 안 Voronoi 분할로 행동 마스크를 자기 영역에 한정한다(M5m)."""

    info_class = "self"

    def __init__(self, name: str = "voronoi_mask", metric: str = "belief_path", gain_filter: bool = True,
                 enabled: bool = True, context: Optional[Mapping[str, Any]] = None) -> None:
        if metric not in METRICS:
            raise ValueError(f"metric must be one of {METRICS}, got {metric!r}")
        self.name = name
        self.metric = metric
        self.gain_filter = bool(gain_filter)     # R3 _Context 인자(여기서는 frontier를 쓰지 않아 결과에 영향 없음)
        self.enabled = bool(enabled)
        self.calls = 0
        self.robot_decisions = 0     # 마스크를 실제로 나눈 로봇-결정 수(성분 크기 2 이상, 활성)
        self.fallbacks = 0
        self.overlap_cells = 0
        self.last: Dict[str, Any] = {}

    # ---------------------------------------------------------------- state
    def state_dict(self) -> Dict[str, Any]:
        return {"calls": self.calls, "robot_decisions": self.robot_decisions, "fallbacks": self.fallbacks,
                "overlap_cells": self.overlap_cells}

    def load_state_dict(self, state: Mapping[str, Any]) -> None:
        if not state:
            return
        self.calls = int(state["calls"])
        self.robot_decisions = int(state["robot_decisions"])
        self.fallbacks = int(state["fallbacks"])
        self.overlap_cells = int(state["overlap_cells"])

    def stats(self) -> Dict[str, float]:
        rd = max(1, self.robot_decisions)
        return {"calls": float(self.calls), "robot_decisions": float(self.robot_decisions),
                "fallbacks": float(self.fallbacks), "fallback_rate": self.fallbacks / rd,
                "overlap_cells": float(self.overlap_cells)}

    # ---------------------------------------------------------------- core
    def owners(self, view, i: int, comp: np.ndarray, gx: np.ndarray, gy: np.ndarray) -> np.ndarray:
        """지도 칸 ``(gx, gy)``들의 소유 로봇 번호(``comp`` 원소). ``view``는 R3 ``_Context``."""
        comp = np.asarray(comp, dtype=np.int64)       # 오름차순(낮은 인덱스 우선 동점 규칙)
        if self.metric == "euclidean":
            dx = gx[None, :] - view.pos[comp, 0][:, None]
            dy = gy[None, :] - view.pos[comp, 1][:, None]
            d = dx * dx + dy * dy
        else:
            big = np.iinfo(np.int32).max
            rows = []
            for j in comp:
                dj = view.bfs(i, int(view.pos[j, 0]), int(view.pos[j, 1]))
                vals = dj[gy, gx].astype(np.int64)
                rows.append(np.where(vals >= 0, vals, big))
            d = np.stack(rows)
        return comp[np.argmin(d, axis=0)]

    def __call__(self, mask: np.ndarray, ctx: StepContext) -> np.ndarray:
        from sim2d_gen2.baselines import _Context
        mask = np.asarray(mask, dtype=bool)
        self.calls += 1
        out = mask.copy()
        if not self.enabled:
            return out
        env = ctx.env
        view = _Context(env, self.gain_filter)
        window, half = view.window, view.half
        action_cells = getattr(ctx, "action_cells", None)
        if action_cells is not None:
            action_cells = np.asarray(action_cells, dtype=np.int64)
            if action_cells.shape != mask.shape:
                raise ValueError(f"ctx.action_cells must have the mask shape {mask.shape}, got {action_cells.shape}")
        elif mask.shape[1] != window * window:
            raise NotImplementedError(f"voronoi_mask works on window-cell actions ({window * window}); got "
                                      f"{mask.shape[1]} actions and no ctx.action_cells mapping from the codec")
        h, w = int(env.map_height), int(env.map_width)
        kept: Dict[int, np.ndarray] = {}
        fallbacks = 0
        decided = 0
        for comp in view.components:
            if comp.size < 2:
                continue
            for i in comp:
                i = int(i)
                valid = np.flatnonzero(mask[i])
                if valid.size == 0:
                    continue
                decided += 1
                cells = valid if action_cells is None else action_cells[i, valid]   # 정책 행동 -> 창 칸(I1)
                cy, cx = np.divmod(np.maximum(cells, 0), window)
                gx = view.pos[i, 0] + cx - half
                gy = view.pos[i, 1] + cy - half
                inside = (cells >= 0) & (gx >= 0) & (gx < w) & (gy >= 0) & (gy < h)
                own = np.zeros(valid.size, dtype=bool)
                if inside.any():
                    owner = self.owners(view, i, comp, gx[inside], gy[inside])
                    own[inside] = owner == i
                if not own.any():
                    fallbacks += 1          # 자기 영역에 유효 칸이 없다: 원래 마스크 유지
                    continue
                row = np.zeros_like(mask[i])
                row[valid[own]] = True
                out[i] = row
                kept[i] = gy[own] * w + gx[own]
        overlap = 0
        for comp in view.components:
            members = [int(i) for i in comp if int(i) in kept]
            for a in range(len(members)):
                for b in range(a + 1, len(members)):
                    overlap += int(np.intersect1d(kept[members[a]], kept[members[b]]).size)
        self.robot_decisions += decided
        self.fallbacks += fallbacks
        self.overlap_cells += overlap
        self.last = {"robot_decisions": decided, "fallbacks": fallbacks, "overlap_cells": overlap,
                     "kept_global": {k: v.copy() for k, v in kept.items()}}
        return out


__all__ = ["VoronoiMask", "METRICS"]
