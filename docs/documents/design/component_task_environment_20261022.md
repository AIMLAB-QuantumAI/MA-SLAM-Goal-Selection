---
title: 문헌에 근거한 성분별 통신 및 작업 배정 환경
date: 2026-10-22
tags:
  - ma-slam
  - communication
  - task-allocation
---

# 성분별 통신과 작업 배정의 외부 맵 연결

## 구현 전 수용 기준

이번 변경은 기존 ComponentMapEnv와 TaskSyncEnv의 외부 맵·설정·factory 연결이다. 새 학습 알고리즘이나 네트워크 계층을 도입하지 않는다. 학습과 전체 episode rollout은 실행하지 않는다.

1. source evaluation_mask를 alive union, 각 component, largest/best coverage에 일관되게 적용한다. component 밖 belief·완료 상태를 공유하지 않는다.
2. 임의 H×W에서 도달 가능한 평가 free 셀에 작업을 배치한다. 시작 셀을 제외하고 중복·불충분 후보를 검사하며 별도 task seed를 기록한다. 타일 경로의 기존 기본값은 유지한다.
3. shared, component, task_assignment 변형을 명시적으로 선택한다. component는 목표를 바꾸지 않는 IPPO 경로다. 고정 배정 규칙이 정책 목표를 대체하는 task_assignment는 평가용이며 PPO 학습을 거부한다.
4. 통신 반경을 cell 또는 검증된 map resolution에 따른 meter로 설정한다. 미확정/추정 해상도는 자동 승인하지 않는다. oracle synchronization과 goal oracle은 기본으로 차단한다.
5. 기존 노트북과 기존 준비 결과를 보존하면서 새 기본 차단 노트북을 작성한다. 준비 identity에 변형·임무 목표·통신 단위·task 설정을 포함한다.
6. CPU 단위 검사와 기본 셀 검사만 수행한다. train/optimizer/CUDA/실제 환경 step 호출을 금지한 상태로 노트북을 검증한다.

## 문헌 근거와 구현 경계

로컬 원문을 먼저 확인하고 arXiv의 서지와 대조했다. 아래 쪽수는 로컬 PDF 기준이다. 문헌의 알고리즘을 재현했다고 주장하지 않는다. 수치 설정은 이 프로젝트의 pilot 설계이며 논문에서 그대로 가져온 최적값이 아니다.

