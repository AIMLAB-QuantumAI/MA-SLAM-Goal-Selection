# L1 공백 재조사: 손실·저속 무선 다중 로봇 탐사의 지도 공유 규약

작성일: 2026-12-01. 조사자: 연구 문헌 조사자(반증 우선 방침). 산출 위치: `outputs/gen3/p1_protocol_20261201/followup_20261201/`. 저장소와 원고 파일은 수정하지 않았다.

## 0. 조사 범위와 한계

- 로컬: `archive/scripts/find_paper.py`를 25회 가까이 돌렸다(키워드와 `--fulltext`). `gossip`, `anti-entropy`, `Zenoh`, `CycloneDDS`, `Fast DDS`, `delta-state`, `CRDT`는 로컬 원문에서 0건이었고, `MQTT`는 Hermes, ACHORD 등 3편, `store-and-forward`는 2편뿐이었다. 로컬 신규 확인 대상은 Rossano 외 2026(MACE), PRoID, Swarm Relays, MoRoCo, 간헐 랑데부 MILP 등이다.
- 외부: 웹 검색 약 30회. 후보 약 33건의 PDF를 내려받아 PyMuPDF로 텍스트를 뽑았다. 그중 핵심 15편 안팎은 해당 절을 쪽 번호와 함께 정독했고, 나머지는 초록과 키워드 검색(grep) 수준이다(각 행에 읽은 수준을 적었다). 쪽 번호는 모두 **PDF 쪽 번호**이며 인쇄 쪽 번호와 다를 수 있다.
- 서지 존재는 Crossref DOI 조회(`https://api.crossref.org/works/<DOI>`)와 arXiv API로 확인했다. 단 Crossref가 429를 자주 반환해 일부는 지연을 두고 재조회했다.
- 한계: 웹 검색 도구가 미국 한정이고 Google Scholar를 쓰지 못했다. IEEE Xplore, HAL, DBLP 일부는 봇 차단(HTTP 418, Anubis)으로 열리지 않았다. 따라서 아래 "없음"은 모두 "확인한 범위에서 찾지 못함"이다.
- 이전 조사(`closest_prior_work.md`)에서 전문 열람한 10편(ACHORD, CSIRO, RACER, Hermes, Swarm-SLAM, Gao, MEF-Explore, Ma, Jamwal, Lee)은 이번에 전부 다시 읽지 않았다. 이번에 다시 확인한 것은 ACHORD(로컬 원문 pp. 3~4)뿐이며 나머지는 이전 기록을 재사용했고 표에 그렇게 표시했다.

## 1. 결론 한 문단

공백은 있으나 이전 조사가 암시한 것보다 훨씬 좁다. **개별 메커니즘은 모두 선행 연구가 있다.** 특히 DARPA SubT 현장 시스템 두 편이 우리 설계의 상당 부분을 이미 갖고 있다. Team MARBLE(Ohradzansky 외, Field Robotics 2022)은 증분 지도 차이(diffmap)에 시퀀스 번호를 달고, 1초마다 자신이 아는 이웃 데이터의 요약을 브로드캐스트하며, 수신 측이 저장분과 비교해 누락된 diff만 요청하고, 지나가는 로봇이 저장 후 중계(hop)하며, 토픽 우선순위를 가진 자체 UDP 메시 전송층으로 TCP 기반 ROS 전송을 대체했다. MOCHA(Cladera 외, ICRA 2024)는 6바이트 헤더 목록을 교환해 최신 메시지만 우선순위 순으로 당겨 오는 가십 동기화이며 로봇별 저장소로 저장 후 전달을 한다. ACHORD(Saboia 외, RA-L 2022)는 3단 분류, 토큰 버킷, 선택 재전송 ARQ를 갖는다. 이웃별 확인(ack map)에 기반한 delta 전송과 전체 상태로의 후퇴는 일반 분산 시스템에서 δ-CRDT(Almeida 외, JPDC 2018)가 이미 정식화했다. **그러나 확인한 범위에서 다음 네 가지를 한 연구가 동시에 충족한 사례는 찾지 못했다.** (i) 손실과 저속 링크에 대한 하나의 모델 아래서, (ii) 이웃 중계, 중복 억제, 크기 상한과 우선순위, 홉별 복구를 제거 실험으로 분해하고, (iii) TCP형과 DDS형 같은 산업 표준 신뢰 전송 기준선을 같은 링크 조건에서 비교하며, (iv) 지표가 탐사 진행 속도(커버리지 도달 시간 등)인 연구. 산업 표준 전송의 정량 비교는 링크 수준(지연, 처리율)에 머물고(Lee 2025, Zhang 2024, Chovet 2025), 탐사·지도 공유 지표와 결합한 연구는 없었다. 현장 시스템(MARBLE, CHORD/ACHORD, CSIRO, CTU-CRAS-NORLAB)은 TCP나 ROS 1 전송, 기본 DDS의 문제를 정성적으로 보고하고 대체물을 만들었으나 대조 실험은 싣지 않았다. 이는 우리 동기의 근거로 인용할 수 있다. **따라서 안전한 신규성 범위는 "프로토콜의 발명"이 아니라 "동일 링크 사다리에서의 통제된 비교와 분해(ablation) 및 탐사 속도 지표 평가"이며, 'first', 'no prior work' 류의 표현은 MARBLE과 MOCHA 때문에 위험하다.** 현재 원고 97행의 겹침 목록에는 MARBLE, MOCHA, δ-CRDT, Atlas 2.0, Bayer & Faigl이 빠져 있다.

