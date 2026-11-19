# A Closer Look at Invalid Action Masking in Policy Gradient Algorithms

## 서지
- 저자: Shengyi Huang, Santiago Ontañón (Crossref와 arXiv 목록 일치)
- 제목: A Closer Look at Invalid Action Masking in Policy Gradient Algorithms
- venue(학술지·학회 전체 이름): The International FLAIRS Conference Proceedings (Florida Artificial Intelligence Research Society conference), vol. 35 (Crossref container-title, ISSN 2334-0762). 쪽 번호는 부여되지 않음. 논문 식별자는 DOI 접미사 130584
- 연도 / 권(호) / 쪽 / 월: 2022 / vol. 35 / 쪽 없음(온라인 논문 번호 130584) / May 2022 (Crossref issued 2022-05-04)
- DOI 또는 arXiv ID: 10.32473/flairs.v35i.130584 (Crossref 제목 일치), arXiv:2006.14171v3 [cs.LG] 31 May 2022 (arXiv 목록의 journal-ref "FLAIRS. Vol. 35 (2022)", 코멘트 "Accepted into the proceedings of International FLAIRS Conference Proceedings, Vol. 35 (2022)")
- 확인 수준: 원문 확인 (arXiv PDF를 WebFetch로 내려받아 텍스트 추출 후 대조. 로컬 thesis/raw에는 없음)
- 확인한 파일 또는 URL: https://arxiv.org/pdf/2006.14171 (PDF 텍스트 추출본 대조), https://api.crossref.org/works/10.32473/flairs.v35i.130584, http://export.arxiv.org/api/query?id_list=2006.14171
- 원문 형태: arXiv 판 (증거: PDF 첫 쪽 "arXiv:2006.14171v3 [cs.LG] 31 May 2022", "Copyright (c) 2022 by the authors"). 게재본과 쪽 구성 대조는 하지 못했다.

## 문제 정의
저자들은 전략 게임처럼 규칙이 복잡한 환경에서 정책이 샘플링한 행동이 무효일 가능성이 높고, 정책경사 알고리즘에서는 무효 행동을 "마스킹"하는 관행이 널리 쓰이지만 그 의미가 충분히 조사되지 않았다고 서술한다(초록). 논문은 (1) 마스킹의 이론적 정당성, (2) 무효 행동 공간이 커질 때의 효과, (3) 마스킹 방식 변형의 비교를 다룬다.

## 해결 방법과 핵심 아이디어
- 마스킹은 무효 행동의 로짓을 큰 음수 M(예: -1 x 10^8)으로 바꾼 뒤 softmax로 재정규화하는 과정이다(Invalid Action Masking 절).
- Proposition 1: 마스킹으로 만든 기울기 g가 정책경사(policy gradient)라는 명제와 증명을 제시한다. 증명은 마스킹이 상태에 의존하는 미분 가능한 함수라는 점에 기댄다(Conclusions: "the gradient produced by invalid action masking is a valid policy gradient").
- 실험 과제: µRTS에서 자원 채취(harvest) 과제. 에이전트가 왼쪽 위 유닛을 제어하며 일꾼이 자원을 캐서 가져오면 보상(+1씩)이다. 에피소드 길이 최대 200 스텝(Experiments 절).
- 비교한 방식 4가지: (1) invalid action penalty(r_invalid가 0, -0.01, -0.1, -1), (2) invalid action masking, (3) naive invalid action masking(별도 변형), (4) masking removed(마스킹으로 학습한 뒤 평가 시 마스킹 제거).
- 학습 설정(부록 Table 4): PPO, 총 500,000 스텝, 할인율 0.99, GAE lambda 0.97, 클리핑 0.2, 엔트로피 계수 0.01.

## 성능 기여
- 조건: 지도 크기 4 x 4, 10 x 10, 16 x 16, 24 x 24, 4개 무작위 시드 평균(Table 2).
- Table 2 평균 에피소드 반환(r_episode, 높을수록 좋음): 마스킹 40.0(전 지도). 페널티 r_invalid = -0.01은 4x4에서 40.0, 10x10 0.5, 16x16 1.0, 24x24 0.5. r_invalid = -1은 4x4 0.0, 10x10 0.0, 16x16 0.2, 24x24 0.0. r_invalid = 0은 4x4 30.2, 10x10 0.2, 16x16 1.0, 24x24 0.5. 본문은 페널티 방식이 4 x 4에서는 좋은 결과를 내지만 큰 지도로 확장되지 않는다고 서술한다.
- 첫 보상을 찾는 데 쓴 학습 시간 비율: 본문은 마스킹이 모든 지도에서 약 0.06%, 10 x 10에서 r_invalid = -0.01 페널티가 3.43%라고 쓴다.
- 마스킹 학습의 수렴 시간 비율(t_solve)은 약 12%로 지도 크기에 일관적이라고 서술한다.
- naive 마스킹은 반환은 거의 모든 지도에서 최고이나 PPO의 KL 발산이 매우 크고(Fig. 3) 24 x 24에서 수렴에 학습 시간의 49.14%가 걸렸다고 서술한다.
- 마스킹으로 학습한 뒤 마스킹을 제거해도(masking removed) 어느 정도 유용한 행동을 하지만 지도가 커질수록 성능이 떨어진다고 서술하며, 페널티로 학습한 에이전트보다는 크게 낫다고 한다.
- 승률 같은 지표는 이 논문에 없다(과제는 자원 채취 반환).

