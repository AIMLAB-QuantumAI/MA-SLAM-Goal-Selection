# 설정층·학습 코어 통합 보완 노트 (작업 I1, 2026-11-18~19)

- 지시: 작업 I1(요구 1~11)과 의장 추가 지시(12 legacy 규약 연결, 13 기준선 변형 등록, 8번 허용).
- 계약: `docs/research/stage1_experiment_framework_plan_20261118.md` 2, 3, 4, 6, 9절, 학습기 계약서 `20261118_learn_module_contract.md`
  (이번에 11절 추가), 설정층 참조서 `20261118_experiment_spec_reference.md`(갱신), 모듈 노트 L1 6절, L2 9절, L3 8절의 확장 요청.
- 실행 환경: `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe`, `NUMBA_NUM_THREADS=1`, `OMP_NUM_THREADS=1`,
  `PYTHONDONTWRITEBYTECODE=1`, 토치 스레드 2. 학습·GPU·노트북 실행·git 변경 명령은 쓰지 않았다. 스모크는 CPU, 로봇 2~4대.
- 모든 변경은 추가형이다. 기본 동작과 기존 프리셋의 `spec_sha256`은 바뀌지 않았다(3절).
- 시험: 작업 시작 시 `tests/gen2` **442 passed**(113.9초). 끝에 `python -m pytest tests/gen2 -q -p no:cacheprovider` **513 passed, 0 failed**(196.7초, 병행 작업자의 노트북 11~13 시험 포함). 이번 작업의 새 시험은 `tests/gen2/test_i1_integration.py` 24개(단독 36초).

## 1. 항목별 해결 상태

| # | 항목 | 상태 | 핵심 근거 |
|---|---|---|---|
| 1 | 모듈 옵션 경로 `method.module_options`(별칭 `module_args`) | 해결 | `test_i1_integration.py`의 `test_dotted_module_options_roundtrip_and_hash`, `test_module_args_alias_merges_with_options_priority`, `test_options_reach_module_constructors`(M1 `max_nodes`, M2b `prior_scale`, M5m `metric`, M7a `spread`·`distribution`), `test_unknown_option_keys_and_modules_are_clear_errors`, `test_describe_shows_enabled_module_options` |
| 2 | 보조 벡터 0 초기화(`extra_aux_dim`) | 해결 | `test_extra_aux_zero_init_matches_b0_start`, `test_m7b_preset_policy_splits_env_and_module_aux`, `test_node_policy_extra_aux_zero_init`. `extra_aux_dim=0`의 비트 동치는 기존 `test_learn_parity.py` 그대로 통과 |
| 3 | 모듈 통계 `stats()` -> `metrics.jsonl`의 `module.<이름>.<키>` | 해결 | `test_module_stats_m2c_and_m7a`, M1 창 규약은 `test_m1_with_voronoi_mask_partitions_nodes_on_real_env`, 학습 행 키는 결합 스모크(5절 표의 "모듈 통계 키" 열) |
| 4 | 행동 번호 -> 칸 사상 `action_cells`, M1 + M5m | 해결 | `test_m1_with_voronoi_mask_partitions_nodes_on_real_env`(실제 환경 4대 3결정, 노드 마스크 [4, K], 대표 칸 서로소, 모든 로봇 최소 1노드), 결합 스모크 `m1_nodes + voronoi_mask` |
| 5 | 단계 실행 E1 -> E2(`train.init_checkpoint`, `run.run_stages`) | 해결 | `test_m2c_two_stages_e2_starts_from_e1_weights`(lr 0에서 E2 마지막 가중치 = E1 가중치, 비트 동일), 프리셋 `m2c_bc_warmstart`·`m2c_bc_only`가 `run.py`에서 완주 |
| 6 | 평가 쪽 spec 반영(평가 전용 목록, `spawn_mode`, 팀 크기) | 부분 | (a) `LinkSpec.eval_only_*`를 공정성 L6·M7a가 쓴다. `levels.classify_condition`은 F1 소유 파일이라 바꾸지 않았고 2x2 분류는 학습 목록에서만 도출한다(2절 6). (b) `--spawn-mode` 해결. (c) 학습기 평가는 spec `team.n_robots`, 하네스는 `--agents`가 학습 팀 크기와 다르면 경고·기록(강제하지 않음) |
| 7 | 결과 행 메타데이터(`ROW_META_KEYS`) | 해결 | `test_rows_of_learned_checkpoint_and_baseline_share_meta_keys`(같은 실행의 기준선 행과 학습 행의 키 집합이 같음), `test_needs_teacher_rule_from_module_metadata` |
| 8 | 전송 계층·환경 읽기 접근자, M7b 전환 | 해결(F1 종료 뒤) | `test_transport_and_env_public_accessors`, 기존 M7b 시험(가짜 환경은 예전 경로) 통과 |
| 9 | 정리(레지스트리 설명, 참조서, 계약서) | 해결 | 레지스트리 `frontier_nodes` 설명에서 "방문 여부"를 "팀원 근접"으로 바꿈, 계약서 11절, 참조서 1·2·3·7·9·10절 |
| 10 | 결합 통합 시험(실제 환경 CPU 스모크) | 해결 | `test_combination_smoke_trains_and_evaluates`(4개, 4대 3업데이트), `test_m2c_two_stages...`, 5절 표. 결합 불가 M2b + M1은 R3·R4 오류로 막힘(4절) |
| 11 | 전 프리셋 스모크 표 | 해결 | `scripts/gen2/smoke_all_presets.py`, 5절 표(학습 arm 17개 모두 완주·평가) |
| 12 | legacy 규약 ACK 10초 연결(학습·평가 경로) | 해결 | `test_legacy_conditions_use_ack_10s_in_training_and_evaluation_paths`(하네스 `make_protocol`, 평가기 조건 `legacy_rate100`·`legacy_loss30`, 학습 기본 표본기, M7a) |
| 13 | 기준선 변형 `r0b_cost_utility_norm`(R0b_norm) 등록과 프리셋 | 해결 | `test_r0b_norm_variant_registered_and_preset_valid`. 원문 충실 `r0b_cost_utility` 설명에 "소규모 팀에서는 R0와 같은 목표를 내는 것이 원문 동작" 추가 |

