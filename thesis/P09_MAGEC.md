---
title: "Graph Neural Network-based Multi-agent Reinforcement Learning for Resilient Distributed Coordination of Multi-Robot Systems"
date: 2026-10-22
tags:
  - multi-agent-reinforcement-learning
  - graph-neural-network
  - robot-patrolling
  - communication-disturbance
paper_id: P09
status: primary-source-reviewed
---

# Graph Neural Network-based Multi-agent Reinforcement Learning for Resilient Distributed Coordination of Multi-Robot Systems

## 서지 정보

- 저자: Anthony Goeckner, Yueyuan Sui, Nicolas Martinet, Xinliang Li, Qi Zhu (PDF 1쪽)
- 연도·식별자: 2024, arXiv:2403.13093v1, PDF 1쪽에 2024년 3월 19일 업로드 표기
- 게재처: 이 PDF에서 별도 저널·학회 출판처 확인되지 않았다.
- DOI: arXiv 식별자만 확인. DOI는 미확인.
- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/Graph Neural Network-based Multi-agent Reinforcement Learning for Resilient Distributed Coordination of Multi-Robot Systems.pdf|PDF 원문]]
- 출처 URL: https://arxiv.org/pdf/2403.13093.pdf
- 검토 근거: PDF 전문 페이지 1–8.

## 연구 내용

| 항목 | 논문에서 확인한 내용 |
|---|---|
| 연구 목표 | 에이전트 이탈, 부분 관측, 통신 교란 상황에서도 그래프 기반 다중 로봇 순찰을 분산 조정한다 (PDF 1–3쪽). |
| 방법 | MAGEC는 MAPPO 기반 CTDE 학습과 GraphSAGE 계열의 유도적 GNN actor를 사용한다. 노드 특징뿐 아니라 이동 에지 특징을 message passing에 결합하고, 각 에이전트는 이웃 그래프에서 다음 에지를 선택한다. 에이전트가 공유 정책을 사용해 수가 변해도 실행할 수 있다 (PDF 3–5쪽). |
| 데이터·평가 환경 | 학습은 PettingZoo의 “Milwaukee” 그래프에서 수행하고 “Cumberland” 그래프로 일반화를 확인한다. 주 평가는 ROS 2 기반 Grex/Flatland 다중에이전트 시뮬레이터에서 수행하며 센서에 인공 가우시안 잡음을 넣었다. MAGEC를 AHPA, SEBS, CBLS와 비교했다 (PDF 6–7쪽). |
| 지표 | 핵심 지표는 그래프 노드들의 평균 idleness이며, 30분 평가를 3회 수행해 평균했다. 실험은 통신 성공률, 관측 반경, 에이전트 attrition 유무를 조합한다 (PDF 6–8쪽). |
| 결과 | 350,000 환경 스텝 학습 후, 저자들은 무제한 관측·통신 성공률 100% 조건에서 MAGEC가 기존 방법보다 평균 idleness가 낮았고, 통신 성공률 10% 및 제한 관측 반경의 attrition 조건에서도 비교법보다 좋은 결과를 얻었다고 보고한다. 통신이 완전히 없으면 성능이 크게 떨어진다 (PDF 7–8쪽). |

## 한계와 본 연구와의 관계

MAGEC는 주기적으로 방문하는 노드 순찰과 평균 idleness 최적화에 초점을 둔다. 미지 환경에서 occupancy map을 구축하는 탐색·SLAM, 고장 후 component map 통합 또는 손실 정보 복구는 다루지 않는다. 따라서 분산 GNN-MARL, 에이전트 attrition 대응, 통신 성능이 낮은 상황의 조정 자체는 novelty로 주장할 수 없다. 연구 설계는 지도를 표현 단위로 삼고 실패한 로봇의 미공유 정보가 어느 살아남은 통신 컴포넌트에 회수 가능한지, 그리고 그 차이가 coverage 및 탐색 손실에 미치는 영향을 명시해야 한다. 검증은 시뮬레이션 순찰이며 실제 로봇의 고장·통신 실증은 아니다. 저자들은 통신 부재 시 상태 추론이 약점이라고 밝힌다 (PDF 8쪽).
