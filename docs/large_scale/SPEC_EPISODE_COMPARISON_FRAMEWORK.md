# 다축 에피소드 비교 프레임워크 설계

이 문서는 브레인스토밍 5개 포인트 중 3번("에이전트 수·에이전트 상태(정상/actuator 고장/shutdown)·맵 크기·에이전트별 이동거리·소요시간을 아우르는 다축 에피소드 비교 프레임워크가 필요하다")을 구현으로 옮기는 기술 설계다. `SPEC_REWARD_AGENT_COUNT_SCALING.md` §5 체크리스트 4번("실제 학습 실행으로 ablation ... 브레인스토밍 3번이 준비되면 그 위에서 수행")이 이 문서를 직접 기다리고 있다. 근거 문헌은 [REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md](REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md)(15편, 전부 `verified_from: raw_txt`).

## 0. 조사 요약 (구현 전 확인한 사실)

- **`visualize_episode.py`가 이미 기록하는 것**: `trajectory.csv`(스텝별 `mean_reward`/`episode_reward`/`coverage`/`explored_free`/`new_free`/`new_obstacles`/`invalid_goals`/`collisions`/`terminated`/`truncated`/에이전트별 `agentN_x,y`/`goalN_x,y`), `summary.json`(정책·체크포인트·시드·`steps`·`episode_reward`·`final_coverage`·`final_explored_free`·`free_space_total`·`total_invalid_goals`·`total_collisions`·`checkpoint_eval_stats`). **없는 것**: 에이전트별 누적 이동거리, 에이전트별 상태(정상/고장) 시계열 집계, 여러 에피소드에 걸친 통계.
- **`REPORT_SCALE_BENCHMARK.md`**: 처리량(step/s)만 측정한 문서다(§0 "학습은 실행하지 않았고 정책 성능에 관한 주장은 없다"). 게다가 **250x150 지도 시절 수치라 현재 246x146 지도로 재측정 전**(문서 상단 경고, `docs/large_scale/README.md`에도 명시). 이 프레임워크가 재사용할 수 있는 것은 없다 — 지표 성격이 다르다(처리량 vs. 정책 품질 비교).
- **`sim2d/presets.py`의 실제 API**: `reward_preset()`/`fault_preset()`/`comm_preset()` 3개 함수와 `REWARD_PRESET_NAMES`/`FAULT_PRESET_NAMES`/`COMM_PRESET_NAMES` 튜플만 있다. `scripts/nb_settings.py::describe_options()`가 부르는 `available_reward_presets()`/`available_fault_presets()`/`available_comm_presets()`는 **`presets.py`에 존재하지 않는다** — `getattr(..., default=lambda: None)`이 조용히 `None`을 돌려줘 그 줄은 현재 항상 아무것도 출력하지 않는 죽은 코드다. `FAULT_PRESET_NAMES = ("none", "shutdown_light", "actuator_light", "collision", "mixed")`, `REWARD_PRESET_NAMES = ("legacy", "v2")`. 이 문서의 스크립트는 (존재하지 않는) `available_*_presets()`가 아니라 `*_PRESET_NAMES` 튜플을 직접 참조한다.
- **`FaultConfig`의 확률 단위(`sim2d/faults.py`)**: `shutdown_rate`/`actuator_rate`는 **에이전트·스텝(디시전)당** 확률이다(마이크로스텝당이 아님) — 단, `FaultInjector.step_random()`(`sim2d/faults.py:250`)은 실제로는 shape `(2, num_agents)`짜리 난수를 뽑는다(에이전트당 고장 유형 2가지 각각 한 번씩). `shutdown_light`는 `shutdown_rate=5e-4`. `max_episode_steps=120`(실제 체크포인트 설정값) 기준 에이전트 1명의 "1차 근사" 기대 발생 횟수는 `120 x 5e-4 = 0.06`회다 — **N=4에서는 `4 x 0.06 = 0.24`회로 매우 드물다.** N=64면 `64 x 0.06 = 3.84`회다. **독립 검토로 이 곱셈(`N x T x p`)이 정확한 기대값이 아니라 명목상 근사치임이 확인됐다** — 상태 자격 조건(이미 고장난 에이전트는 다시 안 뽑힘)·고장 상한·"마지막 생존자 보호" 규칙·조기 종료가 실제 발생 수를 낮춘다(`sim2d/faults.py:203-218`, `env.py:796-799`). 고장 1종·고정 T·상한 없음을 가정한 정확한 최초-고장 기대 발생 수는 `N[1-(1-p)^T]`이며, N=4/T=120/p=0.0005에서 약 0.233(위 0.24보다 약간 작음)이고, 조기 종료가 있으면 차이가 훨씬 커질 수 있다. 이 축은 **에이전트 수가 적을수록 통계적으로 약해진다**는 상호작용이 있다 — §4에서 이를 보완하는 규칙을 둔다(단, `expected_fault_events`는 여전히 "명목상 근사치"로만 표기한다).
- **정책망은 에이전트 수에 무관하다(`model.py`)**: `MARLActorCriticMasked.__init__`은 `num_agents`를 받지 않는다 — 완전 합성곱, 파라미터 공유 per-agent 정책이라 배치 차원(에이전트 수)에 자유롭다. **맵 크기도 아키텍처상 제약이 아니다 — 초안의 "shape mismatch" 주장은 독립 검토로 틀렸음이 확인됐다.** `model.py:50-65`의 좌표 버퍼는 `persistent=False`로 등록돼 입력 크기가 다르면 그때그때 다시 생성되고, actor(`model.py:93-97`)는 합성곱이라 로짓이 `reshape(batch, -1)`(`156-157행`)로 실제 입력 해상도를 그대로 따르며, critic(`170-172행`)은 adaptive pooling으로 공간 차원을 없앤다. `tests/test_model_aux.py:240-263`에 서로 다른 입력 크기 간 가중치 로드·동일 출력을 직접 검증하는 테스트까지 이미 있다. `num_actions = map_width * map_height`(`model.py:90`)는 메타데이터일 뿐 출력층 크기를 고정하지 않는다. **다만 이는 "체크포인트가 로드된다"는 것이지 "다른 맵 크기에서 잘 일반화한다"는 것은 아니다** — 에이전트 수가 바뀌면 관측(이웃 표현, 정규화된 에이전트 인덱스, `env.py:1505-1514`)도 함께 바뀌므로, 아키텍처 호환성과 일반화 성능은 별개 질문이다. `obs_mode="local"`은 관측·행동 공간이 `local_window`로 고정돼 있어 맵 크기 변화에도 관측 자체는 안 바뀐다는 장점이 있고, 이 장점 때문에 `nb_settings.SCALE_PRESETS`의 `_LARGE`(local+KNN)가 대규모용으로 설계됐다 — 하지만 그렇다고 `obs_mode="map"` 체크포인트가 다른 맵 크기에서 "로드조차 안 된다"는 것은 아니다.
- **현재 유일하게 존재하는 실제 학습 체크포인트**(`runs/masked_ippo_frontier_20260922_115326/config.json` —
  가중치는 한때 유실됐었으나 2026-09-28 Stage 0 복구 작업으로 `checkpoints/best_masked_ippo_frontier.pth`에
  복원·해시 검증까지 완료됨)는 `num_agents=4, map_tiles=1x1(50x30), obs_mode="map", fault_preset="none", execution_mode="grid"`다. 위 정정에 따라 **맵 크기 축도 이 체크포인트로 아키텍처상 실행은 가능하다** — 다만 학습 때 보지 못한 맵 크기·타일 배치에서 실제로 잘 동작(일반화)하는지는 별도로 검증해야 하는 실험 질문이며, §3.2가 이 구분을 반영한다. 에이전트 수 축도 마찬가지로 자유롭다. `frontier`/`random` 베이스라인은 규칙 기반이라 처음부터 맵/에이전트 수/장애 어디에도 제약이 없다.
