# 보상 스케일링 · 협업 보너스 학습 어블레이션 캠페인 설계 (Stage 3)

브레인스토밍 5개 포인트 중 1번(보상 스케일링, [SPEC_REWARD_AGENT_COUNT_SCALING.md](SPEC_REWARD_AGENT_COUNT_SCALING.md))과
2번(협업 신용 배분, `RELAY` 역할 보너스)의 설계를 실제 학습으로 검증하는 어블레이션 캠페인 명세다. 3번(다축 비교
프레임워크)은 [SPEC_EPISODE_COMPARISON_FRAMEWORK.md](SPEC_EPISODE_COMPARISON_FRAMEWORK.md)로 설계된 뒤
**2026-09-29에 `scripts/compare_episodes.py`로 구현·검증까지 완료됐다**(그 문서 §6 체크리스트 참고). 6절의
"공백"으로 남겨뒀던 항목과 7절(교차-N 확인)은 이제 그 스크립트로 메울 수 있다 — 다만 §4.1이 실행한 Phase 1
자체는 `compare_episodes.py`가 아니라 `train.py`/`evaluate()`의 자체 eval 로그로 진행했다(그 편이 이
캠페인이 실제로 필요로 하는 학습 곡선 지표에 더 직접적이었다).

## 0. 전제와 하드 규칙

- 기본 인자 경로(신규 옵션 전부 꺼짐)는 항상 골든 기록과 바이트 단위로 동일해야 한다 — 이 문서의 모든 조건은
  `--reward-json` 옵트인으로만 동작을 바꾼다.
- 문헌은 원문(`archive/papers/`) 또는
  이미 원문으로 검증된 이 프로젝트의 `docs/large_scale/REPORT_RELATED_WORK_*.md`만 인용한다.
- **[2차 검토, 신규·필수] 순차 실행은 체크포인트 유실 문제를 해결하지 않는다.** `train.py`는
  `--run-name`과 무관하게 항상 `checkpoints/best_masked_ippo_frontier.pth`/`last_masked_ippo_frontier.pth`
  고정 경로에 저장한다(`train.py:821-825`). 동시 실행만 막으면 안전하다는 뜻이 아니다 — Phase 1의 18개 런과
  Phase 2의 10개 런을 순서대로 돌려도, **각 런이 끝날 때마다 바로 앞 런의 체크포인트를 덮어쓴다.** 실행 한
  번짜리 사전 백업(`backup_checkpoints()`)은 "캠페인 시작 직전의 상태"만 보호할 뿐, 캠페인 도중의 28개 런
  각각을 보호하지 못한다 — 과거 사고를 부분적으로만 반복 방지하는 셈이다. 또한 "사소한 update 수의 스모크는
  예외"라는 구분도 틀렸다 — 실제 사고를 일으킨 것 자체가 `eval_interval=1`인 2-update 스모크였다(어떤
  `total_updates`든 평가가 한 번이라도 돌면 저장이 일어난다). **따라서 이 캠페인의 모든 학습 실행(스모크
  포함)은 다음 절차를 따른다**: (1) 실행 직전 `backup_checkpoints()` 호출, (2) 실행이 끝나면 **그 런의
  설정·시드·소스 커밋 해시로 이름 붙인 불변 경로**(예: `checkpoints/campaign/<run_name>_<git_short_hash>/`)로
  `best`/`last` 파일을 즉시 이동 또는 복사하고 해시로 무결성 확인, (3) 이후 평가·분석은 이 불변 경로만
  참조하고 `checkpoints/best_*.pth`(가변 별칭)는 참조하지 않는다. 이 절차가 구현되기 전에는 Phase 1/2를
  시작하지 않는다.
- 양자 확장(`QuantumRelayPolicy`)은 이 캠페인의 범위가 전혀 아니다.

## 1. 실측 근거: 2026-09-22 런 (`runs/masked_ippo_frontier_20260922_115326/`)

`config.json`: `num_agents=4, map 50x30(map_tiles 1x1), reward_preset=legacy, obs_mode=map, rollout_steps=128,
ppo_epochs=4, minibatch_size=512, hidden_dim=96, max_episode_steps=120, eval_interval=25, num_eval_episodes=5,
total_updates=2000, seed=7`.

`train.log` 타임스탬프를 직접 읽었다(요약 인용 아님): 시작 `2026-09-22 11:53:26.156`, 마지막 eval(업데이트 2000)
`2026-09-22 13:02:40.577`. 총 `4154.421`초, 업데이트당 평균 **2.0772초**(2000개 업데이트 기준 — "약 69분"과 일치).

`metrics.csv`의 eval 행에서 coverage/reward의 수렴 곡선(업데이트→coverage, reward):

| update | coverage | reward |
|---:|---:|---:|
| 25 | 0.927 | -16.73 |
| 50 | 0.963 | 55.03 |
| 100 | 0.962 | 62.13 |
| 200 | 0.956 | 55.47 |
| 300 | 0.966 | 65.18 |
| 400 | 0.957 | 65.77 |
| 600 | 0.960 | 66.26 |
| 1000 | 0.960 | 66.48 |
| 1200 | 0.967 | 67.14 |
| 1600 | 0.965 | 66.95 |
| 2000 | 0.964 | 66.68 |

**해석**: coverage는 update 50 근처에서 이미 0.96대에 도달하고, reward는 update ~300~500 구간에서 플래토(65~67)에
들어간 뒤 남은 1500개 업데이트 동안은 노이즈 수준(대략 ±1~2, 최대 폭 48→67은 update 25~125의 초기 불안정 구간에
집중)으로만 흔들린다. 이 곡선은 `reward_preset=legacy`(v2가 아님)로 측정됐다는 점을 4절에서 다시 짚는다.

## 2. `--reward-json` 메커니즘 확인 (`train.py`, `scripts/nb_settings.py`)

- `PPOConfig.reward_json`(문자열) → `_json_overrides()`가 JSON object로 파싱 → `_presets.apply_overrides(reward, overrides)`가
  `reward_preset`(예: v2) 위에 필드 단위로 덮어씀 → `validate_config()`가 **디렉터리·로그 파일을 만들기 전에** 이 전체 과정을
  한 번 실행해 잘못된 필드명/값을 조기에 잡는다(`train.py:413`).
- `TrainSettings.reward_overrides`(dict)는 `to_args()`가 `json.dumps(overrides, separators=(",",":"))`로 그대로
  `--reward-json`에 넣는다(`scripts/nb_settings.py:218-221`) — 이 문서의 모든 Stage 1a 조건은
  `TrainSettings.from_preset("legacy_4", reward_preset="v2", reward_overrides={...}, total_updates=..., seed=...)`
  형태로 바로 실행 가능하다.
- `team_scaling_mode`/`team_scaling_terms`는 `RewardConfig.__post_init__`에서 즉시 검증되고(`("none","inv_n","inv_sqrt_n")`,
  `TEAM_SCALING_ELIGIBLE_TERMS`의 부분집합만 허용) `step()`의 4개 지점(`frontier_utility_coef`/`progress_coef`/
  `social_margin_bonus`/`success_bonus`)에 이미 적용되어 있다(`env.py`, `SPEC_REWARD_AGENT_COUNT_SCALING.md` 3·4절) —
  `env.py`를 다시 읽어 재확인했다(독립 재확인, 사전 결론 없이). **`team_scaling_mode="none"`이면
  배율은 항상 1.0이라 계산에는 완전히 무동작이지만, `team_scaling_terms` 값 자체는 `none`일 때도 그대로
  검증된다**(잘못된 항목을 넣으면 mode와 무관하게 즉시 `ValueError`) — "무동작"은 보상 계산 얘기지 입력
  검증까지 건너뛴다는 뜻은 아니다(독립 검토로 재확인).

## 3. Stage 1b(RELAY 보너스) 구현 — P0~P4 전부 완료(2026-09-29)

이 절을 처음 쓸 당시 `env.py`를 확인한 결과 RELAY 어블레이션은 **그때 코드로는 실행 불가능**했다.
아래는 그 공백을 메운 기록이다:

- **P0(결정, 2026-09-29)**: 그때까지 `RELAY` 배정은 순수한 그래프 이론적 라벨이라, 통신 그래프의
  간선·이동·관측 공유를 전혀 게이팅하지 않았다(`assigned_relay`는 정보 계산에만 쓰이고, `neighbor_obs="all"`
  이면 릴레이 여부와 무관하게 모든 이웃·전체 맵이 그대로 관측에 들어간다) — 그냥 보너스만 더하면 "아무
  대가 없는 라벨에 보너스를 얹었더니 학습이 그 라벨을 좋아하게 됐다"는, 협업 신용 배분과 무관한 결과만
  낼 위험이 있었다. **"탐색 보상 축소"를 기능적 비용으로 채택**했다 — RELAY 역할을 맡은 스텝
  동안 `frontier_utility_coef`/`individual_discovery_coef`를 줄여, "역할을 맡느라 탐사 기회를 희생한다"는
  것을 직접 표현한다(이동·관측 구성 자체는 건드리지 않음 — 구현 위험이 가장 낮은 경로를 택함).
