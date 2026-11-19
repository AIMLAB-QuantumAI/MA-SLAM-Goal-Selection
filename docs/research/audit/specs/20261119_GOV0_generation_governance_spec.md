# 작업 GOV0: 세대(Generation) 관리 규칙과 엄격한 격리 하네스 구축 (0단계)

## 배경과 사용자 결정 (2026-11-19)
노트북을 역할 6개(00~05)로 합치고 세대를 한 노트북 안에서 관리하는 구조로 간다. 사용자가 확정한 사항:
1. **노트북 구조:** 00 설정, 01 학습, 02 시각화, 03 보조(Isaac·로드맵·진단 등), 04 벤치마크, 05 목업. 각 노트북에 세대별 절이 모듈로 조립된다(예: 00 = 구세대 01 앞부분 + 06 앞부분 + 10).
2. **의장이 권한 세 가지를 모두 채택:** (a) 실행 코드는 주석 처리가 아니라 **스위치(기본 False)와 구세대 잠금**(`LEGACY_LOCK=True`와 확인 문구 없으면 실행 거부), (b) 출력은 노트북에 넣지 않고 **외부에 보관한 결과를 "저장된 결과 보기" 셀이 불러와 보여 줌**(고정 시점의 HTML 스냅샷은 `reports/`), (c) 세대별 소스는 `scripts/`에 세대별로 두되 라이브러리 패키지(`sim2d`, `sim2d_gen2`)는 제자리에 둔다. **scripts에서는 "세대별 코드 이름 규칙"만 통일**한다(기존 평평한 구세대 스크립트는 이동하지 않고 레지스트리로 소유 세대를 지정).
3. **명칭:** 공식 명칭 **Generation 1/2/3**, 비공식 **Gen 1/2/3**, 세대 개정 표기 **Gen.N.R**(예: Gen.1.0, Gen.3.2). 코드·경로 토큰은 소문자 ASCII `gen1`, `gen2`, `gen3`.
4. **세대 간 침범 금지의 엄격한 하네스와 규칙**, 그리고 세대별 수정 시 **주기적 커밋**.
5. **명칭 통일:** 세대마다 달랐던 용어를 하나의 표준 용어로 통일(용어집과 별칭표).

## 세대 정의 (공식)
| 공식 명칭 | 비공식 | 현재 노트북 | 핵심 계약 | 코드 위치 |
|---|---|---|---|---|
| Generation 1 | Gen 1 | 01~05 | 즉시 공유 통신, 타일 합성 지도(기존 `01`~`05`) | `sim2d/`(봉인 라이브러리), 평평한 `scripts/*.py` 일부 |
| Generation 2 | Gen 2 | 06~09 | transport 통신, 산업 지도(스위트 v1), 조율 규칙 | `sim2d/`(봉인), 평평한 `scripts/*.py` 일부 |
| Generation 3 | Gen 3 | 10~13 | 합성 링크, 새 환경 `Gen2Env`, ExperimentSpec, 스위트 v2 | `sim2d_gen2/`, `scripts/gen2/`, `tests/gen2/` |

**명칭 충돌(중요):** 현재 Generation 3의 코드는 "gen2"로 불린다(`sim2d_gen2`, `scripts/gen2`, `tests/gen2`, `Gen2Env`, 노트북 안의 "gen2" 문구, 문서와 로그). 이는 새 공식 번호와 충돌한다. 이 작업에서는 **이름을 바꾸지 않는다**(실제 규모 평가와 학습이 이 경로로 돌고 있고 manifest 소스 해시에 경로가 들어 있다). 대신 (1) 레지스트리와 용어집에 **"코드명 gen2 = Generation 3"** 이라고 명시하고, (2) 이름 변경 계획서를 쓴다(아래 8번, Gen.3.1 개정으로 실행, 호환 안내 모듈 `sim2d_gen2`가 `sim2d_gen3`를 재노출).

## 규칙
- 프로젝트 루트 `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`(이 폴더가 곧 git 저장소, 브랜치 `2d-simul-project`, 원격 origin). 파이썬 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe`만, `NUMBA_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, `PYTHONDONTWRITEBYTECODE=1`. 학습·GPU·노트북 실행·백그라운드 프로세스 금지.
- **봉인 소스, 기존 노트북 01~13(내용), `sim2d_gen2/**`·`scripts/gen2/**`·`tests/gen2/**`의 기존 파일을 수정하지 않는다**(지금 실제 규모 평가가 돌고 있고 재감사 X7이 이 파일들을 읽는다). **새 파일만 만든다.** 쓸 수 있는 곳: `scripts/governance/**`, `docs/governance/**`, `generations/**`(새 폴더, 레지스트리), `tests/governance/**`, `docs/research/proposal/20261119_gov0_notes.md`. **git 명령은 읽기 전용만**(`status`, `ls-files`, `diff --stat`, `log`). 커밋·태그·훅 설치(`core.hooksPath` 설정, `.git/hooks` 쓰기)는 하지 않는다(의장이 검토 뒤 한다). 메모리 커밋 여유가 작을 수 있으니 파이썬 프로세스는 한 번에 하나만, 전체 시험은 하지 않고 이 작업의 시험 파일만 돌린다.
- 한국어(코드 식별자 영어 허용), 한자·중국어 혼용과 줄표(—) 금지. 확인하지 못한 것은 "확인하지 못함". **모든 시험·점검의 결과를 같은 턴에서 확인한 뒤 보고한다.**

