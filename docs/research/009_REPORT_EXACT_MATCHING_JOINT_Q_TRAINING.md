# Exact-matching Joint-Q corrected 물리 full 학습 보고서

> 최신 결과: long-horizon successor `TERRA-059_FULLR2_20260825-143400KST`는 물리 실행과
> 240/60 split을 완주했지만 held-out 평균 final coverage `0.67170`으로 acceptance gate
> `0.80`을 통과하지 못했다. 0.99 성공은 0회다. 상세 결과와 후속 알고리즘 근거는 13절에
> 기록한다.

## 1. 결론 요약

벽 표시와 never-tip 계약을 적용한 기존 exact-matching Joint-Q baseline을 fresh model로
처음부터 다시 학습했고 held-out 검증까지 완료했다. `TERRA-051_20260825-120000KST`의
runner, checkpoint round-trip, plotter, independent verifier, validation isolation과 vendor
integrity는 모두 `PASS`다.

| 항목 | 결과 |
|---|---|
| Run ID | `TERRA-051_20260825-120000KST` |
| 학습 | 240 scenario, 480 decision/transition, 465 backward+Adam update |
| Held-out 검증 | 60 scenario, 120 greedy decision |
| 물리 실행 | 281,870 PhysX step, 299 explicit reset |
| 목표망 | 14 hard sync |
| 실행 장치 | `cuda:0`, headless, Isaac Lab/PhysX |
| 러너/plotter/독립 verifier | `PASS / PASS / PASS` |
| navigation root teleport / 외부 2D 실행 | 0 / 0 |
| checkpoint state | SHA-256 `64ca957fc06ce514a847690bb2103da37931aaec56ddb5deaa42da5dbe31612c` |
| 새 비교 알고리즘 | 구현하지 않음 — 이 문서 검토 뒤 별도 변경으로 진행 |

이번 결과는 corrected 환경에서 “물리 실행부터 optimizer와 checkpoint까지 실제로 작동한다”는
feasibility baseline이다. 한 seed 결과이므로 수렴, 통계적 유의성 또는 다른 알고리즘보다의
우수성을 증명하지 않는다.

## 2. 학습 대상의 정확한 의미

학습 대상은 `FACTORIZED-MATCHING-JOINT-Q-V1`이다. Network는 로봇별 후보 utility
`U_candidate:(E,R,K)`와 private idle utility `U_idle:(E,R)`를 만든다. Action은 로봇별
독립 argmax가 아니라, 32개 exclusive real candidate와 4개 private IDLE을 가진 `(4,36)`
maximum-weight exact matching으로 하나의 joint action을 선택한다. 따라서 robot decision
order에 의존하지 않는다.

낮은 수준 이동은 학습하지 않는다. Network는 high-level joint goal만 선택하고 deterministic
differential-drive controller가 실제 wheel velocity를 공급한다. 세 LoCoBot에는 control
boundary never-tip projection, Stretch에는 roll/pitch D6 lock이 적용된다. 이것은 사용자가
지정한 planar never-tip task assumption이며 learned controller가 아니다.

## 3. corrected 환경

| 교정 | production 구현 | 검증 |
|---|---|---|
| 보이는 벽 | collision-only `tesla_world.usd` + collision-disabled textured visual root | active/disabled collider 221/221, wall prim 87 |
| LoCoBot never-tip | 4-substep control boundary에서 roll/pitch pose·angular velocity만 제거 | 관측 tilt 0, pre-projection 최대 0.045992 rad |
| 보존된 locomotion | position/yaw/linear/yaw-rate와 wheel/contact/collision 보존 | LoCo 0.4787/0.4444/0.4573 m 재현 |
| Stretch never-tip | rotX/rotY explicit-axis D6 lock | corrected stack에서 1.1725 m 이동 |
| full-stack gate | two-decision exact-matching physical qualification | TERRA-048 runner/verifier PASS |