- **`DecisionOutcome.moved_counts`/`path_progress`(env.py)는 `info` 딕셔너리에 노출되지 않는다.** `step()` 내부에서 보상 계산에만 쓰이고 버려진다. 따라서 **에이전트별 누적 이동거리는 오늘 공개 API로 정확히 계산할 수 없다** — §3.3에서 세 가지 대안을 비교한다.
- **`info["agent_status"]`는 이미 매 스텝 노출된다**(`_build_info`, `env.py`) — 에이전트별 상태(ACTIVE/ACTUATOR_FAILED/SHUTDOWN) 시계열 집계는 추가 코드 변경 없이 오늘 바로 가능하다.
- **`tests/test_env_legacy_equivalence.py`는 `info` 딕셔너리 전체를 키 집합으로 비교하지 않는다** — 특정 키의 값만 확인하고, `"comm"`/`"knn"`/`"aux"` 3개 키에 한해서만 "없어야 한다"고 단언한다(107행). 새 키를 하나 추가해도 이 테스트는 깨지지 않는다(다른 숨은 테스트가 있을 가능성은 구현 단계에서 재확인).
- **`docs/NAMING_CONVENTION.md`**: `docs/large_scale/`는 순번 없이 `CATEGORY_DESCRIPTION.md`. 이 문서 이름(`SPEC_EPISODE_COMPARISON_FRAMEWORK.md`)이 규칙을 따른다. `docs/large_scale/README.md` 색인에 행을 추가했다.
- **출력 디렉터리 관례**: `runs/`=학습 1회, `visualizations/<name>/`=에피소드 1개 렌더링, `analysis_outputs/`=`analyze_logs.py`의 학습 곡선 요약. 세 곳 다 의미가 다르고 전부 `.gitignore` 대상이다. `results/`는 `.gitignore:20`에 이미 `results/`로 등재돼 있다 — **다만 직접 확인해보니 "비어 있다"가 아니라 작업 트리에 디렉터리 자체가 아직 없다**(`ls results` → `No such file or directory`). 초안에서 "현재 비어 있다(미사용, 예약됨)"이라고 썼던 것은 부정확한 서술이라 바로잡는다 — 정확히는 "이미 `.gitignore`가 이 이름을 예약해 뒀지만 아직 아무도 만든 적이 없는 디렉터리"다. `scripts/compare_episodes.py`가 `Path(out_dir).mkdir(parents=True, exist_ok=True)`로 처음 실행될 때 새로 만들면 되므로 결론(이 자리를 산출물 위치로 쓴다, `.gitignore` 추가 조치 불필요)은 그대로 유효하다.

## 1. 범위와 비목표

**한다**: 고정된 정책(체크포인트 또는 `frontier`/`random` 베이스라인) 하나를 여러 그리드 셀(에이전트 수 x 장애 상태 x 맵 크기)에서 여러 시드로 굴려, 에피소드 단위 지표를 모으고 셀별로 집계한다. matplotlib 없이 헤드리스로 돈다.

**안 한다**: 학습(학습은 `train.py`), 렌더링(픽셀 단위 시각화가 필요하면 기존 `visualize_episode.py`를 그대로, 또는 이 프레임워크가 지목한 에피소드만 서브프로세스로 재호출), 키네마틱 백엔드 기본 지원(v1은 `grid`만, 플래그는 남겨둠), 보상 계수 자체의 ablation(그건 `SPEC_REWARD_AGENT_COUNT_SCALING.md`의 몫 — 이 프레임워크는 그 ablation이 산출할 여러 체크포인트를 "입력"으로만 받는다).

## 2. 새 모듈: `episode_runtime.py` (저장소 루트, matplotlib 미임포트)

