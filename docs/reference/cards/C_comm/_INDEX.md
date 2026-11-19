# 클러스터 C 인덱스: 통신 제한과 손실에 강건한 다중 로봇 탐색·협력 (_INDEX.md)

이 문서는 2026-11-18 독립 검증을 반영한 색인이다. 15편 카드의 서지는 Crossref와 arXiv 목록을 직접 열어 대조했고, 수치와 사실 주장은 `thesis/raw` 원문과 대조해 고쳤다. 상세 내용은 각 카드 하단의 검증 기록과 `_VERIFICATION_REPORT.md`에 있다.

## 사용상 주의

이 폴더의 카드가 다루는 논문은 서로 환경, 통신 모형, 지표, 비교 대상이 다르다. 각 논문이 자기 환경에서 보고한 값을 정리한 것이므로, 수치를 서로 비교하거나 한 논문의 결과를 다른 환경에 일반화하지 않는다. 원문 형태가 "arXiv 선공개본"인 카드의 수치는 게재본과 같은지 확인하지 못했다.

## 카드 목록

| 파일명 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 관련 질문 | 한 줄 관련성 |
|---|---|---|---|---|---|---|---|
| [ge_2025_hermes_map_distillation.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/ge_2025_hermes_map_distillation.md) | Ge et al. | 2025 | IEEE Transactions on Mobile Computing | 원문 확인 | 게재본 | 질문 3 | 에지 보조 C-SLAM에서 엔트로피 기반 지도 증류와 대역폭 적응(Fig. 13: 30, 10 Mbps 제한 비교) |
| [sun_2024_dynamic_size_message_scheduling.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/sun_2024_dynamic_size_message_scheduling.md) | Sun et al. | 2024 | IEEE Transactions on Mobile Computing | 원문 확인 | 게재본 | 질문 3 | 단위 예산(실수 1개 = 1 단위) 아래 효용 기반 가변 크기 메시지 스케줄링(입자 환경, Fig. 11-13 대역폭 절제) |
| [huang_2024_qmnet_importance_scheduling.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/huang_2024_qmnet_importance_scheduling.md) | Huang & Zhou | 2024 | IEEE Transactions on Mobile Computing | 원문 확인 | 게재본 | 질문 3 | 수신자 필요 반영 중요도 스케줄링, 1바이트 ACK 다중 접속(교차로 환경) |
| [yu_2024_effective_communication_entropy.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/yu_2024_effective_communication_entropy.md) | Yu et al. | 2024 | IEEE Transactions on Mobile Computing | 원문 확인 | 게재본 | 질문 3 | 양자화 메시지의 엔트로피 축소와 대역폭 한도(100~10%), 메시지 손실 실험 |
| [nguyen_2024_decentralized_coordination_mcts.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/nguyen_2024_decentralized_coordination_mcts.md) | Nguyen et al. | 2024 | IEEE Transactions on Mobile Computing | 원문 확인 | 저자 원고(수락 여부 확인하지 못함) | 질문 3 | 슬라이딩 윈도우 분산 MCTS, AUV 간 메시지 무작위 손실(성공률 5%, 90% 유실) 평가 |
| [zhang_2025_low_latency_edge_slam.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/zhang_2025_low_latency_edge_slam.md) | Zhang et al. | 2025 | IEEE Transactions on Mobile Computing | 원문 확인 | arXiv 선공개본 | 질문 3(간접) | 에지 SLAM 오프로딩, 타일 중요도 예측과 A3C 구성 적응, 3G/HSDPA 실측 트레이스 |
| [zha_2026_sparsified_information_diffusion.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/zha_2026_sparsified_information_diffusion.md) | Zha et al. | 2026 | IEEE Transactions on Mobile Computing | 원문 확인 | arXiv 선공개본 | 질문 3(간접) | UAV 표적 추적 필터의 사건 구동 통신 절감(트리거 비율). 탐색 과제 아님 |
| [ma_2025_privileged_exploration.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/ma_2025_privileged_exploration.md) | Ma et al. | 2024(학회), 2025(Springer 게시) | DARS 2024, Springer Proceedings in Advanced Robotics | 원문 확인 | arXiv 선공개본 | 질문 2, 3 | 256바이트 학습 메시지와 특권 critic, 던전 지도 4대와 8대 |
| [tan_2023_macro_actions_dropout.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/tan_2023_macro_actions_dropout.md) | Tan et al. | 2023 | IEEE Robotics and Automation Letters | 원문 확인 | 게재본 | 질문 2, 3 | CSP 무작위화 학습과 통신 불변 특징, 격자 세계 CSP 0~100% 평가 |
| [silva_2025_intermittent_rendezvous.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/silva_2025_intermittent_rendezvous.md) | da Silva & Chaimowicz | 2025 | IEEE ICAR (산후안, 아르헨티나) | 원문 확인 | arXiv 선공개본 | 질문 1, 3 | MILP 랑데부 계획과 RTUS 추종 규칙, Gazebo 3대 |
| [rossano_2026_adaptive_communication_windows.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/rossano_2026_adaptive_communication_windows.md) | Rossano et al. | 2026 | arXiv preprint | 원문 확인 | arXiv 선공개본 | 질문 1, 3 | 통신 지점 우회를 VOP로 평가, 격자 세계 3대, LOS 통신 |
| [jamwal_2026_probabilistic_peer_intent.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/jamwal_2026_probabilistic_peer_intent.md) | Jamwal et al. | 2026 | arXiv preprint | 원문 확인 | arXiv 선공개본 | 질문 1, 3 | 동료 계획의 확률장(PPI)과 멀티홉 전파, 비가산성 보고 |
| [lozanocuadra_2025_lunar_dtn.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/lozanocuadra_2025_lunar_dtn.md) | Lozano-Cuadra et al. | 2025 | iSpaRo (센다이, 일본) | 원문 확인 | arXiv 선공개본 | 질문 3(간접) | DTN 패킷 라우팅 GAT-MARL, 유한 FIFO 버퍼와 오래된 패킷 폐기 |
| [saboia_2022_achord_intermittent_coordination.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/saboia_2022_achord_intermittent_coordination.md) | Saboia et al. | 2022 | IEEE Robotics and Automation Letters | 원문 확인 | arXiv 선공개본(기존 카드의 게재본 표기를 정정) | 질문 3 | 토픽별 큐, ACK, Selective Repeat ARQ, bzip2를 구현한 실환경 통신 스택 |
| [yuan_2026_commhg_heterogeneous_graph.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/yuan_2026_commhg_heterogeneous_graph.md) | Yuan et al. | 2026 | arXiv preprint | 원문 확인 | arXiv 선공개본 | 질문 3(간접), 2 | 정보 나이 조건화 그래프와 학습된 질의. 작업 할당 과제이며 탐색 아님 |

