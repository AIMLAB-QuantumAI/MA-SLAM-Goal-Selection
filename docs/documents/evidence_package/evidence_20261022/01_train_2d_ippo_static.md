# 01_train_2d_ippo static source and saved text outputs

No cells were executed. Notebook source is unchanged.

## Cell 0 id=071a5a58 type=markdown execution=None

# 01. 대규모 다중에이전트 IPPO — 설정, 시각 확인, 학습 관리

이 노트북은 **학습을 전역적으로 관리하는 곳**이다. 설정은 여기서 한 번에 정하고, 무거운 계산과 그림 그리기는 보조 코드가 맡는다.

| 보조 코드 | 역할 |
|---|---|
| `scripts/nb_settings.py` | 위에서 정한 설정을 검사하고 `train.py` 명령으로 바꾼다 |
| `scripts/viz_scene.py` | 지도·에이전트 그림, 경로 계획법·제어기 미리보기 |
| `scripts/nb_utils.py` | 명령 실행(로그 실시간 표시), 학습 시작(`start_training`), 환경 점검, 체크포인트 백업 |
| `scripts/run_campaign.py` | 그리드(여러 런) 실행 + 체크포인트 보호(14절) |
| `scripts/bench_env_fps.py` | 환경 처리 속도(FPS) 측정 |
| 루트 `train.py`, `env.py`, `model.py` | 실제 학습 |

## 처음 쓰는 사람을 위한 사용 순서

1. 커널을 **`MA-SLAM 2D (.venvs)`**로 고르고 **위에서부터 셀을 하나씩 실행**한다(Shift+Enter). 처음 실행은 Numba 컴파일 때문에 몇 초에서 수십 초 걸릴 수 있다.
2. **3~4절**에서 실험 설정(규모, 장애·통신·보상, 경로 계획법·제어기)을 정한다. 값이 `None`이면 프리셋(또는 기본값)을 그대로 쓴다.
3. **5절**에서 PPO 값을 정하고 설정을 확정한다. 잘못된 조합이면 여기서 이유와 함께 멈춘다.
4. **6~9절**은 서로 독립이다. 원하는 것만 골라 실행하면 된다: 지도 로딩(6), 에이전트 불러오기(7), 경로 계획법 미리보기(8), 제어 기법 미리보기(9).
5. **10~12절**은 속도 측정, 2 update 스모크, 학습이다. 기본값에서는 아무것도 실행되지 않는다(`DRY_RUN=True` 등).
6. 런 하나가 아니라 **여러 조건·시드를 그리드로 한 번에** 돌리려면 12절 대신 **14절**을 쓴다 -- 12절과 14절을
   동시에 켜 두지 않는다(둘 다 같은 체크포인트 경로에 쓰므로 서로 덮어쓴다).

> 그림이 한글로 나오지 않으면 `viz_scene`이 한글 폰트를 찾지 못한 것이다(윈도우는 `Malgun Gothic`을 자동으로 쓴다).

## Cell 1 id=9f6a32f1 type=code execution=1

# ---- 준비 셀: 경로를 잡고 보조 코드를 불러온다(수정할 필요 없음) ----
import sys, time
from pathlib import Path
import matplotlib.pyplot as plt   # 그림은 이 노트북 안에 바로 표시된다

# 이 노트북이 어느 폴더에서 열렸든 저장소 루트(train.py가 있는 폴더)를 찾는다.
ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / 'train.py').exists())


## Cell 2 id=117382bb type=code execution=2


