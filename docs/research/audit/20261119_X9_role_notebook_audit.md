# X9 독립 감사: 개정 Gen.3.3 역할 노트북 조립

감사일 2026-11-19. 대상은 브랜치 `2d-simul-project`의 커밋 d625756, c0fae09, d01506c(태그 Gen.3.2 위). 작업자 보고서(`docs/research/proposal/20261119_g33_notes.md`)는
증거로 쓰지 않았고 코드를 읽고 명령을 실행해 확인했다. 확인하지 못한 것은 "확인하지 못함"으로 적었다. 감사는 읽기 전용으로 했다. 쓴 곳은 이 보고서와
스크래치 `.tmp/x9_audit/`(git 무시 폴더)뿐이다.

## 1. 판정

**판정: PASS** (치명 0, 중대 0, 경미 10, 참고 8).

근거: (1) 노트북 10~13의 셀을 Gen.3.2 태그, HEAD, 역할 노트북의 Generation 3 절과 셀 단위로 대조했을 때 빠진 셀, 겹친 셀, 순서가 바뀐 셀, 바뀐 태그, 바뀐 스위치 기본값이나
임계값이 없었다. 차이는 문서에 적힌 것(머리 주석 줄 순서, 학습기 출력 뿌리 기본값, 공통 절로 합친 제목과 실행 환경 셀)뿐이다. (2) 린터 3종과 세대 검사기가 오류 0이고,
직접 만든 점검 스크립트로도 스위치 기본 False, 출력 비움, 커널, 셀 id, 절대 경로, 줄표와 한자가 모두 표준을 지켰다. (3) 실제 Jupyter 커널에서 역할 노트북 4개 복사본을 스위치를 끈 채
실행해 코드 셀 72개 오류 0(스크래치 출력 폴더와 실제 `outputs/gen3` 두 방식)이었고, `outputs/`, `logs/`, `model/`의 파일 2,291개 해시가 실행 전후 같다.
(4) 조립은 바이트까지 결정적이다. (5) `tests/governance` 108 통과 1 건너뜀, `tests/gen3` 791 통과로 주장한 숫자와 같다.

PASS의 단서는 경미 결함들이다. 사용자에게 보이는 문구와 실제 동작이 어긋나는 곳(X9-10, X9-13), 시험이 바뀐 핵심 줄을 고정하지 않는 곳(X9-12), 새 도우미
`access_result`의 가장자리 동작(X9-01에서 X9-03), 세대 검사기의 우회, 오탐, 중단(X9-07, X9-08, X9-09)이 있다. 어느 것도 현재 산출물의 올바름을 깨지 않지만
Generation 2, 1 절을 더하기 전에 고치는 편이 좋다.

결함 수: 치명 0, 중대 0, 경미 10, 참고 8.

## 2. 결함 표

재현에 쓴 스크립트는 모두 `.tmp/x9_audit/`에 있다(`ac_break.py`, `ac_dotdot.py`, `chk/test_x9_checker.py`, `chk/test_x9_checker2.py`, `fidelity.py`, `fidelity2.py`, `std_check.py` 등).

