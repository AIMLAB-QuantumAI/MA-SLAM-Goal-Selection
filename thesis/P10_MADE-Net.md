---
title: "Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions"
date: 2026-10-22
tags:
  - multi-robot-exploration
  - communication-dropout
  - macro-actions
  - multi-agent-reinforcement-learning
paper_id: P10
status: primary-source-reviewed
---

# Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions

## 서지 정보

- 저자: Aaron Hao Tan, Federico Pizarro Bejarano, Yuhan Zhu, Richard Ren, Goldie Nejat (PDF 1쪽).
- 연도·게재처: 2023, IEEE Robotics and Automation Letters, 8권 1호, 272–279쪽, 2023년 1월. DOI: 10.1109/LRA.2022.3224667 (PDF 1, 6–7쪽).
- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.pdf|PDF 원문]]
- 출처 URL: https://arxiv.org/pdf/2110.02181.pdf
- 검토 근거: [[projects/MA-SLAM-Goal-Selection/docs/documents/evidence_package/evidence_20261022/P10_fulltext.md|페이지별 원문 추출]] (PDF 1–8쪽).

## 연구 내용

| 항목 | 논문에서 확인한 내용 |
|---|---|
| 연구 목표 | 비정형·복잡 환경에서 통신 dropout이 발생해도 로봇들이 이웃 정보만으로 협력 탐색하고, 고수준 목표 의도를 고려해 중복 탐색과 상호작용을 줄인다 (PDF 1–2쪽). |
| 방법 | MADE-Net은 Macro Action Decentralized Exploration Network로, 중앙집중식 경험·정책 학습(CEP)과 분산 실행 정책(DEP)을 함께 학습한다. 4개 macro action이 frontier 수준 목표를 선택하고, DEP의 LSTM hidden state가 통신 중단 중 팀원의 의도를 암묵적으로 추정한다. 훈련 중 communication success probability(CSP)를 0–1 사이로 무작위화해 dropout에 견디는 특징을 학습한다. 탐색 중 팀원 위치는 관측 가능하지만 지도·지역 정보 메시지는 일정 기간 전달되지 않는 dropout으로 모델링한다 (PDF 3–5쪽). |
| 데이터·평가 환경 | 주 비교는 20×20 셀의 무작위 2D 지도 10개, 장애물 밀도 40–60%, 3대 로봇, 로봇별 관측 실패 확률 10%, 목표 이동 성공확률 90%다. dropout은 7 timestep 동안 발생하며 CSP 0%, 50%, 80%, 100%를 시험했다. 네 초기 위치×10개 지도×6회 반복으로 조건별 240회, 네 CSP 전체 960회를 수행한다. 별도 Gazebo 3D 평가는 20×20에서 60×60m 네 환경과 2–6대 팀을 조합해 60회 수행한다 (PDF 5–7쪽). |
| 지표 | 계산 시간, 총 스텝 수(TNS), 총 이동거리(TTD), 로컬 상호작용 수(NOLI), objective function value(OFV), 탐색률을 비교한다. 3D 확장 실험의 지표는 총 탐색시간이며, 통신/dropout 조건별 차이도 함께 본다 (PDF 5–7쪽). |
| 결과 | CSP 100%에서 MADE-Net은 평균 TNS 45, TTD 154m, NOLI 7, OFV 82를 기록했다. 논문 본문은 Planning-Based의 TNS/TTD를 65/271m, Utility-Based를 72/293m로 비교하며, Nearest Frontier의 NOLI는 48이라고 보고한다. DRL 비교법인 DME-DRL은 TNS 68·TTD 268m·NOLI 35·OFV 62, MADE-Net-DT는 53·183m·13·73이었다. 모든 CSP에서 통계 검정을 보고했으며 classical 비교법 대비 보정 후 p<0.001 차이를 보고한다 (PDF 6쪽). 3D에서는 팀 규모가 증가할수록 평균 탐색시간이 줄었지만, 일부 4·5·6대 비교는 유의한 차이가 없었다 (PDF 7쪽). |

## 한계와 IoTJ 제안과의 관계

MADE-Net은 통신 단절 중에도 의도를 추정해 탐색 계획을 유지하지만, 고장 로봇이 가진 데이터의 실제 전달·회수는 평가하지 않는다. dropout은 정보 교환 실패로 설정되며 로봇 위치는 계속 보이고, 완전한 로봇 파손이나 map component 손실은 실험 요인이 아니다. 실험 결과는 시뮬레이션 기반이며 논문도 실제 로봇 팀 통합은 향후 과제로 둔다 (PDF 5–7쪽).

따라서 IoTJ 제안에서는 dropout 적응형 분산 탐색이나 macro-action RL 자체를 새로움으로 내세울 수 없다. MADE-Net은 communication dropout의 강한 비교 방법이지만, 제안의 핵심은 지도 전달과 실패 후 recoverable loss에 두어야 한다. 탐색률·경로 효율만으로 전달 완료나 복구 가능한 지도 정보가 입증되지는 않으므로, 기지국 또는 생존 팀원에 도달한 map payload와 남은 component별 정보량을 별도로 보고하는 설계가 필요하다.