# 루트와 scripts/ 폴더를 파이썬이 모듈을 찾는 경로에 추가한다.
#  - 루트: env.py, sim2d/, planners/, controllers/, safety/ 를 import 하기 위해
#  - scripts/: 아래 세 보조 모듈을 import 하기 위해
for p in (ROOT, ROOT / 'scripts'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import nb_utils as nb          # 명령 실행, 환경 점검, 체크포인트 백업 (scripts/nb_utils.py)
import viz_scene as viz        # 지도·에이전트 시각화, 계획법·제어기 미리보기 (scripts/viz_scene.py)
from nb_settings import TrainSettings, SCALE_PRESETS, describe_options   # 설정 객체 (scripts/nb_settings.py)

print('프로젝트 루트:', ROOT)
print('이 노트북이 쓰는 파이썬:', nb.PYTHON)

Saved output:

프로젝트 루트: c:\AIMLAB\projects\MA-SLAM-Goal-Selection
이 노트북이 쓰는 파이썬: c:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe


## Cell 3 id=e9b2550f type=markdown execution=None

## 1. 환경 점검

학습을 시작하지 않고 다음을 출력한다: 패키지 버전, GPU 사용량(여유가 4 GiB 미만이면 경고), `train.py`가 임포트되는지, 기본 설정값, 기존 체크포인트, 그리고 **선택할 수 있는 경로 계획법·제어기·프리셋 이름**.

## Cell 4 id=33f59be0 type=code execution=3

nb.preflight()                 # 환경 점검(몇 초 걸린다)
print()
print(describe_options())      # 선택 가능한 이름 목록(계획기, 제어기, 프리셋)
viz.print_algorithm_guide()     # 각 알고리즘이 무엇인지 한 줄 설명

Saved output:

python : 3.11.16  c:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe
  numpy      2.4.6
  torch      2.13.0+cu126
  gymnasium  1.3.0
  matplotlib 3.11.1
  pillow     12.3.0
  numba      0.67.0
gpu    : NVIDIA GeForce RTX 3080 Ti  used 772/12288 MiB (free 11516 MiB)
torch  : 2.13.0+cu126  cuda_available=True   (train.py imports cleanly)
defaults (PPOConfig): total_updates=50000, rollout_steps=128, eval_interval=25, num_eval_episodes=5, seed=7, num_agents=4, map_width=50, map_height=30, max_episode_steps=120, spawn_mode=random, cuda=True
  ! the default total_updates is 50000; set TOTAL_UPDATES explicitly
existing artifacts:
  checkpoints/best_masked_ippo_frontier.pth  2,948,067 B  2026-09-29 14:18
  checkpoints/last_masked_ippo_frontier.pth  2,947,683 B  2026-09-29 05:14
  runs/: 26 run dirs with metrics, logs/: 26 files

global planners : ['astar', 'cbs', 'dijkstra', 'flow_field', 'rrt', 'rrt_star']
local planners  : ['apf', 'dwa', 'orca', 'teb']
safety filters  : ['cbf']
controllers     : ['diffusion', 'dob', 'drl', 'gp', 'lqr', 'mpc', 'mrac', 'pid', 'smc', 'wbc']
scale presets   : ['large_128', 'large_16', 'large_4', 'large_64', 'legacy_128', 'legacy_16', 'legacy_4', 'legacy_64', 'resilient_128']

[전역 경로 계획(GLOBAL_PLANNER): 시작점에서 목표점까지 벽을 피하는 전체 경로를 만든다]
  astar       A*. 가장 빠르고 최단 경로를 보장한다(기본값).
  dijkstra    다익스트라. A*와 같은 최단 경로, 목표를 모를 때도 쓰는 방식이다.
  flow_field  흐름장. 목표별 거리장을 캐시해 같은 목표를 향하는 에이전트가 많을 때 유리하다(대규모용).
  rrt         RRT. 무작위 표본 트리. 좁은 통로에서 느리고 경로가 구불구불하다.
  rrt_star    RRT*. RRT에 경로 재연결을 더해 경로를 다듬는다. 더 느리다.
  cbs         CBS. 여러 에이전트의 충돌 없는 최적 경로를 함께 찾는다. 소수 에이전트 전용이다.

[지역 경로 계획(LOCAL_PLANNER): 경로를 따라가면서 가까운 장애물·다른 로봇을 피할 속도를 고른다]
  orca        ORCA. 서로 속도를 나누어 피하는 방식. 많은 로봇이 붐빌 때 권장(기본값).
  dwa         DWA. 갈 수 있는 속도 후보를 시뮬레이션해 점수가 높은 것을 고른다.
  teb         TEB. 경로를 탄성 띠로 보고 장애물 반발을 반영해 다듬는다. 계산이 가장 무겁다.
  apf         APF. 목표는 끌어당기고 장애물은 밀어내는 인공 포텐셜 장. 막다른 곳에서 멈출 수 있다.

[안전 필터(SAFETY_FILTER): 어떤 명령이 와도 충돌 직전이면 속도를 안전하게 고쳐 준다]
  cbf         제어 장벽 함수(CBF) QP 필터. 모델 가정 범위 안에서만 충돌 회피를 보장한다.

[저수준 제어기(CONTROLLER): 목표 속도를 내도록 가속도 명령을 계산한다]
  pid         PID. 가장 단순하고 빠르다(기본값).
  lqr         LQR. 모델로 최적 이득을 계산하는 상태 피드백.
  smc         슬라이딩 모드 제어. 외란에 강하지만 떨림(chattering)을 경계층으로 줄인다.
  mrac        모델 참조 적응 제어. 구동기 이득이 다를 때 스스로 이득을 조정한다.
  mpc         모델 예측 제어. 앞으로의 응답을 최적화한다. 제한이 걸리면 계산이 무겁다.
  wbc         전신 제어. 바퀴 토크 한계를 지키며 몸체 가속도를 배분한다.
  dob         외란 관측기. 외란을 추정해 상쇄한다.
  drl         강화학습 정책(구조만 제공, 학습된 가중치 없음: 해석적 초기화로 P 제어를 흉내 냄).
  gp          가우시안 프로세스 잔차 학습 보상(느림: 128대 기준 약 17ms).
  diffusion   확산 정책(구조만 제공, 학습된 가중치 없음). 후보를 여러 개 뽑아 비용이 가장 낮은 것을 고른다.


## Cell 5 id=ad40d6aa type=markdown execution=None

## 2. 실행 스위치 (무엇을 실제로 실행할지)

| 스위치 | 기본 | 효과 |
|---|---|---|
| `DRY_RUN` | `True` | `True`이면 학습 명령을 **출력만** 하고 실행하지 않는다. 학습을 시작하려면 `False`로 바꾼다 |
| `RUN_BENCH` | `False` | 환경 처리 속도(FPS) 측정을 실행한다(학습이 아니다) |
| `RUN_SMOKE` | `False` | 같은 설정으로 **2 update**만 돌려 로그·곡선·저장이 끝까지 되는지 확인한다(학습 성능이 아니다) |
| `BACKUP_CHECKPOINTS` | `True` | 스모크나 학습을 실제로 돌리기 전에 기존 체크포인트를 `checkpoints/backups/`로 복사한다 |

지도·에이전트 그림과 계획법·제어기 미리보기(6~9절)는 이 스위치와 무관하게 언제든 실행해도 안전하다(학습을 시작하지 않는다).

## Cell 6 id=d88447cd type=code execution=4

DRY_RUN = False              
# True: 학습 명령을 출력만 한다
# False: 실제로 학습을 시작한다

RUN_BENCH = False           # True: 10절의 FPS 측정을 실행한다
RUN_SMOKE = False           # True: 11절의 2 update 스모크를 실행한다
BACKUP_CHECKPOINTS = True   # True: 스모크/학습 전에 기존 체크포인트를 백업한다(덮어쓰기 방지)

## Cell 7 id=cadaec17 type=markdown execution=None

## 3. 실험 규모 — 에이전트 수, 지도 크기, 관측 방식

**값이 `None`이면 프리셋(또는 기본값)을 그대로 쓰고, 값을 적으면 프리셋보다 우선한다.** `SCALE_PRESET`은 `None`, `'legacy_4'`, `'legacy_16'`, `'legacy_64'`, `'legacy_128'`, `'large_4'`, `'large_16'`, `'large_64'`, `'large_128'`, `'resilient_128'` 중 하나다.

- **`legacy_*` 시리즈 (`legacy_4`, `legacy_16`, `legacy_64`, `legacy_128`)**: 기존 단일 지도(1x1 타일, 50x30), 지도 전체 관측(`map`), 기존 보상(`legacy`). **기존 환경 스펙을 그대로 유지한 채 에이전트 수만 확장**하여 좁은 공간 내 고밀도 군집 제어 및 기존 베이스라인과의 동일 조건 확장을 테스트한다.
- **`large_*` 시리즈 (`large_4`, `large_16`, `large_64`, `large_128`)**: 대규모 5x5 타일(246x146) 지도, 로컬 창 관측(33x33 크롭) + KNN 이웃 관측(k=8) + 보조 벡터(aux 46차원), 보상 v2. **광활한 대규모 지도에서 분산 자율 탐색 성능 및 에이전트 확장성**을 테스트한다(`large_4`는 대규모 환경을 4대로 빠르게 점검하는 스모크/디버깅용이다).
- **`resilient_128`**: `large_128`에 장애 주입(`mixed`)과 메시 통신을 더한 복원력 벤치마크다(지도, 관측, 메모리는 `large_128`과 같다).

아래 표의 수치는 저장소 코드(`TrainSettings`, `MultiAgentExplorationEnv`)를 실제로 돌려 얻은 값이다(2026-09-22 측정, 코드가 바뀌면 달라질 수 있다). PPO 값은 프리셋이 바꾸지 않으므로 학습 부하는 `train.py` 기본값(롤아웃 128스텝, 미니배치 512, 에폭 4, 신경망 너비 96)을 기준으로 했다.

---

### 표 1. `legacy` 시리즈 (기존 50x30 지도, 전체 지도 관측 `map`)

| 항목 | `legacy_4` | `legacy_16` | `legacy_64` | `legacy_128` |
|---|---|---|---|---|
| 에이전트 수 (ID `agent_...`) | 4 (001-004) | 16 (001-016) | 64 (001-064) | 128 (001-128) |
| 지도 타일 → 크기(셀) | 1x1 → 50x30 | 1x1 → 50x30 | 1x1 → 50x30 | 1x1 → 50x30 |
| 전체 셀 / 자유 셀 | 1,500 / 1,236 | 1,500 / 1,236 | 1,500 / 1,236 | 1,500 / 1,236 |
| 에이전트 1대당 자유 셀 | 309 | 약 77 | 약 19 | 약 10 (초고밀도) |
| 관측 방식 | map (전체 지도) | map (전체 지도) | map (전체 지도) | map (전체 지도) |
| 관측 텐서 1대분 (채널, 높이, 폭) | [5, 30, 50] | [5, 30, 50] | [5, 30, 50] | [5, 30, 50] |
| 관측 크기 1대분 (float32) | 29.3 KiB | 29.3 KiB | 29.3 KiB | 29.3 KiB |
| 이웃 관측 · KNN 벡터 | all · 없음 | all · 없음 | all · 없음 | all · 없음 |
| 보조 벡터(aux) 길이 | 꺼짐 | 꺼짐 | 꺼짐 | 꺼짐 |
| 행동 공간(마스크 셀) | 1,500 (50x30) | 1,500 (50x30) | 1,500 (50x30) | 1,500 (50x30) |
| 롤아웃 버퍼 (관측 + 마스크) | 0.015 GiB | 0.060 GiB | 0.240 GiB | 0.481 GiB |
| update당 표본 (128스텝 x 대수) | 512 | 2,048 | 8,192 | 16,384 |
| update당 경사 단계 (최대, 512 x 4에폭) | 4 | 16 | 64 | 128 |
| 정책망 연산 (표본 1개) | 1.07 GMAC | 1.07 GMAC | 1.07 GMAC | 1.07 GMAC |
| PPO 갱신 1회, GPU (상한 추정) | 약 1초 | 약 4초 | 약 17초 | 약 33초 |
| PPO 갱신 1회, CPU (상한 추정) | 약 68초 | 약 4.5분 | 약 18분 | 약 36분 |
| 주요 용도 | 기존 베이스라인 재현 | 밀집 협조 제어 확인 | 극심한 혼잡/회피 검증 | 한계 밀집도 스트레스 |

---

### 표 2. `large` 시리즈 (대규모 246x146 지도, 로컬 관측 `local(33x33)`)

| 항목 | `large_4` | `large_16` | `large_64` | `large_128` |
|---|---|---|---|---|
| 에이전트 수 (ID `agent_...`) | 4 (001-004) | 16 (001-016) | 64 (001-064) | 128 (001-128) |
| 지도 타일 → 크기(셀) | 5x5 → 246x146 | 5x5 → 246x146 | 5x5 → 246x146 | 5x5 → 246x146 |
| 전체 셀 / 자유 셀 | 35,916 / 31,100 | 35,916 / 31,100 | 35,916 / 31,100 | 35,916 / 31,100 |
| 에이전트 1대당 자유 셀 | 7,775 (광활함) | 1,944 | 486 | 243 |
| 관측 방식 | local (창 33) | local (창 33) | local (창 33) | local (창 33) |
| 관측 텐서 1대분 (채널, 높이, 폭) | [5, 33, 33] | [5, 33, 33] | [5, 33, 33] | [5, 33, 33] |
| 관측 크기 1대분 (float32) | 21.3 KiB | 21.3 KiB | 21.3 KiB | 21.3 KiB |
| 이웃 관측 · KNN 벡터 | knn · 8x5 = 40 | knn · 8x5 = 40 | knn · 8x5 = 40 | knn · 8x5 = 40 |
| 보조 벡터(aux) 길이 | 46 | 46 | 46 | 46 |
| 행동 공간(마스크 셀) | 1,089 (33x33) | 1,089 (33x33) | 1,089 (33x33) | 1,089 (33x33) |
| 롤아웃 버퍼 (관측 + 마스크) | 0.011 GiB | 0.044 GiB | 0.174 GiB | 0.349 GiB |
| update당 표본 (128스텝 x 대수) | 512 | 2,048 | 8,192 | 16,384 |
| update당 경사 단계 (최대, 512 x 4에폭) | 4 | 16 | 64 | 128 |
| 정책망 연산 (표본 1개) | 0.77 GMAC | 0.77 GMAC | 0.77 GMAC | 0.77 GMAC |
| PPO 갱신 1회, GPU (상한 추정) | 약 0.8초 | 약 3초 | 약 12초 | 약 25초 |
| PPO 갱신 1회, CPU (상한 추정) | 약 44초 | 약 3분 | 약 12분 | 약 24분 |
| 주요 용도 | 대규모 스모크/디버깅 | 첫 대규모 확인 | 중간 규모 학습 | 최대 규모 확인 |

---

### 표 3. `legacy` 시리즈 vs `large` 시리즈 핵심 차이 비교

| 비교 항목 | `legacy_*` 시리즈 | `large_*` 시리즈 | 비고 / 영향 |
|---|---|---|---|
| **지도 크기** | **1x1 타일 (50x30)** | **5x5 타일 (246x146)** | large 지도는 면적이 약 24배 큼 |
| **관측 방식 (Obs Mode)** | **map (전체 지도 [5, 30, 50])** | **local (내 주변 [5, 33, 33] 크롭)** | large는 에이전트 수/지도 확장과 무관하게 관측 텐서 고정 |
| **이웃 로봇 인지** | **all (지도 위에 모든 로봇 표시)** | **knn (반경 내 가까운 K=8대 상대좌표)** | 128대 기준 all은 지도에 점 128개 표시, knn은 40차원 고정 벡터 |
| **보조 벡터 (Aux Obs)** | **꺼짐 (None)** | **켜짐 (46차원 상대좌표 + 상태 + 프런티어)** | 부분관측 하 방향 유도 및 원거리 목표 탐색 지원 |
| **행동 공간 (Action Space)** | **1,500 셀 (50x30)** | **1,089 셀 (33x33 창)** | 이동 목표 선택 공간 크기 |
| **보상 체계 (Reward)** | **legacy (기존 베이스라인)** | **v2 (경계/충돌/프런티어 개선 보상)** | 대규모 환경 탐색 정체 완화 및 장거리 이동 유도 |
| **핵심 연구 초점** | **좁은 공간 내 고밀도 군집 제어 및 충돌 회피** | **광활한 환경 내 대규모 분산 자율 탐색 효율성** | 대수별 공간 밀집도 vs 분산 탐색 스케일링 |

> **표를 읽을 때**
> - GMAC은 곱셈과 덧셈 묶음 10억 번이다. 정책망은 완전 합성곱이라 파라미터 수(732,386개)는 관측 크기와 무관하고 연산량만 달라진다. 보조 벡터를 처리하는 층의 연산은 이 값에 넣지 않았다.
> - **경사 단계와 갱신 시간은 상한**이다. `train.py`는 정책 변화(`approx_kl`)가 목표를 넘으면 그 에폭이 끝난 뒤 갱신을 일찍 멈춘다.
> - CPU 시간은 다른 작업이 함께 돌던 머신에서 잰 512표본 미니배치 1회(`30x50` 16.9초, `33x33` 11.1초)에 경사 단계 수를 곱한 추정이다. GPU 시간은 GPU가 유휴일 때 잰 미니배치 1회(`30x50` 0.26초, `33x33` 0.19초)에 곱한 것이다. **다른 학습이 GPU를 함께 쓰면 몇 배에서 수십 배까지 느려질 수 있다**. 두 값 모두 환경 rollout 시간과 추론 시간은 포함하지 않는다.
> - 롤아웃 버퍼 추정은 관측과 마스크만 센 값이다(보조 벡터는 `large_128`에서도 0.003 GiB). 8 GiB 제한도 이 버퍼만 본다.

### 프리셋을 고르는 방법

- **기존 베이스라인 및 고밀도 군집 충돌 실험**: `legacy_4`로 시작하여 `legacy_16`, `legacy_64`, `legacy_128`로 에이전트 밀집도를 높여가며 회피/경로 충돌 성능을 분석한다.
- **대규모 광역 분산 탐색 실험**: `large_4`로 5x5 환경과 로컬 관측/시각화 스모크 테스트가 정상 동작하는지 확인한 후, `large_16`, `large_64`, `large_128` 순으로 확장한다.
- **대규모에서는 `OBS_MODE`를 `'local'`로 둔다.** 246x146 지도를 `'map'`으로 관측하면 표본 하나당 정책망 연산이 25.6 GMAC으로 33x33 창(0.77 GMAC)의 약 33배이고, 128대에서 한 스텝의 관측만 87.7 MiB다. 5절의 설정 검사는 기본 롤아웃에서 관측 버퍼가 8 GiB를 넘는 94대부터 `map` 관측을 거부한다.
- **`large_*`는 GPU를 전제로 한다.** CPU에서는 PPO 갱신만 update 1회에 `large_64`가 약 12분, `large_128`이 약 24분이다. GPU를 다른 작업과 나눠 쓰면 `MINIBATCH_SIZE`를 줄인다.
- **장애·통신 실험은 기준선을 잡은 뒤에 켠다.** `resilient_128`은 장애 없는 `large_128` 결과와 나란히 놓고 비교해야 뜻이 있다.

개별 값을 바꿀 때: `NUM_AGENTS`는 1~128 정수이고 ID는 `agent_001`부터 붙는다. `NEIGHBOR_OBS='knn'`이면 라이다 반경의 2배(10셀) 안에서 통신이 닿는 가까운 K대(상대 좌표)만 관측한다. `AUX_OBS`는 그 KNN 정보와 자기 상태, 프런티어 방향을 모델 입력에 더한다.

## Cell 8 id=d488f82d type=code execution=16

# 빠른 시작 프리셋. None이면 아래 개별 값(또는 기본값)만 쓴다.
SCALE_PRESET = 'large_64'    # 'legacy_4' | 'legacy_16' | 'legacy_64' | 'legacy_128' | 'large_4' | 'large_16' | 'large_64' | 'large_128' | 'resilient_128' | None (표는 위 설명 참고)

# 아래 값을 적으면 프리셋보다 우선한다. None은 '프리셋/기본값을 따른다'는 뜻이다.
NUM_AGENTS = None            # 에이전트 수, 1 ~ 128 (예: 32)
MAP_TILES = None             # 기본 지도(50x30)를 가로x세로로 몇 장 붙일지. (1, 1)=50x30, (5, 5)=246x146 (이웃한 타일은 벽 한 겹을 공유한다)
OBS_MODE = None              # 'map': 에이전트마다 전체 지도(소규모용) | 'local': 내 주변 크롭(대규모 필수)
LOCAL_WINDOW = None          # local 모드에서 크롭 한 변의 길이(홀수, 9 이상). 예: 33 -> 33x33 셀을 본다
NEIGHBOR_OBS = None          # 다른 에이전트를 어떻게 볼지. 'all': 전부 지도에 표시(기존) | 'knn': 가까운 K대만
KNN_K = None                 # 'knn'일 때 가까운 몇 대까지 볼지(0~32). 기본 8
AUX_OBS = None               # True: KNN·상태·프런티어 방향 벡터를 모델 입력에 추가
SPAWN_MODE = None            # 시작 위치. 'random': 자유 공간 아무 데나 | 'clustered': 지도 중앙 근처에 모여서 시작(타일 수가 홀수일 때 권장, 7절 참고)

## Cell 9 id=4a4a1dcb type=markdown execution=None

## 4. 장애 주입, 통신, 보상, 경로 계획법·제어기 선택

### 장애 상태

| 상태 | 이동 | 센싱 | 통신 | 다른 로봇에게 |
|---|---|---|---|---|
| `ACTIVE` | 가능 | 가능 | 가능 | 이웃 |
| `ACTUATOR_FAILED`(구동부 고장) | 불가 | 가능 | 가능(위치를 계속 알림, 중계 노드) | KNN 이웃(`is_relay`) + 점유 셀 |
| `SHUTDOWN`(완전 고장) | 불가 | 불가 | 불가 | **정적 장애물(점유 셀)** → 다른 로봇이 우회 |

고장 프리셋: `none` `shutdown_light` `actuator_light` `collision`(충돌 충격이 임계치를 넘으면 최소 1대가 영구 셧다운) `mixed`.
통신 프리셋: `ideal`(모두 연결) `mesh`(거리 안에서만 연결, 구동부 고장 로봇이 중계).

### 장애 원인 동역학 (선택 기능, 기본은 꺼짐)

기존 무작위 고장은 매 스텝 **같은 확률**(`shutdown_rate`, `actuator_rate`)로 일어난다. `sim2d/faults.py`의 `FaultConfig`에는 이것을 넓히는 선택 기능 두 가지가 있다. 아래 셀의 기본값(`HAZARD_GROWTH = 0.0`, `WEAR_ENABLED = False`)이면 **아무 값도 추가하지 않으므로 학습 명령과 동작이 예전과 완전히 같다.**

| 변수 (`FaultConfig` 필드) | 기본 | 뜻 |
|---|---|---|
| `HAZARD_GROWTH` (`hazard_growth`) | `0.0` | 무작위 고장 확률에 `1 + hazard_growth × min(1, step / max_episode_steps)`를 곱한다. 에피소드 첫 스텝은 기존 확률 그대로이고, 마지막 스텝에서 `(1 + hazard_growth)`배가 된다(선형 증가) |
| `WEAR_ENABLED` (`wear_enabled`) | `False` | 벽 충돌과 로봇끼리 접촉 1회마다 로봇별 **숨은 마모값**을 일정량 더한다(충격 세기와 무관한 고정 증가량, grid·kinematic 두 실행 방식 모두 적용) |
| `WEAR_PER_WALL_HIT` (`wear_per_wall_hit`) | `0.1` | 벽 충돌 1회당 마모 증가량 |
| `WEAR_PER_AGENT_HIT` (`wear_per_agent_hit`) | `0.1` | 로봇끼리 접촉 1회당 마모 증가량 |
| `WEAR_ACTUATOR_THRESHOLD` (`wear_actuator_threshold`) | `0.5` | 누적 마모가 이 값 이상이면 `ACTIVE` → `ACTUATOR_FAILED` |
| `WEAR_SHUTDOWN_THRESHOLD` (`wear_shutdown_threshold`) | `1.0` | 누적 마모가 이 값 이상이면 곧바로 `SHUTDOWN`(한 번에 두 임계값을 모두 넘으면 중간 단계를 건너뛴다). `WEAR_ACTUATOR_THRESHOLD` 이상이어야 한다 |

사용할 때 알아 둘 점:

- `HAZARD_GROWTH`는 **기존 무작위 고장 확률을 키우기만** 한다. 무작위 고장 확률이 0인 프리셋(`none`, `collision`)에서는 값을 올려도 효과가 없으니 `shutdown_light`, `actuator_light`, `mixed`와 함께 쓰거나 `FAULT_OVERRIDES`로 확률을 직접 준다.
- `WEAR_ENABLED`는 `FAULT_PRESET`이 `none`이어도 동작한다(`train.py`는 `none` 위에 세부값이 오면 장애를 켠 `FaultConfig(enabled=True)`에 그 값을 얹는다).
- 마모로 인한 고장도 기존 무작위·충돌 고장과 같은 상한(`max_failed_fraction`, `protect_last_active`)을 따른다.
- **마모값 자체는 정책의 관측에도 `info`에도 들어가지 않는다.** 실제 로봇이 점검 없이는 내부 마모를 스스로 알 수 없는 것처럼, 에이전트가 볼 수 있는 것은 마모가 임계값을 넘어 **상태가 바뀐 결과**뿐이다. 상태 변화는 `info["fault_events"]`에 원인 `"wall"`(벽 충돌 마모) 또는 `"agent"`(로봇 접촉 마모)로 기록된다(분석은 `02_analyze_visualize.ipynb`).

**실물 근거와 가정의 경계.** 시뮬레이션 대상 로봇은 Interbotix LoCoBot(iRobot Create® 3 베이스 + WidowX-250 6DOF 팔)이다. 사양 조사 기록은 `docs/equipment/LoCoBot/README.md`에 있다(전원은 `SPEC_COMPUTER_POWER.md`, 베이스는 `SPEC_MOBILE_BASE_CREATE3.md`).

- 시간이 갈수록 고장 위험이 커진다는 **발상**은 실물 로봇의 전원이 유한하다는 데서 왔다. 문서에 따르면 Create 3 자체 배터리는 26 Wh(4S 리튬이온, 공칭 14.4 V, 12.0 V에서 0%, 10.8 V 이하에서 자동 차단)로 구동 모터와 Create 3 자체 센서만 맡고, NUC 컴퓨터·팔 서보·팬틸트·카메라·라이다는 별도의 MAXOAK K2 50,000 mAh 파워뱅크가 맡는다. Trossen 문서는 이 파워뱅크로 NUC과 주변기기가 "보통 사용 시 약 4시간" 동작한다고 적는다. 센싱·계산 계통이 꺼지면 정책도 센서도 멈추므로, 탐색 임무의 지속 시간을 먼저 제한하는 쪽은 구동 배터리가 아니라 이 파워뱅크일 가능성이 높다고 본다(이 판단은 해석이며 실측한 것이 아니다).
- 그러나 **`HAZARD_GROWTH`의 구체적인 값과 `WEAR_*` 네 값(증가량, 임계값)은 모두 검증되지 않은 모델링 가정이다.** iRobot은 Create 3 구동 모터의 토크·전류·기어비를 공개하지 않았고(`SPEC_MOBILE_BASE_CREATE3.md` §3), 모터 마모나 성능 저하 곡선도 공개된 것이 없다. 따라서 위 기본값은 제조사 사양에서 유도한 수치가 아니며, 실험 결과를 실물 수명이나 고장률로 해석하면 안 된다.

### 보상

| 필드 | 뜻 |
|---|---|
| `step_penalty` | 시간이 흐를 때마다 감점(빨리 끝내도록) |
| `progress_coef` | 목표 방향으로 진척한 거리에 비례한 보상(최단 경로 유도) |
| `collision_wall_penalty` | 벽 충돌 즉시 큰 감점. v2는 그 결정의 남은 이동을 중단해 멈추게 한다 |
| `collision_agent_penalty` | 에이전트끼리 충돌하면 양쪽에 감점 |
| `social_margin_bonus`, `social_margin_dist` | 이웃이 가까이 있어도 안전 거리를 지키면 보너스 |
| `free_cell_reward`, `individual_discovery_coef` | 내가 새로 밝힌 알 수 없던 셀 면적에 비례한 보상(동시 발견은 나눔) |
| `success_bonus` | 팀 전체가 목표 커버리지를 달성하면 모두에게 보너스 |

### 경로 계획법과 제어 기법 선택 (`EXECUTION_MODE="kinematic"`일 때 학습에 적용)

`EXECUTION_MODE="grid"`(기본)는 A* 경로를 따라 한 칸씩 이동하는 기존 방식이라 아래 선택이 학습에는 쓰이지 않는다. **`"kinematic"`이면 결정 하나를 전역 계획기 → 지역 계획기 → 안전 필터 → 제어기 → 로봇 동역학 순서로 실행**한다. 어느 쪽이든 8절과 9절의 미리보기는 고른 이름으로 동작한다.

## Cell 10 id=35b8f5c6 type=code execution=6

# ---- 장애 주입 ----
FAULT_PRESET = None          # None | 'none' | 'shutdown_light' | 'actuator_light' | 'collision' | 'mixed'
FAULT_OVERRIDES = None       # 프리셋 위에 얹을 세부값. 예: {'schedule': [[10, 3, 'shutdown']]}  (스텝 10에 3번 에이전트 셧다운)
                             #   또는 {'impact_threshold': 1.5, 'max_failed_fraction': 0.25}

# ---- 장애 원인 동역학(선택, 기본은 꺼짐. 위 설명 참고) ----
# 아래 값은 제조사 사양이 아니라 검증되지 않은 모델링 가정이다(docs/equipment/LoCoBot/README.md).
HAZARD_GROWTH = 0.0             # 0.0: 기존처럼 고정 확률 | 예: 1.0 -> 에피소드 마지막 스텝에서 무작위 고장 확률이 2배
                                #   (무작위 고장 확률이 0인 'none'/'collision' 프리셋에서는 효과 없음)
WEAR_ENABLED = False            # True: 벽·로봇 충돌마다 숨은 마모값을 쌓고, 임계값을 넘으면 고장 상태로 올린다
WEAR_PER_WALL_HIT = 0.1         # 벽 충돌 1회당 마모 증가량        (WEAR_ENABLED=True일 때만 쓰인다)
WEAR_PER_AGENT_HIT = 0.1        # 로봇끼리 접촉 1회당 마모 증가량  (WEAR_ENABLED=True일 때만 쓰인다)
WEAR_ACTUATOR_THRESHOLD = 0.5   # 누적 마모가 이 값 이상 -> ACTIVE에서 ACTUATOR_FAILED로
WEAR_SHUTDOWN_THRESHOLD = 1.0   # 누적 마모가 이 값 이상 -> 곧바로 SHUTDOWN (WEAR_ACTUATOR_THRESHOLD 이상이어야 함)

# 기본값(HAZARD_GROWTH=0.0, WEAR_ENABLED=False)이면 아무것도 더하지 않는다 -> train.py 명령이 예전과 똑같다.
# 값을 켜면 FAULT_OVERRIDES에 합쳐져 --fault-json으로 train.py에 넘어가고, 거기서 FaultConfig 필드로 들어간다.
_fault_dynamics = {}
if HAZARD_GROWTH:
    _fault_dynamics['hazard_growth'] = float(HAZARD_GROWTH)
if WEAR_ENABLED:
    _fault_dynamics.update(
        wear_enabled=True,
        wear_per_wall_hit=float(WEAR_PER_WALL_HIT), wear_per_agent_hit=float(WEAR_PER_AGENT_HIT),
        wear_actuator_threshold=float(WEAR_ACTUATOR_THRESHOLD), wear_shutdown_threshold=float(WEAR_SHUTDOWN_THRESHOLD),
    )
if _fault_dynamics:
    FAULT_OVERRIDES = {**_fault_dynamics, **(FAULT_OVERRIDES or {})}   # FAULT_OVERRIDES에 직접 적은 같은 키가 있으면 그 값이 우선
    # 값 범위(음수, 임계값 순서 등)를 여기서 미리 검사한다. train.py가 'none' 프리셋 위에 세부값을 얹는 방식과 같다.
    from sim2d.faults import FaultConfig
    from sim2d.presets import apply_overrides
    apply_overrides(FaultConfig(enabled=True), FAULT_OVERRIDES)
    print('장애 원인 동역학 켜짐:', _fault_dynamics)

# ---- 통신 ----
COMM_PRESET = None           # None | 'ideal' | 'mesh'
COMM_OVERRIDES = None        # 예: {'comm_range': 20}  (통신 가능 거리를 20셀로)

# ---- 보상 ----
REWARD_PRESET = None         # None | 'legacy'(기존) | 'v2'(벽·충돌 패널티, 안전 거리 보너스, 진척 보상 등)
REWARD_OVERRIDES = None      # 예: {'collision_wall_penalty': -1.5, 'step_penalty': -0.03, 'progress_coef': 0.03}

# ---- 실행 방식과 경로 계획법·제어기 (아래 이름은 1절의 목록에서 고른다) ----
EXECUTION_MODE = None        # None | 'grid'(A* 고정, 아래 선택은 학습에 미적용) | 'kinematic'(아래 선택이 학습에 적용)

# 전역 경로 계획: 시작점에서 목표점까지의 전체 경로
#   'astar'      최단 경로, 가장 빠름(기본)      'dijkstra'  A*와 같은 최단 경로
#   'flow_field' 같은 목표 다수일 때 유리(대규모) 'rrt'/'rrt_star' 무작위 표본 트리(큰 지도에서 느림)
#   'cbs'        여러 대의 충돌 없는 최적 경로(소수 에이전트 전용)
GLOBAL_PLANNER = None

# 지역 경로 계획: 경로를 따라가며 가까운 장애물·다른 로봇을 피할 속도 결정
#   'orca'(기본, 붐빌 때 권장)  'dwa'  'teb'(가장 무거움)  'apf'(막다른 곳에서 멈출 수 있음)
LOCAL_PLANNER = None

# 안전 필터: 충돌 직전이면 속도를 안전하게 고쳐 준다. 현재 'cbf' 하나뿐이다.
SAFETY_FILTER = None

# 저수준 제어기: 목표 속도를 내도록 가속도 명령을 계산
#   'pid'(기본, 가장 빠름) 'lqr' 'smc' 'mrac' 'mpc' 'wbc' 'dob'
#   'drl' 'gp' 'diffusion'  -> 학습된 가중치가 없는 구조 검증용(성능 우열을 주장할 수 없음)
CONTROLLER = None

## Cell 11 id=9de46365 type=markdown execution=None

## 5. PPO 하이퍼파라미터와 설정 확정

`None`이면 `train.py` 기본값을 쓴다(`total_updates` 기본은 **50000**으로 매우 크니 명시하는 편이 안전하다). **학습 파라미터는 실제로 학습을 돌리기 직전에 확정한다.** 아래 셀을 실행하면 모든 값을 모아 검사하고 요약을 보여 준다.

## Cell 12 id=32143a91 type=code execution=7

# ---- PPO(강화학습) 하이퍼파라미터 ----
TOTAL_UPDATES = 2000         # 총 업데이트 횟수. 1 update = 환경을 ROLLOUT_STEPS 스텝 굴려 모은 데이터로 정책 갱신 1회
ROLLOUT_STEPS = None         # update마다 모을 스텝 수(기본 128)
MINIBATCH_SIZE = None        # 정책 갱신 시 한 번에 쓰는 표본 수(기본 512). 메모리가 모자라면 줄인다
PPO_EPOCHS = None            # 모은 데이터를 몇 번 반복해 학습할지(기본 4)
HIDDEN_DIM = None            # 신경망 너비(기본 96, 8의 배수여야 함)
EVAL_INTERVAL = 25           # 몇 update마다 평가 에피소드를 돌릴지
NUM_EVAL_EPISODES = None     # 평가할 때 돌리는 에피소드 수(기본 5)
MAX_EPISODE_STEPS = None     # 에피소드 하나의 최대 스텝(기본 120)
SEED = None                  # 난수 시드(기본 7)
NO_CUDA = None               # True: GPU를 쓰지 않고 CPU로만. 다른 작업이 GPU를 쓰는 중이면 고려.
                             # (GPU를 숨기려고 CUDA_VISIBLE_DEVICES=-1을 쓰면 이 머신에서 크래시하니 쓰지 말 것)

# ---- 위의 모든 값을 하나의 설정 객체(settings)로 모은다 ----
# 값이 None인 항목은 빼고(=프리셋/기본값을 따름), 값을 적은 항목만 프리셋 위에 덮어쓴다.
_given = dict(
    num_agents=NUM_AGENTS, map_tiles=MAP_TILES, obs_mode=OBS_MODE, local_window=LOCAL_WINDOW, neighbor_obs=NEIGHBOR_OBS,
    knn_k=KNN_K, aux_obs=AUX_OBS, spawn_mode=SPAWN_MODE,
    fault_preset=FAULT_PRESET, fault_overrides=FAULT_OVERRIDES, comm_preset=COMM_PRESET, comm_overrides=COMM_OVERRIDES,
    reward_preset=REWARD_PRESET, reward_overrides=REWARD_OVERRIDES,
    execution_mode=EXECUTION_MODE, global_planner=GLOBAL_PLANNER, local_planner=LOCAL_PLANNER,
    safety_filter=SAFETY_FILTER, controller=CONTROLLER,
    total_updates=TOTAL_UPDATES, rollout_steps=ROLLOUT_STEPS, minibatch_size=MINIBATCH_SIZE, ppo_epochs=PPO_EPOCHS,
    hidden_dim=HIDDEN_DIM, eval_interval=EVAL_INTERVAL, num_eval_episodes=NUM_EVAL_EPISODES,
    max_episode_steps=MAX_EPISODE_STEPS, seed=SEED, no_cuda=NO_CUDA,
)
overrides = {k: v for k, v in _given.items() if v is not None}
settings = TrainSettings.from_preset(SCALE_PRESET, **overrides) if SCALE_PRESET else TrainSettings(**overrides)

# 검사: 에이전트 수 1~128, 이름 오타, 메모리 초과 등을 여기서 잡는다. 문제가 있으면 이유와 함께 ValueError로 멈춘다.
settings.validate()

print(settings.summary())          # 사람이 읽는 요약
print()
print('train.py', ' '.join(str(a) for a in settings.to_args()))   # 실제로 실행될 명령

# 확정된 설정을 파일로도 남긴다(나중에 어떤 설정으로 돌렸는지 확인용).
import json
nb.LOG_DIR.mkdir(parents=True, exist_ok=True)
(nb.LOG_DIR / 'last_settings.json').write_text(json.dumps(settings.to_dict(), indent=1, ensure_ascii=False), encoding='utf-8')

Saved output:

agents        : 4  (agent_001, agent_002, agent_003, agent_004)
map           : 5x5 tiles -> 246x146 cells
observation   : local (window 33), neighbours=knn, knn_k=8, aux_obs=True
action space  : 33 x 33 cells per agent
presets       : reward=v2, fault=none, comm=ideal
execution     : grid
rollout memory: ~0.01 GiB (1089 cells/agent, default steps)

train.py --num-agents 4 --map-tiles 5x5 --obs-mode local --neighbor-obs knn --knn-k 8 --reward-preset v2 --fault-preset none --comm-preset ideal --execution-mode grid --spawn-mode random --local-window 33 --aux-obs --total-updates 2000 --eval-interval 25


Saved output:

750

## Cell 13 id=641a8867 type=markdown execution=None

## 6. 지도 로딩 (시각화)

5절에서 확정한 `MAP_TILES`대로 지도를 만들어(불러와) 그린다. 이 단계는 지도만 다루며 에이전트나 학습은 관여하지 않는다.

- **짙은 회색**=벽, **밝은 회색**=로봇이 지나는 자유 공간이다. **타일 사이 통로도 자유 공간과 같은 색**이라 벽의 틈으로 보인다(통로를 주황색으로 강조하거나 타일 경계선을 그리려면 `SHOW_DOORS`, `SHOW_TILE_GRID`를 `True`로 한다).
- **벽 두께는 어디서나 1칸**이다. 이웃한 타일은 테두리 벽을 겹쳐 붙이지 않고 **한 겹을 공유**하므로 5x5 지도는 250x150이 아니라 **246x146**이다(타일 시작점 간격 49x29칸).
- 타일을 여러 장 붙이면 **세로 벽(좌우 타일 사이) 하나마다 통로 2개, 가로 벽(위아래 타일 사이) 하나마다 통로 3개**가 뚫리고(폭 2칸), 통로 **간격은 모든 이음매에서 같다**(무작위가 아니다: 세로 벽은 30칸을 3등분, 가로 벽은 50칸을 4등분한 자리). 모든 자유 공간이 서로 연결(연결 성분 1개)되며, 가장 바깥은 항상 벽이다. 아래 출력의 요약에서 확인할 수 있다.

## Cell 14 id=55c113b4 type=code execution=8

MAP_SEED = 0                 # 같은 시드면 항상 같은 지도. 통로 위치(와 뒤집기)를 바꾸려면 다른 값
MAP_CONFIG = None            # 통로 규칙을 바꾸려면 dict로. 예: {'doors_vertical_seam': 3, 'doors_horizontal_seam': 4, 'door_width': 3}
                             #   door_layout: 'even'=통로를 균등 간격으로, 모든 이음매에 같은 위치(기본) | 'random'=시드로 무작위 배치
                             #   doors_vertical_seam: 세로 벽(좌우 타일 사이) 하나에 뚫는 통로 수(최소 2, 기본 2)
                             #   doors_horizontal_seam: 가로 벽(위아래 타일 사이) 하나에 뚫는 통로 수(최소 2, 기본 3) / door_width: 통로 폭(셀, 기본 2)
                             #   tile_transform: 'none'=같은 타일 복제, 'flip'=타일마다 좌우·상하를 무작위로 뒤집어 붙임
SHOW_TILE_GRID = False       # True: 타일 경계선(파란 점선)을 벽 한가운데에 긋는다
SHOW_DOORS = False           # True: 통로 셀을 주황색으로 강조한다(False면 자유 공간과 같은 색)

# 지도 만들기: settings.map_tiles(가로x세로 타일 수)에 맞는 지도를 돌려준다.
map_scene = viz.load_map(settings, seed=MAP_SEED, map_config=MAP_CONFIG)

# 요약 출력: 크기, 자유 셀 비율, 연결 성분 수(1이어야 정상), 외곽벽, 세로 벽·가로 벽 하나당 통로 수
for key, value in map_scene.summary.items():
    print(f'{key}: {value}')

# 그림 그리기
fig, ax = viz.plot_map(map_scene, show_tile_grid=SHOW_TILE_GRID, show_doors=SHOW_DOORS)
plt.show()

Saved output:

지도 크기(가로x세로): 246x146
타일 수: 5x5
자유 셀 비율: 0.866
연결 성분 수(1이면 모든 자유 셀이 서로 갈 수 있음): 1
외곽벽 이상 없음: True
이음매 수: 40
세로 벽 하나당 통로 수(최소/최대): (2, 2)
가로 벽 하나당 통로 수(최소/최대): (3, 3)


Saved output:

<Figure size 1400x900 with 1 Axes>

## Cell 15 id=d1aa37e5 type=markdown execution=None

## 7. 에이전트 불러오기 (시각화)

`NUM_AGENTS`(또는 `SCALE_PRESET`)로 정한 **개수만큼** 에이전트를 지도 위에 배치한다. 학습에 쓰이는 것과 **똑같은 환경**을 만들어 reset한 결과이므로, 여기서 보이는 시작 위치가 곧 학습 에피소드의 시작 위치다.

- 에이전트마다 **서로 다른 색**이고 원 안에 **번호(1부터)** 가 적힌다. 16대 이하이면 오른쪽 범례에 전체 ID(`agent_001` …)도 나온다.
- 고장 상태가 있으면 표시된다: 구동부 고장=빨간 네모 테두리, 완전 고장=빨간 X (에피소드 시작 시점에는 보통 모두 정상).
- 대수가 많아 번호가 작으면 `ZOOM`으로 확대해서 본다.

**시작 위치 규칙(`SPAWN_MODE`).** 아래는 코드 검토와 시험으로 확인한 내용이다(지도 1x1부터 7x7까지, 지도 시드 여러 개, 에이전트 1~128대, 2만 회 넘는 스폰).

- 두 모드 모두 **벽 셀, 지도 밖, 바깥 테두리에서 시작하지 않고**, 두 에이전트가 같은 셀에서 시작하지도 않는다. 모든 시작 셀은 같은 자유 영역에 있다(고립된 곳 없음).
- `'random'`: 자유 셀에서 겹치지 않게 무작위로 고른다. 같은 `AGENT_SEED`면 같은 위치다.
- `'clustered'`: 지도 중앙에서 가까운 자유 셀부터 채운다. **타일 수가 짝수(예: 2x2)이면 지도 중앙이 타일 사이 벽 위라서 시작 위치가 여러 타일로 갈라진다.** 모여서 시작하려면 홀수(1x1, 3x3, 5x5)를 쓴다.
- `'clustered'`에서 중앙과 같은 거리인 셀이 여럿일 때 어느 것을 고를지는 numpy 버전과 CPU에 따라 달라질 수 있다. 다른 컴퓨터에서는 시작 위치가 조금 다를 수 있다.
- `SPAWN_MODE`에 다른 문자열을 쓰면 5절의 설정 확정에서 오류가 난다.

## Cell 16 id=75376c91 type=code execution=9

AGENT_SEED = 0               # 같은 시드면 같은 위치에 배치된다. 다른 배치를 보려면 값을 바꾼다
SHOW_KNOWN = True            # True: 시작 시 라이다로 이미 알게 된 영역을 연한 하늘색으로 칠한다
SHOW_AGENT_IDS = True        # True: 원 안에 번호를 적는다
ZOOM = None                  # None: 지도 전체 / (x0, x1, y0, y1): 그 범위만 확대. 예: (0, 60, 0, 40)

# 에이전트 불러오기: 환경을 만들고 reset해서 시작 위치·색·ID를 얻는다(처음에는 Numba 컴파일로 몇 초 걸린다).
agent_scene = viz.load_agents(settings, seed=AGENT_SEED)

print(f'에이전트 {len(agent_scene.agent_ids)}대 배치 완료')
print(viz.agent_table(agent_scene))     # 번호, ID, 시작 셀, 색을 표로 확인

# 그림 그리기: 지도 위에 색깔 원 + 번호
fig, ax = viz.plot_agents(agent_scene, show_known=SHOW_KNOWN, show_ids=SHOW_AGENT_IDS, zoom=ZOOM)
plt.show()

Saved output:

에이전트 4대 배치 완료
번호  ID         시작 셀(x, y)   색
   1  agent_001  (171,  39)  #1f77b4
   2  agent_002  (191,  74)  #ff7f0e
   3  agent_003  (  8, 124)  #2ca02c
   4  agent_004  (174,  92)  #d62728


Saved output:

<Figure size 1400x900 with 1 Axes>

## Cell 17 id=ceb7131a type=markdown execution=None

## 8. 경로 계획법 미리보기 (전역 계획기 선택 확인)

4절의 `GLOBAL_PLANNER`(비어 있으면 `astar`)로 **7절의 에이전트 한 대**가 목표점까지 갈 경로를 계획해 그려 본다. 계획기마다 경로 모양, 길이, 계산 시간이 어떻게 다른지 비교하려면 `GLOBAL_PLANNER`를 바꿔 이 셀만 다시 실행한다.

- 이 그림은 **미리보기**다. 학습에서 이 계획기가 실제로 쓰이는 것은 `EXECUTION_MODE='kinematic'`일 때다.
- `rrt`, `rrt_star`는 큰 지도에서 반복 횟수가 모자라 실패할 수 있다. 그때는 `PLANNER_KWARGS={'max_iter': 20000}`처럼 늘린다.

## Cell 18 id=efafe7dd type=code execution=10

PREVIEW_AGENT = 1            # 경로를 계획할 에이전트 번호(1부터). 이 에이전트의 시작 위치가 출발점이 된다
PREVIEW_GOAL = None          # 목표 셀 (x, y). None이면 출발점에서 가장 먼 자유 셀을 목표로 잡는다(경로가 가장 길어지는 예)
PLANNER_KWARGS = None        # 계획기 옵션. 예: {'max_iter': 20000}(RRT), {'connectivity': 8}(A*의 8방향 이동)

planner_name = settings.global_planner              # 4절에서 고른 전역 계획기(기본 astar)
start = tuple(int(v) for v in agent_scene.positions[PREVIEW_AGENT - 1])

# 핵심: 고른 계획기가 (시작, 목표, 지도)로 경로를 만든다. 그림의 빨간 선이 그 경로다.
fig, ax, path = viz.preview_global_planner(
    planner_name, agent_scene.gt_map, start=start, goal=PREVIEW_GOAL,
    tiles=agent_scene.tiles, planner_kwargs=PLANNER_KWARGS)
plt.show()
# path.points: 경로 점들(x, y) / path.success: 성공 여부 / path.cost: 이동 비용

Saved output:

[astar] 성공 | 경로 점 276개 | 유클리드 길이 275.0 | 이동 비용 275.0 | 계산 시간 14.0 ms


Saved output:

<Figure size 1400x900 with 1 Axes>

## Cell 19 id=182b3c0a type=markdown execution=None

## 9. 제어 기법 미리보기 (저수준 제어기 선택 확인)

4절의 `CONTROLLER`(비어 있으면 `pid`)가 **목표 속도**를 얼마나 잘 따라가는지 폐루프로 시뮬레이션해 그린다. 로봇을 (vx, vy, 회전속도) 세 축의 속도를 갖는 물체로 보고, 제어기가 가속도 명령을 내면 속도가 바뀌는 과정이다. 제어기마다 응답이 다르니 `CONTROLLER`를 바꿔 이 셀만 다시 실행해 비교한다.

- 왼쪽 그림: 목표(점선)와 실제 속도, 가운데: 제어 입력(가속도 명령), 오른쪽: 오차(0.05 아래로 내려가면 수렴).
- **모델 오차나 외란을 주면 제어기 차이가 드러난다.** 예) `PLANT_GAIN=0.5`(구동기 힘이 절반)에서 `mrac`(적응), `DISTURBANCE=(0.5, -0.3, 0)`에서 `dob`(외란 관측기)와 `pid`를 비교해 본다.

