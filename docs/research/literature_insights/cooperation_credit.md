# 협업·신용 배분과 역할 분담 관련 문헌 정리

## 0. 확인 방법과 범위

아래 9편은 `MA-SLAM-Goal-Selection`의 "협업 신용 배분·역할 분담·counterfactual/difference reward류"
주제(`cooperation_credit` 태그)로 각 논문의 본문을 직접 읽어 확인했다. 원문은 `archive/papers/`가
1차 출처이지만, PyMuPDF로 미리 추출해 둔 `thesis/raw/<제목>.txt` 전체 텍스트가
있으면 그것을 먼저 읽었다(9편 전부 `verified_from: raw_txt`). 본문에서 직접 확인한 내용은
`secondary: false`로, 논문 자신의 결과가 아니라 "관련 연구" 절에서 다른 논문을 인용·요약한 문장으로만
확인된 내용은 `secondary: true`로 구분했고, 아래 1절에서 후자는 전부 **"(2차 서술)"**로 표시했다.
관련 내용을 찾지 못한 논문에는 항목을 추가하지 않았다. 이 문서는
`docs/large_scale/REPORT_RELATED_WORK.md`(경로계획 알고리즘 ORCA/CBF/RRT 등, 다른 주제)와는 범위가
겹치지 않으며, 같은 확인 방법론을 이 프로젝트의 보상·신용배분·역할 분담 설계(`env.py`의
`RewardConfig`, `sim2d/relay_policy.py`의 `RelayAssignmentPolicy`/`AgentRole`)에 적용한 결과다.

## 1. 확인한 문헌

### Decision Transformer Reinforcement.txt

Decision Transformer(Chen, Lu et al., UC Berkeley/FAIR/Google Brain, arXiv:2106.01345)는 단일
에이전트 오프라인 RL을 causal Transformer(GPT)의 조건부 시퀀스 모델링(return-to-go·상태·행동
토큰)으로 재구성해 Atari·OpenAI Gym(D4RL)·Key-to-Door 벤치마크에서 CQL(TD학습)·BC와 비교한다.

이 논문이 다루는 "신용 배분(credit assignment)"은 **단일 에이전트의 시간축 상** credit
propagation이다. 논문은 "This problem is difficult for credit assignment because credit must be
propagated from the beginning to the end of the episode, skipping over actions taken in the
middle"(5.4절)라고 문제를 규정하고, self-attention이 Bellman backup 없이 "the transformer attends
to critical events in the episode (picking up the key or reaching the door)... indicating
formation of state-reward associations"(5.5절)라고 보고한다. 즉 과거 상태·행동 중 "중요한 시점"에
직접 가중치를 주어 장기 지연보상 문제를 푸는 방식이며, 여러 에이전트 사이의 역할 분담이나
counterfactual/difference reward식 지분 배분 문제는 전혀 다루지 않는다 — 시간축 신용배분과 에이전트
간 신용배분을 혼동하지 않아야 한다.

**(2차 서술)** 관련연구 6.3절(Credit assignment)에서 인용된 선행연구(RUDDER, Hindsight credit
assignment, Synthetic returns 등)도 "Many works have studied better credit assignment via
state-association, learning an architecture which decomposes the reward function such that
certain \"important\" states comprise most of the credit [50, 51, 12]... some works have
specifically shown such state-associative architectures can perform better in delayed reward
settings [52, 7, 53, 25]"라고 요약되며, 전부 단일 궤적 내 시간축 신용배분 기법으로, 멀티에이전트
협업 신용배분과는 결이 다르다고 논문 스스로 구분하고 있다.

### Farthest_Agent_Selection_With_Episode-Wise_Observations_for_Real-Time_Multi-Agent_Reinforcement_Learning_Applications.txt

FAS(Farthest Agent Selection) 논문은 보상 설계나 신용 배분이 아니라, QMIX 학습 시 매 에피소드마다
관측 다양성(분산)이 큰 에이전트 일부(λ명)만 골라 mixing/agent 네트워크 업데이트에 쓰는 계산량 절감
기법을 제안하며, SMAC 4개 시나리오와 Predator-Prey에서 전체 에이전트를 다 쓰는 것과 비슷한 성능을
유지함을 보였다.

