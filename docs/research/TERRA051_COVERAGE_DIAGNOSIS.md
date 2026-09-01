# TERRA-051 coverage 재분석 및 개선 방향

## 1. 결론

TERRA-051의 held-out 최종 coverage 평균 `0.58218`은 95% 탐사 완료 기준과 비교하면 낮다.
그러나 현재 결과만으로 **학습 정책이 낮은 coverage의 주원인이라고 결론낼 수 없다.** 이 실행은
각 scenario에서 고수준 결정을 두 번만 수행하고, 각 결정의 물리 실행 budget도 8초로 제한한
qualification protocol이다. 검증 episode는 이미 평균 `0.52680` coverage에서 시작하고 16초
nominal budget 동안 평균 `0.05537`만 추가하여 `0.58218`에 도달했다.

우선순위가 높은 원인은 다음과 같다.

1. `full training`은 scenario 수(240/60)는 full이지만 episode 길이는 두 decision뿐이다.
   탐사 완료율을 판단하는 long-horizon protocol이 아니다.
2. training scenario가 `compact -> medium -> dispersed` 순서로 배치되어 있다. 초기 coverage가
   높은 stratum이 뒤에 있으므로 기존 learning curve의 상승은 학습과 spawn 난이도가 혼합됐다.
3. held-out에서 29.0%의 robot-decision이 IDLE이고 7/120 decision은 전 로봇 IDLE이라 coverage
   증가가 정확히 0이었다.
4. 평균 team travel은 3.316 m로 nominal 직진 속도·시간 상한 18.4 m의 18.0%, 실제 active
   robot speed-time 상한의 25.2%였다. 113개 비-all-IDLE decision 모두 121 control interval을
   소진했으며 조기 `arrived` 종료는 기록되지 않았다.
5. reward는 전체 belief의 known-free area 증가를 사용하지만 coverage는 reachable component의
   FREE cell만 센다. held-out reward는 coverage numerator 증가 면적보다 평균 0.565 m²(4.38%) 컸다.
6. 465/465 update가 gradient clip에 걸렸고 마지막 20개 loss 평균(81.37)이 첫 20개(54.10)보다
   높다. 최적화가 안정적으로 수렴했다는 증거가 없다.

따라서 다음 구현은 새 알고리즘보다 먼저 **long-horizon 측정 protocol 분리**, **stratum
interleaving**, **option/candidate 이동 budget 정합**, **reward-coverage 정합** 순으로 한 변경씩
검증하는 것이 타당하다.

## 2. 분석 범위와 데이터

새 training, evaluation, simulation, rollout은 실행하지 않았다. 아래 persisted trace만 읽었다.

| 구분 | 원본 | 레코드 수 |
|---|---|---:|
| training episode | `runs/active_exploration/isaac3d_joint_q_full_training/TERRA-051_20260825-120000KST/training_episodes.jsonl` | 240 |
| training decision | 같은 run의 `training_decisions.jsonl` | 480 |
| optimizer update | 같은 run의 `updates.jsonl` | 465 |
| held-out episode | `results/active_exploration/isaac3d_joint_q_full_validation/TERRA-051_20260825-120000KST/validation_episodes.jsonl` | 60 |
| held-out decision | 같은 validation의 `validation_decisions.jsonl` | 120 |
| spawn registry | `isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v2.json` | train 240 / validation 60 |

표준 `analyze_logs.py`는 `metrics.csv`와 legacy `.log`만 검색한다
(`analyze_logs.py:70-92`, `307-312`). TERRA-051은 JSONL schema라 표준 분석기가 입력을 찾지
못했다. 따라서 task raw evidence에 전용 read-only 집계기를 두고 독립 PowerShell 집계로 핵심
수치를 교차 확인했다.

## 3. metric 및 실행 contract

직접 확인된 구현 사실은 다음과 같다.

- coverage는 `(belief == FREE) & reachable_mask`의 cell 수를 reachable mask 22,268 cell로 나눈
  값이다 (`occupancy_projection.py:225-238`). cell 0.1 m이므로 denominator는 222.68 m²다.
