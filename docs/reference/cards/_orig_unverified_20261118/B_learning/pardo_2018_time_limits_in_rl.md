# Time Limits in Reinforcement Learning

## 서지
- 저자: Fabio Pardo, Arash Tavakoli, Vitaly Levdik, Petar Kormushev
- 제목: Time Limits in Reinforcement Learning
- venue(학술지·학회 전체 이름): International Conference on Machine Learning (ICML 2018), Proceedings of Machine Learning Research
- 연도 / 권(호) / 쪽 / 월: 2018 / PMLR vol. 80 / pp. 4045-4054 / July 2018 (Stockholm, Sweden)
- DOI 또는 arXiv ID: 확인하지 못함 (arXiv:1712.00378)
- 확인한 파일 또는 URL: https://arxiv.org/abs/1712.00378 및 PMLR vol. 80 출판본 대조
- 원문 형태: arXiv 선공개본 및 PMLR 출판본 대조

## 문제 정의
강화학습 환경에서 시뮬레이션의 계산 예산이나 시간 제한(time limits)으로 인해 에피소드가 중단될 때, 관행적으로 에이전트에게 `done=True` 플래그를 전달하고 다음 상태의 가치를 0으로 리셋하는 오류가 만연해 있다. 본 논문은 이러한 관행이 환경의 본질적인 마르코프 성질(Markov Property)을 파괴하고, 상태 혼칭(state aliasing), 인공적 가치 붕괴(artificial value collapse), 그리고 심각한 수평선 편향(horizon bias)을 유발하여 정책 학습을 실패로 이끄는 원인을 수학적으로 규명하고 해결책을 제시하고자 한다.

## 해결 방법과 핵심 아이디어
- Termination과 Truncation의 수학적 구분(Section 3, pp. 4046-4047):
  강화학습에서 에피소드 종료 사건을 두 가지로 엄밀히 분리한다:
  1) 환경적 자연 종료(Environmental Termination): 목표 도달, 실패/사망 등 MDP 자체의 흡수 상태(absorbing state). 이후 기대 보상이 0이므로 벨만 최적 타겟은 $y_t = R_{t+1}$.
  2) 인위적 시간 절단(Artificial Truncation): 환경 자체는 계속 진행될 수 있으나 훈련 편의상 에피소드를 강제로 중단한 상태. 잔여 기대 가치가 0이 아니므로 반드시 다음 상태 가치로 부트스트래핑해야 한다: $y_t = R_{t+1} + \gamma V(S_{t+1})$ (Partial-Episode Bootstrapping, PEB).
- 유한 지평 태스크의 시간 인식(Time-Awareness):
  주어진 고정 시간 $T$ 안에 탐색 성과를 극대화하는 과제라면, 상태 공간에 현재 스텝 $t$ 또는 잔여 시간 $T-t$를 관측 변수로 명시적으로 포함해야 전이 확률 $P(s_{t+1}|s_t, a_t)$가 시간에 불변이 되어 Markov 성질이 유지된다(Section 4, p. 4047).
- 실험 검증: Tabular Q-learning과 온폴리시 PPO(Proximal Policy Optimization)를 사용하여 이론적 예측을 검증함(Section 5, p. 4048).

## 성능 기여
- 비교 대상: Time-unaware naive termination (표준 Gym 관행: $V(S_T)=0$) vs Time-aware (상태에 잔여 시간 포함) vs Partial-Episode Bootstrapping (PEB).
- 비교 환경: MuJoCo 기반 OpenAI Gym 연속 제어 환경(Hopper, Walker2d, HalfCheetah, Reacher, InvertedPendulum 등).
- 학습 예산: PPO 및 Tabular Q-learning, 수백만 스텝 훈련, 다중 시드 평가.
- 정량 결과 (Section 5, pp. 4048-4052, Fig. 3-4):
  - Truncation 시점을 자연 종결($V=0$)로 처리한 표준 PPO는 에피소드 종료 지점($t \to T$)에 가까워질수록 가치 함수가 인위적으로 0으로 수축하는 '인공적 가치 붕괴'를 겪었으며, 이로 인해 종료 직전 상태들의 학습 신호가 완전히 파괴됨.
  - 시간 인식(Time-awareness) 피처를 추가하거나 부분 에피소드 부트스트래핑(PEB)을 적용한 경우, 가치 추정의 분산이 대폭 감소하고 전 환경에서 최종 평균 보상이 비약적으로 상승함.
  - 본 연구의 이론은 훗날 OpenAI Gym 0.26 및 Farama Gymnasium API에서 `terminated`와 `truncated` 불리언을 공식 분리하게 만든 근본적 토대가 됨.

## 한계 및 후속 연구 과제
- 저자가 밝힌 한계: 연속 제어 벤치마크 물리 시뮬레이션 환경에 집중되어 있으며, 동적 지도 작성이나 다중 로봇 SLAM과 같은 공간 정보 수집 도메인에 대한 구체적 실험은 포함되지 않았다.
- 원문을 읽고 판단한 한계: 탐색률 임계값(예: 95% 도달)에 의한 조기 종료는 고정 스텝 타임아웃과 달리 상태 의존적인 동적 임계치이므로, 임계값 직전에서 정책이 장기 협력을 포기하고 근시안적 꼼수로 수렴하는 경계 왜곡 문제는 단순 PEB만으로 해결되지 않으며 고정 수평선 평가 체계가 병행되어야 한다.

## 본 연구와의 관련성 및 차별점
- 공통 지침 2절의 열린 질문 2번(학습 정책이 비학습 휴리스틱에 뒤처지는 원인 및 보상 설계)의 핵심 이론적 근거이다.
- 차별점: 본 연구는 16대 로봇의 능동 SLAM 탐색 정책(masked IPPO)을 다루는 반면, Pardo et al.은 일반 강화학습(PPO/Q-learning)에서의 시간 제한과 부트스트래핑 편향 이론을 정립한다.
- 다섯 가지 가설에 대한 근거:
  - (1) 학습량 부족: 간접 지지. 시간 피처가 누락되면 동일 관측에 대해 시간대에 따라 다른 가치가 할당되어 상태 혼칭(State Aliasing)이 발생하고 벨만 오차의 분산이 폭증하여 수렴에 훨씬 많은 표본이 필요하게 된다.
  - (2) 큰 행동 공간: 근거 없음.
  - (3) 약한 속도 신호 보상: 결정적 지지. 본 연구의 masked IPPO가 95% 임계값 도달 시 에피소드를 흡수 상태($V=0$)로 끊어버리거나 고정 타임아웃에서 Truncation을 Termination으로 오인할 경우, 에피소드 후반부의 상태 가치가 인위적으로 붕괴(Artificial Value Collapse)하여 "빨리 탐색해야 한다"는 장기 가치 경사 신호가 완전히 소멸한다. 시간 경과 정보를 관측에 주입하고 올바른 부트스트래핑을 수행해야만 속도 신호가 정책에 온전히 전달될 수 있음을 증명한다.
  - (4) 엔트로피 정규화가 정책을 균등하게 유지: 근거 없음.
  - (5) 모방 초기화의 효과: 근거 없음.
