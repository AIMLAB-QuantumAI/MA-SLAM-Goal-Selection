# 에피소드 비교 평가 방법론 관련 문헌 정리

[관련 문헌 정리 v0.1](../../large_scale/REPORT_RELATED_WORK.md)은 ORCA/CBF/RRT 등 경로계획 알고리즘 위주로 정리한 별도 문서다. 이 문서는 그것과 주제가 겹치지 않으며, "에피소드 비교 평가 방법론"(에이전트 수·맵 크기·고장 상태·이동거리·소요시간별로 실험을 어떻게 설계하고 비교하는가, 그리고 RewardConfig의 보상 스케일링·신용배분·relay_policy의 고장 대응 설계가 문헌으로 뒷받침되는가)만 다룬다.

## 0. 확인 방법과 범위

이 문서의 근거는 "evaluation_methodology" 태그로 사전에 추출된 15편 논문의 인사이트 데이터(JSON)다. 그 데이터는 각 논문의 `thesis/raw/`에 있는 추출 텍스트(15편 전부 `verified_from: raw_txt`로 표시됨 — PDF 원문을 PyMuPDF 등으로 뽑은 raw 텍스트를 직접 읽어 확인했다는 뜻)를 근거로 만들어졌고, 초록이나 웹 검색 요약만 보고 판단한 항목은 없다. 다만 이 문서를 작성할 때는 `archive/papers/`의 PDF 원문이나 `thesis/raw/`의 텍스트를 다시 열어 대조하지 않았다 — 아래 인용·서술은 그 JSON의 `summary`/`insight`/`evidence`/`relation` 필드를 그대로 옮긴 것이며, 그 필드 자체의 정확성은 앞선 raw_txt 확인 작업에 의존한다. JSON에 없는 수치·서지사항은 적지 않았고, 15편 중 `secondary: true`로 표시된 항목은 없었다(모두 원논문 본문에서 직접 확인한 1차 서술).

## 1. 확인한 문헌

### A. `Decision Transformer Reinforcement.txt`

Decision Transformer(Chen, Lu 외, UC Berkeley/FAIR/Google Brain, arXiv:2106.01345)는 단일 에이전트 오프라인 RL을 causal Transformer(GPT)의 조건부 시퀀스 모델링(return-to-go·상태·행동 토큰)으로 재구성해 Atari·OpenAI Gym(D4RL)·Key-to-Door 벤치마크에서 CQL(TD학습)·BC와 비교한 논문이다.

이 논문의 실험 설계는 "한 축을 고정하고 나머지를 바꿔가며 동일한 표 포맷(평균±표준편차, 3 seed)으로 나란히 비교"하는 ablation 패턴을 일관되게 쓴다 — 컨텍스트 길이 K 유무(Table 5), 보상 밀도(dense vs. delayed/sparse, Table 7), 데이터 비율/정책 품질(%BC의 X% sweep, Table 3-4), 목표 return 크기(Fig. 4, extrapolation 테스트 포함)를 각각 별도 축으로 통제했다. "we report the mean and standard deviation of 3 seeds"(Section 4.1, Atari), "Table 5 shows that performance of Decision Transformer is significantly worse when K = 1"(Section 5.3), "Our results for delayed returns are shown in Table 7... While TD learning collapses, Decision Transformer and %BC still perform well"(Section 5.6)이 그 근거다. 다만 DT 자체는 멀티로봇·맵 크기·고장 상태를 축으로 다루지 않으므로, 참고 가치는 "축별 통제·평균±표준편차 표기"라는 표 설계 틀 자체에 한정된다.

### B. `Farthest_Agent_Selection_With_Episode-Wise_Observations_for_Real-Time_Multi-Agent_Reinforcement_Learning_Applications.txt`

FAS(Farthest Agent Selection) 논문은 보상 설계나 신용 배분이 아니라, QMIX 학습 시 매 에피소드마다 관측 다양성(분산)이 큰 에이전트 일부(λ명)만 골라 mixing/agent 네트워크 업데이트에 쓰는 계산량 절감 기법을 제안한다.

평가 설계는 에이전트 수·동질성/이질성이 다른 SMAC 4개 시나리오(8m: 대칭·동질 8명, 10m_vs_11m: 비대칭·동질, 3s5z: 대칭·2종 이질, MMM: 대칭·3종 이질)와 Predator-Prey(포식자 5, 먹이 15, 20x20 그리드, 최대 250스텝)를 교차시켰고, 동적 FAS(DFAS)가 시나리오별로 평균 몇 명을 선택했는지까지 수치로 보고한다(10m_vs_11m 평균 5.45명, MMM 평균 7.02명, 8m 평균 5.01명, 3s5z 평균 5.56명). "We selected environments evaluation under various conditions: symmetric-homogeneous agents (8m), asymmetric-homogeneous agents (10m_vs_11m), symmetric-2 heterogeneous agents (3s5z), and symmetric-3 heterogeneous agents (MMM)."(Sec. V.A), "In the 10m_vs_11m scenario, an average of 5.45 agents were selected, whereas in the MMM scenario, the number increased to an average of 7.02 agents."(Sec. V.A), "In the 8m and 3s5z scenarios, DFAS resulted in the selection of an average of 5.01 and 5.56 agents, respectively."(Sec. V.A), "we set N = 5, M = 15 in 20 × 20 grid and required that all prey be hunted within a maximum of 250 steps to proceed to the next episode."(Sec. V.B). 다만 이동거리·소요시간·고장 상태별 비교는 하지 않고 승률(win rate)과 선택 에이전트 수만 비교한다.

