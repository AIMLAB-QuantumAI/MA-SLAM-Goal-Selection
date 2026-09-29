"""노트북 01에서 쓰는 시각화·미리보기 도구.

이 파일은 "학습을 돌리기 전에 눈으로 확인하는" 기능만 모아 두었다. 노트북(01_train_2d_ippo.ipynb)의 각 셀이 아래 함수를 한 번씩
부르도록 되어 있어서, 노트북만 열어도 쓸 수 있고 이 파일을 읽으면 내부 동작도 따라갈 수 있다.

기능                       함수                          하는 일
-------------------------  ----------------------------  ------------------------------------------------------------
1. 지도 로딩               load_map, plot_map            타일 수에 맞는 지도를 만들고(5x5면 246x146) 벽·통로를 그린다
2. 에이전트 불러오기       load_agents, plot_agents      입력한 개수만큼 에이전트를 배치하고 색상·번호로 구분해 그린다
3. 경로 계획법 미리보기    preview_global_planner        고른 전역 계획기가 지도 위에서 만든 경로를 그린다
4. 제어 기법 미리보기      preview_controller            고른 제어기가 목표 속도를 얼마나 잘 따라가는지 그래프로 그린다
(참고) 선택 가능한 이름    ALGORITHM_GUIDE, print_algorithm_guide

좌표 규칙(프로젝트 전체 공통): 지도는 ``[행(y), 열(x)]`` 배열이고 셀 (x, y)의 중심이 점 (x, y)이다. 그림에서는 y가 아래로 커진다(배열을
그대로 보는 방향). 지도 값은 -1이 벽, 0이 자유 공간이다.

이 파일을 직접 실행하면(python scripts/viz_scene.py) 작은 예제 그림을 저장하고 끝난다. 노트북에서는 ``import viz_scene as viz``로 쓴다.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence

import numpy as np

# scripts/ 안의 파일을 `python scripts/x.py`로 직접 실행하면 저장소 루트가 sys.path에 없어서 sim2d, planners 등을 못 찾는다.
# 그래서 루트를 직접 넣어 준다(노트북에서는 설정 셀이 이미 넣어 두므로 중복 삽입은 하지 않는다).
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _warn_stale() -> None:
    """코드를 고친 뒤 커널을 다시 시작하지 않았으면 알린다(옛 코드로 지도·에이전트가 그려지는 것을 막기 위해)."""
    try:
        from nb_utils import warn_if_stale
    except ImportError:
        return
    warn_if_stale()

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap, hsv_to_rgb  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

def _setup_korean_font() -> Optional[str]:
    """그림의 한글(제목·범례)이 네모(□)로 깨지지 않도록 한글을 지원하는 폰트를 골라 matplotlib 기본 폰트로 지정한다.

    윈도우에는 보통 'Malgun Gothic'이 있다. 하나도 없으면 None을 돌려주고 안내만 출력한다(그림은 그려지지만 한글이 깨질 수 있다).
    """
    from matplotlib import font_manager

    for candidate in ("Malgun Gothic", "NanumGothic", "Noto Sans CJK KR", "AppleGothic", "Gulim", "Dotum"):
        try:
            font_manager.findfont(candidate, fallback_to_default=False)
        except ValueError:
            continue
        plt.rcParams["font.family"] = [candidate, "DejaVu Sans"]  # 뒤의 DejaVu는 한글 이외 글자를 위한 예비 폰트
        plt.rcParams["axes.unicode_minus"] = False              # 한글 폰트에서 음수 부호(-)가 깨지는 것을 막는다
        return candidate
    print("[viz_scene] 한글 폰트를 찾지 못했습니다. 그림의 한글이 깨져 보일 수 있습니다.")
    return None


KOREAN_FONT = _setup_korean_font()

OCCUPIED = -1        # 지도에서 벽을 뜻하는 값
BASE_TILE = (50, 30)  # 기본 지도 한 장(타일)의 (가로, 세로) 셀 수

# ----------------------------------------------------------------------------------------------------------------------
# 선택 가능한 알고리즘 안내(노트북 설정 셀의 주석과 같은 내용을 코드로도 보여 주기 위한 표)
# ----------------------------------------------------------------------------------------------------------------------
ALGORITHM_GUIDE = {
    "전역 경로 계획(GLOBAL_PLANNER): 시작점에서 목표점까지 벽을 피하는 전체 경로를 만든다": {
        "astar": "A*. 가장 빠르고 최단 경로를 보장한다(기본값).",
        "dijkstra": "다익스트라. A*와 같은 최단 경로, 목표를 모를 때도 쓰는 방식이다.",
        "flow_field": "흐름장. 목표별 거리장을 캐시해 같은 목표를 향하는 에이전트가 많을 때 유리하다(대규모용).",
        "rrt": "RRT. 무작위 표본 트리. 좁은 통로에서 느리고 경로가 구불구불하다.",
        "rrt_star": "RRT*. RRT에 경로 재연결을 더해 경로를 다듬는다. 더 느리다.",
        "cbs": "CBS. 여러 에이전트의 충돌 없는 최적 경로를 함께 찾는다. 소수 에이전트 전용이다.",
    },
    "지역 경로 계획(LOCAL_PLANNER): 경로를 따라가면서 가까운 장애물·다른 로봇을 피할 속도를 고른다": {
        "orca": "ORCA. 서로 속도를 나누어 피하는 방식. 많은 로봇이 붐빌 때 권장(기본값).",
        "dwa": "DWA. 갈 수 있는 속도 후보를 시뮬레이션해 점수가 높은 것을 고른다.",
        "teb": "TEB. 경로를 탄성 띠로 보고 장애물 반발을 반영해 다듬는다. 계산이 가장 무겁다.",
        "apf": "APF. 목표는 끌어당기고 장애물은 밀어내는 인공 포텐셜 장. 막다른 곳에서 멈출 수 있다.",
    },
    "안전 필터(SAFETY_FILTER): 어떤 명령이 와도 충돌 직전이면 속도를 안전하게 고쳐 준다": {
        "cbf": "제어 장벽 함수(CBF) QP 필터. 모델 가정 범위 안에서만 충돌 회피를 보장한다.",
    },
    "저수준 제어기(CONTROLLER): 목표 속도를 내도록 가속도 명령을 계산한다": {
        "pid": "PID. 가장 단순하고 빠르다(기본값).",
        "lqr": "LQR. 모델로 최적 이득을 계산하는 상태 피드백.",
        "smc": "슬라이딩 모드 제어. 외란에 강하지만 떨림(chattering)을 경계층으로 줄인다.",
        "mrac": "모델 참조 적응 제어. 구동기 이득이 다를 때 스스로 이득을 조정한다.",
        "mpc": "모델 예측 제어. 앞으로의 응답을 최적화한다. 제한이 걸리면 계산이 무겁다.",
        "wbc": "전신 제어. 바퀴 토크 한계를 지키며 몸체 가속도를 배분한다.",
        "dob": "외란 관측기. 외란을 추정해 상쇄한다.",
        "drl": "강화학습 정책(구조만 제공, 학습된 가중치 없음: 해석적 초기화로 P 제어를 흉내 냄).",
        "gp": "가우시안 프로세스 잔차 학습 보상(느림: 128대 기준 약 17ms).",
        "diffusion": "확산 정책(구조만 제공, 학습된 가중치 없음). 후보를 여러 개 뽑아 비용이 가장 낮은 것을 고른다.",
    },
}


def print_algorithm_guide() -> None:
    """선택할 수 있는 경로 계획법·안전 필터·제어기 이름과 한 줄 설명을 출력한다."""
    for group, items in ALGORITHM_GUIDE.items():
        print(f"\n[{group}]")
        for name, text in items.items():
            print(f"  {name:<11s} {text}")


# ----------------------------------------------------------------------------------------------------------------------
# 1. 지도 로딩
# ----------------------------------------------------------------------------------------------------------------------
@dataclass
class MapScene:
    """load_map()이 돌려주는 값. 그림을 그리거나 다음 단계(에이전트 배치)에 넘길 때 쓴다."""

    gt_map: np.ndarray                     # int8[H, W]  실제 지도. -1 벽, 0 자유 공간
    tiles: tuple                           # (tiles_x, tiles_y)  타일을 가로·세로 몇 장 붙였는가
    door_cells: np.ndarray                 # bool[H, W]  이음매 통로로 새로 뚫린 셀(타일이 1장이면 전부 False)
    report: dict = field(default_factory=dict)   # sim2d.maps.build_map의 보고서(통로 위치 등)
    summary: dict = field(default_factory=dict)  # 크기, 자유 셀 비율, 연결 성분 수, 외곽벽, 이음매별 통로 수


def _tiles_of(source) -> tuple:
    """TrainSettings(또는 타일 수를 직접 준 튜플/리스트)에서 (tiles_x, tiles_y)를 뽑는다."""
    tiles = getattr(source, "map_tiles", source)
    tiles = tuple(int(t) for t in tiles)
    if len(tiles) != 2 or min(tiles) < 1:
        raise ValueError(f"타일 수는 양의 정수 두 개(tiles_x, tiles_y)여야 합니다: {source!r}")
    return tiles


def load_map(source=(5, 5), seed: int = 0, map_config: Optional[dict] = None) -> MapScene:
    """지도를 만들어(불러와) MapScene으로 돌려준다.

    source     : 노트북의 ``settings`` 객체 또는 ``(tiles_x, tiles_y)``. (1, 1)이면 기본 50x30 지도, (5, 5)이면 246x146 대형 지도(이웃한 타일이 벽 한 겹을 공유한다).
    seed       : 타일 뒤집기·통로 위치를 정하는 시드. 같은 시드면 항상 같은 지도가 나온다.
    map_config : 통로 규칙을 바꾸고 싶을 때 sim2d.maps.MapConfig의 필드를 dict로 준다.
                 예) {"doors_vertical_seam": 3, "doors_horizontal_seam": 4, "door_width": 2, "tile_transform": "flip"}
                 - doors_vertical_seam / doors_horizontal_seam: 세로 벽(좌우 타일 사이) / 가로 벽(위아래 타일 사이) 하나에 뚫는 통로 수(각각 최소 2, 기본 2 / 3)
                 - door_width    : 통로 폭(셀)
                 - tile_transform: "none"이면 같은 타일을 그대로 복제, "flip"이면 타일마다 좌우·상하를 무작위로 뒤집어 붙인다
    """
    _warn_stale()
    from sim2d import maps

    tiles = _tiles_of(source)
    if tiles == (1, 1):
        # 타일이 한 장이면 붙일 이음매가 없으므로 기본 지도를 그대로 쓴다(기존 환경과 완전히 같은 지도).
        gt_map = maps.build_base_tile()
        report: dict = {}
        door_cells = np.zeros(gt_map.shape, dtype=bool)
    else:
        cfg = maps.MapConfig(**(map_config or {}))
        result = maps.build_map(tiles, cfg, seed=seed)  # 타일 복제 -> 이음매 통로 뚫기 -> 전체 연결 보장
        gt_map, report = result.gt_map, result.report
        door_cells = maps.door_mask(report)

    check = maps.verify_map(gt_map, tiles)  # 연결 성분 수, 외곽벽 무결성, 이음매 통로 수를 다시 검사한다
    free = gt_map != OCCUPIED
    summary = {
        "지도 크기(가로x세로)": f"{gt_map.shape[1]}x{gt_map.shape[0]}",
        "타일 수": f"{tiles[0]}x{tiles[1]}",
        "자유 셀 비율": round(float(free.mean()), 3),
        "연결 성분 수(1이면 모든 자유 셀이 서로 갈 수 있음)": int(check.get("components", -1)),
        "외곽벽 이상 없음": bool(check.get("outer_wall_ok", False)),
        "이음매 수": int(check.get("seam_count", 0)),
        "세로 벽 하나당 통로 수(최소/최대)": (min(check["doors_vertical"], default=None), max(check["doors_vertical"], default=None)),
        "가로 벽 하나당 통로 수(최소/최대)": (min(check["doors_horizontal"], default=None), max(check["doors_horizontal"], default=None)),
    }
    return MapScene(gt_map=gt_map, tiles=tiles, door_cells=door_cells, report=report, summary=summary)


def _draw_map(ax, gt_map: np.ndarray, door_cells: Optional[np.ndarray] = None, known_map: Optional[np.ndarray] = None,
              tiles: tuple = (1, 1), show_tile_grid: bool = True, show_doors: bool = True) -> None:
    """지도 배경(벽·자유 공간·통로·타일 경계)을 ax에 그린다. plot_map과 plot_agents가 함께 쓴다."""
    h, w = gt_map.shape
    # 0=자유(밝은 회색), 1=벽(짙은 회색), 2=통로(주황), 3=이미 알려진 자유 공간(연한 하늘색)을 하나의 그림으로 합친다.
    canvas = np.zeros((h, w), dtype=np.int8)
    canvas[gt_map == OCCUPIED] = 1
    if known_map is not None:
        canvas[(known_map == 1) & (gt_map != OCCUPIED)] = 3
    if show_doors and door_cells is not None:
        canvas[door_cells & (gt_map != OCCUPIED)] = 2
    cmap = ListedColormap(["#f2f2f2", "#3a3a3a", "#f5a623", "#cfe8ff"])
    ax.imshow(canvas, cmap=cmap, vmin=0, vmax=3, interpolation="nearest")  # 셀 (x, y)의 중심이 좌표 (x, y)가 된다

    if show_tile_grid and tiles != (1, 1):
        # 타일 경계선: 타일이 어디서 이어 붙었는지 한눈에 보이게 점선을 긋는다.
        for i in range(1, tiles[0]):
            ax.axvline(i * (BASE_TILE[0] - 1), color="#1f77b4", lw=0.6, ls=":")  # 이음매 벽(1칸) 한가운데
        for j in range(1, tiles[1]):
            ax.axhline(j * (BASE_TILE[1] - 1), color="#1f77b4", lw=0.6, ls=":")
    ax.set_xlim(-0.5, w - 0.5)
    ax.set_ylim(h - 0.5, -0.5)  # y가 아래로 커지도록(배열을 그대로 보는 방향)
    ax.set_aspect("equal")


def plot_map(scene: MapScene, show_tile_grid: bool = False, show_doors: bool = False, title: Optional[str] = None,
             figsize: Optional[tuple] = None):
    """지도를 그린다. (fig, ax)를 돌려준다.

    색: 짙은 회색=벽, 밝은 회색=자유 공간, 주황=타일 이음매에 뚫은 통로, 파란 점선=타일 경계.
    기본은 통로를 자유 공간과 같은 색(밝은 회색)으로 그려 벽의 틈으로 보이게 한다. show_doors=True면 통로를 주황색으로 강조하고,
    show_tile_grid=True면 타일 경계선(파란 점선)을 벽 한가운데에 긋는다.
    """
    h, w = scene.gt_map.shape
    figsize = figsize or (min(14.0, 0.06 * w + 4.0), min(9.0, 0.06 * h + 3.0))
    fig, ax = plt.subplots(figsize=figsize)
    _draw_map(ax, scene.gt_map, scene.door_cells, None, scene.tiles, show_tile_grid, show_doors)
    n_doors = int(scene.door_cells.sum())
    ax.set_title(title or f"Map {w}x{h} (tiles {scene.tiles[0]}x{scene.tiles[1]}, door cells {n_doors})")
    ax.set_xlabel("x (col)")
    ax.set_ylabel("y (row)")
    fig.tight_layout()
    return fig, ax


# ----------------------------------------------------------------------------------------------------------------------
# 2. 에이전트 불러오기
# ----------------------------------------------------------------------------------------------------------------------
def agent_colors(n: int) -> list:
    """에이전트 n대가 서로 다른 색을 갖도록 RGB 색 n개를 돌려준다.

    10대 이하는 눈에 확 띄는 tab10을 쓴다. 그보다 많으면 황금비(0.618)만큼씩 색상(hue)을 건너뛰며 골라서 이웃한 번호끼리 색이
    최대한 다르게 하고, 채도·명도를 세 단계로 번갈아 바꿔 128대까지도 색이 겹치지 않게 한다(측정: 11~21대는 색 사이 최소 RGB 거리
    0.24 이상, 128대는 0.047). 색만으로 구분이 어려운 많은 대수에서는 그림 속 번호가 구분을 도와준다.
    """
    if n < 1:
        raise ValueError("n은 1 이상이어야 합니다")
    if n <= 10:
        return [tuple(plt.get_cmap("tab10")(i)[:3]) for i in range(n)]
    levels = [(0.85, 0.95), (0.65, 0.80), (0.95, 0.62)]  # (채도, 명도) 세 단계
    colors = []
    for i in range(n):
        hue = (i * 0.6180339887498949) % 1.0
        s, v = levels[i % 3]
        colors.append(tuple(float(c) for c in hsv_to_rgb((hue, s, v))))
    return colors


def _text_color(rgb) -> str:
    """배경색 위에서 잘 읽히도록 밝은 색이면 검정, 어두운 색이면 흰색 글자를 고른다."""
    luminance = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return "black" if luminance > 0.55 else "white"


def env_kwargs(settings) -> dict:
    """노트북의 settings를 MultiAgentExplorationEnv 생성자 인자로 바꾼다.

    기본값과 다른 설정만 넘긴다. 그래서 기본 설정(4대, 50x30)은 예전 환경과도 그대로 호환된다.
    """
    kw: dict = {"num_agents": settings.num_agents, "spawn_mode": settings.spawn_mode}
    if tuple(settings.map_tiles) != (1, 1):
        kw["map_tiles"] = tuple(settings.map_tiles)
    if settings.obs_mode != "map":
        kw["obs_mode"] = settings.obs_mode
        kw["local_window"] = settings.local_window
    if settings.neighbor_obs != "all":
        kw["neighbor_obs"] = settings.neighbor_obs
    if settings.knn_k != 8:
        kw["knn_k"] = settings.knn_k
    if settings.aux_obs:
        kw["aux_obs"] = True
    if settings.max_episode_steps is not None:
        kw["max_episode_steps"] = settings.max_episode_steps
    return kw


@dataclass
class AgentScene:
    """load_agents()가 돌려주는 값. 환경을 한 번 reset해서 얻은 '에피소드 시작 시점'의 상태다."""

    env: object                  # 실제 학습에 쓰이는 것과 같은 환경 객체(더 굴려 보고 싶을 때 쓴다)
    positions: np.ndarray        # int[N, 2]  에이전트별 시작 셀 (x, y)
    agent_ids: list              # ["agent_001", ...] 3자리 고유 ID
    colors: list                 # 에이전트별 RGB 색
    statuses: np.ndarray         # int8[N]  0=정상, 1=구동부 고장, 2=완전 고장
    gt_map: np.ndarray           # int8[H, W]  실제 지도
    known_map: np.ndarray        # int8[H, W]  시작 시 라이다로 이미 알게 된 지도(1=자유, -1=벽, 0=모름)
    seed: int
    tiles: tuple = (1, 1)


def load_agents(settings, seed: int = 0) -> AgentScene:
    """설정한 개수의 에이전트를 지도 위에 배치해서 AgentScene으로 돌려준다.

    학습과 똑같은 환경(MultiAgentExplorationEnv)을 만들어 reset한 결과라서, 여기서 보이는 시작 위치가 곧 학습 에피소드의 시작 위치다.
    - settings.num_agents : 에이전트 수(1~128)
    - settings.spawn_mode : "random"이면 자유 공간 아무 데나, "clustered"이면 지도 중앙에 모여서 시작
    - seed                : 같은 시드면 같은 위치에 배치된다
    """
    _warn_stale()
    import env as env_module  # 저장소 루트의 env.py (numba 컴파일 때문에 처음에는 몇 초 걸릴 수 있다)

    environment = env_module.MultiAgentExplorationEnv(**env_kwargs(settings))
    _, info = environment.reset(seed=seed)
    n = int(environment.num_agents)
    ids = list(info.get("agent_ids") or getattr(environment, "agent_ids", None) or [f"agent_{i + 1:03d}" for i in range(n)])
    statuses = np.asarray(info.get("agent_status", np.zeros(n, dtype=np.int8)), dtype=np.int8)
    return AgentScene(
        env=environment, positions=np.asarray(environment.agent_positions, dtype=np.int32).copy(), agent_ids=ids,
        colors=agent_colors(n), statuses=statuses, gt_map=np.asarray(environment.gt_map).copy(),
        known_map=np.asarray(environment.global_map).copy(), seed=seed,
        tiles=tuple(getattr(settings, "map_tiles", (1, 1))),
    )


def agent_table(scene: AgentScene, limit: int = 12) -> str:
    """에이전트 번호·ID·시작 위치·색(16진수)을 표로 만든다. 많으면 앞의 limit개와 마지막 하나만 보여 준다."""
    from matplotlib.colors import to_hex

    def row(i: int) -> str:
        x, y = scene.positions[i]
        return f"{i + 1:>4d}  {scene.agent_ids[i]}  ({int(x):>3d}, {int(y):>3d})  {to_hex(scene.colors[i])}"

    n = len(scene.agent_ids)
    header = "번호  ID         시작 셀(x, y)   색"
    idx = list(range(n)) if n <= limit + 1 else list(range(limit)) + [n - 1]
    lines = [header] + [row(i) for i in idx]
    if n > limit + 1:
        lines.insert(limit + 1, "  ... (중간 생략)")
    return "\n".join(lines)


def plot_agents(scene: AgentScene, show_known: bool = False, show_ids: bool = True, zoom: Optional[Sequence[float]] = None,
                radius: Optional[float] = None, title: Optional[str] = None, figsize: Optional[tuple] = None):
    """지도 위에 에이전트를 그린다. (fig, ax)를 돌려준다.

    - 에이전트마다 색이 다르고, 원 안에 **번호(1부터)** 가 적힌다. ID 전체(agent_001 ...)는 16대 이하일 때 범례로 보여 준다.
    - show_known=True : 시작 시 라이다로 이미 알게 된 영역을 연한 하늘색으로 칠한다(탐사가 시작되는 모습).
    - zoom=(x0, x1, y0, y1) : 그 범위만 확대해서 본다. 대형 지도에서 번호가 작게 보일 때 쓴다.
    - radius : 에이전트 원의 반지름(셀 단위). 생략하면 지도 크기에 맞춰 자동으로 정한다.
    - 고장 상태 표시: 구동부 고장은 네모 테두리, 완전 고장은 X 표시가 겹쳐 그려진다.
    """
    h, w = scene.gt_map.shape
    n = len(scene.agent_ids)
    radius = radius if radius is not None else 0.9 + 0.004 * max(w, h)
    figsize = figsize or (min(14.0, 0.06 * w + 4.0), min(9.0, 0.06 * h + 3.0))
    fig, ax = plt.subplots(figsize=figsize)
    _draw_map(ax, scene.gt_map, None, scene.known_map if show_known else None, scene.tiles, False, False)
    if zoom is not None:
        x0, x1, y0, y1 = zoom
        ax.set_xlim(x0 - 0.5, x1 + 0.5)
        ax.set_ylim(y1 + 0.5, y0 - 0.5)
    fig.tight_layout()

    # 글자 크기를 원 크기에 맞춘다: 축 한 칸(셀)이 화면에서 몇 pt인지 계산해서 원 지름의 60% 정도를 글자 높이로 쓴다.
    x_lo, x_hi = ax.get_xlim()
    axis_pt = ax.get_position().width * fig.get_figwidth() * 72.0
    pt_per_cell = axis_pt / max(1e-9, abs(x_hi - x_lo))
    x_min, x_max = sorted(ax.get_xlim())
    y_min, y_max = sorted(ax.get_ylim())

    for i in range(n):
        x, y = float(scene.positions[i][0]), float(scene.positions[i][1])
        if not (x_min <= x <= x_max and y_min <= y <= y_max):
            continue  # 확대(zoom) 범위 밖의 에이전트는 그리지 않는다
        color = scene.colors[i]
        ax.add_patch(Circle((x, y), radius, facecolor=color, edgecolor="black", linewidth=0.8, zorder=5))
        status = int(scene.statuses[i])
        if status == 1:  # 구동부 고장: 네모 테두리
            ax.add_patch(Rectangle((x - radius, y - radius), 2 * radius, 2 * radius, fill=False, edgecolor="red", linewidth=1.5, zorder=6))
        elif status == 2:  # 완전 고장: 빨간 X
            ax.plot([x - radius, x + radius], [y - radius, y + radius], color="red", lw=1.5, zorder=6)
            ax.plot([x - radius, x + radius], [y + radius, y - radius], color="red", lw=1.5, zorder=6)
        if show_ids:
            label = str(i + 1)
            size = float(np.clip(pt_per_cell * radius * 2 * 0.6 / (0.6 + 0.4 * len(label)), 3.0, 14.0))
            ax.text(x, y, label, ha="center", va="center", fontsize=size, color=_text_color(color), fontweight="bold", zorder=7)

    if n <= 16:
        # 범례: 번호와 전체 ID를 색과 함께 보여 준다(대수가 많으면 번호만 원 안에 적는다).
        handles = [Line2D([0], [0], marker="o", color="w", markerfacecolor=scene.colors[i], markeredgecolor="black", markersize=9,
                          label=f"{i + 1}: {scene.agent_ids[i]}") for i in range(n)]
        ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8, title="Agent")
    ax.set_title(title or f"{n} agents placed (seed {scene.seed}, map {w}x{h})")
    ax.set_xlabel("x (col)")
    ax.set_ylabel("y (row)")
    return fig, ax


# ----------------------------------------------------------------------------------------------------------------------
# 3. 경로 계획법 미리보기
# ----------------------------------------------------------------------------------------------------------------------
def _farthest_reachable(free: np.ndarray, start: tuple) -> tuple:
    """start에서 갈 수 있는 셀 중 가장 먼 셀(너비 우선 탐색)을 돌려준다. 목표를 정하지 않았을 때 기본 목표로 쓴다."""
    from collections import deque

    h, w = free.shape
    dist = np.full((h, w), -1, dtype=np.int32)
    dist[start[1], start[0]] = 0
    queue = deque([start])
    far = start
    while queue:
        x, y = queue.popleft()
        far = (x, y)  # 큐에서 마지막으로 나오는 셀이 가장 먼 셀이다
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and free[ny, nx] and dist[ny, nx] < 0:
                dist[ny, nx] = dist[y, x] + 1
                queue.append((nx, ny))
    return far


def preview_global_planner(name: str, gt_map: np.ndarray, start: Optional[Sequence[int]] = None, goal: Optional[Sequence[int]] = None,
                           tiles: tuple = (1, 1), planner_kwargs: Optional[dict] = None, figsize: Optional[tuple] = None):
    """고른 전역 경로 계획기(name)가 지도 위에서 시작점 -> 목표점 경로를 어떻게 만드는지 그린다. (fig, ax, path)를 돌려준다.

    name           : "astar" "dijkstra" "flow_field" "rrt" "rrt_star" "cbs" 중 하나(print_algorithm_guide() 참고)
    gt_map         : 지도 배열(scene.gt_map). -1이 벽이다.
    start, goal    : (x, y) 셀. 생략하면 start는 첫 자유 셀, goal은 start에서 가장 먼 자유 셀로 잡는다(경로가 가장 길어지는 예).
    planner_kwargs : 계획기 옵션. 예) RRT가 큰 지도에서 실패하면 {"max_iter": 20000}으로 늘린다.

    결과 경로가 없으면(path.success == False) 이유가 함께 출력된다. 이 그림은 계획기를 고르는 데 도움을 주는 미리보기일 뿐이며,
    실제 학습에서 이 계획기가 쓰이는 것은 EXECUTION_MODE="kinematic"일 때다(grid 모드는 A* 고정).
    """
    import planners
    from planners.types import Costmap

    free = gt_map != OCCUPIED
    costmap = Costmap.from_grid(free)  # 벽은 통과 불가(inf), 나머지는 이동 비용 1
    if start is None:
        ys, xs = np.nonzero(free)
        start = (int(xs[0]), int(ys[0]))
    start = (int(start[0]), int(start[1]))
    goal = _farthest_reachable(free, start) if goal is None else (int(goal[0]), int(goal[1]))

    planner = planners.get_global_planner(name, **(planner_kwargs or {}))
    t0 = time.perf_counter()
    path = planner.plan(start, goal, costmap)  # 핵심 호출: plan(시작, 목표, 지도) -> Path
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    h, w = gt_map.shape
    figsize = figsize or (min(14.0, 0.06 * w + 4.0), min(9.0, 0.06 * h + 3.0))
    fig, ax = plt.subplots(figsize=figsize)
    _draw_map(ax, gt_map, None, None, tiles, False, False)
    if len(path) > 0:
        ax.plot(path.points[:, 0], path.points[:, 1], color="#d62728", lw=2.0, zorder=4, label=f"{name} path")
    ax.scatter([start[0]], [start[1]], c="#2ca02c", s=90, marker="o", edgecolors="black", zorder=5, label="start")
    ax.scatter([goal[0]], [goal[1]], c="#1f77b4", s=110, marker="*", edgecolors="black", zorder=5, label="goal")
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8)
    status = "성공" if path.success else f"실패({path.info})"
    status_en = "success" if path.success else f"failed({path.info})"  # image title: English-only (labels convention); status keeps 한글 for the console print below
    ax.set_title(f"{name}: {status_en}, {len(path)} points, length {path.length():.1f}, cost {path.cost:.1f}, {elapsed_ms:.1f} ms")
    fig.tight_layout()
    print(f"[{name}] {status} | 경로 점 {len(path)}개 | 유클리드 길이 {path.length():.1f} | 이동 비용 {path.cost:.1f} | 계산 시간 {elapsed_ms:.1f} ms")
    return fig, ax, path


# ----------------------------------------------------------------------------------------------------------------------
# 4. 제어 기법 미리보기
# ----------------------------------------------------------------------------------------------------------------------
def preview_controller(name: str, target=(1.0, 0.0, 0.5), duration: float = 3.0, dt: float = 0.05, plant_gain: float = 1.0,
                       disturbance=(0.0, 0.0, 0.0), controller_kwargs: Optional[dict] = None, figsize: Optional[tuple] = None):
    """고른 제어기(name)가 '목표 속도'를 얼마나 잘 따라가는지 폐루프 시뮬레이션으로 그린다. (fig, axes, 요약 dict)를 돌려준다.

    로봇을 (vx, vy, 회전속도) 세 축의 속도로 움직이는 물체(플랜트)로 보고, 제어기가 가속도 명령을 내면 플랜트 속도가 바뀌는 과정을 본다.
    name            : "pid" "lqr" "smc" "mrac" "mpc" "wbc" "dob" "drl" "gp" "diffusion" 중 하나
    target          : 목표 속도 (vx, vy, 회전속도). 셀/초, 라디안/초.
    duration, dt    : 시뮬레이션 시간(초)과 한 스텝 길이(초).
    plant_gain      : 실제 구동기 이득. 1.0이면 제어기가 아는 모델(공칭)과 같고, 0.5면 실제 힘이 절반이다(모델 오차).
                      MRAC(적응)나 DOB(외란 관측)의 장점을 보려면 0.5 같은 값을 줘 본다.
    disturbance     : 플랜트에 계속 가해지는 외란 가속도 (ax, ay, alpha). 예) (0.5, -0.3, 0.0)
    controller_kwargs: 제어기 옵션(이득 등). 예) {"kp": 4.0}
    """
    import controllers
    from controllers.plant import PlanarBody, PlantParams
    from planners.types import RobotLimits

    limits = RobotLimits()  # 속도·가속도 한계(기본값). 제어기와 플랜트가 같은 한계를 쓴다.
    # 실제 플랜트: 제어기가 아는 공칭 모델과 다를 수 있다(이득 plant_gain, 외란 disturbance).
    true_plant = PlantParams(gain=(plant_gain,) * 3, damping=(0.3, 0.3, 0.3), disturbance=tuple(float(d) for d in disturbance))
    body = PlanarBody(params=true_plant, limits=limits)
    controller = controllers.get_controller(name, limits=limits, **(controller_kwargs or {}))
    controller.reset()

    target = np.asarray(target, dtype=float)
    steps = int(round(duration / dt))
    t = np.arange(1, steps + 1) * dt
    twist_log = np.zeros((steps, 3))
    u_log = np.zeros((steps, 3))
    t0 = time.perf_counter()
    for k in range(steps):
        u = controller.step(target, body.twist, dt)   # 제어기: (목표 속도, 현재 속도) -> 가속도 명령
        twist_log[k] = body.step(u, dt)               # 플랜트: 명령을 받아 속도를 갱신
        u_log[k] = u
    elapsed_ms = (time.perf_counter() - t0) * 1000.0 / steps

    error = np.linalg.norm(twist_log - target, axis=1)
    # 정착 시간 = 오차가 마지막으로 0.05 이상이었던 스텝의 다음 시각. 오버슈트로 오차가 한 번 0을 지나 다시 커졌다가 줄어드는
    # 응답도 올바르게 잡는다. 끝까지 0.05 이상이면 정착하지 못한 것(None).
    above = np.nonzero(error >= 0.05)[0]
    if len(above) == 0:
        settling = float(t[0])
    elif above[-1] == steps - 1:
        settling = None
    else:
        settling = float(t[above[-1] + 1])
    summary = {"최종 오차": float(error[-1]), "정착 시간(오차<0.05, 초)": settling, "최대 제어 입력": float(np.abs(u_log).max()),
               "스텝당 계산 시간(ms)": round(elapsed_ms, 3)}

    fig, axes = plt.subplots(1, 3, figsize=figsize or (14.0, 3.6))
    for a, label, color in zip(range(3), ("vx", "vy", "yaw_rate"), ("#d62728", "#2ca02c", "#1f77b4")):
        axes[0].plot(t, twist_log[:, a], color=color, label=f"{label} response")
        axes[0].axhline(target[a], color=color, ls="--", lw=0.8)
        axes[1].plot(t, u_log[:, a], color=color, label=label)
    axes[2].plot(t, error, color="black")
    axes[2].axhline(0.05, color="gray", ls=":", lw=0.8)
    axes[0].set_title(f"{name}: target (dashed) vs response")
    axes[1].set_title("Control input (acceleration command)")
    axes[2].set_title("Error norm vs target velocity")
    for a in axes:
        a.set_xlabel("Time (s)")
        a.grid(alpha=0.3)
    axes[0].legend(fontsize=7)
    axes[1].legend(fontsize=7)
    fig.tight_layout()
    settle_text = "없음" if settling is None else f"{settling:.2f}초"
    print(f"[{name}] 최종 오차 {summary['최종 오차']:.4f} | 정착 시간 {settle_text} | 최대 제어 입력 {summary['최대 제어 입력']:.2f} | "
          f"스텝당 {summary['스텝당 계산 시간(ms)']} ms (플랜트 이득 {plant_gain}, 외란 {tuple(disturbance)})")
    return fig, axes, summary


def main() -> None:
    """직접 실행했을 때의 예제: 5x5 지도를 그려 PNG로 저장한다(노트북 없이 동작 확인용)."""
    import matplotlib

    matplotlib.use("Agg")
    scene = load_map((5, 5))
    for key, value in scene.summary.items():
        print(f"{key}: {value}")
    fig, _ = plot_map(scene)
    out = _ROOT / "runs" / "active_exploration" / "viz_scene_example.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=100)
    print("saved", out)


if __name__ == "__main__":
    main()
