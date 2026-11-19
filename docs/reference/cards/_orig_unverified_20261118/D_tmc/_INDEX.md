# 클러스터 D 인덱스: TMC 게재 논문의 평가 규모와 관행 (_INDEX.md)

이 문서는 Phase 1 문헌 조사 클러스터 D(TMC 게재 논문의 평가 규모와 관행)의 카드 목록, 검토 현황, 미확인 및 서지 미완 항목, 그리고 TMC 학술지 선행 조사 사실관계를 정리한 색인이다.

## TMC 학술지 배경 사실관계 및 Research Gap 기록
TASK-179 기록(2026-11-10)에 따르면, 2023년부터 2026년까지 Crossref 및 OpenAlex를 통해 수집된 IEEE Transactions on Mobile Computing (TMC) 저널 논문 437편을 전수 검토한 결과, **지상 다중 로봇의 협력 탐색(cooperative exploration) 또는 능동 SLAM(active SLAM)을 정면으로 다룬 논문은 1편도 확인되지 않았다.**
TMC의 다중 에이전트 관련 논문은 주로 무인기(UAV/MAV) 군집 측위 및 표적 추적, 수중 운동체(AUV/UUV) 센싱, 차량 통신(V2X) 협력 인지, 또는 추상화된 파티클/교차로 환경의 다중 에이전트 강화학습(MARL)에 집중되어 있다. 지상 로봇 SLAM 분야는 에지 오프로딩 및 키프레임/맵 증류(Hermes, edge-SLAM)가 일부 존재하나, 로봇 스스로 탐색 목표 칸을 자율 선택하는 능동적 목표 결정(goal selection) 문제는 부재하다. (본 사실관계는 TASK-179 기록 기준이며, 웹 검색 및 로컬 문헌 교차 검토를 통해 재확인함).

## 카드 목록

| 파일명 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 관련 질문 | 한 줄 관련성 |
|---|---|---|---|---|---|---|---|
| [ge_2025_streamlining_cslam.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/ge_2025_streamlining_cslam.md) | Ge et al. | 2025 | IEEE TMC | 원문 확인 | 게재본 | 질문 1, 3 | 협력 SLAM에서 대역폭 혼잡 시 맵 증류와 충돌 감내 스케줄러(CSA)로 전역 지도 병합 유지 (로봇 7대 실측) |
| [yu_2024_effective_mac.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/yu_2024_effective_mac.md) | Yu et al. | 2024 | IEEE TMC | 원문 확인 | 게재본 | 질문 2, 3 | 양자화된 메시지의 이산 엔트로피를 서러게이트 엔트로피 최소화(SEM)와 배리어 기법으로 최적화해 10% 대역폭 달성 |
| [sun_2024_dynamic_size_scheduling.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/sun_2024_dynamic_size_scheduling.md) | Sun et al. | 2024 | IEEE TMC | 원문 확인 | arXiv 선공개본 (게재본 대조) | 질문 2, 3 | DFT 주파수 영역 변환을 통해 총 바이트 예산 하에서 에이전트별 메시지 크기를 동적으로 미세 조절 |
| [huang_2024_qmnet_message_exchange.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/huang_2024_qmnet_message_exchange.md) | Huang & Zhou | 2024 | IEEE TMC | 원문 확인 | arXiv 선공개본 (게재본 대조) | 질문 1, 3 | 2단계 질의-메시지 구조 및 메시지 중요도 기반 CSMA 분산 다중 접속으로 70% 통신 자원 절감 |
| [nguyen_2024_decentralized_coordination.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/nguyen_2024_decentralized_coordination.md) | Nguyen et al. | 2024 | IEEE TMC | 원문 확인 | 저자 수락본 (게재본 대조) | 질문 1, 3 | 비정상 수중 센서 환경에서 슬라이딩 윈도우 MCTS와 주기적 상위 경로 교환으로 분산 데이터 수집 조율 (95% CI 보고) |
| [zhang_2025_edge_slam_scheduling.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/zhang_2025_edge_slam_scheduling.md) | Zhang et al. | 2025 | IEEE TMC | 원문 확인 | arXiv 선공개본 (게재본 대조) | 질문 3 | 실제 3G/4G 트레이스 하에서 타일 단위 인코딩 적응 및 입력 의존 GP 제약 강화학습으로 SLAM 종단 지연 47% 절감 |
| [zha_2026_information_diffusion_perception.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/zha_2026_information_diffusion_perception.md) | Zha et al. | 2026 | IEEE TMC | 원문 확인 | arXiv 선공개본 (게재본 대조) | 질문 3 | 이벤트 트리거 비선형 필터와 공분산 교차 확산 융합(EDC-CIF)으로 통신-정확도 상충관계 극복 (드론 4대 실비행) |
| [wang_2026_aerial_shepherds_localization.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/wang_2026_aerial_shepherds_localization.md) | Wang et al. | 2026 | IEEE TMC | 원문 확인 | 게재 승인 원고 | 질문 1 | 고급 기체(AMAV)가 시각 앵커로서 저가형 기체(BMAV)를 선제 관측 지원하는 계층적 자원 변환 측위 (드론 8대 실비행) |
| [chiun_2025_marvel_marl_exploration.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/chiun_2025_marvel_marl_exploration.md) | Chiun et al. | 2025 | IEEE ICRA | 원문 확인 | arXiv 선공개본 (게재본 대조) | 질문 2 | 시야각 제약 하 GAT와 행동 프루닝으로 100개 미관측 대규모 맵에서 최근접 프론티어 대비 경로 14.2% 단축 (표준편차 보고) |
| [ma_2025_privileged_rl_exploration.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/ma_2025_privileged_rl_exploration.md) | Ma et al. | 2025 | Springer DARS | 원문 확인 | arXiv 선공개본 (게재본 대조) | 질문 2, 3 | 부분 지도를 256바이트 잠재 벡터로 압축해 mTSP 대비 통신량 99.2% 절감 및 100개 미관측 맵 평가 |
| [tan_2023_made_net_macro_actions.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/D_tmc/tan_2023_made_net_macro_actions.md) | Tan et al. | 2023 | IEEE RA-L | 원문 확인 | 게재본 | 질문 1, 2, 3 | 매크로 행동과 통신 불변 특징으로 통신 두절 내성 확보 (960회 시행, Friedman/Wilcoxon 통계 검정) |

