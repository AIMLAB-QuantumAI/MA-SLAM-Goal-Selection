---
title: "Distributed Fault-Tolerant Multi-Robot Cooperative Localization in Adversarial Environments"
authors: "Tohid Kargar Tasooji, Ramviyas Parasuraman"
year: 2025
venue: "IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS) 2025 (arXiv:2507.06750)"
archive_path: "C:/AIMLAB/archive/papers/Distributed Fault-Tolerant Multi-Robot Cooperative Localization in Adversarial Environments.pdf"
raw_path: "C:/AIMLAB/thesis/raw/Distributed Fault-Tolerant Multi-Robot Cooperative Localization in Adversarial Environments.md"
---

# 적대적 환경 하 분산 결함 허용 다중로봇 협력 위치추정 연구 분석

## 핵심 아이디어 및 방법 요약
본 논문은 센서 조작 공격(Sensing Danger Zones, SDZ) 및 무선 통신 재밍(Communication Danger Zones, CDZ)이 존재하는 적대적 환경에서 다중로봇 시스템의 위치추정 정확도와 회복 탄력성을 보장하는 큐비처 칼만 필터(CKF) 기반의 분산 결함 허용 협력 위치추정(Cooperative Localization, CL) 프레임워크를 제안한다. 통신 대역폭 낭비와 네트워크 혼잡을 줄이면서 강건한 상태 추정을 유지하기 위해, 실시간 네트워크 대수적 연결성(lambda_2(G)), 측정 혁신(innovation, ||Lambda_ij,k||), 국소 위험 구역 인자를 동적으로 반영하는 적응형 이벤트 구동 통신(event-triggered communication) 임계값 함수 delta_ij(G)를 도입한다. 혁신 잔차 기반 공격 탐지기와 이벤트 탐지기를 결합하여 왜곡된 상대 거리·방위각 측정치를 실시간으로 차단하며, 립시츠 연속성 가정 하에서 상태 추정 오차가 유한한 상계로 수렴함을 이론적으로 증명한다. Robotarium 시뮬레이션-하드웨어 플랫폼 상에서 3m x 3m 격자 영역 내 17대의 이동 로봇이 리더-추종자 궤적을 추종하는 실험을 수행하였으며, 제안된 적응형 이벤트 구동 CKF가 기존 EKF 및 UKF 기준선 대비 평균 제곱 위치추정 오차(MSLE)와 통신 전송 효율 면에서 우수한 성능을 입증한다.

## MA-SLAM-Goal-Selection 연구 적용 및 기여 방안
첫째, 대수적 연결성(lambda_2(G)) 및 측정 혁신 기반의 적응형 이벤트 구동 통신 전략은 16대 협력 능동 SLAM의 바이트 예산 제약 해결에 직접 응용될 수 있다. 고정 주기로 점유 격자 지도를 브로드캐스트하는 대신, 국소 그래프의 연결성 상태와 로봇의 새로운 프론티어 관측 혁신량이 임계값을 초과할 때에만 선별적으로 서브맵 패킷을 전송하도록 통신 스케줄을 최적화할 수 있다.
둘째, 센서 및 통신 위험 구역(SDZ/CDZ) 적응 메커니즘은 간헐적 무선 음영 지역이나 벽체 차폐가 심한 실내 환경에서 유용하다. 통신 품질이 급격히 저하되는 영역에서는 전송 횟수를 줄이고, 대신 인접한 고장 로봇이나 전담 중계기(relay)를 경유하여 정보를 우회 전달하는 정책을 유도하는 수학적 규칙으로 활용 가능하다.
셋째, 칼만 혁신 잔차 기반 결함 판정은 MA-SLAM-Goal-Selection의 로봇 고장 시나리오(FAULT_MODE='actuator_failed')에서 이웃 로봇의 구동 정지나 센서 고장을 비동기적으로 탐지하는 모니터링 모듈로 채택될 수 있다.

## 한계점 및 본 연구의 차별화 공백
저자가 논문 제IV절 및 제V절에서 직접 명시한 한계에 따르면, 본 연구는 센서 잡음과 적대적 공격 행동의 사전 모델링이 정확하다는 가정을 전제하고 있으며(현실 환경에서 불일치 가능), 적응형 임계값 파라미터(alpha, gamma, zeta_s, zeta_c)의 정밀한 학습 기반 튜닝이 결여되어 수동 설정에 의존한다. 또한 실증 실험이 3m x 3m 크기의 제한된 Robotarium 환경에서 단순한 리더 궤적 추종 시나리오에 머물러 있어, 미지의 복잡한 대규모 환경 탐색, 2차원 격자 지도 작성(mapping), 루프 클로저, 프론티어 탐색 및 장애물 회피 동역학이 포함되지 않았다.
이러한 한계는 복잡한 대형 실내 환경에서 16대 로봇이 미지의 지도를 능동적으로 탐색하고 작성하는 본 연구(MA-SLAM-Goal-Selection)의 도전적 목표와 학술적 기여를 확고히 뒷받침한다. Tasooji 연구가 기지의 좁은 공간 내 단순 위치추정(CL)과 측정치 차단에 머문 것과 달리, 우리 연구는 넓은 실내 공간에서 고장 난 로봇의 위치에 잔존하는 공간적 신념(spatial belief)을 회수하고 정적 릴레이로 전환하여 전체 지도의 완성도(coverage)를 완수하는 능동 SLAM 및 프론티어 목표 선택을 다룬다는 점에서 결정적인 학술적 차별성을 확보한다.
