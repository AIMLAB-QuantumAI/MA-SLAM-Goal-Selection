# 에이전트 수에 따른 보상 스케일링 설계

이 문서는 학습 설계 브레인스토밍 5개 포인트 중 1번("에이전트가 많아질수록 각 개별 에이전트에게 주어지는 보상은 더욱 인색해져야한다: 에이전트가 많아질수록 많은 영역을 커버하기 당연히 쉬워지기 때문")을 구현으로 옮긴 기술 설계 명세다. 근거 문헌은 [REPORT_RELATED_WORK_REWARD_DESIGN.md](REPORT_RELATED_WORK_REWARD_DESIGN.md), 코드 근거는 독립 검토(사전 결론을 전혀 보지 않은 상태에서 `env.py`만 다시 읽고 도출)로 확인했다.

## 1. 배경

에이전트 수 N이 늘어나면 동일한 커버리지 목표를 달성하기가 구조적으로 쉬워진다(맵을 나눠서 병렬로 훑을 수 있으므로). 그런데 `RewardConfig`의 여러 항은 "팀 전체가 이번 스텝/에피소드에 받는 보상 총합"이 N과 무관하게 고정되는 항과, N에 비례해 그대로 불어나는 항이 섞여 있다. 후자는 난이도가 쉬워진 만큼 보상도 자동으로 커지는 셈이라, 브레인스토밍 1번이 지적한 문제 그 자체다.

기존 코드에 이미 이 문제를 인식하고 대응한 선례가 하나 있다 — `team_delta_free_coef`는 `rewards += coef * delta_free / n`으로 이미 `n`으로 나눠 배분한다(`env.py`, `step()`). 이 설계는 [REPORT_RELATED_WORK_REWARD_DESIGN.md](REPORT_RELATED_WORK_REWARD_DESIGN.md) §2가 확인한 Hierarchical RL for Swarm(arXiv:2406.07877v2)의 `rallo,2 = 1/I · E([xf])`(Eq. 9, 팀 배정 보상을 에이전트 수 I로 정규화)와 정확히 같은 패턴이고, 그 논문이 실제로 쓰는 정당한 설계임을 뒷받침한다. 다만 같은 논문은 **부분 정규화의 위험**도 스스로 보고한다: 항 하나(`rallo,2`)만 정규화하고 나머지(`rpath` 합, `rcapt`)는 그대로 둔 탓에, "보상이 에이전트 수와 관련되어 문제 규모가 커질수록 episode return이 점점 감소(악화)한다"고 인정하면서도(§V-B) Table II/III에서는 여전히 규모가 커질수록 return 절댓값이 계속 커지는 모습이 남는다(V10→V15→V20에서 -1177→-2093→-3071). 이 저장소가 `team_delta_free_coef` 하나만 정규화하고 다른 항(특히 `success_bonus`)을 그대로 둔 것도 같은 함정이라는 게 이번 설계의 출발점이다.

## 2. 코드의 실제 상태 (독립 감사 결과)

`_apply_discovery`(env.py, 셀 하나를 동시에 `c`명이 발견하면 `weight/c`씩 나눠 지급)와 `team_delta_free_coef`의 `/n` 분배 두 메커니즘이 이미 팀 총합을 N과 무관하게 고정한다. 그 외 모든 항은 개별 에이전트에 나눗셈 없이 그대로 더해진다 — 이름만으로는 구분이 안 되므로(`individual_discovery_coef`는 이름과 달리 팀 불변, `success_bonus`는 이름과 달리 N배로 불어남) 코드를 직접 추적해 확인했다.

| 분류 | 항목 | 근거 |
|---|---|---|
| **이미 안전(팀 총합이 N과 무관)** | `free_cell_reward`, `obstacle_cell_reward`, `individual_discovery_coef` | `_apply_discovery`의 `weight/c`·`1/c` 분할 — 셀 하나당 지급 총액이 `weight`(또는 1) 고정, 발견한 인원 수와 무관 |
| | `team_delta_free_coef` | 코드에 이미 `/n` 있음 — `n × (coef·delta_free/n) = coef·delta_free`로 상쇄 |
| **확정 보정 후보** | `success_bonus` | `terminated`일 때 **모든 N개 슬롯에 그대로 브로드캐스트**(`env.py` `step()`), `team_delta_free_coef`와 같은 "팀 단위 마일스톤" 성격인데 정작 `/n`이 빠져 팀 총합이 N배가 됨. 이름("보너스" 단수)과 실제 동작(전원 브로드캐스트)이 가장 크게 어긋나는 항 |
| **토론 후보(옵트인, 기본 비활성)** | `frontier_utility_coef`, `progress_coef`, `social_margin_bonus` | 나눗셈 없는 개별 항이라 N에 비례해서 커지는 건 맞지만, N이 늘수록 에이전트별 실제 의사결정 횟수 자체가 늘어나는 것도 사실이라 "버그"로 단정하기 어려움 |
| **대상 아님(벌점류)** | `step_penalty`, `invalid_goal_penalty`, `no_progress_penalty`, `revisit_penalty`, `travel_cost`, `path_length_coef`, `collision_penalty`, `collision_wall_penalty`, `collision_agent_penalty`, `proximity_penalty_near/close` | 음수(비용) 항을 N으로 나눠 약화시키면 팀이 커질수록 개별 실수가 싸지는 반대 방향 효과가 나므로 스케일링 대상에서 제외 |
| **미확인** | `shutdown_penalty` | 지급 자체는 개별(나눗셈 없음)이지만, 셧다운 "발생 빈도"가 N에 비례하는지는 `FaultInjector`(이 문서 범위 밖) 확인이 필요. 우선순위 낮음, 이번 구현 대상 아님 |