**왜 필요한가**: `visualize_episode.py`는 20~22행에서 모듈 최상단에 `import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt`를 한다. 이 파일에서 `select_actions`/`decode_goal_xy`/`resolve_checkpoint` 같은 순수 로직 함수만 가져오려 해도 그 임포트를 피할 수 없다 — 그림을 그리지 않는 헤드리스 스윕에서도 매번 matplotlib를 물게 된다. `scripts/nb_utils.py::resolve_checkpoint`가 "이 모듈을 torch-free로 유지하려고 `visualize_episode.resolve_checkpoint`를 일부러 재구현했다(임포트하지 않았다)"고 명시적으로 밝히는 것과 같은 이유의 선례가 이미 이 저장소에 있다 — 무거운 모듈에서 가벼운 로직을 갖다 쓰려고 임포트하지 말고, 가벼운 모듈을 따로 두라는 게 이 코드베이스의 기존 관행이다.

**이동 대상** (`visualize_episode.py`에서 그대로 옮김, 동작 변경 없음):
`cfg_from_dict`, `make_env_from_cfg`, `resolve_checkpoint`, `load_checkpoint`, `build_trained_model`, `valid_random_actions`, `flat_to_goal_xy`, `decode_goal_xy`, `frontier_greedy_actions`, `trained_actions`, `select_actions`, `path_after`.

**남기는 것** (`visualize_episode.py`에 그대로): `draw_frame`, `map_rgb`, `write_gif`, `plot_coverage_curve`, `save_records`, `main()`. `draw_frame`/`plot_coverage_curve`는 실제로 matplotlib에 의존하지만, **`map_rgb`(NumPy만), `write_gif`(Pillow), `save_records`(표준 `csv`/파일 I/O)는 matplotlib에 의존하지 않는다** — 렌더러 쪽에 남기는 이유는 "matplotlib 의존"이 아니라 "렌더링 경로에서만 쓰인다"는 응집도 때문이다(독립 검토 정정).

`visualize_episode.py`는 이동한 이름들을 명시적으로 다시 임포트한다(`from episode_runtime import cfg_from_dict, make_env_from_cfg, ...`, `import *` 아님 — 우발적 재노출 방지). 이렇게 하면 `tests/test_visualize_episode.py`가 쓰는 `viz.make_env_from_cfg`/`viz.build_trained_model`/`viz.decode_goal_xy`/`viz.trained_actions` 등 **8개 테스트의 `viz.<이름>` 접근은 재익스포트로 그대로 통과할 것으로 기대되지만, 이는 아직 실행 검증되지 않은 기대치다**(독립 검토: 재수출이 이름은 보존하지만 실제 통과 여부는 구현 후 실행해야 안다). 이 리팩터는 `visualize_episode.py`를 추가로 건드리므로, **구현 단계에서 반드시 `tests/test_visualize_episode.py` 8개 + `tests/test_env_legacy_equivalence.py` 전체를 재실행해 확인**한다(이 설계 문서 자체는 코드를 바꾸지 않았다 — 실행은 다음 단계). (참고: `docs/large_scale/README.md`에 이 리팩터를 언급하는 "알아둘 것" 항목은 실제로 존재하지 않는다 — 초안의 해당 인용은 근거 없는 서술이었다.)

## 3. 새 스크립트: `scripts/compare_episodes.py`

### 3.1 책임

1. CLI 인자로 그리드(에이전트 수 목록 x 장애 프리셋 목록 x `map_tiles` 목록)와 시드 수를 받는다.
2. 각 셀 x 시드마다 `episode_runtime`의 함수들로 환경을 만들고 한 에피소드를 끝까지 굴린다(렌더링 없음).
3. 에피소드별 원시 지표를 `episodes.jsonl`에 append하고, 셀별로 집계해 `summary.json`/`summary.csv`를 쓴다.
4. (`--render-worst-n K`가 있으면) 집계 후 지정한 지표 기준 최악 K개 에피소드의 `(policy, checkpoint, seed, config)`를 골라 `visualize_episode.py`를 **서브프로세스로** 재실행한다(임포트 아님 — matplotlib 결합 문제를 서브프로세스 경계로 완전히 피한다).

### 3.2 실험 그리드 (구체값)

| 축 | 핵심 그리드(전부 교차) | 근거 |
|---|---|---|
| 에이전트 수 | `4, 16, 64` | `nb_settings.SCALE_PRESETS`의 `legacy_4/16/64`, `large_4/16/64`와 이름을 맞춤. `128`은 §3.2.1의 별도 스트레스 축으로 뺀다 |
| 장애 상태 | `none, shutdown_light, actuator_light` | 요청한 "정상/actuator 고장/shutdown" 3분류에 정확히 대응하는 `sim2d.presets.FAULT_PRESET_NAMES`의 부분집합 |
| 맵 크기(`map_tiles`) | `1x1 (50x30), 3x3 (148x88), 5x5 (246x146)` | `TrainSettings.map_size` 공식(`(50-1)*tx+1, (30-1)*ty+1`)에 따른 소/중/대 3단계. 5x5는 이미 "표준 대규모" 지도(`SPEC_LARGE_SCALE_ENV.md`) |

3 x 3 x 3 = **27개 셀**. `collision`/`mixed` 장애 프리셋과 `128`대는 `--stress` 플래그를 줘야 추가되는 **비교차(non-crossed) 부가 셀**로 둔다(에이전트 수 축 하나만 128로 확장하거나 장애 축 하나만 collision/mixed로 확장 — 3중 교차 전체 그리드는 4개 에이전트 수 x 5개 장애 프리셋 x 3개 맵 크기 = **60셀**이며, 앞서 27을 확장한 값이라던 "75"는 산수 오류였다(검토 정정). `collision`/`mixed`는 "정상/actuator/shutdown" 3분류 밖의 별도 질문이라 핵심 그리드의 목적과도 다르다).

