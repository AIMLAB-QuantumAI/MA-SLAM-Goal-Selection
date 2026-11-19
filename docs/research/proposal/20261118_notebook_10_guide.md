# 노트북 10 사용 안내 (`10_gen2_experiment_design.ipynb`, 2026-11-18, 작업 N0)

- 계약: `docs/research/stage1_experiment_framework_plan_20261118.md` 1~5절, 7절. 실험 설정층 사용법은 `20261118_experiment_spec_reference.md`.
- 노트북은 `scripts/gen2/build_notebook_10.py`가 결정적으로 생성한다. 셀을 고칠 때는 이 스크립트를 고치고 다시 생성한다(`--check`로 일치 확인).
- 이 노트북은 **설계 노트북**이다. 학습하지 않고 `sim2d_gen2.learn`을 임포트하지 않는다. 링크는 측정으로 보정되지 않은 표준 모형 기반 합성 링크다("실제와 비슷하게 설계한 합성 링크").

## 1. 사용 순서

1. 커널을 `MA-SLAM 2D (env_2dsimul)`로 고른다(노트북 메타데이터에 이 커널이 지정되어 있다).
2. 1절을 실행해 '판정'이 `정상`인지 본다.
3. 2절의 변수 셀에서 값을 고르고 실행한다. 요약표의 공정성 점검이 `통과`인지 본다.
4. 3~6절을 위에서부터 실행해 코스, 링크, 규약, 모듈, 공정성 결과를 확인한다. 6절 행렬 점검이 `통과`여야 한다.
5. (선택) 2절에서 `RUN_BASELINE_PREVIEW=True`로 바꾸고 7절을 실행한다. 저장본이 생기면 다음부터는 읽기만 한다.
6. 8절에서 예산 계획을 본다. 처리량은 노트북 11의 4절(`RUN_BENCH`)이 `sim2d_gen2.learn.bench`로 잰다(이 노트북은 명령을 보이기만 한다). 2026-11-19 J1a에서 이 도구로 실제 규모(16대, GPU) B0의 처리량을 한 번 쟀다(`20261119_real_scale_notes.md` 1절). 잰 값으로 예산을 정해 2절 `TRAIN`에 쓴다(저장소 행렬의 예산은 사용자가 정하기 전까지 `None`).
7. 2절에서 `SAVE_MATRIX=True`로 바꾸고 9절을 실행해 행렬과 사전등록 초안을 저장한다.
8. 초안을 검토하고 사용자가 동결한다. 동결 기록 파일은 노트북이 만들지 않는다.

## 2. 변수 표 (2절 셀)

| 변수 | 기본값 | 뜻 |
|---|---|---|
| `BASE_PRESET` | `b0_nominal` | 시작 프리셋(23개, 참조서 7절) |
| `METHOD_PRESET` | `None` | 방법만 다른 프리셋으로 덮기(`apply_preset`) |
| `METHOD` | `{}` | 슬롯별 모듈 점 표기 덮어쓰기(예: `{"method.mask_modifiers": ["voronoi_mask"]}`) |
| `TEAM` | `n_robots` 16, `spawn_mode` random | 팀 |
| `COURSE` | 학습 `train_v2`, 선택 `val_v2`, 평가 `["val_v2"]` | 코스. `test_*`는 동결 기록 필요(F10) |
| `LINK` | 학습 프로필 wifi5_office·wifi24_office, 학습 규약 e2e_message_arq·fragment_selective_repeat, 평가 조건 11개, I0 | 통신 설계와 제약 |
| `CUSTOM_CONDITIONS` | `{}` | 새 평가 조건(`link.custom_conditions`로 spec에 보존) |
| `FAIRNESS` | `capacity_ratio_warn` 2.0, `budget_rel_tol` 0.0 | 공정성 허용 오차 |
| `TRAIN` | `total_decisions` None, 시드 7·13·29·41·53, `best_val_d95_rmst` | 학습 예산 표지·시드·선택 규칙 |
| `EVAL` | 지평 1200, 지도당 시드 1, argmax | 평가 |
| `MATRIX_FACTORS` | `"stage1"` | 계약 3절 기본 17 arm 또는 요인 사전 |
| `MATRIX_MODE` | `one_at_a_time` | `one_at_a_time`, `full_factorial`, `explicit` |
| `PREVIEW_SET`, `PREVIEW_MAP_INDEX`, `PREVIEW_TEAM_SIZES`, `PREVIEW_SEED`, `GALLERY_PER_FAMILY` | `val_v2`, 0, [8, 16, 32], 0, 1 | 미리보기 |
| `BASELINE_PREVIEW` | 8대, 40결정, nominal, R0·R0b·R1·R2·R3 | 7절 동작 확인 규모 |
| `OUT_SUBDIR` | `design_10` | `MA_SLAM_GEN2_OUT` 또는 `<프로젝트>/outputs/gen2` 아래 이름 |
| `SHOW_HELDOUT_PREVIEW` | False | 보류 집합 통계만 보이기(지도 그림 없음) |
| `RUN_BASELINE_PREVIEW`, `RERUN_BASELINE_PREVIEW` | False | 7절 실행, 저장본 무시 재실행 |
| `SAVE_MATRIX`, `SAVE_OVERWRITE` | False | 9절 저장, 덮어쓰기 허용 |