`TERRA-029`는 이 교정 전의 역사적 실행이다. 프로토콜/학습 파이프라인 비교에는 참고할 수
있지만 corrected 환경의 성능 checkpoint로 재사용하지 않는다.

## 4. 학습 프로토콜

| 설정 | 값 |
|---|---|
| 고정 split | `POHANG-SPAWN-TRAIN-VAL-V2` |
| 학습/검증 spawn | 240 / 60, scenario ID와 hash disjoint |
| decision horizon | scenario당 2 |
| option timeout | 8 s |
| replay | capacity 512, CPU `belief2` codec, 480 transition |
| warmup/batch | 16 / 16 |
| optimizer | Adam, lr `1e-4`, betas `(0.9,0.999)`, eps `1e-8` |
| discount | `γ=0.99` |
| gradient clip | global norm 10 |
| target sync | 32 update마다 hard sync |
| epsilon | 1.0 → 0.1, 400 transition 선형 감쇠 |
| validation | epsilon 0, exact matching, optimizer/replay write 금지 |
| reward | signed team known-free-area delta(m²), robot별 1/4 |
| truncation | 두 번째 decision time limit, bootstrap 유지 |
| 초기화 | fresh model; EXP-004/TERRA-029 checkpoint 미사용 |

Seed는 model init `2026082501`, exploration `2026082502`, replay `2026082503`,
checkpoint probe `2026082504`로 고정했다.

## 5. 학습이 실제로 일어났다는 증거

- warmup 이후 transition마다 update되어 정확히 465회 backward/Adam이 실행됐다.
- initial model SHA-256 `b023b50d...fc80a5f`에서 final state
  `64ca957f...be31612c`로 변경됐다.
- `checkpoint.pt`는 4,189,809 bytes, SHA-256
  `f9bbb4ec232baa5d3bdd570eb19ba127b42be468af1bc03d40c4e064a59cb463`다.
- checkpoint를 다시 load한 online state hash가 final model과 일치하고 deterministic probe도
  재현됐다.
- validation 중 optimizer step, replay size, transition count delta는 모두 0이다.
- 600개 decision 전부 exact matching과 reward conservation을 통과했다.
- 281,870 PhysX step과 299 reset이 finite했고 navigation root teleport는 0회다.

## 6. corrected 정량 결과

### 에피소드 결과

| Phase | episode return m² (평균±표준편차) | median / min / max | final coverage (평균±표준편차) | coverage gain 평균 |
|---|---:|---:|---:|---:|
| Train 240 | 14.0675 ± 7.3281 | 13.225 / 0 / 64.57 | 0.5814 ± 0.1006 | 0.05970 |
| Held-out 60 | 12.8957 ± 7.2824 | 11.785 / 0 / 32.96 | 0.5822 ± 0.1043 | 0.05537 |

Train에는 epsilon exploration이 포함되고 held-out spawn 분포도 다르므로 두 평균의 차이를
일반화 gap이나 정책 개선으로 해석하지 않는다.

### 행동과 물리 실행

| 항목 | Train | Held-out |
|---|---:|---:|
| IDLE / 전체 robot action | 685 / 1,920 (35.68%) | 139 / 480 (28.96%) |
| all-IDLE decision | 23 / 480 | 7 / 120 |
| 음수 reward decision | 0 | 0 |
| nonzero-wheel decision | 457 | 113 |
| 평균 team travel / episode | 2.9863 m | 3.3160 m |
| max per-control displacement | 0.11023 m | 0.01853 m |

IDLE은 오류가 아니라 robot-private matching column이다. 다만 후속 알고리즘 비교에서는
IDLE 비율과 all-IDLE collapse를 반드시 함께 보고해야 한다.

### optimizer telemetry

| 지표 | 값 |
|---|---:|
| Loss 평균 / median / 범위 | 56.556 / 53.582 / 12.002~226.539 |
| 첫 20 update loss 평균 | 54.102 |
| 마지막 20 update loss 평균 | 81.370 |
| mean absolute TD error 평균 | 5.7922 |
| raw gradient norm 평균 / 범위 | 306.702 / 136.804~657.599 |
| clip hit | 465 / 465 (100%) |

