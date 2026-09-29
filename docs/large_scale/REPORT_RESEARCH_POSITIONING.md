# 연구 차별점과 기여

## 1. 요약

문헌 15편(중복 제외, reward_design 11편·cooperation_credit 9편·fault_tolerance_relay 8편·evaluation_methodology 15편이 겹치며 합쳐 15편)을 대조한 결과, `MA-SLAM-Goal-Selection`이 기존 문헌과 다른 지점은 다음 5가지로 정리된다.

1. **고장 로봇의 이중 인식(장애물이자 동시에 통신 릴레이) — 4개 REPORT 전부에서 전례가 확인되지 않음.** `AgentStatus`(하드웨어 고장 사실)와 `AgentRole`(정책이 배정하는 릴레이 역할)을 분리해, `ACTUATOR_FAILED` 로봇을 경로계획에서는 통과 불가 장애물로, 통신 그래프에서는 릴레이 노드로 동시에 취급하는 설계는 이번에 읽은 15편 어디에도 없다. 가장 가까운 사례들도 "재활용"까지는 가지 않는다 — *Frontier-Based Exploration Using Multiple Robots*(Yamauchi, 1998)는 다른 로봇을 스캔 시점에 일시적 장애물로만 표시할 뿐 릴레이 개념 자체가 없고, *The Surprising Effectiveness of PPO*의 SMAC death masking은 죽은 에이전트를 고정 0벡터로 완전히 "제거"하는 표현이지 릴레이로 "재활용"하지 않으며, *Learning-based Resilient Dynamic Routing for Fault-Tolerant Robust LEO Satellite Networks*는 고장을 "즉시 음의 보상 후 에피소드 종료"로만 처리하고 저자 스스로 복구시간 지표조차 정의하지 않았다고 인정한다. (근거: `reward_design.md` 3절, `cooperation_credit.md` 2절 (7), `fault_tolerance_relay.md` 2·3절, `evaluation_methodology.md` 2.4·3절)

2. **에이전트 수에 따른 보상 스케일링 문제의 명시적 인식과 부분 대응.** 코드 감사(독립 재검증 포함, [SPEC_REWARD_AGENT_COUNT_SCALING.md](SPEC_REWARD_AGENT_COUNT_SCALING.md) 참고) 결과 `free_cell_reward`/`obstacle_cell_reward`/`individual_discovery_coef`는 셀 하나를 동시에 발견한 관측자 수로 신용을 나누는 구조(`_apply_discovery`) 덕분에 이미 팀 총합이 에이전트 수와 무관하고, `team_delta_free_coef`도 코드에 `/n`이 있어 마찬가지다 — 이 네 항목은 애초에 "고정값 항의 합이 자연히 커지는" 문제가 아니었다. 반면 `success_bonus`·`frontier_utility_coef`·`progress_coef`·`social_margin_bonus`는 나눗셈 없이 그대로 더해져 에이전트 수에 비례해 팀 총합이 커진다 — 특히 `success_bonus`는 "보너스" 단수라는 이름과 달리 종료 시 전원에게 브로드캐스트되는 항이라 가장 뚜렷한 사례다. 이 문제에 대응해 `RewardConfig.team_scaling_mode`(`inv_n`/`inv_sqrt_n`)와 `team_scaling_terms` 옵트인 메커니즘을 추가했다(`success_bonus`가 확정 후보, 나머지 세 항은 ablation 대상, 상세는 위 SPEC 문서). 문헌 대부분은 이 문제 자체를 인식하지 못한다 — *UAV Swarm Path Planning*의 셀 방문 보상은 맵 크기로만 나누고 UAV 수로는 전혀 나누지 않으며, *Multi-Agent Path Finding via Offline RL and LLM Collaboration*의 보상도 전부 고정 스칼라다. 문제를 인식한 사실상 유일한 예외인 *Hierarchical Reinforcement Learning for Swarm*조차 global allocation reward 한 항(`rallo,2 = (1/I)·E([xf])`)만 정규화하고 path reward·`rcapt` 등 나머지는 그대로 둬, Table II/III에서 여전히 규모에 따라 episode return이 커지는(-1177→-2093→-3071) 모습을 보인다. (근거: `reward_design.md` 1·2절, `evaluation_methodology.md` 2.2절)

