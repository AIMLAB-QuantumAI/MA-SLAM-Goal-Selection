# IR2: Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity

## 서지
- 저자: Derek Ming Siang Tan, Yixiao Ma, Jingsong Liang, Yi Cheng Chng, Yuhong Cao, Guillaume Sartoretti (원문 1쪽 저자란, arXiv 초록 페이지와 일치)
- 제목: IR2: Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity
- venue(학술지·학회 전체 이름): 2024 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS). 이 출처는 원문 머리글이 아니라 Crossref(DOI 10.1109/IROS58592.2024.10801761)와, MEF-Explore 논문의 참고문헌 [18]이다.
- 연도 / 권(호) / 쪽 / 월: 2024 / 해당 없음 / 13245--13252 (Crossref) / 10월 (Crossref issued 2024-10-14, 개최 기간 2024-10-14~18). 개최지: Abu Dhabi, United Arab Emirates (Crossref event 필드, 검증 시 확인).
- DOI 또는 arXiv ID: DOI 10.1109/IROS58592.2024.10801761 (Crossref), arXiv:2409.04730
- 확인 수준: 원문 확인 (본문 1~8쪽, 표 I~III, 참고문헌까지. 그림 속 값은 Table I의 표만 열어 확인하고 Fig. 4~8은 캡션만 읽음)
- 확인한 파일 또는 URL: `C:\AIMLAB\thesis\raw\IR2 - Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity.md`. 표 I~III의 값 배치는 arXiv 공개 PDF(arxiv.org/pdf/2409.04730v3)의 7쪽을 PNG로 열어 확인했다(이 PDF는 `archive\papers`에 없다). Crossref API.
- 원문 형태: arXiv 선공개본. 증거: 1쪽 좌측 여백의 세로 표기 "arXiv:2409.04730v3 [cs.RO] 21 Oct 2025"(arXiv 초록 페이지의 v3 날짜 2025-10-21과 일치). IROS 2024 게재본(2024-10)보다 나중 날짜의 v3이므로 게재본과 내용이 다를 수 있다(차이는 확인하지 못함). 쪽 번호는 이 arXiv 문서 기준(1~8쪽).

## 문제 정의
소수의 로봇이 대규모 환경을 탐색할 때 연결이 드물고 간헐적인 조건에서, 혼자 탐색하려고 연결을 끊는 일과 정보 공유를 위해 다시 만나는 일 사이의 장기 득실을 로봇이 스스로 판단하게 하는 문제이다. 모든 로봇이 자신의 지도 믿음에서 기준 범위(99%)를 탐색하면 성공이며, 로봇 궤적 길이의 최댓값을 줄이는 최적화로 서술한다(식 (1), 2쪽).

## 해결 방법과 핵심 아이디어
- Dec-POMDP로 정식화하고, 로봇마다 지도 믿음에서 추출한 계층 그래프(희소 전역 그래프 + 조밀 국소 그래프)를 관측으로 쓴다(IV-A, 3쪽). 노드 특징에 탐색 효용, 방문 여부, 다른 로봇 위치 표시, 지도 잉여 효용 s_ij를 둔다(식 (3), 4쪽).
- 행동은 시야에 있는 k개 최근접 그래프 정점 중 하나이다(IV-C, 4쪽). 보상은 관측 가능 frontier 수, 거리 벌점, 완료 보상에 더해, 통신 제한이 없을 때 합친 지도의 frontier 증가량(학습 때만 쓰는 privileged 정보)과 지도 잉여 경로 보상을 더한다(IV-D, 4쪽).
- 주의 기반 인코더·디코더, 학습은 SAC와 2단계 커리큘럼이다(V절, 4~5쪽. SAC와 학습 설정은 5쪽).

