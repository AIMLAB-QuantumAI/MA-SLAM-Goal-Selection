# Decentralized Multi-Robot Exploration With Probabilistic Peer Intent and Multi-Hop Plan Propagation

## 서지
- 저자: Saurbh Singh Jamwal, Nived Chebrolu, Shivaram Kalyanakrishnan
- 제목: Decentralized Multi-Robot Exploration With Probabilistic Peer Intent and Multi-Hop Plan Propagation
- venue(학술지·학회 전체 이름): arXiv preprint (cs.RO). 게재본은 이번 검증에서 찾지 못함
- 연도 / 권(호) / 쪽 / 월: 2026년 / 해당 없음 / 8쪽(원문 쪽 번호 기준, 카드의 "9쪽"은 수정) / 9월(arXiv 제출 2026-09-19)
- DOI 또는 arXiv ID: arXiv:2609.22726
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: 서지 독립 확인: https://export.arxiv.org/api/query?id_list=2609.22726 (제목 "Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation", 저자 Saurbh Singh Jamwal, Nived Chebrolu, Shivaram Kalyanakrishnan, 제출 2026-09-19로 원문 첫 쪽 arXiv 표기 2609.22726v1 19 Sep 2026과 일치. 저자명 철자 "Saurbh"는 arXiv 목록 표기). 로컬 원문: C:\AIMLAB\thesis\raw\Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation.md (PDF: archive/papers/Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation.pdf)
- 원문 형태: arXiv 선공개본 (증거: 원문 1쪽 "arXiv:2609.22726v1 [cs.RO] 19 Sep 2026", 출판사 머리글 없음)

## 문제 정의
분산 MCTS 기반 탐색 틀(DMCE)에서 동료의 계획을 반영하는 방식에 두 가지 한계가 있다고 서술한다(Introduction, PDF 1쪽). 이 논문은 이를 확률적 동료 의도(PPI)와 멀티홉(MH) 계획 전파라는 두 확장으로 다룬다. 통신은 기회적이고 범위가 제한되며 전역 연결망이 없는 간헐 연결을 가정한다(III-B, PDF 3쪽).

## 해결 방법과 핵심 아이디어
1. 기준선 DMCE(IV-A, PDF 3쪽): 각 로봇이 독립적으로 MCTS를 수행하고 통신 범위 안 동료의 계획 궤적만 반영한다.
2. PPI(IV-B, IV-C, PDF 3~4쪽): 수신된 동료 경로의 점들 사이를 가우시안 형태의 연속 확률장으로 바꾸고(공간 폭 σ, 미래 단계 감쇠 λ_s, 시간 제한 T_c), MCTS 보상에 PPI 노출 항 λ_PPI·C_PPI를 페널티로 넣는다(식 (9) 근방 서술, PDF 4쪽).
3. MH(IV-D, PDF 4쪽): 각 로봇이 자신의 궤적과 이전에 받은 동료 계획을 함께 전달해 연속된 통신 조우를 통해 퍼지게 한다. 원 출처 식별자와 생성 시각을 유지하고 오래된 계획은 같은 타임아웃 T_c로 버린다.

## 성능 기여
- 환경과 설정(V-A, PDF 4쪽): Open, Forest, Urban, Tunnel 4종, 5대(Table I)와 12대 실험, 10회 독립 실행 평균(표준편차 보고), 실행 시간 450 s 제한, 센서 반경 8 m, λ_PPI=1, σ=1, DMCE는 15 m LOS 통신 제약. 비교 대상은 MCTS(Uncoord.), RRT, MMPF, DMCE, DMCE-Global(전역 계획 공유 참고), 학습 기반 MARVEL이다(V-B, PDF 4쪽).
- 결과 서술(V-B, PDF 4쪽): DMCE 대비 환경에 따라 커버리지 시간과 중복 탐색 사이의 교환이 다르다. PPI는 Open에서 중복을 크게 줄이고 Forest에서 커버리지 시간을 개선한다.
- 통신 부하(V-E, Table III, N=5, PDF 6~7쪽): 직렬화 ROS 페이로드 속도는 DMCE 46.61~78.11 kB/s, PPI+MH 230.66~342.37 kB/s. PPI+MH가 처리한 원천 계획의 26.15~54.15%가 릴레이로 수신됐다.
- 지식 분포(Table IV, N=5, T95, PDF 7쪽): Urban에서 최소 정보 로봇의 지식(Worst K.)이 76.30%에서 87.86%로, 격차(Gap)가 18.66%에서 7.61%로 줄었다. Open에서는 Worst K. 61.98%에서 71.97%, 격차 24.84%에서 14.07%. 반면 Forest는 Worst K. 64.10%에서 56.15%, 격차 13.65%에서 21.25%로 나빠졌고 Tunnel은 격차가 18.77%에서 21.37%로 커졌다.
- 비가산성(V-D, PDF 5쪽): Tunnel, N=12에서 T95가 DMCE 106.4 s, PPI 99.4 s, MH 89.6 s인데 PPI+MH는 108.7 s로 오히려 늘었다.
- 매개변수 민감도(V-F, Table V, VI, PDF 7쪽, Forest, N=5): λ_PPI 효과는 단조적이지 않으며 λ_PPI=2에서 평균 T95와 중복이 가장 낮다(T95 97.4 s). σ는 하나의 값이 T90, T95, 중복을 동시에 최소화하지 않는다.
- 하드웨어(V-G, PDF 7~8쪽): TurtleBot3 3대, LiDAR 유효 반경 1.5 m, 실내 환경에서 계획 교환과 분산 탐색이 수행됨을 시연한다. 정량 지표는 확인하지 못했다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계(VI, PDF 8쪽): (1) 공간적 의도 표현은 중복 탐색과 필요한 공유 통과 영역 탐색을 구분하지 못한다(PPI 페널티를 줄이거나 릴레이 계획을 PPI에서 제외해도 해결되지 않았다. 위상 또는 목표 수준 의도 필요). (2) 멀티홉은 통신 부하를 늘린다(홉 인지 릴레이 선택, 궤적 압축, 통신 예산 제한 전파를 향후 과제로 든다). (3) 하드웨어 검증이 동종 TurtleBot3 3대에 한정되며 더 큰 팀과 이종 플랫폼 평가가 필요하다.
원문 검토 기반 한계: 멀티홉은 궤적을 교환하며 점유 격자를 교환하지 않는다고 서술하므로(V-E) 계획 정보와 지도 정보가 다른 효과를 낸다. 패킷 손실이나 재전송을 다루는 줄은 찾지 못했다.

