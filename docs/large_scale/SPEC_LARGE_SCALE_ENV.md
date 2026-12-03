# 대규모 다중에이전트 환경 확장 명세 (v0.2)

`env.py`의 `MultiAgentExplorationEnv`를 1~128대, 246x146(5x5 타일) 맵, 장애 주입, 개선된 보상까지 확장한다. 계층형 경로계획·제어
스택은 [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md)에 있다. **이번 마일스톤은 설계와 스모크까지이며 학습은 실행하지 않는다.**

## 0. 호환 규칙 (가장 먼저 지킨다)

1. **기본 인자로 만든 환경은 기존과 동일하게 동작한다.** 관측·마스크는 바이트 단위로, 보상은 `atol=1e-5`로 같다. 근거는
   `tests/data/legacy_env_golden.npz`(기존 `env.py`로 기록, 6개 설정 × 시드 3개, 결정적 확인 완료)이고, 검사는
   `tests/test_env_legacy_equivalence.py`가 한다.
2. 새 기능은 전부 **옵트인**이다. 확장 설정은 프리셋(`RewardConfig.v2()` 등)과 CLI 옵션으로 켠다.
3. `env.py`의 공개 API(`reset`, `step`, `get_action_masks`, `info["action_mask"]`, `agent_positions`, `map_width/height`)는 유지한다.
4. 신규·수정 마크다운 파일명은 대문자로 쓴다.

## 1. 코드 구조와 담당

| 경로 | 내용 |
|---|---|
| `sim2d/ids.py` | 에이전트 ID `agent_001`…`agent_128` |
| `sim2d/maps.py` | 기본 타일, 5x5 타일링, 이음매 통로, 연결성 |
| `sim2d/fields.py` | 배치 병렬 A*, 비용장 캐시, 프런티어 흐름장, 제한 BFS, 증분 정보이득 |
| `sim2d/knn.py` | KNN 이웃 인코딩 |
| `sim2d/faults.py` | 장애 상태·주입 |
| `sim2d/comm.py` | 통신 그래프와 릴레이 지표 |
| `sim2d/relay_policy.py` | 릴레이 역할 배정 정책(`AgentRole`, `RelayAssignmentPolicy`, `NoOpRelayPolicy`, `GreedyCDSPolicy`) — [양자 메쉬 연동 설계](large_scale/SPEC_QUANTUM_MESH_INTEGRATION.md) |
| `sim2d/kernels.py` | Numba 커널(정보이득, 이동 충돌 해소, 배치 라이다, 패널티, 로컬 관측) |
| `sim2d/presets.py` | 보상·장애·통신 프리셋 |
| `sim2d/execution.py` | 키네마틱 실행 백엔드([스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) §7) |
| `env.py`, `model.py`, `train.py` | 통합 |
| `planners/`, `controllers/`, `safety/` | 계층형 스택 |

## 2. 환경 생성자

```python
MultiAgentExplorationEnv(
    num_agents=4,                 # 1..128, 그 밖이면 ValueError
    map_width=None, map_height=None,   # None이면 50*tiles_x, 30*tiles_y. 값을 주면 타일 크기와 맞아야 함(아니면 ValueError)
    map_tiles=(1, 1),             # (tiles_x, tiles_y). (5, 5)이면 246x146
    map_config=None,              # sim2d.maps.MapConfig
    lidar_radius=5, lidar_rays=48, max_travel_per_decision=5, max_episode_steps=120,
    target_coverage=0.95, frontier_min_gain=1, spawn_mode="random",
    reward_config=None,           # None이면 RewardConfig.legacy()
    obs_mode="map",               # "map" | "local"
    local_window=33,              # local 모드 크롭 한 변(홀수)
    neighbor_obs="all",           # 맵 관측 채널 3에 그릴 이웃: "all"(기존) | "knn"
    knn_k=8, knn_radius=None,     # None이면 2 * lidar_radius
    aux_obs=False,                # True이면 info["knn"], info["aux"] 제공
    fault_config=None, comm_config=None,
    relay_policy=None,            # sim2d.relay_policy.RelayAssignmentPolicy. None이면 추가 배정 없음(NoOpRelayPolicy와 동일, 바이트 단위로 기존 동작)
    execution_mode="grid",        # "grid" | "kinematic"
    execution_config=None,
    track_scaling_terms=False,    # True이면 info["scaling_term_sums"] 제공(아래 참고). 기본 False는 기존 동작과 바이트 단위로 같음
)
```

