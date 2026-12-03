# TERRA-078 이상적 BFS 경로 이동 학습 환경 명세

## 1. 결론과 현재 상태

TERRA-078은 기존의 느린 BFS+lookahead+PD+wheel/PhysX navigation을 선택적으로 대체하는
`ideal_path` 학습 variant다. 정책, 후보, exact matching, reward, Double DQN, 240/60 split,
0.99 success와 0.80 held-out gate는 바뀌지 않는다. 이동만 다음처럼 바뀐다.

```text
현재 공유 belief의 reachable FREE 셀
  -> robot별 4-neighbour BFS 경로
  -> exact matching으로 서로 다른 goal 배정
  -> 각 경로를 n m/s로 동시에 이동했다고 계산
  -> 계산된 endpoint에 planar root pose 적용
  -> 이동 후 Isaac RayCaster 재관측
```

기본값은 `n=1.0 m/s`이며 `--ideal-path-speed-mps`로 바꿀 수 있다. 구현·독립 verifier·전체
829 tests와 실제 Isaac VA000 one-decision smoke가 PASS했다. Fresh 240 train/60 held-out full
학습 `TERRA-078_IDEAL_DDQN_FULL_20260826-111300KST`도 완료됐고 독립 long-horizon verifier가
PASS했다. Held-out 평균 최종 coverage는 `0.926206±0.025982`로 사전 `0.80` 게이트를 통과했다.
다만 `0.99` 성공은 `1/60`뿐이므로 평균 coverage 통과와 99% 완주 달성은 구분해야 한다.

## 2. 변경 전 진단

TERRA-072 held-out 전체에서 non-IDLE option의 경로거리/물리시간으로 계산한 실효 속도는
평균 `0.055432 m/s`, 중앙값 `0.057670 m/s`였다. LoCoBot/Stretch 상한 `0.30/0.25 m/s`의
약 18--22%다. 2,742개 non-IDLE robot-option 중 2,733개가 8초 timeout이고 도착은 9개뿐이다.
따라서 policy보다 low-level 물리 이동이 한 high-level decision을 대부분 8초씩 소비했다.

## 3. BFS와 지도 계약

BFS는 미탐색 영역을 통과하지 않는다. 후보 provider의 traversable mask는 정확히 다음이다.

```text
(occupancy.belief == FREE) & occupancy.reachable_mask
```

`UNKNOWN=-1`, `FREE=0`, `OCCUPIED=1`이다. TERRA-078 planner는 provider 경로를 다시 검사한다.

1. 첫 셀은 현재 robot cell이어야 한다.
2. 연속 셀은 Manhattan distance 1인 4-neighbour여야 한다.
3. 모든 셀이 grid 안의 reachable FREE여야 한다.
4. 마지막 셀 중심은 선택 goal과 일치해야 한다.

UNKNOWN/OCCUPIED가 하나라도 포함되면 실행 전에 실패한다. 벽 충돌을 무시한다는 뜻은
벽을 가로질러 직선 이동한다는 뜻이 아니다. **경로는 알려진 FREE 공간을 따르되**, robot
footprint/contact/동역학에 의한 충돌 반응만 적용하지 않는다는 뜻이다.

추론 지도는 checkpoint recorder의 `--inference-map-viz`로 저장한다. 왼쪽은 policy의 공유
병합 belief, 오른쪽 네 패널은 그 공유 belief의 robot-centred crop이다. 독립된 robot local
SLAM map 네 개가 아니다. 상세 사용법은 `docs/research/guide/007_CHECKPOINT_PHYSICAL_RECORDING.md` 9절에 있다.

## 4. 모델 입력과 출력

이동 variant는 모델 I/O를 변경하지 않는다. `E`는 batch/environment 수이며 현재 runner는
한 장면씩 실행하므로 보통 `E=1`, `R=4`, `K=32`다.

### 입력

| 필드 | Shape | 내용 |
|---|---:|---|
| `pair_features` | `(E,4,32,8)` | 상대 XY, BFS cost/reachable, bearing cos/sin, layer 정보 |
| `candidate_features` | `(E,32,6)` | 정보이득, real slot, 최근접 robot 거리, openness, layer/portal |
| `candidate_slot_mask` | `(E,32)` | 실제 후보 slot |
| `candidate_valid_mask` | `(E,4,32)` | robot별 FREE-only BFS 도달 가능 edge |
| `map_features` | `(E,4,128,128)` | 공유 merged belief의 free/unknown/occupied/robots 채널 |
| `scalars` | `(E,4,4)` | known fraction, elapsed fraction, 누적거리/18 m, layer |
| `robot_type` | `(E,4,2)` | LoCoBot/Stretch one-hot |
| `scan` | `(E,4,16)` | robot body-frame 16-sector normalized RayCaster scan |

