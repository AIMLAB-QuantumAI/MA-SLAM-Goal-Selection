# 보상 설계 (에이전트 수에 따른 보상 스케일링 포함) 관련 문헌 정리

## 0. 확인 방법과 범위

이 문서는 "보상 설계(reward_design)" 주제로 태깅해 둔 논문 11편의 인사이트 데이터를 바탕으로 작성했다. 각 항목은 `thesis/raw/<제목>.txt`(PyMuPDF로 미리 추출해 둔 PDF 전체 텍스트)를 직접 읽어 확인한 것이며, 11편 전부 `verified_from: raw_txt`로 표시되어 있어 원본 PDF(`archive/papers/`)는 따로 열지 않았다(텍스트 추출이 비정상적으로 짧거나 비어 있어 PDF를 대신 연 논문은 없었다). 이 문서는 해당 JSON 데이터에 있는 내용만 옮겨 썼고, 데이터에 없는 수치·저자·연도·인용문은 적지 않았다. 논문 자신의 실험·주장이 아니라 그 논문이 "관련 연구" 절 등에서 다른 문헌을 요약·인용한 문장으로만 확인된 내용은 아래에서 **"(2차 서술)"**로 표시한다. 이 정리는 `docs/large_scale/REPORT_RELATED_WORK.md`(경로계획: ORCA/CBF/RRT 등)와 겹치지 않는 별도 주제(보상 설계, 특히 에이전트 수에 따른 보상 스케일링)를 다루며, 그 문서의 표 대신 논문별 소제목과 산문 서술 형식을 쓴다.

## 1. 확인한 문헌

### Decision Transformer Reinforcement

- 원문: `thesis/raw/Decision Transformer Reinforcement.txt` (verified_from: raw_txt)

Chen, Lu 외(UC Berkeley/FAIR/Google Brain)의 Decision Transformer(arXiv:2106.01345)는 단일 에이전트 오프라인 RL을 causal Transformer(GPT)의 조건부 시퀀스 모델링(return-to-go·상태·행동 토큰)으로 재구성해 Atari·OpenAI Gym(D4RL)·Key-to-Door에서 CQL(TD학습)·BC와 비교한다. 이 논문의 핵심은 절대 보상이 아니라 "목표 return(return-to-go)" 토큰에 정책을 조건화한다는 점이며, 저자들은 결론부에서 이 설계 자체의 위험을 직접 지적한다: "For instance, reward design by nefarious actors can potentially generate unintended behaviors as our model generates behaviors by conditioning on desired returns."(Section 7, Conclusion, p.12) 다만 이는 "에이전트 수에 따른 보상 스케일링" 같은 다중에이전트 이슈가 아니라, 단일 에이전트의 목표-조건화 구조 자체가 지닌 일반적 위험 경고일 뿐이다. 참고할 부분은 한 축씩 통제하며 여러 조건(컨텍스트 길이·보상 밀도·데이터 비율·목표 return 크기)에 걸쳐 평균±표준편차(3 seed)로 나란히 비교하는 ablation 표 설계 패턴으로, 형식만 참고할 수 있다. 또한 DT의 self-attention 기반 신용배분은 "시간축"(한 에이전트의 장기 지연보상) 문제이지 "에이전트 간" 신용배분 문제가 아니라는 점을 논문 스스로 명확히 하므로, 우리의 individual_discovery_coef(동시 발견 시 1/기여자수 분배)와 혼동하지 않도록 구분해야 한다.

### Farthest_Agent_Selection_With_Episode-Wise_Observations_for_Real-Time_Multi-Agent_Reinforcement_Learning_Applications

- 원문: `thesis/raw/Farthest_Agent_Selection_With_Episode-Wise_Observations_for_Real-Time_Multi-Agent_Reinforcement_Learning_Applications.txt` (verified_from: raw_txt)

FAS(Farthest Agent Selection) 논문은 보상 설계나 신용 배분을 제안하는 논문이 아니다. QMIX 학습 시 매 에피소드마다 관측 다양성(분산)이 큰 에이전트 일부(λ명)만 골라 mixing/agent 네트워크 업데이트에 쓰는 계산량 절감 기법을 제안하며, SMAC 4개 시나리오와 Predator-Prey에서 전체 에이전트를 다 쓰는 것과 비슷한 성능을 유지함을 보였다. 실험에 쓴 Predator-Prey 환경의 보상은 목표 도달 시 개별 2.0, 전체 포획 완료 시 추가 10.0, 에피소드 길이에 비례한 추가 보상으로 구성되며 포식자 수(N=5)와 무관한 고정값이다: "When an agent reaches a goal, it receives a reward of 2.0. If all prey are hunted, the agent receives an additional reward of 10.0. In cases where all goals are achieved, the agent receives an additional reward based on the length of the episode."(Sec. V.B) "we set N = 5, M = 15 in 20 × 20 grid"(Sec. V.B) 다만 이 보상은 FAS 알고리즘 자신이 설계한 것이 아니라 PP 벤치마크 태스크 고유의 보상 규칙을 그대로 쓴 것이며, 논문 자체는 "보상을 에이전트 수에 따라 스케일링"하는 문제를 전혀 다루지 않는다. 참고할 만한 점은 두 가지다. 첫째, FAS는 선택 에이전트 수 λ를 전체 n 대비 비율(최대 80%)로 캡핑한다 — "학습 샘플 수"를 n에 비례시키는 것이지 "보상 크기"를 n에 비례시키는 것은 아니므로 직접 적용되지는 않지만, "고정값이 아니라 n에 대한 비율/상한으로 파라미터를 설계한다"는 발상은 유비 수준에서 참고할 수 있다. 둘째, FAS는 선택된 에이전트들 사이에 중요도 가중치를 별도로 주지 않는다(균등 취급, 편향 방지 목적)고 명시하는데, 이는 우리의 individual_discovery_coef(공동 발견 시 지분을 1/기여자수로 나눔)와 설계 철학이 대조된다 — FAS는 의도적으로 차등화를 배제했고 우리는 의도적으로 지분을 나눈다.

