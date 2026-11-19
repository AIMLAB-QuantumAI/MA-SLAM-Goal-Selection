# Phase 1 문헌 조사 클러스터 A 색인 (_INDEX.md)

이 문서는 Phase 1 문헌 조사 클러스터 A (다중 로봇 경로 계획, 우선순위 계획, 목표 조율)의 카드 목록과 서지 상태 및 종합 분석을 정리한 색인이다.

## 1. 카드 목록 표

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 관련 열린 질문 | 한 줄 관련성 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| sharon_2015_cbs.md | Sharon et al. | 2015 | Artificial Intelligence | 원문 확인 | 게재본 | 질문 1 | 충돌 트리 기반 2계층 최적 MAPF 분할 탐색의 표준 기준선 |
| okumura_2023_lacam.md | Okumura | 2023 | AAAI | 원문 확인 | 게재본 | 질문 1 | 대규모 에이전트에 대한 게으른 제약 추가 실시간 MAPF |
| sartoretti_2019_primal.md | Sartoretti et al. | 2019 | IEEE RA-L | 원문 확인 | 게재본 | 질문 1, 2 | 강화학습과 전문가 모방학습을 결합한 부분 관측 분산 MAPF |
| damani_2021_primal2.md | Damani et al. | 2021 | IEEE RA-L | 원문 확인 | 게재본 | 질문 1, 2 | 구조화된 복도 관측과 평생 MAPF(LMAPF) 처리량 극대화 분산 정책 |
| silver_2005_cooperative_pathfinding.md | Silver | 2005 | AIIDE | 원문 확인 | 게재본 | 질문 1 | 시공간 예약 테이블(Reservation Table) 및 WHCA*의 원조 |
| erdmann_1987_on_multiple_moving_objects.md | Erdmann & Lozano-Perez | 1987 | Algorithmica | 원문 확인 | 게재본 | 질문 1 | 시공간 장애물 투영을 통한 우선순위 계획(Prioritized Planning)의 시초 |
| cap_2015_prioritized_planning_robots.md | Cap et al. | 2015 | IEEE T-ASE | 원문 확인 | 게재본 | 질문 1 | 목표점 대피 규칙 및 비동기 분산 우선순위 계획(ADPP)의 완전성 보장 |
| ma_2019_priority_based_search.md | Ma et al. | 2019 | AAAI | 원문 확인 | 게재본 | 질문 1 | 부분 우선순위 트리(PT) 탐색을 통한 고정 우선순위 휴리스틱 한계 극복 |
| atasever_2024_mapf_offline_rl_llm.md | Atasever et al. | 2024 | EUMAS / LNCS | 원문 확인 | 게재본 | 질문 1, 2 | Decision Transformer 오프라인 학습 및 동적 목표 변경 적응 LLM 협업 |
| burgard_2005_coordinated_multirobot_exploration.md | Burgard et al. | 2005 | IEEE T-RO | 원문 확인 | 게재본 | 질문 1, 3 | 프론티어 효용 할인 기반 다중 로봇 탐색 조율 및 제한 통신 분할 확장 |
| choi_2009_cbba_consensus_auctions.md | Choi et al. | 2009 | IEEE T-RO | 원문 확인 | 게재본 | 질문 1, 3 | 합의 기반 분산 경매(CBBA)를 통한 작업 충돌 해소 및 목표 양보 |
| dias_2006_market_coordination_survey.md | Dias et al. | 2006 | Proceedings of the IEEE | 원문 확인 | 게재본 | 질문 1, 3 | 시장 경제 및 경매 기반 다중 로봇 협력 조율 프레임워크 서베이 |
| gerkey_2004_mrta_taxonomy.md | Gerkey & Mataric | 2004 | IJRR | 원문 확인 | 게재본 | 질문 1 | 다중 로봇 작업 할당(MRTA)의 정식 3차원 분류학 및 OAP 근사 분석 |
| yamauchi_1998_frontier_multirobot_exploration.md | Yamauchi | 1998 | AGENTS | 원문 확인 | 게재본 | 질문 1 | 비조율 독립 프론티어 탐색의 원형이자 목표 중복 병목의 기원 |

## 2. 미확인 항목

현재 조사 범위 내에서 서지 데이터베이스로 실재를 입증하지 못했거나 원문을 전혀 열람하지 못하여 검증을 보류한 미확인 항목은 없다. 모든 인용 후보는 공식 출판 서지와 원문 대조를 완료하였다.