`elapsed_fraction`은 누적 ideal 경로시간/96초이고, 누적거리는 실제 pose 직선거리 대신 청구한
BFS path distance다.

### 출력과 assignment

| 필드 | Shape | 내용 |
|---|---:|---|
| `U_candidate` | `(E,4,32)` | robot-candidate unary Q |
| `U_idle` | `(E,4)` | robot별 private IDLE Q |
| exact matching matrix | `(E,4,36)` | 32 shared candidate + 4 private IDLE |
| selected columns | `(E,4)` | 중복 없는 maximum-weight assignment |
| external actions | `(E,4)` | 후보 `0..31`, IDLE `32` |

앞 32열은 공유/exclusive이고 robot `i`는 private IDLE `32+i`만 선택할 수 있다. 모든 private
IDLE은 외부 action 32로 decode된다. TERRA-078은 TERRA-072와 같은 exact-matching Double DQN을
fresh seeded model로 학습하며 2D 또는 기존 3D checkpoint를 로드하지 않는다.

## 5. 이상적 이동과 시간 계산

robot `i`의 현재 pose부터 BFS cell centre들을 잇는 polyline 길이를 `L_i`, 속도를 `n`, 남은
episode 시간을 `H_rem`이라 한다.

```text
T_required_i = L_i / n
T_option = min(max_i(T_required_i), H_rem)
D_i = min(L_i, n * T_option)
```

네 robot은 동시에 움직인다. 짧은 경로의 robot은 먼저 도착하지만 다음 policy decision은 가장
늦게 끝난 robot의 시간 `T_option` 뒤에 발생한다. horizon에서 잘린 robot만 `timed_out`, 완료한
robot은 `arrived`, IDLE은 거리와 시간이 0이다. episode 종료는 post-motion RayCaster 통합 후
coverage >=0.99가 우선이고, 아니면 96초 또는 12 decisions에서 truncate된다.

구현은 wheel command/PD/15 Hz loop/option 8초 timeout/contact response를 사용하지 않는다.
이동이 있으면 네 root의 XY/yaw를 한 batch에서 기록하고 `SimulationContext.forward()`로
kinematics/RayCaster transform만 갱신한다. navigation PhysX step은 0이며, root velocity와 wheel
target은 0이다. 따라서 robot-robot/wall contact는 이동에 영향을 주지 않는다.

## 6. 보상과 학습 계약

- reward: option 전후 전체 known-free area 차이(m²)를 네 robot에 균등 분배
- terminal: reachable-free coverage >=0.99
- truncation: sub-threshold 96 simulated seconds 또는 12 decisions
- replay: selected matching column identity를 보존
- target: online exact matching이 next columns를 선택하고 target network가 그 columns를 평가
- validation: 60 held-out, epsilon 0, replay/optimizer mutation 0
- acceptance: held-out mean final coverage >=0.80; 0.99 success 횟수 별도 보고

## 7. 실제 smoke 결과

산출물:
`results/active_exploration/isaac3d_ideal_path_motion_smoke/TERRA-078_SMOKE_20260826-105700KST/`

| 항목 | 결과 |
|---|---:|
| Runner / independent verifier | PASS / PASS |
| Scenario | held-out VA000 |
| 속도 | 1.0 m/s |
| 선택 actions | `[0, 1, 2, 4]` |
| 경로 길이 | `[9.5004, 11.3004, 11.9001, 2.0009] m` |
| option 시간 | `11.9001 s` (병렬 최댓값) |
| 상태 | 4/4 arrived |
| coverage | `0.523262 -> 0.613257` |
| navigation 전/후 PhysX steps | `10 -> 10` |
| wheel targets | 모두 0 |
| navigation root pose writes | 4 (명시적으로 허용·기록) |
| target 최대 오차 | `3.815e-7 m` |
| UNKNOWN/OCCUPIED path cells | `0 / 0` |

첫 smoke `TERRA-078_SMOKE_20260826-105600KST`는 renderer 인자 연결 오류로 pose 실행 전에
`PARTIAL`이 되었고 보존했다. 호출을 `belief/origin_xy/cell_m` 계약에 맞춘 새 ID가 PASS했다.

## 8. Full 학습 실행 방법

canonical repository root, Isaac Sim 5.1, `cuda:0`에서 고유 ID를 사용한다. 아래 명령은 새
240 train/60 held-out run을 시작하며 기존 checkpoint를 받는 인자가 없다.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$repo = (Resolve-Path '.').Path
$py = 'C:\Users\minjs\anaconda3\envs\env_isaaclab\python.exe'
$id = 'TERRA-078_IDEAL_DDQN_FULL_<UNIQUE_TIMESTAMP>KST'
$run = "$repo/runs/active_exploration/isaac3d_joint_q_full_training/$id"
$val = "$repo/results/active_exploration/isaac3d_joint_q_full_validation/$id"

