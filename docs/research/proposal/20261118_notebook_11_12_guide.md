# 노트북 11·12 사용 안내 (`11_gen2_train.ipynb`, `12_gen2_simulate.ipynb`, 2026-11-18, 작업 N1)

- 계약: `docs/research/stage1_experiment_framework_plan_20261118.md` 4절(공정성), 6절(학습기), 7절(노트북). 학습기 규칙은
  `20261118_learn_module_contract.md` 8절과 `sim2d_gen2/learn/trainer.py` 머리말, 노트북 10은 `20261118_notebook_10_guide.md`.
- 두 노트북은 `scripts/gen2/build_notebook_11.py`, `build_notebook_12.py`가 결정적으로 만든다. 셀을 고칠 때는 생성 스크립트를
  고치고 다시 생성한다(`--check`로 일치 확인).
- 도구: `sim2d_gen2/nbtools/train.py`(노트북 11), `sim2d_gen2/nbtools/simulate.py`(노트북 12). 공용 도구 `common.py`와 노트북
  10의 `design.py`는 읽기·임포트만 한다.
- 링크는 측정으로 보정되지 않은 표준 모형 기반 합성 링크("실제와 비슷하게 설계한 합성 링크")다. 두 노트북 모두 0절에 고지가 있다.
- 실행 증거의 범위. 최초 작성(N1)부터 F5까지의 점검은 JSON 유효성, 정적 컴파일, 셀 점검 도구, 시험(셀 소스를 같은 순서로
  실행하는 흐름 시험 포함)이었다(9절). 2026-11-19 J1a에서 F5 이전 판의 복사본을 실제 커널에서 실행했다(11: 계획표, GPU 처리량
  측정, 실제 규모 B0 학습 시작과 커널 종료 뒤 생존. 12: 스위치를 끈 '기록 없음' 경로. `20261119_real_scale_notes.md`). F6의 자원
  점검 변경이 들어간 현재 판은 실제 커널에서 실행하지 않았다(합성 입력 시험만, 감사 X6-05, `20261119_f6_notes.md`).

## 1. 운영 규칙과 스위치

| 규칙 | 노트북 11 | 노트북 12 |
|---|---|---|
| 모든 실행 스위치 기본 `False` | `RUN_BENCH`, `START_TRAIN`, `WATCH_TRAIN`, `RUN_STOP`, `RUN_RESUME`, `SAVE_CARDS`, `SAVE_CARDS_OVERWRITE` | `RUN_PLAYBACK`, `RERUN_PLAYBACK`, `SAVE_OUTPUTS`, `SAVE_OUTPUTS_OVERWRITE` |
| 캐시 우선 | 처리량 측정 JSON, 시작 기록, 학습기 로그를 읽는다 | 같은 (에피소드 키, 모델 키)의 재생 기록이 있으면 재사용 |
| 긴 작업은 독립 프로세스 | 5절 시작 셀만 학습기를 띄운다(Windows `DETACHED_PROCESS \| CREATE_NEW_PROCESS_GROUP`) | 4절 재생은 기본 독립 프로세스 작업(`python -m sim2d_gen2.nbtools.simulate --job ...`) |
| 다른 프로젝트 GPU 학습이면 거부 | 1절·5절 점검 표, 7절 재개도 같은 점검. 소속 미확인 GPU 점유도 거부(F6, 6절) | 4절 시작 셀이 시작 직전에 같은 공용 점검(`simulate.playback_preflight`: GPU 소속, 커밋, `cpu_gate`)을 한다. 커널 재생은 모델마다 다시 점검한다. 재생도 CPU와 커밋을 쓰고 16대·지평 1,200·Arena 지도에서는 짧다는 보장이 없다(F6) |
| 시작 함수 안의 강제 | `start_runs`, `resume_run`이 통과·최신(15분 이내)·시작 수를 허락한 점검 결과가 없으면 거부 | `start_job`, `get_or_run`, `run_playback`이 같은 조건(용도 playback)으로 거부. 독립 작업(`run_job`)은 `start_job`이 작업 파일에 남긴 점검 통과 기록이 없으면 돌지 않는다. 재생 작업은 한 번에 하나 |
| 감시 셀 메모리 한도 | 기본 한 번 읽기. `WATCH_TRAIN`은 최대 갱신 횟수·최대 시간, 꼬리만 읽고 위치 기억(최근 4,000행), 매 갱신 `clear_output(wait=True)`·`plt.close` | 그림은 보인 뒤 닫는다. GIF는 pyplot에 등록하지 않는 `Figure`로 그린다 |
| 중간 상태 파일 저장 | 학습기 `state.pt`(업데이트마다), 노트북 `launches/*.json` | 모델 하나가 끝날 때마다 기록과 `job_*.progress.json` |
| 보류 집합 | 학습기가 학습·선택에서 거부(F10) | `check_split`: FROZEN 기록 없이는 거부. 노트북은 동결 기록을 만들지 않는다 |

