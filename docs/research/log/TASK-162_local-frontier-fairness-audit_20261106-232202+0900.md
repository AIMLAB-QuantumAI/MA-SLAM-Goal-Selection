# TASK-162 local_frontier 대 trained_greedy 동일 조건 코드 감사

## 1. 감사 식별과 범위

- 상태: **PASS**. 요청한 네 항목의 동일 조건 검증을 완료했다.
- 감사일: 2026-11-06, Asia/Seoul.
- 작성자: Codex, Orca dispatched worker `task_97c8ed65ffba`.
- 실제 대상 저장소: `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`.
- 기준 HEAD: `29dde78272edc921b7f0a7a8268b53a7b7ca40cb`.
- Orca 시작 작업 트리 `C:/Users/kylhs/orca/workspaces/AIMLAB/audit-local-frontier`에는 대상 중첩 저장소가 없어 실제 저장소를 직접 읽었다.
- 허용된 변경: 이 Markdown 리포트 1개. 사용자가 지정한 단수 `docs/research/log/`를 따른다. 일반 저장소 규칙의 복수 `logs/` 추가 로그와 인덱스 행은 이번 단일 산출물 범위에 추가하지 않았다.
- 사전 변경: `notebooks/05_simul_mockup.ipynb`, `notebooks/07_benchmark_models.ipynb`가 이미 수정 상태였다. 내용을 열거나 수정하지 않고 바이트 해시로 보존을 검사했다.
- 운영 코드, `results/`, `runs/`, 지도, 체크포인트, 노트북을 수정하지 않았다. 학습, 환경 생성, 에피소드 rollout, 평가 재실행, 모델 로딩, GPU 실행 및 git add/commit/push를 수행하지 않았다.

감사의 공정성 기준은 **동일한 초기 지도·spawn, 관측/마스크 제공 규칙, 이동·센싱·통신·고장 설정, 종료 기준, 보상 계산**이다. 정책 행동이 달라진 뒤 관측 값과 궤적까지 서로 같아야 한다는 뜻은 아니다. 순수 배열 fixture와 저장된 결과 재집계는 실행했고 환경은 실행하지 않았다.

## 2. 판정 요약

| 검증 항목 | 판정 | 핵심 근거 |
| --- | --- | --- |
| 1. 관측 누출 | **PASS** | baseline은 제공된 관측과 `info['action_mask']`만 읽는다. 자기 행의 채널 0/1로 순위를 정하며 env/GT/전역 지도/다른 로봇 전체 위치를 읽지 않는다. |
| 2. 결정적 동점 처리 | **PASS** | FIFO BFS, 고정 이웃 순서, 오름차순 유효 인덱스, 엄격한 `>` 갱신으로 동점 시 최저 행 우선 인덱스를 선택한다. RNG 호출이 없다. |
| 3. 능력 동등성 | **PASS** | `policy` 분기는 모델 생성·행동 선택에만 적용된다. 두 정책은 동일 cfg로 만든 환경과 동일 마스크 검사·좌표 변환·step 경로를 사용한다. |
| 4. 조기 종료·보상 공정성 | **PASS** | 목표 coverage 0.95와 최대 1200 decisions를 공통 적용한다. 보상은 같은 환경 출력의 누적합 후 로봇 평균이다. 긴 실행의 비용 누적은 두 정책에 공통인 목적함수다. |

네 항목에서 FAIL 또는 UNCERTAIN은 발견되지 않았다. 아래의 재현 fixture는 PASS를 확인한 검사이며, 마지막 절의 미검증 범위는 정책 부진의 원인과 일반화에 대한 한계다.

## 3. 저장된 비교의 신원과 수치 재검산

producer는 `runs/active_exploration/iotj_training/20261105_020801_2626ae18e828`, checkpoint는 `best`, split은 `validation`, seeds는 `[20000, 20001, 20002]`다. 두 평가의 전체 `evaluation_config` 객체가 같고 `max_steps=1200`, `mode='benchmark'`도 같다.

평가 폴더는 다음과 같다. 아래에서 T와 F는 이 폴더의 약칭이다.

