# 05_simul_mockup static source and saved text outputs

No cells were executed. Notebook source is unchanged.

## Cell 0 id=e545f6cf type=markdown execution=None

# 05. 시뮬레이션 목업과 다중 로봇 분산 조율 연구 종합 확인

규칙·정책·환경을 추가·수정·삭제한 뒤 그 결과를 로그 수치와 **움직이는 그림(GIF)**으로 함께 확인하고, 프로젝트에서 진행한 다중 로봇 분산 조율 연구의 전 과정을 단계별로 점검하기 위한 노트북이다.

## 0. 연구 진행 개요 및 실행 환경 준비

### 0.1 연구 단계별 진행 현황 및 노트북 구성

이 노트북은 기초 단위 규칙 검증부터 대형 지도 학습 정책 평가, 회피형·능동형 신탁 관문(Gate) 실험, 실제 이동 짝 랑데부 실험까지 지금까지 진행한 연구 흐름을 순서대로 담고 있다.

| 절 |     연구 단계     | 핵심 환경 및 모듈 | 실험 태그 및 기준 시드 | 주요 확인 내용 및 판정 |
|---|---|---|---|---|
| **0절** | 실행 환경 및 기호 정의 | `scripts/mockup.py`, `sim2d/coordination.py` | `large16_C0_seed7_last` | 커널·경로 설정, 시각화 기호 및 조율 규칙 A·B 정의 |
| **1절** | 단위 규칙 검증 1 <br>(규칙 B) | `CoordinatedEnv` (`carved_scene`) | 손으로 만든 1칸 폭 통로 | 정면 조우 교착 해소: 남은 경로 순 통로 우선권·대기·밀기 |
| **2절** | 단위 규칙 검증 2 <br>(규칙 A) | `CoordinatedEnv` (`carved_scene`) | 손으로 만든 반쪽 미탐색 방 | 동일 프런티어 중복 탐색 해소: 목표 양보 및 재선택 |
| **3절** | 단위 규칙 검증 3 <br>(고장 중계) | `CoordinatedEnv` (`ACTUATOR_FAILED`) | 통로 벽감·방 중앙 중계기 | 구동부 고장 로봇(R)의 다중 홉 중계를 통한 조기 후퇴·조기 양보 |
| **4절** | 실제 지도 + 학습 정책 기본 확인 | `CoordinatedEnv` (5x5 타일, 16대) | 시드 `20000` (통신 20칸) | 학습 정책의 대각선 교착 현상 확인 및 규칙 A+B 적용 전후 전체·확대 비교 |
| **5절** | 탐색 환경 본 측정 종합 | `ComponentMapEnv`, `CoordinatedEnv` | `20261006_comp_r4`, `20261008_coord`, `20261012_p0` | (1) 고장 중계 재활용 효과 (+16.2스텝, `20261006_comp_r4`; 규칙 없음 재측정 `20261008_coord`는 +17.0스텝) <br> (2) 규칙 A+B 대칭 깨기 초과 이득 (3) 목표 신탁 관문 P0 (+1.0스텝, **FOLD**) |
| **6절** | 작업 수행 환경 본 측정 종합 | `TaskSyncEnv`, `RendezvousEnv` | `20261012_sync`, `20261014_rdv` | (1) 무비용 주기적 동기화 + 역할 분담 (+16.4스텝, **PASS**) (2) 실제 이동 짝 랑데부 (-18.8스텝, **FOLD**) |
| **7절** | 새 장면 실험 템플릿 | `carved_scene`, `CoordinationConfig` | 사용자 정의 지형 (T자 교차로) | 새 지형·고장·규칙 매개변수 조합을 즉시 시험하는 템플릿 |

- 장면은 크게 두 종류다.
  - **손으로 만든 지형 (1~3절, 7절)**: 벽으로 채운 지도에 방·통로·벽감을 파고 로봇 위치와 목표를 직접 지정한다. 미세 스텝(결정 한 번 안의 한 칸 이동)마다 한 프레임을 그린다.
  - **실제 지도 + 학습 정책 (4~6절)**: 5x5 타일 지도(246x146)에서 16대 학습 체크포인트(`large16_C0_seed7_2000upd/last`)가 고른 목표로 움직인다. 결정(5 미세 스텝)마다 한 프레임을 그린다.
- 그리는 코드는 `scripts/mockup.py`, 탐색 조율 규칙은 `sim2d/coordination.py`(`CoordinatedEnv`), 작업 수행 및 동기화 신탁은 `sim2d/tasks.py`(`TaskSyncEnv`), 이동 짝 랑데부는 `sim2d/rendezvous.py`(`RendezvousEnv`)에 있다.
- 생성된 GIF는 `outputs/mockups/<YYYYMMDD_HHMMSS>_<WxH>_<N>agents_mockup_<장면>.gif`에 저장되고 셀 출력에서 바로 재생된다(`outputs/`는 git 추적 제외).

## Cell 1 id=00a1b2c3 type=markdown execution=None

### 0.2 시각화 기호 및 분산 조율 규칙 요약


## Cell 2 id=f73144d7 type=markdown execution=None

#### 기본 지도 및 로봇·통신·조율 기호

| 표시 | 뜻 |
|---|---|
| 색 원 + 숫자 | 움직이는 정상 로봇(`ACTIVE`)과 로봇 번호 |
| 같은 색 X | 그 로봇의 현재 목표 칸 |
| 같은 색 실선 | 목표까지 남은 A* 계획 경로 |
| 주황 사각형 R | 구동부 고장(`ACTUATOR_FAILED`): 이동하지 못하지만 라이다 감지·통신·다중 홉 중계는 수행함 |
| 검은 X | 완전 정지(`SHUTDOWN`): 물리적 장애물이며 통신 그래프에서도 제외됨 |
| 파란 점선 | 통신 반경 안에 들어온 로봇 쌍(통신 연결 성분의 간선) |
| 빨간 화살표 | 조율 규칙 사건(양보·대기·밀기·후퇴), 직접 통신만으로 성립한 경우 |
| 보라 화살표 | 같은 조율 사건이지만 **구동부 고장 로봇의 다중 홉 중계가 있어야만** 성립한 경우 |
| 흰 칸 / 연회색 칸 | 살아 있는 로봇들이 알고 있는 빈칸 / 아직 모르는 빈칸 |
| 짙은 회색 칸 / 중간 회색 칸 | 알고 있는 벽 / 아직 모르는 벽 |


## Cell 3 id=1e8d2b1e type=markdown execution=None


#### 작업 수행 환경 추가 기호 (6절 전용)

| 표시 | 뜻 |
|---|---|
| 회색 빈 사각형 | 아직 어느 로봇의 지도에도 들어오지 않은 미발견 작업 |
| 노란 마름모 | 누군가의 지도에 들어왔으나 아직 완료되지 않은 열린 작업 |
| 초록 + | 로봇이 도달하여 완료된 작업 |
| 초록 점선 | 로봇이 배정받아 정상적으로 이동 중인 작업 연결선 |
| 빨간 점선 + 빨간 원 | **헛걸음(wasted trip)**: 다른 통신 성분이 이미 완료했으나 이를 모른 채 이동 중인 로봇 |
| 제목의 `[SYNC]` (보라색) | 해당 결정 스텝이 끝날 때 주기적 동기화 신탁이 작동함 |


## Cell 4 id=488cd5f0 type=markdown execution=None

#### 분산 조율 규칙 요약 (`sim2d/coordination.py`)

- **규칙 A (목표 양보, `goal_yield`)**: 같은 통신 성분 안에서 서로의 계획을 아는 두 로봇의 목표가 문턱 반경(기본 5칸) 이내이면, 남은 경로가 짧은 로봇이 목표를 유지하고 다른 로봇은 그 주변을 마스크에서 제외한 채 정책(또는 탐욕 규칙)으로 새 목표를 다시 고른다.
- **규칙 B (통로 우선권, `passage_priority`)**: 남은 경로가 짧은 로봇이 높은 우선순위를 가진다. 낮은 우선순위 로봇은 높은 우선순위 로봇이 곧 지날 칸에 진입하지 않으며, 1칸 폭 정면 통로에서는 통로 밖에서 대기하거나 이미 진입했다면 후퇴(`retreat`)한다. 멈춰 있는 로봇이 높은 우선순위 경로를 막으면 경로 밖 인접 빈칸으로 밀기(`push`)가 작동한다.
- **분산 정보 원칙**: 각 로봇은 자신이 속한 **통신 연결 성분 안의 정보**(구동부 고장 로봇을 거친 다중 홉 중계 포함)와 자신의 라이다로 직접 감지한 로봇 위치만 사용한다. 중앙 심판(같은 칸 동시 진입 시 양쪽 모두 거부)은 조율 규칙이 실패했을 때의 물리 법칙으로만 남는다.

## Cell 5 id=00b2c3d4 type=markdown execution=None

### 0.3 커널 확인, 경로 설정 및 목업 모듈 불러오기

현재 실행 중인 Python 커널에 필수 패키지(`gymnasium`, `numba`, `torch`, `matplotlib`, `PIL`)가 설치되어 있는지 확인하고, 프로젝트 루트(`ROOT`)와 16대 기본 체크포인트(`CHECKPOINT`) 및 시각화 함수(`show`)를 준비한다.

## Cell 6 id=3701307b type=code execution=3

# ---- 0.3 커널 확인, 경로 설정 및 목업 모듈 불러오기 ----
import sys, importlib, importlib.util
from pathlib import Path

_missing = [m for m in ("gymnasium", "numba", "torch", "matplotlib", "PIL") if importlib.util.find_spec(m) is None]
if _missing:
    raise RuntimeError(f"이 커널({sys.executable})에는 {_missing} 패키지가 없습니다. "
                       "VS Code 오른쪽 위 '커널 선택'에서 env_2dsimul을 고른 뒤 이 셀부터 다시 실행하세요.")


def _find_root():
    """노트북 파일 위치(VS Code) 또는 작업 폴더에서 위로 올라가며 프로젝트 폴더(sim2d/와 env.py가 있는 곳)를 찾는다."""
    starts = [Path(globals()["__vsc_ipynb_file__"]).resolve().parent] if "__vsc_ipynb_file__" in globals() else []
    starts.append(Path.cwd().resolve())
    for start in starts:
        for d in (start, *start.parents):
            if (d / "sim2d").is_dir() and (d / "env.py").is_file():
                return d
        for d in (start / "projects" / "MA-SLAM-Goal-Selection",):          # 작업 폴더가 C:\AIMLAB인 경우
            if (d / "sim2d").is_dir():
                return d
    raise RuntimeError("프로젝트 폴더(MA-SLAM-Goal-Selection)를 찾지 못했습니다. 이 노트북을 notebooks/ 안에서 여세요.")


