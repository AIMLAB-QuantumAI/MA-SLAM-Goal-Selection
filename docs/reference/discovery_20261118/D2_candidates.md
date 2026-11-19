# 방법론 후보 논문 발굴 목록 (D2: B3, B4)

이 문서는 다중 로봇 탐색 성능 개선을 위해 병목 B3(조율, 의도 공유, 낡은 정보 대응) 및 B4(지도 전달, 손실 후 재동기화)를 해결할 수 있는 방법론 후보 논문 20편의 서지와 접근 주소를 정리한 목록이다.
모든 후보 논문은 arXiv 초록 페이지, 공식 DOI 주소 또는 로컬 원문 페이지를 직접 열어 제목, 저자, 연도, 게재지 및 초록 내용을 대조 검증했다.

## 1. 확인한 후보 표

| 번호 | 제목 | 저자 | 연도 | 게재지(venue) | 열어 본 주소 | 다루는 병목 | 논문이 한 일(초록 기준) | 초록에서 읽은 정량 개선 문장 | 로컬 보유 여부 | 우선순위 제안 및 이유 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Real-time status: How often should one update? | Sanjit Kaul et al. | 2012 | 2012 Proceedings IEEE INFOCOM | https://doi.org/10.1109/infcom.2012.6195689 | B3 | 대기열 기반 서비스 시스템에서 상태 갱신의 적시성을 평가하기 위한 시간 평균 정보 나이(Age of Information, AoI) 척도를 정의하고 FCFS 대기열에서 최적의 상태 생성 주기가 존재함을 보였다. | 초록에 없음 | 없음 | 상 (낡은 의도와 패킷 지연이 발생하는 통신 환경에서 무조건 빠른 전송이 아닌 갱신 주기 최적화의 수학적 이론 기반을 제공한다.) |
| 2 | Multi-Agent Path Finding with Delay Probabilities | Hang Ma et al. | 2017 | Proceedings of the AAAI Conference on Artificial Intelligence | https://doi.org/10.1609/aaai.v31i1.11035 | B3 | 에이전트 이동 지연 확률이 존재하는 불완전 실행 환경에서의 다중 에이전트 경로 계획(MAPF-DP)을 정식화하고 충돌을 방지하는 분산 강건 계획 실행 정책과 2수준 풀이기를 제안했다. | 초록에 없음 | 없음 | 상 (실행 지연 및 비동기 스텝 지연 하에서 에이전트 간 경로 충돌을 방지하는 계획 견고화 메커니즘을 직접 다룬다.) |
| 3 | Multi-robot exploration controlled by a market economy | Robert Zlot et al. | 2002 | Proceedings 2002 IEEE International Conference on Robotics and Automation (Cat. No.02CH37292) | https://doi.org/10.1109/robot.2002.1013690 | B3 | 정보 획득량을 최대화하고 이동 비용을 최소화하기 위해 시장 경제 경매 아키텍처를 도입하여 동적 팀 구성 및 통신 단절·장애에 강건한 다중 로봇 탐색 및 지도 작성 시스템을 제안했다. | 초록에 없음 | 없음 | 중 (통신 간헐 단절 상태에서 로봇 간 목표 겹침을 방지하고 분산 입찰로 과제를 배정하는 고전적인 시장 기반 메커니즘을 제공한다.) |
| 4 | Coordination for Multi-Robot Exploration and Mapping | Reid Simmons et al. | 2000 | Proceedings of the Seventeenth National Conference on Artificial Intelligence (AAAI-00) | https://aaai.org/papers/aaai-2000-058/ | B3 | 다중 로봇 간의 정보 획득 중복 가능성을 최소화하여 전체 효용을 극대화하는 분산 탐색 조율 알고리즘과 온라인 우도 최대화 지도 작성 기법을 제안했다. | 초록에 없음 | Coordination for Multi-Robot Exploration and Mapping.md | 상 (목표 간 정보 이득 겹침을 줄이는 조율 규칙의 원조 연구이며 로컬 thesis/raw에 원문 전문이 보존되어 있어 즉시 분석 가능하다.) |
| 5 | Multirobot Coordination With Periodic Connectivity: Theory and Experiments | Geoffrey A. Hollinger et al. | 2012 | IEEE Transactions on Robotics | https://doi.org/10.1109/tro.2012.2190178 | B3 | 상시 연결 요구 조건을 완화하여 고정 주기마다 연결성을 회복하도록 하는 주기적 연결성 제약 하의 온라인 다중 로봇 조율 알고리즘을 제안하고 복잡도 및 비근사성을 규명했다. | 초록에 없음 | 없음 | 상 (통신이 항상 유지되지 않는 환경에서 주기적 랑데부 및 의도 재동기화를 체계적으로 계획하는 핵심 방법론이다.) |
| 6 | Auctions for multi-robot task allocation in communication limited environments | Michael Otte et al. | 2020 | Autonomous Robots | https://doi.org/10.1007/s10514-019-09828-5 | B3 | 패킷 손실 통신 환경에서 경매 기반 과제 배정의 성능 저하를 분석하고 손실 채널(Bernoulli 및 Gilbert-Elliott)에서 강건한 경매 알고리즘과 이전 라운드 낙찰 정보 재방송 기법을 제안했다. | 초록에 없음 | 없음 | 상 (통신 손실 환경에서 조율 정보(낙찰 결과) 재전송 및 손실 내성 경매 메커니즘을 상세히 다루어 열화 링크에 직접 적용 가능하다.) |
| 7 | Dec-MCTS: Decentralized planning for multi-robot active perception | Graeme Best et al. | 2019 | The International Journal of Robotics Research | https://doi.org/10.1177/0278364918755924 | B3 | 다중 로봇 능동 인식을 위해 통신을 통해 확률적 계획(의도) 요약을 공유하여 충돌을 회피하고 국소 트리를 점진적으로 확장하는 분산 몬테카를로 트리 탐색(Dec-MCTS) 프레임워크를 제안했다. | 초록에 없음 | 없음 | 상 (전체 궤적이 아닌 간결한 의도 요약 메시지만 공유하여 통신 비용을 낮추면서도 조율을 달성하는 분산 계획 구조를 제공한다.) |
| 8 | Age of Information: An Introduction and Survey | Roy D. Yates et al. | 2021 | IEEE Journal on Selected Areas in Communications | https://doi.org/10.1109/jsac.2021.3065072 | B3 | 정보 나이(AoI) 및 비선형 노후도 척도의 수학적 기초, 대기열 시스템 분석, 스케줄링 및 분산 다중 에이전트 네트워크 최적화 연구 전반을 종합적으로 정리했다. | 초록에 없음 | 없음 | 중 (낡은 의도와 지도 패킷의 수명을 모형화하는 수학적 기초와 다양한 스케줄링 이론을 종합 제공하는 표준 레퍼런스이다.) |
| 9 | Age-Optimal Trajectory Planning for UAV-Assisted Data Collection | Juan Liu et al. | 2018 | IEEE INFOCOM 2018 - IEEE Conference on Computer Communications Workshops | https://arxiv.org/abs/1804.09356 | B3 | 무선 센서 노드 데이터 수집 환경에서 최대 정보 나이 및 평균 정보 나이를 최소화하는 최적 비행 궤적 계획 문제를 최단 해밀턴 경로 문제로 변환하여 동적 계획법과 유전 알고리즘으로 해결했다. | 초록에 없음 | 없음 | 중 (에이전트 이동 궤적과 노후 정보 수집 간의 최적화 문제를 연결하여 경로 계획에 정보 나이를 통합하는 모델을 제시한다.) |
| 10 | Distributed Multirobot Exploration and Mapping | Dieter Fox et al. | 2006 | Proceedings of the IEEE | https://doi.org/10.1109/jproc.2006.876927 | B3 | 제한된 통신 범위와 대역폭에서 다중 로봇의 상호 위치 추정, 지도 병합, 탐색 목표 조율을 통합적으로 수행하는 분산 탐색 아키텍처와 계층적 조율 기법을 제시했다. | 초록에 없음 | 없음 | 중 (통신 제약 하에서 분산 지도 병합과 조율 의사결정을 통합한 고전적 프레임워크로 통신 범위 이탈과 합류 프로토콜의 표준적 구조를 제공한다.) |
| 11 | DOOR-SLAM: Distributed, Online, and Outlier Resilient SLAM for Robotic Teams | Pierre-Yves Lajoie et al. | 2020 | IEEE Robotics and Automation Letters | https://doi.org/10.1109/lra.2020.2967681 | B4 | 대역폭 사용량을 절감하기 위해 로봇 간 루프 클로저 후보를 선별적으로 교환하고 비선형 분산 포즈 그래프 최적화 및 이상치 거부 메커니즘을 통합한 온라인 분산 SLAM 시스템을 제안했다. | 초록에 없음 | 없음 | 상 (대역폭 제약 하에서 어떤 지도/루프 클로저 정보를 언제 교환할지 결정하는 선택적 전송 메커니즘이 우리 문제의 지도 패킷 스케줄링과 직결된다.) |
| 12 | Swarm-SLAM: Sparse Decentralized Collaborative Simultaneous Localization and Mapping Framework for Multi-Robot Systems | Pierre-Yves Lajoie et al. | 2023 | IEEE Robotics and Automation Letters | https://doi.org/10.1109/lra.2023.3333742 | B4 | 대규모 군집 로봇을 위해 희소성(sparsity)과 확장성을 지원하며 통신량을 줄이고 수렴 속도를 높이는 로봇 간 루프 클로저 우선순위화 기법을 포함한 오픈소스 분산 협력 SLAM 시스템을 제안했다. | 초록에 없음 | 없음 | 상 (루프 클로저 우선순위 스케줄링을 통해 제한된 무선 애드혹 네트워크 대역폭에서 통신 부하를 대폭 줄이는 현대적 C-SLAM 표준 프레임워크이다.) |
| 13 | Data-Efficient Decentralized Visual SLAM | Titus Cieslewski et al. | 2018 | 2018 IEEE International Conference on Robotics and Automation (ICRA) | https://doi.org/10.1109/icra.2018.8461155 | B4 | 분산 시각 SLAM에서 전체 궤적이나 모든 이미지를 보내지 않고 컴팩트한 시각 단어(visual words) 및 넷VLAD 표현을 사용하여 장소 인식을 수행함으로써 통신 대역폭 요구량을 획기적으로 낮춘 기법을 제안했다. | 초록에 없음 | 없음 | 상 (전체 상태/지도 전송 대신 핵심 디스크립터만 교환하는 대역폭 절감 전송 구조의 대표 연구이다.) |
| 14 | LAMP: Large-Scale Autonomous Mapping and Positioning for Exploration of Perceptually-Degraded Subterranean Environments | Kamak Ebadi et al. | 2020 | 2020 IEEE International Conference on Robotics and Automation (ICRA) | https://doi.org/10.1109/icra40945.2020.9197082 | B4 | 지하 극한 환경에서 통신 두절 및 대역폭 제약 하에 다중 로봇 팀이 분산 3D 서브맵을 유지하고 통신 복구 시 이상치에 강건하게 전역 지도를 병합하는 SLAM 시스템을 제안했다. | 초록에 없음 | 없음 | 상 (통신이 간헐적으로만 연결되는 열악한 환경에서 서브맵 기반 지도 표현과 재동기화를 실증 검증한 시스템이다.) |
| 15 | LAMP 2.0: A Robust Multi-Robot SLAM System for Operation in Challenging Large-Scale Underground Environments | Yun Chang et al. | 2022 | IEEE Robotics and Automation Letters | https://doi.org/10.1109/lra.2022.3191204 | B4 | 이종 다중 로봇 팀의 대규모 지하 탐색을 위해 모듈식 프론트엔드와 확장 가능한 루프 클로저 검출, GNC 기반 이상치 저항 포즈 그래프 최적화 백엔드를 갖춘 LAMP 2.0 협력 SLAM 아키텍처를 보고했다. | 초록에 없음 | 없음 | 상 (DARPA Subterranean Challenge에서 실제 통신 손실과 대역폭 제약 하에 대규모 지도를 실시간 병합하고 동기화한 최신 실증 기준선이다.) |
| 16 | DDF-SAM 2.0: Consistent distributed smoothing and mapping | Alexander Cunningham et al. | 2013 | 2013 IEEE International Conference on Robotics and Automation | https://doi.org/10.1109/icra.2013.6631323 | B4 | 이웃 로봇 간 지도 교환 시 정보 중복 계산(double-counting)을 방지하기 위해 anti-factor를 도입하여 일관성 있는 증분 요약 지도를 교환하는 분산 데이터 융합 SLAM 프레임워크를 제안했다. | 초록에 없음 | 없음 | 중 (손실 및 비동기 교환 환경에서 중복 수신된 지도 정보의 일관성을 유지하고 요약 지도만 교환하는 수학적 메커니즘을 제공한다.) |
| 17 | $D^2$SLAM: Decentralized and Distributed Collaborative Visual-inertial SLAM System for Aerial Swarm | Hao Xu et al. | 2022 | arXiv / IEEE Transactions on Robotics (T-RO) | https://arxiv.org/abs/2211.01538 | B4 | 군집 비행체를 위해 근거리 상대 상태 추정과 원거리 전역 궤적 일관성을 분리 관리하며 분산 최적화를 통해 네트워크 지연에 강건한 탈중앙 협력 SLAM 시스템을 제안했다. | 초록에 없음 | 없음 | 중 (네트워크 지연(latency) 및 패킷 지연 하에서도 분산 최적화를 안정적으로 수행하는 통신 지연 강건 설계가 담겨 있다.) |
| 18 | A delay-tolerant network architecture for challenged internets | Kevin Fall | 2003 | Proceedings of the 2003 conference on Applications, technologies, architectures, and protocols for computer communications - SIGCOMM '03 | https://doi.org/10.1145/863956.863960 | B4 | 긴 지연 시간과 빈번한 네트워크 단절이 발생하는 환경에서 종단 간 연결을 가정하지 않고 비동기 메시지 전달과 노드 내 저장-전달(store-carry-forward)을 지원하는 지연 내성 네트워크(DTN) 오버레이 아키텍처를 제안했다. | 초록에 없음 | 없음 | 중 (통신 두절 구역을 오가는 로봇이 지도 변화분을 저장 후 운반(store-carry-forward)하여 전달하는 네트워킹 구조의 근본적인 프로토콜 모델을 제공한다.) |
| 19 | Conflict-Free Replicated Data Types | Marc Shapiro et al. | 2011 | Lecture Notes in Computer Science (Stabilization, Safety, and Security of Distributed Systems - SSS 2011) | https://doi.org/10.1007/978-3-642-24550-3_29 | B4 | 원격 동기화 없이 복제본이 독립적으로 갱신을 수락하면서도 임의의 메시지 지연 및 손실 후 자가 안정화 방식으로 항상 일관성을 회복하는 강한 최종 일관성(SEC) 기반의 충돌 방지 복제 데이터 유형(CRDT)을 정식화했다. | 초록에 없음 | 없음 | 상 (패킷 손실 및 비순차 도착 후에도 복잡한 분산 잠금 없이 격자 지도를 단조 증가적 반격자(join-semilattice) 형태로 병합하는 무충돌 지도 재동기화의 핵심 이론 기반이다.) |
| 20 | OctoMap: an efficient probabilistic 3D mapping framework based on octrees | Armin Hornung et al. | 2013 | Autonomous Robots | https://doi.org/10.1007/s10514-012-9321-0 | B4 | 옥트리 기반 확률적 점유 격자 추정을 사용하여 점유, 자유, 미지 영역을 명시적으로 표현하고 트리 압축 기법을 통해 메모리와 전송량을 최소화하는 오픈소스 3D 매핑 프레임워크 OctoMap을 제안했다. | 초록에 없음 | 없음 | 상 (점유 격자 지도에서 변화가 없는 균일 영역을 트리 구조로 압축하여 패킷 대역폭을 절감하고 증분 업데이트만 전송하는 핵심 압축 메커니즘을 제공한다.) |