## 미확인 항목 (원문 미열람 페이월 논문)

아래 5편은 Crossref에서 제목, 저자, 권(호), 쪽, 게시 연월, DOI를 직접 열어 확인했다(2026-11-18). 원문은 읽지 못해 카드를 만들지 않았고 `_NEED_DOWNLOAD.md`에 올렸다. 서지 외의 내용은 확인하지 못했다.

| 키 | 전체 제목 | 제1저자 | venue | 연도 / 권(호) / 쪽 / 월 | DOI | 검증 메모 |
|---|---|---|---|---|---|---|
| li2026divide | Divide and Conquer: Advancing Large-Scale Multi-Agent Pathfinding With Hierarchical Reinforcement Learning | Bing Li | IEEE TMC | 2026 / 25(1) / 102--116 / 1월 | 10.1109/TMC.2025.3592410 | Crossref 일치 |
| li2024reshaping | Reshaping Edge-Assisted Visual SLAM by Embracing On-Chip Intelligence | Danyang Li | IEEE TMC | 2024 / 23(12) / 12983--12997 / 12월 | 10.1109/TMC.2024.3424452 | Crossref 일치 |
| xie2025towards | Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing | Qi Xie | IEEE TMC | 2025 / 24(4) / 2551--2563 / 4월 | 10.1109/TMC.2024.3496856 | Crossref 일치 |
| liu2024distributed | A Distributed Competitive and Collaborative Coordination for Multirobot Systems | Mei Liu | IEEE TMC | 2024 / 23(12) / 11436--11448 / 12월 | 10.1109/TMC.2024.3397242 | Crossref 일치 |
| huang2026pare | PARE-MARL: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms | Jie Huang | IEEE TMC | 2026 / 25(12) / 24563--24580 / 12월 | 10.1109/TMC.2026.3736583 | Crossref 일치. 12월 호는 검증일(2026-11-18)보다 뒤의 날짜이며, 사전 게시된 호 정보인지는 확인하지 못함 |

## 서지 미완 항목

아래 3편은 arXiv 목록에서 제목, 저자, 제출일을 확인했고 원문 첫 쪽의 arXiv 표기와 일치함을 대조했으나, 게재본(학술지 또는 학회)은 이번 검증에서 찾지 못해 `_verified.bib`에 넣지 않았다.

