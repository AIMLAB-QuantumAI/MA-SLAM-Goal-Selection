# 클러스터 D 인덱스: TMC 게재 논문의 평가 규모와 관행 (_INDEX.md, 독립 검증판 2026-11-18)

이 문서는 Phase 1 문헌 조사 클러스터 D의 카드 목록, 미확인 및 서지 미완 항목, 다른 클러스터와의 중복을 정리한 색인이다. 카드 11편은 작성자가 고른 것이며 선택 기준이 체계적이지 않았다. 표본이 작고 IEEE TMC나 로봇 탐색 분야 전체를 대표하지 않는다. 카드 내용은 2026-11-18 독립 검증으로 원문과 대조해 고쳤고, 고친 내용은 각 카드 하단 검증 기록과 `_VERIFICATION_REPORT.md`에 있다.

## 판본에 대한 주의

`archive/papers`의 PDF와 `thesis/raw`의 텍스트가 같은 판본이 아닌 논문이 있다. Sun 2024, Huang 2024, Chiun 2025는 PDF가 게재본(출판사 머리글, 수락일, 저작권 문구)이고 thesis/raw 텍스트는 arXiv v1 추출본이다. 이 폴더의 Sun, Huang, Chiun 카드는 게재본 PDF 텍스트를 기준으로 고쳤고, arXiv v1과 값이 다른 곳(Sun의 보상값, 접촉 횟수, 표준오차 표기 등)은 카드에 적었다. C 클러스터의 Sun, Huang 카드와 B 클러스터의 Chiun 카드는 thesis/raw를 기준으로 "arXiv 선공개본"이라고 적었으므로 같은 점검이 필요하다.

## TMC 배경 서술에 대한 정리

- TASK-179 기록 기준(2026-11-10), 이번에 재확인하지 못함: 2023년 이후 Crossref와 OpenAlex로 모은 IEEE TMC 논문 437편 중 지상 다중 로봇 협력 탐색이나 능동 SLAM을 다룬 논문이 없었다는 서술이다. 이 폴더의 카드와 이번 검증 범위에서는 이 서술을 뒷받침하는 원 기록을 열어 보지 못했다.
- 이 폴더의 TMC 카드 8편(Ge, Yu, Sun, Huang, Nguyen, Zhang, Zha, Wang)이 다루는 과업은 협력 SLAM의 데이터 전송, 통신 제약 MARL(합성 환경), 수중 센서망 데이터 수집, 에지 SLAM 오프로딩, UAV 표적 추적 필터, MAV 측위이다. 이 중 점유 격자 목표 선택을 다룬 논문은 이 폴더의 카드들과 이번 검증 범위에서는 발견하지 못했다. 체계적 검색의 결과가 아니다.

## 카드 목록

| 파일명 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 관련 질문 | 한 줄 관련성 |
|---|---|---|---|---|---|---|---|
| [ge_2025_streamlining_cslam.md](ge_2025_streamlining_cslam.md) | Ge et al. | 2025 | IEEE TMC 24(8) | 원문 확인 | 게재본 | 3 | 협력 SLAM에서 대역폭 제한과 혼잡 아래 에지 서버로 올리는 지도 데이터를 줄이는 방법. 실제 로봇 7대 실험 |
| [yu_2024_effective_mac.md](yu_2024_effective_mac.md) | Yu et al. | 2024 | IEEE TMC 23(7) | 원문 확인 | 게재본 | 3 | 양자화 메시지의 엔트로피를 낮춰 상대 대역폭 한도에서 협력 성능을 유지하는 MARL 통신. 합성 환경 3~10대 |
| [sun_2024_dynamic_size_scheduling.md](sun_2024_dynamic_size_scheduling.md) | Sun et al. | 2024 | IEEE TMC 23(12) | 원문 확인 | 게재본 PDF (thesis/raw는 arXiv v1) | 3 | 총 대역폭 예산(단위 기반)을 에이전트별 메시지 크기로 나누는 MARL 스케줄링. 5개 시드, 표준오차 음영 |
| [huang_2024_qmnet_message_exchange.md](huang_2024_qmnet_message_exchange.md) | Huang & Zhou | 2024 | IEEE TMC 23(5) | 원문 확인 | 게재본 PDF (thesis/raw는 arXiv v1) | 3 | 질의 기반 메시지와 중요도 스케줄링, CSMA 계열 분산 접속. 패킷 손실과 재전송은 향후 과제 |
| [nguyen_2024_decentralized_coordination.md](nguyen_2024_decentralized_coordination.md) | Nguyen et al. | 2024 | IEEE TMC 23(12) | 원문 확인 | 저자 원고(수락 여부 확인하지 못함) | 1 | 비정상 수중 센서 환경에서 슬라이딩 윈도우 MCTS와 경로 후보 교환. 95% 신뢰구간 음영 |
| [zhang_2025_edge_slam_scheduling.md](zhang_2025_edge_slam_scheduling.md) | Zhang et al. | 2025 | IEEE TMC 24(8) | 원문 확인 | arXiv 선공개본 | 3 | 단말에서 에지 서버로 영상을 올리는 SLAM의 구성 적응과 다중 서버 스케줄링. 트레이스 훈련/시험 분할 |
| [zha_2026_information_diffusion_perception.md](zha_2026_information_diffusion_perception.md) | Zha et al. | 2026 | IEEE TMC 25(9) | 원문 확인 | arXiv 선공개본 | 3 | 이벤트 트리거 확산 필터로 UAV 표적 추적의 통신량을 줄임. 실기 UAV 4대 |
| [wang_2026_aerial_shepherds_localization.md](wang_2026_aerial_shepherds_localization.md) | Wang et al. | 2026 | IEEE TMC 25(3) | 원문 확인 | arXiv 선공개본 | 1(추정) | 고급 기체가 이동 위치 인프라가 되어 저가 기체를 측위하는 자원 배분. 실기 8대, 시뮬 25대 |
| [chiun_2025_marvel_marl_exploration.md](chiun_2025_marvel_marl_exploration.md) | Chiun et al. | 2025 | IEEE ICRA | 원문 확인 | 게재본 PDF (thesis/raw는 arXiv v1) | 2 | 시야각 제한 다중 로봇 탐색의 GAT 기반 MARL과 행동 가지치기. 100개 미관측 지도, 평균(±) 보고. B 클러스터 카드가 정본 |
| [ma_2025_privileged_rl_exploration.md](ma_2025_privileged_rl_exploration.md) | Ma et al. | 2025 | Springer DARS 2024 논문집 | 원문 확인 | arXiv 선공개본 | 2, 3 | 부분 지도를 256바이트 메시지로 압축하는 학습 통신과 특권 비평자. 100개 미관측 지도. C 클러스터 카드가 정본 |
| [tan_2023_made_net_macro_actions.md](tan_2023_made_net_macro_actions.md) | Tan et al. | 2023 | IEEE RA-L 8(1) | 원문 확인 | 게재본 | 1, 2 | 매크로 행동으로 프론티어 칸을 고르는 학습 정책과 통신 두절 실험. Friedman과 Wilcoxon 검정 |