ROOT = _find_root()
for p in (ROOT, ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np
from IPython.display import Image, display
import sim2d.coordination, mockup
importlib.reload(sim2d.coordination); importlib.reload(mockup)      # 규칙·그림 코드를 고친 뒤 이 셀만 다시 실행하면 된다
from mockup import RULES, carved_scene, run_goals, run_policy, render_side_by_side, summary
from sim2d.coordination import CoordinationConfig

CHECKPOINT = ROOT / "model" / "20260930_180203_246x146_16agents_large16_C0_seed7_2000upd" / "last_masked_ippo_frontier.pth"
RUN_POLICY_SCENES = True        # 실제 지도 장면(4절)은 장면당 1~2분 걸린다. 끄려면 False
print("project:", ROOT, "| kernel:", sys.executable)


def show(path):
    print(path.name)
    display(Image(filename=str(path)))

Saved output:

project: C:\AIMLAB\projects\MA-SLAM-Goal-Selection | kernel: c:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe


## Cell 7 id=1829734f type=markdown execution=None

## 1. [규칙 B] 단위 규칙 검증 1: 1칸 폭 통로 정면 교착과 통로 우선권

### 1.1 통로 우선권 규칙의 작동 원리

두 방을 잇는 길이 15칸, 폭 1칸짜리 좁은 통로에서 0번 로봇(동쪽 → 서쪽 방)과 1번 로봇(서쪽 방 → 동쪽 방)이 정면으로 마주친다. 통신 범위는 50칸이므로 두 로봇은 처음부터 서로의 위치와 계획 경로를 공유한다.

- **규칙 없음 (`rules off`)**: 두 로봇이 통로 한가운데서 마주친 뒤 매 미세 스텝마다 서로 상대방의 칸으로 전진하려 하고, 시뮬레이터 물리 판정이 양쪽 이동을 모두 거부하여 에피소드가 끝날 때까지 정면 교착에 빠진다.
- **규칙 B (`rule B: passage priority`)**: 목표까지 남은 경로가 더 짧은 0번 로봇이 우선권을 갖는다. 1번 로봇은 정면 통로 경합임을 감지하고 서쪽 방 입구에서 대기(`waits for`)했다가, 0번 로봇이 통로를 빠져나온 뒤 진입하여 두 로봇 모두 목표에 도달한다.

### 1.2 정면 조우 장면 실행 및 비교 시각화 (corridor_headon)

## Cell 8 id=7aa826c2 type=code execution=4

# ---- 1.2 정면 조우 장면 실행 및 비교 시각화 (corridor_headon) ----
Y = 14
def corridor(gt):
    gt[12:17, 10:13] = 1            # 서쪽 방
    gt[12:17, 28:31] = 1            # 동쪽 방
    gt[Y, 13:28] = 1                # 1칸 폭 통로
    gt[Y - 1, 17] = 1               # 통로 위 벽감(3절에서 고장 로봇 자리)

start, goals = [(25, Y), (12, Y)], [(11, Y), (29, Y)]
runs = [run_goals("rules off", carved_scene(start, corridor, 50, RULES["off"]), goals),
        run_goals("rule B: passage priority", carved_scene(start, corridor, 50, RULES["B"]), goals)]
print(summary(runs))
show(render_side_by_side(runs, "corridor_headon", crop=((9, 31), (11, 17))))

Saved output:

run                                    decisions    yields reselects     waits    pushes  backoffs  retreats unknown_contacts  relay-dependent (yield/wait/push/retreat)
rules off                                     12         0         0         0         0         0         0       108  0/0/0/0
rule B: passage priority                       7         0         0        12         0         0         1         0  0/0/0/0
20261022_163310_50x30_2agents_mockup_corridor_headon.gif


Saved output:

<IPython.core.display.Image object>

## Cell 9 id=e8496d6d type=markdown execution=None

## 2. [규칙 A] 단위 규칙 검증 2: 동일 프런티어 경합과 목표 양보

### 2.1 목표 양보 규칙의 작동 원리

방의 왼쪽 절반(`x <= 26`)만 알려진 상태에서 두 로봇이 같은 미탐색 경계(프런티어) 칸 `(26, 14)`를 목표로 고른 장면이다. 통신 범위는 12칸이다.

- **규칙 없음 (`rules off`)**: 두 로봇이 서로 통신 범위 안에 들어온 뒤에도 같은 목표 칸으로 나란히 이동하여 탐색 영역이 완전히 겹친다(중복 탐색).
- **규칙 A (`rule A: goal yielding`)**: 두 로봇이 통신 범위 안에 들어오면 목표까지 남은 경로가 더 짧은 1번 로봇이 목표를 유지하고, 경로가 더 긴 0번 로봇은 `(26, 14)` 반경 5칸을 제외한 프런티어 중 새 목표를 고른다(`yields goal to`).
- 이 단위 장면에는 신경망 정책이 없으므로 새 목표는 정보 이득이 가장 큰 프런티어(동점이면 가까운 칸) 규칙으로 고른다. 4절 이후 실제 지도 장면에서는 학습된 IPPO 정책 분포에서 마스킹 후 재선택한다.

### 2.2 동일 목표 경합 장면 실행 및 비교 시각화 (shared_goal)

## Cell 10 id=b7ec2a17 type=code execution=5

# ---- 2.2 동일 목표 경합 장면 실행 및 비교 시각화 (shared_goal) ----
def room(gt):
    gt[8:20, 10:40] = 1
left_known = lambda x, y: x <= 26       # 방의 왼쪽만 알려져 있다

g = (26, 14)
start, goals = [(12, 14), (22, 14)], [g, g]
runs = [run_goals("rules off", carved_scene(start, room, 12, RULES["off"], known=left_known), goals),
        run_goals("rule A: goal yielding", carved_scene(start, room, 12, RULES["A"], known=left_known), goals)]
print(summary(runs))
show(render_side_by_side(runs, "shared_goal", crop=((9, 40), (7, 20))))

Saved output:

run                                    decisions    yields reselects     waits    pushes  backoffs  retreats unknown_contacts  relay-dependent (yield/wait/push/retreat)
rules off                                     12         0         0         0         0         0         0        47  0/0/0/0
rule A: goal yielding                          4         1         1         0         0         0         0         0  0/0/0/0
20261022_163320_50x30_2agents_mockup_shared_goal.gif


Saved output:

<IPython.core.display.Image object>

## Cell 11 id=05f0ed6d type=markdown execution=None

## 3. 단위 규칙 검증 3: 구동부 고장 로봇의 다중 홉 통신 중계와 조기 조율

통신 반경이 짧아 두 정상 로봇(0번, 2번)이 직접 통신할 수 없을 때, 두 로봇 사이에 멈춰 있는 1번 로봇의 고장 양상(`ACTUATOR_FAILED` 대 `SHUTDOWN`)에 따라 조율 시점이 어떻게 달라지는지 확인한다. 보라색 화살표는 직접 통신으로는 불가능했고 **고장 로봇의 다중 홉 중계 덕분에 성립한 조율 사건**을 뜻한다.

### 3.1 고장 중계를 통한 통로 우선권 조기 후퇴 (규칙 B, relay_corridor)

통신 범위 5.5칸, 라이다 반경 5칸 조건에서 0번(동쪽 → 서쪽)과 2번(서쪽 → 동쪽)은 처음에 12칸 떨어져 있어 서로를 모른다. 통로 위쪽 벽감 `(17, 13)`에 1번 로봇이 멈춰 있다.

- **왼쪽 패널 (`robot 1 = actuator`, 구동부 고장 R)**: 1번 로봇이 두 로봇 모두와 통신 반경 5.5칸 안에 들어오는 순간 1번을 거쳐 계획 경로가 중계된다. 2번 로봇은 0번을 직접 감지하기 전에 우선권 경합을 인지하고 통로에서 일찍 후퇴한다(보라 화살표).
- **오른쪽 패널 (`robot 1 = shutdown`, 완전 정지 X)**: 1번이 통신에서 빠져 있어 두 로봇이 통로 깊숙이 들어와 직접 통신할 때에야 경합을 알게 된다. 2번 로봇이 더 깊이 들어갔다가 더 많은 칸을 되돌아 나와야 한다.

## Cell 12 id=39004886 type=code execution=6

# ---- 3.1 고장 중계를 통한 통로 우선권 조기 후퇴 (규칙 B, relay_corridor) ----
start, goals = [(24, Y), (17, Y - 1), (12, Y)], [(11, Y), None, (29, Y)]
runs = [run_goals(f"rule B, robot 1 = {k}", carved_scene(start, corridor, 5.5, RULES["B"], faults={1: k}), goals)
        for k in ("actuator", "shutdown")]
print(summary(runs))
show(render_side_by_side(runs, "relay_corridor", crop=((9, 31), (11, 17))))

Saved output:

run                                    decisions    yields reselects     waits    pushes  backoffs  retreats unknown_contacts  relay-dependent (yield/wait/push/retreat)
rule B, robot 1 = actuator                     6         0         0         7         0         0         3         0  0/2/0/3
rule B, robot 1 = shutdown                     6         0         0         3         0         0         5         0  0/0/0/0
20261022_163331_50x30_3agents_mockup_relay_corridor.gif


Saved output:

<IPython.core.display.Image object>

## Cell 13 id=19a5d1ed type=markdown execution=None

### 3.2 고장 중계를 통한 원거리 목표 조기 양보 (규칙 A, relay_goal_yield)

통신 범위 5칸 조건에서 0번과 2번 로봇은 8칸 떨어져 있어 직접 통신하지 못하지만 둘 다 같은 프런티어 칸 `(26, 14)`를 목표로 삼고 있다. 두 로봇 사이의 `(19, 13)`에 1번 로봇이 멈춰 있다.

- **왼쪽 패널 (`robot 1 = actuator`, 구동부 고장 R)**: 1번 로봇을 다중 홉 중계 노드로 삼아 두 로봇의 통신 성분이 하나로 이어진다. 목표에서 더 먼 0번 로봇이 출발 직후 목표를 양보하고 다른 프런티어로 향한다(보라 화살표).
- **오른쪽 패널 (`robot 1 = shutdown`, 완전 정지 X)**: 중계가 끊겨 두 로봇이 서로의 목표를 모른 채 같은 프런티어 칸으로 중복 이동한다.

## Cell 14 id=81cc4316 type=code execution=7

# ---- 3.2 고장 중계를 통한 원거리 목표 조기 양보 (규칙 A, relay_goal_yield) ----
g = (26, 14)
start, goals = [(15, 14), (19, 13), (23, 14)], [g, None, g]
runs = [run_goals(f"rule A, robot 1 = {k}", carved_scene(start, room, 5, RULES["A"], known=left_known, faults={1: k}), goals)
        for k in ("actuator", "shutdown")]
print(summary(runs))
show(render_side_by_side(runs, "relay_goal_yield", crop=((9, 40), (7, 20))))

Saved output:

run                                    decisions    yields reselects     waits    pushes  backoffs  retreats unknown_contacts  relay-dependent (yield/wait/push/retreat)
rule A, robot 1 = actuator                     4         1         1         0         0         0         0         0  1/0/0/0
rule A, robot 1 = shutdown                    12         0         0         0         0         0         0        50  0/0/0/0
20261022_163337_50x30_3agents_mockup_relay_goal_yield.gif


Saved output:

<IPython.core.display.Image object>

## Cell 15 id=0cdfed9e type=markdown execution=None

## 4. 실제 대형 지도(5x5 타일, 16대)와 학습 정책의 기본 조율 확인

5x5 타일 대형 지도(246x146)에서 16대 학습 모델(`large16_C0_seed7_2000upd/last`)을 평가 시드 `20000`, 통신 범위 20칸, 최대 120결정(600 미세 스텝) 조건으로 실행하여 규칙 적용 전후를 비교한다.

- **규칙 없음 (`rules off`)**: 대각선으로 인접한 두 로봇이 같은 빈칸으로 동시에 진입하려다 시뮬레이터에 의해 양쪽 모두 거부되고, 다음 결정에서도 결정론적(`argmax`) 정책이 동일한 목표를 다시 고르면서 에피소드 끝까지 제자리에 멈추는 교착 쌍이 발생한다(시드 20000에서는 좌하단 구역에 두 쌍 발생).
- **규칙 A+B (`rules A+B`)**: 가까운 프런티어를 둘러싼 중복 목표는 규칙 A(목표 양보)로 분산되고, 좁은 문과 복도에서의 동시 진입 경합은 규칙 B(통로 우선권·대기·밀기)로 해소된다.


## Cell 16 id=d4af3142 type=markdown execution=None

### 4.1 전체 지도 에피소드 실행 및 비교 시각화: 규칙 없음 대 규칙 A+B (policy_r20_seed20000)

시드 `20000`, 통신 범위 20칸, 결정 상한 120스텝 조건에서 규칙 없음(`rules off`)과 규칙 A+B(`rules A+B`)를 나란히 실행하고 전체 지도 GIF를 생성한다.

#### 실행 결과 및 로그 기반 해석

| 조건 (`seed=20000`, `comm_range=20`) | 노트북 실행 결정 수 (상한 120) | 120결정 시점 탐색률 | 본 측정 `T_union` (0.95 도달) | 본 측정 `T_largest` (0.95 도달) | 목표 양보 / 재선택 (`yields` / `reselects`) | 통로 대기 (`waits`) | 물리 충돌 거부 (`unknown_contacts`) | 20시드 평균 `T_union` [95%] |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `rules off` | 120 (미도달 중단) | 0.92 (`0.9239`) | 149결정 | 208결정 | 0 / 0 | 0 | 1,321회 (전체 1,633회) | 128.0 [120.7, 138.2] |
| `rules A+B` (`r=5, d=0`) | **110** (조기 종료) | **0.95** (120결정 시 `0.9767`) | **110결정** | **156결정** | 91 / 91 | 4 | **0회** | **108.7** [104.9, 113.0] |

- **물리 충돌 거부의 완전 제거와 탐색 가속**: 
    - `rules off`는 120결정 동안 로봇 간 동시 진입·점유 충돌 거부(`unknown_contacts`)가 **1,321회** 발생하며 탐색률 `0.92`에서 상한에 걸려 종료되었다(본 측정 로그 `R20_N16_off.jsonl` 기준 149결정에야 `0.95` 도달). 
    - 반면 `rules A+B`는 목표 양보 91회(전부 재선택 성공)와 통로 대기 4회만으로 물리 충돌 거부를 **0회**로 억제하고 **110결정** 만에 합집합 `0.95`에 도달했다.
- **단일 시드 효과 크기와 20시드 평균의 비교 (과대해석 주의)**: 
    - 시드 `20000`에서 나타난 39결정 단축(`149 → 110`)은 이 시드에서 `rules off`의 장기 교착 로봇(6대)이 20시드 평균(5.05대)보다 많았기 때문이다. 
    - 20시드 전체(`20000~20019`) 짝 비교에서의 평균 단축 폭은 **19.4결정(`[-32.0, -9.2]`)**이다.
- **성분 단절로 인한 본대 지도 통합 지연**: 
    - `rules A+B`를 켜더라도 합집합 탐색률(`T_union = 110`결정)과 단일 최대 연결 성분이 아는 지도 탐색률(`T_largest = 156`결정, 20시드 평균 `143.8`결정) 사이에는 **46결정의 격차**가 남는다. 
    - 즉 지역 조율 규칙 A+B는 같은 성분 안의 중복과 교착은 해결하지만, 통신 반경 20칸 밖으로 흩어진 성분들 사이의 지도 단절까지 해소하지는 못한다.

## Cell 17 id=1f66e5ad type=code execution=8

# ---- 4.1 전체 지도 에피소드 실행 및 비교 시각화 (policy_r20_seed20000) ----
if RUN_POLICY_SCENES:
    policy_runs = [run_policy("rules off", CHECKPOINT, RULES["off"], seed=20000, comm_range=20, decisions=120),
                   run_policy("rules A+B", CHECKPOINT, RULES["AB"], seed=20000, comm_range=20, decisions=120)]
    print(summary(policy_runs))
    for r in policy_runs:
        print(r.label, "|", r.note)
    show(render_side_by_side(policy_runs, "policy_r20_seed20000", fps=6, show_paths=False, max_events=3, panel_width=7))

Saved output:

run                                    decisions    yields reselects     waits    pushes  backoffs  retreats unknown_contacts  relay-dependent (yield/wait/push/retreat)
rules off                                    120         0         0         0         0         0         0      1321  0/0/0/0
rules A+B                                    110        91        91         4         0         0         0         0  0/0/0/0
rules off | seed 20000, range 20, coverage 0.92 after 120 decisions
rules A+B | seed 20000, range 20, coverage 0.95 after 110 decisions
20261022_163421_246x146_16agents_mockup_policy_r20_seed20000.gif


Saved output:

<IPython.core.display.Image object>

## Cell 18 id=04b2c3d4 type=markdown execution=None

### 4.2 좌하단 대각선 교착 구역 확대 비교 (policy_r20_seed20000_zoom)

위 4.1절에서 실행한 `policy_runs` 기록에서 대각선 교착이 발생한 좌하단 구역(`x: 0~60, y: 110~145`)만 잘라내어(`crop`) 규칙 없음과 규칙 A+B의 미세 움직임 차이를 확대 확인한다.


## Cell 19 id=c8efa750 type=markdown execution=None

#### 실행 결과 및 로그 기반 해석

- **시드 20000의 로봇별 연속 정체 기록(`longest_stall`) 대조**:
  - 본 측정 로그(`R20_N16_off.jsonl`)에서 0~15번 로봇의 최대 연속 정체 결정 수는 `[2, 12, 39, 0, 0, 12, 2, 2, 2, 4, 0, 0, 39, 0, 91, 91]`로, 총 **6대(`deadlocked_robots = 6`)**가 장기 정체에 빠졌다.
  - 구체적으로 **14번·15번 쌍이 91결정 연속**, **2번·12번 쌍이 39결정 연속**, **1번·5번 쌍이 12결정 연속** 제자리에 묶였다. 
  - 반면 `rules A+B`(`R20_N16_AB_r5_d0.jsonl`)에서는 `longest_stall`이 `[3, 0, 0, 0, 1, 3, 0, 2, 2, 1, 1, 0, 0, 3, 1, 0]`으로 최대 3결정을 넘지 않았고 영구 교착 로봇은 **0대**였다.

- **대각선 영구 교착이 발생하는 4단계 메커니즘**:
  1. **경로 합류**: 대각선으로 인접한 두 로봇(거리 $\sqrt{2}$칸)이 같은 방향의 프런티어나 문 너머를 목표로 삼으면, 두 로봇의 4방향 A* 최단 경로가 동일한 인접 빈칸 $(x, y)$를 첫 이동 칸으로 가리킨다.
  2. **물리 심판의 양측 동시 거부**: `strict_moves=True` 조건의 `_kernels.resolve_moves`는 두 로봇이 같은 빈칸으로 동시에 진입하려 할 때 우선순위를 정하지 않고 **양쪽 이동을 모두 거부**한다(`unknown_contacts`가 매 미세 스텝 양쪽에서 +2씩 누적).
  3. **관측 불변**: 한 결정(5 미세 스텝) 내내 두 로봇 모두 한 칸도 움직이지 못하므로 라이다가 새로 밝히는 칸(`new_free`)이 없고, 통신 성분 내 지도(`beliefs`)와 로봇 좌표가 직전 결정과 똑같이 유지된다.
  4. **결정론적 정책의 동일 목표 반복**: 평가 시 정책을 결정론적(`stochastic=False`, `argmax`)으로 실행하므로, 동일한 관측(`obs`)과 프런티어 마스크가 들어오면 다음 결정에서도 두 로봇이 정확히 같은 목표를 다시 골라 외부 개입 없이는 에피소드 끝까지 풀리지 않는다.

- **오른쪽 패널(`rules A+B`)에서의 해소 과정**: 두 로봇이 같은 통신 성분에 속해 있으므로, 목표가 5칸 이내이면 결정 시작 시점에 **규칙 A**가 경로가 긴 로봇의 목표를 다른 프런티어로 바꾸고, 목표가 5칸 밖이더라도 좁은 길목에서 다음 이동 칸이 겹치면 미세 스텝마다 **규칙 B**가 한 로봇을 대기(`waits`)시켜 대각선 동시 진입 자체가 일어나지 않는다.

## Cell 20 id=c609f641 type=code execution=9

# ---- 4.2 좌하단 대각선 교착 구역 확대 비교 (policy_r20_seed20000_zoom) ----
if RUN_POLICY_SCENES:
    show(render_side_by_side(policy_runs, "policy_r20_seed20000_zoom", crop=((0, 60), (110, 145)), fps=6, panel_width=6))

Saved output:

20261022_163503_246x146_16agents_mockup_policy_r20_seed20000_zoom.gif


Saved output:

<IPython.core.display.Image object>

## Cell 21 id=1fa064e5 type=markdown execution=None

## 5. 탐색 환경 본 측정 종합: 고장 중계 재활용, 분산 조율 규칙, 목표 신탁 관문

4절에서 확인한 현상이 단일 시드의 우연인지 검증하기 위해 평가 시드 20개(`20000~20019`)에서 수행한 세 차례의 탐색 환경 본 측정(`20261006_comp_r4`, `20261008_coord`, `20261012_p0`) 결과를 종합하고 대표 장면을 눈으로 확인한다.

## Cell 22 id=974a9c5f type=markdown execution=None

### 5.1 1단계 측정 요약: 통신 단절과 고장 로봇 중계 재활용 (2026-10-07, 태그 20261006_comp_r4)

기존 시뮬레이터가 통신 제한 프리셋에서도 지도 격자를 전역 단일 배열로 공유하던 문제를 수정하여, 로봇별 알고 있는 지도 `beliefs[N, H, W]`를 분리하고 매 스텝 **통신 연결 성분 안에서만 지도를 합집합으로 동기화**하는 `ComponentMapEnv`(`sim2d/component_map.py`)를 구축했다. 이 위에서 스텝 40에 로봇 일부가 멈출 때 구동부 고장(`ACTUATOR_FAILED`, 통신·중계 유지)과 완전 정지(`SHUTDOWN`, 통신 제외)의 탐색 완료 스텝 차이를 측정했다.

| 로봇 수 및 모델 | 고장 조건 (스텝 40) | 통신 범위 | 구동부 고장 (중계 유지) | 완전 정지 (통신 제외) | 중계 재활용 이득 (합집합 0.95) | 최대 성분 0.95 기준 이득 (`T_largest`) |
|---|---|---|--:|--:|---|---|
| **16대** (`large16_C0_seed7_last`) | 4대 정지 (`k4@40`) | 20칸 | 149.3스텝 | 165.5스텝 | **+16.2스텝** [+6.5, +26.7] | **+26.6스텝** [+7.0, +45.2] |
| **16대** (`large16_C0_seed7_last`) | 4대 정지 (`k4@40`) | 40칸 | 128.5스텝 | 129.5스텝 | +1.0스텝 [-4.3, +6.0] (0 포함) | +0.0스텝 [-14.4, +12.7] (0 포함) |
| **64대** (`large64_C0_seed7_last`) | 16대 정지 (`k16@40`) | 20칸 | 미확인 | 미확인 | 미확인 | 미확인 (`20261006_comp_r4`에 64대 원시 로그가 없다) |

- 통신 반경이 지도에 비해 짧은 16대·통신 20칸 조건에서는 멈춘 로봇 4대를 통신 중계 노드로 남기는 것만으로 합집합 0.95 도달이 평균 **16.2스텝(약 10%)**, 가장 큰 성분의 0.95 도달이 26.6스텝 단축되었다. 통신 40칸에서는 두 지표 모두 95% 구간이 0을 포함하므로 이 이득은 통신 20칸 조건에 한정된다. 아래 5.2절의 17.0스텝(153.3 대 170.3)은 같은 설정을 `20261008_coord`의 규칙 없음 셀에서 다시 잰 별도 측정이며, 두 값을 한 표에 섞지 않는다.
- 64대 행(+1.8스텝, +27.7스텝)은 이 태그의 원시 로그로 재현되지 않아 근거 수치로 쓰지 않는다. 64대의 중계 이득 여부는 별도 측정이 필요하다.


## Cell 23 id=fee62052 type=markdown execution=None

### 5.2 2단계 측정 요약: 분산 조율 규칙 A·B와 대칭 깨기 대조군 (2026-10-08, 태그 20261008_coord)

16대 `large16_C0_seed7_last` 모델과 평가 시드 20개에 대해 82개 조건 셀을 측정한 결과다. 규칙의 효과가 단순한 대칭 깨기(symmetry breaking) 때문인지 구분하기 위해 확률적 정책 평가(`stochastic`)와 로봇 번호 순 중앙 판정(`tiebreak_only`)을 대조군으로 두었다.

#### 합집합 0.95 도달 스텝 요약 (20시드 평균, 범위는 안전 거리 0·1·2칸의 최소~최대)

| 조율 조건 | 통신 20칸 (고장 없음) | 통신 40칸 (고장 없음) | 팀 전체 통신 (고장 없음) | 통신 20칸 (4대 구동부 고장 / 완전 정지) |
|---|--:|--:|--:|--:|
| 규칙 없음 (`off`) | 128.0 | 108.0 | 101.8 | 153.3 / 170.3 |
| 규칙 없음 + 확률적 평가 (대칭 깨기 대조군 1) | 125.0 | 106.2 | 102.0 | 145.6 / 155.2 |
| 번호 순 중앙 판정 (대칭 깨기 대조군 2) | 118.0 | 102.0 | 97.5 | 141.9 / 145.9 |
| 규칙 B 단독 (통로 우선권) | 119.5 | 99.7 | 97.0 | 147.8 / 150.2 |
| **규칙 A+B (목표 양보 문턱 5칸)** | **107.7~108.7** | **89.2~89.8** | **89.2~89.8** | **131.2 / 138.4** (`AB_r5_d0`) |
| 규칙 A+B (목표 양보 문턱 10칸) | 111.2~111.6 | 92.3~92.7 | 91.2~91.5 | 137.9 / 139.2 |
| 규칙 A+B (목표 양보 문턱 15칸) | 113.7~113.8 | 92.6~92.7 | 93.2~93.3 | 137.0 / 145.6 |

- **규칙 A(목표 양보)는 단순 대칭 깨기를 넘는 실질적 탐색 이득을 낸다**: 문턱 5칸 A+B는 번호 순 판정보다 평균 **7.7~12.8스텝**, 확률적 평가보다 **12.2~17.4스텝** 빠르며 시드별 짝 비교 95% 신뢰구간이 모두 0을 포함하지 않는다.
- **규칙 B 단독은 번호 순 판정과 비슷한 수준이다**: 차이는 -3.5~+2.5스텝으로, 규칙 B의 역할은 장기 정체(교착) 해소이고 탐색 중복 감소는 규칙 A에서 나온다.
- **양보 문턱 반경은 5칸이 최적이다**: 문턱을 10칸·15칸으로 넓히면 불필요한 재선택이 늘어 오히려 느려진다.
- **규칙 A+B를 켜면 고장 중계의 추가 이득 폭은 줄어든다**: 규칙 자체가 완전 정지 시의 손실을 크게 줄여(170.3 → 138.4스텝), 중계로 회수할 여지가 +17.0스텝에서 +7.2스텝(`AB_r5_d0`, 5.4절 표와 같은 값)으로 줄었다.


## Cell 24 id=a6ccd50c type=markdown execution=None

### 5.3 대칭 깨기 대조군 대 규칙 B 대 규칙 A+B 비교 시각화 (measure_symmetry_r40)

통신 40칸·고장 없음 조건에서 시드 `20000`에 대해 (왼쪽) 번호 순 중앙 판정(`tie-break only`), (가운데) 규칙 B 단독(`rule B`), (오른쪽) 규칙 A+B(`yield radius 5`) 세 패널을 나란히 실행하고 비교한다.


## Cell 25 id=108ac3ee type=markdown execution=None

#### 실행 결과 및 로그 기반 해석

| 조건 (`seed=20000`, `comm_range=40`) | 합집합 `0.95` 도달 (`T_union`) | 본 측정 `T_largest` (0.95 도달) | 목표 양보 / 재선택 (`yields` / `reselects`) | 대기 / 밀기 (`waits` / `pushes`) | 물리 충돌 거부 (`unknown_contacts`) | 전체 에피소드 인접 쌍 (`adjacent_pairs`) | 전체 에피소드 감지원 겹침 (`sensing_overlap`) | 20시드 평균 `T_union` [95%] |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `tie-break only (central)` | 98결정 | 143결정 | 0 / 0 | 0 / 0 | 12회 (전체 42회) | 795회 | 100,654 | 102.0 [97.5, 106.8] |
| `rule B` | 95결정 | 152결정 | 0 / 0 | 3 / 5 (전체 43 / 36) | **0회** | 1,269회 | 149,392 | 99.7 [95.8, 103.8] |
| `rules A+B (yield radius 5)` | **91결정** | **111결정** | **56 / 55** (전체 91 / 83) | **0 / 0** (전체 0 / 1) | **0회** | **22회** | **9,894** | **89.5** [87.7, 91.2] |


## Cell 26 id=70116b7e type=markdown execution=None


- **대칭 깨기만으로도 영구 교착은 해소된다**: 
    - 같은 빈칸을 동시에 요구할 때 로봇 번호가 작은 쪽만 진입시키는 `tie-break only`만 켜도 시드 20000의 `deadlocked_robots`는 0대가 되며 `T_union`은 **98결정**(20시드 평균 `108.0 → 102.0`스텝)으로 줄어든다. 
    - 단, 이미 다른 로봇이 서 있는 칸으로 진입하려는 충돌(`unknown_contacts` 12회, 전체 42회)은 막지 못한다.

- **규칙 B 단독의 한계 — 교착은 풀지만 군집 이동(뭉침)은 해소하지 못함**: 
    - `rule B`는 대기와 밀기(`waits=3, pushes=5`)로 물리 충돌을 0회로 만들고 `T_union`을 **95결정**으로 3결정 앞당겼으나, 20시드 평균에서는 `99.7`스텝으로 `tie-break only`(`102.0`스텝)와 큰 차이가 없다(짝 비교 `-2.3 [-4.0, -0.6]`스텝). 
    - 특히 시드 20000 전체 로그에서 `rule B`는 `T_largest`가 **152결정**으로 `tie-break only`(**143결정**)보다 오히려 9결정 느렸고, 인접 로봇 쌍(`1,269` 대 `795`)과 라이다 감지원 겹침(`149,392` 대 `100,654`)도 더 많았다. 
    - 즉 **규칙 B는 좁은 길에서 순서만 정리할 뿐, 로봇들이 같은 프런티어로 몰려다니는 중복 탐색은 막지 못한다**(가운데 패널에서 여러 로봇이 뭉쳐 이동하는 모습과 일치).

- **규칙 A의 분산 효과로 인해 규칙 B 호출 자체가 불필요해짐**: 
    - 오른쪽 패널(`rules A+B`)에서는 목표 양보 56회(재선택 55회, 마스킹 후 후보 소진 대기 1회)가 로봇들을 서로 다른 방으로 흩어 놓은 결과, **91결정 동안 규칙 B 사건(`waits`, `pushes`, `retreats`)이 단 한 번도(0회) 발생하지 않았다**(111결정 전체에서도 `pushes=1`회뿐). 
    - 인접 로봇 쌍은 `1,269 → 22`회로 **98% 감소**했고, `T_union`은 **91결정**(20시드 평균 `89.5`스텝), `T_largest`는 **111결정**(20시드 평균 `105.0`스텝)으로 단축되었다.

## Cell 27 id=3c500342 type=code execution=10

# ---- 5.3 대칭 깨기 대조군 대 규칙 B 대 규칙 A+B 비교 시각화 (measure_symmetry_r40) ----
if RUN_POLICY_SCENES:
    SEED = 20000
    cfg_tiebreak = CoordinationConfig(goal_yield=False, passage_priority=False, tiebreak_only=True)
    cfg_B = CoordinationConfig(goal_yield=False, passage_priority=True)
    cfg_AB = CoordinationConfig(goal_yield=True, passage_priority=True, yield_radius=5.0, safety_distance=0)
    sym_runs = [run_policy("tie-break only (central)", CHECKPOINT, cfg_tiebreak, seed=SEED, comm_range=40, decisions=130),
                run_policy("rule B", CHECKPOINT, cfg_B, seed=SEED, comm_range=40, decisions=130),
                run_policy("rules A+B (yield radius 5)", CHECKPOINT, cfg_AB, seed=SEED, comm_range=40, decisions=130)]
    print(summary(sym_runs))
    for r in sym_runs:
        print(r.label, "|", r.note)
    show(render_side_by_side(sym_runs, "measure_symmetry_r40", fps=6, show_paths=False, max_events=3, panel_width=5.5))

Saved output:

run                                    decisions    yields reselects     waits    pushes  backoffs  retreats unknown_contacts  relay-dependent (yield/wait/push/retreat)
tie-break only (central)                      98         0         0         0         0         0         0        12  0/0/0/0
rule B                                        95         0         0         3         5         0         0         0  0/0/0/0
rules A+B (yield radius 5)                    91        56        55         0         0         0         0         0  0/0/0/0
tie-break only (central) | seed 20000, range 40, coverage 0.95 after 98 decisions
rule B | seed 20000, range 40, coverage 0.95 after 95 decisions
rules A+B (yield radius 5) | seed 20000, range 40, coverage 0.95 after 91 decisions
20261022_163616_246x146_16agents_mockup_measure_symmetry_r40.gif


Saved output:

<IPython.core.display.Image object>

## Cell 28 id=5ae3c68d type=markdown execution=None

### 5.4 구동부 고장 중계 유지 대 완전 정지 비교 시각화 (measure_relay_r20)

통신 20칸 조건에서 스텝 40에 0~3번 로봇 4대가 멈출 때, 왼쪽 패널은 구동부 고장(`actuator failed`, 주황 R, 통신·중계 유지), 오른쪽 패널은 완전 정지(`shut down`, 검은 X, 통신 제외)다.   
첫 번째 GIF는 규칙 없음(`rules off`), 두 번째 GIF는 규칙 A+B(`yield radius 5`) 조건이다.


## Cell 29 id=f876f038 type=markdown execution=None

#### 실행 결과 및 로그 기반 해석

| 조건 (`seed=20000`, `comm_range=20`, 스텝 40에 4대 정지) | 합집합 `0.95` (`T_union`) | 본 측정 `T_largest` (0.95 도달) | 영구 교착 로봇 수 (`deadlocked`) | 양보 / 재선택 (`yields` / `reselects`) | 물리 충돌 거부 (`unknown_contacts`) | 중계 의존 조율 (`relay-dependent`) | 20시드 평균 `T_union` 및 중계 이득 `V` [95%] |
|---|--:|--:|--:|--:|--:|--:|---|
| `rules off`, **구동부 고장 (중계 유지)** | 165결정 | **215결정** | 2대 (191결정 정체) | 0 / 0 | 1,416회 (전체 1,931회) | `0/0/0/0` | 153.3스텝 (`V = +17.0 [+3.1, +32.8]`) |
| `rules off`, **완전 정지 (통신 제외)** | **163결정** | 296결정 | **8대** (79~272결정 정체) | 0 / 0 | 1,396회 (전체 **5,563회**) | `0/0/0/0` | 170.3스텝 (기준) |
| `rules A+B`, **구동부 고장 (중계 유지)** | **129결정** | **175결정** | **0대** | 46 / 46 (전체 80 / 72) | **0회** | **`0/0/0/0`** | **131.2스텝** (`V = +7.2 [+3.9, +10.6]`, 중계 사건 평균 0.3회) |
| `rules A+B`, **완전 정지 (통신 제외)** | 142결정 | 196결정 | **0대** | 52 / 52 (전체 99 / 90) | **0회** | `0/0/0/0` | 138.4스텝 (기준) |


## Cell 30 id=63b1bfe8 type=markdown execution=None


- **역설 1 — 왜 `rules off`의 시드 20000에서는 합집합 `0.95`(`T_union`)가 완전 정지(`163`결정)에서 구동부 고장(`165`결정)보다 2결정 빨랐는가**:
  - 20시드 평균에서는 `rules off`일 때 구동부 고장 중계 유지가 평균 **+17.0결정(`153.3` 대 `170.3`)** 빠르지만, 시드 20000 단일 판의 `T_union`은 오히려 완전 정지가 2결정 빨랐다.
  - 그러나 시드 20000의 전체 에피소드 로그(`R20_k4A40_off.jsonl` 대 `R20_k4S40_off.jsonl`)를 대조하면, 완전 정지 쪽은 파편화된 성분들이 우연히 미탐색 방을 스쳐 합집합 95%는 163결정에 먼저 넘겼을 뿐, **살아남은 12대 중 8대(`5, 7, 8, 11, 12, 13, 14, 15`번)가 대각선 교착에 빠져 물리 충돌이 5,563회로 폭증하고 본대 지도 통합(`T_largest`)은 296결정까지 지연**되었다(구동부 고장은 교착 2대, `T_largest = 215`결정으로 **81결정 빠름**). 
  - 즉 `rules off`에서 단일 시드의 `T_union` 역전은 교착 전 우연한 경로 분기에 따른 노이즈이며, 실제 팀 생존성과 본대 지도 수렴은 완전 정지에서 크게 붕괴했다.
  
- **역설 2 — 왜 `rules A+B`에서는 중계 의존 조율(`relay-dependent`)이 `0/0/0/0`인데도 구동부 고장이 13결정(`129` 대 `142`) 빨랐는가**:
  - 두 번째 GIF(`rules A+B`)에서 구동부 고장은 완전 정지보다 `T_union`을 **13결정**(`129` 대 `142`), `T_largest`를 **21결정**(`175` 대 `196`) 단축했다(20시드 평균에서도 `V = +7.2 [+3.9, +10.6]`결정 단축).
  - 그런데 정작 고장 로봇의 중계가 있어야만 성립한 조율 사건(`relay-dependent`)은 시드 20000에서 **`0/0/0/0`(0회)**였고, 20시드 전체 평균에서도 에피소드당 **0.3회**에 그쳤다.
  - 이는 3절의 좁은 통로 단위 목업과 달리, **실제 대형 지도에서 고장 로봇 중계가 기여하는 핵심 경로는 '중계를 통한 직접 목표 양보·통로 우선권(보라색 화살표)'이 아니라 '고장 로봇 노드를 징검다리로 삼아 끊어진 성분들의 지도(`beliefs`)를 합집합으로 연결해 이미 탐색된 구역으로 가는 중복 프런티어 선택을 줄이는 효과'**임을 입증한다.

## Cell 31 id=ab9fe3ec type=code execution=11

# ---- 5.4 구동부 고장 중계 유지 대 완전 정지 비교 시각화 (measure_relay_r20) ----
if RUN_POLICY_SCENES:
    stop4 = lambda kind: {"schedule": [[40, i, kind] for i in range(4)], "max_failed_fraction": 0.5}
    for name, cfg in (("rules off", RULES["off"]), ("rules A+B (yield radius 5)", cfg_AB)):
        pair = [run_policy(f"{name}, robots 0-3 actuator failed", CHECKPOINT, cfg, seed=SEED, comm_range=20,
                           fault_json=stop4("actuator"), decisions=180),
                run_policy(f"{name}, robots 0-3 shut down", CHECKPOINT, cfg, seed=SEED, comm_range=20,
                           fault_json=stop4("shutdown"), decisions=180)]
        print(summary(pair))
        for r in pair:
            print(r.label, "|", r.note)
        show(render_side_by_side(pair, "measure_relay_r20_" + ("off" if name == "rules off" else "AB"), fps=6,
                                 show_paths=False, max_events=3, panel_width=6))

Saved output:

run                                    decisions    yields reselects     waits    pushes  backoffs  retreats unknown_contacts  relay-dependent (yield/wait/push/retreat)
rules off, robots 0-3 actuator failed        165         0         0         0         0         0         0      1416  0/0/0/0
rules off, robots 0-3 shut down              163         0         0         0         0         0         0      1396  0/0/0/0
rules off, robots 0-3 actuator failed | seed 20000, range 20, coverage 0.95 after 165 decisions
rules off, robots 0-3 shut down | seed 20000, range 20, coverage 0.95 after 163 decisions
20261022_163741_246x146_16agents_mockup_measure_relay_r20_off.gif


Saved output:

<IPython.core.display.Image object>

Saved output:

run                                    decisions    yields reselects     waits    pushes  backoffs  retreats unknown_contacts  relay-dependent (yield/wait/push/retreat)
rules A+B (yield radius 5), robots 0-3       129        46        46         0         0         0         0         0  0/0/0/0
rules A+B (yield radius 5), robots 0-3       142        52        52         0         0         0         0         0  0/0/0/0
rules A+B (yield radius 5), robots 0-3 actuator failed | seed 20000, range 20, coverage 0.95 after 129 decisions
rules A+B (yield radius 5), robots 0-3 shut down | seed 20000, range 20, coverage 0.95 after 142 decisions
20261022_163908_246x146_16agents_mockup_measure_relay_r20_AB.gif


Saved output:

<IPython.core.display.Image object>

## Cell 32 id=05e1f2a3 type=markdown execution=None

### 5.5 3단계 관문 요약: 성분 간 목표 신탁 P0와 회피형 조율의 한계 (2026-10-12, 태그 20261012_p0)

5.2절에서 통신 20칸(`108.7`스텝)과 팀 전체 통신(`89.8`스텝) 사이에 남은 약 19스텝의 격차가 **서로 다른 통신 성분에 속한 로봇들이 상대 성분의 목표를 몰라서 생기는 중복 이동** 때문인지 검증하기 위해, 지도 합집합은 그대로 둔 채 **목표 좌표만 모든 로봇에게 즉시 알려주는 목표 신탁(`CoordinationConfig.goal_oracle=True`)** 관문 실험(P0)을 수행했다(`docs/handoff/p0_scripts_20261012/out/20261012_p0/tables.md`).


## Cell 33 id=0b19677b type=markdown execution=None


| 조건 (`AB_r5_d0`, 20시드 평균) | 합집합 0.95 도달 (`T_union`) | 최대 성분 0.95 (`T_largest`) | 에피소드당 양보 횟수 | 성분 간 양보 횟수 | 시드별 짝 개선량 `U = T(now) - T(oracle)` [95%] |
|---|--:|--:|--:|--:|---|
| 통신 20칸, 현재 (`now`) | 108.7 [104.9, 113.0] | 143.8 | 157.7 | 0.0 | (기준) |
| 통신 20칸, **목표 신탁 (`goal_oracle`)** | **107.7** [104.1, 111.3] | 148.4 | 169.2 | **6.8** | **+1.0스텝 [-0.1, +2.7]** (`U / T = +0.9%`) |
| 통신 40칸, 현재 / 목표 신탁 | 89.5 / 89.5 | 105.0 / 105.0 | 93.0 / 93.0 | 0.0 / 0.0 | +0.0스텝 [+0.0, +0.0] |
| 팀 전체 지도 (`team map`) | 89.8 [86.9, 93.0] | 89.8 | 64.7 | 0.0 | 팀 지도 대비 격차 18.9스텝 중 신탁 회수율 **5%** |
| 통신 20칸 + 4대 구동부 고장, 현재 / 신탁 | 131.2 / 129.4 | 173.2 / 169.8 | 121.8 / 117.4 | 0.0 / 5.8 | +1.8스텝 [-0.2, +5.0] (`U / T = +1.4%`) |

- **관문 판정 — FOLD (회피형 조율 연구 종료)**: 사전 등록한 통과 기준은 `U >= 0.10 * T(now)`(10.9스텝 단축)였으나 실제 개선은 **+1.0스텝(0.9%)**에 그쳤고 95% 신뢰구간이 0을 포함했다.
- **원인 진단**: 단절된 두 성분의 로봇이 반경 5칸 이내의 같은 프런티어를 동시에 노리는 사건 자체가 에피소드당 **6.8회**로 드물었다. 즉 통신 20칸과 팀 전체 지도 사이의 19스텝 격차는 목표 겹침이 아니라 **지도 지식(어느 방이 이미 탐색되었는가)의 부재**에서 비롯된다.
- 이 결과에 따라 "서로 피하는(회피형) 조율"에 원거리 상관·통신 자원을 투입하는 방향은 접고(FOLD), 지도·작업 완료 지식과 역할 분담이 직접 필요한 **능동형 작업 수행 환경(6절)**으로 연구를 전환했다.

## Cell 34 id=e842c268 type=markdown execution=None

## 6. 작업 수행 환경 본 측정 종합: 동기화 신탁 관문과 이동 짝 랑데부 관문

목표 신탁 관문(5.5절)의 결론에 따라, 로봇의 임무를 단순 탐색에서 **미지의 비정형 지도 곳곳에 놓인 작업(Task) 50개를 발견하고 방문하여 처리하는 환경**으로 전환했다(`sim2d/tasks.py`의 `TaskSyncEnv`, `sim2d/rendezvous.py`의 `RendezvousEnv`).


## Cell 35 id=6cebf4df type=markdown execution=None

### 6.1 4단계 측정 요약: 작업 수행 환경과 무비용 동기화 신탁 관문 (2026-10-13, 태그 20261012_sync)

- **환경 설계 (`TaskSyncEnv`)**:
  - **약한 비정형 지도 (`MapConfig(door_layout="random", tile_transform="flip")`)**: 시드마다 문 위치와 타일 대칭이 달라져 지도를 미리 외울 수 없다.
  - **작업 50개 배치 및 현장 완료 확인**: 타일마다 2개씩 총 50개 작업이 빈칸에 놓인다. 작업 완료 여부는 그 칸을 직접 보거나 완료한 성분과 통신이 연결되어야만 알 수 있다. 따라서 다른 성분이 이미 끝낸 작업으로 향하는 **헛걸음(`wasted_decisions`)**이 발생한다.
- **무비용 주기적 동기화 신탁 (`sync_period=40`)**: 40결정마다 이동 비용 없이 전원의 지도와 작업 완료 기록을 합치는 이상적 상한 조건이다.
  - **정보만 동기화 (`T_irr_P40`)**: 지도와 작업 상태만 합치고, 배정은 각 성분이 독립적으로 수행한다.
  - **동기화 + 역할 분담 (`T_irr_S40`, `sync_split=True`)**: 동기화 시점에 열린 작업마다 합친 지도 기준 최단 경로 로봇을 담당자(`owner`)로 지정해 전원에게 알린다.


## Cell 36 id=db2f11ba type=markdown execution=None


#### 작업 50개 중 48개 완료 스텝 (`T_task95`) 측정 결과

| 조건 | 20시드 평균 (`20000~20019`) | 현재 대비 개선 [95%] (20시드) | 60시드 합산 개선 [95%] (`20000~20059`) | 에피소드당 헛걸음 결정 수 | 성분 간 동일 작업 중복 배정 |
|---|--:|---|---|--:|--:|
| 현재 (`T_irr_now`, 통신 20칸) | 124.2 | (기준) | (기준, 평균 122.1) | 56.6 | 17.4 |
| 40결정마다 동기화, **정보만** (`T_irr_P40`) | 133.4 | -9.2 [-22.4, +3.5] | (측정 생략) | **276.4** | **231.5** |
| 40결정마다 동기화 **+ 역할 분담** (`T_irr_S40`) | **111.0** | **+13.3 [+2.9, +23.8]** (+10.7%) | **+16.4 [+10.6, +22.3]** (+13.4%) | **32.7** | 9.4 |
| 팀 전체 지도 (`T_irr_team`) | 95.5 | +28.8 [+20.6, +37.1] (+23.1%) | (기준 상한) | 0.0 | 0.0 |

- **관문 판정 — PASS (60시드 점추정 +13.4% >= 10% 문턱)**: 주기적 동기화에 **역할 분담(담당 지정)**을 결합하면 헛걸음이 줄고 작업 완료가 평균 16.4스텝 빨라졌다.
- **핵심 메커니즘 발견**: 
    - **정보만 합치면(`T_irr_P40`) 오히려 현재보다 9.2스텝 느려지고 헛걸음이 56.6 → 276.4결정으로 폭증한다.** 
    - 새 미완료 작업의 위치를 전원이 동시에 알게 되면서 서로 떨어진 모든 통신 성분이 각자 같은 작업으로 로봇을 보내기 때문이다. 
    - 즉 **지식 공유는 반드시 대칭을 깨는 역할 분담과 짝지어져야 한다.**


## Cell 37 id=8f6be5fd type=markdown execution=None

### 6.2 작업 수행 환경 실행 및 시각화 보조 함수 정의

`TaskSyncEnv`를 학습 정책(`CHECKPOINT`)과 결합해 실행하는 `run_task_policy`, 작업 완료 및 헛걸음 통계를 요약하는 `task_summary`, 작업 상태(미발견·열림·완료·헛걸음)를 지도 위에 그리는 `render_tasks` 함수를 정의한다.

## Cell 38 id=624ed9e5 type=code execution=12

# ---- 6.2 작업 수행 환경 실행 및 시각화 보조 함수 정의 ----
import json
import matplotlib.pyplot as plt
from matplotlib import animation
import sim2d.tasks
importlib.reload(sim2d.tasks)
from sim2d.tasks import TaskSyncConfig, TaskSyncEnv
from sim2d.maps import MapConfig, tiled_shape
import mockup as _mk


def _task_state(env):
    """One decision of the task layer: where the tasks are, which are done, which some robot knows of, who goes where."""
    alive = np.asarray(env._status_array()) != _mk._SHUTDOWN
    tx, ty = env.task_xy[:, 0], env.task_xy[:, 1]
    known = (env.beliefs[alive][:, ty, tx] != env.UNKNOWN).any(axis=0)
    return {"done": env.task_done.copy(), "known": known, "task_of": env.task_of.copy(),
            "stats": dict(env.task_stats)}


def run_task_policy(label, task_sync, seed=20000, comm_range=20.0, irregular=True, decisions=250,
                    coordination=CoordinationConfig(goal_yield=True, passage_priority=True, yield_radius=5.0, safety_distance=0)):
    """One episode of the trained 16-robot policy with the task layer, one frame per decision, until every task is done."""
    import torch
    import episode_runtime as er
    import train

    map_config = MapConfig(door_layout="random", tile_transform="flip", seed=seed) if irregular else None

    class Env(TaskSyncEnv):
        def __init__(self, *a, **k):
            if map_config is not None:
                k["map_config"] = map_config
            super().__init__(*a, coordination=coordination, task_sync=task_sync, **k)

    saved = train.MultiAgentExplorationEnv
    train.MultiAgentExplorationEnv = Env
    try:
        device = torch.device("cpu")
        raw, meta, cfg = er.load_checkpoint(Path(CHECKPOINT), device)
        h, w = tiled_shape((5, 5))
        over = {"num_agents": 16, "map_tiles_x": 5, "map_tiles_y": 5, "map_width": w, "map_height": h, "fault_preset": "none",
                "fault_json": None, "execution_mode": "grid", "seed": seed, "max_episode_steps": decisions}
        over.update({"comm_preset": "ideal", "comm_json": None} if comm_range is None else
                    {"comm_preset": "mesh", "comm_json": json.dumps({"comm_range": float(comm_range)})})
        cfg = train.PPOConfig(**{**vars(cfg), **over})
        env = er.make_env_from_cfg(cfg)
        model = er.build_trained_model(env, cfg, raw, device)
        model.eval()
        env.reselect_fn = lambda o, m, a: er.trained_actions(model, o, m, device, stochastic=False, aux=a)
        obs, info = env.reset(seed=seed)
        rec = _mk.Recorder(env, every_micro=False)
        extras = [_task_state(env)]

        def hook(e, micro):
            before = len(rec.frames)
            rec._hook(e, micro)
            if len(rec.frames) > before:
                extras.append(_task_state(e))
        env.frame_hook = hook
        rng = np.random.default_rng(seed)
        t48 = None
        for _ in range(decisions):
            act = er.select_actions("trained", env, obs, info, rng, model, device, stochastic=False)
            obs, r, term, trunc, info = env.step(act)
            if t48 is None and env.task_done.sum() >= 48:
                t48 = env.step_count
            if env.task_done.all() or trunc:
                break
        before = len(rec.frames)
        rec.flush()
        if len(rec.frames) > before:
            extras.append(_task_state(env))
        run = _mk.Run(label, env.gt_map.copy(), rec.frames, dict(env.coord_stats), list(env.event_log),
                      f"seed {seed}, {'irregular' if irregular else 'tiled'} map, range {comm_range or 'team'}")
        run.tasks, run.task_xy, run.period = extras, env.task_xy.copy(), task_sync.sync_period
        run.t48, run.t50 = t48, (env.step_count if env.task_done.all() else None)
        return run
    finally:
        train.MultiAgentExplorationEnv = saved


def task_summary(runs):
    head = f"{'run':40s} {'48 of 50 done':>13s} {'all 50 done':>11s} {'wasted trips':>12s} {'decisions on them':>17s} {'same task, 2 comps':>18s}"
    out = [head]
    for r in runs:
        s = r.tasks[-1]["stats"]
        out.append(f"{r.label[:40]:40s} {str(r.t48 or '-'):>13s} {str(r.t50 or '-'):>11s} {int(s['wasted_assignments']):12d} "
                   f"{int(s['wasted_decisions']):17d} {int(s['cross_component_same_task']):18d}")
    return "\n".join(out)


def _draw_tasks(ax, run, k):
    fr, ts = run.frames[k], run.tasks[k]
    _mk._draw(ax, run, fr, None, show_paths=False, show_links=True, max_events=0)
    xy, done, known = run.task_xy, ts["done"], ts["known"]
    hidden, open_, closed = ~known & ~done, known & ~done, done
    ax.scatter(xy[hidden, 0], xy[hidden, 1], s=14, marker="s", facecolors="none", edgecolors=(0.45, 0.45, 0.45), lw=0.8, zorder=3)
    ax.scatter(xy[open_, 0], xy[open_, 1], s=30, marker="D", color="gold", edgecolors="k", lw=0.6, zorder=3)
    ax.scatter(xy[closed, 0], xy[closed, 1], s=22, marker="P", color=(0.2, 0.6, 0.2), lw=0.4, zorder=3)
    wasted = 0
    for i, t in enumerate(ts["task_of"]):
        if t < 0 or fr.status[i] != _mk._ACTIVE:
            continue
        bad = bool(done[t])
        wasted += bad
        ax.plot([fr.positions[i, 0], xy[t, 0]], [fr.positions[i, 1], xy[t, 1]], ls="--", lw=1.4 if bad else 0.9,
                color="red" if bad else (0.1, 0.5, 0.1), alpha=0.9 if bad else 0.6, zorder=4)
        if bad:
            ax.add_patch(plt.Circle((fr.positions[i, 0], fr.positions[i, 1]), 1.6, fill=False, color="red", lw=1.4, zorder=6))
    sync = run.period > 0 and fr.step > 0 and fr.step % run.period == 0
    s = ts["stats"]
    ax.set_title(f"{run.label}\ndecision {fr.step}{'  [SYNC]' if sync else ''}  |  tasks done {int(done.sum())}/50  |  "
                 f"on wasted trips now {wasted}, so far {int(s['wasted_decisions'])}", fontsize=9, color="purple" if sync else "k")


def render_tasks(runs, name, fps=6, panel_width=7.0):
    """One GIF, the runs side by side (1 x N), in lockstep by decision; returns its path under outputs/mockups/."""
    n = max(len(r.frames) for r in runs)
    h, w = runs[0].gt.shape
    fig, axes = plt.subplots(1, len(runs), figsize=(panel_width * len(runs), panel_width * h / w + 1.0), squeeze=False)
    axes = axes[0]

    def update(k):
        for ax, run in zip(axes, runs):
            _draw_tasks(ax, run, min(k, len(run.frames) - 1))
        fig.tight_layout()
        return list(axes)

    path = _mk._out_path(name, len(runs[0].frames[0].positions), runs[0].gt.shape)
    anim = animation.FuncAnimation(fig, update, frames=n + 4, blit=False)
    anim.save(path, writer=animation.PillowWriter(fps=fps))
    plt.close(fig)
    return path

## Cell 39 id=06c1d2e3 type=markdown execution=None

### 6.3 작업 수행 시드 20000 3조건 비교 실행 및 시각화 (tasks_sync40_seed20000)

시드 `20000` 한 판에 대해 (왼쪽) 현재(`now`), (가운데) 40결정마다 정보만 동기화(`knowledge only`), (오른쪽) 40결정마다 동기화 + 역할 분담(`division of labour`) 세 조건을 1x3으로 나란히 실행하고 영상으로 비교한다. 영상은 `assets/movie/05_simul_mockup/`에 mp4로 저장한다.


## Cell 40 id=22f06e11 type=markdown execution=None


#### 작업 수행 환경 추가 기호 (6절 전용)

| 표시 | 뜻 |
|---|---|
| 회색 빈 사각형 | 아직 어느 로봇의 지도에도 들어오지 않은 미발견 작업 |
| 노란 마름모 | 누군가의 지도에 들어왔으나 아직 완료되지 않은 열린 작업 |
| 초록 + | 로봇이 도달하여 완료된 작업 |
| 초록 점선 | 로봇이 배정받아 정상적으로 이동 중인 작업 연결선 |
| 빨간 점선 + 빨간 원 | **헛걸음(wasted trip)**: 다른 통신 성분이 이미 완료했으나 이를 모른 채 이동 중인 로봇 |
| 제목의 `[SYNC]` (보라색) | 해당 결정 스텝이 끝날 때 주기적 동기화 신탁이 작동함 |


## Cell 41 id=43fdbb2f type=markdown execution=None

#### 시뮬레이션 설명

- **환경과 정책**: 
  - 5x5 타일 지도(246x146)에서 16대 학습 체크포인트(`large16_C0_seed7_2000upd/last`)가 결정론적 `argmax`로 목표를 고르고, 규칙 A+B(양보 반경 5칸)와 통신 20칸 조건을 적용한다. 
  - 지도는 시드 `20000`의 약한 비정형 지도(`door_layout="random"`, `tile_transform="flip"`)이며 타일마다 작업 2개, 모두 50개가 빈칸에 놓인다. 
  - 작업 완료 여부는 그 칸을 직접 보거나 완료한 성분과 통신이 연결되어야만 알 수 있다.

- **세 패널의 차이는 동기화 방식뿐이다**: 지도, 로봇 초기 배치, 정책, 규칙, 작업 위치가 같고 다음만 다르다.
  - `now`(왼쪽): 동기화가 없고 각 통신 성분이 자기가 아는 작업만 탐욕적으로 배정한다.
  - `knowledge only`(가운데): 40결정마다 이동 비용 없이 전원의 지도와 작업 완료 기록을 합치지만 배정은 각 성분이 독립적으로 한다.
  - `division of labour`(오른쪽): 같은 시점에 합친 뒤 열린 작업마다 합친 지도 기준 최단 경로 로봇을 담당자로 지정해 전원에게 알린다.

- **영상 읽는 법**: 
  - 프레임 하나가 결정 한 번(미세 스텝 5회)이며 세 패널이 같은 결정 번호로 함께 진행한다. 
  - 먼저 끝난 패널은 마지막 프레임을 유지한다. 각 패널 제목에는 결정 번호, 완료 작업 수(`/50`), 지금 헛걸음 중인 로봇 수와 누적 헛걸음 결정 수가 표시되고, 동기화가 작동하는 결정(40, 80, 120, ...)에는 `[SYNC]`가 보라색으로 붙는다(`now` 패널은 동기화가 없어 붙지 않는다). 
  - 작업 기호(회색 빈 사각형, 노란 마름모, 초록 +, 초록·빨간 점선)의 뜻은 0.2절 표를 따른다.

- **볼 지점**: 
  - 결정 40과 80의 `[SYNC]` 직후 가운데 패널에서 빨간 원이 여러 로봇에 동시에 켜지는지, 오른쪽 패널에서는 같은 시점에 빨간 원이 적은지, 마지막 작업이 어느 패널에서 가장 늦게 완료되는지를 비교한다. 
  - 아래 표는 이 시드의 로그 수치이며 20시드 평균과 방향이 다른 항목은 6.3절 해석 셀에서 따로 설명한다.


## Cell 42 id=cd436fcc type=markdown execution=None

#### 실행 결과 및 로그 기반 해석

| 조건 (`seed=20000`, 약한 비정형 지도, 통신 20칸) | 48개 완료 (`48 of 50 done`, `T_task95`) | 50개 전량 완료 (`all 50 done`, `T_task100`) | 헛걸음 배정 (`wasted trips`) | 헛걸음 로봇-결정 (`decisions on them`) | 성분 간 동일 작업 중복 (`same task, 2 comps`) | 20시드 평균 `T_task95` [95%] | 20시드 평균 `T_task100` | 20시드 평균 헛걸음 결정 |
|---|--:|--:|--:|--:|--:|---|--:|--:|
| `now (range 20)` | 127결정 | **143결정** | 11회 | 65결정 | 14회 | 124.2 [114.9, 133.6] | 156.6결정 | 56.6결정 |
| `sync every 40, knowledge only` | 115결정 | 152결정 | **45회** | **305결정** | **265회** | 133.4 [121.4, 145.4] | 157.8결정 | **276.4결정** |
| `sync every 40 + division of labour` | **113결정** | 146결정 | **5회** | **38결정** | **10회** | **111.0** [102.5, 119.8] | **137.6결정** | **32.7결정** |


## Cell 43 id=c96dcb81 type=markdown execution=None


- **정보만 동기화(`knowledge only`)할 때의 집단 쏠림과 헛걸음 폭증**:
  - 40결정마다 지도와 작업 목록만 전원에 합쳐 주자, 서로 떨어진 두 성분이 같은 작업을 동시에 배정하는 횟수(`same task, 2 comps`)가 시드 20000에서 `14 → 265`회로 **19배** 치솟았고, 이미 다른 성분이 끝낸 작업으로 향하는 헛걸음 배정은 `11 → 45`회, 헛걸음에 낭비한 로봇-결정은 `65 → 305`결정으로 **4.7배** 폭증했다(20시드 평균에서도 `56.6 → 276.4`결정). 
  - GIF 가운데 패널에서 결정 40과 80 `[SYNC]` 직후 빨간 원과 빨간 점선이 다수 로봇에 동시에 켜지는 장면이 바로 이 현상이다.


## Cell 44 id=2c90daae type=markdown execution=None

- **시드 20000과 20시드 평균의 괴리 1 — 왜 시드 20000에서는 `knowledge only`의 48개 완료(`115`결정)가 `now`(`127`결정)보다 빨랐는가**:
  - 20시드 평균에서 `knowledge only`의 `T_task95`는 `133.4`결정으로 `now`(`124.2`결정)보다 **9.2결정 느리다**. 
  - 그러나 시드 20000 한 판에서는 오히려 `knowledge only`가 `115`결정으로 `now`(`127`결정)보다 12결정 빨랐다.
  - 본 측정 로그(`T_irr_now.jsonl`, `T_irr_P40.jsonl`)를 확인하면, 시드 20000의 `now`에서는 자기 성분이 아는 작업만 처리하다 보니 경로가 열리는 알려진 작업이 없어 놀게 되는 결정(`no_path`)이 **421회**(`knowledge only`는 96회) 발생하여 100결정 이후(45~48번째 작업 구간) 진행이 정체되었다(아래 6.4절 오른쪽 검정 실선 참고). 
  - 반면 `knowledge only`는 결정 80 동기화 덕분에 남은 작업 위치를 알게 되어 48번째 작업까지는 115결정에 통과했으나, 로봇들이 같은 작업으로 몰려다닌 대가로 마지막 50번째 작업 완료(`152`결정)는 세 조건 중 가장 늦었다.

- **시드 20000과 20시드 평균의 괴리 2 — 왜 `division of labour`는 48개 완료(`113`결정)에서 가장 빠르지만 50개 완료(`146`결정)에서는 `now`(`143`결정)보다 3결정 늦었는가**:
  - 20시드 평균에서는 `division of labour`가 `T_task95`(`111.0` 대 `124.2`결정)와 `T_task100`(`137.6` 대 `156.6`결정) 모두에서 `now`보다 뚜렷이 빠르다.
  - 시드 20000에서도 `division of labour`는 헛걸음 결정을 `65 → 38`결정으로 줄이며 48개 완료를 **113결정**, **49개 완료를 123결정**에 끝냈다(`task_done_step` 로그 기준 50개 중 49개가 123결정 이내 완료). 
  - 그러나 마지막 1개 작업(49번 인덱스)이 아직 어느 로봇의 라이다에도 포착되지 않은 **미발견 작업(회색 빈 사각형)**으로 남아 있었고, 이 마지막 칸을 탐색 정책으로 우연히 발견해 도달하기까지 23결정(`123 → 146`결정)이 걸렸다. 
  - 즉 동기화 신탁과 역할 분담은 **이미 발견된 작업의 중복 배정과 헛걸음을 제거할 뿐, 아직 아무도 보지 못한 미발견 작업의 위치를 알려주지는 않는다**는 사실이 시드 20000의 마지막 구간(`123~146`결정)에 그대로 나타난다.

## Cell 45 id=13a9a343 type=code execution=13

# ---- 6.3 작업 수행 시드 20000 3조건 비교 실행 및 시각화 (tasks_sync40_seed20000) ----
if RUN_POLICY_SCENES:
    TASK_SEED = 20000          # every policy scene of this notebook uses 20000; not chosen by its result
    task_runs = [run_task_policy("now (range 20)", TaskSyncConfig(tasks_per_tile=2), seed=TASK_SEED),
                 run_task_policy("sync every 40, knowledge only", TaskSyncConfig(tasks_per_tile=2, sync_period=40), seed=TASK_SEED),
                 run_task_policy("sync every 40 + division of labour",
                                 TaskSyncConfig(tasks_per_tile=2, sync_period=40, sync_split=True), seed=TASK_SEED)]
    print(task_summary(task_runs))
    for r in task_runs:
        print(r.label, "|", r.note)
    show(render_tasks(task_runs, "tasks_sync40_seed20000"))

Saved output:

run                                      48 of 50 done all 50 done wasted trips decisions on them same task, 2 comps
now (range 20)                                     127         143           11                65                 14
sync every 40, knowledge only                      115         152           45               305                265
sync every 40 + division of labour                 113         146            5                38                 10
now (range 20) | seed 20000, irregular map, range 20.0
sync every 40, knowledge only | seed 20000, irregular map, range 20.0
sync every 40 + division of labour | seed 20000, irregular map, range 20.0
20261022_164102_246x146_16agents_mockup_tasks_sync40_seed20000.gif


Saved output:

<IPython.core.display.Image object>

## Cell 46 id=06d2e3f4 type=markdown execution=None

### 6.4 작업 완료 곡선 확인: 20시드 평균 대 시드 20000 (20261012_sync)

정책을 다시 실행하지 않고 `results/task_sync/20261012_sync/*.jsonl`에 저장된 본 측정 로그를 읽어, 결정 스텝에 따른 누적 작업 완료 수 곡선을 (왼쪽) 20시드 평균과 (오른쪽) 위 GIF의 시드 `20000`에 대해 그린다.

## Cell 47 id=bc41347a type=code execution=14

# ---- 6.4 작업 완료 곡선 확인: 20시드 평균 대 시드 20000 (20261012_sync) ----
import json
import matplotlib.pyplot as plt

TASK_RESULTS = ROOT / "results" / "task_sync" / "20261012_sync"
CURVES = [("T_irr_now", "now (range 20)", "k", "-"), ("T_irr_P40", "sync every 40, knowledge only", "tab:red", "--"),
          ("T_irr_S40", "sync every 40 + division of labour", "tab:blue", "-"), ("T_irr_team", "team map", "tab:green", ":")]


def _done_curves(cell, horizon=250):
    """tasks done per decision, one row per seed; an episode that ended keeps its last value."""
    rows = []
    for line in (TASK_RESULTS / f"{cell}.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            d = e["series"]["tasks_done"][:horizon]
            rows.append((e["seed"], d + [d[-1]] * (horizon - len(d))))
    return dict(rows)


if (TASK_RESULTS / "T_irr_now.jsonl").exists():
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.2), sharey=True)
    for cell, label, color, ls in CURVES:
        c = _done_curves(cell)
        seeds = [s for s in sorted(c) if s < 20020]
        mean = np.mean([c[s] for s in seeds], axis=0)
        axes[0].plot(np.arange(1, len(mean) + 1), mean, color=color, ls=ls, lw=1.8, label=label)
        axes[1].plot(np.arange(1, len(c[20000]) + 1), c[20000], color=color, ls=ls, lw=1.8, label=label)
    for ax, title in zip(axes, ("mean of seeds 20000-20019", "seed 20000 (the GIF above)")):
        ax.axhline(48, color="0.6", lw=0.8)
        for x in range(40, 250, 40):
            ax.axvline(x, color="tab:purple", lw=0.5, alpha=0.4)
        ax.set_xlabel("decision")
        ax.set_title(f"irregular map, tasks done ({title})", fontsize=10)
        ax.set_xlim(0, 200)
    axes[0].set_ylabel("tasks done (of 50)")
    axes[0].legend(fontsize=8, loc="lower right")
    fig.text(0.5, -0.02, "grey line: 48 of 50 (the completion criterion); purple lines: synchronisations every 40 decisions",
             ha="center", fontsize=8)
    fig.tight_layout()
    plt.show()
