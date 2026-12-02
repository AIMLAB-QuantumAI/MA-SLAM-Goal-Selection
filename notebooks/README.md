# notebooks

## 현재 구조 (2026-12-02, Gen.1.3, Gen.2.2, Gen.3.7)

이 폴더에는 **역할 노트북 여섯 개만** 둔다. 각 노트북은 Generation 3, 2, 1의 절을 차례로 담은 조립 산출물이다(손으로 고치지 않고 `scripts/assembly/build_role_notebooks.py`로 다시 만든다).

| 노트북 | 역할 | 절을 가져온 옛 노트북 |
|---|---|---|
| `00_setup.ipynb` | 설정과 실험 설계 | Generation 3 설계(옛 10), Generation 2의 06 앞부분, Generation 1의 01 앞부분 |
| `01_train.ipynb` | 학습 | Generation 3 학습(옛 11), 06의 학습 부분, 01의 학습 부분 |
| `02_visualize.ipynb` | 시각화 | Generation 1의 02 |
| `03_aux.ipynb` | 보조 실험 | Generation 3 실제 통신 스택 재생(새 절, Gen.3.7), 06의 캠페인과 09(Generation 2), 03(Generation 1) |
| `04_benchmark.ipynb` | 벤치마크 | Generation 3 벤치마크(옛 13), 06의 평가 프로토콜과 07, 04 |
| `05_mockup.ipynb` | 목업 | Generation 3 시뮬레이션(옛 12), 08, 05 |

통신 규약 연구(P1, S1, S2, S3)를 위해 Gen.3.7에서 Generation 3 절에 새 절을 더했다(옛 노트북에 없는 셀, 셀 id에 `-gen3-study-`).
`00_setup` 6절(기존 지도 공유 방법 기준선 다섯 종)과 7절(Linux WSL2 복제본 실행 안내), `04_benchmark` 9절(P1·S1 결과)과 10절(S2 조정과 G2 판정),
`05_mockup` 6절(S3 하이브리드 시연 자리), `03_aux`의 Generation 3 절(실제 통신 스택 재생)이다. 모두 저장된 결과를 읽거나 계획만 보이며 시뮬레이션을 실행하지 않는다.

옛 노트북 01~13은 [`backup/`](backup/)에 그대로 있다(동결 원본 01~09는 내용 불변, 10~13은 `scripts/gen3/build_notebook_1x.py`가 만드는 생성본). 동결 세대의 코드 셀은 역할 노트북에서 기본으로 잠겨 있고,
저장돼 있던 출력은 `outputs/gen1/`, `outputs/gen2/`에 파일로 꺼내 두어 "저장된 결과 보기" 셀이 읽는다. 규칙은 `docs/governance/NOTEBOOK_STANDARD.md`다.

아래 내용은 옛 노트북 체계(`backup/`)의 설명이다.

## 현재 IoT-J 연구 진입점 (2026-11-03)

현재 새 지도 학습은 `06_train_external_maps.ipynb`의 목차를 따라 진행한다. 커널은 `MA-SLAM 2D (env_2dsimul)`이다. 순서는 **실행 환경 및 학습 설정 → 지도 데이터 사전 검증 → 지도 비교 및 공간 구조 분석 → 학습 실행 준비 → 백그라운드 학습 실행 → 학습 모니터링 및 실행 재연결**이다. 준비·시작·관찰 옵션은 각 섹션 코드 상단에서 바꾼다. 배포 기본값은 False지만 사용자가 실행·저장한 파일에는 True가 남을 수 있으므로, 실행 중인 학습에 다시 시작 명령을 보내지 않는다.

2026-11-04 모니터 깜빡임과 프로세스 종료 관측 경로를 수정했다. 커널 재시작 후 「학습 실행 준비」에서 기본 지정된 새 준비본의 READY를 확인하고 「백그라운드 학습 실행」으로 진행한다. 이전 71-update 실행을 정확히 이어 학습하는 기능은 제공하지 않는다. [수정·복구 안내](../docs/research/proposal/20261104_restart_and_monitor_fix.md)를 따른다.