- T: `results/active_exploration/posttraining/20261105T130047_ab84cbf877154e23bcd3910d2e092cff`.
- F: `results/active_exploration/posttraining/20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb`.

근거는 각각 `identity.json:2–18,43–48,71–89`, `results.jsonl:1–3`, `map_episodes.jsonl:1–6`이다. `identity.json`의 집계값을 재사용하지 않고 각 `results.jsonl`의 세 행에서 산술평균을 다시 계산했다.

| 정책 | seed | 지도 계열 | decisions | coverage | reward, 로봇 평균 누적값 | collisions, 팀 누적값 | terminated | truncated |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| trained_greedy | 20000 | logistics | 1200 | 76.946511% | -1092.927642 | 27023 | false | true |
| trained_greedy | 20001 | office | 267 | 95.019814% | -55.339373 | 6088 | true | false |
| trained_greedy | 20002 | factory | 220 | 95.293599% | +125.638723 | 2338 | true | false |
| local_frontier | 20000 | logistics | 56 | 95.177014% | +237.204176 | 55 | true | false |
| local_frontier | 20001 | office | 47 | 95.457503% | +260.124002 | 18 | true | false |
| local_frontier | 20002 | factory | 50 | 95.378654% | +241.527760 | 185 | true | false |
| trained_greedy 평균 | 3개 seed | 동일 지도 집합 | 562.333333 | 89.086641% | -340.876097 | 11816.333333 | 2/3 성공 | 1/3 한도 도달 |
| local_frontier 평균 | 3개 seed | 동일 지도 집합 | 51.000000 | 95.337724% | +246.285313 | 86.000000 | 3/3 성공 | 0/3 |

**51과 562는 단일 에피소드 길이가 아니라 세 에피소드의 평균**이다. 학습 정책은 logistics에서 1200 decisions를 소모하고도 목표 coverage에 도달하지 못했다. office와 factory에서는 두 정책 모두 같은 95% 기준으로 종료했지만 학습 정책이 더 오래 걸렸다.

같은 seed에서 두 정책의 `map_episodes.jsonl:1,3,5` reset 객체 전체가 동일하다. 특히 다음 spawn seed와 지도 해시를 확인했다.

| selection seed | spawn seed | 지도 ID | SHA-256 |
| --- | ---: | --- | --- |
| 20000 | 1635134918 | synthetic_logistics__n016_b21000 | `07660b6425066c769ab237c10ef84646a7440b7446d90947342f5209bb83b84f` |
| 20001 | 1462267863 | synthetic_office__n016_b21000 | `1f103c2b408058416a5c711fda171b4e21986262962259941e0dbbcd4cc5d18f` |
| 20002 | 1053468800 | synthetic_factory__n016_b21000 | `e3873ca7181c40fd5d2c70236b30413e01577a95a397376b6ed8abc6c5fd0c73` |

validation 지도 세 파일의 실제 바이트 해시도 manifest와 일치했다. 지도 해상도는 0.4 m/cell, 크기는 160×240이며 센싱 반경 6 m→15 cells, decision당 최대 이동 2 m→5 cells, 통신 범위 20 m→50 cells가 양쪽에 동일하게 실현됐다. 근거는 두 `map_episodes.jsonl:1,3,5`와 `sim2d/research_environments.py:53–75`, `sim2d/external_maps.py:203–218`이다.

## 4. 항목 1: 관측 누출 — PASS

### 정책 호출과 실제 사용 입력