| id | 심각도 | 위치 | 재현 방법 | 영향 | 고칠 방법 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| X9-01 | 경미 | `scripts/governance/lib_results.py` 273줄(`while not d.exists(): chain.append(d); d = d.parent`) | `access_result(r"Q:\nodrive\root", "a/b.json", produce=lambda p: None, run=True)`를 15초 제한으로 실행하면 끝나지 않는다(없는 드라이브 문자라 `d.parent`가 자기 자신) | 결과 폴더가 분리된 드라이브(예: 빠진 D:)를 가리키고 생성 경로(`run=True`)를 쓰면 CPU를 쓰며 멈춘다. 지금 노트북은 `run=True`를 쓰지 않으므로 잠복 결함이다 | `d.parent == d`이면 중단하고 `OSError`를 낸다 |
| X9-02 | 경미 | 같은 파일 181줄 `_checked_relative` | `rel`을 `con`, `NUL`, `aux.txt`, `a/COM1`로 주면 통과해 장치에 쓰이고 "아무것도 저장하지 않았다" 오류로 끝난다. `LPT1.log`에 쓰는 `produce`는 280초 넘게 멈췄다(감사 스크립트가 프로세스를 제한 시간으로 끊음) | Windows 예약 장치 이름이 거부되지 않아 `produce`가 장치에 쓰거나 멈출 수 있다. root 밖 파일은 만들어지지 않았다 | Windows에서는 각 조각의 확장자를 뗀 이름이 CON, PRN, AUX, NUL, COM1~9, LPT1~9이면 `ValueError` |
| X9-03 | 경미 | 같은 파일 215~231줄 `_remove_partial`의 `elif target.exists() ... target.unlink()` | 크기 0인 `z.json`이 이미 있는 root에서 `produce`가 예외를 내면 `z.json`이 지워진다(실험 `fail4`) | 이 호출이 만들지 않은 파일(옛 0바이트 파일)을 지운다. 0바이트를 "없음"으로 보는 규칙의 부작용이다 | 호출 시작 때 대상이 있었는지 기록하고, 있었다면 지우지 않고 원래 내용(빈 파일)으로 되돌린다 |
| X9-04 | 참고 | 같은 함수 | `produce`가 기존 부모 폴더에 `sibling.tmp`를 쓰고 예외를 내면 `sibling.tmp`가 남는다. `rel="..."`(root 자신)에서 `produce`가 root에 `sib.txt`를 쓰고 실패해도 남는다 | 계약은 대상 정리만 약속하지만 지시서의 "부분 결과를 남기지 않는다"를 넓게 읽으면 어긋난다 | 문서에 "대상만 정리한다"를 명시하거나 `produce`에 임시 이름을 쓰게 한다 |
| X9-05 | 참고 | 같은 함수 | 두 스레드가 같은 `rel`로 부르고 A가 쓴 뒤 늦게 실패하면 B가 A의 파일을 `read`로 읽은 뒤 A의 정리가 그 파일을 지운다(실험 `conc2`). B가 먼저 실패하는 순서는 실험에서 재현하지 못했고(`conc`에서 B는 A의 값을 읽기만 했다) 코드 읽기로는 B의 정리가 A의 결과 파일을 지울 수 있다 | 잠금이 없어 동시 호출에서 읽은 값이 저장본이라는 보장이 깨질 수 있다. 노트북 한 개 커널에서는 일어나지 않는다 | 잠금 파일이나 임시 이름에 쓴 뒤 바꾸기. 최소한 문서에 동시 호출 비보장을 적는다 |
| X9-06 | 참고 | `_checked_relative`의 `".." in parts` | `rel`이 `.. /x`, `a/.. /x`, `.../x`이면 `..` 검사를 통과하지만 `resolve()`가 `\\?\` 접두 경로를 돌려줘 `ValueError("root 밖")`가 난다(오탐). `a/b/.. `, `...`는 root 안의 폴더로 풀려 쓰기 때 `PermissionError`가 난다. root 밖에는 아무것도 만들어지지 않았다 | 탈출은 찾지 못했다(밖 폴더 변화 0). 오류 문구가 실제 원인과 달라 헷갈릴 수 있다 | 조각의 끝 공백과 점을 먼저 거부한다 |
| X9-07 | 경미 | `scripts/governance/check_generations.py` 59~76줄 `section_owners` | 코드 울타리 안의 줄로 쓴 `## Generation 3 (Gen.3.3): 절`이 있는 마크다운 셀 뒤에서 `import train_beta`(Generation 3 모듈)를 공통 절 셀에서도, Generation 2 절 셀에서도 C1이 보고하지 않는다(우회). 반대로 Generation 3 절 안의 울타리 속 `## 예시 제목` 줄 뒤에서는 정당한 Generation 3 임포트가 "조립 모듈이 cells_*가 아닌 세대 모듈을 임포트"로 보고된다(오탐). 조립기(`lib_assembly._cell_problems`)는 울타리를 인식하는데 검사기는 인식하지 않는다 | 지금 산출물에는 울타리 속 `## `가 없어 영향이 없다. Generation 2, 1 절이 더해지면 오탐 또는 규칙 우회가 생길 수 있다 | `section_owners`에서 코드 울타리(` ``` `, `~~~`) 안의 줄을 건너뛴다. 조립기와 같은 규칙을 공유 함수로 둔다 |
| X9-08 | 경미 | `check_generations.py` 245줄 `_judge_import`의 `self.reg.owners[importer]`(199줄도 같은 형태) | 노트북에 `## Generation 9 (Gen.9.0): 절`이 있고 그 절 셀이 프로젝트 모듈을 임포트하면 `KeyError: 'gen9'`로 검사기가 죽는다 | 제목 오타 하나가 검사 전체를 중단시킨다(오류 보고 없이 트레이스백) | 레지스트리에 없는 세대 제목이면 C4 오류로 보고하고 계속한다 |
| X9-09 | 경미 | `docs/governance/GENERATIONS.md` 5절 표의 `assembly`(공통 절 셀) 행과 `_judge_import`의 assembly 분기 | 공통 절 셀에서 `from scripts.gen3 import cells_setup`을 임포트해도 C1이 보고하지 않는다. 표에는 "세대의 모듈 전부" 금지라고 적혀 있다. 또 `%run scripts/gen2/x.py`, `!python ...`, `%load_ext`는 매직이라 검사 대상이 아니다(`lg.notebook_code`가 주석 처리, 이 개정 이전부터 있던 한계) | 문서의 "공통 절은 세대 모듈을 임포트하지 못한다"는 `cells_*` 모듈에는 거짓이다. 지시된 "공통 셀은 세대 코드를 임포트하지 않는다"가 완전히 강제되지 않는다 | 공통 절 셀은 `cells_*`도 금지하거나 문서를 "cells_*만 허용"으로 고친다. 매직 줄의 `%run`, `!python` 경로를 C3 경고로 올린다 |
| X9-10 | 경미 | `scripts/gen3/cells_train.py` 30행(SECTION `outputs`)과 68~69행(절 머리말), 산출물 `notebooks/01_train.ipynb` 15행, 127~128행 | `01_train` 머리 표의 "출력"과 Generation 3 절 머리말이 "학습기의 `logs/`와 `model/`은 학습기 출력 뿌리(환경변수 `MA_SLAM_GEN3_OUT_ROOT`, 없으면 프로젝트 루트)에 쓴다"고 적었다. 기본값은 `outputs/gen3/learn`이다(같은 노트북 2소절 표와 변수 셀이 그렇게 적음) | 노트북 첫머리가 사용자를 잘못된 위치(루트의 `logs/`, `model/`)로 안내한다. 기본으로 학습하면 `outputs/gen3/learn`에 생긴다 | 두 문장과 SECTION의 `outputs`를 `outputs/gen3/learn`으로 고치고 다시 조립한다 |
| X9-11 | 경미 | `cells_train.py` 686행(`VIEW_LEARN_ROOT = nbc.output_root(ROOT) / "learn"`) | 2소절의 `TRAIN_OUT_ROOT`를 바꿔도 보기 셀은 따라가지 않는다. 실제 규모 학습(`outputs/gen3/real_scale_20261119/learn_pilot`)은 `01_train`의 보기 셀(`*/*/logs/*/status.json` 패턴)에는 보이지만 기본값 `learn`을 쓰는 `04_benchmark`, `05_mockup`의 모델 스캔은 0개다(실행 결과 "스캔한 학습 실행: 0") | 기본값 그대로 쓰면 이미 있는 실제 학습 모델이 04, 05에서 안 보인다(`TRAIN_OUT_ROOT = "real_scale_20261119/learn_pilot"`로 바꾸면 보임) | 보기 셀이 `globals().get("LEARN_ROOT")`를 쓰게 하고, 옛 학습 위치로 바꾸는 방법을 머리말에 적는다 |
| X9-12 | 경미 | `tests/gen3/test_notebook_11.py`, `test_notebook_12.py`, `test_notebook_13.py`, `test_role_notebooks.py` | 시험 11, 12는 `TRAIN_OUT_ROOT = "learn"`을 절대 경로 문자열로 바꿔 실행하므로 `(output_root(ROOT) / "learn")` 상대 이름 갈래는 어떤 시험도 실행하지 않는다. 시험 13은 `TRAIN_OUT_ROOT`를 아예 다루지 않는다. 노트북 11, 12, 13과 역할 노트북 01, 04, 05의 기본값이 같은지 확인하는 시험도 없다 | 바뀐 줄의 핵심 동작과 노트북 사이 기본값 일치가 시험으로 고정되지 않았다(이번 감사에서 커널 실행과 코드 읽기로 직접 확인함) | 기본값 `"learn"`이 모든 노트북에서 같고 `output_root/learn`으로 풀리는지 확인하는 시험을 더한다 |
| X9-13 | 경미 | 공통 개요 셀(`lib_assembly.overview_cell`)의 "켜기 전에는 계산하지 않고 파일도 쓰지 않는다"와 `cells_benchmark.py` 635, 675, 774행(`cache_dir=DIRS["cache"] if RES.rows else None`) | `04_benchmark`의 짝 비교, 열화 사다리, 목표 판정 셀은 결과 행이 있으면 스위치가 모두 꺼져 있어도 계산해 `cache/`에 저장한다(`nbtools.read_cached`). 이번 감사의 커널 실행은 `benchmark_13`에 결과가 없어 이 경로가 실행되지 않았고 코드로 확인했다. `nb10-baseline-preview`, `nb11-bench`처럼 만든 값을 저장 뒤 다시 읽지 않고 그대로 쓰는 생성 셀도 있다 | 사용자 규칙(없으면 스위치가 켜졌을 때만 생성, 저장된 파일에서 읽기)과 `RESULTS_SCHEMA.md` 7절 3, 4항을 역할 노트북의 생성 셀이 완전히 따르지 않는다. 쓰는 곳은 결과 폴더 안의 재생성 가능한 캐시다 | 개요 문구를 "스위치가 꺼져 있어도 분석 캐시는 저장될 수 있다"로 바로잡거나 캐시 쓰기 스위치를 더한다(후자는 `nbtools` 변경이라 개정이 필요) |
| X9-14 | 참고 | `docs/research/proposal/20261119_g33_notes.md` 0절, F1, F2, F3 | 보고서가 "check_generations는 통과하지 못한다"(오류 32건), "시험은 아직 없다", "헤더는 Generation 3 (Gen.3.2)", "학습기 출력 뿌리의 기본값은 바꾸지 않았다"고 적었으나 HEAD는 모두 달라졌다(검사기 오류 0, 시험 있음, Gen.3.3, 기본 `learn`) | 작업자 보고서가 HEAD보다 오래되어 읽는 사람을 오도할 수 있다 | 보고서를 HEAD 기준으로 갱신하거나 "작업 시점 기록"으로 표시한다 |
| X9-15 | 참고 | `tests/gen3/test_f5_fixes.py` 191, 232줄 변경 | 시험을 "다른 크기로" 바꿔 간헐 실패를 없앴다. 원인인 `sim2d_gen3/experiment/manifest.py` 123, 142줄의 해시 캐시 키 `(경로, 크기, mtime_ns)`는 그대로여서 같은 크기로 한 시각 눈금 안에 다시 쓴 파일은 옛 해시를 돌려줄 수 있다 | 시험이 약점을 가렸다. 계산 코드 수정 금지 조건 때문에 정당한 선택이지만 잠복 위험이 남는다 | 다음 계산 코드 개정에서 키에 내용 해시나 inode 변경 시각을 더한다 |
| X9-16 | 참고 | `docs/governance/RESULTS_SCHEMA.md` 부록 A 111~114행 | Generation 3 위치가 아직 `outputs/gen2/<묶음>/...`이다(실제는 `outputs/gen3/`로 옮겨졌음). Gen.3.3 이전부터 있던 표기 | 세대별 결과 분리를 주장하는 문서의 부록이 옛 폴더를 가리킨다 | 부록의 경로를 `outputs/gen3/`로 고친다 |
| X9-17 | 참고 | `lib_results.access_result` 문구와 보기 셀 | (a) `rel`에 `:`가 있으면 모두 거부한다(POSIX에서 정당한 이름도). (b) 결과가 없을 때 상태 객체 `message`가 "만드는 함수(produce)가 없어 읽기만 하고 만들지 않는다"여서 노트북 사용자에게 `produce`가 무엇인지 알려 주지 않고 무엇을 켜야 하는지는 `label`에만 있다. (c) 지시서는 안내 문자열과 None을 돌려준다고 했고 구현은 상태에 `message`를 붙인다 | 사용 흐름은 문제없다. 문구가 개발자 용어다 | 보기 셀 전용으로 "스위치를 켜면 만든다" 문구를 따로 둔다 |
| X9-18 | 참고 | 역할 노트북 4개의 `access_result` 호출 | 역할 노트북에서 `access_result`를 쓰는 곳은 보기 셀(읽기 전용, `run` 없음, `produce` 없음)뿐이다. 생성 셀 어느 것도 이 함수를 쓰지 않으므로 생성 갈래(`run=True`)는 단위 시험 밖에서 사용되지 않는다 | 지시서가 "가능하면"이라고 한 범위 안이다. 사용자 규칙의 생성 순서는 옛 셀의 자체 구현에 남아 있다 | Generation 2, 1 절을 더할 때 새 생성 셀부터 이 함수를 쓴다 |

