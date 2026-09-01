# Checkpoint 기반 Isaac 3D 물리 실행 녹화 가이드

## 1. 목적과 판정

이 모듈은 EXP-007 exact-matching Joint-Q 체크포인트를 불러와 frozen held-out scenario를
`epsilon=0`으로 실행하고, 실제 Isaac Lab / Isaac Sim / PhysX 3D 장면을 RGB 영상으로 남긴다.
녹화는 성능 평가나 추가 학습이 아니라 checkpoint 행동 감사(audit)다.

현재 기준 실행 `TERRA-032_TERRA-051_20260825-125500KST`는 러너와 독립 verifier가 모두
`PASS`했다.
체크포인트/모델 identity, deterministic probe, 기존 VA000의 두 joint action, exact matching,
물리 이동, RGB 변화, frame hash, H.264 계약이 모두 재현됐다. optimizer step, replay mutation,
새 transition 수집은 모두 0이었다.

## 2. 기준 학습 결과 해석

녹화의 source는 corrected baseline `TERRA-051_20260825-120000KST`이다. 전체 학습 결과의
정확한 해석과 그래프는
`docs/research/EXACT_MATCHING_JOINT_Q_FULL_TRAINING_REPORT.md`를 기준으로 한다.

| 항목 | 결과 | 해석 |
|---|---:|---|
| Train | 240 scenario / 480 transition / 465 update | full 물리 학습 파이프라인 실행 증거 |
| Held-out | 60 scenario / 120 greedy decision | 동일 checkpoint의 model-selection validation |
| Train return | 14.0675 ± 7.3281 m² | scenario·epsilon confound가 있어 단독 수렴 증거 아님 |
| Held-out return | 12.8957 ± 7.2824 m² | train 평균과 직접 비교해 일반화 향상으로 해석 금지 |
| Train/Held-out final coverage | 0.5814 / 0.5822 | 표준편차가 각각 0.1006 / 0.1043으로 큼 |
| IDLE 비율 | 35.68% / 28.96% | private IDLE은 계약상 유효하지만 collapse 여부를 계속 추적해야 함 |
| Gradient clip hit | 465 / 465 | 현 baseline의 가장 큰 optimizer 안정성 위험 |
| Raw grad norm | 평균 306.70, 범위 136.80~657.60 | clip 10에 항상 포화; 수렴 또는 알고리즘 우수성 주장 불가 |

따라서 현재 확인된 성과는 “껍데기만 있는 코드”를 넘어 실제 PhysX 이동, RayCaster 관측,
exact matching action, replay/Adam update, checkpoint 저장·복원, held-out 평가가 연결됐다는 것이다.
반면 one-seed, 고정 world, 2-decision horizon이므로 통계적 우수성이나 장기 탐사 성능은 아직
확인되지 않았다.

## 3. 녹화 모듈 구성

| 구성 | 역할 |
|---|---|
| `isaac_marl/isaac_marl/active3d/recording/checkpoint_video.py` | RGB shape/finite 검사, 결정적 PNG archive, HUD가 포함된 H.264 writer, GUI viewport capture |
| `isaac_marl/tools/record_isaac3d_joint_q_checkpoint.py` | checkpoint 검증, held-out 물리 rollout, exact matching, frame/decision trace와 manifest 생성 |
| `isaac_marl/tools/verify_isaac3d_checkpoint_recording.py` | checkpoint 및 모든 artifact hash, PNG archive, trace, H.264 metadata 독립 검증 |
| `isaac_marl/tests/a3d/test_checkpoint_recording.py` | codec/archive 결정성, private IDLE, strict JSON, 물리/GUI 경계 회귀 검사 |

녹화 러너는 checkpoint의 online network만 복원하며 `eval()`과 `epsilon=0`을 사용한다. 각
고수준 decision에서 `(4,36)` exact matching을 풀고, 실제 이동은 기존 deterministic
differential-drive controller와 `Isaac3DPhysicsSession.step_commands()`만 사용한다. navigation
중 root pose write나 외부 2D dynamics 실행은 없다.

