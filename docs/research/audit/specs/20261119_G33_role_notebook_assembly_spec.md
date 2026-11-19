# 작업 G33: 역할 노트북 00~05 조립, 1단계 Generation 3 절 (구현 작업, 커밋은 의장)

## 배경과 사용자 지시 (2026-11-19, 연구 책임자)

- 노트북 관리를 6개 역할 고정 번호로 바꾼다: `00_setup`, `01_train`, `02_visualize`, `03_aux`, `04_benchmark`, `05_mockup`. 한 역할 노트북 안에 세대별 절이
  모듈로 조립된다. 지금 노트북 10~13은 Generation 3의 설정(10), 학습(11), 모델별 시뮬레이션(12), 벤치마크(13)다.
- "각 세대별로 순차적 조립 진행". 이 작업은 **1단계: Generation 3 절만** 조립한다(이후 Generation 2, Generation 1이 순서대로 같은 조립기에 절을 더한다).
- "outputs은 각 세대별로 분리. 노트북에서는 **상대 경로**를 통해 각 출력물에 접근(생성이 안 된 경우 **생성, 저장, 접근**의 순서로 진행)".
  결과는 `outputs/gen3/`에 있다(2026-11-19에 `outputs/gen2/real_scale_20261119/`를 `outputs/gen3/real_scale_20261119/`로 옮겼다. 저장소 밖 산출물이며 이 작업에서 **읽기만** 한다).
- 이미 정해진 규칙 문서(반드시 먼저 읽는다): `docs/governance/NOTEBOOK_STANDARD.md`(헤더 N2, 절 N3, 머리 주석 N4, 결과를 읽는 법 N5, 스위치 N6, 동결 잠금 N7, 커널 N8, 출력 비움 N9,
  저장된 결과 보기 N10), `docs/governance/RESULTS_SCHEMA.md`(7절 접근 규칙), `docs/governance/NAMING.md`, `docs/governance/GENERATIONS.md`, `docs/governance/GLOSSARY.md`(용어),
  `generations/registry.json`의 `assembly` 항목(조립기는 각 세대의 `cells_<역할>.py`만 임포트할 수 있다, `import_policy=cells_only`), `generations/naming.json`.

## 규칙 (반드시 지킨다)

