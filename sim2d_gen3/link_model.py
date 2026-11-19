"""측정으로 보정되지 않은 표준 모형 기반 실제형 합성 링크.

벽(F1, X301·X3b-01)
-------------------
벽은 원본 관례인 ``gt_map[y,x] == -1``이다. 두 칸 중심을 잇는 선분이 지나는 칸을 4연결 supercover로 순회하고, 그
순서열에서 연속한 벽 칸 묶음 수를 센다(계약: "직선이 지나는 연속한 벽 칸 묶음"). 순회는 정수 연산이다. 다음 세로 경계와
가로 경계 중 선분이 먼저 만나는 쪽으로 한 칸 나아가고, 두 경계를 **정확히 동시에**(격자 꼭짓점) 지나면 꼭짓점에 닿은
옆 두 칸을 **하나의 위치**로 묶어 둘 중 하나라도 벽이면 그 위치를 벽으로 본다. 그래서 대각으로만 닿은 두 벽 칸 사이를
선이 빠져나가지 못한다(X3b-01). 두 칸을 따로 넣지 않고 하나로 묶는 이유는, 따로 넣으면 두 칸의 순서에 따라 묶음 수가
달라질 수 있기 때문이다. 끝점은 (x, y) 사전순으로 정렬한 뒤 한 방향으로만 계산하므로 ``walls(i, j)``는 끝점 교환과 로봇
번호 순열에 불변이다(구성으로 보장, X301).

결과 성질: 벽 수가 0보다 큰 것은 선분이 닿는(닫힌 칸 기준) 칸 중 벽이 있는 것과 같다. 선분이 지나는 칸은 Bresenham
표본의 상위 집합이므로 새 값은 같은 방향의 예전 Bresenham 값 이상이다. 수평·수직 선분은 예전과 같다. 예전 값은 계약보다
칸을 덜 표본했으며, 실제 지도(train_v2·val_v2) 무작위 쌍의 12~26%에서 새 값이 1~6 크다(F1 문서 1절). 이는 계약 대비
과소 계수의 크기이며, 비스듬히 문을 지나는 선이 문틀 칸을 스치면 벽 하나로 센다는 뜻이기도 하다.

그늘(F1, X304: 이동 거리 기준)
-----------------------------
쌍 (i, j)의 그늘은 정상 분산 ``shadow_sigma_db**2``인 AR(1)이다. 상관의 단위는 **이동 거리**다(파라미터 시트 70·96행의
"한 칸 이동당 상관"). 시각이 증가한 ``update``마다 쌍의 유효 상관은 ``rho_eff = shadow_rho ** d``이고, ``d``는 직전 그늘
갱신(직전에 시각이 증가했던 ``update``) 이후 두 끝점의 변위(칸 단위 유클리드) 합이다. 새 값은
``rho_eff * 이전 + sqrt(1 - rho_eff**2) * N(0, sigma)``다. 정지한 쌍(d = 0)은 그늘이 변하지 않는다. 같은 이동을 한 번에
하든 여러 갱신으로 나누든(직선 이동이면 변위 합이 같으므로) 조건부 분포가 같다. 첫 ``update``는 정상 분포에서 표본한다.

난수 짝짓기: 시각이 증가한 ``update``마다 이동 여부와 무관하게 상삼각 쌍 수만큼 정규 난수를 같은 순서로 소비한다. 따라서
난수 소비는 갱신 횟수와 쌍 순서로만 정해지고, 같은 에피소드 시드면 정책이 달라도 같은 난수 열을 쓴다. 같은 ``t_s``의 반복
호출은 난수를 쓰지 않고 그늘도 바꾸지 않는다(위치·지도가 바뀌면 기하량만 다시 계산한다). 같은 시각에 위치가 바뀐 호출은
그늘 갱신의 기준 위치(anchor)를 바꾸지 않는다.

모형 한계: 시간에 따른 빠른 페이딩과 움직이는 장애물(사람·다른 로봇 몸체)에 의한 그늘 변화는 없다. 그늘은 쌍마다 독립인
과정이며 위치에 고정된 공간 그늘장이 아니다(같은 곳으로 돌아와도 같은 값이 되지 않는다). 대각 SNR은 +inf다.

legacy 동작은 프로필 필드 ``hard_range_m``(원판 반경 차단)과 ``fixed_frame_loss``(프레임 크기 무관 고정 손실)로 켠다.
이름 문자열에 의존하지 않는다(``link_profiles`` 모듈 설명).
"""
from dataclasses import dataclass
import math
import numpy as np
from numba import njit
from .link_profiles import LinkProfile

SHADOW_CORRELATION_BASIS = 'distance_cells'   # [F1] rho_eff = shadow_rho ** (두 끝점 변위 합, 칸)
WALL_TRAVERSAL = 'supercover_4conn_canonical'  # [F1] 정규 순서 + 꼭짓점 통과 시 옆 두 칸을 한 위치로 묶음


@dataclass
class LinkState:
    t_s: float
    dist_m: np.ndarray
    n_walls: np.ndarray
    snr_db: np.ndarray
    rate_bps: np.ndarray
    per_ref: np.ndarray
    adjacency: np.ndarray


