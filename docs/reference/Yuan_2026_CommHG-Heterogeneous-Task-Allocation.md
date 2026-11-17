---
title: Communication-Aware Heterogeneous Graph Learning for Decentralized Multi-Human Multi-Robot Task Allocation
authors: Ziqin Yuan, Ruiqi Wang, Baijian Yang, Byung-Cheol Min
year: 2026
venue: arXiv:2609.32935
paper_path: archive/papers/Communication-Aware Heterogeneous Graph Learning for Decentralized Multi-Human Multi-Robot Task Allocation.pdf
raw_text_path: thesis/raw/Communication-Aware Heterogeneous Graph Learning for Decentralized Multi-Human Multi-Robot Task Allocation.md
---

## 핵심 아이디어 및 방법 요약

이 논문은 희소한 인간 감독 자원과 분산 로봇 실행이 결합된 다수인간-다수로봇(MH-MR) 시스템에서, 통신 제약 문제를 극복하기 위한 통신 인식 이종 그래프 학습 프레임워크인 CommHG를 제안한다.
정보의 수신 가능 여부와 정보 신선도(Age of Information, AoI)를 반영하여 국소 그래프 토폴로지를 동적으로 구성하고, 로봇이 어떤 운영자에게 언제 질의할지, 동료 로봇과 언제 정보를 공유할지 결정하는 통신 행동을 도입한다.
작업 할당 헤드와 통신 헤드를 협력적 MARL(PPO)로 공동 최적화함으로써 통신 및 감독 자원을 절약하면서 작업 완수도를 극대화한다.
최대 16대 로봇, 6명의 인간, 112개 작업으로 구성된 대규모 이종 벤치마크 상에서 통신 불능 및 지연 확률을 10%, 20%, 30%로 증가시키는 가혹한 제약 하에 실험을 진행하였으며, 대규모 시나리오에서 가장 강력한 기준선 대비 적시 가중 임무 완수율을 약 10%p 향상시킴을 입증한다.

## MA-SLAM-Goal-Selection 연구 적용점

이 논문은 우리 연구와 정확히 동일한 16대 로봇 규모(16 robots)를 다루며, 대역폭 및 통신 링크 제약(패킷 유실 및 지연) 환경을 명시적으로 가정하고 있어 연구 설정 측면에서 가장 직접적인 비교와 차용점을 제공한다.
첫째, 통신 상태와 정보 신선도(AoI)에 따라 신경망 입력을 조건화하는 구조는, 로봇들이 통신 지연으로 인해 이미 동료가 점유하거나 소멸시킨 프론티어를 여전히 유효한 것으로 오인하여 발생하는 충돌 및 왕복(cycling)을 방지하는 데 핵심적인 기법이다.
둘째, 탐색 목표 선택과 통신 시점 결정을 분리하지 않고 공동 정책으로 학습하는 접근법은, 대역폭이 극도로 제한된 능동 SLAM에서 모든 스텝마다 맵 패킷을 전송하는 대신 주요 프론티어를 발견하거나 고착 징후가 있을 때만 선택적으로 패킷을 교환하는 지능형 통신 프로토콜로 확장할 수 있다.

## 연구의 한계점 및 본 연구의 기여 공백

원문에서 확인되는 구조적 한계는 작업이 사전에 공간 좌표와 작업 요구량이 고정된 이산적 관심 지점(POIs)으로 단순화되어 있으며, 인간 감독자와의 원격 개입/질의 메커니즘에 상당 부분 의존한다는 점이다.
또한 라이다 센서의 실시간 레이캐스팅을 통한 2D 점유 격자 지도(occupancy grid map)의 점진적 확장과 루프 결합(loop closure) 같은 고유한 능동 SLAM의 공간 추론 메커니즘을 포함하지 않는다.
우리 연구는 인간 감독관이 전혀 개입할 수 없는 완전 자율 16대 로봇 협력 SLAM 환경에서, 실시간으로 변화하는 점유 지도 및 프론티어 플로우를 바탕으로 대역폭 제약 하에서도 확률적 추론 샘플링(T=1 softmax)을 통해 cycling 고착을 자발적으로 돌파하고 95% 이상의 완전한 맵 탐색을 달성한다.
