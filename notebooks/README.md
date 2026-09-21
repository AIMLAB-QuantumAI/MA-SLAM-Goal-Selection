# notebooks

학습·분석용 Jupyter 노트북 모음. 스크립트를 직접 고치지 않고 **서브프로세스로 실행**하며, 학습 로그를 셀 출력에
실시간으로 표시하는 동시에 `runs/active_exploration/notebook_logs/`에 파일로 저장한다.

## 노트북 목록과 실행 순서

| 순서 | 파일 | 용도 | 실행하는 것 | 기본 `DRY_RUN` |
|---|---|---|---|---|
| 1 | `01_train_2d_ippo.ipynb` | 2D 시뮬 IPPO 학습 + 실시간 로그·학습 곡선 | 루트 `train.py` | **True** |
| 2 | `02_analyze_visualize.ipynb` | 로그 분석(`analysis_outputs/`)과 에피소드 시각화(`visualizations/`) | `analyze_logs.py`, `visualize_episode.py` | False |
| 3 | `03_launch_isaac_mappo.ipynb` | Isaac Lab MAPPO(3D) 학습 런처 | `isaac_marl/scripts/train.py` | **True** |

1 → 2 순서로 쓴다. 3은 독립적이며 로봇 USD(`LOCOBOT_USD`, `STRETCH_USD`)가 준비되기 전에는 실행하지 않는다.
`DRY_RUN = True`이면 명령과 로그 경로만 출력하고 아무것도 실행하지 않는다.

### 01번 학습 준비 흐름

전체를 위에서부터 실행해도 기본 `DRY_RUN = True`라서 학습은 시작되지 않는다.

| 단계 | 내용 |
|---|---|
| 0. 환경 점검 | `nb.preflight()`: 커널 파이썬·패키지, GPU 사용량(여유가 4 GiB 미만이면 경고), `train.py`가 임포트되는지, `PPOConfig` 기본값, 기존 `checkpoints/`·`runs/` |
| 1. 설정 | `TOTAL_UPDATES` 등. `None`이면 `train.py` 기본값을 쓰는데 기본 `total_updates`가 **50000**이라 명시하는 편이 안전하다. `SMOKE = True`는 2 update만 돌려 로그·곡선·저장 경로를 점검한다 |
| 2. 체크포인트 보호 | `train.py`가 `checkpoints/{best,last}_masked_ippo_frontier.pth`를 **고정 이름**으로 덮어쓰므로, 학습 전에 `checkpoints/backups/<시각>/`로 복사한다 |
| 3. 학습 실행 | `DRY_RUN = False`로 바꾸면 시작. 로그는 셀에 실시간으로 흐르고 곡선은 20초마다 제자리 갱신 |

`_nb_utils.py`는 세 노트북이 공유하는 헬퍼다(`run_streaming`, `make_metrics_plot`).

## 준비

노트북 커널은 루트 2D 시뮬 환경(`.venvs/MA-SLAM-Goal-Selection`)을 쓴다. 커널 이름은 `maslam-2d`(표시 이름
`MA-SLAM 2D (.venvs)`)이며 01·02번 노트북 메타데이터가 이 이름을 가리킨다. 새 머신에서는 처음 한 번만 설치한다
(`DESKTOP-1L44A8S`에는 2026-09-21에 설치됨).

```powershell
.\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe -m pip install ipykernel
.\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe -m ipykernel install --user --name maslam-2d --display-name "MA-SLAM 2D (.venvs)"
```

이 머신은 `python`이 다른 환경을 가리킬 수 있으므로 위처럼 가상환경의 `python.exe` 전체 경로로 실행한다.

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

실제 Jupyter 커널(`maslam-2d`)에서 확인한 것(2026-09-21): 01번 코드 셀 전체를 오류 없이 실행(환경 점검, 설정, 백업 dry-run,
명령 출력), 출력이 프로세스가 내보낸 시점에 셀로 도착함(3초 간격으로 출력한 줄이 3초 간격으로 도착), 곡선이 첫 호출은
`display_data`, 이후는 `update_display_data`로 제자리 갱신됨. 커널의 파이썬이 `.venvs`의 것임. 체크포인트 백업의 실제
복사는 임시 폴더에서 확인했다(내용 일치, 원본 유지).

확인하지 않은 것: 실제 `train.py` 학습 실행(그 출력 스트림과 실제 `metrics.jsonl` 기반 곡선), 02번의 롤아웃 실행,
03번의 Isaac Lab 실행 경로.
