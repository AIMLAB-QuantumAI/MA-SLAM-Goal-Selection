# 작업 G21: 역할 노트북 00~05 조립, 2단계 Generation 2 절 (구현 작업, 커밋은 의장)

## 배경과 사용자 지시 (2026-11-19, 연구 책임자)

- 역할 노트북 00~05에 세대별 절을 모듈로 조립한다. **1단계(Gen.3.3)에서 조립기와 Generation 3 절(00, 01, 04, 05)을 만들었다**(`docs/research/proposal/20261119_g33_notes.md`, 감사 `docs/research/audit/20261119_X9_role_notebook_audit.md`).
  이 작업은 **2단계: Generation 2 절**이다(노트북 06~09 원본이 재료). 3단계 Generation 1 절은 이 작업이 만든 라이브러리를 그대로 쓴다.
- 사용자 규칙: "outputs은 각 세대별로 분리. 노트북에서는 **상대 경로**로 각 출력물에 접근(생성이 안 된 경우 **생성, 저장, 접근**의 순서)". 동결 세대는 "예상치 못한 실행을 방지"하려고 실행 셀에 잠금과 확인 문구를 건다.
  결과는 노트북이 아니라 `outputs/gen2/`에 보관하고 "저장된 결과 보기" 셀이 불러온다. 노트북 06~09의 저장된 출력(그림·표·텍스트)이 지금까지의 기록이므로 **버리지 않고 파일로 꺼내 보관**한 뒤 불러온다.
- 반드시 먼저 읽는다: `docs/governance/NOTEBOOK_STANDARD.md`(특히 6절 동결 세대 잠금, 7절 출력 비움, 8절 저장된 결과 보기), `RESULTS_SCHEMA.md` 7절, `GENERATIONS.md` 5절(절 소유 규칙), `NAMING.md`,
  `GLOSSARY.md`, `generations/registry.json`(gen2 항목, 동결 해시 목록), `generations/naming.json`, 1단계 산출물 `scripts/assembly/*.py`, `scripts/gen3/cells_*.py`, `scripts/governance/lib_results.py`(`access_result`),
  `lib_notebook_guard.py`, `lint_notebooks.py`, `lint_names.py`, 그리고 노트북 06~09 원본(읽기만).

## 규칙 (반드시 지킨다)