- **P1(구현됨)** `RewardConfig`에 두 옵트인 필드 — `relay_bonus_coef: float = 0.0`(RELAY 역할 에이전트에게
  결정마다 더해지는 보너스, `TEAM_SCALING_ELIGIBLE_TERMS`에는 넣지 않음 — "팀 합계가 N배" 항과 성격이
  다르고 원래도 "RELAY로 배정된 로봇 수"에만 비례해야 하므로), `relay_exploration_scale: float = 1.0`
  (RELAY 역할 에이전트의 `frontier_utility_coef`/`individual_discovery_coef`에 곱하는 배율, `[0,1]`로
  검증됨). 둘 다 기본값에서 완전 무동작.
- **P2(구현됨)** `env.py`의 `step()`이 `d = self._ensure_derived()` 직후(보상 조립보다 먼저) `relay_mask =
  resolve_agent_roles(status, assigned) == AgentRole.RELAY`를 한 번 계산해(`relay_bonus_coef`나
  `relay_exploration_scale`가 기본값이 아닐 때만 — 기본 경로는 이 계산 자체를 건너뛴다) `frontier_utility_coef`·
  `individual_discovery_coef` 적용부와 새 `relay_bonus_coef` 가산부에서 공유해 쓴다. `d.assigned_relay`가
  `None`(relay_policy 미설정)이어도 `ACTUATOR_FAILED`는 여전히 강제 릴레이로 잡힌다 — 다만 그런 로봇은
  `failed_at_start`면 결정 전체 보상이 0으로 지워지므로(기존 규칙, 그대로 둠), 보너스를 관찰하려면
  **정책이 배정한, 아직 살아있는** RELAY가 필요하다(`tests/test_env_features.py`의 신규 테스트가 바로 이
  차이를 근거로 시나리오를 골랐다).
- **P3(구현됨)** `train.py`에 `--relay-policy {none,greedy_cds}` 플래그 추가, `PPOConfig.relay_policy`
  (기본 `"none"`) → `make_env()`에서 `none→None`, `greedy_cds→GreedyCDSPolicy()`로 매핑
  (`_relay_policy_instance`). 기본값은 여전히 `None`이라 기존 동작에 영향 없음.
- **검증**: `tests/test_env_features.py`에 4개 신규 테스트(기본값 무동작, `relay_bonus_coef`가 RELAY
  역할 에이전트에게만 지급됨, `relay_exploration_scale`이 RELAY 역할 에이전트의 frontier 보상만 줄임,
  범위 검증), `tests/test_train_loop.py`에 2개(기본 `None`/`greedy_cds` 매핑, 잘못된 이름 거부). 전체
  스위트 재실행, 회귀 없음.
- **P4(완료, 2026-09-29)** `comm_preset="ideal"`에서는 고장이 없는 N=4가 완전그래프를 이루므로
  `GreedyCDSPolicy`의 `_greedy_cds`가 매번 **정확히 같은 로봇 1대**(차수 동률 시 최소 인덱스)를 고른다 —
  "가능성이 높다"가 아니라 결정론적으로 그렇다(독립 검토로 `_grow_dominating_set`/
  `_connect_clusters` 알고리즘까지 추적해 재확인). `scripts/check_relay_assignment.py`로 `comm_range=30.0`
  (mesh, 50x30 맵 대각선 약 58.3), N=4, 무작위 유효 행동, 10 에피소드 × 40스텝을 돌려 확인한 결과:
  **퇴화하지 않는다** — 4대 전부가 최소 한 에피소드에서 RELAY를 맡았고, 에피소드 간 RELAY 집합이 5가지로
  달라졌다(`{0}`부터 `{0,1,2,3}`까지). `comm_preset="ideal"`로는 안 되고 `mesh`(`comm_range=30.0`)면
  된다는 뜻 — Stage 1b 조건 그리드는 이 값을 그대로 쓴다.

**결론**: Stage 1b(이 캠페인의 **Phase 3**)는 P0~P4가 전부 구현·검증돼 코드상으로도, 배정 다양성
관점에서도 바로 실행 가능하다. Phase 1·2(Stage 1a, 보상 스케일링)도 오늘 코드로 바로 실행 가능하다.

## 4. Phase 1 — Stage 1a 스크리닝 그리드 (오늘 바로 실행 가능)

공통 베이스(`SCALE_PRESETS["legacy_4"]`에서 `reward_preset`만 `v2`로 교체 — legacy는 `progress_coef=0`,
`social_margin_bonus=0`이라 토론 후보 항의 스케일링 효과 자체가 0이 되어 검증이 안 된다):
`num_agents=4, map_tiles=1x1(50x30), obs_mode=map, neighbor_obs=all, aux_obs=False, execution_mode=grid,
spawn_mode=random, rollout_steps=128, ppo_epochs=4, minibatch_size=512, hidden_dim=96, max_episode_steps=120,
eval_interval=25, num_eval_episodes=5, lr=3e-4(기본값)`.

| ID | 목적 | `team_scaling_mode` | `team_scaling_terms` | `--reward-json` |
|---|---|---|---|---|
| C0 | 기준선(현재 동작) | none(기본) | — | (플래그 생략) |
| C0b | **통제군**: success_bonus 자체의 효과(스케일링과 무관) 격리 — MAPF 논문의 "완료 보너스 추가 시 악화" 경고 방향 확인 | none | — | `{"success_bonus":0.0}` |
| C1 | inv_n × 확정 후보만 | inv_n | `("success_bonus",)`(기본값) | `{"team_scaling_mode":"inv_n"}` |
| C2 | inv_sqrt_n × 확정 후보만 | inv_sqrt_n | `("success_bonus",)`(기본값) | `{"team_scaling_mode":"inv_sqrt_n"}` |
| C3 | inv_n × 토론 후보 포함 전체 | inv_n | 확정+토론 후보 4개 전부 | `{"team_scaling_mode":"inv_n","team_scaling_terms":["success_bonus","frontier_utility_coef","progress_coef","social_margin_bonus"]}` |
| C4 | inv_sqrt_n × 토론 후보 포함 전체 | inv_sqrt_n | 확정+토론 후보 4개 전부 | `{"team_scaling_mode":"inv_sqrt_n","team_scaling_terms":["success_bonus","frontier_utility_coef","progress_coef","social_margin_bonus"]}` |

**시드**: `7, 13, 29`(3개). 근거: 이 랩의 "1-seed로 결론 내지 않는다" 관행과 예산(4.2시간, 8절) 사이의 절충 —
스크리닝은 confirm으로 넘길 후보를 거르는 것이 목적이라 confirm보다 적은 시드를 쓴다.

**`total_updates=400`**: 1절 곡선에서 reward가 update ~300~500 구간에 이미 플래토에 들어가고 이후
1500개 업데이트는 노이즈 수준 변동만 보이기 때문. **단, 이 근거는 독립 검토로 두 가지가 확인되면서
약해졌으므로 파일럿을 "권고"가 아니라 필수로 올린다.**

1. `ppo_update()`의 학습률·엔트로피 계수는 `update_idx`가 아니라 `update_idx / cfg.total_updates`(진행률)로
   스케줄링된다(`train.py`, `frac = 1 - (update_idx-1)/total_updates`). 즉 **`total_updates=400`으로 잡은
   런은 2000짜리 런의 앞 400스텝을 잘라낸 것이 아니라, 400스텝 안에 학습률·엔트로피가 전부 감쇠하도록
   완전히 다른 스케줄로 도는 별개의 런이다**(재계산: 2000-스케줄 기준 update 400 시점의 lr은
   0.00024, 반면 400-스케줄 런은 업데이트 400에서 이미 lr 0.00003까지 다 감쇠해 있다). 1절의 "update
   300~500에서 플래토"라는 관찰은 2000-스케줄 런 안에서 나온 것이라, 400-스케줄로 새로 도는 런이 같은
   지점에서 같은 모습으로 플래토에 들어간다는 보장이 없다.
