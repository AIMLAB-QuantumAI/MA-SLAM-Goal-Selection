# Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions

## 서지
- 저자: Aaron Hao Tan, Federico Pizarro Bejarano, Yuhan Zhu, Richard Ren, Goldie Nejat
- 제목: Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions
- venue(학술지·학회 전체 이름): IEEE Robotics and Automation Letters
- 연도 / 권(호) / 쪽 / 월: 2023 / vol. 8, no. 1 / pp. 272-279 / January
- DOI 또는 arXiv ID: 10.1109/LRA.2022.3224667 (Crossref에서 제목과 일치 확인)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.md (원문 1쪽 = 게재본 쪽 272). 서지 대조: https://api.crossref.org/works/10.1109/LRA.2022.3224667 (저자 5명, vol 8, issue 1, pages 272-279, 2023-01 일치)
- 원문 형태: 게재본 (증거: 쪽 머리글 "IEEE ROBOTICS AND AUTOMATION LETTERS, VOL. 8, NO. 1, JANUARY 2023", 쪽 번호 272~279, "(c) 2022 IEEE" 저작권 문구, 각 쪽 하단 "Downloaded from IEEE Xplore")

## 문제 정의
다중 로봇이 장애물이 많은 미지의 비구조화 환경을 탐색할 때, 로봇 간 정보 교환이 끊기는 통신 두절(communication dropout)이 생기면 팀 조율이 어려워진다. 저자들은 이 상황에서 로봇이 동료의 상위 수준 의도(high-level teammate intentions)를 고려해야 한다고 보고, 매크로 행동 기반 분산 탐색 네트워크(MADE-Net)를 제안한다(초록, 1쪽).

## 해결 방법과 핵심 아이디어
- 매크로 행동(macro action)은 목표 후보 지점까지 이동하는 시간 확장 행동이다. 각 로봇 i의 매크로 행동 집합은 M_i = [m1, m2, m3, m4]이고, 하나의 매크로 행동은 하나의 탐색 목표 후보로 이동한다(Section III, p. 275).
- 목표 후보 수는 고정값이 아니다. 식 (3)에서 |G_i| = 4 log(|X|/(2 d_s + 1)) + |I|로 환경 크기, 팀 크기, 센서 범위에 따라 정해진다(p. 274). 비교 실험(20 x 20 m, 로봇 3대)의 신경망 출력 노드가 4개(F6 층)라고 Section IV에 적혀 있다(p. 276). 환경·팀 크기 확장 실험에서는 조합마다 모델을 따로 학습해 관측·행동 공간 차이를 반영했다(Section V-B, p. 278).
- 신경망: 중앙 집중 탐색 정책(CEP)과 분산 탐색 정책(DEP) 모두 Deep Double Recurrent Q-Network(DDRQN)이다. 합성곱 지도 특징 추출기(MFE)와 LSTM을 쓴다(Section III-B, p. 275).
- 통신 두절 학습: 통신 성공 확률(CSP)을 U(0, 1)에서 표집해 학습한다(Section III, p. 276). 평가에서는 두절이 7타임스텝 지속된다고 적혀 있고, 두절 중에도 동료 위치는 관측된다(Section V-A, p. 276).
- 보상(식 8, p. 276): 팀이 새로 관측한 셀에 양의 보상, 이미 관측한 셀에 음의 보상, 매 스텝 -1, 근접 상호작용이 연속 2~7회일 때 지수적으로 커지는 음의 보상(최대 -15), 탐색 완료 시 +100.
- 충돌 회피는 시공간 A*(우선순위 계획)로 처리한다(p. 276).

## 성능 기여
- 비교 조건(Section V-A, pp. 276-277): 20 x 20 m 2D 격자 10개 환경(점점 혼잡해지게 생성, 밀도 수치는 평가 절에 없음), 로봇 3대, 시작 위치 4곳, 환경당 4회, 한 CSP당 240회, CSP 4종(0, 50, 80, 100%)으로 총 960회. 최대 300 스텝. 시드 수 보고 없음.
- 비교 대상: 고전 3종(Nearest Frontier NF, Utility-Based UB, Planning-Based PB(Dec-MDP)), DRL 2종(DME-DRL: MADDPG 기반 원시 행동, MADE-Net-DT: 분산 학습만 한 변형).
- CSP 100% 결과(본문 p. 277): MADE-Net 평균 총 스텝(TNS) 45, 총 이동 거리(TTD) 154 m, 국소 상호작용 횟수(NOLI) 7, 목적함수값(OFV) 82. PB와 UB는 TNS 65, 72, TTD 271 m, 293 m. NF의 NOLI는 48. DME-DRL은 TNS 68, TTD 268 m, NOLI 35, OFV 62. MADE-Net-DT는 TNS 53, TTD 183 m, NOLI 13, OFV 73. 본문 숫자에서 계산하면 MADE-Net의 TNS는 PB 대비 약 30.8%, UB 대비 약 37.5% 적다(카드 작성 시 계산). NF의 TNS와 TTD는 본문에 없고 Fig. 4에만 있어 이 카드는 값을 적지 않는다.
- 계산 시간(40회 시행, p. 277): MADE-Net 44 s, DME-DRL 73 s, NF 67 s, UB 116 s, PB 2,040 s.
- 통계: Friedman 검정(p < 0.0001) 뒤 Wilcoxon 부호순위 검정, Bonferroni 보정 alpha = 0.001에서 MADE-Net과 고전 방법, 그리고 DME-DRL, MADE-Net-DT 사이에 p < 0.001 차이가 있다고 보고한다(p. 277).
- CSP 0%에서 MADE-Net은 이동 거리가 다른 방법보다 덜 나빠졌다고 서술한다(p. 278). 구체 수치는 Fig. 4, Fig. 5에만 있어 적지 않는다.
- 학습 예산(Section IV, p. 276): AMD Ryzen Threadripper 3960X, 128 GB에서 350시간 이상 학습, 250,000 에피소드 안에 수렴. 학습 환경은 20 x 20 m, 장애물 밀도 40~60%, 로봇 3대.
- 3D 확장성 실험(Section V-B, p. 278): Gazebo, 환경 4종(20, 30, 40, 60 m 변), 로봇 2~6대, 60회. 팀 크기가 늘면 탐색 시간이 줄지만 4~6대 구간 일부에서는 통계적 차이가 없다.