### Hierarchical Reinforcement Learning for Swarm (2406.07877v2)

- 원문: `thesis/raw/Hierarchical Reinforcement Learning for Swarm (2406.07877v2).txt` (verified_from: raw_txt)

군집 추격-회피(pursuit-evasion) 문제를 계층형 RL(상위: 목표 할당 double-DQN, 하위: MADDPG 경로계획)로 풀며, pre-training+cross-training 2단계 학습법(ITM)으로 10~40대 규모에서 약 90% 승률을 달성한 논문(arXiv 2406.07877v2)이다. 이 논문은 이번 주제에서 가장 직접적인 근거를 여러 개 제공한다.

첫째, 팀 전체(최종 할당) 보상 rallo,2를 에이전트(pursuer) 수 I로 나누어 정규화한다: "rallo,2 = 1/I · E([xf])"(Section IV-A.1, Eq. 9), 그리고 "rallo = ω1 rallo,1 + (1 − ω1) rallo,2"(Eq. 10)로 결합한다. 이는 우리 team_delta_free_coef(팀 신규 탐사 셀 델타를 에이전트 수 n으로 나눠 배분)가 취하는 방식이 이 분야에서도 실제로 쓰이는 정당한 설계임을 뒷받침한다.

둘째, 논문이 스스로 "보상이 에이전트 수와 관련되어 있어 문제 규모가 커질수록 episode return이 점점 감소(악화)한다"고 명시적으로 인정한다: "Since the rewards of target allocation and path planning are related to the number of agents, the episode returns gradually decrease as the problem size of swarm confrontation increases."(Section V-B) 이는 우리 프로젝트가 현재 설계의 한계로 지목한 "고정값 free_cell_reward·frontier_utility_coef 등의 합이 에이전트 수에 따라 자연히 커진다"는 문제의식과 정확히 같은 현상이다. 다만 이 논문도 global allocation reward 하나(rallo,2)만 I로 정규화했을 뿐, path reward 합·rcapt 등 나머지 항은 정규화하지 않아 Table II/III에서 return 크기(음수 절댓값)가 에이전트 수에 따라 계속 커지는 모습이 남는다(UQ-HRL: -1177→-2093→-3071, V10→V15→V20, 승률 94%→90%→87%). 부분 정규화만으로는 부족하다는 반면교사 사례다.

셋째, 상위층 학습 보상 rtotal = H·rallo + Σ(1..H)rpath + rcapt는 "H스텝 동안 포획한 evader 수"라는 이벤트 카운트 기반 고정 보너스(rcapt)를 더하는 구조다: "rtotal = H · rallo + ΣH_1 rpath + rcapt, where rcapt is an additional reward equal to the number of captured evaders during these H time steps."(Section IV-C, Eq. 30) 우리 free_cell_reward(신규 발견 셀 1개당 고정 보상)·success_bonus와 유사한 "이벤트 카운트 기반 고정값" 패턴이지만, 이 rcapt 역시 에이전트 수로 정규화되지 않는다.

넷째, 장애물 회피 보상(ravo,1)과 이웃/동료 에이전트 회피 보상(ravo,2)을 별도 항으로 분리해 각기 다른 위협 반경과 상수 페널티를 부여한다: "ravo = ravo,1 + ravo,2. If pursuer i enters the threat zone of its nearest obstacle k ... ravo,1 = ... − rb ... if pursuer i enters the threat zone of its nearest neighbor ... ravo,2 = ... − rc ..."(Section IV-B.1, Eq. 17–19) 이는 우리 collision_wall_penalty/collision_agent_penalty 분리와 같은 설계 패턴을 뒷받침한다.

이 밖에 복수 pursuer가 같은 evader를 공유할 때 qj = 1-Π(1-qij)로 개별 포획확률을 결합해 공동 가치를 만드는 방식은, individual_discovery_coef와 다른 형태의 신용배분 대안(합/나눔이 아니라 확률적 결합)을 보여준다. 로봇 고장·통신 릴레이 내용은 없다(참고문헌 제목에 "relay selection and power optimization"이 있으나 본문 서술은 없어 인사이트로 채택하지 않았다).

