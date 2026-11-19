# 실험 설정층 참조서 (`sim2d_gen2/experiment/`, 2026-11-18)

- 대상 독자: 노트북 10~13 작성자, 학습기(작업 T)·방법 모듈(L1~L3) 구현자.
- 계약 문서: `docs/research/stage1_experiment_framework_plan_20261118.md` 1~5절, 8~9절.
- 이 층은 **이름과 선언만** 다룬다. 학습기, 정책, 환경 구현은 임포트하지 않는다(`torch`, `sim2d_gen2.env`, `sim2d_gen2.learn`을 임포트하지 않는 것을 시험으로 확인함).
- 링크는 표준 모형 기반 합성이며 측정으로 보정되지 않았다. "실제와 비슷하게 설계한 합성 링크"로만 서술한다.

## 1. 빠른 사용 예 (노트북)

모듈 옵션(I1): 모듈의 임계값·크기를 한 줄로 바꾼다. 학습과 평가에 같은 spec이 흐른다.

```python
spec = ExperimentSpec.preset("m1_nodes").with_(**{
    "method.module_options.frontier_nodes.max_nodes": 16,       # M1 노드 수(K)
    "method.module_options.node_attention.n_layers": 1,         # 정책 손잡이도 같은 방식
})
print(module_options_table(spec))                               # 켠 모듈의 옵션 표(sim2d_gen2.experiment)
m2b = ExperimentSpec.preset("m2b_residual_logits").with_(**{"method.module_options.residual_logits.prior_scale": 2.0})
m5m = ExperimentSpec.preset("m5m_voronoi_mask").with_(**{"method.module_options.voronoi_mask.metric": "euclidean"})
m7a = ExperimentSpec.preset("m7a_degradation_training").with_(**{"method.module_options.message_dropout.distribution": "uniform"})
```

```python
from sim2d_gen2.experiment import ExperimentSpec, build_matrix, stage1_matrix, describe

spec = ExperimentSpec.preset("b0_nominal")                 # 프리셋 불러오기
spec32 = spec.with_(**{"team.n_robots": 32,                 # 점 표기로 여러 값 변경 -> 새 객체
                       "link.train_profiles": ["wifi5_office"],
                       "train.ppo.lr": 1e-4})
print(spec32.describe())                                    # 쉬운 한국어 요약표
report = spec32.validate()                                  # 공정성·설정 점검
print(report.ok, report)                                    # ok=False면 오류가 있다
print(report.to_markdown())

m = build_matrix(spec, {"method.preset": ["m2a_guidance_channels", "m3_privileged_critic"],
                        "team.n_robots": [8, 16, 32]})      # 한 번에 하나씩(기본)
print(m.to_table())                                         # pandas가 있으면 DataFrame
print(m.describe())                                         # arm 사이의 차이만
assert m.validate().ok
m.save(OUT_DIR)                                             # OUT_DIR/matrix.json, OUT_DIR/arms/*.json

m1 = stage1_matrix()                                        # 계약 3절 1단계 기본 행렬(학습 11 + 기준선 6)
name = spec.run_name()                                      # run_naming.py 규칙의 실행 이름
```

명령줄(파일은 `--out`에만 쓴다):

```
python -m sim2d_gen2.experiment.cli list-presets
python -m sim2d_gen2.experiment.cli show b0_nominal --set team.n_robots=32 [--json|--markdown]
python -m sim2d_gen2.experiment.cli validate <spec.json 또는 matrix.json> [--check-files]
python -m sim2d_gen2.experiment.cli matrix <factors.json> --out <폴더> [--base b0_nominal] [--mode one_at_a_time|full_factorial|explicit]
python -m sim2d_gen2.experiment.cli check-registry [--import-modules]
```

## 2. 점 표기 규칙

