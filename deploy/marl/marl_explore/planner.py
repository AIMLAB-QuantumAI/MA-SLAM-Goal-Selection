"""
planner.py — GPU 거리장(distance field) 기반 내부 내비게이션 (ROS move_base 대체).

각 로봇(타입별 cost grid)에 대해 robot-cell seed multi-source wavefront(8-연결 Jacobi
relaxation, 미터 단위) 로 geodesic 거리장 D 를 풀어:
  - centroid 까지 cost = D[goal_cell]  (reachable ⟺ D<inf, ≤ MAX_GOAL_COST)
  - follower 경로 = goal→robot steepest descent backtrace

cost 규약: free=1.0, unknown=UNKNOWN_PEN(통행가능-페널티; 프론티어가 unknown edge 에
있으므로 막으면 영원히 도달불가 — assigner navfn_reachable_goal 버그 회피), occ/inflated=inf.
plan 해상도 PLAN_CELL(0.2m) 로 belief 다운샘플.
"""
import math
import numpy as np
import torch
import torch.nn.functional as Fnn
from . import config as C

UNKNOWN_PEN = 1.5            # unknown 셀 통행 페널티 (free=1.0 대비)
INF = 1e9

# 8-이웃 (dr,dc) 와 기하 거리계수
_DIRS = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
         (-1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)),
         (1, -1, math.sqrt(2)), (1, 1, math.sqrt(2))]


def _shift(t, dr, dc, fill):
    """t (E,H,W) 를 (dr,dc) 만큼 시프트, 노출된 경계는 fill 로 채움(wrap 방지)."""
    out = torch.roll(t, shifts=(dr, dc), dims=(1, 2))
    if dr > 0:
        out[:, :dr, :] = fill
    elif dr < 0:
        out[:, dr:, :] = fill
    if dc > 0:
        out[:, :, :dc] = fill
    elif dc < 0:
        out[:, :, dc:] = fill
    return out


def build_cost(belief, footprint, plan_cell=C.PLAN_CELL, cell=C.CELL, infl_weight=C.INFL_WEIGHT):
    """belief (E,H,W) int8 → (pen (E,Hp,Wp) f32, lethal (E,Hp,Wp) bool) at plan 해상도.
    실제 noetic move_base costmap inflation 모델을 모사 (D2; footprint=config.COSTMAP[type]):
      - inscribed 안: lethal (pen=INF; 로봇이 충돌)
      - inscribed~inflation 사이: 지수감쇠 graded cost pen=1+w·exp(-cost_scaling·(d-inscribed))  (navfn 처럼 벽 회피)
      - 그 밖: base 1.   unknown 은 max(pen, UNKNOWN_PEN).
    장애물까지 거리 d 는 bounded 8-conn ring dilation 으로 근사(반경 작아 cheap)."""
    import math
    E, H, W = belief.shape
    dev = belief.device
    occ = (belief == C.OCC).float()[:, None]
    unk = (belief == C.UNK).float()[:, None]
    scale = cell / plan_cell
    Hp, Wp = max(1, round(H * scale)), max(1, round(W * scale))
    occ_d = Fnn.interpolate(occ, size=(Hp, Wp), mode="area")[:, 0]
    unk_d = Fnn.interpolate(unk, size=(Hp, Wp), mode="area")[:, 0]
    obst = occ_d > 0.20
    insc, infl, cs = footprint["inscribed"], footprint["inflation"], footprint["cost_scaling"]
    n_rings = max(1, int(math.ceil(infl / plan_cell)))
    leth_rings = max(1, int(round(insc / plan_cell)))
    # 장애물까지 거리 d[m] (ring dilation; 0=obstacle, i·plan_cell=i번째 링)
    d = torch.full((Hp, Wp) if E == 1 else (E, Hp, Wp), INF, device=dev)
    if d.dim() == 2:
        d = d[None].expand(E, Hp, Wp).clone()
    d[obst] = 0.0
    cur = obst.clone()
    k = torch.ones((1, 1, 3, 3), device=dev)
    for i in range(1, n_rings + 1):
        grown = Fnn.conv2d(cur.float()[:, None], k, padding=1)[:, 0] > 0.5
        ring = grown & (~cur)
        d = torch.where(ring & (d >= INF * 0.5), torch.full_like(d, i * plan_cell), d)
        cur = grown
    lethal = d <= (leth_rings + 1e-6) * plan_cell                      # 장애물 + inscribed halo
    grad = torch.exp(-cs * (d - insc).clamp(min=0.0))                  # ROS inflation 감쇠
    grad = torch.where(d <= infl + 1e-6, grad, torch.zeros_like(grad))
    pen = 1.0 + infl_weight * grad
    pen = torch.where(unk_d > 0.5, torch.maximum(pen, torch.full_like(pen, UNKNOWN_PEN)), pen)
    pen = torch.where(lethal, torch.full_like(pen, INF), pen)
    return pen, lethal