## 성능 기여
- 보고한 수치(비교 조건은 아래 "평가 규모와 관행" 참조): Gazebo 세 환경에서 거리 효율이 Preplanned [11]보다 최소 27.0%, Pursuit [13]보다 최소 6.6% 높다고 서술했다("by at least 27.0% and 6.6% respectively", 순서는 "Preplanned and Pursuit"). 단 2대 Forest와 Campus는 예외라고 직접 밝혔다(VI-B.1, 6쪽). 초록은 "6.6−34.1% shorter exploration paths"로 적었다(1쪽).
- Table I(7쪽, 30 m 근접 연결, 3회 반복 평균(표준편차)): Indoor 4대에서 시간 효율 IR2 16.4(2.4), Pursuit 13.5(2.8), Preplanned 8.1(0.6) m^3/s. Campus 2대 시간 효율은 IR2 46.7(6.8), Pursuit 57.7(15.3)로 Pursuit이 높다. 서술에도 "IR2 is outperformed by Pursuit in time efficiency" 사례가 있다(6쪽).
- 지도 면적 표준편차는 Indoor에서 IR2가 가장 낮지 않았다고 저자가 밝혔다(6쪽, "performs poorly for standard deviation in Indoor").
- 절제 실험(Table II, 7쪽): 지도 잉여 효용 포함 시 2단계 Complex 성공률 87.0%, 제외 시 84.0%. 커리큘럼으로 Complex 성공률 +52.0%, 단계 수 -41.1%, 이동 거리 -20.8%로 서술. Corridor는 2단계 후 성능이 떨어졌다고 저자가 밝혔다.

