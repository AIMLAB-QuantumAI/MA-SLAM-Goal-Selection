# 작업 F2 색인: 다중 로봇 탐색 연구의 평가 데이터, 규모, 통신 모형 (2026-11-18, 독립 검증 후 개정)

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 한 줄 요약 |
|---|---|---|---|---|---|---|
| `tan_2024_ir2_implicit_rendezvous.md` | Tan et al. | 2024 | IROS 2024, Abu Dhabi (Crossref) | 원문 확인 | arXiv 선공개본 v3 (2025-10-21) | 계층 그래프 관측의 학습 기반(SAC, 2단계 커리큘럼) 탐색. 학습 지도 1.6만 개, Gazebo 3환경 시험, 근접 또는 신호 세기 기준 통신 |
| `pongsirijinda_2025_mef_explore.md` | Pongsirijinda et al. | 2025 | IEEE TASE 22, 16062--16078 (Crossref, 호와 월 미확인) | 원문 확인 (부록 A, B 미독) | 게재 승인 원고 (arXiv v1) | 비학습 엔트로피 장 탐색. 2개 지도, 통신 범위 2/4/6 m/무한대 단계 평가, 조건당 20회 성공 시도 |
| `gao_2022_meeting_merging_mission.md` | Gao et al. | 2022 | IROS 2022, Kyoto (Crossref) | 원문 확인 | arXiv 선공개본 v2 (2022-07-20) | 만남 위치와 시간을 정하는 mission 기반 비학습 프로토콜. 범위 3 m, 환경 2500~10000 m^2(Table III), 로봇 2~4대(Table II, 두 표는 별도) |
| `jadhav_2024_wiser_x.md` | Jadhav et al. | 2024 (v2 2025-12, 게재 2026-09) | IEEE RA-L 11(9), 10983--10990 (Crossref, 게재본 본문 미독) | 원문 확인 (arXiv v2 기준) | arXiv 선공개본 v2 | 지도 교환 없이 무선 핑 상대 측정만 쓰는 비학습 탐색. 1600 m^2 환경 1개, 3대, 20회, 실제 2대 3회 |
| `tian_2025_moroco.md` | Tian et al. | 2025 (v2 2026-03) | 확인하지 못함(arXiv 표기: TRO 제출) | 원문 확인 (방법 8~11쪽 미독) | arXiv 선공개본 v2 | 운영자 요청과 지연 상한을 다루는 비학습 간헐 통신 프레임워크. 지도 3종, 5회 평균, 실제 4대 |

원문 형태의 증거는 각 카드의 서지 절에 인용했다. 쪽 번호는 모두 arXiv PDF 기준이다(MEF-Explore는 표지 1쪽이 있어 인쇄 쪽이 PDF 쪽보다 1 작다).

## 평가 규모 한눈 비교 (각 카드의 표기 그대로, 근거 쪽은 카드 참조)

| 항목 | IR2 | MEF-Explore | Meeting-Merging-Mission | WiSER-X | MoRoCo |
|---|---|---|---|---|---|
| 방법 | 학습(SAC) | 비학습 | 비학습 | 비학습 | 비학습(링크 품질 추정기만 학습형) |
| 환경 종류 | 공개 데이터 유래 Simple 지도 + 자체 생성 지도로 학습, Gazebo 3환경과 실제로 시험 | Gazebo 2환경, 실제 1 | 장애물 환경(시뮬레이터명 원문에 없음), 실제 주차장 | Gazebo 1환경, 실제 1 | ROS-Stage 환경 3~5종, 실제 사무실 |
| 지도 수 | 학습 16,000(1만 + 6천), 절제 시험 300(유형별 100), Gazebo 3 | 2 | 로봇 수 3종(Table II)과 환경 크기 3종(Table III)을 별도 표로 비교(3 x 3 격자 아님) | 1 | 3종(비교), 시나리오 별도 |
| 지도 크기 | 125~250 m 변(학습), 130x100, 150x150, 340x340 m(시험) | 218.6, 492.9 m^2 | 2500, 5500, 10000 m^2 | 1600 m^2 | 60x50, 65x57, 120x90 m 등 |
| 학습 규모 | 1단계 약 6,000 에피소드 18 h, 2단계 약 7,500 에피소드 60 h, A5000 4장 | 없음 | 없음 | 없음 | 없음 |
| 에이전트 수 | 학습 3~6, 평가 2~6 | 2~5(+10, 15 확장) | 2~4(+만남 위치 시험 3, 6, 10) | 3 | 4~10 + 운영자 |
| 통신 | 근접(30 m) 또는 신호 세기, 즉시 교환, 지연·손실 모형 없음 | 범위 2/4/6 m/무한대의 이진 접촉(단계 평가), 통신 차단도 평가 | 범위 3 m 하나 | 신호 핑 상대 측정(64 kB/s 서술), 지도 교환 없음 | 링크 품질 50 dB 임계, 지연 상한은 요구 조건 |
| 기준선 | 2(비학습) | 3(비학습) | 2(비학습) + 표현 비교 | 3(비학습) | 4 + 절제 |
| 반복 | 3회(Table I), 절제는 지도 100개 | 조건당 20회 성공 시도 | 만남 위치 20회, 전략 비교는 보고 없음 | 20회(실제 3회) | 5회 |
| 통계 | 평균(표준편차) | 평균과 RSD_T 막대, 오차막대 없음(그림 5, 6, 8~10, 12 확인) | 단일 값(Table II~III), Fig. 9 오차막대 없음 | 음영 대역(정의 없음), Fig. 3(c)에 표준편차 막대 | 평균만 |
| 실제 장비 | 3대 | 3대 | UAV 3대 서술, UGV 대수는 원문에 없음 | 2대 | 4대 |

