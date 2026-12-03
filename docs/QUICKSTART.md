# 빠른 시작 (QUICKSTART)

- 기준일: 2026-09-21, 머신 DESKTOP-1L44A8S (Windows 10, RTX 3080 Ti)
- 목적: 이 저장소에서 지금 실행할 수 있는 명령과, 명령마다 무엇을 하는지 한 곳에 정리한다.
- 환경 설치 내역과 업로드가 필요한 파일은 [LOCAL_ENV_REPORT.md](LOCAL_ENV_REPORT.md)에 있다.
- 에이전트 지침·기록·도구(`CLAUDE.md`, `AGENTS.md`, `docs/agents/`, `.claude/`, `.agents/`)는 저장소에서 제외(`.gitignore`)되어 있다. 이 문서에서 그 경로를 쓰는 명령(5절)은 해당 파일이 있는 로컬 체크아웃에서만 실행된다.

상태 표기:

| 표기          | 뜻                                                                        |
| ------------- | ------------------------------------------------------------------------- |
| [검증]        | 이 머신에서 실제로 실행해 정상 종료를 확인함                              |
| [옵션]        | 코드에서 옵션을 확인했지만 그 조합은 실행해 보지 않음                     |
| [업로드 필요] | `environment/` 또는 로봇 USD가 있어야 동작함(실행하면 예상된 오류로 멈춤) |
| [불가]        | 이 머신에 없는 인프라(WSL2, Docker)가 필요함                              |

---

## 0. 시작하기 전에

모든 명령은 **PowerShell에서 저장소 루트**(`C:\AIMLAB\projects\MA-SLAM-Goal-Selection`)에서 실행한다. 이 머신은 PATH 맨 앞이 다른 도구의 파이썬이라 `python`, `pip`를 이름만으로 부르면 안 된다. 아래 두 변수를 세션마다 먼저 정의하고 그 변수로만 실행한다.

```powershell
cd C:\AIMLAB\projects\MA-SLAM-Goal-Selection
$RPY = ".\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe"        # 루트 2D 시뮬 (torch 2.13+cu126, numba 포함)
$IPY = "C:\Users\kylhs\miniconda3\envs\env_isaaclab\python.exe"     # Isaac Lab / isaac_marl (Python 3.11, Isaac Sim 5.1.0)
```

| 환경 | 쓰는 곳 | 주의 |
| --- | --- | --- |
| `$RPY` | 저장소 루트의 `train.py`, `visualize_episode.py`, `analyze_logs.py` | Isaac 스크립트에 쓰면 `isaaclab`이 없어 실패 |
| `$IPY` | `isaac_marl/**` 전부, pytest | 루트 2D 시뮬은 `$RPY`로만 검증함(`$IPY`로는 시도하지 않음) |

콘솔이 cp949라 스크립트가 한글·특수문자를 출력하면 `UnicodeEncodeError`가 날 수 있다. 그때는 `$env:PYTHONUTF8 = "1"`을 먼저 설정한다(9절 참고).

---

## 1. 명령 한눈에 보기

| #   | 명령                                                   | 하는 일                                                             | 상태                        |
| --- | ------------------------------------------------------ | ------------------------------------------------------------------- | --------------------------- |
| 1   | `& $RPY train.py ...`                                  | 루트 2D 시뮬에서 마스킹 IPPO 정책을 학습하고 지표·체크포인트를 저장 | [검증] (2 update)           |
| 2   | `& $RPY visualize_episode.py ...`                      | 한 에피소드를 굴려 프레임·GIF·최종 지도·궤적·요약을 저장            | [검증]                      |
| 3   | `& $RPY analyze_logs.py ...`                           | 학습 로그를 읽어 요약과 학습 곡선 PNG를 저장                        | [검증]                      |
| 4   | `& $RPY .claude\skills\spec-sync\check_spec.py`        | 서브시스템 사이 물리 상수가 일치하는지 검사                         | [검증]                      |
| 5   | `& $RPY .claude\skills\viz-compare\run_compare.py ...` | 학습 정책·프론티어·무작위 세 정책을 같은 조건으로 비교해 표로 출력  | [검증]                      |
| 6   | `& $IPY isaac_marl\scripts\screenshot_world.py ...`    | Isaac Lab에서 3D 월드와 로봇을 렌더해 PNG 1장 저장                  | [검증]                      |
| 7   | `& $IPY isaac_marl\scripts\view_world.py ...`          | Isaac Sim GUI에서 3D 월드를 직접 돌려보며 스크린샷                  | [옵션]                      |
| 8   | `& $IPY isaac_marl\scripts\train.py ...`               | 저수준 3D 태스크를 skrl로 학습                                      | [업로드 필요]               |
| 9   | `& $IPY isaac_marl\scripts\play.py ...`                | 학습된 3D 체크포인트를 굴려 봄                                      | [업로드 필요]               |
| 10  | `& $IPY -m pytest isaac_marl\tests -q`                 | `isaac_marl` 테스트 전체 실행                                       | [검증] (일부는 업로드 필요) |
| 11  | `& $IPY isaac_marl\tools\diagnose_*.py`                | 합성 데이터로 할당 알고리즘 성능을 재는 진단 4종                    | [검증]                      |
| 12  | `deploy\*.sh`                                          | Docker+ROS+Gazebo 배포 파이프라인                                   | [불가]                      |

---

## 2. 루트 2D 시뮬 학습: `train.py`

Numba로 만든 2D 격자 세계에서 로봇 여러 대(1~128대, 기본 4대)가 지도를 탐사한다. 기본 실행 방식(`--execution-mode grid`)에서는 정책이 고른 목표 지점으로 A\*가 로봇을 이동시키고, 파라미터를 공유하는 마스킹 IPPO로 학습한다. 행동은 "알려진 자유 공간에서 도달 가능하고 정보 이득이 있는 프론티어 칸"으로만 제한된다. `--execution-mode kinematic`을 쓰면 전역 계획기 → 지역 계획기 → 안전 필터 → 저수준 제어기로 이어지는 계층형 스택이 로봇을 실제로 움직인다 — 이때 로봇의 속도 상태는 세계 좌표계 기준 평면 트위스트 `(vx, vy, ω)`(선속도 `vx, vy`와 각속도 `ω`)이며, `planners/types.py`의 `RobotLimits`가 `(vx, vy)`의 크기를 `v_max`로, `ω`를 `w_max`로 제한한다(2.2절 라. 참고). 장애 주입, 통신 제약, 통신 릴레이 정책까지 포함한 전체 설계는 [README.md](../README.md)와 [docs/large_scale/](large_scale/README.md)를 본다.

### 2.1 학습 시작 지점 — 노트북이 기본, `train.py` 직접 실행은 참고용

이 프로젝트의 현재 정책은 **학습을 터미널에서 `train.py`를 백그라운드로 직접 돌리지 않고, `notebooks/01_train_2d_ippo.ipynb`를 통해 시작하는 것**이다.

- 설정 하나로 런 한 번을 돌릴 때는 노트북 **12절**(`nb.start_training(settings, dry_run=DRY_RUN)`).
- 여러 조건·시드를 그리드로 순서대로 돌릴 때는 노트북 **14절**(`camp.run_grid(campaign_grid, CAMPAIGN_OUT_DIR, stream=True, dry_run=CAMPAIGN_DRY_RUN, skip_existing=True)`) — 내부적으로 `scripts/run_campaign.py`를 부른다(2.5절).
- 12절과 14절은 이 노트북 안에서 실제로 `train.py`를 실행하는 유이한 두 지점이다. 둘 다 같은 `checkpoints/best_masked_ippo_frontier.pth`/`last_masked_ippo_frontier.pth` 고정 경로를 쓰므로, **둘을 동시에 켜 두지 않는다** — 쓰지 않는 쪽의 학습 시작 줄(각각 `nb.start_training(...)`, `camp.run_grid(...)`)을 주석 처리한다.
- 두 절 다 `DRY_RUN`/`CAMPAIGN_DRY_RUN` 스위치를 따른다: `True`면 실제로 실행될 `train.py` 명령만 출력하고 아무것도 실행하지 않고, `False`면 실제로 시작한다. 이 관례 덕분에 실행 전에 정확한 명령줄을 눈으로 먼저 확인할 수 있다.
- 노트북 경로를 쓰는 이유: 실행 전 체크포인트 자동 백업(`nb.backup_checkpoints`), 셀에 실시간으로 흐르는 로그와 20초마다 갱신되는 커버리지·보상 라이브 플롯, 설정 검증(`TrainSettings.validate()`)을 코드 수정 없이 한 번에 얻을 수 있기 때문이다. 절 구성 전체는 [notebooks/README.md](../notebooks/README.md)를 본다.

`train.py`를 셸에서 직접 부르는 방법은 여전히 그대로 동작한다(노트북이 실제로 하는 일도 이 호출이다). 아래 2.2~2.4는 참고용으로 남겨 둔다.

