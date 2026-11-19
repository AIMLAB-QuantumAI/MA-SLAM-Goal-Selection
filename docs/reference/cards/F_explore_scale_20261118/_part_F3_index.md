# 작업 F3 색인: 다중 로봇 탐색 연구의 데이터 종류, 규모, 구성 (2026-11-18, 독립 검증 반영)

각 카드 맨 아래 `## 검증 기록 (2026-11-18, 독립 검증)`에 원문 대조 결과가 있다. 보고서는 `_VERIFICATION_REPORT_F3.md`.

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 한 줄 요약 |
|---|---|---|---|---|---|---|
| dong_2024_graph_voronoi_mr_dtg.md | Dong et al. | 2024 | IROS 2024 (Crossref 확인) | 원문 확인 | arXiv 선공개본 v1 | Gazebo 미로 2개, UAV 3~10대, 10회 평균 ± 표준편차, 통신은 이상적 실시간(MB 단위 통신량 측정), RACER 1개와 비교 |
| yan_2026_c2_explorer.md | Yan et al. | 2026 | 확인하지 못함(arXiv만) | 원문 확인 | arXiv 선공개본 v1 | MARSIM 장면 3개, UAV 2~4대, 10회, 범위 기준 통신(5, 10, 15 m, 무한대 단계 평가), RACER와 FAME 비교 |
| psomiadis_2025_map_compression_exploration.md | Psomiadis et al. | 2025 | Distributed Autonomous Robotic Systems: 17th International Symposium, Springer(Crossref 책 레코드, 개최지·월 미확인) | 원문 확인 | arXiv 선공개본 v2 | 64 x 64 격자 지도 1개, 센서 1~3대, 100회 평균(분산 없음), 통신은 비트 수 계산, 목표는 Actor 도달 비용 |
| yao_2026_mobility_budget_submodular.md | Yao et al. | 2026 | arXiv(댓글란: IROS 2026 SeMaNa Workshop 채택) | 원문 확인 | arXiv 선공개본 v1 | 격자 세계와 HERCULES 시뮬레이터, 로봇 4~5대, 3~10회, 95% 신뢰구간, 조율 규칙 5개 비교, 신뢰구간 겹침을 저자가 명시 |
| cesare_2015_limited_comm_battery.md | Cesare et al. | 2015 | ICRA 2015 (Crossref 확인) | 원문 확인 | 확인하지 못함(머리글 없는 저자 원고로 추정) | 지도 2장, 로봇 2~8대, 점마다 200회 평균 ± 표준오차, 통신 수치 없음, 실기 2대 시연 |
| wang_2025_multirobot_exploration_survey.md | Wang et al. | 2025 | 확인하지 못함(arXiv만) | 원문 확인(부분, 설문) | arXiv 선공개본 v3 | 설문. 평가 환경·데이터셋·규모를 정리한 절은 전체 키워드 검색에서도 없음. 학습 기반 방법의 행동 공간과 일반화 문제, 통신 제약 분류를 서술 |

6편 모두 카드를 만들었다. 미확인 항목은 없다.

## 읽지 못한 절
- 설문(wang_2025): Sec. III 위치 추정과 지도 병합, IV-A의 목표 생성 일부와 과제 할당·운동 계획, VI-B 세부 시스템 설명, 참고문헌은 정독하지 않았다. 독립 검증에서 36쪽 전체를 키워드로 검색해 평가 환경이나 규모를 정리한 서술이 없음을 다시 확인했다(전수 정독은 아님).
- 나머지 5편: 본문 전체를 읽음. 부록 없음.

## 확인하지 못한 항목 (카드에 "확인하지 못함"으로 기록, 독립 검증 후에도 유지)
- 지도 해상도·복셀 크기: dong, yan, psomiadis(미터 크기와 셀 해상도), yao, cesare.
- 장면·지도의 출처와 생성 방법: dong, yan, psomiadis, yao(격자 세계), cesare.
- 통신의 지연, 손실률, 대역폭 값: dong, yan(범위 값은 있음), psomiadis, yao, cesare. 모두 원문에서 값을 찾지 못함.
- 시드 수: 6편 모두 서술 없음(반복 횟수만 있음).
- Cesare: 배터리 수준 단위, 시뮬레이터 이름. 증가 막대는 그림 값 역산상 상대 증가율로 보이나 추정이다.
- Yao: 워크숍의 정식 이름과 쪽, 유의성 검정 이름. 인용된 HERCULES(arXiv:2606.22756)는 존재만 확인했고 내용은 읽지 않음.
- Psomiadis: 심포지엄 개최지, 개최 월, 시리즈 권 번호.
- Yan와 Wang: 게재 여부(열람 시점 arXiv 페이지에 게재 정보 없음).