- `scripts/task154_posttraining.py:241–255`: 같은 `env.reset(seed=seed)` 또는 직전 `env.step`이 반환한 `obs, info`를 정책 분기에 전달한다.
- `scripts/task154_posttraining.py:149–152`: baseline wrapper는 `select_actions(obs, info)`만 호출하고 env를 넘기지 않는다.
- `scripts/posttraining_frontier.py:27–45`: 관측 배열을 확인하고 유일하게 접근하는 info 키는 `action_mask`다. 입력은 `[N,5,W,W]`, 마스크는 `[N,W*W]`이다. W는 일반적으로 홀수를 허용하지만 이번 양쪽 cfg에서 `local_window=33`이므로 `[16,5,33,33]`과 `[16,1089]`가 된다.
- `scripts/posttraining_frontier.py:51–78`: 로봇 i의 점수는 `a[i,0]`, `a[i,1]`, `mask[i]`만으로 계산된다. 채널 0/1 모두 0인 **현재 관측상 UNKNOWN**을 세는 것이며 미발견 영역의 실제 장애물/자유공간 상태를 읽는 것이 아니다. 모든 관측값의 finite 검사는 전체 배열을 보지만 타 로봇 행은 자기 행동의 점수 계산에 쓰지 않는다.
- `scripts/task154_posttraining.py:77–81`, `episode_runtime.py:140–152`, `model.py:159–168`: trained_greedy도 같은 관측과 action mask로 logits를 계산하고 유효 행동 중 argmax를 고른다. 평가 루프는 양쪽 행동을 `scripts/task154_posttraining.py:256–266`의 같은 마스크로 다시 검사한다.

**두 정책이 실제로 소비하는 정보가 완전히 같은 것은 아니다.** 학습 정책은 `aux_obs=true`에 따라 aux도 사용하며, baseline은 aux/KNN 및 관측 채널 2–4를 순위 계산에 쓰지 않는다. 따라서 baseline은 학습 정책에 제공되는 정보의 부분집합을 사용한다. 추가 정보가 baseline에만 주어지는 누출은 없다. aux는 KNN 8개×5 features와 상태/프런티어 힌트 6개로 구성된다(`sim2d/knn.py:122–137`).

### 실제 관측·마스크 생성부

이번 환경은 `train.py:478–488` → `sim2d/external_maps.py:203–210` → `sim2d/research_environments.py:78–84`를 통해 **ComponentMapEnv**가 된다. 따라서 `env.py`의 기본 구현만 읽어 판단하면 불완전하다.

- `env.py:1667–1681`: 기본 클래스의 local 관측 형식은 5채널 local crop이다.
- `sim2d/component_maps.py:486–500,534–569`: transport 모드에서는 각 로봇이 보유한 belief의 planning/IG/flow로 마스크를 만들며, 타 로봇의 goal 점유도 감지 가능성에 따라 필터링한다.
- `sim2d/component_maps.py:619–634`: 활동 로봇의 실제 crop은 그 로봇의 belief에서 생성된다. SHUTDOWN 행은 union을 볼 수 있지만 `sim2d/component_maps.py:573–576`이 마스크를 center 하나로 강제하고 baseline도 단일 후보를 즉시 반환한다(`scripts/posttraining_frontier.py:52–55`). 이번 실행은 fault preset이 none이다.
- `sim2d/kernels.py:618–655`: 채널 0은 알려진 장애물/overlay/맵 밖, 채널 1은 알려진 자유공간이다. 이 둘이 0이면 UNKNOWN이다. 채널 3은 필터링된 이웃 중 crop 안의 상대 위치를 표시한다.
- `env.py:1700–1738`: info에는 coverage, 지도 메타데이터, aux 등 관측 외 정보도 존재하지만 baseline은 이 중 action_mask만 읽는다.

마스크 자체는 crop 밖까지 포함하는 **보유 belief의 IG/flow**를 압축해 제공할 수 있다(`sim2d/kernels.py:851–865`). 따라서 '두 정책 모두 crop 바깥 정보가 전혀 없다'는 표현은 부정확하다. 이 마스크는 양쪽에 동일하게 제공되므로 비교상 baseline 특혜는 아니다. 학습 정책의 aux에도 보유 belief에서 계산한 프런티어 힌트가 있다(`sim2d/component_maps.py:570–595`).

평가 코드가 `env.global_map`이나 전체 위치를 읽는 부분(`scripts/task154_posttraining.py:246–250,261–274`)은 기록·시각화용이다. 해당 값은 baseline 선택 함수의 인수로 들어가지 않는다. 전역 정보가 쓰이는 별도 legacy 함수 `episode_runtime.frontier_greedy_actions(env, mask)`는 이번 분기의 호출 대상이 아니다(`scripts/task154_posttraining.py:149–152,255`).

## 5. 항목 2: 결정적 동점 처리 — PASS