else:
    print("no results at", TASK_RESULTS)

Saved output:

<Figure size 1300x420 with 2 Axes>

## Cell 48 id=06e3f4a5 type=markdown execution=None

### 6.5 5단계 관문 요약: 실제 이동 짝 랑데부 1단계 측정 (2026-10-15, 태그 20261014_rdv)

6.1절의 동기화 신탁(`S40`)은 이동 없이 전원의 지도를 합쳤을 때 +13.3스텝(20시드)의 이득이 있음을 보였다. 이 이득이 **로봇이 실제로 약속 장소까지 걸어가서 만나는 분산 짝 랑데부(`sim2d/rendezvous.py`의 `RendezvousEnv`)**에서도 남는지 검증한 1단계(Stage R) 본 측정 결과다(`docs/handoff/rdv_scripts_20261013/out/20261014_rdv/tables.md`).

- **비교 조건 설계**:
  - **`R0` (`now`)**: 현재 기준선(통신 20칸, 성분 내 탐욕 작업 배정).
  - **`R1` (`encounter_split`)**: 랑데부 이동 없이, 로봇들이 탐색·작업 중 **우연히 통신 성분이 합쳐졌다가 갈라질 때 열린 작업의 담당자(`owner`)를 정해 기억**하는 조건.
  - **`R2` / `R2a` / `R2b` (`pair rendezvous`)**: 고정된 8쌍(`(0,1), (2,3), ..., (14,15)`)이 주기 `P = 40 / 20 / 80`결정마다 서로 다른 성분에 있으면 마지막으로 함께 알던 공유 빈칸 중심(`meeting_point`)으로 최대 `W = 16`결정 동안 이동해 만나고 지도·작업 담당을 정산하는 조건(`R2L`·`R2aL`·`R2bL`은 포기 없이 만날 때까지 이동하는 `W = P` 변형).

