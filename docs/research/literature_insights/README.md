# 문헌 인사이트 (주제별)

다중에이전트 강화학습/로보틱스 논문을 한 편씩 읽고, `MA-SLAM-Goal-Selection`의 "우리 설계"(env.py
`RewardConfig`, `sim2d/faults.py`+`sim2d/relay_policy.py`, `docs/large_scale/REPORT_SCALE_BENCHMARK.md`)와
견주어 뽑은 구조화된 인사이트를 주제별 파일로 나눠 기록한다.

## 확인 방법

- 원문은 `archive/papers/`가 1차 출처다. 다만 PyMuPDF로 미리 추출해 둔 전체 영문
  텍스트가 `thesis/raw/<제목>.txt`에 있으면 그것을 먼저 읽고(내용이 PDF 본문과 동일), 없거나
  비정상적으로 짧을 때만 원본 PDF를 연다. 각 항목에 `verified_from`(raw_txt/pdf)을 남긴다.
- 본문에서 직접 확인한 내용만 적는다. 논문 자신의 결과가 아니라 "관련 연구" 절에서 다른 논문을
  인용/요약한 문장으로만 확인된 내용은 `secondary: true`로 표시한다.
- 관련 내용을 찾지 못한 논문은 해당 주제 파일에 항목을 추가하지 않는다.

## 주제 파일

- [reward_design.md](reward_design.md) — 보상 함수·인센티브 설계, 특히 에이전트 수에 따른 보상 스케일링
- [cooperation_credit.md](cooperation_credit.md) — 협업 신용 배분·역할 분담·counterfactual/difference reward류
- [fault_tolerance_relay.md](fault_tolerance_relay.md) — 로봇 고장·통신 릴레이·네트워크 복원력
- [evaluation_methodology.md](evaluation_methodology.md) — 에이전트 수·맵 크기·고장 상태·이동거리·소요시간별
  비교 실험 설계
- [comm_limited_relay_reuse.md](comm_limited_relay_reuse.md) — 통신 제한 탐색에서 고장 로봇을 정지 중계로 다시 쓰는 주제의
  선행 연구와 남는 빈틈(2026-10-06). 읽은 논문 목록과 확인 방법은 그 파일 안에 따로 있고, 아래 "처리한 논문" 표에는 넣지 않았다.

## 우리 설계 (비교 기준, 요약)

- 프로젝트: `MA-SLAM-Goal-Selection`, 협조적 다중로봇 능동 SLAM, RL로 매 결정 스텝마다 각 로봇에게
  목표 맵 셀(goal cell)을 배정. 학습 알고리즘은 파라미터 공유 Masked IPPO.
- 보상: `env.py` `RewardConfig` — step/invalid/no_progress/collision 페널티, frontier_utility_coef,
  path_length_coef, free_cell_reward/obstacle_cell_reward(고정값, 에이전트 수 무관),
  team_delta_free_coef(0.01, 팀 신규 탐사 셀 델타를 에이전트 수 n으로 나눠 배분 — 유일하게 에이전트
  수를 반영하는 항), individual_discovery_coef(v2, 동시 발견 시 1/기여자수 지분), collision/social
  margin/progress/success_bonus(v2). 문제의식: 에이전트 수가 늘수록 고정값 항목의 합이 자연히
  커진다.
- 고장/역할: `sim2d/faults.py`(AgentStatus: ACTIVE/ACTUATOR_FAILED/SHUTDOWN, 하드웨어 사실),
  `sim2d/comm.py`(통신 그래프, 고장 로봇도 릴레이 노드로 남음), `sim2d/relay_policy.py`(AgentRole:
  NORMAL/RELAY, 정책 결정 — `AgentStatus`와 분리, `GreedyCDSPolicy`로 정상 로봇 일부를 연결 지배집합
  휴리스틱으로 릴레이에 추가 배정). 핵심: 고장 로봇을 장애물이면서 동시에 통신 릴레이로 재활용.