- `scripts/posttraining_frontier.py:52`: `np.flatnonzero(mask[i])`로 유효 후보를 오름차순으로 순회한다.
- `scripts/posttraining_frontier.py:59–68`: deque FIFO와 고정 순서 `up, left, right, down`으로 자유공간 BFS 거리를 구한다. 집합 순회나 무작위 tie-break가 없다.
- `scripts/posttraining_frontier.py:69–77`: 점수는 인접 UNKNOWN 수에서 `0.1×BFS 거리`를 뺀 값이다. `score > best_score`일 때만 갱신하므로 **점수까지 같은 후보는 가장 작은 행 우선 인덱스**가 남는다.
- `scripts/posttraining_frontier.py:53–55,69–78`: 단일 후보와 모든 후보가 crop 내 도달 불가능한 경우도 최저 유효 인덱스로 결정된다.
- 이 모듈의 import는 deque와 NumPy뿐이며 `np.random`, 시간, env 접근이나 재시도 탐색이 없다(`scripts/posttraining_frontier.py:22–79`).

BFS 거리가 같은 두 후보라도 인접 UNKNOWN 수가 다르면 높은 점수의 후보를 선택한다. **거리 동점과 최종 점수 동점을 구분해야 한다.** 어느 경우든 고정 입력에서 결정적이다.

추가 fixture에서 33×33 완전 자유공간의 중심 (16,16)으로부터 거리 2인 네 후보 `[478,542,546,610]`을 제공했다. gain이 모두 0일 때 NumPy 전역 시드 0–99 전부에서 478을 선택하고 RNG 상태도 바뀌지 않았다. 같은 거리의 좌우 후보에 오른쪽만 UNKNOWN 이웃을 하나 주면 546을 일관되게 선택했다. 이는 '매 실행마다 무작위로 유리한 경로를 뽑는다'는 가설과 맞지 않는다.

전체 환경의 모든 플랫폼 간 비트 단위 결정성을 새로 입증한 것은 아니다. 이 항목은 요청된 **baseline 선택과 BFS 동점 처리**의 결정성 판정이다.

## 6. 항목 3: 이동·통신·고장 능력 동등성 — PASS

- `scripts/task154_posttraining.py:188–213`: 검증된 하나의 cfg를 사용하고 checkpoint config 전체가 cfg와 같아야 한다.
- `scripts/task154_posttraining.py:65–67,241–244`: 양쪽 모두 `train.make_env(cfg, evaluation=True, episode_log=...)`로 환경을 생성하고 같은 seed로 reset한다. 환경 생성 함수에는 비교 정책명을 전달하지 않는다.
- `train.py:354–386,451–488`: 보상·고장·통신·관측·이동·relay 설정이 모두 cfg에서 온다. 비교의 `policy='trained'|'local_frontier'`에 따른 주입은 없다.
- `scripts/task154_posttraining.py:242,255–266`: 모델 생성 여부와 행동 선택 함수만 다르며, 선택 후 유효성 검사, crop 좌표 해석, env.step 호출은 같다. `goals`의 전역 변환은 기록용이고, 실제 step에는 양쪽 모두 같은 crop (x,y)를 넘긴다. 좌표 decode도 공통이다(`env.py:1776–1814`).
- `sim2d/component_maps.py:599–617`: 양쪽 목표는 같은 보유 belief에서 같은 A* planner로 실행된다. baseline 안의 BFS는 목표 **순위 계산**용이며 별도의 이동 실행기가 아니다.
- `env.py:996–1052`: 같은 grid micro-step, 이동 허용 판단, 충돌 거절 처리와 센싱이 적용된다.

저장된 전체 config의 equality 및 reset 객체 equality를 별도로 검사했다. 공통 설정은 로봇 16개, grid execution, fault none, relay none, transport, LOS 요구 없음, 통신 20 m, 센싱 6 m, 이동 2 m/decision, packet loss 0, transport seed 7이다. transport 구현의 clock/RNG도 환경 내부의 공통 로직이다(`sim2d/component_maps.py:187–191,264–266`, `sim2d/comm.py:391,529`). 정책 계산의 벽시계 시간이 별도 simulator tick으로 부과되는 분기는 없다.