### C. `Hierarchical Reinforcement Learning for Swarm (2406.07877v2).txt`

군집 추격-회피(pursuit-evasion) 문제를 계층형 RL(상위: 목표 할당 double-DQN, 하위: MADDPG 경로계획)로 풀며, 확률적 앙상블 모델로 불확실성을 정량화해 두 계층의 상호작용 빈도를 적응적으로 조절하고, pre-training+cross-training 2단계 학습법(ITM)으로 10~40대 규모에서 약 90% 승률을 달성한 논문(arXiv 2406.07877v2, 실물 로봇 배치까지 검증)이다.

V10/V15/V20(10대10~20대20 에이전트) 세 규모에서 5개 방법(expert system, game theory, heuristic, DRL, 제안 HRL 및 HRL/IMVE 변종)을 episode return(Re.)·decision time(Ti., 초)·confrontation win rate(W.R., %) 3개 지표로 하나의 표(Table II)에 비교했다 — "The table gathers the episode returns (Re.), decision time (Ti.), and confrontation win rate (W.R.) of all methods."(Section V-C, Table II). 다만 장애물 개수(4개 vs 8개)를 바꿔가며 더 큰 규모(V25~V35)로 일반화 성능을 검증했을 뿐(Table III), 맵 크기(D1=40m, D2=20m, D3=30m)는 전 실험에서 고정이고 '이동거리(경로 길이)' 지표는 어디서도 측정하지 않으며 로봇 고장 상태에 대한 실험도 전혀 없다 — "we utilize the trained model to solve instances with eight obstacles in Table III. An increase in the number of obstacles leads to a decrease in path rewards, but has a very small effect on confrontation win rate."(Section V-F).

### D. `Joint Multi-Agent Reinforcement Learning and Message-Passing for Distributed Multi-UAV Network Management using Conflict Graphs.txt`

NOMS 2025 단편논문으로, 불안정한 네트워크에서 CommNet 기반 CTDE MARL과 충돌그래프+메시지패싱을 결합해 일부 UAV만 중앙서버와 직접 통신하고 나머지는 이웃 UAV로부터 모델을 중계받는 알고리즘을 제안하고 N=6 UAV 단일 스케일에서 CommNet/IAC/DQN 대비 성능을 평가한다.

성능 평가는 고정된 단일 스케일(N=6 UAV, M=25 유저, 1,200×1,200m 격자맵, 에피소드당 40스텝, 2,500 iteration)에서만 이루어졌다. "this experiment considers a 2-dimensional grid map of 1,200 × 1,200[m], with a mas consisting of N = 6 and M = 25 randomly distributed users... each episode consists of 40 steps"(Sec. IV), "comparing the proposed algorithm... over 2500 iterations with traditional CommNet, independent actor-critic (IAC), and deep Q-network (DQN)"(Sec. IV). 측정 지표는 Total Reward, Loss, Remaining Energy, Overlapped Area 4가지이며, 에이전트 수·맵 크기·고장 상태별 sweep이나 이동거리·소요시간 지표는 없다. 보고된 결과 규모도 구체적이다: 제안 알고리즘은 손실이 전통 CommNet의 약 1/3 수준이고, 잔여 에너지는 약 0.8, 중첩 면적은 0.4 미만으로 수렴해 전통 CommNet(0.5) 대비 약 10%p 낮다 — "Despite having the highest total reward, traditional CommNet shows about three times the loss of the proposed algorithm.", "converging to a value below 0.4... traditional CommNet... converges to 0.5. The difference in overlapped area between the proposed algorithm and CommNet is approximately 10%..."(Sec. IV).

### E. `LaCAM - Search-Based Algorithm for Quick Multi-Agent Pathfinding.txt`

LaCAM은 강화학습이 아닌 탐색 기반 완전(complete) MAPF 알고리즘으로, 보상 설계·협업 신용배분·고장/릴레이 개념은 전혀 다루지 않지만 평가 방법론은 셋 중 가장 풍부하다.