RGB는 policy 입력이 아니다. 4개 PhysX step으로 구성된 각 control interval을 실행하기 직전에
overhead GUI viewport를 15 Hz로 캡처한다. 따라서 option의 마지막 PhysX step과 다음
high-level RayCaster/policy 사이에는 render가 끼지 않는다. 모든 policy decision이 끝난 뒤
terminal frame을 한 장 더 캡처한다. `SimulationContext.render()`의 물리 차단 경로를 사용해
물리 타임라인을 pause/play하거나 추가 advance하지 않는다. 각 고유 프레임은 정확히 두 번씩
30 FPS H.264에 기록하며 보간과 smoothing은 하지 않는다.

TERRA-052의 post-step capture는 첫 option 이동은 source와 같았지만 다음 known-free area가
1.29 m² 달라져 두 번째 action 재현에 실패했다. TERRA-053은 capture를 pre-step으로 옮겼고
두 decision의 action, coverage, reward와 travel이 source trace와 정확히 일치했다.

## 4. 기준 녹화 결과

| 항목 | 값 |
|---|---:|
| Scenario | held-out `VA000`, SHA-256 `0009060e...f574f2` |
| Checkpoint | SHA-256 `f9bbb4ec...59cb463` |
| Model state | SHA-256 `64ca957f...be31612c` |
| Decisions / control intervals / PhysX steps | 2 / 242 / 998 |
| Selected matching columns | `[29,20,34,11]`, `[4,27,34,5]` |
| External actions | `[29,20,32,11]`, `[4,27,32,5]` |
| Initial → final coverage | 0.522903 → 0.581552 |
| Coverage gain / return | 0.058649 / 13.90 m² |
| Robot cumulative travel | `[0.9570,0.9153,0.0246,2.0196]` m |
| Unique RGB / encoded frames | 244 / 488 |
| Video | H.264, 1280×720, 30 FPS, 16.27 s |
| MP4 SHA-256 | `824d502d...ead3d44` |

두 action은 source held-out trace와 정확히 일치했다. 첫 캡처 구현에서는 프레임마다 Isaac
timeline을 pause/play해 두 번째 action이 달라졌다. 그 경로는 채택하지 않았다. 최종 구현은
렌더 전용 update를 사용하며 source의 물리 trajectory, coverage, return, action을 정확히
재현했다.

## 5. 실행 방법

Windows GUI session과 `cuda:0`이 필요하다. 이 workstation의 Isaac Sim 5.1에서는 headless
Replicator Camera가 vendor-composed scene에서 native crash를 일으켰으므로 검증된 GUI viewport
경로만 지원한다. Kit GUI가 자체 NumPy extension을 먼저 로드해야 하므로 러너는 AppLauncher
이전에 NumPy, Torch 또는 project package를 import하지 않는다.

canonical repository root에서 새 ID를 사용한다. 기존 result root 재사용과 `environment/**`
아래 출력은 fail-fast 된다.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$repo = (Resolve-Path '.').Path
$py = 'C:\Users\minjs\anaconda3\envs\env_isaaclab\python.exe'
$id = 'TERRA-032_TERRA-051_<UNIQUE_TIMESTAMP>KST'
$out = "$repo/results/active_exploration/isaac3d_checkpoint_recordings/$id"
$run = "$repo/runs/active_exploration/isaac3d_joint_q_full_training/TERRA-051_20260825-120000KST"
$val = "$repo/results/active_exploration/isaac3d_joint_q_full_validation/TERRA-051_20260825-120000KST"

& $py -B isaac_marl/tools/record_isaac3d_joint_q_checkpoint.py `
  --repository-root $repo `
  --checkpoint "$run/checkpoint.pt" `
  --training-config "$run/config.json" `
  --source-training-summary "$run/summary.json" `
  --source-training-manifest "$run/manifest.json" `
  --source-validation-decisions "$val/validation_decisions.jsonl" `
  --world-usd "$repo/environment/rrt_marl/usd/tesla_world.usd" `
  --textured-world-usd "$repo/environment/rrt_marl/usd/tesla_world_textured.usd" `
  --locobot-usd "$repo/environment/rrt_marl/usd/locobot_wx250s.usd" `
  --stretch-usd "$repo/environment/rrt_marl/usd/stretch.usd" `
  --map-pgm "$repo/environment/rrt_marl/map_pohang_open.pgm" `
  --map-yaml "$repo/environment/rrt_marl/map_pohang_open.yaml" `
  --split-json "$repo/isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v2.json" `
  --asset-contract-json "$repo/results/active_exploration/isaac3d_vendor_world_certified/TERRA-022_20260824-062006Z/asset_contract.json" `
  --result-root $out --recording-id $id --scenario-id VA000 --device cuda:0
```