**(2차 서술)** 관련 연구 절에서 RODE(Wang et al., ICLR 2021)를 "role-diverse Q-learning for MARL,
i.e., roles to decompose (RODE) introduces a novel approach to MARL by incorporating the concept
of role diversity into the learning process. It focuses on learning diverse roles for agents based
on their situational actions and interactions [23]"라고 요약 인용한다. 이는 FAS 논문 자신의 기여가
아니라 타 논문에 대한 요약 문장이다.

### Hierarchical Reinforcement Learning for Swarm (2406.07877v2).txt

군집 추격-회피(pursuit-evasion) 문제를 계층형 RL(상위: 목표 할당 double-DQN, 하위: MADDPG
경로계획)로 풀며, 확률적 앙상블 모델로 불확실성을 정량화해 두 계층의 상호작용 빈도를 적응적으로
조절하고, pre-training+cross-training 2단계 학습법(ITM)으로 10~40대 규모에서 약 90% 승률을
달성했다(실물 로봇 배치까지 검증, arXiv 2406.07877v2).

동일 evader에 복수 pursuer가 배정된 경우, 개별 포획확률 `qij`들을 `qj = 1 − Π_i(1 − qij)`로 결합해
"공동 팀 가치"를 만들고 이를 상위층 보상(effectiveness function)에 사용한다("If there are multiple
pursuers assigned to the same evader j, then the joint capture probability is
qj = 1 − Π_i(1 − qij), i ∈ {k | xkj = 1}", Section IV-A.1 Eq. 6, `E([xij]) = Σ_j qj‖v‖max,j`로
Eq. 7에 사용). COMA류 counterfactual/difference reward는 아니지만, 같은 목표에 기여한 여러
에이전트의 기여를 하나의 공유 값으로 묶는다는 점에서 신용배분 아이디어의 다른 변형으로 볼 수 있다.

### Multi-Agent Path Finding via Offline RL and LLM Collaboration.txt

USC의 Atasever 외(arXiv:2509.22130, 2025) 논문으로, 오프라인 RL(Decision Transformer)로 분산 MAPF
정책을 몇 시간 만에 학습하고, 목표 위치가 동적으로 바뀔 때만 GPT-4o를 5스텝 개입시켜 재적응을 돕는
하이브리드 프레임워크를 제안하고 정적/동적 환경 두 트랙으로 평가한다.

**(2차 서술)** 관련연구 절에서 PICO는 "incorporates planning priorities and communication
topologies into its learning pipeline to improve collision avoidance and boost collaborative
behavior"로, DHC는 "employing graph convolution for agent cooperation ... each agent operates
independently with heuristic guidance provided through potential shortest-path choices"로, SCRIMP는
"a differentiable transformer-based communication mechanism, which addresses the challenges posed
by partial observations and enhances team-level cooperation"로 요약된다(관련 연구, 2쪽). 이들은 모두
"통신 기반 협업"이며, counterfactual/difference-reward류의 명시적 신용 배분(누가 얼마나 기여했는지
지분을 나누는 방식)은 언급되지 않는다 — 본 논문 자신의 DT 방식도 마찬가지로 그런 메커니즘을 쓰지
않는다.

### Multi-agent Reinforcement Learning A (2312.10256v2).txt

Huh & Mohapatra의 MARL 종합 서베이(2312.10256v2) 본문 전체(도입부~결론, References 제외)를 읽고,
보상설계·신용배분·평가방법론과 관련된 정의·타당화 서술을 확인했다. 로봇 하드웨어 고장을 통신
릴레이로 재활용한다는 아이디어를 뒷받침하거나 반박하는 내용은 원문에 없었다(공백으로 확인).

전역 보상만 존재할 때 개별 에이전트의 기여를 분리하는 문제를 "multi-agent credit assignment
(MACA)"로 정의하고, 이를 (1) difference rewards(다른 에이전트를 제외한 효용으로 근사하는
aristocrat utility, 이를 딥러닝으로 확장한 COMA의 counterfactual advantage)와 (2) value
factorization(VDN의 지역값 합, IGM 제약) 두 갈래로 정리한다: "This problem is known as multi-agent
credit assignment (MACA)... difference rewards aim to capture an agent's contribution from a
global performance measure by shaping a local reward signal that isolates the utility of
individual agent's actions by removing the utility of other agents... the marginalization of
individual agents is often estimated by comparing them against the average actions, known as
aristocrat utility... COMA Foerster et al. [2017a] leverages the concept of the advantage function
to achieve the same effects"(5.4절).