## 3. 검사 1~9 결과

| 검사 | 결과 | 숫자와 근거 |
| :--- | :--- | :--- |
| 1. 셀 충실도 | 확인함(결함 없음) | 아래 3.1 표. HEAD 노트북 10~13의 모든 셀이 역할 노트북 절에 같은 순서로 있고 코드 셀 소스, 태그가 같다. 빠짐 0, 겹침 0, 순서 뒤바뀜 0, 태그 차이 0, 스위치 기본값 차이 0, 임계값 차이 0 |
| 2. 표준 준수 | 확인함 | `lint_notebooks.py` 4개 노트북 오류 0 경고 0. `lint_names.py` 오류 0 경고 0. `check_generations.py`(작업 트리, ABCDEF) 오류 0, 경고 46(C3 45, D2 1). 직접 점검: 스위치 `RUN_/START_/WATCH_/SAVE_` 전부 False(AST로 대입문 확인, 00: 3, 01: 7, 04: 5, 05: 3개), 코드 셀 출력 비어 있음, `execution_count` null, 커널 `env_2dsimul`, 셀 id 유일(52, 41, 57, 42개)과 형식 통과, 절대 경로 0, 줄표와 한자 0(노트북, 새 파이썬 파일, 변경 문서. 지시서 파일에만 규칙을 인용한 줄표 1개) |
| 3. `access_result` | 결함(X9-01~X9-06, X9-17) | root 밖 쓰기 0건(절대 경로, 드라이브 문자, `..`, 혼합 구분자, 접합 지점 junction, 끊어진 junction, 폴더인 `rel` 모두). junction 생성은 관리자 권한 없이 됨. 이미 있는 결과는 다시 만들지 않음(읽기 후 `produce` 호출 0), 읽기 실패 뒤 두 번째 호출은 기존 값을 읽음. 폴더를 `produce`가 만든 junction으로 채우고 실패한 경우에도 밖의 파일이 지워지지 않음(정리가 junction을 따라가지 않음). 지운 것: 호출 전에 있던 0바이트 파일(X9-03). 값은 항상 저장된 파일에서 `read`로 읽음 |
| 4. 검사기 변경 | 결함(X9-07~X9-09) | 셀 번호 매핑은 올바름(두 함수 모두 마크다운 셀을 포함해 `enumerate`한 같은 번호). 별칭 임포트, `from a import b`, 상수 `import_module`, `__import__`, `exec`, `runpy.run_path`, `spec_from_file_location`은 모두 보고됨. 문자열을 이어 붙인 동적 임포트는 경고(C3)만. 제목 변형(공백 둘, 탭, 앞 공백, 소문자, 번호 03 등)은 공통 절로 취급되어 더 엄격하게(오탐 쪽) 동작 |
| 5. 학습기 출력 뿌리 | 확인함, 결함(X9-10~X9-12) | 기본값 `"learn"`이 노트북 11, 12, 13과 역할 노트북 01, 04, 05에서 같고 `nbc.output_root(ROOT)/learn`으로 풀린다(커널 실행 출력으로 확인: 스크래치 출력 폴더에서는 `.tmp/x9_audit/out_scratch/learn`, 실제에서는 `outputs/gen3/learn`). 학습기에 주는 `--out-root`는 같은 `LEARN_ROOT`이고(`runner_command`, `start_runs`) 재개는 시작 기록의 `out_root`를 쓴다. `logs/`, `model/`을 프로젝트 루트에 쓰는 기본값은 노트북에 없다(`TRAIN_OUT_ROOT=None`과 학습기 직접 호출 `trainer.default_out_root`만 옛 규칙) |
| 6. 실제 커널 실행 | 확인함 | 복사본 4개를 노트북 하나씩 `exec_copy.py` 사본으로 실행. 스크래치 출력 폴더: 00 23셀 오류 0(12.1초), 01 14셀 0(30.2초), 04 20셀 0(21.3초), 05 15셀 0(15.9초). `MA_SLAM_GEN3_OUT`을 실제 `outputs/gen3`로: 00 0(11.2초), 01 0(24.9초), 04 0(22.1초), 05 0(15.0초). 합계 코드 셀 72개 오류 0. `outputs/`, `logs/`, `model/` 파일 2,291개의 크기, 수정 시각, sha256 목록이 처음, 커널 실행 뒤, 모든 시험 뒤 세 번 모두 같음(추가 0, 삭제 0, 변경 0). 실행 뒤 남은 커널, 자식 프로세스 없음 |
| 7. 결정성, 표류 | 확인함 | `build_role_notebooks.py --check` 4개 OK(종료 코드 0). 스크래치 두 곳에 두 번 조립해 4개 파일이 서로 같고 커밋본과도 같음(sha256 일치). 다른 작업 폴더와 `PYTHONHASHSEED=12345`로 한 세 번째 조립도 같음. `build_notebook_10~13.py --check` 4개 OK. 합성 루트(Generation 3, 2, 1 절)로 순서 3, 2, 1, 헤더 합치기, 겹치는 id 접두, `##` 제목과 중복 id 거부를 확인 |
| 8. 시험 | 확인함 | 시작 전 커밋 여유 11.1 GB(8 GB 이상). `tests/governance` 108 통과, 1 건너뜀(41.8초, 건너뜀은 이 환경에서 심볼릭 링크를 만들 수 없는 시험). `tests/gen3` 791 통과, 실패 0(471초, 7분 51초. 지시서의 약 5.5분보다 길었다. 다른 세션의 계산이 같이 돌고 있었다). 실패가 없어 불안정 재실행은 하지 않았다. 주장한 숫자와 같음 |
| 9. 문서 주장 | 대부분 참, 일부 거짓(X9-09, X9-13, X9-16) | 3.2 표 |