- `env.map_width/map_height`는 항상 전체 크기다. `env.action_width`는 행동 인덱스의 폭(map 모드는 `map_width`, local 모드는 `local_window`).
- 에이전트 ID: `env.agent_ids == ["agent_001", ...]`(3자리, 1부터). `info["agent_ids"]`, `info["agent_status"]`(int8 `[N]`),
  `info["agent_active"]`(bool `[N]`, 상태가 ACTIVE인 에이전트)를 항상 제공한다.
- `track_scaling_terms=True`일 때만 `info["scaling_term_sums"]`(`Dict[str, float]`, `env.TEAM_SCALING_ELIGIBLE_TERMS`의
  네 항목: `success_bonus`/`frontier_utility_coef`/`progress_coef`/`social_margin_bonus`)를 제공한다 — 해당 스텝에
  이미 팀 스케일링이 적용되고 `failed_at_start` 제로화까지 반영된, 팀 전체 합계. `RewardConfig.team_scaling_mode`와
  무관하게 항상 계산되므로(`"none"`이면 원래 계수 그대로) 스케일링 유무와 무관한 비교 기준으로도 쓸 수 있다.
  진단 전용이며 `scripts/compare_episodes.py`가 사용한다(docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md §7).
- `relay_policy`가 `None`이 아닐 때만 `info["agent_role"]`(int8 `[N]`, `sim2d.relay_policy.AgentRole`)을 제공한다 — `ACTUATOR_FAILED`이거나
  정책이 추가로 고른 로봇이 `RELAY`, 그 외 `NORMAL`. 마스크·보상·관측에는 아직 반영하지 않는다(관측 전용 1단계, [양자 메쉬 연동
  설계](large_scale/SPEC_QUANTUM_MESH_INTEGRATION.md) 참고).

## 3. 맵: 5x5 타일링과 연결성 (`sim2d/maps.py`)

기본 타일은 현재 50x30 맵이다. **이웃한 타일은 테두리 벽 한 겹을 공유한다.** 그래서 지도의 모든 벽(바깥 테두리, 이음매, 타일 안 방 벽)이 한 칸 두께로 같고 벽이 겹쳐 두꺼워지지 않는다. 타일 시작점이 가로 49칸, 세로 29칸 간격이라 `tiles=(tx, ty)`의 크기는 세로 `ty*29+1`, 가로 `tx*49+1`이다(5x5는 146x246, `maps.tiled_shape`).