### 2.2 `train.py` 명령줄 옵션 전체

아래는 `train.py`의 `build_parser()`에 있는 `add_argument` 호출 전부다(총 32개). 학습률·엔트로피 계수·GAE·클립 계수·target KL 등 나머지 PPO 하이퍼파라미터는 명령줄 옵션이 없고, `train.py`의 `PPOConfig`(50~101행)를 직접 고쳐야 한다.

**가. 학습 루프**

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `--total-updates N` | 50000 | 총 update 횟수. 1 update = 환경 `--rollout-steps` 스텝 수집 + PPO `--ppo-epochs` epoch 갱신 |
| `--rollout-steps N` | 128 | update마다 수집할 환경 스텝 수 |
| `--ppo-epochs N` | 4 | 한 번 모은 데이터를 몇 epoch 반복해 학습할지 |
| `--minibatch-size N` | 512 | PPO 갱신 시 미니배치 크기 |
| `--hidden-dim N` | 96 | 정책·가치망 은닉 차원. 8의 배수가 아니면 학습 시작 전 오류(`validate_config`, 신경망이 GroupNorm 8그룹을 씀) |
| `--eval-interval K` | 25 | K update마다 평가 에피소드를 돌려 `eval` 지표를 기록 |
| `--num-eval-episodes N` | 5 | 평가마다 돌리는 에피소드 수(0이면 평가를 건너뜀) |
| `--max-episode-steps N` | 120 | 에피소드 하나의 최대 스텝 |
| `--seed S` | 7 | 난수 시드(`random`/`numpy`/`torch` 전부에 적용) |
| `--no-cuda` | (지정 안 하면 GPU 사용) | 지정하면 CPU 강제. 지정하지 않고 CUDA를 쓸 수 있으면 GPU를 쓴다 |
| `--run-name NAME` | `masked_ippo_frontier` | 실행 디렉터리(`runs/<run-name>_<시각>/`)와 구형 로그 파일 이름의 접두사. 경로 구분자는 쓸 수 없다. **체크포인트 파일 이름에는 영향을 주지 않는다**(2.4·2.5절) |
| `--spawn-mode {random,clustered}` | `random` | 로봇 시작 위치. `clustered`는 로봇이 한 곳에 몰려 시작하는 더 어려운 협조 설정 |

**나. 지도·관측 (대규모 옵션)**

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `--num-agents N` | 4 | 로봇 수, 1~128 |
| `--map-tiles TXxTY` | `1x1`(=50x30칸) | 기본 50x30 타일을 가로x세로로 몇 장 붙일지. 이웃 타일은 벽 한 겹을 공유한다(예: `5x5` → 246x146칸) |
| `--obs-mode {map,local}` | `map` | `map`은 에이전트마다 지도 전체를 관측(소규모용), `local`은 자기 주변만 잘라서 관측(대규모 필수, 2.6절) |
| `--local-window N` | 33 | `--obs-mode local`일 때 크롭 한 변의 길이. 양의 홀수가 아니면 오류(`validate_config`) |
| `--neighbor-obs {all,knn}` | `all` | 다른 로봇을 관측에 어떻게 표시할지. `all`은 전부, `knn`은 가까운 K대만 |
| `--knn-k N` | 8 | `--neighbor-obs knn`(또는 `--aux-obs`)일 때 가까운 몇 대까지 볼지 |
| `--aux-obs` | (기본 꺼짐) | KNN 거리·자기 상태·프런티어 방향 등 보조 벡터를 정책 입력에 추가 |

**다. 프리셋과 JSON 오버라이드**

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `--reward-preset {legacy,v2,v2.1}` | `legacy` | 보상 함수. `legacy`는 기존 보상, `v2`는 벽·충돌 패널티·안전 거리 보너스·진척 보상 등을 더한 버전, `v2.1`은 `v2`에서 근접 벌점과 안전 거리 보너스가 겹치던 3~4칸 구간을 정리한 버전 |
| `--fault-preset {none,shutdown_light,actuator_light,collision,mixed}` | `none` | 장애 주입 프리셋. `none`은 장애 없음, 나머지는 각각 셧다운/구동계 고장/충돌 파손/셋을 섞은 조합을 낮은 확률로 켠다 |
| `--comm-preset {ideal,mesh}` | `ideal` | 통신 제약. `ideal`은 통신 제한 없음(완전 그래프), `mesh`는 통신 반경 30칸 이내에서만 연결(`CommConfig(comm_range=30.0)`) |
| `--reward-json JSON` | (없음) | `RewardConfig` 필드를 프리셋 위에 얹는 JSON 오브젝트, 예: `'{"collision_wall_penalty": -1.5}'` |
| `--fault-json JSON` | (없음) | `FaultConfig` 필드를 얹는 JSON 오브젝트, 예: `'{"schedule": [[10, 3, "shutdown"]]}'`(스텝 10에 `agent_index` 3인 로봇을 셧다운 — 인덱스는 0부터 시작한다). `--fault-preset none` 위에 얹으면 장애 자체가 켜진다 |
| `--comm-json JSON` | (없음) | `CommConfig` 필드를 얹는 JSON 오브젝트, 예: `'{"comm_range": 20}'` |

**라. 실행 방식 (키네마틱 스택)**

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `--execution-mode {grid,kinematic}` | `grid` | `grid`는 A\* 격자 이동(고정 동작, 아래 네 옵션은 무시됨). `kinematic`은 전역 계획기 → 지역 계획기 → 안전 필터 → 제어기로 실제 평면 트위스트 `(vx, vy, ω)` 동역학을 시뮬레이션 |
| `--global-planner NAME` | `astar` | `kinematic` 모드의 전역 경로 계획기. 값은 argparse에서 제한하지 않고 `--execution-mode kinematic`일 때만 검증한다. 실제 사용 가능: `astar`/`dijkstra`/`flow_field`/`rrt`/`rrt_star`/`cbs`(`planners.available_global_planners()`) |
| `--local-planner NAME` | `orca` | `kinematic` 모드의 지역 계획기(가까운 장애물·다른 로봇 회피). 사용 가능: `orca`/`dwa`/`teb`/`apf`(`planners.available_local_planners()`) |
| `--safety-filter NAME` | `cbf` | `kinematic` 모드의 안전 필터. `none`이면 필터 없음. 그 외 사용 가능: `cbf`(`safety.available_safety_filters()`) |
| `--controller NAME` | `pid` | `kinematic` 모드의 저수준 제어기. 사용 가능: `pid`/`lqr`/`smc`/`mrac`/`mpc`/`wbc`/`dob`/`drl`/`gp`/`diffusion`(`controllers.available_controllers()`). 뒤 셋(`drl`/`gp`/`diffusion`)은 학습된 가중치가 없는 구조 검증용이다 |
| `--robot-limits-json JSON` | (없음) | `kinematic` 모드에서만 쓰는 `RobotLimits`(`planners/types.py`) 오버라이드, 예: `'{"v_max": 0.46, "radius": 0.164}'` |

**마. 통신 릴레이 정책**

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `--relay-policy {none,greedy_cds}` | `none` | 통신 릴레이 역할 배정. `none`은 하드웨어가 강제로 릴레이가 된 로봇(`ACTUATOR_FAILED`)만 인정, `greedy_cds`는 건강한 로봇도 추가로 배정해 연결 지배 집합(CDS)으로 릴레이 집합을 확장(`docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md` P3) |

### 2.3 명령 (참고용)

```powershell
# 스모크: 2 update만 돌려 동작 확인 (GPU 사용 여부는 로그의 device=cuda로 확인)                    [검증]
& $RPY train.py --total-updates 2 --eval-interval 100

# 장애·통신 프리셋과 릴레이 정책을 함께 켠 예                                                      [옵션]
& $RPY train.py --total-updates 400 --fault-preset mixed --comm-preset mesh --relay-policy greedy_cds

# 보상 프리셋 위에 JSON 오버라이드를 얹은 예                                                       [옵션]
& $RPY train.py --total-updates 400 --reward-preset v2 --reward-json '{"collision_wall_penalty": -1.5}'

# 키네마틱 실행 백엔드(실제 속도 동역학)를 쓴 예                                                   [옵션]
& $RPY train.py --total-updates 400 --execution-mode kinematic --global-planner astar --local-planner orca --controller pid
```

첫 실행은 Numba가 A\*, LiDAR, 도달성 계산을 JIT 컴파일해서 느리다. 이후에는 캐시된다.

### 2.4 산출물 (`runs/`, `logs/`, `checkpoints/`는 `.gitignore` 대상)

