# 방법론 후보 논문 발굴 결과 (D3)

## 1. 개요 및 조사 목적

본 문서는 Phase 2b 방법론 문헌 조사 공통 지침에 따라 병목 B5(손실 및 제한 채널에서의 학습 통신과 열화 강건 학습)와 B6(강화학습 및 다중 로봇 탐색 평가 방법론)에 대응하는 후보 논문 목록을 정리한 산출물이다. 각 후보 논문은 실제 공개 웹 페이지(arXiv 초록 페이지 또는 학술지 DOI 페이지)를 직접 열어 서지와 초록 본문을 엄밀하게 대조 검증하였으며, 기억에 의존하거나 확인되지 않은 수치 및 서지는 배제하였다.

## 2. 확인한 후보 표

| 번호 | 제목 | 저자 | 연도 | venue | 열어 본 주소 | 다루는 병목 | 논문이 한 일 | 초록에서 읽은 정량 개선 문장 | 로컬 보유 여부 | 우선순위 제안 및 이유 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | TarMAC: Targeted Multi-Agent Communication | Abhishek Das et al. | 2018 | ICML 2019 | https://arxiv.org/abs/1810.11187 | B5 | 부분 관측 환경에서 에이전트가 통신 지도 없이 하류 작업 보상만으로 어떤 메시지를 누구에게 보낼지 학습하는 타깃형 어텐션 통신 구조를 제안했다. | "초록에 없음" | 없음 | 중. 타깃형 어텐션 메커니즘은 유용하나 패킷 손실이나 채널 열화에 대한 명시적 복원 메커니즘은 부족하다. |
| 2 | Learning when to Communicate at Scale in Multiagent Cooperative and Competitive Tasks | Amanpreet Singh et al. | 2018 | Accepted to ICLR 2019 | https://arxiv.org/abs/1812.09755 | B5 | 게이팅 메커니즘을 통해 에이전트가 상황과 이익에 따라 통신 여부를 능동적으로 제어하고 개별 보상을 적용해 확장성을 높인 IC3Net을 제안했다. | "초록에 없음" | 없음 | 상. 통신 비용과 채널 제약 상황에서 언제 메시지를 보낼지 게이팅으로 억제하는 기본 구조가 열화 링크 대응에 필수적이다. |
| 3 | Graph Convolutional Reinforcement Learning | Jiechuan Jiang et al. | 2018 | ICLR 2020 | https://arxiv.org/abs/1810.09202 | B5 | 에이전트 이동으로 토폴로지가 급변하는 다중 에이전트 환경에서 그래프 합성곱과 관계 커널, 시간적 관계 정규화로 상호작용을 학습하는 방법을 제안했다. | "초록에 없음" | 없음 | 중. 동적 이웃 토폴로지를 그래프로 학습하는 구조는 우수하나 무선 패킷 손실에 대한 직접적 강건성 검증은 추가가 필요하다. |
| 4 | Succinct and Robust Multi-Agent Communication With Temporal Message Control | Sai Qian Zhang et al. | 2020 | NeurIPS 2020 (arXiv:2010.14391) | https://arxiv.org/abs/2010.14391 | B5 | 시간적 평활화 기법을 적용하여 메시지 변동이 적을 때 전송을 생략함으로써 통신 오버헤드를 줄이고 전송 손실에 대한 견고성을 대폭 향상시킨 TMC를 제안했다. | "초록에 없음" | 없음 | 상. 손실 네트워크 환경에서 전송 손실에 직접 견디도록 설계된 시간적 메시지 제어 기법으로 본 과제 병목과 직접 일치한다. |
| 5 | Message-Dropout: An Efficient Training Method for Multi-Agent Deep Reinforcement Learning | Woojun Kim et al. | 2019 | The 33rd AAAI Conference on Artificial Intelligence (AAAI) 2019 | https://arxiv.org/abs/1902.06527 | B5 | 학습 단계에서 수신 메시지를 블록 단위로 무작위 드롭아웃하고 가중치를 보정하여 실행 단계의 통신 오류와 채널 열화에 강건한 정책을 학습시키는 기법을 제안했다. | "초록에 없음" | 없음 | 상. 패킷 손실률 0.3 등 열화 링크에서 학습 정책 성능이 급락하는 문제를 완화할 수 있는 가장 직접적인 정규화 훈련 기법이다. |
| 6 | Learning to Schedule Communication in Multi-agent Reinforcement Learning | Daewoo Kim et al. | 2019 | Accepted in ICLR 2019 | https://arxiv.org/abs/1902.01554 | B5 | 대역폭 제한과 무선 매체 공유 환경에서 각 에이전트가 국소 관측의 중요도를 평가하여 한정된 수만 브로드캐스트하도록 스케줄링을 학습하는 SchedNet을 제안했다. | "Our experiments show a non-negligible performance gap between SchedNet and other mechanisms such as the ones without communication and with vanilla scheduling methods, e.g., round robin, ranging from 32% to 43%." | 없음 | 상. 매체 접근 경쟁과 대역폭 제약 하에서 무선 스케줄링을 학습하는 대표 기법이며 32% 내지 43% 개선 정량 수치가 초록에 명시되어 있다. |
| 7 | Learning Attentional Communication for Multi-Agent Cooperation | Jiechuan Jiang et al. | 2018 | NIPS 2018 | https://arxiv.org/abs/1805.07733 | B5 | 대규모 다중 에이전트 환경에서 통신이 필요한 시점을 스스로 판단하고 어텐션 메커니즘을 통해 협력적 의사결정에 유익한 정보만 선별 통합하는 ATOC 모델을 제안했다. | "초록에 없음" | 없음 | 중. 동적 통신 그룹 형성과 어텐션 필터링은 우수하지만 패킷 손실 채널에 대한 복원력은 별도 보완이 요구된다. |
| 8 | When2com: Multi-Agent Perception via Communication Graph Grouping | Yen-Cheng Liu et al. | 2020 | Accepted to CVPR 2020 | https://arxiv.org/abs/2006.00176 | B5 | 대역폭 효율적인 협력 인식을 위해 통신 그룹을 동적으로 구성하고 통신 시점을 능동적으로 결정하는 핸드셰이크 기반 통신 그래프 그룹화 프레임워크를 제안했다. | "초록에 없음" | 없음 | 상. 대역폭 억제와 협력 시점 결정을 결합하여 불필요한 패킷 발생을 최소화하는 분산 통신 설계 기준을 제공한다. |
| 9 | Who2com: Collaborative Perception via Learnable Handshake Communication | Yen-Cheng Liu et al. | 2020 | Accepted to ICRA 2020 | https://arxiv.org/abs/2003.09575 | B5 | 센서 데이터가 열화된 에이전트가 압축된 요청을 보내고 매칭 점수를 기반으로 누구와 연결할지 결정하는 다단계 핸드셰이크 통신 메커니즘을 제안했다. | "We show that for the semantic segmentation task, our handshake communication method significantly improves accuracy by approximately 20% over decentralized baselines, and is comparable to centralized ones using a quarter of the bandwidth." | 없음 | 상. 네트워킹 핸드셰이크를 통신 학습에 접목하여 1/4 대역폭으로 20% 성능 향상을 달성한 로봇 협력 분야 핵심 문헌이다. |
| 10 | Learning Nearly Decomposable Value Functions Via Communication Minimization | Tonghan Wang et al. | 2019 | 8th International Conference on Learning Representations (ICLR 2020) | https://arxiv.org/abs/1910.05366 | B5 | 평소에는 독립적으로 행동하고 조율이 필수적인 순간에만 메시지를 보내도록 상호정보량 최대화 및 메시지 엔트로피 최소화 정규화를 적용한 NDQ 프레임워크를 제안했다. | "Finally, we demonstrate that, on the StarCraft unit micromanagement benchmark, our framework significantly outperforms baseline methods and allows us to cut off more than 80% of communication without sacrificing the performance." | 없음 | 상. 정보이론적 정규화를 통해 통신량의 80% 이상을 삭감하면서도 성능을 온전히 유지함을 입증한 강력한 방법론적 증거를 제공한다. |
| 11 | Efficient Communication in Multi-Agent Reinforcement Learning via Variance Based Control | Sai Qian Zhang et al. | 2019 | arXiv preprint (NeurIPS 2019 workshop) | https://arxiv.org/abs/1909.02682 | B5 | 학습 도중 에이전트 간에 교환되는 메시지의 분산을 제어하여 잡음 성분을 제거하고 유용한 정보만 남기는 분산 제어 기반 통신 기법(VBC)을 제안했다. | "Our evaluation using a challenging set of StarCraft II benchmarks indicates that our method achieves 2-10x lower in communication overhead than state-of-the-art MARL algorithms, while allowing agents to better collaborate by developing sophisticated strategies." | 없음 | 중. 통신 오버헤드를 2배에서 10배 절감하는 효과가 있으나 실제 채널 손실 모형과의 결합 평가는 추가 확인이 필요하다. |
| 12 | Multi-Agent Game Abstraction via Graph Attention Neural Network | Yong Liu et al. | 2019 | AAAI 2020 | https://arxiv.org/abs/1911.10715 | B5 | 하드 어텐션으로 상호작용의 존재 여부를 판별하고 소프트 어텐션으로 중요도를 가중하는 2단계 어텐션 네트워크(G2ANet)를 통해 동적 상호작용 추상화와 통신을 단순화했다. | "초록에 없음" | 없음 | 중. 하드 어텐션 이진 게이트를 통해 불필요한 링크를 완전히 차단하는 메커니즘이 대역폭 절감에 효과적이다. |
| 13 | Learning Practical Communication Strategies in Cooperative Multi-Agent Reinforcement Learning | Diyi Hu et al. | 2022 | arXiv preprint (ACML 2023) | https://arxiv.org/abs/2209.01288 | B5 | 이동성, 경로 손실, 페이딩이 존재하는 현실적 무선 채널 환경에서 메시지 중요도와 무선 채널 상태를 결합해 송신 시점과 내용을 결정하는 LAUREL 프레임워크를 제안했다. | "초록에 없음" | 없음 | 상. 이상적 채널 가정을 배제하고 현실적 무선 채널 열화와 네트워크 측정을 강화학습 관측에 직접 통합한 실용적 접근이다. |
| 14 | From Raw Data to Shared 3D Semantics: Task-Oriented Communication for Multi-Robot Collaboration | Ruibo Xue et al. | 2026 | arXiv preprint (IEEE ICMLCN 2026) | https://arxiv.org/abs/2602.08624 | B5 | 미지의 3D 환경에서 원시 센서 데이터 대신 경량 네트워크로 추출한 과제 지향 3D 시맨틱 업데이트만을 이벤트 구동 방식으로 공유하는 분산 시맨틱 통신을 제안했다. | "Our numerical results show that the proposed method exhibits a dramatic reduction in communication overhead from $858.6$ Mb to $4.0$ Mb (over $200\times$ compression gain) while improving collaboration efficiency by shortening task completion from $1,054$ to $281$ steps." | 없음 | 상. 200배 이상의 통신 압축과 과제 완료 단계를 1,054에서 281로 단축한 정량적 증거가 매우 우수한 다중 로봇 시맨틱 통신 논문이다. |
| 15 | Deep Reinforcement Learning for Online Computation Offloading in Wireless Powered Mobile-Edge Computing Networks | Liang Huang et al. | 2018 | IEEE Transactions on Mobile Computing (DOI: 10.1109/TMC.2019.2928811) | https://arxiv.org/abs/1808.01977 | B5 | 시변 무선 채널 환경에서 조합 최적화 오프로딩 및 자원 할당 결정을 심층 강화학습을 통해 실시간 온라인 적응형으로 최적화하는 DROO 프레임워크를 제안했다. | "For example, the CPU execution latency of DROO is less than $0.1$ second in a $30$-user network, making real-time and optimal offloading truly viable even in a fast fading environment." | 없음 | 중. 목표 저널인 IEEE TMC에 게재된 채널 상태 적응형 강화학습 연구이나 로봇 지도 탐색보다는 무선 엣지 오프로딩에 치중되어 있다. |
| 16 | Deep Reinforcement Learning at the Edge of the Statistical Precipice | Rishabh Agarwal et al. | 2021 | Outstanding Paper Award at NeurIPS 2021 | https://arxiv.org/abs/2108.13264 | B6 | 소수 시드에 기반한 강화학습 평가의 점추정치(평균, 중앙값) 왜곡을 지적하고, 사분위 평균(IQM)과 성능 프로파일, 층화 부트스트랩 신뢰구간을 통한 통계적으로 엄밀한 평가 체계를 제안했다. | "초록에 없음" | 없음 | 상. 강화학습 벤치마크 평가의 신뢰성을 확보하고 통계적 불확실성을 체계적으로 보고하기 위해 반드시 도입해야 할 표준 방법론이다. |
| 17 | Deep Reinforcement Learning that Matters | Peter Henderson et al. | 2017 | Accepted to the Thirthy-Second AAAI Conference On Artificial Intelligence (AAAI), 2018 | https://arxiv.org/abs/1709.06560 | B6 | 시드 수, 환경의 비결정성, 하이퍼파라미터 변동이 심층 강화학습 성능에 미치는 심각한 재현성 문제를 실증하고 통계적 유의성 검정과 표준화된 실험 보고 지침을 제시했다. | "초록에 없음" | 없음 | 상. 강화학습 재현성 위기를 정면으로 다룬 핵심 고전이며 통계 검정 지침의 기준점을 제공한다. |
| 18 | How Many Random Seeds? Statistical Power Analysis in Deep Reinforcement Learning Experiments | Cédric Colas et al. | 2018 | arXiv preprint | https://arxiv.org/abs/1806.08295 | B6 | 심층 강화학습 실험에서 통계적 검정력 분석을 통해 t-검정과 부트스트랩 신뢰구간 검정 시 제2종 오류를 방지하기 위해 필요한 랜덤 시드 수를 산출하는 이론적 가이드라인을 제공했다. | "초록에 없음" | 없음 | 상. 강화학습 알고리즘 간의 차이를 통계적으로 유의미하게 검증하기 위해 필요한 시드 수 산정 근거를 제시한다. |
| 19 | Measuring the Reliability of Reinforcement Learning Algorithms | Stephanie C.Y. Chan et al. | 2019 | Accepted for publication at ICLR 2020 (spotlight) | https://arxiv.org/abs/1912.05663 | B6 | 강화학습의 학습 도중 및 학습 후 고정 정책 상태에서의 변동성과 하위 꼬리 위험을 정량화하는 신뢰성 평가 지표 체계와 통계 검정 도구를 설계했다. | "초록에 없음" | 없음 | 중. 정책의 분산 및 최악 위험도를 평가하는 데 유용하며 안정성 입증을 위한 보조 지표로 적합하다. |
| 20 | Benchmarking Multi-Agent Deep Reinforcement Learning Algorithms in Cooperative Tasks | Georgios Papoudakis et al. | 2020 | Published in 35th Conference on Neural Information Processing Systems (NeurIPS 2021) Track on Datasets and Benchmarks | https://arxiv.org/abs/2006.07869 | B6 | 독립 학습, 중앙집중 정책 경사, 가치 분해 등 협력적 다중 에이전트 강화학습의 3대 알고리즘 계열을 공통 과제와 기준에서 체계적으로 비교 평가한 EPyMARL 벤치마크를 공개했다. | "초록에 없음" | 없음 | 상. 독립 학습(IPPO)과 가치 분해 계열 간의 성능 격차와 희소 보상 조율 한계를 체계적으로 다룬 MARL 대표 벤치마크이다. |
| 21 | How much can change in a year? Revisiting Evaluation in Multi-Agent Reinforcement Learning | Siddarth Singh et al. | 2023 | 6 pages, AAAI XAI4DRL workshop 2023 | https://arxiv.org/abs/2312.08463 | B6 | 최상위 학회 MARL 논문들의 메타데이터를 추적 분석하여 불확실성 정량화 누락, 세부사항 미보고 등 평가 관행의 고질적 결함을 밝히고 재현성 표준화를 촉구했다. | "초록에 없음" | 없음 | 중. MARL 분야의 통계적 보고 결함을 비판하고 투명한 실험 설계를 정당화하는 메타 분석 근거로 유용하다. |
| 22 | Survival Dynamics of Neural and Programmatic Policies in Evolutionary Reinforcement Learning | Anton Roupassov-Ruiz et al. | 2026 | arXiv preprint | https://arxiv.org/abs/2601.04365 | B6 | 강화학습 및 에이전트 평가에서 에피소드 타임아웃으로 인한 우측 중도절단(censoring)을 다루기 위해 카플란-마이어 곡선과 제한 평균 생존 시간(RMST) 지표를 적용하여 정책 수명을 엄밀히 비교했다. | "PERL agents survive on average 201.69 steps longer than NERL agents. Moreover, SDDL agents using learning alone (no evolution) survive on average 73.67 steps longer than neural agents using both learning and evaluation." | 없음 | 상. D95 달성 시간 지표의 중도절단 문제를 통계학적으로 엄밀하게 처리할 수 있는 RMST 분석의 구체적 선례를 제공한다. |

