---
title: Current Research Evidence Audit for IoT-J Proposal
date: 2026-10-22
tags:
  - research-audit
  - iot-j
  - ma-slam
  - evidence-boundary
---

# IoT-J 제안용 현재 연구 증거 감사

## 범위와 권한

이 문서는 2026-10-22 현재 `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`의 연구 주장과 재현 가능한 근거를 읽기 전용으로 점검한 기록이다. 명시된 사용자 범위에 따라 새 파일은 `docs/documents/review/current_research_audit_20261022.md` 하나만 만들었다. 저장소 루트 `AGENTS.md`의 필수 `docs/research/logs/` 작업 로그 및 인덱스 추가 지시는 이번 작업의 명시적 파일 위치 제한에 의해 제외했다. 기존 파일, 코드, 원시 결과는 수정하지 않았다.

점검한 주요 계약은 [프로젝트 범위](../../research/spec/001_PROJECT_SCOPE.md), [결정 기록](../../research/decision/DECISIONS.md), [외부 환경 출처](../../vendor/THIRD_PARTY_ENVIRONMENT.md)다. 저장소 `AGENTS.md`는 이상적 SLAM, 정확한 점유 지도·자세, exact matching, Isaac 물리 실행 계약과 승인된 이상적 BFS 운동학 ablation의 구분을 고정한다. 외부 `environment/`는 제3자 제공의 불변 입력이며 라이선스·재배포 권한은 확인되지 않았다.

## 핵심 판단

현재 자료에서 가장 방어 가능한 IoT 확장 주장은 다음의 좁은 가설이다.

> 통신 범위가 지도 규모에 비해 짧은 협력 탐색에서, 구동부는 고장 났어도 통신 가능한 노드를 네트워크에서 제거하지 않고 성분 내 지도 동기화에 남기면, 같은 위치의 완전 종료 노드로 처리하는 것보다 팀 합집합 지도의 95% 도달 시간이 짧아질 수 있다.

이는 일반적인 IoT 네트워크 성능, 실제 하드웨어 고장 후 링크 생존, 센서 네트워크 전체, 양자 이득을 입증하는 결과가 아니다. 근거는 하나의 16로봇 학습 체크포인트와 고정된 5×5 타일 지도 시나리오, 20개 평가 시드에 한정된다. 가장 뚜렷한 양의 차이는 통신 반경 20셀, 4개 노드의 40번째 결정 고정 장애 조건이다. 연결 범위 40셀에서는 차이가 0과 구분되지 않았다. 따라서 이 주장은 조건부 시뮬레이션 가설로만 제시할 수 있다.

## 근거와 확인 수준

### 정책 및 환경 계보

저장소 루트의 `env.py`, `model.py`, `train.py`는 역사적 2D grid 실행 계보다. `env.py:453-505`는 2D 다중 에이전트 환경 및 grid/kinematic 실행을 정의하고, `model.py:70-`는 공유 파라미터 IPPO actor-critic을 정의한다. `train.py:52-97`, `train.py:813-`는 PPO 설정 및 학습 루프다. 이 코드는 아래 007–009 대규모 결과를 설명하는 근거이며, 현재 canonical Isaac 3D exact-matching Q 연구와 동일한 방법으로 묶으면 안 된다.

현재 프로젝트 계약은 TASK-018 이후의 canonical 학습 대상을 Isaac Lab/Isaac Sim/PhysX 3D 물리 실행으로 규정한다. TASK-018 및 EXP-004는 역사적 2D 알고리즘 증거이고, 그 체크포인트는 3D 초기화에 유효하지 않다. TERRA-078/TERRA-085는 Isaac 3D 장면과 센싱을 유지하지만 planar pose를 쓰고 충돌 동역학을 무시하는 BFS 경로 운동학 ablation이다. 최근 완료된 이 계열의 2-epoch all-room 결과도 held-out 평균 최소 방 커버리지 0.7108439로 0.80 기준에 미달하고 전체 성공은 0/60이다([DECISIONS.md](../../research/decision/DECISIONS.md)의 D-050–D-061, 특히 D-055–D-061). 따라서 역사적 2D 지표와 운동학적 3D 결과를 물리 3D 성능 또는 알고리즘 단독 효과로 비교할 수 없다.