## 산출물과 요구 사항

### 1. 세대 레지스트리 `generations/registry.json` (+ 사람이 읽는 `docs/governance/GENERATIONS.md`)
세대마다: `id`(`gen1`..), 공식 명칭, 비공식, 상태(`frozen`/`active`), 현재 개정(`Gen.N.R`), 소유 경로 glob(코드, 평평한 구세대 스크립트 목록 명시, 노트북 셀 모듈, 시험, 문서 절), 소유가 아닌 **공유 경로**(`sim2d/`는 **봉인 공유 라이브러리**로 별도 분류: 해시 목록 보호), 허용 임포트(자기 세대 + 공유 라이브러리만), 금지 임포트(다른 세대 소유 모듈), 동결 세대의 **소유 파일 SHA-256 목록**(frozen manifest). 현재 소유 파일은 `git ls-files`와 규칙으로 도출하고(작업자가 근거를 `GENERATIONS.md`에 표로), 어느 세대에도 속하지 않는 파일은 `unowned`로 보고한다. 노트북 01~09는 Generation 1·2 소유(원본, 동결), 10~13은 Generation 3 소유. 세대 3의 경로는 "코드명 gen2"로 표기.

### 2. 검사기 `scripts/governance/check_generations.py` (읽기 전용, 종료 코드로 판정, `--staged`, `--json`)
(a) **소유 완전성:** `scripts/`, `notebooks/`, `tests/`, `docs/`의 추적 파일이 정확히 한 소유자(세대/공유/거버넌스)에 속함. 모호·미소유 보고. (b) **동결 무결성:** 동결 세대 소유 파일의 해시가 레지스트리와 같음(줄바꿈 CRLF/LF 정규화 해시 사용, 이 저장소는 autocrlf 전력이 있음). (c) **임포트 격리:** AST로 세대 N 소유 파이썬이 다른 세대 소유 모듈을 임포트하면 실패(동적 임포트 문자열 `importlib`·`__import__`·`exec` 패턴도 경고). (d) **교차 세대 변경 금지:** `--staged`/작업 트리의 변경 파일이 속한 세대 집합을 계산해 **둘 이상이면 실패**(예외: 변경 사유 선언 파일 `generations/cross_gen_exceptions.json`에 사유와 승인 표기가 있을 때만 통과). (e) **동결 세대 수정:** 동결 세대 파일이 바뀌면 실패(예외: 개정 선언 `generations/revisions/Gen.N.R.md`가 있고 변경 목록에 그 파일이 포함, 변경 사유와 사용자 승인 필드가 채워짐). (f) **공유 봉인 라이브러리 수정:** `sim2d/` 등 보호 목록 변경 시 실패(예외는 (e)와 같은 선언). (g) 보고는 위반별 파일, 규칙 번호, 고치는 방법.

### 3. 명명 규칙과 린터 `scripts/governance/lint_names.py`, `docs/governance/NAMING.md`
- 세대 개정 표기 `Gen.N.R`(정규식), 공식 문장에서 `Generation N`, 구어에서 `Gen N`. 금지 표기: `g1/g2/g3`, `구세대/신세대`(레지스트리의 역사적 별칭표에만 허용), 모호한 "gen2" 단독(코드명으로 쓸 때는 "코드명 gen2(= Generation 3)").
- **scripts 코드 이름 규칙(새 파일과 이름을 바꾸는 파일에만 적용, 구세대 평평한 스크립트는 이동·개명하지 않고 레지스트리가 소유를 지정):** 디렉터리 `scripts/gen<N>/`, 파일 `<역할>_<주제>.py`, 역할 ∈ `setup`(00), `train`(01), `visualize`(02), `aux`(03), `benchmark`(04), `mockup`(05)와 노트북 조립용 `cells_<역할>.py`, `build_<역할>.py`, 공용 `lib_<주제>.py`. 소문자 스네이크, 세대·버전 숫자를 파일명 끝에 붙이지 않는다(세대는 디렉터리가 나타낸다).
- 노트북 파일명: `NN_<역할>.ipynb`(`00_setup`, `01_train`, `02_visualize`, `03_aux`, `04_benchmark`, `05_mockup`), 노트북 안의 세대 절 제목 `## Generation N (Gen.N.R): <제목>`.
- 기존 이름과 새 이름 충돌 목록(현재 `scripts/gen2`·`tests/gen2`·`sim2d_gen2`가 Generation 3)을 표로 만들고 위반으로 세지 않는 **전환 예외 목록**을 둔다.

