# MA-SLAM-Goal-Selection TMC 논문용 검증된 사실·수치 장부 (claims ledger)

작성일: 2026-11-14. 대상: `C:\AIMLAB\projects\MA-SLAM-Goal-Selection` 신세대 연구(패킷 수준 transport 통신, 노트북 06/07/08). 이 장부는 초안 작성자가 원고에 쓸 수 있는 값의 장부다. **장부에 없는 값은 원고에 쓰지 않는다.** 값은 원문 그대로의 소수 자릿수를 유지했고, 다른 조건의 값을 섞거나 반올림해서 바꾸지 않았다.

## 사용 규칙

- 항목 ID: **S** = 시스템·실험 설정, **P** = 사전등록의 고정 규칙(설계), **R** = 결과와 현재 상태, **X** = 철회·반박된 주장(원고에 쓰면 안 됨), **N** = 찾지 못함 또는 존재하지 않음.
- 상태 값: `confirmatory`(사전등록 확증 패스의 결과; **이 장부에는 해당 항목이 없다**), `exploratory`(탐색적), `single-seed`(학습 시드 1개), `refuted`(철회), `pending`(미완). 코드·산출물로 확인한 구조적 사실은 "구조적 사실"/"설정 사실"로 표기.
- 모든 결과 항목은 조건(지도 분할, 지도 계열, 학습 시드, 평가 시드·에피소드 수, 조건 ID, 체크포인트 종류)을 함께 적었다. **별도 표시가 없으면 지도 분할은 validation(학습 중 `best` 선택에 이미 쓰인 3지도)이고 체크포인트는 `best`다.**
- 검증 방법: 문서의 수치는 가능한 한 `results/active_exploration/posttraining/` 및 `runs/active_exploration/`의 원자료(`results.jsonl`, `analysis.json`, `metrics.csv`, `producer_admissibility.json`, `training_config.json`)로 재계산해 일치를 확인했다. 재계산하지 못한 값은 항목에 "미확인"으로 적었다. 원자료와 문서가 다른 곳(예: 13/14 대 8/14)은 둘 다 적고 차이를 표시했다.
- 줄 번호 표기 `문서:L줄`은 아래 파일의 줄 번호다. 프로젝트 파일은 수정하지 않았다.

## 경로 약어 (모두 `C:/AIMLAB/projects/MA-SLAM-Goal-Selection/` 기준)

| 약어 | 파일 |
|---|---|
| PRE | `docs/research/proposal/20261110_tmc_confirmatory_preregistration.md` |
| TASK-162 | `docs/research/log/TASK-162_local-frontier-fairness-audit_20261106-232202+0900.md` |
| TASK-163 | `docs/research/log/TASK-163_network-profile-tick-audit_20261106-232530+0900.md` |
| TASK-164 | `docs/research/log/TASK-164_logistics-failure-diagnosis_20261107-151824+0900.md` |
| TASK-165 | `docs/research/log/TASK-165_inference-cycling-fix_20261107-154130+0900.md` |
| TASK-166 | `docs/research/log/TASK-166_confidence-hybrid-inference_20261107-165200+0900.md` |
| TASK-167 | `docs/research/log/TASK-167_h1-h2-root-cause-analysis_20261107-173702+0900.md` |
| TASK-168 | `docs/research/log/TASK-168_recalibrated-h1-h2_20261107-174800+0900.md` |
| TASK-169 | `docs/research/log/TASK-169_training-ensemble-ucb_20261108-015700+0900.md` |
| TASK-170 | `docs/research/log/TASK-170_independent-ensemble-ucb-audit_20261108-021100+0900.md` |
| TASK-173 | `docs/research/log/TASK-173_exploration-diagnostics_20261109-135500+0900.md` |
| TASK-174 | `docs/research/log/TASK-174_rule-overlay-diagnosis_20261110-125800+0900.md` |
| TASK-176 | `docs/research/log/TASK-176_tmc-system-analysis_20261110-143000+0900.md` |
| TASK-180 | `docs/research/log/TASK-180_gate-a3-recheck-and-gate3-precalibration_20261111-140228+0900.md` |
| TASK-181 | `docs/research/log/TASK-181_seed7-b0-weakness-diagnosis_20261111-180000+0900.md` |
| TASK-182 | `docs/research/log/TASK-182_training-signal-saturation_20261111-190000+0900.md` |
| TASK-183 | `docs/research/log/TASK-183_producer-admissibility-gate_20261112-003000+0900.md` |
| TASK-186 | `docs/research/log/TASK-186_axis-e-implementation_20261112-1400+0900.md` |
| AUDIT-184 | `docs/research/log/AUDIT-184_termination-redesign_20261112-0500+0900.md` |
| AUDIT-185 | `docs/research/log/AUDIT-185_axis-e-preregistration-and-implementation_20261112-1400+0900.md` |
| AUDIT-185R | `docs/research/log/AUDIT-185R_axis-e-reaudit_20261112-1430+0900.md` |

원자료 폴더 약식: `results/active_exploration/posttraining/<폴더>`(예: `TASK180_gate3_precalibration_20261111`), `runs/active_exploration/iotj_training/<run>`, `runs/active_exploration/{confirmatory_producers.json, producer_admissibility.json, axis_e_state.json}`.

## 이 장부의 구성

A. 시스템·실험 설정(S-01~S-12) → A'. 사전등록 설계(P-01~P-07) → B. 결과(R-01~R-73) → C. 철회·반박(X-01~X-23) → D. 찾지 못함(N-01~N-16) → E. 원고에 쓰기 전 반드시 알아야 할 것.

## 한눈에 보는 상태(세부는 E절과 각 항목)

- 보류 분할: 한 번도 열리지 않음. 확증(confirmatory) 결과 항목: 0개.
- 1차 가설 H1: 판정 없음(pending). 3시드 관문 3은 무익 판정(`R_val`=0.4202, 부호 일관성 2/3).
- 학습 정책 대 비학습 `local_frontier`(`R1`): validation 15짝 평균 D95 113.6222(`P`) 대 58.8667(`R1`), 학습 정책이 이기는 조건 없음.
- 축 E: 중단, 측정 0건.

---

## A. 시스템·실험 설정 (S 항목)

모든 S 항목의 상태는 "구조적 사실(설정값)"이며 confirmatory/exploratory 구분의 대상이 아니다. 값은 실제 producer의 `training_config.json`(`runs/active_exploration/iotj_training/20261109_141441_c9541bd60806/training_config.json` = `none` 시드 7, `.../20261109_174744_ca8dc52badef/training_config.json` = `ensemble_ucb` 시드 7)과 코드를 대조해 확인했다. 두 설정의 차이는 `exploration_mechanism`과 `map_manifest` 경로뿐이다(PRE:L380-381).

**S-01. 팀 규모와 환경 변형.**
- 값: 로봇 16대(`num_agents=16`), `env_variant="component"`(통신 성분 단위 belief), `obs_mode="local"`, `neighbor_obs="knn"`(`knn_k=8`), `execution_mode="grid"`, `delivery_mode="transport"`, `relay_policy="none"`, `fault_preset="none"`, `comm_preset="mesh"`, `comm_json={"enabled": true, "require_los": false}`, `spawn_mode="random"`, `spawn_clearance_cells=1`(catalog 값 0을 쓰지 않음, PRE:L133), 지도 트랙 `density_matched`(agents_profile 16).
- 출처: `training_config.json`(위 경로); `sim2d/iotj_training.py:23-31`(`research_training_options`: `training_options(team_size, 'component_range', ...)` 위에 `relay_policy='none'`, `comm_json`, `delivery_mode='transport'`, `transport_json` 덮어씀); `sim2d/scale_suite.py:21-35`; `scripts/run_seed_expansion.py:40-66`. "(16대, `component`, `local`, `knn`, `grid`, `transport`, `target_coverage=0.95`, ...)"(PRE:L103)
- 상태: 설정 사실.

**S-02. 지도 계열과 분할 개수(16대 프로필, catalog `assets/map/scale_suite_v1_20261023/catalog.json`).**
- 값: 지도는 모두 합성 절차 생성(`procedural synthetic industrial-style layout; not a real building`) 160x240 셀, 해상도 0.4 m/cell(64 m x 96 m), 16대 프로필 폭 96 m 높이 64 m. 분할 개수: **train 9**(office, factory, logistics 각 3개: 건물 생성 시드 11000, 11001, 11002), **validation 3**(office, factory, logistics 각 1: 21000), **test_id 3**(각 1: 31000), **test_family 1**(`synthetic_campus__n016_b41000`, 41000), **test_industrial_sim 3**(Arena: `arena_coarse4__arena_nus_com1/com2/com3_building`, 16대 프로필 없음). catalog 전체 99 레코드(6개 팀 규모 x 분할).
- 자유 칸(`free_cells`): train office 33936/33782/34120, factory 32480/32246/32422, logistics 31571/31305/31601; validation office 33814, factory 31744, logistics 31184; test_id office 33934, factory 32633, logistics 31023; test_family campus 32906; Arena 15935(375x375, 성분 1), 92082(625x625, 성분 36), 48206(500x500, 성분 73). 방/문 수: validation office 53/104, factory 23/44, logistics 14/26; test_id office 54/106, factory 19/36, logistics 16/30; test_family campus 83/149.
- 지도 선택 규약: 학습 중 train 지도는 에피소드 reset마다 무작위 인덱스, validation/평가는 `지도 색인 = 선택 시드 % len(records)`(record 순서 office, factory, logistics) → 선택 시드 20000 = logistics, 20001 = office, 20002 = factory; 스폰 시드는 `numpy.random.default_rng(선택 시드).integers(0, 2**31-1)`.
- 출처: catalog.json(본 장부 작성 시 직접 집계); `sim2d/external_maps.py:226-240`; PRE:L107-118, L122; TASK-162:L52-60.
- 상태: 설정 사실. 훈련에 쓰인 지도는 validation과 다른 건물 그룹(21000 대 11000)이다. test 지도는 어떤 학습·모델 선택·측정에도 쓰이지 않았다(R-71 참조).

**S-03. 셀 크기와 물리 단위 변환.**
- 값: 해상도 0.4 m/cell. 센서 6.0 m → `lidar_radius`=15셀, 결정당 이동 2.0 m → `max_travel_per_decision`=5셀(micro-step 5회), 통신 20.0 m → `comm_range`=50.0셀. 통신은 이진 거리 조건(`require_los=false`). 센싱은 ceil(6.0/0.4-1e-9)=15, 이동은 floor(2.0/0.4+1e-9)=5. 관측 crop 33x33(=13.2 m x 13.2 m, 행동 공간 1089).
- 출처: TASK-163:L125-131; TASK-162:L60; `sim2d/research_environments.py:53-75`(TASK-163 인용); `training_config.json`(`sensor_range_m`=6.0, `travel_distance_m`=2.0, `comm_range_m`=20.0, `local_window`=33). 33x33 = 13.2 m는 이 장부가 33 x 0.4로 계산한 값(문서 직접 인용 아님).
- 상태: 설정 사실. 시간 단위(초, 속도) 변환은 정의되어 있지 않다(R-07).

**S-04. Transport 파라미터.**
- 값: `rate_bps`=1,000,000.0(tick당 비트), `propagation_delay`=0.0(tick), `loss_probability`=0.0, `queue_capacity_bytes`=1,000,000, `mtu`=1500, `ack_timeout`=10.0(tick, 초가 아님), `max_retries`=3(최초 전송 포함 최대 4회 시도), `seed`=학습 시드(7, 13, 29, ...; 학습 시드마다 전송 난수 스트림이 다름, PRE:L363-374). 단편화 헤더 12 byte(TASK-163:L92). 환경 전송 clock은 `_transport_share` 호출당 1 tick(TASK-163:L70).
- 출처: `training_config.json`의 `transport_json`; `sim2d/iotj_training.py:27-30`; TASK-163:L91-94; PRE:L363-374.
- 상태: 설정 사실. 손실률 0에서도 재전송과 no_route가 발생한다(R-08).

**S-05. 지평, 성공 기준, 에피소드 종료.**
- 값: 지평 H=1200 결정(`max_episode_steps=1200`), 목표 탐색률 `target_coverage=0.95`. 종료: `coverage >= 0.95`이면 `terminated`(`env.py:882-883`), 지평 도달 또는 활동 로봇 소실이면 `truncated`. coverage는 비SHUTDOWN 로봇 belief union의 자유 칸 비율(source evaluation mask). 1차 지표 D95는 성공 에피소드에서 `steps`와 같고 검열 시 D95:=1200.
- 출처: `training_config.json`; `env.py:882-885`(AUDIT-184:L37-39); TASK-162:L120-127; PRE:L47-49, L135-141.
- 상태: 설정 사실.

**S-06. PPO 하이퍼파라미터(100 업데이트 학습 설정).**
- 값: `total_updates`=100, `rollout_steps`=128, `ppo_epochs`=4, `minibatch_size`=512, `lr`=3e-4, `gamma`=0.99, `gae_lambda`=0.95, `clip_coef`=0.2, `value_clip_coef`=0.2, `value_loss_coef`=0.5, `max_grad_norm`=0.5, `target_kl`=0.035, `hidden_dim`=96, `entropy_coef_start`=0.030 → `entropy_coef_end`=0.006, `eval_interval`=10, `num_eval_episodes`=3. 총 환경 결정 수 = 100 x 128 = 12,800/run(에이전트 예산 16 x 100 x 128 = 204,800). 학습률과 엔트로피 계수의 감쇠식: `frac = 1 - (k-1)/total_updates`, `entropy_coef = end + (start - end) x frac`, `lr_now = lr x max(0.10, frac)`(k = 업데이트 번호; 업데이트 100에서 lr = 3e-5).
- 출처: `training_config.json`; `train.py:53-123`(`PPOConfig`), `train.py:774-776`(감쇠식); `scripts/run_seed_expansion.py:40-66`(`TOTAL_UPDATES=100`, `ROLLOUT_STEPS=128`, `lr=3e-4`, `eval_interval=10`, `num_eval_episodes=3`); TASK-182:L52(학습률 3e-4에서 3e-5로 감쇠); PRE:L103.
- 상태: 설정 사실. 학습은 GPU(`cuda=true`). PPO 입력 검증 평가는 greedy argmax이며 학습 중 수집은 `dist.sample()` 샘플링(AUDIT-184:L53).

**S-07. 학습 중 탐색 기구(`ensemble_ucb`, `mean_only`, `random_tilt`)의 설정.**
- 값: `ensemble_size`=5, `ensemble_beta`=1.0, `exploration_strength_start`=1.0, `exploration_strength_end`=0.0, `ensemble_lr`=3e-4, `ensemble_bootstrap_prob`=0.8, `ensemble_batch_size`=128, `exploration_boundary_kl`=0.035, `exploration_actor_only_tail_updates`=0, `exploration_diagnostics`=false, `ensemble_memory_budget_gib`=2.0, `ensemble_macs_budget`=2.0e12. `none`은 기본값(앙상블 없음). 평가는 모든 설정에서 actor-only greedy(Q나 random tilt를 섞지 않음).
- 출처: `training_config.json`; TASK-169:L137-152, L234; PRE:L20.
- 상태: 설정 사실.

**S-08. 관측 텐서 구성.**
- 값: 로봇당 관측 `obs`: float32 [5, 33, 33]. 채널 0 = 알려진 장애물(overlay 포함, 맵 밖은 장애물로 계산), 채널 1 = 알려진 자유공간(두 채널이 모두 0이면 UNKNOWN), 채널 2 = 자기 위치 마커(중심 1), 채널 3 = KNN 이웃 로봇의 crop 내 상대 위치, 채널 4 = 로봇별 상수 `agent_norm[i]`(전체 crop에 같은 값; `agent_norm`이 무엇의 정규화 값인지는 이 장부에서 확인하지 못함 = 찾지 못함). 보조 입력 `aux`: float32 [46] = KNN 8개 x 5 feature(40) + 자기 상태 one-hot(3) + frontier 힌트(3). 행동 공간 = crop 내 33x33 = 1089 셀 목표(마스크로 무효 행동 제외, 마스크는 보유 belief의 information gain/flow로 생성). 정책: 모든 로봇이 파라미터를 공유하는 masked IPPO(`MARLActorCriticMasked`), 출력은 행동 logits와 상태가치 V 하나. 파라미터 수 746,210(aux 46 포함, TASK-170 독립 산술).
- 출처: `sim2d/kernels.py:618-655`(채널 정의); `sim2d/knn.py:122-137`(`build_aux`); TASK-162:L68, L72, L81; TASK-170:L129-133; `model.py:70-111`.
- 상태: 설정 사실. 채널 2, 4의 의미는 코드로 확인한 이 장부의 서술이며 문서 인용이 아니다.

**S-09. 보상 항과 계수(legacy 프리셋 + `frontier_utility_coef=0` 덮어쓰기).**
- 값: `reward_preset="legacy"` = `RewardConfig()` 기본값(`env.py:149-151`), 덮어쓰기 `reward_json={"frontier_utility_coef": 0}`(기본 0.004 → 0). 항별 계수(`env.py:91-105`): `step_penalty`=-0.03, `invalid_goal_penalty`=-0.60, `no_progress_penalty`=-0.25, `collision_penalty`=-0.35(micro-step 이동 거부마다), `proximity_penalty_near`=-0.12, `proximity_penalty_close`=-0.35, `revisit_penalty`=-0.015(방문 횟수 6에서 절단, 최대 -0.09, TASK-165:L79), `travel_cost`=-0.01(이동 micro-step마다), `free_cell_reward`=0.12, `obstacle_cell_reward`=0.03, `frontier_utility_coef`=0.004(0으로 덮어씀), `path_length_coef`=-0.004, `team_delta_free_coef`=0.01, `success_bonus`=35.0. TASK-162가 적은 legacy 기본값: step -0.03, no-progress -0.25, collision -0.35, revisit -0.015, travel -0.01, success +35. 결과의 reward는 에피소드 누적(비할인) 보상의 로봇 평균(`scripts/task154_posttraining.py:252, 266-280`). 보상 항별 분해는 저장되어 있지 않다(TASK-162:L139).
- 출처: `env.py:91-105`, `env.py:149-151`; `sim2d/presets.py`; TASK-162:L131-139; PRE:L103.
- 상태: 설정 사실. 속도에 반응하는 보상 폭은 총보상 약 +200 중 약 +40 규모라는 근사는 AUDIT-184:L81(구간 평균 차이에서 읽은 근사, 항별 분해 없음).

**S-10. 학습 시드 목록과 producer.**
- 값: 등록 학습 시드 7, 13, 29(원 사전등록 3개), 31, 37, 41, 43(부록 B.2 확장 4개) = 7개, 기구 `none`과 `ensemble_ucb` 각각. 단일 시드 탐침: `mean_only`, `random_tilt` 시드 7만. producer 14개: `none` s7 `20261109_141441_c9541bd60806`, s13 `20261111_022017_dd0991c1dc22`, s29 `20261110_221134_f989fb452dec`, s31 `20261112_001008_3e8b94eb243f`, s37 `20261112_001008_bdfb9ce5d4cb`, s41 `20261112_001009_74e81d0a2e52`, s43 `20261112_001010_c12e519f4377`; `ensemble_ucb` s7 `20261109_174744_ca8dc52badef`, s13 `20261110_141508_5d55ae8faea7`, s29 `20261110_212316_76ccac14233f`, s31 `20261111_171131_e59ea8566c62`, s37 `20261111_171132_ea0567da5554`, s41 `20261111_171133_b8aab75593cf`, s43 `20261111_171134_0fcb521539a0`. 11-04/11-05 구세대 `none` producer(s7 `20261105_020801_2626ae18e828`, s13 `20261104_174311_2eed00a96372`, s29 `20261104_174312_c3c1a355c34d`)는 노트북 07/08과 TASK-162~168이 쓰는 별개 run이며 학습 로그 지표는 등록 `none` producer와 일치(R-55, R-62).
- 출처: `runs/active_exploration/confirmatory_producers.json`; PRE:L100, L475-479; TASK-183:L57-59; TASK-181:L147-149.
- 상태: 설정 사실. `none` s13의 1차 시도 `20261110_152311_5422bec53558`은 `LOG_TARGET_REACHED_EXIT_UNVERIFIED`로 보존만 하고 사용하지 않음(PRE:L420-433, L442-443).

**S-11. 평가 선택 시드와 짝 정의.**
- 값: 공식 벤치마크(TASK-162, 165~168, 174): 선택 시드 20000, 20001, 20002(각 1 에피소드). 관문 3: 선택 시드 20000~20014(15짝, 지도당 5). 학습 중 검증: 시드 `cfg.seed + 10000 + ep`(ep = 0, 1, 2; 예: 학습 시드 7이면 10007, 10008, 10009). 사전등록의 계획(미실행): `test_id` 30000~30029(30짝, 지도당 10), `test_family` 31000~31009(10짝), Arena 32001~32009(9짝). 짝 = (지도, 스폰 시드). 학습 시드 3개(또는 7개)를 먼저 평균한 뒤 짝 단위로 비를 계산.
- 출처: PRE:L120-133; `train.py:870`; TASK-180:L50-55; TASK-162:L30.
- 상태: 설정 사실. 선택 시드 20000~20014는 `best` 선택에 쓰인 validation 지도 3개 위에서 스폰 시드만 다르다.

**S-12. 비교 조건 정의(사전등록 3절).**
- 값: `B0` = `none` 체크포인트, actor-only greedy argmax, 규칙 없음, `legacy_motion=True`(1차 비교 기준). `P` = `ensemble_ucb` 체크포인트, greedy, 규칙 A와 B(제안 구성, 1차). `A1` = `ensemble_ucb`, greedy, 규칙 없음. `A2` = `none`, greedy, 규칙 A와 B. `A3` = `none`, 온도 1 softmax, 규칙 A와 B. `A4` = `ensemble_ucb`, softmax, 규칙 A와 B. `R1` = 비학습 `local_frontier`, 규칙 없음. 규칙 설정 `CoordinatedEnv`의 `CoordinationConfig(goal_yield=True, passage_priority=True, yield_radius=5.0)`, 나머지 기본값(`lookahead=3`, `corridor_horizon=15`, `max_reselect=2`, `safety_distance=0`, `tiebreak_only=False`, `goal_oracle=False`). 규칙 A 재선택은 같은 학습 정책의 greedy argmax를 제한 마스크에서 재호출. 규칙을 모두 끄고 이동 루프만 켜는 조합은 금지. `mean_only`와 `random_tilt`는 확증 분석에서 제외.
- 출처: PRE:L66-82; TASK-174:L73-85.
- 상태: 설계 사실. TASK-180 관문 3에서 실제 실행된 조건은 `B0`, `P`, `R1`뿐이며 `A1`~`A4`는 실행되지 않았다(TASK-180:L57).

