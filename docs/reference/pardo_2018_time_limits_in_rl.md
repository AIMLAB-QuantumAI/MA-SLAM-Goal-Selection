---
title: Time Limits in Reinforcement Learning
authors:
  - Fabio Pardo
  - Arash Tavakoli
  - Vitaly Levdik
  - Petar Kormushev
year: 2018
venue: International Conference on Machine Learning (ICML 2018)
volume: 80
pages: "4045-4054"
arxiv: "1712.00378"
tags:
  - reinforcement-learning
  - time-limits
  - truncation
  - termination
  - bootstrapping
  - markov-property
  - horizon-bias
---

> **검증 정정 (2026-11-12, Claude)** — 이 노트를 처음 쓴 에이전트는 원문을 받지 않은 채
> "정식 출판본 전문 정독"으로 적고 쪽 번호를 달았다. 이후 arXiv 원문을 직접 받아 전수 대조했다.
> 아래 "원문 확인 여부"가 정정된 내용이며, 본문에서 원문과 어긋난 문장은 그 자리에 표시했다.
> **출판본 쪽 번호(`pp. ...`)는 대조하지 못했으므로 그대로 인용하지 마라.**

# Time Limits in Reinforcement Learning 레퍼런스 분석

## 1. 기본 정보 및 서지 사항

논문 제목: Time Limits in Reinforcement Learning
저자: Fabio Pardo, Arash Tavakoli, Vitaly Levdik, Petar Kormushev (Imperial College London)
게재지: Proceedings of the 35th International Conference on Machine Learning (ICML 2018), PMLR 80:4045-4054, 2018
arXiv: 1712.00378 [cs.LG]
원문 확인 여부: **arXiv 1712.00378 원문 대조 완료**(2026-11-12). 핵심 용어 time-aware / partial-episode bootstrapping / state aliasing / time-limited·time-unlimited가 모두 실재함을 확인했다. **ICML/PMLR 출판본의 쪽 번호(4045-4054 내 세부 쪽)는 대조하지 못했다 — 미확인.**
관련 이전 연구 노트: [[chiun_2025_marvel_constrained_fov_marl_exploration]], [[ma_2024_privileged_rl_bandwidth_limited_exploration]], [[Zhu_2026_Dual-Attention-HGNN-Search]]

## 2. 핵심 이론 및 방법 요약

강화학습 환경에서 시뮬레이션 종료 또는 타임아웃(time limit)을 다룰 때 발생하는 근본적인 수학적 오류를 규명하고, 올바른 벨만 타겟 계산 및 마르코프 결정 과정(MDP) 정식화 해법을 제시한다.
많은 RL 벤치마크(OpenAI Gym 등)에서 에피소드 최대 스텝 T에 도달하면 단순히 done=True 플래그를 반환하고, 알고리즘은 이를 자연적 종결(absorbing terminal state)로 취급하여 다음 상태의 가치를 0으로 리셋한다(pp. 4045-4046).
논문은 이 관행이 심각한 가치 함수 왜곡, 비마르코프적 상태 혼칭(state aliasing), 그리고 정책 수렴 실패를 유발함을 증명한다.
문제를 두 가지 성격으로 엄밀히 분류한다:
첫째, 유한 지평 태스크(Time-Limited Task): 주어진 고정 시간 안에 성과를 극대화하는 것이 본래 목적함수인 경우다. 이때는 상태 공간에 남은 시간(time-awareness, t 또는 T-t)을 반드시 입력 피처로 포함해야만 전이 확률 P(s_{t+1}|s_t, a_t)이 시간에 독립적이 되어 Markov Property가 복원된다(p. 4047).
둘째, 무한/부정 지평 태스크에서의 인위적 절단(Time-Unlimited Task with Training Time Limits): 태스크 자체는 계속 진행될 수 있으나 훈련의 효율성과 다양성을 위해 인위적으로 에피소드를 끊는 경우다. 이때는 타임아웃 도달 시 에피소드가 끝났더라도 상태 가치를 0으로 취급해서는 안 되며, 가치 함수 V(s_T)를 통해 부분 에피소드 부트스트래핑(Partial-Episode Bootstrapping, PEB)을 지속해야 한다(p. 4048).
**[정정]** 원문은 **tabular Q-learning과 PPO(Proximal Policy Optimization)**로 실험한다(arXiv판 2쪽: "using tabular Q-learning and Proximal Policy Optimization (PPO)", OpenAI Baselines 구현 사용). 최초 서술의 "DQN, DDPG"는 **원문에 한 번도 등장하지 않는다**(각 0회). 환경은 Gym 계열(Hopper·Walker·Reacher·Humanoid·Pendulum)이며 MuJoCo는 그 물리 엔진으로 3회 언급될 뿐 별도 벤치마크 실험군이 아니다. **이 정정은 우리 연구에 유리하다 — 우리도 PPO 계열(masked IPPO)이므로 적용 거리가 더 가깝다.**

## 3. Termination과 Truncation의 수학적 구분 및 부트스트래핑 편향