Loss와 TD error는 finite지만 마지막 20개 loss가 첫 20개보다 낮아지지 않았고, 모든 update가
clip=10에 걸렸다. 따라서 수렴으로 판정하지 않는다. 보정 전보다 raw gradient 규모는 낮아졌지만
effective update는 계속 clipped direction/scale에 의존한다.

### early/late 20개 scenario — 서술용

| 지표 | Early 20 | Late 20 |
|---|---:|---:|
| episode return 평균 | 11.4330 m² | 17.8425 m² |
| coverage gain 평균 | 0.04893 | 0.07587 |
| final coverage 평균 | 0.51680 | 0.67856 |

후반 값이 높지만 scenario 순서, 초기 coverage와 epsilon 변화가 동시에 달라진다. 이것을
독립적인 learning effect나 통계적 유의성으로 해석하면 안 된다.

## 7. 보정 전 TERRA-029와 비교

| Held-out 지표 | 보정 전 TERRA-029 | corrected TERRA-051 | 차이 |
|---|---:|---:|---:|
| return 평균 | 40.0180 m² | 12.8957 m² | -27.1223 m² |
| final coverage 평균 | 0.58090 | 0.58218 | +0.00128 |
| coverage gain 평균 | 0.07813 | 0.05537 | -0.02276 |
| team travel 평균 | 2.5465 m | 3.3160 m | +0.7695 m |
| IDLE 비율 | 38.96% | 28.96% | -10.00%p |
| all-IDLE decision | 12 / 120 | 7 / 120 | -5 |
| raw gradient 평균 | 738.340 | 306.702 | -431.638 |

가장 중요한 해석은 final coverage 평균이 거의 같고(+0.13%p), corrected policy가 더 많이
움직였지만 return은 낮아졌다는 점이다. 이는 “새 환경이 더 나쁘다”는 단독 증거가 아니다.
벽 collision/render composition, never-tip cadence, 물리 step 수와 sensor endpoint 분류가
달라져 reward/coverage trajectory의 생성 과정 자체가 바뀌었다. TERRA-029를 성능 기준으로
혼합하지 않고 TERRA-051부터 corrected 실험 계보를 시작해야 한다.

Train final coverage는 0.5478에서 0.5814로 높아졌지만, 같은 이유로 교정 전후 차이를 알고리즘
향상으로 주장하지 않는다.

## 8. 그래프 판독

`training_learning_curves.png`는 reward 분산, 후반으로 높아지는 20-scenario coverage mean,
감쇠하는 epsilon과 진동하는 loss, clip=10보다 항상 큰 raw gradient를 보여 준다.

`held_out_validation.png`는 held-out reward 평균 12.90과 scenario별 분산, coverage histogram,
team travel과 coverage gain의 산점도, train/held-out reward boxplot을 보여 준다. 두 PNG를
원해상도로 시각 검수했고 축·범례·패널 누락이나 잘림은 없었다.

## 9. 교정 이력

| Task | 상태 | 발견/교정 |
|---|---|---|
| TERRA-033~046 | PARTIAL 계열 | exact D6, force drive, body torque, axis mask, substep projection이 upright/locomotion 동시 gate에 실패 |
| TERRA-035 | PASS | collision-only physical root와 collision-disabled textured visual root로 벽 복원 |
| TERRA-047 | PASS | LoCoBot projection을 15 Hz control boundary로 옮겨 upright+locomotion 통과 |
| TERRA-048 | PASS | corrected high-level two-decision stack runner/verifier 통과 |
| TERRA-049 | PARTIAL | 새 run ID가 pre-AppLauncher allowlist에서 차단되어 simulation 전 중단 |
| TERRA-050 | PASS | TERRA-051 prefix만 추가하고 full protocol guard 보존 |
| TERRA-051 | PASS | fresh 240/60 corrected full 학습·검증·plot·독립 verifier 완료 |

