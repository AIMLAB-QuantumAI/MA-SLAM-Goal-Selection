# Intermittent Rendezvous Plans With Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration

## 서지
- 저자: Alysson Ribeiro da Silva, Luiz Chaimowicz
- 제목: Intermittent Rendezvous Plans With Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration
- venue(학술지·학회 전체 이름): Proc. IEEE International Conference on Advanced Robotics (ICAR)
- 연도 / 권(호) / 쪽 / 월: 2025년 / 147--154쪽 / 12월
- DOI 또는 arXiv ID: DOI 10.1109/ICAR65334.2025.11338679 (arXiv:2511.12237)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: 서지 독립 확인: https://api.crossref.org/works/10.1109/ICAR65334.2025.11338679 (제목, 저자 2명, 2025 IEEE International Conference on Advanced Robotics (ICAR) 논문집, 147-154쪽, 게시 2025-12-02 일치), https://export.arxiv.org/api/query?id_list=2511.12237 (제목, 저자 일치, 코멘트 "9 pages, 9 figures, International Conference on Advanced Robotics"). 개최지와 기간: 아르헨티나 산후안, 2025-12-02~05(https://ras.papercept.net/conferences/conferences/ICAR25/program, https://www.proceedings.com/83921.html 검색 결과 열람). 로컬 원문: C:\AIMLAB\thesis\raw\Intermittent Rendezvous Plans with Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration.md (PDF: archive/papers/Intermittent Rendezvous Plans with Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration.pdf)
- 원문 형태: arXiv 선공개본 (증거: 원문 1쪽 "arXiv:2511.12237v1 [cs.RO] 15 Nov 2025", 쪽 번호 1부터 시작, 출판사 머리글 없음)

## 문제 정의
통신 제약과 간헐 연결 아래의 다중 로봇 탐색(MRE-CCIC)을 다룬다. 저자의 이전 연구는 계획 일정을 생성하지만 최적 계획을 만들지 못하고 현실적 궤적을 고려한 계획 추종 기구가 없었다고 서술한다(Abstract, PDF 1쪽). 이번 연구는 랑데부 계획을 MILP로 생성하고 이를 따르는 정책(RTUS)을 제안한다.

## 해결 방법과 핵심 아이디어
1. MILP 랑데부 계획(IV장, PDF 3~5쪽): 랑데부 잠금(lock)과 최신 할당 행렬 등으로 작업 할당을 선형 MILP로 정식화한다.
2. 탐색 정책(IV-E, PDF 5쪽): 랑데부 추종 정책과 순진한(naive) frontier 탐색의 두 부분이다. 로봇은 전역 시계를 공유하고, 현재 작업 시간 동안 frontier를 탐색하다가 시간이 되면 랑데부 지점으로 가서 정보를 교환하고 하위 팀의 랑데부 위치를 갱신한다. 우연히 다른 로봇을 만나면 지도를 공유한다. 통신 범위 안 로봇은 같은 frontier를 가지며 고유 정수 식별자로 효용 순서에서 자기 frontier를 고르는 우선순위 방식이 있다(PDF 5쪽).
3. RTUS(IV-F, PDF 5쪽): ΔT_window = T_rendezvous - T_current, H = ΔT_window - T_path (T_path는 경로 길이를 기대 속도로 나눈 값)를 매 시간 단계 계산하고, H ≤ 0이면 다음 랑데부 지점으로 이동을 시작한다. 이는 랑데부 지점 대기 시간을 줄이는 것이 목적이다.