## 본 연구와의 관련성 및 차별점
질문 1, 3과 관련되는 것으로 보인다(추정).
(a) 통신 모형: 15 m LOS 범위 통신과 연속 접촉을 통한 멀티홉 전달(릴레이). 패킷 수준 손실 모형은 찾지 못했다.
(b) 강건성 획득 계층: 계획 및 의도 공유 계층(PPI와 MH).
(c) 단계적 열화 평가: 전송률이나 손실률 단계 평가는 찾지 못했다.
질문 1 관련(추정): 동료의 계획에 페널티를 주어 겹침을 피하는 방식은 덧붙이는 조율 규칙의 한 사례로 볼 수 있고, 저자 스스로 좁은 통로에서 공간 의도만으로는 불필요한 회피와 필요한 통과를 구분하지 못한다고 서술한다는 점은 통로 우선권 설계와 맞닿는 것으로 보인다(추정). 질문 2 관련(추정): 학습 기반 MARVEL과의 비교가 포함되어 있다(결과 표 수치는 이 카드에서 확인하지 못함). 차이(추정): 본 연구는 연결 성분 안 공유와 패킷 수준 모형, 학습 정책이 다르다.

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지: 쪽 수 | 9쪽 | 수정 | 원문 쪽 번호 기준 8쪽(PDF 8쪽까지 본문) |
| arXiv ID, 제목, 저자 | 2609.22726 | 확인됨 | arXiv 목록 열람, 원문 1쪽 arXiv 표기 일치 |
| 환경 4종, 5대/12대, 10회 | 확인됨 | 확인됨 | V-A, PDF 4쪽 |
| Table III 수치 | 46.61~78.11, 230.66~342.37, 26.15~54.15% | 확인됨 | PDF 6~7쪽 |
| Table IV Urban 76.30→87.86, 18.66→7.61, "11.56%p, 11.05%p" | Urban | 확인됨 | PDF 7쪽(본문 11.56, 11.05) |
| 팀 지식 균일성 향상 | Urban만 인용 | 수정 | Forest와 Tunnel에서는 Worst K.와 Gap이 악화(표 값 추가) |
| "실기 검증 안정적 구동 실증" | 서술 | 수정 | 원문 "feasibility" 시연, 정량 지표 없음 |
| 저자가 밝힌 한계 | "병목에서 멀티홉이 통로 기피 유발, 지형 적응 제어" | 수정 | 원문은 공간 의도가 중복과 필요한 통과를 구분 못함, PPI+MH가 가산적이지 않음(Tunnel N=12에서 108.7 s) |
| λ_PPI "병목 통로에서의 불필요한 회피 억제" | Section IV-F, Table V | 삭제 | Table V는 민감도 분석이며 비단조적. 회피 억제 목적 서술은 근거 없음 |
| "통신 반경 r_comm" | 서술 | 수정 | 원문은 DMCE 15 m LOS 통신 제약 서술 |
| "기존 DMCE와 비교" | 서술 | 수정 | 비교 대상에 MCTS, RRT, MMPF, DMCE-Global, MARVEL이 포함됨 |
| "대용량 점유 격자는 전파하지 않으므로 전역 지도 불일치" | 원문 검토 | 수정 | 원문 V-E가 궤적을 교환하고 격자를 교환하지 않는다고 서술 |