### 이번에 찾아 고친 기존 결함(요구 목록 밖, 결합 스모크로 드러남)

1. **학습 중 선택 평가가 학습 조립의 모듈 객체를 공유했다.** 평가 에피소드의 `reset`·`build`가 학습 롤아웃의 에피소드 상태를 덮었다.
   4대 3업데이트 스모크에서 M7b가 2번째 업데이트의 선택 평가 뒤 `RuntimeError: link_state_features: transport message ledger shrank`로
   멈췄다(3대 2업데이트에서는 평가가 마지막이라 드러나지 않음). 같은 이유로 그 뒤 저장된 `state.pt`의 모듈 상태가 평가 상태였을 수
   있다(재개 재현성 위험). 수정: `evaluate_policy`가 메모리의 조립을 받으면 깊은 사본(`evaluate.isolated_bundle`)으로 평가한다.
2. **M2c E1 데이터셋이 4대 팀에서 멈췄다.** `DAggerDataset`은 관측을 float16으로만 저장했는데 4대 팀에서 관측 채널 4가 1/3, 2/3을
   담아 `ValueError: obs values are not exact in float16`이 났다. 수정: 정확하지 않은 묶음만 float32로 둔다(값 보존). 기존 시험
   `test_dagger_dataset_and_beta`의 "오류" 단언을 새 규칙(값 보존)으로 바꿨다.

## 2. 설계 결정과 이유

1. **모듈 옵션의 정식 이름은 `module_options`.** L1(M1)이 이미 이 이름을 읽었고 L2의 `module_args`는 별칭으로 합친다(설정층
   `MethodSpec.from_dict`, 학습기 `spec_adapter.adapt`, 조립 `normalize_method` 세 곳 모두 같은 규칙: `module_options` 우선, 다른 값은
   경고). L2 모듈의 `module_args()`와 `bc_runner.runner_args()`는 두 이름을 모두 읽게 최소 수정했다.