@njit(cache=False)
def _walls_between(grid, xa, ya, xb, yb):
    """두 칸 중심을 잇는 선분의 연속 벽 묶음 수(모듈 설명). 끝점 순서에 무관하다."""
    if xb < xa or (xb == xa and yb < ya):
        xa, ya, xb, yb = xb, yb, xa, ya
    dx, dy = abs(xb-xa), abs(yb-ya)
    sx = 1 if xb > xa else -1
    sy = 1 if yb > ya else -1
    x, y = xa, ya
    inside = grid[y, x] == -1
    count = 1 if inside else 0
    ix, iy = 0, 0
    while ix < dx or iy < dy:
        a = (1+2*ix)*dy      # 다음 세로 경계까지의 매개변수 비교(정수, 칸 중심 좌표를 2배)
        b = (1+2*iy)*dx      # 다음 가로 경계
        if a == b:
            # 격자 꼭짓점 통과: 옆 두 칸은 하나의 위치다(어느 쪽이든 벽이면 벽)
            hit = grid[y, x+sx] == -1 or grid[y+sy, x] == -1
            if hit and not inside:
                count += 1
            inside = hit
            x += sx
            y += sy
            ix += 1
            iy += 1
        elif a < b:
            x += sx
            ix += 1
        else:
            y += sy
            iy += 1
        hit = grid[y, x] == -1
        if hit and not inside:
            count += 1
        inside = hit
    return count


@njit(cache=False)
def _geometry(pos, grid, cell):
    n = len(pos)
    dist = np.zeros((n, n))
    walls = np.zeros((n, n), dtype=np.int32)
    for i in range(n):
        for j in range(i+1, n):
            x, y = pos[i]
            x1, y1 = pos[j]
            dx, dy = abs(x1-x), abs(y1-y)
            dist[i,j] = dist[j,i] = math.sqrt(dx*dx+dy*dy)*cell
            walls[i,j] = walls[j,i] = _walls_between(grid, x, y, x1, y1)
    return dist, walls


def count_walls(grid: np.ndarray, a, b) -> int:
    """두 칸 ``a=(x, y)``, ``b=(x, y)`` 사이 연속 벽 묶음 수(시험·진단용 공개 함수)."""
    g = np.asarray(grid)
    return int(_walls_between(g, int(a[0]), int(a[1]), int(b[0]), int(b[1])))


class LinkModel:
    def __init__(self, profile: LinkProfile, num_nodes: int, seed: int = 0):
        if not isinstance(num_nodes, int) or num_nodes < 1:
            raise ValueError('num_nodes')
        self.profile, self.num_nodes, self.seed = profile, num_nodes, seed
        self.reset()

    def reset(self, seed: int | None = None) -> None:
        if seed is not None:
            self.seed = seed
        self._rng = np.random.default_rng(self.seed)
        self._time = None
        self._shadow = np.zeros((self.num_nodes, self.num_nodes))
        self._anchor = None          # 직전 그늘 갱신 때의 위치(int[N,2])

    def update(self, positions_cells: np.ndarray, gt_map: np.ndarray, t_s: float) -> LinkState:
        p = self.profile
        pos, grid = np.asarray(positions_cells), np.asarray(gt_map)
        if pos.shape != (self.num_nodes, 2) or not np.issubdtype(pos.dtype, np.integer):
            raise ValueError('positions must be int[N,2]')
        if grid.ndim != 2 or np.any(pos < 0) or np.any(pos[:,0] >= grid.shape[1]) or np.any(pos[:,1] >= grid.shape[0]):
            raise ValueError('positions outside map')
        if not math.isfinite(t_s) or t_s < 0 or (self._time is not None and t_s < self._time):
            raise ValueError('time must be monotonic')
        pos64 = pos.astype(np.int64)
        if self._time is None or t_s > self._time:
            idx = np.triu_indices(self.num_nodes, 1)
            z = self._rng.normal(0, p.shadow_sigma_db, len(idx[0]))   # 이동과 무관하게 같은 개수를 소비
            if self._time is not None:
                step = (pos64 - self._anchor).astype(np.float64)
                moved = np.hypot(step[:, 0], step[:, 1])
                rho = p.shadow_rho ** (moved[idx[0]] + moved[idx[1]])
                z = rho*self._shadow[idx] + np.sqrt(1-rho**2)*z
            self._shadow[idx] = z
            self._shadow[(idx[1], idx[0])] = z
            self._time = float(t_s)
            self._anchor = pos64.copy()
        dist, walls = _geometry(pos64, grid, p.cell_size_m)
        pl = p.pl0_db + 10*p.exponent*np.log10(np.maximum(dist, p.ref_dist_m)/p.ref_dist_m)
        pl += walls*p.wall_loss_db + self._shadow
        snr = p.tx_power_dbm-pl-(-174+10*np.log10(p.bandwidth_mhz*1e6)+p.noise_figure_db)
        rate, threshold = np.zeros_like(dist), np.zeros_like(dist)
        for t, r in p.rate_table:
            mask = snr >= t
            rate[mask], threshold[mask] = r, t
        per = 1/(1+np.exp(np.clip((snr-threshold)/p.per_slope_db+np.log(9.), -700, 700)))
        if p.hard_range_m is not None:
            rate[dist > p.hard_range_m] = 0.
        per[rate == 0] = 1.
        if p.fixed_frame_loss is not None:
            per[rate > 0] = p.fixed_frame_loss
        np.fill_diagonal(snr, np.inf)
        np.fill_diagonal(rate, 0.)
        np.fill_diagonal(per, 0.)
        return LinkState(float(t_s), dist, walls, snr, rate, per, rate > 0)