**맵 크기 축은 이제 obs_mode="map" 체크포인트로도 아키텍처상 교차 가능하다**(§0 정정 참고 — 초안의 "shape mismatch" 주장은 틀렸음). 다만 **장애·맵 축이 충돌 처리 로직 자체를 바꾼다는 새 confound가 있다**: `env.py:534-537`은 `obs_mode="local"`이거나 `map_tiles != 1x1`이거나 **장애가 켜져 있으면** `strict_moves`(충돌 해소 방식)를 자동으로 켠다(`env.py:928-929`가 이를 이동 처리기에 전달). `sim2d/kernels.py:223-238`에 따르면 레거시 해소기는 막힌 체인에서 겹침을 허용할 수 있지만 cascading 해소기는 추가 이동을 거부한다 — 즉 **장애 이벤트가 한 번도 안 일어난 에피소드라도 `none→shutdown_light`, `1x1→3x3`만으로 충돌 처리 규칙 자체가 달라진다.** `train.py`는 이 `strict_moves`를 오버라이드하는 옵션이 없다(`train.py:323-345`). v1은 이 confound를 통제하지 않고 그대로 두되, `grid.json`/`summary.json`에 각 셀에서 실제로 어떤 해소기가 쓰였는지(`strict_moves` 값)를 기록해 사후에 구분할 수 있게 한다 — 이 축을 "순수 장애 효과"나 "순수 맵 크기 효과"로 해석하려면 이 confound를 감안해야 한다(§6 체크리스트에 반영).

#### 3.2.1 시드 수: 셀당 10, 단 기대 이벤트 수가 낮으면 경고

**기본값 10시드/셀**(`--seeds-per-cell 10`, 시드는 `seed_base .. seed_base+9`). 근거:
- 이 스윕은 추론 전용(정책 forward pass만, 그래디언트 갱신 없음)이라 시드 1개 비용이 학습보다 훨씬 싸다 — `REPORT_SCALE_BENCHMARK.md` 기준 grid/local 백엔드가 4~64대에서 200~900+ env-step/s이므로, `max_episode_steps=120` 에피소드 하나는 대체로 1초 미만~수 초다. 27셀 x 10시드 = 270 에피소드는 한 정책당 대략 수십 분 안에 끝난다고 추정한다(실측은 구현 후 §7에서 갱신, 지금은 추정치임을 명시).
- [REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md](REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md) A(Decision Transformer)의 "3시드 평균±표준편차"가 이 분야의 최소 관행이고, I(UAV Swarm RL)는 "여러 런 평균 없이 설정당 단일 실행만 보고했다"는 것을 스스로 방법론적 약점으로 인정한다(반면교사) — **최소 3보다는 확실히 많고, 단일 실행은 확실히 아닌** 값으로 10을 잡았다. L(Coordinated Multi-Robot Exploration)의 45회+5% 신뢰구간은 규칙 기반의 훨씬 싼 시뮬레이터 기준이라 그대로 가져오지 않는다.
- **다만 장애 축은 위에서 확인했듯 저N에서 기대 이벤트 수가 0에 가깝다**(N=4, `shutdown_light`: 에피소드당 명목상 근사 0.24회). 스크립트는 셀마다 `expected_fault_events_per_episode = agent_count * max_episode_steps * fault_rate`(명목상 근사치, 위 §0 정정 참고)를 계산하고, **`underpowered` 판정은 에피소드당 기대값이 아니라 `expected_fault_events_per_episode * seeds_per_cell`(셀 전체 시드에 걸친 총 기대 이벤트 수)이 임계값(기본 5) 미만인지로 본다** — 초안처럼 에피소드당 값만 보면 시드를 10개에서 수천 개로 늘려도 판정이 안 바뀌는 결함이 있었다(검토 지적). `fault_preset="none"` 셀은 이 판정에서 애초에 제외한다(기대 이벤트가 0인 게 정상이지 "부족"이 아니다). 실제 발생 이벤트 수·시점은 `env.py`가 이미 `info["agent_status"]`/`fault_events`로 노출하므로, `episodes.jsonl`에 계산값이 아니라 **관측된 실제 이벤트 수**도 함께 기록해 사후 검증할 수 있게 한다. 스테이지 3 등 이후 단계에서 저N x 장애 조합을 진지하게 비교하려면 그 셀만 `--seeds-per-cell`을 셀 단위로 올릴 수 있게 `--seeds-override "agents=4,fault=shutdown_light:40"` 같은 오버라이드 문법을 둔다(v1에 넣을지는 최소 범위 밖 — §6 체크리스트에 후속 항목으로만 남긴다. 없어도 27셀 실행 자체는 막히지 않는다).
- **2026-09-30 정정**: 위 `fault_rate`는 `hazard_growth`(스텝이 지날수록 확률이 커지는 설정)를 무시하고 있었다 — `hazard_growth`가 켜진 조건(AH/ACH/AWH/ACWH 등)에서 기대 이벤트 수를 실제보다 낮게 잡는 쪽으로 편향돼 있었다(전체 에피소드 길이 기준 `hazard_growth=3`이면 최대 2.5배 정도). `scripts/compare_episodes.py`는 이제 `sim2d/faults.py`의 `step_random`이 실제로 적용하는 스텝별 성장 배율(`1 + hazard_growth * min(1, step_index/max_episode_steps)`, 0-based 스텝 인덱스)을 에피소드가 실제로 밟은 스텝 수만큼 그대로 합산해 기대 이벤트 수를 계산한다(`expected_fault_events`). 또한 `fault_rate > 0`이면서 `collision_breakdown`이나 `wear_enabled`도 함께 켜진 조건(AC/AW/ACW 등)은, 확률식이 충돌·마모로 인한 발생을 전혀 대변하지 못하므로 `underpowered` 판정을 `max(기대 총합, 관측 총합) < 5.0`으로 본다(기대값만으로 UNDERPOWERED로 잘못 뜨는 것을 관측치가 뒤집을 수 있게).
- 추가로 셀 내부 변동계수(coverage의 표준편차/평균)가 **0.15를 넘으면** `summary.json`의 해당 셀에 `"high_variance": true`를 붙인다(10시드로는 불충분할 수 있다는 신호, 자동으로 시드를 늘리지는 않음 — 사람이 판단).
- **10개 평가 시드는 10개의 서로 다른 맵을 뜻하지 않는다.** `env.py:614-619`는 `MapConfig` 기본값(`seed=0`)으로 맵을 한 번 만들고, `reset()`(`665-703행`)은 맵을 다시 만들지 않고 탐사 상태·스폰만 리셋한다 — 문·벽 배치는 결정론적으로 고정이다(`sim2d/maps.py:65-72`). 즉 이 10시드는 "고정된 한 맵 위에서의 스폰·정책·장애 난수 변동"만 담당하며, 맵 다양성에 대한 일반화는 별도로 측정해야 한다.

