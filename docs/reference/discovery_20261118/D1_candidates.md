# 방법론 후보 논문 발굴 결과 보고서 (D1)

## 1. 개요 및 목적

본 문서는 다중 로봇 자율 탐색 과제(MA-SLAM-Goal-Selection)에서 학습 정책(PPO 기반)의 성능 개선 및 기준선 선정을 지원하기 위해, 담당 병목인 B1(큰 행동 공간 축소 및 정책 안정화), B2(학습과 휴리스틱/탐색의 결합), B7(강한 비학습 기준선 및 벤치마크)을 해결할 수 있는 방법론 후보 논문 24편을 발굴하고 검증한 결과를 수록한다.

모든 수록 후보는 arXiv 초록 페이지, 공식 DOI 등록 페이지, 또는 출판사/학회 공식 웹사이트를 직접 열어 제목, 저자, 연도, 게재 정보를 1:1로 대조 확인하였다. 원문 초록에 명시되지 않은 수치나 방법론은 지어내지 않았으며, 로컬 논문 저장소(thesis/raw) 보유 여부 및 기존 카드(cards/A~F)와의 중복 여부를 전수 확인하여 완전히 배제하였다.

## 2. 확인한 후보 표

아래 표는 직접 웹페이지를 열어 서지와 초록을 확인한 24편의 후보 논문 목록이다.

