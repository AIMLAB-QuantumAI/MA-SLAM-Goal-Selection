# Isaac 3D exact-matching Joint-Q 학습 전 모델 I/O 명세

## 1. 이번 검토에서 고정한 사항

다음 long-horizon Isaac 3D 학습 실험의 성공 종료 조건은 아래와 같다.

```text
terminated = (post_option_reachable_free_coverage >= 0.99)
```

- coverage는 3D RayCaster 결과를 ground plane으로 투영한 belief에서
  `reachable FREE cell / reachable denominator cell`로 계산한다
  (`occupancy_projection.py:225-238`).
- 검사는 각 high-level option의 물리 실행이 끝나고 새 RayCaster scan을 occupancy에 합친 뒤
  수행한다.
- 현재 POHANG reachable component는 22,268 cell, 222.68 m²다. 따라서 최소 22,046 cell,
  220.46 m²가 FREE로 관측되어야 하며 실제 최소 통과 fraction은 `0.9900305371`이다.
- coverage가 0.99에 도달하면 `terminated=True`다. 별도로 정한 physical-time/decision/resource
  한계를 먼저 소진하면 `truncated=True`이며 성공이 아니다.
- 같은 decision boundary에서 두 조건이 동시에 성립하면 coverage 성공을 우선하여
  `terminated=True`, `truncated=False`로 기록한다.
- terminal snapshot을 replay에 저장한 뒤 explicit reset한다. auto-reset은 하지 않는다.
- canonical/historical `COVER_THRESH=0.95`는 변경하지 않는다. `spec-sync` 결과 외부 canonical
  config와 `shared_spec.py`는 모두 0.95로 동기화되어 있다. 0.99는 이번 실험의 task rule이다.
- 이번 변경은 success bonus나 reward 변경을 자동으로 의미하지 않는다.

이동 option은 D-041에 따라 robot별 4-neighbor BFS 경로, 0.6 m lookahead 비례 body controller,
physical PD wheel actuation을 유지한다. 기본 `stop_on_obstacle_contact=False`에서는 로봇/벽
접촉 telemetry가 option을 즉시 종료하거나 reward/model input으로 들어가지 않으며, wheel
command와 physical elapsed time이 도착·IDLE·경로 무효·option timeout까지 계속 누적된다.
다만 물리 collider와 collision response는 유지되므로 벽을 통과하는 ghost dynamics는 아니다.

TERRA-051 historical mode는 fixed 2-decision lifecycle을 그대로 보존한다. TERRA-058이
`TERRA-059_*` 전용 overlay에 이 규칙을 구현했고, TERRA-059 full run과 독립 verifier에서
240/60 episode lifecycle 및 terminal telemetry가 실행 검증됐다. 따라서 아래 I/O는 더 이상
미구현 사전 계약이 아니라 TERRA-059 long-horizon 실행 계약이다.

## 2. 전체 데이터 흐름

```text
Isaac RayCaster + exact robot poses
  -> ground occupancy / shared frontier K=32 / robot-candidate paths
  -> Decision3DSnapshot C1 (full 3D contract)
  -> L=1 adapter (실제 network-consumed 6/4/3 front slices)
  -> FactorizedJointQNetwork
       candidate_q: (E,4,32)
       idle_q:      (E,4)
  -> matching W: (E,4,36)
  -> exact one-to-one matching columns: (E,4)
  -> external high-level actions: (E,4), values 0..32
  -> deterministic differential-drive follower
  -> physical wheel commands / PhysX / next RayCaster observation
```

`E`는 parallel environment batch다. 현재 physical runner는 `E=1`, 로봇 수 `R=4`, 후보 수
`K=32`다. Network는 high-level goal/IDLE utility만 학습하며 wheel command를 출력하지 않는다.

## 3. 환경이 구성하는 full C1 snapshot

`Decision3DSnapshot`의 frozen public shape는 다음과 같다
(`active3d/contracts.py:137-144`). 모든 float tensor는 같은 dtype/device를 사용하고 mask는
`torch.bool`이다.

