# 계층형 경로계획·제어 스택 명세 (v0.2)

전략 패턴으로 알고리즘을 교체할 수 있게 세 계층과 안전 필터로 나눈다. 환경 쪽 명세는 [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md).

```
goal cell ─► Layer 1 Global planner ─► Path ─► Layer 2 Local planner ─► twist cmd ─► Safety filter (CBF) ─► safe twist
                                                                                                          │
                                      plant/pose ◄── Layer 3 Controller ◄── (target twist, current twist) ┘
```

## 0. 공통 규약 (`planners/types.py`가 정의)

- 길이 단위는 **격자 셀**, 각도는 라디안, 시간은 초. 점은 `(x, y)`(x=열, y=행, `grid[y, x]`), 셀 `(cx, cy)`의 중심은 점 `(cx, cy)`. `theta`는 +x에서 +y 방향.
- 속도·가속도는 **월드 좌표계** 트위스트 `(vx, vy, omega)`, 제어 입력은 가속도 `u = (ax, ay, alpha)`.
- `RobotLimits`: `v_max=4.0` 셀/s(0.25 s 마이크로스텝에 1셀), `w_max=3.0`, `a_max=8.0`, `alpha_max=12.0`, `radius=0.35`.
- 배열은 `float64`. 배치 인자는 맨 앞에 에이전트 차원 `B`를 둔다.
- 구현은 **numpy와 numba만** 쓴다(`scipy`는 없다). 무작위성은 생성자의 `seed`로 고정한다. 입력을 변경하지 않는다.
- 각 클래스는 클래스 속성 `name`을 레지스트리 이름과 같게 둔다.

## 1. 레지스트리와 파일 배치 (고정)

| 계층 | 이름 → 파일 : 클래스 |
|---|---|
| 전역 (`planners/global/`) | `astar` → `astar.py:AStarPlanner`, `dijkstra` → `dijkstra.py:DijkstraPlanner`, `rrt` → `rrt.py:RRTPlanner`, `rrt_star` → `rrt.py:RRTStarPlanner`, `cbs` → `cbs.py:CBSPlanner`, `flow_field` → `flow_field.py:FlowFieldPlanner` |
| 지역 (`planners/local/`) | `dwa` → `dwa.py:DWAPlanner`, `teb` → `teb.py:TEBPlanner`, `apf` → `apf.py:APFPlanner`, `orca` → `orca.py:ORCAPlanner` |
| 안전 (`safety/`) | `cbf` → `cbf.py:CBFSafetyFilter` |
| 제어기 (`controllers/`) | `pid` `lqr` `smc` `mrac` `mpc` `wbc` `dob` `drl` `gp` → 같은 이름 `.py`의 `PIDController` `LQRController` `SMCController` `MRACController` `MPCController` `WBCController` `DOBController` `DRLController` `GPController`, `diffusion` → `diffusion.py:DiffusionPolicyController` |

`planners/global`은 파이썬 예약어 때문에 `import planners.global`이 불가능하다. `get_global_planner(name)`이나 별칭 `planners.global_planners`를 쓴다.

## 2. Layer 1 전역 경로 계획

`BaseGlobalPlanner.plan(start, goal, costmap) -> Path` (`Costmap.cost[y, x]`는 `inf`이면 차단, 아니면 통과 비용 ≥ 1). 도달 불가·차단된 끝점은 예외가 아니라
`Path.failure(...)`. `plan_batch`는 같은 costmap에서 독립 경로 여러 개(기본은 루프, 재정의해 병렬화·공유 가능).

