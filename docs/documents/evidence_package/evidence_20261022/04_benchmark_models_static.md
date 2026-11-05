# 04_benchmark_models static source and saved text outputs

No cells were executed. Notebook source is unchanged.

## Cell 0 id=b1a618d3 type=markdown execution=None

# 04. 학습 모델 종합 비교 (벤치마크)

- **목적**: 지금까지 학습한 모든 모델(전체 33개 학습 run·시도, 4개 규모 그룹)을 한곳에 기록하고, 학습 과정 진단·대표 시뮬레이션·에이전트 작업 분담부터 공통 벤치마크 성능과 순위표까지 일관된 기준으로 비교한다.
- **02 노트북과의 차이**: 02는 단일 모델 하나를 깊게 분석하고(`MODEL_LABEL`), 04는 모든 학습 모델과 조건을 나란히 교차 비교한다.
- **전역 자료 재활용 원칙**:
  - 이미 계산된 체크포인트(`model/`), 학습 기록(`runs/<run>/metrics.csv`), 02 노트북의 개별 분석 산출물(`outputs/<모델 이름>/training/`, `episode_last/`, `agents_last/`), 공통 벤치마크 에피소드 기록(`results/compare_episodes/` 및 `outputs/<모델 이름>/benchmark/episodes.jsonl`)을 전역적으로 재활용한다.
  - 위에서부터 그대로 실행해도 무거운 시뮬레이션이나 벤치마크 평가를 새로 돌리지 않는다(`RUN_MISSING_BENCHMARKS = False` 기본값).
  - 모델별 개별 시각화 파일이 이미 있으면 그대로 읽고, 빠진 시각화만 기존 CSV/JSONL/NPY 로그에서 즉시 합성해 캐시한다.
- **실행 순서**:
  - 0 → 1 → 2.1을 먼저 실행한다.
  - 그 뒤 2.3·2.4절, 4절, 5~7절은 서로 독립이며, 각 절 안에서 순서대로 실행한다(6·7절은 5.1절의 결과 색인을 함께 사용한다).
- **저장 위치**: 단일 모델 벤치마크·다중 행 합성 패널은 `outputs/<모델 이름>/benchmark/`, 다중 모델 비교 표와 그림은 `outputs/benchmark/`에 저장한다.
- **표기**: 그림 라벨은 영어, 본문 및 해석 설명은 한국어 평서문으로 작성한다.

| 절 | 내용 | 주요 설정 변수 |
|---|---|---|
| 0 | 자료 저장 구조(전역 재사용·동기화 규칙)와 보조 모듈 초기화 | - |
| 1 | 비교 설정: 벤치마크 스위트, 기준 모델, 실행 스위치, 스냅샷·캐시 설정 | `SUITES`, `REFERENCE`, `RUN_MISSING_BENCHMARKS`, `SNAPSHOT_*`, `REFRESH_CACHE` |
| 2 | 모델 대장: 33개 전체 모델 자동 목록, 용어, 다중 행 시각화 패널 합성·재사용, 카드 점검 | `SHOW_GROUP` |
| 3 | 모델 카드(누적 기록): 그룹별 모델 제원, 학습·PPO·에이전트 요약, 4행 시각 패널(초기/종료 지도 + 학습 곡선 + PPO 진단 + 에이전트 분담) | 각 카드의 메모 |
| 4 | 학습 과정 비교 및 에이전트 분담 분석: 그룹별·전체 학습 곡선, PPO 내부 진단, 표본 효율성 대 수렴 성능, 팀 평균 대 에이전트 공정성(Gini·경로 중복) | `CURVE_GROUP`, `SMOOTH` |
| 5 | 공통 벤치마크: 결과 색인 양방향 동기화 및 빠진 평가 실행 | `RUN_SUITES`, `RUN_KINDS`, `BENCH_WORKERS` |
| 6 | 공통 벤치마크 성능 비교 그림: 스위트별 세부 분석(6.1~6.9) + 다목적 파레토 프런티어·이동 효율(6.10) + 조건 일반화 행렬·저하 후회(6.11) | `SUITE_NAME`, `GRID_CONDITION` |
| 7 | 순위표와 내보내기: 트랙 A(전체 33개 학습 모델·시도 전수 시각 대시보드) + 트랙 B(공통 벤치마크 스위트 다중 지표 시각 순위표 및 교차 규모 비교) | - |
| 8 | 해석 주의와 새 모델을 추가하는 순서 | - |

## Cell 1 id=8e10d5fc type=markdown execution=None

## 0. 초기 설정

### 0.1 자료 저장 구조 (재사용·동기화 규칙)

- **단일 모델 키 규칙**: 모든 학습 run은 `run_naming.py`가 정하는 고유 이름을 모델 키로 쓰며, `logs/`·`model/`·`outputs/`가 동일한 폴더 이름을 공유한다.
  - 형식: `<YYYYMMDD>_<HHMMSS>_<WxH>_<N>agents[_<run 이름>]` (예: `20260930_180203_246x146_16agents_large16_C0_seed7_2000upd`).
  - 보관 전이거나 중간에 멈춘 run도 같은 규칙의 키로 식별한다.
- **전역 재활용 원칙**: 각 모델 폴더에 분석 결과나 그림이 있으면 그대로 재사용하고, 빠진 파일만 기존 로그(`metrics.csv`, `trajectory.csv`, `known_map_final.npy`)에서 생성해 저장한다.

| 폴더 | 들어 있는 자료 | 이 노트북이 읽는 것 | 이 노트북이 쓰는 것 |
|---|---|---|---|
| `model/<이름>/` | 보관된 체크포인트(`best`·`last`), `config.json`, `manifest.json` | 체크포인트, 설정, 보관 정보 | 쓰지 않는다(보관본 보존) |
| `runs/<run 폴더>/` | 학습 원시 기록 `metrics.csv`, `config.json` | 평가 곡선 및 학습 모드 PPO 지표(`entropy`, `value_loss`, `policy_loss`, `approx_kl`) | 쓰지 않는다 |
| `logs/<이름>/` | 학습 로그 `train.log`, `stdout.log` | 필요 시 실행 이력 확인 | 재생·벤치마크 실행 로그 `nb04_*.log` |
| `outputs/<이름>/training/` | 02 노트북의 학습 곡선·PPO 진단 개별 PNG 7종 및 `summary.json` | 개별 PNG(`coverage_curve.png`, `steps_curve.png`, `reward_curve.png`, `collisions_curve.png`, `ppo_diagnostics.png`, `episode_return.png`, `Fault_events.png`) | 파일이 없을 때만 `metrics.csv`로부터 생성 |
| `outputs/<이름>/episode_<종류>/` | 대표 에피소드 재생 결과(`initial_map.png`, `final_map.png`, `coverage_over_time.png`, `trajectory.csv`, `known_map_final.npy`) | 지도 스냅샷, 시간별 커버리지, 에이전트 궤적 로그 | 재생 결과가 없을 때만 1회 재생해 저장 |
| `outputs/<이름>/agents_<종류>/` | 에이전트별 보상·발견·생존·방문 밀도 PNG 4종 및 `agent_comparison.csv` | `agent_comparison.csv`, `reward_breakdown.png`, `discovered_cells.png`, `density_heatmap.png` | 파일이 없을 때만 `trajectory.csv`에서 시뮬레이션 재실행 없이 즉시 계산 |
| `outputs/<이름>/benchmark/` | 이 노트북의 모델별 요약 캐시 및 다중 행 합성 패널 | 아래 6종 파일 | 없거나 원본이 바뀐 항목만 갱신 |
| `outputs/benchmark/` | 전체 모델을 함께 비교하는 다중 모델 표·시각화 | - | 집계 및 비교 그림 저장 |

`outputs/<이름>/benchmark/` 안의 관리 파일:

| 파일 | 내용 | 다시 만드는 때 |
|---|---|---|
| `model_info.json` | 모델 제원, 학습 중 평가 요약·곡선, 학습 모드 PPO 진단 요약·곡선(v3) | 원본 파일(`metrics.csv`, `config.json`, 체크포인트) 지문이 바뀌었거나 `REFRESH_CACHE = True`일 때 |
| `snapshot_<종류>_s<시드>.png` | 시뮬레이션 초기화(왼쪽)/종료(오른쪽) 1x2 지도 패널 | 그림이 없거나 `episode_<종류>/`의 원본 PNG보다 오래됐을 때 |
| `pair_progress_a.png`, `pair_progress_b.png` | `training/` 개별 PNG를 1x2로 묶은 학습·평가 진행 그림(Train Coverage + Eval Coverage / Eval Steps + Train Invalid Goals & Collisions) | 그림이 없거나 `training/` 개별 PNG보다 오래됐을 때 |
| `pair_ppo_a.png`, `pair_ppo_b.png`, `pair_ppo_c.png` | PPO 진단 1x2 그림(Train Return + Policy Entropy / Value Loss + Approx KL / Policy Loss + Eval Return) | 그림이 없거나 `training/` 개별 PNG보다 오래됐을 때 |
| `pair_episode_<종류>_s<시드>.png` | `episode_<종류>/`의 Episode Coverage Curve + Episode Reward Curve 1x2 그림(`agents_<종류>/`의 PNG는 합치지 않고 원본 그대로 한 장씩 보여 준다) | 그림이 없거나 원본 PNG보다 오래됐을 때 |
| `weights.json` | 학습별 주요 가중치: PPO 하이퍼파라미터, 실효 보상 계수, 체크포인트 파라미터 수·L2 노름·`best`→`last` 이동량 | `config.json`이나 체크포인트가 바뀌었을 때, 또는 `REFRESH_CACHE = True` |
| `episodes.jsonl` | 이 모델의 공통 벤치마크 에피소드 기록 | `results/compare_episodes/`와 양방향 병합한 결과가 바뀌었을 때 |
| `card.md` | 모델 카드 마크다운 본문(3절과 동일 형식) | 2.4절 또는 카드 갱신 함수를 실행할 때 |

- **벤치마크 기록의 양방향 동기화**:
  - `results/compare_episodes/`(평가 원본)와 각 모델의 `outputs/<이름>/benchmark/episodes.jsonl`을 함께 읽어 병합한다(완료된 에피소드가 우선하며, 동등하면 최신 기록을 선택한다).
  - 병합 결과가 모델 폴더의 `episodes.jsonl`과 다르면 자동으로 갱신해, 어느 한쪽만 남아도 전체 벤치마크 분석을 재현할 수 있다.

### 0.2 경로와 보조 모듈

- 프로젝트 루트를 찾고 보조 모듈 `scripts/model_benchmark.py`를 불러온다.
- 보조 모듈이 맡는 일: 모델 카탈로그 탐색, 학습·에이전트·벤치마크 자료의 재사용 검증 및 다중 행 이미지 합성, 공통 벤치마크 색인·통계·시각화 생성.
- 외부 데이터프레임 패키지 없이 표준 라이브러리, `numpy`, `matplotlib`만 사용한다.

## Cell 2 id=c768b542 type=code execution=1

import sys, json, time, importlib
from pathlib import Path

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "train.py").exists())
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
import model_benchmark as mb
importlib.reload(mb)   # 모듈 수정 시 커널 재시작 없이 즉시 반영한다

import numpy as np
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
from IPython.display import Image, Markdown, display

OUT = ROOT / "outputs" / "benchmark"        # 다중 모델 비교 표·그림 저장 위치
OUT.mkdir(parents=True, exist_ok=True)
print("project root:", ROOT)
print("kernel python:", sys.executable)
print("outputs:", OUT)

Saved output:

project root: C:\AIMLAB\projects\MA-SLAM-Goal-Selection
kernel python: C:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe
outputs: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark


## Cell 3 id=37e13cc7 type=markdown execution=None

## 1. 비교 설정

### 1.1 벤치마크 스위트

- **스위트** : 같은 규모(그룹)의 모델들을 동일한 환경 조건과 평가 시드에서 공정하게 비교하는 규약이다.
  - 고정 항목: 
    - 로봇 수
    - 지도 타일 크기
    - 실행 방식(`grid`)
    - 평가 시드(기본 20000~20019, 20개 시드)
    - 이름 붙은 평가 조건 집합
  - 평가 시드 20000~20019는 학습 중 평가 시드(10007~) 및 대표 재생 시드(7)와 겹치지 않는다.
  - 정책 행동 선택은 결정론적 `argmax`로 통일한다.
- **그룹** : `<로봇 수>agents_<타일>_<관측 방식>`으로 정의한다.
  - 관측 방식이 `map`인 모델(Stage 1a 4대 1x1)은 지도 크기에 신경망 입력 차원이 고정되므로 같은 지도 그룹 안에서 비교한다.
- **실제 평가 환경 매칭**:
  - 조건 이름 문자열이 아니라 그 조건이 모델에 부여하는 **실제 환경 설정(고장 + 통신)**으로 에피소드 결과를 연결한다.
  - `large64_faults` 스위트는 모든 조건에 `comm_preset: "ideal"`을 명시해, `meshlos`로 학습한 모델도 고장 내성 비교 시에는 다른 64대 모델과 똑같은 통신 조건에서 평가한다(통신 제약 영향은 `large64_comm`에서 분리 측정한다).

## Cell 4 id=faf4e7fa type=code execution=2

# ---- 1.1 벤치마크 스위트 ----
FAULT_A = {"fault_json": {"actuator_rate": 2e-3, "max_failed_fraction": 0.5}}                       # 16대 구동부 고장 run과 같은 설정
FAULT_W = {"fault_json": {"wear_enabled": True, "max_failed_fraction": 0.5}}                         # 마모
FAULT_AH = {"fault_json": {"actuator_rate": 8e-4, "hazard_growth": 3.0, "max_failed_fraction": 0.5}}  # 구동부 고장 + 시간 노후화
FAULT_S = {"fault_json": {"shutdown_rate": 5e-3, "max_failed_fraction": 0.5}}                        # 무작위 정지(64대 shutdown5e3 run)

SUITES = {s.name: s for s in [
    # 16대, 5x5 지도: 고장 조합 실험(보고서 008 4절)의 교차평가
    mb.Suite("large16_faults", group="16agents_5x5_local", agents=16, map_tiles="5x5",
             conditions={"none": {}, "A": FAULT_A, "W": FAULT_W, "AH": FAULT_AH}),
    # 64대, 5x5 지도: 통신 제약(보고서 008 3절 meshlos 게이트와 같은 조건)
    mb.Suite("large64_comm", group="64agents_5x5_local", agents=64, map_tiles="5x5",
             conditions={"ideal": {"comm_preset": "ideal"}, "R0.5": {"comm_preset": "mesh", "comm_json": {"comm_range": 0.5}},
                         "LOS30": {"comm_preset": "mesh", "comm_json": {"require_los": True}}}),
    # 64대, 5x5 지도: 고장(통신은 ideal로 고정해 mesh로 학습한 모델도 같은 환경에서 잰다)
    mb.Suite("large64_faults", group="64agents_5x5_local", agents=64, map_tiles="5x5",
             conditions={"none": {"comm_preset": "ideal"}, "A": {**FAULT_A, "comm_preset": "ideal"},
                         "S": {**FAULT_S, "comm_preset": "ideal"}}),
    # 4대, 5x5 지도(large_4)
    mb.Suite("large4", group="4agents_5x5_local", agents=4, map_tiles="5x5", conditions={"none": {}, "A": FAULT_A}),
    # 4대, 1x1 지도: Stage 1a 보상 스케일링 캠페인(C0~C4)
    mb.Suite("stage1a_4a_1x1", group="4agents_1x1_map", agents=4, map_tiles="1x1", conditions={"none": {}}),
]}
for s in SUITES.values():
    print(f"{s.name:16s} group={s.group:20s} {s.agents:2d}대 {s.map_tiles} 시드 {s.seed_base}~{s.seed_base + s.seeds - 1} 조건 {list(s.conditions)}")

Saved output:

large16_faults   group=16agents_5x5_local   16대 5x5 시드 20000~20019 조건 ['none', 'A', 'W', 'AH']
large64_comm     group=64agents_5x5_local   64대 5x5 시드 20000~20019 조건 ['ideal', 'R0.5', 'LOS30']
large64_faults   group=64agents_5x5_local   64대 5x5 시드 20000~20019 조건 ['none', 'A', 'S']
large4           group=4agents_5x5_local     4대 5x5 시드 20000~20019 조건 ['none', 'A']
stage1a_4a_1x1   group=4agents_1x1_map       4대 1x1 시드 20000~20019 조건 ['none']


## Cell 5 id=615f7a14 type=markdown execution=None

### 1.2 기준 모델, 실행 스위치, 스냅샷·캐시 설정

- `REFERENCE`: 
    - 6.2절·6.6절·6.11절의 시드 짝지은 비교에서 기준선(Baseline)이 되는 모델이다. 
    - 그룹마다 `(학습 조건 이름, 시드)`로 지정하며, 체크포인트 종류(`best`/`last`)는 비교 대상과 일치시킨다.
- `RUN_MISSING_BENCHMARKS`: 
    - 기본값은 안전한 `False`다. `True`로 바꿨을 때만 
    - 5.2절에서 아직 채워지지 않은 공통 벤치마크 평가를 실행한다.
- `SNAPSHOT_KIND`, `SNAPSHOT_SEED`: 
    - 2.3절·3절·4.5절·7.1절의 대표 재생 에피소드 및 에이전트 분담 분석에 사용할 체크포인트 종류(`last`)와 시드(`7`)다.
- `MAKE_MISSING_SNAPSHOTS`: `True`면 대표 재생 결과가 없는 완료 모델에 한해서만 1회 재생을 수행하고, 이미 `episode_last/`가 있는 모델은 파일만 재활용한다.
- `REFRESH_CACHE`: `True`면 원본 파일 지문이 같아도 `model_info.json`과 다중 행 시각화 패널을 강제로 다시 생성한다(평소에는 `False`).

## Cell 6 id=664d1860 type=code execution=3

# ---- 1.2 기준 모델, 실행 스위치, 스냅샷 설정 ----
KINDS = ("best", "last")                 # 비교할 체크포인트 종류
REFERENCE = {                            # 그룹 -> (학습 조건 이름, 시드)
    "16agents_5x5_local": ("C0", 7),
    "64agents_5x5_local": ("C0", 7),
    "4agents_5x5_local": ("base", 7),
    "4agents_1x1_map": ("C0", 7),
}
RUN_MISSING_BENCHMARKS = False           # False(기본 안전값): 5.2절에서 빠진 평가 명령만 확인하고 실행하지 않는다
RUN_SUITES = ["large16_faults"]          # RUN_MISSING_BENCHMARKS=True일 때 채울 대상 스위트
RUN_KINDS = ("best", "last")             # 평가할 체크포인트 종류
BENCH_WORKERS = 1                        # 동시 실행 평가 프로세스 수(평가 1개 = CPU 스레드 2개)

SNAPSHOT_KIND = "last"                   # 2.3절·3절·4.5절 대표 재생 체크포인트
SNAPSHOT_SEED = 7                        # 대표 재생 시드
MAKE_MISSING_SNAPSHOTS = True            # True: 재생 결과가 없는 완료 모델만 새로 재생(이미 있으면 100% 재사용)
REFRESH_CACHE = False                    # True: model_info.json 및 합성 패널 강제 재계산

## Cell 7 id=4d34ac4b type=markdown execution=None

## 2. 모델 대장: 목록, 용어, 다중 행 시각화 재활용

### 2.1 자동 목록 (전체 33개 학습 run·시도)

- `runs/<run>/config.json`이 존재하는 모든 본 학습 run(50 update 이상, 스모크 테스트 제외)을 자동으로 수집한다.
- 보관 위치 매칭:
  - `model/<이름>/`: `manifest.json`의 `source_run_dir`로 연결한다.
  - `checkpoints/campaign/<run 이름>_<커밋>/`: Stage 1a 보호 사본과 타임스탬프 기준으로 짝짓는다.
- 주요 열 설명:
  - `status`: `done` 학습 완료(31개 체크포인트 보유 + 1개 초기 레거시), `stopped` 중간 정지(1개, 90/1200 update).
  - `cov(last5)`·`steps`·`coll`: 학습 중 평가(25 update 주기)의 마지막 5회 평균 커버리지, 스텝, 에피소드당 충돌 수.
  - `0.95@`: 학습 중 평가에서 목표 커버리지 0.95에 처음 도달한 update(표본 효율성 지표).
  - `ent(last10)`·`vloss`: 학습 모드 마지막 10 update 평균 정책 엔트로피와 가치 손실.
- 모든 요약 수치는 `outputs/<이름>/benchmark/model_info.json` 캐시를 먼저 읽고, 원본이 변경된 경우에만 갱신한다.

## Cell 8 id=d11c24a8 type=code execution=4

MODELS = mb.discover_models(use_cache=not REFRESH_CACHE)
BY_KEY = {m.key: m for m in MODELS}
GROUPS = sorted({m.group for m in MODELS}, key=lambda g: (int(g.split("agents")[0]), g))

def _fmt(v, nd=3):
    return "-" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))

_cache = {s: sum(m.cache == s for m in MODELS) for s in ("reused", "written")}
print(f"학습 run {len(MODELS)}개, 그룹 {len(GROUPS)}개 | model_info.json 재사용 {_cache['reused']}개, 새로 계산·저장 {_cache['written']}개\n")
for g in GROUPS:
    print(f"== {g}")
    print(f"  {'condition':16s} {'seed':>4s} {'upd':>9s} {'status':>8s} {'ckpt':>9s} {'where':>9s} {'cov(last5)':>10s} {'steps':>6s} {'coll':>6s} {'0.95@':>6s} {'ent':>6s} {'hours':>5s}  key")
    for m in [m for m in MODELS if m.group == g]:
        r = mb.catalogue_rows([m])[0]
        ent = m.training.get("last10_entropy")
        print(f"  {r['condition']:16s} {r['seed']!s:>4s} {r['updates']!s:>9s} {r['status']:>8s} {r['checkpoints']:>9s} {r['where']:>9s} "
              f"{_fmt(r['last5_cov']):>10s} {_fmt(r['last5_steps'], 1):>6s} {_fmt(r['last5_coll'], 1):>6s} {_fmt(r['first_0.95']):>6s} "
              f"{_fmt(ent, 2):>6s} {_fmt(r['wall_h'], 1):>5s}  {r['key']}")
mb.write_csv(mb.catalogue_rows(MODELS), OUT / "model_catalogue.csv")
print("\n저장:", OUT / "model_catalogue.csv")

Saved output:

학습 run 33개, 그룹 4개 | model_info.json 재사용 33개, 새로 계산·저장 0개

== 4agents_1x1_map
  condition        seed       upd   status      ckpt     where cov(last5)  steps   coll  0.95@    ent hours  key
  base                7      2000     done         -         -      0.962   10.9    0.3     50   1.49   1.2  20260922_115326_50x30_4agents
  pilot_C0            7       400     done best+last campaign/      0.960   24.0    8.8     25   3.14   0.3  20260929_011856_50x30_4agents_pilot_C0_seed7
  C0                  7       400     done best+last campaign/      0.960   24.0    8.8     25   3.14   0.3  20260929_013954_50x30_4agents_C0_seed7
  C0                 13       400     done best+last campaign/      0.955   20.2   23.4     25   2.56   0.3  20260929_015729_50x30_4agents_C0_seed13
  C0                 29       400     done best+last campaign/      0.956   35.0   19.2     50   3.94   0.2  20260929_021312_50x30_4agents_C0_seed29
  C0b                 7       400     done best+last campaign/      0.956   26.7   85.5     25   2.36   0.2  20260929_022424_50x30_4agents_C0b_seed7
  C0b                13       400     done best+last campaign/      0.957   23.6   11.3     25   2.48   0.2  20260929_023533_50x30_4agents_C0b_seed13
  C0b                29       400     done best+last campaign/      0.958   26.2   19.2     25   2.90   0.2  20260929_024640_50x30_4agents_C0b_seed29
  C1                  7       400     done best+last campaign/      0.958   20.7    5.0     25   2.18   0.2  20260929_025744_50x30_4agents_C1_seed7
  C1                 13       400     done best+last campaign/      0.958   24.4   21.9     50   2.24   0.2  20260929_030850_50x30_4agents_C1_seed13
  C1                 29       400     done best+last campaign/      0.956   28.4   13.1     75   3.61   0.2  20260929_031957_50x30_4agents_C1_seed29
  C2                  7       400     done best+last campaign/      0.960   29.9   17.0     25   3.01   0.2  20260929_033108_50x30_4agents_C2_seed7
  C2                 13       400     done best+last campaign/      0.956   23.7   23.3     25   2.08   0.2  20260929_034219_50x30_4agents_C2_seed13
  C2                 29       400     done best+last campaign/      0.959   23.4    5.2     25   3.26   0.2  20260929_035325_50x30_4agents_C2_seed29
  C3                  7       400     done best+last campaign/      0.959   23.2   11.0     50   2.57   0.2  20260929_040432_50x30_4agents_C3_seed7
  C3                 13       400     done best+last campaign/      0.958   22.9   27.1     50   2.87   0.2  20260929_041537_50x30_4agents_C3_seed13
  C3                 29       400     done best+last campaign/      0.960   24.6   34.7     25   3.25   0.2  20260929_042646_50x30_4agents_C3_seed29
  C4                  7       400     done best+last campaign/      0.956   24.4    3.8     25   2.97   0.2  20260929_043758_50x30_4agents_C4_seed7
  C4                 13       400     done best+last campaign/      0.958   23.9   27.1     50   2.31   0.2  20260929_044906_50x30_4agents_C4_seed13
  C4                 29       400     done best+last campaign/      0.958   23.0   13.7     25   2.95   0.2  20260929_050013_50x30_4agents_C4_seed29
  C3                  7   90/1200  stopped         -         -      0.927   76.9  202.0     50   5.05   0.0  20260929_141603_50x30_4agents_C3_seed7_pilot1200
== 4agents_5x5_local
  condition        seed       upd   status      ckpt     where cov(last5)  steps   coll  0.95@    ent hours  key
  base                7      2000     done best+last    model/      0.413  120.0   31.5      -   2.57   1.1  20260929_144534_246x146_4agents
  base                7      2000     done best+last    model/      0.413  120.0   31.5      -   2.57   1.0  20260929_162719_246x146_4agents
== 16agents_5x5_local
  condition        seed       upd   status      ckpt     where cov(last5)  steps   coll  0.95@    ent hours  key
  C0                  7      2000     done best+last    model/      0.951  103.2  362.3   1150   2.75   2.2  20260930_180203_246x146_16agents_large16_C0_seed7_2000upd
  actuator            7      2000     done best+last    model/      0.920  119.6  240.6      -   2.92   2.0  20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd
  wear                7      2000     done best+last    model/      0.949  106.0   14.9     75   2.59   2.4  20260930_223035_246x146_16agents_large16_wear_seed7_2000upd
  actuatorhazard      7      2000     done best+last    model/      0.942  113.5  395.4      -   2.66   2.0  20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd
== 64agents_5x5_local
  condition        seed       upd   status      ckpt     where cov(last5)  steps   coll  0.95@    ent hours  key
  C0                  7      2000     done best+last    model/      0.954   18.3    3.6     25   1.61   7.4  20260930_025428_246x146_64agents_large64_C0_seed7_2000upd
  C3                  7      2000     done best+last    model/      0.955   18.0   10.3     25   1.61   7.3  20260930_102835_246x146_64agents_large64_C3_seed7_2000upd
  C0                 13      2000     done best+last    model/      0.955   19.0    3.3     25   1.56   7.2  20261001_030314_246x146_64agents_large64_C0_seed13_2000upd
  C0                 29      2000     done best+last    model/      0.955   19.0   11.8     25   1.58   7.2  20261001_101836_246x146_64agents_large64_C0_seed29_2000upd
  meshlos             7      2000     done best+last    model/      0.955   18.6   19.5     50   1.67   7.3  20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd
  shutdown5e3         7      2000     done best+last    model/      0.954   20.4   13.2     25   1.99   6.9  20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd

저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\model_catalogue.csv


## Cell 9 id=079d0402 type=markdown execution=None

### 2.2 용어

#### 이름 규칙과 줄임말

- **짧은 이름** `<로봇 수>a <학습 조건> s<시드>`: 예를 들어 `16a C0 s7`은 16대, 학습 조건 C0, 학습 시드 7을 뜻한다.
- **모델 키**: 보관된 모델은 `model/` 폴더 이름(`<학습 시작 날짜>_<시각>_<지도 WxH>_<N>agents[_<run 이름>]`), 보관되지 않은 run은 `runs/` 폴더 이름과 짝지은 표준 이름이다.
- **`best` / `last`**: 같은 학습 run에서 저장된 두 체크포인트다.
  - `best`: 학습 중 평가 커버리지가 가장 높았던 시점(동률이면 평가 보상이 높은 시점).
  - `last`: 마지막 update 시점.
- **그룹**: `<로봇 수>agents_<타일>_<관측 방식>`. 관측 방식 `local`은 로봇 주변 33x33 국소 창 + KNN 이웃 특징, `map`은 지도 전체 관측이다.
- **학습 시드와 평가 시드**: 학습 시드(`s7`, `s13`, `s29`)는 독립적인 신경망 초기화·환경 난수 계통을 뜻하며, 평가 시드(`20000~20019`)는 학습된 체크포인트를 동일한 20개 시험 배치에서 짝지어 비교하는 데 쓴다.

#### 학습 조건(run 이름의 조건 부분)