| Field | Full C1 shape | 내용 |
|---|---:|---|
| `pair_features` | `(E,4,32,8)` | robot-candidate 관계 8개 |
| `candidate_features` | `(E,32,6)` | 공유 candidate 특성 6개 |
| `candidate_slot_mask` | `(E,32)` | 실제 candidate slot 여부 |
| `candidate_valid_mask` | `(E,4,32)` | robot별 path-valid candidate |
| `map_features` | `(E,4,128,128)` | `[free, unknown, occupied, robots]` |
| `scalars` | `(E,4,4)` | `[known_frac, frac_time, total_dist_norm, cur_layer_norm]` |
| `robot_type` | `(E,4,2)` | LoCoBot/Stretch one-hot |
| `scan` | `(E,4,16)` | robot별 16-sector normalized minimum range |

Full C1의 feature 순서는 다음과 같다.

- Pair 8: `rel_x, rel_y, path_cost, reachable, bearing_cos, bearing_sin, same_layer,
  layer_transitions`.
- Candidate 6: `info_gain_norm, real_candidate, nearest_robot_dist, openness, layer_idx,
  is_stair_portal`.
- Scalar 4: `known_frac, frac_time, total_dist_norm, cur_layer_norm`.

## 4. 실제 joint-Q가 소비하는 입력

현재 학습 모델은 L=1 adapter가 full C1의 앞부분만 slice한다
(`central_q/adapter.py:49-51`, `87-92`). 아래가 **실제 network input**이다.

| Network input | Shape | dtype | 실제 값/정규화 | 사용 위치 |
|---|---:|---|---|---|
| `pair_features` | `(E,4,32,6)` | float32 | `dx/18`, `dy/18`, path-cost/18, reachable, bearing cos/sin | pair encoder |
| `candidate_features` | `(E,32,4)` | float32 | local unknown/121, real-slot, nearest robot distance/18, local openness | candidate encoder |
| `candidate_slot_mask` | `(E,32)` | bool | 실제 frontier slot | candidate pooling |
| `candidate_valid_mask` | `(E,4,32)` | bool | reachable path가 있고 cost <=18 m | valid-pair pooling + matching mask |
| `map_features` | `(E,4,128,128)` | float32 | binary free/unknown/occupied/robot raster | convolution map encoder |
| `scalars` | `(E,4,3)` | float32 | coverage, elapsed fraction, cumulative distance/18 clipped | robot encoder |
| `robot_type` | `(E,4,2)` | float32 | `[1,0]` LoCoBot, `[0,1]` Stretch | robot encoder |
| `scan` | `(E,4,16)` | float32 | sector min range / robot-specific LiDAR max range | robot encoder |

`training_bridge.py:66-80`에서 full C1을 구성하며 `known_fraction`, `elapsed_fraction`,
`cumulative_distance/18`을 명시적으로 넣는다. Candidate provider가 compact snapshot에 잠시 넣는
`budget_fraction/valid_fraction/min_cost` scalar는 이 경계에서 교체되므로 network가 직접
소비하지 않는다.

### 현재 adapter가 버리는 C1 field

single-layer 초기 3D 학습에서는 다음 5개를 network에 전달하지 않는다.

- `pair_features[...,6:8]`: `same_layer`, `layer_transitions`
- `candidate_features[...,4:6]`: `layer_idx`, `is_stair_portal`
- `scalars[...,3]`: `cur_layer_norm`

현재 모든 robot/candidate가 ground layer에 있으므로 값은 상수지만, 향후 multi-floor 모델은
이 adapter와 network input width를 변경하지 않으면 layer 정보를 학습할 수 없다.

### model input이 아닌 것

다음 값은 physical runtime이나 controller에는 사용되지만 현재 Joint-Q의 직접 입력은 아니다.

- RGB frame, raw 360/270-beam LiDAR 배열, hit XYZ
- absolute robot world pose, linear/angular velocity, wheel velocity/target
- contact force/collision state, never-tip projection량
- candidate world XY와 전체 path cell sequence
- robot별 goal-arrival/timeout/blocked terminal reason

Absolute geometry는 relative candidate features, map raster 및 scan에 간접적으로만 반영된다.

## 5. Network 구조와 raw 출력

현재 모델 ID는 `FACTORIZED-MATCHING-JOINT-Q-V1`, 기본 parameter 수는 `254,738`개다. 기본
embedding/fusion/head width는 `64/128/128`이다.

- robot encoder input: scalar 3 + robot type 2 + scan 16 = 21
- candidate encoder input: 4
- pair encoder input: 6
- map encoder input: `(4,128,128)` convolution
- shared global context: map, mean robot embedding, masked mean candidate embedding
- candidate/IDLE head는 모든 robot/candidate에 weight를 공유한다. Robot index embedding은 없다.