2. 같은 2000-스케줄 런에서 `steps`(에피소드 길이, 효율성 지표)는 update ~400 부근(약 20.7스텝)에서
   update 1100~1200(약 11.8스텝)까지 **꽤 크게 계속 줄어든다** — reward/coverage는 일찍 평평해져도
   행동 자체(더 짧은 경로로 커버리지 달성)는 한참 더 개선된다는 뜻이다. 400업데이트 스크리닝이 reward/coverage
   기준으로는 "플래토"처럼 보여도 steps 기준으로는 아직 수렴 전일 수 있다는 caveat을 남긴다.

**따라서 그리드 실행 전 파일럿(seed=7, C0, v2 프리셋, 400 업데이트 그대로 — 스케줄까지 같아야 비교가 되므로
500이 아니라 실제 스크리닝과 동일한 400으로 돈다, ~13.9분)을 반드시 먼저 실행**해 이 조건에서 reward/coverage가
실제로 안정 구간에 들어가는지, steps가 조건 간 비교에 영향을 줄 만큼 계속 변하고 있지는 않은지 확인한다.

**파일럿 실행 결과 (2026-09-29, `checkpoints/campaign/pilot_C0_seed7_ccf8166/`)**: 실제 소요 20분(공유 GPU라
추정치보다 다소 느림). `reward`(update 150 이후 68~70대)와 `coverage`(0.953~0.967)는 안정 구간에
들어갔다 — 스크리닝 비교에 문제없다. 다만 예상대로 **`steps`는 update 400 시점에도 계속 줄고 있다**
(update 25: 43.8 → update 400: 23.6, 뚜렷한 평탄화 없음) — 1절의 2000-update 런에서 steps가 update
1100~1200까지 계속 줄었던 것과 같은 패턴이다. **결론: 400-update 스크리닝은 reward/coverage 비교에는
쓸 수 있지만, 조건 간 `steps`(효율성) 비교는 "이 예산에서는 아직 수렴 전"이라는 단서를 달아야 한다** —
어떤 조건이 다른 조건보다 steps가 낮게 나와도, 그게 그 조건이 실제로 더 효율적이어서인지 단지 그 조건의
수렴이 우연히 더 빨리 진행됐기 때문인지 400업데이트만으로는 확실히 구분할 수 없다.

**[2차 검토, 신규] 같은 스케줄-결합 문제가 Phase 2의 1200-update 확인 런에도 그대로 적용된다** —
`total_updates`가 바뀌면 lr/엔트로피 스케줄 전체가 다시 잡히므로(위 근거 1), 1절의 2000-update 곡선에서
관찰한 "update 1200~2000 구간은 노이즈 수준"이라는 근거는 **1200-스케줄로 새로 도는 confirm 런에 그대로
적용되지 않는다.** Phase 1 파일럿과 별개로, confirm 승격이 일어나면 **1200-update 파일럿(seed=7, 승격
조건, ~41.5분)도 확인 없이 곧바로 5-seed 확인 실행에 들어가지 않는다** — 시간·자원이 부족하면 최소한 이
사실을 8절의 예산·한계에 명시한다.

**[2차 검토 — 완료로 갱신]** 실행 전 소스 스냅샷을 고정해야 한다는 원래 우려는 `RewardConfig.team_scaling_mode`/
`team_scaling_terms`가 **아직 커밋되지 않은 상태**를 가리켰다. 이후 커밋 `e8c152f`로 커밋됐고, Phase 1
실행(§4.1)은 깨끗한 커밋 `9e38ff8` 기준으로 돌았다 — `scripts/run_campaign.py`가 각 런의 매니페스트에
`git_commit`을 자동 기록한다(§0의 절차가 실제로 구현됨). 격리된 스크래치 디렉터리에서 깨끗한 체크아웃으로
캠페인을 돌릴 계획이면 그 체크아웃이 이 커밋 이후인지만 확인하면 된다.

**[2026-09-29 추가 — 해시 경고]** 이 문서와 `checkpoints/campaign/<run>_9e38ff8/`, `results/campaign/campaign_manifest.jsonl`이
기록한 `9e38ff8`은 이후 `git filter-branch`로 커밋 메시지를 재작성하면서 더 이상
`git log`에 존재하지 않는다(내용은 트리 해시 비교로 바이트 단위 동일함을 확인함). 같은 지점의 해시는
`62bdbf5`였다가 2026-09-30 브랜치 정리(커밋 메시지와 문서·주석 문구만 다시 씀, 코드 동작은 동일)로 `54e9c33`이 됐다.
체크포인트 디렉터리명과 매니페스트의 `git_commit` 필드는 실행 당시 기록을 그대로 남겨 추적성을
보존했고 — 수정하지 않는다 — 앞으로 이 캠페인 결과를 재현하거나 인용할 때는 `9e38ff8`이 아니라 `54e9c33`을
체크아웃 기준으로 쓴다.

**실행 명령 예시**(C1, seed 7):

```
python train.py --num-agents 4 --map-tiles 1x1 --obs-mode map --neighbor-obs all \
  --reward-preset v2 --fault-preset none --comm-preset ideal --execution-mode grid \
  --spawn-mode random --total-updates 400 --rollout-steps 128 --ppo-epochs 4 \
  --minibatch-size 512 --hidden-dim 96 --eval-interval 25 --num-eval-episodes 5 \
  --seed 7 --run-name reward_ablation_C1_seed7 --reward-json "{\"team_scaling_mode\":\"inv_n\"}"
```

다른 조건·시드는 `--reward-json`과 `--seed`/`--run-name`만 표의 값으로 바꾼다(C0은 `--reward-json` 자체를 생략).

## 4.1 Phase 1 실행 결과 (2026-09-29, 커밋 `9e38ff8`, `scripts/run_campaign.py --grid docs/large_scale/campaign_stage1a_grid.json`)

> **정정 이력(2026-09-29)**: 이 절의 최초 버전은 승격 절차(§5/§6)를 적용하지 않고 update 400 시점의
> 독립적인 조건별 평균만 비교해 "coverage는 사실상 변화 없다"고 결론지었다 — **틀렸다.** 두 건의
> 독립 검토(코드 정확성 1건, 통계·방법론 1건)와 문서 정합성 감사 1건을 받은 결과 이 결론이
> 뒤집혔다. 아래는 §6이 실제로 요구하는 절차(시드별 짝지은 Δ, update 375·400 평균, 표본표준편차
> `ddof=1`)로 다시 계산한 결과다.

18개 런 전부 성공(체크포인트는 `checkpoints/campaign/<run>_9e38ff8/`에 해시 검증까지 완료된 상태로 보호됨,
매니페스트는 `results/campaign/campaign_manifest.jsonl`). 실제 소요 약 3.4시간(공유 GPU, 런당 11~17.5분 —
8절의 4.2시간 추정보다 짧았다).

### 원자료(update 400 시점, 시드별, 참고용 — 승격 판단은 아래 §6 절차 재계산 결과를 쓴다)

| 조건 | reward(시드 7/13/29 → 평균±모표준편차) | coverage | steps |
|---|---|---|---|
| C0(기준선) | 68.81/65.87/69.97 → 68.22±1.73 | .953/.953/.956 → .9540±.0014 | 23.6/20.0/33.6 → 25.73±5.75 |
| C0b(success_bonus=0 통제군) | 35.31/34.89/35.74 → 35.31±.35 | .963/.958/.957 → .9593±.0026 | 22.4/22.4/21.4 → 22.07±.47 |
| C1(inv_n, success_bonus만) | 44.97/42.71/43.56 → 43.75±.93 | .965/.961/.956 → .9607±.0037 | 22.2/25.2/29.8 → 25.73±3.13 |
| C2(inv_sqrt_n, success_bonus만) | 47.14/52.32/53.02 → 50.83±2.62 | .957/.959/.962 → .9593±.0021 | 26.8/18.4/21.2 → 22.13±3.49 |
| C3(inv_n, 4항 전부) | 39.20/32.60/39.96 → 37.25±3.30 | .959/.959/.962 → .9600±.0014 | 22.2/26.4/21.0 → 23.20±2.32 |
| C4(inv_sqrt_n, 4항 전부) | 50.51/38.20/48.27 → 45.66±5.35 | .958/.956/.957 → .9570±.0008 | 23.2/26.4/23.4 → 24.33±1.46 |