### 4. 용어집 `docs/governance/GLOSSARY.md` (누적 문서)
세대별로 달랐던 명칭을 조사해(노트북 01~13의 마크다운과 변수명, `docs/VERSION.md`, `docs/research/**`, `scripts/**`의 식별자를 읽기 전용으로 훑는다) **표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처**로 정리한다. 반드시 다룰 항목: 세대 명칭(구세대/신세대/gen2/v1~v3), 팀 단위(에이전트/로봇/agent/robot/N대), 통신 모형(instant, shared, component, transport, synthetic link, 속도 1/100의 여러 이름: Rate/100, rate1e4, legacy_rate100), 정보 구조(I0/I2), 지도(타일 지도, 산업 지도, 스위트 v1/v2, 외부 지도, `test_industrial_sim`/Arena 산업 OOD), 기준선(local_frontier, R0~R3, R1+AB, B0, P), 지표(D95, T_union, coverage, steps, RMST, 검열), 학습 용어(update, rollout, decision, 팀 결정 수), 실행 산출물(logs/model/outputs, run_naming). **원칙:** 새 문서·노트북·그림은 표준 용어를 쓰고 처음 나올 때 원래 이름을 괄호로 병기한다. 구세대 산출물 안의 이름은 바꾸지 않는다. **표준 용어 선택은 근거와 함께 제안이며 사용자 확정 전이므로 초안으로 표시**하고 의견이 갈리는 항목은 "결정 필요"로 모은다.

### 5. 버전·개정 기록 `docs/governance/VERSIONS.md`(append-only, 누적)와 개정 선언 형식
열: Gen.N.R, 날짜, 세대, 변경 파일 요약, 이유, 검사 결과, 태그, 승인. 개정은 **해당 세대 소유 파일만** 바꾼다. 개정 선언 템플릿 `generations/revisions/_TEMPLATE.md`. 현재 상태 기록: Gen.1.0, Gen.2.0은 동결 기록(첫 줄), Gen.3.0은 "활성, 개정 진행 중, 아직 태그 없음".

### 6. 노트북 규칙 린터 `scripts/governance/lint_notebooks.py`와 `docs/governance/NOTEBOOK_STANDARD.md`
(10~13에 이미 쓰는 규칙을 표준으로 올리는 문서) 헤더 셀 필드(제목, 역할 슬롯, 포함 세대와 개정, 입력, 출력, 선행 노트북, 소요 시간), 절 번호 규칙, 코드 셀 머리 주석 3줄, 절 끝 "결과를 읽는 법", 스위치 접두사(`RUN_`, `START_`, `WATCH_`, `SAVE_`)와 기본 False, **구세대 절의 `LEGACY_LOCK`과 확인 문구 규칙**(구세대 실행 셀은 잠금 변수가 풀려 있고 확인 문구가 맞아야만 실행되도록 하는 표준 코드 조각을 `docs/governance/NOTEBOOK_STANDARD.md`에 제공), 커널 이름, 출력 비움, **"저장된 결과 보기" 셀 표준**(결과 인덱스에서 읽어 표·그림을 보이고 없으면 안내), 노트북 파일명 규칙. 현재 노트북 01~13에 린터를 돌려 **보고만** 한다(수정하지 않음, 위반 목록은 이행 계획의 입력).

### 7. 결과 보관과 공통 요약 형식 `docs/governance/RESULTS_SCHEMA.md`와 `scripts/governance/results_index.py`
`outputs/<세대>/<역할>/<run>/`(세대 토큰은 `gen1`..`gen3`) 구조, 각 실행의 `summary.json` 공통 필드(세대·개정, 역할, run 이름, 생성 시각, 지표 이름과 값: D95, 성공률, 검열률, 지평 등 **공통 이름**, 조건 이름, 규모, 출처 파일, 소스 해시), `outputs/<세대>/index.json`(실행 목록). 구세대 결과는 **이동하지 않고** 변환기(읽기 전용 어댑터)가 기존 위치의 파일을 공통 요약으로 변환하는 계획을 문서화한다(어댑터 구현은 이 작업 범위 밖, 목록과 입력 형식 조사만: Generation 1·2의 결과 파일 형식 목록을 `docs/governance/RESULTS_SCHEMA.md` 부록으로).

