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

Numba로 만든 2D 격자 세계에서 로봇 4대가 지도를 탐사한다. 정책이 고른 목표 지점으로 A\*가 이동시키고, 파라미터를 공유하는 마스킹 IPPO로 학습한다. 행동은 "알려진 자유 공간에서 도달 가능하고 정보 이득이 있는 프론티어 칸"으로만 제한된다(자세한 설계는 [README.md](../README.md)).

### 2.1 옵션

| 옵션                             | 기본값     | 의미                                                                                   |
| -------------------------------- | ---------- | -------------------------------------------------------------------------------------- |
| `--total-updates N`              | **50000**  | 학습 update 횟수. 1 update = 환경 128 스텝 수집 + PPO 4 epoch 갱신. README 예시는 2000 |
| `--rollout-steps N`              | 128        | update마다 수집할 스텝 수                                                              |
| `--eval-interval K`              | 25         | K update마다 평가 에피소드 5개를 돌려`eval` 지표 기록                                  |
| `--seed S`                       | 7          | 난수 시드                                                                              |
| `--spawn-mode random\|clustered` | random     | 시작 위치.`clustered`는 로봇이 한 곳에 몰려 시작하는 더 어려운 설정                    |
| `--no-cuda`                      | (GPU 사용) | CPU 강제. 지정하지 않으면 CUDA가 있으면 GPU                                            |

학습률·엔트로피 계수 등 나머지 하이퍼파라미터는 명령줄 옵션이 없다. `train.py`의 `PPOConfig`(21~50행)를 직접 고친다.

### 2.2 명령

```powershell
# 스모크: 2 update만 돌려 동작 확인 (GPU 사용 여부는 로그의 device=cuda로 확인)   [검증]
& $RPY train.py --total-updates 2 --eval-interval 100

# 짧은 학습 (README 기본 예시)                                                     [옵션]
& $RPY train.py --total-updates 2000 --eval-interval 25

# 더 어려운 협조 설정                                                              [옵션]
& $RPY train.py --spawn-mode clustered --total-updates 2500

# 시드 3개를 차례로 (같은 체크포인트 파일을 덮어쓰므로 아래 주의 참고)              [옵션]
foreach ($s in 0,1,2) { & $RPY train.py --total-updates 2000 --seed $s }
```

첫 실행은 Numba가 A\*, LiDAR, 도달성 계산을 JIT 컴파일해서 느리다. 이후에는 캐시된다.

### 2.3 산출물 (`runs/`, `logs/`, `checkpoints/`는 `.gitignore` 대상)

| 경로                                         | 내용                                                                                                                                |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `runs/masked_ippo_frontier_<시각>/train.log` | 사람이 읽는 로그 (5 update마다 한 줄, 평가 결과 포함)                                                                               |
| `runs/.../config.json`                       | 그 실행의`PPOConfig` 전체                                                                                                           |
| `runs/.../metrics.csv`, `metrics.jsonl`      | update마다`train` 행, 평가 때마다 `eval` 행 (reward, coverage, invalid_goals, collisions, policy/value loss, entropy, approx_kl 등) |
| `logs/masked_ippo_frontier_<시각>.log`       | 구형 텍스트 로그 사본                                                                                                               |
| `checkpoints/best_masked_ippo_frontier.pth`  | 평가 커버리지가 가장 좋았던 모델                                                                                                    |
| `checkpoints/last_masked_ippo_frontier.pth`  | 학습이 끝까지 돈 뒤의 마지막 모델                                                                                                   |

**체크포인트 주의 (코드 `train.py` 375~404행 기준):**

- 파일 이름이 고정이라 새 실행이 이전 결과를 **덮어쓴다**. 보존하려면 학습 후 바로 다른 이름으로 복사한다.
- `best`의 "최고" 기준은 그 실행 안에서만 비교한다. 새 실행의 첫 평가는 항상 저장되므로, 이전 실행의 `best`가 더 좋았어도 덮어쓴다.
- `last`는 루프가 끝까지 돌았을 때만 저장된다. 도중에 Ctrl+C로 끊으면 `best`만 남는다.
- 지금 저장된 체크포인트와 `runs/` 세 개는 모두 **2 update짜리 스모크 실행** 결과다(각 run의 train 행이 2개). 학습된 정책으로서 의미가 있는 것은 아직 없다. 같은 시드(7)로 2 update를 두 번 돌리면 지표가 완전히 같게 나온다(재현성 확인).

### 2.4 대규모 설정(1~128대)과 노트북

지도는 이웃한 타일이 벽 한 겹을 공유하는 246x146(5x5 타일)이고, 통로는 세로 벽 2개·가로 벽 3개가 균등 간격이다. 자세한 규칙은
[docs/large_scale/README.md](large_scale/README.md)를 본다.