& $py -B isaac_marl/tools/run_isaac3d_joint_q_full_training.py `
  --repository-root $repo `
  --world-usd "$repo/environment/rrt_marl/usd/tesla_world.usd" `
  --textured-world-usd "$repo/environment/rrt_marl/usd/tesla_world_textured.usd" `
  --locobot-usd "$repo/environment/rrt_marl/usd/locobot_wx250s.usd" `
  --stretch-usd "$repo/environment/rrt_marl/usd/stretch.usd" `
  --map-pgm "$repo/environment/rrt_marl/map_pohang_open.pgm" `
  --map-yaml "$repo/environment/rrt_marl/map_pohang_open.yaml" `
  --split-json "$repo/isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v2.json" `
  --asset-contract-json "$repo/results/active_exploration/isaac3d_vendor_world_certified/TERRA-022_20260824-062006Z/asset_contract.json" `
  --run-root $run --validation-root $val --run-id $id `
  --device cuda:0 --headless `
  --motion-model ideal_path --ideal-path-speed-mps 1.0
```

완료 뒤 독립 검증한다.

```powershell
& $py -B isaac_marl/tools/verify_isaac3d_joint_q_long_horizon_training.py `
  --repository-root $repo --run-root $run --validation-root $val
```

속도 비교 실험에서 `n`만 바꿀 때는 run ID와 두 output root를 반드시 새로 만들고 그 값을
config/summary의 `motion_model.speed_mps`로 확인한다.

## 9. 주의사항

1. TERRA-078은 **물리 controller 성능이 아니라 ideal-navigation task ablation**이다. TERRA-059/
   TERRA-072 physical coverage와 직접 비교해 RL 알고리즘 우월성을 주장하면 안 된다.
2. 지도와 sensing은 Isaac 3D/RayCaster를 계속 사용하지만 navigation은 PhysX가 아니다. root
   pose write가 명시적으로 발생한다.
3. 현재 runner는 high-level option boundary에서만 RayCaster를 통합한다. 이동 경로 중간에서
   연속 sensing하는 모델이 아니다.
4. `1.0 m/s`는 canonical robot `V_MAX=0.30/0.25 m/s`를 바꾼 값이 아니라 이 variant의
   task-design 속도다. spec-sync는 전후 모두 in sync다.
5. 원본 map/USD/robot appearance와 `environment/**`는 수정하지 않았다. vendor hash는 207/207,
   190,884,990 bytes, 차이 0이다.
6. full run은 반드시 fresh model이고, 2D/기존 3D checkpoint를 재사용하지 않는다.

## 10. 완료된 full 학습 결과

| 항목 | 값 |
|---|---|
| Run ID | `TERRA-078_IDEAL_DDQN_FULL_20260826-111300KST` |
| 시작 | `2026-08-26T11:12:36+09:00` |
| 완료 확인 | `2026-08-26T11:39:34+09:00`, process 종료, runner `PASS` |
| Protocol | train `240`, held-out `60` |
| 학습 decision / update | `1,872 / 1,857` |
| Held-out decision | `713` |
| 독립 verifier | `PASS`, errors `[]` |
| 학습 root | `runs/active_exploration/isaac3d_joint_q_full_training/TERRA-078_IDEAL_DDQN_FULL_20260826-111300KST/` |
| held-out root | `results/active_exploration/isaac3d_joint_q_full_validation/TERRA-078_IDEAL_DDQN_FULL_20260826-111300KST/` |

### 10.1 Coverage와 성공

| 지표 | Train | Held-out |
|---|---:|---:|
| 최종 coverage 평균 ± 표준편차 | `0.965388 ± 0.045697` | `0.926206 ± 0.025982` |
| 중앙값 | `0.991625` | `0.919863` |
| 최소 / 최대 | `0.697952 / 0.994746` | `0.881444 / 0.991333` |
| coverage >= 0.80 | `235/240` | `60/60` |
| coverage >= 0.99 | `133/240` | `1/60` |
| 평균 return | `102.461625 m²` | `92.559500 m²` |

Held-out 평균은 `0.80`보다 `+0.126206` 높아 acceptance gate를 통과했다. 동시에 held-out의
`59/60`은 12-decision limit에서 끝났고 99% 성공률은 `1.67%`다. 따라서 이 결과는 **높은
평균 coverage 달성** 증거지만 **일관된 99% 완전 탐색** 증거는 아니다.