**산수 검증(스케일링 공식 재확인, 참고용)**: `success_bonus=35`, N=4에서 `inv_n`=8.75, `inv_sqrt_n`=17.5.
C0b+8.75=44.06(C1 실측 43.75, 잔차 −0.32), C0b+17.5=52.81(C2 실측 50.83, 잔차 −1.99). **정정**: 이 잔차
크기(최대 약 2 reward점, C2 seed7 단독으로는 −5.67)는 "정확히 일치"라 부르기엔 크다 — 다른 보상 항들도
런마다 흔들리므로 이 정도 잔차로는 스케일링 공식의 버그 여부까지 구분하지 못한다. 스케일링이 실제로
올바르게 구현됐다는 근거는 이 산수가 아니라 **독립 코드 감사가 `env.py`에서 `1/N`·`1/√N` 계수 적용
지점을 직접 확인**한 것이다(§11 감사 기록 참고). 이 산수는 "명백히 다른 자릿수로 틀리지는 않았다"는
느슨한 정합성 확인 정도로만 쓴다.

### 승격 판단(§6 절차: 시드별 짝지은 Δ, update 375·400 평균, 표본표준편차)

| 조건 | mean(Δcoverage) | std(Δcoverage, ddof=1) | 구간이 0 포함? | mean(Δsteps) |
|---|---:|---:|---|---:|
| C0b | +0.0035 | 0.0005 | 아니오(전부 양수) | −1.20 |
| C1 | +0.0035 | 0.0035 | 아니오(경계 근접) | −0.10 |
| C2 | +0.0048 | 0.0003 | 아니오(전부 양수) | −0.93 |
| **C3** | **+0.0057** | 0.0015 | 아니오(전부 양수) | −0.37 |
| C4 | +0.0030 | 0.0013 | 아니오(전부 양수) | −2.43 |

**§5의 기계적 규칙을 그대로 적용하면 5개 조건 전부가 승격 후보 조건(`mean(Δ)>0`이고 구간이 0을
포함하지 않음)을 만족하고, 그중 `mean(Δcoverage)`가 가장 큰 C3가 승격 후보가 된다.** `steps`도 C3에서
음수(−0.37, C0보다 약간 빠름)라 coverage 개선과 방향이 반대로 충돌하지 않는다 — §5의 "판정 불가" 조건에
해당하지 않는다.

**그러나 이 기계적 결과를 그대로 신뢰하면 안 된다 — 아래 이유로 승격을 보류한다(2026-09-29, 2차
통계 검토 반영):**

1. **효과 크기가 로그 기록 정밀도와 맞먹는다.** 조건 간 Δcoverage는 0.003~0.006(0.3~0.6%p)인데,
   `train.py`의 eval 로그는 coverage를 소수점 3자리(0.001 단위)로만 찍는다 — 신호 크기가 반올림 오차와
   같은 자릿수다.
2. **5개 조건 전부가 같은 방향으로 C0를 이긴다는 것 자체가 수상하다.** success_bonus를 완전히 제거한
   C0b부터 4항을 전부 줄인 C3/C4까지, 서로 다른 처치인데 전부 C0보다 coverage가 높다 — "5개 처치가
   전부 우연히 좋아서"보다 **"C0의 시드 3개(7/13/29) 자체가 이 좁은 비교에서 유독 낮게 나온 뽑기"였을
   가능성이 더 설득력 있는 설명**이다(C0의 steps 표준편차 5.75도 6개 조건 중 가장 크다 — C0 시드들이
   상대적으로 변동이 큰 편이었다는 정황과 일치).
3. **coverage는 종료 조건에 의한 문턱 효과다.** 에피소드는 `target_coverage=0.95` 도달 즉시 끝나므로,
   "성공한 에피소드의 최종 coverage"는 대체로 마지막 스텝에서 목표를 얼마나 오버슈트했는지를 재는
   것에 가깝다 — 탐사 행동 자체의 질을 직접 재는 지표가 아니다(§5가 이미 지적한 위험이 실측에서도
   재확인됨).
4. **이 캠페인은 지도 하나(1x1, 고정 시드)에서만 돌았다** — "다른 지도에서도 안전하다"가 아니라 "이
   지도에서는 update 400 시점에 coverage가 무너지지 않는다"는 것만 보여준다.
5. **최종 스냅샷만 보면 학습 중 불안정이 가려진다.** 예: C1 seed13은 update 275에 coverage 0.898·
   충돌 472.0까지 갔다가 update 400엔 0.961·충돌 15.6으로 회복했다. C0b seed7도 update 350에 충돌
   407.8을 찍었다. 이런 변동을 "조건 효과가 아니라 시드 노이즈"라고 단정한 것도 과신이었다 — 노이즈인
   것은 맞아 보이지만, 그렇게 단정할 근거가 최종값만으로는 부족하다.

**결론(수정)**: Phase 1 스크리닝은 "5개 조건 전부가 안전하다"는 **약한 방향의 증거**를 주지만, 그중
하나(C3)를 자신 있게 승격시킬 만큼 강한 증거는 아니다. `steps`/`collisions`는 여전히 조건 간 비교에
쓰지 않는다(§4의 단서 + 위 5번). `invalid_goals`는 전 조건 0.0.

**다음 단계는 아직 정하지 않았다**: (a) 스크리닝 시드를 몇 개 더 돌려 신호를 확인한 뒤 승격 여부를
다시 본다, (b) 증거가 약하다는 것을 알면서도 C3를 Phase 2(confirm)로 승격해 5-seed 확인 실행에 들어간다,
(c) Phase 1의 목표(안전성 확인)는 이미 달성됐다고 보고 승격 없이 §7 Phase 2.5(교차-N, 재학습 불필요)로
바로 넘어간다. 이 문서는 어느 쪽도 미리 정하지 않는다.

## 5. Phase 2 — 확인(confirm) 실행

**독립 검토로 아래 규칙 전체를 다시 썼다 — 원래 초안은 (a) eval reward로 승격 조건을 고르는데
success_bonus 자체가 조건마다 다른 값(35/0/8.75/17.5)으로 eval reward에 그대로 더해지므로 "더 나은 탐사"가
아니라 "더 큰 보상 정의"를 승격시킬 위험이 있었고, (b) 5절의 "승격 없음=차이 없음"과 6절의 "겹치면 판정
불가"가 서로 모순이었다. 두 문제를 아래처럼 고친다.**

- **승격 1차 기준은 eval reward가 아니라 eval coverage로 바꾼다.** coverage는 보상 가중치와 무관하게
  "지도를 얼마나 덮었는가"만 재는 과제 성능 지표라 조건 간 비교가 왜곡되지 않는다(`evaluate()`가 별도
  reward_config 없이 학습에 쓴 것과 같은 `cfg`로 eval env를 만든다는 것을 `train.py`에서 재확인 —
  eval reward는 학습에 쓴 보상 함수 그대로 다시 합산한 값이라 조건마다 잣대가 다르다). eval reward는 "학습이
  실제로 진행되고 있는가"를 보는 진단용 2차 지표로만 쓰고, 승격 판단에는 쓰지 않는다.
- **[2차 검토, 신규 반영] coverage 단독 승격도 조작 가능하다 — 종료 조건 때문이다.** 에피소드는
  coverage가 `target_coverage=0.95`에 도달하는 즉시 종료된다(`train.py:42`, `env.py:796-801`). 따라서 "성공한
  에피소드들" 사이에서 "최종 coverage가 더 높다"는 게 "더 나은 탐사"가 아니라 마지막 스텝에서 더 크게
  오버슈트했을 뿐일 수 있다 — 오히려 더 적은 스텝으로 끝낸 정책이 실질적으로 더 나을 수 있다. 실측 데이터
  자체가 이를 보여준다: update 1425는 coverage 0.9736(14.0스텝), update 2000은 coverage 0.9637이지만
  **10.6스텝으로 더 빨리 끝났다**(`metrics.csv:1483,2081`). 따라서 승격 판단은 coverage 단독이 아니라
  **coverage(성공 기준 충족 여부) + steps(달성 소요 시간) + collisions를 함께 제약**해야 한다: 두 조건 모두
  coverage 목표를 달성했다면 steps가 짧은 쪽을, coverage 자체가 다르면 coverage를 우선하되 steps 차이가
  크면(예: paired steps 차이의 부호가 coverage 차이와 반대) 판정을 "판정 불가"로 보류한다. 이 규칙은 §6에서
  정확한 절차로 정의한다.
- **판정은 조건-간 독립집단 비교가 아니라 시드별 짝지은 차이(paired difference)로 한다.** 모든 조건·모든
  시드가 같은 시드값 집합(예: 7/13/29)을 쓰므로(4절), 시드 7의 C1 런과 시드 7의 C0 런은 같은 초기 가중치·
  같은 환경 RNG·같은 eval 에피소드 5개(`train.py`의 `evaluate()`에서 확인: eval 리셋 시드가
  `cfg.seed + 10000 + ep`라 조건이 달라도 `cfg.seed`가 같으면 매 체크포인트 정확히 같은 5개 시나리오를 되풀이
  한다)에서 갈라진 쌍이다. 조건별로 독립적인 mean±std 구간을 따로 구해 겹침을 보는 것보다, 시드마다
  `Δ(seed) = coverage(조건, seed) − coverage(C0, seed)`를 먼저 구하고 그 Δ들의 mean±std를 보는 쪽이 짝지은
  변동을 상쇄해 훨씬 정밀하다 — 6절에서 이 방식으로 다시 정의한다.
