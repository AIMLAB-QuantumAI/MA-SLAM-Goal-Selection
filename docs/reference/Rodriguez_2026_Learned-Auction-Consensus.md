---
title: Auction-Consensus Algorithm with Learned Bidding Scheme for Multi-Robot Systems
authors: Jose Rodriguez, Constantine Tarawneh, Sven Koenig, Wenjie Dong, Qi Lu
year: 2026
venue: arXiv:2605.21932
paper_path: archive/papers/Auction-Consensus Algorithm with Learned Bidding Scheme for Multi-Robot Systems.pdf
raw_text_path: thesis/raw/Auction-Consensus Algorithm with Learned Bidding Scheme for Multi-Robot Systems.md
---

## 핵심 아이디어 및 방법 요약

이 논문은 분산 다중로봇 작업 할당의 대표적 알고리즘인 CBBA(Consensus-Based Bundle Algorithm)의 고정된 탐욕적 점수 계산 규칙을 강화학습 기반 신경 입찰 정책(neural bidding policy)으로 대체하는 하이브리드 프레임워크를 제안한다.
CTDE(Centralized Training with Decentralized Execution) 방식 하에서 PPO 알고리즘을 사용하며, 혼합정수선형계획법(MILP)으로 도출된 전역 최적 할당 및 이동 거리와의 근접성, 작업 커버리지 개선도를 보상 함수로 셰이핑하여 로봇의 국소 입찰 정책을 훈련한다.
신경망 구조로 Neural Additive Model(NAM), LSTM, Set Transformer를 비교 평가하였으며, 5대, 10대, 15대, 20대 로봇 스웜(에이전트당 2~4개 작업, 총 10~80개 작업)에 대한 1,000회 미검증 환경 테스트를 수행한다.
실험 결과 NAM은 타임아웃 제외 시 87~90%의 높은 최적화율(percent optimality)을 달성했으나 수렴 실패가 발생한 반면, 시계열 기억 메커니즘을 갖춘 LSTM 모델은 모든 테스트 셋에서 수렴 실패 없이 CBBA 대비 약 5% 높은 해 품질을 유지함을 검증한다.

## MA-SLAM-Goal-Selection 연구 적용점

분산 경매 메커니즘의 안전한 합의 프로토콜과 학습 기반 정책의 우수한 표현력을 결합하여 목표 할당 효율을 극대화할 수 있는 구체적 방안을 제시한다.
특히 LSTM 기반 모델이 부분 관측 하에서도 수렴 실패(convergence failure)를 전혀 일으키지 않았다는 발견은, TASK-165에서 밝혀진 순수 feed-forward 정책의 결정적 cycling(과거 방문 및 제안 목표 이력 부재로 인해 5셀 전진 후 반대 방향으로 되돌아가는 폐회로)을 해소하기 위해 순환 신경망(RNN/LSTM)이나 과거 궤적 기억 버퍼를 도입해야 한다는 직접적인 근거가 된다.
또한 비학습 휴리스틱(56 decisions) 대비 현재 학습 모델(156 decisions)이 보이는 효율 저하를 완화하기 위해, 오프라인 전역 최적 탐색 궤적을 교사 신호로 삼는 정밀 보상 셰이핑 기법을 벤치마킹할 수 있다.

## 연구의 한계점 및 본 연구의 기여 공백

저자가 직접 밝힌 한계는 모든 스웜 규모에서 학습된 입찰 정책이 고전적 CBBA에 비해 합의 수렴 속도(iteration 수)가 뚜렷하게 느리며, NAM 구조의 경우 밀집 환경에서 수렴 실패(timeout)가 발생하고, 스웜 규모가 20대로 확장될수록 최적성 개선 마진이 축소된다는 점이다.
더욱이 모든 작업의 위치와 수가 사전에 완전히 알려진 정적 환경에서 오프라인 MILP 솔버에 의존하므로, 미지의 지도에서 프론티어가 실시간으로 발견·소멸하는 능동 SLAM에는 직접 적용이 불가능하다.
우리 연구는 16대 대규모 로봇 팀이 사전 맵 정보 없이 실시간 레이캐스팅으로 미지의 지도를 탐색하는 완전 온라인 능동 SLAM 문제에서, 다회 반복 합의 메시지 교환 없이 단일 스텝 순방향 신경망 추론과 T=1 softmax 샘플링만으로 실시간 의사결정 지연을 없애고 95% 커버리지를 성공적으로 달성한다.