## A'. 사전등록 설계 항목 (P 항목, 결과가 아니라 "미리 고정한 규칙")

사전등록서 `docs/research/proposal/20261110_tmc_confirmatory_preregistration.md`(이하 PRE)의 고정 규칙이다. 사전등록은 2026-11-10 작성되었고 보류 분할이 열리기 전에 부록 A, B, C가 덧붙었다. 원고는 이 규칙의 "계획"과 실제 "실행된 것"을 구분해야 한다(R-69, R-70, R-71).

**P-01. 1차 가설과 1차 지표(단 하나).**
- 값: H1 = "보류 test 지도에서, 제안 구성(학습 시점 `ensemble_ucb`로 학습한 `best` 체크포인트 + 평가 시점 조율 규칙 A와 B)은 같은 지도와 같은 초기 배치에서 평가한 기준 학습 구성(`exploration_mechanism="none"`으로 학습한 `best` 체크포인트, 규칙 없음)보다 95% 탐색률 도달에 필요한 결정 수를 25% 이상 줄인다." 1차 지표 `D95` = 한 에피소드에서 source evaluation mask 기준 비SHUTDOWN belief union의 자유 칸 coverage가 처음 0.95에 도달한 결정 번호. 1차 추정량 `R = (Σ D95(제안)) / (Σ D95(기준))`(짝 단위 평균의 비, 1 미만이면 제안이 빠름), 보조로 짝 차이 평균 `Δ̄ = mean(D95(B0) − D95(P))`. 단위는 결정 수(micro-step, tick, 벽시계 시간은 1차 지표가 아님).
- 출처: PRE:L41, L47-52. "가설은 이 하나뿐이다. 다른 모든 비교는 2차 또는 참조다."(PRE:L43)
- 상태: 사전등록 설계. 사전 고정 사실: "결정 수에 대해 비학습 기준선과의 동등성이나 우월성을 주장하지 않는다"(PRE:L62).

**P-02. 사전 고정 판정 문턱(6절).**
- 값: **성공** = 다음 4개를 모두 충족: (1) `R`의 95% 부트스트랩 신뢰구간 **상한이 0.75 미만**(엄격한 미만, 정확히 0.75면 성공 아님), (2) `Δ̄` 점추정 **20결정 이상**, (3) 학습 시드 부호 일관성 **3/3**, (4) 비열등 관문 G-S, G-C 통과. **실용 우월성 반증** = 신뢰구간 **하한이 0.75 초과**, **유해** = 하한이 1.00 초과, **불확정** = 구간이 0.75를 가로지르거나 부호 일관성 2/3 이하. 관문 G-S = `P`의 1차 집합 풀링 성공률 **0.90 이상** 그리고 짝 차이(`P − B0`) 성공률 95% 구간 하한 **-0.05 이상**. 관문 G-C = 짝 차이 평균 최종 coverage의 95% 구간 하한 **-0.010 이상**. 문턱 25%와 20결정은 이 계획의 지정값이며 기존 프로젝트 상수가 아님(근거: TASK-165의 읽기 난수 3회 반복의 결정 수 폭이 평균의 11.7%, 11.7%, 11.9%이므로 약 2배를 실용 문턱으로 둠). 6.4: validation 사전 보정에서 스폰 시드 변동 계수가 12.5%를 넘으면 보류 분할을 열기 **전에만** 1차 문턱을 변동 계수의 2배로 상향(하향 불가). 6.5 무익 판정: validation 사전 보정에서 `R_val` 점추정이 **0.60 초과**하거나 학습 시드 부호 일관성이 3/3이 아니면 확증 패스를 실행하지 않는다.
- 출처: PRE:L198-241.
- 상태: 사전등록 설계. 부록 B.3(PRE:L483-491)이 확장 표본(7시드)용 기준을 결과 전에 고정: 부호 일관성 **6/7 이상**, 5/7 이하면 불확정으로 보고 확증 패스를 열지 않음, 무익 판정(확장판) `R_val` > 0.60 또는 부호 일관성 6/7 미만.

**P-03. 통계 절차.**
- 값: 학습 시드를 먼저 평균(`D̄95(A, m, r) = (1/3) Σ_s D95(A, m, r, s)`), 재표집 단위는 **짝**(지도별 층화, 지도당 10개 짝을 복원추출, 조건·학습 시드는 짝과 함께 이동), 부트스트랩 10000회, 난수 시드 **175**, 95% percentile 구간(BCa는 2차 민감도). 구간은 "세 개의 고정된 `test_id` 지도와 세 개의 고정된 학습 시드에 조건부"이며 지도 모집단이나 학습 과정 전체로 일반화되지 않는다. 2차 검정 8개(T1~T6, NI1, NI2)는 Holm 단계적 하강 절차로 family-wise 오류율 0.05. NI1 `P` 대 `R1` 성공률 짝 차이 귀무값 -0.05, NI2 `P` 대 `R1` 최종 coverage 짝 차이 귀무값 -0.010. 2차 통과로 1차 실패를 구제하지 않음.
- 출처: PRE:L150-185, L306.
- 상태: 사전등록 설계. 어떤 실행 결과에도 이 부트스트랩 구간은 아직 계산되지 않았다(TASK-180:L133 "부트스트랩 신뢰구간을 내지 않았다").

**P-04. 평가 집합과 에피소드 수 계획(미실행).**
- 값: 1차 `test_id` 16대 프로필의 3지도(`synthetic_office/factory/logistics__n016_b31000`, 자유 칸 33934/32633/31023), 선택 시드 30000~30029(지도당 10, 30짝), 조건 `B0`, `P`, `A1`~`A4`, `R1`. 2차 `test_family`(campus 1지도, 31000~31009, 10짝; 지도 1개이므로 신뢰구간 없이 서술), 탐색적 Arena(3지도, 32001~32009, 3반복 9짝, 지표 = 지평 종료 시 coverage, 학습 시드 7만). 에피소드 수: validation 사전 보정 105, 1차 `test_id` 570, `test_family` 70, Arena 27, 합계 772(조건별 평균 3분 가정 직렬 약 39시간은 정적 추정이며 측정값이 아님).
- 출처: PRE:L107-133, L311-323.
- 상태: 계획. validation 사전 보정만 3시드 범위(135 에피소드, `A1`~`A4` 제외)로 실행됨(R-48). 나머지는 실행되지 않음.

**P-05. 검열과 충돌 지표 규칙.**
- 값: 지평 `H`=1200 안에 0.95에 도달하지 못하면 `D95 := 1200`, `censored=true`. 검열 민감도 3종: (i) `D95 := H`(1차 판정), (ii) 양 조건이 모두 성공한 짝만(2차), (iii) 검열에 `D95 := 2H = 2400` 대입(2차). PRE:L141 서술 "검열 대입 (i)은 ... 제안 구성에 **불리한** 방향으로 보수적"은 기준선 `B0`가 검열되는 경우에는 방향이 반대다(R-53). `collisions`와 결정당 충돌은 규칙이 켜진 조건이 포함된 어떤 비교에서도 1차/2차 지표가 아니며 "충돌이 0이 됐다"를 성과로 쓰지 않는다. 대신 결정 수(1차), 보상(2차, T5), 결정당 간섭 부하 `(collisions + waits + pushes + retreats + backoffs) / 결정 수`(2차, T6; 같은 단위의 충돌 수가 아니라 간섭 사건의 상한 포괄값).
- 출처: PRE:L135-141, L243-256.
- 상태: 사전등록 설계.

**P-06. 사전등록이 요구한 한계 공개 목록(PRE 12절, 19개).**
- 값(요지): tick과 초의 변환 미정의; 전송 시계는 결정이나 micro-step과 일대일이 아님; 손실률 0에서도 재전송 발생(저장 벤치마크 재전송 227회와 87회, no_route 64회와 116회); 단일 팀 규모(16대); 고장과 중계 실험 없음; 합성 지도, 모사 무선; 규칙 B의 충돌 0은 정의상의 결과 포함; 보상 개선의 상당 부분은 충돌 벌점 소멸분(`CoordinatedEnv`가 규칙 작동 전에 보상 계산, `sim2d/coordination.py:50-52`); 규칙은 평가 전용, 학습 통합 효과로 제시 금지; 규칙 A의 재선택 정책이 05, 08번 선례(정보 이득 휴리스틱)와 다름; 규칙 A는 로봇을 세워 두는 부작용(`reselect_none`); `best` 체크포인트가 validation으로 선택됨; `mean_only`와 `random_tilt`는 학습 시드 1개; 샘플링 조건의 읽기 난수 표본이 짝당 1개; coverage는 관찰자용 union 목적값(비학습 기준선 성공 시 최대 성분 coverage 약 80.6%~86.3%); `known_failed`는 통신 비용 없이 즉시 공개; runtime invalid goal 발생 건수를 조건별 보고; 전체 플랫폼 간 비트 단위 결정성 미입증; Arena OOD 탐침 범위를 의도적으로 축소.
- 출처: PRE:L325-347.
- 상태: 사전등록이 요구한 공개 항목. 원고가 결과 서술에서 이 항목과 모순되는 문장을 쓰면 안 된다.

**P-07. 관문 2(보류 평가기)의 수용 시험 기록(PRE 부록 A.3, TASK-178 인용; TASK-178 원문은 이 장부에서 직접 읽지 않았다 = 미확인).**
- 값: 공식 재현 PASS(`B0` 562.3333333333334 결정 / 0.8908664136657678 / -340.87609698644275 / 11816.333333333334, `A1` 220.0 / 0.9520476590344004 / 99.37578535273254 / 3429.3333333333335, 3시드 전부), 분할 누출 거부 PASS(7건 거부 시도 전부 거부, 보류 record 선택만 하고 에피소드 0건 실행), 짝 동일성 PASS(관측 8건, 학습 시드 7만 → 이후 TASK-180에서 3학습시드 x 7조건 63건 0건 불일치로 재확인), 전송 활성 PASS(6에피소드 전부 전송 카운터 비어 있지 않음), 단위 변환 PASS(`lidar_radius=15`, `max_travel_per_decision=5`, `comm_range=50.0`). 인수 시험 증거 `results/active_exploration/posttraining/TASK178_acceptance_20261110T145500/`(`acceptance.json`: "scope: tests 1, 3, 4, 5 on validation maps only; test 2 selects held-out records without running any episode; the held-out split is not opened").
- 출처: PRE:L390-402; `results/.../TASK178_acceptance_20261110T145500/acceptance.json`(이 장부가 직접 확인).
- 상태: 구현 검증(confirmatory 아님).

## B. 결과 (R 항목)

모든 R 항목은 조건을 포함한다. 학습 시드 1개(`single-seed`)인 결과가 대부분이며 어떤 항목도 보류 분할에서 나오지 않았다. 항목은 작업 순서(TASK-162 → AUDIT-185/186 → 현재 상태)로 정렬했다.


### TASK-162 공정성 검증 / TASK-163 전송 감사 / TASK-164 logistics 실패 진단 / TASK-165 온도 1 샘플링

**R-01. TASK-162 결론: 비학습 local_frontier와 학습 정책(trained_greedy)의 비교 조건은 네 항목에서 동일하다(PASS).**
- 값: 네 항목 모두 PASS. (1) 관측 누출 PASS, (2) 결정적 동점 처리 PASS, (3) 능력 동등성 PASS, (4) 조기 종료·보상 공정성 PASS. 단, local_frontier는 학습 정책에 제공되는 정보의 부분집합만 쓴다(aux/KNN, 채널 2-4 미사용).
- 조건: validation 3지도, producer `runs/active_exploration/iotj_training/20261105_020801_2626ae18e828`(학습 시드 7), checkpoint `best`, 선택 시드 [20000, 20001, 20002], max_steps=1200, mode=benchmark.
- 출처: TASK-162:L5, L17-24, L72. "네 항목에서 FAIL 또는 UNCERTAIN은 발견되지 않았다."(L26) / "이 비교는 공정하다"(L198)
- 상태: confirmatory 아님. 코드 수준 감사(구조적 사실). 범위 한계: 정책 부진의 원인(학습 부족·목적함수·표현력·greedy 읽기)은 확정하지 못함(L194), 전체 환경의 플랫폼 간 비트 단위 결정성은 입증하지 않음(L100).

**R-02. validation 3지도에서 학습 정책 대 local_frontier의 에피소드별 결과(공식 벤치마크, 2026-11-05).**
- 값(에피소드별, decisions / coverage / 로봇 평균 누적 reward / collisions(거부된 이동 누적) / 종료):
  - trained_greedy seed 20000 logistics: 1200 / 76.946511% / -1092.927642 / 27023 / truncated(미도달)
  - trained_greedy seed 20001 office: 267 / 95.019814% / -55.339373 / 6088 / terminated
  - trained_greedy seed 20002 factory: 220 / 95.293599% / +125.638723 / 2338 / terminated
  - local_frontier seed 20000 logistics: 56 / 95.177014% / +237.204176 / 55 / terminated
  - local_frontier seed 20001 office: 47 / 95.457503% / +260.124002 / 18 / terminated
  - local_frontier seed 20002 factory: 50 / 95.378654% / +241.527760 / 185 / terminated
- 평균(3 에피소드): trained_greedy 562.333333 결정, 89.086641%, 보상 -340.876097, 거부된 이동 11816.333333, 성공 2/3. local_frontier 51.000000 결정, 95.337724%, 보상 +246.285313, 거부된 이동 86.000000, 성공 3/3.
- 조건: 위 R-01과 같음(학습 시드 7 단일, best, validation 3지도 x 선택 시드 3개 x 1 에피소드). 이 best는 validation으로 선택된 체크포인트다.
- 출처: TASK-162:L39-50. "**51과 562는 단일 에피소드 길이가 아니라 세 에피소드의 평균**이다."(L50)
- 평가 폴더: T=`results/active_exploration/posttraining/20261105T130047_ab84cbf877154e23bcd3910d2e092cff`, F=`results/active_exploration/posttraining/20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb`(TASK-162:L33-35).
- 상태: exploratory / single-seed(학습 시드 1개). 3 에피소드이므로 신뢰구간 없음. 원고에서 "562.3 대 51.0"을 쓰면 반드시 "3 validation 에피소드 평균, 학습 시드 1개"를 병기.

**R-03. 같은 선택 시드에서 두 정책의 지도·스폰이 같고, validation 지도 파일 해시가 manifest와 일치한다.**
- 값: 선택 시드 20000 → 스폰 시드 1635134918, `synthetic_logistics__n016_b21000`, SHA-256 `07660b6425066c769ab237c10ef84646a7440b7446d90947342f5209bb83b84f`; 20001 → 1462267863, `synthetic_office__n016_b21000`, `1f103c2b408058416a5c711fda171b4e21986262962259941e0dbbcd4cc5d18f`; 20002 → 1053468800, `synthetic_factory__n016_b21000`, `e3873ca7181c40fd5d2c70236b30413e01577a95a397376b6ed8abc6c5fd0c73`.
- 조건: validation, 지도 160x240 셀, 0.4 m/cell.
- 출처: TASK-162:L52-60.
- 상태: 구조적 사실(코드·산출물 대조). confirmatory 대상 아님.

**R-04. 보상 격차는 단계 벌점만으로 설명되지 않는다(TASK-162 §7).**
- 값: 평균 길이 차이 511.333333 결정이면 기본 step penalty만으로 학습 정책 보상이 약 15.34 더 낮아진다. 전체 보상 격차 587.161410. 항별 보상 분해는 저장된 결과에 없다.
- 조건: R-02와 같음.
- 출처: TASK-162:L139. "저장된 결과에는 항별 전체 보상 분해가 없어 나머지 격차의 정확한 귀속은 재구성하지 않았다."
- 상태: exploratory. 보상 개선을 결정 수 개선의 독립 확인으로 쓰지 말 것(PRE:L336).

**R-05. coverage 정의: 비SHUTDOWN 로봇 belief union의 자유 칸 비율이며, 가장 큰 통신 성분이 95%를 안다는 뜻이 아니다.**
- 값: local_frontier 성공 시 largest-component coverage는 약 80.57-86.26%.
- 조건: validation, local_frontier 3 에피소드(F `map_episodes.jsonl:2,4,6`).
- 출처: TASK-162:L127. "baseline 성공 시 largest-component coverage는 약 80.57–86.26%여서, 이 결과를 각 component의 95% 공통 지식 확보로 해석하면 안 된다"
- 상태: 구조적 사실. collisions는 micro-step 이동 거부 누적값이며 물리 접촉 수가 아니다(TASK-162:L141).

**R-06. TASK-163: 전송 설정이 공식 경로(06 학습, 07 벤치마크, 08의 4.1 재생)에 실제 적용된다(PASS). 그러나 시간 매핑과 손실 0 재전송은 FAIL.**
- 값: 요청 4항목 판정 = (1) tick과 초, decision/micro-step 대응 FAIL, (2) rate/queue/MTU의 지도 공유 적용 PASS, (3) 손실 0이면 재전송 미실행인가 FAIL, (4) 미터에서 셀 변환 PASS. 종합 구현 정합성 FAIL.
- 출처: TASK-163:L14-21. "`TransportConfig`는 tick 단위이고 물리적 초 변환은 현재 grid 경로에 없다."(L18)
- 상태: exploratory(코드 감사). 노트북 08의 4.3 이후 외부 지도 규칙/고장 비교 helper는 `delivery_mode`와 `transport_config`를 생성자에 넘기지 않아 instant로 실행된다(TASK-163:L139-145, 셀 `nb08-sec4-rules-code`). 이 helper 결과를 06/07과 같은 transport 조건의 규칙 단독 효과로 쓰면 안 된다.

**R-07. 전송 시간 단위는 tick이며 `ack_timeout=10.0`은 10 tick이지 10초가 아니다.**
- 값: `rate_bps`는 tick당 비트, `propagation_delay`와 `ack_timeout`도 tick. 전송 clock은 `_transport_share` 호출당 1 tick이며 모든 micro-step이나 decision마다 증가하지 않는다(센싱 호출 없음 또는 derived 캐시 유효 시 정지).
- 출처: TASK-163:L58, L66, L70-74. "따라서 요청의 `ack_timeout=10.0`은 현재 10초로 검증된 값이 아니라 10 전송 tick이다."(L66)
- 상태: exploratory(코드 사실). 결정 수 절감을 초 단위 임무 시간으로 환산하는 주장 금지(PRE:L329).

**R-08. 손실률 0에서도 재전송과 no_route가 발생한다(저장 벤치마크 원시값).**
- 값(local_frontier 성공 벤치마크 3 에피소드, 순서대로): retry_count 227 / 87 / 0, no_route 64 / 116 / 없음, retry_exhausted 16 / 29 / 없음, bytes_generated 6,209,562 / 5,297,528 / 6,003,138, bytes_delivered_unique 5,456,984 / 4,624,190 / 5,256,662.
- 조건: `results/active_exploration/posttraining/20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb`(F, local_frontier), validation seeds 20000-20002, loss=0.0.
- 출처: TASK-163:L113-118. "no_route가 원시 결과에 존재하며 재전송 0 가정이 실제 저장 실행에서도 틀렸다는 점만 결론낸다."(L119)
- 상태: exploratory. 두 byte 열은 정의가 달라 차이를 손실 바이트로 해석 금지(TASK-163:L119). 합성 fixture(1,400자 payload 900개: overflow 208, 재전송 208, loss drop 0, 고유 전달 900)는 합성 트래픽이지 실제 탐색 통계가 아니다(L121).

**R-09. `known_failed` 지식은 통신 비용 없이 성분 안에 즉시 합쳐진다. 전송 모델이 제약하는 것은 MAP_DELTA뿐이다.**
- 출처: TASK-163:L99. "`known_failed`는 `component_maps.py:339`에서 성분 전체에 즉시 합치고" / "이들을 전부 packetized communication이라고 주장하면 안 된다."
- 상태: 구조적 사실. 원고에서 "모든 정보 교환이 패킷화됨"이라고 쓰면 안 됨.

**R-10. 공간 단위 변환: 0.4 m/cell에서 센서 6 m→15셀, 결정당 이동 2 m→5셀, 통신 20 m→50.0셀.**
- 값: lidar_radius=15, max_travel_per_decision=5, comm_range=50.0(해상도 0.2에서는 30/10/100.0).
- 조건: 공식 경로, 해상도 0.4 m/cell, 160x240 지도.
- 출처: TASK-163:L125-131; TASK-162:L60.
- 상태: 구조적 사실(코드·산출물 확인). 시간 단위 변환은 아님(TASK-163:L133).
- 부수 사실: 06 노트북 설명 Markdown 일부에는 4.8 m 센싱과 24 m 통신이 적혀 있으나 코드와 저장 실행은 6.0/20.0 m이다(TASK-163:L135). 원고는 6.0/20.0 m를 쓴다.

**R-11. TASK-163 UNCERTAIN: SHUTDOWN된 수신자의 frozen belief에 진행 중인 packet이 계속 반영될 가능성(수동 구성 fixture에서만 관측).**
- 출처: TASK-163:L147-151. 전체 환경 재현 없음 → UNCERTAIN.
- 상태: pending(미확정). 이 결함이 결과에 미친 영향은 측정되지 않았으며 fault_preset=none 실험에서는 해당 없음.

**R-12. TASK-164: logistics 실패 양상은 정책의 반복 목표, 일부 로봇의 교착, 나머지 로봇의 짧은 주기 왕복이다. 지속적 재전송이나 미전달 backlog는 정체 유지와 맞지 않는다.**
- 값(trained_greedy, validation logistics 선택 시드 20000, 학습 시드 7, best): decisions 1200, 최종 coverage 76.946511%, 관측 평가 FREE 셀 23,995, collision 27,023, reward -1092.9276418224908, terminated false / truncated true. 같은 지도의 local_frontier: 56 결정, 95.177014%, 29,680 셀, collision 55, reward 237.20417637587525. 초기 coverage 14.430477%.
- 마지막 coverage 증가는 decision 158(76.946511%), 이후 1042 결정(예산의 86.8333%) 동안 새 평가 FREE 셀 0. 경계 이동 12,504 agent-decisions, 자기 위치 목표 선택 0회. 로봇 4대(6, 9, 0, 2)는 위치 고정, 12대는 주기 2, 4, 6 순환. 팀 위치 전체는 decision 160부터 12-결정 주기.
- 정체 구간 collision: decision 159-1200에서 23,966(전체의 88.6874%), 결정당 23.0000. 1-10: 0, 11-25: 62, 26-56: 64, 57-100: 1117, 101-158: 1814.
- 출처: TASK-164:L5, L33-42, L64-78, L90-99. "직접 확인된 실패 양상은 정책의 반복 목표, 일부 로봇의 교착, 나머지 로봇의 짧은 주기 왕복이다."(L5)
- 평가 폴더: T=`results/active_exploration/posttraining/20261107T061955_e0d6d35b455f40e9a7d46e774e0ae95b`, F=`.../20261107T061918_e53f1ef3735d4116932c6b959bb6cbe5`.
- 상태: exploratory / single-seed(학습 시드 7, 지도 1개, 에피소드 1개). 다른 시드·지도로 일반화 금지(TASK-164:L78). 기존 benchmark seed 20000 행과 steps/coverage/collisions/reward가 정확히 일치(L44).

