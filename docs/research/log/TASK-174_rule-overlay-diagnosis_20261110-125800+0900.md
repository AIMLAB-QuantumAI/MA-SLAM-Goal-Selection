# TASK-174 학습 후 조율 규칙 사후 오버레이 진단

**PASS — 규칙 A+B를 사후 적용해 결정당 충돌을 15.59회에서 0.00회로 줄였고 결정 수는 220.0회에서 134.7회가 됐다(`ensemble_ucb` 3시드 평균). `mean_only`는 19.29→0.00회, 201.7→139.3회다. 탐색률은 두 체크포인트 모두 그대로다(0.9520→0.9516, 0.9513→0.9533).** 규칙을 끈 오버레이 조건이 공식 벤치마크 수치를 소수점까지 재현했으므로 이 비교는 오버레이 구성 오류가 아니다. 다만 규칙 B의 "충돌 0"은 상당 부분 정의상의 결과이며(§6.1), 결정 수는 여전히 비학습 `local_frontier`(51.0회)의 2.6~2.7배다.

실제 저장소는 `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`이다. Orca 작업트리에는 이 프로젝트가 없어 조정자 승인에 따라 실제 저장소에서 작업했다. 기존 미커밋 변경(`train.py`, `sim2d/training_exploration.py`, `tests/`, 노트북 등)은 전부 보존했다. `git add`/`commit`/`push`는 실행하지 않았다.

## 1. 목적과 단일 변수

2026-11-09 학습 시점 탐색 메커니즘 비교(TASK-169~173)에서 `mean_only`와 `ensemble_ucb`는 공식 벤치마크 탐색률이 각각 0.9513, 0.9520으로 비학습 `local_frontier` 기준선(0.9534)을 거의 따라잡았지만, 결정당 거부된 이동(이하 결정당 충돌)은 15.59~19.29회 대 1.69회로 9~11배 많았다(과제 요청서의 "약 15.6 대 약 1.5"는 근사값이며, 공식 `results.jsonl`에서 다시 계산한 값은 총 거부 이동을 총 결정 수로 나눈 15.59·19.29 대 1.69다). 가설은 "목표 선택 판단은 따라잡았지만 16대가 서로 길을 막지 않게 조율하는 능력이 부족하다"는 것이다.

이 작업은 학습을 다시 하지 않고, 이미 동결된 `best` 체크포인트에 `sim2d/coordination.py`의 규칙 A(목표 양보)와 규칙 B(통로 우선권)를 **사후 오버레이**로 적용해 그 가설을 검증한다. 단일 변수는 조율 규칙의 on/off이며, 체크포인트·지도·시드·추론 방식(actor-only greedy argmax)은 공식 벤치마크와 동일하게 고정했다.

학습 경로는 건드리지 않았다. `train.py`, `sim2d/training_exploration.py`, `sim2d/research_environments.py`의 `make_variant_env`, `env.py`, `model.py`, `sim2d/coordination.py`, 노트북, 기존 `runs/`·`results/`는 읽기 전용으로만 사용했다. 새로 추가한 파일은 구동기 `scripts/task174_rule_overlay.py`, 집계기 `scripts/task174_summarize.py`, 본 보고서, 그리고 `results/active_exploration/posttraining/TASK174_rule_overlay_20261110T035855/` 아래의 증거뿐이다.

## 2. 오버레이 구성 방법

### 2.1 TASK-163이 지적한 instant 우회를 피한 방법

선례인 `notebooks/08_simul_mockup.ipynb`의 `nb08-sec4-rules-code` 셀은 `CoordinatedEnv(...)` 생성자에 `delivery_mode`와 `transport_config`를 전달하지 않는다. `sim2d/coordination.py:112-113`의 자식 생성자가 kwargs를 그대로 부모로 넘기므로 `sim2d/component_maps.py:120-121`의 기본값 `instant`가 적용되고, producer 설정이 `transport`여도 그 함수 안의 환경은 instant가 된다(`docs/research/log/TASK-163_network-profile-tick-audit_20261106-232530+0900.md` §8). 그 셀은 통신 반경도 의도적으로 20칸으로 좁힌다.