- 프로젝트 루트 `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`. 파이썬 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe`만, `PYTHONDONTWRITEBYTECODE=1 NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1`. `CUDA_VISIBLE_DEVICES=-1` 금지(빈 문자열만).
  **GPU를 쓰지 않는다**. 학습·평가를 시작하지 않는다. 파이썬 프로세스는 한 번에 하나, 전체 `tests/gen3`는 시작 직전 커밋 여유가 8 GB 이상일 때만 한 번(약 5.5분) 끝까지 기다린다
  (확인: `$c=(Get-Counter '\Memory\Committed Bytes','\Memory\Commit Limit').CounterSamples; ($c[1].CookedValue-$c[0].CookedValue)/1GB`, PowerShell). `--basetemp`를 프로젝트 안에 두지 않는다.
- **git 상태를 바꾸는 명령 금지**(add, commit, reset, checkout, stash, tag, branch, restore, mv, rm). 커밋은 의장이 묶음별로 한다.
- **노트북 01~09 원본과 `notebooks/backup/`은 읽기만**(바이트 단위로 바꾸지 않는다). `outputs/`는 읽기만 하되 **딱 하나의 예외**가 있다: 원본 06~09의 저장된 출력을 꺼내 보관하는 `outputs/gen2/`(지금은 비어 있는 새 폴더, 이 세대 전용)에는
  인수 조건 7에서 추출 함수로만 쓴다(원본에서 결정적으로 다시 만들 수 있는 파생 자료다). 그 밖의 모든 점검 실행의 쓰기는 `.tmp/g21/` 아래로 보낸다(`access_result`의 root를 임시 폴더로 주거나 `MA_SLAM_GEN3_OUT`을 `.tmp/g21/out`으로 돌린다).
  기존 `outputs/gen3/`와 Generation 1·2 시기의 `outputs/<run>` 폴더 46개는 만지지 않는다. `sim2d/`, 루트 원본, Generation 1·3의 계산 코드, `assets/`도 건드리지 않는다.
- 쓸 수 있는 곳: `scripts/gen2/cells_*.py`(새 파일. 이 폴더는 Gen.3.1 이름 변경으로 비어 있다), `scripts/assembly/`, `scripts/governance/lib_legacy_cells.py`(새 파일), `scripts/governance/lib_notebook_guard.py`(함수 추가만),
  `scripts/governance/lint_names.py`(원문 보존 셀 예외, D8), `scripts/gen3/check_notebook_cells.py`(필요하면), `notebooks/00_setup.ipynb`, `01_train.ipynb`, `03_aux.ipynb`, `04_benchmark.ipynb`, `05_mockup.ipynb`(조립기가 쓴다),
  `tests/gen3/`, `tests/governance/`, 임시는 `.tmp/g21/`, 보고서는 `docs/research/proposal/20261119_g21_notes.md`. 그 밖은 읽기 전용이다.
- 한국어. 한자·중국어 혼용과 줄표(—) 금지. 확인하지 못한 것은 "확인하지 못함". 용어는 `GLOSSARY.md`를 따른다. Bash 도구 heredoc은 백슬래시를 합치므로 **파이썬 파일은 Write 도구로** 만들고 실행한다.
- 같은 턴에서 끝까지 일하고 보고한다. "백그라운드로 돌고 있다"며 턴을 끝내지 않는다.

## 의장이 정한 설계 (바꾸려면 근거와 함께 보고)

**D1. 원본이 단일 출처다.** `scripts/gen2/cells_<역할>.py`는 셀 텍스트를 복사해 넣지 않고 **조립 때 원본 노트북을 읽는다**(경로는 저장소 루트 기준 상대, 읽기만). 모듈은 원본의 `lf-normalized-v1` SHA-256을 상수로 고정하고
읽을 때 같은지 확인한다(다르면 조립 실패, 해시는 `generations/registry.json`의 gen2 `frozen_manifest`와 같은 값이어야 한다). 셀 범위는 **원본 셀 번호 구간**으로 지정한다.

**D2. 공용 라이브러리 `scripts/governance/lib_legacy_cells.py`**(표준 라이브러리만, 레지스트리 `importable_by_generations`에 추가는 의장이 한다. 세대 모듈이 임포트한다): 원본 읽기와 해시 확인, 구간 자르기, 셀 변환, 출력 추출, 보기 셀 만들기.
변환 규칙:
- 마크다운 셀: 본문을 그대로 두되 제목 수준을 내린다(원본 `# `은 굵은 한 줄 `**원본 노트북 06: <제목>**`, `## `는 `### `, `### `는 `#### `). 모든 마크다운 셀에 셀 메타데이터 태그 `legacy_original_text`를 단다(D8: 이름 린터가 옛 용어 검사에서 제외).
- 코드 셀: **원본 코드를 한 글자도 바꾸지 않는다(들여쓰기도 하지 않는다)**. 앞에 표준 머리 주석 3줄(N4)과 잠금 앞머리를 붙인다:
  ```python
  # 이 셀이 하는 일: 원본 노트북 06 셀 12의 코드(동결 세대 Generation 2). 잠금을 풀고 스위치를 켠 때만 실행된다.
  # 바꿔도 되는 값: 없음(원본 코드의 설정 변수는 아래 원본 코드 안에 있다)
  # 실행 시간 대략: 잠금 상태 0초, 해제하면 원본과 같다
  from IPython.core.error import StopExecution
  from scripts.governance.lib_notebook_guard import require_legacy_unlock
  LEGACY_LOCK = True                                                   # 동결 세대 잠금. 절 첫 셀에서 해제한다
  LEGACY_LOCK = LEGACY_LOCK and not globals().get("GEN2_UNLOCKED", False)
  if not globals().get("RUN_GEN2_SECTION", False):
      raise StopExecution                                              # 꺼짐: 아무 일 없이 이 셀을 끝낸다(오류 아님)
  require_legacy_unlock("Gen.2.1", LEGACY_LOCK, globals().get("LEGACY_CONFIRM", ""))   # 잠금이 남았거나 문구가 틀리면 LegacyLocked
  <원본 코드 그대로>
  ```
  (확인 문구의 개정 표기는 레지스트리의 gen2 `revision`을 읽어 채운다. 린터 N7은 `LEGACY_LOCK = True` 줄과 `require_legacy_unlock(` 호출이 셀에 있는지 본다. `RUN_` 문자열이 든 셀은 N7 대상이다.)
  첫 줄이 `%%`(셀 매직)인 원본 셀, `from __future__`로 시작하는 셀은 앞머리를 붙일 수 없으니 `get_ipython().run_cell_magic`/`run_cell` 문자열 방식으로 따로 처리하고 몇 개인지 보고한다.
  원본 셀의 출력과 실행 횟수는 모두 비운다(N9).
