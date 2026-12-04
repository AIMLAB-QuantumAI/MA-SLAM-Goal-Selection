# S3 2단계 평가 완료 및 후속 보고 세션 인수인계서 (2026-12-05)

이 문서는 S3 하이브리드 통신 정책(`hybrid_rah`, 선정 후보 `H10`)의 `val_v2` 2단계 본 평가 완료, G3 판정, 대표 에피소드 재생 및 `notebooks/04_benchmark.ipynb` 최종 수치 갱신·보고를 다음 채팅 세션에서 끊김 없이 이어가기 위한 인수인계서다.

## 1. 저장소 및 복제본 현황

- **Windows 작업 저장소**: `C:\AIMLAB\projects\MA-SLAM-Goal-Selection` (브랜치 `2d-simul-project`, 최근 주요 커밋: `766c89f` S3 tune 수치 반영, `f357b36` 05 마이크로스텝 재생, `5f690e7` 05 커널 리로드 가드 및 04 12절 신설).
- **WSL2 실행 복제본**: `Ubuntu-22.04` 배포판 `/home/oldcast1e/work/MA-SLAM-Goal-Selection` (detached `766c89f`, 깨끗한 작업 트리).
- **동결 무결성**: `766c89f`와 `5f690e7` 사이에 시뮬레이터·평가 하네스·공유 정책 소스(`SOURCE_GLOBS`, `ARM_SOURCE_FILES`) 변경은 전혀 없으며 `source_problems(prereg) == []` (`arm_source_sha256: ce605b1d8783...`)가 유지된다. WSL2 복제본을 억지로 `git pull`할 필요가 없다.
- **라이브 노트북 스냅샷**: 커밋 전후의 CLEAN N9 상태와 별도로, 실행 출력이 채워진 라이브 노트북 스냅샷을 `outputs/gen3/notebook_snapshots_20261205/`(`01_train.ipynb`, `04_benchmark.ipynb`, `05_mockup.ipynb`)에 보관했다.

## 2. 이 세션에서 완료한 작업

### 2.1 05_mockup.ipynb 4.1.1 R0 에러 수정 및 인라인 재실행
- **원인 확정**: 기존에 열려 있던 VS Code 커널 세션에 예전 `sim2d_gen3.nbtools.simulate` 모듈이 캐시된 상태에서 `4.1.1 R0`을 실행할 때 `initial_final_figure` 등 신규 함수를 찾지 못하는 `AttributeError`가 발생했고, 스냅샷 실행 환경(`MPLBACKEND=Agg`)에서는 3.3절·6.2절 `plt.show()`에서 `FigureCanvasAgg` 경고가 나왔다.
- **수정 내용 (`5f690e7`)**:
  - `sim2d_gen3/nbtools/simulate.py`: `Pillow` 구버전·신버전 호환을 위해 `_build_master_palette`와 `render_episode_gif`의 `Quantize.MEDIANCUT` / `Dither.NONE` 조회를 `getattr` 가드로 보강했다.
  - `scripts/gen3/cells_mockup.py`: `nb12-env-gen3`과 `nb12-show-def`에 필수 함수 누락 시 자동 `importlib.reload(nbs)` 가드를 추가하고, `nb12-show-def` 안에 `from IPython.display import HTML, Image, Markdown, display` 명시적 임포트, `DIAGS`·`SHOW_GIFS` 방어 조회, `Image(..., format="png")` 명시를 적용했다.
- **검증 및 스냅샷**: `env_2dsimul` 인라인 백엔드로 공통+3세대 29개 셀을 실행해 오류 0건, `FigureCanvasAgg` 경고 0건, `nb12-board` 및 `study-hybrid-demo` 인라인 PNG 출력을 확인했고 `outputs/gen3/notebook_snapshots_20261205/05_mockup.ipynb`(`69.97 MB`)에 저장했다.

