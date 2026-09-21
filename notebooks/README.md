# notebooks

학습·분석용 Jupyter 노트북 모음. 스크립트를 직접 고치지 않고 **서브프로세스로 실행**하며, 학습 로그를 셀 출력에
실시간으로 표시하는 동시에 `runs/active_exploration/notebook_logs/`에 파일로 저장한다.

## 노트북 목록과 실행 순서

| 순서 | 파일 | 용도 | 실행하는 것 | 기본 `DRY_RUN` |
|---|---|---|---|---|
| 1 | `01_train_2d_ippo.ipynb` | 2D 시뮬 IPPO 학습 + 실시간 로그·학습 곡선 | 루트 `train.py` | False |
| 2 | `02_analyze_visualize.ipynb` | 로그 분석(`analysis_outputs/`)과 에피소드 시각화(`visualizations/`) | `analyze_logs.py`, `visualize_episode.py` | False |
| 3 | `03_launch_isaac_mappo.ipynb` | Isaac Lab MAPPO(3D) 학습 런처 | `isaac_marl/scripts/train.py` | **True** |

1 → 2 순서로 쓴다. 3은 독립적이며 로봇 USD(`LOCOBOT_USD`, `STRETCH_USD`)가 준비되기 전에는 실행하지 않는다.
`DRY_RUN = True`이면 명령과 로그 경로만 출력하고 아무것도 실행하지 않는다.

`_nb_utils.py`는 세 노트북이 공유하는 헬퍼다(`run_streaming`, `make_metrics_plot`).

## 준비

노트북 커널은 루트 2D 시뮬 환경(`.venvs/MA-SLAM-Goal-Selection`)을 쓴다. 이 환경에는 아직 `ipykernel`이 없으므로 처음
한 번만 설치한다(설치는 하지 않은 상태).

```powershell
.\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe -m pip install ipykernel
.\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe -m ipykernel install --user --name maslam-2d
```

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
파싱(빈 값·잘린 마지막 줄·이전 실행 폴더 제외), 각 노트북의 코드 셀을 `DRY_RUN=True`로 순서대로 실행.

확인하지 않은 것: 실제 Jupyter 커널에서의 실행(커널 미설치), 학습·에피소드 롤아웃 실행, 셀 안에서의 곡선 갱신 표시,
03번의 Isaac Lab 실행 경로.
