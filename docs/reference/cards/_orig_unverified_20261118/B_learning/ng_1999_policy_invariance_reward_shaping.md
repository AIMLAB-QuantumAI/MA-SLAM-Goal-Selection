# Policy Invariance Under Reward Transformations: Theory and Application to Reward Shaping

## 서지
- 저자: Andrew Y. Ng, Daishi Harada, Stuart Russell
- 제목: Policy Invariance Under Reward Transformations: Theory and Application to Reward Shaping
- venue(학술지·학회 전체 이름): International Conference on Machine Learning (ICML 1999)
- 연도 / 권(호) / 쪽 / 월: 1999 / pp. 278-287 / June 1999 (Bled, Slovenia)
- DOI 또는 arXiv ID: 확인하지 못함
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Policy Invariance Under Reward Transformations - Theory and Application to Reward Shaping.md
- 원문 형태: 게재본

## 문제 정의
강화학습에서 환경의 본래 보상이 희소할 때(sparse reward), 학습을 가속화하기 위해 엔지니어들이 직관에 의존하여 임의의 중간 보상(보상 성형, reward shaping)을 추가하는 관행이 빈번하게 사용된다. 그러나 비원칙적으로 설계된 보상 성형은 종종 최적 정책을 본래 의도와 다르게 왜곡하여, 에이전트가 목표를 달성하는 대신 무한히 보상을 채굴하는 순환 루프(positive reward cycles)에 갇히거나 원래 환경에서는 열등했던 준최적 정책으로 수렴하는 심각한 부작용을 일으킨다. 본 논문은 원래 MDP의 최적 정책 집합을 완벽하게 보존(policy invariance)하면서 학습을 가속할 수 있는 보상 변환의 필요충분조건을 수학적으로 규명하고자 한다.

## 해결 방법과 핵심 아이디어
- 잠재 함수 기반 보상 성형(Potential-Based Reward Shaping, PBRS)(Section 3, pp. 279-281):
  임의의 상태 잠재 함수 $\Phi: S \to \mathbb{R}$에 대해, 상태 전이 $(s, a, s')$에 추가되는 성형 보상 $F(s, a, s')$를 다음과 같은 할인 차분(discounted difference) 형태로 정의한다:
  $F(s, a, s') = \gamma \Phi(s') - \Phi(s)$.
- 정책 불변성 정리(Policy Invariance Theorem 1 & 2):
  1) 충분조건(Theorem 1): 보상이 $R'(s, a, s') = R(s, a, s') + F(s, a, s')$로 변환될 때, $F$가 PBRS 형태를 만족하면 변환된 MDP의 최적 가치 함수는 $Q^*_{M'}(s, a) = Q^*_M(s, a) - \Phi(s)$가 되며, 원래 MDP와 변환된 MDP의 최적 정책 집합 $\Pi^*$는 완벽히 동일하게 보존된다.
  2) 필요조건(Theorem 2): 환경 전이 확률 $P$에 대한 가정 없이 임의의 MDP에서 최적 정책 불변성을 보장하려면, $F$는 반드시 PBRS 형태여야만 한다. PBRS 형태를 벗어난 임의의 보상 성형(예: 단순 거리 감소 보상, 속도 가산 보상 등)은 반드시 특정 MDP에서 최적 정책을 왜곡한다.

## 성능 기여
- 비교 대상:
  1) 성형 없는 원래 환경(Unshaped MDP).
  2) PBRS 잠재 보상 성형(PBRS with $\Phi(s)$).
  3) 휴리스틱 비잠재 보상 성형(목표 방향 이동 시 단순 가산 보상 등).
- 비교 환경: 10x10 격자 미로 탐색 과제 및 비선형 동역학 자전거 균형 제어(Bicycle balancing task)(Section 4, pp. 282-285).
- 정량 결과:
  - 휴리스틱 비잠재 보상(목표 방향 이동 시 +1 보상)을 추가한 에이전트는 목표 지점으로 주행하지 않고, 목표 직전에서 전후진을 무한 반복하며 +1 보상을 편취하는 보상 해킹(Reward Hacking) 루프에 고착됨(Section 4.1).
  - 반면 PBRS 형태($\gamma \Phi(s') - \Phi(s)$)를 적용한 경우, 정책의 본래 최적 경로가 완벽히 보존되면서 수렴 속도가 비성형 대비 극적으로 단축됨(자전거 제어 태스크에서 비성형 수천 에피소드 대비 수백 에피소드로 단축, Section 4.2).

## 한계 및 후속 연구 과제
- 저자가 밝힌 한계: 잠재 함수 $\Phi(s)$가 원래 과제의 최적 가치 함수 $V^*(s)$에 가까울수록 학습 가속 효과가 극대화되지만, 복잡하고 미지인 환경에서 우수한 $\Phi(s)$를 설계하는 것은 여전히 도메인 전문성에 의존한다.
- 원문을 읽고 판단한 한계: 단일 에이전트 완전 관측 MDP를 전제로 증명되었으며, 다중 로봇 탐색처럼 다수의 에이전트가 동시에 상호작용하고 부분 관측(POMDP) 및 비정상성(non-stationarity)이 존재하는 시스템으로의 확장은 추가적인 이론적 가정이 필요하다.

## 본 연구와의 관련성 및 차별점
- 공통 지침 2절의 열린 질문 2번(학습 정책이 비학습 휴리스틱에 뒤처지는 원인 및 보상 설계)의 근본적인 수학적 나침반이다.
- 차별점: 본 연구는 다중 로봇 능동 SLAM에서의 목표 선택과 패킷 통신을 다루는 반면, Ng et al.은 일반 강화학습에서의 보상 변환과 최적 정책 불변성 이론을 수립한다.
- 다섯 가지 가설에 대한 근거:
  - (1) 학습량 부족: 간접 지지. 비원칙적 보상 설계는 에이전트를 가짜 지역 최적해로 인도하여 학습량을 아무리 늘려도 올바른 정책을 학습하지 못하게 만든다.
  - (2) 큰 행동 공간: 근거 없음.
  - (3) 약한 속도 신호 보상: 결정적 지지. 본 연구에서 masked IPPO가 프론티어 휴리스틱보다 느린 결정적 원인을 설명한다. 다중 로봇에게 신속한 탐색을 장려하겠다고 임의로 설계한 휴리스틱 속도 보상이나 이동 거리 벌점, 미완료 스텝 페널티가 PBRS 수학적 형식($\gamma \Phi(s') - \Phi(s)$)을 만족하지 않을 경우, 최적 정책 자체가 왜곡되어 로봇이 제자리 회전, 좁은 영역 배회, 또는 극히 보수적인 저속 주행을 '최적'으로 학습하게 된다. 속도 신호 보상이 이론적으로 올바른 잠재 함수 형태로 주어지지 않으면 휴리스틱을 이길 수 없음을 입증한다.
  - (4) 엔트로피 정규화가 정책을 균등하게 유지: 간접 지지. 왜곡된 보상 표면 하에서는 엔트로피 정규화가 비정상적인 탐색을 유발하여 정책 수렴을 더욱 지연시킨다.
  - (5) 모방 초기화의 효과: 근거 없음.