### Joint Multi-Agent Reinforcement Learning and Message-Passing for Distributed Multi-UAV Network Management using Conflict Graphs

- 원문: `thesis/raw/Joint Multi-Agent Reinforcement Learning and Message-Passing for Distributed Multi-UAV Network Management using Conflict Graphs.txt` (verified_from: raw_txt)

NOMS 2025 단편논문으로, 불안정한 네트워크에서 CommNet 기반 CTDE MARL과 충돌그래프+메시지패싱을 결합해 일부 UAV만 중앙서버와 직접 통신하고 나머지는 이웃 UAV로부터 모델을 중계받는 알고리즘을 제안하고 N=6 UAV 단일 스케일에서 평가한다. 보상 함수(식 1)는 에이전트별 개인 보상만으로 구성되며 에이전트 수(N)에 대한 정규화·스케일링 항이 전혀 없다: "Rtotal_i = −(νeflg_i + τes_i + υedt_i) [Reward of energy consumption] + ψlog(nsrv_i) [Reward of surveillance]"(Sec. III, Eq. 1); "The reward is divided into energy consumption reward and surveillance reward."(Sec. III) 이·착륙/부양/데이터전송 에너지 소모에 대한 음의 페널티 합과, 감시한 유저 수에 로그를 취한 감시 유틸리티로만 이루어져 있고, 팀 전체 성과 항이나 협업 신용배분 장치는 없다. 감시 보상 항이 nsrv_i에 로그를 취한 형태(ψ·log(nsrv_i))인 점은 감시 대상 수에 대한 한계효용 체감을 반영한다 — 에이전트 수 정규화는 아니지만 "고정값 보상이 규모에 따라 선형으로 커지는" 문제를 비선형 변환으로 완화하는 예시다. 이 논문은 팀-레벨 보상 항 자체가 없다는 점에서, 우리가 지적한 "에이전트 수가 늘수록 고정값 보상 항의 합이 자연히 커진다"는 문제를 애초에 팀 보상을 쓰지 않는 방식으로 회피한 극단적 사례다.

### Multi-Agent Path Finding via Offline RL and LLM Collaboration

- 원문: `thesis/raw/Multi-Agent Path Finding via Offline RL and LLM Collaboration.txt` (verified_from: raw_txt)

USC의 Atasever 외(arXiv:2509.22130, 2025)는 오프라인 RL(Decision Transformer)로 분산 MAPF 정책을 학습하고, 목표 위치가 동적으로 바뀔 때만 GPT-4o를 5스텝 개입시켜 재적응을 돕는 하이브리드 프레임워크를 제안한다. 보상 함수는 에이전트 수와 무관한 고정 스칼라값이다(이동 -0.3, 대기 -0/-0.5(목표 위/밖), 충돌 -5, 목표달성 +20). 특히 이 논문은 "팀 전원이 완료하면 +20 보너스"를 추가하는 실험도 해봤지만 오히려 성능이 떨어져 원래(고정값만 쓰는) 버전을 채택했다고 명시한다: "At each time step, agents have the option to either wait or move in one of four directions (N/E/S/W) while receiving rewards as outlined: −0.3 for moving, (0/ −0.5) for waiting (on/off goal), −5 for collision, and +20 for reaching the goal." ... "We also created a modified version of the dataset in which agents receive an extra reward of +20 upon successfully completing an episode, (i.e. all agents reach respective goals). However, the DT model trained on this modified dataset demonstrated inferior performance compared to the model trained on the original version."(Method > Building Expert Trajectories & Training, Page 4-5) 즉 우리가 한계로 지목한 "고정값 보상이 에이전트 수 증가 효과를 반영하지 못한다"는 문제의식을 이 논문도 그대로 안고 있고, 단순히 팀-레벨 보너스를 얹는 해법은 오히려 역효과였다는 반증 사례이기도 하다. 또한 이 논문은 정교한 보상 항을 여러 개 설계(reward shaping)하는 대신, Decision Transformer의 return-conditioning 구조 자체가 장기·희소 보상의 신용 배분 문제를 흡수한다고 주장한다: "DT performs well without extensive reward engineering by conditioning on the desired return." / "The transformer architecture effectively addresses the credit assignment problem in long-horizon MAPF scenarios with positive rewards given only at the end."(Decision Transformer section, Page 3) 다만 이때의 credit assignment는 한 에이전트 궤적 내부의 시간축 문제이지, 에이전트 간 협업 신용 배분은 아니다. 평가 설계(맵 크기×에이전트 수×장애물 밀도×목표변경 비율, 720개 테스트 환경, 성공 에피소드만으로 충돌률 계산)는 우리가 만들 비교 프레임워크의 템플릿으로 참고할 만하다.

### Multi-agent Reinforcement Learning A (2312.10256v2)

- 원문: `thesis/raw/Multi-agent Reinforcement Learning A (2312.10256v2).txt` (verified_from: raw_txt)

