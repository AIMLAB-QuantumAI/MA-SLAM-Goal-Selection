# large_64 학습 큐: 조건·일정·운영 방법

## 1. 목적

2026-09-30 00시대 계획: large 지도(246x146)에서 에이전트 64대를 학습하고, **FGA 학습이 끝난 뒤에 시작해
FGA와 병렬로 돌지 않게** 하며, 끝나면 여러 조건에서도 이어서 학습한다. 이번에는 백그라운드 실행을 허용했다
(평소 규칙은 노트북에서 직접 학습). 각 결과는 `logs/`와 `model/`에 반드시 남겨, 나중에
`notebooks/02_analyze_visualize.ipynb`에서 확인·시각화·재생할 수 있어야 한다.

이 문서는 큐에 넣은 조건과 근거, 시작 조건과 예상 일정, 결과가 남는 위치, 감시·수정·중단 방법을 기록한다.
학습 결과 자체는 끝난 뒤 이 폴더에 새 번호로 기록한다.

## 2. 큐 구성

큐 파일: [`docs/large_scale/campaign_large64_queue.json`](../../large_scale/campaign_large64_queue.json). 실행기:
[`scripts/run_queue.py`](../../../scripts/run_queue.py).

**공통 설정**은 004의 large_4 run과 에이전트 수만 다르다: 5x5 타일(246x146), `obs_mode=local`(33x33),
`neighbor_obs=knn`(k=8), `aux_obs`, `reward_preset=v2`, `execution_mode=grid`, `spawn_mode=random`,
`total_updates=2000`, `eval_interval=25`, seed 7. 모두 2000 update로 같게 둬 조건끼리 학습률 일정까지 같게 비교된다.

| 순서 | run 이름 | 바꾼 설정 | 넣은 이유 |
|---:|---|---|---|
| 1 | `large64_C0_seed7_2000upd` | (없음, 기준) | 기준 run. 004가 권고한 "지도 크기에 맞춘 대수"의 첫 시도 |
| 2 | `large64_C3_seed7_2000upd` | `reward-json`: C3(`team_scaling_mode=inv_n`, 4개 팀 항목) | Phase 1에서 승격된 조건. 팀 공유 보상 항목은 대수에 비례해 커지므로 N=64에서 영향이 가장 크다. 004의 `value_loss` 증가가 보상 크기와 관련 있는지도 함께 볼 수 있다 |
| 3 | `large64_shutdown_seed7_2000upd` | `fault-preset=shutdown_light` | 고장(로봇 정지) 강건성. 스텝당 에이전트당 5e-4 → 64대 x 120스텝에서 에피소드당 약 3.8건(명목값) |
| 4 | `large64_mesh_seed7_2000upd` | `comm-preset=mesh`(통신 범위 30칸) | 통신 제약. 정보 공유가 줄 때 005의 경로 중복이 어떻게 달라지는지와 연결된다 |
| 5 | `large16_C0_seed7_2000upd` | `num-agents=16` | 같은 지도에서 대수 축(4/16/64)을 채운다. 가장 짧다 |

**넣지 않은 것과 이유.** `collision`/`mixed` 고장 프리셋은 뺐다 — 스모크에서 64대 초기 정책의 충돌이 평가
에피소드당 약 1만 건이었으므로, 충돌 충격 고장(`collision_breakdown`)을 켜면 초반에 상한까지 고장 나 학습
신호가 거의 사라질 가능성이 크다(돌려 보지는 않았다, 미확인). `large_128`도 GPU 메모리(64대 피크 약 6.7 GB)와
시간 때문에 뺐다.

**해석상 한계.** 모든 조건이 seed 7 하나뿐이라 조건 간 차이는 **탐색적 비교(n=1)** 다. 결론으로 쓰려면 시드를
반복해야 한다. 이 큐는 사전등록된 Stage 2 확인 캠페인(`docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md`,
1x1 지도 4대 C0 vs C3 x 5시드)과 별개이며 그것을 대체하지 않는다.

## 3. 시작 조건과 예상 일정

**시작 조건(FGA와 병렬 금지).** Windows 작업 스케줄러 작업 `MA-SLAM large64 queue`가 2026-09-30 01:06에
실행기를 띄웠고, 실행기는 매 run 시작 전에 다음을 확인한다.

1. 스크립트 경로 인자에 `gate_a_260928`이 들어간 프로세스(FGA의 `run_gate_a_queue_260928.sh`, 학습
   프로세스 `train_v7_stage1_...py`, `delayed_resume_260929.sh`)가 하나도 없고, FGA 큐 잠금 폴더
   `C:\AIMLAB\projects\FGA_StairNetV2\logs\gate_a_260928\queue.lock`이 없다 — 이것이 2분 간격으로 2번 연속
   확인돼야 한다. (FGA 로그를 감시하려고 따로 띄운 셸처럼 명령 문자열 안에만 경로가 들어 있는 프로세스는
   차단 요인으로 보지 않는다.)