## Cell 20 id=8a6b2002 type=code execution=11

PREVIEW_TARGET = (1.0, 0.0, 0.5)   # 목표 속도 (vx, vy, 회전속도). 단위: 셀/초, 라디안/초
PREVIEW_SECONDS = 3.0              # 시뮬레이션 시간(초)
PLANT_GAIN = 1.0                   # 실제 구동기 이득. 1.0=제어기가 아는 모델과 같음 / 0.5=실제 힘이 절반(모델 오차)
DISTURBANCE = (0.0, 0.0, 0.0)      # 계속 가해지는 외란 가속도 (ax, ay, alpha). 예: (0.5, -0.3, 0.0)
CONTROLLER_KWARGS = None           # 제어기 옵션(이득 등). 대부분 None으로 둔다

controller_name = settings.controller               # 4절에서 고른 제어기(기본 pid)

# 핵심: 고른 제어기가 (목표 속도, 현재 속도)로 가속도 명령을 만들고, 로봇 동역학이 그 명령으로 속도를 갱신한다.
fig, axes, summary = viz.preview_controller(
    controller_name, target=PREVIEW_TARGET, duration=PREVIEW_SECONDS,
    plant_gain=PLANT_GAIN, disturbance=DISTURBANCE, controller_kwargs=CONTROLLER_KWARGS)
plt.show()
print(summary)     # 최종 오차, 정착 시간, 최대 제어 입력, 스텝당 계산 시간

Saved output:

[pid] 최종 오차 0.0056 | 정착 시간 1.60초 | 최대 제어 입력 5.30 | 스텝당 0.522 ms (플랜트 이득 1.0, 외란 (0.0, 0.0, 0.0))


Saved output:

<Figure size 1400x360 with 3 Axes>

Saved output:

{'최종 오차': 0.005616554737120414, '정착 시간(오차<0.05, 초)': 1.6, '최대 제어 입력': 5.3, '스텝당 계산 시간(ms)': 0.522}


## Cell 21 id=1718f5e0 type=markdown execution=None

## 10. 처리 속도 벤치마크 (4 / 16 / 64 / 128대)

환경 스텝 속도(step/s, agent-step/s)와 단계별 소요 시간을 잰다. 학습이 아니라 무작위 유효 행동으로 환경만 굴린다. `RUN_BENCH = True`일 때만 실행한다. `map` 관측은 메모리 때문에 64대까지만 잰다. 수치는 이 머신의 그 시점 부하에 따라 달라진다.

## Cell 22 id=9d0537e7 type=code execution=12

BENCH_AGENTS = (4, 16, 64, 128)   # 측정할 에이전트 수들
BENCH_STEPS = 30                  # 각 설정마다 굴릴 스텝 수(앞의 3스텝은 준비 운동으로 제외)
BENCH_EXECUTION = 'grid'          # 'grid' | 'kinematic'

bench_json = nb.LOG_DIR / 'bench_latest.json'   # 결과를 파일로도 저장
rc = nb.run_streaming(
    [nb.PYTHON, '-u', 'scripts/bench_env_fps.py', '--agents', *BENCH_AGENTS, '--map-tiles', '5x5',
     '--obs-modes', 'map', 'local', '--steps', BENCH_STEPS, '--execution-mode', BENCH_EXECUTION, '--json', bench_json],
    'bench_env_fps', dry_run=not RUN_BENCH)     # RUN_BENCH가 False면 명령만 출력한다

Saved output:

$ c:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe -u scripts/bench_env_fps.py --agents 4 16 64 128 --map-tiles 5x5 --obs-modes map local --steps 30 --execution-mode grid --json C:\AIMLAB\projects\MA-SLAM-Goal-Selection\runs\active_exploration\notebook_logs\bench_latest.json
log: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\runs\active_exploration\notebook_logs\bench_env_fps_20260929_144521.log
(dry run - not started)


## Cell 23 id=4c033911 type=markdown execution=None

## 11. 체크포인트 보호와 2 update 스모크

`train.py`는 체크포인트를 `checkpoints/best_masked_ippo_frontier.pth`, `last_masked_ippo_frontier.pth`라는 **고정 이름**으로 저장하므로 새 학습이 기존 파일을 덮어쓴다. 그래서 스모크나 학습을 실제로 돌리기 전에 `checkpoints/backups/<시각>/`로 복사한다.

스모크(`RUN_SMOKE = True`)는 5절의 설정을 그대로 두고 크기만 줄여(2 update, 롤아웃 8스텝, 미니배치 16, 에피소드 30스텝) 환경·모델·PPO·저장 경로가 끝까지 도는지만 확인한다. **성능 지표가 아니다.**

## Cell 24 id=dfe228e1 type=code execution=13

# 스모크나 학습을 실제로 돌릴 때만 진짜로 복사한다(아니면 '복사할 파일'만 출력).
will_write = RUN_SMOKE or not DRY_RUN
backup_dir = nb.backup_checkpoints(BACKUP_CHECKPOINTS, dry_run=not will_write)

smoke = settings.smoke().validate()      # settings를 복사해 크기만 줄인 스모크용 설정
smoke_started = time.time()
rc = nb.run_streaming([nb.PYTHON, '-u', 'train.py', *smoke.to_args()], 'smoke_2_update',
                      live_plot=nb.make_metrics_plot(smoke_started), dry_run=not RUN_SMOKE)
if RUN_SMOKE and rc == 0:
    nb.summarize_run(smoke_started)      # 마지막 학습·평가 행과 체크포인트 요약

Saved output:

checkpoint backup: copy best_masked_ippo_frontier.pth -> checkpoints\backups\20260929_144527/
checkpoint backup: copy last_masked_ippo_frontier.pth -> checkpoints\backups\20260929_144527/
$ c:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe -u train.py --num-agents 4 --map-tiles 5x5 --obs-mode local --neighbor-obs knn --knn-k 8 --reward-preset v2 --fault-preset none --comm-preset ideal --execution-mode grid --spawn-mode random --local-window 33 --aux-obs --total-updates 2 --rollout-steps 8 --minibatch-size 16 --ppo-epochs 1 --eval-interval 1 --num-eval-episodes 1 --max-episode-steps 30
log: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\runs\active_exploration\notebook_logs\smoke_2_update_20260929_144527.log
(dry run - not started)


## Cell 25 id=1b1731fa type=markdown execution=None

## 12. 학습 실행

`DRY_RUN = False`로 바꾸고 이 셀을 실행하면 학습이 시작된다. 출력은 실시간으로 흐르고 학습 곡선(coverage, reward)은 20초마다 아래에서 갱신된다. **셀을 중단(Interrupt)하면 학습 프로세스도 종료된다.** 시작 전에 5절의 명령과 메모리 추정을 다시 확인한다. 로그는 `runs/active_exploration/notebook_logs/`에도 저장된다.

## Cell 26 id=90f92e25 type=code execution=17

# 학습을 아예 시작하지 않으려면(예: 14절의 캠페인/그리드 실행을 대신 쓸 때) 아래 한 줄을 주석 처리한다.
# 이 노트북 안에서 학습을 시작하는 경로는 이 줄과 14절, 단 둘뿐이다 -- 두 경로를 동시에 켜 두지 않는다
# (둘 다 train.py를 실행하므로, 같은 checkpoints/best_*.pth/last_*.pth를 두고 서로 덮어쓴다).
rc, started = nb.start_training(settings, dry_run=DRY_RUN)


Saved output:

$ c:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe -u train.py --num-agents 4 --map-tiles 5x5 --obs-mode local --neighbor-obs knn --knn-k 8 --reward-preset v2 --fault-preset none --comm-preset ideal --execution-mode grid --spawn-mode random --local-window 33 --aux-obs --total-updates 2000 --eval-interval 25
log: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\runs\active_exploration\notebook_logs\train_2d_ippo_20260929_162716.log
2026-09-29 16:27:19,121 [INFO] === Masked Frontier IPPO for Decentralized Active SLAM ===
2026-09-29 16:27:19,121 [INFO] {
  "num_agents": 4,
  "map_width": 246,
  "map_height": 146,
  "max_episode_steps": 120,
  "target_coverage": 0.95,
  "spawn_mode": "random",
  "total_updates": 2000,
  "rollout_steps": 128,
  "ppo_epochs": 4,
  "minibatch_size": 512,
  "gamma": 0.99,
  "gae_lambda": 0.95,
  "clip_coef": 0.2,
  "value_clip_coef": 0.2,
  "value_loss_coef": 0.5,
  "entropy_coef_start": 0.03,
  "entropy_coef_end": 0.006,
  "lr": 0.0003,
  "max_grad_norm": 0.5,
  "target_kl": 0.035,
  "hidden_dim": 96,
  "eval_interval": 25,
  "num_eval_episodes": 5,
  "seed": 7,
  "cuda": true,
  "run_name": "masked_ippo_frontier",
  "map_tiles_x": 5,
  "map_tiles_y": 5,
  "obs_mode": "local",
  "local_window": 33,
  "neighbor_obs": "knn",
  "knn_k": 8,
  "aux_obs": true,
  "reward_preset": "v2",
  "fault_preset": "none",
  "comm_preset": "ideal",
  "reward_json": null,
  "fault_json": null,
  "comm_json": null,
  "execution_mode": "grid",
  "global_planner": "astar",
  "local_planner": "orca",
  "safety_filter": "cbf",
  "controller": "pid",
  "robot_limits_json": null,
  "relay_policy": "none"
}
2026-09-29 16:27:19,122 [INFO] device=cuda
2026-09-29 16:27:19,122 [INFO] run_dir=runs\masked_ippo_frontier_20260929_162719
2026-09-29 16:27:19,416 [INFO] configuration summary
agents        : 4 (agent_001 .. agent_004)
map           : 246x146 cells, tiles 5x5
observation   : local (window 33), neighbours=knn, knn_k=8, aux_dim=46
policy input  : 33x33, action grid 33x33, aux_dim=46
presets       : reward=v2, fault=none, comm=ideal, relay=none
execution     : grid
rollout memory: ~11.27 MiB for 128 steps (obs 10.63 MiB, masks 544.50 KiB, aux 92.00 KiB); ppo_update peaks at about 2x the observations
2026-09-29 16:27:30,749 [INFO] Train | Upd    5/2000 | epR 78.34 | cov 0.077 | newFree 2393 | invalid  0 | coll 12 | pi -0.0004 | vf 54.1046 | ent 5.172 | kl 0.0000 | clip 0.000 | lr 2.99e-04 | act 1.00


Saved output:

<Figure size 1100x320 with 2 Axes>

Saved output:

