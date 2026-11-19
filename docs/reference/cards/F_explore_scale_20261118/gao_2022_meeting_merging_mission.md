# Meeting-Merging-Mission: A Multi-robot Coordinate Framework for Large-Scale Communication-Limited Exploration

## 서지
- 저자: Yuman Gao, Yingjian Wang, Xingguang Zhong, Tiankai Yang, Mingyang Wang, Zhixiong Xu, Yongchao Wang, Yi Lin, Chao Xu, Fei Gao (원문 1쪽, Yuman Gao와 Yingjian Wang은 공동 1저자 표기)
- 제목: Meeting-Merging-Mission: A Multi-robot Coordinate Framework for Large-Scale Communication-Limited Exploration
- venue(학술지·학회 전체 이름): 2022 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS) (Crossref)
- 연도 / 권(호) / 쪽 / 월: 2022 / 해당 없음 / 13700--13707 / 10월 (Crossref issued 2022-10-23, 개최 기간 2022-10-23~27). 개최지: Kyoto, Japan (Crossref event 필드, 검증 시 확인).
- DOI 또는 arXiv ID: DOI 10.1109/IROS47612.2022.9981544 (Crossref), arXiv:2109.07764
- 확인 수준: 원문 확인 (본문 1~8쪽 전체, 표 I~III, 참고문헌. Fig. 7, 9, 12는 캡션과 본문 서술만 확인했고 그림 속 수치는 읽지 못함)
- 확인한 파일 또는 URL: `C:\AIMLAB\thesis\raw\Meeting-Merging-Mission - A Multi-robot Coordinate Framework for Large-Scale Communication-Limited Exploration.md`. Crossref API, arXiv 초록 페이지.
- 원문 형태: arXiv 선공개본. 증거: 1쪽 "arXiv:2109.07764v2 [cs.RO] 20 Jul 2022", 출판사 머리글 없음. 초록 첫 문장이 "This letter presents"로 되어 있다. IROS 게재본과의 차이는 확인하지 못함. 쪽 번호는 이 arXiv 문서 기준(1~8쪽).

## 문제 정의
통신 대역폭(LB)과 통신 범위(LR)가 모두 제한된 대규모 환경에서 다중 로봇이 탐색한다. 로봇이 능동적으로 연결을 끊고 독립 탐색하다가 약속한 위치와 시간(mission)에 만나 정보를 합치는 방식으로, 전역 통신 없이 중복 탐색을 줄인다.

## 해결 방법과 핵심 아이디어
- 환경 표현: 알려진 자유 공간을 star-convex 다면체의 합집합으로, frontier를 그 메시로 표현하고, 이를 군집화하여 Super Frontier Information(SFI)을 만들어 전송(III절, 3~4쪽).
- mission 기반 프로토콜: 회합(Joint Meeting) 단계에서 host 로봇이 정보를 모아 다음 만남의 위치와 시간을 정수 최적화로 정하고(식 (5)~(12), 5쪽), 독립 탐색(Lonely Exploration) 단계에서 각 로봇이 CVRP 변형으로 경로를 재계획(식 (14)~(18), 6쪽). 같은 mission의 로봇이 우연히 만나면 새 mission을 정한다.
- 만남 위치 선택은 Furthest, Nearest, Shortest 세 방법 중 Furthest-Meeting을 채택(IV-C, 5~6쪽).

## 성능 기여
- 대역폭 비교(V-A.1, 6쪽, Fig. 7): GMM 기반 환경 표현보다 모든 경우에 대역폭이 낮다고 서술. 수치는 그림 속에 있어 읽지 못함.
- 만남 위치 결정 비교(V-A.2, 7쪽, Fig. 9): 3, 6, 10대 로봇 경우를 각각 20회, 100 m x 100 m 환경 시뮬레이션. 최소 비용 방법이 해 시간이 가장 길고 Furthest-Meeting이 비용과 해 시간의 균형이 좋다고 서술.
- 전략 비교(V-A.3, Table II~III, 7~8쪽): Burgard [8], Rooker [16]과 비교. 예: 2대에서 Ours 440 s, 반복 탐색 22.2%, 독립 탐색 61.1%, 궤적 길이 401 m, Burgard 683 s, 63.6%, 80.1%, 663 m, Rooker 1581 s, 98.1%, 98.7%, 1439 m(Table II). 환경 크기 비교 Table III(2500, 5500, 10000 m^2). 
- 표 사이 관찰: Table II의 "#Robots=2" 행의 Ours 값(440, 22.2, 61.1, 401)이 Table III의 10000 m^2 행과 같다(Table II의 환경 크기와 Table III의 로봇 수는 본문에 명시되지 않아, Table II의 2대 행이 10000 m^2 환경일 것으로 추정). 같은 조건으로 보이는 Burgard의 반복 탐색 비율이 Table II 2대 행에서 63.6%, Table III 10000 m^2 행에서 70.3%로, 독립 탐색 비율은 80.1% 대 79.3%로 서로 다르다. Rooker의 반복 탐색 비율도 98.1% 대 96.7%, 독립 탐색 비율도 98.7% 대 95.4%로 다르다. 원문에 이 차이의 설명은 없다(Table III 2500 m^2 행의 Burgard 반복 탐색 63.6%가 Table II 2대 행의 값과 같은 점도 설명 없음).
- 실제 실험(V-B, 7~8쪽): UAV 3대가 250 s 만에 탐색을 마침(최대 속도 1 m/s). 단일 UAV는 8분 운용 후 배터리가 소진되어 실패.