이번 작업은 두 조건을 모두 유지해야 공식 벤치마크와 비교할 수 있으므로, 생성 인자를 손으로 다시 쓰지 않고 **`train.make_env`가 만든 공식 환경에서 인자 dict를 그대로 빌려왔다**. `train.py:493-494`가 `env_variant='component'`이고 `delivery_mode='transport'`일 때 `delivery_mode`와 해결된 `TransportConfig`를 kwargs에 넣어 주며, 그 dict는 `sim2d/external_maps.py:195`에서 `EpisodeMapEnv._kwargs`로 보존된다.

```python
# scripts/task174_rule_overlay.py
official = train.make_env(cfg, evaluation=True)      # 공식 EpisodeMapEnv(component)
borrowed = dict(official._kwargs)                    # delivery_mode='transport' + TransportConfig 포함
meters = dict(comm_range_m=official._comm_range_m, allow_inferred=official._allow_inferred,
              sensor_range_m=official._sensor_range_m, travel_distance_m=official._travel_distance_m)
official.close()

env = OverlayEpisodeMapEnv(cfg.map_manifest, 'validation', borrowed, variant='component',
                           coordination=CoordinationConfig(**CONDITIONS[condition]), **meters)
```

### 2.2 미터→셀 단위 변환을 유지한 방법

`OverlayEpisodeMapEnv`는 `sim2d/external_maps.py:173-269`의 `EpisodeMapEnv`를 상속하고 `_construct` 한 곳만 바꾼다. `make_variant_env`(`ComponentMapEnv`를 만드는 자리) 대신 `CoordinatedEnv`를 만들고, 그 앞의 `map_environment_kwargs` 호출은 상속받은 코드 그대로다.

```python
def _construct(self, record):
    from sim2d.research_environments import map_environment_kwargs
    loaded = load_external_map(record['path'], expected_sha256=record['sha256'], metadata=record,
                               spawn_clearance_cells=self._plan['spawn_clearance_cells'])
    kwargs = map_environment_kwargs(self._kwargs, loaded.metadata, self._comm_range_m,
                                    allow_inferred=self._allow_inferred, sensor_range_m=self._sensor_range_m,
                                    travel_distance_m=self._travel_distance_m)
    result = CoordinatedEnv(map_source=loaded, coordination=self._coordination, **kwargs)
    result.reselect_fn = self._reselect_fn
    ...
```

따라서 `comm_range_m=20.0`→`comm_range=50.0`셀, `sensor_range_m=6.0`→`lidar_radius=15`셀, `travel_distance_m=2.0`→`max_travel_per_decision=5`셀 변환(`sim2d/research_environments.py:53-75`)이 공식 경로와 같은 코드로 적용된다. 지도 선택(`seed % len(records)`)과 스폰 시드 스트림(`sim2d/external_maps.py:227-240`)도 상속 코드이므로 시드별 지도와 스폰이 공식 벤치마크와 같다.

실행 중 실제 값은 매 에피소드 `identity.json`의 `runtime_probe`에 기록했고, 같은 `cfg`로 만든 공식 `ComponentMapEnv`의 값은 `official_env_probe`에 함께 남겼다.

| 항목 | 공식 `ComponentMapEnv` | 오버레이 `CoordinatedEnv` |
|---|---|---|
| `delivery_mode` | `transport` | `transport` |
| `lidar_radius` | 15셀 | 15셀 |
| `max_travel_per_decision` | 5셀 | 5셀 |
| `comm_config.comm_range` | 50.0셀 | 50.0셀 |
| seed 20000 지도 | `synthetic_logistics__n016_b21000` | 동일 |
| seed 20000 스폰 시드 | 1635134918 | 1635134918 |

`transport`가 실제로 동작하는지도 확인했다. seed 20000 `off_legacy`의 종료 시점 `transport` 지표는 `bytes_generated=240087`, `bytes_delivered_unique=233728`, `radio_active_ticks=3.73`으로 비어 있지 않다(instant면 빈 dict).

### 2.3 추론 방식과 규칙 A의 재선택 정책