## 한계 및 후속 연구 과제
- 저자가 밝힌 향후 과제(Section VI, p. 279): 임의 환경 크기를 다루도록 MFE가 지도 픽셀 값을 쓰게 확장하는 것, 실제 로봇 팀과 통합해 현실 환경에서 시험하는 것.
- 원문을 읽고 본 점(카드 작성자 판단): 통신 두절은 CSP와 7스텝 지속으로 모형화되어 있다. 원문에서 패킷 단위 모형(대기열, 대역폭, 재전송)은 찾지 못했다. 환경 크기·팀 크기 조합마다 모델을 따로 학습했다.

## 본 연구와의 관련성 및 차별점
- 열린 질문 2(학습 정책과 휴리스틱)와 3(통신 열화)에 관련되는 것으로 보임(추정).
- 같은 점과 다른 점: 본 연구는 33x33 창 안의 칸을 직접 고르는 마스크 PPO이고, 이 논문은 목표 후보를 클러스터링해 로봇당 소수의 매크로 행동 중 하나를 고르는 DDRQN이다. 이 논문의 비교에서 DME-DRL(원시 행동)이 UB(TNS 72)보다는 낫고 PB(65)보다는 못한 결과이며, 저자는 그 원인을 동료 의도 미고려와 근접 상호작용 벌점 부재로 설명한다(p. 277). 행동 공간 크기만을 분리한 실험은 이 논문에 없다.
- 이 논문은 엔트로피 정규화, 모방 학습 초기화를 쓰지 않는다(엡실론 탐욕, DDRQN). 해당 가설에 대해 말해 주는 내용이 없다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지(저자 5명, vol 8, no 1, pp 272-279, 2023-01, DOI) | 위와 같음 | 확인됨 | Crossref API(위 URL), 원문 1쪽 헤더와 DOI 줄 |
| 원문 형태 | 게재본 | 확인됨 | 쪽 머리글, (c) 2022 IEEE, "Downloaded from IEEE Xplore" 문구 |
| 4개 매크로 행동 고정 | 후보를 4개로 고정하는 클러스터링에 의존 | 수정 | 식 (3)은 후보 수가 환경·팀 크기에 따라 달라짐(p. 274). 4개는 비교 실험 설정의 출력 노드 수(p. 276) |
| 30% 이상 단축 | 비학습 휴리스틱 대비 30.7%~37.5% | 수정 | 본문에는 퍼센트가 없고 TNS 45/65/72만 있음. PB 대비 30.8%, UB 대비 37.5%로 계산. NF의 TNS는 본문에 없어 삭제 |
| NF TNS 65, TTD 271 | NF 65스텝, 271 m | 삭제 | 본문은 PB와 UB가 65, 72, 271 m, 293 m라고만 쓰고 NF 값은 Fig. 4 이미지에만 있음 |
| 0% CSP에서 비학습 90스텝 이상, MADE-Net 55스텝 | 위와 같음 | 삭제 | 해당 수치가 본문에 없음. p. 278은 이동 거리 저하가 작다고만 서술 |
| 25만 에피소드, 350시간 | 위와 같음 | 확인됨 | Section IV, p. 276 |
| DME-DRL 68이 비학습 휴리스틱(65)보다 느림 | 원시 행동 DRL이 휴리스틱에 졌다 | 수정 | 68은 UB(72)보다 낮고 PB(65)보다 높음. NF는 값 없음 |
| 장애물 밀도 40~60% | 평가 조건으로 기재 | 수정 | 40~60%는 학습 환경(p. 276). 평가 환경은 혼잡도 증가만 서술 |
| 960회, CSP 4종, 로봇 3대, 20x20 | 위와 같음 | 확인됨 | Section V-A, p. 276 |
| 계산 시간 44/67/116/2,040 s | 위와 같음 | 확인됨 | p. 277. DME-DRL 73 s는 카드에 없어 추가 |
| Wilcoxon, Bonferroni 0.001, p<0.001 | 위와 같음 | 확인됨 | p. 277 |
| 저자 한계: 2D 격자만 검증 | 위와 같음 | 수정 | 3D Gazebo 확장성 실험이 있음(Section V-B). 저자 향후 과제는 픽셀 지도 확장과 실제 로봇 통합(p. 279) |
| 보상(-15, +100, -1) | 위와 같음 | 확인됨 | 식 (8) 아래 설명, p. 276 |
| 행동 공간이 승패를 가르는 핵심 요인, 결정적 지지 | 가설 2 근거 | 삭제 | 저자는 의도 미고려와 벌점 부재를 원인으로 설명. 행동 공간 크기만 분리한 실험 없음 |
| 엔트로피, 모방 학습 근거 없음 | 위와 같음 | 확인됨 | 해당 논의가 원문에 없음 |
| Section 쪽 번호 | pp. 274-276 | 확인됨 | 원문 쪽 구분자와 헤더 쪽 번호로 대응 |