2. **우선순위: spec 옵션 > 레지스트리 `factory_kwargs` > 생성자 기본값.** 학습기가 정하는 인자(환경 크기, 채널 수, `aux_dim` 등)는
   옵션으로 바꿀 수 없게 막았다(조립 결과와 어긋나는 정책을 만들지 않게).
3. **해시 불변.** 새 필드 4개(`method.module_options`, `train.init_checkpoint`, `link.eval_only_profiles`, `link.eval_only_protocols`)는
   빈 기본값이면 설정층 `spec_sha256`과 학습기 `LearnConfig.spec_sha256` 양쪽에서 뺀다(`HASH_DROP_IF_DEFAULT`, 두 목록이 같은지 시험).
4. **보조 벡터.** 환경 `aux`와 모듈 `aux`를 정책 안에서 나누고 모듈 몫은 0 초기화한 편향 없는 선형층으로 받는다. 이 층은 마지막에
   만들어 같은 시드의 공유 파라미터 값이 B0와 같다. M1 정책(`NodeAttentionPolicy`)과 M2b 정책도 같은 규칙을 받게 했다.
5. **단계 실행은 실행기에서.** `spec_adapter.adapt`(코어 한 단계)는 `["ppo"]`만 받는 규칙을 유지하고, `run.run_stages`가 E1(`bc_runner`)과
   E2(코어 + `init_checkpoint`)를 잇는다. E2는 원래 spec에 두 값만 바꾼 파생 spec을 쓰므로 학습기 해시는 원래와 다르다. 그래서
   원래 arm의 설정층 해시를 `stages.arm_spec_sha256`으로 기록하고 결과 행 `spec_sha256`은 이 값이다.
6. **평가 전용 목록과 2x2 분류.** 지시는 `classify_condition`도 같은 목록을 쓰게 하라고 했지만 그 파일(`levels.py`)은 F1 소유였고
   이 작업 시작 시점에 수정 중이었다. 2x2 칸은 학습 목록에서 자동 도출되므로 평가 전용 목록이 칸을 바꿀 이유도 없다. 대신 공정성 L6이
   (1) 평가 전용 목록과 학습 목록의 겹침(오류), (2) 어느 목록에도 없는 평가 조건(경고, 예: legacy 사다리)을 알린다. 빈 목록은 "선언 안 함"이며
   M7a는 계획서 5.3절 기본 배정으로 누수를 점검한다(이전 동작 유지).
7. **결과 행 정보 등급 규칙.** `info_class`(조립 등급 합)와 `needs_teacher_at_inference`(평가 때 불리는 모듈·정책의 메타데이터)를 따로
   둔다. M2a·M2b는 실행 때 R1 출력이 필요하고 M2c는 손실만이라 필요 없다. 기준선은 `self`, 교사 불필요, 파라미터 0.

## 3. 기본 해시 불변 확인

- 작업 시작 직후 모든 프리셋 23개의 설정층 해시와 학습기 해시를 기록했다(스크래치 파일). 변경 뒤 기존 23개 모두 설정층 해시가 같았다
  (`changed []`). 대표 4개(b0_nominal, m1_nodes, m2c_bc_warmstart, m7a_degradation_training)는 두 해시 값을 시험에 고정했다
  (`test_default_hash_unchanged_and_new_fields_dropped`, m2c_bc_warmstart의 학습기 해시는 `adapt`가 단계 spec을 거부하므로 설정층 해시만).
- 새 프리셋 `r0b_cost_utility_norm`은 새 해시다. 프리셋 설명 문구 변경(`r0b_cost_utility`)은 spec에 들어가지 않는다.

## 4. 결합 불가 조합의 선언 점검