## 3. 열어 보지 못한 단서 표

| 번호 | 논문 단서명 | 제기된 맥락 | 직접 확인하지 못한 이유 |
|---|---|---|---|
| 1 | Evaluating the Efficiency of Frontier-based Exploration Strategies (Holz et al., 2010) | 다중 로봇 프런티어 탐색 벤치마크 고전 문헌 | 컨퍼런스(ISR/ROBOTIK 2010) 프로시딩 논문으로 오픈 액세스 arXiv 초록 페이지나 단독 공식 DOI landing page가 없어 웹 초록 본문을 독립적으로 직접 열어 대조하지 못했다. |
| 2 | Learning Multiagent Communication with Backpropagation (CommNet; Sukhbaatar et al., 2016) | MARL 연속 통신 벡터 학습의 원조 논문 | 연속 통신 브로드캐스트 기초 모델로 검토하였으나, 본 조사의 핵심인 선택적·타깃형 통신(IC3Net, TarMAC) 및 손실 채널 대응 문헌을 우선하여 직접 확인 목록에서 제외했다. |
| 3 | Delay-Aware Multi-Agent Reinforcement Learning for Cooperative and Competitive Environments (arXiv:2005.05441) | 지연 인지 MARL 및 지연 보상 마르코프 게임 | 지연 인지 MARL 검색 중 확인되었으나, 패킷 손실과 시변 무선 채널 열화(페이딩, 손실)를 동시에 포괄하는 LAUREL 및 TMC를 우선 선정하여 직접 열람 검증을 생략했다. |
| 4 | Accounting for Variance in Machine Learning Benchmarks (Bouthillier et al., MLSys 2021) | 머신러닝 벤치마크 분산 분석 문헌 | 머신러닝 전반의 분산 원인 분석으로 검토되었으나, 강화학습 고유의 시드 분산 및 신뢰구간 방법론(Agarwal 2021, Henderson 2018, Colas 2018)에 집중하기 위해 직접 확인 목록에서 제외했다. |

