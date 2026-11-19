# J1a: 실제 규모(16대, GPU) 실행 시작과 노트북 실제 Jupyter 점검 (2026-11-19)

- 범위: "시작과 점검". 노트북 10~13 복사본을 실제 커널에서 실행, 기준선 G0 평가 시작, 파일럿 학습 시작. 긴 작업은 끝나기를 기다리지 않았다.
- 실행 방법: 저장소 노트북(`notebooks/1x_*.ipynb`)은 실행하지도, 출력을 저장하지도 않았다. `outputs/gen2/real_scale_20261119/nb_exec/`에
  복사본을 만들어 `nbclient`(0.11.0, 커널 `env_2dsimul`, ipykernel 6.29.5, jupyter_client 7.4.9)로 실행했다. 스위치·변수 변경은 복사본의
  최상위 대입문 문자열 치환이다(도구 `nb_exec/tools/exec_copy.py`, 치환 줄에 `[J1a copy substitution] was: <원래 값>` 주석).
  실행된 복사본(출력 포함)과 셀별 요약(`*.summary.json`: 셀 번호, 태그, 초, 오류)은 그 폴더에 남겼다.
- 모든 복사본은 `MA_SLAM_GEN2_OUT=C:/AIMLAB/projects/MA-SLAM-Goal-Selection/outputs/gen2/real_scale_20261119`로 실행했다(노트북 출력이
  이 폴더 아래에만 생김). 파일럿 학습기 출력 뿌리는 `TRAIN_OUT_ROOT=.../real_scale_20261119/learn_pilot`(프로젝트 루트 `logs/`·`model/`와 분리).
- 링크는 측정으로 보정되지 않은 합성 링크다. 아래 수치는 동작·처리량 확인이며 성능 비교가 아니다.

## 1. 노트북별 실제 커널 실행 결과

| 복사본(`nb_exec/`) | 바꾼 변수 | 코드 셀 | 오류 셀 | 소요(초) | 확인한 것 |
|---|---|---|---|---|---|
| `nb10_a_switches_off` | 없음 | 20 | 0 | 10.9 | 전체 셀 순서 실행, 공정성 `통과` |
| `nb10_b_preview_save` | `RUN_BASELINE_PREVIEW=True`, `SAVE_MATRIX=True`, `OUT_SUBDIR="design_real_scale"` | 20 | 0 | 21.4 | 기준선 미리보기 5종(8대, 40결정, 마스크 위반 0), 행렬 arm 17개 공정성 `통과(오류 0, 경고 0)`, `design_real_scale/`에 `matrix.json`, arm spec 17개, `PREREG_DRAFT.md`, `fairness_report.json` 저장 |
| `nb11_a_switches_off` | 파일럿 설정(아래 4절), `MAX_PARALLEL=2` | 12 | 0 | 21.3 | 계획표: 두 arm 모두 20,000 요청, 실제 20,096결정, 157업데이트, 예산 종류 `ppo`, 공정성 `통과`. 5절 점검이 커밋 부족(9.1 < 12.0 GB)으로 `막힘`을 올바르게 표시 |
| `nb11_b_bench_cuda` | 위 + `RUN_BENCH=True`(`BENCH` 장치 `cuda`, 20결정, 16대) | 12 | 0 | 44.4 | GPU 처리량 측정: 결정당 0.394초(20결정, 첫 컴파일 포함), PPO 갱신 1.75초, 정책 추론 0.043초/결정, 파라미터 746,210. 저장 `train_pilot/bench/b0_nominal_a74bd5df_d20_cuda.json` |
| `nb11_c_start_b0` | 위 + `MAX_PARALLEL=1`, `START_TRAIN=True` | 12 | 0 | 20.6 | B0 시작(4절) |
| `nb12_a_switches_off` | `OUT_SUBDIR="simulate_check"` | 12 | 0 | 2.8 | 저장된 기록 없음 경로: "재생하지 않았다", "기록이 없는 모델(4절에서 재생)", "그릴 재생 기록이 없다", "진단할 기록이 없다" |
| `nb13_a_switches_off` | 기준선 7개, `TRAINED=[]`, `OUT_SUBDIR="benchmark_g0"`, `CONDITIONS=["nominal"]` | 18 | 0 | 21.6 | 결과 없음 경로: "결과가 없다(4절에서...)", "짝 비교가 없다", "판정할 비교가 없다". 계획 210에피소드 |
| `nb13_b_start_eval_g0` | 위 + `MAX_MAPS=10`, `START_EVAL=True` | 18 | 0 | 21.7 | 시작했으나 **커널 종료와 함께 실행기가 죽음**(2절) |
| `nb13_c_start_eval_g0_retry` | 같음(수정 뒤) | 18 | 0 | 17.6 | 실행기 pid 14584가 커널 종료 뒤에도 생존, 에피소드 진행 |
| `nb13_d_stop_request` | 위 + `RUN_STOP_EVAL=True` | 18 | 0 | 18.6 | `results/STOP` 기록, 실행기가 단위 1개(R0 nominal 10장)를 끝내고 `STOPPED`로 종료 |
| `nb13_e_start_eval_g0_3cond` | `CONDITIONS=["nominal", "cluttered", "legacy_rate100"]`, `MAX_MAPS=10`, `START_EVAL=True` | 18 | 0 | 20.5 | 끝난 단위 1개 재사용, 남은 20단위 시작(pid 91672) |