3. **GreedyCDSPolicy — 연결성(CDS)을 목적함수로 삼는 릴레이 배정.** 문헌에서 확인된 유일한 실동작 relay 선택 메커니즘(*Joint Multi-Agent Reinforcement Learning and Message-Passing for Distributed Multi-UAV Network Management using Conflict Graphs*)은 무선 간섭 회피를 위한 최대가중 독립집합(MWIS) 링크 스케줄링이며, 목적함수 자체가 우리의 연결 지배집합(CDS) 기반 릴레이 배정과 다르다(간섭 회피 vs 연결성 보장). CDS 기반 릴레이 배정을 다루거나 비교한 문헌은 `fault_tolerance_relay` 8편, `evaluation_methodology` 15편 어디에도 없다. (근거: `fault_tolerance_relay.md` "인사이트 2"·2절·3절, `evaluation_methodology.md` 2.4절)

4. **고장 상태를 독립 축으로 포함한 다축 비교 평가 프레임워크(설계·구현 완료, `scripts/compare_episodes.py`, 2026-09-29).** `evaluation_methodology` 15편 중 에이전트 수·맵 크기를 축으로 삼은 논문은 여럿 있다(*LaCAM*의 에이전트 수×맵 크기/유형 교차, *UAV Swarm Path Planning*의 25개 실험 그리드 등). 그러나 고장 상태를 독립적인 실험 축으로 넣은 논문은 단 한 편도 없다 — 15편 모두가 이 공백을 공유한다. 현재 `docs/large_scale/REPORT_SCALE_BENCHMARK.md`는 에이전트 수(4~128)별 처리 속도만 측정하므로, 고장 상태×에이전트 수×맵 크기를 교차한 비교 프레임워크는 문헌에 전례가 없는 지점을 메우는 작업이 된다. (근거: `evaluation_methodology.md` 2.1절·3절 표, `fault_tolerance_relay.md` 3절 표)

5. **에이전트별 실제 이동거리를 직접 지표로 삼는 구현(`scripts/compare_episodes.py`, 2026-09-29).** 15편 중 이동거리(경로 길이)를 직접 측정한 논문은 사실상 없다 — *LaCAM*은 정규화된 cost(SOC/최단거리 합)로 "최적 대비 얼마나 비효율적인가"만 나타내고, *UAV Swarm Path Planning*은 유효행동비율(PA)이라는 간접 대리지표를, *Multi-Agent Path Finding via Offline RL and LLM Collaboration*은 makespan(소요시간)만 집계한다. 우리가 구현한 "에이전트별 실제 이동거리" 직접 측정은 문헌 전반의 이 공백을 메우지만, **정확한 거리가 아니라 A* 재구성 근사치**다(`agent_travel_cells_approx` — 결정 시작·끝 좌표로 사후 재계획해 얻은 근사, 맵이 그 사이 바뀌면 오차가 생길 수 있음). (근거: `evaluation_methodology.md` 1절 E·I·F 항목, 3절 표)

## 2. 핵심 기여

