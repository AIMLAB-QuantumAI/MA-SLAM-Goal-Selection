---
title: "PRoID: Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying"
date: 2026-10-22
tags:
  - multi-robot-exploration
  - information-delivery
  - relay-planning
  - robot-failure
paper_id: P06
status: primary-source-reviewed
---

# PRoID: Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying

## 서지 정보

- 저자: Seungchan Kim, Seungjae Baek, Micah Corah, Graeme Best, Brady Moon, Sebastian Scherer (PDF 1쪽).
- 연도·식별자: 2026, arXiv:2604.10433v1. PDF 첫 페이지는 2026년 4월 12일 버전을 표시한다 (PDF 1, 9쪽).
- 게재처: 이 원문에서 최종 학술지·학회 게재 정보와 DOI는 미확인이다.
- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/PRoID - Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying.pdf|PDF 원문]]
- 출처 URL: https://arxiv.org/pdf/2604.10433.pdf
- 검토 근거: [[projects/MA-SLAM-Goal-Selection/docs/documents/evidence_package/evidence_20261022/P06_fulltext.md|페이지별 원문 추출]] (PDF 1–9쪽).

## 연구 내용

| 항목 | 논문에서 확인한 내용 |
|---|---|
| 연구 목표 | 제한된 임무 시간 동안 로봇이 관측한 양이 아니라 기지국에 실제 전달한 지도 정보를 최대화한다. 로봇은 더 탐색할지 즉시 복귀해 중계할지 결정하며, 팀원에게 relay 업무를 넘길 수도 있다 (PDF 1, 3–4쪽). |
| 방법 | PRoID는 이미 기지국에 보고했거나 팀원에게 위임한 영역을 제외한 고유 미보고 정보량을 복귀시간으로 나눈 현재 전달률과, 학습된 지도 예측기·경로 ray casting으로 추정한 미래 전달률을 비교한다. 현재 전달률이 미래 값의 α배보다 크면 복귀한다. PRoID-Safe는 Weibull 수명 모델의 생존확률을 두 전달률에 가중해 실패 위험이 커질 때 복귀를 앞당긴다. 통신 범위 안에서는 지도, 궤적, 계획을 공유하며 더 가까운 팀원에게 relay 의무와 정보를 넘긴다 (PDF 4–6쪽). |
| 데이터·평가 환경 | KTH 실내 평면도 데이터셋에서 학습·시험 분할을 만들고, 이미지 inpainting 네트워크를 지도 예측기로 fine-tune한다. 시험은 5개 지도, 로봇 수 2–5대, 로봇 수별 25개 초기 배치로 구성한다. 실패 실험은 Weibull shape k=1.5, scale λ=1100 또는 900, 임무 시간 1000으로 설정한다 (PDF 6쪽). |
| 지표 | 임무 종료 시 기지국 지도 coverage ratio를 주 지표로 보고한다. 기준선은 주기 100/200/300 timestep relay와 Final Relay Only다. 손실 구성요소 및 α 효과도 별도 비교한다 (PDF 6–8쪽). |
| 결과 | 무고장 조건에서 n=3일 때 PRoID coverage는 68.4%, 최선 주기 relay(P=300)는 56.0%, Final Relay Only는 67.1%였다. λ=1100 고장 조건에서 n=3일 때 PRoID-Safe는 60.7%, P=300은 50.9%였고, λ=900에서는 각각 44.1%와 35.5%였다 (PDF 7쪽, 표 I). n=3 무고장 ablation에서 전체 시스템은 67.9%, relay handoff 제거는 59.8%, 궤적·계획 공유 제거는 53.5%였다. α=2.0은 67.9%로 α=1.0의 49.0%와 α=1.2의 61.1%보다 높았다 (PDF 8쪽, 표 II). |

## 한계와 IoTJ 제안과의 관계

PRoID-Safe는 일반적 고장 확률 인지 relay 또는 생존 확률을 이용한 조기 전달을 이미 직접 제안한다. 그러므로 제안 연구가 그 개념만을 새로움으로 내세우면 선행연구와 구별되지 않는다. PRoID의 성공 기준은 기지국에 전달된 coverage이고, 통신은 범위 안에서 연결된 것으로 모델링한다. 고장난 로봇이 가진 지도 조각을 연결 컴포넌트별로 식별해 복구 가능성을 평가하거나, 맵 전달·병합 후 잔존 component 손실을 분석하지 않는다 (PDF 3–6쪽).

IoTJ 연구는 PRoID를 relay 정책 기준선으로 두고, 고장 이후 지도 내용의 회수 가능성·분리 상태·복구 지연을 독립적으로 평가해야 한다. 실험이 KTH 기반 시뮬레이터이고 Weibull 파라미터를 가정하므로, 그 결과를 실기기 고장 확률이나 일반 환경 성능의 증거로 확대하면 안 된다 (PDF 6–8쪽). 논문은 실제 로봇 검증을 향후 과제로 둔다 (PDF 8쪽).