- **승격 조건**: `mean(Δcoverage) > 0`이고 `[mean(Δ) − std(Δ), mean(Δ) + std(Δ)]` 구간이 0을 포함하지 않을 때만
  승격 후보로 본다(방향까지 명시 — 원래 "겹치지 않으면 승격"은 방향을 안 봐서 더 나빠진 조건도 통과할 수
  있었다). 후보가 여럿이면 `mean(Δcoverage)`가 가장 큰 조건 1개만 승격한다.
- 승격 조건이 없으면(모든 조건의 구간이 0을 포함) — **"이 캠페인의 예산 안에서는 차이를 구분하지 못했다"로
  기록하고 Phase 2를 생략한다.** 이는 "조건들이 동등하다"는 과학적 결론이 아니라 자원 배분상의 정지 규칙이다
  (n=3 스크리닝은 애초에 차이를 확정하기보다 후보를 거르기 위한 것 — 5절/6절의 모순을 없애기 위해 이 구분을
  명시한다). 결과를 보고할 때도 이 구분을 그대로 전달한다.
- 승격 시: `{C0, 승격조건}` × **완전히 새로운 5 seed** `{101,103,107,109,113}` × `total_updates=1200`(2000이
  아님 — 1절 표에서 update 1200~2000 구간이 66.2~67.1 사이 노이즈 수준 변동만 보여 마지막 800개 업데이트가
  결론을 바꾸지 않는다; 8절 참고). **스크리닝에 쓴 7/13/29를 confirm에 재사용하지 않는다** — 그 시드들은
  이미 승격 여부를 정하는 데 쓰였으므로 같은 시드로 다시 "확인"하면 승격 결정에 쓰인 증거를 스스로 재확인하는
  순환 논증(선택 편향)이 된다(검토 지적 — 이 랩이 이미 겪은 "사후 문턱 재정의류" 편향과 같은 계열의 위험).
- C0b(통제군)는 Phase 1 스크리닝 결과만으로 MAPF 논문 경고([REPORT_RESEARCH_POSITIONING.md](REPORT_RESEARCH_POSITIONING.md)
  §3-3, arXiv:2509.22130 — "팀 전원 완료 시 +20 보너스 추가 후 성능 악화") 방향성 판단에 충분하다고 보고
  기본적으로 confirm에서 제외한다. 단, 스크리닝에서 C0b의 Δcoverage 구간이 0을 포함하면(판정 불가) confirm에
  포함한다 — 이 경우 8절의 예산이 늘어난다.

## 6. 비교 방법 (시드별 짝지은 차이의 mean ± std)

- **1차 지표(승격 판단용)**: eval coverage **와** eval steps(§5의 조작-가능성 정정에 따라 둘을 함께 본다).
  confirm(1200 업데이트) 기준 마지막 5개 eval 체크포인트(update 1100, 1125, 1150, 1175, 1200)의 평균을 그
  시드의 대표값으로 삼는다. 스크리닝(400 업데이트)은 마지막 2개 체크포인트(update 375, 400)로 같은 절차를
  쓴다.
- **비교 절차(paired)**: 조건마다, 그리고 시드마다 위 대표값을 구한 뒤 `Δcoverage(seed)`와 `Δsteps(seed)`를
  각각 계산한다(조건 대표값 − C0 대표값, 같은 시드끼리). 조건의 성과는 `mean(Δ) ± std(Δ)`(시드에 대한
  평균·표준편차, ddof=1)로 보고한다 — **이 `std`는 포멀한 신뢰구간이 아니라 소표본(n=3~5) 스크리닝용 서술
  통계일 뿐이며, 문서·보고서 어디에서도 "95% 신뢰구간"처럼 통계적 보증이 있는 것처럼 표현하지 않는다**(검토
  지적). 5절의 승격 기준이 `Δcoverage`를 1차로, `Δsteps`를 제약 조건으로 쓴다.
- **2차 지표(진단용, 승격 판단에는 안 씀)**: eval reward(보상 함수 자체가 조건마다 달라 절대값은 비교 불가 —
  "학습이 발산하지 않았는지"만 확인), `invalid_goals`, `collisions`.
- **n=3~5의 한계와 "판정 불가"의 정확한 의미**: 포멀한 유의성 검정(t검정 등)의 p-value는 과신하지 않는다 —
  이 랩이 과거에 반복한 "1-seed 결론", "사후 문턱 재정의" 실수 패턴을 되풀이하지 않기 위한 보수적 기준이다.
  `mean(Δ)±std(Δ)` 구간이 0을 포함하면 "판정 불가(추가 시드 필요)"로 명시하고 임의로 승/패를 가르지 않는다.
  **다만 "판정 불가"를 "조건들이 동등하다"로 오독해서는 안 된다 — 일관되게 나쁜 방향(모든 시드에서 음수인
  Δ)인데 표준편차가 커서 구간이 0을 포함하는 경우는 "이 휴리스틱 기준으로 이미 나쁜 징후가 관측됐다"는 뜻이지
  "구분이 안 됐다"는 뜻이 아니다**(검토 지적) — 보고서는 이 둘을 구분해서 기록한다.
- **confirm 시드의 독립성 한계**: `evaluate()`의 eval 리셋 시드는 `cfg.seed + 10000 + ep`다(`train.py:662`).
  새 confirm 시드 `{101,103,107,109,113}` x eval 에피소드 5개(`ep=0..4`)는 학습 시드는 전부 다르지만,
  **eval 시나리오 자체는 25개 슬롯 중 17개만 서로 다르다**(일부 `seed+10000+ep` 조합이 겹침) — 완전히
  독립적인 25개 시나리오가 아니라는 점을 감안해 결과를 해석한다.
- **C3/C4가 켜는 나머지 3개 스케일링 항목은 success_bonus만큼 테스트되지 않았다**: `tests/test_env_features.py`의
  팀스케일링 테스트(1139~1177행)는 `success_bonus`만 직접 검증한다 — `frontier_utility_coef`/`progress_coef`/
  `social_margin_bonus`의 스케일링 적용 경로는 구현은 존재하지만(`env.py`) 이 세 항목에 대한 전용 회귀
  테스트는 아직 없다. C3/C4 결과를 해석하거나 커밋을 정리할 때 이 격차를 명시한다.
- **이번 캠페인(Phase 1)이 다루지 못한 축**: (a) 에이전트 수를 바꿔가며 팀 총합 보상이 실제로 불변해지는지
  보는 교차-N 검증(7절, 별도 캠페인 — `scripts/compare_episodes.py`는 이제 있지만 팀 합계 집계 기능은 아직
  없다, 위 §7 참고), (b) 로봇별 실제 이동거리 — `train.py`의 `evaluate()`는 `reward/coverage/steps/
  invalid_goals/collisions`만 반환해 여전히 계측하지 않는다(단, `scripts/compare_episodes.py`는
  `agent_travel_cells_approx`로 이 지표를 이미 낸다 — A* 재구성 근사치, `evaluate()`와는 별개 경로), (c) 고장
  상태 축(이번 캠페인은 `fault_preset=none` 고정).

## 7. Phase 2.5 — 교차-N 확인 (재학습 없이 먼저, 재학습은 선택)

