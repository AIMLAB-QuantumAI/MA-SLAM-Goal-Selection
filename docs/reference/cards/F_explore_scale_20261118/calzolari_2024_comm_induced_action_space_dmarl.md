# Investigating the Impact of Communication-Induced Action Space on Exploration of Unknown Environments with Decentralized Multi-Agent Reinforcement Learning

## 서지
- 저자: Gabriele Calzolari, Vidya Sumathy, Christoforos Kanellakis, George Nikolakopoulos (Lulea University of Technology, Sweden) (p.1)
- 제목: Investigating the Impact of Communication-Induced Action Space on Exploration of Unknown Environments with Decentralized Multi-Agent Reinforcement Learning
- venue(학술지·학회 전체 이름): 게재처 확인하지 못함. arXiv 선공개본이다. arXiv 초록 페이지의 comments는 "28 pages, 11 figures, submitted to the Journal of Intelligent & Robotic Systems"로 투고 사실만 보이며 게재 여부는 확인하지 못했다. 문서의 "as defined by Springer" 문구는 이 투고 정보와 맞는다.
- 연도 / 권(호) / 쪽 / 월: 2024년 12월(arXiv 표기 28 Dec 2024) / 해당 없음 / 문서 28쪽 / 12월
- DOI 또는 arXiv ID: arXiv:2412.20075v1 [cs.RO] (p.1)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: `C:\AIMLAB\thesis\raw\Investigating the Impact of Communication-Induced Action Space on Exploration of Unknown Environments with Decentralized Multi-Agent Reinforcement Learning.md`, 같은 이름의 PDF(28쪽). 그림 6(p.14)과 그림 7(p.16)은 PDF 쪽을 렌더링해 열었다.
- 원문 형태: arXiv 선공개본(v1). 증거: 1쪽 "arXiv:2412.20075v1 [cs.RO] 28 Dec 2024", 출판사 머리글 없음, 저자 소속 각주와 "Springer" 문구는 투고 원고 서식으로 보임. 쪽 번호는 이 문서의 쪽이다.
- 서지 대조 상태(독립 검증으로 갱신): arXiv 초록 페이지 `https://arxiv.org/abs/2412.20075`로 제목, 저자 4명, 제출일 2024-12-28, comments를 확인했다. Crossref 제목 검색에서 이 제목의 게재본은 다시 검색해도 나오지 않았다. 같은 저자들의 관련 논문 두 편이 Crossref에 있으나 제목이 달라 같은 연구의 다른 판본인지는 확인하지 못했다: ICCAS 2024 "Decentralized Multi-Agent Reinforcement Learning Exploration with Inter-Agent Communication-Based Action Space"(DOI 10.23919/ICCAS63016.2024.10773383, 쪽 319-324, 2024-10-29)와 IROS 2024 "D-MARL: A Dynamic Communication-Based Action Space Enhancement for Multi Agent Reinforcement Learning Exploration of Large Scale Unknown Environments"(DOI 10.1109/IROS58592.2024.10801319, 2024-10-14). 게재 여부를 확인하지 못해 arXiv 선공개본 서지로만 `_part_F1.bib`에 올렸다.

## 문제 정의
동질 로봇 팀이 장애물이 있는 미지의 환경을 분산 방식으로 탐색할 때, 데이터 전송 제약(지연, 대역폭) 때문에 이동과 지도 공유를 번갈아 선택해야 하는 문제다. 목표는 지도화 효율을 높이고 탐색 중복을 줄이는 것이다(초록, 1절, p.1~4).