**R-13. TASK-164: 통신 혼잡은 정체의 원인으로 지지되지 않는다(관측 범위).**
- 값(trained_greedy): 혼잡은 decision 79-81에 한정, 82에 backlog 0. retry 증가 106회, overflow 증가 71회가 전부 decision 81. decision 79 미전달 90, 미확인 ACK 95(decision 80에 109), 대기 byte 1,447,002. decision 159-1200에서 generated/delivered byte와 radio_active_ticks 전부 그대로. 정책 실패 징후(로봇 7 왕복은 decision 3, 로봇 6/9 고정은 decision 67)는 retry/drop/backlog 0인 시점에 이미 시작.
- 값(local_frontier, 성공 벤치마크): retry 증가 합계 227, no_route 증가 합계 64, retry_exhausted 합계 16, 미전달 backlog는 decision 18에 337, 19에 181, 20부터 0. 그래도 56 결정에 95.177014% 달성.
- 출처: TASK-164:L109-137, L204. "따라서 이번 결과는 정책/탐색 전략의 교착과 순환을 주된 설명으로 강하게 지지하며, 지속 통신 혼잡이나 최종 미전달을 실패 원인으로 삼는 설명을 지지하지 않는다."(L204)
- 상태: exploratory. 한계: 통신 조건만 바꾼 동일 정책 대조가 없으므로 "일시적 지연의 경로 의존적 영향을 완전히 배제할 수 없다"(L208). TASK-163이 인용한 retry 227/87은 성공한 local_frontier의 값이며 실패한 학습 정책의 값이 아니다(L135).

**R-14. TASK-164: local_frontier가 56 결정이면 충분한 이유는 목표가 새 구역으로 이어지고 근접 집단에 갇히지 않기 때문(관측 서술).**
- 값: 첫 56 결정에서 로봇 간 경계 거리 5셀 미만 쌍은 local_frontier 결정당 평균 1.7143, 학습 정책 3.8036. 첫 56 결정 거부 시도는 126(학습) 대 55(local_frontier). 초기 25 결정 중복 목표 쌍 합계 local_frontier 7, 학습 33. 그러나 첫 56 결정 전체 중복 목표 쌍은 local_frontier 134, 학습 88(목표 중복만으로는 설명 불가).
- 출처: TASK-164:L141-152. "목표 중복만으로 결과를 설명하지 않는다."(L152)
- 상태: exploratory. 학습 손실·optimizer 원인은 아님(L141).

**R-15. TASK-165: 온도 1 softmax 샘플링이 logistics coverage를 76.9465%에서 95.2251%로, 1200 결정을 156 결정으로 바꿨다.**
- 값(logistics, 선택 시드 20000, 샘플링 난수 시드 165, 전체 에피소드, 같은 best 체크포인트): 원래 greedy 76.946511% / 1200 결정 / reward -1092.9276 / 거부된 이동 27023 / 실패. Softmax T=1: 95.225115% / 156 결정 / reward 212.5901 / 거부된 이동 236 / 성공(43.859초). epsilon=0.1: 95.067984% / 222 / 140.9125 / 1493 / 성공. 방문 경계 셀 tabu N=12: 76.946511% / 1200 / -1092.9276 / 27023 / 실패(원래 궤적 정확 재현, 효력 없음). 제안 목표 tabu N=12: 95.051950% / 277 / 82.5952 / 2227 / 성공. 모든 방법 runtime invalid goals 0.
- 주 결과: +18.2786%p, 결정 87.0% 감소, reward +1305.5178.
- 조건: validation `synthetic_logistics__n016_b21000`, 학습 시드 7(producer `20261105_020801_2626ae18e828`), best, CPU 추론, 모델 가중치·보상·계획기 불변. 샘플링 난수는 환경 RNG와 분리된 NumPy RNG.
- 출처: TASK-165:L5, L107-115. "추가 학습 없이 온도 1 softmax 샘플링으로 logistics coverage를 76.9465%에서 95.2251%로 개선했다."(L5)
- 상태: exploratory / single-seed. 증거 루트 `results/active_exploration/posttraining/TASK165_inference_20261107T154130/`. wall time은 병렬 실행이므로 속도 비교 근거로 쓰지 않는다(L115).

**R-16. TASK-165: 같은 지도·스폰에서 읽기 난수만 바꾼 샘플링 3회(난수 시드 165/166/167)의 결과.**
- 값:
  - Logistics: 성공 3/3, coverage 평균 95.202668%(95.186634-95.225115), 결정 평균 145.000(범위 139-156), reward 평균 207.9438, 원래 대비 +18.256157%p.
  - Office(선택 시드 20001): 3/3, 95.079947%(95.049388-95.099663), 188.667(177-199), 181.4669, +0.060133%p.
  - Factory(선택 시드 20002): 3/3, 95.085685%(95.060484-95.101436), 168.333(159-179), 177.7257, -0.207913%p.
- 개별(난수 시드 165): Office greedy 267 결정 → softmax 177 결정, reward -55.3394 → 173.9485; Factory greedy 220 → softmax 159, reward 125.6387 → 169.5847, coverage 95.293599% → 95.060484%(-0.2331%p).
- 조건: 지도·스폰은 반복 사이에 고정(새 지도 9개가 아니다). 학습 시드 7, best, validation.
- 출처: TASK-165:L121-142, L184. "지도 seed와 spawn은 반복 사이에 고정했으며, 이는 새 지도 9개의 검증이 아니다."(L134)
- 상태: exploratory. PRE:L18과 PRE:L228이 인용하는 결정 수 폭은 logistics 139~156, office 177~199, factory 159~179이며 평균 대비 11.7%, 11.7%, 11.9%(PRE:L228). factory 최종 coverage는 3회 모두 원래보다 낮다(TASK-165:L142).

**R-17. TASK-165: runtime invalid goal이 드물게 발생한다(제공된 마스크는 통과했으나 실행 시점 내부 마스크에서 무효).**
- 값: Softmax office 난수 시드 165에서 2건, 166에서 1건, factory 165에서 1건, epsilon office 165에서 1건. Office softmax 165를 decision 38까지 재현했을 때 로봇 4/8의 행동 204/72가 제공 마스크 true, 실행 시 내부 마스크 false, 마스크 전체 차이 272 entry. 이 소수 invalid에도 성공과 reward 개선은 유지.
- 출처: TASK-165:L144-146. 운영 코드 변경 금지로 수정하지 않았다(L146).
- 상태: exploratory. PRE:L345가 조건별 발생 건수 보고를 요구.

**R-18. TASK-165: 고착 지점의 분포는 넓고 평평하다(argmax가 거의 같은 확률의 행동 중 하나로 고정).**
- 값: 로봇 7이 (220,87)일 때 유효 행동 326개, 1위 확률 0.761879%, 1·2위 logit 차이 0.030240238. 최대 entropy 대비 실제 entropy 0.981597(로봇 7), 0.993659/0.993239/0.994532/0.994645(로봇 1/4/10/12). 고정 로봇 0/2/6/9는 유효 행동이 1개뿐(확률 1).
- 출처: TASK-165:L41-64.
- 상태: exploratory. 한계: "낮은 절대 확률 차이만으로 행동의 가치가 동등하다거나 수치 오차 때문에 argmax가 흔들린다고 주장하지 않는다"(L62). 학습 실패 원인을 확정한 것이 아니다(L76-80, 가설과 사실을 구분).

### TASK-166 신뢰도 하이브리드 / TASK-167 원인 분석 / TASK-168 재보정 재시험 (추론 시점 개입이 격차를 줄이지 못함)

공통 조건(TASK-166, 167, 168): 학습 시드 7 단일 producer `runs/active_exploration/iotj_training/20261105_020801_2626ae18e828`, checkpoint `best`(SHA-256 `0940798f53046fd3c95373cc63eac709d80e049f4bdfd59f9735ed5d1cbc0655`), validation 지도 3개(logistics 선택 시드 20000, office 20001, factory 20002), 난수 시드 165/166/167은 읽기 난수일 뿐 지도와 스폰은 고정(서로 다른 지도 9개가 아니다), CPU 추론, 모델 가중치 불변, 최대 1200 결정, 결정당 최대 5셀. 전부 운영 통합이 아닌 탐색적 하네스.

**R-19. TASK-166 주 비교(logistics, 난수 시드 165): 신뢰도 적응형 하이브리드(H1+H2+H3)는 T=1 샘플링의 156 결정을 150 결정으로 줄였으나 반복 평균에서는 격차 축소가 확인되지 않았다.**
- 값(logistics 20000, RNG 165): T=1 156 결정 / 95.225115% / reward 212.5901 / 거부 이동 236. 하이브리드 150 결정 / 95.084017% / reward 214.9418 / 거부 이동 173 / invalid 0. local_frontier 56 결정 / 95.177014% / 237.2042 / 55. 격차(156-56=100 → 150-56=94)는 6.000% 축소, local_frontier 대비 2.679배.
- 값(3회 반복 평균, logistics): T=1 145.000(139-156) 결정 → 하이브리드 149.333(146-152) 결정. 56 기준 격차 축소율 -4.869%(격차 증가). 개별(RNG 165/166/167): 하이브리드 150 / 152 / 146 결정, T=1 156 / 140 / 139.
- 조건: 위 공통 조건. 하이브리드의 H1 낮음 branch 임계는 0.8, 높음은 0.95(TASK-168이 q20/q80으로 재보정하기 전의 사전 고정값).
- 출처: TASK-166:L3, L52, L129, L179. "하이브리드로도 격차를 좁히지 못했다 - 이유: logistics 3회 반복 평균이 T=1의 145.000에서 149.333 decisions로 늘어 local_frontier 대비 평균 격차가 4.869% 커졌다(RNG 165 한 번은 156→150, 격차 6.0% 축소)."(L179)
- 상태: exploratory / single-seed. 한 RNG의 156과 새 세 반복 평균을 섞어 개선율을 계산하지 말 것(L129).

**R-20. TASK-166: 세 모듈 단독 ablation과 office H2 단독 실패.**
- 값(RNG 165, decisions / coverage% / reward / 거부 이동):
  - Logistics: H1만 156 / 95.087224 / 179.5539 / 1258; H2만 347 / 95.029502 / -122.1140 / 8735 (invalid 5); H3만 176 / 95.067984 / 117.5935 / 2540; 하이브리드 150 / 95.084017 / 214.9418 / 173.
  - Office: H1만 215 / 95.049388 / 150.0872 / 2509; **H2만 1200 / 93.736322 / -2772.2804 / 67970 (실패, 상한)**; H3만 232 / 95.235701 / 108.5889 / 2860; 하이브리드 183 / 95.025729 / 223.7388 / 281.
  - Factory: H1만 169 / 95.044733 / 199.4807 / 701; H2만 169 / 95.243196 / 186.1213 / 913; H3만 195 / 95.136089 / 151.5042 / 1649; 하이브리드 168 / 95.227445 / 199.8779 / 553.
- 3회 반복 평균(결정): Logistics T=1 145.000 / 하이브리드 149.333; Office 188.667 / 180.333; Factory 168.333 / 165.333. 반복 평균 보상: Logistics 207.9438 / 206.5434; Office 181.4669 / 214.8778; Factory 177.7257 / 184.3734.
- 출처: TASK-166:L66-81, L108-115. "H2만 켠 office는 1200 decisions 상한에서 coverage 93.736322%, reward −2772.2804, 거부 이동 67,970건으로 실패했다."(L81)
- 상태: exploratory / single-seed. 단독 ablation은 leave-one-out이 아니다(L41).

**R-21. TASK-166: H1 낮음 branch(entropy 정규화 <=0.8 다중 후보 행)는 12개 조합 전부에서 0건이어서 목표 유지 효과는 입증되지 않았다.**
- 값: 모든 조합(logistics/office/factory x h1/h2/h3/hybrid)에서 "entropy<=0.8 다중 후보 행"과 "목표 유지 시작/유지 행" 모두 0. 위임(H3) 트리거는 하이브리드에서 office 4(위임 행 13), factory 3(위임 행 6), logistics 0.
- 출처: TASK-166:L85-100. "하이브리드에서 위임이 없으면 세 모듈의 시너지나 local_frontier의 장점을 흡수했다고 말할 수 없다."(L100)
- 상태: exploratory. 하이브리드의 이득을 세 모듈 각각의 기여로 서술 금지.

**R-22. TASK-167: H1이 활성화되지 않은 원인 = 이 체크포인트에서 다중 후보 상태의 정규화 엔트로피가 구조적으로 거의 항상 0.95 초과(logistics greedy 분기 9개 snapshot 재계산).**
- 값: 144개 (결정, 로봇) 중 113개가 유효 후보 2개 이상, 113개 전부 정규화 엔트로피 > 0.95. 최솟값 0.957887, 평균 0.990169, 표준편차 0.007196, 최댓값 0.997439. 0.8 이하 0건. 1·2위 logit 격차 평균 0.038733, 중앙값 0.025219, 최소 0.000245, 최대 0.225945. 유효 후보 수 평균 251, 최대 761. 행동 공간 1089(33x33).
- 조건: logistics 20000, greedy 분기, 9개 snapshot(decision 2,3,100,158,159,160,161,166,172), 학습 시드 7.
- 출처: TASK-167:L19, L25-28. "이 113개 전부 정규화 엔트로피(H / log N, N=유효 후보 수) **> 0.95**였다."(L26)
- 상태: exploratory. 한계: 9 snapshot에 한정(TASK-167:L152). 인과 서술(문헌 Cui 2025 공분산 메커니즘)은 가설이며 해당 체크포인트에서 직접 재계산하지 않았다(L48).

**R-23. TASK-167: office H2 단독 실패 원인은 coverage가 decision ~750에서 완전히 동결된 뒤 450 결정을 소모한 것이며, 16대가 두 패턴으로 갈라졌다(trace 확인 사실). 원인 메커니즘은 가설.**
- 값: decision 750-1200에서 coverage가 0.9373632223339445로 동일. 거부 이동은 전반(1-600) 평균 43.465 → 후반(601-1200) 69.818. 로봇 1, 4, 8, 11은 decision 77-105부터 끝까지 forced_singleton(1095/1123/1123/1096 결정, 91.3-93.6%), 나머지 12대는 거의 매 결정 목표를 바꾸며 좁은 구역을 맴돈다(로봇 2: 1180/1200 결정에서 목표 변경, 서로 다른 190개 좌표). 다른 방법에서는 이 4대의 forced_singleton 비율이 0-42%.
- 로짓 격차 대 페널티 크기: TASK-166의 H2는 최근 12 결정의 실패 목표가 다시 유효 후보로 나오면 로짓에서 **4**를 한 번만 뺀다(누적 없음, TASK-166:L37). 1·2위 로짓 격차는 평균 0.038733, 중앙값 0.025219(R-22)이므로 페널티 4.0이 격차보다 약 두 자릿수 크다(TASK-167:L113, L143). TASK-168의 누적 변형은 실패 선택 횟수 x 1.0을 뺀다(첫 재등장 -1, 이후 -2, -3, TASK-168:L64). 이 크기 대비가 회피 진동의 원인이라는 서술은 가설이다(반사실 실험 없음).
- 출처: TASK-167:L58-76, L83-113, L130. 
- 상태: exploratory. 그룹 B(회피 진동)와 "방/문 수가 많아 후보 풀이 크다"는 설명은 반사실 실험 없는 가설(TASK-167:L113, L119, L154-155). office: 방 53, 문 104, 장애물 173, free 33,814; logistics 방 14, 문 26, 장애물 82, free 31,184; factory 방 23, 문 44, 장애물 105, free 31,744(TASK-167:L117).

**R-24. TASK-168: H1 임계치를 전체 episode 분포의 q20/q80으로 재보정(전수 집계).**
- 값: 다중 후보 61,486행(logistics 17398, office 29005, factory 15083), 평균 0.9932807650, 최솟값 0.9391857940, 최댓값 0.9999999769. 낮음 경계 0.9908769153799687, 높음 경계 0.9967247325068360(q20, q80). 0.97 이하는 199행, 0.3237%.
- 조건: TASK-166의 24개 전체 episode 저장 trace에서 재계산. 보정과 평가가 같은 validation 지도 3개 → 독립 holdout 증거 아님.
- 출처: TASK-168:L43-56. "**낮음 경계는 0.9908769153799687, 높음 경계는 0.9967247325068360로 고정했다.**"(L54)
- 상태: exploratory.

**R-25. TASK-168: 재보정과 H2 변형까지 모두 시도했으나 어느 변형도 logistics에서 T=1(145.000 결정)이나 local_frontier(56 결정)를 따라잡지 못했다.**
- 값(logistics, 난수 시드 165/166/167 평균 결정 / 성공): 기존 T=1 145.000 (3/3), TASK-166 hybrid 149.333 (3/3), 보정 H1 단독 226.667 (3/3; 범위 172-313), H2 누적 단독 347.000 (3/3), H2 마스크 단독 277.000 (3/3), 보정 hybrid + 누적 175.667 (3/3), 보정 hybrid + 마스크 194.667 (3/3), local_frontier 56.000. 56 대비 배수: 보정 hybrid + 누적 3.137, + 마스크 3.476.
- 값(office): H2 누적 단독 1200.000 (0/3, 93.733365%, reward -2670.2783, 거부 이동 66682), H2 마스크 단독 258.000 (3/3), 보정 hybrid + 누적 189.667 (3/3), + 마스크 194.667 (3/3), T=1 188.667, local_frontier 47.000.
- 값(factory): 보정 hybrid + 누적 152.000(145-156), + 마스크 166.333, T=1 168.333, TASK-166 hybrid 165.333, local_frontier 50.000. (factory에서는 보정 hybrid + 누적이 T=1보다 짧다: -16.333 결정, 반면 reward +7.4308.)
- 출처: TASK-168:L3, L86-114, L233-247, L259. "Logistics 보정 hybrid 누적은 평균 175.667, 보정 hybrid 마스크는 194.667 decisions다. TASK-166 평균 149.333 대비 차이는 각각 +26.333, +45.333다."(L259)
- 상태: exploratory / single-seed. H2 두 방법은 난수를 소비하지 않아 3 RNG가 동일 결과(독립 시행 3개로 세면 안 됨, L120).

**R-26. TASK-168 작업 상태는 PARTIAL(보호 파일 게이트 FAIL).**
- 값: 실행 중 `notebooks/07_benchmark_models.ipynb`와 `notebooks/08_simul_mockup.ipynb`의 SHA가 달라졌고 변경 주체는 미확정. 운영 소스·producer·기존 runs/results는 보존. 신규 episode 51개(대조군 6 + variant 45) 전부 exit 0.
- 출처: TASK-168:L3, L326, L350. "무결성 실패를 전체 PASS로 바꾸지 않는다."(L326)
- 상태: 판정은 PARTIAL. 추론 시점 개입 시리즈(TASK-165~168)의 결론은 "비학습 기준선과의 격차를 의미 있게 줄이지 못했다"(PRE:L19).

### TASK-169 학습 시점 ensemble UCB 설계 / TASK-170 독립 감사 / TASK-173 탐색 진단 계측 (설계·감사·계측이며 성능 결과 없음)

**R-27. TASK-169: 학습 시점 탐색 기구 `exploration_mechanism="ensemble_ucb"`의 설계 값(성능 결과 없음).**
- 값: head 수 5(population 표준편차), `ensemble_beta`=1.0, 탐색 강도 alpha_start=1, alpha_end=0(선형 감쇠, 마지막 update에서 0), `ensemble_lr`=0.0003, `ensemble_bootstrap_prob`=0.8, 각 Q head는 7→32→32 convolution(입력 7채널 = 기존 관측 5 + crop 좌표 2). 보정항 |b|<=2*alpha_k, 학습 target은 `y = GAE advantage + old V`(action-conditional lambda-return 회귀). 환경 보상·GAE 입력·V 타깃은 보존. 평가는 모든 설정에서 actor-only greedy. 기본값 `none`은 앙상블을 만들지 않음. `potential_novelty`와 cyclophobic 보상은 구현하지 않음(알 수 없는 값은 거부).
- 조건: 설계·CPU 합성 fixture 범위. GPU 학습, 실제 환경 생성·step·평가는 실행하지 않았다.
- 출처: TASK-169:L3, L9, L52-94, L137-152. "PASS는 설계·구현 및 제한된 CPU fixture의 완료다. 학습 안정성, 재학습 완료, local_frontier 초과, 실제 맴돌기 해소는 모두 미검증이다."(L200)
- 상태: exploratory(설계). 이 기구의 성능에 관한 측정 결과는 TASK-174(R-31~R-37)와 관문 3(R-47~R-53)에만 있고 모두 탐색적이다.

**R-28. TASK-169 §11 정오표(TASK-170 §11 반영, 2026-11-09): 원본 본문의 일부 표현은 정정됐다.**
- 값: (a) "독립 Adam"은 오류. 정확히는 **하나의 공유 Adam이 5개 head를 관리하고 head 평균 loss를 backward한 뒤 전체 head 파라미터의 단일 gradient norm으로 clip**한다(독립인 것은 head 초기화와 bootstrap membership). (b) "여러 update의 마지막 update는 actor-only"는 TASK-171A 경계 guard 이후 일반적으로 보장되지 않는다. (c) UCB는 calibrated confidence나 유효한 신뢰상한이 아니다. (d) 기본 trainer는 `done = terminated or truncated`이므로 time-limit도 bootstrap을 끊는다.
- 값(대조군): `mean_only`(같은 Q head·공유 Adam·회귀 target·KL guard, 보정에서 beta=0 고정), `random_tilt`(Q head 없음, uniform[-1,1] 기반 보정, 같은 centering/mask 규칙·강도 schedule·절댓값 2x강도 상한).
- 출처: TASK-169:L202-236. "§3.3의 “독립 Adam”은 잘못된 설명이다."(L208)
- 상태: 정오표. 원고에서 "independent optimizers"나 "calibrated uncertainty"라고 쓰면 안 된다. `mean_only`는 용량 효과만 분리한다고 주장 금지(L228).