2026-09-29 16:27:38,446 [INFO] Train | Upd   10/2000 | epR 92.04 | cov 0.088 | newFree 2447 | invalid  0 | coll  0 | pi -0.0004 | vf 42.6507 | ent 5.062 | kl 0.0003 | clip 0.000 | lr 2.99e-04 | act 1.00
2026-09-29 16:27:46,243 [INFO] Train | Upd   15/2000 | epR 127.65 | cov 0.118 | newFree 6167 | invalid  0 | coll  0 | pi -0.0098 | vf 345.9042 | ent 4.744 | kl 0.0067 | clip 0.105 | lr 2.98e-04 | act 1.00
2026-09-29 16:27:53,960 [INFO] Train | Upd   20/2000 | epR 170.78 | cov 0.154 | newFree 7212 | invalid  0 | coll  2 | pi -0.0048 | vf 416.6069 | ent 4.238 | kl 0.0016 | clip 0.009 | lr 2.97e-04 | act 1.00
2026-09-29 16:28:01,701 [INFO] Train | Upd   25/2000 | epR 202.20 | cov 0.181 | newFree 5221 | invalid  0 | coll 10 | pi 0.0026 | vf 227.3993 | ent 3.948 | kl 0.0014 | clip 0.005 | lr 2.96e-04 | act 1.00
2026-09-29 16:28:04,968 [INFO] Eval  | Upd   25 | reward 103.89 | coverage 0.119 | steps 120.0 | invalid 0.0 | coll 142.8
2026-09-29 16:28:04,985 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.119 reward 103.89 ***
2026-09-29 16:28:12,585 [INFO] Train | Upd   30/2000 | epR 204.69 | cov 0.185 | newFree 6324 | invalid  0 | coll  4 | pi -0.0019 | vf 452.1267 | ent 3.884 | kl 0.0008 | clip 0.000 | lr 2.96e-04 | act 1.00
2026-09-29 16:28:20,467 [INFO] Train | Upd   35/2000 | epR 184.42 | cov 0.167 | newFree 5566 | invalid  0 | coll  6 | pi -0.0012 | vf 216.8343 | ent 3.912 | kl 0.0008 | clip 0.001 | lr 2.95e-04 | act 1.00
2026-09-29 16:28:28,226 [INFO] Train | Upd   40/2000 | epR 176.68 | cov 0.160 | newFree 6360 | invalid  0 | coll 10 | pi -0.0001 | vf 356.5706 | ent 4.124 | kl 0.0004 | clip 0.000 | lr 2.94e-04 | act 1.00
2026-09-29 16:28:35,834 [INFO] Train | Upd   45/2000 | epR 209.89 | cov 0.188 | newFree 7339 | invalid  0 | coll  0 | pi -0.0026 | vf 375.3651 | ent 4.051 | kl 0.0026 | clip 0.032 | lr 2.93e-04 | act 1.00
2026-09-29 16:28:43,329 [INFO] Train | Upd   50/2000 | epR 214.88 | cov 0.192 | newFree 5371 | invalid  0 | coll  0 | pi -0.0005 | vf 131.7031 | ent 4.279 | kl 0.0009 | clip 0.001 | lr 2.93e-04 | act 1.00
2026-09-29 16:28:46,202 [INFO] Eval  | Upd   50 | reward 123.74 | coverage 0.125 | steps 120.0 | invalid 0.0 | coll 68.0
2026-09-29 16:28:46,213 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.125 reward 123.74 ***
2026-09-29 16:28:53,956 [INFO] Train | Upd   55/2000 | epR 211.20 | cov 0.188 | newFree 6274 | invalid  0 | coll  0 | pi -0.0010 | vf 311.8300 | ent 4.189 | kl 0.0023 | clip 0.015 | lr 2.92e-04 | act 1.00
2026-09-29 16:29:01,436 [INFO] Train | Upd   60/2000 | epR 218.84 | cov 0.194 | newFree 5993 | invalid  0 | coll  0 | pi -0.0004 | vf 220.0160 | ent 4.313 | kl 0.0012 | clip 0.006 | lr 2.91e-04 | act 1.00
2026-09-29 16:29:08,926 [INFO] Train | Upd   65/2000 | epR 195.75 | cov 0.174 | newFree 4726 | invalid  0 | coll  0 | pi 0.0023 | vf 78.8678 | ent 4.346 | kl 0.0034 | clip 0.042 | lr 2.90e-04 | act 1.00
2026-09-29 16:29:16,994 [INFO] Train | Upd   70/2000 | epR 185.07 | cov 0.165 | newFree 5437 | invalid  0 | coll  0 | pi 0.0019 | vf 111.1337 | ent 4.453 | kl 0.0015 | clip 0.008 | lr 2.90e-04 | act 1.00
2026-09-29 16:29:24,748 [INFO] Train | Upd   75/2000 | epR 206.45 | cov 0.184 | newFree 8199 | invalid  0 | coll  3 | pi -0.0010 | vf 383.7391 | ent 4.161 | kl 0.0021 | clip 0.019 | lr 2.89e-04 | act 1.00
2026-09-29 16:29:27,985 [INFO] Eval  | Upd   75 | reward 143.57 | coverage 0.143 | steps 120.0 | invalid 0.0 | coll 94.8
2026-09-29 16:29:27,997 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.143 reward 143.57 ***
2026-09-29 16:29:35,950 [INFO] Train | Upd   80/2000 | epR 215.96 | cov 0.192 | newFree 5643 | invalid  0 | coll  0 | pi -0.0028 | vf 96.6518 | ent 4.237 | kl 0.0009 | clip 0.002 | lr 2.88e-04 | act 1.00
2026-09-29 16:29:44,067 [INFO] Train | Upd   85/2000 | epR 219.37 | cov 0.195 | newFree 6261 | invalid  0 | coll 14 | pi 0.0015 | vf 239.2372 | ent 4.341 | kl 0.0007 | clip 0.001 | lr 2.87e-04 | act 1.00
2026-09-29 16:29:51,728 [INFO] Train | Upd   90/2000 | epR 241.52 | cov 0.214 | newFree 7183 | invalid  0 | coll  0 | pi -0.0014 | vf 320.9010 | ent 4.281 | kl 0.0005 | clip 0.000 | lr 2.87e-04 | act 1.00
2026-09-29 16:29:59,205 [INFO] Train | Upd   95/2000 | epR 233.14 | cov 0.207 | newFree 6621 | invalid  0 | coll  8 | pi -0.0006 | vf 172.2165 | ent 4.180 | kl 0.0002 | clip 0.000 | lr 2.86e-04 | act 1.00
2026-09-29 16:30:06,822 [INFO] Train | Upd  100/2000 | epR 233.83 | cov 0.207 | newFree 6000 | invalid  0 | coll  0 | pi 0.0041 | vf 141.9104 | ent 4.232 | kl 0.0031 | clip 0.027 | lr 2.85e-04 | act 1.00
2026-09-29 16:30:09,717 [INFO] Eval  | Upd  100 | reward 159.50 | coverage 0.159 | steps 120.0 | invalid 0.0 | coll 136.2
2026-09-29 16:30:09,728 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.159 reward 159.50 ***
2026-09-29 16:30:17,520 [INFO] Train | Upd  105/2000 | epR 224.36 | cov 0.200 | newFree 5805 | invalid  0 | coll 14 | pi -0.0025 | vf 147.6569 | ent 4.437 | kl 0.0029 | clip 0.030 | lr 2.84e-04 | act 1.00
2026-09-29 16:30:25,320 [INFO] Train | Upd  110/2000 | epR 230.75 | cov 0.205 | newFree 7586 | invalid  0 | coll  4 | pi -0.0007 | vf 357.9910 | ent 4.129 | kl 0.0006 | clip 0.002 | lr 2.84e-04 | act 1.00
2026-09-29 16:30:33,059 [INFO] Train | Upd  115/2000 | epR 245.58 | cov 0.217 | newFree 8641 | invalid  0 | coll  0 | pi -0.0004 | vf 379.5254 | ent 3.961 | kl 0.0017 | clip 0.012 | lr 2.83e-04 | act 1.00
2026-09-29 16:30:40,595 [INFO] Train | Upd  120/2000 | epR 256.89 | cov 0.227 | newFree 8653 | invalid  0 | coll  0 | pi -0.0009 | vf 321.6367 | ent 4.056 | kl 0.0004 | clip 0.000 | lr 2.82e-04 | act 1.00
2026-09-29 16:30:48,249 [INFO] Train | Upd  125/2000 | epR 242.82 | cov 0.214 | newFree 7026 | invalid  0 | coll  8 | pi -0.0025 | vf 137.3153 | ent 4.185 | kl 0.0015 | clip 0.010 | lr 2.81e-04 | act 1.00
2026-09-29 16:30:51,278 [INFO] Eval  | Upd  125 | reward 171.88 | coverage 0.163 | steps 120.0 | invalid 0.0 | coll 6.4
2026-09-29 16:30:51,289 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.163 reward 171.88 ***
2026-09-29 16:30:59,676 [INFO] Train | Upd  130/2000 | epR 244.67 | cov 0.216 | newFree 7588 | invalid  0 | coll  0 | pi -0.0012 | vf 219.9736 | ent 4.089 | kl 0.0005 | clip 0.001 | lr 2.81e-04 | act 1.00
2026-09-29 16:31:07,969 [INFO] Train | Upd  135/2000 | epR 269.68 | cov 0.237 | newFree 6622 | invalid  0 | coll  0 | pi 0.0020 | vf 204.7296 | ent 4.270 | kl 0.0021 | clip 0.021 | lr 2.80e-04 | act 1.00
2026-09-29 16:31:17,567 [INFO] Train | Upd  140/2000 | epR 230.97 | cov 0.204 | newFree 4935 | invalid  0 | coll  4 | pi -0.0017 | vf 93.8278 | ent 4.203 | kl 0.0011 | clip 0.003 | lr 2.79e-04 | act 1.00
2026-09-29 16:31:26,968 [INFO] Train | Upd  145/2000 | epR 206.76 | cov 0.184 | newFree 5915 | invalid  0 | coll  0 | pi 0.0011 | vf 213.4669 | ent 4.401 | kl 0.0041 | clip 0.045 | lr 2.78e-04 | act 1.00
2026-09-29 16:31:35,658 [INFO] Train | Upd  150/2000 | epR 228.38 | cov 0.202 | newFree 5563 | invalid  0 | coll  4 | pi 0.0006 | vf 125.9428 | ent 4.277 | kl 0.0015 | clip 0.007 | lr 2.78e-04 | act 1.00
2026-09-29 16:31:39,065 [INFO] Eval  | Upd  150 | reward 178.44 | coverage 0.172 | steps 120.0 | invalid 0.0 | coll 94.0
2026-09-29 16:31:39,078 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.172 reward 178.44 ***
2026-09-29 16:31:47,895 [INFO] Train | Upd  155/2000 | epR 244.14 | cov 0.216 | newFree 7433 | invalid  0 | coll  2 | pi 0.0011 | vf 242.8544 | ent 4.160 | kl 0.0007 | clip 0.002 | lr 2.77e-04 | act 1.00
2026-09-29 16:31:56,517 [INFO] Train | Upd  160/2000 | epR 227.46 | cov 0.202 | newFree 6400 | invalid  0 | coll  4 | pi -0.0012 | vf 182.1738 | ent 4.170 | kl 0.0008 | clip 0.002 | lr 2.76e-04 | act 1.00
2026-09-29 16:32:05,198 [INFO] Train | Upd  165/2000 | epR 246.95 | cov 0.219 | newFree 6803 | invalid  0 | coll  4 | pi 0.0016 | vf 198.7446 | ent 4.155 | kl 0.0009 | clip 0.004 | lr 2.75e-04 | act 1.00
2026-09-29 16:32:13,765 [INFO] Train | Upd  170/2000 | epR 256.33 | cov 0.226 | newFree 6970 | invalid  0 | coll  0 | pi 0.0004 | vf 236.1028 | ent 4.225 | kl 0.0011 | clip 0.004 | lr 2.75e-04 | act 1.00
2026-09-29 16:32:22,556 [INFO] Train | Upd  175/2000 | epR 235.32 | cov 0.208 | newFree 7368 | invalid  0 | coll  0 | pi -0.0005 | vf 323.0567 | ent 4.069 | kl 0.0011 | clip 0.005 | lr 2.74e-04 | act 1.00
2026-09-29 16:32:25,661 [INFO] Eval  | Upd  175 | reward 141.63 | coverage 0.150 | steps 120.0 | invalid 0.0 | coll 152.4
2026-09-29 16:32:33,953 [INFO] Train | Upd  180/2000 | epR 233.17 | cov 0.207 | newFree 5831 | invalid  0 | coll 12 | pi 0.0017 | vf 178.7127 | ent 4.247 | kl 0.0015 | clip 0.012 | lr 2.73e-04 | act 1.00
2026-09-29 16:32:41,874 [INFO] Train | Upd  185/2000 | epR 231.86 | cov 0.206 | newFree 7218 | invalid  0 | coll  6 | pi -0.0011 | vf 176.5923 | ent 4.141 | kl 0.0004 | clip 0.000 | lr 2.72e-04 | act 1.00
2026-09-29 16:32:50,090 [INFO] Train | Upd  190/2000 | epR 230.71 | cov 0.204 | newFree 7194 | invalid  0 | coll  2 | pi 0.0009 | vf 258.8795 | ent 4.098 | kl 0.0005 | clip 0.001 | lr 2.72e-04 | act 1.00
2026-09-29 16:32:58,189 [INFO] Train | Upd  195/2000 | epR 231.30 | cov 0.205 | newFree 6810 | invalid  0 | coll 14 | pi -0.0008 | vf 216.9192 | ent 4.050 | kl 0.0010 | clip 0.003 | lr 2.71e-04 | act 1.00
2026-09-29 16:33:06,447 [INFO] Train | Upd  200/2000 | epR 261.94 | cov 0.232 | newFree 7883 | invalid  0 | coll  2 | pi 0.0003 | vf 236.6914 | ent 3.971 | kl 0.0004 | clip 0.001 | lr 2.70e-04 | act 1.00
2026-09-29 16:33:09,565 [INFO] Eval  | Upd  200 | reward 151.65 | coverage 0.167 | steps 120.0 | invalid 0.0 | coll 255.6
2026-09-29 16:33:17,593 [INFO] Train | Upd  205/2000 | epR 260.89 | cov 0.231 | newFree 5998 | invalid  0 | coll  2 | pi -0.0012 | vf 109.9716 | ent 4.136 | kl 0.0010 | clip 0.006 | lr 2.69e-04 | act 1.00
2026-09-29 16:33:25,443 [INFO] Train | Upd  210/2000 | epR 232.18 | cov 0.206 | newFree 7269 | invalid  0 | coll  4 | pi -0.0014 | vf 283.0644 | ent 4.028 | kl 0.0009 | clip 0.001 | lr 2.69e-04 | act 1.00
2026-09-29 16:33:33,088 [INFO] Train | Upd  215/2000 | epR 259.26 | cov 0.229 | newFree 7435 | invalid  0 | coll  0 | pi 0.0013 | vf 158.0028 | ent 3.978 | kl 0.0002 | clip 0.000 | lr 2.68e-04 | act 1.00
2026-09-29 16:33:41,360 [INFO] Train | Upd  220/2000 | epR 291.03 | cov 0.256 | newFree 6825 | invalid  0 | coll  4 | pi 0.0009 | vf 140.4401 | ent 4.064 | kl 0.0011 | clip 0.002 | lr 2.67e-04 | act 1.00
2026-09-29 16:33:49,262 [INFO] Train | Upd  225/2000 | epR 274.72 | cov 0.242 | newFree 6681 | invalid  0 | coll  2 | pi -0.0001 | vf 221.0401 | ent 3.996 | kl 0.0005 | clip 0.000 | lr 2.66e-04 | act 1.00
2026-09-29 16:33:52,260 [INFO] Eval  | Upd  225 | reward 171.04 | coverage 0.169 | steps 120.0 | invalid 0.0 | coll 120.6
2026-09-29 16:34:00,361 [INFO] Train | Upd  230/2000 | epR 274.81 | cov 0.242 | newFree 10974 | invalid  0 | coll  4 | pi 0.0006 | vf 472.4928 | ent 3.772 | kl 0.0002 | clip 0.000 | lr 2.66e-04 | act 1.00
2026-09-29 16:34:08,103 [INFO] Train | Upd  235/2000 | epR 284.88 | cov 0.250 | newFree 6579 | invalid  0 | coll  0 | pi 0.0011 | vf 172.9859 | ent 4.060 | kl 0.0006 | clip 0.000 | lr 2.65e-04 | act 1.00
2026-09-29 16:34:15,905 [INFO] Train | Upd  240/2000 | epR 261.83 | cov 0.230 | newFree 6576 | invalid  0 | coll  0 | pi 0.0016 | vf 191.4493 | ent 4.040 | kl 0.0003 | clip 0.000 | lr 2.64e-04 | act 1.00
2026-09-29 16:34:23,922 [INFO] Train | Upd  245/2000 | epR 256.12 | cov 0.227 | newFree 7725 | invalid  0 | coll  0 | pi -0.0003 | vf 173.3065 | ent 4.047 | kl 0.0011 | clip 0.006 | lr 2.63e-04 | act 1.00
2026-09-29 16:34:31,927 [INFO] Train | Upd  250/2000 | epR 242.28 | cov 0.215 | newFree 7028 | invalid  0 | coll  0 | pi 0.0010 | vf 206.7840 | ent 4.279 | kl 0.0004 | clip 0.000 | lr 2.63e-04 | act 1.00
2026-09-29 16:34:34,934 [INFO] Eval  | Upd  250 | reward 203.88 | coverage 0.192 | steps 120.0 | invalid 0.0 | coll 60.8
2026-09-29 16:34:34,946 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.192 reward 203.88 ***
2026-09-29 16:34:42,753 [INFO] Train | Upd  255/2000 | epR 243.09 | cov 0.215 | newFree 6090 | invalid  0 | coll  4 | pi 0.0023 | vf 267.3845 | ent 4.267 | kl 0.0010 | clip 0.005 | lr 2.62e-04 | act 1.00
2026-09-29 16:34:50,206 [INFO] Train | Upd  260/2000 | epR 253.66 | cov 0.224 | newFree 6666 | invalid  0 | coll  6 | pi -0.0021 | vf 208.2104 | ent 4.255 | kl 0.0006 | clip 0.000 | lr 2.61e-04 | act 1.00
2026-09-29 16:34:57,692 [INFO] Train | Upd  265/2000 | epR 249.69 | cov 0.221 | newFree 8059 | invalid  0 | coll  0 | pi -0.0015 | vf 375.7152 | ent 4.030 | kl 0.0016 | clip 0.009 | lr 2.60e-04 | act 1.00
2026-09-29 16:35:05,180 [INFO] Train | Upd  270/2000 | epR 242.21 | cov 0.215 | newFree 4302 | invalid  0 | coll 14 | pi -0.0045 | vf 110.4524 | ent 4.150 | kl 0.0033 | clip 0.034 | lr 2.60e-04 | act 1.00
2026-09-29 16:35:12,672 [INFO] Train | Upd  275/2000 | epR 250.18 | cov 0.221 | newFree 9206 | invalid  0 | coll  0 | pi -0.0019 | vf 274.1266 | ent 3.983 | kl 0.0005 | clip 0.000 | lr 2.59e-04 | act 1.00
2026-09-29 16:35:15,647 [INFO] Eval  | Upd  275 | reward 181.40 | coverage 0.171 | steps 120.0 | invalid 0.0 | coll 31.6
2026-09-29 16:35:23,304 [INFO] Train | Upd  280/2000 | epR 256.74 | cov 0.227 | newFree 7776 | invalid  0 | coll  0 | pi -0.0019 | vf 280.0843 | ent 4.139 | kl 0.0004 | clip 0.000 | lr 2.58e-04 | act 1.00
2026-09-29 16:35:31,930 [INFO] Train | Upd  285/2000 | epR 238.44 | cov 0.211 | newFree 5158 | invalid  0 | coll  0 | pi -0.0029 | vf 133.5193 | ent 4.310 | kl 0.0011 | clip 0.002 | lr 2.57e-04 | act 1.00
2026-09-29 16:35:41,161 [INFO] Train | Upd  290/2000 | epR 245.65 | cov 0.218 | newFree 6428 | invalid  0 | coll  0 | pi 0.0005 | vf 174.9159 | ent 4.039 | kl 0.0005 | clip 0.000 | lr 2.57e-04 | act 1.00
2026-09-29 16:35:50,029 [INFO] Train | Upd  295/2000 | epR 262.45 | cov 0.232 | newFree 7655 | invalid  0 | coll  0 | pi -0.0023 | vf 284.9014 | ent 4.173 | kl 0.0005 | clip 0.000 | lr 2.56e-04 | act 1.00
2026-09-29 16:35:58,703 [INFO] Train | Upd  300/2000 | epR 291.62 | cov 0.256 | newFree 7551 | invalid  0 | coll 12 | pi -0.0017 | vf 295.5859 | ent 4.065 | kl 0.0008 | clip 0.002 | lr 2.55e-04 | act 1.00
2026-09-29 16:36:02,473 [INFO] Eval  | Upd  300 | reward 180.75 | coverage 0.185 | steps 120.0 | invalid 0.0 | coll 176.8
2026-09-29 16:36:11,481 [INFO] Train | Upd  305/2000 | epR 267.05 | cov 0.236 | newFree 5983 | invalid  0 | coll 10 | pi -0.0047 | vf 169.2452 | ent 4.038 | kl 0.0030 | clip 0.039 | lr 2.54e-04 | act 1.00
2026-09-29 16:36:20,006 [INFO] Train | Upd  310/2000 | epR 238.77 | cov 0.212 | newFree 8192 | invalid  0 | coll  2 | pi -0.0016 | vf 357.4148 | ent 3.880 | kl 0.0005 | clip 0.000 | lr 2.54e-04 | act 1.00
2026-09-29 16:36:28,615 [INFO] Train | Upd  315/2000 | epR 259.06 | cov 0.229 | newFree 6433 | invalid  0 | coll  2 | pi -0.0003 | vf 218.6137 | ent 4.086 | kl 0.0006 | clip 0.000 | lr 2.53e-04 | act 1.00
2026-09-29 16:36:37,179 [INFO] Train | Upd  320/2000 | epR 254.15 | cov 0.225 | newFree 9496 | invalid  0 | coll  0 | pi -0.0007 | vf 286.2855 | ent 3.718 | kl 0.0005 | clip 0.000 | lr 2.52e-04 | act 1.00
2026-09-29 16:36:45,843 [INFO] Train | Upd  325/2000 | epR 271.36 | cov 0.240 | newFree 7911 | invalid  0 | coll  2 | pi -0.0007 | vf 172.4231 | ent 3.866 | kl 0.0003 | clip 0.000 | lr 2.51e-04 | act 1.00
2026-09-29 16:36:49,408 [INFO] Eval  | Upd  325 | reward 239.25 | coverage 0.222 | steps 120.0 | invalid 0.0 | coll 24.6
2026-09-29 16:36:49,423 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.222 reward 239.25 ***
2026-09-29 16:36:58,787 [INFO] Train | Upd  330/2000 | epR 256.54 | cov 0.227 | newFree 8034 | invalid  0 | coll  6 | pi -0.0004 | vf 283.8602 | ent 3.931 | kl 0.0006 | clip 0.002 | lr 2.51e-04 | act 1.00
2026-09-29 16:37:07,669 [INFO] Train | Upd  335/2000 | epR 257.78 | cov 0.227 | newFree 8519 | invalid  0 | coll 12 | pi 0.0003 | vf 235.7679 | ent 3.707 | kl 0.0004 | clip 0.000 | lr 2.50e-04 | act 1.00
2026-09-29 16:37:16,562 [INFO] Train | Upd  340/2000 | epR 266.49 | cov 0.235 | newFree 7627 | invalid  0 | coll  0 | pi -0.0025 | vf 155.3943 | ent 3.827 | kl 0.0014 | clip 0.012 | lr 2.49e-04 | act 1.00
2026-09-29 16:37:24,827 [INFO] Train | Upd  345/2000 | epR 265.82 | cov 0.234 | newFree 8198 | invalid  0 | coll  2 | pi -0.0007 | vf 314.2025 | ent 3.724 | kl 0.0003 | clip 0.000 | lr 2.48e-04 | act 1.00
2026-09-29 16:37:32,705 [INFO] Train | Upd  350/2000 | epR 270.62 | cov 0.238 | newFree 7127 | invalid  0 | coll  4 | pi -0.0000 | vf 253.4935 | ent 3.788 | kl 0.0003 | clip 0.000 | lr 2.48e-04 | act 1.00
2026-09-29 16:37:36,078 [INFO] Eval  | Upd  350 | reward 270.31 | coverage 0.244 | steps 120.0 | invalid 0.0 | coll 22.8
2026-09-29 16:37:36,090 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.244 reward 270.31 ***
2026-09-29 16:37:44,253 [INFO] Train | Upd  355/2000 | epR 268.78 | cov 0.237 | newFree 9426 | invalid  0 | coll  8 | pi -0.0014 | vf 477.8903 | ent 3.743 | kl 0.0003 | clip 0.000 | lr 2.47e-04 | act 1.00
2026-09-29 16:37:52,209 [INFO] Train | Upd  360/2000 | epR 289.35 | cov 0.255 | newFree 8109 | invalid  0 | coll  0 | pi 0.0003 | vf 239.8503 | ent 3.816 | kl 0.0004 | clip 0.000 | lr 2.46e-04 | act 1.00
2026-09-29 16:38:00,071 [INFO] Train | Upd  365/2000 | epR 283.06 | cov 0.249 | newFree 7256 | invalid  0 | coll  0 | pi -0.0007 | vf 132.3001 | ent 3.737 | kl 0.0007 | clip 0.003 | lr 2.45e-04 | act 1.00
2026-09-29 16:38:08,815 [INFO] Train | Upd  370/2000 | epR 288.08 | cov 0.253 | newFree 7083 | invalid  0 | coll  6 | pi 0.0007 | vf 222.1532 | ent 3.908 | kl 0.0007 | clip 0.000 | lr 2.45e-04 | act 1.00
2026-09-29 16:38:16,891 [INFO] Train | Upd  375/2000 | epR 299.01 | cov 0.263 | newFree 7351 | invalid  0 | coll 24 | pi 0.0006 | vf 198.2948 | ent 3.866 | kl 0.0009 | clip 0.006 | lr 2.44e-04 | act 1.00
2026-09-29 16:38:20,456 [INFO] Eval  | Upd  375 | reward 258.56 | coverage 0.252 | steps 120.0 | invalid 0.0 | coll 193.6
2026-09-29 16:38:20,471 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.252 reward 258.56 ***
2026-09-29 16:38:28,708 [INFO] Train | Upd  380/2000 | epR 295.80 | cov 0.260 | newFree 9303 | invalid  0 | coll  8 | pi -0.0011 | vf 254.1883 | ent 3.727 | kl 0.0013 | clip 0.008 | lr 2.43e-04 | act 1.00
2026-09-29 16:38:36,873 [INFO] Train | Upd  385/2000 | epR 301.90 | cov 0.265 | newFree 8990 | invalid  0 | coll  0 | pi -0.0006 | vf 260.0694 | ent 3.883 | kl 0.0003 | clip 0.000 | lr 2.42e-04 | act 1.00
2026-09-29 16:38:44,706 [INFO] Train | Upd  390/2000 | epR 307.81 | cov 0.270 | newFree 8314 | invalid  0 | coll  0 | pi -0.0013 | vf 268.8203 | ent 3.844 | kl 0.0004 | clip 0.000 | lr 2.42e-04 | act 1.00
2026-09-29 16:38:52,569 [INFO] Train | Upd  395/2000 | epR 294.65 | cov 0.259 | newFree 8793 | invalid  0 | coll  0 | pi -0.0010 | vf 193.4259 | ent 3.810 | kl 0.0008 | clip 0.000 | lr 2.41e-04 | act 1.00
2026-09-29 16:39:00,738 [INFO] Train | Upd  400/2000 | epR 309.14 | cov 0.272 | newFree 9590 | invalid  0 | coll  4 | pi 0.0010 | vf 384.6200 | ent 3.539 | kl 0.0006 | clip 0.002 | lr 2.40e-04 | act 1.00
2026-09-29 16:39:04,069 [INFO] Eval  | Upd  400 | reward 266.89 | coverage 0.295 | steps 120.0 | invalid 0.0 | coll 565.4
2026-09-29 16:39:04,083 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.295 reward 266.89 ***
2026-09-29 16:39:12,375 [INFO] Train | Upd  405/2000 | epR 335.49 | cov 0.294 | newFree 7871 | invalid  0 | coll  0 | pi 0.0030 | vf 233.7577 | ent 3.873 | kl 0.0020 | clip 0.018 | lr 2.39e-04 | act 1.00
2026-09-29 16:39:20,295 [INFO] Train | Upd  410/2000 | epR 314.71 | cov 0.277 | newFree 9117 | invalid  0 | coll  0 | pi -0.0039 | vf 244.9855 | ent 3.668 | kl 0.0010 | clip 0.003 | lr 2.39e-04 | act 1.00
2026-09-29 16:39:28,385 [INFO] Train | Upd  415/2000 | epR 302.89 | cov 0.266 | newFree 9687 | invalid  0 | coll  0 | pi 0.0025 | vf 330.7468 | ent 3.494 | kl 0.0034 | clip 0.039 | lr 2.38e-04 | act 1.00
2026-09-29 16:39:36,408 [INFO] Train | Upd  420/2000 | epR 320.87 | cov 0.282 | newFree 9284 | invalid  0 | coll 16 | pi 0.0017 | vf 494.7589 | ent 3.677 | kl 0.0007 | clip 0.000 | lr 2.37e-04 | act 1.00
2026-09-29 16:39:44,307 [INFO] Train | Upd  425/2000 | epR 318.89 | cov 0.280 | newFree 7641 | invalid  0 | coll  0 | pi -0.0008 | vf 221.4436 | ent 3.723 | kl 0.0007 | clip 0.002 | lr 2.36e-04 | act 1.00
2026-09-29 16:39:47,710 [INFO] Eval  | Upd  425 | reward 379.50 | coverage 0.338 | steps 120.0 | invalid 0.0 | coll 15.4
2026-09-29 16:39:47,722 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.338 reward 379.50 ***
2026-09-29 16:39:55,665 [INFO] Train | Upd  430/2000 | epR 302.87 | cov 0.266 | newFree 8142 | invalid  0 | coll  2 | pi 0.0025 | vf 313.2242 | ent 3.761 | kl 0.0053 | clip 0.071 | lr 2.36e-04 | act 1.00
2026-09-29 16:40:03,468 [INFO] Train | Upd  435/2000 | epR 308.28 | cov 0.270 | newFree 10060 | invalid  0 | coll  4 | pi 0.0014 | vf 478.9027 | ent 3.658 | kl 0.0007 | clip 0.002 | lr 2.35e-04 | act 1.00
2026-09-29 16:40:11,317 [INFO] Train | Upd  440/2000 | epR 314.67 | cov 0.276 | newFree 7775 | invalid  0 | coll  2 | pi 0.0010 | vf 174.2421 | ent 3.838 | kl 0.0006 | clip 0.000 | lr 2.34e-04 | act 1.00
2026-09-29 16:40:19,387 [INFO] Train | Upd  445/2000 | epR 308.39 | cov 0.271 | newFree 8382 | invalid  0 | coll  0 | pi -0.0015 | vf 323.5621 | ent 3.665 | kl 0.0008 | clip 0.003 | lr 2.33e-04 | act 1.00
2026-09-29 16:40:27,158 [INFO] Train | Upd  450/2000 | epR 333.27 | cov 0.292 | newFree 9354 | invalid  0 | coll  0 | pi 0.0016 | vf 491.8257 | ent 3.550 | kl 0.0010 | clip 0.006 | lr 2.33e-04 | act 1.00
2026-09-29 16:40:30,522 [INFO] Eval  | Upd  450 | reward 381.07 | coverage 0.353 | steps 120.0 | invalid 0.0 | coll 182.6
2026-09-29 16:40:30,534 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.353 reward 381.07 ***
2026-09-29 16:40:38,565 [INFO] Train | Upd  455/2000 | epR 338.18 | cov 0.296 | newFree 8492 | invalid  0 | coll 12 | pi -0.0021 | vf 218.8936 | ent 3.571 | kl 0.0029 | clip 0.030 | lr 2.32e-04 | act 1.00
2026-09-29 16:40:46,243 [INFO] Train | Upd  460/2000 | epR 323.06 | cov 0.283 | newFree 9691 | invalid  0 | coll  2 | pi -0.0000 | vf 274.8199 | ent 3.643 | kl 0.0003 | clip 0.000 | lr 2.31e-04 | act 1.00
2026-09-29 16:40:54,022 [INFO] Train | Upd  465/2000 | epR 315.74 | cov 0.277 | newFree 8647 | invalid  0 | coll  0 | pi -0.0009 | vf 410.7598 | ent 3.533 | kl 0.0008 | clip 0.002 | lr 2.30e-04 | act 1.00
2026-09-29 16:41:01,888 [INFO] Train | Upd  470/2000 | epR 313.56 | cov 0.275 | newFree 8877 | invalid  0 | coll  0 | pi -0.0018 | vf 254.3851 | ent 3.500 | kl 0.0013 | clip 0.005 | lr 2.30e-04 | act 1.00
2026-09-29 16:41:09,736 [INFO] Train | Upd  475/2000 | epR 325.78 | cov 0.285 | newFree 8762 | invalid  0 | coll  8 | pi 0.0008 | vf 175.9196 | ent 3.645 | kl 0.0012 | clip 0.005 | lr 2.29e-04 | act 1.00
2026-09-29 16:41:13,027 [INFO] Eval  | Upd  475 | reward 402.47 | coverage 0.366 | steps 120.0 | invalid 0.0 | coll 130.4
2026-09-29 16:41:13,039 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.366 reward 402.47 ***
2026-09-29 16:41:21,089 [INFO] Train | Upd  480/2000 | epR 327.39 | cov 0.287 | newFree 9057 | invalid  0 | coll  0 | pi 0.0013 | vf 392.0627 | ent 3.468 | kl 0.0006 | clip 0.000 | lr 2.28e-04 | act 1.00
2026-09-29 16:41:28,946 [INFO] Train | Upd  485/2000 | epR 333.43 | cov 0.292 | newFree 10334 | invalid  0 | coll  0 | pi -0.0010 | vf 365.3990 | ent 3.420 | kl 0.0004 | clip 0.000 | lr 2.27e-04 | act 1.00
2026-09-29 16:41:36,787 [INFO] Train | Upd  490/2000 | epR 342.58 | cov 0.300 | newFree 9167 | invalid  0 | coll  4 | pi 0.0003 | vf 294.4798 | ent 3.593 | kl 0.0008 | clip 0.001 | lr 2.27e-04 | act 1.00
2026-09-29 16:41:44,606 [INFO] Train | Upd  495/2000 | epR 316.16 | cov 0.277 | newFree 6973 | invalid  0 | coll  0 | pi -0.0024 | vf 272.8133 | ent 3.764 | kl 0.0020 | clip 0.022 | lr 2.26e-04 | act 1.00
2026-09-29 16:41:52,474 [INFO] Train | Upd  500/2000 | epR 313.13 | cov 0.275 | newFree 6438 | invalid  0 | coll  0 | pi 0.0028 | vf 166.7492 | ent 4.080 | kl 0.0034 | clip 0.034 | lr 2.25e-04 | act 1.00
2026-09-29 16:41:56,010 [INFO] Eval  | Upd  500 | reward 339.64 | coverage 0.327 | steps 120.0 | invalid 0.0 | coll 258.8
2026-09-29 16:42:04,137 [INFO] Train | Upd  505/2000 | epR 307.20 | cov 0.270 | newFree 8744 | invalid  0 | coll  0 | pi -0.0004 | vf 259.9637 | ent 3.729 | kl 0.0004 | clip 0.000 | lr 2.24e-04 | act 1.00
2026-09-29 16:42:11,948 [INFO] Train | Upd  510/2000 | epR 322.24 | cov 0.283 | newFree 8912 | invalid  0 | coll  2 | pi -0.0004 | vf 324.4512 | ent 3.617 | kl 0.0002 | clip 0.000 | lr 2.24e-04 | act 1.00
2026-09-29 16:42:20,022 [INFO] Train | Upd  515/2000 | epR 331.41 | cov 0.291 | newFree 9259 | invalid  0 | coll  0 | pi -0.0015 | vf 392.3362 | ent 3.697 | kl 0.0005 | clip 0.000 | lr 2.23e-04 | act 1.00
2026-09-29 16:42:27,768 [INFO] Train | Upd  520/2000 | epR 345.42 | cov 0.303 | newFree 9861 | invalid  0 | coll  0 | pi -0.0007 | vf 371.7418 | ent 3.567 | kl 0.0004 | clip 0.000 | lr 2.22e-04 | act 1.00
2026-09-29 16:42:35,552 [INFO] Train | Upd  525/2000 | epR 351.41 | cov 0.308 | newFree 10085 | invalid  0 | coll  0 | pi -0.0004 | vf 500.5503 | ent 3.523 | kl 0.0004 | clip 0.001 | lr 2.21e-04 | act 1.00
2026-09-29 16:42:39,276 [INFO] Eval  | Upd  525 | reward 402.84 | coverage 0.356 | steps 120.0 | invalid 0.0 | coll 1.8
2026-09-29 16:42:47,238 [INFO] Train | Upd  530/2000 | epR 362.35 | cov 0.318 | newFree 11057 | invalid  0 | coll  0 | pi -0.0001 | vf 381.1001 | ent 3.361 | kl 0.0006 | clip 0.000 | lr 2.21e-04 | act 1.00
2026-09-29 16:42:55,270 [INFO] Train | Upd  535/2000 | epR 362.14 | cov 0.317 | newFree 10808 | invalid  0 | coll  0 | pi -0.0014 | vf 475.9781 | ent 3.416 | kl 0.0004 | clip 0.000 | lr 2.20e-04 | act 1.00
2026-09-29 16:43:03,657 [INFO] Train | Upd  540/2000 | epR 347.03 | cov 0.304 | newFree 10886 | invalid  0 | coll  0 | pi 0.0001 | vf 544.7981 | ent 3.507 | kl 0.0005 | clip 0.000 | lr 2.19e-04 | act 1.00
2026-09-29 16:43:13,033 [INFO] Train | Upd  545/2000 | epR 356.38 | cov 0.312 | newFree 10438 | invalid  0 | coll  0 | pi 0.0039 | vf 462.7759 | ent 3.331 | kl 0.0016 | clip 0.012 | lr 2.18e-04 | act 1.00
2026-09-29 16:43:23,251 [INFO] Train | Upd  550/2000 | epR 347.35 | cov 0.306 | newFree 8896 | invalid  0 | coll  4 | pi 0.0002 | vf 203.4463 | ent 3.684 | kl 0.0007 | clip 0.000 | lr 2.18e-04 | act 1.00
2026-09-29 16:43:27,390 [INFO] Eval  | Upd  550 | reward 391.49 | coverage 0.353 | steps 120.0 | invalid 0.0 | coll 66.6
2026-09-29 16:43:37,052 [INFO] Train | Upd  555/2000 | epR 347.82 | cov 0.306 | newFree 11214 | invalid  0 | coll  0 | pi 0.0014 | vf 712.8730 | ent 3.272 | kl 0.0017 | clip 0.020 | lr 2.17e-04 | act 1.00
2026-09-29 16:43:47,165 [INFO] Train | Upd  560/2000 | epR 356.12 | cov 0.311 | newFree 9741 | invalid  0 | coll  0 | pi -0.0001 | vf 354.3680 | ent 3.524 | kl 0.0004 | clip 0.000 | lr 2.16e-04 | act 1.00
2026-09-29 16:43:57,527 [INFO] Train | Upd  565/2000 | epR 362.95 | cov 0.317 | newFree 9526 | invalid  0 | coll  4 | pi 0.0007 | vf 349.4402 | ent 3.428 | kl 0.0008 | clip 0.004 | lr 2.15e-04 | act 1.00
2026-09-29 16:44:08,244 [INFO] Train | Upd  570/2000 | epR 369.65 | cov 0.323 | newFree 8456 | invalid  0 | coll  0 | pi -0.0011 | vf 479.3533 | ent 3.267 | kl 0.0003 | clip 0.000 | lr 2.15e-04 | act 1.00
2026-09-29 16:44:18,636 [INFO] Train | Upd  575/2000 | epR 360.04 | cov 0.315 | newFree 9604 | invalid  0 | coll  4 | pi 0.0019 | vf 311.5228 | ent 3.369 | kl 0.0010 | clip 0.001 | lr 2.14e-04 | act 1.00
2026-09-29 16:44:23,253 [INFO] Eval  | Upd  575 | reward 374.81 | coverage 0.353 | steps 120.0 | invalid 0.0 | coll 240.0
2026-09-29 16:44:34,754 [INFO] Train | Upd  580/2000 | epR 371.51 | cov 0.325 | newFree 9782 | invalid  0 | coll  0 | pi -0.0012 | vf 342.7901 | ent 3.409 | kl 0.0009 | clip 0.002 | lr 2.13e-04 | act 1.00
2026-09-29 16:44:47,085 [INFO] Train | Upd  585/2000 | epR 368.61 | cov 0.322 | newFree 10749 | invalid  0 | coll  8 | pi 0.0003 | vf 436.2019 | ent 3.338 | kl 0.0009 | clip 0.002 | lr 2.12e-04 | act 1.00
2026-09-29 16:44:58,280 [INFO] Train | Upd  590/2000 | epR 375.69 | cov 0.329 | newFree 11133 | invalid  0 | coll  0 | pi 0.0019 | vf 631.6080 | ent 3.465 | kl 0.0003 | clip 0.001 | lr 2.12e-04 | act 1.00
2026-09-29 16:45:06,177 [INFO] Train | Upd  595/2000 | epR 377.48 | cov 0.331 | newFree 8343 | invalid  0 | coll  2 | pi -0.0012 | vf 260.6794 | ent 3.526 | kl 0.0033 | clip 0.034 | lr 2.11e-04 | act 1.00
2026-09-29 16:45:14,022 [INFO] Train | Upd  600/2000 | epR 346.47 | cov 0.303 | newFree 10639 | invalid  0 | coll  0 | pi -0.0012 | vf 457.1393 | ent 3.356 | kl 0.0013 | clip 0.009 | lr 2.10e-04 | act 1.00
2026-09-29 16:45:17,463 [INFO] Eval  | Upd  600 | reward 398.95 | coverage 0.361 | steps 120.0 | invalid 0.0 | coll 112.6
2026-09-29 16:45:25,590 [INFO] Train | Upd  605/2000 | epR 351.74 | cov 0.307 | newFree 11355 | invalid  0 | coll  0 | pi -0.0006 | vf 506.0899 | ent 3.388 | kl 0.0004 | clip 0.000 | lr 2.09e-04 | act 1.00
2026-09-29 16:45:33,450 [INFO] Train | Upd  610/2000 | epR 373.89 | cov 0.327 | newFree 9044 | invalid  0 | coll  3 | pi 0.0032 | vf 530.2200 | ent 3.429 | kl 0.0026 | clip 0.032 | lr 2.09e-04 | act 1.00
2026-09-29 16:45:40,898 [INFO] Train | Upd  615/2000 | epR 377.81 | cov 0.330 | newFree 10878 | invalid  0 | coll  0 | pi -0.0012 | vf 545.4107 | ent 3.367 | kl 0.0006 | clip 0.000 | lr 2.08e-04 | act 1.00
2026-09-29 16:45:48,472 [INFO] Train | Upd  620/2000 | epR 372.22 | cov 0.325 | newFree 10357 | invalid  0 | coll  2 | pi -0.0017 | vf 430.2579 | ent 3.275 | kl 0.0013 | clip 0.009 | lr 2.07e-04 | act 1.00
2026-09-29 16:45:56,060 [INFO] Train | Upd  625/2000 | epR 387.78 | cov 0.339 | newFree 10178 | invalid  0 | coll  0 | pi 0.0006 | vf 416.5706 | ent 3.556 | kl 0.0004 | clip 0.000 | lr 2.06e-04 | act 1.00
2026-09-29 16:45:59,060 [INFO] Eval  | Upd  625 | reward 364.06 | coverage 0.342 | steps 120.0 | invalid 0.0 | coll 226.6
2026-09-29 16:46:06,826 [INFO] Train | Upd  630/2000 | epR 366.55 | cov 0.321 | newFree 10175 | invalid  0 | coll  0 | pi 0.0013 | vf 423.5293 | ent 3.388 | kl 0.0020 | clip 0.012 | lr 2.06e-04 | act 1.00
2026-09-29 16:46:14,577 [INFO] Train | Upd  635/2000 | epR 348.77 | cov 0.306 | newFree 10044 | invalid  0 | coll  0 | pi 0.0011 | vf 323.3945 | ent 3.453 | kl 0.0004 | clip 0.000 | lr 2.05e-04 | act 1.00
2026-09-29 16:46:22,140 [INFO] Train | Upd  640/2000 | epR 347.13 | cov 0.305 | newFree 9958 | invalid  0 | coll  4 | pi 0.0009 | vf 429.8816 | ent 3.414 | kl 0.0012 | clip 0.008 | lr 2.04e-04 | act 1.00
2026-09-29 16:46:29,799 [INFO] Train | Upd  645/2000 | epR 354.32 | cov 0.311 | newFree 10529 | invalid  0 | coll  9 | pi -0.0003 | vf 588.5826 | ent 3.352 | kl 0.0010 | clip 0.003 | lr 2.03e-04 | act 1.00
2026-09-29 16:46:37,429 [INFO] Train | Upd  650/2000 | epR 377.37 | cov 0.331 | newFree 10749 | invalid  0 | coll  0 | pi -0.0028 | vf 343.2973 | ent 3.375 | kl 0.0016 | clip 0.009 | lr 2.03e-04 | act 1.00
2026-09-29 16:46:40,744 [INFO] Eval  | Upd  650 | reward 325.12 | coverage 0.325 | steps 120.0 | invalid 0.0 | coll 351.6
2026-09-29 16:46:48,788 [INFO] Train | Upd  655/2000 | epR 378.44 | cov 0.332 | newFree 11651 | invalid  0 | coll  4 | pi 0.0030 | vf 466.6952 | ent 3.261 | kl 0.0012 | clip 0.004 | lr 2.02e-04 | act 1.00
2026-09-29 16:46:56,931 [INFO] Train | Upd  660/2000 | epR 373.42 | cov 0.328 | newFree 9492 | invalid  0 | coll  6 | pi -0.0023 | vf 571.2257 | ent 3.599 | kl 0.0009 | clip 0.003 | lr 2.01e-04 | act 1.00
2026-09-29 16:47:04,658 [INFO] Train | Upd  665/2000 | epR 376.37 | cov 0.330 | newFree 12600 | invalid  0 | coll  0 | pi 0.0015 | vf 451.5704 | ent 3.173 | kl 0.0009 | clip 0.004 | lr 2.00e-04 | act 1.00
2026-09-29 16:47:12,284 [INFO] Train | Upd  670/2000 | epR 387.40 | cov 0.339 | newFree 12148 | invalid  0 | coll  4 | pi 0.0010 | vf 812.5798 | ent 3.146 | kl 0.0009 | clip 0.005 | lr 2.00e-04 | act 1.00
2026-09-29 16:47:19,874 [INFO] Train | Upd  675/2000 | epR 412.62 | cov 0.360 | newFree 11882 | invalid  0 | coll  0 | pi -0.0005 | vf 686.0157 | ent 3.142 | kl 0.0003 | clip 0.001 | lr 1.99e-04 | act 1.00
2026-09-29 16:47:22,892 [INFO] Eval  | Upd  675 | reward 353.61 | coverage 0.342 | steps 120.0 | invalid 0.0 | coll 298.8
2026-09-29 16:47:30,788 [INFO] Train | Upd  680/2000 | epR 418.71 | cov 0.366 | newFree 11435 | invalid  0 | coll  0 | pi 0.0018 | vf 464.7337 | ent 3.394 | kl 0.0004 | clip 0.000 | lr 1.98e-04 | act 1.00
2026-09-29 16:47:38,277 [INFO] Train | Upd  685/2000 | epR 418.29 | cov 0.366 | newFree 11984 | invalid  0 | coll  8 | pi -0.0019 | vf 588.9777 | ent 3.166 | kl 0.0031 | clip 0.031 | lr 1.97e-04 | act 1.00
2026-09-29 16:47:45,911 [INFO] Train | Upd  690/2000 | epR 412.81 | cov 0.360 | newFree 12952 | invalid  0 | coll  0 | pi -0.0010 | vf 763.6732 | ent 3.046 | kl 0.0008 | clip 0.003 | lr 1.97e-04 | act 1.00
2026-09-29 16:47:53,482 [INFO] Train | Upd  695/2000 | epR 412.75 | cov 0.360 | newFree 11025 | invalid  0 | coll  0 | pi 0.0013 | vf 497.7812 | ent 3.371 | kl 0.0004 | clip 0.001 | lr 1.96e-04 | act 1.00
2026-09-29 16:48:01,074 [INFO] Train | Upd  700/2000 | epR 416.73 | cov 0.364 | newFree 12214 | invalid  0 | coll  0 | pi -0.0017 | vf 758.3648 | ent 3.230 | kl 0.0006 | clip 0.001 | lr 1.95e-04 | act 1.00
2026-09-29 16:48:04,016 [INFO] Eval  | Upd  700 | reward 473.45 | coverage 0.415 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 16:48:04,027 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.415 reward 473.45 ***
2026-09-29 16:48:11,957 [INFO] Train | Upd  705/2000 | epR 416.88 | cov 0.364 | newFree 11782 | invalid  0 | coll  0 | pi 0.0015 | vf 860.7542 | ent 3.234 | kl 0.0010 | clip 0.003 | lr 1.94e-04 | act 1.00
2026-09-29 16:48:19,548 [INFO] Train | Upd  710/2000 | epR 416.75 | cov 0.364 | newFree 12414 | invalid  0 | coll  0 | pi -0.0037 | vf 634.1745 | ent 3.289 | kl 0.0009 | clip 0.001 | lr 1.94e-04 | act 1.00
2026-09-29 16:48:27,082 [INFO] Train | Upd  715/2000 | epR 406.67 | cov 0.355 | newFree 12225 | invalid  0 | coll 10 | pi -0.0001 | vf 722.4998 | ent 3.218 | kl 0.0006 | clip 0.000 | lr 1.93e-04 | act 1.00
2026-09-29 16:48:34,693 [INFO] Train | Upd  720/2000 | epR 420.73 | cov 0.367 | newFree 11855 | invalid  0 | coll  0 | pi -0.0013 | vf 900.8635 | ent 3.334 | kl 0.0004 | clip 0.000 | lr 1.92e-04 | act 1.00
2026-09-29 16:48:42,176 [INFO] Train | Upd  725/2000 | epR 420.07 | cov 0.366 | newFree 10880 | invalid  0 | coll  0 | pi -0.0007 | vf 511.3041 | ent 3.511 | kl 0.0008 | clip 0.002 | lr 1.91e-04 | act 1.00
2026-09-29 16:48:45,952 [INFO] Eval  | Upd  725 | reward 453.92 | coverage 0.397 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 16:48:54,171 [INFO] Train | Upd  730/2000 | epR 388.32 | cov 0.339 | newFree 9654 | invalid  0 | coll  2 | pi 0.0011 | vf 327.1117 | ent 3.601 | kl 0.0012 | clip 0.004 | lr 1.91e-04 | act 1.00
2026-09-29 16:49:01,752 [INFO] Train | Upd  735/2000 | epR 373.30 | cov 0.327 | newFree 11303 | invalid  0 | coll  0 | pi 0.0002 | vf 601.8622 | ent 3.440 | kl 0.0009 | clip 0.003 | lr 1.90e-04 | act 1.00
2026-09-29 16:49:09,384 [INFO] Train | Upd  740/2000 | epR 383.99 | cov 0.336 | newFree 13025 | invalid  0 | coll  0 | pi 0.0013 | vf 577.0170 | ent 3.150 | kl 0.0007 | clip 0.003 | lr 1.89e-04 | act 1.00
2026-09-29 16:49:17,187 [INFO] Train | Upd  745/2000 | epR 382.38 | cov 0.334 | newFree 10382 | invalid  0 | coll  0 | pi -0.0027 | vf 490.9230 | ent 3.411 | kl 0.0007 | clip 0.000 | lr 1.88e-04 | act 1.00
2026-09-29 16:49:24,779 [INFO] Train | Upd  750/2000 | epR 385.52 | cov 0.336 | newFree 10368 | invalid  0 | coll  0 | pi -0.0054 | vf 627.5485 | ent 3.442 | kl 0.0019 | clip 0.014 | lr 1.88e-04 | act 1.00
2026-09-29 16:49:28,713 [INFO] Eval  | Upd  750 | reward 512.23 | coverage 0.446 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 16:49:28,725 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.446 reward 512.23 ***
2026-09-29 16:49:37,510 [INFO] Train | Upd  755/2000 | epR 380.81 | cov 0.331 | newFree 12734 | invalid  0 | coll  0 | pi -0.0005 | vf 448.5494 | ent 3.184 | kl 0.0004 | clip 0.000 | lr 1.87e-04 | act 1.00
2026-09-29 16:49:46,003 [INFO] Train | Upd  760/2000 | epR 380.83 | cov 0.332 | newFree 10272 | invalid  0 | coll  0 | pi -0.0010 | vf 389.5848 | ent 3.358 | kl 0.0003 | clip 0.000 | lr 1.86e-04 | act 1.00
2026-09-29 16:49:54,643 [INFO] Train | Upd  765/2000 | epR 405.43 | cov 0.353 | newFree 12129 | invalid  0 | coll  7 | pi -0.0005 | vf 991.3177 | ent 3.155 | kl 0.0006 | clip 0.001 | lr 1.85e-04 | act 1.00
2026-09-29 16:50:02,920 [INFO] Train | Upd  770/2000 | epR 401.92 | cov 0.350 | newFree 11848 | invalid  0 | coll  0 | pi -0.0022 | vf 474.4848 | ent 3.131 | kl 0.0009 | clip 0.001 | lr 1.85e-04 | act 1.00
2026-09-29 16:50:11,081 [INFO] Train | Upd  775/2000 | epR 381.70 | cov 0.333 | newFree 11999 | invalid  0 | coll  0 | pi -0.0019 | vf 519.4349 | ent 3.131 | kl 0.0010 | clip 0.000 | lr 1.84e-04 | act 1.00
2026-09-29 16:50:14,851 [INFO] Eval  | Upd  775 | reward 519.02 | coverage 0.452 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 16:50:14,863 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.452 reward 519.02 ***
2026-09-29 16:50:23,363 [INFO] Train | Upd  780/2000 | epR 411.65 | cov 0.359 | newFree 11546 | invalid  0 | coll  0 | pi -0.0002 | vf 640.0818 | ent 3.109 | kl 0.0005 | clip 0.001 | lr 1.83e-04 | act 1.00
2026-09-29 16:50:31,822 [INFO] Train | Upd  785/2000 | epR 424.52 | cov 0.369 | newFree 11955 | invalid  0 | coll  0 | pi -0.0004 | vf 658.9899 | ent 3.039 | kl 0.0006 | clip 0.001 | lr 1.82e-04 | act 1.00
2026-09-29 16:50:40,071 [INFO] Train | Upd  790/2000 | epR 423.81 | cov 0.369 | newFree 12016 | invalid  0 | coll  0 | pi 0.0004 | vf 617.1575 | ent 3.034 | kl 0.0004 | clip 0.001 | lr 1.82e-04 | act 1.00
2026-09-29 16:50:48,950 [INFO] Train | Upd  795/2000 | epR 441.60 | cov 0.384 | newFree 13533 | invalid  0 | coll  0 | pi -0.0006 | vf 1063.0227 | ent 2.967 | kl 0.0006 | clip 0.001 | lr 1.81e-04 | act 1.00
2026-09-29 16:50:57,570 [INFO] Train | Upd  800/2000 | epR 446.07 | cov 0.388 | newFree 11811 | invalid  0 | coll  0 | pi 0.0006 | vf 601.8691 | ent 3.231 | kl 0.0012 | clip 0.006 | lr 1.80e-04 | act 1.00
2026-09-29 16:51:01,252 [INFO] Eval  | Upd  800 | reward 532.66 | coverage 0.463 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 16:51:01,267 [INFO] *** Best model saved: checkpoints\best_masked_ippo_frontier.pth | coverage 0.463 reward 532.66 ***
2026-09-29 16:51:10,328 [INFO] Train | Upd  805/2000 | epR 420.43 | cov 0.366 | newFree 10655 | invalid  0 | coll  0 | pi -0.0003 | vf 487.9709 | ent 3.333 | kl 0.0008 | clip 0.002 | lr 1.79e-04 | act 1.00
2026-09-29 16:51:19,224 [INFO] Train | Upd  810/2000 | epR 411.70 | cov 0.359 | newFree 9695 | invalid  0 | coll  0 | pi -0.0030 | vf 515.3199 | ent 3.409 | kl 0.0009 | clip 0.004 | lr 1.79e-04 | act 1.00
2026-09-29 16:51:27,334 [INFO] Train | Upd  815/2000 | epR 392.36 | cov 0.343 | newFree 10904 | invalid  0 | coll  0 | pi -0.0038 | vf 327.1312 | ent 3.194 | kl 0.0010 | clip 0.003 | lr 1.78e-04 | act 1.00
2026-09-29 16:51:35,644 [INFO] Train | Upd  820/2000 | epR 378.49 | cov 0.331 | newFree 11354 | invalid  0 | coll  0 | pi -0.0036 | vf 498.7160 | ent 3.275 | kl 0.0007 | clip 0.001 | lr 1.77e-04 | act 1.00
2026-09-29 16:51:43,856 [INFO] Train | Upd  825/2000 | epR 398.81 | cov 0.348 | newFree 10216 | invalid  0 | coll  4 | pi 0.0007 | vf 792.2908 | ent 3.237 | kl 0.0010 | clip 0.004 | lr 1.76e-04 | act 1.00
2026-09-29 16:51:47,376 [INFO] Eval  | Upd  825 | reward 398.96 | coverage 0.375 | steps 120.0 | invalid 0.0 | coll 246.8
2026-09-29 16:51:55,597 [INFO] Train | Upd  830/2000 | epR 402.86 | cov 0.351 | newFree 11537 | invalid  0 | coll  0 | pi 0.0016 | vf 569.4267 | ent 3.216 | kl 0.0004 | clip 0.000 | lr 1.76e-04 | act 1.00
2026-09-29 16:52:03,545 [INFO] Train | Upd  835/2000 | epR 390.56 | cov 0.341 | newFree 11733 | invalid  0 | coll  0 | pi -0.0021 | vf 535.0735 | ent 3.270 | kl 0.0006 | clip 0.000 | lr 1.75e-04 | act 1.00
2026-09-29 16:52:11,497 [INFO] Train | Upd  840/2000 | epR 373.49 | cov 0.326 | newFree 10449 | invalid  0 | coll  0 | pi -0.0027 | vf 522.3836 | ent 3.458 | kl 0.0011 | clip 0.004 | lr 1.74e-04 | act 1.00
2026-09-29 16:52:19,256 [INFO] Train | Upd  845/2000 | epR 371.60 | cov 0.324 | newFree 10095 | invalid  0 | coll  0 | pi -0.0001 | vf 453.5403 | ent 3.734 | kl 0.0015 | clip 0.011 | lr 1.73e-04 | act 1.00
2026-09-29 16:52:27,278 [INFO] Train | Upd  850/2000 | epR 344.49 | cov 0.301 | newFree 8428 | invalid  0 | coll  0 | pi 0.0008 | vf 407.8191 | ent 3.832 | kl 0.0023 | clip 0.022 | lr 1.73e-04 | act 1.00
2026-09-29 16:52:30,628 [INFO] Eval  | Upd  850 | reward 320.60 | coverage 0.285 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 16:52:38,857 [INFO] Train | Upd  855/2000 | epR 329.72 | cov 0.289 | newFree 11786 | invalid  0 | coll  2 | pi 0.0020 | vf 902.5163 | ent 3.329 | kl 0.0027 | clip 0.026 | lr 1.72e-04 | act 1.00
2026-09-29 16:52:46,930 [INFO] Train | Upd  860/2000 | epR 377.17 | cov 0.329 | newFree 11890 | invalid  0 | coll  0 | pi 0.0005 | vf 772.6618 | ent 3.202 | kl 0.0005 | clip 0.000 | lr 1.71e-04 | act 1.00
2026-09-29 16:52:54,852 [INFO] Train | Upd  865/2000 | epR 418.84 | cov 0.365 | newFree 12089 | invalid  0 | coll  0 | pi 0.0005 | vf 872.0449 | ent 3.090 | kl 0.0007 | clip 0.002 | lr 1.70e-04 | act 1.00
2026-09-29 16:53:02,804 [INFO] Train | Upd  870/2000 | epR 433.26 | cov 0.377 | newFree 11752 | invalid  0 | coll  0 | pi -0.0032 | vf 1091.2597 | ent 2.941 | kl 0.0024 | clip 0.023 | lr 1.70e-04 | act 1.00
2026-09-29 16:53:10,579 [INFO] Train | Upd  875/2000 | epR 397.89 | cov 0.347 | newFree 8493 | invalid  0 | coll 15 | pi -0.0020 | vf 478.0376 | ent 3.340 | kl 0.0019 | clip 0.020 | lr 1.69e-04 | act 1.00
2026-09-29 16:53:13,843 [INFO] Eval  | Upd  875 | reward 359.12 | coverage 0.345 | steps 120.0 | invalid 0.0 | coll 269.6
2026-09-29 16:53:21,809 [INFO] Train | Upd  880/2000 | epR 389.34 | cov 0.339 | newFree 11374 | invalid  0 | coll  0 | pi -0.0013 | vf 455.5225 | ent 3.226 | kl 0.0006 | clip 0.000 | lr 1.68e-04 | act 1.00
2026-09-29 16:53:29,834 [INFO] Train | Upd  885/2000 | epR 417.10 | cov 0.363 | newFree 12381 | invalid  0 | coll  0 | pi 0.0011 | vf 1196.4519 | ent 3.111 | kl 0.0003 | clip 0.000 | lr 1.67e-04 | act 1.00
2026-09-29 16:53:37,640 [INFO] Train | Upd  890/2000 | epR 432.33 | cov 0.376 | newFree 11423 | invalid  0 | coll  0 | pi -0.0023 | vf 581.1216 | ent 3.306 | kl 0.0007 | clip 0.002 | lr 1.67e-04 | act 1.00
2026-09-29 16:53:45,532 [INFO] Train | Upd  895/2000 | epR 418.10 | cov 0.364 | newFree 9569 | invalid  0 | coll  0 | pi -0.0020 | vf 534.4411 | ent 3.590 | kl 0.0004 | clip 0.000 | lr 1.66e-04 | act 1.00
2026-09-29 16:53:53,042 [INFO] Train | Upd  900/2000 | epR 419.79 | cov 0.365 | newFree 12208 | invalid  0 | coll  0 | pi -0.0045 | vf 813.5565 | ent 3.050 | kl 0.0011 | clip 0.001 | lr 1.65e-04 | act 1.00
2026-09-29 16:53:56,044 [INFO] Eval  | Upd  900 | reward 524.13 | coverage 0.456 | steps 120.0 | invalid 0.0 | coll 0.4
2026-09-29 16:54:03,759 [INFO] Train | Upd  905/2000 | epR 426.88 | cov 0.371 | newFree 11327 | invalid  0 | coll  0 | pi 0.0006 | vf 682.3664 | ent 3.043 | kl 0.0011 | clip 0.005 | lr 1.64e-04 | act 1.00
2026-09-29 16:54:11,303 [INFO] Train | Upd  910/2000 | epR 437.19 | cov 0.380 | newFree 13010 | invalid  0 | coll  0 | pi -0.0027 | vf 747.0348 | ent 2.879 | kl 0.0011 | clip 0.007 | lr 1.64e-04 | act 1.00
2026-09-29 16:54:19,187 [INFO] Train | Upd  915/2000 | epR 432.20 | cov 0.376 | newFree 10087 | invalid  0 | coll  0 | pi 0.0017 | vf 747.7642 | ent 3.350 | kl 0.0013 | clip 0.008 | lr 1.63e-04 | act 1.00
2026-09-29 16:54:27,010 [INFO] Train | Upd  920/2000 | epR 409.83 | cov 0.356 | newFree 10185 | invalid  0 | coll  0 | pi 0.0001 | vf 543.3000 | ent 3.096 | kl 0.0009 | clip 0.002 | lr 1.62e-04 | act 1.00
2026-09-29 16:54:34,714 [INFO] Train | Upd  925/2000 | epR 414.46 | cov 0.360 | newFree 12877 | invalid  0 | coll  0 | pi -0.0012 | vf 629.4607 | ent 2.724 | kl 0.0008 | clip 0.002 | lr 1.61e-04 | act 1.00
2026-09-29 16:54:37,813 [INFO] Eval  | Upd  925 | reward 441.48 | coverage 0.386 | steps 120.0 | invalid 0.0 | coll 4.8
2026-09-29 16:54:46,114 [INFO] Train | Upd  930/2000 | epR 430.94 | cov 0.375 | newFree 13452 | invalid  0 | coll  0 | pi -0.0020 | vf 1032.4071 | ent 2.870 | kl 0.0010 | clip 0.007 | lr 1.61e-04 | act 1.00
2026-09-29 16:54:54,038 [INFO] Train | Upd  935/2000 | epR 444.12 | cov 0.385 | newFree 13278 | invalid  0 | coll  0 | pi 0.0011 | vf 631.6240 | ent 2.744 | kl 0.0006 | clip 0.001 | lr 1.60e-04 | act 1.00
2026-09-29 16:55:01,638 [INFO] Train | Upd  940/2000 | epR 457.09 | cov 0.397 | newFree 12468 | invalid  0 | coll  0 | pi 0.0003 | vf 784.7731 | ent 2.682 | kl 0.0002 | clip 0.000 | lr 1.59e-04 | act 1.00
2026-09-29 16:55:09,298 [INFO] Train | Upd  945/2000 | epR 455.26 | cov 0.395 | newFree 12342 | invalid  0 | coll  0 | pi 0.0002 | vf 1039.4650 | ent 2.730 | kl 0.0007 | clip 0.003 | lr 1.58e-04 | act 1.00
2026-09-29 16:55:16,991 [INFO] Train | Upd  950/2000 | epR 454.36 | cov 0.395 | newFree 12500 | invalid  0 | coll  0 | pi -0.0003 | vf 487.9431 | ent 2.865 | kl 0.0002 | clip 0.000 | lr 1.58e-04 | act 1.00
2026-09-29 16:55:20,020 [INFO] Eval  | Upd  950 | reward 431.05 | coverage 0.394 | steps 120.0 | invalid 0.0 | coll 174.4
2026-09-29 16:55:27,676 [INFO] Train | Upd  955/2000 | epR 444.25 | cov 0.386 | newFree 12414 | invalid  0 | coll  4 | pi -0.0005 | vf 675.8844 | ent 2.623 | kl 0.0003 | clip 0.000 | lr 1.57e-04 | act 1.00
2026-09-29 16:55:35,462 [INFO] Train | Upd  960/2000 | epR 437.86 | cov 0.380 | newFree 11841 | invalid  0 | coll  0 | pi 0.0013 | vf 724.5364 | ent 3.055 | kl 0.0006 | clip 0.000 | lr 1.56e-04 | act 1.00
2026-09-29 16:55:43,114 [INFO] Train | Upd  965/2000 | epR 439.28 | cov 0.382 | newFree 12366 | invalid  0 | coll  0 | pi -0.0015 | vf 442.9248 | ent 2.871 | kl 0.0004 | clip 0.000 | lr 1.55e-04 | act 1.00
2026-09-29 16:55:51,548 [INFO] Train | Upd  970/2000 | epR 438.39 | cov 0.381 | newFree 12378 | invalid  0 | coll  0 | pi -0.0011 | vf 681.8542 | ent 2.762 | kl 0.0006 | clip 0.001 | lr 1.55e-04 | act 1.00
2026-09-29 16:55:59,501 [INFO] Train | Upd  975/2000 | epR 441.60 | cov 0.384 | newFree 13181 | invalid  0 | coll  0 | pi -0.0008 | vf 1099.9693 | ent 2.732 | kl 0.0006 | clip 0.000 | lr 1.54e-04 | act 1.00
2026-09-29 16:56:02,755 [INFO] Eval  | Upd  975 | reward 478.29 | coverage 0.417 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 16:56:11,493 [INFO] Train | Upd  980/2000 | epR 464.37 | cov 0.403 | newFree 14279 | invalid  0 | coll  0 | pi 0.0002 | vf 806.8451 | ent 2.556 | kl 0.0006 | clip 0.002 | lr 1.53e-04 | act 1.00
2026-09-29 16:56:19,315 [INFO] Train | Upd  985/2000 | epR 480.25 | cov 0.417 | newFree 12752 | invalid  0 | coll  0 | pi -0.0005 | vf 920.6721 | ent 2.749 | kl 0.0002 | clip 0.000 | lr 1.52e-04 | act 1.00
2026-09-29 16:56:28,116 [INFO] Train | Upd  990/2000 | epR 451.88 | cov 0.392 | newFree 10326 | invalid  0 | coll  0 | pi 0.0002 | vf 947.3906 | ent 3.137 | kl 0.0003 | clip 0.000 | lr 1.52e-04 | act 1.00
2026-09-29 16:56:37,422 [INFO] Train | Upd  995/2000 | epR 445.79 | cov 0.387 | newFree 11636 | invalid  0 | coll  0 | pi -0.0004 | vf 796.6907 | ent 2.800 | kl 0.0006 | clip 0.001 | lr 1.51e-04 | act 1.00
2026-09-29 16:56:46,148 [INFO] Train | Upd 1000/2000 | epR 437.06 | cov 0.380 | newFree 11566 | invalid  0 | coll  0 | pi 0.0013 | vf 563.9109 | ent 2.790 | kl 0.0005 | clip 0.000 | lr 1.50e-04 | act 1.00
2026-09-29 16:56:49,968 [INFO] Eval  | Upd 1000 | reward 460.61 | coverage 0.403 | steps 120.0 | invalid 0.0 | coll 3.0
2026-09-29 16:56:59,320 [INFO] Train | Upd 1005/2000 | epR 439.68 | cov 0.383 | newFree 13934 | invalid  0 | coll  0 | pi 0.0012 | vf 1148.1122 | ent 2.555 | kl 0.0005 | clip 0.001 | lr 1.49e-04 | act 1.00
2026-09-29 16:57:08,315 [INFO] Train | Upd 1010/2000 | epR 444.94 | cov 0.387 | newFree 12482 | invalid  0 | coll  0 | pi 0.0008 | vf 972.2597 | ent 2.537 | kl 0.0005 | clip 0.000 | lr 1.49e-04 | act 1.00
2026-09-29 16:57:17,286 [INFO] Train | Upd 1015/2000 | epR 457.22 | cov 0.398 | newFree 12206 | invalid  0 | coll  2 | pi 0.0004 | vf 631.3281 | ent 2.644 | kl 0.0004 | clip 0.001 | lr 1.48e-04 | act 1.00
2026-09-29 16:57:26,253 [INFO] Train | Upd 1020/2000 | epR 459.25 | cov 0.400 | newFree 13792 | invalid  0 | coll  0 | pi -0.0001 | vf 1344.9288 | ent 2.427 | kl 0.0002 | clip 0.000 | lr 1.47e-04 | act 1.00
2026-09-29 16:57:35,606 [INFO] Train | Upd 1025/2000 | epR 469.04 | cov 0.408 | newFree 14330 | invalid  0 | coll  0 | pi 0.0000 | vf 1006.4169 | ent 2.520 | kl 0.0002 | clip 0.000 | lr 1.46e-04 | act 1.00
2026-09-29 16:57:39,895 [INFO] Eval  | Upd 1025 | reward 453.61 | coverage 0.397 | steps 120.0 | invalid 0.0 | coll 0.4
2026-09-29 16:57:48,907 [INFO] Train | Upd 1030/2000 | epR 484.42 | cov 0.421 | newFree 11223 | invalid  0 | coll  0 | pi 0.0012 | vf 755.5355 | ent 2.711 | kl 0.0006 | clip 0.001 | lr 1.46e-04 | act 1.00
2026-09-29 16:57:57,888 [INFO] Train | Upd 1035/2000 | epR 452.04 | cov 0.393 | newFree 12567 | invalid  0 | coll  0 | pi -0.0029 | vf 1143.8033 | ent 2.465 | kl 0.0013 | clip 0.011 | lr 1.45e-04 | act 1.00
2026-09-29 16:58:06,909 [INFO] Train | Upd 1040/2000 | epR 440.97 | cov 0.385 | newFree 13229 | invalid  0 | coll  0 | pi 0.0014 | vf 560.4266 | ent 2.455 | kl 0.0007 | clip 0.002 | lr 1.44e-04 | act 1.00
2026-09-29 16:58:15,638 [INFO] Train | Upd 1045/2000 | epR 453.18 | cov 0.395 | newFree 13003 | invalid  0 | coll  0 | pi -0.0017 | vf 910.6167 | ent 2.682 | kl 0.0006 | clip 0.002 | lr 1.43e-04 | act 1.00
2026-09-29 16:58:24,086 [INFO] Train | Upd 1050/2000 | epR 449.85 | cov 0.393 | newFree 13827 | invalid  0 | coll  0 | pi 0.0004 | vf 1579.3036 | ent 2.598 | kl 0.0005 | clip 0.002 | lr 1.43e-04 | act 1.00
2026-09-29 16:58:27,988 [INFO] Eval  | Upd 1050 | reward 453.64 | coverage 0.396 | steps 120.0 | invalid 0.0 | coll 1.8
2026-09-29 16:58:37,143 [INFO] Train | Upd 1055/2000 | epR 444.96 | cov 0.389 | newFree 13412 | invalid  0 | coll 22 | pi 0.0001 | vf 708.5033 | ent 2.581 | kl 0.0008 | clip 0.004 | lr 1.42e-04 | act 1.00
2026-09-29 16:58:46,266 [INFO] Train | Upd 1060/2000 | epR 449.45 | cov 0.391 | newFree 10823 | invalid  0 | coll  2 | pi 0.0015 | vf 518.6876 | ent 2.756 | kl 0.0009 | clip 0.003 | lr 1.41e-04 | act 1.00
2026-09-29 16:58:54,744 [INFO] Train | Upd 1065/2000 | epR 458.35 | cov 0.398 | newFree 13234 | invalid  0 | coll  0 | pi 0.0005 | vf 1321.3116 | ent 2.601 | kl 0.0011 | clip 0.005 | lr 1.40e-04 | act 1.00
2026-09-29 16:59:03,008 [INFO] Train | Upd 1070/2000 | epR 438.89 | cov 0.382 | newFree 12178 | invalid  0 | coll  0 | pi -0.0013 | vf 878.5950 | ent 2.703 | kl 0.0004 | clip 0.000 | lr 1.40e-04 | act 1.00
2026-09-29 16:59:11,232 [INFO] Train | Upd 1075/2000 | epR 435.08 | cov 0.378 | newFree 12795 | invalid  0 | coll  0 | pi -0.0000 | vf 969.0225 | ent 2.678 | kl 0.0004 | clip 0.001 | lr 1.39e-04 | act 1.00
2026-09-29 16:59:14,546 [INFO] Eval  | Upd 1075 | reward 510.10 | coverage 0.443 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 16:59:22,976 [INFO] Train | Upd 1080/2000 | epR 445.16 | cov 0.387 | newFree 10922 | invalid  0 | coll  0 | pi 0.0022 | vf 1171.3213 | ent 2.922 | kl 0.0012 | clip 0.010 | lr 1.38e-04 | act 1.00
2026-09-29 16:59:31,045 [INFO] Train | Upd 1085/2000 | epR 442.31 | cov 0.385 | newFree 12800 | invalid  0 | coll  0 | pi -0.0000 | vf 749.9741 | ent 2.786 | kl 0.0009 | clip 0.003 | lr 1.37e-04 | act 1.00
2026-09-29 16:59:39,252 [INFO] Train | Upd 1090/2000 | epR 451.68 | cov 0.393 | newFree 14290 | invalid  0 | coll  0 | pi 0.0006 | vf 1326.8527 | ent 2.419 | kl 0.0009 | clip 0.005 | lr 1.37e-04 | act 1.00
2026-09-29 16:59:47,147 [INFO] Train | Upd 1095/2000 | epR 448.75 | cov 0.391 | newFree 12802 | invalid  0 | coll  0 | pi 0.0003 | vf 1855.7641 | ent 2.722 | kl 0.0006 | clip 0.003 | lr 1.36e-04 | act 1.00
2026-09-29 16:59:55,096 [INFO] Train | Upd 1100/2000 | epR 439.46 | cov 0.383 | newFree 12765 | invalid  0 | coll  6 | pi -0.0019 | vf 916.7870 | ent 2.689 | kl 0.0010 | clip 0.007 | lr 1.35e-04 | act 1.00
2026-09-29 16:59:58,913 [INFO] Eval  | Upd 1100 | reward 484.36 | coverage 0.422 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 17:00:07,739 [INFO] Train | Upd 1105/2000 | epR 454.66 | cov 0.396 | newFree 13541 | invalid  0 | coll  0 | pi -0.0038 | vf 1176.4025 | ent 2.620 | kl 0.0014 | clip 0.010 | lr 1.34e-04 | act 1.00
2026-09-29 17:00:16,206 [INFO] Train | Upd 1110/2000 | epR 458.25 | cov 0.398 | newFree 12063 | invalid  0 | coll  0 | pi 0.0010 | vf 1147.4034 | ent 2.843 | kl 0.0006 | clip 0.000 | lr 1.34e-04 | act 1.00
2026-09-29 17:00:24,327 [INFO] Train | Upd 1115/2000 | epR 434.16 | cov 0.378 | newFree 11261 | invalid  0 | coll  2 | pi 0.0004 | vf 815.2550 | ent 2.802 | kl 0.0017 | clip 0.020 | lr 1.33e-04 | act 1.00
2026-09-29 17:00:32,570 [INFO] Train | Upd 1120/2000 | epR 426.45 | cov 0.371 | newFree 9390 | invalid  0 | coll 14 | pi 0.0006 | vf 800.0233 | ent 3.073 | kl 0.0003 | clip 0.000 | lr 1.32e-04 | act 1.00
2026-09-29 17:00:40,949 [INFO] Train | Upd 1125/2000 | epR 418.62 | cov 0.364 | newFree 13405 | invalid  0 | coll  0 | pi 0.0004 | vf 1696.9768 | ent 2.648 | kl 0.0008 | clip 0.003 | lr 1.31e-04 | act 1.00
2026-09-29 17:00:44,643 [INFO] Eval  | Upd 1125 | reward 390.76 | coverage 0.363 | steps 120.0 | invalid 0.0 | coll 192.4
2026-09-29 17:00:53,317 [INFO] Train | Upd 1130/2000 | epR 462.95 | cov 0.402 | newFree 13974 | invalid  0 | coll  0 | pi -0.0019 | vf 1222.8542 | ent 2.544 | kl 0.0027 | clip 0.031 | lr 1.31e-04 | act 1.00
2026-09-29 17:01:01,175 [INFO] Train | Upd 1135/2000 | epR 470.36 | cov 0.408 | newFree 12477 | invalid  0 | coll  0 | pi -0.0007 | vf 1245.1350 | ent 2.572 | kl 0.0002 | clip 0.000 | lr 1.30e-04 | act 1.00
2026-09-29 17:01:09,917 [INFO] Train | Upd 1140/2000 | epR 463.29 | cov 0.403 | newFree 13987 | invalid  0 | coll  0 | pi 0.0009 | vf 1703.5626 | ent 2.507 | kl 0.0010 | clip 0.004 | lr 1.29e-04 | act 1.00
2026-09-29 17:01:18,254 [INFO] Train | Upd 1145/2000 | epR 463.35 | cov 0.403 | newFree 11898 | invalid  0 | coll  0 | pi -0.0027 | vf 1031.1001 | ent 2.560 | kl 0.0007 | clip 0.004 | lr 1.28e-04 | act 1.00
2026-09-29 17:01:26,163 [INFO] Train | Upd 1150/2000 | epR 438.44 | cov 0.381 | newFree 10102 | invalid  0 | coll  2 | pi -0.0032 | vf 1040.0485 | ent 3.014 | kl 0.0016 | clip 0.011 | lr 1.28e-04 | act 1.00
2026-09-29 17:01:29,343 [INFO] Eval  | Upd 1150 | reward 466.50 | coverage 0.407 | steps 120.0 | invalid 0.0 | coll 0.8
2026-09-29 17:01:37,470 [INFO] Train | Upd 1155/2000 | epR 443.98 | cov 0.386 | newFree 12965 | invalid  0 | coll  0 | pi -0.0008 | vf 1196.9226 | ent 2.653 | kl 0.0007 | clip 0.001 | lr 1.27e-04 | act 1.00
2026-09-29 17:01:45,841 [INFO] Train | Upd 1160/2000 | epR 471.95 | cov 0.410 | newFree 13895 | invalid  0 | coll  0 | pi 0.0004 | vf 1001.8359 | ent 2.407 | kl 0.0010 | clip 0.004 | lr 1.26e-04 | act 1.00
2026-09-29 17:01:53,849 [INFO] Train | Upd 1165/2000 | epR 470.96 | cov 0.409 | newFree 13478 | invalid  0 | coll  0 | pi -0.0004 | vf 1412.7998 | ent 2.498 | kl 0.0005 | clip 0.001 | lr 1.25e-04 | act 1.00
2026-09-29 17:02:01,841 [INFO] Train | Upd 1170/2000 | epR 472.27 | cov 0.410 | newFree 14579 | invalid  0 | coll  0 | pi -0.0027 | vf 1916.5039 | ent 2.527 | kl 0.0015 | clip 0.008 | lr 1.25e-04 | act 1.00
2026-09-29 17:02:09,908 [INFO] Train | Upd 1175/2000 | epR 443.52 | cov 0.385 | newFree 11915 | invalid  0 | coll  6 | pi 0.0009 | vf 1214.1151 | ent 2.709 | kl 0.0004 | clip 0.000 | lr 1.24e-04 | act 1.00
2026-09-29 17:02:13,040 [INFO] Eval  | Upd 1175 | reward 445.34 | coverage 0.391 | steps 120.0 | invalid 0.0 | coll 2.0
2026-09-29 17:02:21,532 [INFO] Train | Upd 1180/2000 | epR 435.88 | cov 0.379 | newFree 10504 | invalid  0 | coll  0 | pi -0.0009 | vf 848.4118 | ent 2.764 | kl 0.0023 | clip 0.018 | lr 1.23e-04 | act 1.00
2026-09-29 17:02:29,649 [INFO] Train | Upd 1185/2000 | epR 452.55 | cov 0.394 | newFree 13600 | invalid  0 | coll 29 | pi -0.0013 | vf 1789.7972 | ent 2.450 | kl 0.0002 | clip 0.000 | lr 1.22e-04 | act 1.00
2026-09-29 17:02:37,627 [INFO] Train | Upd 1190/2000 | epR 449.37 | cov 0.391 | newFree 12617 | invalid  0 | coll  2 | pi -0.0025 | vf 957.2313 | ent 2.699 | kl 0.0005 | clip 0.002 | lr 1.22e-04 | act 1.00
2026-09-29 17:02:45,926 [INFO] Train | Upd 1195/2000 | epR 451.97 | cov 0.393 | newFree 12118 | invalid  0 | coll  0 | pi -0.0002 | vf 1209.7458 | ent 2.631 | kl 0.0004 | clip 0.000 | lr 1.21e-04 | act 1.00
2026-09-29 17:02:53,879 [INFO] Train | Upd 1200/2000 | epR 452.19 | cov 0.394 | newFree 12732 | invalid  0 | coll 28 | pi -0.0019 | vf 1389.4084 | ent 2.342 | kl 0.0007 | clip 0.004 | lr 1.20e-04 | act 1.00
2026-09-29 17:02:56,963 [INFO] Eval  | Upd 1200 | reward 454.19 | coverage 0.421 | steps 120.0 | invalid 0.0 | coll 224.8
2026-09-29 17:03:05,197 [INFO] Train | Upd 1205/2000 | epR 460.70 | cov 0.401 | newFree 13273 | invalid  0 | coll  0 | pi -0.0009 | vf 1059.5842 | ent 2.329 | kl 0.0002 | clip 0.000 | lr 1.19e-04 | act 1.00
2026-09-29 17:03:13,117 [INFO] Train | Upd 1210/2000 | epR 466.59 | cov 0.406 | newFree 13356 | invalid  0 | coll  0 | pi 0.0003 | vf 1533.0376 | ent 2.259 | kl 0.0005 | clip 0.001 | lr 1.19e-04 | act 1.00
2026-09-29 17:03:21,016 [INFO] Train | Upd 1215/2000 | epR 462.32 | cov 0.402 | newFree 11702 | invalid  0 | coll  0 | pi -0.0010 | vf 1678.9424 | ent 2.592 | kl 0.0005 | clip 0.000 | lr 1.18e-04 | act 1.00
2026-09-29 17:03:29,206 [INFO] Train | Upd 1220/2000 | epR 467.04 | cov 0.406 | newFree 13715 | invalid  0 | coll  2 | pi -0.0007 | vf 962.8919 | ent 2.360 | kl 0.0010 | clip 0.003 | lr 1.17e-04 | act 1.00
2026-09-29 17:03:36,944 [INFO] Train | Upd 1225/2000 | epR 483.69 | cov 0.420 | newFree 13153 | invalid  0 | coll  0 | pi 0.0008 | vf 1192.8142 | ent 2.447 | kl 0.0016 | clip 0.019 | lr 1.16e-04 | act 1.00
2026-09-29 17:03:40,042 [INFO] Eval  | Upd 1225 | reward 460.82 | coverage 0.412 | steps 120.0 | invalid 0.0 | coll 112.4
2026-09-29 17:03:48,016 [INFO] Train | Upd 1230/2000 | epR 480.62 | cov 0.418 | newFree 13269 | invalid  0 | coll  0 | pi -0.0016 | vf 1702.2588 | ent 2.411 | kl 0.0004 | clip 0.001 | lr 1.16e-04 | act 1.00
2026-09-29 17:03:55,819 [INFO] Train | Upd 1235/2000 | epR 490.39 | cov 0.427 | newFree 13600 | invalid  0 | coll  0 | pi -0.0004 | vf 1179.8436 | ent 2.495 | kl 0.0007 | clip 0.002 | lr 1.15e-04 | act 1.00
2026-09-29 17:04:03,501 [INFO] Train | Upd 1240/2000 | epR 514.12 | cov 0.446 | newFree 13689 | invalid  0 | coll  0 | pi 0.0004 | vf 1049.4266 | ent 2.407 | kl 0.0008 | clip 0.003 | lr 1.14e-04 | act 1.00
2026-09-29 17:04:11,444 [INFO] Train | Upd 1245/2000 | epR 495.83 | cov 0.431 | newFree 13113 | invalid  0 | coll  0 | pi -0.0014 | vf 1188.9080 | ent 2.359 | kl 0.0003 | clip 0.000 | lr 1.13e-04 | act 1.00
2026-09-29 17:04:19,316 [INFO] Train | Upd 1250/2000 | epR 483.52 | cov 0.420 | newFree 13487 | invalid  0 | coll  0 | pi 0.0014 | vf 1084.1281 | ent 2.312 | kl 0.0008 | clip 0.007 | lr 1.13e-04 | act 1.00
2026-09-29 17:04:22,446 [INFO] Eval  | Upd 1250 | reward 519.43 | coverage 0.452 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 17:04:30,882 [INFO] Train | Upd 1255/2000 | epR 490.52 | cov 0.426 | newFree 11990 | invalid  0 | coll  0 | pi -0.0003 | vf 1313.0333 | ent 2.640 | kl 0.0007 | clip 0.005 | lr 1.12e-04 | act 1.00
2026-09-29 17:04:38,872 [INFO] Train | Upd 1260/2000 | epR 495.13 | cov 0.431 | newFree 13365 | invalid  0 | coll  0 | pi -0.0019 | vf 2038.7486 | ent 2.535 | kl 0.0004 | clip 0.001 | lr 1.11e-04 | act 1.00
2026-09-29 17:04:46,989 [INFO] Train | Upd 1265/2000 | epR 503.82 | cov 0.437 | newFree 12604 | invalid  0 | coll  8 | pi 0.0005 | vf 1570.4216 | ent 2.440 | kl 0.0002 | clip 0.000 | lr 1.10e-04 | act 1.00
2026-09-29 17:04:54,908 [INFO] Train | Upd 1270/2000 | epR 480.51 | cov 0.417 | newFree 14120 | invalid  0 | coll  0 | pi 0.0005 | vf 1202.1623 | ent 2.413 | kl 0.0009 | clip 0.005 | lr 1.10e-04 | act 1.00
2026-09-29 17:05:02,795 [INFO] Train | Upd 1275/2000 | epR 490.81 | cov 0.426 | newFree 13318 | invalid  0 | coll  0 | pi 0.0013 | vf 1901.4345 | ent 2.660 | kl 0.0005 | clip 0.001 | lr 1.09e-04 | act 1.00
2026-09-29 17:05:06,108 [INFO] Eval  | Upd 1275 | reward 505.60 | coverage 0.453 | steps 120.0 | invalid 0.0 | coll 122.8
2026-09-29 17:05:14,494 [INFO] Train | Upd 1280/2000 | epR 502.00 | cov 0.436 | newFree 13678 | invalid  0 | coll  0 | pi 0.0007 | vf 1308.7115 | ent 2.500 | kl 0.0004 | clip 0.002 | lr 1.08e-04 | act 1.00
2026-09-29 17:05:22,448 [INFO] Train | Upd 1285/2000 | epR 507.07 | cov 0.440 | newFree 15719 | invalid  0 | coll  0 | pi 0.0001 | vf 1366.7339 | ent 2.180 | kl 0.0005 | clip 0.002 | lr 1.07e-04 | act 1.00
2026-09-29 17:05:30,344 [INFO] Train | Upd 1290/2000 | epR 501.45 | cov 0.435 | newFree 13996 | invalid  0 | coll 14 | pi 0.0013 | vf 1752.9666 | ent 2.493 | kl 0.0012 | clip 0.007 | lr 1.07e-04 | act 1.00
2026-09-29 17:05:38,167 [INFO] Train | Upd 1295/2000 | epR 457.15 | cov 0.398 | newFree 15667 | invalid  0 | coll  0 | pi -0.0022 | vf 1313.5684 | ent 2.249 | kl 0.0014 | clip 0.018 | lr 1.06e-04 | act 1.00
2026-09-29 17:05:46,121 [INFO] Train | Upd 1300/2000 | epR 471.91 | cov 0.410 | newFree 14363 | invalid  0 | coll  0 | pi -0.0006 | vf 1522.2013 | ent 2.419 | kl 0.0002 | clip 0.000 | lr 1.05e-04 | act 1.00
2026-09-29 17:05:49,406 [INFO] Eval  | Upd 1300 | reward 441.43 | coverage 0.389 | steps 120.0 | invalid 0.0 | coll 39.6
2026-09-29 17:05:57,627 [INFO] Train | Upd 1305/2000 | epR 481.04 | cov 0.419 | newFree 10080 | invalid  0 | coll  8 | pi 0.0002 | vf 1863.2591 | ent 3.104 | kl 0.0002 | clip 0.000 | lr 1.04e-04 | act 1.00
2026-09-29 17:06:06,070 [INFO] Train | Upd 1310/2000 | epR 455.39 | cov 0.397 | newFree 13128 | invalid  0 | coll  0 | pi 0.0004 | vf 1100.7994 | ent 2.731 | kl 0.0004 | clip 0.000 | lr 1.04e-04 | act 1.00
2026-09-29 17:06:14,069 [INFO] Train | Upd 1315/2000 | epR 473.37 | cov 0.412 | newFree 13138 | invalid  0 | coll  0 | pi 0.0005 | vf 1321.8311 | ent 2.542 | kl 0.0003 | clip 0.000 | lr 1.03e-04 | act 1.00
2026-09-29 17:06:21,750 [INFO] Train | Upd 1320/2000 | epR 480.73 | cov 0.418 | newFree 14496 | invalid  0 | coll  0 | pi 0.0000 | vf 1502.6695 | ent 2.341 | kl 0.0002 | clip 0.000 | lr 1.02e-04 | act 1.00
2026-09-29 17:06:29,549 [INFO] Train | Upd 1325/2000 | epR 473.44 | cov 0.412 | newFree 12454 | invalid  0 | coll  0 | pi -0.0016 | vf 1100.0340 | ent 2.509 | kl 0.0004 | clip 0.000 | lr 1.01e-04 | act 1.00
2026-09-29 17:06:33,166 [INFO] Eval  | Upd 1325 | reward 524.57 | coverage 0.462 | steps 120.0 | invalid 0.0 | coll 47.6
2026-09-29 17:06:41,117 [INFO] Train | Upd 1330/2000 | epR 453.44 | cov 0.394 | newFree 12095 | invalid  0 | coll  0 | pi -0.0004 | vf 1046.2666 | ent 2.656 | kl 0.0004 | clip 0.000 | lr 1.01e-04 | act 1.00
2026-09-29 17:06:49,414 [INFO] Train | Upd 1335/2000 | epR 459.83 | cov 0.400 | newFree 12187 | invalid  0 | coll  0 | pi -0.0003 | vf 1500.2352 | ent 2.674 | kl 0.0001 | clip 0.000 | lr 9.99e-05 | act 1.00
2026-09-29 17:06:57,411 [INFO] Train | Upd 1340/2000 | epR 470.13 | cov 0.409 | newFree 13873 | invalid  0 | coll  0 | pi -0.0009 | vf 1401.2462 | ent 2.298 | kl 0.0007 | clip 0.002 | lr 9.91e-05 | act 1.00
2026-09-29 17:07:05,585 [INFO] Train | Upd 1345/2000 | epR 473.49 | cov 0.412 | newFree 13479 | invalid  0 | coll  2 | pi 0.0003 | vf 1396.5081 | ent 2.382 | kl 0.0003 | clip 0.000 | lr 9.84e-05 | act 1.00
2026-09-29 17:07:13,516 [INFO] Train | Upd 1350/2000 | epR 468.96 | cov 0.408 | newFree 13021 | invalid  0 | coll  0 | pi 0.0005 | vf 2350.3593 | ent 2.563 | kl 0.0004 | clip 0.000 | lr 9.76e-05 | act 1.00
2026-09-29 17:07:16,872 [INFO] Eval  | Upd 1350 | reward 517.93 | coverage 0.450 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 17:07:24,904 [INFO] Train | Upd 1355/2000 | epR 478.25 | cov 0.416 | newFree 12771 | invalid  0 | coll  0 | pi 0.0009 | vf 929.1869 | ent 2.837 | kl 0.0005 | clip 0.001 | lr 9.69e-05 | act 1.00
2026-09-29 17:07:32,794 [INFO] Train | Upd 1360/2000 | epR 486.45 | cov 0.422 | newFree 14600 | invalid  0 | coll  0 | pi 0.0009 | vf 2007.5519 | ent 2.603 | kl 0.0003 | clip 0.000 | lr 9.61e-05 | act 1.00
2026-09-29 17:07:40,444 [INFO] Train | Upd 1365/2000 | epR 487.93 | cov 0.424 | newFree 12366 | invalid  0 | coll  8 | pi -0.0005 | vf 2131.3100 | ent 2.530 | kl 0.0002 | clip 0.000 | lr 9.54e-05 | act 1.00
2026-09-29 17:07:48,458 [INFO] Train | Upd 1370/2000 | epR 491.13 | cov 0.427 | newFree 13698 | invalid  0 | coll  0 | pi 0.0007 | vf 878.4958 | ent 2.424 | kl 0.0002 | clip 0.000 | lr 9.46e-05 | act 1.00
2026-09-29 17:07:56,516 [INFO] Train | Upd 1375/2000 | epR 484.80 | cov 0.421 | newFree 13138 | invalid  0 | coll  0 | pi 0.0009 | vf 1364.0213 | ent 2.543 | kl 0.0003 | clip 0.001 | lr 9.39e-05 | act 1.00
2026-09-29 17:07:59,742 [INFO] Eval  | Upd 1375 | reward 467.68 | coverage 0.419 | steps 120.0 | invalid 0.0 | coll 108.6
2026-09-29 17:08:08,453 [INFO] Train | Upd 1380/2000 | epR 466.38 | cov 0.405 | newFree 13359 | invalid  0 | coll  0 | pi -0.0007 | vf 1878.9702 | ent 2.391 | kl 0.0003 | clip 0.002 | lr 9.31e-05 | act 1.00
2026-09-29 17:08:17,106 [INFO] Train | Upd 1385/2000 | epR 476.94 | cov 0.415 | newFree 12701 | invalid  0 | coll  0 | pi 0.0002 | vf 1729.7493 | ent 2.379 | kl 0.0003 | clip 0.001 | lr 9.24e-05 | act 1.00
2026-09-29 17:08:25,107 [INFO] Train | Upd 1390/2000 | epR 484.34 | cov 0.420 | newFree 13983 | invalid  0 | coll  0 | pi 0.0009 | vf 1302.8212 | ent 2.224 | kl 0.0004 | clip 0.002 | lr 9.16e-05 | act 1.00
2026-09-29 17:08:33,476 [INFO] Train | Upd 1395/2000 | epR 465.57 | cov 0.405 | newFree 12641 | invalid  0 | coll  4 | pi -0.0008 | vf 1249.5014 | ent 2.582 | kl 0.0004 | clip 0.000 | lr 9.09e-05 | act 1.00
2026-09-29 17:08:42,143 [INFO] Train | Upd 1400/2000 | epR 451.74 | cov 0.394 | newFree 13015 | invalid  0 | coll  0 | pi -0.0006 | vf 1583.3336 | ent 2.538 | kl 0.0004 | clip 0.000 | lr 9.01e-05 | act 1.00
2026-09-29 17:08:46,047 [INFO] Eval  | Upd 1400 | reward 380.64 | coverage 0.340 | steps 120.0 | invalid 0.0 | coll 37.4
2026-09-29 17:08:55,769 [INFO] Train | Upd 1405/2000 | epR 460.56 | cov 0.401 | newFree 13387 | invalid  0 | coll  0 | pi 0.0014 | vf 1260.9075 | ent 2.580 | kl 0.0001 | clip 0.000 | lr 8.94e-05 | act 1.00
2026-09-29 17:09:04,102 [INFO] Train | Upd 1410/2000 | epR 475.99 | cov 0.414 | newFree 13762 | invalid  0 | coll  0 | pi -0.0009 | vf 1890.1269 | ent 2.506 | kl 0.0003 | clip 0.001 | lr 8.86e-05 | act 1.00
2026-09-29 17:09:12,120 [INFO] Train | Upd 1415/2000 | epR 490.62 | cov 0.427 | newFree 14501 | invalid  0 | coll  0 | pi -0.0005 | vf 1840.7129 | ent 2.318 | kl 0.0004 | clip 0.001 | lr 8.79e-05 | act 1.00
2026-09-29 17:09:20,014 [INFO] Train | Upd 1420/2000 | epR 467.05 | cov 0.407 | newFree 10329 | invalid  0 | coll 34 | pi -0.0005 | vf 1393.6261 | ent 2.867 | kl 0.0001 | clip 0.000 | lr 8.71e-05 | act 1.00
2026-09-29 17:09:28,095 [INFO] Train | Upd 1425/2000 | epR 467.17 | cov 0.407 | newFree 13983 | invalid  0 | coll  0 | pi -0.0020 | vf 1594.1453 | ent 2.417 | kl 0.0005 | clip 0.001 | lr 8.64e-05 | act 1.00
2026-09-29 17:09:31,381 [INFO] Eval  | Upd 1425 | reward 472.33 | coverage 0.416 | steps 120.0 | invalid 0.0 | coll 26.0
2026-09-29 17:09:39,706 [INFO] Train | Upd 1430/2000 | epR 463.37 | cov 0.403 | newFree 11333 | invalid  0 | coll  0 | pi -0.0008 | vf 1299.0540 | ent 2.586 | kl 0.0004 | clip 0.000 | lr 8.56e-05 | act 1.00
2026-09-29 17:09:47,542 [INFO] Train | Upd 1435/2000 | epR 440.49 | cov 0.383 | newFree 13870 | invalid  0 | coll  0 | pi -0.0003 | vf 1455.6002 | ent 2.408 | kl 0.0001 | clip 0.000 | lr 8.49e-05 | act 1.00
2026-09-29 17:09:55,312 [INFO] Train | Upd 1440/2000 | epR 464.77 | cov 0.404 | newFree 12705 | invalid  0 | coll  0 | pi 0.0004 | vf 1800.9170 | ent 2.585 | kl 0.0003 | clip 0.001 | lr 8.41e-05 | act 1.00
2026-09-29 17:10:03,103 [INFO] Train | Upd 1445/2000 | epR 465.51 | cov 0.406 | newFree 13529 | invalid  0 | coll  0 | pi -0.0002 | vf 1938.2382 | ent 2.494 | kl 0.0001 | clip 0.000 | lr 8.34e-05 | act 1.00
2026-09-29 17:10:11,301 [INFO] Train | Upd 1450/2000 | epR 470.91 | cov 0.410 | newFree 13725 | invalid  0 | coll  0 | pi 0.0010 | vf 1297.8952 | ent 2.456 | kl 0.0003 | clip 0.000 | lr 8.26e-05 | act 1.00
2026-09-29 17:10:14,755 [INFO] Eval  | Upd 1450 | reward 432.71 | coverage 0.398 | steps 120.0 | invalid 0.0 | coll 184.6
2026-09-29 17:10:23,760 [INFO] Train | Upd 1455/2000 | epR 482.90 | cov 0.420 | newFree 11895 | invalid  0 | coll  0 | pi -0.0005 | vf 1454.8839 | ent 2.734 | kl 0.0002 | clip 0.000 | lr 8.19e-05 | act 1.00
2026-09-29 17:10:31,908 [INFO] Train | Upd 1460/2000 | epR 476.38 | cov 0.414 | newFree 13342 | invalid  0 | coll  2 | pi -0.0003 | vf 1126.4176 | ent 2.547 | kl 0.0004 | clip 0.001 | lr 8.11e-05 | act 1.00
2026-09-29 17:10:40,382 [INFO] Train | Upd 1465/2000 | epR 482.39 | cov 0.419 | newFree 13817 | invalid  0 | coll  0 | pi 0.0014 | vf 1685.4442 | ent 2.473 | kl 0.0006 | clip 0.002 | lr 8.04e-05 | act 1.00
2026-09-29 17:10:48,907 [INFO] Train | Upd 1470/2000 | epR 502.43 | cov 0.436 | newFree 13977 | invalid  0 | coll  0 | pi 0.0004 | vf 2248.7404 | ent 2.494 | kl 0.0001 | clip 0.000 | lr 7.96e-05 | act 1.00
2026-09-29 17:10:57,117 [INFO] Train | Upd 1475/2000 | epR 503.25 | cov 0.437 | newFree 12241 | invalid  0 | coll  0 | pi -0.0000 | vf 1326.7112 | ent 2.736 | kl 0.0002 | clip 0.000 | lr 7.89e-05 | act 1.00
2026-09-29 17:11:01,342 [INFO] Eval  | Upd 1475 | reward 495.67 | coverage 0.432 | steps 120.0 | invalid 0.0 | coll 2.0
2026-09-29 17:11:09,971 [INFO] Train | Upd 1480/2000 | epR 473.84 | cov 0.412 | newFree 14094 | invalid  0 | coll  2 | pi -0.0003 | vf 1680.8921 | ent 2.393 | kl 0.0003 | clip 0.000 | lr 7.81e-05 | act 1.00
2026-09-29 17:11:17,905 [INFO] Train | Upd 1485/2000 | epR 460.68 | cov 0.401 | newFree 11889 | invalid  0 | coll  0 | pi 0.0017 | vf 1853.3552 | ent 2.646 | kl 0.0003 | clip 0.000 | lr 7.74e-05 | act 1.00
2026-09-29 17:11:25,800 [INFO] Train | Upd 1490/2000 | epR 466.97 | cov 0.407 | newFree 13102 | invalid  0 | coll  0 | pi -0.0009 | vf 1318.6230 | ent 2.515 | kl 0.0001 | clip 0.000 | lr 7.66e-05 | act 1.00
2026-09-29 17:11:33,791 [INFO] Train | Upd 1495/2000 | epR 459.71 | cov 0.401 | newFree 12305 | invalid  0 | coll  0 | pi 0.0011 | vf 1501.4185 | ent 2.715 | kl 0.0001 | clip 0.000 | lr 7.59e-05 | act 1.00
2026-09-29 17:11:41,876 [INFO] Train | Upd 1500/2000 | epR 459.93 | cov 0.401 | newFree 13229 | invalid  0 | coll  4 | pi 0.0002 | vf 2028.3364 | ent 2.465 | kl 0.0007 | clip 0.001 | lr 7.51e-05 | act 1.00
2026-09-29 17:11:45,112 [INFO] Eval  | Upd 1500 | reward 522.22 | coverage 0.455 | steps 120.0 | invalid 0.0 | coll 1.0
2026-09-29 17:11:53,181 [INFO] Train | Upd 1505/2000 | epR 477.05 | cov 0.415 | newFree 14020 | invalid  0 | coll  0 | pi 0.0006 | vf 1139.1252 | ent 2.417 | kl 0.0001 | clip 0.000 | lr 7.44e-05 | act 1.00
2026-09-29 17:12:00,737 [INFO] Train | Upd 1510/2000 | epR 479.06 | cov 0.416 | newFree 14504 | invalid  0 | coll  0 | pi 0.0000 | vf 1170.3295 | ent 2.192 | kl 0.0001 | clip 0.000 | lr 7.37e-05 | act 1.00
2026-09-29 17:12:08,476 [INFO] Train | Upd 1515/2000 | epR 489.77 | cov 0.426 | newFree 15033 | invalid  0 | coll  0 | pi -0.0005 | vf 2565.1888 | ent 2.254 | kl 0.0002 | clip 0.000 | lr 7.29e-05 | act 1.00
2026-09-29 17:12:16,488 [INFO] Train | Upd 1520/2000 | epR 499.82 | cov 0.434 | newFree 14488 | invalid  0 | coll  0 | pi 0.0007 | vf 1595.4624 | ent 2.140 | kl 0.0001 | clip 0.000 | lr 7.22e-05 | act 1.00
2026-09-29 17:12:25,903 [INFO] Train | Upd 1525/2000 | epR 477.59 | cov 0.415 | newFree 12391 | invalid  0 | coll  0 | pi -0.0007 | vf 1491.0016 | ent 2.491 | kl 0.0002 | clip 0.000 | lr 7.14e-05 | act 1.00
2026-09-29 17:12:29,845 [INFO] Eval  | Upd 1525 | reward 425.55 | coverage 0.387 | steps 120.0 | invalid 0.0 | coll 154.4
2026-09-29 17:12:38,939 [INFO] Train | Upd 1530/2000 | epR 443.86 | cov 0.387 | newFree 11035 | invalid  0 | coll  0 | pi -0.0003 | vf 1965.1472 | ent 2.920 | kl 0.0002 | clip 0.000 | lr 7.07e-05 | act 1.00
2026-09-29 17:12:47,030 [INFO] Train | Upd 1535/2000 | epR 449.10 | cov 0.392 | newFree 13740 | invalid  0 | coll  0 | pi -0.0000 | vf 1254.3290 | ent 2.333 | kl 0.0001 | clip 0.000 | lr 6.99e-05 | act 1.00
2026-09-29 17:12:54,790 [INFO] Train | Upd 1540/2000 | epR 479.55 | cov 0.417 | newFree 14693 | invalid  0 | coll  0 | pi 0.0016 | vf 1651.5742 | ent 2.303 | kl 0.0002 | clip 0.000 | lr 6.92e-05 | act 1.00
2026-09-29 17:13:02,894 [INFO] Train | Upd 1545/2000 | epR 484.25 | cov 0.420 | newFree 14242 | invalid  0 | coll  0 | pi -0.0001 | vf 1330.0530 | ent 2.428 | kl 0.0001 | clip 0.000 | lr 6.84e-05 | act 1.00
2026-09-29 17:13:11,307 [INFO] Train | Upd 1550/2000 | epR 470.62 | cov 0.409 | newFree 13861 | invalid  0 | coll  0 | pi -0.0002 | vf 1547.5944 | ent 2.475 | kl 0.0001 | clip 0.000 | lr 6.77e-05 | act 1.00
2026-09-29 17:13:14,636 [INFO] Eval  | Upd 1550 | reward 464.10 | coverage 0.406 | steps 120.0 | invalid 0.0 | coll 0.8
2026-09-29 17:13:22,646 [INFO] Train | Upd 1555/2000 | epR 464.32 | cov 0.404 | newFree 14331 | invalid  0 | coll  0 | pi -0.0016 | vf 1546.1865 | ent 2.390 | kl 0.0001 | clip 0.000 | lr 6.69e-05 | act 1.00
2026-09-29 17:13:30,944 [INFO] Train | Upd 1560/2000 | epR 456.30 | cov 0.397 | newFree 13299 | invalid  0 | coll  0 | pi -0.0014 | vf 1760.5421 | ent 2.388 | kl 0.0004 | clip 0.000 | lr 6.62e-05 | act 1.00
2026-09-29 17:13:39,036 [INFO] Train | Upd 1565/2000 | epR 457.41 | cov 0.398 | newFree 11988 | invalid  0 | coll  0 | pi 0.0003 | vf 1419.6516 | ent 2.553 | kl 0.0001 | clip 0.000 | lr 6.54e-05 | act 1.00
2026-09-29 17:13:47,158 [INFO] Train | Upd 1570/2000 | epR 448.79 | cov 0.391 | newFree 12034 | invalid  0 | coll  0 | pi 0.0006 | vf 1487.8337 | ent 2.606 | kl 0.0001 | clip 0.000 | lr 6.46e-05 | act 1.00
2026-09-29 17:13:55,624 [INFO] Train | Upd 1575/2000 | epR 461.87 | cov 0.402 | newFree 11612 | invalid  0 | coll  0 | pi 0.0001 | vf 1311.4591 | ent 2.844 | kl 0.0001 | clip 0.000 | lr 6.39e-05 | act 1.00
2026-09-29 17:13:59,304 [INFO] Eval  | Upd 1575 | reward 498.95 | coverage 0.436 | steps 120.0 | invalid 0.0 | coll 14.0
2026-09-29 17:14:07,900 [INFO] Train | Upd 1580/2000 | epR 470.28 | cov 0.409 | newFree 13388 | invalid  0 | coll  0 | pi -0.0005 | vf 1461.3463 | ent 2.504 | kl 0.0001 | clip 0.000 | lr 6.32e-05 | act 1.00
2026-09-29 17:14:15,636 [INFO] Train | Upd 1585/2000 | epR 464.33 | cov 0.404 | newFree 13854 | invalid  0 | coll  0 | pi -0.0004 | vf 1369.1901 | ent 2.359 | kl 0.0005 | clip 0.002 | lr 6.24e-05 | act 1.00
2026-09-29 17:14:23,312 [INFO] Train | Upd 1590/2000 | epR 441.40 | cov 0.384 | newFree 13134 | invalid  0 | coll  0 | pi -0.0004 | vf 1829.7682 | ent 2.392 | kl 0.0001 | clip 0.000 | lr 6.16e-05 | act 1.00
2026-09-29 17:14:31,253 [INFO] Train | Upd 1595/2000 | epR 450.42 | cov 0.392 | newFree 13609 | invalid  0 | coll  0 | pi -0.0005 | vf 1488.9220 | ent 2.266 | kl 0.0001 | clip 0.000 | lr 6.09e-05 | act 1.00
2026-09-29 17:14:38,956 [INFO] Train | Upd 1600/2000 | epR 463.90 | cov 0.404 | newFree 10572 | invalid  0 | coll  0 | pi -0.0005 | vf 1028.0300 | ent 2.904 | kl 0.0002 | clip 0.000 | lr 6.01e-05 | act 1.00
2026-09-29 17:14:42,203 [INFO] Eval  | Upd 1600 | reward 484.07 | coverage 0.422 | steps 120.0 | invalid 0.0 | coll 0.8
2026-09-29 17:14:52,009 [INFO] Train | Upd 1605/2000 | epR 461.09 | cov 0.402 | newFree 13049 | invalid  0 | coll 12 | pi -0.0006 | vf 1733.4706 | ent 2.570 | kl 0.0001 | clip 0.000 | lr 5.94e-05 | act 1.00
2026-09-29 17:15:00,321 [INFO] Train | Upd 1610/2000 | epR 479.35 | cov 0.417 | newFree 13136 | invalid  0 | coll  0 | pi 0.0002 | vf 1232.7153 | ent 2.371 | kl 0.0001 | clip 0.000 | lr 5.86e-05 | act 1.00
2026-09-29 17:15:08,137 [INFO] Train | Upd 1615/2000 | epR 488.97 | cov 0.425 | newFree 13370 | invalid  0 | coll  0 | pi 0.0003 | vf 1236.0710 | ent 2.504 | kl 0.0001 | clip 0.000 | lr 5.79e-05 | act 1.00
2026-09-29 17:15:16,537 [INFO] Train | Upd 1620/2000 | epR 481.83 | cov 0.419 | newFree 13518 | invalid  0 | coll  2 | pi -0.0009 | vf 2349.0487 | ent 2.566 | kl 0.0001 | clip 0.000 | lr 5.71e-05 | act 1.00
2026-09-29 17:15:24,612 [INFO] Train | Upd 1625/2000 | epR 467.06 | cov 0.406 | newFree 13935 | invalid  0 | coll  2 | pi 0.0000 | vf 1559.8012 | ent 2.385 | kl 0.0001 | clip 0.000 | lr 5.64e-05 | act 1.00
2026-09-29 17:15:28,075 [INFO] Eval  | Upd 1625 | reward 465.21 | coverage 0.411 | steps 120.0 | invalid 0.0 | coll 54.8
2026-09-29 17:15:35,732 [INFO] Train | Upd 1630/2000 | epR 464.39 | cov 0.404 | newFree 14908 | invalid  0 | coll  0 | pi -0.0000 | vf 1341.5466 | ent 2.385 | kl 0.0001 | clip 0.000 | lr 5.56e-05 | act 1.00
2026-09-29 17:15:43,193 [INFO] Train | Upd 1635/2000 | epR 476.45 | cov 0.415 | newFree 14134 | invalid  0 | coll  0 | pi 0.0005 | vf 2226.9976 | ent 2.356 | kl 0.0002 | clip 0.000 | lr 5.49e-05 | act 1.00
2026-09-29 17:15:50,715 [INFO] Train | Upd 1640/2000 | epR 480.20 | cov 0.418 | newFree 14846 | invalid  0 | coll  0 | pi 0.0011 | vf 1158.6104 | ent 2.456 | kl 0.0001 | clip 0.000 | lr 5.41e-05 | act 1.00
2026-09-29 17:15:58,237 [INFO] Train | Upd 1645/2000 | epR 483.99 | cov 0.422 | newFree 14037 | invalid  0 | coll  0 | pi -0.0002 | vf 1008.0311 | ent 2.511 | kl 0.0001 | clip 0.000 | lr 5.34e-05 | act 1.00
2026-09-29 17:16:05,909 [INFO] Train | Upd 1650/2000 | epR 446.35 | cov 0.389 | newFree 8819 | invalid  0 | coll  0 | pi -0.0007 | vf 1297.6567 | ent 3.230 | kl 0.0002 | clip 0.000 | lr 5.26e-05 | act 1.00
2026-09-29 17:16:08,968 [INFO] Eval  | Upd 1650 | reward 492.42 | coverage 0.431 | steps 120.0 | invalid 0.0 | coll 29.6
2026-09-29 17:16:16,791 [INFO] Train | Upd 1655/2000 | epR 444.96 | cov 0.388 | newFree 13304 | invalid  0 | coll  0 | pi -0.0001 | vf 1573.2362 | ent 2.459 | kl 0.0001 | clip 0.000 | lr 5.19e-05 | act 1.00
2026-09-29 17:16:24,276 [INFO] Train | Upd 1660/2000 | epR 479.95 | cov 0.417 | newFree 14044 | invalid  0 | coll  0 | pi -0.0004 | vf 1582.4929 | ent 2.249 | kl 0.0001 | clip 0.000 | lr 5.11e-05 | act 1.00
2026-09-29 17:16:31,801 [INFO] Train | Upd 1665/2000 | epR 464.62 | cov 0.404 | newFree 12505 | invalid  0 | coll  0 | pi -0.0006 | vf 1857.3651 | ent 2.675 | kl 0.0003 | clip 0.000 | lr 5.04e-05 | act 1.00
2026-09-29 17:16:39,436 [INFO] Train | Upd 1670/2000 | epR 456.92 | cov 0.398 | newFree 11963 | invalid  0 | coll 200 | pi -0.0003 | vf 1413.6031 | ent 2.496 | kl 0.0001 | clip 0.000 | lr 4.96e-05 | act 1.00
2026-09-29 17:16:47,805 [INFO] Train | Upd 1675/2000 | epR 459.42 | cov 0.403 | newFree 12794 | invalid  0 | coll  0 | pi -0.0002 | vf 1360.5005 | ent 2.589 | kl 0.0001 | clip 0.000 | lr 4.89e-05 | act 1.00
2026-09-29 17:16:51,009 [INFO] Eval  | Upd 1675 | reward 416.70 | coverage 0.389 | steps 120.0 | invalid 0.0 | coll 244.8
2026-09-29 17:16:59,282 [INFO] Train | Upd 1680/2000 | epR 474.54 | cov 0.414 | newFree 14577 | invalid  0 | coll  0 | pi 0.0003 | vf 1756.8039 | ent 2.465 | kl 0.0001 | clip 0.000 | lr 4.81e-05 | act 1.00
2026-09-29 17:17:06,964 [INFO] Train | Upd 1685/2000 | epR 464.29 | cov 0.404 | newFree 12220 | invalid  0 | coll 20 | pi 0.0003 | vf 1583.9972 | ent 2.481 | kl 0.0000 | clip 0.000 | lr 4.74e-05 | act 1.00
2026-09-29 17:17:15,309 [INFO] Train | Upd 1690/2000 | epR 476.86 | cov 0.415 | newFree 14226 | invalid  0 | coll  0 | pi -0.0003 | vf 1150.1400 | ent 2.377 | kl 0.0001 | clip 0.000 | lr 4.66e-05 | act 1.00
2026-09-29 17:17:24,002 [INFO] Train | Upd 1695/2000 | epR 502.40 | cov 0.437 | newFree 13857 | invalid  0 | coll  1 | pi 0.0022 | vf 2031.7737 | ent 2.394 | kl 0.0003 | clip 0.000 | lr 4.59e-05 | act 1.00
2026-09-29 17:17:32,302 [INFO] Train | Upd 1700/2000 | epR 489.51 | cov 0.425 | newFree 13234 | invalid  0 | coll  0 | pi -0.0006 | vf 1248.8306 | ent 2.309 | kl 0.0001 | clip 0.000 | lr 4.51e-05 | act 1.00
2026-09-29 17:17:36,449 [INFO] Eval  | Upd 1700 | reward 472.62 | coverage 0.422 | steps 120.0 | invalid 0.0 | coll 100.0
2026-09-29 17:17:45,077 [INFO] Train | Upd 1705/2000 | epR 473.13 | cov 0.411 | newFree 15267 | invalid  0 | coll  0 | pi -0.0005 | vf 1207.7076 | ent 2.222 | kl 0.0004 | clip 0.000 | lr 4.44e-05 | act 1.00
2026-09-29 17:17:53,365 [INFO] Train | Upd 1710/2000 | epR 468.52 | cov 0.408 | newFree 12322 | invalid  0 | coll  0 | pi -0.0000 | vf 2198.0500 | ent 2.607 | kl 0.0002 | clip 0.000 | lr 4.36e-05 | act 1.00
2026-09-29 17:18:01,687 [INFO] Train | Upd 1715/2000 | epR 449.65 | cov 0.391 | newFree 11710 | invalid  0 | coll  0 | pi -0.0021 | vf 1193.7227 | ent 2.751 | kl 0.0003 | clip 0.001 | lr 4.29e-05 | act 1.00
2026-09-29 17:18:09,996 [INFO] Train | Upd 1720/2000 | epR 424.97 | cov 0.370 | newFree 11863 | invalid  0 | coll  0 | pi -0.0003 | vf 1466.1709 | ent 2.454 | kl 0.0001 | clip 0.000 | lr 4.21e-05 | act 1.00
2026-09-29 17:18:18,465 [INFO] Train | Upd 1725/2000 | epR 468.41 | cov 0.407 | newFree 13760 | invalid  0 | coll  0 | pi -0.0008 | vf 2335.7711 | ent 2.428 | kl 0.0001 | clip 0.000 | lr 4.14e-05 | act 1.00
2026-09-29 17:18:21,730 [INFO] Eval  | Upd 1725 | reward 363.46 | coverage 0.319 | steps 120.0 | invalid 0.0 | coll 1.6
2026-09-29 17:18:30,198 [INFO] Train | Upd 1730/2000 | epR 456.68 | cov 0.397 | newFree 10282 | invalid  0 | coll  6 | pi -0.0001 | vf 1158.3820 | ent 2.889 | kl 0.0001 | clip 0.000 | lr 4.06e-05 | act 1.00
2026-09-29 17:18:38,465 [INFO] Train | Upd 1735/2000 | epR 444.99 | cov 0.388 | newFree 11474 | invalid  0 | coll 18 | pi -0.0002 | vf 738.3025 | ent 2.715 | kl 0.0002 | clip 0.000 | lr 3.99e-05 | act 1.00
2026-09-29 17:18:46,963 [INFO] Train | Upd 1740/2000 | epR 462.79 | cov 0.403 | newFree 11024 | invalid  0 | coll  0 | pi 0.0001 | vf 1537.3919 | ent 2.839 | kl 0.0001 | clip 0.000 | lr 3.91e-05 | act 1.00
2026-09-29 17:18:55,775 [INFO] Train | Upd 1745/2000 | epR 467.13 | cov 0.406 | newFree 13081 | invalid  0 | coll  0 | pi -0.0006 | vf 1102.4158 | ent 2.409 | kl 0.0001 | clip 0.000 | lr 3.84e-05 | act 1.00
2026-09-29 17:19:04,179 [INFO] Train | Upd 1750/2000 | epR 476.80 | cov 0.414 | newFree 12929 | invalid  0 | coll 10 | pi 0.0005 | vf 1251.8917 | ent 2.586 | kl 0.0000 | clip 0.000 | lr 3.76e-05 | act 1.00
2026-09-29 17:19:07,396 [INFO] Eval  | Upd 1750 | reward 480.91 | coverage 0.419 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 17:19:15,968 [INFO] Train | Upd 1755/2000 | epR 474.22 | cov 0.415 | newFree 10314 | invalid  0 | coll 204 | pi -0.0002 | vf 1329.4581 | ent 2.773 | kl 0.0001 | clip 0.000 | lr 3.69e-05 | act 1.00
2026-09-29 17:19:24,604 [INFO] Train | Upd 1760/2000 | epR 466.18 | cov 0.407 | newFree 11473 | invalid  0 | coll  2 | pi -0.0000 | vf 1921.0612 | ent 2.862 | kl 0.0001 | clip 0.000 | lr 3.62e-05 | act 1.00
2026-09-29 17:19:32,916 [INFO] Train | Upd 1765/2000 | epR 451.84 | cov 0.394 | newFree 12687 | invalid  0 | coll  8 | pi -0.0003 | vf 1556.1335 | ent 2.848 | kl 0.0001 | clip 0.000 | lr 3.54e-05 | act 1.00
2026-09-29 17:19:41,270 [INFO] Train | Upd 1770/2000 | epR 443.00 | cov 0.388 | newFree 10737 | invalid  0 | coll  0 | pi 0.0003 | vf 1423.0515 | ent 2.921 | kl 0.0001 | clip 0.000 | lr 3.47e-05 | act 1.00
2026-09-29 17:19:49,701 [INFO] Train | Upd 1775/2000 | epR 447.94 | cov 0.390 | newFree 14198 | invalid  0 | coll  0 | pi -0.0007 | vf 1526.0432 | ent 2.400 | kl 0.0001 | clip 0.000 | lr 3.39e-05 | act 1.00
2026-09-29 17:19:52,960 [INFO] Eval  | Upd 1775 | reward 476.06 | coverage 0.416 | steps 120.0 | invalid 0.0 | coll 3.6
2026-09-29 17:20:01,514 [INFO] Train | Upd 1780/2000 | epR 465.73 | cov 0.405 | newFree 11971 | invalid  0 | coll  0 | pi 0.0003 | vf 1359.9931 | ent 2.749 | kl 0.0000 | clip 0.000 | lr 3.32e-05 | act 1.00
2026-09-29 17:20:09,876 [INFO] Train | Upd 1785/2000 | epR 469.43 | cov 0.408 | newFree 13462 | invalid  0 | coll  0 | pi 0.0003 | vf 1384.3273 | ent 2.467 | kl 0.0004 | clip 0.001 | lr 3.24e-05 | act 1.00
2026-09-29 17:20:19,039 [INFO] Train | Upd 1790/2000 | epR 452.27 | cov 0.395 | newFree 13207 | invalid  0 | coll 50 | pi 0.0004 | vf 1048.9749 | ent 2.603 | kl 0.0001 | clip 0.000 | lr 3.17e-05 | act 1.00
2026-09-29 17:20:27,777 [INFO] Train | Upd 1795/2000 | epR 472.26 | cov 0.412 | newFree 13310 | invalid  0 | coll  0 | pi 0.0003 | vf 1032.5945 | ent 2.600 | kl 0.0000 | clip 0.000 | lr 3.09e-05 | act 1.00
2026-09-29 17:20:36,275 [INFO] Train | Upd 1800/2000 | epR 490.59 | cov 0.427 | newFree 12408 | invalid  0 | coll  0 | pi 0.0001 | vf 1434.9239 | ent 2.612 | kl 0.0000 | clip 0.000 | lr 3.02e-05 | act 1.00
2026-09-29 17:20:40,186 [INFO] Eval  | Upd 1800 | reward 458.79 | coverage 0.411 | steps 120.0 | invalid 0.0 | coll 106.8
2026-09-29 17:20:49,042 [INFO] Train | Upd 1805/2000 | epR 479.06 | cov 0.418 | newFree 13319 | invalid  0 | coll  0 | pi 0.0002 | vf 1214.0105 | ent 2.578 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:20:57,470 [INFO] Train | Upd 1810/2000 | epR 483.41 | cov 0.421 | newFree 13866 | invalid  0 | coll  0 | pi -0.0002 | vf 1043.9697 | ent 2.480 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:21:06,007 [INFO] Train | Upd 1815/2000 | epR 480.42 | cov 0.418 | newFree 13090 | invalid  0 | coll  0 | pi -0.0000 | vf 1499.3576 | ent 2.656 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:21:14,448 [INFO] Train | Upd 1820/2000 | epR 458.36 | cov 0.399 | newFree 14848 | invalid  0 | coll  0 | pi -0.0009 | vf 1361.2359 | ent 2.423 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:21:23,454 [INFO] Train | Upd 1825/2000 | epR 450.10 | cov 0.392 | newFree 10539 | invalid  0 | coll  0 | pi -0.0005 | vf 1180.1475 | ent 3.037 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:21:26,937 [INFO] Eval  | Upd 1825 | reward 442.30 | coverage 0.387 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 17:21:35,556 [INFO] Train | Upd 1830/2000 | epR 458.11 | cov 0.399 | newFree 14658 | invalid  0 | coll  0 | pi 0.0005 | vf 1579.0122 | ent 2.256 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:21:43,879 [INFO] Train | Upd 1835/2000 | epR 489.14 | cov 0.425 | newFree 13659 | invalid  0 | coll  0 | pi -0.0000 | vf 1001.3441 | ent 2.522 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:21:52,546 [INFO] Train | Upd 1840/2000 | epR 472.09 | cov 0.411 | newFree 14446 | invalid  0 | coll  2 | pi 0.0003 | vf 1366.9197 | ent 2.556 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:22:01,024 [INFO] Train | Upd 1845/2000 | epR 493.52 | cov 0.429 | newFree 13858 | invalid  0 | coll  0 | pi -0.0003 | vf 2070.0945 | ent 2.529 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:22:09,526 [INFO] Train | Upd 1850/2000 | epR 494.27 | cov 0.429 | newFree 13242 | invalid  0 | coll  0 | pi -0.0002 | vf 1227.1834 | ent 2.547 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:22:13,427 [INFO] Eval  | Upd 1850 | reward 404.28 | coverage 0.374 | steps 120.0 | invalid 0.0 | coll 192.2
2026-09-29 17:22:21,947 [INFO] Train | Upd 1855/2000 | epR 480.43 | cov 0.418 | newFree 12742 | invalid  0 | coll  6 | pi -0.0000 | vf 1504.1238 | ent 2.609 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:22:30,337 [INFO] Train | Upd 1860/2000 | epR 483.98 | cov 0.422 | newFree 15127 | invalid  0 | coll  0 | pi 0.0002 | vf 1979.5110 | ent 2.415 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:22:38,633 [INFO] Train | Upd 1865/2000 | epR 470.45 | cov 0.411 | newFree 14180 | invalid  0 | coll  0 | pi -0.0001 | vf 1139.9032 | ent 2.584 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:22:47,049 [INFO] Train | Upd 1870/2000 | epR 452.33 | cov 0.395 | newFree 13921 | invalid  0 | coll  4 | pi -0.0001 | vf 1154.5852 | ent 2.759 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:22:55,577 [INFO] Train | Upd 1875/2000 | epR 455.86 | cov 0.398 | newFree 12019 | invalid  0 | coll  2 | pi -0.0001 | vf 2070.2542 | ent 2.734 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:22:58,884 [INFO] Eval  | Upd 1875 | reward 480.21 | coverage 0.420 | steps 120.0 | invalid 0.0 | coll 2.0
2026-09-29 17:23:07,462 [INFO] Train | Upd 1880/2000 | epR 458.09 | cov 0.399 | newFree 14302 | invalid  0 | coll  2 | pi -0.0001 | vf 1347.5029 | ent 2.416 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:23:15,880 [INFO] Train | Upd 1885/2000 | epR 453.22 | cov 0.395 | newFree 13413 | invalid  0 | coll  0 | pi -0.0001 | vf 1202.1933 | ent 2.807 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:23:24,802 [INFO] Train | Upd 1890/2000 | epR 478.31 | cov 0.417 | newFree 15047 | invalid  0 | coll  0 | pi 0.0007 | vf 1853.0018 | ent 2.451 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:23:33,214 [INFO] Train | Upd 1895/2000 | epR 474.18 | cov 0.413 | newFree 13671 | invalid  0 | coll  0 | pi -0.0000 | vf 1097.6815 | ent 2.631 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:23:41,483 [INFO] Train | Upd 1900/2000 | epR 443.34 | cov 0.387 | newFree 13157 | invalid  0 | coll  0 | pi 0.0009 | vf 979.7572 | ent 2.681 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:23:44,744 [INFO] Eval  | Upd 1900 | reward 448.82 | coverage 0.396 | steps 120.0 | invalid 0.0 | coll 41.0
2026-09-29 17:23:53,369 [INFO] Train | Upd 1905/2000 | epR 443.60 | cov 0.386 | newFree 11829 | invalid  0 | coll 10 | pi -0.0000 | vf 1848.5866 | ent 2.929 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:24:01,943 [INFO] Train | Upd 1910/2000 | epR 455.51 | cov 0.396 | newFree 13146 | invalid  0 | coll  0 | pi -0.0004 | vf 1453.6227 | ent 2.660 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:24:10,653 [INFO] Train | Upd 1915/2000 | epR 451.34 | cov 0.393 | newFree 12548 | invalid  0 | coll 18 | pi 0.0001 | vf 1408.6206 | ent 2.708 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:24:19,417 [INFO] Train | Upd 1920/2000 | epR 444.84 | cov 0.387 | newFree 12749 | invalid  0 | coll  0 | pi 0.0003 | vf 1185.3335 | ent 2.679 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:24:27,905 [INFO] Train | Upd 1925/2000 | epR 467.54 | cov 0.406 | newFree 13230 | invalid  0 | coll  6 | pi -0.0006 | vf 1124.1480 | ent 2.640 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:24:31,569 [INFO] Eval  | Upd 1925 | reward 512.46 | coverage 0.446 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 17:24:40,518 [INFO] Train | Upd 1930/2000 | epR 458.96 | cov 0.399 | newFree 12893 | invalid  0 | coll  0 | pi -0.0005 | vf 1258.6346 | ent 2.468 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:24:48,791 [INFO] Train | Upd 1935/2000 | epR 474.62 | cov 0.413 | newFree 14089 | invalid  0 | coll  0 | pi -0.0002 | vf 1395.6608 | ent 2.449 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:24:57,509 [INFO] Train | Upd 1940/2000 | epR 480.85 | cov 0.418 | newFree 12135 | invalid  0 | coll  0 | pi -0.0003 | vf 1513.4158 | ent 2.841 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:25:06,317 [INFO] Train | Upd 1945/2000 | epR 444.62 | cov 0.388 | newFree 13403 | invalid  0 | coll  2 | pi -0.0002 | vf 1467.7140 | ent 2.664 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:25:14,679 [INFO] Train | Upd 1950/2000 | epR 442.82 | cov 0.386 | newFree 13040 | invalid  0 | coll  0 | pi -0.0003 | vf 1876.9389 | ent 2.732 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:25:18,019 [INFO] Eval  | Upd 1950 | reward 428.93 | coverage 0.386 | steps 120.0 | invalid 0.0 | coll 116.0
2026-09-29 17:25:26,594 [INFO] Train | Upd 1955/2000 | epR 469.26 | cov 0.408 | newFree 13415 | invalid  0 | coll  0 | pi -0.0001 | vf 1220.9132 | ent 2.417 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:25:35,432 [INFO] Train | Upd 1960/2000 | epR 458.34 | cov 0.399 | newFree 12537 | invalid  0 | coll 14 | pi -0.0000 | vf 1476.5805 | ent 2.818 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:25:43,767 [INFO] Train | Upd 1965/2000 | epR 462.22 | cov 0.403 | newFree 14785 | invalid  0 | coll  0 | pi -0.0001 | vf 1949.7449 | ent 2.415 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:25:52,618 [INFO] Train | Upd 1970/2000 | epR 452.83 | cov 0.395 | newFree 10015 | invalid  0 | coll  8 | pi 0.0001 | vf 810.3648 | ent 3.301 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:26:01,457 [INFO] Train | Upd 1975/2000 | epR 451.65 | cov 0.394 | newFree 13219 | invalid  0 | coll  0 | pi 0.0007 | vf 1139.3001 | ent 2.499 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:26:04,818 [INFO] Eval  | Upd 1975 | reward 494.31 | coverage 0.431 | steps 120.0 | invalid 0.0 | coll 0.0
2026-09-29 17:26:13,533 [INFO] Train | Upd 1980/2000 | epR 480.20 | cov 0.418 | newFree 13033 | invalid  0 | coll 17 | pi -0.0010 | vf 2018.4543 | ent 2.567 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:26:22,881 [INFO] Train | Upd 1985/2000 | epR 491.78 | cov 0.428 | newFree 14866 | invalid  0 | coll  0 | pi -0.0001 | vf 1447.1357 | ent 2.554 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:26:32,653 [INFO] Train | Upd 1990/2000 | epR 476.59 | cov 0.415 | newFree 15544 | invalid  0 | coll  0 | pi -0.0007 | vf 1573.8306 | ent 2.387 | kl 0.0000 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:26:42,073 [INFO] Train | Upd 1995/2000 | epR 478.60 | cov 0.417 | newFree 13812 | invalid  0 | coll  0 | pi -0.0002 | vf 1747.8600 | ent 2.510 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:26:51,178 [INFO] Train | Upd 2000/2000 | epR 480.39 | cov 0.418 | newFree 13744 | invalid  0 | coll  0 | pi -0.0006 | vf 1019.4075 | ent 2.553 | kl 0.0001 | clip 0.000 | lr 3.00e-05 | act 1.00
2026-09-29 17:26:55,129 [INFO] Eval  | Upd 2000 | reward 466.38 | coverage 0.406 | steps 120.0 | invalid 0.0 | coll 0.4
[exit 0]


