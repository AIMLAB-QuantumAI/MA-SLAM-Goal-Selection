# F3 수정 기록: 독립 감사 X4b 결함 수정 (2026-11-19)

대상 감사: `docs/research/audit/20261119_X4b_eval_notebooks.md`(X4B-01~07). 작업 지시: F3(수정 목록 1~11)과 F2 완료 뒤 연계 요청 1~5.
처음 작업자가 01:04~01:32 사이에 수정하다 사용 한도로 멈췄고, 이 기록은 이어받은 작업자(F3b)가 직접 실행한 결과만 근거로 쓴다.

## 0. 이어받기 시점의 상태 (2026-11-19 03:33 진단)

진단 방법: 이전 작업자의 보고는 받지 못했으므로 쓰지 않았다. (1) 01:00 이후 수정된 파일 목록(`Get-ChildItem` 수정 시각), (2) F3 시험 3개 파일과 관련
시험 파일을 파일 단위로 실행, (3) 감사 재현 스크립트(`x4b_repro.py`는 X4B-02 수정으로 첫 반례에서 `ValueError`를 내며 멈추므로, 같은 입력을 항목별
`try`로 감싼 진단 스크립트로 다시 실행), `x4b_launch.py` 실행, (4) 생성기 10~13 `--check`, (5) 코드 읽기.

수정 시각이 00:59 뒤인 F3 범위 파일: `sim2d_gen2/metrics.py`(01:04), `nbtools/claims.py`(01:11), `nbtools/common.py`(01:13), `nbtools/train.py`(01:14),
`tests/gen2/test_nbtools_benchmark.py`(01:13), `test_nbtools_train.py`(01:15), `test_f3_metrics.py`·`test_f3_benchmark.py`·`test_f3_train.py`(01:16~01:18),
`build_notebook_11.py`(01:19), `build_notebook_13.py`(01:21), `build_notebook_10.py`(01:22), 노트북 10·11·13(01:22), `eval_suite.py`(01:30),
`run_benchmark.py`(01:31), `nbtools/benchmark.py`(01:31), `nbtools/design.py`(**03:31**, 한도 해제 뒤 수정됨, 누가 고쳤는지 기록 없음. 내용은 아래 표처럼
연계 요청 2·3의 일부이고 시험은 통과했다).

시험 결과(진단 시점): `test_f3_metrics` 11, `test_f3_benchmark` 16, `test_f3_train` 19, `test_metrics` 9, `test_nbtools_benchmark` 27, `test_nbtools_claims` 5,
`test_nbtools_design` 27, `test_nbtools_common` 22 모두 통과. 생성기 10~13 `--check` 모두 일치(42, 32, 32, 48셀). 반쯤 바뀐 서명이나 실패 시험은 없었다.