Huh & Mohapatra의 MARL 종합 서베이(2312.10256v2)에서 보상설계·신용배분·평가방법론 관련 서술을 확인했다. 개별 에이전트별 보상을 정의하기 어려운 협조적 과제에서는 전원이 공유하는 단일(중앙집중) 보상을 쓰는 Dec-MDP 프레임을 표준으로 제시한다: "In certain multi-agent applications, it can be difficult to define individualized reward functions for each agent, but it may be trivial to define a single reward function for all agents... In such applications, we use the decentralized MDP (Dec-MDP), where a centralized reward function returns a collective score shared by all agents."(Section 3.2, "Reward Function") 우리 team_delta_free_coef(팀 전체 신규 탐사 셀 델타를 n으로 나눠 균등 배분)가 정확히 이 Dec-MDP식 공유보상 패턴에 해당함을 확인했다.

**(2차 서술)** 팀 단위 보상만 쓰면 상대적으로 덜 기여하는 에이전트가 아예 기여를 회피하도록 학습되는 "lazy agent problem"의 구체적 사례(축구팀 득점 보상)가 소개된다. 이는 서베이 자신의 결과가 아니라 Sunehag et al.[2017]/Hausknecht[2016]의 예시를 요약한 것이다: "consider the scenario of training a soccer team with the number of goals as the team's reward signal. If certain players are more proficient scorers than others, it becomes evident that when the less skilled player takes a shot, the outcome is less favorable on average. Consequently, the weaker player learns to avoid taking shots"(Section 4.2.3, "Exploration" 하위절, Sunehag et al. [2017] 인용)

보조 보상항(shaping)을 추가할 때는 원래 목표에 대한 "불변성(invariance)"을 유지해야 한다는 일반 원칙도 제시된다: "similar to potential functions, it is important to take caution when using such methods, as the behaviors of agents are highly dependent and influenced by the reward function, thereby it may be pivotal in some settings to maintain some level of invariance to these auxiliary reward signals."(Section 5.8, "Social Learning" > "Reward Shaping") 우리 설계처럼 coef 항(frontier_utility, path_length, social_margin_bonus, progress_coef 등)이 많아질수록 이 경고가 더 유효해진다. individual_discovery_coef는 서베이가 정리한 credit assignment의 두 갈래(difference reward / value factorization) 중 difference-reward 계열의 가장 초보적 형태에 해당하며, COMA식 counterfactual advantage나 VDN식 값 분해가 더 정교한 다음 단계로 제시된다. 이 서베이는 로봇 하드웨어 고장을 통신 릴레이 자원으로 동시에 인식/재활용한다는 아이디어를 전혀 다루지 않으며, "에이전트 수가 늘수록 고정값 항의 합이 커져 보상이 커버리지 난이도 완화 효과를 반영하지 못한다"는 우리의 문제의식과 정확히 대응하는 논의도 원문에서 찾지 못했다 — 가장 가까운 것은 팀 단위 공유보상이 유발하는 lazy agent problem 정도다.

### SGN-CIRL Scene Graph-based Navigation with Curriculum, Imitation, (2506.04505v1)

- 원문: `thesis/raw/SGN-CIRL Scene Graph-based Navigation with Curriculum, Imitation, (2506.04505v1).txt` (verified_from: raw_txt)

SGN-CIRL은 단일 로봇(Aloha, Isaac Sim) 내비게이션 논문으로, 3D 씬 그래프 표현 + SAC(RL) + 모방학습 + 커리큘럼학습을 결합했다. 매 스텝 여러 항을 합산하는 조밀(dense) 보상이 아니라, 두 서브태스크(각도오차 충족 → 거리오차 충족) 달성 여부만으로 값을 정하는 4단계 희소 보상을 쓴다: "Reward Design 1) If none of the subtasks are completed: reward = −2/10 2) If only one subtask is completed: reward = −1/10 3) If the second subtask is completed: reward = 2 4) If the time limit is exceeded or a collision occurs: reward = −5"(Sec. III-B, p.4) 단일 로봇 논문이라 "에이전트 수에 따른 보상 스케일링" 논의는 원문에 전혀 없다 — 이 논문은 우리가 지적한 문제를 다루지도, 반박하지도 않는다(애초에 해당 이슈가 발생하지 않는 세팅). 서브태스크 달성 여부에 따른 희소 보상이라는 대안적 보상 설계 철학 하나를 참고 사례로 남길 뿐이다.

### UAV SWARM PATH PLANNING WITH REINFORCEMENT (2106.02322v1)

- 원문: `thesis/raw/UAV SWARM PATH PLANNING WITH REINFORCEMENT (2106.02322v1).txt` (verified_from: raw_txt)

