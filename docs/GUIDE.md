# GUIDE — MA-SLAM-Goal-Selection 연구 가이드

이 문서는 이 저장소가 다루는 연구 전체를 처음 읽는 사람이 이해할 수 있도록 정리한 가이드다. **여러 대의 로봇이
협력해서 미지의 지도를 탐사(active SLAM)하는 강화학습(RL) 연구**이며, 로봇이 4대에서 128대로 늘어나도 보상
설계와 협업 방식이 공정하게 작동하는지를 핵심 질문으로 삼는다.

지금 실행할 수 있는 명령과 그 상태는 [QUICKSTART.md](QUICKSTART.md), 이 머신에서 무엇이 되고 안 되는지는
[LOCAL_ENV_REPORT.md](LOCAL_ENV_REPORT.md), 변경 이력은 [VERSION.md](VERSION.md)를 본다. 이 문서는 "무엇을
실행하는지"가 아니라 "무엇을 왜 이렇게 설계했는지"를 다룬다.

## 0. 연구 개요

- **과제**: 알려지지 않은 실내 지도를 여러 대의 자율 로봇이 협력해서 최대한 빠르고 안전하게 완전히 탐사한다
  (커버리지 목표 도달). 각 로봇은 라이다로 국소적인 정보만 얻고, 중앙 지도(占유/자유/미탐사)를 공유하며 행동한다.
- **접근**: 정책망이 매 결정마다 "이 로봇이 다음에 갈 프런티어(이미 안 곳과 안 곳의 경계) 셀"을 고르면, 그
  지점까지는 경로계획·제어로 이동한다. 정책은 파라미터를 공유하는 마스킹 IPPO(Independent PPO)로 학습한다.
- **규모**: 에이전트 1~128대, 지도 크기는 기본 타일(50x30)을 여러 장 이어붙여 조절한다(자세한 사양은 1절).
- **현재 진행 중인 연구 줄기**: 에이전트 수가 늘수록 일부 보상 항의 팀 전체 합계가 그대로 불어나 과제가 쉬워진
  만큼 보상도 저절로 커지는 문제(팀 보상 스케일링, 6.3절)와, 통신 중계 등 직접 탐사 실적으로 드러나지 않는
  협업 역할에 어떻게 신용을 배분할지(RELAY 보너스, 6.4절)를 다룬다. 진행 상황과 실험 결과는
  [docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md](large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md)에
  누적 기록된다.

## 1. 학습 환경 (Training Environment)

이 절은 MA-SLAM-Goal-Selection(협력형 다중 로봇 능동 SLAM 강화학습) 실험에서 에이전트가 실제로 어떤 조건 위에서 동작하는지를 정리한다. 시뮬레이터가 흉내 내는 실제 로봇의 물리 스펙, 코드를 돌리는 소프트웨어 버전, 맵의 생성 규칙, 에이전트의 수·식별자·고장 상태 모델, 장애·통신·릴레이 모델, 그리고 두 가지 실행 백엔드(grid/kinematic)의 차이를 다룬다. 이후 절(학습 방식, 아키텍처, 보상함수 등)에서 다루는 입출력·보상 설계는 모두 이 환경 위에서 정의된다.

### 1.1 하드웨어 사양

이 프로젝트는 실제 로봇 하드웨어(iRobot Create³ 베이스 + Interbotix LoCoBot, WidowX-250 6DOF 팔)를 물리적으로 구동하지 않는다. 학습은 전적으로 2D 그리드 시뮬레이터(`env.py`) 위에서 이루어지며, 그리드의 한 칸이 실제 몇 미터에 대응하는지에 대한 기준점 자체가 원래는 없었다. 최근(2026-09-29) 결정으로 "1칸 = 1미터"라는 옵트인 환산 기준과, 그 기준으로 실제 로봇 스펙을 반영한 `RobotLimits` 오버라이드가 추가되었지만, **이 오버라이드는 아직 어떤 학습에도 사용되지 않았다**(`docs/large_scale/SPEC_LOCOBOT_REALISTIC_DYNAMICS.md` §3). 즉 실제 하드웨어 스펙과 시뮬레이터 기본값은 현재 서로 독립적인 두 개의 표로 이해해야 한다.

**(A) 실제 로봇의 물리 스펙 (참고용 — 현재 학습에는 미반영)**

| 항목                                            |                                               값 | 성격                                         | 출처                                                    |
| ----------------------------------------------- | -----------------------------------------------: | -------------------------------------------- | ------------------------------------------------------- |
| 배터리 종류                                     | Roomba® e/i 시리즈용 리튬이온 스마트배터리팩(4S) | 1차(iRobot 공식 문서)                        | `docs/equipment/LoCoBot/SPEC_MOBILE_BASE_CREATE3.md` §1 |
| 배터리 용량                                     |    26 Wh (공칭 14.4 V, 최소 12.0 V, 최대 16.8 V) | 1차                                          | 〃                                                      |
| 0% 컷오프 전압                                  |               12.0 V (10.8 V 이하에서 자동 차단) | 1차                                          | 〃                                                      |
| 최고 속도                                       |                0.460 m/s (세이프티 완전 해제 시) | 2차 출처, 채택(2026-09-28)                   | 〃                                                      |
| 무게 (Create³ 단독)                             |                                          4.68 kg | 2차 출처, 채택(2026-09-28)                   | 〃                                                      |
| 전체 로봇 무게 (LoCoBot, WX250s 팔 포함 완제품) |                                         11.25 kg | Trossen 공식 스펙표, 채택(2026-09-28)        | `docs/equipment/LoCoBot/SPEC_MASS_SIMULATION.md` §4, §8 |
| 바퀴 반지름                                     |                                        0.03575 m | 1차(Interbotix 공식 URDF)                    | `docs/equipment/LoCoBot/SPEC_MOBILE_BASE_CREATE3.md` §2 |
| 좌우 바퀴 간격(track width)                     |                                          0.233 m | 1차(URDF)                                    | 〃                                                      |
| 섀시 충돌 반지름                                |                           0.164 m (지름 32.8 cm) | 1차(URDF)                                    | 〃                                                      |

무게, 최고 속도는 iRobot 공식 PDF 원문을 확인하지 못해 2차 출처(웹 자료)로 확보한 값이며, 채택하기로 결정한 값이다. 반면 바퀴 반지름·트랙 폭·섀시 반지름은 Interbotix가 Gazebo 물리 시뮬레이션에 그대로 쓰는 URDF에서 뽑은 1차 수치다. iRobot은 Create³ 구동 모터의 토크·전류·기어비를 공개하지 않으므로, 가속도 스펙은 원천적으로 존재하지 않는다.

**(B) 시뮬레이터의 그리드 추상화 — `RobotLimits` 기본값 vs 실측 반영 오버라이드**

`planners/types.py`의 `RobotLimits`(고정 데이터클래스)는 `execution_mode="kinematic"`일 때만 쓰이는 물리 한계이며, `execution_mode="grid"`(기본값)에서는 아예 참조되지 않는다.

| 필드                 | `RobotLimits()` 기본값 | `REALISTIC_LOCOBOT_LIMITS` 오버라이드 | 성격/근거                                                                        |
| -------------------- | ---------------------: | ------------------------------------: | -------------------------------------------------------------------------------- |
| `v_max` [cells/s]    |                    4.0 |                                 0.460 | Create³ 실측 최고속도(2차 출처)                                                  |
| `w_max` [rad/s]      |                    3.0 |          `2 * 0.460 / 0.233` ≈ 3.9485 | 계산 추정치(차동구동 기하 역산) — iRobot이 스핀 스펙을 공개하지 않아 스펙값 아님 |
| `a_max` [cells/s²]   |                    8.0 |                 `0.460 * 2.0` = 0.920 | 명시적 모델링 가정 — 기본값의`a_max/v_max=2.0` 비율을 그대로 유지                |
| `alpha_max` [rad/s²] |                   12.0 |      `(2*0.460/0.233) * 4.0` ≈ 15.794 | 명시적 모델링 가정 — 기본값의`alpha_max/w_max=4.0` 비율을 그대로 유지            |
| `radius` [cells]     |                   0.35 |                                 0.164 | Create³ 섀시 충돌 반지름(1차, URDF)                                              |

(기본값 출처: `planners/types.py::RobotLimits`. 오버라이드 값 출처: `scripts/nb_settings.py::REALISTIC_LOCOBOT_LIMITS`, `docs/large_scale/SPEC_LOCOBOT_REALISTIC_DYNAMICS.md` §3.)

기본값의 `v_max=4.0`은 "4.0 cells/s = 마이크로스텝 0.25초당 1칸"이라는 제네릭 기준으로 설계된 값이지, 실측 스펙이 아니다. "1칸 = 1미터" 전제 자체도 근거가 되는 스펙이 있는 것이 아니라 이 프로젝트가 처음 채택한 임의의 기준점이며, 이 오버라이드로 전환하면 `v_max`가 기존 기본값의 약 1/9로, `radius`도 거의 절반으로 줄어들기 때문에 `max_episode_steps` 등 하이퍼파라미터를 다시 맞추지 않으면 에이전트가 에피소드 안에 맵을 거의 돌지 못한다. 이 재조정은 아직 이루어지지 않았고, 어떤 `SCALE_PRESETS` 항목에도 기본으로 연결되어 있지 않아 `execution_mode="kinematic"`과 `robot_limits_overrides=REALISTIC_LOCOBOT_LIMITS`를 명시적으로 함께 넘겨야만 켜진다.

### 1.2 소프트웨어 스택

프로젝트 전용 가상환경(`.venvs/MA-SLAM-Goal-Selection`)에 설치된 버전 기준이다.

| 구성 요소 | 버전         | 비고                                                                                                                                                                                                               |
| --------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Python    | 3.11.15      | `.venvs/MA-SLAM-Goal-Selection/pyvenv.cfg`                                                                                                                                                                         |
| PyTorch   | 2.13.0+cu126 | CUDA 12.6 빌드                                                                                                                                                                                                     |
| Numba     | 0.67.0       | JIT 컴파일.`env.py`의 커널 함수(`reachable_free_from_numba`, `_map_masks_kernel`, `_apply_discovery` 등)와 `sim2d/maps.py`, `sim2d/comm.py`, `sim2d/execution.py`의 연산 커널에 `@nb.njit`/`@njit`로 적용되어 있다 |
| Gymnasium | 1.3.0        | `MultiAgentExplorationEnv`가 `gym.Env`를 상속하는 표준 Gym API(`reset`, `step`, `action_space`, `observation_space`)                                                                                               |
| NumPy     | 2.4.6        | 상태·관측·마스크 배열의 기본 자료구조                                                                                                                                                                              |

`requirements.txt`에 선언된 최상위 의존성은 `numpy`, `torch`, `gymnasium`, `matplotlib`, `pillow`, `numba`이며(버전 미고정), `requirements-dev.txt`는 여기에 `pytest`, `ipykernel`을 더한다.

### 1.3 시뮬레이션 환경

**맵 표현.** 환경은 두 종류의 격자를 구분한다(`env.py` 모듈 docstring, `sim2d/maps.py` 모듈 docstring).

- `gt_map`(정답 맵): `int8[H, W]`, `[y, x]` 인덱싱, 값은 `OCCUPIED = -1`과 자유 셀 `0`의 두 가지뿐이다.
- `global_map`(에이전트가 탐색으로 알아낸 지도): 값이 세 가지로, `UNKNOWN = 0`, `FREE = 1`, `OCCUPIED = -1`이다.
- 에이전트 위치와 목표 좌표는 항상 `(x, y)` 순서로 표기한다.

**기본 타일과 크기 공식.** 기본 타일은 `build_base_tile()`이 만드는 `BASE_HEIGHT = 30`행 x `BASE_WIDTH = 50`열 격자다(기존 `_build_obstacles`와 완전히 동일한 배치). `map_tiles=(tiles_x, tiles_y)`로 여러 타일을 이어 붙일 수 있는데, 이웃한 타일은 테두리 벽 한 겹을 공유하므로 한 축에 타일 `n`개, 타일 한 변의 길이가 `b`칸이면 그 축의 전체 길이는

```
n * (b - 1) + 1
```

칸이 된다(`sim2d/maps.py::tiled_shape`). 예를 들어 `map_tiles=(5, 5)`이면 세로 `5*(30-1)+1 = 146`, 가로 `5*(50-1)+1 = 246`으로, 전체 맵은 146행 x 246열이 된다. 환경 생성자의 기본값 `map_tiles=(1, 1)`은 기본 타일 자체(30x50)와 완전히 같다.

**문/통로 규칙.** 타일을 이어 붙일 때 세로 이음매(좌우로 이웃한 타일 사이의 벽 한 줄)마다 `doors_vertical_seam`(기본 2)개, 가로 이음매(위아래로 이웃한 타일 사이)마다 `doors_horizontal_seam`(기본 3)개의 문을 뚫는다. 문 폭은 `door_width`(기본 2)칸이고, 문 양쪽 끝 셀은 반드시 자유 셀이어야 한다(`sim2d/maps.py::MapConfig`).

- `door_layout="even"`(기본): 이음매의 사용 가능한 구간을 같은 길이의 벽 구간으로 나누는 고정 위치에 문을 놓아 무작위성이 없다. 전체 타일 높이 30칸(모서리 2칸을 뺀 사용 가능 구간 28칸)인 세로 이음매는 오프셋 9와 19, 전체 타일 너비 50칸(사용 가능 구간 48칸)인 가로 이음매는 오프셋 11·24·37에 문이 놓인다.
- `door_layout="random"`: 서로 `min_door_spacing`(기본 8)칸 이상 떨어지도록 시드 기반으로 배치한다. 균등 배치 자리가 막힌 사용자 정의 타일에서는 `"even"`도 이 방식으로 대체된다.
- 벽이 만나는 모서리 줄에는 문을 내지 않으며, 맵 전체의 가장 바깥 테두리 한 겹은 항상 점유 상태로 남고 문 뚫기·연결 보정 어느 쪽도 건드리지 않는다.
- 타일을 모두 이어 붙인 뒤 자유 셀 전체가 4-연결 성분 하나가 되도록(`ensure_single_component=True`, 기본값) 남는 성분이 있으면 가장 짧은 벽 경로를 추가로 뚫어 주 성분에 연결한다.

### 1.4 에이전트 사양과 상태 모델

**에이전트 수와 식별자.** `num_agents`는 1~128 범위만 허용되고(`sim2d/ids.py::MAX_AGENTS = 128`), 환경 생성자의 기본값은 4다. 각 에이전트는 0부터 시작하는 인덱스를 `"agent_001"`부터 `"agent_128"`까지 3자리 숫자로 표기한 id를 받는다(`sim2d/ids.py::format_agent_id`).

**3단계 상태 모델(`AgentStatus`, `sim2d/faults.py`).** 상태는 `ACTIVE(0) -> ACTUATOR_FAILED(1) -> SHUTDOWN(2)` 순서로만 전이하며 절대 되돌아가지 않는다(단조).

| 상태              | 이동              | 센싱                                            | 통신                                                 | 다른 에이전트에게 보이는 모습                                                                                                         |
| ----------------- | ----------------- | ----------------------------------------------- | ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `ACTIVE`          | 가능              | 가능                                            | 가능                                                 | 일반 이웃                                                                                                                             |
| `ACTUATOR_FAILED` | 불가(제자리 고정) | 결정 스텝마다 자기 위치에서 라이다를 한 번 갱신 | 가능 — 위치를 계속 브로드캐스트하는 릴레이 노드 역할 | KNN 이웃 목록에는`is_relay=1`로 표시되고, 계획용 오버레이(`dyn_occupied`) 상에서는 점유 셀로 취급되어 다른 에이전트가 우회하게 만든다 |
| `SHUTDOWN`        | 불가              | 불가                                            | 불가                                                 | 정적 장애물(점유 셀)로 취급                                                                                                           |

(출처: `sim2d/faults.py` 모듈 docstring, `docs/large_scale/SPEC_LARGE_SCALE_ENV.md` §6.) `SHUTDOWN`/`ACTUATOR_FAILED` 취급은 커버리지 계산에 쓰이는 `global_map` 자체는 건드리지 않고, 별도의 계획용 오버레이(`dyn_occupied`)로만 반영되어 관측 채널·행동 마스크·A\* 경로계획·이동 충돌 해소에 점유로 보이게 만든다.

**스폰 규칙(`spawn_mode`, `env.py::_spawn_agents`).**

- `"random"`(기본값): 자유 셀 중에서 `np_random.choice`로 중복 없이 `num_agents`개를 무작위로 뽑는다.
- `"clustered"`: 맵 중심 셀 `(map_width // 2, map_height // 2)`과의 거리순으로 정렬한 자유 셀 중 가장 가까운 `num_agents`개를 순서대로 뽑는다.

