# Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions

## 서지
- 저자: Derek Ming Siang Tan, Jimmy Chiun, Yuhong Cao, Guillaume Sartoretti
- 제목: Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions
- venue(학술지·학회 전체 이름): IEEE Robotics and Automation Letters
- 연도 / 권(호) / 쪽 / 월: 2023년 / 8권 1호 / 272-279쪽 / 2023년 1월
- DOI 또는 arXiv ID: 10.1109/LRA.2022.3224667
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.md (원문 PDF: C:\AIMLAB\archive\papers\Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.pdf)
- 원문 형태: 게재본 (IEEE RA-L Vol. 8, No. 1, pp. 272-279, January 2023 확인)

## 문제 정의
복잡한 미지 장애물 환경에서 통신 두절(communication dropouts)이 발생하는 경우, 원시 이동 행동(primitive actions)에 의존하는 기존 분산 다중 로봇 탐색 기법은 동료 로봇의 의도를 파악하지 못해 중복 탐색과 진동에 빠진다. 고전적 통신 인지 기법은 통신 단절 시 온라인 재계획 연산량이 폭증하며, 반대로 통신이 완전히 차단되면 분산 조율 메커니즘이 붕괴된다.

## 해결 방법과 핵심 아이디어
매크로 행동 기반 분산 탐색 신경망(Macro Action Decentralized Exploration Network, MADE-Net)을 제안한다 (원문 3-5쪽, Section III 및 IV).
1. 매크로 행동(Macro Actions) 공간: 원시 이동 명령 대신 국소 프론티어 목표 칸을 직접 매크로 행동으로 선택하고, 로봇이 목표에 도달할 때까지 매크로 행동을 지속 수행하여 의사결정 빈도를 낮추고 장기적 의도를 형성한다.
2. 통신 불변 특징(Communication-Invariant Features): 통신이 단절되어 국소 지도 교환이 불가능해져도, 동료의 위치 관측 및 신경망 내부 은닉 상태(hidden states)를 통해 동료의 상위 의도를 암묵적으로 추론한다.
3. 중앙 훈련 분산 실행(CTDE): 학습 시점에는 중앙 크리틱이 팀 전체의 경험을 활용해 신용 할당을 수행하고, 실행 시점에는 분산 정책망이 국소 인지 정보만으로 매크로 행동을 선택한다.

## 성능 기여
통신 성공률 100% 조건에서 MADE-Net은 고전 및 DRL baseline 대비 가장 적은 총 스텝 수(45)와 가장 짧은 이동 거리(154 m)로 탐색을 완료했다 (원문 6쪽, Section V-A, Fig. 4).
통신 성공률이 0%(완전 통신 두절)로 떨어져도 MADE-Net은 이동 거리 증가가 가장 미미하여 통신 단절에 대한 강력한 내성을 입증했다 (원문 6쪽, Fig. 5(b)).
모든 통신 성공률 조건(0%, 50%, 80%, 100%)에서 프리드먼 검정(Friedman Test, p < 0.0001) 및 본페로니 사후 윌콕슨 검정(p < 0.001)을 통해 통계적으로 유의미한 우수성을 검증했다 (원문 6쪽).
현실적 3D Gazebo 시뮬레이션(20x20 m²부터 60x60 m²까지, 로봇 2대에서 6대)에서도 확장성을 입증했다 (원문 7쪽, Section V-B, Fig. 7).

## 평가 규모와 관행
- 환경·데이터: 
  - 2D 그리드 월드: 무작위 생성된 복잡도 증가 20 × 20 미관측 그리드 맵 10종. 4개 시작 위치 모서리 × 4 통신 성공률(0%, 50%, 80%, 100%) = 총 960회 시행 (원문 5-6쪽 Section V-A).
  - 3D Gazebo 물리 시뮬레이션: ROS 및 Gazebo 기반 4개 환경 (20×20, 30×30, 40×40, 60×60 m²), RTAB-Map SLAM 및 TEB 로컬 플래너 연동 (원문 7쪽 Section V-B).