- 평가: `docs/large_scale/REPORT_SCALE_BENCHMARK.md`는 현재 에이전트 수(4~128)별 처리 속도만 측정.
  고장 상태·맵 크기·이동거리·소요시간 비교 프레임워크는 미구현(설계 3단계 예정).

## 처리한 논문

| 논문 | 저자/게재지 | verified_from | 주제 |
|---|---|---|---|
| Joint Multi-Agent Reinforcement Learning and Message-Passing for Distributed Multi-UAV Network Management using Conflict Graphs | Y. Cho, H. Lee, S. Park, J. Kim (Korea Univ./Sookmyung Women's Univ.), NOMS 2025 (IEEE/IFIP), DOI 10.1109/NOMS57970.2025.11073688 | raw_txt | reward_design, cooperation_credit, fault_tolerance_relay, evaluation_methodology |
| Decision Transformer: Reinforcement Learning via Sequence Modeling | Chen, Lu et al. (UC Berkeley/FAIR/Google Brain), arXiv:2106.01345 | raw_txt | reward_design, cooperation_credit, evaluation_methodology |
| Farthest Agent Selection With Episode-Wise Observations for Real-Time Multi-Agent Reinforcement Learning Applications | 미확인(저자/게재지 본문에서 확인 안 함) | raw_txt | reward_design, cooperation_credit, evaluation_methodology |
| Hierarchical Reinforcement Learning for Swarm (제목 일부) | 미확인(저자 본문 미확인), arXiv:2406.07877v2 | raw_txt | reward_design, cooperation_credit, evaluation_methodology |
| Multi-Agent Path Finding via Offline RL and LLM Collaboration | Atasever 외(USC), arXiv:2509.22130, 2025 | raw_txt | reward_design, cooperation_credit, evaluation_methodology |
| Multi-agent Reinforcement Learning: A Survey (제목 일부) | Huh & Mohapatra, arXiv:2312.10256v2 | raw_txt | reward_design, cooperation_credit, fault_tolerance_relay, evaluation_methodology |
| UAV Swarm Path Planning with Reinforcement Learning for Field Prospecting | Puente-Castro et al., 2021, arXiv:2106.02322v1 | raw_txt | reward_design, cooperation_credit, fault_tolerance_relay, evaluation_methodology |
| The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games | Yu et al., NeurIPS 2022 (Datasets & Benchmarks) | raw_txt | reward_design, cooperation_credit, fault_tolerance_relay, evaluation_methodology |
| Coordinated Multi-Robot Exploration | Burgard, Moors, Stachniss, Schneider; venue 미확인 | raw_txt | reward_design, cooperation_credit, fault_tolerance_relay, evaluation_methodology |
| Multi-Agent Cooperation via Graph Convolutional Reinforcement Learning | 미확인(저자 본문 미확인), IEEE ICTC 2025 | raw_txt | cooperation_credit, fault_tolerance_relay, evaluation_methodology |
| SGN-CIRL: Scene Graph-based Navigation with Curriculum, Imitation, (RL 논문, 제목 일부) | 미확인(저자 본문 미확인), arXiv:2506.04505v1 | raw_txt | reward_design, evaluation_methodology |
| Learning-based Resilient Dynamic Routing for Fault-Tolerant Robust LEO Satellite Networks | 미확인(저자/게재지 본문에서 확인 안 함) | raw_txt | reward_design, fault_tolerance_relay, evaluation_methodology |
| Frontier-Based Exploration Using Multiple Robots | Yamauchi, 1998; venue 미확인 | raw_txt | fault_tolerance_relay, evaluation_methodology |
| A Frontier-Based Approach for Autonomous Exploration | Yamauchi, 1997; venue 미확인 | raw_txt | evaluation_methodology |
| LaCAM: Search-Based Algorithm for Quick Multi-Agent Pathfinding (제목 일부) | 미확인(저자 본문 미확인) | raw_txt | evaluation_methodology |