- 경로는 `구획.필드`다(`team.n_robots`, `link.train_profiles`, `train.seeds`). 최상위 필드는 `preset_name`, `description`.
- 사전 필드의 하위 키도 바꿀 수 있다: `train.ppo.lr`, `eval.bootstrap.n_resamples`. **이미 있는 키만** 바꿀 수 있다. 예외는 `link.custom_conditions.<이름>`(새 조건 추가 허용)과 `method.module_options.<모듈>.<인자>`(새 모듈·새 인자 허용, I1. 이름은 `validate()` R8과 학습기 조립이 점검).
- 목록 필드에는 한 개라도 목록을 넣는다(`["wifi5_office"]`). 문자열 하나를 넣으면 타입 오류다.
- 정수는 실수 필드에 들어간다. 참거짓(`True`)은 정수 필드에 들어가지 않는다.
- 알 수 없는 경로는 가까운 후보를 알려 주는 `SpecError`, 타입이 틀리면 `SpecTypeError`(둘 다 경로 이름을 담은 한국어 메시지).
- `with_`은 원본을 바꾸지 않는다. 모든 구획은 `frozen` dataclass, 사전은 읽기 전용(`MappingProxyType`), 목록은 튜플이다.
- `with_`에 사전을 그대로 넘겨도 된다: `spec.with_({"team.n_robots": 32})`.

## 3. 필드 표

굵게 표시한 필드는 계약 2절 표에 없던 것으로 이번에 더했다(이유는 4절).

### 3.1 `team`

| 필드 | 기본값 | 뜻 |
|---|---|---|
| `n_robots` | 16 | 로봇 수. 규모 확인 8, 32 |
| `spawn_mode` | `random` | `random` 또는 `clustered`(env.py 값) |
| **`lidar_radius_cells`** | 5 | 라이다 반경(칸). 계약 표의 `sensor_range_m` 자리. env.py 기본값 |
| **`lidar_rays`** | 48 | env.py 기본값 |
| **`max_travel_per_decision`** | 5 | env.py 기본값 |
| `comm_range_cells` | None | None이면 링크 모형이 연결을 정한다 |
| **`suite_team_profile`** | 16 | 지도 스위트가 만들어진 팀 크기(catalog `team_sizes=[16]`). `n_robots`와 다르면 참고 표시 |

### 3.2 `course`

| 필드 | 기본값 | 뜻 |
|---|---|---|
| **`suite_name`** | `scale_suite_v2_20261118` | 스위트 이름(해시에 들어감) |
| `suite_dir` | None | 위치. None이면 `resolve_suite_dir()`가 찾는다(5절). 해시에서 제외 |
| `train_set` | `train_v2` | 학습 집합 |
| `select_set` | `val_v2` | 모델 선택·조기 종료 집합 |
| `eval_sets` | `["val_v2"]` | 평가 집합. `test_*`는 동결 기록 필요(F10) |
| `families` | None | 계열 제한(None: 전부) |
| `max_maps` | None | 평가 집합별 최대 지도 수 |
| **`train_max_maps`** | None | 학습 지도 수(S1-8 요인) |
| **`train_maps_factor_tag`** | None | 학습 지도 수 요인 arm 표시(F1 의도적 예외) |
| `map_seed_policy` | `catalog_order` | `catalog_order` 또는 `seeded_shuffle` |
| **`map_seed`** | 0 | 지도 순서 시드 |
| **`map_shape_wh`** | `[240, 160]` | 지도 크기(W, H). catalog `shape_hw=[160, 240]`. `run_name()`에 쓴다 |
| **`unlock_record`** | None | 보류 집합 동결 기록. None, 상대 경로 문자열, 또는 `{"status": "FROZEN", ...}` |

### 3.3 `link`