## 2. 근접 연구 표

축 정의. **a**: 이웃 단위 전송과 받은 것 중계. **b**: 이웃이 아는 것 생략(중복 억제) 또는 요약 교환. **c**: 한 번 전송량 상한과 우선순위(둘 다 있으면 O, 하나면 부분). **d**: 산업 표준 전송(TCP, MQTT, DDS, Zenoh, QUIC)을 같은 조건에서 정량 비교. **e**: 탐사 진행 속도 지표(커버리지 도달 시간 등). 읽은 수준은 전문, 관련 절 정독, 초록만, 2차 서술(검색 결과 요약이나 타 논문의 서술) 중 하나다. 서지 키는 `L1_refs.bib`(이번 신규)와 기존 `ref_new.bib`를 함께 쓴다.

### 2.1 핵심 근접 연구 12편

| # | 서지 (키) | 읽은 수준 | a 이웃 중계 | b 억제·요약 | c 상한+우선순위 | d 표준 비교 | e 탐사 속도 | 우리와 다른 점 |
|---|---|---|---|---|---|---|---|---|
| 1 | Ohradzansky 외, Multi-Agent Autonomy: Advancements and Challenges in Subterranean Exploration, Field Robotics 2(2022) 1068-1104 (`ohradzansky2022multiagent`) | 관련 절 정독(Sec. 3, 7, 8, 9.3, 9.6) | O(현장): 로봇과 기지국이 모든 diffmap을 송수신하고 지나가는 로봇이 저장 후 중계(PDF p. 8, p. 32 "store messages and relay ... hop") | O: 1초마다 자신이 아는 이웃 데이터 요약을 전 에이전트에 브로드캐스트, 수신 측이 저장분과 비교해 누락 diff만 요청(p. 24). diff마다 시퀀스 번호로 최신성 판정(p. 8) | 부분: 토픽 우선순위는 있음(artifact, 텔레메트리 > 지도 diff, pp. 22~23, 32). 한 번 전송량 상한은 명시 없음(diff는 약 10 s마다 평균 10 kB, p. 8) | 정성만: multimaster_fkie의 TCPROS가 수 MB 지도 전송 중 1 kB 미만 artifact 보고를 지연시켜(p. 22) 자체 UDP 메시(`udp_mesh`)로 교체. 정량 비교는 전체 지도 대비 diff 대역폭 약 1/100뿐(p. 28) | X: 평가는 SubT 실전 서술이고 탐사 속도 비교가 아님 | 이웃별 확인·되감기, 이웃이 아는 칸 단위 억제, 400칸 상한이 없다. 손실률 사다리와 제거 실험, TCP형·DDS형 기준선과의 동일 조건 비교가 없다. **가장 위협적.** |
| 2 | Cladera 외, Enabling Large-scale Heterogeneous Collaboration with Opportunistic Communications (MOCHA), ICRA 2024, pp. 2610-2616 (`cladera2024mocha`) | 전문(7쪽, 2단 추출 순서 일부 뒤섞임을 감안해 핵심 절 확인) | 부분: 로봇별 키-값 저장소로 A→B→C 저장 후 전달 구조(p. 3). 단 현장 실험은 Rajant 메시 기능을 끄고 1홉만 사용(p. 5) | O: 6 B 헤더 목록(로봇 ID, 토픽 ID, 시각)을 교환해 로컬에 없는 최신 헤더만 요청(p. 3) | 부분: 사전 정의 우선순위 순으로 요청, 페이로드 스로틀과 LZ4 압축(p. 3). 한 번에 보낼 양의 상한은 명시 없음 | 정성만: DDS reliable QoS는 짧은 단절에만 적합하고 재접속 때 혼잡이 생긴다고 서술(p. 2). 정량 비교 없음 | 부분: 목표 발견 수와 목표까지 평균 시간(Sec. IV-C, p. 6). 커버리지 도달 시간이 아님 | 이웃별 확인·되감기와 억제가 아닌 헤더 비교 기반 풀(pull) 방식이다. 시뮬레이션 링크는 바이트당 지수분포 지연과 단일 송신자 경합 모델이며 손실 모델이 없다(p. 6). **매우 위협적.** |
| 3 | Saboia 외, ACHORD, IEEE RA-L 2022 (`saboia2022achord`) | 전문(이전 W3) + 이번에 로컬 원문 pp. 3~4 재확인 | X | X: 큐 크기 bookkeeping만(p. 2) | O: 3단 분류(Key, Mission-critical, Time-sensitive)와 토큰 버킷 속도 제한(pp. 3~4). 수신 ACK와 선택 반복 ARQ(p. 4). 버퍼 상하한 300/200 KB는 이전 기록(Sec. IV-C) | 정성만: FastRTPS는 재연결 뒤 일부 메시지만 재전송하기 어렵다고 서술(p. 4). 정량 비교는 CHORD 대비 분류 전후 | X: 단절 시간, 투하 무전기 수 등 시스템 지표 | 기지국 복귀형 버퍼 관리이며 이웃 중계와 요약 교환이 없다. 지도 칸 단위 억제가 없다. |
| 4 | Ginting 외, CHORD, IEEE RA-L 6(3) 2021, 5064-5071 (`ginting2021chord`) | 초록 + NeBula(Agha 외, arXiv:2103.11470, `agha2021nebula`) Sec. 10(pp. 38~39)의 2차 서술. **CHORD 원문 미확인** | X | X | 부분: ROS 2 QoS 2종, 이력 전송이 필요한 토픽을 높은 우선순위로 신뢰 전달(NeBula p. 39) | 정성만: ROS 1 단독은 범위 밖 로봇이 데이터를 쌓았다가 복귀 때 망을 범람시켰고 ROS 2 전환 후 개선(NeBula p. 39) | X | 원문을 못 읽어 a~e는 2차 서술 기준이다. 우리 동기(단절 후 버퍼 범람)를 뒷받침하는 현장 보고. |
| 5 | Hudson 외, Team CSIRO Data61 (Mule), Field Robotics 2022 (`hudson2022csiro`) | 전문(이전 W3). 이번에 재열람 안 함 | 부분: 메시 위 P2P | O: 보유 목록 manifest 브로드캐스트 후 누락분 pull(Sec. 4.3, 이전 기록) | 부분: volatile와 persistent 2종 QoS. 크기 상한 없음 | 정성만: 상용 게이트웨이와 rosbridge가 단절 시 유물을 잃어 폐기(이전 기록) | X | 요약 교환은 있으나 홉별 확인·되감기, 칸 단위 억제, 상한이 없다. |
| 6 | Zhou 외, RACER, IEEE T-RO 2023 (`zhou2023racer`) | 전문(이전 W3) | 부분: UDP 브로드캐스트와 장부 기반 재전송·중계 | O: 보유 청크 장부 주기 브로드캐스트(Sec. VII-A) | X | X: TCP 핸드셰이크 회피 서술만 | O: 탐사 시간(통신 반경 원판 절단 모델) | 손실·저속·큐 모델이 없다. 복구가 홉별 ACK가 아니라 주기적 장부 방송이다. |
| 7 | Meier 외, Coordinating Multiple Robots During Exploration Under Communication With Limited Bandwidth, ECMR 2005 pp. 26-31, 및 Cooperative Exploration With Multiple Robots Using Low Bandwidth Communication, Informationsfusion in der Mess- und Sensortechnik 2006, pp. 145-157 (`meier2005coordinating`, `meier2006cooperative`) | 2006은 전문 7쪽, 2005는 6쪽 초록과 본문 일부. 게재지 정보는 PDF에 없어 2차 서지 레코드 기준 | X: 모든 로봇이 브로드캐스트, 링크는 "unlimited range and reliable" 가정(2006 초록) | 부분: 지도 폴리곤 근사의 변화분만 증분 전송(2006 Sec. 3) | 부분: 대역폭 제약 하에서 무엇을 보낼지 선택. 우선순위 없음 | X | O: 탐사 시간 대 네트워크 대역폭(2006 Sec. 5.1, Fig. 6) | 손실과 중계가 없고 신뢰 링크 전제다. 지도 표현(폴리곤)이 다르다. 대역폭 대 탐사 시간 관계를 가장 일찍 보인 고전. |
| 8 | Bayer, Faigl, Decentralized multi-robot exploration under low-bandwidth communications, Autonomous Robots 50(1) 2025/26, art. 7 (`bayer2025decentralized`) | 관련 절 정독(Sec. 5~6, Table 2, Table 7 부분) | X: 위치만 공유 | X | 부분: 지도 공유(약 23.5 kB/s)를 피하고 위치만 약 12+1 B 단위로 방송, 웨이포인트 약 66 B/s(pp. 9~10) | X | O: 탐사 시간, 이동 거리, 커버리지. 실기 3대 사족보행, 평균 패킷 손실 약 75%(p. 19, Table 7) | **대안 전략**이다. 지도를 안 보내는 방식이므로 "왜 지도를 공유하나"라는 반론의 근거가 된다. 우리는 지도 공유 효율을 다룬다. |
| 9 | Abu-Aisheh 외, Coordinating a Swarm of Micro-Robots Under Lossy Communication (Atlas 2.0), ACM SenSys 2021, pp. 635-641 (`abuaisheh2021coordinating`) | **초록 수준(2차 서술)**. HAL 봇 차단으로 원문 열람 실패 | 미확인 | 미확인 | 미확인 | X(초록상 해당 없음으로 추정) | O: PDR이 절반이 되면 매핑 완료 시간이 대략 3배가 된다고 요약됨(Semantic Scholar 요약, 문구는 원문 대조 필요) | 손실을 탐사 알고리즘에 직접 반영하는 점이 가깝다. 구조를 확인 못 해 위협도 판정 불가. 원문 확보 우선순위 1. |
| 10 | Almeida, Shoker, Baquero, Delta state replicated data types, J. Parallel Distrib. Comput. 111(2018) 162-173 (`almeida2018delta`) | 관련 절 정독(Sec. 4~5, Algorithm 2) | O(일반): 이웃 단위 delta-interval 전송 | O: 이웃별 ack map A_i(j) 이후 구간만 전송, 구간이 부족하면 전체 상태로 후퇴(Algorithm 2, p. 12) | X | X | X: 로봇이 아니라 일반 복제 자료형 | **우리의 이웃별 확인과 되감기의 이론적 선례.** 점유 격자의 단조 병합, 크기 상한, 근접 우선순위는 다룬 바 없다. TMC 심사자가 "anti-entropy 아니냐"고 물을 가능성이 높다. |
| 11 | Jamwal 외, Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation, arXiv:2609.22726 (`jamwal2026decentralized`) | 전문(이전 W3) | O: 계획의 멀티홉 중계 | 부분: 출처별 최신 1건 유지 | X | X | O: T90, T95 | 지도가 아니라 계획을 중계하고 손실과 대역폭을 모델링하지 않는다. |
| 12 | Zhao 외, Don't Fire Together: Desynchronised Communication Scheduling for Bandwidth-Limited Multi-Robot Exploration, Sensors 26(15) 2026, 4778 (`zhao2026dont`) | 관련 절 정독(p. 11, p. 18) | X: 브로드캐스트 | 부분: 방송마다 지도 delta를 싣는다(p. 11). 억제 없음 | 부분: 방송률 예산(우선순위 아님) | X: ROS 2 실기 4대 WiFi는 타이밍 검증용 | O: 이동 거리, 겹침 비율, 목표 커버리지 도달 단계(p. 11). 손실은 독립 소거 0~30%만이고 재전송과 경합은 미모형(p. 18) | 방송 위상 조정으로 신선도의 최대값(peak staleness)을 줄이는 접근이다. "지도 신선도가 탐사 효율을 좌우한다"는 우리 동기의 근거로 쓸 수 있다. |

