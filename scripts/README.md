# scripts

프로젝트 **전역**에서 쓰는 보조 스크립트를 두는 곳이다. 서브시스템 하나에만 속하는 스크립트는 여기에 두지 않는다.

## 스크립트가 있는 곳과 역할 구분

| 위치 | 대상 | 넣는 기준 | 현재 내용 |
|---|---|---|---|
| `scripts/` (이 폴더) | 프로젝트 전역 | 둘 이상의 서브시스템(루트 2D 시뮬, `deploy/`, `isaac_marl`)이 함께 쓰거나, 어느 서브시스템에도 속하지 않는 도구 | 비어 있음 |
| `isaac_marl/scripts/` | `isaac_marl` 전용 실행 진입점 | `isaac_marl` 패키지를 임포트해 Isaac Lab을 띄우는 스크립트 | `train.py`, `play.py`, `view_world.py`, `screenshot_world.py` |
| `isaac_marl/tools/` | `isaac_marl` 전용 진단·검증·평가 도구 | 특정 연구 작업(TASK)의 진단, 검증, 시각화, 자율 실행 큐 CLI(`autonomy/`) | `run_*`, `verify_*`, `diagnose_*`, `probe_*` 등 |
| 루트 `*.py` | 루트 2D 시뮬 | 서브시스템 #1의 진입점이며 경로 변경 시 파급이 커서 이동하지 않는다 | `env.py`, `train.py`, `model.py`, `visualize_episode.py`, `analyze_logs.py` |
| `notebooks/` | 노트북 | 위 스크립트를 서브프로세스로 실행하는 학습·분석 노트북(`README.md` 참고) | `01`~`03` |

## 규칙

- 어느 위치에 둘지 애매하면 **가장 좁은 쪽**에 둔다. `isaac_marl`만 쓰면 `isaac_marl/scripts/`(진입점) 또는
  `isaac_marl/tools/`(진단·검증)이고, 둘 이상이 쓰게 될 때 이 폴더로 옮긴다.
- 생성물(로그, 그림, 체크포인트)은 스크립트 폴더에 쓰지 않고 `runs/`, `logs/`, `checkpoints/`, `visualizations/`,
  `outputs/` 중 알맞은 곳에 쓴다.
- 데이터·자산 경로를 코드에 하드코딩하지 않는다. 환경변수로 받고 기본값만 프로젝트 안 경로를 가리키게 한다.