- M2b(`residual_logits`) + M1(`node_codec`): 칸 공간 사전이라 노드 공간과 맞지 않는다. 레지스트리 선언(`conflicts=("node_codec",)`,
  `requires=("slot:decoder=cell_codec",)`)이 그대로 맞다. `validate()` 오류 메시지: "R4 'residual_logits'과 'node_codec'은 함께 쓸 수 없다.
  (둘 중 하나를 뺀다)", "R3 'residual_logits'의 필요 조건 'slot:decoder=cell_codec' 미충족: method.decoder이 'cell_codec'가 아니다".
  학습기 조립은 `AssemblyError: 'residual_logits'과 'node_codec'은 함께 쓸 수 없다(conflicts).`로 멈춘다(실행 출력).
- M2c(`bc_aux`) + M1: (2026-11-19 F2, X4a-06) **미지원 조합으로 선언했다.** `bc_aux`가 `slot:decoder=cell_codec`를 요구하고
  `node_codec`과 충돌하도록 레지스트리에 등록해 `validate()`와 `assemble()`이 학습 시작 전에 "M1+M2c 미지원, 노드 대표 칸과
  교사 칸 매핑이 필요(후속 과제)"라는 오류를 낸다. 프리셋 `m1_m2a_nodes_guided`, `combo_m1_m2a_m3`는 M2c를 쓰지 않아 영향이 없다
  (`tests/gen2/test_f2_modules.py`).

## 5. 전 프리셋 스모크 표(학습 arm 17개, CPU, 로봇 4대, 3업데이트, 평가 5결정)

명령: `python scripts/gen2/smoke_all_presets.py --out-root <스크래치> --robots 4 --updates 3 --markdown <표>`(전체 약 113초).
규모: 학습 지도 2장, 선택 지도 1장, 롤아웃 8결정, 에피소드 상한 8, 업데이트 3회(2번째 업데이트 뒤 선택 평가, 그 뒤 학습 계속),
평가는 `eval_suite.py --policy gen2:<선택 체크포인트> --split val_v2 --seeds 0 --max-maps 1 --horizon 5 --link-profile wifi5_office`.
**결과 해석 금지**(성능이 아니라 끝까지 도는지와 기록 키를 본다). 결정당 시간은 `capacity.json`의 `per_decision_s.decision_total`
(환경 step·모듈·정책 포함, 첫 호출 JIT 포함, CPU 2스레드)이다.

| 프리셋 | 완주 | 평가(5결정) | 파라미터 수 | 결정당 시간(ms) | 무효 목표(학습/평가) | 모듈 통계 키 |
|---|---|---|---|---|---|---|
| b0_nominal | 예 | 예 | 746,210 | 70.3 | 0 / 0 | - |
| m1_nodes | 예 | 예 | 782,561 | 21.2 | 0 / 0 | frontier_nodes.{robot_states, clip_robot_frac, dropped_cluster_frac, fallback_frac} |
| m1_m2a_nodes_guided | 예 | 예 | 782,881 | 23.5 | 0 / 0 | frontier_nodes.* |
| m2a_guidance_channels | 예 | 예 | 747,938 | 72.5 | 0 / 0 | - |
| m2b_residual_logits | 예 | 예 | 746,210 | 73.4 | 0 / 0 | - |
| m2c_bc_warmstart(E1 -> E2) | 예 | 예 | 746,210 | 66.1 | 0 / 0 | bc_aux.{bc_loss, teacher_agree, minibatches, weight, rollout_agree, rollout_valid_frac, teacher_rows, teacher_seconds} |
| m2c_bc_only(E1) | 예 | 예 | 746,210 | 기록 없음(주 1) | 0 / 0 | - |
| m3_privileged_critic | 예 | 예 | 1,421,858 | 114.0 | 0 / 0 | - |
| m7a_degradation_training | 예 | 예 | 746,210 | 66.4 | 0 / 0 | link_randomizer.{episodes, profile.*, protocol.*}, message_dropout.{episodes, mean_drop_prob, episodes_ended, map_drops} |
| m7b_link_state_obs | 예 | 예 | 746,786 | 66.0 | 0 / 0 | link_randomizer.* |
| combo_m1_m2a_m3 | 예 | 예 | 800,770 | 22.9 | 0 / 0 | frontier_nodes.* |
| b0_degradation_matched | 예 | 예 | 746,210 | 68.3 | 0 / 0 | link_randomizer.* |
| b0_budget_x5 | 예 | 예 | 746,210 | 66.1 | 0 / 0 | - |
| m5m_voronoi_mask | 예 | 예 | 746,210 | 66.5 | 0 / 0 | voronoi_mask.{calls, robot_decisions, fallbacks, fallback_rate, overlap_cells} |
| smoke | 예 | 예 | 746,210 | 67.1 | 0 / 0 | - |
| pilot | 예 | 예 | 746,210 | 73.3 | 0 / 0 | - |
| full | 예 | 예 | 746,210 | 69.8 | 0 / 0 | - |
| (프리셋 아님) m1_nodes + voronoi_mask(euclidean) | 예 | 예 | 782,561 | 24.2 | 0 / 0 | frontier_nodes.*, voronoi_mask.* |