### 1.5 장애·통신·릴레이 모델

**장애 프리셋(`sim2d/presets.py::fault_preset`).**

| 프리셋 이름      | 내용                                                                                                                    |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `none`           | `None` — 장애 없음                                                                                                      |
| `shutdown_light` | `FaultConfig(enabled=True, shutdown_rate=5e-4)`                                                                         |
| `actuator_light` | `FaultConfig(enabled=True, actuator_rate=5e-4)`                                                                         |
| `collision`      | `FaultConfig(enabled=True, collision_breakdown=True)`                                                                   |
| `mixed`          | `FaultConfig(enabled=True, shutdown_rate=5e-4, actuator_rate=5e-4, collision_breakdown=True, max_failed_fraction=0.25)` |

`FaultConfig`(`sim2d/faults.py`)의 나머지 기본값: `enabled=False`, `hazard_growth=0.0`, `impact_threshold=1.5`(상대 속력, 단위 cells/micro-step), `breakdown_mode="faster"`, `wear_enabled=False`, `wear_per_wall_hit=0.1`, `wear_per_agent_hit=0.1`, `wear_actuator_threshold=0.5`, `wear_shutdown_threshold=1.0`, `max_failed_fraction=0.5`, `protect_last_active=True`.

- `shutdown_rate`/`actuator_rate`: 매 스텝·매 에이전트마다 독립적으로 적용되는 고장 확률.
- `hazard_growth`(옵트인, 기본 0으로 꺼짐): 무작위 고장 확률이 에피소드 경과 비율에 비례해 커진다(`rate * (1 + hazard_growth * elapsed_fraction)`).
- `collision_breakdown`: 두 로봇의 상대 속력(cells/micro-step)이 `impact_threshold` 이상이면 `breakdown_mode`(`"faster"`=속력이 큰 쪽, `"both"`=양쪽, `"random_one"`=무작위 한쪽)에 따라 최소 한 대를 `SHUTDOWN`으로 영구 전이시킨다.
- `wear_enabled`(옵트인, 기본 꺼짐): 벽·로봇 충돌 1회마다 숨은 손상치가 누적되다 `wear_actuator_threshold`/`wear_shutdown_threshold`를 넘으면 같은 방식으로 상태가 전이된다. 이 손상치는 `info`로 절대 노출되지 않는다(에이전트가 자기 손상 정도를 직접 관측할 수 없다).
- `max_failed_fraction`(기본 0.5)과 `protect_last_active`(기본 True)는 무작위 고장·충돌·마모로 인한 전이에만 적용되는 안전장치로, 마지막 남은 `ACTIVE` 에이전트를 보호하고 동시 고장 대수를 제한한다. 명시적 `inject`와 `schedule`은 이 상한을 무시한다.

**통신 프리셋(`sim2d/presets.py::comm_preset`).**

| 프리셋 이름 | 내용                                                |
| ----------- | --------------------------------------------------- |
| `ideal`     | `CommConfig(enabled=False)` — 통신 항상 완전 그래프 |
| `mesh`      | `CommConfig(enabled=True, comm_range=30.0)`         |

`CommConfig`(`sim2d/comm.py`) 기본값: `enabled=False`, `comm_range=30.0`(칸), `require_los=False`. 활성화되면 `SHUTDOWN`이 아닌 에이전트만 노드가 되고, 거리가 `comm_range` 이하인(옵션 `require_los=True`이면 정답 맵 위 Bresenham 시선까지 통과해야 하는) 쌍끼리 간선을 그어 통신 그래프와 연결 성분을 계산한다.

**릴레이 역할 배정(`sim2d/relay_policy.py`).** `AgentRole`은 `NORMAL=0`, `RELAY=1` 두 값이다. `ACTUATOR_FAILED` 상태는 하드웨어 사실이므로 어떤 정책을 쓰든 항상 `RELAY`로 취급되며, `RelayAssignmentPolicy`는 그 위에 추가로 `RELAY` 역할을 맡을 `ACTIVE` 로봇을 고르는 결정 계층이다.

- `NoOpRelayPolicy`(기본값, `relay_policy=None`일 때 이 정책과 동일하게 동작): 아무도 추가로 고르지 않아 하드웨어 고장 로봇만 릴레이가 되는 기존 동작을 그대로 유지한다.
- `GreedyCDSPolicy`: 통신 그래프의 각 연결 성분 안에서, 강제 백본(`ACTUATOR_FAILED` 로봇, 없으면 최고차수 로봇)을 시작점으로 지배 집합을 탐욕적으로 확장하고 필요하면 최단 경로로 여러 클러스터를 이어 붙여, 릴레이 집합이 연결 지배 집합(CDS)이 되게 만드는 결정적(RNG 사용 안 함) 고전 베이스라인이다.

### 1.6 실행 백엔드

환경 생성자의 `execution_mode`는 `"grid"`(기본값) 또는 `"kinematic"` 두 가지다.

**grid 백엔드(`env.py::_execute_grid`).** 하나의 결정마다 `max_travel_per_decision`(기본 5)번의 마이크로스텝을 돌며, A\*로 계획한 경로를 따라 에이전트를 한 번에 한 칸씩 이산적으로 이동시킨다. 여러 에이전트의 이동 제안은 `sim2d.kernels.resolve_moves` 커널이 한 번에 해소하며, 기본으로 캐스케이드 방식(뒤에서 거부된 이웃 자리로는 아무도 들어갈 수 없음)으로 처리해, 두 로봇이 한 칸에 겹치는 일이 없다. 예전 판정 방식(`strict_moves=False`)은 예전 기록을 재현할 때만 쓴다(2026-10-08부터, 그 전에는 50x30 단일 타일·전체 지도 관측·고장 없음 설정에서 예전 방식이 기본이었다). 이 백엔드는 `planners.types.RobotLimits`를 전혀 참조하지 않는다.

**kinematic 백엔드(`sim2d/execution.py::KinematicExecutor`).** 계획된 목표 셀을 전역 계획기 -> 지역 계획기 -> 안전 필터 -> 제어기 -> 실제 플랜트로 이어지는 계층형 파이프라인에 넘겨 연속 좌표 위에서 로봇을 움직이고, 매 마이크로스텝이 끝난 뒤 반올림된 셀 위치를 환경에 돌려준다. `ExecutionConfig`(`sim2d/execution.py`) 기본값은 다음과 같다.

| 필드              |                          기본값 |
| ----------------- | ------------------------------: |
| `global_planner`  |                       `"astar"` |
| `local_planner`   |                        `"orca"` |
| `safety_filter`   |                         `"cbf"` |
| `controller`      |                         `"pid"` |
| `dt`              |                       0.25 (초) |
| `limits`          | `RobotLimits()` (1.1절 표 참고) |
| `seed`            |                               0 |
| `lookahead`       |                        1.5 (칸) |
| `sensing_radius`  |                        6.0 (칸) |
| `goal_gain`       |                             1.5 |
| `path_tol`        |                       0.25 (칸) |
| `tracking_window` |                              64 |
| `max_neighbors`   |                              16 |
| `max_points`      |                              24 |

**두 백엔드의 핵심 차이.** grid 백엔드는 셀 단위의 이산 이동만 표현하는 반면, kinematic 백엔드는 연속적인 위치·속도·가속도 한계(`RobotLimits`)를 실제로 적용한다. kinematic 백엔드에서는 `RewardConfig.wall_hit_abort`가 아무 효과가 없는데(벽에 부딪힌 로봇은 이 옵션과 무관하게 항상 그 결정의 나머지 동안 정지하도록 실행기가 강제하기 때문), grid 백엔드는 이 옵션이 꺼져 있으면 벽에 막힌 로봇이 경로를 따라 다시 따라잡을 수 있다. 또한 kinematic 백엔드는 반올림된 셀 위치가 서로 겹치는 `shared_cells`가 발생할 수 있는데(두 로봇이 안전 반경만큼만 떨어진 채 같은 셀로 반올림되는 경우), grid 백엔드의 캐스케이드 이동 해소기에는 이런 사례가 없다.

## 2. 학습 방식 (Training Method)

이 절은 이 정책이 `train.py`를 통해 실제로 어떻게 학습되는지를 다룬다: 어떤 강화학습 알고리즘을 쓰는지(2.1), "update 1회"가 코드 상에서 정확히 무엇을 뜻하는지와 그 핵심 하이퍼파라미터(2.2), 학습 도중 성능을 어떻게 측정하는지(2.3), 여러 조건·시드를 비교하는 실험(캠페인)을 어떻게 안전하게 반복 실행하는지(2.4), 그리고 노트북에서 실제로 학습을 시작하는 두 경로(2.5)를 다룬다.

### 2.1 알고리즘 개요

이 프로젝트는 **PPO(Proximal Policy Optimization) 기반의 온폴리시(on-policy) 강화학습**을 쓴다. `train()` 함수는 update마다 `RolloutBuffer()`를 새로 만들어 그 시점 정책으로 직접 모은 경험만 채우고, 그 update의 `ppo_update()` 호출이 끝나면 버퍼를 버린다 — 과거 정책 버전이 모은 경험을 저장해 뒤섞어 쓰는 리플레이 버퍼는 없다. 다만 한 번 모은 버퍼를 `ppo_epochs`(기본 4)회 반복 학습에 쓰는 것은 온폴리시 정의를 깨지 않는다. "다른 정책 버전이 모은 데이터를 재사용하지 않는다"는 뜻이지, "한 번 모은 데이터를 정확히 한 번만 쓴다"는 뜻이 아니다.

여러 로봇(에이전트)을 다루는 방식은 **파라미터를 공유하는 독립학습(shared-parameter Independent PPO, IPPO)**이다. `env.py`/`README.md`가 명시한 설계 제약대로 실행은 탈중앙화되어 있다 — 중앙에서 목표를 배정하지 않고, 다른 에이전트가 고른 목표를 마스킹하지도 않는다. 학습 쪽에서는 이 제약을 다음처럼 구현한다.

- 신경망은 단 하나(`MARLActorCriticMasked` 인스턴스 하나)뿐이고, `num_agents`명의 에이전트가 이 **같은 가중치**를 그대로 공유한다. `build_model()`은 `env`당 모델을 한 번만 만든다.
- `RolloutBuffer`는 각 스텝의 관측·행동·보상 등을 `[에이전트 수]` 차원을 포함한 배열로 쌓고, `ppo_update()`는 이를 `[T, N] → [T*N]`으로 펼쳐 하나의 배치로 취급한다. 즉 에이전트 수는 신경망 구조를 바꾸는 값이 아니라 배치 크기를 늘리는 차원일 뿐이다.
- 각 (스텝, 에이전트) 표본의 어드밴티지·리턴·로그확률은 그 에이전트 자신의 보상 흐름에서만 계산된다(`compute_gae()`). 에이전트 사이에 공유되는 중앙 가치함수나 신용 재분배 항은 손실 함수 안에 없다 — 그래서 "독립"학습이다.

**왜 이 방식을 골랐는가**: 이 과제는 처음부터 탈중앙 실행을 설계 제약으로 못박아 두었으므로, 각 에이전트가 자신의 관측만으로 독립적으로 행동을 결정하는 IPPO 계열이 자연스러운 선택이다. 여기에 파라미터까지 공유하면 — `MARLActorCriticMasked`는 완전 합성곱 구조라 `num_agents`를 생성자 인자로 받지 않는다(`docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md` 7절에서 재확인됨) — 로봇 수가 몇 대든 신경망 하나로 그대로 대응할 수 있어, 에이전트 수마다 별도의 정책을 새로 설계·학습할 필요가 없어진다.

**체크포인트/모델 파일명에 남은 이름의 의미**: `PPOConfig.run_name`의 기본값은 `"masked_ippo_frontier"`이고, 학습이 저장하는 체크포인트는 항상 `best_masked_ippo_frontier.pth`/`last_masked_ippo_frontier.pth`라는 고정 이름을 쓴다(이 이름은 `run_name` 값과 무관하게 코드에 그대로 박혀 있다 — 2.4절에서 이 점이 왜 문제가 되는지 다룬다). 이름을 이루는 세 조각이 알고리즘의 정체를 그대로 드러낸다: `masked`는 신경망 클래스 이름(`MARLActorCriticMasked`)이자 행동 마스킹(유효하지 않은 목표 셀을 `action_mask`로 원천 차단)을, `ippo`는 위에서 설명한 파라미터 공유 독립학습 알고리즘을, `frontier`는 목표 선택 대상이 프론티어(미탐사 경계)·조망점 셀로 제한된 탐사 과제 자체를 가리킨다. `train.py`가 학습 시작 시 로그에 남기는 배너도 그대로 `"=== Masked Frontier IPPO for Decentralized Active SLAM ==="`다.

### 2.2 학습 루프와 핵심 하이퍼파라미터

`train.py`의 `PPOConfig` 데이터클래스가 갖는 실제 기본값 중 학습 루프와 직결된 항목은 다음과 같다(값은 전부 `train.py`의 `PPOConfig` 정의에서 그대로 옮김).

| 필드                |                   기본값 | 의미                                                                                                                         |
| ------------------- | -----------------------: | ---------------------------------------------------------------------------------------------------------------------------- |
| `total_updates`     |                  `50000` | 정책 갱신(update)을 총 몇 번 할지. 이 값 자체가 학습률·엔트로피 계수의 감쇠 스케줄 길이도 정한다(2.4절에서 왜 중요한지 다룸) |
| `rollout_steps`     |                    `128` | update 1회를 위해 환경을 몇 스텝 굴려 경험을 모을지                                                                          |
| `ppo_epochs`        |                      `4` | 한 번 모은 rollout 데이터를 몇 번(epoch) 반복해서 학습할지                                                                   |
| `minibatch_size`    |                    `512` | 한 번의 경사 하강 스텝에 쓰는 표본 수                                                                                        |
| `eval_interval`     |                     `25` | 몇 update마다 평가(`evaluate()`)를 한 번 돌릴지                                                                              |
| `num_eval_episodes` |                      `5` | 한 번의 평가에서 실행하는 에피소드 수                                                                                        |
| `num_agents`        |                      `4` | 동시에 학습하는 에이전트 수 — rollout 배치 크기에 곱해짐(아래 참고)                                                          |
| `max_episode_steps` |                    `120` | 에피소드 하나의 최대 스텝 수(평가 에피소드에도 동일 적용)                                                                    |
| `seed`              |                      `7` | 학습 시드                                                                                                                    |
| `cuda`              |                   `True` | GPU 사용 여부(CLI 스위치는`--no-cuda`)                                                                                       |
| `run_name`          | `"masked_ippo_frontier"` | 로그·런 디렉터리 접두어. 체크포인트 파일명 자체에는 반영되지 않음(2.4절)                                                     |

**"1 update"가 정확히 뜻하는 것**: `train()`의 `for update in range(1, cfg.total_updates + 1):` 루프 한 바퀴가 update 1회이며, 그 안에서 다음이 순서대로 일어난다.

1. 새 `RolloutBuffer()`를 만들고, `select_actions()`로 현재 정책에서 행동을 샘플링해 환경을 `rollout_steps`번 진행하며 경험을 쌓는다. 매 스텝의 경험은 `[에이전트 수]` 차원을 포함하므로, 한 update가 모으는 표본 수는 `rollout_steps × num_agents`다 — 기본값 기준 `128 × 4 = 512`.
2. rollout이 끝나면 `compute_gae()`로 이 배치 전체에 대한 어드밴티지·리턴을 한 번 계산한다(감가율 `gamma=0.99`, GAE `gae_lambda=0.95`).
3. `ppo_update()`가 이 배치를 `ppo_epochs`(기본 4)번 반복해서 학습한다. 매 epoch마다 표본을 무작위로 섞어 `minibatch_size`(기본 512) 단위로 잘라 경사 하강을 수행하고, 한 minibatch의 근사 KL divergence가 `target_kl`(기본 `0.035`)을 넘으면 그 즉시 남은 epoch을 건너뛴다(조기 종료). 기본값 조합(배치 512, 미니배치 512)에서는 epoch마다 미니배치가 정확히 1개이므로, update 1회는 최대 4번(조기 종료되면 그보다 적게)의 경사 하강 스텝으로 이뤄진다.
4. 학습 지표를 `metrics.csv`/`metrics.jsonl`에 `mode="train"` 행으로 기록한다.
5. `update % eval_interval == 0`이면 2.3절의 평가를 한 번 더 실행한다.

