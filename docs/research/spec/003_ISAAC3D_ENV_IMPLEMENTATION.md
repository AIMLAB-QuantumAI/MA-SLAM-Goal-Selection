# Isaac 3D 협동 능동 탐사 환경 구현 명세

문서 기준 구현은 `TERRA-051_20260825-120000KST`이며, 2026-08-25 현재 production
Isaac 3D 환경을 설명한다. 이 문서는 “껍데기만 구현됐는가?”, “로봇은 왜 넘어졌는가?”,
“벽은 실제 물리와 화면에 모두 존재하는가?”라는 검토 질문에 답한다.

## 1. 현재 판정

환경은 2D 대체 실행이나 인터페이스 껍데기가 아니다. 하나의 Isaac Lab 세션에서
Isaac Sim/PhysX가 네 로봇 articulation을 적재하고, RayCaster 3D hit와 contact sensor를
갱신하며, exact matching이 선택한 공유 frontier 목표를 deterministic differential-drive
wheel velocity로 실행한다. 학습과 held-out 검증은 각각 240/60 scenario 전체를 끝까지
실행했고, 281,870 PhysX step 동안 navigation root teleport와 외부 2D 환경 생성은 모두 0회다.

두 사용자 관찰은 다음과 같이 수정됐다.

- 벽: `tesla_world.usd`는 충돌/RayCaster 전용으로 유지하고,
  `tesla_world_textured.usd`를 collision-disabled 렌더 전용 root로 함께 적재한다. 화면에는
  87개 wall prim이 보이고 active physical collider는 중복 없이 221개다.
- 넘어짐: 이 연구에서는 planar mobile base가 절대 넘어지지 않는다고 가정한다. 세 LoCoBot은
  매 4개 PhysX substep의 control boundary에서 roll/pitch pose와 roll/pitch angular velocity만
  제거한다. position, yaw, linear velocity, yaw angular velocity, wheel dynamics, contact와
  collision은 그대로 복사·진행한다. Stretch는 solver-active explicit-axis D6로 roll/pitch를
  고정한다.

중요하게, LoCoBot 보정은 실제 roll/pitch dynamics의 안정화 모델이 아니라 사용자가 지정한
“never-tip” task assumption의 project-owned adapter 구현이다. 임의 충격에 대한 물리적 복원력
증거로 해석하면 안 된다.

현재 실험 범위는 단일 환경, ground-plane 한 층, scenario당 2개 high-level decision,
decision당 최대 8초인 초기 3D learning baseline이다.

## 2. 소유권과 불변 입력

`environment/**`는 외부 기관 제공 upstream이며 읽기 전용이다. 실행은 다음 원본을 수정하지
않고 참조한다.

| 구분 | 읽기 전용 경로 | 용도 |
|---|---|---|
| 충돌 월드 | `environment/rrt_marl/usd/tesla_world.usd` | PhysX collision 및 RayCaster mesh |
| 텍스처 월드 | `environment/rrt_marl/usd/tesla_world_textured.usd` | collision-disabled 렌더 전용 벽/외관 |
| LoCoBot | `environment/rrt_marl/usd/locobot_wx250s.usd` | 로봇 0~2 articulation |
| Stretch | `environment/rrt_marl/usd/stretch.usd` | 로봇 3 articulation |
| 고정 지도 | `environment/rrt_marl/map_pohang_open.pgm/.yaml` | 도달 가능 영역 및 occupancy 좌표 계약 |

물리 보정은 `isaac_marl/**`의 runtime stage override와 physics session에만 있다. TERRA-051 종료
후 외부 tree는 207개 파일, 190,884,990바이트, aggregate SHA-256
`7707ed4264ff6bdc705c0d08d5247641139ed9f80a2f7fde889dca60194d4277`로 일치한다.

## 3. 물리·센서·지도 상수

| 항목 | 값 |
|---|---|
| Fleet | LoCoBot 3대 + Stretch 1대, 총 `R=4` |
| PhysX timestep | `1/60 s` |
| 제어 decimation | 4 physics step, 제어 주기 `1/15 s` |
| high-level option | 최대 8초, scenario당 2 decision |
| 공유 후보 | `K=32` |
| matching matrix | `(R,K+R)=(4,36)` |
| occupancy | `180×260`, cell `0.1 m`, origin `(-13,-10) m` |
| network map | FREE/UNKNOWN/OCCUPIED/robot의 4채널 `128×128` |
| LoCoBot 제한 | `v_max=0.30 m/s`, `w_max=1.0 rad/s` |
| Stretch 제한 | `v_max=0.25 m/s`, `w_max=0.8 rad/s` |
| LoCoBot LiDAR | range 16 m, FOV `2π`, 360 beams |
| Stretch LiDAR | range 12 m, FOV 5.9 rad, 288 beams |
| scan feature | 로봇별 body-frame 16 sector normalized range |