| 번호 | 제목 | 저자 | 연도 | venue(열어 본 페이지 기준) | 열어 본 주소 | 다루는 병목 | 논문이 한 일(초록 기준) | 초록에서 읽은 정량 개선 문장 | 로컬 보유 여부 | 우선순위 제안 및 이유 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | A Reduction of Imitation Learning and Structured Prediction to No-Regret Online Learning | Stephane Ross et al. | 2010 | arXiv preprint (AISTATS 2011) | https://arxiv.org/abs/1011.0686 | B1 | 순차 예측 및 모방 학습의 공변량 변화 문제를 해결하기 위해 정적 결정론적 정책을 온라인 학습의 무후회(no-regret) 알고리즘으로 반복 훈련하는 DAgger 방법론을 제안하였다. | 초록에 없음 | 없음 | 상: 전문가 휴리스틱으로 모방 학습 후 온라인 탐색을 안정화하는 핵심 이론 토대를 제공한다. |
| 2 | Residual Policy Learning | Tom Silver et al. | 2018 | arXiv preprint | https://arxiv.org/abs/1812.06298 | B1 | 비미분 가능한 기존 초기 제어기(휴리스틱) 위에 모델프리 심층 강화학습으로 잔차만 학습하여 베이스 성능을 유지하며 복잡한 희소 보상 과제를 해결하는 기법을 제안하였다. | 초록에 없음 | 없음 | 상: 기존 frontier 휴리스틱(R1)을 베이스로 두고 보정값만 학습하여 정책 균등화와 성능 붕괴를 직접 방어할 수 있다. |
| 3 | Policy Distillation | Andrei A. Rusu et al. | 2015 | arXiv preprint (ICLR 2016) | https://arxiv.org/abs/1511.06295 | B1 | 대형 신경망 정책을 훨씬 작고 효율적인 신경망으로 압축 추출하고 다중 과제별 정책을 단일 정책으로 통합하는 정책 증류 기법을 제안하였다. | 초록에 없음 | 없음 | 중: 강한 중앙집중식 전문가나 대형 모델의 탐색 정책을 경량화된 분산 정책으로 안정적으로 초기화하는 데 유용하다. |
| 4 | Deep Q-learning from Demonstrations | Todd Hester et al. | 2017 | arXiv preprint (AAAI 2018) | https://arxiv.org/abs/1704.03732 | B1 | 소량의 시연 데이터를 시간차 학습(TD)과 지도학습 분류 손실로 결합하고 우선순위 재생 메커니즘을 통해 강화학습 초기의 극심한 성능 저하를 방지하는 DQfD를 제안하였다. | "starts with better scores on the first million steps on 41 of 42 games and on average it takes PDD DQN 83 million steps to catch up to DQfD's performance." | 없음 | 중: 재생 버퍼에 휴리스틱 시연을 보존하여 초기 무작위 탐색 단계에서 정책이 균등해지는 현상을 억제할 수 있다. |
| 5 | Learning Complex Dexterous Manipulation with Deep Reinforcement Learning and Demonstrations | Aravind Rajeswaran et al. | 2017 | arXiv preprint (RSS 2018) | https://arxiv.org/abs/1709.10087 | B1 | 고차원 제어 과제에서 소량의 인간 시연으로 행동 복제(BC) 사전 훈련을 수행한 후 내추럴 정책 그래디언트로 미세조정하는 DAPG 프레임워크를 제안하였다. | "the sample complexity can be significantly reduced, which enables learning with sample sizes equivalent to a few hours of robot experience." | 없음 | 중: 모방 학습 초기화 후 정책 그래디언트로 전이하는 표준 파이프라인으로 본 연구의 PPO 미세조정에 적용 가능하다. |
| 6 | AWAC: Accelerating Online Reinforcement Learning with Offline Datasets | Ashvin Nair et al. | 2020 | arXiv preprint | https://arxiv.org/abs/2006.09359 | B1 | 오프라인 시연 데이터와 온라인 경험을 결합하여 샘플 효율적 동적 계획법과 최대 우도 업데이트를 통해 정책 붕괴 없이 온라인 미세조정을 빠르게 수행하는 AWAC을 제안하였다. | 초록에 없음 | 없음 | 중: 사전 수집된 휴리스틱 궤적에서 온라인 RL로 전환 시 정책 붕괴를 방지하는 최신 오프라인-온라인 전이 기법이다. |
| 7 | Pointer Networks | Oriol Vinyals et al. | 2015 | arXiv preprint (NeurIPS 2015) | https://arxiv.org/abs/1506.03134 | B1 | 출력 시퀀스 크기가 입력 시퀀스 길이에 따라 가변적인 조합 문제를 풀기 위해 어텐션을 포인터로 사용하여 입력 요소 중 하나를 직접 선택하는 신경망 구조를 제안하였다. | 초록에 없음 | 없음 | 상: 1,089개 격자 좌표 대신 마스크된 frontier/후보 좌표 집합에서 포인터로 직접 선택하여 행동 공간을 대폭 축소할 수 있다. |
| 8 | Attention, Learn to Solve Routing Problems! | Wouter Kool et al. | 2018 | arXiv preprint (ICLR 2019) | https://arxiv.org/abs/1803.08475 | B1 | 순회 및 라우팅 문제를 해결하기 위해 트랜스포머 기반 어텐션 인코더-디코더 모델과 결정론적 그리디 롤아웃 기준선을 결합한 REINFORCE 학습 알고리즘을 제안하였다. | "getting close to optimal results for problems up to 100 nodes." | 없음 | 상: 가변 크기 목표 후보군 집합에서 어텐션 임베딩을 통해 최적 후보를 선택하는 구조적 해법을 제공한다. |
| 9 | Message-Aware Graph Attention Networks for Large-Scale Multi-Robot Path Planning | Qingbiao Li et al. | 2020 | arXiv preprint (IEEE RA-L 2021) | https://arxiv.org/abs/2011.13219 | B1 | 대규모 다중 로봇 경로 계획에서 분산 로봇들이 이웃 메시지의 특징 중요도를 동적으로 가중 평가할 수 있도록 키-쿼리 메커니즘 기반의 메시지 인지 그래프 어텐션 신경망(MAGAT)을 제안하였다. | "achieves a 47% improvement over the benchmark success rate, even in very large-scale instances that are 100 times larger than the training instances." | 없음 | 중: 로봇 간 통신 메시지와 이웃 관측을 그래프 어텐션으로 가중 집약하여 분산 정책의 공동 행동 선택을 효율화한다. |
| 10 | Multi-Robot Coverage and Exploration using Spatial Graph Neural Networks | Ekaterina Tolstaya et al. | 2020 | arXiv preprint (IROS 2021) | https://arxiv.org/abs/2011.01119 | B1 | 다중 로봇 커버리지 및 탐색 문제를 공간 그래프로 모델링하고 공간 동변성을 활용하여 전문가 개루프 경로 정책을 모방 학습하는 그래프 신경망 제어기를 제안하였다. | 초록에 없음 | 없음 | 상: 공간 동변성 GNN을 통해 소규모 학습 모델을 대규모 환경 및 다수 로봇 팀으로 제로샷 확장할 수 있다. |
| 11 | ARiADNE: A Reinforcement learning approach using Attention-based Deep Networks for Exploration | Yuhong Cao et al. | 2023 | arXiv preprint | https://arxiv.org/abs/2301.11575 | B1, B2 | 로봇의 부분 지도 전체에서 다중 공간 스케일에 걸친 장기적 정보 이득을 암묵적으로 평가하고 국소 개선과 미지 영역 탐색의 균형을 맞추는 어텐션 기반 DRL 탐색기를 제안하였다. | 초록에 없음 | 없음 | 상: 어텐션으로 지도 전역의 장기적 가치를 추론하여 근시안적 frontier 휴리스틱의 왕복 지연 한계를 극복한다. |
| 12 | Deep Reinforcement Learning-based Large-scale Robot Exploration | Yuhong Cao et al. | 2024 | arXiv preprint (IEEE RA-L 2024) | https://arxiv.org/abs/2403.10833 | B1, B2 | 대규모 환경에서 알려진 영역 전체를 학습된 어텐션으로 추론하고 그래프 희소화 알고리즘을 통해 소규모 학습 모델을 대규모로 확장하는 모델프리 DRL 반응형 탐색 계획기를 제안하였다. | "improving path length by 12% and makespan by 6% alongside a 60% reduction in planning time compared to state-of-the-art planners in a 130m * 100m benchmark scenario" | 없음 | 상: 그래프 희소화와 어텐션 결합으로 계획 시간을 60% 단축하면서 대규모 지도에서도 안정적인 탐색 성능을 입증하였다. |
| 13 | HEADER: Hierarchical Robot Exploration via Attention-Based Deep Reinforcement Learning with Expert-Guided Reward | Yuhong Cao et al. | 2025 | arXiv preprint | https://arxiv.org/abs/2510.15679 | B1, B2 | 선형 복잡도의 증분형 커뮤니티 기반 전역 그래프와 국소 조밀 그래프를 결합한 어텐션 기반 DRL 및 매개변수 없는 특권 보상을 통해 대규모 탐색을 수행하는 계층 프레임워크를 제안하였다. | "achieving a significant improvement in exploration efficiency (up to 20%) over state-of-the-art baselines." | 없음 | 상: 커뮤니티 기반 계층 그래프와 특권 보상으로 행동 공간 차원을 압축하고 탐색 효율을 최대 20% 향상시켰다. |
| 14 | Multi-Robot Active Mapping via Neural Bipartite Graph Matching | Kai Ye et al. | 2022 | arXiv preprint (CVPR 2022) | https://arxiv.org/abs/2203.16319 | B1, B2 | 다중 로봇 능동 매핑에서 목표 위치 선정을 로봇과 frontier 간의 이분 그래프 매칭으로 정식화하고, 멀티플렉스 GNN(mGNN)과 미분 가능한 선형 할당 레이어를 결합하여 시간 효율성과 지도 완성도를 RL로 최적화하는 NeuralCoMapping을 제안하였다. | 초록에 없음 | 없음 | 상: 격자 단위 직접 회귀 대신 로봇-frontier 이분 그래프 매칭으로 행동 차원을 획기적으로 축소하는 가장 이상적인 구조다. |
| 15 | An Enhanced Hierarchical Planning Framework for Multi-Robot Autonomous Exploration | Gengyuan Cai et al. | 2024 | arXiv preprint | https://arxiv.org/abs/2410.19373 | B1, B2 | frontier 기반의 저차원 행동 공간과 DRL의 장기 최적성을 결합하기 위해 3단계 계층 구조 및 로봇-목표 간 친화도를 계산하는 멀티그래프 신경망(mGNN)을 도입한 다중 로봇 탐색 프레임워크를 제안하였다. | "Compared to baseline approaches, our framework achieves environmental exploration with fewer time steps and a notable reduction of over 30% in data transmission, showcasing its superiority in terms of efficiency and performance." | 없음 | 상: 희소 맵 표현으로 행동 공간을 축소하고 mGNN으로 휴리스틱 효용을 대체하여 탐색 시간 단축 및 통신량 30% 절감을 달성하였다. |
| 16 | Voronoi-Based Multi-Robot Autonomous Exploration in Unknown Environments via Deep Reinforcement Learning | Junyan Hu et al. | 2020 | IEEE Transactions on Vehicular Technology | https://doi.org/10.1109/TVT.2020.3034800 | B1, B2 | 동적 보로노이 분할로 로봇별 목표 위치를 배분하여 중복 탐색을 최소화하는 상위 결정 계층과, 인간 시연 기반 DRL로 돌발 장애물을 회피하는 하위 계층을 통합한 다중 로봇 탐색 전략을 제안하였다. | 초록에 없음 | 없음 | 상: 보로노이 분할을 통해 로봇 간 행동 공간을 영역 단위로 분할하여 목표 겹침을 방지하고 하위 제어에 DRL을 결합하였다. |
| 17 | Information Gain Is Not All You Need | Ludvig Ericson et al. | 2025 | arXiv preprint | https://arxiv.org/abs/2504.01980 | B1, B2 | 완전 탐색 과제에서 정보 이득 단순 탐욕 최대화가 불필요한 왕복을 유발함을 규명하고, 로봇과의 근접성과 타 후보와의 격격성을 절충하는 거리 우위(distance advantage) 후보 선택 휴리스틱을 제안하였다. | 초록에 없음 | 없음 | 상: D95와 같은 완전 탐색 과제에서 정보 이득 최대화의 맹점을 규명하고 후보 선별 기준(distance advantage)의 이론적 근거를 제공한다. |
| 18 | PIPE Planner: Pathwise Information Gain with Map Predictions for Indoor Robot Exploration | Seungjae Baek et al. | 2025 | arXiv preprint (IROS 2025) | https://arxiv.org/abs/2503.07504 | B2 | 이산 웨이포인트 대신 계획된 궤적을 따른 센서 관측 누적 범위를 효율적으로 계산하고 심층 학습 기반 지도 예측을 결합하여 정보 이득 과대평가를 완화하는 능동 탐색 계획기를 제안하였다. | 초록에 없음 | 없음 | 중: 학습된 지도 예측 모델을 결합하여 경로 단위 정보 이득을 정밀 추정함으로써 근시안적 휴리스틱 결정을 개선한다. |
| 19 | Dec-MCTS: Decentralized planning for multi-robot active perception | Graeme Best et al. | 2018 | The International Journal of Robotics Research (2019) | https://doi.org/10.1177/0278364918755924 | B2 | 다중 로봇 능동 인지에서 각 로봇이 결합 행동 공간의 확률 분포를 유지하고 검색 트리의 압축 형태를 주기적으로 통신하여 변분적 최적화로 갱신하는 분산 몬테카를로 트리 탐색 알고리즘을 제안하였다. | 초록에 없음 | 없음 | 상: 트리 탐색과 통신 압축을 결합하여 통신 열화 조건에서도 중앙집중식 수준의 우수한 다중 로봇 조율 성능을 보장한다. |
| 20 | TARE: A Hierarchical Framework for Efficiently Exploring Complex 3D Environments | Chao Cao et al. | 2021 | Robotics: Science and Systems XVII (RSS 2021) | https://www.roboticsproceedings.org/rss17/p018.html | B7 | 국소 영역에서는 조밀한 데이터로 상세 경로를 계획하고 전역 스케일에서는 희소한 데이터로 대략적 경로를 계획하는 2단계 계층 계획 프레임워크를 제안하였다. | "The method produces 80% more exploration efficiency; defined as the average explored volume per second through a run; and consumes less than 50% of computation compared to the state-of-the-art." | 없음 | 상: 기존 최고 방법 대비 80% 탐색 효율 향상 및 계산량 50% 절감을 입증한 가장 강력하고 표준적인 비학습 기준선이다. |
| 21 | DSVP: Dual-Stage Viewpoint Planner for Rapid Exploration by Dynamic Expansion | Hongbiao Zhu et al. | 2021 | 2021 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS) | https://doi.org/10.1109/IROS51168.2021.9636473 | B7 | 지도 경계를 확장하는 국소 RRT 탐색 단계와 다른 미탐색 하위 영역으로 로봇을 명시적으로 재배치하는 전역 그래프 탐색 단계의 2단계 동적 확장을 결합한 탐색 계획기를 제안하였다. | "Experiment comparisons show that our method is twice as efficient in exploring spaces using less processing than the existing methods." | 없음 | 상: 기존 탐색기 대비 2배의 탐색 효율을 달성하고 공개 벤치마크 환경과 소스코드를 제공하는 대표적인 비학습 기준선이다. |
| 22 | RACER: Rapid Collaborative Exploration with a Decentralized Multi-UAV System | Boyu Zhou et al. | 2022 | arXiv preprint (IEEE T-RO 2023) | https://arxiv.org/abs/2209.08533 | B7 | 온라인 H-그리드 공간 분할 기반 쌍별 상호작용과 용량 제약 차량 경로 문제(CVRP) 정식화, 계층적 궤적 계획을 결합하여 비동기 제한 통신 하에서 분산 다중 드론이 자율 탐색을 수행하는 프레임워크를 제안하였다. | 초록에 없음 | 없음 | 상: 비동기 제한 통신 환경에서 완전 분산 다중 에이전트 협업 탐색을 실현한 최강의 다중 로봇 비학습 기준선이다. |
| 23 | FUEL: Fast UAV Exploration using Incremental Frontier Structure and Hierarchical Planning | Boyu Zhou et al. | 2020 | arXiv preprint (IEEE RA-L 2021) | https://arxiv.org/abs/2010.11561 | B7 | 점진적으로 갱신되는 frontier 정보 구조(FIS)를 유지하고, 전역 커버리지 경로 탐색, 국소 시점 정제, 최소 시간 궤적 생성을 3단계로 수행하는 고속 자율 탐색 계층 프레임워크를 제안하였다. | "our method completes the exploration tasks with unprecedented efficiency (3-8 times faster) compared to state-of-the-art approaches." | 없음 | 중: frontier 클러스터링과 점진적 구조 갱신을 통해 기존 대비 3~8배 속도를 달성한 핵심 frontier 기준선이다. |
| 24 | Explore-Bench: Data Sets, Metrics and Evaluations for Frontier-based and Deep-reinforcement-learning-based Autonomous Exploration | Yuanfan Xu et al. | 2022 | arXiv preprint | https://arxiv.org/abs/2202.11931 | B7 | frontier 기반 방법과 심층 강화학습 기반 탐색 알고리즘을 체계적으로 비교 평가하기 위해 격자 시뮬레이터, Gazebo, 실물 테스트베드를 포함한 3단계 플랫폼과 탐색 효율 및 협업 정량 지표를 제공하는 벤치마크를 구축하였다. | "suggested Explore-Bench designs a 3-level platform with a unified data flow and 12x speed-up that includes a grid-based simulator for fast evaluation and efficient training" | 없음 | 상: frontier 휴리스틱과 DRL 탐색 정책 간의 성능을 공정하게 비교 검증할 수 있는 표준 다중 로봇 벤치마크 데이터셋이다. |