주 결정은 공식 벤치마크와 같은 actor-only greedy argmax(`episode_runtime.trained_actions(..., stochastic=False)`)다. TASK-165~168의 추론 패치(softmax 온도, 신뢰도 하이브리드 등)는 섞지 않았다.

규칙 A가 발동해 한 로봇이 목표를 포기하면 `CoordinatedEnv`는 새 목표를 골라야 한다(`sim2d/coordination.py:193-228`). `reselect_fn`을 비워 두면 손으로 쓴 정보 이득 휴리스틱이 쓰이는데, 그것은 `local_frontier` 기준선과 비슷한 성격이라 "규칙이 좋아서 개선됐다"와 "대체 휴리스틱이 좋아서 개선됐다"가 섞인다. 05번 선례(`nb08-sec4-rules-code` 포함)는 이 자리를 비워 둔 상태였다. 이번에는 혼입을 막기 위해 **같은 학습 정책의 greedy argmax를 제한된 마스크 위에서 다시 호출**하도록 `reselect_fn`을 연결했다. 그래서 모든 조건에서 모든 목표는 체크포인트가 고른 것이다.

### 2.4 조율 조건 5가지

과제가 요구한 4조건에 대조군 하나를 추가했다. 규칙을 켜면 `CoordinatedEnv`는 미세 이동 루프 자체를 바꾸기 때문이다(`sim2d/coordination.py:31-34, 422-425, 439-512`). 기본 루프는 이전 미세 이동이 막혔든 아니든 `path[micro+1]`을 제안해 막힌 로봇이 경로를 뛰어넘지만, 조율 루프는 경로 포인터를 두고 한 칸씩만 전진하고 경로를 벗어나면 다시 계획한다. `legacy_motion=True`는 규칙이 모두 꺼졌을 때 기본 루프를 그대로 쓴다.

| 조건 | `CoordinationConfig` | 역할 |
|---|---|---|
| `off_legacy` | `goal_yield=False, passage_priority=False, legacy_motion=True` | 공식 벤치마크 재현 확인(= `ComponentMapEnv`) |
| `off` | `goal_yield=False, passage_priority=False` | 규칙 효과를 이동 루프 변경과 분리하는 대조군 |
| `rule_a` | `goal_yield=True, passage_priority=False, yield_radius=5.0` | 규칙 A 단독 |
| `rule_b` | `goal_yield=False, passage_priority=True` | 규칙 B 단독 |
| `rule_ab` | `goal_yield=True, passage_priority=True, yield_radius=5.0` | 규칙 A+B |

`yield_radius=5.0`은 05번 20시드 측정에서 양보 문턱 최적값으로 기록된 값이다(`docs/documents/evidence_package/evidence_20261022/05_simul_mockup_static.md`, "양보 문턱 반경은 5칸이 최적이다"). 다른 기본값(`lookahead=3`, `corridor_horizon=15`, `max_reselect=2`, `safety_distance=0`)은 `CoordinationConfig` 기본값 그대로다.

대상 체크포인트는 `ensemble_ucb`(producer `runs/active_exploration/iotj_training/20261109_174744_ca8dc52badef`, SHA-256 `303b8725...`)와 `mean_only`(producer `20261109_152936_b158143f2096`) 두 개의 `best`다. 지도·시드는 공식 벤치마크와 같은 validation 3종, seed 20000/20001/20002이며 `max_steps`는 producer 한도인 1200이다.

## 3. 규칙을 끈 조건의 공식 벤치마크 재현 확인

`off_legacy` 조건은 공식 벤치마크 수치를 **전 항목에서 똑같이** 재현했다. 시드별 결정 수·탐색률·거부된 이동이 모두 일치한다.

| 체크포인트 | 출처 | 탐색률 | 결정 수 | 보상 | 거부된 이동 |
|---|---|---|---|---|---|
| `ensemble_ucb` | 공식 `20261109T134827_...` | 0.9520476590 | 220.000 | 99.376 | 3429.333 |
| `ensemble_ucb` | 오버레이 `off_legacy` | 0.9520476590 | 220.000 | 99.376 | 3429.333 |
| `mean_only` | 공식 `20261109T133412_...` | 0.9512580717 | 201.667 | 91.382 | 3890.333 |
| `mean_only` | 오버레이 `off_legacy` | 0.9512580717 | 201.667 | 91.382 | 3890.333 |