### 10.2 행동과 이상적 이동

| 지표 | Train | Held-out |
|---|---:|---:|
| IDLE robot-action 비율 | `37.15%` | `69.92%` |
| all-IDLE decision | `381/1,872` | `474/713` |
| arrived / idle / timed_out option | `4,610 / 2,782 / 96` | `858 / 1,994 / 0` |
| non-IDLE 평균 경로 길이 | `10.1718 m` | `9.0632 m` |
| 전체 청구 경로 거리 | `47,193.50 m` | `7,776.20 m` |
| 평균 option 시간 | `10.6506 s` | `4.4174 s` |

경로거리와 travel time은 `1.0 m/s`에서 최대 오차 `0`이고 UNKNOWN/OCCUPIED 경로 셀도
`0/0`이다. Navigation wheel target/control interval은 모두 0이며 declared root-pose write는
6,920회다. Held-out all-IDLE가 `66.48%`(`474/713`)인 점은 99% 성공이 낮은 주요 관찰값이지만,
후보/정책 중 어느 부분이 원인인지는 이 결과만으로 단정하지 않는다.

### 10.3 Optimizer

| 지표 | 전체 | First 500 | Last 500 |
|---|---:|---:|---:|
| loss 평균 | `368.4652` | `423.4273` | `255.2621` |
| absolute TD error 평균 | `12.4058` | `14.2408` | `9.2090` |
| predicted joint Q 평균 | `19.6390` | `6.5034` | `30.5723` |
| raw gradient norm 평균 | `1101.0858` | `856.8119` | `1270.9601` |
| post-clip norm 평균 | `10.0000` | `10.0000` | `10.0000` |

Loss와 absolute TD error는 후반 500 update에서 낮아졌지만 Q 규모와 raw gradient norm은
커졌다. `1,857/1,857` update가 전부 gradient clip에 걸렸고 최대 raw norm은 `5559.9453`이다.
이번 분기 기준은 held-out 평균 coverage이므로 추가 알고리즘 변경은 하지 않지만, 이 수치는
학습이 수치적으로 충분히 안정됐다는 뜻으로 해석하면 안 된다.

### 10.4 무결성과 판정

- 독립 long-horizon verifier: `PASS`, errors `[]`
- Train/held-out manifest: 각각 `9/9`, `4/4` artifact hash/size 일치
- Checkpoint reload/probe, exact matching, reward conservation, held-out optimizer/replay 격리: PASS
- Vendor: `207` files, `190,884,990` bytes, missing/mismatch/extra `0/0/0`
- Evidence-review verdict: `PASS`
- 분기 판정: held-out mean `0.926206 >= 0.80`; 새 학습 대신 상세 시각화 수행

이 수치의 원본 요약은
`docs/research/logs/raw/TASK-TERRA-081_ideal-path-full-result-review_20260826-113934+0900/review_metrics.json`에
고정했다.

## 11. 상세 결과 시각화

Canonical 시각화 bundle:
`results/active_exploration/isaac3d_full_result_visualizations/TERRA-082_TERRA-078_FULL_20260826-114600KST/`

| 파일 | 확인 목적 |
|---|---|
| `coverage_and_return_curves.png` | train 20-episode trend와 held-out scenario별 coverage/return |
| `held_out_coverage_distribution_ecdf.png` | held-out 분포와 ECDF, 0.80/0.99 기준선 |
| `success_action_option_summary.png` | 0.80/0.99 성공, IDLE action, option status, all-IDLE 비율 |
| `ideal_path_motion.png` | BFS 경로 길이, option 시간, 이동거리와 coverage gain 관계 |
| `optimizer_diagnostics.png` | loss, Q/target, TD, Double-DQN selector/evaluator, gradient/clip |
| `summary.json` | plot에 사용한 독립 집계 수치 |
| `manifest.json` | source와 산출물 SHA-256/byte manifest |

독립 verifier는 5개 PNG를 실제 decode하고 `1,938--2,098 px` 폭, `818--1,778 px` 높이를
확인했으며, source 240/60/713/1,857 counts, held-out mean/success/IDLE/all-IDLE와 모든 hash를
다시 계산해 `PASS`, errors `[]`를 반환했다. 전체 project regression은 `832 tests`, 기존 skip
1개로 PASS했다. Vendor도 다시 `207/207`, `190,884,990 bytes`, 차이 0이다.

기존 root-sim용 `analyze_logs.py`는 `metrics.csv` 또는 legacy `.log`만 지원하므로 이 Isaac 3D
JSONL run을 명시적으로 거부했다. TERRA-082 도구는 원본 train/held-out JSONL과 manifest를
읽는 별도 경로이며, source run 또는 validation root 안에 plot을 쓰지 않는다.