즉 `total_updates`는 "경사 하강 스텝 수"가 아니라 "rollout 수집 → GAE → (최대 `ppo_epochs`회) 미니배치 학습"을 한 단위로 하는 **바깥 루프**의 반복 횟수다.

### 2.3 평가 프로토콜

`evaluate()`는 학습 루프와 분리된 **별도의 환경 인스턴스**에서 돈다. `train()`은 시작할 때 `env`(학습용)와 `eval_env`(평가 전용)를 `make_env(cfg)`로 각각 한 번씩 만들어 두므로, 평가가 학습 중인 rollout 상태를 건드리지 않는다.

- **언제**: 학습 루프 안에서 `update % cfg.eval_interval == 0`일 때만 호출된다(기본값 기준 25 update마다 한 번).
- **어떻게 행동을 고르는가**: `evaluate()`는 시작할 때 `model.eval()`로 전환하고(끝나면 `model.train()`으로 복귀), 매 스텝 `torch.argmax(logits, dim=-1)`로 **탐욕적으로(deterministic)** 행동을 고른다 — 학습 rollout이 `torch.distributions.Categorical`에서 확률적으로 샘플링하는 것과 다르다.
- **에피소드 구성**: `num_eval_episodes`(기본 5)개의 에피소드를 `ep = 0, 1, ..., num_eval_episodes-1`로 돌며, 각 에피소드는 `env.reset(seed=cfg.seed + 10_000 + ep)`로 초기화한다.
- **평가 시드와 학습 시드가 갈라지는 공식**: 평가는 `cfg.seed + 10_000 + ep`라는 고정된 오프셋 공식으로 매 체크포인트마다 **항상 같은 `num_eval_episodes`개의 시나리오**를 재현한다. 이는 학습 쪽의 리셋 방식과 다르다 — 학습은 `train()` 시작 시 `env.reset(seed=cfg.seed)`로 딱 한 번만 명시적 시드를 주고, 그 뒤 rollout 루프 안에서 에피소드가 끝나 다시 시작될 때는 `env.reset()`을 시드 없이 호출한다(환경 내부 RNG가 계속 진행된 상태를 그대로 이어받음). 그 결과 같은 `cfg.seed`를 쓰는 서로 다른 조건(예: 보상 프리셋만 다른 두 런)이라도 매 평가 시점의 5개 평가 시나리오는 완전히 동일해져, 조건 간 비교(2.4절, 2.6절 이후 통계)가 "같은 5개 에피소드에서 갈라진 결과"라는 전제를 성립시킨다.
- **기록하는 지표**: 에피소드 하나당 `reward`(매 스텝 `np.mean(rewards)`—에이전트 평균 보상—를 스텝마다 누적한 값), `coverage`(에피소드 마지막 스텝의 `info["coverage"]`), `steps`(종료까지 걸린 스텝 수), `invalid_goals`·`collisions`(에피소드 동안 `info`에서 누적한 값)를 모으고, `evaluate()`는 이 값들을 `num_eval_episodes`개 에피소드에 대해 평균 낸 딕셔너리(`reward, coverage, steps, invalid_goals, collisions`)를 반환한다(`num_eval_episodes=0`이면 전부 0인 딕셔너리).
- **기록과 저장**: 이 평가 결과는 `metrics.csv`/`metrics.jsonl`에 `mode="eval"` 행으로 남는다. 그 직후 `improved = (coverage가 지금까지의 최고보다 큼) or (coverage가 거의 같고 reward가 더 큼)`을 판정해 개선됐으면 `best_eval_coverage`/`best_eval_reward`를 갱신하고 모델 가중치·설정·평가 지표를 고정 경로 `checkpoints/best_masked_ippo_frontier.pth`에 저장한다. 이와 별개로, `total_updates`가 전부 끝나면(평가 개선 여부와 무관하게) 마지막 가중치를 단 한 번 `checkpoints/last_masked_ippo_frontier.pth`에 저장한다.

### 2.4 실험 절차(캠페인)와 체크포인트 보호

**왜 스크리닝 → 확인 2단계로 나누는가**: 이 프로젝트가 실제로 실행한 보상 스케일링 어블레이션(`docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md`)을 예로 들면, 비교해야 할 조건이 여러 개(그 캠페인은 6개)이고 시드도 여러 개 필요한데, 매번 `total_updates`를 크게 잡아 전부 돌리기에는 시간이 부족하다. 그래서 먼저 **Phase 1(스크리닝)**로 적은 update 수(그 캠페인은 400)와 적은 시드(3개, `{7,13,29}`)로 모든 후보 조건을 값싸게 돌려 "분명히 나쁘거나 안전하지 않은" 후보를 거르고, 그중 유망해 보이는 조건 하나만 **Phase 2(확인/confirm)**로 승격시켜 더 큰 update 수(그 캠페인은 1200)와 스크리닝에 쓰지 않은 **완전히 새로운 시드**(그 캠페인은 `{101,103,107,109,113}`)로 다시 검증한다. 스크리닝에 쓴 시드를 확인 단계에서 재사용하지 않는 이유는, 그 시드들이 이미 "어떤 조건을 승격시킬지" 정하는 데 쓰였으므로 같은 시드로 다시 확인하면 승격 결정에 쓰인 증거를 스스로 되풀이해 확인하는 순환 논증이 되기 때문이다. 이 400/1200이라는 구체적인 update 수와 시드 목록은 `run_campaign.py` 자체가 강제하는 규칙이 아니라, 이 특정 캠페인의 그리드 JSON 파일을 설계할 때 내린 선택이라는 점에 유의한다 — 아래에서 설명하는 체크포인트 보호 절차는 어떤 그리드를 돌리든 동일하게 적용된다. 조건별 승격 판단에 쓰는 정확한 통계 절차(시드별 짝지은 차이, 표본표준편차 등)는 이 절의 범위를 넘으므로 위 문서로 넘긴다.

**왜 체크포인트 보호가 필요한가**: `train.py`는 `--run-name`과 무관하게 항상 고정 경로 `checkpoints/best_masked_ippo_frontier.pth`/`checkpoints/last_masked_ippo_frontier.pth`에 저장한다(`run_name`은 로그 파일·런 디렉터리 이름에만 쓰인다 — 2.1절). 따라서 여러 조건을 (동시가 아니라) 순서대로 하나씩 실행해도, 런이 끝날 때마다 바로 앞 런이 남긴 체크포인트를 덮어써 버린다. `scripts/run_campaign.py`는 이 문제를 다음 절차로 막는다(`run_one()`).

1. 런을 시작하기 **직전**에 `nb_utils.backup_checkpoints()`를 호출해 그 시점까지 `checkpoints/`에 남아 있는 `*.pth`를 시각 이름이 붙은 `checkpoints/backups/<타임스탬프>/`로 복사해 둔다.
2. `train.py`를 서브프로세스로 끝까지 실행한다(표준 출력은 `<out_dir>/<run_name>.log`로 보내거나, 노트북 스트리밍 모드에서는 `nb_utils.run_streaming()`으로 셀에 실시간 출력하며 동시에 로그 파일에도 남긴다).
3. 종료 후 `git rev-parse --short HEAD`로 짧은 커밋 해시를 구하고(`git`이 없으면 `"nogit"`), `checkpoints/campaign/<run_name>_<커밋해시>/`라는 **불변 경로**를 만든다. 이 경로에 이미 `*_masked_ippo_frontier.pth`가 있으면(같은 `run_name`을 같은 커밋에서 다시 돌린 경우) 그대로 실패시켜 덮어쓰기를 막는다 — 정말 반복 실행하려면 다른 `run_name`을 써야 한다.
4. `best`/`last` 각 파일에 대해, 그 파일의 수정 시각이 이번 런의 시작 시각보다 이르면(즉 이번 런이 실제로 그 파일을 쓴 적이 없으면) 이전 런이 남긴 파일을 이번 런의 이름으로 잘못 보관하지 않도록 즉시 오류를 낸다.
5. 두 파일을 불변 경로로 복사한 뒤, 원본과 복사본의 `sha256` 해시를 각각 계산해 서로 다르면 즉시 오류를 낸다(해시 검증).
6. 이 런의 이름·설정 오버라이드·커밋 해시·소요 시간·불변 경로·두 파일의 `sha256`·완료 시각을 한 줄 JSON으로 `<out_dir>/campaign_manifest.jsonl`에 남긴다.

`run_grid()`는 그리드 JSON 파일(각 항목이 `{run_name, ...train.py 오버라이드}`)의 각 항목에 대해 위 `run_one()`을 순서대로 호출하며 같은 매니페스트에 이어 쓴다. 노트북에서는 `skip_existing=True`를 켜 두어, 같은 커밋에서 이미 보호된 `run_name`은 건너뛴다 — 여러 런짜리 그리드를 돌리다 중단돼도 셀을 다시 실행하면 끝난 런은 건너뛰고 남은 런부터 이어서 돈다. 이 절차가 끝난 뒤로는 가변 별칭인 `checkpoints/best_*.pth`/`last_*.pth`를 다시 참조하지 않고, 각 런이 남긴 불변 경로 `checkpoints/campaign/<run_name>_<커밋해시>/`만 분석·평가에 쓴다.

### 2.5 실행 방법

`notebooks/01_train_2d_ippo.ipynb`에는 실제로 학습을 시작하는 지점이 **딱 두 곳**뿐이며, 노트북 자체의 주석이 이 둘을 동시에 켜 두지 말라고 명시한다.

- **12절(단일 런)**: `DRY_RUN` 스위치(2절 표에 따른 기본값은 `True`)를 `False`로 바꾼 뒤 `rc, started = nb.start_training(settings, dry_run=DRY_RUN)` 한 줄을 실행한다. `settings`는 그 앞(3~5절)에서 모은 설정 객체이고, `nb_utils.start_training()`은 내부적으로 `run_streaming([PYTHON, "-u", "train.py", *settings.to_args()], ...)`로 `train.py`를 서브프로세스 하나로 띄워 출력은 셀에 실시간으로 흘리고 coverage/reward 곡선은 주기적으로(기본 20초 간격) 다시 그린다.
- **14절(캠페인/그리드)**: `campaign_manifest_path = camp.run_grid(campaign_grid, CAMPAIGN_OUT_DIR, stream=True, dry_run=CAMPAIGN_DRY_RUN, skip_existing=True)` 한 줄이 시작 지점이다. `campaign_grid`는 `docs/large_scale/`에 준비된 그리드 JSON 파일(예: 파일럿용 `campaign_stage2_pilot_grid.json`, 확인용 `campaign_stage2_confirm_grid.json`)에서 읽은, 여러 런의 설정 목록이다. `CAMPAIGN_DRY_RUN`도 기본값은 `True`(명령만 미리 보여줌)다.

**두 경로를 동시에 켜 두면 안 되는 이유**: 12절과 14절 모두 결국 같은 `train.py`를 실행하고, `train.py`는 항상 같은 고정 경로 `checkpoints/best_masked_ippo_frontier.pth`/`checkpoints/last_masked_ippo_frontier.pth`에 저장한다(2.4절). 두 경로를 함께 켜 두면 두 학습 프로세스가 같은 파일을 두고 서로 경쟁하며 덮어쓰게 된다 — 노트북 12절 셀의 주석도 "이 노트북 안에서 학습을 시작하는 경로는 이 줄과 14절, 단 둘뿐이다 — 두 경로를 동시에 켜 두지 않는다"라고 그대로 적혀 있다. 실무적으로는 쓰지 않을 경로의 시작 줄(`nb.start_training(...)` 또는 `camp.run_grid(...)`) 한 줄만 주석 처리하면 된다 — 두 경로 모두 시작 지점이 정확히 한 줄이 되도록 의도적으로 짜여 있다.

## 3. 학습 아키텍처 (Model Architecture)

이 절이 설명하는 모듈은 `model.py`에 정의된 `MARLActorCriticMasked` 하나뿐이다. 이 네트워크가 정책(행동 로짓)과
가치(value)를 동시에 내놓고, 학습 중인 모든 에이전트가 이 네트워크 인스턴스 하나를 그대로 공유한다(공유-파라미터
IPPO, Independent PPO with shared parameters). 아래 서술의 구체적인 수치는 모두 `model.py`, `train.py`,
`sim2d/knn.py`, `env.py`, `sim2d/kernels.py`를 직접 읽고 확인한 값이며, 파라미터 개수처럼 소스에 리터럴로
적혀 있지 않은 값은 해당 소스의 클래스를 그대로 생성해 계산한 값임을 표시해 두었다.

### 3.1 전체 구조 개요

한 에이전트의 순전파는 다음 순서로 진행된다(배치 축 `B`는 실제로는 "에이전트 수 x 시간 스텝 수"이며, 자세한
내용은 3.5절 참고).

```
관측 obs_tensor [B, 5, H, W]              보조 벡터 aux [B, aux_dim] (aux_dim > 0일 때만)
        │                                              │
        ▼                                              │
SpatialMapEncoder                                      │
  (좌표 채널 2개 결합 → stem conv → 잔차 블록 4개)      │
        │                                              │
        ▼  features [B, hidden_dim, H, W]              │
        │◄───────────── aux_embed(aux) 를 모든 칸에 더함 ┘
        │        (aux_dim > 0일 때만; features += aux_embed(aux)[:, :, None, None])
        ▼
  ┌─────────────────────┬───────────────────────────────┐
  ▼                      ▼                               │
actor_head(conv)     avg/max adaptive pooling            │
  │                      │                               │
  ▼                      ▼
logits_2d [B,H,W]    concat → critic_head(Linear)         │
  │                      │
  ▼(reshape)             ▼
logits [B, H*W]       value [B, 1]
  │
  ▼ (valid_mask 로 마스킹)
Categorical(logits=...) → 행동 샘플 / argmax
```

- 입력 관측 텐서는 항상 `[B, 5, H, W]` 형태다(채널 5개 고정, 3.2절 참고). `(H, W)`는 `obs_mode`에 따라
  전체 지도 크기(`map_height x map_width`)이거나 에이전트 중심의 로컬 윈도우 크기(`local_window x local_window`)다 — 어느 쪽이든 네트워크 구조 자체는 동일하다(완전 합성곱 구조, 3.5절 참고).
- `aux_obs=True`일 때만 보조 벡터 `aux [B, aux_dim]`가 함께 들어오며, 인코더가 만든 특징 맵에 더해진 뒤
  행동 로짓과 가치 양쪽에 함께 반영된다(3.3절).
- 출력은 `(logits, value)` 튜플이다. `logits`는 `H*W`개의 이산 셀 각각에 대응하는 "그 셀을 다음 목표로
  선택한다"는 행동 로짓이고(공간적으로 배치된 정책, 즉 목표 지점 선택 정책), `value`는 스칼라 상태 가치다.
- `logits`를 만들 때 `[B, H, W] → reshape(B, -1)`로 평탄화하므로, 평탄 행동 인덱스 `a`와 격자 좌표의 관계는
  `x = a % W`, `y = a // W`다. 이는 `train.py`의 `flat_to_xy()`가 행동을 다시 `(x, y)`로 되돌릴 때 쓰는
  공식과 정확히 일치한다.
- 이 순전파는 `model.py`의 `forward(obs_tensor, valid_mask=None, aux=None)`이며, 학습 루프(`train.py`)의
  `select_actions()`(행동 샘플링), `ppo_update()`(경사 계산), `evaluate()`(평가 시 argmax 행동)가 모두 같은
  함수를 호출한다.

### 3.2 관측 인코더

인코더는 `model.py`의 `SpatialMapEncoder` 클래스이며, 완전 합성곱(fully convolutional) 구조다. 기본
생성자 인자는 `map_width=50, map_height=30, hidden_dim=96, use_coordconv=True`(마지막 인자는 클래스
자체의 기본값이며, `train.py`는 이를 켜진 채로 그대로 쓴다 — 끄는 CLI 옵션은 없다).

**입력 채널 구성**

- 환경이 내놓는 원본 관측은 5채널이다(아래 "관측 채널의 의미" 표 참고).
- `use_coordconv=True`이면 여기에 정규화된 좌표 채널 2개(`x` 방향, `y` 방향 각각 `linspace(-1, 1)`)가
  이어붙어 총 입력 채널은 `5 + 2 = 7`이 된다. 좌표 채널은 학습 파라미터가 아니라 `register_buffer`로 등록된
  고정 버퍼이며, 입력 해상도가 생성자에 준 `(map_height, map_width)`와 다르면(예: 로컬 윈도우처럼 더 작은
  크기) 그 실제 크기에 맞춰 즉석에서 다시 계산한다. 덕분에 인코더 자체는 어떤 `(H, W)`가 들어와도 동작한다.

**레이어 구성**

