"""Strong non-learned frontier baselines R0, R2, R3 for the local-window action space (stage 0, gen2).

Every baseline is a deterministic function of the *belief state* of the environment: the per-robot belief map
(``ComponentMapEnv`` planning map of the robot's own belief group, which already marks failed robots the robot knows of
as occupied), the positions of the robots in the **same communication component**, the belief-derived gain map and the
action mask. Nothing reads ``gt_map``, the union ``global_map`` of a team (except for the plain base env, which has no
per-robot belief and exposes only that map), or any robot of another component.

Action space. The env is in ``obs_mode="local"``: an action is a flat index into the ``w x w`` crop around the robot
(``y * w + x``, centre = own cell), and only indices the mask allows are valid. A baseline first picks a *target frontier
cell* on the whole belief map and then projects it to an allowed crop cell (see ``PROJECTION_RULE``).

Frontier. A cell the robot believes FREE, with a 4-neighbour it believes UNKNOWN, reachable from the robot over believed
free cells (4-connected, the unit of the env's own A*), optionally also with belief gain ``ig >= frontier_min_gain``
(``gain_filter``, default on: a visit is then known to reveal something, which keeps a robot from parking on a frontier
cell whose unknown neighbour the lidar cannot reach). The robot's own cell is never a target.

Distances are 4-connected shortest path lengths in cells over believed free cells (BFS). Ties break by the lowest
row-major cell index (``y * W + x``) and, between robots, by the lowest robot index, with one exception (F1, X308):
R2 scores its candidates in the order (path distance, row-major index), so an R2 score tie goes to the **nearer**
candidate first and only then to the lower row-major index (see ``TIE_RULES``).

Each baseline is documented in :meth:`FrontierBaseline.describe` including every point where it differs from its source.

Variant (F1, X3b-02). ``r0_cost_utility_norm`` is the Burgard cost-utility rule with the travel cost divided by
``cost_scale`` (default: the sensor range in cells), a declared deviation from the source. It exists because with
cell-count costs and beta = 1 the source rule can only differ from the nearest frontier on distance ties or when two or
more earlier assignments have lowered the nearest candidate's utility by more than one (see ``describe``). It is listed
in ``VARIANT_KINDS``, not in ``KINDS``, so existing iterations over ``KINDS`` do not change.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
from numba import njit

KINDS = ("r0_nearest", "r0_cost_utility", "r2_distance_advantage", "r3_voronoi")
VARIANT_KINDS = ("r0_cost_utility_norm",)          # [F1] declared variants, accepted by FrontierBaseline
ALL_KINDS = KINDS + VARIANT_KINDS

_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "r0_nearest": {"gain_filter": True},
    "r0_cost_utility": {"gain_filter": True, "beta": 1.0, "sensor_range": None},
    "r2_distance_advantage": {"gain_filter": True, "window_radius": None, "max_candidates": 48},
    "r3_voronoi": {"gain_filter": True},
    "r0_cost_utility_norm": {"gain_filter": True, "beta": 1.0, "sensor_range": None, "cost_scale": None},
}

#: [F1, X308] tie rules actually implemented, per kind.
TIE_RULES: Dict[str, str] = {
    "r0_nearest": "같은 경로 거리면 낮은 행 우선 칸 인덱스",
    "r0_cost_utility": "같은 점수면 낮은 행 우선 칸 인덱스, 로봇 사이에서는 낮은 로봇 인덱스(성분 안 오름차순 탐색의 첫 최댓값)",
    "r0_cost_utility_norm": "r0_cost_utility와 같다",
    "r2_distance_advantage": "후보를 (경로 거리, 행 우선 인덱스) 순으로 세운 뒤 엄격한 > 비교로 첫 최댓값을 유지한다. "
                             "따라서 같은 점수면 더 가까운 후보, 그다음 낮은 행 우선 인덱스",
    "r3_voronoi": "Voronoi 소유는 같은 거리면 낮은 로봇 인덱스, 목표는 같은 경로 거리면 낮은 행 우선 칸 인덱스",
}

PROJECTION_RULE = (
    "목표 frontier 칸이 창 안에 있고 마스크가 허용하면 그 칸을 고른다. 아니면 마스크가 허용하는 창 안 칸 중 "
    "믿음 지도 위 목표까지 경로 거리(목표에서 시작한 BFS)가 가장 짧은 칸을 고른다(동점은 낮은 행 우선 인덱스). "
    "목표로 가는 경로 위의 허용 칸이 있으면 그 칸이 항상 가장 짧으므로 '경로 위 창 안 허용 가장 먼 칸'과 같고, "
    "경로 위에 허용 칸이 없을 때만 경로 밖 허용 칸으로 일반화된다. 허용 칸 중 목표에 닿는 칸이 없거나 목표가 없으면 "
    "대체 규칙: 마스크가 허용하면 제자리(창 중앙), 아니면 가장 낮은 유효 인덱스."
)


# ---------------------------------------------------------------------------------------------------- kernels
@njit(cache=True)
def _bfs(grid, sx, sy):
    """4-connected distances over cells equal to 1 from ``(sx, sy)`` (the start is allowed to be any cell); -1 = unreachable."""
    h, w = grid.shape
    dist = np.full((h, w), -1, dtype=np.int32)
    if sx < 0 or sx >= w or sy < 0 or sy >= h:
        return dist
    queue = np.empty(h * w, dtype=np.int32)
    head = 0
    tail = 0
    dist[sy, sx] = 0
    queue[tail] = sy * w + sx
    tail += 1
    while head < tail:
        cur = queue[head]
        head += 1
        y = cur // w
        x = cur % w
        d = dist[y, x] + 1
        if y > 0 and dist[y - 1, x] < 0 and grid[y - 1, x] == 1:
            dist[y - 1, x] = d
            queue[tail] = (y - 1) * w + x
            tail += 1
        if y < h - 1 and dist[y + 1, x] < 0 and grid[y + 1, x] == 1:
            dist[y + 1, x] = d
            queue[tail] = (y + 1) * w + x
            tail += 1
        if x > 0 and dist[y, x - 1] < 0 and grid[y, x - 1] == 1:
            dist[y, x - 1] = d
            queue[tail] = y * w + x - 1
            tail += 1
        if x < w - 1 and dist[y, x + 1] < 0 and grid[y, x + 1] == 1:
            dist[y, x + 1] = d
            queue[tail] = y * w + x + 1
            tail += 1
    return dist


@njit(cache=True)
def _frontier(grid, ig, min_gain, use_gain):
    """FREE cells (1) with a 4-neighbour UNKNOWN (0); with ``use_gain`` also ``ig >= min_gain``."""
    h, w = grid.shape
    out = np.zeros((h, w), dtype=np.bool_)
    for y in range(h):
        for x in range(w):
            if grid[y, x] != 1:
                continue
            near = (y > 0 and grid[y - 1, x] == 0) or (y < h - 1 and grid[y + 1, x] == 0) \
                or (x > 0 and grid[y, x - 1] == 0) or (x < w - 1 and grid[y, x + 1] == 0)
            if near and (not use_gain or ig[y, x] >= min_gain):
                out[y, x] = True
    return out


@njit(cache=True)
def _blocked(grid, x0, y0, x1, y1):
    """True when an OCCUPIED (-1) cell lies strictly between the two cells on the Bresenham line (ray casting of Burgard 2005)."""
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x1 > x0 else -1
    sy = 1 if y1 > y0 else -1
    err = dx - dy
    x = x0
    y = y0
    while not (x == x1 and y == y1):
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy
        if not (x == x1 and y == y1) and grid[y, x] == -1:
            return True
    return False


@njit(cache=True)
def _reduce_utility(grid, xs, ys, util, tx, ty, max_range):
    """Burgard (1)-(2): ``util[k] -= 1 - d / max_range`` for candidates within ``max_range`` of the target and in line of sight."""
    for k in range(xs.shape[0]):
        ddx = xs[k] - tx
        ddy = ys[k] - ty
        d = np.sqrt(ddx * ddx + ddy * ddy)
        if d < max_range and not _blocked(grid, tx, ty, xs[k], ys[k]):
            util[k] -= 1.0 - d / max_range


# ---------------------------------------------------------------------------------------------------- context
class _Context:
    """Belief-side view of one decision. Reads only belief-derived fields of the env."""

    def __init__(self, env: Any, gain_filter: bool) -> None:
        from sim2d.faults import AgentStatus

        if getattr(env, "obs_mode", None) != "local":
            raise ValueError("FrontierBaseline needs an env with obs_mode='local'")
        d = env._ensure_derived()
        self.env = env
        self.n = int(env.num_agents)
        self.window = int(env.local_window)
        self.half = self.window // 2
        self.centre = self.half * self.window + self.half
        self.masks = np.asarray(d.masks, dtype=bool)
        self.pos = np.asarray(env.agent_positions, dtype=np.int64)
        self.status = np.asarray(d.status)
        self.active = self.status == int(AgentStatus.ACTIVE)
        self.min_gain = int(env.frontier_min_gain)
        self.gain_filter = bool(gain_filter)
        per_robot = hasattr(env, "_group_planning") and hasattr(env, "_agent_group") and hasattr(env, "_belief_ig")
        self._grids: List[Optional[np.ndarray]] = []
        self._igs: List[Optional[np.ndarray]] = []
        for i in range(self.n):
            if per_robot:
                gi = int(env._agent_group[i])
                ok = 0 <= gi < len(env._group_planning)
                self._grids.append(np.ascontiguousarray(env._group_planning[gi]) if ok else None)
                self._igs.append(env._belief_ig[i] if ok else None)
            else:   # plain base env: the team map is the only belief there is
                self._grids.append(np.ascontiguousarray(d.planning))
                self._igs.append(d.ig)
        comm = getattr(env, "_comm_members", None)
        if comm:
            groups = [np.asarray(g, dtype=np.int64) for g in comm]
        else:
            groups = [np.arange(self.n, dtype=np.int64)]
        self.components = [g[self.active[g]] for g in groups]
        self.components = [g for g in self.components if g.size]
        self._bfs_cache: Dict[Any, np.ndarray] = {}
        self._frontier_cache: Dict[int, np.ndarray] = {}

    def grid(self, i: int) -> np.ndarray:
        g = self._grids[i]
        if g is None:
            raise ValueError("robot has no belief group")
        return g

    def bfs(self, i: int, x: int, y: int) -> np.ndarray:
        """Distances on robot ``i``'s belief from cell ``(x, y)`` (cached per belief array and source)."""
        g = self.grid(i)
        key = (id(g), int(x), int(y))
        hit = self._bfs_cache.get(key)
        if hit is None:
            hit = _bfs(g, int(x), int(y))
            self._bfs_cache[key] = hit
        return hit

    def dist_from_robot(self, i: int) -> np.ndarray:
        return self.bfs(i, self.pos[i, 0], self.pos[i, 1])

    def frontier(self, i: int) -> np.ndarray:
        """Candidate target cells of robot ``i``: reachable frontier cells other than its own cell (``bool[H, W]``)."""
        hit = self._frontier_cache.get(i)
        if hit is None:
            g = self.grid(i)
            ig = self._igs[i]
            if ig is None or not self.gain_filter:
                ig = np.zeros(g.shape, dtype=np.int16)
            fr = _frontier(g, np.ascontiguousarray(ig), self.min_gain, self.gain_filter)
            dist = self.dist_from_robot(i)
            fr &= dist > 0
            hit = fr
            self._frontier_cache[i] = hit
        return hit

    def nearest_flat(self, i: int, cells: Optional[np.ndarray] = None) -> int:
        """Flat index of the nearest candidate (lowest row-major index among ties), -1 if there is none."""
        fr = self.frontier(i) if cells is None else cells
        flat = np.flatnonzero(fr)
        if flat.size == 0:
            return -1
        dist = self.dist_from_robot(i).ravel()[flat]
        return int(flat[int(np.argmin(dist))])

    def project(self, i: int, target: int) -> int:
        """Crop index for robot ``i`` heading to flat map cell ``target`` (-1: none). See ``PROJECTION_RULE``."""
        mask = self.masks[i]
        valid = np.flatnonzero(mask)
        if valid.size == 0:
            raise ValueError("action mask contains an empty row")
        fallback = self.centre if mask[self.centre] else int(valid[0])
        if valid.size == 1 or target < 0 or not self.active[i]:
            return int(valid[0]) if valid.size == 1 else fallback
        g = self.grid(i)
        h, w = g.shape
        ty, tx = divmod(int(target), w)
        d_target = self.bfs(i, tx, ty)
        cy, cx = np.divmod(valid, self.window)
        gx = self.pos[i, 0] + cx - self.half
        gy = self.pos[i, 1] + cy - self.half
        inside = (gx >= 0) & (gx < w) & (gy >= 0) & (gy < h)
        if not inside.any():
            return fallback
        dd = np.full(valid.shape, np.iinfo(np.int32).max, dtype=np.int64)
        dd[inside] = d_target[gy[inside], gx[inside]]
        dd[dd < 0] = np.iinfo(np.int32).max
        k = int(np.argmin(dd))          # first minimum = lowest crop index
        if dd[k] == np.iinfo(np.int32).max:
            return fallback
        return int(valid[k])


