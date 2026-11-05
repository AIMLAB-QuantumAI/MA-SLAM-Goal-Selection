---
title: "C2-Explorer: Contiguity-Driven Task Allocation with Connectivity-Aware Task Representation for Decentralized Multi-UAV Exploration"
date: 2026-10-22
tags:
  - multi-uav-exploration
  - limited-communication
  - task-allocation
  - connectivity-graph
paper_id: P08
status: primary-source-reviewed
---

# C2-Explorer: Contiguity-Driven Task Allocation with Connectivity-Aware Task Representation for Decentralized Multi-UAV Exploration

## 서지 정보

- 저자: Xinlu Yan, Mingjie Zhang, Yuhao Fang, Yanke Sun, Jun Ma, Youmin Gong, Boyu Zhou, Jie Mei. PDF는 Xinlu Yan과 Mingjie Zhang을 공동 1저자로, Boyu Zhou와 Jie Mei를 공동 교신저자로 표시한다 (PDF 1쪽).
- 연도·식별자: 2026, arXiv:2603.07699v1, 2026년 3월 8일 업로드 (PDF 1쪽).
- 게재처: 원문에서 최종 게재 정보와 DOI는 미확인이다.
- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/C2-Explorer - Contiguity-Driven Task Allocation with Connectivity-Aware Task Representation for Decentralized Multi-UAV Exploration.pdf|PDF 원문]]
- 출처 URL: https://arxiv.org/pdf/2603.07699.pdf
- 검토 근거: [[projects/MA-SLAM-Goal-Selection/docs/documents/evidence_package/evidence_20261022/P08_fulltext.md|페이지별 원문 추출]] (PDF 1–9쪽).

## 연구 내용

| 항목 | 논문에서 확인한 내용 |
|---|---|
| 연구 목표 | 제한된 통신에서 복잡한 3D 공간을 여러 UAV가 탐색할 때, 균일 분할 때문에 서로 떨어진 미지 영역이 하나의 작업으로 합쳐져 생기는 우회와, 시간에 따라 임무가 불연속적으로 재배정되는 문제를 줄인다 (PDF 1–4쪽). |
| 방법 | Coarse grid 내부에서 connected component labeling으로 분리된 자유·미지 영역을 찾고 connectivity graph의 vertex/edge로 표현한다. 서로 분리된 미지 영역은 별도 task unit으로 나누며 도달 불가 영역은 INVALID로 제외한다. 작업량은 미지 voxel 수로 표시하고, task 간 이동비용에 그래프 이웃성 기반 contiguity penalty를 적용해 CVRP로 할당한다. 연결 범위 내 최저 ID UAV가 임시 host가 되어 할당을 조정하고, versioned allocation의 accept/commit/finalize 절차와 timeout rollback으로 task 상태를 동기화한다. 각 UAV는 할당 순서를 따라 coverage-path 및 local TSP 기반 계획을 수행한다 (PDF 2–7쪽). |
| 데이터·평가 환경 | 시뮬레이션은 Cubicle Office(30×30×5m³), Open-plan Office(35×30×5m³), Octa Maze(35×35×5m³)의 3개 환경에서 2·3·4 UAV를 시험하고 시나리오별 10회 반복한다. 통신범위 기준은 5m이며 5·10·15m와 무한 통신 ablation도 한다. 실제 실험은 UAV 3대로 40×31×3m³ 숲과 48×20×3m³ 기둥 있는 건물에서 수행한다 (PDF 7–8쪽). |
| 지표 | 탐색시간, 총 경로 길이, 평균 비행 속도와 그 표준편차를 측정한다. 기준선은 RACER와 FAME이며, 구성요소 ablation은 No-Con 및 No-Graph다 (PDF 5–8쪽). |
| 결과 | Table II에서 4대 기준 C2-Explorer의 탐색시간/경로는 Cubicle 50.9±4.2초/301.7±14.9m, Open-plan 43.0±2.0초/243.9±8.2m, Octa Maze 52.8±7.1초/324.2±32.9m였다. 본문은 각각의 최선 기준선 대비 시간 43.8%, 50.7%, 34.9%, 거리 31.9%, 33.7%, 34.3% 감소를 보고한다 (PDF 6–7쪽). Open-plan 4 UAV ablation은 전체 43.0초·243.9m, No-Con 51.7초·329.6m, No-Graph 90.1초·391.4m였다. 통신범위 5m에서 무한대로 바꾸면 탐색시간이 추가 30.2%, 경로 길이가 12.0% 감소했다. 실제 시연은 두 환경에서 각각 69초와 52초에 끝났지만 반복 수는 세부 결과에 보고되지 않았다 (PDF 7–8쪽). |

## 한계와 IoTJ 제안과의 관계

C2-Explorer는 통신 범위 내에서 task list·지도 chunk·상태를 교환하고 작업 할당을 동기화하는 방식이다. packet loss·out-of-order 메시지에 대한 할당 프로토콜 설계가 포함되어 있으므로 제한 통신에서의 task coordination이나 메시지 재전송만을 새로운 기여로 내세우기 어렵다 (PDF 2, 4, 6쪽). 그러나 로봇 고장으로 사라지는 지도 정보량, 각 연결 컴포넌트의 회수 가능한 영역, 고장 이후 map delivery 복구를 평가하지 않는다.

IoTJ 연구는 task allocation의 효율과 고장 시 지도 정보 복구를 구분해야 한다. connectivity-aware task representation은 통신 단절이 지도 component를 어떻게 나누는지 표현하는 비교 개념으로 활용할 수 있지만, 제안 평가는 지도 콘텐츠의 회수 가능성 및 손실·복구 지표에 초점을 두어야 한다. 논문은 무선 통신 확장과 drift-resilient coordination을 향후 과제로 두며, 실제 실험은 3대 UAV의 두 환경 시연이므로 통계적 일반화 근거와는 구분해야 한다 (PDF 8쪽).