## 평가 규모와 관행
- 환경·데이터의 종류: 학습용은 (a) 공개 데이터셋 유래 "Simple" 지도(출처 [25] Chen et al. 2019 "Self-Learning Exploration and Mapping for Mobile Robots via Deep Reinforcement Learning"의 공개 데이터), (b) 저자가 직접 생성한 Corridor, Hybrid, Complex 지도("custom-generated datasets", V-B.1, 5쪽; 생성 방법의 세부는 원문에서 찾지 못함). 시험은 원문이 "open-source multi-robot exploration benchmark [13]"이라 부른 벤치마크의 Gazebo 환경 세 개(Indoor, Forest, Campus)와 실제 환경(VI-A, 5쪽). 참고문헌 [13]은 Cao et al., Science Robotics 2023이고 Pursuit 기준선도 [13]이다. Explore-Bench는 참고문헌 [29]로 Map-Merge 패키지 문장에서 인용되며 벤치마크 이름으로 직접 지칭되지는 않는다. Campus는 2D 계획기와 호환되도록 겹치는 통로를 막았다.
- 지도·시나리오 수와 분할: 쉬운 학습 집합 10,000개(Simple 5,000 + Corridor 5,000), 어려운 학습 집합 6,000개(Corridor, Hybrid, Complex 각 2,000)(V-B.1, 5쪽). 절제 시험은 Corridor, Hybrid, Complex 각 100개 "never seen during training"(VI-C.1, 7쪽). Gazebo 환경 3개는 학습 지도와 다른 환경이라고 쓰였으나 분리 방식(건물 단위 등)의 설명은 찾지 못함.
- 지도 크기와 해상도: Corridor 160 m x 120 m, Hybrid 125 m x 125 m, Complex 250 m x 250 m(5쪽). Gazebo Indoor 130 m x 100 m, Forest 150 m x 150 m, Campus 340 m x 340 m(5쪽). 실제 25 m x 10 m(7쪽). 칸 해상도는 원문에서 찾지 못함. Octomap 2D 격자 지도, 매핑 범위 20 m(5쪽).
- 학습 데이터 규모: 1단계 약 6,000 에피소드, 18시간. 2단계 약 7,500 에피소드, 60시간. 32개 동시 시뮬레이션(Ray), AMD Threadripper 3970x와 NVIDIA A5000 4장(V-B.2, 5쪽). 학습 스텝 수와 학습 시드 수는 원문 전체 검색(seed, episode 등)에서 찾지 못함.
- 에이전트 수: 학습은 1단계 3~5대, 2단계 4~6대(5쪽). 평가는 Indoor 2, 3, 4대, Forest와 Campus 2, 4, 6대(Table I). 절제 시험은 Corridor와 Hybrid 4대, Complex 5대. 실제 3대.
- 통신 모형: (i) 근접 기준(30 m 이내 연결, Table I 캡션), (ii) 신호 세기 기준(log distance path loss 변형 모형, 장애물 반영, III절 3쪽, Table III). 연결되면 지도, 그래프, 위치를 교환하고 중간 로봇을 통한 정보 전달(hopping)을 허용(5쪽). 지연, 패킷 손실, 대역폭에 대한 모형은 원문에 없다. 향후 과제로 명시된 것은 지연과 패킷 손실이다(VII, 8쪽). 대역폭은 향후 과제로도 언급되지 않는다. 통신 열화를 단계적으로 바꾸는 실험은 없고 근접과 신호 세기 두 모형을 비교했다.
- 비교 기준선: 2개. Pursuit [13](frontier 군집을 차량 경로 문제로 할당, 로봇 간 추격 여부를 비용 비교로 결정), Preplanned [11](사전 합의한 시간 예산과 만남 위치). 둘 다 학습하지 않는 방법이다. Campus에서는 Preplanned를 실행하지 않았다.
- 반복·시드: 환경당 3회 실행의 평균과 표준편차(Table I, 6쪽). 절제 시험은 지도 100개당 값이고 D(m)에 ±를 붙임(Table II). 학습 시드 수는 원문에서 찾지 못함.
- 통계 보고: 평균(표준편차)만 표에 있고 신뢰구간과 유의성 검정은 찾지 못함. Fig. 5는 경로 시각화이며 오차막대 그림은 없음.
- 성능 지표: 시간 효율 η_T(단위 시간당 탐색한 부피, m^3/s), 거리 효율 η_D(m^3/m), 둘 다 로봇 평균이며 클수록 좋음. 지도 면적 표준편차 σ(%, 로봇 간 탐색 분담의 균등성, 작을수록 좋음). 계산 시간(s). 절제 시험은 성공률 S(%), 시뮬레이션 단계 수, 이동 거리 D(m). 성공은 99% 탐색 완료(Corridor와 Hybrid 196단계 이내 4대, Complex 384단계 이내 5대).
- 보류 또는 일반화 평가: 있음. 학습에 쓰지 않은 지도 100개씩과, Gazebo의 별도 환경 3개, 실제 환경(위 항목). 
- 실제 장비·실측: 네 바퀴 차동 구동 로봇 3대, Ouster 32채널 lidar(최대 3.5 m), Doodlelab 메시 라디오(근접 모형, 3.0 m까지), 25 m x 10 m(VI-D, 7쪽). 무선 신호 실측으로 연결을 정한 것이 아니라 근접 기준으로 구현. 정량 결과표는 없고 Fig. 8 그래프 스냅샷만 있음.
- 비교 데이터 선별에 관한 저자의 서술(6쪽): Pursuit은 99% 탐색을 달성한 실행의 데이터만 선택했고, IR2는 초기 분산이 비정상적인 실행 한 세트를 3회 묶음마다 포함했다고 밝혔다.

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 학습은 완전 구동(holonomic) 가정, Gazebo 로봇은 비완전 구동이라 초기 분산 이상 동작(sim-to-real 격차). 지연과 패킷 손실을 넣은 현실적 통신 모형, 하위 팀 단위 사전 합의 만남, 3D 확장이 향후 과제(VII).
- 원문을 읽고 판단한 것(추정): 시험 환경이 3개, 반복이 3회이고 Table I의 표준편차가 평균 대비 큰 칸이 많아(예: Forest 6대 Pursuit 시간 효율 110.3(47.6)) 칸 단위 차이의 통계적 구분은 어렵다.