| 항목 | 이어받기 시점 판정 | 근거(직접 실행) |
|---|---|---|
| 1 X4B-01 조건 보존 | 해결됨 | `eval_suite.episode_conditions`(스키마 `gen2_conditions_v1`), `slim_row` 보존, 짝 조건 불일치 차단. `x4b_extra.py` 재실행: 무결성 `오류 조건 불일치(짝)`, 목표 판정 `판정 불가(조건 불일치...)` |
| 2 X4B-02 짝 완전성 | 해결됨 | 추가 기준 c, 시드 격자 누락 모두 `ValueError: incomplete paired grid`, 탈락 대상 지도는 `판정 불가: 짝 불완전(...)` |
| 3 X4B-03 판정 차단 | 해결됨 | 지평 100/200 혼합에서 `성립` 없음(`test_mixed_horizon_never_gives_p_min_met`), 노트북 13 셀이 `flagged=FLAGGED` 전달 |
| 4 X4B-04 점검 불명 | 해결됨 | gpu=None, commit=None에서 `ok=False`. `FORCE_START_UNCHECKED` 스위치(노트북 11·13) |
| 5 X4B-05 중복 시작 | 해결됨 | `x4b_launch.py`: `launch_calls=1`, 둘째는 `건너뜀: 이미 실행 중` |
| 6 X4B-06 꼬리 상한 | 해결됨 | `JsonlTail(max_record_bytes=1 MiB)`, 시험 3개 |
| 7 X4B-07 중앙값 | 해결됨 | [3,3], 검열 없음, 지평 3에서 3.0 |
| 8 P-robust 공동 재표집 | 해결됨 | `metrics.degradation_ratio_bootstrap`, `benchmark.robust_all`, 노트북 13 11절 사용 |
| 9 검정력 경고 | 해결됨 | 노트북 13 개요·7절, 노트북 10 8절에 경고 박스 |
| 10a 실패 시험 | 해결됨 | `test_classify_gpu_apps_and_preflight`가 가짜 `psutil.Process`를 쓴다(자식 프로세스 없음) |
| 10b 안내서 10 | **미해결** | 95행 "`learn.bench`가 아직 없다" 그대로 |
| 10c 출력 폴더 봉인 | 해결됨 | `common.check_output_location`, 시험 7개 |
| 10d 두 평가 경로 표 | **미해결** | 문서 없음(이 파일 자체가 없었다) |
| 11 용량 키 | 해결됨 | 기준선 행 `trainable_params=0, actor_params=0, params_scope="none"`, 키 집합 시험 |
| 추가 1 F2 행 키·`--allow-manifest-mismatch` | 부분 | 코드는 됨(`EXTRA_ROW_KEYS`, CLI 인자, 평가 manifest). 이 동작들을 고정하는 시험 없음 |
| 추가 2 spec 전체로 분류 | 부분 | `design.py`·`benchmark.py` 함수는 spec 전체를 받는다. 그러나 생성기 10은 `SPEC.link`, 생성기 13은 `SPEC0.link`(`GRID_LINK`)를 넘겨 모듈 옵션이 반영되지 않는다. 시험 없음 |
| 추가 3 예산 표시 | 부분 | 노트북 10 8절(`design.budget_rows`)은 `effective_decisions` 사용. 노트북 11 계획표(`train.plan_rows`)와 노트북 13 계획표(`plan_status_rows`에 `models` 미전달)는 미반영. 시험 없음 |
| 추가 4 manifest 안내 | **미해결** | 노트북 11·12·13 생성기와 안내서에 `run_manifest` 설명 없음 |
| 추가 5 결과 적재 manifest | 해결됨(시험 없음) | `slim_row`가 `run_manifest_sha256` 유지, `integrity_check`가 모델 사이 차이를 `경고`로 표시 |

## 1. 항목별 판정 (최종)