### 3.1 셀 충실도 표(노트북별)

옛 = 태그 Gen.3.2의 노트북, HEAD = 현재 노트북 10~13, 절 = 역할 노트북의 Generation 3 절(`## Generation 3 (Gen.3.3)` 아래).

| 옛 노트북 -> 역할 노트북 | 옛 셀(코드) | 절 셀(코드) | 글자까지 같은 셀(승격 제목 포함) | 옛과 다른 셀 | 절에만 있는 셀 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 10 -> 00_setup | 43 (21) | 46 (22) | 37 | 6: 제목, `## 1. 실행 환경` 마크다운, 실행 환경 코드(ROOT 블록이 공통 절로 이동, 머리 주석 두 줄 교체), 머리 주석 줄 순서만 바뀐 코드 3개(`nb10-course-arena`, `nb10-link-protocols`, `nb10-link-ladder`) | 5: 절 머리말, `### 1. 실행 환경(Generation 3 도구)`, 보기 3개(마크다운, 코드, 읽는 법) |
| 11 -> 01_train | 32 (12) | 35 (13) | 24 | 8: 제목, 실행 환경 마크다운, 실행 환경 코드, 2소절 표 행(학습기 뿌리), 변수 코드(`TRAIN_OUT_ROOT = "learn"`, `LEARN_ROOT = (nbc.output_root(ROOT) / TRAIN_OUT_ROOT).resolve() if ... else nbt.learn_out_root(ROOT)`), 읽는 법 문구, 머리 주석 `nb11-start-check`, `nb11-control` | 5 |
| 12 -> 05_mockup | 33 (13) | 36 (14) | 27 | 6: 제목, 실행 환경 마크다운, 실행 환경 코드, 2소절 표 행, 변수 코드(위와 같은 두 줄), 머리 주석 `nb12-playback-run` | 5 |
| 13 -> 04_benchmark | 48 (18) | 51 (19) | 43 | 5: 제목, 실행 환경 마크다운, 실행 환경 코드, 2소절 표 행, 변수 코드(위와 같은 두 줄) | 5 |

