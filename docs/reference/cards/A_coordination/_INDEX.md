# Phase 1 문헌 조사 클러스터 A 색인 (_INDEX.md)

클러스터 A는 다중 로봇 경로 계획, 우선순위 계획, 목표 조율에 관한 카드 14장이다. 이 색인은 2026-11-18 독립 검증(원문 대조와 Crossref 서지 대조) 결과를 반영해 갱신했다. 작성자 원본은 `docs/reference/cards/_orig_unverified_20261118/A_coordination/`에 보존되어 있다. 검증에서 원문에 없는 수치와 서지가 여러 카드에서 발견되어 삭제 또는 수정했으며 상세는 각 카드 맨 아래 "검증 기록"에 있다.

## 1. 카드 목록 표

쪽 번호는 카드마다 원문 형태에 따라 다르다. arXiv 선공개본과 저자 원고는 그 문서의 쪽 번호이고 학술지 쪽이 아니다.

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 관련 열린 질문 | 한 줄 관련성 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| sharon_2015_cbs.md | Sharon et al. | 2015 | Artificial Intelligence 219 | 원문 확인 | 게재본 | 1 | 충돌 트리 기반 2단계 최적 MAPF 탐색이며 목표는 입력으로 고정됨 |
| okumura_2023_lacam.md | Okumura | 2023 | AAAI 2023 | 원문 확인 | arXiv 선공개본 | 1 | 대규모 실시간 준최적 MAPF이며 좁은 복도가 약점으로 분석됨 |
| sartoretti_2019_primal.md | Sartoretti et al. | 2019 | IEEE RA-L 4(3) | 원문 확인 | arXiv 선공개본 | 2 | 강화학습과 모방학습을 결합한 분산 MAPF 정책(10x10 시야, 5개 행동) |
| damani_2021_primal2.md | Damani et al. | 2021 | IEEE RA-L 6(2) | 원문 확인 | arXiv 선공개본 | 1, 2 | 복도 규약을 지도 손실로 학습하는 분산 평생 MAPF |
| silver_2005_cooperative_pathfinding.md | Silver | 2005 | AIIDE 2005 | 원문 확인 | 게재본으로 보이나 증거 약함(저작권 문구만 있음) | 1 | 시공간 예약 테이블과 WHCA* |
| erdmann_1987_on_multiple_moving_objects.md | Erdmann, Lozano-Perez | 1987 | Algorithmica 2 | 원문 확인 | 게재본 | 1 | 우선순위를 주고 한 물체씩 시공간에서 계획하는 방식 |
| cap_2015_prioritized_planning_robots.md | Cap et al. | 2015 | IEEE T-ASE 12(3) | 원문 확인 | arXiv 선공개본 | 1, 3 | 우선순위 계획의 완전성 조건, 비동기 분산 구현, 메시지 유실이 있는 UAV 배치 |
| ma_2019_priority_based_search.md | Ma et al. | 2019 | AAAI 2019 | 원문 확인 | arXiv 선공개본 | 1 | 우선순위 순서 공간을 탐색하는 PBS와 우선순위 계획의 한계 정리 |
| atasever_2024_mapf_offline_rl_llm.md | Atasever et al. | 2026 (게재), arXiv 2025 | EUMAS 2026 (LNCS 장) | 원문 확인 | arXiv 선공개본 | 2 | Decision Transformer 오프라인 학습과 LLM 안내를 쓰는 MAPF |
| burgard_2005_coordinated_multirobot_exploration.md | Burgard et al. | 2005 | IEEE T-RO 21(3) | 원문 확인 | 저자 원고(게재본 증거 없음) | 1, 3 | 프런티어 효용 감산 기반 다중 로봇 탐색 조율, 통신 범위 제한 시 하위 팀 조율 |
| choi_2009_cbba_consensus_auctions.md | Choi et al. | 2009 | IEEE T-RO 25(4) | 원문 확인 | 게재본 | 1, 3 | 입찰과 합의 기반 분산 과제 할당, 시변 네트워크와 비동기 수렴 분석 |
| dias_2006_market_coordination_survey.md | Dias et al. | 2006 | Proceedings of the IEEE 94(7) | 초록만 확인 | 기타(기술 보고서 CMU-RI-TR-05-13) | 1, 3 | 시장 기반 다중 로봇 조율 서베이(읽은 절만 대조) |
| gerkey_2004_mrta_taxonomy.md | Gerkey, Mataric | 2004 | IJRR 23(9) | 원문 확인 | 저자 원고(게재 전 판, 기술 보고서 CRES-03-013) | 1 | 과제 할당 문제의 3축 분류와 최적화 문제 대응 |
| yamauchi_1998_frontier_multirobot_exploration.md | Yamauchi | 1998 | AGENTS 1998 | 원문 확인 | 게재 승인 원고("To appear" 문구) | 1 | 가장 가까운 프런티어로 독립 이동하는 다중 로봇 탐색, 같은 프런티어로 몰리는 한계 명시 |

원래 색인은 14편 전부 "원문 확인, 게재본"이었다. 검증 후 확인 수준은 원문 확인 13편, 초록만 확인 1편(Dias)이며 원문 형태가 게재본인 것은 Sharon, Erdmann, Choi 3편(Silver는 증거가 약함)이다.

## 2. 미확인 항목

이번 검증에서 서지 데이터베이스로 존재를 확인하지 못한 카드는 없다. 14편 모두 Crossref에서 제목과 저자가 일치하는 DOI를 확인했다.

| 논문 제목 | 대상 저자 | 사유 |
| :--- | :--- | :--- |
| 해당 없음 | 해당 없음 | |