### 2.2 축별 부분 해당과 배경 15편

| # | 서지 (키) | 읽은 수준 | 해당 축과 근거 | 우리와 다른 점 |
|---|---|---|---|---|
| 13 | Ge 외, Hermes, IEEE TMC 2025 (`ge2025streamlining`) | 전문(이전 W3) | c=O: 실시간 대역폭 연동 크기 상한 식과 우선순위 큐. d=정성(MQTT QoS 2 고정, 비교 아님). e=X(ATE) | 서버 업로드 구조이고 무손실 MQTT 전제. TMC 투고처 적합성 근거로 인용. |
| 14 | Lajoie, Beltrame, Swarm-SLAM, IEEE RA-L 9(1) 2024 (`lajoie2024swarmslam`) | 전문(이전 W3) | c=O: 스텝당 고정 예산 B로 루프 클로저 후보 우선화. 나머지 X | SLAM 정확도 지표. 손실·중계 없음. |
| 15 | Lee 외, Optimizing ROS 2 Communication for Wireless Robotic Systems, arXiv:2508.11366 (`lee2025optimizing`) | 전문(이전 W3) | d=O(링크 수준): 5 GHz 802.11ac 단일 홉에서 PER 1%와 20%, 20 s 단절 하에 Fast DDS 기본 UDP, LARGE DATA(TCP), XML 최적화를 비교(Table II). a~c, e=X | 지도 공유와 탐사가 없다. 우리 DDS형 기준선의 현실성 근거. |
| 16 | Chovet 외, Performance Comparison of ROS2 Middlewares for Multi-robot Mesh Networks in Planetary Exploration, J. Intell. Robot. Syst. 111(2025) art. 18 (`chovet2025performance`) | 관련 절 정독(초록, 서론, 결과 요약) | d=O(링크 수준): 실제 동적 메시에서 FastRTPS, CycloneDDS, Zenoh의 지연, 도달성, CPU를 비교. 지도 공유와 탐사 지표 없음 | Zenoh를 기준선으로 추가할 근거. 손실 주입 실험이 아니라 실환경 측정(p. 18). |
| 17 | Zhang 외, Comparison of Middlewares in Edge-to-Edge and Edge-to-Cloud Communication for Distributed ROS 2 Systems, J. Intell. Robot. Syst. 110(2024) art. 162 (`zhang2024comparison`) | 초록 + 일부 | d=O(링크 수준): CycloneDDS, Zenoh, MQTT를 Ethernet, Wi-Fi, 4G에서 지연과 처리율로 비교, TurtleBot 4 드리프트 | 다중 로봇 지도 공유가 아니다. 단일 호스트 쌍 평가. |
| 18 | Biggie, McGuire, Heterogeneous Ground-Air Autonomous Vehicle Networking in Austere Environments, DCOSS 2022, pp. 261-268 (`biggie2022heterogeneous`) | 관련 절 정독 | c=O: 토픽별 우선순위와 differential map(Fig. 10, p. 7). a=부분: 메시 브로드캐스트 flood(p. 6). d=정성: ROS TCP 의존의 한계 서술(pp. 2~3) | MARBLE의 네트워킹 단독 보고. 정량 비교 없음. |
| 19 | Rouček 외, System for Multi-Robotic Exploration of Underground Environments CTU-CRAS-NORLAB, Field Robotics 2(2022) 1779-1818 (`roucek2022system`) | 관련 절 grep과 정독(p. 16) | c=부분: nimbro_network 다중 마스터로 한정 대역폭 링크로 보낼 데이터를 명시, UDP 사용(p. 16). b=부분: 기지국과 로봇 간 RocksDB 복제. 로봇 간 P2P 동기화는 향후 과제로 서술(p. 16) | 기지국 스타 구조. 이웃 중계 없음. |
| 20 | Tranzatto 외, Team CERBERUS Wins the DARPA Subterranean Challenge: Technical Overview and Lessons Learned, arXiv:2207.04914 (2022) (`tranzatto2022team`; 기존 `tranzatto2022cerberus`는 Science Robotics 논문으로 다른 문서) | 관련 절 grep(pp. 23, 30) | c=부분: Nimbro 다중 마스터, essential과 non-essential 토픽 구분. ROS 2 QoS는 ROS 1과 혼합이 번거로워 채택 안 함 | 기지국 중심 스타. 로봇 간 지도 공유 구조가 아니다. |
| 21 | Ramachandran, Kakish, Berman, Information correlated Lévy walk exploration, IEEE T-RO 36(5) 2020, 1422-1441 (`ramachandran2020information`) | 초록과 서론, 방법 일부 | a=O: 이웃 방송 후 평균 합의로 모든 로봇 지도가 수렴함을 증명. b, c, d=X | 손실·대역폭·프로토콜이 없고 합의 이론 중심이다. |
| 22 | Li 외, Decentralized Heterogeneous Multi-Robot Collaborative Exploration for Indoor and Outdoor 3D Environments, arXiv:2604.23693 (`li2026decentralized`) | 관련 절 정독(Sec. IV-D) | b=부분: 시간 창 안에 갱신된 supervoxel과 간선만 증분 전송, 창 길이는 통신 대역폭으로 결정(p. 7). c=부분 | 손실 모델과 전송 비교가 없다. 이종 로봇 3D 과제. |
| 23 | Rossano, Lim, How, MACE, arXiv:2609.12502 (`rossano2026communication`) | 초록과 서론(로컬 원문) | a~d=X. e=O: 통신 창 계획으로 탐사 시간 최대 23% 단축 | 이동 계획 수준에서 통신 비용을 다룬다. 전송 규약과 직교하는 접근. |
| 24 | Marcotte 외, Optimizing multi-robot communication under bandwidth constraints, Auton. Robots 44(1) 2020, 43-55 (`marcotte2020optimizing`) | 초록과 서론 | c=부분: 대역폭 제약 하에서 메시지에 담을 관측 선택(전방 시뮬레이션과 밴딧) | 항법 과제이고 지도 delta·중계·손실이 없다. |
| 25 | Shi 외, Real-time Bandwidth-efficient Occupancy Grid Map Synchronization for Multi-Robot Systems, IROS 2024, pp. 8489-8496 (`shi2024realtime`) | **초록 수준(2차 서술)**. IEEE 열람 불가 | b, c=부분: 지도 구조화와 Hilbert 곡선 정렬로 압축해 평균·최대 대역폭을 10배 이상 절감(요약). 나머지 미확인 | 압축 기반이라 억제·상한과 직교할 가능성. 원문 확보 우선순위 1. |
| 26 | Xu 외, D2SLAM, IEEE T-RO 40(2024) 3445-3464 (`xu2024d2slam`) | 관련 절 grep(pp. 5, 6, 15~18) | c=부분: 통신량을 줄이는 near와 far 모드, 키프레임 방송 조절. 지연 50 ms 모사(p. 15), 손실 모델 없음 | SLAM 상태 추정이고 탐사 속도 지표가 없다. |
| 27 | Schmuck, Chli, CCM-SLAM, J. Field Robot. 36(4) 2019, 763-781 (`schmuck2019ccm`) | **2차 서술**(검색 요약) | 대역폭과 지연·메시지 손실을 고려한 통신 전략을 서술한다는 요약. 중앙 서버형 | 서버 구조라 범위 밖. 원문 미열람. |