SLAM은 ideal이다. 정책이 보는 merged occupancy와 robot pose는 정확하다. Occupancy는 Isaac
RayCaster 3D return을 ground plane으로 투영한 2D belief이며 2D dynamics simulator가 아니다.

## 4. 벽 합성 계약

`stage_overrides.py`는 하나의 월드를 두 역할로 분리한다.

1. `/World/Task019/World`에 collision-only 원본을 적재한다. PhysX와 RayCaster는 이 root만
   사용한다.
2. `/World/Task019/WorldVisuals`에 textured 원본을 적재하고, 하위 221개 CollisionAPI prim을
   reset 전에 모두 disable한다.
3. 따라서 렌더에는 벽·재질이 나타나지만 collision geometry는 한 세트만 active다.

TERRA-035 qualification은 active physical collider 221개, disabled visual collider 221개,
wall prim 87개, 로봇별 LiDAR hit 360/360/360/275개를 확인했다. 최종 overview는
`results/active_exploration/isaac3d_world_visibility/TERRA-035_20260825-103800KST_final/world_overview.png`다.

## 5. never-tip 계약

여러 solver-only 후보는 “upright”와 LoCoBot wheel locomotion을 동시에 만족하지 못했다.
현재 production 동작은 다음과 같다.

- LoCoBot: world upright joint를 만들지 않는다. 각 4-substep control interval 끝에서
  `never_tip_projected_root_state`가 quaternion의 yaw만 보존하고 roll/pitch를 0으로 만든다.
  angular velocity도 yaw 성분만 보존한다.
- 보존 변수: root position, yaw, linear velocity, yaw angular velocity.
- 수정하지 않는 변수: wheel target/state, joint state, contact, collision, LiDAR, map, goal,
  controller output.
- Stretch: generic `PhysicsJoint`와 per-axis `LimitAPI`로 rotX/rotY만 lock하고 transX/Y/Z와
  rotZ는 free다.
- 적용 cadence: setup/reset settle의 각 substep 이후 및 navigation의 각 control boundary.
  navigation 도중 매 PhysX substep root write는 하지 않는다.

TERRA-047의 두 fresh-process 재현에서 세 LoCoBot은 0.478662/0.444378/0.457319 m 이동했고,
관측 tilt는 0, projection 직전 최대 제거 tilt는 0.045992 rad였다. position·linear
velocity·yaw angular velocity delta는 0, yaw reconstruction 최대 오차는
`2.221e-16 rad`였다. 이어진 TERRA-048 high-level qualification에서 세 LoCoBot은
0.948571/0.335742/0.285299 m 이동했다.

## 6. 실제 한 decision의 실행 경로

1. `Isaac3DPhysicsSession`이 네 articulation, 두 world root, MultiMeshRayCaster와
   ContactSensor를 한 CUDA scene에 적재한다.
2. RayCaster hit를 occupancy에 통합한다. ray 내부 UNKNOWN cell은 FREE가 되고 유효 endpoint는
   OCCUPIED가 된다.
3. frontier를 cluster하고 deterministic ranking해 최대 32개 shared candidate를 만든다.
4. 각 로봇에서 candidate까지 occupancy shortest path를 계산하고 18 m 이내 reachable edge만
   valid로 둔다.
5. snapshot은 pair `(1,4,32,8)`, candidate `(1,32,6)`, valid mask `(1,4,32)`,
   map `(1,4,128,128)`, scalar `(1,4,4)`, robot type `(1,4,2)`, scan `(1,4,16)`이다.
6. factorized-Q adapter는 L=1을 검증하고 학습 계약의 pair 6D, candidate 4D, robot 21D를
   만든다.
7. network는 `U_candidate:(1,4,32)`와 `U_idle:(1,4)`을 출력한다. exact matching은 공유
   real column 32개와 private IDLE 4개의 `(1,4,36)` 문제를 푼다.
8. real action은 path/goal, private IDLE은 정지 option이다. follower는 lookahead 0.6 m,
   heading gain 1.8, linear gain 0.8, safety stop 0.18 m로 `(v,w)`를 만들고 wheel rad/s로
   변환한다.
9. `step_commands`는 wheel joint velocity target을 쓰고 4회 PhysX step을 실행한다. 그 뒤
   LoCoBot never-tip projection을 한 번 적용한다. navigation 함수의 root pose teleport는 없다.
10. option 종료 후 새 sensor observation과 occupancy로 reward와 next state를 만든다.

## 7. 관측·matching·학습 의미