| 계획기 | 요구사항 | 수용 기준(테스트) |
|---|---|---|
| **A\*** | 4연결(기본)·8연결 옵션, 비용 가중, 맨해튼·옥타일 휴리스틱 | 무작위 격자 ≥ 200개에서 최단 비용이 BFS/Dijkstra와 일치. 도달 불가·차단 끝점 처리. 같은 입력이면 같은 경로 |
| **Dijkstra** | 동일 인터페이스, `cost_to_go(goal, costmap) -> float32[H, W]` 추가(차단 셀은 `inf`) | A\*와 비용 일치(가중 지도 포함). 비용장이 BFS 거리와 일치 |
| **RRT / RRT\*** | 격자 지도 위 연속 샘플링, 선분-격자 충돌 검사, 목표 편향, `seed`, `max_iter`. RRT\*는 재연결(rewire) | 해가 있는 무작위 지도에서 성공률 ≥ 95%(`max_iter` 안). 경로가 벽을 통과하지 않음. 같은 시드면 같은 결과. 고정 시드 여러 개 평균에서 RRT\* 비용 ≤ RRT 비용 |
| **CBS** | 다중 에이전트 최적 경로(비용 합), 정점·간선 충돌, `plan_multi(starts, goals, costmap, max_expansions, max_time) -> list[Path] \| None`. `plan()`은 단일 A\* | 좁은 복도 교환, 교차로, 작은 무작위 사례에서 충돌 없음이 검증되고 비용 합이 전수 탐색과 일치. 한도 초과 시 `None`과 사유(예외 아님). 8x8·에이전트 6대가 몇 초 안에 끝남 |
| **Flow Field** | 목표 키 비용장 LRU 캐시(키 `(goal, id(costmap), version)`), `plan()`은 비용장 하강, `plan_batch`는 고유 목표당 비용장 하나 공유, `frontier_field(sources, costmap)`(다중 소스) | Dijkstra와 비용 일치. 캐시 적중·무효화(version 변경) 검증. 같은 목표 다수 에이전트에서 개별 A\*보다 빠름(측정값 보고) |

## 3. Layer 2 지역 경로 계획

`BaseLocalPlanner.compute_velocity(current_pose, current_vel, path, obstacles) -> (vx, vy, omega)`. 출력의 선속도 크기 ≤ `v_max`, |omega| ≤ `w_max`.
빈 경로·실패 경로는 정지(0). `Obstacles.points`는 정적 장애물 점, `Obstacles.agents`는 `(x, y, vx, vy, radius, is_static)`.

공통 수용 기준(모든 지역 계획기): (1) 장애물 없는 공간에서 경로 끝점에 폐루프로 도달(이상적 트위스트 추종 가정), (2) 경로 앞의 정적 점 장애물을 충돌 없이
통과, (3) 정지한 에이전트(`is_static=1`)를 우회, (4) 한도 준수, (5) 결정적.

| 계획기 | 요구사항 | 추가 수용 기준 |
|---|---|---|
| **DWA** | 현재 속도 주위 동적 윈도우(`a_max*dt`), 궤적 롤아웃(horizon `T`), 목표 진척·장애물 여유·속도 비용 | 좁은 통로에서 진동 없이 통과, 막힌 경우 정지 |
| **TEB** | 경로 위 짧은 구간을 시간 탄성 밴드(포즈 8~12개 + 시간 간격)로 두고 경로 추종·장애물 척력·운동학 제약을 경사하강으로 최적화해 첫 구간에서 속도 산출 | 최적화 후 밴드 비용이 초기보다 감소, 장애물 통과. 단순화한 점을 문서화 |
| **APF** | 목표 앞선점 인력 + 장애물·에이전트 척력, **국소 최소점 탈출**(접선 성분 또는 결정적 섭동) | 정면 대치 복도에서 데드락 없이 해소되는 비율 보고(DWA·ORCA와 비교) |
| **ORCA** | 정확한 ORCA 반평면 구성(호혜성 0.5, 정지 에이전트는 1.0 부담), 2D 선형계획 + 불가능 시 3D LP 폴백, 선택적 비홀로노믹 변형(`nh_tau`) 옵션. **Numba `prange` 배치** `compute_velocity_batch` | 2대 정면, 4대 대각 교환, **32대 원형 대척 교환에서 충돌 0**, 정지 로봇 우회. 128대·이웃 8개 배치 호출 시간 보고(소프트 목표 ≤ 10 ms) |

## 4. 안전 필터 (`safety/cbf.py`, Control Barrier Function)

`BaseSafetyFilter.filter(pose, twist_cmd, obstacles) -> (safe_twist, info)`. `info`에 `active`, `feasible`, `modified`.
- 장벽 함수: 로봇 쌍 `h = |p_i - p_j|^2 - (r_i + r_j + margin)^2`, 정적 점 `h = |p - o|^2 - (r + margin)^2`. 제약 `grad_h · v >= -gamma * h`.
  로봇 쌍은 상대가 함께 회피한다는 가정으로 부담을 나누되, 정지 로봇과 정적 점은 전부 이쪽이 진다.