## 3. 서지 미완 항목

`_verified.bib`에는 14편 모두 남겼다. 다만 다음 필드는 독립 출처로 확인하지 못했거나 확인 수준이 낮아 주의가 필요하다.

| 논문 | 확인하지 못한 필드 또는 주의 | 사유 |
| :--- | :--- | :--- |
| Atasever et al. | LNCS 권 번호 | Crossref 레코드에 volume 없음. bib에는 권 번호를 넣지 않음. 원래 카드의 "LNCS 15380, EUMAS 2024, 18--34쪽"은 틀렸고 Crossref 기준 EUMAS 2026, 20--36쪽 |
| Sharon et al. | 호 번호 | Crossref에 issue가 없음(권 219만 있음) |
| Okumura, Ma, Silver, Yamauchi | 개최지와 개최월 | Crossref에는 없고 웹 검색 결과 요약과 원문 문구로 확인. 열어 본 주소는 각 카드에 적음. 사람이 최종 원고 작성 전에 출판사 페이지로 재확인하는 것을 권장 |
| Dias et al. | 게재본 내용 | 로컬 원문이 기술 보고서이므로 Proc. IEEE 게재본의 내용은 읽지 못함. 서지 필드는 Crossref로 확인 |

## 4. 다른 클러스터와 겹쳐서 카드를 만들지 않은 논문 목록

작성자 원본은 작업 시점에 다른 클러스터 폴더를 점검해 중복이 없었다고 기록했다. 이번 검증에서는 이를 다시 확인하지 않았다. 작성자 원본이 클러스터 B와 C 후보로 언급한 Bahrami et al. (2024), Ge et al. (2025), Lozano-Cuadra et al. (2025)는 이번 검증에서 서지를 확인하지 않았으므로 인용 근거로 쓰지 않는다.

## 5. A 클러스터 종합

이 절은 원문을 대조해 확인한 카드 내용과 그 해석을 구분해 쓴다. 우리 연구와의 대응은 모두 추정이다.

**목표 조율 방식의 비교(카드로 확인한 사실).** Yamauchi (1998)는 가장 가까운 프런티어로 독립 이동하는 방식이 같은 프런티어로 몰릴 수 있음을 저자가 한계로 밝혔다(Sec. 4). Burgard et al. (2005)은 이미 배정된 목표 주변 프런티어의 효용을 감산하는 순차 탐욕 배정을 제시하고 통신이 닿는 하위 팀 안에서 같은 알고리즘을 적용한다(Sec. II). Choi et al. (2009)은 입찰값에 대한 합의로 과제 충돌을 해소하고 시변 네트워크에서의 수렴 조건을 분석한다(Sec. VI). Gerkey and Mataric (2004)과 Dias et al. (2006, 기술 보고서판 일부)은 과제 할당의 분류와 시장 기반 접근의 개관을 제공한다. 이 폴더의 카드 범위에서 "남은 경로가 짧은 쪽이 목표를 유지하고 다른 쪽이 다시 고르는" 규칙과 정확히 같은 규칙은 발견하지 못했다. 우리 목표 양보 규칙이 위 방식들과 같은 문제를 다른 방식으로 푸는 것으로 보인다는 것은 추정이다.

**경로 조율(우선순위 계획과 예약)에 대한 카드 내용.** Erdmann and Lozano-Perez (1987), Silver (2005), Cap et al. (2015), Ma et al. (2019)는 우선순위나 시공간 예약으로 앞선 로봇의 경로를 뒤 로봇의 제약으로 쓰는 계열이며, Cap et al.은 우선순위 계획이 일반적으로 불완전하고 끝점 사이 이동 같은 조건에서 완전성이 보장됨을 보인다. Sharon et al. (2015), Okumura (2023)는 목표가 입력으로 고정된 MAPF이다. Okumura는 좁은 복도에서 성능이 낮아지는 사례를 분석한다(Sec. 4.4). 우리 통로 우선권이 이 계열과 같은 상황을 다룬다는 것은 추정이며, 알고리즘 수준의 같음과 다름은 이 카드들만으로 판정하지 않는다.

**학습 기반 분산 정책에 대한 카드 내용.** Sartoretti et al. (2019)와 Damani et al. (2021)은 모방학습, 보상의 blocking 벌점, 복도 규약 지도 손실로 분산 정책을 훈련한다. Atasever et al. (2026)은 오프라인 학습과 LLM 안내를 쓴다. 이들은 우리 열린 질문 2의 후보 요인과 관련되는 것으로 보이나(추정), 우리 행동 공간과 목표 칸 선택 설정과는 다르다.

**통신 모형에 대한 카드 내용.** 이 폴더의 14장 카드에서는 패킷 단편화, 전송 대기열, ACK, 재전송을 모형화한 조율 규칙 연구를 발견하지 못했다. 이번 검증에서 이를 위한 별도의 웹 검색은 하지 않았으므로 그 이상의 부재 주장은 하지 않는다. 다만 다음 사실은 확인했다. Burgard et al.은 통신 범위로 모형화하고 환경 최대 거리의 30%이면 무제한 통신과 같은 성능이라고 보고한다(Sec. IV-D). Choi et al.은 링크가 시간에 따라 변하는 네트워크에서 수렴 조건을 분석한다(Sec. VI-C). Cap et al.은 메시지 전달이 보장되지 않는 무선 링크를 쓰는 UAV 배치에서 궤적을 주기적으로 재방송해 대응한다(Sec. VI). 이 선행 사례들은 우리 질문 3과 비교할 수 있는 출발점으로 보인다(추정).
