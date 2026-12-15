# 다중 로봇 통신 논문 최근 문헌 재조사 (2021~2026, 2019~2020 근접작 포함)

작성일 2026-12-15. 범위는 A(종단 간 대 릴레이 전환 라우팅), B(지도·데이터 공유와 미들웨어), C(노드별 통신 예산)이다. 검색은 로컬 서고(`archive/papers`, `thesis/raw`, `docs/reference/cards`)를 먼저 확인한 뒤 웹 검색과 Crossref/arXiv/출판사 페이지 대조 순서로 했다. 질의에는 연구실·사용자 정보를 넣지 않았고, 제안 규칙은 일반 키워드로만 바꿔 검색했다.

범례. 표의 (i)는 로봇 자신의 전송·전달 실패 기록 사용, (ii)는 제공 부하 대 링크 용량비 사용, (iii)은 히스테리시스·래치·체류 시간 사용이다. ○는 사용, △는 부분 또는 간접, ×는 사용하지 않음, ?는 확인하지 못함이다. 확인 수준은 "로컬 원문"(thesis/raw 본문을 일부 읽음), "초록 기준, 원문 미확인", "출판사 웹 본문 요약 기준"으로 구분했다.

## 1. 요약

**신규성 1(R/D 모드 선택).** 2021~2026 범위에서 같은 조합을 찾지 못했다. 조합이란 연결 성분 안에서 로봇이 자기 D 모드 종단 실패율, 1홉 시도 손실률, 제공 부하 대 용량비로 릴레이(R)와 종단 간(D)을 고르고, 히스테리시스 래치와 체류 시간을 두며, 추가 제어 메시지를 쓰지 않는 구성이다. 가장 가까운 문헌은 다음 순서다.

1. Kang and Chung 2020(Electronics 9(3):439). 종단 간(AODV) 우선, 경로 탐색(RREQ) 재시도가 상한까지 실패하면 DTN(PRoPHET 계열) 모드로 전환하고, 60 s 고정 타이머로 위상을 교대한다. 구조는 가장 가깝다. 전환 신호가 경로 탐색 실패와 타이머이고, 데이터 전달 성공률·ACK 통계·부하비·히스테리시스는 쓰지 않는다(웹 본문 요약 기준). 2020년 논문이라 지정 범위 바로 밖이다.
2. 기존 확인분(Lakkakorpi 2010, R3 2011, HYMAD 2010, Raffelsberger 2013, STAR 2011)은 그대로 유효하다. 이번 검색에서 이를 뒤집는 최근 논문은 나오지 않았다.
3. Manfredi 2024(Machine Learning 113(10)). 지연 대 패킷당 전송 수를 절충하는 전달 전략을 DRL로 학습한다. 두 고정 전략을 토글하는 선행 방식과 구별되는 학습 정책이며, 모드 전환 규칙이 아니다(초록 기준).
4. Puwar 2026(arXiv 2608.15380). ROS 2 구독자별 RELIABLE/BEST_EFFORT 경로 분리에 탐침 기반 분류와 히스테리시스를 쓴다. 계층이 다르고(단일 홉 pub/sub QoS), 탐침을 쓰므로 "추가 제어 메시지 없음"과 구분된다(초록 기준).
5. Choi 2026(arXiv 2608.02242, 로컬 원문). 공유 채널 지연이 신뢰성 타이머와 재전송을 자기 강화시켜 폭주로 번지는 과정을 닫힌 고리 모델로 설명한다. D 모드의 부하 붕괴를 정당화하는 근거 문헌으로 쓸 수 있고, 모드 전환 논문은 아니다.

로봇 지도 공유 쪽 2021~2026 논문(MOCHA, Shi 2024, Bayer and Faigl, Silva 2024/2025, IR2, MoRoCo, Achey 2026 등)은 탐색 정책(랑데부, 릴레이 배치), 압축·선택, 미들웨어 튜닝에 집중한다. 연결 성분 안에서 전달 방식 자체를 로봇이 국소 기록으로 고르는 규칙은 찾지 못했다. 이 서술은 "찾지 못함"이며 "존재하지 않음"의 증명이 아니다(아래 한계 참조).

**신규성 2(기준 부피에 앵커링한 노드별 바이트 예산).** 같은 조합을 찾지 못했다. 조합이란 같은 궤적의 전 대 전(all-to-all) 등가 바이트에 예산을 고정하고, 자기 셀의 첫 전송을 보호하며, 릴레이·재전송·요약을 하나의 예산으로 묶는 구성이다. 가까운 문헌은 다음과 같다.

1. Yu 2024(IEEE TMC, 로컬 카드 있음). MARL 메시지의 대역폭 한도를 전체 통신 대비 100, 75, 50, 25, 10%로 둔다. 기준 부피 대비 비율이라는 점에서 가장 가까운 선행이다. 단 메시지 차원 축소이고 노드별 바이트 회계가 아니다.
2. Chari 2024(arXiv 2409.09975). 시스템 전체 누적 대역폭 한도 아래 0/1 배낭으로 관측 공유를 고른다. 노드별 기준 부피 앵커링은 없다(초록 기준).
3. Lajoie 2024 Swarm-SLAM(RA-L 9(1)). 예산 제약 아래 후보 로봇 간 루프 클로저를 대수적 연결성 기준으로 고른다. 예산 단위가 루프 클로저 수이며 점유 셀 전송과 다르다(초록·검색 요약 기준).
4. Rayas Fernandez 2023(arXiv 2304.06873)은 메시지 효용 추정으로 네트워크 부하 42% 감소를 보고하나 예산이 아니라 선택 규칙이다. Zhao 2025(JSAC)는 한정된 무선 용량 안에서 전송 우선순위를 정한다(초록 기준).

