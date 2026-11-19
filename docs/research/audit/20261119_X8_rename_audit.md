# X8 독립 감사: 개정 Gen.3.1 (코드명 gen2를 gen3로 바꾼 이름 변경)

감사일 2026-11-19. 대상은 `2d-simul-project` 브랜치의 `c726106`(이전)부터 `f5dd828`(이후)까지이고, 코드 이름 변경 커밋은 `a60c4db`다.
작성자의 설명을 믿지 않고 코드를 읽고, 명령을 돌리고, 이전 커밋을 별도 폴더(`.tmp/x8_audit/oldtree`, `git archive c726106`)에 풀어
옛 코드와 새 코드를 같은 저장 결과에 대어 비교했다. 프로젝트 파일은 이 보고서 외에 만들거나 고치지 않았다. 확인하지 못한 것은 "확인하지 못함"으로 적었다.

## 1. 판정

**판정: PASS** (치명 0, 중대 0, 경미 4, 정보 8)

이유. (a) `c726106`과 `a60c4db`를 이름 변경 감지(`git diff -M`)로 짝지어 새 파일의 `gen3/Gen3/GEN3`를 `gen2/Gen2/GEN2`로 되돌린 뒤 바이트 단위로
옛 파일과 대조했더니, 123개 중 달라지는 파일은 16개뿐이고 모두 선언된 추가 사항(호환 패키지, 별칭 두 줄, 노트북 생성기의 옛 환경변수 대체,
레지스트리와 이름 규칙, 거버넌스 시험)이었다. 논리, 수치, 기본값이 바뀐 줄은 찾지 못했다. (b) 요청대로 `tests/gen3`를 끝까지 돌려 732개가 통과했다.
(c) 이름 변경 이전에 저장된 결과 행 690개를 옛 적재기(`c726106`의 `sim2d_gen2`)와 새 적재기(`sim2d_gen3`)로 읽었을 때 행 해시, 무결성 점검, 요약표가 전부
같았다. 이전 체크포인트 2개는 두 코드에서 같은 가중치 해시로 적재되고, 옛 계획 4개의 계획 번호와 단위 번호, 옛 arm 사양 17개의 해시도 같다.
(d) 호환 패키지는 임포트 순서, 피클, 하위 모듈 부재, `python -W error`, Windows spawn에서 신원(identity)이 유지됐다.
중대한 결함이 없는 이유는 위 어느 경로에서도 옛 결과가 읽히지 않거나 값이 달라지는 사례를 만들지 못했기 때문이다. 경미한 결함은 같은 입력에서 계획 번호가 달라지는 경로(I2 조건 포함 계획),
옛 `python -m sim2d_gen2.*` 명령이 실패하는 점, 호환 임포트가 실제 모듈의 `__spec__`을 덮어쓰는 점, 개정 기록의 "노트북 린터 통과" 문구가 전체 린트 결과와 맞지 않는 점이다.

| 등급 | 개수 |
| :--- | ---: |
| 치명 | 0 |
| 중대 | 0 |
| 경미 | 4 |
| 정보 | 8 |

## 2. 결함 표