## 평가 규모와 관행
- 환경·데이터의 종류: 시뮬레이션은 장애물이 있는 환경(Fig. 10, 캡션은 드론 3대의 궤적)이며 시뮬레이터 이름, 지도 출처(합성 여부)는 원문 전체 검색(Gazebo, simulator 등)에서 찾지 못함. 만남 위치 시험은 100~150개 장애물이 있는 100 m x 100 m 환경. 실제는 대형 지하 주차장(V-B).
- 지도·시나리오 수와 분할: 학습 없음. 전략 비교는 로봇 수 3종(2, 3, 4대, Table II, 환경 크기는 본문에 명시 없음)과 환경 크기 3종(2500, 5500, 10000 m^2, Table III, 로봇 수는 본문에 명시 없음)을 별도 표로 비교한 것이며 3 x 3 격자가 아니다. 보류 지도 개념 없음.
- 지도 크기와 해상도: 2500, 5500, 10000 m^2(Table III). 100 m x 100 m(만남 위치 시험). 실제 UGV 시험 구역 50 m x 30 m, UAV 시험 구역 60 m x 40 m. 격자 해상도는 3D 복셀 지도 사용이라 칸 해상도 서술 없음(원문에서 찾지 못함).
- 학습 데이터 규모: 학습 없음.
- 에이전트 수: 전략 비교 2, 3, 4대(Table II). 만남 위치 시험 3, 6, 10대. 실제는 UAV 3대 서술(UGV 대수는 본문에서 찾지 못함, Fig. 12 미확인).
- 통신 모형: 범위 기준 접촉(시뮬레이션 통신 범위 3 m, 센서 범위 10 m, V-A.3). 대역폭 제약은 전송 데이터량(다면체와 SFI, GMM 대비)으로 다루며 패킷 수준 모형은 아님. 실제 UGV 통신 범위 2.5 m(센서 5 m), UAV 통신 범위 4.5 m(센서 8 m). 지연과 손실 값 없음. 통신 열화를 단계적으로 바꾸는 실험은 없고 범위 하나(3 m)만 평가.
- 비교 기준선: 전략 비교는 2개(Burgard [8]: 통신 제약 없음, Rooker [16]: 연속 연결 요구), 둘 다 비학습. 대역폭 비교는 GMM 기반 표현. 만남 위치 방법 3종은 내부 비교.
- 반복·시드: 만남 위치 시험은 각 20회. 전략 비교(Table II~III)의 반복 횟수는 원문에서 찾지 못함.
- 통계 보고: Table II~III은 단일 값이며 표준편차, 신뢰구간, 검정 없음. Fig. 9는 해 시간(Log2)과 정규화 비용의 막대 그림이고 오차막대가 없음(독립 검증에서 7쪽을 렌더링해 확인).
- 성능 지표: 탐색 시간(s), 반복 탐색 비율(%), 독립 탐색 비율(%), 궤적 길이 l_traj(m). 각 지표의 정의 문장은 본문에서 찾지 못함(작을수록 좋다는 방향도 표에 명시 없음).
- 보류 또는 일반화 평가: 학습이 없어 해당 없음.
- 실제 장비·실측: UGV와 UAV 플랫폼(Fig. 12), lidar-관성 위치추정과 다중 로봇 계획 모듈 탑재, 지하 주차장. UAV 3대 최대 속도 1 m/s. 무선 신호 실측으로 연결을 정했는지는 원문에서 찾지 못함.

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 위치추정 드리프트를 고려한 탐색을 향후 과제로 제시(VI절). 만남 위치와 경로를 함께 최적화하는 문제는 어려워 향후로 미룸(IV-C).
- 원문을 읽고 판단한 것(추정): 시험 시나리오가 소수이고 표에 분산 정보가 없어 우열의 안정성을 판단하기 어렵다. 위 표 사이 불일치가 있다.

## 본 연구와의 관련성 및 차별점
- 관련 열린 질문: 1번(조율 규칙, 사전 합의된 만남과 계획 공유), 3번(통신 제약에서의 만남 설계). 
- 같은 점: 범위가 제한된 통신 아래에서 접촉 때 지도를 합치는 구조, 비학습 방법과의 비교.
- 다른 점: 비학습 최적화(VRP) 방법이고 3D 복셀과 UAV 포함(본 연구는 2D 평면도 격자와 학습 정책), 통신이 범위 3 m 하나이고 패킷 수준이 아님(본 연구는 범위 20 m 이진 연결에 패킷 수준 전송 모형, 지도 칸만 거침), 지표가 시간과 반복 탐색 비율(본 연구는 결정 수), 환경 규모가 2500~10000 m^2이고 지도 출처가 원문에서 확인되지 않음(본 연구는 프로젝트가 직접 생성한 산업형 합성 지도: 단일 BSP 생성기, 학습 9장, 16대). 정책은 비학습 최적화이고 본 연구는 마스크 IPPO(PPO).