| 키 | 제목 | 제1저자 | arXiv ID | 검증 내용 | 미완 사유 |
|---|---|---|---|---|---|
| rossano2026communication | Communication-Constrained Multi-Robot Exploration With Adaptive Communication Windows | Ben Rossano | arXiv:2609.12502 | https://export.arxiv.org/api/query?id_list=2609.12502 로 제목, 저자 3명(Rossano, Lim, How), 제출 2026-09-11, 8쪽 확인 | 게재본 확인하지 못함 |
| jamwal2026decentralized | Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation | Saurbh Singh Jamwal | arXiv:2609.22726 | 같은 방식으로 제목, 저자 3명, 제출 2026-09-19 확인. 저자명 "Saurbh"는 arXiv 표기 그대로 | 게재본 확인하지 못함 |
| yuan2026commhg | Communication-Aware Heterogeneous Graph Learning for Decentralized Multi-Human Multi-Robot Task Allocation | Ziqin Yuan | arXiv:2609.32935 | 같은 방식으로 제목, 저자 4명, 제출 2026-09-26 확인 | 게재본 확인하지 못함 |

## 다른 클러스터와의 관계

`D_tmc` 폴더에는 현재 카드 11개가 있고, 이 폴더의 카드와 같은 논문이 9편 겹친다: Ge 2025, Sun 2024, Huang 2024, Yu 2024, Nguyen 2024, Zhang 2025, Zha 2026, Ma 2025, Tan 2023. 각각 D의 `ge_2025_streamlining_cslam`, `sun_2024_dynamic_size_scheduling`, `huang_2024_qmnet_message_exchange`, `yu_2024_effective_mac`, `nguyen_2024_decentralized_coordination`, `zhang_2025_edge_slam_scheduling`, `zha_2026_information_diffusion_perception`, `ma_2025_privileged_rl_exploration`, `tan_2023_made_net_macro_actions`에 해당한다. 서지와 방법 서술은 C 폴더의 카드를 정본으로 두고, "평가 규모와 관행"은 D 폴더 카드와 `D_tmc/_TMC_NORMS.md`를 정본으로 둔다(2026-11-18 갱신: D 카드도 이후 별도의 독립 검증을 거쳤고 결과는 `D_tmc/_VERIFICATION_REPORT.md`에 있다). 이 문서를 처음 쓸 때는 D 카드가 검증 전이라 인용하지 않는 것이 안전하다고 적었으나 지금은 해당하지 않는다. Sun 2024와 Huang 2024는 `thesis/raw` 텍스트가 arXiv v1이고 `archive/papers` PDF가 게재본이라는 판본 차이가 뒤에 발견되어 두 카드를 게재본 PDF 기준으로 다시 검증했다(`_REVERIFY_PDF_REPORT.md`). 같은 5편의 페이월 논문도 D 폴더 색인에 올라 있다. D 폴더의 Chiun 2025(MARVEL)와 Wang 2026은 C에 카드가 없다(Chiun은 B 폴더 카드가 정본).

## 로컬 단서 중 미포함 항목과 사유

아래는 카드 작성 시 로컬 단서로 보였으나 15편에 넣지 않은 논문이다. 사유는 2026-11-18에 `thesis/raw`를 열어 확인한 범위에 한한다.
- Bahrami 2024(로컬 원문 "Distributed Detection of Adversarial Attacks for Resilient Cooperation of Multi-Robot Systems with Intermittent Communication"): 원문 Abstract가 합의와 대형 제어, 악의적 에이전트 탐지를 다룬다고 서술하며 탐색 또는 지도 작성은 다루지 않는 것으로 보인다. 원문에서 게재처 표기는 "submitted to the IEEE"이며 "IEEE TCNS 2025"라는 기존 표기는 확인하지 못했다.
- Tasooji 2025(로컬 원문 "Distributed Fault-Tolerant Multi-Robot Cooperative Localization in Adversarial Environments"): 원문 첫 쪽에 IROS 2025 게재 승인 문구가 있고 Abstract가 협력 위치추정과 통신 재밍을 다룬다고 서술한다. 탐색 목표 선택과는 거리가 있다.
- Nettleton 2003: 로컬에 "Decentralised SLAM with Low-Bandwidth Communication for Teams of Vehicles"가 있으나 저자와 연도는 이번에 열어 확인하지 못했다. 기존 사유("최근 3년 연구 중심 선별 원칙")는 원문 근거가 아니며 공통 지침은 seminal work 포함을 허용한다. 제외 사유는 확인하지 못함.
- Tian 2025(MoRoCo, 로컬 원문 "MoRoCo An Online Topology-Adaptive Framework for Multi-Operator Multi-Robot Coordination under Restricted Communication", arXiv:2508.07657v2): 기존 사유 "원문 내 로봇 규모 수치 불일치(8대 vs 10대)"는 원문으로 뒷받침되지 않는다. 원문에서 8대는 2 운영자 시뮬레이션(Fig. 1, PDF 1쪽), 10대는 3 운영자 시연(PDF 17쪽)으로 서로 다른 실험의 규모다. 제외 사유는 확인하지 못함.
- 이 폴더에서 다루지 않은 로컬 원문 중 통신 제한 탐색과 관련될 수 있는 것: "MEF-Explore", "Meeting-Merging-Mission", "PRoID", "Mobility-Budget-Constrained Submodular Maximization for Distributed Semantic Multi-Robot Exploration" 등이 `thesis/raw`에 있다. 이번 검증에서는 열어 보지 않았다.