- 절 첫 셀(제어 셀): `RUN_GEN2_SECTION = False`, `GEN2_UNLOCKED = False`, `LEGACY_CONFIRM = ""` 설명과 같은 잠금 앞머리. 확인 문구 `"Gen.2.1 실행 확인"`을 그대로 적고 `GEN2_UNLOCKED = True`, `RUN_GEN2_SECTION = True`로 바꾸면 그 절의 원본 셀이 실행된다고 안내한다.
- 절 끝: `**결과를 읽는 법.**`(N5)와 "저장된 결과 보기" 셀(N10).

**D3. 저장된 출력은 파일로 꺼내 보관한다.** `lib_legacy_cells.extract_outputs(원본 경로, 목적 폴더)`는 원본 각 코드 셀의 출력을 결정적으로(타임스탬프 없음, 이름은 `cell_<셀번호 3자리>_<순번>.<확장자>`)
`png`, `html`, `txt`, `json`으로 쓰고 `index.json`(셀 번호 -> 파일 목록, 원본 해시)을 함께 쓴다. 표시할 수 없는 MIME는 `json`으로 보관하고 보기에서 "표시 형식 없음"이라고 알린다. 보관 위치(상대): `outputs/gen2/<역할>/legacy_<원본 노트북 이름>/`.
**보기 셀**은 `scripts/governance/lib_results.access_result(ROOT, "outputs/gen2/<역할>/legacy_<이름>/", produce=추출, run=EXTRACT_GEN2_OUTPUTS, read=읽기)`로 "있으면 읽고, 없으면 스위치가 켜졌을 때만 원본에서 꺼내 저장한 뒤 읽는다"를 지킨다.
`EXTRACT_GEN2_OUTPUTS = False`가 기본이다(추출은 계산이 아니라 파일 쓰기이므로 SAVE_ 접두사 규칙에 맞게 이름은 `SAVE_GEN2_OUTPUTS`로 한다). 보기는 소절 단위로 해당 원본 셀들의 보관 출력을 원본 순서로 보인다(그림은 `IPython.display.Image`, html은 `HTML`, 텍스트는 출력).
한 번에 너무 많이 보이지 않도록 `VIEW_MAX_ITEMS`(기본 20)와 `VIEW_PART`(소절 선택)를 둔다.

**D4. 역할 배분(원본 셀 번호 구간, 포함 끝)** — 이 표를 따른다(구간이 어색하면 근거와 함께 보고):