- `build_base_tile() -> int8[30, 50]`: 기존 `_build_obstacles`와 **완전히 같은** 격자(`OCCUPIED=-1`, 자유=0).
- `MapConfig(doors_vertical_seam=2, doors_horizontal_seam=3, door_width=2, min_door_spacing=8, tile_transform="none"|"flip", ensure_single_component=True, door_layout="even"|"random")`.
- `build_map(tiles=(5, 5), config=MapConfig(), seed=0) -> MapBuildResult(gt_map, report)`.
  1. 타일을 복제 결합한다. `tile_transform="flip"`이면 타일마다 시드로 좌우/상하 뒤집기를 무작위 적용한다(기본 `none`은 순수 복제).
  2. **정합(Stitching):** 이웃한 두 타일이 공유한 이음매 벽 한 줄에 통로를 뚫는다. **세로 벽**(좌우 타일 사이)에는 `doors_vertical_seam`개(기본 2),
     **가로 벽**(위아래 타일 사이)에는 `doors_horizontal_seam`개(기본 3)다. 통로는 폭 `door_width`칸짜리 벽 틈이고 양쪽 끝이 자유 셀이어야 하며
     `door_layout="even"`(기본)이면 통로가 이음매 길이를 같은 길이의 벽 구간으로 나누는 자리(세로 벽 30칸은 오프셋 9, 19 / 가로 벽 50칸은 11, 24, 37)에
     놓이고 모든 세로 벽, 모든 가로 벽이 같은 배치라 무작위가 없다. `"random"`이면 서로 `min_door_spacing` 이상 떨어지게 시드로 뽑는다(균등 자리가
     막힌 사용자 정의 타일에서는 `"even"`도 이쪽으로 대체된다). 벽이 만나는 모서리 줄에는 통로를 내지 않는다. 후보가 모자라면 간격을 줄여서라도 최소 2개를
     보장하고, 그래도 안 되면 `ValueError`(조용히 실패 금지).
  3. **외곽벽:** 전체 맵의 가장자리 한 겹은 항상 `OCCUPIED`이며 통로 뚫기와 연결 보정이 절대 건드리지 않는다.
  4. **연결성(Percolation):** 자유 셀 전체가 4-연결 성분 하나가 되어야 한다. 남는 성분(타일 내부에 갇힌 섬)이 있으면 가장 짧은 벽
     경로를 뚫어 주 성분에 잇는다(외곽벽 제외). `verify_map(gt_map, tiles) -> dict`가 성분 수, 외곽벽 무결성, 이음매별 통로 수(세로 벽 `doors_vertical`, 가로 벽 `doors_horizontal` 포함)를 돌려준다.
- `tiles=(1, 1)`이면 `build_base_tile()`과 동일해야 한다(호환 규칙 0).
- 시드는 `env.reset(seed=...)`와 무관하게 `MapConfig.seed`(없으면 0)로 고정한다. 맵은 생성자에서 한 번 만들고 에피소드 사이에 바뀌지 않는다. `build_map`의 `ValueError`(이음매에 통로 2개를 둘 수 없음)는 잡지 않고 그대로 전파한다. 보고서(`report`)는 환경 생성 로그에 요약해 남긴다.

## 4. 관측 (`obs_mode`)

**`"map"`(기본):** `[N, 5, H, W]` 그대로. 채널 0 알려진 장애물, 1 알려진 자유, 2 자기 위치, 3 이웃, 4 에이전트 인덱스 정규화.
`neighbor_obs="knn"`이면 채널 3에는 KNN에 든 이웃만 그린다. 메모리는 `N*5*H*W*4` 바이트라 246x146에서 128대면 스텝당 92 MB이므로
**큰 설정에서는 쓰지 않는다**(`train.py`가 롤아웃 버퍼 추정치가 8 GiB를 넘으면 거부한다).

**`"local"`:** 각 에이전트 중심의 `local_window x local_window` 크롭 `[N, 5, w, w]`. 채널 의미는 같고 맵 밖은 장애물로 채운다(채널 0=1).
- 행동은 크롭 안의 셀이다. `action_width = w`, 평탄 인덱스 `a` → 크롭 좌표 `(a % w, a // w)` → 전역 목표 `pos + (cx - w//2, cy - w//2)`.
- 마스크 `[N, w*w]`: (1) 크롭 안에서 도달 가능하고 정보이득 ≥ `frontier_min_gain`인 셀. 없으면 (2) 도달 가능한 자유 셀 중 **전역 프런티어
  흐름장 거리**가 가장 작은 셀 하나(먼 프런티어 쪽으로 전진하는 셀). 그것도 없으면 (3) 자기 셀.
- 결과적으로 정책 입력 크기가 맵 크기와 에이전트 수에 무관하다. 기존 완전 합성곱 모델을 `map_width=map_height=w`로 그대로 쓴다.

**KNN (`sim2d/knn.py`):** 통신 가능한(상태 ACTIVE 또는 ACTUATOR_FAILED, 같은 통신 성분) 이웃 중 반경 `knn_radius` 안의 가까운 `k`개.
이웃당 특징 5개 `[dx/R, dy/R, dist/R, is_relay, valid]`, 거리순 정렬, 모자라면 0으로 채움(`valid=0`). `info["knn"]`은 `float32[N, k, 5]`.

