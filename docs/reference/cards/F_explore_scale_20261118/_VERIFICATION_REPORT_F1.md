# 검증-F1 보고 (2026-11-18)

대상: 다중 로봇 탐색 규모 문헌 카드 5편(Zhu 2026, Rizvi 2026, Calzolari 2025, Qu 2026, Calzolari 2024)과 `_part_F1_index.md`, `_part_F1.bib`.
방법: `archive\papers` PDF를 `pymupdf`(`-I`)로 열어 표와 그림이 있는 쪽을 렌더링해 눈으로 대조하고, 나머지는 `sort=True` 텍스트 검색으로 확인했다. 서지는 arXiv 초록 페이지와 Crossref로 대조했다. 5편 모두 `archive\papers`에 PDF가 있어 별도 내려받기는 하지 않았다.

## 카드별 결과
| 카드 | 서지 변경 | 원문 형태 변경 | 검사한 주장 행 | 확인됨 | 수정 | 삭제 | 확인하지 못함 | 최종 확인 수준 |
|---|---|---|---|---|---|---|---|---|
| Zhu 2026 | 서지 대조 갱신(제목이 초록 페이지에서는 GNN 약어), 값 변경 없음 | 없음(arXiv v1) | 24 | 20 | 3 | 0 | 1(venue) | 원문 확인 |
| Rizvi 2026 | 서지 대조 방식 갱신(API 대신 초록 페이지), 값 변경 없음 | 없음(arXiv v2) | 31 | 25 | 4 | 0 | 2(venue, 학습 N과 다른 N 평가 여부) | 원문 확인 |
| Calzolari 2025 | 값 변경 없음(Crossref, 초록 페이지 재확인) | 없음(arXiv v1, 초록 페이지 comments는 ICRA 제출) | 22 | 20 | 2 | 0 | 0 | 원문 확인(게재본 PDF 미열람) |
| Qu 2026 | 값 변경 없음 | 없음(게재본) | 29 | 27 | 2 | 0 | 0 | 원문 확인 |
| Calzolari 2024 | venue 칸 보강(Journal of Intelligent & Robotic Systems 투고, 게재 미확인) | 없음(arXiv v1) | 26 | 22 | 4 | 0 | 0 | 원문 확인 |

수정 건수에는 "보강"(근거를 덧붙이거나 누락 정보를 추가)이 포함된다. 사실 오류로 고친 것은 아래 가장 심각했던 오류 3건과 Zhu의 "5 x 126", Qu의 TSC 시간, Rizvi의 "시간당 에피소드" 표현이다. 5편 모두 절반 이상이 근거 없는 카드가 아니었으므로 "초록만 확인"으로 낮추지 않았다. 카드가 "보고 없음"이라고 적은 평가 규모 칸(시드 수, 검정, 통신 열화, 학습 시간, 분할)도 본문 검색으로 다시 확인해 모두 실제로 없었다.

## 가장 심각했던 오류 3건
1. Calzolari 2024 표 5 해석 오류. 카드는 통신 보상 사례가 Case 1보다 낮은 칸을 4개만 열거했다. 표 5를 렌더링하면 12개 비교 중 7개가 Case 1보다 낮고(설정 1의 Case 2, 3, 설정 2의 Case 3 세 칸이 빠져 있었다) 5개만 높다. 정정했다.
2. Zhu 학습 규모 표기 모호. 카드는 "5 x 126 timesteps"를 확인하지 못한 것으로 두었다. 렌더링 결과 "5 x 12^6 timesteps"이며 같은 쪽의 "12 x 10^6"과 값이 달라 원문 내부 모순임을 확정했다. 또 본문의 "68.31 %에서 4.66 %" 중 4.66 %가 표 I 대형 장면 Cover의 Utility 대비 상대 증가율임을 계산으로 확인해 카드에 넣었다(68.31 %는 찾지 못함).
3. 지도 서술 정정. Zhu, Calzolari 2025, Calzolari 2024의 "본 연구의 외부 산업 지도" 표현을 "프로젝트가 직접 생성한 산업형 합성 지도(단일 BSP 생성기, 학습 9장, 16대)"로 고쳤고, 이 연구의 통신(범위 20 m 이진 연결, 패킷 수준)과 알고리즘(마스크 IPPO)을 비교 문장에 추가했다. 또 Calzolari 2025 카드가 서론에 있다고 적은 "[4] accepted, to appear" 문구는 참고문헌 목록(7쪽)에 있는 것으로 정정했다.

## 카드의 수치 신뢰도
Zhu 표 I~V, Rizvi 그림 4~10과 표 IV~IX, Calzolari 2025 표 III, Qu 표 II~VI, Calzolari 2024 표 2, 3, 5의 숫자는 카드가 적은 모든 칸이 렌더링 결과와 일치했다. 지어낸 수치, 저자, DOI는 발견하지 못했다.

## bib 항목 수
5개(`qu2026birl`, `calzolari2025explore`, `rizvi2026hybrid`, 신규 `zhu2026dahgnn`, `calzolari2024commaction`). 서지 필드를 arXiv 초록 페이지 또는 Crossref로 모두 확인했다. Zhu, Rizvi, Calzolari 2024는 게재본이 확인되지 않아 `@misc` arXiv 서지다. Zhu의 bib 제목은 PDF 본문 표기(Graph Neural Network, Multi-Robot으로 Title Case 통일)를 따랐다.

## 확인하지 못한 항목
- Zhu, Rizvi, Calzolari 2024의 게재 여부와 venue(Crossref 제목 검색, 초록 페이지에 없음).
- Calzolari 2025 ICRA 게재본 PDF 내용(arXiv v1과 같은지).
- Calzolari 2024와 같은 저자의 ICCAS 2024, IROS 2024 논문이 같은 연구의 다른 판본인지.
- Zhu 본문 "68.31 %"가 어느 표의 어느 칸인지.
- Rizvi: 학습한 에이전트 수와 다른 수로 평가한 사례가 없다는 판단은 상태와 행동 차원이 N에 의존한다는 서술에서 추론한 것이며 직접 서술은 없다.
- Qu의 표 II 95 % 신뢰구간 계산 방식(시드 간인지 곡선 내인지).

## 수정한 파일
`zhu_2026_dual_attention_hgnn_area_search.md`, `rizvi_2026_hybrid_belief_rl_spatial_exploration.md`, `calzolari_2025_rl_exploration_explicit_comm_frontier.md`, `qu_2026_birl_multirobot_coverage_path_planning.md`, `calzolari_2024_comm_induced_action_space_dmarl.md`, `_part_F1_index.md`, `_part_F1.bib`, `_VERIFICATION_REPORT_F1.md`(모두 이 폴더). 스크래치 산출물(추출 텍스트, 렌더링 PNG)은 세션 스크래치패드에만 있다.