벤치마크 평가는 에이전트 수(맵별로 50 단위씩 증가)와 맵 크기·유형(12개 그리드, 32x32부터 1491x656까지, room/random/maze/warehouse/ost/lt/brc/orz 등)을 교차시켜 success rate·runtime(중앙값+최소/최대 범위)·cost(정규화된 이동비용) 세 지표를 동시에 보고한다. cost는 SOC(전체 에이전트 이동시간 합)를 시작-목표 쌍의 최단경로 거리 합으로 나눈 값으로, 절대 이동거리가 아니라 "최적 대비 얼마나 비효율적인가(sub-optimality 상한, 최솟값 1)"를 나타내는 정규화 지표다 — "'cost' represents SOC divided by the total distance of start-goal pairs...This score works as the upper bound of sub-optimality, where the minimum is one."(Fig. 2 caption). 특정 맵(warehouse-20-40-10-2-1)에서만 성능이 나쁘게 나온 이유를 규명하기 위해 저자는 별도의 '적대적 인스턴스'(좁은 통로에서 두 에이전트가 서로 자리를 바꿔야 하는 상황)를 설계하고 에이전트 수(2/4/6)를 늘려가며 고수준 탐색 반복 횟수가 128 → 23,907 → 287,440으로 폭증하는 것을 측정했다 — "The two maps differ in the width of corridors: the former is two while the latter is one."(Sec. 4.4, Table 2). 확장성 실험(최대 10,000 에이전트, 고정 맵 1개, 러닝타임 제한 1000초)과 내부 설계 선택 ablation(reinsert 연산 유무, PIBT 대신 그리디 생성기)도 별도 실험으로 분리해 동일한 3지표 세트를 재사용한다.

### F. `Multi-Agent Path Finding via Offline RL and LLM Collaboration.txt`

USC의 Atasever 외(arXiv:2509.22130, 2025) 논문으로, 오프라인 RL(Decision Transformer)로 분산 MAPF 정책을 몇 시간 만에 학습하고 목표 위치가 동적으로 바뀔 때만 GPT-4o를 5스텝 개입시켜 재적응을 돕는 하이브리드 프레임워크를 제안하고 정적/동적 환경 두 트랙으로 평가한다.

정적 환경 평가는 Pogema 벤치마크의 Random/Mazes 맵(17×17, 21×21 그리드)에서 에이전트 수를 {8,16,24,32,48,64}로 바꿔가며 SoC(모든 에이전트의 목표 도달까지 걸린 타임스텝 합)와 CSR(협조 성공률) 두 지표로 비교한다 — "The results in Figure-4 and Figure-5 are obtained by running tests on the maps consist of {17, 21}-size grid environments with varying numbers of agents {8, 16, 24, 32, 48, 64}."(Experimental Results > Stationary Environments). 동적 환경 평가는 맵 크기{20,40,80}×에이전트 수{8,16,32,64}×장애물 밀도{0,0.1,0.2} 조합으로 총 720개 테스트 환경을 만들고, 정해진 타임스텝(15/30/50번째)에 에이전트의 1/4 또는 1/2의 목표를 바꾼 뒤 성공률(SR)·makespan(MS)·충돌률(CR)을 비교한다(Table 2) — "The result, summarized in the Table 2, represent averages across 3 different obstacle density values and 60 environments (combinations of grid size, number of agents), resulting in a total of 720 test environments."(Experimental Results > Dynamic Scenario Adaptation). 충돌률은 "성공한 에피소드에서 발생한 충돌 수를 에피소드 길이(소요시간)로 나눈 값"으로 정의하고 실패한 에피소드의 충돌은 집계에서 제외한다 — "the collision rate is computed as the number of collisions among agents in a successful episode divided by the episode's duration. Collisions occurring in unsuccessful episodes are excluded from this calculation."(같은 절). 다만 '고장 상태' 축은 없고 다루는 변화는 '목표 위치 변경'뿐이며, 이동거리 자체는 집계하지 않고 makespan만 본다. Table 1은 PRIMAL(~20일, 380만 에피소드, 1300만 파라미터), DCC(~1일, 12.8만 에피소드, 100만 파라미터), 자사 DT(~3시간, 13.3만 에피소드, 130만 파라미터)를 훈련시간·훈련 에피소드 수·파라미터 수 3축으로 비교하는데, 이 수치들이 재현 실행인지 원 논문 값 인용인지는 본문에 명시되어 있지 않다.

### G. `Multi-agent Reinforcement Learning A (2312.10256v2).txt`

Huh & Mohapatra의 MARL 종합 서베이(2312.10256v2) 본문 전체(도입부~결론)를 읽고 보상설계·신용배분·평가방법론 관련 정의·타당화 서술을 확인했다.

MARL 성능 평가가 어려운 이유로 (a) 한 에이전트 정책의 성과가 다른 에이전트들의 정책과 얽혀 있어 개별 평가가 불명확한 점, (b) 사회적 행동(소통·협응의 질)을 정량화하는 편향 없는 지표를 만들기 어려운 점, (c) '가장 뒤처진 에이전트에 집중하는 egalitarian 기준' vs '전체 후생 합을 보는 utilitarian 기준'을 구분해야 한다는 점을 꼽는다 — "we can focus on more egalitarian criteria, ie. concentrating on the agents that are most struggling Zhang and Shah [2014] as opposed to an more utilitarian approach such as social welfare."(Section 4.2.4). Ad-hoc team-play 평가 지표로는 cross-play(새 팀 구성으로 바뀐 뒤 정적 성능을 매트릭스로 시각화)와 adaptation regret(새 팀 구성 성능을 기존 팀 구성 성능과 비교한 후회값)을 제시한다 — "there exist two popular metrics: cross-play and adaptation regret Nekoei et al. [2023]. Cross-play is a static measure of the performance of agents with their new teammates and is often visualized through a cross-play matrix."(Section 5.7).