**보조 벡터:** `aux_obs=True`이면 `info["aux"] = float32[N, k*5 + 6]` = KNN 평탄화 + 자기 상태 원-핫(3) + 프런티어 힌트(3: 최근접 프런티어
방향 단위벡터 2개, 거리/맵 대각선). `env.aux_dim`으로 차원을 알린다.

**모델:** `MARLActorCriticMasked(map_width, map_height, hidden_dim, aux_dim=0)`. `aux_dim > 0`이면 MLP 임베딩을 인코더 특징 맵에 더한다
(브로드캐스트). `aux_dim=0`이면 파라미터 이름·순서·초기화가 기존과 같아 기존 체크포인트가 그대로 로드된다.

## 5. 성능 (`sim2d/fields.py`와 `env.py`)

기존 병목: 스텝마다 마스크를 두 번 계산, 에이전트별 전체 맵 BFS와 A*, 파이썬 O(N²) 이동 충돌 해소·근접 패널티·관측 생성.

| 항목 | 방법 |
|---|---|
| 경로 계획 | `batch_astar`(Numba `prange`, 에이전트별 독립 배열) + 목표 키 비용장 캐시(`FieldCache`, 키 `(goal, map_version, dyn_version)`, 같은 목표를 고른 에이전트가 비용장 공유) |
| 프런티어 | 프런티어 셀을 소스로 한 **다중 소스 BFS 한 번**으로 흐름장을 만들어 모든 에이전트가 공유 |
| 도달성 | local 모드는 크롭 반경으로 제한한 BFS. map 모드는 기존 전체 BFS를 병렬화 |
| 정보이득 | 알 수 없는 셀이 반경 안에 없는 셀은 즉시 0. 나머지는 `prange`. 맵 변경이 없으면 재사용 |
| 이동 충돌 | `sim2d.kernels.resolve_moves`(점유 격자 Numba 커널). 기본은 항상 `cascade=True`(두 에이전트가 한 칸에 겹치지 않음, 2026-10-08부터). `strict_moves=False`를 명시하면 예전 판정 방식이며, 그때도 고장 에이전트(`immobile`)나 동적 오버레이가 있으면 `cascade=True`로 호출한다. 이유 코드 1 → `collision_wall_penalty`, 2·3·4 → `collision_agent_penalty`(`partner`와 함께 양쪽), 5 → 동적 장애물 |
| 보상·관측 | 벡터화 |
| 마스크 | 스텝당 한 번만 계산(`_build_info`와 공유) |

**벤치마크 프로토콜** (`scripts/bench_env_fps.py`): 에이전트 수 `[4, 16, 64, 128]` × 맵 246x146 × `obs_mode` `map`/`local`(map은 64대까지),
무작위 유효 행동, 워밍업 3스텝 뒤 30스텝, 보고 항목은 env step/s, agent-step/s, 단계별 소요(마스크, 경로, 이동, 라이다, 관측). 소프트 목표:
128대·local 모드에서 **5 step/s 이상**, 기본 설정(4대, 50x30)은 기존보다 느려지지 않을 것. 수치는 이 머신(16 스레드, 다른 작업 동시 실행) 기준이다.

## 6. 장애 주입 (`sim2d/faults.py`)

`AgentStatus`: `ACTIVE=0`, `ACTUATOR_FAILED=1`(구동부 고장), `SHUTDOWN=2`(완전 고장).

| 상태 | 이동 | 센싱 | 통신 | 타 로봇이 보는 모습 |
|---|---|---|---|---|
| ACTIVE | 가능 | 가능 | 가능 | 이웃 |
| ACTUATOR_FAILED | 불가(제자리 고정) | **매 스텝 자기 위치에서 라이다 갱신** | **가능, 위치 브로드캐스트(릴레이 노드)** | KNN 이웃(`is_relay=1`) + 계획상 점유 셀 |
| SHUTDOWN | 불가 | 불가 | 불가 | **정적 장애물(점유 셀)** |

