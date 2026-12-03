---
title: DISPATCH -- Decentralized Informed Spatial Planning and Assignment of Tasks for Cooperative Heterogeneous Agents
authors: Yao Liu, Sampad Mohanty, Elizabeth Ondula, Bhaskar Krishnamachari
year: 2025
venue: arXiv:2511.17915
paper_path: archive/papers/DISPATCH -- Decentralized Informed Spatial Planning and Assignment of Tasks for Cooperative Heterogeneous Agents.pdf
raw_text_path: thesis/raw/DISPATCH -- Decentralized Informed Spatial Planning and Assignment of Tasks for Cooperative Heterogeneous Agents.md
---

## 핵심 아이디어 및 방법 요약

이 논문은 이종 다중 에이전트의 공간적 작업 할당에서 효율성과 작업 간 공정성(fairness)을 조화시키기 위해 시장 경제학의 아이젠버그-게일(Eisenberg-Gale, EG) 균형 볼록 프로그래밍을 분산 부분관측 강화학습에 접목한다.
제안된 프레임워크는 중앙집중식 EG 균형 최적화 결과를 보상 셰이핑 신호로 주입하여 CTDE 패러다임으로 학습하는 EG-MARL과, 작업이 실시간으로 탐색·발견될 때 부분집합 기반 공정 할당을 수행하는 확률적 온라인 최적화(Stochastic Online Assignment) 메커니즘으로 구성된다.
에이전트들은 전역 상태 대신 국소 관측 벡터에 기반하여 탈중앙화된 의사결정을 수행하며, Multi-Agent Particle Environment(MPE) 및 Webots 기반 이종 물류 창고 환경에서 Hungarian 알고리즘 및 Min-Max 거리 기준선 대비 작업 지연 격차를 대폭 줄이면서도 전역 효율성을 유지함을 입증한다.

## MA-SLAM-Goal-Selection 연구 적용점

MA-SLAM-Goal-Selection에서 16대 로봇이 동일한 고이득 프론티어로 중복 쇄도하거나 특정 지역에 과도하게 밀집하면서 발생하는 간섭과 의사결정 타이를 해소하는 데 유용한 시각을 제공한다.
TASK-165 보고서에 따르면 고착 상태의 군집 로봇(로봇 1, 4, 10, 12)들은 유효 행동 수가 200개 안팎임에도 엔트로피가 0.99 이상으로 극도로 평평한 분포를 보였으며, 이는 에이전트 간 공간적 분할 유인이 결여되었음을 나타낸다.
EG 균형 개념을 차용하여 특정 프론티어 클러스터에 대한 에이전트 간 과밀 집중에 불이익을 주고 미개척 영역 전반에 걸쳐 공정한 탐색 기회를 분배하는 균형 보상 셰이핑을 적용할 수 있다.
이를 통해 에이전트들이 서로 다른 탐색 섹터로 자연스럽게 분산되어, 로봇 간 경로 간섭에 따른 국소 왕복(cycling)을 억제하고 전체 맵 커버리지 도달 속도를 높일 수 있다.

## 연구의 한계점 및 본 연구의 기여 공백

저자가 직접 명시한 한계는 선점(preemption)이 없는 정적 1대1 작업 할당을 가정한다는 점, 온라인 최적화 방식이 조합 열거 항으로 인해 O((N choose k) * Poly(k))의 계산 복잡도를 가져 에이전트 수 N이 증가하면 지수적 병목에 직면한다는 점, 그리고 EG-MARL이 Dec-POMDP의 엄밀한 이론적 근사 보장이 아닌 경험적 보상 유도 학습에 그친다는 점이다.
또한 다중 홉 통신이 이상적으로 유지된다고 가정하여 엄격한 대역폭 제약이나 패킷 손실 하에서의 영향이 검증되지 않았다.
우리 연구는 16대 대규모 로봇 팀이 대역폭이 엄격히 제한된 실제 통신 환경에서 레이캐스팅을 통해 동적으로 생성·소멸하는 프론티어를 실시간으로 다루며, 지수적 조합 연산 없이 분산 강화학습 정책과 확률적 샘플링(T=1 softmax)을 결합하여 cycling을 근본적으로 극복하고 95% 이상의 커버리지를 효율적으로 달성한다.