| 원본 | 셀 구간 | 역할 | 절 제목에 쓸 이름 |
| :--- | :--- | :--- | :--- |
| 06 | 0~53 (실행 환경과 학습 설정, 지도 사전 검증, 지도 비교와 공간 구조 분석) | 00_setup | 외부 지도 학습 설정과 지도 검증 |
| 06 | 54~77 (학습 준비, 백그라운드 학습, 모니터링) + 앞 구간의 설정 코드 셀(전제) | 01_train | 외부 지도 학습 실행 |
| 06 | 84~95 (탐색 메커니즘 캠페인, 다중 시드 확장, 축 E) | 03_aux | 탐색 메커니즘 캠페인과 다중 시드 |
| 06 | 78~83 (부록 A 고정 정책 평가 프로토콜) | 04_benchmark | 고정 정책 평가 프로토콜 |
| 07 | 0~51 전체 | 04_benchmark | 외부 지도 모델 통합 벤치마크 |
| 08 | 0~67 전체 | 05_mockup | 외부 지도 시뮬레이션 목업 |
| 09 | 0~109 전체 | 03_aux | 중계와 공간 합집합의 진단 |

02_visualize는 Generation 2에 해당 절이 없다(조립기는 건너뛴다).

**D5. 전제 셀.** 한 원본을 여러 역할로 나누면 뒤 구간이 앞 구간에서 정의한 변수를 쓴다. 각 구간이 쓰는 이름 중 구간 밖(같은 원본의 앞쪽 셀)에서 정의되는 것을 **정적 분석**(`ast`로 정의·사용 이름 집합)으로 찾아, 그 이름을 정의하는 앞쪽 셀(설정·환경·임포트 셀)을 **전제 셀**로 구간 앞에 같은 변환으로 넣는다.
최소 집합을 쓰고(필요 없는 셀을 모두 복사하지 않는다) 결과 표(구간, 전제 셀 번호, 근거 이름)를 보고서에 낸다. 정적 분석으로 풀지 못한 이름은 "확인하지 못함"으로 적는다.

**D6. 세대 소유.** 조립 노트북의 `## Generation 2 (Gen.2.1): <제목>` 아래 셀은 Generation 2 소유로 검사된다(Gen.3.3의 규칙). 그 셀들은 Generation 2의 코드(`scripts/` 평평한 스크립트 등)와 봉인 공유, 거버넌스 실행 보조(`lib_notebook_guard`, `lib_results`, `lib_legacy_cells`)만 부를 수 있다.
Generation 3 코드를 부르면 C1 위반이다. 원본 06~09의 임포트가 규칙에 걸리면 보고한다(원본을 고치지 않는다).

**D7. 개정.** 이 작업은 개정 Gen.2.1이다. 선언 `generations/revisions/Gen.2.1.md`와 레지스트리(gen2 `revision` = Gen.2.1, gen2 `code`에 `scripts/gen2/**`)는 의장이 이미 반영했다. 세대 절 제목과 확인 문구의 개정 번호는 레지스트리에서 읽는다(Gen.2.1).

**D8. 원문 보존 셀과 이름 린터.** 원본 마크다운에는 옛 세대 별칭(레지스트리 별칭표에 있는 것)이 많다. 원문을 바꾸지 않는 대신 `lint_names.py`가 셀 메타데이터 태그 `legacy_original_text`가 달린 마크다운 셀을 문장 규칙(T1~T4)에서 제외하게 한다(시험과 `NAMING.md` 문구 포함. 문서 수정은 하지 말고 필요한 문구를 보고서에 적는다).
역할 노트북의 나머지(우리가 쓴 안내 문구)는 규칙을 그대로 받는다.