### H. `SGN-CIRL Scene Graph-based Navigation with Curriculum, Imitation, (2506.04505v1).txt`

SGN-CIRL은 단일 로봇(Aloha, Isaac Sim) 내비게이션 논문으로 3D 씬 그래프 표현 + SAC(RL) + 모방학습(Dijkstra 경로 추종) + 커리큘럼학습을 결합해 성공률을 높였으나, 다중로봇 협업 신용배분·고장·통신 릴레이 요소는 전혀 다루지 않는다.

실험 비교 구조는 (a) 초기 거리오차 수준(2m/2.4m, 장애물 실험에서는 3m)과 (b) 장면 복잡도(단일 테이블의 단순 장면 vs 색깔벽 2개+테이블이 있는 복합 장면) 및 (c) 무작위 배치 장애물 개수(0~3개 의자)를 축으로 씬그래프 사용 여부별 성공률을 표(Table II, III)로 비교하는 방식이다 — "TABLE II COMPARISON OF EXPERIMENTAL RESULTS ... RL with scene graph 75% (+20%) [Success rate, Init. dist. error 2 m] 71% (+19%) [Init. dist. error 2.4 m] ... SGN-CIRL (scene) 84% (+17%) 81% (+22%)"(Sec. IV, Table II), "we complicated the appearance of the obstacle by swapping abstract shapes for chairs in two colors (red and black) and a random arrangement of 9 different configurations (Fig. 11), from 0 to 3 chairs on stage"(Sec. IV-E). Table III은 초기 거리오차 3m에서 씬그래프 없는 RL(21%) vs ground-truth 그래프를 쓴 SGN-CIRL(82%)을 비교한다. 에이전트 수나 로봇 고장 상태 축은 없지만, '조건별 성공률 비교표'라는 틀 자체는 참고할 만하다.

### I. `UAV SWARM PATH PLANNING WITH REINFORCEMENT (2106.02322v1).txt`

Puente-Castro 외(2021, arXiv:2106.02322v1) "UAV Swarm Path Planning with Reinforcement Learning for Field Prospecting" — Q-Learning + 소형 2층 ANN으로 5x5~9x9 그리드 완전 커버리지, 25개 실험(맵 크기×UAV 수 1-3대×글로벌/개별 ANN)에서 글로벌(공유) ANN이 개별 ANN보다 우수함을 보인다.

평가 설계는 맵 크기(5x5~9x9, 5종)×UAV 수(1~3대)×컨트롤러 구성(baseline/개별ANN/글로벌ANN)을 교차한 25개 실험, 실험당 30 에피소드로 구성된다. 지표는 (1) 해를 찾은 데 걸린 최소 실행시간(ET), (2) 유효행동 비율 PA=VA/TA(새 셀 발견 행동 비율, 경로 효율성의 대리 지표), (3) 맵 커버리지 비율 3가지다 — "To test the capabilities of the system proposed in this paper, 25 experiments have been designed. In each of them, the configuration of the ANNs, the number of UAVs, and the size of the map are changed."(Section 4.1). 다만 Table 3의 결과는 "여러 런을 평균 내는 계산/시간 비용 때문에" 설정당 단일 실행(single execution) 결과만 보고한다고 저자 스스로 명시한다 — "the results shown here are those obtained from a single execution due to the computational and time costs of averaging the results of multiple runs."(Table 3 caption). 또한 맵 크기가 커질수록 해를 찾는 데 필요한 시간이 "셀 개수의 증가보다 더 가파르게" 증가한다고 보고한다(특히 8x8 이상부터) — "The evolution of the time taken by a fixed number of UAVs to find the solution on different maps is highly dependent on the size of the map... it can be seen that the time curve shows more growth than the curve of the number of cells in a map."(Section 4.3). 즉 에이전트 수만 늘린다고 처리 속도가 선형적으로 개선되는 게 아니라 맵 크기와 에이전트 수의 상호작용이 비단조적(3대가 2대보다 느려지는 경우 존재)이다.

### J. `The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games.txt`

MAPPO/IPPO(Yu 외, NeurIPS 2022 Datasets&Benchmarks)는 도메인별 알고리즘 수정 없이 파라미터 공유 PPO + 중앙집중형 critic만으로 MPE/SMAC/GRF/Hanabi 네 벤치마크에서 off-policy SOTA와 동등·우월한 성능을 보이며, value normalization·critic 입력 구성·에폭수·클리핑·배치크기 5가지 구현 요인을 실증 분석한다.

배치 크기 ablation(Fig. 8, SMAC/GRF)은 평가 축을 '최종 성능(승률/성공률)'과 '목표 승률(SMAC 80·90%, GRF 60%)에 도달하는 데 필요한 환경 스텝 수(표본효율)' 두 가지로 동시에 보고한다 — "Red bars show the final win-rates. The blue bars show the number of environment steps required to achieve a strong win-rate (80% or 90% in SMAC and 60% in GRF) as a measure of sample efficiency."(Fig. 8 caption, Sec 5.5). SMAC 테스트베드 자체가 '에이전트 수 2~27명'에 걸친 다양한 맵을 표준 평가축으로 삼고 있고, Hanabi도 2~5인 실험을 나란히 보고한다 — "decentralized agents must cooperate to defeat adversarial bots in various scenarios with a wide range of agent numbers (from 2 to 27)"(Appendix B, SMAC). 공정 비교를 위해 저자들은 재구현한 MADDPG·QMix의 하이퍼파라미터 그리드서치 규모를 MAPPO/IPPO 튜닝과 동일하게 맞췄고, SMAC에서는 동일 환경 스텝 수 비교와 수렴까지 학습한 비교를 분리해 둘 다 보고한다 — "We re-implement MADDPG and QMix and tune each method using a grid-search... We ensure that the size of this grid-search is equivalent to the size used to tune MAPPO and IPPO."(Sec 4.1).