`TERRA-082_TERRA-078_FULL_20260826-114500KST`는 첫 렌더에서 Matplotlib의 향후 제거 예정
`labels` 인자 경고가 발생한 중간 bundle이다. 원본을 덮어쓰지 않고 보존했고, `tick_labels`로
수정한 새 `114600KST` bundle만 canonical로 사용한다.

## 12. 대표 held-out 체크포인트 재생과 추론맵

Canonical recording bundle:
`results/active_exploration/isaac3d_checkpoint_recordings/TERRA-032_IDEAL_TERRA-078_VA027_20260826-121100KST/`

VA027은 final coverage가 held-out 중앙값 `0.919863`에 가장 가까운 대표 시나리오다. 학습 때의
12개 epsilon-zero exact-matching 행동뿐 아니라 option status, BFS path length/travelled distance,
travel time, coverage 전후와 reward를 체크포인트 재생에서 다시 계산해 원본 trace와 대조했다.

| 항목 | 결과 |
|---|---:|
| Runner / independent verifier | `PASS / PASS` |
| Coverage | `0.518322 -> 0.920199` |
| Return | `93.1200 m²` |
| 의사결정 / 추론맵 | `12 / 12` |
| 이상경로 simulated time | `79.000001 s` |
| Robot별 누적 BFS 거리 | `[58.6000, 63.4000, 36.8000, 59.3000] m` |
| 이상경로 batch / pose write | `5 / 20` |
| UNKNOWN / OCCUPIED 선택경로 셀 | `0 / 0` |
| 최대 endpoint pose 오차 | `4.265e-7 m` |
| RGB / encoded frames | `14 / 420` |
| 영상 | H.264, `1280x720`, `30 FPS`, `14.0 s` |

`inference_maps/decision_000.png`부터 `decision_011.png`까지는 각 decision에서 policy가 실제로
받은 하나의 shared merged belief, 네 robot-centred crop, 후보, goal과 FREE-only BFS 경로를
표시한다. 이는 robot별 독립 SLAM map 네 장이 아니다. 마지막 decision의 외부 action은 모두
`32`(각 robot의 private IDLE)이며 coverage는 `0.920199`다.

이상경로 실행에는 물리 제어 tick이 없으므로 각 decision endpoint RGB를 1초 동안 유지해
30 FPS 영상으로 만들었다. 이는 보기 위한 시간축일 뿐 1초마다 sensing하거나 연속 경로를
보간했다는 뜻이 아니다. 실제 simulated time은 BFS 거리/`1.0 m/s`로 별도 기록되며, 영상은
endpoint pose write를 보여주는 **kinematic ablation 재생**이다. 물리 PD/충돌/바퀴 주행 증거로
사용할 수 없다. 같은 verifier로 기존 TERRA-072 물리 녹화도 다시 확인해 1,442-frame, 96.13초
물리 계약이 그대로 PASS함을 확인했다.

첫 시도 `TERRA-032_IDEAL_TERRA-078_VA027_20260826-120000KST`는 행동·경로 재현은 맞았지만
시작/종료 RGB 두 장뿐인 0.13초 영상이라 독립 verifier의 `frame_rows_complete`를 통과하지
못했다. 이 산출물은 실패 진단으로 보존하며 canonical 결과로 사용하지 않는다.

## 13. 부드러운 이상경로 표시 재생

Canonical smooth recording:
`results/active_exploration/isaac3d_checkpoint_recordings/TERRA-032_SMOOTH_TERRA-078_VA027_20260826-123100KST/`

| 항목 | 결과 |
|---|---:|
| 원본 decision/action/path/time/coverage/reward | 전부 exact match |
| Delivery | H.264, `1280x720`, `30 FPS`, `20.13 s` |
| Unique / encoded frames | `604 / 604` |
| Presentation speed | simulated time의 `4x` |
| 최대 robot frame-step | `0.133334 m` (gate `<=0.14 m`) |
| Source navigation endpoint writes | `20` |
| Presentation-only pose writes | `2,416` |
| 독립 verifier / 전체 regression | `PASS / 834 tests PASS` |

영상 pose 보간은 각 source decision의 이미 검증된 FREE-only BFS polyline을 `4/30 s` simulated
간격으로 sampling한다. 중요한 실행 순서는 다음과 같다.

1. 먼저 원본 12개 RayCaster 관측, exact-matching 행동, 이상경로 endpoint, coverage와 reward를
   **표시 보간 없이** 완전히 재현한다.