## C 클러스터 종합

각 문장은 해당 카드 한 편의 보고이며, 환경과 모형이 다른 개별 보고의 나열이다.

(1) 통신 계층. Saboia 2022(ACHORD)는 토픽별 송신 큐와 ACK 수신 시 큐 제거, key 데이터의 수신 측 순서 재정렬을 구현하고, JPL MM의 Selective Repeat ARQ와 bzip2 압축을 쓴다고 서술한다(실환경 로봇 최대 6대, Table I의 최대 지연 49~1058초). Ge 2025(Hermes)는 엔트로피 기반 지도 증류와 대역폭 모니터를 결합하며, Square 시퀀스에서 대역폭을 30 Mbps, 10 Mbps로 제한한 비교에서 10 Mbps에서는 Hermes만 전역 지도 병합을 완료했다고 보고한다. Huang 2024(QMNet)는 Traffic Junction에서 성능 저하 2% 미만으로 통신 자원 약 70% 절약을 보고한다(2%의 비교 기준은 원문에 명시되어 있지 않다). Sun 2024(DSMS)는 입자 환경에서 대역폭 예산(단위, 바이트 아님)을 Predator Prey 24~104, Cooperative Navigation 22~70으로 바꾼 절제에서 0이 아닌 모든 값이 완전 통신에 가까웠다고 서술한다(게재본 Fig. 11).

(2) 정책과 학습 쪽. Ma 2025는 256바이트 학습 메시지와 특권 critic으로 4대 기준 통신량 99.2% 절감을 보고하며, 이동 거리는 표의 값으로 제안 205.7 m, mTSP 기준 200.8 m이다. Tan 2023(MADE-Net)은 학습 중 통신 성공 확률(CSP)을 무작위로 뽑는 방식으로 20x20 격자 세계에서 CSP 0, 50, 80, 100%를 평가했고, 0%에서 비교 방법 중 이동 거리 저하가 가장 작다고 서술한다. Yuan 2026(CommHG)은 탐색이 아닌 작업 할당 과제에서 통신 제한 세 단계(Nominal, Low, High)의 평가를 보고하며, CommHG의 TWCR이 0.85, 0.84, 0.84로 읽히고 NoComm과 High에서 약 22%p 차이가 난다고 서술한다.

(3) 열화 평가 방식. 각 논문이 쓴 열화 축은 다르다. Yu 2024는 대역폭 한도 100, 75, 50, 25, 10%와 별도의 메시지 손실 확률 실험(TJ-B에서는 0.1만으로 크게 저하)을, Tan 2023은 CSP 4단계를, Nguyen 2024는 통신 성공률 변화(성공률 5%, 90% 유실 보고)를, Yuan 2026은 통신 불가 또는 지연 확률 10, 20, 30%를 쓴다. Jamwal 2026은 평가 축이 아니라 PPI와 멀티홉이 가산적이지 않다는 점을 보고한다(Tunnel, N=12에서 PPI 99.4 s, MH 89.6 s, PPI+MH 108.7 s).

(4) 질문 1과 관련해 읽을 수 있는 사례(추정). Rossano 2026은 통신 중인 부분 팀이 계획(다음 frontier와 영역)을 교환해 영역을 다시 할당한다고 서술하고, Silva 2025는 통신 범위 안 로봇이 같은 frontier 집합을 가지고 식별자로 서로 다른 frontier를 고르는 방식을 서술한다. Jamwal 2026은 공간 의도 표현이 좁은 통로에서 중복과 필요한 통과를 구분하지 못한다고 서술한다. 이들은 본 연구의 조율 규칙과 대응되는 사례로 보이나(추정), 같은 규칙이라는 근거는 없다.

(5) 부재에 대하여. 이 폴더의 15편과 이번 웹 검색 범위(DOI와 arXiv 목록 확인, 학회 개최지 확인 검색)에서는 패킷 단편화, 전송 큐, ACK, 재전송을 포함한 통신 모형에서 MARL 능동 탐색 정책을 단계적 열화로 평가한 논문을 발견하지 못했다. 이 문장은 체계적 문헌 검색의 결과가 아니며, 그런 논문이 없다는 것을 확인한 것이 아니다.