또한 "역할 배정(role assignment)"을 "Role assignments restrict and define the actions available
for each agent as well as influence their rationality and objectives"(3.2절, Social Context)로
정의한다 — 역할을 행동공간 제약과 목표 변경으로 규정하는 정의다.

**(2차 서술)** 글로벌 서브태스크를 행동/궤적 임베딩의 클러스터링으로 학습해 에이전트별로 동적
배정하는 RODE/LDSA 접근이 "more generalizable decomposition methods, such as RODE Wang et al.
[2020a] and LDSA Yang et al. [2022], have been introduced. The core idea behind both approaches is
to learn embeddings over the actions or trajectories and perform clustering to define
subtasks"(5.2.1절, Subtask Sharing)로 소개된다. 두 특정 외부 방법을 요약한 문장이다.

### UAV SWARM PATH PLANNING WITH REINFORCEMENT (2106.02322v1).txt

Puente-Castro et al.(2021, arXiv:2106.02322v1) "UAV Swarm Path Planning with Reinforcement
Learning for Field Prospecting" — Q-Learning + 소형 2층 ANN으로 5x5~9x9 그리드 완전 커버리지, 25개
실험(맵 크기 x UAV 수 1-3대 x 글로벌/개별 ANN)에서 글로벌(공유) ANN이 개별 ANN보다 우수함을 보였다.

각 UAV는 완전히 분리된 개별 메모리 리플레이를 가지며, 다른 UAV의 행동·경험은 절대 저장하지 않는다.
저자들은 "Each UAV in the group has its own memory. In its memory, it stores observations with the
actions that the UAV itself takes. At no time the actions of other UAVs are stored. This avoids
adding noise to the information. The fact that an action is not correct for one UAV does not imply
that it is correct for the others since they can be in different positions on the map"(3.2.5절,
Memory Replay)라고 명시적으로 설명한다. 즉 이 논문은 크로스-에이전트 신용 배분이나 경험 공유를
전혀 하지 않고, 오히려 의도적으로 배제한다.

### The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games.txt

MAPPO/IPPO(Yu et al., NeurIPS 2022 Datasets&Benchmarks)는 도메인별 알고리즘 수정 없이 파라미터
공유 PPO + 중앙집중형 critic만으로 MPE/SMAC/GRF/Hanabi 네 벤치마크에서 off-policy SOTA와
동등·우월한 성능을 보이며, value normalization·critic 입력 구성·에폭수·클리핑·배치크기 5가지 구현
요인을 실증 분석한다.

이 논문의 MAPPO 자체는 counterfactual baseline이나 difference reward 같은 명시적 신용배분
메커니즘을 전혀 쓰지 않는다. "Our aim in this work is not to propose a novel MARL algorithm, but
instead to empirically demonstrate that with simple modifications, PPO can achieve strong
performance"(1절)라고 밝히고, "MAPPO's effectiveness in nearly every SMAC map suggests that simple
PPO-based algorithms can be strong baselines"(4.3절)라고 결론짓는다 — 파라미터 공유, 전역 정보를
보는 중앙집중형 critic, 단일 팀 공유 보상만으로 QMix·RODE·SAD 등 정교한 신용배분/가치분해 기법과
동등하거나 더 나은 성능을 낸다.

Hanabi 실험(2~5인)에서는 "IPPO's performance is comparable with MAPPO's in the 2-agent setting.
However, as the agent number grows, MAPPO shows a clear margin of improvement over both IPPO and
off-policy methods, which suggests that a centralized critic input can be crucial"(4.5절) — 협업
신용배분 난이도가 팀 크기와 함께 커지고, 이때 중앙집중형 가치함수(전역 정보 입력)가 중요해짐을
시사한다.

death-masking ablation(부록 C.3)에서는 critic 입력에 에이전트 ID를 포함시키는 것이 "particularly
important in maps in which agents may take on different roles, as demonstrated by the superior
performance of variant (1) compared to variant (4)... in the 3s5z vs. 3s6z map"이었다 — 역할이 다른
에이전트들 사이에서는 critic/정책 입력에 역할·ID 정보를 명시적으로 넣는 것이 도움된다는 근거다.

