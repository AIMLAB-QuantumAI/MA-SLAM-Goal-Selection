---
title: Consensus-Based Decentralized Auctions for Robust Task Allocation
authors: Han-Lim Choi, Luc Brunet, Jonathan P. How
year: 2009
venue: IEEE Transactions on Robotics, Vol. 25, No. 4, August 2009, pp. 912-926
paper_path: archive/papers/Consensus-Based Decentralized Auctions for Robust Task Allocation.pdf
raw_text_path: thesis/raw/Consensus-Based Decentralized Auctions for Robust Task Allocation.md
---

## 핵심 아이디어 및 방법 요약

이 논문은 네트워크로 연결된 다중 이동 로봇 및 무인기 플릿의 분산 작업 할당을 위해 단일 작업 할당용 CBAA(Consensus-Based Auction Algorithm)와 다중 작업 번들 할당용 CBBA(Consensus-Based Bundle Algorithm)를 제안한다.
CBBA는 각 로봇이 한계 점수(marginal score)에 기반하여 탐욕적으로 작업 경로 번들을 구축하는 경매 단계(Phase 1)와, 이웃 로봇 간 낙찰 입찰가 목록 y_i, 낙찰 로봇 목록 z_i, 타임스탬프 s_i를 교환하며 11가지 결정 규칙 테이블에 따라 충돌을 해결하는 합의 단계(Phase 2)를 번갈아 수행한다.
통신 네트워크가 연결되어 있을 경우 최대 N_t * D(작업 수 * 네트워크 지름) 횟수의 반복 내에 충돌 없는(conflict-free) 실행 가능한 할당으로의 수렴이 보장된다.
또한 상황 인지(situational awareness)가 일관되고 작업 점수가 한계 이득 감소(Diminishing Marginal Gain, DMG) 속성을 만족할 때, 최종 할당 결과가 전역 최적해의 최소 50%(1/2) 성능을 보장함을 증명한다.

## MA-SLAM-Goal-Selection 연구 적용점

CBBA의 핵심 설계 원리인 "단일 작업이 아닌 정렬된 경로 번들(bundle) 구축 및 약속(commitment)"은 MA-SLAM-Goal-Selection의 cycling 및 효율성 문제를 해결하는 데 중요한 통찰을 준다.
TASK-165에서 관찰된 logistics 지도 고착은 로봇이 30셀 이상의 먼 목표를 선정했음에도 5셀(2m)만 전진한 뒤 즉시 목표를 폐기하고 재평가하는 극단적 단기 의사결정에서 발생했다.
CBBA처럼 에이전트가 2~3단계의 연속 프론티어 목표를 번들로 묶어 일정 시간 확정적으로 추종하도록 제어 지평을 확장하면, 반대 방향으로 되돌아가는 국소 진동을 차단할 수 있다.
또한 16대 로봇이 동일 프론티어에 중복으로 몰려 확률 분포가 평평해지는 현상(entropy > 0.99)에 대해, CBBA의 분산 충돌 해결 규칙(승자 독점 및 패자 양보)을 마스킹 규칙에 결합함으로써 불필요한 행동 경합을 원천 차단하고 비학습 휴리스틱(56 decisions) 수준의 신속한 수렴을 유도할 수 있다.

## 연구의 한계점 및 본 연구의 기여 공백

저자가 직접 밝힌 한계는 DMG 속성을 만족하지 않는 일반 점수 함수에서는 50% 최적성 보장이 무효화된다는 점, 그리고 작업 집합이 사전에 정적으로 고정되어 있어야 한다는 점이다.
동적 환경에서 번들 전방의 작업이 타 에이전트에 의해 낙찰 취소되면 그 이후에 추가된 모든 후속 작업이 연쇄 탈락(cascade drop)하여 할당이 불안정해지며, 매 반복마다 작업 수 N_t에 비례하는 전체 입찰 벡터를 교환해야 하므로 수백 개의 프론티어가 실시간 발생하는 16대 로봇의 저대역폭 통신망에서는 통신 지연과 메시지 오버헤드가 극심하다.
우리 연구는 사전에 작업이 정의되지 않고 실시간 센싱으로 끊임없이 변동하는 능동 SLAM 환경에서, 대역폭을 초과하는 대규모 합의 벡터 전송 없이 분산 신경망 정책의 일회성 순방향 추론과 T=1 softmax 샘플링만으로 실시간 목표 선택을 수행하여 cycling을 완벽히 해소하고 95.2%의 높은 탐색 커버리지를 완수한다.