2. 모든 source 결과가 일치한 뒤에만 저장한 경로를 30 FPS로 다시 렌더한다.
3. 중간 pose에는 RayCaster read, policy call, reward/termination 또는 PhysX step이 없다.

초기 구현 `TERRA-032_SMOOTH_TERRA-078_VA027_20260826-122500KST`는 decision 사이에서 표시
`forward()`를 호출해 decision 2 RayCaster가 한 셀(`0.01 m²`) 달라졌으므로 `PARTIAL`로
보존했다. 최종 구현은 표시 pass 전체를 source 재현 뒤로 옮겨 이 오염을 제거했다.

이 보간은 사용자에게 이동 경로를 연속적으로 보여주기 위한 **presentation-only** 증거다.
로봇이 실제 PhysX controller로 이 궤적을 주행했다는 뜻이 아니며, TERRA-078의 sensing
boundary나 simulated travel time을 바꾸지 않는다. 기존 TERRA-083 endpoint-hold bundle과
TERRA-072 15 Hz 물리 녹화는 기존 verifier로 계속 PASS한다.

## 14. TERRA-085 모든 방 coverage 목표

### 14.1 전역 coverage의 한계와 구획 정의

기존 coverage는 22,268개 reachable-free 셀의 면적 가중 평균이다. 따라서 작은 방을 일부
남겨도 큰 방과 통로가 거의 모두 알려지면 전역 coverage가 0.99를 넘을 수 있다. 단위 검증은
가장 작은 구획의 2%를 UNKNOWN으로 남기고도 전역 coverage가 0.99를 넘는 반례를 고정한다.

공급자 PGM/USD에는 방 이름이나 semantic room label이 없다. 아래 구획은 vendor ground
truth가 아니라 시각적으로 구분되는 여섯 방과 북·남 통로를 seed로 삼은 프로젝트 소유 주석
`POHANG-OPEN-8-REGION-V1`이다. 8-neighbour geodesic Voronoi와 seed 순서 tie-break를 쓰며
map/hash/seed/cell-count/label hash를 고정한다.

| 번호 | 구획 | 셀 | 면적 |
|---:|---|---:|---:|
| 1 | West outer room | 4,867 | 48.67 m² |
| 2 | West upper inner room | 2,315 | 23.15 m² |
| 3 | West lower inner room | 2,867 | 28.67 m² |
| 4 | North circulation region | 1,889 | 18.89 m² |
| 5 | East upper inner room | 2,304 | 23.04 m² |
| 6 | East lower inner room | 2,691 | 26.91 m² |
| 7 | East outer room | 3,554 | 35.54 m² |
| 8 | South circulation region | 1,781 | 17.81 m² |
| 합계 | reachable component exact cover | 22,268 | 222.68 m² |

구획 그림과 독립 검증 결과는
`results/active_exploration/room_coverage_partitions/TERRA-085_ALL_ROOM_PARTITION_20260826-125009KST/`
에 있다. mask는 중복·누락이 없고 label SHA-256은
`641fe1293c60632912bb77e3e9731db6a17f945f8a3d35ea507f07433584cf13`이다.

### 14.2 성공, 보상, 검증 계약

- 성공: post-option 전역 coverage `>=0.99` **그리고 8개 구획이 각각 `>=0.99`**일 때만
  `terminated=True`, `end_reason=all_rooms_coverage_success`이다.
- 전역 coverage가 0.99여도 구획 하나가 0.99 미만이면 계속 진행하고, 시간/decision을 다 쓰면
  성공이 아니라 truncation이다.
- 보상: `balanced_score = 222.68 m² * mean(room_coverage_1..8)`의 signed delta를 네 robot에
  균등 분배한다. 최대 스케일은 기존 전역 known-free area와 같지만 방의 크기와 무관하게 같은
  coverage percentage 향상을 같은 가치로 본다.
- held-out gate: 전역 평균 대신 각 episode의 `minimum room coverage`를 구하고 그 held-out
  평균이 `>=0.80`인지 검사한다. 0.99 all-room episode success 횟수도 별도로 보고한다.
- decision/episode JSONL에는 방별 known/total cell, coverage, minimum, threshold 충족 방 수,
  balanced score와 전후 값을 기록한다. 독립 verifier는 산술, 연속성, 보상 delta, 종료 사유,
  annotation 복사본/manifest/hash를 다시 계산한다.

적용 범위는 새 `TERRA-085_*` prefix뿐이다. TERRA-059/072/078의 보상, 전역 0.99 종료,
산출물 schema와 verifier 수용 결과는 그대로이며, 기존 TERRA-078 full run도 수정 후 verifier로
재검증해 PASS했다. 모델 입력/출력, 후보, exact matching, Double-DQN, FREE-only BFS, 1.0 m/s
이상 이동과 RayCaster decision boundary는 바뀌지 않았다. 이번 작업에서는 학습·rollout을
실행하지 않았다.