이 결과는 **고장을 꺼 둔 이번 조건에서 baseline 전용 고장 면제나 이동 특혜가 없다는 뜻**이다. 실제 고장이 발생하는 별도 실험에서의 내고장 성능까지 검증한 것은 아니다. cfg에 local planner `orca`, safety `cbf` 문자열이 있더라도 이번 실행은 component/grid backend이며 물리 시뮬레이터의 ORCA/CBF 성능을 비교한 것이 아니다(`train.py:457,474–475`, `sim2d/component_maps.py:129–134`).

## 7. 항목 4: 조기 종료·보상 공정성 — PASS

### 공통 종료 규칙

- `env.py:786–787`: env.step 한 번을 decision 하나로 센다.
- `env.py:882–885`: source evaluation free-cell coverage가 `target_coverage` 이상이면 terminated, 최대 decision 도달 또는 활동 로봇 소실이면 truncated다.
- `sim2d/component_maps.py:367–386`: subclass는 super().step의 보상·종료 플래그를 그대로 반환하고 통계만 추가한다.
- `sim2d/external_maps.py:251–265`: 외부 지도 wrapper도 종료 플래그를 변경하지 않는다.
- `scripts/task154_posttraining.py:207–209,254–280`: 같은 max_steps 루프와 같은 break 조건을 사용한다. 외부 limit에만 걸리면 양쪽 모두 truncated로 기록한다. 이번에는 둘 다 env 한도와 같은 1200이라 별도 조기 절단이 없다.

따라서 baseline의 47/50/56 decisions 종료는 공통 95% 목표 달성이고, 학습 정책 logistics의 1200 decisions는 같은 한도에서의 실패다. 고장 preset none이므로 이 사례의 종료 차이를 정책별 고장 특혜로 설명할 근거도 없다.

coverage는 살아 있는 로봇들의 알려진 지도 union을 이용한 observer 목적값이다. 가장 큰 통신 component나 개별 로봇이 95%를 알고 있어야 성공하는 규칙은 아니다(`sim2d/component_maps.py:346–357,636–648`, `env.py:882–883`). 두 정책에 공통인 이 범위는 유지해야 한다. baseline 성공 시 largest-component coverage는 약 80.57–86.26%여서, 이 결과를 각 component의 95% 공통 지식 확보로 해석하면 안 된다(F `map_episodes.jsonl:2,4,6`).

### 공통 reward 계산과 긴 실행의 비용

- `env.py:92–105,149–151`, `sim2d/presets.py:18–21,53–57`: legacy 보상의 기본 step penalty는 -0.03, no-progress -0.25, collision -0.35, revisit -0.015, travel -0.01, success bonus +35다. 이번 cfg의 override는 `frontier_utility_coef=0`이며 양쪽에 같다.
- `env.py:808–836`: 같은 step/invalid/no-progress/path-length/frontier 항을 적용한다.
- `env.py:856–896`: 같은 proximity/revisit/no-move/team-discovery/success/failure 처리를 적용한다.
- `env.py:1030–1033,1288–1315`: 같은 collision 누적과 페널티를 적용한다.
- `scripts/task154_posttraining.py:252,266–280`: 각 decision의 reward를 로봇별 누적한 뒤 로봇 평균을 결과로 기록한다. steps로 나누거나 gamma를 곱하지 않는 **비할인 누적 보상**이다. 두 정책에 별도 reward scale이 없다.

**오래 머무르면 비용이 더 쌓이는 구조는 있다. 두 정책 모두 같은 규칙을 적용받는다.** 이는 빠른 탐색을 보상하는 공통 목적함수이지 trained_greedy에만 가해지는 구조적 비대칭이 아니다. baseline도 1200 decisions 동안 실패하도록 행동하면 같은 step/collision/no-progress 비용을 계속 낸다.

평균 길이 차이는 511.333333 decisions이므로 기본 step penalty만으로 학습 정책의 로봇 평균 보상은 baseline보다 약 15.34 더 낮아진다. 전체 보상 격차는 587.161410이다. 따라서 '길어서 기본 스텝 페널티만 더 받은 결과'만으로 격차 전체를 설명할 수 없다. 충돌·정체·재방문·이동·발견과 성공 여부도 보상에 함께 작용한다. 저장된 결과에는 항별 전체 보상 분해가 없어 나머지 격차의 정확한 귀속은 재구성하지 않았다.