- **환경**: conda `env_2dsimul`(Python 3.11, torch 2.13+cu126) 또는 프로젝트 `.venvs`. 만드는 명령은 [notebooks/README.md](../notebooks/README.md)에 있다.
- **노트북**: `notebooks/01_train_2d_ippo.ipynb`를 위에서부터 실행한다(설정 → 지도·에이전트 그림 → 계획법·제어기 미리보기 → 스모크 → 학습).
  기본은 `DRY_RUN = True`라 학습이 시작되지 않는다. **코드를 고친 뒤에는 커널을 재시작**해야 반영된다(셀 재실행으로는 옛 코드가 남는다).
- **명령줄**: 노트북의 5절이 같은 명령을 출력해 준다.

```powershell
# 4대, 246x146 지도, 로컬 관측 + KNN + 보조 벡터, 보상 v2로 2 update 스모크          [검증] (CPU, 첫 실행 컴파일 포함 약 33초)
python train.py --num-agents 4 --map-tiles 5x5 --obs-mode local --neighbor-obs knn --knn-k 8 --aux-obs --reward-preset v2 --total-updates 2 --rollout-steps 8 --minibatch-size 16 --eval-interval 1 --num-eval-episodes 1 --max-episode-steps 30 --no-cuda
```

- 큰 설정은 `--obs-mode local`을 쓴다. `map` 관측은 롤아웃 버퍼 추정이 8 GiB를 넘으면(기본 롤아웃에서 94대부터) `train.py`가 거부한다.
- 스모크도 `checkpoints/`의 고정 이름 파일을 덮어쓴다. 노트북의 11절은 실행 전에 `checkpoints/backups/<시각>/`로 복사해 둔다.
- 학습을 실제로 오래 돌린 결과는 아직 없다(스모크와 환경 시험만 했다).

---

## 3. 에피소드 시각화: `visualize_episode.py`

학습된 정책, 프론티어 탐욕 기준선, 무작위 유효 목표 기준선 중 하나로 한 에피소드를 굴리고 결과를 저장한다.

### 3.1 옵션

| 옵션                                 | 기본값                                      | 의미                                                                                                                     |
| ------------------------------------ | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `--policy trained\|frontier\|random` | trained                                     | `trained`는 체크포인트 필요. `frontier`는 정보 이득이 큰 프론티어를 고르는 탐욕 기준선, `random`은 유효 목표 무작위 선택 |
| `--checkpoint PATH`                  | `checkpoints/best_masked_ippo_frontier.pth` | `trained`일 때 불러올 모델                                                                                               |
| `--out-dir DIR`                      | `visualizations/episode`                    | 결과 저장 폴더                                                                                                           |
| `--steps N`                          | 환경 기본(120)                              | 에피소드 최대 스텝 덮어쓰기                                                                                              |
| `--seed S`                           | 7                                           | 시드. 정책끼리 비교할 때는 같은 값을 쓴다                                                                                |
| `--spawn-mode random\|clustered`     | (지정 안 함)                                | 시작 위치 방식. 지정하지 않으면 기본 설정을 씀(관찰: random)                                                             |
| `--stochastic`                       | (greedy)                                    | `trained`를 argmax가 아니라 확률적으로 샘플링                                                                            |
| `--gif`                              | (없음)                                      | 저장된 프레임으로`episode.gif`도 생성                                                                                    |
| `--no-frames`                        | (프레임 저장)                               | 프레임 PNG를 남기지 않음(GIF와 최종 그림은 그대로)                                                                       |
| `--show-frontiers`                   | (없음)                                      | 정보 이득이 양수인 후보 칸을 덧그림(진단용, 실행에는 영향 없음)                                                          |
| `--mask-agent I`                     | (없음)                                      | 에이전트 I의 실제 유효 행동 마스크를 덧그림(진단용)                                                                      |
| `--reveal-gt`                        | (없음)                                      | 숨겨진 실제 벽을 회색으로 표시(디버깅·설명 그림용)                                                                       |
| `--no-cuda`                          | (GPU 사용)                                  | CPU 강제                                                                                                                 |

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
```

### 3.3 산출물 (`--out-dir` 아래)

| 파일                                     | 내용                                                                                                                                                                             |
| ---------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `frames/step_000.png` ...                | 스텝별 프레임 (`--no-frames`이면 없음)                                                                                                                                           |
| `episode.gif`                            | 프레임을 이은 애니메이션 (`--gif`일 때)                                                                                                                                          |
| `final_map.png`                          | 최종 탐사 지도와 로봇 궤적                                                                                                                                                       |
| `trajectory.csv`                         | 로봇 궤적 데이터                                                                                                                                                                 |
| `coverage_curve.png`, `reward_curve.png` | 커버리지·보상 곡선                                                                                                                                                               |
| `summary.json`                           | policy, checkpoint, seed, spawn_mode, steps, episode_reward, final_coverage, final_explored_free, free_space_total, total_invalid_goals, total_collisions, checkpoint_eval_stats |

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
