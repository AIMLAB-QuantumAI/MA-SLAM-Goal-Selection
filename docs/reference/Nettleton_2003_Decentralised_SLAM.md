---
title: "Decentralised SLAM with Low-Bandwidth Communication for Teams of Vehicles"
authors:
  - "Eric Nettleton"
  - "Sebastian Thrun"
  - "Hugh Durrant-Whyte"
  - "Salah Sukkarieh"
year: 2003
venue: "Field and Service Robotics (FSR 2003)"
archive_path: "archive/papers/Decentralised SLAM with Low-Bandwidth Communication for Teams of Vehicles.pdf"
raw_path: "thesis/raw/Decentralised SLAM with Low-Bandwidth Communication for Teams of Vehicles.md"
tags:
  - SLAM
  - Multi-Robot
  - Decentralised-SLAM
  - Low-Bandwidth
  - Covariance-Intersection
---

# Nettleton 2003 — Decentralised SLAM with Low-Bandwidth Communication for Teams of Vehicles

## 1. 기본 정보 및 서지 사항

- 논문 제목: Decentralised SLAM with Low-Bandwidth Communication for Teams of Vehicles
- 저자: Eric Nettleton, Sebastian Thrun, Hugh Durrant-Whyte, Salah Sukkarieh (Australian Centre for Field Robotics, University of Sydney & Carnegie Mellon University)
- 발표 연도: 2003년
- 게재지: Field and Service Robotics (FSR 2003) / Springer STAR Series (ANSER 프로젝트 일환)
- 원본 파일 경로:
  - PDF 원본: [Decentralised SLAM with Low-Bandwidth Communication for Teams of Vehicles.pdf](file:///C:/AIMLAB/archive/papers/Decentralised%20SLAM%20with%20Low-Bandwidth%20Communication%20for%20Teams%20of%20Vehicles.pdf)
  - 추출 텍스트: [Decentralised SLAM with Low-Bandwidth Communication for Teams of Vehicles.md](file:///C:/AIMLAB/thesis/raw/Decentralised%20SLAM%20with%20Low-Bandwidth%20Communication%20for%20Teams%20of%20Vehicles.md)

## 2. 핵심 아이디어 및 방법론 요약

이 논문은 통신 대역폭이 엄격히 제한된 다중 이동체 환경에서 전체 지도 공분산 행렬을 전송하는 기존 EKF SLAM의 통신 복잡도 O(N^2) 병목을 해결하기 위해 정보 필터(Information Filter)와 공분산 교차(Covariance Intersection, CI) 기반의 분산 SLAM 알고리즘을 제안한다. 맵과 로봇 상태를 정보 형식(정보 행렬 Y = P^-1, 정보 벡터 y = P^-1 x)으로 표현하여 노드 간 임의의 네트워크 지연이 존재하더라도 새로운 정보를 가산(additive) 방식으로 일관되게 융합한다. 각 점대점(point-to-point) 통신 링크마다 독립적인 채널 필터(channel filter)를 두고 CI 알고리즘을 적용함으로써 데이터 순환(loop)에 따른 이중 계산(double counting) 문제를 방지하고 정보 일관성을 수학적으로 보장한다. 통신 자원에 맞춰 전송할 서브맵 크기를 임의로 조절할 수 있도록 정보 획득량(information gain)이 가장 크면서 아직 전송되지 않은 특징점들을 우선 선택하여 전송하는 상수 시간(constant time) 통신 전략을 수립한다. 1500m x 1500m 환경에서 100대의 로봇과 100개의 특징점이 배치된 대규모 시뮬레이션을 수행하여, 매 통신 주기(0.1Hz)마다 단 5개의 특징점 서브맵만 전송하더라도 전체 지도를 전송하는 N^2 방식에 근접한 정확도와 일관성을 유지함을 입증한다.

## 3. MA-SLAM-Goal-Selection 연구와의 연결 및 차용 아이디어

Nettleton et al.의 연구는 다중로봇 능동 SLAM(MA-SLAM) 연구에서 통신 대역폭 제약을 다룬 가장 기초적이고 직접적인 고전 선행 연구다.

첫째, 정보 가치 기반 선별 전송(information gain-based selective communication) 원리를 차용할 수 있다. 16대의 로봇이 넓은 미지 영역을 탐사할 때 모든 점군이나 격자 지도를 브로드캐스트하는 것은 대역폭 초과를 야기하므로, 아직 공유되지 않았거나 불확실성을 가장 크게 줄여줄 수 있는 핵심 프론티어(frontier) 및 키프레임 정보만을 우선순위화하여 전송 패킷을 구성하는 이론적 논거로 활용한다.

둘째, 채널 필터와 정보 증분(information increment) 정식화(Y_ij = Y_Chan(k|k) - Y_Chan(k|k-1)) 개념은 다중 에이전트 간 중복 정보 누적으로 인한 과대확신(overconfidence)과 데이터 인세스트(data incest)를 차단하는 원천 기법이다. 우리 연구의 분산 지도 병합 및 목표 지점 경매/합의 메커니즘에서 중복 수신 패킷에 의한 보상 왜곡을 방지하는 구조 설계에 직접 응용된다.

셋째, 로봇 수와 맵 크기가 증가하더라도 통신 부하를 상수 수준(constant time)으로 억제해야 한다는 설계 목표는, 16대 로봇으로 확장되는 우리 시스템의 통신 제약 타당성을 입증하는 강력한 선행 비교군으로 설정된다.

## 4. 연구의 한계 및 우리 연구의 기여 공백 분석

저자가 명시한 바와 같이 본 아키텍처는 루프가 없는 점대점 통신망을 전제로 하거나 링크별 채널 필터 관리에 의존하므로, 동적 애드혹 토폴로지 변경이나 패킷 브로드캐스트 환경에서 채널 필터 상태 동기화 오버헤드가 발생한다. 또한 공분산 교차(CI) 기법 자체가 상호 상관관계를 알 수 없는 상태에서 일관성을 유지하기 위해 필연적으로 보수적인 추정을 수행하므로 최적 추정 대비 정보 손실이 수반된다.

더욱 결정적인 한계는 이 논문이 사전에 주어진 궤적을 따라 이동하는 수동적(passive) SLAM 추정 문제만을 다루었을 뿐, 통신 대역폭과 지도 불확실성을 고려하여 로봇이 어디로 이동할지 능동적으로 결정하는 협력적 탐색 및 목표 선택(active goal selection) 문제를 일절 다루지 않았다는 점이다.

또한 통신 주기를 고정 0.1Hz로 가정하고 물리 계층/전송 계층의 패킷 충돌, 지연 분산, 패킷 드롭과 같은 현실적 무선 채널 역학을 생략했다.

이러한 공백은 우리 연구가 16대 로봇의 능동적 협력 SLAM 목표 선택을 심층 강화학습 정책으로 자율화하고, 전송 계층의 패킷 단위 동역학(packet drop, latency)을 시뮬레이션에 통합하여 통신과 탐색 행동을 공동 최적화하는 핵심 기여로 직결된다.