#### 실제 이동 짝 랑데부 본 측정 결과 (약한 비정형 지도, 시드 20000~20019, 20시드 평균)

| 셀 | 조건 설명 | 48개 완료 (`T_task95`) [95%] | `R0` 대비 개선 `U` [95%] | 50개 완료 (`T_task100`) | 헛걸음 결정 수 | 랑데부 이동에 쓴 로봇-결정 | 낡은 담당 정보로 막힌 횟수 (`stale_blocked`) |
|---|---|--:|---|--:|--:|--:|--:|
| **`R0`** | 현재 (`now`, 통신 20칸) | 124.2 [114.9, 133.6] | (기준) | 156.6 | 56.6 | 0.0 | 0.0 |
| **`R1`** | **우연한 만남 시 역할 분담 (이동 없음)** | **121.3** [112.2, 131.2] | **+2.9 [-7.7, +13.1]** | **151.8** | **25.9** | 0.0 | 0.0 |
| **`R2`** | `R1` + 짝 랑데부 (`P=40, W=16`) | 143.0 [133.0, 153.6] | **-18.8 [-30.3, -7.8]** | 179.8 | 32.5 | **575.0** | **87.8** |
| **`R2a`** | `R1` + 짝 랑데부 (`P=20, W=16`) | 174.5 [159.4, 190.2] | -50.2 [-66.8, -33.8] | 211.3 | 28.9 | 794.3 | 211.8 |
| **`R2b`** | `R1` + 짝 랑데부 (`P=80, W=16`) | 127.5 [118.0, 138.3] | -3.2 [-16.2, +7.8] | 168.7 | 29.1 | 307.3 | 62.6 |
| **`R2L`** | `R1` + 짝 랑데부 (`P=40, W=40`) | 147.8 [136.7, 159.3] | -23.5 [-36.2, -11.0] | 179.9 | 29.6 | 636.0 | 103.0 |
| **`S40`** | 무비용 동기화 신탁 (`P=40` + 역할 분담) | 111.0 [102.5, 119.8] | +13.3 [+2.9, +23.8] | 137.6 | 32.7 | 0.0 | 0.0 |
| **`T`** | 팀 전체 지도 (`team map`) | 95.5 [88.6, 102.0] | +28.8 [+20.6, +37.1] | 119.5 | 0.0 | 0.0 | 0.0 |