## Cell 27 id=354fdf35 type=markdown execution=None

## 13. 결과 확인

학습이 끝나면 마지막 학습·평가 행과 체크포인트를 요약한다. 자세한 분석과 에피소드 시각화는 `02_analyze_visualize.ipynb`에서 한다.

## Cell 28 id=cc23e4c5 type=code execution=19

# ---- 13.1 핵심 로그 ----
if not DRY_RUN:
    nb.summarize_run(started)
else:
    print('DRY_RUN=True: 학습을 실행하지 않았습니다')

Saved output:

run dir : runs\masked_ippo_frontier_20260929_162719  (2000 train rows, 80 eval rows)
last train update 2000: reward 480.3884031236172, coverage 0.41791639871382635, invalid 0, collisions 0
best eval (update 800): coverage 0.46315112540192926, reward 532.6638716205955
checkpoint best_masked_ippo_frontier.pth: 3,004,639 B, 2026-09-29 16:51
checkpoint last_masked_ippo_frontier.pth: 3,004,447 B, 2026-09-29 17:26


## Cell 29 id=7525df35 type=code execution=20

# ---- 13.2 방금 학습한 모델로 에피소드 시뮬레이션 ----
from IPython.display import Image, display

SIM_CHECKPOINT = "best"     # 이번 학습이 만든 체크포인트. "best" | "last"
SIM_STEPS = 200             # 에피소드 최대 스텝(넉넉히 잡아 target_coverage 도달 여부도 본다)
SIM_STOCHASTIC = False      # True면 argmax 대신 확률적으로 행동 샘플링
SIM_OUT_DIR = f"visualizations/{RUN_NAME if 'RUN_NAME' in dir() else 'notebook_ep'}_{time.strftime('%Y%m%d_%H%M%S')}"

