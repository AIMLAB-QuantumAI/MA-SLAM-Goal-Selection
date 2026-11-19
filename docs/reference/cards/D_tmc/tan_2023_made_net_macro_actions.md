# Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions

정본 관계: 같은 논문의 검증된 카드가 `../C_comm/tan_2023_macro_actions_dropout.md`에 있다. 서지와 방법 서술은 그 카드를 정본으로 한다. 이 D 카드의 저자 명단은 틀렸고(Derek Ming Siang Tan, Jimmy Chiun, Yuhong Cao, Guillaume Sartoretti는 다른 논문들의 저자) 아래와 같이 고쳤다.

## 서지
- 저자: Aaron Hao Tan, Federico Pizarro Bejarano, Yuhan Zhu, Richard Ren, Goldie Nejat
- 제목: Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions
- venue(학술지·학회 전체 이름): IEEE Robotics and Automation Letters
- 연도 / 권(호) / 쪽 / 월: 2023년 / 8권 1호 / 272-279쪽 / 2023년 1월
- DOI 또는 arXiv ID: 10.1109/LRA.2022.3224667
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.md (PDF: archive/papers/ 같은 이름, 8쪽). 서지 독립 확인: https://api.crossref.org/works/10.1109/LRA.2022.3224667 (제목, 저자 5명, 8권 1호, 272-279쪽, 2023-01 일치)
- 원문 형태: 게재본 (증거: 원문 1쪽 머리글 "IEEE ROBOTICS AND AUTOMATION LETTERS, VOL. 8, NO. 1, JANUARY 2023", 쪽 번호 272, PDF 메타데이터 subject에 같은 DOI)

## 문제 정의
통신 두절(dropout)이 있는 미지 환경에서 분산 다중 로봇 탐색의 팀 조율을 다룬다. 저자들은 원시 이동 행동에 의존하는 기존 DRL 방식이 동료 의도를 파악하지 못해 중복 탐색이 생긴다고 서술한다(Abstract, Section I).

## 해결 방법과 핵심 아이디어
MADE-Net은 지역 프론티어 목표를 매크로 행동으로 선택하고 목표에 도달할 때까지 유지한다. 중앙 비평자를 쓰는 중앙 학습과 분산 실행 구조이며, 통신 두절을 학습에 넣기 위해 통신 성공 확률(CSP)로 정보 교환 여부를 결정하는 기법을 도입한다(Section I, III-IV). 세부는 정본 C 카드를 따른다.

## 성능 기여
- 2D 격자 비교(통신 성공 확률 100%): MADE-Net이 총 스텝 수(TNS) 평균 45와 총 이동 거리(TTD) 154 m로 가장 낮고, 지역 상호작용 수(NOLI) 7, 목적 함수 값(OFV) 82(Section V-A).
- CSP가 100%에서 0%로 내려갈 때 MADE-Net의 TNS와 TTD가 늘어나는 정도가 비교 방식 중 작다는 서술(Section V-A, Fig. 5). 이전 카드의 "Fig. 5(b)"와 정확한 수치는 이번에 확인하지 못함.
- 모든 CSP에서 Friedman 검정 p < 0.0001, 고전 방식과 DRL 방식 각각에 대한 Bonferroni 보정(α_revised = 0.001) Wilcoxon 부호순위 사후 검정 p < 0.001(Section V-A).

## 평가 규모와 관행
- 환경·데이터: 2D 비교 연구는 무작위 생성한 20 x 20 격자 지도 10종(점점 복잡해짐), 미관측. 통신 두절은 센서 범위 안 로봇끼리 7 시간 단계 동안 정보 교환에 실패하는 것으로 정의하고 CSP 0, 50, 80, 100%를 비교(Section V-A). 3D 확장성 연구는 ROS와 Gazebo의 환경 4개(20 x 20, 30 x 30, 40 x 40, 60 x 60 m²)(Section V-B).
- 에이전트 수: 2D 연구 3대, 3D Gazebo 확장성 연구 2~6대. 이전 카드가 통신 두절 비교를 Gazebo 2~6대 환경으로 오해한 오류는 C 검증에서 이미 정정되었고, 이 카드에서도 같게 정리했다.
- 기준선: 비교 대상은 고전 3개(NF, UB, PB)와 DRL 2개(DME-DRL, MADE-Net-DT)(Section V-A "3 classical primitive methods and 2 DRL methods"). MADE-Net-DT는 저자의 분산 학습 변형이다. 외부 방법으로 세면 4개이다.
- 반복·시드: 2D 연구는 20 x 20 지도 10개와 4개 모서리 출발 위치 등으로 CSP마다 240회, 4개 CSP로 총 960회 시행. 3D Gazebo는 총 60회 시행(조건당 3회)(Section V-A 4항, V-B 2항). 훈련 시드에 대한 서술은 찾지 못함.
- 통계 보고: Friedman 검정과 Bonferroni 보정 Wilcoxon 부호순위 사후 검정(위 수치). 오차막대는 확인하지 못함.
- 보류·일반화 평가: 미관측 2D 지도 10개와 3D Gazebo 환경 4개, CSP 네 수준, 팀 규모 2~6대.
- 실제 장비·실측: 실제 로봇 없음(Section VI에서 실제 하드웨어 팀과 통합이 향후 과제). 3D는 Gazebo와 ROS 기반, 지도 작성은 RTAB-Map, 지역 계획은 TEB 플래너를 쓴다(Section V-B).
- 쪽수: 8쪽(272-279, Crossref).