**R-29. TASK-170 독립 감사 판정: CONDITIONAL PASS(감사 완료 PASS, 설계의 06/07/08 기본 반영은 불승인).**
- 값: 질문별 판정 = 1 PPO 정합성·경계 KL CONCERN, 2 정보 경계 PASS, 3 GAE Q 교사·head 다양성 CONCERN, 4 수학(flat return·uniform covariance) PASS, 5 `none` 동일성·AST/hash·73 CPU tests PASS, 6 actor-only 이전·annealing CONCERN, 7 16대 계약·비용 CONCERN, 8 potential novelty 보류 PASS. 경계 KL 합성 반례 1.5231882334(기본 `target_kl=0.035`가 제한하지 못함), uniform에서 covariance=0이고 expected-return gradient=(-0.25,0.25). 73 passed, 1 skipped, 1 deselected.
- 값(비용 산술): actor-critic parameter 746,210, Q head 12,865, 5-head 64,325(+8.6202%), 기존 rollout estimate 47,255,552 bytes, Q rollout+4 epoch 재계산 Conv forward 629,828,812,800 MAC/update(합성 산술, 실측 아님).
- 출처: TASK-170:L3, L9-18, L34, L80, L92, L129-141. "06/07/08에 바로 기본 적용하는 권고는 **CONDITIONAL PASS**다."(L174)
- 상태: 감사 기록. 필수 조건 4개(경계 KL guard·비용 preflight·target/terminal 명세·비교군과 provenance)는 TASK-171A/171B/172에서 처리된 것으로 PRE:L20이 요약(그 보고서 TASK-171A/B, 172는 이번 장부 범위에서 직접 읽지 않았다 = 미확인).

**R-30. TASK-173: 탐색 진단 계측 5항목 구현(기본 off), CPU 테스트 150 passed. 전체 보호 gate는 FAIL(병행 노트북 변경).**
- 값: `PPOConfig.exploration_diagnostics=False`(CLI `--exploration-diagnostics`), 계측 5항목 = head별 포함 표본 수·MSE, 고정 검증 행의 pairwise correlation·disagreement, bias 크기와 선택·방문 분포, 정규화 전 advantage 분산과 timeout 비율, 이전 update rollout 회귀 검증. 변경 전 128 passed, 변경 후 150 passed, 1 skipped, 1 deselected in 13.60s. 보호 gate: 2,408개 중 `notebooks/06_train_external_maps.ipynb`, `notebooks/08_simul_mockup.ipynb` 두 개가 실행 중 변경됨(외부 writer 신원 미확인).
- 출처: TASK-173:L3, L9, L90, L96. "**PARTIAL — 계측 구현과 CPU 검증은 PASS이며, 병행 notebook 변경 때문에 전체 보호 gate는 FAIL이다.**"(L3)
- 상태: 계측 구현만 있고 성능 결과 없음. reference 검증 풀은 합성 fixture이며 실제 검증 풀이 아니다(L11). 자동 채택/기각 verdict는 생성하지 않는다(L77).

### TASK-174 조율 규칙 A/B 사후 오버레이

공통 조건(TASK-174): 학습 시드 7 단일(producer `runs/active_exploration/iotj_training/20261109_174744_ca8dc52badef` = `ensemble_ucb` best, SHA-256 앞부분 `303b8725...`; `20261109_152936_b158143f2096` = `mean_only` best), validation 3지도(logistics / office / factory `__n016_b21000`), 선택 시드 20000/20001/20002 각 1 에피소드(조건별 3 에피소드), `max_steps=1200`, actor-only greedy argmax, delivery_mode=transport(공식 환경의 인자 dict를 그대로 빌려 instant 우회 회피), 규칙은 평가 전용, 규칙 A의 재선택은 같은 학습 정책의 greedy argmax. 증거 폴더 `results/active_exploration/posttraining/TASK174_rule_overlay_20261110T035855/`(조건 10개 x 3 시드 = 30 에피소드, 전부 COMPLETE). 시드 반복·신뢰구간 없음.

**R-31. TASK-174 헤드라인: 규칙 A+B 사후 적용으로 `ensemble_ucb`의 결정당 충돌이 15.59에서 0.00으로, 결정 수가 220.0에서 134.7로, 보상이 99.4에서 233.4로 바뀌었다.**
- 값(3 validation 에피소드 평균, `ensemble_ucb` best, 시드 7):
  - 공식(`off_legacy`): 탐색률 0.9520, 결정 220.0, 보상 99.4(정확히 99.376), 거부된 이동 3429.3, 결정당 충돌 pooled 15.59 / mean 15.43, 목표 달성 3/3.
  - `rule_ab`: 탐색률 0.9516, 결정 134.7(지도별 125 / 148 / 131), 보상 233.4, 거부된 이동 0.0, 결정당 충돌 0.00, 3/3. 결정 수 38.8% 감소.
- 값(`mean_only` best, 시드 7): `off_legacy` 0.9513 / 201.7 / 91.4 / 3890.3 / 19.29, `rule_ab` 0.9533 / 139.3 / 236.6 / 0.0 / 0.00. 결정 수 30.9% 감소.
- 출처: TASK-174:L3, L113-122. "**PASS — 규칙 A+B를 사후 적용해 결정당 충돌을 15.59회에서 0.00회로 줄였고 결정 수는 220.0회에서 134.7회가 됐다(`ensemble_ucb` 3시드 평균).**"(L3, 여기서 "3시드"는 학습 시드가 아니라 validation 선택 시드 20000~20002이다)
- 상태: exploratory / single-seed(학습 시드 7). validation 3지도 3에피소드. 학습 시드 3개나 보류 분할로 확인된 값이 아니다. 주의: L3의 "3시드 평균"은 평가 시드이며 학습 시드는 1개다.

**R-32. TASK-174: 규칙을 끈 오버레이 조건(`off_legacy`)이 공식 벤치마크를 소수점까지 재현했다.**
- 값: `ensemble_ucb` 탐색률 0.9520476590, 결정 220.000, 보상 99.376, 거부된 이동 3429.333 (공식 `20261109T134827_...`과 동일); 시드별 (203, 237, 220) 결정, (2579, 4482, 3227) 거부. `mean_only` 0.9512580717 / 201.667 / 91.382 / 3890.333; 시드별 (126, 252, 227) 결정, (1050, 7062, 3559) 거부. 종료 시점 transport 지표: seed 20000 `bytes_generated=240087`, `bytes_delivered_unique=233728`, `radio_active_ticks=3.73`.
- 출처: TASK-174:L89-100, L65. "`off_legacy` 조건은 공식 벤치마크 수치를 **전 항목에서 똑같이** 재현했다."(L91)
- 상태: confirmatory 아님(구현 검증). PRE:L270(공식 재현 시험)의 기준.

**R-33. TASK-174: 조율 이동 루프만 켜고 규칙을 끈 조합(`off`)은 크게 나빠진다. 이 조합은 사전등록이 금지한다.**
- 값(3 에피소드 평균): `ensemble_ucb`/`off` 탐색률 0.8519, 결정 885.0, 보상 -1485.8, 거부된 이동 42512.0, 결정당 충돌 pooled 48.04, 목표 달성 1/3. `mean_only`/`off` 0.9346, 569.0, -949.1, 32853.0, 57.74, 2/3. 6 에피소드 중 3개가 1200 결정에서 잘림(탐색률 0.7384-0.8989). 결정당 충돌이 공식 대비 약 3배.
- 출처: TASK-174:L114, L119, L128. PRE:L80 "규칙을 모두 끄면서 조율 이동 루프만 켜는 조합(`legacy_motion=False`에 두 규칙 off)은 **금지**한다."
- 상태: exploratory. 원고에서 규칙 효과를 이동 루프 변경의 부수 효과로 설명하는 것은 이 대조군으로 반박된다(L128).

**R-34. TASK-174: 규칙 A, B 단독과 A+B의 조건별 전체 값(`ensemble_ucb` / `mean_only`, 3 에피소드 평균).**
- 값(탐색률 / 결정 수 / 보상 / 거부된 이동 / 결정당 충돌 pooled / 목표 달성):
  - `ensemble_ucb`/`rule_a`: 0.9522 / 146.0 / 204.4 / 576.3 / 3.95 / 3/3
  - `ensemble_ucb`/`rule_b`: 0.9521 / 169.7 / 201.3 / 0.0 / 0.00 / 3/3
  - `ensemble_ucb`/`rule_ab`: 0.9516 / 134.7 / 233.4 / 0.0 / 0.00 / 3/3
  - `mean_only`/`rule_a`: 0.9530 / 142.3 / 228.2 / 187.7 / 1.32 / 3/3
  - `mean_only`/`rule_b`: 0.9513 / 156.3 / 201.1 / 0.0 / 0.00 / 3/3
  - `mean_only`/`rule_ab`: 0.9533 / 139.3 / 236.6 / 0.0 / 0.00 / 3/3
- 지도별 `ensemble_ucb`/`rule_ab` 결정 수: logistics 125, office 148, factory 131. 지도별 `off_legacy`: logistics 203, office 237, factory 220.
- 부호 일관성: `rule_a`, `rule_b`, `rule_ab` 모두 2 체크포인트 x 3 지도 = 6쌍 전부에서 `off_legacy`보다 결정 수가 적다. 시드 반복이 없어 신뢰구간 없음.
- 출처: TASK-174:L115-122, L134-170, L180. "`rule_a`, `rule_b`, `rule_ab` 세 조건 모두 2체크포인트 x 3지도 = **6쌍 전부에서** `off_legacy`보다 결정 수가 적다."(L180)
- 상태: exploratory / single-seed. 결정 수 단축에는 규칙 A가 규칙 B보다 크게 기여(`rule_ab` 134.7 < `rule_a` 146.0 < `rule_b` 169.7, L245).

**R-35. TASK-174: 규칙 A+B 적용 후에도 결정 수는 비학습 local_frontier(51.0)의 2.6~2.7배이다.**
- 값(3 validation 에피소드): `ensemble_ucb` 결정 수 격차 169.0 → 83.7(50.5% 축소), `mean_only` 150.7 → 88.3(41.4% 축소). 비율 134.7 / 51.0 = 2.64. 보상 격차 `ensemble_ucb` 146.9 → 12.9(91.2% 축소), `mean_only` 154.9 → 9.7(93.7% 축소). 탐색률은 원래부터 거의 같음(0.9520 / 0.9513 → 0.9516 / 0.9533, local_frontier 0.9534). local_frontier 참조: logistics 56 결정(충돌 55, 0.98/결정), office 47(18, 0.38), factory 50(185, 3.70), 평균 결정 51.0, 보상 246.3, 결정당 충돌 1.69.
- 출처: TASK-174:L197-207, L174-178. "규칙을 다 켜도 학습 정책은 여전히 비학습 기준선보다 2.6~2.7배 많은 결정을 쓴다."(L207)
- 상태: exploratory. 학습 정책이 비학습 local_frontier를 결정 수에서 이기는 결과는 없다.

**R-36. TASK-174: 규칙 B의 충돌 0은 상당 부분 정의상의 결과이며, 보상 개선 상당 부분은 충돌 벌점 소멸분이다. 규칙 A는 로봇을 세워 두는 부작용이 있다.**
- 값: 규칙 B는 미세 이동 전에 칸을 서열대로 예약하므로 중앙 해결기가 거부할 이동이 남지 않는다(`sim2d/coordination.py:271-419`). 거부된 이동이 대기, 후퇴, 밀어내기로 대체됨. 발동 횟수(3 에피소드 합): `ensemble_ucb`/`rule_a` yields 1697, reselects 838, reselect_none 859; `ensemble_ucb`/`rule_b` waits 744, pushes 53, retreats 152, backoffs 32; `ensemble_ucb`/`rule_ab` yields 1282, reselects 851, reselect_none 431, waits 102, pushes 13, retreats 34, backoffs 2; `mean_only`/`rule_a` yields 1285, reselects 717, reselect_none 568; `mean_only`/`rule_b` waits 511, pushes 553, retreats 16, backoffs 87; `mean_only`/`rule_ab` yields 1242, reselects 782, reselect_none 460, waits 53, pushes 24, retreats 3, backoffs 2. `max_reselect=2` 소진(`yield_exhausted`)은 1~5회.
- 출처: TASK-174:L211, L217-220, L184-193. "이 수치를 충돌이 사라졌다고 인용하면 과장이다."(L217)
- 상태: exploratory. PRE:L247-256이 이 지표를 1차/2차 지표로 쓰지 않도록 규정. `rule_a` 단독에서도 결정당 충돌이 1.32(`mean_only`), 3.95(`ensemble_ucb`)로 떨어졌으므로 개선이 전적으로 지표 정의 때문은 아니다(L213).

**R-37. TASK-174 한계 목록(원문 그대로 인용 가능한 것들).**
- 값: 조건별 3 에피소드이고 시드 반복이 없다. `best` 체크포인트 한 종류만(`last`, `none`, `random_tilt`에는 오버레이 미적용). 학습 시 규칙을 넣은 효과는 측정하지 않음(평가 전용 클래스). 규칙 A의 재선택 정책을 휴리스틱으로 되돌린 대조는 미측정. 규칙 추가 계산 약 0.27초/결정(단독 실행 기준). 에피소드 1건(`ensemble_ucb`/`off`/logistics)이 623초 걸림(5조건 동시 실행 때문; 단독이면 1200결정이 약 5~6분). 나머지 29에피소드는 47~455초. 고장과 중계는 다루지 않음(`fault_preset='none'`, `relay_policy='none'`).
- 출처: TASK-174:L215-226.
- 상태: exploratory.

### TASK-176 시스템 분석(통신 자원, 시간 모델)

공통 조건(TASK-176): 저장된 원시 결과만 집계한 정적 분석(추가 학습·환경 실행 없음). 15개 조건 = 2026-11-09 공식 학습 4종(`none`, `mean_only`, `random_tilt`, `ensemble_ucb`; 학습 시드 7 단일) + TASK-174 오버레이 10종 + 비학습 local_frontier. 모두 validation 3지도(logistics 20000, office 20001, factory 20002) 각 1 에피소드, 16대, 통신 반경 20 m(50셀), MTU 1500 B, rate 1,000,000 bits/tick, 큐 용량 1 MB. 본 장부 작성 중 raw `results.jsonl`에서 아래 값을 직접 재계산해 TASK-176 표와 일치함을 확인했다(재계산 스크립트는 읽기 전용).

**R-38. TASK-176 15개 조건 통신 집계 표의 열 정의(원고에 표를 옮길 때 필수).**
- 값(재계산 확인): `Gen`, `Del`(MB, 1 MB = 1e6 B 기준), `Steps`, `Coverage`, `RadioTk`는 3 에피소드 **평균**이고, `Retries`, `NoRoute`, `Exhaust`는 3 에피소드 **합**이다(예: local_frontier 314 = 227 + 87 + 0, 180 = 64 + 116 + 0, 45 = 16 + 29 + 0). 표 머리말의 "3시드 평균"은 이 점에서 부정확하다. 결정당 트래픽 `kB/Dec`는 (평균 Gen) / (평균 Steps)로 계산된다(local_frontier 5.837e6 / 51.0 = 114.45 kB).
- 출처: TASK-176:L68, L72. raw: `results/active_exploration/posttraining/20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb/results.jsonl` 및 TASK174 하위 폴더(재계산 일치).
- 상태: exploratory / single-seed(학습 시드 7). 에피소드 3개 합이므로 평균이 아님.

**R-39. TASK-176 조건별 통신 수치(원시값 재계산 확인): local_frontier는 결정당 트래픽이 114.45 kB로 전 조건 최고이다.**
- 값(Steps / Coverage / Gen MB / Del MB / Goodput / B/Cell / kB/Dec / Retries(합) / NoRoute(합) / Exhaust(합) / RadioTk):
  - official local_frontier: 51.0 / 0.9534 / 5.837 / 5.113 / 87.6% / 166.3 / **114.45** / 314 / 180 / 45 / 147.4
  - official none: 562.3 / 0.8909 / 7.248 / 6.084 / 83.9% / 211.3 / 12.89 / 106 / 0 / 0 / 151.7
  - official mean_only: 201.7 / 0.9513 / 7.485 / 6.299 / 84.2% / 205.3 / 37.11 / 269 / 180 / 45 / 149.3
  - official random_tilt: 1200.0 / 0.8017 / 5.533 / 4.730 / 85.5% / 183.5 / 4.61 / 90 / 120 / 30 / 115.4
  - official ensemble_ucb (= off_legacy): 220.0 / 0.9520 / 7.592 / 6.413 / 84.5% / 208.9 / 34.51 / 608 / 265 / 48 / 168.3
  - ensemble_ucb off: 885.0 / 0.8519 / 5.864 / 5.086 / 86.7% / 184.7 / 6.63 / 608 / 265 / 48 / 142.7
  - ensemble_ucb rule_a: 146.0 / 0.9522 / 8.170 / 6.734 / 82.4% / 219.3 / 55.96 / 572 / 331 / 74 / 193.0
  - ensemble_ucb rule_b: 169.7 / 0.9521 / 7.959 / 6.699 / 84.2% / 218.2 / 46.91 / 401 / 256 / 64 / 173.6
  - ensemble_ucb rule_ab: 134.7 / 0.9516 / 8.230 / 6.875 / 83.5% / 224.0 / 61.12 / 472 / 331 / 74 / 190.8
  - mean_only off_legacy: 201.7 / 0.9513 / 7.485 / 6.299 / 84.2% / 205.3 / 37.11 / 269 / 180 / 45 / 149.3
  - mean_only off: 569.0 / 0.9346 / 6.656 / 5.658 / 85.0% / 187.6 / 11.70 / 150 / 160 / 10 / 133.9
  - mean_only rule_a: 142.3 / 0.9530 / 7.811 / 6.666 / 85.3% / 216.9 / 54.88 / 0 / 0 / 0 / 164.2
  - mean_only rule_b: 156.3 / 0.9513 / 7.997 / 6.684 / 83.6% / 217.9 / 51.15 / 607 / 798 / 191 / 156.8
  - mean_only rule_ab: 139.3 / 0.9533 / 7.839 / 6.681 / 85.2% / 217.3 / 56.26 / 0 / 0 / 0 / 160.4
- 에피소드별(재계산): local_frontier retries [227, 87, 0] / no_route [64, 116, 0] (logistics, office, factory 순); mean_only rule_b retries [493, 114, 0] / no_route [646, 152, 0]; ensemble_ucb off_legacy retries [210, 391, 7] / no_route [258, 0, 7]. `QWaitTk` 열은 재계산하지 않았다(미확인).
- 출처: TASK-176:L72-86, L132-134. "`local_frontier`는 5.837 MB를 51.0결정에 나눠 담아 결정당 **114.45 kB**를 기록했다."(L134)
- 상태: exploratory / single-seed. 관찰 주의: `ensemble_ucb`의 `off`와 `off_legacy`는 서로 다른 궤적(결정 885.0 대 220.0)인데도 에피소드별 retries/no_route/exhaust가 정확히 같다(608/265/48; [210, 391, 7], [258, 0, 7]). 원시값에서 확인되는 사실이며 원인은 조사하지 않았다(초기 혼잡 구간이 궤적 분기 전이었을 가능성은 미검증 가설).

**R-40. TASK-176 Goodput 비율(bytes_delivered_unique / bytes_generated)은 전 조건에서 82.4%~87.6%이다.**
- 값: 최저 82.4%(ensemble_ucb rule_a), 최고 87.6%(local_frontier). 학습 조건 82.4%~86.7%(표 값).
- 출처: TASK-176:L98-100.
- 상태: exploratory. 두 byte 열은 정의가 달라(generated는 헤더와 ACK 포함, delivered_unique는 application envelope) 차이를 "손실 바이트"로 해석하지 못한다(TASK-163 §6, PRE:L196). TASK-176:L99의 "생성 바이트의 약 12.4% ~ 17.6%가 순수 네트워크 프로토콜 제어 오버헤드"는 정의 차이를 오버헤드로 해석한 표현이라 그대로 쓰면 안 된다(TASK-163:L119와 충돌).

**R-41. TASK-176: 발견 셀당 전달 바이트(B/Cell)는 local_frontier가 166.3으로 가장 낮고 학습 구성은 205.3~224.0이다.**
- 값: local_frontier 166.3; mean_only 205.3(+23.5%), ensemble_ucb 208.9(+25.6%), ensemble_ucb rule_ab 224.0(+34.7%). Goodput은 local_frontier 87.6%, 학습 모델 82.4~85.2%.
- 출처: TASK-176:L93, L209-210. "비학습 기준선 local_frontier는 셀당 166.3 바이트를 소모하여 가장 경제적이다."(L93)
- 상태: exploratory / single-seed. 불일치 주의: TASK-176:L233(5절 표)는 "학습 모델(205~224B) 대비 19~26% 더 적은 통신"이라 쓰고 L206은 "20% 이상 더 많이 소모", L93은 "23.5%~34.7%"를 쓴다. 기준 방향이 서로 다른 백분율이므로(166.3 대비 증가율 대 학습 값 대비 절감률) 원고에 쓸 때는 한 가지 기준을 명시해야 한다. L93의 "약 92,000셀 발견" 기준은 이 장부에서 재확인하지 못했다(미확인).

**R-42. TASK-176 조율 규칙 적용 시 총 생성량과 결정당 트래픽 변화의 산술 분해(조정자 정정 반영).**
- 값: `ensemble_ucb` off_legacy → rule_ab: 결정 수 감소 효과 1.634x(+63.4%) x 총 생성량 증가 1.084x(+8.4%) = 1.771x(결정당 트래픽 34.51 → 61.12 kB, +77.1%). `mean_only` off_legacy → rule_ab: 1.447x x 1.047x = 1.515x(37.11 → 56.26 kB, +51.6%, 일부 문서에서 51.7%). 총 생성 바이트 `ensemble_ucb` 7.592 → 8.230 MB(+8.4%), `mean_only` 7.485 → 7.839 MB(+4.7%). 무선 활성 틱 `ensemble_ucb` 168.3 → 190.8(+13.4%).
- 출처: TASK-176:L110, L113-114, L125-130. "**실제로 새로 발생한 통신량 증가는 +8.4%뿐**이다."(L130)
- 상태: exploratory. 조정자 정정(L110): 결정당 트래픽 증가는 "통신 역설"이 아니며 증가분의 80~87%는 결정 수 감소의 산술적 귀결이다. TASK-176:L230(5절 표)과 L240(6절)에 남아 있는 "통신 역설: 확인된 사실", "통신 부하는 결정당 52~77% 급증" 문구는 정정 이전 초안의 잔존이므로 쓰면 안 된다(X-계열 참조).