**기준선 보강 권장.** 가장 시급한 것은 Kang and Chung 2020형 "실패 기반 폴백 + 고정 타이머" 하이브리드(구현 난이도 낮음~중간)다. 이어서 정보 가치 기반 통신 트리거(DORA 2026), 배낭 기반 예산 선택(iKnap 2024), 적응형 네트워크 코딩(Zaher 2026), 학습 기반 전달 전략(Manfredi 2024) 순이다. 상세는 3절에 있다.

**한계.** 웹 검색 도구는 Google Scholar, IEEE Xplore, ACM DL, DBLP를 직접 질의하지 못했다. A군은 약 13회 질의에서 2021년 이후 직접 일치 논문이 나오지 않았으나, 이는 도구 범위의 제약일 수 있다. 제출 전에 IEEE Xplore와 ACM DL에서 다음 문자열로 한 번 더 확인하기를 권한다. "hybrid MANET DTN" AND (switch OR fallback) AND (robot OR UAV), "store-carry-forward" AND "end-to-end" AND adaptive AND (acknowledgment OR loss), "communication budget" AND "per-robot" AND (map OR occupancy).

**기존 카드가 있어 재조사하지 않은 관련 문헌(`docs/reference/cards` 확인).** ACHORD 2022, Hermes 2025(Ge, TMC), Lozano-Cuadra 2025(달 DTN GAT-MARL), Psomiadis 2025, MoRoCo 2025, IR2 2024, MEF-Explore 2025, Meeting-Merging-Mission 2022, WiSER-X, Silva 2025(MILP 랑데부), Rossano 2026, Jamwal 2026, PRoID 2026, Yu 2024, Sun 2024, Huang 2024, Ma 2025, Tan 2023, Schack 2024, Lakkakorpi/STAR/R3/HYMAD(H 폴더). 이들의 상세는 각 카드를 따른다.

## 2. 문헌 표

### 표 A. 적응형·하이브리드 전달 방식 전환 (종단 간 대 릴레이)

| ID | 논문 (제1저자 et al., 연도, 게재처, DOI/arXiv) | 판단 신호와 방식 | (i) | (ii) | (iii) | 기준선 적합성 | 로컬 원문 | 확인 수준 |
|---|---|---|---|---|---|---|---|---|
| A1 | "An Improved Hybrid Routing Protocol Combining MANET and DTN," Kang et al., 2020, Electronics 9(3):439, DOI 10.3390/electronics9030439 | AODV로 경로 탐색 후 RREQ 재시도(3회, 20 s 간격)까지 E-RERR 미수신이면 DTN 모드로 전환. 모드 위상을 고정 타이머(60 s)로 교대. 중계 선택은 전달 가능성(Eq. 1, 임계 δ) 비교 | △ (경로 탐색 실패 횟수만. 데이터 ACK 통계는 미사용) | × | × (고정 위상, 히스테리시스 서술 없음) | 높음. D 우선 + 실패 시 R 폴백의 직접 대조군. ONE 시뮬레이터, 60대 기본, 20 Mbps | 없음 | 출판사 웹 본문 요약 기준 |
| A2 | "Adaptive Context-Aware VANET Routing Protocol for Intelligent Transportation Systems," Kazi et al., 2025, Network 5(4):47, DOI 10.3390/network5040047 | 교통 밀도·연결 지수·링크 수명으로 greedy, 클러스터, store-carry-forward 3모드 선택. 상태기계 서술 없음 | × | △ (밀도 대리변수. 큐 지표 없음) | × | 낮음. VANET 전용이고 모드별 평가 없음 | 없음 | 출판사 웹 본문 요약 기준 |
| A3 | "Learning an adaptive forwarding strategy for mobile wireless networks: resource usage vs. latency," Manfredi et al., 2024, Machine Learning 113(10):7157-7193, DOI 10.1007/s10994-024-06601-3 (arXiv 2207.11386) | DRL 정책이 단일 복사 전달을 학습. 보상이 지연과 패킷당 전송 수를 절충. 입력은 이웃·경로·맥락 관계 특징 | ? | △ (전송 수를 보상에 반영) | 해당 없음 (학습 정책) | 중간. 학습 기반 대조군이나 구현 난이도 높음 | 없음 | 초록 기준, 원문 미확인 |
| A4 | "Bringing Network Coding into Multi-Robot Systems: Interplay Study for Autonomous Systems over Wireless Communications," Zaher et al., 2026, IROS 2026, pp. 2078-2085, DOI 10.1109/IROS61738.2026.11776480 (arXiv 2603.17472) | 적응형 인과 네트워크 코딩이 목표 지연·처리율에 맞춰 코딩 중복을 선제 주입. 재전송 기반 전송과 비교(협력 위치추정, 추월 시나리오) | ? | ? | ? | 중간. 손실 복구 방식의 대안(ARQ 대 코딩) | 없음 | 초록 기준, 원문 미확인 |
| A5 | "Adaptive Bridge: A Proxy-Based Decoupling Layer for Mitigating DDS Backpressure in ROS 2," Puwar et al., 2026, arXiv 2608.15380 (게재처 미확인) | 탐침 기반 분류기가 구독자 건강을 판정해 RELIABLE/BEST_EFFORT 쓰기 경로로 분리. 초록에 히스테리시스와 실시간 속도 제한 언급 | △ (탐침 표본, 자기 전송 기록과 다름) | ? | ○ (초록 언급, 수치 미확인) | 낮음. 단일 홉 pub/sub QoS. 히스테리시스 선행 예시로 인용 가능 | 없음 | 초록 기준, 원문 미확인 |
| A6 | "When Discovery Becomes a Storm: A ROS 2 Discovery Model for Wireless Robotic Networks," Choi et al., 2026, arXiv 2608.02242 | 닫힌 고리 모델로 지연이 신뢰성 타이머를 만료시켜 재전송과 채널 경쟁이 증폭되는 과정을 설명. 모델에서 도출한 응답 인지 정책이 평균 발견 완료 시간을 25.3~39.7% 단축 | △ (응답 지연 피드백) | ○ (공유 채널 서비스 과정 모델) | ? | 낮음. 기준선이 아니라 D 모드 붕괴의 근거 문헌 | `C:\AIMLAB\thesis\raw\When Discovery Becomes a Storm A ROS 2 Discovery Model for Wireless Robotic Networks.md` | 로컬 원문(초록 확인) |
| A7 | DTN 내부 학습 계열. "CARL-DTN," Yesuf et al., 2021, arXiv 2105.00544. "Multi-Layer Perceptron-Based Relay Node Selection for Next-Generation Intelligent Delay-Tolerant Networks," Huang et al., 2025, arXiv 2509.11239 | 실시간 밀도로 복제 수 결정 + Q-learning 중계 선택(CARL-DTN). Spray and Wait 위에 MLP/SVM/RF 중계 적합도 분류(Huang). 둘 다 모드 전환 없음 | ? | △ (밀도) | × | 낮음 | 없음 | 초록 기준, 게재처 미확인 |
| A8 | "Robust and Scalable Routing with Multi-Agent Deep Reinforcement Learning for MANETs" (DeepCQ+), Kaviani et al., 2021, arXiv 2101.03273 (게재처 미확인) | Q-learning 라우팅에 MADRL을 결합. 초록에 결정 변수 서술 없음 | ? | ? | ? | 낮음 | 없음 | 초록 기준, 원문 미확인 |