01번은 기존 타일 지도 학습, 02번은 보관 모델 분석, 06번은 4/16/64대 합성 외부 지도 학습을 담당한다. 기존/새 지도 비교, 지도군 갤러리·mask·보관 초기 상태는 「지도 비교 및 공간 구조 분석」에 있다. 부록 A는 확장 실험·진단 도구이며 주 학습 절차와 변수 구성이 다르다. 실행 방법과 재연결은 [섹션별 실행 안내](../docs/research/proposal/20261103_external_training_visual_guide.md), 확증 연구 계획은 [연구계획](../docs/plans/2026-11-03-iotj-next-research-plan.md)을 따른다.

아래 01–05 설명은 기존 실험 체계다. 01번의 저장된 `DRY_RUN` 값은 False이므로 전체 실행을 기본 안전 경로로 취급하지 않는다. 현재 새 지도 학습은 06, 후속 분석은 07·08을 사용한다. 기존 성분·작업 환경 진단 노트북은 `09_component_task_environments.ipynb`다.

### 06 이후 새 지도 결과 분석

`07_benchmark_models.ipynb`는 04의 모델 대장·학습 곡선·동일 조건 성능 비교 역할을, `08_simul_mockup.ipynb`는 05의 대표 장면·경로·에이전트 행동 진단 역할을 맡는다. 두 노트북의 기본 대상은 `runs/active_exploration/iotj_training/20261104_003150_e6ab2b82d7e2`다. 학습 중에는 기록과 준비 상태를 조회하고, 평가·재생 스위치는 기본 False로 둔다. 체크포인트가 없을 때 과거 모델을 자동 선택하지 않는다.

새 지도 manifest와 component/transport 조건을 그대로 보존해야 하므로 기존 04·05의 기본 타일 지도 명령으로 대체하지 않는다. 검증 지도와 최종 test/OOD를 분리하며, 실제 평가·재생 검증 범위는 [후속 연구 계획](../docs/research/proposal/20261104_posttraining_research_plan.md)과 [통합 작업 기록](../docs/research/logs/TASK-157_posttraining-research-integration_20261104-011100+0900.md)을 따른다. 논문별 적용 아이디어와 미구현 확장은 [원문 검토 행렬](../docs/research/proposal/20261104_primary_paper_extension_matrix.md)에 정리한다.

학습·분석용 Jupyter 노트북 모음. 스크립트를 직접 고치지 않고 **서브프로세스로 실행**하며, 학습 로그를 셀 출력에
실시간으로 표시하는 동시에 `runs/active_exploration/notebook_logs/`에 파일로 저장한다.

## 노트북 목록과 실행 순서

| 순서 | 파일 | 용도 | 실행하는 것 | 기본 `DRY_RUN` |
|---|---|---|---|---|
| 1 | `01_train_2d_ippo.ipynb` | 기존 2D 시뮬 IPPO 학습 관리 — 현재 IoT-J는 06번 사용 | 루트 `train.py`(직접, 또는 `scripts/run_campaign.py` 경유) | 현재 저장값 **False** |
| 2 | `02_analyze_visualize.ipynb` | 로그 분석(`analysis_outputs/`), 에피소드 시각화(`visualizations/`), 다축 그리드 비교(`results/compare_episodes/`), 보관된 모델 목록(`model/`) | `analyze_logs.py`, `visualize_episode.py`, `scripts/compare_episodes.py` | False |
| 3 | `03_launch_isaac_mappo.ipynb` | Isaac Lab MAPPO(3D) 학습 런처 | `isaac_marl/scripts/train.py` | **True** |
| 4 | `04_benchmark_models.ipynb` | 학습한 모든 모델의 대장(모델 카드 누적 기록)과 같은 규모 모델끼리의 공통 벤치마크 비교(성공률·스텝·교착·고장 히트맵, 기준 모델 대비 짝지은 차이, 순위표 → `outputs/benchmark/`) | `scripts/model_benchmark.py`, 빠진 평가만 `scripts/compare_episodes.py`(CPU, 가장 낮은 우선순위) | 스위치 `RUN_MISSING_BENCHMARKS` 기본 False |

1 → 2 순서로 쓴다. 3은 독립적이며 로봇 USD(`LOCOBOT_USD`, `STRETCH_USD`)가 준비되기 전에는 실행하지 않는다.
`DRY_RUN = True`이면 명령과 로그 경로만 출력하고 아무것도 실행하지 않는다.
02는 모델 **하나**를 깊게 보고(`MODEL_LABEL`), 04는 여러 모델을 **나란히** 본다. 새 모델을 보관하면 04의 2.3절로 스냅샷을 만들고
2.4절 초안을 3절에 카드로 붙인 뒤, 5.2절로 빠진 벤치마크를 채운다. 04의 실행 스위치는 `DRY_RUN`이 아니라
`RUN_MISSING_BENCHMARKS`이고 기본값 `False`가 안전한 쪽이다. 평가를 동시에 몇 개 돌릴지는 `BENCH_WORKERS`(기본 1, 평가 하나가
CPU 스레드 2개)로 정한다.