- 주 1: `bc_runner`(E1 전용)의 용량 기록에는 PPO 결정 루프가 없어 `decision_total`이 없다(표 스크립트는 0.0으로 찍음). E1 결정 수는
  `capacity.json`의 `env_decisions_bc`에 따로 있다.
- "-"는 그 조립에 `stats()`를 가진 모듈이 없다는 뜻이다(B0, M2a, M2b, M3, budget 요인). M2a 관측 모듈과 M3 critic에는 이번에 통계를
  더하지 않았다(지시 목록 밖).
- 같은 표를 3대 2업데이트로도 돌렸다(17개 모두 완주·평가, 전체 약 63초). 그때는 선택 평가가 마지막 업데이트라 1절의 결함 1이 드러나지
  않았다.
- 스모크 규모에서는 모듈이 실제로 일하지 않을 수 있다(예: M7a `map_drops` 0, M5m가 한 성분에 2대 이상일 때만 분할). 표는 경로가
  끝까지 이어지는지만 보여 준다.

## 6. 수정한 파일과 줄 수 변화(작업 전 -> 후)

| 파일 | 줄 수 | 내용 |
|---|---|---|
| `sim2d_gen2/experiment/spec.py` | 734 -> 811 | `MethodSpec.module_options`(+`module_args` 별칭), `TrainSpec.init_checkpoint`, `LinkSpec.eval_only_*`, `HASH_DROP_IF_DEFAULT`, `merge_module_options`, 점 표기 예외 |
| `sim2d_gen2/experiment/registry.py` | 386 -> 423 | R8 점검(`check_module_options`), `frontier_nodes` 설명 정정, `r0b_cost_utility_norm` 등록, `VARIANT_PLAN_IDS` |
| `sim2d_gen2/experiment/fairness.py` | 542 -> 586 | L6(평가 전용 목록), F8 판정이 모듈 옵션을 고려 |
| `sim2d_gen2/experiment/describe.py` | 163 -> 195 | `module_options_rows`, `module_options_table`, 요약표 "모듈 옵션" 줄 |
| `sim2d_gen2/experiment/presets.py` | 152 -> 155 | `r0b_cost_utility_norm`, `r0b_cost_utility` 설명 |
| `sim2d_gen2/experiment/__init__.py` | 32 -> 32 | `module_options_table` 내보내기 |
| `sim2d_gen2/learn/spec_adapter.py` | 313 -> 370 | 새 키 기본값, 별칭 합치기, 해시 제외, 단계 거부 메시지 갱신 |
| `sim2d_gen2/learn/assembly.py` | 247 -> 316 | 옵션 전달·점검(`check_option_keys`), `build_policy`의 `extra_aux_dim` |
| `sim2d_gen2/learn/policies.py` | 242 -> 274 | `SpatialPolicyV2.extra_aux_dim`, `_aux_parts`, `_add_aux` |
| `sim2d_gen2/learn/protocols.py` | 267 -> 287 | `StepContext.action_cells`, `ActionCodec.action_cells`, `stats`·`on_episode_end` 규약 설명 |
| `sim2d_gen2/learn/rollout.py` | 360 -> 403 | `action_cells` 계산, `collect_module_stats`, `on_episode_end` 호출, 기본 표본기의 legacy 규약 |
| `sim2d_gen2/learn/trainer.py` | 377 -> 428 | `init_checkpoint`(`load_init_checkpoint`), 모듈 통계 행, `stage_info` 기록 |
| `sim2d_gen2/learn/run.py` | 50 -> 131 | `run_stages`(E1 -> E2), `arm_spec_sha256` |
| `sim2d_gen2/learn/evaluate.py` | 298 -> 371 | 행 메타데이터(`row_metadata`, `needs_teacher_at_inference`), 평가 조립 사본, legacy 규약, 체크포인트 `extra` |
| `sim2d_gen2/learn/env_factory.py` | 173 -> 180 | `protocol_config(..., profile=)` legacy ACK |
| `sim2d_gen2/learn/buffer.py` | 178 -> 178 | 모델에 `extra_aux_dim`만 있어도 `aux`를 넘김(한 줄) |
| `sim2d_gen2/learn/testing.py` | 310 -> 320 | `random_batch`·`assert_policy_matches_b0`가 모듈 보조 벡터를 다룸 |
| `sim2d_gen2/learn/smoke.py` | 신규 110 | 프리셋 스모크(학습 -> 평가) |
| `sim2d_gen2/learn/modules/b0.py` | 39 -> 44 | `CellCodec.action_cells` |
| `sim2d_gen2/learn/modules/m1_nodes.py` | 730 -> 771 | `FrontierNodes.stats`, `NodeCodec.action_cells`, 정책 `extra_aux_dim`, 설명 갱신 |
| `sim2d_gen2/learn/modules/m2_guidance.py` | 625 -> 648 | `module_args()`가 `module_options`도 읽음, `ResidualLogitPolicy.extra_aux_dim`, `BCAuxLoss.stats`, DAgger float32 보존 |
| `sim2d_gen2/learn/modules/m5_partition_mask.py` | 149 -> 158 | `ctx.action_cells`로 노드 공간 판정 |
| `sim2d_gen2/learn/modules/m7_degradation.py` | 343 -> 401 | `stats`·`on_episode_end`, 빈 평가 전용 목록 처리, legacy 규약, 공개 접근자 사용 |
| `sim2d_gen2/learn/modules/bc_runner.py` | 332 -> 347 | `module_options.bc_runner`, `stage_info`, E2 모듈 통계, "코어 경로 권장" |
| `sim2d_gen2/transport.py` | (F1 뒤) +44 | 읽기 접근자 5개 |
| `sim2d_gen2/env.py` | (F1 뒤) +23 | `_gen2_last_map_rx` 기록(동작 불변), `last_map_rx_s`, `wire_state`, `transport` |
| `scripts/gen2/eval_suite.py` | 452 -> 537 | `ROW_META_KEYS`, `row_meta`, `--spawn-mode`, 팀 크기 경고, legacy 규약, `BASELINE_VARIANTS`, 정책 호출 시간 |
| `scripts/gen2/smoke_all_presets.py` | 신규 68 | 전 프리셋 표 |
| `tests/gen2/test_i1_integration.py` | 신규 389 | 24개 시험 |
| `tests/gen2/test_learn_assembly.py` | +2 | `aux_dim`·`extra_aux_dim` 분리 단언 |
| `tests/gen2/test_m2_guidance.py` | +3 | DAgger float32 보존 단언 |

