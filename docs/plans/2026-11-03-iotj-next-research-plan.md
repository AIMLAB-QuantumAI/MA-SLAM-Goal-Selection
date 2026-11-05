# IoT-J 다음 연구 실행계획

## 사용자 추가 요청에 따른 학습 지원 개정

2026-11-03 추가 요청은 06번에서 새 지도 학습과 백그라운드 실행, 실시간 로그·곡선 관찰을 지원하도록 범위를 확장했다. `sim2d/iotj_training.py`가 4/16/64대 density_matched의 탐색적 학습을 지원하며 기존 smoke 전용 helper와 구분한다. 명시적인 train/validation 선택·독립 계획 대조·source/config/map hash·UUID 격리와 component-local/KNN/grid/transport 계약을 유지한다. 기본 예산은 실행 예시이며 프로토콜 잠금을 대신하지 않는다. 아래 반복 학습·확증 단계의 잠금 관문은 과학적 주장을 위한 기준이며, 사용자가 요청한 탐색 학습 기능의 구현을 금지하는 뜻이 아니다.

현재 노트북 정본 순서는 [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261103_external_training_visual_guide|새 지도 학습·시각화 안내]]다. 지도 시각화와 기본 경로, 모의 프로세스 검증만 수행하며 이 개정 자체로 학습이나 확증 평가를 실행하지 않는다. 물리 profile, matched 비학습 기준선, 이동 endpoint와 paired runner의 미완료 상태는 유지한다.

**Goal:** 분산 component-map 탐사에서 이동 불가 고장 노드의 forwarding이 탐사에 미치는 인과적·시스템 효과를 제한된 조건에서 검증한다.

**Architecture:** 16대와 64대 각각에서 학습 정책과 비학습 정책의 개별 ON/OFF 짝 비교를 수행한다. 합성 산업 지도와 유한 전송을 사용하고, 지도 선택·전송 단위·정책 정보 경계·평가기를 검증하고 잠근 뒤 반복 학습과 확증 평가로 진행한다.

**Tech Stack:** Python, PyTorch/IPPO, `sim2d` component maps와 `CommTransport`, 산업 지도 카탈로그, network-profile/1, 준비 실행 manifest, pytest, Jupyter.

## 결정과 근거 상태

- **저자 결정:** 주 연구는 현 분산 탐사와 고장 노드 forwarding 비교다. 고정 기지국 전달을 목적으로 변경하지 않는다. 주 규모는 16대와 64대 모두이며, 규모별로 학습·비학습 정책의 각 ON/OFF 쌍을 따로 보고한다. 주 트랙은 `density_matched`, `fixed_world`는 사전 지정된 이차 민감도다. 4대는 배선 확인, 128대는 선택적 탐색이며 어느 것도 주 결과의 구제 수단이 아니다.
- **이미 확인된 제한적 근거:** TASK-123은 기존 소켓 에뮬레이션 증거를 복구했으며 무선 실측이 아니다. TASK-124는 독립 `SpatialUnion95`를, TASK-127은 실제 이동 4결정의 제한된 진단을 기록했다. 후자는 효과 검증이나 확증 runner 승인에 해당하지 않는다. TASK-129는 새 준비 manifest의 재귀 소스 스냅샷을 추가했다. TASK-131~133은 transport 설정 전달과 정적/fixture 검증을 완료했으나 실행 성능을 검증하지 않았다. TASK-125의 설정 전달 부재 진술은 TASK-131로 대체되며 나머지 준비 차단은 유지한다. 상세 기록은 `docs/research/logs/TASK-123*`부터 `TASK-133*`까지와 `docs/research/proposal/20261103_training_transport_review.md`를 따른다.
- **미구현 또는 미검증:** 유효한 NetworkProfile-훈련 시간·위상 매핑, 확증 paired runner와 이동 endpoint 통합, 관측 누출 없는 비학습 기준선 및 사전 잠금은 완성 판정이 없다. 산업 지도 선택과 준비 실행의 결합은 TASK-139~141에서 새 helper와 fixture로 검증했지만 실제 지도 준비·학습 실행은 하지 않았다. 소켓 replay는 훈련 환경과 결합된 무선 현장 검증이 아니다.
- **인접 문헌:** `docs/research/proposal/20261103_matched_baseline_source_contract.md`의 PRoID-Safe-grid-heuristic과 IR2-inspired-surplus는 제안 명세이지 구현 또는 원 방법의 충실 재현이 아니다. PRoID는 고정 기지국 목적을 가지며 IR2도 설정이 다르다. 채택하더라도 명시적인 이차 적응 비교로만 다루고 원래 방법에 대한 우월성을 주장하지 않는다. 기지국 도입, endpoint나 고장 정보 채널 변경, 다른 주 규모·가설로의 변경은 별도 설계 수정과 잠금이 필요하다.

