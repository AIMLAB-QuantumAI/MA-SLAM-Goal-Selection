# Phase 2b G 방법론 카드 L1 색인 (로컬 원문 보유 7편, 2026-11-18)

모든 카드는 `archive\papers`의 PDF를 읽은 원문 확인이다. 표 값은 해당 쪽을 PNG로 렌더링해 텍스트 층과 대조했다 (PRoID 표 I, iHERO 표 I와 II, CC-OPI 표 III~VI, Wu 표 II와 III, Rodriguez 그림 8, Goeckner 그림 6~7). 그림은 눈금에서 읽은 근사값이라고 카드에 표시했다.

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 다루는 병목 | 성능 증거의 강도 (한 줄) |
|---|---|---|---|---|---|---|---|
| schack_2024_sound_of_silence.md | Schack et al. | 2024 | IEEE RA-L 9(7) | 원문 확인 | 게재 승인 원고 | B3, B4 일부 | 약함에서 중간. 기준선 4개(2개는 같은 그룹 방법), 반복과 통계 보고 없음, 초록의 "최대 87%" 근거 위치 못 찾음 |
| kim_2026_proid.md | Kim et al. | 2026 | arXiv:2604.10433v1 (게재처 미확인) | 원문 확인 | arXiv 선공개본 | B4, B3 일부, B2 일부 | 중간. 주기 복귀 대비 +7.8~+12.4 %p(실패 없음), 마지막 1회 복귀 대비는 +1.3~+3.4 %p로 작음, 25개 구성 평균만, 이상적 통신 |
| tian_2024_ihero.md | Tian et al. | 2024 | RSS 2024 (Crossref 기준, 쪽 미확인) / arXiv:2405.12571v2 | 원문 확인 | arXiv 선공개본 (v2) | B3, B4 | 중간. 3개 지도, 3회 시험, 표준편차 없음, 운영자 이동에 의존하는 100% 커버리지, 서술과 표 불일치 1건 |
| liu_2026_cc_opi.md | Liu et al. | 2026 | arXiv:2609.19208v1 (게재처 미확인) | 원문 확인 | arXiv 선공개본 | B3, B4 일부 | 중간에서 강함(과업 배정 도메인). 30 시드 짝지은 구간, 매칭 기준선 대비 +5.9~+9.0 %p, 이득 대부분은 온라인 구조 자체(+12.1) |
| rodriguez_2026_auction_consensus_learned_bidding.md | Rodriguez et al. | 2026 | UR 2026 (Crossref) / arXiv:2605.21932v1 | 원문 확인 | arXiv 선공개본 | B1, B3 | 약함. 기준선 CBBA 1개, 중앙값 본문 수치 없음(그림 근사 +5~8 %p), 수렴 느림, 통신 평가 없음, 6쪽 |
| wu_2024_hrl_swarm_confrontation.md | Wu et al. | 2025 | IEEE T-ASE 22 (Crossref) / arXiv:2406.07877v2 | 원문 확인 | arXiv 선공개본 (v2, 게재본과 판본 다름) | B1 일부, B5 일부 | 약함(관련성 기준). 승률 +7~+8 %p이나 추격-회피 도메인, 상대가 고정 포텐셜장, 통계 표 없음 |
| goeckner_2024_magec_gnn_marl.md | Goeckner et al. | 2024 | IROS 2024 (Crossref) / arXiv:2403.13093v1 | 원문 확인 | arXiv 선공개본 | B5, B1 일부 | 약함에서 중간. 수치 표 없이 그림 곡선, 3회 평균, 소모와 손실 조건에서만 우위, 소모 없는 조건 서술은 그림과 어긋남 |

## 이 논문들이 다루지 않는 것 (판단용 요약)
- 7편 모두 비슷한 환경(미지 2D 평면도 협력 탐색)에서 학습 정책이 휴리스틱을 넘은 증거를 주지 않는다. 탐색을 직접 다룬 것은 Schack, Kim, Tian 3편이고 모두 비학습 방법이다. 학습 방법(Rodriguez, Wu, Goeckner)은 과업 배정, 추격-회피, 순찰 도메인이다.
- 학습 기반 3편 중 학습과 비학습 결합 설계(점수만 학습하고 충돌 해소는 규칙)를 직접 보인 것은 Rodriguez뿐이며 이 논문의 증거는 약하다.