| 단계         | 레이어                                                                         | 세부 사양                                                               |
| ------------ | ------------------------------------------------------------------------------ | ----------------------------------------------------------------------- |
| stem         | `Conv2d(in_channels, hidden_dim, kernel_size=3, padding=1)`                    | `in_channels`는 위에서 계산한 7(기본값)                                 |
| stem         | `GroupNorm(num_groups=8, num_channels=hidden_dim)`                             | `hidden_dim`은 8의 배수여야 한다(`train.py`의 `validate_config`가 강제) |
| stem         | `ReLU(inplace=True)`                                                           |                                                                         |
| 잔차 블록 x4 | `ResidualBlock(hidden_dim, dilation=d)`, `d = 1, 2, 4, 1` (이 순서로 4개 직렬) | 아래 참고                                                               |

`ResidualBlock`(각 잔차 블록의 내부 구조, `dilation=d`):

1. `conv1 = Conv2d(channels, channels, kernel_size=3, padding=d, dilation=d)`
2. `norm1 = GroupNorm(num_groups=8, num_channels=channels)` → `ReLU`
3. `conv2 = Conv2d(channels, channels, kernel_size=3, padding=1)`(팽창 없음, 항상 `dilation=1`)
4. `norm2 = GroupNorm(num_groups=8, num_channels=channels)`
5. 잔차 연결: 입력을 더한 뒤 `ReLU`로 마무리 — `relu(norm2(conv2(relu(norm1(conv1(x))))) + x)`

4개 블록의 팽창률이 `1 → 2 → 4 → 1`로 늘었다 줄어드는 구조라, 뒤로 갈수록 수용 영역(receptive field)이
넓어졌다가 마지막 블록에서 다시 국소 정보를 다듬는 형태다.

**관측 채널의 의미 (`sim2d/kernels.py`의 `build_map_obs` / `build_local_obs`, `env.py`가 호출)**

| 채널 | `obs_mode="map"` (전체 지도)                                                                                                               | `obs_mode="local"` (로컬 윈도우)                                              |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------- |
| 0    | 계획용 지도(`planning`, 장애물 오버레이 반영)에서 점유(`OCCUPIED`) 셀이면 1                                                                | 지도 밖이거나, 고장 로봇 오버레이 셀이거나, 알려진 장애물이면 1               |
| 1    | 계획용 지도에서 자유(`FREE`) 셀이면 1                                                                                                      | 알려진 자유 셀(오버레이·지도 밖 아님)이면 1                                   |
| 2    | 자기 자신이 서 있는 셀만 1                                                                                                                 | 항상 윈도우 정중앙 칸이 1(에이전트가 항상 창 중심에 오도록 자른 좌표계이므로) |
| 3    | 이웃 에이전트가 서 있는 셀이 1(`neighbor_obs="all"`이면 살아있는 다른 모든 에이전트, `"knn"`이면 `sim2d/knn.py`가 고른 최근접 `knn_k`명만) | 위와 동일한 이웃 목록 중 윈도우 안에 들어오는 것만 표시                       |
| 4    | 에이전트 인덱스를`i / (N-1)`로 정규화한 상수 값을 칸 전체에 채움(`N=1`이면 이 정규화 값은 0)                                               | 위와 동일                                                                     |

두 모드의 차이는 입력 해상도뿐이다: `obs_mode="map"`이면 인코더 입력 `(H, W)`는 `(map_height, map_width)`(기본 `30 x 50`), `obs_mode="local"`이면 `(local_window, local_window)`(기본
`33 x 33`, 홀수만 허용). 이 크기는 `train.py`의 `policy_input_size(env)` 함수가 결정해서
`build_model(env, cfg)`가 `MARLActorCriticMasked`를 생성할 때 그대로 넘긴다. 네트워크 자체는 완전
합성곱이라 이 두 해상도에 대해 구조 변경 없이 동작한다(자세한 근거는 3.5절).

### 3.3 보조 입력(aux) 결합

`aux_obs=True`일 때만 켜지는 경로다. 기본값은 `aux_obs=False`이며 이때 `aux_dim=0`이고 아래 결합 절차
전체가 존재하지 않는다(모델에 `aux_embed` 서브모듈 자체가 생성되지 않는다).

**aux_dim 공식** (`sim2d/knn.py`)

```
KNN_FEATURES = 5   # 이웃 1명당: dx/R, dy/R, dist/R, is_relay, valid
AUX_EXTRA    = 6   # 자기 상태 원-핫(3) + 프런티어 힌트(3)
aux_dim(k) = k * KNN_FEATURES + AUX_EXTRA = 5k + 6
```

`knn_k`의 기본값은 8이므로 기본 `aux_dim = 5*8 + 6 = 46`이다. 이 값은 `env.py`의
`self.aux_dim = _knn.aux_dim(self.knn_k) if self.aux_obs else 0`에서 계산되어 환경 속성이 되고,
`train.py`의 `build_model()`이 `MARLActorCriticMasked(width, height, cfg.hidden_dim, aux_dim=env.aux_dim)`로 그대로 모델 생성자에 넘긴다.

**보조 벡터가 만들어지는 과정**

1. `sim2d/knn.py`의 `knn_neighbors()`가 에이전트별로 최근접 이웃 최대 `knn_k`명을 고른다. 후보 조건은
   (a) 통신 가능 상태(`SHUTDOWN`이 아님), (b) 같은 통신 연결 성분(`component_id`)에 속함, (c) 거리가
   `knn_radius` 이내(기본값은 `env.py` 생성자에서 `2.0 * lidar_radius`, `lidar_radius` 기본 5이므로
   기본 `knn_radius=10`) — 이 세 조건을 만족하는 이웃 중 가까운 순으로 정렬하고 동률이면 에이전트 인덱스가
   빠른 쪽을 우선한다. 자리가 남으면 `idx=-1`로 패딩한다.
2. `encode_knn()`이 이웃마다 5개 특징 `[dx/R, dy/R, dist/R, is_relay, valid]`을 만든다(`R`은
   `knn_radius`). 패딩된 자리는 5개 모두 0이다.
3. `build_aux()`가 이 `k*5`개 값을 이웃 순서대로 펼치고, 그 뒤에 자기 상태 원-핫 3칸(`AgentStatus`의
   `ACTIVE` / `ACTUATOR_FAILED` / `SHUTDOWN`, `NUM_STATUSES=3`)과 프런티어 힌트 3칸(가장 가까운 탐사
   가능 프런티어 방향 단위벡터 2개 + 지도 대각선 길이로 정규화한 거리 1개, 도달 가능한 프런티어가 없으면
   방향은 0, 거리는 "가장 멀다"는 뜻으로 1)을 이어붙여 길이 `5k+6`짜리 벡터를 만든다.

**모델 안에서의 결합** (`model.py`)

- `aux_dim > 0`이면 `aux_embed = Sequential(Linear(aux_dim, hidden_dim), ReLU(inplace=True), Linear(hidden_dim, hidden_dim))`가 만들어진다.
- 순전파에서 `features = features + aux_embed(aux)[:, :, None, None]`로, 인코더가 뽑은 특징 맵의
  **모든 공간 위치(H, W 전체)에 동일하게 방송(broadcast)해서 더한다.** 이 덧셈은 인코더 출력 직후,
  행동 헤드와 가치 헤드로 갈라지기 전에 일어나므로 aux 정보는 행동 로짓과 가치 양쪽에 똑같이 반영된다.
- `aux_embed`는 `__init__` 안에서 `_init_weights()`(트렁크 전체의 직교 초기화)를 다 마친 **뒤에** 만들어진다.
  레이어를 만드는 순간 난수 스트림을 소비하기 때문에, 이 순서 덕분에 같은 시드로 만든 `aux_dim=0` 모델과
  `aux_dim>0` 모델은 공유하는 파라미터(이름·모양·순서·초기값)가 완전히 동일하다(`model.py`의 클래스 문서화
  주석에 명시).
- `aux_embed`의 초기화: 첫 번째 `Linear`는 `orthogonal_(gain=calculate_gain("relu"))` + 편향 0, 마지막
  `Linear`는 `orthogonal_(gain=1.0)` + 편향 0(이미 크기가 O(1)인 특징 맵에 더해지는 값이라 마지막 층을
  일부러 더 키우지 않는다).

### 3.4 출력 헤드

**행동(정책) 로짓 헤드 — `actor_head`**

```
Conv2d(hidden_dim, hidden_dim // 2, kernel_size=3, padding=1)
ReLU(inplace=True)
Conv2d(hidden_dim // 2, 1, kernel_size=1)
```

기본값(`hidden_dim=96`)에서는 `96 → 48 → 1` 채널로 줄어든다. 출력 `[B, 1, H, W]`를 `squeeze(1)`로
`[B, H, W]`로 만든 뒤 `reshape(batch, -1)`로 평탄화해 `[B, H*W]` 로짓을 얻는다(`H*W`가 곧 이산 행동의 개수,
`num_actions`). 전체-지도 모드는 기본값(`50 x 30`)에서 `num_actions = 50 * 30 = 1500`이고, 로컬 모드는
기본값(`33 x 33`)에서 `num_actions = 33 * 33 = 1089`다.

**마스킹된 행동 분포를 만드는 절차**

1. `valid_mask`(모양 `[B, H*W]`, bool)가 주어지면 실수형이어도 `> 0`으로 bool 변환한다.
2. 만약 어떤 배치 행(에이전트-스텝)이 유효한 행동이 하나도 없다면, 안전장치로 그 행의 0번 행동만 강제로
   유효 처리한다(`valid_mask[no_valid, 0] = True`) — 실제로는 환경 쪽 액션 마스크가 "갈 곳이 없으면
   자기 칸이라도 유효"하도록 보장하므로 이 경로는 마지막 방어선이다.
3. 유효하지 않은 칸의 로짓을 `torch.finfo(dtype).min`(그 실수형에서 표현 가능한 가장 작은 유한값, `-inf`가
   아님 — 이후 softmax/log-softmax 계산에서 NaN이 나지 않도록 하기 위함)으로 채운다.
4. 이렇게 마스킹된 로짓으로 `torch.distributions.Categorical(logits=...)`를 만들어 학습 중에는 샘플링
   (`select_actions`), 평가 중에는 `argmax`(`evaluate`)로 행동을 고른다.

**가치 헤드 — `critic_head`**

```
avg_pool = adaptive_avg_pool2d(features, output_size=1).flatten(1)   # [B, hidden_dim]
max_pool = adaptive_max_pool2d(features, output_size=1).flatten(1)   # [B, hidden_dim]
pooled   = concat([avg_pool, max_pool], dim=1)                       # [B, hidden_dim * 2]

Linear(hidden_dim * 2, hidden_dim)
ReLU(inplace=True)
Linear(hidden_dim, 1)
```

기본값에서는 `192 → 96 → 1`. 전역 평균/최댓값 풀링으로 공간 차원을 먼저 없애기 때문에, `critic_head`의
파라미터 모양도 `(H, W)`와 무관하다.

**가중치 초기화** (`_init_weights`, `model.py`)

- 모델 안의 모든 `Conv2d`/`Linear`는 기본적으로 `orthogonal_(gain=calculate_gain("relu"))` + 편향 0으로
  초기화된다.
- 예외: `actor_head`의 마지막 `Conv2d`(1채널 출력)는 `gain=0.01`로 다시 덮어써서, 학습 시작 시 정책이
  거의 균일 분포에 가깝게 출발하도록 한다.
- 예외: `critic_head`의 마지막 `Linear`는 `gain=1.0`으로 다시 덮어쓴다.

**실제 파라미터 개수** (기본 하이퍼파라미터 `hidden_dim=96`, 지도 `50 x 30`으로 `model.py`의
클래스를 직접 생성해 계산한 값 — 소스 문자열이 아니라 실행 결과다)

| 구성                                             | 파라미터 수 |
| ------------------------------------------------ | ----------- |
| `aux_dim=0`(기본, `aux_obs` 꺼짐) 전체           | 732,386     |
| ──`encoder`(stem + 잔차 블록 4개)                | 672,192     |
| ──`actor_head`                                   | 41,569      |
| ──`critic_head`                                  | 18,625      |
| `aux_dim=46`(`aux_obs` 켜고 기본 `knn_k=8`) 전체 | 746,210     |
| ──`aux_embed` 추가분                             | 13,824      |

`aux_dim=0`과 `aux_dim=46` 두 모델을 같은 시드로 만들어 비교하면 `aux_embed`를 제외한 모든 파라미터의
이름·모양·순서가 정확히 일치함을 직접 확인했다(3.3절에서 설명한 초기화 순서 덕분).

### 3.5 파라미터 공유

`model.py`의 `MARLActorCriticMasked` 클래스 문서는 스스로를 "공유-파라미터(shared-parameter) IPPO
actor-critic"이라고 규정한다. 실제로 `train.py`의 `train()` 함수는 네트워크 인스턴스를 단 한 번
(`model = build_model(env, cfg).to(device)`) 만들고, 옵티마이저도 `optim.Adam(model.parameters(), ...)`
하나뿐이다. 에이전트마다 별도의 네트워크나 별도의 파라미터 블록은 존재하지 않는다.

**공유가 구현되는 방식**

- 롤아웃 중 행동 선택(`select_actions`)은 그 스텝의 관측 텐서 `[N, 5, H, W]`(`N = env.num_agents`)를
  통째로 모델에 한 번 넣는다. 즉 에이전트 축이 곧 배치(batch) 축이 되어, 같은 가중치가 각 에이전트의
  관측을 독립적으로(그러나 동시에, 배치 연산으로) 통과시킨다.
- PPO 갱신(`ppo_update`)에서는 시간 축과 에이전트 축을 가진 롤아웃 버퍼 `[T, N, ...]`을 `[T*N, ...]`로
  펼쳐서 역시 같은 모델 하나로 순전파·역전파한다. 고장으로 비활성(`active=False`) 처리된 (스텝, 에이전트)
  행만 `active_idx`로 걸러내고, 그 외에는 에이전트를 구분하지 않고 동일하게 학습한다.

**이것이 에이전트 수(N)와 무관하게 동작하는 이유**

모델 생성자 `MARLActorCriticMasked(map_width, map_height, hidden_dim, aux_dim)`는 애초에 `num_agents`를
인자로 받지 않는다. 이는 우연이 아니라 다음과 같이 각 구성 요소가 전부 `N`과 무관하게 크기가 고정되도록
설계되어 있기 때문이다.

1. **인코더와 행동 헤드는 완전 합성곱이다.** `Conv2d`/`GroupNorm` 계층의 파라미터 모양은 채널 수와 커널
   크기에만 좌우되며(3.2·3.4절의 레이어 표), 입력의 공간 크기 `(H, W)`에도, 물론 에이전트 수 `N`에도
   좌우되지 않는다. 같은 커널이 모든 위치에 동일하게 적용되므로 `obs_mode="map"`의 `50 x 30`과
   `obs_mode="local"`의 `33 x 33`을 구조 변경 없이 그대로 처리할 수 있다(`MARLActorCriticMasked`의
   클래스 문서에도 이 점이 명시되어 있다).
2. **가치 헤드는 전역 풀링으로 공간 차원을 먼저 없앤다.** `critic_head`에 들어가기 전에
   `adaptive_avg_pool2d`/`adaptive_max_pool2d`로 특징 맵을 `hidden_dim`짜리 벡터로 요약하므로,
   `critic_head`의 `Linear` 파라미터 모양도 `(H, W)`나 `N`과 무관하다.
3. **다른 에이전트에 대한 정보가 이미 고정 크기로 압축되어 들어온다.** 네트워크가 직접 `N`을 볼 수 있는
   경로는 "다른 에이전트가 몇 명이고 어디 있는가"뿐인데, 이 정보는 모델에 닿기 전에 이미 크기가 고정된
   형태로 바뀐다.
   - 관측 채널 3(이웃 칸 표시, 3.2절)은 다른 에이전트가 몇 명이든 항상 같은 `H x W` 격자 위에 0/1로
     래스터화된 채널 1개일 뿐이다.
   - 보조 벡터(3.3절)는 전체 `N`명이 아니라 고정된 `knn_k`명의 최근접 이웃만 사용하며, 남는 자리는
     0으로 패딩한다. 그래서 `aux_dim = 5*knn_k + 6`은 `knn_k`에는 좌우되지만 `num_agents`에는 전혀
     좌우되지 않는다.