| 경로 | 내용 |
| --- | --- |
| `runs/<run-name>_<시각>/train.log` | 사람이 읽는 로그(5 update마다 한 줄, 평가 결과 포함) |
| `runs/.../config.json` | 그 실행의 `PPOConfig` 전체(JSON) |
| `runs/.../metrics.csv`, `metrics.jsonl` | update마다 `train` 행, 평가 때마다 `eval` 행(reward, coverage, invalid_goals, collisions, policy/value loss, entropy, approx_kl 등) |
| `runs/.../fault_metrics.jsonl` | 고장이나 통신이 켜진 run에만 생긴다. update마다 rollout의 원인·종류별 고장 수(`"random/SHUTDOWN"` 같은 키), PPO에 쓰인 샘플 비율(`active_frac`), 통신 성분 수. 평가 때마다 에피소드당 고장 수, 결과(성공/fleet_lost/시간 초과), 끝날 때 비활성 로봇 수, 고장 상한에 닿은 에피소드 수. 같은 내용이 `train.log`에 `Faults |`(5 update마다)와 `EvalFaults |` 줄로도 남는다. `metrics.csv`의 열은 바뀌지 않는다 |
| `logs/<이름>/train.log` | 같은 로그의 사본. `<이름>`은 `run_naming.py`의 공용 이름 `<YYYYMMDD>_<HHMMSS>_<가로>x<세로>_<N>agents[_<run 이름>]`으로, 같은 학습의 `model/<이름>/`(보관 체크포인트)·`outputs/<이름>/`(노트북 02 그림·표)와 같다. 맨 앞이 학습 시작 시각이라 세 폴더 모두 이름순 = 학습 순서 |
| `checkpoints/best_masked_ippo_frontier.pth` | 평가 커버리지가 가장 좋았던 모델(고정 파일명) |
| `checkpoints/last_masked_ippo_frontier.pth` | 학습이 끝까지 돈 뒤의 마지막 모델(고정 파일명) |

**체크포인트 주의(`train.py` 851~855행 기준):**

- 파일 이름이 `--run-name`과 **무관하게 항상 고정**이다. 새 실행은 이전 실행의 체크포인트를 이름이 달라도 그대로 덮어쓴다.
- `best`의 "최고" 기준은 그 실행 안에서만 비교한다. 새 실행의 첫 평가는 항상 저장되므로, 이전 실행의 `best`가 더 좋았어도 덮어쓴다.
- `last`는 학습 루프가 끝까지 돌았을 때만 저장된다(855행). 도중에 끊으면 `best`만 남는다.
- 조건·시드 여러 개를 비교하려면 이 고정 경로만으로는 부족하다 — 2.5절의 `scripts/run_campaign.py`가 이 문제를 풀기 위해 만들어졌다.

### 2.5 여러 조건·시드를 한 번에: `scripts/run_campaign.py`와 체크포인트 보호

`train.py`는 `--run-name`과 무관하게 항상 `checkpoints/best_masked_ippo_frontier.pth`/`last_masked_ippo_frontier.pth` 고정 경로에 저장한다(2.4절). 그래서 조건·시드가 다른 실행을 아무리 **순서대로**(동시 실행이 아니어도) 여러 번 돌려도, 직전 실행의 체크포인트를 사람이 확인하기 전에 다음 실행이 덮어써 버린다. `scripts/run_campaign.py`는 이 문제를 실행마다 다음 절차로 막는다.

1. 실행 직전 `backup_checkpoints()`로 그 시점까지 있던 체크포인트를 백업한다.
2. `train.py`를 서브프로세스로 끝까지 돌린다(표준출력·표준에러는 로그 파일로).
3. 끝나면 `checkpoints/best_*.pth`/`last_*.pth`를 **불변 경로** `checkpoints/campaign/<run_name>_<git커밋짧은해시>/{best,last}_masked_ippo_frontier.pth`로 복사하고, sha256 해시로 원본과 복사본이 같은지 확인한다.
4. `<out-dir>/campaign_manifest.jsonl`에 그 실행의 인자·시드·git 커밋·소요 시간·두 체크포인트 파일의 sha256을 한 줄(JSON) 추가한다.

이 스크립트가 두 번째 실행을 시작한 뒤로는, 이후의 평가·분석 코드는 가변 별칭(`checkpoints/best_*.pth`/`last_*.pth`)을 다시 읽어서는 안 되고 이 스크립트가 쓴 불변 경로만 참조해야 한다. 같은 `run_name`으로 같은 커밋에서 이미 보호된 체크포인트가 있으면 덮어쓰지 않고 오류(`FileExistsError`)로 멈추고, `best`/`last` 파일의 수정 시각이 실행 시작 이전이면(=이번 실행이 실제로 만든 파일이 아니라 이전 실행이 남긴 것) 그것도 오류(`RuntimeError`)로 막는다 — 평가가 한 번도 없으면(`total_updates < eval_interval`) `best`가 저장되지 않는다는 점도 포함된다.

**그리드 모드**(JSON 파일 하나 = `{run_name, ...오버라이드}` 객체 목록, 오버라이드의 키는 `train.py` 긴 옵션 이름에서 앞의 `--`를 뗀 것, 예: `"reward-preset"`, `"total-updates"`):

```powershell
& $RPY scripts\run_campaign.py --grid docs\large_scale\campaign_stage1a_grid.json --out-dir results\campaign     [옵션]
```

`docs/large_scale/campaign_stage1a_grid.json`은 실제로 이 저장소에서 쓰인 그리드다(보상 스케일링 조건 `C0`·`C0b`·`C1`~`C4` 여섯 조건 × 시드 7/13/29, 18런 — `C0b`는 `success_bonus` 자체를 0으로 둔 통제군이라 `C0`~`C4`만으로는 조건 수가 하나 모자란다). 이 그리드가 만든 보호된 체크포인트는 `checkpoints/campaign/C0_seed7_9e38ff8/`처럼 이미 남아 있고, 매니페스트는 `results/campaign/campaign_manifest.jsonl`에 쌓인다(`docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md` 참고).

**단일 실행 모드**(즉석 실행, `--run-name`과 함께 임의의 `train.py` 옵션을 평소처럼 `--` 붙여 전달):

```powershell
& $RPY scripts\run_campaign.py --run-name C0_seed7 --seed 7 --total-updates 400 --reward-preset v2 --out-dir results\campaign     [옵션]
```

CLI에는 `--grid`/`--run-name`/`--out-dir`/`--python` 네 옵션만 있다. 노트북 14절이 쓰는 `stream=True`(실시간 로그·라이브 플롯), `dry_run=CAMPAIGN_DRY_RUN`, `skip_existing=True`(이미 이 커밋에서 보호된 `run_name`은 건너뛰어, 그리드가 중간에 끊겨도 같은 셀을 다시 실행하면 이어서 돈다)는 `run_campaign.run_grid()`를 직접 파이썬에서 부를 때만 쓸 수 있고, CLI(`main()`)에는 없다 — 그래서 그리드/캠페인은 CLI보다 노트북 14절 쪽이 더 안전하고 편하다(2.1절).

**지켜보지 않는 긴 학습 큐(예외적으로 백그라운드를 허용할 때만): `scripts/run_queue.py`.** 같은 형식의 JSON
큐를 `run_campaign.run_one()`으로 하나씩 돌리고, 끝날 때마다 `model/<이름>/`에 보관해(`logs/<이름>/`, `outputs/<이름>/`과 같은 이름) 노트북 02에서
바로 볼 수 있게 한다. 매 run 전에 큐 파일을 다시 읽고(대기 중인 항목 수정 가능), 이미 보관된 run은 건너뛰며,
실패하면 한 번 재시도 후 다음 항목으로 넘어가고, `<out-dir>/STOP` 파일이 생기면 다음 run 전에 멈춘다. 다른
프로젝트의 GPU 학습과 겹치지 않게 `--wait-for-exit`(그 학습의 스크립트 경로 조각)·`--wait-for-absent`(그 큐의 잠금
폴더)·`--min-free-gpu-mib`로 기다릴 수 있다. 실제 사용 예와 운영 방법은
`docs/research/report/006_LARGE64_TRAINING_QUEUE_PLAN.md`에 있다.

```powershell
& $RPY scripts\run_queue.py --queue docs\large_scale\campaign_large64_queue.json --out-dir logs\20260930_010643_queue_large64 --min-free-gpu-mib 7500     [옵션]
```

### 2.6 대규모 설정 예시

대규모(다수 에이전트) 설정은 `--obs-mode local`을 쓴다. `--obs-mode map`은 지도 전체를 에이전트마다 통째로 담으므로, 롤아웃 버퍼 추정이 `ROLLOUT_LIMIT_GIB`(8 GiB)를 넘으면 `train.py`가 시작 전에 거부한다. 246x146 지도(`--map-tiles 5x5`)·기본 롤아웃(`--rollout-steps 128`) 기준으로 `train.py`의 `estimate_rollout_memory`를 직접 계산해 확인한 값은: 88대(약 7.91 GiB)까지는 통과하고 **89대(약 8.00 GiB)부터 거부**된다.

