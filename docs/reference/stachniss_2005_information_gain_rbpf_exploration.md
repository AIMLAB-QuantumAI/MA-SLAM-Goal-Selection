---
title: Information Gain-based Exploration Using Rao-Blackwellized Particle Filters
authors: Cyrill Stachniss, Giorgio Grisetti, Wolfram Burgard
year: 2005
venue: Robotics: Science and Systems (RSS 2005)
archive_path: archive/papers/Information Gain-based Exploration Using Rao-Blackwellized Particle Filters.pdf
raw_text_path: thesis/raw/Information Gain-based Exploration Using Rao-Blackwellized Particle Filters.md
---

# Information Gain-based Exploration Using Rao-Blackwellized Particle Filters 레퍼런스 분석

## 1. 핵심 아이디어 및 방법 요약

이 연구는 점유 격자 지도를 생성하는 RBPF(Rao-Blackwellized Particle Filter) SLAM 프레임워크 상에서 미지 환경 탐색, 지도 작성, 자기 위치 추정을 동시에 해결하는 의사결정 이론적 능동 SLAM 기법을 제안한다.
RBPF의 사후확률 분해 성질을 활용하여 결합 상태 엔트로피를 궤적 엔트로피와 파티클별 격자 지도 엔트로피의 가중합 H(p(x_1:t, m | d_t)) approx H(p(x_1:t | d_t)) + sum_i omega_t^[i] H(p(m | x_1:t^[i], d_t)) 로 분해하고 효율적으로 계산하는 수식 체계를 정립한다.
행동 평가 시 로봇의 목표 지점뿐만 아니라 해당 경로를 따라 이동하면서 획득될 가상 센서 관측을 ray-casting으로 시뮬레이션하여 행동 수행 후 기대 엔트로피 변화량(기대 정보 이득)을 예측한다.
이를 통해 새로운 지형을 탐색하여 지도 불확실성을 낮추는 행동과, 이미 방문한 영역으로 돌아와 루프 클로징(loop-closing)을 수행함으로써 로봇 포즈 불확실성을 낮추는 행동을 단일한 효용 함수(기대 엔트로피 감소량에서 경로 이동 비용을 뺀 값) 내에서 자율적으로 절충한다.
실제 로봇(ActivMedia Pioneer II)과 시뮬레이션 환경에서 미탐색 영역 확장과 적시 루프 클로징을 결합한 일관성 높은 지도 작성을 입증한다.

## 2. MA-SLAM-Goal-Selection 연구에 빌려올 수 있는 구체적 아이디어

우리 연구실의 능동 SLAM 다중 로봇 목표 선택 문제에서, 최근 발견된 반복 왕복(cycling) 현상은 2m(5셀) 단위의 짧은 의사결정 주기에서 경로 상 연속 관측 효과를 보지 못하고 정적 목표 후보의 점 관측 이득만 그리디하게 평가할 때 나타나는 문제와 직결된다.
Stachniss 등이 정립한 결합 엔트로피 공식 및 경로 적분 정보 이득(expected information gain along the path) 개념을 차용하여, 로봇의 목표 선택 보상 함수에 단순 미탐색 셀 커버리지뿐만 아니라 궤적 불확실성 감소 보상을 연계할 수 있다.
또한 로봇이 좁은 복도나 교차로에서 직전 위치로 되돌아가는 행동을 평가할 때, 그것이 단순 루프 클로징인지 아니면 불필요한 왕복 진동인지를 판단하기 위해 기대 포즈 엔트로피 감소 임계치를 설정하는 필터링 메커니즘을 DRL 행동 마스킹에 적용할 수 있다.
이는 의사결정 횟수(decisions)가 비학습 로컬 프론티어 휴리스틱(56회)보다 156회로 비대해진 현상을 제어하고 탐색 효율성을 극대화하는 이론적 지침이 된다.

## 3. 이 연구의 한계와 우리 연구의 기여 포인트

본 논문은 단일 로봇만을 대상으로 설계되어 다중 로봇 간 분산 협력, 상호 간섭 회피, 대역폭 제약 통신 하에서의 분산 지도 병합을 전혀 다루지 않는다.
또한 모든 파티클에 대해 가상 관측 ray-casting을 수행하고 결합 엔트로피를 수치 적분하는 방식은 연산 복잡도가 매우 높아, 16대 로봇이 동시에 실시간 의사결정을 내려야 하는 대규모 분산 능동 SLAM 환경에 직접 적용하는 것은 계산상 불가능하다.
이러한 연산적 및 다중 로봇 확장성의 한계는, 복잡한 공간 정보 평가와 조율을 오프라인 DRL 학습을 통해 경량 신경망 가중치로 압축하고, 온라인에서는 통신 제약 하에서도 밀리초 단위로 자율 목표를 선택하게 만드는 우리 MA-SLAM-Goal-Selection 연구의 핵심 필요성을 강력하게 뒷받침한다.