참고. A군에서 2021년 이후 "종단 간 대 저장·운반·전달 전환"을 직접 다룬 논문은 이 표에 없다. A2는 VANET 밀도 기반 3모드, A3은 학습 전달 전략이다.

### 표 B. 다중 로봇 지도·데이터 공유와 미들웨어

| ID | 논문 (제1저자 et al., 연도, 게재처, DOI/arXiv) | 공유·적응 결정 신호 | i/ii/iii | 기준선 적합성 | 로컬 원문 | 확인 수준 |
|---|---|---|---|---|---|---|
| B1 | "Coordinating a Swarm of Micro-Robots Under Lossy Communication," Abu-Aisheh et al., 2021, NanoCoCoA '21 / ACM SenSys 논문집(19th ACM Conf. on Embedded Networked Sensor Systems), pp. 635-641, DOI 10.1145/3485730.3494040 | 오케스트레이터 기반 Atlas 2.0이 패킷 손실을 고려해 탐색·지도화. 패킷 전달률(PDR)을 낮출수록 완료 시간 증가(PDR 절반이면 약 3배) | ×/×/× | 중간. 과제와 지표(완료 시간 대 PDR)가 가장 유사. 통신 규칙 비교보다 PDR 스윕 설계 참조용 | `C:\AIMLAB\thesis\raw\Coordinating a Swarm of Micro-Robots Under Lossy Communication.md` | 로컬 원문(1~2쪽 확인) |
| B2 | "Enabling Large-scale Heterogeneous Collaboration with Opportunistic Communications" (MOCHA), Cladera et al., 2024, ICRA 2024, pp. 2610-2616, DOI 10.1109/ICRA57147.2024.10611469 (arXiv 2309.15975) | 접촉 시 gossip으로 P2P 전파. COTS 하드웨어 실험, 로봇 수·통신 범위 확장 시뮬레이션 | ×/×/× | 기존 구현 기준선(MOCHA-style) | `C:\AIMLAB\thesis\raw\Enabling Large-scale Heterogeneous Collaboration with Opportunistic Communications.md` | 로컬 원문(초록 확인) |
| B3 | "Real-time Bandwidth-efficient Occupancy Grid Map Synchronization for Multi-Robot Systems," Shi et al., 2024, IROS 2024, pp. 8489-8496, DOI 10.1109/IROS58592.2024.10802281 | 변경 복셀 수가 임계 d를 넘거나 마지막 패킹 후 시간이 t_l을 넘으면 패킹. 힐베르트 곡선 정렬 + 2비트 속성 + zlib. 대역폭을 10배 이상 절감 | ×/×/× (임계 두 개로 패킹 시점만 결정) | 기존 구현 기준선(Shi-C) | `C:\AIMLAB\thesis\raw\Real-time Bandwidth-efficient Occupancy Grid Map Synchronization for Multi-Robot Systems.md` | 로컬 원문(알고리즘 절 확인) |
| B4 | "Multi-Agent Autonomy: Advancements and Challenges in Subterranean Exploration," Ohradzansky et al., 2022, Field Robotics 2:1068-1104, DOI 10.55417/fr.2022035 (arXiv 2110.04390) | MARBLE 시스템. 지도 차분(diff map)을 10 s 간격으로 전송해 전체 지도 반복 전송의 약 1/100 대역폭. UDP 메시 + 토픽 우선순위 | ×/×/× | 기존 구현 기준선(MARBLE-style) | `C:\AIMLAB\thesis\raw\Multi-Agent Autonomy Advancements and Challenges in Subterranean Exploration.md` | 로컬 원문(통신 절 확인) |
| B5 | "Decentralized multi-robot exploration under low-bandwidth communications," Bayer et al., Autonomous Robots 50(1):7 (Crossref 2025, 원문 머리글 2026), DOI 10.1007/s10514-025-10234-3 | 지도 대신 로봇 위치만 공유하고 교차점 분배(Cross-rank) + TSP 웨이포인트 순서로 조정. 지하 환경 5종 + 사족 로봇 3대 실측 | ×/×/× | 낮음. 통신 규칙이 아닌 탐색 조정이며 위치만 공유하는 하한 비교로 참조 가능 | `C:\AIMLAB\thesis\raw\Decentralized multi-robot exploration under low-bandwidth communications.md` | 로컬 원문(초록 확인) |
| B6 | "RF-Modulated Adaptive Communication Improves Multi-Agent Robotic Exploration," Achey et al., 2026, arXiv 2602.12074 (게재처 미확인) | 신호 세기와 페이로드 크기로 전송 위치를 조절(ART). 480회 이상 시뮬레이션에서 완전 랑데부 대비 이동 거리 최대 58%, 탐색 시간 최대 52% 단축(초록) | ×/△/× (신호 세기·페이로드, 이동으로 해결) | 낮음. 전송 위치를 바꾸는 계획 계열이라 통신 규칙 비교와 교락 | `C:\AIMLAB\thesis\raw\RF-Modulated Adaptive Communication Improves Multi-Agent Robotic Exploration.md` | 로컬 원문(초록 확인) |
| B7 | "CHORD: Distributed Data-Sharing via Hybrid ROS 1 and 2 for Multi-Robot Exploration of Large-Scale Complex Environments," Ginting et al., 2021, IEEE RA-L 6(3):5064-5071, DOI 10.1109/LRA.2021.3061393 | ROS 1/ROS 2 혼합 통신 구조, DARPA SubT 현장 검증 | ×/×/× | 낮음(구조 사례) | `C:\AIMLAB\thesis\raw\CHORD Distributed Data-Sharing via Hybrid ROS 1 and 2 for Multi-Robot Exploration of Large-Scale Complex Environments.md` | 로컬 원문(초록 확인) |
| B8 | "Optimizing ROS 2 Communication for Wireless Robotic Systems," Lee et al., 2025, arXiv 2508.11366 (게재처 미확인) | 링크·페이로드 특성에 맞춘 DDS 파라미터 튜닝(IP 단편화, 재전송 타이밍, 버퍼 폭주 해소). XML QoS로 적용 | ×/△/× (링크 특성 입력) | 낮음. DDS-like 기준선의 튜닝 근거로 유용 | `C:\AIMLAB\thesis\raw\Optimizing ROS 2 Communication for Wireless Robotic Systems.md` | 로컬 원문(초록 확인) |
| B9 | "Performance Comparison of ROS2 Middlewares for Multi-robot Mesh Networks in Planetary Exploration," Chovet et al., 2025, J. Intell. Robot. Syst. 111(1), DOI 10.1007/s10846-024-02211-2 (arXiv 2407.03091) | FastRTPS, CycloneDDS, Zenoh를 동적 위상 메시에서 비교. 실측에서 Zenoh가 지연·도달성·CPU에서 우수(초록) | ×/×/× | 낮음~중간. DDS-like 기준선에 Zenoh 변형을 추가할 때 참조 | 없음 | 초록 기준, 원문 미확인 |
| B10 | "Communication-Constrained Multi-Robot Exploration with Intermittent Rendezvous," da Silva et al., 2024, IROS 2024, pp. 3490-3497, DOI 10.1109/IROS58592.2024.10802343 (arXiv 2309.13494) | 잡 샵 스케줄링으로 랑데부 계획을 만들고 접촉 시 지도 교환. 릴레이 기반·기지국 간헐 통신 대비 우수(초록) | ×/×/× | 낮음. 탐색 정책 계열(통신 규칙과 교락). 신규성 경계 서술용 | 없음(2025 MILP 후속은 로컬 `Intermittent Rendezvous Plans with Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration.md`, 카드 있음) | 초록 기준, 원문 미확인 |
| B11 | 협력 SLAM 군. Swarm-SLAM(Lajoie, RA-L 9(1):475-482, 2024, DOI 10.1109/LRA.2023.3333742, arXiv 2301.06230), Kimera-Multi(Tian, T-RO 38(4):2022-2038, 2022, DOI 10.1109/TRO.2021.3137751), D2SLAM(Xu, T-RO 40:3445-3464, 2024, DOI 10.1109/TRO.2024.3422003), DCL-SLAM(Zhong, IEEE Sensors J. 24(4):4786-4797, 2024, DOI 10.1109/JSEN.2023.3345541), CoLRIO(Zhong, ICRA 2024, pp. 3920-3926, DOI 10.1109/ICRA57147.2024.10611672), COVINS-G(Patel, ICRA 2023, pp. 2076-2082, DOI 10.1109/ICRA48891.2023.10160938), DOOR-SLAM(Lajoie, RA-L 5(2):1656-1663, 2020, DOI 10.1109/LRA.2020.2967681) | 루프 클로저·포즈 그래프 등 SLAM 데이터의 희소 선택·분산 최적화. Swarm-SLAM은 예산 제약 후보 선택, D2SLAM은 네트워크 지연·일시 단절에 강건(초록) | ×/×/× | 낮음. 교환 대상이 점유 셀이 아니라 SLAM 중간 산출물이라 직접 기준선 불가. 관련 연구 서술용 | 없음 | 서지 Crossref 확인. 내용은 초록·검색 요약 기준 |
| B12 | "Ultra-Lightweight Collaborative Mapping for Robot Swarms," Niculescu et al., 2024, arXiv 2407.03136. Crossref에 같은 저자 수(4명)의 "Ultra-Lightweight Collaborative SLAM for Robot Swarms," IEEE Access 13:98278-98295, 2025, DOI 10.1109/ACCESS.2025.3574556이 있음(동일 논문 여부 미확인) | 데이터 트래픽 최적화 + 분산 조정 정책. 검색 요약상 토큰 패싱 + ACK + 재시도 상한 + 타임아웃 재획득 | △/×/× (ACK와 재시도) | 낮음~중간. 토큰 패싱 MAC 변형을 비교군으로 둘 수 있음 | 없음 | 초록 기준(토큰·ACK 서술은 검색 요약, 원문 미확인) |
| B13 | "Collaborative Exploration With a Marsupial Ground-Aerial Robot Team Through Task-Driven Map Compression," Zacharia et al., 2025, IEEE RA-L 10(11):11148-11155, DOI 10.1109/LRA.2025.3609040 | 탐색에 필요한 세부만 남기는 과제 기반 지도 압축 | ×/×/× | 낮음 | 없음 | 초록 기준, 원문 미확인 |
| B14 | "Information Correlated Levy Walk Exploration and Distributed Mapping Using a Swarm of Robots," Ramachandran et al., 2020, IEEE T-RO 36(5):1422-1441, DOI 10.1109/TRO.2020.2991612 | 시변 그래프 평균 합의로 점유 격자 지도를 수렴. 제한 대역폭·무작위 링크 실패 전제 | ×/×/× | 낮음. gossip 계열 선행(2020, 지정 범위 바로 밖) | 없음 | 초록·검색 요약 기준 |
| B15 | "Heterogeneous Ground-Air Autonomous Vehicle Networking in Austere Environments: Practical Implementation of a Mesh Network in the DARPA Subterranean Challenge," Biggie and McGuire, 2022, DCOSS 2022, pp. 261-268, DOI 10.1109/DCOSS54816.2022.00051 (arXiv 2203.12832) | 실전 메시 네트워크 구성 사례와 교훈. 라우팅 프로토콜명·공유 데이터는 초록에 없음 | ?/?/? | 낮음 | 없음 | 초록 기준, 원문 미확인 |

