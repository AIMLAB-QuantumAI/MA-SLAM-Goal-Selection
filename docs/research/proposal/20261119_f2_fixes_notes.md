# F2: 독립 감사 X4a 결함 수정 노트

작성일: 2026-11-19. 대상 감사: `docs/research/audit/20261119_X4a_learner_modules_config.md`(결함 X4a-01~07, 감사 A9 후속).
범위: 설정층 `sim2d_gen2/experiment/`, 학습기 `sim2d_gen2/learn/`, 모듈 `sim2d_gen2/learn/modules/`, 새 시험
`tests/gen2/test_f2_*.py`. 봉인 소스와 노트북 01~13, X4b가 읽고 있는 파일(`scripts/gen2/eval_suite.py`, `sim2d_gen2/metrics.py`,
`sim2d_gen2/env.py`, `sim2d_gen2/nbtools/`, 노트북 10~13)은 고치지 않았다. 학습·GPU·장시간 실행은 하지 않았고 CPU 스모크
(2~3 업데이트)만 했다. 결과 해석 금지.

## 1. 항목별 판정

| 번호 | 감사 항목 | 판정 | 회귀 시험(수정 전 실패 근거는 감사 재현 출력) |
|---|---|---|---|
| 1 | X4a-01 BC 예산(치명) | 해결 | `test_f2_budget.py`: `test_audit_repro_bc_cost_counted_in_total_budget`, `..._e1_is_a_separate_budget_kind`, `test_bc_that_eats_the_budget_is_an_error`, `test_ppo_only_...`, `test_run_stages_checks_budget_before_e1` |
| 2 | X4a-02 롤아웃 올림(중대) | 해결 | `test_audit_repro_rollout_rounding_is_an_f2_error`, `test_learner_uses_the_shared_budget_function`, `test_learner_dicts_with_learn_overrides_are_checked` |
| 3 | X4a-03 평가 factory 검증(중대) | 해결 | `test_f2_eval_factory.py` 전부 |
| 4 | X4a-04 정체성 manifest(중대) | 해결(지도 픽셀 재해시는 하지 않음, 3.3절) | `test_f2_manifest.py`, `test_f2_resume.py::test_resume_rejects_changed_condition_unless_allowed` |
| 5 | X4a-05 M7 일반화 분류(중대) | 해결(spec 전체나 분포를 넘기는 호출에서). nbtools 호출부는 X4b 뒤 요청 | `test_f2_modules.py`의 X4a-05 절 |
| 6 | X4a-06 M1 + M2c(중대) | 해결(미지원 조합으로 선언) | `test_audit_repro_m1_with_bc_aux_is_rejected_before_training`, `test_supported_presets_still_validate_and_assemble` |
| 7 | X4a-07 용량 표기(경미) | 해결(학습 정책 행·`capacity.json`). 기준선 행은 X4b 뒤 요청 | `test_capacity_scopes_and_row_keys`, `test_actor_params_are_exactly_those_reached_by_actor_logits` |
| 8 | A9 후속: trainer 중단/재개, BC 단계 재개 | 확인(CPU 스모크). BC 단계 재개는 미지원이며 명확히 거부 | `test_f2_resume.py` 4개 |
| 9 | A9 조건 난수 순차 소비 | 해결(모듈별 독립 하위 스트림) | `test_distribution_modules_use_independent_substreams`, `test_name_key_is_stable` |

수정 전 동작의 근거(감사 재현 로그 `.tmp/x4_audit/x4a_probe.log`, `x4a_extra.log`, UTF-16):
`budget`(요청 1000, 롤아웃 128 대 513: F2 항목 없음), `bc_budget`(`"f2": []`, BC 8192결정), `factory_bypass`(train factory로
`test_id` 행 생성, unlock null), `env_hash`(`"equal": true`, 경로 다름), `level_hash`(`"hash_equal": true`, 조건 내용 바뀜),
`classification`(`"classified": "seen_seen"`, 실제 표본 프로필 wifi24만), `m1_bc_runtime`(`NotImplementedError` 문구). 이번
작업에서 수정 전 코드로 새 시험을 다시 돌리지는 않았다(파일을 되돌리는 git 명령 금지). 새 시험은 위 재현 입력을 그대로 고정한다.