**초기 분석에서 정정한 부분**: `path_length_coef`도 한때 스케일링 후보로 검토했으나, 이는 음수 벌점이라 위 "대상 아님" 분류가 맞다. "N이 늘수록 인색해져야 한다"는 브레인스토밍 취지는 과도하게 관대해지는 **양의 보상**을 겨냥한 것이지, 개별 행동에 대한 벌점을 N으로 나눠 약화시키는 것이 아니다.

## 3. 제안 설계: `RewardConfig` 옵트인 필드

```python
team_scaling_mode: str = "none"       # "none" | "inv_n" | "inv_sqrt_n"
team_scaling_terms: Tuple[str, ...] = ("success_bonus",)  # TEAM_SCALING_ELIGIBLE_TERMS의 부분집합
```

- `team_scaling_mode="none"`(기본값)일 때는 계수에 곱하는 배율이 항상 1.0이므로, `team_scaling_terms`에 무엇이 들어있든 완전히 무동작이다 — **기본 인자 경로는 바이트 단위로 이전과 같다**(`tests/test_env_legacy_equivalence.py` 23/23 재확인함).
- `TEAM_SCALING_ELIGIBLE_TERMS = {"success_bonus", "frontier_utility_coef", "progress_coef", "social_margin_bonus"}` — 위 표의 "확정 후보"와 "토론 후보"만 대상이다. 벌점류나 이미 팀 불변인 항을 이 튜플에 넣으면 `RewardConfig.__post_init__`이 `ValueError`를 던진다. `team_scaling_mode`에 `"none"`/`"inv_n"`/`"inv_sqrt_n"` 외의 값을 줘도 같은 자리에서 즉시 검증한다.
- 기본 `team_scaling_terms`가 `("success_bonus",)`인 이유: 표의 "확정 후보"만 켜져 있으면 사용자가 `team_scaling_mode`만 바꿔도(항목을 따로 지정하지 않아도) 가장 근거가 뚜렷한 항이 먼저 스케일링된다. "토론 후보" 세 항은 명시적으로 튜플에 추가해야 켜진다.

## 4. 구현 위치 (`env.py`, `step()`)

`cfg = self.reward_config` 직후 스케일 배율을 한 번 계산한다(`_team_scale = 1.0`/`1/n`/`1/sqrt(n)`, `math.sqrt`는 이미 임포트돼 있음). 그리고 지역 함수 `_team_scaled(coef, term)`이 `term`이 `cfg.team_scaling_terms`에 있을 때만 `coef * _team_scale`을 돌려준다. 4개 지점에서 이 함수를 거쳐 계수를 쓴다:

1. `frontier_utility_coef` — `moving_path` 에이전트의 정보이득 보상.
2. `progress_coef` — `out.path_progress` 기반 보상.
3. `social_margin_bonus` — `_kernels.social_margin_bonus(...)` 호출에 스케일된 값을 넘김.
4. `success_bonus` — `terminated`일 때 전원에게 더하는 보너스.

## 5. 실험 계획 (ablation)

- **스케일링 함수**: `inv_n`과 `inv_sqrt_n` 둘 다 옵션으로 넣고 비교한다(1/N은 "완전히 팀 불변"으로 강하게 누르고, 1/sqrt(N)은 더 완만하게 누른다 — 에이전트가 아주 많아질 때 개별 유인이 지나치게 옅어지는 것을 막는 절충안).
- **항목 조합**: `("success_bonus",)`만(기본, 확정 후보만) vs `("success_bonus", "frontier_utility_coef", "progress_coef", "social_margin_bonus")`(토론 후보까지 전부).
- **주의할 위험**: [REPORT_RELATED_WORK_REWARD_DESIGN.md](REPORT_RELATED_WORK_REWARD_DESIGN.md) §3(미확인/공백)가 인용한 "Multi-Agent Path Finding via Offline RL and LLM Collaboration" 논문은 팀 전원 완료 시 +20 보너스를 **추가**했더니 오히려 성능이 나빠져 뺐다고 보고한다. 이번 설계는 보너스를 "추가"가 아니라 "축소"하는 것이라 방향은 다르지만, `success_bonus` 스케일링이 항상 안전하다고 가정하지 말고 반드시 학습 결과로 검증한다.