**모델별 자료 저장 구조(02·04 공통)**: 모든 run은 `run_naming.py`가 정하는 이름 하나를 갖고 `logs/<이름>/`·`model/<이름>/`·
`outputs/<이름>/`가 같은 이름을 쓴다. 노트북은 모델 폴더에 있는 자료를 먼저 쓰고, 없을 때만 만들어 그 폴더에 저장한다.

| 폴더 | 내용 | 누가 쓰나 |
|---|---|---|
| `model/<이름>/` | 보관된 체크포인트, `config.json`, `manifest.json` | 큐·`archive_run.py`만(노트북은 읽기만) |
| `logs/<이름>/` | `train.log`, `stdout.log`, 04가 그 모델로 돌린 재생·평가 로그 `nb04_*.log` | 학습, 04 |
| `outputs/<이름>/` | 02의 분석(`training/`, `episode*/`, `agents*/`) — 재생 결과 `episode*/`는 02와 04가 함께 쓴다 | 02, 04 |
| `outputs/<이름>/benchmark/` | 04의 모델별 자료: `model_info.json`(학습 요약, 원본이 바뀔 때만 다시 계산), `snapshot_<종류>_s<시드>.png`(초기화/종료), `episodes.jsonl`(벤치마크 기록, `results/compare_episodes/`와 양방향 동기화), `card.md`(카드 초안) | 04 |
| `outputs/benchmark/` | 여러 모델을 함께 보는 표·그림 | 04 |

기존 공유 체크포인트 학습은 01번의 두 경로를 사용한다. 현재 IoT-J의 격리 준비와 제한된 4대 CPU 점검은 06번에서 관리한다. 01번에는 12절(설정 하나로 런 한 번)과
14절(JSON 그리드로 여러 런을 순서대로). 둘 다 같은 `checkpoints/best_*.pth`/`last_*.pth` 고정 경로를 쓰는
`train.py`를 실행하므로, **동시에 두 경로를 켜 두지 않는다** — 쓰지 않는 쪽의 학습-시작 함수 호출 줄(각각
`nb.start_training(...)`, `camp.run_grid(...)`) 한 줄만 주석 처리하면 된다.

### 01번의 구성 — 학습은 노트북이, 부가 코드는 `scripts/`가

01번은 **설정과 실행 관리**만 맡는다. 반복되는 코드(지도·에이전트 그리기, 설정 검증, 서브프로세스 실행)는 모두
[`scripts/`](../scripts/README.md)에 있고 노트북은 그것을 불러다 쓴다. 각 코드 셀 맨 위에는 무엇을 하는 셀인지,
어떤 값을 바꿔도 되는지가 주석으로 적혀 있다. 현재 저장된 `DRY_RUN`은 False이므로 전체 실행 시 학습이 시작될 수 있다.
**셀 6~9는 서로 독립**이다(셀 5까지만 실행해 두면 원하는 것만 골라 돌릴 수 있다).