Puente-Castro 외(2021, arXiv:2106.02322v1)는 Q-Learning + 소형 2층 ANN으로 5x5~9x9 그리드 완전 커버리지를, 25개 실험(맵 크기×UAV 수 1-3대×글로벌/개별 ANN)으로 검증하며 글로벌(공유) ANN이 개별 ANN보다 우수함을 보였다. 이 논문의 셀 방문 보상은 "에이전트(UAV) 수"로는 전혀 스케일링하지 않고, 오직 "맵 크기"(rows, columns의 최댓값)로만 나눈다: "new cell reward = new cell base reward / (1 + max(rows, columns))"(Eq. 2, Section 3.2.3); "new cell base reward 358.74 / visited cell reward -31.14 / non-visitable cell -225.17"(Table 1) 즉 UAV 수가 늘어난다고 개별 보상을 줄이는 항이 없어, 팀 전체 보상 합은 커버리지가 쉬워지는 효과를 그대로 따라 커지는 구조다 — 우리 프로젝트가 한계로 지목한 것과 동일한 패턴이지만, 이 논문은 그 문제를 인식하거나 논의하지 않는다. 또한 보상 값(358.74, -31.14, -225.17 등)은 이론적 근거 없이 "사전 무작위 탐색"으로 가장 잘 되는 조합을 고른 것이라고 명시한다: "The choice of the selected reward values was made through an initial exploratory process."(Section 3.2.3) epsilon·감쇠율 등 다른 하이퍼파라미터도 같은 방식(사전 탐색)으로 정했다고 밝혀, 원칙에 기반한 보상 설계라기보다 경험적 튜닝임을 저자 스스로 인정한다. 각 UAV의 메모리 리플레이를 철저히 분리하고 "다른 UAV의 행동 정보는 노이즈이므로 저장하지 않는다"고 명시한 점은, 우리가 team_delta_free_coef/individual_discovery_coef로 여러 에이전트의 보상 신호를 섞는 것과 반대 방향의 선택이다. 25개 실험 그리드는 설정당 단일 런만 보고(다중 시드 평균 없음)했다고 스스로 밝힌 방법론적 약점이 있다.

### The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games

- 원문: `thesis/raw/The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games.txt` (verified_from: raw_txt)

MAPPO/IPPO(Yu et al., NeurIPS 2022 Datasets&Benchmarks)는 도메인별 알고리즘 수정 없이 파라미터 공유 PPO + 중앙집중형 critic만으로 MPE/SMAC/GRF/Hanabi 네 벤치마크에서 off-policy SOTA와 동등·우월한 성능을 보인다. 이 논문의 보상 정식화는 DEC-POMDP 표준형 그대로 R(s,A) 단일 공유 스칼라이며, 에이전트 수 n에 따라 보상을 나누거나 정규화하는 항이 명시적으로 존재하지 않는다: "R(s, A) denotes the shared reward function."(Sec 3.1) GRF 실험에서도 "팀 공유 보상 = 개별 에이전트 dense reward의 합"으로만 정의되고 팀 크기로 나누는 처리는 없다: "We utilize GRF's dense-reward setting in which all agents share a single reward which is the sum of individual agents' dense rewards."(Sec 4.4) 즉 이 논문의 벤치마크는 우리가 지적한 n-스케일링 문제에 대한 선례를 제공하지 못한다. 대신 보상 스케일 자체를 재설계하는 대신 "가치 함수 타깃의 러닝 평균/표준편차로 정규화"하는 value normalization(PopArt류)을 제안 1로 제시한다: "We find that using value normalization never hurts training and often improves the final performance of MAPPO significantly." / "In Spread, where the episode returns range from below -200 to 0, value normalization is critical to strong performance."(Sec 5.1) 이는 보상 함수 항을 손보는 것과 다른 층위(가치 타깃 정규화)의 보완적 해법이다.

**(2차 서술)** 관련연구 절에서 인용된 타 연구([25])는 COMA 같은 multi-agent policy-gradient 계열이 MADDPG·QMix에 뚜렷한 격차로 뒤진다고 보고한다: "[25] report that multi-agent PG methods such as COMA are outperformed by MADDPG and QMix [27] by a clear margin in the particle-world environment [23] and the StarCraft multi-agent challenge [28]."(Sec 2, Related Works) 이 논문 자신의 실험은 그 반례(적절히 튜닝된 PPO가 off-policy와 동등/우월)를 제시하며, 알고리즘 선택보다 구현·하이퍼파라미터 디테일이 성능을 더 좌우한다는 메시지를 던진다. SMAC의 "death masking"(죽은 에이전트를 ID 포함 고정 영벡터로 critic에 표현)은 ACTUATOR_FAILED 로봇을 정책/가치망 입력에서 어떻게 표현할지에 부분적으로 참고할 수 있으나, SMAC의 죽음은 완전 제거이지 릴레이로 재활용되는 것이 아니므로 유사성은 제한적이다.

### Coordinated Multi-Robot Exploration

- 원문: `thesis/raw/Coordinated Multi-Robot Exploration.txt` (verified_from: raw_txt, venue 미확인)

