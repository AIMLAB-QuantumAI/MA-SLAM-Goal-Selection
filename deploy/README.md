# MARL 다중로봇 탐사 — 배포 매뉴얼

학습된 **MARL(Multi-Agent Reinforcement Learning) 정책**으로 로봇 4대(LoCoBot×3 + Stretch×1)가
Gazebo 환경을 협동 탐사하도록 배포하는 패키지입니다. 기존 휴리스틱 배정기(assigner.py) 대신,
학습된 정책 노드(**marl_assigner**)가 각 로봇에게 다음 목표(frontier)를 배정합니다.

> 이 매뉴얼은 **MARL 실행**만 다룹니다. 순수 RRT 탐사(휴리스틱 assigner) 사용법은 별도 정제 후
> 배포 예정이라 여기서 제외했습니다. 단, MARL 은 RRT 의 *프론티어 검출 파이프라인* 위에서 동작하므로
> 해당 패키지(`multi-robot-rrt-exploration-noetic`)는 함께 설치됩니다.

전체 흐름: **이미지 빌드 → 컨테이너 실행 → 패키지 설치(이미지에 포함) → catkin_ws 구성/빌드 → 가중치 load → MARL 실행**

---

## 목차
1. [MARL 알고리즘 설명](#1-marl-알고리즘-설명)
2. [패키지 구성](#2-패키지-구성)
3. [사전 준비(베이스 이미지)](#3-사전-준비베이스-이미지)
4. [설치 및 실행 단계](#4-설치-및-실행-단계)
5. [실행 옵션 상세](#5-실행-옵션-상세)
6. [문제 해결](#6-문제-해결)

---

## 1. MARL 알고리즘 설명

### 1.1 무엇을 푸는가
여러 로봇이 미지의 실내를 **빠르고 겹치지 않게** 함께 탐사하는 문제입니다. 매 결정 주기마다
각 로봇은 "지금 어느 미탐색 경계(frontier)로 갈지"를 골라야 합니다. 휴리스틱(가까운 곳/정보량 큰 곳)
대신, **강화학습으로 배정 정책 자체를 학습**해 로봇 간 분담·분산·Stretch 활용까지 정책이 알아서
조율하게 만든 것이 핵심입니다.

### 1.2 MAPPO / CTDE (학습 구조)
- **MAPPO** (Multi-Agent PPO): PPO(근접 정책 최적화)를 다중 에이전트로 확장한 알고리즘.
- **CTDE** (Centralized Training, Decentralized Execution):
  - **학습 시**에는 *중앙집중 critic* 이 전체 상태(모든 로봇 + 전역 지도)를 보고 가치 V(s)를 추정 →
    크레딧 할당이 안정적.
  - **배포(실행) 시**에는 *각 로봇의 actor* 만 사용. actor 는 자기 관측만 보고 독립적으로 결정하므로
    중앙 서버 없이 분산 실행 가능. **배포에는 critic 이 전혀 필요 없습니다**(actor 가중치만 load).
- **타입별 파라미터 공유(grouped sharing)**: 동종 LoCoBot 3대는 actor 신경망 **1개를 공유**하고,
  Stretch 는 **별도 actor** 를 씁니다. 그래서 체크포인트에는 사실상 정책망이 2개(locobot/stretch) 들어 있고,
  배포 시 `load_type_nets` 가 `locobot_0`/`stretch_0` 의 가중치를 꺼내 타입별로 로드합니다.

### 1.3 입력 (Observation) — 정책망이 보는 것 [상세]
> **알고리즘 개발자용 핵심 명세.** 새 정책을 짜거나 관측을 바꿀 때 이 레이아웃을 그대로 따르면
> `marl_assigner.build_obs` (배포)와 `env.get_obs` (학습)가 호환됩니다.

각 로봇의 정책 입력은 아래 5구획을 이어붙인 **flat 벡터(총 470-d)** 입니다. 상수:
`K=32`(후보 슬롯), `FC=13`(후보당 특징수), `SG=3`(scalars), `SCAN=16`, `RTYPE=2`.
→ `dim = K·FC + SG + SCAN + RTYPE + (K+1) = 416 + 3 + 16 + 2 + 33 = 470`

| 구획 | 크기 | 내용 |
|---|---|---|
| **candidates** | K·FC = 416 | 후보 frontier K개 × 13특징 (아래 표) |
| **scalars** | 3 | `[frac_time, nvalid/K, min_cost_n]` (배포에서 frac_time=0) |
| **scan** | 16 | 라이다를 16섹터로 묶은 정규화 거리(주변 점유 요약) |
| **type** | 2 | 로봇 타입 one-hot `[locobot, stretch]` |
| **mask** | K+1 = 33 | 후보별 선택가능(1/0) + IDLE 슬롯. 무효 후보는 logit −∞ 마스킹 |

**후보 1개의 13개 특징(`FC=13`)** — 모두 정규화되어 대략 `[-1,1]` 또는 `[0,1]`:

| # | 이름 | 정의 | 정규화/범위 |
|---|---|---|---|
| 0,1 | `Δx, Δy` | 후보 − 로봇 상대위치(로봇 프레임 아님, world) | `/16m`, ~[-1,1] |
| 2 | `cost_n` | 로봇→후보 geodesic 경로비용(costmap distance_field) | `min(cost,18)/18`, [0,1] |
| 3 | `info_gain` | 후보 주변 `info_radius`(1m) 내 미탐색 셀 수 | 정규화, [0,1] |
| 4 | `reachable` | 도달 가능 여부 (`cost < MAX_GOAL_COST=18m`) | {0,1} |
| 5 | `valid` | 실제 후보인지(패딩 슬롯=0) | {0,1} |
| 6 | `claimed_other` | 다른 로봇 목표가 `claim_radius`(2m) 내에 있나 | {0,1} |
| 7 | `is_my` | 내 직전 목표 근처인가(히스테리시스, 목표 흔들림 방지) | {0,1} |
| 8 | `disp` | 가장 가까운 다른 로봇 **현재위치**까지 거리 | `/16m`, [0,1] |
| 9,10 | `cos,sin(ang)` | 로봇 헤딩 기준 후보 방위 | [-1,1] |
| 11 | `openness` | 후보 주변 `openness_radius`(0.6m) 내 free 비율 | [0,1] |
| 12 | `d_other_cg` | 가장 가까운 **다른 로봇의 현재 goal** 까지 거리 | `/COMMIT_NORM=6m`, [0,1] |

> **#12 `d_other_cg` 가 분산 학습의 핵심 입력**입니다. "남이 *지금 노리는 목표*"를 정책이 직접 보고
> 멀리 떨어진 곳을 고릅니다. autoregressive(§1.7)와 결합해, 같은 결정주기 안에서도 먼저 정한 로봇의
> 목표가 즉시 이 값에 반영됩니다. (#6 `claimed_other` 는 이진/근접, #12 는 연속/거리 — 보완 관계)

### 1.4 정책/크리틱 신경망 구조 [상세]
**Actor — `CandidatePolicyNet`** (각 로봇이 실행, 배포에서 사용):
```
context = MLP([scalars(3)+scan(16)+type(2)]=21 → 128 → 128, ELU)      # 로봇 전역 맥락
for each candidate k:                                                  # K=32개 병렬
    score_k = MLP([cand_feat_k(13) + context(128)]=141 → 128 → 1)      # 후보 점수
idle_logit = MLP([context(128)] → 64 → 1)                              # 대기 점수
logits(K+1=33) = [score_0..score_{K-1} | idle_logit]
logits[mask==0] = −∞                                                   # 무효 후보 차단
action ~ Categorical(logits)        # 학습=샘플링,  배포=argmax(결정론)
```
- hidden=128. **타입별 가중치 분리(grouped)**: LoCoBot용 1개 + Stretch용 1개. 체크포인트엔 둘이 들어있고,
  배포는 `locobot_0`/`stretch_0` 가중치를 꺼내 타입별 actor 로 로드.
- 후보 슬롯 K개에 **같은 scorer 를 공유**(permutation-equivariant) → 후보 수/순서에 강건.

**Critic — `CentralizedCriticNet`** (학습 전용, CTDE. **배포에 불필요**):
```
gmap(5ch×16×16) → Conv(5→16,s2) → Conv(16→32,s2) → flatten           # 전역 지도 CNN
V(s) = MLP([cnn_out + joint_robot(R·4=16) + centroid요약(K·6=192)] → 128 → 128 → 1)
state dim = 5·16·16 + 16 + 192 = 1488
```
- critic 은 *전체 상태*(전역 지도 + 모든 로봇 + 후보 요약)를 보고 V(s)를 추정 → MAPPO advantage 계산에 사용.
  학습이 끝나면 버려지고, 배포는 actor 가중치만 load 합니다.

### 1.5 출력 (Action) — 정책망이 내는 것 [상세]
- 출력은 **이산 행동 `a ∈ {0,1,…,K}`** (총 `N_ACTIONS = K+1 = 33`):
  - `a = 0..K-1` → 후보 frontier `a` 선택 → 그 후보의 *도달가능 snapped 셀* 을 world goal 로 디코드 → move_base 전송.
  - `a = K (=32)` → **IDLE**(이번 주기 목표 없음, 현 위치 유지).
- 무효/도달불가 후보는 mask 로 −∞ → 절대 안 뽑힘. 배포는 `argmax`(결정론), 학습은 `Categorical` 샘플링.
- 디코드된 goal 은 `committed_goal[i]`(학습) / `_cur_goals[i]`(배포)에 즉시 기록 → 다음 로봇의 `d_other_cg` 입력이 됨.

### 1.6 보상 (Reward) — 학습 목표 [상세]
> 보상은 **학습 전용**이며 배포 동작에는 영향 없습니다. 단, 새 정책을 학습하려는 개발자를 위해 전 항목을 명시합니다.
> 로봇 `i` 가 결정주기마다 받는 per-agent 보상 `r_i` = (아래 항들의 합).

| 항 | 수식 | 기본 가중치 | 의미 |
|---|---|---|---|
| 배타 탐사면적 | `+ W_AREA · D_i / A_NORM_TEAM` | `W_AREA=24`, `A_NORM_TEAM≈804 m²` | **그 로봇만** 새로 밝힌 reachable 면적 `D_i`(겹친 셀은 0) → 분담/협동 유도 |
| 이동거리 | `− W_DIST · dist_i / L_NORM[type]` | `W_DIST=0.10`, `L_NORM`=16(loco)/12(str) | 멀리 가면 페널티 |
| 충돌 | `− W_COLLISION · collided_i` | `W_COLLISION=0.5` | 주행 중 다른 로봇과 근접/잼 |
| IDLE 비용 | `− W_IDLE_COST` (항상) | `W_IDLE_COST=0.01` | 노는 것 자체 소폭 페널티 |
| IDLE 낭비 | `− W_IDLE_WASTE · (idle & frontier존재)_i` | `W_IDLE_WASTE=0.15` | 갈 곳 있는데 IDLE → 강한 페널티 |
| 무효선택 | `− W_INVALID · invalid_i` | `W_INVALID=0.5` | 도달불가/무효 후보 선택 |
| 탐사시간 | `− W_TIME · round_time / T_NORM` (팀 공유) | `W_TIME=0.4`, `T_NORM=60s` | 빨리 끝낼수록 이득 |
| 분산(pairwise) | `+ W_DISP · clamp(sep_i/DISP_NORM, 1)` (주행시) | `W_DISP=0.8`, `DISP_NORM=6m` | 최근접 다른 로봇 goal 과 멀수록 + |
| 분산(centroid) | `+ W_CENTER · clamp(d_center_i/CENTER_NORM, 1)` | `W_CENTER=0`(off), `CENTER_NORM=6m` | 공통중심서 멀수록 + (기본 off) |

- **difference reward**(배타 면적)가 협동의 핵심: 두 로봇이 같은 곳을 밝히면 그 셀은 누구에게도 안 주어 → 자연히 분담.
- 보상 밸런스 불변식(config import 시 assert): `W_AREA/A_NORM_TEAM ≥ 3·W_DIST/min(L_NORM)` →
  면적 항이 거리 항을 항상 ≥3× 지배 → 정책이 "가만히 있기" 로 수렴하지 않음.
- 분산을 더/덜 주고 싶으면 `W_DISP`(pairwise) / `W_CENTER`(centroid)를 조정 후 **재학습**. (배포 파라미터로는 못 바꿈)

### 1.7 Autoregressive freeze-sequential (이 배포의 정책 특성)
한 결정 주기 안에서 4대가 **동시에** 결정하면, 서로 "방금 무엇을 골랐는지" 모른 채 같은 곳으로 몰릴 수 있습니다.
이를 막기 위해 **순차(freeze-sequential)** 로 학습/실행합니다:

```
로봇0 결정 → 0 고정 → 로봇1이 (0의 goal을 d_other_cg로 보고) 결정 → 1 고정 → 로봇2 결정 → … → 로봇3 결정
```

각 로봇은 *먼저 정해진 로봇들의 이번-주기 목표*를 입력으로 보고 결정 → 같은 주기 내 목표 충돌/몰림을 정책이
직접 회피합니다. 배포(`marl_assigner`)도 동일하게, 로봇을 순서대로 결정하며 각자의 선택을 `_cur_goals` 에
즉시 반영해 다음 로봇이 보도록 합니다(학습-배포 parity).

### 1.8 배포 시 추론 흐름 (marl_assigner 1주기)
```
프론티어 검출(global_rrt_detector + filter) → /filtered_points
  → 로봇 순서대로:  build_obs(i)  [470-d, _cur_goals 반영]
                  → actor[type](obs) → argmax → 목표 goal
                  → _cur_goals[i] 갱신(다음 로봇이 봄)
  → move_base 로 각 로봇에 goal 전송(SENT)  [DRY_RUN 이면 로그만]
```
- **costmap distance_field** 로 후보 cost/도달성을 계산(학습과 동일). navfn 은 fallback.
- 추론은 **CPU**(torch 2.4.1+cpu)면 충분합니다(GPU 불필요).

### 1.9 새 MARL 정책을 작성하려면 — 파일 맵 (env / state / reward / obs 출처)
`marl/marl_explore/` 가 **정책·환경·보상의 단일 소스**입니다. 학습 저장소(`/mnt2026/issac_marl`)와 배포 노드(`marl_assigner`)가 **같은 `marl_explore` 코드를 공유**하므로, 아래 파일만 일관되게 바꾸면 새 MARL 로 교체됩니다.

| 무엇 | 정의 파일 | 함수 / 위치 |
|---|---|---|
| **env** (시뮬 환경) | `marl_explore/env.py` | `reset()` / `step(actions)`. 학습 래퍼 = `env_skrl.py`(`ExploreMARLEnvSKRL`) |
| **obs** (정책 입력 470-d) | 학습 `env.py:get_obs()` · 배포 `marl_assigner.py:build_obs()` | 둘이 **동일 레이아웃**(§1.3)이어야 parity |
| **state** (critic 중앙상태) | `env.py:_global_map()` + `step()` 조립 | 전역지도 CNN 입력(학습 전용) |
| **reward** | `env.py:step()` (per-agent) | 가중치 상수는 `config.py`(W_AREA 등, §1.6) |
| **정책/크리틱 신경망** | `models.py` | `CandidatePolicyNet`(actor) / `CentralizedCriticNet`(critic) |
| **상수/차원** (K=32, FC=13, 470-d, 로봇타입) | `config.py` | obs 차원·액션수·보상가중치·로봇구성 |
| **학습 진입점** | `train_autoregressive.py`(freeze-seq, 현재) · `train_mappo.py` | 평가 `eval_autoregressive.py` |
| 보조 | `planner.py`(distance_field cost) · `frontier.py`(frontier 검출) · `sensing.py`(라이다) · `gridworld.py`(격자) · `connected.py` | |

**다른 MARL 로 교체할 때 바꾸는 파일 순서:**
1. **신경망 구조** → `models.py` (actor/critic 정의 교체).
2. **obs/state/reward 설계** → `env.py`(계산) + `config.py`(차원·가중치). obs 차원을 바꾸면 `config.py`의 `K`/`FC`/470-d 와 `models.py` 입력차원을 **함께** 수정.
3. **배포 parity** → `marl_assigner.py:build_obs()` 를 새 obs 와 **동일하게** 수정(안 하면 학습-배포 입력 불일치로 정책 오동작).
4. **재학습** → `train_autoregressive.py`(또는 새 trainer)로 학습 → 새 `agent_*.pt`. 가중치는 새 `models.py`/`config.py` 와 짝이 맞아야 로드됨.
5. 배포 실행 시 `MARL_PKG`(=marl_explore 위치)·`CKPT`(가중치)를 새 것으로(§5.1).

> 핵심: **학습과 배포가 같은 `marl_explore` 를 공유**합니다. env/obs/reward 를 `env.py`+`config.py` 한 곳에서 바꾸고, 배포의 `build_obs` 만 맞추면 됩니다.

### 1.10 정책 입력으로 쓸 수 있는 ROS 토픽 (현재 사용 + 미사용 가용)
현재 `marl_assigner` 가 obs/cost 에 **실제 쓰는** 토픽은 ✅, 나머지는 시뮬레이터가 **이미 발행하지만 현재 정책이 안 쓰는** 토픽으로 새 MARL 의 추가 입력 후보입니다. (`<R>` = 로봇명: `locobot_0/1/2`, `stretch_0`)

| 토픽 | 타입 | 현재 | 내용 / 새 MARL 활용 |
|---|---|:--:|---|
| `/map` | nav_msgs/OccupancyGrid | ✅ | 병합 전역 점유격자 → info_gain·openness. 전역 CNN state 입력으로 확장 가능 |
| `/filtered_points` | rrt_exploration/PointArray | ✅ | 필터된 frontier 후보(검출 파이프라인 출력) → 액션 후보 K개 |
| `/<R>/scan` | sensor_msgs/LaserScan | ✅ | 2D 라이다 → 16섹터 scan obs |
| `/<R>/move_base_node/global_costmap/costmap` | nav_msgs/OccupancyGrid | ✅ | 로봇별 전역 costmap → distance_field geodesic cost·도달성 |
| TF `map→<R>/base_footprint` | tf2 | ✅ | 로봇 위치/헤딩 |
| `/<R>/odom` | nav_msgs/Odometry | — | 위치 + **속도(twist)**. 현재 선/각속도를 정책에 제공(동역학 인지) |
| `/<R>/camera/color/image_raw` | sensor_msgs/Image | — | RGB 카메라(LoCoBot·Stretch RealSense). 시각 특징/의미 분류 입력 |
| `/<R>/camera/aligned_depth_to_color/image_raw` | sensor_msgs/Image | — | 정합 깊이영상 → 근접 장애물/3D 구조 |
| `/<R>/camera/color/camera_info` | sensor_msgs/CameraInfo | — | 카메라 내부파라미터(투영 계산) |
| `/<R>/camera/depth/color/points` | sensor_msgs/PointCloud2 | — | RGB-D 포인트클라우드(rtabmap `use_rgbd` 시) → 3D 점유 |
| `/<R>/rtabmap/cloud_map` | sensor_msgs/PointCloud2 | — | 누적 3D 맵(높이/구조 인지) |
| `/<R>/rtabmap/mapData` | rtabmap_msgs/MapData | — | SLAM 그래프 노드 + 센서데이터 |
| `/<R>/rtabmap/mapGraph` | rtabmap_msgs/MapGraph | — | 포즈 그래프(루프클로저 구조) |
| `/<R>/rtabmap/mapPath` | nav_msgs/Path | — | SLAM 주행 궤적(방문 이력) |
| `/<R>/map` | nav_msgs/OccupancyGrid | (간접) | 로봇별 로컬 2D 맵(병합 전) — 로봇 개별 관측으로 |
| `/<R>/move_base_node/local_costmap/costmap` | nav_msgs/OccupancyGrid | — | 로컬 costmap → 근접 회피 입력 |
| `/<R>/move_base/feedback` · `/status` · `/result` | actionlib(move_base) | — | 네비 진행/성공·실패 → 보상·복구 신호 |
| `/<R>/cmd_vel` | geometry_msgs/Twist | (출력) | 명령 속도 — 다른 로봇 의도 추정 입력 |
| `/<R>/joint_states` | sensor_msgs/JointState | — | 바퀴/암 관절(Stretch 암·리프트 상태) |
| `/<R>/scan_sanitized` | sensor_msgs/LaserScan | (내부) | 정제 라이다(NaN/inf 제거) — rtabmap 입력 |

> 새 입력을 정책에 넣으려면: `marl_assigner.build_obs` 에서 해당 토픽을 구독·정규화해 obs 에 추가(배포)하고, 같은 특징을 `env.py:get_obs`(+`config.py` 차원)에 추가(학습)한 뒤 재학습하면 됩니다(§1.9).

### 1.11 학습 환경과 한계 — 2D 추상화 (→ Isaac Sim 권장)
**현재 배포 가중치(`agent_4000` 등)는 빠른 2D 그리드-월드 시뮬레이션에서 MAPPO 로 학습**되었습니다 — 배포처럼 Gazebo 3D 가 아닙니다.

> **★ 학습과 배포는 분리되어 있습니다 — 이 패키지는 "추론(배포) 전용"입니다.**
> 학습(MAPPO, **GPU**)은 **별도의 docker 환경**(학습 저장소 `/mnt2026/issac_marl`, GPU PyTorch+CUDA, 수십~수백 env 벡터화)에서
> 수행했고, **이 배포 패키지는 그 결과물인 학습 가중치(`agent_*.pt`)만 로드해 사용**합니다. 즉 **여기서는 학습을 하지 않으며**,
> frozen 정책 코드(`marl/marl_explore`)로 **CPU 추론만** 합니다(§1.8 · PyTorch CPU 빌드라 GPU/CUDA 불필요).
> 새로 학습하려면 그 **학습용 docker** 에서 §1.9 의 파일을 고쳐 재학습한 뒤, 나온 `.pt` 를 `CKPT`(§5.1)로 이 배포에 넣으면 됩니다.

**학습 환경** (`marl_explore/env.py` + `gridworld.py`):
- **2D 점유격자**(UNK/FREE/OCC, `CELL=0.10m`): ROS occupancy 맵(PGM/YAML)을 로드해 탐사. 평가 맵 = `map_pohang_open`.
- **시뮬 라이다**: 빔 거리 계산(LoCoBot 16m / Stretch 12m) → 16섹터 요약.
- **운동학 경로추종 follower**(`FOLLOW_PATHS=True`, v2): 거리장 backtrace 경로를 `V_MAX`/`W_MAX` 로 추종(`DT=0.2`). **강체 물리가 아닙니다.** (구버전 v1 = teleport-to-goal — 복도 잼을 못 배워서 경로추종으로 교체.)
- **벡터화**: 수십~수백 env 병렬(GPU `device=cuda`) → RL 샘플을 대량 생성해 빠르게 학습.

**한계(솔직한 sim→real/sim 갭):** 2D 추상화라 ① 3D 구조(높이·장애물 형상), ② 강체 동역학(바퀴 슬립·관성·실제 충돌, 복도 잼은 보수적 근사만), ③ 센서 노이즈·카메라가 **빠져 있습니다.** 코드 주석도 *"동기 라운드 / 운동학 follower / 보수적 충돌모델 = v1 근사"* 라고 명시합니다. 그래서 2D 학습 정책은 Gazebo(3D 물리)·실로봇 배포에서는 **근사치**입니다.

**→ Isaac Sim 에서 학습하면 더 정확합니다.** Isaac Sim 은 **GPU 가속 3D 강체 물리 + 사실적 센서 시뮬**(카메라/라이다 노이즈, 실제 로봇 동역학)을 제공하므로, 2D 가 버린 동역학·충돌·3D 인지를 학습에 반영 → **Gazebo/실환경으로의 전이(transfer)가 더 충실**해집니다. 이 배포의 학습 저장소 경로가 `/mnt2026/issac_marl` 인 것도 이 **Isaac 기반 MARL 로의 이행**을 위함입니다. (Isaac 학습본으로 교체 시 §1.9 의 파일 맵대로 `env`/`config`/`build_obs` 를 Isaac 관측에 맞추면 됩니다.)

---

## 2. 패키지 구성

```
/mnt/MultiRRT/Deploy/
├── README.md                   # 이 문서
├── 1_build_base_image.sh       # (호스트) GitHub clone → 베이스 이미지(img_mas) 빌드
├── 2_run_container.sh          # (호스트) 베이스 이미지로 컨테이너 생성 (-v 마운트)
├── 3_install_packages.sh       # (컨테이너) 로봇 인프라(init.sh)+stretch + MARL 패키지(apt+torch)
├── 4_setup_marl.sh             # (컨테이너) catkin_ws 구성 + catkin_make
├── 5_run_marl.sh               # (컨테이너) MARL 실행 런처
├── stop_marl.sh                # (컨테이너) 실행 중인 MARL/시뮬레이터 전체 정지
├── marl/
│   ├── marl_explore/           # 정책망 + 상수 (frozen 사본, config/models/planner)
│   └── weights/agent_4000.pt   # ★ 미리 학습된 가중치 (autoregressive 베스트)
├── src/
│   └── multi-robot-rrt-exploration-noetic.tar.gz  # RRT 프레임워크 소스(marl_assigner+frontier
│                               #   +ros_multi_locobot). .git·ros_multi_tb3 제외한 번들
├── src_overlay/
│   ├── global_planner/         # GridPath::getPath SIGSEGV 패치 오버레이
│   └── m-explore-noetic/       # ★ 정렬 패치된 map_merge(2.1.5). apt 2.1.4 를 덮어씀 (§6 "지도 어긋남" 참고)
├── tesla_assets/
│   └── worlds/tesla_world_ketg_4  # ★ launch 가 쓰는 Gazebo 월드 (시뮬레이터 repo 엔 없는 커스텀)
└── env/
    └── setup_4robots_exploration.sh  # ROS 환경 setup
```

> **Deploy 만 배포하면 됩니다 — 모든 소스가 Deploy 안에 자족(self-contained).**
> 별도 MARL 이미지(Dockerfile)를 만들지 않고, **원래 시뮬레이터 매뉴얼 흐름 그대로** —
> GitHub 에서 받아 베이스 이미지를 빌드하고, MARL 의존성은 컨테이너 안에서 설치합니다.
> (단 AWS Gazebo 월드만 `git clone`(public) — 오프라인이 필요하면 이것도 번들 가능)

---

## 3. 사전 준비(베이스 이미지)

### 3.1 환경 사양
| 항목 | 버전 |
|---|---|
| **OS** | Ubuntu **20.04 LTS** (Focal Fossa) |
| **ROS** | **ROS Noetic** (Ninjemys) — ROS 1 |
| Python | 3.8 |
| Gazebo | **11.15.1** (`gazebo11`, gazebo_ros_pkgs 2.9.3) |
| PyTorch | 2.4.1 (**CPU 빌드**, 정책 추론용) |

이 패키지는 **Multi-Agent-Simulator 베이스 이미지** 위에서 동작합니다. 베이스가 제공하는 것:
ROS Noetic + Gazebo + **LoCoBot(Interbotix) + Stretch 로봇 인프라** + tesla world.
베이스 이미지는 GitHub 에서 받아 직접 빌드합니다 → **[4. 설치 및 실행 단계 — 단계 1](#단계-1--호스트-github-clone--베이스-이미지-빌드)**.

### 3.2 디스크 요구량 (대략)
| 항목 | 크기 |
|---|---|
| 베이스 `img_mas1.8-cuda` (CUDA 포함) | **11.6 GB** |
| 베이스 `img_mas1.8` (비-CUDA) | **6.87 GB** |
| 컨테이너 내부 MARL 패키지 추가분 (PyTorch CPU + ROS 패키지) | ~1.5 GB |
| catkin_ws 빌드 + AWS 월드 clone | ~1 GB |
| 학습 가중치 `agent_4000.pt` | 0.4 MB (매우 작음) |
| 시뮬레이터 GitHub 레포 clone | ~1 GB |

> **권장 여유 디스크: 최소 20 GB** (이미지 + 빌드 + 레포 + 로그/캐시 여유 포함). CUDA 베이스를 쓰면 ~25 GB 권장.

### 3.3 CUDA 가 필요한가? — 베이스 이미지로 선택
- **MARL 정책 추론은 CUDA/GPU 가 필요 없습니다.** PyTorch CPU 빌드로 동작하며 `device=cpu` 가 기본입니다.
  (컨테이너 안에서 `3_install_packages.sh` 가 torch-CPU 만 설치 — **CUDA 설치 없음**)
- GPU/CUDA 는 오직 **Gazebo 렌더링(카메라/gzclient) 성능**에만 도움이 됩니다(필수 아님, 권장).
  - GPU 있음 → CUDA 베이스(`img_mas1.8-cuda`, 11.6 GB) 권장: 카메라 많은 4로봇 sim 이 부드러움.
  - GPU 없음/불필요 → 비-CUDA 베이스(`img_mas1.8`, 6.87 GB). 소프트웨어 렌더링(`LIBGL_ALWAYS_SOFTWARE=1`)로 동작(느림).
- **CUDA 여부는 단계 1(베이스 빌드)에서 결정**합니다:
  ```bash
  ./1_build_base_image.sh           # CUDA 베이스(기본). FROM 을 nvidia/cuda 로 바꿔 빌드
  CUDA=0 ./1_build_base_image.sh    # 비-CUDA 베이스(레포 Dockerfile 그대로)
  CUDA_BASE=nvidia/cuda:11.3.1-devel-ubuntu20.04 ./1_build_base_image.sh   # CUDA 버전 변경
  ```
  > 이미지 태그 "1.8" 은 시뮬레이터 버전일 뿐입니다. 다른 버전이면 `IMAGE_CUDA`/`IMAGE_PLAIN` 로 이름을 바꾸세요.

### 3.4 이름/경로 커스터마이즈 (모두 수정 가능)
이미지명·컨테이너명·디렉토리·마운트 경로는 **고정이 아니며 사용자 환경에 맞게 바꿀 수 있습니다.**
| 대상 | 기본값 | 바꾸는 법 |
|---|---|---|
| 베이스 이미지명 | `img_mas1.8-cuda` / `img_mas1.8` | `IMAGE_CUDA=...` / `IMAGE_PLAIN=...` (단계 1), `IMAGE=...` (단계 2) |
| 컨테이너명 | `ct_marl2026` | `NAME=ct_x ./2_run_container.sh` |
| 시뮬레이터 레포 위치 | `~/Multi-Agent-Simulator` | `WORKDIR=/path ./1_build_base_image.sh` |
| 호스트 공유폴더 | `/mnt/Shared2026`→`/mnt` | `HOST_SHARED2026=/data/Shared ./2_run_container.sh` |
| catkin 워크스페이스 | `~/catkin_ws_exploration` | `4_setup_marl.sh`/`5_run_marl.sh` 의 경로 변수 수정 |
| 가중치/정책 위치 | `Deploy/marl/...` | `CKPT=...`, `MARL_PKG=...` 환경변수 (단계 5) |

> ⚠️ 단, **컨테이너 내부 마운트 지점은 `/mnt` 로 두는 것을 권장**합니다(스크립트·launch 의 marl_pkg/ckpt
> 기본 경로가 `/mnt/...` 기준). 호스트 쪽 경로(`HOST_SHARED2026`)만 바꾸면 됩니다.
> 또한 `/mnt/Shared2026` 에 이 `MultiRRT`(소스 + Deploy 번들)가 있어야 컨테이너의 `/mnt/MultiRRT` 로 보입니다.

### 3.5 로봇 구성 및 시뮬레이션 환경(World)
**로봇 구성 (4대):**
| 로봇 | 수 | 베이스 | 센서 | 정책 actor |
|---|---|---|---|---|
| LoCoBot (Interbotix) | 3 (`locobot_0/1/2`) | Create3 | 2D 라이다 + RealSense(미사용) | LoCoBot **공유** actor 1개 |
| Stretch (Hello Robot) | 1 (`stretch_0`) | 차동구동 | 2D 라이다 + D435i(미사용) | Stretch **전용** actor |

- SLAM·탐사는 **2D 라이다**(rtabmap, `use_rgbd=false`) 기반입니다. 카메라(RealSense/D435i)는 발행되지만 현재 정책엔 미사용(§1.10).

**World (Gazebo 환경): `tesla_world_ketg_4`**
- **한국로봇융합연구원(KIRO) 안전로봇실증센터의 "재난환경 건축물" 2층 지도**를 기반으로 제작한 Gazebo 월드입니다. 실제 재난대응 로봇 실증 환경의 복도·방·장애물 배치를 반영합니다.
- 시뮬레이터 repo 엔 없는 **커스텀 월드**라 Deploy 번들(`tesla_assets/worlds/`)에 포함되어 있고, 단계 3 에서 `/root/tesla/worlds/` 로 배치됩니다(**빠지면 빈 월드가 로드돼 탐사 불가**).
- `four_robots_ketg_rtabmap1.launch` 의 기본 `world_path`.

---

## 4. 설치 및 실행 단계

흐름(원래 시뮬레이터 매뉴얼과 동일): **GitHub clone → 베이스 이미지 빌드 → 컨테이너 실행
→ (컨테이너) 패키지 설치 → catkin_ws 빌드 → MARL 실행.**
호스트 작업 = 단계 1~2, 컨테이너 내부 작업 = 단계 3~5.

> **⚠️ 먼저 — 배포 폴더 배치 (경로가 안 맞으면 단계 3~5 가 전부 실패합니다):**
> 이 매뉴얼의 컨테이너 명령들은 경로 **`/mnt/MultiRRT/Deploy/...` 를 고정**으로 씁니다. 이 경로가 실제로 존재하려면
> **Deploy 패키지를 "`/mnt` 로 마운트되는 호스트 폴더" 아래 `MultiRRT/Deploy` 에 풀어야** 합니다.
> `2_run_container.sh` 가 `-v <HOST_SHARED2026>:/mnt` 로 마운트하므로(기본 `HOST_SHARED2026=/mnt/Shared2026`),
> **호스트의 `<HOST_SHARED2026>/MultiRRT/Deploy` 가 곧 컨테이너의 `/mnt/MultiRRT/Deploy`** 가 됩니다:
> ```
> [호스트]   <HOST_SHARED2026>/MultiRRT/Deploy/5_run_marl.sh
>            (예: /mnt/Shared2026/MultiRRT/Deploy/5_run_marl.sh)
>                      │   -v <HOST_SHARED2026>:/mnt   ← 2_run_container.sh 가 연결
>                      ▼
> [컨테이너]  /mnt/MultiRRT/Deploy/5_run_marl.sh   ← 매뉴얼이 쓰는 고정 경로
> ```
> **배포받은 사람이 할 일** — Deploy(또는 `Deploy.tar.gz`)를 `<HOST_SHARED2026>/MultiRRT/Deploy` 에 풀기. 예:
> ```bash
> # 호스트에서 (공유폴더가 /data/Shared2026 인 경우)
> mkdir -p /data/Shared2026/MultiRRT
> tar xzf Deploy.tar.gz -C /data/Shared2026/MultiRRT/      # → /data/Shared2026/MultiRRT/Deploy 생성
> HOST_SHARED2026=/data/Shared2026 ./2_run_container.sh    # 컨테이너 안에서 /mnt/MultiRRT/Deploy 로 보임
> ```
> 다른 위치에 두려면 ① **`HOST_SHARED2026` 를 "`MultiRRT` 의 부모 폴더"로 지정**해 `/mnt/MultiRRT/Deploy` 가 맞게 하거나(권장 — 경로 고정 유지),
> ② 컨테이너 명령들의 `/mnt/MultiRRT/Deploy` 를 실제 위치로 바꾸세요. (컨테이너 내부 마운트 지점은 `/mnt` 유지 권장 — §3.4)

### 단계 1 — (호스트) GitHub clone + 베이스 이미지 빌드
```bash
cd /mnt/Shared2026/MultiRRT/Deploy
./1_build_base_image.sh                  # GitHub clone → img_mas1.8-cuda 빌드(CUDA 기본)
# 비-CUDA 로:  CUDA=0 ./1_build_base_image.sh        → img_mas1.8
```
`github.com/mhpark-etri/Multi-Agent-Simulator` 를 받아 ROS Noetic + Gazebo + LoCoBot/Stretch
로봇 인프라가 포함된 베이스 이미지를 빌드합니다. (CUDA 여부 = §3.3)

### 단계 2 — (호스트) 컨테이너 실행
```bash
./2_run_container.sh                     # img_mas1.8-cuda → ct_marl2026 (X11/공유폴더 마운트)
# 비-CUDA 베이스로:  IMAGE=img_mas1.8 ./2_run_container.sh
# GPU 없이:          USE_GPU=0 ./2_run_container.sh
# 공유폴더 경로 변경: HOST_SHARED2026=/data/Shared2026 ./2_run_container.sh
```
`-v /mnt/Shared2026:/mnt` 로 소스/번들을 마운트하고 컨테이너 셸로 진입합니다.
(다음부터 재진입: `sudo docker start -ai ct_marl2026`)

### 단계 3 — (컨테이너) 로봇 인프라 + MARL 패키지 설치
```bash
bash /mnt/MultiRRT/Deploy/3_install_packages.sh
```
두 가지를 설치합니다:
1. **로봇 인프라** (시뮬레이터 README §4):
   - `init.sh` → **interbotix LoCoBot + create3 + ros1_bridge + gazebo 모델/월드** (§4)
   - **`tesla_world_ketg_4` 배치**: launch 가 쓰는 Gazebo 월드인데 **시뮬레이터 repo 엔 없어**(ketg/ketg_2 만 존재)
     Deploy 번들(`tesla_assets/worlds/`)에서 `/root/tesla/worlds/` 로 복사. **빠지면 빈 월드가 로드돼 탐사 불가**(필수).
   - **Stretch2** (§4.4): `~/catkin_ws_stretch2/src` 에 `stretch_ros`(**-b noetic**) + `realsense_gazebo_plugin`(melodic-devel)
     + `stretch_tutorials` 클론 → `rosdep` → **`catkin_make` 1회**. (`/root/stretch_ros` 는 그 src 로 symlink)
   - ⚠️ **대화형**: init.sh 중 Interbotix 가 `[y/n]` 을 물으면 README §4.1 대로 **`y`** 입력.
   - ⚠️ 여러 repo clone+빌드라 **수십 분 소요**, 네트워크 필요. (이미 설치돼 있으면 자동 skip)
   - **§4.4 대비 교정**: catkin_make **1회** (README 의 2회/‘ws루트 clone’ 군더더기 생략).
     stretch_ros `-b noetic` 은 명시적 핀(기본 HEAD 도 noetic — plain clone 도 동일). (MARL 미사용 §4.2 Jnp / §4.3 Ai-Bot 제외)
2. **MARL 패키지**: ROS 의존(map-merge, teb, octomap-rviz, global-planner, navigation, **realsense2-camera**, sklearn)
   + **PyTorch(CPU, user-site)**.

### 단계 4 — (컨테이너) catkin_ws 구성 + 빌드
```bash
bash /mnt/MultiRRT/Deploy/4_setup_marl.sh
```
`~/catkin_ws_exploration` 를 만들고 AWS 월드 clone + `multi-robot-rrt-exploration-noetic`(Deploy 번들 tar 에서 추출)
+ `global_planner` 오버레이 + **`m-explore-noetic/map_merge` 오버레이**(둘 다 Deploy 번들에서 copy) 후 **catkin_make** 합니다. (외부 경로 의존 없음)

> **★ map_merge 오버레이 (지도 정렬 핵심):** apt `ros-noetic-multirobot-map-merge`(2.1.4) 를 그대로 쓰면
> 4대 로컬맵을 합친 `/map` 이 **어긋납니다**(§6 참고). 그래서 정렬 패치된 `m-explore-noetic/map_merge`(2.1.5) 를
> catkin 오버레이로 빌드해 apt 본체를 덮어씁니다. `catkin_make` 가 이걸 빌드하므로 `libopencv-dev`/`map-msgs`
> (단계 3 에서 설치) 가 필요합니다. 빌드 후 `rospack find multirobot_map_merge` 가 **catkin_ws_exploration/src/m-explore-noetic/map_merge**
> 를 가리키면 정상(= apt 가 아니라 오버레이가 잡힘).

### 단계 5 — (컨테이너) MARL 실행
```bash
bash /mnt/MultiRRT/Deploy/5_run_marl.sh
```
로봇 스택(Gazebo+4로봇+SLAM+move_base) → 프론티어 파이프라인 → **marl_assigner(가중치 load)** 순으로 띄우고
탐사를 시작합니다. RViz 에 전역경로·frontier 가 표시됩니다.

> **안전 확인을 먼저 하려면** `DRY_RUN=true bash .../5_run_marl.sh` 로 띄워, 로봇을 움직이지 않고
> 정책 결정만 로그로 확인한 뒤 라이브로 전환하세요.

### 정지 / 재시작
- **정지** (실행 중인 Gazebo+로봇+탐사+RViz+roscore 모두 종료):
  ```bash
  bash /mnt/MultiRRT/Deploy/stop_marl.sh
  ```
- **재시작**: `5_run_marl.sh` 는 시작할 때 기존 스택을 자동으로 teardown 하므로, 다시 실행만 하면 됩니다
  (즉 `5_run_marl.sh` 재실행 = 정지 후 재시작). 깨끗이 내리기만 할 땐 `stop_marl.sh`.

### Gazebo 3D 화면 보기 (gzclient, 다른 창)
기본은 **헤드리스(gui=false)** 로 `gzserver` 만 돕니다(렌더 비용↓). Gazebo 3D 화면을 보려면
**다른 터미널**에서 같은 컨테이너에 들어가 `gzclient` 를 띄우면 — 실행 중인 `gzserver` 에 자동으로 붙습니다:
```bash
# (호스트) 같은 컨테이너로 새 셸 진입  (컨테이너명은 2_run_container.sh 의 NAME — 기본 ct_marl2026)
docker exec -it ct_marl2026 bash
# (컨테이너 안)
source ~/catkin_ws_exploration/setup_4robots_exploration.sh   # GAZEBO_RESOURCE_PATH(모델 렌더링) 포함
export DISPLAY=:12     # 살아있는 X 디스플레이로 (ls /tmp/.X11-unix 로 확인; §6)
gzclient
```
- `--net=host` 라 gzclient 가 gzserver(`GAZEBO_MASTER_URI=localhost:11345`)에 그대로 연결됩니다.
- 처음부터 GUI 로 띄우려면 `GUI=true bash .../5_run_marl.sh` 도 됩니다(단 헤드리스보다 무거움).
- 화면이 안 뜨면 RViz와 동일한 디스플레이 문제 → `DISPLAY` 를 살아있는 번호로(§6).

---

## 5. 실행 옵션 상세

### 5.1 `5_run_marl.sh` 환경변수 (최상위 실행 옵션)
실행 시 `VAR=값 bash 5_run_marl.sh` 형태로 덮어씁니다.

| 변수 | 기본값 | 설명 |
|---|---|---|
| `DRY_RUN` | `false` | **true** = 정책 결정만 로그(goal 전송 X, 주행 X). 새 정책/환경 안전 검증용. **false** = 실제 주행. |
| `CKPT` | `…/Deploy/marl/weights/agent_4000.pt` | 사용할 MARL 가중치 경로. 다른 체크포인트로 교체 가능. |
| `MARL_PKG` | `…/Deploy/marl` | `marl_explore`(정책망+상수) 위치. 가중치와 코드 버전이 일치해야 함(Fc=13). |
| `PLANNER` | `global_planner/GlobalPlanner` | move_base **전역 플래너 플러그인**. `navfn/NavfnROS` 로 바꿀 수 있으나 GlobalPlanner 권장. |
| `DEVICE` | `cpu` | 정책 추론 디바이스. 배포는 `cpu` 권장(GPU 불필요). |
| `RVIZ` | `false` | 로봇 bringup 의 기본 RViz. (MARL 전용 RViz 는 7단계에서 별도로 뜸 → false 유지) |
| `GUI` | `false` | Gazebo GUI(gzclient). 헤드리스 서버면 false. |
| `DISPLAY` | `:10.0` | RViz 표시 디스플레이. **컨테이너에서 보이는 X 소켓에 맞춰야 함**(6장 참조). |

**시나리오별 권장 조합**
- 안전 검증(주행 X):  `DRY_RUN=true bash 5_run_marl.sh`
- 라이브 탐사(기본):  `bash 5_run_marl.sh`
- 다른 가중치 비교:   `CKPT=/mnt/.../agent_6000.pt bash 5_run_marl.sh`
- RViz 안 보일 때:    `DISPLAY=:12 bash 5_run_marl.sh` (살아있는 디스플레이로)

### 5.2 `four_robots_marl.launch` 인자
`5_run_marl.sh` 가 자동으로 넘기지만, 직접 roslaunch 할 때 쓰는 인자입니다.

| 인자 | 기본값 | 설명 |
|---|---|---|
| `dry_run` | `true`(launch 기본) | 결정만 로그 vs 실제 전송. (런처는 false 로 넘김) |
| `ckpt` | `…/agent_4000.pt` | 가중치 경로 |
| `marl_pkg` | `/mnt/issac_marl` | marl_explore 위치(런처는 Deploy/marl 로 넘김) |
| `device` | `cpu` | 추론 디바이스 |
| `assigner_rate` | `1.0` | 정책 결정 주기[Hz] |
| `global_planner_plugin` | `global_planner/GlobalPlanner` | 전역 플래너 |
| `info_radius` | `1.0` | frontier 정보이득 계산 반경[m] |

### 5.3 `marl_assigner` 동작 튜닝 파라미터 (rosparam)
정책의 *배정/복구 동작* 세부 튜닝입니다. (launch 파라미터로 설정; 고급)

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `use_costmap_planner` | `true` | **true**=로봇별 global_costmap 의 distance_field 로 후보 cost 계산(학습과 동일). |
| `use_navfn_cost` | `true` | costmap 을 못 쓸 때 navfn 으로 cost 계산하는 **fallback**. |
| `costmap_topic` | `/%s/move_base_node/global_costmap/costmap` | 로봇별 costmap 토픽(%s=로봇명). |
| `goal_reached_distance` | `0.7` | 이 거리[m] 안이면 목표 도달로 간주. |
| `claim_radius` | `C.CLAIM_RADIUS` | 다른 로봇 목표 "찜(claimed)" 판정 반경. |
| `max_goal_cost` | `C.MAX_GOAL_COST` | 이 비용 이상 후보는 도달불가(reach=0) 처리. |
| `min_goal_disp` | `0.5` | cost 가 이 값[m] 미만(제자리)인 후보는 마스킹(실제 이동하는 목표만). |
| `kick_enable` | `true` | 정지 감지 시 **킥스타트 복구** 활성. |
| `kick_move_thresh` | `0.15` | 한 주기 이동량이 이 값[m] 미만이면 "정지"로 카운트. |
| `kick_cycles` | `3` | 연속 정지 cycle 수가 이 값 이상이면 kick(쿨다운 무시, 가까운 도달가능 목표 강제). |
| `resend_cooldown` | `15.0` | 목표 전송 후 이 시간[s] 동안 재전송 억제(move_base 가 첫발 뗄 시간 확보, churn 방지). |
| `dry_run` | `true` | 결정만 로그 vs 전송. |
| `rate` | `1.0` | 결정 주기[Hz]. |

> **튜닝 가이드**
> - 로봇이 멀리 도달불가 목표를 쥔 채 자주 멈추면 → `kick_cycles` 낮춤(빠른 복구) 또는 `resend_cooldown` 낮춤.
> - 목표를 너무 자주 바꿔 갈팡질팡하면(churn) → `resend_cooldown` 높임.
> - 제자리 frontier 를 잡고 안 움직이면 → `min_goal_disp` 높임.
> - 분산이 약하면 학습 단계의 보상(W_DISP/W_CENTER)을 조정해 **재학습** 해야 합니다(배포 파라미터로는 분산 자체를 못 바꿈).

### 5.4 MARL 가중치 / 성능 (기본 = `agent_4000`)
`Deploy/marl/weights/` 에 autoregressive 학습(`mappo_autoreg`) 체크포인트 **3개**를 번들했습니다.
`CKPT=...` 로 골라 쓰며(§5.1), **기본은 `agent_4000`** 입니다.

성능은 `eval_autoregressive.py`(freeze-sequential argmax, **64 env × 50 step**)로 측정:

| 가중치 | peak coverage ↑ | collision ↓ | same-goal ↓ | goal-pair dist ↑ | 평가 |
|---|---|---|---|---|---|
| **`agent_4000`** (기본) | **0.999** | **0.270** | **0.180** | 10.02 | **최고 균형** — 커버리지 최고·충돌 최저·분산 양호 |
| `agent_5000` | 0.997 | 0.300 | 0.200 | 10.36 | 분산 약간 ↑, 대신 충돌·커버리지 소폭 ↓ (과학습 시작) |
| `agent_3000` | 0.970 | 0.300 | 0.200 | 10.07 | 학습 초기(undertrained) — 커버리지 최저(0.97), 비교/실험용 |

- **지표**: peak coverage = 탐사율(높을수록 좋음), collision = 주행 중 로봇끼리 잼(낮을수록), same-goal = 같은 frontier 중복 선택 쌍/스텝(낮을수록 분산), goal-pair dist = 목표 간 평균거리(높을수록 분산).
- **왜 `agent_4000` 이 기본인가**: 셋 중 **커버리지 0.999(최고) + 충돌 0.270(최저)** 이면서 분산(same-goal 0.180, dist 10m)도 양호 — 즉 *sweet spot*. `agent_5000` 부터는 충돌이 오르고 커버리지가 떨어지는 **과학습 경향**(그 뒤 6000/7000 에선 로봇 일부가 IDLE 로 빠지고 충돌이 0.5~0.6 까지 악화). `agent_3000` 은 덜 수렴해 **커버리지 0.970(최저)**. → **4000 채택**.
- **다른 가중치로 실행**: `CKPT=<...>/Deploy/marl/weights/agent_5000.pt bash /mnt/MultiRRT/Deploy/5_run_marl.sh`

---

## 6. 문제 해결

**RViz 가 안 뜬다** — `qt.qpa.xcb: could not connect to display`
- 컨테이너가 보는 X 소켓을 확인: `ls /tmp/.X11-unix/` (예: `X0  X12`).
- `DISPLAY` 를 살아있는 번호로 맞추세요: `DISPLAY=:12 bash 5_run_marl.sh`.
- 호스트의 SSH 포워딩 디스플레이(:10.0 등)는 컨테이너 안에서 안 보일 수 있습니다. 그 경우 **호스트 터미널에서**
  RViz 를 직접 띄우는 것이 확실합니다. (탐사 자체는 디스플레이와 무관하게 동작)

**Stretch 가 안 움직인다**
- 대개 stretch SLAM(`/stretch_0/map`)이 안 나와 costmap 이 죽고 도달가능 frontier 가 0(reach=0)이 되는 경우입니다.
- 런처가 매 실행 시 **stale rtabmap DB(`/root/.ros/rtabmap_*.db`)를 삭제**하고 `4b)` 단계에서
  stretch 가 전역 map 에 연결될 때까지 대기하므로, 보통 fresh 재실행으로 해결됩니다.
- 그래도 `reach=0` 으로 IDLE 이면 stretch costmap/맵 상태(`/stretch_0/move_base_node/global_costmap/costmap`,
  `/stretch_0/map`)를 확인하세요.

**로봇이 멈춰 보인다 (실제론 느린 것)**
- 시뮬레이션 RTF 가 낮으면(예 ~8%) 실제로는 천천히 움직이는 중입니다. `gz stats` 로 RTF 확인.

**합쳐진 지도(`/map`)가 어긋난다 / 로봇·지도가 따로 논다** — ★ map_merge 버전 문제
- 증상: 각 로봇의 로컬맵은 멀쩡한데, 합친 `/map` 에서 로봇들이 겹치거나 엉뚱한 위치로 배치되어 RViz 가 어긋나 보임.
  (`gz stats` 정상, `/tf` 정상, 모든 노드 정상인데도 지도만 어긋남.)
- 원인: apt `ros-noetic-multirobot-map-merge`(2.1.4) 는 known-init-pose 다로봇 병합에서 **grids↔transforms 짝이
  어긋납니다.** 발견 순서대로 돌며 아직 맵을 안 낸 로봇의 **NULL grid 까지 포함**시켜, 각 로봇 지도에 엉뚱한
  초기위치(transform)가 붙어 합쳐지고, 게다가 OpenCV 이미지-스티칭 warp 의 Y축/픽셀 변환에서 추가로 틀어집니다.
- 해결: 본 배포는 정렬 패치된 `m-explore-noetic/map_merge`(2.1.5, `Deploy/src_overlay/`)를 catkin 오버레이로
  빌드해 apt 본체를 덮어씁니다 — ① `robot_name` 정렬로 결정적 순서, ② NULL grid skip 으로 짝 유지,
  ③ known-init-pose 시 각 격자 `info.origin`(미터 월드좌표) 기준으로 셀을 직접 합성(`composeGridsWorldStamp`)해
  warp 어긋남을 회피. **단계 4(`catkin_make`)에서 자동 적용됩니다.**
- 확인: `source ~/catkin_ws_exploration/devel/setup.bash && rospack find multirobot_map_merge` 가
  `…/catkin_ws_exploration/src/m-explore-noetic/map_merge` 를 가리키면 오버레이가 잡힌 것(정상).
  `/opt/ros/noetic/share/multirobot_map_merge` (= apt 2.1.4) 가 나오면 오버레이 빌드가 안 된 것 →
  `Deploy/src_overlay/m-explore-noetic` 존재와 `libopencv-dev` 설치를 확인 후 단계 4 재실행.

**marl_assigner 가 import 에러**
- `marl_explore` 위치(`MARL_PKG`)와 가중치(`CKPT`)의 코드 버전이 맞아야 합니다(특징수 Fc=13).
  본 번들의 `Deploy/marl` + `agent_4000.pt` 조합은 검증된 쌍입니다.

**로그 위치**
- 로봇 스택: `/tmp/marl_robot.log`  · 탐사/정책: `/tmp/marl_exp.log`  · RViz: `/tmp/marl_rviz.log`
- 정책 결정(주기별 goal): `rosout` / `~/.ros/log/<run_id>/marl_assigner-*.log`