- 노트북 10의 행렬 `stage1`에는 M1 단독 arm(`m1_nodes`)이 없다(M1은 `m1_m2a_nodes_guided`, `combo_m1_m2a_m3`로만 들어감). 그래서
  노트북 11 파일럿은 `ARM_SOURCE=None`, `ARM_PRESETS=["b0_nominal", "m1_nodes"]`(프리셋 목록)로 실행했다.
- 노트북 11의 처리량 측정 셀은 계획표 셀(3절)보다 뒤에 있어 같은 실행에서는 계획표의 '예상 시간'이 `미정`으로 남는다(다시 실행하면 측정값을 읽는다). 동작상 문제는 아니다.

## 2. 변경 목록

| 파일 | 줄 | 이유 |
|---|---|---|
| `sim2d_gen2/nbtools/train.py` | 295~337(`_WIN_LAUNCHER`, `_launch_orphan_windows` 신설, `launch_detached`의 Windows 분기) | 커널 종료·재시작 때 독립 프로세스(학습, 평가, 재생)가 함께 죽는 버그 수정(아래) |
| `tests/gen2/test_nbtools_train.py` | `test_launch_detached_is_not_a_child_of_the_caller`(신설, 기존 `test_launch_detached_survives_and_logs` 다음) | 회귀 시험: Windows에서 작업 pid가 호출자의 자식 목록(재귀)에 없고 로그가 쓰이며 `stop_process`로 끝낼 수 있음 |

생성기(`scripts/gen2/build_notebook_1x.py`)와 노트북은 고치지 않았다(생성기 10~13 `--check` 모두 일치: 42, 32, 32, 48셀). 봉인 소스와
`sim2d_gen2/`의 환경·링크·전송·기준선·학습기·모듈·`experiment/`, 기존 `scripts/*`, 노트북 01~09는 고치지 않았다(09:00 이후 수정된 파일을
`find -newermt` 로 확인: 대상 범위에서 `sim2d_gen2/nbtools/train.py` 하나뿐). `nbtools`는 `experiment/manifest.py`의 `SOURCE_FILES`와
`EVAL_CONDITION_SOURCE_FILES`에 없으므로(grep 0건) 이 수정은 학습 `run_manifest`와 `eval_condition_sha256`을 바꾸지 않는다. 수정은 B0
학습 시작(09:33) 전인 09:31에 했다.

### 2.1 커널 종료 때 독립 프로세스가 죽는 버그(가장 중요한 발견)

