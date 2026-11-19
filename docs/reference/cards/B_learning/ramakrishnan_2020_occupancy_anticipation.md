# Occupancy Anticipation for Efficient Exploration and Navigation

## 서지
- 저자: Santhosh K. Ramakrishnan, Ziad Al-Halah, Kristen Grauman
- 제목: Occupancy Anticipation for Efficient Exploration and Navigation
- venue(학술지·학회 전체 이름): Computer Vision - ECCV 2020 (European Conference on Computer Vision), Lecture Notes in Computer Science (Springer). Crossref 책 장(book-chapter) 레코드
- 연도 / 권(호) / 쪽 / 월: 2020 / LNCS 권 번호는 Crossref에 없고 열람한 출처에서 확인하지 못함 / pp. 400-418 (Crossref) / 월과 개최지는 확인하지 못함
- DOI 또는 arXiv ID: 10.1007/978-3-030-58558-7_24 (Crossref 제목 일치), arXiv:2008.09285v2 [cs.CV] 25 Aug 2020
- 확인 수준: 원문 확인 (arXiv PDF를 내려받아 텍스트 추출 후 대조. 로컬 thesis/raw에는 없음)
- 확인한 파일 또는 URL: https://arxiv.org/pdf/2008.09285 (PDF 텍스트 대조), https://api.crossref.org/works/10.1007/978-3-030-58558-7_24 (제목, 저자, 쪽 400-418)
- 원문 형태: arXiv 판 (증거: 원문 "arXiv:2008.09285v2 [cs.CV] 25 Aug 2020", 1쪽 머리글 "In Proceedings of the European Conference on Computer Vision (ECCV), 2020"). 출판사 Springer 판 쪽 대조는 하지 못했다. 아래 쪽 번호는 arXiv 판이다.

## 문제 정의
저자들은 기존 점유 지도가 에이전트가 직접 관측한 기하에 한정된다고 서술하고, 자기 중심 RGB-D 관측으로 가시 영역 밖의 점유 상태를 추론하는 점유 예측(occupancy anticipation)을 제안한다(초록). 이를 탐색과 PointGoal 항법에 적용한다.

## 해결 방법과 핵심 아이디어
- 점유 예측 모델이 자기 중심 시야 앞의 V x V 셀에 대해 점유와 탐색 여부를 예측한다(Section 3.1, p. 4).
- 탐색에서는 Active Neural SLAM(ANS)의 mapper(투영 단위)를 이 모델로 교체하고, 전역 정책(PPO)의 보상을 "관측한 면적 증가"에서 "전역 지도 예측 정확도의 증가"(anticipation reward, 식 5)로 교체한다(Section 3.2~3.3, pp. 6-7).
- 식 5의 정확도 증가 보상은 직접 보지 않은 영역도 올바르게 추론하면 보상한다(Section 3.2).

## 성능 기여
- 환경(Section 4.1~4.3): Habitat, Gibson과 Matterport3D. 탐색 모델은 Gibson 72개 장면에서 학습하고 잡음 있는 주행 오차 조건 포함, 1천 스텝 에피소드 150만~200만 프레임 학습(p. 9~10). 시드 수는 보고 없음.
- 평가(Section 4.3, p. 10): 시간 예산 T = 1000. 지표는 지도 정확도(m2), IoU, 관측 면적, 에피소드 스텝. Table 2는 T = 500 시점의 지도 정확도와 IoU를 보고한다.
- 비교 기준: ANS(rgb), ANS(depth), View-extrap., 이상적 예측 OccAnt(GT)와 소거 변형(보상 제거 w/o AR). 이 논문의 탐색 기준에는 프론티어 휴리스틱(FBE)이나 호기심 기반 방법이 없다.
- 결과 서술(p. 12~13): OccAnt가 같은 모달리티 기준에서 ANS보다 지도 품질이 더 빠르게 오르고(Fig. 6), 잡음 조건에서 anticipation reward가 지도 정확도를 높이는 경우가 많다고 서술한다. 구체 수치는 Table 2와 그림에 있고 이 카드는 적지 않는다.
- OccAnt(GT)는 잡음 있는 탐색에서 비슷하고 잡음 없는 탐색에서 IoU가 10~20% 더 높다고 서술한다(p. 13).