- reward 입력인 `known_free_area_m2`는 reachable mask가 아니라 전체 occupancy belief의 FREE
  cell을 센다 (`occupancy_projection.py:227`, `232`). runner는 그 area delta를 team reward로
  사용한다 (`run_isaac3d_joint_q_full_training.py:441-448`).
- protocol은 scenario당 decision 두 개다 (`full_protocol.py:29-44`). asset contract는 decision
  limit 2와 option timeout 8초를 qualification 조건으로 강제한다 (`asset_contract.py:91-105`,
  `177-178`).
- candidate path cost는 최대 18 m까지 valid다 (`candidate_provider.py:228-251`). 반면 한 option의
  이상적 직진 상한은 LoCoBot 2.4 m, Stretch 2.0 m다.
- follower는 heading error가 90도보다 크면 linear velocity를 0으로 만든다
  (`goal_follower.py:103-124`). runner는 최대 option tick을 모두 소진하거나 모든 robot status가
  terminal일 때만 option loop를 끝낸다 (`run_isaac3d_joint_q_full_training.py:388-421`).
- canonical success threshold는 0.95다 (`shared_spec.py:45-52`, immutable vendor
  `environment/rrt_marl/marl_explore/config.py:134`). TERRA-051 runner는 이 threshold에 의한
  episode 종료를 사용하지 않고 고정 두 decision을 수행한다.

## 4. coverage 재집계

### 4.1 전체 요약

| 지표 | training | held-out validation |
|---|---:|---:|
| episode | 240 | 60 |
| 초기 coverage 평균 | 0.52170 | 0.52680 |
| 최종 coverage 평균 | 0.58140 | 0.58218 |
| coverage 증가 평균 | +0.05970 | +0.05537 |
| reachable 증가 면적 | 13.294 m² | 12.331 m² |
| recorded reward | 14.068 m² | 12.896 m² |
| team travel 평균 | 2.986 m | 3.316 m |
| IDLE 비율 | 35.68% | 28.96% |
| 전 로봇 IDLE decision | 23 / 480 | 7 / 120 |
| nominal motion 상한 사용률 | 16.23% | 18.02% |
| active speed-time 상한 사용률 | 25.12% | 25.25% |

Held-out final coverage 분포는 Q25 `0.51738`, median `0.57803`, Q75 `0.64857`, min
`0.24856`, max `0.79828`이다. 60개 모두 0.8 미만이고 95% success에 도달한 episode는 없다.
12개는 0.5 미만, 36개는 0.6 미만이다.

### 4.2 최종값은 초기 spawn을 주로 반영한다

Held-out에서 초기와 최종 coverage의 Pearson 상관은 `0.9586`이다. 초기와 gain의 상관은
`0.2797`에 불과하다. 즉 최종 coverage 하나로 정책을 비교하면 spawn geometry의 영향을 크게
받는다.

| held-out stratum | n | 초기 coverage | 최종 coverage | 증가 | team travel |
|---|---:|---:|---:|---:|---:|
| compact | 20 | 0.46474 | 0.50910 | +0.04436 | 3.490 m |
| medium | 20 | 0.53489 | 0.60166 | +0.06678 | 3.826 m |
| dispersed | 20 | 0.58078 | 0.63577 | +0.05499 | 2.632 m |

compact가 더 많이 이동했어도 dispersed보다 최종 coverage가 낮다. 개선/비교 지표는 최소한
`initial`, `delta`, `final`, `coverage-time AUC`를 stratum별로 함께 보고해야 한다.

### 4.3 기존 learning curve는 stratum 순서와 confounded 상태다

registry 순서는 training `TR000-079 compact`, `TR080-159 medium`, `TR160-239 dispersed`이고
validation도 20개씩 같은 block 순서다. training 첫 20개와 마지막 20개를 비교하면 최종
coverage는 `0.51680 -> 0.67856`으로 0.16176 증가한다. 하지만 이 차이 중:

