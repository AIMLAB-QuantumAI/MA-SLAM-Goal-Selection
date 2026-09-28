"""
config.py — 협동 다중로봇 프론티어 탐사 MARL 의 공유 상수/규약.
MARL_DESIGN.md (특히 §0a 결정 로그, lidar 상수, reward 밸런스) 와 1:1 대응.

좌표/그리드 규약 (모든 모듈이 따른다):
  - 텐서 레이아웃: per-env 그리드는 (E, H, W).  H=row=y(+위), W=col=x(+오른쪽).
  - 그리드 셀 크기 = CELL [m].  맵은 native 해상도에서 CELL 로 resample.
  - world→grid:  col = (x - origin_x)/CELL,  row = (y - origin_y)/CELL  (정수 floor)
                 (row 0 = world y=origin_y, 즉 '아래에서 위로'.  ROS occupancy 와 동일 의미;
                  PGM 의 위→아래 저장과 다르므로 로드 시 한 번 flip 한다 — gridworld.load 참조)
  - belief(=known) 그리드 상태값:  UNK=0, FREE=1, OCC=2   (int8)
  - ground-truth occupancy:  free_mask bool (True=free, False=wall)

로봇 타입 규약: type 0 = LoCoBot(×3), type 1 = Stretch(×1).  총 4대(R=4).
"""
import math
import os