## 한계 및 후속 연구 과제
- 저자 서술: 실패 사례로 좁은 복도를 점유로 잘못 예측해 집의 한 부분에 머무는 경우를 보인다(Fig. 5 행 3, Fig. S3).
- 원문에서 해당 논의를 찾지 못한 것: 다중 로봇, 통신, 실외·대형 창고 전이.

## 본 연구와의 관련성 및 차별점
- 열린 질문 2에서 보상 설계(커버리지 면적 대 예측 정확도)와 관련되는 것으로 보임(추정).
- 이 논문은 에피소드 조기 종료와 고정 시간 예산의 효과를 비교하지 않았고, AUC 지표나 95% 조기 종료의 영향을 다루지 않았다. 본 연구의 평가 방식에 대한 시사점은 이 논문이 말하는 범위 밖이다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 저자, 제목, 쪽 400-418, DOI | 위와 같음 | 확인됨 | Crossref |
| LNCS vol. 12350, Glasgow, August 2020 | 위와 같음 | 확인하지 못함 | Crossref에 권, 행사 정보 없음. 열람한 출처에서 확인되지 않아 삭제 |
| 원문 형태 | arXiv 및 Springer 대조 | 수정 | 열람한 것은 arXiv v2만 |
| 95% 조기 종료 배제, 고정 수평선 H = 500 또는 1000, AUC 평가 체계 | 해결 방법 | 삭제 | 원문에 AUC 지표 없음. 평가는 T = 1000, Table 2는 T = 500 시점 지도 정확도 |
| 비교 대상 FBE, Curiosity | 비교 대상 | 삭제 | 원문 탐색 기준은 ANS(rgb), ANS(depth), View-extrap., GT |
| Gibson 14개 장면 994 에피소드, Matterport3D 459 에피소드 | 비교 환경 | 삭제 | 원문에서 찾지 못함. 다른 카드(Chaplot)와 혼동된 값으로 보임 |
| ANS 대비 500스텝 면적 15~20% 더 넓음 | 정량 결과 | 삭제 | 원문에 없음 |
| FBE 대비 95% 탐색률 조기 도달 | 정량 결과 | 삭제 | 원문에 없음 |
| 벽 주변 맴돌기를 완전히 억제 | 정량 결과 | 삭제 | 원문에 없음. Fig. 5 행 3은 오히려 실패 사례 |
| 보상: 관측 면적 증분과 예측 정확도 이득 결합 | 해결 방법 | 수정 | 원문은 면적 보상을 지도 정확도 증가(식 5)로 교체 |
| PPO 전역 정책 | 위와 같음 | 확인됨 | Section 3.3 |
| 수백만 프레임 PPO | 학습 예산 | 수정 | 1백50만~2백만 프레임, 에피소드 길이 1000(p. 9~10) |
| 저자 한계: 단일 에이전트, 다중 로봇 미포함 | 저자가 밝힌 한계 | 수정 | 저자 서술 아님. 다중 로봇 논의를 찾지 못했다고 서술 |
| 실외 전이 시 예측 오차 위험 | 원문 판단 | 삭제 | 근거 없는 추측 |
| 95% 임계값 조기 종료의 편법 수렴과 가치 왜곡 해결을 입증(가설 3) | 가설 3 | 삭제 | 원문이 다루지 않음 |
| 수백만 프레임이 있어야 휴리스틱을 능가(가설 1), 계층 분리로 행동 공간 제어(가설 2) | 가설 서술 | 삭제 | 원인 분리 실험 없음 |