## 미확인 항목 (원문 미확보 페이월 논문)
아래 논문들은 Crossref 및 출판사 메타데이터로 서지는 확인되었으나, IEEE 출판사 페이월로 인해 원문 본문 전체를 읽지 못하여 평가 규모 카드를 작성하지 않고 `_NEED_DOWNLOAD.md`로 이관한 항목이다.

| 키 | 전체 제목 | 저자 | venue | 연도 / 권 / 호 / 쪽 / 월 | DOI |
|---|---|---|---|---|---|
| `li2026divide` | Divide and Conquer: Advancing Large-Scale Multi-Agent Pathfinding With Hierarchical Reinforcement Learning | Bing Li, Kaixin Chen, Zhaoyi Song, Rongqing Zhang, Xiang Cheng | IEEE Transactions on Mobile Computing | 2026 / 25(1) / 102--116 / Jan 2026 | 10.1109/TMC.2025.3592410 |
| `li2024reshaping` | Reshaping Edge-Assisted Visual SLAM by Embracing On-Chip Intelligence | Danyang Li, Yishujie Zhao, Jingao Xu, Shengkai Zhang, Longfei Shangguan, Qiang Ma, Xuan Ding, Zheng Yang | IEEE Transactions on Mobile Computing | 2024 / 23(12) / 12983--12997 / Dec 2024 | 10.1109/TMC.2024.3424452 |
| `liu2024distributed` | A Distributed Competitive and Collaborative Coordination for Multirobot Systems | Mei Liu, Yutong Li, Yingqi Chen, Yimeng Qi, Long Jin | IEEE Transactions on Mobile Computing | 2024 / 23(12) / 11436--11448 / Dec 2024 | 10.1109/TMC.2024.3397242 |
| `xie2025towards` | Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing | Qi Xie, Xiaobo Zhou, Tianyu Hong, Wenkai Hu, Wenyu Qu, Tie Qiu | IEEE Transactions on Mobile Computing | 2025 / 24(4) / 2551--2563 / Apr 2025 | 10.1109/TMC.2024.3496856 |
| `huang2026pare` | PARE-MARL: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms | Jie Huang, Qiuming Ai, Yusha Liu, Zheng Peng, Jun-Hong Cui | IEEE Transactions on Mobile Computing | 2026 / 25(12) / 24563--24580 / Dec 2026 | 10.1109/TMC.2026.3736583 |

## 서지 미완 항목
해당 없음 (카드화된 11편 논문은 author, title, journal/booktitle, volume/number/address, pages, month, year 전 필드가 100% 검증되어 `_verified.bib`에 정상 수록됨).

## 다른 클러스터와 중복되어 카드를 작성하지 않은 논문 목록
작업 착수 시점 및 완료 시점 확인 결과, 다른 클러스터(`A_coordination`, `B_learning`, `C_comm`)에 아직 생성된 카드가 없어 중복 제외된 논문은 없음.