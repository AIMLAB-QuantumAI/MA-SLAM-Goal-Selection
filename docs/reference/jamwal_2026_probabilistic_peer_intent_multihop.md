---
title: Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation
authors: Saurbh Singh Jamwal, Nived Chebrolu, Shivaram Kalyanakrishnan
year: 2026
venue: arXiv:2609.22726
archive_path: archive/papers/Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation.pdf
raw_text_path: thesis/raw/Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation.md
---

# Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation 레퍼런스 분석

## 1. 핵심 아이디어 및 방법 요약

이 연구는 통신 제약 환경에서 분산 몬테카를로 트리 탐색(Decentralized MCTS) 기반 다중 로봇 탐색의 조율 효율성을 높이기 위해 확률적 동료 의도(Probabilistic Peer Intent, PPI)와 멀티홉(Multi-hop, MH) 계획 전파 메커니즘을 제안한다.
기존 분산 MCTS 플래너(DMCE 등)는 동료의 계획을 불연속 웨이포인트 시퀀스로만 교환하여 주변 경로에 미치는 공간적 영향을 연속적으로 반영하지 못하는 한계가 있었다.
PPI는 동료 로봇의 계획된 이동 경로를 2D 공간상의 연속적인 확률적 의도 맵으로 변환하여, 각 로봇이 로컬 MCTS 행동 평가 시 동료가 탐색할 예정인 영역의 정보 이득을 확률적으로 감쇄(discount)시킨다.
멀티홉 계획 전파는 직접 1-hop 통신 범위 밖의 동료 계획까지 Ad-hoc 릴레이로 수신하여 분산 계획 시 팀 전체의 인지 범위를 넓힌다.
시뮬레이션 및 실기 3대 실험을 통해 두 메커니즘의 성능을 검증하면서, 특히 복도나 터널 등 협소 환경에서는 과도한 멀티홉 전파가 공유 통로 기피로 인한 공간적 의도 노출(spatial intent exposure)을 초래하여 오히려 탐색 효율을 떨어뜨릴 수 있다는 중요한 구조적 현상을 밝혀낸다.

## 2. MA-SLAM-Goal-Selection 연구에 빌려올 수 있는 구체적 아이디어

우리 연구실의 능동 SLAM 환경(16대 로봇, 통신 transport 제약)에서 logistics와 같이 복도와 통로가 좁은 맵에서 발생하는 cycling 및 목표 쏠림 현상에 대해 이 논문의 분석은 결정적인 설계 지침을 준다.
동료 로봇의 계획을 단순한 이진 충돌 마스크가 아니라 연속적인 확률 분포 필드(PPI)로 표현하는 기법은, 우리 모델의 관측 입력(observation) 또는 보조 특징(auxiliary feature)으로 직접 변환할 수 있다.
이를 통해 신경망 정책이 동료가 진행 중인 프론티어 주변의 가치를 부드럽게 감쇄하여 서로 다른 통로로 자연스럽게 분산되도록 유도할 수 있다.
또한 논문에서 지적한 협소 공간에서의 멀티홉 전파 부작용(상호 의도 노출로 인한 방황)은, 우리 대역폭 제한 통신에서 동료 정보 교환 범위를 국소 홉(1-hop) 또는 국소 반경(local window 33)으로 제한하는 설계가 왜 탐색 효율(의사결정 수 낭비 방지)에 오히려 필수적인지를 뒷받침하는 핵심 근거가 된다.

## 3. 이 연구의 한계와 우리 연구의 기여 포인트

MCTS 기반의 온라인 롤아웃은 트리 분기 수와 깊이에 따라 상당한 계산 자원을 소모하므로, 16대 대규모 로봇 팀이 고빈도로 실시간 의사결정을 수행해야 하는 우리 환경에 직접 배포하기에는 계산 병목이 심각하다(실제 실험도 3대로 제한).
또한 온라인 서치 방식은 통신이 순간적으로 단절되었을 때 로봇의 정책적 관성을 유지하기 어렵고 이전 방문 이력을 휴리스틱에만 의존한다.
이러한 한계는 복잡한 의도 추론과 공간적 감쇄 계산을 오프라인 분산 강화학습(DRL) 정책으로 내재화하여, 온라인에서는 밀리초 수준의 초고속 추론으로 cycling 없는 목표 선택을 달성하려는 우리 연구의 차별화된 학술적 공백을 뚜렷하게 부각한다.