스위치 이름은 셀 점검 도구의 규칙(`RUN_*`, `SAVE_*`, `START_*`, `WATCH_*`, `RERUN_*`, `SHOW_HELDOUT_*`)을 따랐다. 그래서 지시서의
`WATCH`, `STOP`, `RESUME`, `CARDS_OVERWRITE`는 `WATCH_TRAIN`, `RUN_STOP`, `RUN_RESUME`, `SAVE_CARDS_OVERWRITE`가 됐다(점검 도구가
`False`로 강제할 수 있게). 이 규칙 때문에 스위치가 아닌 변수에 `START_` 같은 머리를 쓰면 안 된다(점검 도구가 `False`로 바꾼다).

## 2. 노트북 11 사용 순서

1. 커널 `MA-SLAM 2D (env_2dsimul)`. 1절 실행: 판정 `정상`, GPU 점유·커밋 여유·`cpu_gate` 표 확인.
2. 2절 변수 셀: 기본은 노트북 10 출력(`ARM_SOURCE="design_10"`의 `matrix.json`), 없으면 `ARM_PRESETS`.
3. 3절 계획표: 실행기(`core`/`bc_runner`/`heuristic`/`unsupported`), 해시, 정보 등급, 예산, 예상 시간, 상태, 공정성 요약.
4. (선택) 4절 `RUN_BENCH=True`로 처리량 측정 한 번. 예산은 사용자가 정해 노트북 10에서 행렬을 새 해시로 다시 저장한다.
5. 5절 점검 셀로 시작 대상·대기·점검 표 확인 → `START_TRAIN=True`로 바꾸고 2절, 3절, 5절 순서로 실행.
6. 6절 상태 셀(한 번 읽기). 계속 보려면 `WATCH_TRAIN=True`(한도까지) 후 감시 셀.
7. 필요하면 7절 중단(`STOP_TARGET`, `STOP_CONFIRM`=실행 이름) 또는 재개(`RESUME_TARGET`).
8. 8절 카드 확인, `SAVE_CARDS=True`로 저장. 9절 실패 점검표.

### 2.1 변수 표(2절)

| 변수 | 기본값 | 뜻 |
|---|---|---|
| `ARM_SOURCE` | `"design_10"` | 노트북 10 출력 하위 폴더 이름, `matrix.json`·arm 파일 경로, 또는 `None` |
| `ARM_PRESETS` | B0, M2c-E1, M2a, M3, M7a, B0 열화 일치 | `ARM_SOURCE`가 없을 때. 프리셋 예산은 `None` |
| `ARM_LABELS`, `SEEDS` | `None` | arm 이름, 시드 선택(시드는 spec의 `train.seeds` 안에서만, F1) |
| `SPEC_OVERRIDES` | `{}` | 모든 arm에 같은 점 표기 덮어쓰기(새 해시) |
| `LEARN_OVERRIDES` | `{}` | 학습기 `learn` 구획(새 학습기 해시) |
| `MAX_PARALLEL` | 1 | 동시 학습 수 한도 |
| `DEVICE` | `"auto"` | `auto`면 `--device`를 넘기지 않는다(학습기 규칙: GPU 있으면 GPU) |
| `EXPECTED_COMMIT_GB` | `None` | 학습 한 프로세스의 예상 커밋(GB). `None`이면 3절 계획표의 `expected_commit_gb` 열: 실제 규모 9.5(J1a 실측 B0 한 프로세스 `PrivatePageCount` 9,565,274,112 바이트, 약 8.91 GiB를 올림), 스모크·작은 설정(롤아웃 관측 버퍼 0.25 GiB 미만) 3.0(추정). 실측값은 기계와 설정에 따라 다르므로 계획표의 expected_commit_gb를 바꿀 수 있다 |
| `COMMIT_RESERVE_GB` | 3.0 | 시작 뒤에도 남아야 할 커밋 예비분(커널과 다른 할당). 필요 = 새 시작의 예상 커밋 합 + 실행 중 학습의 남은 증가분 + 예비분(6절) |
| `GPU_BUSY_MIB` | 2000 | GPU 프로세스 목록이 비었을 때 이 값보다 메모리를 쓰면 막음 |
| `GPU_FOREIGN_MB_LIMIT` | 4096 | 소속 불명 GPU 프로세스가 있을 때 GPU 총 사용량에서 이 프로젝트 학습 몫을 뺀 값의 한도(MiB). 넘으면 '확인하지 못함'(소속 미확인 점유)으로 거부(6절) |
| `CHECK_CPU_GATE` | True | `scripts/cpu_gate.py` 감지(감시 프로젝트 연관만 막고 '연관 없는 파이썬'은 주의) |
| `FORCE_START_UNCHECKED` | False | 점검 중 '확인하지 못함'(GPU 질의 실패, 소속 미확인 GPU 점유, 커밋 확인 불가, `cpu_gate` 불러오기 실패)을 넘기고 시작. 시작 기록에 `forced_unchecked`와 사유가 남는다. 실제로 막힌 점검은 넘기지 않는다 |
| `ALLOW_MANIFEST_MISMATCH` | False | 7절 재개에서 저장된 실행 manifest가 지금과 달라도 재개(학습기에 `--allow-manifest-mismatch`, 시작 기록에 남음) |
| `OUT_SUBDIR` | `"train_11"` | 노트북 기록 폴더(`MA_SLAM_GEN2_OUT` 또는 `<프로젝트>/outputs/gen2` 아래) |
| `TRAIN_OUT_ROOT` | `None` | 학습기 `logs/`·`model/` 뿌리. `None`이면 `MA_SLAM_GEN2_OUT_ROOT` 또는 프로젝트 루트 |
| `BENCH` | arm None, 20결정, 로봇 None, CPU | 4절. J1a에서 16대 GPU로 한 번 쟀다(결정당 0.394초, 첫 컴파일 포함, PPO 갱신 1.75초) |
| `WATCH` | 60초 간격, 최대 30회, 30분, 로그 정지 15분, 꼬리 5줄 | 6절 |
| `STOP_TARGET`, `STOP_CONFIRM`, `RESUME_TARGET` | `None`, `""`, `None` | 7절 |