## 2. 채택한 권장안과 사용자가 바꿀 수 있는 위치

| 결정 | 채택(의장 권장안) | 바꾸는 위치 |
|---|---|---|
| BC 비용을 예산에 넣는가 | 넣는다(`total_including_bc`, 보수적 공정성) | spec `train.budget_accounting`: `"total_including_bc"`(기본) 또는 `"ppo_only"`(F2 경고, 결과표 표시) |
| E1(복제만) arm | 예산 종류 `bc_only`로 자동 구분(F2 동일 예산 비교에서 빠지고 정보로 총 결정 수 보고). spec 필드를 새로 두지 않았다(프리셋 해시 불변) | 판단은 `train.stages`(`["bc_pretrain"]`)에서 자동 |
| 올림 차이 허용 | 0(정확히 같아야 함) | `fairness.budget_rel_tol` |
| manifest 불일치 | 재개·체크포인트 평가에서 기본 거부 | 실행기 `--allow-manifest-mismatch`, `train_gen2(..., allow_manifest_mismatch=True)`, `evaluate_policy(..., allow_manifest_mismatch=True)`, eval_suite 경로는 환경변수 `MA_SLAM_GEN2_ALLOW_MANIFEST_MISMATCH=1` |
| M1 + M2c | 미지원 조합 선언 | `experiment/registry.py`의 `bc_aux` 등록 줄(`requires`, `conflicts`, `notes`) |
| 조건 난수 | 모듈별 독립 하위 스트림 | `learn/rollout.py`의 `condition_rngs` |

## 3. 바꾼 동작과 영향

### 3.1 예산(항목 1, 2): `sim2d_gen2/experiment/budget.py`(새 파일)

`effective_decisions(spec)` 하나가 F2 검증기, `LearnConfig.total_updates()/budget()/budget_plan()`, `bc_runner`(E1과 옛 E2 경로),
`run.run_stages`(E1 시작 전 점검), M2c `BCAuxLoss`의 가중치 일정(`total_updates_from_context`)에 쓰인다.

- 규칙: 요청 = `total_decisions x budget_factor`(단위 `learn.budget_unit`). BC 비용 = `dagger_iterations x decisions_per_iteration`
  (`method.module_options.bc_runner`, 기본 4 x 2048 = 8192 환경 결정). `total_including_bc`면 PPO 몫 = 요청 - BC, PPO 업데이트 =
  `ceil(PPO 몫 / 업데이트당 결정 수)`. PPO 몫이 0 이하이면 `BudgetError`(F2 오류, `adapt()`와 `run_stages`에서 학습 전 오류).
  `learn.total_updates`를 주면 그 값(스모크, 기록에 표시).
- E2 코어 경로: `run.run_stages`가 E2 파생 spec에 `learn.prior_stage_decisions`(E1이 실제로 쓴 결정 수)를 넣는다. 새 학습기 키이며
  기본값 None은 해시에 영향이 없다(`LearnConfig.spec_sha256`은 받은 사전만 해시).
- F2(행렬): 예산이 정해진 arm 사이에서 `counted_in_unit`(기본 방식은 BC + PPO 총합, `ppo_only`는 PPO 몫)이 다르면 오류이며,
  오류 문구에 "롤아웃 길이를 맞추거나 총 결정 수를 조정하세요"와 올림 없이 같아지는 총 결정 수 제안(예: 128과 513이면 65664)을 넣는다.
  BC가 있는 arm끼리 예산 방식이 섞이면 오류. 학습기 사전(`learn` 구획 포함)은 `fairness.check_learner_budgets(arms)`로 같은 점검을 한다.