목적은 그대로다: 승격된 스케일링 설정이 브레인스토밍 1번의 원래 취지("에이전트가 많아질수록 인색해져야
한다")를 실제로 달성하는지 N=4 대 다른 N으로 비교. 다만 [SPEC_EPISODE_COMPARISON_FRAMEWORK.md](SPEC_EPISODE_COMPARISON_FRAMEWORK.md)
§0이 확인한 사실(`model.py`의 `MARLActorCriticMasked.__init__`은 `num_agents`를 받지 않는 완전 합성곱·파라미터
공유 정책이라 배치 차원(에이전트 수)에 자유롭다 — `model.py`를 다시 읽어 독립적으로 재확인함)
덕분에, **재학습 없이 N=4로 학습한 체크포인트를 그대로 N=16에서 평가만 하는 제로샷 검증이 먼저 가능하다.**
(**정정, 2차 검토**: 이전 초안은 여기서 "`obs_mode="map"` 체크포인트는 맵 크기를 못 바꾼다"고 썼으나
이는 틀렸다 — `model.py`는 완전 합성곱이라 맵 크기 자체는 아키텍처 제약이 아니다. 이 문단이 다루는 것은
**에이전트 수** 축만 바꾸는 것이므로 애초에 맵 크기와는 무관하며, `num_agents=16`으로 바꿔도 `map_tiles`는
그대로 1x1(50x30) 두는 것이 맞다 — 정정 대상은 "맵을 못 바꾼다"는 근거였지, "여기서는 맵을 안 바꾼다"는
설계 자체가 아니다.)

- **Phase 2.5a(권고, 거의 무료)**: Phase 2 승격 체크포인트(및 C0 체크포인트, 비교 기준)를 `num_agents=16`으로
  바꿔 `evaluate()`류 추론만 돌린다(학습 없음 — PPO 갱신 없이 순전파만, 초 단위~분 단위). **[2차 검토,
  중요 정정] "팀 총합이 N과 무관하게 유지되는가"는 coverage/eval reward를 그대로 비교해서는 검증할 수 없다.**
  `evaluate()`(`train.py:678`)는 `mean(rewards)`를 로그하지 `sum(rewards)`가 아니다 — `success_bonus=35`에
  `inv_n`을 적용하면 팀 총합은 N=4든 16이든 35로 같지만, 로그되는 평균값은 8.75 대 2.1875로 다르게 찍힌다.
  게다가 episode reward에는 스케일링 대상이 아닌 항(`env.py:754-801`의 나머지 항)도 섞여 있고 궤적 자체도
  달라진다 — 유사한 총 reward가 나와도 불변성의 증거가 아니고, 다른 reward가 나와도 반증이 아니다. 이 검증을
  실제로 하려면 **스케일링 대상 항(예: `success_bonus`)의 팀 합계를 별도로 집계**하고, N=4/16 각각에서 그
  합계가 비슷한지를 직접 비교해야 한다(에이전트별 평균이나 episode reward 총합이 아니라). 또한 이 불변성은
  "장애 없음" 전제에서 유도된 것이다 — `env.py:803`이 스텝 시작 시 이미 실패한 에이전트의 보상 슬롯을 0으로
  지우는데, 스케일링 나눗셈은 여전히 설정된 N으로 하므로, 장애가 섞이면 같은 불변성이 그대로 성립하지 않는다
  (고장 상태 축은 이번 캠페인 범위 밖이지만, Stage 2/C와 결합할 때 재확인이 필요하다). coverage는 "N=16에서
  처음부터 학습했을 때도 똑같이 잘 수렴하는지(학습 가능성)"를 보는 별개의 질문으로만 쓴다 — 이것도 원래
  검증하지 못하는 것으로 명시돼 있었다. **`scripts/compare_episodes.py`는 2026-09-29에 구현·검증됐고, 같은
  날 위에서 요구한 "스케일링 대상 항의 팀 합계 직접 집계" 기능도 추가했다**(`env.py`의 `track_scaling_terms`
  옵트인 계측 + `episodes.jsonl`/`summary.json`의 `scaling_term_sums`/`scaling_term_sums_per_step`, §9
  체크리스트 11번). 아래는 그 기능으로 실제 체크포인트에 돌린 진단 결과다.

### 7.1 Phase 2.5a 진단 실행 결과 (2026-09-29, C3_seed7 체크포인트, `--no-cuda`, GPU 미사용)

`checkpoints/campaign/C3_seed7_9e38ff8/best_masked_ippo_frontier.pth`(inv_n 스케일링, 4항 전부 적용)를
N=4(학습 크기)와 N=16(제로샷)에서 각 3시드(`--fault-presets none --map-tiles 1x1`)로 돌렸고, 비교 기준으로
같은 절차를 `C0_seed7`(스케일링 없음, `team_scaling_mode="none"`) 체크포인트에도 돌렸다.

| 항목 | 정규화 | C0(스케일링 없음) N=4→16 | C3(inv_n 4항) N=4→16 |
|---|---|---:|---:|
| `success_bonus` | 에피소드 총합 | 140.0 → 560.0 (정확히 N에 비례, std=0) | **35.0 → 35.0 (정확히 불변)** |
| `frontier_utility_coef` | 스텝당 | 0.493 → 1.779 (약 3.6배) | 0.1324 → 0.1306 (약 1% 차이) |
| `progress_coef` | 스텝당 | 0.396 → 1.522 (약 3.8배) | 0.0998 → 0.0923 (약 8% 차이) |
| `social_margin_bonus` | 스텝당 | 0.012 → 0.108 (노이즈 큼) | 0.00354 → 0.00473 (절대값이 작아 노이즈 지배적) |

(원자료: `results/compare_episodes/phase25a_C0_seed7_diag/`, `results/compare_episodes/phase25a_C3_seed7_diag/`.
`agents=4`에서 `steps` 평균은 C0 17.3, C3 22.3; `agents=16`에서는 C0 10.3, C3 8.7 — 아래 정규화 선택이
왜 항목마다 다른지의 근거.)

**정규화는 항목의 성격에 따라 다르게 골라야 한다** — 이번에 직접 확인한 함정이다:
- **`success_bonus`는 에피소드당 한 번만 터지는 항이라, 옳은 비교 단위는 "에피소드 총합"이다.** 이
  기준으로는 정확히 불변(35.0=35.0, N과 무관) — `inv_n` 나눗셈과 "활성 에이전트 전원에게 동일하게 더해짐"이
  정확히 상쇄된다는 이론적 기대와 일치한다.
- **`frontier_utility_coef`/`progress_coef`는 매 스텝 누적되는 항이라, "에피소드 총합"으로 비교하면 안 된다.**
  coverage 목표 도달까지 걸리는 스텝 수 자체가 에이전트 수에 따라 크게 줄어들기 때문에(이 진단에서
  N=4→16으로 스텝이 절반 아래로 줄었다), 에피소드 총합만 보면 "불변성이 깨졌다"는 착시가 생긴다 — 실제로
  최초 진단(정규화 전)에서 이 착시를 직접 봤다(N=4 2.95 대 N=16 1.13, 약 2.6배 차이로 보였으나 스텝당으로
  나누자 1~8% 차이로 좁혀짐). **"스텝당" 정규화가 이 두 항에는 맞는 비교 단위다.**
- C0(스케일링 없음) 대조군은 스텝당 정규화로도 N=4→16에서 약 3.6~3.8배 커진다 — "에이전트가 많아질수록
  인색해져야 한다"는 원래 취지를 스케일링 없이는 달성하지 못한다는 것을 이 진단이 직접 확인했다(기대한
  방향의 대조 결과).

**이 결과를 승격 근거로 쓰지 않는다 — 다음 이유로 시사적(suggestive)일 뿐 결론이 아니다**: (1) 체크포인트
1개(seed 7)·3평가시드뿐이라 Stage 1a Phase 1과 같은 표본 크기 문제가 그대로 있다, (2)
`social_margin_bonus`는 절대 크기가 너무 작아(0.003~0.005) 이 표본으로는 노이즈와 신호를 구분할 수 없다,
(3) 이 진단은 §6의 승격 절차(paired Δ, ddof=1)를 거치지 않은 별도 스크립트 출력이라 같은 엄격도로
검증되지 않았다, (4) `success_bonus`가 정확히 불변이라는 결과 자체는 나눗셈 산수의 직접적 귀결이라
"검증됐다"기보다 "설계대로 작동함을 확인했다"에 가깝다 — 반증 가능성이 낮은 테스트다. **[2026-09-29 갱신]**
Phase 1 승격 판단은 §9 체크리스트 7번대로 이미 C3 승격으로 확정했다 — 이 §7.1 진단은 그 결정의
근거가 아니라, 승격된 조건이 실제로 로봇 수를 바꿔도 잘 작동하는지 보는 별개의(Phase 2.5a) 사전 점검이다.

- **Phase 2.5b(선택, 비용 큼): N=16에서 처음부터 재학습.** 학습 가능성까지 확인하려면 필요하지만, N=16
  학습의 업데이트당 wall-clock은 **실측치가 없다**. [REPORT_SCALE_BENCHMARK.md](REPORT_SCALE_BENCHMARK.md)의
  `env.step()`만의 처리량으로 거칠게 추정하면 grid/map 4대→16대가 491→220 step/s(약 2.2배 느림)이지만, 이는
  ①구 250x150 지도 기준(현재 246x146과 다름, 다만 map_tiles=1x1인 4대 설정 자체는 지도 크기 변경의 영향
  밖), ②`env.step()`만 잰 값이라 PPO 갱신(배치 크기 = rollout_steps×N이 4배)의 순전파·역전파 비용 증가는
  포함하지 않는다 — 실제 업데이트당 시간은 이 2.2배보다 클 수 있다. **추정치이지 측정치가 아니다.** 실행 전
  반드시 50~100업데이트 타이밍 보정런으로 실측 s/update를 구한 뒤 이 단계의 예산을 다시 계산한다.