- 에이전트 수: 2D 연구 시 3대 로봇; 3D Gazebo 확장성 연구 시 2대에서 6대 로봇 (원문 5쪽, 7쪽).
- 비교 기준선: 5개 (고전 3개 + DRL 2개). 1) NF (Nearest Frontier), 2) UB (Utility-Based), 3) PB (Dec-MDP Planning-Based), 4) DME-DRL (원시 행동 MADDPG), 5) MADE-Net-DT (분산 훈련 변형) (원문 6쪽 Section V-A).
- 반복·시드: 2D 연구에서 총 960회 시행 (조건당 240회 시행); 3D Gazebo에서 60회 시행 (조건당 3회 시행) (원문 5-7쪽).
- 통계 보고: 로봇 공학 논문 중 가장 엄밀한 통계 검정 수행. Friedman 검정(p < 0.0001) 및 Bonferroni 보정 적용 Wilcoxon 부호순위 검정(alpha_revised = 0.001, p < 0.001)으로 모든 메트릭에서 baseline과의 유의차 검증 보고 (원문 6쪽).
- 보류 또는 일반화 평가: 명확한 Holdout 평가 수행. 훈련되지 않은 10개의 2D 미관측 복잡 맵 및 4개의 미관측 3D Gazebo 맵에서 일반화 평가 수행. 4가지 통신 단절률(0%, 50%, 80%, 100%) 및 팀 규모(2~6대) 적응성 검증.
- 실제 장비·실측: 실제 로봇 없음(0대). 현실적 3D Gazebo 시뮬레이터에서 차동 구동 비홀로노믹 이동 로봇, RTAB-Map SLAM 및 TEB 로컬 플래너 연동. 통신 모델은 센서 거리 내 통신 두절을 7 스텝 단위의 이산 드롭아웃(0%, 50%, 80%, 100% CSP)으로 모의함; 패킷 헤더, 큐, 재전송 스택 부재 (원문 5쪽, 7쪽).
- 쪽수와 구성: 총 8쪽 (272-279쪽). Section I. Introduction, Section II. Related Work, Section III. Problem Formulation, Section IV. MADE-Net, Section V. Simulated Experiments (Comparison Study, Scalability Study), Section VI. Conclusion.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 고정된 크기의 격자 지도를 전제로 설계되어 임의 크기의 거대 환경으로의 확장에 한계가 있으며, 물리 로봇 하드웨어 팀과의 통합 및 실환경 테스트가 향후 과제로 남아 있다 (원문 7쪽 Section VI).
원문 검토 기반 한계: 2~6대의 소규모 로봇 팀 위주로 검증되었으며, 통신 단절 모델이 고정 지속시간(7스텝)을 갖는 단순 확률 드롭아웃 형태로 패킷 전송 큐잉 및 재전송 프로토콜의 동역학이 생략되어 있다.

## 본 연구와의 관련성 및 차별점
본 연구의 핵심 비교 대상이자 열린 질문 1번(의도 기반 조율) 및 2번(학습 정책과 프론티어 기준선 성능)의 직속 선행 연구다. 특히 매크로 행동(상위 목표 칸)을 선택하는 의사결정 방식과 통신 두절 하에서의 팀 조율을 다루며, 비모수 통계 검정(Friedman, Wilcoxon)을 적용한 평가 관행의 표준을 보여준다.
차별점: Tan et al.은 통신 두절을 단순 확률적 7스텝 차단으로 다루며 2~6대 규모에서 평가했다. 반면 본 연구는 패킷 분할, 큐 오버플로, 전송 지연, 재전송이 실제로 일어나는 전송 계층 네트워크 모델 위에서 16대 로봇의 목표 칸 선택과 조율 규칙 오버레이를 분석한다.