### 2.2 파일 위치

| 무엇 | 위치 |
|---|---|
| 시작 기록(pid, 생성 시각, 명령, 실행 이름) | `<OUT_DIR>/launches/<학습기 해시8>_s<시드>.json` |
| 표준 출력 | `<OUT_DIR>/launches/logs/<실행 이름>.out` |
| 학습기에 넘긴 spec | `<OUT_DIR>/specs/<arm>_<학습기 해시8>.json` |
| 처리량 측정 | `<OUT_DIR>/bench/<arm>_<해시8>_d<결정>_<장치>.json` |
| 학습기 로그·체크포인트 | `<학습기 뿌리>/logs/<실행 이름>/`, `<학습기 뿌리>/model/<실행 이름>/` |
| 모델 카드 | `<OUT_DIR>/cards/<실행 이름>.json`, `.md` |

실행 이름은 학습기와 같은 함수(`LearnConfig.run_name` → `run_naming.run_name_for`)로 노트북이 미리 만들어 `--run-name`으로
넘긴다. 끝 부분 `_<학습기 해시8>_s<시드>`로 같은 arm·시드의 기존 실행을 찾는다.

## 3. 노트북 12 사용 순서

1. 1절 실행. 2절 변수에서 `MODELS`(기준선 `R0`, `R0b`, `R1`, `R2`, `R3`, `R1+AB`와 `run:<실행 이름>`), 지도 집합, 시드, 팀 크기,
   조건, 최대 결정 수를 고른다.
2. 3절 스캔 표에서 학습 모델 이름을 확인한다(`spec.json`과 체크포인트가 있는 `model/<실행>`만).
3. 4절 상태 셀로 기록 유무 확인 → 점검 셀(`nb12-playback-check`)로 재생 예상 커밋과 GPU·커밋·CPU 점검 표 확인 →
   `RUN_PLAYBACK=True`로 재생 셀 실행(기본 독립 프로세스, 시작 직전에 같은 점검을 다시 한다). 상태 셀을 다시 실행해 진행을 본다.
4. 5~8절은 저장된 기록만 읽는다(비교 표, 장면 그림·GIF·비교 판, 진단, 저장).

### 3.1 변수 표(2절)