## 한계 및 후속 연구 과제
- 저자가 밝힌 것(Section VI, 7쪽): 향후 과제로 (1) 지도의 픽셀 값을 사용하도록 특징 추출을 확장해 임의 크기의 환경을 다루는 것, (2) 실제 로봇 팀과의 통합과 실환경 시험을 든다.
- 원문 검토 기반(추정): 통신 두절을 고정 7 시간 단계 두절로 모형화했고 패킷 큐잉과 재전송은 모형에 없다.

## 본 연구와의 관련성 및 차별점
- 관련 질문 1번과 2번과 닿는 것으로 보인다(추정). 매크로 행동으로 프론티어 칸을 고르는 학습 정책과 통신 두절을 다룬 사례이고, 학습 정책이 NF 같은 비학습 방식과 비교된다.
- 차이: 이 논문은 통신을 확률적 두절(CSP)로 다루며 팀 규모는 2D 3대, 3D 2~6대다. 본 연구는 4~64대 규모와 패킷 수준 모형이다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 저자 | Derek Ming Siang Tan, Jimmy Chiun, Yuhong Cao, Guillaume Sartoretti | 수정 | 원문 1쪽과 Crossref: Aaron Hao Tan, Federico Pizarro Bejarano, Yuhan Zhu, Richard Ren, Goldie Nejat |
| 제목, venue, 권, 호, 쪽, 월, DOI | 위와 같음 | 확인됨 | Crossref(위 URL) |
| 원문 형태 게재본 | 위와 같음 | 확인됨 | 머리글, 쪽 번호 272 |
| TNS 45, TTD 154 m(CSP 100%) | Fig. 4 | 확인됨 | 원문 TNS 45, TTD 154 m, NOLI 7, OFV 82 서술 |
| CSP 0%에서 이동 거리 증가가 가장 미미 | Fig. 5(b) | 확인됨(수정) | 증가 폭이 작다는 서술은 확인. 그림 번호는 확인하지 못함 |
| Friedman p < 0.0001, Bonferroni Wilcoxon p < 0.001 | 위와 같음 | 확인됨 | Section V-A |
| "Gazebo 2~6대, 20 x 20 ~ 60 x 60 m²에서 확장성" | 위와 같음 | 확인됨 | Section V-B |
| 2D 20 x 20 지도 10종, 960회, 조건당 240회 | 위와 같음 | 확인됨 | Section V-A 4항 |
| 3D 60회 시행, 조건당 3회 | 위와 같음 | 수정 | 원문은 "Three trials ... for a total of 60 trials". 조건당 3회의 조건 정의는 확인하지 못함 |
| 기준선 5개 NF, UB, PB, DME-DRL, MADE-Net-DT | 위와 같음 | 확인됨(수정) | 원문이 3 + 2로 센 값. MADE-Net-DT는 저자 변형이라 외부 방법은 4개 |
| 통신 두절 7 시간 단계, CSP 0·50·80·100% | 위와 같음 | 확인됨 | Section V-A 3항 |
| "가장 엄밀한 통계 검정 수행" | 통계 | 삭제 | 근거 없는 평가 표현 |
| "4개 통신 단절률(0, 50, 80, 100%)" | 보류·일반화 | 수정 | 이는 통신 성공 확률(CSP)이다. 표기 정정 |
| 쪽수 8 | 위와 같음 | 확인됨 | Crossref |
| 저자가 밝힌 한계 "고정 크기 격자 지도 전제, 물리 로봇 통합과 실환경 시험" | 위와 같음 | 확인됨 | Section VI 향후 과제 두 가지(임의 환경 크기, 실제 로봇 팀)로 서술 |
| "비모수 통계 검정을 적용한 평가 관행의 표준을 보여준다" | 관련성 | 삭제 | 근거 없는 평가 표현 |
