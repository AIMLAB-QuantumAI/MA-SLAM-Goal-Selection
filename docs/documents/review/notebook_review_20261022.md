---
title: Static Review of Notebooks 01 02 04 and 05
date: 2026-10-22
tags:
  - notebook-review
  - ma-slam
  - evidence-boundary
  - iot-j
---

# 노트북 01·02·04·05 정적 리뷰

## 범위와 판독 방법

이 리뷰는 `docs/documents/evidence_package/evidence_20261022/notebook_inventory.json` 및 네 정적 내보내기(`01_train_2d_ippo_static.md`, `02_analyze_visualize_static.md`, `04_benchmark_models_static.md`, `05_simul_mockup_static.md`)에서 코드 셀 원문과 저장된 텍스트 출력을 확인한 결과다. 셀은 실행하지 않았고 노트북 파일을 수정하지 않았다. 내보내기 표제의 “No cells were executed”는 이번 정적 내보내기 과정이 실행되지 않았다는 뜻이다. 인벤토리의 과거 `execution_count`와 저장 출력은 노트북에 보관된 이전 실행 기록이다. 따라서 아래 평가는 정적 일관성 검토이며 현재 코드로 재실행한 런타임 검증은 아니다. 내보내기에서 그림은 텍스트 플레이스홀더로 보이는 경우가 있어, 그림의 픽셀 내용·레이아웃 검토는 범위에 포함하지 않는다.

인벤토리에는 노트북별 SHA-256이 기록되어 있다. 01은 `e94b94f56e30d18e95cb9936c8c9fad7d239b267e491767f97f1646f83d9f941`, 02는 `9827e0ecb1bcf44867a8974194a62d75d83bce5eb8efedf1c8fffa9986f8a2e8`이다. 04와 05의 해시는 같은 인벤토리 파일에서 확인할 수 있다. 각 셀은 정적 사본의 `Cell <index> id=<id>` 표기로 식별했다.

이 프로젝트의 현재 범위는 [[../../research/spec/001_PROJECT_SCOPE|프로젝트 범위]]와 [[../../research/decision/DECISIONS|동결된 결정]]에 따라 이상적 SLAM, 공유 occupancy/정확한 pose, exact matching 및 Isaac 3D 실행을 구분한다. 아래 01·02·04·05는 역사적 2D IPPO 환경과 그 후속 목업·평가를 다룬다. 이 노트북 출력은 physical 3D 성능 증거가 아니다. 이번 작업은 사용자가 지정한 새 문서 경로 제한을 따른다. `AGENTS.md`의 필수 `docs/research/logs/` task log와 `docs/research/index/` 색인 행은 이 요청의 “새 파일은 docs/documents, archive/papers, thesis 안에만”이라는 명시 지시에 따라 만들지 않았다.

## 셀 및 실행 상태 요약

| 노트북 | 전체 셀 | Markdown / 코드 | 저장 실행된 코드 셀 | 저장 오류 셀 | 저장 실행에서 확인된 대표 스위치 |
|---|---:|---:|---:|---:|---|
| `01_train_2d_ippo.ipynb` | 35 | 16 / 19 | 16 | 0 | `DRY_RUN=False`, `RUN_BENCH=False`, `RUN_SMOKE=False`, 백업 켬 |
| `02_analyze_visualize.ipynb` | 57 | 31 / 26 | 23 | 0 | `DRY_RUN=False`, `REGENERATE=False`, grid 끔 |
| `04_benchmark_models.ipynb` | 91 | 62 / 29 | 18 | 0 | `RUN_MISSING_BENCHMARKS=False`, `RUN_SUITES=["large16_faults"]` |
| `05_simul_mockup.ipynb` | 53 | 40 / 13 | 13 | 0 | `RUN_POLICY_SCENES=True`; 목업·GIF 실행 경로 켬 |

“오류 셀 0”은 인벤토리에 저장된 output error가 없다는 뜻이지, 현재 런타임에서 오류가 없다는 보증이 아니다. 같은 이유로 실행 카운트가 있는 05의 결과도 이번 리뷰에서 재현한 값으로 취급하지 않는다.