### 8. 이름 변경 계획서 `docs/governance/RENAME_PLAN_gen2_to_gen3.md`
코드명 gen2 -> gen3 일괄 변경(패키지 `sim2d_gen2`, `scripts/gen2`, `tests/gen2`, 클래스 `Gen2Env`, 문서 문구) 계획: 영향 범위(파일 수, 참조 수를 읽기 전용으로 세어 표), manifest `SOURCE_FILES`·`EVAL_CONDITION_SOURCE_FILES`와 옛 체크포인트·결과 행의 처리(경로가 바뀌면 manifest 비교 방식이 달라짐), 호환 안내 모듈 설계(`sim2d_gen2`가 `sim2d_gen3`를 재노출), 시험·노트북 생성기 갱신, 실행 시점(**실제 규모 평가와 파일럿 종료 뒤, 재감사 통과 뒤 Gen.3.1 개정으로**), 위험과 되돌리는 방법. 실행하지 않는다.

### 9. 커밋·태그 정책 `docs/governance/COMMIT_POLICY.md`
- **현재 상태 조사(읽기 전용):** `git status`로 미추적·수정 파일을 세대별·소유별로 분류한 표(다른 세션의 변경으로 보이는 것: `assets/figure/04_benchmark_models/control_comparison/`, `notebooks/04_benchmark_models.ipynb`, `scripts/legacy_control_baselines.py`는 **이 작업 범위 밖**이므로 "타 작업 변경, 커밋 금지"로 분리). Generation 3 작업 전부가 아직 커밋되지 않은 위험을 명시하고 **의장이 할 첫 스냅샷 커밋의 묶음 계획**(몇 개 커밋, 각 파일 목록)을 제안한다.
- **주기:** (1) 작업 단위(작업자 완료 보고와 의장 검증)마다, (2) 세션 종료 전, (3) 구조 변경(이름 변경, 훅 활성화, 개정 시작) 직전, (4) 감사 PASS 직후(태그). 미커밋 변경이 N시간(기본 4) 또는 M개 파일(기본 30)을 넘으면 경고하는 읽기 전용 점검 `scripts/governance/checkpoint_status.py`.
- **단위:** 커밋 하나는 한 세대만(공유·거버넌스는 별도). 개정 커밋은 트레일러 `Gen: N`, `Revision: Gen.N.R`. 메시지는 기존 저장소 관례(Conventional Commits, 범위 `gen3` 등)를 읽어 맞추고 **AI·에이전트·사용자 요청·세션 등의 표현을 쓰지 않는다**(저장소 규칙). 푸시는 사용자가 요청할 때만. 위험한 구조 변경 전에는 로컬 백업 브랜치 `backup/<날짜>-<주제>`.
- **훅:** `scripts/governance/hooks/pre-commit`(검사기 `--staged`와 노트북 린터 빠른 경로), `commit-msg`(트레일러 형식). **설치 스크립트 `scripts/governance/install_hooks.py`는 `core.hooksPath` 설정을 하되 실행은 의장이 한다**(작업자는 만들기만, `--dry-run` 지원, 되돌리기 `--uninstall`). 전환기 예외(거버넌스 부트스트랩 커밋)는 `generations/cross_gen_exceptions.json`의 선언으로.

### 10. 시험 `tests/governance/test_*.py`
검사기·린터·결과 형식의 **합성 저장소 시험**(임시 폴더에 가짜 세대 구조를 만들어 위반을 일부러 만든다: 다른 세대 임포트, 동결 파일 수정, 교차 세대 변경, 미소유 파일, 이름 규칙 위반, 해시 CRLF 정규화)과 **실제 저장소 점검 결과**(현재 상태에서 검사기가 낼 보고를 시험이 아니라 보고서에 싣는다). 각 규칙마다 통과 예와 위반 예.

## 보고서 `docs/research/proposal/20261119_gov0_notes.md`와 보고
- 소유 분류 표(세대별 파일 수, 미소유 목록), 검사기를 현재 저장소에 돌린 결과(위반 목록), 노트북 린터 결과(01~13), 명명 충돌 목록, 용어집 결정 필요 항목 수, 첫 스냅샷 커밋 묶음 제안, 시험 개수와 통과, 읽기 전용 확인(변경된 기존 파일 0, `git status`), 확인하지 못한 것.
- 끝나면 간결하게 보고: 산출물 목록과 줄 수, 검사기의 현재 저장소 결과 요약, 가장 큰 위험 3가지, 의장이 결정할 항목 수.