**R-43. TASK-176: 규칙 A는 재전송과 no_route를 0으로, 규칙 B 단독은 재전송 607과 no_route 798로 만든다(`mean_only`, validation 3 에피소드 합, 원시값 확인).**
- 값: `mean_only` rule_a와 rule_ab는 3 에피소드 모두 retries 0, no_route 0, exhaust 0. `mean_only` rule_b: retries 607, no_route 798, retry_exhausted 191(logistics에서 no_route 646). 같은 체크포인트의 off_legacy는 retries 269, no_route 180, exhaust 45. 반면 `ensemble_ucb`는 rule_a retries 572, no_route 331, exhaust 74이고 rule_ab 472 / 331 / 74로 **규칙 A를 켜도 0이 되지 않았다**(TASK-176:L79, L81). 즉 "규칙 A가 재전송과 no_route를 0으로 만든다"는 `mean_only` 한 체크포인트에서만 관측된다.
- 출처: TASK-176:L84-86, L105-106, L145; 재계산 일치(retries/no_route/exhaust = 607/798/191, 0/0/0).
- 상태: exploratory / single-seed. TASK-176:L145와 L173의 기제 서술("후퇴·비킴으로 통신 거리를 벗어나 링크 파괴")은 검증하지 않은 해석이다. 규칙 B 단독 mean_only 3 에피소드의 후퇴 16회, 비킴 87회는 TASK-174:L190의 값이지만 후퇴/비킴과 no_route 사이의 인과는 측정되지 않았다. TASK-176:L104의 "factory 지도에서는 전 조건에서 no_route가 0회"는 원시값과 맞지 않는다(official ensemble_ucb, off, off_legacy의 factory no_route = 7, 위 에피소드별 값).

**R-44. TASK-176: 에이전트별 보상 분포(갇힌 로봇) 원시값 재계산.**
- 값: 음수 보상 로봇 수(logistics, office, factory 순) — `ensemble_ucb` off_legacy [3, 4, 4], rule_ab [0, 0, 0]; `mean_only` off_legacy [0, 7, 5], rule_ab [0, 0, 0]. 에이전트 보상의 모표준편차 `ensemble_ucb` off_legacy [168.2, 172.5, 143.0], rule_ab [101.5, 131.6, 118.1]; `mean_only` off_legacy [102.5, 256.5, 126.2], rule_ab [99.3, 122.5, 97.3]. 최소 보상 `ensemble_ucb` off_legacy [-222.3, -268.0, -129.4], `mean_only` off_legacy [20.0, -418.3, -136.9].
- 출처: 재계산(raw `results.jsonl`의 `agent_rewards`); TASK-176:L118, L142, L161 의 "음수 3~7대, 표준편차 168~256"과 부분 일치(`mean_only` logistics는 음수 0대, 표준편차 102.5).
- 상태: exploratory. "갇힌 로봇은 `_own_log`가 비어 MAP_DELTA를 만들지 않아 전송량이 5~8% 늘었다"는 기제는 코드·로그로 직접 재확인하지 않았다(미확인). 총량 +4.7%, +8.4%는 재계산과 일치하나 원인 귀속은 가설이다.

**R-45. TASK-176 시간 모델: tick과 초의 변환은 가정에 의존하며 고정 변환식은 없다.**
- 값(가정 하 환산): LoCoBot `V_MAX`=0.460 m/s(`deploy/marl/marl_explore/config.py:88`), Stretch 0.25 m/s, `W_MAX`=3.948 rad/s. 2.0 m를 최고속도로 직진한다고 가정하면 1 결정 ≈ 4.348 s, 1 micro-step ≈ 0.870 s, 결정당 6 tick 가정 시 1 tick ≈ 0.725 s, R_SI ≈ 1.38 Mbps, T_ACK_SI = 7.25 s. 이종 로봇이면 같은 2.0 m가 LoCoBot 4.35 s, Stretch 8.00 s.
- 출처: TASK-176:L33-47, L56-58, L228. "'1 decision = 4.35초'라는 환산은 '모든 로봇이 최고속도로 5셀을 온전히 직진 이동하고 충돌이 전혀 발생하지 않는다'는 극단적 가정이 충족될 때만 성립하는 추정치다."(L58)
- 상태: 가정(추정). 원고에서 이 환산을 사실처럼 쓰면 안 된다. PRE:L195는 tick 기반 통신 지표를 초나 물리 시간으로 환산해 주장하지 않도록 규정한다. TASK-176:L245가 권고한 "1.38 Mbps, 결정당 약 4.35초 기준의 이상적 환산으로 명시"는 TASK-163/사전등록 규정과 충돌하므로 주의.

**R-46. TASK-176 4.3절 "이벤트 구동형 클록은 이동 정체 시 통신 시간을 멈춘다"의 근거 범위.**
- 값: TASK-163의 수동 fixture에서 이동 불가 상태 20회 x 5 micro-step(=100 micro-step) 동안 `clock 1.0 → 1.0`, `sense_calls=0`, `derived_recomputes=0`, `undelivered_backlog=1`. TASK-176:L195의 "벤치마크 QWaitTk 0.16~0.18 tick은 정체 구간의 대기 시간이 누락된 왜곡된 값"은 정량 검증 없는 추론이다.
- 출처: TASK-163:L79; TASK-176:L55, L187-195.
- 상태: fixture 기반 구조적 사실 + 미검증 추론. 전체 Gym 에피소드에서 clock 동결이 실제 얼마나 발생했는지는 측정되지 않았다(TASK-163:L79 "전체 Gym reset/step을 실행한 결과로 확대 해석하지 않는다").

### TASK-180 관문 A.3 재측정과 관문 3(validation 사전 보정)

공통 조건(TASK-180): 평가기는 TASK-178의 `scripts/task178_heldout_eval.py`를 수정 없이 사용. 역할 `validation`, 지도 3종(logistics `synthetic_logistics__n016_b21000`, office `..._office__...`, factory `..._factory__...`), 선택 시드 20000~20014(짝 15개 = 지도당 5), 학습 시드 7, 13, 29, 체크포인트 `best`, `max_steps=1200`(지평 H), 조건 `B0`(`none` producer, greedy, 규칙 없음, `legacy_motion=True`), `P`(`ensemble_ucb` producer, greedy, 규칙 A와 B), `R1`(비학습 local_frontier, 학습 시드마다 그 시드의 `B0` producer 환경 설정 사용), 총 135 에피소드. CPU 전용, 보류 분할은 열지 않음. 증거: `results/active_exploration/posttraining/TASK180_gate3_precalibration_20261111/{analysis.json, trainseed_{7,13,29}/{B0,P,R1}/{identity.json, results.jsonl, map_episodes.jsonl}}`, `TASK180_pair_identity_20261111/probes.json`.

**R-47. TASK-180 관문 A.3: 3학습시드 x 7조건 x 3선택시드의 짝 동일성은 성립한다(63건, 불일치 0건). 관문 3 135에피소드에서도 재확인.**
- 값: 선택 시드 20000 → 스폰 시드 1635134918, 20001 → 1462267863, 20002 → 1053468800(지도 ID·SHA-256은 R-03과 같음). `training_seed` 필드 전부 요청값과 일치.
- 출처: TASK-180:L28-38, L110-112. "A.3의 범위 제한(\"학습 시드 13·29가 완료되지 않아 1시드만 실측\")은 이것으로 해소됐다."(L38)
- 상태: confirmatory 아님(평가기 수용 점검). 선택 시드 20000~20014 전체의 짝 동일성은 관문 3의 135에피소드에서 재확인(L112).

**R-48. TASK-180 관문 3 핵심: `R_val = 0.4202`(점추정, 0.60 문턱 이하), 학습 시드 부호 일관성 2/3이므로 사전등록 6.5절 판정은 "무익(FUTILE)"이다.**
- 값(15짝, 학습 시드 3개를 먼저 평균): `Σ D̄95(P)` = 1704.33, `Σ D̄95(B0)` = 4056.33, `R_val` = 0.4202(원시값 재계산 0.42016599556249495), 짝 차이 평균 `Δ̄` = 156.80 결정. 학습 시드별 `Δ̄_s = mean_pair(D95(B0,s) − D95(P,s))`: 시드 7 = +437.47, 시드 13 = −10.73(부호 불일치), 시드 29 = +43.67. 부호 일관성 2/3.
- 조건: 위 공통 조건. 이 값은 validation(`best` 선택에 쓰인 지도)에서 나온 것이며 확증 증거가 아니다.
- 출처: TASK-180:L3, L65-77, L116-121. "OR 조건이므로 **판정: 무익(FUTILE)**."(L121); analysis.json(`R_val`=0.42016599556249495, `delta_bar`=156.8, `sign_per_seed`={7: 437.4667, 13: -10.7333, 29: 43.6667}, `sign_consistent_3of3`=false, `futile_per_section_6_5`=true).
- 상태: exploratory(사전 보정 단계; 확증 패스 아님). 사전등록 PRE:L240 "validation 사전 보정에서 `R_val` 점추정이 **0.60을 초과**하거나 학습 시드 부호 일관성이 3/3이 아니면, 확증 패스를 실행하지 않는다." 주의: PRE:L240의 원문 문장은 두 기준을 "또는"으로 묶으며, TASK-180은 이를 OR로 적용했다. 부록 B(PRE:L462-498)가 학습 시드를 7개로 확장하며 이 판정의 "해석을 바꾸지 않는다"고 명시(PRE:L468). 무익 판정은 유효하고 취소되지 않았다.

**R-49. TASK-180: 조건별·학습 시드별 D95 평균과 검열 수(원시 results.jsonl 재계산, 15짝, `D95 = steps`, 검열은 지평 1200에서 미도달).**
- 값(평균 D95 / 검열 수 / 평균 최종 coverage / 평균 보상 / 최소~최대):
  - 학습 시드 7: `B0` 576.667 / **5** / 0.9025 / -589.94 / 194~1200; `P` 139.200 / 0 / 0.9509 / 231.51 / 113~175; `R1` 58.867 / 0 / 0.9525 / 241.82 / 44~98.
  - 학습 시드 13: `B0` 118.067 / 0 / 0.9508 / 206.30 / 80~165; `P` 128.800 / 0 / 0.9512 / 233.87 / 82~221; `R1` 58.867 / 0 / 0.9525 / 241.82 / 44~98.
  - 학습 시드 29: `B0` 116.533 / 0 / 0.9519 / 216.85 / 77~174; `P` 72.867 / 0 / 0.9530 / 245.03 / 44~127; `R1` 58.867 / 0 / 0.9525 / 241.82 / 44~98.
  - 3 학습 시드 평균(짝별 seed-평균 D̄95): `B0` 270.4222(합 4056.3333), `P` 113.6222(합 1704.3333), `R1` 58.8667(합 883.0). `R1`은 3 학습 시드 모두 같은 값(결정론적).
- 검열 5건: `B0` 학습 시드 7의 선택 시드 20000, 20003, 20004, 20008, 20012(전부 `B0` 시드 7). 시드 13과 29에서는 `B0`, `P`, `R1` 모두 검열 0.
- 짝별 부호: 시드 7 `B0 − P` 양수 15/15; 시드 13 양수 4, 음수 11(제안 `P`가 `B0`보다 느린 짝이 11/15); 시드 29 양수 15/15.
- 출처: TASK-180:L83-87(시드별 서술), analysis.json(`dbar_B0`, `dbar_P`, `sign_per_seed`), raw `trainseed_*/{B0,P,R1}/results.jsonl` 재계산. "학습 시드 7의 `B0`가 통계를 지배한다. 15짝 중 5짝이 1200결정까지 검열됐고..."(TASK-180:L134)
- 상태: exploratory / validation(선택 사용됨). 학습 시드 3개, 선택 시드 20000~20014 15짝. 시드 7 `B0`가 풀링 비를 지배한다는 사실을 반드시 병기. 시드 7 `B0`가 자주 검열되는 원인은 조사하지 않았다(TASK-180:L138).

**R-50. TASK-180: 짝 안에서 학습 정책(`P`)은 비학습 local_frontier(`R1`)보다 느리다. validation 관문 3 범위에서 학습 정책이 `R1`을 결정 수에서 이기는 조건은 관측되지 않았다.**
- 값(15짝, 평균 D95): `P` 113.6222 대 `R1` 58.8667. 비 `P/R1` = 1.9302(역수 `R1/P` = 0.5181), 차이 `P − R1` = +54.756 결정. `B0` 대 `R1`: 270.4222 대 58.8667, 비 4.594, 차이 +211.556.
- 학습 시드별 `P/R1`: 시드 7 2.3647(`P` 139.200 대 58.867; 15/15짝에서 `P`가 느림), 시드 13 2.1880(128.800 대 58.867; 15/15짝에서 `P`가 느림), 시드 29 1.2378(72.867 대 58.867; 11/15짝에서 `P`가 느림). 시드 29의 평균 차이 +14.0 결정이 가장 작다. `P`가 `R1`보다 빠른 짝은 시드 29에서 3개뿐이다(선택 시드 20005: 59 대 65, 20006: 55 대 57, 20011: 75 대 98), 동률 1개(20007: 44 대 44). 시드 7과 13에서는 `P`가 `R1`보다 빠르거나 같은 짝이 0개이다(원시값 재계산).
- 조건: R-48, R-49와 같음(validation 15짝, 학습 시드 3개, `best`). 보류 분할의 값은 없음.
- 출처: 재계산(raw results.jsonl) + analysis.json(`mean_P`=113.622, `mean_B0`=270.422). 같은 조건의 보상: `R1` 평균 보상 241.82, `P` 236.80, `B0` -55.60(analysis.json `descriptive`; 45 에피소드 풀링).
- 상태: exploratory. PRE:L62, L305, 사전 고정 규칙(결정 수에 대해 비학습 기준선과의 동등성이나 우월성을 주장하지 않음)과 일치. TASK-174 오버레이(R-35: 134.7 대 51.0)와 같은 방향의 결과.

**R-51. TASK-180 서술 지표: 성공률과 최종 coverage(45 에피소드 풀링, 관문 판정에 쓰지 않음).**
- 값: `B0` 성공 88.9%(40/45, 검열 5건 모두 학습 시드 7), 평균 최종 coverage 0.9351(원시 0.9350590176456559), 평균 보상 -55.60. `P` 100%(45/45), 0.9517, 236.80. `R1` 100%(45/45), 0.9525, 241.82. 짝 단위 성공률 차이(`P − B0`) 평균 +0.1111, 최종 coverage 차이 평균 +0.0167.
- 출처: TASK-180:L91-97; analysis.json(`descriptive`, `mean_success_rate_diff_P_minus_B0`=0.11111, `mean_final_coverage_diff_P_minus_B0`=0.016668).
- 상태: exploratory. TASK-180:L97 "1차 판정이 무익이므로 이 관문들은 이번 결과에서 의미가 없다"(비열등 관문 G-S, G-C는 판정 전제가 아님).

**R-52. TASK-180: 스폰 시드 변동 계수(CV, 6.4절 맥락 정보)는 측정되었고 문턱 상향 규칙은 적용되지 않았다(무익 판정 이후이며 보류 분할 미개봉).**
- 값(지도별, 같은 지도·학습 시드 평균·스폰 시드만 다른 5관측의 CV): `B0` logistics 49.07%, office 66.25%, factory 60.02%; `P` logistics 22.92%, office 10.70%, factory 3.27%. 15짝 풀링 CV(analysis.json): `B0` 0.5835(mean 270.42, sd 157.79), `P` 0.1432(mean 113.62, sd 16.27).
- 출처: TASK-180:L103-108; analysis.json(`cv_B0`=0.583481994706501, `cv_P`=0.14320220815108195). 측정값은 문턱을 낮추는 데 쓸 수 없다(PRE:L280).
- 상태: exploratory. CV 정의(지도 축 고정 여부)는 TASK-180이 하나를 선택한 것이다(L135).

**R-53. TASK-180 한계(원문): 부트스트랩 신뢰구간은 계산하지 않았고, 시드 7 `B0` 검열 대입은 제안에 유리한 방향이다.**
- 값: 사전등록 5.2절의 10000회 부트스트랩·percentile/BCa 구간은 관문 3에서 계산하지 않았다. 시드 7 `B0`의 검열 대입(`D95:=H`)은 "실패가 많은 조건에 불리"한 방향이라 사전등록이 보수적이라 했으나, 여기서는 그 조건이 `B0`(기준선)라서 `R_val`을 작게(제안에 유리하게) 만드는 방향으로 작용했다. 그럼에도 부호 일관성 실패로 판정은 바뀌지 않는다.
- 출처: TASK-180:L133-134. PRE:L141 "검열 대입 (i)은 실패가 많은 조건의 값을 과소평가하므로 제안 구성에 **불리한** 방향으로 보수적이다"는 문장은 기준선 `B0`가 검열되는 이 사례에서 방향이 반대다(원고에서 PRE:L141의 일반 서술을 그대로 옮기면 안 된다).
- 상태: exploratory.

### TASK-181 시드 7 B0 약세 진단 / TASK-183 producer 사용 가능성 관문 / AUDIT-184 종료 조건 재설계 감사 (TASK-182 정정 포함)

공통: 학습 producer 14개(2 기구 x 7 학습 시드 7, 13, 29, 31, 37, 41, 43; 목록 `runs/active_exploration/confirmatory_producers.json`), 모두 `COMPLETE_CONFIRMED`. 학습 설정은 100 업데이트, rollout 128, 16대, `density_matched`, transport. 이 절의 값은 학습 로그(`metrics.csv`, `train.log`) 기반이며 보류 분할과 무관하다.

**R-54. TASK-181: `none` 시드 7 producer는 100 업데이트 동안 한 번도 수렴하지 않았고, `best` 체크포인트는 마지막 업데이트(100)에서 저장된 스냅숏이다.**
- 값: `none` 검증 탐색률(10 업데이트 간격 평가) 시드 7: 0.9473(upd 10), 0.8494, 0.7314, 0.6867, 0.6489, 0.6643, 0.9406, 0.9001, 0.8186, 0.9521(upd 100). 업데이트 30 이후 8회 평가 평균 0.7928, 표준편차 0.1181, 최저 0.6489, 0.90 미달 5/8. 시드 13: 평균 0.9515, 표준편차 0.0006, 최저 0.9504, 0/8; 시드 29: 0.9520, 0.0006, 0.9511, 0/8. 시드 7 `Best model saved`는 단 2회(upd 10: 탐색률 0.947 / 보상 -1040.61, upd 100: 0.952 / -22.21). 시드 13의 `best` 갱신 보상 순서는 +112.69 → +218.49 → +213.04(TASK-181:L62)이고 최종 `best` 보상은 +213.04(`producer_admissibility.json`), 시드 29는 +229.79. 따라서 TASK-181:L64의 "시드 13은 +218.49"는 중간 저장 시점의 값이며 최종 best 보상과 다르다(원고에는 최종값 +213.04 사용).
- 출처: TASK-181:L9, L20-43, L55-64, L84-88. "시드 7의 `none` 정책은 100 업데이트 동안 한 번도 수렴하지 않았고..."(L9)
- 상태: exploratory(학습 로그 진단, 독립 감사 없음 — L103). 가설 판정(L82-88): 이른 체크포인트 가설 반박, 수렴 양상 (a)+(b) 지지, 검열 5건 지도 편중 부분 지지(office 3, factory 1, logistics 1), 엔트로피 약한 지지. 시드 7을 표본에서 제외하지 않는다(PRE:L491).

**R-55. TASK-181 §6: 비수렴은 `none`/시드 7 고유가 아니라 두 기구 모두에서 나타난다(관문 3 부호 뒤집힘의 설명).**
- 값(업데이트 30 이후 검증 탐색률 `cov_std` / 0.90 미달 횟수 `dips` / `best` 보상): `ensemble_ucb` 시드 7 0.1160 / 4 / +136.40 비수렴, 시드 13 0.1273 / 3 / +143.89 비수렴, 시드 29 0.0010 / 0 / +218.89 수렴, 시드 31 0.0532 / 1 / +170.95 경계. `none` 시드 7 0.1181 / 5 / -22.21 비수렴, 시드 13 0.0006 / 0 / +213.04 수렴, 시드 29 0.0006 / 0 / +229.79 수렴. 관문 3의 학습 시드 13 부호 뒤집힘은 `none`(`B0`)은 수렴, `ensemble_ucb`(`P`)는 비수렴(`cov_std` 0.1273, `dips` 3, `cov_min` 0.5562)이었기 때문이라는 해석.
- 출처: TASK-181:L112-139. "**즉 시드 13의 부호 뒤집힘은 기준선이 유난히 강했기 때문이 아니라, 제안 구성 자신이 그 시드에서 수렴에 실패했기 때문이다.**"(L137)
- 상태: exploratory. 이 해석은 비수렴 지표와의 대응이며 인과 시험이 아니다. TASK-181:L151: 기본값 `none`의 레거시 동등성은 구형 producer와 새 `none` producer의 `cov_std`와 `best` 보상이 3시드 모두 일치(예: 시드 7 둘 다 0.1181 / -22.21)하지만 서로 다른 날 다른 프로세스 결과의 일치 관측이며 중간 텐서 비트 일치 검사는 아니다.

**R-56. TASK-183 / B.5: producer 사용 가능성(저장된 `best` 체크포인트의 검증 탐색률 >= 0.95) 판정, `none` 6/7, `ensemble_ucb` 5/7(`producer_admissibility.json`, 완료된 14개).**
- 값(`best_final_coverage` / `best_final_reward` / `cov_std` / `dips`):
  - `ensemble_ucb`: 시드 7 사용 가능 0.953 / +136.40 / 0.1160 / 4; 13 가능 0.951 / +143.89 / 0.1273 / 3; 29 가능 0.954 / +218.89 / 0.0010 / 0; 31 가능 0.955 / +170.95 / 0.0532 / 1; 37 가능 0.951 / +190.52 / 0.0612 / 2; **41 사용 불가 0.758 / -1309.66 / 0.0408 / 8**; **43 사용 불가 0.939 / -507.65 / 0.0488 / 6**. 사용 가능 5/7.
  - `none`: 시드 7 가능 0.952 / -22.21 / 0.1181 / 5; 13 가능 0.952 / +213.04 / 0.0006 / 0; 29 가능 0.953 / +229.79 / 0.0006 / 0; 31 가능 0.953 / +243.98 / 0.0007 / 0; 37 가능 0.953 / +150.85 / 0.0563 / 2; **41 사용 불가 0.855 / -1743.73 / 0.0555 / 8**; 43 가능 0.952 / +142.74 / 0.0041 / 0. 사용 가능 6/7.
  - 단일 시드 탐침: `mean_only` 시드 7 가능 0.951 / +70.35; `random_tilt` 시드 7 **사용 불가** 0.920 / -1000.80.
