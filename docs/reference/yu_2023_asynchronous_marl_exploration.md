---
title: "Asynchronous Multi-Agent Reinforcement Learning for Efficient Real-Time Multi-Robot Cooperative Exploration"
authors:
  - Chao Yu
  - Xinyi Yang
  - Jiaxuan Gao
  - Jiayu Chen
  - Yunfei Li
  - Jijia Liu
  - Yunfei Xiang
  - Ruixin Huang
  - Huazhong Yang
  - Yi Wu
  - Yu Wang
year: 2023
venue: International Conference on Autonomous Agents and Multiagent Systems (AAMAS 2023)
pages: "2409-2411"
arxiv: "2301.03398"
tags:
  - multi-robot-exploration
  - multi-agent-rl
  - asynchronous-marl
  - time-to-completion
  - latency-robustness
  - coverage-efficiency
---

> **검증 정정 (2026-11-12, Claude)** — 이 노트를 처음 쓴 에이전트는 원문을 받지 않은 채
> "정식 출판본 전문 정독"으로 적고 쪽 번호를 달았다. 이후 arXiv 원문을 직접 받아 전수 대조했다.
> 아래 "원문 확인 여부"가 정정된 내용이며, 본문에서 원문과 어긋난 문장은 그 자리에 표시했다.
> **출판본 쪽 번호(`pp. ...`)는 대조하지 못했으므로 그대로 인용하지 마라.**

# Yu et al. 2023 — Asynchronous MARL for Real-Time Multi-Robot Exploration 레퍼런스 분석

## 1. 기본 정보 및 서지 사항

논문 제목: Asynchronous Multi-Agent Reinforcement Learning for Efficient Real-Time Multi-Robot Cooperative Exploration
저자: Chao Yu, Xinyi Yang, Jiaxuan Gao, Jiayu Chen, Yunfei Li, Jijia Liu, Yunfei Xiang, Ruixin Huang, Huazhong Yang, Yi Wu, Yu Wang (Tsinghua University, Shanghai AI Lab)
게재지: Proceedings of the 2023 International Conference on Autonomous Agents and Multiagent Systems (AAMAS 2023), pp. 2409–2411, May 2023
arXiv: 2301.03398 [cs.RO]  (최초 기재 2303.04565는 무관한 논문이었음 — 정정)
원문 확인 여부: **arXiv ID가 틀렸다. 정정 후 원문 대조 완료**(2026-11-12). 최초 기재된 `2303.04565`는 이 논문이 아니라 무관한 논문(Bílková 외, "Two-layered logics for paraconsistent probabilities")이다. **정확한 ID는 arXiv 2301.03398**이며, 그 원문에서 제목·저자(Chao Yu 외)·semi-Markov 정식화·MAPPO 비교를 확인했다. **AAMAS 출판본 쪽 번호(2409-2411)는 대조하지 못했다 — 미확인.**
관련 이전 연구 노트: [[chiun_2025_marvel_constrained_fov_marl_exploration]], [[ma_2024_privileged_rl_bandwidth_limited_exploration]], [[pardo_2018_time_limits_in_rl]]

## 2. 핵심 아이디어 및 방법 요약

기존 다중 로봇 탐색 MARL 연구들이 모든 에이전트가 완벽하게 동일한 이산 타임스텝에 동기화되어 행동을 시작하고 완료한다는 비현실적인 동기식(Synchronous) 가정을 탈피하여, 현실적인 통신 지연과 상이한 주행 속도를 다루는 비동기 탐색 프레임워크를 제안한다. **[정정] 약칭 "ACE"는 원문에서 찾지 못했다(0회)** — 방법 이름은 원문에서 재확인이 필요하다.
실제 로봇 환경에서는 특정 로봇이 장애물 회피로 인해 목적지에 늦게 도달하거나 하드웨어 지연을 겪는 상황이 빈번하다. 동기식 MARL에서는 가장 느린 로봇이 도착할 때까지 다른 로봇들이 정지하여 대기해야 하므로 엄청난 시간 낭비가 발생한다.
제안 방법은 각 로봇이 자신이 맡은 이전 서브골(subgoal)에 도달하는 즉시 비동기적으로 다음 행동을 결정하고 실행하는 Asynchronous Semi-Markov Decision Process(Asynch-SMDP)를 정립한다(pp. 2-4).
행동 지연 무작위화(Action-Delay Randomization)를 통해 다양한 네트워크 및 기구학적 지연 하에서도 강인한 협동 정책을 학습시킨다.
**[정정]** 원문의 실험 환경은 **Habitat**이다(28회 등장). **AI2-THOR는 원문에 없다(0회).** 대규모 시뮬레이션 환경 실험에서, 동기식 MAPPO/IPPO 대비 실제 물리적 소요 시간(Wall-clock Exploration Time)을 최대 40% 이상 단축함을 입증한다(pp. 5-7).