### 보고서 007–009

[보고서 007](../../research/report/007_LARGE64_C0_RESULT_AND_LARGE4_GOAL_DITHERING.md)은 64로봇 C0 seed 7의 과제가 포화돼 커버리지 0.95 대신 도달 시간·충돌을 봐야 한다고 기록한다. 결과는 한 학습 시드이며, 4로봇 장기 정체의 목표 왕복은 단일 재생에서 관찰한 현상이다. 다중 시드 일반화 근거가 아니다.

[보고서 008](../../research/report/008_QUEUE_REPLAN_C0_SEED_MESH_AND_FAULT_COMBINATIONS.md)은 통신 영향이 당시 KNN 이웃 특징에만 있었고 지도가 전역 공유돼 실질적 성분 단위 정보 차단을 표현하지 못했던 경계를 기록한다. 2026-10-06 컴포넌트맵 실험은 로봇별 belief와 통신 성분 내 동기화를 추가해 이 한계를 다뤘다. 즉 007–009의 “통신” 비교만으로 IoT 분할망에서 지도 공유 효과를 주장하면 안 된다.

[보고서 009](../../research/report/009_LARGE64_COMMON_BENCHMARK_AND_LARGE16_FAULT_TRAINING.md)는 64대 평가에서 6개 모델이 모든 조건 20/20 성공해 과제가 포화된 점, 16대 교란 학습 세 모델이 단일 학습 시드의 공통 argmax 평가에서 C0보다 덜 성공하고 더 느렸던 점을 명시한다. 64대는 주로 약 18스텝 주변의 차이를, 16대는 단일 학습 체크포인트와 고정된 지도 구성의 결과를 보여준다. 학습 시드 효과를 추정하지 않고, 행동 표본 추출도 검증하지 않았으며, 동일 스위트의 frontier 비학습 기준선도 보고서가 남은 확인사항으로 기록한다(§5–6). 보고서의 요약과 방법·한계 절은 확인했지만, 007–009의 전체 compare-episodes 원시 묶음 전부를 이번 감사에서 독립 재처리하지 않았다.

### 컴포넌트별 지도와 고장 노드 유지

관련 코드의 현재 동작은 [component_maps.py](../../../sim2d/component_maps.py)와 [comm.py](../../../sim2d/comm.py)에 있다. `comm.py:136-183`에서는 SHUTDOWN을 그래프에서 제외하고 ACTUATOR_FAILED를 통신 노드와 `relay_ids`에 남긴다. `component_maps.py:151-192`는 각 현재 통신 연결 성분 안에서만 belief와 알려진 고장 위치를 교환한다. `component_maps.py:194-202`는 살아 있는 비-SHUTDOWN 로봇 belief의 합집합을 만든다. `component_maps.py:212-230`은 합집합 커버리지, 최대 성분 커버리지, 각 지표의 최고점 및 최대 성분 최초 도달을 구분해 기록한다.

원시 경로 `results/recoverable_loss/20261006_comp_r4/`의 `R20_k4A40.jsonl`, `R20_k4S40.jsonl`, `R40_k4A40.jsonl`, `R40_k4S40.jsonl`를 읽어 20개 시드별 `series.alive`와 `series.largest`의 최초 0.95 도달 인덱스를 Python 표준 라이브러리로 다시 계산했다. 원시 행에는 `seed`, `steps`, `fault_json`, `comm_json`, `comm_range`, `target`, `env_sha`, `ckpt_sha`, `series`가 있고, 네 조건의 체크포인트/환경 해시는 동일하다.