### 2.3 이번에 찾았으나 표에서 제외한 것

- UDON(arXiv:2509.12702, 신경 암시 지도 병합, 패킷 손실 고려), Calzolari 외(arXiv:2412.20075, 2412.20049, 학습 기반 통신 행동), Chari 외(iKnap, arXiv:2409.09975)는 초록만 훑었고 우리 축과 직접 겹치지 않아 제외했다.
- COVINS, Explorer 팀(CMU-OSU) 문서는 중앙 서버형 SLAM 또는 통신 비중이 작아 정독하지 않았다(미검토).
- 2026 다중 로봇 탐사 논문 중 MEF-Explore, Gao 외 2022, Ma 외 2026은 이전 W3 표를 따른다.

## 3. 가장 위협적인 연구 5편의 상세 대조

### 3.1 Team MARBLE (Ohradzansky 외, Field Robotics 2022)

- **무엇을 하나.** OctoMap에서 일정 주기로 변화분(diffmap)을 만들고 diff마다 시퀀스 번호를 삽입한다. diff는 순서가 어긋나 도착해도 되며 값이 다르면 최신 시퀀스를 채택한다(PDF p. 8). 각 로봇의 multi-agent 노드는 자신이 아는 이웃 정보를 작은 메시지로 만들어 1초마다 모든 에이전트에 브로드캐스트하고, 원격 에이전트는 자기 저장분과 비교해 필요하면 누락 diff를 요청한다(p. 24). 이 구조 덕에 어떤 로봇도 다른 로봇의 데이터를 기지국으로 결국 전달할 수 있다고 서술한다(p. 24). 현장에서는 로봇이 메시지를 저장했다가 중계해 artifact 보고가 기지국에 도달한 사례를 적었다(p. 32). 전송층은 UDP 위 신뢰 전달, 파편화, 토픽 우선순위를 갖는 `udp_mesh`다. TCPROS가 큰 지도 전송 중에 작은 artifact 보고를 막았기 때문이라고 설명한다(pp. 22~23).
- **겹치는 축.** a(저장 후 중계), b(요약과 누락분 요청, 시퀀스), c(우선순위), d의 동기(TCP형 전송의 우선순위 부재).
- **다른 점.** 이웃별 ack와 전송 커서 되감기는 없다(요청과 응답 방식). 이웃이 아는 칸 단위의 억제는 diff 단위 비교로 갈음된다. 400칸 같은 묶음 상한은 명시가 없고 diff 크기는 시간 주기로 정해진다. 우선순위는 데이터 종류 간이지 "이웃 근처 칸 우선" 같은 지도 내부 우선순위가 아니다. 정량 평가는 전체 지도 대비 diff 대역폭(약 1/100, p. 28)뿐이고, 손실률별 탐사 속도, 제거 실험, 표준 전송 대조는 없다.
- **예상 반론과 대응.** "MARBLE이 이미 한 것 아니냐"에는 "메커니즘 선례는 인정하고, 어느 요소가 손실 하에서 탐사 속도에 얼마나 기여하는지를 같은 사다리에서 분해한다"로 답한다.

