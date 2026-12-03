# 02_analyze_visualize static source and saved text outputs

No cells were executed. Notebook source is unchanged.

## Cell 0 id=1e93d371 type=markdown execution=None

# 02. 로그 분석과 에피소드 시각화

`model/`에 보관된 학습 결과 하나를 골라 학습 곡선(`analyze_logs.py`), 에피소드 재생(`visualize_episode.py`),
에이전트별 행동 비교를 만들고, **모든 그림·표를 `outputs/<폴더>/` 한 곳에 저장**한다.

| 절 | 하는 일 | 저장 위치(`outputs/<폴더>/` 아래) |
|---|---|---|
| 1. 설정 | `DRY_RUN`, `REGENERATE` 스위치 | — |
| 2. 로그 분석 | 학습·평가 곡선(보상·커버리지·손실 등)과 요약 수치 | `training/` |
| 3. 에피소드 시각화 | 시작 전(초기화 직후) 상태, 보관된 모델로 에피소드 하나를 끝까지(목표 커버리지 도달 또는 커버리지 정체) 재생한 GIF·최종 지도·팀 곡선 | `episode/` |
| 4. 에이전트 행동 분석 | 에이전트별 탐색 영역·경로 중첩·거리, 보상 곡선, 탐색 영역 곡선, 기여도 분포(분업), 방문 밀도·제자리 맴돌기, 고장 타임라인, 비교 표 | `agents/` |
| 5. 다축 그리드 비교 | 같은 정책을 여러 에이전트 수·고장·지도 크기 조합으로 스윕(기본은 꺼 둠) | `compare_grid/` |
| 6. 장애 원인 분석 | 장애 모델 자체의 동작 시연(이 모델과 무관, 저장하지 않음) | — |

**폴더 이름(세 폴더 공통)**: 한 학습의 결과는 `logs/`, `model/`, `outputs/` 세 곳에서 **같은 이름**을 쓴다 —
`<학습 시작 날짜>_<시각>_<지도 가로x세로>_<에이전트 수>agents[_<run 이름>]`, 예: `20260929_162719_246x146_4agents`,
`20260930_025428_246x146_64agents_large64_C0_seed7_2000upd`. 맨 앞이 학습 시작 시각이라 세 폴더 모두 이름순 =
학습 순서다. run 이름은 `train.py` 기본값(`masked_ippo_frontier`)이면 붙이지 않는다. 이 규칙은 `run_naming.py`
한 곳에 정의돼 있고 `train.py`(`logs/<이름>/train.log`), `scripts/archive_run.py`(`model/<이름>/`), 이 노트북
(`outputs/<이름>/`)이 모두 그것을 쓴다. 같은 모델을 다시 분석해도 폴더가 늘지 않고 같은 폴더가 갱신되며,
`outputs/<이름>/run_info.json`에 어떤 모델·run·로그·설정에서 나왔는지 함께 저장된다.

> **지금 이 노트북은 가장 최근 large_4 학습을 가리킨다** — `MODEL_LABEL =
> "20260929_162719_246x146_4agents"`(run `masked_ippo_frontier_20260929_162719`, 4대, 246x146,
> 2000 update, seed 7). 이 run은 14:45 run(`..._144534`)을 같은 설정·같은 시드로 다시 돌린 것이며
> 체크포인트·`metrics.csv`·로그 본문이 비트 단위로 같았다(결정론적 재현 확인). 결과 해설은
> [004](../docs/research/report/004_LARGE4_5X5_2000UPDATE_COVERAGE_PLATEAU.md), 4절에서 다루는 경로 중복의 원인
> 분석은 [005](../docs/research/report/005_LARGE4_AGENT_PATH_SHADOWING_ANALYSIS.md)에 있다.
> **다른 모델을 보려면 다음 셀의 `MODEL_LABEL` 한 줄만 바꾼다** — 보관된 모델 목록은 3절의
> `nb.list_archived_models()`로 본다(학습 큐가 끝낸 large_64 run들도 여기에 쌓인다).

## Cell 1 id=ccbf7103 type=code execution=27

import sys, time
from pathlib import Path

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "train.py").exists())
sys.path.insert(0, str(ROOT / "scripts"))
import nb_utils as nb

print("project root:", ROOT)
print("kernel python:", nb.PYTHON)

Saved output:

project root: c:\AIMLAB\projects\MA-SLAM-Goal-Selection
kernel python: c:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe


## Cell 2 id=f10c521c type=markdown execution=None

## 0. 초기 설정

## Cell 3 id=bb8fd98e type=markdown execution=None

### 0.1 분석할 모델 고르기

`MODEL_LABEL`에 `model/` 아래 폴더 이름을 넣는다(= `logs/`·`outputs/` 폴더 이름). 목록은 3.1절의 `nb.list_archived_models()`로 본다.

## Cell 4 id=cell-hc-00 type=code execution=28

# ---- 이 노트북이 분석할 모델 (이 한 줄만 바꾸면 run·로그·출력 폴더가 전부 따라온다) ----
MODEL_LABEL = "20260930_180203_246x146_16agents_large16_C0_seed7_2000upd"   
# model/ 아래 폴더 이름 = logs/·outputs/ 이름. 목록: nb.list_archived_models()


## Cell 5 id=0372d006 type=markdown execution=None

### 0.2 경로·출력 폴더 준비

모델의 `manifest.json`에서 run 폴더·로그 경로를 읽고, `outputs/<MODEL_LABEL>/` 아래 `training/`·`episode/`·`agents/`를 만든 뒤 `run_info.json`을 쓴다. 경로가 틀리면 여기서 `!! NOT FOUND`로 바로 보인다.

## Cell 6 id=143c2d1a type=code execution=29


import json
MODEL_DIR = ROOT / "model" / MODEL_LABEL
MANIFEST = json.loads((MODEL_DIR / "manifest.json").read_text(encoding="utf-8"))   # scripts/archive_run.py가 쓴 파일
RUN_CONFIG = MANIFEST["config"]
RUN_DIR = ROOT / MANIFEST["source_run_dir"]
RUN_NAME = RUN_DIR.name
LOG_FILE = ROOT / (MANIFEST.get("source_log") or f"logs/{MODEL_LABEL}/train.log")
MODEL_CHECKPOINT = MODEL_DIR / "best_masked_ippo_frontier.pth"