시드별로도 같다. `ensemble_ucb`는 (203, 237, 220)결정과 (2579, 4482, 3227)회 거부, `mean_only`는 (126, 252, 227)결정과 (1050, 7062, 3559)회 거부로 공식 `results.jsonl`과 일치한다. 지도도 공식과 같은 `synthetic_logistics / synthetic_office / synthetic_factory __n016_b21000`이고 스폰 시드도 같다. 따라서 아래의 차이는 오버레이 구성(통신 방식·단위 변환·추론 방식)이 아니라 조율 규칙에서 온 것이다.

## 4. 네 조율 조건 비교 (3시드 평균)

`결정당 충돌(pooled)`은 3시드의 총 거부 이동을 총 결정 수로 나눈 값이고 `(mean)`은 에피소드별 비율의 평균이다. 공식 벤치마크 행과 비학습 기준선을 참조로 함께 둔다.

| 실행 | 탐색률 | 결정 수 | 보상 | 거부된 이동 | 결정당 충돌(pooled) | 결정당 충돌(mean) | 목표 달성 |
|---|---|---|---|---|---|---|---|
| 공식 `none` | 0.8909 | 562.3 | -340.9 | 11816.3 | 21.01 | 18.65 | 2/3 |
| 공식 `mean_only` | 0.9513 | 201.7 | 91.4 | 3890.3 | 19.29 | 17.35 | 3/3 |
| 공식 `ensemble_ucb` | 0.9520 | 220.0 | 99.4 | 3429.3 | 15.59 | 15.43 | 3/3 |
| 공식 `random_tilt` | 0.8017 | 1200.0 | -1046.4 | 29254.3 | 24.38 | 24.38 | 0/3 |
| 공식 `local_frontier`(비학습) | 0.9534 | 51.0 | 246.3 | 86.0 | 1.69 | 1.69 | 3/3 |
| `ensemble_ucb` / `off_legacy` | 0.9520 | 220.0 | 99.4 | 3429.3 | 15.59 | 15.43 | 3/3 |
| `ensemble_ucb` / `off` | 0.8519 | 885.0 | -1485.8 | 42512.0 | 48.04 | 43.28 | 1/3 |
| `ensemble_ucb` / `rule_a` | 0.9522 | 146.0 | 204.4 | 576.3 | 3.95 | 3.73 | 3/3 |
| `ensemble_ucb` / `rule_b` | 0.9521 | 169.7 | 201.3 | 0.0 | 0.00 | 0.00 | 3/3 |
| `ensemble_ucb` / `rule_ab` | 0.9516 | 134.7 | 233.4 | 0.0 | 0.00 | 0.00 | 3/3 |
| `mean_only` / `off_legacy` | 0.9513 | 201.7 | 91.4 | 3890.3 | 19.29 | 17.35 | 3/3 |
| `mean_only` / `off` | 0.9346 | 569.0 | -949.1 | 32853.0 | 57.74 | 43.56 | 2/3 |
| `mean_only` / `rule_a` | 0.9530 | 142.3 | 228.2 | 187.7 | 1.32 | 1.34 | 3/3 |
| `mean_only` / `rule_b` | 0.9513 | 156.3 | 201.1 | 0.0 | 0.00 | 0.00 | 3/3 |
| `mean_only` / `rule_ab` | 0.9533 | 139.3 | 236.6 | 0.0 | 0.00 | 0.00 | 3/3 |

읽는 법 세 가지.