- **증상(재현 1, 실제 평가):** `nb13_b_start_eval_g0`에서 시작 셀이 `시작함 pid 62796`을 보였으나, nbclient가 실행을 마치고 커널을 닫은
  직후 pid 62796이 사라졌다. 표준 출력 `plans/07163adf4dcd.out`은 0바이트(파이썬 오류 출력도 없음), 진행 파일은 `RUNNING`, 잠금 파일은
  죽은 pid로 남았다. 같은 계획을 커널 없이 `run_benchmark.py --dry-run`으로 돌리면 정상(종료 코드 0)이었다.
- **재현 2(최소 재현, 프로젝트 부작용 없음):** 커널 셀에서 `nbt.launch_detached([python, -c, "time.sleep(30)"])` → 셀 안에서 3초 뒤
  `alive True` → nbclient가 커널을 닫은 2초 뒤 `alive False`. 같은 호출을 일반 파이썬(커널 아님)에서 하면 살아 있다. 커널 프로세스는
  Job 객체 안에 있지 않았다(`IsProcessInJob` False). 기록: `nb_exec/probe/`(`child_k.out` 등).
- **원인:** ipykernel 6.29.5 `kernelbase.py`의 `_at_shutdown` → `_progressively_terminate_all_children`이 커널 종료(재시작 포함) 때
  `psutil.Process().children(recursive=True)`에 SIGTERM, 이어 SIGKILL을 보낸다. `_process_children`은 POSIX에서는 같은 프로세스 그룹만
  고르지만 **Windows(`os.name == "nt"`)에서는 모든 자식을 그대로 돌려준다.** `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`로 띄워도
  부모 pid가 커널이므로 자식 목록에 잡혀 죽는다. 따라서 사용자가 VS Code나 Jupyter에서 커널을 닫거나 다시 시작하면 노트북 11의 학습,
  노트북 13의 평가, 노트북 12의 재생 작업이 함께 끝난다(노트북과 안내서의 "커널을 닫아도 계속된다"는 설명과 반대). 기존 시험은 커널
  밖에서 `launch_detached`를 불러 이 경로를 잡지 못했다.
- **수정:** Windows에서는 `launch_detached`가 짧은 중간 실행기(`python -I -c _WIN_LAUNCHER`)를 `subprocess.run`으로 띄운다. 중간 실행기는
  실제 작업을 기존과 같은 플래그(`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`, 같은 cwd, env, 로그 파일, stdin DEVNULL, close_fds)로
  띄우고 pid를 출력한 뒤 바로 끝난다. 작업의 부모 pid는 사라진 중간 실행기를 가리키므로 커널의 자식 목록에서 빠진다. 반환값
  `{"pid", "create_time"}`은 실제 작업의 값이다. 중간 실행기 실패나 출력 해석 실패는 `NotebookToolError`. POSIX 경로는 그대로
  (`start_new_session=True`, ipykernel이 같은 그룹만 죽이므로 해당 없음).
- **같은 경로를 쓰는지:** `launch_detached` 호출부는 `train.start_runs`(노트북 11 시작 셀, 1071행), `train.resume_run`(노트북 11 재개,
  1445행), `benchmark.start_eval`(노트북 13 시작 셀, 700행), `simulate`의 독립 재생 작업(노트북 12, 571행) 네 곳이며 모두 이 함수를
  거친다(grep). `subprocess.Popen`을 직접 쓰는 다른 시작 경로는 `nbtools`에 없다.
- **수정 전후 시험:**
  - 수정 전: 재현 1, 2(위). 기존 시험은 통과하고 있었다(커널 밖 경로).
  - 수정 뒤 최소 재현: 커널 셀 안에서 작업 pid의 부모는 중간 실행기(pid 45964, 이미 종료), 커널 자식 목록 `[]`, 커널 종료 뒤 1, 4, 14초에
    모두 `alive True`.
  - 수정 뒤 실제: `nb13_c_start_eval_g0_retry`(pid 14584), `nb11_c_start_b0`(pid 67804), `nb13_e_start_eval_g0_3cond`(pid 91672)이 모두
    커널 종료 뒤 계속 돌았다. 앞서 죽은 실행(pid 62796)의 남은 잠금은 재시작 때 문제 없이 넘어갔다.
  - 시험: `test_nbtools_train.py`, `test_f3_train.py`, `test_f3_benchmark.py`, `test_nbtools_simulate.py`, `test_f3_linkage.py` 한 번,
    **81 passed**(15.1초, 새 시험 포함). 전체 `tests/gen2`는 다시 돌리지 않았다(7절).