- 기록: `capacity.json`의 `budget`에 `budget_kind`, `budget_accounting`, `bc_env_decisions`, `total_env_decisions`, `counted_in_unit`,
  `budget_warnings`가 더해졌다. 학습 `metrics.jsonl` train 행에 `env_decisions_total`(BC 포함)이 더해졌다. 체크포인트에 `budget_plan`.

M2c arm의 PPO 결정 수 변화 예시(요청 `train.total_decisions=100000`, 롤아웃 128, 기본 BC 8192):

| arm | 수정 전 PPO 업데이트(결정) | 수정 후 PPO 업데이트(결정) | 수정 후 총 환경 결정 |
|---|---|---|---|
| B0 | 782 (100096) | 782 (100096) | 100096 |
| M2c E2(`m2c_bc_warmstart`) | 782 (100096) + BC 8192 별도 = 108288 | 718 (91904) | 100096 (= BC 8192 + PPO 91904) |
| M2c E1(`m2c_bc_only`) | 0 + BC 8192 | 0 + BC 8192 | 8192 (`bc_only`, F2 비교 제외, 정보 보고) |

### 3.2 평가 공급기(항목 3): `learn/evaluate.py`의 `check_eval_factory`

외부 factory를 받으면 (1) `factory.split`과 `factory.suite.split`이 요청 집합과 같은지, (2) `purpose`가 `select`(요청이
`course.select_set`일 때만) 또는 `eval`인지(학습 공급기 거부, 보류 집합은 `eval`만), (3) 지도 스위트가 같은 위치이거나 내용이 같은지,
(4) `factory.ids`가 그 집합 지도인지, (5) 지평이 같은지 본다. 동결 검사(`eval_suite.require_unlock`)는 공급기 유무와 무관하게 실제
요청 집합에 적용하고, 이미 열린 공급기는 기록 파일을 다시 검증하며(내용 해시 대조), 호출자가 다른 기록을 주면 거부한다. 오류 형식은
`EvaluationSetError`(ValueError) 또는 eval_suite의 `RuntimeError("BLOCKED: ...")`. 기본 학습기 경로(선택 공급기, `val_v2`)는 통과한다.

### 3.3 실행 manifest(항목 4): `sim2d_gen2/experiment/manifest.py`(새 파일)

`run_manifest(spec)`: 해시에 들어가는 것은 (a) 지도 스위트 `catalog.json`, `catalog_external.json`, `bundle_manifest.json` 내용 해시와
사용 집합별 (지도 id, `prepared_sha256`) 목록 해시(팀 프로필·families 거름 반영), (b) 평가 조건 이름 -> (프로필, 규약, 인코딩, 정보
구조, 프로필 파라미터 해시, 규약 덮어쓰기)와 학습 프로필 파라미터 해시, (c) `SOURCE_FILES`(코드에 명시한 44개 파일: 봉인 소스, gen2 링크·
전송·환경·지도·기준선·지표, eval_suite, 학습기와 모듈)의 내용 해시 목록 해시다. 해석된 스위트 절대 경로, 출처(환경변수 이름),
관련 환경변수 값, `levels.LEVELS` 전체 표 해시, 파일별 해시는 `record`(해시 밖)에만 남는다.

- NPZ 지도 파일은 다시 해시하지 않는다: `bundle_manifest.json`이 모든 NPZ의 SHA-256을 담고 `map_suite.load_map`이 열 때마다
  `prepared_sha256`과 대조하므로 같은 manifest면 연 지도 내용이 같다. 파일 해시는 (경로, 크기, 수정 시각)으로 캐시(첫 계산 약 0.05초).
- 보류 집합 id 목록은 동결 기록으로 연 평가에서만 넣는다(목록만 읽고 지도 픽셀은 열지 않는다).
- 학습기: 시작 때 `logs/<이름>/run_manifest.json`, `status.json`의 `run_manifest_sha256`, `state.pt`·체크포인트의 `run_manifest`,
  `capacity.json`의 `run_manifest_sha256`. 재개 때 다시 계산해 다르면 `ManifestMismatchError`(허용 시 `status.json`의
  `run_manifest_mismatch`와 `run_manifest.resume_<시각>.json`). `bc_runner`도 같은 파일과 E1·E2 체크포인트 항목을 남긴다.