### 3.2 MOCHA (Cladera 외, ICRA 2024)

- **무엇을 하나.** 모든 메시지는 6 B 헤더(로봇 ID, 토픽 ID, 시각)를 키로 가진 로봇별 인메모리 DB에 저장된다. 클라이언트가 서버의 헤더 목록을 받아 자기 목록과 비교하고 새 것만 우선순위 순으로 요청하며, 성공한 전송만 커밋한다(pp. 3~4). 로봇별로 따로 저장하므로 저장 후 전달이 가능하고 A→B→C 사슬에서 C가 B를 통해 A의 정보를 받는 경합도 다룬다(p. 3). ZeroMQ 요청/응답을 쓰며 단기 단절은 소켓이 복구하고 장기 단절은 처음부터 다시 한다(p. 3). 실험은 5대 현장과 최대 UGV 10대 시뮬레이션이다.
- **겹치는 축.** a(구조상), b(헤더 비교), c(우선순위 순 요청).
- **다른 점.** 1홉 접촉 시점의 동기화 프로토콜이라 이웃별 전송 커서나 ack가 없다. 평가 지표가 목표 발견 수와 목표까지 시간이고(p. 6) 커버리지 속도가 아니다. 링크 모델에 패킷 손실이 없고 지수분포 지연과 단일 송신자 경합만 있다(p. 6). DDS 비판은 정성적이다(p. 2).
- **예상 반론과 대응.** "가십이 같은 효과를 낸다"는 반론에는 헤더 풀(pull) 방식을 기준선으로 구현해 비교하는 것이 가장 강한 답이다(5절).