노트북 3절의 `SCALE_PRESET`(`scripts/nb_settings.py`의 `large_64`/`large_128`/`resilient_128` 등)이 만드는 값을 `train.py` 명령줄로 그대로 옮기면 다음과 같다.

```powershell
# large_64에 해당: 64대, 246x146 지도, 로컬 관측(33x33 창) + KNN 8 + 보조 벡터, 보상 v2         [옵션]
& $RPY train.py --num-agents 64 --map-tiles 5x5 --obs-mode local --local-window 33 --neighbor-obs knn --knn-k 8 --aux-obs --reward-preset v2 --total-updates 2000

# resilient_128에 해당: 128대 + 장애(mixed)·통신 제약(mesh) 추가                                  [옵션]
& $RPY train.py --num-agents 128 --map-tiles 5x5 --obs-mode local --local-window 33 --neighbor-obs knn --knn-k 8 --aux-obs --reward-preset v2 --fault-preset mixed --comm-preset mesh --total-updates 2000
```

두 명령 모두 `train.py`의 `validate_config()`를 직접 호출해 옵션 조합 자체는 통과함을 확인했다(각각 롤아웃 버퍼 약 0.18 GiB, 0.35 GiB로 한도 안쪽). 실제로 오래 돌려 얻은 대규모 학습 결과는 이 문서의 범위 밖이며, 실행 여부와 결과는 `docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md` 등 개별 실험 문서를 본다. 같은 설정을 노트북에서 쓰려면 3절에서 `SCALE_PRESET = 'large_64'`(또는 `'resilient_128'`)로 고르면 `TrainSettings.from_preset(...)`이 위와 같은 `train.py` 인자를 만들어 12절 경로로 실행한다.

---

## 3. 에피소드 시각화·비교: `visualize_episode.py`, `scripts/compare_episodes.py`

학습된 정책, 프론티어 탐욕 기준선, 무작위 유효 목표 기준선 중 하나로 에피소드를 실행하고 그 결과를 남기는 도구 두 가지다. `visualize_episode.py`는 에피소드 한 번을 그림과 GIF로 남기고, `scripts/compare_episodes.py`는 같은 정책을 (에이전트 수 x 고장 프리셋 x 지도 크기) 그리드 전체에 걸쳐 여러 시드로 돌려 통계를 낸다.

### 3.1 `visualize_episode.py` 옵션

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `--policy trained\|frontier\|random` | trained | `trained`는 체크포인트가 필요하다. `frontier`는 정보 이득이 큰 프론티어를 우선 고르는 탐욕 기준선이고, `random`은 유효한 목표를 무작위로 선택한다 |
| `--checkpoint PATH\|best\|last` | `best` | `trained`일 때 불러올 모델. `best`/`last`를 그대로 주면 `checkpoints/`에서 이름이 `best_*.pth`/`last_*.pth`인 파일 중 가장 최근 수정된 것을 자동으로 찾는다(`resolve_checkpoint`). 명시적 경로도 그대로 받는다 |
| `--out-dir DIR` | `visualizations/episode` | 결과 저장 폴더 |
| `--steps N` | 환경 기본(120) | 에피소드 최대 스텝 수를 덮어쓴다 |
| `--seed S` | 7 | 시드. 정책끼리 비교할 때는 같은 값을 쓴다 |
| `--spawn-mode random\|clustered` | (지정 안 함) | 시작 위치 방식. 지정하지 않으면 환경 기본값(random)을 쓴다 |
| `--num-agents N` | (지정 안 함) | 체크포인트/기본 설정의 에이전트 수를 덮어쓴다 |
| `--fault-preset NAME` | (지정 안 함) | 고장 프리셋을 덮어쓴다. `none`, `shutdown_light`, `actuator_light`, `collision`, `mixed` 중 하나(`sim2d/presets.py`의 `FAULT_PRESET_NAMES`) |
| `--map-tiles WxH` | (지정 안 함) | 지도 타일 그리드를 덮어쓴다(예: `3x3`; 타일링 정의는 `docs/large_scale/SPEC_LARGE_SCALE_ENV.md` 3절 참고). 해당하는 `map_width`/`map_height`로 변환된다 |
| `--stochastic` | (greedy) | `trained`를 argmax가 아니라 확률적으로 샘플링 |
| `--gif` | (없음) | 저장된 프레임으로 `episode.gif`도 생성 |
| `--speed F` | 1.0 | `--gif`의 재생 속도 배율(2.0=2배 빠르게, 0.5=절반 속도). 1.0은 기존 고정값(프레임당 220ms)과 같다. 0 이하를 주면 오류 |
| `--log-every N` | 0(끔) | 에피소드 실행 중 N스텝마다 진행 상황(스텝, 보상, 커버리지, 무효 목표, 충돌) 한 줄을 콘솔에 출력 |
| `--smooth-frames` | (끔) | 한 결정마다 프레임 1장 대신, 실제로 지나간 칸마다 프레임을 그린다. 결정 하나는 최대 `max_travel_per_decision`(기본 5)칸까지 이동할 수 있는데, 이 옵션이 없으면 에이전트 마커가 목표 칸까지 한 프레임에 점프하고, 있으면 중간 칸을 여러 프레임에 걸쳐 지나가듯 보인다(결정마다 프레임 수가 달라지고, 제자리에 있어도 프레임 1장은 소비한다) |
| `--no-frames` | (프레임 저장) | 프레임 PNG를 남기지 않음(GIF와 최종 그림은 그대로) |
| `--show-frontiers` | (없음) | 정보 이득이 양수인 후보 칸을 덧그림(진단용, 실행에는 영향 없음) |
| `--mask-agent I` | (없음) | 에이전트 I의 실제 유효 행동 마스크를 덧그림(진단용) |
| `--reveal-gt` | (없음) | 숨겨진 실제 벽을 회색으로 표시(디버깅·설명 그림용) |
| `--no-cuda` | (GPU 사용) | CPU 강제 |

### 3.2 명령

```powershell
# 학습된 정책 + GIF + 프론티어/마스크 오버레이 (20 스텝)                          [검증]
& $RPY visualize_episode.py --policy trained --checkpoint checkpoints\best_masked_ippo_frontier.pth --steps 20 --gif --show-frontiers --mask-agent 0 --out-dir visualizations\trained_ep

# 프론티어 탐욕 기준선 (체크포인트 불필요)                                         [검증] (30 스텝, --gif 없이. --gif는 위 trained 명령으로 확인)
& $RPY visualize_episode.py --policy frontier --steps 100 --gif --out-dir visualizations\frontier_ep

# 무작위 기준선, 프레임 PNG 없이                                                   [검증] (10 스텝으로 확인)
& $RPY visualize_episode.py --policy random --steps 100 --no-frames --out-dir visualizations\random_ep

# 확률적 샘플링, 실제 벽 표시, 몰린 시작                                            [옵션]
& $RPY visualize_episode.py --policy trained --stochastic --reveal-gt --spawn-mode clustered --out-dir visualizations\trained_stoch

# 대규모 설정 오버라이드: 에이전트 16대 + 고장 프리셋 + 지도 크기, 진행 로그 10스텝마다     [옵션] (코드상 옵션 확인, 실행은 안 함)
& $RPY visualize_episode.py --policy trained --num-agents 16 --fault-preset shutdown_light --map-tiles 3x3 --steps 50 --log-every 10 --gif --out-dir visualizations\large_scale_ep
```

### 3.3 산출물 (`--out-dir` 아래)

| 파일 | 내용 |
| --- | --- |
| `frames/step_000.png` ... | 스텝별 프레임 (`--no-frames`이면 없음) |
| `episode.gif` | 프레임을 이은 애니메이션 (`--gif`일 때) |
| `initial_map.png` | 에피소드 시작 전(초기화 직후) 상태: 스폰 위치와 첫 라이다 스캔으로 알려진 영역 |
| `final_map.png` | 최종 탐사 지도와 로봇 궤적 |
| `known_map_final.npy` | 재생 끝의 팀 지도(`-1` 벽, `0` 미지, `1` 자유) |
| `trajectory.csv` | 스텝마다 팀 지표와, 에이전트별 위치·목표·보상(`agent<i>_reward`)·새로 밝힌 칸 몫(`agent<i>_discovered`, 같이 본 칸은 1/c, 합 = 그 스텝의 `new_free + new_obstacles`)·이동한 마이크로스텝(`agent<i>_moved`)·상태(`agent<i>_status`, 0 정상·1 구동부 고장·2 정지) |
| `coverage_curve.png`, `reward_curve.png` | 커버리지·보상 곡선 |
| `summary.json` | policy, checkpoint, seed, spawn_mode, steps, stop_reason, num_agents, initial_coverage, initial_positions, episode_reward, final_coverage, final_explored_free, free_space_total, total_invalid_goals, total_collisions, checkpoint_eval_stats, gif_speed, gif_frame_duration_ms |

### 3.4 다축 그리드 비교 스윕: `scripts/compare_episodes.py`