### 표 C. 노드별 통신·바이트 예산

| ID | 논문 (제1저자 et al., 연도, 게재처, DOI/arXiv) | 예산 정의와 결정 신호 | 기준 부피 앵커링 | i/ii/iii | 기준선 적합성 | 로컬 원문 | 확인 수준 |
|---|---|---|---|---|---|---|---|
| C1 | "Effective Multi-Agent Communication Under Limited Bandwidth," Yu et al., 2024, IEEE TMC (카드 `C_comm/yu_2024_effective_communication_entropy.md`) | 엔트로피 축소 메시지. 대역폭 한도를 전체 통신 대비 100, 75, 50, 25, 10%로 설정 | △ (전체 통신 대비 비율. 메시지 차원 기준, 궤적 바이트 기준 아님) | ×/×/× | 낮음(MARL 메시지). 신규성 2 경계 서술에서 가장 가까운 선행 | 카드·원문 있음(`thesis/raw`) | 기존 카드(원문 확인) |
| C2 | "Constrained Bandwidth Observation Sharing for Multi-Robot Navigation in Dynamic Environments via Intelligent Knapsack," Chari et al., 2024, arXiv 2409.09975 (게재처 미확인) | 각 쌍 링크의 의사결정 효용 대 대역폭 비용을 0/1 배낭으로 선택. 시스템 전체 누적 대역폭 한도 | × (시스템 전체 한도, 고정 방식은 초록에 없음) | ×/×/× | 중간. 예산 선택 대조군(링크 용량형 한도) | 없음 | 초록 기준, 원문 미확인 |
| C3 | "Reducing Network Load via Message Utility Estimation for Decentralized Multirobot Teams," Rayas Fernandez et al., 2023, arXiv 2304.06873 (게재처 미확인) | 국소 계산 가능한 메시지 효용 지표 + 의사결정 이론으로 유용한 메시지만 전송. 각 로봇이 동료 신념을 따로 유지. 네트워크 부하 42% 감소 | × | ×/×/× | 중간. 동료 지식 추정 기반 선택은 map-diff와 CRDT 계열의 정교화에 해당 | 없음 | 초록 기준, 원문 미확인 |
| C4 | "A Novel Indicator for Quantifying and Minimizing Information Utility Loss of Robot Teams," Zhao et al., 2025, IEEE JSAC 43(9):3118-3133, DOI 10.1109/JSAC.2025.3574584 (arXiv 2506.14237) | 정보 효용 손실(LoIU)로 전송 우선순위와 D2D 자원 할당을 MADDPG로 최적화 | × (노드별 예산 정의는 초록에 없음) | ×/×/× | 낮음(학습 기반, 무선 자원 할당 중심) | 없음 | 초록 기준, 원문 미확인 |
| C5 | "DORA: Divergence-Oriented Data-Relay Algorithm for Partially Connected Robot Teams," Diller et al., 2026, arXiv 2609.36395 (심사 중) | 자기 정보 상태와 동료 지식 추정의 발산(divergence)을 임무 관련성, 발견 참신도, 센서 불확실성, 정보 나이로 점수화해 통신 시점 결정. 시간 기반 스케줄링 대비 임무 대상 해결 지연 최대 74.8% 감소 | × (예산 언급 없음) | ×/×/× (동료 지식 추정 기반) | 중간~높음. MOCHA 그룹 후속. "언제 통신하는가"를 정보 가치로 정한다는 점에서 신규성 2의 대조군 | 없음 | 초록 기준, 원문 미확인 |
| C6 | "AC-DC: Adaptive Communication for Scalable Dynamic Average Consensus in Multi-Robot Ergodic Search," Kee et al., 2026, arXiv 2609.24702 (게재처 미확인) | 로봇 쌍 갱신, 누구와 언제 어떤 상태 일부를 보낼지 국소 입력과 수신 성공 정보로 결정. 기준 대비 통신량 8.7배 감소, 120대에서 페이로드가 이상적 중앙 기준과 거의 같음(19.3 MB 대 19.2 MB) | △ (이상적 중앙 기준 페이로드와 비교는 하나 예산 앵커는 아님) | △/×/? | 낮음. 과제가 합의 기반 탐색이라 다름. 이상 기준 대비 보고 방식은 참고 가능 | 없음 | 초록 기준, 원문 미확인 |
| C7 | "Swarm-SLAM: Sparse Decentralized Collaborative Simultaneous Localization and Mapping Framework for Multi-Robot Systems," Lajoie et al., 2024, IEEE RA-L 9(1):475-482, DOI 10.1109/LRA.2023.3333742 (arXiv 2301.06230) | 예산 제약 아래 후보 로봇 간 루프 클로저를 대수적 연결성 최대화로 선택 | × (예산이 루프 클로저 수) | ×/×/× | 낮음 | 없음 | 초록·검색 요약 기준 |
| C8 | "Where to Fly, What to Send: Communication-Aware Aerial Support for Ground Robots," Suthar et al., 2025, arXiv 2512.06207 (제출 예정 표기) | 정보 가치(VoI)로 무엇을, MILP로 얼마나 보낼지 결정. 전송량 대 항법 비용 절충 분석 | × | ×/×/× | 낮음(공중 로봇 1대 + 지상 로봇 과제) | 없음 | 초록 기준, 원문 미확인 |