- 프로젝트 루트 `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`. 파이썬은 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe`만, `PYTHONDONTWRITEBYTECODE=1 NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1`.
  `CUDA_VISIBLE_DEVICES=-1` 금지(빈 문자열만). **GPU를 쓰지 않는다**(모든 실행은 CPU). 학습·평가를 시작하지 않는다. 파이썬 프로세스는 한 번에 하나, 전체 `tests/gen3`는 시작 직전 커밋 여유가
  8 GB 이상일 때만 한 번(약 5분)이며 끝날 때까지 같은 턴에서 기다린다(확인: `$c=(Get-Counter '\Memory\Committed Bytes','\Memory\Commit Limit').CounterSamples; ($c[1].CookedValue-$c[0].CookedValue)/1GB`, PowerShell).
- **git 상태를 바꾸는 명령 금지**(add, commit, reset, checkout, stash, tag, branch, restore, mv, rm 포함). 파일은 일반 도구로 만들고 고친다. 커밋은 의장이 묶음별로 한다.
- 쓸 수 있는 곳: `scripts/assembly/`, `scripts/gen3/`, `sim2d_gen3/nbtools/`(필요할 때만, 시험과 함께), `tests/gen3/`, `tests/governance/`, `scripts/governance/lib_results.py`, `notebooks/00_setup.ipynb`,
  `01_train.ipynb`, `04_benchmark.ipynb`, `05_mockup.ipynb`(조립기가 쓴다), 노트북 10~13, 임시는 `.tmp/g33/`, 보고서는 `docs/research/proposal/20261119_g33_notes.md`. 그 밖은 읽기 전용이다.
  특히 **`outputs/`는 읽기만**(새 파일을 만들지 않는다. 점검 실행의 출력은 `.tmp/g33/` 아래로), `sim2d/`와 루트 원본, Generation 1·2 파일, 노트북 01~09, `assets/`는 건드리지 않는다.
- **계산 코드를 바꾸지 않는다**: `sim2d_gen3/`의 환경·링크·전송·기준선·학습기·실험 소스는 수정 금지. 특히 `sim2d_gen3/experiment/manifest.py`의 `SOURCE_FILES`와 `EVAL_CONDITION_SOURCE_FILES`에
  들어 있는 파일은 내용을 바꾸면 소스 해시가 달라지므로 건드리지 않는다. `nbtools/`는 노트북 도구라서 고칠 수 있지만 그 목록에 들어 있지 않은지 먼저 확인한다.
- 한국어. 한자·중국어 혼용과 줄표(—) 금지. 확인하지 못한 것은 "확인하지 못함". 노트북 안의 용어는 `GLOSSARY.md`를 따른다(Generation 3은 "Generation 3" 또는 코드의 `gen3`로 쓰고, 레지스트리 별칭표에 있는 옛 별칭은 쓰지 않는다).
- Bash 도구에서 heredoc으로 파이썬을 쓸 때 백슬래시가 합쳐지는 환경 문제가 있다. 파이썬 파일은 Write 도구로 만들고 실행한다.
- 같은 턴에서 끝까지 일하고 보고한다. "백그라운드로 돌고 있다"며 턴을 끝내지 않는다.

## 만들 것

### 1. 절 모듈 `scripts/gen3/cells_<역할>.py` 4개

노트북 10(설정) -> `cells_setup.py`, 11(학습) -> `cells_train.py`, 13(벤치마크) -> `cells_benchmark.py`, 12(시뮬레이션) -> `cells_mockup.py`.
지금 `scripts/gen3/build_notebook_1x.py`에 셀 정의가 들어 있다(`md()`/`code()`가 `CELLS`를 채우는 방식, 태그 `nbcheck:light`/`nbcheck:skip`). 셀 정의를 절 모듈로 옮기고 생성기는 그 모듈을
쓰는 **얇은 래퍼**로 남긴다(`build_notebook_1x.py --check`와 `tests/gen3/test_notebook_1x.py`가 계속 통과해야 한다). 노트북 10~13의 동작은 바꾸지 않는다. 표준에 빠진 머리 주석 3줄만 채울 수 있고,
그때 바뀐 셀을 보고서에 적는다. 모듈 인터페이스:

```python
SECTION = {"generation": 3, "title": "<절 제목>", "inputs": [...], "outputs": [...], "prerequisites": [...], "duration": "<스위치 꺼짐/켜짐>"}
def cells() -> list:   # [{"cell_type": "markdown"|"code", "id": "<안정적 id>", "source": "<문자열>", "tags": [..]}, ...]
```
세대 개정 번호(`Gen.3.3`)는 모듈에 적지 않고 조립기가 `generations/registry.json`의 `owners.gen3.revision`에서 읽는다(절 제목 `## Generation 3 (Gen.3.3): <제목>`).

### 2. 조립기 `scripts/assembly/`

- `roles.py`(역할 표: 번호, 이름, 한국어 제목, 헤더의 입력·출력·선행 노트북·소요 시간 기본값), `lib_assembly.py`(셀 구조, 헤더 만들기, 절 합치기, 결정적 `nbformat` 쓰기),
  `build_role_notebooks.py`(`--role setup|train|visualize|aux|benchmark|mockup|all`, `--check`(쓰지 않고 같은지만), `--out-dir`). 파일 이름 규칙은 `generations/naming.json`의 `script_file_regex`와 `NAMING.md`를 따른다.
- 입력: 각 세대의 `scripts/gen<N>/cells_<역할>.py`(있는 세대만). 이 작업에서는 gen3만 있고, 조립기는 gen1·gen2 절이 나중에 더해져도 그대로 동작하게 짠다(절 순서 Generation 3, 2, 1, `NOTEBOOK_STANDARD.md` 3절).
  **조립기는 `cells_*.py`만 임포트한다**(`check_generations.py`의 C1 규칙이 확인한다). 절 모듈은 importlib로 경로를 주어 불러오되 레지스트리 규칙에 걸리는 동적 임포트 경고가 늘면 보고한다.