- **관문 판정 — FOLD (`R2`가 `R0`보다 5% 이상 빠른가)**: `R2`는 `R0`보다 오히려 평균 **18.8스텝(-15.1%) 느려졌으며** 95% 신뢰구간 전체가 음수(`[-30.3, -7.8]`)에 놓여 1단계 관문에서 기각(FOLD)되었다.
- **원인 진단 (왜 무비용 신탁 `S40`은 +13.3스텝인데 실제 이동 랑데부 `R2`는 -18.8스텝인가)**:
  1. **우연한 만남 시 역할 분담(`R1`)만으로 이미 헛걸음의 절반 이상이 제거된다**: 이동 없이 마주칠 때만 담당을 나눠도 헛걸음이 `56.6 → 25.9`결정으로 줄어들어, 일부러 걸어가서 추가로 줄일 수 있는 헛걸음 여지가 사라졌다.
  2. **왕복 이동 기회비용이 과도하다**: `R2`에서 에피소드당 평균 18.4회 랑데부를 시도하며 **575.0 로봇-결정**(로봇 16대 기준 에피소드당 약 36결정/대)을 약속 장소로 걸어가는 데 소모했고, 그중 절반 가까운 8.0회는 16결정 안에 만나지 못해 포기(`gave up`)했다.
  3. **2인 부분 정산이 만드는 낡은 담당 잠금(`stale_blocked = 87.8`)**: `S40`은 16대 전원이 동시에 정산하지만, 2인 짝 랑데부는 다른 제3의 로봇에게 소유권이 넘어간 작업 정보를 갱신받지 못해 아무도 가지 않는 잠금 현상을 유발했다.
  4. **공유 정보의 빈곤**: 랑데부를 시작할 때 두 로봇 중 새로운 미완료 작업 정보가 아예 없는 비율이 **72%**(`x = 'new open tasks found since parting > 0' share = 0.28`)에 달해, 대부분의 랑데부가 교환할 정보 없는 빈손 이동이었다.