2. GPU 여유 메모리가 7500 MiB 이상이다.

FGA 쪽 사정: Gate A 큐는 6개 run 중 마지막(`prior_simple s2026`, 2026-09-29 23:51 시작)을 돌고 있었고, 앞선
run들이 각각 2시간 47~50분 걸렸으므로 처음에는 02:40 전후 종료로 봤다. 01:26에 확인한 진행은 100 에폭 중
49에폭(에폭당 약 1.9분)이라 **03:05 전후 종료, large_64는 03:10 무렵 시작**으로 고쳐 잡는다.
FGA 큐는 다음 run을 시작할 때 GPU 사용량이 3000 MiB를 넘으면 15분 뒤 큐 전체를 중단하도록 되어 있어서, 병렬로
돌리면 FGA 쪽이 깨질 수 있었다 — 병렬 금지가 필요한 이유이기도 하다.

**측정값(스모크, 2026-09-30 00:33, FGA가 GPU를 같이 쓰던 상태).** `large_64` 6 update: 업데이트당 약 18.6초, 평가
(5 에피소드) 약 6.5초, GPU 사용 피크 약 6.7 GB(전체 10.6/12.3 GB). 2000 update면 약 10.5시간이다. FGA가 끝난 뒤
단독으로 돌면 더 빠를 수 있다(미측정). 참고로 64대는 거의 무작위인 초기 정책으로도 update 6에서 평가 커버리지
0.94에 도달했고 대신 충돌이 에피소드당 약 1만 건이었다 — 이 규모에서는 커버리지보다 충돌·효율이 학습의 초점이
될 것으로 보인다(6 update 관찰이라 미확인).

**대략의 일정(03:10 시작, large_64 run당 10.5시간 가정).**

| 순서 | run | 예상 종료 |
|---:|---|---|
| 1 | large64_C0 | 09-30 13~14시 |
| 2 | large64_C3 | 10-01 0시 전후 |
| 3 | large64_shutdown | 10-01 11시 전후 |
| 4 | large64_mesh | 10-01 21시 전후 |
| 5 | large16_C0 | 10-02 새벽(64대보다 짧음, 미측정) |

## 4. 결과가 남는 곳

run 하나가 끝날 때마다 실행기가 다음을 만든다. `<이름>`은 세 폴더 공통의 run 이름(`run_naming.py`)
`<YYYYMMDD>_<HHMMSS>_<가로>x<세로>_<N>agents_<run>`이다(예: `20260930_025428_246x146_64agents_large64_C0_seed7_2000upd`)
— 맨 앞이 학습 시작 시각이라 이름순 = 학습 순서. `<hash>`는 그때의 git 커밋.

| 위치 | 내용 |
|---|---|
| `model/<이름>/` | `best`/`last` 체크포인트, `config.json`, `manifest.json`(run 폴더·로그 경로, sha256, 커밋). **노트북 02가 읽는 곳** |
| `logs/<이름>/train.log` | `train.py`가 학습 중에 남기는 로그 |
| `logs/<이름>/stdout.log` | 그 run의 표준 출력 전체(학습 중에는 `logs/20260930_010643_queue_large64/<run>.log`에 쓰이고 보관 뒤 옮겨진다) |
| `logs/20260930_010643_queue_large64/queue.log` | 실행기 기록(대기·시작·완료·실패). 큐 폴더도 큐 시작 시각을 앞에 붙였다 |
| `logs/20260930_010643_queue_large64/queue_manifest.jsonl` | run별 결과 한 줄(상태, 설정, 경로, 소요 시간) |
| `runs/<run>_<ts>/` | `config.json`, `metrics.csv`/`metrics.jsonl` |
| `checkpoints/campaign/<run>_<hash>/` | 체크포인트 불변 보호 사본(`model/` 보관본의 원본) |

결과 보기: `notebooks/02_analyze_visualize.ipynb`에서 `MODEL_LABEL = "<이름>"`으로 바꾸고 실행하면(목록은
`nb.list_archived_models()`), 학습 곡선·에피소드 재생·에이전트 비교가 `outputs/<이름>/`에 저장된다.

## 5. 감시·수정·중단

- **진행 확인**: `logs/20260930_010643_queue_large64/queue.log`, 진행 중인 run은 `logs/<이름>/train.log`의 마지막 줄.
  작업 상태는 PowerShell `Get-ScheduledTask -TaskName 'MA-SLAM large64 queue'`.