- 조건: 판정 시각 기준 `producer_admissibility.json`(`criterion`: "pre-registration Appendix B.5.2 (fixed 2026-11-12 00:20 KST)"). `none` 31, 37, 41, 43은 TASK-183 작성 시점(2026-11-12 00:30)에는 미완료였고 이후 완료되어 판정이 채워졌다(TASK-183:L36-37은 당시 "미완료(판정 보류)").
- 출처: `runs/active_exploration/producer_admissibility.json`(위 값 직접 확인); TASK-183:L27-39; PRE:L518.
- 상태: B.5는 `ensemble_ucb` 팔에 대해 눈가림이 아니다(PRE:L506; `none` 확장 4시드만 눈가림 범위). 한계: "목표는 넘겼지만 불안정한" producer(시드 7, 13: `cov_std` 0.116, 0.127)는 사용 가능으로 판정됨(TASK-183:L70). 이 문서들은 사용 가능성 층 민감도 분석 결과(7시드 전부 대 사용 가능만)를 제시하지 않는다: 7시드 평가 결과는 존재하지 않음(R-70 참조).

**R-57. TASK-183: 사전등록 비교 경로는 구세대 `none` producer로 오염되지 않았다(6/6 일치).**
- 값: `confirmatory_producers.json`의 6개(`none` s7 `20261109_141441_c9541bd60806`, `ensemble_ucb` s7 `20261109_174744_ca8dc52badef`, `none` s13 `20261111_022017_dd0991c1dc22`, `ensemble_ucb` s13 `20261110_141508_5d55ae8faea7`, `none` s29 `20261110_221134_f989fb452dec`, `ensemble_ucb` s29 `20261110_212316_76ccac14233f`)가 B.5 판정의 독립 선택과 6/6 일치. 저장소에는 두 벌의 `none` producer 집합이 공존(11-04 run은 노트북 07/08과 TASK-162~168이 쓰는 `GPU_SEED_RUNS`; 11-09 이후 run은 사전등록 비교).
- 출처: TASK-183:L57-59, L79-95.
- 상태: 구조적 사실. 원고에서 TASK-162~168의 학습 시드 7 결과(구세대 producer `20261105_020801_2626ae18e828`)와 TASK-174/180의 학습 시드 7 `none` producer(`20261109_141441_c9541bd60806`)는 서로 다른 run임을 구분해 인용할 것. 단 TASK-181:L147-149는 두 producer의 학습 로그 지표가 3시드 모두 일치(시드 7: 둘 다 `cov_std` 0.1181, best 보상 -22.21)함을 보였다.

**R-58. AUDIT-184: 학습 곡선의 train coverage "업데이트 2 포화"는 구조적 착시이며 지표 포화일 뿐 학습 정체의 증거가 아니다.**
- 값: train `coverage`는 에피소드가 끝날 때만 기록되고(`train.py:1003-1009`), 종료 규칙이 `coverage >= target_coverage`(0.95)이므로 기록값은 0.95 직상으로 상한 고정(`env.py:882-883`). 업데이트 1의 낮은 값은 완료 에피소드가 없을 때의 폴백(진행 중 값). 예: `none` 시드 7 업데이트 1 `episode_count=0`, coverage 0.1476; 업데이트 2 `episode_count=1`, coverage 0.9539. 시드 41의 `none`과 `ensemble_ucb` 모두 업데이트 1 값 0.1490. 14개 producer 전부 업데이트 3 이후 train coverage 최솟값 0.9500(학습 지도에서는 샘플링 수집 기준 모든 에피소드가 1200 결정 안에 0.95 도달).
- 출처: AUDIT-184:L9, L26-53; TASK-182:L204-225(정정). "**H-B 지지.** 학습 곡선의 train coverage는 위로는 종료 규칙이, 아래로는 '학습 지도 과제가 전부 성공한다'는 사실이 고정하는, **변별력이 0에 가까운 지표**다."(AUDIT-184:L51)
- 상태: 확인된 사실(코드 + 원자료). 이 지표로 학습 정체를 주장한 문장은 철회(X 항목). 학습 지도 성공은 샘플링 읽기 기준이며 greedy 평가 능력이 아니다(AUDIT-184:L53).

**R-59. AUDIT-184 §3: 학습 에피소드 길이(학습 지도에서 0.95 도달까지 결정 수의 대응물, `episode_count` 증분으로 복원)는 14개 producer 중 8개에서 17~52% 줄고, 6개는 거의 변하지 않거나 늘었다.**
- 값(AUDIT-184 표, 업데이트 3~20 대비 81~100, 복원 = 128 x 구간 업데이트 수 / 구간 종료 에피소드 수; 이 장부에서 `metrics.csv`로 전수 재계산해 소수 첫째 자리까지 일치 확인):
  - `none`: s7 153.6 → 170.7 (비 1.11), s13 153.6 → 160.0 (1.04), s29 164.6 → 88.3 (0.54), s31 153.6 → 106.7 (0.69), s37 164.6 → 121.9 (0.74), s41 153.6 → 150.6 (0.98), s43 153.6 → 128.0 (0.83).
  - `ensemble_ucb`: s7 164.6 → 170.7 (1.04), s13 153.6 → 128.0 (0.83), s29 177.2 → 85.3 (0.48), s31 153.6 → 82.6 (0.54), s37 164.6 → 111.3 (0.68), s41 153.6 → 150.6 (0.98), s43 164.6 → 160.0 (0.97).
  - 비율 < 1은 11/14(소수 자릿수 변화 -2.0%~-2.8% 포함), 17% 이상 단축은 8/14(`none` s29, s31, s37, s43; `ensemble_ucb` s13, s29, s31, s37), 비율 >= 1은 3/14(`none` s7, `none` s13, `ensemble_ucb` s7). 비율 0.97 이상(정체) 6개 중 5개가 비수렴 또는 사용 불가(`none` s7, `none` s41, `ensemble_ucb` s7, s41, s43; 예외 `none` s13).
- 학습 에피소드 길이 표 TASK-182 §9.2의 값: 같은 `metrics.csv`에 다른 창 정의(구간 사이 에피소드 증분)를 쓰면 `ensemble_ucb` s29 181.3 → 86.9 (-52.1%), `none` s29 167.4 → 90.1 (-46.2%), `ensemble_ucb` s31 155.4 → 83.9 (-46.0%), `none` s31 155.4 → 105.7 (-32.0%), `ensemble_ucb` s37 167.4 → 110.5 (-34.0%), `none` s37 155.4 → 121.6 (-21.8%). 이 정의로 재계산하면 14개 중 13개가 짧아지고 `none` s7만 길어진다(+11.8%). 그러나 줄어든 13개 중 `none` s13 -2.2%, `none` s41 -2.2%, `ensemble_ucb` s7 -3.1%, `ensemble_ucb` s43 -3.1%, `ensemble_ucb` s41 -8.0%는 AUDIT-184가 언급한 구간당 에피소드 15~54개의 양자화 잡음 범위(AUDIT-184:L76) 안이다.
- 출처: AUDIT-184:L10, L59-76; TASK-182:L229-242. 문장 "14개 producer 중 13개가 짧아졌다"(TASK-182:L232)는 위 두 번째 정의에서만 재현된다. AUDIT-184:L10 "14개 producer 중 8개에서 학습 지도 에피소드 길이가 업데이트 3~20 대비 81~100 구간에서 17~52% 줄었다."
- 상태: exploratory(학습 로그 기반 간접 복원). 원고에는 "8/14에서 17% 이상 단축, 6/14는 정체"로 쓰는 것이 감사본과 일치한다. "13/14"를 쓰려면 정의(구간 증분)와 잡음 한계를 병기해야 한다. 한계: 에피소드별 정확한 길이 분포는 저장돼 있지 않고 학습 지도 9장의 난이도가 섞여 있다(AUDIT-184:L170).

**R-60. AUDIT-184 §3.1: 현행 `best` 선정(coverage 우선, `train.py:1132-1136`)은 8/14 producer에서 "coverage >= 0.95 중 steps 최소" 선정보다 12~72 결정 느린 평가점을 골랐다(저장된 eval 행 기반 반사실).**
- 값(현행 best (upd, 3에피소드 평균 steps) → steps 정렬 선택, 차이): `ensemble_ucb` s31 (60, 162.3) → (80, 90.3) +72.0; `ensemble_ucb` s7 (70, 196.7) → (90, 129.0) +67.7; `none` s37 (60, 170.7) → (100, 121.0) +49.7; `none` s29 (50, 104.0) → (90, 82.7) +21.3; `none` s43 (50, 171.0) → (90, 151.0) +20.0; `none` s13 (70, 117.3) → (100, 97.7) +19.7; `ensemble_ucb` s29 (90, 104.3) → (60, 86.3) +18.0; `none` s31 (100, 81.0) → (70, 69.3) +11.7. 동일 3개(`none` s7, `ensemble_ucb` s13, s37), 해당 평가점 없음 3개(`none` s41, `ensemble_ucb` s41, s43).
- 재계산 확인(이 장부, eval 행): 위 차이 전부 일치. 한 곳만 다름: `ensemble_ucb` s31의 steps 정렬 선택이 감사본 표에는 upd 80으로 적혔으나 사전등록 C.3의 동률 규칙(steps 동률이면 reward 큰 쪽)을 적용하면 upd 100(steps 90.3 동일, 차이 +72.0은 불변). `none` 5개 시드(13, 29, 31, 37, 43)의 사전 예측 표는 PRE:L647-653과 일치(`none` s13 (70, 117.3) → (100, 97.7), s29 (50, 104.0) → (90, 82.7), s31 (100, 81.0) → (70, 69.3), s37 (60, 170.7) → (100, 121.0), s43 (50, 171.0) → (90, 151.0)).
- 출처: AUDIT-184:L86-103; PRE:L645-653.
- 상태: exploratory / 반사실. 해당 체크포인트는 저장되지 않아 반사실이며 평가점당 3에피소드라 잡음과 선택 과적합이 있다(AUDIT-184:L103).

**R-61. AUDIT-184 반대 가설 판정과 권고.**
- 값: H-A(학습 불필요) 부분 지지/부분 반박; H-B(포화는 착시) **지지**; H-C(진짜 병목은 보상 계수) 강한 버전 반박, 약한 버전(속도 항 신호가 상수 항 대비 작음, 속도 반응 폭 약 +40 대 총보상 약 +200) 판단 불가; H-D(시드 간 최적화 불안정) 방향 지지, 원인 특정 불가; H-E(표본 부족) 지지. 권고 순위 E(계측·선정 정렬) > C > D > A > B. 14 producer와의 비교 단절은 "지금은 감수할 가치가 없다". KL: `target_kl` 0.035 대비 0.24~1.16%는 정확하나 `target_kl`은 조기 중단 문턱이며 속도 학습 producer(1e-3 수준, 예: `ensemble_ucb` s29 upd 31~60 0.00133)와 정체 producer(1e-5 수준, 예: `none` s7 upd 61~100 0.000045)를 10~30배로 구별.
- 출처: AUDIT-184:L105-113, L129-134, L153.
- 상태: 감사 판정(독립 감사, 학습·평가 미실행; AUDIT-184:L168). "H-E: 결과 2의 6/7 대 5/7은 같은 성공 확률 아래서도 흔한 이항 차이로 기구 효과의 증거가 못 된다"(L113).

### AUDIT-185 / AUDIT-185R / TASK-186 축 E(계측·선정 정렬)와 같은 시드 GPU 학습의 재현성

**R-62. AUDIT-185: 같은 시드의 GPU 학습은 이 장비에서 비트 단위로 재현된다(4쌍 중 4쌍, 조정자 독립 3쌍).**
- 값: 과거 run과 등록 producer의 `metrics.csv` 110행 x 19열에서 다른 칸 0, `best` 가중치 텐서 단위 동일. 쌍: `20261105_020801_2626ae18e828`(s7) 대 `none_s7` `20261109_141441_c9541bd60806`; `20261104_174310_646b3aee7af9`(s7) 대 같은 `none_s7`; `20261104_174311_2eed00a96372`(s13) 대 `none_s13` `20261111_022017_dd0991c1dc22`; `20261104_174312_c3c1a355c34d`(s29) 대 `none_s29` `20261110_221134_f989fb452dec`. 조정자 독립 3쌍(TASK-186:L85-89): `none` s13(등록 대 WinError 5 중단본), s29(등록 대 11-04 구판), s7(등록 대 11-05 GPU 재실행) 모두 0칸 차이, best 가중치 동일. 같은 `train.py`가 아닌 서로 다른 시점의 소스 바이트(`exploration_mechanism` 필드가 생기기 전의 11-04, 11-05 구판 포함)로도 일치.
- 조건: `none` 계열 시드 7, 13, 29만 확인. `ensemble_ucb`, 시드 31~43, 장치 상태가 달라진 경우는 확인되지 않았다.
- 출처: AUDIT-185:L13, L29-38, L157. "재현이 깨질 근거는 찾지 못했다. 다만 드라이버, cuDNN, 장치 상태가 바뀌면 깨질 수 있으므로 \"항상 재현된다\"가 아니라 \"지금까지 4쌍 중 4쌍 재현\"으로 적는다."(AUDIT-185:L38); TASK-186:L83-91; PRE:L630(C.10.1). AUDIT-185R:L51은 "111행"으로 적었으나(행 수 110과 달라 헤더 행 포함으로 추정, 미확인) 같은 IDENTICAL 결과.
- 상태: 확인된 사실(결정성 관측). PRE:L346 한계 18 "전체 플랫폼 간 비트 단위 결정성은 입증되지 않았다"와 구분: 같은 장비·같은 시드의 GPU 학습 재현성은 관측되었고 플랫폼 간 일반성은 입증되지 않음. TASK-181의 시드 간 차이는 GPU 잡음이 아니라 시드 자체의 차이(TASK-186:L91). 노트: PRE:L562(C.2)가 전제한 "GPU 비결정성"은 반대로 실측되어 C.10.1에서 정정됨(refuted 목록 참조).

**R-63. AUDIT-185 판정 FAIL(원 부록 C의 시드 7, 29, 41 설계): 학습 전에 기각이 정해져 있었다.**
- 값: 등록 producer 평가 행에 두 규칙을 적용하면 `none` 시드 7은 `R_cur`와 `R_spd`가 같은 체크포인트(upd 100, 293.0 결정), 시드 41은 0.95 이상 평가점이 없어 `R_spd` 정의 불가(최고 탐색률 0.855, upd 30의 963.0 결정). 개선 가능 시드는 29 하나뿐 → 개선 시드 최대 1/3, 2/3 규칙 충족 불가. 두 규칙이 갈리는 `none` 시드 = 13, 29, 31, 37, 43. (AUDIT-185:L59-67). 10% 문턱 잡음: 관문 3 `B0` 15짝 평균 D95 표준오차 학습 시드 13 5.5(평균의 5%), 29 8.3(7%), 7 118.4(21%, 검열 5건). 검열 1건이 평균을 약 62결정 움직임.
- 출처: AUDIT-185:L7-18, L55-81; TASK-186:L93-102; PRE:L630-635(C.10.1).
- 상태: 감사 판정. 이 판정에 따라 부록 C.10이 시드를 13, 29, 31, 37, 43으로 개정(PRE:L639)하고 5개 중 4개 이상 개선(`r_s >= 0.10`)이면 선정 축 채택 후보, 3개 이하면 기각으로 고정(PRE:L659-660).

**R-64. AUDIT-185R 판정 PASS WITH CHANGES와 해석 제한.**
- 값: C.10.3 예측 표(`none` 13: 70, 117.3 → 100, 97.7; 29: 50, 104.0 → 90, 82.7; 31: 100, 81.0 → 70, 69.3; 37: 60, 170.7 → 100, 121.0; 43: 50, 171.0 → 90, 151.0)가 등록 producer 평가 행과 일치. 학습 중 평가 기준 예측 상대 감소 16.8%(s13), 20.5%(29), 14.4%(31), 29.1%(37), 11.7%(43); PRE:L729-730은 s13을 16.7%로 적어 소수 첫째 자리 반올림 차이(16.8% 대 16.7%)가 있다. 검정력: 시드별로 문턱을 넘을 확률이 0.7이면 5개 중 4개 이상일 확률 약 53%, 0.5면 약 19%; 실제 차이가 없을 때 거짓 채택 확률 약 0.7~3%(AUDIT-185R:L43-44, 시드 간 독립과 임의 확률을 둔 대략값).
- 출처: AUDIT-185R:L8-12, L16-45; PRE:L725-732(C.11.3). "따라서 이 규칙에서 **기각은 \"이득이 없다\"가 아니라 \"5개 중 4개에서 10% 이상은 아니다\"**로 읽어야 한다."(AUDIT-185R:L45)
- 상태: 감사 판정. 제외된 시드 7(비수렴), 41(목표 미달)은 불안정 producer이므로 이 실험은 수렴 producer 5개에서만 선정 규칙을 시험하며 AUDIT-184가 기대한 "불안정 시드에서 나쁜 체크포인트를 피하는 효과"는 시험되지 않는다(PRE:L721-723).

**R-65. TASK-186(축 E) 현재 상태: 구현·스모크 완료, 본 실험은 중단됨(2026-11-12 15:19 KST), 완료된 본 실험 시드 0개, 측정 0건. 결과 "없음".**
- 값: 상태 파일 `runs/active_exploration/axis_e_state.json`의 `stage="FAILED"`, 사유 `stopped_by_user`(연구 책임자 지시, 2026-11-12 15:18:30 KST, QuantumSelective(TNNLS) 20시드 학습이 약 23시까지 CPU 사용). 시드 목록 [13, 29, 31, 37, 43]. 시드 13 run `20261112_142942_1e22fca88531`: 학습 시작 14:30 KST경, 업데이트 약 20에서 종료(job_state FAILED, exit 4294967295 = 의도적 종료), 측정하지 않으며 삭제하지 않고 보존. 시드 29(`20261112_142943_8dcc8847a3bd`), 31(`..._142944_a2cd3a8d009c`), 37(`..._142944_3aeed31fa05b`), 43(`..._142945_f3fbc22d2531`)은 `prepared`(학습 전). 일시정지: `axis_e_yield.json`의 완료된 정지 누계 205초(`total_paused_seconds`), 두 번째 정지(05:48 UTC = 14:48 KST)는 종료 시점(15:18)까지 해제되지 않았다(PRE:L753-754는 "두 차례, 합계 205초 일시정지"로 적음). 결과 폴더는 스모크(시드 997, 2업데이트, `AXIS_E_SMOKE_20261112`)뿐이고 본 실험 `analysis.json`/`results.jsonl`은 없다. `experiment_run.json` 표식 run 6개(스모크 1 + 본 실험 준비 5). 이 장부 작성 시점(2026-11-14)에 상태 파일의 마지막 수정 시각은 2026-11-12 15:18:30 KST이며 그 이후 재개 기록은 없다.
- 값(스모크): 등록 producer 14건 `RuntimeBackend.verify` 14/14 통과, 시드 997 2업데이트 1 에피소드 50결정이라 수치는 의미 없음, `R_spd`가 정의 불가인 경로만 통과.
- 출처: TASK-186:L183-202, L49-64; PRE:L749-760(C.12). "중단 시점: 시드 13 학습 업데이트 약 20 ... **측정은 한 건도 하지 않았다.**"(PRE:L753-755)
- 상태: pending(중단, 재개는 연구 책임자 지시 시에만). 원고에 축 E의 결과(채택 후보 여부 등)를 쓰면 안 된다. 재개 시 시드 13은 새 run으로 처음부터 학습(PRE:L758).

**R-66. TASK-186: 학습 코드 변경은 모든 등록 producer의 평가 가능성을 건드린다(봉인).**
- 값: producer는 준비 시점에 소스 59개의 해시를 `external_run.json`에, `scripts/gpu_first_training.py` 해시를 `device_selection.json`에 봉인하며, `train.py` 한 글자 변경으로 등록 producer 14개가 `ValueError: train.py: source changed after preparation`으로 평가 불가가 된다. `train.py`는 원래 바이트로 복구(59개 해시 일치 확인). 축 E는 `scripts/axis_e_trainer.py`로 `train.evaluate`를 감싸는 방식으로 봉인 밖에서 구현.
- 출처: TASK-186:L7-33; AUDIT-185:L24-27(14개 producer 59개 해시 불일치 0건).
- 상태: 구조적 사실. 원고 재현성 절에서 "학습 코드를 바꾸면 기존 producer가 무효화된다"는 운영 제약으로 언급 가능.

**R-67. 사전등록 부록 B(학습 시드 확장)와 부록 A의 구조적 사실(설계·결정 이력).**
- 값: B.2 추가 시드 31, 37, 41, 43(29보다 큰 소수 4개), 총 7개 시드. B.3 부호 일관성 기준 "7개 중 6개 이상", 무익 판정(확장판) `R_val` > 0.60 또는 부호 일관성 6/7 미만. B.5 producer 사용 가능성 기준. A.1 `transport_json.seed`가 학습 시드를 따라가므로 학습 시드 사이에서 전송 난수 스트림이 다르다(독립 반복의 일부). A.2 `R1`은 학습 시드마다 그 시드의 `B0` producer 환경을 써서 3회 패스.
- 출처: PRE:L462-498, L500-528, L359-388.
- 상태: 사전등록 설계(B는 TASK-180 결과 이후에 추가된 부록). B.4의 2~4단계(7시드 짝 동일성 재측정, 관문 3 7시드 재실행, 동결 기록, 보류 분할 개봉)는 실행된 결과가 없다(R-70).

### 현재 상태 항목(공식 벤치마크 요약, 1차 가설 판정, 보류 분할 개봉 여부, 미실행 단계)

