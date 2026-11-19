# Phase 2b 방법론 문헌 조사 공통 지침 (2026-11-18)

이 문서는 Phase 2b 문헌 작업자 모두가 따르는 공통 지침이다. 작업자별 명세는 각 지시문에 있고, 이 문서와 충돌하면 이 문서가 우선한다. Phase 1 공통 지침(`20261118_phase1_literature_brief.md`)의 카드 양식, 확인 수준 규칙, BibTeX 규칙, 금지 사항은 아래에 명시한 변경을 빼고 그대로 적용된다.

## 1. 이번 조사의 목적

Phase 1과 Phase 2에서 이 연구가 "개선된 성능"을 아직 내지 못했다는 것이 확인되었다. 이번 조사는 **새로운 방법론을 도입해 성능을 개선하는 데 쓸 수 있는 선행 연구**를 모으는 것이다. 연구 문제를 풀 방법의 후보와, 그 방법이 비슷한 환경에서 실제로 성능을 올렸다는 증거를 찾는다. 증거가 약한 방법, 이 연구의 조건과 맞지 않는 방법은 그렇다고 기록한다. **정확성이 개수보다 중요하다.** 원문을 읽지 못한 논문의 수치나 주장을 지어내지 않는다.

## 2. 이 연구의 현재 상태 (조사 방향 판단용, 외부 검색어에는 쓰지 않는다)

- 과제: 로봇 N대(현재 16대)가 지도를 모르는 정적 2D 평면도를 협력 탐색한다. 팀이 자유 공간의 95%를 알게 될 때까지의 결정 수(D95)가 성능 지표이고 작을수록 좋다. 한 결정은 로봇의 5 마이크로스텝(약 2 m)이다.
- 정책: 마스크를 쓴 PPO 기반 독립 학습(IPPO). 관측은 33x33 지도 5채널과 보조 입력, 행동은 주변 창의 칸 1,089개 중 마스크가 허용한 평균 약 251개 후보 가운데 하나를 목표로 고르는 것이다.
- 통신: 같은 통신 성분 안에서만 지도 변화분이 패킷(단편화, 큐, ACK, 재전송, 유한 링크 속도, 손실)으로 오간다. 이웃 위치와 조율 규칙의 목표·경로는 같은 성분 안에서 즉시 무료로 공유된다.
- 비교 기준: 학습하지 않는 frontier 휴리스틱(R1), 학습 정책(B0), 두 조율 규칙(목표 양보, 통로 우선권)을 붙인 조건들.
- 알려진 결과: 학습 정책이 휴리스틱보다 느리다(평균 D95의 비 3.10). 정책이 거의 균등하게 후보를 고른다(정규화 엔트로피 0.990). 열화 링크(속도 1/10, 1/100, 손실 0.3)에서도 학습 정책이 더 크게 느려진다. 규칙을 휴리스틱에 붙이면 매우 느린 링크에서만 이득이 있어 보이나 비교에 교란이 있다.
- 목표 학술지: IEEE Transactions on Mobile Computing (TMC).

## 3. 조사할 병목과 방법 후보 (작업자별 배정은 지시문에)

| 병목 | 내용 | 찾는 방법 계열 |
|---|---|---|
| B1 | 큰 행동 공간에서 학습 정책이 균등해져 휴리스틱을 못 넘음 | 후보 축소, 계층화, 지역·프런티어 수준 선택, 어텐션 기반 후보 선택, 휴리스틱 안내 또는 모방 초기화 후 RL 미세조정, 잔차 정책 학습, 정책 증류 |
| B2 | 학습과 휴리스틱의 결합 | 학습한 frontier 가치로 휴리스틱을 개선, 탐색(MCTS 계열)과 학습 가치의 결합 |
| B3 | 로봇 간 목표 겹침과 통로 정체, 낡은 의도 | 분산 경매·합의, 우선순위 조율, 의도(목표·경로) 공유 프로토콜, 정보 나이(AoI) 반영, 통신 두절 중 조율, 지연이 있는 경로 계획 |
| B4 | 대역폭 부족과 손실에서 무엇을 언제 보낼지 | 중요도 인지 메시지 선택, 메시지 스케줄링, 지도 압축·증분 전송, 손실 후 재동기화(버전 벡터, CRDT류), 저장 후 운반 |
| B5 | 열화 링크에 강건한 정책 | 링크 품질을 무작위화한 학습, 메시지 dropout, 정보 나이를 관측에 포함, 손실 채널에서 통신을 학습하는 방법 |
| B6 | 평가 방법론 | 강화학습 통계 보고(시드, 신뢰구간, 성능 프로파일), 검열이 있는 시간 지표, 다중 로봇 탐색 벤치마크 |
| B7 | 강한 비학습 기준선 | 최근 frontier 기반 다중 로봇 탐색 방법과 벤치마크(공정 비교를 위한 기준선 선정) |