## 6. 검증 계획

- `tests/test_env_legacy_equivalence.py` 23/23 그대로 통과(기본값 `team_scaling_mode="none"` 확인 완료).
- `tests/test_env_features.py`에 추가한 단위 테스트: `test_team_scaling_mode_and_terms_are_validated`(잘못된 mode/term은 생성 시점에 `ValueError`), `test_team_scaling_shrinks_the_opted_in_term_to_a_fixed_team_total`(N=2/6에서 `inv_n`이 `success_bonus` 팀 총합을 계수값 그대로로 고정함을 확인), `test_team_scaling_inv_sqrt_n_divides_by_the_square_root_of_n`(N=4/9, 완전제곱수라 기댓값이 정확히 떨어짐).
- `test_reward_presets_and_defaults`에 `legacy()`/`v2()` 둘 다 `team_scaling_mode="none"`임을 추가로 확인.

## 7. 체크리스트

1. [x] `RewardConfig`에 `team_scaling_mode`/`team_scaling_terms` 필드 + `__post_init__` 검증 추가.
2. [x] `step()`의 4개 지점(`frontier_utility_coef`/`progress_coef`/`social_margin_bonus`/`success_bonus`)에 스케일링 적용.
3. [x] 단위 테스트 4개 추가, 레거시 동등성 테스트 재확인(23/23).
4. [~] 실제 학습 실행으로 `inv_n` vs `inv_sqrt_n` × 항목 조합 ablation — Phase 1 스크리닝(18런, `train.py`/
   `scripts/run_campaign.py`, 비교 프레임워크 없이 직접 실행) 완료, 결과는
   [SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md](SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md) §4.1 —
   효과는 있어 보이나 승격을 확정할 만큼 강하지 않아 보류 상태. 교차-N 검증(§4.1이 언급하는 Phase 2.5a)은
   `scripts/compare_episodes.py`에 팀 합계 집계 기능을 추가한 뒤 2026-09-29에 진단 1회(C3_seed7 체크포인트,
   N=4 vs 16, GPU 불필요) 실행함 — 같은 문서 §7.1. 시사적인 결과(스텝당 정규화 시 `frontier_utility_coef`/
   `progress_coef` 팀 합이 1~8% 차이로 근사 불변, `success_bonus`는 에피소드 총합 기준 정확히 불변)이지만
   체크포인트 1개·3시드뿐이라 결론은 아니다.
5. [x] `shutdown_penalty`의 N-의존성(발생 빈도)을 `FaultInjector` 코드로 확인함(2026-09-29, GPU 불필요한
   코드 추적만으로 결론): `sim2d/faults.py`의 `shutdown_rate`/`actuator_rate`는 필드 주석 그대로 "에이전트당,
   스텝당"(`# per agent and step`) 고정 확률이고, `step_random()`이 `draws = self.rng.random((2, self.num_agents))`로
   매 에이전트에 독립적으로 같은 확률을 적용한다 — `growth`(hazard_growth)는 `step`/`max_steps`에만 좌우되고
   `num_agents`와 무관하다(295~300행). 즉 **에이전트 1명이 이번 스텝에 고장 날 확률 자체는 N과 무관하게
   고정**이지만, N명이 각자 같은 확률로 독립 시행하므로 **팀 전체에서 이번 스텝에 발생하는 기대 고장 건수는
   N에 거의 비례해서 늘어난다**(`max_failed_fraction`의 상한도 `floor(fraction * N)`으로 N에 비례해 같이
   늘어나므로 이 결론을 바꾸지 않는다, 208행). 이 자체가 버그는 아니다 — `shutdown_penalty`는 이미 §2 표의
   "대상 아님(벌점류)" 분류다: 팀이 커질수록 총 벌점도 커지는 것은 "실수 하나의 비용이 싸지면 안 된다"는
   설계 의도와 같은 방향이라, 확정 후보(`success_bonus`)나 토론 후보처럼 스케일링이 필요한 경우가 아니다.
   추가 구현 없이 종결한다.

## 8. 지켜야 할 규칙

- 기본 인자 경로(모든 신규 옵션이 꺼진 상태)는 항상 동결 골든 기록과 바이트 단위로 같아야 한다. 새 기능은 옵트인으로만 동작이 달라진다.
- 문헌은 `archive/papers/`(또는 `thesis/raw/*.txt` 추출본) 원문으로 확인, 원문 확인 없이 수치 인용 금지(미확인이면 미확인 표시).
- 코드 근거(어떤 항이 N-불변/N-비례인지)는 사전 결론을 보지 않은 독립 검토로 재확인했다 — 결과가 이전 분석과 다른 지점(예: `path_length_coef` 제외)은 검토 쪽을 따랐다.