| 조건 | 합집합 0.95 첫 도달 평균 | 최대 성분 0.95 첫 도달 평균 | 전체 종료 `steps` 평균 | 해석 |
|---|---:|---:|---:|---|
| 범위 20, 4 ACTUATOR_FAILED at step 40 | 149.3 | 194.1 | 194.1 | 고장 노드를 연결성에 유지 |
| 범위 20, 4 SHUTDOWN at step 40 | 165.5 | 220.8 | 220.8 | 고장 노드를 통신 그래프에서 제외 |
| 범위 40, 4 ACTUATOR_FAILED at step 40 | 128.5 | 151.9 | 151.9 | 연결 범위가 커짐 |
| 범위 40, 4 SHUTDOWN at step 40 | 129.5 | 151.9 | 151.9 | 관찰된 차이가 작음 |

보고서/노트의 +16.2는 `165.5 - 149.3`, 즉 범위 20에서 **합집합 지도**의 첫 0.95 도달 시점 차이다. 최대 연결 성분 기준은 별도 결과 +26.6이며 다른 추정량이다. 원시 `steps`는 에피소드 종료까지의 길이로 최대 성분 최초도달과 같지 않을 수 있다. 특히 ACTUATOR_FAILED 범위 20에서 최대 성분 최초도달 평균은 194.1로, 이 값은 `series.largest`의 0.95 임계 통과로 재계산했다. 범위 40의 집계상 중계 효과는 사실상 없으며 표본 구간도 0을 포함한다(노트북 05 §5.1).

이 비교는 같은 정책 체크포인트 `large16_C0_seed7_last`를 고정한 평가이며 학습 시드는 7 하나다. 장애 시점은 40번째 결정, 장애 노드는 4대, 통신은 거리 기반 mesh, 지도는 고정된 5×5 타일 구성, 평가 시드는 20000–20019다. 20개 에피소드가 학습 독립 반복 20개를 뜻하지 않는다. 원시 표의 전체 44셀 중 위 headline 셀 네 개만 이 감사에서 재처리했다. 64대 원시 중계 결과가 없음을 노트북 05 §5.1도 명시한다.

### 조율 목업과 최근 시각 산출물

`scripts/mockup.py:168-188`은 지정 목표를 이용한 장면 실행, `scripts/mockup.py:192-231`은 단일 학습 체크포인트의 deterministic argmax 2D 정책 재생을 제공한다. 2026-10-22 생성물은 `outputs/mockups/20261022_163310_...gif`부터 `20261022_164231_...gif`까지의 목업이다. `notebooks/05_simul_mockup.ipynb`에는 생성 로그와 해석이 들어 있다. 이들은 특정 시드의 시각 예시와 동작 점검 자료이며, 독립 시드 비교나 성공률·효과크기 평가가 아니다.

`sim2d/coordination.py`의 A/B 규칙 목업은 같은 통신 성분 안의 목표 충돌·통로 우선권을 다룬다. notebook 05 §5.2와 `results/coordination/20261008_coord/`의 별도 20시드 자료는 규칙 A+B가 경로 중복을 낮춘 조건부 결과를 제공한다. 이 결과는 앞의 `20261006_comp_r4` 중계 재활용 실험과 동일한 실험도 아니고, 서로 통신이 닿지 않는 성분 사이의 결정 공유 증거도 아니다. `results/coordination/20261008_coord/`에서 `R20_k4A40_off.jsonl`/`R20_k4S40_off.jsonl`의 `series.alive`로 합집합 0.95 최초 도달을 재계산하면 153.3/170.3, paired n=20 차이는 17.0스텝이다. `R20_k4A40_AB_r5_d0.jsonl`/`R20_k4S40_AB_r5_d0.jsonl`에서는 131.2/138.4, 차이는 7.2스텝이다. 두 쌍은 같은 `env_sha=1be145eea639db23`를 쓰며, notebook의 더 큰 A+B 전체 비교표와는 추정량·대조군이 다르다. 원시 paired 점 차이 평균은 재현했지만 해당 제안에 기재된 bootstrap 신뢰구간은 이번에 다시 산출하지 않았다. 이 관찰은 별도의 coordination 개입이 중계에 기인한 추가 여지를 바꿀 수 있음을 시사하나, 효과 일반화나 독립 양자 효과를 뜻하지 않는다. 2026-10-12 목표 신탁 관문은 notebook이 +1.0스텝 및 FOLD로 기록한다. 비통신 성분 간 목표 공유를 연구 필요로 제안할 근거는 되지만, 양자 방법 또는 IoT 통신 링크의 효과를 입증하지는 않는다.