## 01 학습 설정과 저장된 2D IPPO 실행

셀 0의 사용 안내는 `DRY_RUN=True`가 기본이라 기본 상태에서는 아무 작업도 실행되지 않는다고 쓴다. 그러나 셀 6의 저장된 실제 값은 `DRY_RUN=False`다. 저장 실행에서 `RUN_BENCH=False`, `RUN_SMOKE=False`, `BACKUP_CHECKPOINTS=True`였다. 셀 12의 `TOTAL_UPDATES=2000` 설정과 셀 26의 저장 로그는 4-agent, 5×5 타일, 246×146 맵, seed 7, local observation/KNN, reward v2, 고장 없음, ideal comm 구성의 2D IPPO 실행을 가리킨다. 저장 로그의 run 이름은 `20260929_162716`이며 로그상 update 2000까지 완료됐다. 셀 28 요약은 마지막 train coverage `0.4179164`, 마지막 train reward `480.3884`, best eval coverage `0.4631511`(update 800)을 기록한다. 출처는 정적 내보내기 셀 26·28의 저장 출력이고, 실행 로그 위치는 `runs/active_exploration/notebook_logs/train_2d_ippo_20260929_162716.log`로 출력돼 있다.

안내의 “기본적으로 아무 것도 실행되지 않는다”와 저장된 `DRY_RUN=False`가 충돌한다. 저장된 과거 훈련 완료 로그는 `DRY_RUN=False`가 실제 학습을 시작한다는 코드 주석 및 셀 26의 `start_training` 호출과 일치한다. `RUN_SMOKE=False`라 2-update smoke는 시작하지 않았고, `RUN_BENCH=False`라 FPS 측정은 명령 출력에 머물렀다. 다만 재실행을 계획할 때 과거 로그가 현재 체크포인트·로그 상태와 일치한다고 가정할 수 없다. 학습 실행 경로는 `train.py`를 호출하고 체크포인트를 쓴다. 다시 열어 실행하려면 우선 저장된 `DRY_RUN` 값을 안전 기본인 `True`로 되돌리고, 출력 명령과 대상 체크포인트 경로를 확인한 다음 별도 승인된 실험으로 실행해야 한다. 자동 수정이나 재실행은 이 리뷰에서 하지 않았다.

셀 0·5·6·12·26·28의 소스와 저장 출력은 당시 4-agent Large-4 학습으로 서로 부합한다. 이 노트북만으로는 16-agent 또는 새 Isaac 물리 3D 결과를 주장할 수 없다. 코드의 설명이 일반적인 IPPO 구현을 나타낸다고 해도, 현재 scope가 정한 exact-matching 기반 후속 구조를 소급해 설명하지 않는다.

## 02 단일 모델 로그·에피소드·에이전트 분석

셀 0의 설명은 가장 최근 Large-4 모델을 분석한다고 적지만, 셀 4와 6의 저장 실행 선택은 `20260930_180203_246x146_16agents_large16_C0_seed7_2000upd`다. 실제 출력 manifest 구성도 16 agents, 246×146, local/KNN, v2 reward, fault none, ideal comm, seed 7, 2000 updates를 나타낸다. 따라서 셀 0의 “지금 가장 최근 large_4” 설명은 이 저장 실행에 대해 낡은 설명이다. 저장된 모델 정보와 16-agent 선택은 서로 일치한다.

문서상 스위치 설명은 `DRY_RUN=True`, `REGENERATE=False`를 안전 기본으로 제시하지만 셀 8의 저장 값은 `DRY_RUN=False`, `REGENERATE=False`다. 로그분석 셀 11은 기존 `summary.txt`가 있어 재생성 없이 읽었다고 저장돼 있다. 셀 47은 `RUN_COMPARE_GRID=False`라 그리드를 돌리지 않도록 되어 있다. 이 저장된 실행에서는 기존 16-agent 분석 산출물을 재사용했으며, 셀 23 출력은 한 번의 저장된 best/seed-7 재생이 86 decision 뒤 coverage `0.952`, `target_coverage`로 끝났다고 기록한다. 이 수치는 노트북 output의 저장값이며 현재 raw 재계산 결과로 취급하지 않는다.