# 출력 폴더는 모델·로그 폴더와 같은 이름이다(run_naming.py: <학습 시작 날짜>_<시각>_<지도 WxH>_<N>agents[_<run 이름>])
OUTPUT_DIR = ROOT / "outputs" / MODEL_LABEL
TRAINING_DIR, EPISODE_DIR, AGENTS_DIR = OUTPUT_DIR / "training", OUTPUT_DIR / "episode", OUTPUT_DIR / "agents"
for _d in (TRAINING_DIR, EPISODE_DIR, AGENTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

_KEYS = ("num_agents", "map_width", "map_height", "obs_mode", "neighbor_obs", "reward_preset", "reward_json",
         "fault_preset", "comm_preset", "seed", "total_updates", "max_episode_steps")
(OUTPUT_DIR / "run_info.json").write_text(json.dumps({
    "model_label": MODEL_LABEL, "model_checkpoint": str(MODEL_CHECKPOINT.relative_to(ROOT)),
    "run_dir": str(RUN_DIR.relative_to(ROOT)), "log": str(LOG_FILE.relative_to(ROOT)),
    "git_commit": MANIFEST.get("git_commit"), "config": {k: RUN_CONFIG.get(k) for k in _KEYS},
    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
}, indent=2, ensure_ascii=False), encoding="utf-8")

# 파일이 실제로 있는지 바로 확인한다 -- 경로가 틀렸으면 아래 절을 돌리기 전에 여기서 알 수 있다.
for _name, _path in (("run 폴더", RUN_DIR), ("로그", LOG_FILE), ("모델", MODEL_CHECKPOINT), ("출력 폴더", OUTPUT_DIR)):
    print(f"{_name:8s}: {_path}  {'OK' if _path.exists() else '!! NOT FOUND'}")
print("설정:", {k: RUN_CONFIG.get(k) for k in _KEYS if RUN_CONFIG.get(k) is not None})

# checkpoints/best_*.pth가 아니라 model/ 아래 보관본을 쓰는 이유: train.py는 새 학습을 시작할 때마다
# checkpoints/best_*.pth / last_*.pth를 덮어쓴다. model/ 경로는 archive_run.py(또는 run_queue.py)가 해시까지
# 확인해 보관한 것이라 그 뒤에도 그대로 남는다.

Saved output:

run 폴더  : c:\AIMLAB\projects\MA-SLAM-Goal-Selection\runs\large16_C0_seed7_2000upd_20260930_180203  OK
로그      : c:\AIMLAB\projects\MA-SLAM-Goal-Selection\logs\20260930_180203_246x146_16agents_large16_C0_seed7_2000upd\train.log  OK
모델      : c:\AIMLAB\projects\MA-SLAM-Goal-Selection\model\20260930_180203_246x146_16agents_large16_C0_seed7_2000upd\best_masked_ippo_frontier.pth  OK
출력 폴더   : c:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\20260930_180203_246x146_16agents_large16_C0_seed7_2000upd  OK
설정: {'num_agents': 16, 'map_width': 246, 'map_height': 146, 'obs_mode': 'local', 'neighbor_obs': 'knn', 'reward_preset': 'v2', 'fault_preset': 'none', 'comm_preset': 'ideal', 'seed': 7, 'total_updates': 2000, 'max_episode_steps': 120}


## Cell 7 id=9740c551 type=markdown execution=None

## 1. 출력 설정

- `DRY_RUN = True`: 서브프로세스(로그 분석·에피소드 재생·그리드 비교)를 실행하지 않고 명령만 출력한다. 장애 원인
  분석은 환경을 돌리지 않고 설정만 출력한다.
- `REGENERATE = False`(기본): `outputs/<폴더>/`에 이미 결과가 있으면 다시 만들지 않고 저장된 파일을 그대로 보여
  준다. 에피소드 재생은 수 분 걸리므로 결과를 **보기만** 할 때는 그대로 둔다. `True`면 전부 다시 만든다.

## Cell 8 id=8cac7290 type=code execution=30

DRY_RUN = False
REGENERATE = False   # True: outputs/<폴더>/에 결과가 있어도 다시 만든다

## Cell 9 id=f5d51a01 type=markdown execution=None

## 2. 로그 분석

`analyze_logs.py`로 이 run(`RUN_DIR`)의 `metrics.csv`를 읽어 학습·평가 곡선과 요약 수치를 만든다. 결과는
`outputs/<폴더>/training/`(`TRAINING_DIR`)에 저장된다.

| 파일 | 내용 |
|---|---|
| `summary.json`, `summary.txt` | 마지막 학습 update의 보상·커버리지, 최근 10 update 평균(보상, 커버리지, invalid 목표, 충돌), 최고 평가 커버리지·보상과 그 update, 마지막 평가 값 |
| `train_reward.png`, `train_coverage.png` | 학습 곡선. 이동평균(`--smooth`, 기본 7)으로 평활한다 |
| `train_policy_loss.png`, `train_value_loss.png`, `train_entropy.png`, `train_approx_kl.png` | PPO 진단 곡선 |
| `train_invalid_collisions.png` | invalid 목표 수(실선)와 충돌 수(점선) |
| `eval_reward.png`, `eval_coverage.png`, `eval_steps.png` | 평가 에피소드 결과(평활하지 않음) |

**이 절의 한계.** 로그에는 충돌 **횟수**(`collisions`)는 있지만 고장 사건(누가, 언제, 무슨 원인으로 고장 났는지)은 없다. 고장 원인은 아래 "장애 원인 분석" 절에서 따로 본다.

**large_4 모델에서 기대할 수 있는 모양(참고용, 004 보고서 3~4절 요약).** `train_coverage.png`는 update 425까지
빠르게 올라간 뒤(약 0.34) update 800 근처(`best_eval_coverage` 0.4632)에서 사실상 멈춘다 — 그 뒤 2000까지는
0.40 안팎에서 오르내리기만 한다. `train_value_loss.png`는 학습 내내 계속 커진다(update 1: 54 -> update
1400: 1341 -> update 2000: 1019, 진동하며 대체로 상승). 다른 모델(예: large_64)로 바꿨다면 이 설명은 해당하지
않는다.

## Cell 10 id=32a9b8ea type=markdown execution=None

### 2.1 학습·평가 곡선 만들기

`analyze_logs.py`가 `metrics.csv`로 곡선을 그려 `training/`에 저장하고, 대표 그림 4장(학습 보상·커버리지, 평가 보상·커버리지)을 보여 준다. 이미 있으면 다시 만들지 않는다(`REGENERATE`).

## Cell 11 id=5c5dd85a type=code execution=31

from IPython.display import Image, display

ANALYSIS_DIR = TRAINING_DIR          # outputs/<폴더>/training/
ANALYZE_INPUTS = [str(RUN_DIR)]      # 이 run만 분석한다
if REGENERATE or not (ANALYSIS_DIR / "summary.txt").exists():
    rc = nb.run_streaming([nb.PYTHON, "-u", "analyze_logs.py", *ANALYZE_INPUTS, "--out-dir", str(ANALYSIS_DIR)],
                          "analyze_logs", dry_run=DRY_RUN)
else:
    print(f"저장된 결과를 보여 준다(다시 만들려면 REGENERATE=True): {ANALYSIS_DIR}")
for name in ("train_reward.png", "train_coverage.png", "eval_reward.png", "eval_coverage.png"):
    png = ANALYSIS_DIR / name
    if png.exists():
        display(Image(filename=str(png)))

Saved output:

저장된 결과를 보여 준다(다시 만들려면 REGENERATE=True): c:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\20260930_180203_246x146_16agents_large16_C0_seed7_2000upd\training


Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

## Cell 12 id=74db3e8e type=markdown execution=None

### 2.2 요약 수치와 PPO 진단 곡선

`summary.txt`(마지막 update, 최근 평균, 최고 평가)와 충돌·손실·엔트로피·KL 곡선. value loss가 계속 커지는지, entropy가 너무 빨리 떨어지는지 여기서 본다.

## Cell 13 id=fc285c0c type=code execution=32

# run 요약 수치(summary.txt)와, 위에서 보여 주지 않은 진단 그래프를 마저 본다. 파일이 없으면 건너뛴다.
summary_txt = ANALYSIS_DIR / "summary.txt"
if summary_txt.exists():
    print(summary_txt.read_text(encoding="utf-8"))
else:
    print("summary.txt 없음:", summary_txt)

SHOW_DIAGNOSTIC_PLOTS = True   # False: 아래 진단 그래프를 표시하지 않는다
if SHOW_DIAGNOSTIC_PLOTS:
    for name in ("train_invalid_collisions.png", "eval_steps.png", "train_policy_loss.png", "train_value_loss.png",
                 "train_entropy.png", "train_approx_kl.png"):
        png = ANALYSIS_DIR / name
        if png.exists():
            display(Image(filename=str(png)))

Saved output:

[large16_C0_seed7_2000upd_20260930_180203]
  num_train_rows: 2000
  num_eval_rows: 80
  last_train_update: 2000
  last_train_reward: 300.3532485237345
  last_train_coverage: 0.9514694533762057
  last10_train_reward_mean: 300.27576899930835
  last10_train_coverage_mean: 0.9511993569131831
  last10_invalid_goals_mean: 0.0
  last10_collisions_mean: 72.7
  best_eval_coverage: 0.9518520900321544
  best_eval_coverage_update: 1675
  best_eval_coverage_reward: 295.81762114167213
  best_eval_reward: 301.57238352894785
  best_eval_reward_update: 1575
  final_eval_coverage: 0.9518520900321544
  final_eval_reward: 284.65733490139246
  final_eval_steps: 108.6



Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

## Cell 14 id=330521c9 type=markdown execution=None

## 3. 에피소드 시각화

보관된 모델(`trained` 정책)로 에피소드 하나를 재생한다. 결과는 `outputs/<폴더>/episode/`(`EPISODE_DIR`)에
저장된다: `episode.gif`, `final_map.png`(우측 상단에 탐색 영역 % 배지), `coverage_curve.png`, `reward_curve.png`,
`trajectory.csv`(4절이 읽는다 — 에이전트별 위치·목표와 스텝별 보상·새로 밝힌 칸·이동량·상태), `initial_map.png`(시작 전 상태, 3.3절), `known_map_final.npy`(재생 끝의 팀 지도, 4.8절), `summary.json`.

**재생 길이를 고정하지 않는다.** 목표 커버리지(0.95) 도달, 커버리지 정체(최근 100스텝 동안 0.5%p 미만 증가),
안전 상한 2000스텝 중 먼저 오는 조건에서 멈추고, 멈춘 이유(`stop_reason`)가 `summary.json`에 남는다. 그래서
큰 지도·적은 대수에서도 탐색이 실제로 끝나거나 멈출 때까지 볼 수 있다(large_4 seed 7: 약 490스텝, 커버리지
약 0.81에서 정체로 종료). 고정 길이로 보고 싶으면 `STEPS = 100`처럼 숫자를 넣는다.

| 변수 | 설명 |
|---|---|
| `CHECKPOINT_KIND` | `"best"`(평가 커버리지가 가장 높았던 update) 또는 `"last"`(마지막 update). 64대처럼 평가 커버리지가 0.95 근처에서 포화되는 모델은 `best`가 이른 update에 머물러(large64_C0: update 475, 에피소드당 충돌 약 45회) `last`가 훨씬 나을 수 있다 |
| `SEED` | 재생 시드(스폰 위치). 기본 7은 학습·평가와 같은 시드. 다른 시드에서도 같은 경향이 나오는지 볼 때 바꾼다 |
| `PLAYBACK_SPEED` | GIF 재생 속도 배율(`1.0`=220 ms/프레임). 긴 에피소드가 많아 기본 `2.0`. |
| `LOG_EVERY` | 몇 스텝마다 진행 로그(스텝·보상·커버리지·invalid·충돌)를 출력할지. `0`이면 끔. |
| `STEPS` | `None`(기본)이면 위 종료 조건으로 재생, 숫자면 그 스텝 수로 고정. |
| `SMOOTH_FRAMES` | `True`면 결정 한 번에 지나간 칸마다 프레임을 나눠 부드럽게 보인다(프레임 수 약 5배라 긴 에피소드에선 느리고 GIF가 커진다). 기본 `False`. |
| `KEEP_FRAMES` | 스텝별 PNG 프레임을 남길지. 기본 `False`(GIF를 만든 뒤 지운다 — 수백 MB가 될 수 있다). |
| `USE_GPU` | 기본 `False`(CPU 추론). 재생 시간은 대부분 그림 그리기라 느려지지 않고, 학습 큐가 GPU를 쓰는 동안 겹치지 않는다. |
| `GIF_EMBED_MAX_MB` | 이보다 큰 GIF는 노트북에 넣지 않고 경로만 출력한다(노트북 파일이 커지는 것을 막는다). |

**환경 설정과 고장 표시에 관해.**

- `trained` 정책은 체크포인트에 저장된 학습 설정(`PPOConfig`)으로 환경을 다시 만든다. 그래서 장애·통신 프리셋을 켜고 학습한 체크포인트라면 재생 에피소드에도 같은 설정이 적용된다. 설정이 저장되지 않은 예전 체크포인트와 `frontier` 기준선은 `PPOConfig` 기본값(장애 없음)으로 돈다.
- 현재 `visualize_episode.py`는 프레임에 고장 상태를 따로 표시하지 않고, `trajectory.csv`에도 고장 사건을 남기지 않는다. 고장이 언제 무슨 원인으로 일어났는지는 아래 "장애 원인 분석" 절에서 본다.

## Cell 15 id=126f198f type=markdown execution=None

### 3.1 체크포인트·보관 모델 목록

`checkpoints/`(다음 학습이 덮어쓰는 별칭)와 `model/`(영구 보관)의 후보를 확인한다.

## Cell 16 id=3ba312d4 type=code execution=33

nb.list_checkpoints()  # CHECKPOINT를 고르기 전에 후보와 크기/수정 시각을 확인한다

Saved output:

name                                              size  mtime
best_masked_ippo_frontier.pth              3,004,703 B  2026-09-30 22:35  <- best
last_masked_ippo_frontier.pth              3,004,511 B  2026-09-30 22:28  <- last
CHECKPOINT = "best" 또는 "last"로 지정하면 위에서 표시된 파일을 자동으로 고른다. 직접 경로도 그대로 쓸 수 있다.


Saved output:

[{'name': 'best_masked_ippo_frontier.pth',
  'path': WindowsPath('C:/AIMLAB/projects/MA-SLAM-Goal-Selection/checkpoints/best_masked_ippo_frontier.pth'),
  'size': 3004703,
  'mtime': datetime.datetime(2026, 9, 30, 22, 35, 16, 21546)},
 {'name': 'last_masked_ippo_frontier.pth',
  'path': WindowsPath('C:/AIMLAB/projects/MA-SLAM-Goal-Selection/checkpoints/last_masked_ippo_frontier.pth'),
  'size': 3004511,
  'mtime': datetime.datetime(2026, 9, 30, 22, 28, 28, 835889)}]

## Cell 17 id=cell-new-00 type=code execution=34

nb.list_archived_models()  # scripts/archive_run.py로 보관한, checkpoints/best_*.pth처럼 덮어써지지 않는 모델들


Saved output:

name (model/ = logs/ = outputs/ folder)                         seed  updates  commit    archived_at
20260929_144534_246x146_4agents                                    7     2000  2a0a765   2026-09-29T16:07:15
20260929_162719_246x146_4agents                                    7     2000  bd3d43d   2026-09-30T00:32:36
20260930_025428_246x146_64agents_large64_C0_seed7_2000upd          7     2000  72b1e34   2026-09-30T10:20:30
20260930_102835_246x146_64agents_large64_C3_seed7_2000upd          7     2000  15b8ff3   2026-09-30T17:59:57
20260930_180203_246x146_16agents_large16_C0_seed7_2000upd          7     2000  66e8acc   2026-09-30T20:25:43
20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd     7     2000  66e8acc   2026-09-30T22:28:29
노트북 02에서 MODEL_LABEL = "<위 name>"으로 지정하면 그 실행의 결과를 본다.


Saved output:

[{'label': 'large4_5x5_local_v2_seed7_2000upd',
  'git_commit': '2a0a765',
  'source_run_dir': 'runs\\masked_ippo_frontier_20260929_144534',
  'source_log': 'logs\\20260929_144534_246x146_4agents\\train.log',
  'checkpoints_archived': ['best', 'last'],
  'sha256': {'best': '448b5ade714d10034a310f06b061a9e6fe0f61e60fd060ca1431aad41c7ded6b',
   'last': '72b368c00d7af5b83e76797d17a60ff79e51692e0ca03d3da8a2af5a87ed8888'},
  'config': {'num_agents': 4,
   'map_width': 246,
   'map_height': 146,
   'max_episode_steps': 120,
   'target_coverage': 0.95,
   'spawn_mode': 'random',
   'total_updates': 2000,
   'rollout_steps': 128,
   'ppo_epochs': 4,
   'minibatch_size': 512,
   'gamma': 0.99,
   'gae_lambda': 0.95,
   'clip_coef': 0.2,
   'value_clip_coef': 0.2,
   'value_loss_coef': 0.5,
   'entropy_coef_start': 0.03,
   'entropy_coef_end': 0.006,
   'lr': 0.0003,
   'max_grad_norm': 0.5,
   'target_kl': 0.035,
   'hidden_dim': 96,
   'eval_interval': 25,
   'num_eval_episodes': 5,
   'seed': 7,
   'cuda': True,
   'run_name': 'masked_ippo_frontier',
   'map_tiles_x': 5,
   'map_tiles_y': 5,
   'obs_mode': 'local',
   'local_window': 33,
   'neighbor_obs': 'knn',
   'knn_k': 8,
   'aux_obs': True,
   'reward_preset': 'v2',
   'fault_preset': 'none',
   'comm_preset': 'ideal',
   'reward_json': None,
   'fault_json': None,
   'comm_json': None,
   'execution_mode': 'grid',
   'global_planner': 'astar',
   'local_planner': 'orca',
   'safety_filter': 'cbf',
   'controller': 'pid',
   'robot_limits_json': None,
   'relay_policy': 'none'},
  'archived_at': '2026-09-29T16:07:15',
  'name': '20260929_144534_246x146_4agents',
  'dir': WindowsPath('C:/AIMLAB/projects/MA-SLAM-Goal-Selection/model/20260929_144534_246x146_4agents')},
 {'label': 'large4_5x5_local_v2_seed7_2000upd_rerun',
  'git_commit': 'bd3d43d',
  'source_run_dir': 'runs\\masked_ippo_frontier_20260929_162719',
  'source_log': 'logs\\20260929_162719_246x146_4agents\\train.log',
  'checkpoints_archived': ['best', 'last'],
  'sha256': {'best': '448b5ade714d10034a310f06b061a9e6fe0f61e60fd060ca1431aad41c7ded6b',
   'last': '72b368c00d7af5b83e76797d17a60ff79e51692e0ca03d3da8a2af5a87ed8888'},
  'config': {'num_agents': 4,
   'map_width': 246,
   'map_height': 146,
   'max_episode_steps': 120,
   'target_coverage': 0.95,
   'spawn_mode': 'random',
   'total_updates': 2000,
   'rollout_steps': 128,
   'ppo_epochs': 4,
   'minibatch_size': 512,
   'gamma': 0.99,
   'gae_lambda': 0.95,
   'clip_coef': 0.2,
   'value_clip_coef': 0.2,
   'value_loss_coef': 0.5,
   'entropy_coef_start': 0.03,
   'entropy_coef_end': 0.006,
   'lr': 0.0003,
   'max_grad_norm': 0.5,
   'target_kl': 0.035,
   'hidden_dim': 96,
   'eval_interval': 25,
   'num_eval_episodes': 5,
   'seed': 7,
   'cuda': True,
   'run_name': 'masked_ippo_frontier',
   'map_tiles_x': 5,
   'map_tiles_y': 5,
   'obs_mode': 'local',
   'local_window': 33,
   'neighbor_obs': 'knn',
   'knn_k': 8,
   'aux_obs': True,
   'reward_preset': 'v2',
   'fault_preset': 'none',
   'comm_preset': 'ideal',
   'reward_json': None,
   'fault_json': None,
   'comm_json': None,
   'execution_mode': 'grid',
   'global_planner': 'astar',
   'local_planner': 'orca',
   'safety_filter': 'cbf',
   'controller': 'pid',
   'robot_limits_json': None,
   'relay_policy': 'none'},
  'archived_at': '2026-09-30T00:32:36',
  'name': '20260929_162719_246x146_4agents',
  'dir': WindowsPath('C:/AIMLAB/projects/MA-SLAM-Goal-Selection/model/20260929_162719_246x146_4agents')},
 {'label': 'large64_C0_seed7_2000upd',
  'git_commit': '72b1e34',
  'source_run_dir': 'runs\\large64_C0_seed7_2000upd_20260930_025428',
  'source_log': 'logs\\20260930_025428_246x146_64agents_large64_C0_seed7_2000upd\\train.log',
  'checkpoints_archived': ['best', 'last'],
  'sha256': {'best': '64d7f2f23a3b12847c65595def9e4dca423936bc5571893c336901da37b8f316',
   'last': 'cc1b5926efb88a4e4463da27a7b2abf0796ddc9918f89237453f8caf7696b6f1'},
  'config': {'num_agents': 64,
   'map_width': 246,
   'map_height': 146,
   'max_episode_steps': 120,
   'target_coverage': 0.95,
   'spawn_mode': 'random',
   'total_updates': 2000,
   'rollout_steps': 128,
   'ppo_epochs': 4,
   'minibatch_size': 512,
   'gamma': 0.99,
   'gae_lambda': 0.95,
   'clip_coef': 0.2,
   'value_clip_coef': 0.2,
   'value_loss_coef': 0.5,
   'entropy_coef_start': 0.03,
   'entropy_coef_end': 0.006,
   'lr': 0.0003,
   'max_grad_norm': 0.5,
   'target_kl': 0.035,
   'hidden_dim': 96,
   'eval_interval': 25,
   'num_eval_episodes': 5,
   'seed': 7,
   'cuda': True,
   'run_name': 'large64_C0_seed7_2000upd',
   'map_tiles_x': 5,
   'map_tiles_y': 5,
   'obs_mode': 'local',
   'local_window': 33,
   'neighbor_obs': 'knn',
   'knn_k': 8,
   'aux_obs': True,
   'reward_preset': 'v2',
   'fault_preset': 'none',
   'comm_preset': 'ideal',
   'reward_json': None,
   'fault_json': None,
   'comm_json': None,
   'execution_mode': 'grid',
   'global_planner': 'astar',
   'local_planner': 'orca',
   'safety_filter': 'cbf',
   'controller': 'pid',
   'robot_limits_json': None,
   'relay_policy': 'none'},
  'archived_at': '2026-09-30T10:20:30',
  'name': '20260930_025428_246x146_64agents_large64_C0_seed7_2000upd',
  'dir': WindowsPath('C:/AIMLAB/projects/MA-SLAM-Goal-Selection/model/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd')},
 {'name': '20260930_102835_246x146_64agents_large64_C3_seed7_2000upd',
  'label': 'large64_C3_seed7_2000upd',
  'git_commit': '15b8ff3',
  'source_run_dir': 'runs\\large64_C3_seed7_2000upd_20260930_102835',
  'source_log': 'logs\\20260930_102835_246x146_64agents_large64_C3_seed7_2000upd\\train.log',
  'checkpoints_archived': ['best', 'last'],
  'sha256': {'best': '21f18c246f2d900210eeb687966f46c10e475ebed0628d687cc0e17098662f34',
   'last': '7928d148f02d904a71da05b7a28e5248c7321622518ee26ee3e4e69b0267c8eb'},
  'config': {'num_agents': 64,
   'map_width': 246,
   'map_height': 146,
   'max_episode_steps': 120,
   'target_coverage': 0.95,
   'spawn_mode': 'random',
   'total_updates': 2000,
   'rollout_steps': 128,
   'ppo_epochs': 4,
   'minibatch_size': 512,
   'gamma': 0.99,
   'gae_lambda': 0.95,
   'clip_coef': 0.2,
   'value_clip_coef': 0.2,
   'value_loss_coef': 0.5,
   'entropy_coef_start': 0.03,
   'entropy_coef_end': 0.006,
   'lr': 0.0003,
   'max_grad_norm': 0.5,
   'target_kl': 0.035,
   'hidden_dim': 96,
   'eval_interval': 25,
   'num_eval_episodes': 5,
   'seed': 7,
   'cuda': True,
   'run_name': 'large64_C3_seed7_2000upd',
   'map_tiles_x': 5,
   'map_tiles_y': 5,
   'obs_mode': 'local',
   'local_window': 33,
   'neighbor_obs': 'knn',
   'knn_k': 8,
   'aux_obs': True,
   'reward_preset': 'v2',
   'fault_preset': 'none',
   'comm_preset': 'ideal',
   'reward_json': '{"team_scaling_mode": "inv_n", "team_scaling_terms": ["success_bonus", "frontier_utility_coef", "progress_coef", "social_margin_bonus"]}',
   'fault_json': None,
   'comm_json': None,
   'execution_mode': 'grid',
   'global_planner': 'astar',
   'local_planner': 'orca',
   'safety_filter': 'cbf',
   'controller': 'pid',
   'robot_limits_json': None,
   'relay_policy': 'none'},
  'archived_at': '2026-09-30T17:59:57',
  'dir': WindowsPath('C:/AIMLAB/projects/MA-SLAM-Goal-Selection/model/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd')},
 {'name': '20260930_180203_246x146_16agents_large16_C0_seed7_2000upd',
  'label': 'large16_C0_seed7_2000upd',
  'git_commit': '66e8acc',
  'source_run_dir': 'runs\\large16_C0_seed7_2000upd_20260930_180203',
  'source_log': 'logs\\20260930_180203_246x146_16agents_large16_C0_seed7_2000upd\\train.log',
  'checkpoints_archived': ['best', 'last'],
  'sha256': {'best': '46b1d903e7c61fcc4ca86c4eb649405efb37c8cf236710a33cad5ada36b4d449',
   'last': 'df5f57cfa6897d6500b1ff49b49c09e232f40abb3e462c97010df302bbcb7caa'},
  'config': {'num_agents': 16,
   'map_width': 246,
   'map_height': 146,
   'max_episode_steps': 120,
   'target_coverage': 0.95,
   'spawn_mode': 'random',
   'total_updates': 2000,
   'rollout_steps': 128,
   'ppo_epochs': 4,
   'minibatch_size': 512,
   'gamma': 0.99,
   'gae_lambda': 0.95,
   'clip_coef': 0.2,
   'value_clip_coef': 0.2,
   'value_loss_coef': 0.5,
   'entropy_coef_start': 0.03,
   'entropy_coef_end': 0.006,
   'lr': 0.0003,
   'max_grad_norm': 0.5,
   'target_kl': 0.035,
   'hidden_dim': 96,
   'eval_interval': 25,
   'num_eval_episodes': 5,
   'seed': 7,
   'cuda': True,
   'run_name': 'large16_C0_seed7_2000upd',
   'map_tiles_x': 5,
   'map_tiles_y': 5,
   'obs_mode': 'local',
   'local_window': 33,
   'neighbor_obs': 'knn',
   'knn_k': 8,
   'aux_obs': True,
   'reward_preset': 'v2',
   'fault_preset': 'none',
   'comm_preset': 'ideal',
   'reward_json': None,
   'fault_json': None,
   'comm_json': None,
   'execution_mode': 'grid',
   'global_planner': 'astar',
   'local_planner': 'orca',
   'safety_filter': 'cbf',
   'controller': 'pid',
   'robot_limits_json': None,
   'relay_policy': 'none'},
  'archived_at': '2026-09-30T20:25:43',
  'dir': WindowsPath('C:/AIMLAB/projects/MA-SLAM-Goal-Selection/model/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd')},
 {'name': '20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd',
  'label': 'large16_actuator_seed7_2000upd',
  'git_commit': '66e8acc',
  'source_run_dir': 'runs\\large16_actuator_seed7_2000upd_20260930_202749',
  'source_log': 'logs\\20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd\\train.log',
  'checkpoints_archived': ['best', 'last'],
  'sha256': {'best': '043eb10c72c290f1393674f067069357e3a3de4bd359e1813adf16a792951964',
   'last': 'b4e10543dd6ec8c00832e802ef4caec65cbbc55cff1491ed0ce28df1d8906003'},
  'config': {'num_agents': 16,
   'map_width': 246,
   'map_height': 146,
   'max_episode_steps': 120,
   'target_coverage': 0.95,
   'spawn_mode': 'random',
   'total_updates': 2000,
   'rollout_steps': 128,
   'ppo_epochs': 4,
   'minibatch_size': 512,
   'gamma': 0.99,
   'gae_lambda': 0.95,
   'clip_coef': 0.2,
   'value_clip_coef': 0.2,
   'value_loss_coef': 0.5,
   'entropy_coef_start': 0.03,
   'entropy_coef_end': 0.006,
   'lr': 0.0003,
   'max_grad_norm': 0.5,
   'target_kl': 0.035,
   'hidden_dim': 96,
   'eval_interval': 25,
   'num_eval_episodes': 5,
   'seed': 7,
   'cuda': True,
   'run_name': 'large16_actuator_seed7_2000upd',
   'map_tiles_x': 5,
   'map_tiles_y': 5,
   'obs_mode': 'local',
   'local_window': 33,
   'neighbor_obs': 'knn',
   'knn_k': 8,
   'aux_obs': True,
   'reward_preset': 'v2',
   'fault_preset': 'none',
   'comm_preset': 'ideal',
   'reward_json': None,
   'fault_json': '{"actuator_rate": 0.002, "max_failed_fraction": 0.5}',
   'comm_json': None,
   'execution_mode': 'grid',
   'global_planner': 'astar',
   'local_planner': 'orca',
   'safety_filter': 'cbf',
   'controller': 'pid',
   'robot_limits_json': None,
   'relay_policy': 'none'},
  'archived_at': '2026-09-30T22:28:29',
  'dir': WindowsPath('C:/AIMLAB/projects/MA-SLAM-Goal-Selection/model/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd')}]

## Cell 18 id=3af2745d type=markdown execution=None

### 3.2 재생 설정과 실행

위 표의 변수로 재생한다. `best`·시드 7이 아니면 결과가 `episode_last/`, `episode_seed13/`, `episode_last_seed13/`처럼 따로 저장돼 서로 덮어쓰지 않고, 4절의 그림·표도 같은 꼬리표가 붙은 `agents…/`에 저장된다.

## Cell 19 id=9249ce7e type=code execution=35

CHECKPOINT_KIND = "best"   # "best" | "last" -- 64대처럼 평가 커버리지가 포화되는 모델은 last가 나을 수 있다(위 표)
SEED = 7                   # 재생 시드(스폰 위치). 기본 7 = 학습·평가 시드
PLAYBACK_SPEED = 2.0    # GIF 재생 속도 배율
LOG_EVERY = 5           # 진행 로그 간격(스텝). 0이면 끔
STEPS = None            # None: 목표 커버리지 도달 또는 커버리지 정체까지 재생. 숫자를 넣으면 그 스텝 수로 고정
SMOOTH_FRAMES = False   # True: 결정 한 번에 지나간 칸마다 프레임을 나눠 부드럽게(프레임 약 5배)
KEEP_FRAMES = False     # False: GIF를 만든 뒤 스텝별 PNG 프레임을 지운다
USE_GPU = False         # False: CPU 추론(학습 큐와 GPU를 나눠 쓰지 않는다)
GIF_EMBED_MAX_MB = 25   # 이보다 큰 GIF는 노트북에 넣지 않고 경로만 출력한다

CHECKPOINT = str(MODEL_DIR / f"{CHECKPOINT_KIND}_masked_ippo_frontier.pth")
EPISODE_TAG = ("" if CHECKPOINT_KIND == "best" else f"_{CHECKPOINT_KIND}") + ("" if SEED == 7 else f"_seed{SEED}")
OUT_DIR = OUTPUT_DIR / f"episode{EPISODE_TAG}"      # 재생 결과(기본: outputs/<이름>/episode/)
AGENTS_OUT = OUTPUT_DIR / f"agents{EPISODE_TAG}"    # 4절 그림·표(기본: outputs/<이름>/agents/)
for _d in (OUT_DIR, AGENTS_OUT):
    _d.mkdir(parents=True, exist_ok=True)

try:
    resolved = nb.resolve_checkpoint(CHECKPOINT)
    POLICY = "trained" if resolved.exists() else "frontier"
except FileNotFoundError:
    POLICY = "frontier"

args = ["--policy", POLICY, "--gif", "--speed", PLAYBACK_SPEED, "--log-every", LOG_EVERY, "--seed", SEED,
        "--out-dir", str(OUT_DIR)]
if STEPS is not None:
    args += ["--steps", STEPS]
if SMOOTH_FRAMES:
    args.append("--smooth-frames")
if not KEEP_FRAMES:
    args.append("--no-frames")
if not USE_GPU:
    args.append("--no-cuda")
if POLICY == "trained":
    args += ["--checkpoint", CHECKPOINT]
if REGENERATE or not (OUT_DIR / "summary.json").exists():
    rc = nb.run_streaming([nb.PYTHON, "-u", "visualize_episode.py", *args], "visualize_episode", dry_run=DRY_RUN)
else:
    print(f"저장된 결과를 보여 준다(다시 만들려면 REGENERATE=True): {OUT_DIR}")
print(f"체크포인트: {CHECKPOINT_KIND} ({POLICY}), 시드 {SEED} -> {OUT_DIR}")

Saved output:

저장된 결과를 보여 준다(다시 만들려면 REGENERATE=True): c:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\20260930_180203_246x146_16agents_large16_C0_seed7_2000upd\episode
체크포인트: best (trained), 시드 7 -> c:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\20260930_180203_246x146_16agents_large16_C0_seed7_2000upd\episode


## Cell 20 id=89109ead type=markdown execution=None

### 3.3 에피소드 시작 전 상태(초기화 직후)

`reset()` 직후, 첫 결정을 내리기 전의 모습이다: 에이전트 스폰 위치와 그 자리에서 한 첫 라이다 스캔으로 이미 알려진 영역(`initial_map.png`). 아래 수치로 스폰이 뭉쳐 있었는지 본다 — 가까이서 시작한 에이전트끼리는 초반에 같은 곳을 탐색하기 쉽다(005 보고서의 경로 중복 참고).

## Cell 21 id=ab9c2df6 type=code execution=36

import numpy as np

episode_summary = OUT_DIR / "summary.json"
initial_png = OUT_DIR / "initial_map.png"
if initial_png.exists():
    display(Image(filename=str(initial_png)))
else:
    print(f"initial_map.png가 없다: {initial_png} -- 2026-09-30 이전에 만든 재생 결과다. 3.2절을 REGENERATE = True로 다시 실행한다")

_s = json.loads(episode_summary.read_text(encoding="utf-8")) if episode_summary.exists() else {}
if "initial_positions" in _s:
    _p = np.asarray(_s["initial_positions"], dtype=float)
    _d = np.sqrt(((_p[:, None, :] - _p[None, :, :]) ** 2).sum(-1))
    np.fill_diagonal(_d, np.inf)
    _nn = _d.min(axis=1)                                  # 에이전트마다 가장 가까운 다른 에이전트까지의 스폰 거리
    print(f"초기 커버리지 {_s['initial_coverage']:.3f} (스폰 자리의 첫 라이다 스캔만으로 밝혀진 자유 칸 비율)")
    print(f"스폰 최근접 거리: 최소 {_nn.min():.1f}칸, 중앙값 {np.median(_nn):.1f}칸, 평균 {_nn.mean():.1f}칸")
    print(f"다른 에이전트와 4칸 이내에서 시작한 에이전트: {int((_nn < 4).sum())}대 / {len(_p)}대")

Saved output:

<IPython.core.display.Image object>

Saved output:

초기 커버리지 0.035 (스폰 자리의 첫 라이다 스캔만으로 밝혀진 자유 칸 비율)
스폰 최근접 거리: 최소 11.0칸, 중앙값 23.6칸, 평균 24.4칸
다른 에이전트와 4칸 이내에서 시작한 에이전트: 0대 / 16대


## Cell 22 id=baf55d20 type=markdown execution=None

### 3.4 재생 결과: GIF·최종 지도·팀 곡선

멈춘 이유(`stop_reason`), GIF, 최종 지도(탐색 영역 % 배지), 팀 커버리지·보상 곡선.

## Cell 23 id=868481de type=code execution=37

if episode_summary.exists():
    _s = json.loads(episode_summary.read_text(encoding="utf-8"))
    print(f"{_s['steps']}스텝, 최종 커버리지 {_s['final_coverage']:.3f}, 멈춘 이유: {_s.get('stop_reason', '(기록 없음)')}")

gif = OUT_DIR / "episode.gif"
if gif.exists():
    _mb = gif.stat().st_size / 1e6
    if _mb <= GIF_EMBED_MAX_MB:
        display(Image(filename=str(gif)))
    else:
        print(f"GIF가 {_mb:.0f} MB라 노트북에 넣지 않았다 -- 파일로 연다: {gif}")

# 정적 결과: 마지막 지도(탐색 영역 %가 우측 상단 배지로 표시됨), 커버리지·보상 곡선
for name in ("final_map.png", "coverage_curve.png", "reward_curve.png"):
    png = OUT_DIR / name
    if png.exists():
        display(Image(filename=str(png)))

Saved output:

86스텝, 최종 커버리지 0.952, 멈춘 이유: target_coverage


Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

## Cell 24 id=cell-s4-00 type=markdown execution=None

## 4. 에이전트 행동 분석

3절이 만든 `trajectory.csv`(에이전트별 매 스텝 위치·목표)를 다시 읽어, 에이전트들이 실제로 **얼마나
다른 곳을 탐색했는지, 혹은 서로 겹쳐 다녔는지**를 정량·시각으로 확인한다. 학습 곡선(2절)이나 최종 지도
그림(3절) 한 장으로는 "에이전트 4대가 사실상 3대 몫만 했다" 같은 비효율이 잘 안 보인다 — 이 절은 그런
패턴을 잡아내기 위한 것이다. 그림과 표는 `outputs/<폴더>/agents/`(`AGENTS_OUT`, 3.2절에서 `best`·시드 7이 아니면 `agents_last/` 등)에 저장된다.

| 소절 | 내용 | 저장 파일 |
|---|---|---|
| 4.2 | 에이전트별 탐색 영역 막대그래프(막대 위 % = 다른 에이전트와 겹친 비율) | `exploration_area_bar.png` |
| 4.3 | 에이전트 쌍별 경로 중첩 히트맵 | `pair_overlap_heatmap.png`, `pair_overlap_matrix.csv` |
| 4.4 | 에이전트 간 거리 추이 | `pair_distance.png` |
| 4.5 | 에이전트별 보상 곡선(누적) + 스텝별 보상 히트맵 | `agent_reward_curves.png` |
| 4.6 | 에이전트별 탐색 영역 곡선(새로 밝힌 칸 누적) + 팀 발견량 쌓기 | `agent_exploration_curves.png` |
| 4.7 | 탐색 기여도 분포(정렬 막대, 로렌츠 곡선, 지니 계수) | `contribution_distribution.png` |
| 4.8 | 방문 밀도 지도 + 에이전트별 정지·왕복 비율 | `visit_density_idle.png` |
| 4.9 | 에이전트 상태(고장) 타임라인 | `status_timeline.png`(고장이 있을 때만) |
| 4.10 | 에이전트별 비교 표 | `agent_comparison.csv`, `agent_comparison.md` |

에이전트가 많으면(예: 64대) 칸별 숫자 표기·축 이름은 자동으로 생략한다(그림이 읽히지 않게 되므로).

> **참고(large_4 seed 7).** `agent 1`(주황)과 `agent 3`(빨강)이 스텝 43~88+ 구간에서 서로 1~2칸 간격을
> 유지하며 거의 같은 경로를 따라갔다. 원인 분석은
> [005_LARGE4_AGENT_PATH_SHADOWING_ANALYSIS.md](../docs/research/report/005_LARGE4_AGENT_PATH_SHADOWING_ANALYSIS.md)에
> 있다 — 시드를 바꾸면 겹치는 쌍은 달라지지만 매번 어느 한 쌍은 겹치는 경향이 재현됐다. 005 보고서의 수치(중첩
> 약 25~27%)는 **200스텝 재생** 기준이다. 이 절은 3절의 재생 길이(기본: 정체까지, 약 490스텝)를 따르므로 값이
> 다를 수 있다.

## Cell 25 id=b9c5fc77 type=markdown execution=None

### 4.1 궤적 데이터 불러오기

3.2절이 만든 `trajectory.csv`에서 에이전트별 위치(`POS[t, a]`)와, 에이전트별 보상·새로 밝힌 칸·이동량·상태(`REWARD`, `DISC`, `MOVED`, `STATUS`, 모두 `[스텝, 에이전트]`)를 읽는다. 2026-09-30 이전에 만든 재생 결과에는 뒤의 넷이 없어서 4.5~4.9절이 건너뛰어진다 — 3.2절을 `REGENERATE = True`로 한 번 다시 돌리면 생긴다. 4.1절에는 4.5~4.6절이 함께 쓰는 그림 함수 `plot_per_agent`도 있다.

## Cell 26 id=cell-s4-01 type=code execution=38

# ---- 4.1 궤적 데이터 불러오기 ----
import csv, math
import numpy as np
import matplotlib.pyplot as plt

if "OUT_DIR" not in globals():   # 3.2절을 건너뛰었으면 기본(best, 시드 7) 결과를 읽는다
    OUT_DIR, AGENTS_OUT = EPISODE_DIR, AGENTS_DIR
AGENTS_OUT.mkdir(parents=True, exist_ok=True)

TRAJ_PATH = OUT_DIR / "trajectory.csv"   # 3.2절이 만든 파일
REWARD = DISC = MOVED = STATUS = None    # [스텝, 에이전트]: 보상, 새로 밝힌 칸 몫, 이동한 마이크로스텝, 상태(0/1/2)
if TRAJ_PATH.exists():
    with TRAJ_PATH.open(encoding="utf-8") as f:
        traj_rows = list(csv.DictReader(f))
    N_TRAJ_AGENTS = sum(1 for k in traj_rows[0] if k.startswith("agent") and k.endswith("_x"))
    POS = np.array([[[int(r[f"agent{a}_x"]), int(r[f"agent{a}_y"])] for a in range(N_TRAJ_AGENTS)] for r in traj_rows])
    STEPS_X = np.array([int(r["step"]) for r in traj_rows])

    def _per_agent(field, cast=float):
        if traj_rows[0].get(f"agent0_{field}", "") == "":
            return None
        return np.array([[cast(r[f"agent{a}_{field}"]) for a in range(N_TRAJ_AGENTS)] for r in traj_rows])

    REWARD, DISC = _per_agent("reward"), _per_agent("discovered")
    MOVED, STATUS = _per_agent("moved", int), _per_agent("status", int)
    print(f"{len(traj_rows)}스텝, 에이전트 {N_TRAJ_AGENTS}대: {TRAJ_PATH}")
else:
    traj_rows, N_TRAJ_AGENTS, POS, STEPS_X = [], 0, None, None
    print(f"trajectory.csv가 없습니다: {TRAJ_PATH} -- 3.2절을 먼저 실행한다(DRY_RUN=False로)")
HAS_AGENT_METRICS = REWARD is not None and DISC is not None
if traj_rows and not HAS_AGENT_METRICS:
    print("에이전트별 보상·발견량이 없는 옛 형식이다 -- 4.5~4.9절은 건너뛴다(3.2절을 REGENERATE = True로 다시 실행하면 생긴다)")

# visualize_episode.py의 AGENT_COLORS와 같은 순서(9대부터는 반복되므로 색만으로는 구별되지 않는다)
AGENT_COLORS_NB = ["tab:blue", "tab:orange", "tab:green", "tab:red", "tab:purple", "tab:brown", "tab:pink", "tab:olive"]
MANY_AGENTS = N_TRAJ_AGENTS > 16   # 많으면 칸별 숫자·축 이름을 생략한다


def agent_color(a):
    return AGENT_COLORS_NB[a % len(AGENT_COLORS_NB)]


def plot_per_agent(ax, series, ylabel, title):
    """series[t, a]를 에이전트마다 한 줄로. 16대 이하는 범례와 함께, 그보다 많으면 가는 선 + 평균·10~90% 구간."""
    if N_TRAJ_AGENTS <= 16:
        for a in range(N_TRAJ_AGENTS):
            ax.plot(STEPS_X, series[:, a], color=agent_color(a), lw=1.4, label=f"agent {a}")
        ax.legend(fontsize=7, ncol=1 if N_TRAJ_AGENTS <= 8 else 2, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    else:
        for a in range(N_TRAJ_AGENTS):
            ax.plot(STEPS_X, series[:, a], color=agent_color(a), lw=0.6, alpha=0.35)
        lo, hi = np.percentile(series, [10, 90], axis=1)
        ax.fill_between(STEPS_X, lo, hi, color="gray", alpha=0.3, label="10-90% of agents")
        ax.plot(STEPS_X, series.mean(axis=1), color="black", lw=2.0, label="mean")
        ax.legend(fontsize=8, loc="upper left")
    ax.set_xlabel("step")
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=11)
    ax.grid(alpha=0.3)


def agent_yticks(ax):
    """Integer agent ticks on a heatmap whose rows are agents (named when there are few of them)."""
    if N_TRAJ_AGENTS <= 16:
        ax.set_yticks(range(N_TRAJ_AGENTS))
        ax.set_yticklabels([f"agent {a}" for a in range(N_TRAJ_AGENTS)], fontsize=8)
    else:
        ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))