## 해결 방법과 핵심 아이디어
행동 공간을 이동 8방향, 정지, 통신(comm) 10개로 정의하고 통신 행동을 고른 에이전트가 근접 사슬로 이어진 같은 네트워크의 협업 지도 전체를 합집합으로 병합한다(2.4, 3.1, p.6~8). 관측은 3채널(에이전트 고유 지도, 협업 지도, 전송 지도) 50 x 50 입력이고 정책은 합성곱 1층과 완전연결 2층 CNN이다(3.2, 3.3, p.8~10). 최적화는 HAPPO, 공유 비평가다(p.8~9). 통신 보상을 다르게 구성한 4가지 연구 사례(Case 1은 통신 보상 없음, Case 2는 통신 보상 추가, Case 3은 직전 스텝 발견량으로 계수 pk 추가, Case 4는 통신 상대별 발견량 평균으로 계수 변경)를 비교한다(3.4, 3.5, p.11~13).

## 성능 기여
Gymnasium, 100개 시험 환경, 4대 에이전트(표 3, p.15).
- 90 % 탐색까지 필요한 스텝 수(평균, 표준편차): Case 1 557.00, 169.07, Case 2 487.04, 233.63, Case 3 511.00, 168.10, Case 4 454.33, 184.85. 본문은 Case 2와 4의 중앙값이 Case 1보다 100 스텝 넘게 낮다고 서술한다(p.15, 그림 7).
- 겹침 Jaccard 평균: Case 1 0.28(표준편차 0.07), Case 2 ~ 4는 0.25(0.05). 공유 정보량 D_shared: Case 1 475.50, Case 2 489.70, Case 3 0.00, Case 4 574.43. 강건성(성공적으로 탐색한 시험 환경 비율, 표에 "Value"로 표기): Case 1 0.60, Case 2 0.64, Case 3 0.79, Case 4 0.86.
- Gazebo, TurtleBot3 Burger 4대, 25 m x 25 m, 설정 4가지(표 5, p.23): 지도 커버율은 설정 1에서 Case 1 76.8 %, Case 2 37.7 %, Case 3 53.2 %, Case 4 91.4 %. 설정 2는 33.7, 34.4, 28.8, 52.2 %, 설정 3은 64.6, 15.5, 69.8, 38.9 %, 설정 4는 63.3, 75.8, 39.2, 50.2 %. 통신 보상 사례(Case 2~4)가 Case 1보다 낮은 칸이 많다. 4개 설정 x 3개 사례 = 12개 비교 중 Case 1보다 높은 칸은 5개(설정 1의 Case 4, 설정 2의 Case 2와 4, 설정 3의 Case 3, 설정 4의 Case 2)이고 낮은 칸은 7개(설정 1의 Case 2와 3, 설정 2의 Case 3, 설정 3의 Case 2와 4, 설정 4의 Case 3과 4)다(검증 시 표 5를 렌더링해 계산). 본문은 "모든 설정에서 통신을 보상한 정책이 Case 1보다 낫다"고 쓰지만(p.21) 표 5와 맞지 않는 부분이 있다. 같은 문단은 Case 4가 두 설정에서 더 높은 커버율을 낸다고도 쓰며 이는 표 5와 일치한다(설정 1, 2). 표 5의 커버율은 약 90 % 탐색 또는 첫 충돌 시점까지 돌린 결과의 값이다(p.21).
- 시뮬레이터 구현 간 차이를 저자가 인정한다. Gazebo 결과는 Gymnasium보다 덜 좋았다고 결론에 적었다(p.23~24).