| 필드 | 기본값 | 뜻 |
|---|---|---|
| `train_profiles` | `wifi5_office`, `wifi24_office` | 학습 프로필(계약 5.3절 기본 배정) |
| `train_protocols` | `e2e_message_arq`, `fragment_selective_repeat` | 학습 규약 |
| **`train_encoding`** | `json` | 학습 인코딩 |
| **`train_randomize_spread`** | 0.0 | >0이면 `link_randomizer` 모듈 필요. M7a 프리셋은 0.2(`link_profiles.randomize` 기본값) |
| **`train_map_drop_prob`** | 0.0 | >0이면 `message_dropout` 모듈 필요. M7a 프리셋은 0.2(Kim 2019 카드의 "대체로 0.2~0.3" 하한, 다른 과제의 값이며 가설) |
| `eval_conditions` | 11개(6절) | 평가 조건 이름. 2x2 네 칸을 모두 채운다 |
| `info_structure` | `I0` | `I0` 또는 `I2` |
| `degradation_matched_training` | False | 이 arm이 F8의 열화 일치 기준선이면 True |
| **`custom_conditions`** | `{}` | spec 안에 담는 사용자 조건(이름 -> profile, protocol, encoding, info_structure, notes). 다른 프로세스에서 불러도 같은 조건이 풀린다 |
| **`eval_only_profiles`**, **`eval_only_protocols`** | `[]` | (I1) 평가에서만 쓰는 프로필·규약. 비어 있으면 선언 안 함(M7a는 계획서 5.3절 기본 배정을 씀). 선언하면 M7a와 L6 점검이 같은 목록을 쓴다. 2x2 분류는 바꾸지 않는다. 비어 있으면 해시에서 빠진다 |

### 3.4 `method`

| 필드 | 기본값 | 뜻 |
|---|---|---|
| `name` | `B0` | 이름표(해시 제외) |
| **`plan_id`** | `S1-0` | 계약의 arm ID(해시 제외) |
| **`kind`** | `learned` | `learned` 또는 `heuristic`(비학습 기준선) |
| `observation` | `[]` | 추가 관측 모듈(B0의 원시 칸 관측은 기본) |
| `policy` | `b0_masked_cnn` | 정책 모듈 |
| `critic` | `shared_value_head` | critic 모듈(비학습은 None) |
| `losses` | `[]` | 보조 손실 |
| `mask_modifiers` | `[]` | 행동 마스크 수정기 |
| `training_distribution` | `[]` | 에피소드 조건 표본기 |
| `coordination` | None | 조율(None: 추가 조율 없음) |
| **`comms`** | `[]` | 통신 모듈(M6, M8) |
| `decoder` | `cell_codec` | 행동 번호 <-> 목표 칸 코덱 |
| **`teacher`** | None | 안내·감독에 쓰는 비학습 계획기(M2 계열은 `r1_local_window`) |
| **`info_class`** | `self` | 선언한 정보 등급. 레지스트리 도출 값과 같아야 한다(F5) |
| **`module_options`** | `{}` | (I1) 모듈 이름 -> 생성자 인자. 예: `{"frontier_nodes": {"max_nodes": 16}, "residual_logits": {"prior_scale": 2.0}}`. 학습기가 모듈·정책 팩토리에 키워드로 넘긴다(레지스트리 `factory_kwargs`보다 우선). 옛 이름 `module_args`는 읽을 때 합친다(이 필드 우선). `bc_runner`는 M2c 실행기 인자 키. 비어 있으면 해시에서 빠진다 |

### 3.5 `fairness`

| 필드 | 기본값 | 뜻 |
|---|---|---|
| `enabled` | F1~F12 전부 | 켜는 항목. 오류급 항목을 끄면 `FX` 경고 |
| **`severity_overrides`** | `{}` | 등급 올리기만 가능(예: `{"F4": "error"}`) |
| **`capacity_ratio_warn`** | 2.0 | F6 파라미터 수 배수(계약 4절 값) |
| **`budget_rel_tol`** | 0.0 | F2 결정 수 상대 허용 오차 |

### 3.6 `train`