- 평가: 체크포인트 평가(`evaluate_policy(checkpoint=...)`, eval_suite의 `harness_setup`)는 저장된 학습 manifest와 지금 계산한 학습
  manifest를 비교한다(공통 집합·조건만). 결과 행의 `run_manifest_sha256`은 그 평가의 manifest(평가 집합, 이름으로 준 조건)다.
- F1·F3: 행렬의 모든 arm이 같은 스위트 내용을 쓰는지(카탈로그·번들 해시, 같은 팀 프로필 안에서 집합별 id·파일 해시) 비교한다. 경로가
  달라도 내용이 같으면 통과, 카탈로그를 찾지 못했는데 위치가 다르면 오류, 같은 위치인데 없으면 정보.
- 이전 기록(manifest 없는 체크포인트·상태)은 `["no_saved_manifest"]`로 통과시키고 기록한다.

### 3.4 일반화 분류(항목 5): `experiment/levels.py`

`training_distribution_of(spec)`: `link_randomizer`가 있으면 `method.module_options.link_randomizer.profiles/protocols`(없으면
`link.train_*`), 없으면 `link.train_*`. `classify_condition(link_spec, condition, *, distribution=None)`와 `generalization_grid`는
spec 전체(또는 `distribution`으로 분포·`LinkRandomizer`·조립 결과)를 받으면 그 분포로 분류한다. 링크 구획만 주는 기존 호출은 결과가
그대로다. 설정층 안의 호출(`fairness` L4, `describe`)은 spec 전체를 넘기도록 바꿨다. 감사 재현에서 nominal(wifi5)은 이제
`unseen_profile_seen_protocol`이다.

### 3.5 M1 + M2c(항목 6): `experiment/registry.py`, `learn/assembly.py`

`bc_aux` 등록에 `requires=("teacher", "slot:decoder=cell_codec")`, `conflicts=("node_codec",)`, 이유 문구(`notes`)를 더했다.
`validate()`는 R3·R4 오류, `assemble()`은 `AssemblyError`(학습 시작 전, 정책 생성 전)를 낸다. 문구: "M1(node_codec, 노드 행동)과
M2c(bc_aux, 칸 행동 교사 라벨)의 조합은 지원하지 않는다 ... 노드 대표 칸과 교사 칸을 잇는 매핑이 필요하다(후속 과제)". `ModuleEntry`에
`notes` 필드(기본 빈 사전)를 더했다. `m1_m2a_nodes_guided`, `combo_m1_m2a_m3`, `m2c_bc_warmstart`, `m2c_bc_only`는 영향이 없다(시험).

### 3.6 용량 표기(항목 7): `learn/capacity.py`, `learn/evaluate.py`

`param_scopes(policy)`: `trainable_params`(학습 때 전체 = 기존 `params`), `actor_params`(행동 경로), `critic_only_params`,
`params_scope`(`actor_plus_train_critic` 또는 `actor_only`). critic 전용은 이름 접두사(`critic_head`, `critic_encoder`,
`critic_extra_stem`, `value_hidden`, `value_out`, 정책 클래스가 `critic_only_parameter_prefixes`로 바꿀 수 있음)이며, B0와 M3에서
`actor_logits` 기울기가 이 파라미터에 닿지 않음을 시험했다. 15창 hidden16에서 B0 21586, M3 42034(감사 값과 같음), `actor_params`는
두 정책이 같다. 가치 머리가 있으므로 지금 모든 학습 정책의 `params_scope`는 `actor_plus_train_critic`이다.
`capacity.json`에 `actor_params`, `critic_only_params`, `params_scope`, `b0_actor_params`, `actor_ratio_vs_b0`가 더해졌다(F6 비는
여전히 `trainable_params` 기준).