Saved output:

86스텝, 에이전트 16대: c:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\20260930_180203_246x146_16agents_large16_C0_seed7_2000upd\episode\trajectory.csv


## Cell 27 id=ad197f38 type=markdown execution=None

### 4.2 에이전트별 탐색 영역 막대그래프

결정이 끝날 때 서 있던 고유 칸 수와, 그중 다른 에이전트와 겹친 비율(반경 `OVERLAP_RADIUS`).

## Cell 28 id=cell-s4-02 type=code execution=39

# ---- 4.2 에이전트별 탐색 영역 막대그래프 ----
# 막대 = 각 에이전트가 결정 스텝이 끝날 때 서 있던 고유한 칸 수(탐색에 기여한 "자기 몫"의 크기). 한 결정에
# 최대 5칸을 움직이며 지나간 칸은 trajectory.csv에 없어 빠지므로 실제 탐색 면적보다 작게 잡히는 하한 지표다.
# 막대 위 %는 그중 다른 에이전트와 겹친(OVERLAP_RADIUS 이내로 근접한) 비율 -- 높을수록 그만큼 헛돈 것이다.
OVERLAP_RADIUS = 2   # 몇 칸 이내를 "같은 자리 근처"로 볼지. proximity_penalty_near의 임계(2~4칸)를 참고한 값

