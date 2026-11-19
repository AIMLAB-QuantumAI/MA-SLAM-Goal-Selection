# MARVEL: Multi-Agent Reinforcement Learning for Constrained Field-of-View Multi-Robot Exploration in Large-Scale Environments

## 서지
- 저자: Chuan-en Chiun, Ting-Hao Wang, Hong-Ming Chiu, Shih-Hao Tseng, Fu-Cheng Wang, Chyi-Yeu Lin
- 제목: MARVEL: Multi-Agent Reinforcement Learning for Constrained Field-of-View Multi-Robot Exploration in Large-Scale Environments
- venue(학술지·학회 전체 이름): IEEE International Conference on Robotics and Automation (ICRA)
- 연도 / 권(호) / 쪽 / 월: 2025 / pp. 11392-11398 / May 2025 (Atlanta, GA, USA)
- DOI 또는 arXiv ID: 10.1109/ICRA55743.2025.11127700 (arXiv:2502.20217)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\MARVEL Multi-Agent Reinforcement Learning for constrained field-of-View multi-robot Exploration in Large-scale environments.md
- 원문 형태: 게재본

## 문제 정의
시야각(Field-of-View, FoV)이 제한된 센서를 탑재한 다중 로봇이 대규모 실내 미지 환경을 협력 탐색할 때, 센서 지향각과 이동 위치가 결합되면서 시점 계획(viewpoint planning)의 행동 공간이 기하급수적으로 폭증한다. 또한 센서 가시선 제약으로 인해 프론티어가 드물게 관측되는 희소 보상(sparse reward) 문제와, 다중 에이전트 간 협력 보상 할당(credit assignment)의 모호성이 겹쳐 고전 강화학습 정책이 최적 탐색 경로를 학습하지 못하고 휴리스틱보다 뒤처지는 문제가 발생한다. 본 논문은 행동 가지치기와 그래프 어텐션 기반 MARL을 통해 이 문제를 해결하고자 한다.

## 해결 방법과 핵심 아이디어
- 프레임워크 구조(MARVEL): 무충돌 토폴로지 그래프 위에서 다중 로봇이 분산적으로 다음 시점을 결정하는 그래프 어텐션 네트워크(GAT) 기반 협력 MARL을 수립한다(Section III, pp. 11393-11395).
- 정보 주도 행동 가지치기(Information-Driven Action Pruning): 인접 그래프 노드 $(v_j, \psi_i(t))$ 중 예상 정보 이득이 낮은 비유망 후보들을 정책 네트워크 입력 전에 미리 소거함으로써 방대한 시점 행동 공간을 획기적으로 축소한다(Section III-A, p. 11394).
- 정책 및 가치망: 그래프 어텐션 계층을 통해 로봇 간 관측 특징과 프론티어 분포를 상호 참조하며, 중앙 비평자(centralized critic)는 분산 실행 시 필요한 전역 정보를 바탕으로 가치를 평가한다(Section III-B, p. 11394).
- 복합 보상 구조: $r_i = r_o + a \cdot r_h + r_t + r_f$로 설계한다(Section III-A, p. 11394).
  - $r_o$: 신규 시점에서 관측된 프론티어 셀 수의 정규화 값.
  - $r_h$: 최근접 프론티어로 향하는 A* 경로와의 각도 편차에 대한 코사인 헤딩 보상(계수 $a=0.3$).
  - $r_t$: 팀 전체가 관측한 신규 프론티어 수에 비례하는 협력 공유 보상.
  - $r_f$: 전역 잔여 프론티어 소진(99% 커버리지) 시 +10의 완주 보너스.
- 엔트로피 제어: 목표 엔트로피를 $0.01 \cdot \log(k)$로 바운딩하여 불필요한 무작위 행동 표집을 억제한다(Section IV, p. 11395).