이 프로젝트의 핵심 설계는 로봇의 고장 사실(`sim2d/faults.py`의 `AgentStatus`: ACTIVE/ACTUATOR_FAILED/SHUTDOWN — 하드웨어 상태)과, 그 로봇에게 릴레이 역할을 맡길지를 정책이 결정하는 것(`sim2d/relay_policy.py`의 `AgentRole`: NORMAL/RELAY)을 **별개 축으로 분리**한 것이다. `ACTUATOR_FAILED` 로봇은 움직이지 못해 경로계획에서는 정적 장애물로 취급되지만, 동시에 `sim2d/comm.py`의 통신 그래프(`comm_graph`)에서는 노드로 남아 실제로 다른 두 그룹을 잇는 릴레이가 된다 — 이 부분은 하드웨어 사실에 따라 자동으로 이미 일어나는 실제 동작이다. 여기에 더해 `RelayAssignmentPolicy` 인터페이스는 정상(ACTIVE) 로봇 중 일부도 정책이 "추가로" 릴레이 역할에 배정할 수 있게 하며, `GreedyCDSPolicy`는 연결 지배집합(CDS) 그리디 휴리스틱으로 이 배정을 계산한다. **다만 이 추가 배정은 현재 `info["agent_role"]`로 노출되는 라벨일 뿐이다** — `assigned_relay`는 이동·통신·관측 어느 것도 제약하거나 바꾸지 않는다(`env.py`의 역할 배정 경로 확인, `sim2d/relay_policy.py`). 즉 "릴레이 백본을 확장한다"는 것은 연결 지배집합 계산 결과를 기록하는 수준이며, 그 로봇이 실제로 이동을 자제하거나 통신을 매개하도록 만드는 장치는 아직 없다(2단계 브레인스토밍이 지적한 후속 과제, 아래 §3-6 참고). 요약하면 정상 로봇은 고장 로봇을 (a) 피해야 할 장애물이면서 동시에 (b) 통신을 이어주는 자원으로 인식하며, 고장을 "제거"나 "회피"가 아니라 "재활용"의 대상으로 다룬다 — 다만 정책이 추가로 배정하는 릴레이 역할 쪽은 아직 라벨링 단계이고, 실제 행동에 영향을 주는 건 하드웨어로 강제된 고장 로봇 쪽뿐이다.

**이 설계가 읽은 문헌들에 있었는가: 미확인 문헌 범위 내에서는 없음.** 4개 REPORT가 각각 독립적으로 이 아이디어(고장/비활성 로봇의 이중 인식·재활용)를 찾았는지 확인했고, 15편 전부가 일관되게 "없음"으로 보고한다.

- `reward_design.md`(11편) 미확인 표: "로봇 고장을 통신 릴레이 자원으로 동시에 인식/재활용한다는 아이디어(AgentStatus/AgentRole 분리) 자체 — 없음. 이번 11편 중 이 아이디어를 다룬 문헌은 없다(LEO 위성 논문·Coordinated Multi-Robot Exploration이 각자 다른 방식으로 고장/통신을 '회피'만 하는 대조 사례로 확인됨)."
- `cooperation_credit.md`(9편) 2절 (7): "'고장 로봇의 이중 인식(장애물+릴레이)'은 이번에 읽은 9편 어디에도 전례가 없으며, 이 프로젝트가 명시적으로 미해결로 남아 있던 지점을 확장하는 것으로 볼 수 있다."
- `fault_tolerance_relay.md`(8편) 3절: "`AgentStatus`(고장) + `AgentRole`(릴레이 역할) 분리... 없음. 가장 가까운 사례는 Frontier-Based Exploration의 '타 로봇을 일시적 장애물로 표시'(재활용 개념 없음)와 The Surprising Effectiveness of PPO의 death masking(재활용이 아니라 완전 제거를 전제)이며, 둘 다 이중 역할 재활용 자체는 다루지 않는다."
- `evaluation_methodology.md`(15편) 3절: "로봇 고장을 장애물이자 통신 릴레이로 동시에 인식하는 AgentStatus/AgentRole 이중 인식 — 직접 전례 없음."

가장 근접한 참고 사례 두 가지도 우리 설계와는 분명히 다르다. ① *Frontier-Based Exploration Using Multiple Robots*(Yamauchi, 1998)는 스캔 시점에 다른 로봇을 일시적 장애물로 표시했다가 이동하면 다시 빈 공간으로 갱신하는데, 고장/정상을 구분하지 않고 "그 자리에 있는 모든 타 로봇"을 동일하게 장애물로만 다룰 뿐 통신 릴레이 개념이 아예 없다. ② *The Surprising Effectiveness of PPO*(MAPPO/IPPO)의 SMAC death masking은 죽은 에이전트를 critic 입력에서 (ID는 남기고) 고정 0벡터로 대체하는 방식이 다른 대안들보다 뚜렷이 우수하다는 결과를 보이지만, SMAC의 "죽음"은 게임에서 완전히 제거되는 것이라 통신 노드로도 더 이상 남지 않는다 — 재활용이 아니라 제거를 전제한다.

이 밖에 `GreedyCDSPolicy`(연결 지배집합 기반 릴레이 배정)도 문헌에 직접적 전례가 없다. 유일하게 확인된 실동작 relay 메커니즘(*Joint Multi-Agent RL and Message-Passing*)은 무선 간섭 회피를 위한 최대가중 독립집합(MWIS) 스케줄링으로, 목적함수가 연결성 보장이 아니라 간섭 회피라는 점에서 우리 설계와 다르다.

