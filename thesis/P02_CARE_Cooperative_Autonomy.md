---
title: "CARE: Cooperative Autonomy for Resilience and Efficiency of Robot Teams for Complete Coverage of Unknown Environments under Robot Failures"
date: 2026-10-22
tags:
  - multi-robot-coverage
  - robot-failure
  - task-reallocation
paper_id: P02
status: primary-source-reviewed
---

# CARE: Cooperative Autonomy for Resilience and Efficiency of Robot Teams for Complete Coverage of Unknown Environments under Robot Failures

## 서지 정보

- 저자: Junnan Song, Shalabh Gupta (PDF 1쪽)
- 연도·식별자: 2019, arXiv:1905.12191v1 (PDF 1쪽)
- 게재처: arXiv 프리프린트; 별도 저널/학회 게재는 이 PDF에서 확인되지 않았다.
- 추가 서지 확인(2026-10-22): [저자 연구실 발표 자료](https://linkslab.engr.uconn.edu/wp-content/uploads/sites/246/2020/09/CARE_Presentation.pdf) 1쪽은 Autonomous Robots, 44권, 647–671쪽, 2020년 게재를 명시한다. 아래 결과 분석은 2019년 v1 프리프린트에 근거하며 최종 출판본의 본문·표를 대조한 것은 아니다.
- DOI: arXiv 식별자만 확인. DOI는 미확인.
- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/CARE - Cooperative Autonomy for Resilience and Efficiency of Robot Teams for Complete Coverage of Unknown Environments under Robot Failures.pdf|PDF 원문]]
- 출처 URL: https://arxiv.org/pdf/1905.12191.pdf
- 검토 근거: PDF 전문 페이지 1–21.

## 연구 내용

| 항목 | 논문에서 확인한 내용 |
|---|---|
| 연구 목표 | 사전 지도가 없는 환경에서 로봇 고장 이후 미완료 구역을 재배정하고 완전 coverage를 유지하면서 전체 coverage 시간과 목표 발견 지연을 줄인다 (PDF 1–5쪽). |
| 방법 | CARE는 실패 또는 작업 조기 완료 이벤트에서 분산형 Discrete Event Supervisor를 통해 지역 로봇 집합의 재배정 게임을 시작한다. Potential Game과 Max-Logit 최적화로 task worth, 로봇-task 성공확률, 이동 비용을 반영한다. 구역 내 coverage는 선행 단일 로봇 ε⋆ 알고리즘을 사용한다 (PDF 2, 5–10쪽). |
| 데이터·평가 환경 | 장애물이 많은 합성 coverage 환경 3종을 고충실도 로봇 시뮬레이터에서 평가했다. Scenario 1에는 107개 표적이 있고 실패는 없다. Scenario 2에서는 7대 팀 중 2대가 실패하며, 106개 표적이 평가된다. 로봇 수 변화는 동일 작업 10개에 4·6·8·10대 팀을 투입한다 (PDF 11, 15–17쪽). |
| 비교 기준·지표 | CARE를 Non-cooperative Coverage, First-responder Coverage, Brick and Mortar와 비교했다. 지표는 coverage ratio (CR), coverage time (CT), 살아 있는 로봇의 잔여 신뢰도 (RR), 발견 표적 수, 표적 발견 시간 (ToTD)이다 (PDF 5, 14–16쪽). |
| 결과 | 실패 없는 Scenario 1에서 CT는 CARE 557.9초, 비협조 694.3초, First-responder 667.4초, Brick and Mortar 1411.5초였다. 두 대 실패 Scenario 2에서는 각각 807.6, 804.7, 978.4, 1451.1초였으며, 비협조 방식만 CR 0.89로 불완전했고 나머지는 CR 1을 기록했다. 비협조 방식은 숨은 표적 28개를 놓쳤고, 다른 세 방식은 106개 모두 찾았다 (PDF 14–16쪽). |

## 한계와 본 연구와의 관계

논문은 통신을 모든 로봇 쌍 사이에서 완벽하다고 가정한다 (PDF 4쪽). 검증은 시뮬레이터이며, 통신 장애와 지도 공유의 제한은 실험하지 않았다. CARE는 고장 후 이벤트 기반 지역 재계획과 coverage-gap 복구가 이미 확립된 설계임을 보여주므로, “고장 로봇의 구역을 다른 로봇이 이어받는다” 또는 일반적 resilience만으로는 새로움을 주장할 수 없다. 본 연구가 차별화하려면 부분 관측·통신 분할 상태에서 살아남은 컴포넌트가 실제로 되찾을 수 있는 지도 정보를 정의하고, 손실과 복구를 측정하는 기여가 필요하다. 저자들도 restricted communication, SLAM 통합, 이동 제약을 후속 과제로 남긴다 (PDF 20쪽).
