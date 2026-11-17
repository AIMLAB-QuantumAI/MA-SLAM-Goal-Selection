---
title: "Optimistic epsilon-Greedy Exploration for Cooperative Multi-Agent Reinforcement Learning"
authors: "Ruoning Zhang, Siying Wang, Wenyu Chen, Yang Zhou, Zhitong Zhao, Zixuan Zhang, Ruijie Zhang, Stefano V. Albrecht"
year: 2025
venue: "arXiv:2502.03506"
original_pdf: "archive/papers/Optimistic -Greedy Exploration for Cooperative Multi-Agent Reinforcement Learning.pdf"
raw_text: "thesis/raw/Optimistic -Greedy Exploration for Cooperative Multi-Agent Reinforcement Learning.md"
---

# Optimistic epsilon-Greedy Exploration for Cooperative Multi-Agent Reinforcement Learning

## 1. 핵심 아이디어 및 방법 요약

협력적 다중 에이전트 강화학습(MARL)의 중앙 집중식 훈련-분산 실행(CTDE) 구조에서 최적 결합 행동의 탐색 샘플링 부족으로 발생하는 체계적 가치 과소추정(value underestimation) 문제를 해결하기 위해 낙관적 엡실론-그리디 탐색(Optimistic epsilon-Greedy Exploration)을 제안한다.
단조 비감소(monotonically non-decreasing) 방식으로 업데이트되어 최대 기대 수익 상한으로 확률 수렴하는 분리된 낙관적 행동-가치 네트워크를 도입한다.
탐색 단계에서 epsilon의 확률로 단순 균등 무작위 행동을 선택하는 대신 낙관적 가치 분포를 통해 행동을 샘플링함으로써 고수익 결합 행동의 선택 빈도를 집중적으로 향상시킨다.
개별 에이전트의 행동 공간에 대해 O(|A|)의 선형 계산 복잡도를 유지하면서 협력 벤치마크 전반에서 준최적 수렴을 방지하고 수렴 속도와 최종 보상을 크게 개선함을 입증한다.

## 2. MA-SLAM-Goal-Selection 적용점

MA-SLAM-Goal-Selection의 TASK-165 실험에서 균등 무작위 epsilon=0.1 탐색은 교착을 탈출하여 95.07% coverage를 달성했으나, 완료까지 222 decisions를 소모하여 소프트맥스 샘플링(156 decisions)보다 느렸고 local_frontier 기준선(56 decisions) 대비 여전히 매우 비효율적이었다.
이는 10%의 확률로 선택되는 행동이 전역 관점에서 아무런 프론티어 이득이 없거나 벽에 막힌 목표를 무작위로 선택하여 2,227회의 거부된 이동 시도를 발생시켰기 때문이다.
Zhang et al.의 낙관적 탐색 접근법은 우리 로봇의 epsilon 탐색 분기 지점에 직접적인 개선책을 제시한다.
교착 탈출을 위해 비결정적 행동을 선택할 때 완전 균등 무작위 선택 대신, 각 프론티어가 갖는 잠재적 미개척 면적 상한(upper bound) 또는 과거 관측 이득의 낙관적 추정치에 비례하여 확률적으로 샘플링하는 낙관적 epsilon-탐색을 구현할 수 있다.
이를 통해 16대 로봇이 동일 루프에 갇혔을 때 비생산적인 후방 셀이나 벽면 목표를 배제하고, 가장 미개척 잠재력이 높은 프론티어로 빠르게 결합 행동을 전환하도록 가이드할 수 있다.

## 3. 연구의 한계 및 연구 공백

저자가 명시했듯이 본 방법의 이론적 증명과 구현은 QMIX 계열의 단조 가치 분해(monotonic value decomposition) 패러다임에 국한되어 있으며, 다중 에이전트 정책 경사(MAPG/IPPO) 방법으로의 확장은 미해결 과제로 남아 있다.
또한 완전 협력형 Dec-POMDP를 가정하고 있어 신경망 초기 근사 오차에 따른 학습 불안정성이 존재한다.
16대 로봇이 비동기 통신 패킷 유실과 대역폭 제약 하에서 각자 독립적인 액터를 운용하는 IPPO 기반 능동 SLAM 환경에서, 가치 분해 네트워크 없이 로봇 개별 관측 정보와 국소 belief만을 활용해 분산적으로 낙관적 프론티어 탐색을 수행하는 기법은 아직 해결되지 않은 본 연구의 핵심 공백이다.