## 3. 절별 산출과 실행 시간 (스크래치 점검에서 잰 값)

| 절 | 셀 | 내용 | 점검 도구에서 잰 시간 |
|---|---|---|---|
| 1 | `nb10-env` | 루트 탐색, 패키지·스레드 표, 한글 글꼴 | 약 1.1초 |
| 2 | `nb10-vars` | 변수, `SPEC`, 스위치 표 | 0.1초 미만 |
| 3 | `nb10-course-*` 6개 | 집합·가족 통계, 갤러리(지도 6장), 분포 그림, 외부 집합 한계, Arena 산업 OOD 한계(`nb10-course-arena`), 밀도 | 약 1.2초(Arena 셀이 들어가기 전 5개 셀로 잰 값) |
| 4 | `nb10-link-*` 6개 | 프로필 표, 곡선(+최대 거리 표), 연결 그래프, 규약 시나리오 2표+그림, 인코딩, 사다리+2x2 그림 | 약 2초(numba 컴파일 포함) |
| 5 | `nb10-modules` | 레지스트리 표, 조립 점검 | 0.1초 미만 |
| 6 | `nb10-fairness`, `nb10-matrix` | F1~F12, 17 arm 행렬 | 약 0.4초 |
| 7 | `nb10-baseline-preview` | 기준선 동작 확인(꺼짐 기본) | 꺼짐 0초. 켜면 4대·5결정·기준선 5개에서 약 26초(대부분 numba 컴파일), 기본 8대·40결정은 확인하지 못함 |
| 8~10 | `nb10-budget`, `nb10-save`, `nb10-next` | 예산표, 명령 미리보기, 초안, 학습기 상태 | 0.1초 미만 |

노트북은 43셀이다. 3절의 `nb10-course-arena` 셀은 Arena 산업 OOD 보조 집합 `test_arena`의 지도별 크기, 자유 비율, 해상도 근거(원본 0.1 m/칸 x 4 보수적 묶음), 16대(2절 `TEAM`) 기준 로봇 1대당 자유 면적을 학습 집합 중앙값과 나란히 보이고 한계 문구(직접 비교 불가, 검열 비율 보고, 실측 아님, 라이선스 미해결로 내부 평가용)를 함께 보인다. 카탈로그 값만 쓰며 보류 집합이므로 지도 그림은 그리지 않는다(F5에서 추가, 가벼운 셀 점검 20개 통과).

## 4. 흔한 오류

| 증상 | 원인 | 고치는 방법 |
|---|---|---|
| 1절 '확인 필요: env_2dsimul 환경이 아니다' | 다른 커널 | 커널을 `MA-SLAM 2D (env_2dsimul)`로 바꾼다 |
| `프로젝트 루트를 찾지 못했다` | 노트북을 프로젝트 밖에서 엶 | `notebooks/`에서 열거나 `MA_SLAM_GEN2_PROJECT_ROOT` 지정 |
| `SpecError: 알 수 없는 경로` | 점 표기 오타 | 메시지의 '가까운 후보'로 고친다 |
| `SpecTypeError` | 목록 필드에 문자열 하나 | `["wifi5_office"]`처럼 목록으로 |
| 3절 `suite_stats.json이 없다` 또는 지도 수가 이상함 | `MA_SLAM_LARGE_MAP_ROOT`가 v1 스위트를 가리킴(위치 출처 확인) | 그 환경변수를 지우거나 `course.suite_dir` 지정 |
| 4절 `PREVIEW_SET은 train_v2 또는 val_v2만` | 보류 집합 지정 | 미리보기는 공개 집합에서만 |
| 6절 F10 오류 | `course.eval_sets`에 `test_*` | 동결 전에는 `val_v2`만 |
| 6절 F8 오류 | 열화 강건 arm만 있고 일치 기준선 없음 | 요인에 `b0_degradation_matched` 추가 |
| 9절 `이미 있다` | 같은 `OUT_SUBDIR`에 저장본 | 새 이름을 쓰거나 `SAVE_OVERWRITE=True` |
| 9절 `행렬 공정성 점검에 오류` | 6절 빨간 행 | 먼저 고친다(오류가 있는 행렬은 저장하지 않는다) |