- 정적 장애물 취급은 `global_map`(커버리지 계산용)을 바꾸지 않고 **계획용 오버레이**(`dyn_occupied[H, W]`)로 한다. 오버레이 셀은 다른 에이전트의
  관측 채널 0, 마스크, A*, 이동 충돌 해소에서 점유로 보인다. 그래서 우회 기동이 유도된다. 오버레이가 바뀌면 `dyn_version`을 올려 캐시를 무효화한다.
- 고장난 에이전트의 행동은 무시되고 마스크는 자기 셀 하나, 보상은 0이며 `invalid_goals`에 세지 않는다. `info["agent_active"]`가 False이고
  `train.py`는 이 에이전트를 PPO 손실에서 제외한다.
- 발생원: (a) `FaultConfig.schedule=[(step, agent_index, kind), ...]`, (b) `shutdown_rate`/`actuator_rate`(에이전트·스텝당 확률, `np_random` 사용으로
  결정적), (c) **충돌 연쇄 셧다운**: `collision_breakdown=True`이고 두 로봇의 상대 속력(셀/마이크로스텝)이 `impact_threshold`(기본 1.5, 정면·교환 충돌은
  2.0, 한쪽만 움직이면 1.0) 이상이면 `breakdown_mode`(`"faster"`(기본, 속력이 큰 쪽) | `"both"` | `"random_one"`)에 따라 **최소 1대**를 SHUTDOWN으로
  전이(영구). (d) 공개 API `env.inject_fault(agent, kind)`(인덱스 또는 ID).
- 안전장치: `max_failed_fraction`(기본 0.5)이 (b)(c)로 인한 고장 수를 제한하고 마지막 ACTIVE 에이전트는 (b)(c)로 고장내지 않는다. 스케줄된 고장은 예외.
  ACTIVE가 0이 되면 `truncated=True`, `info["fleet_lost"]=True`.
- **(옵트인, 기본 무동작)** 이력 의존적 장애 경로 둘: (e) `hazard_growth`가 (b)의 확률을 에피소드 경과 비율에 따라 선형으로 키운다(끝에서
  `1+hazard_growth`배), (f) `wear_enabled`이면 벽·로봇 충돌(그리드·키네마틱 백엔드 공통, 고정 증분)이 숨은 손상치로 쌓이다 `wear_actuator_threshold`/
  `wear_shutdown_threshold`를 넘으면 (b)(c)와 같은 방식으로 전이한다(손상치 자체는 `info`에 절대 노출 안 됨). 설계·하드웨어 그라운딩은
  [SPEC_AGENT_WEAR_AND_HAZARD_MODEL.md](SPEC_AGENT_WEAR_AND_HAZARD_MODEL.md).
- `info["fault_events"]`: 이번 스텝의 `{step, agent_id, kind, cause}` 목록(`cause`는 `"scheduled"`/`"random"`/`"collision"`/`"wall"`/`"agent"`),
  `info["fault_counts"]`: 누적 상태별 대수.
- 기본은 `fault_config=None`(장애 없음).

## 7. 통신과 릴레이 (`sim2d/comm.py`)

`CommConfig(enabled=False, comm_range=30.0, require_los=False)`. 활성이면 SHUTDOWN을 뺀 에이전트로 그래프를 만들고(거리 ≤ 범위, `require_los`이면 정답 맵
위 Bresenham 시선 검사), 연결 성분을 계산해 `info["comm"] = {num_components, largest_fraction, isolated_ids, relay_ids}`를 낸다. KNN은 같은 성분
안에서만 만든다. 구동부 고장 로봇은 노드로 남아 다른 노드를 잇는 **릴레이**가 된다.
**이번 범위 밖:** 성분별 별도 지도 융합(현재 지도는 팀 전체가 공유). 메시 통신이 지도 공유를 실제로 제한하는 실험은 후속 과제다.

## 8. 보상 (`RewardConfig`)

기존 필드는 그대로 두고 아래를 추가한다(전부 기본 0 = 기존 동작).