| 논문 제목 | 대상 저자 | 사유 |
| :--- | :--- | :--- |
| 해당 없음 | 해당 없음 | 모든 대상 논문의 서지 및 원문 확인 완료 |

## 3. 서지 미완 항목

14편의 모든 원문 확인 카드에 대해 DOI, 학술지 권/호/페이지/발행월 또는 학회 프로시딩 공식 서지 필드를 전부 검증하여 _verified.bib에 등록하였으므로 서지 미완 항목은 없다.

| 논문 제목 | 누락 필드 | 사유 |
| :--- | :--- | :--- |
| 해당 없음 | 없음 | 14편 전체 필수 서지 필드 확보 완료 |

## 4. 다른 클러스터와 겹쳐서 카드를 만들지 않은 논문 목록

작업 착수 시점(2026-11-18)에 다른 클러스터 폴더(B_learning, C_comm, D_tmc)를 점검한 결과, 중복 생성된 카드는 존재하지 않았다. 향후 클러스터 C(통신) 또는 클러스터 B(학습)에서 다룰 수 있는 Bahrami et al. (2024), Ge et al. (2025, Hermes), Lozano-Cuadra et al. (2025) 등은 통신 모형 및 표현 학습에 특화되어 있어 본 클러스터 A(조율 규칙, 우선순위 계획, MAPF)에서는 중복 카드를 생성하지 않고 제외하였다.

## 5. A 클러스터 종합

선행 연구 분석 결과, 본 연구가 제안하는 두 가지 조율 규칙(목표 양보, 통로 우선권)은 다중 에이전트 경로 탐색(MAPF), 우선순위 계획(Prioritized Planning), 다중 로봇 작업 할당(MRTA)의 핵심 원리를 능동 SLAM 환경에 맞추어 통합 경량화한 것임을 규명하였다.

첫째, 목표 양보 규칙은 Choi et al. (2009, CBBA)의 입찰 경합 해소 및 Gerkey and Mataric (2004)의 반복적 OAP 분산 탐욕 근사, 그리고 Burgard et al. (2005)의 프론티어 효용 할인 원리에 직접 대응한다. 기존 고전적 MAPF(Sharon et al., 2015; Okumura, 2023; Silver, 2005; Ma et al., 2019)는 목표가 불변으로 고정된 상태에서 경로 간 충돌 회피만을 다루는 반면, 본 연구의 목표 양보는 Yamauchi (1998) 방식의 비조율 프론티어 탐색이 유발하는 목표 중복 병목을 작업 할당 레벨에서 해결하는 본질적 차별점을 갖는다.

둘째, 통로 우선권(남은 경로 순으로 다음 칸 예약) 규칙은 Erdmann and Lozano-Perez (1987)의 우선순위 시공간 제약 투영과 Silver (2005)의 시공간 예약 테이블(Reservation Table) 개념을 시간 윈도우 1칸 및 통로 단위로 국소화한 반응형 예약 구조이다. 나아가 Cap et al. (2015)이 증명한 바와 같이 경로 우선순위가 명시적이지 않으면 좁은 복도에서 ORCA 등 반응형 기법이 필연적으로 교착에 빠진다는 점을 본 연구의 결정론적 통로 우선권이 직접 방어한다.

셋째, 통신 제한 환경에 관하여 확인한 결과, 고전적 MAPF 플래너(CBS, LaCAM, PBS, WHCA*)는 모두 중앙 집중식 무지연 무손실 완전 통신을 전제하고 있었다. 분산 강화학습(Sartoretti et al., 2019; Damani et al., 2021)은 무선 통신 없이 로컬 시야 관측에 의존하여 통신 두절에는 강건하나 상대 로봇의 목표나 통로 상태를 완벽히 시각 센싱할 수 있다는 비현실적 전제를 둔다. Burgard et al. (2005)과 Cap et al. (2015), Choi et al. (2009)이 통신 반경 분할 및 비동기 분산 메시지 교환을 다루었으나, 이들 역시 패킷 단편화, 전송 큐 오버플로, ACK 재전송 실패 등 실제 무선 네트워크 프로토콜 계층의 패킷 수준 열화를 직접 다룬 선행 연구는 확인하지 못함으로 확인되었다. 따라서 같은 연결 성분 내 계획 공유와 패킷 수준 통신 환경에서의 조율 규칙 평가는 알고리즘의 단순 적용 조건 차이를 넘어 통신-계획 결합 측면의 중요한 학술적 공백(Research Gap)임을 확인하였다.