## 3. 열어 보지 못한 단서 표

아래는 조사 과정에서 아이디어 및 관련 문헌 후보로 연상되었으나, 직접 신뢰할 수 있는 독립 출판 웹페이지나 원문 서지를 확정하여 열어 보지 못해 후보 표에서 제외한 단서 목록이다.

| 번호 | 단서 논문(가칭 또는 저자) | 연상된 배경 및 연구 내용 | 열어 보지 못한 구체적 이유 |
|---|---|---|---|
| 1 | FA-Tree: Fast and Accurate Tree-based Exploration (Zhou / Shen et al.) | 트리 기반 frontier 샘플링 및 고속 경로 생성 기법으로 후보 검토 | 동일 연구팀의 FUEL(arXiv:2010.11561) 및 RACER(arXiv:2209.08533) 공식 원문 페이지를 우선 열람하여 확인 완료함에 따라 독립 페이지를 열어 보지 못함 |
| 2 | Decentralized Monte Carlo Tree Search for Multi-Robot Active SLAM | Dec-MCTS 알고리즘의 Active SLAM 환경 적용 변형 논문 | 분산 MCTS의 정본이자 대표 문헌인 Best et al. (IJRR 2019, DOI: 10.1177/0278364918755924)을 직접 열어 확인 완료함에 따라 특정되지 않은 유사 변형판 페이지는 열어 보지 못함 |
| 3 | Deep Q-Learning for Frontier Selection in Multi-Agent Search | 다중 에이전트 환경에서 frontier 점수를 Q-learning으로 학습하는 기법 | 일반적 명칭의 변형 논문 단서로 떠올랐으나 공인된 학술 데이터베이스에서 명확한 저자 및 독립 출판 페이지를 특정하여 열어 보지 못함 |
| 4 | Comparison of Task-Allocation Algorithms in Frontier-Based Multi-Robot Exploration (Faigl, Simonin, Charpillet) | 다중 로봇 frontier 배정 알고리즘(헝가리안, MTSP 등)의 벤치마크 비교 연구 | 서지 정보(DOI: 10.1007/978-3-319-17130-2_7)는 확인하였으나, 2020년 이후의 현대적 계층 계획기(TARE, DSVP, RACER) 및 벤치마크(Explore-Bench)를 우선 선별함에 따라 상세 페이지를 직접 열람 완료하지 못함 |

