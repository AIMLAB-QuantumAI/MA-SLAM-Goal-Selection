# 작업 G12: 역할 노트북 00~05 조립, 3단계 Generation 1 절 (구현 작업, 커밋은 의장)

## 배경

- 1단계(Gen.3.3, 3.4)에서 조립기와 Generation 3 절을, 2단계(Gen.2.1)에서 Generation 2 절과 동결 세대용 공용 라이브러리를 만들었다. **이 작업은 3단계: Generation 1 절**이다(노트북 01~05 원본이 재료).
  마지막 단계이며 끝나면 역할 노트북 00~05 여섯 개가 모두 생긴다(`02_visualize`가 처음 생긴다).
- **먼저 `docs/research/audit/specs/20261119_G21_gen2_assembly_spec.md`(작업 지시서)와 `docs/research/proposal/20261119_g21_notes.md`(결과 보고서), 감사 `docs/research/audit/20261119_X10_gen2_assembly_audit.md`를 끝까지 읽고
  그 설계(D1~D9)와 규칙을 그대로 따른다.** 이 지시서는 달라지는 점만 적는다. G21 지시서의 "규칙", "의장이 정한 설계", "인수 조건", "보고서" 절은 `Generation 2`를 `Generation 1`로,
  `Gen.2.1`을 `Gen.1.2`로, `GEN2_`를 `GEN1_`로, `scripts/gen2`를 `scripts/gen1`로, `06~09`를 `01~05`로, `outputs/gen2`를 `outputs/gen1`로 바꿔 읽는다.
- 공용 라이브러리 `scripts/governance/lib_legacy_cells.py`와 게이트(`lib_notebook_guard`)는 세대와 개정이 매개변수라 그대로 쓴다. 고쳐야 하면 최소한으로 고치고 시험을 더한다(거버넌스 묶음).
  원본이 훨씬 크다(01 약 23 MB, 02 약 7 MB, 04 약 13 MB, 05 약 16 MB). 같은 원본을 여러 절 모듈이 읽으므로 읽기 캐시가 필요하다(경로와 수정 시각 키, 해시 확인은 캐시에서도 지킨다).

## 0부. 먼저 닫을 감사 결함 (Generation 1 절보다 먼저, 같은 작업에서)

Generation 2 조립의 독립 감사 X10(`docs/research/audit/20261119_X10_gen2_assembly_audit.md`, PASS)의 결함 중 3단계가 의존하는 것을 먼저 고친다. 결함 표를 읽고 아래를 구현한다.
쓸 수 있는 곳을 이 부분에 한해 넓힌다: `scripts/governance/lib_legacy_cells.py`, `lib_notebook_guard.py`, `lint_names.py`, `lint_notebooks.py`, `generations/naming.json`, `tests/governance/`. 모든 수정에는 **수정 전 코드에서 실패하는 시험**을 같이 쓴다.
기존 `outputs/gen2/`의 보관 파일과 `index.json` 형식은 호환을 유지한다(덮어쓰지 않는다. 형식을 바꾸면 안 된다).

- **P0-1 (X10-01)** 표지 줄이 어긋나면 원본 코드가 잠금 없이 실행되는 열린 쪽 실패. `require_legacy_gate()`가 현재 셀의 원본 입력(`user_ns["_ih"][-1]`)에 정확한 표지 줄이 있는지 확인해 없으면 `LegacyGuardMissing`으로 멈추게 하고,
  `lint_notebooks.py` N7에 "`require_legacy_gate(`가 있는 셀은 정확한 표지 줄을 가진다" 검사를 더한다. IPython이 없는 환경(시험)에서는 원본 입력을 얻지 못하면 이 확인을 건너뛰되 시험에서 가짜 셸로 두 경우를 모두 확인한다.
- **P0-2 (X10-04, X10-05)** 이름 린터의 `legacy_original_text` 예외가 태그 하나에만 걸려 있고, `generations/naming.json`의 `text_rule_exempt`가 `notebooks/0[1-9]_*.ipynb`라서 역할 노트북 01, 03, 04, 05가 통째로 면제된다.
  (a) 변환 때 원문 보존 마크다운 셀에 `legacy_sha:<셀 소스 sha256의 앞 16자리>` 태그를 더하고, `lint_names.py`는 두 태그가 모두 있고 해시가 현재 셀 소스와 같을 때만 문장 규칙에서 제외한다(손으로 고친 셀과 태그만 붙인 셀은 제외되지 않는다).
  (b) `text_rule_exempt`의 패턴 `notebooks/0[1-9]_*.ipynb`를 옛 원본 노트북 9개의 **정확한 파일 이름**으로 바꾼다(역할 노트북 `01_train` 등은 면제하지 않는다). 역할 노트북 6개가 면제 없이 이름 린터 오류 0인지 확인한다.