실패한 D6/torque 후보는 production에 남기지 않았다. TERRA-051은 중간 checkpoint를 이어받지
않고 TR000부터 fresh model로 실행했다.

## 10. 산출물

| 산출물 | 위치/식별자 |
|---|---|
| 학습 root | `runs/active_exploration/isaac3d_joint_q_full_training/TERRA-051_20260825-120000KST/` |
| 검증 root | `results/active_exploration/isaac3d_joint_q_full_validation/TERRA-051_20260825-120000KST/` |
| 최종 checkpoint | `checkpoint.pt`, 4,189,809 bytes, SHA-256 `f9bbb4ec...59cb463` |
| checkpoint state | SHA-256 `64ca957f...be31612c` |
| 학습 summary | `summary.json`, SHA-256 `24d5d355...bd9e03e` |
| 검증 summary | `summary.json`, SHA-256 `7670eb3e...e4cc30a` |
| 학습 trace | `training_decisions.jsonl`, `training_episodes.jsonl`, `updates.jsonl` |
| 검증 trace | `validation_decisions.jsonl`, `validation_episodes.jsonl` |
| 학습 그래프 | `figures/training_learning_curves.png`, SHA-256 `de6e31af...8182a3d` |
| 검증 그래프 | `figures/held_out_validation.png`, SHA-256 `8106668b...b2f9f6d` |
| corrected checkpoint 영상 | `results/active_exploration/isaac3d_checkpoint_recordings/TERRA-032_TERRA-051_20260825-125500KST/checkpoint_episode.mp4`, SHA-256 `824d502d...ead3d44` |
| 독립 verifier | `isaac_marl/tools/verify_isaac3d_joint_q_full_training.py` |

## 11. 재현 방법

Canonical repository root에서 실행한다. 현재 runner는 corrected authorized prefix를 요구하므로
`<UNIQUE_TERRA-051_ID>`는 `TERRA-051_`로 시작하고 기존 output과 겹치지 않아야 한다.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$repo = (Resolve-Path '.').Path
$id = 'TERRA-051_<UNIQUE_TIMESTAMP>'
$py = 'C:\Users\minjs\anaconda3\envs\env_isaaclab\python.exe'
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
  --run-root "$repo/runs/active_exploration/isaac3d_joint_q_full_training/$id" `
  --validation-root "$repo/results/active_exploration/isaac3d_joint_q_full_validation/$id" `
  --run-id $id --experiment-id EXP-007 --device cuda:0 --headless

& $py -B isaac_marl/tools/plot_isaac3d_joint_q_full_training.py `
  --run-root "$repo/runs/active_exploration/isaac3d_joint_q_full_training/$id" `
  --validation-root "$repo/results/active_exploration/isaac3d_joint_q_full_validation/$id"

& $py -B isaac_marl/tools/verify_isaac3d_joint_q_full_training.py `
  --repository-root $repo `
  --run-root "$repo/runs/active_exploration/isaac3d_joint_q_full_training/$id" `
  --validation-root "$repo/results/active_exploration/isaac3d_joint_q_full_validation/$id"
```

Checkpoint 실제 실행 녹화 모듈은 이미 구현돼 있다.
`isaac_marl/tools/record_isaac3d_joint_q_checkpoint.py`가 held-out physical replay와 H.264/PNG
trace를 만들고, `verify_isaac3d_checkpoint_recording.py`가 독립 검증한다. 인자와 산출물 계약은
`docs/research/007_GUIDE_CHECKPOINT_PHYSICAL_RECORDING.md`에 있다. TERRA-051 VA000 corrected replay는
두 source action, coverage/reward/travel, 998 PhysX step, 244 RGB frame과 H.264 계약을 정확히
재현해 runner와 independent verifier가 모두 PASS했다.

## 12. 주의사항과 다음 단계