### 3.3 ACHORD (Saboia 외, RA-L 2022)

- **무엇을 하나.** 데이터를 Key, Mission-critical, Time-sensitive 3단으로 분류하고 응용 계층 `Data Reporter`가 토픽별 버퍼, 수신 ACK, 순서 재정렬을 맡는다. 전송 계층은 UDP 위 선택 반복 ARQ와 토큰 버킷 속도 제한을 둔다(pp. 3~4). 버퍼가 300 KB를 넘으면 로봇이 물리적으로 복귀한다(이전 기록, Sec. IV-C).
- **겹치는 축.** c(분류, 속도 제한), 재전송 설계, d의 동기(DDS 재연결 한계, p. 4).
- **다른 점.** 기지국 중심이라 이웃 중계, 요약 교환, 중복 억제가 없다. 지표가 탐사 속도가 아니라 네트워크 운용 지표다. 점유 격자 변화분의 단조 병합 성질을 이용하지 않는다.
- **예상 반론과 대응.** "토큰 버킷과 ARQ로 같은 효과"라는 반론에는 ACHORD형 큐를 기준선으로 구현해 같은 사다리에서 비교한다.

### 3.4 δ-CRDT anti-entropy (Almeida 외, JPDC 2018)

- **무엇을 하나.** 각 노드가 이웃별 ack 맵 A_i를 유지하고, 마지막으로 확인된 인덱스 이후의 delta-interval만 보낸다. 이웃이 오래 소식이 없어 구간 보관이 안 되면 전체 상태를 보낸다(Algorithm 2, p. 12). 신뢰할 수 없는 채널 위에서 작은 증분 메시지로 수렴한다는 것이 핵심 주장이다(초록).
- **겹치는 축.** a(이웃 단위), b(확인 후 delta만).
- **다른 점.** 일반 자료형이라 점유 격자의 단조 병합(미지 → 자유/점유), 크기 상한, 이웃 근처 칸 우선순위, 삼각 억제가 없다. 무선 링크 손실과 큐 지연, 탐사 지표가 없다.
- **예상 반론과 대응.** TMC 심사자에게 가장 자연스러운 반론이다. 원고에 "되감기는 δ-CRDT의 ack 맵과 같은 원리이며 이 논문의 기여는 점유 지도 delta에 대한 상한·우선순위·억제와 평가"라고 선제적으로 쓰는 편이 안전하다.