- **P0-3 (X10-06, X10-14)** 보기 셀이 색인의 `file`이 `../x`나 절대 경로여도 폴더 밖 파일을 읽는다. `render_item`, `verify_stored_outputs`가 파일 이름이 구분자 없는 하나의 이름인지, `resolve()`가 보관 폴더 아래인지 확인하게 하고,
  보기 셀이 색인의 `source_sha256`이 고정 해시와 같은지 확인해 다르면 안내만 한다.
- **P0-4 (X10-07)** 보기 셀이 원본 코드가 쓰는 `state`를 덮어쓴다. 보기 셀의 임시 이름을 `_view_`로 시작하게 하고 `state` 등 원본이 쓸 만한 흔한 이름을 쓰지 않는다. 공통 개요 셀(`lib_assembly.overview_cell`)에 "세대 절은 한 커널의 이름 공간을 공유하므로 한 번에 한 세대만 실행하고
  다른 세대 절을 실행하려면 커널을 다시 시작한다"를 적는다(조립기는 assembly 묶음이다).
- **P0-5 (X10-08)** 전제 셀 분석이 가장 이른 정의를 골라 나중 재정의(예: `MAP_ROOT`, `PPO_OPTIONS`)와 값이 다를 수 있는데 노트북 안에 경고가 없다. 전제 셀 안내 마크다운에 "나중 재정의 이름과 그 원본 셀 번호, 값이 다를 수 있음"을 분석 결과에서 자동으로 적는다.
- **P0-6 (X10-10)** (a) Generation 1 원본 01, 02에 `image/gif` 출력이 있다. `image/gif`, `image/jpeg`, `image/svg+xml`을 알맞은 확장자로 꺼내 보관하고 보기에서 `IPython.display.Image`/`SVG`로 보이게 한다. 처리하지 못하는 MIME(`application/vnd.*`, javascript 등)은 보관 파일 이름과 MIME 이름을 적은
  "표시 형식 없음" 안내로 보인다(조용히 자리 표시 글자로 바뀌지 않게). (b) `LEGACY_CONFIRM`이 세대 절마다 같은 이름이라 한 노트북의 두 동결 절이 서로의 문구를 지운다. 세대별 이름 `GEN<N>_CONFIRM`(`GEN2_CONFIRM`, `GEN1_CONFIRM`)으로 바꾼다
  (앞머리, 제어 셀, 보고서, 점검 도구, 시험). 그에 따라 **이미 조립된 Generation 2 절도 다시 조립한다**(Generation 2 절 모듈 `scripts/gen2/cells_*.py`는 바꾸지 않는다. 라이브러리가 만든다).
- **P0-7 (X10-12)** 역할 폴더 별칭이 `lib_legacy_cells.RESULT_FOLDER_ALIASES`와 `lib_results.ROLE_DIR` 두 곳이다. `lib_results.role_dir_name` 하나를 쓰게 하고 둘이 어긋나면 실패하는 시험을 더한다.
- **P0-8 (X10-13)** 변조한 입력에서 `extract_outputs`가 중간에 실패하면 쓴 파일이 남는다. 실패하면 이 호출이 만든 파일을 지우고, `VIEW_MAX_ITEMS`는 1 이상으로 제한한다.
- 고치지 않는 것: X10-02(`exec`로 게이트 우회), X10-03(표지 줄을 담은 일반 셀이 지워짐), X10-11(문구 앞뒤 공백 허용)은 한계로 두고 의장이 문서에 적는다(보고서에 한 문단으로 정리해 달라).

이 0부가 끝나야 Generation 1 절을 만든다. Generation 1 조립 결과는 0부의 수정(태그 해시, `GEN1_CONFIRM`, 보기 셀 이름, gif 처리)을 모두 쓴다.

## 달라지는 점

**개정과 이름.** 개정은 `Gen.1.2`(선언 `generations/revisions/Gen.1.2.md`와 레지스트리 gen1 `revision`은 의장이 이미 반영했다). 확인 문구 `"Gen.1.2 실행 확인"`, 제어 셀 변수 `RUN_GEN1_SECTION`, `GEN1_UNLOCKED`, `LEGACY_CONFIRM`,
표지 줄 `# ----- 원본 코드 시작: Generation 1 -----`. 절 제목 `## Generation 1 (Gen.1.2): <제목>`. 새 파일 `scripts/gen1/cells_<역할>.py`(폴더 `scripts/gen1/`은 새로 만든다. 레지스트리 gen1 `code`에 `scripts/gen1/**`가 이미 있다).
원본의 해시는 레지스트리 gen1 `frozen_manifest`(노트북 04는 Gen.1.1 개정판 해시)와 같아야 한다.

**역할 배분(원본 셀 번호 구간, 끝 포함).** 이 표를 따른다(구간이 어색하면 근거와 함께 보고):