1. 가장 먼저 baseline optimizer ablation을 독립 변경으로 수행한다. 현재 trace가 제안한
   후보는 lr `3.333e-5`/clip 10, lr `1e-4`/clip 25, 또는 lr `5e-5`/clip 20이다. 한 번에
   하나만 바꾸고 held-out validation으로 선택해야 한다.
2. 그 다음 고정 physical budget과 동일 split에서 최소 여러 seed를 실행해 평균과 분산을
   만든다. 한 seed TERRA-051은 비교 표의 참고 baseline이지 통계적 기준선이 아니다.
3. 새 알고리즘 비교에는 return/coverage뿐 아니라 IDLE 비율, all-IDLE, travel, collision,
   reset, gradient/TD, wall/never-tip contract를 동일하게 기록한다.
4. scenario당 2 decision은 long-horizon 협동을 대표하지 않는다. horizon 확대는 계산비용과
   timeout/reset 계약을 다시 고정하는 별도 실험이다.
5. RRT replacement, 새 policy objective, learned low-level controller는 서로 분리된 변경으로
   구현해야 한다.
6. TERRA-029와 EXP-004 checkpoint를 corrected 3D 초기값이나 성능 기준으로 사용하면 안 된다.

## 13. TERRA-059 long-horizon 결과와 판정

### 13.1 실행 완결성과 판정

`TERRA-059_FULLR2_20260825-143400KST`는 D-042의 12-decision/96-second lifecycle로 fresh
model을 학습하고 held-out 검증까지 완료했다. 학습/검증은 240/60 scenario, 2,880/720
high-level decision, 1,697,990 PhysX step, 2,865 Adam update다. validation 중 optimizer,
replay, transition delta는 모두 0이고 exact matching invalid는 0이다. 외부 2D 환경과
navigation root teleport도 0이다.

runner summary는 performance gate 실패를 정직하게 `PARTIAL`로 기록했다. 독립 long-horizon
verifier도 구조·checkpoint·lifecycle을 읽은 뒤 아래 세 이유로 `FAILED`를 반환했다.

1. runner/validation summary가 `PASS`가 아니라 `PARTIAL`이다.
2. runner check 중 `validation_mean_coverage_gate`가 false다.
3. held-out 평균 final coverage가 0.80 미만이다.

이는 artifact corruption이나 실행 실패가 아니라 **사전 선언한 성능 gate 실패**다. checkpoint,
manifest, count, split isolation, terminal semantics에 대한 별도 verifier 오류는 없었다. 검토 verdict는
`REVISE`, task status는 `PARTIAL`이다.

### 13.2 Coverage와 reward

| Phase | initial coverage 평균 | final coverage 평균±표준편차 | gain 평균 | return 평균 | >=0.80 | >=0.90 | >=0.99 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Train 240 | 0.52169 | 0.63831 ± 0.10544 | +0.11663 | 27.4465 m² | 10 | 0 | 0 |
| Held-out 60 | 0.52681 | 0.67170 ± 0.10234 | +0.14490 | 34.2507 m² | 7 | 0 | 0 |

Held-out 최솟값/최댓값은 `0.40309/0.87588`이고 60개 모두 96-second time limit으로
끝났다. 평균은 TERRA-051의 corrected held-out `0.58218`보다 `+0.08952` 높지만, gate까지
`-0.12830` 부족하다. 0.99 성공 threshold는 mean gate와 별개이며 이번 실행에서는 train과
held-out 모두 0회다.

학습 순서 60개 단위 final coverage 평균은 `0.56676 → 0.60794 → 0.66954 → 0.70902`다.
하지만 같은 구간 initial coverage도 `0.46220 → 0.49376 → 0.54684 → 0.58396`으로 올라간다.
coverage gain은 `0.10456 → 0.11418 → 0.12270 → 0.12506`으로 더 완만하게 증가하므로,
final coverage 상승 전체를 policy learning effect로 해석하지 않는다.