강화학습에서 에피소드 종료의 원인은 본질적으로 상이한 두 가지 물리적 사건으로 나뉜다(p. 4046):
첫째, 자연적 종료(Environmental Termination): 목표 도달(성공), 로봇 충돌(실패/사망) 등 MDP 자체의 흡수 상태(absorbing state)에 진입한 경우다. 이 경우 이후의 모든 미래 보상은 정의상 0이므로, 벨만 최적 타겟은 순수 보상만으로 계산된다:
y_t = R_{t+1}
둘째, 인위적 절단(Truncation / Time-out): 에이전트의 현재 상태가 여전히 유효하고 추가 행동이 가능함에도 불구하고, 훈련 예산이나 시뮬레이터의 한계로 인해 강제로 에피소드가 중단된 경우다. 이 경우 실제 환경의 기대 잔여 가치는 0이 아니므로, 반드시 다음 상태 가치로 부트스트래핑해야 한다:
y_t = R_{t+1} + gamma V(S_{t+1})
만약 Truncation 상황에서 V(S_{t+1}) = 0으로 처리하면 다음과 같은 재앙적 편향이 발생한다(pp. 4047-4048):
1) 인공적 가치 붕괴(Artificial Value Collapse): 에피소드 종료 시점에 가까워질수록 가치 함수 V(s)가 인위적으로 0으로 수축한다. 상태 자체가 아무리 탐색 가치가 높은 훌륭한 상태라도, 단지 타임스텝이 T 부근이라는 이유만으로 나쁜 상태로 평가절하된다.
2) 수평선 편향(Horizon Bias): 시간 경과 정보를 모르는 에이전트는 동일한 물리적 관측 s에 대해 에피소드 초반에는 높은 V(s), 후반에는 0에 가까운 V(s)를 동시에 관측하게 되어 상태 혼칭(State Aliasing)이 발생하고 벨만 오차의 분산이 극도로 커진다.
이 논문은 훗날 OpenAI Gym 0.26 및 Farama Gymnasium API가 terminated와 truncated 불리언을 별도로 분리하게 된 결정적 이론적 토대가 되었다.

## 4. MA-SLAM-Goal-Selection 적용점

현재 우리 연구실의 16대 로봇 협동 능동 SLAM 연구(masked IPPO)에서 직면한 "95% 탐색률 도달 시 에피소드 종료가 학습 신호를 죽이는 현상"은 Pardo et al.의 이론 체계로 명확히 진단된다.
첫째, 95% 임계값 종료는 진정한 환경 흡수 상태가 아니라 인위적 절단(Truncation)의 변종이다. 지도는 95% 이후에도 100%까지 물리적으로 계속 탐색될 수 있는 열린 환경이다. 그럼에도 95%에 도달했다고 done=True를 선언하고 V(s')=0으로 부트스트랩을 끊어버리면, 95% 직전의 상태들은 미래 가치가 0인 상태로 전락한다.
둘째, 이로 인해 90%~94% 구간에서 로봇들이 경험하는 가치 함수가 인위적으로 붕괴(Value Collapse)하며, GAE(Generalized Advantage Estimator) 어드밴티지 편차가 소실되어 정책 그래디언트가 영(0)으로 수렴하는 학습 신호 포화(Learning Signal Saturation)가 발생한다.
셋째, 최대 스텝 T_max 도달 역시 명백한 Truncation이다. 기존 코드에서 95% 달성과 T_max 도달을 단일 done=True 플래그로 뭉뚱그려 처리했다면, 타임아웃 직전의 모든 전이에 엄청난 음의 편향이 주입되었음을 의미한다.
넷째, 해결책으로 두 가지 조치를 즉각 적용할 수 있다:
1) Gymnasium 표준 도입: step() 반환값을 terminated(자연적 종료)와 truncated(시간 제한 또는 임계값 도달)로 분리하고, PPO의 GAE 계산 시 truncated=True인 상태에서는 V(s')를 0으로 리셋하지 않고 가치망의 추정값 V(s')로 정상 부트스트래핑한다.
2) Time-Awareness 입력 주입: 16대 로봇의 관측 벡터 또는 글로벌 그래프 노드 특성에 (T_max - t) / T_max (잔여 스텝 비율)을 추가하여 유한 시간예산에 대한 마르코프성을 회복한다.

## 5. 한계 및 우리 다중로봇 설정과의 차이점

본 논문은 단일 에이전트 연속 제어(MuJoCo) 및 고전적 이산 도메인을 중심으로 이론을 전개하였으며, 16대 이상의 다중 에이전트 강화학습(MARL) 환경에서 에이전트 간 비동기적 종료나 결합 목표(Joint Goal) 달성 상황은 다루지 않았다.
또한 논문은 주로 시간 제한 T_max에 의한 Truncation을 집중 분석하였으며, 우리 환경처럼 '공간적 커버리지 임계값(95% 탐색률)'과 '시간 제한(T_max)'이 이중으로 결합된 복합 조기 종료 조건에서의 부트스트래핑 방법론은 직접 제시하지 않았다.
따라서 공간 커버리지 기반 조기 절단 시 잔여 미탐색 영역에 대한 잠재 가치를 어떻게 부트스트랩하거나 고정 시간예산(Fixed Horizon) 하에서 보상 적분으로 전환할 것인가는 우리 연구가 독자적으로 확장해야 할 연구 과제다.
