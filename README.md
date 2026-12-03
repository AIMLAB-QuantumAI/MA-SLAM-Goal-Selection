# Masked Frontier IPPO for Decentralized Active SLAM

This version keeps the assignment constraints:

- decentralized execution: no central goal assignment and no masking of other agents' selected goals;
- RL high-level global planner: shared-parameter IPPO policy selects long-term map goals;
- map-shaped observation: `[num_agents, 5, H, W]` is preserved;
- classical low-level planner: A* executes the selected high-level goal.

## Main algorithmic change

The original code lets PPO choose any of the 1,500 map cells, while A* treats unknown cells as traversable. This version restricts actions to reachable known-free frontier/viewpoint cells with estimated information gain. The mask is a feasibility mask computed from the current known map and current teammate positions already visible in channel 3. It does not use teammate selected goals.

## Files

- `env.py`: environment, LiDAR, frontier/viewpoint action masks, simultaneous movement, reward shaping.
- `model.py`: fully convolutional actor-critic with internal coordinate channels and residual/dilated blocks.
- `train.py`: shared-parameter IPPO with GAE, minibatch PPO, clipped value loss, entropy/lr annealing, evaluation, CSV/JSONL metric logging.
- `visualize_episode.py`: renders an episode as PNG frames, optional GIF, final map, trajectories, coverage/reward curves.
- `analyze_logs.py`: parses `runs/*/metrics.csv` and legacy `logs/*.log`, then writes summaries and learning-curve plots.

## Repository layout

현재 구조이며 서브시스템 번호는 `CLAUDE.md`의 표를 따른다. 변경 이력은 [docs/VERSION.md](docs/VERSION.md)에 있다.

```text
MA-SLAM-Goal-Selection/
├── env.py  model.py  train.py         # 서브시스템 #1: 루트 2D 시뮬 (경로 변경 없음)
├── visualize_episode.py  analyze_logs.py
├── requirements.txt
├── deploy/                            # 서브시스템 #2: Deploy 런타임 (구 Deploy/)
│   ├── marl/marl_explore/             #   config.py = 물리 상수의 정전(canonical)
│   ├── marl/weights/                  #   학습된 MARL 가중치
│   ├── tesla_assets/worlds/           #   Gazebo 월드(SDF)
│   ├── src/  src_overlay/  env/       #   ROS 소스 번들, 오버레이, 4로봇 탐사 환경 설정
│   ├── 1_build_base_image.sh … 5_run_marl.sh, stop_marl.sh   # Docker+ROS 배포 파이프라인
│   └── README.md                      #   배포 매뉴얼
├── isaac_marl/                        # 서브시스템 #4: Isaac Lab 저수준 태스크 패키지
│   ├── isaac_marl/  assets/  configs/
│   ├── scripts/                       #   isaac_marl 전용 실행 진입점
│   ├── tools/                         #   진단·검증·평가 도구
│   └── tests/
├── notebooks/                         # 학습·분석 노트북
├── scripts/                           # 프로젝트 전역 스크립트
├── docs/
│   ├── QUICKSTART.md  GUIDE.md  NAMING_CONVENTION.md  VERSION.md
│   ├── LOCAL_ENV_REPORT.md
│   ├── legacy/                        #   보관 문서(work-summary.md)
│   ├── research/                      #   NNN_CATEGORY_DESCRIPTION.md 문서, audits/, bundles/
│   ├── vendor/                        #   제3자 환경의 출처·무결성 기록
│   └── agents/                        #   multi-agent 체계 문서 (git 추적 제외)
├── outputs/                           # Hydra 실행 산출물
└── runs/  logs/  checkpoints/  visualizations/   # 학습·시각화 산출물 (git 추적 제외)
```