- **규칙은 결정당 충돌과 결정 수를 동시에 줄인다.** `rule_ab`는 두 체크포인트에서 결정당 충돌을 0으로, 결정 수를 각각 220.0→134.7(38.8% 감소), 201.7→139.3(30.9% 감소)으로 줄이면서 탐색률을 유지했다. 보상은 99.4→233.4, 91.4→236.6이다(거부된 이동의 벌점이 사라진 몫이 크다).
- **규칙 A 단독은 셀 예약 없이도 충돌을 거의 없앤다.** `rule_a`는 칸을 예약하지 않으므로 중앙 해결기가 여전히 이동을 거부할 수 있는데도 결정당 충돌이 `mean_only` 1.32회, `ensemble_ucb` 3.95회로 떨어졌다. `mean_only`의 1.32회는 비학습 기준선의 1.69회보다 낮다. 목표 중복 제거만으로도 충돌의 대부분이 사라진다.
- **이동 루프만 바꾸면 크게 나빠진다.** 규칙을 모두 끈 채 조율 이동 루프만 쓴 `off`는 결정당 충돌이 48.04·57.74회로 공식보다 3배 늘고 6에피소드 중 3개가 1200결정에서 잘렸다(탐색률 0.7384~0.8989). 한 칸씩만 전진하는 루프에서는 막힌 로봇이 같은 칸을 계속 제안해 교착되기 때문이다. 따라서 위 개선은 이동 루프 변경의 부수 효과가 아니라 규칙 자체의 효과다. 반대로 규칙 없이 루프만 켜는 조합은 금지해야 하는 설정이다.

## 5. 지도별 전체 비교

### 5.1 `ensemble_ucb`

| 조건 | 지도 | 결정 수 | 탐색률 | 보상 | 거부된 이동 | 결정당 충돌 | 목표 |
|---|---|---|---|---|---|---|---|
| `off_legacy` | logistics | 203 | 0.9542 | 122.2 | 2579 | 12.70 | 달성 |
| `off_legacy` | office | 237 | 0.9502 | 77.4 | 4482 | 18.91 | 달성 |
| `off_legacy` | factory | 220 | 0.9517 | 98.6 | 3227 | 14.67 | 달성 |
| `off` | logistics | 1200 | 0.8654 | -2386.3 | 68288 | 56.91 | 잘림 |
| `off` | office | 255 | 0.9517 | -138.1 | 7633 | 29.93 | 달성 |
| `off` | factory | 1200 | 0.7384 | -1933.1 | 51615 | 43.01 | 잘림 |
| `rule_a` | logistics | 164 | 0.9500 | 155.0 | 1152 | 7.02 | 달성 |
| `rule_a` | office | 135 | 0.9560 | 247.7 | 26 | 0.19 | 달성 |
| `rule_a` | factory | 139 | 0.9505 | 210.6 | 551 | 3.96 | 달성 |
| `rule_b` | logistics | 162 | 0.9512 | 180.1 | 0 | 0.00 | 달성 |
| `rule_b` | office | 174 | 0.9534 | 238.0 | 0 | 0.00 | 달성 |
| `rule_b` | factory | 173 | 0.9516 | 185.9 | 0 | 0.00 | 달성 |
| `rule_ab` | logistics | 125 | 0.9523 | 226.9 | 0 | 0.00 | 달성 |
| `rule_ab` | office | 148 | 0.9521 | 242.3 | 0 | 0.00 | 달성 |
| `rule_ab` | factory | 131 | 0.9504 | 230.9 | 0 | 0.00 | 달성 |

### 5.2 `mean_only`