- **조건 바꾸기**: 큐 파일을 고치면 된다. 실행기가 run을 시작할 때마다 파일을 다시 읽으므로, 아직 시작하지 않은
  항목은 추가·삭제·순서 변경이 바로 반영된다. 이미 `model/`에 보관된 run은 건너뛴다.
- **다음 run 전에 멈추기(권장)**: `logs/20260930_010643_queue_large64/STOP` 파일을 만든다. 지금 run은 끝까지 가고 보관까지
  한 뒤 멈춘다. 다시 시작하려면 STOP을 지우고 작업을 다시 실행한다(`Start-ScheduledTask -TaskName 'MA-SLAM
  large64 queue'`) — 끝난 run은 건너뛴다.
- **즉시 멈추기**(학습 중인 run은 버려짐):
  ```powershell
  Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match 'run_queue\.py|queue_large64|large(64|16)_\w+_seed7_2000upd' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
  ```
- **예약 자체를 없애기**: `Unregister-ScheduledTask -TaskName 'MA-SLAM large64 queue' -Confirm:$false`.
- **주의 1 — 큐가 도는 동안 노트북 01에서 학습하지 않는다.** `train.py`는 run 이름과 상관없이 항상
  `checkpoints/best_*.pth`/`last_*.pth`에 쓰므로, 두 학습이 겹치면 서로의 체크포인트를 덮어쓰고 큐가 엉뚱한
  체크포인트를 보관할 수 있다(파일 시각 검사로는 막히지 않는다). GPU도 나눠 쓰게 된다. 노트북 02의 재생·분석은
  기본값이 CPU라 괜찮다.
- **주의 2**: 큐가 도는 동안 `train.py`·`env.py`·`sim2d/`·`episode_runtime.py`를 고치지 않는다(고치면 이후 run이
  다른 코드로 돈다). 문서 커밋은 괜찮다(이후 run의 `<hash>`만 바뀐다). 로그인 세션에서 도는 작업이라
  로그아웃하면 멈춘다(절전은 실행기가 막는다).
- **실패 처리**: run이 실패하면 10분 뒤 한 번 다시 시도하고, 그래도 실패하면 `queue_manifest.jsonl`에 `failed`로
  남기고 다음 항목으로 넘어간다. 학습·보호까지 끝났는데 보관만 실패한 run은 재학습 없이 보관만 다시 한다.

## 6. 검증

- `tests/test_run_queue.py`: 큐 파일 검증, 보관 여부 판정(커밋 무관·정확한 이름 일치), 다음 항목 선택, run 폴더
  찾기, 재시도, 실패 후 계속, STOP, GPU 대기, 다른 작업 대기(연속 확인·잠금 폴더), 재학습 없는 보관 재시도,
  재시작 시 건너뛰기, 실행 중 큐 파일 재읽기, 실제 프로세스 매칭(자기 자신 제외).
- 실제 파이프라인 스모크(`run_queue.py`로 2 update짜리 큐): `large64_C0`가 GPU에서 학습→보호→`model/` 보관까지
  45초에 통과.
- 조건별 설정 스모크(`run_queue.py`로 끝까지, GPU를 FGA와 나눠 쓰지 않도록 CPU로): C3는 전체 크기 1 update로
  학습→보호→보관 통과(CPU라 17분). C3·shutdown·mesh·large16은 롤아웃 8스텝·미니배치 64·에피소드 10스텝의
  가벼운 설정으로 다시 전부 통과(각 21~77초). 보관된 `config.json`에 각 조건(`reward_json` C3, `fault_preset=
  shutdown_light`, `comm_preset=mesh`, `num_agents=16`)이 그대로 들어간 것을 확인했다. 중간에 실행 중인
  `train.py`를 강제 종료했을 때 실패로 기록하고 재시도하는 경로도 실제로 동작했다. 스모크 산출물(`runs/`,
  `logs/`, `checkpoints/campaign/`, 백업)은 모두 지웠고 `checkpoints/` 별칭은 최신 large_4 체크포인트로 되돌렸다.
- 예약 경로: 숨김 PowerShell → venv python → `run_queue.py`를 빈 큐와 더미 큐로 시험 — 더미 큐에서 FGA 프로세스
  6개 + 잠금 폴더 1개를 차단 요인으로 정확히 잡고(실행기·실행 셸 자신은 제외) STOP을 지켰다. 실제 작업도 01:06에
  떠서 같은 7개를 기다리는 것을 확인했다.

## 7. 진행 기록

- **2026-09-30 02:51** FGA Gate A 큐가 6개 run을 모두 끝내고 정상 종료(`QUEUE_DONE`, 종료 코드 0). 두 번 연속
  확인 뒤 **02:54에 `large64_C0` 시작** — FGA와 겹친 시간 없음.