재실행 위험은 구간별로 다르다. 셀 11은 캐시 파일이 없거나 `REGENERATE=True`일 때 `analyze_logs.py`를 실행한다. 셀 19–23은 체크포인트를 CPU에서 추론해 단일 에피소드 결과를 출력 폴더에 만들도록 구성되어 있고 `DRY_RUN=False`다. 셀 26 이후 에이전트 분석은 trajectory CSV를 읽어 이미지·표를 생성한다. 기본 switch를 거짓으로 두는 것만으로 노트북 전체가 무변경 읽기 전용이 된다고 보장할 수 없다. 셀 6은 `run_info.json`을 기록하고 출력 폴더를 만든다. 저장 텍스트에 오래된 초기지도 안내가 포함되는 등 산출 시점이 다른 파일이 함께 존재할 수 있으므로, 보기 전용이어도 코드 셀 전체 실행 대신 이미 저장된 파일을 읽는 절차를 권한다.

수치 해석에도 주의가 필요하다. 셀 28은 끝 시점 위치의 고유 칸만 세고 이동 중 통과한 칸을 제외한다고 명시한다. 셀 32의 거리 곡선, 셀 28–44의 overlap·discovery 지표는 trajectory sampling과 거리 규약에 종속된 진단이며 전체 실제 이동 경로나 causal mechanism의 대체값이 아니다. notebook 02의 결과는 모델별 단일 대표 재생 및 trajectory 요약이므로 독립적인 다중 학습 seed 일반화 증거가 아니다.

정리 우선순위는 ① 셀 0의 최신 모델 안내를 선택된 `MODEL_LABEL` 기준으로 고치거나 동적으로 표시, ② 저장 실행 스위치와 안전 기본을 일치, ③ 재생 실행과 캐시 재사용을 별도 명시해 실행 전에 출력·쓰기 경로를 요약, ④ 오래된 궤적 지표의 하한·proxy 설명을 유지하고 비교 요약에 재생 seed·checkpoint를 표시하는 것이다.

## 04 모델 종합 벤치마크와 재사용 캐시

셀 0은 전체 33개 학습 시도, 4개 규모 그룹을 종합한다고 설명한다. 셀 56 저장 출력은 모델 폴더 캐시에서 benchmark episode 1,987개를 읽었고 `results/`에서는 2,227개를 읽었으며, 모델별 `episodes.jsonl` 재기록은 0개, 연결 실패 폴더도 없었다고 기록한다. 이 숫자는 서로 다른 읽기 출처 카운트다. 그것을 합산된 고유 에피소드 수라고 해석하지 않으며, 정적 리뷰에서 2,227개의 원시 레코드 전체를 중복 제거해 대조하지 않았다. 셀 58 출력은 빠진 평가 0건이고 `RUN_MISSING_BENCHMARKS=False`로 실행 명령만 확인하는 모드였다. 33개 모델·시도 중 체크포인트 보관 31, 중단/미보관 2라는 기록과 1,987개 benchmark cache 개수는 셀 90의 집계 정의에 적혀 있다.

저장 코드의 benchmark 스위치는 `False`라 기본 흐름에서 `compare_episodes.py` 평가를 실행하지 않는다. 하지만 셀 2·8·12·17·56·86·88 등은 model index/cache, 시각 자료, CSV·이미지·leaderboard를 만드는 코드 경로를 포함한다. 셀 56 저장 출력상 이번 과거 실행은 benchmark cache를 다시 쓰지 않았지만, 이 사실을 향후 실행의 무변경 보증으로 일반화할 수 없다. 이 노트북의 통계·순위표는 cached models, training metrics, benchmark JSONL, snapshot 산출물에 의존한다. 실행 인벤토리에서는 29개 코드 셀이 실행되지 않은 상태로 남았으므로, 저장 output은 일부 섹션·셀에만 존재한다.