**D9. 조립기 확장.** 1단계 조립기(`scripts/assembly/`)는 세대 절 모듈을 `scripts/gen<N>/cells_<역할>.py`에서 읽는다. 한 모듈이 한 역할에 **원본 구간 둘 이상**(예: 03_aux = 06의 84~95 + 09 전체)을 내야 하므로 모듈이 여러 소절을 하나의 절로 합쳐 내는 방식이면 충분한지,
조립기 변경이 필요한지 판단해 최소한으로 고친다. 절 순서는 Generation 3, 2, 1이다. 역할 노트북 헤더(N2)의 "포함 세대"와 입력·출력 줄이 Generation 2 절을 반영해야 한다.

## 만들 것

1. `scripts/governance/lib_legacy_cells.py`와 시험(`tests/governance/test_lib_legacy_cells.py`): 합성 노트북으로 구간 자르기, 해시 불일치 실패, 마크다운 제목 내림, 코드 셀 앞머리(원본 코드 바이트 불변, 앞머리 3줄, 잠금 동작: 꺼짐이면 StopExecution, 켜졌으나 잠김이면 LegacyLocked, 문구가 맞으면 통과),
   `%%` 셀 처리, 출력 추출의 결정성(두 번 추출해 파일 바이트까지 같음)과 MIME별 처리, 전제 셀 분석, 보기 셀 생성.
2. `scripts/gen2/cells_setup.py`, `cells_train.py`, `cells_aux.py`, `cells_benchmark.py`, `cells_mockup.py`(D1, D4). 파일 이름 규칙은 `generations/naming.json`과 `NAMING.md`.
3. 조립기 확장(D9), 역할 노트북 `00_setup`, `01_train`, `03_aux`, `04_benchmark`, `05_mockup` 재조립(Generation 3 절 + Generation 2 절).
4. `lint_names.py`의 `legacy_original_text` 예외와 시험. 점검 도구(`scripts/gen3/check_notebook_cells.py`)가 Generation 2 절 셀의 잠금 상태 실행을 점검하도록 필요한 만큼 확장.
5. 시험: `tests/gen3/test_role_notebooks.py`를 Generation 2 절까지 확장(셀 대응표: 원본 셀 번호와 역할 노트북 셀의 대응, 코드 셀 원본 바이트 불변을 원본과 직접 대조).

## 인수 조건 (모두 직접 실행해 결과를 보고)

1. 조립 결정성: `--check` 통과, 두 번 조립한 결과 바이트 동일.
2. **원본 충실도**: 06~09의 모든 코드 셀(구간에 배정된 것)에 대해 역할 노트북의 해당 셀이 앞머리를 뺀 나머지가 원본 소스와 **바이트까지 같음**을 전수 대조(셀 수 표). 배정되지 않은 원본 셀과 전제 셀로 복사된 셀을 표로 보고. 원본 노트북 파일의 해시가 작업 전후 같음.
3. 린터: 5개 역할 노트북이 `lint_notebooks.py` 전체 규칙에서 오류 0, `lint_names.py` 오류 0(원문 보존 셀 제외 규칙 적용), `check_generations.py`(작업 트리, 규칙 ABCEF) 오류 0.
4. 모든 스위치가 False, 모든 세대 2 코드 셀이 잠금 앞머리를 가짐, 출력 비움, 절대 경로 없음(원본 코드 안의 절대 경로는 원문이라 목록으로 보고만).
5. 실제 Jupyter 커널: 5개 역할 노트북의 **복사본**을 `.tmp/g21/` 아래에서 모두 잠근 채 위에서 아래로 실행해 오류 셀 0(도구 `outputs/gen3/real_scale_20261119/nb_exec_v3/tools/exec_copy.py`를 `.tmp/g21/tools/`로 복사해 쓴다). 노트북 하나씩, 끝나면 남은 커널·자식 프로세스 없음 확인.
6. 잠금 동작 실증(실제 커널, 임시 복사본): 한 절의 제어 셀에서 문구를 틀리게 하면 `LegacyLocked`, 맞게 하면 가벼운 셀(임포트·설정 셀 1~2개)이 원본처럼 실행됨. **무거운 셀(학습, 평가, 캠페인)은 실행하지 않는다.**
7. 출력 보관 실증: 먼저 `extract_outputs`를 임시 위치(`.tmp/g21/out/outputs/gen2/`)로 돌려 두 번 추출한 결과가 바이트까지 같음을 확인하고, 폴더가 없고 `SAVE_GEN2_OUTPUTS`가 꺼진 상태에서 보기 셀이 안내만 하는지(실제 커널, 임시 복사본) 확인한다.
   그다음 06~09 4개 원본에 대해 실제 위치 `outputs/gen2/<역할>/legacy_<이름>/`에 추출해(스위치를 켠 보기 셀 또는 추출 함수) 파일 수·바이트·MIME별 개수를 표로 보고하고, 보기 셀이 그 폴더를 `access_result` 상대 경로로 읽어 그림·표·텍스트를 보이는지(실제 커널, 복사본)를 확인한다.
   원본 노트북의 출력 개수(코드 셀 중 출력이 있는 셀 수와 출력 항목 수)와 추출 결과의 대응표를 낸다. 이미 있는 `outputs/gen2/` 내용은 덮어쓰지 않는다(없을 때만 만든다).