- 따라서 고정 주기 짝 이동 랑데부 및 그 위에서의 2단계(양자 얽힘 보조 랑데부 선택, Stage Q)는 진행하지 않고 종료(FOLD)했으며, **이동 없는 우연한 접촉 시 역할 분담(`R1`)**이 분산 작업 수행의 실용적 해법임을 확인했다.

## Cell 49 id=4cbf127f type=markdown execution=None

## 7. 새 장면 실험 템플릿: 사용자 정의 지형과 규칙 조합 검증

### 7.1 손으로 만든 지형 및 규칙 매개변수 설정 안내

새로운 조율 규칙이나 환경 조건을 수정한 뒤 단위 장면에서 즉시 정성 검증하고 싶을 때는 아래 7.2절 셀을 복사하여 수정한다.

- `carve(gt)`: 벽(`0`)으로 채워진 지도 배열에서 통로나 방으로 열 칸을 `1`로 바꾼다(`gt[y, x]` 순서이며 `y`가 행, `x`가 열).
- `start`: 각 로봇의 시작 좌표 `(x, y)` 목록. `faults={로봇번호: "actuator" | "shutdown"}`을 넘기면 첫 결정 전에 해당 고장을 주입한다.
- `goals`: 각 로봇의 고정 목표 좌표 `(x, y)` 목록. `None`이면 고정 목표가 없는 상태(고장 로봇 등)가 된다.
- `CoordinationConfig(...)`: `goal_yield`, `passage_priority`, `yield_radius`, `safety_distance`, `lookahead`, `corridor_horizon`, `max_reselect`, `tiebreak_only`, `goal_oracle`, `legacy_motion` 등을 조합한다.
- `known`: `"all"`이면 모든 로봇이 지도를 처음부터 다 알고 시작하며, 함수 `(x, y) -> bool`을 넘기면 참인 칸만 알고 시작한다(규칙 A의 새 목표는 미탐색 칸과 인접한 프런티어에서 고른다).