### 3.5 Bayer & Faigl (Autonomous Robots 2025/26)와 Atlas 2.0 (SenSys 2021)

- **무엇을 하나.** Bayer & Faigl은 지도를 보내는 방식이 저대역폭에서 비현실적이라고 보고 위치만 공유하는 Cross-rank로 탐사 시간과 대역폭의 균형을 맞춘다. 지도 공유 방식은 평균 23.5 kB/s가 필요하다고 계산한다(p. 9). 실기에서 평균 패킷 손실이 약 75%여도 동작한다(p. 19). Atlas 2.0은 패킷 손실을 직접 반영한 탐사 알고리즘이며 PDR이 절반이 되면 완료 시간이 대략 3배가 된다고 요약된다(초록 수준).
- **겹치는 축.** e(탐사 시간 대 대역폭·손실)와 동기. a~d는 해당 없음 또는 미확인.
- **다른 점.** 지도 공유 자체를 피하거나(Cross-rank) 구조를 확인하지 못했다(Atlas 2.0).
- **예상 반론과 대응.** "위치만 보내면 되지 않느냐"에는 위치 전용 기준선(5절)을 추가해 지도 공유가 이기는 조건과 지는 조건을 함께 보이는 것이 좋다. 한계를 숨기지 않고 우위 조건과 경계를 제시하는 구성이 맞다.

## 4. 신규성 서술을 안전하게 고쳐 쓰는 문장 제안

현재 원고 97행("Within the literature checked for this paper, the proposed protocol overlaps ...")은 겹침 목록에 MARBLE, MOCHA, δ-CRDT를 넣지 않았고 마지막 문장이 "was not found among the sources checked"로 이미 완곡하다. 아래 제안은 그 문장을 대체하거나 보강하는 후보다. 연구실 규칙(4.2절)에 따라 'novel', 'first', 'significantly'를 쓰지 않았다. 인용 키는 `L1_refs.bib`와 기존 키다.

**제안 1 (겹침 목록 보강).**
> Field-deployed systems already combine subsets of the mechanisms studied here: incremental map differences with summary-based requests and store-and-forward relaying~\cite{ohradzansky2022multiagent}, header-based gossip with priority-ordered pulls~\cite{cladera2024mocha}, and token-bucket flow control with selective-repeat retransmission~\cite{saboia2022achord}. Per-neighbor acknowledgment of delta intervals follows the anti-entropy principle of delta-state replicated data types~\cite{almeida2018delta}. This paper does not claim any of these mechanisms individually.