- **10:20** `large64_C0` 완료·보관(7.4시간, 업데이트당 약 13.4초 — FGA 없이 단독이라 스모크 측정 18.6초보다 빨랐다).
  결과 요약(잠정, 결과 보고서는 따로 작성): 64대는 처음부터 매 평가에서 커버리지 목표 0.95를 달성했고, 학습이
  개선한 것은 목표 도달 스텝(평가 구간 25–100: 29.7 → 1800–1900: 18.2)과 충돌(에피소드당 367.9 → 6.6)이다.
  `best` 체크포인트는 커버리지 기준으로 골라지는데 커버리지가 0.95 근처에서 포화돼 update 475(충돌 약 45회)에
  머물렀다 — 이 모델은 `last`가 더 나을 가능성이 크다.
- **10:20 ~ 10:28 이름 규칙 통일**: 학습 결과를 `logs/`, `model/`, `outputs/` 세 곳에서 같은 이름
  `<YYYYMMDD>_<HHMMSS>_<가로>x<세로>_<N>agents[_<run 이름>]`으로 저장하도록 바꿨다(`run_naming.py`, 커밋 `98961f6`).
  실행 중인 러너는 옛 코드를 메모리에 올려 둔 상태라, C0가 끝난 직후 STOP으로 세우고 기존 산출물을 새 이름으로
  옮긴 뒤(로그 30개, 모델 3개, 큐 폴더 `logs/campaign_large64` → `logs/20260930_010643_queue_large64`; 체크포인트
  sha256 재확인) 새 코드로 재시작했다. **10:28에 `large64_C3` 시작**(커밋 `98961f6`). C0와 C3 이후는 커밋이 다르지만
  바뀐 것은 로그 경로뿐이라 학습 계산은 같다.
- **수정된 일정(run당 약 7.5시간 가정)**: C3 → 17:55 전후, shutdown → 10-01 01:30 전후, mesh → 10-01 09:00 전후,
  large16 → 그 뒤(더 짧음).
- **12:42** `large64_C3` 655/2000 update(업데이트당 약 12.3초) → 17:20 전후 종료 예상. 이후 일정: shutdown → 10-01 01:00 전후,
  mesh → 10-01 08:30 전후, large16 → 그 뒤. C0 결과와 large_4 정체 분석은
  [007_LARGE64_C0_RESULT_AND_LARGE4_GOAL_DITHERING.md](007_LARGE64_C0_RESULT_AND_LARGE4_GOAL_DITHERING.md).
- **14:00 브랜치 정리와 커밋 해시 변경**: 작업 브랜치를 `2d-simul-project` 하나로 정리하면서 2026-09-21 이후 커밋
  전부의 메시지와 일부 문서·주석 문구를 다시 써, 그 커밋들의 해시가 모두 바뀌었다(코드 동작은 그대로). 로컬 `model/*/manifest.json`,
  큐의 `queue_manifest.jsonl`, `checkpoints/campaign/<run>_<hash>/` 폴더 이름, 이 문서와 보고서 004·007에 적힌 해시는
  실행 당시 기록이라 고치지 않고 아래 표로 찾아간다.

  | 옛 해시 | 현재 해시 | 이 해시가 기록된 곳 |
  |---|---|---|
  | `2a0a765` | `061521e` | large_4 2000-update 학습(004), `model/20260929_144534_246x146_4agents/` |
  | `30c29b9` | `49de580` | large_4 재현 run(004) |
  | `bd3d43d` | `24e5267` | `model/20260929_162719_246x146_4agents/`(large_4 재현 run 보관 시점) |
  | `62bdbf5` | `54e9c33` | Stage 1a 파일럿·스크리닝 기준 커밋(`SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md`) |
  | `72b1e34` | `86a171d` | `large64_C0` 학습(007, C0 모델 manifest, `checkpoints/campaign/large64_C0_seed7_2000upd_72b1e34/`) |
  | `98961f6` | `949d529` | `large64_C3` 학습 시작(이 절) |

  C3는 `98961f6`에서 시작했지만 끝날 때의 HEAD는 정리 뒤의 커밋이다. 러너는 보호 폴더를 시작 시점 해시
  (`checkpoints/campaign/large64_C3_seed7_2000upd_98961f6/`)로 찾으므로 C3 보관은 한 번 실패로 기록되고, 10분 뒤
  재시도가 끝날 때 해시로 만들어진 보호 폴더를 찾아 재학습 없이 보관할 것으로 예상한다. 학습 도중 커밋하지 않으면
  이후 run에는 해당하지 않는다.