### 릴레이 역할 코드와 증거 경계

`sim2d/relay_policy.py:1-10,67-112`는 하드웨어 상태와 정책적 역할을 분리하고, `GreedyCDSPolicy`를 고전적 연결 지배집합 기반 relay 기준선으로 정의한다. `scripts/check_relay_assignment.py:46-110`은 랜덤 행동으로 여러 에피소드에서 RELAY 조합이 퇴화하는지 확인하는 체크 도구다. 이 도구의 기본 요약은 10개 에피소드·40스텝 설정이며, JSON 저장은 `--json`을 지정해야 한다. 코드의 존재나 문서화된 다양성 사전 점검만으로 학습된 relay 선택, 실제 센서망 성능, 임무 효율 개선을 주장할 수 없다. 이 감사는 해당 스크립트를 실행하지 않았다.

`ComponentMapEnv.__init__`는 현재 relay policy 인자가 있으면 예외를 낸다(`sim2d/component_maps.py:87-98`). 그러므로 `GreedyCDSPolicy`의 동적 역할 배정과 성분별 지도 공유 결과는 현재 구현/실험에서 통합되지 않았다. 측정된 +16.2는 이동 중단 뒤 통신 노드로 남는 **ACTUATOR_FAILED 상태의 수동 보존** 효과다. 이는 활성 장치가 탐사를 포기하고 릴레이 위치로 이동하는 정책 효과와 구별해야 한다.

## 연구 주장 강도와 반증 가능한 후속 검정

권고하는 제안 문구는 “통신이 제한된 다중 로봇 탐색에서, 액추에이터 고장 후에도 통신이 가능한 노드를 연결 성분에 유지하면 일부 희소 연결 조건에서 탐색 지도의 통합 시점이 빨라질 수 있다” 정도다. `IoT`는 시스템 응용 배경으로 붙일 수 있지만 현재 구현은 IoT 기기·센서망 실측이 아니라 2D 다중 로봇 탐색 시뮬레이션이다. `J`의 양자 해석도 본 결과와 분리해야 한다. 기존 고전적 relay 문헌 및 저장소의 classical `GreedyCDSPolicy`가 있어 “릴레이 노드 아이디어 자체가 새롭다”는 문구는 방어되지 않는다. 이 감사는 기존 [얽힘 기반 조율 제안](../../research/proposal/261012_entanglement_assisted_coordination.md)을 대체하거나 철회하지 않는다. IoT-J 제안은 우선 위 고전적 고장-연결성 결과를 검증 가능한 응용 동기로 사용할 수 있고, 양자 확장은 통신이 없는 성분 사이의 상관 의사결정이라는 기존 제안의 별도 주장으로 유지한다. 그 확장의 연구 채택 여부는 현 원시 증거만으로 결정되지 않았다.

이 가설을 제대로 반증 가능하게 만들려면 후속 연구에서 아래를 고정해야 한다.