# ---------------------------------------------------------------------------------------------------- baselines
class FrontierBaseline:
    """Deterministic non-learned policy: ``act(env)`` returns ``int64[N]`` flat crop indices allowed by the action masks."""

    def __init__(self, kind: str, **params: Any) -> None:
        if kind not in ALL_KINDS:
            raise ValueError(f"kind must be one of {ALL_KINDS}, got {kind!r}")
        unknown = set(params) - set(_DEFAULTS[kind])
        if unknown:
            raise ValueError(f"unknown parameters for {kind}: {sorted(unknown)}")
        self.kind = kind
        self.params = {**_DEFAULTS[kind], **params}
        if self.kind in ("r0_cost_utility", "r0_cost_utility_norm") and not float(self.params["beta"]) >= 0.0:
            raise ValueError("beta must be nonnegative")
        if self.kind == "r0_cost_utility_norm" and self.params["cost_scale"] is not None \
                and not float(self.params["cost_scale"]) > 0.0:
            raise ValueError("cost_scale must be positive")
        if self.kind == "r2_distance_advantage" and int(self.params["max_candidates"]) < 1:
            raise ValueError("max_candidates must be positive")

    # ------------------------------------------------------------------ public
    def act(self, env: Any) -> np.ndarray:
        ctx = _Context(env, bool(self.params["gain_filter"]))
        targets = np.full(ctx.n, -1, dtype=np.int64)
        if self.kind == "r0_nearest":
            for i in np.flatnonzero(ctx.active):
                targets[i] = ctx.nearest_flat(int(i))
        elif self.kind in ("r0_cost_utility", "r0_cost_utility_norm"):
            for comp in ctx.components:
                self._cost_utility(ctx, comp, targets)
        elif self.kind == "r2_distance_advantage":
            for i in np.flatnonzero(ctx.active):
                targets[i] = self._distance_advantage(ctx, int(i))
        else:
            for comp in ctx.components:
                for i in comp:
                    targets[i] = self._voronoi(ctx, int(i), comp)
        self.last_targets = targets
        return np.array([ctx.project(i, int(targets[i])) for i in range(ctx.n)], dtype=np.int64)

    @staticmethod
    def describe(kind: str) -> Dict[str, Any]:
        if kind not in ALL_KINDS:
            raise ValueError(f"kind must be one of {ALL_KINDS}, got {kind!r}")
        common_dev = [
            "원문은 단일 지도 위에서 8연결·연속 좌표 비용을 쓰나 여기서는 env의 A*와 같은 4연결 칸 단위 BFS 거리를 쓴다.",
            "행동 공간이 창 안 칸 목표이므로 전체 지도 목표를 창 안 허용 칸으로 투영한다(projection_rule).",
            "gain_filter=True(기본)이면 환경의 믿음 이득 지도 ig >= frontier_min_gain인 frontier 칸만 후보로 둔다. "
            "원문 정의(미지 칸과 닿는 자유 칸)에 대한 추가 제한이며 False로 끌 수 있다.",
            "로봇 자신의 칸은 목표로 삼지 않는다(결정 시점에 이미 센싱했으므로 정지하면 정보를 얻지 못함).",
        ]
        info: Dict[str, Dict[str, Any]] = {
            "r0_nearest": {
                "name": "R0 nearest frontier",
                "source": "Yamauchi 1998, Frontier-based exploration using multiple robots (카드 A_coordination/yamauchi_1998_frontier_multirobot_exploration.md)",
                "rule": "믿음 지도 위 경로 거리가 가장 짧은 frontier 칸을 목표로 한다. 로봇 사이 조율 없음(원문과 동일).",
                "deviations": common_dev + [
                    "원문은 연결된 frontier 영역(최소 크기 이상)의 중심 쪽 점을 목표로 삼는 서술이 있으나 여기서는 칸 단위 최근접을 쓴다(최근접 영역의 최근접 칸과 같은 점).",
                    "[F1, X310] 원문(thesis/raw/Frontier-Based Exploration Using Multiple Robots.md 2쪽)은 인접 경계 칸을 영역으로 "
                    "묶고 최소 크기(로봇 크기 정도) 미만 영역을 버린다. 여기서는 묶음도 최소 크기 거름도 없다(gain_filter가 1칸짜리 "
                    "잡음 frontier를 일부 대신 거른다고 추정하며 확인하지 않았다).",
                    "[F1, X310] 원문은 도달하지 못한 frontier를 방문 불가 목록에 넣어 다시 고르지 않는다. 여기서는 방문·접근 불가 "
                    "목록이 없고, 믿음 지도에서 4연결로 도달할 수 없는 칸만 매 결정마다 후보에서 뺀다."],
            },
            "r0_cost_utility": {
                "name": "R0 cost-utility (Burgard)",
                "source": "Burgard et al. 2005, Coordinated multi-robot exploration, 알고리즘 1과 식 (1)(2) (카드 A_coordination/burgard_2005_coordinated_multirobot_exploration.md, 원문 thesis/raw)",
                "rule": "같은 성분의 로봇들에 대해 탐욕적으로 (로봇, frontier 칸) = argmax(U - beta * V)를 반복 선택한다. "
                        "U의 초기값은 1, V는 믿음 지도 위 경로 거리(칸). 배정된 목표 t로부터 센서 범위 안 시야가 트인 칸 t'의 효용을 "
                        "U(t') -= 1 - d/범위(d는 유클리드 거리)만큼 깎는다(시야 판정은 믿음 지도의 Bresenham 선).",
                "deviations": common_dev + [
                    "원문 비용 V는 값 반복으로 구한 누적 비용이며 한 칸 이동 비용이 '그 칸의 점유 확률 x 이동 거리'다"
                    "(thesis/raw/Coordinated Multi-Robot Exploration.md 2쪽 191~200행, 입력 지도는 가우시안으로 평활). 알려진 자유 칸의 "
                    "점유 확률은 1보다 훨씬 작으므로 원문 V는 칸 수보다 작은 단위다. 여기서는 점유 확률이 없는 3값 믿음 지도라 V를 칸 단위 "
                    "4연결 BFS 거리(점유 확률 1에 해당)로 바꾸었고 beta=1(원문 3쪽 333~340행 설정)을 그대로 쓴다.",
                    "[F1, X3b-02] 그 결과: 효용은 1에서 시작해 배정 하나마다 최대 1(같은 칸이면 정확히 1)만큼 줄어드는데 비용 차이는 "
                    "정수 칸이다. 그래서 앞선 배정이 하나뿐이면 더 먼 후보가 이길 수 없고, 최근접과 달라지는 경우는 같은 거리 동점이거나, "
                    "앞선 배정 둘 이상의 감산 합이 1을 넘을 때뿐이다. 또 감산은 다른 로봇 목표의 센서 범위(기본 lidar_radius) 안·시야 안 "
                    "후보에만 작동하므로 로봇이 흩어져 있으면 조율이 거의 일어나지 않는다. 실측(F1 문서 4절): 로봇 4대·창 33에서 최근접과 "
                    "목표가 200/200 결정 같았고(X3b와 같음), 16대 카탈로그 지도 60결정에서는 32결정(로봇 목표 960개 중 43개)이 달랐다. "
                    "원문 충실 동작이며 구현 결함이 아니다. 비용 단위를 원문 의도에 가깝게 맞춘 명시 변형은 r0_cost_utility_norm.",
                    "원문에도 중복 목표 금지 제약은 없다(같은 칸 배정 시 효용이 0이 될 뿐). 여기도 없다.",
                    "sensor_range 기본값은 env.lidar_radius(칸). 원문의 max range는 센서 최대 거리.",
                    "성분 안에서는 각 로봇이 자기 믿음 지도의 frontier만 후보로 쓰고 서로의 목표만 공유한다(전송 모드에서는 믿음 지도가 로봇마다 다름). "
                    "원문의 '통신이 끊겨도 마지막 목표를 기억'하는 확장은 구현하지 않았다.",
                ],
            },
            "r2_distance_advantage": {
                "name": "R2 distance advantage",
                "source": "Ericson, Pedro, Jensfelt 2025, Information gain is not all you need, 식 (5) (카드 G_method_20261118/ericson_2025_information_gain_not_all_you_need.md)",
                "rule": "t* = argmax_t [ mean_{s' in R} d(t, s') - d(s, t) ]. R은 로봇 중심 창(칸 반경 window_radius) 안의 도달 가능한 자유 칸, "
                        "후보는 창 안 frontier 칸 중 경로 거리가 짧은 max_candidates개. 창 안에 frontier가 없으면 전체에서 최근접 frontier로 대체(원문 IV절 끝).",
                "deviations": common_dev + [
                    "원문은 단일 로봇 방법이며 다중 로봇 조율을 서술하지 않는다. 여기서는 로봇마다 독립 적용한다(다른 로봇 목표 미사용).",
                    "원문 창 크기는 로컬 원문 없이 카드로만 확인해 값을 확인하지 못했다. 기본 window_radius는 env.local_window // 2"
                    "(창 33이면 16칸, 창 15면 7칸)이며 임의 선택이다.",
                    "[F1, X308] 점수 동점은 더 가까운 후보, 그다음 낮은 행 우선 인덱스가 이긴다(공통 동점 규칙의 예외, TIE_RULES).",
                    "계산량 때문에 후보를 경로 거리 기준 상위 max_candidates(기본 48)개로 제한한다(원문은 창 안 전체).",
                    "지도 예측기(원문 V-C)는 쓰지 않는다(원문의 예측 없는 조건 c_p=0에 해당).",
                ],
            },
            "r3_voronoi": {
                "name": "R3 Voronoi partition + nearest",
                "source": "Hu et al. 2020, Voronoi-based multi-robot autonomous exploration via DRL, 알고리즘 1 (카드 G_method_20261118/hu_2020_voronoi_multirobot_exploration_drl.md)",
                "rule": "같은 성분의 활성 로봇 위치를 씨앗으로 믿음 지도 위 경로 거리 Voronoi 분할을 만들고(동점은 낮은 로봇 인덱스), "
                        "자기 셀에 속한 frontier 칸 중 가장 가까운 칸을 목표로 한다. 자기 셀에 frontier가 없으면 전체에서 최근접 frontier로 대체.",
                "deviations": common_dev + [
                    "원문 효용 Omega = lambda*d + (1-lambda)*phi의 phi 항은 카드에 정의가 없어 쓰지 않는다(lambda=1, 거리만).",
                    "원문은 유클리드 계열 Voronoi를 노드 그래프에서 쓰며 여기서는 믿음 지도 경로 거리 Voronoi다.",
                    "전송 모드에서 동료 로봇의 칸이 내 믿음에서 자유 칸으로 이어지지 않으면 그 동료는 내 지도에서 셀을 갖지 못한다(내가 모두 가진다).",
                    "자기 셀이 비었을 때의 대체 규칙은 원문에 없는 구현상 선택이다(자기 셀 경계가 없으면 다른 셀로 나오므로 분할은 "
                    "배타적 목표 예약이 아니다).",
                    "Hu 2020 원문은 로컬 thesis/raw에 없어 카드로만 대조했다(확인하지 못함).",
                ],
            },
            "r0_cost_utility_norm": {
                "name": "R0 cost-utility, cost in sensor ranges (declared variant of Burgard)",
                "source": "Burgard et al. 2005 알고리즘 1과 식 (1)(2)의 명시된 변형(F1, X3b-02). 원문 동작 기준선은 r0_cost_utility",
                "rule": "r0_cost_utility와 같되 비용을 V/cost_scale로 쓴다. cost_scale 기본값은 센서 범위(sensor_range, 기본 "
                        "env.lidar_radius 칸)라서 '센서 범위 하나만큼 더 가는 비용 = 효용 1'이다.",
                "deviations": common_dev + [
                    "원문과 다른 점: 원문 비용은 점유 확률 가중 누적 거리이고 여기서는 칸 단위 BFS 거리를 센서 범위로 나눈다. 정규화 기준"
                    "(센서 범위)은 원문 식 (2)의 P(d)가 센서 범위 단위라는 점에 맞춘 임의 선택이며, 결과를 보고 고르지 않았다(F1 문서 4절).",
                    "beta=1(원문 설정)을 유지한다. 원문은 beta in [0.01, 50]에서 탐색 시간이 거의 같다고 보고하므로 이 변형은 원문이 "
                    "다룬 비용-효용 균형 범위 안의 한 점을 칸 단위 비용에서 재현하려는 것이다(동등성은 확인하지 못함).",
                    "그 밖의 차이는 r0_cost_utility와 같다(4연결 BFS, 시야 판정, 성분 안 목표 공유, 마지막 목표 기억 확장 없음).",
                ],
            },
        }[kind]
        info["kind"] = kind
        info["params"] = dict(_DEFAULTS[kind])
        info["projection_rule"] = PROJECTION_RULE
        info["determinism"] = "같은 환경 상태면 같은 행동. 동점 규칙: " + TIE_RULES[kind]
        info["tie_rule"] = TIE_RULES[kind]
        info["reads"] = "로봇별 믿음 지도, 위치, 같은 성분 로봇의 위치·목표, 믿음 이득 지도, 행동 마스크. gt_map과 다른 성분은 읽지 않는다."
        return info

    # ------------------------------------------------------------------ r0 cost-utility
    def _cost_utility(self, ctx: _Context, comp: np.ndarray, targets: np.ndarray) -> None:
        beta = float(self.params["beta"])
        max_range = float(self.params["sensor_range"] if self.params["sensor_range"] is not None else ctx.env.lidar_radius)
        scale = 1.0          # r0_cost_utility: cost in cells, as described in the module docstring
        if self.kind == "r0_cost_utility_norm":
            # [F1] declared variant: cost in units of the sensor range (cost_scale cells), see describe()
            scale = float(self.params["cost_scale"]) if self.params["cost_scale"] is not None else max_range
        data: Dict[int, Dict[str, np.ndarray]] = {}
        for i in comp:
            i = int(i)
            flat = np.flatnonzero(ctx.frontier(i))
            if flat.size == 0:
                continue
            w = ctx.grid(i).shape[1]
            data[i] = {
                "flat": flat,
                "xs": (flat % w).astype(np.int64),
                "ys": (flat // w).astype(np.int64),
                "cost": ctx.dist_from_robot(i).ravel()[flat].astype(np.float64) / scale,
                "util": np.ones(flat.size, dtype=np.float64),
            }
        remaining = [int(i) for i in comp]          # ascending robot index
        while remaining:
            best_score, best_i, best_k = -np.inf, -1, -1
            for i in remaining:
                if i not in data:
                    continue
                score = data[i]["util"] - beta * data[i]["cost"]
                k = int(np.argmax(score))            # first maximum = lowest row-major cell
                if score[k] > best_score:
                    best_score, best_i, best_k = float(score[k]), i, k
            if best_i < 0:
                break
            d = data[best_i]
            targets[best_i] = int(d["flat"][best_k])
            tx, ty = int(d["xs"][best_k]), int(d["ys"][best_k])
            remaining.remove(best_i)
            for j in remaining:
                if j in data:
                    _reduce_utility(ctx.grid(j), data[j]["xs"], data[j]["ys"], data[j]["util"], tx, ty, max_range)

    # ------------------------------------------------------------------ r2
    def _distance_advantage(self, ctx: _Context, i: int) -> int:
        radius = self.params["window_radius"]
        radius = ctx.half if radius is None else int(radius)
        fr = ctx.frontier(i)
        dist = ctx.dist_from_robot(i)
        h, w = dist.shape
        x0, y0 = int(ctx.pos[i, 0]), int(ctx.pos[i, 1])
        in_win = np.zeros((h, w), dtype=bool)
        in_win[max(0, y0 - radius):y0 + radius + 1, max(0, x0 - radius):x0 + radius + 1] = True
        cand = np.flatnonzero(fr & in_win)
        if cand.size == 0:
            return ctx.nearest_flat(i)
        order = np.lexsort((cand, dist.ravel()[cand]))      # by distance, then row-major index
        cand = cand[order][: int(self.params["max_candidates"])]
        region = in_win & (dist >= 0)
        grid = ctx.grid(i)
        best, best_score = -1, -np.inf
        for t in cand:
            ty, tx = divmod(int(t), w)
            dt = ctx.bfs(i, tx, ty)
            score = float(dt[region].mean()) - float(dist[ty, tx])
            if score > best_score:
                best, best_score = int(t), score
        return best

    # ------------------------------------------------------------------ r3
    def _voronoi(self, ctx: _Context, i: int, comp: np.ndarray) -> int:
        fr = ctx.frontier(i)
        if not fr.any():
            return -1
        big = np.iinfo(np.int32).max
        stack = []
        for j in comp:       # ascending robot index: argmin keeps the lowest index on ties
            dj = ctx.bfs(i, int(ctx.pos[j, 0]), int(ctx.pos[j, 1]))
            stack.append(np.where(dj >= 0, dj, big))
        owner = np.argmin(np.stack(stack), axis=0)
        mine = int(np.flatnonzero(comp == i)[0])
        own = fr & (owner == mine)
        if own.any():
            return ctx.nearest_flat(i, own)
        return ctx.nearest_flat(i)