8. 시험: `tests/governance` 전체와 `tests/gen3` 전체 통과(`tests/gen3`는 마지막에 한 번, 끝까지 기다린다). 기존 시험 수(governance 126 통과 1 건너뜀, gen3 800)에서 줄지 않아야 한다.

## 보고서 `docs/research/proposal/20261119_g21_notes.md`

1. 만든 파일과 바꾼 파일(묶음별: governance, gen2, assembly, gen3).
2. 설계 결정과 변경(D1~D9에서 바꾼 것과 이유), 역할 배분 표와 셀 대응표, 전제 셀 표.
3. 인수 조건 1~8의 명령과 숫자.
4. 확인하지 못한 것, 남은 위험, Generation 1 절(3단계)에서 달라질 점.
끝나면 보고 한 문단: 만든 것, 인수 조건 통과 여부, 실행한 명령 수, 프로젝트 파일 변경이 허용 범위뿐인지(git status), 남은 자식 프로세스 없음. 마지막에 `git status --short` 결과를 묶음별로 나열한다(훅은 한 커밋에 한 세대만 허용하므로 의장이 묶음별로 나눠 커밋한다).

## 1단계(Gen.3.3, Gen.3.4)에서 배운 것 (먼저 읽는다)

- 감사 X9의 결함 표(`docs/research/audit/20261119_X9_role_notebook_audit.md`)를 읽고 같은 종류의 실수를 하지 않는다. 특히 (a) 셀 머리말과 보기 셀의 문구가 실제 기본값과 어긋나지 않게, (b) 결과를 쓰는 곳은 `access_result`의 규칙(상대 경로, 예약 이름 금지, 끝에 공백·점 금지, 있으면 읽기)을
  따르게, (c) 새 규칙에는 "옛 코드에서 실패하는" 시험을 같이, (d) 시험에서 같은 크기 파일을 짧은 시간 안에 다시 쓰지 않게(해시 캐시 때문에 간헐 실패했다).
- 세대 검사기는 `## Generation N (Gen.N.R)` 제목 아래 코드 셀을 그 세대 소유로 본다(코드 울타리 안의 줄은 제목이 아님). 공통 절 셀은 `cells_*`를 포함한 세대 모듈을 임포트하지 못한다.
- 훅은 한 커밋에 한 세대(또는 거버넌스)만 허용한다. 그래서 의장이 묶음별로 커밋한다. 이 작업이 만든 파일을 묶음별로 나열하라.
- 전체 `tests/gen3`는 약 6분, `tests/governance`는 약 40초 걸린다. 위 시험 수(gen3 800, governance 126 통과 1 건너뜀)가 이 작업의 시작 기준선이다.