2026-09-29에 추가된 도구다. 정책 하나(학습된 체크포인트, 또는 규칙 기반 `frontier`/`random` 기준선)를 고정하고, **에이전트 수 x 고장 프리셋 x 지도 크기**로 이루어진 그리드의 각 칸마다 여러 시드로 에피소드를 끝까지 돌려(학습이나 그레디언트 갱신 없음) 에피소드별·칸별 통계를 저장한다. `visualize_episode.py`가 아니라 `episode_runtime`만 불러오는 완전 헤드리스 스크립트라 matplotlib을 전혀 쓰지 않는다(그림을 그리지 않는다).

### 3.5 `scripts/compare_episodes.py` 옵션

| 옵션 | 기본값 | 의미 |
| --- | --- | --- |
| `--policy trained\|frontier\|random` | trained | 그리드 전체에 고정해서 쓸 정책 |
| `--checkpoint PATH\|best\|last` | `best` | `trained`일 때 불러올 모델(`best`/`last` 축약, 또는 명시적 경로) |
| `--agent-counts N,N,...` | `4,16,64` | 그리드의 에이전트 수 축(쉼표로 구분한 양의 정수 목록) |
| `--fault-presets NAME,...` | `none,shutdown_light,actuator_light` | 그리드의 고장 프리셋 축. `none`, `shutdown_light`, `actuator_light`, `collision`, `mixed` 중에서 고른다 |
| `--conditions JSON\|PATH` | (지정 안 함) | `--fault-presets` 대신 쓰는 이름 붙은 조건 목록. `{"이름": {"fault_preset": ..., "fault_json": {...}, "comm_preset": ..., "comm_json": {...}}}` 형식의 JSON 문자열이나 `.json` 파일 경로(`{`로 시작하면 인라인 JSON, 아니면 경로로 취급 — 작업 디렉터리 기준으로 찾고 없으면 저장소 루트 기준으로도 찾는다, BOM 있는 파일도 읽는다). 각 키는 생략할 수 있다(고장 기본 `none`, 통신은 체크포인트 설정 유지 — `comm_json`만 주고 `comm_preset`을 생략하면 오류). `fault_json`/`comm_json`은 `train.py`의 `--fault-json`/`--comm-json`과 같은 방식으로 프리셋 위에 덮어쓴다. 조건 이름은 `agents=N,fault=<이름>,map=WxH` 셀 키에 그대로 들어가므로 영문자·숫자·`_.+-`만 허용된다. **인라인 JSON은 PowerShell 5.1에서 내부 따옴표가 지워져 그대로 전달되지 않는다 — Windows/PowerShell에서는 항상 `.json` 파일 경로를 쓴다** |
| `--map-tiles WxH,...` | `1x1,3x3,5x5` | 그리드의 지도 크기 축(타일 그리드, 예: `5x5`) |
| `--seeds-per-cell N` | 10 | 그리드 칸마다 돌릴 시드 개수(`--seed-base`부터 연속 정수로 N개) |
| `--seed-base N` | 0 | 시드 시작값 |
| `--execution-mode grid\|kinematic` | grid | 이동 실행 방식 |
| `--tag NAME` | (지정 안 함) | 결과를 저장할 하위 폴더 이름. 지정하지 않으면 `<정책>_<YYYYMMDD_HHMMSS>`로 자동 생성 |
| `--out-dir DIR` | `results/compare_episodes` | 결과 저장 상위 폴더(그 아래 `--tag` 폴더가 생긴다) |
| `--render-worst-n N` | 0 | 스윕이 끝난 뒤 `--render-metric` 기준으로 가장 나쁜 에피소드 N개를 다시 렌더링하도록 의도된 옵션이다. **다만 코드 주석에 따르면 기본이 아닌 에이전트 수/고장 프리셋/지도 크기 조합에 대해서는 `visualize_episode.py`로 실제 재렌더링까지 연결되어 있지 않다(`visualize_episode.py`에 해당 오버라이드 인자가 없었기 때문 — 3.1절의 `--num-agents`/`--fault-preset`/`--map-tiles` 추가로 전제는 바뀌었지만, `compare_episodes.py` 쪽 연결 코드는 아직 목록만 stdout에 출력한다)** |
| `--render-metric FIELD` | `final_coverage` | 위 정렬 기준으로 쓸 `episodes.jsonl`의 필드 이름 |
| `--no-cuda` | (GPU 사용) | CPU 강제 |

### 3.6 산출물 (`--out-dir`/`--tag` 아래, 기본 `results/compare_episodes/<정책>_<타임스탬프>`)

| 파일 | 내용 |
| --- | --- |
| `grid.json` | 그리드 정의(에이전트 수·고장 프리셋·지도 크기 목록), 칸당 시드 수, 정책/체크포인트, `execution_mode`, 실행 당시 git 커밋 해시(`git rev-parse HEAD`, 실패하면 `null`), 시작 시각 |
| `episodes.jsonl` | (칸, 시드) 조합마다 한 줄씩, 원본 에피소드 지표. `steps`, `episode_reward`, `final_coverage`, `total_invalid_goals`, `total_collisions`, `collision_counts`(wall/agent/dynamic), `outcome`(success/fleet_lost/truncated_horizon), `agent_travel_cells_approx`, `agent_status_fraction`, `condition`(조건 이름), `fault_json`, `comm_preset`, `faults_enabled`, `fault_rate_per_agent_step`, `comm_components_mean`, `expected_fault_events_nominal`(이 에피소드의 실제 스텝 수 기준), `observed_fault_events` 등에 더해 **`scaling_term_sums`**를 포함한다. 이는 `env.TEAM_SCALING_ELIGIBLE_TERMS`(`success_bonus`, `frontier_utility_coef`, `progress_coef`, `social_margin_bonus`)에 대해 에피소드 동안 누적한, 팀 스케일이 이미 적용된 팀 합계다(`env.py`의 `track_scaling_terms` 계측). `mean(rewards)`만으로는 볼 수 없는 "에이전트 수가 늘어도 팀 보상 총합이 선형으로 스케일하는지" 점검(`--agent-counts` 스윕으로 확인하는 cross-N invariance 체크)이 이 필드의 목적이다. 스텝 수로 나눈 `scaling_term_sums_per_step`도 같이 기록되는데, 에이전트 수가 많을수록 목표 커버리지 도달이 빨라 에피소드 길이 자체가 짧아지는 효과를 통제하기 위해서다 |
| `summary.json` | 칸별로 하나씩. `coverage`, `episode_reward`, `steps`, `invalid_goals`, `collisions`, `travel_cells_avg`, `scaling_term_sums`, `scaling_term_sums_per_step`의 평균/표준편차/최솟값/최댓값, `outcomes` 카운트, `expected_fault_events_total_nominal`, `observed_fault_events_total`, 그리고 `underpowered`/`high_variance` 플래그. `underpowered`는 고장이 켜진 칸에서만 켜진다. 무작위 고장 확률이 있으면 기대 건수(`agent_count x 실제 에피소드 스텝 x (shutdown_rate + actuator_rate)`의 평균 x `seeds_per_cell`, `fault_json` 반영)가, 확률 없이 충돌 고장·마모·결정적 주입만 있으면 관측된 고장 수가 5.0 미만일 때 켜진다. 2026-09-30 이전에는 실제 스텝 대신 `max_episode_steps`를 써서 에피소드가 일찍 끝나는 64대에서 기대 건수를 약 6.7배 크게 봤다. `high_variance`는 커버리지의 변동계수(표준편차/평균)가 0.15를 넘을 때 켜진다. 같은 날 안에 두 가지를 더 고쳤다: (1) 기대 건수 계산이 `hazard_growth`(스텝이 지날수록 확률이 커지는 설정)를 무시해 AH/ACH/AWH/ACWH류 조건에서 기대 건수를 과소평가했던 것을 `sim2d/faults.py`의 스텝별 성장 배율을 그대로 합산하도록 고쳤고, (2) 확률 기반 고장에 `collision_breakdown`이나 `wear_enabled`가 같이 켜진 조건(AC/AW/ACW류)은 확률식이 충돌·마모 발생을 반영하지 못하므로 `underpowered`를 `max(기대 건수, 관측 건수) < 5.0`으로 판정한다 |
| `summary.csv` | `summary.json`을 표로 펼친 것(표준 라이브러리 `csv`만 사용, pandas 없음) |

### 3.7 명령

```powershell
# 정책 문서의 기본 예시 그대로: 에이전트 4/16/64대 x 고장 3종 x 지도 3종, 칸마다 시드 10개     [옵션] (스크립트 자체 예시, 실행 확인 안 함)
& $RPY scripts\compare_episodes.py --checkpoint best --agent-counts 4,16,64 --fault-presets none,shutdown_light,actuator_light --map-tiles 1x1,3x3,5x5 --seeds-per-cell 10
# 이름 붙은 고장/통신 조건으로 평가(학습 중 평가 시드와 겹치지 않게 --seed-base 20000)
& $RPY scripts\compare_episodes.py --checkpoint model\<이름>\last_masked_ippo_frontier.pth --agent-counts 16 --map-tiles 5x5 --seeds-per-cell 20 --seed-base 20000 --conditions docs\large_scale\conditions_fault_screen.json
```