collisions는 이 grid 환경에서 **micro-step별 거절된 이동 제안 수의 팀 누적값**이다(`env.py:1023–1031`). 실제 물리 접촉 수나 고유 충돌 사건 수로 해석하면 안 된다. 누적 횟수와 episode 길이는 서로 관련되지만 양쪽 산식은 같다.

## 8. 검증 명령과 재현 fixture

검증 스크립트와 임시 evidence는 저장소 밖 `C:/AIMLAB/.tmp/task162_local_frontier_audit_20261106/`에만 작성했다. 이 경로는 임시 보관이며 리포트의 표와 판정이 정본이다.

| 검사 | 실행 명령 또는 방법 | exit | 결과 |
| --- | --- | ---: | --- |
| 대상 식별·사전 상태 | `git rev-parse HEAD`, `git status --short`를 실제 대상 저장소에서 실행 | 0 | 위 HEAD, 기존 notebook 변경 2개 |
| 기존 순수 정책 단위검사 | `$env:PYTHONDONTWRITEBYTECODE='1'; & '.\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe' -B -m pytest tests/test_posttraining_frontier.py -q -p no:cacheprovider` | 0 | **12 passed in 0.70s** |
| 추가 fixture·산출물 해시·재집계 | `& 'C:\AIMLAB\projects\MA-SLAM-Goal-Selection\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe' -B 'C:\AIMLAB\.tmp\task162_local_frontier_audit_20261106\audit_local_frontier.py'` | 0 | 추가 fixture **7/7 PASS**, source 58개 일치, identity 9개 공통 필드 일치, reset 객체 동일 |
| 읽기 전용 보존 검사 | 위 Python 명령 끝에 `--verify-unchanged` 추가 | 0 | 보호 파일 93개, 변경 0개 |

추가 fixture는 다음 일곱 가지를 직접 assert했다. 환경 import나 모델 로딩은 하지 않았다.

1. 16×5×33×33 관측과 16×1089 마스크, action_mask 외 info 키 접근 금지 객체, 입력 비변경.
2. 동일 gain/거리 후보 네 개에 대해 NumPy 시드 100개에서 행 우선 tie-break와 RNG 상태 불변.
3. finite인 채널 2/3/4를 바꾸어도 순위 불변.
4. 다른 로봇의 관측 행을 바꾸어도 자기 로봇의 행동 불변.
5. center가 자유공간이 아니어도 center-only mask의 인덱스 544 존중.
6. 도달 불가능한 두 유효 후보에서 최저 인덱스 0 fallback.
7. 거리는 같지만 UNKNOWN 이웃 수가 다른 후보에서 높은 gain을 결정적으로 선택.

기존 테스트의 detour fixture도 BFS 경로 거리가 유클리드 거리로 대체되지 않았음을 검사한다(`tests/test_posttraining_frontier.py:95–104`). 검증 스크립트 SHA-256은 `664aaad19ad1d9fa5395512b9154fc45a6aa61b6082255e06fcacac7ae4a551b`이다.

탐색 중 시작 Orca 작업 트리의 상대 프로젝트 경로가 없었고, 저장소 지침의 예전 이름 `002_DECISIONS.md`, `005_TASK_LOG.md`도 없어 read 명령 일부가 실패했다. 실제 파일 `decision/DECISIONS.md`, `template/TASK_LOG.md`를 찾아 읽었다. 두 source excerpt 출력 helper에서 파일 끝을 넘긴 인덱스 오류도 있었으며 해당 코드는 수정하지 않고 필요한 줄을 별도 확인했다. 이 오류들은 환경 실행이나 검증 assert 실패가 아니며, 위 본 검증 명령은 모두 exit 0이다. 최종 문서 검사에서는 PowerShell stdin의 한글 문자열 전달 인코딩 때문에 마지막 줄 비교가 한 번 실패했으며, Unicode escape로 같은 비교를 다시 실행해 문서 내용이 올바름을 확인했다.