| 필드 | 기본값 | 뜻 |
|---|---|---|
| `total_decisions` | None | 환경 결정 수 예산. **처리량 측정 뒤 기록**(임의 값 없음) |
| **`budget_note`** | `처리량 측정 뒤 기록` | 예산 상태 메모 |
| **`budget_factor`** | 1.0 | 학습량 요인(S1-7은 5.0) |
| **`budget_factor_tag`** | None | 학습량 요인 표시(F2 의도적 예외). `budget_factor != 1`이면 필수 |
| `seeds` | `[7, 13, 29, 41, 53]` | 학습 시드 5개 |
| `ppo` | `train.PPOConfig` 기본값 그대로 | 시험이 봉인 `train.py`를 ast로 읽어 대조 |
| **`hyperparam_policy`** | `fixed_defaults` | `fixed_defaults` 또는 `shared_small_grid`(F7) |
| **`stages`** | `["ppo"]` | `bc_pretrain`, `ppo`. M2c E1은 `["bc_pretrain"]`, E2는 `["bc_pretrain", "ppo"]` |
| `eval_interval` | 25 | 업데이트 단위(PPOConfig 기본값) |
| `selection_rule` | `best_val_d95_rmst` | `best_val_d95_rmst`, `best_val_mean_d95`, `final_checkpoint` |
| **`selection_split`** | `val_v2` | 선택 집합. `course.select_set`과 같아야 한다(F11) |
| **`early_stopping`** | None | 조기 종료 집합(쓰면 검증 집합만) |
| `device` | `auto` | `auto`, `cpu`, `cuda` |
| **`init_checkpoint`** | None | (I1) 정책 가중치를 불러 시작할 gen2 체크포인트(예: M2c E1). 실행기가 `stages=["bc_pretrain","ppo"]`이면 E1 뒤 이 값을 채운 파생 spec으로 E2를 돈다. None이면 해시에서 빠진다 |

### 3.7 `eval`

| 필드 | 기본값 | 뜻 |
|---|---|---|
| `horizon` | 1200 | 결정 지평(검열 상한) |
| **`coverage_target`** | 0.95 | D95 기준 |
| `seeds_per_map` | 1 | 권장안이 정하지 않은 값. 바꿀 수 있다 |
| **`eval_seed_base`** | 0 | 평가 시드 시작 |
| **`pairing`** | `map_spawn_link_seed` | 같은 (지도, 배치, 링크) 시드 짝(F3) |
| **`harness`** | `gen2_eval_suite` | `scripts/gen2/eval_suite.py` 결과 행 형식(F9) |
| `decoder` | `argmax` | `argmax` 또는 `sample`(온도 필요) |
| **`temperature`** | None | 표집 디코더 온도 |
| **`metrics`** | d95, rmst, success_rate, t90, t99, overlap, travel, comm_bytes | 문제 정의 1.4절 |
| **`report`** | paired_ratio, stratified_bootstrap, censor_rate, rmst, prob_improvement | F12 필수 통계 |
| `bootstrap` | `{"n_resamples": 10000, "seed": 0, "strata": ["train_seed", "map"]}` | 반복 수 10000은 이 층에서 정한 기본값(근거 문헌 없음, 바꿀 수 있음) |

### 3.8 `targets`, `provenance`

| 필드 | 기본값 | 뜻 |
|---|---|---|
| `targets.p_min_rel_reduction` | 0.10 | 제안값(문제 정의 6절). 동결 전 사용 금지 |
| `targets.p_robust_rel_reduction` | 0.15 | 제안값 |
| `targets.decision_rule` | `paired_stratified_bootstrap_ci_excludes_zero` | 판정 규칙 이름 |
| `targets.status` | `proposed_not_frozen` | `frozen`으로 바꾸면 동결 |
| `provenance.created_at` | None | 생성 시각. **해시에서 제외** |
| `provenance.project_commit`, `env_version`, `suite_sha256`, `link_profiles_sha256`, `notes` | None, "" | 재현성 기록. `spec.stamp(project_commit=...)`가 시각, 링크 프로필 해시, catalog 해시를 채운다(git은 실행하지 않음) |

## 4. 계약에서 바꾸거나 더한 것과 이유