## 3. 성능 비교 후보 (추가 기준선, 최대 5건)

우리 과제(16대, 점유 셀 공유, 저속·손실 링크, 목표 커버리지 도달 시간과 생성 바이트)에 메시지 수준 라디오 모델로 구현 가능한 순서로 골랐다. 순위는 신규성 서술에 필요한 대조 가치와 구현 난이도를 함께 고려했다.

1. **Kang and Chung 2020형 하이브리드 폴백 (표 A1).** 이유는 "D 우선, 실패 시 R" 구조를 가진 가장 가까운 하이브리드로, 우리 R/D 규칙의 신호(자기 전송 기록, 부하비)와 래치·체류의 효과를 직접 분리해 보여 줄 수 있기 때문이다. 구현 난이도는 낮음~중간이다. D 모드와 R 모드는 기존 e2e ARQ와 이웃 릴레이 구현을 재사용하고, 전환 규칙만 둘 추가한다. 하나는 "D 시도 K회 연속 실패 시 R 전환"이고 다른 하나는 "고정 타이머 위상 교대"다. 읽어야 할 부분은 프로토콜 절(E-RERR, 가상 소스 선정, Eq. 1의 δ)과 Table 1 파라미터(전환 간격 60 s, RREQ 재전송 20 s와 3회)다. 이 논문의 DTN 쪽은 PRoPHET 전달 가능성 기반이라 우리 R 모드와 다르므로, 구현에서는 R 모드를 우리 릴레이로 대체한 변형을 명시해야 한다. 2020년 논문이라 "최근 5년" 기준에는 경계에 있다.
2. **iKnap, Chari 2024 (표 C2).** 이유는 명시적 누적 대역폭 한도를 둔 배낭 선택이라 신규성 2의 "기준 부피 앵커링 예산"과 "링크 용량형 한도"를 대비시킬 수 있기 때문이다. 구현 난이도는 중간이다. 효용을 셀별 신규 정보량(동료가 모를 확률 x 미탐색 인접도 등)으로 정의하고 greedy 배낭으로 근사하면 된다. 읽어야 할 부분은 문제 정의(효용, 비용, 예산), 알고리즘, ROS 2 창고 실험이다. 노드별이 아닌 시스템 전체 한도라서, 노드별로 나눈 변형을 별도로 정의해야 한다.
3. **DORA, Diller 2026 (표 C5).** 이유는 MOCHA와 같은 그룹이 낸 정보 가치 기반 통신 트리거로, 시간 기반 스케줄링 대비 지연 감소(최대 74.8%, 초록)가 보고되어 최신 비교 대상이 되기 때문이다. 구현 난이도는 중간이다. 동료 지식 추정과 발산 점수 계산이 필요하며, 우리 맵 diff 기반 공유에서 "마지막으로 보낸 상태와 현재 상태의 차이"로 근사할 수 있다. 읽어야 할 부분은 발산 점수 수식(임무 관련성, 참신도, 불확실성, 정보 나이), 통신 트리거 임계값, 통신 모형이다. 현재 심사 중 preprint라 수식 확정 후 구현하는 것이 안전하다.
4. **Zaher et al. 2026 적응형 인과 네트워크 코딩 (표 A4).** 이유는 재전송 기반 전송 대비 코딩 중복이 순서 정체(stall)를 줄이고 지연 요건 충족률을 높인다는 보고(초록, 협력 위치추정과 추월 시나리오)가 있어, 우리 D 모드의 ACK 원장과 되감기를 대체하는 손실 복구 대조군이 되기 때문이다. 손실률 30% 조건에서의 성능은 초록에 없으므로 구현 후 별도로 측정해야 한다. 구현 난이도는 중간~높음이다. 메시지 수준 시뮬레이터에서는 "세대(generation) 단위 코딩 중복률을 관측 손실에 맞춰 조절하고 수신이 충분하면 복원"하는 확률 모형으로 근사할 수 있다. 정확한 구현은 GF 연산이 필요하다. 읽어야 할 부분은 코딩 방식과 중복률 적응 규칙, 피드백 구조, 비교한 전송 방식이다.
5. **Manfredi et al. 2024 학습 기반 적응형 전달 (표 A3).** 이유는 "전환 규칙을 학습으로 대체한" 대조군이라 우리 래치 규칙의 단순성과 무학습 이점을 보여 줄 수 있기 때문이다. 구현 난이도는 높음이다. 학습 파이프라인, 특징 설계, 오프라인 데이터 수집이 필요하다. 대안으로 학습 없이 같은 특징으로 만든 휴리스틱 정책을 "학습 상한 근사"로 두는 방법이 있다. 읽어야 할 부분은 보상 설계, 관계 특징 정의, 학습 데이터 수집 방식, 비교 전략이다.