| 절 | 내용 | 바꾸는 값 |
|---|---|---|
| 1 | 환경 점검: 커널 파이썬·패키지, GPU 여유(4 GiB 미만이면 경고), `train.py` 임포트, 기존 `checkpoints/`·`runs/` | — |
| 2 | 실행 스위치: `DRY_RUN`, `RUN_BENCH`, `RUN_SMOKE` | 세 스위치 |
| 3 | 실험 규모: `SCALE_PRESET`(`legacy_4/16/64/128`, `large_4/16/64/128`, `resilient_128`; `legacy`·`large` 시리즈별 비교표와 차이 비교표가 노트북에 있다) 또는 에이전트 수 `NUM_AGENTS`(1~128), `MAP_TILES`, 관측 방식 | 에이전트 수, 지도 크기 |
| 4 | 장애 주입·통신·보상 프리셋, **경로 계획법**(`GLOBAL_PLANNER`, `LOCAL_PLANNER`)과 **제어 기법**(`CONTROLLER`), 안전 필터 | 이름 문자열 |
| 5 | PPO 하이퍼파라미터와 설정 확정(`TrainSettings.validate()`가 잘못된 값·메모리 초과를 실행 전에 알려 준다) | 학습 횟수 등 |
| 6 | **지도 로딩**: 지도를 만들어 그린다(벽, 타일 경계, 통로) | `MAP_SEED` |
| 7 | **에이전트 불러오기**: 코드에서 정한 수만큼 배치해 그린다. 에이전트마다 색이 다르고 번호가 표시된다. 시작 위치 규칙(`SPAWN_MODE`)도 여기에 적혀 있다 | `AGENT_SEED`, 표시 옵션 |
| 8 | 경로 계획법 미리보기: 고른 전역 계획기로 실제 지도 위 경로를 그린다 | `PREVIEW_AGENT` |
| 9 | 제어 기법 미리보기: 고른 제어기의 계단 응답을 그린다(오버슈트·정착 시간) | `PREVIEW_TARGET` |
| 10 | 처리 속도 벤치마크(4/16/64/128대), `RUN_BENCH = True`일 때만 실행 | `BENCH_AGENTS` |
| 11 | 체크포인트 보호와 2 update 스모크. `train.py`가 `checkpoints/{best,last}_masked_ippo_frontier.pth`를 **고정 이름**으로 덮어쓰므로 학습 전에 `checkpoints/backups/<시각>/`로 복사한다 | `RUN_SMOKE` |
| 12–13 | 단일 런 학습 실행(`nb.start_training(settings, dry_run=DRY_RUN)`, `DRY_RUN = False`일 때만), 결과 요약. 로그는 셀에 실시간으로 흐르고 곡선은 20초마다 제자리 갱신 | — |
| 14 | 그리드/캠페인 실행(`camp.run_grid(...)`) — 여러 조건·시드를 순서대로. 12절과 동시에 켜지 않는다(아래 "14절의 구성" 참고) | `GRID_PATH`, `CAMPAIGN_OUT_DIR`, `CAMPAIGN_DRY_RUN` |

`TOTAL_UPDATES`가 `None`이면 `train.py` 기본값을 쓰는데 기본 `total_updates`가 **50000**이라 명시하는 편이 안전하다.

에이전트 번호는 `agent_001`~`agent_128` 3자리 규칙이고 그림 위에는 숫자(`1`~`128`)만 적는다.
전체 알고리즘 목록과 사용 시점은 노트북 셀에서 `print_algorithm_guide()`로 볼 수 있다.

### 14절의 구성 — 그리드(여러 런)도 같은 노트북에서

14절은 12절처럼 런 하나를 돌리는 게 아니라, JSON 그리드 파일(예: `docs/large_scale/campaign_stage2_pilot_grid.json`)에
적힌 런들을 순서대로 돈다. `GRID_PATH`/`CAMPAIGN_OUT_DIR`을 고르면, `camp.run_grid(campaign_grid, CAMPAIGN_OUT_DIR,
stream=True, dry_run=CAMPAIGN_DRY_RUN, skip_existing=True)` 한 줄이 런마다 `run_campaign.run_one(...)`을 불러
백업 → `train.py`(로그 실시간 표시 + 20초마다 곡선 갱신) → 해시 확인 후 `checkpoints/campaign/<run_name>_<git커밋>/`로
보호 → 매니페스트(JSONL) 기록까지 반복한다. 이미 보호된 체크포인트가 있는 런 이름은 자동으로 건너뛰므로, 중간에
셀을 중단했다가 다시 실행해도 이어서 돈다. **12절과 14절 중 쓰지 않는 쪽의 학습-시작 줄은 주석 처리해 둔다** —
`nb.start_training(...)`과 `camp.run_grid(...)`가 이 노트북에서 실제로 `train.py`를 실행하는 유이한 두 지점이다.

노트북이 불러다 쓰는 보조 모듈(모두 `scripts/`):