def distance_field(pen, seeds_rc, plan_cell=C.PLAN_CELL, max_iter=None, check_every=8):
    """pen (E,Hp,Wp) f32 (INF=blocked), seeds_rc (E,2) long (row,col) → D (E,Hp,Wp) [m].
    8-연결 Jacobi relaxation; edge cost = g·plan_cell·0.5·(pen_a+pen_b).
    최적화: (1) edge cost 는 pen(정적)으로 1회 precompute(루프 내 pen shift 제거),
            (2) 수렴검사는 check_every 마다(GPU 동기 비용 8× 절감).  → GPU 속도 대폭 개선."""
    E, Hp, Wp = pen.shape
    dev = pen.device
    D = torch.full((E, Hp, Wp), INF, device=dev)
    eidx = torch.arange(E, device=dev)
    sr = seeds_rc[:, 0].clamp(0, Hp - 1); sc = seeds_rc[:, 1].clamp(0, Wp - 1)
    blocked = pen >= INF * 0.5
    D[blocked] = INF
    D[eidx, sr, sc] = 0.0
    if max_iter is None:
        # 유효 goal 은 cost ≤ MAX_GOAL_COST 만 → 그 거리(셀)까지만 wavefront 전파하면 충분.
        # 그 너머 셀은 cost>MAX → action mask 에서 어차피 탈락(정확도 손실 없음). diameter 전체 불필요.
        max_iter = int(1.5 * C.MAX_GOAL_COST / plan_cell) + 8
    # 정적 edge cost precompute: 방향별 (이웃 D 시프트, 그 방향 진입비용)
    edges = []
    for dr, dc, g in _DIRS:
        pen_n = _shift(pen, dr, dc, INF)
        edges.append((dr, dc, g * plan_cell * 0.5 * (pen + pen_n)))
    for it in range(max_iter):
        best = D
        for dr, dc, edge in edges:
            best = torch.minimum(best, _shift(D, dr, dc, INF) + edge)
        best[blocked] = INF
        best[eidx, sr, sc] = 0.0
        if it % check_every == 0 and torch.equal(best, D):
            break
        D = best
    return D


def cost_to(D, centroids_world, gw, plan_cell=C.PLAN_CELL, snap=2):
    """D (E,Hp,Wp), centroids_world (E,k,2) → cost (E,k) [m], reach_cell (E,k,2) long(row,col).
    reachable ⟺ cost < INF/2.  snap>0: centroid plan-cell 이 blocked(INF)면 ±snap 창에서
    최소 D 셀로 snap (해상도/inflation 불일치로 인한 false-unreachable 회피; assigner snap_goal)."""
    E, k, _ = centroids_world.shape
    Hp, Wp = D.shape[1], D.shape[2]
    ox, oy = gw.origin
    col = ((centroids_world[..., 0] - ox) / plan_cell).floor().long().clamp(0, Wp - 1)
    row = ((centroids_world[..., 1] - oy) / plan_cell).floor().long().clamp(0, Hp - 1)
    eidx = torch.arange(E, device=D.device)[:, None].expand(E, k)
    cost = D[eidx, row, col].clone()
    rrow, rcol = row.clone(), col.clone()
    if snap > 0:
        # 창 내 최소 D 로 갱신 (blocked 인 곳만 의미; 작은 윈도라 cheap)
        for dr in range(-snap, snap + 1):
            for dc in range(-snap, snap + 1):
                rr = (row + dr).clamp(0, Hp - 1); cc = (col + dc).clamp(0, Wp - 1)
                cand = D[eidx, rr, cc]
                better = cand < cost
                cost = torch.where(better, cand, cost)
                rrow = torch.where(better, rr, rrow)
                rcol = torch.where(better, cc, rcol)
    return cost, torch.stack([rrow, rcol], dim=-1)


def backtrace_path(D, goal_rc, plan_cell=C.PLAN_CELL, max_len=400):
    """D (1,Hp,Wp) (robot-seeded), goal_rc (row,col) → world polyline [(x,y),...] robot→goal.
    goal 에서 D 가 작아지는 8-이웃으로 내려가 robot(D=0) 까지 backtrace 후 reverse.
    단일 env 용(env.step 에서 활성 옵션마다 호출)."""
    Hp, Wp = D.shape[1], D.shape[2]
    d = D[0]
    r, c = int(goal_rc[0]), int(goal_rc[1])
    if d[r, c] >= INF * 0.5:
        return []                                     # unreachable
    path = [(r, c)]
    for _ in range(max_len):
        if d[r, c] <= 1e-6:
            break
        best = (d[r, c], r, c)
        for dr, dc, _g in _DIRS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < Hp and 0 <= nc < Wp and d[nr, nc] < best[0]:
                best = (d[nr, nc], nr, nc)
        if best[1] == r and best[2] == c:
            break
        r, c = best[1], best[2]
        path.append((r, c))
    path = path[::-1]                                 # robot→goal
    return path