**예비 후보.** Rayas Fernandez 2023(동료 지식 추정 기반 메시지 효용 선택, 표 C3), Niculescu 2024(토큰 패싱 + ACK + 재시도, 표 B12), Abu-Aisheh 2021(PDR 스윕 설계 참조, 표 B1). 탐색 정책 계열(Silva 2024/2025, IR2, MoRoCo, Achey 2026)은 이동 계획을 바꾸므로 통신 규칙 비교의 기준선으로 쓰면 교락이 생긴다. 별도 "탐색 정책 + 통신 규칙" 상호작용 실험에서 다루는 것이 적절하다.

## 4. 내려받기 요청 목록 (로컬 원문이 없는 가까운 논문, 중요도 순, 12편)

| 순번 | 제목 | 제1저자 | 게재처, 연도 | DOI 또는 arXiv |
|---|---|---|---|---|
| 1 | An Improved Hybrid Routing Protocol Combining MANET and DTN | Kang | Electronics 9(3):439, 2020 | DOI 10.3390/electronics9030439 |
| 2 | Learning an adaptive forwarding strategy for mobile wireless networks: resource usage vs. latency | Manfredi | Machine Learning 113(10):7157-7193, 2024 | DOI 10.1007/s10994-024-06601-3 (arXiv 2207.11386) |
| 3 | Bringing Network Coding into Multi-Robot Systems: Interplay Study for Autonomous Systems over Wireless Communications | Zaher | IROS 2026, pp. 2078-2085 | DOI 10.1109/IROS61738.2026.11776480 (arXiv 2603.17472) |
| 4 | DORA: Divergence-Oriented Data-Relay Algorithm for Partially Connected Robot Teams | Diller | arXiv preprint, 2026 (심사 중) | arXiv 2609.36395 |
| 5 | Constrained Bandwidth Observation Sharing for Multi-Robot Navigation in Dynamic Environments via Intelligent Knapsack | Chari | arXiv preprint, 2024 | arXiv 2409.09975 |
| 6 | Reducing Network Load via Message Utility Estimation for Decentralized Multirobot Teams | Rayas Fernandez | arXiv preprint, 2023 | arXiv 2304.06873 |
| 7 | Adaptive Context-Aware VANET Routing Protocol for Intelligent Transportation Systems | Kazi | Network 5(4):47, 2025 | DOI 10.3390/network5040047 |
| 8 | Communication-Constrained Multi-Robot Exploration with Intermittent Rendezvous | da Silva | IROS 2024, pp. 3490-3497 | DOI 10.1109/IROS58592.2024.10802343 (arXiv 2309.13494) |
| 9 | Swarm-SLAM: Sparse Decentralized Collaborative Simultaneous Localization and Mapping Framework for Multi-Robot Systems | Lajoie | IEEE RA-L 9(1):475-482, 2024 | DOI 10.1109/LRA.2023.3333742 (arXiv 2301.06230) |
| 10 | A Novel Indicator for Quantifying and Minimizing Information Utility Loss of Robot Teams | Zhao | IEEE JSAC 43(9):3118-3133, 2025 | DOI 10.1109/JSAC.2025.3574584 (arXiv 2506.14237) |
| 11 | Adaptive Bridge: A Proxy-Based Decoupling Layer for Mitigating DDS Backpressure in ROS 2 | Puwar | arXiv preprint, 2026 | arXiv 2608.15380 |
| 12 | Performance Comparison of ROS2 Middlewares for Multi-robot Mesh Networks in Planetary Exploration | Chovet | J. Intell. Robot. Syst. 111(1), 2025 | DOI 10.1007/s10846-024-02211-2 (arXiv 2407.03091) |