| 모듈 | 내용 |
|---|---|
| `nb_utils.py` | 노트북들이 공유하는 헬퍼(`run_streaming`, `start_training`, `make_metrics_plot`, `preflight`, `backup_checkpoints`, `summarize_run`, `list_checkpoints`/`resolve_checkpoint`, `list_archived_models`) |
| `archive_run.py` | 완료된 런의 체크포인트를 `model/<설명>_<git커밋>/`에 영구 보관(해시 검증 + `manifest.json`) — `checkpoints/best_*.pth`처럼 다음 런이 시작되면 덮어써지는 것을 막는다. 02번 노트북의 `nb.list_archived_models()`가 이 결과를 읽는다 |
| `nb_settings.py` | `TrainSettings`: 실험 설정을 한 곳에 모으고 검증하며 `train.py` 명령줄로 바꾼다 |
| `viz_scene.py` | 지도·에이전트·경로 계획법·제어기 시각화 |
| `run_campaign.py` | 14절이 쓰는 캠페인 실행기(`run_grid`/`run_one`). `run_one(..., stream=True)`가 `nb_utils.run_streaming`으로 위임해 노트북 셀에서도 12절과 같은 실시간 로그·라이브 플롯을 낸다(`stream=False`가 기본이라 CLI 단독 실행은 예전과 동일) |
| `model_benchmark.py` | 04번이 쓰는 모델 대장·벤치마크 색인·평가 실행기. `runs/`의 학습 run을 `model/`·`checkpoints/campaign/` 보관본과 연결하고(`discover_models`), `results/compare_episodes/`의 결과를 체크포인트 경로와 **실제 평가 환경**(장애·통신 설정, 실행 방식)으로 모델·스위트에 연결하며(`load_benchmark_episodes`, `suite_records`), 빠진 평가를 CPU·가장 낮은 프로세스 우선순위로 돌린다(`run_benchmark`, 여러 개를 동시에 돌리는 `run_benchmarks`) |

## 준비

노트북 커널은 두 가지 중 하나를 쓴다. 두 환경은 같은 버전(Python 3.11, torch 2.13.0+cu126, numpy 2.4.6, numba 0.67.0)이다.

| 환경 | 커널 | 비고 |
|---|---|---|
| conda `env_2dsimul` | `env_2dsimul` (표시 이름 `MA-SLAM 2D (env_2dsimul)`) | VS Code의 Python 환경 선택 목록에 뜨고, 01번 노트북이 이 환경을 선택한 상태다 |
| 프로젝트 `.venvs/MA-SLAM-Goal-Selection` | `maslam-2d` (표시 이름 `MA-SLAM 2D (.venvs)`) | 02번 노트북 메타데이터가 이 이름을 가리킨다 |

새 머신에서는 처음 한 번만 만든다(`DESKTOP-1L44A8S`에는 2026-09-21에 둘 다 만들었다).

```powershell
# conda 환경 (conda가 PATH에 없으면 miniconda3\Scripts\conda.exe 전체 경로로 실행)
conda create -y -n env_2dsimul python=3.11
$py = "$env:USERPROFILE\miniconda3\envs\env_2dsimul\python.exe"
& $py -m pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cu126
& $py -m pip install numpy==2.4.6 numba==0.67.0 matplotlib gymnasium pillow pytest ipykernel nbformat
& $py -m ipykernel install --user --name env_2dsimul --display-name "MA-SLAM 2D (env_2dsimul)"

# 또는 프로젝트 venv
.\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe -m pip install ipykernel
.\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe -m ipykernel install --user --name maslam-2d --display-name "MA-SLAM 2D (.venvs)"
```

VS Code 선택 목록에 새 환경이 안 보이면 선택창의 새로고침 버튼을 누르거나 `Developer: Reload Window`를 실행한다(창이 오래 켜져 있으면 목록이 갱신되지 않는다).
이 머신은 `python`이 다른 환경을 가리킬 수 있으므로 위처럼 `python.exe` 전체 경로로 실행한다.

03번의 자식 프로세스는 `ISAAC_PYTHON` 환경변수가 가리키는 파이썬으로 실행된다(기본값은 `env_isaaclab`).
`ISAACLAB_PATH`, `LOCOBOT_USD`, `STRETCH_USD`도 환경변수로 준다.

## 로그가 남는 곳

| 위치 | 내용 |
|---|---|
| 셀 출력 | 자식 프로세스의 stdout/stderr를 실시간으로 표시(`python -u`, 줄 단위) |
| `runs/active_exploration/notebook_logs/<이름>_<시각>.log` | 같은 스트림의 노트북 쪽 사본 |
| `runs/<run>_<시각>/`, `logs/`, `checkpoints/` | `train.py`가 원래 만드는 산출물(그대로) |

