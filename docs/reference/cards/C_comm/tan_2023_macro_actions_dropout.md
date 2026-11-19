# Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions

## 서지
- 저자: Aaron Hao Tan, Federico Pizarro Bejarano, Yuhan Zhu, Richard Ren, Goldie Nejat
- 제목: Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions
- venue(학술지·학회 전체 이름): IEEE Robotics and Automation Letters
- 연도 / 권(호) / 쪽 / 월: 2023년 / 8권 1호 / 272--279쪽 / 1월
- DOI 또는 arXiv ID: DOI 10.1109/LRA.2022.3224667
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: 서지 독립 확인: https://api.crossref.org/works/10.1109/LRA.2022.3224667 (제목, 저자 5명, 8권 1호, 272-279쪽, 2023-01 일치). 로컬 원문: C:\AIMLAB\thesis\raw\Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.md (PDF: archive/papers/Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.pdf)
- 원문 형태: 게재본 (증거: 원문 첫 쪽 머리글 "IEEE ROBOTICS AND AUTOMATION LETTERS, VOL. 8, NO. 1, JANUARY 2023", 쪽 번호 272부터, "Manuscript received 8 September 2022; accepted 3 November 2022", "2377-3766 © 2022 IEEE" 저작권 문구)

## 문제 정의
미지의 비정형 환경에서 다중 로봇 탐색 중 통신 두절(communication dropout)이 발생하면 로봇이 국소 정보를 교환하지 못해 팀 조율이 깨진다고 논문은 서술한다(Abstract, 1쪽). 통신 두절 동안에도 동료의 의도를 고려해 분산 의사결정을 이어가는 DRL 탐색 계획기를 목표로 한다.

## 해결 방법과 핵심 아이디어
MADE-Net(macro action decentralized exploration network)은 매크로 행동 기반 DRL 플래너다(Conclusion, PDF 7쪽).
1. 매크로 행동과 MacDec-POMDP 모델링(III-B, PDF 2~3쪽).
2. 통신 두절 기법: 학습 중 통신 성공 확률(CSP)을 U(0, 1)에서 샘플링해 반경 d_s 안 로봇이 관측 벡터를 갱신할지 정한다(PDF 5쪽). 이로써 정책이 통신 불변 특징과 중앙 학습 경험(CEP)의 결합 매크로 행동을 통해 동료 의도를 암묵적으로 반영하도록 학습한다(PDF 5쪽, Conclusion).
3. 학습은 20x20 격자 세계에서 장애물 밀도 40~60%로 병렬 수행한다(IV장, PDF 5쪽).

## 성능 기여
- 비교 연구(V-A, PDF 5~6쪽): 20x20 격자 세계 환경 10개(혼잡도 증가), 로봇 3대, 관측 실패 10%, 이동 성공 90%. 통신 두절은 반경 d_s 안 로봇이 7 시간 단계 동안 정보를 교환하지 못하는 것으로 정의하며 CSP 0, 50, 80, 100%를 시험했다. 출발 위치 4곳, 한 CSP당 240 시행(총 960 시행), 최대 300 시간 단계다. 두절 중에도 팀원 위치는 관측할 수 있다. 비교 대상은 NF, UB, PB, DME-DRL, MADE-Net-DT이다(PDF 6쪽).
- 100% CSP(PDF 6쪽 Fig. 4 서술): MADE-Net의 평균 TNS 45, TTD 154 m, NOLI 7이 가장 낮고 OFV 82가 가장 높다. PB와 UB는 TNS 65, 72, TTD 271 m, 293 m이다. 통계 검정은 Bonferroni 보정 Wilcoxon 부호 순위 검정(PDF 6쪽).
- 0% CSP(PDF 7쪽): MADE-Net의 이동 거리 저하가 모든 비교 방법 중 가장 작다고 서술한다. 원문에 이동 거리 증가 수치는 이 줄에 없다.
- 계산 시간(PDF 6쪽): 40 시행에 MADE-Net 44 s, DME-DRL 73 s, NF 67 s, UB 116 s, PB 2,040 s.
- 확장성 연구(V-B, PDF 7쪽): Gazebo 3D 환경 20x20, 30x30, 40x40, 60x60 m², 2~6대 로봇.

## 한계 및 후속 연구 과제
저자가 밝힌 향후 과제(VI, PDF 7쪽): MFE를 지도 픽셀 값을 쓰도록 확장해 임의 크기의 환경에 대응하는 것, 실제 로봇 팀과 통합해 현실 환경에서 시험하는 것.
원문 검토 기반 한계: 통신 두절은 7 시간 단계 동안 교환 실패로 모형화하며 CSP로 확률을 조절한다. 패킷 단편화, 큐, ACK, 재전송을 다루는 줄은 찾지 못했다.

## 본 연구와의 관련성 및 차별점
질문 2와 3에 관련되는 것으로 보인다(추정).
(a) 통신 모형: 반경 안 정보 교환의 성공 확률 CSP와 7 단계 두절.
(b) 강건성 획득 계층: 학습 계층(CSP 무작위화 학습과 통신 불변 특징).
(c) 단계적 열화 평가: CSP 0, 50, 80, 100% 4단계.
차이(추정): 본 연구는 패킷 수준 통신과 마스크 IPPO 목표 선택이다. 학습 중 통신 성공률을 무작위화하는 기법은 도메인 무작위화 아이디어(질문 3)의 선행 사례로 보인다(추정).

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지 전 필드 | RA-L 8(1) 272-279, 2023-01, DOI | 확인됨 | Crossref 열람(위 URL) |
| 원문 형태 | 게재본 | 확인됨 | 원문 머리글, 수락일, 저작권 문구 |
| 평가 환경 | "Gazebo 3D, 20~60 m, 2~6대에서 NF, UB, PB, DME-DRL 비교" | 수정 | 비교 연구는 20x20 격자 세계, 로봇 3대. Gazebo 2~6대는 확장성 연구 |
| CSP 100, 80, 50, 0% | Fig. 4 | 확인됨 | PDF 5쪽 |
| 100% CSP: TNS 45, TTD 154, PB 65/271, UB 72/293 | 확인됨 | 확인됨 | PDF 6쪽 |
| "현저히 우수" | 평가어 | 삭제 | 수치만 유지 |
| "CSP 0%에서 성능 저하 없음", "이동 거리 증가 극히 미미" | 서술 | 수정 | 원문은 모든 비교 방법 중 가장 작은 저하(minimal degradation)이며 저하가 없다는 서술이 아님 |
| 계산 시간 PB 2,040 s, MADE-Net 44 s | 확인됨 | 확인됨(조건 수정) | 40 시행 합계(PDF 6쪽). 실시간성 확보 문장은 근거 없어 삭제 |
| 저자가 밝힌 한계 | 팀 규모 수렴, LiDAR 노이즈와 주행 슬립 | 삭제 | 원문 향후 과제는 MFE 확장과 실제 로봇 시험 |
| "통신 두절을 단순 베르누이 성공 확률로 모델링" | 서술 | 수정 | 원문은 7 시간 단계 두절과 CSP. 베르누이 명시는 확인하지 못함 |
| 비교 대상 | NF, UB, PB(Dec-MDP), DME-DRL | 수정 | PB는 "planning-based"이며 Dec-MDP 명시는 확인하지 못함. MADE-Net-DT 추가 |