| 문헌 | 직접 확인한 원문 | 채택할 환경 설정 | 구현하지 않는 범위 |
|---|---|---|---|
| [IR2](https://arxiv.org/abs/2409.04730), Tan 외, 최초 2024·확인 v3 2025 | PDF 3–4쪽: 각 로봇 belief 기반 Dec-POMDP, 거리/경로손실 통신, 상대 상태는 접촉 시 갱신 | component-local belief·KNN 관측과 거리 제한 공유 | attention graph 정책·curriculum·LDPL 채널 모델 |
| [PRoID](https://arxiv.org/abs/2604.10433), Kim 외, 2026 | PDF 3쪽: 거리 이진 통신, 접촉 시 map union, 기지국에 전달된 정보와 로봇 보유 정보 구분 | 접촉 시 map union을 이상적 기준선으로 사용하고 alive union/largest/best를 구별 | base-station delivery·map predictor·PRoID relay criterion·Weibull 장애 |
| [C2-Explorer](https://arxiv.org/abs/2603.07699), Yan 외, 2026 | PDF 2·4·6쪽: 통신 집단의 lowest-ID temporary host, 연결성 task unit, CVRP, versioned commit/cancel | 같은 component의 알려진 작업만 배정하고 집단별 계산 주체와 중복을 계측 | CVRP·연결성 frontier task unit·lossy handshake·commit/finalize |
| [ACHORD](https://arxiv.org/abs/2206.02245), Saboia 외, 2022 | PDF 3–4쪽: 제한 bandwidth·재접속 queue·ACK·rate limiting | 즉시·무비용 component union이 이상적 통신임을 명시 | packet queue·byte/latency·ACK·ARQ·radio 물리 |

원문 경로는 프로젝트 `archive/papers/`의 각 제목 PDF다. 비교할 때 PRoID의 기지국 수신 coverage를 현재 alive-union coverage와 같은 지표로 취급하지 않는다. IR2의 거리손실이나 ACHORD의 실측 무선 성능을 binary range/LOS가 제공한다고 주장하지 않는다.

## 구현한 설정

진입점은 [[projects/MA-SLAM-Goal-Selection/notebooks/07_component_task_environments.ipynb|07_component_task_environments]]다. 기본 CASE는 component_range이고 준비·snapshot·학습 스위치는 모두 False다.

| CASE | 정보 공유 | 작업 | 실행 용도 |
|---|---|---|---|
| shared_ideal | 기존 전역 공유 | 없음 | 기존 IPPO 대조군 |
| component_ideal | live robot 전체가 한 성분 | 없음 | component 구현의 이상적 통신 대조군 |
| component_range | 거리 제한 graph의 성분별 공유 | 없음 | component IPPO 준비 |
| component_los | 거리와 binary LOS 제한 | 없음 | 통신 모델 민감도 대조군 |
| task_unassigned | component_range와 동일 | 동일 seed로 배치하고 완료만 계측 | frozen policy 평가 대조군 |
| task_assignment | component_range와 동일 | 성분 내 알려진 open task를 greedy 거리·path repair로 배정 | frozen policy + 규칙 배정 평가 |

task 두 조건은 task seed·지도·시작 위치·communication을 맞추고 assignment_enabled만 바꾼다. task가 없는 component case와 작업 완료율을 직접 비교하는 설계는 사용하지 않는다. 실제 paired 성능 결과는 아직 없다.

반경 2m, 작업 20개, task seed 23은 이 노트북의 pilot 설정이다. 논문에서 확인한 최적값이나 산업 실측값이 아니다. 거리는 기존 코드의 inclusive `distance <= range`이고 PRoID 식의 strict `<`와 경계가 다르다. meter 지정 시 source resolution으로 환산하며, cell 설정은 comm_range_m=None과 comm_json의 comm_range를 사용한다. allow_inferred_map_resolution=False가 기본이고 해상도 자체가 없으면 meter를 사용할 수 없다.

통신 반경만 meter에서 변환한다. 라이다 5셀·결정당 최대 이동 5셀 등 기존 센싱/운동의 cell 단위는 유지한다. 해상도가 다른 지도에서 동일한 물리 조건이라고 주장할 수 없다. grid는 점 로봇이고 spawn clearance는 시작점 검사만 한다.

## 상태와 정책의 정보 경계

belief·known_failed·완료 지식은 현재 graph의 같은 성분 안에서만 합친다. reconnect 시 합치고 단절 후 새 정보는 넘어가지 않는다. radio graph의 multi-hop 연결은 시간 지연 없는 union이며 실제 routing protocol이 아니다.

외부 맵에서는 union, 각 성분, largest, best 모두 source evaluation_mask를 사용한다. coverage는 SHUTDOWN이 아닌 로봇의 belief union이다. largest는 로봇 수가 가장 많은 성분이며 ACTUATOR_FAILED도 live node에 포함한다. 동률이면 가장 큰 coverage를 보고한다. 이 observer 집계는 정책 입력이 아니다. SHUTDOWN은 공유에서 제외되고 미전달 정보가 union에서 사라질 수 있다. ACTUATOR_FAILED는 기존대로 센싱·통신·저장을 유지한다. 따라서 두 장애 상태 차이를 radio-only 효과로 해석하지 않는다.

ComponentMapEnv의 정책 관측·action mask·KNN·planning은 자신의 성분 belief를 쓴다. 기존 frontier_utility_coef는 global union gain을 참조하므로 component 준비·학습은 이 값을 명시적으로 0으로 요구한다. notebook의 shared 대조군도 동일하게 0을 사용한다. shared team reward는 학습용 공동 보상으로 남기며, 이를 완전한 local reward라고 부르지 않는다.

## 작업 정의와 학습 계약

외부 맵의 total_tasks는 선택한 도달 성분의 evaluation target free 셀에서 중복 없이 뽑는다. 로봇 시작점은 제외한다. task_seed와 episode seed를 별도 RNG stream으로 결합하므로 task 배치가 spawn/fault RNG를 소비하지 않는다. 타일 tasks_per_tile 경로는 그대로 두고 외부 맵과 혼용하면 거부한다.

작업은 점 위치의 inspection/service proxy다. C2-Explorer의 unknown-region task unit이나 CVRP가 아니다. 각 성분에서 알려진 미완료 작업만 배정하며 성분 안에서는 한 작업당 한 로봇만 배정한다. 다른 성분이 완료한 사실을 아직 못 받은 로봇은 여전히 그 작업에 배정될 수 있다. assignment_host_ids는 최소-ID의 논리적 계산 주체를 기록하며 실제 host 선출 메시지나 합의 protocol을 구현한 것은 아니다.

일차 종료 조건은 기존 coverage threshold와 horizon이다. task_completion_fraction, tasks_done, wasted_assignments/decisions, cross_component_same_task는 보조 지표다. task 전부 완료만을 종료 조건으로 바꾸지 않았다. task mode의 reward는 기존 진단값이며 목표가 교체된 조건 간 주 성능 비교에 사용하지 않는다.

고정 배정은 정책이 선택한 goal을 바꿀 수 있으므로 task_assignment 변형 전체를 evaluation-only로 둔다. task_unassigned도 동일한 평가 계약으로 묶는다. launcher는 학습 lock을 만들기 전에 이 변형을 거부하고, train 함수도 optimizer·출력 생성 전에 거부한다. component는 목표를 덮어쓰지 않으므로 기존 IPPO를 재사용한다. 작업 완료를 직접 학습하려면 action·task observation·reward·termination을 별도 버전으로 설계해야 한다.

sync_period=0, sync_split=False, allow_oracle_baseline=False가 기본이다. 비지역 동기화는 명시적 oracle flag 없이는 거부한다. coordination의 goal oracle·goal-yield·passage-priority는 이 factory에서 켜지지 않으며 legacy_motion으로 배정 요인만 분리한다.

## 파일과 사용 순서

1. 노트북에서 CASE, MAP_ROOT, TRAIN_PATHS/VALIDATION_PATHS, meter 반경 또는 cell 통신 설정, total_tasks/task_seed를 정한다. 기본 map 분할은 train 180·validation 39이며 카탈로그 test는 유입을 거부한다.
2. 설정 검사와 source map 정적 예시를 확인한다. 이때 환경 reset/step은 실행하지 않는다.
3. PREPARE_RUN=True를 지정하면 새 UUID 폴더에 config·source/map/package identity를 저장한다. source가 바뀌면 이전 준비 폴더를 재사용하지 않고 다시 준비한다.
4. 다른 학습 종료 후에만 선택적으로 RUN_SNAPSHOT=True로 한 번 reset해 초기 관측을 확인할 수 있다. component 학습은 별도의 RUN_TRAINING과 확인 문자열이 모두 필요하다. 이번 작업에서는 어느 것도 켜지 않았다.

구현 파일은 sim2d/research_environments.py, component_maps.py, tasks.py, external_maps.py, external_training.py와 train.py다. map_source가 없는 역사 경로의 coverage 계산도 원래의 free count를 유지하도록 분리했다. task 설정과 environment variant, meter 범위는 준비 identity에 기록하고 episode 종료 로그에는 component/task 지표를 추가했다.

## 검증과 남은 범위

CPU 단위·기존 설정 회귀 검사 103개와 별도 통신 graph/기존 task 배치 검사 10개가 통과했다. 전체 trajectory·optimizer 검사는 실행하지 않았다. 새 노트북의 6개 CASE를 실제 219개 입력에 대해 확인하되, train/optimizer/CUDA/reset/step/subprocess/prepare를 모두 예외로 막은 상태로 기본 전체 셀을 검증했다. 이 검사는 학습 성능이나 episode 평가 결과가 아니다.

기존 노트북 01·06은 hash로 보존했고 원본 prepared map 336개도 카탈로그 hash와 일치했다. 종전 TASK-098의 source hash와 불일치하는 것은 후속 구현에 따른 새 source version이며, 당시 historical 문서·manifest를 덮어쓰지 않았다.

packet loss·byte·ACK·latency·기지국 delivery·CVRP/commit·작업 완료 우선 학습·meter 단위 운동·실제 RF/산업 물리 검증은 아직 없다. 작업 좌표의 semantic 산업 배치와 footprint 경로 검증도 후속이다. 새로운 성능·일반화·통신 이득을 주장하지 않는다.