| 항목 | 판정 | 바꾼 곳(이어받은 뒤 바꾼 것은 굵게) | 시험 |
|---|---|---|---|
| 1 X4B-01 조건 보존 | 해결 | `eval_suite.episode_conditions`, `run_episode`의 `conditions`, `benchmark.slim_row`·`condition_fingerprint`·`pair_condition_diff` | `test_f3_benchmark` 5개 |
| 2 X4B-02 짝 완전성 | 해결 | `metrics.paired_ratio_bootstrap(allow_incomplete=False)`, `benchmark.compare`의 완전성 판정 | `test_f3_metrics` 5개, `test_f3_benchmark` 3개 |
| 3 X4B-03 판정 차단 | 해결 | `benchmark.integrity_check`의 `flagged`를 비교·열화·목표·근거 현황에 전달, 생성기 13 | `test_f3_benchmark` 2개 |
| 4 X4B-04 점검 불명 | 해결 | `train.preflight`(`device`, `force_unchecked`), 노트북 11·13 `FORCE_START_UNCHECKED` | `test_f3_train` 5개 |
| 5 X4B-05 중복 시작 | 해결 | `train.start_runs`, `benchmark.start_eval` 잠금 안 재확인 | `test_f3_train` 4개, `test_f3_benchmark` 1개 |
| 6 X4B-06 꼬리 상한 | 해결 | `train.JsonlTail(max_record_bytes=1 MiB)` | `test_f3_train` 3개 |
| 7 X4B-07 중앙값 | 해결 | `metrics.median_with_censoring`, **안내서 13의 7a절에 정의** | `test_f3_metrics` 2개 |
| 8 P-robust 공동 재표집 | 해결 | `metrics.degradation_ratio_bootstrap`, `benchmark.robust_all`, 노트북 13 11절 | `test_f3_metrics` 3개, `test_f3_benchmark` 3개 |
| 9 검정력 경고 | 해결 | 노트북 13 개요·7절, 노트북 10 8절 | `test_f3_linkage`는 문구를 검사하지 않음(생성기 `--check`로만 확인) |
| 10a 실패 시험 | 해결 | `test_nbtools_train.py`의 가짜 `psutil.Process` | 파일 단위 통과 |
| 10b 안내서 10 | 해결(이번) | **`20261118_notebook_10_guide.md` 95·107행, 8a절**, **`design.bench_command` 설명** | 문서 |
| 10c 출력 폴더 봉인 | 해결 | `common.check_output_location`, `output_root`, `train.learn_out_root` | `test_f3_train` 7개 |
| 10d 두 평가 경로 표 | 해결(이번) | **아래 4절** | 문서(조건 키 공유는 `test_harness_rows_record_realized_conditions`와 코드 읽기) |
| 11 용량 키 | 해결 | `eval_suite.policy_setup`의 기준선 `row_meta` | `test_f3_benchmark` 1개, **`test_f3_linkage` 1개** |
| 추가 1 F2 행 키·CLI | 해결(이번에 시험 추가) | `eval_suite.EXTRA_ROW_KEYS`, `policy_setup(allow_manifest_mismatch)`, `--allow-manifest-mismatch`, `run_benchmark` 전달 | **`test_f3_linkage` 4개** |
| 추가 2 spec 전체 분류 | 해결(이번) | **`common.training_distribution`(benchmark·design에서 다시 내보냄), 생성기 10 `ladder_rows(SPEC)`, 생성기 13 `GRID_LINK = SPEC0`, `plan_fairness_rows(grid_link=SPEC0.to_dict())`** | **`test_f3_linkage` 3개** |
| 추가 3 예산 표시 | 해결(이번) | **`train.effective_budget`, `budget_info`, `plan_rows` 열 3개, `estimate_seconds`**, **생성기 13 `plan_status_rows(..., models=MODELS)`**, 생성기 10·11·13 읽는 법 | **`test_f3_linkage` 3개** |
| 추가 4 manifest 안내 | 해결(이번) | **생성기 11·12·13 개요 상자, 11·13 변수 `ALLOW_MANIFEST_MISMATCH`, `train.runner_command`·`resume_run(allow_manifest_mismatch)`, 안내서 11_12·13의 7a절** | **`test_f3_linkage` 3개** |
| 추가 5 결과 적재 manifest | 해결(이번에 시험 추가) | `slim_row`, `integrity_check` 경고 | **`test_f3_linkage` 1개** |

최종 시험: `python -m pytest tests/gen2 -q -p no:cacheprovider` 한 번, **665 passed, 0 failed**(250.96초, 이전 기준 651개 + 새
`test_f3_linkage.py` 14개). 생성기 10~13 `--check` 일치(42, 32, 32, 48셀). 셀 점검 도구는 시험 `test_notebook_1x`의
`test_checker_runs_light_cells_without_errors_or_writes`(가벼운 셀만, 출력 저장 없음)로 네 노트북 모두 통과. 시험 뒤 이 작업이 띄운
파이썬 자식 프로세스는 남지 않았다(새 시험 파일은 자동 단언, 전체 실행 뒤 프로세스 목록 확인).

이번 시험 중 수정 전 실패를 직접 확인한 것: 추가 2·3·4의 생성기 시험과 `plan_rows` 예산 열 시험은 수정 전 코드에 해당 열·문자열·인자가
없었으므로 실패한다(수정 전 코드로 다시 돌리지는 않았다. 근거는 2절의 이어받기 시점 코드 읽기). 1~8번의 수정 전 실패 근거는 감사 재현 로그다.