## 확증 계약

`docs/research/proposal/20261102_confirmatory_protocol.md:12-30,52-78`을 유지한다. 일차 endpoint는 비 SHUTDOWN 로봇들의 belief union에서 알려진 FREE 공간을 고정된 지상 자유 공간으로 나눈 coverage가 95%에 처음 도달한 **결정 수**다. 중복 셀을 한 번만 센다. 미도달은 사전 잠근 `H`로 처리하며 성공률과 최종 coverage도 보고한다. ACTUATOR_FAILED 로봇의 belief도 union에 들어간다. 따라서 저장된 정보를 그대로 복사하는 행위만으로 union은 증가하지 않으며, 측정 가능한 것은 전달이 이후 탐사 행동을 바꾸는 bridging 경로이지 저장 보존 자체의 가치가 아니다.

같은 정책 내에서 지도·초기 상태·고장 대상과 시점·개입 전 belief 및 센싱/저장/송수신 능력을 짝 맞추고, 고장 노드의 제3자 `forward_enabled`만 바꾼다. 개입 후 경로와 센싱 변화는 효과의 일부로 둔다. `ACTUATOR_FAILED`와 `SHUTDOWN`을 그대로 대조하지 않는다. `known_failed`는 현재 component 내 즉시 공유되는 이상적 별도 채널이며 두 arm에서 동일하게 유지하고 한계로 공개한다. 현 구현 제약은 `sim2d/component_maps.py:25-27,133-134,339-357` 및 `sim2d/research_environments.py:18-48`을 확인한다.

개선량은 **OFF 도달 결정 수에서 ON 도달 결정 수를 뺀 값**이다. 규모별 paired 평가 시드 차이를 먼저 구해 pair를 분리하지 않고 95% bootstrap한다. 16대와 64대 각각에서 신뢰구간 하한이 사전 잠근 실용 문턱을 엄격히 초과하고 성공률·최종 coverage 저하 한계도 통과해야 전체 주장을 수용한다. 상한이 문턱 이하이면 해당 조건의 실용 우월성은 반증되고, 그 외 문턱을 가로지르는 경우는 불확정이다. 상한이 0 미만이면 유해다. 동일성이나 0 효과를 입증했다고 해석하지 않는다. 한 규모·한 정책 실패를 다른 규모·반경·정책으로 구제하지 않으며 null과 음의 결과를 그대로 보고한다.