## 5. 노트북 11~13과의 연결

- 11(학습): `OUT_DIR/matrix.json`과 `OUT_DIR/arms/<arm>_<해시8>.json`을 읽어 arm별 학습을 시작한다(학습기 `sim2d_gen2.learn.run`, 작업 T).
- 12(시뮬레이션), 13(벤치마크): 같은 arm 파일과 학습 결과를 쓴다. 13의 판정 표는 사용자가 동결한 사전등록을 따른다(동결 전 "미동결" 표시).
- 공용 도구 `sim2d_gen2/nbtools/common.py`(루트 탐색, 환경 점검, `table`, `read_cached`, 스위치 규약, 출력 폴더, 한글 글꼴)는 11~13에서도 그대로 쓴다. 11~13 전용 그림·표 함수는 각자 새 모듈(`nbtools/train.py` 등)에 둔다.

## 6. 셀 점검 도구 (`scripts/gen2/check_notebook_cells.py`)

```
python scripts/gen2/check_notebook_cells.py notebooks/10_gen2_experiment_design.ipynb
python scripts/gen2/check_notebook_cells.py <노트북> --include-heavy --timeout 120 --json
```

- 노트북을 읽기만 한다. JSON 유효성(`nbformat.validate`), 저장된 출력 유무, 모든 코드 셀 정적 컴파일을 본 뒤, 태그 `nbcheck:light` 셀을 별도 자식 프로세스에서 순서대로 실행한다. `nbcheck:heavy`는 `--include-heavy`일 때만, 태그 없는 셀과 `nbcheck:skip`은 실행하지 않는다.
- 실행 스위치의 최상위 대입은 모두 `False`로 바꿔 실행하고, 셀마다 스위치가 모두 `False`인지 확인한다. `MPLBACKEND=Agg`, `NUMBA_CACHE_DIR`와 `MA_SLAM_GEN2_OUT`은 임시 폴더(끝나면 삭제)로 돌린다. 셀당 기본 60초 한도.
- 11~13 작성자는 코드 셀에 `nbcheck:light` 또는 `nbcheck:heavy` 태그를 붙이면 같은 도구를 쓸 수 있다.

## 7. 계약에서 바꾸거나 더한 것

| 항목 | 이유 |
|---|---|
| 커널 메타데이터를 `name: env_2dsimul`, `display_name: MA-SLAM 2D (env_2dsimul)`로 둠 | 기존 06 노트북 메타데이터는 `name: python3`, `display_name: env_2dsimul`이다. 이 컴퓨터에 등록된 커널 `env_2dsimul`의 표시 이름이 `MA-SLAM 2D (env_2dsimul)`이고, `python3` 이름은 Jupyter를 띄운 환경에 따라 다른 파이썬을 가리킬 수 있어 등록된 커널 이름을 썼다 |
| 스위치 이름 `RERUN_BASELINE_PREVIEW`, `SAVE_OVERWRITE` 추가 | 캐시 우선 원칙에서 다시 계산하는 경로와 덮어쓰기 방지를 명시하기 위해 |
| 9절에 `fairness_report.json`도 저장 | 사전등록 초안의 공정성 결과를 기계가 다시 읽을 수 있게 |
| 4절 (d) 규약 시나리오에 '링크 재전송 끔' 표 추가 | 프로필 기본(링크 재전송 7회)에서는 손실이 링크 계층에서 거의 복구되어 종단 재전송 규약의 차이가 공중 바이트와 지연에만 나타난다. 종단 재전송의 효과를 보이려면 링크 재전송을 꺼야 한다 |
| 4절 (b)에 '최대 거리 표' 추가 | 곡선만으로는 프로필별 연결 가능 거리를 읽기 어렵다 |
| 처리량 측정 명령 | (2026-11-19 F3 갱신) `sim2d_gen2.learn.bench`가 있다. 인자는 `--spec`, `--decisions`, `--robots`, `--with-update`, `--device`, `--out`이며 미리보기(`nbtools.design.bench_command`)는 `--spec`만 보인다. 실제 측정은 노트북 11의 4절이 한다 |

