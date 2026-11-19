# MARVEL: Multi-Agent Reinforcement Learning for Constrained Field-of-View Multi-Robot Exploration in Large-Scale Environments

## 서지
- 저자: Jimmy Chiun, Shizhe Zhang, Yizhuo Wang, Yuhong Cao, Guillaume Sartoretti
- 제목: MARVEL: Multi-Agent Reinforcement Learning for Constrained Field-of-View Multi-Robot Exploration in Large-Scale Environments
- venue(학술지·학회 전체 이름): Proc. IEEE International Conference on Robotics and Automation (ICRA)
- 연도 / 권(호) / 쪽 / 월: 2025년 / pp. 11392-11398 / 2025년 5월
- DOI 또는 arXiv ID: 10.1109/ICRA55743.2025.11127700 (arXiv:2502.20217)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\MARVEL Multi-Agent Reinforcement Learning for constrained field-of-View multi-robot Exploration in Large-scale environments.md (원문 PDF: C:\AIMLAB\archive\papers\MARVEL Multi-Agent Reinforcement Learning for constrained field-of-View multi-robot Exploration in Large-scale environments.pdf)
- 원문 형태: arXiv 선공개본 (게재 서지는 IEEE ICRA 2025, pp. 11392-11398, Atlanta, GA, USA 확인)

## 문제 정의
기존 다중 로봇 탐색 연구는 센서가 전방향 360도를 즉시 관측한다고 가정하는 경우가 많다. 그러나 실제 로봇 센서(카메라, 지향성 LiDAR)는 제한된 시야각(Field-of-View, FoV)을 가지므로 로봇은 어디로 이동할지(위치)뿐 아니라 어느 방향을 바라볼지(센서 각도)를 함께 결정해야 한다. 대규모 환경에서 위치 후보와 각도 후보의 조합으로 인해 행동 공간이 기하급수적으로 폭증하여 효율적인 조율 학습이 극히 어려워진다.

## 해결 방법과 핵심 아이디어
그래프 어텐션 네트워크(GAT)와 정보 주도 행동 가지치기를 결합한 MARVEL 프레임워크를 제안한다 (원문 3-5쪽, Section III, IV).
1. 2단계 정보 주도 행동 프루닝: 관측 가능한 프론티어 근처의 위치 후보만 선별하고, 각 위치에서 미탐색 영역을 가장 많이 볼 수 있는 상위 k개 방향만 유지하여 방대한 행동 공간을 압축한다.
2. 프론티어-방향 특징 융합 GAT: 프론티어 위치 특징과 관측 방향 특징을 그래프 어텐션으로 결합하여 에이전트가 근시안적 결정을 피하고 장기적 관점의 비근시안적(non-myopic) 시점(viewpoint)을 선택하도록 유도한다.
3. 특권 비평자(Privileged Critic) 기반 SAC: 중앙 집중식 훈련 분산 실행(CTDE) 구조에서, 크리틱 네트워크는 학습 시점에만 전역 지도를 직접 참조하여 신용 할당(credit assignment)과 학습 안정성을 높인다.
4. 통신 가정: 로봇 간 통신은 완전 무결하며 전역 지도가 상시 공유된다고 명시적으로 가정한다 (원문 3쪽 215행 "We also assume perfect communication").

## 성능 기여
100개의 미관측 대규모 90 m × 90 m 테스트 환경 평가에서, 4대 에이전트 기준 가장 우수한 baseline인 NBVP 대비 평균 궤적 길이를 14.2% 단축시켰고 100%의 탐색 성공률(99% 면적 완수)을 달성했다 (원문 5-6쪽, Section V-A, Table I).
90% 커버리지 도달 거리에서도 4대 기준 294.21 m로 baseline들(Nearest: 346.50 m, MMPF: 358.56 m, NBVP: 329.75 m)을 능가했다 (원문 5쪽, Table I). 의사결정 계산 시간은 모든 시나리오에서 0.2초 미만을 기록했다 (원문 6쪽).