정리하면, 이 모델이 `N`에 무관하게 동작하는 것은 "적당히 잘 일반화되기를 바라는" 경험적 속성이 아니라,
네트워크의 모든 학습 파라미터가 처음부터 `hidden_dim`·`aux_dim`·(합성곱이므로 사실상 무관한) 입력
채널 수에 의해서만 정해지도록 짜여 있기 때문이라는 구조적 근거다. 다만 이 설계가 실제로 서로 다른 `N`으로
학습한 뒤 다른 `N`에 그대로 적용해도 성능이 유지되는지(가중치 전이 실험)는 이번에 읽은 `model.py` /
`train.py` / `env.py` / `sim2d/knn.py` 범위 안에서는 확인되지 않았으므로 — 미확인.

## 4. Loss 구성 (Loss Composition)

이 절은 `train.py`의 `ppo_update()` 함수와 `compute_gae()` 함수, 그리고 `PPOConfig` 데이터클래스에 정의된 하이퍼파라미터를 근거로 정책이 실제로 무엇을 최소화/최대화하도록 학습되는지 서술한다. 아래 계수들은 모두 `PPOConfig`의 기본값이며, `train.py`의 커맨드라인 인자 목록(`build_parser()`)에는 `gamma`, `gae_lambda`, `clip_coef`, `value_clip_coef`, `value_loss_coef`, `entropy_coef_start`, `entropy_coef_end`, `lr`, `max_grad_norm`, `target_kl` 중 어느 것도 노출되어 있지 않다. 즉 현재 학습 스크립트를 CLI로 실행하는 한 이 값들은 항상 아래 표의 기본값 그대로 사용된다.

| 이름                    | 소스 변수명 (`PPOConfig` 필드) | 기본값  |
| ----------------------- | ------------------------------ | ------- |
| 감가율                  | `gamma`                        | `0.99`  |
| GAE 람다                | `gae_lambda`                   | `0.95`  |
| 정책 클리핑 비율        | `clip_coef`                    | `0.20`  |
| 가치 클리핑 비율        | `value_clip_coef`              | `0.20`  |
| 가치 손실 계수          | `value_loss_coef`              | `0.50`  |
| 엔트로피 계수(시작)     | `entropy_coef_start`           | `0.030` |
| 엔트로피 계수(종료)     | `entropy_coef_end`             | `0.006` |
| 학습률                  | `lr`                           | `3e-4`  |
| 그래디언트 노름 상한    | `max_grad_norm`                | `0.50`  |
| 목표 KL(조기 종료 기준) | `target_kl`                    | `0.035` |
| PPO 에폭 수             | `ppo_epochs`                   | `4`     |
| 미니배치 크기           | `minibatch_size`               | `512`   |

### 4.1 전체 손실 구성

한 번의 `ppo_update()` 호출에서 각 미니배치마다 계산되는 총 손실은 정책 손실, 가치 손실, 엔트로피 보너스 세 항의 합이며, `train.py`의 실제 구현은 다음과 같다.

```python
loss = policy_loss + cfg.value_loss_coef * value_loss - entropy_coef * entropy
```

수식으로 쓰면

```
L_total = L_policy + value_loss_coef · L_value − entropy_coef(t) · H[π]
```

이다. `L_policy`는 PPO 클리핑 서로게이트 손실(4.2), `L_value`는 클리핑된 가치 함수 손실(4.3), `H[π]`는 정책 분포의 엔트로피(4.4)다. `entropy_coef(t)`는 업데이트 진행률에 따라 선형으로 감쇠하는 값이며(4.4), `value_loss_coef`만 학습 내내 고정된 `0.50`이다. 이 손실은 롤아웃에서 수집된 [T, N] 샘플(T=`rollout_steps`, N=에이전트 수) 중 그 시점에 활성 상태였던 (스텝, 에이전트) 조합에 대해서만 계산되며, 고장으로 비활성화된 에이전트의 데이터는 포함되지 않는다(4.7 참고). `loss.backward()`로 역전파한 뒤 그래디언트를 클리핑하고(4.6) `optimizer.step()`을 호출하는 구조다.

### 4.2 정책 손실(클립 서로게이트)

새 정책과 롤아웃 당시 정책의 로그확률 비율(importance ratio)은 다음과 같이 계산된다.

```python
log_ratio = new_log_probs - b_old_log_probs[mb_idx]
ratio = torch.exp(log_ratio)
```

여기서 `new_log_probs`는 미니배치의 관측/마스크(옵션에 따라 보조 입력 `aux` 포함)를 현재 정책 `model`에 다시 통과시켜 얻은 `torch.distributions.Categorical(logits=logits)` 분포에서, 실제로 선택되었던 행동 `b_actions[mb_idx]`에 대한 로그확률이고, `b_old_log_probs`는 행동을 선택하던 시점(`select_actions()`)에 이미 저장해 둔 로그확률이다.

클리핑된 서로게이트 손실은 어드밴티지 `b_adv`(4.5에서 정규화된 값)를 이용해 다음과 같이 계산된다.

```python
unclipped = -b_adv[mb_idx] * ratio
clipped = -b_adv[mb_idx] * torch.clamp(ratio, 1.0 - cfg.clip_coef, 1.0 + cfg.clip_coef)
policy_loss = torch.max(unclipped, clipped).mean()
```

클리핑 비율의 실제 변수명은 `clip_coef`, 기본값은 `0.20`이며, 비율 `ratio`를 `[1 - clip_coef, 1 + clip_coef] = [0.80, 1.20]` 구간으로 제한한다. 코드는 PPO 논문의 `min(...)` 최대화 목적을 부호를 뒤집어 `max(...)`를 최소화하는 형태로 구현했으며, 결과는 동일하다.

부가적으로 두 가지 진단값이 함께 계산되지만 손실 자체에는 들어가지 않는다.

- `approx_kl = ((ratio - 1.0) - log_ratio).mean()` — 근사 KL 발산. 한 미니배치의 `approx_kl`이 `target_kl`(`0.035`)을 넘으면 `early_stop = True`가 설정되고, 해당 PPO 에폭의 나머지 미니배치까지는 처리한 뒤 바깥 에폭 루프(`for _ in range(cfg.ppo_epochs)`)를 즉시 종료한다. 즉 한 번의 `ppo_update()` 호출이 `ppo_epochs`(기본 `4`)회를 다 채우지 못하고 조기 종료될 수 있다.
- `clip_frac = ((ratio - 1.0).abs() > cfg.clip_coef).float().mean()` — 클리핑이 실제로 발동한 샘플 비율. `metrics.csv`에 기록되는 모니터링 지표일 뿐, 손실 계산에는 쓰이지 않는다.

### 4.3 가치 손실

가치 손실도 정책 손실과 마찬가지로 클리핑을 적용한 형태다.

```python
value_pred_clipped = b_old_values[mb_idx] + torch.clamp(
    new_values - b_old_values[mb_idx], -cfg.value_clip_coef, cfg.value_clip_coef
)
value_loss_unclipped = (new_values - b_returns[mb_idx]).pow(2)
value_loss_clipped = (value_pred_clipped - b_returns[mb_idx]).pow(2)
value_loss = 0.5 * torch.max(value_loss_unclipped, value_loss_clipped).mean()
```

`new_values`는 미니배치를 현재 `model`에 통과시켜 얻은 가치 예측, `b_old_values`는 롤아웃 당시 저장된 가치 예측, `b_returns`는 GAE로부터 얻은 리턴(`advantages + values`, 4.5 참고)이다. 손실 형태는 평범한 MSE(제곱오차)에 PPO 스타일 가치 클리핑을 더한 것이며, 클리핑 비율의 실제 변수명은 `value_clip_coef`, 기본값 `0.20`이다. 최종적으로 이 값에 `0.5`를 곱한 뒤 평균을 취하고, 전체 손실에 더해질 때 다시 `value_loss_coef`(기본값 `0.50`)가 곱해진다.

### 4.4 엔트로피 보너스

정책 분포 `Categorical(logits=logits)`의 엔트로피 평균이 손실에서 빠지는(즉, 목적함수에는 더해지는) 형태로 들어간다.

```python
entropy = dist.entropy().mean()
...
loss = policy_loss + cfg.value_loss_coef * value_loss - entropy_coef * entropy
```

엔트로피 항은 행동 분포가 너무 빨리 결정론적으로 수렴하지 않도록(탐험 유지) 정책이 다양한 행동에 확률을 분산시키게 유도하는 역할을 한다. `entropy_coef`는 고정값이 아니라 업데이트 진행률에 따라 선형으로 감쇠하는 스케줄을 따른다.

```python
frac = 1.0 - (update_idx - 1.0) / max(1.0, float(cfg.total_updates))
entropy_coef = cfg.entropy_coef_end + (cfg.entropy_coef_start - cfg.entropy_coef_end) * frac
```

`update_idx`는 현재 업데이트 번호(1부터 `cfg.total_updates`까지), `cfg.total_updates`는 전체 업데이트 횟수(기본값 `50000`)다. `frac`은 학습 시작 시 `1.0`, 학습 종료 시 `0`에 가까운 값으로 선형 감소한다. 그 결과 `entropy_coef`는 학습 시작 시 `entropy_coef_start`(`0.030`)에서 시작해 학습 종료 시 `entropy_coef_end`(`0.006`)에 가까워지는 선형 감쇠 스케줄을 따른다.

### 4.5 어드밴티지 추정(GAE)

어드밴티지와 리턴은 `ppo_update()`가 아니라 그 직전에 호출되는 `compute_gae()`에서 계산된다. `gamma`, `gae_lambda`의 실제 기본값은 각각 `0.99`, `0.95`다.

```python
delta = rewards[t] + cfg.gamma * next_value * nonterminal - values[t]
last_gae = delta + cfg.gamma * cfg.gae_lambda * nonterminal * last_gae
advantages[t] = last_gae
...
returns = advantages + values
```

여기서 `nonterminal = (1.0 - dones[t]) * next_active`인데, `next_active`는 다음 스텝(또는 롤아웃 마지막 스텝의 경우 부트스트랩 시점, `last_active`)에서 해당 에이전트가 활성 상태였는지를 나타내는 플래그다. 즉 에피소드가 끝나지 않았더라도(`done=False`) 에이전트가 고장으로 비활성화되는 전이는 그 에이전트에 한해 종료 상태로 취급되어, 아무도 학습하지 않는 가치로부터 부트스트랩하지 않는다(4.7 참고). `returns`는 어드밴티지에 가치 예측을 더한 값으로, 4.3의 가치 손실 타깃으로 쓰인다. `ppo_update()`에 진입한 직후에는 활성 샘플만을 대상으로 어드밴티지를 표준화한다.

```python
adv_active = b_adv[active_idx]
b_adv = (b_adv - adv_active.mean()) / (adv_active.std(unbiased=False) + 1e-8)
```

### 4.6 그래디언트 클리핑과 최적화기

최적화기는 Adam(`torch.optim.Adam`, `train.py`에서는 `optim.Adam`으로 임포트)이며, 다음과 같이 생성된다.

```python
optimizer = optim.Adam(model.parameters(), lr=cfg.lr, eps=1e-5)
```

초기 학습률은 `PPOConfig.lr`의 기본값 `3e-4`다. `eps=1e-5`는 `PPOConfig` 필드가 아니라 이 생성 호출에 박혀 있는 리터럴 값이다. 학습률에는 아래와 같은 선형 감쇠 스케줄이 걸려 있으며, 4.4의 `frac`을 그대로 재사용한다.

```python
lr_now = cfg.lr * max(0.10, frac)
for group in optimizer.param_groups:
    group["lr"] = lr_now
```

즉 학습률은 `cfg.lr`(`3e-4`)에서 시작해 `frac`이 `0.10` 밑으로 내려가기 전까지는 선형으로 줄어들고, 그 이후(대략 학습 후반부)에는 초기값의 `10%`인 `3e-5`에서 바닥을 유지한다(`entropy_coef` 스케줄과 달리 학습률에는 이 `0.10` 하한이 적용된다는 점이 다르다).

역전파 이후 파라미터 갱신 전에 그래디언트 노름을 클리핑한다.

```python
loss.backward()
torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
optimizer.step()
```

그래디언트 노름 상한의 실제 변수명은 `max_grad_norm`, 기본값은 `0.50`이다. 하나의 롤아웃(`rollout_steps`, 기본 `128`스텝 × 에이전트 수)에 대해 `ppo_epochs`(기본 `4`)회 반복하며, 매 에폭마다 활성 샘플을 무작위로 섞어 `minibatch_size`(기본 `512`) 단위로 나눠 각 미니배치마다 위 손실 계산 → 역전파 → 클리핑 → `optimizer.step()`을 한 번씩 수행한다.

### 4.7 비활성 에이전트 처리

고장(fault)으로 인해 행동을 실행하지 못한 에이전트는 손실 계산 전체에서 제외된다. 이 처리는 세 단계로 이루어진다.

**1) 활성 플래그의 생성.** 매 환경 스텝마다 `acting_mask(active_before, next_info)` 함수가 그 스텝에서 각 에이전트의 결정이 실제로 실행되었는지를 나타내는 `bool[N]` 배열을 만든다. `active_before`는 행동을 고를 당시의 `info["agent_active"]`다. 이 스텝에서 발생한 고장 이벤트(`next_info["fault_events"]`) 중 스텝 시작 때 생기는 것(원인 `random`, `scheduled`, `manual`)이 있으면 해당 에이전트의 행동은 실행되지 않은 것으로 보고 비활성 처리한다. 반대로 이동 중이나 이동 뒤에 생기는 고장(원인 `collision` 충돌 고장, `agent`/`wall` 마모)은 그 스텝의 결정이 실행되고 보상도 받은 뒤이므로 유효한 샘플로 남는다(`train.POST_MOVE_FAULT_CAUSES`). 알 수 없는 원인은 보수적으로 스텝 시작 고장으로 취급한다. 2026-09-30 이전에는 `collision`만 남기고 마모 원인도 빼고 있었다. 이 플래그는 `RolloutBuffer.active`(속성명 `agent_active`로도 접근 가능)에 스텝마다 저장된다.

**2) 어드밴티지 계산에서의 처리.** `compute_gae()`는 다음 스텝(또는 부트스트랩 시점)에서 에이전트가 비활성이 되는 전이를 종료 상태로 취급한다(`nonterminal = (1.0 - dones[t]) * next_active`, 4.5 참고). 고장 난 에이전트는 그 이후로는 보상도, 학습 신호도 얻지 않으므로 아무도 학습하지 않는 가치 추정치로부터 부트스트랩하지 않도록 막는 처리다.

**3) 손실 계산에서의 마스킹.** `ppo_update()`는 [T, N] 배치를 평탄화한 뒤 활성 인덱스만 추려낸다.

```python
active_idx = torch.nonzero(b_active, as_tuple=False).squeeze(1)
n_active = int(active_idx.numel())
```

어드밴티지 정규화 통계(평균/표준편차)는 활성 샘플(`adv_active = b_adv[active_idx]`)만으로 계산되고(4.5), 각 PPO 에폭의 미니배치도 `active_idx`를 무작위로 섞은 뒤 그 안에서만 잘라낸다(`perm = active_idx[torch.randperm(n_active, ...)]`). 그 결과 비활성 (스텝, 에이전트) 샘플의 관측·행동·로그확률은 `model`의 순전파에 한 번도 들어가지 않으며, `policy_loss`, `value_loss`, `entropy` 어디에도 기여하지 않는다. 롤아웃 전체에서 활성 샘플이 하나도 없는 경우(`n_active == 0`)에는 에폭 루프 자체를 건너뛰고 모든 손실 값을 `0.0`으로 반환하며, 이번 업데이트에서는 어떤 그래디언트 스텝도 일어나지 않는다. 활성 샘플의 비율(`active_frac = n_active / batch_size`)은 손실 계산에는 쓰이지 않는다. 다만 이 값이 남는 곳은 `metrics.csv`가 아니라 콘솔/텍스트 학습 로그다. `ppo_update()`가 반환하는 `active_frac`은 학습 루프에서 5번의 업데이트마다 한 번씩 찍히는 `logger.info` 진행 로그(포맷 문자열의 `act %.2f` 항목)에만 쓰이며, `metrics.csv`·`metrics.jsonl`을 만드는 `MetricWriter.FIELDNAMES` 목록(`policy_loss`, `value_loss`, `entropy`, `approx_kl`, `clip_frac`, `entropy_coef`, `lr` 등을 포함)에는 `active_frac`이 들어 있지 않아, 두 파일 어디에도 기록되지 않는다.

## 5. 알고리즘 입출력 (Algorithm Input/Output)

이 절은 `env.py`(관측·행동·`info` 딕셔너리), `sim2d/kernels.py`·`sim2d/knn.py`·`sim2d/fields.py`(관측 채널·보조 벡터의 실제 계산), `model.py`(정책망 `forward()`), `train.py`(둘을 실제로 잇는 호출부)를 직접 읽고 확인한 내용만 담는다. 수치·필드명은 전부 코드에서 그대로 가져왔으며, 추정한 값은 없다.