1. 현재 비교의 `ACTUATOR_FAILED`는 위치 고정 상태에서 센싱·통신·중계를 유지하고, `SHUTDOWN`은 통신 그래프에서 제외되며 센싱도 유지하지 않는다. 따라서 현재 결과는 통신 중계만의 인과효과로 분리되지 않는다. 후속 계측에서 두 팔의 위치와 센싱을 모두 보존한 채 라디오/그래프 연결만 켜고 끄는 radio-only 처치를 새로 구현·검증한 뒤 비교한다. 이 동일 센싱 조건은 현 비교의 속성이 아니라 제안된 새 실험 조작이다. 통신 반경·장애 수·장애 시점·지도 구성·정책 체크포인트도 사전 고정한다.
2. 주 지표를 합집합 지도 0.95 최초 도달 결정 수로 명시하고, 최대 성분의 0.95 도달과 전체 종료까지의 길이를 분리 보고한다. 범위 20 조건의 seed-paired 차이에 대해 신뢰구간 및 다중 조건 보정을 보고한다.
3. 복수 학습 시드와 복수 지도 구성으로 반복하고, 결과를 본 뒤 조건이나 지표를 선택하지 않는다. 최소 대조군은 통신 미제약 및 연결이 충분한 조건이다.
4. `GreedyCDSPolicy`처럼 살아 있는 로봇을 의도적으로 relay로 지정하는 확장은 별도 처치로 다룬다. 이를 고장 노드 보존과 섞지 않고 탐사 손실·연결성 회복·에너지/시간 비용을 같이 잰다.
5. 이후 3D 또는 실장치로 옮길 때는 장애 상태의 전력·송수신 가능 여부, 링크 손실·지연, 지도 메시지 크기·전송 비용을 실측한다. 이상적 연결 거리 모델만으로 현실 IoT 성능을 단정하지 않는다.

현재로서는 첫 컴포넌트맵 비교가 제한된 조건에서의 유망한 근거이며, 하나의 좁은 실험 추정량으로 유지하는 것이 타당하다. 고장 로봇 중계 관련 선행 문헌 검토도 저장소의 `docs/research/literature_insights/comm_limited_relay_reuse.md`를 참조해야 하며, 인용 사실은 각 논문 원문을 기준으로 확인해야 한다.

## 이번에 열어 보지 않은 항목

- `results/recoverable_loss/20261006_comp_r4/`의 나머지 40개 조건 셀 전체와 별도 사전등록 원본/분석 코드 전체를 재처리하지 않았다.
- 007–009 보고서 수치의 전체 `results/compare_episodes/` 시드/조건 원시 파일을 다시 실행·재집계하지 않았다. 해당 보고서의 명시된 한계와 집계 정의를 교차 확인했다.
- `scripts/check_relay_assignment.py`를 실행하지 않았고, 최근 GIF의 픽셀·프레임 단위 시각 QA는 수행하지 않았다. GIF 파일명·노트북 실행 출력·코드의 역할만 확인했다.
- QuantumJevAdapt 방향의 양자 알고리즘, 신규 논문 검색, 외부 웹 자료는 이 감사 범위에 포함하지 않았다.
- 결과 재현은 코드를 import하거나 시뮬레이션을 재실행하지 않고 표준 라이브러리 `json`, `pathlib`, `statistics`로 이미 저장된 JSONL을 읽어 계산했다. 호출한 Python은 지정된 Codex runtime이며 `-B`를 사용했다.

## 주요 내부 출처

- [007 대규모 결과 및 목표 왕복](../../research/report/007_LARGE64_C0_RESULT_AND_LARGE4_GOAL_DITHERING.md)
- [008 실험 큐와 교란 정의](../../research/report/008_QUEUE_REPLAN_C0_SEED_MESH_AND_FAULT_COMBINATIONS.md)
- [009 공통 벤치마크와 한계](../../research/report/009_LARGE64_COMMON_BENCHMARK_AND_LARGE16_FAULT_TRAINING.md)
- [Entanglement-assisted coordination 제안](../../research/proposal/261012_entanglement_assisted_coordination.md)
- [결정 기록](../../research/decision/DECISIONS.md)
- 원시 JSONL: `results/recoverable_loss/20261006_comp_r4/R20_k4A40.jsonl`, `R20_k4S40.jsonl`, `R40_k4A40.jsonl`, `R40_k4S40.jsonl`
- 최근 목업: `outputs/mockups/20261022_163310_50x30_2agents_mockup_corridor_headon.gif`부터 `outputs/mockups/20261022_164231_50x30_3agents_mockup_t_junction.gif`까지