| 조건 | 지도 | 결정 수 | 탐색률 | 보상 | 거부된 이동 | 결정당 충돌 | 목표 |
|---|---|---|---|---|---|---|---|
| `off_legacy` | logistics | 126 | 0.9517 | 190.2 | 1050 | 8.33 | 달성 |
| `off_legacy` | office | 252 | 0.9511 | 1.9 | 7062 | 28.02 | 달성 |
| `off_legacy` | factory | 227 | 0.9510 | 82.1 | 3559 | 15.68 | 달성 |
| `off` | logistics | 1200 | 0.8989 | -2738.5 | 82733 | 68.94 | 잘림 |
| `off` | office | 284 | 0.9544 | -112.1 | 9578 | 33.73 | 달성 |
| `off` | factory | 223 | 0.9503 | 3.2 | 6248 | 28.02 | 달성 |
| `rule_a` | logistics | 117 | 0.9536 | 225.5 | 224 | 1.91 | 달성 |
| `rule_a` | office | 162 | 0.9527 | 229.7 | 336 | 2.07 | 달성 |
| `rule_a` | factory | 148 | 0.9527 | 229.5 | 3 | 0.02 | 달성 |
| `rule_b` | logistics | 106 | 0.9504 | 221.0 | 0 | 0.00 | 달성 |
| `rule_b` | office | 214 | 0.9526 | 177.0 | 0 | 0.00 | 달성 |
| `rule_b` | factory | 149 | 0.9508 | 205.2 | 0 | 0.00 | 달성 |
| `rule_ab` | logistics | 111 | 0.9556 | 235.0 | 0 | 0.00 | 달성 |
| `rule_ab` | office | 162 | 0.9506 | 242.4 | 0 | 0.00 | 달성 |
| `rule_ab` | factory | 145 | 0.9538 | 232.4 | 0 | 0.00 | 달성 |

### 5.3 비학습 기준선 참조

| 조건 | 지도 | 결정 수 | 탐색률 | 보상 | 거부된 이동 | 결정당 충돌 |
|---|---|---|---|---|---|---|
| `local_frontier` | logistics | 56 | 0.9518 | 237.2 | 55 | 0.98 |
| `local_frontier` | office | 47 | 0.9546 | 260.1 | 18 | 0.38 |
| `local_frontier` | factory | 50 | 0.9538 | 241.5 | 185 | 3.70 |

부호의 일관성: `rule_a`, `rule_b`, `rule_ab` 세 조건 모두 2체크포인트 x 3지도 = **6쌍 전부에서** `off_legacy`보다 결정 수가 적다. 시드 반복이 없어 신뢰구간은 계산하지 않았다.

### 5.4 규칙 발동 횟수 (조건별 3에피소드 합)

| 조건 | 양보 `yields` | 재선택 `reselects` | 후보 소진 `reselect_none` | 대기 `waits` | 밀어내기 `pushes` | 후퇴 `retreats` | 비킴 `backoffs` |
|---|---|---|---|---|---|---|---|
| `ensemble_ucb` / `rule_a` | 1697 | 838 | 859 | (규칙 B 없음) | (없음) | (없음) | (없음) |
| `ensemble_ucb` / `rule_b` | (규칙 A 없음) | (없음) | (없음) | 744 | 53 | 152 | 32 |
| `ensemble_ucb` / `rule_ab` | 1282 | 851 | 431 | 102 | 13 | 34 | 2 |
| `mean_only` / `rule_a` | 1285 | 717 | 568 | (규칙 B 없음) | (없음) | (없음) | (없음) |
| `mean_only` / `rule_b` | (규칙 A 없음) | (없음) | (없음) | 511 | 553 | 16 | 87 |
| `mean_only` / `rule_ab` | 1242 | 782 | 460 | 53 | 24 | 3 | 2 |

규칙 A를 함께 켜면 규칙 B의 사건이 크게 줄어든다(`waits` 744→102, 511→53). 목표 중복이 먼저 사라지면 통로에서 서로를 막을 일 자체가 줄어든다는 05번의 관찰과 방향이 같다. 반대로 규칙 A 단독에서는 `reselect_none`이 859·568회 발생했다. 양보한 로봇이 마스크에서 허용된 칸을 찾지 못해 그 결정에 그냥 서 있는 경우다.

## 6. `local_frontier` 대비 격차가 좁혀진 정도

| 지표 | 공식 학습 | `rule_ab` 오버레이 | 비학습 `local_frontier` | 격차 축소 |
|---|---|---|---|---|
| 결정당 충돌, `ensemble_ucb` | 15.59 | 0.00 | 1.69 | 전부 해소(기준선보다 낮음) |
| 결정당 충돌, `mean_only` | 19.29 | 0.00 | 1.69 | 전부 해소(기준선보다 낮음) |
| 결정 수, `ensemble_ucb` | 220.0 | 134.7 | 51.0 | 169.0 → 83.7 (50.5% 축소) |
| 결정 수, `mean_only` | 201.7 | 139.3 | 51.0 | 150.7 → 88.3 (41.4% 축소) |
| 보상, `ensemble_ucb` | 99.4 | 233.4 | 246.3 | 146.9 → 12.9 (91.2% 축소) |
| 보상, `mean_only` | 91.4 | 236.6 | 246.3 | 154.9 → 9.7 (93.7% 축소) |
| 탐색률 | 0.9520 / 0.9513 | 0.9516 / 0.9533 | 0.9534 | 원래부터 거의 같음 |

