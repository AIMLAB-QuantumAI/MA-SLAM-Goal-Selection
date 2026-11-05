---
title: 4–128대 대규모 맵과 노트북 재설계
date: 2026-10-23
tags:
  - ma-slam
  - scaling
  - notebook-design
---

# 대규모 맵 및 실험 노트북 재설계

## 구현 전 범위와 수용 기준

01–05는 현재 설정·저장 출력의 참고 자료로 읽고 수정하지 않는다. 06은 대규모 맵·다중 팀 크기·학습 준비, 07은 성분 통신·작업·장애·짝 비교 준비로 다시 구성한다. 실제 학습·평가 episode는 실행하지 않는다.

1. 팀 크기는 4/8/16/32/64/128을 모두 포함한다. 동일 대형 맵에서 팀 수만 바꾸는 fixed_world와 팀별 면적을 바꾸는 density_matched를 분리한다.
2. 작은 주거 맵·타일 반복을 기본에서 제외한다. 새 학습 자료는 전역 비균일 분할과 다양한 구획·문·장애물의 합성 산업형 맵이라고 명시한다. 기존 Arena 대형 건물은 원본을 보존한 보수적 coarse-grid OOD 파생본으로 격리한다. real/시뮬레이션/합성을 혼용하지 않는다.
3. 물리 범위·해상도·면적/로봇·연결성·구조 수·초기 배치를 검증한다. native source를 단순 확대하거나 타일로 복제하지 않는다. coarse 변환의 통과 공간 손실과 연결성도 기록한다.
4. train/validation/test와 원본 building group·seed·해시를 분리한다. 모든 map 경로는 설정으로 교체한다.
5. 01의 실행 보호·캠페인, 02의 실제 로그 분석, 03의 3D 경계, 04의 공통 조건/짝 비교, 05의 성분·작업·oracle 구분을 세부 subsection과 독립 코드 셀로 나눈다.
6. training budget은 agent decisions와 team decisions를 구별한다. rollout 메모리와 환경 상태/계획기 메모리 추정을 함께 보이며 실제 FPS나 성능으로 보고하지 않는다.
7. 준비·snapshot·학습·평가는 기본 OFF다. source 입력 검사·정적 plot·CPU unit/mock 검사만 실행한다. 기존 사용자 노트북·checkpoint·raw map·실험 결과는 보존한다.

## 구현 결과와 사용 진입점

[[projects/MA-SLAM-Goal-Selection/notebooks/06_train_external_maps.ipynb|06 외부 맵 학습 준비]]와 [[projects/MA-SLAM-Goal-Selection/notebooks/07_component_task_environments.ipynb|07 성분·작업 비교 준비]]를 다시 작성했다. 06은 89개 셀, 12개 섹션, 41개 세부 절이며 07은 103개 셀, 15개 섹션, 51개 세부 절이다. 01–05는 읽기 전용 기준으로 사용했고 시작 시점의 SHA-256과 일치한다.

새 맵은 `assets/map/scale_suite_v1_20261023/`에서 관리한다. `prepared/`의 NPZ 99개, catalog, geometry inventory, source snapshot, 그림, 파일별 SHA-256 대장을 제공한다. 기존 `assets/map/catalog_20261022.json`의 336개 map 파일은 해시가 유지된다. 이번 작업은 자료·설정·노트북 준비이며 학습 성능이나 일반화의 검증 결과가 아니다.

## 맵 크기와 구조

모든 새 기본 맵의 raster 해상도는 0.4m/cell이다. 합성 맵의 물리 단위는 생성 시 정의한 단위이며 실측 결과가 아니다. 다음 값은 NPZ/catalog에서 산출한 기하 정보다. 구획·자유 면적 범위는 각 N의 합성 16개 전체 기준이다.