| 변수 | 기본값 | 뜻 |
|---|---|---|
| `MODELS` | 기준선 6개 | `run:<실행>`(선택 체크포인트), `run:<실행>:last.pt`, `ckpt:<경로>`도 가능 |
| `PLAYBACK_SET`, `UNLOCK_RECORD` | `val_v2`, `None` | `train_v2`는 학습 확인용. 보류 `test_id`, `test_family`, `test_external`, `test_arena`(Arena 산업 OOD 보조, 지도 크기가 다름)는 FROZEN 기록 필요. 동결 기록은 runbook 단계 4의 경로를 `UNLOCK_RECORD`에 직접 넣는다(spec의 `course.unlock_record`만 바꾸면 잠긴 채다, X5-04) |
| `MAP_INDEX`, `MAP_ID` | 0, `None` | 집합 안 지도(이름 순) |
| `EPISODE_SEED` | 0 | 지도·배치·그늘 난수 시드(모든 모델 같은 값) |
| `N_ROBOTS` | 16 | 팀 크기 |
| `CONDITION`, `CUSTOM_CONDITIONS` | `"nominal"`, `{}` | 열화 사다리 이름(정보 구조 I0만) |
| `MAX_DECISIONS` | 1200 | 지평 |
| `DECODER`, `TEMPERATURE` | `None` | 학습 모델 디코더 덮어쓰기(기본은 spec의 `eval.decoder`) |
| `MAX_FRAMES`, `GIF_FPS`, `SHOW_GIFS` | 60, 4, True | 정보 보유 지도 프레임 상한, GIF 속도, 화면 표시 |
| `DIAG` | 근접 2칸, 고착 창 15결정·3칸, 정보 격차 0.10, 최소 구간 3 | 진단 문턱 |
| `PLAYBACK_MODE` | `"detached"` | `kernel`은 작은 설정만. 두 방식 모두 시작 전 점검을 거친다 |
| `PLAYBACK_EXPECTED_COMMIT_GB` | `None` | 재생 한 프로세스의 예상 커밋(GB). `None`이면 추정(실측 전): 3.0 + 로봇 수 x H x W x 64바이트 + 프레임·결정별 기록. 16대·지평 1,200에서 `val_v2`(160x240) 약 3.1, Arena 가장 큰 지도(625x625) 약 3.4. 지도 크기를 모르면 625x625로 본다 |
| `COMMIT_RESERVE_GB`, `GPU_BUSY_MIB`, `GPU_FOREIGN_MB_LIMIT`, `CHECK_CPU_GATE`, `FORCE_START_UNCHECKED` | 3.0, 2000, 4096, True, False | 노트북 11과 같은 공용 점검 인자(용도 playback, 장치 cpu, 동시 재생 1개) |
| `ALLOW_MANIFEST_MISMATCH` | False | 학습 체크포인트의 실행 manifest가 지금과 다르거나, 없거나, 필수 항목이 빠져도 재생(X5-01). 작업 파일과 재생 기록 메타에 남는다. 기준선에는 영향 없음 |
| `OUT_SUBDIR`, `TRAIN_OUT_ROOT` | `"simulate_12"`, `None` | 재생 기록 `<OUT_DIR>/playback/<에피소드 키>/`, 그림 `<OUT_DIR>/figures/<에피소드 키>/` |

### 3.2 재생 기록 형식(`gen2_playback_v1`)

`<모델 키>.json`(메타: 모델, 에피소드 설정, 조건, 지도 id·가족·해시, 디코더, 정책 메타, 정보 등급, 하네스 결과 행(`run_episode`
반환값 전부: D95, 검열, 탐색률 궤적, `gen2` 요약, `link_record`), 시각화 훅 수, 짝 비교·링크 고지, 실행 시간)과
`<모델 키>.npz`(배열).

| 배열 | 형상 | 뜻 |
|---|---|---|
| `positions` | [T+1, A, 2] int16 | 결정 전 로봇 위치(x, y), 마지막은 끝 위치 |
| `goals`, `actions` | [T, A, 2] int16, [T, A] int32 | 선택 목표 전역 칸(복원 실패 -1), 정책 행동(평면 칸) |
| `active` | [T+1, A] bool | 활성 로봇 |
| `adjacency`, `rate_bps` | [T+1, A, A] | 결정 시점 전송 링크 상태(연결, 속도 bps) |
| `belief_cov` | [T+1, A] float32 | 로봇별 믿음 탐색률 |
| `coverage`, `invalid_goals`, `collisions` | [T] | 결정 뒤 팀 탐색률, 무효 목표, 충돌 |
| `n_components`, `connected_pairs`, `mean_rate_bps`, `link_down_drops`, `micro_steps` | [T] | 결정 뒤 링크 요약 |
| `distance_cells` | [T, A] float32 | 결정별 이동 거리(칸) |
| `frame_idx`, `frames` | [F], [F, H, W] uint8 | 프레임 결정 번호, 칸을 아는 로봇 수(정보 보유 지도) |
| `gt_map` | [H, W] int8 | 정답 지도(벽 -1) |