### 3.7 재개(항목 8)

CPU 스모크(2대, 롤아웃 8, 3업데이트): 1업데이트 뒤 멈춤 + 재개 결과가 끊지 않은 학습과 최종 가중치까지 같다. M2c 단계 실행은 E2를
1업데이트 뒤 멈추고 `run_stages(resume=True)`로 끝까지 갔다(E2 파생 spec의 `prior_stage_decisions=8`, 마지막 train 행
`env_decisions_total = 8 + 2x8`). BC 단계 재개는 지원하지 않는다: E1 실행 이름이나 E2 상태가 없는 이름으로 `--resume`하면
`run_stages`가 "재개할 E2 상태가 없다 ... E1 도중 멈춘 실행은 재개를 지원하지 않는다"로 거부하고, 같은 이름으로 `bc_runner`를 다시 시작하면
`FileExistsError`다. 실제 16대 GPU 학습의 재개는 확인하지 못했다.

### 3.8 조건 난수(항목 9): `learn/rollout.py`의 `condition_rngs`, `name_key`

코어 기본 분포(지도 선택)는 예전과 같은 스트림 `[seed, 소금, 에피소드]`, 학습 분포 모듈은 `[seed, 소금, 에피소드, name_key(이름)]`
(이름의 SHA-256 앞 8바이트). 코어 `Collector`와 M2c `DAggerCollector`가 같은 함수를 쓴다. 영향: `link_randomizer`나
`message_dropout`이 있는 arm(M7a, M7b, 열화 일치 기준선)은 같은 시드에서도 에피소드 링크 프로필·규약·변형 값·드롭 확률 표본 열이
수정 전과 다르다(지도 선택과 분포 모듈이 없는 arm은 그대로). 아직 실제 학습 결과가 없으므로 체크포인트 호환 문제는 없다. 수정 전에 만든
재개 상태(`state.pt`)로 이 arm들을 재개하면 표본 열이 이어지지 않는다(소스 해시가 달라 manifest 검사가 기본 거부한다).

## 4. 해시 영향

- 기존 프리셋 24종의 설정층 `spec_sha256`과 학습기 `LearnConfig.spec_sha256`(학습기가 받는 프리셋 15종) 모두 바뀌지 않았다(수정
  전후 스냅샷 비교, 변경 0). 새 필드 `train.budget_accounting`은 기본값이면 해시에서 빠진다(`HASH_DROP_IF_DEFAULT`, 설정층과 학습기 양쪽).
  `ppo_only`를 주면 해시가 바뀐다.
- 새 학습기 키 `learn.prior_stage_decisions`는 단계 실행의 E2 파생 spec에만 들어간다(그 파생 spec의 `LearnConfig` 해시와 실행 이름은
  예전과 다르다). 원래 arm 해시(`arm_spec_sha256`, 결과 행의 `spec_sha256`)는 그대로다.

## 5. 노트북 작성자가 알아야 할 변경

- spec 필드: `train.budget_accounting`(`total_including_bc` 기본 | `ppo_only`). 학습기 키: `learn.prior_stage_decisions`(실행기가 채움).
- 예산 표시: `experiment.effective_decisions(spec)`(또는 `LearnConfig.budget_plan()`)의 `budget_kind`(`ppo`/`bc_plus_ppo`/`bc_only`),
  `ppo_updates`, `bc_env_decisions`, `total_env_decisions`. 학습기 사전 묶음 점검은 `experiment.fairness.check_learner_budgets`.
- 결과 행(학습 정책, `learn.evaluate`가 만든 행): `trainable_params`, `actor_params`, `params_scope`, `train_budget`
  (`budget_kind`, `budget_accounting`, `bc_env_decisions`, `ppo_env_decisions`, `total_env_decisions`, `checkpoint_update`),
  `run_manifest_sha256`. `params`는 그대로이며 `trainable_params`와 같다. `policy_meta`에 `train_run_manifest_sha256`(학습 중 선택
  평가)과 `run_manifest_mismatch`(허용된 불일치)가 붙을 수 있다. eval_suite가 만드는 행에는 아직 없다(6절).