| 항목 | 이유 |
|---|---|
| 최상위 `preset` -> `preset_name` | `ExperimentSpec.preset(name)` 메서드와 이름이 겹쳐 dataclass 기본값이 덮였다 |
| `team.sensor_range_m` 대신 `lidar_radius_cells`, `lidar_rays`, `max_travel_per_decision` | 환경 생성자(env.py) 인자 단위가 칸이다. 미터 변환은 환경 작업자가 한다 |
| `course.train_max_maps`, `train_maps_factor_tag` | S1-8(학습 지도 수) 요인을 F1의 표시된 예외로 다루기 위해 |
| `course.unlock_record`, `map_shape_wh`, `suite_name`, `map_seed` | F10 점검, `run_name()`의 W x H, 위치와 무관한 해시 |
| `link.train_randomize_spread`, `train_map_drop_prob`, `train_encoding`, `custom_conditions` | M7a의 값을 spec에 기록(사후 변경 금지), 사용자 조건을 spec 안에 보존 |
| `method.kind`, `teacher`, `info_class`, `comms`, `plan_id` | 비학습 기준선 구분, M2 계열의 교사 요구, F5 대조, M6·M8 슬롯 |
| `train.budget_factor(_tag)`, `stages`, `selection_split`, `early_stopping`, `hyperparam_policy`, `budget_note` | F2 예외, M2c의 E1/E2 분리, F11, F7 |
| `eval.pairing`, `harness`, `report`, `metrics`, `coverage_target`, `temperature`, `eval_seed_base` | F3, F9, F12, F4 |
| 평가 조건 2개 추가(`cluttered_hop_arq_only`, `subghz_unreliable`) | 계약 5.3절 기본 배정에서 "둘 다 미본" 칸이 비지 않게 |
| 지도 위치 환경변수에 `MA_SLAM_SUITE_V2_ROOT` 추가 | `sim2d_gen2/map_suite.py`가 같은 변수를 쓴다 |
| 해시 제외 필드 | `provenance.created_at`, `course.suite_dir`, `preset_name`, `description`, `method.name`, `method.plan_id`. 위치·이름표는 실험 내용이 아니다. 이름만 다른 같은 내용 arm은 행렬에서 중복으로 빠진다 |

## 5. 지도 스위트 위치

`resolve_suite_dir(spec)` 순서: `course.suite_dir` -> `MA_SLAM_GEN2_SUITE_DIR` -> `MA_SLAM_SUITE_V2_ROOT` -> `MA_SLAM_LARGE_MAP_ROOT` -> 프로젝트의 `assets/map/<suite_name>`(`__file__` 기준). 반환값은 (경로, 출처 이름)이다. 주의: 옛 노트북이 `MA_SLAM_LARGE_MAP_ROOT`를 v1 스위트로 지정해 두었다면 v2 대신 그것이 잡힌다. `validate(..., check_files=True)`가 catalog 존재와 `team_sizes`를 확인한다(스위트 이름 일치까지는 확인하지 않는다).

## 6. 열화 사다리(`levels.py`)

| 이름 | 프로필 | 규약 | 비고 |
|---|---|---|---|
| `nominal` | wifi5_office | e2e_message_arq | 명목 |
| `legacy_rate100` | rate1e4 | e2e_message_arq | 원본 대비 속도 1/100 동등(legacy_equivalent 기반) |
| `legacy_loss30` | loss30 | e2e_message_arq | 원본 손실 0.3 사다리 |
| `office24` | wifi24_office | e2e_message_arq | |
| `cluttered` | cluttered_degraded | e2e_message_arq | |
| `subghz` | sub_ghz_lowrate | e2e_message_arq | |
| `proto_<규약>` 4개 | wifi5_office | e2e_message_arq, fragment_selective_repeat, hop_arq_only, unreliable | 규약 변형 x 명목. `proto_e2e_message_arq`는 `nominal`과 내용이 같다 |
| `nominal_compact` | wifi5_office | e2e_message_arq(compact) | 인코딩 변형 |
| `cluttered_hop_arq_only` | cluttered_degraded | hop_arq_only | 둘 다 미본 |
| `subghz_unreliable` | sub_ghz_lowrate | unreliable | 둘 다 미본 |