문턱의 기존 규칙은 조건별 독립 pilot에서 산정한 보고서 009 방식의 seed-pair 잡음 바닥과 OFF 시간의 5% 중 큰 값이다. 5%는 기존 프로토콜의 제안값으로 잠금 전 pilot 타당성 검토가 필요하다. OFF 집계 방식, 기준 모델과 seed-pair, bootstrap 횟수, `H`, 통신 반경, 저하 한계, 지도 군집화, 확증 표본수 및 학습 반복수는 **미정**이다. 480 episodes는 2 규모 × 2 정책 × 60개 pair × 2 arm의 평가 시작 예산일 뿐 검정력 보장도 학습 예산도 아니다. 분리된 pilot의 분산·도달률·계산량으로 필요한 표본수와 `H`를 설계하고 비용 대비 달성 가능한 정밀도를 문서화한다. 타당한 계획을 얻지 못하면 확증 실험을 시작하지 않는다. pilot 및 확증 지도 그룹과 시드는 사전 분리하고 확증 결과를 보고 기준을 바꾸지 않는다. 프로토콜은 평가 seed를 재표집 단위로 지정하므로 학습 seed 불확실성을 이 구간이 포괄한다고 쓰지 않고 반복 학습 결과를 별도로 제시한다. 지도·반복의 종속성과 추론 범위는 잠금 전에 명시한다.

## 단계별 작업과 비용 관문

| 순서 | 상태와 담당 파일 | 산출물 및 다음 단계 진입 기준 |
|---|---|---|
| 0. 정적 설정과 산업 지도 | 지금 소스 점검 가능. 지도·노트북 담당: `sim2d/map_sources_industrial.py`, `sim2d/scale_suite.py`, 해당 테스트 | 아래 산업 지도 연결 계약에 따라 독립 선택 계획과 실제 preflight/준비 manifest를 비교한다. `density_matched` 16/64 명시, test/OOD 접근 금지. `load_catalog`는 카탈로그와 그룹 유일성을 검사하며 별도 splits 파일이 없을 수 있다 (`map_sources_industrial.py:18-37,262-329,364-388,465`). train/validation 외에는 선택하지 않는다. |
| 1. 소규모 전송 engineering pilot | 사용자 실행 단계. 전송 담당: `sim2d/comm.py`, 격리 산출물 | 4대 합성 tick transport를 일회성으로 실행해 배선, queue·전송량·처리량과 예상 비용만 확인한다. 시드·결정 수·시간·메모리 상한을 실행 전에 임시 engineering cap으로 명시하고 중단 조건을 기록한다. 준비된 제한 실행 셀의 스위치를 사용자가 명시적으로 켜고 실행하면 그 제한 실행을 시작한다. 이 값은 과학적 파라미터가 아니다. 완료 및 오류·자원 기록 전 16/64 비용 확대 금지. |
| 2. 매핑·기준선·endpoint | 차단. 각기 별도 담당: `sim2d/network_emulation/`, `sim2d/coverage_metrics.py`, 미래 `sim2d/baseline_adapters.py`와 paired runner 및 테스트 | profile→실제 환경 topology/설정과 tick→초 단위 변환 검증, 단위·전달·종료 경계/재현성 테스트. 독립 synthetic trace 대조는 제한과 오차를 명시한다. local belief·수신 이력·유효 마스크만 쓰는 frontier 정책을 새로 정의하고 누출·결정적 동점·도달 불가·고장 능력·ON/OFF 불변 조건을 검증한다. union 중복, 고정 payload 불변, 이동 decision clock, 조기 종료 및 `H` 검열 검증 후 확증 runner에 연결한다. 실패 시 확증 금지. |
| 3. 잠금 | 차단. 연구 책임자: 별도 versioned protocol 및 manifest | 분리 pilot 후 16/64의 profile·지도 그룹·시드·정책·checkpoint 선택·H·문턱·허용 저하·표본·학습 예산·중단·분석 및 결과 공개 규칙, 소스/config/환경 hash와 예산을 선등록한다. 기존 수치의 변경은 사유가 있는 명시적 수정 이력으로 남긴다. 불완전하면 반복 학습 금지. |
| 4. 반복 학습 | 차단. 훈련 담당: 준비 실행 manifest와 `runs/active_exploration/` | 고정된 독립 학습 seed와 동일한 사전 지정 예산, 검증 기준·checkpoint 선택을 사용한다. 실행별 provenance, 로그, 실패 및 비용을 남긴다. 품질 선별이나 유리한 seed 재선택 금지. 실패·불완전 실행의 처리도 사전 잠금한다. |
| 5. 잠긴 paired 평가 | 차단. 평가 담당: 확증 runner와 `results/active_exploration/` | 선택된 모델 및 기준선의 규모별 ON/OFF pair, 동일 사전 개입 상태, 결정별 endpoint와 비용을 기록한다. 누락·조기 종료·장애 처리 규칙을 적용하고 시드 pair bootstrap 및 모든 결과를 보고한다. 확증용 held-out/OOD는 이 단계의 별도 승인과 잠금 이후에만 접근한다. |
| 6. 원고 | 결과 의존. 원고 담당 | 시스템·forwarding 효과와 통신 byte/queue 지표를 근거 범위 내에서 제시한다. 이상적 SLAM, `known_failed`, 합성 지도·합성 네트워크, 유한 표본과 실제 무선·배터리·현장 검증 부재를 명시한다. |