def _footprint(a):
    return {(int(x), int(y)) for x, y in POS[:, a]}

def _dilate(cells, r):
    return {(x + dx, y + dy) for x, y in cells for dx in range(-r, r + 1) for dy in range(-r, r + 1)}

if traj_rows:
    footprints = [_footprint(a) for a in range(N_TRAJ_AGENTS)]
    dilated = [_dilate(fp, OVERLAP_RADIUS) for fp in footprints]
    others_union = [set().union(*(dilated[b] for b in range(N_TRAJ_AGENTS) if b != a)) for a in range(N_TRAJ_AGENTS)]
    redundant = [dilated[a] & others_union[a] for a in range(N_TRAJ_AGENTS)]
    redundant_pct = [100 * len(redundant[a]) / max(1, len(dilated[a])) for a in range(N_TRAJ_AGENTS)]

    fig, ax = plt.subplots(figsize=(max(8.5, 0.6 * N_TRAJ_AGENTS) if not MANY_AGENTS else max(7, 0.2 * N_TRAJ_AGENTS), 4.6))
    x = np.arange(N_TRAJ_AGENTS)
    own = [len(footprints[a]) for a in range(N_TRAJ_AGENTS)]
    ax.bar(x, own, color=[AGENT_COLORS_NB[a % len(AGENT_COLORS_NB)] for a in range(N_TRAJ_AGENTS)])
    ax.axhline(float(np.mean(own)), color="black", ls="--", lw=1.0, alpha=0.7)
    ax.text(1.0, float(np.mean(own)), f" mean {np.mean(own):.0f}", transform=ax.get_yaxis_transform(), ha="left", va="center", fontsize=8)
    if not MANY_AGENTS:
        for a in range(N_TRAJ_AGENTS):
            ax.text(a, own[a] + max(own) * 0.02, f"{redundant_pct[a]:.0f}%", ha="center", fontsize=9)
        ax.set_xticks(x)
        ax.set_xticklabels([str(a) for a in range(N_TRAJ_AGENTS)])   # 숫자만 두고 "Agent"는 그 줄 왼쪽에 둔다
    ax.annotate("Agent", xy=(0.0, 0.0), xycoords="axes fraction", xytext=(-8, -10 if not MANY_AGENTS else -22),
                textcoords="offset points", ha="right", va="center", fontsize=10)
    ax.set_ylabel("Unique cells visited (at decision ends)")
    title = "Per-agent exploration area and path overlap"
    title += (f"\n(number above each bar = % of the agent's +/-{OVERLAP_RADIUS}-cell path corridor also covered by other agents)" if not MANY_AGENTS
              else f"\n(mean overlap with others {np.mean(redundant_pct):.0f}%, +/-{OVERLAP_RADIUS}-cell corridor)")
    ax.set_title(title, fontsize=10.5)
    ax.set_ylim(0, max(own) * 1.12)   # room for the % labels above the tallest bar
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(AGENTS_OUT / "exploration_area_bar.png", dpi=150, bbox_inches="tight")
    plt.show()
else:
    print("trajectory.csv가 없어 건너뜀")

Saved output:

<Figure size 700x400 with 1 Axes>

## Cell 29 id=f0110471 type=markdown execution=None

### 4.3 에이전트 쌍별 경로 중첩 히트맵

어느 두 에이전트가 같은 구역을 중복해서 돌았는지. 12대 이하면 칸마다 숫자를 적는다.

## Cell 30 id=cell-s4-03 type=code execution=40