### K. `A Frontier-Based Approach for Autonomous Exploration.txt`

Yamauchi(1997)의 단일 로봇 프론티어 기반 탐사 논문 — '프론티어' 개념의 원조이나 RL·다중로봇·보상함수·고장/통신 개념은 전혀 없다.

평가는 단일 로봇, 실제 사무실 환경 2곳(23ft×20ft, 45ft×25ft)에서 총 탐사 소요시간(약 30분, 개선판은 15분)만을 지표로 삼는다 — "explored the adjacent office (23 feet x 20 feet) thoroughly... The total time required was about half an hour. An improved version of this system can map the same office in about fifteen minutes... Although the total area is larger (45 feet x 25 feet), the robot was able to map the open spaces quickly, mapping the entire environment in about half an hour."(Sec 3.0, Experiments). 에이전트 수 축, 고장 상태 축, 에이전트별 이동거리 분해는 전혀 없다(단일 로봇 논문이라 애초에 해당 축이 존재할 수 없다).

### L. `Coordinated Multi-Robot Exploration.txt`

Burgard/Moors/Stachniss/Schneider의 결정론적 비용-효용 트레이드오프 기반 다중로봇 프론티어 탐사 조율 논문(RL 아님, 그리디 할당)이다(venue 미확인).

3종 맵(unstructured/office/corridor, Fig.8)과 로봇 수(최대 20대, Fig.9)를 교차한 시뮬레이션을 맵·로봇수·전략(비조율/조율/무작위탐색) 조합마다 45회씩 반복하고 탐사완료시간(분)을 5% 신뢰구간과 함께 비교했다 — "For each environment and each number of robots we performed 45 different simulation experiments for each strategy... The error bars indicate the 5% confidence level."(Section IV-C). 통신제한 실험은 로봇 수(1~5)×통신범위(7단계)×45회 반복으로 별도 설계했다 — "For different numbers of robots (1-5) and seven different communication ranges, we carried out 45 simulation runs."(Section IV-D). 실제 로봇 2대 비교 실험(14m×8m 환경)에서는 비조율 탐사가 49초(한 로봇이 혼자 전부 탐사하고 다른 로봇은 기여 없음), 조율 탐사가 35초로 완료됐다 — "The overall time needed to complete the exploration was 49 seconds in this case... robot 2 explores the whole environment on its own while robot 1 does not contribute anything."/"This run lasted 35 seconds."(Section IV-B). 다중로봇 실험에서 '한 로봇이 일을 다 하고 나머지는 놀았다'는 실패 양상을 구체적 수치로 제시한 사례다.

### M. `Frontier-Based Exploration Using Multiple Robots.txt`

Yamauchi(1998) "Frontier-Based Exploration Using Multiple Robots" 원문 전체를 읽었다. RL 이전의 규칙 기반 프런티어 탐사 논문이라 보상설계·신용배분 관련 내용은 없다.

이 논문은 실물 로봇 2대, 약 50ft×50ft(세 개의 방) 단일 실내 환경에서 진행한 한 차례의 사례연구(질적 시연)만 보고하며, 저자들 스스로 결론(Future Work)에서 "서로 다른 다중로봇 탐사 전략들의 성능을 비교하는 정량적 실험"을 앞으로 할 일로 남겨두었다고 명시한다 — "We also plan to investigate the tradeoffs associated with more explicit coordination between robots, and to conduct quantitative experiments comparing the performance of different multirobot exploration strategies."(Section 7, CONCLUSIONS AND FUTURE WORK), "Experiments were performed in an indoor environment, roughly 50 feet by 50 feet, consisting of three rooms."(Section 5, EXPERIMENTS). 즉 에이전트 수·맵 크기·고장 상태별 정량 비교는 1998년 이 논문이 이미 지적한 공백이며, 지금도 메워지지 않은 채로 남아 있었다는 것을 이 조사가 다시 확인해 준다.

### N. `Multi-Agent Cooperation via Graph Convolutional Reinforcement Learning.txt`

IEEE ICTC 2025의 3쪽 짧은 논문으로, GAT 기반 GCRL이 "통신/관측 반경 내 에이전트만 연결되는 그래프"로 부분 통신 제약을 모델링해 MAgym TrafficJunction10-v0(고정 10대 차량) 한 가지 설정에서 MADDPG·CommNet보다 높은 정규화 보상을 얻었다고 보고한다.

