---
title: "Distributed Detection of Adversarial Attacks for Resilient Cooperation of Multi-Robot Systems with Intermittent Communication"
authors: "Rayan Bahrami, Hamidreza Jafarnejadsani"
year: 2024
venue: "arXiv:2410.04547 (submitted to IEEE)"
archive_path: "C:/AIMLAB/archive/papers/Distributed Detection of Adversarial Attacks for Resilient Cooperation of Multi-Robot Systems with Intermittent Communication.pdf"
raw_path: "C:/AIMLAB/thesis/raw/Distributed Detection of Adversarial Attacks for Resilient Cooperation of Multi-Robot Systems with Intermittent Communication.md"
---

# 간헐적 통신 하 적대적 공격 분산 탐지 및 회복 탄력적 협력 연구 분석

## 핵심 아이디어 및 방법 요약
본 논문은 악의적 에이전트의 기만 공격(deception attack)과 서비스 거부(DoS) 공격으로 인한 임의의 시변·간헐적 통신 환경에서 다중 에이전트 시스템의 합의(consensus) 및 대형 제어(formation)를 보장하는 분산 적대 공격 탐지 프레임워크를 제안한다. 순간적인 네트워크 연결성 유지가 불가능한 이동 로봇 환경의 특성을 반영하여, 시변 라플라시안 행렬이 특정 시간 윈도우 T 동안 적분 관점에서 양의 대수적 연결성을 만족하는 (mu, T)-PE(Persistence of Excitation) 연결성 조건을 정립한다. 이론적 분석을 통해 시간 적분 기반 정적 중첩 그래프가 최소 (F + 1)-정점 연결성((F + 1)-vertex-connected) 또는 (F + 1)-강건성((F + 1)-robustness)을 가질 때 F개의 악의적 노드 집합을 분리하고 지수적 수렴 안정성(finite-gain L_p stable)을 달성할 수 있음을 증명한다. 각 에이전트가 1-홉 또는 2-홉 국소 이웃 정보만을 활용하는 재구성 가능한 분산 관측기(Algorithm 1, 계산 복잡도 O(|V|^2))를 설계하여 잔차(residual) 기반으로 적대적 노드를 실시간 격리한다. 8대 로봇 네트워크(기존 DP-MSR 대비 우수성 입증) 및 9대의 악의적 노드가 포함된 84대 대규모 네트워크(이항 분포 링크 탈락 DoS 환경) 시뮬레이션을 통해 제안 기법의 탐지 및 합의 수렴 성능을 검증한다.

## MA-SLAM-Goal-Selection 연구 적용 및 기여 방안
첫째, 적분 관점의 연결성((mu, T)-PE connectivity) 이론은 16대 로봇의 대역폭 제한 협력 SLAM에서 간헐적 연결성을 수학적으로 모델링하는 강력한 도구를 제공한다. 로봇 간 항시 연결이 단절되는 광역 환경에서 모든 에이전트 간 직접 통신이 매 시점 유지될 필요 없이, 주기 T 이내에 적분 관점의 정보 교환 경로가 형성되면 전체 지도의 일관성과 합의가 보장됨을 이론적으로 정당화할 수 있다.
둘째, 국소 관측기 잔차(observer residual) 기반 결함 탐지 방식은 MA-SLAM-Goal-Selection의 로봇 구동기 고장(FAULT_MODE='actuator_failed') 및 통신 블랙아웃 탐지에 유용하게 적용될 수 있다. 중앙 서버의 상태 감시나 에이전트의 자발적 고장 신고에 의존하지 않고, 인접 로봇 간 주고받는 위치·상태 잔차를 통해 고장으로 정지한 동료 로봇을 국소적으로 식별하여 즉각 중계 노드로 지정하는 분산 판정 규칙을 수립할 수 있다.
셋째, 84대 규모의 희소 그래프(sparse graph)에서 입증된 1-홉 및 2-홉 국소 정보 기반 분산 의사결정 구조는 16대 다중로봇 능동 SLAM 시스템의 통신 패킷 바이트 제한 조건에서 메시지 교환량을 최소화하는 아키텍처 설계에 부합한다.

## 한계점 및 본 연구의 차별화 공백
저자가 논문 제VI절 및 제VII절에서 밝힌 바와 같이, 국소 관측기는 통신 모드 전환 시 초기 상태를 재설정하므로 네트워크 위상 전환 빈도가 과도하게 높아 체류 시간(dwell time) 가정을 위반하면 관측기 잔차가 과도 응답 상태에 머물러 공격 탐지 성능이 급격히 저하된다. 또한 대규모 네트워크에서는 관측 영역 외부와의 결합 항으로 인해 보수적인 임계값을 설정해야 하므로 합의 수렴 속도가 느려지며, 시스템 모델이 1차 또는 2차 연속 선형 합의 동역학에 국한되어 2차원 공간 점유 격자 지도(occupancy grid map) SLAM, 프론티어 탐색, 이산 목표 선택을 포괄하지 못한다.
이러한 한계는 본 연구(MA-SLAM-Goal-Selection)가 해결하고자 하는 능동 협력 SLAM의 가치를 선명하게 부각한다. Bahrami 연구는 고장·적대적 노드를 단순히 배제하고 격리(isolate)하는 소극적 방어에 집중한 반면, 우리 연구는 구동기 고장으로 멈춘 로봇이 보유한 관측 지도 조각을 회수하고 해당 기체를 정적 무선 중계기(static relay) 및 데이터 보관소(data vault)로 전환하여 군집 전체의 탐색 효율을 오히려 방어·향상시키는 적극적 자원 회수 메커니즘을 제안한다는 점에서 결정적 차별성을 확보한다.