# ---- 경로: 패키지 위치 기준(상대) — 컨테이너 마운트 경로 어디든 동작 ----
# 이 파일: <BASE>/marl_explore/config.py  →  맵·runs·cache 는 <BASE>/ 아래.
# (/mnt2026/issac_marl 든 /workspace/rrt_marl 든 상관없이 같은 트리면 OK)
_BASE = os.environ.get("MARL_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- 그리드/해상도 ----
CELL = 0.10                 # 학습 sim 그리드 셀 [m] (eval map 0.05 → 2배 다운샘플)
FREE_DOWNSAMPLE_THRESH = 0.75  # 다운샘플 시 free 판정: 셀의 ≥75%가 free 여야 free (벽 보존/leak 방지)
PLAN_CELL = 0.20            # distance-field planner 셀 [m]. 0.3 은 빨랐지만 좁은통로/inflation 뭉개져
                            # 천장 0.98→0.85 로 떨어뜨려 0.2 로 복귀(검증된 값). 속도는 다른 곳에서 확보.
GLOBAL_OBS_HW = 128         # 정책 global CNN 입력 한 변(px)
GLOBAL_OBS_CELL = 0.50      # global obs 셀 [m] (north-up pooled view)
LOCAL_OBS_HW = 64           # 로봇 중심 local costmap 패치 한 변(px)
LOCAL_OBS_CELL = 0.10       # local 패치 셀 [m]

# belief 상태값
UNK, FREE, OCC = 0, 1, 2

# ---- 로봇 ----
R = 4                       # 로봇 수
N_LOCOBOT = 3
N_STRETCH = 1
TYPE_LOCOBOT, TYPE_STRETCH = 0, 1
ROBOT_TYPE = [TYPE_LOCOBOT, TYPE_LOCOBOT, TYPE_LOCOBOT, TYPE_STRETCH]  # 길이 R
ROBOT_RADIUS = 0.18         # (구) 단일 반경 — 충돌 fallback. 아래 COSTMAP 의 per-type 사용 권장.

# 실제 noetic move_base costmap 파라미터 (ground truth) — D2: planner cost grid 를 배포 스택과 일치시킴.
#   LoCoBot: ros_multi_locobot/params/{global,local}_costmap_params_locobot_*.yaml
#            footprint 0.30×0.26 직사각(inscribed≈0.13, circumscribed≈0.198), global inflation 0.09 / scaling 16
#   Stretch: stretch_navigation + includes/move_base_stretch.launch (팀이 0.22→0.40→0.50 으로 키움 — 넓은 Stretch 가
#            ~0.7m 통로에서 자꾸 끼어서). footprint 폴리곤(inscribed≈0.175, circumscribed≈0.28), inflation 0.50 / scaling 2.58
# 핵심 비대칭: Stretch 는 넓고(inscribed↑) inflation 이 LoCoBot 의 ~5.5× → 좁은 통로를 강하게 회피, 복도 중앙 선호.
COSTMAP = {
    TYPE_LOCOBOT: dict(inscribed=0.13,  inflation=0.09, cost_scaling=16.0, radius=0.198),
    TYPE_STRETCH: dict(inscribed=0.175, inflation=0.50, cost_scaling=2.58, radius=0.28),
}
INFL_WEIGHT = 4.0           # graded inflation 의 통행비용 가중(벽 근처 회피 강도; navfn cost gradient 모사)

# ---- Lidar (live /scan 측정, 타입별) ----
# LoCoBot rplidar: 16m, 360°, ~400 beams ; Stretch: 12m, ~287°, downsample
LIDAR = {
    TYPE_LOCOBOT: dict(range=16.0, fov=2 * math.pi,        n_beams=360,
                       angle_min=-math.pi,  angle_max=math.pi),
    TYPE_STRETCH: dict(range=12.0, fov=5.9,                n_beams=288,
                       angle_min=-0.9,      angle_max=5.0),
}
# reward 정규화 (타입별; 좁은 FOV Stretch 공정화) — MARL_DESIGN A_norm/L_norm
A_NORM = {t: math.pi * LIDAR[t]["range"] ** 2 for t in LIDAR}   # π R²  [m²]
L_NORM = {t: LIDAR[t]["range"] for t in LIDAR}                  # R     [m]

# ---- 프론티어 / 액션 (option 나: conv-stencil + CC) ----
K = 32                      # centroid 액션 슬롯 수 (IDLE 제외; 마지막 슬롯 K=IDLE)
N_ACTIONS = K + 1           # 0..K-1 = centroid, K = IDLE
# B1 (12-d cand feature) / B2 (scan) / B3 (frontier-ban) 상수
CLAIM_RADIUS = 2.0          # B1: 다른 로봇 목표가 이 거리[m] 내면 centroid 가 'claimed'
OPENNESS_RADIUS = 0.6       # B1: openness(주변 free 비율) 측정 반경[m]
SCAN_SECTORS = 16           # B2: lidar range 를 정책 obs 용으로 묶는 섹터 수
NBAN = 8                    # B3: env 당 frontier-ban 슬롯
BAN_RADIUS = 1.0            # B3: ban 지점 이 반경[m] 내 centroid 무효
BAN_TTL = 4                 # B3: ban 유지 옵션 수
MIN_FRONTIER_CLUSTER = 3    # 이 셀 수 미만 군집은 노이즈로 폐기
MAX_GOAL_COST = 18.0        # geodesic cost ≤ 18m 만 유효 (assigner 기본값)
GOAL_REACHED_DIST = 0.8     # goal 도달 판정 [m]
HYSTERESIS_RADIUS = 3.0     # committed goal 매칭 반경 [m]

# ---- semi-MDP 옵션 ----
DT = 0.2                    # 옵션 내부 follower 적분 step [s]
# LoCoBot: 실측 최고속도(iRobot Create3, 0.460 m/s) 그대로 채택 — 기존 0.30은 정책 안전마진이었으나
# 2026-09-29 결정으로 제거. docs/equipment/LoCoBot/SPEC_MOBILE_BASE_CREATE3.md §1(2차 출처).
V_MAX = {TYPE_LOCOBOT: 0.460, TYPE_STRETCH: 0.25}   # 선속도 상한 [m/s]
_LOCOBOT_TRACK_WIDTH_M = 0.233   # 차동구동 좌우 바퀴 간격 [m] — Interbotix 공식 URDF,
                                 # docs/equipment/LoCoBot/SPEC_MASS_SIMULATION.md §8
# LoCoBot 각속도 상한: iRobot이 Create3 스핀 스펙을 공개하지 않아(§ 위 문서 §3) 실측치가 없다.
# 차동구동 기하학 역산값(ω_max = 2·v_max / track_width, 양쪽 바퀴가 서로 반대로 v_max 회전할 때의
# 제자리 회전각속도) — 계산 추정치이며 제조사 스펙이 아니다. 2026-09-29 결정.
W_MAX = {TYPE_LOCOBOT: 2 * V_MAX[TYPE_LOCOBOT] / _LOCOBOT_TRACK_WIDTH_M, TYPE_STRETCH: 0.8}   # 각속도 상한 [rad/s]
OPTION_TIMEOUT_S = 30.0     # 한 옵션 최대 주행 시간 [s]
STUCK_PROGRESS_EPS = 0.10   # 이 거리[m] 미만 전진이 STUCK_WINDOW 동안이면 stuck
STUCK_WINDOW_S = 4.0

# ---- 보상 (MARL_DESIGN: 밸런스 w_area/A_norm ≥ 3·w_dist/L_norm) ----
# team Δarea 정규화 = 단일센서 1옵션 reveal cap π·R² (MARL_DESIGN §5.2; 평균 아님 — 평균은 신호를 죽임).
# 우세 센서(LoCoBot 16m) 기준; env 에서 delta 를 이 값으로 cap → area 항 ≤ W_AREA/option.
A_NORM_TEAM = math.pi * max(LIDAR[t]["range"] for t in LIDAR) ** 2   # = π·16² ≈ 804 m²
W_AREA = 24.0               # team Δ-area 가중 (정규화 후). 아래 §5.2 부등식 만족하도록 선택.
W_INVALID = 0.5             # 무효/도달불가 centroid 선택 페널티 (team-share 보다 크게 → invalid-spam 무이득)
W_INDIV = 0.5               # per-agent 기여 보상(선택 centroid info_gain). team 공유로 약한 credit 보강 → commit 유도
W_DIST = 0.10               # 자기 옵션 주행거리 페널티 (정규화 후)
W_COLLISION = 0.5           # 충돌 페널티(옵션당)
W_IDLE_COST = 0.01          # IDLE living-cost (항상)
# ---- 시간/참여 보상 (4번째 로봇 idle 방지: '탐색 시간 + 이동거리' 를 reward 에 반영; user 요청 2026-06-13) ----
# 진단: difference reward 하에서 빠른 LoCoBot 3대가 맵을 먼저 덮어 Stretch 배타기여≈0 → 거리페널티 탓에 IDLE 이 이득.
# 처방: (1) reachable frontier 가 있는데 IDLE 하면 거리페널티보다 큰 페널티 → 탐색이 idle 보다 즉시 이득(4번째 로봇 활성).
#       (2) team 라운드 시간 페널티(공유) → 노는 로봇 없이 병렬로 '빨리' 끝낼수록 이득(탐색 시간 최소화 = 총 라운드↓).
W_IDLE_WASTE = 0.15         # reachable frontier 존재 시 IDLE 추가 페널티 (> W_DIST·typical_dist/L_NORM ≈ 0.08 → 탐색 우선)
W_TIME = 0.4                # team 라운드-시간 페널티 가중(공유): −W_TIME·round_time/T_NORM. 누적 = −W_TIME·총탐색시간/T_NORM
T_NORM = 60.0               # 시간 정규화[s] (≈ MAX_GOAL_COST/v̄). round_time/T_NORM ∈ ~[0.02, 1]
# ---- 경로추종 follower (v2: teleport 대신 실제 경로 주행 → transit 충돌/복도 잼 학습; user 요청 2026-06-14) ----
# 진단: teleport-to-goal 은 주행 중 로봇이 좁은 복도에서 서로 막히는 걸 모델 못 해 배포 시 잼.
# 처방: 선택 goal 까지 경로를 따라 sub-step 주행하며, 매 step 원-겹침 충돌 검사 → 충돌 로봇은 그 자리 정지(freeze).
#   → 정책이 '같은 복도 동시 진입'을 피하도록 학습. (local planner DWA 자체는 아님; circle-collision 근사.)
# ---- goal 분산 보상 (user 2026-06-14: 스폰 뭉침→충돌·전복 방지. 멀리 떨어진 goal 선택 시 보너스) ----
# 각 주행 로봇이 '가장 가까운 다른 로봇 goal'까지 거리에 비례한 보너스 → 정책이 서로 멀리 흩어지게 학습.
# difference reward(배타 면적)는 면적만 보지 goal 간 물리적 거리를 직접 안 봐서 — 좁은 스폰에서 뭉칠 수 있음.
W_DISP = 0.8                # goal 분산 보너스 가중 (면적항보다 작게 — 분산 유도하되 좋은 frontier 탐색 안 막게)
DISP_NORM = 6.0            # 분산 정규화[m]: 다른 로봇 goal 과 이 거리 이상이면 최대 보너스
# committed-goal 통신 입력(2026-06-14): 각 후보 frontier 마다 '가장 가까운 다른 로봇의 (직전)
# committed goal 까지 거리'를 연속 feature(FC 13번째)로 줌 → 정책이 남이 노리는 곳을 보고 멀리
# 떨어진 곳을 고르도록 학습(분산을 보상뿐 아니라 입력으로). 이 거리[m] 이상이면 1(=멀다/자유).
COMMIT_NORM = 6.0          # committed-goal 거리 정규화[m]
# 공통중심(centroid) 이탈 보너스(2026-06-15 사용자 요청): pairwise(W_DISP)는 '가장 가까운 이웃'만 봐서
# 무리가 한쪽에 다 몰려도(서로만 안 붙으면) OK 로 본다. 이 항은 전 로봇 goal 의 공통중심에서 멀수록
# 보너스 → '다 같이 한곳 뭉침'을 직접 억제하고 방치된 방향을 채우게 유도(부채살 확산).
# coverage 와 충돌할 수 있으니(빈 구석으로 도망) 작게. 0 으로 두면 완전히 끔.
W_CENTER = 0.0             # 공통중심 이탈 보너스 가중 (0=끄기). 2026-06-15 평가결과 이득 없고 후반 과분산
                           #   유발(center 6000: 로봇 2대 46/64% idle, cov 0.94) → 끔. 분산은 이미 autoregressive
                           #   +d_other_cg+W_DISP 로 해결됨(same-goal 0.18, dist 10m). 재실험시 0.2 정도로.
CENTER_NORM = 6.0          # centroid 거리 정규화[m]: 중심에서 이 거리 이상이면 최대 보너스
FOLLOW_PATHS = True         # True=경로추종(잼 모델링), False=teleport(빠름·구버전, A/B 용)
N_FOLLOW_SUBSTEPS = 30      # 옵션당 follower sub-step 수 (많을수록 정밀·느림)
# 로봇 충돌원 반경 = circumscribed (COSTMAP[type]['radius']). 두 중심거리 < r_i+r_j → 충돌/막힘.
COLLIDE_MARGIN = 0.05       # 충돌 반경에 더하는 여유[m] (복도에서 못 비껴가는 정도 강화)
COVER_THRESH = 0.95         # reachable 의 이 비율 도달 시 success 종료
MAX_OPTIONS_PER_AGENT = 60  # truncation
MAX_SIM_SECONDS = 600.0     # truncation

# 밸런스 자기검증 (import 시 assert): r_area=W_AREA·(Δarea/A_NORM_TEAM), r_dist=W_DIST·(dist/L_NORM[t]).
# 정규화 상수를 반드시 포함한 '진짜' 부등식을 검사한다 (이전엔 bare-weight 라 vacuous 였음).
# 최악(좁은 FOV Stretch L_NORM=12)에서도 면적항이 거리항을 ≥3× 지배: W_AREA/A_NORM_TEAM ≥ 3·W_DIST/min(L_NORM).
_lhs = W_AREA / A_NORM_TEAM
_rhs = 3.0 * W_DIST / min(L_NORM.values())
assert _lhs >= _rhs - 1e-9, (
    f"reward balance violated (MARL_DESIGN §5.2): W_AREA/A_NORM_TEAM={_lhs:.5f} "
    f"< 3·W_DIST/min(L_NORM)={_rhs:.5f}. area 항이 거리 항에 지배당함 → 정책이 정지 학습.")

# ---- eval / 맵 ----
EVAL_MAP_PGM = os.path.join(_BASE, "map_pohang_open.pgm")
EVAL_MAP_YAML = os.path.join(_BASE, "map_pohang_open.yaml")
CACHE_DIR = os.path.join(_BASE, ".cache")          # reachable BFS 캐시
RUNS_DIR = os.path.join(_BASE, "runs")             # skrl 학습 로그/체크포인트
# 우측 복도 스폰 (world m) — door_map.png blue
SPAWNS_WORLD = [(8.0, 0.0), (8.0, 2.7), (8.0, -2.5), (8.0, -5.0)]