## 7. 노트북 작성자(N1, N2)가 알아야 할 것

- **필드 이름**: `method.module_options`(정식, 점 표기로 새 키 가능), `train.init_checkpoint`, `link.eval_only_profiles`,
  `link.eval_only_protocols`. 노트북 10에서 옵션 표는 `from sim2d_gen2.experiment import module_options_table`.
- **실행 규약**: 학습 시작 셀은 계속 `python -m sim2d_gen2.learn.run --spec ...`. 이제 `train.stages`가 `["bc_pretrain", "ppo"]`이면
  같은 명령이 E1(`<이름>_e1`) 뒤 E2를 돈다. `RESULT` 줄에 `e1_run_name`, `e1_checkpoint`가 더해진다. E2 재개는 E2 이름으로.
  `m2c_bc_only`도 같은 명령으로 돈다(이전에는 거부되었다).
- **`metrics.jsonl`**: train 행에 `module.<이름>.<키>`. 단계 실행의 E2에는 `mode="init"` 행 하나(초기 가중치 출처).
- **결과 행 키**: 학습·기준선 모두 `method_name`, `spec_sha256`, `info_class`, `needs_teacher_at_inference`, `decoder`, `params`,
  `per_decision_inference_ms`, `training_seed`, 그리고 `env.spawn_mode`. gen2 행의 `policy_meta`에 `trained_n_robots`,
  `trained_spawn_mode`. 노트북 13은 `spec_sha256`(arm)과 `training_seed`(층)로 묶고, `info_class`와 `needs_teacher_at_inference`를
  따로 표시한다.