- QP: `min |v - v_cmd|^2  s.t. 제약, |v| <= v_max`. `scipy` 없이 풀이하고(반평면 투영·Hildreth 등) 결과가 제약을 만족함을 검증한다.
- 제약이 비가능이면 정지(제동)로 폴백하고 `feasible=False`. **원래 명령으로 폴백하지 않는다.**
- 수용 기준: (1) 안전한 명령은 변하지 않음, (2) 충돌로 돌진하는 명령이 수정되어 제약을 만족, (3) 무작위 다중 에이전트 교차 시나리오(고의로 공격적인 명령)를 폐루프로
  돌려 **최소 간격이 `r_i + r_j` 아래로 내려가지 않음**(시나리오 수와 비가능 비율 보고), (4) 배치 API 일치.
- 보장의 범위(문서에 명시): 단일 적분기 모델, 이산 시간 오차를 `margin`이 흡수하는 한, QP가 가능한 경우에 한한다. "무조건 충돌 0"을 주장하지 않는다.

## 5. Layer 3 저수준 제어기 10종

`BaseController.step(target_twist, current_twist, dt) -> control_input`. 입출력은 `(3,)` 또는 `(B, 3)`, 출력은 가속도 `u`를 `clip_control`로 제한.
폐루프 시험 플랜트는 `controllers/plant.py`의 `PlanarBody`(`d(twist)/dt = gain*u - damping*twist + disturbance`, 공칭 `gain=1, damping=0.3`).
**공통 수용 기준:** 공칭 플랜트에서 목표 트위스트 `(1, 0, 0)`, `(0, -1, 0.5)`에 대해 3 s 안에 오차 노름 < 0.05로 수렴(별도 명시된 것 제외), 배치 `(B, 3)`가
개별 실행과 일치, 한도 준수, `reset`이 상태를 지움.

| # | 제어기 | 요구사항 | 추가 수용 기준 |
|---|---|---|---|
| 1 | **PID** | 적분 anti-windup, 미분 필터 | 정상상태 오차 0, 포화 시 적분 폭주 없음 |
| 2 | **LQR** | 공칭 모델로 이산 Riccati(직접 반복), 적분 상태 확장 선택 | Q/R 가중에 따른 응답 차이, 공칭에서 최적성 확인(다른 이득보다 비용 낮음) |
| 3 | **SMC** | 슬라이딩 면 + 경계층(chattering 억제) 포화 | 유계 외란(`disturbance`)에서 오차가 경계층 안에 머묾, 채터링 지표 |
| 4 | **MRAC** | 참조 모델 + 게인 적응(Lyapunov/gradient), 프로젝션 | `gain=0.5` 플랜트에서 오차가 시간에 따라 감소해 고정 이득 기준선보다 작아짐 |
| 5 | **MPC** | 선형 모델 조건부 QP(지평 `N`=10), 입력·속도 박스 제약, 가속 투영 경사(FISTA) 풀이 | 제약 위반 0, 추종 수렴, 지평·가중 민감도 |
| 6 | **WBC** | 전방향 4륜(메카넘 X) 할당 행렬 `A`(3x4)로 몸체 목표 가속을 바퀴 토크로 배분하는 작업 우선순위 QP(1순위 트위스트 추종, 2순위 토크 최소화, 바퀴 한계 박스 제약) | 여유가 있을 때 1순위 오차 ≈ 0, 바퀴 포화 시 1순위 오차가 최소제곱 의미로 최소, 2순위가 토크 노름을 줄임 |
| 7 | **DOB** | 외란 관측기(공칭 모델 역동역학 + 저역통과)를 내부 제어기 위에 얹음 | 상수 외란에서 P-only 대비 정상상태 오차가 명확히 작음 |
| 8 | **DRL** | 결정적 MLP 정책(numpy 추론), 입력 `(오차, 현재 속도)`, `load_weights(path)`, **해석적 초기화**(P 제어를 근사) | 초기화만으로 폐루프 수렴, 가중치 교체·재현성. **학습은 하지 않는다** |
| 9 | **GP** | 온라인 희소 GP로 공칭 모델 잔차 가속도를 학습해 보상(창 크기 ≤ 50, RBF 커널) | `damping`이 공칭과 다른 플랜트에서 학습 후 오차가 GP 없는 기준선보다 작음 |
| 10 | **Diffusion Policy** | DDPM 샘플러 + 조건부 노이즈 예측기(numpy MLP), 조건 `(목표, 현재)`, `K`단계 역확산, `n_candidates`개 후보를 뽑아 비용 최소 선택(멀티모달 후보군) | 해석적 초기화에서 샘플 평균이 P 제어 출력에 근접, 시드 재현성, 후보 다양성 지표. **학습은 하지 않는다** |