nb.list_checkpoints()  # SIM_CHECKPOINT가 가리킬 파일을 실행 전에 확인

sim_args = ["--policy", "trained", "--checkpoint", SIM_CHECKPOINT, "--steps", SIM_STEPS,
            "--gif", "--smooth-frames", "--speed", 1.0, "--log-every", 5, "--out-dir", SIM_OUT_DIR]
if SIM_STOCHASTIC:
    sim_args.append("--stochastic")
rc = nb.run_streaming([nb.PYTHON, "-u", "visualize_episode.py", *sim_args], "visualize_episode", dry_run=DRY_RUN)

gif = ROOT / SIM_OUT_DIR / "episode.gif"
if gif.exists():
    display(Image(filename=str(gif)))
for name in ("final_map.png", "coverage_curve.png", "reward_curve.png"):
    png = ROOT / SIM_OUT_DIR / name
    if png.exists():
        display(Image(filename=str(png)))


Saved output:

name                                              size  mtime
best_masked_ippo_frontier.pth              3,004,639 B  2026-09-29 16:51  <- best
last_masked_ippo_frontier.pth              3,004,447 B  2026-09-29 17:26  <- last
CHECKPOINT = "best" 또는 "last"로 지정하면 위에서 표시된 파일을 자동으로 고른다. 직접 경로도 그대로 쓸 수 있다.
$ c:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe -u visualize_episode.py --policy trained --checkpoint best --steps 200 --gif --smooth-frames --speed 1.0 --log-every 5 --out-dir visualizations/notebook_ep_20260930_000005
log: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\runs\active_exploration\notebook_logs\visualize_episode_20260930_000005.log
step 005/200 | reward +6.008 | epR +30.17 | coverage 0.036 | invalid 0 | collisions 0
step 010/200 | reward +6.227 | epR +58.36 | coverage 0.060 | invalid 0 | collisions 0
step 015/200 | reward +4.911 | epR +88.68 | coverage 0.086 | invalid 0 | collisions 0
step 020/200 | reward +7.316 | epR +118.87 | coverage 0.112 | invalid 0 | collisions 0
step 025/200 | reward +3.723 | epR +139.82 | coverage 0.130 | invalid 0 | collisions 0
step 030/200 | reward +3.576 | epR +151.87 | coverage 0.140 | invalid 0 | collisions 0
step 035/200 | reward +4.160 | epR +169.91 | coverage 0.155 | invalid 0 | collisions 0
step 040/200 | reward +4.471 | epR +193.65 | coverage 0.176 | invalid 0 | collisions 0
step 045/200 | reward +3.452 | epR +210.31 | coverage 0.190 | invalid 0 | collisions 0
step 050/200 | reward +2.639 | epR +227.57 | coverage 0.205 | invalid 0 | collisions 0
step 055/200 | reward +3.219 | epR +241.70 | coverage 0.218 | invalid 0 | collisions 0
step 060/200 | reward +5.468 | epR +262.81 | coverage 0.236 | invalid 0 | collisions 0
step 065/200 | reward +2.194 | epR +277.27 | coverage 0.248 | invalid 0 | collisions 0
step 070/200 | reward +2.534 | epR +289.88 | coverage 0.259 | invalid 0 | collisions 0
step 075/200 | reward +1.045 | epR +303.97 | coverage 0.272 | invalid 0 | collisions 0
step 080/200 | reward +1.838 | epR +317.70 | coverage 0.284 | invalid 0 | collisions 0
step 085/200 | reward +3.039 | epR +328.74 | coverage 0.294 | invalid 0 | collisions 0
step 090/200 | reward +5.554 | epR +350.00 | coverage 0.313 | invalid 0 | collisions 0
step 095/200 | reward +3.776 | epR +370.34 | coverage 0.330 | invalid 0 | collisions 0
step 100/200 | reward +4.149 | epR +391.74 | coverage 0.348 | invalid 0 | collisions 0
step 105/200 | reward +2.840 | epR +407.89 | coverage 0.362 | invalid 0 | collisions 0
step 110/200 | reward +2.553 | epR +423.99 | coverage 0.376 | invalid 0 | collisions 0
step 115/200 | reward +3.157 | epR +440.75 | coverage 0.390 | invalid 0 | collisions 0
step 120/200 | reward +2.071 | epR +457.02 | coverage 0.404 | invalid 0 | collisions 0
step 125/200 | reward +1.962 | epR +469.58 | coverage 0.415 | invalid 0 | collisions 0
step 130/200 | reward +2.339 | epR +488.07 | coverage 0.431 | invalid 0 | collisions 0
step 135/200 | reward +2.033 | epR +503.73 | coverage 0.445 | invalid 0 | collisions 0
step 140/200 | reward +2.913 | epR +516.14 | coverage 0.455 | invalid 0 | collisions 0
step 145/200 | reward +1.586 | epR +526.46 | coverage 0.464 | invalid 0 | collisions 0
step 150/200 | reward +3.428 | epR +537.92 | coverage 0.474 | invalid 0 | collisions 0
step 155/200 | reward +3.764 | epR +558.70 | coverage 0.492 | invalid 0 | collisions 0
step 160/200 | reward +1.748 | epR +572.51 | coverage 0.504 | invalid 0 | collisions 0
step 165/200 | reward +1.439 | epR +577.42 | coverage 0.508 | invalid 0 | collisions 0
step 170/200 | reward +2.344 | epR +590.32 | coverage 0.519 | invalid 0 | collisions 0
step 175/200 | reward +1.866 | epR +603.45 | coverage 0.531 | invalid 0 | collisions 0
step 180/200 | reward +5.202 | epR +622.16 | coverage 0.547 | invalid 0 | collisions 0
step 185/200 | reward +3.059 | epR +642.62 | coverage 0.564 | invalid 0 | collisions 0
step 190/200 | reward +2.949 | epR +660.71 | coverage 0.580 | invalid 0 | collisions 0
step 195/200 | reward +4.498 | epR +684.57 | coverage 0.600 | invalid 0 | collisions 0
step 200/200 | reward +0.811 | epR +693.41 | coverage 0.608 | invalid 0 | collisions 0
{
  "policy": "trained",
  "checkpoint": "checkpoints\\best_masked_ippo_frontier.pth",
  "seed": 7,
  "spawn_mode": "random",
  "steps": 200,
  "stop_reason": "max_steps",
  "episode_reward": 693.4134610891342,
  "final_coverage": 0.6079421221864951,
  "final_explored_free": 18907,
  "free_space_total": 31100,
  "total_invalid_goals": 0,
  "total_collisions": 0,
  "checkpoint_eval_stats": {
    "reward": 532.6638716205955,
    "coverage": 0.46315112540192926,
    "steps": 120.0,
    "invalid_goals": 0.0,
    "collisions": 0.0
  },
  "gif_speed": 1.0,
  "gif_frame_duration_ms": 220
}
Outputs written to: visualizations\notebook_ep_20260930_000005
[exit 0]


Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