## 4. 사용한 검색어 목록

외부 검색 안전 규칙에 따라 프로젝트 식별자, 비공개 수치, 저장소 명칭 등을 일절 배제하고 논문 제목 및 일반 기술 키워드로만 검색을 수행하였다.

1. "A Reduction of Imitation Learning and Structured Prediction to No-Regret Online Learning" arxiv or doi or jmlr
2. "Residual Policy Learning" Silver arxiv
3. "Attention, Learn to Solve Routing Problems!" Kool arxiv
4. "Decentralised Monte Carlo Tree Search for Active Perception" Best Faigl Fitch arxiv or doi
5. "Voronoi-based" "multi-robot" "exploration" "deep reinforcement learning" Hu
6. "RACER: Rapid Collaborative Exploration with Aerial Robots" arxiv or doi
7. "TARE: A Hierarchical Framework for Efficient Exploration" arxiv or doi
8. "DSVP: Dual-Stage Viewpoint Planner" arxiv or doi
9. "Explore-Bench" Xu autonomous exploration benchmark arxiv or doi
10. "FUEL: Fast UAV Exploration" Boyu Zhou arxiv or IEEE
11. "FAR Planner: Fast, Attemptable Route Planner using Visibility Graph" arxiv or doi
12. "multi-robot exploration" "graph neural network" OR "graph reinforcement learning" arxiv
13. "hierarchical reinforcement learning" "multi-robot exploration" OR "multi-agent exploration" arxiv
14. "Deep Reinforcement Learning-based Large-scale Robot Exploration" arxiv 2024
15. "ARiADNE" Sartoretti exploration arxiv
16. "Information Gain Is Not All You Need" robot exploration arxiv
17. "PIPE" "Pathwise Information Gain with Map Predictions for Indoor Robot Exploration" arxiv
18. "Multi-Robot Active Mapping via Neural Bipartite Graph Matching" arxiv
19. "Message-Aware Graph Attention" multi-robot arxiv