## 2. 바꾼 동작과 영향 (이어받은 뒤)

- `nbtools.common.training_distribution(spec_or_link)`: 새 공개 함수. spec 전체면 F2 `levels.training_distribution_of`를 부르고,
  링크 구획만이면 예전 `train_*`(출처에 "모듈 옵션 미반영" 표기).
- 노트북 10의 4절 (f)와 노트북 13의 9절·3절 공정성 표: `SPEC.link` 대신 spec 전체를 넘긴다. 모듈 옵션이 없는 spec은 결과가 같고
  (`test_design_ladder_and_matrix_use_whole_spec`의 b0 대조), `link_randomizer` 모듈 옵션이 있으면 그 분포로 분류된다.
- `nbtools.train.budget_info`: `effective_budget`(F2 `effective_decisions`)의 `budget_kind`, `budget_accounting`, `bc_env_decisions`,
  `total_env_decisions`, `effective_error`를 더한다(추가형 키). `plan_rows`에 열 3개 추가. `estimate_seconds`는
  `total_env_decisions`가 있으면 그것을 쓰고, 없으면 예전 식(`total_decisions x budget_factor`)이다. 기존 시험 값은 그대로다.
- `nbtools.train.runner_command(..., allow_manifest_mismatch=False)`, `resume_run(..., allow_manifest_mismatch=False)`: 추가형 인자,
  기본 동작 불변. 재개가 아닌 시작에 켜면 오류. 가짜 실행기 서명과 맞도록 켤 때만 키워드를 넘긴다. 시작 기록에 `allow_manifest_mismatch`.
- 노트북 13 `ALLOW_MANIFEST_MISMATCH`(기본 False)를 `make_plan`에 넘긴다. 기본에서는 계획 내용과 계획 이름이 바뀌지 않는다.
- 노트북 12는 설명 상자만 더했다(재생에서 거부를 넘기는 스위치는 없다).

## 3. 옛 형식 결과 파일의 처리 방침

- `conditions`(스키마 `gen2_conditions_v1`)가 없는 결과 행은 `cond_status="unverifiable"`이다. 5절 무결성 표에 `경고 조건 검증 불가`가
  뜨고, 짝 비교는 계산하되 목표 판정과 근거 현황은 "판정 불가: 조건 검증 불가(옛 형식 행, 탐색용 표에만)"다.
- 옛 행을 확증에 쓰려면 같은 지도·시드로 지금 하네스를 다시 돌려 새 행을 만든다. 노트북 13은 같은 내용 해시의 결과 단위를
  재사용하므로, 옛 단위 파일이 남아 있으면 그 단위를 지우거나 다른 출력 폴더(`OUT_SUBDIR`)에서 다시 평가한다(단위 해시에 하네스
  소스가 들어가는지는 확인하지 못했다).
- `run_manifest_sha256`이 없는 옛 행은 manifest 점검에서 빠진다(경고 없음).

## 4. 두 평가 경로의 차이(감사 B4, 10번 d)

| 항목 | `scripts/gen2/eval_suite.py`(비학습 기준선, `gen2:` 체크포인트) | `sim2d_gen2/learn/evaluate.evaluate_policy`(F2 소유) |
|---|---|---|
| 규칙 설정 | CLI `--rules off,ab`(R1+AB 등) | `off` 고정 |
| 창·이웃 기본 | 기준선: 창 33, KNN 8, 보상 legacy. `gen2:` 체크포인트: 저장된 `local_window`, `knn_k`, 학습 보상 | cfg와 체크포인트의 값 |
| 센서·이동(미터) | 기준선: `DEFAULT_METRES`. `gen2:`: cfg의 `sensor_range_m`, `travel_distance_m` | cfg 값(같은 `harness_setup_env`) |
| 지평·목표 탐색률·배치 | CLI `--horizon`, `--target-coverage`, `--spawn-mode` | `cfg.eval`, `cfg.team` |
| 지도 부분집합 | 집합의 지도 전부(`--max-maps`) | `EnvFactory`가 `course.families`도 적용 |
| 링크 조건 | CLI 프로필·규약(legacy 프로필이면 ACK 10초) | 이름 또는 (프로필, 규약), 같은 `protocol_config` 규칙 |
| `run_manifest_sha256` | 평가 manifest(학습 분포 없음) | 평가 manifest(cfg의 학습 링크 분포 포함) |
| 에피소드 함수 | `run_episode` | 같은 `run_episode`(같은 `conditions` 키) |