| 필드 | legacy | v2 | 의미 |
|---|---|---|---|
| `collision_wall_penalty` | 0 (기존 `collision_penalty` 사용) | −1.0 | 벽(정답 맵 점유·맵 밖)으로 향한 이동. 즉시 고부담이며 v2는 그 결정의 남은 경로를 **중단**해 정지를 유도 |
| `collision_agent_penalty` | 0 (기존 `collision_penalty` 사용) | −0.35 | 에이전트 간 충돌, **양쪽에** 부여 |
| `social_margin_bonus` | 0 | +0.02 | 반경 `social_sense_dist`(6) 안에 이웃이 있는데 모두 `social_margin_dist`(3) 이상 떨어져 있으면 그 스텝에 보너스 |
| `progress_coef` | 0 | 0.02 | 결정 하나에서 목표 방향 비용장 거리 감소량(셀)에 비례. 최단거리·최단시간 이동 유도 |
| `individual_discovery_coef` | 0 | 0.01 | 새로 밝힌 알 수 없는 셀 수에 비례(동시 발견 시 균등 분배) |
| `shutdown_penalty` | 0 | 0 | 셧다운된 그 에이전트에 부여 |
| `team_scaling_mode` | `"none"` | `"none"` | `"none"` \| `"inv_n"` \| `"inv_sqrt_n"`. `"none"`이면 기존 동작과 바이트 단위로 같다. 설계는 [SPEC_REWARD_AGENT_COUNT_SCALING.md](SPEC_REWARD_AGENT_COUNT_SCALING.md) |
| `team_scaling_terms` | `("success_bonus",)` | `("success_bonus",)` | `team_scaling_mode`가 `"none"`이 아닐 때만 이 튜플에 든 항목(`success_bonus`/`frontier_utility_coef`/`progress_coef`/`social_margin_bonus` 중)의 계수에 스케일링을 적용 |
| `relay_bonus_coef` | `0.0` | `0.0` | RELAY 역할 에이전트에게 결정마다 더하는 보너스(옵트인). 설계는 [SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md](SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md) 3절 |
| `relay_exploration_scale` | `1.0` | `1.0` | `[0,1]`. RELAY 역할 에이전트의 `frontier_utility_coef`/`individual_discovery_coef`에 곱하는 배율 — 탐색 보상을 줄여 "역할을 맡느라 포기한 것"을 표현 |

`RewardConfig.legacy()`는 인자 없는 `RewardConfig()`와 같다. 시간 경과 페널티(`step_penalty`)와 팀 커버리지 달성 보너스(`success_bonus`)는 기존 항목을 쓴다.
`RewardConfig.v2()`는 위 표의 v2 값을 채운 프리셋이다(`team_scaling_mode`는 `v2()`에서도 `"none"`으로 유지된다 — 스케일링은 별도로 옵트인한다).

`RewardConfig.v2_1()`(프리셋 이름 `v2.1`)은 `v2`에서 `social_margin_dist`만 3에서 4로 바꾼 것이다. 기존 근접 벌점(`proximity_penalty_near`)은 4칸 안의 모든 쌍에 붙고 `v2`의 안전 거리 보너스는 3칸 이상이면 붙어서, 이웃이 3~4칸에 있으면 같은 거리에 벌점과 보너스를 함께 받았다. `v2.1`은 4칸 안은 벌점, 4~6칸(`social_sense_dist`)은 보너스로 구간을 나눈다. `v2`로 학습한 모델과의 비교를 위해 `v2` 자체는 바꾸지 않았다.

## 9. 학습 루프 (`train.py`, `notebooks/01_train_2d_ippo.ipynb`)

- `PPOConfig`에 `map_tiles_x/y`, `obs_mode`, `local_window`, `neighbor_obs`, `knn_k`, `aux_obs`, `reward_preset`, `fault_preset`을 추가한다(기본은 기존 값).
- 5채널·`cfg.map_*` 하드코딩을 없애고 관측 shape은 버퍼에서, 행동 폭은 `env.action_width`에서 읽는다. 롤아웃 버퍼가 `aux`와 `agent_active`를 저장하고
  `ppo_update`가 비활성 에이전트 행을 제외한다.