## 3. 기준선 G0 평가 시작 정보

| 항목 | 값 |
|---|---|
| 경로 | 노트북 13 복사본 4절 시작 셀(`nb13_e_start_eval_g0_3cond.ipynb`) |
| 실행기 | pid **91672**, 명령 `python scripts/gen2/run_benchmark.py --plan .../benchmark_g0/plans/f79b17c1483c.json`, 시작 09:36 |
| 출력 | `outputs/gen2/real_scale_20261119/benchmark_g0/`(계획 `plans/f79b17c1483c.json`, 표준 출력 `.out`, 진행 `.progress.json`, 결과 `results/units/`) |
| 모델 | R0 `r0_nearest`, R0b `r0_cost_utility`, R0b-norm `r0_cost_utility_norm`, R1 `r1_local_window`, R2 `r2_distance_advantage`, R3 `r3_voronoi`, R1+AB(`r1_local_window`, 규칙 ab) |
| 조건 | `nominal`, `cluttered`, `legacy_rate100` |
| 지도·팀·지평 | `val_v2` 앞 10장(`MAX_MAPS=10`), 16대, 배치 random, 지평 1,200, 지도당 시드 1(시드 0) |
| 단위·에피소드 | 21단위(평가 가능 21), 210에피소드. 앞 계획(07163adf4dcd)에서 끝난 R0 nominal 단위 1개(10에피소드) 재사용, 남은 200 |
| 평가 워커 | 1개(실행기는 결과 폴더당 하나, `run.lock`) |
| 초기 소요 | R0 nominal 10에피소드: 에피소드당 10.9~20.8초(평균 약 17초), 단위 약 2분 50초. R0b nominal 첫 9에피소드 13.1~20.4초. 모두 D95 47~84결정에서 95% 도달(검열 없음) |
| 추정 | 남은 200에피소드 x 약 17초 = 약 57분. 열화 조건(`cluttered`, `legacy_rate100`)과 R2·R3의 에피소드 시간은 아직 재지 못했으므로 **약 1~2시간(10:40~11:40 종료)**으로 본다. 3시간을 넘지 않을 것으로 보아 지도 10장으로 정했다 |
| 지도 수를 줄인 이유 | 처음 계획(30장 nominal, 210에피소드)을 세웠을 때는 처리량이 미정이었고, B0 학습 에피소드가 지평 1,200까지 약 4분이 걸릴 수 있다는 지시서 기준으로 3시간을 넘을 수 있다고 보아 10장으로 시작했다. 기준선은 실제로 50~80결정에 끝나 빨랐으므로, 지도를 늘리는 대신 조건 2개를 더했다. 30장 x 3조건(630에피소드)은 약 3시간 이상으로 추정되어 하지 않았다 |
| 실행 이력 | 07163adf4dcd(nominal 10장): pid 62796은 커널 종료로 죽음(2.1절), pid 14584로 다시 시작해 R0 단위 1개 완료 뒤 `RUN_STOP_EVAL`로 멈춤(조건을 늘린 계획으로 바꾸기 위해) |

## 4. 파일럿 학습 시작 정보

### 4.1 설정(두 arm 공통, 방법만 다름)

노트북 11 복사본 2절 치환 값: `ARM_SOURCE=None`, `ARM_PRESETS=["b0_nominal", "m1_nodes"]`, `SEEDS=[7]`,
`SPEC_OVERRIDES={"train.total_decisions": 20000, "train.eval_interval": 40}`, `LEARN_OVERRIDES={"select_max_maps": 3}`, `DEVICE="cuda"`,
`OUT_SUBDIR="train_pilot"`, `TRAIN_OUT_ROOT=r".../real_scale_20261119/learn_pilot"`, `BENCH={"arm": None, "decisions": 20, "robots": None, "device": "cuda"}`.
명령 틀: `outputs/gen2/real_scale_20261119/nb_exec/tools/nb11_cmd.sh`.