| Raw model output | Shape | 의미 |
|---|---:|---|
| `candidate_q` | `(E,4,32)` | robot `r`가 shared candidate `k`를 맡는 unary Q utility |
| `idle_q` | `(E,4)` | robot `r`의 private IDLE unary Q utility |

두 출력은 finite float이며 **unmasked**다 (`factorized_joint_q.py:329-351`). Invalid candidate도
Q는 계산되지만 뒤 matching 단계의 `candidate_valid_mask`로 선택에서 제외된다. `candidate_q`는
candidate 확률 분포가 아니며 softmax output도 아니다.

## 6. Exact matching과 실행 출력

Network output은 다음 matching matrix로 변환된다.

| Tensor | Shape | 내용 |
|---|---:|---|
| `W/utilities` | `(E,4,36)` | 앞 32열 candidate Q + 뒤 4열 private IDLE Q |
| `valid_mask` | `(E,4,36)` | candidate path validity + 4×4 identity private-IDLE mask |
| `selected_columns` | `(E,4)` int64 | exact injective maximum-weight matching 결과 |
| `selected_joint_q` | `(E,)` | 선택된 4개 unary Q의 합 |
| `external_actions` | `(E,4)` int64 | candidate `0..31`, IDLE `32` |
| `idle_mask` | `(E,4)` bool | private IDLE 선택 여부 |

앞 32열은 공유되므로 동일 candidate를 두 robot이 동시에 선택할 수 없다. 뒤쪽에서 robot `i`는
오직 column `32+i`만 사용할 수 있다 (`matching_problem.py:201-215`, `368-400`). 모든 private
IDLE column은 실행 action `32`로 decode한다.

`external_actions`는 goal/world path lookup에 사용되고 deterministic goal follower가 15 Hz
control boundary마다 left/right wheel rad/s를 만든다. Wheel command는 model output이 아니다.

## 7. Replay/학습 입력과 TD 출력

한 high-level transition의 learner 입력은 다음과 같다.

| Field | Shape | 의미 |
|---|---:|---|
| `state` | 위 network-consumed snapshot | decision 전 상태 |
| `selected_matching_columns` | `(E,4)` int64 | external action이 아니라 private-IDLE identity를 보존한 column |
| `reward_per_robot` | `(E,4)` float32 | team reward를 robot 4개에 분배한 값 |
| `next_state` | 위 network-consumed snapshot | post-option terminal 포함 다음 상태 |
| `terminated` | `(E,)` bool | 이번 실험에서는 post-option coverage >=0.99 |
| `truncated` | `(E,)` bool | coverage 미달 상태에서 resource/time horizon 소진 |

현재 learner는 다음을 사용한다 (`joint_q_learning.py:473-478`).

```text
team_reward = reward_per_robot.sum(dim=1)
done = terminated | truncated
target = team_reward + gamma * (~done) * next_max_joint_q
loss = mean((predicted_joint_q - target)^2)
gamma = 0.99
```

단, trainer의 `time_limit_bootstrap=True`이면 true truncation은 telemetry/replay에 보존하되 TD
batch에는 `truncated=False`를 전달하여 time-limit boundary에서 bootstrap을 유지한다
(`central_q/replay.py:320-377`). Coverage termination은 항상 bootstrap을 끈다.

TERRA-072 successor는 동일 scalar utility와 replay/reward/done 계약을 유지하면서 next-state
target만 exact-matching Double DQN으로 바꾼다.

```text
next_columns = ExactMatching(Q_online(next_state))
next_joint_q = GatherAndSum(Q_target(next_state), next_columns)
target = team_reward + gamma * (~done) * next_joint_q
```

online network는 order-independent exact matching column을 **선택**하고 target network는 그
고정 column을 **평가**한다. private IDLE identity를 포함한 `(E,R,K+R)` column 계약을 그대로
사용하며 actor-critic probability나 softmax joint distribution을 도입하지 않는다. 기존
TERRA-051/TERRA-059 run prefix는 `target_estimator=dqn`으로 보존되고 TERRA-072 prefix만
`target_estimator=double_dqn`, model ID `FACTORIZED-MATCHING-DOUBLE-DQN-V1`을 사용한다.

## 8. TERRA-059 학습 lifecycle 구현 상태