## 4. 사용한 검색어 목록

외부 검색 안전 규칙에 따라 과제 고유 명칭이나 비공개 설정 없이 순수 일반 기술 키워드와 논문 제목 단서만을 사용하여 검색을 수행하였다.

- "TarMAC: Targeted Multi-Agent Communication" Das arxiv
- "IC3Net" "Learning when to Communicate at Scale in Multiagent Cooperative and Competitive Environments" Singh arxiv
- "Graph Convolutional Reinforcement Learning" Jiang "ICLR" arxiv
- "Succinct and Robust Multi-Agent Communication With Temporal Message Control" Zhang NeurIPS arxiv
- "message dropout" "multi-agent reinforcement learning" OR MARL arxiv
- "Learning to Schedule Communication in Multi-Agent Reinforcement Learning" Kim ICLR arxiv
- "multi-agent reinforcement learning" "communication delay" OR "delayed communication" arxiv
- "packet loss" "multi-agent reinforcement learning" OR "lossy communication" arxiv
- "unreliable wireless" "multi-agent reinforcement learning" "2209.01288" arxiv
- "IEEE Transactions on Mobile Computing" "reinforcement learning" "semantic communication" OR "communication scheduling" multi-agent OR multi-robot
- "Learning Attentional Communication for Multi-Agent Cooperation" Jiang NeurIPS arxiv
- "Who2com: Collaborative Perception via Learnable Handshake Communication" arxiv OR "When2com" arxiv
- "How Many Random Seeds? Statistical Power Analysis in Deep Reinforcement Learning Experiments" Colas arxiv
- "Measuring the Reliability of Reinforcement Learning Algorithms" Chan ICLR arxiv
- "Evaluating the Efficiency of Frontier-based Exploration Approaches" Holz
- "Amigoni" "exploration strategies" "autonomous robots" OR "robotics and autonomous systems" comparative evaluation
- "Learning Nearly Decomposable Value Functions via Communication Minimization" arxiv
- "Variance-based Controller" "multi-agent reinforcement learning" OR "VBC" Ding arxiv
- "Multi-Agent Game Abstraction via Graph Attention Neural Network" Liu AAAI arxiv
- "task-oriented communication" "multi-agent" OR "multi-robot" arxiv
- "From Raw Data to Shared 3D Semantics: Task-Oriented Communication for Multi-Robot Collaboration" arxiv
- "IEEE Transactions on Mobile Computing" "reinforcement learning" scheduling "arxiv.org/abs"
- "restricted mean survival time" OR "survival analysis" "reinforcement learning" evaluation arxiv
- "Benchmarking Multi-Agent Reinforcement Learning" OR "evaluating multi-agent reinforcement learning" arxiv

