---
title: "Learning Decentralized Routing Policies via Graph Attention-based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks"
authors: "Federico Lozano-Cuadra, Beatriz Soret, Marc Sanchez Net, Abhishek Cauligi, Federico Rossi"
year: 2025
venue: "arXiv:2510.20436"
archive_path: "C:/AIMLAB/archive/papers/Learning Decentralized Routing Policies via Graph Attention-based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks.pdf"
raw_path: "C:/AIMLAB/thesis/raw/Learning Decentralized Routing Policies via Graph Attention-based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks.md"
---

# 달 지연 감내 네트워크를 위한 그래프 어텐션 기반 분산 강화학습 라우팅 연구 분석

## 핵심 아이디어 및 방법 요약
본 논문은 달 표면 탐사 환경의 지연 감내 네트워크(Lunar Delay-Tolerant Network, LDTN)에서 이동 로버들이 간헐적 연결성과 미지의 이동 패턴 하에 수집한 데이터를 착륙선(기지국)으로 안정적으로 전달하는 완전 탈중앙화 라우팅 기법을 제안한다. 라우팅 문제를 부분 관측 마르코프 결정 과정(POMDP)으로 정식화하고, 중앙 집중식 학습 및 분산 실행(CTDE) 패러다임 기반의 그래프 어텐션 다중 에이전트 강화학습(GAT-MARL) 정책을 수립한다. 각 로버는 1-홉 국소 이웃 노드의 특징(자신 여부, 착륙선 여부, 착륙선 직접 링크 여부, 착륙선 도달 잔여 시간인 TTL, 버퍼 크기, 착륙선까지의 유클리드 거리 등 7차원 벡터)과 TTL 마스킹 인접 행렬을 입력받아, 전역 토폴로지 정보나 패킷 복제(packet duplication) 없이 188 KB 용량의 경량 2계층 GAT 모델을 통해 홉 단위 전달(forwarding) 결정을 수행한다. 몬테카를로 시뮬레이션 결과, 제안된 GAT-MARL은 목적지 예측 수평선 O = 5 조건에서 75.96%의 고유 패킷 전달률을 달성하여 기존 Greedy(70.36%) 및 다중 복제로 인해 에피소드당 최대 424개의 중복 패킷을 생성하는 Spray and Wait(48.54%) 대비 현저히 우수한 전달 성능과 무복제(zero-duplication) 특성을 입증한다. 또한 3~5대 로버로 학습된 모델을 재학습 없이 10대 로버의 150개 미관측 시나리오에 적용했을 때 97.5%(5,362/5,498개)의 고유 패킷을 성공적으로 전달하며 탁월한 확장성을 보인다.

## MA-SLAM-Goal-Selection 연구 적용 및 기여 방안
첫째, 로버의 국소 이웃 특징을 인코딩한 7차원 상태 벡터 및 TTL 마스킹 인접 행렬 구조는 MA-SLAM-Goal-Selection의 관측 공간(observation space) 설계에 직접 도입될 수 있다. 대역폭 제약 하에서 16대 로봇이 이웃의 버퍼 잔여량(|B_n|), 기지국/중계기와의 물리적 거리(d(n, L)), 통신 재연결 예상 시간 등을 관측 벡터에 포함함으로써 통신 병목을 회피하는 중계 목표 및 프론티어 선정 정책을 정밀화할 수 있다.
둘째, 패킷 복제 없는 단일 복사본(single-copy) 기반의 학습형 기회주의 전달 메커니즘은 고용량 2D 점유 격자 지도(grid map) 전송 오버헤드를 경감하는 데 결정적이다. 플러딩(flooding) 방식의 지도 교환은 저대역폭 무선 채널을 즉각 포화시키므로, 향후 기지국이나 고장 난 정적 중계 노드로 향하는 건강한 로봇에게만 지도 조각을 선별 위임하는 릴레이 핸드오프 정책으로 응용 가능하다.
셋째, CTDE 기반의 경량 GAT 아키텍처(188 KB)는 16대 협력 SLAM의 PPO 정책 신경망과 구조적으로 완벽히 부합하며, 시뮬레이션 중앙 학습 후 온보드 분산 추론 형태로 배포하기에 매우 적합하다.

## 한계점 및 본 연구의 차별화 공백
저자가 논문에서 명시한 바와 같이, 제안된 GAT-MARL은 물리적 이동 경로가 사전에 고정된 과학 탐사 웨이포인트를 따른다는 전제하에 데이터 라우팅만을 최적화한 수동적(passive) 통신 기법이다. 로봇들이 통신 연결성을 개선하거나 중계 역할을 수행하기 위해 이동 궤적을 능동적으로 변경하지 않으며, 계획된 경로에 기반한 단기 이동 예측(TTL)의 정확성에 크게 의존하므로 돌발 장애물이나 구동기 고장 시 성능 저하 가능성이 존재한다. 또한 패킷 레벨의 추상화된 시뮬레이터에서 검증되어 실제 점유 격자 지도 SLAM 병합 오버헤드나 물리 무선 채널의 다중 접속 패킷 충돌(MAC-layer contention)이 배제되었다.
이러한 한계는 능동적 목표 선택(Active Goal Selection)과 통신 중계(Relay) 결정을 통합 제어하는 본 연구의 핵심 당위성을 제공한다. MA-SLAM-Goal-Selection은 데이터 라우팅에 종속되지 않고 로봇 스스로 이동 목표 지점을 선택하며, 특히 구동기 고장(actuator failure) 발생 시 고장 로봇을 정적 중계 노드로 지정하고 정상 로봇이 CDS(Connected Dominating Set) 중계망을 형성하여 능동적으로 통신 단절을 복원한다는 점에서 GAT-MARL의 수동적 한계를 뛰어넘는 본질적 학술 가치를 지닌다.