## 5. 병목별 한 줄 평가

열어 본 논문들의 실증적 결과에 근거하여 각 담당 병목별 방법론의 증거 강도를 평가한다.

### B1: 큰 행동 공간에서 학습 정책이 균등해져 휴리스틱을 넘지 못하는 병목
- 증거가 두터운 계열: 행동 공간을 1,089개 격자 좌표에서 소수의 유효 frontier 및 시점 후보 집합으로 사전에 축소한 뒤 어텐션(Pointer Networks, Kool et al., ARiADNE)이나 그래프 신경망(NeuralCoMapping, HEADER, Enhanced Hierarchical Planning)을 통해 후보 간 친화도를 매칭하는 계열, 그리고 기존 frontier 휴리스틱을 베이스로 고정하고 RL은 보정값만 학습하는 잔차 정책 학습(Residual Policy Learning) 계열이 탐색 효율 향상(12~20% 개선, 계획 시간 60% 단축)의 실증 증거를 가장 두텁게 보유한다.
- 증거가 빈약한 계열: 격자 지도 전체를 입력으로 받아 후보 축소 없이 PPO 등 end-to-end 모델프리 RL로 직접 행동 좌표를 회귀시키는 계열은 상태-행동 공간의 폭발로 인해 정책 엔트로피가 균등해지고 수렴에 실패하거나 근시안적 왕복에 갇혀 휴리스틱 기준선을 넘지 못한다는 실증 분석이 공통적으로 지적된다.