12편 한도로 제외한 후보는 Niculescu 2024(arXiv 2407.03136), AC-DC 2026(arXiv 2609.24702), Suthar 2025(arXiv 2512.06207), Zacharia 2025(DOI 10.1109/LRA.2025.3609040), Tian 2022 Kimera-Multi, Xu 2024 D2SLAM 등이다. 필요하면 다음 차례에 요청한다.

## 5. 검증 기록

검증일은 2026-12-15이다. 방법은 세 가지다.

- **Crossref 질의.** `https://api.crossref.org/works?query.bibliographic=<제목>&rows=3`를 파이썬 urllib로 순차 호출했다(병렬 호출은 HTTP 429가 나와 순차·1.2 s 간격으로 재시도). 상위 3건의 제목, 저자 수, container-title, 연도, 권(호), 쪽, DOI, 유형을 대조했다. Kang and Chung는 `https://api.crossref.org/works/10.3390/electronics9030439` 직접 조회로도 확인했다.
- **arXiv 초록 페이지.** `https://arxiv.org/abs/<ID>`로 제목, 저자, 제출일, comments를 확인했다.
- **출판사 페이지.** MDPI(Kang and Chung, Kazi)는 본문 페이지를 열어 전환 신호와 평가 설정을 확인했다.

항목별 결과는 다음과 같다.