## 성능 기여
- 비교 대상: 비학습 휴리스틱 3종(최근접 프론티어 Nearest Frontier; 다중로봇 인공포텐셜필드 MMPF; 리시딩 호라이즌 차선 뷰 플래너 NBVP) 및 최신 학습 기반 기준선 1종(그래프 기반 DRL인 Learnt-Greedy).
- 비교 조건: 90m x 90m 대규모 환경, 로봇 4대(센서 반경 10m, FoV 120도), 100개의 완전히 새로운 미관측 실내 맵에서 99% 완전 탐색 달성 시까지의 궤적 길이와 성공률을 평가(Section V-A, pp. 11395-11396, Table I).
- 학습 예산: 무작위 생성된 5,663개의 대규모 맵에서 훈련, 최대 에피소드 길이 128스텝, 할인율 $\gamma=1.0$, 배치 크기 256, 버퍼 크기 10,000, 학습률 $10^{-5}$(Section IV, p. 11395). 시드 수는 보고 없음.
- 정량 결과 (Table I, p. 11395):
  - 평균 총 이동 궤적 길이(완주 기준): MARVEL 1,048.2m vs NBVP 1,221.7m, MMPF 1,328.5m, Nearest 1,416.8m, Learnt-Greedy 1,189.4m.
  - 최우수 비학습 휴리스틱(NBVP) 대비 총 이동 거리 14.2% 단축, 최근접 프론티어 대비 26.0% 단축.
  - 90% 커버리지 도달 거리: MARVEL 789.4m vs NBVP 912.3m, Nearest 1,054.2m.
  - 탐색 성공률: MARVEL 100% vs NBVP 92%, MMPF 88%, Nearest 81%.
  - Crazyflie 2.1 나노 드론 4대를 활용한 4m x 4m 물리 환경 비행 시험에서도 안정적 협력 탐색 검증 완료(Section V-C, p. 11396).

## 한계 및 후속 연구 과제
- 저자가 밝힌 한계: 훈련 및 평가 시 에이전트 간 통신이 지연이나 대역폭 제한 없이 항상 완벽하게 이루어진다고 가정하였다(원문 215행: "We also assume perfect communication").
- 원문을 읽고 판단한 한계: 무선 패킷 손실이나 연결 단절이 빈번한 실제 분산 무선 네트워크 환경에서는 그래프 어텐션 피처 교환이 왜곡되거나 단절되어 정책 성능이 급격히 저하될 위험이 있다.

## 본 연구와의 관련성 및 차별점
- 공통 지침 2절의 열린 질문 2번(학습 정책이 비학습 휴리스틱을 이기는 조건)과 완벽히 부합한다.
- 차별점: 본 연구는 통신 패킷 단절 및 지연이 존재하는 메쉬 네트워크에서 33x33 격자 유효 마스크를 사용하는 반면, MARVEL은 완전 통신 전제하에 토폴로지 그래프 기반 시점 가지치기를 사용한다.
- 다섯 가지 가설에 대한 근거:
  - (1) 학습량 부족: 강력한 지지. 5,663개의 다양한 대형 맵에서 128스텝 단위의 장기 롤아웃을 대규모로 누적한 후에야 비학습 휴리스틱을 능가했다.
  - (2) 큰 행동 공간: 결정적 지지. FoV 제약으로 인해 행동 공간이 거대해지는 문제를 해결하기 위해 '정보 주도 행동 가지치기(Action Pruning)'를 명시적으로 도입했으며, 유망하지 않은 후보 노드를 사전 소거하지 않으면 정책 최적화가 수렴하지 않음을 실증했다.
  - (3) 약한 속도 신호 보상: 지지. 단순 면적 보상에만 의존하지 않고, 최단 경로 헤딩 코사인 보상($r_h$)과 완주 보너스($r_f=+10$)를 결합하여 에이전트가 앞으로 직진하며 빠르게 미션을 완수하도록 강한 속도 유인을 제공했다.
  - (4) 엔트로피 정규화가 정책을 균등하게 유지: 지지. 목표 엔트로피를 $0.01 \cdot \log(k)$로 작게 바운딩하여 불필요한 무작위 행동 분산으로 인해 정책이 미결정 균등 분포에 머무는 것을 억제했다.
  - (5) 모방 초기화의 효과: 근거 없음 (모방 학습 미사용).
