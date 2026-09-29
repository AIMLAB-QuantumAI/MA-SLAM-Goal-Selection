# docs/large_scale

1~128대 다중 에이전트로 확장한 2D 시뮬레이터(`env.py`, `sim2d/`)와 계층형 계획·제어 스택의 설계 문서 모음이다. 파일 이름에는 순번을 붙이지 않는다
([NAMING_CONVENTION](../NAMING_CONVENTION.md)의 주제 폴더 규칙 — 순번은 폴더마다 따로 쓰거나(`docs/research/`), 이 폴더처럼 아예 안 쓴다).

| 문서 | 내용 |
|---|---|
| [SPEC_LARGE_SCALE_ENV.md](SPEC_LARGE_SCALE_ENV.md) | 환경 명세: 에이전트 1~128대와 ID, 246x146 타일 지도(벽 한 겹 공유, 세로 벽 통로 2개·가로 벽 통로 3개), 로컬 관측과 KNN, 장애 상태와 통신, 보상 v2, 하위 호환 규칙 |
| [SPEC_HIERARCHICAL_STACK.md](SPEC_HIERARCHICAL_STACK.md) | 계층형 스택 명세: 전역 계획기 6종, 지역 계획기 4종, 제어기 10종, CBF 안전 필터와 실행기(키네마틱 백엔드) |
| [REPORT_RELATED_WORK.md](REPORT_RELATED_WORK.md) | 관련 문헌 조사(경로계획: ORCA/CBF/RRT 등): 아카이브에서 원문으로 확인한 것과 확인하지 못한 것(미확인)을 구분한 표, 내려받을 후보 목록 |
| [REPORT_SCALE_BENCHMARK.md](REPORT_SCALE_BENCHMARK.md) | 처리량 벤치마크와 병목 제거 기록. **수치는 지도가 250x150이던 때의 값**이라 새 지도(246x146)로 재측정해야 한다 |
| [SPEC_QUANTUM_MESH_INTEGRATION.md](SPEC_QUANTUM_MESH_INTEGRATION.md) | 메쉬 릴레이/역할 배정을 나중에 양자(QUBO/QAOA) 정책으로 교체할 수 있게 설계하는 문서. 기존 학습 파이프라인과 하위호환을 유지하면서 `RelayAssignmentPolicy` 확장 지점을 만드는 단계별 계획 |
| [REPORT_RELATED_WORK_REWARD_DESIGN.md](REPORT_RELATED_WORK_REWARD_DESIGN.md) | 보상 설계 관련 문헌 정리(에이전트 수에 따른 보상 스케일링 포함), 11편 |
| [REPORT_RELATED_WORK_COOPERATION_CREDIT.md](REPORT_RELATED_WORK_COOPERATION_CREDIT.md) | 협업·신용 배분과 역할 분담 관련 문헌 정리, difference reward류 |
| [REPORT_RELATED_WORK_FAULT_TOLERANCE_RELAY.md](REPORT_RELATED_WORK_FAULT_TOLERANCE_RELAY.md) | 고장내성·통신 릴레이 관련 문헌 정리 — `sim2d/relay_policy.py` 설계와 대조 |
| [REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md](REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md) | 에피소드 비교 평가 방법론 관련 문헌 정리 — 3단계(비교 프레임워크) 설계 입력 |
| [REPORT_RESEARCH_POSITIONING.md](REPORT_RESEARCH_POSITIONING.md) | 위 4편을 근거로 정리한 이 프로젝트의 연구 차별점·기여. 양자 확장은 후속 과제로만 언급(지금 구현 아님) |
| [SPEC_REWARD_AGENT_COUNT_SCALING.md](SPEC_REWARD_AGENT_COUNT_SCALING.md) | 에이전트 수(N)가 늘수록 일부 보상 항의 팀 총합이 그대로 N배가 되는 문제의 코드 감사와 `RewardConfig.team_scaling_mode`/`team_scaling_terms` 옵트인 설계(`inv_n`/`inv_sqrt_n`) |
| [SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md](SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md) | 보상 스케일링(Stage 1a)·RELAY 협업 보너스(Stage 1b) 학습 어블레이션 캠페인. RELAY는 P0~P4 구현 완료(2026-09-29). Stage 1a Phase 1 스크리닝 18런 실행 완료 — 결과는 §4.1(기계적으로는 승격 후보가 나오지만 효과 크기가 작아 승격 보류) |
| [SPEC_AGENT_WEAR_AND_HAZARD_MODEL.md](SPEC_AGENT_WEAR_AND_HAZARD_MODEL.md) | `sim2d/faults.py`의 시간 노후화(`hazard_growth`)·충돌 누적 손상(`wear_*`) 옵트인 설계 — 로코봇(Interbotix LoCoBot, Create3+WX250s) 실제 배터리 스펙 그라운딩(`docs/equipment/LoCoBot/`), 모터 열화 곡선은 원문 근거 없어 명시적 가정으로 표시 |
| [SPEC_LOCOBOT_REALISTIC_DYNAMICS.md](SPEC_LOCOBOT_REALISTIC_DYNAMICS.md) | LoCoBot 실측 스펙을 `deploy/config.py`(V_MAX/W_MAX 기본값 교체)·`isaac_marl/robots.py`(바퀴 반지름/트랙 폭 교체)·루트 2D 시뮬레이션(`RobotLimits` 옵트인 오버라이드, `--robot-limits-json`/`REALISTIC_LOCOBOT_LIMITS`)에 반영한 기록. "1칸=1미터" 가정과 계산 추정치(w_max 등)를 스펙 값과 구분 |
| [SPEC_EPISODE_COMPARISON_FRAMEWORK.md](SPEC_EPISODE_COMPARISON_FRAMEWORK.md) | 다축(에이전트 수·장애 상태·맵 크기) 에피소드 비교 프레임워크(구현 완료, 2026-09-29): `episode_runtime.py`(matplotlib 미의존) 분리, `scripts/compare_episodes.py`의 실험 그리드·시드 수·에이전트별 이동거리 지표·출력 포맷, 스테이지 3 ablation과의 의존 순서 |

## 알아둘 것

- 지도는 이웃한 타일이 테두리 벽 한 겹을 공유한다. 5x5 타일은 250x150이 아니라 **246x146**이다(`sim2d/maps.py`의 `tiled_shape`).
- 통로는 `door_layout="even"`(기본)에서 균등 간격의 고정 위치다. 무작위 배치는 `door_layout="random"`으로 고른다.
- 노트북에서의 사용법은 [notebooks/README.md](../../notebooks/README.md), 명령어는 [QUICKSTART](../QUICKSTART.md)를 본다.