## 8. 규약 비교 시나리오에서 같은 값이 나오는 경우와 이유

- 손실 0에서 `hop_arq_only`와 `unreliable`은 모든 지표가 같다. 둘 다 종단 확인 응답이 없고 손실이 없어 재전송이 일어나지 않기 때문이다.
- 링크 재전송을 끄면(`max_link_retries=0`) `hop_arq_only`와 `unreliable`이 같아진다. `hop_arq_only`는 링크 계층 재전송에만 기대므로 그것이 꺼지면 복구 수단이 없다(시험 `test_protocol_scenario_without_link_arq_shows_end_to_end_retries`).
- 손실 0.3, 프로필 기본에서는 네 규약의 (전달률, 공중 바이트 비, 평균 지연) 조합이 모두 다르다(시험 `test_protocol_scenario_distinguishes_protocols`).

## 8a. 4절 2x2 분류와 8절 예산표 열

- 4절 (f) 2x2 표와 그림은 `SPEC.link`가 아니라 **spec 전체**(`SPEC`)로 분류한다. 학습 분포 모듈 `link_randomizer`의 모듈 옵션에
  프로필·규약이 있으면 그것이 실제 학습 분포다(F2 `levels.training_distribution_of`). 셀이 실제 학습 분포와 출처를 한 줄 찍는다.
- 8절 예산표에 '예산 종류'(`ppo`, `bc_plus_ppo`, `bc_only`), '예산 계산'(`train.budget_accounting`), '실제 총 환경 결정(BC 포함)'
  열이 있다. 값은 F2 `experiment.budget.effective_decisions(spec)`에서 오며 노트북이 따로 계산하지 않는다.
- 8절에 검정력 경고 박스(감사 X4b 5절의 합성 조건부 추정, 실제 검정력 보장이 아님)가 있다.

## 9. 확인하지 못한 것

- 실행 증거의 범위. 최초 작성(N0)과 F3까지의 점검은 셀 소스를 추출해 별도 프로세스에서 실행한 것이며 Jupyter 커널 실행이 아니었다. 2026-11-19 J1a에서 F5 이전 판(42셀)의 복사본 두 개(`outputs/gen2/real_scale_20261119/nb_exec/nb10_a_switches_off`, `nb10_b_preview_save`)를 실제 커널에서 실행했다(오류 셀 0, 10.9초·21.4초, 7절 기본 규모 8대·40결정 미리보기의 마스크 위반 0, `20261119_real_scale_notes.md` 1절). Arena 셀이 들어간 현재 판(43셀)은 실제 커널에서 실행하지 않았다(감사 X6-05, 의장 작업, `20261119_f6_notes.md` 5절). 그림의 시각적 렌더링(한글 글자 모양)은 확인하지 못함.
- 7절 기준선 미리보기의 기본 규모(8대, 40결정)만의 소요 시간은 따로 재지 않았다(J1a 복사본의 셀 전체 소요에 포함). 별도로 4대·5결정에서 약 26초(대부분 numba 컴파일)였다.
- `sim2d_gen2.learn.bench`는 이 노트북에서 실행하지 않는다(노트북 11 4절이 실행한다).
- 4절 연결 그래프의 로봇 배치는 배치 가능 칸에서 무작위로 고른 근사이며, `Gen2Env`의 실제 `spawn_mode=random` 배치와 같은지는 확인하지 못함.
- 프로필 파라미터 중 `carrier_ghz`, `tx_power_dbm`, `pl0_db`, `ref_dist_m`, `shadow_rho`, `micro_step_s`, `cell_size_m`은 프로필 `provenance`에 문헌/임의 분류가 없어 '분류 표기 없음'으로 표시했다. 파라미터 시트 3절의 원래 분류와 대조하지 않았다.