| 입력 | 핵심 내용 |
|---|---|
| pair 6D | 상대 x/y, normalized path cost, reachable, bearing cos/sin |
| candidate 4D | local information gain, real-slot flag, nearest-robot distance, openness |
| robot 21D | scalar 3 + robot type one-hot 2 + scan 16 |
| map 4채널 | FREE, UNKNOWN, OCCUPIED, robot occupancy |
| masks | 실제 candidate slot과 robot-candidate path validity |

network에는 robot/candidate index embedding이 없어 순열 equivariance를 유지한다. joint
feasibility와 real candidate exclusivity는 network가 아니라 exact matching이 강제한다.
낮은 수준 wheel control은 학습하지 않으며, 학습 대상은 high-level matching utility다.

## 8. 보상·종료·reset

- 팀 보상은 `known_free_area_after_m2 - known_free_area_before_m2`다.
- 네 robot replay reward에는 정확히 1/4씩 배분하고 합 보존을 검증한다.
- 두 번째 decision은 time-limit truncation이지만 `time_limit_bootstrap=true`라 TD target을
  terminal로 끊지 않는다.
- 새 scenario 사이 `reset_episode`만 root/joint state를 쓴다. zero velocity/default
  joints/zero wheel target, 20 settle step, 요청 pose와 zero state 재확정, sensor reset 순이다.
- TERRA-051 최대 reset 오차는 XY 0.000935 m, yaw 0.004457 rad다.
- TERRA-051의 모든 reward는 finite였고 음수 decision은 0개였다. 음수 finite delta 자체는
  FREE→OCCUPIED endpoint 재분류 때문에 여전히 허용되는 정상 계약이다.

## 9. 구현·교정 이력과 최종 증거

| 단계 | 핵심 변경/판정 |
|---|---|
| TERRA-019A4~A17 | vendor USD 무수정 stage override, wheel actuator와 Stretch 3-point support 확립 |
| TERRA-021~028 | contact 분류, explicit reset, signed finite reward 계약 교정 |
| TERRA-033~046 | D6/drive/torque/mask/substep projection 후보를 물리적으로 반증 |
| TERRA-035 | collision-only + collision-disabled visual world로 벽 복원 |
| TERRA-047 | 15 Hz control-boundary LoCoBot roll/pitch projection으로 upright와 locomotion 동시 통과 |
| TERRA-048 | corrected two-decision full-stack qualification 통과 |
| TERRA-051 | corrected fresh 240/60 full physical training·검증 완료 |

| 최종 증거 | TERRA-051 결과 |
|---|---|
| 학습/검증 | 240/60 scenario, 480/120 decision |
| 물리 | 281,870 PhysX step, 299 explicit reset |
| optimizer | 465 backward/Adam, 14 target sync |
| checkpoint | reload/probe PASS, state SHA-256 `64ca957f...12c` |
| matching/reward | 모든 decision valid, reward conserved |
| navigation | root teleport 0, max control displacement 0.110229 m |
| 검증 격리 | optimizer/replay/transition delta 모두 0 |
| runtime 분리 | Isaac3D session 1, 외부 2D environment 0 |
| corrected checkpoint 영상 | VA000 2 decision/998 PhysX, source action·map·reward exact, 244 RGB/H.264 verifier PASS |
| 보호 테스트 | TERRA-047에서 809 pass, 1 skip |
| 외부 환경 | 207파일/190,884,990바이트 exact |

핵심 구현 파일은 `physics_session.py`, `stage_overrides.py`, `actuation.py`,
`occupancy_projection.py`, `candidate_provider.py`, `training_bridge.py`,
`goal_follower.py`, `factorized_joint_q.py`, `joint_q_learning.py`와
`central_q/trainer.py`다.

## 10. 현재 제한과 다음 검토 포인트

- scenario당 2 decision이라 long-horizon credit assignment를 검증하지 않는다.
- 한 seed·한 고정 world의 spawn split 결과이며 map/domain generalization 증거가 아니다.
- ground layer L=1이며 계단·다층 portal 정책은 학습하지 않는다.
- never-tip projection은 의도적인 task abstraction이다. 실제 전복 위험·자세 제어를 연구하려면
  별도 물리 모델과 새로운 acceptance contract가 필요하다.
- frontier 생성은 기존 deterministic 방식이다. RRT replacement는 아직 구현하지 않았다.
- 465 update 전부 raw gradient norm이 clip=10을 초과했다. corrected run 평균은 306.702로
  보정 전 738.340보다 낮지만 clip pressure는 여전히 100%다.
- `TERRA-029`는 벽/never-tip 보정 전 역사적 실행이다. 성능 비교 checkpoint로 쓰지 않는다.
- `TERRA-051`을 corrected feasibility baseline으로 고정하되, 새 알고리즘 비교 전 baseline
  LR/clip ablation과 multi-seed protocol을 독립 실험으로 설계해야 한다.
- 현재 결과만으로 수렴, 통계적 유의성 또는 알고리즘 우수성을 주장하지 않는다.