## 본 연구와의 관련성 및 차별점
- 관련 열린 질문: 3번(통신 조건 아래 강건성), 2번(학습 정책과 비학습 휴리스틱 비교)에 부분적으로 관련.
- 같은 점: 학습 기반 다중 로봇 탐색, 격자 지도 믿음, 연결 성분 안 정보 교환(hopping), 비학습 기준선과의 비교, 목표 완료 기준이 95~99% 탐색.
- 다른 점: 행동이 그래프 정점(k개 최근접)이고 지도가 연속 환경의 그래프 표현(본 연구는 33x33 주변 창의 칸 목표). 학습 지도는 공개 데이터 유래 Simple 지도와 저자 생성 지도를 합한 1만 6천 개 규모(본 연구는 프로젝트가 직접 생성한 산업형 합성 지도: 단일 BSP 생성기, 학습 9장, 16대). 통신은 근접 또는 신호 세기 기준의 즉시 교환으로 지연, 손실, 대역폭 모형이 없음(본 연구는 범위 20 m 이진 연결에 패킷 수준 전송 모형, 지도 칸만 거침). 성능 지표는 효율(부피/시간, 부피/거리)이고 본 연구는 결정 수. 학습 알고리즘은 SAC(본 연구는 마스크 IPPO(PPO)).

## 검증 기록 (2026-11-18, 독립 검증)