## 한계 및 후속 연구 과제
- 저자는 결론에서 마스킹의 광범위한 도입을 권고한다. 한계나 향후 과제를 별도로 서술한 문단은 원문에서 찾지 못했다.
- 카드 작성자 판단: 실험은 µRTS의 단순 자원 채취 과제와 한 알고리즘(PPO)에 한정된다. 무효 행동이 아닌 유효 행동의 수가 많은 경우의 학습 난이도는 이 논문이 다루지 않는다.

## 본 연구와의 관련성 및 차별점
- 열린 질문 2에서 마스크 사용 설계와 관련되는 것으로 보임(추정). 이 논문의 보고: 이 µRTS 과제에서 무효 행동 공간이 커질수록 마스킹은 반환이 유지되고 음의 페널티 방식은 반환이 낮아졌다.
- 마스크를 통과한 유효 행동 수가 많을 때의 영향은 이 논문이 말하는 범위 밖이다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 저자, 제목, vol 35, 2022, DOI | 위와 같음 | 확인됨 | Crossref(위 URL), arXiv 목록 journal-ref |
| Hutchinson Island, FL, USA | 학회 개최지 | 확인하지 못함 | 열람한 서지 출처에 개최지 없음. 삭제 |
| 쪽 번호 | 카드에 쪽 없음 | 확인됨 | Crossref에 page 없음 |
| 원문 형태 | 게재본 | 수정 | 열람한 것은 arXiv v3 PDF(31 May 2022) |
| 수학적으로 엄밀히 증명 | Proposition 1 | 수정 | Proposition 1과 증명은 있음. 다만 주장은 "마스킹 기울기는 정책경사"이다. 압도적 수렴성을 증명했다는 서술은 삭제 |
| 압도적 수렴성을 증명 | 요약 칸 | 수정 | 수렴성은 실험(Table 2, Fig. 2, 3)으로 보인 것이지 증명이 아님 |
| 음수 보상 페널티가 붕괴 | 요약 칸 | 수정 | µRTS 자원 채취 과제에서 4x4는 좋고 큰 지도에서 반환이 낮음(Table 2). 일반 법칙으로 쓰지 않음 |
| 환경 µRTS 8x8, 16x16 및 그리드 환경 | 위와 같음 | 수정 | 지도는 4x4, 10x10, 16x16, 24x24, 과제는 자원 채취 |
| 환경당 5M~10M 스텝, 3~5개 시드 | 학습 예산 | 수정 | 500,000 스텝, 4개 시드(Table 2, Table 4) |
| 5M 스텝 내 80~90% 승률 | 정량 결과 | 삭제 | 승률 지표가 없고 수치가 원문에 없음 |
| 페널티는 10M 스텝 지나도 승률 0% | 정량 결과 | 삭제 | 원문에 없음. 실제 반환은 Table 2 |
| 페널티 크기 -0.1, -1.0, -10.0 | 비교 방식 | 수정 | 원문은 0, -0.01, -0.1, -1 |
| 무시(Ignore invalid) 비교 방식 | 비교 방식 | 삭제 | 원문에서 찾지 못함. 실제 비교 방식은 위 4가지 |
| 저자 한계: 마스크가 완벽히 주어져야 함 | 저자가 밝힌 한계 | 삭제 | 해당 서술을 찾지 못함 |
| 유효 행동이 수백 개일 때 분산 문제 남음 | 원문 판단 | 삭제 | 근거 없는 추측. 이 논문이 다루지 않음 |
| 1,089개 행동 공간에서 마스킹이 필수 증명, 후보 축소 병행 시사 | 가설 2 | 삭제 | 원문에 없음 |
| 엔트로피가 마스킹과 결합해 균등화 | 가설 4 | 삭제 | 엔트로피 영향 분석 없음. 엔트로피 계수 0.01은 설정값일 뿐 |
| 학습량 천문학적 폭증 | 가설 1 | 삭제 | 원문에 없음 |