TERRA-058에서 기존 TERRA-051 모드는 보존하고 `TERRA-059_*` 전용 장기 lifecycle을
runner와 독립 verifier에 연결했다.

| Gate | 현재 상태 | 다음 구현 acceptance |
|---|---|---|
| 0.99 termination | TERRA-059 구현 | post-option gate, success precedence, terminal snapshot/flags, verifier test |
| long-horizon cap | TERRA-059 구현 | 최대 96 physical seconds 또는 12 decisions; sub-threshold truncation |
| `elapsed_fraction` | TERRA-059 구현 | cumulative episode physical seconds / 96, `[0,1]` clip |
| reward/coverage numerator | current reward는 전체 known-free, termination은 reachable-free | 유지 또는 정합 변경을 별도 결정하고 manifest에 명시 |
| train ordering | compact/medium/dispersed block order | deterministic stratum interleaving을 별도 task로 구현 |
| terminal telemetry | TERRA-059 구현 | threshold/coverage, terminated/truncated, end reason, physical time, decisions 기록 |
| model map scale | C1 문서 `CELL3D=0.20` 대 production belief 0.1 m + 180×260→128×128 sampling | 실제 raster scale을 contract에 정확히 명시하거나 model input을 수정하는 별도 task |

특히 reward와 termination numerator가 다른 상태는 모델 I/O에서 의도하지 않은 목표 차이를
만든다. 이번 task는 reward를 변경하지 않으며, 후속 단일 변경에서 명시적으로 결정해야 한다.

## 9. 이번 검토의 범위

- 변경됨: 다음 실험의 0.99 success termination 연구 결정과 이 I/O 문서.
- 변경되지 않음: network architecture/weights, candidate generation, matching, reward, controller,
  map, robot model/appearance, canonical 0.95, checkpoint 및 TERRA-051 artifacts.
- 실행하지 않음: training, evaluation, simulation, rollout, Isaac/PhysX.

TERRA-059 실행 전 pure regression/spec/vendor/preflight는 TERRA-058에서 통과했고,
`TERRA-059_FULLR2_20260825-143400KST`가 240/60 물리 protocol을 완주했다. held-out mean final
coverage는 `0.6717015`, 0.99 성공은 `0/60`이므로 0.80 gate 미달 결과를 `PARTIAL`로 유지한다.
후속 단일 변경은 exact-matching Double DQN이며 상세 근거와 전체 결과 표는
`docs/research/report/009_EXACT_MATCHING_JOINT_Q_TRAINING.md:13절`에 있다. TERRA-072에서 구현과 pure
regression을 완료한 뒤 fresh 240/60 physical run도 완주했다. held-out mean final coverage는
`0.6804323`, 0.99 success는 `0/60`으로 0.80 gate를 통과하지 못했다. train control interval
하나의 `0.259702 m` displacement outlier로 `<0.25 m` execution check도 실패했지만 기록된
root-pose teleport는 0이다. DQN 대비 상세 coverage/IDLE/motion/option/Q/TD/gradient 비교와
`REVISE` 판정은 `docs/research/report/009_EXACT_MATCHING_JOINT_Q_TRAINING.md:14절`에 있다.

## 10. TERRA-078 ideal-path 학습 variant

사용자의 직접 승인으로 TERRA-078은 위 I/O와 exact-matching Double DQN을 그대로 두고 이동만
`ideal_bfs_path_speed`로 바꾼다. 기본 `n=1.0 m/s`이며 현재 shared merged belief의 reachable
FREE 4-neighbour BFS polyline을 동시에 이동한다. `elapsed_fraction`은 누적 경로시간/96초,
누적거리는 청구된 BFS path distance다. wheel/PD/contact/8초 option timeout은 사용하지 않고
robot/wall collision은 무시한다. 이 모드는 명시적 navigation root-pose write를 사용하므로
physical TERRA-072의 후속 결과가 아니라 별도 kinematic ablation이다.

모델 입력/출력 shape, 32 shared candidates + 4 private IDLE exact matching, reward, 0.99 success,
12-decision/96-second horizon, 240/60 split, fresh Double-DQN initialization과 0.80 held-out mean
coverage gate는 유지된다. 구현·smoke·실행 명령·비교 주의사항은
`docs/research/spec/010_IDEAL_PATH_TRAINING_ENV.md`가 authoritative다.