### 2.2 04_benchmark.ipynb 12절 신설 (1세대 5절 구성)
- **구조**: 1세대 `5. 대조군 설정 및 비교 실험`의 구성과 시각화 방식을 그대로 적용한 `12. 대조군 설정 및 통신·지도 공유 비교 실험 (S3 중심)`을 추가했고, 기존 0~8절(정책 벤치마크) 및 9~11절은 그대로 유지했다.
- **구현 위치 (`5f690e7`)**:
  - `sim2d_gen3/nbtools/studies.py`: `load_s3_comparison_bundle`, `load_s3_best_demo`, `s3_method_rows`, `s3_control_taxonomy_rows`, `s3_cmp_basic_table_rows`, `s3_cmp_condition_table_rows`, `s3_cmp_provenance_table_rows`, `s3_arm_episode_figure`(2x2), `s3_cmp_dashboard_figure`(2x2 그림 5), `s3_cmp_single_figures`(1x1 단일 차트 8종)를 추가했다(전부 읽기 전용).
  - `scripts/gen3/cells_benchmark.py`: 0.2절 목차 갱신 및 `study-s3cmp-*` 셀(`12.0` 방법론·대조군 분류표, `12.1~12.2` Track A/B 팔별 그림 1~4·GIF 카드, `12.3` 그림 5 대시보드, `12.4` 정량 비교표 3종 및 8종 단일 차트+해설)을 추가했다.
  - **자동 전환 설계**: `load_s3_comparison_bundle`은 `g3_report.json`이 없을 때(`val_v2` 열람 금지 규칙 준수) `outputs/gen3/s3_tune_20261204`의 선정 5팔(`H`, `TCP`, `DDS`, `E2E`, `CUR`, 팔당 `train_v2` 84에피소드)과 `simulate_s3_20261204`를 읽고, 평가 완료 후 `g3_report.json`과 `s3_eval_*`가 준비되면 자동으로 `val_v2` 본 평가 전 대조군·절제군(`HB`, `HR`, `HD`, `RP`, `RS`)과 `simulate_s3_eval_*`로 전환된다.
- **검증 및 스냅샷**: `tests/gen3` 159개 통과, `tests/governance` 229개 통과(2 skipped), `lint_notebooks.py` 오류 0, `lint_names.py` 오류 0·경고 0, `check_generations.py` 오류 0, `source_problems == []`를 확인했고, 52개 셀 인라인 실행 및 PNG 시각 점검을 마쳐 `outputs/gen3/notebook_snapshots_20261205/04_benchmark.ipynb`(`11.53 MB`)에 저장했다.

## 3. WSL2 S3 2단계 평가 대기열 현재 상태

- **출력 경로 (WSL2 `Ubuntu-22.04`)**: `/home/oldcast1e/maslam_out/s3_eval_20261204`
- **실행 스크립트**: `/home/oldcast1e/maslam_out/s3_eval_20261204/run_eval.sh` (`MA_SLAM_GEN3_OUT=/home/oldcast1e/maslam_out/s3_eval_20261204`, `--stage eval --max-procs 10 --min-avail-gb 2.5`)
- **진행 현황 (인계 시점 정리 완료)**:
  - `queue_state.json`: `P1(required): 31/280`, `P2: 0/35`, `P3: 0/14`, `ended: False`, `elapsed_h: 7.584`, `failed: []`.
  - 보존된 완료 단위 파일(`*/results/units/*.jsonl`): `66`개(`w24` 10개, `w5` 10개, `CUR_sg` 5개, `E2E_sg` 5개, `s3e_HB_sg_s2` 완료 + `s3e_HB_sg_s0/s1/s3/s4` 부분 완료 단위 포함).
  - 활성 프로세스: `0`개(깨끗이 정지됨). 호스트 강제 중단에 걸렸던 미완료 10개 샤드(`s3e_HB_sg_s0`, `s3e_HB_sg_s1`, `s3e_HB_sg_s3`, `s3e_HB_sg_s4`, `s3e_H_sg_s0..4`, `s3e_RS_sg_s0`)의 미완료 `"launch"` 기록은 `"launch_host_canceled"`로 구분해 `attempt=2` 차단 없이 재시작 가능하며, 원본 이력은 `queue_events_backup_20261205_0108.jsonl`에 백업돼 있다. 잔여 `run.lock`과 `.jsonl.part`도 모두 제거했다.
- **시계(`queue_start.txt`) 참고**: `queue_start.txt`에는 최초 시작 시각(`1796373626 2026-12-04 17:40:25`)이 기록돼 있다. `optional_deadline_h = 18.0`은 우선순위 3(`P3`: `HR`, `HD`) 미시작 조각에만 적용되며, 필수(`P1`: `280`개)와 `P2`(`35`개)는 마감 제한 없이 모두 끝까지 실행된다.

## 4. 다음 세션에서 이어갈 작업 순서

1. **WSL2 S3 2단계 평가 재개 및 완료 감시**:
   - 시작 전 `ps`로 살아 있는 `benchmark_s3_queue.py`/`run_benchmark.py` 프로세스가 0개인지, `run.lock`/`.part`가 없는지 확인한다.
   - `wsl.exe -d Ubuntu-22.04 -- bash /home/oldcast1e/maslam_out/s3_eval_20261204/run_eval.sh`를 백그라운드 작업(`WaitMsBeforeAsync=500`, `IsDaemon=false`, `NotificationTimeoutSeconds=1800`)으로 실행하고 30분 알림마다 읽기 전용 상태만 점검한다(PowerShell->WSL2 다중행 명령은 항상 Base64 인코딩 파이프 사용).
   - 완료 전까지 어떤 `s3_eval_20261204` `.jsonl` 결과 행도 열람하지 않는다(사전등록 1.4절).