세부 확인:

- 옛 노트북 10~13 파일(HEAD)과 Gen.3.2의 차이는 13셀이고 전부 문서화된 것이다. 머리 주석 줄 순서만 바뀐 코드 셀 6개(노트북 10에 3, 11에 2, 12에 1), 학습기 뿌리 기본값 7셀(노트북 11의 표 행과 읽는 법 문구와 변수 코드, 12의 표 행과 변수 코드, 13의 표 행과 변수 코드). 메타데이터, 셀 id, 태그, 출력은 같다. 지시서의 "머리 주석 몇 줄과 학습기 출력 뿌리 기본값만 다르다"는 참이다.
- HEAD 노트북 10~13의 모든 셀이 같은 순서로 역할 노트북 절에 있다(뒤바뀜 0). 코드 셀 태그가 모두 같다(`nbcheck:light`, `nbcheck:heavy` 1개(00), `nbcheck:skip` 5개). 실행 환경 코드 셀에서 빠진 줄은 정확히 공통 실행 환경 셀(`COMMON_ENV_CODE`)이 가진 줄이고 그 외에 바뀐 줄은 머리 주석 세 줄뿐이다.
- 마크다운 제목 승격은 `## N.` -> `### N.`뿐이고 코드 울타리 안의 줄은 현재 없다.