## 3. 보상·협업 설계에 대한 시사점

다음 단계(보상 함수 재설계)에 바로 적용할 수 있는, 문헌에서 확인된 구체적 결론이다.

1. **부분 정규화의 위험 — 재검토를 거쳐 대응함.** *Hierarchical Reinforcement Learning for Swarm*은 global allocation reward 한 항(`rallo,2`)만 에이전트 수로 나누고 나머지(path reward, `rcapt`)는 그대로 둬, 여전히 규모가 커질수록 episode return이 벌어지는(-1177→-2093→-3071) 결과를 보였다. 이 반면교사에 따라 `team_delta_free_coef` 외의 고정값 항 전체를 코드로 재검토했다([SPEC_REWARD_AGENT_COUNT_SCALING.md](SPEC_REWARD_AGENT_COUNT_SCALING.md)) — `free_cell_reward`/`obstacle_cell_reward`는 이미 셀 단위 신용 분할로 팀 불변이라 정규화가 불필요했고, `path_length_coef`는 벌점이라 애초에 정규화 대상이 아니며, `frontier_utility_coef`(+`progress_coef`/`social_margin_bonus`)만 실제로 나눗셈 없이 에이전트 수에 비례해 커지는 항으로 확인돼 `team_scaling_terms`의 ablation 후보로 등록했다. `success_bonus`도 같은 이유(전원 브로드캐스트, 나눗셈 없음)로 확정 후보에 포함했다.

2. **비선형(로그·포화) 변환이 대안이 될 수 있다.** *Joint Multi-Agent RL and Message-Passing*의 감시 보상 항(`ψ·log(nsrv_i)`)은 감시 대상 수에 대한 한계효용 체감을 반영해 고정값의 선형 누적 문제를 완화한다. `free_cell_reward`/`obstacle_cell_reward`(셀 1개당 고정 보상, 선형 누적)를 로그·포화 함수로 바꾸는 실험을 다음 보상 재설계에서 시도해볼 근거가 된다. 다만 이런 변환을 "발견 셀 1개당 고정 보상" 항목에 실제로 적용한 실험은 어느 문헌에도 없어(`reward_design.md` 3절), 효과는 우리가 직접 검증해야 한다.

3. **팀-레벨 완료 보너스(success_bonus)는 위험 신호가 있다.** *Multi-Agent Path Finding via Offline RL and LLM Collaboration*은 "팀 전원 완료 시 +20 보너스"를 추가하는 실험을 했지만 오히려 성능이 떨어져 원래(고정값만 쓰는) 버전을 채택했다고 명시적으로 보고한다. 우리 `success_bonus`(v2, 팀 커버리지 달성 시 35.0 고정 보너스)가 유사한 팀-레벨 완료 보너스라면, 이 결과를 위험 신호로 보고 켜고 끄는 ablation을 먼저 해볼 필요가 있다.

4. **team_delta_free_coef를 균등 1/n에서 거리 기반 비균등 할인으로 발전시킬 여지가 있다.** *Coordinated Multi-Robot Exploration*의 효용 할인식(공간적 근접성 기반, 거리가 멀수록 할인이 약해지고 장애물이 있으면 0)은 균등 n분할보다 정교하며, 조율 적용 시 49초→35초로 실측 개선을 보였다. `team_delta_free_coef`를 "균등 배분"에서 "목표 셀까지의 거리 기반 할인"으로 확장하는 것이 다음 후보다.

5. **individual_discovery_coef의 다음 단계는 문헌상 제시돼 있지만, 우리 방식 자체의 실험적 검증은 아직 없다.** MARL 서베이(Huh & Mohapatra)는 credit assignment를 difference reward(우리 방식이 속한 계열)와 value factorization(VDN 등) 두 갈래로 정리하며, COMA식 counterfactual advantage나 VDN식 값 분해를 더 정교한 다음 단계로 제시한다. *Hierarchical RL for Swarm*의 `qj = 1-Π(1-qij)`(확률적 결합)도 "합/나눔"이 아닌 대안적 결합 방식을 보여준다. 다만 "동시 발견 시 1/기여자수 균등분배"라는 우리의 정확한 방식 자체를 실험적으로 검증한 문헌은 없으므로, 이 비교는 우리가 직접 채워야 한다.