관련 질문 번호는 공통 지침 2절의 열린 질문 번호이고, 한 줄 관련성은 모두 카드 작성자 판단이며 일부는 추정이다.

## 미확인 항목 (원문 미확보 논문)

아래 5편은 서지(제목, 저자, venue, 권(호), 쪽, 월, DOI)를 2026-11-18에 Crossref로 직접 확인했다. 원문(PDF)이 없어 카드를 만들지 않았고 `_NEED_DOWNLOAD.md`에 있다.

| 키 | 전체 제목 | 저자 | venue | 연도 / 권 / 호 / 쪽 / 월 | DOI |
|---|---|---|---|---|---|
| `li2026divide` | Divide and Conquer: Advancing Large-Scale Multi-Agent Pathfinding With Hierarchical Reinforcement Learning | Bing Li, Kaixin Chen, Zhaoyi Song, Rongqing Zhang, Xiang Cheng | IEEE Transactions on Mobile Computing | 2026 / 25 / 1 / 102-116 / Jan | 10.1109/TMC.2025.3592410 |
| `li2024reshaping` | Reshaping Edge-Assisted Visual SLAM by Embracing On-Chip Intelligence | Danyang Li, Yishujie Zhao, Jingao Xu, Shengkai Zhang, Longfei Shangguan, Qiang Ma, Xuan Ding, Zheng Yang | IEEE Transactions on Mobile Computing | 2024 / 23 / 12 / 12983-12997 / Dec | 10.1109/TMC.2024.3424452 |
| `liu2024distributed` | A Distributed Competitive and Collaborative Coordination for Multirobot Systems | Mei Liu, Yutong Li, Yingqi Chen, Yimeng Qi, Long Jin | IEEE Transactions on Mobile Computing | 2024 / 23 / 12 / 11436-11448 / Dec | 10.1109/TMC.2024.3397242 |
| `xie2025towards` | Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing | Qi Xie, Xiaobo Zhou, Tianyu Hong, Wenkai Hu, Wenyu Qu, Tie Qiu | IEEE Transactions on Mobile Computing | 2025 / 24 / 4 / 2551-2563 / Apr | 10.1109/TMC.2024.3496856 |
| `huang2026pare` | PARE-MARL: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms | Jie Huang, Qiuming Ai, Yusha Liu, Zheng Peng, Jun-Hong Cui | IEEE Transactions on Mobile Computing | 2026 / 25 / 12 / 24563-24580 / Dec (Crossref 기록, 검증일보다 뒤의 호 날짜) | 10.1109/TMC.2026.3736583 |

## 서지 미완 항목

없음. 카드가 있는 11편 모두 `_verified.bib`에 있고 제목, 저자, venue, 권(호), 쪽, 연월을 Crossref로 대조했다. 이번 검증에서 고친 서지는 Tan 2023의 저자 명단(이전 카드와 bib가 다른 논문의 저자를 적음)과 Ma 2025의 권 번호 삭제이다.

## 다른 클러스터와 겹치는 논문 (카드는 이 폴더에도 있음)

이 폴더의 카드를 지우지 않았다. 서지와 방법 서술은 아래 정본 카드를 따르고, "평가 규모와 관행" 소절과 `_TMC_NORMS.md`는 이 폴더에서 원문과 새로 대조했다.

| 논문 | 정본 카드 |
|---|---|
| Ge 2025 | `../C_comm/ge_2025_hermes_map_distillation.md` |
| Yu 2024 | `../C_comm/yu_2024_effective_communication_entropy.md` |
| Sun 2024 | `../C_comm/sun_2024_dynamic_size_message_scheduling.md` (판본 주의 참조) |
| Huang 2024 | `../C_comm/huang_2024_qmnet_importance_scheduling.md` (판본 주의 참조) |
| Nguyen 2024 | `../C_comm/nguyen_2024_decentralized_coordination_mcts.md` |
| Zhang 2025 | `../C_comm/zhang_2025_low_latency_edge_slam.md` |
| Zha 2026 | `../C_comm/zha_2026_sparsified_information_diffusion.md` |
| Ma 2025 | `../C_comm/ma_2025_privileged_exploration.md` |
| Tan 2023 | `../C_comm/tan_2023_macro_actions_dropout.md` |
| Chiun 2025 | `../B_learning/chiun_2025_marvel.md` (판본 주의 참조) |

이 폴더에만 있는 논문은 Wang 2026이다.
