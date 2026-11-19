"""M1: frontier 군집 노드 후보와 노드 어텐션·포인터 정책(계획서 3절 M1, 정보 등급 ``self``).

구성 요소(레지스트리 이름):

* ``frontier_nodes`` -> :class:`FrontierNodes` (관측 모듈, ``channel_mode="extras"``): 로봇별 노드 목록과 노드 특징.
* ``node_codec`` -> :class:`NodeCodec` (디코더): 정책 행동 번호(노드 0..K-1) <-> 환경 평면 칸 번호.
* ``node_attention`` -> :class:`NodeAttentionPolicy` (정책): 노드 인코더 MLP + 자기 어텐션 + 포인터 헤드 + 가치 헤드.

노드 정의(한 로봇, 한 결정. 입력은 ``ctx.obs``의 33x33 창과 ``ctx.info["action_mask"]``뿐이다):

1. 창 관측 채널 0(장애물·창 밖·고장 로봇 오버레이)과 1(알려진 자유 칸)에서 미지 칸 = 둘 다 0인 칸.
2. 후보 칸 P = 환경 유효 마스크가 허용하는 칸 중 **frontier 칸**(4이웃에 미지 칸이 있는 칸, 정의는
   ``sim2d_gen2/baselines.py``의 frontier와 같음. 이득 조건 ``ig >= frontier_min_gain``은 환경 마스크가 이미 건다).
   P가 비면 **폴백**: P = 환경 유효 칸 전체(환경 마스크의 대체 규칙이 준 "frontier에 가장 가까운 칸" 또는 "제자리"를
   그대로 포함한다. 따라서 노드는 항상 환경이 받아들이는 칸이다).
3. P를 8연결(기본) 성분으로 묶되 ``tile_size`` 격자 칸을 넘지 않게 자른다(같은 격자 칸 안에서만 연결).
4. 군집마다 대표 칸 = 군집 칸 중 군집 중심(칸 좌표 평균)에 가장 가까운 칸(동점은 낮은 평면 번호). 군집 칸은 모두
   환경 유효 칸이므로 대표 칸도 유효하다.
5. 군집이 K개를 넘으면 (군집 크기 큰 순, 대표 칸 경로 거리 짧은 순, 평면 번호 작은 순)으로 앞의 K개만 남긴다.
6. 환경 마스크가 한 칸도 허용하지 않는 행(환경 커널상 생기지 않음)은 노드가 없고, 정책 마스크 규칙(유효 행동이 없으면
   0번을 연다, ``policies._masked``)에 따라 0번 노드가 골라지면 코덱은 평면 칸 0을 낸다. B0가 같은 상황에서 칸 0을
   고르는 것과 같은 동작이다.

노드 특징(``NODE_FEATURES``, 모두 관측 ``ctx.obs``와 유효 마스크에서 계산, 단위는 칸):

====  ==================  =====================================================================================
번호  이름                정의
====  ==================  =====================================================================================
0     ``dx``              대표 칸 x - 창 중앙 x, 반창(``window // 2``)으로 나눔. [-1, 1]
1     ``dy``              대표 칸 y - 창 중앙 y, 반창으로 나눔. [-1, 1]
2     ``path``            창 안 자유 칸(채널 1) 4연결 BFS 경로 길이(칸) / (2 x 반창), 상한 4. 닿지 않으면 4
3     ``euclid``          중앙에서 대표 칸까지 유클리드 거리(칸) / 반창
4     ``size``            log(1 + 군집 칸 수) / log(1 + 창 칸 수)
5     ``unknown``         대표 칸 주변 (2r+1)^2 정사각형(창 안) 중 미지 칸 비율, r = ``utility_radius``
6     ``mate``            대표 칸에서 창 안 이웃 로봇(채널 3, 환경 KNN 목록)까지 최소 유클리드 거리 / 반창, 상한 2.
                          창 안에 이웃이 없으면 2
7     ``is_frontier``     노드가 frontier 칸 군집이면 1, 폴백 군집이면 0
8     ``is_centre``       대표 칸이 로봇 자신의 칸(제자리)이면 1
====  ==================  =====================================================================================

이력 특징(직전 결정에서 같은 노드를 골랐는지, 방문 횟수 등)은 쓰지 않는다. 관측에 없는 상태를 만들지 않기 위함이다.
정책은 여기에 ``concat`` 관측 모듈 채널(예: M2a 안내 채널)을 대표 칸에서 읽은 값을 노드 특징으로 덧붙이고, 환경 보조
벡터 ``aux``(이웃 KNN 특징, 자기 상태, frontier 방향 힌트)를 모든 노드 임베딩에 더한다(B0가 모든 칸에 더하는 것과 같은
정보).

공유 설정: 노드 정의 손잡이(``max_nodes``, ``tile_size``, ``connectivity``, ``utility_radius``)는 :class:`NodeParams` 하나로
``FrontierNodes``와 ``NodeCodec``이 함께 쓴다. 두 팩토리는 같은 규칙(:func:`resolve_node_params`)으로 값을 정한다:
생성자 인자 > ``context["method"]["module_options"]["frontier_nodes"]`` > 기본값. ``module_options``는 P의
``ExperimentSpec.method``에는 아직 없는 키이며(확장 요청, 노트 문서 참고) 사전 spec에서만 쓸 수 있다.

정책 손잡이(``d_model``, 층, 헤드, ``logit_clip``, ``use_map_context``)는 생성자 인자다. I1(2026-11-18)부터 학습기
``assembly.build_policy``가 ``method.module_options.node_attention``을 키워드로 넘기므로 spec에서 바꿀 수 있다. 노드 정의 손잡이도
``ExperimentSpec.method.module_options.frontier_nodes``(점 표기 ``method.module_options.frontier_nodes.max_nodes``)로 정식 지원된다.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Mapping, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from numba import njit

from ..policies import B0Policy, _masked, count_trainable
from ..protocols import ActionCodec, ObservationModule, StepContext

NODE_FEATURES = ("dx", "dy", "path", "euclid", "size", "unknown", "mate", "is_frontier", "is_centre")
N_NODE_FEATURES = len(NODE_FEATURES)
PATH_CAP = 4.0
MATE_CAP = 2.0
DEFAULT_NODE_KEY = "frontier_nodes"


# ---------------------------------------------------------------------------------------------------- parameters
@dataclass(frozen=True)
class NodeParams:
    """노드 정의 손잡이. 기본값의 근거는 ``docs/research/proposal/20261118_m1_nodes_notes.md`` 3절."""

    max_nodes: int = 32          # 계획서 3절 M1 "최대 K개, 기본 32"
    tile_size: int = 6           # 임의 선택, 민감도 대상(0이면 격자 자르기 없음)
    connectivity: int = 8        # 임의 선택(4 또는 8)
    utility_radius: int = 5      # team.lidar_radius_cells 기본 5와 같게 둔 임의 선택, 민감도 대상

    def __post_init__(self) -> None:
        if int(self.max_nodes) < 1:
            raise ValueError(f"max_nodes must be >= 1, got {self.max_nodes!r}")
        if int(self.tile_size) < 0:
            raise ValueError(f"tile_size must be >= 0, got {self.tile_size!r}")
        if int(self.connectivity) not in (4, 8):
            raise ValueError(f"connectivity must be 4 or 8, got {self.connectivity!r}")
        if int(self.utility_radius) < 0:
            raise ValueError(f"utility_radius must be >= 0, got {self.utility_radius!r}")

    def to_dict(self) -> Dict[str, int]:
        return {k: int(v) for k, v in asdict(self).items()}


def resolve_node_params(context: Optional[Mapping[str, Any]] = None, owner: str = DEFAULT_NODE_KEY,
                        **overrides: Any) -> NodeParams:
    """생성자 인자(None이 아닌 것) > ``context["method"]["module_options"][owner]`` > 기본값."""
    values: Dict[str, Any] = {}
    method = (context or {}).get("method") or {}
    options = (method.get("module_options") or {}) if isinstance(method, Mapping) else {}
    from_spec = options.get(owner) or {}
    if not isinstance(from_spec, Mapping):
        raise TypeError(f"method.module_options.{owner} must be a mapping, got {type(from_spec).__name__}")
    fields = set(NodeParams.__dataclass_fields__)
    for key, value in from_spec.items():
        if key not in fields:
            raise ValueError(f"method.module_options.{owner}.{key} is not a node parameter ({sorted(fields)})")
        values[key] = int(value)
    for key, value in overrides.items():
        if value is not None:
            values[key] = int(value)
    return NodeParams(**values)


# ---------------------------------------------------------------------------------------------------- kernel
@njit(cache=True)
def _nodes_kernel(obstacle, free, mate, env_mask, k_max, tile, conn8, util_r, cells, exists, feats, n_raw, fallback):
    """로봇별 노드. 입력 [A, W, W](float32 0/1), env_mask [A, W*W]. 출력 배열을 채운다."""
    n_agents = obstacle.shape[0]
    w = obstacle.shape[1]
    n_cells = w * w
    half = w // 2
    centre = half * w + half
    path_norm = 2.0 * max(half, 1)
    size_norm = math.log(1.0 + n_cells)
    dist = np.empty(n_cells, dtype=np.int64)
    queue = np.empty(n_cells, dtype=np.int64)
    cand = np.zeros(n_cells, dtype=np.bool_)
    label = np.empty(n_cells, dtype=np.int64)
    sizes = np.zeros(n_cells, dtype=np.int64)
    sum_x = np.zeros(n_cells, dtype=np.float64)
    sum_y = np.zeros(n_cells, dtype=np.float64)
    best = np.empty(n_cells, dtype=np.int64)
    best_d = np.empty(n_cells, dtype=np.float64)
    keys = np.empty(n_cells, dtype=np.int64)
    mates_x = np.empty(n_cells, dtype=np.int64)
    mates_y = np.empty(n_cells, dtype=np.int64)
    big = np.int64(n_cells + 2)
    for a in range(n_agents):
        # ---- BFS path distance over known free cells from the centre (4-connected, inside the window)
        for c in range(n_cells):
            dist[c] = -1
        head = 0
        tail = 0
        if free[a, half, half] > 0.5:
            dist[centre] = 0
            queue[0] = centre
            tail = 1
        while head < tail:
            c = queue[head]
            head += 1
            cy = c // w
            cx = c - cy * w
            for d in range(4):
                nx = cx
                ny = cy
                if d == 0:
                    ny = cy - 1
                elif d == 1:
                    ny = cy + 1
                elif d == 2:
                    nx = cx - 1
                else:
                    nx = cx + 1
                if 0 <= nx < w and 0 <= ny < w:
                    nc = ny * w + nx
                    if dist[nc] < 0 and free[a, ny, nx] > 0.5:
                        dist[nc] = dist[c] + 1
                        queue[tail] = nc
                        tail += 1
        # ---- candidate cells: env-valid frontier cells, else every env-valid cell (fallback)
        n_cand = 0
        for c in range(n_cells):
            cand[c] = False
            if not env_mask[a, c]:
                continue
            cy = c // w
            cx = c - cy * w
            if free[a, cy, cx] <= 0.5:
                continue
            near = False
            if cy > 0 and free[a, cy - 1, cx] <= 0.5 and obstacle[a, cy - 1, cx] <= 0.5:
                near = True
            elif cy < w - 1 and free[a, cy + 1, cx] <= 0.5 and obstacle[a, cy + 1, cx] <= 0.5:
                near = True
            elif cx > 0 and free[a, cy, cx - 1] <= 0.5 and obstacle[a, cy, cx - 1] <= 0.5:
                near = True
            elif cx < w - 1 and free[a, cy, cx + 1] <= 0.5 and obstacle[a, cy, cx + 1] <= 0.5:
                near = True
            if near:
                cand[c] = True
                n_cand += 1
        is_frontier = 1.0
        if n_cand == 0:
            for c in range(n_cells):
                if env_mask[a, c]:
                    cand[c] = True
                    n_cand += 1
            is_frontier = 0.0
            fallback[a] = True
        if n_cand == 0:
            n_raw[a] = 0
            continue
        # ---- connected pieces of the candidates, never crossing a tile border
        for c in range(n_cells):
            label[c] = -1
        n_lab = 0
        for s in range(n_cells):
            if not cand[s] or label[s] >= 0:
                continue
            label[s] = n_lab
            sizes[n_lab] = 0
            sum_x[n_lab] = 0.0
            sum_y[n_lab] = 0.0
            head = 0
            tail = 1
            queue[0] = s
            sy0 = s // w
            sx0 = s - sy0 * w
            ty = sy0 // tile if tile > 0 else 0
            tx = sx0 // tile if tile > 0 else 0
            while head < tail:
                c = queue[head]
                head += 1
                cy = c // w
                cx = c - cy * w
                sizes[n_lab] += 1
                sum_x[n_lab] += cx
                sum_y[n_lab] += cy
                for dy in range(-1, 2):
                    for dx in range(-1, 2):
                        if dx == 0 and dy == 0:
                            continue
                        if not conn8 and dx != 0 and dy != 0:
                            continue
                        nx = cx + dx
                        ny = cy + dy
                        if nx < 0 or nx >= w or ny < 0 or ny >= w:
                            continue
                        if tile > 0 and (ny // tile != ty or nx // tile != tx):
                            continue
                        nc = ny * w + nx
                        if cand[nc] and label[nc] < 0:
                            label[nc] = n_lab
                            queue[tail] = nc
                            tail += 1
            n_lab += 1
        n_raw[a] = n_lab
        # ---- representative: the cell nearest to the piece centroid (ties: lowest flat index, cells ascend)
        for l in range(n_lab):
            best[l] = -1
            best_d[l] = np.inf
        for c in range(n_cells):
            l = label[c]
            if l < 0:
                continue
            cy = c // w
            cx = c - cy * w
            mx = sum_x[l] / sizes[l]
            my = sum_y[l] / sizes[l]
            dd = (cx - mx) * (cx - mx) + (cy - my) * (cy - my)
            if dd < best_d[l]:
                best_d[l] = dd
                best[l] = c
        # ---- deterministic priority: larger piece, shorter path, lower flat index
        for l in range(n_lab):
            r = best[l]
            pd = dist[r] if dist[r] >= 0 else n_cells + 1
            keys[l] = (np.int64(n_cells) - sizes[l]) * big * big + np.int64(pd) * big + np.int64(r)
        order = np.argsort(keys[:n_lab])
        n_keep = min(n_lab, k_max)
        # ---- teammates shown in the window (channel 3)
        n_m = 0
        for yy in range(w):
            for xx in range(w):
                if mate[a, yy, xx] > 0.5 and not (yy == half and xx == half):
                    mates_x[n_m] = xx
                    mates_y[n_m] = yy
                    n_m += 1
        for j in range(n_keep):
            l = order[j]
            r = best[l]
            ry = r // w
            rx = r - ry * w
            cells[a, j] = r
            exists[a, j] = True
            feats[a, j, 0] = (rx - half) / max(half, 1)
            feats[a, j, 1] = (ry - half) / max(half, 1)
            if dist[r] >= 0:
                feats[a, j, 2] = min(dist[r] / path_norm, 4.0)
            else:
                feats[a, j, 2] = 4.0
            feats[a, j, 3] = math.sqrt((rx - half) * (rx - half) + (ry - half) * (ry - half)) / max(half, 1)
            feats[a, j, 4] = math.log(1.0 + sizes[l]) / size_norm
            unk = 0
            area = 0
            for yy in range(ry - util_r, ry + util_r + 1):
                for xx in range(rx - util_r, rx + util_r + 1):
                    if 0 <= yy < w and 0 <= xx < w:
                        area += 1
                        if free[a, yy, xx] <= 0.5 and obstacle[a, yy, xx] <= 0.5:
                            unk += 1
            feats[a, j, 5] = unk / area if area > 0 else 0.0
            md = 2.0
            for m in range(n_m):
                ddx = mates_x[m] - rx
                ddy = mates_y[m] - ry
                v = math.sqrt(ddx * ddx + ddy * ddy) / max(half, 1)
                if v < md:
                    md = v
            feats[a, j, 6] = md
            feats[a, j, 7] = is_frontier
            feats[a, j, 8] = 1.0 if r == centre else 0.0


@dataclass
class NodeSet:
    """한 상태의 로봇별 노드. ``cells``: int64 [A, K](없는 자리 -1), ``exists``: bool [A, K], ``features``: float32 [A, K, 9],
    ``n_raw``: 자르기 전 군집 수 [A], ``fallback``: 폴백 후보를 쓴 로봇 [A]."""

    cells: np.ndarray
    exists: np.ndarray
    features: np.ndarray
    n_raw: np.ndarray
    fallback: np.ndarray


def compute_nodes(obs: np.ndarray, env_mask: np.ndarray, params: NodeParams = NodeParams()) -> NodeSet:
    """``obs`` float [A, C>=4, W, W](환경 5채널 앞부분), ``env_mask`` bool [A, W*W] -> :class:`NodeSet`. 결정적이다."""
    obs = np.asarray(obs)
    env_mask = np.ascontiguousarray(np.asarray(env_mask, dtype=np.bool_))
    if obs.ndim != 4 or obs.shape[1] < 4 or obs.shape[2] != obs.shape[3]:
        raise ValueError(f"obs must have shape [A, >=4, W, W], got {obs.shape}")
    n, _c, w, _w = obs.shape
    if env_mask.shape != (n, w * w):
        raise ValueError(f"env_mask must have shape {(n, w * w)}, got {env_mask.shape}")
    k = int(params.max_nodes)
    obstacle = np.ascontiguousarray(obs[:, 0], dtype=np.float32)
    free = np.ascontiguousarray(obs[:, 1], dtype=np.float32)
    mate = np.ascontiguousarray(obs[:, 3], dtype=np.float32)
    cells = np.full((n, k), -1, dtype=np.int64)
    exists = np.zeros((n, k), dtype=np.bool_)
    feats = np.zeros((n, k, N_NODE_FEATURES), dtype=np.float32)
    n_raw = np.zeros(n, dtype=np.int64)
    fallback = np.zeros(n, dtype=np.bool_)
    if n:
        _nodes_kernel(obstacle, free, mate, env_mask, k, int(params.tile_size), int(params.connectivity) == 8,
                      int(params.utility_radius), cells, exists, feats, n_raw, fallback)
    return NodeSet(cells=cells, exists=exists, features=feats, n_raw=n_raw, fallback=fallback)


def _env_mask(ctx: StepContext) -> np.ndarray:
    """환경 유효 마스크. 학습기는 ``info["action_mask"]``를 항상 넣는다(``ctx.mask``는 수정기 단계마다 바뀐다)."""
    if ctx.info is not None and "action_mask" in ctx.info:
        return np.asarray(ctx.info["action_mask"], dtype=bool)
    if ctx.env_mask is not None:
        return np.asarray(ctx.env_mask, dtype=bool)
    raise ValueError("the node modules need info['action_mask'] (the environment action mask)")


# ---------------------------------------------------------------------------------------------------- observation
class FrontierNodes(ObservationModule):
    """후보 노드 생성기(관측 모듈). 배열: ``<이름>.features`` float32 [A, K, 9], ``<이름>.cells`` int64 [A, K],
    ``<이름>.exists`` bool [A, K]. 모두 ``extras``로 정책에 간다. 환경을 바꾸지 않고 난수를 쓰지 않는다."""

    info_class = "self"
    extra_channels = 0
    extra_aux_dim = 0
    channel_mode = "extras"
    #: 정보 등급 ``self``의 근거: 이 모듈이 읽는 입력(문서·시험이 대조한다)
    reads = ("ctx.obs[:, 0] obstacle/outside/known-failed overlay", "ctx.obs[:, 1] known free",
             "ctx.obs[:, 3] KNN neighbours inside the window", "ctx.info['action_mask'] env action mask")

    def __init__(self, name: str = DEFAULT_NODE_KEY, context: Optional[Mapping[str, Any]] = None, *,
                 max_nodes: Optional[int] = None, tile_size: Optional[int] = None, connectivity: Optional[int] = None,
                 utility_radius: Optional[int] = None) -> None:
        self.name = name
        self.params = resolve_node_params(context, DEFAULT_NODE_KEY, max_nodes=max_nodes, tile_size=tile_size,
                                          connectivity=connectivity, utility_radius=utility_radius)
        self.last_n_raw: Optional[np.ndarray] = None
        self.last_fallback: Optional[np.ndarray] = None
        self._clear_stats()

    def _clear_stats(self) -> None:
        self._rows = 0          # 로봇-상태 수(build 호출 x 로봇 수)
        self._clipped_rows = 0  # 자르기 전 군집 수가 K를 넘은 로봇-상태
        self._raw_clusters = 0  # 자르기 전 군집 수 합
        self._dropped_clusters = 0
        self._fallback_rows = 0

    def stats(self) -> Dict[str, float]:
        """창 규약(I1): 마지막 읽기 뒤의 값을 내고 0으로 되돌린다. ``clip_robot_frac``: K를 넘어 잘린 로봇-상태 비율,
        ``dropped_cluster_frac``: 잘려 나간 군집 / 자르기 전 군집, ``fallback_frac``: frontier 칸이 없어 폴백 후보를 쓴 비율."""
        rows = max(1, self._rows)
        out = {"robot_states": float(self._rows), "clip_robot_frac": self._clipped_rows / rows,
               "dropped_cluster_frac": self._dropped_clusters / max(1, self._raw_clusters),
               "fallback_frac": self._fallback_rows / rows}
        self._clear_stats()
        return out

    def build(self, ctx: StepContext) -> Dict[str, np.ndarray]:
        nodes = compute_nodes(ctx.obs, _env_mask(ctx), self.params)
        self.last_n_raw, self.last_fallback = nodes.n_raw, nodes.fallback
        k = int(self.params.max_nodes)
        self._rows += int(nodes.n_raw.shape[0])
        self._clipped_rows += int((nodes.n_raw > k).sum())
        self._raw_clusters += int(nodes.n_raw.sum())
        self._dropped_clusters += int(np.maximum(nodes.n_raw - k, 0).sum())
        self._fallback_rows += int(nodes.fallback.sum())
        return {f"{self.name}.features": nodes.features, f"{self.name}.cells": nodes.cells,
                f"{self.name}.exists": nodes.exists}


# ---------------------------------------------------------------------------------------------------- codec
class NodeCodec(ActionCodec):
    """정책 행동 = 노드 번호(0..K-1). ``mask``는 노드 존재 여부, ``decode``는 대표 칸(환경 유효 칸)을 낸다.

    ``decode``는 ``ctx``의 현재 상태로 노드를 다시 계산한다(결정적, 같은 상태면 ``FrontierNodes.build``와 같은 목록).
    버퍼의 ``frontier_nodes.cells``는 같은 상태의 기록이므로 시험이 둘의 일치를 확인한다."""

    name = "node_codec"
    info_class = "self"

    def __init__(self, name: str = "node_codec", context: Optional[Mapping[str, Any]] = None, *,
                 max_nodes: Optional[int] = None, tile_size: Optional[int] = None, connectivity: Optional[int] = None,
                 utility_radius: Optional[int] = None) -> None:
        self.name = name
        self.params = resolve_node_params(context, DEFAULT_NODE_KEY, max_nodes=max_nodes, tile_size=tile_size,
                                          connectivity=connectivity, utility_radius=utility_radius)

    def nodes(self, ctx: StepContext) -> NodeSet:
        return compute_nodes(ctx.obs, _env_mask(ctx), self.params)

    def n_actions(self, ctx: StepContext) -> int:
        return int(self.params.max_nodes)

    def mask(self, ctx: StepContext) -> np.ndarray:
        return self.nodes(ctx).exists.copy()

    def action_cells(self, ctx: StepContext) -> np.ndarray:
        """I1: 노드 k의 대표 칸(없는 노드 -1). ``decode``와 같은 목록."""
        return self.nodes(ctx).cells.astype(np.int64, copy=True)

    def decode(self, actions: np.ndarray, ctx: StepContext) -> np.ndarray:
        actions = np.asarray(actions, dtype=np.int64)
        nodes = self.nodes(ctx)
        n, k = nodes.cells.shape
        if actions.shape != (n,):
            raise ValueError(f"actions must have shape ({n},), got {actions.shape}")
        if (actions < 0).any() or (actions >= k).any():
            raise ValueError(f"node actions must lie in [0, {k}), got {actions}")
        cells = nodes.cells[np.arange(n), actions]
        # a robot without any node (no env-valid cell at all): the policy mask opened node 0; B0 picks flat cell 0 then
        return np.where(cells >= 0, cells, 0).astype(np.int64)

    def encode(self, cells: np.ndarray, ctx: StepContext) -> np.ndarray:
        """환경 칸 -> 노드: 그 칸이 대표 칸인 노드, 아니면 유클리드 거리가 가장 가까운 대표 칸의 노드(동점은 낮은 번호).
        노드가 없는 로봇은 0. 교사 행동을 노드 공간으로 옮길 때 쓰며 정보가 줄어든다(근사)."""
        cells = np.asarray(cells, dtype=np.int64)
        nodes = self.nodes(ctx)
        w = int(round(math.sqrt(_env_mask(ctx).shape[1])))
        out = np.zeros(cells.shape[0], dtype=np.int64)
        for i, c in enumerate(cells):
            idx = np.flatnonzero(nodes.exists[i])
            if idx.size == 0:
                continue
            reps = nodes.cells[i, idx]
            d2 = (reps % w - c % w) ** 2 + (reps // w - c // w) ** 2
            out[i] = int(idx[int(np.argmin(d2))])
        return out


# ---------------------------------------------------------------------------------------------------- policy
class _AttentionLayer(nn.Module):
    """사전 정규화 자기 어텐션 + 앞먹임(드롭아웃 없음). 위치 인코딩이 없으므로 노드 순서에 등변이다."""

    def __init__(self, d: int, heads: int, ff: int) -> None:
        super().__init__()
        self.heads = heads
        self.norm1 = nn.LayerNorm(d)
        self.qkv = nn.Linear(d, 3 * d)
        self.out = nn.Linear(d, d)
        self.norm2 = nn.LayerNorm(d)
        self.ff1 = nn.Linear(d, ff)
        self.ff2 = nn.Linear(ff, d)

    def forward(self, x: torch.Tensor, key_ok: torch.Tensor) -> torch.Tensor:
        b, k, d = x.shape
        h = self.heads
        q, kk, v = self.qkv(self.norm1(x)).reshape(b, k, 3, h, d // h).permute(2, 0, 3, 1, 4)
        scores = (q @ kk.transpose(-1, -2)) / math.sqrt(d // h)
        scores = scores.masked_fill(~key_ok[:, None, None, :], torch.finfo(scores.dtype).min)
        att = torch.softmax(scores, dim=-1)
        y = (att @ v).transpose(1, 2).reshape(b, k, d)
        x = x + self.out(y)
        return x + self.ff2(F.relu(self.ff1(self.norm2(x))))


def _masked_pool(x: torch.Tensor, ok: torch.Tensor) -> torch.Tensor:
    """존재하는 노드에 대한 평균과 최대 풀링 [B, 2d](순서 불변)."""
    w = ok.to(x.dtype)[:, :, None]
    mean = (x * w).sum(1) / w.sum(1).clamp_min(1.0)
    mx = x.masked_fill(~ok[:, :, None], torch.finfo(x.dtype).min).max(1).values
    return torch.cat([mean, mx], dim=1)


def _init_linear(layer: nn.Linear, gain: float) -> None:
    nn.init.orthogonal_(layer.weight, gain=gain)
    if layer.bias is not None:
        nn.init.zeros_(layer.bias)


def b0_param_count(map_width: int, map_height: int, hidden_dim: int, aux_dim: int) -> int:
    """같은 크기 B0의 학습 가능 파라미터 수(전역 torch 난수를 건드리지 않음)."""
    with torch.random.fork_rng(devices=[]):
        return count_trainable(B0Policy(map_width=map_width, map_height=map_height, hidden_dim=hidden_dim,
                                        aux_dim=aux_dim))


def node_policy_param_count(d: int, *, n_layers: int, ff_mult: int, in_features: int, aux_dim: int) -> int:
    """기본 구성(지도 문맥·critic 경로 없음)의 파라미터 수(해석식, 시험이 실제 수와 대조)."""
    ff = ff_mult * d
    enc = in_features * d + d + d * d + d
    aux = (aux_dim * d + d + d * d + d) if aux_dim > 0 else 0
    layer = 2 * d + (3 * d * d + 3 * d) + (d * d + d) + 2 * d + (d * ff + ff) + (ff * d + d)
    final_norm = 2 * d
    pointer = 2 * (d * d + d)                  # query from the pooled context, key per node
    value = (2 * d * d + d) + (d + 1)
    return enc + aux + n_layers * layer + final_norm + pointer + value


def matched_d_model(map_width: int, map_height: int, hidden_dim: int, aux_dim: int, *, n_heads: int, n_layers: int,
                    ff_mult: int, in_features: int) -> int:
    """B0 파라미터 수에 가장 가까운 ``d_model``(``n_heads``의 배수이면서 8의 배수, 동점은 작은 값)."""
    target = b0_param_count(map_width, map_height, hidden_dim, aux_dim)
    step = int(np.lcm(8, n_heads))
    best, best_gap = step, None
    for d in range(step, 1025, step):
        gap = abs(node_policy_param_count(d, n_layers=n_layers, ff_mult=ff_mult, in_features=in_features,
                                          aux_dim=aux_dim) - target)
        if best_gap is None or gap < best_gap:
            best, best_gap = d, gap
    return best


class NodeAttentionPolicy(nn.Module):
    """노드 어텐션·포인터 정책(``PolicyModule``). ``forward(batch) -> (logits [B, K], value [B])``.

    입력: ``batch["extras"]["<node_key>.features" | ".cells" | ".exists"]``, ``batch["mask"]``(코덱 마스크, 수정기 뒤),
    ``batch["aux"]``(환경 보조 벡터 + 관측 모듈 보조 벡터), ``batch["obs"]``(``concat`` 추가 채널을 대표 칸에서 읽을 때와
    ``use_map_context``일 때만 씀), ``batch["critic_obs"]``(critic 전용 입력이 있을 때 가치에만 씀).

    구조: 노드 특징(9 + 추가 채널 수) -> MLP -> [+ aux 임베딩] [+ 지도 문맥] -> 자기 어텐션 ``n_layers``층 -> LayerNorm ->
    포인터 로짓 ``C * tanh(q(g) . k(h_i) / sqrt(d))``(g = 존재 노드 평균, Kool 2019의 clip, C = ``logit_clip``) -> 마스크.
    가치: [평균, 최대] 풀링 -> MLP(-> critic 경로 벡터 결합). 위치 인코딩이 없으므로 노드 순서를 섞으면 같은 노드가 같은
    로짓을 받는다(등변).

    초기화: 질의 층은 직교 이득 0.01(B0의 로짓 층과 같은 이득)이라 시작 로짓이 거의 0, 즉 존재 노드 위에서 거의 균등이다.
    가치 마지막 층은 B0처럼 직교 이득 1.0, 편향 0. 지도 문맥과 critic 경로 층은 다른 층을 다 만든 **뒤에** 만들고
    지도 문맥의 마지막 층은 0으로 둔다(켜도 같은 시드의 시작 함수가 끈 상태와 같다).
    """

    policy_kind = "node_attention"
    name = "node_attention"
    info_class = "self"

    def __init__(self, map_width: int = 33, map_height: int = 33, hidden_dim: int = 96, aux_dim: int = 0,
                 extra_channels: int = 0, critic_extra_channels: int = 0, *, node_key: str = DEFAULT_NODE_KEY,
                 d_model: Optional[int] = None, n_layers: int = 2, n_heads: int = 4, ff_mult: int = 4,
                 logit_clip: Optional[float] = 10.0, use_map_context: bool = False, map_context_channels: int = 32,
                 max_nodes: int = 32, extra_aux_dim: int = 0) -> None:
        super().__init__()
        for nm, v in (("aux_dim", aux_dim), ("extra_channels", extra_channels),
                      ("critic_extra_channels", critic_extra_channels), ("extra_aux_dim", extra_aux_dim)):
            if isinstance(v, bool) or int(v) != v or int(v) < 0:
                raise ValueError(f"{nm} must be a non-negative integer, got {v!r}")
        if int(n_layers) < 0 or int(n_heads) < 1 or int(ff_mult) < 1:
            raise ValueError("n_layers >= 0, n_heads >= 1 and ff_mult >= 1 are required")
        if logit_clip is not None and not float(logit_clip) > 0:
            raise ValueError("logit_clip must be positive or None")
        self.map_width, self.map_height = int(map_width), int(map_height)
        self.hidden_dim = int(hidden_dim)
        self.aux_dim = int(aux_dim)
        self.extra_channels = int(extra_channels)
        self.critic_extra_channels = int(critic_extra_channels)
        self.node_key = str(node_key)
        self.n_layers, self.n_heads, self.ff_mult = int(n_layers), int(n_heads), int(ff_mult)
        self.logit_clip = None if logit_clip is None else float(logit_clip)
        self.use_map_context = bool(use_map_context)
        self.map_context_channels = int(map_context_channels)
        self.max_nodes = int(max_nodes)
        self.in_features = N_NODE_FEATURES + self.extra_channels
        self.d_model_auto = d_model is None
        if d_model is None:
            d_model = matched_d_model(self.map_width, self.map_height, self.hidden_dim, self.aux_dim,
                                      n_heads=self.n_heads, n_layers=self.n_layers, ff_mult=self.ff_mult,
                                      in_features=self.in_features)
        d = int(d_model)
        if d < 1 or d % self.n_heads:
            raise ValueError(f"d_model ({d}) must be a positive multiple of n_heads ({self.n_heads})")
        self.d_model = d
        relu = nn.init.calculate_gain("relu")

        self.node_in = nn.Linear(self.in_features, d)
        self.node_hidden = nn.Linear(d, d)
        _init_linear(self.node_in, relu)
        _init_linear(self.node_hidden, 1.0)
        self.aux_embed: Optional[nn.Sequential] = None
        if self.aux_dim > 0:
            self.aux_embed = nn.Sequential(nn.Linear(self.aux_dim, d), nn.ReLU(), nn.Linear(d, d))
            _init_linear(self.aux_embed[0], relu)
            _init_linear(self.aux_embed[2], 1.0)
        self.layers = nn.ModuleList(_AttentionLayer(d, self.n_heads, self.ff_mult * d) for _ in range(self.n_layers))
        for layer in self.layers:
            _init_linear(layer.qkv, 1.0)
            _init_linear(layer.out, 1.0)
            _init_linear(layer.ff1, relu)
            _init_linear(layer.ff2, 1.0)
        self.final_norm = nn.LayerNorm(d)
        self.pointer_query = nn.Linear(d, d)
        self.pointer_key = nn.Linear(d, d)
        _init_linear(self.pointer_query, 0.01)       # B0: last actor layer orthogonal gain 0.01 -> near-uniform start
        _init_linear(self.pointer_key, 1.0)
        self.value_hidden = nn.Linear(2 * d, d)
        self.value_out = nn.Linear(d, 1)
        _init_linear(self.value_hidden, relu)
        _init_linear(self.value_out, 1.0)            # B0: last critic layer orthogonal gain 1.0, zero bias
        # critic-only path (M3 combinations): built after the shared layers so they keep their seeded values; its value
        # term is added to the node value and starts at zero (zero last layer)
        self.critic_cnn: Optional[nn.Sequential] = None
        if self.critic_extra_channels > 0:
            cin = 5 + self.extra_channels + self.critic_extra_channels
            c = self.map_context_channels
            self.critic_cnn = nn.Sequential(nn.Conv2d(cin, c, 3, stride=2, padding=1), nn.ReLU(),
                                            nn.Conv2d(c, c, 3, stride=2, padding=1), nn.ReLU(),
                                            nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(c, d), nn.ReLU(),
                                            nn.Linear(d, 1))
            for m in self.critic_cnn.modules():
                if isinstance(m, (nn.Conv2d, nn.Linear)):
                    nn.init.orthogonal_(m.weight, gain=relu)
                    nn.init.zeros_(m.bias)
            nn.init.zeros_(self.critic_cnn[-1].weight)
        # optional map context (a separate arm): built last, zero output layer -> same initial function as off
        self.map_context: Optional[nn.Sequential] = None
        if self.use_map_context:
            cin = 5 + self.extra_channels
            c = self.map_context_channels
            self.map_context = nn.Sequential(nn.Conv2d(cin, c, 3, stride=2, padding=1), nn.ReLU(),
                                             nn.Conv2d(c, c, 3, stride=2, padding=1), nn.ReLU(),
                                             nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(c, d))
            for m in self.map_context.modules():
                if isinstance(m, (nn.Conv2d, nn.Linear)):
                    nn.init.orthogonal_(m.weight, gain=relu)
                    nn.init.zeros_(m.bias)
            nn.init.zeros_(self.map_context[-1].weight)
        # module aux vector (I1, e.g. M7b): environment aux keeps aux_embed; the module part enters through a zero-initialised
        # linear layer built after everything else -> the starting function equals the policy without that module
        self.extra_aux_dim = int(extra_aux_dim)
        self.extra_aux_embed: Optional[nn.Linear] = None
        if self.extra_aux_dim > 0:
            self.extra_aux_embed = nn.Linear(self.extra_aux_dim, d, bias=False)
            nn.init.zeros_(self.extra_aux_embed.weight)

    # ------------------------------------------------------------------ protocol helpers
    @property
    def n_actions(self) -> int:
        return self.max_nodes

    def config(self) -> dict:
        return {"map_width": self.map_width, "map_height": self.map_height, "hidden_dim": self.hidden_dim,
                "aux_dim": self.aux_dim, "extra_channels": self.extra_channels,
                "critic_extra_channels": self.critic_extra_channels, "node_key": self.node_key,
                "d_model": self.d_model, "d_model_auto": self.d_model_auto, "n_layers": self.n_layers,
                "n_heads": self.n_heads, "ff_mult": self.ff_mult, "logit_clip": self.logit_clip,
                "use_map_context": self.use_map_context, "map_context_channels": self.map_context_channels,
                "max_nodes": self.max_nodes, "in_features": self.in_features, "extra_aux_dim": self.extra_aux_dim}

    def _node_inputs(self, batch: Mapping[str, Any]):
        extras = batch.get("extras") or {}
        keys = [f"{self.node_key}.{k}" for k in ("features", "cells", "exists")]
        missing = [k for k in keys if k not in extras]
        if missing:
            raise KeyError(f"node policy needs {missing} in batch['extras'] (observation module '{self.node_key}')")
        feats = torch.as_tensor(extras[keys[0]], dtype=torch.float32)
        cells = torch.as_tensor(extras[keys[1]]).long()
        exists = torch.as_tensor(extras[keys[2]]).bool()
        if feats.ndim != 3 or feats.shape[2] != N_NODE_FEATURES:
            raise ValueError(f"{keys[0]} must have shape [B, K, {N_NODE_FEATURES}], got {tuple(feats.shape)}")
        return feats, cells.to(feats.device), exists.to(feats.device)

    def _sample_channels(self, obs: torch.Tensor, cells: torch.Tensor) -> torch.Tensor:
        """``concat`` 추가 채널(관측 6번째 채널부터)을 대표 칸에서 읽는다 [B, K, extra]."""
        b, k = cells.shape
        extra = obs[:, 5:5 + self.extra_channels].reshape(b, self.extra_channels, -1)
        idx = cells.clamp_min(0)[:, None, :].expand(b, self.extra_channels, k)
        vals = torch.gather(extra, 2, idx).transpose(1, 2)
        return vals * (cells >= 0)[:, :, None].to(vals.dtype)

    def _encode(self, batch: Mapping[str, Any]):
        feats, cells, exists = self._node_inputs(batch)
        obs = batch.get("obs")
        if self.extra_channels:
            if obs is None or obs.shape[1] != 5 + self.extra_channels:
                raise ValueError(f"batch['obs'] must carry 5 + {self.extra_channels} channels")
            feats = torch.cat([feats, self._sample_channels(obs.to(feats.dtype), cells)], dim=2)
        h = self.node_hidden(F.relu(self.node_in(feats)))
        total = self.aux_dim + self.extra_aux_dim
        if total > 0:
            aux = batch.get("aux")
            if aux is None:
                raise ValueError(f"this policy was built with aux_dim={self.aux_dim} + extra_aux_dim={self.extra_aux_dim} "
                                 "and needs batch['aux']")
            aux = torch.as_tensor(aux, dtype=h.dtype, device=h.device)
            if aux.shape != (h.shape[0], total):
                raise ValueError(f"aux must have shape [{h.shape[0]}, {total}], got {tuple(aux.shape)}")
            if self.aux_embed is not None:
                h = h + self.aux_embed(aux[:, :self.aux_dim])[:, None, :]
            if self.extra_aux_embed is not None:
                h = h + self.extra_aux_embed(aux[:, self.aux_dim:])[:, None, :]
        if self.map_context is not None:
            h = h + self.map_context(obs.to(h.dtype))[:, None, :]
        # a row without any node: let node 0 take part so softmax and pooling stay finite (its logit is masked anyway)
        ok = exists.clone()
        empty = ~ok.any(dim=1)
        if empty.any():
            ok[empty, 0] = True
        for layer in self.layers:
            h = layer(h, ok)
        return self.final_norm(h), ok

    def _logits(self, h: torch.Tensor, ok: torch.Tensor, mask: Optional[torch.Tensor]) -> torch.Tensor:
        pooled = (h * ok[:, :, None].to(h.dtype)).sum(1) / ok.sum(1, keepdim=True).clamp_min(1).to(h.dtype)
        q = self.pointer_query(pooled)
        k = self.pointer_key(h)
        compat = (k @ q[:, :, None]).squeeze(-1) / math.sqrt(self.d_model)
        logits = compat if self.logit_clip is None else self.logit_clip * torch.tanh(compat)
        if mask is None:
            mask = ok
        return _masked(logits, torch.as_tensor(mask, device=logits.device).bool())

    def actor_logits(self, batch: Mapping[str, Any]) -> torch.Tensor:
        h, ok = self._encode(batch)
        return self._logits(h, ok, batch.get("mask"))

    def forward(self, batch: Mapping[str, Any]) -> Tuple[torch.Tensor, torch.Tensor]:
        if not isinstance(batch, Mapping):
            raise TypeError("NodeAttentionPolicy takes the batch dict")
        h, ok = self._encode(batch)
        logits = self._logits(h, ok, batch.get("mask"))
        value = self.value_out(F.relu(self.value_hidden(_masked_pool(h, ok)))).squeeze(-1)
        if self.critic_cnn is not None:
            critic_obs = batch.get("critic_obs")
            if critic_obs is None:
                raise ValueError("this policy has a critic-only input path; batch['critic_obs'] is required to compute "
                                 "values (use actor_logits for acting without the critic)")
            if critic_obs.shape[1] != self.critic_extra_channels:
                raise ValueError(f"critic_obs must have {self.critic_extra_channels} channels")
            x = torch.cat([batch["obs"].to(value.dtype), critic_obs.to(value.dtype)], dim=1)
            value = value + self.critic_cnn(x).squeeze(-1)
        return logits, value


__all__ = ["NODE_FEATURES", "N_NODE_FEATURES", "NodeParams", "resolve_node_params", "NodeSet", "compute_nodes",
           "FrontierNodes", "NodeCodec", "NodeAttentionPolicy", "matched_d_model", "node_policy_param_count",
           "b0_param_count"]