### Coordinated Multi-Robot Exploration.txt

Burgard/Moors/Stachniss/Schneider의 결정론적 비용-효용 트레이드오프 기반 다중로봇 프론티어 탐사
조율 논문(RL이 아니라 그리디 할당, venue 미확인)이다. 신용 배분(효용 할인식), 통신 제한 대응,
평가방법론(3맵×전략×45회 반복) 측면에서 확인할 내용이 많았고, "로봇 고장" 자체는 다루지 않은 채
향후 과제로 남겼다.

핵심 알고리즘(Algorithm 1, Eq.1)은 한 로봇에게 프론티어 목표가 할당되면, "U(tn | t1, . . . , tn−1)
= Utn − Σ_{i=1}^{n−1} P(||tn−ti||)"로, 그 지점과 확률적으로 가시 범위가 겹치는 주변 프론티어 셀의
효용을 "the probability P(d) that the robot's sensors will cover cells in distance d"(Section
II-B)만큼 깎아 여러 로봇이 같은 영역을 중복 탐색하지 않도록 조율한다.

순차 탐욕적 할당(Algorithm 1)은 팀이 병렬로 움직여 완료시간이 "가장 긴 개별 경로"에 좌우된다는
점을 반영하지 못해 준최적일 수 있음을 예시(Fig.7)로 보이고, 비용을 제곱해 균형 배분을 유도하는
Algorithm 2(전체 순열 탐색)를 제안했지만, 실험적으로는 "the randomized optimization strategy
usually yields slightly better results than our coordination technique although the improvement is
not significant... especially for large teams of robots Algorithm 1 appears to be preferable over
Algorithm 2"(IV-C절)라고 보고한다.

시장경제(경매)식 태스크 배분(Zlot et al. 방식)을 자체 비교실험한 결과, "In several experiments, we
figured out that the treatment of the assignment problem as a multi-agent traveling salesman
problem yields advantages if the number of robots is small... We found that this can lead to an
unbalanced assignment of tasks to robots so that the overall exploration time is
increased"(V절, Related Work) — 로봇이 많아지면 "먼저 발견한 로봇이 그 작업을 떠맡는" 경향 때문에
작업이 불균형하게 배분됨을 확인했다.

**(2차 서술)** 인용된 Ko et al.의 헝가리안 알고리즘 기반 프론티어-로봇 할당 기법은 "Ko et al. [32]
present a variant of our approach that uses the Hungarian Method [35]... Practical experiments
showed that the Hungarian Method yields a similar performance as our coordination algorithm. Only
in the case of small robot teams our approach appeared to be slightly superior"(V절)라고 요약
인용된다 — Ko et al. 논문 자신의 실험 결과에 대한 저자들의 요약이다.

### Multi-Agent Cooperation via Graph Convolutional Reinforcement Learning.txt

IEEE ICTC 2025 3쪽 짧은 논문. GAT 기반 GCRL이 "통신/관측 반경 내 에이전트만 연결되는 그래프"로 부분
통신 제약을 모델링해, MAgym TrafficJunction10-v0(고정 10대 차량) 한 가지 설정에서 MADDPG·CommNet
보다 높은 정규화 보상을 얻었다고 보고한다.

GAT(Graph Attention Network) 수식은 이웃 노드마다 학습 가능한 가중치 `αᵢ`를 곱해 이웃 정보에 서로
다른 "중요도"를 부여한다: "H′ = σ(Σ αᵢWHᵢ)... By adopting another trainable parameters αi, GAT
allows having different importance to the neighboring nodes"(Sec. II-A, eq. (2)). 이웃(다른
에이전트)의 기여를 균등하지 않게 가중한다는 점에서 지분 분배 발상과 느슨하게 닮아 있으나, 이 `αᵢ`는
보상에 대한 credit assignment가 아니라 GNN의 어텐션 가중치이므로 counterfactual/difference
reward류의 신용배분과는 성격이 다르다.

## 2. 우리 설계와의 관계

아래는 위 9편의 `relation_to_our_design` 내용을 종합한 것이다. `env.py`의 `RewardConfig`
(`free_cell_reward`/`frontier_utility_coef` 등 고정값 항, `team_delta_free_coef`,
`individual_discovery_coef`)와 `sim2d/relay_policy.py`의 `RelayAssignmentPolicy`
(`AgentRole`=NORMAL/RELAY, `GreedyCDSPolicy`), `sim2d/faults.py`의 `AgentStatus`를 기준으로 정리한다.