실험 설계는 MAgym TrafficJunction10-v0(고정 10대 차량) 단일 시나리오에서 MADDPG·CommNet 대비 정규화 보상을 비교(Table I, Fig. 3)한 것과 GNN 레이어 수에 대한 민감도 분석(Fig. 4) 두 가지뿐이다 — "For the comparison, this paper selects representative MARL algorithms MADDPG and CommNet... the proposed GCRL achieves 82.9% and 72.3% higher performance compared to MADDPG and CommNet, respectively."(Sec. IV-B); Table I 수치는 MADDPG -130.7 / CommNet -83.1 / GCRL -22.3이다. 에이전트 수·맵 크기·고장 상태·이동거리·소요시간을 축으로 한 비교는 전혀 없어, 우리가 만들려는 다축 비교 프레임워크에 견주면 참고할 기법이라기보다 더 확장해야 할 대조 사례에 가깝다.

### O. `Learning-based Resilient Dynamic Routing for Fault-Tolerant Robust LEO Satellite Networks.txt`

단일 신호(패킷)가 매 홉마다 K개 이웃 중 하나를 고르는 advantage actor-critic 기반 LEO 위성 라우팅(ARL-NTNR) 논문으로, 그리드형/스타형 토폴로지×네트워크 규모×5개 베이스라인으로 수렴분산·경로손실·큐지연을 비교한다.

평가 프레임워크는 '토폴로지 종류(그리드형/스타형) × 네트워크 규모(소형/대형) × 알고리즘(DQN, REINFORCE, A3C, PPO, GNN, 제안기법)' 3중 조합으로 짜여 있고, 지표는 (1) 수렴 후 정규화 보상의 분산(마지막 5회 결과로 계산, 안정성 지표), (2) 평균 경로손실(거리 기반), (3) 평균 큐 지연(혼잡 기반) 세 가지로 분리되어 있다 — "this article considers two types of graphs, which are grid-type and star-type... the size of the grid-type network is set to 5 × 5 and 10 × 10... five comparison methods are employed: 1) deep Q-network (DQN); 2) reinforce; 3) asynchronous advantage actor–critic (A3C); 4) proximal policy optimization (PPO); and 5) GNN."(Section IV-A), "Tables III and IV show the variances of the normalized rewards after the convergence... the proposed ARL-NTNR shows the minimum variance in both settings, proving the stable convergence of the algorithm."(Section IV-B). 다만 이 논문은 '에이전트(로봇) 수'를 변수로 전혀 다루지 않는다 — 다루는 것은 오직 '그래프 노드 수(네트워크 규모)'이며, 동시에 활동하는 에이전트가 여럿인 상황 자체가 없다.

## 2. 우리 설계와의 관계

### 2.1 에이전트 수·맵 크기·고장 상태·이동거리·소요시간 비교 프레임워크

15편의 relation 서술을 종합하면, 현재 `REPORT_SCALE_BENCHMARK.md`가 에이전트 수(4~128)별 처리 속도만 측정하는 것보다 훨씬 풍부한 프레임을 참고할 수 있는 선례가 여럿 있다. E(LaCAM)의 벤치마크 설계(에이전트 수×맵 크기/유형 교차, success rate·runtime·정규화 이동비용 3지표, 특정 실패 패턴을 겨냥한 '적대적 인스턴스' 별도 설계)가 가장 풍부한 템플릿이다. C(Hierarchical Swarm)의 Table II/III(에이전트 수별 episode return·decision time·win rate 3지표 + 소규모 학습 후 대규모 일반화 테스트), F(MAPF Offline RL+LLM)의 Table 2(맵 크기×에이전트 수×장애물 밀도×목표변경 비율에 따른 성공률/makespan/충돌률, 충돌률을 "성공 에피소드의 충돌수/에피소드 길이"로 정의하고 실패 에피소드는 제외하는 규칙), J(MAPPO/IPPO)의 최종성능+임계승률 도달 스텝수 이중 지표와 에이전트 수 2~27명 범위 비교, G(MARL 서베이)의 cross-play matrix·adaptation regret·egalitarian/utilitarian 구분, O(LEO 위성 라우팅)의 '토폴로지×규모×알고리즘'별 수렴안정성/경로손실(이동거리 대응)/큐지연(소요시간 대응) 분리 보고, L(Coordinated Multi-Robot Exploration)의 '맵×로봇수×전략별 45회 반복 + 5% 신뢰구간' 및 통신범위 축이 모두 같은 방향의 선례다.

반면 이 축들을 다 갖춘 논문은 없다. B(FAS), H(SGN-CIRL), I(UAV Swarm RL), K·M(Yamauchi 두 편), N(GCRL)은 조건별 비교표라는 틀만 제공할 뿐 우리가 채워야 할 축(에이전트 수, 고장 상태, 이동거리)의 구체적 내용은 갖고 있지 않다. I는 특히 "맵이 커질수록 소요시간이 셀 수 증가보다 가파르게 증가하고, 에이전트 수가 늘어도 항상 빨라지는 건 아니다"라는 비단조적 상호작용을 실측으로 보여줘, `REPORT_SCALE_BENCHMARK.md`가 맵 크기 축 없이 에이전트 수만 보는 현재 상태의 한계를 시사한다. I는 또한 다중 시드 평균 없이 설정당 단일 실행만 비교했다는 방법론적 약점을 스스로 인정하는데, 이는 우리가 명시적으로 피해야 할 반면교사다.