| arm | spec 해시(P) | 학습기 해시 | 요청 | 실제 결정(`effective_decisions`) | 업데이트 | 선택 규칙 | 공정성 |
|---|---|---|---|---|---|---|---|
| b0_nominal | 16f2fa579775 | a74bd5df | 20,000 | 20,096 | 157(롤아웃 128) | `best_val_d95_rmst`, `val_v2` | 통과(arm 묶음) |
| m1_nodes | 31e34368463b | 7f2c7ff7 | 20,000 | 20,096 | 157(롤아웃 128) | 같음 | 통과(arm 묶음) |

- 선택 평가 설정과 이유: `train.eval_interval=40`(업데이트 40, 80, 120, 157에서 4회), `learn.select_max_maps=3`(`val_v2` 앞 3장), 지도당 시드
  1, 지평 1,200. 학습 안 된 정책이 지평까지 가면 에피소드당 약 4분(1,200결정 x 약 0.2~0.3초)이므로 arm 하나에 4회 x 3장 x 4분 = 최대 약
  48분, 동시 실행 감속을 1.5배로 보아도 약 72분이라 2시간을 넘지 않는다. 지도 2장은 선택 신호가 너무 거칠고, 간격을 25(기본, 7회)로 두면
  최대 84분 x 감속으로 2시간에 가까워 40을 골랐다. 사전 고정이며 두 arm이 같다(`train.eval_interval`은 spec 필드라 두 arm의 해시에 같이 들어감).

### 4.2 B0 (돌고 있음)

| 항목 | 값 |
|---|---|
| pid | **67804**(학습기 `python -m sim2d_gen2.learn.run --spec ... --device cuda`, 시작 09:33:10) |
| 실행 이름 | `20261119_093310_240x160_16agents_gen2_b0_nominal_a74bd5df_s7` |
| 표준 출력 | `outputs/gen2/real_scale_20261119/train_pilot/launches/logs/<실행 이름>.out` |
| 학습기 로그 | `outputs/gen2/real_scale_20261119/learn_pilot/logs/<실행 이름>/`(`train.log`, `metrics.jsonl`, `status.json`, `capacity.json`, `run_manifest.json`) |
| 체크포인트 | `outputs/gen2/real_scale_20261119/learn_pilot/model/<실행 이름>/state.pt`(업데이트마다 갱신 확인, 약 9.4 MB). 선택 체크포인트는 업데이트 40의 선택 평가 뒤에 생긴다 |
| 처리량 | 업데이트 1~6: 업데이트당 40.3~59.2초, 2.16~3.17결정/초(평균 약 2.8). `capacity.json` 6업데이트: 결정당 0.353초(환경 0.311, 정책 0.035), PPO 갱신 1회 약 3.1초 |
| 단독 측정 대비 | 의장 단독 측정(결정당 0.242초, 환경 0.202초, 3.7결정/초) 대비 환경 단계가 약 1.5배 느리다. 같은 시간에 평가 실행기(CPU 1코어)와 X5 시험(CPU), 다른 사용자 파이썬(pid 80656, 1코어)이 돌았다. 두 학습 동시 실행의 저하는 재지 못했다(M1 미시작) |
| GPU 메모리 | 전체 사용 2.6 GB → 9.0 GB(이 학습 약 6.4 GB) |
| 커밋 | 시작 1분 뒤 2.07 GB, 첫 업데이트 뒤 **8.86 GB**, 그 뒤 8.93 GB(거의 평탄). 롤아웃 버퍼(2,048 로봇 결정 x 관측 [5, 160, 240] float32 ≈ 1.6 GB)와 CUDA 쪽 예약이 큰 몫으로 보인다(분해는 확인하지 못함) |
| 로그 형식 | `metrics.jsonl` train 행 키: `update`, `total_updates`, `episode_count`, `reward`, `coverage`, `new_free`, `invalid_goals`, `collisions`, `env_decisions`, `env_decisions_total`, `update_seconds`, `decisions_per_s`, `mask_reverts`, `conditions`, `policy_loss`, `value_loss`, `entropy`, `approx_kl`, `clip_frac`, `entropy_coef`, `lr`, `active_frac`, `minibatches`, `epochs_run`. NaN 0건. 학습 조건 표본이 두 프로필 x 두 규약에서 뽑힘 |
| 10분 이상 정상 | 예(4.4절) |
| 추정 완료 | 157업데이트 x 약 42초 = 약 1.8시간 + 선택 평가 4회(최대 약 48분) → **약 12:00~12:30** |