# ---- 4.3 에이전트 쌍별 경로 중첩 히트맵 ----
# (a,b) 칸 = agent a와 agent b가 반경 OVERLAP_RADIUS 안에서 겹쳐 다닌 칸 수. 값이 클수록 그 두 에이전트가
# 사실상 같은 구역을 중복 커버했다는 뜻이다(값이 클수록 진한 빨강).
if traj_rows:
    overlap_matrix = np.zeros((N_TRAJ_AGENTS, N_TRAJ_AGENTS), dtype=int)
    for a in range(N_TRAJ_AGENTS):
        for b in range(a + 1, N_TRAJ_AGENTS):
            overlap_matrix[a, b] = overlap_matrix[b, a] = len(dilated[a] & dilated[b])

    side = min(12, max(5, 0.15 * N_TRAJ_AGENTS))
    fig, ax = plt.subplots(figsize=(side * 1.15, side * 0.95))
    im = ax.imshow(overlap_matrix, cmap="Reds")
    if N_TRAJ_AGENTS <= 12:
        ax.set_xticks(range(N_TRAJ_AGENTS)); ax.set_yticks(range(N_TRAJ_AGENTS))
        ax.set_xticklabels([f"agent {a}" for a in range(N_TRAJ_AGENTS)])
        ax.set_yticklabels([f"agent {a}" for a in range(N_TRAJ_AGENTS)])
        vmax = overlap_matrix.max() or 1
        for a in range(N_TRAJ_AGENTS):
            for b in range(N_TRAJ_AGENTS):
                if a != b:
                    ax.text(b, a, overlap_matrix[a, b], ha="center", va="center",
                            color="white" if overlap_matrix[a, b] > vmax / 2 else "black")
    else:
        ax.set_xlabel("agent index"); ax.set_ylabel("agent index")
    ax.set_title(f"Pairwise path overlap\n(cells within radius {OVERLAP_RADIUS})", fontsize=11)
    fig.colorbar(im, label="Overlap cell count")
    fig.tight_layout()
    fig.savefig(AGENTS_OUT / "pair_overlap_heatmap.png", dpi=150, bbox_inches="tight")
    plt.show()

    with (AGENTS_OUT / "pair_overlap_matrix.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["agent"] + [f"agent{b}" for b in range(N_TRAJ_AGENTS)])
        for a in range(N_TRAJ_AGENTS):
            w.writerow([f"agent{a}"] + overlap_matrix[a].tolist())

    pairs = sorted(((a, b, overlap_matrix[a, b]) for a in range(N_TRAJ_AGENTS) for b in range(a + 1, N_TRAJ_AGENTS)),
                    key=lambda t: -t[2])
    if pairs and pairs[0][2] > 0:
        print("가장 많이 겹친 쌍(상위 5개):")
        for a, b, n in pairs[:5]:
            print(f"  agent {a}({AGENT_COLORS_NB[a % 8]}) - agent {b}({AGENT_COLORS_NB[b % 8]}): {n}칸")
    else:
        print("이번 에피소드에서는 뚜렷하게 겹친 쌍이 없었다")

Saved output:

<Figure size 575x475 with 2 Axes>

Saved output:

가장 많이 겹친 쌍(상위 5개):
  agent 13(tab:brown) - agent 14(tab:pink): 413칸
  agent 0(tab:blue) - agent 14(tab:pink): 315칸
  agent 0(tab:blue) - agent 13(tab:brown): 209칸
  agent 1(tab:orange) - agent 12(tab:purple): 199칸
  agent 2(tab:green) - agent 5(tab:brown): 196칸


## Cell 31 id=a48ecec2 type=markdown execution=None

### 4.4 에이전트 간 거리 추이

8대 이하는 모든 쌍의 거리, 그보다 많으면 최근접 거리 요약과 근접(4칸 이내) 에이전트 비율.

## Cell 32 id=cell-s4-04 type=code execution=41

# ---- 4.4 에이전트 간 거리 추이 ----
# 8대 이하: 모든 쌍의 스텝별 거리를 겹쳐 그린다. 선이 오래 낮게(점선 아래로) 붙어 있는 구간이 곧
# "그 두 에이전트가 같은 경로를 따라간" 구간이다(005번 보고서 3.2절이 이 방식으로 찾은 구간과 대조해 본다).
# 9대 이상: 쌍이 너무 많아(64대면 2016쌍) 대신 스텝별 최근접 거리의 최솟값·중앙값과, 다른 에이전트가
# 근접 페널티 거리(4칸) 안에 있는 에이전트의 비율을 그린다.
PROXIMITY_CELLS = 4.0
if traj_rows:
    steps_x = [int(r["step"]) for r in traj_rows]
    diff = POS[:, :, None, :] - POS[:, None, :, :]
    dist = np.sqrt((diff ** 2).sum(-1)).astype(float)          # dist[t, a, b]
    dist[:, np.arange(N_TRAJ_AGENTS), np.arange(N_TRAJ_AGENTS)] = np.inf
    nn_dist = dist.min(axis=2)                                    # nn_dist[t, a] = agent a의 최근접 거리

    if N_TRAJ_AGENTS <= 8:
        fig, ax = plt.subplots(figsize=(10, 3.5))
        for a in range(N_TRAJ_AGENTS):
            for b in range(a + 1, N_TRAJ_AGENTS):
                ax.plot(steps_x, dist[:, a, b], label=f"{a}-{b}", alpha=0.85)
        ax.axhline(PROXIMITY_CELLS, color="gray", linestyle="--", linewidth=1, label="Proximity penalty starts (4 cells)")
        ax.set_ylabel("Distance (cells)")
        ax.set_title("Pairwise agent distance over time")
        n_pairs = N_TRAJ_AGENTS * (N_TRAJ_AGENTS - 1) // 2
        ax.legend(fontsize=8, ncol=1 if n_pairs <= 10 else 2, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    else:
        fig, ax = plt.subplots(figsize=(9, 3.5))
        ax.plot(steps_x, nn_dist.min(axis=1), label="min nearest-neighbour distance", color="tab:red")
        ax.plot(steps_x, np.median(nn_dist, axis=1), label="median nearest-neighbour distance", color="tab:blue")
        ax.axhline(PROXIMITY_CELLS, color="gray", linestyle="--", linewidth=1, label="Proximity penalty starts (4 cells)")
        ax.set_ylabel("Distance (cells)")
        ax2 = ax.twinx()
        ax2.plot(steps_x, 100 * (nn_dist < PROXIMITY_CELLS).mean(axis=1), color="tab:green", alpha=0.6,
                 label="agents within 4 cells of another (%)")
        ax2.set_ylabel("Agents near another (%)")
        ax.set_title(f"Agent spacing over time ({N_TRAJ_AGENTS} agents)")
        lines = ax.get_legend_handles_labels(), ax2.get_legend_handles_labels()
        ax.legend(lines[0][0] + lines[1][0], lines[0][1] + lines[1][1], fontsize=8, loc="upper left",
                  bbox_to_anchor=(1.12, 1.0))
    ax.set_xlabel("step")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(AGENTS_OUT / "pair_distance.png", dpi=150, bbox_inches="tight")
    plt.show()

Saved output:

<Figure size 900x350 with 2 Axes>

## Cell 33 id=e7c013fc type=markdown execution=None

### 4.5 에이전트별 보상 곡선

왼쪽: 에이전트별 **누적 보상**(16대 이하는 한 줄씩 범례와 함께, 그보다 많으면 가는 선 전체 + 평균과 10~90% 구간). 오른쪽: **스텝별 보상 히트맵**(행 = 에이전트, 열 = 스텝, 파랑 = 음수, 빨강 = 양수) — 누가 언제 벌점(충돌·근접)을 받고 언제 보상(발견)을 얻었는지 한눈에 본다. 값은 환경이 에이전트마다 준 보상 그대로다(팀 공유 항 포함).

## Cell 34 id=1bc3a37a type=code execution=42

# ---- 4.5 에이전트별 보상 곡선 ----
from matplotlib.colors import TwoSlopeNorm

if not HAS_AGENT_METRICS:
    print("건너뜀: 에이전트별 보상이 없다(4.1절 안내 참고)")
else:
    cum_reward = np.cumsum(REWARD, axis=0)
    fig, axes = plt.subplots(1, 2, figsize=(15, 4.3), gridspec_kw={"width_ratios": [1.15, 1]})
    plot_per_agent(axes[0], cum_reward, "cumulative reward", "Cumulative reward per agent")
    ax = axes[1]
    # 목표 커버리지에 도달해 끝난 에피소드는 마지막 스텝에 성공 보너스(팀 보상)가 들어 있어 그 한 열이 색 범위를
    # 다 차지한다 -- 색 범위는 그 열을 빼고 정하고, 마지막 열은 가장 진한 색으로 잘려 보이게 둔다
    _succeeded = json.loads((OUT_DIR / "summary.json").read_text(encoding="utf-8")).get("stop_reason") == "target_coverage"
    _body = REWARD[:-1] if _succeeded and len(REWARD) > 1 else REWARD
    lim = float(np.abs(_body).max()) or float(np.abs(REWARD).max()) or 1.0
    im = ax.imshow(REWARD.T, aspect="auto", cmap="RdBu_r", norm=TwoSlopeNorm(vcenter=0.0, vmin=-lim, vmax=lim),
                   extent=(STEPS_X[0] - 0.5, STEPS_X[-1] + 0.5, N_TRAJ_AGENTS - 0.5, -0.5), interpolation="nearest")
    ax.set_xlabel("step")
    ax.set_ylabel("agent index")
    agent_yticks(ax)
    ax.set_title(f"Reward per step (rows = agents, color range +/-{lim:.1f}"
                 + (", last step clipped" if _succeeded else "") + ")", fontsize=11)
    fig.colorbar(im, ax=ax, label="reward")
    fig.tight_layout()
    fig.savefig(AGENTS_OUT / "agent_reward_curves.png", dpi=150, bbox_inches="tight")
    plt.show()

    total = cum_reward[-1]
    order = np.argsort(total)
    neg_pct = (REWARD < 0).mean(axis=0) * 100
    print(f"에이전트별 총 보상: 평균 {total.mean():.2f}, 최소 agent {order[0]} ({total[order[0]]:.2f}), "
          f"최대 agent {order[-1]} ({total[order[-1]]:.2f})")
    print(f"보상이 음수였던 스텝 비율: 평균 {neg_pct.mean():.1f}%, 가장 높은 agent {int(neg_pct.argmax())} ({neg_pct.max():.1f}%)")
    _last = REWARD[-1]
    if _succeeded:
        print(f"마지막 스텝(목표 커버리지 도달)의 보상 평균 {_last.mean():.2f} -- 성공 보너스가 들어 있어 누적 곡선 끝이 한꺼번에 뛴다")

Saved output:

<Figure size 1500x430 with 3 Axes>

Saved output:

에이전트별 총 보상: 평균 302.96, 최소 agent 0 (234.98), 최대 agent 7 (360.29)
보상이 음수였던 스텝 비율: 평균 2.0%, 가장 높은 agent 0 (8.1%)
마지막 스텝(목표 커버리지 도달)의 보상 평균 36.00 -- 성공 보너스가 들어 있어 누적 곡선 끝이 한꺼번에 뛴다


## Cell 35 id=c9fea743 type=markdown execution=None

### 4.6 에이전트별 탐색 영역 곡선

에이전트마다 **새로 밝혀낸 칸 수의 누적**(자유 칸+벽). 같은 순간에 한 칸을 `c`대가 함께 봤으면 `1/c`씩 나눠 센다 — 환경이 개별 발견 보상에 쓰는 몫(`discovery_share`)과 같은 값이라, 에이전트 몫의 합이 팀이 새로 밝힌 칸 수와 정확히 같다. 왼쪽: 에이전트별 곡선. 오른쪽: 팀 발견량을 에이전트별로 쌓은 그림(검은 점선 = 환경이 보고한 팀 합계, 쌓인 높이와 겹쳐야 한다). 초기화 때 스폰 자리에서 밝힌 영역(3.3절)은 누구 몫으로도 세지 않는다.

## Cell 36 id=b458b51c type=code execution=43

# ---- 4.6 에이전트별 탐색 영역 곡선 ----
if not HAS_AGENT_METRICS:
    print("건너뜀: 에이전트별 발견량이 없다(4.1절 안내 참고)")
else:
    cum_disc = np.cumsum(DISC, axis=0)                                      # [스텝, 에이전트] 새로 밝힌 칸 누적
    team_new = np.cumsum([int(r["new_free"]) + int(r["new_obstacles"]) for r in traj_rows])
    fig, axes = plt.subplots(1, 2, figsize=(15, 4.3))
    plot_per_agent(axes[0], cum_disc, "cells revealed (cumulative)", "Cells revealed per agent")
    ax = axes[1]
    order = np.argsort(-cum_disc[-1])                                       # 가장 많이 밝힌 에이전트가 맨 아래
    small = N_TRAJ_AGENTS <= 16
    colors = [agent_color(a) for a in order] if small else plt.cm.viridis(np.linspace(0, 1, N_TRAJ_AGENTS))
    ax.stackplot(STEPS_X, cum_disc[:, order].T, colors=colors, alpha=0.85, lw=0,
                 labels=[f"agent {a}" for a in order] if small else ())
    ax.plot(STEPS_X, team_new, "k--", lw=1.5, label="team total (env)")
    ax.set_xlabel("step")
    ax.set_ylabel("cells revealed (cumulative)")
    ax.set_title("Team discovery stacked by agent" + ("" if small else " (largest contributor at the bottom)"), fontsize=11)
    ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(AGENTS_OUT / "agent_exploration_curves.png", dpi=150, bbox_inches="tight")
    plt.show()
    print(f"팀이 새로 밝힌 칸(자유+벽) {team_new[-1]:,}개 = 에이전트 몫의 합 {cum_disc[-1].sum():,.1f}"
          f" (차이 {abs(cum_disc[-1].sum() - team_new[-1]):.2f})")

Saved output:

<Figure size 1500x430 with 2 Axes>

Saved output:

팀이 새로 밝힌 칸(자유+벽) 32,782개 = 에이전트 몫의 합 32,782.0 (차이 0.00)


## Cell 37 id=6d039459 type=markdown execution=None

### 4.7 탐색 기여도 분포(분업)

에이전트별 총 발견량을 큰 순서로 늘어놓은 막대와 로렌츠 곡선, 지니 계수. 지니 0 = 모두 똑같이 기여, 1에 가까울수록 소수가 대부분을 탐색했다는 뜻이다. 4대에서는 한 대만 놀아도 크게 드러나고, 64대에서는 "사실상 일하지 않은 에이전트"가 몇 대인지가 핵심이다.

## Cell 38 id=83c2c001 type=code execution=44

# ---- 4.7 탐색 기여도 분포(분업) ----
if not HAS_AGENT_METRICS:
    print("건너뜀: 에이전트별 발견량이 없다(4.1절 안내 참고)")
else:
    contrib = DISC.sum(axis=0)                     # 에이전트별 총 발견량
    n = len(contrib)
    srt = np.sort(contrib)                         # 오름차순
    gini = float((2 * np.arange(1, n + 1) - n - 1) @ srt / (n * srt.sum())) if srt.sum() > 0 else 0.0
    desc = np.argsort(-contrib)
    fig, axes = plt.subplots(1, 2, figsize=(13, 3.9))
    ax = axes[0]
    ax.bar(np.arange(n), contrib[desc], color=[agent_color(a) for a in desc])
    if n <= 16:
        ax.set_xticks(np.arange(n))
        ax.set_xticklabels([f"agent {a}" for a in desc], rotation=45, ha="right", fontsize=8)
    else:
        ax.set_xlabel("agents sorted by contribution")
    ax.axhline(contrib.mean(), color="black", ls="--", lw=1, label=f"mean {contrib.mean():.0f}")
    ax.set_ylabel("cells revealed")
    ax.set_title(f"Discovery per agent, sorted (Gini {gini:.2f})", fontsize=11)
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    ax = axes[1]
    x = np.linspace(0, 1, n + 1)
    lorenz = np.concatenate([[0.0], np.cumsum(srt) / max(srt.sum(), 1e-12)])
    ax.plot(x, lorenz, color="tab:blue", lw=2, label="Lorenz curve")
    ax.plot([0, 1], [0, 1], "k--", lw=1, label="perfect equality")
    ax.fill_between(x, lorenz, x, color="tab:blue", alpha=0.15)
    ax.set_xlabel("share of agents (least to most)")
    ax.set_ylabel("share of cells revealed")
    ax.set_title("Lorenz curve of discovery", fontsize=11)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(AGENTS_OUT / "contribution_distribution.png", dpi=150, bbox_inches="tight")
    plt.show()
    top = max(1, int(round(n * 0.1)))
    print(f"지니 계수 {gini:.3f} / 상위 {top}대(약 10%)가 전체의 {contrib[desc[:top]].sum() / max(contrib.sum(), 1e-12):.1%}를 밝힘"
          f" / 평균의 25% 미만만 밝힌 에이전트 {int((contrib < 0.25 * contrib.mean()).sum())}대")

Saved output:

<Figure size 1300x390 with 2 Axes>

Saved output:

지니 계수 0.085 / 상위 2대(약 10%)가 전체의 15.2%를 밝힘 / 평균의 25% 미만만 밝힌 에이전트 0대


## Cell 39 id=a91ad83b type=markdown execution=None

### 4.8 방문 밀도와 제자리 맴돌기

왼쪽: 재생 끝의 지도 위에, 에이전트들이 결정마다 멈춘 칸의 방문 횟수(로그 색). 같은 곳에 오래 머문 지점이 진하게 보인다. 오른쪽: 에이전트별 **정지 비율**(그 결정에 한 칸도 움직이지 않음)과 **왕복 비율**(두 결정 전 위치로 되돌아옴, A→B→A). large_4 재생의 정체 구간(약 300스텝 이후)처럼 두 칸 사이를 오가는 행동을 수치로 잡는다.

## Cell 40 id=15961ca2 type=code execution=45

# ---- 4.8 방문 밀도와 제자리 맴돌기 ----
from matplotlib.colors import LogNorm, Normalize

IDLE_PCT = BACK_PCT = None   # 4.10 표에서 쓴다
if POS is None:
    print("건너뜀: trajectory.csv가 없다")
else:
    known_path = OUT_DIR / "known_map_final.npy"          # -1 벽, 0 미지, 1 자유 (재생 끝의 팀 지도)
    known = np.load(known_path) if known_path.exists() else None
    H, W = known.shape if known is not None else (int(RUN_CONFIG["map_height"]), int(RUN_CONFIG["map_width"]))
    density = np.zeros((H, W))
    np.add.at(density, (POS[:, :, 1].ravel(), POS[:, :, 0].ravel()), 1)

    if MOVED is not None:
        IDLE_PCT = (MOVED == 0).mean(axis=0) * 100
    else:                                                  # 옛 형식: 결정 끝 위치가 그대로면 정지로 본다
        IDLE_PCT = np.all(POS[1:] == POS[:-1], axis=2).mean(axis=0) * 100 if len(POS) > 1 else np.zeros(N_TRAJ_AGENTS)
    if len(POS) > 2:
        back = np.all(POS[2:] == POS[:-2], axis=2) & ~np.all(POS[2:] == POS[1:-1], axis=2)
        BACK_PCT = back.mean(axis=0) * 100
    else:
        BACK_PCT = np.zeros(N_TRAJ_AGENTS)

    fig, axes = plt.subplots(1, 2, figsize=(16, 4.9), gridspec_kw={"width_ratios": [1.7, 1]})
    ax = axes[0]
    if known is not None:
        bg = np.full((H, W, 3), 0.84)
        bg[known == 1] = 1.0
        bg[known == -1] = 0.1
        ax.imshow(bg, interpolation="nearest")
    else:
        print(f"known_map_final.npy가 없어 지도 없이 그린다(옛 재생 결과): {known_path}")
    # 칸 하나가 한 픽셀이라 imshow로는 거의 안 보인다 -- 방문한 칸마다 점을 찍고, 많이 머문 칸일수록 크고 진하게
    vy, vx = np.nonzero(density)
    counts = density[vy, vx]
    norm = Normalize(vmin=1, vmax=max(2.0, counts.max())) if counts.max() <= 10 else LogNorm(vmin=1, vmax=counts.max())
    order_v = np.argsort(counts)                            # 많이 머문 칸을 위에 그린다
    im = ax.scatter(vx[order_v], vy[order_v], c=counts[order_v], cmap="plasma", norm=norm,
                    s=6 + 14 * np.log1p(counts[order_v]), edgecolors="none")
    ax.set_xlim(-0.5, W - 0.5)
    ax.set_ylim(H - 0.5, -0.5)
    ax.set_aspect("equal")
    cbar = fig.colorbar(im, ax=ax, label="visits (decision ends, all agents)", shrink=0.85)
    if counts.max() <= 10:                                   # 정수 눈금만(소수 눈금을 반올림하면 같은 숫자가 겹친다)
        cbar.set_ticks(np.arange(1, int(counts.max()) + 1))
    cbar.ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}"))
    ax.set_title(f"Visit density ({len(POS)} steps, {N_TRAJ_AGENTS} agents)", fontsize=11)
    ax.set_xlabel("x (col)")
    ax.set_ylabel("y (row)")
    ax = axes[1]
    x = np.arange(N_TRAJ_AGENTS)
    if N_TRAJ_AGENTS <= 16:
        w = 0.4
        ax.bar(x - w / 2, IDLE_PCT, w, color="tab:gray", label="idle (did not move)")
        ax.bar(x + w / 2, BACK_PCT, w, color="tab:red", label="back-and-forth (A-B-A)")
        ax.set_xticks(x)
        ax.set_xticklabels([f"agent {a}" for a in x], fontsize=8)
    else:
        order = np.argsort(-(IDLE_PCT + BACK_PCT))
        ax.bar(x, IDLE_PCT[order], color="tab:gray", label="idle (did not move)")
        ax.bar(x, BACK_PCT[order], bottom=IDLE_PCT[order], color="tab:red", label="back-and-forth (A-B-A)")
        ax.set_xlabel("agents sorted by idle + back-and-forth")
    ax.set_ylabel("% of steps")
    ax.set_title("Idle and back-and-forth steps per agent", fontsize=11)
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(AGENTS_OUT / "visit_density_idle.png", dpi=150, bbox_inches="tight")
    plt.show()

    hot = np.argsort(-density.ravel())[:5]
    print("가장 많이 머문 칸 (x, y): 횟수 -- " + ", ".join(
        f"({i % W}, {i // W}): {int(density.ravel()[i])}" for i in hot))
    print(f"정지 비율 평균 {IDLE_PCT.mean():.1f}%, 왕복 비율 평균 {BACK_PCT.mean():.1f}%"
          f" (왕복이 가장 많은 agent {int(BACK_PCT.argmax())}: {BACK_PCT.max():.1f}%)")

Saved output:

<Figure size 1600x490 with 3 Axes>

Saved output:

가장 많이 머문 칸 (x, y): 횟수 -- (226, 36): 5, (221, 36): 3, (114, 71): 3, (66, 141): 2, (129, 22): 2
정지 비율 평균 0.0%, 왕복 비율 평균 1.4% (왕복이 가장 많은 agent 4: 9.5%)


## Cell 41 id=dbed471b type=markdown execution=None

### 4.9 에이전트 상태(고장) 타임라인

에이전트별 상태(ACTIVE / ACTUATOR_FAILED / SHUTDOWN)를 스텝마다 색으로 칠한다. 고장 프리셋으로 학습한 모델(예: 큐의 `large64_shutdown`)에서 누가 언제 멈췄는지 본다. 고장이 한 번도 없었으면 그림 대신 한 줄만 출력한다.

## Cell 42 id=7eac03af type=code execution=46

# ---- 4.9 에이전트 상태(고장) 타임라인 ----
from matplotlib.colors import BoundaryNorm, ListedColormap

if STATUS is None:
    print("건너뜀: 에이전트별 상태가 없다(4.1절 안내 참고)")
elif not (STATUS != 0).any():
    print("이 에피소드에서는 모든 에이전트가 끝까지 ACTIVE였다(고장 없음) -- 그림은 생략한다")
else:
    fig, ax = plt.subplots(figsize=(12, max(3.0, 0.12 * N_TRAJ_AGENTS)))
    im = ax.imshow(STATUS.T, aspect="auto", cmap=ListedColormap(["tab:green", "tab:orange", "tab:red"]),
                   norm=BoundaryNorm([-0.5, 0.5, 1.5, 2.5], 3), interpolation="nearest",
                   extent=(STEPS_X[0] - 0.5, STEPS_X[-1] + 0.5, N_TRAJ_AGENTS - 0.5, -0.5))
    cbar = fig.colorbar(im, ax=ax, ticks=[0, 1, 2])
    cbar.ax.set_yticklabels(["ACTIVE", "ACTUATOR_FAILED", "SHUTDOWN"])
    ax.set_xlabel("step")
    ax.set_ylabel("agent index")
    agent_yticks(ax)
    ax.set_title("Agent status over the episode", fontsize=11)
    fig.tight_layout()
    fig.savefig(AGENTS_OUT / "status_timeline.png", dpi=150, bbox_inches="tight")
    plt.show()
    failed = [(a, int(STEPS_X[np.argmax(STATUS[:, a] != 0)])) for a in range(N_TRAJ_AGENTS) if (STATUS[:, a] != 0).any()]
    print(f"고장 난 에이전트 {len(failed)}대 (에이전트@처음 고장 난 스텝): "
          + ", ".join(f"{a}@{s}" for a, s in failed[:20]) + (" ..." if len(failed) > 20 else ""))

Saved output:

이 에피소드에서는 모든 에이전트가 끝까지 ACTIVE였다(고장 없음) -- 그림은 생략한다


## Cell 43 id=24e5b1a9 type=markdown execution=None

### 4.10 에이전트별 비교 표

위 지표를 에이전트마다 한 줄로 모아 `agent_comparison.csv`·`.md`로 저장한다.

## Cell 44 id=2fd7d415 type=code execution=47

# ---- 4.10 에이전트별 비교 표 ----
# unique_cells       : 결정 스텝이 끝날 때 서 있던 고유 칸 수(4.2의 막대, 지나간 칸은 빠지는 하한 지표)
# path_length        : 스텝 사이 이동 거리의 합(칸, 직선 거리) -- 결정 스텝 끝 위치만 기록되므로 실제 경로보다 짧게 잡힌다
# cells_per_step     : unique_cells / 스텝 수 -- 한 스텝에 새로 밟은 칸이 평균 몇 개였나(탐색 효율)
# overlap_pct        : 4.2의 막대 위 % (반경 OVERLAP_RADIUS로 넓힌 영역 중 다른 에이전트와 겹친 비율)
# top_partner        : 가장 많이 겹친 상대와 그 칸 수(4.3)
# mean_nn_dist       : 다른 에이전트까지 최근접 거리의 평균(칸)
# near_pct           : 최근접 에이전트가 근접 페널티 거리(4칸) 안에 있던 스텝 비율
# reward_total       : 재생 동안 받은 보상의 합(4.5)
# discovered         : 새로 밝힌 칸 몫의 합(4.6, 자유 칸+벽, 여럿이 함께 본 칸은 1/c)
# idle_pct           : 한 칸도 움직이지 않은 결정의 비율(4.8)
# back_forth_pct     : 두 결정 전 위치로 되돌아온(A->B->A) 결정의 비율(4.8)
if traj_rows:
    n_steps = len(traj_rows)
    step_len = np.sqrt((np.diff(POS, axis=0) ** 2).sum(-1))   # step_len[t, a]
    table = []
    for a in range(N_TRAJ_AGENTS):
        partners = [(overlap_matrix[a, b], b) for b in range(N_TRAJ_AGENTS) if b != a]
        top_n, top_b = max(partners) if partners else (0, -1)
        row = {
            "agent": a, "color": agent_color(a), "unique_cells": len(footprints[a]),
            "path_length": round(float(step_len[:, a].sum()), 1),
            "cells_per_step": round(len(footprints[a]) / max(1, n_steps), 2),
            "overlap_pct": round(redundant_pct[a], 1),
            "top_partner": f"agent{top_b} ({top_n})" if top_n > 0 else "-",
            "mean_nn_dist": round(float(nn_dist[:, a].mean()), 1),
            "near_pct": round(100 * float((nn_dist[:, a] < PROXIMITY_CELLS).mean()), 1),
        }
        if HAS_AGENT_METRICS:
            row["reward_total"] = round(float(REWARD[:, a].sum()), 2)
            row["discovered"] = round(float(DISC[:, a].sum()), 1)
        if IDLE_PCT is not None:
            row["idle_pct"] = round(float(IDLE_PCT[a]), 1)
            row["back_forth_pct"] = round(float(BACK_PCT[a]), 1)
        table.append(row)
    cols = list(table[0])
    with (AGENTS_OUT / "agent_comparison.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(table)
    md = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    md += ["| " + " | ".join(str(row[c]) for c in cols) + " |" for row in table]
    (AGENTS_OUT / "agent_comparison.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    widths = {c: max(len(c), *(len(str(row[c])) for row in table)) for c in cols}
    print("  ".join(c.rjust(widths[c]) for c in cols))
    for row in table:
        print("  ".join(str(row[c]).rjust(widths[c]) for c in cols))
    print(f"\n팀 전체: 스텝 {n_steps}, 고유 칸 합계 {len(set().union(*footprints))}, "
          f"평균 중첩률 {np.mean(redundant_pct):.1f}%, 평균 근접 스텝 비율 {np.mean([r['near_pct'] for r in table]):.1f}%")
    print(f"저장: {AGENTS_OUT / 'agent_comparison.csv'}")

Saved output:

agent       color  unique_cells  path_length  cells_per_step  overlap_pct    top_partner  mean_nn_dist  near_pct  reward_total  discovered  idle_pct  back_forth_pct
    0    tab:blue            86        356.1             1.0         32.2  agent14 (315)          10.8      19.8        234.98      1510.5       0.0             0.0
    1  tab:orange            84        359.7            0.98         30.6  agent12 (199)          23.7       0.0        237.35      1515.5       0.0             2.4
    2   tab:green            86        354.4             1.0         35.2   agent5 (196)          23.9       2.3        295.37      1986.0       0.0             0.0
    3     tab:red            84        352.9            0.98          4.1    agent8 (67)          30.9       0.0        356.77      2471.5       0.0             0.0
    4  tab:purple            78        359.0            0.91         17.3  agent11 (134)          32.3       0.0        299.89      2042.0       0.0             9.5
    5   tab:brown            85        344.1            0.99         37.1   agent2 (196)          22.6       4.7        332.47      2314.0       0.0             1.2
    6    tab:pink            81        360.0            0.94         30.4  agent11 (148)          33.8       0.0        302.34      2042.0       0.0             2.4
    7   tab:olive            86        352.0             1.0          4.6    agent9 (75)          34.4       0.0        360.29      2509.0       0.0             0.0
    8    tab:blue            84        359.8            0.98         29.4   agent2 (144)          20.2       0.0        317.88      2151.5       0.0             2.4
    9  tab:orange            84        362.3            0.98         11.6   agent4 (104)          29.3       0.0        347.51      2399.0       0.0             0.0
   10   tab:green            86        377.4             1.0         23.4   agent1 (189)          25.7       0.0        285.56      1918.0       0.0             0.0
   11     tab:red            86        347.7             1.0         28.8   agent6 (148)          21.7       0.0        336.35      2303.0       0.0             0.0
   12  tab:purple            84        370.5            0.98         27.4   agent1 (199)          32.8       0.0        292.59      1985.5       0.0             2.4
   13   tab:brown            86        359.7             1.0         31.0  agent14 (413)          19.1       3.5        264.54      1766.0       0.0             0.0
   14    tab:pink            85        366.9            0.99         39.6  agent13 (413)          15.7      14.0        326.49      2210.0       0.0             1.2
   15   tab:olive            83        364.6            0.97         28.1    agent1 (95)          22.4       0.0        257.05      1658.5       0.0             1.2

팀 전체: 스텝 86, 고유 칸 합계 1336, 평균 중첩률 25.7%, 평균 근접 스텝 비율 2.8%
저장: c:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\20260930_180203_246x146_16agents_large16_C0_seed7_2000upd\agents\agent_comparison.csv


## Cell 45 id=cell-new-01 type=markdown execution=None

## 5. 다축 그리드 비교: `scripts/compare_episodes.py`

한 에피소드가 아니라, 정책 하나를 (에이전트 수 x 고장 프리셋 x 지도 크기) 그리드 전체에 걸쳐 여러
시드로 완주시켜 칸별 통계를 낸다(`docs/QUICKSTART.md` 3.4~3.7절). 학습·그레디언트 갱신은 없고 헤드리스라
결과를 이 노트북에서 표로 읽는다. 결과는 `outputs/<폴더>/compare_grid/`에 저장된다.

기본 그리드(27칸 x 5시드, 64대·5x5 지도 포함)는 수십 분 이상 걸리므로 **`RUN_COMPARE_GRID = True`로 바꿔야만
돈다**(노트북 전체 실행 시 긴 스윕이 실수로 시작되지 않게). 저장된 결과가 있으면 그것을 보여 준다.

## Cell 46 id=660c6919 type=markdown execution=None

### 5.1 스윕 설정과 실행

## Cell 47 id=cell-new-02 type=code execution=48

# ---- 그리드 설정 ----
RUN_COMPARE_GRID = False     # True로 바꿔야 스윕을 돌린다(기본 그리드는 수십 분 이상 걸린다)
CE_CHECKPOINT = CHECKPOINT   # 3절에서 고른 체크포인트를 그대로 쓴다
CE_AGENT_COUNTS = "4,16,64"
CE_FAULT_PRESETS = "none,shutdown_light,actuator_light"
CE_MAP_TILES = "1x1,3x3,5x5"
CE_SEEDS_PER_CELL = 5
CE_USE_GPU = False           # False: CPU 추론(학습 큐와 GPU를 나눠 쓰지 않는다)
CE_RESULT_DIR = OUTPUT_DIR / "compare_grid"

ce_args = ["--policy", "trained", "--checkpoint", CE_CHECKPOINT, "--agent-counts", CE_AGENT_COUNTS,
           "--fault-presets", CE_FAULT_PRESETS, "--map-tiles", CE_MAP_TILES, "--seeds-per-cell", CE_SEEDS_PER_CELL,
           "--out-dir", str(OUTPUT_DIR), "--tag", CE_RESULT_DIR.name]
if not CE_USE_GPU:
    ce_args.append("--no-cuda")
if (CE_RESULT_DIR / "summary.csv").exists() and not REGENERATE:
    print(f"저장된 결과를 보여 준다(다시 만들려면 REGENERATE=True): {CE_RESULT_DIR}")
elif RUN_COMPARE_GRID:
    rc = nb.run_streaming([nb.PYTHON, "-u", "scripts/compare_episodes.py", *ce_args], "compare_episodes", dry_run=DRY_RUN)
else:
    print("RUN_COMPARE_GRID=False -- 스윕을 건너뛴다(돌리려면 True로 바꾼다)")

Saved output:

RUN_COMPARE_GRID=False -- 스윕을 건너뛴다(돌리려면 True로 바꾼다)


## Cell 48 id=a16b4def type=markdown execution=None

### 5.2 스윕 결과 표

## Cell 49 id=cell-new-03 type=code execution=49

# 스윕 결과(summary.csv)를 표로 읽는다.
import csv
if not (CE_RESULT_DIR / "summary.csv").exists():
    print("summary.csv가 없습니다(아직 실행 전이거나 DRY_RUN=True였음)")
else:
    with (CE_RESULT_DIR / "summary.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            flags = " ".join(k for k in ("underpowered", "high_variance") if row.get(k) == "True")
            print(f"{row['cell']:35s} coverage={float(row['coverage_mean']):.3f}"
                  f"±{float(row['coverage_std']):.3f}  {flags}")
    print(f"\n전체 결과: {CE_RESULT_DIR}")

Saved output:

summary.csv가 없습니다(아직 실행 전이거나 DRY_RUN=True였음)


## Cell 50 id=a47616db type=markdown execution=None

## 6. 장애 원인 분석 (`fault_events`를 원인별로 집계)

한 run에서 일어난 고장이 **주로 무작위였는지, 충돌 충격이었는지, 충돌 누적 마모였는지**를 한눈에 보는 절이다. 환경은 고장 상태가 바뀔 때마다 그 스텝의 `info["fault_events"]`에 사건 하나를 남긴다(`sim2d/faults.py`의 `FaultEvent.as_dict()`).

| 키 | 뜻 |
|---|---|
| `step` | 사건이 일어난 스텝(0부터) |
| `agent_index`, `agent_id` | 고장 난 에이전트(0부터 번호, `agent_001` 형식 ID) |
| `kind` | 새로 들어간 상태: `"ACTUATOR_FAILED"` 또는 `"SHUTDOWN"` |
| `cause` | 원인(아래 표) |

| `cause` | 어디서 생기나 | 켜는 설정(01 노트북 4절) |
|---|---|---|
| `"scheduled"` | `schedule`에 적은 스텝·에이전트에 강제 고장 | `FAULT_OVERRIDES={'schedule': ...}` |
| `"random"` | 매 스텝 확률적 고장(`shutdown_rate`, `actuator_rate`, `hazard_growth`가 있으면 시간에 따라 증가) | `shutdown_light`, `actuator_light`, `mixed`, `HAZARD_GROWTH` |
| `"collision"` | 상대 속도가 `impact_threshold` 이상인 로봇끼리 충돌 → 최소 1대 `SHUTDOWN` | `collision`, `mixed` |
| `"wall"` | 벽 충돌로 쌓인 마모가 임계값을 넘음 | `WEAR_ENABLED=True` |
| `"agent"` | 로봇끼리 접촉으로 쌓인 마모가 임계값을 넘음 | `WEAR_ENABLED=True` |
| `"manual"` | 코드에서 `env.inject_fault(...)`로 직접 넣은 고장 | (학습 설정 없음) |

**마모값은 보이지 않는다.** 마모(wear)는 에이전트마다 쌓이는 숨은 값이고, 정책의 관측에도 `info`에도 들어가지 않는다(실제 로봇도 점검하지 않으면 내부 마모를 알 수 없다는 가정). 그래서 이 분석이 보여 줄 수 있는 것은 **마모가 임계값을 넘어 상태가 바뀐 시점**(`cause`가 `"wall"` 또는 `"agent"`인 사건)뿐이고, 그 직전까지 마모가 얼마나 쌓여 있었는지는 보여 줄 수 없다. 참고로 아래에 함께 출력하는 충돌 횟수(`info["collision_counts"]`)는 마모의 **원인이 된 접촉 횟수**이지 마모값 자체가 아니다.

**무엇을 돌리나.** 0.1절 `MODEL_LABEL`의 모델을 이 커널에서 환경에 직접 넣고 몇 에피소드를 돌려 `fault_events`와 에피소드 결과를 모은다. 환경은 체크포인트에 저장된 학습 설정(`PPOConfig`: 대수, 지도, 관측, 통신, 실행 방식)으로 만들고, 장애 설정과 규모만 6.1절에서 정한다.

- 체크포인트는 기본으로 3.2절 `CHECKPOINT_KIND`와 같다(`FA_CHECKPOINT_KIND`로 따로 정할 수 있다).
- 장애 설정은 기본으로 **모델이 학습할 때 쓴 설정**(`fault_preset`, `fault_json`)이다(`FA_FAULT_FROM_MODEL = True`). 장애 없이 학습한 모델(C0 등)이면 6.1절의 `FA_FAULT_PRESET`/`FA_FAULT_OVERRIDES`를 대신 쓰고 그 사실을 출력한다. 기본값은 16대 구동부 고장 run과 같은 `actuator_rate 2e-3`, 상한 0.5다.
- 행동은 학습된 정책의 argmax다(`FA_STOCHASTIC = False`, 학습 중 평가와 같다). `True`면 학습 rollout처럼 확률적으로 뽑는다. `FA_POLICY = "random"`이면 무작위 유효 행동으로 환경의 장애 모델만 본다.
- 평가 시드는 20000부터다(학습 중 평가 시드 10007~와 겹치지 않는다).
- CPU로 돌린다(학습 큐와 GPU를 나눠 쓰지 않는다). 16대·120스텝 에피소드 하나에 수십 초 정도 걸리고, 첫 실행은 Numba 컴파일로 더 걸린다.
- 결과는 `outputs/<MODEL_LABEL>/fault_sim_<체크포인트>_<정책>_<장애 설정>/`에 사건(`events.jsonl`), 에피소드 요약(`episodes.csv`), 설정(`settings.json`), 그림(`fault_sim.png`)으로 남는다.

**학습 로그와의 관계.** 장애를 켜고 학습한 run은 학습 중 고장 기록이 `runs/<run>/fault_metrics.jsonl`과 `train.log`의 `Faults |`·`EvalFaults |` 줄에 따로 남는다. 이 절은 그와 별개로, 학습이 끝난 정책이 정해진 장애 설정에서 에피소드마다 어떻게 되는지를 다시 본다. 에피소드 수가 적어(기본 5개) 조건 간 비교에는 쓰지 않는다 -- 비교는 `scripts/compare_episodes.py --conditions`로 시드를 맞춰 한다.

설정 변수는 01 노트북과 같은 방식이다: `FA_FAULT_PRESET`(프리셋 이름) 위에 `FA_FAULT_OVERRIDES`(`FaultConfig` 필드)를 얹는다. 01에서 확정한 설정을 그대로 보고 싶으면 `runs/active_exploration/notebook_logs/last_settings.json`의 `fault_preset`, `fault_overrides` 값을 옮겨 적는다.

> `HAZARD_GROWTH`와 `WEAR_*`의 수치는 제조사 사양이 아니라 검증되지 않은 모델링 가정이다(01 노트북 4절과 `docs/equipment/LoCoBot/README.md` 참고). 이 절의 집계는 그 가정 아래에서의 시뮬레이션 결과일 뿐, 실물 LoCoBot의 고장 비율로 읽으면 안 된다.

## Cell 51 id=ffe1840c type=markdown execution=None

### 6.1 장애 설정

## Cell 52 id=a9751d1e type=code execution=None

# ---- 장애 원인 분석 설정 ----
# 어느 모델로 돌리나: 0.1절 MODEL_LABEL의 model/ 폴더에서 체크포인트를 고른다.
FA_POLICY = "trained"            # 'trained'(이 모델) | 'random'(무작위 유효 행동: 환경의 장애 모델만 본다) | 'frontier'
FA_CHECKPOINT_KIND = globals().get("CHECKPOINT_KIND", "last")   # 'best' | 'last' -- 기본은 3.2절과 같은 체크포인트
FA_STOCHASTIC = False            # False: argmax(학습 중 평가와 같음) | True: 확률적으로 뽑음(학습 rollout과 같음)

# 장애 설정. FA_FAULT_FROM_MODEL=True면 모델이 학습할 때 쓴 fault_preset/fault_json을 그대로 쓴다.
# 장애 없이 학습한 모델이거나 False면 아래 프리셋 위에 FaultConfig 필드를 얹는다(01 노트북의 FAULT_PRESET / FAULT_OVERRIDES와 같은 방식).
FA_FAULT_FROM_MODEL = True
FA_FAULT_PRESET = "none"         # 'none' | 'shutdown_light' | 'actuator_light' | 'collision' | 'mixed'
FA_FAULT_OVERRIDES = {           # None이면 프리셋 그대로. 'none' 위에 얹으면 장애가 켜진다. 기본은 16대 구동부 고장 run과 같은 설정
    "actuator_rate": 2e-3,       #   로봇·스텝당 구동부 고장 확률
    "max_failed_fraction": 0.5,  #   비정상 로봇 수 상한(16대 중 8대)
}

# 환경 규모: None이면 모델의 학습 설정을 그대로 쓴다. local 관측 모델은 대수·지도를 바꿔도 돌아간다.
FA_NUM_AGENTS = None             # 예: 16
FA_MAP_TILES = None              # 예: (5, 5)
FA_EXECUTION_MODE = None         # 'grid' | 'kinematic'
FA_MAX_STEPS = None              # 에피소드 최대 스텝(hazard_growth는 이 값을 에피소드 끝으로 본다)
FA_EPISODES = 5                  # 돌릴 에피소드 수
FA_SEED = 20000                  # 에피소드 ep는 reset(seed=FA_SEED + ep). 학습 중 평가 시드(10007~)와 겹치지 않게 20000부터

## Cell 53 id=0c7bd61f type=markdown execution=None

### 6.2 환경 실행과 사건 수집

## Cell 54 id=44b13617 type=code execution=None

# 루트(env.py, episode_runtime.py, sim2d/)를 모듈 경로에 추가한다(준비 셀은 scripts/만 넣었다).
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import csv, hashlib, json
from collections import Counter
import numpy as np
import torch
from episode_runtime import build_trained_model, load_checkpoint, make_env_from_cfg, select_actions
from sim2d.maps import tiled_shape
from train import PPOConfig, _env_configs

FA_DEVICE = torch.device("cpu")   # 학습 큐와 GPU를 나눠 쓰지 않는다
FA_CHECKPOINT = MODEL_DIR / f"{FA_CHECKPOINT_KIND}_masked_ippo_frontier.pth"
fa_raw, fa_meta, fa_base_cfg = load_checkpoint(FA_CHECKPOINT, FA_DEVICE)   # 체크포인트에 저장된 학습 설정(PPOConfig)도 함께 읽는다

# 환경 설정: 체크포인트의 학습 설정 위에 6.1절 값을 얹는다
fa_over = {}
if FA_NUM_AGENTS is not None:
    fa_over["num_agents"] = int(FA_NUM_AGENTS)
if FA_MAP_TILES is not None:
    _h, _w = tiled_shape(tuple(FA_MAP_TILES))
    fa_over.update(map_tiles_x=int(FA_MAP_TILES[0]), map_tiles_y=int(FA_MAP_TILES[1]), map_width=_w, map_height=_h)
if FA_EXECUTION_MODE is not None:
    fa_over["execution_mode"] = FA_EXECUTION_MODE
if FA_MAX_STEPS is not None:
    fa_over["max_episode_steps"] = int(FA_MAX_STEPS)
fa_model_has_faults = fa_base_cfg.fault_preset != "none" or bool(fa_base_cfg.fault_json)
if FA_FAULT_FROM_MODEL and fa_model_has_faults:
    fa_fault_name = "model"
    print(f"장애 설정: 모델이 학습한 설정 그대로 (fault_preset={fa_base_cfg.fault_preset}, fault_json={fa_base_cfg.fault_json})")
else:
    fa_over["fault_preset"] = FA_FAULT_PRESET
    fa_over["fault_json"] = json.dumps(FA_FAULT_OVERRIDES) if FA_FAULT_OVERRIDES else None
    fa_fault_name = FA_FAULT_PRESET + (f"_{hashlib.md5(fa_over['fault_json'].encode()).hexdigest()[:6]}" if FA_FAULT_OVERRIDES else "")
    if FA_FAULT_FROM_MODEL:
        print("이 모델은 장애 없이 학습됐다 -> 6.1절의 FA_FAULT_PRESET / FA_FAULT_OVERRIDES를 쓴다")
    print(f"장애 설정: fault_preset={FA_FAULT_PRESET}, overrides={FA_FAULT_OVERRIDES}")
fa_cfg = PPOConfig(**{**vars(fa_base_cfg), **fa_over})
_, fa_fault_config, _ = _env_configs(fa_cfg, warn=False)   # train.py와 같은 규칙: 프리셋 -> ('none' 위의 세부값은 장애를 켬) -> 세부값
print("FaultConfig:", fa_fault_config)
print(f"모델: {MODEL_LABEL} | {FA_CHECKPOINT_KIND} | {FA_POLICY} ({'stochastic' if FA_STOCHASTIC else 'argmax'}) | "
      f"{fa_cfg.num_agents}대, 지도 {fa_cfg.map_width}x{fa_cfg.map_height}, 최대 {fa_cfg.max_episode_steps}스텝, 시드 {FA_SEED}~{FA_SEED + FA_EPISODES - 1}")

FA_OUT = OUTPUT_DIR / f"fault_sim_{FA_CHECKPOINT_KIND}_{FA_POLICY}_{fa_fault_name}"
fa_events = []          # 모든 에피소드의 fault_events (사건마다 'episode' 번호를 붙인다)
fa_contacts = Counter() # 충돌 횟수 합계(info["collision_counts"]): 마모의 원인이 된 접촉 수이지 마모값이 아니다
fa_episodes = []        # 에피소드별 요약
fa_traces = []          # 에피소드별로 스텝마다 (커버리지, 활성 로봇 수)
if DRY_RUN:
    print("DRY_RUN=True: 환경을 돌리지 않았습니다(위 설정만 확인)")
else:
    if fa_fault_config is None or not fa_fault_config.enabled:
        print("장애가 꺼진 설정이라 fault_events가 생기지 않습니다(에피소드 결과만 모은다)")
    fa_env = make_env_from_cfg(fa_cfg)
    fa_model = build_trained_model(fa_env, fa_cfg, fa_raw, FA_DEVICE) if FA_POLICY == "trained" else None
    started = time.time()
    for ep in range(FA_EPISODES):
        seed = FA_SEED + ep
        obs, info = fa_env.reset(seed=seed)
        rng = np.random.default_rng(seed)   # 행동용 난수(무작위·확률적 행동일 때만 쓰인다)
        n_before, collisions, trace = len(fa_events), 0, []
        while True:
            actions = select_actions(FA_POLICY, fa_env, obs, info, rng, fa_model, FA_DEVICE, stochastic=FA_STOCHASTIC)
            obs, _, terminated, truncated, info = fa_env.step(actions)
            fa_events += [{**ev, "kind": str(ev["kind"]), "episode": ep} for ev in info["fault_events"]]
            for key, value in info["collision_counts"].items():
                fa_contacts[key] += int(value)
            collisions += int(info.get("collisions", 0))
            trace.append((float(info["coverage"]), int((np.asarray(info["agent_status"]) == 0).sum())))   # 0 = ACTIVE
            if terminated or truncated:
                break
        outcome = "success" if terminated else ("fleet_lost" if info.get("fleet_lost") else "truncated_horizon")
        n_ep = len(fa_events) - n_before
        inactive_end = fa_cfg.num_agents - trace[-1][1]
        fa_episodes.append({"episode": ep, "seed": seed, "steps": int(info["step_count"]),
                            "coverage": round(float(info["coverage"]), 4), "outcome": outcome, "fault_events": n_ep,
                            "inactive_at_end": inactive_end, "collisions": collisions})
        fa_traces.append(trace)
        print(f"episode {ep} (seed {seed}): {info['step_count']:3d} steps | coverage {info['coverage']:.3f} | {outcome:17s} | "
              f"고장 사건 {n_ep} | 끝날 때 비활성 {inactive_end}대 | 충돌 {collisions}")
    print(f"고장 사건 {len(fa_events)}개, 충돌 횟수 {dict(fa_contacts)}  ({time.time() - started:.1f}초)")

    FA_OUT.mkdir(parents=True, exist_ok=True)
    with (FA_OUT / "events.jsonl").open("w", encoding="utf-8") as f:
        for ev in fa_events:
            f.write(json.dumps(ev, ensure_ascii=False, default=str) + "\n")
    with (FA_OUT / "episodes.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(fa_episodes[0]))
        writer.writeheader()
        writer.writerows(fa_episodes)
    (FA_OUT / "settings.json").write_text(json.dumps({
        "model_label": MODEL_LABEL, "checkpoint": str(FA_CHECKPOINT.relative_to(ROOT)), "policy": FA_POLICY,
        "stochastic": FA_STOCHASTIC, "fault_from_model": bool(FA_FAULT_FROM_MODEL and fa_model_has_faults),
        "fault_preset": fa_cfg.fault_preset, "fault_json": fa_cfg.fault_json, "fault_config": str(fa_fault_config),
        "num_agents": fa_cfg.num_agents, "map": f"{fa_cfg.map_width}x{fa_cfg.map_height}",
        "execution_mode": fa_cfg.execution_mode, "max_episode_steps": fa_cfg.max_episode_steps,
        "seeds": [FA_SEED + ep for ep in range(FA_EPISODES)], "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("저장:", FA_OUT)

## Cell 55 id=b7831f91 type=markdown execution=None

### 6.3 원인별 집계 읽는 법

아래 셀은 6.2절에서 **이 모델로 돌린 에피소드들**의 결과를 보여 준다.

- **에피소드 표**: 에피소드마다 스텝 수, 최종 커버리지, 결과(`success` = 목표 커버리지 도달, `truncated_horizon` = 최대 스텝까지 못 도달, `fleet_lost` = 모든 로봇 정지), 고장 사건 수, 끝날 때 비활성 로봇 수, 로봇 간 충돌 수. 표 아래에 평균을 붙인다.
- **원인 x 새 상태 표**와 **왼쪽 막대**: 원인별 사건 수(주황 = `ACTUATOR_FAILED`, 빨강 = `SHUTDOWN`). 어느 원인이 고장의 대부분을 차지했는지 본다.
- **가운데 히스토그램**: 원인별로 사건이 **에피소드의 어느 시점**에 몰렸는지 본다. `hazard_growth`를 켰다면 `random` 사건이 뒤쪽으로 갈수록 늘어나는 경향을 기대할 수 있다. `wall`·`agent` 사건은 마모가 쌓여야 생기므로 대체로 초반에는 드물다.
- **오른쪽 그림**: 에피소드마다 커버리지(실선, 왼쪽 축)와 활성 로봇 수(점선, 오른쪽 축)를 스텝에 따라 그린다. 회색 점선은 목표 커버리지. 고장으로 활성 로봇이 줄어든 뒤 커버리지 증가가 느려지는지, 남은 로봇이 목표까지 따라잡는지 본다.

해석할 때 주의할 점:

- **에피소드 수가 적다.** 기본 5개라 비율과 시점 분포, 평균은 잡음이 크다. 모델이나 조건끼리 비교하려면 `scripts/compare_episodes.py --conditions`로 같은 시드에서 더 많은 에피소드를 돌린다.
- **상한 때문에 원인 비율이 기울 수 있다.** 무작위·충돌·마모로 `ACTIVE`에서 고장 상태로 넘어가는 전이는 모두 `max_failed_fraction`(비정상 에이전트 수 상한)과 `protect_last_active`(마지막 정상 에이전트 보호)를 따른다. 상한에 먼저 닿은 원인이 자리를 차지하면 뒤에 올 다른 원인의 고장은 막히므로(사건으로 남지 않음), "먼저 자주 일어나는 원인"이 실제보다 크게 보인다. 원인별 잠재 빈도를 따로 보려면 `max_failed_fraction`을 키우거나, 원인을 하나씩만 켜서 비교한다.
- `ACTUATOR_FAILED`였던 에이전트가 나중에 `SHUTDOWN`으로 올라가면 사건이 두 번 기록된다. 그래서 사건 수는 고장 난 **에이전트 수**와 같지 않다(표의 "끝날 때 비활성"이 대수다).
- `grid` 실행 방식에서는 로봇이 A*로 이미 아는 빈칸만 지나므로 벽 충돌이 생기지 않고, 따라서 `wall` 사건도 생기지 않는다.
- 학습된 정책은 argmax로 고르면(`FA_STOCHASTIC = False`) 같은 자리에서 같은 목표를 되풀이할 수 있어, 로봇 간 충돌 수가 학습 rollout보다 많이 나올 수 있다. 충돌 누적 마모(`agent`) 사건은 이 충돌 수에 따라 늘어난다.

## Cell 56 id=2fa695bc type=code execution=None

import matplotlib.pyplot as plt

# 원인 이름(앞의 표 참고). 그림 글꼴에 한글이 없을 수 있어 그림에는 영어 원인 이름만 쓴다.
FA_CAUSE_LABELS = {"scheduled": "예약", "random": "무작위", "collision": "충돌 충격",
                   "wall": "벽 충돌 마모", "agent": "로봇 접촉 마모", "manual": "수동 주입"}

if not fa_episodes:
    print("6.2절을 먼저 실행한다(DRY_RUN=False로). 모은 에피소드가 없다")
else:
    # ---- 에피소드 표 ----
    print(f"{MODEL_LABEL} | {FA_CHECKPOINT_KIND} | {FA_POLICY} ({'stochastic' if FA_STOCHASTIC else 'argmax'}) | 장애: {fa_fault_name}\n")
    print(f"{'ep':>3s} {'seed':>6s} {'steps':>6s} {'coverage':>9s} {'outcome':>18s} {'고장 사건':>6s} {'끝날 때 비활성':>9s} {'충돌':>6s}")
    for e in fa_episodes:
        print(f"{e['episode']:>3d} {e['seed']:>6d} {e['steps']:>6d} {e['coverage']:>9.3f} {e['outcome']:>18s} "
              f"{e['fault_events']:>9d} {e['inactive_at_end']:>13d} {e['collisions']:>7d}")
    n_ep = len(fa_episodes)
    n_success = sum(e["outcome"] == "success" for e in fa_episodes)
    print(f"평균: {np.mean([e['steps'] for e in fa_episodes]):.1f}스텝, 커버리지 {np.mean([e['coverage'] for e in fa_episodes]):.3f}, "
          f"성공 {n_success}/{n_ep}, 에피소드당 고장 사건 {np.mean([e['fault_events'] for e in fa_episodes]):.2f}, "
          f"끝날 때 비활성 {np.mean([e['inactive_at_end'] for e in fa_episodes]):.2f}대, 충돌 {np.mean([e['collisions'] for e in fa_episodes]):.1f}")

    # ---- 원인 x 새 상태 표 ----
    fa_by_cause = Counter(ev["cause"] for ev in fa_events)
    fa_by_cause_kind = Counter((ev["cause"], ev["kind"]) for ev in fa_events)
    # 위 표의 순서대로, 표에 없는 원인이 있으면 뒤에 붙인다
    fa_causes = [c for c in FA_CAUSE_LABELS if fa_by_cause[c]] + sorted(c for c in fa_by_cause if c not in FA_CAUSE_LABELS)
    print()
    if not fa_events:
        print("고장 사건이 없다(장애가 꺼져 있거나 이번 에피소드들에서 고장이 없었음)")
    else:
        total = len(fa_events)
        print(f"{'cause':10s} {'뜻':14s} {'ACTUATOR_FAILED':>16s} {'SHUTDOWN':>9s} {'합계':>5s} {'비율':>7s}")
        for c in fa_causes:
            print(f"{c:10s} {FA_CAUSE_LABELS.get(c, '?'):14s} {fa_by_cause_kind[(c, 'ACTUATOR_FAILED')]:>16d} "
                  f"{fa_by_cause_kind[(c, 'SHUTDOWN')]:>9d} {fa_by_cause[c]:>5d} {fa_by_cause[c] / total:>7.1%}")
    print(f"\n참고, 같은 에피소드들의 충돌 횟수(마모의 원인이 된 접촉 수, 마모값 아님): {dict(fa_contacts)}")

    # ---- 그림 ----
    fig, axes = plt.subplots(1, 3, figsize=(18, 4.0))
    # 왼쪽: 원인별 사건 수(새 상태별로 쌓은 막대)
    ax = axes[0]
    if fa_causes:
        x = np.arange(len(fa_causes))
        n_act = [fa_by_cause_kind[(c, "ACTUATOR_FAILED")] for c in fa_causes]
        n_shut = [fa_by_cause_kind[(c, "SHUTDOWN")] for c in fa_causes]
        ax.bar(x, n_act, color="tab:orange", label="ACTUATOR_FAILED")
        ax.bar(x, n_shut, bottom=n_act, color="tab:red", label="SHUTDOWN")
        ax.set_xticks(x)
        ax.set_xticklabels(fa_causes)
        ax.legend()
    else:
        ax.text(0.5, 0.5, "no fault events", ha="center", va="center", transform=ax.transAxes)
    ax.set_ylabel("fault events")
    ax.set_title(f"fault events by cause ({n_ep} episodes)")
    ax.grid(axis="y", alpha=0.3)
    # 가운데: 원인별로 사건이 일어난 스텝의 분포(에피소드 안의 시점)
    ax = axes[1]
    bins = np.linspace(0, fa_cfg.max_episode_steps, 13)
    for c in fa_causes:
        ax.hist([ev["step"] for ev in fa_events if ev["cause"] == c], bins=bins, histtype="step", linewidth=2, label=c)
    ax.set_xlabel("step in episode")
    ax.set_ylabel("fault events")
    ax.set_title("when did each cause fire")
    if fa_causes:
        ax.legend()
    ax.grid(alpha=0.3)
    # 오른쪽: 에피소드마다 커버리지(실선)와 활성 로봇 수(점선)
    ax = axes[2]
    ax_active = ax.twinx()
    colors = plt.cm.tab10(np.arange(n_ep) % 10)
    for e, trace, color in zip(fa_episodes, fa_traces, colors):
        steps_axis = np.arange(1, len(trace) + 1)
        ax.plot(steps_axis, [c for c, _ in trace], color=color, linewidth=1.5, label=f"ep {e['episode']}")
        ax_active.plot(steps_axis, [a for _, a in trace], color=color, linewidth=1.0, linestyle="--")
    ax.axhline(fa_cfg.target_coverage, color="gray", linestyle=":", linewidth=1)
    ax.set_xlabel("step in episode")
    ax.set_ylabel("coverage (solid)")
    ax_active.set_ylabel("active robots (dashed)")
    ax_active.set_ylim(0, fa_cfg.num_agents + 0.5)
    ax.set_title("coverage and active robots per episode")
    ax.legend(fontsize=8, loc="lower right")
    ax.grid(alpha=0.3)
    fig.suptitle(f"{MODEL_LABEL} | {FA_CHECKPOINT_KIND} | {FA_POLICY} | faults: {fa_fault_name}", fontsize=9)
    fig.tight_layout()
    if FA_OUT.exists():
        fig.savefig(FA_OUT / "fault_sim.png", dpi=150, bbox_inches="tight")
    plt.show()

# 사건 목록을 직접 보고 싶으면: fa_events[:10]  (각 항목: step, agent_index, agent_id, kind, cause, episode)