에피소드 키는 (지도, 집합, 시드, 팀 크기, 조건, 최대 결정 수, 프레임 간격, 스위트 폴더 이름)의 해시, 모델 키는 (모델 이름,
정책, 규칙, 체크포인트 SHA-256, 디코더, 온도)의 해시다. 16대·1,200결정의 기록 크기는 확인하지 못했다(설계상 수 MB).

## 4. 실행 시간(점검 도구가 스크래치 프로세스에서 잰 값, 이 컴퓨터)

| 노트북 | 실행한 셀 | 시간 | 제외한 셀 |
|---|---|---|---|
| 11 | 가벼운 셀 10개 모두 정상 | 21.0초(1절 10.3초: nvidia-smi와 cpu_gate 표본, 5절 점검 7.7초, 2·3절 약 2.6초) | `nb11-start`, `nb11-control`(학습 시작·중단·재개) |
| 12 | 가벼운 셀 11개 모두 정상(F6 이전 판. F6에서 점검 셀 `nb12-playback-check`가 더해져 가벼운 셀 12개, 점검 셀은 nvidia-smi와 `cpu_gate` 표본으로 5~15초) | 1.3초(기록이 없어 5~8절은 '기록 없음' 경로) | `nb12-playback-run`(재생 시작) |

기록이 있을 때의 5~8절 경로, 시작·감시·카드 경로는 아래 시험에서 셀 소스를 같은 순서로 실행해 확인했다(9절).
재생 시간: 3대·6결정에서 기준선 한 개 약 0.1~1.4초(numba 캐시 뒤). 16대·1,200결정은 확인하지 못했다.

## 5. 흔한 오류

| 증상 | 원인 | 고치는 방법 |
|---|---|---|
| 11의 2절 'arm 출처: 프리셋 목록' | 노트북 10 행렬이 없음 | 노트북 10에서 `SAVE_MATRIX=True`로 저장하거나 `ARM_SOURCE`에 경로 |
| 11의 5절 "학습 예산(train.total_decisions)이 None" | 예산 미정 | 4절 측정 뒤 노트북 10 `TRAIN`에 같은 값을 넣어 행렬을 다시 저장(또는 `SPEC_OVERRIDES`) |
| 11의 5절 GPU 점유 `막힘` | 다른 프로젝트 파이썬 GPU 프로세스, 또는 목록이 빈데 GPU 메모리 > `GPU_BUSY_MIB` | 그 학습이 끝난 뒤 시작. 후자는 작업 관리자로 확인 |
| 11·12·13의 GPU 점유 `확인하지 못함`(소속 미확인 점유) | 소속 불명 프로세스가 있고 이 프로젝트 학습 몫을 뺀 GPU 사용량 > `GPU_FOREIGN_MB_LIMIT` | 작업 관리자의 GPU 메모리 열로 누가 쓰는지 확인. 다른 프로젝트 학습이면 끝난 뒤 시작. 확실히 아니면 위험을 알고 `FORCE_START_UNCHECKED=True`(기록에 남음) |
| 11의 5절 커밋 여유 `막힘` | 남은 커밋 < 새 시작의 예상 커밋 합 + 실행 중 학습의 남은 증가분 + `COMMIT_RESERVE_GB` | 실행 중 학습이 끝나기를 기다리거나 작업자·커널을 줄이거나 시작 수를 줄인다. 실제 규모 학습 하나는 약 8.9 GB를 쓰므로 하나가 도는 동안 하나를 더 시작하려면 약 13.1 GB가 남아 있어야 한다 |
| 시작 셀의 "점검이 ...초 전 것이다" | 점검 셀을 실행한 뒤 15분이 지남 | 점검 셀을 다시 실행한 뒤 시작 셀을 실행 |
| 12의 4절 '재생을 시작하지 않았다(점검 실패)' | GPU 소속, 커밋, `cpu_gate`, 이미 도는 재생 작업 | 표의 이유를 고친다. 커밋이 모자라면 지평·팀 크기를 줄이거나 다른 작업이 끝나기를 기다린다 |
| 11의 5절 "대기" | 실행 중 수가 `MAX_PARALLEL`에 닿음 | 앞의 학습이 끝난 뒤 5절을 다시 실행 |
| 11의 6절 상태 `중단(비정상 종료)` | 프로세스가 기록 없이 끝남(재시작, 메모리 부족) | 표준 출력 끝 확인 뒤 7절 재개 |
| 11의 7절 "중단 확인이 실행 이름과 다르다" | `STOP_CONFIRM` 불일치(기본 거부) | 7절 표의 '실행 이름'을 그대로 복사 |
| 12의 2절 "보류 집합이다" | `test_*` 선택 | 동결 전에는 `val_v2` 또는 `train_v2` |
| 12의 3절 "실행 ...의 체크포인트가 없다" | `run:` 뒤 이름 오타 | 스캔 표 '실행' 열을 복사 |
| 12의 4절 '중단(비정상 종료)' | 재생 작업 프로세스가 끝남 | 작업 표준 출력(`job_*.out`) 확인. 끝난 모델 기록은 남아 있어 다시 실행하면 남은 모델만 돈다 |
| 12의 4절 "policy selected an action its mask forbids" | 정책이 마스크 밖 행동 | 그 모델 결과를 쓰지 말고 보고 |