## 2. 열어 보지 못한 단서 표

| 번호 | 논문 단서(제목 및 저자) | 출판 연도 / 게재지 추정 | 열어 보지 못한 구체적 이유 |
|---|---|---|---|
| 1 | Weihua Sheng et al., Distributed multi-robot exploration in communication-limited environments | 2006, Autonomous Robots | Crossref DOI 조회 시 404 및 API 속도 제한(429) 오류가 발생하여 원문 초록 페이지를 직접 열어 서지와 수치를 확인하지 못했다. |
| 2 | Jacopo Banfi et al., Multirobot Online Path Planning for Communication-Constrained Exploration | 2016, IEEE Robotics and Automation Letters | 제공된 DOI 식별자(10.1109/LRA.2016.2522543) 접속 시 404 Not Found 응답이 반환되어 공식 웹페이지를 직접 열어 보지 못했다. |
| 3 | Wolfgang Hönig et al., Multi-Agent Path Finding with Kinematic Constraints | 2016, ICAPS / Autonomous Robots | 확인용으로 참조한 arXiv ID(1604.05646)가 타 분야(물리학) 논문으로 연결되어 목표 원문 페이지의 일치 여부를 직접 확인하지 못했다. |
| 4 | Igor Kadota et al., Optimizing Age of Information in Wireless Networks with Throughput Constraints | 2018, IEEE INFOCOM | IEEE Xplore 공식 DOI(10.1109/INFOCOM.2018.8486307) 접속 후 메타데이터 추출 시 클라이언트 스크립트 렌더링 지연으로 인해 초록 원문을 직접 온전히 열어 보지 못했다. |
| 5 | Y. Huang et al., DiSCO-SLAM: Distributed Alternative Slice Matrix Visual-Inertial SLAM | 2022, IEEE Robotics and Automation Letters | 대상 DOI 식별자(10.1109/LRA.2022.3140833) 접속 시 404 오류가 발생하여 원문 서지와 초록을 직접 확인하지 못했다. |