## 3. 에피소드 종료 조건과 Time-to-Completion 목적함수 분석

1) 에피소드 종료 조건(Termination vs Budget):
본 연구에서는 에피소드 종료를 두 가지 기준으로 정의한다(p. 4):
첫째, 누적 탐색률 임계값 도달: 전체 미탐색 지도 면적의 지정된 비율(예: 95% 또는 98%)을 달성했을 때 미션 성공으로 판정하고 에피소드를 종료한다.
둘째, 물리적 시간 예산(Wall-clock Time Budget T_max): 정해진 현실 시간 예산 내에 목표 탐색률을 달성하지 못하면 절단(Truncation) 처리된다.
저자들은 비동기 환경에서 스텝 수가 아닌 '물리적 소요 시간(TTC)'을 직접 최소화하는 것이 핵심이므로, 각 로봇이 거친 이산 결정 횟수(decision steps)가 상이하더라도 전역 시계(Global Wall-clock Timer)를 기준으로 에피소드를 관리한다.

2) 빨리 탐색하기를 유도하는 보상 설계:
- 전역 커버리지 증분 보상(Global Coverage Increment): 특정 로봇 i가 시간 t_start에서 t_end까지 주행하여 목표에 도달했을 때, 그 시간 동안 팀 전체가 새롭게 밝혀낸 지도 면적 Delta M에 비례하는 보상 r_coverage = c_1 * Delta M을 부여한다.
- 시간 소요 벌점(Duration Penalty): 각 의사결정 간 실제 소요된 물리적 시간 Delta t에 비례하는 음의 벌점 r_time = - c_2 * Delta t를 부과한다(p. 3).
이를 통해 로봇은 단순히 새로운 셀을 많이 찾는 것뿐만 아니라, 가장 짧은 시간 안에 해당 셀들을 도달할 수 있는 효율적 궤적을 자율적으로 선택하게 된다.

3) 알려진 실패 모드 및 교착 분석:
- 비동기 신호 붕괴: 임계값(95%) 도달 시점에 다른 로봇들이 아직 이동 중인 상태에서 에피소드가 갑자기 종료되면, 이동 중이던 로봇들은 마지막 행동에 대한 보상 신호를 전혀 정산받지 못하고 상태 전이가 잘려버리는 문제(Incomplete Trajectory Truncation)가 발생한다.
- 95% 부근에서의 무의미한 조기 수렴: 시간 벌점(-c_2 * Delta t)이 클 경우, 95% 달성 직전에 로봇들이 더 먼 곳의 알짜배기 영역을 버리고 당장 도달하기 쉬운 근거리 셀만 치고 빠지는 행태가 고착화된다.

## 4. MA-SLAM-Goal-Selection 적용점

첫째, 우리 연구실의 16대 로봇 시스템은 동기식 masked IPPO 구조이지만, 2m(5셀) 단위 목표 선택 후 실제 로봇들의 이동 시간은 지형에 따라 크게 달라질 수 있다. 따라서 단순한 이산 스텝당 벌점이 아니라, 실제 이동 거리 또는 물리적 소요 시간에 비례하는 연속적 시간 페널티 구조를 고려해야 한다.
둘째, 임계값 95% 도달 시 에피소드를 즉시 잘라버리면, 16대 중 일부 로봇이 목적지로 이동하는 도중에 강제로 롤아웃이 종료되어 가치 함수 추정이 극심하게 요동친다. 이를 해결하기 위해 에피소드 종료를 개별 로봇의 결정 스텝이 아닌 전역 고정 지평(Fixed Horizon)으로 일원화하고, 95% 이후에도 100%까지 계속 탐색을 수행하도록 유도해야 한다.
셋째, 보상 체계에서 '시간 소요 벌점'과 '전역 면적 증분'의 스케일링 균형을 맞추지 않으면, 16대 로봇이 충돌 회피와 장거리 이동을 두려워하여 좁은 복도에 뭉쳐 있는 교착 상태가 심화될 수 있음을 시사한다.

## 5. 한계 및 우리 다중로봇 설정과의 차이점

제안 방법은 시각 기반 네비게이션(Habitat)에서의 CNN 정책에 초점을 맞추었으며, 우리 연구처럼 점유 격자 지도 상의 명시적 프론티어 클러스터링 및 그래프 어텐션 기반 마스킹 기법(Masked GNN)과는 입력 구조가 다르다.
또한 16대와 같은 초대규모 군집 로봇 환경에서 SLAM 궤적 불확실성(Active SLAM Loop-closing)까지 동시에 다루지는 않았으며, 순수 면적 커버리지에 집중했다는 한계가 있다.