6. **AgentRole=RELAY의 기능적 비용은 2026-09-29에 정의·구현됐다("탐색 보상 축소" — `RewardConfig.relay_exploration_scale`이 RELAY 역할인 동안 `frontier_utility_coef`/`individual_discovery_coef`를 줄인다).** 다만 **이동·통신·관측 구성 자체는 여전히 제약하지 않는다** — `assigned_relay`는 이동 가능 범위나 관측 채널을 바꾸지 않는다(§2 정정 참고). MARL 서베이가 인용하는 "lazy agent problem"(2차 서술 — 팀 보상만 쓰면 실제로 손해를 감수하는 역할의 에이전트가 기여를 회피하도록 학습되는 현상, 축구팀 득점 보상 예시)이 전제하는 "역할 수행에 실질적 비용이 있다"는 조건은 이제 성립한다(탐사 기회를 포기한다는 형태로). 다만 이 비용 메커니즘이 실제로 협업 신용 배분 효과를 만들어내는지는 아직 학습으로 검증되지 않았다(`SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md` §3의 P4까지 완료됐으나 Stage 1b 학습 자체는 아직 실행 전).

7. **파라미터 공유 Masked IPPO 백본 자체는 문헌으로 잘 뒷받침된다.** *The Surprising Effectiveness of PPO*(도메인 수정 없는 파라미터 공유 PPO + 중앙집중형 critic만으로 off-policy SOTA와 동등·우월)와 *UAV Swarm Path Planning*(글로벌 공유 ANN이 개별 ANN보다 우수)이 이 선택을 직접 뒷받침한다. 다만 *UAV Swarm Path Planning*은 각 UAV의 리플레이 메모리를 철저히 분리하고 "다른 UAV의 행동 정보는 노이즈이므로 저장하지 않는다"고 명시하는데, 이는 우리가 `team_delta_free_coef`/`individual_discovery_coef`로 여러 에이전트의 보상 신호를 섞는 것과 반대 방향의 선택이다 — 직접적 반박 실험은 아니지만 참고할 만한 대조 사례다.

## 4. 후속 과제(양자)

`docs/large_scale/SPEC_QUANTUM_MESH_INTEGRATION.md`에는 `AgentRole` 배정(현재 `GreedyCDSPolicy`의 CDS 그리디 휴리스틱)을 나중에 QUBO/QAOA 기반 `QuantumRelayPolicy`로 교체할 수 있도록 `RelayAssignmentPolicy` 확장 지점을 설계해 두었지만, 현재 이 확장은 설계 단계에 머물러 있고 구현되지 않았다. 양자 우위를 주장하지 않으며, 현재는 강화학습 기반 설계(보상 재설계, 신용배분, 평가 프레임워크)에 집중하는 것이 명시적인 방침이다. 따라서 양자 확장은 `RelayAssignmentPolicy` 인터페이스가 이미 열어 둔 교체 지점으로만 남겨 두고, 이번 문서가 정리한 차별점·기여·시사점 어디에도 지금 당장의 기여로 포함하지 않는다.

## 5. 근거 문서

- [REPORT_RELATED_WORK_REWARD_DESIGN.md](REPORT_RELATED_WORK_REWARD_DESIGN.md) — 보상 설계(에이전트 수에 따른 보상 스케일링 포함), 11편
- [REPORT_RELATED_WORK_COOPERATION_CREDIT.md](REPORT_RELATED_WORK_COOPERATION_CREDIT.md) — 협업·신용 배분과 역할 분담, 9편
- [REPORT_RELATED_WORK_FAULT_TOLERANCE_RELAY.md](REPORT_RELATED_WORK_FAULT_TOLERANCE_RELAY.md) — 고장내성과 통신 릴레이, 8편
- [REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md](REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md) — 에피소드 비교 평가 방법론, 15편

(위 4개 파일은 이 문서와 같은 `docs/large_scale/` 디렉터리에 있다.)