05 및 보고서 009와 연결할 때 핵심 한계는 다음과 같다. 보고서 009 및 셀 90은 64-agent 공통 benchmark에서 모든 조건 성공률이 포화된 점, 16-agent 교란 학습 모델이 단일 학습 체크포인트·결정론적 argmax 평가만으로 일반적인 학습 우월성을 입증하지 못하는 점, 기준선·다중 학습 seed의 제한을 기록한다. 셀 90은 `success_rate`, 성공 에피소드만의 `steps_success_median`, 실패를 상한 step으로 포함하는 `steps_median`, 평균 step을 서로 구분한다. 표/그림을 인용할 때 서로 다른 aggregation을 섞지 않아야 한다. 특히 1,987은 공통 benchmark cache 수이지 정책 우월성의 표본 수 또는 모든 조건의 독립 seed 수가 아니다.

정리 우선순위는 ① 열기 전 `REFRESH_CACHE`, benchmark 실행 switch, 캐시·출력 쓰기 경로를 요약, ② 1,987 cache / 2,227 results 읽기 수를 서로 다른 정의로 화면과 문서에서 고정, ③ `best`/`last`, seed, suite, argmax, 성공·실패 포함 규칙을 CSV와 그림 캡션에 자동 동기화, ④ 64-agent 포화 및 단일 학습 seed 한계를 상위 summary에 노출하는 것이다. 현재 저장 output에서 새 벤치마크 작업은 실행하지 않았다.

## 05 목업, 고장 중계, 성분 지도 및 신탁 관문

셀 6은 16-agent C0 seed-7 last checkpoint를 지정하고 `RUN_POLICY_SCENES=True`로 둔다. 셀 8·10·12·14는 hand-built 장면을 실행해 GIF를 저장하는 경로다. 셀 17 이후는 실제 2D 정책으로 지도 장면을 실행하는 경로이며 코드 주석은 장면마다 1–2분이 걸린다고 안내한다. 저장 출력의 GIF 파일명은 `20261022_163310...`부터 `20261022_164231...`까지여서 출력 당시 장면 결과가 존재했음을 보여준다. 그러나 이번 정적 리뷰가 그 장면을 재실행하거나 해당 GIF를 픽셀 기준 검토한 것은 아니다. notebook를 처음부터 실행하면 `RUN_POLICY_SCENES=True` 때문에 목업·실제 정책 재생과 GIF 생성/덮어쓰기가 일어날 수 있으므로 셀 6에서 이를 먼저 끄고, 필요한 정적 출력만 따로 읽어야 한다.

#### 단위 장면과 단일 시드의 실제 정책 목업

셀 12의 relay corridor 장면에서 6 decisions 안에 actuator 조건의 relay-dependent wait/retreat가 `2/3`, shutdown 조건은 `0/0`으로 저장됐다. 셀 14의 relay goal-yield는 actuator 조건에서 4 decisions 뒤 yield 1, reselect 1이 기록됐다. 셀 17의 seed 20000, range 20 정책 목업에서는 rules off가 120 decisions 뒤 coverage 0.92, rules A+B가 110 decisions 뒤 0.95로 표기된다. 이는 설명용 단일 장면/단일 seed의 목업이며, 평균 효과 추정으로 쓰면 안 된다.

#### 통신 성분 내 지도 및 고장 중계 결과

셀 22의 표는 `results/recoverable_loss/20261006_comp_r4/R20_k4A40.jsonl`과 `R20_k4S40.jsonl`에 연결되는 20개 paired 평가 seed의 기록을 요약한다. 셀의 핵심 수치는 `T_union` 즉 생존 로봇 합집합의 coverage 0.95 최초 도달로서, range 20에서 ACTUATOR_FAILED 평균 149.3, SHUTDOWN 평균 165.5, 차이 +16.2 decision [95% interval +6.5,+26.7]이다. Range 40에서는 128.5 대 129.5, 차이 +1.0 [-4.3,+6.0]로 0을 포함한다. 최대 통신 성분 `T_largest`는 별도 추정량으로 range 20에서 +26.6 [+7.0,+45.2]다. 이 표에 64-agent 행은 원시 결과 누락으로 미확인이라고 표시돼 있다.