## 5. 병목별 한 줄 평가

### 병목 B5: 손실 및 제한 채널에서의 학습 통신과 열화 강건 학습

- 증거가 두터운 계열: 정보이론적 정규화 및 시간적 변화율 기반 전송 생략(NDQ, TMC, VBC)과 핸드셰이크 프로토콜(Who2com, When2com)은 통신 오버헤드를 80% 이상 또는 2배에서 10배 절감하면서도 성능 저하가 없음을 정량적으로 입증한 증거가 매우 두텁다. 또한 훈련 중 무작위 메시지 드롭아웃(Message-Dropout)과 현실적 무선 채널 측정치 결합(LAUREL)은 채널 손실과 전송 오류에 직면했을 때 정책이 붕괴되는 현상을 효과적으로 방어한다는 실증적 근거가 탄탄하다.
- 증거가 빈약한 계열: 단순 어텐션 기반 연속 벡터 공유(TarMAC, ATOC) 및 동적 그래프 합성곱(DGN) 계열은 완전하고 이상적인 통신 환경에서 협력 성능을 높인다는 점은 확인되나, 패킷 손실률(예: 0.3)이나 심각한 대역폭 지연과 같은 채널 열화 조건에서 성능을 방어할 수 있다는 정량적 실증 증거는 상대적으로 빈약하다(추정).

### 병목 B6: 강화학습 및 다중 로봇 탐색 평가 방법론

- 증거가 두터운 계열: 사분위 평균(IQM)과 성능 프로파일, 층화 부트스트랩 신뢰구간(Agarwal 2021) 및 시드 수에 따른 제2종 오류 전력 분석(Colas 2018)은 소수 시드(3~5개) 기반 평균치 비교의 통계적 왜곡을 방지하는 수리통계적 증거가 매우 두텁다. 또한 최대 시간 제한에 의해 중단되는 시간 지표 평가에서 제한 평균 생존 시간(RMST)을 적용하는 생존 분석 기법(Roupassov-Ruiz 2026)이 중도절단(censoring)을 처리하는 유효한 정량 근거를 제공한다.
- 증거가 빈약한 계열: 불확실성 정량화 없이 단순 평균이나 최고 성능 점추정치(point estimate)만을 제시하거나, 통계적 유의성 검정 없이 알고리즘 간 우열을 주장하는 전통적 벤치마크 보고 관행은 표본 분산과 환경 비결정성으로 인해 결론이 뒤집히기 쉬우며 증거력이 극히 취약하다(추정).