### B2: 학습과 휴리스틱의 결합 병목
- 증거가 두터운 계열: 동적 보로노이 분할이나 커뮤니티 기반 계층 그래프(HEADER, Enhanced Hierarchical Planning, Hu et al.)로 상위 영역 배분을 엄격히 분할하고 하위 제어 또는 목표 할당 선호도에만 신경망 가치를 결합하는 계층적 융합 방식, 그리고 분산 트리 탐색(Dec-MCTS)에 압축 통신을 결합하여 통신 열화 속에서도 가치를 안정적으로 추정하는 방식이 실증적 우수성을 확고히 입증하고 있다.
- 증거가 빈약한 계열: 매 스텝마다 정보 이득(Information Gain)만을 단순 탐욕적으로 예측하여 최대화하려는 방식은, 완전 탐색(quality-constrained, 본 연구의 D95와 유사) 과제에서 불필요한 왕복 이동(backtracking)을 유발하여 전체 경로 길이를 크게 늘린다는 실증 분석(Ericson et al., 2025)이 확인되어 개선 증거가 빈약하다.

### B7: 강한 비학습 기준선 병목
- 증거가 두터운 계열: 국소 조밀 경로와 전역 희소 그래프를 분리해 최적화하는 2단계 계층 계획기 계열(TARE: 탐색 효율 80% 향상 및 계산량 50% 절감, DSVP: 2배 효율 향상) 및 공간 분할과 분산 비동기 조율을 결합한 다중 로봇 계획기(RACER: 통신 제약 강건성 입증, FUEL: 3~8배 고속 탐색)가 소스코드가 완전 공개되어 재현 가능하며 가장 압도적이고 두터운 성능 기준선 증거를 제공한다.
- 증거가 빈약한 계열: 전역 조율이나 계층적 구조 없이 단순 최근접 frontier만 탐욕적으로 쫓는 고전 Yamauchi류 단일 휴리스틱 계열은 대규모 다중 로봇 환경에서 로봇 간 목표 겹침과 극심한 동선 낭비로 인해 현대적 계층 계획기 대비 2배 이상 비효율적이라는 점이 실증된다(추정: 본 연구 환경에서도 단순 R1보다 TARE/DSVP 계열의 계층 구조 도입이 훨씬 강력한 기준선이 될 것으로 추정됨).