`train.py`의 로거는 시작할 때 핸들러를 초기화하므로 노트북에서 핸들러를 미리 붙일 수 없다. 그래서 로거 대신 프로세스의
출력 스트림을 잡는 방식으로 코드 변경 없이 셀 출력과 파일 저장을 동시에 한다. 저장 경로는 `MASLAM_NOTEBOOK_LOG_DIR`로
바꿀 수 있다. 셀을 중단(Interrupt)하면 자식 프로세스도 종료된다.

## 더 효율적인 방식 (제안)

- **적용함: `metrics.jsonl` 라이브 플롯.** `train.py`가 업데이트마다 flush하는 `metrics.jsonl`을 20초마다 읽어 coverage와
  reward 곡선을 셀 한 곳에서 갱신한다. 추가 의존성과 코드 변경이 없다.
- **미적용: TensorBoard / W&B.** 둘 다 `train.py`에 콜백을 넣어야 해서 이번 리팩토링(로직 변경 금지) 범위 밖이다. 필요하면
  후속 작업으로 `MetricWriter`(`train.py`)에 `SummaryWriter`/`wandb.log` 한 줄을 더하는 방식을 권한다. 그러면 노트북에서
  `%tensorboard --logdir runs`로 바로 볼 수 있다.

## 주의

- **`CUDA_VISIBLE_DEVICES=-1`로 GPU를 숨기지 않는다.** 이 머신(드라이버 560.94)에서는 torch가 첫 스레드를 만들 때
  거의 항상 0xC0000005로 죽고 "python.exe - 응용 프로그램 오류" 창이 뜬다. CPU 전용은 `NO_CUDA = True`(`--no-cuda`)를 쓴다.
  자식이 이 코드로 종료되면 `run_streaming`이 같은 안내를 출력한다.
- 노트북은 출력 없이 커밋한다(`nbformat` 유효성 검증 통과).

## 검증 상태

확인한 것: 세 노트북의 `nbformat` 유효성, `run_streaming`의 실시간 출력·로그 저장·종료 코드·크래시 안내, 라이브 플롯의
파싱(빈 값·잘린 마지막 줄·이전 실행 폴더 제외).

01번 12·14절(2026-09-29, `nb.start_training`/`camp.run_grid` 도입): 12절(환경 점검~설정 확정)과 14절 코드 셀을
실제 프로젝트 venv(`.venvs/MA-SLAM-Goal-Selection`, torch 2.13.0+cu126)로 스크립트째 실행해 `DRY_RUN=True`/
`CAMPAIGN_DRY_RUN=True` 경로를 확인했다 — `nb.preflight()`가 GPU 여유를 정확히 보고했고, `nb.start_training(settings,
dry_run=True)`가 실제 `train.py` 명령을 정확히 출력하고 아무것도 실행하지 않았으며 `(rc, started)`를 정상적으로
반환했고, 14절의 그리드 파일 로딩·런 이름 나열·`camp.run_grid(..., dry_run=True)`의 명령 미리보기·빈 매니페스트
"0런" 읽기까지 전부 오류 없이 끝났다. `run_grid`의 `skip_existing` 분기와 `run_one`의 dry-run 단락은
`tests/test_run_campaign.py`의 유닛 테스트로 별도 확인했다(실제 체크포인트를 건드리지 않음). **아직 확인 못한 것**:
실제 Jupyter 프런트엔드에서 열어 실행하는 것, `DRY_RUN=False`/`CAMPAIGN_DRY_RUN=False`로 실제 학습을 스트리밍하는
것(`run_streaming` 자체는 아래 2026-09-21 항목에서 이미 검증된 경로이지만, `nb.start_training`과 `run_one`을 통한
호출은 이번이 처음), 12절과 14절을 한 노트북에서 번갈아 실제로 실행해 보는 것.

실제 Jupyter 커널에서 확인한 것(2026-09-21, 01번, `env_2dsimul` 커널):
- 기본 스위치(`DRY_RUN = True`)로 코드 셀 전체를 오류 없이 실행했다. 지도(250x150), 에이전트 4대(색·번호), A* 경로, PID 응답 그림이 나온다.
- `RUN_SMOKE = True`, `NO_CUDA = True`로 스모크를 끝까지 실행했다. 2 update가 CPU에서 약 13초에 끝나고, `aux_dim=46`인 정책이 학습·평가·저장까지 돈다.
  실행 전에 노트북이 체크포인트를 `checkpoints/backups/<시각>/`로 복사했고, 그 백업에서 원본을 복원하면 해시가 시험 전과 같았다(덮어쓰기 방지 동작 확인).