열어 본 원문: arXiv v3 PDF(8쪽, `get_text(sort=True)` 전문 추출과 7쪽 PNG 렌더링으로 Table I~III 셀 확인), thesis/raw 쪽 수(8쪽) 일치. 서지는 Crossref(DOI 10.1109/IROS58592.2024.10801761)와 arXiv 초록 페이지(제목, 저자 6명, v1 2024-09-07, v3 2025-10-21)로 대조했다. 최종 확인 수준: 원문 확인 유지(검사한 주장 중 약 90%가 원문과 일치, 오류는 쪽 번호와 서술 순서 위주).

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지 | 제목, 저자 6명 철자, DOI, 쪽 13245--13252, 10월 | 확인됨 | Crossref, arXiv 초록 페이지 |
| 서지 | 개최 도시 확인하지 못함 | 수정(채움) | Crossref event: Abu Dhabi, United Arab Emirates, 2024-10-14~18 |
| 원문 형태 | 1쪽 하단 arXiv v3 21 Oct 2025 표기 | 수정 | 1쪽 좌측 여백 세로 표기이며 내용(v3, 2025-10-21)은 일치 |
| venue 근거 | MEF-Explore 참고문헌 [18]이 IROS 2024로 인용 | 확인됨 | MEF-Explore 원문 참고문헌 [18]("in 2024 IEEE/RSJ Int. Conf. Intell. Robots Syst., 2024") |
| 문제 정의 | 식 (1) 2쪽, 99% 탐색, 궤적 길이 최댓값 최소화 | 확인됨 | 2쪽 III절 식 (1) |
| 해결 방법 | 계층 그래프, 노드 특징, k개 최근접 정점 행동, 보상 5항, SAC, 2단계 커리큘럼 | 확인됨 | IV-A~D(3~4쪽), 식 (3) 4쪽, V절 |
| 해결 방법 | "V, 4쪽"의 SAC·학습 설정 쪽 번호 | 수정 | SAC와 학습 설정은 5쪽 |
| 성능 | 거리 효율 "27.0%와 6.6%"가 Pursuit, Preplanned 순서 | 수정 | 원문 6쪽: "outperforms Preplanned and Pursuit ... at least 27.0% and 6.6% respectively" 이므로 27.0%는 Preplanned, 6.6%는 Pursuit |
| 성능 | 2대 Forest, Campus 예외, 초록 "6.6−34.1%" | 확인됨 | 6쪽, 1쪽 초록 |
| 성능 | Table I 값(Indoor 4대 16.4/13.5/8.1, Campus 2대 46.7/57.7, Forest 6대 Pursuit 110.3(47.6)), Indoor 표준편차 열세 서술 | 확인됨 | 7쪽 PNG 렌더링으로 셀 확인, 6쪽 서술 |
| 성능 | Table II 87.0 대 84.0, 커리큘럼 +52.0%, 단계 -41.1%, 거리 -20.8%, Corridor 저하 | 확인됨 | 7쪽 Table II, 산술 재계산(35.0→87.0, 315.2→185.8, 3652→2892) 일치 |
| 규모 | 학습 지도 10,000(Simple 5,000 + Corridor 5,000), 6,000(각 2,000) | 확인됨 | 5쪽 V-B.1 (카드는 4쪽이라 적음, 쪽만 수정) |
| 규모 | 지도 크기 Corridor 160x120, Hybrid 125x125, Complex 250x250, Gazebo 130x100, 150x150, 340x340, 실제 25x10 | 확인됨 | 5쪽, 7쪽 |
| 규모 | 시험 벤치마크가 "Explore-Bench 계열 [13]" | 수정 | 원문은 "open-source multi-robot exploration benchmark [13]"이고 참고문헌 [13]은 Cao et al. Science Robotics 2023(Pursuit와 동일). Explore-Bench는 [29]로 Map-Merge 문장에서 인용 |
| 규모 | 학습 규모(1단계 약 6,000 에피소드 18시간, 2단계 약 7,500 에피소드 60시간, 32개 동시 시뮬레이션, A5000 4장) | 확인됨 | 5쪽 V-B.2 (쪽 번호 4쪽→5쪽 수정) |
| 규모 | 에이전트 수(학습 3~5, 4~6, 평가 2/3/4, 2/4/6, 절제 4·4·5, 실제 3) | 확인됨 | 5쪽, Table I, 7쪽 |
| 규모 | 통신 모형(근접 30 m, LDPL 신호 세기, hopping, 지연·손실 향후 과제) | 확인됨 | III절 3쪽, 5쪽, VII절 8쪽 |
| 규모 | "지연, 패킷 손실, 대역폭은 모형화하지 않았고 이를 향후 과제로 명시" | 수정 | 향후 과제 문장(8쪽)은 "latency or data packet loss"만 언급. 대역폭은 언급 없음 |
| 규모 | 기준선 2개(Pursuit, Preplanned), Campus에서 Preplanned 미실행 | 확인됨 | 6쪽 |
| 규모 | 반복 3회 평균(표준편차), 절제 지도 100개, 통계 검정 없음, 오차막대 그림 없음 | 확인됨 | 6~7쪽, 원문 전체에서 significance, confidence, seed 검색 시 해당 용어 없음, Fig. 5는 경로 시각화 |
| 규모 | 학습 시드 수, 학습 스텝 수, 칸 해상도 보고 없음 | 확인됨 | 원문 전체 검색(seed, resolution, cell size 무일치) |
| 규모 | 지표 정의, 성공 기준(196단계, 384단계), 실제 장비(Ouster 32, Doodlelab, 3.0 m, 25x10 m) | 확인됨 | 6~7쪽 |
| 규모 | 데이터 선별 서술(Pursuit는 99% 달성 실행만, IR2는 이상 분산 한 세트 포함) | 확인됨 | 6쪽 |
| 한계 | holonomic 가정, 지연·손실 모형, 하위 팀 만남, 3D 확장이 향후 과제 | 확인됨 | VII절 8쪽 |
| 관련성 | "본 연구는 외부 산업 지도" | 수정 | 프로젝트가 직접 생성한 산업형 합성 지도(단일 BSP 생성기, 학습 9장, 16대)로 교체, 통신과 알고리즘 서술도 지정된 문구로 교체 |