Burgard/Moors/Stachniss/Schneider의 결정론적 비용-효용 트레이드오프 기반 다중로봇 프론티어 탐사 조율 논문(RL 아님, 그리디 할당)이다. 목표 선택은 argmax(Ut′ − β·Vt′)로 효용과 비용의 가중합 트레이드오프이며, β∈[0.01,50] 구간에서는 탐사 시간이 거의 일정해 이 가중치에 상당히 둔감했고(실무에서는 β=1 고정 사용), β가 너무 크거나 0에 가까우면 성능이 저하됐다: "Experiments showed that the exploration time stays nearly constant if β ∈ [0.01, 50]. For bigger values of β the exploration time increases... If β is close to 0 the robots ignore the distance to be traveled which also leads to an increased exploration time. Therfore, β generally is set to 1 in our current implementation."(Section II-C) 이 논문의 핵심 결과(효용 할인 메커니즘 적용 시 49초, 비적용 시 35초 등 실측 비교)는 "고정값 보상만으로는 에이전트 수가 늘어도 중복 탐사를 막지 못할 수 있다"는 우리 문제의식을 오래전부터 실증적으로 뒷받침한다. 다만 이 논문의 효용 할인(Eq.1)은 "균등 n분할"이 아니라 "공간적 근접성 기반 비균등 할인"(거리가 멀수록 할인 약함, 장애물 있으면 0)이라 우리 team_delta_free_coef보다 더 정교하다. 로봇 고장은 실험은커녕 정의조차 하지 않고, "통신 범위 제약"과 뭉뚱그려 향후 과제로만 언급한다(Section VI). 통신두절 대응은 전적으로 수동적(서브팀별 독립 탐사 + 마지막 할당 기억)이며, 정상 로봇 일부를 정책적으로 릴레이 역할에 추가 배정하는 개념은 이 논문에 없다.

### Learning-based Resilient Dynamic Routing for Fault-Tolerant Robust LEO Satellite Networks

- 원문: `thesis/raw/Learning-based Resilient Dynamic Routing for Fault-Tolerant Robust LEO Satellite Networks.txt` (verified_from: raw_txt)

단일 신호(패킷)가 매 홉마다 K개 이웃 중 하나를 고르는 advantage actor-critic 기반 LEO 위성 라우팅(ARL-NTNR) 논문이다. 보상 함수를 "거리 기반 페널티(Rpath) + 큐 혼잡 페널티(Rqueue) + 성공/실패 터미널 보상(Rsuccess/Rfail)"의 가중합으로 구성하는 구조 자체는 우리 RewardConfig의 step_penalty/collision_penalty/frontier_utility_coef/success_bonus 조합과 형태상 비슷하다: "R (s (t) , a (t)) = c1Rpath + c2Rqueue + c3Rsuccess + c4Rfail"(Eq. 5); "Rpath = −∥C (nt) −C (a (t)) ∥2"(Eq.6); "Rqueue = wnt,a(t)"(Eq.7); "Rsuccess = 100" / "Rfail = −100"(Eq.8-9); "c1, c2, c3 and c4 are scaling factors that control the sensitivities of the agent to each loss."(Section III-A) 하지만 이 논문은 "패킷 하나가 매 홉마다 다음 노드를 고르는" 사실상 단일 에이전트 문제라서, 우리가 문제 삼는 "에이전트 수에 따른 고정값 보상 항의 스케일링"이라는 쟁점 자체가 등장하지 않는다 — Rsuccess=+100, Rfail=-100은 네트워크 규모나 홉 수와 무관하게 고정된 스칼라이며 이걸 여러 동시 에이전트로 나누거나 정규화하는 장치가 없다. 링크/위성 고장은 "즉시 음의 보상 후 에피소드 종료"로만 처리하며, 저자 스스로 복구시간 지표를 정의하지 않았다고 인정한다 — 이는 우리가 구현한 AgentStatus(고장)와 AgentRole(릴레이 역할)을 분리해 고장 로봇을 통신 자원으로 재활용하는 접근이 이 논문 대비 명백히 더 진전된 설계라는 대조군 역할을 한다.

## 2. 우리 설계와의 관계

### (1) 고정값 보상 항이 에이전트 수에 따라 자연히 커지는 문제(free_cell_reward/obstacle_cell_reward/frontier_utility_coef)

이 문제 자체는 이번에 읽은 여러 문헌에서 폭넓게, 하지만 대부분 인식되지 않은 채로 반복 확인된다. Hierarchical RL for Swarm은 "보상이 에이전트 수와 관련되어 문제 규모가 커질수록 episode return이 감소한다"고 스스로 인정하면서도 팀 보상 항 하나(rallo,2)만 정규화하고 나머지는 그대로 두어 Table II/III에서 여전히 규모에 따라 return이 커지는 모습을 보인다 — "부분 정규화로는 부족하다"는 직접적인 반면교사다. UAV Swarm Path Planning은 셀 방문 보상을 맵 크기로만 나누고 UAV 수로는 전혀 나누지 않아 같은 결함을 그대로 갖고 있으면서 문제 자체를 인식하지 못한다. Multi-Agent Path Finding via Offline RL and LLM Collaboration도 이동/대기/충돌/목표달성 보상이 전부 고정 스칼라이고, 오히려 팀-레벨 보너스를 추가했다가 성능이 나빠져 뺀 사례를 보고한다. FAS의 Predator-Prey 벤치마크 보상 역시 포식자 수와 무관한 고정값이다. 반대로 Joint Multi-Agent UAV 논문과 MAPPO/IPPO 논문은 각각 "팀 보상 자체가 없음"과 "DEC-POMDP 표준 단일 공유 스칼라, 정규화 없음"이라는 방식으로 이 쟁점을 아예 건드리지 않는다. 종합하면: 우리가 이 문제를 명시적으로 인식하고 team_delta_free_coef·individual_discovery_coef로 일부나마 대응하려는 것은 이 분야 문헌들 대비 앞선 문제의식이며, 동시에 "부분 정규화"의 위험(Hierarchical Swarm 사례)을 감안해 free_cell_reward/obstacle_cell_reward 같은 나머지 고정값 항도 재검토할 필요가 있다는 근거가 된다.