- 산출물: `notebooks/00_setup.ipynb`, `01_train.ipynb`, `04_benchmark.ipynb`, `05_mockup.ipynb`. (`02_visualize`, `03_aux`는 Generation 3에 해당 절이 없어 만들지 않는다. 조립기는 절이 하나도 없는 역할을 건너뛰고 알린다.)
- 노트북 구조: 헤더 셀(N2: `# 00. 설정`처럼 제목과 필드 표 `역할 슬롯, 포함 세대, 입력, 출력, 선행 노트북, 소요 시간`), 공통 절 `## 0. 개요와 실행 안내`, `## 1. 실행 환경`(루트 찾기, 스레드 설정, 커널 확인, 환경변수 안내. 모든 세대 절이 같이 쓰는 `ROOT`와
  `sys.path` 설정. 절대 경로 금지, 상대 경로만), 이어서 세대 절 `## Generation 3 (Gen.3.3): <제목>`. 기존 노트북 10~13의 `## N. 제목`은 세대 절 안의 `### N. 제목`으로 내리고 중복되는 개요·실행 환경 절은 공통 절로 합친다.
  모든 코드 셀에 머리 주석 3줄(N4), 코드 셀이 있는 절의 끝에 `**결과를 읽는 법.**`(N5), 스위치 접두사 `RUN_`/`START_`/`WATCH_`/`SAVE_`는 기본 False(N6), 커널 `env_2dsimul`(N8), 출력과 실행 횟수 비움(N9),
  각 세대 절에 "저장된 결과 보기" 셀(N10). 셀 id는 안정적이어야 한다(역할과 세대와 절 모듈의 id를 합친다).
- **결정적**이어야 한다: 같은 입력이면 바이트까지 같은 `.ipynb`(`nbformat` 직렬화, 개행 LF). `--check`는 다르면 종료 코드 1.
- 셀 태그 `nbcheck:light`/`nbcheck:skip`을 그대로 옮긴다. `scripts/gen3/check_notebook_cells.py`(점검 도구)가 역할 노트북 4개도 같은 방식으로 점검하도록 확장한다(기존 10~13 점검은 계속 동작).

### 3. 결과 접근 도우미(거버넌스 라이브러리, 세대 코드가 임포트해도 되는 모듈)

`scripts/governance/lib_results.py`에 함수 하나를 더한다(표준 라이브러리만, 기존 함수는 바꾸지 않는다). 사용자 규칙 "상대 경로, 있으면 읽고 없으면 생성, 저장, 접근":

```python
def access_result(root, rel, *, produce=None, run=False, read=None, label=""):
    """root 아래 상대 경로 rel의 결과에 접근한다.
    1. rel이 절대 경로이거나 '..'를 포함하거나 드라이브 문자가 있으면 ValueError.
    2. root/rel이 이미 있고 비어 있지 않으면 read(경로)로 읽어 돌려준다(계산하지 않는다).
    3. 없으면: run이 참이고 produce가 있으면 produce(경로)로 만들어 저장하게 하고(폴더는 이 함수가 만든다) 저장된 파일을 read(경로)로 다시 읽어 돌려준다.
       produce가 예외를 내면 부분 결과 폴더를 남기지 않는다(임시 이름에 쓴 뒤 바꾸거나, 실패 시 지운다. 이미 있던 폴더는 지우지 않는다).
    4. 없고 run이 거짓이면 아무것도 만들지 않고 안내 문자열(무엇을 켜면 되는지, label 포함)과 None을 돌려준다(예외 없음).
    돌려주는 값: (값 또는 None, 상태) 상태는 "read", "generated", "missing"."""
```
`tests/governance/`에 시험(경계: 절대 경로, `..`, 빈 폴더, 생성 실패 정리, run 꺼짐, 이미 있는 값은 produce를 부르지 않음, 쓰기 위치는 root 안뿐)을 추가한다. 역할 노트북의 Generation 3 "저장된 결과 보기"와 생성 셀은 가능하면 이 함수를 쓴다.
Generation 3의 결과 구조(`outputs/gen3/<묶음>/design_*, learn_*, benchmark_*, playback_*`와 `nbtools`의 기존 캐시 우선 읽기)는 **바꾸지 않는다**. 보기 셀은 기존 `nbtools` 읽기 함수를 쓰고, 없으면 안내만 한다.
옮긴 실제 결과 `outputs/gen3/real_scale_20261119/`가 있는 상태와 없는 상태(빈 임시 루트) 둘 다에서 보기 셀이 동작함을 확인한다(`MA_SLAM_GEN3_OUT`으로 돌려서, 읽기만).