`environment/`(제3자 벤더 트리, 서브시스템 #5)는 재배포 승인 전까지 git에 넣지 않는다(`.gitignore`).

## Notebooks

[notebooks/](notebooks/README.md)에 학습·분석용 노트북이 있다. 스크립트를 서브프로세스로 실행하며 학습 로그를 셀 출력에
실시간으로 표시하고 `runs/active_exploration/notebook_logs/`에도 저장한다.

| 순서 | 노트북 | 용도 |
|---|---|---|
| 1 | `01_train_2d_ippo.ipynb` | 2D 시뮬 IPPO 학습, 실시간 로그와 학습 곡선 |
| 2 | `02_analyze_visualize.ipynb` | 로그 분석과 에피소드 시각화 |
| 3 | `03_launch_isaac_mappo.ipynb` | Isaac Lab MAPPO 학습 런처(기본 `DRY_RUN`) |

## Scripts

[scripts/](scripts/README.md)는 프로젝트 **전역**에서 쓰는 스크립트만 둔다(현재 비어 있음). `isaac_marl`에서만 쓰는 스크립트는
`isaac_marl/scripts/`(실행 진입점)와 `isaac_marl/tools/`(진단·검증)에서 관리한다.

## Documentation

| 문서 | 내용 |
|---|---|
| [docs/QUICKSTART.md](docs/QUICKSTART.md) | 지금 실행할 수 있는 명령과 각 명령이 하는 일 |
| [docs/GUIDE.md](docs/GUIDE.md) | 연구 전반 가이드 — 학습 환경·방식·아키텍처·loss·입출력·보상함수 |
| [docs/LOCAL_ENV_REPORT.md](docs/LOCAL_ENV_REPORT.md) | 로컬 머신에서 무엇이 되고 안 되는지, 이 머신의 함정 |
| [docs/NAMING_CONVENTION.md](docs/NAMING_CONVENTION.md) | `docs/` 문서 이름 규칙 (`<NNN>_<CATEGORY>_<DESCRIPTION>.md`) |
| [docs/VERSION.md](docs/VERSION.md) | 리팩토링 변경 이력(커밋별 버전) |
| `docs/research/` | 연구 범위·의사결정·실험 로그·명세·보고서(`001`~`014`) |
| [deploy/README.md](deploy/README.md) | Deploy 런타임 배포 매뉴얼 |

## Train

```bash
python train.py --total-updates 2000 --eval-interval 25
```

Harder coordination test:

```bash
python train.py --spawn-mode clustered --total-updates 2500
```

Training now writes:

```text
runs/<run_name>_<timestamp>/
  train.log
  config.json
  metrics.csv
  metrics.jsonl
logs/<name>/train.log               # copy under the run's shared name (run_naming.py):
                                    # <YYYYMMDD>_<HHMMSS>_<W>x<H>_<N>agents[_<run_name>], same as model/<name>/, outputs/<name>/
checkpoints/best_masked_ippo_frontier.pth
checkpoints/last_masked_ippo_frontier.pth
```

## Visualize an episode

Trained policy:

```bash
python visualize_episode.py \
  --checkpoint checkpoints/best_masked_ippo_frontier.pth \
  --policy trained \
  --gif \
  --show-frontiers \
  --mask-agent 0 \
  --out-dir visualizations/trained_ep
```

Frontier-greedy baseline without a neural checkpoint:

```bash
python visualize_episode.py --policy frontier --steps 100 --gif --out-dir visualizations/frontier_ep
```

Random valid-goal baseline:

```bash
python visualize_episode.py --policy random --steps 100 --gif --out-dir visualizations/random_ep
```

Visualization outputs:

```text
visualizations/<name>/
  frames/step_000.png ...
  episode.gif              # when --gif is passed
  initial_map.png          # after reset, before the first decision (spawn positions + first lidar sweep)
  final_map.png
  known_map_final.npy      # team map at the end (-1 wall, 0 unknown, 1 free)
  trajectory.csv           # per step: team metrics, per-agent position/goal, reward, discovered cells, moved, status
  coverage_curve.png
  reward_curve.png
  summary.json
```

The `--show-frontiers` overlay marks positive information-gain candidate cells. `--mask-agent 0` overlays the actual valid action mask for agent 0. These overlays are for diagnosis and do not change execution.

## Analyze logs

Latest/default runs and logs:

```bash
python analyze_logs.py --out-dir analysis_outputs
```

Specific run or multiple runs:

```bash
python analyze_logs.py runs/masked_ippo_frontier_20260421_120000 runs/masked_ippo_frontier_20260421_130000 --out-dir analysis_compare
```

Analysis outputs:

```text
analysis_outputs/
  summary.json
  summary.txt
  train_reward.png
  train_coverage.png
  train_policy_loss.png
  train_value_loss.png
  train_entropy.png
  train_approx_kl.png
  train_invalid_collisions.png
  eval_reward.png
  eval_coverage.png
  eval_steps.png
```

## Expected qualitative effect

Invalid goals should become nearly zero after action masking. Exploration should improve because the policy no longer wastes probability mass on unreachable, already-known, or non-informative cells. Coordination still emerges implicitly from current teammate positions and distance/overlap penalties, not from a centralized assignment module.