## Cell 30 id=campaign-00 type=markdown execution=None

## 14. 캠페인(그리드) 실행 — 여러 조건·시드를 한 번에

12절이 **설정 하나**로 학습 한 번을 시작하는 것과 달리, 이 절은 JSON 그리드 파일에 적힌 **여러 런**(다른 보상
설정·시드 조합 등)을 순서대로 돌린다. 런마다 `scripts/run_campaign.py`가 기존 체크포인트를 백업하고, 학습이
끝나면 `checkpoints/campaign/<run_name>_<git커밋>/`로 옮겨 해시까지 확인한 뒤에야 다음 런으로 넘어간다
(`docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md` 0절 하드 규칙) — 12절의 단일 학습과 같은
`checkpoints/best_*.pth`/`last_*.pth` 고정 경로를 쓰므로, **12절과 이 절을 동시에 켜 두지 않는다.**

이미 보호된 체크포인트가 있는 런 이름은 자동으로 건너뛴다 — 10런짜리 그리드를 돌리다 중간에 셀을 중단해도,
이 셀을 그냥 다시 실행하면 끝난 런은 건너뛰고 남은 런부터 이어서 돈다.

## Cell 31 id=campaign-01 type=code execution=None

# 실행할 그리드를 고른다. docs/large_scale/에 이미 준비된 예:
GRID_PATH = ROOT / 'docs' / 'large_scale' / 'campaign_stage2_pilot_grid.json'    # 파일럿(1런)
# GRID_PATH = ROOT / 'docs' / 'large_scale' / 'campaign_stage2_confirm_grid.json'  # 확인 캠페인(10런) -- 파일럿 통과 후