| 이름 | 뜻 | 설정(기준 보상 `v2` 위에 바꾼 것) |
|---|---|---|
| `base` | run 이름을 따로 주지 않은 기본 실행(`masked_ippo_frontier`) | 2026-09-22 run은 초기 `legacy` 보상(4대 1x1), 2026-09-29 두 run은 `large_4`(4대 5x5, `local` 관측) |
| `pilot_C0` | Stage 1a 본 실험 전 400 update 수렴 여부를 점검한 파일럿(2026-09-29) | `C0`와 동일 |
| `C0` | 기준선(Baseline): 보상 `v2` 그대로, 고장 없음, 이상적 통신(`ideal`) | 없음 |
| `C0b` | 통제군: 팀 성공 보너스를 제거해 성공 보너스 자체의 기여를 분리 확인 | `{"success_bonus": 0.0}` |
| `C1` | 팀 보상 스케일링 `1/N`을 성공 보너스 항에만 적용 | `{"team_scaling_mode": "inv_n"}` |
| `C2` | 팀 보상 스케일링 `1/√N`을 성공 보너스 항에만 적용 | `{"team_scaling_mode": "inv_sqrt_n"}` |
| `C3` | 팀 보상 스케일링 `1/N`을 4개 팀 공유 항(성공 보너스, 프런티어 효용, 진행, 사회적 거리 보너스)에 적용 | `{"team_scaling_mode": "inv_n", "team_scaling_terms": [4개 항]}` |
| `C4` | 팀 보상 스케일링 `1/√N`을 같은 4개 항에 적용 | `{"team_scaling_mode": "inv_sqrt_n", "team_scaling_terms": [4개 항]}` |
| `actuator`(A) | 구동부 고장: 로봇·스텝마다 0.2% 확률로 이동 불능(감지·통신·중계는 유지) | `{"actuator_rate": 0.002, "max_failed_fraction": 0.5}` |
| `wear`(W) | 마모 고장: 충돌 시 누적된 숨은 마모가 임계값을 넘으면 구동부 고장 발생 | `{"wear_enabled": true, "max_failed_fraction": 0.5}` |
| `actuatorhazard`(AH) | 구동부 고장 + 시간 노후화: 에피소드 후반으로 갈수록 고장률이 최대 4배까지 증가 | `{"actuator_rate": 0.0008, "hazard_growth": 3.0, "max_failed_fraction": 0.5}` |
| `meshlos` | 통신 거리 30칸 + 시야선(벽 차폐) 제약 아래에서 학습(64대) | 통신 `mesh` + `{"require_los": true}` |
| `shutdown5e3` | 무작위 완전 정지: 로봇·스텝마다 0.5% 확률로 감지·통신까지 멈추고 정적 장애물화(64대) | `{"shutdown_rate": 0.005, "max_failed_fraction": 0.5}` |

#### 평가 조건(공통 벤치마크 스위트의 조건 이름)

| 이름 | 뜻 |
|---|---|
| `none` | 고장 없음, 통신은 스위트 기본값(64대 고장 스위트는 `ideal` 고정) |
| `A`, `W`, `AH` | 위 표의 `actuator`, `wear`, `actuatorhazard`와 동일한 고장 설정 |
| `S` | 위 표의 `shutdown5e3`와 동일한 무작위 완전 정지 설정 |
| `ideal` | 통신 제약 없음(모든 로봇이 전역 지도를 즉시 공유하고 이웃 정보를 제한 없이 수신) |
| `R0.5` | 통신 거리 0.5칸 극단 제약: 사실상 모든 이웃 통신을 차단해 이웃 특징 의존도를 검증하는 조건 |
| `LOS30` | 통신 거리 30칸 + 시야선(`meshlos` 학습 조건과 동일) |

## Cell 10 id=cb7d2bd4 type=markdown execution=None

### 2.3 시뮬레이션 스냅샷 및 학습 과정·에이전트 분석 그림 준비

- 시뮬레이션을 매번 다시 돌리지 않고 기존 산출물을 재활용해, 모델마다 아래 순서로 그림을 준비한다. 
- 그림 1은 한 장, 2~4는 가로 1x2 한 쌍씩이라 한 줄에 두 그래프까지만 들어간다.

  1. **그림 1 (`snapshot_<종류>_s<시드>.png`)**: 대표 에피소드(`last`, 시드 7)의 초기화 직후 지도(왼쪽)와 종료 시점 지도(오른쪽) 1x2.
  2. **그림 2 학습·평가 진행** (`outputs/<이름>/training/` 재활용):
     - `pair_progress_a.png`: Train Coverage + Eval Coverage.
     - `pair_progress_b.png`: Eval Steps + Train Invalid Goals & Collisions.
  3. **그림 3 PPO 진단** (`outputs/<이름>/training/` 재활용):
     - `pair_ppo_a.png`: Train Return + Policy Entropy.
     - `pair_ppo_b.png`: Value Loss + Approx KL.
     - `pair_ppo_c.png`: Policy Loss + Eval Return.
  4. **그림 4 대표 에피소드와 에이전트 분석**:
     - `pair_episode_<종류>_s<시드>.png`: Episode Coverage Curve + Episode Reward Curve (`episode_<종류>/` 재활용).
     - 그 아래로 `agents_<종류>/`의 PNG(`exploration_area_bar`, `contribution_distribution`, `agent_exploration_curves`, `agent_reward_curves`, `visit_density_idle`, `pair_distance`, `pair_overlap_heatmap`, 고장 run은 `status_timeline`)를 합치지 않고 한 장씩 보여 준다.
     
- **재활용 순서**:
  - 개별 PNG가 이미 있으면 그대로 읽고, 없는 모델만 기존 `runs/<run>/metrics.csv`와 `outputs/<이름>/episode_last/trajectory.csv`에서 시뮬레이션 없이 만든다.
  - 합쳐 둔 `pair_*.png`가 원본보다 새것이면 다시 합치지 않는다.

## Cell 11 id=1027d2bf type=markdown execution=None


- 각 모델에 대해 시뮬레이션을 매번 다시 돌리지 않고, 기존 산출물을 재활용해 **4줄 구성의 표준 시각화 패널**을 준비한다.
  1. **1행 (`snapshot_<종류>_s<시드>.png`)**: 대표 에피소드(`last`, 시드 7)의 초기화 직후 지도(왼쪽)와 종료 시점 지도(오른쪽) 1x2 스냅샷.
  2. **2행 (`training_curves_row.png`)**: `outputs/<이름>/training/`의 학습 중 평가 곡선 4종(`coverage_curve.png`, `steps_curve.png`, `collisions_curve.png`, `reward_curve.png`)을 나란히 묶은 1x4 가로 패널.
  3. **3행 (`training_ppo_row.png`)**: `outputs/<이름>/training/`의 PPO 내부 진단(`ppo_diagnostics.png`), 학습 에피소드 보상(`episode_return.png`), 고장 사건 추이(`Fault_events.png`, 해당 시) 가로 패널.
  4. **4행 (`episode_agents_row_<종류>_s<시드>.png`)**: 대표 에피소드의 시간별 커버리지 진행(`coverage_over_time.png`)과 `outputs/<이름>/agents_<종류>/`의 에이전트별 발견 셀 분담(`discovered_cells.png`), 보상 분해(`reward_breakdown.png`), 공간 방문 밀도(`density_heatmap.png`)를 묶은 1x4 가로 패널.
  
- **재활용 순서**:
  - 각 모델의 `training/` 및 `agents_last/` 개별 PNG가 이미 있으면 그대로 읽고, 없는 모델만 기존 `runs/<run>/metrics.csv`와 `outputs/<이름>/episode_last/trajectory.csv`에서 시뮬레이션 실행 없이 즉시 생성한다.
  - 합성 패널(`*_row.png`)도 이미 최신 상태로 존재하면 재합성하지 않고 즉시 건너뛴다.

## Cell 12 id=83fa9bcc type=code execution=5

from collections import Counter

vis_counts = Counter()
for m in MODELS:
    st = mb.ensure_model_visuals(
        m,
        kind=SNAPSHOT_KIND,
        seed=SNAPSHOT_SEED,
        make_missing_replay=MAKE_MISSING_SNAPSHOTS,
        regenerate=REFRESH_CACHE,
    )
    for k, v in st.items():
        vis_counts[(k, v)] += 1

snap_models = [m for m in MODELS if m.status == "done" and SNAPSHOT_KIND in m.checkpoints]
have = [m for m in snap_models if mb.snapshot_path(m, SNAPSHOT_KIND, SNAPSHOT_SEED).exists()]
print(f"전체 모델 {len(MODELS)}개 중 체크포인트 보유 완료 모델 {len(have)}/{len(snap_models)}개 다중 행 패널 준비 완료")
for stage in ("training_plots", "training_rows", "replay", "snapshot", "agent_plots", "episode_agents_row"):
    parts = [f"{act}={vis_counts[(stage, act)]}" for act in ("reused", "generated", "composed", "replayed", "skipped_no_ckpt", "missing") if vis_counts[(stage, act)]]
    print(f"  - {stage:20s}: {', '.join(parts)}")

Saved output:

전체 모델 33개 중 체크포인트 보유 완료 모델 31/31개 다중 행 패널 준비 완료
  - training_plots      : reused=33
  - training_rows       : reused=33
  - replay              : reused=31
  - snapshot            : reused=31
  - agent_plots         : reused=31
  - episode_agents_row  : reused=31


## Cell 13 id=9c088636 type=code execution=6

# 선택한 그룹(SHOW_GROUP)의 모델별 그림 1~4(1x2 쌍 단위)를 순서대로 미리보기
SHOW_GROUP = "16agents_5x5_local"
SHOW_MODELS = [m for m in have if m.group == SHOW_GROUP][:1]   # 한 모델만 미리 본다(전체는 3절 카드). 늘리려면 슬라이스를 지운다
for m in SHOW_MODELS:
    display(Markdown(f"#### 미리보기: `{m.short}` (`{m.key}`)"))
    paths = [mb.snapshot_path(m, SNAPSHOT_KIND, SNAPSHOT_SEED)]
    paths += [mb.pair_path(m, n) for n in mb.PAIR_SPECS]
    paths += [mb.episode_pair_path(m, SNAPSHOT_KIND, SNAPSHOT_SEED)]
    paths += [mb.agents_dir(m, SNAPSHOT_KIND, SNAPSHOT_SEED) / f for f in mb.AGENT_SINGLE_PNGS]
    for p in paths:
        if p.exists():
            display(Image(filename=str(p)))

Saved output:

<IPython.core.display.Markdown object>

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

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

## Cell 14 id=e7b87c22 type=markdown execution=None

### 2.4 카드가 없는 모델과 새 카드 초안

- 이 노트북 파일(저장된 내용)을 읽어 **3절(모델 카드)** 안의 카드 제목(`####`)이나 표 줄에 모델 키가 백틱(`` `키` ``)으로 기록되지 않은 모델을 찾는다.
- 학습이 끝난 모든 모델이 3절에 기록되어 있으면 `"학습이 끝난 모든 모델에 카드가 있다"`를 출력한다.
- 새로 추가된 모델이 있으면 4행 시각화 패널 링크와 PPO·에이전트 분담 요약이 포함된 마크다운 초안을 출력하고 `outputs/<이름>/benchmark/card.md`에 저장한다.

## Cell 15 id=58eb259a type=code execution=7

NOTEBOOK_PATH = ROOT / "notebooks" / "04_benchmark_models.ipynb"
_cells = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))["cells"]
_sec3, _inside = [], False                       # 3절("## 3.")부터 4절("## 4.") 전까지의 마크다운만 검사한다
for c in _cells:
    src = "".join(c["source"])
    if c["cell_type"] == "markdown" and src.startswith("## "):
        _inside = src.startswith("## 3.")
    if _inside and c["cell_type"] == "markdown":
        _sec3.append(src)
_card_lines = [l for s in _sec3 for l in s.splitlines() if l.startswith("#### ") or l.startswith("|")]
_text = "\n".join(_card_lines)
missing = [m for m in MODELS if f"`{m.key}`" not in _text]
waiting = [m for m in missing if m.status == "training"]
missing = [m for m in missing if m.status != "training"]
for m in waiting:
    print(f"학습 중(학습 끝난 뒤 카드 작성): {m.short}  {m.key}  ({m.training.get('train_updates', 0)}/{m.config.get('total_updates')} update)")
if not missing:
    print("학습이 끝난 모든 모델에 카드가 있다 (총 33개 학습 run 전수 등재 확인)")
for m in missing:
    print(f"---- 카드 없음: {m.key} (그룹 {m.group}) -> 3절의 '### ... 그룹 `{m.group}`' 아래에 붙인다")
    print(mb.model_card_markdown(m, SNAPSHOT_KIND, SNAPSHOT_SEED))
    print("저장:", mb.write_card(m, SNAPSHOT_KIND, SNAPSHOT_SEED))

Saved output:

학습이 끝난 모든 모델에 카드가 있다 (총 33개 학습 run 전수 등재 확인)


## Cell 16 id=25wtsmd type=markdown execution=None

### 2.5 학습별 주요 가중치 기록

- 모델마다 `config.json`과 체크포인트에서 아래 세 가지를 읽어 `outputs/<이름>/benchmark/weights.json`에 저장한다(원본이 그대로면 다시 계산하지 않는다). 각 모델 카드(3절)에도 같은 내용이 표로 들어 있다.
  - **PPO 하이퍼파라미터**: 학습률, 할인율, GAE λ, clip, value 계수, 엔트로피 계수(시작→끝), max grad norm, target KL, epoch, rollout, minibatch, hidden 차원.
  - **실효 보상 계수**: `reward_preset` 위에 `reward_json`을 얹어 학습 때와 같은 방식으로 푼 값(프리셋이 없는 첫 run은 `legacy`). 팀 스케일링 모드와 대상 항 포함.
  - **체크포인트 가중치 통계**: `best`·`last`의 파라미터 수, 전체·모듈별(`encoder`, `actor_head`, `critic_head`, `aux_embed`) L2 노름, `best`에서 `last`까지의 상대 이동량.
- 아래 셀은 33개 모델을 그룹별로 모은 표 세 개를 보여 준다. 모든 모델이 같은 값은 한 번만 적고, 모델마다 다른 항목만 모델별 표로 나눈다. 보상 표에서 굵은 값은 그 열에서 가장 흔한 값과 다른 모델이다.
- 체크포인트가 남지 않은 run은 설정에서 읽은 PPO·보상 가중치만 있고 신경망 칸은 `-`이다.
- 전체 표(보상 계수 전 항목 포함)는 `outputs/benchmark/model_weights.csv`로 내보낸다.

## Cell 17 id=25wtscd type=code execution=8

WEIGHT_ROWS = mb.export_weights_csv(MODELS, OUT / "model_weights.csv", regenerate=REFRESH_CACHE)
print(f"가중치 기록 {len(WEIGHT_ROWS)}개 모델, 열 {len(WEIGHT_ROWS[0])}개 -> {OUT / 'model_weights.csv'}")
_wt = mb.weights_overview_markdown(MODELS)
display(Markdown("#### 학습 가중치 표 1. PPO 하이퍼파라미터\n\n" + _wt["ppo"]))
display(Markdown("#### 학습 가중치 표 2. 실효 보상 계수\n\n" + _wt["reward"]))
display(Markdown("#### 학습 가중치 표 3. 체크포인트 가중치 통계\n\n" + _wt["network"]))

Saved output:

가중치 기록 33개 모델, 열 62개 -> C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\model_weights.csv


Saved output:

<IPython.core.display.Markdown object>

Saved output:

<IPython.core.display.Markdown object>

Saved output:

<IPython.core.display.Markdown object>

## Cell 18 id=0c218258 type=markdown execution=None

## 3. 모델 카드 (누적 기록)

- 모델마다 제원, 학습 중 평가 성적, 학습 말미 PPO 내부 진단, 대표 재생 에피소드(`last`, 시드 7)의 에이전트 작업 분담 지표, **학습 가중치**(PPO 하이퍼파라미터, 실효 보상 계수, 체크포인트 L2 노름)를 기록한다.
- 그림은 기존 `outputs/<모델 이름>/` 산출물을 재활용하며 1x2 한 쌍 이하로만 배치한다:
  1. **그림 1**: 시뮬레이션 초기화(왼쪽) / 종료(오른쪽).
  2. **그림 2**: 학습·평가 진행 2쌍(Train/Eval Coverage, Eval Steps + Train Invalid Goals & Collisions).
  3. **그림 3**: PPO 진단 3쌍(Train Return + Policy Entropy, Value Loss + Approx KL, Policy Loss + Eval Return).
  4. **그림 4**: Episode Coverage Curve + Episode Reward Curve 한 쌍, 이어서 에이전트 분석 그림 한 장씩.

## Cell 19 id=d6436cc5 type=markdown execution=None

### 3.1 그룹 `4agents_1x1_map` — Stage 1a 보상 스케일링 캠페인

- 설정:
  - 4대, 50x30 지도(1x1 타일), `map` 관측(지도 전체), 이웃 전부.
  - 400 update, 학습 시드 7·13·29 (파일럿 1개 + 6개 조건 x 3시드 = 19개 체크포인트 모델, 미보관 2개 포함 총 21개 run).
- 조건 정의:
  - 원본은 `docs/large_scale/campaign_stage1a_grid.json`과 `docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md`의 조건 표에 정의되어 있다.
- 표의 학습 중 평가 값은 마지막 5개 평가 지점(5 에피소드 평균)의 평균이며, 말미 엔트로피는 마지막 10 update 평균, 재생·분담 지표는 `last` 체크포인트 시드 7 재생 결과다.
- 메모:
  - 이 캠페인의 조건 비교 결과와 `C3` 승격 판단은 SPEC 4.1절 및 본 노트북 4.3~4.5절, 7.1절에 시각적으로 정리되어 있다.

## Cell 20 id=57cc305f type=markdown execution=None

#### `pilot_C0` — Stage 1a 그리드 전 파일럿

- C0 설정으로 400 update가 충분한지 확인했다(2026-09-29).
- 결과: 보상·커버리지는 안정 구간에 들었지만 스텝은 update 400에도 계속 줄었다(SPEC 4절 기록).

| 시드 | 보호 사본 | 커버리지(마지막 5) | 스텝 | 충돌 | 0.95 첫 도달 | 말미 엔트로피 | 재생 스텝(`last`) | 발견 불균등 Gini | 경로 중복(%) | 모델 키 |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | `pilot_C0_seed7_ccf8166` | 0.960 | 24.0 | 8.8 | 25 | 3.142 | 29 | 0.067 | 71.8% | `20260929_011856_50x30_4agents_pilot_C0_seed7` |

##### `4a pilot_C0 s7`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.29 | 50.46 | 10.00 | 13.92 | - |
| `last` | 732,386 | 53.31 | 50.47 | 10.02 | 13.93 | 1.7% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a pilot_C0 s7 초기화 / 종료](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a pilot_C0 s7 progress_a](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/benchmark/pair_progress_a.png)

![4a pilot_C0 s7 progress_b](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a pilot_C0 s7 ppo_a](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/benchmark/pair_ppo_a.png)

![4a pilot_C0 s7 ppo_b](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/benchmark/pair_ppo_b.png)

![4a pilot_C0 s7 ppo_c](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a pilot_C0 s7 에피소드 커브](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/benchmark/pair_episode_last_s7.png)

![4a pilot_C0 s7 exploration_area_bar](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/agents_last/exploration_area_bar.png)

![4a pilot_C0 s7 contribution_distribution](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/agents_last/contribution_distribution.png)

![4a pilot_C0 s7 agent_exploration_curves](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/agents_last/agent_exploration_curves.png)

![4a pilot_C0 s7 agent_reward_curves](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/agents_last/agent_reward_curves.png)

![4a pilot_C0 s7 visit_density_idle](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/agents_last/visit_density_idle.png)

![4a pilot_C0 s7 pair_distance](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/agents_last/pair_distance.png)

![4a pilot_C0 s7 pair_overlap_heatmap](../outputs/20260929_011856_50x30_4agents_pilot_C0_seed7/agents_last/pair_overlap_heatmap.png)

## Cell 21 id=f3f323b4 type=markdown execution=None

#### `C0` — 기준선

- 보상 `v2` 그대로.

| 시드 | 보호 사본 | 커버리지(마지막 5) | 스텝 | 충돌 | 0.95 첫 도달 | 말미 엔트로피 | 재생 스텝(`last`) | 발견 불균등 Gini | 경로 중복(%) | 모델 키 |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | `C0_seed7_9e38ff8` | 0.960 | 24.0 | 8.8 | 25 | 3.142 | 29 | 0.067 | 71.8% | `20260929_013954_50x30_4agents_C0_seed7` |
| 13 | `C0_seed13_9e38ff8` | 0.955 | 20.2 | 23.4 | 25 | 2.558 | 24 | 0.337 | 79.9% | `20260929_015729_50x30_4agents_C0_seed13` |
| 29 | `C0_seed29_9e38ff8` | 0.956 | 35.0 | 19.2 | 50 | 3.944 | 48 | 0.239 | 87.0% | `20260929_021312_50x30_4agents_C0_seed29` |

##### `4a C0 s7`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.29 | 50.46 | 10.00 | 13.92 | - |
| `last` | 732,386 | 53.31 | 50.47 | 10.02 | 13.93 | 1.7% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C0 s7 초기화 / 종료](../outputs/20260929_013954_50x30_4agents_C0_seed7/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C0 s7 progress_a](../outputs/20260929_013954_50x30_4agents_C0_seed7/benchmark/pair_progress_a.png)

![4a C0 s7 progress_b](../outputs/20260929_013954_50x30_4agents_C0_seed7/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C0 s7 ppo_a](../outputs/20260929_013954_50x30_4agents_C0_seed7/benchmark/pair_ppo_a.png)

![4a C0 s7 ppo_b](../outputs/20260929_013954_50x30_4agents_C0_seed7/benchmark/pair_ppo_b.png)

![4a C0 s7 ppo_c](../outputs/20260929_013954_50x30_4agents_C0_seed7/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C0 s7 에피소드 커브](../outputs/20260929_013954_50x30_4agents_C0_seed7/benchmark/pair_episode_last_s7.png)

![4a C0 s7 exploration_area_bar](../outputs/20260929_013954_50x30_4agents_C0_seed7/agents_last/exploration_area_bar.png)

![4a C0 s7 contribution_distribution](../outputs/20260929_013954_50x30_4agents_C0_seed7/agents_last/contribution_distribution.png)

![4a C0 s7 agent_exploration_curves](../outputs/20260929_013954_50x30_4agents_C0_seed7/agents_last/agent_exploration_curves.png)

![4a C0 s7 agent_reward_curves](../outputs/20260929_013954_50x30_4agents_C0_seed7/agents_last/agent_reward_curves.png)

![4a C0 s7 visit_density_idle](../outputs/20260929_013954_50x30_4agents_C0_seed7/agents_last/visit_density_idle.png)

![4a C0 s7 pair_distance](../outputs/20260929_013954_50x30_4agents_C0_seed7/agents_last/pair_distance.png)

![4a C0 s7 pair_overlap_heatmap](../outputs/20260929_013954_50x30_4agents_C0_seed7/agents_last/pair_overlap_heatmap.png)

##### `4a C0 s13`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.11 | 50.31 | 9.84 | 13.89 | - |
| `last` | 732,386 | 53.30 | 50.47 | 10.04 | 13.92 | 8.0% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C0 s13 초기화 / 종료](../outputs/20260929_015729_50x30_4agents_C0_seed13/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C0 s13 progress_a](../outputs/20260929_015729_50x30_4agents_C0_seed13/benchmark/pair_progress_a.png)

![4a C0 s13 progress_b](../outputs/20260929_015729_50x30_4agents_C0_seed13/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C0 s13 ppo_a](../outputs/20260929_015729_50x30_4agents_C0_seed13/benchmark/pair_ppo_a.png)

![4a C0 s13 ppo_b](../outputs/20260929_015729_50x30_4agents_C0_seed13/benchmark/pair_ppo_b.png)

![4a C0 s13 ppo_c](../outputs/20260929_015729_50x30_4agents_C0_seed13/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C0 s13 에피소드 커브](../outputs/20260929_015729_50x30_4agents_C0_seed13/benchmark/pair_episode_last_s7.png)

![4a C0 s13 exploration_area_bar](../outputs/20260929_015729_50x30_4agents_C0_seed13/agents_last/exploration_area_bar.png)

![4a C0 s13 contribution_distribution](../outputs/20260929_015729_50x30_4agents_C0_seed13/agents_last/contribution_distribution.png)

![4a C0 s13 agent_exploration_curves](../outputs/20260929_015729_50x30_4agents_C0_seed13/agents_last/agent_exploration_curves.png)

![4a C0 s13 agent_reward_curves](../outputs/20260929_015729_50x30_4agents_C0_seed13/agents_last/agent_reward_curves.png)

![4a C0 s13 visit_density_idle](../outputs/20260929_015729_50x30_4agents_C0_seed13/agents_last/visit_density_idle.png)

![4a C0 s13 pair_distance](../outputs/20260929_015729_50x30_4agents_C0_seed13/agents_last/pair_distance.png)

![4a C0 s13 pair_overlap_heatmap](../outputs/20260929_015729_50x30_4agents_C0_seed13/agents_last/pair_overlap_heatmap.png)

##### `4a C0 s29`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.19 | 50.38 | 9.88 | 13.90 | - |
| `last` | 732,386 | 53.30 | 50.48 | 9.94 | 13.93 | 5.3% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C0 s29 초기화 / 종료](../outputs/20260929_021312_50x30_4agents_C0_seed29/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C0 s29 progress_a](../outputs/20260929_021312_50x30_4agents_C0_seed29/benchmark/pair_progress_a.png)

![4a C0 s29 progress_b](../outputs/20260929_021312_50x30_4agents_C0_seed29/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C0 s29 ppo_a](../outputs/20260929_021312_50x30_4agents_C0_seed29/benchmark/pair_ppo_a.png)

![4a C0 s29 ppo_b](../outputs/20260929_021312_50x30_4agents_C0_seed29/benchmark/pair_ppo_b.png)

![4a C0 s29 ppo_c](../outputs/20260929_021312_50x30_4agents_C0_seed29/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C0 s29 에피소드 커브](../outputs/20260929_021312_50x30_4agents_C0_seed29/benchmark/pair_episode_last_s7.png)

![4a C0 s29 exploration_area_bar](../outputs/20260929_021312_50x30_4agents_C0_seed29/agents_last/exploration_area_bar.png)

![4a C0 s29 contribution_distribution](../outputs/20260929_021312_50x30_4agents_C0_seed29/agents_last/contribution_distribution.png)

![4a C0 s29 agent_exploration_curves](../outputs/20260929_021312_50x30_4agents_C0_seed29/agents_last/agent_exploration_curves.png)

![4a C0 s29 agent_reward_curves](../outputs/20260929_021312_50x30_4agents_C0_seed29/agents_last/agent_reward_curves.png)

![4a C0 s29 visit_density_idle](../outputs/20260929_021312_50x30_4agents_C0_seed29/agents_last/visit_density_idle.png)

![4a C0 s29 pair_distance](../outputs/20260929_021312_50x30_4agents_C0_seed29/agents_last/pair_distance.png)

![4a C0 s29 pair_overlap_heatmap](../outputs/20260929_021312_50x30_4agents_C0_seed29/agents_last/pair_overlap_heatmap.png)

## Cell 22 id=5fa8e3ce type=markdown execution=None

#### `C0b` — 통제군: 성공 보너스 0

- `{"success_bonus": 0.0}` — 성공 보너스 자체의 효과를 스케일링과 따로 본다.

| 시드 | 보호 사본 | 커버리지(마지막 5) | 스텝 | 충돌 | 0.95 첫 도달 | 말미 엔트로피 | 재생 스텝(`last`) | 발견 불균등 Gini | 경로 중복(%) | 모델 키 |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | `C0b_seed7_9e38ff8` | 0.956 | 26.7 | 85.5 | 25 | 2.365 | 28 | 0.136 | 74.3% | `20260929_022424_50x30_4agents_C0b_seed7` |
| 13 | `C0b_seed13_9e38ff8` | 0.957 | 23.6 | 11.3 | 25 | 2.481 | 20 | 0.130 | 66.7% | `20260929_023533_50x30_4agents_C0b_seed13` |
| 29 | `C0b_seed29_9e38ff8` | 0.958 | 26.2 | 19.2 | 25 | 2.903 | 26 | 0.157 | 61.5% | `20260929_024640_50x30_4agents_C0b_seed29` |

##### `4a C0b s7`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 0 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.30 | 50.46 | 10.07 | 13.92 | - |
| `last` | 732,386 | 53.30 | 50.46 | 10.07 | 13.92 | 0.0% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C0b s7 초기화 / 종료](../outputs/20260929_022424_50x30_4agents_C0b_seed7/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C0b s7 progress_a](../outputs/20260929_022424_50x30_4agents_C0b_seed7/benchmark/pair_progress_a.png)

![4a C0b s7 progress_b](../outputs/20260929_022424_50x30_4agents_C0b_seed7/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C0b s7 ppo_a](../outputs/20260929_022424_50x30_4agents_C0b_seed7/benchmark/pair_ppo_a.png)

![4a C0b s7 ppo_b](../outputs/20260929_022424_50x30_4agents_C0b_seed7/benchmark/pair_ppo_b.png)