- 초기 coverage 차이: `+0.13482` — 최종 차이의 83.35%
- 실제 coverage gain 차이: `+0.02694` — 최종 차이의 16.65%

더구나 stratum 내부 첫/마지막 20개 gain은 compact `0.04893 -> 0.03815`, medium
`0.06400 -> 0.05999`, dispersed `0.07016 -> 0.07587`이다. 세 stratum 모두에서 일관된 향상은
관찰되지 않는다. 따라서 기존 전체 curve의 상승을 순수 학습 성과로 해석할 수 없다.

### 4.4 두 번째 decision의 marginal gain이 급감한다

| held-out decision index | 평균 coverage 증가 | 평균 reward |
|---|---:|---:|
| 0 | +0.04045 (4.04 pp) | 9.441 m² |
| 1 | +0.01493 (1.49 pp) | 3.455 m² |

두 번째 decision은 첫 번째의 약 36.9% gain만 낸다. 이는 단순히 decision 수만 늘리면 선형으로
coverage가 증가하지 않음을 뜻한다. long-horizon protocol에는 후보 refresh, overlap 감소,
goal/option budget 정합과 coverage-time curve가 함께 필요하다.

## 5. 병목별 판정

| 우선순위 | 병목 | 직접 증거 | 판정 |
|---:|---|---|---|
| 1 | episode horizon | 2 decisions × 8 s; held-out gain +5.54 pp; max final 0.798 | 현재 값은 탐사 완료 성능이 아니라 16초 초기 탐색 성능이다 |
| 2 | scenario ordering | stratum이 block 순서; curve 차이의 83.35%가 초기 coverage 차이 | 학습 curve 해석과 epsilon schedule이 spawn 난이도와 confounded 됐다 |
| 3 | option/candidate budget | path cost 최대 18 m 대 option 직진 상한 2.0--2.4 m; 모든 비-all-IDLE decision이 121 tick 소진 | 후보 도달 가능 범위와 물리 option budget이 맞지 않는다 |
| 4 | IDLE | held-out 139/480 robot-decisions, 7 all-IDLE decisions; all-IDLE gain 0 | 일부 budget이 명시적으로 소모되지 않는다. 단, valid candidate/Q margin trace가 없어 원인은 미확정이다 |
| 5 | reward alignment | held-out reward가 reachable gain보다 평균 0.565 m², 4.38% 큼 | 최적화 target과 평가 numerator가 완전히 같지 않다 |
| 6 | optimizer pressure | clip 465/465; raw norm 평균 306.70 대 clip 10; last-20 loss 81.37 | 수렴 증거가 없고 reward scaling/loss/LR 재검토가 필요하다 |
| 7 | candidate overlap | exact matching은 동일 candidate 중복만 금지; 인접 candidate sensor footprint overlap은 trace에 없음 | 가능성은 있으나 현재 artifact로 정량 판정 불가 |

이동량과 coverage gain의 held-out Pearson 상관은 `0.0944`, Spearman은 `-0.1206`이다. 단순히
속도를 올리거나 이동 거리만 늘리는 것은 충분한 개선책이 아니다. 어디로 이동하는지와 센서
footprint 중복이 함께 개선돼야 한다.

## 6. 권장 후속 단계

연구 규칙에 따라 아래를 각각 독립 task로 수행한다.

### 단계 A — 측정 protocol 정상화

기존 2×8초 qualification은 그대로 보존하고, 별도 long-horizon evaluation protocol을 만든다.
권장 최소 기록은 decision별 physical time, initial/delta/final coverage, coverage-time AUC,
time-to-0.80/0.90/0.95, team travel, IDLE, collision, valid candidate count다. 종료는 0.95 도달 또는
고정 physical time budget으로 정의한다.

Acceptance: 동일 checkpoint와 동일 held-out spawn에서 heuristic exact matching, vendor
autoregressive baseline, random, learned policy를 같은 physical-time budget으로 비교할 수 있어야
한다. 현재는 corrected 3D 동일-budget baseline이 없어 정책 우열을 판정할 수 없다.