## 평가 규모와 관행
- 환경·데이터의 종류: (1) 합성 격자 시뮬레이션(Gymnasium, PettingZoo Parallel API). 50 x 50 점유 격자에 무작위 장애물, 자유 칸은 연결. (2) Gazebo 11.10.2와 ROS2 Humble에서 25 m x 25 m 아레나와 직육면체 장애물 6개(그림 9, 5.3.1, p.18~19). 공개 데이터셋이나 실제 도면은 쓰지 않았다. "이 원고는 데이터 생성이나 분석을 보고하지 않는다"는 데이터 가용성 문구가 있다(p.25).
- 지도·시나리오 수와 분할: 학습은 장애물과 초기 위치가 다른 환경에서 수행(4절, p.13). 시험은 Gymnasium의 100개 환경(표 3 캡션, p.15)과 Gazebo의 설정 4개(시작 위치 4가지, 표 4, p.20). 학습, 검증, 시험의 구체적 분할 개수와 시험 환경이 학습 환경과 겹치는지는 확인하지 못함(5절 서두는 "학습 환경과 비슷하게 무작위로 생성한" 환경이라고만 서술, p.14).
- 지도 크기와 해상도: 50 x 50칸, 칸 변 0.5(표 2), 시야 r_d=1, 통신 r_c=5(표 2, p.14). 단위는 표에 없으며 Gazebo 25 m = 50칸 x 0.5 m와 일치해 m로 읽힌다(추정). 입력 3 x 50 x 50(p.10).
- 학습 데이터 규모: 에이전트 4, 에피소드 10,000, 에피소드당 200 스텝, 배치 1, 클립 0.2(표 2). 합 200만 스텝(그림 6의 가로축 최대 2.00 x 10^6과 일치, p.14). 학습률 5e-4, 에폭 5. Ubuntu 20.04.6, Core i9-13900K, RTX 4090(p.13). 학습 시간은 보고 없음.
- 에이전트 수: 학습과 시험 모두 4대(표 2의 n_a=4, 4절, 5절). 에이전트 수 변화 실험은 보고 없음.
- 통신 모형: 범위 기준 접촉. 통신 행동을 고른 에이전트가 서로의 통신 범위 안(정사각형 영역 반경 r_c) 또는 사슬로 연결되면 협업 지도 전체를 즉시 병합한다(2.4, p.6~7). 서두에서 지연과 대역폭 제약을 동기로 언급하지만(p.1) 지연, 손실, 대역폭 값은 모형에 없고 통신 열화를 단계적으로 평가하지 않는다. 통신의 효과는 보상 설계(Case 1은 통신 보상 없음)로만 비교한다. Gazebo에서는 ROS2 노드가 에이전트 동기화와 지도 교환을 담당한다(5.3.2, p.19~20).
- 비교 기준선: 같은 논문 안의 보상 사례 4개뿐이다. 학습하지 않는 휴리스틱(frontier 기반 등)과의 정량 비교는 원문에서 찾지 못함. 통신 행동 자체가 없는 정책도 비교하지 않았다(Case 1은 통신 행동을 두되 보상만 없음).
- 반복·시드: Gymnasium 100 환경(환경당 1회로 보이나 횟수는 적혀 있지 않음). Gazebo는 설정당 반복 횟수가 적혀 있지 않다(21쪽은 "after each batch of simulations"라고만 서술). 학습 시드 수는 보고 없음.
- 통계 보고: 표 3에 평균과 표준편차(100 환경). 그림 7은 상자도(에피소드 스텝 수 분포). 그림 6의 학습 곡선에는 음영대나 오차막대가 없다(렌더링으로 확인). 신뢰구간과 유의성 검정은 찾지 못함. 본문은 "Case 4의 중앙값이 현저히 낮다"고 쓰지만(p.16) 표 3의 평균 차이(454.33 대 557.00)에 대해 표준편차(184.85, 169.07)가 크다.
- 성능 지표: 90 % 탐색까지 걸린 스텝 수 n_steps(작을수록 좋음), 에이전트 고유 지도 사이 Jaccard 평균 J(식 14, 작을수록 중복이 적음), 통신으로 공유된 정보량 D_shared(클수록 효과적인 통신), 강건성(성공 환경 비율)(5.1, p.15).
- 보류 또는 일반화 평가: 학습과 같은 방식으로 생성한 새 무작위 환경과 Gazebo 아레나. 다른 지도 크기, 에이전트 수에서의 평가는 보고 없음.
- 실제 장비·실측: 실제 로봇 없음. Gazebo의 가상 TurtleBot3 Burger 4대, 슬램 툴박스(SLAM)로 만든 점유 격자를 정책 입력으로 변환(5.3.2, p.19~20). 이 판본에서 실제 무선 측정은 없다.