![4a C0b s7 ppo_c](../outputs/20260929_022424_50x30_4agents_C0b_seed7/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C0b s7 에피소드 커브](../outputs/20260929_022424_50x30_4agents_C0b_seed7/benchmark/pair_episode_last_s7.png)

![4a C0b s7 exploration_area_bar](../outputs/20260929_022424_50x30_4agents_C0b_seed7/agents_last/exploration_area_bar.png)

![4a C0b s7 contribution_distribution](../outputs/20260929_022424_50x30_4agents_C0b_seed7/agents_last/contribution_distribution.png)

![4a C0b s7 agent_exploration_curves](../outputs/20260929_022424_50x30_4agents_C0b_seed7/agents_last/agent_exploration_curves.png)

![4a C0b s7 agent_reward_curves](../outputs/20260929_022424_50x30_4agents_C0b_seed7/agents_last/agent_reward_curves.png)

![4a C0b s7 visit_density_idle](../outputs/20260929_022424_50x30_4agents_C0b_seed7/agents_last/visit_density_idle.png)

![4a C0b s7 pair_distance](../outputs/20260929_022424_50x30_4agents_C0b_seed7/agents_last/pair_distance.png)

![4a C0b s7 pair_overlap_heatmap](../outputs/20260929_022424_50x30_4agents_C0b_seed7/agents_last/pair_overlap_heatmap.png)

##### `4a C0b s13`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 0 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.13 | 50.32 | 9.85 | 13.89 | - |
| `last` | 732,386 | 53.33 | 50.48 | 10.10 | 13.92 | 7.8% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C0b s13 초기화 / 종료](../outputs/20260929_023533_50x30_4agents_C0b_seed13/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C0b s13 progress_a](../outputs/20260929_023533_50x30_4agents_C0b_seed13/benchmark/pair_progress_a.png)

![4a C0b s13 progress_b](../outputs/20260929_023533_50x30_4agents_C0b_seed13/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C0b s13 ppo_a](../outputs/20260929_023533_50x30_4agents_C0b_seed13/benchmark/pair_ppo_a.png)

![4a C0b s13 ppo_b](../outputs/20260929_023533_50x30_4agents_C0b_seed13/benchmark/pair_ppo_b.png)

![4a C0b s13 ppo_c](../outputs/20260929_023533_50x30_4agents_C0b_seed13/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C0b s13 에피소드 커브](../outputs/20260929_023533_50x30_4agents_C0b_seed13/benchmark/pair_episode_last_s7.png)

![4a C0b s13 exploration_area_bar](../outputs/20260929_023533_50x30_4agents_C0b_seed13/agents_last/exploration_area_bar.png)

![4a C0b s13 contribution_distribution](../outputs/20260929_023533_50x30_4agents_C0b_seed13/agents_last/contribution_distribution.png)

![4a C0b s13 agent_exploration_curves](../outputs/20260929_023533_50x30_4agents_C0b_seed13/agents_last/agent_exploration_curves.png)

![4a C0b s13 agent_reward_curves](../outputs/20260929_023533_50x30_4agents_C0b_seed13/agents_last/agent_reward_curves.png)

![4a C0b s13 visit_density_idle](../outputs/20260929_023533_50x30_4agents_C0b_seed13/agents_last/visit_density_idle.png)

![4a C0b s13 pair_distance](../outputs/20260929_023533_50x30_4agents_C0b_seed13/agents_last/pair_distance.png)

![4a C0b s13 pair_overlap_heatmap](../outputs/20260929_023533_50x30_4agents_C0b_seed13/agents_last/pair_overlap_heatmap.png)

##### `4a C0b s29`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 0 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.27 | 50.45 | 9.97 | 13.93 | - |
| `last` | 732,386 | 53.34 | 50.50 | 10.04 | 13.94 | 3.8% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C0b s29 초기화 / 종료](../outputs/20260929_024640_50x30_4agents_C0b_seed29/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C0b s29 progress_a](../outputs/20260929_024640_50x30_4agents_C0b_seed29/benchmark/pair_progress_a.png)

![4a C0b s29 progress_b](../outputs/20260929_024640_50x30_4agents_C0b_seed29/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C0b s29 ppo_a](../outputs/20260929_024640_50x30_4agents_C0b_seed29/benchmark/pair_ppo_a.png)

![4a C0b s29 ppo_b](../outputs/20260929_024640_50x30_4agents_C0b_seed29/benchmark/pair_ppo_b.png)

![4a C0b s29 ppo_c](../outputs/20260929_024640_50x30_4agents_C0b_seed29/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C0b s29 에피소드 커브](../outputs/20260929_024640_50x30_4agents_C0b_seed29/benchmark/pair_episode_last_s7.png)

![4a C0b s29 exploration_area_bar](../outputs/20260929_024640_50x30_4agents_C0b_seed29/agents_last/exploration_area_bar.png)

![4a C0b s29 contribution_distribution](../outputs/20260929_024640_50x30_4agents_C0b_seed29/agents_last/contribution_distribution.png)

![4a C0b s29 agent_exploration_curves](../outputs/20260929_024640_50x30_4agents_C0b_seed29/agents_last/agent_exploration_curves.png)

![4a C0b s29 agent_reward_curves](../outputs/20260929_024640_50x30_4agents_C0b_seed29/agents_last/agent_reward_curves.png)

![4a C0b s29 visit_density_idle](../outputs/20260929_024640_50x30_4agents_C0b_seed29/agents_last/visit_density_idle.png)

![4a C0b s29 pair_distance](../outputs/20260929_024640_50x30_4agents_C0b_seed29/agents_last/pair_distance.png)

![4a C0b s29 pair_overlap_heatmap](../outputs/20260929_024640_50x30_4agents_C0b_seed29/agents_last/pair_overlap_heatmap.png)

## Cell 23 id=e4637a0b type=markdown execution=None

#### `C1` — 1/N 스케일링, 성공 보너스만

- `{"team_scaling_mode": "inv_n"}`

| 시드 | 보호 사본 | 커버리지(마지막 5) | 스텝 | 충돌 | 0.95 첫 도달 | 말미 엔트로피 | 재생 스텝(`last`) | 발견 불균등 Gini | 경로 중복(%) | 모델 키 |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | `C1_seed7_9e38ff8` | 0.958 | 20.7 | 5.0 | 25 | 2.180 | 22 | 0.195 | 55.7% | `20260929_025744_50x30_4agents_C1_seed7` |
| 13 | `C1_seed13_9e38ff8` | 0.958 | 24.4 | 21.9 | 50 | 2.240 | 26 | 0.146 | 60.6% | `20260929_030850_50x30_4agents_C1_seed13` |
| 29 | `C1_seed29_9e38ff8` | 0.956 | 28.4 | 13.1 | 75 | 3.612 | 30 | 0.228 | 75.6% | `20260929_031957_50x30_4agents_C1_seed29` |

##### `4a C1 s7`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.33 | 50.49 | 10.05 | 13.93 | - |
| `last` | 732,386 | 53.33 | 50.49 | 10.05 | 13.93 | 0.0% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C1 s7 초기화 / 종료](../outputs/20260929_025744_50x30_4agents_C1_seed7/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C1 s7 progress_a](../outputs/20260929_025744_50x30_4agents_C1_seed7/benchmark/pair_progress_a.png)

![4a C1 s7 progress_b](../outputs/20260929_025744_50x30_4agents_C1_seed7/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C1 s7 ppo_a](../outputs/20260929_025744_50x30_4agents_C1_seed7/benchmark/pair_ppo_a.png)

![4a C1 s7 ppo_b](../outputs/20260929_025744_50x30_4agents_C1_seed7/benchmark/pair_ppo_b.png)

![4a C1 s7 ppo_c](../outputs/20260929_025744_50x30_4agents_C1_seed7/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C1 s7 에피소드 커브](../outputs/20260929_025744_50x30_4agents_C1_seed7/benchmark/pair_episode_last_s7.png)

![4a C1 s7 exploration_area_bar](../outputs/20260929_025744_50x30_4agents_C1_seed7/agents_last/exploration_area_bar.png)

![4a C1 s7 contribution_distribution](../outputs/20260929_025744_50x30_4agents_C1_seed7/agents_last/contribution_distribution.png)

![4a C1 s7 agent_exploration_curves](../outputs/20260929_025744_50x30_4agents_C1_seed7/agents_last/agent_exploration_curves.png)

![4a C1 s7 agent_reward_curves](../outputs/20260929_025744_50x30_4agents_C1_seed7/agents_last/agent_reward_curves.png)

![4a C1 s7 visit_density_idle](../outputs/20260929_025744_50x30_4agents_C1_seed7/agents_last/visit_density_idle.png)

![4a C1 s7 pair_distance](../outputs/20260929_025744_50x30_4agents_C1_seed7/agents_last/pair_distance.png)

![4a C1 s7 pair_overlap_heatmap](../outputs/20260929_025744_50x30_4agents_C1_seed7/agents_last/pair_overlap_heatmap.png)

##### `4a C1 s13`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.11 | 50.31 | 9.83 | 13.90 | - |
| `last` | 732,386 | 53.32 | 50.48 | 10.05 | 13.92 | 7.9% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C1 s13 초기화 / 종료](../outputs/20260929_030850_50x30_4agents_C1_seed13/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C1 s13 progress_a](../outputs/20260929_030850_50x30_4agents_C1_seed13/benchmark/pair_progress_a.png)

![4a C1 s13 progress_b](../outputs/20260929_030850_50x30_4agents_C1_seed13/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C1 s13 ppo_a](../outputs/20260929_030850_50x30_4agents_C1_seed13/benchmark/pair_ppo_a.png)

![4a C1 s13 ppo_b](../outputs/20260929_030850_50x30_4agents_C1_seed13/benchmark/pair_ppo_b.png)

![4a C1 s13 ppo_c](../outputs/20260929_030850_50x30_4agents_C1_seed13/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C1 s13 에피소드 커브](../outputs/20260929_030850_50x30_4agents_C1_seed13/benchmark/pair_episode_last_s7.png)

![4a C1 s13 exploration_area_bar](../outputs/20260929_030850_50x30_4agents_C1_seed13/agents_last/exploration_area_bar.png)

![4a C1 s13 contribution_distribution](../outputs/20260929_030850_50x30_4agents_C1_seed13/agents_last/contribution_distribution.png)

![4a C1 s13 agent_exploration_curves](../outputs/20260929_030850_50x30_4agents_C1_seed13/agents_last/agent_exploration_curves.png)

![4a C1 s13 agent_reward_curves](../outputs/20260929_030850_50x30_4agents_C1_seed13/agents_last/agent_reward_curves.png)

![4a C1 s13 visit_density_idle](../outputs/20260929_030850_50x30_4agents_C1_seed13/agents_last/visit_density_idle.png)

![4a C1 s13 pair_distance](../outputs/20260929_030850_50x30_4agents_C1_seed13/agents_last/pair_distance.png)

![4a C1 s13 pair_overlap_heatmap](../outputs/20260929_030850_50x30_4agents_C1_seed13/agents_last/pair_overlap_heatmap.png)

##### `4a C1 s29`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.24 | 50.42 | 9.96 | 13.91 | - |
| `last` | 732,386 | 53.35 | 50.50 | 10.04 | 13.94 | 5.3% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C1 s29 초기화 / 종료](../outputs/20260929_031957_50x30_4agents_C1_seed29/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C1 s29 progress_a](../outputs/20260929_031957_50x30_4agents_C1_seed29/benchmark/pair_progress_a.png)

![4a C1 s29 progress_b](../outputs/20260929_031957_50x30_4agents_C1_seed29/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C1 s29 ppo_a](../outputs/20260929_031957_50x30_4agents_C1_seed29/benchmark/pair_ppo_a.png)

![4a C1 s29 ppo_b](../outputs/20260929_031957_50x30_4agents_C1_seed29/benchmark/pair_ppo_b.png)

![4a C1 s29 ppo_c](../outputs/20260929_031957_50x30_4agents_C1_seed29/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C1 s29 에피소드 커브](../outputs/20260929_031957_50x30_4agents_C1_seed29/benchmark/pair_episode_last_s7.png)

![4a C1 s29 exploration_area_bar](../outputs/20260929_031957_50x30_4agents_C1_seed29/agents_last/exploration_area_bar.png)

![4a C1 s29 contribution_distribution](../outputs/20260929_031957_50x30_4agents_C1_seed29/agents_last/contribution_distribution.png)

![4a C1 s29 agent_exploration_curves](../outputs/20260929_031957_50x30_4agents_C1_seed29/agents_last/agent_exploration_curves.png)

![4a C1 s29 agent_reward_curves](../outputs/20260929_031957_50x30_4agents_C1_seed29/agents_last/agent_reward_curves.png)

![4a C1 s29 visit_density_idle](../outputs/20260929_031957_50x30_4agents_C1_seed29/agents_last/visit_density_idle.png)

![4a C1 s29 pair_distance](../outputs/20260929_031957_50x30_4agents_C1_seed29/agents_last/pair_distance.png)

![4a C1 s29 pair_overlap_heatmap](../outputs/20260929_031957_50x30_4agents_C1_seed29/agents_last/pair_overlap_heatmap.png)

## Cell 24 id=ab8b3dd6 type=markdown execution=None

#### `C2` — 1/√N 스케일링, 성공 보너스만

- `{"team_scaling_mode": "inv_sqrt_n"}`

| 시드 | 보호 사본 | 커버리지(마지막 5) | 스텝 | 충돌 | 0.95 첫 도달 | 말미 엔트로피 | 재생 스텝(`last`) | 발견 불균등 Gini | 경로 중복(%) | 모델 키 |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | `C2_seed7_9e38ff8` | 0.960 | 29.9 | 17.0 | 25 | 3.015 | 22 | 0.164 | 73.5% | `20260929_033108_50x30_4agents_C2_seed7` |
| 13 | `C2_seed13_9e38ff8` | 0.956 | 23.7 | 23.3 | 25 | 2.079 | 25 | 0.349 | 63.9% | `20260929_034219_50x30_4agents_C2_seed13` |
| 29 | `C2_seed29_9e38ff8` | 0.959 | 23.4 | 5.2 | 25 | 3.263 | 23 | 0.249 | 51.0% | `20260929_035325_50x30_4agents_C2_seed29` |

##### `4a C2 s7`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_sqrt_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.21 | 50.39 | 9.92 | 13.90 | - |
| `last` | 732,386 | 53.33 | 50.49 | 10.05 | 13.92 | 5.7% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C2 s7 초기화 / 종료](../outputs/20260929_033108_50x30_4agents_C2_seed7/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C2 s7 progress_a](../outputs/20260929_033108_50x30_4agents_C2_seed7/benchmark/pair_progress_a.png)

![4a C2 s7 progress_b](../outputs/20260929_033108_50x30_4agents_C2_seed7/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C2 s7 ppo_a](../outputs/20260929_033108_50x30_4agents_C2_seed7/benchmark/pair_ppo_a.png)

![4a C2 s7 ppo_b](../outputs/20260929_033108_50x30_4agents_C2_seed7/benchmark/pair_ppo_b.png)

![4a C2 s7 ppo_c](../outputs/20260929_033108_50x30_4agents_C2_seed7/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C2 s7 에피소드 커브](../outputs/20260929_033108_50x30_4agents_C2_seed7/benchmark/pair_episode_last_s7.png)

![4a C2 s7 exploration_area_bar](../outputs/20260929_033108_50x30_4agents_C2_seed7/agents_last/exploration_area_bar.png)

![4a C2 s7 contribution_distribution](../outputs/20260929_033108_50x30_4agents_C2_seed7/agents_last/contribution_distribution.png)

![4a C2 s7 agent_exploration_curves](../outputs/20260929_033108_50x30_4agents_C2_seed7/agents_last/agent_exploration_curves.png)

![4a C2 s7 agent_reward_curves](../outputs/20260929_033108_50x30_4agents_C2_seed7/agents_last/agent_reward_curves.png)

![4a C2 s7 visit_density_idle](../outputs/20260929_033108_50x30_4agents_C2_seed7/agents_last/visit_density_idle.png)

![4a C2 s7 pair_distance](../outputs/20260929_033108_50x30_4agents_C2_seed7/agents_last/pair_distance.png)

![4a C2 s7 pair_overlap_heatmap](../outputs/20260929_033108_50x30_4agents_C2_seed7/agents_last/pair_overlap_heatmap.png)

##### `4a C2 s13`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_sqrt_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.14 | 50.34 | 9.86 | 13.89 | - |
| `last` | 732,386 | 53.32 | 50.48 | 10.04 | 13.92 | 7.3% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C2 s13 초기화 / 종료](../outputs/20260929_034219_50x30_4agents_C2_seed13/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C2 s13 progress_a](../outputs/20260929_034219_50x30_4agents_C2_seed13/benchmark/pair_progress_a.png)

![4a C2 s13 progress_b](../outputs/20260929_034219_50x30_4agents_C2_seed13/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C2 s13 ppo_a](../outputs/20260929_034219_50x30_4agents_C2_seed13/benchmark/pair_ppo_a.png)

![4a C2 s13 ppo_b](../outputs/20260929_034219_50x30_4agents_C2_seed13/benchmark/pair_ppo_b.png)

![4a C2 s13 ppo_c](../outputs/20260929_034219_50x30_4agents_C2_seed13/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C2 s13 에피소드 커브](../outputs/20260929_034219_50x30_4agents_C2_seed13/benchmark/pair_episode_last_s7.png)

![4a C2 s13 exploration_area_bar](../outputs/20260929_034219_50x30_4agents_C2_seed13/agents_last/exploration_area_bar.png)

![4a C2 s13 contribution_distribution](../outputs/20260929_034219_50x30_4agents_C2_seed13/agents_last/contribution_distribution.png)

![4a C2 s13 agent_exploration_curves](../outputs/20260929_034219_50x30_4agents_C2_seed13/agents_last/agent_exploration_curves.png)

![4a C2 s13 agent_reward_curves](../outputs/20260929_034219_50x30_4agents_C2_seed13/agents_last/agent_reward_curves.png)

![4a C2 s13 visit_density_idle](../outputs/20260929_034219_50x30_4agents_C2_seed13/agents_last/visit_density_idle.png)

![4a C2 s13 pair_distance](../outputs/20260929_034219_50x30_4agents_C2_seed13/agents_last/pair_distance.png)

![4a C2 s13 pair_overlap_heatmap](../outputs/20260929_034219_50x30_4agents_C2_seed13/agents_last/pair_overlap_heatmap.png)

##### `4a C2 s29`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_sqrt_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.36 | 50.52 | 10.06 | 13.95 | - |
| `last` | 732,386 | 53.36 | 50.52 | 10.06 | 13.95 | 0.0% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C2 s29 초기화 / 종료](../outputs/20260929_035325_50x30_4agents_C2_seed29/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C2 s29 progress_a](../outputs/20260929_035325_50x30_4agents_C2_seed29/benchmark/pair_progress_a.png)

![4a C2 s29 progress_b](../outputs/20260929_035325_50x30_4agents_C2_seed29/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C2 s29 ppo_a](../outputs/20260929_035325_50x30_4agents_C2_seed29/benchmark/pair_ppo_a.png)

![4a C2 s29 ppo_b](../outputs/20260929_035325_50x30_4agents_C2_seed29/benchmark/pair_ppo_b.png)

![4a C2 s29 ppo_c](../outputs/20260929_035325_50x30_4agents_C2_seed29/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C2 s29 에피소드 커브](../outputs/20260929_035325_50x30_4agents_C2_seed29/benchmark/pair_episode_last_s7.png)

![4a C2 s29 exploration_area_bar](../outputs/20260929_035325_50x30_4agents_C2_seed29/agents_last/exploration_area_bar.png)

![4a C2 s29 contribution_distribution](../outputs/20260929_035325_50x30_4agents_C2_seed29/agents_last/contribution_distribution.png)

![4a C2 s29 agent_exploration_curves](../outputs/20260929_035325_50x30_4agents_C2_seed29/agents_last/agent_exploration_curves.png)

![4a C2 s29 agent_reward_curves](../outputs/20260929_035325_50x30_4agents_C2_seed29/agents_last/agent_reward_curves.png)

![4a C2 s29 visit_density_idle](../outputs/20260929_035325_50x30_4agents_C2_seed29/agents_last/visit_density_idle.png)

![4a C2 s29 pair_distance](../outputs/20260929_035325_50x30_4agents_C2_seed29/agents_last/pair_distance.png)

![4a C2 s29 pair_overlap_heatmap](../outputs/20260929_035325_50x30_4agents_C2_seed29/agents_last/pair_overlap_heatmap.png)

## Cell 25 id=7981bb2e type=markdown execution=None

#### `C3` — 1/N 스케일링, 4개 항

- `{"team_scaling_mode": "inv_n", "team_scaling_terms": ["success_bonus", "frontier_utility_coef", "progress_coef", "social_margin_bonus"]}`
- Stage 1a에서 승격돼 64대(`64a C3 s7`)로 이어졌다(SPEC 4.1절 승격 판단, 9절 결정 기록, 2026-09-29).

| 시드 | 보호 사본 | 커버리지(마지막 5) | 스텝 | 충돌 | 0.95 첫 도달 | 말미 엔트로피 | 재생 스텝(`last`) | 발견 불균등 Gini | 경로 중복(%) | 모델 키 |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | `C3_seed7_9e38ff8` | 0.959 | 23.2 | 11.0 | 50 | 2.571 | 18 | 0.102 | 59.8% | `20260929_040432_50x30_4agents_C3_seed7` |
| 13 | `C3_seed13_9e38ff8` | 0.958 | 22.9 | 27.1 | 50 | 2.875 | 24 | 0.246 | 73.5% | `20260929_041537_50x30_4agents_C3_seed13` |
| 29 | `C3_seed29_9e38ff8` | 0.960 | 24.6 | 34.7 | 25 | 3.254 | 24 | 0.170 | 70.4% | `20260929_042646_50x30_4agents_C3_seed29` |

##### `4a C3 s7`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus, frontier_utility_coef, progress_coef, social_margin_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.30 | 50.47 | 10.02 | 13.92 | - |
| `last` | 732,386 | 53.32 | 50.48 | 10.05 | 13.92 | 2.1% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C3 s7 초기화 / 종료](../outputs/20260929_040432_50x30_4agents_C3_seed7/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C3 s7 progress_a](../outputs/20260929_040432_50x30_4agents_C3_seed7/benchmark/pair_progress_a.png)

![4a C3 s7 progress_b](../outputs/20260929_040432_50x30_4agents_C3_seed7/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C3 s7 ppo_a](../outputs/20260929_040432_50x30_4agents_C3_seed7/benchmark/pair_ppo_a.png)

![4a C3 s7 ppo_b](../outputs/20260929_040432_50x30_4agents_C3_seed7/benchmark/pair_ppo_b.png)

![4a C3 s7 ppo_c](../outputs/20260929_040432_50x30_4agents_C3_seed7/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C3 s7 에피소드 커브](../outputs/20260929_040432_50x30_4agents_C3_seed7/benchmark/pair_episode_last_s7.png)

![4a C3 s7 exploration_area_bar](../outputs/20260929_040432_50x30_4agents_C3_seed7/agents_last/exploration_area_bar.png)

![4a C3 s7 contribution_distribution](../outputs/20260929_040432_50x30_4agents_C3_seed7/agents_last/contribution_distribution.png)

![4a C3 s7 agent_exploration_curves](../outputs/20260929_040432_50x30_4agents_C3_seed7/agents_last/agent_exploration_curves.png)

![4a C3 s7 agent_reward_curves](../outputs/20260929_040432_50x30_4agents_C3_seed7/agents_last/agent_reward_curves.png)

![4a C3 s7 visit_density_idle](../outputs/20260929_040432_50x30_4agents_C3_seed7/agents_last/visit_density_idle.png)

![4a C3 s7 pair_distance](../outputs/20260929_040432_50x30_4agents_C3_seed7/agents_last/pair_distance.png)

![4a C3 s7 pair_overlap_heatmap](../outputs/20260929_040432_50x30_4agents_C3_seed7/agents_last/pair_overlap_heatmap.png)

##### `4a C3 s13`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus, frontier_utility_coef, progress_coef, social_margin_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.30 | 50.47 | 10.02 | 13.91 | - |
| `last` | 732,386 | 53.33 | 50.49 | 10.06 | 13.92 | 1.9% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C3 s13 초기화 / 종료](../outputs/20260929_041537_50x30_4agents_C3_seed13/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C3 s13 progress_a](../outputs/20260929_041537_50x30_4agents_C3_seed13/benchmark/pair_progress_a.png)

![4a C3 s13 progress_b](../outputs/20260929_041537_50x30_4agents_C3_seed13/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C3 s13 ppo_a](../outputs/20260929_041537_50x30_4agents_C3_seed13/benchmark/pair_ppo_a.png)

![4a C3 s13 ppo_b](../outputs/20260929_041537_50x30_4agents_C3_seed13/benchmark/pair_ppo_b.png)

![4a C3 s13 ppo_c](../outputs/20260929_041537_50x30_4agents_C3_seed13/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C3 s13 에피소드 커브](../outputs/20260929_041537_50x30_4agents_C3_seed13/benchmark/pair_episode_last_s7.png)

![4a C3 s13 exploration_area_bar](../outputs/20260929_041537_50x30_4agents_C3_seed13/agents_last/exploration_area_bar.png)

![4a C3 s13 contribution_distribution](../outputs/20260929_041537_50x30_4agents_C3_seed13/agents_last/contribution_distribution.png)

![4a C3 s13 agent_exploration_curves](../outputs/20260929_041537_50x30_4agents_C3_seed13/agents_last/agent_exploration_curves.png)

![4a C3 s13 agent_reward_curves](../outputs/20260929_041537_50x30_4agents_C3_seed13/agents_last/agent_reward_curves.png)

![4a C3 s13 visit_density_idle](../outputs/20260929_041537_50x30_4agents_C3_seed13/agents_last/visit_density_idle.png)

![4a C3 s13 pair_distance](../outputs/20260929_041537_50x30_4agents_C3_seed13/agents_last/pair_distance.png)

![4a C3 s13 pair_overlap_heatmap](../outputs/20260929_041537_50x30_4agents_C3_seed13/agents_last/pair_overlap_heatmap.png)

##### `4a C3 s29`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus, frontier_utility_coef, progress_coef, social_margin_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.17 | 50.37 | 9.85 | 13.90 | - |
| `last` | 732,386 | 53.35 | 50.51 | 10.02 | 13.93 | 7.2% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C3 s29 초기화 / 종료](../outputs/20260929_042646_50x30_4agents_C3_seed29/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C3 s29 progress_a](../outputs/20260929_042646_50x30_4agents_C3_seed29/benchmark/pair_progress_a.png)

![4a C3 s29 progress_b](../outputs/20260929_042646_50x30_4agents_C3_seed29/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C3 s29 ppo_a](../outputs/20260929_042646_50x30_4agents_C3_seed29/benchmark/pair_ppo_a.png)

![4a C3 s29 ppo_b](../outputs/20260929_042646_50x30_4agents_C3_seed29/benchmark/pair_ppo_b.png)

![4a C3 s29 ppo_c](../outputs/20260929_042646_50x30_4agents_C3_seed29/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C3 s29 에피소드 커브](../outputs/20260929_042646_50x30_4agents_C3_seed29/benchmark/pair_episode_last_s7.png)

![4a C3 s29 exploration_area_bar](../outputs/20260929_042646_50x30_4agents_C3_seed29/agents_last/exploration_area_bar.png)

![4a C3 s29 contribution_distribution](../outputs/20260929_042646_50x30_4agents_C3_seed29/agents_last/contribution_distribution.png)

![4a C3 s29 agent_exploration_curves](../outputs/20260929_042646_50x30_4agents_C3_seed29/agents_last/agent_exploration_curves.png)

![4a C3 s29 agent_reward_curves](../outputs/20260929_042646_50x30_4agents_C3_seed29/agents_last/agent_reward_curves.png)

![4a C3 s29 visit_density_idle](../outputs/20260929_042646_50x30_4agents_C3_seed29/agents_last/visit_density_idle.png)

![4a C3 s29 pair_distance](../outputs/20260929_042646_50x30_4agents_C3_seed29/agents_last/pair_distance.png)

![4a C3 s29 pair_overlap_heatmap](../outputs/20260929_042646_50x30_4agents_C3_seed29/agents_last/pair_overlap_heatmap.png)

## Cell 26 id=648299be type=markdown execution=None

#### `C4` — 1/√N 스케일링, 4개 항

- `{"team_scaling_mode": "inv_sqrt_n", "team_scaling_terms": [4개 항]}`

| 시드 | 보호 사본 | 커버리지(마지막 5) | 스텝 | 충돌 | 0.95 첫 도달 | 말미 엔트로피 | 재생 스텝(`last`) | 발견 불균등 Gini | 경로 중복(%) | 모델 키 |
|---|---|---|---|---|---|---|---|---|---|---|
| 7 | `C4_seed7_9e38ff8` | 0.956 | 24.4 | 3.8 | 25 | 2.971 | 25 | 0.137 | 53.3% | `20260929_043758_50x30_4agents_C4_seed7` |
| 13 | `C4_seed13_9e38ff8` | 0.958 | 23.9 | 27.1 | 50 | 2.310 | 20 | 0.175 | 47.4% | `20260929_044906_50x30_4agents_C4_seed13` |
| 29 | `C4_seed29_9e38ff8` | 0.958 | 23.0 | 13.7 | 25 | 2.953 | 36 | 0.183 | 65.6% | `20260929_050013_50x30_4agents_C4_seed29` |