- 2.5a는 비용이 거의 없으므로 여유가 되면 8절 예산에 추가해도 좋지만(수 분~수십 분 수준), 2.5b는 별도
  캠페인으로 분리하고 8절의 예산(11.1시간)에는 포함하지 않는다.

## 8. 총 예상 wall-clock과 축소안

단일 GPU 순차 실행 기준(2.0772초/업데이트, 1절 실측):

| 단계 | 조건 수 | 시드 | 업데이트 | 런 수 | 시간 |
|---|---:|---:|---:|---:|---:|
| Phase 1 | 6 | 3 | 400 | 18 | 6×3×400×2.0772s = 14,956s ≈ **4.15시간** |
| Phase 2 | 2(C0+승격1) | 5 | 1200 | 10 | 2×5×1200×2.0772s = 24,926s ≈ **6.92시간** |
| **합계** | | | | **28런** | **≈ 11.1시간** |

**독립 검토가 이 절의 산수를 다시 계산해 오류를 잡았다** — 원안(Phase 2를 2000 업데이트 그대로
5seed×2config로 돌리면 2×5×2000×2.0772s=41,544s≈**11.54시간**, Phase 1 4.15시간을 더하면 **≈15.69시간**)
대비 **약 29%(1-11.08/15.69) 축소**다. 초안에 있던 "17.3시간/21.5시간/48%"는 Phase 2 원안을 3-config
(C0+통제군+승격1)로 잘못 계산한 값이 남아 있던 산수 오류였다(2-config 대비만 8절 표와 일치) — Phase 2만 놓고
보면 40% 절감(1200/2000)은 원래 맞다.

**C0b가 스크리닝에서 판정 불가로 나와 confirm에 포함되는 경우**(5절): 3-config(C0+C0b+승격1) × 5 seed ×
1200 업데이트 = 15런 = 3×5×1200×2.0772s = 37,390s ≈ **10.39시간**, Phase 1과 합쳐 **≈14.54시간**.

추가로 줄여야 하면:

- (a) Phase 1에서 토론 후보 조건(C3/C4)을 1차 스크리닝에서 빼고, C1/C2 중 승격된 스케일링 함수에 한해서만
  "토론 후보 포함 여부"를 2차로 추가 테스트(조건 6개→4개, Phase 1을 4.15→2.77시간으로 축소).
- (b) Phase 1 시드 3→2 — **비권고**: mean±std 신뢰도가 급격히 떨어지고 이 랩이 이미 겪은 1-seed류 실수와
  같은 방향의 위험.
- (c) ~~GPU 2개 이상 병렬화~~ — **독립 검토로 안전하지 않음이 확인됨**: `train.py`는 `--run-name`과
  무관하게 항상 고정 경로 `checkpoints/{best,last}_masked_ippo_frontier.pth`에 저장한다(`train.py:821-825`,
  3절의 "알려진 사고"와 같은 근본 원인). 같은 머신에서 두 런을 동시에 돌리면 서로의 체크포인트를 덮어써
  두 런 다 `evaluate()`가 저장하는 "best" 가중치가 오염된다. `--run-name`은 `runs/`와 `logs/`만 분리하지
  `checkpoints/`는 분리하지 않는다. 병렬화하려면 (i) `train.py`에 체크포인트 출력 경로를 받는 플래그를
  먼저 추가하거나, (ii) 저장소를 런마다 별도 워킹 디렉터리(예: `git worktree`)로 복제해 완전히 격리해야
  한다 — 둘 다 이 문서의 범위 밖이라, **이번 캠페인은 단일 GPU 순차 실행을 기본 가정으로 둔다.**

## 9. 실행 체크리스트

1. [x] 소스 스냅샷 고정 — team_scaling은 커밋 `e8c152f`로 이미 커밋됐고, Phase 1은 깨끗한 커밋 `9e38ff8`
   기준으로 실행했다(§4 정정).
2. [x] 런별 불변 체크포인트 보존 절차 — `scripts/run_campaign.py`로 구현, 실제 18런+파일럿에 적용,
   해시 검증까지 확인됨. 독립 검토로 발견된 구멍(eval 없이 끝난 런이 이전 런의 체크포인트를 훔쳐가는
   경우, 같은 run_name 재사용 시 덮어쓰기) 2건은 2026-09-29에 추가로 막았다.
3. [x] v2 프리셋 파일럿 1회(seed 7, C0, 400 업데이트) 실행 완료 — reward/coverage는 update 150 이후
   안정, steps는 update 400에도 미수렴(§4 정정에 기록).
4. [x] 매 런마다 `backup_checkpoints()` 호출 확인 — `run_campaign.py`가 2번 절차와 함께 자동 수행.
5. [x] Phase 1: 18런 순차 실행 완료, 결과 집계는 §4.1.
6. [x] §6 절차(paired Δcoverage, Δsteps 제약)로 승격 조건 재계산 완료(§4.1 정정판) — **기계적으로는
   5개 조건 전부가 승격 조건을 만족**하지만, 효과 크기가 로그 정밀도 수준이고 전 조건이 같은 방향인 점 등
   때문에 승격을 보류했다. "판정 불가"도 "조건이 동등하다"도 아닌 제3의
   결론("기계적 신호는 있으나 신뢰하지 않음")이 나왔다는 점을 §4.1에 그대로 기록했다.
7. [~] **2026-09-29 결정: 승격 확정.** §5의 사전등록 기계적 규칙(전 조건이 승격 조건을 만족하면
   `mean(Δcoverage)`가 가장 큰 조건 1개만 승격)을 그대로 적용해 **C3**(inv_n × 확정+토론 후보 4개 전부,
   `{"team_scaling_mode":"inv_n","team_scaling_terms":["success_bonus","frontier_utility_coef","progress_coef","social_margin_bonus"]}`,
   mean(Δcoverage)=+0.0057)를 승격했다 — §4.1이 적어둔 "기계적 신호는 있으나 신뢰하지 않음"이라는 유보는
   증거의 강도에 대한 것이었지 이 규칙 자체에 대한 것이 아니었으므로, 승격을 결정한 이상 규칙이 정한 조건을
   그대로 따른다. Phase 2 착수 전 1200-update 파일럿(seed 7, C3 조건,
   `docs/large_scale/campaign_stage2_pilot_grid.json`, run_name `C3_seed7_pilot1200`)이 필요 — **2026-09-29
   추가 결정: 백그라운드 셸이 아니라 `notebooks/01_train_2d_ippo.ipynb` 14절에서 직접 실행하며
   로그를 보기로 함.** 이를 위해 `scripts/run_campaign.py`에 `run_one(..., stream=True)`(노트북 실시간
   스트리밍)·`run_grid()`(여러 런을 순회, `skip_existing`으로 중단 후 재실행 지원)를 추가하고
   `scripts/nb_utils.py`에 `start_training()`(12절의 단일 런도 같은 방식으로 한 줄 호출 + 주석 처리 가능하게
   리팩터링)을 추가했다 — 이전에 백그라운드로 시도했던 파일럿 실행은 이 결정에 따라 중단했다(체크포인트
   백업은 안전하게 보존됨). 아직 파일럿 자체는 실행 전. `results/campaign_stage2_pilot/campaign_manifest.jsonl`에
   기록될 예정.
8. [ ] Phase 2: 2configs(C0, C3) × 새 5seed(101,103,107,109,113) × 1200업데이트 = 10런,
   `docs/large_scale/campaign_stage2_confirm_grid.json` 준비 완료 — `notebooks/01_train_2d_ippo.ipynb` 14절의
   `GRID_PATH`를 이 파일로 바꿔 실행한다. 7번 파일럿이 스케줄 이상 없음을 확인하면 착수(예상 약 6.92시간,
   공유 GPU면 더 걸릴 수 있음, 8절 참고).
9. [ ] 결과를 `docs/large_scale/REPORT_*.md`로 정리(이 문서 범위 밖, 별도 산출물).
10. [x] Stage 1b는 P0("탐색 보상 축소"로 결정)부터 P1~P4 구현까지 2026-09-29에 전부 완료했다
    (§3). 이 항목의 예전 문구("P0부터 재질문")는 그 결정이 나기 전에 쓰인 것이라 지웠다.