### 2.2 RewardConfig — 고정값 보상의 에이전트 수 스케일링 문제

우리가 지목한 한계(free_cell_reward·frontier_utility_coef 같은 고정값 보상항의 합이 에이전트 수가 늘수록 자연히 커진다)를 가장 직접적으로 뒷받침하는 것은 I와 C다. I(UAV Swarm RL)의 보상 구조(Eq.2, Table 1)는 UAV 수와 무관하게 고정값/맵 크기로만 스케일링되어 정확히 같은 문제를 안고 있으면서도 저자들이 이를 인식조차 못 했다. C(Hierarchical Swarm)는 한 걸음 더 나아가 global allocation reward `rallo,2 = (1/I)·E([xf])`를 에이전트 수 I로 나누는 정규화를 실제로 적용했다는 점에서 우리 team_delta_free_coef(팀 델타를 n으로 균등분배)식 접근이 이 분야에서 정당한 설계임을 보여준다. 그러나 C도 path reward·rcapt 등 나머지 항은 정규화하지 않아 Table II/III에서 여전히 return 크기가 에이전트 수에 따라 커지는(-1177→-2093→-3071) 모습을 보인다 — 부분 정규화만으로는 부족하다는 반면교사이자, 우리가 free_cell_reward·frontier_utility_coef 전체를 정규화 대상으로 재검토할 근거다.

D(NOMS)는 팀-레벨 보상 항 자체를 쓰지 않는 극단적 회피 사례이며, 대신 log(n_srv_i) 같은 체감 효용(비선형) 변환을 쓴다 — 고정값·선형 합산 대신 로그·포화 함수로 바꾸면 규모에 따라 무한정 커지는 것을 완화하는 대안이 될 수 있다는 참고점이다. F(MAPF Offline RL+LLM)는 "팀 전원 완료 보너스"를 추가했다가 오히려 성능이 나빠져 뺐다는 실측 결과를 보고하는데, 이는 팀-레벨 보상 항을 얹는 것이 항상 안전한 해법은 아닐 수 있다는 경고다. A(Decision Transformer)는 "목표 return 조건화가 악용될 수 있다"는 일반적 경고 외에는 이 문제에 대한 근거를 주지 않는다.

### 2.3 신용배분(individual_discovery_coef, team_delta_free_coef)

G(MARL 서베이)는 credit assignment를 difference reward / value factorization 두 갈래로 정리하는데, 우리 individual_discovery_coef(동시 발견 시 지분을 1/기여자수로 나눔)는 difference-reward 계열의 가장 초보적 형태에 해당하고, COMA식 counterfactual advantage나 VDN식 값 분해가 더 정교한 다음 단계로 제시된다. C의 qj = 1-Π(1-qij)(복수 pursuer가 같은 evader를 공유할 때 개별 포획확률을 결합하는 방식)는 팀 보상을 여러 에이전트 기여의 곱/합으로 구성하는 대안적 방법으로 참고할 수 있다. L(Coordinated Multi-Robot Exploration)의 Eq.1(공간적 근접성 기반 비균등 할인, 거리가 멀수록 할인 약함, 장애물 있으면 0)은 우리의 균등 n분할보다 더 정교하며, 향후 frontier_utility_coef 항에 "이미 할당된 목표 셀과의 거리 기반 효용 할인"을 참고할 수 있다.

반대로 B(FAS)는 선택된 에이전트들 사이에 중요도 가중치를 별도로 주지 않는다고 명시한다(균등 취급, 편향 방지 목적) — 이는 individual_discovery_coef의 지분 분배와 대조되는 설계 철학(편향 회피 vs 정밀한 신용 배분)이다. J(MAPPO/IPPO)는 별도 counterfactual 메커니즘 없이도 강력한 성능을 낸다는 점에서, 팀 크기가 커질수록 중앙집중형 critic(전역 정보)의 이점이 커진다는 관찰과 함께 individual_discovery_coef 같은 추가 신용배분 항이 실제로 필요한지, 혹은 team_delta_free_coef 같은 전역 정보 기반 항으로 충분한지를 비교 실험해볼 근거가 된다. A는 self-attention 기반 신용배분이 '시간축'(단일 에이전트의 장기 지연보상) 문제이지 '에이전트 간' 신용배분이 아니라는 점을 스스로 명확히 해, 우리 individual_discovery_coef·team_delta_free_coef와는 다른 축의 문제임을 구분해서 봐야 한다.

### 2.4 relay_policy — AgentStatus/AgentRole 분리와 고장 로봇의 이중 인식

가장 가까운 접점은 D의 conflict-graph+message-passing relay 구조("일부 로봇만 서버와 직접 통신, 나머지는 이웃이 중계")로, 우리 relay_policy의 AgentRole=RELAY, comm 모듈의 통신 그래프와 방향이 같다. 다만 메커니즘은 다르다 — D의 relay 선택은 무선 간섭 회피 링크 스케줄링(최대가중 독립집합, MWIS)이고, 우리 GreedyCDSPolicy는 그래프 연결성(연결 지배집합) 기반이라 목적함수 자체가 다르다. 결정적으로 D는 로봇 하드웨어 고장을 전혀 다루지 않는다 — relay는 순전히 무선 연결 불안정성 때문에 생기며, AgentStatus(고장 사실)/AgentRole(릴레이 역할) 분리나 "고장 로봇을 장애물이자 통신 노드로 동시에 재활용"하는 이중 역할 개념에 대응하는 내용이 없다.