| 에이전트 | 물리 크기 W×H | raster H×W | 자유 면적 최소 m² | 최소 m²/agent | 구획 수 범위 | 문 수 범위 |
| :-- | :-- | :-- | --: | --: | :-- | :-- |
| 4 | 48×40m | 100×120 | 1,541.28 | 385.32 | 5–28 | 8–47 |
| 8 | 64×48m | 120×160 | 2,485.12 | 310.64 | 5–45 | 8–80 |
| 16 | 96×64m | 160×240 | 4,963.68 | 310.23 | 14–83 | 26–149 |
| 32 | 128×96m | 240×320 | 10,122.88 | 316.34 | 29–166 | 56–308 |
| 64 | 192×128m | 320×480 | 20,331.36 | 317.68 | 60–342 | 118–629 |
| 128 | 256×192m | 480×640 | 40,671.04 | 317.74 | 123–706 | 244–1,289 |

### 구조 다양성과 제한

office, factory, logistics는 전역 비균일 BSP 분할·다양한 문 위치·크기가 다른 장애물에서 생성한다. office에는 작은 desk형 장애물, factory에는 여러 크기의 machine형 장애물, logistics에는 방향이 다른 rack형 장애물을 둔다. 작은 타일을 반복하거나 기존 이미지를 확대하지 않는다. 모든 합성 맵의 자유 공간은 4-neighbour 연결 성분 하나임을 검사한다. 연결이 끊기면 벽을 임의로 뚫어 복구하지 않고 생성을 거부한다.

이는 산업형 기하를 가진 합성 실험 자료다. 실제 공장 layout 규정·차량 회전 반경·산업 작업 동선·사람 움직임을 재현했다는 주장은 하지 않는다. campus는 같은 생성 계열의 넓은 구획 스타일 holdout이며 완전히 독립된 생성기 OOD가 아니다. 현재 9개 train 건물/규모는 pilot library이므로, 논문 본 실험에서는 더 많은 building seed와 별도 외부 site를 확보해야 한다.

### 데이터 분할

각 규모에는 office/factory/logistics의 train 9개(각 family seed 11000–11002), validation 3개(seed 21000), test-ID 3개(seed 31000), campus family holdout 1개(seed 41000)가 있다. 합성 총 96개는 train 54, validation 18, test-ID 18, family holdout 6개다. 같은 family/building seed의 다른 규모는 동일 split으로 묶는다. D4 회전·반사 geometry hash, 파일 hash, building group의 train/validation 겹침을 검사한다.

### 외부 simulator 건물