**R-68. 2026-11-09 공식 벤치마크(학습 시드 7, `best`, validation 3지도, 선택 시드 20000~20002, `max_steps=1200`) 조건별 요약(사전등록 1.1절 표, 원시값으로 재계산 확인).**
- 값(탐색률 / 결정 수 평균 / 보상 평균 / 거부된 이동 평균 / 성공):
  - `none` 0.8909 / 562.3 / -340.88 / 11816.3 / 2/3 (결정 [1200, 267, 220]) — 폴더 `20261109T132946_841fbeabcd9548e2bbc84d1a0d375b5a`, producer `20261109_141441_c9541bd60806`
  - `mean_only` 0.9513 / 201.7 / 91.38 / 3890.3 / 3/3 (결정 [126, 252, 227]) — `20261109T133412_90b1ce44382147eaa4d65f3d09c2ac7b`
  - `random_tilt` 0.8017 / 1200.0 / -1046.35 / 29254.3 / 0/3 — `20261109T133611_0c81c120019d4e1eac5b7df277bf1fbd`
  - `ensemble_ucb` 0.9520 / 220.0 / 99.38 / 3429.3 / 3/3 (결정 [203, 237, 220]) — `20261109T134827_2427ac0184a54cb9b6d34e5a34db979d`, producer `20261109_174744_ca8dc52badef`
  - `local_frontier`(비학습) 0.9534 / 51.0 / 246.29 / 86.0 / 3/3 (결정 [56, 47, 50]) — `20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb`
  - `ensemble_ucb` + 규칙 A와 B(TASK-174 오버레이) 0.9516 / 134.7 / 233.4 / 0.0 / 3/3
- 관찰: 11-09 `none`의 값은 11-05 구세대 producer `20261105_020801_2626ae18e828`의 `trained_greedy`(TASK-162, R-02) 값과 완전히 같다(562.333 / 0.8909 / -340.88 / 11816.3). 구세대 producer와 `none` 새 producer가 같은 시드에서 비트 일치로 재현되는 결과(R-62)와 일치한다. `local_frontier` 벤치마크의 환경 설정 출처는 구세대 producer `20261105_020801_2626ae18e828`.
- 출처: PRE:L26-35; 재계산(raw results.jsonl, 이 장부); TASK-174:L106-122.
- 상태: exploratory / single-seed(학습 시드 7). 사전등록 PRE:L3 "아래의 모든 수치는 학습과 모델 선택에 이미 사용된 validation 지도에서 나온 탐색적 관측이다."

**R-69. 사전등록 1차 가설 H1의 현재 판정: 확증 판정 없음(pending). 확증 패스가 실행되지 않았다.**
- 값: (a) 3시드 범위 관문 3(validation 사전 보정)의 판정은 **무익(FUTILE)**(`R_val`=0.4202은 0.60 문턱 통과, 학습 시드 부호 일관성 2/3로 3/3 미충족; R-48). (b) 부록 B로 학습 시드를 7개로 확장하고 확장판 기준(부호 일관성 6/7 이상, `R_val` <= 0.60)을 결과 전에 고정했으나, 7시드 축 짝 동일성 재측정, 관문 3 7시드 재실행, 동결 기록 `protocol.json`, 보류 분할 개봉은 모두 실행된 결과가 없다(R-70). (c) 원 사전등록의 확증 성립 조건(PRE:L353): "관문 1부터 3까지 통과하고 동결 기록을 남긴 뒤 보류 분할을 한 번 열어 1차 분석을 한 번 실행했을 때에만 확증 판정이 성립한다." 현재 관문 3은 3시드에서 실패, 7시드에서는 미실행이다.
- 출처: TASK-180:L3, L116-121, L143-144; PRE:L462-498, L353; 이 장부의 결과 폴더 검색(`PRE175_confirmatory_*` 없음, `protocol.json` 없음).
- 상태: pending(확증 불가 상태). 원고가 "사전등록 가설을 확증했다/반증했다"고 쓰면 안 된다. 쓸 수 있는 것은 validation에서의 탐색적 수치와 "무익 판정으로 보류 분할을 열지 않았다"는 사실이다.

**R-70. 부록 B.4의 실행되지 않은 단계(원문 기준 순서).**
- 값: B.4-1 추가 8건 학습 `COMPLETE_CONFIRMED`는 충족(producer 14개 모두 `finished=true`, `producer_admissibility.json`). B.4-2 7시드 축 짝 동일성 재측정 — 결과 파일 없음(`TASK180_pair_identity_20261111/probes.json`은 학습 시드 7, 13, 29의 63건뿐). B.4-3 관문 3 7시드 재실행 — 결과 없음(`TASK180_gate3_precalibration_20261111`은 `trainseed_7`, `trainseed_13`, `trainseed_29`뿐). B.4-4 동결 기록과 보류 분할 개봉 — 없음. 시드 31, 37, 41, 43의 `B0`/`P`/`R1` D95 평가 결과는 어떤 폴더에도 없다.
- 출처: PRE:L493-498; 결과 폴더 목록(`results/active_exploration/posttraining/`: `20261104T160851_...`, `20261105T130047_...`, `20261105T130651_...`, `20261107T06...`, `20261109T13...`, `AXIS_E_SMOKE_20261112`, `TASK164/165/166/168/174/178/180_*`; 이 장부에서 직접 나열).
- 상태: pending / 미실행. 사용 가능성 층 민감도 분석(7시드 전부 대 사용 가능 producer만)은 평가 결과가 없어 존재하지 않는다(B.5.3 의무는 평가 결과가 나올 때 이행해야 함).

**R-71. 보류(held-out) 분할 개봉 여부: 열린 적이 없다(2026-11-14 확인).**
- 값: `test_id`/`test_family`/`test_industrial_sim`의 어느 에피소드도 실행되지 않았다. 근거: (i) TASK-178 수용 시험 `test2_select_test_id/identity.json`이 `status="COMPLETE_SELECT_ONLY"`, `note`="records resolved and checked; no episode was run and no map was opened for evaluation", `heldout_unlock`=null; (ii) `acceptance.json` scope "the held-out split is not opened"; (iii) `results`와 `runs` 아래 모든 `map_episodes.jsonl`/`results.jsonl`에 `b31000`, `b41000`, `arena_nus` 지도 ID가 없음(이 장부의 grep, 일치 파일 0개; 위 acceptance 파일 2개에서만 문자열 존재); (iv) `PRE175_confirmatory_*` 증거 폴더와 동결 `protocol.json`이 없음. TASK-180:L144 "보류 분할은 이번 작업에서도 한 번도 열리지 않았다."
- 출처: `results/active_exploration/posttraining/TASK178_acceptance_20261110T145500/{acceptance.json, test2_select_test_id/identity.json}`; PRE:L3, L359-360, L470; TASK-180:L129, L144; TASK-181:L5(보류 분할 비참조).
- 상태: 확인된 사실. 단, 축 E 진단 실험(PRE 부록 C)도 보류 분할을 열지 않도록 규정됨(PRE:L599).

**R-72. 부록 C(축 E) 설계 값과 현재 판정 기준(원 C.6, 개정 C.10.4).**
- 값: 가설 C.1: 현행 `best` 선정 규칙(`train.py` 1132-1136, 검증 탐색률 우선, 동률이면 보상)은 `D95`와 정렬되어 있지 않아 더 느린 체크포인트를 고르고, 속도 정렬 규칙(`R_spd` = coverage >= 0.95인 평가점 중 `steps` 최소, 동률이면 reward 큰 쪽, 그다음 이른 업데이트)으로 고른 체크포인트는 validation `D95`가 더 작다. 시드별 상대 감소 `r_s = (D95bar(R_cur) − D95bar(R_spd)) / D95bar(R_cur)`, `r_s >= 0.10`이면 개선. 원 판정: 3개 중 2개 이상이면 채택 후보. 개정(C.10.4): `none` 시드 13, 29, 31, 37, 43(5개), **5개 중 4개 이상 개선이면 채택 후보, 3개 이하면 기각**. 측정: `B0`(`none` 체크포인트 greedy, 규칙 off, `legacy_motion`)로 validation 선택 시드 20000~20014 15짝. 보고용: 시드별 부호 수, 짝 부트스트랩 95% 구간(10,000회, 난수 시드 20261112), 검열 민감도 (ii), (iii). 결론의 유효 범위는 "validation 지도 세 장에서의 선정 이득"이며 보류 지도로 일반화된다는 근거는 이 실험에 없다(PRE:L684-690). 이미 본 값: 시드 13, 29의 `R_cur` 쪽 D95(118.1, 116.5)(관문 3의 `B0` 평균, 원시값 재계산 118.067, 116.533과 일치).
- 출처: PRE:L540-612, L622-702, L705-747.
- 상태: pending(R-65: 본 실험 측정 0건). 이 실험이 기각되든 채택되든 관문 3이나 1차 비교의 `best` 정의를 바꾸지 않는다(PRE:L600-601).

**R-73. TASK-180 관문 3(R-49의 보충): 짝별(선택 시드별) 학습 시드 평균 D̄95 및 지도별 평균(원시값; `analysis.json`의 `dbar_B0`, `dbar_P`와 raw 재계산).**
- 값(선택 시드: `B0` / `P` / `R1`; 학습 시드 7, 13, 29의 평균; 선택 시드 mod 3 순서로 20000 = logistics, 20001 = office, 20002 = factory):
  - 20000: 473.0000 / 147.3333 / 56
  - 20001: 174.6667 / 115.3333 / 47
  - 20002: 148.6667 / 118.3333 / 50
  - 20003: 489.0000 / 95.3333 / 53
  - 20004: 464.6667 / 114.6667 / 66
  - 20005: 184.0000 / 112.6667 / 65
  - 20006: 200.3333 / 91.0000 / 57
  - 20007: 125.6667 / 87.3333 / 44
  - 20008: 490.0000 / 121.3333 / 59
  - 20009: 137.0000 / 101.0000 / 61
  - 20010: 165.6667 / 109.0000 / 57
  - 20011: 181.6667 / 122.6667 / 98
  - 20012: 503.3333 / 138.6667 / 73
  - 20013: 138.3333 / 109.6667 / 48
  - 20014: 180.3333 / 120.0000 / 49
- 값(지도별 평균 D95, 15 에피소드 = 5짝 x 학습 시드 3): `B0` logistics 360.53, office 213.80, factory 236.93; `P` logistics 114.67, office 107.20, factory 119.00; `R1` logistics 60.0, office 52.4, factory 64.2. `R1`은 학습 시드 3개 패스 모두 에피소드별 결과가 같다(결정론적; 15개 값이 시드 7, 13, 29에서 일치).
- 출처: `results/active_exploration/posttraining/TASK180_gate3_precalibration_20261111/analysis.json`(`dbar_B0`, `dbar_P`); `trainseed_*/R1/results.jsonl` 재계산(R1은 analysis.json에 짝별 값이 없음).
- 상태: exploratory / validation. 짝은 같은 지도의 스폰 시드만 다른 5개 관측이므로 지도 3개를 독립 표본 15개로 세지 않는다.

### TASK-188 통신 열화(탐색적, validation 15짝, 학습 시드 7·13·29) — 2026-11-17 추가

공통 조건: `scripts/comm_stress_eval.py`가 평가기 `run_condition`을 그대로 부르고 그 프로세스 안에서만 `TransportConfig`의 `rate_bps` 또는 `loss_probability`를 바꾼다. 수준 = 명목(1e6 bits/tick, 손실 0), `rate1e5`, `rate1e4`, `loss30`(명목 rate, 손실 0.3). 나머지 설정 동일. D95는 학습 시드 평균 후 15짝 평균. 구간은 지도별 층화 짝 부트스트랩 10000회(통계량별 생성기 `default_rng([188, crc32(이름)])`), 학습 시드 3개에 조건부. 집계 `results/active_exploration/posttraining/TASK188_comm_stress_20261117/analysis.json`. 명목 P·B0·R1은 관문 3 행 재사용. 상태: exploratory(validation은 체크포인트 선택에 쓰였음).

**R-74. 하네스 동등성과 설정 적용 확인.**
- 값: 명목 수준에서 하네스를 다시 돌린 결과가 관문 3 행과 같다. R1 학습 시드 7, 선택 시드 20000~20002 3/3(D95, coverage, reward, 충돌, 전송 통계), P 학습 시드 29 같은 3짝 3/3(규칙 통계 포함). 결과 행의 전송 통계로 수준 적용을 독립 확인: 손실 드롭은 `loss30`의 모든 에피소드에만, 평균 큐 대기는 명목 최대 0.44 tick, `rate1e5` 최소 2.93 tick.
- 출처: TASK-188 3절, 10절. `TASK188_comm_stress_check_20261117/nominal/trainseed_{7/R1,29/P}`.

**R-75. 링크 속도 감소의 전송 기제(R1 기준).**
- 값(R1, 수준별 평균): 전달 비율 0.8767 / 0.7348 / 0.2350 / 0.3602(명목 / rate1e5 / rate1e4 / loss30). 에피소드당 재전송 146.8 / 16,829.5 / 53,829.7 / 40,929.3. 평균 큐 대기 0.15 / 14.12 / 214.54 / 0.06 tick(ACK 시간 10 tick). R1 D95 58.8667 / 56.6 / 95.3333 / 78.3333, 명목 대비 증가 -3.9% / +61.9% / +33.1%. rate1e5에서 다른 조건의 명목 대비 증가: P +5.3% (0.0534), A4 +1.3% (0.0127, A4 rate1e5 D95 124.1111), R1AB +2.2% (0.0220).
- 해석 근거: 큐 대기가 ACK 시간을 넘으면 아직 큐에 있는 조각을 재전송한다. 재전송 소진이나 수신자 도달 불가로 버려진 묶음은 다시 보내지 않는다(`sim2d/component_maps.py` `_transport_share` 설명문). 따라서 열화는 지연이 아니라 영구 손실이다.

**R-76. 1/100 속도에서 P는 R1보다 더 느려진다.**
- 값: P D95 113.6222 → 119.6889(rate1e5) → 223.5778(rate1e4), 검열 0. 명목 대비 증가 P 0.9677, R1 0.6195, 차이 0.3483 [0.0448, 0.6526]. rate1e5에서 차이 0.0919 [-0.0223, 0.2105](구분 안 됨). D95 비 P/R1: 1.9302(명목), 2.1146(rate1e5), 2.3452(rate1e4).
- 상태: exploratory. 학습 정책이 링크 열화에서 휴리스틱보다 유리하다는 가설(TASK-188 2절 H-a)은 이 측정에서 지지되지 않았다.

**R-77. 손실 0.3에서 P(탐욕 해독)는 정체하고, 샘플링 해독(A4)은 전부 완료한다.**
- 값: P loss30 D95 772.3111, 검열 25/45(학습 시드 7: 15/15, 13: 10/15, 29: 0/15), 검열 에피소드의 최종 coverage 0.6544~0.9427. A4 loss30 D95 266.1778, 검열 0/45. A4 - P = -506.1333 [-549.0450, -455.2667]. 검열을 지평 2배(2400)로 대입하면 -1172.8 [-1294.935, -1036.487]. 완전관측 짝은 0개(시드 7의 P가 모든 짝에서 검열). 명목에서 A4 122.5556 대 P 113.6222, A4 - P = +8.9333 [1.0, 15.2]. R1 loss30 78.3333(검열 0), A4 - R1 = +187.8444 [170.7556, 203.7778].
- 판정: TASK-188 8절의 사전 고정 기준(검열 수 A4 < P, A4 - P 구간 상한 < 0)을 충족한다.
- 한계: 손실 난수는 학습 시드로 매 에피소드 다시 시작하므로 학습 시드 간 차이는 손실 순서와 분리되지 않는다. P와 A4는 같은 체크포인트·같은 손실 시드라 해독의 차이만 다르다. A4의 샘플링 난수는 선택 시드다(학습 시드 3개가 같은 난수열).

**R-78. 규칙 A·B를 휴리스틱에 붙이면(R1AB) 열화 수준에서 결정 수가 준다.**
- 값(R1AB - R1, 평균 차이 [95% 구간], 비): 명목 -4.2667 [-10.7333, 1.4], 0.9275 / rate1e5 -0.8 [-3.6667, 2.1333], 0.9859 / rate1e4 -17.9333 [-27.8, -7.6], 0.8119(18.8% 감소) / loss30 -7.5556 [-15.0444, -0.3556], 0.9035(9.6% 감소). R1AB D95 54.6 / 55.8 / 77.4 / 70.7778, 검열 0.
- 한계: 규칙이 쓰는 목표·경로는 모형에서 패킷 비용 없이 공유된다. 손실이 없으면 R1과 R1AB는 결정적이라 학습 시드 3개가 같은 에피소드다(서로 다른 에피소드 15개). R1AB는 사전등록 밖의 탐색적 대조군이다.

**R-79. 샘플링 해독(A4)의 열화: 1/100 속도에서는 휴리스틱과 같은 비율, 손실에서는 더 크다.**
- 값: A4 D95 122.5556(명목) / 203.0667(rate1e4, 검열 0) / 266.1778(loss30, 검열 0). rate1e5 A4 D95 124.1111(검열 0). rate1e4: A4 - P = -20.5111 [-38.5561, -3.3333], 증가 A4 0.6569 대 R1 0.6195, 차이 0.0375 [-0.2927, 0.3564]. loss30: 증가 A4 1.1719 대 R1 0.3307, 차이 0.8412 [0.6165, 1.0530]. D95 비 A4/R1: 2.0819(명목), 2.1301(rate1e4), 3.3980(loss30).
- 상태: exploratory. "학습 정책이 휴리스틱보다 더 느려진다"는 탐욕 해독(P)에서는 두 수준 모두, 샘플링(A4)에서는 손실 수준에서만 성립한다.

**R-80. 1/100 속도에서도 P는 학습 기준선 B0보다 적은 결정으로 목표에 간다.**
- 값: B0 rate1e4 D95 583.9556, 검열 7/45(명목 270.4222, 검열 5/45). P - B0 = -360.3778 [-395.0889, -326.7333], 비 0.3829(명목 0.4202, -156.8 [-223.6933, -93.7328]). 검열을 지평 2배로 대입하면 -547.0444 [-659.515, -438.6433]. 완전관측 짝 8개의 평균 차이 -300.5833. 증가율 차이 P - B0 = -0.1917 [-0.8452, 0.2772](구분 안 됨).
- 상태: exploratory. B0의 Rate/10과 Loss 0.3은 측정하지 않았다(TASK-188 11절).

**R-81. 축 E(선정 규칙 정렬) 판정: SELECTION_AXIS_REJECTED, 개선 3/5(필요 4).**
- 값(시드: R_cur 평균 D95 → R_spd 평균 D95, 상대 감소 [95% 구간], 검열 R_cur/R_spd): 13: 118.0667 → 97.6667, 0.1728 [0.0863, 0.2525], 0/0 / 29: 116.5333 → 104.5333, 0.1030 [-0.0934, 0.2610], 0/0 / 31: 95.4667 → 98.6667, -0.0335 [-0.2219, 0.1347], 0/0 / 37: 271.7333 → 186.2667, 0.3145 [-0.6266, 0.6999], 1/1 / 43: 185.4 → 316.7333, -0.7084 [-1.8787, 0.0785], 0/2. 합산(75짝) 상대 감소 -0.0212 [-0.4102, 0.2719](기술용, 판정에 쓰지 않음). 구간이 0을 포함하는 개선 시드: 29, 37. 검열 민감도 불안정 시드 없음.
- 구현 검증: 5개 시드 모두 등록 producer와 비트 단위로 같고(IDENTICAL), 선택이 C.10.3 사전 예측과 같다. 시드 13·29의 R_cur 측정은 관문 3 B0 행을 짝마다 재현(REPRODUCED). 시드 43 R_spd를 드라이버와 사전 측정 보조가 따로 측정한 결과가 15/15 같다. B.5 사용 가능성 5개 모두 ADMISSIBLE.
- 출처: `results/active_exploration/posttraining/AXIS_E_20261112/analysis.json`, `runs/active_exploration/axis_e_state.json`(stage DONE). 사전등록 부록 C, C.10.4. 해석 범위: REJECTED는 "규칙이 갈리는 5개 시드 중 4개에서 10% 이상"을 못 채웠다는 뜻이며 선정 이득이 없다는 증거는 아니다(analysis.json `interpretation`).

**R-82. 관문 3 7시드 재실행(사전등록 B.4 3단계, validation): 무익(FUTILE). 보류 분할은 열지 않는다.**
- 값: R_val 0.5260(기준 0.60 이하 충족), 평균 짝 감소 164.6095, 제안이 빠른 시드 4/7(기준 6/7 미충족). 짝 평균(학습 시드 평균 후) B0 347.2476, P 182.6381, R1 58.8667, P/R1 3.1026. 시드별(B0 평균 / P 평균 / B0-P / 검열 B0·P): 7: 576.6667 / 139.2 / +437.4667 / 5·0, 13: 118.0667 / 128.8 / -10.7333 / 0·0, 29: 116.5333 / 72.8667 / +43.6667 / 0·0, 31: 95.4667 / 109.2667 / -13.8 / 0·0, 37: 271.7333 / 116.8667 / +154.8667 / 1·0, 41: 1066.8667 / 514.8 / +552.0667 / 12·4, 43: 185.4 / 196.6667 / -11.2667 / 0·0.
- B.5 민감도 층(양쪽 producer ADMISSIBLE: 7·13·29·31·37, 기술용): R_val 0.4811, 평균 감소 122.2933, 빠른 시드 3/5, P/R1 1.9264.
- 확인: 7시드 짝 동일성 147개 탐침 일치. 판정 스크립트가 3시드로 TASK-180 값을 재현. 시드 31·37·43의 B0는 축 E R_cur 측정과 같은 값(같은 가중치).
- 상태: 사전등록 판정(validation). B.3에 따라 이 가설로 보류 분할을 열지 않는다. 출처 `results/active_exploration/posttraining/TASK188_gate3_7seed_20261117/analysis.json`.
- 원고 표기: 1 - R_val = 0.4740, 즉 P가 B0보다 결정 수 합계 47.4% 적음(짝 평균 기준).
- R1(비학습)이 P보다 적은 결정으로 목표에 간 짝: 시드 7·13·31·37·41·43에서 15/15, 시드 29에서 11/15, 합계 101/105. R1 평균 D95 58.8667(결정적이라 시드 무관).
- 감소의 구성(TASK-188 16절 뒤 확인): B0가 검열된 18개 시드-짝이 합산 감소의 0.803을 차지한다. 시드 7을 빼면 R_val 0.6145(41을 빼면 0.5599). B0가 항상 목표에 간 시드 13·29·31·43의 합산 평균 B0 128.87, P 126.90, 감소 0.0153. P가 B0보다 느린 짝: 시드 13 11/15, 31 10/15, 43 8/15, 29 0/15. B.5 사용 가능성 기준: 저장된 best의 검증 탐색률 0.95 이상(사전등록 B.5.2), ensemble_ucb 팔은 결과를 본 뒤 정했으나 비교를 참조하지 않음(B.5.1).
- 관찰(해석 아님): 큰 감소는 B0가 지평에 자주 걸리는 시드(7: 5/15, 41: 12/15, 37: 1/15)에서 나오고, B0가 수렴한 시드에서는 차이가 -13.8~+43.7로 작다.