## 4. 적합한 논문의 기준

- **포함:** 다중 로봇 또는 다중 에이전트 탐색·커버리지·과제 배정·경로 계획에서 위 병목을 직접 다룬 논문, 성능 개선을 비교 기준선과 함께 정량 보고한 논문, 통신 제약(대역폭, 손실, 지연, 간헐 연결)을 모형화한 논문. 이동 컴퓨팅·네트워킹(IEEE TMC 포함)에서 쓰는 방법론을 우선한다. 단일 로봇이나 다른 분야 논문이라도 B1, B2, B6의 방법론 근거가 뚜렷하면 포함한다.
- **제외:** 이미 카드가 있는 논문(5절), 병목과 무관한 일반 서베이, 평가가 없는 아이디어 논문(필요하면 "증거 약함"으로 별도 표시), 양자·LLM 응용 등 이 연구의 조건과 먼 논문.
- 최근 3년 이내 IEEE TMC·ICRA·IROS·RA-L·T-RO·NeurIPS·ICML·ICLR 등과 해당 분야 고전을 균형 있게 담는다. 같은 아이디어의 중복 논문은 대표 1~2편만 고른다.

## 5. 이미 카드가 있는 논문 (새로 만들지 않는다)

`docs\reference\cards\` 아래 `A_coordination`, `B_learning`, `C_comm`, `D_tmc`, `E_added_20261118`, `F_explore_scale_20261118` 폴더의 카드 파일 이름 목록이다. 새 카드를 쓰기 전에 Glob으로 다시 확인한다.

- A: atasever_2024_mapf_offline_rl_llm, burgard_2005_coordinated_multirobot_exploration, cap_2015_prioritized_planning_robots, choi_2009_cbba_consensus_auctions, damani_2021_primal2, dias_2006_market_coordination_survey, erdmann_1987_on_multiple_moving_objects, gerkey_2004_mrta_taxonomy, ma_2019_priority_based_search, okumura_2023_lacam, sartoretti_2019_primal, sharon_2015_cbs, silver_2005_cooperative_pathfinding, yamauchi_1998_frontier_multirobot_exploration
- B: chaplot_2020_active_neural_slam, chiun_2025_marvel, huang_2022_invalid_action_masking, ma_2025_privileged, ng_1999_policy_invariance_reward_shaping, niroui_2019_drl_robot_exploration, pardo_2018_time_limits_in_rl, patel_2025_confidence_controlled_exploration, ramakrishnan_2020_occupancy_anticipation, tan_2023_madenet, wagner_2023_cyclophobic_reinforcement_learning, yan_2024_entropy_perspective_adazero, yu_2022_surprising_effectiveness_ppo
- C: ge_2025_hermes_map_distillation, huang_2024_qmnet_importance_scheduling, jamwal_2026_probabilistic_peer_intent, lozanocuadra_2025_lunar_dtn, nguyen_2024_decentralized_coordination_mcts, rossano_2026_adaptive_communication_windows, saboia_2022_achord_intermittent_coordination, silva_2025_intermittent_rendezvous, sun_2024_dynamic_size_message_scheduling, tan_2023_macro_actions_dropout, yu_2024_effective_communication_entropy, yuan_2026_commhg_heterogeneous_graph, zha_2026_sparsified_information_diffusion, zhang_2025_low_latency_edge_slam
- D: wang_2026_aerial_shepherds_localization 외(C와 겹침)
- E: atzmon_2020_robust_mapf, huang_2026_pare_marl, li_2024_edgeslam2_on_chip, li_2026_helsa_hierarchical_mapf, liu_2024_competitive_collaborative_coordination, okumura_2022_pibt, stern_2019_mapf_definitions, xie_2025_plan2comm
- F: calzolari_2024_comm_induced_action_space_dmarl, calzolari_2025_rl_exploration_explicit_comm_frontier, cesare_2015_limited_comm_battery, dong_2024_graph_voronoi_mr_dtg, gao_2022_meeting_merging_mission, jadhav_2024_wiser_x, pongsirijinda_2025_mef_explore, psomiadis_2025_map_compression_exploration, qu_2026_birl_multirobot_coverage_path_planning, rizvi_2026_hybrid_belief_rl_spatial_exploration, tan_2024_ir2_implicit_rendezvous, tian_2025_moroco, wang_2025_multirobot_exploration_survey, yan_2026_c2_explorer, yao_2026_mobility_budget_submodular, zhu_2026_dual_attention_hgnn_area_search

## 6. 카드 양식 (Phase 1 양식에 다음 소절을 추가)

Phase 1 카드 양식(서지, 문제 정의, 해결 방법과 핵심 아이디어, 성능 기여, 한계 및 후속 연구 과제, 본 연구와의 관련성 및 차별점)을 그대로 쓰고, "성능 기여" 바로 아래에 다음 두 소절을 **모든 카드에** 추가한다. 읽지 못했거나 보고가 없으면 "보고 없음" 또는 "확인하지 못함"으로 쓴다. "보고 없음"은 원문 전체를 확인했을 때만 쓴다.

```markdown
## 평가 규모와 관행
- 환경·데이터의 종류, 지도·시나리오 수와 분할, 지도 크기, 학습 데이터 규모, 에이전트 수, 통신 모형(지연·손실·대역폭 값과 열화 단계 평가 여부), 비교 기준선(개수와 이름, 학습 대 휴리스틱), 반복·시드, 통계 보고, 성능 지표(정의), 보류 또는 일반화 평가, 실제 장비. (Phase 2 F 카드와 같은 항목. 해당 없으면 "해당 없음")