## 성능 기여
- 환경(VI-A, PDF 6쪽): ROS Gazebo, 약 65000 m², Pioneer 로봇 3대(2D LiDAR 반경 100 m), 랑데부 5회, 임무 시간 30(+5/-5)분. 완전한(perfect) 오도메트리를 사용한다. 비교 대상은 저자의 이전 방법 Silva2024다.
- 랑데부 달성 시각(VI-B, Fig. 6, PDF 7쪽): 제안 방법은 약속된 위치에서 수 초 이내 오차로 시간 내 만났고, Silva2024는 랑데부 4, 5에서 타임아웃이 났다.
- 평균 대기 시간(VI-C, Fig. 7, PDF 7쪽): 제안 방법은 모든 랑데부에서 대기가 수 초 규모이고, Silva2024는 할당된 로봇이 모두 도착하기까지 1분 넘게 걸렸다.
- 탐색 면적(VI-D, Fig. 8, 9, PDF 7쪽): 30분 동안 두 방법 모두 약 27000 m²를 탐색해 같은 수준이며, 저자는 제안 방법이 더 적게 탐색할 것으로 예상했으나 그렇지 않았다고 서술한다.
- 반복 횟수와 통계 검정은 해당 줄에서 확인하지 못했다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계(VII, PDF 8쪽): MIP 정식화가 로봇 수에 확장이 잘 안 되어 더 큰 팀에는 실행 불가능하며, 에너지 제약을 다루지 않고, 완전한 오도메트리를 써서 실제 로봇 통합에서 문제가 생길 수 있다. 또한 탐색 과제에서 최적 방문 순서를 구하는 것은 불가능하다고 서술한다.
원문 검토 기반 한계: 통신은 통신 범위 안 접촉 모형이며, 패킷 수준(전송 속도, 큐, 손실)을 다루는 줄은 찾지 못했다.

## 본 연구와의 관련성 및 차별점
질문 1과 3에 관련되는 것으로 보인다(추정).
(a) 통신 모형: 통신 범위 안일 때 지도를 공유하는 간헐 연결 모형(IV-E).
(b) 강건성 획득 계층: 상위 계획과 일정 계층(MILP 랑데부 계획, H ≤ 0 규칙).
(c) 단계적 열화 평가: 통신 속도나 손실률을 바꾼 평가는 찾지 못했다.
질문 1 관련(추정): IV-E의 "통신 범위 안 로봇은 같은 frontier를 가지고 고유 식별자로 서로 다른 frontier를 고르는" 우선순위 방식은 공유된 계획을 쓰는 조율 방식의 한 사례로 보인다. 차이(추정): 본 연구는 통신 범위가 아니라 패킷 수준 연결 성분 공유와 학습 정책이 다르다.

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지: 학회명, 쪽, 월 | ICAR, 147-154, 12월 | 수정 | Crossref: 2025 IEEE ICAR 논문집, 147-154쪽, 게시 2025-12-02. 개최지는 San Juan, Argentina, 2025-12-02~05로 확인(위 URL) |
| arXiv ID, 원문 형태 | arXiv:2511.12237, 선공개본 | 확인됨 | 원문 1쪽 표기, arXiv 목록 열람 |
| 65000 m², Pioneer 3대, 100 m 라이다, 30분 | 확인됨 | 확인됨 | VI-A, PDF 6쪽(65,000이 아니라 65000 표기, 임무시간 30(+5/-5)분) |
| 랑데부 5회 | 확인됨 | 확인됨 | PDF 6쪽 |
| 기존 방식 4, 5회차 타임아웃, 제안은 "완벽히 정시" | Fig. 6 | 수정 | 원문은 수 초 이내 오차로 시간 내 만남. "완벽히"는 삭제 |
| H = ΔT_window - T_path ≤ 0 | Algorithm 1 | 확인됨 | 식 (5), (6), PDF 5쪽 |
| 평균 대기 시간 "대폭 단축" | Fig. 7 | 수정 | 수 초 vs 1분 이상으로 구체화 |
| 탐색 면적 "지속 확장, 스티칭 성공" | Fig. 8, 9 | 수정 | 원문은 기존 방법과 동일한 약 27000 m², 맵 스티칭은 Fig. 9 |
| 저자가 밝힌 한계 | 계산 복잡도, 에너지, 오도메트리 | 확인됨(보완) | PDF 8쪽. 배터리 문구는 에너지 제약으로 정정 |
| "정상 작동 전제" 문장 | 원문 검토 | 확인됨 | VI-B "nothing abnormal happens" |
| 관련성 "보장한다" | 정보 교환을 보장 | 삭제 | 근거 없음, 서술 완화 |
| 절 번호 | Section III~V, V-E | 수정 | 원문 절 번호로 교체(IV-E, IV-F) |