종료 코드 0과 `status: PASS`를 확인한 뒤 별도 프로세스에서 검증한다.

```powershell
$env:PYTHONPATH = "$repo/isaac_marl"
& $py -B isaac_marl/tools/verify_isaac3d_checkpoint_recording.py `
  --repository-root $repo --result-root $out --checkpoint "$run/checkpoint.pt" `
  --source-training-summary "$run/summary.json" `
  --source-training-manifest "$run/manifest.json"
```

## 6. 산출물 계약

성공한 result root에는 정확히 다음 6개 파일이 존재한다.

| 파일 | 내용 |
|---|---|
| `checkpoint_episode.mp4` | HUD가 포함된 전달용 H.264 영상 |
| `camera_frames.zip` | `frames/000000.png`부터 시작하는 실제 RGB 원본 프레임 |
| `frame_trace.jsonl` | 프레임별 물리 시간, pose, wheel/contact telemetry, SHA-256 |
| `decisions.jsonl` | matching column, external action, goal, reward, coverage, source 비교 |
| `summary.json` | 전체 gate, count, metric, checkpoint/video hash |
| `video_manifest.json` | provenance, camera/encoding 계약, artifact hash, 제한사항 |

## 7. 주의사항과 다음 실험

1. VA000은 기존 60개 held-out set에 포함된 한 scenario다. 이 영상 하나를 새로운 test 성능이나
   알고리즘 비교로 사용하지 않는다.
2. 화면은 증거용 overhead viewport이며 policy observation이 아니다. 원본 맵/USD/로봇 외관은
   수정하지 않는다.
3. `--headless`는 이 workstation에서 의도적으로 거부된다. GUI가 없는 환경에서는 RGB artifact를
   생성했다고 주장하지 말고 별도 camera-stack qualification을 먼저 수행한다.
4. 다음 학습 변경은 새 알고리즘과 섞기 전에 optimizer 단일 축 ablation으로 gradient clip
   100% 문제를 확인하는 것이 우선이다. 기록된 후보는 `lr=3.333e-5/clip=10`,
   `lr=1e-4/clip=25` 또는 `lr=5e-5/clip=20`이며 한 task에서 하나만 바꾼다. split, seed,
   replay, 240/60 budget, controller와 horizon은 고정한다.
5. 그 다음 새 알고리즘 비교는 동일한 physical budget과 held-out split, 최소 다중 seed, IDLE 및
   all-IDLE 비율, coverage/return 분포, gradient telemetry, checkpoint 녹화 계약을 공통으로
   사용한다. 문서 검토 전 새 알고리즘은 구현하지 않는다.

## 8. TERRA-072 장기 horizon 녹화

TERRA-075는 기존 2-decision 녹화 계약을 보존하면서 recorder와 독립 verifier가 source
training config의 `protocol.decisions_per_scenario`와 `episode_lifecycle`을 소비하도록 확장했다.
source trace는 decision index가 0부터 연속이어야 하고 선언된 최대 decision 수를 넘을 수 없다.
최대 수보다 짧으면 마지막 row가 termination 또는 truncation이어야 한다. long-horizon
`elapsed_fraction`은 decision index가 아니라 source와 동일하게 누적 physical time / episode
horizon으로 계산한다. lifecycle metadata와 실제 source decision 수는 summary에 보존된다.

`TERRA-032_TERRA-072_20260826-100500KST`는 Double-DQN checkpoint의 held-out VA000을
12 decision, 96 physical seconds 동안 GUI viewport로 녹화했다.

| 항목 | 결과 |
|---|---:|
| Runner / independent verifier | PASS / PASS |
| Decisions / control intervals / PhysX steps | 12 / 1,440 / 5,790 |
| Initial → final coverage | 0.522903 → 0.634767 |
| Coverage gain / return | 0.111865 / 25.53 m² |
| Robot cumulative travel | `[5.1885, 1.9849, 5.1614, 10.7293] m` |
| Source action match | 12 / 12 |
| Optimizer / replay / new transition | 0 / 0 / 0 |
| Unique RGB / encoded frames | 1,442 / 2,884 |
| Video | H.264, 1280×720, 30 FPS, 96.13 s |
| MP4 size / SHA-256 | 3,450,546 bytes / `717c10299c1dd298c68818b466dfe48e610e32c9d059f0291ec95077c3a82f81` |
| PNG archive size / SHA-256 | 808,500,009 bytes / `67d37ab389e39d745791e53258621f221730fbf0d27b45eb00f6e35558369a5f` |

녹화된 12개 external action, initial/final coverage와 누적 return은 source validation trace와
정확히 일치한다. 최대 control-interval displacement는 `0.018026 m`이고 navigation root-pose
teleport, 외부 2D environment, optimizer step, replay mutation은 모두 0이다. 이 영상은 한
held-out scenario의 행동 감사이며 새 성능 추정이나 0.80/0.99 gate 재평가가 아니다.

산출물 root는
`results/active_exploration/isaac3d_checkpoint_recordings/TERRA-032_TERRA-072_20260826-100500KST/`
이다. 장기 녹화의 원본 PNG archive는 약 808.5 MB이므로 전달에는 3.45 MB MP4를 사용하고,
archive는 독립 frame-hash 검증용으로 보존한다.

## 9. 추론 시 현재 지도와 BFS 경로 표시

TERRA-077부터 recorder에 선택적 `--inference-map-viz` 플래그가 있다. 이 플래그는 각
고수준 의사결정 직후 `inference_maps/decision_XXX.png`를 만들며 policy action, physics,
reward, replay에는 관여하지 않는다.

화면 의미는 다음과 같다.

- 왼쪽 큰 패널은 모델 입력의 기반이 되는 현재 **공유 병합 occupancy belief**다.
- 오른쪽 네 패널은 로봇별 독립 local SLAM map이 아니라 같은 공유 belief의 로봇 중심 crop이다.
- 회색/흰색/검정은 각각 `UNKNOWN/FREE/OCCUPIED`, 노란 점은 현재 후보, 별은 선택 goal,
  색 선은 실제 재구성된 BFS 경로다.
- BFS 선은 `FREE && reachable` 셀만 사용할 수 있다. renderer와 독립 verifier 모두 선택
  경로의 UNKNOWN/OCCUPIED 셀 수가 0인지 검사한다.

기존 실행 명령에 아래 한 줄만 추가한다.

```powershell
  --inference-map-viz
```

성공하면 기존 6개 root artifact 외에 `inference_maps/manifest.json`과 decision별 PNG가
추가된다. 기능을 끈 기존 녹화의 6-file 계약은 그대로 유효하다.

현재 runtime/provider와 일치하는 검증 산출물은
`results/active_exploration/isaac3d_checkpoint_recordings/TERRA-032_MAPVIZ_TERRA-072_20260826-103600KST/`
이다.

| 항목 | 결과 |
|---|---:|
| Runner / independent verifier | PASS / PASS |
| Source action match | 12 / 12 |
| Map PNG | 12 |
| Selected-path UNKNOWN / OCCUPIED cells | 0 / 0 |
| Policy/optimizer/replay mutation | 없음 |
| Vendor integrity | 207/207, 차이 0 |

`TERRA-032_MAPVIZ_TERRA-051_20260826-103000KST`는 PNG 2개 자체는 유효하지만 source
action 재현에 실패해 `PARTIAL`이다. TERRA-051 held-out trace가 D-048 이전 candidate provider로
생성됐기 때문이며, plotting은 action 선택 뒤 실행되므로 시각화가 mismatch의 원인은 아니다.