## 현재 소스에서 실행 경로와 경계

### 산업 지도 연결 계약

기존 API들을 같은 기능으로 취급하지 않는다. `train_split_plan(team_size, track, ...)`은 산업형 선택과 profile·split을 검증하고 추가 provenance를 붙인다. `select_map_options(...)`는 일반 준비 API에 넘길 입력 옵션을 만들며, `preflight_scale(...)`과 `prepare_scale_run(...)`은 그 입력으로 `build_map_plan`을 다시 호출한다. 따라서 산업 선택의 상위 메타데이터가 자동으로 새 `external_run.json`에 보존된다고 가정하지 않는다.

노트북 연결 구현은 다음 절차를 수용 기준으로 고정한다.

1. 동일한 명시적 팀 수·track·train/validation ID로 `train_split_plan`의 독립 참조 계획을 만든다. 두 split의 각 record에서 ID, split, 파일 hash, geometry hash, building group과 선언된 profile을 정규화한 비교 서명을 만든다. 실제 record에 없는 키는 추정하지 않고 사용한 스키마의 해당 필드명과 검사 한계를 기록한다.
2. `select_map_options`와 PPO 설정으로 `preflight_scale`을 호출하고, 반환 계획의 두 split 서명을 참조 계획과 대조한다. 불일치하면 준비 디렉터리를 만들지 않는다. 주 track의 profile은 팀 수와 일치해야 하며, `fixed_world`를 선택한 이차 비교는 선언된 128 profile 계약을 별도로 적용한다.
3. 사용자가 준비 셀을 실행해 `prepare_scale_run`으로 새 격리 디렉터리를 만든 뒤, 실제 `map_manifest.json`의 두 split 서명을 다시 비교한다. 새 실행의 `industrial_selection.json`에 track, team, profile, 입력 ID, catalog/bundle/split hash, 선택 계약과 대조 결과를 보존하고 그 파일 hash를 실행 인수 기록에 남긴다. 이 sidecar 보존과 재검증 연결은 구현 수용 항목이며, 현재 generic 준비 API가 이미 제공하는 기능으로 서술하지 않는다. 준비 이후 불일치도 학습 실행을 막는다.
4. 새 notebook helper를 만들면 해당 파일과 provenance 재검증을 실제 소스 스냅샷에 연결한다. 현재 `_collect_source_paths`는 루트 Python, 재귀 `sim2d` Python·schema, planner Python 및 `scripts/train_external_maps.py`만 수집하며, 임의의 새 `scripts/*.py`나 notebook source를 자동 수집하지 않는다. 새로운 helper가 포함됐다는 검사와 변경 시 launch 이전 거부 검사를 통과해야 한다.