### 5.1 환경 관측 공간

`MultiAgentExplorationEnv`의 `observation_space`는 `obs_mode`와 무관하게 항상 5채널이다.

```
observation_space = Box(low=0.0, high=1.0, shape=(num_agents, 5, obs_h, obs_w), dtype=float32)
```

- `obs_mode="map"`(기본값)일 때: `obs_h = map_height`, `obs_w = map_width`. 기본 맵(타일 `(1,1)`)에서는 `map_height=30`, `map_width=50`이므로 관측 텐서는 `[N, 5, 30, 50]`이다.
- `obs_mode="local"`일 때: `obs_h = obs_w = local_window`(홀수, 기본값 `33`)이므로 관측 텐서는 `[N, 5, 33, 33]`이다.

두 모드 모두 5개 채널의 의미는 아래와 같다(`sim2d/kernels.py`의 `build_map_obs` / `build_local_obs`, `env.py`의 `_get_obs()`가 실제로 채우는 값).

**`obs_mode="map"`** — `build_map_obs(d.planning, positions, neighbor_idx, agent_norm)`. `d.planning`은 `global_map`(알려진 지도)에 고장난 에이전트의 위치를 `OCCUPIED`로 덮어쓴 계획용 지도다.

| 채널 | 의미                      | 값                                                                                                                    |
| ---- | ------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| 0    | 장애물(계획용 지도 기준)  | `planning[y,x] == -1`(OCCUPIED)이면 `1.0`, 아니면 `0.0`                                                               |
| 1    | 빈 공간(계획용 지도 기준) | `planning[y,x] == 1`(FREE)이면 `1.0`, 아니면 `0.0`(미지 셀 `UNKNOWN=0`은 채널 0·1 모두 `0.0`)                         |
| 2    | 자기 자신                 | 에이전트`i`의 현재 셀 `(px, py)`만 `1.0`, 나머지 `0.0`                                                                |
| 3    | 이웃 에이전트             | `neighbor_idx[i]`에 실린 다른 에이전트들의 현재 셀에 `1.0`(아래 "neighbor_obs" 참고)                                  |
| 4    | 에이전트 정규화 인덱스    | 셀 전체에 상수`agent_norm[i] = i / max(1, N-1)`을 채움(위치 정보가 아니라 "몇 번째 에이전트인가"를 0~1로 정규화한 값) |

**`obs_mode="local"`** — `build_local_obs(global_map, overlay, positions, local_window, neighbor_idx, agent_norm)`. 에이전트 중심으로 `local_window x local_window` 크기의 자른 창(crop)이며, 창 내부 좌표 `(cx, cy)`는 전역 셀 `(px+cx-half, py+cy-half)`에 대응한다(`half = local_window // 2`).

| 채널 | 의미                   | 값                                                                                                                                                                   |
| ---- | ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0    | 장애물                 | 창 밖(맵 바깥)이거나,`overlay[gy,gx]`(고장 에이전트에 의한 동적 점유)가 참이거나, `global_map[gy,gx] == -1`이면 `1.0`                                                |
| 1    | 빈 공간                | 채널 0이`0.0`이면서 `global_map[gy,gx] == 1`이면 `1.0`, 아니면 `0.0`                                                                                                 |
| 2    | 자기 자신              | 창의 정중앙 셀`(half, half)`만 `1.0`(항상 창 중앙에 고정, 실제 맵 좌표가 아님)                                                                                       |
| 3    | 이웃 에이전트          | `neighbor_idx[i]`의 이웃 중 상대 오프셋 `(dx,dy) = pos[j]-pos[i]`이 `[-half, half]` 범위 안에 들어오는 것만 `(half+dy, half+dx)`에 `1.0`(창 밖 이웃은 표시되지 않음) |
| 4    | 에이전트 정규화 인덱스 | map 모드와 동일하게`agent_norm[i]`를 창 전체에 상수로 채움                                                                                                           |

**`neighbor_obs`가 채널 3(및 `aux`)에 미치는 영향** — 두 모드 모두 채널 3에 들어가는 `neighbor_idx`는 `neighbor_obs` 값에 따라 달라진다(`env.py` `_get_obs()`: `idx = d.knn_idx if neighbor_obs=="knn" else self._all_neighbor_idx(d.status)`).

- `neighbor_obs="all"`(기본값): `_all_neighbor_idx`가 `int32[N, N]`을 반환한다. 행 `i`에는 자기 자신과 `SHUTDOWN` 상태인 에이전트만 `-1`로 제외되고, 그 외 모든 에이전트(고장(`ACTUATOR_FAILED`) 포함)가 이웃으로 들어간다. 거리 제한도, 통신 범위 제한도 없다.
- `neighbor_obs="knn"`: `sim2d/knn.py`의 `knn_neighbors`가 `int32[N, knn_k]`를 반환한다(기본 `knn_k=8`). 자기 자신이 `SHUTDOWN`이면 그 행은 전부 `-1`이다. 후보 이웃 `j`는 (1) `SHUTDOWN`이 아니고, (2) `component_id[j] == component_id[i]`(같은 통신 컴포넌트 — `comm_config`가 꺼져 있으면 모든 생존 에이전트가 컴포넌트 0으로 묶이므로 사실상 제약 없음), (3) 유클리드 거리 `<= knn_radius`(기본값은 `knn_radius=None`일 때 `2 * lidar_radius` = `10.0`셀, `lidar_radius` 기본값 `5`)를 만족해야 하며, 가까운 순으로 최대 `knn_k`개만 남고 빈 슬롯은 `-1`로 채워진다. 즉 `all` 대비 (a) 이웃 수를 `knn_k`로 제한하고, (b) `knn_radius`보다 먼 이웃을 제외하며, (c) `comm_config.enabled=True`이면 통신 컴포넌트가 다른 이웃도 제외한다. 관측 텐서 자체의 shape은 바뀌지 않고, 채널 3에 표시되는 이웃 집합과 `aux`(5.2)의 내용만 달라진다.

### 5.2 보조 관측(aux)

`aux_obs=False`(기본값)이면 보조 벡터 자체가 존재하지 않는다(`env.aux_dim = 0`). `aux_obs=True`일 때만 `sim2d/knn.py`가 다음 벡터를 만든다.

```
aux_dim(k) = k * KNN_FEATURES + AUX_EXTRA = k * 5 + 6
```

(`KNN_FEATURES=5`, `AUX_EXTRA=6`, `k = knn_k`. 기본 `knn_k=8`이면 `aux_dim = 46`.) `aux_obs=True`이면 `neighbor_obs` 설정과 무관하게 KNN 이웃 계산이 함께 수행된다(`need_knn = neighbor_obs=="knn" or aux_obs`).

`build_aux(knn, statuses, frontier_hint)`가 만드는 `float32[N, aux_dim]`의 구성은 다음과 같다.

| 구간             | 길이  | 구성 요소                                                                                                                                                                                                                                                                                                                                                                 |
| ---------------- | ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `[0, k*5)`       | `k*5` | 이웃`k`개(`neighbor_obs`와 무관하게 항상 `knn_k`개)를 이웃 순서대로 펼친 것. 각 이웃마다 5개 값 `[dx/R, dy/R, dist/R, is_relay, valid]`(`R = knn_radius`). `dx, dy`는 `이웃 위치 - 자기 위치`, `dist`는 유클리드 거리, `is_relay`는 그 이웃의 상태가 `ACTUATOR_FAILED`이면 `1.0`(그 외 `0.0`), `valid`는 실제 이웃이 채워진 슬롯이면 `1.0`, 패딩된 빈 슬롯이면 전부 `0.0` |
| `[k*5, k*5+3)`   | 3     | 자기 상태 원-핫(`AgentStatus`: `ACTIVE=0`, `ACTUATOR_FAILED=1`, `SHUTDOWN=2` 순서로 인덱스에 대응, 셋 중 정확히 하나만 `1.0`)                                                                                                                                                                                                                                             |
| `[k*5+3, k*5+6)` | 3     | 프런티어 힌트(`sim2d/fields.py`의 `nearest_frontier_hint`): `[dir_dx, dir_dy, scaled_dist]`. `dir`은 프런티어 거리장에서 최급강하 방향의 단위 스텝(`{-1,0,1}` 값, 이미 프런티어 위이거나 도달 불가능하거나 맵 밖이면 `(0,0)`), `scaled_dist = min(거리/대각선, 1.0)`(대각선 `= hypot(map_width, map_height)`)이며 도달 가능한 프런티어가 없으면 정확히 `1.0`              |

`aux`와 그 원재료인 `knn`(`float32[N, knn_k, 5]`)은 관측 텐서(`obs`)에 포함되지 않고 `step()`/`reset()`이 돌려주는 `info` 딕셔너리에만 실린다(`info["aux"]`, `info["knn"]`, 5.5 참고).

### 5.3 행동 공간

`action_space`는 에이전트마다 `[action_width, action_height]` 크기의 `MultiDiscrete` 쌍이다(`action_width, action_height`는 map 모드에서 `map_width, map_height`, local 모드에서 `local_window, local_window`). `_decode_actions()`는 에이전트당 평평한(flat) 정수 하나, `(x, y)` 쌍 중 어느 쪽이든 받아 같은 방식으로 해석한다. `train.py`는 실제로 정책망이 낸 `H*W` 크기의 범주형(Categorical) 인덱스를 `flat_to_xy(actions, env.action_width)`로 `(x, y)` 쌍으로 바꾼 뒤 `env.step()`에 넘긴다.

이산 행동이 가리키는 것은 "이번 결정에서 향할 목표 셀"이다. map 모드에서는 맵 절대 좌표 셀이고, local 모드에서는 자신의 `local_window x local_window` 창 안의 셀이며 `crop_to_global`로 절대 맵 좌표로 변환된다.

**유효 행동 마스크**(`info["action_mask"]`, `bool[N, action_width*action_height]`)는 상태(위치·상태·지도)가 바뀔 때마다 한 번만 계산되어 재사용된다(`_ensure_derived()`).

- map 모드(`_map_masks_kernel`): 에이전트 `i`의 현재 셀에서 계획용 지도의 FREE 셀 위로 4방향 BFS를 돌려 도달 가능한 셀 집합을 구한다. 그중 정보 이득(information gain)이 `frontier_min_gain`(기본값 `1`) 이상인 셀이 하나라도 있으면 그 셀들만 남기고, 없으면 도달 가능한 셀을 모두 남긴다. 다른 에이전트가 현재 서 있는 셀은 제외한다(자기 자신이 서 있는 셀과 겹치는 에이전트는 걸러지지 않음). 그 결과가 비면 자기 자신의 현재 셀을 강제로 `True`로 만든다.
- local 모드(`local_action_masks`): 같은 규칙을 창 내부로 한정해 적용하고, 이득이 있는 셀이 없을 때는 도달 가능한 셀 중 프런티어 거리장(`flow`) 값이 가장 작은 셀 하나를(자기 자신보다 더 낫다는 조건에서만) 선택하며, 그마저 없으면 창 중앙(자기 자신 셀)을 선택한다.
- `ACTIVE`가 아닌 에이전트(`ACTUATOR_FAILED` 또는 `SHUTDOWN`)는 행 전체가 `False`이고 자기 자신의 현재 셀만 `True`다. 즉 고장·정지 에이전트가 고를 수 있는 유일한 "유효 행동"은 제자리에 머무는 것이다.

**마스킹되지 않은(무효한) 행동을 고르면** — `step()`은 `_decode_actions()`가 반환한 `decoded`(행동이 마스크 격자 범위 안인지)와 `masks[i, mask_flat[i]]`(그 칸이 실제로 유효한지)를 확인한다. `ACTIVE`인 에이전트가 범위 밖 행동을 내거나 범위 안이지만 마스크가 `False`인 칸을 고르면 그 에이전트는 `invalid`로 집계되어 `info["invalid_goals"]`에 더해지고, 그 결정에서 다음 효과를 받는다.

- 모든 에이전트가 매 결정마다 받는 `step_penalty`(기본값 `-0.03`)에 더해 `invalid_goal_penalty`(기본값 `-0.60`)가 보상에 더해진다.
- 그 에이전트에게는 경로가 계획·실행되지 않아(이번 결정 동안 한 칸도 움직이지 않아) 이동 횟수가 `0`으로 남고, `step()` 끝에서 "이번 결정에서 한 번도 움직이지 못한 모든 에이전트"에게 무조건 더해지는 `no_progress_penalty`(기본값 `-0.25`)도 함께 받는다.

결정이 시작될 때 이미 `ACTIVE`가 아니었던 에이전트는 애초에 유효/무효 판정 대상에서 빠지고, 그 결정에 대한 보상 전체가 `step()` 끝에서 `0`으로 재설정된다(`rewards[failed_at_start] = 0.0`).

### 5.4 모델 입출력

`model.py`의 `MARLActorCriticMasked(map_width: int = 50, map_height: int = 30, hidden_dim: int = 96, aux_dim: int = 0)`가 정책·가치망이다. `train.py`의 `build_model()`은 이를 `MARLActorCriticMasked(width, height, cfg.hidden_dim, aux_dim=env.aux_dim)`로 만드는데, `(width, height)`는 map 모드에서 `(env.map_width, env.map_height)`, local 모드에서 `(env.local_window, env.local_window)`이고 `num_actions = width * height`다.

`forward(obs_tensor, valid_mask=None, aux=None) -> (logits, value)`:

| 항목         | 방향                                                               | shape / dtype        | 비고                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------------ | ------------------------------------------------------------------ | -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `obs_tensor` | 입력(필수)                                                         | `[B, 5, H, W]` float | `B`는 이번 호출에서 처리하는 (에이전트, 스텝) 표본 수다. 롤아웃 중에는 `select_actions()`가 매 스텝 한 번씩 `B=N`(에이전트 수)으로 호출한다. PPO 업데이트(`ppo_update()`)는 롤아웃 전체(`T`스텝 x `N`에이전트를 펼친 `batch_size = T*N`)를 한 번에 넣는 것이 아니라, 그중 비활성(실패) 에이전트의 표본을 제외한 뒤 남은 표본을 뒤섞어 `cfg.minibatch_size`(기본값 `512`) 크기로 잘라 그 조각마다 `forward()`를 호출한다 — 즉 실제 `B`는 `T*N`이 아니라 그 미니배치 크기(활성 표본이 모자란 마지막 조각은 더 작을 수 있음)다. `H, W`는 실제 입력 크기(모델은 완전 합성곱 구조라 생성자에 준 `map_width`/`map_height`와 달라도 동작하며, 그 둘은 좌표 채널(CoordConv) 격자를 만드는 데만 쓰이고 입력 크기가 다르면 그 자리에서 다시 만든다) |
| `valid_mask` | 입력(선택)                                                         | `[B, H*W]` bool      | `info["action_mask"]`를 그대로 사용. 한 행이 전부 `False`이면 방어적으로 인덱스 0을 `True`로 바꾼 뒤 마스킹한다                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `aux`        | 입력(모델이`aux_dim>0`일 때만 필수, `aux_dim==0`이면 전달 시 예외) | `[B, aux_dim]` float | 5.2의 벡터. 인코더가 뽑은 특징 맵에 공간 전체로 더해진다                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `logits`     | 출력                                                               | `[B, H*W]` float     | `H*W` 순서는 `y*W+x`(행 우선)로, 환경의 `mask_flat`·`crop_to_global`과 같은 순서다. `valid_mask`로 걸러진 칸은 `torch.finfo(dtype).min`으로 채워진다                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `value`      | 출력                                                               | `[B, 1]` float       | 상태 가치 추정                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |

내부 파이프라인: `obs_tensor`(+ CoordConv로 만든 좌표 채널 2개, 기본 사용)가 `SpatialMapEncoder`(3x3 stem conv → GroupNorm(8) → ReLU, 이어서 팽창(dilation) `1,2,4,1`의 잔차 블록 4개)를 거쳐 `[B, hidden_dim, H, W]` 특징 맵이 되고, `aux_dim>0`이면 `aux_embed`(Linear→ReLU→Linear, `aux_dim→hidden_dim→hidden_dim`)로 임베딩한 값이 이 특징 맵의 모든 공간 위치에 더해진다. 이 특징 맵이 `actor_head`(3x3 conv `hidden_dim→hidden_dim/2` + ReLU, 1x1 conv `hidden_dim/2→1`)를 거쳐 `logits`가 되고, 평균/최대 전역 풀링을 이어붙인 `[B, 2*hidden_dim]`이 `critic_head`(Linear `2*hidden_dim→hidden_dim` + ReLU, Linear `hidden_dim→1`)를 거쳐 `value`가 된다.