### 3.3 새 지표: 에이전트별 누적 이동거리

오늘 공개 API(`info` 딕셔너리)로는 **정확히 계산할 수 없다**(2.0절). 세 가지 방법을 비교했다 — **독립 검토로 세 방법 모두의 성격이 초안보다 부정확하게 서술돼 있었음이 드러났다.** 먼저 "이동거리"가 정확히 무엇을 뜻하는지부터 정해야 한다: 승인된 칸-변경 마이크로스텝 횟수, 계획된 경로 진행량, 시작-끝 변위, 통합된 이동 거리는 이 코드베이스에서 전부 다른 값이다.

| 방법 | 실제 성격 | 비용 | env.py 변경 |
|---|---|---|---|
| **A. `env.py`에 신규 카운터 추가**(`DecisionOutcome.moved_counts`를 매 스텝 `info["agent_step_moved_cells"]`로 노출) | **"정확한 거리"가 아니다.** `env.py:901-905`는 막힌 뒤 경로를 따라 여러 칸을 한 번에 점프하는 그리드 특유의 동작을 의도적으로 유지하며, `moved_counts`(`921-940행`)는 **점프 거리와 무관하게 승인된 칸-변경 마이크로스텝 1회당 1씩만 증가**한다. 키네마틱 백엔드(`sim2d/execution.py:440-446,851-866`)도 반올림된 셀이 바뀔 때만 증가시키는 같은 방식이다. 즉 "그 이벤트가 몇 번 일어났는가"의 정확한 카운트이지, 두 백엔드 모두에서 실제 이동 거리는 아니다. | 거의 0 | 필요(작지만 실제 변경) |
| **B. `visualize_episode.py`가 이미 쓰는 A* 재계획 방식 재사용**(`path_after`: 매 디시전 후 시작→끝 좌표로 `env._a_star` 재호출) | **"위험 없음"이 아니다.** `env.py:1463-1466`이 넘기는 계획 맵은 **재계획 시점의** 최신 맵이라, 이동 중 새로 밝혀진 공간이 더 짧은 경로를 만들거나(`env.py:943-951`) 고장 오버레이가 기존 경로를 막을 수 있다(`1313-1321,1377-1382`). 또한 시작/끝이 막혀 있거나 도달 불가능하면 `_a_star`가 경로를 못 찾는데, 이때 `path_after()`는 **`[end]`(길이 1)를 조용히 반환한다**(`visualize_episode.py:198`) — 재구성 실패가 "짧은 이동"으로 둔갑한다. 초안이 든 "동률 경로가 여럿이면 다르게 고를 수 있다"는 예시는 사실 오차가 아니다(동률 경로는 길이가 같다) — 진짜 오차 원인은 맵이 바뀌었거나 재구성 자체가 실패하는 경우다. `tests/test_visualize_episode.py`(8개)에는 `path_after`의 정확도를 검증하는 테스트가 없다 — 지금까지 그림용으로만 쓰였지 정량 측정으로 검증된 적은 없다. | 에이전트당 단일 쌍 A*(배치 아님) — 64대에서 비용 미실측 | 불필요 |
| **C. 디시전 시작/끝 좌표의 체비셰프 거리**(`max(|dx|,|dy|)`) | 플래너가 4방향 단위비용 이동을 쓰므로(`sim2d/fields.py:116-130,170-174`), 장애물 무시 하한으로는 **체비셰프보다 맨해튼 거리(`|dx|+|dy|`)가 더 자연스러운 하한**이다. 체비셰프는 수평·수직 이동이 모두 필요한 무장애물 경로조차 과소추정할 수 있다. | 최소 | 불필요 |

**권고(v1): B를 "재구성 근사치"로 명시하고 시작한다.** 이유: (1) `env.py`는 당시 커밋 안 된 변경이 쌓여 있는 민감한 상태였고(리워드/체크포인트 인시던트), 이 설계 문서 하나로 또 건드리는 결정을 내리기보다 별도 승인을 받는 게 맞다. (2) "최소" 프레임워크라는 이번 스테이지의 범위에 맞는다. **다만 B를 쓰려면 반드시**: (a) `path_after()`가 실패해 `[end]`를 반환한 케이스를 `episodes.jsonl`에 별도 플래그로 남겨 "짧은 이동"과 구분하고, (b) 출력 필드명에 `_approx`를 붙여 정확값이 아님을 명시한다. **A로 옮길 조건**: 구현 후 실측에서 B의 비용이 무시 못 하게 크거나, 재구성 실패·맵 드리프트 빈도가 무시 못 할 수준이거나, 스테이지 3의 ablation 보고서에 더 정확한 값이 필요하다고 판단되면, `env.py`에 필드 하나 추가 + 골든 동등성 테스트 재확인 + 단위 테스트 1개를 별도 변경으로 제안한다(이 문서에서 지금 실행하지 않음). C는 채택하지 않는다.

에이전트별 상태 분포(정상/actuator-failed/shutdown 각각 몇 스텝씩 있었는지)는 `info["agent_status"]`가 이미 매 스텝 노출하므로 원칙적으로 변경 없이 집계 가능하지만, **초안의 "스텝마다 `np.bincount` 3칸"은 에이전트 정체성을 잃은 함대 전체 카운트만 만든다**(`env.py:1532-1533`이 하는 것과 동일) — `episodes.jsonl`의 `agent_status_fraction`은 **에이전트별** 비율을 요구하므로(§3.4), 실제로는 스텝마다 `status` 벡터를 그대로 누적하는 N x 3 크기의 상태-점유 카운터가 필요하다.