### (2) team_delta_free_coef(팀 지표를 n으로 나눠 배분)

Hierarchical RL for Swarm의 rallo,2 = (1/I)·E([xf])는 정확히 같은 형태(팀 지표를 에이전트 수로 나눔)로, 이 방식이 실제로 쓰이는 정당한 설계임을 뒷받침한다. MARL 서베이가 정의하는 Dec-MDP(개별 보상 정의가 어려울 때 전원이 공유하는 중앙집중 보상)도 team_delta_free_coef가 속하는 일반적 패턴을 확인해 준다. 다만 Coordinated Multi-Robot Exploration의 효용 할인(Eq.1)은 "균등 1/n"이 아니라 "목표 셀까지의 거리 기반 비균등 할인"으로 더 정교하며, 실제로 조율 유무에 따라 49초 대 35초의 실측 차이를 보였다 — team_delta_free_coef를 균등 분배에서 거리·근접성 기반 할인으로 발전시킬 여지를 시사한다.

### (3) individual_discovery_coef(동시 발견 시 1/기여자수 분배)

MARL 서베이는 이를 difference-reward 계열의 초보적 형태로 자리매김하며, COMA식 counterfactual advantage나 VDN식 값 분해를 더 정교한 다음 단계로 제시한다. Hierarchical RL for Swarm의 qj = 1-Π(1-qij)(다중 pursuer의 포획확률 확률적 결합)는 "합/나눔"이 아닌 "곱셈적 결합"이라는 대안적 신용배분 방식을 보여준다. 반면 FAS는 선택된 에이전트 사이에 의도적으로 차등을 두지 않는다(편향 회피 목적) — 우리와 반대 방향의 설계 철학이다. 어느 논문도 "동시 발견 시 1/기여자수 균등분배"라는 우리의 정확한 방식 자체를 실험적으로 검증하지는 않았지만, 이 방식이 속한 신용배분 계열(difference reward)이 문헌상 타당한 출발점이며 더 정교한 형태(COMA, VDN, 확률적 결합)로 발전할 여지가 있다는 점은 확인된다.

### (4) collision_wall_penalty / collision_agent_penalty 분리

Hierarchical RL for Swarm의 ravo,1(장애물 회피)과 ravo,2(이웃 에이전트 회피) 분리 — 각기 다른 위협 반경과 상수 페널티 — 는 우리 설계와 동일한 패턴이며 이를 직접 뒷받침한다.

### (5) success_bonus / 이벤트 기반 고정 보너스

Hierarchical RL for Swarm의 rcapt(H스텝 동안 포획한 evader 수)는 우리 success_bonus·free_cell_reward와 유사한 "이벤트 카운트 기반 고정값" 패턴이지만 이 역시 에이전트 수로 정규화되지 않는다. 더 직접적인 경고는 Multi-Agent Path Finding via Offline RL and LLM Collaboration에서 나온다 — 팀 전원 완료 시 +20 보너스를 추가했더니 오히려 성능이 나빠져 뺐다는 실측 결과는, 팀-레벨 완료 보너스를 단순히 얹는 것이 항상 안전한 해법은 아닐 수 있음을 시사한다. 우리 success_bonus(v2)가 이와 유사한 팀-레벨 완료 보너스라면, 이 결과를 위험 신호로 참고해야 한다.

### (6) 파라미터 공유 Masked IPPO 백본

두 문헌이 직접 뒷받침한다. MAPPO/IPPO 논문은 도메인 수정 없는 파라미터 공유 PPO + 중앙집중형 critic만으로 off-policy SOTA와 동등·우월한 성능을 낸다는 것이 핵심 결과이고, UAV Swarm Path Planning도 글로벌(공유) ANN이 개별 ANN보다 우수함을 보였다. 다만 UAV Swarm Path Planning은 각 UAV의 리플레이 메모리를 철저히 분리하고 "다른 UAV의 행동 정보는 노이즈이므로 저장하지 않는다"고 명시하는데, 이는 우리가 team_delta_free_coef/individual_discovery_coef로 여러 에이전트의 보상 신호를 섞는 것과 반대 방향의 선택이다 — 직접적 반박 실험은 아니지만, 크로스-에이전트 신호 결합이 학습을 불안정하게 만들 수 있다는 우려를 뒷받침하는 참고 사례로 볼 수 있다.