| id | 등급 | 파일:줄 | 재현 방법 | 영향 | 제안 수정 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| X8-01 | 경미 | `sim2d_gen3/nbtools/benchmark.py:443`(문구), `:452`(계획 번호) | 같은 입력으로 `make_plan`을 옛 코드(`c726106`)와 새 코드에서 불렀다. 모델 R0, 조건 `nominal`과 정보 구조 I2 사용자 조건 하나. 옛 코드 `plan_id=6efbafddefcb`, 새 코드 `4ad4a9ac25f7`. 지원하지 않는 단위의 `reason` 문장이 "Gen2Env"에서 "Gen3Env"로 바뀌었고 이 문장이 계획 번호 해시에 들어간다 | "이름만 바뀐다, 동작은 같다"는 주장과 어긋난다. 이전에 만든 I2 조건 포함 계획은 새 코드에서 다른 계획 번호를 얻어 계획 파일, 진행 파일, 실행 기록의 짝이 끊긴다. 저장된 계획 4개는 I2가 없어 영향이 없음을 확인했다(번호 모두 같음) | `reason` 문장을 계획 번호 계산에서 빼거나, 번호 계산에 쓰는 사본에서만 옛 문장을 유지한다. 새 번호가 의도라면 개정 기록에 적는다 |
| X8-02 | 경미 | `sim2d_gen2/__init__.py:21-30`(`_AliasLoader`에 `get_code`, `is_package`, `get_source` 없음) | `python -m sim2d_gen2.learn.run --help`와 `python -m sim2d_gen2.experiment.cli --help`를 실행하면 `AttributeError: '_AliasLoader' object has no attribute 'get_code'`로 끝난다. `python -m sim2d_gen3.learn.run --help`는 정상 | 호환 패키지는 임포트와 피클만 살린다. 문서에 남은 옛 실행 명령(`python -m sim2d_gen2...` 또는 `python scripts/gen2/...` 117줄, `docs/research/proposal` 등)은 따라 해도 실패한다. 오류 메시지가 원인을 알려 주지 못한다 | `_AliasLoader`가 실제 모듈 로더에 위임하도록 하거나(`-m`까지 지원), 호환 범위를 "임포트와 피클만"이라고 개정 기록과 시험 머리말에 적고 `-m` 실패 시 친절한 메시지를 낸다 |
| X8-03 | 경미 | `sim2d_gen2/__init__.py:21-27`, `:45-46` | 별칭 임포트(`import sim2d_gen2.env`) 뒤 `sim2d_gen3.env.__spec__.name`이 `sim2d_gen2.env`, 로더가 `_AliasLoader`로 바뀐다(원인은 `importlib`이 별칭 스펙을 실제 모듈에 덮어씀). 그 뒤 `importlib.reload(sim2d_gen3.env)`는 오류 없이 아무것도 다시 실행하지 않는다(클래스 객체 불변). 새 이름만 쓰면 정상 다시 실행됨. 또 `importlib.reload(sim2d_gen2)` 또는 `del sys.modules["sim2d_gen2"]` 뒤 다시 임포트하면 `_AliasFinder`가 2개, 3개로 늘어난다(`isinstance` 방지가 클래스 재정의로 깨짐) | 옛 이름을 한 번이라도 임포트한 커널에서 "고친 뒤 reload"가 조용히 무효가 된다. 탐색 도구가 `__spec__`을 읽는 경우(`importlib.resources` 등)도 영향 가능. 동작 결과 자체는 영향 없음 | `exec_module`에서 실제 모듈의 `__spec__`을 원래 스펙으로 되돌리거나 `sys.modules` 별칭만 등록한다. 찾기 객체 중복은 클래스가 아니라 이름 속성으로 검사한다 |
| X8-04 | 경미 | `docs/governance/VERSIONS.md:12`, `generations/revisions/Gen.3.1.md`(검사 기록) | `python scripts/governance/lint_notebooks.py notebooks/10_gen2_experiment_design.ipynb notebooks/11_gen2_train.ipynb notebooks/12_gen2_simulate.ipynb notebooks/13_gen2_benchmark.ipynb` 결과 "판정=위반, 오류 14, 경고 4"(N2 4, N4 6, N10 4, N1은 경고 4). 같은 노트북의 `c726106` 판을 린트해도 같은 위반 집합(오류 18이 나오는 것은 사본 위치 때문에 N1이 오류가 되어서다) | "노트북 린터 통과"는 `--staged --fast`(N6, N7, N9만 봄)에서만 참이다. 이름 변경이 만든 결함이 아니고 이전부터 있던 것이다. 기록 문구가 전체 린트가 통과한 것처럼 읽힌다 | 문구를 "`--staged --fast` 통과, 전체 린트의 N2, N4, N10 위반은 기존 상태"로 바꾼다 |
| X8-05 | 정보 | `sim2d_gen3/learn/trainer.py:400`, `sim2d_gen3/learn/modules/bc_runner.py:107`, `sim2d_gen3/experiment/spec.py:765`, `sim2d_gen3/learn/spec_adapter.py:223` | 옛 선택 로그 `outputs/gen2/real_scale_20261119/learn_pilot/logs/*/select/upd_00040.jsonl`의 행은 `policy="gen2_select"`, `condition="gen2_select|off|..."`다. 새 코드는 `gen3_select`를 쓴다. 실행 이름 조각도 `..._gen2_b0_nominal_...`에서 `..._gen3_...`로 바뀐다 | 파일에 쓰이는 문자열이 이름 변경으로 바뀌었다. 읽는 쪽은 찾지 못했다(`gen2_select` 일치 검색 0건, 학습 로그 찾기는 `*_{해시}_s{시드}`로 조각과 무관). 옛 실행과 새 실행의 선택 로그를 이름으로 맞추는 도구가 생기면 어긋난다. 개정 기록의 "바꾸지 않는 이름" 목록에 없다 | 의도한 변경이면 개정 기록 8절에 이 두 종류를 적는다 |
| X8-06 | 정보 | `docs/governance/RENAME_PLAN_gen2_to_gen3.md` 8절, `docs/governance/VERSIONS.md:12` | 노트북 `git diff --numstat c4a4d43 a60c4db`: 19+15+14+19 = 67줄 변경. 되돌림 대조에서 순수 이름 치환이 아닌 줄은 노트북마다 1줄(4줄). 따옴표로 묶인 `"gen2"` 키 개수는 코드와 시험 전체에서 95개(새 시험 제외 92개) | "이름 치환 67줄과 옛 환경변수 대체 4줄"은 합이 71이 아니라 67줄 안에 4줄이 겹쳐 있다(순수 치환 63줄 + 대체 4줄). "94곳"은 내 집계 95와 1 어긋난다. 의미에는 영향 없음 | "변경 67줄(그중 4줄이 옛 환경변수 대체)"로 고치고 집계 범위를 적는다 |
| X8-07 | 정보 | `scripts/governance/lint_names.py:37`, `:154` | `GEN2_BARE`가 `gen2` 뒤 `:`를 허용하도록 바뀌어 `gen2:` 형태가 모두 경고에서 빠진다. T3 경고 문구는 아직 "코드명이면 '코드명 gen2(= Generation 3)'" | 정책 접두사(`gen2:<체크포인트>`)를 위한 예외이지만 문장 속 `gen2:`도 함께 통과한다. 코드명이 gen3가 된 뒤라 문구가 낡았다 | 예외를 `gen2:` 다음에 체크포인트 형식이 오는 경우로 좁히고 문구를 "옛 코드명 gen2(= Generation 3)"로 맞춘다 |
| X8-08 | 정보 | `assets/map/scale_suite_v2_20261118/catalog.json:17-18`(해시 키), `:14235` 등(`kind` 문구), `README.md:21,26,135,149`; 생성기 `sim2d_gen3/map_families.py:30`, `scripts/gen3/make_map_suite.py:417,489-490` | 저장된 카탈로그는 `sim2d_gen2/map_families.py`, `scripts/gen2/make_map_suite.py`의 옛 파일 해시와 `kind` 60곳 "(new gen2 family)"를 담는다. 새 생성기를 다시 돌리면 키와 `source_file`, `kind` 문구가 gen3로 쓰인다. NPZ에는 배열 3개만 저장되므로 NPZ 바이트와 `prepared_sha256`은 같다고 확인했다(`save_npz_deterministic` 대상이 `gt_map`, `unknown_mask`, `evaluation_mask`) | 카탈로그 속 경로가 더는 존재하지 않는 파일을 가리킨다(원본 소스는 `generator_source_*.py.txt`로 보관). `generator_sha256`을 읽어 현재 파일과 비교하는 코드는 이 번들에는 없다(옛 번들의 `review_scale_suite.py`만 읽음) | 개정 기록에 "카탈로그는 생성 당시 이름을 그대로 둔다"를 한 줄 적는다 |
| X8-09 | 정보 | `sim2d_gen3/__init__.py:8-12` | 임포트 후 `os.environ["MA_SLAM_GEN2_OUT"]=...`를 설정하고 `nbtools.common.output_root(ROOT)`를 부르면 옛 변수는 무시되고 `outputs/gen3`가 나온다. 임포트 전에 설정하면 반영된다(`MA_SLAM_GEN2_OUT`이 `MA_SLAM_GEN3_OUT`으로 복사됨). `MA_SLAM_GEN2_PROJECT_ROOT`는 노트북 첫 셀의 대체 읽기로, `MA_SLAM_GEN2_ALLOW_MANIFEST_MISMATCH=1`은 임포트 복사로 동작함을 확인 | 옛 변수는 "임포트 전에 설정된 값"만 읽는다. 커널에서 임포트 뒤에 옛 이름으로 설정하면 조용히 무시된다. 개정 기록은 "읽는다"라고만 적었다 | 개정 기록에 "임포트 시점에 한 번 복사"를 적는다 |
| X8-10 | 정보 | `generations/revisions/Gen.3.1.md:8-19`(`files`) | 개정 선언의 `files`에 `scripts/governance/lint_names.py`, `tests/governance/test_linters.py`, `tests/governance/test_results_and_tools.py`가 없는데 이 세 파일은 같은 개정 트레일러 커밋(`c4a4d43`)에서 바뀌었다. `approved_by: 연구 책임자(사용자)`와 승인 일자는 내가 확인할 수 없다. 커밋 메시지 검사기(`check_commit_msg.py`)를 세 커밋 메시지에 돌렸으나 출력이 없었고 종료 코드는 `tail` 때문에 보지 못했다 | 거버넌스 소유 파일이라 작업 트리 모드 세대 검사기는 오류 0이지만 선언과 실제 변경 목록이 어긋난다(과거 커밋의 D1, E2 판정은 확인하지 못함). 승인 자체는 확인하지 못함 | `files`에 세 파일을 추가하거나 거버넌스 변경은 선언 밖이라고 명시한다 |
| X8-11 | 정보 | `sim2d_gen3/experiment/manifest.py:66-87`, `:311-318`(경로 목록), `:253-263`(소스 정체성) | 이전 체크포인트 `learn_pilot/model/*/best.pt`와 `last.pt`를 새 코드의 `checkpoint_manifest_status`에 대면 `ManifestMismatchError`(허용 시 `mismatch_allowed`, 방식 `legacy-raw`). 바뀐 소스 파일 수가 옛 코드에서는 5개(그리고 `suite.catalog_files_sha256`)였고 새 코드에서는 64개다 | 개정 기록과 계획서 8절이 이미 인정한 사항이다(이전 결과와 새 결과 사이 짝 비교 거부). 이 체크포인트는 이름 변경 이전에도 같은 오류로 평가가 거부되던 상태였다. 허용 변수를 켜면 옛 변수 이름으로도 `harness_setup`이 성공한다 | 조치 불필요. 확증 평가는 새 코드로 기준선과 모델을 함께 새로 돌린다는 계획서 문장을 유지한다 |
| X8-12 | 정보 | 개정 선언 `files`가 다루는 `docs/governance/**` 밖의 `docs/research/**`, `docs/research/proposal/20261119_gen2_runbook.md` 등 | `git grep -n "python -m sim2d_gen2\|python scripts/gen2\|scripts/gen2/" -- docs ':!docs/research/logs'`가 117줄 | 역사 기록이라 의도된 것일 수 있다. 다만 `scripts/gen2` 폴더는 없어져 `python scripts/gen2/...` 명령은 호환 패키지로도 살아나지 않는다 | 러너북과 노트북 안내 문서 머리에 "Gen.3.1 이후 경로는 gen3"를 한 줄 적는다 |