## 6. 계약에서 바꾸거나 더한 것

| 항목 | 이유 |
|---|---|
| 스위치 이름(1절) | 셀 점검 도구가 스위치를 이름 규칙으로 찾아 `False`로 강제한다 |
| 노트북 12 재생을 기본 독립 프로세스 작업으로 | 운영 규칙(3) 긴 작업은 커널과 독립. 16대·1,200결정 재생은 모델당 수 분일 수 있다. 작은 설정은 `PLAYBACK_MODE="kernel"` |
| 시작 대상은 상태 `없음`인 항목만, 한도를 넘는 것은 '대기' | 중복 시작 금지와 `MAX_PARALLEL` 한도 |
| 중단 확인은 `STOP_CONFIRM` 문자열(실행 이름) | 노트북에서 입력 대화상자는 셀 점검과 맞지 않는다. 기본 빈 문자열이라 거부 |
| GPU 점검은 파이썬 계열 실행 파일만 학습 후보로 | Windows `nvidia-smi --query-compute-apps`가 탐색기·브라우저 등 그래픽 앱 21개를 돌려줘 그대로 쓰면 항상 막혔다. 파이썬인데 작업 폴더를 못 읽으면 보수적으로 '다른 프로젝트' |
| 소속 불명 GPU 프로세스는 사용량으로 판정(F6, 감사 X6-01) | 이 컴퓨터는 권한 오류 PID 1개(`[Insufficient Permissions]`)를 항상 나열하므로 "소속 불명이 있으면 거부"는 항상 거부가 된다. 그래서 (a) 이 프로젝트 학습·평가 PID와 그래픽 앱은 빼고, (b) 식별 가능한 다른 프로젝트 파이썬은 거부, (c) 소속 불명이 있고 GPU 총 사용량에서 이 프로젝트 학습 몫(표시값, 메모리 표시가 `[N/A]`면 학습 하나당 6,600 MiB: J1a 실측 2.6 GB에서 9.0 GB)을 뺀 값이 4,096 MiB를 넘으면 소속 미확인 점유로 거부한다. 유휴 상태는 약 2.5 GiB라 통과한다. '이 프로젝트 학습'은 노트북이 시작한 PID이거나 이 프로젝트 소속이면서 명령줄에 학습기 모듈이 있는 프로세스다(이 프로젝트 커널의 몫은 빼지 않는다) |
| 커밋 기본 문턱은 실측 기반(F6, 감사 X6-02) | 예전 기본 6.0 GB(실측 전)는 실제 규모 학습 한 프로세스의 실측 8.91 GiB보다 작았다 |
| `cpu_gate`의 '연관 없는 파이썬' 높은 CPU는 주의로만 | 이 컴퓨터의 다른 작업자도 잡혀 항상 막혔다. 감시 프로젝트(QuantumSelective 등) 연관 계산은 막는다 |
| 재생 규약은 `levels.protocol_config(조건)` | legacy 프로필 조건에 ACK 10초 덮어쓰기를 붙이는 함수(F1 요청). `eval_suite.py` CLI의 `make_protocol`은 이름만으로 만들어 legacy 조건(`legacy_rate100`, `legacy_loss30`)에서 ACK 시간이 다르다. 명목·RF 프로필 조건에서는 같다 |
| R0b의 하네스 이름은 `r0_cost_utility` | 프리셋 정책 이름(`r0b_cost_utility`)과 하네스·기준선 모듈 이름이 다르다 |
| 시각화 훅 계약 제안: 모듈의 `describe_visual(env, obs, info) -> {"kind": "points", "xy": [[x, y], ...]}` | 지시서는 훅 이름만 정했다. 지금 등록된 모듈에는 훅이 없어 항상 건너뛴다(기록 `visual_hooks` 0) |
| 정보 지연 진단 = 팀 전체 탐색률 - 로봇 믿음 평균 탐색률 | 메시지별 도착 시각을 기록하지 않고 저장 배열만으로 계산하기 위해 |