이 비교의 원인 해석에는 결정적 처치 교란이 있다. ACTUATOR_FAILED는 움직이지 못하지만 센싱·통신·중계를 계속하는 노드다. SHUTDOWN은 통신 그래프에서 제외되고 센싱도 유지하지 않는다. 따라서 +16.2는 현재의 두 처치 조합 간 차이다. 통신 relay 보존만의 효과로 식별되지 않으며, 같은 센싱·같은 위치의 반사실 비교가 이미 수행됐다고 말할 수 없다. 다음 검정은 두 arm에서 센싱과 고정 위치를 동일하게 유지하면서 라디오/연결성만 토글하는 새 radio-only 계측·처치를 구현해야 한다. 이 점은 [[projects/MA-SLAM-Goal-Selection/docs/documents/review/current_research_audit_20261022|현재 연구 증거 감사]]의 후속 검정 문구에서도 바로잡았다.

셀 23의 20261008 coordination 집계는 range 20 fault 조건에서 rules off 153.3 대 170.3(+17.0), A+B r5 131.2 대 138.4(+7.2)로 서로 다른 coordination 조건의 숫자를 보여준다. 이 수치는 20261006 표와 실험 tag/추정량을 섞어서는 안 된다. 노트북은 같은 16-agent checkpoint를 기준으로 하지만 평가 seed 20개는 학습 seed 20개가 아니다. 원시 로그 각각의 값은 `results/coordination/20261008_coord/R20_k4A40_off.jsonl`, `R20_k4S40_off.jsonl`, `R20_k4A40_AB_r5_d0.jsonl`, `R20_k4S40_AB_r5_d0.jsonl`에서 짝지어야 한다. 본 리뷰는 bootstrap 신뢰구간을 새로 산출하지 않았다.

#### 목표 신탁 P0와 양자 방향의 경계

셀 32–33의 `20261012_p0`에서 `goal_oracle=True`는 지도 합집합을 그대로 둔 채 목표 좌표만 즉시 공유하는 특정 oracle 처치다. 규칙 AB r5, range 20, 20 evaluation seeds에서 현재 `T_union=108.7`, 목표 oracle `107.7`, paired 개선 `U=+1.0` decision [-0.1,+2.7], 0.9%다. 사전 gate는 10% 개선(약 10.9 decisions) 이상이었고 interval은 0을 포함하므로 회피형 중복 목표 조율에 대한 이 지정된 가설은 FOLD됐다. 원시 파일은 `results/oracle_gate/20261012_p0/R20_N16_AB_r5_d0.jsonl` 및 `R20o_N16_AB_r5_d0.jsonl`이다. 다른 조건 raw paths와 변형은 같은 폴더에 남아 있다.

이 FOLD는 목표 좌표를 즉시 공유하는 이 특정 회피형 조율 기제의 실패 판정이다. 이는 가능한 모든 성분 간 상관 정책의 성능 상한이 아니고, 모든 quantum correlation strategy가 무효라는 증명도 아니다. 셀 48의 Stage R 이동형 짝 rendezvous는 20 seeds에서 R2 평균 개선 -18.8 [-30.3,-7.8], rendezvous 이동 575 robot-decisions, `stale_blocked` 87.8로 오히려 손해를 기록한다. 따라서 오래된 10월 12일 계획을 근거로 양자 연속 실험을 권하지 않는다.

기존 [[../../research/proposal/261012_entanglement_assisted_coordination|얽힘 기반 조율 제안]]은 이미 승인·보존된 별도 연구 방향이다. 이 리뷰는 그 제안을 대체하거나 취소하지 않는다. 현재 IoT-J 경로의 가장 강한 재현 가능한 주장 후보는 제한된 2D 성분 지도 조건에서의 고전적 고장-연결성/relay 가설이지만, sensing confound 때문에 relay-only의 causal claim은 아직 성립하지 않는다. quantum extension은 별도 제안으로 유지하되 채택 여부와 새 실험은 미결정이다. IoT 장치, 라디오 손실·지연·전력, 패킷 크기·재전송, 실제 현장 네트워크 데이터가 이 노트북에 없어 현장 IoT 성능 주장을 할 수 없다.

