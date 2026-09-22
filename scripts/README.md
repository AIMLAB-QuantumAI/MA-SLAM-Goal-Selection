# scripts

프로젝트 **전역**에서 쓰는 보조 스크립트를 두는 곳이다. 서브시스템 하나에만 속하는 스크립트는 여기에 두지 않는다.

## 스크립트가 있는 곳과 역할 구분

| 위치 | 대상 | 넣는 기준 | 현재 내용 |
|---|---|---|---|
| `scripts/` (이 폴더) | 프로젝트 전역 | 둘 이상의 서브시스템(루트 2D 시뮬, `deploy/`, `isaac_marl`)이 함께 쓰거나, 어느 서브시스템에도 속하지 않는 도구. 노트북이 불러다 쓰는 보조 모듈 | `nb_utils.py`, `nb_settings.py`, `viz_scene.py`(아래 "노트북 보조 모듈") |
| `isaac_marl/scripts/` | `isaac_marl` 전용 실행 진입점 | `isaac_marl` 패키지를 임포트해 Isaac Lab을 띄우는 스크립트 | `train.py`, `play.py`, `view_world.py`, `screenshot_world.py` |
| `isaac_marl/tools/` | `isaac_marl` 전용 진단·검증·평가 도구 | 특정 연구 작업(TASK)의 진단, 검증, 시각화, 자율 실행 큐 CLI(`autonomy/`) | `run_*`, `verify_*`, `diagnose_*`, `probe_*` 등 |
| 루트 `*.py` | 루트 2D 시뮬(서브시스템 #1) | 라이브러리 `env.py`, `model.py`와 진입점 `train.py`, `visualize_episode.py`, `analyze_logs.py`. **이동하지 않는다**(아래 "옮기지 않는 이유") | 5개 파일 |
| `notebooks/` | 노트북 | 위 스크립트를 서브프로세스로 실행하는 학습·분석 노트북(`README.md` 참고) | `01`~`03` |

## 노트북 보조 모듈

노트북은 설정과 실행 관리만 하고 반복 코드는 이 폴더의 모듈을 불러다 쓴다. 노트북의 첫 코드 셀이 `scripts/`를 `sys.path`에 넣는다.

| 모듈 | 내용 | 테스트 |
|---|---|---|
| `nb_utils.py` | `run_streaming`(서브프로세스 출력을 셀에 실시간 표시하며 파일에도 저장), `make_metrics_plot`(`metrics.jsonl` 라이브 곡선), `preflight`, `backup_checkpoints`, `summarize_run`, `list_checkpoints`/`resolve_checkpoint`(체크포인트 선택 — `"best"`/`"last"`/직접 경로) | — |
| `nb_settings.py` | `TrainSettings`: 에이전트 수·지도 크기·관측 방식·장애·통신·보상·계획기·제어기·PPO 값을 모으고 `validate()`로 검증, `to_args()`로 `train.py` 명령줄 생성, `smoke()`로 2 update 사본 | `tests/test_notebook_train_settings.py` |
| `viz_scene.py` | `load_map`·`plot_map`(지도), `load_agents`·`plot_agents`(에이전트별 색·번호), `preview_global_planner`, `preview_controller`, `print_algorithm_guide` | `tests/test_viz_scene.py` |

## 규칙

- 어느 위치에 둘지 애매하면 **가장 좁은 쪽**에 둔다. `isaac_marl`만 쓰면 `isaac_marl/scripts/`(진입점) 또는
  `isaac_marl/tools/`(진단·검증)이고, 둘 이상이 쓰게 될 때 이 폴더로 옮긴다.
- 생성물(로그, 그림, 체크포인트)은 스크립트 폴더에 쓰지 않고 `runs/`, `logs/`, `checkpoints/`, `visualizations/`,
  `outputs/` 중 알맞은 곳에 쓴다.
- 데이터·자산 경로를 코드에 하드코딩하지 않는다. 환경변수로 받고 기본값만 프로젝트 안 경로를 가리키게 한다.
- 이 폴더의 스크립트는 저장소 루트가 `sys.path`에 없으므로(`python scripts/x.py`는 `scripts/`만 넣는다) `sim2d`, `planners`,
  `controllers`, `safety`를 임포트하려면 맨 위에서 `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`로 루트를 넣는다.

## 루트 `*.py`를 옮기지 않는 이유

`env.py`, `model.py`, `train.py`, `visualize_episode.py`, `analyze_logs.py`를 이 폴더로 옮기는 안을 2026-09-21에 독립 감사 두 건(참조 전수와
이전 실험, 구조·임포트 관점)으로 검토했고 둘 다 **옮기지 않는 쪽**으로 결론이 났다. (같은 날 노트북 보조 모듈은 `notebooks/`에서
이 폴더로 옮겼다. 그것들은 라이브러리가 아니라 노트북 전용 도구이고 참조가 노트북 3개뿐이라 위 기준에 맞는다.)

- `env.py`와 `model.py`는 스크립트가 아니라 **라이브러리**다. 실행 도구를 두는 이 폴더의 의미와 맞지 않는다.
- 참조를 정리하려면 약 27개 파일, 약 150줄을 고쳐야 한다. 실측으로 노트북 3개가 첫 셀에서 실패하고, `nb_utils.preflight`의 환경 점검과
  로컬 보조 스크립트가 깨지거나 조용히 열화되며, `agent_snapshot.py`의 추적 집합에서 5개가 빠진다.
- 이동하면 모든 진입점에 `sys.path` 부트스트랩이 필요해진다. 지금 구조는 설정 없이 어떤 작업 디렉토리에서도 `import sim2d`가 된다.
- `train.py`는 산출물(`runs/`, `logs/`, `checkpoints/`)을 **작업 디렉토리 기준**으로 만든다. `scripts/`에서 실행하면 그 아래에 조용히 쌓이고
  `.gitignore`가 어느 깊이에서든 가려 버린다.
- `env.py`는 [환경 명세](../docs/large_scale/SPEC_LARGE_SCALE_ENV.md)에 따라 곧 대폭 수정된다. 이동을 섞으면 rename 추적과 리뷰가 나빠진다.

분리가 꼭 필요해지면 **D안**을 쓴다. 라이브러리(`env.py`, `model.py`)는 패키지(`maslam2d/` 제안)로, 진입점 3개는 이 폴더로 옮기고 부트스트랩을 넣는다.
환경 통합이 끝난 뒤 이름 변경만 하는 전용 커밋으로 하고, 노트북 센티널(`ROOT` 탐색), `nb_utils.preflight`, 로컬 보조 스크립트, `agent_snapshot.py`,
로컬 지침 문서·README·QUICKSTART를 함께 고친다.