---

## 4. 로그 분석: `analyze_logs.py`

`runs/*/metrics.csv`(없으면 구형 `logs/*.log`)를 읽어 요약과 학습 곡선을 만든다.

| 옵션                     | 기본값               | 의미                                                   |
| ------------------------ | -------------------- | ------------------------------------------------------ |
| `inputs ...` (위치 인자) | `runs`와 `logs` 전체 | run 폴더,`metrics.csv`, `.log` 파일, 또는 그 상위 폴더 |
| `--out-dir DIR`          | `analysis_outputs`   | 요약·PNG 저장 폴더                                     |
| `--smooth N`             | 7                    | 학습 곡선 이동평균 창 크기                             |

```powershell
# 모든 run/log 분석                                                                [검증]
& $RPY analyze_logs.py --out-dir analysis_outputs

# 특정 run만 비교 (비교용 폴더는 따로 지정해 기본 결과를 덮어쓰지 않는다)           [옵션]
& $RPY analyze_logs.py runs\masked_ippo_frontier_20260917_100839 runs\masked_ippo_frontier_20260905_152258 --out-dir analysis_compare --smooth 5
```

산출물: `summary.txt`, `summary.json`(run별 마지막 update·보상·커버리지, 최근 10개 평균, 평가 최고 커버리지·보상과 그 update 등)과 `train_reward.png`, `train_coverage.png`, `train_policy_loss.png`, `train_value_loss.png`, `train_entropy.png`, `train_approx_kl.png`, `train_invalid_collisions.png`, `eval_reward.png`, `eval_coverage.png`, `eval_steps.png`.

---

## 5. 저장소 스킬 스크립트 (`.claude/skills/`)

Claude Code에서는 `/spec-sync`, `/viz-compare`, `/train-run`, `/analyze-run`으로 부른다. `spec-sync`와 `viz-compare`는 스크립트가 있어 직접 실행할 수 있고, `train-run`과 `analyze-run`은 스크립트 없이 2·4절의 명령을 조합하는 절차서다. Codex용 사본이 `.agents/skills/`에 있다. 이 디렉터리들은 `.gitignore` 대상이라 저장소에는 없고 로컬 체크아웃에만 있다.

### 5.1 `spec-sync`: 물리 상수 일치 검사

`deploy/marl/marl_explore/config.py`(기준)와 `isaac_marl/shared_spec.py`가 ROBOT_TYPE, CELL, K, MAX_GOAL_COST, COVER_THRESH, COSTMAP, LIDAR, V_MAX, W_MAX, SPAWNS_WORLD에서 일치하는지 본다. 표준 라이브러리만 쓰므로 어느 파이썬으로도 된다.

```powershell
& $RPY .claude\skills\spec-sync\check_spec.py        # [검증] 결과: RESULT: in sync
```

`OK`면 일치, `DRIFT`면 상수가 어긋난 것(버그 가능성)이며 종료 코드가 0이 아니다. 물리 상수를 고치기 전후에 실행한다. 보상 가중치, 격자 크기 같은 설계 상수는 서브시스템마다 달라도 되므로 참고용으로만 출력한다.

### 5.2 `viz-compare`: 세 정책 나란히 비교

같은 시드·스텝으로 `trained`, `frontier`, `random`을 차례로 돌리고 커버리지·보상·스텝 표를 출력한다.

| 옵션                             | 기본값                                      | 의미                                                  |
| -------------------------------- | ------------------------------------------- | ----------------------------------------------------- |
| `--checkpoint PATH`              | `checkpoints/best_masked_ippo_frontier.pth` | trained용 체크포인트                                  |
| `--steps N`                      | 100                                         | 에피소드 스텝                                         |
| `--seed S`                       | (지정 안 함)                                | 정책 간 에피소드를 맞추려면 지정                      |
| `--spawn-mode random\|clustered` | (지정 안 함)                                | 시작 방식                                             |
| `--out-root DIR`                 | `visualizations/compare`                    | `trained/`, `frontier/`, `random/` 하위 폴더가 생김   |
| `--no-gif`                       | (GIF 생성)                                  | GIF 생략(빠름).**cp949 콘솔에서는 9절의 우회가 필요** |

```powershell
# 세 정책 비교 표 + GIF                                                            [검증] (20 스텝으로 확인)
& $RPY .claude\skills\viz-compare\run_compare.py --checkpoint checkpoints\best_masked_ippo_frontier.pth --steps 100 --seed 7 --out-root visualizations\compare

# GIF 생략 (UTF-8 모드 필요. 없으면 표 출력에서 UnicodeEncodeError)                [검증] (20 스텝으로 확인)
$env:PYTHONUTF8 = "1"; & $RPY .claude\skills\viz-compare\run_compare.py --steps 100 --seed 7 --no-gif
```

참고: 지금 체크포인트는 2 update 모델이라 비교 결과(20 스텝, 시드 7: trained 커버리지 0.587, frontier 0.694, random 0.469)를 학습 성능으로 해석하면 안 된다.

---

## 6. 3D 월드: Isaac Lab + `isaac_marl`

`isaac_marl`은 Deploy 3D 월드(`tesla_world_ketg_4`, 박스 콜라이더 221개를 SDF에서 재구성)에서 LoCoBot 3대와 Stretch 1대를 저수준 속도 `[v, w]`로 움직이는 Isaac Lab 태스크다. 태스크 ID는 `Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0`.

공통 사항:

- 위의 `$IPY`로 실행한다. `conda activate`는 필요 없다.
- 첫 기동에서 Omniverse EULA에 동의해야 했고 이미 완료되어 이후에는 묻지 않는다.
- Kit 부팅에 수십 초가 걸린다. 스크린샷 1장 기준 이 머신에서 1분 안팎이었다.
- 로그에 `[Error] ... Failed to import python module isaaclab_tasks ... DLL load failed while importing _errors`가 나올 수 있다. `screenshot_world.py`와 `view_world.py`는 `isaaclab_tasks`가 필요 없어 무시해도 된다(`train.py`에는 이미 수정 반영됨, 9절).

### 6.1 `screenshot_world.py`: 월드 렌더 → PNG

월드를 재구성하고 로봇을 놓고 카메라를 맞춰 렌더한 뒤 PNG를 저장하고 스스로 종료한다. GUI 모드로 동작하므로 창이 잠깐 뜬다(이 Isaac Sim 5.1에서는 헤드리스 이미지 캡처가 안 된다). 진행 상황과 오류는 `isaac_marl\outputs\_screenshot_status.txt`에도 남는다.

| 옵션                             | 기본값                   | 의미                                                                            |
| -------------------------------- | ------------------------ | ------------------------------------------------------------------------------- |
| `--view hero\|top`               | hero                     | `hero`는 로봇 한 대 근처 3/4 시점, `top`은 지도 전체와 4대 편대를 위에서        |
| `--spawn_index 0..3`             | 0                        | hero에서 볼 로봇(0~2 LoCoBot, 3 Stretch)                                        |
| `--robot proxy\|jetbot\|carter`  | proxy                    | `proxy`는 Deploy 치수를 맞춘 대용 로봇. jetbot/carter는 오프라인이라 쓸 수 없음 |
| `--output PATH`                  | `isaac_marl\outputs\...` | 저장 PNG 경로                                                                   |
| `--max_boxes N`                  | 0 (전부)                 | 월드 박스 개수 제한(빠른 확인용)                                                |
| `--settle_steps N`               | 40                       | 캡처 전에 렌더할 프레임 수                                                      |
| `--cam_back M`, `--cam_height M` | 2.0, 5.0                 | hero 카메라의 로봇 뒤 거리·높이(m)                                              |
| `--width W`, `--height H`        | 1280, 720                | 해상도                                                                          |
| Isaac Lab 공통 인자              |                          | `--device` 등 (`AppLauncher`가 추가)                                            |

```powershell
# 기본: hero 시점, 스폰 0                                                          [검증]  -> isaac_marl\outputs\deploy_world_proxy.png
& $IPY isaac_marl\scripts\screenshot_world.py --robot proxy

# 지도 전체를 위에서, 저장 경로 지정                                                [검증]
& $IPY isaac_marl\scripts\screenshot_world.py --view top --output isaac_marl\outputs\world_top.png

# Stretch 근처 시점                                                                [검증]
& $IPY isaac_marl\scripts\screenshot_world.py --view hero --spawn_index 3 --output isaac_marl\outputs\stretch.png
```

`--output`은 상위 폴더가 이미 있는 경로로 준다(없는 폴더는 확인하지 않았다). 옵션 없이 `--view top`만 주면 README 기준으로 `isaac_marl\outputs\deploy_world_top.png`에 저장된다(이 저장 이름은 직접 확인하지 않음).

