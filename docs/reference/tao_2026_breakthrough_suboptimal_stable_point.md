---
title: "Breakthrough the Suboptimal Stable Point in Value-Factorization-Based Multi-Agent Reinforcement Learning"
authors: "Lesong Tao, Yifei Wang, Haodong Jing, Jingwen Fu, Miao Kang, Shitao Chen, Nanning Zheng"
year: 2026
venue: "arXiv:2604.05297"
original_pdf: "archive/papers/Breakthrough the Suboptimal Stable Point in Value-Factorization-Based Multi-Agent Reinforcement Learning.pdf"
raw_text: "thesis/raw/Breakthrough the Suboptimal Stable Point in Value-Factorization-Based Multi-Agent Reinforcement Learning.md"
---

# Breakthrough the Suboptimal Stable Point in Value-Factorization-Based Multi-Agent Reinforcement Learning

## 1. 핵심 아이디어 및 방법 요약

가치 분해 기반 다중 에이전트 강화학습(MARL)에서 알고리즘이 빈번하게 준최적해로 수렴하는 병목 현상을 규명하기 위해 안정점(stable point)이라는 새로운 이론적 개념을 제안한다.
분석을 통해 비최적 안정점의 존재가 성능 저하의 근본 원인임을 밝히고, 단일 라운드 분해에서 최적 행동만을 유일한 안정점으로 만드는 것은 실현 불가능함을 입증한다.
이를 해결하기 위해 열등한 행동을 반복적으로 불안정화하여 걸러내는 다중 라운드 가치 분해(Multi-Round Value Factorization, MRVF) 프레임워크를 수립한다.
직전 선택 행동 대비 음수가 아닌 보상 증분을 측정하고 열등한 행동의 가치를 클리핑함으로써 매 라운드마다 결합 행동을 우수한 안정점으로 전이시키며, 포식자-먹이 및 SMAC 벤치마크에서 기존 최고 수준 모델 대비 견고한 성능 우위를 달성한다.

## 2. MA-SLAM-Goal-Selection 적용점

MA-SLAM-Goal-Selection에서 16대 로봇이 동일한 5셀 왕복 루프를 반복하며 coverage 76.9%에 멈추는 현상은, 다중 로봇의 결합 목표 선택이 국소적인 준최적 안정점에 수렴한 전형적인 사례다.
TASK-165 관측 결과 로봇 7은 (220,87)과 (215,87)을 왕복하며 즉시 보상이 음수(-0.22 ~ -0.31)이고 신규 탐색 면적이 0임에도 불구하고 동일 argmax 행동을 반복했다.
MRVF의 핵심 메커니즘인 '선택된 열등 행동의 보상 클리핑 및 불안정화' 개념을 다중 로봇 추론 구조에 차용할 수 있다.
구체적으로 로봇이 특정 프론티어를 목표로 선택해 이동했으나 신규 탐색 면적(new_free)이 0이거나 유의미한 정보 획득이 없는 경우, 해당 목표 좌표 및 직전 행동의 기대 가치를 일정 라운드 동안 클리핑하여 해당 상태를 의도적으로 불안정점(unstable point)으로 전환시킬 수 있다.
이를 통해 결합 목표 선택기가 비효율적인 왕복 안정점에 정체되지 않고 새로운 원거리 프론티어 안정점을 강제 탐색하도록 유도할 수 있다.

## 3. 연구의 한계 및 연구 공백

저자가 보고한 한계에 따르면 MRVF는 매 라운드마다 결합 가치와 총합 가치를 재계산해야 하므로 계산 복잡도가 O(K(N + 1))로 증가하며, Qtot의 업데이트가 지연되는 문제가 있다.
또한 신경망 근사 오차의 전파와 과도하게 희소한 환경 보상 하에서 오차가 누적될 수 있다는 취약점이 있다.
16대의 로봇이 대역폭 한계와 패킷 유실이 심한 무선 네트워크로 연결된 능동 SLAM 환경에서는 중앙 집중식 결합 가치를 다중 라운드로 반복 계산하는 것이 통신상 불가능하므로, 완전 분산적이고 통신 오버헤드 없는 국소 불안정화 규칙을 개발해야 하는 핵심 연구 공백이 존재한다.