## 종합 판정과 정리 순서

이 노트북 묶음은 2D IPPO 학습·분석·비교, 그리고 성분지도/조율의 역사적 근거를 보존한 유용한 탐색 기록이다. 모든 핵심 숫자는 source와 saved text output, raw path를 구별해 인용하면 추적 가능하다. 정적 내보내기만으로 현 실행 상태·산출물의 신선도·재현성까지 검증되지는 않는다. 특히 01·02의 안전 기본과 저장 값 불일치, 05의 목업 실행 켬, 04의 cache/write 경로는 재실행 전 확인이 필요하다.

우선 정리할 작업은 다음과 같다.

1. 01의 `DRY_RUN`을 기본 안내와 일치시키고, 실행 시 체크포인트 백업 목적지·대상·덮어쓰기 경고를 실제 실행 셀 가까이에 둔다.
2. 02의 stale Large-4 설명을 16-agent 선택과 분리·동기화하고, 저장 산출물 재사용과 새 episode 재생을 실행 경로에서 분리한다.
3. 04에서 benchmark cache count와 source count의 의미를 명확히 표기하고, 캐시 갱신/파일 쓰기 지점을 실행 전 요약한다.
4. 05의 `RUN_POLICY_SCENES`를 안전 기본 `False`로 설정하고, 재생과 raw table 요약을 별도 셀로 나눈다. radio-only same-sensing 개입은 제안으로 표시하고 현재 결과와 분리한다.
5. 05의 oracle FOLD 및 rendezvous 손실을 그대로 보존하고, 가능한 quantum correlation 전체를 상한으로 배제한다는 식의 확장 해석을 금지한다. IoT-J의 classical evidence route와 quantum 제안의 관계는 결정 전까지 병렬·미결정으로 표시한다.

이번 확인에서 실제 재계산하지 않은 항목은 04의 benchmark JSONL 1,987개 전체, 007–009의 전체 cross-evaluation 원시 묶음, `20261008_coord` 표 전체의 bootstrap interval, PNG/GIF 픽셀 검수다. 05의 20261006 headline pair raw schema와 대표 행을 확인했으나, 이 노트북 리뷰에서 모든 raw 파일을 전수 집계하지 않았다. 별도로 01·02·04의 모든 셀 본문·저장 텍스트 출력을 정적 내보내기에서 탐색했지만 저장된 코드의 동작을 실행으로 증명하지 않았다. 이번 작업에서는 학습, 평가, simulation, notebook execution을 하지 않았다.

## 관련 자료

- [[../../research/report/007_LARGE64_C0_RESULT_AND_LARGE4_GOAL_DITHERING|Report 007]]
- [[../../research/report/008_QUEUE_REPLAN_C0_SEED_MESH_AND_FAULT_COMBINATIONS|Report 008]]
- [[../../research/report/009_LARGE64_COMMON_BENCHMARK_AND_LARGE16_FAULT_TRAINING|Report 009]]
- [[../../research/spec/001_PROJECT_SCOPE|프로젝트 범위]]
- [[../../research/decision/DECISIONS|결정 기록]]
- [[../../vendor/THIRD_PARTY_ENVIRONMENT|외부 환경 출처·범위]]
- [[projects/MA-SLAM-Goal-Selection/docs/documents/review/current_research_audit_20261022|IoT-J 현재 연구 증거 감사]]
- [[../../research/proposal/261012_entanglement_assisted_coordination|얽힘 기반 조율 제안]]
- 정적 인벤토리: `evidence_20261022/notebook_inventory.json`
- 정적 내보내기: `evidence_20261022/01_train_2d_ippo_static.md`, `02_analyze_visualize_static.md`, `04_benchmark_models_static.md`, `05_simul_mockup_static.md`