DRL·GP·Diffusion은 학습된 가중치가 없으므로 성능 우월성을 주장하지 않는다. 구조·인터페이스·해석적 초기화의 동작만 검증한다.

## 6. 안전·계획·제어 조합 시험

`tests/test_stack_integration.py`: 전역 계획기 6종 × 지역 계획기 4종의 대표 조합, 제어기 10종 전부(각각 최소 한 번)를 작은 시나리오에 통과시켜 폐루프가 목표에
도달하고 CBF가 켜진 상태에서 충돌이 없음을 확인한다. 전 조합(6×4×10=240)은 파라미터화하되 CI 시간에 맞게 짧은 시나리오를 쓴다.

## 7. 키네마틱 실행 백엔드 (`sim2d/execution.py`, `execution_mode="kinematic"`)

`grid` 모드는 기존 그대로다. `kinematic` 모드에서는 결정(목표 셀 선택) 하나를 `max_travel_per_decision`개의 마이크로스텝(`dt=0.25 s`)으로 실행한다.

1. 전역 계획기가 (계획용 오버레이가 반영된) costmap에서 목표까지 `Path`를 만든다.
2. 마이크로스텝마다 에이전트별: 경로 위 선행점 → **지역 계획기**(기본 `orca`, 배치) → **안전 필터**(기본 `cbf`) → **제어기**(기본 `pid`) → `PlanarBody` 적분 → 위치 갱신.
3. 위치는 연속이며 격자 위치는 반올림한 셀이다. 벽(정답 맵 점유·맵 밖)에 닿으면 위치를 되돌리고 `wall_hit`, 로봇 간 거리 < `2*radius`이면 `agent_hit`과
   상대 속력(충격량 지표)을 낸다. 이 이벤트가 [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md)의 벽 충돌 패널티, 에이전트 충돌 패널티, 충돌 연쇄 셧다운에 쓰인다.
4. 128대가 마이크로스텝마다 파이프라인을 돌리므로 지역 계획기·안전 필터·제어기는 **배치 API**를 써서 벡터화한다(ORCA `compute_velocity_arrays`, CBF `filter_arrays`).
5. **구현 지침(모듈 검토에서 확인된 사항):**
   - ORCA는 밀집 상황에서 LP가 비가능일 수 있고 기본 `tau=3.0`은 `v_max=4`에 크다. 기본 `local_planner_kwargs`는 `{"tau": 1.5}`로 두고, 충돌 회피의 최종 방어선은 CBF다.
   - CBF에는 이웃 속도를 **직전에 적용된 스텝의 값**으로 넘기고, 자기 자신을 이웃 행에 넣지 않으며, 초기 배치는 `h >= 0`(중심 거리 ≥ `r_i + r_j + margin`)이어야 한다. 정적 점 장애물은 반지름 0.5의 원판으로 모델링한다(셀 모서리는 완전히 덮지 못하는 한계가 있다).
   - 셧다운·구동부 고장 에이전트는 `is_static=1`로 이웃 행에 넣고 그 속도는 무시된다(0으로 취급).
   - GP 제어기는 연속된 `step()` 호출에서 잔차를 학습하므로 마이크로스텝마다 같은 배치로 호출하고 반환된 `u`(제한 적용)를 플랜트에 그대로 적용해야 한다. MPC(B=128, 입력 제한 활성 시 약 10 ms)와 GP(약 17 ms)는 지연이 커서 기본 제어기는 `pid`로 둔다.
   - 충돌 이벤트의 속력 단위는 `impact_threshold`와 같은 셀/마이크로스텝이다.

`ExecutionConfig(global_planner="astar", local_planner="orca", safety_filter="cbf", controller="pid", dt=0.25, limits=RobotLimits(), plant=None, seed=0)`.
스모크: 기본 조합과 조합별 대표 몇 가지로 환경을 수십 스텝 돌려 NaN·관통(벽)·겹침이 없는지 확인한다.

## 8. 참고 문헌

관련 문헌은 `archive/papers/`에서 먼저 찾고(`python archive/scripts/find_paper.py "<키워드>"`), 원문을 확인한 것만 인용한다. 확인하지 못한 항목은 "미확인"으로 표시한다.
정리는 `docs/large_scale/REPORT_RELATED_WORK.md`.