두 경로가 같은 `run_episode`를 지나므로 결과 행의 `conditions`가 같은 키를 담는다. 규칙, 창·센서, 이동량, 지평, 배치, 링크 해시가
다르면 노트북 13의 짝 조건 검사(`pair_condition_diff`)가 그 비교를 막는다(1번). 지도 부분집합 차이(`course.families`)는 짝 완전성
검사(2번)가 "한쪽에만 있는 지도"로 잡는다. `run_manifest_sha256`은 두 경로가 정의상 다를 수 있어 경고만 한다.
실제 학습 체크포인트로 두 경로를 같은 조건에서 돌려 행을 대조하는 일은 확인하지 못했다.

## 5. F2(또는 다음 작업)에 대한 요청

1. `learn.evaluate.evaluate_policy`의 `run_manifest_sha256`(학습 링크 분포 포함)과 eval_suite의 평가 manifest(학습 분포 없음)는 같은
   평가 조건에서도 값이 다르다. 결과표에서 두 경로를 섞으면 5절 무결성 표에 "실행 manifest 다름(모델 사이)" 경고가 늘 뜬다.
   평가 manifest에서 학습 분포를 빼거나, 평가 조건만의 해시를 따로 기록(`eval_conditions_sha256` 같은 키)하는 쪽을 제안한다.
2. 노트북 12 재생 경로(`nbtools.simulate.run_playback` -> `eval_suite.policy_setup`)에 manifest 거부를 넘기는 인자가 필요하면
   `policy_setup(allow_manifest_mismatch=...)`를 이미 받을 수 있으니 `run_playback`과 독립 실행 명령에 연결하면 된다(이번에는 하지 않음).
3. `evaluate_policy`가 `rules="off"` 고정이라 학습 정책의 R1+AB 같은 규칙 대조 평가는 eval_suite 경로로만 가능하다.

## 6. 사용자가 노트북에서 달라진 점

- 노트북 10: 4절 (f)가 실제 학습 분포와 출처를 한 줄 찍고 그것으로 분류한다. 8절 예산표에 예산 종류·계산·실제 총 환경 결정 열.
- 노트북 11: 2절 새 변수 `ALLOW_MANIFEST_MISMATCH`(기본 False, 7절 재개에만 쓰임), `FORCE_START_UNCHECKED`(기본 False). 3절 계획표
  예산 열 3개. 개요에 실행 manifest 상자.
- 노트북 12: 개요에 실행 manifest 상자(재생은 다르면 거부, 넘기는 스위치 없음).
- 노트북 13: 2절 새 변수 `ALLOW_MANIFEST_MISMATCH`, `FORCE_START_UNCHECKED`(기본 False). 개요에 판정 차단 규칙·검정력 경고·manifest
  상자, 3절 계획표의 학습 모델 예산 열, 9절이 실제 학습 분포로 분류.

## 7. 확인하지 못한 것

- 노트북 셀 실행(규칙상 하지 않음). 생성기 `--check` 일치와 시험 파일의 가벼운 셀 점검만 했다.
- 실제 학습 체크포인트로 eval_suite와 `evaluate_policy`를 같은 조건에서 돌려 행을 대조하는 일.
- `link_randomizer` 모듈 옵션이 있는 실제 학습 실행의 노트북 13 9절 표(합성 비교 행으로만 시험).
- 실제 학습기에 `--allow-manifest-mismatch`를 붙인 재개(명령 구성과 시작 기록만 시험, 가짜 실행기).
- 03:31의 `nbtools/design.py` 수정 주체. 내용은 연계 요청 2·3과 맞고 시험을 통과해 그대로 두었다.