- 프로필 이름은 `link_profiles.get_profile`로 실제로 만들어 본다(모듈을 불러올 때). 규약은 가벼운 대조(이름 목록)를 기본으로 하고, `register_condition`(기본 `deep=True`)과 `verify_levels(deep=True)`가 `transport.ProtocolConfig`를 실제로 만든다(transport가 numba를 불러오므로 지연).
- 노트북에서 새 조건: `register_condition("my_cond", "sub_ghz_lowrate", "fragment_selective_repeat")`. 같은 이름을 다른 내용으로 다시 쓰려면 `replace=True`. 다른 프로세스에서도 쓰려면 `link.custom_conditions`에 넣는다.
- 2x2: `classify_condition(spec.link, "cluttered")` -> `seen_seen` | `seen_unseen_protocol` | `unseen_profile_seen_protocol` | `unseen_both`. `generalization_grid(spec.link)`가 평가 조건을 칸별로 나눈다. 학습 목록(`link.train_profiles`, `train_protocols`)에서 자동 도출하며 인코딩·정보 구조는 칸 분류에 쓰지 않는다.
- 문제 정의 1.4절의 Rate/10은 `link_profiles`에 이름이 없어 사다리에 넣지 않았다.

## 7. 프리셋

| 이름 | 계약 ID | 내용 |
|---|---|---|
| `b0_nominal` | S1-0 | B0 |
| `m2c_bc_only` | S1-1 | M2c의 E1(복제만) |
| `m2a_guidance_channels` | S1-2 | M2a |
| `m2b_residual_logits` | S1-3 | M2b |
| `m3_privileged_critic` | S1-4 | M3 |
| `m1_m2a_nodes_guided` | S1-5 | M1(+M2a) |
| `combo_m1_m2a_m3` | S1-6 | M1 + M2a + M3 |
| `b0_budget_x5` | S1-7 | 학습량 5배(표시된 예외) |
| (요인) | S1-8 | `course.train_max_maps` + `course.train_maps_factor_tag`로 만든다 |
| `m7a_degradation_training` | S1-9 | 링크 무작위화 + 지도 메시지 드롭 |
| `m7b_link_state_obs` | S1-10 | 링크 상태 관측 + 링크 무작위화 |
| `b0_degradation_matched` | S1-11 | 열화 일치 기준선(B0 + 같은 링크 무작위화, 드롭 없음) |
| `m1_nodes` | (절제) | M1 단독, self 등급 |
| `m2c_bc_warmstart` | (E2) | 복제 초기화 + 보조 손실 + PPO |
| `m5m_voronoi_mask` | | B0 + 분할 마스크 |
| `r0_nearest`, `r0b_cost_utility`, `r1_local_window`, `r2_distance_advantage`, `r3_voronoi`, `r1_rules_ab` | R0~R3, R1+AB | 비학습 기준선(`method.kind="heuristic"`). `r0b_cost_utility`는 원문 충실이며 소규모 팀에서는 R0와 같은 목표를 내는 것이 원문 동작(F1 4절) |
| `r0b_cost_utility_norm` | R0b_norm | (I1) F1 선언 변형: 비용을 센서 범위 단위로 정규화(`baselines.VARIANT_KINDS`). 원문과 다른 점은 `FrontierBaseline.describe("r0_cost_utility_norm")` |
| `smoke` | | 시험 전용: 256 결정, 지도 2장, 팀 4대, 지평 50, 시드 1개(결과 해석 금지) |
| `pilot`, `full` | | 예산 None("처리량 측정 뒤 기록") |

`stage1_matrix()`는 S1-0~S1-11 학습 11개와 기준선 6개로 17 arm을 만들고 공정성 오류 0개로 통과한다(시험으로 확인).

**F8 해석(이 층의 구현).** M7a(`link_randomizer` + `message_dropout`)와 열화 일치 기준선(`link_randomizer`만)을 구분했다. 계약 3절에서 S1-9와 S1-11이 같은 설정처럼 읽혀서, M7a 고유 요소를 지도 메시지 드롭(Kim 2019)으로 두고 기준선은 같은 링크 노출만 받게 했다. 해석이 다르면 프리셋 두 개만 고치면 된다.

## 8. 행렬(`matrix.py`)