## 한계 및 후속 연구 과제
- 저자가 밝힌 한계: Gazebo에서는 Gymnasium보다 어려운 점이 관찰됨, 이후에는 실제 데이터, 정책 개선, 이질 에이전트를 다룰 계획(6절, p.23~24).
- 원문을 읽고 판단한 한계: 기준선이 자기 변형뿐이다. 표 3의 표준편차가 평균 차이에 비해 크다. Gazebo는 설정당 한 번으로 보이고 4개 설정에서 순위가 뒤바뀐다. 표 2의 단위와 시험 분할이 명시되지 않았다.

## 본 연구와의 관련성 및 차별점
- 관련 질문: 1과 3의 주변(통신을 행동으로 두는 제약, 같은 연결 성분 안에서 지도 병합).
- 같은 점: 근접 사슬로 이어진 같은 연결 성분 안에서만 지도를 합친다. 목표 선택 대신 격자 이동 행동을 쓴다는 점은 다르다.
- 다른 점: 50 x 50 합성 격자 한 종류, 4대 고정, 통신은 지도 전체의 즉시 병합(패킷, 손실, 대기열 없음), 기준선과 통계가 작은 규모. 본 연구의 프로젝트가 직접 생성한 산업형 합성 지도(단일 BSP 생성기, 학습 9장, 16대), 4~64대, 패킷 수준 통신(범위 20 m 이진 연결, 지도 칸만 전송)과 대응되는 항목은 없다. 알고리즘은 이 논문이 HAPPO이고 본 연구는 마스크 IPPO(PPO)다. 같은 저자들의 ICRA 2025 논문(`calzolari_2025_rl_exploration_explicit_comm_frontier.md`)도 통신을 행동 공간에 넣고 근접 사슬로 지도를 병합하는 유사한 구조를 쓴다(두 문서를 비교해 읽은 판단). 두 문서의 선후 관계와 IROS 2024, ICCAS 2024 논문과의 관계는 확인하지 못했다. ICRA 논문은 이 논문의 Case 2 보상을 선행 논문 [4]로 인용한다(ICRA 논문 4쪽).