**(1) "고정값 보상이 에이전트 수 증가를 반영하지 못한다"는 문제의식 — 여러 문헌이 같은 현상을
확인.** *Hierarchical RL for Swarm*은 상위층 보상 중 하나(`rallo,2 = (1/I)·E([xf])`)만 에이전트 수
`I`로 정규화했을 뿐 나머지 항(경로 보상, 포획 보상 등)은 정규화하지 않아, 문제 규모가 커질수록
episode return이 감소하는 현상(Table II/III, -1177→-2093→-3071)을 스스로 인정한다 — 부분
정규화만으로는 부족하다는 반면교사 사례로, `free_cell_reward`·`frontier_utility_coef` 전체를
정규화 대상으로 재검토할 근거가 된다. *UAV Swarm*의 보상(Eq.2)은 UAV 수와 무관하게 고정값·맵
크기로만 스케일링되어 이 문제를 인식조차 못 한 사례다. *MAPF Offline RL+LLM*의 보상 함수도 이동/
대기/충돌/목표달성 전부 고정 스칼라이며, 나아가 "팀 전원 완료 보너스"를 추가했다가 성능이 나빠져
뺐다는 실측까지 보고해 — 단순히 팀-레벨 보상 항을 얹는 것이 항상 안전하지 않을 수 있음을 시사한다.
*FAS*의 "선택 에이전트 수 λ를 전체 n 대비 비율(최대 80%)로 캡핑"한 설계는 "학습 샘플 수"를 n에
비례시키는 것이라 직접 적용되지는 않지만, "고정값이 아니라 n에 대한 비율/상한으로 파라미터를
설계한다"는 발상은 참고할 만하다.

**(2) `team_delta_free_coef`(팀 델타를 n으로 나눠 배분) — 선례 있음, 더 정교한 대안도 있음.**
*Hierarchical RL for Swarm*의 `rallo,2 = (1/I)·E([xf])`는 같은 방식(팀 지표를 에이전트 수로 나눔)의
선행 사례다. *MARL 서베이*는 이런 팀 단위 공유·정규화 보상을 Dec-MDP의 전형적 형태로 규정한다.
*Coordinated Multi-Robot Exploration*의 `U(tn|...) = Utn − Σ P(||tn−ti||)`는 "균등 n분할"이 아니라
공간적 근접성 기반 비균등 할인이라 더 정교한 대안이며, 이미 할당된 목표 셀과의 거리 기반 효용
할인을 `frontier_utility_coef`에 참고할 수 있다.

**(3) `individual_discovery_coef`(동시 발견 시 1/기여자수 지분) — 두 갈래(difference reward /
value factorization) 중 초보적 형태.** *MARL 서베이*는 MACA를 difference rewards(aristocrat
utility, COMA counterfactual advantage)와 value factorization(VDN, IGM)으로 정리하며,
`individual_discovery_coef`는 difference-reward 계열 중 가장 단순한 형태이고 COMA식 counterfactual
advantage가 더 정교한 다음 단계로 제시된다. *Hierarchical RL for Swarm*의
`qj = 1 − Π_i(1 − qij)`(복수 pursuer의 개별 포획확률을 곱으로 결합)는 여러 에이전트의 기여를 공유
값으로 묶는 대안적 변형이다. 반대로 *UAV Swarm*은 "다른 UAV의 행동은 노이즈이므로 저장하지 않는다"며
의도적으로 크로스-에이전트 신호 공유를 배제하고, *FAS*도 "선택된 에이전트들 사이에는 중요도 가중치를
별도로 주지 않는다(편향 방지 목적)"고 명시해 — 두 논문 모두 우리와 반대 방향(정밀한 신용 배분보다
편향 회피)을 택했다. *PPO의 놀라운 효과* 논문은 별도 counterfactual 메커니즘 없이 단순 공유보상 +
중앙집중 critic만으로 QMix·RODE 등과 동등·우월한 성능을 내, `individual_discovery_coef` 같은 추가
항이 실제로 필요한지 이 단순 baseline과 비교 실험해볼 근거를 제공한다. *GCRL*의 GAT 어텐션 가중치
`αᵢ`는 이웃별 차등 중요도라는 점에서 느슨하게 닮았으나 보상 신용배분이 아니라 어텐션 메커니즘이라
직접적 근거로는 약하다.