### 단계 B — training 순서 교정

train/validation split 자체는 바꾸지 않고 training 240개를 deterministic seeded
compact/medium/dispersed round-robin으로 interleave한다. epsilon decay와 optimizer update가 한
stratum block에 고정되지 않게 한다. 결과는 stratum macro-average와 전체 micro-average를 모두
기록한다.

Acceptance: 각 연속 3개 scenario에 세 stratum이 하나씩 존재하고 재현 seed/hash가 고정되며,
held-out registry는 불변이어야 한다.

### 단계 C — option/candidate budget 정합

둘 중 하나만 먼저 시험한다.

1. 8초 option을 유지한다면 candidate max path cost를 robot별 물리 이동 budget에 맞게 줄인다.
2. 18 m candidate horizon을 유지한다면 option timeout/decision horizon을 늘리고 중간 replanning을
   명시한다.

Acceptance: non-IDLE option의 arrived/timeout/blocked 비율, path progress ratio, 실제/계획 path
비율을 trace에 남긴다. 현재 `option_status=active`로 loop가 끝나는 telemetry도 terminal reason을
정확히 기록하도록 별도 점검한다.

### 단계 D — reward와 coverage 정합 및 scale 안정화

reward numerator를 `reachable FREE cell delta × cell²`로 바꾸고, 비교 실험에서는 raw m²와
정규화 reward를 모두 로그로 남긴다. 그 다음 Huber loss 또는 lower learning rate 중 하나만
시험한다. clip을 단순히 높이는 것은 첫 선택으로 권장하지 않는다.

Acceptance: episode reward와 reachable coverage gain area의 차이가 부동소수점 tolerance 내 0,
clip-hit ratio가 100%보다 낮고 held-out delta coverage가 악화되지 않아야 한다.

### 단계 E — IDLE 및 overlap-aware algorithm

먼저 decision trace에 per-robot valid candidate count, best-candidate Q, IDLE Q, Q margin, selected
path cost, predicted information gain을 기록한다. valid candidate가 있는데 IDLE한 경우만 구분한
후 opportunity-cost penalty나 auxiliary loss를 시험한다. 이후 distinct하지만 가까운 후보들의
sensor footprint overlap을 고려하는 joint utility/graph model을 새 알고리즘 비교군으로 추가한다.

## 7. 이번 분석으로 할 수 없는 결론

- corrected Isaac 3D 동일-budget heuristic/random/autoregressive 결과가 없으므로 learned policy가
  baseline보다 낫거나 나쁘다고 말할 수 없다.
- persisted decision trace에 valid candidate count, path cost, Q margin, terminal reason이 없어
  IDLE의 원인을 candidate 부재와 learned preference로 분리할 수 없다.
- 두 decision 결과만으로 8/16 decision 또는 120초 coverage를 외삽할 수 없다.
- optimizer clip pressure와 낮은 coverage 사이의 인과관계는 아직 검증되지 않았다.

## 8. 산출물

- 재현 가능한 집계:
  `docs/research/logs/raw/TASK-TERRA-054_coverage-diagnosis_20260825-131546+0900/coverage_diagnosis.json`
- stratum CSV:
  `docs/research/logs/raw/TASK-TERRA-054_coverage-diagnosis_20260825-131546+0900/coverage_by_stratum.csv`
- 진단 그림:
  `results/active_exploration/isaac3d_coverage_analysis/TERRA-054_20260825-131546KST/coverage_diagnosis.png`
- 원래 TERRA-051 curve:
  `results/active_exploration/isaac3d_joint_q_full_validation/TERRA-051_20260825-120000KST/figures/training_learning_curves.png`
  및 `held_out_validation.png`

이번 task는 분석과 문서화만 수행했으며 runtime, map, robot model/appearance, checkpoint,
training/validation trace 및 `environment/**`를 변경하지 않았다.
