# _part_G1 색인 (외부 공개 논문 카드 6편, 2026-11-18)

## 카드 목록
| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 다루는 병목 | 성능 증거의 강도 한 줄 |
|---|---|---|---|---|---|---|---|
| silver_2018_residual_policy_learning.md | Silver et al. | 2018(v2 2019) | 게재처 확인하지 못함 | 원문 확인 | arXiv v2 | B1, B2 | 시드 5개 평균·표준편차, 처음부터 학습이 실패하는 과제와 초기 성공률 0.15~0.55 과제에서 큰 이득, 초기 정책이 거의 완벽한 과제는 같은 값에 수렴, 기준선은 저자 설계 정책 |
| ross_2011_dagger_no_regret_imitation.md | Ross et al. | 2011 | AISTATS | 원문 확인 | arXiv v3(게재본 조판) | B1 | 이론 보장 + 3개 도메인에서 모방 학습 변형 대비 우위, 비학습 휴리스틱 기준선 없음, 시드 수 확인하지 못함 |
| rajeswaran_2018_dapg_dexterous_demos.md | Rajeswaran et al. | 2018 | 게재처 확인하지 못함(RSS 2018은 원문에서 미확인) | 원문 확인 | arXiv v2 | B1 | 표 I에서 형상 보상 RL 대비 반복 수 최대 17배, 시간 98시간 대 5.77시간, 시드 수와 통계 확인하지 못함 |
| kool_2019_attention_model_routing.md | Kool et al. | 2019 | ICLR | 원문 확인(부록 미독) | arXiv v3 | B1(구조) | 정적 TSP·VRP에서 학습 기준선과 비학습 구성 휴리스틱 대비 격차 감소, 학습 시드 변동은 서술만, 동적 탐색 아님 |
| tolstaya_2021_spatial_gnn_coverage_exploration.md | Tolstaya et al. | 2020(v3 2021) | 게재처 확인하지 못함 | 원문 확인 | arXiv v3 | B1, B2, B7 | 그리디 최근접 대비 GNN 이득(그림에서 읽은 근사, 커버리지 70.1 대 약 75~78, 탐색 약 70 대 약 77~80), 100 에피소드 SEM, 학습 시드 수 확인하지 못함 |
| hu_2020_voronoi_multirobot_exploration_drl.md | Hu et al. | 2020 | IEEE Trans. Vehicular Technology | 원문 확인 | 게재본 | B3 | 탐색 개선은 Voronoi 분할(비학습)이며 상자 그림이 겹치고 검정 없음, DRL은 충돌 회피 층에서만 쓰이고 DDPG 대비 학습 스텝 14% |

## 읽지 못한 절
- Kool et al.: 부록 A~D(10~25쪽) 읽지 못함. 일반화 결과(B.5), 하이퍼파라미터 민감도, 문제별 마스크 정의 세부는 확인하지 못함.
- Ross et al.: 부록 증명은 원문에 없고 본문 증명 일부만 읽음. 그림 2, 4, 5의 곡선 값은 읽지 않음.
- Silver et al.: 그림 3, 4의 곡선 값은 읽지 않음(본문 문장만 사용). 부록 6쪽 그림의 캐시 크기 분석은 목록으로만 확인.
- Rajeswaran et al.: 그림 7, 9, 10의 곡선 값 읽지 않음. 표 I만 PNG로 확인.
- Tolstaya et al.: 그림 4, 5는 PNG로 보고 근사 값을 읽었다(카드에 "그림에서 읽은 값, 추정"으로 표시). 그림 6~9의 값은 읽지 않음.
- Hu et al.: 그림 8, 9, 11의 곡선·상자 값은 숫자로 읽지 않음(그림 11은 PNG로 보고 중앙값 차이가 작고 상자가 겹친다는 정성적 판단만).

## 확인하지 못한 항목
- Silver et al., Rajeswaran et al., Tolstaya et al.의 정식 게재 정보(학회 또는 학술지, 쪽 번호). 원문 머리글에 게재처가 없어 확인하지 못했다. 지시문은 Rajeswaran을 RSS 2018로 적었지만 열람한 원문이나 arXiv 초록 페이지 요약에서 이를 확인하지 못했다.
- 시드 수와 통계 검정 상세: Silver는 시드 5개 평균·표준편차로 확인. Ross, Rajeswaran, Tolstaya, Hu는 학습 시드 수를 원문에서 찾지 못함. Kool은 그림 3만 시드 2개.

## 서지 미완 (bib에 넣지 않음, 확인한 필드만 표기)
| 논문 | 확인한 서지 | 확인하지 못한 필드 |
|---|---|---|
| Silver et al. | 저자 4명, 제목, arXiv:1812.06298 (v1 2018-12-15, v2 2019-01-03) | 게재 venue, 권·호·쪽, 개최지, 월 |
| Ross et al. | 저자 3명, 제목, AISTATS 2011(Fort Lauderdale, FL, USA, JMLR W&CP 15), arXiv:1011.0686 | 쪽 번호, 개최 월 |
| Rajeswaran et al. | 저자 7명, 제목, arXiv:1709.10087 (v1 2017-09-28, v2 2018-06-26) | 게재 venue, 개최지, 월, 쪽 |
| Kool et al. | 저자 3명, 제목, ICLR 2019, arXiv:1803.08475 | 개최 도시, 월(주의: 연구실 규칙이 학회 논문에 개최 도시와 월을 요구함) |
| Tolstaya et al. | 저자 4명, 제목, arXiv:2011.01119 (v1 2020-11-02, v3 2021-07-30) | 게재 venue, 권·호·쪽, 월 |

## 판단이 어려웠던 점
- 증거 강도를 "강하다"로 판정하지 않고 기준선의 종류만 기록했다. Silver와 Rajeswaran은 이 연구와 가장 닮은 구조(휴리스틱 또는 데모에서 출발한 정책 개선)이지만 연속 행동과 단일 로봇이다.
- Hu et al.의 제목에 "via Deep Reinforcement Learning"이 있으나 탐색 효율 개선의 원천은 학습이 아니라 Voronoi 분할이다. 카드에 그 구분을 명시했다.
- Tolstaya의 값은 표가 아니라 그림에서만 읽을 수 있어 근사로 표기했다. 그림 4의 전문가(후퇴 지평) 값과 본문의 개루프 전문가 91.0은 서로 다른 전문가다.
- Silver와 Rajeswaran의 아카이브 선공개본(v2)만 읽었다. 게재본과 차이가 있을 수 있다.