11. [x] `scripts/compare_episodes.py`의 팀 총합(스케일링 대상 항) 직접 집계 기능을 2026-09-29에 추가했다
    — `env.py`에 `track_scaling_terms`(기본 `False`, 기본 경로 바이트 단위 무변화) 옵트인 계측을 넣어
    `info["scaling_term_sums"]`로 4개 스케일링 대상 항(`success_bonus`/`frontier_utility_coef`/
    `progress_coef`/`social_margin_bonus`)의 이미 스케일 적용된 팀 합을 스텝마다 보고하고,
    `compare_episodes.py`가 이를 에피소드 누적(`scaling_term_sums`)과 스텝당 정규화
    (`scaling_term_sums_per_step`) 두 형태로 `episodes.jsonl`/`summary.json`/`summary.csv`에 기록한다.
    **Phase 2.5a 진단 실행 결과(C3_seed7 체크포인트, N=4 vs N=16, `--no-cuda`, 3시드, GPU 불필요)는 §7에
    기록했다.** 단, "제대로 하려면 먼저 필요하다"던 기능은 이걸로 완성됐지만, 그 진단 결과 자체가
    Phase 2.5a를 "통과"시켰다는 뜻은 아니다 — §7의 해석 한계(정규화 선택에 따라 결론이 갈림, 3시드,
    체크포인트 1개)를 반드시 같이 읽는다.

## 10. 근거 문서

- [SPEC_REWARD_AGENT_COUNT_SCALING.md](SPEC_REWARD_AGENT_COUNT_SCALING.md) — team_scaling 설계 원본
- [SPEC_EPISODE_COMPARISON_FRAMEWORK.md](SPEC_EPISODE_COMPARISON_FRAMEWORK.md) — 다축 비교 프레임워크(Stage 2, 구현·검증 완료), 7절의 제로샷 교차-N 근거(`model.py`)
- [REPORT_RESEARCH_POSITIONING.md](REPORT_RESEARCH_POSITIONING.md) §3 — success_bonus 위험 신호(MAPF 논문)
- [REPORT_RELATED_WORK_COOPERATION_CREDIT.md](REPORT_RELATED_WORK_COOPERATION_CREDIT.md) — RELAY 보너스 방향의 문헌 근거
- [REPORT_SCALE_BENCHMARK.md](REPORT_SCALE_BENCHMARK.md) — N별 처리량(구 지도 기준, 7절의 거친 추정에만 사용)
- `runs/masked_ippo_frontier_20260922_115326/{config.json,metrics.csv,train.log}` — 1절의 실측 근거 원본
- `train.py`, `scripts/nb_settings.py`, `env.py`, `sim2d/relay_policy.py` — 2·3절의 코드 확인 원본

## 11. 독립 검토 반영 기록

이 초안은 발행 전 독립 검토를
한 차례 거쳤다. 감사는 이 문서를 신뢰하지 않고 `env.py`/`train.py`/`sim2d/presets.py`/`sim2d/relay_policy.py`/
`runs/.../train.log`/`metrics.csv`를 직접 다시 읽어 감사 요청 항목 8개(RELAY 공백, team_scaling 무동작 범위,
legacy/v2 계수, evaluate() 거리 미계측, wall-clock 재계산, `--reward-json` 유효성, ideal/mesh 퇴화, 설계 전반
판단)를 재검증하고, 감사 자신의 별도 "추가 발견" 항목으로 이 문서가 스스로 지적하지 못한 결함을 더 찾아냈다.
아래는 감사가 찾은 것과 이 문서에 반영된 결과의 대응표다(요약만
기록한다).

| 감사 지적 | 반영 |
|---|---|
| 1~4번(RELAY 공백, team_scaling 무동작 범위, legacy/v2 계수, evaluate() 거리 미계측) | **CONFIRMED/PARTIALLY-CORRECT** — 원 서술이 대체로 맞았음을 확인, 2절에 "무동작은 계산 얘기지 검증까지 건너뛰는 게 아니다" 한 문장만 보강 |
| 5번: Phase 2 원안 대비 절감률 "48%"가 산수 오류(3-config 값이 섞여 들어감) | 8절 수치를 29%(2-config 기준, 15.69h→11.08h)로 정정, C0b 포함 시나리오(14.54h)를 새로 추가 |
| 7번: `comm_preset="ideal"`에서 릴레이 1대 수렴이 "가능성이 높다"가 아니라 결정론적 | 3절 P4를 "결정론적으로 그렇다"로 정정 |
| 8-a: eval reward로 승격 조건을 고르면 success_bonus 크기 차이 자체가 순위를 좌우(조건마다 승격 잣대가 다름) | 5·6절 전면 재작성 — 1차 지표를 eval coverage로 교체, reward는 진단용으로 강등 |
| 8-b: `total_updates`가 lr/entropy 스케줄 자체를 바꾸므로 400업데이트 런은 2000업데이트 런의 앞부분이 아님, steps 지표는 update 400 이후에도 계속 개선 | 4절에 스케줄 결합 설명과 파일럿을 "필수"로 격상, steps 잔여개선 caveat 추가 |
| 8-c: 5절(승격 없음=차이 없음)과 6절(겹치면 판정 불가)이 서로 모순 | 5절에서 "승격 없음"을 과학적 결론이 아니라 예산상 정지 규칙으로 재정의해 모순 해소 |
| 8-d: eval 시드가 조건마다 동일(같은 5개 시나리오 반복)한데 독립집단 mean±std로 비교해 짝지은 정보를 버림, confirm이 스크리닝 시드를 재사용해 선택 편향 위험 | 6절을 시드별 짝지은 차이(Δcoverage) 방식으로 전면 교체, 5절에서 confirm 시드를 전부 새 시드(101,103,107,109,113)로 교체 |
| 8-e(P0급): RELAY 라벨이 통신·이동·관측을 전혀 게이팅하지 않아 "역할 수행의 대가"가 없음 — Stage 1b가 라벨에만 보너스를 주는 꼴이 될 위험 | 3절에 P0(재결정 필요 항목)로 신설 |
| 8-f: `--run-name`이 `checkpoints/{best,last}_masked_ippo_frontier.pth`를 분리하지 않아 병렬 실행 시 체크포인트 충돌(3절의 알려진 사고와 같은 근본 원인) | 8절 (c)의 "GPU 병렬화" 제안을 철회하고 위험 설명으로 교체, 단일 GPU 순차 실행을 기본 가정으로 명시 |

감사가 다루지 않은 부분(문서 구조·표현, 0·1·3·7·9·10·11절의 서술 자체)은 이번 정정에 포함하지 않았다.

**후속 2차 감사(2026-09-28)**: 이
문서 + 나머지 4단계 전체를 대상으로 한 **교차-단계(cross-stage) 통합 감사**를 진행했다(감사에서
`env.py`/`train.py`/`sim2d/relay_policy.py`/`SPEC_REWARD_AGENT_COUNT_SCALING.md` 등을 직접 재확인). 이번에
새로 찾아 위 절들에 반영한 것: (1) coverage 단독 승격이 조기 종료 때문에 조작 가능함(5절, 실측
update 1425 vs 2000 사례로 확인) — steps를 제약 조건으로 추가, (2) Phase 2.5a의 "팀 총합 불변" 검증이
`evaluate()`의 `mean(rewards)` 로그로는 성립하지 않음(7절) — 스케일링 대상 항의 팀 합계를 별도 집계하도록
수정, (3) **순차 실행이 체크포인트 유실을 막지 못함**(0절, 28개 런이 전부 같은 경로를 씀) — 런별 불변
보존 절차를 신설, (4) 2·3단계 문서가 공유하던 "obs_mode=map은 맵 크기를 못 바꾼다"는 전제가 틀렸음(7절
정정 — `SPEC_EPISODE_COMPARISON_FRAMEWORK.md` 쪽에도 동일 정정 반영), (5) confirm 시드의 eval 시나리오가
완전히 독립적이지 않음(25슬롯 중 17개만 고유, 6절), (6) 1200-update confirm 런에도 같은 스케줄-결합
문제가 적용됨(4절) — 별도 파일럿을 필수 항목으로 추가, (7) 미커밋 상태의 워킹트리를 캠페인이 그대로
가정하고 있어 소스 스냅샷 고정이 필요함(4절). 감사가 `train.py`의 `make_env()`가 `relay_policy`를 넘기지
않는다는 3절의 핵심 주장, team_scaling 구현이 이 문서 서술과 일치한다는 점, 8절의 산수 자체는 다시 계산해도
맞다는 점은 전부 **재확인(CONFIRMED)**했다.