### 13.3 IDLE, motion, candidate feasibility

| 지표 | Train | Held-out |
|---|---:|---:|
| robot action | 11,520 | 2,880 |
| private IDLE | 1,779 (15.44%) | 247 (8.58%) |
| all-IDLE decision | 75 / 2,880 | 0 / 720 |
| nonzero-wheel decision | 2,805 / 2,880 | 720 / 720 |
| 평균 team travel/episode | 18.5372 m | 19.8528 m |
| 평균 real candidate slots | 17.353 | 17.611 |
| 평균 valid robot-candidate edges | 37.940 | 38.714 |
| invalid exact matching | 0 | 0 |
| timed-out / arrived / idle robot-option | 9,732 / 9 / 1,779 | 2,632 / 1 / 247 |

held-out에서 all-IDLE collapse는 재현되지 않았고 모든 decision이 wheel target을 만들었다.
따라서 이번 낮은 coverage의 직접 원인을 “candidate가 모두 사라져 정지했다”로 볼 수 없다.
반면 non-IDLE held-out robot-option 2,633개 중 arrival은 1회뿐이고 2,632개가 8초 timeout이다.
이는 선택된 목표가 대부분 option 안에 완주되지 않으며 policy가 각 8초 이동 중 얻는 scan
증가에 의존한다는 뜻이다. 이는 관측 사실이며, timeout 자체가 원인인지 goal-value ranking이
원인인지는 후속 분리 실험 없이 확정하지 않는다.

### 13.4 Optimizer 진단과 후속 알고리즘 선택 근거

| 지표 | 전체 2,865 update | 첫 500 | 마지막 500 |
|---|---:|---:|---:|
| loss 평균 | 18.5666 | 14.8946 | 19.7956 |
| mean absolute TD error | 2.4509 | 1.9949 | 2.5738 |
| predicted joint Q 평균 | 43.6553 | 7.0260 | 75.8910 |
| TD target 평균 | 45.0791 | 8.7517 | 76.8953 |
| raw gradient norm 평균 | 152.4854 | 114.1183 | 219.8049 |
| clip hit | 2,852/2,865 (99.55%) | 495/500 | 500/500 |

후반 predicted Q와 target이 함께 크게 상승하고, loss/TD error/gradient가 감소하지 않으며,
마지막 500 update는 전부 clip=10에 걸렸다. 이것만으로 scalar Q overestimation을 수학적으로
증명할 수는 없지만, 현재 target의 max-selection과 target evaluation 결합을 분리할 충분한
실험 근거다.

TERRA-072에서 다음 단일 알고리즘 변경을 actor-critic이 아닌 **exact-matching Double DQN**으로
구현했다. online network가 다음 상태의 exact matching column을 고르고 target network가 그 고정
column의 joint Q를 평가하게 하여 선택과 평가를 분리한다. action representation, private IDLE,
order-independent exact matching, physical controller, reward와 240/60 split은 바꾸지 않았다.
서로 다른 online/target table을 사용한 단위 검증에서 online-selected columns의 selector value
`19`와 target-evaluated value `3`이 정확히 분리됐고, 전체 pure suite 820개가 통과했다.
이는 단순 learning-rate/clip 조정이 아니라 TD target 알고리즘 변경이며 D-015의 미감사 joint
action probability 문제를 도입하지 않는다. 새 실행은 fresh 3D model이어야 하고 TERRA-051,
TERRA-059 또는 EXP-004 checkpoint를 초기값으로 재사용하지 않는다.

### 13.5 산출물