따라서 조율 능력 부족 가설은 **충돌과 보상 축에서는 대부분 설명된다**. 사후 규칙만으로 결정당 충돌 격차는 사라지고 보상 격차는 9할 이상 메워진다. 반면 **결정 수 격차는 절반만 메워진다**. 규칙을 다 켜도 학습 정책은 여전히 비학습 기준선보다 2.6~2.7배 많은 결정을 쓴다. 남은 격차는 조율이 아니라 목표 선택의 질에 있다고 보는 것이 자연스럽다.

### 6.1 충돌 0을 읽을 때의 주의

규칙 B가 켜진 조건의 거부된 이동 0회는 상당 부분 **정의상의 결과**다. 규칙 B는 미세 이동 전에 각 로봇이 들어갈 칸을 서열대로 예약하므로(`sim2d/coordination.py:271-419`의 `reserved`/`target`), 중앙 해결기 `_kernels.resolve_moves`에게 거부할 거리가 남지 않는다. 물리적 간섭이 사라진 것이 아니라 **거부된 이동이 대기·후퇴·밀어내기로 바뀐 것**이며 그 양은 §5.4에 남는다.

그래서 이번 비교에서 조율 능력의 공정한 지표는 결정당 충돌보다 **결정 수와 보상**이다. 그 두 지표도 같은 방향으로 개선됐고(결정 수 6/6쌍 개선), 셀 예약이 없는 `rule_a` 단독에서도 결정당 충돌이 1.32·3.95회까지 떨어졌으므로 개선이 전적으로 지표의 정의 때문이라고는 할 수 없다.

## 7. 솔직한 한계와 부작용

1. **규칙 B의 충돌 지표는 정의상 0에 가깝다**(§6.1). 이 수치를 충돌이 사라졌다고 인용하면 과장이다.
2. **보상 개선의 상당 부분은 충돌 벌점 소멸분이다.** `sim2d/coordination.py:50-52`에 적힌 대로 이 클래스는 규칙이 작동하기 **전에** 결정의 보상을 계산한다. 재선택된 목표는 보상에 반영되지 않는다. 학습에 규칙을 넣으면 보상 회계가 달라지므로 여기의 보상 개선폭이 학습 시 그대로 재현된다고 기대할 수 없다.
3. **규칙 A의 재선택 정책이 선례와 다르다.** 05·08번 선례는 이 자리를 정보 이득 휴리스틱에 맡겼고 이번에는 학습 정책의 greedy argmax를 썼다(§2.3). 휴리스틱 버전과의 비교는 측정하지 않았으므로 두 선택 사이의 차이는 미확인이다.
4. **규칙 A는 로봇을 세워 두는 부작용이 있다.** `reselect_none`이 `rule_a` 단독에서 859·568회 발생했다. `max_reselect=2` 소진(`yield_exhausted`)도 1~5회 있었다.
5. **표본이 작다.** 조건별 3에피소드(validation 지도 3종, 시드 20000~20002)이고 시드 반복이 없다. 신뢰구간을 계산하지 않았고 이 표본으로는 계산할 수 없다. 부호의 일관성(6/6)만 근거로 제시한다.
6. **`best` 체크포인트 한 종류만** 썼다. `last`는 보지 않았고 `none`·`random_tilt` 체크포인트에는 오버레이를 적용하지 않았다.
7. **조율 이동 루프 단독은 위험하다.** `off` 조건에서 결정당 충돌이 3배로 늘고 6에피소드 중 3개가 1200결정에서 잘렸다. 규칙을 학습에 넣는다면 루프와 규칙을 따로 켤 수 있게 두면 안 된다.
8. **규칙 자체가 추가 계산을 쓴다.** 규칙 A는 양보할 때마다 정책을 다시 호출하고 규칙 B는 미세 이동마다 파이썬 수준의 서열·예약 계산을 한다. 단독 실행 기준 약 0.27초/결정이다.
9. **에피소드 1건이 10분 제한을 넘었다.** `ensemble_ucb` / `off` / logistics 에피소드가 623초(10.4분) 걸렸다. 5개 조건을 동시에 돌린 자체 병렬화 때문이며 단독 실행이면 같은 1200결정이 약 5~6분이다. 나머지 29에피소드는 47~455초다.
10. **고장과 중계는 다루지 않았다.** `fault_preset='none'`, `relay_policy='none'`이다. 05번이 보고한 "규칙을 켜면 고장 중계의 추가 이득이 줄어든다"는 상호작용은 이번 측정 범위 밖이다.