### 4.3 M1 (시작하지 않음)

- 이유: B0 학습 하나가 커밋 약 8.9 GB를 쓰고, B0 시작 뒤 남은 커밋이 5.6~6.3 GB였다. M1을 띄우면 커밋 한도를 넘어 두 학습이 함께 죽을 수
  있어 규칙(a)에 따라 시작하지 않았다. 의장 결정(Q1): **G0 평가(pid 91672)가 끝나 커밋 여유가 12 GB 이상이면 의장이 노트북 11 시작 셀
  경로로 시작한다.** 자동 대기 실행기는 만들지 않았다. M1 한 프로세스의 커밋은 측정 전에는 모른다(B0보다 작을 수도 있다).
- **공정성 조건:** M1은 B0와 같은 복사본 설정으로 시작해야 한다. 총 `train.total_decisions=20000`(실제 20,096, 157업데이트), 시드 7,
  `train.eval_interval=40`, `learn.select_max_maps=3`, 선택 규칙 `best_val_d95_rmst`(`val_v2`), 장치 cuda, 같은 `TRAIN_OUT_ROOT`. 아래 명령은
  `nb11_cmd.sh`의 같은 치환을 쓰므로 계획표의 학습기 해시가 `7f2c7ff7`, 실제 결정 20,096, 업데이트 157이어야 한다(다르면 시작하지 않는다).
- 시작 전 점검(PowerShell): 
  ```powershell
  $c=(Get-Counter '\Memory\Committed Bytes','\Memory\Commit Limit').CounterSamples
  "commit free {0:N2} GB" -f (($c[1].CookedValue-$c[0].CookedValue)/1GB)     # 12 GB 이상일 때만 시작
  nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv   # 다른 프로젝트 파이썬 GPU 학습 없음
  Get-Content C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\gen2\real_scale_20261119\benchmark_g0\plans\f79b17c1483c.progress.json  # G0 끝(state)
  ```
- 시작 명령(Git Bash, 프로젝트 루트에서, 먼저 점검만):
  ```bash
  DEST=nb11_f_check_m1 bash outputs/gen2/real_scale_20261119/nb_exec/tools/nb11_cmd.sh --set MAX_PARALLEL=2
  # 5절 표에서 시작 대상이 m1_nodes/s7 하나이고(B0는 실행 중이라 제외) '시작 가능'이면:
  DEST=nb11_g_start_m1 bash outputs/gen2/real_scale_20261119/nb_exec/tools/nb11_cmd.sh --set MAX_PARALLEL=2 --set START_TRAIN=True
  ```
  결과 확인: `python outputs/gen2/real_scale_20261119/nb_exec/tools/show_cells.py outputs/gen2/real_scale_20261119/nb_exec/nb11_g_start_m1.ipynb 9,15,16,19`
  (`PYTHONIOENCODING=utf-8`, env_2dsimul 파이썬). 시작 뒤 M1 `metrics.jsonl`에 모듈 통계 `frontier_nodes.*`가 있는지 확인한다(확인하지 못함).

### 4.4 B0 10분 점검