## 7. 사용자가 첫 실행 때 알아야 할 점

- 노트북 11 1절과 5절 점검은 각각 5~15초 걸린다(`cpu_gate`가 2초 표본을 잰다). 2절은 학습기 spec 해석 때 torch를 처음 임포트한다.
- 프리셋과 노트북 10 기본 행렬은 예산이 `None`이라 **처음에는 시작이 거부되는 것이 정상**이다. 4절 측정은 작은 설정(CPU)이며
  16대·GPU 학습 처리량과 크게 다를 수 있다.
- 학습 한 개의 커밋: J1a에서 실제 규모 B0(16대, 240x160, 롤아웃 128, CUDA) 한 프로세스가 시작 1분 뒤 약 2 GB, 첫 업데이트 뒤
  약 8.9 GB(`PrivatePageCount` 9,565,274,112 바이트)였고, GPU 메모리는 약 6.4 GB를 더 썼다(`20261119_real_scale_notes.md`). 이
  컴퓨터의 평소 커밋 여유(약 7~13 GB)에서는 실제 규모 학습 두 개를 동시에 돌리기 어렵다. 처음에는 `MAX_PARALLEL=1`로 시작한다.
  커밋 한도를 넘으면 학습이 죽는다(이전 사고). M1 등 다른 arm의 커밋은 재지 않았다.
- `DEVICE="auto"`면 GPU가 있을 때 학습기가 GPU를 쓴다. 다른 프로젝트 GPU 학습 중이면 5절이 거부한다.
- 감시 셀(`WATCH_TRAIN`)은 최대 30회·30분 뒤 멈춘다. 긴 학습은 가끔 6절 상태 셀만 다시 실행하는 쪽이 메모리에 안전하다.
- 노트북 12의 16대·1,200결정 재생 시간과 GIF 생성 시간은 확인하지 못했다. 처음에는 `MAX_DECISIONS`를 줄여 한 번 보고 늘린다.

## 7a. 시작 전 점검, 중복 시작, manifest, 예산 열(현재 동작)

- **시작 전 점검의 "확인하지 못함"은 시작 거부다**(감사 X4B-04, X6-01). GPU 질의 실패, 소속 미확인 GPU 점유(6절), 커밋 확인 불가
  (Windows 커밋 API 실패 때 물리 가용 메모리로 대체하지 않음), `cpu_gate` 불러오기 실패가 해당한다. `DEVICE="cpu"`로 GPU를 쓰지 않는 실행에서 `nvidia-smi`가 없는 것은
  실패가 아니다. 의도적으로 넘기려면 2절 `FORCE_START_UNCHECKED=True`(기본 `False`)이며 시작 기록에 `forced_unchecked`로 남는다.
  실제로 막힌 점검(GPU 점유, 커밋 부족)은 이 스위치로 넘길 수 없다.
- **같은 항목의 중복 시작 방지**(X4B-05). 시작 셀은 잠금을 잡은 뒤 최신 시작 기록, 살아 있는 pid와 생성 시각, 완료 상태를 다시
  읽어 이미 실행 중이거나 완료된 항목을 건너뛰고, 전체 실행 수 한도도 잠금 안에서 다시 센다. 시작 셀을 두 번 실행해도 한 번만 시작한다.
- **로그 꼬리 읽기 상한**(X4B-06). 줄바꿈 없이 길어지는 손상 레코드는 1 MiB(`JsonlTail(max_record_bytes=...)`)를 넘으면 버리고
  경고 수에 남긴다.
- **실행 manifest**(F2 연계). 학습기는 실행마다 `run_manifest`(지도 스위트 내용 해시, 해석된 링크 조건, 소스 파일 해시)를 저장하고,
  **지도·조건·소스가 학습 때와 다르면 재개와 평가를 거부한다(기본)**. 재개에서 넘기려면 노트북 11의 2절 `ALLOW_MANIFEST_MISMATCH=True`
  (학습기에 `--allow-manifest-mismatch`, 시작 기록에 남음). 평가 하네스는 `eval_suite.py --allow-manifest-mismatch`(노트북 13은 같은
  이름의 2절 변수). 노트북 12 재생은 **F4 이후** 2절 `ALLOW_MANIFEST_MISMATCH`(기본 `False`)로 넘긴다: 켜면 커널 재생과 독립
  프로세스 작업 모두 하네스 `policy_setup(..., allow_manifest_mismatch=True)`로 재생하고, 작업 파일과 재생 기록 메타의
  `allow_manifest_mismatch`, 하네스 차이 기록 `policy_meta.run_manifest_mismatch`에 남는다. 이미 저장된 기록은 스위치와 무관하게
  재사용되므로 다시 돌리려면 `RERUN_PLAYBACK=True`. 모델 사이 평가 조건 일치는 `run_manifest`가 아니라 `eval_condition_sha256`(F4,
  노트북 13 5절)으로 검사한다.
