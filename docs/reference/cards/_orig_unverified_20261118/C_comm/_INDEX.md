# 클러스터 C 인덱스: 통신 제한과 손실에 강건한 다중 로봇 탐색·협력 (_INDEX.md)

이 문서는 Phase 1 문헌 조사 클러스터 C(통신 제한과 손실에 강건한 다중 로봇 탐색·협력)의 카드 목록, 검토 현황, 미확인 및 서지 미완 항목, 그리고 C 클러스터 종합 분석을 정리한 색인이다.

## 카드 목록

| 파일명 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 관련 질문 | 한 줄 관련성 |
|---|---|---|---|---|---|---|---|
| [ge_2025_hermes_map_distillation.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/ge_2025_hermes_map_distillation.md) | Ge et al. | 2025 | IEEE Transactions on Mobile Computing | 원문 확인 | 게재본 | 질문 3 | 에지 보조 C-SLAM에서 엔트로피 기반 지도 증류와 대역폭 코디네이터로 10 Mbps 극한 제약 하 전역 지도 병합 유지 |
| [sun_2024_dynamic_size_message_scheduling.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/sun_2024_dynamic_size_message_scheduling.md) | Sun et al. | 2024 | IEEE Transactions on Mobile Computing | 원문 확인 | arXiv 선공개본 | 질문 3 | 총 대역폭 예산 하에서 메시지 효용 평가와 DFT 기반 클리핑/압축으로 바이트 단위 가변 크기 메시지 스케줄링 구현 |
| [huang_2024_qmnet_importance_scheduling.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/huang_2024_qmnet_importance_scheduling.md) | Huang & Zhou | 2024 | IEEE Transactions on Mobile Computing | 원문 확인 | arXiv 선공개본 | 질문 3 | 수신자 필요를 반영하는 질의-메시지 이원 구조와 미전송 메시지 예측 보상으로 70% 통신 자원 절감 및 충돌 회피 |
| [yu_2024_effective_communication_entropy.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/yu_2024_effective_communication_entropy.md) | Yu et al. | 2024 | IEEE Transactions on Mobile Computing | 원문 확인 | 게재본 | 질문 3 | 샤논 코딩 정리 기반 메시지 양자화 및 대리 엔트로피 최소화(SEM+SBM)로 10% 대역폭 및 50% 패킷 손실 하 강건성 입증 |
| [nguyen_2024_decentralized_coordination_mcts.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/nguyen_2024_decentralized_coordination_mcts.md) | Nguyen et al. | 2024 | IEEE Transactions on Mobile Computing | 원문 확인 | 저자 수락 원고 | 질문 3 | 패킷 전송 시간 모델링과 슬라이딩 윈도우 MCTS 분산 조율로 90% 통신 유실 환경에서도 안정적 능동 수집 커버리지 보장 |
| [zhang_2025_low_latency_edge_slam.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/zhang_2025_low_latency_edge_slam.md) | Zhang et al. | 2025 | IEEE Transactions on Mobile Computing | 원문 확인 | arXiv 선공개본 | 질문 3 | 시변 대역폭 하 A3C 강화학습 기반 특징 인코딩 적응과 Lyapunov 우선순위 큐 스케줄링으로 E2E 지연 47% 단축 |
| [zha_2026_sparsified_information_diffusion.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/zha_2026_sparsified_information_diffusion.md) | Zha et al. | 2026 | IEEE Transactions on Mobile Computing | 원문 확인 | arXiv 선공개본 | 질문 3 | 사건 구동(Event-Triggered) 정보 필터와 상관 인지 확산 융합으로 통신량을 28~53% 삭감하면서도 추정 정확도 유지 |
| [ma_2025_privileged_exploration.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/ma_2025_privileged_exploration.md) | Ma et al. | 2025 | Springer DARS | 원문 확인 | arXiv 선공개본 | 질문 2, 3 | 부분 지도를 256바이트 고정 잠재 벡터로 압축하고 특권 강화학습으로 훈련해 전역 지도 공유 대비 통신량 99.2% 절감 |
| [tan_2023_macro_actions_dropout.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/tan_2023_macro_actions_dropout.md) | Tan et al. | 2023 | IEEE Robotics and Automation Letters | 원문 확인 | 게재본 | 질문 2, 3 | 장기 매크로 행동과 통신 불변 특징(CIF)으로 완전 통신 두절(CSP 0%) 환경에서도 성능 저하 없이 다중 로봇 탐색 지속 |
| [silva_2025_intermittent_rendezvous.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/silva_2025_intermittent_rendezvous.md) | da Silva & Chaimowicz | 2025 | IEEE ICAR | 원문 확인 | arXiv 선공개본 | 질문 1, 3 | 통신 단절 환경에서 MILP 기반 랑데부 일정 계획과 여유 시간 마진(H <= 0) 추적으로 사전 지도 없이 정시 조우 및 지도 결합 달성 |
| [rossano_2026_adaptive_communication_windows.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/rossano_2026_adaptive_communication_windows.md) | Rossano et al. | 2026 | arXiv preprint | 원문 확인 | arXiv판 | 질문 1, 3 | 적응형 통신 창과 차량 오리엔티어링(VOP) 우회 비용 산정(MACE)으로 통신 우회 가치를 동적 평가하여 최악 25% 완료 시간 13.6% 단축 |
| [jamwal_2026_probabilistic_peer_intent.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/jamwal_2026_probabilistic_peer_intent.md) | Jamwal et al. | 2026 | arXiv preprint | 원문 확인 | arXiv판 | 질문 1, 3 | 동료 이동 궤적을 연속 확률장(PPI)으로 변환하고 멀티홉(MH)으로 전파하여 직접 통신 반경 밖 원거리 동료 간 탐색 중복 억제 |
| [lozanocuadra_2025_lunar_dtn.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/lozanocuadra_2025_lunar_dtn.md) | Lozano-Cuadra et al. | 2025 | IEEE iSpaRo | 원문 확인 | arXiv 선공개본 | 질문 3 | 달 지연 감내 네트워크(LDTN)의 FIFO 버퍼 및 최고령 패킷 폐기 환경에서 GAT-MARL 라우팅으로 패킷 전달률 97.5% 달성 |
| [saboia_2022_achord_intermittent_coordination.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/saboia_2022_achord_intermittent_coordination.md) | Saboia et al. | 2022 | IEEE Robotics and Automation Letters | 원문 확인 | 게재본 | 질문 3 | 패킷 수준 토픽별 전송 큐, ACK 수신 확인, 재전송 제어, bzip2 압축을 갖춘 실환경 지하 다중 로봇 통신 스택(ACHORD) |
| [yuan_2026_commhg_heterogeneous_graph.md](file:///C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/reference/cards/C_comm/yuan_2026_commhg_heterogeneous_graph.md) | Yuan et al. | 2026 | arXiv preprint | 원문 확인 | arXiv판 | 질문 2, 3 | 정보 나이(AoI) 조건화 이종 그래프와 MARL(PPO) 기반 통신 질의 학습으로 16대 로봇 규모 및 통신 열화 하 완수율 0.89 유지 |

## 미확인 항목 (원문 미열람 페이월 논문)

아래 5편은 Crossref 및 IEEE 메타데이터로 서지와 게재 사실은 검증되었으나, IEEE 페이월로 인해 원문 전문을 열람하지 못하여 `_NEED_DOWNLOAD.md`로 등록하고 정밀 카드를 작성하지 않은 항목이다.

| 키 | 전체 제목 | 제1저자 | venue | 연도 / 권(호) / 쪽 / 월 | DOI |
|---|---|---|---|---|---|
| li2026divide | Divide and Conquer: Advancing Large-Scale Multi-Agent Pathfinding With Hierarchical Reinforcement Learning | Bing Li | IEEE TMC | 2026년 / 25권 1호 / 102--116쪽 / 1월 | 10.1109/TMC.2025.3592410 |
| li2024reshaping | Reshaping Edge-Assisted Visual SLAM by Embracing On-Chip Intelligence | Danyang Li | IEEE TMC | 2024년 / 23권 12호 / 12983--12997쪽 / 12월 | 10.1109/TMC.2024.3424452 |
| xie2025towards | Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing | Qi Xie | IEEE TMC | 2025년 / 24권 4호 / 2551--2563쪽 / 4월 | 10.1109/TMC.2024.3496856 |
| liu2024distributed | A Distributed Competitive and Collaborative Coordination for Multirobot Systems | Mei Liu | IEEE TMC | 2024년 / 23권 12호 / 11436--11448쪽 / 12월 | 10.1109/TMC.2024.3397242 |
| huang2026pare | PARE-MARL: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms | Jie Huang | IEEE TMC | 2026년 / 25권 12호 / 24563--24580쪽 / 12월 | 10.1109/TMC.2026.3736583 |

## 서지 미완 항목

아래 3편은 arXiv preprint 원문을 직접 확인하고 정밀 카드를 작성하였으나, 아직 정식 피어리뷰 저널이나 프로시딩의 권, 호, 페이지 번호 및 정식 출판 DOI가 확정되지 않은 선공개본이므로 지침 6절 규칙에 따라 `_verified.bib`에서 제외하고 서지 미완으로 분류한다.

| 키 | 제목 | 제1저자 | arXiv ID | 미완 필드 사유 |
|---|---|---|---|---|
| rossano2026communication | Communication-Constrained Multi-Robot Exploration With Adaptive Communication Windows | Ben Rossano | arXiv:2609.12502 | 정식 게재본 미확인 (volume, number, pages, doi 부재) |
| jamwal2026decentralized | Decentralized Multi-Robot Exploration With Probabilistic Peer Intent and Multi-Hop Plan Propagation | Saurbh Singh Jamwal | arXiv:2609.22726 | 정식 게재본 미확인 (volume, number, pages, doi 부재) |
| yuan2026commhg | Communication-Aware Heterogeneous Graph Learning for Decentralized Multi-Human Multi-Robot Task Allocation | Ziqin Yuan | arXiv:2609.32935 | 정식 게재본 미확인 (volume, number, pages, doi 부재) |

## 다른 클러스터와의 관계 및 교차 참조

작업 착수 시점(11:25)에는 타 클러스터 폴더가 비어 있었으나, 작업 진행 도중 동시 생성된 타 클러스터 카드와 다음과 같은 상호 보완적 관계를 갖는다.
1. D 클러스터(D_tmc)와의 관계: Ge 2025, Sun 2024, Huang 2024, Yu 2024, Nguyen 2024, Zhang 2025, Zha 2026, Ma 2025, Tan 2023 등 TMC 게재 및 관련 9편은 D 클러스터에서도 검토되었다. D 클러스터가 TMC 학술지의 평가 규모, 시뮬레이터, 통계 검정, 하드웨어 플랫폼 관행에 집중한 반면, 본 C 클러스터는 통신 모형 수준(패킷, 큐, 대역폭, 손실), 강건성 획득 계층, 링크 열화 평가에 집중하여 분석했다.
2. C 클러스터 고유 카드: Silva 2025(간헐 랑데부), Rossano 2026(MACE), Jamwal 2026(확률적 의도 멀티홉), Lozano-Cuadra 2025(달 DTN GAT-MARL), Saboia 2022(ACHORD 패킷 스택), Yuan 2026(CommHG 정보 나이) 등 6편은 통신 제약 및 패킷/간헐 연결에 특화된 C 클러스터만의 핵심 고유 자산이다.
3. 로컬 단서 중 미포함 항목 사유:
   - Bahrami 2024 (IEEE TCNS 2025): 적대적 공격 하의 다중 로봇 합의/대형 제어 논문으로 점유 지도 및 프론티어 탐색을 다루지 않아 본 15선에서 제외함.
   - Tasooji 2025 (IEEE IROS 2025): 재밍 하의 협력 위치추정(CL) 논문으로 탐색 목표 선택과 거리가 있어 제외함.
   - Nettleton 2003 (Springer 2006): 분산 SLAM 고전이나 최근 3년 연구 중심 선별 원칙에 따라 제외함.
   - Tian 2025 (MoRoCo, arXiv 2025): 원문 내 로봇 규모 수치 불일치(8대 vs 10대)가 존재하여 제외함.

## C 클러스터 종합

(1) 통신 계층 보완 방법: 실제 다중 로봇 시스템은 고정 ACK와 지도 영구 손실을 방지하기 위해 토픽별 전송 큐 버퍼링과 수신 확인 ACK 기반 큐 제거, 단절 후 재연결 시 네트워크 폭주를 막는 응용 계층 재전송 정책 및 bzip2 압축을 필수적으로 도입하며 (saboia_2022_achord), 무선 자원 고갈 시 엔트로피 기반 지도 증류와 키프레임 트리밍을 결합한 대역폭 코디네이터를 적용해 10 Mbps 이하에서도 지도 병합 연속성을 유지한다 (ge_2025_hermes). 또한 수신자의 필요를 반영하는 질의-메시지 이원화와 결측 메시지 신경망 예측 보상을 결합하여 70%의 통신 자원을 절감한다 (huang_2024_qmnet).
(2) 정책·학습 쪽 강건화 방법: 부분 관측 지도의 세부 텐서 전체를 전송하는 대신 256바이트 고정 잠재 벡터로 압축하고 훈련 단계에서 정답 전역 지도를 비평가에 주입하는 특권 강화학습을 통해 99.2%의 대역폭 삭감과 탐색 효율을 양립시키며 (ma_2025_privileged), 장기 공간 의도를 담는 매크로 행동과 통신 불변 특징(CIF)을 구성하여 통신이 완전히 두절된 극한 상황(CSP 0%)에서도 탐색 성능의 붕괴를 원천 차단한다 (tan_2023_macro_actions). 나아가 정보 나이(AoI)를 명시적으로 인코딩한 이종 그래프 조건화와 질의/브로드캐스트 능동 통신 제어를 결합하여, 단순 IPPO가 통신 열화 시 급격히 붕괴하는 취약점을 극복하고 높은 완수율을 유지한다 (yuan_2026_commhg).
(3) 열화 단계별 강건성 평가 관행: 최근 문헌들은 이상적 통신 가정을 탈피하여 가용 대역폭(100%부터 10%까지 단계적 축소, yu_2024_effective_communication), 통신 성공 확률(CSP 100%, 80%, 50%, 0% 단계별 강하, tan_2023_macro_actions), 무작위 메시지 유실률(0%부터 90% 유실까지 단계적 열화, nguyen_2024_decentralized_coordination), 그리고 통신 제약 강도(Nominal, Low, High 3단계 열화, yuan_2026_commhg)를 인위적으로 주입하며 알고리즘의 보상 저하율 및 최악 탐색 완료 시간을 통계적으로 검증하는 평가 프로토콜을 표준 관행으로 확립하고 있다.
단, 물리 무선 환경의 패킷 단편화, 전송 큐 적체, RTO 재전송 지연, 그리고 점유 격자 지도 묶음의 손실 복구를 MARL 능동 SLAM 탐색 정책과 통합하여 단계적 열화 평가를 수행한 선행 연구는 확인하지 못함.