**(4) `AgentRole`/`AgentStatus` 분리와 역할 노출 — 정의 차원에서 뒷받침됨.** *MARL 서베이*는
"Role assignments restrict and define the actions available for each agent as well as influence
their rationality and objectives"라고 정의해, 우리가 `AgentStatus`(하드웨어 고장 사실)와
`AgentRole`(NORMAL/RELAY, 정책이 배정하는 역할)을 분리한 설계와 같은 방향("역할=행동공간 제약+목표
변경")을 뒷받침한다. *PPO의 놀라운 효과* 논문의 death-masking ablation은 역할이 다른 에이전트들
사이에서 critic 입력에 에이전트 ID를 포함하는 것이 뚜렷이 유리함을 보여, `AgentRole`을 정책/가치망
입력 특징으로 명시적으로 노출하는 설계 방향을 뒷받침한다.

**(5) 파라미터 공유 Masked IPPO — 뒷받침됨.** *UAV Swarm*의 핵심 결과(글로벌 공유 ANN이 개별 ANN
보다 우수)와 *PPO의 놀라운 효과* 논문의 파라미터 공유 PPO + CTDE 중앙집중 critic 결과가 이 방향을
직접 뒷받침한다. *Hierarchical RL for Swarm*의 "forward inference structure"(상위층 네트워크를
에이전트 수로부터 분리)는 다른 방식(할당 문제 특화 구조)으로 같은 목표(에이전트 수 불변 아키텍처)를
이미 달성한 선례다.

**(6) 평가 프레임워크(에이전트 수·맵 크기·고장 상태·이동거리·소요시간) — 부분적 선례, 핵심 축은
공백.** *Hierarchical RL for Swarm*의 Table II/III(에이전트 수별 Return·Decision Time·Win Rate +
소규모 학습 후 대규모 일반화 테스트)와 *MAPF Offline RL+LLM*의 Table 2(맵 크기×에이전트 수×장애물
밀도×목표변경 비율, 720개 테스트 환경, 성공 에피소드만의 충돌률 정의)는 표 설계 템플릿으로 참고할
수 있다. *UAV Swarm*의 25개 실험(맵 크기×에이전트 수×컨트롤러 구성) 그리드와 ET/PA/커버리지
지표도 축 설계 참고 대상이지만, 저자 스스로 (a) 고장 상태 축 없음, (b) 이동거리는 유효행동비율로만
간접 추정, (c) 설정당 단일 런(다중 시드 평균 없음)이라는 약점을 인정한다 — 우리는 이 세 가지를
명시적 개선점으로 반영할 수 있다. *PPO의 놀라운 효과* 논문의 이중 지표(최종성능+임계승률 도달
스텝수), 2~27명 범위 비교, 동일 튜닝 예산 관행도 참고 대상이며, SMAC의 death-masking(죽은
에이전트를 ID 포함 고정 영벡터로 표현)은 `ACTUATOR_FAILED` 로봇을 정책/가치망 입력에서 표현하는
방식에 부분 참고할 수 있다(다만 SMAC의 죽음은 완전 제거이지 릴레이 재활용이 아니다).
*Coordinated Multi-Robot Exploration*의 3맵×전략×45회 반복 설계와 통신범위 30% 임계값 결과도
향후 통신/릴레이 벤치마크 축의 정량적 기준점이 될 수 있다. **다만 9편 중 어느 논문도 "고장
상태"를 평가 축으로 넣지 않았고, "실제 이동거리(경로 길이)"를 직접 측정하지도 않는다** —
이는 3절의 공백으로 남긴다.

**(7) `fault_tolerance_relay`(고장 로봇을 장애물이자 동시에 통신 릴레이로 재활용) — 9편 전부에서
뒷받침도 반박도 없는 완전한 공백.** *Decision Transformer*, *FAS*, *MAPF Offline RL+LLM*, *GCRL*은
이 주제와 접점이 전혀 없다. *Hierarchical RL for Swarm*은 장애물 회피 항은 있지만 로봇 자체가
고장 나 장애물이자 통신 노드가 된다는 개념은 없다(참고문헌 제목에 "relay selection"이 있지만 본문
서술은 없음). *MARL 서베이*는 전문 검색으로 확인했을 때 fault-tolerance·노드/링크 고장 복원력
논의가 없다. *UAV Swarm*의 "고장 허용" 언급은 실험도 메커니즘도 없는 정성적 주장뿐이다.
*Coordinated Multi-Robot Exploration*은 통신 범위 제약과 뭉뚱그려 "로봇 고장"을 향후 과제로만
언급하며, 통신두절 대응도 수동적(서브팀별 독립 탐사 + 마지막 할당 기억)이라 정상 로봇 일부를
정책적으로 릴레이에 "추가 배정"하는 우리 개념(`RelayAssignmentPolicy`, `GreedyCDSPolicy`)과 다르다.
즉 "고장 로봇의 이중 인식(장애물+릴레이)"은 이번에 읽은 9편 어디에도 전례가 없으며, 이 프로젝트가
명시적으로 미해결로 남아 있던 지점을 확장하는 것으로 볼 수 있다.

**(8) 시간축 신용배분과 에이전트 간 신용배분의 구분 — 개념적으로 유용한 참고.** *Decision
Transformer*와 *MAPF Offline RL+LLM*(DT 기반)은 모두 "시간축" 장기 지연보상 문제를 다루지,
"에이전트 간"(`individual_discovery_coef`의 1/기여자수 분배, `team_delta_free_coef`류) 신용배분이
아니다. 보상 항을 계속 세분화하는 대신 return-conditioning 아키텍처로 시간축 신용 배분을 흡수한다는
발상은, 우리가 보상 항을 늘리는 대신 아키텍처 쪽 해법을 검토할 여지를 시사하지만, 이는 "에이전트
수"축이 아니라 "시간"축의 문제라는 점을 구분해서 봐야 한다.

## 3. 미확인/공백

이번에 읽은 9편의 문헌으로는 근거를 찾지 못한, 우리 설계 문서에 있는 요소들이다.

| 우리 설계 요소 | 이번 문헌들로 뒷받침 못한 내용 | 비고 |
|---|---|---|
| 고장 로봇의 이중 인식(장애물이자 동시에 통신 릴레이) | `AgentStatus`(하드웨어 고장)와 통신 릴레이 재활용을 동시에 다루는 문헌 없음 | 9편 전부 확인, 완전 공백(2절 (7) 참고) |
| `GreedyCDSPolicy`(연결 지배집합, CDS 기반 릴레이 배정) | CDS 방식 자체를 다루거나 비교한 문헌 없음 | *Hierarchical RL for Swarm* 참고문헌 제목에 "relay selection"이 있으나 본문 서술 없음 |
| `individual_discovery_coef` 대 COMA counterfactual advantage / VDN 값 분해의 실측 비교 | *MARL 서베이*가 개념적으로만 정리(difference reward vs value factorization) — 우리 세팅에서 실험적으로 비교한 선행 사례 없음 | 다음 개선 방향으로 서베이가 시사하나 검증은 안 됨 |
| 로봇별 실제 이동거리(경로 길이) 직접 측정 지표 | 9편 중 직접 측정한 사례 없음(*UAV Swarm*은 유효행동비율 proxy, *MAPF Offline RL+LLM*은 makespan) | 우리가 계획한 "에이전트별 이동거리" 지표는 새로 설계 필요 |
| 평가 프레임워크의 "고장 상태" 축 | 9편 중 고장 상태를 평가 축으로 넣은 문헌 없음(SMAC death-masking은 완전 제거이지 릴레이 재활용 상태가 아님) | 2절 (6) 참고 |
| `AgentRole`(NORMAL/RELAY) 배정을 학습 기반으로 확장하는 구체적 알고리즘 | RODE/LDSA(서브태스크 임베딩·클러스터링)는 *MARL 서베이*의 2차 서술로만 확인, 원문 미확인 | 원문을 직접 읽어야 근거로 쓸 수 있음 |
| 보상 정규화 함수형(로그·포화 등)을 우리 세팅에서 비교한 선례 | 이번 9편에는 없음(로그 정규화 사례는 `reward_design.md`의 다른 논문에 있었을 뿐, 이 배치에는 없음) | `docs/research/literature_insights/reward_design.md` 참고 — 본 문서와는 별개 배치 |