## 검증 기록 (2026-11-18, 독립 검증)

열어 본 원문: arXiv v2 PDF(8쪽, 전문 추출과 6, 7쪽 렌더링으로 Fig. 9, Table II 확인), archive 사본과 thesis/raw의 쪽 수(8쪽), arXiv 표기(v2) 일치. 서지는 Crossref(DOI 10.1109/IROS47612.2022.9981544: 저자 10명, 쪽 13700-13707, 개최지 Kyoto)와 arXiv 초록 페이지(v1 2021-09-16, v2 2022-07-20, 저자 목록 메타 태그는 Yi Lin이 빠진 9명이나 PDF 1쪽과 Crossref는 10명)로 대조했다. 최종 확인 수준: 원문 확인 유지.

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지 | 제목, 저자 10명, 공동 1저자(Yuman Gao, Yingjian Wang), DOI, 쪽 | 확인됨 | PDF 1쪽(별표와 "Equal contribution"), Crossref. arXiv 메타 태그의 9명 표기는 Yi Lin 누락(PDF와 Crossref가 근거) |
| 서지 | 개최 도시 확인하지 못함 | 수정(채움) | Crossref event: Kyoto, Japan, 2022-10-23~27 |
| 원문 형태 | arXiv v2 20 Jul 2022, 초록 첫 문장 "This letter presents" | 확인됨 | PDF 1쪽, arXiv 초록 페이지 |
| 해결 방법 | SFI, Joint Meeting·Lonely Exploration, 식 (5)~(12) 5쪽, 식 (14)~(18) 6쪽, Furthest-Meeting 채택 | 확인됨 | III~IV절 3~6쪽 |
| 성능 | 대역폭 비교가 그림 속 수치(Fig. 7) | 확인됨 | 6쪽 Fig. 7, 서술만 있음 |
| 성능 | 만남 위치 시험 3, 6, 10대 각 20회, 100 m x 100 m | 확인됨 | 7쪽 V-A.2 (SVP 수와 장애물 100~150개도 일치) |
| 성능 | Table II 값(2대 Ours 440/22.2/61.1/401, Burgard 683/63.6/80.1/663, Rooker 1581/98.1/98.7/1439) | 확인됨 | 7쪽 Table II 렌더링 |
| 성능 | UAV 3대 250 s, 최대 속도 1 m/s, 단일 UAV 8분 배터리 소진 | 확인됨 | 8쪽 V-B |
| 성능 | 표 사이 불일치(Burgard 63.6 대 70.3) | 수정(보강) | Table III 10000 m^2 행과 대조, 독립 탐색 비율과 Rooker 값도 다름(98.1 대 96.7, 98.7 대 95.4)을 추가 |
| 규모 | "환경 크기 3종 x 로봇 수 3종의 시나리오" | 수정 | Table II는 로봇 수 3종(환경 크기 미명시), Table III은 환경 크기 3종(로봇 수 미명시)으로 별도 표이며 격자가 아님 |
| 규모 | 통신 범위 3 m, 센서 10 m(시뮬레이션), UGV 2.5/5 m, UAV 4.5/8 m, 지연·손실 없음, 범위 하나만 평가 | 확인됨 | 7~8쪽, 원문 전체 검색에서 packet, delay, loss 모형 없음 |
| 규모 | 기준선(Burgard 통신 제약 없음, Rooker 연속 연결 요구) | 확인됨 | 7쪽 V-A.3 |
| 규모 | 시뮬레이터 이름, 지도 출처, Table II~III 반복 횟수, 지표 정의, 격자 해상도 보고 없음 | 확인됨 | 원문 전체 검색(Gazebo, simulator, seed, repeat, resolution)에서 해당 서술 없음. 지표는 "four criteria"로 이름만 나열 |
| 규모 | 통계 없음(Table II~III 단일 값) | 확인됨 | 7~8쪽. Fig. 9도 오차막대 없는 막대 그림 |
| 규모 | UGV 대수 본문에 없음 | 확인됨 | 8쪽 V-B는 "UGVs and UAVs platforms"만 언급 |
| 한계 | 위치추정 드리프트(VI절), 만남 위치와 경로 공동 최적화(IV-C) 향후 과제 | 확인됨 | 8쪽 VI절, 5쪽 IV-C |
| 관련성 | "본 연구의 외부 산업 지도와 데이터 출처가 다름" | 수정 | 본 연구 지도는 프로젝트가 직접 생성한 산업형 합성 지도(단일 BSP 생성기, 학습 9장, 16대)로 교체, 통신과 알고리즘 서술도 지정 문구로 교체 |