2. **완료 확인 및 Windows 미러링**:
   - 작업 종료 후 `queue_state.json`에서 `ended == True`, `required_complete == True`, `failed_final == []`, `logs/*.err` 비어 있음과 완료 단위 수를 확인한다.
   - WSL2에서 `/mnt/c/AIMLAB/.tmp/s3_eval_20261204.tar`로 묶고 Windows `C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\gen3`에 `tar -xf`로 푼 뒤 `.tar` 임시 파일을 삭제하고 `.jsonl` 파일 수가 WSL2와 일치하는지 확인한다.
3. **G3 판정 및 결과 문서 작성**:
   - Windows에서 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe scripts/gen3/analysis/g3_decide.py judge --out-root outputs/gen3/s3_eval_20261204`를 실행해 `outputs/gen3/s3_eval_20261204/analysis/g3_report.json`을 생성한다.
   - 판정 출력과 집계 수치에 근거해 `docs/research/proposal/<YYYYMMDD>_s3_results.md` 결과 보고서를 작성한다.
4. **val_v2 대표 에피소드 마이크로스텝 재생 기록 생성 (04 12.1~12.2절용)**:
   - `outputs/gen3/simulate_s3_eval_20261205/`(신규 폴더명) 아래에 `H`, `CUR`, `TCP`, `DDS`, `E2E`, `RP`, `RS` 및 Track B(`HB`, `HR`, `HD`) 대표 에피소드(`val_v2`) 마이크로스텝 재생 기록(`manifest.json` + `playback/`)을 저장한다. `studies.load_s3_best_demo`가 `simulate_s3_eval_*`를 자동 우선 로드한다.
5. **04_benchmark.ipynb 최종 갱신 및 검증·커밋·보고**:
   - `studies.py`와 `cells_benchmark.py`에서 `val_v2` G3 결과·Track B 카드·12.4절 해설 문구를 최종 수치에 맞게 정리하고, `build_role_notebooks.py --role all`로 조립한다.
   - `MA_SLAM_PYTHON=C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe` 환경에서 pytest(`tests/gen3/`, `tests/governance/`), `lint_notebooks.py`, `lint_names.py`, `check_generations.py`, `source_problems == []`를 모두 통과한 뒤 CLEAN N9 상태로 커밋한다(원격 push·태그 금지).
   - `04_benchmark.ipynb`(필요 시 `05_mockup.ipynb`·`01_train.ipynb`)를 인라인 백엔드로 재실행해 `outputs/gen3/notebook_snapshots_<YYYYMMDD>/`에 백업하고 `notebooks/`에 라이브 스냅샷을 복원한 뒤 사용자에게 S3 2단계 G3 최종 결과를 보고한다.

## 5. 절대 제약 및 스타일 규칙

- **동결 파일 보호**: `scripts/gen3/eval_suite.py`, `scripts/gen3/run_benchmark.py`, `scripts/posttraining_frontier.py`, `env.py`, `sim2d/*.py`, `sim2d_gen3/*.py`, `sim2d_gen3/experiment/*.py`, `sim2d_gen3/share_baselines/*.py`는 절대 수정하지 않는다(`source_problems(prereg) == []` 유지). 참고로 `sim2d_gen3/nbtools/*.py`는 하위 폴더라 `sim2d_gen3/*.py`에 포함되지 않는다.
- **보류 분할 및 결과 열람 금지**: `ended == True` 전에 `s3_eval_20261204` `.jsonl` 행을 읽지 않으며, `test_id`/`test_family`/`test_external`/`test_arena`는 어떤 이유로도 실행·열람하지 않는다.
- **루트 경로 및 스크래치 규칙**: `C:\AIMLAB\` 루트에 산출물을 두지 않는다. 임시 스크립트는 현재 세션의 `scratch/` 또는 `.tmp/`만 사용한다.
- **노트북 거버넌스 및 커밋 규칙**: `tests/gen3/test_role_notebooks.py`의 `study-` 셀 규칙(머리 주석 3줄, 스위치 기본 `False`, 뒤따르는 마크다운 `**결과 해석**` 또는 `**결과 확인**`, em-dash `—`·`"읽는 법"`·절대경로 금지)을 지킨다. 커밋 메시지는 UTF-8 no-BOM, Conventional Commit 제목 `<= 72`자, `Gen: 3`, `Revision: Gen.3.7` 트레일러를 포함한다.
- **문서·응답 스타일 (`C:\AIMLAB\AGENTS.md`)**: 모든 응답과 문서는 한국어 평서문(`~다`/`~ㄴ다`)으로 작성하고, `---` 수평선과 헤더(`#`..`####`) 내부 `$`·`**` 사용을 금지한다.