## C. 철회되거나 반박된 주장 (X 항목: 원고에 쓰면 안 됨)

각 항목은 상태 `refuted`다. "원문"은 문서에 남아 있는 문장이고 "철회 근거"는 그것을 반박한 문서와 줄이다. 원본 문서가 정오표 없이 남아 있는 곳은 따로 표시했다.

**X-01. "학습 신호가 업데이트 2에서 포화한다. 100 업데이트 중 약 98개가 정책을 거의 바꾸지 못한다"(TASK-182 1절, 2.1~2.3절).**
- 철회 근거: `train.py:1003-1009`에서 train coverage는 에피소드 종료 때만 기록되고 종료 규칙 `coverage >= 0.95`가 값을 0.95 직상으로 상한 고정한다. "업데이트 2에 포화"는 첫 에피소드가 업데이트 2 도중에 끝났다는 산술적 사실이다(업데이트 1은 `episode_count=0`이고 진행 중 값으로 대체). 학습 에피소드 길이는 14개 중 8개에서 17~52% 줄었다(R-59). TASK-182:L202-263(9절 정정), AUDIT-184:L9-13, L26-53, L157.
- 상태: refuted(TASK-182 9절에서 스스로 철회). "TASK-182:L9, L82"의 원문은 정오표가 아래에 붙어 있으나 1절 본문은 수정되지 않았다.

**X-02. "학습 목표와 평가 지표가 어긋나 있다. 학습이 최적화하는 것은 탐색률 임계값이다"(TASK-182 5절 2번, 감사 의뢰서 결과 1).**
- 철회 근거: 인과의 방향이 뒤집혀 있다. 종료 규칙은 학습 에피소드를 D95 과제와 일치시킨다. 학습이 최적화하는 것은 속도 항(`step_penalty`, `travel_cost`, 할인된 `success_bonus`)을 포함한 보상이다. 실제로 어긋난 곳은 (i) 모니터링 지표(train coverage)와 (ii) `best` 선정 기준(coverage 우선, steps 무시). TASK-182:L246-249(9.3절), AUDIT-184:L11, L159.
- 상태: refuted. 원고에서 "학습 목표와 평가 지표의 불일치"를 TMC의 시스템적 관찰이나 기여로 쓰면 안 된다.

**X-03. "포화로 탐색 기구(`ensemble_ucb`)가 작동할 여지 자체가 없었다 / 다양화된 데이터가 정책에 반영될 창구가 거의 닫혀 있었다"(TASK-182 1절, 4절).**
- 철회 근거: 전제(정책이 안 움직인다)가 깨졌다. `ensemble_ucb`에서도 s29, s31, s37이 속도를 배웠다(R-59). 기구 이득이 없었던 이유는 미규명이다. TASK-182:L246; AUDIT-184:L160.
- 상태: refuted(미규명으로 전환).

**X-04. "거의 무차별한 로짓에서 파라미터가 미세하게 움직여도 argmax가 뒤집혀, 시드별 평가 불안정이 생긴다(증폭 설명)"(TASK-182 3.1절).**
- 철회 근거: 같은 reset 상태(validation 3지도, 48개 로봇-행)에서 측정한 1·2위 로짓 격차가 수렴 시드 13에서 0.033676으로 비수렴 시드 7(0.046561)보다 작고 엔트로피는 더 높다(0.9935 대 0.9841). 수렴 시드 29는 격차가 가장 크다(0.080403). 무차별성은 세 정책의 공통 성질일 뿐 수렴/비수렴을 구분하지 못한다. TASK-182:L117-153(7절). 한계: reset 상태만 측정했다(7.3절).
- 상태: refuted(핵심 주장은 반박, 무차별성이라는 서술적 사실 자체(엔트로피 0.939~0.993, 격차 0.034~0.080)는 유지).

**X-05. "시드 확장은 차이를 만들 신호가 없는 상태에서 분산만 더 정밀하게 측정하는 결과가 될 수 있다"(TASK-182 4절).**
- 철회 근거: "신호가 없는 상태"라는 전제가 약하다. 시드 확장이 신호를 만들지 못한다는 결론은 맞을 수 있으나 이유는 신호 부재가 아니라 시드 간 최적화 이질성. AUDIT-184:L162.
- 상태: refuted(전제 부분).

**X-06. "마지막 10 업데이트 학습 지표만 보면 세 시드가 거의 같아 보여 이 불안정성이 드러나지 않는다"(TASK-181 1절, 2.3절).**
- 철회 근거: 같은 표 안에서도 보상이 186 대 241로 갈리고 같은 파일의 `episode_count`에서 복원한 학습 에피소드 길이는 170.7 대 88.3(`none` s7 대 s29)으로 선명히 갈린다. "최종 지표로는 드러나지 않는다"가 아니라 "보던 열에서는 드러나지 않았다"가 정확. AUDIT-184:L161; R-59.
- 상태: refuted(표현).

**X-07. TASK-167 1.4절: "coverage가 update 2에서 이미 0.9539로 뛴 뒤 98개 update 동안 0.94~0.96 범위, approx_kl 거의 0 → 정책이 거의 갱신되지 않았고 advantage 신호 자체가 사라졌을 가능성(Cui 2025 공분산 → 0)".**
- 철회 근거: X-01과 같은 지표 오독. train coverage는 구조적 상한 지표이고 `approx_kl`이 작다는 사실은 "정책 불변"의 근거가 아니다(속도를 배우는 producer 1e-3 수준, 정체 producer 1e-5 수준으로 10~30배 구별). AUDIT-184:L84, L157(근거는 TASK-182와 같은 서술). TASK-167:L40-52는 정오표 없이 남아 있다.
- 상태: refuted(TASK-167 본문에 정오표 없음). 그 절이 확인한 순수 수치(entropy 2.869~5.444 nats, 평균 4.421 등)는 학습 로그의 값이며 해석만 철회.

**X-08. "조율 규칙은 결정당 트래픽을 52~77% 폭증시키는 통신 역설이며 TMC 논문의 핵심 기여다"(TASK-176 3.6절 초안, 4.1절 초안, 5절 표 L230, 6절 L240, 6절 권고 L243).**
- 철회 근거: 조정자 정정(TASK-176:L110). 증가분의 80~87%는 결정 수 감소의 산술적 귀결(R-42)이고 실제 총 생성량 증가는 +4.7%~8.4%뿐이다. 비학습 `local_frontier`가 결정당 114.45 kB로 전 조건 최고이다(R-39).
- 상태: refuted. TASK-176의 5절 표(L230: "통신 역설: 확인된 사실 ... 결정당 트래픽은 52~77% 폭증")와 6절(L240, L243)은 정정 이전 초안 문구가 그대로 남아 있다. 그 문구를 인용하지 말 것.

**X-09. "factory 지도에서는 전 조건에서 no_route가 0회였다"(TASK-176:L104).**
- 철회 근거: 원시 `results.jsonl`에서 `ensemble_ucb`의 official, off, off_legacy 조건은 에피소드별 no_route [258, 0, 7](logistics, office, factory 순), 즉 factory에서 7회이다(R-39). local_frontier의 no_route는 [64, 116, 0]으로 logistics와 office에 있고 mean_only rule_b는 [646, 152, 0]이다. "logistics에서 대량" 서술도 local_frontier(office 116 > logistics 64)에는 맞지 않는다. 이 장부 재계산.
- 상태: refuted(부분).

**X-10. "규칙 B 단독은 후퇴와 비킴 때문에 통신 거리를 벗어나 라우팅을 파괴한다 / 규칙 A는 병목 동시 진입을 차단해 링크를 안정화한다"의 기제 서술(TASK-176 3.5절, 4.2절).**
- 철회 근거: 재전송 607, no_route 798, retry_exhausted 191(`mean_only` rule_b)과 0/0/0(`mean_only` rule_a, rule_ab)은 원시값으로 확인되지만(R-43), 후퇴 16회, 비킴 87회와 no_route 사이의 인과는 측정되지 않았다. 더구나 `ensemble_ucb`는 규칙 A를 켜도 재전송 572, no_route 331로 0이 되지 않았다(R-43). 한 체크포인트(`mean_only` 시드 7), 3 에피소드의 관측이다.
- 상태: exploratory 관측으로만 사용 가능. 인과 서술은 untested. 원고의 "TMC 기여의 중심은 §3.5의 비대칭 발견"(TASK-176:L145) 문구는 이 한계를 병기해야 한다.

**X-11. "생성 바이트의 약 12.4%~17.6%가 순수 네트워크 프로토콜 제어 오버헤드로 소비된다"(TASK-176:L99).**
- 철회 근거: TASK-163:L119는 `bytes_generated`(ACK와 프레임 비용 포함)와 `bytes_delivered_unique`(application envelope)의 차이를 손실 바이트나 오버헤드 비율로 해석하지 말라고 명시. PRE:L196도 같은 규정.
- 상태: refuted(해석).

**X-12. "발견할 셀이 약 92,000개 / 95% 커버리지를 달성하기 위해 동기화해야 하는 셀의 총량은 약 92,000개"(TASK-176:L93, L117).**
- 철회 근거: 16대 프로필 validation 3지도의 자유 칸은 31,184 / 33,814 / 31,744(평균 32,247)이다(S-02). 표의 B/Cell 값은 약 30.7천 셀로 나눈 값과 일치한다(5.113 MB / 166.3 B ≈ 30,747 = 0.9534 x 32,247; `ensemble_ucb` rule_ab 6.875 MB / 224.0 B ≈ 30,692 = 0.9516 x 32,247). "약 92,000"은 이 장부의 어느 데이터와도 맞지 않는다(Arena com2의 자유 칸 92,082와 혼동했을 가능성은 추측이며 확인하지 못함).
- 상태: refuted(본문 수치), B/Cell 표 값 자체는 위 산술과 일치.

**X-13. "1 decision = 4.348초, 1 tick = 0.725초, 유효 전송률 1.38 Mbps, ACK 타임아웃 7.25초"(TASK-176 2.2절)와 "이 환산을 TMC 원고에 명시하라"(TASK-176:L245).**
- 철회 근거: 가정(최고속도 직진, 결정당 6 tick)에서 나온 환산일 뿐 정의된 변환이 아니며, 로봇 속도가 이종이고 정체 시 시계가 멈춘다(TASK-176:L58 스스로 "극단적 가정"). PRE:L195, L329는 결정 수 절감을 초나 분 단위 임무 시간 절감으로 환산해 주장하지 않도록 규정. `ack_timeout=10.0`은 10 tick이다(TASK-163:L66).
- 상태: 추정(가정). 원고에 사실로 쓰면 안 된다.

**X-14. "하이브리드(H1+H2+H3)가 156 결정을 150 결정으로 줄여 격차를 6% 좁혔다"를 성과로 서술(TASK-166 RNG 165 단일 비교).**
- 철회 근거: 난수 시드 165/166/167 평균은 T=1 145.000에서 하이브리드 149.333 결정으로 늘어 격차가 4.869% 커졌다(R-19). TASK-166:L179가 스스로 정정했다. H1 낮음 branch 활성 0건(R-21).
- 상태: refuted(단일 시드 선택의 위험). 한 RNG의 156과 새 세 반복 평균을 섞어 개선율을 계산하지 말 것.

**X-15. TASK-165 샘플링이 "기준선 초과"를 뜻한다는 해석.**
- 철회 근거: TASK-165:L186 "sampling으로 학습 정책의 고착은 해소했지만 해당 기준선보다 효율이 높다는 결과는 아니다."; TASK-182:L88("파국적 실패 복구였지 기준선 초과는 아니다"). logistics T=1 평균 145.000 결정 대 local_frontier 56 결정(R-15, R-25).
- 상태: refuted(해석).

**X-16. "충돌이 0이 됐다"를 규칙의 성과로 서술(TASK-174 헤드라인의 인용).**
- 철회 근거: 규칙 B는 이동 전에 칸을 예약하므로 거부된 이동이 정의상 0에 가깝다(TASK-174:L211, L217). PRE:L249 "'충돌이 0이 됐다'는 문장을 성과로 쓰지 않는다." 또한 보상 개선 상당 부분은 충돌 벌점 소멸분(PRE:L336).
- 상태: refuted(해석).

**X-17. TASK-163이 인용한 재전송 227회와 87회, no_route 64회와 116회를 실패한 학습 정책의 값으로 옮겨 쓰기.**
- 철회 근거: 이 값은 성공한 local_frontier benchmark의 값이다(TASK-164:L135). 실패한 학습 정책(logistics 20000)은 retry 106회, overflow 71회가 decision 81에 모두 기록되고 no_route는 0이다(R-13).
- 상태: refuted(귀속 오류 방지).

**X-18. TASK-180 2.3절의 "관문 3 부호 뒤집힘은 `B0`의 학습 시드 간 이질성(시드 13의 기준선이 강했기 때문)" 서술.**
- 철회 근거: TASK-181:L132-139가 더 정확한 설명으로 대체: 시드 13에서 `B0`(`none`)는 수렴(cov_std 0.0006), `P`(`ensemble_ucb`)는 비수렴(0.1273, dips 3). 부호 뒤집힘은 제안 구성이 그 시드에서 수렴에 실패했기 때문이며 시드 7에서는 기준선 쪽에 떨어졌다.
- 상태: superseded. 단, TASK-181의 이 해석도 지표 대응이며 인과 시험이 아니다.

**X-19. TASK-182 9.2절의 "14개 producer 중 13개가 짧아졌다"를 단축 효과의 근거로 쓰기.**
- 철회 근거(경고): 같은 `metrics.csv`를 AUDIT-184 방식(구간 업데이트 수 x 128 / 구간 종료 에피소드 수)으로 재계산하면 8/14에서 17% 이상 단축, 11/14 비율 < 1, 3/14는 같거나 늘었다(R-59). 13/14는 구간 증분 정의에서만 나오며 그중 -2.2%, -3.1%, -8.0%는 양자화 잡음 범위다.
- 상태: 정의 의존. 원고에는 8/14(17~52%)를 쓰고 정의를 병기.

**X-20. TASK-181 L64의 "시드 13의 `best` 보상 +218.49".**
- 철회 근거: 시드 13 `none`의 최종 `best` 보상은 +213.04(`producer_admissibility.json`, TASK-181:L123). +218.49는 갱신 순서 112.69 → 218.49 → 213.04의 중간 값(TASK-181:L62).
- 상태: refuted(최종값 아님).

**X-21. TASK-169 본문의 "독립 Adam", "마지막 update는 actor-only", "calibrated UCB" 표현.**
- 철회 근거: TASK-169 11절 정오표(TASK-170 11절 반영, 2026-11-09). 하나의 공유 Adam, tail은 요청 길이일 뿐 보장 길이가 아님, UCB는 calibration 검증 전.
- 상태: refuted(표현). 정오표는 본문 아래에 있으나 본문 3.3절, 3.2절은 수정되지 않았다.

**X-22. 사전등록 부록 C.2의 "같은 시드의 등록 producer와 학습 궤적이 같다고 가정하지 않는다(GPU 비결정성)".**
- 철회 근거: C.10.1이 정정. 같은 시드의 GPU 학습은 이 장비에서 비트 단위로 재현된다(R-62).
- 상태: refuted(정정됨, PRE:L628-635).

**X-23. 사전등록 4.4절 "검열 대입 (i)은 ... 제안 구성에 불리한 방향으로 보수적이다"를 일반 규칙처럼 서술.**
- 철회 근거(경고): 기준선 `B0`가 검열되는 경우(`none` 학습 시드 7의 5/15짝)에는 방향이 반대로 작용한다(TASK-180:L134, R-53).
- 상태: 조건부 서술(문구 수정 필요).

## D. 찾지 못함 또는 존재하지 않는 항목 (N 항목)

원고에 이 항목의 값을 쓰려면 먼저 새로 측정하거나 원문을 확인해야 한다. 수치를 추정하지 않았다.

- **N-01. 7시드 확장 표본의 관문 3 결과(`R_val`, 시드별 부호, 검열 수):** 없음(미실행; R-70). 시드 31, 37, 41, 43의 D95 평가는 어느 조건에도 없다.
- **N-02. 보류 분할(`test_id`, `test_family`, Arena)의 어떤 수치:** 없음(R-71).
- **N-03. 동결 기록 `protocol.json`(PRE 8.4절)과 `PRE175_confirmatory_*` 증거 폴더:** 없음.
- **N-04. `R = Σ D95(P) / Σ D95(B0)`의 부트스트랩 신뢰구간(어떤 데이터에 대해서도):** 계산되지 않음(TASK-180:L133). 관문 3의 `R_val`=0.4202는 점추정이다.
- **N-05. 사용 가능성 층 민감도(7시드 전부 대 사용 가능 producer만) 결과, `A1`~`A4` 조건의 어떤 결과(validation 포함):** 없음(TASK-180:L57; R-56).
- **N-06. 보상 항별 분해:** 저장되어 있지 않음(TASK-162:L139, PRE:L336, AUDIT-184:L171). "속도 신호가 상수 항 대비 작다(약 +40 대 약 +200)"는 구간 평균 차이에서 읽은 근사다.
- **N-07. 결정당 충돌의 subtype(벽/로봇/동적 장애물)과 로봇별 거부 원인:** trace에 없음(TASK-164:L103).
- **N-08. 시드 7 `none`이 자주 검열되는 근본 원인(초기화, 롤아웃 극단값, lr/클리핑 상호작용 등), 비수렴의 근본 기제, 시드 간 불안정의 원인(초기화, lr 감쇠, advantage 정규화 중 무엇인지):** 규명되지 않음(TASK-181:L100, TASK-180:L138, AUDIT-184:L112, L172).
- **N-09. `last` 체크포인트의 평가 성능:** 측정 없음(TASK-181:L87, L99; 사전등록은 `last`를 2차 강건성으로만 허용, PRE:L98, L298).
- **N-10. TASK-171A(KL guard와 Q 비용), TASK-171B(정오표와 대조군), TASK-172(재감사), TASK-177(관련 연구 positioning), TASK-178(보류 평가기 구현), TASK-179(venue 인용)의 원문:** 요청 범위 밖이라 이 장부에서 직접 읽지 않았다. 해당 내용은 PRE 또는 TASK-169, 170, 180 속 인용 범위로만 서술했다(미확인).
- **N-11. `agent_norm`(관측 채널 4)이 무엇의 정규화인지:** 코드 검색에서 정의를 찾지 못함(S-08).
- **N-12. TASK-176의 `QWaitTk` 열 재계산, 에피소드 중반 이후 로짓 격차(TASK-182 7.3절의 한계), 결정당 정확한 에피소드 길이 분포:** 재계산하지 않았거나 저장되어 있지 않음.
- **N-13. 실제 RF 대역폭 제한, CSMA/CA MAC, 대규모 군집(32대 이상)에서의 통신 비용, 고장과 중계 실험:** 측정 없음(TASK-176:L164-168, L214-217; PRE:L331-333).
- **N-14. 학습된 정책이 `R1`을 결정 수에서 이기는 측정:** 없음(R-50, R-35 참조). 이 장부가 확인한 모든 비교에서 `P`(또는 `ensemble_ucb` + 규칙 A와 B)의 평균 D95가 `R1`보다 크다.
- **N-15. `ensemble_ucb`의 학습 안정성, GPU peak 메모리·wall time 실측:** 측정 없음(TASK-169:L181-183, TASK-170:L144-146, TASK-173:L104).
- **N-16. 축 E(부록 C)의 본 실험 결과(`R_cur`/`R_spd`의 D95, `r_s`, 판정):** 없음(R-65).

## E. 원고에 쓰기 전 반드시 알아야 할 것

1. **보류(held-out) 분할 개봉 여부: 열린 적이 없다(2026-11-14 확인, R-71).** `test_id`, `test_family`, Arena 에피소드는 0건이고(`TASK178_acceptance`는 `COMPLETE_SELECT_ONLY`, `results`와 `runs`에 `b31000`/`b41000`/`arena_nus` 결과 없음, `protocol.json`과 `PRE175_confirmatory_*` 폴더 없음), 이 장부의 모든 수치는 `best` 선택에 이미 쓰인 validation 3지도(건물 21000)의 탐색적 값이다.
2. **1차 가설 H1의 현재 판정: 확증 판정 없음(pending, R-69).** 3시드 관문 3은 `R_val`=0.4202(0.60 이하)이지만 학습 시드 부호 일관성 2/3(시드 7 +437.47, 13 -10.73, 29 +43.67)이라 사전등록 6.5절의 **무익(FUTILE)**이며 확증 패스는 실행되지 않았다. 7시드 확장(부록 B, 기준 6/7)의 관문 3은 미실행이고, 풀링 점추정은 시드 7 `none`의 검열 5/15짝에 지배되며(R-49) 시드 13의 뒤집힘은 `ensemble_ucb`가 그 시드에서 비수렴했기 때문이다(R-55).
3. **학습 정책이 비학습 기준선(`R1`)을 이기는 조건은 어떤 측정에도 없다(R-50, R-35, N-14).** validation 15짝에서 평균 D95는 `R1` 58.8667, `P`(`ensemble_ucb` + 규칙 A와 B) 113.6222(비 1.930, 학습 시드별 2.365 / 2.188 / 1.238), `B0` 270.4222(비 4.594)이며 TASK-174 3지도에서도 134.7 대 51.0(2.64배)이다. `P`가 `R1`보다 빠른 짝은 시드 29의 3개뿐이다. 이기는 대상은 같은 학습 구성의 `B0`(`R_val`=0.4202)와 학습 정책 자신의 고착이며 시드 13에서는 이것도 반대였다. 원고에는 비교 대상을 `B0`로 명시하고 `R1`과의 격차를 함께 보고해야 한다(PRE:L62).
4. **서술 금지 항목:** 시간 환산(`ack_timeout=10.0`은 10 tick, 1 decision = 4.35초는 가정, X-13), "충돌 0" 성과(X-16), "통신 역설"(X-08), "업데이트 2 포화"와 "학습 목표와 평가 지표 불일치"(X-01, X-02)는 쓰면 안 된다. producer 14개 중 사용 가능 `none` 6/7, `ensemble_ucb` 5/7(R-56)이고, 학습 시드 간 최적화 불안정이 지배적 문제이나 원인은 미규명이다(N-08).
5. **축 E(선정 정렬)는 중단 상태이고 측정 결과가 없다(R-65).** "채택 후보"도 "기각"도 쓰지 않는다.