### 6.2 `view_world.py`: 인터랙티브 뷰어

Isaac Sim GUI를 열어 월드와 편대를 자유롭게 돌려본다. `--headless`를 주지 않는다(스크립트가 GUI로 고정). 마우스 오른쪽 버튼을 누른 채 WASD로 비행, Alt+왼쪽 드래그로 궤도 회전, 휠로 확대, **P**로 `isaac_marl\outputs\manual_NNN.png` 저장, 창을 닫으면 종료. 사람이 조작해야 해서 실행 검증은 하지 않았다 [옵션].

| 옵션                      | 기본값   | 의미                                                     |
| ------------------------- | -------- | -------------------------------------------------------- |
| `--view top\|fleet\|hero` | top      | 시작 카메라: 전체 지도 / 편대 3/4 시점 / 로봇 한 대 근처 |
| `--spawn_index 0..3`      | 0        | hero에서 볼 로봇                                         |
| `--max_boxes N`           | 0 (전부) | 월드 박스 제한(빠른 로딩)                                |

```powershell
& $IPY isaac_marl\scripts\view_world.py --view fleet
```

### 6.3 `isaac_marl\scripts\train.py`: 3D 태스크 학습 [업로드 필요]

Isaac Lab의 skrl 학습 스크립트에 이 저장소 태스크를 등록해서 위임한다. 아래 옵션은 모두 Isaac Lab 스크립트의 것이다.

| 옵션                                              | 기본값                                                 | 의미                                                                                         |
| ------------------------------------------------- | ------------------------------------------------------ | -------------------------------------------------------------------------------------------- |
| `--task ID`                                       | `Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0` (자동 추가) | 태스크                                                                                       |
| `--algorithm PPO\|IPPO\|MAPPO\|AMP`               | PPO                                                    | 이 태스크의 설정 파일은`agents\skrl_mappo_cfg.yaml`, `skrl_ippo_cfg.yaml`. 문서 예시는 MAPPO |
| `--num_envs N`                                    | 태스크 설정 16                                         | 병렬 환경 수. 환경별 월드 복제가 아직 TODO라 크게 올리지 않는다                              |
| `--headless`                                      | (GUI)                                                  | 창 없이 실행                                                                                 |
| `--seed S`                                        | 설정 파일(42)                                          | 시드                                                                                         |
| `--max_iterations N`                              | 설정 파일                                              | 학습 반복 수                                                                                 |
| `--checkpoint PATH`                               | (없음)                                                 | 이어서 학습할 체크포인트                                                                     |
| `--video`, `--video_length`, `--video_interval`   | 꺼짐, 200, 2000                                        | 학습 중 영상 기록                                                                            |
| `--agent NAME`, `--distributed`, `--ml_framework` |                                                        | 에이전트 설정 진입점, 다중 GPU, torch/jax                                                    |

```powershell
# 로봇 USD 위치를 환경변수로 지정한 뒤 (environment 업로드 후의 경로)
$env:LOCOBOT_USD = "C:\AIMLAB\projects\MA-SLAM-Goal-Selection\environment\rrt_marl\usd\locobot_wx250s.usd"
$env:STRETCH_USD = "C:\AIMLAB\projects\MA-SLAM-Goal-Selection\environment\rrt_marl\usd\stretch.usd"

# 스모크 → 정상이면 num_envs 확대
& $IPY isaac_marl\scripts\train.py --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 --algorithm MAPPO --headless --num_envs 1
& $IPY isaac_marl\scripts\train.py --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 --algorithm MAPPO --headless --num_envs 16
```

**현재 상태:** 로봇 USD가 없어 태스크 등록, Hydra 설정 해석, 환경 생성, 씬 구성까지 진행한 뒤 `FileNotFoundError: No robot USD for type 0. Set the LOCOBOT_USD env var ...`로 멈춘다(2026-09-17 확인, 예상된 정지). 이 코드는 아직 "구조 스캐폴드"이고, USD가 생겨도 다음을 확인해야 한다: `robots.py` 29~32행의 바퀴 관절 이름(`left_wheel_joint`/`right_wheel_joint`)과 `env.py`의 LiDAR `prim_path`가 실제 USD와 맞는지(미검증, 자리표시자).

부작용: Hydra가 실행한 폴더의 `outputs\<날짜>\<시각>\`에 `.hydra`와 `hydra.log`를 만든다. 저장소 루트에서 실행하면 루트 `outputs\`가 생기고 `.gitignore`에 없어 untracked로 보인다.

### 6.4 `isaac_marl\scripts\play.py`: 학습된 3D 정책 실행 [업로드 필요]

Isaac Lab의 skrl `play.py`로 위임한다. 옵션은 `--task`, `--algorithm`, `--num_envs`, `--checkpoint`, `--video`, `--video_length`, `--real-time`(가능하면 실시간 속도로), `--seed` 등이다.

```powershell
& $IPY isaac_marl\scripts\play.py --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 --algorithm MAPPO --num_envs 1 --checkpoint <체크포인트 경로>
```

3D 학습 체크포인트가 아직 없고 로봇 USD도 필요해서 실행하지 않았다.

### 6.5 환경변수

| 변수                         | 기본값        | 의미                                                                     |
| ---------------------------- | ------------- | ------------------------------------------------------------------------ |
| `LOCOBOT_USD`, `STRETCH_USD` | (비어 있음)   | 로봇 USD 파일 경로. 비어 있으면 위`FileNotFoundError`                    |
| `ISAACLAB_PATH`              | `C:\IsaacLab` | Isaac Lab 소스 위치(`train.py`, `play.py`가 skrl 스크립트를 여기서 찾음) |

---

## 7. 테스트: `pytest`

`isaac_marl`에만 테스트가 있다. 루트 2D 시뮬에는 테스트가 없고 학습·시각화·분석을 돌려서 확인한다. 저장소 루트에서 실행한다.

```powershell
# 전체 (약 3분)                                                                    [검증]
& $IPY -m pytest isaac_marl\tests -q

# active3d 계약·합성 데이터 테스트만 (약 10초)                                     [검증]
& $IPY -m pytest isaac_marl\tests\a3d -q