| 산출물 | 경로/식별자 |
|---|---|
| 학습 root | `runs/active_exploration/isaac3d_joint_q_full_training/TERRA-059_FULLR2_20260825-143400KST/` |
| held-out root | `results/active_exploration/isaac3d_joint_q_full_validation/TERRA-059_FULLR2_20260825-143400KST/` |
| checkpoint | SHA-256 `ed9f0229e7e978211d489013957298bff17e4b09d6425616529cc1c4ce451277` |
| checkpoint state | SHA-256 `f47c703fc677bb92461518b972daf23e37d239485664d9a4a6dc4c0aebe9a714` |
| 독립 verifier | `isaac_marl/tools/verify_isaac3d_joint_q_long_horizon_training.py` |
| 평가 task | `docs/research/logs/TASK-TERRA-071_long-horizon-full-result-review_20260825-191850+0900.md` |

Vendor tree는 canonical snapshot과 207 files / 190,884,990 bytes가 정확히 일치했고 missing,
extra, mismatch는 모두 0이다. map과 robot/world USD 외관은 변경되지 않았다.

## 14. TERRA-072 exact-matching Double DQN 전체 결과

### 14.1 실행 완결성과 acceptance 판정

`TERRA-072_DDQN_FULL_20260825-193112KST`는 fresh 3D model에서 240 train/60 held-out
scenario, 2,880/720 high-level decision, 2,865 Adam update, 1,668,710 PhysX step을 완료했다.
validation 중 optimizer/replay/transition 증가는 0이고 exact matching invalid, 외부 2D 실행,
navigation root-pose teleport는 모두 0이다. checkpoint는 reload 후 state hash까지 일치했다.

그럼에도 runner status는 `PARTIAL`, 독립 verifier status는 `FAILED`다. 이는 실행 중단이나
artifact 손상이 아니라 다음 두 사전 선언 gate의 실패다.

1. held-out mean final coverage `0.6804323`은 acceptance gate `0.80`보다 `0.1195677`
   낮다.
2. 0.99 success는 train `0/240`, held-out `0/60`이다.

또한 train control interval 하나의 최대 변위가 `0.259702 m`로 runner의 엄격한
`<0.25 m` navigation-displacement check를 넘었다. `runtime_root_pose_teleports=0`이므로 이를
root teleport라고 부르지 않는다. TR147 decision 10에서 네 로봇 모두 real option을 8초 동안
실행한 중 단 한 control interval에서 관측된 변위 outlier이며, 다음으로 큰 값은
`0.129860 m`다. 성능 gate와 별도로 execution check 한 개가 실패했으므로 이 결과의 review
verdict도 `REVISE`다.

### 14.2 DQN 대비 coverage와 success

두 실행은 동일 held-out split의 initial coverage 평균 `0.526805`를 사용하므로 한 seed 안의
descriptive comparison은 가능하다. 다만 다중 seed 통계나 알고리즘 우월성 주장은 아니다.

| Held-out 지표 | TERRA-059 DQN | TERRA-072 Double DQN | 차이 |
|---|---:|---:|---:|
| final coverage 평균 | 0.671702 | 0.680432 | +0.008731 |
| final coverage 표준편차 | 0.102344 | 0.097886 | -0.004459 |
| coverage gain 평균 | 0.144897 | 0.153628 | +0.008731 |
| return 평균 | 34.2507 m² | 35.6857 m² | +1.4350 m² |
| coverage >=0.80 | 7/60 | 8/60 | +1 episode |
| coverage >=0.90 / >=0.95 / >=0.99 | 0 / 0 / 0 | 0 / 0 / 0 | 변화 없음 |

Double DQN held-out final coverage 최솟값/최댓값은 `0.413239/0.875516`이고 60개 모두
96-second time limit으로 끝났다. train final coverage는 `0.639375±0.107670`, coverage gain은
`0.117688`, return은 `27.4502 m²`다. DQN보다 held-out 평균이 `0.873 percentage point`
상승했지만 acceptance gap `11.957 percentage point`를 닫지 못했다.

### 14.3 IDLE, motion, option status