### 7.2 예제 장면 실행 및 시각화: T자 교차로에서 세 로봇 조율 (t_junction)

## Cell 50 id=ec23c13a type=code execution=15

# ---- 7.2 예제 장면 실행 및 시각화: T자 교차로에서 세 로봇 조율 (t_junction) ----
def t_junction(gt):
    gt[14, 8:34] = 1        # 가로 통로
    gt[6:15, 20] = 1        # 세로 통로(위로)

start = [(9, 14), (33, 14), (20, 6)]
goals = [(33, 14), (9, 14), (20, 14)]
cfg = CoordinationConfig(goal_yield=False, passage_priority=True)
runs = [run_goals("rules off", carved_scene(start, t_junction, 50, RULES["off"]), goals),
        run_goals("rule B", carved_scene(start, t_junction, 50, cfg), goals, decisions=16)]
print(summary(runs))
show(render_side_by_side(runs, "t_junction", crop=((7, 35), (5, 16))))

Saved output:

run                                    decisions    yields reselects     waits    pushes  backoffs  retreats unknown_contacts  relay-dependent (yield/wait/push/retreat)
rules off                                     12         0         0         0         0         0         0        98  0/0/0/0
rule B                                        16         0         0        72         1         0         4         0  0/0/0/0
20261022_164231_50x30_3agents_mockup_t_junction.gif


