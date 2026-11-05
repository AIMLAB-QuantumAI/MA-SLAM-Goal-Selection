---
title: "R-FAC: Resilient Value Function Factorization for Multirobot Efficient Search With Individual Failure Probabilities"
date: 2026-10-22
tags:
  - resilient-marl
  - multi-robot-search
  - robot-failure
paper_id: P03
status: primary-source-reviewed
---

# R-FAC: Resilient Value Function Factorization for Multirobot Efficient Search With Individual Failure Probabilities

## 서지 정보

- 저자: Hongliang Guo, Qi Kang, Wei-Yun Yau, Chee-Meng Chew, Daniela Rus (PDF 1쪽)
- 연도·게재처: 2025, IEEE Transactions on Robotics, vol. 41. PDF 1쪽에 2025년 5월 6일 출판, 5월 29일 현재 판본 표기가 있다.
- DOI: 10.1109/TRO.2025.3567478 (PDF 1쪽)
- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/R-FAC - Resilient Value Function Factorization for Multirobot Efficient Search With Individual Failure Probabilities.pdf|PDF 원문]]
- 출처 URL: https://oar.a-star.edu.sg/storage/o/ozwd2yo250/guoh-r-fac-preprint.pdf
- 검토 근거: PDF 전문 페이지 1–17.

## 연구 내용

| 항목 | 논문에서 확인한 내용 |
|---|---|
| 연구 목표 | 실행 중 개별 로봇이 확률적으로 고장 나 팀에서 이탈하는 비적대적 이동 표적 탐색에서 팀 규모 변화에도 탐색 성능을 유지한다 (PDF 1–6쪽). |
| 방법 | R-FAC는 (1) 팀원이 달라져도 입력 수를 처리하는 중심 가치함수, (2) 개별 Q값에 대해 단조인 조합, (3) 중심 가치함수의 TD 오차 최소화를 요구한다. V2DN은 개별 가치함수를 log-sum-exp로 조합해 고전 VDN 합산보다 팀 이탈 시 중심 가치값 변동을 완화한다. CTDE 방식으로 학습하고 실행은 분산한다 (PDF 6–8쪽). |
| 데이터·평가 환경 | MUSEUM·OFFICE 두 표준 이동표적 탐색 환경, 확장성 확인용 10×10 격자, 다중 표적·단순 적대 표적 설정을 시뮬레이션했다. 실제 검증은 12개 방을 모사한 실내 환경에서 검색 로봇 4대와 움직이는 표적 로봇 1대를 사용한 개념 증명이다 (PDF 10–15쪽). |
| 비교 기준·지표 | VDN, CE-PG, FHPE, MILP 등과 비교한다. 새 resiliency score는 평균 표적 포획시간을 최대 허용시간으로 나눈 비율로 정의되며 낮을수록 좋다. 표적 포획률과 TD 오차도 평가한다 (PDF 10–13쪽). |
| 결과 | 저자들은 V2DN이 대부분의 사전배치·실행 중 실패 조건에서 비교법보다 낮은 resiliency score를 보였다고 보고한다. 예외는 사전 실패확률 0.1, 로봇 5대인 두 환경이며 이때 2위라고 설명한다. 실제 100회 평가에서 실패확률 ρ=0일 때 포획률 100%, ρ=0.4일 때 76%를 보고한다 (PDF 12, 15쪽). |

## 한계와 본 연구와의 관계

핵심 과제는 occupancy map을 구축하는 탐색·coverage가 아니라 표적 위치와 이동을 추정해 잡는 경로 탐색이다. 로봇의 실패 모델은 malfunction 후 팀에서 빠지는 형태이며, 고장 로봇이 정지 센서로 남는 경우, 불완전 표적 검출, 전략에 적응하는 강한 적대 표적은 미래 과제로 남겨두었다 (PDF 15쪽). 그러므로 개별 고장 확률을 MARL 가치함수에 반영하는 일반적 novelty는 이미 존재하지만, 지도 생성·공유 및 통신 분할 하에서의 지도 손실 복구를 직접 해결한 연구로 볼 수는 없다. 본 연구는 map/component 단위의 복구 가능 손실과 실제 탐색 임무 지표를 중심에 두어야 구분된다.
