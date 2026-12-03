---
title: Dual-Attention Heterogeneous GNN for Multi-robot Collaborative Area Search via Deep Reinforcement Learning
authors: Lina Zhu, Jiyu Cheng, Yuehu Liu, Wei Zhang
year: 2026
venue: arXiv:2601.03686
paper_path: archive/papers/Dual-Attention Heterogeneous GNN for Multi-robot Collaborative Area Search via Deep Reinforcement Learning.pdf
raw_text_path: thesis/raw/Dual-Attention Heterogeneous GNN for Multi-robot Collaborative Area Search via Deep Reinforcement Learning.md
---

## 핵심 아이디어 및 방법 요약

이 논문은 다중로봇 협력 탐색에서 미지 영역 탐사(exploration)와 특정 관심 대상(interesting targets) 수색·구조(coverage)의 상충되는 목표를 조율하기 위해 심층 강화학습 기반 이중 어텐션 이종 그래프 신경망(DA-HGNN)을 제안한다.
이 프레임워크는 로봇 노드, 프론티어 노드, 관심 대상 노드와 이들의 과거 이력 상태를 하나의 이종 그래프(heterogeneous graph)로 모델링한다.
이중 어텐션 메커니즘은 로봇과 후보 목표 간의 시공간적 구조 의존성을 포착하는 관계 인식 어텐션(relational-aware attention)과, 프론티어와 표적 간의 이질적 특성을 분리하여 탐색과 수색 목표를 디커플링하는 유형 인식 어텐션(type-aware attention)으로 구성된다.
iGibson 시뮬레이터 상에서 실제 3D 실내 공간인 Gibson 및 MatterPort3D 데이터셋을 기반으로 3대, 4대, 5대의 로봇을 배치하여 기존 균일(homogeneous) 그래프 및 DRL 기준선 대비 탐색 시간 및 표적 탐지율의 통계적 개선을 입증한다.

## MA-SLAM-Goal-Selection 연구 적용점

MA-SLAM-Goal-Selection에서 프론티어 클러스터와 16대 로봇 간의 상호작용을 분동적 위상 구조로 파악하는 데 유용한 통찰을 제공한다.
DA-HGNN은 로봇 간 간섭 관계와 로봇-프론티어 간 정보 이득 관계를 분리하여 어텐션을 계산함으로써, 에이전트 간 불필요한 목표 경합을 방지하고 프론티어 목표 할당의 효율을 높인다.
특히 그래프 노드에 과거 이력 상태(historical states)를 명시적으로 주입하는 설계는, TASK-165 보고서에서 확인된 feed-forward 모델의 한계(과거 방문 정보 부재로 인해 동일 입력이 들어왔을 때 동일한 결정을 내리며 5셀 주기로 왕복하는 결정적 폐회로)를 극복하기 위한 강력한 네트워크 구조적 해결책이 될 수 있다.
신경망 수준에서 과거 방문 및 목표 이력을 기억하면 평가 시 argmax를 취하더라도 상태 반복에 빠지지 않고 자발적으로 고착을 탈출할 수 있다.

## 연구의 한계점 및 본 연구의 기여 공백

원문에서 확인되는 명확한 한계는 실험이 3대에서 5대 수준의 소규모 로봇 팀과 150m^2 이하의 단일 실내 씬에 한정되어 검증되었으며, 로봇 간 통신 대역폭 제한이나 패킷 지연·유실 환경을 전혀 고려하지 않고 전역 그래프 형성을 가정한 점이다.
16대 로봇과 대규모 맵에서 발생하는 수백 개의 프론티어 노드를 매 의사결정마다 완전한 이종 그래프 어텐션으로 연결하는 것은 대역폭 제한 네트워크 하에서 통신 오버헤드 때문에 직접 배치가 불가능하다.
우리 연구는 16대 로봇 규모의 통신 제약 능동 SLAM 환경에서 국소 관측 윈도우(local window 33)와 가벼운 분산 정책을 채택하고, 확률적 추론 샘플링(T=1 softmax)을 적용하여 복잡한 전역 그래프 통신 없이도 56~156 decisions 내에 95% 이상의 커버리지를 신속하게 완성한다.