- **하네스**: `--spawn-mode`(선택). 정책마다 배치가 다르면 오류로 멈춘다. `r0_cost_utility_norm`을 `--policy`로 쓸 수 있다.
- **M7b 체크포인트 형식이 바뀌었다**(`extra_aux_embed` 층, `aux_embed` 입력 폭). 이번 변경 전 M7b 체크포인트는 읽을 수 없다.
  프로젝트 기본 출력 위치(`model/`)에는 gen2 실행이 없었다.
- **평가 조립 사본**: 학습 중 선택 평가의 모듈 통계는 학습 행에 섞이지 않는다.

## 8. 원본 무변경 확인

작업 시작과 끝에 `git status --short -- env.py train.py model.py episode_runtime.py sim2d controllers planners safety scripts`를
실행했다. 두 번 모두 ` M scripts/legacy_control_baselines.py`(작업 전부터)와 `?? scripts/gen2/`(gen2 쓰기 허용 폴더)만 나왔다.
`sim2d_gen2/` 전체는 git에 추적되지 않는 폴더라 git으로 파일별 변경을 보일 수 없다(6절 표가 변경 목록이다). 노트북, `nbtools/`, `assets/`는
건드리지 않았다.

## 9. 확인하지 못한 것

- GPU 학습, 16대 팀 처리량, 실제 학습 성능(D95 등). 스모크는 CPU 2~4대뿐이다.
- `MA_SLAM_GEN2_OUT_ROOT` 등 다른 출력 뿌리에 이번 변경 전 형식의 M7b 체크포인트가 있는지.
- E2 재개(`--resume`) 경로: 2026-11-19 F2에서 CPU 스모크로 확인했다(`tests/gen2/test_f2_resume.py`, E2 1업데이트 뒤 멈춤과 재개).
- M2c + M1(노드 코덱) 결합: 2026-11-19 F2에서 미지원으로 선언했다(4절).
- (F2 추가) 예산·실행 manifest·평가 공급기 검사·실제 학습 분포 분류·조건 난수 하위 스트림은 `20261119_f2_fixes_notes.md`에 있다.
- 평가 조립 사본(`copy.deepcopy`)이 앞으로 추가될 모듈(예: 외부 자원 핸들을 가진 모듈)에서도 복사 가능한지. 지금 등록된 모듈은 모두
  복사되었다(전 프리셋 스모크).
- 학습 롤아웃의 `state.pt`가 결함 1 수정 전에 평가 상태를 담았을 가능성은 코드 판독에 근거한 추정이며 재개 시험으로 재현하지 않았다.