- **3절 계획표의 예산 열.** '예산 종류'(`ppo`, `bc_plus_ppo`, `bc_only`), '예산 계산'(`train.budget_accounting`), '실제 총 환경
  결정(BC 포함)'은 F2 `effective_decisions(spec)`의 값이고 예상 시간도 이 값으로 계산한다.
- **출력 폴더 환경변수**(`MA_SLAM_GEN2_OUT`, `MA_SLAM_GEN2_OUT_ROOT`)가 봉인 폴더(`sim2d`, `controllers`, `planners`, `safety`)나
  루트의 봉인 소스 파일 경로를 가리키면 오류다. 값은 절대 경로여야 한다: 드라이브 상대 경로(`C:AIMLAB/foo`처럼 드라이브 문자 뒤
  구분자가 빠진 값)와 상대 경로는 현재 작업 폴더에 따라 위치가 조용히 바뀌므로 거부한다(F6, 감사 X6-06).

## 8. 노트북 13과의 연결

- 13은 같은 `MODELS` 표기(기준선 이름, `run:<실행>`)와 노트북 11의 카드(`<OUT_DIR>/cards/`)를 쓸 수 있다.
- 노트북 12의 결과는 단일 에피소드 동작 확인이며 결과표에 쓰지 않는다.

## 9. 점검과 확인하지 못한 것

시험(`tests/gen2/`): `test_nbtools_train.py`(20), `test_nbtools_simulate.py`(11), `test_notebook_11.py`(7), `test_notebook_12.py`(8).
학습은 시작하지 않았다. 시작·상태·잠금·꼬리 읽기·중단은 몇 줄 로그를 쓰고 끝나는 가짜 학습 스크립트로, 학습 모델 재생은 무작위
초기화 정책으로 만든 학습기 형식 체크포인트로 점검했다. 기록기가 에피소드 결과를 바꾸지 않음(하네스만으로 돌린 결과와 같음),
같은 시드에서 지도·배치·t=0 링크 상태가 모델 사이에서 같음, 노트북 셀 소스를 순서대로 실행한 흐름(11: 가짜 학습기 시작 →
완료 상태 → 카드 저장 → 재시작 대상 없음, 12: 3대·6결정 커널 재생 → 표·그림·GIF·진단·저장, 그림 누적 없음)을 시험한다.

F6에서 `test_f6_resource_checks.py`(19)가 더해졌다: 이 컴퓨터의 유휴 GPU 목록과 이 프로젝트 학습이 도는 상태는 통과, 감사 재현
(소속 불명 + GPU 9,000 MiB)은 거부, 커밋 재현(실행 중 1, 한도 2, 시작 1, 여유 8.7 GiB)은 거부·13 GiB는 허용, 재생·학습·평가 시작
함수가 점검 없이 호출되면 거부, 출력 위치 환경변수의 드라이브 상대 경로 거부.

확인하지 못한 것(최초 작성 범위와 지금 상태):
- Jupyter 커널 실행: J1a에서 F5 이전 판 복사본으로 일부 확인(머리말 참고). F6 판의 실행과 그림·GIF의 시각적 모양은 확인하지 못함.
- 실제 학습기를 노트북 시작 셀로 띄운 경우: J1a에서 B0(16대, CUDA)를 복사본의 시작 셀로 띄웠고 커널 종료 뒤에도 돌았다. `bc_runner`는 띄워 보지 않았다.
- `--device cuda` 학습의 GPU 메모리(약 6.4 GB)와 커밋(약 8.9 GB), 16대 처리량: J1a 실측(B0만). M1 등 다른 arm은 확인하지 못함.
- 16대·1,200결정 재생 시간, 기록 크기, GIF 시간, 재생의 실제 커밋: 확인하지 못함(재생 예상 커밋은 추정).
- 노트북 12 재생 시작의 GPU·커밋·CPU 점검: F6에서 넣었다(합성 입력 시험만).
- `describe_visual` 훅을 가진 모듈에서의 오버레이 그림(훅을 가진 모듈이 아직 없다).