## 15. TERRA-086 coverage·이동 그래프

Canonical static graph bundle:
`results/active_exploration/all_room_coverage_graphs/TERRA-086_ALL_ROOM_GRAPHS_20260826-132335KST/`

| 그래프 | 근거와 해석 |
|---|---|
| `all_room_objective_graphs.png` | 8개 구획 면적, 기존 면적 가중치와 TERRA-085 균등 12.5% 가중치, 한 구획 2% UNKNOWN 반례, TERRA-078 VA027 과거 전역 coverage |
| `smooth_replay_motion_graphs.png` | TERRA-084 604-frame robot 궤적과 프레임별 이동량 |
| `summary.json` | 모든 plot source path/hash와 plot에 사용한 수치 배열 |
| `manifest.json` | 두 PNG와 summary의 SHA-256/byte manifest |

독립 verifier는 source hash, room cell/area/weight 산술, 반례의 gate 분리, VA027 시작/종료
coverage, 604x4 frame displacement와 두 PNG decode/크기를 다시 확인해 PASS했다.

핵심 관찰값은 다음과 같다.

- 기존 면적 보상의 구획 가중치는 `7.9980%--21.8565%`로 약 2.73배 차이지만 TERRA-085는
  모든 구획을 `12.5%`로 동일하게 본다.
- 어느 구획이든 2%를 UNKNOWN으로 남긴 반례에서 전역 coverage는
  `0.995599--0.998383`으로 0.99를 통과하지만, 최소 구획 coverage는
  `0.979601--0.979933`으로 실패한다. 이것이 all-room gate가 필요한 직접 반례다.
- VA027 곡선은 TERRA-078의 과거 checkpoint replay이며 `0.518322 -> 0.920199` 뒤
  decision 5부터 정체한다. 이는 TERRA-085 학습곡선이나 방별 성능이 아니다.
- smooth replay의 최대 frame displacement는 `0.1333341599 m`, gate는 `0.14 m`다.

대화형 그래프는 같은 수치를 사용해 4개 plot을 동시에 표시하고 series on/off와 cross-series
tooltip을 제공한다. 1024/736/360 px, light/dark 렌더에서 SVG 4개, 수평 overflow 0, text clipping
0, legend toggle과 tooltip 동작을 확인했다. TERRA-085 학습이 완료되면 별도 작업에서 실제
train/held-out 방별 learning curve와 분포를 추가해야 한다.

## 16. TERRA-089 장기 all-room 학습 프로토콜

TERRA-078의 240 episode 결과는 held-out 평균 coverage `0.926206`으로 기존 0.80 gate를
통과했지만, 0.99 성공은 `1/60`이고 1,872 transition에서 epsilon이 `0.297707`에 머물렀다.
first/last 500 update에서 loss와 absolute TD error는 감소했으나 Q와 raw gradient는 증가했고
`1,857/1,857` update가 모두 clipping됐다. 따라서 이는 기존 gate 완료 증거지만 0.99 수렴
증거는 아니며, TERRA-085 all-room objective에는 아직 학습 증거 자체가 없다.

사용자가 승인한 다음 실험은 알고리즘 변경이 아니라 **학습 split 2회 순회** 한 가지다.

| 항목 | TERRA-085 장기 프로토콜 |
|---|---|
| 초기화 | fresh seeded model, checkpoint load 없음 |
| train 고유 scenario | `TR000..TR239` 240개 |
| train 순서 | epoch 0 전체 순서 + epoch 1 동일 전체 순서 |
| train episode 상한 | 480 |
| train decision/replay 상한 | 5,760 / 5,760 |
| epsilon | 기존 `1.0 -> 0.1`, 2,400 collected transition decay 유지 |
| held-out | `VA000..VA059` 60개, 마지막에 epsilon 0으로 1회만 평가 |
| success | global 및 8개 구획 각각 coverage `>=0.99` |
| gate | held-out final minimum-room coverage 평균 `>=0.80` |

`--training-epochs 2`는 `TERRA-085_*`에만 허용한다. config에는 두 epoch의 확장 episode
순서를 기록하고 train decision/episode/update에는 `training_epoch`과
`split_episode_index`를 남긴다. 독립 verifier는 반복된 scenario ID를 epoch별 episode key로
분리하고, 정확히 `TR000..TR239` 두 번인지, validation이 한 번뿐인지, replay/update/manifest,
all-room 산술과 held-out optimizer/replay delta 0을 다시 확인한다.