##### `4a C4 s7`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_sqrt_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus, frontier_utility_coef, progress_coef, social_margin_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.08 | 50.29 | 9.80 | 13.89 | - |
| `last` | 732,386 | 53.31 | 50.47 | 10.02 | 13.92 | 8.5% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C4 s7 초기화 / 종료](../outputs/20260929_043758_50x30_4agents_C4_seed7/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C4 s7 progress_a](../outputs/20260929_043758_50x30_4agents_C4_seed7/benchmark/pair_progress_a.png)

![4a C4 s7 progress_b](../outputs/20260929_043758_50x30_4agents_C4_seed7/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C4 s7 ppo_a](../outputs/20260929_043758_50x30_4agents_C4_seed7/benchmark/pair_ppo_a.png)

![4a C4 s7 ppo_b](../outputs/20260929_043758_50x30_4agents_C4_seed7/benchmark/pair_ppo_b.png)

![4a C4 s7 ppo_c](../outputs/20260929_043758_50x30_4agents_C4_seed7/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C4 s7 에피소드 커브](../outputs/20260929_043758_50x30_4agents_C4_seed7/benchmark/pair_episode_last_s7.png)

![4a C4 s7 exploration_area_bar](../outputs/20260929_043758_50x30_4agents_C4_seed7/agents_last/exploration_area_bar.png)

![4a C4 s7 contribution_distribution](../outputs/20260929_043758_50x30_4agents_C4_seed7/agents_last/contribution_distribution.png)

![4a C4 s7 agent_exploration_curves](../outputs/20260929_043758_50x30_4agents_C4_seed7/agents_last/agent_exploration_curves.png)

![4a C4 s7 agent_reward_curves](../outputs/20260929_043758_50x30_4agents_C4_seed7/agents_last/agent_reward_curves.png)

![4a C4 s7 visit_density_idle](../outputs/20260929_043758_50x30_4agents_C4_seed7/agents_last/visit_density_idle.png)

![4a C4 s7 pair_distance](../outputs/20260929_043758_50x30_4agents_C4_seed7/agents_last/pair_distance.png)

![4a C4 s7 pair_overlap_heatmap](../outputs/20260929_043758_50x30_4agents_C4_seed7/agents_last/pair_overlap_heatmap.png)

##### `4a C4 s13`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_sqrt_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus, frontier_utility_coef, progress_coef, social_margin_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.31 | 50.47 | 10.04 | 13.92 | - |
| `last` | 732,386 | 53.34 | 50.50 | 10.06 | 13.93 | 2.2% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C4 s13 초기화 / 종료](../outputs/20260929_044906_50x30_4agents_C4_seed13/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C4 s13 progress_a](../outputs/20260929_044906_50x30_4agents_C4_seed13/benchmark/pair_progress_a.png)

![4a C4 s13 progress_b](../outputs/20260929_044906_50x30_4agents_C4_seed13/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C4 s13 ppo_a](../outputs/20260929_044906_50x30_4agents_C4_seed13/benchmark/pair_ppo_a.png)

![4a C4 s13 ppo_b](../outputs/20260929_044906_50x30_4agents_C4_seed13/benchmark/pair_ppo_b.png)

![4a C4 s13 ppo_c](../outputs/20260929_044906_50x30_4agents_C4_seed13/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C4 s13 에피소드 커브](../outputs/20260929_044906_50x30_4agents_C4_seed13/benchmark/pair_episode_last_s7.png)

![4a C4 s13 exploration_area_bar](../outputs/20260929_044906_50x30_4agents_C4_seed13/agents_last/exploration_area_bar.png)

![4a C4 s13 contribution_distribution](../outputs/20260929_044906_50x30_4agents_C4_seed13/agents_last/contribution_distribution.png)

![4a C4 s13 agent_exploration_curves](../outputs/20260929_044906_50x30_4agents_C4_seed13/agents_last/agent_exploration_curves.png)

![4a C4 s13 agent_reward_curves](../outputs/20260929_044906_50x30_4agents_C4_seed13/agents_last/agent_reward_curves.png)

![4a C4 s13 visit_density_idle](../outputs/20260929_044906_50x30_4agents_C4_seed13/agents_last/visit_density_idle.png)

![4a C4 s13 pair_distance](../outputs/20260929_044906_50x30_4agents_C4_seed13/agents_last/pair_distance.png)

![4a C4 s13 pair_overlap_heatmap](../outputs/20260929_044906_50x30_4agents_C4_seed13/agents_last/pair_overlap_heatmap.png)

##### `4a C4 s29`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 400 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_sqrt_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus, frontier_utility_coef, progress_coef, social_margin_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|
| `best` | 732,386 | 53.31 | 50.49 | 9.97 | 13.93 | - |
| `last` | 732,386 | 53.38 | 50.54 | 10.05 | 13.94 | 3.5% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a C4 s29 초기화 / 종료](../outputs/20260929_050013_50x30_4agents_C4_seed29/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C4 s29 progress_a](../outputs/20260929_050013_50x30_4agents_C4_seed29/benchmark/pair_progress_a.png)

![4a C4 s29 progress_b](../outputs/20260929_050013_50x30_4agents_C4_seed29/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C4 s29 ppo_a](../outputs/20260929_050013_50x30_4agents_C4_seed29/benchmark/pair_ppo_a.png)

![4a C4 s29 ppo_b](../outputs/20260929_050013_50x30_4agents_C4_seed29/benchmark/pair_ppo_b.png)

![4a C4 s29 ppo_c](../outputs/20260929_050013_50x30_4agents_C4_seed29/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a C4 s29 에피소드 커브](../outputs/20260929_050013_50x30_4agents_C4_seed29/benchmark/pair_episode_last_s7.png)

![4a C4 s29 exploration_area_bar](../outputs/20260929_050013_50x30_4agents_C4_seed29/agents_last/exploration_area_bar.png)

![4a C4 s29 contribution_distribution](../outputs/20260929_050013_50x30_4agents_C4_seed29/agents_last/contribution_distribution.png)

![4a C4 s29 agent_exploration_curves](../outputs/20260929_050013_50x30_4agents_C4_seed29/agents_last/agent_exploration_curves.png)

![4a C4 s29 agent_reward_curves](../outputs/20260929_050013_50x30_4agents_C4_seed29/agents_last/agent_reward_curves.png)

![4a C4 s29 visit_density_idle](../outputs/20260929_050013_50x30_4agents_C4_seed29/agents_last/visit_density_idle.png)

![4a C4 s29 pair_distance](../outputs/20260929_050013_50x30_4agents_C4_seed29/agents_last/pair_distance.png)

![4a C4 s29 pair_overlap_heatmap](../outputs/20260929_050013_50x30_4agents_C4_seed29/agents_last/pair_overlap_heatmap.png)

## Cell 27 id=0cc2ede8 type=markdown execution=None

#### 체크포인트가 없는 run (학습 과정 기록 및 PPO 진단 보존)

- 학습 기록(`runs/<run>/metrics.csv`)만 남고 체크포인트가 없어 에피소드 재생은 할 수 없지만, 학습 과정 평가 곡선과 PPO 내부 진단 패널은 그대로 재활용해 확인할 수 있다.

| 짧은 이름 | 목표 update | 상태 | 학습 조건 | 커버리지(마지막 5) | 스텝 | 충돌 | 말미 엔트로피 | 모델 키 |
|---|---|---|---|---|---|---|---|---|
| `4a base s7` | 2000 | `done` | reward=legacy, fault=none, comm=ideal | 0.962 | 10.9 | 0.0 | 0.431 | `20260922_115326_50x30_4agents` |
| `4a C3 s7` | 1200 | `stopped` (90 update까지) | reward=v2 + C3(inv_n 4개 항), fault=none, comm=ideal | 0.927 | 76.9 | 21.8 | 1.186 | `20260929_141603_50x30_4agents_C3_seed7_pilot1200` |

##### `4a base s7` — `20260922_115326_50x30_4agents`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`legacy` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | 0 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | 0 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 아니오 |

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a base s7 progress_a](../outputs/20260922_115326_50x30_4agents/benchmark/pair_progress_a.png)

![4a base s7 progress_b](../outputs/20260922_115326_50x30_4agents/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a base s7 ppo_a](../outputs/20260922_115326_50x30_4agents/benchmark/pair_ppo_a.png)

![4a base s7 ppo_b](../outputs/20260922_115326_50x30_4agents/benchmark/pair_ppo_b.png)

![4a base s7 ppo_c](../outputs/20260922_115326_50x30_4agents/benchmark/pair_ppo_c.png)

##### `4a C3 s7 pilot1200 (90 update 중단 파일럿)` — `20260929_141603_50x30_4agents_C3_seed7_pilot1200`

- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 1200 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus, frontier_utility_coef, progress_coef, social_margin_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a C3 s7 progress_a](../outputs/20260929_141603_50x30_4agents_C3_seed7_pilot1200/benchmark/pair_progress_a.png)

![4a C3 s7 progress_b](../outputs/20260929_141603_50x30_4agents_C3_seed7_pilot1200/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a C3 s7 ppo_a](../outputs/20260929_141603_50x30_4agents_C3_seed7_pilot1200/benchmark/pair_ppo_a.png)

![4a C3 s7 ppo_b](../outputs/20260929_141603_50x30_4agents_C3_seed7_pilot1200/benchmark/pair_ppo_b.png)

![4a C3 s7 ppo_c](../outputs/20260929_141603_50x30_4agents_C3_seed7_pilot1200/benchmark/pair_ppo_c.png)

## Cell 28 id=86d10531 type=markdown execution=None

### 3.2 그룹 `4agents_5x5_local` — large_4(4대, 5x5 지도)

## Cell 29 id=3f3de973 type=markdown execution=None

#### 4a base s7 — `20260929_144534_246x146_4agents`

- 모델 키: `20260929_144534_246x146_4agents`
- run 폴더: `masked_ippo_frontier_20260929_144534` (run 이름 `masked_ippo_frontier`)
- 학습 시작: 2026-09-29 14:45, 커밋 2a0a765
- 규모: 4대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `none`
  - 통신: `ideal`