| 원본 | 셀 구간 | 역할 | 절 제목에 쓸 이름 |
| :--- | :--- | :--- | :--- |
| 01 | 0~20 (기존 실험 안내, 환경 점검, 실행 스위치, 실험 규모, 장애·통신·보상·경로 계획법·제어기 선택, PPO 하이퍼파라미터, 지도 로딩, 에이전트 불러오기, 경로 계획법·제어 기법 미리보기) | 00_setup | 기존 2D IPPO 실험 설정 |
| 01 | 21~38 (처리 속도 벤치마크, 체크포인트 보호와 2 update 스모크, 학습 실행, 백그라운드 학습, 결과 확인, 캠페인 그리드) + 앞 구간의 설정 코드 셀(전제 셀) | 01_train | 기존 2D IPPO 학습 실행 |
| 02 | 0~56 전체 | 02_visualize | 로그 분석과 에피소드 시각화 |
| 03 | 0~6 전체 | 03_aux | Isaac Lab MAPPO 학습 런처(3D) |
| 04 | 0~140 전체 | 04_benchmark | 학습 모델 종합 비교와 대조군 비교 |
| 05 | 0~52 전체 | 05_mockup | 시뮬레이션 목업과 분산 조율 종합 확인 |

(셀 번호 구간은 원본의 제목 셀 번호에서 읽은 것이다. 구간 경계가 실제 `##` 제목과 맞는지 직접 확인하고 다르면 바로잡는다.)

**N6 문제가 되는 원본 줄.** 05 원본에 `RUN_POLICY_SCENES = True`가 있다(Generation 2의 08 셀 12와 같은 경우). 같은 방식(문자열로 싣기)으로 처리하고 보고한다. 03 원본의 `DRY_RUN=True`는 린터 대상 접두사가 아니지만
잠금을 풀었을 때의 영향을 소절 설명에 적는다. 원본의 `%`, `!` 매직 줄과 `%%` 셀 매직, `from __future__`가 있는지 **전수 조사해 개수를 보고**하고 있으면 공용 라이브러리가 지원하는 방식으로 처리한다(Generation 2에서는 0개였다).

**출력 보관.** 원본 01~05의 저장된 출력이 크다(이미지 위주). `extract_outputs`로 `outputs/gen1/<역할 폴더>/legacy_<이름>/`(역할 폴더: setup, train, visualize, auxiliary, benchmark, mockup)에 꺼낸다. 파일 수와 바이트를 표로 보고한다.
총 크기가 100 MB를 넘으면 연구실 규칙(대용량은 D: 미러)에 비추어 의장에게 보고만 하고 이전은 하지 않는다. 기존 `outputs/<run>` 폴더 46개와 `results/`, `runs/`, `logs/`, `model/`은 **만지지 않는다**(동결 원본 코드가 그 경로를 읽는다).
`outputs/gen2/`, `outputs/gen3/`도 만지지 않는다.

**점검할 위험.**
- 원본 04는 141셀이고 코드 셀 42개가 출력을 가진다. 원본 01은 23 MB다. 조립 시간과 메모리(커밋 여유 8 GB 이상일 때만 진행)를 재고 보고한다.
- 노트북 04에는 Gen.1.1 개정으로 추가된 5.1.4절 셀이 있다. 원본 바이트 그대로 옮겨졌는지 특히 대조한다.
- 전제 셀 분석: 01의 21~38 구간이 쓰는 이름을 정의하는 앞쪽 셀(환경 점검 3절, 실행 스위치 5절, 규모 7절, 설정 9~12절)을 최소로 가져온다. 이른 정의와 나중 재정의 표를 보고서에 낸다.
- 절 순서는 Generation 3, 2, 1이다. 기존 역할 노트북 00, 01, 04, 05의 Generation 3과 Generation 2 절은 **바뀌지 않아야 한다**(해당 절 셀 단위 동일 확인을 보고).

## 인수 조건 (G21과 같은 8개를 Generation 1에 적용하고 아래를 더한다)

- 인수 조건 2(원본 충실도 전수 대조)는 01~05 전체에 대해, 표 형식은 G21 보고서와 같게.
- 인수 조건 5(실제 커널 잠금 실행)는 **여섯 개 노트북 모두** 위에서 아래로, Generation 3, 2, 1 절이 한 노트북에 있는 경우(00, 01, 04, 05)에도 오류 셀 0. Generation 1 절의 게이트와 Generation 2 절의 게이트가 한 커널에서 서로 간섭하지 않는지(변환기는 세대 표지 줄마다 별도 스위치를 본다) 확인.
- 시험 기준선: `tests/gen3` 812 통과, `tests/governance` 177 통과 1 건너뜀에서 줄지 않아야 한다(의장이 이미 확인한 값. 새 시험은 더한다).
- 새 시험 규칙: 새로 만든 모든 규칙·분기에는 "수정 전 코드에서 실패하는" 시험을 같이 쓴다. 시험에서 같은 크기의 파일을 짧은 시간 안에 다시 쓰지 않는다.
- 끝에 `outputs/` 전체의 파일 목록과 해시를 `outputs/gen1/`을 뺀 부분에 대해 작업 전후로 비교해 불변을 보고한다.
- 보고서 `docs/research/proposal/20261119_g12_notes.md`.