O(LEO 위성 라우팅)는 고장/링크단절을 "즉시 음의 보상 후 에피소드 종료"라는 회피 전용 방식으로만 다루고, 저자 스스로 복구시간 지표를 정의하지 않았다고 인정한다 — 이는 우리의 AgentStatus/AgentRole 분리가 이 논문 대비 명백히 더 진전된 설계라는 근거로 쓸 수 있는 대조군이다. L(Coordinated Multi-Robot Exploration)은 "로봇 고장"을 실험은커녕 정의조차 하지 않고 "통신 범위 제약"과 뭉뚱그려 향후 과제로만 언급하며, 통신두절 대응도 전적으로 수동적(서브팀별 독립 탐사 + 마지막 할당 기억)이다 — 우리처럼 정상 로봇 중 일부를 정책적으로 릴레이 역할에 "추가 배정"하는 개념(AgentRole/RelayAssignmentPolicy, GreedyCDSPolicy)은 L에 없다. M(Yamauchi 1998)은 스캔 시점에 다른 로봇을 일시적 장애물로 표시했다가 재스캔 시 지우는 메커니즘을 쓰는데, 이는 로봇을 상태에 따라 장애물이자 통신 노드로 동시에 인식한다는 우리 설계의 아주 먼 원형적 참고 사례 정도로만 볼 수 있다. N(GCRL)은 "통신/관측 반경 내 에이전트만 연결되는 그래프"라는 통신 그래프 발상 자체는 comm 모듈과 통하지만, 로봇 고장 개념이 전혀 없고 GNN 레이어 수(정보 전파 홉수)를 늘릴수록 오히려 성능이 떨어지고 "다른 에이전트 정보가 중복될 수 있다"는 결과는 GreedyCDSPolicy로 릴레이 백본을 과도하게 확장할 때 정책 학습에 부담이 될 수 있다는 조심스러운 참고 신호다.

## 3. 미확인/공백

이번에 읽은 15편 논문으로는 아래 항목들을 문헌으로 뒷받침하지 못했다. 우리 설계 문서(RewardConfig, relay_policy)에는 있지만 근거를 찾지 못한 부분이다.

| 우리 설계 요소 | 문헌 근거 상태 |
|---|---|
| 로봇 고장을 장애물이자 통신 릴레이로 동시에 인식하는 AgentStatus/AgentRole 이중 인식 | 직접 전례 없음. D(무선 relay, 메커니즘이 MWIS로 다름), O(고장=즉시 음의 보상+에피소드 종료, 이중 인식 없음), L(통신범위 제약만, 로봇 고장 미정의), M(로봇을 일시적 장애물로만 인식, 릴레이 개념 없음)이 근접 사례일 뿐 |
| 고장 상태(fault state)를 독립 축으로 삼은 에이전트 수×맵 크기×고장 비교 프레임워크 | 없음. 15편 중 고장 상태를 실험 축에 넣은 논문이 전무함 |
| 고장 로봇의 몫을 다른 로봇에게 재분배하는 신용배분(고장 대응 credit reassignment) | 없음. G의 credit assignment 분류(difference reward/value factorization)에도 고장 대응 사례는 없음 |
| 에이전트별 이동거리(경로 길이) 자체를 직접 지표로 측정 | 대부분 부재. E(LaCAM)의 정규화 cost(SOC/최단거리)가 가장 가까운 대리 지표, I는 유효행동비율(PA)로 간접 추정, F는 makespan(소요시간)만 측정 |
| free_cell_reward/frontier_utility_coef 같은 고정값 보상항을 에이전트 수(n)로 전면 정규화하는 근거 | 부분적 근거만 있음. C가 global allocation reward 한 항만 1/I로 정규화(나머지 항은 미정규화, 한계를 스스로 드러냄), D는 팀 보상 자체를 안 쓰는 회피형 해법 |
| individual_discovery_coef(공동 발견 시 1/기여자수 분배)와 동일한 방식의 직접 선행사례 | 없음. B(FAS)는 오히려 의도적으로 균등 취급(차등 없음)을 선택했고, C의 qj=1-Π(1-qij) 결합은 발상은 유사하나 수식이 다름 |
| 팀 평균(utilitarian)과 별개로 최약체 로봇 기준(egalitarian) 지표를 함께 보고하는 관행의 실제 적용 사례 | G가 개념(utilitarian vs egalitarian, cross-play matrix)만 제시했을 뿐, 실제 실험에 적용한 사례는 15편 중에 없음 |
| 맵 크기를 명시적 sweep 축으로 삼는 관행 | 혼재. E, F, I는 맵 크기를 축으로 삼지만 C, D, N은 맵 크기를 고정하고 다른 축만 바꿈 |