- 학습량: 시드 7, 2000 update, 약 1.1시간
- 보관: `model/20260929_144534_246x146_4agents/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.413, 120.0스텝, 충돌 31.5
  - 최고 커버리지: 0.463 (update 800)
  - 0.95 첫 도달: 없음
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 2.569, 가치 손실 1268.88, 정책 손실 -0.0003, KL 0.0001
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 187스텝, 최종 커버리지 0.254, 충돌 0회(종료 `coverage_plateau`), 발견 불균등 Gini 0.126(최소/평균 0.72), 경로 중복 2.3%, 유휴 0.0%, 왕복 63.8%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 55.40 | 50.81 | 10.01 | 14.04 | 13.82 | - |
| `last` | 746,210 | 55.65 | 51.01 | 10.03 | 14.16 | 13.90 | 7.6% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a base s7 초기화 / 종료](../outputs/20260929_144534_246x146_4agents/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a base s7 progress_a](../outputs/20260929_144534_246x146_4agents/benchmark/pair_progress_a.png)

![4a base s7 progress_b](../outputs/20260929_144534_246x146_4agents/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a base s7 ppo_a](../outputs/20260929_144534_246x146_4agents/benchmark/pair_ppo_a.png)

![4a base s7 ppo_b](../outputs/20260929_144534_246x146_4agents/benchmark/pair_ppo_b.png)

![4a base s7 ppo_c](../outputs/20260929_144534_246x146_4agents/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a base s7 에피소드 커브](../outputs/20260929_144534_246x146_4agents/benchmark/pair_episode_last_s7.png)

![4a base s7 exploration_area_bar](../outputs/20260929_144534_246x146_4agents/agents_last/exploration_area_bar.png)

![4a base s7 contribution_distribution](../outputs/20260929_144534_246x146_4agents/agents_last/contribution_distribution.png)

![4a base s7 agent_exploration_curves](../outputs/20260929_144534_246x146_4agents/agents_last/agent_exploration_curves.png)

![4a base s7 agent_reward_curves](../outputs/20260929_144534_246x146_4agents/agents_last/agent_reward_curves.png)

![4a base s7 visit_density_idle](../outputs/20260929_144534_246x146_4agents/agents_last/visit_density_idle.png)

![4a base s7 pair_distance](../outputs/20260929_144534_246x146_4agents/agents_last/pair_distance.png)

![4a base s7 pair_overlap_heatmap](../outputs/20260929_144534_246x146_4agents/agents_last/pair_overlap_heatmap.png)

- 메모:
  - (2026-10-01) large_4 원본(보고서 004).
  - (2026-10-01) 4대로는 120스텝 안에 0.95에 닿지 못한다(학습 중 평가 커버리지 약 0.41).

## Cell 30 id=6269190e type=markdown execution=None

#### 4a base s7 — `20260929_162719_246x146_4agents`

- 모델 키: `20260929_162719_246x146_4agents`
- run 폴더: `masked_ippo_frontier_20260929_162719` (run 이름 `masked_ippo_frontier`)
- 학습 시작: 2026-09-29 16:27, 커밋 bd3d43d
- 규모: 4대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `none`
  - 통신: `ideal`
- 학습량: 시드 7, 2000 update, 약 1.0시간
- 보관: `model/20260929_162719_246x146_4agents/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.413, 120.0스텝, 충돌 31.5
  - 최고 커버리지: 0.463 (update 800)
  - 0.95 첫 도달: 없음
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 2.569, 가치 손실 1268.88, 정책 손실 -0.0003, KL 0.0001
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 187스텝, 최종 커버리지 0.254, 충돌 0회(종료 `coverage_plateau`), 발견 불균등 Gini 0.126(최소/평균 0.72), 경로 중복 2.3%, 유휴 0.0%, 왕복 63.8%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 55.40 | 50.81 | 10.01 | 14.04 | 13.82 | - |
| `last` | 746,210 | 55.65 | 51.01 | 10.03 | 14.16 | 13.90 | 7.6% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![4a base s7 초기화 / 종료](../outputs/20260929_162719_246x146_4agents/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![4a base s7 progress_a](../outputs/20260929_162719_246x146_4agents/benchmark/pair_progress_a.png)

![4a base s7 progress_b](../outputs/20260929_162719_246x146_4agents/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![4a base s7 ppo_a](../outputs/20260929_162719_246x146_4agents/benchmark/pair_ppo_a.png)

![4a base s7 ppo_b](../outputs/20260929_162719_246x146_4agents/benchmark/pair_ppo_b.png)

![4a base s7 ppo_c](../outputs/20260929_162719_246x146_4agents/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![4a base s7 에피소드 커브](../outputs/20260929_162719_246x146_4agents/benchmark/pair_episode_last_s7.png)

![4a base s7 exploration_area_bar](../outputs/20260929_162719_246x146_4agents/agents_last/exploration_area_bar.png)

![4a base s7 contribution_distribution](../outputs/20260929_162719_246x146_4agents/agents_last/contribution_distribution.png)

![4a base s7 agent_exploration_curves](../outputs/20260929_162719_246x146_4agents/agents_last/agent_exploration_curves.png)

![4a base s7 agent_reward_curves](../outputs/20260929_162719_246x146_4agents/agents_last/agent_reward_curves.png)

![4a base s7 visit_density_idle](../outputs/20260929_162719_246x146_4agents/agents_last/visit_density_idle.png)

![4a base s7 pair_distance](../outputs/20260929_162719_246x146_4agents/agents_last/pair_distance.png)

![4a base s7 pair_overlap_heatmap](../outputs/20260929_162719_246x146_4agents/agents_last/pair_overlap_heatmap.png)

- 메모:
  - (2026-10-01) 같은 설정의 재실행 — 원본과 비트 단위로 같은 결과(2026-09-30 확인).
  - (2026-10-01) 보고서 007에서 목표 왕복(goal dithering) 분석에 썼다.

## Cell 31 id=9f71cd76 type=markdown execution=None

### 3.3 그룹 `16agents_5x5_local` — 16대, 5x5 지도(고장 조합 실험)

## Cell 32 id=de215cb5 type=markdown execution=None

#### 16a C0 s7 — `20260930_180203_246x146_16agents_large16_C0_seed7_2000upd`

- 모델 키: `20260930_180203_246x146_16agents_large16_C0_seed7_2000upd`
- run 폴더: `large16_C0_seed7_2000upd_20260930_180203` (run 이름 `large16_C0_seed7_2000upd`)
- 학습 시작: 2026-09-30 18:02, 커밋 66e8acc
- 규모: 16대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `none`
  - 통신: `ideal`
- 학습량: 시드 7, 2000 update, 약 2.2시간
- 보관: `model/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.951, 103.2스텝, 충돌 362.3
  - 최고 커버리지: 0.952 (update 1675)
  - 0.95 첫 도달: update 1150
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 2.755, 가치 손실 201.19, 정책 손실 -0.0012, KL 0.0007
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 97스텝, 최종 커버리지 0.950, 충돌 270회(종료 `target_coverage`), 발견 불균등 Gini 0.155(최소/평균 0.48), 경로 중복 33.6%, 유휴 3.4%, 왕복 3.2%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 58.38 | 53.65 | 10.34 | 14.37 | 14.72 | - |
| `last` | 746,210 | 58.44 | 53.70 | 10.35 | 14.39 | 14.77 | 3.0% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![16a C0 s7 초기화 / 종료](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![16a C0 s7 progress_a](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/benchmark/pair_progress_a.png)

![16a C0 s7 progress_b](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![16a C0 s7 ppo_a](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/benchmark/pair_ppo_a.png)

![16a C0 s7 ppo_b](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/benchmark/pair_ppo_b.png)

![16a C0 s7 ppo_c](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![16a C0 s7 에피소드 커브](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/benchmark/pair_episode_last_s7.png)

![16a C0 s7 exploration_area_bar](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/agents_last/exploration_area_bar.png)

![16a C0 s7 contribution_distribution](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/agents_last/contribution_distribution.png)

![16a C0 s7 agent_exploration_curves](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/agents_last/agent_exploration_curves.png)

![16a C0 s7 agent_reward_curves](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/agents_last/agent_reward_curves.png)

![16a C0 s7 visit_density_idle](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/agents_last/visit_density_idle.png)

![16a C0 s7 pair_distance](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/agents_last/pair_distance.png)

![16a C0 s7 pair_overlap_heatmap](../outputs/20260930_180203_246x146_16agents_large16_C0_seed7_2000upd/agents_last/pair_overlap_heatmap.png)

- 메모:
  - (2026-10-01) 예비 교차평가(2026-10-01, `large16_faults` 스위트): 16대 모델 중 모든 조건에서 가장 좋았다.
  - (2026-10-01) 이 모델은 `best`가 `last`보다 낫다(같은 그룹의 고장 학습 모델 셋은 반대로 `last`가 조금 낫다).
  - (2026-10-01) argmax 평가에서 두 로봇 교착(대각선으로 붙어 같은 목표를 되풀이)이 흔하다.

## Cell 33 id=d30847cd type=markdown execution=None

#### 16a actuator s7 — `20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd`

- 모델 키: `20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd`
- run 폴더: `large16_actuator_seed7_2000upd_20260930_202749` (run 이름 `large16_actuator_seed7_2000upd`)
- 학습 시작: 2026-09-30 20:27, 커밋 66e8acc
- 규모: 16대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `{"actuator_rate": 0.002, "max_failed_fraction": 0.5}`
  - 통신: `ideal`
- 학습량: 시드 7, 2000 update, 약 2.0시간
- 보관: `model/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.920, 119.6스텝, 충돌 240.6
  - 최고 커버리지: 0.932 (update 900)
  - 0.95 첫 도달: 없음
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 2.923, 가치 손실 241.49, 정책 손실 -0.0014, KL 0.0007
- 학습 중 고장: update당 3.66건, 활성 로봇 비율 0.888
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 126스텝, 최종 커버리지 0.952, 충돌 38회(종료 `target_coverage`), 발견 불균등 Gini 0.173(최소/평균 0.57), 경로 중복 42.4%, 유휴 4.8%, 왕복 11.5%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 57.57 | 52.90 | 10.12 | 14.33 | 14.44 | - |
| `last` | 746,210 | 58.37 | 53.61 | 10.18 | 14.45 | 14.87 | 12.0% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![16a actuator s7 초기화 / 종료](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![16a actuator s7 progress_a](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/benchmark/pair_progress_a.png)

![16a actuator s7 progress_b](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![16a actuator s7 ppo_a](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/benchmark/pair_ppo_a.png)

![16a actuator s7 ppo_b](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/benchmark/pair_ppo_b.png)

![16a actuator s7 ppo_c](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![16a actuator s7 에피소드 커브](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/benchmark/pair_episode_last_s7.png)

![16a actuator s7 exploration_area_bar](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/agents_last/exploration_area_bar.png)

![16a actuator s7 contribution_distribution](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/agents_last/contribution_distribution.png)

![16a actuator s7 agent_exploration_curves](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/agents_last/agent_exploration_curves.png)

![16a actuator s7 agent_reward_curves](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/agents_last/agent_reward_curves.png)

![16a actuator s7 visit_density_idle](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/agents_last/visit_density_idle.png)

![16a actuator s7 pair_distance](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/agents_last/pair_distance.png)

![16a actuator s7 pair_overlap_heatmap](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/agents_last/pair_overlap_heatmap.png)

![16a actuator s7 status_timeline](../outputs/20260930_202749_246x146_16agents_large16_actuator_seed7_2000upd/agents_last/status_timeline.png)

- 메모:
  - (2026-10-01) 학습 중 평가에서 0.95에 한 번도 닿지 못했고 곡선이 아직 오르는 중이었다(미수렴).
  - (2026-10-01) 교차평가에서 자기 조건(A)에서도 C0보다 약했다(성공 4~5/20 대 16/20, 탐색적 n=1).

## Cell 34 id=30b9b98c type=markdown execution=None

#### 16a wear s7 — `20260930_223035_246x146_16agents_large16_wear_seed7_2000upd`

- 모델 키: `20260930_223035_246x146_16agents_large16_wear_seed7_2000upd`
- run 폴더: `large16_wear_seed7_2000upd_20260930_223035` (run 이름 `large16_wear_seed7_2000upd`)
- 학습 시작: 2026-09-30 22:30, 커밋 66e8acc
- 규모: 16대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `{"wear_enabled": true, "max_failed_fraction": 0.5}`
  - 통신: `ideal`
- 학습량: 시드 7, 2000 update, 약 2.4시간
- 보관: `model/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.949, 106.0스텝, 충돌 14.9
  - 최고 커버리지: 0.951 (update 1900)
  - 0.95 첫 도달: update 75
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 2.585, 가치 손실 221.19, 정책 손실 -0.0008, KL 0.0006
- 학습 중 고장: update당 1.35건, 활성 로봇 비율 0.971
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 102스텝, 최종 커버리지 0.950, 충돌 16회(종료 `target_coverage`), 발견 불균등 Gini 0.123(최소/평균 0.58), 경로 중복 35.4%, 유휴 5.0%, 왕복 1.7%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 58.49 | 53.64 | 10.33 | 14.46 | 15.09 | - |
| `last` | 746,210 | 58.49 | 53.65 | 10.34 | 14.46 | 15.08 | 1.5% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![16a wear s7 초기화 / 종료](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![16a wear s7 progress_a](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/benchmark/pair_progress_a.png)

![16a wear s7 progress_b](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![16a wear s7 ppo_a](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/benchmark/pair_ppo_a.png)

![16a wear s7 ppo_b](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/benchmark/pair_ppo_b.png)

![16a wear s7 ppo_c](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![16a wear s7 에피소드 커브](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/benchmark/pair_episode_last_s7.png)

![16a wear s7 exploration_area_bar](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/agents_last/exploration_area_bar.png)

![16a wear s7 contribution_distribution](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/agents_last/contribution_distribution.png)

![16a wear s7 agent_exploration_curves](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/agents_last/agent_exploration_curves.png)

![16a wear s7 agent_reward_curves](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/agents_last/agent_reward_curves.png)

![16a wear s7 visit_density_idle](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/agents_last/visit_density_idle.png)

![16a wear s7 pair_distance](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/agents_last/pair_distance.png)

![16a wear s7 pair_overlap_heatmap](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/agents_last/pair_overlap_heatmap.png)

![16a wear s7 status_timeline](../outputs/20260930_223035_246x146_16agents_large16_wear_seed7_2000upd/agents_last/status_timeline.png)

- 메모:
  - (2026-10-01) 교차평가에서 고장 학습 모델 중 가장 덜 나빴지만 모든 조건에서 C0보다 약했다(탐색적).
  - (2026-10-01) 마모 평가 조건에서는 교착 쌍이 마모로 함께 멈춰 교착이 사라진다.

## Cell 35 id=9d6e9fdd type=markdown execution=None

#### 16a actuatorhazard s7 — `20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd`

- 모델 키: `20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd`
- run 폴더: `large16_actuatorhazard_seed7_2000upd_20261001_005840` (run 이름 `large16_actuatorhazard_seed7_2000upd`)
- 학습 시작: 2026-10-01 00:58, 커밋 66e8acc
- 규모: 16대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `{"actuator_rate": 0.0008, "hazard_growth": 3.0, "max_failed_fraction": 0.5}`
  - 통신: `ideal`
- 학습량: 시드 7, 2000 update, 약 2.0시간
- 보관: `model/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.942, 113.5스텝, 충돌 395.4
  - 최고 커버리지: 0.948 (update 1900)
  - 0.95 첫 도달: 없음
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 2.657, 가치 손실 250.60, 정책 손실 -0.0007, KL 0.0006
- 학습 중 고장: update당 3.62건, 활성 로봇 비율 0.911
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 105스텝, 최종 커버리지 0.950, 충돌 198회(종료 `target_coverage`), 발견 불균등 Gini 0.102(최소/평균 0.67), 경로 중복 40.0%, 유휴 2.3%, 왕복 7.8%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 58.38 | 53.61 | 10.33 | 14.46 | 14.74 | - |
| `last` | 746,210 | 58.39 | 53.63 | 10.33 | 14.47 | 14.75 | 1.5% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![16a actuatorhazard s7 초기화 / 종료](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![16a actuatorhazard s7 progress_a](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/benchmark/pair_progress_a.png)

![16a actuatorhazard s7 progress_b](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![16a actuatorhazard s7 ppo_a](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/benchmark/pair_ppo_a.png)

![16a actuatorhazard s7 ppo_b](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/benchmark/pair_ppo_b.png)

![16a actuatorhazard s7 ppo_c](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![16a actuatorhazard s7 에피소드 커브](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/benchmark/pair_episode_last_s7.png)

![16a actuatorhazard s7 exploration_area_bar](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/agents_last/exploration_area_bar.png)

![16a actuatorhazard s7 contribution_distribution](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/agents_last/contribution_distribution.png)

![16a actuatorhazard s7 agent_exploration_curves](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/agents_last/agent_exploration_curves.png)

![16a actuatorhazard s7 agent_reward_curves](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/agents_last/agent_reward_curves.png)

![16a actuatorhazard s7 visit_density_idle](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/agents_last/visit_density_idle.png)

![16a actuatorhazard s7 pair_distance](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/agents_last/pair_distance.png)

![16a actuatorhazard s7 pair_overlap_heatmap](../outputs/20261001_005840_246x146_16agents_large16_actuatorhazard_seed7_2000upd/agents_last/pair_overlap_heatmap.png)

- 메모:
  - (2026-10-01) A와 노출을 맞추려고 `actuator_rate`를 1e-3에서 8e-4로 낮춰 학습했다(120스텝 에피소드 기준).
  - (2026-10-01) 교차평가에서 모든 조건에서 C0보다 약했다(탐색적).

## Cell 36 id=52ba3f43 type=markdown execution=None

### 3.4 그룹 `64agents_5x5_local` — 64대, 5x5 지도

## Cell 37 id=579f54a1 type=markdown execution=None

#### 64a C0 s7 — `20260930_025428_246x146_64agents_large64_C0_seed7_2000upd`

- 모델 키: `20260930_025428_246x146_64agents_large64_C0_seed7_2000upd`
- run 폴더: `large64_C0_seed7_2000upd_20260930_025428` (run 이름 `large64_C0_seed7_2000upd`)
- 학습 시작: 2026-09-30 02:54, 커밋 72b1e34
- 규모: 64대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `none`
  - 통신: `ideal`
- 학습량: 시드 7, 2000 update, 약 7.4시간
- 보관: `model/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.954, 18.3스텝, 충돌 3.6
  - 최고 커버리지: 0.958 (update 475)
  - 0.95 첫 도달: update 25
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 1.614, 가치 손실 23.58, 정책 손실 -0.0031, KL 0.0033
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 19스텝, 최종 커버리지 0.959, 충돌 0회(종료 `target_coverage`), 발견 불균등 Gini 0.161(최소/평균 0.31), 경로 중복 26.2%, 유휴 0.0%, 왕복 1.8%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 61.10 | 56.47 | 10.68 | 14.56 | 14.79 | - |
| `last` | 746,210 | 67.46 | 63.06 | 11.73 | 14.67 | 14.84 | 38.3% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![64a C0 s7 초기화 / 종료](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![64a C0 s7 progress_a](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/benchmark/pair_progress_a.png)

![64a C0 s7 progress_b](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![64a C0 s7 ppo_a](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/benchmark/pair_ppo_a.png)

![64a C0 s7 ppo_b](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/benchmark/pair_ppo_b.png)

![64a C0 s7 ppo_c](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![64a C0 s7 에피소드 커브](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/benchmark/pair_episode_last_s7.png)

![64a C0 s7 exploration_area_bar](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/agents_last/exploration_area_bar.png)

![64a C0 s7 contribution_distribution](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/agents_last/contribution_distribution.png)

![64a C0 s7 agent_exploration_curves](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/agents_last/agent_exploration_curves.png)

![64a C0 s7 agent_reward_curves](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/agents_last/agent_reward_curves.png)

![64a C0 s7 visit_density_idle](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/agents_last/visit_density_idle.png)

![64a C0 s7 pair_distance](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/agents_last/pair_distance.png)

![64a C0 s7 pair_overlap_heatmap](../outputs/20260930_025428_246x146_64agents_large64_C0_seed7_2000upd/agents_last/pair_overlap_heatmap.png)

- 메모:
  - (2026-10-01) 64대 기준선(보고서 007).
  - (2026-10-01) `best` = update 475, `last` = update 2000. 64대는 `last` 권장(재생 충돌 0 대 66).
  - (2026-10-01) 2026-10-01 meshlos 게이트: 통신 거리 0.5(이웃 정보 제거)에서 충돌 중앙값 +94, 30칸+시야선에서는 차이 거의 없음.
  - (2026-10-05) 공통 벤치마크(보고서 009): 모든 조건 20/20 성공. `last` ideal 18.35스텝·충돌 8.7, R0.5에서 +2.00스텝·충돌 +120, A에서 +0.45, S에서 +1.00스텝. 64대 n=1 모델 비교의 기준.
  - (2026-10-05) `best`(update 475)는 ideal 19.70스텝·충돌 29.6으로 `last`보다 나쁘다. `best` 비교의 기준점으로는 약하다.

## Cell 38 id=e74065b6 type=markdown execution=None

#### 64a C3 s7 — `20260930_102835_246x146_64agents_large64_C3_seed7_2000upd`

- 모델 키: `20260930_102835_246x146_64agents_large64_C3_seed7_2000upd`
- run 폴더: `large64_C3_seed7_2000upd_20260930_102835` (run 이름 `large64_C3_seed7_2000upd`)
- 학습 시작: 2026-09-30 10:28, 커밋 15b8ff3
- 규모: 64대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2` + `{"team_scaling_mode": "inv_n", "team_scaling_terms": ["success_bonus", "frontier_utility_coef", "progress_coef", "social_margin_bonus"]}`
  - 고장: `none`
  - 통신: `ideal`
- 학습량: 시드 7, 2000 update, 약 7.3시간
- 보관: `model/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.955, 18.0스텝, 충돌 10.3
  - 최고 커버리지: 0.957 (update 1650)
  - 0.95 첫 도달: update 25
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 1.608, 가치 손실 23.98, 정책 손실 -0.0046, KL 0.0042
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 18스텝, 최종 커버리지 0.953, 충돌 0회(종료 `target_coverage`), 발견 불균등 Gini 0.165(최소/평균 0.33), 경로 중복 25.1%, 유휴 0.0%, 왕복 1.5%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` + `reward_json` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | inv_n |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | success_bonus, frontier_utility_coef, progress_coef, social_margin_bonus |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 67.93 | 63.45 | 12.27 | 14.51 | 15.10 | - |
| `last` | 746,210 | 68.13 | 63.64 | 12.34 | 14.53 | 15.12 | 6.7% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![64a C3 s7 초기화 / 종료](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![64a C3 s7 progress_a](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/benchmark/pair_progress_a.png)

![64a C3 s7 progress_b](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![64a C3 s7 ppo_a](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/benchmark/pair_ppo_a.png)

![64a C3 s7 ppo_b](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/benchmark/pair_ppo_b.png)

![64a C3 s7 ppo_c](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![64a C3 s7 에피소드 커브](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/benchmark/pair_episode_last_s7.png)

![64a C3 s7 exploration_area_bar](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/agents_last/exploration_area_bar.png)

![64a C3 s7 contribution_distribution](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/agents_last/contribution_distribution.png)

![64a C3 s7 agent_exploration_curves](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/agents_last/agent_exploration_curves.png)

![64a C3 s7 agent_reward_curves](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/agents_last/agent_reward_curves.png)

![64a C3 s7 visit_density_idle](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/agents_last/visit_density_idle.png)

![64a C3 s7 pair_distance](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/agents_last/pair_distance.png)

![64a C3 s7 pair_overlap_heatmap](../outputs/20260930_102835_246x146_64agents_large64_C3_seed7_2000upd/agents_last/pair_overlap_heatmap.png)

- 메모:
  - (2026-10-01) 보상 스케일링 `inv_n`을 4개 항에 적용(Stage 1a에서 승격된 C3).
  - (2026-10-01) 학습 중 평가는 C0 s7과 구간마다 차이 방향이 바뀌는 수준이다(2026-09-30, 탐색적).
  - (2026-10-01) 보상 크기가 C0와 달라 보상끼리는 비교하지 않는다.
  - (2026-10-05) 공통 벤치마크(보고서 009): `last` 스텝 차이는 C0 s7과 대부분 판정 불가(C0 시드 바닥 안). 64대에서 C3의 효과는 관찰되지 않았다.

## Cell 39 id=67f397be type=markdown execution=None

#### 64a C0 s13 — `20261001_030314_246x146_64agents_large64_C0_seed13_2000upd`

- 모델 키: `20261001_030314_246x146_64agents_large64_C0_seed13_2000upd`
- run 폴더: `large64_C0_seed13_2000upd_20261001_030314` (run 이름 `large64_C0_seed13_2000upd`)
- 학습 시작: 2026-10-01 03:03, 커밋 66e8acc
- 규모: 64대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `none`
  - 통신: `ideal`
- 학습량: 시드 13, 2000 update, 약 7.2시간
- 보관: `model/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.955, 19.0스텝, 충돌 3.3
  - 최고 커버리지: 0.958 (update 1475)
  - 0.95 첫 도달: update 25
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 1.556, 가치 손실 24.42, 정책 손실 -0.0035, KL 0.0040
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 19스텝, 최종 커버리지 0.955, 충돌 0회(종료 `target_coverage`), 발견 불균등 Gini 0.161(최소/평균 0.22), 경로 중복 25.4%, 유휴 0.0%, 왕복 2.8%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 66.87 | 62.57 | 11.42 | 14.60 | 14.58 | - |
| `last` | 746,210 | 67.31 | 63.01 | 11.56 | 14.63 | 14.59 | 9.5% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![64a C0 s13 초기화 / 종료](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![64a C0 s13 progress_a](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/benchmark/pair_progress_a.png)

![64a C0 s13 progress_b](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![64a C0 s13 ppo_a](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/benchmark/pair_ppo_a.png)

![64a C0 s13 ppo_b](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/benchmark/pair_ppo_b.png)

![64a C0 s13 ppo_c](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![64a C0 s13 에피소드 커브](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/benchmark/pair_episode_last_s7.png)

![64a C0 s13 exploration_area_bar](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/agents_last/exploration_area_bar.png)

![64a C0 s13 contribution_distribution](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/agents_last/contribution_distribution.png)

![64a C0 s13 agent_exploration_curves](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/agents_last/agent_exploration_curves.png)

![64a C0 s13 agent_reward_curves](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/agents_last/agent_reward_curves.png)

![64a C0 s13 visit_density_idle](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/agents_last/visit_density_idle.png)

![64a C0 s13 pair_distance](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/agents_last/pair_distance.png)

![64a C0 s13 pair_overlap_heatmap](../outputs/20261001_030314_246x146_64agents_large64_C0_seed13_2000upd/agents_last/pair_overlap_heatmap.png)

- 메모:
  - (2026-10-01) 64대 C0의 두 번째 시드 — C0 시드 간 차이(잡음 바닥)를 보려고 학습(보고서 008 3절).
  - (2026-10-01) 2026-10-01 meshlos 게이트: s7과의 차이는 스텝·충돌 중앙값 모두 0(통신 끔 조건).
  - (2026-10-05) 공통 벤치마크(보고서 009): s7과의 `last` 스텝 차이 +0.10~+0.45(조건별) — 사전 등록 잡음 바닥.

## Cell 40 id=a0c2b57f type=markdown execution=None

#### 64a C0 s29 — `20261001_101836_246x146_64agents_large64_C0_seed29_2000upd`

- 모델 키: `20261001_101836_246x146_64agents_large64_C0_seed29_2000upd`
- run 폴더: `large64_C0_seed29_2000upd_20261001_101836` (run 이름 `large64_C0_seed29_2000upd`)
- 학습 시작: 2026-10-01 10:18, 커밋 66e8acc
- 규모: 64대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `none`
  - 통신: `ideal`
- 학습량: 시드 29, 2000 update, 약 7.2시간
- 보관: `model/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.955, 19.0스텝, 충돌 11.8
  - 최고 커버리지: 0.958 (update 2000)
  - 0.95 첫 도달: update 25
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 1.579, 가치 손실 25.36, 정책 손실 -0.0031, KL 0.0043
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 19스텝, 최종 커버리지 0.953, 충돌 0회(종료 `target_coverage`), 발견 불균등 Gini 0.164(최소/평균 0.18), 경로 중복 24.0%, 유휴 0.0%, 왕복 2.1%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 67.03 | 62.63 | 11.54 | 14.74 | 14.83 | - |
| `last` | 746,210 | 67.03 | 62.63 | 11.54 | 14.74 | 14.83 | 0.0% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![64a C0 s29 초기화 / 종료](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![64a C0 s29 progress_a](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/benchmark/pair_progress_a.png)

![64a C0 s29 progress_b](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![64a C0 s29 ppo_a](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/benchmark/pair_ppo_a.png)

![64a C0 s29 ppo_b](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/benchmark/pair_ppo_b.png)

![64a C0 s29 ppo_c](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![64a C0 s29 에피소드 커브](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/benchmark/pair_episode_last_s7.png)

![64a C0 s29 exploration_area_bar](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/agents_last/exploration_area_bar.png)

![64a C0 s29 contribution_distribution](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/agents_last/contribution_distribution.png)

![64a C0 s29 agent_exploration_curves](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/agents_last/agent_exploration_curves.png)

![64a C0 s29 agent_reward_curves](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/agents_last/agent_reward_curves.png)

![64a C0 s29 visit_density_idle](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/agents_last/visit_density_idle.png)

![64a C0 s29 pair_distance](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/agents_last/pair_distance.png)

![64a C0 s29 pair_overlap_heatmap](../outputs/20261001_101836_246x146_64agents_large64_C0_seed29_2000upd/agents_last/pair_overlap_heatmap.png)

- 메모:
  - (2026-10-05) 64대 C0의 세 번째 시드(2026-09-30 큐 재계획). `best`가 update 2000이라 `last`와 같다.
  - (2026-10-05) 공통 벤치마크(보고서 009): s7과의 `last` 스텝 차이 −0.20~0.00(조건별) — 3시드 잡음 바닥에 쓴다.

## Cell 41 id=a818c737 type=markdown execution=None

#### 64a meshlos s7 — `20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd`

- 모델 키: `20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd`
- run 폴더: `large64_meshlos_seed7_2000upd_20261001_173347` (run 이름 `large64_meshlos_seed7_2000upd`)
- 학습 시작: 2026-10-01 17:33, 커밋 66e8acc
- 규모: 64대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `none`
  - 통신: `mesh` + `{"require_los": true}`
- 학습량: 시드 7, 2000 update, 약 7.3시간
- 보관: `model/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.955, 18.6스텝, 충돌 19.5
  - 최고 커버리지: 0.957 (update 600)
  - 0.95 첫 도달: update 50
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 1.668, 가치 손실 26.11, 정책 손실 -0.0030, KL 0.0030
- 학습 중 고장: update당 0.00건, 활성 로봇 비율 1.000
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 19스텝, 최종 커버리지 0.951, 충돌 10회(종료 `target_coverage`), 발견 불균등 Gini 0.166(최소/평균 0.45), 경로 중복 23.5%, 유휴 0.0%, 왕복 2.8%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 62.63 | 58.07 | 10.83 | 14.57 | 14.85 | - |
| `last` | 746,210 | 67.78 | 63.38 | 11.69 | 14.66 | 14.99 | 33.5% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![64a meshlos s7 초기화 / 종료](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![64a meshlos s7 progress_a](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/benchmark/pair_progress_a.png)

![64a meshlos s7 progress_b](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![64a meshlos s7 ppo_a](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/benchmark/pair_ppo_a.png)

![64a meshlos s7 ppo_b](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/benchmark/pair_ppo_b.png)

![64a meshlos s7 ppo_c](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![64a meshlos s7 에피소드 커브](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/benchmark/pair_episode_last_s7.png)

![64a meshlos s7 exploration_area_bar](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/agents_last/exploration_area_bar.png)

![64a meshlos s7 contribution_distribution](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/agents_last/contribution_distribution.png)

![64a meshlos s7 agent_exploration_curves](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/agents_last/agent_exploration_curves.png)

![64a meshlos s7 agent_reward_curves](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/agents_last/agent_reward_curves.png)

![64a meshlos s7 visit_density_idle](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/agents_last/visit_density_idle.png)

![64a meshlos s7 pair_distance](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/agents_last/pair_distance.png)

![64a meshlos s7 pair_overlap_heatmap](../outputs/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd/agents_last/pair_overlap_heatmap.png)

- 메모:
  - (2026-10-05) 통신 `mesh` 30칸 + 시야선으로 학습(보고서 008 2.1절: KNN 이웃 특징이 약 40% 줄어드는 조건).
  - (2026-10-05) 공통 벤치마크(보고서 009): 스텝은 C0 s7과 판정 불가, 충돌은 다섯 환경 모두 많다(+9~+20, 탐색적). R0.5 저하(+1.80스텝)가 C0 세 시드(+1.85~+2.30)와 거의 같아, 통신 제약 학습으로 더 강해졌다는 신호는 없다.

## Cell 42 id=575afb62 type=markdown execution=None

#### 64a shutdown5e3 s7 — `20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd`

- 모델 키: `20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd`
- run 폴더: `large64_shutdown5e3_seed7_2000upd_20261002_005345` (run 이름 `large64_shutdown5e3_seed7_2000upd`)
- 학습 시작: 2026-10-02 00:53, 커밋 66e8acc
- 규모: 64대, 지도 246x146(5x5 타일), 관측 `local`/`knn`
- 학습 조건:
  - 보상: `v2`
  - 고장: `{"shutdown_rate": 0.005, "max_failed_fraction": 0.5}`
  - 통신: `ideal`
- 학습량: 시드 7, 2000 update, 약 6.9시간
- 보관: `model/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/`, 체크포인트 `best`, `last`
- 학습 중 평가(자기 학습 조건):
  - 마지막 5개 평균: 커버리지 0.954, 20.4스텝, 충돌 13.2
  - 최고 커버리지: 0.957 (update 1300)
  - 0.95 첫 도달: update 25
- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 1.986, 가치 손실 49.73, 정책 손실 -0.0048, KL 0.0034
- 학습 중 고장: update당 38.39건, 활성 로봇 비율 0.935
- 대표 재생 에피소드 및 에이전트 분담(`last`, 시드 7): 20스텝, 최종 커버리지 0.957, 충돌 0회(종료 `target_coverage`), 발견 불균등 Gini 0.188(최소/평균 0.00), 경로 중복 22.1%, 유휴 3.5%, 왕복 2.3%
- 학습 가중치:

| PPO 항목 | 값 | PPO 항목 | 값 |
|---|---|---|---|
| 학습률 lr | 0.0003 | max grad norm | 0.5 |
| 할인율 γ | 0.99 | target KL | 0.035 |
| GAE λ | 0.95 | PPO epoch | 4 |
| 정책 clip | 0.2 | rollout 길이 | 128 |
| value clip | 0.2 | minibatch | 512 |
| value 손실 계수 | 0.5 | hidden 차원 | 96 |
| 엔트로피 계수 시작 | 0.03 | 총 update | 2000 |
| 엔트로피 계수 끝 | 0.006 |  |  |

보상 계수 (`v2` 적용 후):

| 보상 항목 | 값 | 보상 항목 | 값 |
|---|---|---|---|
| 성공 보너스 | 35 | 경로 진행 | 0.02 |
| 스텝 페널티 | -0.03 | 개별 발견 몫 | 0.01 |
| 잘못된 목표 | -0.6 | 사회적 거리 보너스 | 0.02 |
| 진행 없음 | -0.25 | 경로 길이 | -0.004 |
| 벽 충돌 | -1 | 팀 발견 몫 | 0.01 |
| 로봇 간 충돌 | -0.35 | 팀 스케일링 | none |
| 빈 칸 발견 | 0.12 | 스케일링 대상 항 | - |
| 프런티어 효용 | 0.004 | 벽 충돌 시 경로 중단 | 예 |

체크포인트 가중치 통계:

| 체크포인트 | 파라미터 수 | 전체 L2 노름 | encoder L2 | actor_head L2 | critic_head L2 | aux_embed L2 | `best`→`last` 이동량 |
|---|---|---|---|---|---|---|---|
| `best` | 746,210 | 65.97 | 61.55 | 11.17 | 14.78 | 14.87 | - |
| `last` | 746,210 | 66.82 | 62.41 | 11.33 | 14.80 | 14.89 | 12.6% |

- 그림 1. 시뮬레이션(학습 조건, `last`, 시드 7): 왼쪽 초기화, 오른쪽 종료

![64a shutdown5e3 s7 초기화 / 종료](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/benchmark/snapshot_last_s7.png)

- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions

![64a shutdown5e3 s7 progress_a](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/benchmark/pair_progress_a.png)

![64a shutdown5e3 s7 progress_b](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/benchmark/pair_progress_b.png)

- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return

![64a shutdown5e3 s7 ppo_a](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/benchmark/pair_ppo_a.png)

![64a shutdown5e3 s7 ppo_b](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/benchmark/pair_ppo_b.png)

![64a shutdown5e3 s7 ppo_c](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/benchmark/pair_ppo_c.png)

- 그림 4. 대표 에피소드(`last`, 시드 7): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩

![64a shutdown5e3 s7 에피소드 커브](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/benchmark/pair_episode_last_s7.png)

![64a shutdown5e3 s7 exploration_area_bar](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/agents_last/exploration_area_bar.png)

![64a shutdown5e3 s7 contribution_distribution](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/agents_last/contribution_distribution.png)

![64a shutdown5e3 s7 agent_exploration_curves](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/agents_last/agent_exploration_curves.png)

![64a shutdown5e3 s7 agent_reward_curves](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/agents_last/agent_reward_curves.png)

![64a shutdown5e3 s7 visit_density_idle](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/agents_last/visit_density_idle.png)

![64a shutdown5e3 s7 pair_distance](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/agents_last/pair_distance.png)

![64a shutdown5e3 s7 pair_overlap_heatmap](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/agents_last/pair_overlap_heatmap.png)

![64a shutdown5e3 s7 status_timeline](../outputs/20261002_005345_246x146_64agents_large64_shutdown5e3_seed7_2000upd/agents_last/status_timeline.png)

- 메모:
  - (2026-10-05) 무작위 정지 5e-3(`fault-json`, 상한 0.5)으로 학습. 학습 중 update당 고장 38.4건, 활성 로봇-스텝 비율 0.935.
  - (2026-10-05) 공통 벤치마크(보고서 009): 자기 학습 조건 S에서도 C0 s7보다 느리다(+0.60스텝, 탐색적). S에서의 저하(+1.05스텝)가 C0 시드(+0.95~+1.05)와 같다.

## Cell 43 id=fc8d5f4b type=markdown execution=None

### 3.5 새 카드 서식

- 2.4절이 출력하는 초안(`mb.model_card_markdown`)을 그대로 붙여 넣으면 그림 1~4와 학습 가중치가 위 카드와 같은 모양으로 들어간다:

```
#### <로봇 수>a <학습 조건> s<시드> — `<모델 키>`

- 모델 키 / run 폴더 / 학습 시작 / 규모 / 학습 조건(보상·고장·통신) / 학습량 / 보관 / 학습 중 평가 / PPO 진단 / 에이전트 분담
- 학습 가중치: PPO 하이퍼파라미터, 실효 보상 계수, 체크포인트 L2 노름
- 그림 1: ![초기화 / 종료](../outputs/<모델 키>/benchmark/snapshot_last_s7.png)
- 그림 2: pair_progress_a.png, pair_progress_b.png (1x2 두 장)
- 그림 3: pair_ppo_a.png, pair_ppo_b.png, pair_ppo_c.png (1x2 세 장)
- 그림 4: pair_episode_last_s7.png (1x2) 뒤에 ../outputs/<모델 키>/agents_last/*.png를 한 장씩

- 메모:
  - (YYYY-MM-DD) 관찰 및 해석(탐색적 여부, 관련 보고서 번호)
```

## Cell 44 id=41491290 type=markdown execution=None

## 4. 학습 과정 비교 및 에이전트 분담 분석

- 각 모델이 학습하는 동안 기록한 **학습 중 평가 곡선**(25 update마다 5 에피소드, `argmax`), **학습 모드 PPO 내부 진단 지표**(`entropy`, `value_loss`, `policy_loss`, `approx_kl`), **표본 효율성 대 최종 수렴 성능**, 그리고 대표 재생 에피소드(`outputs/<이름>/agents_last/agent_comparison.csv`)에서 추출한 **팀 평균 대 에이전트 작업 분담 공정성(Egalitarian)**을 다각도로 비교한다.
- 주의:
  - 4.1~4.4절의 학습 중 평가 수치는 각 모델이 **자기 학습 조건**에서 평가된 결과다(예: 고장 학습 모델은 고장이 켜진 상태로 평가됨).
  - 학습 조건이 다른 모델들을 동일한 시험 환경에서 맞비교하는 결과는 5~6절의 공통 벤치마크에서 다룬다.

### 4.1 그룹별 및 전체 그룹 학습 중 평가 곡선 겹쳐 그리기

- 첫 번째 코드 셀은 `CURVE_GROUP` 하나를 크게 그리고, 두 번째 코드 셀은 4개 전체 규모 그룹(`4agents_1x1_map`, `4agents_5x5_local`, `16agents_5x5_local`, `64agents_5x5_local`)의 33개 전체 학습 시도를 4x3 격자로 한눈에 비교한다(`outputs/benchmark/curves_all_groups.png`).

## Cell 45 id=1c5014f6 type=code execution=9

# ---- 4.1 선택 그룹(CURVE_GROUP) 학습 중 평가 곡선 겹쳐 그리기 ----
CURVE_GROUP = "16agents_5x5_local"   # 2.1절의 그룹 이름
SMOOTH = 3                           # 이동 평균 창(평가 지점 수). 1이면 그대로

def eval_series(m):
    s = m.series
    return np.array(s.get("update", [])), {k: np.array(s.get(k, []), dtype=float) for k in ("coverage", "steps", "collisions")}

def smooth(y, k):
    return y if k <= 1 or len(y) < k else np.convolve(y, np.ones(k) / k, mode="valid")

group_models = [m for m in MODELS if m.group == CURVE_GROUP and m.series.get("update") and m.training.get("eval_points")]
fig, axes = plt.subplots(1, 3, figsize=(17, 4.2))
for m in group_models:
    u, s = eval_series(m)
    for ax, k in zip(axes, ("coverage", "steps", "collisions")):
        y = smooth(s[k], SMOOTH)
        ax.plot(u[len(u) - len(y):], y, linewidth=1.6, label=m.short)
for ax, k, yl in zip(axes, ("coverage", "steps", "collisions"), ("eval coverage", "eval steps (cap 120)", "eval collisions / episode")):
    ax.set_xlabel("update")
    ax.set_ylabel(yl)
    ax.grid(alpha=0.3)
axes[0].axhline(0.95, color="gray", linestyle=":", linewidth=1)
axes[0].legend(fontsize=8)
fig.suptitle(f"training-time evaluation (each model under its own training condition): {CURVE_GROUP}", fontsize=10)
fig.tight_layout()
fig.savefig(OUT / f"curves_{CURVE_GROUP}.png", dpi=150, bbox_inches="tight")
plt.show()

Saved output:

<Figure size 1700x420 with 3 Axes>

## Cell 46 id=41a0allg type=code execution=10

# ---- 4.1b 4개 전체 규모 그룹(33개 전체 run) 학습 중 평가 곡선 통합 비교 ----
p_all_curves = mb.plot_all_groups_eval_curves(MODELS, OUT / "curves_all_groups.png", smooth=SMOOTH, regenerate=REFRESH_CACHE)
display(Image(filename=str(p_all_curves)))
print("저장:", p_all_curves)

Saved output:

<IPython.core.display.Image object>

Saved output:

저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\curves_all_groups.png


## Cell 47 id=79b71eea type=markdown execution=None

### 4.2 학습 중 평가, PPO 진단 및 에이전트 분담 요약 표

- 4.1절에서 선택한 `CURVE_GROUP`과 전체 그룹 모델들의 학습 중 평가 요약(`cov(last5)`, `steps`, `coll`, `best cov`, `0.95@`), 학습 말미 PPO 내부 진단(`ent(last10)`, `vloss`), 그리고 대표 재생 에피소드(`last`, 시드 7)의 에이전트 분담 공정성 지표(`Gini`, `min/mean`, `overlap%`, `idle%`)를 함께 출력한다.

## Cell 48 id=e65b34cf type=code execution=11

# ---- 4.2 학습 중 평가, PPO 진단 및 에이전트 분담 요약 표 ----
print(f"{'group':18s} {'model':24s} {'cov(last5)':>10s} {'steps':>6s} {'coll':>7s} {'0.95@':>6s} {'ent':>6s} {'vloss':>7s} {'Gini':>6s} {'min/avg':>7s} {'ovl%':>6s} {'idle%':>6s}")
for m in MODELS:
    t = m.training
    ag = mb.agent_summary_metrics(m, SNAPSHOT_KIND, SNAPSHOT_SEED) if SNAPSHOT_KIND in m.checkpoints else {}
    print(f"{m.group:18s} {m.short:24s} {_fmt(t.get('last5_coverage')):>10s} {_fmt(t.get('last5_steps'), 1):>6s} {_fmt(t.get('last5_collisions'), 1):>7s} "
          f"{_fmt(t.get('first_update_at_target')):>6s} {_fmt(t.get('last10_entropy'), 2):>6s} {_fmt(t.get('last10_value_loss'), 2):>7s} "
          f"{_fmt(ag.get('gini_discovery'), 3):>6s} {_fmt(ag.get('min_over_mean_discovery'), 2):>7s} "
          f"{_fmt(ag.get('mean_overlap_pct'), 1):>6s} {_fmt(ag.get('mean_idle_pct'), 1):>6s}")

Saved output:

group              model                    cov(last5)  steps    coll  0.95@    ent   vloss   Gini min/avg   ovl%  idle%
4agents_1x1_map    4a base s7                    0.962   10.9     0.3     50   1.49    7.69      -       -      -      -
4agents_1x1_map    4a pilot_C0 s7                0.960   24.0     8.8     25   3.14   14.21  0.067    0.88   71.8    0.0
4agents_1x1_map    4a C0 s7                      0.960   24.0     8.8     25   3.14   14.21  0.067    0.88   71.8    0.0
4agents_1x1_map    4a C0 s13                     0.955   20.2    23.4     25   2.56   13.82  0.337    0.33   79.9    0.0
4agents_1x1_map    4a C0 s29                     0.956   35.0    19.2     50   3.94   16.94  0.239    0.39   87.0    0.0
4agents_1x1_map    4a C0b s7                     0.956   26.7    85.5     25   2.36   11.37  0.136    0.52   74.3    0.0
4agents_1x1_map    4a C0b s13                    0.957   23.6    11.3     25   2.48   35.55  0.130    0.52   66.7    0.0
4agents_1x1_map    4a C0b s29                    0.958   26.2    19.2     25   2.90   11.36  0.157    0.43   61.5    0.0
4agents_1x1_map    4a C1 s7                      0.958   20.7     5.0     25   2.18    8.41  0.195    0.45   55.7    2.2
4agents_1x1_map    4a C1 s13                     0.958   24.4    21.9     50   2.24    8.35  0.146    0.62   60.6    0.0
4agents_1x1_map    4a C1 s29                     0.956   28.4    13.1     75   3.61    8.38  0.228    0.34   75.6    0.0
4agents_1x1_map    4a C2 s7                      0.960   29.9    17.0     25   3.01   11.32  0.164    0.66   73.5    0.0
4agents_1x1_map    4a C2 s13                     0.956   23.7    23.3     25   2.08   11.56  0.349    0.25   63.9    0.0
4agents_1x1_map    4a C2 s29                     0.959   23.4     5.2     25   3.26    5.51  0.249    0.48   51.0    0.0
4agents_1x1_map    4a C3 s7                      0.959   23.2    11.0     50   2.57   14.37  0.102    0.80   59.8    0.0
4agents_1x1_map    4a C3 s13                     0.958   22.9    27.1     50   2.87   10.82  0.246    0.28   73.5    0.0
4agents_1x1_map    4a C3 s29                     0.960   24.6    34.7     25   3.25    9.09  0.170    0.61   70.4    0.0
4agents_1x1_map    4a C4 s7                      0.956   24.4     3.8     25   2.97    8.86  0.137    0.76   53.3    0.0
4agents_1x1_map    4a C4 s13                     0.958   23.9    27.1     50   2.31   13.02  0.175    0.71   47.4    0.0
4agents_1x1_map    4a C4 s29                     0.958   23.0    13.7     25   2.95    9.15  0.183    0.67   65.6    1.4
4agents_1x1_map    4a C3 s7                      0.927   76.9   202.0     50   5.05    7.11      -       -      -      -
4agents_5x5_local  4a base s7                    0.413  120.0    31.5      -   2.57 1268.88  0.126    0.72    2.3    0.0
4agents_5x5_local  4a base s7                    0.413  120.0    31.5      -   2.57 1268.88  0.126    0.72    2.3    0.0
16agents_5x5_local 16a C0 s7                     0.951  103.2   362.3   1150   2.75  201.19  0.155    0.48   33.6    3.4
16agents_5x5_local 16a actuator s7               0.920  119.6   240.6      -   2.92  241.49  0.173    0.57   42.4    4.8
16agents_5x5_local 16a wear s7                   0.949  106.0    14.9     75   2.59  221.19  0.123    0.58   35.4    5.0
16agents_5x5_local 16a actuatorhazard s7         0.942  113.5   395.4      -   2.66  250.60  0.102    0.67   40.0    2.3
64agents_5x5_local 64a C0 s7                     0.954   18.3     3.6     25   1.61   23.58  0.161    0.31   26.2    0.0
64agents_5x5_local 64a C3 s7                     0.955   18.0    10.3     25   1.61   23.98  0.165    0.33   25.1    0.0
64agents_5x5_local 64a C0 s13                    0.955   19.0     3.3     25   1.56   24.42  0.161    0.22   25.4    0.0
64agents_5x5_local 64a C0 s29                    0.955   19.0    11.8     25   1.58   25.36  0.164    0.18   24.0    0.0
64agents_5x5_local 64a meshlos s7                0.955   18.6    19.5     50   1.67   26.11  0.166    0.45   23.5    0.0
64agents_5x5_local 64a shutdown5e3 s7            0.954   20.4    13.2     25   1.99   49.73  0.188    0.00   22.1    3.5


## Cell 49 id=43ppomd0 type=markdown execution=None

### 4.3 학습 모드 PPO 내부 진단 곡선 비교 (엔트로피, 가치 손실, 정책 손실, 근사 KL)

- 각 모델의 `runs/<run>/metrics.csv`에서 학습 모드(`mode == "train"`) 행을 추출해 4개 규모 그룹별로 **정책 엔트로피(`entropy`)**, **가치 함수 손실(`value_loss`, 로그 스케일)**, **정책 손실(`policy_loss`)**, **근사 KL 발산(`approx_kl`)** 추이를 겹쳐 그린다(Yu et al., NeurIPS 2022 MAPPO/IPPO 진단 권고안 반영).
- 주요 관찰:
  - **보상 스케일링에 따른 가치 손실 차이**: 4.2절 표 기준으로 `4agents_1x1_map`의 `C1`은 세 시드 모두 `vloss`가 8.4 안팎(8.35~8.41)이어서 `C0`(13.8~16.9)보다 약 40~50% 낮지만 한 자릿수 이상의 차이는 아니다. `C3`는 9.1~14.4로 `C0`와 겹치고, `64agents_5x5_local`의 `C3 s7`(23.98)도 `C0`(23.6~25.4)와 같은 수준이다. 따라서 가치 손실 규모는 보상 스케일링만으로 설명되지 않으며, 1/N 스케일링 효과는 `C1`에서만 관찰된다.
  - **로봇 규모별 정책 엔트로피**: 학습 말미 10 update 평균 엔트로피(4.2절 `ent`)는 4대(5x5) `base`가 2.57, 64대(5x5)가 1.56~1.99(`shutdown5e3`가 가장 높은 1.99)이다. 64대의 평가 에피소드는 18.0~20.4스텝 안에 끝난다. 곡선 모양은 그림으로만 확인되므로 이 해설의 수치는 표에 한정한다.

## Cell 50 id=43ppocd0 type=code execution=12

# ---- 4.3 그룹별 PPO 내부 진단 곡선 (4개 그룹 x 4개 지표) ----
p_ppo = mb.plot_ppo_diagnostics_by_group(MODELS, OUT / "ppo_diagnostics_all_groups.png", smooth=9, regenerate=REFRESH_CACHE)
display(Image(filename=str(p_ppo)))
print("저장:", p_ppo)

Saved output:

<IPython.core.display.Image object>

Saved output:

저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\ppo_diagnostics_all_groups.png


## Cell 51 id=44effmd0 type=markdown execution=None

### 4.4 표본 효율성 대 최종 수렴 성능 비교 (Sample Efficiency vs. Final Performance)

- 목표 커버리지 0.95에 처음 도달한 학습 update(`first_update_at_target`, x축 — 왼쪽일수록 빠른 학습)와 학습 말미 수렴 성적(`last5_coverage`, `last5_steps`, `last5_collisions / step`, y축)을 33개 전체 모델에 대해 비교한다.
- 주요 관찰:
  - **Stage 1a(4대 1x1)**: 모든 조건(`pilot_C0`, `C0`~`C4`)이 25~75 update 안에 0.95 커버리지에 도달하며 최종 수렴 커버리지(0.955~0.960)와 스텝(20~35스텝)에 모인다.
  - **16대(5x5)**: `16a wear s7`은 마모로 인해 교착 로봇 쌍이 조기에 정지하면서 update 75에 일찍 0.95에 닿았으나, 정상 학습 기준선 `16a C0 s7`(update 1150 도달)이 최종 수렴 커버리지(0.951)는 가장 높고 스텝(103.2)은 가장 짧다. `16a actuator s7`과 `16a actuatorhazard s7`은 2000 update 안에 0.95에 도달하지 못했다(`NR` 영역 표시).
  - **64대(5x5)**: 6개 모델 모두 25~50 update 만에 즉시 0.95를 넘기며, 이후 1950 update 동안은 커버리지가 아니라 도달 스텝과 충돌률을 줄이는 최적화가 진행된다(마지막 5회 평가 평균 18.0~20.4스텝, 초기 스텝은 표에 없어 확인하지 않았다).

## Cell 52 id=44effcd0 type=code execution=13

# ---- 4.4 표본 효율성(0.95 첫 도달 update) 대 최종 수렴 성능 ----
p_eff = mb.plot_sample_efficiency_vs_final(MODELS, OUT / "sample_efficiency_vs_final.png", regenerate=REFRESH_CACHE)
display(Image(filename=str(p_eff)))
print("저장:", p_eff)

Saved output:

<IPython.core.display.Image object>

Saved output:

저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\sample_efficiency_vs_final.png


## Cell 53 id=45fairmd type=markdown execution=None

### 4.5 팀 평균 성능(Utilitarian) 대 에이전트 작업 분담 공정성·경로 중복(Egalitarian) 비교

- 다중 에이전트 탐색에서 팀 전체 커버리지(Utilitarian 지표)만 보면 소수 로봇만 일하고 나머지가 충돌·유휴 상태로 남는 불균형이 가려진다.
- 각 모델의 대표 재생 에피소드(`outputs/<이름>/agents_last/agent_comparison.csv` 및 `trajectory.csv`)를 재활용해 다음 4가지 Egalitarian 지표를 비교한다:
  1. **에이전트 발견 셀 불균등 지니 계수(`Discovery Gini`)**: 0에 가까울수록 모든 로봇이 고르게 새 영역을 밝혔음을 뜻한다.
  2. **최소/평균 발견 비율(`Min / Mean Discovery Ratio`)**: 가장 적게 탐색한 로봇의 기여도 비율(높을수록 무임승차·고립 로봇이 적다).
  3. **로봇 쌍별 경로 중복률(`Pairwise Cell Overlap %`)**: 서로 다른 로봇들이 같은 셀을 중복 방문한 비율(낮을수록 공간 분담이 효율적이다).
  4. **유휴 비율 대 A-B-A 왕복 진동 비율(`Idle Moves % vs. Back-and-Forth Oscillation %`)**: 제자리 정지 비율과 직전 위치로 되돌아가는 목표 왕복(dithering) 비율.
- 주요 관찰:
  - 4대(1x1)는 지니 계수가 0.07(`4a C0 s7`)~0.35(`4a C2 s13`)로 시드에 따라 크게 벌어지고 경로 중복률이 47~87%로 세 규모 중 가장 높다. 16대(5x5)는 지니 계수가 0.10(`16a actuatorhazard`)~0.17(`16a actuator`), 경로 중복률이 34~42%이다.
  - 64대(5x5)는 지니 계수가 0.16~0.19, 경로 중복률이 22~26%이며, `shutdown5e3` 모델은 초기 정지 로봇 때문에 최소/평균 발견 비율이 0.00으로 떨어진다.

## Cell 54 id=45faircd type=code execution=14

# ---- 4.5 팀 평균 성능 대 에이전트 분담 공정성·경로 중복 비교 ----
p_fair = mb.plot_agent_fairness_egalitarian(MODELS, OUT / "agent_fairness_egalitarian.png", kind=SNAPSHOT_KIND, seed=SNAPSHOT_SEED, regenerate=REFRESH_CACHE)
display(Image(filename=str(p_fair)))
print("저장:", p_fair)

Saved output:

<IPython.core.display.Image object>

Saved output:

저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\agent_fairness_egalitarian.png


## Cell 55 id=cf26623d type=markdown execution=None

## 5. 공통 벤치마크

### 5.1 결과 색인

- `results/compare_episodes/*/`의 모든 평가 결과와 각 모델 폴더의 `outputs/<이름>/benchmark/episodes.jsonl`을 양방향으로 병합해 색인한다.
- 아래 출력에서 스위트별 모델·체크포인트(`best`/`last`)의 평가 완료 현황(`done/needed`)을 확인한다.
  - 현재 `large16_faults`(4모델 x 2종류 x 4조건 x 20시드 = 640 에피소드), `large64_comm`(6모델 x 2종류 x 3조건 x 20시드 = 720 에피소드), `large64_faults`(6모델 x 2종류 x 3조건 x 20시드 = 720 에피소드)가 100% 완료되어 있다.

## Cell 56 id=8a7acd16 type=code execution=15

SYNC = {}
RECORDS, SKIPPED = mb.load_benchmark_episodes(MODELS, stats=SYNC)
print(f"벤치마크 에피소드 {len(RECORDS)}개 | 모델 폴더에서 읽음 {SYNC['from_model_cache']}개, results/에서 읽음 {SYNC['from_results']}개, "
      f"모델별 episodes.jsonl 다시 씀 {SYNC['caches_written']}개 | 연결하지 못한 결과 폴더: {SKIPPED or '없음'}\n")
for s in SUITES.values():
    status = mb.coverage_status(MODELS, RECORDS, s, kinds=KINDS)
    if not status:
        continue
    print(f"== {s.name} ({s.group}, 조건 {list(s.conditions)}, 시드 {s.seeds}개)")
    for r in status:
        mark = "완료" if r["done"] == r["needed"] else f"빠짐: {r['missing_conditions']}"
        print(f"  {r['short']:28s} {r['kind']:4s} {r['done']:4d}/{r['needed']:<4d} {mark}")

Saved output:

벤치마크 에피소드 1987개 | 모델 폴더에서 읽음 1987개, results/에서 읽음 2227개, 모델별 episodes.jsonl 다시 씀 0개 | 연결하지 못한 결과 폴더: 없음

== large16_faults (16agents_5x5_local, 조건 ['none', 'A', 'W', 'AH'], 시드 20개)
  16a C0 s7                    best   80/80   완료
  16a C0 s7                    last   80/80   완료
  16a actuator s7              best   80/80   완료
  16a actuator s7              last   80/80   완료
  16a wear s7                  best   80/80   완료
  16a wear s7                  last   80/80   완료
  16a actuatorhazard s7        best   80/80   완료
  16a actuatorhazard s7        last   80/80   완료
== large64_comm (64agents_5x5_local, 조건 ['ideal', 'R0.5', 'LOS30'], 시드 20개)
  64a C0 s7                    best   60/60   완료
  64a C0 s7                    last   60/60   완료
  64a C3 s7                    best   60/60   완료
  64a C3 s7                    last   60/60   완료
  64a C0 s13                   best   60/60   완료
  64a C0 s13                   last   60/60   완료
  64a C0 s29                   best   60/60   완료
  64a C0 s29                   last   60/60   완료
  64a meshlos s7               best   60/60   완료
  64a meshlos s7               last   60/60   완료
  64a shutdown5e3 s7           best   60/60   완료
  64a shutdown5e3 s7           last   60/60   완료
== large64_faults (64agents_5x5_local, 조건 ['none', 'A', 'S'], 시드 20개)
  64a C0 s7                    best   60/60   완료
  64a C0 s7                    last   60/60   완료
  64a C3 s7                    best   60/60   완료
  64a C3 s7                    last   60/60   완료
  64a C0 s13                   best   60/60   완료
  64a C0 s13                   last   60/60   완료
  64a C0 s29                   best   60/60   완료
  64a C0 s29                   last   60/60   완료
  64a meshlos s7               best   60/60   완료
  64a meshlos s7               last   60/60   완료
  64a shutdown5e3 s7           best   60/60   완료
  64a shutdown5e3 s7           last   60/60   완료
== large4 (4agents_5x5_local, 조건 ['none', 'A'], 시드 20개)
  4a base s7                   best    0/40   빠짐: ['none', 'A']
  4a base s7                   last    0/40   빠짐: ['none', 'A']
  4a base s7                   best    0/40   빠짐: ['none', 'A']
  4a base s7                   last    0/40   빠짐: ['none', 'A']
== stage1a_4a_1x1 (4agents_1x1_map, 조건 ['none'], 시드 20개)
  4a pilot_C0 s7               best    0/20   빠짐: ['none']
  4a pilot_C0 s7               last    0/20   빠짐: ['none']
  4a C0 s7                     best    0/20   빠짐: ['none']
  4a C0 s7                     last    0/20   빠짐: ['none']
  4a C0 s13                    best    0/20   빠짐: ['none']
  4a C0 s13                    last    0/20   빠짐: ['none']
  4a C0 s29                    best    0/20   빠짐: ['none']
  4a C0 s29                    last    0/20   빠짐: ['none']
  4a C0b s7                    best    0/20   빠짐: ['none']
  4a C0b s7                    last    0/20   빠짐: ['none']
  4a C0b s13                   best    0/20   빠짐: ['none']
  4a C0b s13                   last    0/20   빠짐: ['none']
  4a C0b s29                   best    0/20   빠짐: ['none']
  4a C0b s29                   last    0/20   빠짐: ['none']
  4a C1 s7                     best    0/20   빠짐: ['none']
  4a C1 s7                     last    0/20   빠짐: ['none']
  4a C1 s13                    best    0/20   빠짐: ['none']
  4a C1 s13                    last    0/20   빠짐: ['none']
  4a C1 s29                    best    0/20   빠짐: ['none']
  4a C1 s29                    last    0/20   빠짐: ['none']
  4a C2 s7                     best    0/20   빠짐: ['none']
  4a C2 s7                     last    0/20   빠짐: ['none']
  4a C2 s13                    best    0/20   빠짐: ['none']
  4a C2 s13                    last    0/20   빠짐: ['none']
  4a C2 s29                    best    0/20   빠짐: ['none']
  4a C2 s29                    last    0/20   빠짐: ['none']
  4a C3 s7                     best    0/20   빠짐: ['none']
  4a C3 s7                     last    0/20   빠짐: ['none']
  4a C3 s13                    best    0/20   빠짐: ['none']
  4a C3 s13                    last    0/20   빠짐: ['none']
  4a C3 s29                    best    0/20   빠짐: ['none']
  4a C3 s29                    last    0/20   빠짐: ['none']
  4a C4 s7                     best    0/20   빠짐: ['none']
  4a C4 s7                     last    0/20   빠짐: ['none']
  4a C4 s13                    best    0/20   빠짐: ['none']
  4a C4 s13                    last    0/20   빠짐: ['none']
  4a C4 s29                    best    0/20   빠짐: ['none']
  4a C4 s29                    last    0/20   빠짐: ['none']


## Cell 57 id=1eecdc7e type=markdown execution=None

### 5.2 빠진 평가 실행

- `RUN_SUITES`의 스위트 중 결과가 다 채워지지 않은 `(모델, 종류)`에 대해 `scripts/compare_episodes.py`를 실행한다.
- 기본 설정(`RUN_MISSING_BENCHMARKS = False`)에서는 실행 명령만 점검하고 아무 프로세스도 띄우지 않는다.

## Cell 58 id=8de0b6c3 type=code execution=16

todo = []
for name in RUN_SUITES:
    s = SUITES[name]
    for r in mb.coverage_status(MODELS, RECORDS, s, kinds=RUN_KINDS):
        if r["done"] < r["needed"]:
            todo.append((s, BY_KEY[r["model"]], r["kind"]))
print(f"빠진 평가 {len(todo)}건" + ("" if RUN_MISSING_BENCHMARKS else " (RUN_MISSING_BENCHMARKS=False: 명령만 출력)")
      + (f", 동시 {BENCH_WORKERS}개" if RUN_MISSING_BENCHMARKS and todo else ""))
for s, m, kind in todo:
    print(f"  {s.name}: {m.short} {kind}")
started = time.time()
codes = mb.run_benchmarks(todo, conditions_dir=OUT / "suites", dry_run=not RUN_MISSING_BENCHMARKS,
                          workers=BENCH_WORKERS)   # 로그는 logs/<이름>/
if todo and RUN_MISSING_BENCHMARKS:
    failed = [f"{s.name}: {m.short} {kind} (exit {rc})" for (s, m, kind), rc in zip(todo, codes) if rc != 0]
    print(f"\n끝: {len(todo) - len(failed)}/{len(todo)}건 성공, {(time.time() - started) / 60:.0f}분"
          + (f" | 실패: {failed}" if failed else ""))
    RECORDS, SKIPPED = mb.load_benchmark_episodes(MODELS, stats=SYNC)
    print(f"다시 색인: 에피소드 {len(RECORDS)}개")

Saved output:

빠진 평가 0건 (RUN_MISSING_BENCHMARKS=False: 명령만 출력)


## Cell 59 id=802ea946 type=markdown execution=None

## 6. 공통 벤치마크 성능 비교 그림

## Cell 60 id=b62e28bf type=markdown execution=None


- **공통 벤치마크의 목적**: 학습 조건(보상 함수, 고장 유무, 통신 제약)이 서로 다른 모델들을 동일한 평가 시드(20000~20019, 20개 시드)와 표준화된 시험 환경에 배치하여 공정하고 객관적인 상호 교차 비교(Cross-evaluation)를 수행한다.

- **평가 스위트 구성 및 비교 대상**:
  - `large16_faults` (16대, 5x5 타일): 명목 환경(`none`), 구동부 고장(`A`), 마모(`W`), 시간 노후화(`AH`)의 4가지 조건에서 기준선 `C0`와 고장 특화 모델 3종(`actuator`, `wear`, `actuatorhazard`)의 `best` 및 `last` 체크포인트를 비교한다.
  - `large64_comm` (64대, 5x5 타일): 전역 통신(`ideal`), 극단 통신 단절(`R0.5`), 시야선 차폐(`LOS30`) 조건에서 기준선 `C0`(시드 7, 13, 29), 보상 스케일링 `C3`, 통신 제약 특화 `meshlos`, 완전 정지 특화 `shutdown5e3`를 비교한다.
  - `large64_faults` (64대, 5x5 타일): 통신을 `ideal`로 고정한 표준 환경에서 명목(`none`), 구동부 고장(`A`), 무작위 완전 정지(`S`) 조건에 대한 64대 모델들의 고장 내성을 비교한다.

- **분석 구조**:
  - 6.1~6.9절은 현재 선택된 단일 스위트(`SUITE_NAME`)를 중심으로 히트맵, 짝지은 차이, 고장 내성 궤적, 시드별 성공/실패 전환, 커버리지-스텝 산점도, 부트스트랩 신뢰구간, 고장 시점, 충돌 분해, 이동 효율을 미시적으로 검증한다.
  - 6.10~6.11절은 3개 공통 벤치마크 스위트 전체를 가로질러 다목적 파레토 프런티어(속도 대 안전성·성공률)와 조건 일반화 저하 후회(Degradation Regret)를 종합 비교한다.


## Cell 61 id=8b983290 type=markdown execution=None

### 6.1 히트맵: 모델 x 조건


## Cell 62 id=9f1e025a type=markdown execution=None

- **비교 목적**:
  - 특정 스위트 안에서 모델 및 체크포인트 종류(`best`/`last`)와 평가 조건의 조합에 따른 성능을 4대 핵심 지표(성공률, 성공 스텝 중앙값, 고충돌 비율, 1000 로봇-스텝당 고장 빈도) 히트맵으로 한눈에 조망한다.

- **비교 방법 및 지표 계산**:
  - 행은 모델과 체크포인트(`short kind`), 열은 스위트의 평가 조건이다.
  - **성공률 (Greens, 상한 100%)**: 120스텝 이내에 목표 커버리지(0.95)를 달성한 에피소드 비율이다. 1차 관문 지표로 활용한다.
  - **성공 스텝 중앙값 (Blues_r, 낮을수록 우수)**: 
    - 성공한 에피소드만을 대상으로 소요 스텝의 중앙값을 산출한다. 
    - 실패한 에피소드까지 포함하면 상한(120스텝)에 걸린 실패와 120스텝에 성공한 사례가 왜곡되므로 이를 분리한다.
    - 실패 양상은 6.5절에서 커버리지로 평가.

  - **고충돌 에피소드 비율 (Reds, 100회 이상)**: 
    - 한 에피소드에서 로봇 간 충돌이 100회 이상 발생한 에피소드 비율이다. 
    - argmax 결정론적 정책에서 자주 발생하는 대각선 교착(deadlock) 취약성을 감지한다.

  - **1000 로봇-스텝당 고장 빈도 (Purples)**: 에피소드가 길어질수록 고장에 노출될 기회가 많아지는 편향을 보정하기 위해, 총 고장 사건 수를 전체 로봇 노출 스텝 수($\sum 	ext{steps} 	imes N$)로 나누어 정규화한다.

- **스위트별 해석 관점**:
  - `large16_faults`: 기준선 `16a C0 s7`(특히 `best`)이 고장 조건 `A`, `W`, `AH`에서도 고장 학습 모델들보다 높은 성공률과 빠른 스텝을 유지하는지 확인한다.
  - `large64_comm` 및 `large64_faults`: 전 모델이 100% 성공률을 달성하는 상황에서 스텝 중앙값 차이와 `R0.5` 및 `S` 조건에서의 고충돌 발생 비율을 대조한다.

## Cell 63 id=8553931b type=code execution=None

# ---- 6.1 히트맵: 모델 x 조건 ----
SUITE_NAME = "large16_faults"
suite = SUITES[SUITE_NAME]
SREC = mb.suite_records(RECORDS, suite, MODELS)
COND = list(suite.conditions)
ROWS = [(m.key, k) for m in MODELS if m.group == suite.group for k in KINDS
        if any(r["model"] == m.key and r["kind"] == k for r in SREC)]
LABEL = {(k_, kind): f"{BY_KEY[k_].short} {kind}" for k_, kind in ROWS}
MAT = mb.matrix(SREC, ROWS, COND)
print(f"{SUITE_NAME}: 모델·종류 {len(ROWS)}개 x 조건 {len(COND)}개, 에피소드 {len(SREC)}개")
for w in mb.contract_warnings(MODELS, suite):   # 성공·스텝의 뜻을 바꾸는 설정이 모델마다 다르면 알린다
    print("주의 - 모델마다 다른 설정:", w)

def heat(ax, key, title, fmt, cmap, vmin=None, vmax=None):
    data = np.array([[MAT[(m, k, c)].get(key, np.nan) if MAT[(m, k, c)] else np.nan for c in COND] for m, k in ROWS], dtype=float)
    im = ax.imshow(data, cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto")
    ax.set_xticks(range(len(COND)))
    ax.set_xticklabels(COND)
    ax.set_yticks(range(len(ROWS)))
    ax.set_yticklabels([LABEL[r] for r in ROWS], fontsize=8)
    for i in range(len(ROWS)):
        for j in range(len(COND)):
            if not np.isnan(data[i, j]):
                r, g, b_, _ = im.cmap(im.norm(data[i, j]))   # 글자 색은 칸의 밝기로 정한다
                ax.text(j, i, fmt(data[i, j]), ha="center", va="center", fontsize=8,
                        color="black" if 0.299 * r + 0.587 * g + 0.114 * b_ > 0.5 else "white")
    ax.set_title(title, fontsize=10)
    plt.colorbar(im, ax=ax, fraction=0.04)

if ROWS:
    fig, axes = plt.subplots(2, 2, figsize=(15, 0.42 * len(ROWS) * 2 + 3))
    heat(axes[0, 0], "success_rate", "success rate (coverage >= 0.95 within 120 steps)", lambda v: f"{v:.0%}", "Greens", 0, 1)
    heat(axes[0, 1], "steps_success_median", "median steps of successful episodes (blank = no success)", lambda v: f"{v:.0f}", "Blues_r", None, 120)
    heat(axes[1, 0], "high_collision_rate", f"episodes with >= {mb.HIGH_COLLISIONS} robot-robot collisions", lambda v: f"{v:.0%}", "Reds", 0, 1)
    heat(axes[1, 1], "faults_per_1k_robot_steps", "fault events per 1000 robot-steps", lambda v: f"{v:.1f}", "Purples", 0, None)
    fig.suptitle(f"common benchmark '{SUITE_NAME}': {suite.agents} robots, {suite.map_tiles} tiles, seeds {suite.seed_base}-{suite.seed_base + suite.seeds - 1}, argmax", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / f"heatmaps_{SUITE_NAME}.png", dpi=150, bbox_inches="tight")
    plt.show()
else:
    print("이 스위트에는 아직 결과가 없다 -> 5.2절에서 RUN_SUITES에 넣고 RUN_MISSING_BENCHMARKS=True로 실행")

Saved output:

large16_faults: 모델·종류 8개 x 조건 4개, 에피소드 640개


Saved output:

<Figure size 1500x972 with 8 Axes>

## Cell 64 id=76fb7bee type=markdown execution=None

- **성공률 (Greens, 상한 100%)**: 120스텝 이내에 목표 커버리지(0.95)를 달성한 에피소드 비율이다. 1차 관문 지표로 활용한다.
- **성공 스텝 중앙값 (Blues_r, 낮을수록 우수)**: 성공한 에피소드만을 대상으로 소요 스텝의 중앙값을 산출한다. 
- **고충돌 에피소드 비율 (Reds, 100회 이상)**: 한 에피소드에서 로봇 간 충돌이 100회 이상 발생한 에피소드 비율이다. 
- **1000 로봇-스텝당 고장 빈도 (Purples)**: 에피소드가 길어질수록 고장에 노출될 기회가 많아지는 편향을 보정하기 위해, 총 고장 사건 수를 정규화한다.

## Cell 65 id=3ca08dbb type=markdown execution=None

### 6.2 기준 모델 대비 짝지은 차이

- **비교 목적**:
  - 지도 형상과 로봇 초기 배치 난수로 인한 시험 환경 난이도 편차를 통제하고, 기준 모델(Baseline `C0`, 동일 체크포인트 종류) 대비 각 모델의 순수한 성능 차이(스텝 가감)를 정밀하게 검증한다.
- **비교 방법 및 계산 원리**:
  - 짝지은 설계(Paired Design): 동일한 평가 시드 $s$ ($20000 \le s \le 20019$)에서는 장애물 맵, 로봇 시작 위치, 고장 난수 발생 시퀀스가 동일하다.
  - 모델의 스텝 차이 $\Delta 	ext{steps}(s) = 	ext{steps}_{	ext{model}}(s) - 	ext{steps}_{	ext{ref}}(s)$를 시드마다 산포도로 도시하고, 검은 가로 막대로 중앙값을 표시한다.
  - 0선 아래에 점이 위치할수록 해당 시드에서 기준 모델보다 탐색을 빠르게 끝냈음을 뜻한다.
  - 각 열 상단에는 `(기준선보다 빠른 시드 수 / 느린 시드 수)`와 순 성공 수 차이 $\Delta 	ext{succ} = 	ext{succ}_{	ext{model}} - 	ext{succ}_{	ext{ref}}$를 표기한다.
- **스위트별 비교 관점 및 판정 기준**:
  - `large16_faults` (기준: `16a C0 s7`): 고장 학습 모델들(`actuator`, `wear`, `actuatorhazard`)이 기준선보다 느려지는 시드 비율이 압도적인지(중앙값이 양의 영역에 크게 치우치는지)를 확인하여 고장 학습 모델의 성능 열세를 판정한다.
  - `large64_comm` 및 `large64_faults` (기준: `64a C0 s7`): 64대 모델들은 전 시드 성공이므로 $\Delta 	ext{succ} = 0$이며, 점들이 0선 주위 $\pm 1\sim 2$스텝 내에 밀집한다. 이 범위가 C0 자체의 시드 간 잡음 바닥(noise floor, 약 $\pm 0.5$스텝)을 유의미하게 벗어나는지 검증한다.

## Cell 66 id=aaf3b265 type=code execution=None

# ---- 6.2 기준 모델 대비 짝지은 스텝 차이 ----
ref_cond, ref_seed = REFERENCE.get(suite.group, (None, None))
ref = next((m for m in MODELS if m.group == suite.group and m.condition == ref_cond and m.seed == ref_seed), None)
if ref is None or not ROWS:
    print("기준 모델이 없거나 결과가 없다:", suite.group, REFERENCE.get(suite.group))
else:
    others = [(m, k) for m, k in ROWS if m != ref.key]
    fig, axes = plt.subplots(1, len(COND), figsize=(4.2 * len(COND), 4.8), sharey=True)
    axes = np.atleast_1d(axes)
    summary = []
    for ax, c in zip(axes, COND):
        for i, (m, k) in enumerate(others):
            p = mb.paired(SREC, (ref.key, k), (m, k), c)
            if not p["n"]:
                continue
            jitter = (np.random.default_rng(i).random(p["n"]) - 0.5) * 0.3
            ax.scatter(np.full(p["n"], i) + jitter, p["diffs"], s=12, alpha=0.6)
            ax.hlines(p["median_dsteps"], i - 0.3, i + 0.3, color="black", linewidth=2)
            ax.annotate(f"{p['fewer']}/{p['more']}\nΔsucc {p['dsuccess']:+d}", (i, 1.0), xycoords=("data", "axes fraction"),
                        ha="center", va="bottom", fontsize=7)
            summary.append((c, LABEL[(m, k)], p))
        ax.axhline(0, color="gray", linewidth=1)
        ax.set_xticks(range(len(others)))
        ax.set_xticklabels([LABEL[r] for r in others], rotation=60, ha="right", fontsize=7)
        ax.set_title(f"condition {c}", fontsize=10, pad=26)
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylabel(f"steps(model) - steps({ref.short}, same kind)")
    fig.suptitle(f"paired difference vs {ref.short} on '{SUITE_NAME}' (below 0 = faster than the reference)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / f"paired_{SUITE_NAME}.png", dpi=150, bbox_inches="tight")
    plt.show()
    print(f"기준: {ref.short} ({ref.key})")
    print(f"{'cond':6s} {'model':34s} {'n':>3s} {'median dSteps':>13s} {'faster/slower':>13s} {'dSucc':>6s} {'dCov':>8s}")
    for c, lab, p in summary:
        print(f"{c:6s} {lab:34s} {p['n']:>3d} {p['median_dsteps']:>+13.1f} {p['fewer']:>6d}/{p['more']:<6d} {p['dsuccess']:>+6d} {p['dcoverage']:>+8.4f}")

Saved output:

<Figure size 1680x480 with 4 Axes>

Saved output:

기준: 16a C0 s7 (20260930_180203_246x146_16agents_large16_C0_seed7_2000upd)
cond   model                                n median dSteps faster/slower  dSucc     dCov
none   16a actuator s7 best                20         +20.5      0/20        -11  -0.0113
none   16a actuator s7 last                20         +14.5      3/17         -7  -0.0077
none   16a wear s7 best                    20         +17.0      5/15         -7  -0.0090
none   16a wear s7 last                    20          +6.5      5/14         -4  -0.0047
none   16a actuatorhazard s7 best          20         +20.5      2/18         -8  -0.0065
none   16a actuatorhazard s7 last          20          +8.5      5/14         -7  -0.0064
A      16a actuator s7 best                20         +18.5      2/16        -12  -0.0241
A      16a actuator s7 last                20          +9.0      1/16        -11  -0.0260
A      16a wear s7 best                    20          +9.0      2/14         -8  -0.0162
A      16a wear s7 last                    20          +2.0      4/12         -6  -0.0062
A      16a actuatorhazard s7 best          20          +9.0      2/14         -9  -0.0236
A      16a actuatorhazard s7 last          20          +8.5      2/15         -8  -0.0132
W      16a actuator s7 best                20         +21.5      0/20        -13  -0.0174
W      16a actuator s7 last                20         +15.5      2/16         -9  -0.0163
W      16a wear s7 best                    20         +17.0      5/15         -8  -0.0114
W      16a wear s7 last                    20          +8.0      5/14         -6  -0.0076
W      16a actuatorhazard s7 best          20         +18.0      1/18        -12  -0.0155
W      16a actuatorhazard s7 last          20         +11.0      4/13         -9  -0.0074
AH     16a actuator s7 best                20         +21.0      1/17        -13  -0.0179
AH     16a actuator s7 last                20         +13.0      1/16        -11  -0.0182
AH     16a wear s7 best                    20         +12.5      4/13         -9  -0.0144
AH     16a wear s7 last                    20          +1.0      5/10         -4  -0.0054
AH     16a actuatorhazard s7 best          20         +16.5      1/16        -11  -0.0129
AH     16a actuatorhazard s7 last          20         +11.5      3/13         -7  -0.0101


## Cell 67 id=e57cb684 type=markdown execution=None

### 6.3 고장 내성: 장애 없음에서 각 조건으로 갈 때

- **비교 목적**:
  - 명목 조건(`none`)에서 출발하여 고장 조건(`A`, `W`, `AH` 등)이 주입되었을 때 모델의 성공률이 얼마나 급격히 하락하는지, 그리고 에피소드 완료가 얼마나 지연되는지(둔화 폭)를 상대적 강건성 관점에서 비교한다.
- **비교 방법**:
  - 왼쪽 (조건별 성공률 궤적): x축은 명목 조건 및 각 고장 조건, y축은 성공률이다. 선이 수평을 유지할수록 고장 주입에 흔들리지 않는 정책이다.
  - 오른쪽 (시드 짝지은 둔화): 각 시드 $s$에서 $	ext{steps}_{	ext{cond}}(s) - 	ext{steps}_{	ext{none}}(s)$를 계산한 뒤 시드 전체의 중앙값을 연결한다. 값이 클수록 고장으로 인해 탐색 지연이 심하게 발생했음을 뜻한다.
- **해석 유의점 및 천장 효과(Ceiling Artifact)**:
  - 명목 조건 성능이 이미 낮은 모델은 오른쪽 그림에서 둔화선이 낮고 평평하게 나타날 수 있다. 이는 강건해서가 아니라 명목 조건에서도 이미 상한(120스텝) 근처에 도달해 더 이상 느려질 여지가 없기 때문에 발생하는 천장 효과(Ceiling effect)다.
  - 따라서 오른쪽 둔화 폭 단독으로 판단하지 않고, 반드시 왼쪽의 절대 성공률 수준과 6.5절의 커버리지 분포를 병행하여 평가한다.

## Cell 68 id=fe5a93d5 type=code execution=None

# ---- 6.3 장애 없음 -> 조건별 성공률 ----
if ROWS and "none" in COND:
    fault_conds = [c for c in COND if c != "none"]
    fig, axes = plt.subplots(1, 2, figsize=(14, 4.5))
    for m, k in ROWS:
        y = [MAT[(m, k, c)].get("success_rate", np.nan) for c in ["none"] + fault_conds]
        axes[0].plot(range(len(y)), y, marker="o", linewidth=1.5, label=LABEL[(m, k)])
        none_ = {r["seed"]: r["steps"] for r in SREC if r["model"] == m and r["kind"] == k and r["condition"] == "none"}
        slow = []
        for c in fault_conds:
            d = [r["steps"] - none_[r["seed"]] for r in SREC if r["model"] == m and r["kind"] == k and r["condition"] == c and r["seed"] in none_]
            slow.append(float(np.median(d)) if d else np.nan)
        axes[1].plot(range(len(fault_conds)), slow, marker="o", linewidth=1.5, label=LABEL[(m, k)])
    axes[0].set_xticks(range(len(fault_conds) + 1))
    axes[0].set_xticklabels(["none"] + fault_conds)
    axes[0].set_ylabel("success rate")
    axes[0].set_ylim(-0.02, 1.02)
    axes[0].set_title("success rate by condition", fontsize=10)
    axes[1].set_xticks(range(len(fault_conds)))
    axes[1].set_xticklabels(fault_conds)
    axes[1].axhline(0, color="gray", linewidth=1)
    axes[1].set_ylabel("median over seeds of steps(condition) - steps(none)")
    axes[1].set_title("slowdown caused by each condition", fontsize=10)
    for ax in axes:
        ax.grid(alpha=0.3)
    axes[0].legend(fontsize=7, ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / f"robustness_{SUITE_NAME}.png", dpi=150, bbox_inches="tight")
    plt.show()
else:
    print("이 스위트에는 'none' 조건이 없거나 결과가 없다")

Saved output:

<Figure size 1400x450 with 2 Axes>

## Cell 69 id=d45b0e02 type=markdown execution=None

### 6.4 시드별 결과 격자와 성공/실패 전환표

- **비교 목적**:
  - 20개 시험 시드 각각의 개별 결과를 미시적으로 분해하여, 특정 시드가 모든 모델에 걸쳐 공통적으로 어려운 배치인지, 아니면 특정 모델 고유의 정책 결함으로 인해 실패한 것인지를 식별한다.
- **비교 방법**:
  - 상단 시드 격자: 행은 모델, 열은 평가 시드(20000~20019)이며 색상(초록=성공, 회색=120스텝 시간 초과, 빨강=전체 로봇 정지)과 완료 스텝 숫자를 표기한다.
  - 하단 성공/실패 전환표 (Transition Table): 기준선 모델과 짝지어 4분면 전환 빈도를 집계한다.
    - `둘 다 성공`: 두 모델 모두 해결한 일반 시드.
    - `둘 다 실패`: 지도 구조나 초기 군집 배치가 지나치게 까다로워 정책 공통으로 한계에 부딪힌 난이도 높은 시드.
    - `기준만 성공`: 기준 모델은 해결했으나 해당 모델이 놓친 결함 시드.
    - `모델만 성공`: 기준 모델이 실패한 어려운 배치를 해당 모델이 극복한 개선 시드.
- **판정 기준**:
  - 순 성공 수 차이($\Delta 	ext{succ}$)가 0이라 하더라도 `기준만 성공`과 `모델만 성공`이 교차할 수 있다. 전환표를 통해 단순 합산 지표에 가려지는 세부 시드 적응성의 트레이드오프를 확인한다.

## Cell 70 id=280f533f type=code execution=None

# ---- 6.4 시드별 결과 격자와 전환표 ----
GRID_CONDITION = COND[0] if COND else "none"
from matplotlib.colors import ListedColormap
OUTCOME_CODE = {"success": 0, "truncated_horizon": 1, "fleet_lost": 2}
seeds = suite.seed_list()
if ROWS:
    grid = np.full((len(ROWS), len(seeds)), np.nan)
    steps_txt = [["" for _ in seeds] for _ in ROWS]
    for i, (m, k) in enumerate(ROWS):
        for r in SREC:
            if r["model"] == m and r["kind"] == k and r["condition"] == GRID_CONDITION and r["seed"] in seeds:
                j = seeds.index(r["seed"])
                grid[i, j] = OUTCOME_CODE.get(r["outcome"], 1)
                steps_txt[i][j] = str(r["steps"])
    fig, ax = plt.subplots(figsize=(1.0 + 0.55 * len(seeds), 0.45 * len(ROWS) + 1.4))
    ax.imshow(grid, cmap=ListedColormap(["#4caf50", "#bdbdbd", "#e53935"]), vmin=-0.5, vmax=2.5, aspect="auto")
    for i in range(len(ROWS)):
        for j in range(len(seeds)):
            ax.text(j, i, steps_txt[i][j], ha="center", va="center", fontsize=6)
    ax.set_xticks(range(len(seeds)))
    ax.set_xticklabels([str(s) for s in seeds], rotation=90, fontsize=7)
    ax.set_yticks(range(len(ROWS)))
    ax.set_yticklabels([LABEL[r] for r in ROWS], fontsize=8)
    ax.set_xlabel("evaluation seed")
    ax.set_title(f"per-seed outcome, condition '{GRID_CONDITION}' (green success / gray truncated at 120 / red fleet lost; number = steps)", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / f"seedgrid_{SUITE_NAME}_{GRID_CONDITION}.png", dpi=150, bbox_inches="tight")
    plt.show()
    if ref is not None:
        print(f"기준 {ref.short}와의 성공/실패 전환 (조건 {GRID_CONDITION}, 같은 종류끼리)")
        print(f"{'model':34s} {'n':>3s} {'둘 다 성공':>8s} {'둘 다 실패':>8s} {'기준만 성공':>9s} {'모델만 성공':>9s}")
        for m, k in ROWS:
            if m == ref.key:
                continue
            p = mb.paired(SREC, (ref.key, k), (m, k), GRID_CONDITION)
            if p["n"]:
                tr = p["transitions"]
                print(f"{LABEL[(m, k)]:34s} {p['n']:>3d} {tr['both_success']:>10d} {tr['both_fail']:>10d} {tr['ref_only']:>11d} {tr['model_only']:>11d}")

Saved output:

<Figure size 1200x500 with 1 Axes>

Saved output:

기준 16a C0 s7와의 성공/실패 전환 (조건 none, 같은 종류끼리)
model                                n   둘 다 성공   둘 다 실패    기준만 성공    모델만 성공
16a actuator s7 best                20          9          0          11           0
16a actuator s7 last                20         11          0           8           1
16a wear s7 best                    20         13          0           7           0
16a wear s7 last                    20         14          0           5           1
16a actuatorhazard s7 best          20         12          0           8           0
16a actuatorhazard s7 last          20         12          1           7           0


## Cell 71 id=7d233140 type=markdown execution=None

### 6.5 커버리지와 스텝: 성공 직전까지 간 실패를 구분하기

- **비교 목적**:
  - 시간 초과(120스텝)로 실패한 에피소드들 사이에서, '목표 커버리지(0.95) 바로 직전(0.90~0.94)까지 진행된 근접 실패'와 '초반 교착이나 정지로 인해 크게 미달(0.40~0.70)한 치명적 실패'를 분리하여 정책의 잠재적 탐색 역량을 정밀 평가한다.
- **비교 방법**:
  - 에피소드마다 (소요 스텝, 최종 커버리지) 좌표에 점을 표시한다(동그라미=성공, 엑스=실패). 수평 점선은 성공 기준 커버리지 0.95다.
  - 하단 요약 표: 조건마다 성공한 에피소드의 스텝 중앙값(`성공 스텝`)과, 실패한 에피소드의 평균 커버리지(`실패 커버리지`)를 나란히 제시한다.
- **해석 관점**:
  - 실패 에피소드의 점들이 120스텝 축에서 0.95 점선 바로 아래에 몰려 있다면, 탐색 전략 자체는 유효하나 스텝 제한(120스텝)으로 인해 완주하지 못한 경우다.
  - 반면 커버리지 0.50~0.70 부근에 실패 점이 분산되어 있다면, 로봇들이 대각선 교착에 갇혀 탐색 진행이 완전히 멈췄음을 의미한다.

## Cell 72 id=d6a24111 type=code execution=None

# ---- 6.5 커버리지-스텝 산점도 ----
if ROWS:
    fig, axes = plt.subplots(1, len(COND), figsize=(4.6 * len(COND), 4.3), sharey=True)
    axes = np.atleast_1d(axes)
    colors = plt.cm.tab10(np.arange(len(ROWS)) % 10)
    for ax, c in zip(axes, COND):
        for (m, k), col in zip(ROWS, colors):
            rs = [r for r in SREC if r["model"] == m and r["kind"] == k and r["condition"] == c]
            ok = [r for r in rs if r["success"]]
            bad = [r for r in rs if not r["success"]]
            ax.scatter([r["steps"] for r in ok], [r["coverage"] for r in ok], s=14, color=col, marker="o", alpha=0.7, label=LABEL[(m, k)])
            ax.scatter([r["steps"] for r in bad], [r["coverage"] for r in bad], s=22, color=col, marker="x", alpha=0.9)
        ax.axhline(0.95, color="gray", linestyle=":", linewidth=1)
        ax.set_xlabel("steps")
        ax.set_title(f"condition {c} (o success, x failure)", fontsize=10)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("final coverage")
    axes[-1].legend(fontsize=6, loc="lower left")
    fig.tight_layout()
    fig.savefig(OUT / f"coverage_steps_{SUITE_NAME}.png", dpi=150, bbox_inches="tight")
    plt.show()
    print(f"{'model':34s} " + " ".join(f"{c + ' 성공 스텝':>14s} {c + ' 실패 커버리지':>16s}" for c in COND))
    for m, k in ROWS:
        cells_ = []
        for c in COND:
            st_ = MAT[(m, k, c)]
            cells_.append(f"{_fmt(st_.get('steps_success_median'), 1):>14s} {_fmt(st_.get('coverage_fail_mean')):>16s}")
        print(f"{LABEL[(m, k)]:34s} " + " ".join(cells_))

Saved output:

<Figure size 1840x430 with 4 Axes>

Saved output:

model                                  none 성공 스텝     none 실패 커버리지        A 성공 스텝        A 실패 커버리지        W 성공 스텝        W 실패 커버리지       AH 성공 스텝       AH 실패 커버리지
16a C0 s7 best                               96.5                -           98.5            0.937           96.5                -           98.0            0.924
16a C0 s7 last                                 97            0.939          101.0            0.927             97            0.937          101.5            0.933
16a actuator s7 best                          112            0.932          117.0            0.917            109            0.925            113            0.924
16a actuator s7 last                        112.5            0.932            114            0.910          115.0            0.921            113            0.922
16a wear s7 best                              100            0.926          103.5            0.920          101.5            0.923            101            0.920
16a wear s7 last                              100            0.932          105.5            0.929            104            0.931          105.0            0.929
16a actuatorhazard s7 best                  113.0            0.936            111            0.910          105.0            0.925            113            0.927
16a actuatorhazard s7 last                  100.0            0.934          112.5            0.921          101.0            0.936            110            0.927


## Cell 73 id=e955ed47 type=markdown execution=None

### 6.6 기준 모델 대비 차이의 불확실성 (짝지은 부트스트랩)

- **비교 목적**:
  - 20개의 평가 시드 표본에서 관측된 성능 차이가 시험 난수 표본의 우연한 변동에 의한 것인지, 통계적으로 유의미한 우열인지를 95% 신뢰구간(CI)으로 검정한다.
- **비교 방법 및 통계 절차**:
  - 동일한 시드에서 짝지은 차이($\Delta 	ext{success\_rate}$, $\Delta 	ext{coverage}$)를 평가 시드 20개 집합에서 복원 추출(Bootstrap resampling, $B=2000$회)하여 95% 백분위수 구간을 추정한다.
  - 왼쪽은 성공률 차이, 오른쪽은 최종 커버리지 평균 차이의 신뢰구간이다.
- **판정 기준 및 한계**:
  - 오차 막대가 수직 0 기준선을 걸치고 있다면, 현재의 평가 시드 20개 규모에서는 해당 조건의 성능 차이가 유의하다고 단정할 수 없다. 신뢰구간 전체가 0선 왼쪽에 머물러야 기준선 대비 통계적으로 유의미한 열세로 판정한다.
  - 본 구간은 **평가 시드 잡음(Evaluation-seed noise)**만을 반영하며, 다른 신경망 가중치로 다시 학습했을 때 생기는 학습 시드 간 불확실성은 별도의 학습 시드 반복으로 다루어야 한다.

## Cell 74 id=ff7a3eb1 type=code execution=None

# ---- 6.6 짝지은 부트스트랩 구간 ----
if ref is not None and ROWS:
    others = [(m, k) for m, k in ROWS if m != ref.key]
    fig, axes = plt.subplots(1, 2, figsize=(14, 0.32 * len(others) * len(COND) + 2.5), sharey=True)
    ylabels, y = [], 0
    for c in COND:
        for m, k in others:
            b = mb.paired_bootstrap(SREC, (ref.key, k), (m, k), c)
            if b.get("n", 0) < 2:
                continue
            axes[0].errorbar(b["dsuccess_rate"], y, xerr=[[b["dsuccess_rate"] - b["dsuccess_ci"][0]], [b["dsuccess_ci"][1] - b["dsuccess_rate"]]],
                             fmt="o", color="tab:green", capsize=3)
            axes[1].errorbar(b["dcoverage"], y, xerr=[[b["dcoverage"] - b["dcoverage_ci"][0]], [b["dcoverage_ci"][1] - b["dcoverage"]]],
                             fmt="o", color="tab:blue", capsize=3)
            ylabels.append(f"[{c}] {LABEL[(m, k)]}")
            y += 1
    for ax, title in zip(axes, ("success rate difference (model - reference, same kind)", "mean final coverage difference")):
        ax.axvline(0, color="gray", linewidth=1)
        ax.set_title(title, fontsize=10)
        ax.grid(axis="x", alpha=0.3)
    axes[0].set_yticks(range(len(ylabels)))
    axes[0].set_yticklabels(ylabels, fontsize=7)
    axes[0].invert_yaxis()
    fig.suptitle(f"paired bootstrap 95% intervals vs {ref.short} on '{SUITE_NAME}' (evaluation-seed noise only)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / f"bootstrap_{SUITE_NAME}.png", dpi=150, bbox_inches="tight")
    plt.show()

Saved output:

<Figure size 1400x1018 with 2 Axes>

## Cell 75 id=96f73b5a type=markdown execution=None

### 6.7 고장 시점과 노출

- **비교 목적**:
  - 고장 사건(구동부 고장, 마모, 정지 등)이 에피소드의 어느 스텝 구간에 집중되었는지, 그리고 발생 타이밍이 최종 탐색 성공 여부에 어떤 영향을 미쳤는지를 규명한다.
- **비교 방법**:
  - 왼쪽 (고장 시점 히스토그램): 고장이 일어난 스텝(0~120)을 10스텝 단위로 묶어, 해당 에피소드가 성공으로 끝났는지(초록) 실패로 끝났는지(빨강) 누적 분포로 나타낸다.
  - 오른쪽 표 (노출 정규화 고장 빈도): 에피소드가 길어질수록 고장 확률에 노출되는 기회가 증가하는 교란 요인을 제거하기 위해, 1000 로봇-스텝당 고장 사건 수($	ext{events} / \sum 	ext{robot\_steps} 	imes 1000$)를 계산한다.
- **해석 관점**:
  - 초반(0~30스텝)에 발생한 고장이 빨간색(실패) 에피소드에 집중되어 있다면, 초기 탐색 인력 결손을 남은 로봇들이 커버하지 못함을 뜻한다.
  - 오래 걸린 모델이 고장을 더 많이 겪은 것처럼 보이는 착시를 오른쪽 표의 노출 정규화 수치로 걸러내어, 고장 프리셋이 모든 모델에 공평하게 주입되었는지를 검증한다.

## Cell 76 id=81a1c596 type=code execution=None

# ---- 6.7 고장 시점과 노출 ----
fault_conds = [c for c in COND if any(r["faults"] for r in SREC if r["condition"] == c)]
if fault_conds:
    fig, axes = plt.subplots(1, len(fault_conds), figsize=(4.6 * len(fault_conds), 3.8), sharey=True)
    axes = np.atleast_1d(axes)
    bins = np.linspace(0, 120, 13)
    for ax, c in zip(axes, fault_conds):
        ok = [s for r in SREC if r["condition"] == c and r["success"] for s in r["fault_steps"]]
        bad = [s for r in SREC if r["condition"] == c and not r["success"] for s in r["fault_steps"]]
        ax.hist([ok, bad], bins=bins, stacked=True, color=["tab:green", "tab:red"], label=["episode succeeded", "episode failed"])
        ax.set_xlabel("step of the fault event")
        ax.set_title(f"condition {c} (all models pooled)", fontsize=10)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("fault events")
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / f"fault_timing_{SUITE_NAME}.png", dpi=150, bbox_inches="tight")
    plt.show()
    print(f"{'model':34s} " + " ".join(f"{c + ' 고장/1k로봇스텝':>16s}" for c in fault_conds))
    for m, k in ROWS:
        print(f"{LABEL[(m, k)]:34s} " + " ".join(f"{_fmt(MAT[(m, k, c)].get('faults_per_1k_robot_steps'), 2):>16s}" for c in fault_conds))
else:
    print("이 스위트에는 고장 사건이 있는 조건이 없다")

Saved output:

<Figure size 1380x380 with 3 Axes>

Saved output:

model                                   A 고장/1k로봇스텝      W 고장/1k로봇스텝     AH 고장/1k로봇스텝
16a C0 s7 best                                 1.66             1.46             1.50
16a C0 s7 last                                 1.74             2.04             1.62
16a actuator s7 best                           1.71             1.68             1.56
16a actuator s7 last                           1.74             2.27             1.61
16a wear s7 best                               1.68             1.89             1.56
16a wear s7 last                               1.68             2.71             1.57
16a actuatorhazard s7 best                     1.75             1.58             1.61
16a actuatorhazard s7 last                     1.73             2.25             1.59


## Cell 77 id=00d62d34 type=markdown execution=None

### 6.8 충돌 분해: 충돌이 많아도 성공했는가

- **비교 목적**:
  - 로봇 간 충돌이 탐색 실패의 직접적 원인인지, 아니면 argmax 국소 경로 계획의 부수적 현상인지 확인하기 위해 충돌 유형을 분해하고 고충돌 에피소드의 실제 완수율을 검증한다.
- **비교 방법**:
  - 에피소드당 평균 충돌 횟수를 3가지 세부 유형으로 분해한다:
    - `agent/ep`: 활동 중인 로봇끼리의 충돌 횟수.
    - `wall/ep`: 정적 지도 벽 및 장애물 충돌 횟수.
    - `dynamic/ep`: 고장으로 멈춰 장애물화된 로봇 셀에 부딪힌 횟수.
  - 우측 열에는 충돌 100회 이상 에피소드 수(`>=100 coll`)와 그중 최종 0.95 커버리지 달성에 성공한 에피소드 수(`of which succeeded`)를 대조한다.
- **해석 관점**:
  - 충돌 100회 이상은 두 로봇이 대각선으로 마주보고 같은 목표를 왕복하는 전형적인 교착 신호다.
  - 하지만 고충돌 에피소드 중 절반 이상이 성공으로 이어진다면, 일부 로봇이 국소 교착에 묶이더라도 나머지 로봇들이 미탐색 영역을 성공적으로 밝혀 목표를 채웠음을 의미한다. 따라서 충돌 건수 단독으로 정책 실패를 단정하지 않는다.

## Cell 78 id=71ed64d6 type=code execution=None

# ---- 6.8 충돌 분해 ----
print(f"{'model':34s} {'cond':6s} {'agent/ep':>9s} {'wall/ep':>8s} {'dynamic/ep':>10s} {'>=100 coll':>11s} {'of which succeeded':>19s}")
for m, k in ROWS:
    for c in COND:
        rs = [r for r in SREC if r["model"] == m and r["kind"] == k and r["condition"] == c]
        if not rs:
            continue
        mean_ = lambda key: np.mean([r.get("collision_counts", {}).get(key, 0) for r in rs])
        st_ = MAT[(m, k, c)]
        hi = round(st_["high_collision_rate"] * st_["n"])
        print(f"{LABEL[(m, k)]:34s} {c:6s} {mean_('agent'):>9.1f} {mean_('wall'):>8.1f} {mean_('dynamic'):>10.1f} "
              f"{hi:>6d}/{st_['n']:<4d} {st_['high_collision_success']:>19d}")

Saved output:

model                              cond    agent/ep  wall/ep dynamic/ep  >=100 coll  of which succeeded
16a C0 s7 best                     none       176.0      0.0        0.0      9/20                     9
16a C0 s7 best                     A          118.5      0.0        0.0      7/20                     5
16a C0 s7 best                     W           13.2      0.0        0.1      0/20                     0
16a C0 s7 best                     AH         122.9      0.0        0.0      7/20                     6
16a C0 s7 last                     none       321.1      0.0        0.0     15/20                    14
16a C0 s7 last                     A          304.6      0.0        0.0     12/20                     8
16a C0 s7 last                     W           17.4      0.0        0.1      0/20                     0
16a C0 s7 last                     AH         329.8      0.0        0.0     14/20                    10
16a actuator s7 best               none       399.7      0.0        0.0     16/20                     6
16a actuator s7 best               A          373.2      0.0        0.0     13/20                     3
16a actuator s7 best               W           20.9      0.0        0.2      0/20                     0
16a actuator s7 best               AH         341.8      0.0        0.0     14/20                     3
16a actuator s7 last               none       433.8      0.0        0.0     15/20                     7
16a actuator s7 last               A          366.8      0.0        0.0     13/20                     4
16a actuator s7 last               W           22.3      0.0        0.0      0/20                     0
16a actuator s7 last               AH         422.9      0.0        0.0     14/20                     3
16a wear s7 best                   none       359.3      0.0        0.0     11/20                     5
16a wear s7 best                   A          288.1      0.0        0.0     12/20                     3
16a wear s7 best                   W           17.8      0.0        0.1      0/20                     0
16a wear s7 best                   AH         271.0      0.0        0.0     11/20                     2
16a wear s7 last                   none       311.0      0.0        0.0     13/20                     8
16a wear s7 last                   A          225.3      0.0        0.0     10/20                     4
16a wear s7 last                   W           24.2      0.0        0.2      0/20                     0
16a wear s7 last                   AH         286.8      0.0        0.0     13/20                     6
16a actuatorhazard s7 best         none       312.3      0.0        0.0     18/20                    10
16a actuatorhazard s7 best         A          260.9      0.0        0.0     12/20                     3
16a actuatorhazard s7 best         W           18.1      0.0        0.1      0/20                     0
16a actuatorhazard s7 best         AH         324.6      0.0        0.0     15/20                     5
16a actuatorhazard s7 last         none       591.9      0.0        0.0     16/20                     8
16a actuatorhazard s7 last         A          511.8      0.0        0.0     15/20                     3
16a actuatorhazard s7 last         W           24.9      0.0        0.1      0/20                     0
16a actuatorhazard s7 last         AH         613.9      0.0        0.0     17/20                     6


## Cell 79 id=c750df22 type=markdown execution=None

### 6.9 이동 효율

- **비교 목적**:
  - 탐색한 면적 대비 로봇들의 실제 물리적 이동 거리를 측정하여, 불필요한 제자리 왕복(dithering)이나 중복 경로 없이 공간을 경제적으로 탐색했는지를 비교한다.
- **비교 방법 및 지표 계산**:
  - 정규화 이동 효율 지표: $	ext{Travel Efficiency} = 
rac{	ext{총 이동 셀 수 (approx)}}{	ext{새로 밝혀진 빈 공간 셀 수}}$.
  - 값이 낮을수록 적은 이동으로 넓은 면적을 밝혀낸 고효율 탐색 정책이다.
  - 이동 거리는 궤적 로그의 의사결정 종료 지점들을 기반으로 재구성한 근사치(`agent_travel_cells_approx`)이며, 경로 재구성이 실패한 이동 건수를 하단에 함께 출력해 신뢰도를 검증한다.
- **스위트별 비교 관점**:
  - 커버리지와 소요 스텝이 유사한 두 모델 사이에서 이 값이 크게 벌어진다면, 한 모델이 좁은 통로를 중복 왕복하거나 다른 에이전트의 경로를 비효율적으로 뒤따라갔음을 의미한다.

## Cell 80 id=c2312dd7 type=code execution=None

# ---- 6.9 이동 효율 ----
if ROWS:
    fig, ax = plt.subplots(figsize=(1.6 + 1.2 * len(ROWS), 4.2))
    width = 0.8 / max(1, len(COND))
    for j, c in enumerate(COND):
        vals = [MAT[(m, k, c)].get("travel_per_explored", np.nan) for m, k in ROWS]
        ax.bar(np.arange(len(ROWS)) + j * width, vals, width=width, label=c)
    ax.set_xticks(np.arange(len(ROWS)) + width * (len(COND) - 1) / 2)
    ax.set_xticklabels([LABEL[r] for r in ROWS], rotation=60, ha="right", fontsize=7)
    ax.set_ylabel("travelled cells / explored free cells (approx.)")
    ax.set_title(f"travel efficiency on '{SUITE_NAME}' (lower = less movement per explored cell)", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / f"travel_{SUITE_NAME}.png", dpi=150, bbox_inches="tight")
    plt.show()
    fails = sum(r.get("travel_reconstruction_failed", 0) for r in SREC)
    print(f"경로 재구성이 실패한 이동(근사 정확도 참고): {fails}건 / 에피소드 {len(SREC)}개")

Saved output:

<Figure size 1120x420 with 1 Axes>

Saved output:

경로 재구성이 실패한 이동(근사 정확도 참고): 129건 / 에피소드 640개


## Cell 81 id=610parmd type=markdown execution=None

### 6.10 다목적 파레토 프런티어(속도 대 안전성·성공률) 및 정규화 이동 효율 비교

- **비교 목적**:
  - 다중 로봇 경로 계획 및 탐색 문헌(LaCAM 2023; MAPF Benchmark 2025)의 표준 방법론에 따라, 단일 지표 평가를 지양하고 **완료 속도(평균 스텝)**, **안전성(스텝당 충돌률)**, **임무 완수율(성공률)**, **이동 경제성(정규화 이동 효율)** 사이의 다목적 트레이드오프와 비지배 해(Pareto Optimal Frontier)를 전 스위트(`large16_faults`, `large64_comm`, `large64_faults`)에 걸쳐 종합 평가한다.
- **비교 방법 및 시각화 구성**:
  - 상단 (속도 대 안전성 파레토 평면):
    - x축: 스위트 전 조건 평균 스텝 (완료 속도, 왼쪽일수록 빠름).
    - y축: 총 충돌 수 / 총 스텝 수 (스텝당 충돌 밀도, 아래쪽일수록 안전함).
    - 마커 크기: 스위트 평균 성공률(0~100%).
    - 마커 형태: `o`는 `last` 체크포인트, `^`는 `best` 체크포인트.
    - 붉은 점선: 중앙값 이상의 성공률을 유지하는 후보들 중 다른 모델에 의해 속도와 안전성 모두에서 지배당하지 않는 파레토 프런티어(Pareto frontier)를 연결한다.
  - 하단 (경로 경제성 평면):
    - x축: 정규화 이동 효율($	ext{travelled cells} / 	ext{explored free cells}$, 왼쪽일수록 경로 낭비 적음).
    - y축: 스위트 평균 성공률(%) 또는 평균 스텝(모든 모델이 100% 성공인 64대 스위트의 경우 완료 스텝으로 매핑).
- **스위트별 핵심 관찰 및 판정**:
  - `large16_faults`: 기준선 `16a C0 s7`의 `best`(평균 99.0스텝, 스텝당 충돌 1.09, 성공률 92.5%)가 세 축 모두에서 8개 점 중 가장 낫다. `last`는 평균 104.0스텝, 스텝당 충돌 2.34, 성공률 85.0%이다. 여기서 평균 스텝은 실패 에피소드의 마지막 스텝(상한 120)을 포함한다. 고장 학습 모델은 성공률 31.2~60.0%, 평균 110.8~117.7스텝, 스텝당 충돌 1.91~3.82로 `C0 best`에 지배당하며, `16a wear s7`의 `last`(1.91)만 `C0 last`(2.34)보다 충돌이 적다.
  - `large64_comm` 및 `large64_faults`: 전 모델이 100% 성공률을 달성하는 가운데, `64a C0` 3개 시드와 `64a C3 s7`의 `last` 체크포인트가 평균 18.7~19.4스텝이다. 스텝당 충돌은 `large64_comm`에서 2.4~3.2, `large64_faults`에서 0.3~0.7로 스위트에 따라 크게 다르다. `best` 체크포인트는 평균 18.8~20.1스텝으로 `last`보다 같거나 최대 1.3스텝 느리며(`C0 s29`는 두 체크포인트가 같고, `large64_faults`의 `C0 s13`은 `best`가 0.1스텝 빠르다), 모든 점에서 열세인 것은 아니다.

## Cell 82 id=610parcd type=code execution=None

# ---- 6.10 다목적 파레토 프런티어 및 정규화 이동 효율 (3개 스위트 통합) ----
p_pareto = mb.plot_pareto_and_efficiency(MODELS, RECORDS, list(SUITES.values()), OUT / "pareto_speed_safety_all_suites.png", kinds=KINDS, regenerate=REFRESH_CACHE)
display(Image(filename=str(p_pareto)))
print("저장:", p_pareto)

Saved output:

<IPython.core.display.Image object>

Saved output:

저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\pareto_speed_safety_all_suites.png


## Cell 83 id=611regmd type=markdown execution=None

### 6.11 조건 일반화 행렬 및 고장·통신 제약 저하 후회 (Degradation Regret)

- **비교 목적**:
  - 특정 고장이나 통신 제약을 주입하여 학습한 특화 모델(`actuator`, `wear`, `actuatorhazard`, `meshlos`, `shutdown5e3`)이 명목 조건(`none`/`ideal`) 대비 스트레스 환경에서 성능 저하를 방어했는지, 그리고 **자신이 학습한 고유 조건(In-Distribution, 파란색 테두리 상자)**에서 범용 기준선 `C0`를 능가하는지 Huh & Mohapatra (2023)의 일반화·저하 후회(Degradation Regret) 방법론으로 검증한다.
- **비교 방법 및 행렬 구성**:
  - 각 스위트에 대해 `last` 체크포인트를 기준으로 시드 짝지은 상대적 변화를 계산한다.
  - 상단 행렬: 시드 짝지은 스텝 둔화 중앙값($	ext{median } d	ext{Steps}$)과 성공률 변화($\%p 	ext{ SR}$)를 표시한다.
  - 하단 행렬: 명목 조건 대비 해당 스트레스 조건에서 추가로 늘어난 에피소드당 충돌 수 중앙값($	ext{median } d	ext{Collisions}$)을 표시한다.
  - **파란색 사각형 테두리 (In-Distribution)**: 각 특화 모델이 학습 시 직접 경험한 스트레스 조건에 해당하는 칸을 표시한다.
- **스위트별 결과 분석 및 이론적 시사점**:
  - `large16_faults`: 고장 학습 모델 3종은 자신의 학습 조건(파란 상자)에서도 기준선 `16a C0 s7`(같은 조건 성공률 `last` 80~85%, `best` 80~100%)보다 절대 성공률(20~60%)이 낮다. 고장 조건 `A`·`AH`에서 스텝 둔화가 `+0.0 st`로 나타나는 것은 명목 조건에서도 이미 120스텝 상한에 걸려 더 느려질 수 없는 천장 효과(ceiling artifact) 때문이다.
  - `large64_comm` 및 `large64_faults`: `64a meshlos s7`의 `LOS30`(파란 상자) 둔화(`+0.0 st`, `R0.5` 둔화 `+1.5 st`)와 `64a shutdown5e3 s7`의 `S`(파란 상자) 둔화(`+1.0 st`)는 명목 환경에서만 학습한 `64a C0` 3개 시드의 둔화 폭(`R0.5` `+2.0 st`, `LOS30` `+0.0 st`, `S` `+1.0 st`)과 0.5스텝 이내로 같은 수준이다(별도의 통계 검정은 하지 않았다).
  - **결론**: 본 다중 로봇 탐색 환경에서는 부분 관측이나 장애를 학습 중에 주입하는 것보다, 장애가 없는 명목 환경(`C0`)에서 정책을 충분히 수렴시키는 것이 고장 및 통신 제약 환경에 대한 제로샷 전이(zero-shot transfer) 및 일반화 강건성 측면에서 더 우수하다는 탐색적 근거를 준다(특화 모델은 학습 시드가 하나뿐이다).

## Cell 84 id=611regcd type=code execution=None

# ---- 6.11 조건 일반화 행렬 및 저하 후회 (Degradation Regret) ----
p_regret = mb.plot_degradation_regret(MODELS, RECORDS, list(SUITES.values()), OUT / "degradation_regret_all_suites.png", kinds=KINDS, regenerate=REFRESH_CACHE)
display(Image(filename=str(p_regret)))
print("저장:", p_regret)

Saved output:

<IPython.core.display.Image object>

Saved output:

저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\degradation_regret_all_suites.png


## Cell 85 id=08919de0 type=markdown execution=None

## 7. 순위표와 내보내기

- 지금까지 수행한 **모든 학습 모델과 시도(전체 33개 run)** 및 **공통 벤치마크 평가 결과(1,987개 에피소드)**를 두 트랙으로 나누어 시각적으로 비교하고 CSV·마크다운 표로 내보낸다.
  - **7.1 트랙 A (전체 33개 학습 모델·시도 전수 비교)**: 체크포인트 미보관·중간 정지 파일럿을 포함한 33개 모든 run을 규모 그룹별로 정렬해, 학습 수렴 커버리지, 도달 스텝, 0.95 첫 도달 update(표본 효율성), 충돌 및 대표 재생 에피소드의 에이전트 분담 지니 계수를 4열 가로 막대 대시보드와 Stage 1a 3시드 집계 차트로 비교한다.
  - **7.2 트랙 B (공통 벤치마크 스위트 다중 지표 시각 순위표 및 교차 규모 요약)**: 동일한 시험 시드(20000~20019)에서 평가된 `large16_faults`, `large64_comm`, `large64_faults`의 모든 모델·체크포인트(`best`/`last`)를 평균 성공률과 도달 스텝 순으로 정렬해 다중 지표 시각 순위표로 그리고, `best` 대 `last` 체크포인트 격차 및 `4a base s7`의 로봇 수(4·16·64대) x 지도 크기(1x1·3x3·5x5) 교차 규모 평가 행렬을 함께 제시한다.

### 7.1 트랙 A: 전체 33개 학습 모델·시도 전수 시각 비교 대시보드

## Cell 86 id=71trkacd type=code execution=28

# ---- 7.1 트랙 A: 전체 33개 학습 모델·시도 전수 시각 대시보드 및 표 내보내기 ----
p_trackA_1 = OUT / "leaderboard_trackA_all33_overview.png"
p_trackA_2 = OUT / "leaderboard_trackA_stage1a_seed_agg.png"
trackA_rows = mb.plot_trackA_all33_dashboard(
    MODELS, p_trackA_1, p_trackA_2, kind=SNAPSHOT_KIND, seed=SNAPSHOT_SEED, regenerate=REFRESH_CACHE
)
mb.write_csv(trackA_rows, OUT / "leaderboard_trackA_all_models.csv")
display(Image(filename=str(p_trackA_1)))
display(Image(filename=str(p_trackA_2)))
print("저장:", p_trackA_1)
print("저장:", p_trackA_2)
print("저장:", OUT / "leaderboard_trackA_all_models.csv")

# 그룹 내 수렴 커버리지(높을수록 상위) -> 스텝(낮을수록 상위) 순으로 정렬한 33개 전체 모델 마크다운 순위표
head_a = "| 그룹 | 그룹 내 순위 | 모델 | 상태 | update | 수렴 커버리지(last5) | 최고 커버리지 | 수렴 스텝 | 에피소드 충돌 | 0.95 도달 upd | 말미 엔트로피 | 재생 스텝(`last`) | 발견 Gini | 경로 중복(%) |"
sep_a = "|" + "---|" * 14
body_a = []
for g in GROUPS:
    g_rows = [r for r in trackA_rows if r["group"] == g]
    for idx, r in enumerate(g_rows, 1):
        body_a.append(
            f"| `{g}` | {idx} | {r['display']} | `{r['status']}` | {r['updates']} | "
            f"{_fmt(r['last5_coverage'])} | {_fmt(r['best_coverage'])} | {_fmt(r['last5_steps'], 1)} | {_fmt(r['last5_collisions'], 1)} | "
            f"{_fmt(r['first_0.95'])} | {_fmt(r['last10_entropy'], 2)} | {_fmt(r['replay_steps'])} | "
            f"{_fmt(r['gini_discovery'], 3)} | {_fmt(r['mean_overlap_pct'], 1)} |"
        )
display(Markdown(f"**트랙 A: 전체 {len(trackA_rows)}개 학습 모델·시도 전수 비교 표 (그룹별 수렴 성능 순)**\n\n{head_a}\n{sep_a}\n" + "\n".join(body_a)))

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\leaderboard_trackA_all33_overview.png
저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\leaderboard_trackA_stage1a_seed_agg.png
저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\leaderboard_trackA_all_models.csv


Saved output:

<IPython.core.display.Markdown object>

## Cell 87 id=72trkbmd type=markdown execution=None

### 7.2 트랙 B: 공통 벤치마크 스위트 다중 지표 시각 순위표 및 교차 규모 요약

- 공통 벤치마크 스위트별로 모든 조건의 평가 시드(20개)가 채워진 `(모델, 체크포인트)` 행에 대해 **1차: 평균 성공률 내림차순**, **2차: 전 조건 평균 스텝 중앙값 오름차순**(조건별 중앙값은 실패 에피소드의 마지막 스텝을 포함하며, 성공 에피소드만의 중앙값은 6.1절 히트맵과 6.5절 표에서 따로 본다), **3차: 스텝당 충돌 오름차순**으로 순위를 매긴다.
- 첫 번째 그림(`leaderboard_trackB_visual_rank.png`)은 3개 주력 스위트(`large16_faults`, `large64_comm`, `large64_faults`)의 전체 순위를 조건별 성공률·스텝 히트맵, 평균 스텝 대 최악 조건 둔화(Regret), 스텝당 충돌 및 이동 효율로 시각화한다.
- 두 번째 그림(`leaderboard_trackB_best_vs_last_and_large4.png`)은 체크포인트 선택(`best` 대 `last`)이 실제 벤치마크 성능에 미치는 차이와, `4a base s7` 모델을 로봇 수(4·16·64대) x 지도 크기(1x1·3x3·5x5) 9개 조합에 제로샷 배치했을 때의 확장성 한계를 보여 준다.

## Cell 88 id=d8e998b7 type=code execution=29

# ---- 7.2 트랙 B: 공통 벤치마크 시각 순위표, 체크포인트 비교(best vs last), CSV·표 내보내기 ----
p_trackB_1 = OUT / "leaderboard_trackB_visual_rank.png"
p_trackB_2 = OUT / "leaderboard_trackB_best_vs_last_and_large4.png"
tables_by_suite = mb.plot_trackB_visual_leaderboards(
    MODELS, RECORDS, list(SUITES.values()), p_trackB_1, p_trackB_2, kinds=KINDS, regenerate=REFRESH_CACHE
)
display(Image(filename=str(p_trackB_1)))
display(Image(filename=str(p_trackB_2)))
print("저장:", p_trackB_1)
print("저장:", p_trackB_2)

for s in SUITES.values():
    sr = mb.suite_records(RECORDS, s, MODELS)
    rows_ = [(m.key, k) for m in MODELS if m.group == s.group for k in KINDS if any(r["model"] == m.key and r["kind"] == k for r in sr)]
    if not rows_:
        continue
    mat = mb.matrix(sr, rows_, list(s.conditions))
    table = []
    for m, k in rows_:
        row = {"model": BY_KEY[m].short, "kind": k, "key": m}
        rates, med_steps, hi_colls, travels = [], [], [], []
        for c in s.conditions:
            st_ = mat[(m, k, c)]
            row[f"{c}_success"] = f"{st_['success']}/{st_['n']}" if st_ else "-"
            row[f"{c}_steps"] = st_.get("steps_median", "-") if st_ else "-"
            row[f"{c}_hicoll"] = f"{st_['high_collision_rate']:.0%}" if st_ and "high_collision_rate" in st_ else "-"
            if st_ and st_["n"] == s.seeds:
                rates.append(st_["success_rate"])
                if st_.get("steps_median") is not None:
                    med_steps.append(float(st_["steps_median"]))
                if st_.get("high_collision_rate") is not None:
                    hi_colls.append(float(st_["high_collision_rate"]))
                if st_.get("travel_per_explored") is not None:
                    travels.append(float(st_["travel_per_explored"]))
        row["conditions_done"] = f"{len(rates)}/{len(s.conditions)}"
        full = len(rates) == len(s.conditions)
        row["mean_success_rate"] = round(float(np.mean(rates)), 3) if full else None
        row["mean_steps_median"] = round(float(np.mean(med_steps)), 1) if full and med_steps else None
        row["mean_high_coll_rate"] = round(float(np.mean(hi_colls)), 3) if full and hi_colls else None
        row["mean_travel_per_explored"] = round(float(np.mean(travels)), 3) if full and travels else None
        table.append(row)
    table.sort(key=lambda r: (
        r["mean_success_rate"] is None,
        -(r["mean_success_rate"] or 0.0),
        r["mean_steps_median"] if r["mean_steps_median"] is not None else 999.0,
        r["mean_high_coll_rate"] if r["mean_high_coll_rate"] is not None else 999.0,
    ))
    mb.write_csv(table, OUT / f"leaderboard_{s.name}.csv")
    head = "| 순위 | 모델 | 종류 | " + " | ".join(f"{c} 성공 | {c} 스텝 | {c} 고충돌" for c in s.conditions) + " | 평균 성공률 | 평균 스텝 | 평균 고충돌 | 이동/탐색셀 |"
    sep = "|" + "---|" * (7 + 3 * len(s.conditions))
    body = "\n".join(
        f"| {i + 1 if r['mean_success_rate'] is not None else '-'} | {r['model']} | `{r['kind']}` | "
        + " | ".join(f"{r[f'{c}_success']} | {r[f'{c}_steps']} | {r[f'{c}_hicoll']}" for c in s.conditions)
        + (
            f" | {r['mean_success_rate']:.1%} | {r['mean_steps_median']:.1f} | {r['mean_high_coll_rate']:.1%} | {_fmt(r['mean_travel_per_explored'], 2)} |"
            if r["mean_success_rate"] is not None
            else f" | 부분({r['conditions_done']} 조건) | - | - | - |"
        )
        for i, r in enumerate(table)
    )
    display(Markdown(f"**{s.name}** ({s.agents}대, {s.map_tiles}, 시드 {s.seeds}개)\n\n{head}\n{sep}\n{body}"))
print("저장:", sorted(p.name for p in OUT.glob("leaderboard_*.csv")))

Saved output:

<IPython.core.display.Image object>

Saved output:

<IPython.core.display.Image object>

Saved output:

저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\leaderboard_trackB_visual_rank.png
저장: C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\benchmark\leaderboard_trackB_best_vs_last_and_large4.png


Saved output:

<IPython.core.display.Markdown object>

Saved output:

<IPython.core.display.Markdown object>

Saved output:

<IPython.core.display.Markdown object>

Saved output:

저장: ['leaderboard_large16_faults.csv', 'leaderboard_large64_comm.csv', 'leaderboard_large64_faults.csv', 'leaderboard_trackA_all_models.csv']


## Cell 89 id=fe631c0e type=markdown execution=None

## 8. 해석 주의와 새 모델을 추가하는 순서

### 8.1 해석 주의

- **판정 단위는 학습 시드다**:
  - 평가 시드 20개(20000~20019)는 고정된 체크포인트 하나의 지도·출발 배치 잡음을 줄일 뿐이다.
  - 학습 시드가 하나뿐인 조건(16대 고장 조합 및 64대 `C3`·`meshlos`·`shutdown5e3`)의 순위 차이는 **탐색적(exploratory)** 관찰이다.
  - 64대 기준선 `C0`는 3개 학습 시드(`s7`, `s13`, `s29`)가 모두 평가되어 있어, 세 시드 사이의 변동 폭(스텝 중앙값 차이 약 0.1~0.5스텝)을 사전 등록 잡음 바닥(noise floor)으로 삼아 다른 조건의 효과를 판정한다.
- **학습 중 평가(4절·7.1절 트랙 A)와 공통 벤치마크(5~6절·7.2절 트랙 B)를 구분한다**:
  - 학습 중 평가는 각 모델이 **자기 학습 조건**(예: 고장·통신 제약 활성)에서 평가 시드 10007~로 잰 값이고, 공통 벤치마크는 같은 그룹의 모든 모델을 **동일한 시험 환경과 평가 시드(20000~20019)**에서 맞비교한 결과다.
- **다목적 파레토 및 저하 후회 해석(6.10~6.11절)**:
  - 명목 환경에서 이미 상한 120스텝에 도달한 모델은 고장 조건에서 추가 스텝 둔화(`dSteps`)가 0에 가깝게 나타나는 천장 효과(ceiling effect)가 있으므로, 반드시 성공률 변화(`%p SR`)와 절대 성적을 함께 확인한다.
- **팀 평균(Utilitarian)과 에이전트 공정성(Egalitarian)의 균형(4.5절)**:
  - 팀 전체 커버리지가 0.95에 도달하더라도 대각선 교착이나 초기 정지로 인해 일부 로봇이 유휴·진동 상태에 머물면 발견 지니 계수와 경로 중복률이 높아진다.
- **체크포인트 선택(`best` 대 `last`)**:
  - 16대 기준선(`16a C0 s7`)은 `best`가 성공률·스텝·충돌 모두에서 우세하다(92.5 대 85.0%, 99.0 대 104.0스텝, 스텝당 충돌 1.09 대 2.34). 64대 모델들은 학습 초기(25~50 update)에 이미 커버리지 0.95를 넘기지만 `best`는 그 시점이 아니라 학습 중 평가 커버리지가 가장 높았던 update(475, 600, 1300, 1475, 1650, 2000)에 저장된다. 64대에서 `last`는 `best`보다 평균 스텝이 -0.1~1.5스텝 빠르거나 같으며 모든 점에서 일관되게 낫지는 않다(7.2절 두 번째 그림 확인).

### 8.2 새 모델을 추가하는 순서

1. 학습을 마치고 `model/` 폴더에 보관한다(01 노트북 또는 학습 큐, 폴더 이름은 `run_naming.py` 규약 준수).
2. 2.1절을 실행해 자동 목록과 `model_catalogue.csv`에 새 모델이 잡히는지 확인한다.
3. 2.3절을 실행해 `snapshot_last_s7.png`, `pair_progress_*.png`, `pair_ppo_*.png`, `pair_episode_last_s7.png`와 `weights.json`을 준비한다(2.5절이 가중치 표를 내보낸다)(기존 02 노트북 산출물이 있으면 즉시 재활용한다).
4. 2.4절이 출력하는 카드 초안을 3절의 해당 그룹(`###`) 아래 새 마크다운 셀로 붙여 넣고 관찰 메모를 적는다.
5. 해당 그룹의 스위트를 `RUN_SUITES`에 넣고 `RUN_MISSING_BENCHMARKS = True`로 5.2절을 실행한 뒤, 끝나면 다시 `RUN_MISSING_BENCHMARKS = False`로 돌려놓는다.
6. 4절, 6절, 7절을 순서대로 실행해 학습 곡선, 파레토 프런티어, 일반화 저하 후회, 트랙 A·B 순위표를 갱신한다.

## Cell 90 id=3a416e21 type=markdown execution=None

### 8.3 집계 기준 고정과 정정 내역

#### 이 노트북이 기대는 조건·체크포인트·원시 로그·집계 정의

- **모델과 체크포인트**: 전체 33개 학습 run(체크포인트 보관 31개, 미보관·중단 2개)이며, 비교 평가와 대표 재생은 모델별 `best`·`last` 체크포인트를 쓴다. 대표 재생은 시드 7, `last`, 결정론적 `argmax`, 각 모델의 자기 학습 조건이다. 체크포인트가 있는 31개 모델을 이 설정으로 다시 재생한 결과가 `outputs/<이름>/episode_last/`의 저장된 요약과 `trajectory.csv`와 31개 모두 일치했고, 이 재생의 영상이 `assets/movie/04_benchmark_models/<모델 키>_last_seed7.mp4`이다.
- **원시 로그**: 학습 곡선은 `runs/<run>/metrics.csv`(예: `16a C0 s7`의 평가 80회, 마지막 5회 평균 커버리지 0.9514, 스텝 103.24는 원시 행과 일치), 공통 벤치마크는 `outputs/<이름>/benchmark/episodes.jsonl`(1,987개 에피소드)이다.
- **집계 정의(성공 스텝과 평균 스텝을 구분한다)**:
  - 성공률: 120스텝 안에 커버리지 0.95에 도달한 에피소드 비율.
  - `steps_success_median`: 성공한 에피소드만의 스텝 중앙값. 6.1절 히트맵과 6.5절 표가 쓴다.
  - `steps_median`: 실패 에피소드의 마지막 스텝(상한 120)을 포함한 중앙값. 7.2절 순위표의 `스텝` 열과 `평균 스텝`이 쓴다.
  - 6.10절의 평균 스텝: 실패 에피소드의 마지막 스텝을 포함한 에피소드 평균. 스텝당 충돌은 `총 충돌 / 총 스텝`이다.

#### 원시 로그 대조로 정정한 항목

| 항목 | 이전 표기 | 저장된 표·원시 로그 | 해석 |
|---|---|---|---|
| 7.2절 순위 기준 이름 | 성공 스텝 중앙값 | 실패 에피소드의 마지막 스텝을 포함한 중앙값 | 실패가 많은 모델은 스텝이 상한 120에 붙어 순위가 성공률과 같은 방향으로 움직인다. 두 지표가 독립이라고 읽으면 안 된다. |
| 6.10절 `16a C0 s7` | `best` 87.3스텝·1.71·83.8%, `last` 89.2스텝·2.09·80.0% | `best` 99.0스텝·1.09·92.5%, `last` 104.0스텝·2.34·85.0% | 기준선이 가장 낫다는 결론은 유지되고 `best`와 `last`의 차이가 더 크다. |
| 6.10절 64대 `best` 저장 시점 | update 약 400~600 | update 475, 600, 1300, 1475, 1650, 2000 | `best`가 일찍 저장된다는 설명은 6개 중 2개에만 맞는다. |
| 4.3절 엔트로피·가치 손실 | 4대(5x5) 1.1, 64대 0.5~0.6, `C1`·`C3`는 한 자릿수 이상 낮음 | 2.57, 1.56~1.99, `C1`만 약 40~50% 낮음 | 표 값과 다르던 해설을 표에 맞췄다. |
| 4.5절 지니·경로 중복 | 4대 0.10~0.25, 16대 0.14~0.30·15~22%, 64대 0.25~0.29 | 4대 0.07~0.35·47~87%, 16대 0.10~0.17·34~42%, 64대 0.16~0.19·22~26% | 공정성은 규모보다 시드·조건에 따른 변동이 크다. |
| 6.11절 | `meshlos` `R0.5` +2.0, "통계적으로 구분되지 않는다", "실증한다" | +1.5, 0.5스텝 이내 동등, 탐색적 근거 | 통계 검정을 하지 않았고 학습 시드가 하나여서 표현을 낮췄다. |

- 정정 후에도 유지되는 해석: 고장·통신 특화 학습 모델은 자기 조건에서도 명목 조건 학습 기준선보다 낫지 않고, 64대는 모든 스위트에서 성공률 100%라 스텝·충돌 차이가 작다.