실제 사용 경로(`train.py`): `select_actions()`가 `model(obs, mask, aux)`(또는 `aux`가 없으면 `model(obs, mask)`)로 `logits, value`를 얻고, `Categorical(logits=logits)`에서 행동을 샘플링한 뒤 `flat_to_xy()`로 `(x, y)` 쌍으로 바꿔 `env.step()`에 넘긴다(5.3).

### 5.5 환경 step()의 반환값

`step(actions) -> (obs, rewards, terminated, truncated, info)`.

| 반환값       | shape / 타입                                                                                                       |
| ------------ | ------------------------------------------------------------------------------------------------------------------ |
| `obs`        | `float32[N, 5, H, W]` — 5.1과 동일한 관측 텐서(`_get_obs()`가 매 호출 새로 계산)                                   |
| `rewards`    | `float32[N]`                                                                                                       |
| `terminated` | `bool`(파이썬 `bool`) — `coverage >= target_coverage`일 때 `True`                                                  |
| `truncated`  | `bool` — `step_count >= max_episode_steps`이거나 살아있는(`ACTIVE`) 에이전트가 하나도 없을 때(`fleet_lost`) `True` |
| `info`       | `dict` (아래 표)                                                                                                   |

`info`는 `_build_info()`가 만든다. 조건 없이 항상 들어가는 키와, 생성자 옵션에 따라서만 들어가는 키가 섞여 있다(실제로 조건을 만족하지 않으면 그 키 자체가 없다).

| 키                  | shape / 타입                                                                                                                       | 존재 조건                                                                                                                                                                 |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `action_mask`       | `bool[N, action_width*action_height]`                                                                                              | 항상                                                                                                                                                                      |
| `coverage`          | `float` (`explored_free / free_space_total`)                                                                                       | 항상                                                                                                                                                                      |
| `explored_free`     | `int`                                                                                                                              | 항상                                                                                                                                                                      |
| `free_space_total`  | `int`                                                                                                                              | 항상                                                                                                                                                                      |
| `invalid_goals`     | `int`                                                                                                                              | 항상                                                                                                                                                                      |
| `collisions`        | `int` (이번 결정에서 거부된 이동 제안 수; 운동학적 백엔드에서는 벽 충돌 + 에이전트 충돌 합)                                        | 항상                                                                                                                                                                      |
| `new_free`          | `int`                                                                                                                              | 항상                                                                                                                                                                      |
| `new_obstacles`     | `int`                                                                                                                              | 항상                                                                                                                                                                      |
| `step_count`        | `int`                                                                                                                              | 항상                                                                                                                                                                      |
| `collision_counts`  | `dict{"wall": int, "agent": int, "dynamic": int}`                                                                                  | 항상                                                                                                                                                                      |
| `agent_ids`         | `list[str]`                                                                                                                        | 항상                                                                                                                                                                      |
| `agent_status`      | `int8[N]`(`AgentStatus` 값: `ACTIVE=0`, `ACTUATOR_FAILED=1`, `SHUTDOWN=2`)                                                         | 항상                                                                                                                                                                      |
| `agent_active`      | `bool[N]` (`status == ACTIVE`)                                                                                                     | 항상                                                                                                                                                                      |
| `fault_events`      | `list[dict]` (이번 스텝에 새로 발생한 고장 이벤트)                                                                                 | 항상(비어 있을 수 있음)                                                                                                                                                   |
| `fault_counts`      | `dict{"ACTIVE": int, "ACTUATOR_FAILED": int, "SHUTDOWN": int}`                                                                     | 항상                                                                                                                                                                      |
| `fleet_lost`        | `bool`                                                                                                                             | 항상                                                                                                                                                                      |
| `scaling_term_sums` | `dict{term_name: float}`                                                                                                           | 생성자`track_scaling_terms=True`일 때만(그리고 `step()`에서만 — `reset()`이 호출하는 `_build_info()`에는 이 값이 전달되지 않아 `reset()`의 `info`에는 절대 나오지 않는다) |
| `comm`              | `dict` (`sim2d.comm.metrics()`)                                                                                                    | `comm_config`가 주어지고 `comm_config.enabled=True`일 때만                                                                                                                |
| `agent_role`        | 배열 (`sim2d.relay_policy.resolve_agent_roles()`)                                                                                  | 생성자`relay_policy`가 `None`이 아닐 때만                                                                                                                                 |
| `execution`         | `dict`(`backend`, `wall_hits`, `agent_hits`, `shared_cells`, `safety_feasible_fraction`, `safety_modified_fraction`, `mean_speed`) | `execution_mode="kinematic"`일 때만                                                                                                                                       |
| `knn`               | `float32[N, knn_k, 5]`                                                                                                             | `aux_obs=True`일 때만                                                                                                                                                     |
| `aux`               | `float32[N, aux_dim]`                                                                                                              | `aux_obs=True`일 때만                                                                                                                                                     |

`reset()`도 내부적으로 같은 `_build_info()`를 호출하므로 위 표의 "항상"/조건부 키 구성은 `reset()`이 돌려주는 `info`에도 그대로 적용된다. 다만 `reset()`은 `_build_info()`를 호출할 때 `collision_counts`와 `execution` 인자를 넘기지 않으므로, 그 스텝의 `collision_counts`는 항상 `{"wall": 0, "agent": 0, "dynamic": 0}`이고, `execution`(운동학적 백엔드일 때)은 그 결정에서 실제로 측정한 통계가 아니라 `_build_info()`에 박혀 있는 고정 기본값 딕셔너리 `{"backend": "kinematic", "wall_hits": 0, "agent_hits": 0, "shared_cells": 0, "safety_feasible_fraction": 1.0, "safety_modified_fraction": 0.0, "mean_speed": 0.0}`다(안전 필터가 항상 실행 가능했다는 뜻으로 `safety_feasible_fraction`만 `1.0`이고 나머지 수치는 `0`).

## 6. 보상함수 구성 (Reward Function Composition)

이 절은 `env.py`의 `RewardConfig` 데이터클래스와 `MultiAgentExplorationEnv.step()`이 매 스텝 보상을 어떻게 계산하는지 다룬다. 환경을 만들 때 `reward_config`를 따로 넘기지 않으면 `self.reward_config = reward_config or RewardConfig()`에 의해 아래 표의 기본값 그대로가 쓰인다(이는 `RewardConfig.legacy()`가 돌려주는 값과 완전히 같다). 보상은 에이전트별 `float32[N]` 배열이며, 스텝마다 `rewards = np.full(n, cfg.step_penalty)`로 시작해 여러 항이 조건에 따라 더해지고, 마지막에 실패 처리 규칙(6.5절)으로 일부가 0으로 지워진다.

### 6.1 보상 항 전체 목록

`RewardConfig`(env.py)에 실제로 존재하는 필드 27개 전부를 선언 순서 그대로 정리한다. "부호" 열은 기본값이 그대로 쓰일 때의 부호이며, 기본값이 0.0/1.0/"none"이라 꺼져 있는 옵트인 항목은 "작동 시" 부호를 괄호로 덧붙였다.

| 필드명                      | 기본값               | 부호                | 의미                                                                                                                                                                                                                                                                                                                                 |
| --------------------------- | -------------------- | ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `step_penalty`              | `-0.03`              | −                   | 매 스텝 시작 시 모든 에이전트에게 무조건 부과되는 기본 비용(보상 배열의 초기값). 빠른 종료를 유도하는 시간 페널티.                                                                                                                                                                                                                   |
| `invalid_goal_penalty`      | `-0.60`              | −                   | 활성 에이전트가 고른 목표 셀이 행동 마스크상 무효일 때 부과.                                                                                                                                                                                                                                                                         |
| `no_progress_penalty`       | `-0.25`              | −                   | (a) 유효한 목표였지만 계획된 경로 길이가 1 이하(갈 곳이 없거나 이미 그 자리)인 에이전트, (b) 이번 결정 동안 실제로 한 칸도 움직이지 못한(`moved_counts == 0`) 에이전트 각각에 적용된다. 두 조건은 같은 스텝에 동시에 성립할 수 있어(경로가 아예 없으면 당연히 움직이지도 못한다) 이 경우 같은 에이전트에 두 번(합계 -0.50) 적용된다. |
| `collision_penalty`         | `-0.35`              | −                   | `collision_wall_penalty`/`collision_agent_penalty`가 기본값 `0.0`일 때 벽·동적 장애물·에이전트 충돌 모두에 쓰이는 공용 폴백 페널티(`cfg.collision_wall_penalty or cfg.collision_penalty` 패턴, 파이썬 `or`라 0.0이면 이 값으로 대체).                                                                                                |
| `proximity_penalty_near`    | `-0.12`              | −                   | 두 활성 에이전트 사이 거리가 2.0셀 이상 4.0셀 미만일 때 각자에게 부과(`_kernels.pairwise_proximity_penalty`, 2.0/4.0은 이 함수 호출부의 고정 상수).                                                                                                                                                                                  |
| `proximity_penalty_close`   | `-0.35`              | −                   | 같은 함수에서 거리가 2.0셀 미만일 때 부과.                                                                                                                                                                                                                                                                                           |
| `revisit_penalty`           | `-0.015`             | −                   | 에이전트가 이미 한 번 이상 방문한 셀(`visit_counts > 0`)에 다시 설 때 부과하며, 방문 횟수(최대 6회로 클리핑)에 비례해 곱해진다.                                                                                                                                                                                                      |
| `travel_cost`               | `-0.01`              | −                   | 마이크로스텝마다 실제로 셀을 이동한(moved) 에이전트에 부과되는 이동 비용.                                                                                                                                                                                                                                                            |
| `free_cell_reward`          | `0.12`               | +                   | 라이다로 새로 밝힌 자유(FREE) 셀 1개당 지급되는 보상. 같은 마이크로스텝에 그 셀을 동시에 발견한 에이전트 수`c`로 나눠(`weight / c`) 분배되므로, 셀 하나당 지급 총액은 발견 인원과 무관하게 `free_cell_reward`로 고정된다(`_apply_discovery`).                                                                                        |
| `obstacle_cell_reward`      | `0.03`               | +                   | 같은 규칙으로 새로 밝힌 장애물(OCCUPIED) 셀에 대해 지급.                                                                                                                                                                                                                                                                             |
| `frontier_utility_coef`     | `0.004`              | +                   | 유효한 경로가 있는(`moving_path`) 에이전트에게, 목표 셀의 정보이득(`d.ig`, 40.0으로 상한 클리핑)에 비례해 지급. 팀 보상 스케일링(6.3절)과 RELAY 배율(6.4절)의 적용 대상.                                                                                                                                                             |
| `path_length_coef`          | `-0.004`             | −                   | 위와 같은 조건에서 경로 길이(`path_len - 1`)에 비례해 부과되는 벌점 — 경로가 길수록 손해.                                                                                                                                                                                                                                            |
| `team_delta_free_coef`      | `0.01`               | +                   | 이번 스텝에 팀 전체가 새로 밝힌 자유 셀 수(`delta_free`)에 비례해 **모든** 에이전트에게 동일하게 지급하되 `/n`(에이전트 수)으로 나눠, 팀 전체 지급 총합을 에이전트 수와 무관하게 고정한다.                                                                                                                                           |
| `success_bonus`             | `35.0`               | +                   | 커버리지 목표(`target_coverage`) 달성으로 에피소드가 `terminated`될 때, 그 스텝의 **모든** 에이전트에게 그대로 더해지는 일회성 보너스. `team_scaling_terms`의 기본 포함 항목(6.3절).                                                                                                                                                 |
| `collision_wall_penalty`    | `0.0`                | 0(작동 시 −)        | 0이 아니면 벽(reason 1)과 고장으로 멈춰 선 로봇 잔해(dyn_occupied 오버레이, reason 5) 충돌 모두에 대해`collision_penalty`를 대체한다(`v2` 프리셋은 `-1.0`).                                                                                                                                                                          |
| `collision_agent_penalty`   | `0.0`                | 0(작동 시 −)        | 0이 아니면 에이전트-에이전트 충돌 전용 페널티로`collision_penalty`를 대체하며 충돌 양측 모두에 부과된다(`v2` 프리셋은 `-0.35`).                                                                                                                                                                                                      |
| `social_margin_bonus`       | `0.0`                | 0(작동 시 +)        | 0이 아니면, 다른 활성 에이전트가 감지 거리 안에 있으면서도 그중 누구도 혼잡 거리보다 가깝지 않을 때(적당히 떨어져 있지만 고립되지는 않음) 지급된다.                                                                                                                                                                                  |
| `social_margin_dist`        | `3.0`                | 해당없음(거리)      | `social_margin_bonus` 판정에서 "너무 가깝다(혼잡)"로 보는 거리 임계값(이 미만이면 보너스 취소).                                                                                                                                                                                                                                      |
| `social_sense_dist`         | `6.0`                | 해당없음(거리)      | `social_margin_bonus` 판정에서 "감지된다"로 인정하는 최대 거리.                                                                                                                                                                                                                                                                      |
| `progress_coef`             | `0.0`                | 0(작동 시 +)        | 0이 아니면, 이번 결정에서 계획된 경로를 따라 실제로 전진한 셀 수(`path_progress`)에 비례해 지급.                                                                                                                                                                                                                                     |
| `individual_discovery_coef` | `0.0`                | 0(작동 시 +)        | 0이 아니면, 새로 발견한 셀 수(동시 발견자끼리`1/c`씩 분배된 `discovery_share`)에 비례해 지급 — 이름과 달리 셀 하나당 총 지급량은 발견 인원과 무관하게 1로 고정되어 팀 총합이 불변이다.                                                                                                                                               |
| `shutdown_penalty`          | `0.0`                | 0(작동 시 −)        | 0이 아니면, 이번 스텝 중 SHUTDOWN 상태로 전환된 에이전트에게 그 즉시 부과된다(`_register_events`). 6.5절의 "시작 시 이미 고장" 제로화 규칙을 적용받지 않는다.                                                                                                                                                                        |
| `wall_hit_abort`            | `False`              | 해당없음(불리언)    | 그리드 백엔드 한정으로, 참이면 벽에 부딪힌 에이전트가 이번 결정의 남은 경로를 포기(중단)한다(`v2` 프리셋은 `True`). 킨매틱 백엔드에서는 실행기가 항상 벽에 부딪힌 로봇을 그 자리에 세우므로 이 값이 아무 영향도 주지 않는다.                                                                                                         |
| `relay_bonus_coef`          | `0.0`                | 0(작동 시 +)        | 0이 아니면, 이번 결정에서 RELAY 역할인 에이전트 각각에게 1회 더해지는 보너스(6.4절).                                                                                                                                                                                                                                                 |
| `relay_exploration_scale`   | `1.0`                | 해당없음(배율)      | RELAY 역할 에이전트의`frontier_utility_coef`/`individual_discovery_coef` 보상에 곱해지는 배율. `[0, 1]` 범위로 검증되며(`__post_init__`), 기본값 1.0은 아무 효과가 없다.                                                                                                                                                             |
| `team_scaling_mode`         | `"none"`             | 해당없음(모드 선택) | 팀 보상 스케일링 방식:`"none"`(배율 항상 1.0) / `"inv_n"`(1/N) / `"inv_sqrt_n"`(1/√N). 세 값 외에는 생성 시점에 `ValueError`(6.3절).                                                                                                                                                                                                 |
| `team_scaling_terms`        | `("success_bonus",)` | 해당없음(집합 선택) | `team_scaling_mode`가 `"none"`이 아닐 때 스케일 배율을 적용받는 항목들의 부분집합. `TEAM_SCALING_ELIGIBLE_TERMS`(아래 6.3절)에 없는 이름을 넣으면 생성 시점에 `ValueError`.                                                                                                                                                          |

### 6.2 보상 프리셋

`sim2d/presets.py`의 `reward_preset(name)`은 `"legacy"`, `"v2"`, `"v2.1"` 세 이름을 받는다. `v2.1`은 `v2`에서 `social_margin_dist`만 3에서 4로 바꿔, 근접 벌점(4칸 안)과 안전 거리 보너스가 같은 거리(3~4칸)에 함께 붙던 것을 없앤 프리셋이다(아래 표의 `v2` 열과 그 한 값만 다르다).