## 3. 점검 1에서 7의 결과

| 점검 | 결과 | 근거 |
| :--- | :--- | :--- |
| 1. 차이 대조로 동작 보존 확인 | 확인 (예외로 X8-01) | `git diff -M c726106 a60c4db`의 123개 중 순수 이름 변경 12, 이름 변경과 내용 수정 98, 수정 10, 추가 3. 새 파일에서 `gen3`를 `gen2`로 되돌려 옛 파일과 바이트 대조(`cmp`)하니 다른 파일은 16개: 생성기 4(`MA_SLAM_GEN2_PROJECT_ROOT` 대체 4줄), `sim2d_gen3/env.py`의 `Gen2Env = Gen3Env` 별칭, `learn/trainer.py`의 `train_gen2 = train_gen3` 별칭, `sim2d_gen2/__init__.py`, 노트북 4개(생성기와 같은 1줄), `lint_names.py`, 거버넌스 시험 2, 레지스트리와 이름 규칙 2. 줄바꿈 변경은 없었다. 옛 파일에 이미 `gen3` 문자열이 있던 경우도 없었다(있었다면 되돌림 대조에 차이로 나타남). 이름 치환으로 달라진 자유 문장이 해시에 들어가는 곳 하나를 찾았다(X8-01). 시험 번호 집합은 옛 719개가 새 732개의 부분집합(4개는 `test_baselines_run_in_gen2`가 `_gen3`로 바뀐 매개변수 이름)이고 새로 늘어난 13개는 모두 `test_rename_compat.py` |
| 2. 쓰는 쪽과 읽는 쪽의 비대칭 | 확인 (정보 X8-05, X8-08) | 남은 `gen2` 문자열을 전부 토큰으로 나눠 분류했다: 형식 이름 `gen2_*_v1`, 행 키 `gen2`와 `gen2_episode`, `gen2:` 접두사, `gen2_checkpoint`/`gen2_in_memory` 종류, `gen2_eval_suite`, `gen2_notebook`, 로거 `gen2_learn.`, 노트북 파일 이름, 옛 결과 경로, 호환 코드. `options={"gen2":...}`와 `info["gen2"]`는 쓰는 곳(`env.py:497-504,552`, `protocols.py:65`, `evaluate.py:465`)과 읽는 곳(`benchmark.py`, `claims.py`, `metrics.py`, `m7_degradation.py`)이 모두 `gen2`로 일치. 속성 `gen3_map_metadata`는 쓰는 곳 `env_factory.py:143`과 읽는 곳 `evaluate.py:463`, `eval_suite.py:416`이 일치, `_gen3_*` 개인 속성과 `gen3_episode_stats`도 일치. `sys.modules` 별칭 이름(`_nbtools_gen3_eval_suite`, `sim2d_gen3_learn_eval_suite`, `sim2d_gen3_r1_reference`)은 파일마다 자기 이름만 찾는다. `SOURCE_FILES`와 `EVAL_CONDITION_SOURCE_FILES`에 적힌 경로, 코드와 문서 문자열의 경로 참조는 모두 새 경로에 실제로 있다(없는 파일 0). `RECORD_ENV_VARS`는 GEN3 이름이고 기록 항목 `record.env`는 해시 비교에 쓰이지 않는다. 쓰는 쪽만 이름이 바뀐 문자열은 `gen3_select` 라벨과 실행 이름 조각 `gen3_`(읽는 쪽 없음, X8-05) |
| 3. 옛 결과가 계속 읽히는가 | 확인 | 저장 행 690개(51개 파일, `benchmark_g0`, `benchmark_pilot_b0`, `nb_exec_v2`)를 `load_results`로 읽었다. 옛 코드와 새 코드의 행 해시 `d9f5d068e2efa9ca20d18759358d22f5`, 지문, 무결성 점검 결과, 집합별 요약이 전부 일치(깨진 줄 0, 경고 0). `row["gen2"]`에서 파생한 이동 거리와 바이트 요약은 비어 있지 않았다(22개 요약 모두 값 있음). 체크포인트 `best.pt`와 `last.pt`는 `load_policy_checkpoint`로 적재되어 가중치 해시가 옛 코드와 같았고(`7a65c9751858940fa8ed`, `7890494478d3251cbf70`) 재개 상태 `state.pt`도 적재된다(`weights_only=True`라 모듈 경로 의존 없음). `harness_setup(best.pt)`은 허용 변수 없이 `ManifestMismatchError`, `MA_SLAM_GEN2_ALLOW_MANIFEST_MISMATCH=1` 또는 `GEN3`로 성공(X8-11). 옛 계획 4개는 단위 번호와 계획 번호가 모두 일치, 단위 파일을 계산된 번호로 찾으면 46개 중 37개가 발견되고(나머지 9개는 단위 파일이 없는 계획으로 옛 코드에서도 같음) 옛 arm 사양 17개의 해시도 파일 이름의 해시와 같다. `scan_models`와 `resolve_model`도 옛 코드와 같은 결과. `MA_SLAM_GEN3_OUT`을 옛 결과 폴더로 지정하는 안내는 실제로 동작 |
| 4. 호환 패키지 깨 보기 | 확인 (X8-02, X8-03) | 임포트 순서 두 가지에서 `sim2d_gen2.env is sim2d_gen3.env`, 중첩 하위 패키지(`learn.policies`, `learn.trainer`)와 `from sim2d_gen2 import learn, env`도 같은 객체. 옛 모듈 경로가 든 피클(바이트 치환)과 별칭으로 만든 인스턴스 피클이 새 클래스로 풀린다. 없는 하위 모듈은 `ModuleNotFoundError`. `python -W error::DeprecationWarning`에서 `import sim2d_gen2`는 예상대로 실패하고 새 이름 임포트는 경고 없음. Windows `spawn` 풀에서 자식이 별칭 임포트와 별칭에서 가져온 호출 가능 객체를 실행했다. 깨진 곳: `-m` 실행(X8-02), `reload`와 `__spec__`(X8-03) |
| 5. 환경변수 처리 | 확인 (정보 X8-09) | 코드의 환경변수 읽기 전부를 열거했다(`OUTPUT_ENV`, `PROJECT_ROOT_ENV`, `OUT_ROOT_ENV`, `ALLOW_MISMATCH_ENV`, `SUITE_ENV_VARS`, `RECORD_ENV_VARS`와 지도 스위트 변수). 모두 GEN3 이름이고 옛 이름은 `sim2d_gen3` 임포트 시점의 복사로만 전달된다. 임포트 전 설정: `MA_SLAM_GEN2_OUT`이 `GEN3_OUT`으로 복사되고(옛 값 `legacy_a` 확인), 이미 있는 `GEN3_SUITE_DIR`는 덮이지 않는다. 임포트 전에 환경을 읽는 곳은 노트북 첫 셀의 프로젝트 루트뿐이고 거기는 두 이름을 모두 본다(생성기와 노트북 4개). 조용히 무시되는 경로: 임포트 뒤에 옛 이름으로 설정하는 경우(X8-09) |
| 6. 거버넌스 일관성 | 확인 (X8-04, X8-07, X8-10) | `check_generations.py`(작업 트리): 판정 통과, 오류 0, 경고 45(C3 44건과 D2 1건, 모두 기존 항목), 보는 파일 3665, 소유 분포 gen3 176. `lint_names.py`: 기본 통과(오류 0). `--all`은 옛 문서의 T2 오류가 있으나 이번 개정 파일이 아님. `lint_notebooks.py` 4개: 위반, 기존과 동일(X8-04). `tests/governance` 61개 통과(주장 일치). 레지스트리 소유 glob에 낡은 `scripts/gen2` 또는 `tests/gen2`가 없고(`code_note`만 언급), 디스크에 `scripts/gen2`, `tests/gen2` 폴더가 없다. `sim2d_gen2/`는 gen3 소유와 범위에 올라 있다. 문서 주장: "코드 98개 파일"은 참(이름 변경과 내용 수정 98), "719 이전, 732 이후"는 부분 확인(이전은 수집 719만 확인, 통과 수는 다시 돌리지 않음), "노트북 변경 67줄과 4줄"은 표현이 부정확(X8-06), "남은 gen2는 모두 인용된 키 또는 보호 형식 이름"은 대체로 참(분류 결과 위 2번), 백업 브랜치 `backup/20261119-rename-gen3` 존재 확인 |
| 7. `tests/gen3` 한 번 끝까지 | 확인 | 환경변수 `PYTHONDONTWRITEBYTECODE=1 NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1`, 인터프리터 `env_2dsimul`, `python -m pytest tests/gen3 -q -p no:cacheprovider`. 시작 전 커밋 여유 13.9 GB(기준 8 GB 이상). 결과 `732 passed, 7 warnings in 305.51s (0:05:05)`, 종료 코드 0. 시험 뒤 `git status --short`는 비어 있었고 `outputs/`에 새 파일이 없었다 |