# active3d 코드 구문 검사                                                          [검증] 종료 코드 0
& $IPY -m compileall -q isaac_marl\isaac_marl\active3d
```

현재 결과와 원인:

| 범위        | 결과                                                     |
| ----------- | -------------------------------------------------------- |
| 전체        | 763 통과, 6 실패, 70 오류, 1 건너뜀, 서브테스트 476 통과 |
| `tests\a3d` | 117 통과, 2 실패, 3 오류, 서브테스트 55 통과             |

오류·실패는 `environment\rrt_marl\map_pohang_open.pgm` 같은 벤더 트리 파일이 없어서 생긴 것으로 확인·추정된다(샘플 확인은 전부 그 파일의 `FileNotFoundError`). `environment/` 업로드 후 다시 돌려 사라지는지 본다.

`import isaac_marl` 확인을 저장소 루트에서 하면 바깥 `isaac_marl\` 폴더가 먼저 잡혀 태스크가 등록되지 않는다. 그런 확인은 저장소 밖 폴더에서 한다.

---

## 8. 진단 도구: `isaac_marl\tools\`

59개 스크립트가 있다. 대부분은 특정 연구 과제(TASK-0xx, TERRA-0xx)의 증거를 만들거나 검증하는 도구다. 상당수가 "정확히 한 번만 실행", "불변 산출물 생성" 같은 프로토콜을 따르고, Codex용 저장소 지침(`AGENTS.md`, 저장소에서는 제외됨)은 명시적 승인 없이 학습·평가·시뮬레이션·롤아웃을 시작하지 말고 과제마다 `docs/research/logs/`에 로그를 남기라고 규정한다. 그러니 이름만 보고 실행하지 말고 해당 과제 문서를 먼저 읽는다. 47개는 argparse가 있어 `--help`로 옵션을 볼 수 있고, 나머지 12개(`build_*` 3개, `diagnose_*` 9개)는 인자 없이 실행된다.

접두사별 분류 (Isaac/`environment/` 열은 소스 문자열 기준의 추정):

| 접두사                  | 개수 | 하는 일                                                                                | Isaac 필요 | `environment/` 참조 |
| ----------------------- | ---- | -------------------------------------------------------------------------------------- | ---------- | ------------------- |
| `build_*`               | 4    | 고정 맵 스폰 스위트, 평가 계획, 학습/검증 스폰 분할 생성                               | 0개        | 4개                 |
| `capture_*`             | 5    | 스폰 시나리오를 reset 전용 API로 캡처, 후보 진단, Isaac 월드 가시성 캡처               | 1개        | 5개 모두            |
| `compare_*`             | 3    | 저장된 산출물 쌍을 비교                                                                | 없음       | 1개                 |
| `diagnose_*`            | 9    | 합성 데이터·벤더 reset 진단 (할당, 매칭, joint-Q, 관측 스냅샷)                         | 없음       | 5개                 |
| `evaluate_*`            | 1    | joint-Q 스모크 체크포인트 재검증                                                       | 0개        | 1개                 |
| `inspect_*`, `probe_*`  | 6    | Isaac 실행 환경, 로봇 USD 물리 사양, 구동 결합, 안정성, 접촉을 측정                    | 6개        | 5개                 |
| `plot_*`, `visualize_*` | 5    | 저장된 결과로 그림 생성(방 분할, 커버리지 그래프, 학습 곡선)                           | 없음       | 2개                 |
| `record_*`              | 1    | 체크포인트를 재생해 Isaac RGB 영상 기록                                                | 1개        | 1개                 |
| `run_*`                 | 10   | 기준선·joint-Q 학습·스모크·전략 에피소드 실행                                          | 5개        | 5개                 |
| `validate_*`            | 3    | 스폰 스위트·분할 증거 검증                                                             | 없음       | 2개                 |
| `verify_*`              | 10   | 저장된 증거의 독립 검증                                                                | 없음       | 2개                 |
| 기타                    | 2    | `agent_snapshot.py`(작업공간 소유권 감사), `aggregate_spawn_suite_evaluation.py`(집계) | 없음       | 1개                 |

**지금 실행 가능한 것 (합성 데이터, stdout에 JSON만 출력, 파일을 쓰지 않음)** [검증]:

```powershell
& $IPY -B isaac_marl\tools\diagnose_exact_matching.py       # 실제 규모(배치 512, 로봇 4, 열 36)의 합성 데이터로 정확 매칭 지연 측정
& $IPY -B isaac_marl\tools\diagnose_greedy_sequential.py    # 순차 탐욕 할당의 순서 민감도(24가지 순서)와 지연 측정
& $IPY -B isaac_marl\tools\diagnose_matching_problem.py     # 매칭 문제 조립 -> 정확 해 -> 디코드 파이프라인 지연 측정
& $IPY -B isaac_marl\tools\diagnose_heuristic_utility.py    # 휴리스틱 유틸리티 기준선을 CPU/CUDA에서 결정론적으로 진단
```

`-B`는 `.pyc`를 쓰지 않게 하는 옵션이다. 나머지 도구 중 `environment/`를 참조하는 것은 업로드 전에는 실행해도 파일 없음으로 실패한다.

---

## 9. 자주 겪는 문제

| 증상                                                                                                  | 원인                                                                                                                  | 해결                                                                                                                                                    |     |
| ----------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | --- | --- |
| `UnicodeEncodeError: 'cp949' codec can't encode ...`                                                  | 콘솔이 cp949인데 스크립트가 특수문자 출력.`viz-compare`를 `--no-gif`로 돌리면 표의 `—`에서 발생(기본 GIF 실행은 정상) | `$env:PYTHONUTF8 = "1"`을 먼저 설정하고 실행. 새 스크립트는 ASCII만 출력                                                                                |     |
| `python`/`pip`가 엉뚱한 환경으로 감                                                                   | 이 머신의 PowerShell 프로필이 다른 도구의 venv를 PATH 앞에 둠                                                         | 항상`$RPY`/`$IPY` 전체 경로 사용. `conda activate`를 PowerShell에서 쓰지 않음                                                                           |     |
| Kit 로그에`Failed to import python module isaaclab_tasks ... DLL load failed while importing _errors` | Kit이 부팅한 뒤`h5py`를 불러오면 Kit 번들 DLL과 충돌                                                                  | `isaac_marl\scripts\train.py`는 맨 앞에서 `import h5py`를 먼저 해서 해결됨. 태스크 레지스트리를 쓰는 새 스크립트도 `AppLauncher`보다 먼저 `import h5py` |     |
| `FileNotFoundError: No robot USD for type 0`                                                          | `LOCOBOT_USD`/`STRETCH_USD` 미설정, USD 파일 없음                                                                     | `environment/` 업로드 후 6.3절대로 설정                                                                                                                 |     |
| pytest에서`FileNotFoundError: ...map_pohang_open.pgm`                                                 | `environment/` 없음                                                                                                   | 업로드 후 재실행                                                                                                                                        |     |
| `ModuleNotFoundError: No module named 'isaaclab'`                                                     | `$RPY`로 Isaac 스크립트를 실행함                                                                                      | `$IPY`로 실행                                                                                                                                           |     |     |
| 학습 시작이 매우 느림                                                                                 | 첫 호출의 Numba JIT                                                                                                   | 한 번 컴파일되면 캐시됨                                                                                                                                 |     |
| 학습 후 이전 체크포인트가 사라짐                                                                      | 체크포인트 파일명이 고정                                                                                              | 2.3절 주의. 학습 끝나면 복사해 둠                                                                                                                       |     |
| Isaac 창이 안 닫히거나 종료가 오래 걸림                                                               | GUI 모드의`close()`가 지연될 수 있음                                                                                  | `screenshot_world.py`는 저장 후 강제 종료함. 다른 GUI 스크립트는 창을 직접 닫음                                                                         |     |
| 저장소 루트에`outputs\` 폴더가 생김                                                                   | Isaac Lab 학습 스크립트의 Hydra 출력                                                                                  | 삭제하거나`.gitignore`에 추가                                                                                                                           |     |

---

## 10. 이 머신에서 실행할 수 없는 것: Deploy 파이프라인 [불가]

`deploy\`의 셸 스크립트는 Linux + Docker + ROS Noetic + Gazebo를 전제로 한다. 이 머신에는 WSL2와 Docker가 없어서 실행할 수 없다(설치는 별도 결정 사항). 각 스크립트의 기능은 헤더 주석 기준이며 실행해 보지 않았다. 순서와 옵션은 [deploy/README.md](../deploy/README.md)를 따른다.

| 스크립트                           | 실행 위치           | 기능                                                                                                                                                                                                                                                     |
| ---------------------------------- | ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `1_build_base_image.sh`            | 호스트              | Multi-Agent-Simulator를 받아 베이스 이미지(ROS Noetic + Gazebo + LoCoBot/Interbotix + Stretch + tesla world) 빌드. CUDA=1이 기본이며 렌더링 가속용(정책 추론은 CPU라 필수 아님)                                                                          |
| `2_run_container.sh`               | 호스트              | 배포 컨테이너 생성·시작, 호스트 폴더를`/mnt`로 링크                                                                                                                                                                                                      |
| `3_install_packages.sh`            | 컨테이너 내부(root) | 로봇 인프라(init.sh: LoCoBot + create3 + ros1_bridge + Gazebo 모델/월드, stretch_ros)와 MARL 패키지(ROS 의존 + PyTorch CPU) 설치. 수십 분, 네트워크 필요                                                                                                 |
| `4_setup_marl.sh`                  | 컨테이너 내부       | Deploy 번들에서`~/catkin_ws_exploration`을 구성하고 `catkin_make`                                                                                                                                                                                        |
| `5_run_marl.sh`                    | 컨테이너 내부       | 로봇 스택(Gazebo, LoCoBot 3대, Stretch, rtabmap SLAM, move_base)과 프론티어 파이프라인, 학습된 MARL 정책(`deploy/marl/weights/agent_4000.pt`)을 실행. 옵션은 환경변수로 덮어씀. `DRY_RUN=true ./5_run_marl.sh`는 정책 결정만 로그에 남기고 주행하지 않음 |
| `stop_marl.sh`                     | 컨테이너 내부       | Gazebo, 로봇 스택, 프론티어, marl_assigner, RViz, roscore까지 전부 정지                                                                                                                                                                                  |
| `env\setup_4robots_exploration.sh` | 컨테이너 내부       | `roslaunch` 전에 `source`하는 ROS 경로 설정                                                                                                                                                                                                              |

`deploy\marl\marl_explore\`(2D 격자 환경, 프론티어, 플래너, 모델)와 학습된 가중치 `deploy\marl\weights\agent_{3000,4000,5000}.pt`는 이 머신에 있다.

---

## 11. 더 읽을 문서

| 문서                                                                                                | 내용                                             |
| --------------------------------------------------------------------------------------------------- | ------------------------------------------------ |
| [README.md](../README.md)                                                                           | 루트 2D 시뮬의 설계와 명령                       |
| [isaac_marl/README.md](../isaac_marl/README.md), [assets/README.md](../isaac_marl/assets/README.md) | 3D 태스크와 로봇 USD 준비                        |
| [LOCAL_ENV_REPORT.md](LOCAL_ENV_REPORT.md)                                                          | 이 머신의 설치 내역, 업로드 목록, 검증 기록      |
| [vendor/THIRD_PARTY_ENVIRONMENT.md](vendor/THIRD_PARTY_ENVIRONMENT.md)                              | `environment/` 서드파티 트리의 출처와 무결성 기록 |