| Held-out 지표 | TERRA-059 DQN | TERRA-072 Double DQN |
|---|---:|---:|
| private IDLE | 247/2,880 (8.58%) | 138/2,880 (4.79%) |
| all-IDLE decision | 0/720 | 0/720 |
| nonzero-wheel decision | 720/720 | 720/720 |
| 평균 team travel/episode | 19.8528 m | 20.2705 m |
| 평균 real candidate slots | 17.611 | 18.129 |
| 평균 valid robot-candidate edges | 38.714 | 38.881 |
| disconnected candidate edges/decision | 9.236 | 11.068 |
| timed-out / arrived / idle robot-option | 2,632 / 1 / 247 | 2,733 / 9 / 138 |

Double DQN은 held-out IDLE을 줄이고 arrival을 1회에서 9회로 늘렸지만, non-IDLE option이
늘면서 timeout도 2,733회로 늘었다. all-IDLE collapse나 zero-wheel decision은 없으므로 낮은
coverage를 정책 정지로 설명할 수 없다. 반대로 대부분의 real option이 8초 안에 도착하지
못하는 현상은 여전히 지배적이다.

### 14.4 Q, TD, gradient와 clipping

| 전체 2,865 update | TERRA-059 DQN | TERRA-072 Double DQN |
|---|---:|---:|
| loss 평균 | 18.5666 | 15.8605 |
| mean absolute TD error | 2.4509 | 2.2984 |
| predicted joint Q 평균 | 43.6553 | 37.3522 |
| TD target 평균 | 45.0791 | 38.6255 |
| raw gradient norm 평균 | 152.4854 | 199.6957 |
| raw gradient norm 최댓값 | 1,089.133 | 2,257.616 |
| clip hit | 2,852/2,865 (99.55%) | 2,851/2,865 (99.51%) |

마지막 500 update에서 DQN/Double DQN loss는 `19.7956/15.0524`, predicted joint Q는
`75.8910/54.3370`으로 Double DQN이 더 낮다. 그러나 raw gradient norm은
`219.8049/428.9742`로 오히려 커졌고 두 실행 모두 마지막 500 update 전체가 clip에 걸렸다.
Double DQN의 전체 online-selector minus target-evaluator gap 평균은 `+0.3627`, absolute gap
평균은 `0.5808`로 선택/평가 분리가 실제 telemetry에 기록됐다. 즉 scalar Q/loss/TD의 완화는
관측됐지만 optimizer saturation은 해결되지 않았다.

### 14.5 최종 판정과 산출물

| 항목 | 결과 |
|---|---|
| 240/60 protocol | 완료 |
| held-out mean coverage >=0.80 | **FAIL: 0.680432** |
| held-out success threshold 0.99 | **FAIL: 0/60** |
| independent verifier | `FAILED` (선언 gate와 runner check 실패) |
| evidence-review verdict | `REVISE` |
| vendor integrity | PASS, 207 files / 190,884,990 bytes |

| 산출물 | 경로/식별자 |
|---|---|
| 학습 root | `runs/active_exploration/isaac3d_joint_q_full_training/TERRA-072_DDQN_FULL_20260825-193112KST/` |
| held-out root | `results/active_exploration/isaac3d_joint_q_full_validation/TERRA-072_DDQN_FULL_20260825-193112KST/` |
| checkpoint file | SHA-256 `75e326402bc282412376ba6774a5a79821f1b53c988a46232e217a656c23842d` |
| checkpoint state | SHA-256 `9927192fd3745ff0fb5f60603b3807fc5f9820fa61c46838691f63a26ab6b03a` |
| train summary | SHA-256 `4a9844784187f3cbd7af5ea45de0396d294ce38db76d7e1dcabe8d8e9d0aa263` |
| validation summary | SHA-256 `9226b07138679c7e0157a2ec51f064f9a7be9de51d41bd6dd569a1030e17a9c9` |
| 검토 task | `docs/research/logs/TASK-TERRA-074_double-dqn-full-result-review_20260826-000744+0900.md` |

이번 검토는 새 알고리즘 구현이나 새 training 실행을 승인하지 않는다. map, robot/world
appearance, runtime code/config와 완결된 run artifact는 변경하지 않았다.