## 검증 기록 (2026-11-18, 독립 검증)
검증 방법: `archive\papers` PDF를 `pymupdf`로 열어 14, 15, 16, 21, 23쪽을 렌더링해 표 2, 3, 5와 그림 6, 7을 눈으로 대조하고 나머지 쪽은 `sort=True` 텍스트 검색으로 확인했다. 서지는 arXiv 초록 페이지와 Crossref 제목 검색으로 대조했다. 확인 수준은 "원문 확인"을 유지한다.

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 저자, 제목, arXiv ID, 날짜, 원문 형태 | arXiv:2412.20075v1, 2024-12-28, 선공개본 | 확인됨 | PDF 1쪽 표기, `https://arxiv.org/abs/2412.20075` |
| venue | 확인하지 못함, Springer 계열 투고로 추정 | 수정(보강) | 초록 페이지 comments가 "submitted to the Journal of Intelligent & Robotic Systems". 게재 여부는 확인하지 못함 |
| Crossref에 게재본 없음, ICCAS 2024 논문 | 제목이 달라 같은 연구인지 모름 | 확인됨 | Crossref 제목 검색 재실행. 관련 논문으로 IROS 2024 D-MARL(10.1109/IROS58592.2024.10801319)도 있어 카드에 추가 |
| 문제 정의 | 데이터 전송 제약, 이동 대 지도 공유 | 확인됨 | 1쪽 초록 |
| 방법(행동 10개, 3채널 50 x 50 관측, 합성곱 1층+완전연결 2층, HAPPO, 공유 비평가) | 2.4, 3.1~3.3 | 확인됨 | 8쪽 관측, 10쪽 "convolutional layer ... two fully connected layers", 9~10쪽 |
| 네 가지 연구 사례의 정의(Case 1 통신 보상 없음, 2 추가, 3 pk에 직전 스텝 발견량, 4 pk에 통신 상대별 평균) | 3.4, 3.5 | 확인됨 | 12~13쪽 식 8~12 |
| 표 3 수치(n_steps, J, D_shared, 강건성) | 카드가 적은 모든 칸 | 확인됨 | 15쪽 표 3 렌더링 |
| 강건성의 정의(성공한 시험 환경 비율) | 표에 "Value"로 표기 | 확인됨 | 15쪽 5.1절 "ratio of the successfully explored arena over the total number of testing environments" |
| Case 2와 4 중앙값이 100 스텝 넘게 낮음 | p.15 | 확인됨 | 15쪽 본문, 16쪽 그림 7 상자도 |
| Gazebo 표 5 수치(4개 설정 x 4개 사례) | 카드가 적은 모든 값 | 확인됨 | 23쪽 표 5 렌더링 |
| "모든 설정에서 통신 보상 사례가 Case 1보다 높은 것은 아니다(설정 3에서 Case 2와 4, 설정 4에서 Case 3과 4가 낮음)" | 낮은 칸 4개만 열거 | 수정 | 표 5에서 12개 비교 중 낮은 칸은 7개(설정 1의 Case 2, 3, 설정 2의 Case 3 등 3개를 카드가 빠뜨림). 높은 칸은 5개 |
| 본문이 "통신 보상 정책이 Case 1을 모두 넘는다"고 쓴다 | p.21 | 확인됨 | 21쪽 "in all the setups the policies ... rewarding inter-agent communication adequately, outperformed the first study case" |
| 시뮬레이터 간 차이 인정(Gazebo 결과가 더 나쁨) | p.23~24 | 확인됨 | 21쪽 "However, ..."와 23~24쪽 결론 |
| Gymnasium 50 x 50, 장애물 무작위, 연결 보장 | 2절 | 확인됨 | 8쪽 이하, 표 2 |
| Gazebo 25 m x 25 m, 칸 0.5 m, 직육면체 장애물 6개 | 5.3.1 | 확인됨 | 18쪽 "25 m x 25 m and a cell size of l = 0.5 m", 19쪽 "six cuboids" |
| 설정 4가지의 시작 위치 | 표 4 | 확인됨 | 20쪽 표 4 |
| 표 2(n=50, l=0.5, r_d=1, r_c=5, n_a=4, n_e=10,000, n_s=200, n_b=1, ε=0.2) | 표 2 | 확인됨 | 14쪽 표 2 렌더링 |
| 학습률 5e-4, 에폭 5, i9-13900K, RTX 4090 | p.13 | 확인됨 | 13쪽 본문(5 x 10^-4) |
| 학습 곡선 가로축 최대 2.00 x 10^6, 음영대 없음 | 그림 6 | 확인됨 | 14쪽 그림 6 렌더링 |
| 단위 미표기(m로 추정) | 추정 | 확인됨 | 표 2에 단위 없음. 18쪽 25 m = 50칸 x 0.5와 일치 |
| 통신 모형(범위 기준, 지도 전체 병합, 지연·손실 값 없음) | 2.4 | 확인됨 | 본문 검색에서 latency, bandwidth는 동기 서술(1~2쪽)에만 나옴 |
| 기준선은 자기 변형 4개뿐 | 5절 | 확인됨 | 15~16쪽 |
| Gazebo 반복 횟수 | "설정당 한 번으로 보임" | 수정 | 21쪽은 "after each batch of simulations"라고만 서술. 횟수는 적혀 있지 않음 |
| 신뢰구간, 검정 없음 | 통계 보고 | 확인됨 | 표 3은 표준편차만. 그림 7은 상자도. 검정 용어는 본문에 없음 |
| 데이터 가용성 문구 | "데이터 생성이나 분석을 보고하지 않는다" | 확인됨 | 본문 말미 Data Availability |
| 관련성의 "본 연구의 외부 산업 지도" | 외부 산업 지도 | 수정 | 프로젝트 자체 합성 산업형 지도(단일 BSP 생성기, 학습 9장, 16대)로 교체, 알고리즘 차이 추가 |