## 읽지 못한 절
- tian_2024_ihero: 참고문헌 후반부(16~17쪽)와 부록의 증명(Lemma 1 증명 등)은 읽지 않음. 본문 1~15쪽은 읽음.
- liu_2026_cc_opi: V-A 유한 시간 종료 증명(8~9쪽), 19쪽 이후(결론 후반, 참고문헌, 부록). 보충 자료(통신 반경별 그래프 통계, 보류 30 시드 재현, 128대 확장성)는 이 PDF에서 확인하지 못했다. 카드에 "보충 자료" 항목은 모두 본문의 서술로만 인용했다.
- wu_2024_hrl_swarm_confrontation: 참고문헌 15쪽 일부.
- 그 밖의 5편은 본문 전체를 읽었다. 단 Schack의 그림 4(곡선), Goeckner의 그림 8(통신 수준별 곡선)은 값을 읽지 않았다.

## 확인하지 못한 항목
- Schack et al.: 초록의 "최대 87%"가 어느 조건의 어느 비교 대상인지 원문에서 찾지 못함. 환경 지도 크기, 반복 횟수.
- Tian et al.: 하드웨어 실험 시험 횟수, RSS 게재본과 arXiv v2의 내용 동일성, 통신량.
- Liu et al.: 게재처. 보충 자료 내용.
- Rodriguez et al.: CBBA 중앙값(본문 수치 없음), 학습 시간, UR 게재본과 arXiv v1의 동일성.
- Wu et al.: 학습 시드 수, 학습 시간, 게재본(T-ASE) 수치와 arXiv v2의 일치.
- Goeckner et al.: 그림 8의 통신 성공률 수준 목록과 값, 추론 비용, IROS 게재본과의 일치. 학습 단계에서 통신 손실을 적용했는지(원문에서 찾지 못함).
- Kim et al.: 게재처, 그림 6 음영 영역의 통계적 정의, 계산 시간.

## 서지 미완 (`_part_L1.bib`에 넣지 않음)
| 논문 | 확인된 것 | 확인하지 못한 필드 |
|---|---|---|
| Tian et al. 2024 iHERO | Crossref: Robotics: Science and Systems XX, 2024-07-15, DOI 10.15607/RSS.2024.XX.115, 저자 4인 일치 | 쪽 번호, 개최 도시와 국가 |
| Wu et al. 2025 | Crossref: IEEE Trans. Autom. Sci. Eng., vol. 22, pp. 8630--8644, 2025, DOI 10.1109/TASE.2024.3487219, 저자 4인 일치 | 호(number), 월 |

arXiv 선공개본만 확인된 Kim 2026, Liu 2026은 `@misc`로 bib에 넣었다. 게재본이 있는지는 Crossref 제목 검색 결과에 없었다는 것뿐이며 없다는 증거는 아니다. 게재본이 나오면 게재본으로 교체해야 한다(연구실 규칙 6.1).

## 판단이 어려웠던 점
1. 도메인 차이. 7편 중 4편(Liu, Rodriguez, Wu, Goeckner)이 탐색이 아니라 과업 배정, 추격-회피, 순찰이다. 카드의 "전제 조건"과 "장애물" 칸에 도메인 차이를 적었고, 가설 문장은 모두 추정으로 표시했다.
2. 원문 서술과 표 또는 그림의 불일치 3건을 카드에 기록했다. iHERO(iHERO-S가 "최고 커버리지"라고 했으나 S-office 표 I에서 BA-SUB가 더 높음), Goeckner(소모 없는 조건에서 "far better"이나 그림 6 상단에서는 곡선이 겹침), Schack(87% 근거 위치 없음).
3. 성능 개선의 크기를 "기준선의 강도"로 판단해야 하는데, 이 7편은 모두 이 연구의 강한 frontier 휴리스틱에 해당하는 기준선이 아니다. Kim의 주기 복귀와 마지막 1회 복귀, Liu의 CBBA와 PI 계열이 그 예이다. 그래서 "성능 증거의 강도"에 약함, 중간으로만 적고 강함은 한 편(Liu)에 한정했다.
4. 게재본과 arXiv 판본의 동일성을 확인하지 못했다. 서지는 Crossref의 게재 정보를 쓰되 원문 형태는 읽은 판본(arXiv)으로 적었다.
5. 제목: 작업 목록의 "Hierarchical Reinforcement Learning for Swarm (arXiv 2406.07877)"의 전체 제목은 "Hierarchical Reinforcement Learning for Swarm Confrontation with High Uncertainty"로 원문과 초록 페이지에서 확인했다.