- 09:43:30(시작 뒤 10분 20초): 업데이트 14/157 완료, `status.json` `RUNNING`, NaN·inf 0건, `state.pt`가 09:43:04에 갱신(업데이트마다),
  업데이트당 26.0~59.2초(14회 평균 약 42초). 커밋 9.03 GB(첫 업데이트 뒤 8.86 GB에서 약 0.17 GB 증가, 천천히 늘어남. 지도별 환경
  캐시 최대 4개로 추정, 확인하지 못함). 남은 커밋 7.0 GB.
- 선택 평가는 업데이트 40에서 처음 돈다(약 10:00~10:10 예상). 이 보고 시점에는 시작 전이다.
- 갱신한 완료 추정: 157 x 약 42초 = 약 1.8시간 + 선택 평가 최대 약 48분 → **약 12:00~12:30**.
- G0 평가 진행(09:43): 단위 3개 완료(R0, R0b, R0b-norm nominal), 에피소드 29/210(이번 실행 19), 에피소드당 13~21초, 모두 검열 없음.

## 5. 시작 시점의 `run_manifest` 소스 해시

- B0 `run_manifest_sha256` = `a17415a9721e1ec30bd4f7d1d184c85905efaf6da7b5484781aca6bbc778f076`(`status.json`과 `run_manifest.json`).
  소스 해시 `hashed.source.files_sha256` = `1eb6362048cdd7f6623168fbff33faf50f1bef2123ac0d42c47a5fb2dce88e8a`(44개 파일), 지도 스위트
  `assets/map/scale_suite_v2_20261118`(`project_default`), `levels_table_sha256` = `2bf142a3...4ea578`.
- **이 시점 이후 `SOURCE_FILES`(봉인 소스, gen2 링크·전송·환경·지도·기준선·지표, eval_suite, 학습기·모듈)가 바뀌면 B0 체크포인트의 재개와
  평가가 기본 거부된다.** 의도적으로 허용하려면 재개는 `--allow-manifest-mismatch`(노트북 11 `ALLOW_MANIFEST_MISMATCH=True`), eval_suite
  체크포인트 평가는 `--allow-manifest-mismatch` 또는 `MA_SLAM_GEN2_ALLOW_MANIFEST_MISMATCH=1`이 필요하며 결과표에 표시된다. M1을 나중에
  시작할 때도 같은 소스여야 두 arm의 비교가 같은 코드 기준이 된다(시작 시 M1의 `run_manifest_sha256`이 B0와 같은지 확인한다. 학습 링크
  분포가 같으므로 같아야 한다고 보지만 확인하지 못함).

## 6. 발견한 문제와 요청

1. (수정함) 2.1절 커널 종료 시 독립 프로세스 종료. 안내서 11_12·13과 runbook의 "커널을 닫아도 계속된다"는 이 수정 뒤에야 맞다. X5 감사에
   이 변경의 검토를 요청한다.
2. (요청, 경미) `nbtools.common.check_output_location`이 `MA_SLAM_GEN2_OUT=C:AIMLAB...`처럼 드라이브 상대 경로(셸이 역슬래시를 먹은 값)를
   받아 노트북 폴더 아래 경로로 해석했다(내 셸 실수로 발견, 쓰기 전에 고쳐 파일은 생기지 않음). 환경변수 경로가 절대 경로가 아니면
   거부하는 쪽을 제안한다.
3. (요청, 경미) `cpu_gate` 표가 이 프로젝트의 평가 실행기(`run_benchmark.py`)와 학습기(`sim2d_gen2.learn.run`)를 "unassociated python"으로
   표시한다(주의 등급이라 시작을 막지는 않음). 프로젝트 소속 판정에 명령줄 경로를 쓰는지 확인 요청.
4. (요청, 경미) 실행기가 커널 종료 같은 외부 종료로 죽으면 진행 파일이 `RUNNING`, 잠금이 죽은 pid로 남는다. 노트북 13 상태 셀은 이를
   `시작 대기`로 보였다. 다시 시작은 문제없었으나, 상태 셀이 "중단(비정상 종료)"을 보이게 하면 좋다.