- 실행 규약: 재개 시 manifest가 다르면 기본 거부(`python -m sim2d_gen2.learn.run ... --resume --allow-manifest-mismatch`로 허용).
  eval_suite로 체크포인트를 평가할 때 거부를 끄려면 `MA_SLAM_GEN2_ALLOW_MANIFEST_MISMATCH=1`.
- 2x2 분류: 링크 구획 대신 spec 전체를 넘긴다(`classify_condition(spec, 조건)`, `generalization_grid(spec)`).
- 평가 공급기를 직접 넘길 때는 `EnvFactory(cfg, 집합, "eval" 또는 "select", ...)`를 쓴다. 다른 집합·학습 공급기·다른 스위트는 거부된다.
- M1 + M2c spec은 `validate()`와 조립에서 거부된다.
- 같은 시드라도 M7 계열 arm의 링크 표본 열이 바뀌었다(3.8절).

## 6. X4b 결과 뒤 필요한 요청(이 작업에서 고치지 않은 파일)

1. `scripts/gen2/eval_suite.py`: 기준선 행과 eval_suite 경유 학습 정책 행에 `EXTRA_ROW_KEYS`(`trainable_params`, `actor_params`,
   `params_scope`, `train_budget`, `run_manifest_sha256`)를 넣어 학습 정책 행(`learn.evaluate`)과 키 집합을 맞춘다. 기준선은
   `trainable_params=0`, `actor_params=0`, `params_scope="none"`, `train_budget=None`, `run_manifest_sha256`=평가 manifest
   (`experiment.manifest.run_manifest(..., purpose="eval")`). `row_meta`가 `ROW_META_KEYS`로 거르므로 학습 정책 쪽은
   `setup["row_meta"]`의 새 키를 옮기기만 하면 된다.
2. `scripts/gen2/eval_suite.py`: `--allow-manifest-mismatch` CLI 인자를 두고 `learn.evaluate.harness_setup`에 넘긴다(지금은 환경변수).
3. `sim2d_gen2/nbtools/benchmark.py`(`generalization_rows`와 그림의 `classify_condition(grid_link, ...)`)와 `sim2d_gen2/nbtools/design.py`
   (`classify_condition(link_spec, ...)`, `generalization_grid(s.link)`): 링크 구획 대신 spec 전체를 넘기거나
   `distribution=training_distribution_of(spec)`를 준다(X4a-05가 노트북 표에도 반영되게).
4. `sim2d_gen2/nbtools/`의 예산 표시: `effective_decisions`의 `budget_kind`·`total_env_decisions`를 보여 `bc_only` arm을 구분한다.
5. 노트북 11·12: 재개 셀에 `--allow-manifest-mismatch` 선택지 안내, 학습 시작 전 `check_learner_budgets` 출력.

## 7. 확인하지 못한 것

- 수정 전 코드로 새 시험을 직접 다시 돌리지 않았다(수정 전 실패 근거는 감사 재현 로그).
- 실제 16대 GPU 학습, 학습 성능, 장시간 재개. CPU 스모크만 했다.
- NPZ 파일 내용 자체의 재해시(위 3.3절 근거로 대신함). 카탈로그가 없는 v1 스위트의 manifest 동작은 시험하지 않았다.
- 정책 클래스가 새로 생길 때 critic 전용 이름 접두사가 맞는지(지금 B0, SpatialPolicyV2, ResidualLogitPolicy, NodeAttentionPolicy만 확인,
  기울기 시험은 B0와 M3).
- `SOURCE_FILES`에 없는 파일(예: `sim2d/` 아래 다른 모듈)이 실행 동작에 영향을 주는 경우. 목록은 지금 임포트 경로를 grep으로 고른 것이다.
- nbtools와 노트북 10~13의 표가 새 분류·새 행 키를 쓰는지(6절 요청 뒤 확인).