이 계약은 연결 구현의 수용 기준이다. `sim2d/iotj_workflow.py`와 06번 새 퀵스타트가 4/16대 density_matched의 제한 경로를 구현했다. 독립 참조와 preflight/실제 준비 manifest 대조, sidecar hash 고정, 변경 거부는 합성 fixture 테스트 9개에서 통과했다. 실제 16대 train/validation preflight와 기본 셀 실행도 통과했다. 64대는 연구 목표로 유지하되 이 제한 helper에서 아직 제공하지 않는다. 준비 가능 판정은 효과 입증이나 본 학습 승인이 아니다. 정확한 실행 위치는 [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261103_notebook_run_guide|노트북 실행 안내]]를 따른다.

1. 지금은 소스 및 기존 기록만 읽고 산업 카탈로그의 train/validation 선택과 설정을 검토한다. `sim2d/scale_suite.py:21-50,65-111`과 `sim2d/external_training.py:57-96,137-168`은 선택, 사전검사 및 준비 manifest 검증에 유용하다. `prepare_run`은 파일을 생성하며 현 작업에서 실제 지도 준비본을 만들지 않았다. `scripts/train_external_maps.py:16-25`는 기존 준비 실행의 검증이 기본이고 `--train`은 실제 학습을 시작한다. 본 학습에는 잠금 이후에만 사용한다. 잠금 전 예외는 위 단계 1에 명시한 사용자의 격리된 4대 공학 점검뿐이다. 준비 상태 READY는 과학적 준비나 episode 성공이 아니다.
2. `train.py:105-107,414-493,1149-1151`의 기본은 shared/instant이고 명시적 component transport는 `comm.enabled=True`를 요구한다. `sim2d/external_training.py:111-129`는 유효 transport와 단위를 기록하지만 profile/topology 매핑은 제공하지 않는다. component 훈련은 local/KNN/grid, relay none, `frontier_utility_coef=0`을 요구한다 (`sim2d/research_environments.py:18-48`).
3. `sim2d/network_emulation/profile.py:19-22,411-428`의 비교 변환은 균일 링크 및 `tick_seconds=1.0`을 요구한다. `sim2d/comm.py:295-297,503`의 속도는 tick당 bit다. 이를 실제 초나 Wi-Fi 측정값으로 임의 해석하지 않는다. 소켓 실험은 단일 기계 loopback 합성 에뮬레이션이며 실제 무선·커널 shaping·다중 기기 증거가 아니다.
4. 기존 모델 탐색과 체크포인트 helper는 `scripts/model_benchmark.py` 및 `scripts/nb_utils.py:338-382`에 있다. `sim2d/fields.py:489-523`의 nearest-frontier는 거리/방향 helper이고, `scripts/spatial_endpoint_diagnostic.py:42-55`의 farthest-valid 행동은 제한된 진단용이다. 어느 것도 이 계획의 완성된 matched 비학습 frontier baseline이라고 가정하지 않는다. `sim2d/relay_policy.py:53-99`의 NoOp/GreedyCDS는 relay 역할 정책이며 목표 선택 baseline이 아니다.
5. 사용자 실행 순서는 노트북에서 **정적 설정·train/validation 선택 확인 → 범위가 명시된 일회성 tick pilot → 매핑/기준선/endpoint 검증 → 분리 pilot과 잠금 → 반복 학습 → 잠긴 평가**다. 실행을 시작하는 셀은 기본 비활성으로 두고, 해당 범위·상한을 확인한 사용자가 스위치를 켜고 명시적으로 실행한다. 이미 사용자가 의도적으로 시작한 제한 실행을 다시 허가받는 절차를 요구하지 않는다. 현재 노트북의 시작 섹션은 「실행 환경 및 학습 설정」이며, 「지도 데이터 사전 검증」과 「지도 비교 및 공간 구조 분석」을 거쳐 「학습 실행 준비」, 「백그라운드 학습 실행」, 「학습 모니터링 및 실행 재연결」로 진행한다. [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261103_external_training_visual_guide|섹션별 실행 안내]]에 단계별 옵션과 재연결 방법을 기록했다. 계획 작성·편집을 맡은 에이전트는 학습·simulation·rollout·평가·GPU 작업을 시작하지 않았다.