- CLI: `--num-agents --map-tiles 5x5 --obs-mode --local-window --neighbor-obs --knn-k --aux-obs --reward-preset --fault-preset --comm-preset
  --minibatch-size --ppo-epochs --hidden-dim --max-episode-steps --num-eval-episodes`와 키네마틱 실행용
  `--execution-mode grid|kinematic --global-planner --local-planner --safety-filter --controller`,
  `--robot-limits-json`(`RobotLimits` 필드 재정의, 키네마틱 모드 전용, 옵트인 — 기본 인자 경로는
  무동작), `--relay-policy {none,greedy_cds}`(기본 `none`). 기존 CLI 옵션은 그대로다.
  세부 설정은 프리셋 위에 얹는 JSON 재정의로 준다: `--reward-json '{"collision_wall_penalty": -1.5}'`, `--fault-json '{"schedule": [[10, 3, "shutdown"]]}'`,
  `--comm-json '{"comm_range": 20}'`(키는 각 dataclass 필드 이름이며 모르는 키는 오류).
- 프리셋은 `sim2d/presets.py`가 제공한다. `reward_preset(name)`: `legacy`, `v2`, `v2.1`. `fault_preset(name)`: `none`(=`None`), `shutdown_light`(`shutdown_rate=5e-4`),
  `actuator_light`(`actuator_rate=5e-4`), `collision`(`collision_breakdown=True`), `mixed`(위 셋을 합치고 `max_failed_fraction=0.25`).
  `comm_preset(name)`: `ideal`(`enabled=False`), `mesh`(`enabled=True`, `comm_range=30`). 모르는 이름은 사용 가능한 이름을 알려 주는 `KeyError`.
- 학습 시작 시 에이전트 수 검증(1~128), 롤아웃 버퍼 메모리 추정(map 관측이 8 GiB를 넘으면 거부, 넘지 않아도 추정치를 로그에 남김), 설정 요약(에이전트 ID 첫·끝, 맵 크기,
  프리셋, 실행 모드)을 로그에 남긴다.
- 노트북 설정 셀은 위 항목을 모두 노출하고 기본 `DRY_RUN=True`를 유지한다. 벤치마크(4/16/64/128대)와 2 update 스모크는 노트북 셀에서 실행할 수 있어야 한다.

## 10. 검증 계획

| 검증 | 방법 |
|---|---|
| 기존 동작 보존 | `tests/test_env_legacy_equivalence.py`(골든 대조) |
| 맵 | `tests/test_maps.py`: 246x146, 벽 한 칸 두께(겹침 없음), 세로 벽 통로 2개·가로 벽 통로 3개, 외곽벽, 단일 연결 성분, 시드 재현성 |
| 커널 | 각 Numba 커널을 원본 파이썬/기존 함수와 무작위 입력으로 대조 |
| 장애·통신·KNN | 단위 테스트와 시나리오(고장 로봇이 점유로 보이고 우회하는지, 릴레이가 성분을 잇는지) |
| 통합 | `tests/test_env_scale.py`: 1, 4, 16, 64, 128대, 두 관측 모드, 장애 켠 상태로 수백 스텝 무결성 검사(NaN·중복 위치·마스크 비어 있음) |
| 스모크 | `train.py`로 2 update(작은 롤아웃), 기존 설정과 확장 설정 각각 |
| 벤치마크 | §5 프로토콜, 결과는 `docs/large_scale/REPORT_SCALE_BENCHMARK.md`에 기록 |

## 11. 알려진 한계 (미리 밝혀 둔다)

- 학습은 실행하지 않는다. 정책 성능 주장은 없다.
- DRL·GP·Diffusion 제어기는 학습된 가중치 없이 구조와 인터페이스, 해석적 초기화까지만 검증한다.
- CBS는 대규모(수십 대 이상)에서 확장되지 않는다. 대규모는 흐름장 계획기를 쓴다.
- 통신 성분별 지도 융합, Isaac Lab 연동 검증은 범위 밖이다.
- FPS 수치는 이 머신·시점의 값이다.