기존 [Arena simulation setup](https://github.com/Arena-Rosnav/arena-simulation-setup)의 NUS com1/com2/com3 raster에서 3개 평가 파생본을 준비했다. 원본 해상도 0.1m를 factor 4로 보수적으로 묶어 0.4m로 변환했다. source hash·source shape·padding·원점·분모를 catalog에 남겼다. 한 source cell이라도 occupied/unknown이면 coarse cell을 막는다. 통로가 사라질 수 있으므로 원본과 같은 난도라고 해석하지 않는다.

| 건물 | coarse H×W | 원본 자유 면적 m² | coarse 자유 면적 m² | 시작 성분의 평가 대상 도달 비율 |
| :-- | :-- | --: | --: | --: |
| NUS com1 | 375×375 | 2,913.96 | 2,549.60 | 0.9947 |
| NUS com2 | 625×625 | 15,817.36 | 14,733.12 | 0.9996 |
| NUS com3 | 500×500 | 8,691.84 | 7,712.96 | 0.9882 |

원본 simulator 건물이라는 출처와 coarse 파생본이라는 지위를 유지한다. 실측 공장·실제 RF·현장 성능 증거가 아니다. 기존 [Moving AI MAPF](https://movingai.com/benchmarks/mapf/index.html) 및 [MapEx](https://github.com/castacks/MapEx) 자료는 기존 library에 보존하며, MAPF와 미지 탐사의 목표·단위 차이를 섞지 않는다.

## 두 개의 규모 실험 트랙

### fixed_world

모든 N이 동일한 256×192m 프로필의 train/validation building ID를 사용한다. 같은 맵·시작 seed 계열·정책 계약에서 팀 수를 바꾸는 축이다. 작은 N은 면적/agent 부담이 커지며 1200 decision 상한이 충분하지 않을 수 있다. 미완료를 제외하고 성공 episode만 평균하지 않는다.

### density_matched

N별 위 표의 물리 크기를 사용한다. 8–128대는 최소 자유 면적/agent가 약 310–318m²지만 4대는 약 385m²다. 이름은 근사적인 면적 조정 트랙을 뜻하며 정확한 밀도 일치가 아니다. world geometry도 바뀌므로 N만의 인과 효과라고 해석하지 않는다. 두 트랙 결과는 별도 그림·표로 보고한다.

### 경로와 맵 교체

노트북 3.1의 `MAP_ROOT` 또는 환경변수 `MA_SLAM_LARGE_MAP_ROOT`를 바꾸면 library 위치를 교체할 수 있다. C:/D: 드라이브를 코드에 고정하지 않는다. 상대 `prepared_file`로 현재 root를 해석하므로 catalog의 provenance 절대 경로와 무관하게 bundle을 이동할 수 있다.

기존 NPZ는 `MAP_OPTIONS`의 `train_ids`/`validation_ids`를 선택하거나 이를 `None`으로 두고 `train_paths`/`validation_paths`를 지정한다. standalone NPZ는 `gt_map`(-1/0 integer H×W), `unknown_mask`(bool), `evaluation_mask`(bool)와 group·해상도·출처 metadata가 필요하다. PNG/PGM/YAML을 곧바로 policy input으로 넘기지 않는다. train/validation을 뒤섞거나 held-out map을 validation으로 위장해 준비하는 것은 거부한다.

## 센싱·운동·통신·작업 계약

### 거리와 정책 입력

센싱 반경 6m, 결정당 이동 상한 2m, 유한 range 조건의 통신 반경 20m를 pilot 기본값으로 둔다. 통신 민감도 계획은 10/20/40m다. 문헌에서 이 수치를 최적값으로 확인했다는 뜻은 아니다. 기존 문헌 대응은 [[projects/MA-SLAM-Goal-Selection/docs/documents/design/component_task_environment_20261022|통신·작업 근거와 구현 경계]]를 따른다.

현재 0.4m 맵에서 센싱은 15cell, 이동 상한은 5cell, 통신은 50cell이다. 다른 해상도에서는 센싱 ceil·이동 floor·통신 실수 cell로 환산한다. 요청 거리와 실현 거리를 함께 기록한다. 해상도가 불명확하거나 추정치라면 별도 허용 없이 metre 설정을 적용하지 않는다. 해상도를 바꿀 때 `2*lidar_radius+1 <= local_window`도 확인한다.

정책 관측은 N×5×33×33, action mask는 N×1089, KNN은 8이다. N 전이는 입력 계약을 유지할 때만 허용한다. evaluation mask·GT·전체 task 좌표는 observer 자료이며 추가 policy channel로 넣지 않는다. 환경은 grid 점 로봇·ideal SLAM이며 초 단위 동역학과 유한 반경 경로 통과를 보장하지 않는다.

### 비교 조건

| CASE | 상태·통신 | 용도 |
| :-- | :-- | :-- |
| shared_ideal | 기존 shared map, ideal 연결 | IPPO 준비 |
| component_ideal | 성분별 belief, ideal 연결 | IPPO 준비 |
| component_range | 성분별 belief, 20m 거리 graph | IPPO 준비 |
| component_los | 성분별 belief, 20m+LOS | IPPO 준비 |
| task_unassigned | 같은 task·관측·radio, goal override OFF | frozen policy 평가 |
| task_assignment | 성분 내부 greedy 거리·path repair 배정 ON | frozen policy 평가 |

즉시 lossless multi-hop 성분 union이다. packet·byte·ACK·지연·대역폭·기지국 delivery가 구현된 것은 아니다. `sync_period=0`, `sync_split=False`, oracle 허용 OFF다. ACTUATOR_FAILED는 센싱·저장·radio를 유지하므로 SHUTDOWN과 비교해 radio-only 효과를 식별할 수 없다.

### 작업량과 종료

task 수는 4N으로 16/32/64/128/256/512개다. 작업 seed를 별도 stream으로 고정하고 시작 위치를 제외한 도달 가능한 평가 free cell에서 생성한다. 고정 배정은 성분 내부 알려진 미완료 작업에만 적용하며, 다른 성분의 미전달 완료 상태를 알지 못한다. 이는 semantic 산업 job·CVRP·CBBA 재현이 아니다.

기존 `TaskSyncConfig` 기본 종료는 coverage다. 새 task 트랙만 `termination_objective='tasks'`, `task_completion_target=.95`를 명시한다. `ceil(.95×실제 task 수)` 완료 시 성공하고 horizon/fleet-lost는 별도 중단으로 유지한다. 작은 task 수의 rounding을 노트북 표에 표시한다. task95를 coverage95 완료시간과 섞지 않는다.

task variant는 policy action을 rule goal로 덮어쓰므로 학습 launch를 거부한다. 기존 coverage reward와 component 내부 요약은 task 성능의 주 지표가 아니며 task 트랙의 reward는 진단용이다. 최대 path-repair 횟수 등 기존 배정기의 128대 실행 시간·품질은 미검증이다.

## 학습량·자원·실행 보호

### 동일 agent-decision budget

모든 규모에서 학습 예산은 2,097,152 agent decisions로 고정한다. rollout은 4/8/16/32/64/128대 순서로 256/256/128/64/32/16이며 update는 2048/1024/1024/1024/1024/1024다. 같은 update 수가 같은 데이터 양은 아니다. 학습 seed는 7/13/29, 평가 선택 seed는 20000부터, 생성 seed는 별도다. CASE 하나당 6규모×2트랙×3학습 seed=36개 계획 행을 만들지만 실행하지 않는다.

### 정적 메모리 추정

두 environment, belief/cache, rollout 복사, mask, planner scratch와 고정 여유를 포함한다. 2 planner threads·4GiB 한도에서 128대 480×640은 shared 약 0.93GiB, component/task 약 1.81GiB로 추정된다. 원본 2500×2500은 훨씬 큰 상태 비용을 가지므로 단순히 rollout만 보고 안전하다고 판단하지 않는다. 이 수치는 allocator·JIT·GPU workspace를 실측한 peak나 처리 속도가 아니다.

### 사용자 실행 순서

1. 프로젝트 전용 Python kernel을 선택한다. 맵/agent/CASE/TRACK, 물리 거리, budget, memory 한도를 검토한다.
2. 기본 OFF 상태로 source 검사·정적 그림·read-only preflight를 확인한다. task CASE의 학습 제한도 확인한다.
3. 실제 학습을 시작할 시점에 `USE_CUDA_FOR_TRAINING`을 선택하고 `PREPARE_RUN=True`로 새 UUID 실행 폴더를 만든다. 소스·map·package/config hash가 고정된다. 이 작업에서는 준비 폴더도 생성하지 않았다.
4. 다른 학습 종료 후 `RUN_TRAINING=True`, `CONFIRM_LAUNCH='START_LARGE_TEAM_IPPO'`를 직접 설정해야 launch한다. 자동 캠페인 병렬 실행은 없다. root checkpoint 경로를 재사용하지 않는다.
5. 별도 시점에 `FROZEN_CHECKPOINT`를 지정하고 `EVALUATION_ROLE`을 validation/test_id/test_family/test_industrial_sim 중 선택한다. `RUN_EVALUATION=True`일 때만 CPU 평가한다. held-out은 평가 전용 manifest를 새 폴더에 쓰고 기존 train/validation manifest는 바꾸지 않는다. source split과 hash·group 겹침도 검사한다.

새 source version에서 예전에 준비한 run은 hash 검증으로 거부될 수 있다. 기존 manifest를 고쳐 통과시키지 않고 새 identity로 준비한다. 프로젝트 `AGENTS.md`의 canonical Isaac 학습을 이 root 2D IPPO로 대체한 것은 아니다. 이번 준비는 사용자가 요청한 01–05 계열의 역사적 2D 연구 축이다.

## 노트북 세부 설계

각 세부 절은 목적·해석 경계의 Markdown과 필요한 독립 코드 셀로 구성한다. 06/07 공통 1–6절도 생략하지 않아 각 노트북을 단독으로 사용할 수 있다.

| 공통 섹션 | 세부 절 |
| :-- | :-- |
| 1 작업 환경·보호 | 1.1 root/kernel, 1.2 의존성·2D/3D 경계, 1.3 실행 OFF·자원 설정 |
| 2 연구 축·팀 규모 | 2.1 N/CASE/TRACK, 2.2 동일 세계·면적 조정, 2.3 agent/team budget·seed, 2.4 01–05 계승 |
| 3 맵 library | 3.1 경로 교체, 3.2 구조·출처 대장, 3.3 building/family 분할, 3.4 외부 coarse 평가 |
| 4 기하 검증 | 4.1 ID/hash, 4.2 면적·mask·도달성, 4.3 전체·세부 그림, 4.4 규모별 아틀라스 |
| 5 배치·혼잡 | 5.1 별도 seed·배치, 5.2 같은 world의 여섯 N, 5.3 초기 graph·성분 |
| 6 물리 설정 | 6.1 metre/cell, 6.2 local/KNN 배열 계약, 6.3 실행 모델·미검증 부분 |

| 06 전용 섹션 | 세부 절 |
| :-- | :-- |
| 7 PPO·보상·학습량 | 설정표, reward mass, horizon·거리 cap |
| 8 preflight·폴더 | 입력 검증, 메모리, UUID·identity, 선택적 snapshot |
| 9 학습·캠페인 보호 | 명령 preview, 이중 launch guard, 36개 계획 행 |
| 10 실제 학습 로그 | run 대장, 실제 CSV, 관측된 learning/eval 곡선 |
| 11 frozen 평가·짝 비교 | checkpoint·role, 명시적 평가, 실제 JSONL, OOD·독립 단위 |
| 12 시각화·전이·근거 | fixture/trace, Isaac 경계, handoff |

| 07 전용 섹션 | 세부 절 |
| :-- | :-- |
| 7 성분 belief | union/largest/best, policy·observer, 단절·재접속 |
| 8 통신 조건 | 여섯 CASE, range·LOS 민감도, oracle와 이동 랑데부 구분 |
| 9 task | 4N workload, 정적 task 배치, OFF/ON 짝, task95 종료 |
| 10 fault | 대상·시점·종류, 노출량·미전달 지식, radio-only 한계 |
| 11 학습·평가 계약 | component PPO, task frozen 평가, 모델 전이 |
| 12 preflight·폴더 | 입력, 메모리, 새 identity, snapshot |
| 13 launch·캠페인 | 명령, 이중 guard, 규모·seed 계획 |
| 14 frozen 평가 | checkpoint/role, 명시적 평가, 실제 episode, OOD 통계 단위 |
| 15 기전·시각화 | 완료·미완료, 중복/stale/비용, 실제 trace와 원본 근거 |

## 검증 범위와 남은 연구 작업

bounded CPU regression 130개와 순수 graph/task unit 10개가 통과했다. 별도로 두 노트북 기본 코드 셀 71개를 in-memory 실행했다. 학습·optimizer·CUDA 초기화·실제 reset/step·prepare·subprocess·평가 함수는 호출 시 실패하도록 막았다. 저장 notebook 출력은 비어 있다. 여섯 N×두 track×세 환경(shared/component/task)의 36개 read-only input preflight, 새 맵 99개 hash/도달성, 기존 맵 336개 hash, 01–05와 env.py 보존, nbformat 검증도 통과했다. frozen evaluator의 성공·실패·입력 불일치·held-out 출력 격리는 mock으로 확인했으며 실제 평가 episode 결과가 아니다.

학습·수렴·128대 실제 throughput/peak·GPU·완료율·OOD 일반화·실제 산업 현장 적용은 미검증이다. 후속은 자원 여유가 생긴 뒤 작은 N의 실제 runtime/목표 도달성 확인, 한 조건씩 128대까지 비용 측정, 더 많은 building/training seed, 같거나 더 강한 baseline, radio-only 개입 및 통신 비용 계측이다. 설정 준비를 성능 PASS로 해석하지 않는다.

작업 근거는 [[projects/MA-SLAM-Goal-Selection/docs/research/logs/TASK-100_large-team-notebook-redesign_20261023-095003+0900|TASK-100]]에 기록한다.