- `build_matrix(base, factors, mode)`. 요인은 `{"경로": [값, ...]}`. 특수 요인 `method.preset`은 프리셋이 기본값에서 바꾼 필드만 기준 위에 덮는다(기준에서 바꾼 팀·평가 설정 유지). 다른 요인보다 먼저 적용한다.
- `one_at_a_time`: 기준 1개 + 요인 값마다 하나. `full_factorial`: 모든 조합. `explicit`: 덮어쓰기 사전 목록(`"_label"` 키로 이름 지정).
- 내용 해시가 같은 arm은 하나만 남기고 `dropped_duplicates`에 (버린 이름, 남긴 이름)을 기록한다.
- `ArmMatrix`: `labels`, `specs`, `sha_list()`, `common()`(모든 arm이 같은 필드), `differing()`, `validate()`, `to_table()`, `to_json()`/`from_json()`, `save(out_dir)`/`load()`. 저장본을 불러올 때 해시를 다시 계산해 다르면 거부한다.

## 9. 공정성 점검(`fairness.py`)

| ID | 범위 | 등급 | 점검 |
|---|---|---|---|
| F1 | 단일+행렬 | 오류 | 학습 집합·계열·지도 순서·시드 동일, 학습 지도 수는 표시된 요인만 다를 수 있음, 학습 집합이 보류·선택 집합이 아님 |
| F2 | 단일+행렬 | 오류 | 결정 수 예산 동일, 배수는 `budget_factor_tag`가 있을 때만, 예산 미정이면 참고 |
| F3 | 행렬 | 오류 | 평가 집합·지도 수·지평·시드·짝·하네스·지표·부트스트랩·조건 이름과 그 풀이(프로필, 규약) 동일 |
| F4 | 행렬 | 경고 | 학습 arm 사이 평가 디코더 혼합 |
| F5 | 단일+행렬 | 오류 | 선언 정보 등급 = 레지스트리 도출 값, 섞여 있으면 등급별 보고 안내 |
| F6 | 외부 기록 | 경고 | `check_capacity(capacity_record, arms)` 또는 `validate(..., capacity_record=...)`. 파라미터 수가 기준(B0)과 2배 넘게 다르면 경고 |
| F7 | 행렬 | 경고 | 학습 arm 사이 `train.ppo`, `hyperparam_policy`, `eval_interval` 동일 |
| F8 | 단일+행렬 | 오류 | 열화 학습 arm마다 열화 일치 기준선(표시 있음, B0 조립 + 같은 노출 모듈, 나머지 설정 동일) 존재. 단일: 모듈 없는 spread/드롭 금지 |
| F9 | 행렬 | 오류 | 비학습 기준선의 하네스·지평·짝·조건·정보 구조·평가 집합이 학습 arm과 같음 |
| F10 | 단일 | 오류 | `test_*` 평가에는 `unlock_record`가 `{"status": "FROZEN"}`. 파일 경로는 `check_files=True`일 때만 읽는다(읽지 않으면 오류로 남긴다) |
| F11 | 단일+행렬 | 오류 | 선택 규칙이 사전 정의 목록, 선택·조기 종료는 `course.select_set`에서만, arm 사이 규칙 동일 |
| F12 | 단일 | 경고 | 필수 통계, 부트스트랩 층(train_seed, map), 시드 5개 이상 |

그 밖의 점검 ID: `R1~R7`(레지스트리 계약: 미등록, 슬롯, requires, conflicts, 상태, 종류, 교사), `R8`(I1: `module_options`의 모듈 이름. 미등록은 오류, 켜지 않은 모듈은 경고), `L1~L5`(링크 이름, 조건, 정보 구조, 2x2, 합성 링크 한계), `L6`(I1: 선언된 평가 전용 목록과 학습 목록의 겹침은 오류, 어느 목록에도 없는 평가 조건은 경고), `M0`(arm마다 공정성 계약이 다름), `M1`(내용이 같은 arm), `M2`(팀 크기 혼합 안내), `T1`(스위트 프로필과 다른 팀 크기), `P1`(절대 경로), `C1`(check_files 때 catalog), `TG`(목표 미동결), `FX`(오류급 항목이 꺼짐).

## 10. 레지스트리(`registry.py`)