이 변경은 Double-DQN target, 모델 입출력, exact matching, 후보 생성, 보상, room partition,
ideal FREE-only BFS, 1.0 m/s 이동, 12-decision/96-second horizon, map/USD/robot appearance를
변경하지 않는다. 더 오래 학습하면 좋아진다는 결론을 미리 가정하지 않으며, 완료 후 epoch별
minimum-room coverage, 0.99 success, IDLE 및 gradient clipping을 다시 판정해야 한다.

구현 후 54개 집중 테스트, 840개 전체 테스트, 기존 TERRA-078 독립 verifier와 vendor
207-file hash 검증이 모두 통과했다. fresh 실행
`TERRA-085_LONG2_DDQN_FULL_20260826-140648KST`는 2026-08-26 14:06:49 KST에 백그라운드로
시작했으며, 최초 readiness 관측(51.561초)에서 epoch 0의 train 7/480, transition 65,
optimizer step 50으로 정상 진행 중이었다. 해당 한 번의 표본으로 계산한 원 ETA는 약
15:13 KST이고, 초기화/속도 변동을 고려한 다음 단일 확인 시각은 15:22 KST다. 완료 전에는
이 수치를 성능이나 수렴 증거로 사용하지 않는다.

## 17. TERRA-090 이전 결과 4K PNG 요약

새 TERRA-085 장기 학습을 건드리지 않고, 완료된 TERRA-078/TERRA-082/TERRA-083 증거만
사용한 발표용 PNG 두 장을 아래에 생성했다.

`results/active_exploration/previous_result_png/TERRA-090_TERRA-078_PREVIOUS_RESULT_20260826-150217KST/`

| 파일 | 내용 |
|---|---|
| `previous_result_dashboard.png` | train coverage와 20-episode mean, held-out coverage ECDF와 0.80/0.99 기준, 성공/IDLE 행동, first/last 500 optimizer 비교 |
| `previous_inference_map_progress.png` | VA027 decision 0/2/5의 shared merged belief 및 robot-centred crop, coverage/action/status/FREE-only 경로 계약 |

두 파일은 모두 3840x2160이다. 대시보드는 train 평균 coverage `0.965388`, held-out 평균
`0.926206`, held-out 0.99 성공 `1/60`, held-out IDLE action `69.92%`, all-IDLE decision
`66.48%`, optimizer clipping `1857/1857`을 표시한다. map 시트는 coverage가
`0.518322 -> 0.920199`로 증가한 뒤 decision 5에서 네 robot이 모두 IDLE인 정체 사례를
보여준다. 선택 경로의 UNKNOWN/OCCUPIED 셀은 각 표시 decision에서 모두 0이다.

독립 decode/hash와 기존 canonical verifier가 PASS했고 vendor 207-file snapshot도 정확하다.
이 PNG들은 **이전 TERRA-078 ideal-path kinematic ablation**이며 물리 제어 증거나 현재 진행
중인 TERRA-085 all-room 결과가 아니다.

## 18. TERRA-092 2-epoch all-room 결과

`TERRA-085_LONG2_DDQN_FULL_20260826-140648KST`는 train 480 / held-out 60 protocol을
완료했고 manifest, checkpoint, held-out isolation 및 vendor integrity가 정상이다. 그러나
held-out final minimum-room coverage 평균은 `0.710844`로 0.80 gate를 `0.089156`만큼
밑돌고, global과 8개 구획이 모두 0.99인 성공은 `0/60`이다. 검토 verdict는 `REVISE`다.

두 번째 epoch는 첫 번째보다 global/minimum-room coverage가 평균
`0.016496/0.039605` 낮고 all-IDLE decision이 `30.38% -> 42.36%`로 증가했다. held-out의
all-IDLE은 56.30%이며, 그중 84.06%에는 valid real edge가 남아 있다. 모든 5,062 optimizer
update가 clipping됐고 loss/TD error 감소와 달리 Q scale/raw gradient는 상승했다. 따라서
현재 증거는 단순 추가 epoch 반복을 지지하지 않는다.

상세 한국어 결과, 그래프 6개와 재현 가능한 수치/해시는
`docs/research/report/013_TERRA085_LONG2_RESULT.md` 및
`results/active_exploration/isaac3d_all_room_result_visualizations/TERRA-092_TERRA-085_LONG2_20260826-152211KST/`
에 있다. 이 결과는 TERRA-078/TERRA-085의 ideal-BFS-path **kinematic ablation**이며 물리
wheel/PD navigation 증거가 아니다. TERRA-078과의 비교도 reward/success 정의가 달라
descriptive comparison으로만 사용한다. 사용자 추가 승인 없이 새 알고리즘이나 학습을
시작하지 않았다.
