---
title: Coordinated Multi-Robot Exploration
date: 2026-10-22
tags:
  - multi-robot-exploration
  - coordination
  - limited-communication
paper_id: P01
status: primary-source-reviewed
---

# Coordinated Multi-Robot Exploration

## 서지 정보

- 저자: Wolfram Burgard, Mark Moors, Cyrill Stachniss, Frank Schneider (PDF 1쪽에서 확인)
- 연도, 게재처, DOI: PDF에서 미확인. 제공된 PDF 첫 페이지에는 제목과 저자만 표기되어 있다.
- 추가 서지 확인(2026-10-22): [공저자 연구실의 출판 목록](https://www.ipb.uni-bonn.de/people/cyrill-stachniss/index.html)에서 2005년, IEEE Transactions on Robotics, 21권 3호를 확인했다. 이 확인은 게재 서지에 한정되며 아래 분석의 원문은 확보한 저자 원고다. 연구실 목록의 페이지 범위는 다른 서지 표기와 불일치가 있어 옮기지 않는다.
- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/Coordinated Multi-Robot Exploration.pdf|PDF 원문]]
- 출처 URL: http://ais.informatik.uni-freiburg.de/staff/stachnis/pdf/burgard05tro.pdf
- 검토 근거: PDF 전문 페이지 1–12. 아래 페이지는 PDF 인쇄 페이지 기준이다.

## 연구 내용

| 항목 | 논문에서 확인한 내용 |
|---|---|
| 연구 목표 | 미지 환경을 여러 로봇이 탐색할 때 도달 비용과 frontier 정보 효용을 함께 고려해 탐색 시간을 줄이고 중복 탐색을 억제한다. 제한된 통신 범위에서의 확장도 다룬다 (PDF 1–4쪽). |
| 방법 | 각 frontier의 효용을 다른 로봇이 배정받은 목표 주변에서 얻을 수 있는 정보와 연동해 낮춘 뒤, 로봇별 이동 비용 대 효용으로 목표를 정한다. 통신이 끊기면 연결된 하위 팀별로 배정하고, 연결 단절 전 마지막 목표 배정을 기억해 불필요한 중복을 줄인다 (PDF 2–4쪽). |
| 데이터·평가 환경 | 실제 실험은 18×14m 실험실에서 Pioneer I 2대와 iRobot B21 1대를 사용했다. 2대 실험은 14×8m 환경과 레이저 센서 범위 5m를 사용했다. 시뮬레이션은 비정형, 사무실, 복도 지도에서 로봇 수 및 통신 범위를 변화시켰다 (PDF 5, 7–9쪽). |
| 지표 | 완전 탐색 시간, 목표 배정 계산 시간, 통신 범위별 평균 탐색 시간 등을 비교했다. 각 시뮬레이션 전략·환경·로봇 수 조건은 45회 반복했고, 논문은 그래프 오차 막대를 5% 신뢰 수준이라고 설명한다 (PDF 7–8쪽). |
| 결과 | 한 2대 실제 환경 사례에서 비협조 방식은 49초가 걸렸고, 협조 방식에서는 로봇들이 서로 다른 방을 맡아 더 빨리 완료했다. 다만 해당 문단은 협조 사례의 정확한 소요 시간을 텍스트로 제시하지 않아 수치를 옮기지 않았다. 시뮬레이션에서 협조 전략은 비협조 전략보다 탐색 시간이 유의하게 짧았고, 통신 범위가 환경 최대 직경의 약 30%이면 무제한 통신 성능에 가까워졌다고 보고한다 (PDF 5, 7–8쪽). |

## 한계와 본 연구와의 관계

저자들은 로봇 고장·파손을 다루지 않았으며 이를 후속 과제로 남겼다 (PDF 10쪽). 지도는 occupancy grid로 구현되지만, 연구의 핵심은 frontier 목표 배정이고 고장 후 map component 분리나 recoverable loss 측정은 평가하지 않는다. 따라서 기본적인 협조 탐색 및 통신 단절 시 재배정은 이미 존재하는 접근이다. 새 기여는 단순한 frontier 배정이나 일반적인 제한 통신 대응으로 주장할 수 없다. IoTJ 맥락에서는 고장으로 인한 실제 지도 손실과 복구 가능성, 통신 단절과 고장의 상호작용을 별도 측정하는 차이가 필요하다.