### (7) 여러 shaping 항의 상호작용 및 일반 경고

MARL 서베이의 shaping invariance 원칙("보조 보상 신호가 원래 목표를 과도하게 좌우하지 않도록 불변성을 유지해야 한다")은, coef 항(frontier_utility, path_length, social_margin_bonus, progress_coef 등)이 계속 늘어나는 우리 설계에 직접 적용되는 경고다. 또한 **(2차 서술)** MARL 서베이가 인용한 lazy agent problem(팀 보상만 쓰면 상대적으로 불리한 역할의 에이전트가 기여를 회피하도록 학습되는 현상, Sunehag et al. 예시)은, AgentRole=RELAY로 배정돼 이동을 자제해야 하는 로봇이 팀 보상만으로 충분한 유인을 받는지에 대한 우려를 제기한다. 다만 이는 원 서베이가 다른 논문을 요약한 서술이라 직접 검증된 것은 아니다.

### (8) 보완적 기법: 가치 정규화, 비선형 보상 변환

MAPPO/IPPO 논문이 제안한 value normalization(PopArt류)은 보상 함수 항 자체를 바꾸는 것과는 다른 층위(가치 타깃 정규화)에서 규모 변화로 인한 리턴 스케일 문제를 완화하는 보완적 기법이다. Joint Multi-Agent UAV 논문의 log(nsrv_i) 같은 비선형(체감) 변환은, free_cell_reward/obstacle_cell_reward(선형 고정값 합산)를 로그·포화 함수로 바꾸는 구체적 대안 아이디어로 참고할 수 있다.

## 3. 미확인/공백

| 우리 설계 요소 | 문헌 근거 상태 |
|---|---|
| free_cell_reward/obstacle_cell_reward를 로그·포화 함수 등 비선형으로 바꿀 때의 실제 효과 | 없음. 유사 사례(Joint Multi-Agent UAV의 log(nsrv_i))는 있으나, "발견 셀 1개당 고정 보상" 항목에 비선형 변환을 적용한 실험 자체는 어느 논문에도 없다. |
| individual_discovery_coef의 정확한 방식(동시 발견 시 1/기여자수 균등분배)이 실제로 효과적인지 | 없음. 같은 계열(difference reward)이 문헌상 타당하다는 근거는 있으나, "1/기여자수 균등분배" 방식 자체를 실험으로 검증한 문헌은 못 찾았다. |
| success_bonus(v2, 팀 커버리지 달성 보너스)의 효과 | 경고성 반증 있음. Multi-Agent Path Finding via Offline RL and LLM Collaboration에서 팀 전원 완료 보너스(+20) 추가가 오히려 성능을 낮췄다는 결과가 있어, 같은 방식이라면 위험 신호로 봐야 한다. |
| social_margin_bonus(에이전트 간 사회적 여유 거리 유지 보너스) | 없음. 근접 개념(회피 페널티 임계반경, ravo,2)은 있으나 "사회적 여유 유지에 대한 보너스" 형태를 직접 다룬 문헌은 없다. |
| progress_coef(목표 접근 진척 보상)의 구체적 근거 | 없음. 직접 다루는 논문을 찾지 못했다. |
| frontier_utility_coef·path_length_coef 등 여러 shaping 항이 동시에 있을 때의 상호작용/부작용 | 일반 원칙(MARL 서베이의 invariance 경고)만 있고, 우리 조합 자체를 실험적으로 검증한 문헌은 없다. |
| AgentRole=RELAY로 배정된 로봇이 팀 보상만으로 릴레이 역할 수행 유인을 충분히 받는지 | 없음(경고성 유사 사례만 있음). MARL 서베이의 lazy agent problem(2차 서술)이 우려를 제기하나, 릴레이 역할에 직접 적용해 검증한 문헌은 아니다. |
| team_delta_free_coef의 "균등 1/n 분배"와 Coordinated Multi-Robot Exploration의 "거리 기반 비균등 할인" 중 어느 쪽이 나은지 정량 비교 | 없음. 두 방식을 직접 비교한 실험은 없고, 후자가 더 정교한 대안이라는 것만 확인됐다. |
| Masked IPPO의 맵 전체 평탄화 전역 로짓([B, H·W])이 맵 크기에 따라 스케일링에 취약한지 | 직접 검증 없음. LEO 위성 라우팅 논문의 "고정 크기 K-이웃 국소 관측 vs 전역 GNN" 비판은 간접 시사일 뿐, Masked IPPO 자체를 검증한 것은 아니다. |
| 로봇 고장을 통신 릴레이 자원으로 동시에 인식/재활용한다는 아이디어(AgentStatus/AgentRole 분리) 자체 | 없음. 이번 11편 중 이 아이디어를 다룬 문헌은 없다(LEO 위성 논문·Coordinated Multi-Robot Exploration이 각자 다른 방식으로 고장/통신을 "회피"만 하는 대조 사례로 확인됨). |
