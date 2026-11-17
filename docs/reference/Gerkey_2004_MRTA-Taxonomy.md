---
title: A formal analysis and taxonomy of task allocation in multi-robot systems
authors: Brian P. Gerkey, Maja J Matarić
year: 2004
venue: International Journal of Robotics Research (IJRR), Vol. 23, No. 9, September 2004, pp. 939-954 / Technical Report CRES-03-013, Center for Robotics and Embedded Systems, USC
paper_path: archive/papers/A Formal Analysis and Taxonomy of Task Allocation in Multi-Robot Systems.pdf
raw_text_path: thesis/raw/A Formal Analysis and Taxonomy of Task Allocation in Multi-Robot Systems.md
---

## 핵심 아이디어 및 방법 요약

이 논문은 다중로봇 작업 할당(MRTA, Multi-Robot Task Allocation) 문제를 조합 최적화(combinatorial optimization) 및 운영 연구(operations research) 이론에 기반하여 체계적으로 정식화하고 3차원 축의 분류 체계를 제안한다.
분류 축은 로봇 능력(Single-task robots ST vs Multi-task robots MT), 작업 특성(Single-robot tasks SR vs Multi-robot tasks MR), 시간적 할당 방식(Instantaneous assignment IA vs Time-extended assignment TA)으로 구성된다.
예를 들어 ST-SR-IA는 최적 할당 문제(Optimal Assignment Problem, OAP)로 환원되어 헝가리안 알고리즘을 통해 다항 시간 O(mn^2)에 해결되거나 탐욕적 경매 방식(MURDOCH 등)을 통해 반복 할당 시 2-competitive, 온라인 할당 시 3-competitive 경쟁비를 가진다.
반면 ST-SR-TA는 다중 외판원 문제(M-TSP) 또는 차량 경로 문제(VRP)로 환원되어 강한 NP-난해(strongly NP-hard) 특성을 가지며 휴리스틱 탐색을 요한다.
저자들은 매트로이드(matroid) 이론과 탐욕 선택 속성(greedy-choice property)을 통해 기존 경험적 경매 및 시장 기반 구조들이 어느 최적화 문제의 근사 해법인지 이론적 성능 상한을 도출한다.

## MA-SLAM-Goal-Selection 연구 적용점

MA-SLAM-Goal-Selection의 16대 로봇 능동 SLAM 목표 선택 문제는 이 분류 체계상 온라인 환경에서 주기적으로 단일 프론티어 목표를 선택하는 반복적 ST-SR-IA 문제로 규정할 수 있다.
TASK-165에서 확인된 logistics 지도 cycling 현상은 5셀(2m) 이동 후 목표를 즉시 재선택하는 근시안적 순간 할당(Instantaneous Assignment) 구조가 원인이다.
과거 방문 이력이나 시간 확장 경로 계획(Time-extended Assignment)에 대한 약속(commitment) 없이 매 스텝 argmax로 탐욕적 결정을 내리면서 동일 관측이 복원될 때 반대 방향 목표로 즉시 진동하는 폐회로가 형성된다.
따라서 본 연구의 강화학습 정책에 시간 확장적 약속 메커니즘(선택된 프론티어 도달 시까지 목표 유지, 또는 ST-SR-TA 형태의 순차 목표 큐 도입)이나 타부(tabu) 리스트 형태의 상태 의존성 제약을 도입하는 정당성을 본 논문의 분류 이론에서 도출할 수 있다.
또한 16대 로봇이 동일 프론티어 후보를 두고 유효 행동 확률이 평평해지는 현상(entropy 0.98~0.99)은 상호 정보 이득이 얽힌 효용 행렬의 특수성에 기인하므로, 단순 독립 효용 가정이 아닌 상호작용을 반영한 가치 함수 설계가 필요함을 뒷받침한다.

## 연구의 한계점 및 본 연구의 기여 공백

저자가 직접 밝힌 한계는 범용적 분류 체계를 제공하는 대가로 최악 조건 경쟁비(예: 3-competitive)와 같은 매우 느슨한(loose) 거시적 특성 분석에 그치며, 실제 센서 기반 효용 랜드스케이프(utility landscape)의 공간적 구조와 동적 변화를 반영하지 못한다는 점이다.
또한 정적이고 독립적인 효용 행렬을 가정하므로, 16대 로봇이 대역폭 제한 통신 하에서 미지의 지도를 능동적으로 확장하며 프론티어가 실시간으로 생성·소멸하는 협력 SLAM의 동적 결합을 설명하지 못한다.
우리 연구는 이러한 고전적 ST-SR-IA/TA 가정의 한계를 넘어, 통신 제약 하에서 분산 심층 강화학습을 통해 동적 프론티어 효용을 실시간으로 학습하고 추론 시 확률적 샘플링과 이동 지평 균형을 통해 cycling을 해소함으로써 실시간 능동 SLAM 목표 선택의 성능 공백을 메운다.