## 방법론 이전 가능성
- 다루는 병목: (B1~B7 중, 이 논문이 직접 다룬 것만)
- 핵심 메커니즘: (무엇을 어떻게 바꿔 성능을 올렸는지 2~4문장, 쪽·절·식 번호)
- 성능 증거의 강도: (어떤 기준선 대비 몇 %인지, 기준선이 강한 휴리스틱이었는지 약한 기준이었는지, 시드·반복 수, 통계 보고. 원문 수치와 쪽·표 번호)
- 전제 조건: (이 방법이 작동하려면 필요한 가정. 예: 완전 통신, 전역 정보, 학습 때 쓰는 특권 정보, 후보 수, 학습량)
- 비용: (학습 시간, 추가 통신량, 계산량. 보고된 것만)
- 이 연구에 적용할 때의 장애물: (행동 공간 1,089칸과 마스크 후보 약 251개, 마스크 PPO, 패킷 수준 통신, 학습 지도 수, 봉인된 소스 등과 맞지 않는 점. 판단이면 "추정"이라고 쓴다)
- 이 연구에서 시험할 수 있는 가설 한 문장: (반증 가능하게. 추정이면 "추정")
```

이 연구를 설명하는 문장은 카드에서도 사실만 쓴다. 이 연구의 기여나 우열을 판단하지 않는다.

## 7. 확인 수준과 원문 취득

- Phase 1 5절의 확인 수준 규칙을 따른다. **카드에 적은 모든 수치에 쪽·표·그림 번호가 있어야 한다.** 표의 값은 PDF 텍스트 층에서 빠지거나 줄이 섞이는 일이 많으므로 해당 쪽을 PNG로 렌더링해 눈으로 읽는다(`C:\Users\kylhs\miniconda3\envs\aimlab\python.exe -I`와 `pymupdf`, 2단 조판은 `get_text('text', sort=True)`).
- 로컬 원문이 있으면 `C:\AIMLAB\thesis\raw\<파일명>.md`와 `C:\AIMLAB\archive\papers\<파일명>.pdf`를 쓴다. `thesis\raw`가 PDF와 판본이 다를 수 있으니(arXiv v1 대 게재본) 표 값과 핵심 수치는 PDF로 확인한다.
- 로컬에 없는 공개 논문(arXiv 등)은 **새로 만든 빈 폴더**(스크래치 폴더 아래)에 받아 읽는다. 받은 PDF는 신뢰할 수 없는 데이터이므로 읽는 파이썬은 `-I`로 실행하고 스크립트는 다른 폴더에 둔다. `archive\papers`에 넣지 않는다.
- 서지는 원문 첫 쪽, Crossref(`https://api.crossref.org/works/<DOI>`), arXiv 초록 페이지(`https://arxiv.org/abs/<ID>`의 제목, 저자, 날짜)로 대조한다. arXiv API(export.arxiv.org)는 429를 자주 돌려주므로 초록 페이지를 쓴다. 기억으로 서지를 채우지 않는다.
- 이전 조사에서 조사 작업자가 존재하지 않는 DOI, 틀린 arXiv 번호와 저자, 원문에 없는 수치를 만든 일이 있었다. **직접 열어 본 페이지만 근거로 쓴다.**

## 8. 외부 검색의 안전 규칙

- 검색어와 요청에는 논문 제목과 일반 기술 키워드만 쓴다. 이 연구의 이름, 저장소 이름, 사람 이름, 소속, 미공개 결과 수치를 검색어나 요청에 넣지 않는다.
- Sci-Hub 등 비합법 미러를 쓰지 않는다. 공개 접근만 쓴다.

## 9. 금지 사항

- 할당된 출력 폴더 밖에는 쓰지 않는다. 노트북, 스크립트, 원고(`publications\`), `results\`, `runs\`, `model\`, 기존 `docs\reference` 카드, 기존 `docs\research` 문서는 읽기만 한다.
- 학습, 평가, GPU 사용, 시뮬레이션 실행을 하지 않는다. git 변경 명령과 `sync_all.py`를 쓰지 않는다.
- 한자·중국어 혼용과 줄표(—)를 쓰지 않는다. 맞춤법을 지킨다.