CAMPAIGN_OUT_DIR = ROOT / 'results' / 'campaign_stage2_pilot'    # 확인 캠페인으로 바꿀 때 'campaign_stage2_confirm'으로도 바꿀 것
CAMPAIGN_DRY_RUN = True   # True: 각 런의 명령만 미리 보여준다 / False: 실제로 순서대로 실행한다

campaign_grid = json.loads(GRID_PATH.read_text(encoding='utf-8'))
print('그리드:', GRID_PATH.name, f'({len(campaign_grid)}런)')
for entry in campaign_grid:
    print(' -', entry['run_name'])


## Cell 32 id=campaign-02 type=code execution=None

import sys, importlib
if str(ROOT / 'scripts') not in sys.path:
    sys.path.insert(0, str(ROOT / 'scripts'))
import run_campaign as camp
importlib.reload(camp)

# 아래 한 줄이 이 절의 학습 시작 지점이다 -- 그리드 실행을 쓰지 않을 때는 이 줄을 주석 처리한다.
campaign_manifest_path = camp.run_grid(campaign_grid, CAMPAIGN_OUT_DIR, stream=True, dry_run=CAMPAIGN_DRY_RUN,
                                        skip_existing=True)

print('DRY_RUN=True: 아무것도 실행하지 않았습니다' if CAMPAIGN_DRY_RUN else f'매니페스트: {campaign_manifest_path}')


## Cell 33 id=campaign-03 type=markdown execution=None

### 결과 확인

이 그리드가 지금까지 남긴 매니페스트를 표로 본다. 자세한 학습 곡선 비교와 승격 판단 재계산은
`SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md` 6절 절차(시드별 짝지은 Δcoverage)로 별도 분석한다.

## Cell 34 id=campaign-04 type=code execution=None

if not CAMPAIGN_DRY_RUN and campaign_manifest_path.exists():
    rows = [json.loads(line) for line in campaign_manifest_path.read_text(encoding='utf-8').splitlines() if line.strip()]
    print(len(rows), '런 기록됨 (', campaign_manifest_path, ')')
    for r in rows:
        print(' ', r['run_name'], 'commit=', r['git_commit'], 'elapsed=%.0fs' % r['elapsed_s'], '->', r['immutable_dir'])
else:
    print('아직 매니페스트가 없습니다 (DRY_RUN이었거나 실행 전)')
