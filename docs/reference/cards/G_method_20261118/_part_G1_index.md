# _part_G1 색인 (외부 공개 논문 카드 6편, 2026-11-18)

## 카드 목록
| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 다루는 병목 | 성능 증거의 강도 한 줄 |
|---|---|---|---|---|---|---|---|
| silver_2018_residual_policy_learning.md | Silver et al. | 2018(v2 2019) | 게재처 확인하지 못함(Crossref에 없음) | 원문 확인 | arXiv v2 | B1, B2 | 시드 5개 평균·표준편차, 처음부터 학습이 실패하는 과제와 초기 성공률 0.15~0.55 과제에서 큰 이득, 초기 정책이 거의 완벽한 과제는 같은 값에 수렴, 기준선은 저자 설계 정책 |
| ross_2011_dagger_no_regret_imitation.md | Ross et al. | 2011 | AISTATS | 원문 확인 | arXiv v3(게재본 조판) | B1 | 이론 보장 + 3개 도메인에서 모방 학습 변형 대비 우위, 비학습 휴리스틱 기준선 없음, 시드 수 보고 없음(원문 전체 검색) |
| rajeswaran_2018_dapg_dexterous_demos.md | Rajeswaran et al. | 2018 | RSS XIV 2018(Crossref와 RSS 회보 페이지로 확인) | 원문 확인 | arXiv v2 | B1 | 표 I에서 형상 보상 RL 대비 반복 수 최대 약 17배(본문 '약 30배'는 표 I과 불일치), 시간 98시간 대 5.77시간, 시드 수와 통계 확인하지 못함 |
| kool_2019_attention_model_routing.md | Kool et al. | 2019 | ICLR | 원문 확인(부록 미독) | arXiv v3 | B1(구조) | 정적 TSP·VRP에서 학습 기준선과 비학습 구성 휴리스틱 대비 격차 감소, 학습 시드 변동은 서술만, 동적 탐색 아님 |
| tolstaya_2021_spatial_gnn_coverage_exploration.md | Tolstaya et al. | 2020(v3 2021) | IROS 2021(Crossref로 확인, 읽은 것은 arXiv v3) | 원문 확인 | arXiv v3 | B1, B2, B7 | 그리디 최근접 대비 GNN 이득(그림에서 읽은 근사, 커버리지 70.1 대 약 75~78, 탐색 약 70 대 약 77~80), 100 에피소드 SEM, 학습 시드 수 확인하지 못함 |
| hu_2020_voronoi_multirobot_exploration_drl.md | Hu et al. | 2020 | IEEE Trans. Vehicular Technology | 원문 확인 | 게재본 | B3 | 탐색 개선은 Voronoi 분할(비학습)이며 상자 그림이 겹치고 검정 없음, DRL은 충돌 회피 층에서만 쓰이고 DDPG 대비 학습 스텝 14% |

## 읽지 못한 절
- Kool et al.: 부록 A~D(10~25쪽) 읽지 못함. 일반화 결과(B.5), 하이퍼파라미터 민감도, 문제별 마스크 정의 세부는 확인하지 못함.
- Ross et al.: 부록 증명은 원문에 없고 본문 증명 일부만 읽음. 그림 2, 4, 5의 곡선 값은 읽지 않음.
- Silver et al.: 그림 3, 4의 곡선 값은 읽지 않음(본문 문장만 사용). 부록 6쪽 그림의 캐시 크기 분석은 목록으로만 확인.
- Rajeswaran et al.: 그림 7, 9, 10의 곡선 값 읽지 않음. 표 I만 PNG로 확인.
- Tolstaya et al.: 그림 4, 5는 PNG로 보고 근사 값을 읽었다(카드에 "그림에서 읽은 값, 추정"으로 표시). 그림 6~9의 값은 읽지 않음.
- Hu et al.: 그림 8, 9, 11의 곡선·상자 값은 숫자로 읽지 않음(그림 11은 PNG로 보고 중앙값 차이가 작고 상자가 겹친다는 정성적 판단만).

## 확인하지 못한 항목 (검증 뒤)
- Silver et al.: 정식 게재 venue, 권·호·쪽, 월. 원문 머리글과 Crossref 제목 검색에서 게재본을 찾지 못해 bib에 넣지 않았다.
- Rajeswaran et al.: 쪽 번호(RSS 회보 페이지와 Crossref에 없음). bib에는 pages 없이 넣었다.
- Kool et al.: 쪽 번호(ICLR 회보에는 없는 것으로 보이나 OpenReview 접근이 차단되어 확인하지 못함). bib에는 pages 없이 넣었다.
- Tolstaya et al.: 읽은 arXiv v3(2021-07-30)와 IROS 게재본의 내용 차이.
- 시드 수와 통계: Silver는 시드 5개 평균과 표준편차, Kool은 그림 3에서만 시드 2개, Ross, Rajeswaran, Tolstaya, Hu는 학습 시드 수를 원문에서 찾지 못함(원문 전체 검색 확인).

## 서지 정리 (검증 뒤, 독립 출처로 확인한 필드)
| 논문 | 확인한 서지 | 출처 | bib |
|---|---|---|---|
| Silver et al. | 저자 4명, 제목, arXiv:1812.06298 | arXiv 초록 페이지 | 제외(게재 정보 미확인) |
| Ross et al. | AISTATS 2011, PMLR 15:627-635, Fort Lauderdale, FL, USA, 4월 11~13일 | PMLR 페이지와 권 목차 | 포함 |
| Rajeswaran et al. | RSS 2018, Pittsburgh, June, DOI 10.15607/RSS.2018.XIV.049 | Crossref, RSS 회보 페이지 | 포함(쪽 번호 없음) |
| Kool et al. | ICLR 2019, New Orleans, 5월 6~9일 | iclr.cc 페이지 | 포함(쪽 번호 없음) |
| Tolstaya et al. | IROS 2021, Prague, Czech Republic, 2021-09-27, 쪽 8944-8950, DOI 10.1109/IROS51168.2021.9636675 | Crossref | 포함 |
| Hu et al. | IEEE TVT 69(12), 14413-14423, 2020년 12월 | Crossref, 원문 머리글 | 포함(제목에 {Voronoi} 보호 추가) |

## 판단이 어려웠던 점
- 증거 강도를 "강하다"로 판정하지 않고 기준선의 종류만 기록했다. Silver와 Rajeswaran은 이 연구와 가장 닮은 구조(휴리스틱 또는 데모에서 출발한 정책 개선)이지만 연속 행동과 단일 로봇이다.
- Hu et al.의 제목에 "via Deep Reinforcement Learning"이 있으나 탐색 효율 개선의 원천은 학습이 아니라 Voronoi 분할이다. 카드에 그 구분을 명시했다.
- Tolstaya의 값은 표가 아니라 그림에서만 읽을 수 있어 근사로 표기했다. 그림 4의 전문가(후퇴 지평) 값과 본문의 개루프 전문가 91.0은 서로 다른 전문가다.
- Silver와 Rajeswaran의 아카이브 선공개본(v2)만 읽었다. 게재본과 차이가 있을 수 있다.