- `RUN_BENCH = True`로 소형 벤치(4대, 6스텝)를 실행해 결과 표와 JSON 저장을 확인했다. 4/16/64/128대 전체 측정은 하지 않았다.

실제 학습 결과로 확인한 것(2026-09-22, `runs/masked_ippo_frontier_20260922_115326/`, GPU): 2000/2000 update가 오류·경고 없이 끝까지
돌았다(로그 544줄 전수 확인, traceback 없음). `metrics.csv`/`metrics.jsonl`을 직접 열어 대조한 결과 최고 평가(update 1425) coverage
97.36%·reward 67.01·invalid 0·collision 0, 마지막 평가(update 2000) coverage 96.38%(반올림에 따라 "~96.4%")·reward 66.68·평균
10.6스텝이었고, 체크포인트(`best_masked_ippo_frontier.pth`)에 저장된 `eval_stats`가 이 최고 평가 행과 소수점까지 일치했다. 다만 이
실행이 쓴 설정(맵 50x30·`obs_mode=map`·`reward_preset=legacy`, `legacy_4`에 해당)은 01번 노트북의 현재 기본값(`SCALE_PRESET='large_4'`)과
다르다 — 노트북을 거치지 않고 `train.py`를 직접 실행한 결과로 보인다. 01번을 통한 장시간 실제 학습의 라이브 플롯 동작은 여전히 미확인이다.

02번(`02_analyze_visualize.ipynb`) 롤아웃 셀 확인(2026-09-22, 모델 선택·재생 속도·로그 출력 추가 후): `CHECKPOINT="best"`가 위
체크포인트를 정확히 골랐고(`nb.resolve_checkpoint`), `--speed`·`--log-every`를 붙인 `visualize_episode.py`가 매 스텝 로그를 셀에
실시간으로 흘리면서 종료 코드 0으로 끝나 지정한 배율로 재생되는 `episode.gif`를 만들었다. 같은 `run_streaming` 경로를 스크립트로 직접
실행해 확인했고, 실제 Jupyter 프런트엔드에서 이미지·GIF가 표시되는지는 아직 눈으로 보지 않았다.

**01번을 통한 실제 장시간 GPU 학습, 확인됨(2026-09-29, 노트북에서 직접 실행):** `SCALE_PRESET='large_4'`(246x146 맵,
local+KNN+aux 관측, 보상 v2, 4대)로 12절을 통해 2000 update를 66분간 오류·경고 없이 완주했다(로그
`logs/masked_ippo_frontier_20260929_144534.log`, 현재 경로 `logs/20260929_144534_246x146_4agents/train.log`, 96,681 bytes 전수 확인). 결과 해석과 재현 방법은
[docs/research/report/004_LARGE4_5X5_2000UPDATE_COVERAGE_PLATEAU.md](../docs/research/report/004_LARGE4_5X5_2000UPDATE_COVERAGE_PLATEAU.md)에
기록했다(요약: coverage가 update 800에서 0.4632로 정체돼 목표 0.95에 도달하지 못함 — 4대가 이 맵 크기에 비해 부족했을
가능성이 유력). `nb.start_training`이 반환한 `(rc, started)`를 통한 라이브 플롯 장시간 동작은 이번 실행으로 간접
확인됐으나(66분 내내 곡선이 갱신됐는지 픽셀 단위로 지켜보지는 않음), `execution_mode='kinematic'` 학습은 여전히 미확인이다.

02번의 새 셀(`nb.list_archived_models()`, `scripts/compare_episodes.py` 다축 그리드) 확인(2026-09-29): 실제 프로젝트 venv로
`DRY_RUN=True` 경로를 스크립트째 실행해, 위 실행을 `scripts/archive_run.py`로 보관한 `model/large4_5x5_local_v2_seed7_2000upd_2a0a765/`(현재 `model/20260929_144534_246x146_4agents/`)를
`list_archived_models()`가 정확히 읽어 표로 보여줬고, `compare_episodes.py` 그리드 셀이 정확한 명령을 미리보기만 하고 실행하지
않았다.

확인하지 않은 것: `execution_mode='kinematic'` 학습, 실제 Jupyter 프런트엔드에서의 02번 이미지·GIF·표 표시, 03번의 Isaac Lab 실행 경로.