"소요시간" 지표는 개별 에이전트 단위의 자연스러운 대응 개념이 없다(이 태스크는 목표점이 있는 MAPF가 아니라 커버리지 탐사다) — 에피소드 레벨 `steps`(종료까지 디시전 수, 이미 `summary.json`에 있음)로 정의한다. 에이전트별 "마지막으로 새 발견에 기여한 스텝" 같은 지표는 `discovery_share`가 `info`에 없어 추가 변경이 필요하므로 v1 범위 밖(§6에 후속 항목으로만 남김).

### 3.4 출력 포맷과 위치

`results/compare_episodes/<tag>/`(`results/`는 이미 `.gitignore:20`에 등재돼 있다 — §0에서 바로잡았듯 "비어 있다"가 아니라 "아직 없다"가 정확하지만, 어느 쪽이든 새 최상위 폴더나 `.gitignore` 수정 없이 스크립트가 처음 실행될 때 `mkdir(parents=True, exist_ok=True)`로 만들면 된다). `<tag>` 기본값은 `<policy>_<YYYYMMDD_HHMMSS>`, `--tag`로 지정 가능.

- `grid.json` — 실행한 그리드 전체(에이전트 수/장애 프리셋/맵 크기 목록, 시드 수, 정책/체크포인트, `execution_mode`, git 커밋 해시, 시작 시각) — `train.py`가 `runs/<run>/config.json`을 남기는 것과 같은 재현성 원칙.
- `episodes.jsonl` — 셀 x 시드 하나당 한 줄. `visualize_episode.py`의 `summary.json` 필드(policy/checkpoint/seed/steps/episode_reward/final_coverage/final_explored_free/total_invalid_goals/total_collisions) + 신규 필드(`agent_count`, `fault_preset`, `map_tiles`, `strict_moves`(§3.2의 충돌-처리 confound 기록용), `agent_travel_cells_approx`(배열, 방법 B — 이름에 근사치임을 명시), `path_after_reconstruction_failed`(불리언 배열, 방법 B가 `[end]`로 폴백한 에이전트 표시), `agent_status_fraction`(N x 3 상태-점유 카운터 기반, 에이전트별 {ACTIVE,ACTUATOR_FAILED,SHUTDOWN} 비율), `collision_counts`(wall/agent/dynamic 분해, 이미 `info`에 있음), **`outcome`**(`"success"`/`"truncated_horizon"`/`"fleet_lost"` — `env.py:796-799`가 구분하는 종료 사유를 그대로 노출, 짧은 `steps`가 성공인지 전멸인지 구분하기 위해 필수), `expected_fault_events_nominal`, 관측된 실제 고장 이벤트 수·시점.
- `summary.json` — 셀별(`agents=N,fault=F,map=WxH` 키) 평균/표준편차/최소/최대(coverage, episode_reward, steps, invalid_goals, collisions, 에이전트당 travel_cells 평균) + `expected_fault_events`/`underpowered`/`high_variance` 플래그(§3.2.1).
- `summary.csv` — `summary.json`의 평평한 표 버전(표준 `csv` 모듈, pandas 없음 — `analyze_logs.py`와 같은 관례).

`analyze_logs.py`와의 관계: **그 파일을 확장하지 않는다.** `analyze_logs.py`는 학습 중 update별 시계열(`metrics.csv`/로그 파싱)을 다루고, 이 프레임워크는 완결된 에피소드 단위 그리드를 다룬다 — 대상이 다르다. 대신 **관례를 그대로 따른다**: stdlib `csv`/`json`만, pandas 미사용, `--out-dir` 플래그, JSON 요약 + 사람이 읽는 텍스트/CSV 병행. `docs/large_scale/README.md`에 "관련 도구" 한 줄로 상호 링크만 남긴다.

`scripts/nb_utils.py`와의 관계: **수정하지 않는다.** `nb_utils.run_streaming(["python", "scripts/compare_episodes.py", ...], name="compare_...")`로 그대로 재사용 가능하다(이미 임의의 서브프로세스 명령을 스트리밍하도록 일반화돼 있음). 노트북에서 쓰려면 새 함수를 추가하는 대신 이 패턴을 문서(`notebooks/README.md`)에 예시로 적는 정도로 충분하다.

### 3.5 실행 백엔드와 렌더링

**실행 백엔드**: `--execution-mode grid`가 기본(고정하지는 않음, `kinematic`도 인자로는 받되 v1 그리드 실행 시간 추정에는 포함하지 않는다). 근거: 모든 기존 체크포인트가 `grid`로 학습됐고(현재 유일한 실체크포인트 포함), `REPORT_SCALE_BENCHMARK.md` §3.1에 따르면 `kinematic`이 `grid`보다 128대 local에서 약 4배 느리다(19.78ms vs 5.00ms/step) — 27셀 x 10시드 예산에서 `kinematic`을 기본으로 쓰면 시간이 크게 불어난다. 현실적인 로봇 동역학까지 반영한 비교는 유효한 후속 질문이지만 "최소" 프레임워크의 범위 밖이다. **다만 이 벤치마크 수치는 `env.step()` 실행 시간만 잰 것이고(`REPORT_SCALE_BENCHMARK.md:31-35`), 행동 선택 비용(frontier 베이스라인의 정보이득 스캔+A*, trained 정책의 신경망 추론, 방법 B의 추가 A* 호출)은 포함하지 않는다** — 전체 스윕 소요 시간 추정은 환경 실행 시간만으로 뒷받침되지 않으며, §3.2.1의 "수십 분" 추정은 그런 의미에서도 보수적으로 다뤄야 한다(검토 지적, §6 체크리스트 7번의 실측이 이 추정을 대체한다).

**렌더링**: 기본은 완전 헤드리스(§2의 `episode_runtime.py` 분리 덕분에 matplotlib를 아예 임포트하지 않는다). `--render-worst-n K`(기본 0)를 주면, 집계가 끝난 뒤 지정한 지표(기본 `coverage` 오름차순 = 최악부터) 기준 상위 K개 에피소드에 대해 **`visualize_episode.py`를 서브프로세스로 재호출**한다(그 스크립트를 임포트하지 않으므로 matplotlib 결합 문제가 다시 생기지 않는다). `visualize_episode.py`가 이미 `--seed`/`--spawn-mode`/`--checkpoint`/`--policy`를 받으므로 재현에 필요한 인자를 그대로 넘기면 된다 — 단, **재현에 필요한 설정이 초안이 언급한 것보다 더 많이 빠져 있다**(검토 지적). 현재 CLI 파서(`visualize_episode.py:333-360`)에는 `--fault-preset`/`--map-tiles`뿐 아니라 **에이전트 수 오버라이드 자체가 없다** — 환경은 체크포인트/기본 설정 + 스텝/시드/스폰 오버라이드만으로 만들어진다(`373-388행`). 16·64대 셀의 최악 에피소드를 재현하려면 완전히 해석된 설정(에이전트 수·보상·장애·통신·백엔드 전부)을 넘길 방법이 필요하다. 또한 trained 정책의 확률적 샘플링은 Torch RNG를 쓰는데(`153-155행`), 렌더러는 환경과 NumPy 생성기만 명시적으로 시드 고정한다(`387-388행`) — `--stochastic` 재현에는 Torch 시드 고정도 추가해야 한다. 이 프레임워크가 다른 셀의 에피소드를 정확히 재현하려면 **`visualize_episode.py`에 에이전트 수·장애·맵 크기 오버라이드와 Torch RNG 시드 고정을 추가**해야 한다 — 이는 `--render-worst-n`을 실제로 쓸 때만 필요한 별도의 작은 변경이라 v1 체크리스트에 조건부 항목으로 남긴다(§6).

## 4. 스테이지 3(ablation 캠페인) 의존성 — 시퀀싱

**스테이지 3 이전에 반드시 있어야 하는 것**:
1. **시드 프로토콜**(셀당 N시드, 집계에 평균/표준편차)과 그 근거. `SPEC_REWARD_AGENT_COUNT_SCALING.md`의 team_scaling ablation은 여러 체크포인트(모드 x 항목 조합)를 비교해야 하는데, 시드 1개(`visualize_episode.py`의 현재 기본 `--seed 7`)로 비교하면 정책 차이와 시드 잡음을 구분할 수 없다 — [REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md](REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md) I가 지적한 정확히 그 함정이다.
2. **에이전트 수 축과 핵심 지표(coverage/episode_reward/steps/collisions)의 집계 파이프라인**. 이유: `model.py`가 에이전트 수에 무관하므로(§0), team_scaling ablation은 **N=4로 학습한 체크포인트를 N=16/64에서 제로샷 평가**해 스케일링이 실제로 일반화하는지 보는 실험을 자연스럽게 할 수 있다 — 이게 바로 이 프레임워크의 에이전트 수 축이다.
3. **에이전트별 이동거리 지표**(§3.3, 방법 B로 충분). team_scaling이 보상을 "인색하게" 만들 때 그 부작용 후보 중 하나가 "에이전트가 덜 움직인다"이므로, coverage가 같아 보여도 이동거리가 줄었는지는 team_scaling 부작용을 잡아낼 진단 지표다.
4. 출력 포맷(JSON 요약을 스테이지 3 보고서가 기계적으로 diff할 수 있는 형태).

**스테이지 3에 필수는 아닌 것(있으면 좋지만 없어도 진행 가능)**:
- 장애 상태 축, 맵 크기 축: team_scaling ablation의 질문(보상 스케일링이 N에 따라 공정한가)과 직교한다. 맵 크기 축은 §0 정정에 따라 `obs_mode="map"` 체크포인트로도 아키텍처상 실행 가능하지만(초안의 "실행 불가" 주장은 틀렸음), 학습 때 보지 못한 맵 크기에서 실제로 잘 동작하는지는 별도 검증이 필요한 질문이라 team_scaling ablation의 핵심 질문과는 여전히 직교한다.
- `--render-worst-n`(디버깅 편의 기능), `high_variance`/`underpowered` 자동 플래그(방법론적 안전장치이지 필수 게이트는 아님).

## 5. 지켜야 할 규칙

- 기본 인자 경로는 골든 기록과 바이트 단위로 같아야 한다 — 이 문서가 제안하는 변경(§2의 리팩터, §3.3의 옵션 A를 나중에 채택할 경우) 전부 기존 동작을 바꾸지 않는 순수 추가/이동이다. 구현 단계에서 `tests/test_env_legacy_equivalence.py`와 `tests/test_visualize_episode.py`를 재확인한다.
- 문헌 인용은 원문 확인분만.
- 양자 확장(`QuantumRelayPolicy`)은 이 프레임워크와 무관 — 언급하지 않는다.
- `results/compare_episodes/`는 실험 산출물이라 저장소에 커밋하지 않는다(`results/`가 이미 `.gitignore`에 있음, 추가 조치 불필요).

## 6. 체크리스트 (구현 완료, 2026-09-29)

1. [x] `episode_runtime.py` 생성: §2의 12개 함수 이동, `visualize_episode.py`가 명시적으로 재임포트.
2. [x] `tests/test_visualize_episode.py`(31개, 초안의 "8개" 추정보다 늘어나 있었다) + `tests/test_env_legacy_equivalence.py` 재실행 — 전부 통과, 리팩터는 무해했다.
3. [x] `scripts/compare_episodes.py` 작성: §3.1~3.4의 CLI(`--agent-counts`, `--fault-presets`, `--map-tiles`, `--seeds-per-cell`, `--tag`, `--out-dir`, `--execution-mode`, `--render-worst-n`, `--policy`, `--checkpoint`)와 출력 3종(`episodes.jsonl`/`summary.json`/`summary.csv`) + `grid.json`.
4. [x] 맵 크기 축과 체크포인트 `obs_mode` 호환성 사전 검증 — "불일치 시 에러"가 아니라 콘솔 경고(적합성 미검증 안내)로 구현. `episodes.jsonl`에는 별도 필드를 추가하지 않았다(§3.4가 정의한 스키마에 없는 필드라 스키마를 벗어나지 않는 쪽을 택함).
5. [x] `expected_fault_events_nominal`/`underpowered`(셀 전체 시드 합산 기준, `fault_preset="none"`은 제외)/`high_variance`(coverage 변동계수 > 0.15) 플래그 계산·기록 + `observed_fault_events`(실제 관측된 이벤트의 step/agent_id/kind/cause) 기록. **2026-09-30 정정**: `expected_fault_events_nominal`이 `hazard_growth`를 무시하던 것과, `underpowered`가 확률 기반 조건에 `collision_breakdown`/`wear_enabled`가 같이 켜진 경우 관측치를 무시하던 것을 고쳤다(위 §3.2.1 정정 참고).
6. [x] `strict_moves` 값과 `outcome`(success/truncated_horizon/fleet_lost)을 `episodes.jsonl`에 기록.
7. [x] 에이전트별 상태 점유는 N x 3 누적 카운터(`status_counts[np.arange(n), agent_status] += 1`)로 구현.
8. [x] 방법 B(`path_after`) 재구성 실패 감지: 맨해튼 거리 > 1인데 반환 경로 길이가 1이면 `path_after_reconstruction_failed=True`로 표시. 이동거리 필드는 `agent_travel_cells_approx`(`_approx` 접미사 포함).
9. [x] 단위 테스트(`tests/test_compare_episodes.py`, 21개): 그리드 파싱 6개, 기대 이벤트 수 계산 2개, 집계 함수(평균/표준편차/high_variance/underpowered) 4개, CSV 왕복 1개, 엔드투엔드 스모크 1개(나머지는 각 함수의 경계 케이스).
10. [x] 실측(전체 27x10=270 에피소드가 아니라 대표 표본 2개로 실측 — 전체 실행은 학습 예산 밖 시간이 걸려 이번엔 생략): trained 체크포인트 기준 (a) N=4·1x1맵·5시드 = 5.8초(에피소드당 약 1.2초, 평균 12스텝 만에 목표 커버리지 도달), (b) N=64·5x5맵(246x146)·2시드 = 46.3초(에피소드당 약 23초, obs_mode="map"이라 관측 텐서가 매우 커서 훨씬 느림 — §3.5가 우려한 그대로다). **27x10 전체 그리드 시간은 이 두 표본만으로 정확히 추정할 수 없다**(맵·에이전트 수 조합마다 비용이 크게 다르다) — 실제 캠페인 실행 전 전체 그리드로 한 번 더 재보길 권한다.
11. [x] `visualize_episode.py`에 `--num-agents`/`--fault-preset`/`--map-tiles` 오버라이드와 `--stochastic` 재현을 위한 `torch.manual_seed(args.seed)` 추가. 수동 스모크로 확인(단위 테스트는 추가하지 않음 — 이 파일의 `main()` 자체가 기존에도 직접 테스트되지 않고 있었다).
12. [ ] (후속, v1 범위 밖) 셀별 시드 수 오버라이드 문법, 에이전트별 "마지막 기여 스텝" 지표(`discovery_share` 노출 필요), 이동거리 방법 A(`env.py` 카운터)로 전환 여부 재검토, `sim2d/presets.py`에 없는 `available_*_presets()`를 참조하는 `scripts/nb_settings.py::describe_options()`의 죽은 코드 정리(이 문서와 별개 이슈), `--stress`(128대/collision·mixed 비교차 부가 셀) 플래그(§3.2가 언급했으나 v1 CLI에는 넣지 않음).
13. [x] `docs/large_scale/README.md` 색인에 이 문서 행 추가(완료).

## 8. 실행 확인 (2026-09-29)

`--policy trained`로 실제 체크포인트를 다른 맵 크기(3x3, 148x88)에서 평가해보니 **coverage가 0.962(학습한 1x1)에서 0.846(미학습 3x3, 120스텝 horizon 도달)으로 떨어지는 실제 일반화 성능 저하가 관측됐다** — §0이 예견한 "아키텍처는 호환되지만 일반화는 별개 질문"이라는 구분이 실측으로 확인된 사례다. `--fault-presets shutdown_light`(N=4, 2시드)는 예상대로 `UNDERPOWERED` 플래그가 떴다(기대 이벤트 수 0.06 x 2 = 0.12 &lt; 5).

## 7. 이 문서의 검증 상태 (2026-09-28)

**독립 검토를 받았다**(실제로 `env.py`/`model.py`/`sim2d/presets.py`/`sim2d/faults.py`/`visualize_episode.py`/`scripts/nb_settings.py`/`tests/test_visualize_episode.py`/`tests/test_model_aux.py`를 직접 읽고 검증). 감사가 확인(confirmed)한 것: 장애율이 디시전당 한 번 적용된다는 것(단 에이전트당 2회 draw), 프리셋 API 구성과 `available_*_presets()`가 실제로 없다는 것, `episode_runtime.py` 분리 설계 자체의 건전성. 감사가 **틀렸다고(wrong/partially wrong) 판정한 것**은 위 §0/§3.2/§3.3에 전부 반영했다 — 맵 크기 아키텍처 제약(가장 중요한 정정), 장애/맵 축의 `strict_moves` confound, 기대 이벤트 수 근사식, `underpowered`가 시드 수를 무시하던 문제, 이동거리 방법 A/B/C의 정확한 성격, 에이전트별 상태 집계의 bincount 오류, 재현 CLI의 누락 인자, 27→60(75 아님) 산수, retained 함수의 matplotlib 의존성 오기, 존재하지 않는 README 노트 인용.