- `register_module(slot, name, factory_path, info_class, description, paper_refs, requires=[], conflicts=[], status)`. `factory_path`는 `"패키지.모듈:속성"`. **지연 임포트**(이 파일은 구현을 임포트하지 않는다. `import_modules=False`에서 임포트가 없음을 임포트 차단 훅으로 시험).
- `requires` 문법: `module:<이름>`, `teacher`, `teacher:<이름>`, `info:<등급>`(표시용), `info_structure:<I0|I2>`, `slot:<슬롯>=<이름>`.
- `resolve(name)`은 실제 임포트. `check_registry(import_modules=True)`는 `implemented`인데 임포트 실패면 오류, `planned`인데 임포트되면 경고.
- 구현 작업자는 이 파일의 등록 줄에서 `status="implemented"`로 바꾸고, 제안 경로가 다르면 `factory_path`를 고친다.

| ID | 이름(슬롯) | status | 정보 등급 | 카드 |
|---|---|---|---|---|
| B0 | b0_masked_cnn(policy), shared_value_head(critic), cell_codec(decoder) | planned | self | |
| M1 | frontier_nodes(observation), node_attention(policy), node_codec(decoder) | implemented | self | ARiADNE, Cao 2024, HEADER, Kool 2019, Cai 2024, Ye 2022. 노드 특징은 군집 크기, 경로 거리, utility, 팀원 근접(방문 여부는 쓰지 않음, I1에서 설명 정정) |
| M2a | heuristic_guidance_channels(observation) | planned | heuristic_guided | HEADER |
| M2b | residual_logits(policy) | planned | heuristic_guided | Silver 2018 |
| M2c | bc_aux(losses) | planned | heuristic_guided | Rajeswaran 2018, Ross 2011, Tolstaya 2021 |
| M3 | privileged_critic(critic) | planned | train_privileged | Cao 2024, HEADER |
| M7a | link_randomizer, message_dropout(training_distribution) | planned | self | Chen 2020, LAUREL, Kim 2019 |
| M7b | link_state_features(observation) | planned | self | LAUREL, Chen 2020 |
| M5m | voronoi_mask(mask_modifiers) | planned | self | RACER, Hu 2020 |
| M4 | hungarian_assignment(coordination) | planned | self | Ye 2022, Cai 2024 |
| M6 | priority_transport(comms) | planned | self | Otte 2020, Chen 2020, Xue 2026, Zhang 2020 |
| M8 | resync(comms) | planned | self | (카드 근거 없음) |
| R0, R0b, R2, R3 | r0_nearest, r0b_cost_utility, r2_distance_advantage, r3_voronoi(policy) | implemented | self | R2: Ericson 2025, R3: RACER, Hu 2020 |
| R0b_norm | r0b_cost_utility_norm(policy), kind `r0_cost_utility_norm` | implemented | self | (I1) F1 선언 변형. `registry.VARIANT_PLAN_IDS` |
| R1 | r1_local_window(policy) -> `scripts.posttraining_frontier:select_actions` | implemented | self | |
| R1+AB | rules_ab(coordination), 경로 없음 | planned | self | |

학습 모듈 경로는 `sim2d_gen2.learn.modules.<소문자>:<클래스>` 규칙으로 제안한 것이다(예: `sim2d_gen2.learn.modules.m2b:ResidualLogitPolicy`). R0~R3의 구현 경로는 `sim2d_gen2.baselines:FrontierBaseline`(kind 인자). R1은 함수(관측, info -> 행동)이며 gen2 평가 경로에 연결하는 어댑터는 이 층 범위 밖이다. 규칙 A·B의 gen2 연결 위치는 확인하지 못했다.

## 11. 확인하지 못한 것

- B0가 규칙 A·B(목표 양보·통로 우선권)를 쓰는지: 기본값 `method.coordination=None`으로 두었다. 환경 작업자 결과로 확정해야 한다.
- `scripts/gen2/eval_suite.py`의 결과 행 형식과 `eval.metrics`·`eval.harness` 이름의 일치: 그 파일을 읽지 않았다(병행 작성 중, 읽기 금지 범위).
- 지도 스위트 v2가 8대·32대 팀에 맞는지: catalog `team_sizes`는 `[16]`뿐이다.
- `eval.seeds_per_map=1`, `eval.bootstrap.n_resamples=10000`은 계약이 정하지 않은 값이다.