## 8. 명령과 증거

증거 폴더는 `results/active_exploration/posttraining/TASK174_rule_overlay_20261110T035855/`다. 조건별 하위 폴더 10개에 `identity.json`(설정·해시·`runtime_probe`·`coord_stats_total`), `results.jsonl`(에피소드별 수치), `map_episodes.jsonl`(지도·스폰 시드)을 두고 루트에 `summary.json`과 `_logs/`를 뒀다. 기존 `runs/`·`results/` 항목은 읽기만 했다.

| 명령 | 종료와 주요 결과 |
|---|---|
| `python scripts/task174_rule_overlay.py --producer runs/active_exploration/iotj_training/20261109_174744_ca8dc52badef --condition off_legacy --label ensemble_ucb --out .../ensemble_ucb__off_legacy --seeds 20000,20001,20002` | 0. 공식 벤치마크 완전 재현(203/237/220결정, 2579/4482/3227회 거부) |
| 같은 구동기로 `--condition {off, rule_a, rule_b, rule_ab}` x `--label {ensemble_ucb, mean_only}`, 그리고 `--condition off_legacy --label mean_only` | 전부 0. 조건 10개 x 3시드 = 30에피소드, `identity.json` 모두 `status=COMPLETE` |
| `python scripts/task174_summarize.py results/active_exploration/posttraining/TASK174_rule_overlay_20261110T035855` | 0. `summary.json` 생성과 §4 표 출력 |
| `git status --short`, `git branch --show-current` | 0. 브랜치 `2d-simul-project`, 기존 미커밋 변경 보존 확인. `add`/`commit`/`push`는 실행하지 않았다 |

스모크 2회(`--max-steps 5`의 `off_legacy`, `--max-steps 40`의 `rule_ab`)는 구성 확인용이었고 산출 폴더를 삭제했다. GPU는 쓰지 않았고 추론만 CPU에서 실행했다.

## 9. 다음 판단에 필요한 정보

조정자가 규칙 B를 학습에 넣을지 결정하는 데 이 측정이 주는 것과 주지 않는 것을 구분해 둔다.

- **주는 것**: 사후 적용만으로 결정 수가 30~39% 줄고 보상 격차가 9할 이상 메워진다는 사실, 그리고 결정 수 단축에는 규칙 A가 규칙 B보다 크게 기여한다는 사실(`ensemble_ucb` 결정 수 `rule_ab` 134.7 < `rule_a` 146.0 < `rule_b` 169.7).
- **주지 않는 것**: 학습 시 규칙을 켰을 때의 효과. 이 클래스는 설계상 평가 전용이고(규칙 이전에 보상을 계산한다) 정책은 규칙 없는 동역학에서 학습됐다. 학습 통합은 보상 회계와 행동의 의미를 함께 바꿔야 하므로 별도 설계가 필요하다.
- **덧붙일 가치가 있는 측정**: 규칙 A의 재선택을 휴리스틱으로 되돌린 대조(§7의 3번), `last` 체크포인트, 시드 반복으로 얻는 신뢰구간, 그리고 남은 결정 수 격차(134.7 대 51.0)를 겨냥한 목표 선택 쪽 진단.