**제안 2 (공백 서술, 범위를 좁힘).**
> Within the sources reviewed for this paper, no study evaluates neighbor-level relaying, known-cell suppression, bounded prioritized batching, and hop-level recovery for occupancy-map deltas together under one lossy, low-rate multi-hop link model, against TCP-style and DDS-style transport baselines, with time to coverage as the metric. Transport comparisons in the reviewed literature remain at the link level~\cite{lee2025optimizing,zhang2024comparison,chovet2025performance}, and field reports describe the limits of TCP-based and default DDS transports qualitatively~\cite{ohradzansky2022multiagent,saboia2022achord,hudson2022csiro}.

**제안 3 (기여 문장).**
> The contribution of this paper lies in a controlled comparison and a decomposition of the slowdown across a common link ladder, not in the invention of an individual mechanism.

**피할 표현.** "the first", "to the best of our knowledge, no prior work", "novel protocol", "unique", "outperforms all existing". 'Within the sources reviewed'처럼 검토 범위를 문장에 남기는 형태가 안전하다. 또 요약 교환을 "exploratory extension"으로 제외한다고 쓴 현행 문장은, MARBLE과 MOCHA가 요약 교환을 핵심 메커니즘으로 쓴다는 점을 인용해 "제외 이유와 비교 결과"를 함께 밝히면 반론을 줄일 수 있다.

## 5. 추가 구현 후보 기준선

| 순위 | 기준선 | 근거 | 구현 난이도 | 비고 |
|---|---|---|---|---|
| 1 | 헤더 풀(MOCHA형): 6 B 헤더 목록 교환, 새 것만 우선순위 순 요청, 이웃 1홉 저장 후 전달 | `cladera2024mocha` pp. 3~4 | 보통 | 우리 이웃 단위 중계와 가장 직접 비교된다. 지도 청크(영역, 시각)를 "메시지"로 대응시키는 설계가 필요하다. |
| 2 | diffmap + 요약 방송 + 요청(MARBLE형): 시퀀스 번호 diff, 1 s 요약 브로드캐스트, 누락 요청, 데이터 종류별 우선순위 | `ohradzansky2022multiagent` pp. 8, 24 | 보통 | 억제와 되감기가 요약 방송으로 대체되는 구조라 제거 실험의 대조군으로 좋다. |
| 3 | 토큰 버킷 + 선택 반복 ARQ + 3단 큐(ACHORD형) | `saboia2022achord` pp. 3~4 | 보통 | 토큰 버킷은 쉽고, 3단 분류는 "지도 delta를 Key로 고정"하는 단순화가 가능하다. |
| 4 | 위치 전용 방송(Cross-rank형) 또는 무통신 | `bayer2025decentralized` | 쉬움~보통 | "지도를 안 보내는 편이 낫지 않은가"라는 반론에 대한 답. 우위·열위 조건을 같이 보인다. |
| 5 | δ-CRDT 방식 anti-entropy: 이웃별 ack 맵, delta-interval, 실패 시 전체 후퇴 | `almeida2018delta` Algorithm 2 | 쉬움 | 현 설계에서 상한, 우선순위, 억제를 끈 변형과 거의 같아 제거 실험의 앵커로 쓴다. |
| 6 | Zenoh 실스택 재생: 이미 QUIC, TCP+MQTT, DDS 재생이 있다면 Zenoh를 추가 | `chovet2025performance`, `zhang2024comparison`(Zenoh가 Wi-Fi와 메시에서 유리하다고 보고) | 보통 | 심사자가 "ROS 2 대안으로 Zenoh를 왜 빼느냐"고 묻기 쉽다. |
| 7 | 에피데믹/플러딩(TTL 포함)과 Trickle 변형 | `vahdat2000epidemic`, `rfc6206` (기존 bib) | 쉬움 | 중복 억제의 효과를 보이는 하한 기준. |
| 8 | DTN 수탁 전송(RFC 9171)형 | `rfc9171`, `rfc4838` (기존 bib) | 어려움 | 가치 대비 비용이 크다. 우선순위 낮음. |

권장 최소 추가 세트는 1, 2, 4, 5번이다. 1과 2는 현장 시스템에서 비롯한 가장 강한 반론을 직접 막고, 4번은 대안 전략을 다루며, 5번은 구현 비용이 낮다.

## 6. 이전 조사 대비 달라진 점

- 이전 근접 연구 10편 비교에는 MARBLE과 MOCHA가 없었다. 두 편이 가장 위협적이며 "요약 교환은 우리와 다르다"는 논거를 약하게 한다.
- 이전 결론 "손실 30%급 저속 다중 홉에서 운용한 사례가 없다"는 이번 조사에서도 유지된다. 다만 Atlas 2.0(손실 하 탐사 시간)은 구조를 확인하지 못해 확정할 수 없다.
- 이전 결론 중 "산업 전송 규약을 손실 무선에서 직접 비교한 것은 Lee 2025뿐"은 이번에 Zhang 2024와 Chovet 2025가 추가되어 "링크 수준 비교는 세 편"으로 고쳐야 한다. 세 편 모두 지도 공유와 탐사 지표는 없다.