## 평가 규모와 관행
- 환경·데이터: 무작위 합성 대규모 실내 맵 (90 m × 90 m 크기, 최대 에피소드 길이 128 스텝, 센서 거리 10 m, FoV 120도). 훈련 세트 5,663개 맵, 테스트 세트 100개 미관측(unseen) 맵 (원문 5쪽 Training details, Section V-A). 실기 검증으로 4 m × 4 m 비행장 (원문 6쪽).
- 에이전트 수: 2대, 4대, 8대 평가 (Table I); 실기 비행 4대 (Crazyflie 2.1 드론) (원문 5-6쪽).
- 비교 기준선: 4개 (고전 휴리스틱 3개 + 학습 기반 1개). 1) Nearest (최근접 프론티어), 2) MMPF (잠재 필드 기반 분산 유도), 3) NBVP (샘플링 기반 정보 이득 계획), 4) Learnt-Greedy (그래프 어텐션 기반 DRL 플래너) (원문 5쪽 Section V-A).
- 반복·시드: 100개 미관측 테스트 환경에서 단일 평가. 모델 학습 시의 다중 무작위 시드 수는 명시되지 않음.
- 통계 보고: 100개 미관측 맵에 대한 궤적 길이, 90% 커버리지 거리, 중복 탐색 비율(Overlap Ratio)의 평균과 표준편차(average +- std), 그리고 성공률(%)을 정밀 보고함 (Table I, II, III). 별도 유의성 검정(p-value)은 없음.
- 보류 또는 일반화 평가: 명확한 Holdout 평가 수행. 5,663개 훈련 맵과 완전히 분리된 100개의 미관측 대규모 맵에서 평가. 재학습 없는 센서 FoV 적응(90도, 120도, 180도) 및 센서 거리 적응(10 m, 12 m, 15 m) 평가 수행 (원문 5-6쪽, Table II, III).
- 실제 장비·실측: 실제 초소형 드론 4대(Crazyflie 2.1) 투입. 4 m × 4 m 비행장에서 실시간 위치 기반 가상 센서 매핑을 연동한 Hardware-in-the-loop 검증 수행 (원문 6쪽 Section V-C). 통신 채널은 완전 통신을 가정하여 무선 지연/손실 모델은 없음.
- 쪽수와 구성: 총 7쪽 (arXiv 선공개본 및 ICRA 게재본 분량). Section I. Introduction, Section II. Related Work, Section III. Problem Formulation, Section IV. MARVEL Framework, Section V. Experiments, Section VI. Conclusion.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 로봇 간 통신이 지연이나 대역폭 제약 없이 완벽하게 동작하며 모든 맵이 즉시 공유된다고 가정하였으며, 통신이 제한되거나 단절되는 환경에 대한 처리는 다루지 않았다.
원문 검토 기반 한계: 패킷 손실, 큐잉, 링크 대역폭 저하가 발생하는 실제 모바일 컴퓨팅 환경에서는 완전 공유 맵 가정이 깨지므로 성능 저하가 불가피하다.

## 본 연구와의 관련성 및 차별점
본 연구의 비교 대상이자 열린 질문 2번(학습 정책과 비학습 프론티어 기준선 간 성능 비교)의 핵심 레퍼런스다. MARVEL은 학습 기반 정책이 최근접 프론티어 대비 경로 길이를 크게 단축시킬 수 있음을 100개 미관측 맵에서 엄밀한 표준편차 보고로 입증했다.
차별점: MARVEL은 완전 통신(perfect communication)과 상시 공유 지도를 가정한다. 반면 본 연구는 무선 연결 성분 내에서만 지도를 주고받으며 패킷 분할, 큐, 재전송이 동작하는 실제 전송 계층 환경에서 학습 정책과 조율 규칙을 평가한다.