| 항목 | 검증 결과 |
|---|---|
| Kang 2020 (10.3390/electronics9030439) | Crossref 직접 조회로 제목, 저자(Min Wook Kang, Yun Won Chung), Electronics, 2020, 9(3) 일치. MDPI 본문에서 게재일 2020-03-05와 전환 규칙 확인 |
| Kazi 2025 (10.3390/network5040047) | Crossref에서 Network, 2025, 5(4), p.47 확인. doi.org가 MDPI 페이지로 연결되고 제목과 저자 4명 일치 |
| Manfredi 2024 (10.1007/s10994-024-06601-3) | Crossref에서 Machine Learning 113(10):7157-7193, 2024 확인. arXiv 2207.11386은 v2(2023-03-19) 초록 확인 |
| Zaher 2026 (10.1109/IROS61738.2026.11776480) | Crossref에서 IROS 2026, pp. 2078-2085 확인. arXiv 2603.17472 comments "Accepted to appear at IROS 2026"와 일치 |
| MOCHA (10.1109/ICRA57147.2024.10611469) | Crossref에서 ICRA 2024, pp. 2610-2616, 저자 6명 확인 |
| Abu-Aisheh 2021 (10.1145/3485730.3494040) | Crossref에서 19th ACM SenSys 논문집, pp. 635-641 확인. 로컬 원문 머리글은 NanoCoCoA '21 |
| Shi 2024 (10.1109/IROS58592.2024.10802281) | Crossref에서 IROS 2024, pp. 8489-8496, 저자 7명 확인 |
| Ohradzansky 2022 (10.55417/fr.2022035) | Crossref에서 Field Robotics 2:1068-1104, 2022, 저자 12명 확인 |
| Bayer 2025 (10.1007/s10514-025-10234-3) | Crossref에서 Autonomous Robots 50(1), 2025 확인. 로컬 원문 머리글은 "(2026) 50:7"이라 연도 표기가 다르며, 확정은 게재 페이지 확인 후로 둠 |
| CHORD (10.1109/LRA.2021.3061393) | Crossref에서 RA-L 6(3):5064-5071, 2021 확인 |
| Chovet 2025 (10.1007/s10846-024-02211-2) | Crossref에서 J. Intell. Robot. Syst. 111(1), 2025 확인. arXiv 2407.03091 초록 확인 |
| Silva 2024 (10.1109/IROS58592.2024.10802343) | Crossref에서 IROS 2024, pp. 3490-3497 확인. arXiv 2309.13494 초록 확인 |
| Swarm-SLAM, Kimera-Multi, D2SLAM, DCL-SLAM, CoLRIO, COVINS-G, DOOR-SLAM | 각각 Crossref 상위 결과에서 제목, 연도, 권(호), 쪽, DOI 일치 확인(표 B11 참조). COVINS(ISMAR-Adjunct 2021)는 Crossref 확인만 하고 표에는 COVINS-G를 올림 |
| Zhao 2025 (10.1109/JSAC.2025.3574584) | Crossref에서 IEEE JSAC 43(9):3118-3133, 2025 확인. arXiv 2506.14237 초록 확인 |
| Zacharia 2025 (10.1109/LRA.2025.3609040) | Crossref에서 RA-L 10(11):11148-11155, 2025 확인 |
| Ramachandran 2020 (10.1109/TRO.2020.2991612) | Crossref에서 T-RO 36(5):1422-1441, 2020 확인 |
| Biggie 2022 (10.1109/DCOSS54816.2022.00051) | Crossref에서 DCOSS 2022, pp. 261-268 확인. arXiv 2203.12832 초록 확인 |
| Niculescu | arXiv 2407.03136 초록 확인. Crossref에 제목이 다른 IEEE Access 2025(10.1109/ACCESS.2025.3574556, 저자 4명)가 있으나 동일 논문 여부는 확인하지 못함 |
| arXiv 전용 항목 | Chari(2409.09975), Rayas Fernandez(2304.06873), Suthar(2512.06207), Kee(2609.24702), Diller(2609.36395), Puwar(2608.15380), Kaviani(2101.03273), Yesuf(2105.00544), Huang(2509.11239), Lee(2508.11366), Choi(2608.02242), Achey(2602.12074)는 Crossref 질의에서 일치 게재본을 찾지 못해 arXiv 초록 페이지 기준으로 기록했고 게재처는 "미확인"으로 둠 |

로컬 확인 방법은 `find_paper.py`(제목·키워드·`--fulltext`)와 `read_paper.py --abstract`, 그리고 `thesis/raw` 본문 직접 읽기다. 본문 일부를 직접 읽은 것은 Abu-Aisheh(1~2쪽), Shi(초록·알고리즘 절), MARBLE(통신 절 검색)이고, 나머지 로컬 논문은 초록 수준으로만 확인했다. 따라서 표 B의 로컬 항목도 세부 수치는 원문 재확인이 필요하다.

**미확인 사항.**
- Kang and Chung의 "데이터 ACK 통계·부하비·히스테리시스를 쓰지 않음"은 출판사 웹 본문 요약에서 읽은 내용이며 PDF 전문 대조는 하지 않았다.
- Manfredi 논문이 "선행 연구가 두 전략 사이를 토글하고 전환 불안정을 겪는다"고 서술한다는 내용은 검색 결과 요약에서 얻었고 원문은 확인하지 못했다.
- Swarm-SLAM의 예산 단위와 D2SLAM의 네트워크 지연 강건성 서술은 초록·검색 요약 기준이다.
- Puwar 논문의 히스테리시스 수치, 탐침 방식의 상세는 초록에 없다.
- 모든 arXiv 전용 항목의 수치(42% 부하 감소, 74.8% 지연 감소, 8.7배 통신량 감소 등)는 초록 기준이다.

## 6. 독립 재대조 (2026-12-15, 조사자와 다른 손)

조사 보고의 서지 중 기준선 후보와 가장 가까운 선행 일곱 편을 따로 다시 조회했다. 모두 보고와 일치했다.

| 항목 | 조회 | 결과 |
|---|---|---|
| Kang and Chung 2020 | Crossref `works/10.3390/electronics9030439` | 제목, 저자 Kang·Chung, Electronics 9(3):439, 2020-03-05 일치 |
| Zaher 2026 | Crossref `works/10.1109/IROS61738.2026.11776480` | 제목, 저자 Zaher·Solovey·Cohen, IROS 2026 pp. 2078-2085 일치 |
| Manfredi 2024 | Crossref `works/10.1007/s10994-024-06601-3` | 제목, 저자 4명, Machine Learning 113(10):7157-7193 일치 |
| DORA 2026 | arXiv API `2609.36395` | 제목, 저자 Diller·Cladera·Taylor·Kumar, 2026-09-28 제출 일치 |
| iKnap 2024 | arXiv API `2409.09975` | 제목, 저자 Chari 외 3명, 2024-09-16 제출 일치 |
| Rayas Fernández 2023 | arXiv API `2304.06873` | 제목, 저자 3명, 2023-04-14 제출 일치 |
| Puwar 2026 | arXiv API `2608.15380` | 제목, 저자 2명, 2026-08-15 제출 일치 |

- 위 대조는 서지만 확인한다. 각 논문의 전환 신호, 예산 정의, 수치는 표의 "확인 수준" 그대로이며 원문을 받기 전에는 원고 근거로 쓰지 않는다.
- 이 문서는 S4 사전등록(v1.2)의 2절 경계를 바꾸지 않는다. S4는 조정 1단계 무익 검사에서 멈췄고(`20261215_gen38_tune_a_futility.md`), 이 조사는 다음 사전등록의 선행 연구 경계와 기준선 선정의 입력이다.
