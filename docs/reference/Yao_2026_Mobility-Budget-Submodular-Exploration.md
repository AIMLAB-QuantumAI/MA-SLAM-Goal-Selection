---
title: Mobility-Budget-Constrained Submodular Maximization for Distributed Semantic Multi-Robot Exploration
authors: Changxuan Yao, Sandilya Sai Garimella, Lu Gan, Panagiotis Tsiotras
year: 2026
venue: arXiv:2610.17562
paper_path: archive/papers/Mobility-Budget-Constrained Submodular Maximization for Distributed Semantic Multi-Robot Exploration.pdf
raw_text_path: thesis/raw/Mobility-Budget-Constrained Submodular Maximization for Distributed Semantic Multi-Robot Exploration.md
---

## 핵심 아이디어 및 방법 요약

이 논문은 통신 및 이동 자원이 제약된 환경에서 다중로봇 능동 시맨틱 탐색을 위해 디리클레 매핑(Dirichlet mapping), 이동 예산 제약 궤적 선택(budget-constrained trajectory selection), 자원 인식 분산 탐욕(Resource-Aware distributed Greedy, RAG) 조정을 결합한 최적화 프레임워크를 제안한다.
각 로봇은 프론티어를 클러스터링하고, 단일 이동 예산 제약 B 하에서 지형 및 방위각을 고려한 Dijkstra 탐색을 통해 실행 가능한 최소 비용 경로 후보를 생성한 뒤, 디리클레 엔트로피의 기대 감소량(시맨틱 정보 이득)을 최대화하는 궤적을 선택한다.
이 분산 서브모듈러 최적화는 각 로봇의 라운드별 선택이 정확하며, 팀 전체의 라운드당 정보 이득이 중앙집중식 최적치의 최소 1/2(50%) 이상을 보장하고 제한된 통신 토폴로지 하에서도 우아하게 성능이 저하되는 이론적 한계를 가진다.
사실적 시뮬레이션 및 그리드월드 절제 실험을 통해 너무 짧거나 긴 경로가 아닌 중간 수준의 이동 예산(intermediate budget)이 경로 도달 범위와 후퇴 지평(receding-horizon) 재계획 간의 최적 균형을 이룸을 규명한다.

## MA-SLAM-Goal-Selection 연구 적용점

이 연구의 이론적 모델과 실험 결과는 MA-SLAM-Goal-Selection의 핵심 문제인 cycling 현상과 의사결정 비효율성을 해결할 수 있는 가장 직접적인 실마리를 제공한다.
TASK-165 보고서에 따르면 고착 상태의 로봇 7은 37셀 거리의 목표를 계획했음에도 환경 규약상 5셀(2m)만 전진한 뒤 목표를 강제 재계획하면서 정반대 목표로 U턴하는 현상을 반복했다.
Yao et al.이 규명한 바와 같이, 지나치게 짧은 후퇴 지평 재계획은 목표 도달 전 궤적 진동을 초래하므로 "중간 수준의 이동 예산(intermediate budget)"을 설정하여 로봇이 선택한 목표나 궤적을 일정 거리 이상 유지(commitment)하도록 강제해야 한다.
이러한 이동 예산 또는 목표 유지 약속을 환경의 컨트롤러나 정책에 부여하면, 매 5셀마다 불필요하게 1,000여 개 행동에 대해 신경망 forward를 수행할 필요가 없어져 현재 156 decisions에 달하는 의사결정 수를 non-learning heuristic(56 decisions) 수준으로 대폭 압축할 수 있다.
또한 디리클레 엔트로피 기반의 서브모듈러 정보 이득 모델은 우리 보상 함수의 프론티어 영역 정보량 정량화에 수학적 엄밀성을 더해준다.

## 연구의 한계점 및 본 연구의 기여 공백

저자가 직접 밝힌 한계는 적은 실험 표본 수, 지형 비용 벡터와 방위각 페널티 및 디리클레 사전분포에 대한 민감도 분석 부재, 단일 센서 정확도 설정, 그리고 하드웨어 검증 없이 시뮬레이션에만 머물렀다는 점이다.
또한 RAG 조정 알고리즘은 에이전트 간 선택된 경로와 이득 정보를 순차적인 라운드로 주고받는 토큰/라운드 동기화 구조에 의존하므로, 16대 로봇 규모에서 패킷 손실이 잦은 저대역폭 분산 네트워크에 적용할 경우 메시지 전파 지연과 라운드 대기 시간이 급증한다.
우리 연구는 16대 로봇 시스템의 비동기적 통신 제약 하에서 무거운 궤적 메시지 라운드 동기화 없이, 분산 신경망 정책의 순방향 추론과 T=1 softmax 샘플링만으로 실시간 목표 선택을 완수하며 95.2% 커버리지를 효율적으로 달성한다.