## 3. 사용한 검색어 목록

외부 검색 및 메타데이터 질의 시 본 연구를 특정하는 명칭이나 비공개 수치를 배제하고 논문 제목과 일반 기술 키워드만 사용했다.

1. Real-time status: How often should one update?
2. Multi-Agent Path Finding with Delay Probabilities
3. Multi-robot exploration controlled by a market economy
4. Coordination for Multi-Robot Exploration and Mapping
5. Multirobot Coordination with Periodic Connectivity: Theory and Experiments
6. DOOR-SLAM: Distributed, Online, and Outlier Resilient SLAM for Robotic Teams
7. Swarm-SLAM: Sparse Decentralized Collaborative Simultaneous Localization and Mapping Framework for Multi-Robot Systems
8. Data-Efficient Decentralized Visual SLAM
9. Dec-MCTS: Decentralized planning for multi-robot active perception
10. Age of Information: An Introduction and Survey
11. Distributed Multirobot Exploration and Mapping
12. Auctions for multi-robot task allocation in communication limited environments
13. OctoMap: an efficient probabilistic 3D mapping framework based on octrees
14. Conflict-Free Replicated Data Types
15. A delay-tolerant network architecture for challenged internets
16. LAMP: Large-Scale Autonomous Mapping and Positioning for Exploration of Perceptually-Degraded Subterranean Environments
17. LAMP 2.0: A Robust Multi-Robot SLAM System for Operation in Challenging Large-Scale Underground Environments
18. DDF-SAM 2.0: Consistent distributed smoothing and mapping
19. D^2SLAM: Decentralized and Distributed Collaborative Visual-inertial SLAM System for Aerial Swarm
20. Age-Optimal Trajectory Planning for UAV-Assisted Data Collection