5. (정보) 노트북 10 행렬 `stage1`에 M1 단독 arm이 없다. M1 단독 비교가 계획이면 행렬 요인에 넣어야 한다.
6. (정보) 16대 B0 학습 한 개의 커밋이 약 8.9 GB다. 이 컴퓨터의 평소 커밋(약 70~73 GB / 한도 83~86 GB)에서는 **동시 학습 2개가 어렵다.**
   `MIN_COMMIT_FREE_GB=6.0`(노트북 11 기본)은 실측보다 작다. 학습 하나당 9 GB 이상으로 올리는 것을 제안한다.

## 6a. 의장이 이후 확인할 상태 읽기 명령

```bash
R=/c/AIMLAB/projects/MA-SLAM-Goal-Selection/outputs/gen2/real_scale_20261119
cat $R/learn_pilot/logs/20261119_093310_240x160_16agents_gen2_b0_nominal_a74bd5df_s7/status.json   # B0 상태·업데이트
tail -n 3 $R/learn_pilot/logs/20261119_093310_240x160_16agents_gen2_b0_nominal_a74bd5df_s7/train.log
grep '"mode": "eval"' $R/learn_pilot/logs/20261119_093310_240x160_16agents_gen2_b0_nominal_a74bd5df_s7/metrics.jsonl  # 선택 평가
cat $R/benchmark_g0/plans/f79b17c1483c.progress.json; tail -n 3 $R/benchmark_g0/plans/f79b17c1483c.out   # G0 진행
```
노트북 경로로 보려면 상태 셀만 도는 복사본(새 커널, 커밋 여유 확인 뒤): `DEST=nb11_status bash .../nb11_cmd.sh --set MAX_PARALLEL=2`(6절),
`DEST=nb13_status bash .../nb13_cmd.sh --set 'CONDITIONS=["nominal", "cluttered", "legacy_rate100"]' --set MAX_MAPS=10`(4절 상태, 5~12절 결과).

## 7. 확인하지 못한 것

- **노트북 11 감시 셀(`WATCH_TRAIN`) 실제 커널 점검: 확인하지 못함(커밋 여유 부족, G0 평가 종료 후 의장이 수행 예정).** 실행 명령:
  ```bash
  DEST=nb11_h_watch bash outputs/gen2/real_scale_20261119/nb_exec/tools/nb11_cmd.sh --set MAX_PARALLEL=2 --set WATCH_TRAIN=True \
    --set 'WATCH={"refresh_s": 30, "max_refresh": 4, "max_minutes": 5, "stall_minutes": 15, "tail_lines": 5}'
  ```
  커널 메모리는 실행 중 다른 창에서 `Get-CimInstance Win32_Process -Filter "Name like 'python%'" | ? CommandLine -match 'ipykernel' | select ProcessId,PrivatePageCount`
  를 30초마다 기록해 갱신 사이에 늘지 않는지 본다. 결과는 `show_cells.py ... nb11_h_watch.ipynb 19,20`.
- M1 학습 시작, M1 처리량·GPU 메모리·커밋, 두 학습 동시 실행 시 처리량 저하, M1의 `frontier_nodes.*` 통계 키.
- B0 선택 평가(업데이트 40, 약 10:05 예상)와 선택 체크포인트 쓰기. 이 보고 시점에는 아직 업데이트 40에 닿지 않았다.
- 열화 조건(`cluttered`, `legacy_rate100`)과 R2·R3·R1+AB의 에피소드 시간(G0 추정의 불확실성).
- 전체 `tests/gen2` 재실행(관련 5개 파일 81개만 실행). 노트북 1x 시험(`test_notebook_1x` 등)은 다시 돌리지 않았다(생성기 `--check`만).
- 학습 커밋 8.9 GB의 구성(버퍼 대 CUDA 예약).
- 사용자의 VS Code Jupyter에서의 동작(nbclient 커널로만 확인. ipykernel 판이 같으므로 같은 원인이 적용된다고 보지만 직접 확인하지 않음).