| 이름       | 구현                           | 내용                                                                  |
| ---------- | ------------------------------ | --------------------------------------------------------------------- |
| `"legacy"` | `RewardConfig.legacy()`        | `RewardConfig()`와 완전히 동일 — 6.1절 표의 기본값 그대로.            |
| `"v2"`     | `RewardConfig.v2(**overrides)` | 아래 9개 필드만 명시적으로 바꾸고, 나머지는 기본값을 그대로 상속한다. |
| `"v2.1"`   | `RewardConfig.v2_1(**overrides)` | `v2`와 같고 `social_margin_dist`만 4.0이다(근접 벌점과 보너스의 겹침 제거). |

`v2` 프리셋이 바꾸는 필드:

| 필드                        | legacy(기본) | v2      | 비고                                                                    |
| --------------------------- | ------------ | ------- | ----------------------------------------------------------------------- |
| `collision_wall_penalty`    | `0.0`        | `-1.0`  | 벽/잔해 충돌 페널티를`collision_penalty`(-0.35)보다 크게 강화.          |
| `collision_agent_penalty`   | `0.0`        | `-0.35` | 에이전트-에이전트 충돌 페널티를`collision_penalty`와 분리.              |
| `social_margin_bonus`       | `0.0`        | `0.02`  | 적정 간격 유지 보너스를 켠다.                                           |
| `social_margin_dist`        | `3.0`        | `3.0`   | 값 자체는 기본값과 같아, 명시적으로 지정하긴 해도 실질적인 변화는 없다. |
| `social_sense_dist`         | `6.0`        | `6.0`   | 위와 같음 — 기본값과 동일한 값을 다시 지정한 것뿐.                      |
| `progress_coef`             | `0.0`        | `0.02`  | 경로 진행 보상을 켠다.                                                  |
| `individual_discovery_coef` | `0.0`        | `0.01`  | 개별 발견 보상을 켠다.                                                  |
| `shutdown_penalty`          | `0.0`        | `0.0`   | 값이 그대로라`v2`도 이 항은 꺼져 있다.                                  |
| `wall_hit_abort`            | `False`      | `True`  | 벽에 부딪힌 그리드 백엔드 에이전트가 남은 경로를 포기하도록 바뀐다.     |

나머지 필드(`step_penalty`, `invalid_goal_penalty`, `no_progress_penalty`, `collision_penalty`, `proximity_penalty_near`/`close`, `revisit_penalty`, `travel_cost`, `free_cell_reward`, `obstacle_cell_reward`, `frontier_utility_coef`, `path_length_coef`, `team_delta_free_coef`, `success_bonus`, `relay_bonus_coef`, `relay_exploration_scale`, `team_scaling_mode`, `team_scaling_terms`)는 `v2`에서도 손대지 않아 `legacy`와 값이 같다.

값 외에 알아둘 동작 차이가 하나 있다. 그리드 백엔드에서 에이전트-에이전트 충돌을 정산하는 방식은 `collision_agent_penalty`를 실제로 쓰는지에 따라 달라진다. `collision_agent_penalty`가 0이 아니면(`v2`처럼) 충돌한 **쌍** 단위로 한 번씩만 양쪽에 부과하지만(`_charge_pairs`), 0이라 `collision_penalty`로 대체될 때는(`legacy`) 거절된 이동 시도 하나하나에 개별적으로 부과한다. 즉 `v2`로 전환하는 것은 단순히 벌점 크기만 바꾸는 게 아니라 집계 단위 자체도 바꾸는 셈이다. 킨매틱 백엔드는 이런 구분 없이 항상 쌍 단위로 부과한다.

`apply_overrides()`(`sim2d/presets.py`)로 두 프리셋 중 하나에 임의의 필드를 JSON으로 더 얹어 덮어쓸 수 있다(`--reward-json` 계열 실행 옵션의 기반).

### 6.3 팀 보상 스케일링

**배경.** 에이전트 수 N이 늘어나면 같은 커버리지 목표를 달성하기가 구조적으로 쉬워진다(맵을 나눠 병렬로 훑을 수 있으므로). 그런데 `frontier_utility_coef`, `progress_coef`, `social_margin_bonus`, `success_bonus` 네 항은 에이전트별로 나눗셈 없이 그대로 더해진다. 그래서 팀 전체가 받는 보상 총합이 N에 비례해 불어난다 — 난이도는 쉬워지는데 보상은 자동으로 커지는 셈이다. 반면 `free_cell_reward`/`obstacle_cell_reward`/`individual_discovery_coef`는 셀 하나를 동시에 발견한 인원 수로 나누는 `weight/c` 규칙 때문에, 그리고 `team_delta_free_coef`는 코드에 이미 있는 `/n` 때문에, 팀 총합이 원래부터 N과 무관하다(`docs/large_scale/SPEC_REWARD_AGENT_COUNT_SCALING.md`).

**옵트인 필드.**

```
team_scaling_mode: str = "none"                              # "none" | "inv_n" | "inv_sqrt_n"
team_scaling_terms: Tuple[str, ...] = ("success_bonus",)      # TEAM_SCALING_ELIGIBLE_TERMS의 부분집합
```

`env.py`의 모듈 레벨 상수 `TEAM_SCALING_ELIGIBLE_TERMS = frozenset({"success_bonus", "frontier_utility_coef", "progress_coef", "social_margin_bonus"})`가 스케일링 대상이 될 수 있는 항목 전부다. `step_penalty`, `invalid_goal_penalty`, `no_progress_penalty`, `revisit_penalty`, `travel_cost`, `path_length_coef`, `collision_penalty` 계열, `proximity_penalty_near`/`close` 같은 벌점류는 이 집합에 없다. 음수 항을 N으로 나눠 약화시키면 "에이전트가 많아질수록 실수 하나의 비용이 싸진다"는 반대 방향 효과가 나기 때문에 의도적으로 제외된 것이다. `team_scaling_terms`에 집합 밖의 이름을 넣으면 `RewardConfig.__post_init__`이 즉시 `ValueError`를 던진다.

**배율 계산과 적용 지점.** `step()` 초입에서 `cfg = self.reward_config` 직후 한 번 계산한다.

| `team_scaling_mode` | 배율             |
| ------------------- | ---------------- |
| `"none"`(기본)      | `1.0`(항상 고정) |
| `"inv_n"`           | `1.0 / n`        |
| `"inv_sqrt_n"`      | `1.0 / sqrt(n)`  |

지역 함수 `_team_scaled(coef, term)`이 `term`이 `cfg.team_scaling_terms`에 들어 있을 때만 `coef * 배율`을 돌려주고, 아니면 `coef`를 그대로 돌려준다. 이 함수는 코드에서 정확히 네 곳 — `frontier_utility_coef`(정보이득 보상), `progress_coef`(경로 진행 보상), `social_margin_bonus`(`_kernels.social_margin_bonus` 호출), `success_bonus`(종료 보너스) — 에서만 계수 대신 쓰인다.

기본값 `team_scaling_mode="none"`일 때는 배율이 언제나 1.0이라 `team_scaling_terms`에 무엇이 들어 있어도 완전히 무동작이다. 즉 기본 인자 경로는 이 기능이 생기기 전과 바이트 단위로 같다(`tests/test_env_legacy_equivalence.py`로 확인됨). 기본 `team_scaling_terms`가 `("success_bonus",)` 하나뿐인 이유는, `success_bonus`가 "팀 전체가 그대로 N배를 받는" 문제가 가장 뚜렷한 확정 후보이기 때문이다. `frontier_utility_coef`/`progress_coef`/`social_margin_bonus`(토론 후보)는 N이 늘수록 의사결정 횟수 자체도 늘어난다는 반론이 있어 기본적으로는 꺼져 있고, 사용자가 튜플에 명시적으로 추가해야 켜진다.

**검증 상태(2026-09-29 기준, `SPEC_REWARD_AGENT_COUNT_SCALING.md`).** 실제 학습으로 `inv_n` 대 `inv_sqrt_n` × 항목 조합을 비교하는 Phase 1 스크리닝(18런)은 끝났다. 다만 문서는 "효과는 있어 보이나 승격을 확정할 만큼 강하지 않아 보류 상태"라고 명시한다. 체크포인트 1개·3시드로 진행한 교차-N 진단(N=4 대 16)에서는 스텝당 정규화 시 `frontier_utility_coef`/`progress_coef`의 팀 합이 1~8% 차이로 근사 불변, `success_bonus`는 에피소드 총합 기준 정확히 불변이라는 시사적 결과가 나왔지만, 표본이 작아 결론으로 보지는 않는다. `shutdown_penalty`는 지급 자체는 나눗셈이 없지만, 같은 문서가 `sim2d/faults.py`를 별도로 감사해 "에이전트 1명이 고장 날 확률은 N과 무관하게 고정이지만, N명이 동시에 같은 확률로 시행하므로 팀 전체의 기대 고장 건수는 N에 거의 비례해서 늘어난다"고 확인했다 — 다만 벌점류로 분류되어 스케일링 대상에는 포함되지 않는다.

### 6.4 협업(RELAY) 보너스

RELAY 역할은 통신 중계를 위해 탐사를 희생한 로봇을 가리킨다(`sim2d/relay_policy.py`의 `resolve_agent_roles`). 어떤 로봇이 이번 결정에서 RELAY인지는 다음 둘 중 하나로 정해진다.

- `ACTUATOR_FAILED` 상태(움직일 수 없게 고장 난 로봇)면 무조건 RELAY로 강제된다.
- 아니면 `relay_policy`(연결성 유지를 위한 별도 정책, 예: greedy CDS)가 아직 `ACTIVE`인 로봇 중 일부를 RELAY로 지정할 수 있다.

`env.py`의 `RewardConfig`는 이 역할에 비용/보상을 붙이는 필드 두 개를 제공한다.

- `relay_bonus_coef`(기본 `0.0`): 0이 아니면 이번 결정에서 RELAY 역할인 모든 에이전트에게 한 번(`rewards[relay_mask] += cfg.relay_bonus_coef`) 더해진다.
- `relay_exploration_scale`(기본 `1.0`, `[0, 1]` 범위 검증): RELAY 역할 에이전트의 `frontier_utility_coef` 보상과 `individual_discovery_coef` 보상에 곱해지는 배율이다. 1.0보다 작으면 "탐사를 포기한 대가"로 정보이득/발견 보상이 줄어든다.

기본값(`relay_bonus_coef=0.0`, `relay_exploration_scale=1.0`)일 때는 `step()`이 RELAY 마스크 계산 자체를 건너뛴다(`cfg.relay_bonus_coef != 0.0 or cfg.relay_exploration_scale != 1.0`일 때만 `relay_mask`를 만든다). 즉 두 필드가 기본값이면 이 기능이 도입되기 전과 동작이 완전히 같다. `env.py`의 주석대로, 보너스만 주고 대가(탐사 손실)는 주지 않으면 "빈 라벨"에 보상을 주는 셈이 되므로, `relay_bonus_coef`와 `relay_exploration_scale`은 함께 조정하도록 설계되어 있다.

한 가지 실질적 제약이 있다. `ACTUATOR_FAILED`로 강제 RELAY가 된 로봇은 이번 스텝 시작 시점에 이미 `ACTIVE`가 아니므로 6.5절의 "시작 시 이미 고장" 규칙에 걸려 이번 스텝 보상 전부(RELAY 보너스 포함)가 0으로 지워진다. 따라서 실제로 `relay_bonus_coef`/`relay_exploration_scale`을 받는 쪽은 사실상 정책이 지정한, 여전히 `ACTIVE`인 RELAY뿐이다.

### 6.5 실패 처리 규칙

`step()`은 이번 스텝에 예정된 고장 이벤트(대기 중인 이벤트 + 이번 스텝에 새로 발생한 스케줄/랜덤 고장)를 먼저 등록한 다음, 그 결과로 만들어진 상태 배열을 기준으로 판정한다.

```python
active = self._status_array() == _ACTIVE
failed_at_start = ~active
```

즉 `failed_at_start`는 "이번 결정이 실행되기 전, 스텝 시작 시점에 이미 `ACTIVE`가 아니었던(=`ACTUATOR_FAILED` 또는 `SHUTDOWN`) 에이전트"를 가리킨다. 스텝의 모든 보상 계산이 끝난 뒤, 마지막에 이렇게 지워진다.

```python
rewards[failed_at_start] = 0.0
```

이 한 줄이 의미하는 바는 단순한 "고장 페널티"가 아니다. 스텝 시작 시 이미 고장 상태였던 에이전트는 `step_penalty` 기본값을 포함해 이번 스텝에 쌓인 보상 항목 전부를 잃는다는 뜻이다. 예를 들어 `ACTUATOR_FAILED` 로봇은 그리드 백엔드에서 이번 결정의 첫 마이크로스텝에 한해 라이다를 한 번 쓸어(`_sense`) `free_cell_reward`/`individual_discovery_coef` 등을 일시적으로 받을 수 있지만, 그 값 역시 스텝 끝에서 함께 0으로 지워진다. `track_scaling_terms=True`로 켠 `info["scaling_term_sums"]` 집계도 같은 규칙으로 지워져 `rewards`와 어긋나지 않는다.

이 규칙에서 유일하게 예외인 항이 `shutdown_penalty`다. 코드 순서를 보면 예외의 이유가 드러난다.

```python
rewards[failed_at_start] = 0.0     # 스텝 시작 시 이미 고장이었던 에이전트는 여기서 전부 0이 된다
...
rewards += self._shutdown_pen      # shutdown_penalty는 이 제로화 다음에 더해진다
```

`self._shutdown_pen`은 매 스텝 시작 시 0으로 초기화되고, 이번 스텝 도중(예: 충돌 붕괴로 인한 `_collision_breakdown` 등을 거쳐) 새로 `SHUTDOWN`으로 전환되는 사건에 대해서만 채워진다(`_register_events`). 그런 사건이 발생하려면 해당 에이전트가 스텝 시작 시점에는 `ACTIVE`였어야 하므로(`failed_at_start=False`), 애초에 제로화 대상이 아니다. 즉 "시작 시 이미 죽어 있던 에이전트는 이번 스텝 보상이 전부 0" 규칙과 "이번 스텝에 막 죽은 에이전트는 `shutdown_penalty`를 정확히 받는다" 규칙이 서로 충돌하지 않도록, 더하는 순서가 의도적으로 뒤에 배치되어 있다.

## 7. 참고 문서

이 가이드는 개요이고, 각 주제의 전체 설계·검증 기록·미해결 쟁점은 다음 문서에 있다.

| 문서                                                                                                                 | 다루는 내용                                                                           |
| -------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| [large_scale/SPEC_LARGE_SCALE_ENV.md](large_scale/SPEC_LARGE_SCALE_ENV.md)                                           | 환경 생성자 인자 전체, 관측 모드, 대규모 확장 설계                                    |
| [large_scale/SPEC_HIERARCHICAL_STACK.md](large_scale/SPEC_HIERARCHICAL_STACK.md)                                     | 전역/지역 계획기, 제어기, 안전 필터의 인터페이스와 수용 기준                          |
| [large_scale/SPEC_REWARD_AGENT_COUNT_SCALING.md](large_scale/SPEC_REWARD_AGENT_COUNT_SCALING.md)                     | 팀 보상 스케일링 설계 배경과 코드 감사                                                |
| [large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md](large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md) | 보상 스케일링·RELAY 보너스 학습 검증 캠페인 설계와 실행 결과(현재 진행 중)            |
| [large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md](large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md)                 | 다축(에이전트 수·장애·맵 크기) 에피소드 비교 도구 설계                                |
| [large_scale/SPEC_AGENT_WEAR_AND_HAZARD_MODEL.md](large_scale/SPEC_AGENT_WEAR_AND_HAZARD_MODEL.md)                   | 시간·충돌 기반 장애 확률 모델(옵트인)                                                 |
| [large_scale/SPEC_LOCOBOT_REALISTIC_DYNAMICS.md](large_scale/SPEC_LOCOBOT_REALISTIC_DYNAMICS.md)                     | 실측 LoCoBot/Create3 물리 상수의 세 서브시스템 반영 기록                              |
| [large_scale/SPEC_QUANTUM_MESH_INTEGRATION.md](large_scale/SPEC_QUANTUM_MESH_INTEGRATION.md)                         | 통신 릴레이 배정에 양자 알고리즘을 적용하는 탐색적 설계(별도 상의 필요, 현재 범위 밖) |
| [large_scale/REPORT_RESEARCH_POSITIONING.md](large_scale/REPORT_RESEARCH_POSITIONING.md), `REPORT_RELATED_WORK_*.md` | 문헌 조사(원문 확인 근거 포함)                                                        |
| [docs/equipment/LoCoBot/](equipment/LoCoBot/)                                                                        | 실제 로봇 하드웨어 스펙 원문 근거                                                     |
| [notebooks/README.md](../notebooks/README.md)                                                                        | 학습·분석 노트북 사용법                                                               |