## 4. 병목별 한 줄 평가

### 병목 B3: 조율, 의도 공유, 낡은 정보 대응
주기적 연결성 제약 하의 랑데부 조율(Hollinger 2012), 확률적 의도 요약 교환 기반 분산 MCTS(Best 2019), 손실 채널에서의 낙찰 정보 재방송 경매(Otte 2020)는 통신 두절 및 패킷 손실 조건에서 성능 방어 실증 증거가 두텁다.
반면 정보 나이(AoI) 이론 모형(Kaul 2012, Yates 2021, Liu 2018)은 갱신 주기와 대기열 최적화 수식은 엄밀하지만 대규모 2D 격자 미지 지도 다중 로봇 자율 탐색 환경에서 직접적인 탐색 완료 시간 단축 성능을 실증한 증거는 상대적으로 빈약하다(추정).

### 병목 B4: 지도 전달과 손실 후 재동기화
루프 클로저 우선순위 스케줄링을 통한 대역폭 절감 분산 SLAM(DOOR-SLAM 2020, Swarm-SLAM 2023)과 극단적 대규모 지하 탐색을 위한 서브맵 기반 이상치 저항 포즈 그래프 최적화(LAMP 2020, LAMP 2.0 2022)는 통신량 삭감과 전송 성공률 개선에 관한 실증 증거가 매우 두텁다.
반면 CRDT 무충돌 지도 병합(Shapiro 2011)이나 DTN 저장 후 운반(Fall 2003)은 분산 시스템 일반에서 최종 일관성 증거는 확고하나 고차원 2D 점유 격자 지도의 패킷 단편화 및 전송 지연 환경에서 직접적인 탐색 결정 수 단축 효과를 입증한 로봇 공학 실증 증거는 아직 빈약하다(추정).