## 읽지 못한 절

- IR2: Fig. 4~8의 그림 속 정보(캡션만 읽음). 본문과 표 전체는 읽음.
- MEF-Explore: 부록 A(⊞ 연산자 성질), 부록 B(집회 증명), 참고문헌 뒷부분. 그림 5, 6(c)~(g), 8~10, 12는 검증 시 열어 확인함.
- Meeting-Merging-Mission: Fig. 7, 12의 그림 속 수치(Fig. 9는 검증 시 열어 확인, 값 없는 막대 그림).
- WiSER-X: 참고문헌 뒷부분. 본문과 그림 3, 4, 7은 확인. 게재본(RA-L) 본문은 읽지 못함.
- MoRoCo: 본문 8~11쪽(IV-A 후반, IV-B, IV-C, IV-D 앞부분), 보충 파일(기준선 세부, 항법 시간 모형), Fig. 18~19의 세부.

## 확인하지 못한 항목

| 항목 | 상태 |
|---|---|
| MEF-Explore의 호(issue)와 게재 월 | Crossref에 없고 DBLP는 봇 차단 응답. 서지 미완(아래 표)이라 `.bib`에서 제외 |
| MoRoCo의 게재 venue | arXiv comments는 "Submitted to IEEE Transactions on Robotics (TRO)"이며 게재 확인하지 못함. `.bib`는 @misc(arXiv)로 둠 |
| IR2 IROS 게재본과 arXiv v3의 내용 차이 | 확인하지 못함(읽은 것은 v3) |
| Meeting-Merging-Mission IROS 게재본과 arXiv v2의 내용 차이 | 확인하지 못함 |
| WiSER-X RA-L 게재본과 arXiv v2의 내용 차이, 게재본 제목이 arXiv 제목과 다른 이유 | 확인하지 못함(Crossref 서지만 확인) |
| arXiv API(export.arxiv.org) | 429 가능성이 있어 arXiv 초록 페이지(arxiv.org/abs)의 메타 태그로 제목, 저자, 날짜, comments를 대조 |

## 서지 미완

| 항목 | 미확인 필드 | 근거 |
|---|---|---|
| Pongsirijinda et al. 2025 MEF-Explore (IEEE TASE) | 호(number), 월 | Crossref에 issue와 월 필드 없음. 확인된 필드: 권 22, 쪽 16062-16078, DOI 10.1109/TASE.2025.3575237, 연도 2025 |

## 검증 중 정정한 서지 사항

- IR2와 Meeting-Merging-Mission의 개최지를 Crossref event 필드로 채워 `.bib`의 address에 반영했다(Abu Dhabi, Kyoto).
- WiSER-X는 Crossref에서 IEEE RA-L 11(9), 10983-10990, 2026-09 게재본(DOI 10.1109/LRA.2026.3711857)이 확인되어 `.bib`를 @article로 바꿨다. 카드의 수치는 arXiv v2 기준이라 게재본과 다를 수 있다.

## 원문 PDF 위치 메모

IR2와 WiSER-X는 `thesis\raw`에는 있으나 `archive\papers`에 PDF가 없다(파일명 검색으로 확인). 그림과 표 확인은 arXiv 공개 PDF를 스크래치 폴더에 받아 열었고 `archive\papers`에는 넣지 않았다. 검증용으로 받은 arXiv PDF 5건은 새 스크래치 폴더에 두고 파이썬 `-I`로 읽었다.

## 다른 클러스터와 겹침

A_coordination, B_learning, C_comm, D_tmc, E_added 폴더에서 이 다섯 편의 카드 파일명(ir2, mef, meeting, wiser, moroco, 저자 성)을 검색했으나 해당하는 카드를 찾지 못했다(작성자 기록, 검증 시 재검색하지 않음).