### 3.2 문서 주장 판정(검사 9)

| 문서와 주장 | 판정 |
| :--- | :--- |
| `VERSIONS.md` Gen.3.3 행: 역할 노트북 셀 수 52, 41, 57, 42 | 참(직접 센 값과 같음) |
| 같은 행: `tests/gen3` 791 | 참(791 통과). "시작 때 790 통과, 반복 6회 통과"는 확인하지 못함(한 번 실행해 791 통과) |
| 같은 행: 거버넌스 108 통과 1 건너뜀 | 참 |
| 같은 행: 역할 노트북 린터 오류 0, 세대 검사기 ABCEF 오류 0 | 참(ABCDEF 오류 0, D2 경고 1) |
| 같은 행: 실제 Jupyter 커널 72셀 오류 0 | 참 |
| 같은 행: 학습기 출력 뿌리 기본값 `outputs/gen3/learn`(노트북 11, 12, 13 공통) | 참(역할 노트북 01, 04, 05도 같음). 단 01 머리말은 반대로 적었다(X9-10) |
| 같은 행: 세대 검사기가 `## Generation N` 절 셀을 그 세대 소유로 | 참. 단 울타리 처리와 알 수 없는 세대 제목이 결함(X9-07, X9-08) |
| 같은 행: 불안정 시험 2개를 결정적으로 | 시험 쪽은 참. 원인인 해시 캐시 키는 그대로(X9-15) |
| `GENERATIONS.md`: 세대 절 셀은 그 세대 규칙을 따른다, 다음 `##` 제목에서 끝 | 참(구현과 일치) |
| `GENERATIONS.md`: 공통 절 셀은 "세대의 모듈 전부" 임포트 금지 | 거짓(`cells_*` 모듈은 허용됨, X9-09) |
| `RESULTS_SCHEMA.md` 7절 3, 4항(없으면 스위치를 켰을 때만 생성, 저장된 파일에서 읽기) | 보기 셀은 참. 역할 노트북의 생성 셀 일부는 따르지 않음(X9-13, 작업자도 보고서 F4에서 밝힘) |
| `RESULTS_SCHEMA.md` 7절 5항(도우미는 Gen.3.3에서 `lib_results`에) | 참 |
| `RESULTS_SCHEMA.md` 부록 A의 Generation 3 경로 | 옛 `outputs/gen2/`(X9-16, 이 개정 이전부터) |
| `NOTEBOOK_STANDARD.md`에 더한 조립, 확인 명령, `access_result` 설명 | 참 |
| `generations/registry.json` assembly 설명, `Gen.3.3.md`의 파일 목록 | 참. 소스 해시 목록(`SOURCE_FILES`)의 파일은 수정되지 않았다(`git diff Gen.3.2..HEAD`에 `sim2d_gen3/`, `scripts/gen3/eval_suite.py` 없음) |