Saved output:

<IPython.core.display.Image object>

## Cell 51 id=167791cb type=markdown execution=None

## 8. 집계 기준 고정과 정정 내역

### 8.1 이 노트북이 기대는 조건·체크포인트·원시 로그·집계 정의

- **체크포인트**: `model/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/last_masked_ippo_frontier.pth`(원시 로그의 `ckpt_sha = df5f57cfa6897d65`). 평가는 결정론적 `argmax`, 평가 시드 `20000~20019`(작업 수행 60시드 합산은 `20000~20059`)이다.
- **원시 로그와 환경 해시**: 탐색 조율 `results/coordination/20261008_coord`(`env_sha 1be145eea639db23`), 목표 신탁 `results/oracle_gate/20261012_p0`(`0caae1c372aff1c8`), 작업 동기화 `results/task_sync/20261012_sync`(`09ff25cedc7111d0`), 짝 랑데부 `results/rendezvous/20261014_rdv`, 중계 재활용 `results/recoverable_loss/20261006_comp_r4`. 환경 해시가 다른 태그의 값은 같은 표에 섞지 않는다.
- **집계 정의**:
  - `T_union`: 살아 있는 로봇 전체의 합집합 지도 탐색률이 처음 `0.95`에 닿는 결정 수.
  - `T_largest`: 가장 큰 통신 성분이 자기 지도로 처음 `0.95`에 닿는 결정 수. 이 노트북의 모든 표가 `0.95`이며 `0.90`은 쓰지 않는다.
  - `T_task95`, `T_task100`: 작업 50개 중 48개, 50개가 완료되는 첫 결정 수. 도달하지 못한 에피소드는 400으로 센서링한다.
  - `same task, 2 comps`: 에피소드당 서로 다른 통신 성분이 같은 열린 작업을 동시에 배정받은 횟수(`task_stats.cross_component_same_task`)의 20시드 평균.
  - 셀 출력의 장면별 결정 수와 충돌 거부 수는 결정 상한(120, 180 등)에서 자른 값이며, 원시 로그는 에피소드 종료까지의 값이다(예: 4.1절 `1,321회` 대 `1,633회`).

### 8.2 원시 로그 대조로 정정한 항목

| 항목 | 이전 표기 | 원시 로그 재집계 | 해석 |
|---|---|---|---|
| 정보만 공유한 `T_irr_P40`의 성분 간 중복 배정 | 127.0 | **231.5** | 현재(17.4)의 13배, 역할 분담(9.4)의 25배이다. 정보만 합치면 중복이 줄지 않고 크게 늘어난다는 6.1절의 결론이 더 강해진다. |
| 작업 수행 60시드 기준선 `T(now)` | 122.4 | **122.1** | 역할 분담 개선 +16.4 [+10.6, +22.3]는 그대로이고 비율은 +13.4%로 사전 등록 문턱 10%를 넘는다. |
| 5.5절 `T_largest` 문턱 | 0.90 | **0.95** | 표의 143.8, 148.4는 원래 0.95 기준 값이다. 목표 신탁이 가장 큰 성분의 도달을 4.6결정 늦춘 결과(FOLD 판정)는 바뀌지 않는다. |
| 5.1절 구동부 고장 중계 이득 | 153.3 대 170.3, +17.0, `T_largest` 0.90 기준 +26.6 | **149.3 대 165.5, +16.2 [+6.5, +26.7]**, `T_largest` 0.95 기준 +26.6 [+7.0, +45.2] | 이득은 통신 20칸에서만 구간이 0을 벗어난다(40칸은 +1.0 [-4.3, +6.0]). 17.0은 `20261008_coord` 규칙 없음 셀의 별도 측정값이다. 64대 행은 근거 로그가 없어 미확인으로 바꿨다. |
| 5.2절 규칙 A+B(5칸) 완전 정지 열과 회수 여지 | 137.9, +6.7 | **138.4, +7.2** | 137.9는 문턱 10칸 셀의 값이다. 규칙 A+B 아래에서 중계로 회수할 여지가 +17.0에서 +7.2로 줄었다는 결론은 유지된다. |

- 이 정정은 수치와 라벨을 바로잡은 것이며, 기존 해석(규칙 A가 대칭 깨기를 넘는 이득을 내고, 회피형 목표 신탁은 FOLD, 동기화는 역할 분담과 함께일 때만 이득, 이동 짝 랑데부는 FOLD)은 모두 유지된다.

## Cell 52 id=9949f731 type=markdown execution=None

## 9. 추가 연구 사항

1. **동일 정보 기준선**: 
    - 학습하지 않은 프런티어 선택 정책에도 같은 지도·통신·조율·작업 배정을 제공해, 학습된 정책이 더하는 가치를 환경 이득과 분리한다. 
    - 지금까지의 이득이 학습 때문인지 규칙과 정보 공유 때문인지는 이 기준선 없이 구분되지 않는다.
2. **핵심 조건의 반복**: 
    - 학습 시드를 여러 개로 늘리고 별도 평가 지도 집합에서 규칙 A+B와 작업 분담의 효과를 다시 확인한다. 
    - 현재는 학습 시드 하나와 평가 시드 20개의 탐색적 결과이므로 판정 단위를 학습 시드로 맞춘다.
3. **실제 구현 가능한 저비용 방식**: 
    - 우연한 접촉 시 담당 갱신(`R1`)을 기준으로 삼고, 오래된 담당의 만료·해제부터 검증한다. 
    - 짝 랑데부에서 `stale_blocked`가 87.8회까지 늘었던 원인이 낡은 담당 잠금이므로, 만료 규칙만으로 이 손실이 줄어드는지 먼저 본다.
4. **비용을 포함한 선택적 공유**: 
    - 고정 주기 대신 새 정보량, 중복 작업 위험, 예상 이동 비용을 기준으로 공유 여부를 결정한다. 
    - 정보만 공유한 조건에서 중복 배정이 17.4회에서 231.5회로 늘었으므로, 공유 시점을 중복 위험이 낮을 때로 제한하는 정책을 비교한다.
5. **지표 정리**:
    -  탐색 합집합, 한 성분이 이용 가능한 지도, 48개·50개 작업 완료, 실패율, 로봇별 이동 비용을 분리해 보고한다. 
    - 5.5절처럼 `T_union`과 `T_largest`의 결론이 갈리는 경우를 한 표에서 바로 읽을 수 있도록 문턱과 정의를 표 머리글에 함께 적는다.