## 서지 미완 및 판단 사항
- `_part_F3.bib`에는 5편을 넣었다. 서지 필드를 독립 출처(Crossref, arXiv 초록 페이지)로 모두 확인한 항목만이다.
  - dong2024voronoi, cesare2015limited: Crossref와 arXiv 초록 페이지로 확인(Cesare는 Crossref만, 저자 Soo-Hyun Yoo와 Yawei Zhang은 Crossref가 이름을 성 필드에 합쳐 기록해 논문 1쪽 표기를 따름).
  - psomiadis2025compression: Crossref 장·책 레코드로 확인(편집자, 책 제목, 시리즈, 쪽, DOI). 출판 지역(address), 월, 시리즈 권 번호는 확인하지 못해 필드를 비웠다. 학회형 `@inproceedings` 양식을 채울 수 없어 `@incollection`으로 둠. 온라인 2025-11-02, 책 인쇄 연도 2026이라 year는 2025로 두고 note에 병기.
  - yan2026c2explorer, yao2026mobilitybudget: arXiv 초록 페이지로 확인한 `@misc`. 정식 출판본 인용 원칙상 게재되면 교체가 필요.
- **서지 미완(bib 제외): wang2025survey.** PDF 1쪽의 저자 순서(Yinuo Chen 4번째)와 arXiv 초록 페이지의 순서(8번째)가 달라 어느 쪽이 정본인지 확정하지 못했다. 게재 여부도 확인하지 못함(Crossref에는 SSRN 사전 게재물 `10.2139/ssrn.5564274`만 있음).

## 판단이 어려웠던 점
- Dong Table I은 텍스트 층에서 열 구분이 섞여 있어 렌더링으로 Data Transmission(Cooperation, Mapping)과 Computational Cost(Partition, Planning)를 확인했다.
- Yan(C2-Explorer) Table II도 텍스트 층에서 행이 섞여 렌더링으로 아홉 개 행을 직접 대조했다. `archive\papers`에 이 논문의 PDF가 없어 공개 arXiv PDF를 스크래치 폴더에만 받았다(archive에는 넣지 않음).
- 설문은 평가 환경·규모를 직접 정리하지 않아 "공통 평가 환경, 데이터셋, 벤치마크 관행" 요구를 충족하지 못한다. 규모 기준안의 근거는 개별 논문 카드에서 가져와야 한다.
- 5편 모두 학습하지 않는 방법이라 학습 데이터 규모, 학습·검증·시험 분할, 보류 지도 평가는 해당 없음이다.

## 읽기 쉬운 비교표(사실만, 검증 반영)

| 논문 | 환경 종류 | 지도 수 | 크기 | 에이전트 수 | 통신 모형 | 반복 | 통계 |
|---|---|---|---|---|---|---|---|
| Dong 2024 | Gazebo 미로 | 2(+실제 1) | 40x20x3, 40x40x3 m^3 | 3, 5, 10(실제 6) | 실시간 통신 서술(지연·손실 모형 없음), MB 단위 통신량 측정 | 10 | 평균 ± 표준편차 |
| Yan 2026 | MARSIM 장면 | 3(+실제 2) | 30x30x5~35x35x5 m^3 | 2, 3, 4(실제 3) | 범위 기준(5 m 기본, 5/10/15/무한대) | 10 | 평균 ± 표준편차(Ablation은 단일 값) |
| Psomiadis 2025 | 2D 격자 | 1 | 64x64칸 | 센서 1~3 + Actor 1 | 링크 모형 서술 없음, 비트 수 계산 | 100 | 평균만 |
| Yao 2026 | 시맨틱 격자와 HERCULES | 2종 | 확인하지 못함 | 5(격자), 4(HERCULES) | 범위 기준(20칸)과 브로커 | 3~10 | 평균 ± 95% 신뢰구간 |
| Cesare 2015 | 시뮬레이션(이름 미확인) | 2 | 약 50x50 m, 120x40 m | 2, 4, 8(실기 2) | 간헐적(수치 없음) | 200 | 평균 ± 표준오차 |