## 4. 확인하지 못한 것과 이유

- 심볼릭 링크: 이 환경에서 심볼릭 링크를 만들 권한이 없다(`WinError 1314`). junction(`mklink /J`)으로 같은 탈출 시나리오를 시험했고 모두 거부되었으나 심볼릭 링크는 직접 시험하지 못했다.
- `05_mockup` 보기 셀의 "재생 기록이 있는" 경로: `outputs/gen3`에 재생 기록이 없어 실제 결과로는 안내 문구 경로만 실행했다. 데이터가 있는 경로는 `tests/gen3/test_role_notebooks.py`의 합성 결과로만 실행된다(통과).
- 스위치를 켠 경로(저장, 시작, 감시, 재생, 평가 시작): 지시에 따라 실행하지 않았다. 학습과 평가를 시작하지 않았고 GPU를 쓰지 않았다(`CUDA_VISIBLE_DEVICES`는 빈 문자열). 커널 실행에서 `nvidia-smi` 질의가 있을 수 있으나 계산은 없다.
- `04_benchmark`의 분석 캐시 쓰기(X9-13)는 `benchmark_13` 폴더에 결과가 없어 실행 중에 일어나지 않았고 코드 읽기로 확인했다.
- `tests/gen3`의 "반복 6회 통과" 주장: 한 번 실행했고 실패가 없어 불안정 시험 재실행 판정은 하지 않았다.
- 노트북 안내 문구의 소요 시간(헤더 "소요 시간" 필드): 별도로 측정하지 않았다. 스위치를 끈 실행은 11~30초였다.
- Generation 2, 1 절의 실제 조립: 절 모듈이 없어 합성 절로만 조립기 동작을 확인했다.
- `check_notebook_cells.py --roles`의 실행 모드: 정적 모드(`--no-exec`)만 직접 실행했다(4개 PASS). 실행 모드는 `tests/gen3`가 다룬다.
- 시험 실행 중 다른 세션의 파이썬 프로세스가 같은 기계에서 돌고 있었다(`cc_s17_frontier_gap.py`, 다른 프로젝트). 이 감사의 프로세스가 아니며 건드리지 않았다.

## 5. 부록: 실행한 주요 점검

- 대조: `fidelity.py`(옛 대 역할 절), `fidelity2.py`(HEAD 대 역할 절, 순서와 태그), `oldhead_ws.py`(옛 대 HEAD).
- 표준: `std_check.py`, `switch_ast.py`, 린터 3종, 세대 검사기.
- `access_result`: `ac_break.py`(경로 형태 32개, junction, 빈 폴더, 실패 정리, 동시 호출, 없는 드라이브), `ac_dotdot.py`.
- 검사기: `chk/test_x9_checker.py`, `chk/test_x9_checker2.py`(합성 저장소에서 울타리, 제목 변형, 별칭, 동적 임포트, 매직, 알 수 없는 세대).
- 실제 커널: `tools/exec_copy.py` 사본으로 8회(스크래치 4, 실제 읽기 4). 해시 목록: `hashlist.py`(전, 커널 뒤, 시험 뒤).
- 조립: `build_role_notebooks.py --check`, 두 번 조립 비교, 해시 시드와 작업 폴더 변경, 합성 세대 절(`asm_general.py`).