## 4. 확인하지 못한 것

- 옛 `tests/gen2` 719개가 이전에 "통과"했는지: 이전 트리에서 `--collect-only`로 719개 수집만 확인했고 다시 돌리지 않았다(시간과 한 번에 파이썬 하나 규칙).
- 스테이징 모드 점검(`check_generations.py --staged`, `lint_notebooks.py --staged --fast`, `lint_names.py --staged`): 인덱스를 바꾸는 명령은 쓸 수 없어 돌리지 않았다. 작업 트리 모드 결과만 확인했다.
- 개정 승인(`approved_by`, `approved_on`)과 태그 `Gen.3.1`(아직 없음, 감사 통과 뒤 부여 예정)의 정당성.
- 이전 체크포인트로 에피소드를 실제로 돌리는 평가와 이전 `state.pt`로 학습을 이어 가는 일: 학습과 평가를 돌리지 말라는 규칙 때문에 하지 않았다. 적재와 `harness_setup` 단계까지만 확인했다. 노트북 13의 작은 실제 평가 시험은 `tests/gen3`에서 통과했다.
- 커밋 메시지 검사기 결과: 세 메시지에 돌렸고 출력이 없었으나 종료 코드를 직접 보지 못했다.
- 다른 운영체제(리눅스, macOS)에서의 호환 패키지, GPU 경로, 다른 파이썬 버전: 확인하지 못함. 내 실험은 Windows 10, `env_2dsimul` 인터프리터 한 대에서만 했다.
- 커밋 `c726106` 이후 `outputs/gen2/**` 안의 노트북 실행 사본(`nb_exec*`)을 새 노트북으로 다시 여는 흐름: 확인하지 못함.

## 5. 감사 부기

- 실행한 명령은 약 120회(셸, 검색, 읽기 포함). 파이썬 프로세스는 약 55회이고 한 번에 하나만 돌렸다. 한 번 시스템 `python3 -`를 표준입력 없이 잘못 호출해 멈춘 프로세스가 있었고, 프로젝트 코드를 실행하지 않은 채 곧바로 중단했다.
- 작업 폴더 `.tmp/x8_audit/`(git 무시)에 이전 커밋 추출본, 비교용 스크립트, 결과 JSON을 두었다. `outputs/`는 읽기만 했다.
- 재현에 쓴 스크립트: `.tmp/x8_audit/load_old_results.py`, `load_old_ckpt.py`, `replan_old.py`, `plan_i2.py`, `spec_hash_old.py`, `compat_attack.py`, `compat_reload.py`, `harness_old_ckpt.py`, `scan_old.py`.
