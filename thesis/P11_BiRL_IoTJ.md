---
title: "Scalable Bi-level Reinforcement Learning for Multirobot Coverage Path Planning in Unseen Environments With Obstacles"
date: 2026-10-22
tags:
  - multi-robot-coverage
  - hierarchical-reinforcement-learning
  - scalability
  - unseen-environments
paper_id: P11
status: primary-source-reviewed
---

# Scalable Bi-level Reinforcement Learning for Multirobot Coverage Path Planning in Unseen Environments With Obstacles

## 서지 정보

- 저자: Changsheng Qu, Gangyan Xu, Pengfu Wan (PDF 1쪽)
- 연도·게재처: 2026, IEEE Internet of Things Journal, vol. 13, no. 17, pp. 39641–39655, 2026-09-01. PDF 1쪽 인용문에 확인되며 기관 저장소 서지정보와 일치한다.
- DOI: 10.1109/JIOT.2026.3708006 (PDF 1쪽)
- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/Scalable Bi-Level Reinforcement Learning for Multirobot Coverage Path Planning in Unseen Environments With Obstacles.pdf|PDF 원문]]
- 출처 URL: https://ira.lib.polyu.edu.hk/handle/10397/121084
- 검토 근거: PDF 전문 페이지 1–15. 페이지 번호는 PDF 인쇄 페이지 기준이며, 저널 페이지는 39641–39655이다.

## 연구 내용

| 항목 | 논문에서 확인한 내용 |
|---|---|
| 연구 목표 | 학습 시와 다른 지도 크기·장애물 밀도·팀 크기의 미지 격자 환경에서도 재학습 없이 다중 로봇 coverage 성능을 유지하고 의사결정 시간을 줄인다 (PDF 1–2, 11–13쪽). |
| 방법 | BiRL은 중앙 상위 계층이 GCN과 GRU로 로봇별 임시 목표를 순차 배정하고, 하위 계층은 제한된 지역 관측으로 목표까지의 이동을 학습한다. 상위 계층은 PPO, 하위 계층은 MAPPO로 최적화한다. 하위 정책 갱신이 상위 정책 분포에 미치는 영향을 보정하는 importance weight와 sequential asynchronous training strategy (SATS)를 제안한다 (PDF 2, 5–8쪽). |
| 데이터·학습 설정 | 외부 실측 데이터셋이 아니라 논문 제안의 일반 격자 지도 생성기로 만든 합성 환경을 쓴다. 학습 설정은 25×25 지도, 로봇 4대, 장애물 비율 40%다. 학습 곡선은 seed 0–4의 5회 학습을 평균한다. 무미세조정 확장성 검사는 seed 42로 생성한 100개 지도에서 크기·장애물 밀도·로봇 수를 각각 변화시킨다 (PDF 9–11쪽). |
| 비교 기준·지표 | TSC, HiPPO, MAPPO, Greedy와 비교하고 제한 시간 Gurobi 최적화도 참조한다. 지표는 coverage 비율과 episode 누적 의사결정 시간이다. 저자들은 map-size·density·robot-count 확장성 표의 시간은 episode에서 누적된 의사결정 시간이라고 정의한다 (PDF 9–12쪽). |
| 결과 | 학습 곡선 평균 coverage는 BiRL 85.125% (95% CI ±10.589%), HiPPO 78.182% (±15.428%), TSC 70.185% (±16.870%)였다 (PDF 10쪽). 무미세조정 45×45 지도에서 coverage는 BiRL 31.204%, TSC 24.832%, HiPPO 26.681%, MAPPO 11.568%, Greedy 20.303%였다. 동일 표의 BiRL episode 누적 의사결정 시간은 11.671초였다 (PDF 12쪽). 전반적으로 5×5–45×45, 장애물 20–80%, 로봇 2–8대 조건을 평가했으며 BiRL이 각 비교 방법보다 높은 coverage를 기록했다고 보고한다 (PDF 12–13쪽). |

## 한계와 본 연구와의 관계

이 논문은 계층적 고수준 목표 선택과 저수준 경로 계획, 무미세조정 규모 일반화가 새롭다는 주장의 범위를 좁힌다. 이 논문 자체가 coverage용 계층 RL, graph 기반 goal generator, 가변 로봇 수 대응을 제시한다. 반면 통신 단절, 메시지 손실, 로봇 고장이나 고장 후 재배정은 실험하지 않으며, 동적으로 합류·이탈하는 로봇 팀은 후속 과제로 남긴다. 상위 목표 생성은 중앙 정책이고, 저자들은 전역 정보 이용 가능성도 추가 고려할 제약으로 언급한다 (PDF 6, 13쪽). 검증은 합성 격자 시뮬레이션에 기반하며 실제 로봇 실험은 보고하지 않는다. 따라서 IoTJ 기여는 단순한 계층형 학습·미지 환경 확장성으로 주장할 수 없다. 통신이 끊겨 팀이 분할되고 로봇이 고장 난 상황에서 지도 정보의 회수 가능성 및 recoverable map loss를 정의·측정하고, 그 효과를 coverage·탐색 결과와 연결하는 실험이 구분점이 될 수 있다.