### 4. 시험

- `tests/gen3/test_role_notebooks.py`: 조립 결정성(두 번 조립해 같음), `--check` 동작, 역할 노트북 4개가 `lint_notebooks.py` 전체 규칙에서 오류 0, 모든 코드 셀이 컴파일되고 스위치가 모두 False이며 출력이 비어 있고 커널이 `env_2dsimul`,
  절 순서와 헤더 필드, 절대 경로(`C:\\`, `D:\\`, `/Users/`) 없음, 셀 id 유일, 노트북 10~13과 같은 셀 코드가 역할 노트북에 빠짐없이 있는지(원본 셀 수와 대응표).
- 조립기와 `lib_results.access_result` 단위 시험, 점검 도구 확장 시험. 기존 `tests/gen3` 734개와 `tests/governance` 61개는 계속 통과해야 한다.

## 인수 조건 (모두 직접 실행해 결과를 보고)

1. `python scripts/assembly/build_role_notebooks.py --check`가 통과하고 두 번 조립한 결과가 바이트까지 같다.
2. `python scripts/governance/lint_notebooks.py notebooks/00_setup.ipynb notebooks/01_train.ipynb notebooks/04_benchmark.ipynb notebooks/05_mockup.ipynb`(전체 규칙)가 오류 0.
   `python scripts/governance/lint_names.py`(새 파일 이름)와 `python scripts/governance/check_generations.py`(작업 트리)가 오류 0.
3. 노트북 10~13 `--check`가 계속 통과하고, 바뀐 것은 빠진 머리 주석 줄뿐이다(보고서에 목록).
4. `tests/gen3` 전체와 `tests/governance` 전체가 통과한다(전체 `tests/gen3`는 마지막에 한 번, 끝까지 기다린다).
5. **실제 Jupyter 커널 실행**: 역할 노트북 4개의 **복사본**(`.tmp/g33/` 아래)을 실제 커널(`env_2dsimul`)에서 스위치를 모두 끈 채 위에서 아래로 실행해 오류 셀 0을 확인한다. 도구는 J1c·J1d가 쓴
   `outputs/gen3/real_scale_20261119/nb_exec_v3/tools/exec_copy.py`와 `show_cells.py`(읽기만, 사본을 `.tmp/g33/tools/`로 복사해 쓴다). 한 번에 노트북 하나, 끝나면 남은 커널·자식 프로세스가 없는지 확인한다.
   `outputs/`에는 아무것도 쓰지 않는다(`MA_SLAM_GEN3_OUT`을 `.tmp/g33/out`으로 돌린다). 실제 결과가 있는 보기 경로는 `MA_SLAM_GEN3_OUT`을 `outputs/gen3`로 두고 읽기만 확인한다.
6. 출력 접근 규칙 점검: 역할 노트북 코드에서 결과를 쓰는 셀이 모두 (a) 프로젝트 루트 기준 상대 경로, (b) 있으면 읽기, (c) 없으면 스위치가 켜졌을 때만 생성·저장 후 저장된 파일에서 읽기, (d) 꺼졌으면 안내만 하는 형태인지
   셀 단위 표로 보고한다(해당하지 않는 셀은 이유).

## 보고서 `docs/research/proposal/20261119_g33_notes.md`

1. 만든 파일과 바꾼 파일 목록(묶음별: assembly, gen3, governance).
2. 설계 결정과 이유(공통 절로 합친 셀, 세대 절로 내린 셀, 대응표).
3. 인수 조건 1~6의 실행 명령과 결과(숫자).
4. 노트북 10~13에서 바뀐 셀(머리 주석 보충)과 그 이유.
5. 확인하지 못한 것, 남은 위험, 다음 단계(Generation 2 절을 더할 때 조립기에서 바꿔야 할 것).
끝나면 보고 한 문단: 만든 것, 인수 조건 통과 여부, 실행한 명령 수, 프로젝트 파일 변경이 허용 범위뿐인지(git status로 확인), 남은 자식 프로세스 없음.