## 9. 해시와 보존 근거

producer의 `external_run.json.sources`에 기록된 프로젝트 소스 **58개 전부**가 현재 파일과 일치했다. 평가 두 건의 helper hash도 현재 helper와 같고, baseline의 source hash도 현재 구현과 같다. 양쪽 평가의 checkpoint 사본과 producer 원본을 실제로 해시해 모두 기록값과 같음을 확인했다.

| 파일 또는 식별자 | SHA-256 |
| --- | --- |
| best checkpoint, producer 및 두 평가 사본 | `0940798f53046fd3c95373cc63eac709d80e049f4bdfd59f9735ed5d1cbc0655` |
| producer training_config.json | `81c1e8c86c514b54b54ed142d92f5de0e3d008c310d1d1fc618e2eafc08a058a` |
| producer map_manifest.json | `a1b2b35eb5d5532c0ad11eb4ba76945732c331b5b2e226e678d4e18e59e7fade` |
| scripts/task154_posttraining.py | `22915375b92b3047db790f1ac55c6e5029eee06f9fb900be4a9137a7eea8f466` |
| scripts/posttraining_frontier.py | `1e0b101e824da448037969812b3c4da849749ccc9d119b607243d0f1f99e179b` |
| env.py | `94b25431079d0a988f7a41aae610b3c659d7dfd68d117fcd1e215016c706eab3` |
| sim2d/component_maps.py | `373c2ef86ef5d3acb7bc8dfe7f3d09d5225b9aa83c9e33eca0c8b44ab31557df` |
| sim2d/external_maps.py | `c143331f28c38f5c9a2153768f2b24004b1f7745b856c4fef70719ea931f01aa` |
| sim2d/kernels.py | `38c6742980ed2a3356eb1e9b569a2d769c361e15ad2ac22f48ce6754e981dbb2` |
| T identity.json | `51da185ddd002ff9a6e36233652d6003fbfd0d5d0c93ab067f519f181a5e40b0` |
| F identity.json | `b79f187bbe1b449e2d803228ec2c2467cef09656d36f6e454dc24afd2e1a13ef` |
| T results.jsonl | `7cacc3981209bbe1630d1662090132bfd2554dcf5a1c4a04e7c93dfdb029cdc5` |
| F results.jsonl | `7b344ae1ffa1c4663ce05fbe4dcc29c7ddeb6ded38b5a8e781a3855279ceabbf` |

보존 검사는 위 소스와 helper, 기존 두 노트북, 해당 producer 전체 파일, 평가 두 폴더 전체 파일을 포함한 93개 파일을 전후 해시 비교했다. 다른 에이전트의 기존 변경은 되돌리지 않았다. 신규 프로젝트 산출물은 이 리포트 하나다.

## 10. 해석 한계와 최종 결과

이 감사는 **해당 checkpoint의 greedy 정책이 이 세 validation seed에서 baseline보다 낮은 성과를 냈으며, 지정된 네 경로에서 baseline에 유리한 평가 조건 차이는 없었다**는 결론을 지지한다. 특히 logistics의 미완료, 더 긴 실행, 높은 거절 이동 누적은 저장된 결과로 확인된다.

학습 정책 부진이 학습 부족, 목적함수, 표현력, greedy readout, 구체적인 정체 행동 중 어디에서 발생했는지는 이번 범위로 확정할 수 없다. 해당 benchmark에는 decision별 행동/관측 trace가 없어 동작 패턴의 직접 재생도 하지 않았다. 이미 학습에 쓰인 validation과 단일 학습 seed 7의 3개 지도 결과로 test/OOD 일반화나 모든 학습 정책의 결함을 주장할 수 없다. 초기 관측 바이트가 별도 저장된 것은 아니므로 과거 두 실행의 관측 텐서 자체를 bitwise 비교한 결과도 아니다. 같은 소스 해시·cfg·지도·spawn seed와 공통 생성 경로를 확인한 코드 수준 판정이다.

최종 판정은 요청된 네 항목 모두 PASS이며, 정책 부진의 세부 원인 진단은 별도 과제로 남는다.

이 비교는 공정하다
