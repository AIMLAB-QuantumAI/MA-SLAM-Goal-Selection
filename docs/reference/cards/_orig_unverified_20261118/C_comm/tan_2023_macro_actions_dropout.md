# Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions

## 서지
- 저자: Aaron Hao Tan, Federico Pizarro Bejarano, Yuhan Zhu, Richard Ren, Goldie Nejat
- 제목: Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions
- venue(학술지·학회 전체 이름): IEEE Robotics and Automation Letters
- 연도 / 권(호) / 쪽 / 월: 2023년 / 8권 1호 / 272--279쪽 / 1월
- DOI 또는 arXiv ID: DOI 10.1109/LRA.2022.3224667
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.md (PDF: archive/papers/Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.pdf)
- 원문 형태: 게재본

## 문제 정의
미지의 비구조적·복잡 장애물 환경(재난 구조, 수색 환경 등)에서 다중 로봇이 협력 탐색을 수행할 때, 무선 통신 두절(communication dropout)로 인해 로봇 간 국소 지도 및 상태 정보 교환이 차단되는 문제를 다룬다. 통신이 두절되면 팀 조율이 와해되어 로봇들이 동일 영역을 중복 탐색하거나 충돌 위험에 노출되므로, 통신 두절 중에도 동료 로봇의 고수준 의도(high-level intentions)를 고려하여 분산 의사결정을 지속할 수 있는 탐색 프레임워크가 필요하다.

## 해결 방법과 핵심 아이디어
매크로 행동 기반 분산 탐색 네트워크(MADE-Net)를 제안한다 (원문 272~276쪽 Section III 및 IV).
1. 매크로 행동(Macro Action) 추상화: 원시 이동 명령(상하좌우) 대신 장기적인 공간 이동 목표(waypoint/frontier)를 매크로 행동으로 정의하여 의사결정 시계열을 압축하고 통신 요구 빈도를 낮춘다 (Section III-A).
2. 통신 불변 특징(Communication Invariant Features, CIF): 통신이 단절되더라도 로봇이 국소 지각 정보와 과거 관측으로부터 동료의 행동 의도를 추정할 수 있도록 통신 불변 특징을 신경망 입력으로 구성한다 (Section IV-B).
3. 통신 성공 확률(CSP) 기반 무작위화 훈련: 훈련 단계에서 로봇 간 통신 성공 확률(Communication Success Probability, CSP)을 무작위로 열화시키며 중앙집중식 훈련-분산 실행(CTDE)을 수행하여 통신 두절에 대한 강건성을 학습한다 (Section IV-C).

## 성능 기여
Gazebo 3D 시뮬레이션 환경($20\text{m} \times 20\text{m}$부터 $60\text{m} \times 60\text{m}$ 크기, 2~6대 차동 구동 로봇)에서 최근접 프론티어(NF), 효용 기반(UB), Dec-MDP 계획 기반(PB), 원시 행동 DRL(DME-DRL)과 비교 평가했다 (원문 276~278쪽 Section V).
1. 통신 성공률(CSP) 단계별 열화 평가(원문 277쪽 Fig. 4): 통신 성공 확률을 100%, 80%, 50%, 0%로 단계적으로 강하시키며 총 스텝 수(TNS), 총 이동 거리(TTD), 국소 상호작용 횟수(NOLI)를 측정했다.
   - 100% CSP 조건: MADE-Net은 평균 TNS 45, TTD 154 m를 기록하여 PB(TNS 65, TTD 271 m) 및 UB(TNS 72, TTD 293 m) 대비 현저히 우수한 탐색 속도와 최단 거리를 보였다.
   - 0% CSP 극한 단절 조건: 완전 통신 두절(CSP 0%) 상황에서도 MADE-Net은 이동 거리 증가가 극히 미미한 수준에 그치며 전 기준선 중 가장 완만한 성능 저하율을 기록해 통신 두절에 대한 탁월한 강건성을 입증했다 (원문 278쪽).
2. 연산 시간(원문 277쪽): 온라인 가치 반복을 수행하는 PB 방식이 40회 시행에 2,040초가 걸린 반면, MADE-Net은 신경망 순방향 추론만으로 44초 만에 의사결정을 완료하여 실시간성을 확보했다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 로봇 팀 규모가 커질수록 관측 및 행동 공간이 확장되어 분산 훈련 수렴에 더 많은 에피소드가 필요하며, 실제 하드웨어 배치 시 LiDAR 센서 노이즈 및 주행 슬립에 대한 추가 보정이 요구된다.
원문 검토 기반 한계: 통신 두절을 단순 베르누이 성공 확률(CSP 0~100%)로 모델링하여, 패킷 단편화 전송 큐 적체, ACK 지연, 유한 대역폭 하에서의 바이트 전송 속도 등 패킷 전송 계층의 상세한 동역학은 반영되지 않았다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절의 열린 질문 3번(링크 속도 저하 및 패킷 손실에 강건한 다중 로봇 탐색 정책)과 가장 직접적으로 연결되는 핵심 연구다.
(a) 통신 모형 수준: 센싱/통신 반경 $d_s$ 및 확률적 통신 성공률(CSP: 0%, 50%, 80%, 100%)을 가진 통신 두절(dropout) 모형이다. 패킷 큐잉, ACK, 재전송 스택은 없다.
(b) 강건성 획득 계층: 정책 및 행동 추상화 계층이다. 장기 목표를 포괄하는 매크로 행동과 통신 불변 특징, 동료 의도 추정 신경망을 통해 통신 두절 시에도 자율 탐색을 유지한다.
(c) 링크 속도·손실의 단계적 열화 평가 여부: 명시적으로 수행했다. 통신 성공 확률을 100%, 80%, 50%, 0%의 4단계로 점진 열화시키며 성능 붕괴 여부를 정량 평가했다 (Fig. 4).
본 연구와의 차별점: Tan et al.은 통신 성공률 100% 및 0% 조건에서 학습 정책이 고전 휴리스틱(PB, UB, NF) 대비 우월함을 증명한 반면, 본 연구에서는 명목 링크에서 학습된 정책이 패킷 손실 시 오히려 휴리스틱보다 취약해지는 현상을 해결하고자 한다. Tan et al.의 CSP 단계별 열화 평가 방식과 매크로 행동 의도 반영 구조는 본 연구의 학습 정책 강건화에 직접적인 해법 모델이 된다.