**Paper Summary**

본 논문은 무선 링크의 용량과 손실 특성에 따라 지도 공유 방식을 바꾸는 regime-adaptive hybrid(RAH)를 제안한다. 각 로봇은 링크 속도, 연결 성분의 크기, 채널을 공유하는 로봇 수로 부하를 추정하고, 이웃에게 보유 정보를 전달하는 relay 모드 R과 연결 성분의 모든 로봇에게 직접 관측한 정보를 다중 홉으로 전달하는 direct 모드 D를 선택한다. 두 모드는 수신자가 보유한 셀을 기록하는 공통 ledger를 사용하며, TCP-like 전송 상태를 읽는 window manager가 동시 전송, 큐 진입, 정체된 메시지의 포기와 재선택을 관리한다(Section V, Figs. 2–3, Algorithm 1).

평가는 16대의 로봇, 개발 지도 30개, seed 5개, 두 frontier 정책, 무선 조건 7개를 사용한다. 용량이 제한된 두 조건에서는 비교한 all-pairs 전송 방식보다 95% 탐색까지의 의사결정 횟수인 D95가 13.5–22.3% 감소한다. 반면 30% 손실에서는 retuned TCP-like보다 5.2%, 10 kbit/s에서는 NR+S보다 2.9% 느리며, 저자들이 사전에 정했다고 보고한 종합 성공 기준도 충족하지 못한다(Sections VI–VII, Table II). 따라서 현재 결과는 **특정 합성 환경에서 유용한 성능 절충을 보이는 지도 공유 설계**를 지지하지만, 동적으로 변하는 실제 무선망에서 적응적 전환의 우월성이 검증되었다고 보기는 어렵다.

**Related Work Check**

웹 검색을 직접 수행했다. 핵심 주장인 ① relay/direct 구조의 적응적 선택, ② ledger와 중복 억제, ③ 전송 상태를 활용한 메시지 관리, ④ 통신 제약하 탐색 성능 개선을 각각 검색했으며, 논문에 인용되지 않은 연구도 확인했다. 다음은 확인한 관련 연구와의 대조이다.

| 확인한 연구 | 본 논문과의 관계 및 판단 |
|---|---|
| Fernando Cladera, Zachary Ravichandran, Ian D. Miller, M. Ani Hsieh, C. J. Taylor, Vijay Kumar, **“Enabling Large-scale Heterogeneous Collaboration with Opportunistic Communications”**, ICRA 2024. [논문](https://arxiv.org/abs/2309.15975) | **가장 가까운 시스템 선행 연구 중 하나이며 본문에 인용되어 있다.** MOCHA는 불연속 연결에서 peer-to-peer gossip을 이용하고 실제 통신 장비 실험도 제시한다. 따라서 서버 없는 기회적 정보 전파 자체는 새로운 기여가 아니다. RAH의 차별점은 Section V의 부하 기반 R/D 선택과 전송 상태의 결합에 있어야 한다. |
| Maira Saboia, Lillian Clark, Vivek Thangavelu 외, **“ACHORD: Communication-Aware Multi-Robot Coordination with Intermittent Connectivity”**, IEEE RA-L, 2022. [논문](https://arxiv.org/abs/2206.02245) | **본문에 인용된 가까운 선행 연구이다.** 대역폭 우선순위, 흐름 제어, 하위 네트워크 상태를 상위 의사결정에 제공하는 설계를 이미 다룬다. 그러므로 cross-layer 접근 일반을 새로움으로 삼을 수는 없고, RAH의 구체적인 admission·stall·재선택 규칙이 제공하는 추가 효과를 입증해야 한다. |
| Paulo Sérgio Almeida, Ali Shoker, Carlos Baquero, **“Delta state replicated data types”**, JPDC, 2018. [출판 논문](https://www.sciencedirect.com/science/article/abs/pii/S0743731517302332) | **본문에 인용되어 있다.** 작은 증분 상태와 anti-entropy를 이용한 복제 상태의 수렴은 기존 연구 영역이다. Section V의 공통 ledger는 유용한 구현 요소이지만, 증분 공유나 중복 억제 자체의 최초 제안은 아니다. |
| João Leitão, José Pereira, Luís Rodrigues, **“Epidemic Broadcast Trees”**, SRDS, 2007. [저자 기관 자료](https://repositorio.ulisboa.pt/entities/publication/b77d5921-8e77-4a97-86db-2bc41a30eb53/full) | **참고문헌에 없는 관련 연구이다.** 낮은 전송 비용의 tree 전달과 장애 복구용 gossip을 결합한다. RAH의 로봇별 부하 기반 R/D 전환과 동일하지는 않지만, 전달 구조를 결합해 비용과 신뢰성을 절충한다는 일반적 아이디어의 선행성을 보여 준다. |
| Liuyu Shi, Longji Yin, Fanze Kong, Yunfan Ren, Fangcheng Zhu, Benxu Tang, Fu Zhang, **“Real-time Bandwidth-efficient Occupancy Grid Map Synchronization for Multi-Robot Systems”**, IROS, 2024. [저자 기관의 출판 기록·초록](https://researchportal.hkust.edu.hk/en/publications/real-time-bandwidth-efficient-occupancy-grid-map-synchronization-/) | **누락된 직접 관련 연구이다.** 점유격자 데이터 구조와 Hilbert 순서를 이용해 통신량을 줄이는 지도 동기화를 다룬다. 전달 구조 선택과는 구별되지만, CAP의 compact encoding만을 기준으로 남은 통신 병목을 논하는 Sections IV–VI에는 중요한 비교 대상이다. 공식 초록과 서지는 확인했으며, 세부 구현을 동일 조건에서 비교한 결과는 확인하지 못했다. |
| Jan Bayer, Jan Faigl, **“Decentralized multi-robot exploration under low-bandwidth communications”**, Autonomous Robots, 2026 권호·2025 온라인 공개. [논문](https://link.springer.com/article/10.1007/s10514-025-10234-3) | **본문에 인용된 최근 연구이다.** 지도 공유가 어려운 대역폭에서 적은 정보로 탐색을 조정하는 방법을 비교한다. RAH와 전달할 정보 및 정책이 다르므로 단순한 전송 계층 대체재는 아니지만, “어떤 정보를 공유해야 탐색에 유리한가”라는 시스템 수준의 강한 대안이다. |
| Lorin Achey, Breanne Crockett, Christoffer Heckman, Bradley Hayes, **“RF-Modulated Adaptive Communication Improves Multi-Agent Robotic Exploration”**, arXiv, 2026. [원문](https://arxiv.org/html/2602.12074v1) | **누락된 최근 인접 연구이다.** 신호 세기와 payload 크기에 따라 전송 위치를 선택한다. 통신 조건에 적응한다는 문제의식은 겹치지만, 이동 계획을 조정하는 연구이므로 RAH의 지도 전달 구조 선택을 직접 선취했다고 판단할 근거는 없다. |
| Ben Rossano, Jaein Lim, Jonathan P. How, **“Communication-Constrained Multi-Robot Exploration With Adaptive Communication Windows”**, arXiv, 2026. [원문](https://arxiv.org/html/2609.12502v1) | **누락된 최근 인접 연구이다.** MACE는 통신을 위해 이동할 가치가 있는지를 평가한다. 이 연구의 communication window는 RAH의 전송 중 메시지 수를 제한하는 window와 다른 개념이다. 최신 관련 연구로 논의할 가치는 있으나, 동일 알고리즘으로 취급해서는 안 된다. |

메시지 포기와 전송 의미론도 확인했다. R. Stewart, M. Ramalho, Q. Xie, M. Tuexen, P. Conrad의 **“Stream Control Transmission Protocol (SCTP) Partial Reliability Extension”**, RFC 3758, 2004는 제한된 시간 이후 메시지 전송을 포기하는 서비스를 이미 정의한다. RAH는 해당 셀을 다시 pending 상태로 돌린다는 차이가 있으므로 전체 기법이 동일하지는 않지만, 메시지 포기 자체는 새로운 원리가 아니다. [RFC 3758](https://www.rfc-editor.org/rfc/rfc3758.html)

또한 W. Eddy 편집의 **“Transmission Control Protocol (TCP)”**, RFC 9293, 2022는 순서가 보장되는 byte stream을 정의하고, J. Iyengar와 M. Thomson 편집의 **“QUIC: A UDP-Based Multiplexed and Secure Transport”**, RFC 9000, 2021은 다중 stream과 stream 취소 기능을 정의한다. 이 차이는 RAH window manager의 실제 구현 가능성과 직접 관련된다. [RFC 9293](https://www.rfc-editor.org/rfc/rfc9293.html), [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.html)

**새로움 판단:** 검색한 문헌에서 RAH의 구체적인 결합 전체와 동일한 방법은 확인하지 못했다. Section II가 구성요소의 선행성을 인정하고 기여를 “적응적 결합”으로 한정한 것은 적절하다. 다만 그러한 결합의 추가 가치를 보여 주려면 동일한 전송·인코딩·ledger를 사용하는 고정 R/D 대조군과, MOCHA 또는 ACHORD의 관련 전달·흐름 제어 기능을 반영한 비교가 우선 필요하다. 위 최근 연구들은 서로 다른 문제 설정을 사용하므로 하나의 공통 SOTA 순위를 확인할 수 없으며, 모두를 동일한 조건의 필수 대조군으로 요구하는 것도 적절하지 않다.

**Strengths**

1. **통신 성능을 탐색 과제의 결과와 연결한다.** 전송률이나 메시지 지연만 측정하지 않고, 전달된 지도가 이후 목표 선택을 바꾸는 폐루프에서 D95를 평가한다. 무선 시스템 설계가 로봇 팀의 작업 효율에 미치는 영향을 다룬다는 점에서 TMC에 적합한 문제이다. **근거: Section III, Eqs. (1)–(2), Sections VI–VII.**

2. **용량 제한 조건의 개선은 비교적 일관된 근거를 갖는다.** 10 kbit/s와 sub-GHz에서 네 all-pairs 대조군 대비 개선이 나타나고, pooled 신뢰구간도 모두 1보다 작다. 정책별 결과도 같은 방향이므로 특정 한 정책이나 단일 seed의 사례만으로 주장한 결과는 아니다. **근거: Table II, Table S10.**

3. **비교 실험과 통계 분석을 체계적으로 설계했다.** 동일 지도·seed·초기 배치를 대응시키고, 지도 단위로 seed와 정책을 집계한 뒤 지도 유형 내 bootstrap을 수행한다. 별도의 학습 지도에서 공통 선택 절차로 전송 파라미터를 조정한 점도 기본값만 사용한 비교보다 낫다. **근거: Section VI, Tables S3, S13.**

4. **불리한 결과와 모델의 한계를 숨기지 않는다.** 종합 성공 기준의 실패, 손실 조건에서 TCP-like에 뒤지는 결과, sub-GHz에서 window manager가 오히려 성능을 낮추는 결과, 실측으로 보정하지 않은 링크 모델을 명시한다. 이러한 투명성은 결과의 해석 범위를 판단하는 데 도움이 된다. **근거: Sections VII–VIII, Fig. 6, Tables S1, S11–S12.**

5. **프로토콜 구조와 실행 흐름이 비교적 명확하다.** 모드별 pending 목록과 공통 ledger를 구분하고, 전환 이전의 outstanding 메시지도 정산하도록 설계했다. 실제 스택 재생 실험도 제한적이나마 순수 시뮬레이션 밖에서 전달 패턴의 영향을 확인하려는 시도이다. **근거: Section V, Fig. 3, Algorithm 1, Section S7, Table S7.**

**Weaknesses**

1. **[Major] 적응적 전환 자체의 효과가 충분히 분리되지 않았다.**  
   RAH는 10 kbit/s에서 시간의 96.8%, sub-GHz에서 100%를 R 모드로 보내며, 나머지 조건에서는 D 모드를 사용한다. 전환 횟수도 10 kbit/s에서 팀 전체 에피소드당 2.8회이고 다른 여섯 조건은 표시 정밀도에서 0.0회이다. 이는 조건별 초기 모드 선택의 유용성을 보여 주지만, 임무 중 환경 변화에 대응하는 전환·hysteresis의 효과를 강하게 검증하지는 않는다. NR/NR+S는 전송 방식과 일부 시간 설정이 달라 동일 조건의 고정 모드 대조군이 아니며, RAH w/o window도 전환을 유지한다. **근거: Sections V–VII-C, Fig. 6(b), Tables S3, S11, S15.** 동일한 구성에서 R 고정, D 고정, 초기 선택 후 고정, 전체 RAH를 비교하고, 한 에피소드 안에서 대역폭·손실이 바뀌는 실험이 필요하다.

2. **[Major] 혼합 모드에서 정보가 계속 전파되는 조건이 불명확하다.**  
   Section V는 서로 다른 모드가 공존해도 수신 처리가 같으므로 안전하다고 설명한다. 그러나 R은 이웃에게만 전달하고 D는 직접 관측한 셀만 전송한다. 따라서 A–B–C 경로에서 A가 R, B가 D이고 그 구성이 유지된다면, A가 관측해 B에 보낸 셀을 B가 C에 다시 전달하지 않는 상황이 가능하다. 이는 기술된 규칙에서 도출한 **조건부 추론**이며, 보고된 실험에서 실제로 발생했는지는 확인하지 못했다. 수신 형식의 호환성과 정보 전파의 지속성은 별개이므로, 혼합 모드·분할 후 재연결에서 전달 보장 범위를 명시하고 최소 반례 실험을 제시해야 한다. **근거: Section V의 Relay mode, Direct mode, Shared ledger; Algorithm 1.**

3. **[Major] window manager의 핵심 이득이 실제 전송 스택에서 검증되지 않았다.**  
   RAH는 손실된 메시지와 무관하게 후속 메시지를 확인하고, 이미 제출된 메시지를 선택적으로 포기할 수 있다고 가정한다. 그런데 TCP-like 모델은 byte-order delivery를 생략한다. 실제 단일 TCP stream에 그대로 적용하면 이러한 독립적인 메시지 진행을 보장할 수 없으므로, 어떤 API와 연결·stream 구성을 사용하는지 설명이 필요하다. **근거: Section V의 Window manager, Section VI의 Compared arms, Section S3; [RFC 9293](https://www.rfc-editor.org/rfc/rfc9293.html).**  
   Section S7은 RAH 전체가 아닌 CAP와 NR의 궤적을 open-loop로 재생하며, 모든 로봇의 트래픽을 하나의 링크에 모은다. 10 kbit/s 직접 보정도 없고 TCP/MQTT의 손실 조건 실험도 없다. 따라서 이 결과는 실제 RAH의 전환·취소·재선택 및 D95 개선을 검증하지 않는다. **근거: Section S7, Table S7.** 메시지별 QUIC stream 등의 구현과 실제 스택을 사용하는 폐루프 검증이 필요하다.

4. **[Major] 개발 지도의 반복 사용으로 독립적인 일반화 근거가 부족하다.**  
   Section IV의 진단이 설계를 유도했고, Section VII도 같은 개발 지도 30개를 사용하며 seed 0 역시 포함한다. 파라미터 튜닝용 지도는 분리되어 있지만, 설계 선택에 사용하지 않은 최종 평가까지 확보된 것은 아니다. 사전 판정 기준은 결과 해석의 재량을 줄여 주지만 이 문제를 해소하지는 않는다. 봉인된 test 지도를 열지 않았다는 점을 정직하게 밝힌 것은 좋으나, 최종 일반화 평가를 미래 과제로 남긴 상태이다. **근거: Sections IV, VI, VIII–IX; Tables S3, S6, S9–S10.** 새로운 지도에서의 고정 설정 평가와 팀 크기 변화 검증이 필요하다.

5. **[Major] ‘로컬 부하 추정’의 정보 획득 비용과 일반성이 검증되지 않았다.**  
   위치·목표·경로·고장 정보가 연결 성분 내에서 즉시 공유되고, 연결 성분 구성도 이용 가능하다고 가정한다. 따라서 “own links only”라는 표현과 달리 전체 절차는 추가적인 공유 상태에 의존한다. 작은 메시지라도 저속·다중 홉·분할 상황에서 획득 지연과 비용이 사라지는 것은 아니다. 또한 Eq. (3)은 고정 메시지 크기와 이웃 링크 속도의 중앙값을 사용하므로 실제 셀 생성률, 경로 길이, 원격 병목을 직접 반영하지 않으며, 임계값은 평가 대상 일곱 profile의 부하 간격을 근거로 정해졌다. **근거: Section III의 Information structure, Section V의 Local load ratio와 Mode switch, Fig. 2, Table I.** 상태 추정의 오차·지연, 제어 트래픽, 연속적인 속도 변화와 이질적인 링크에 대한 민감도 평가가 필요하다.

6. **[Major] 가까운 시스템 대조군과 구성요소를 맞춘 비교가 부족하다.**  
   주 비교는 simulator 내부의 CAP, 전송 모델 세 개, 자체 relay 변형 두 개로 구성된다. Section V에 따르면 D 모드는 CAP와 달리 폐기된 셀을 유지하고, 중복을 억제하며, backlog를 단일 프레임 메시지로 나눈다. 따라서 성능 차이를 전달 구조 선택만으로 귀속할 수 없다. MOCHA·ACHORD와의 비교는 문헌표 수준이고, 앞서 확인한 Shi 등의 점유격자 동기화 연구도 빠져 있다. **근거: Sections II, V–VI, Tables S8, S15; 위 Related Work Check의 해당 문헌.** 최소한 내용 선택·재전송 지속성·메시지 크기를 맞춘 대조군과 가까운 기존 공유 방식 하나를 같은 탐색 정책 아래 비교해야 한다.

7. **[Minor] 탐색 진척, 지도 공유의 완전성, 통신 비용을 구별해 해석해야 한다.**  
   D95는 팀 전체가 보유한 자유 셀의 합집합을 사용하므로 모든 로봇이 충분한 지도를 공유했음을 뜻하지 않는다. 실제로 sub-GHz의 25번째 결정에서 RAH의 최소 지식 비율은 0.114로, CAP의 0.325와 window 제거 변형의 0.294보다 낮다. 또한 office Wi-Fi 5 GHz에서는 CAP 대비 application bytes가 1.27배이다. 이는 D95 개선을 부정하지 않지만, 빠른 탐색을 지도 동기화나 통신량 감소와 동일시해서는 안 됨을 보여 준다. **근거: Eq. (1), Sections VII-B–C, Tables S11–S12.** 고유 셀 전달률, 미전송 backlog, 고정 시점의 지식 분포, 실제 송신 bytes와 airtime을 함께 보고하면 해석이 명확해진다.

8. **[Minor] 일부 기술 서술과 재현 정보가 서로 맞지 않는다.**  
   Section S3와 본문 Section VI는 DDS heartbeat 응답 지연을 생략한다고 설명하지만 Table S2에는 NACK response delay가 0.2 s로 제시된다. 어떤 타이머를 실제 모델링했는지 구별해야 한다. Section VIII의 TCP-like 설명은 segment별 재전송으로 읽히지만 Section S3는 baseline이 whole message 단위로 동작한다고 설명한다. 소스 공개가 확인되지 않는 상태에서는 이런 차이가 독립 구현에 직접 영향을 준다. **근거: Section VI, Section VIII, Section S3, Table S2.**

**Comments, Suggestions, and Typos**

1. **검증 우선순위를 명확히 할 것을 권한다.** 먼저 동일 구성의 고정 R/D 대조군과 혼합 모드 전달 실험으로 핵심 기여를 확인하고, 그다음 실제 스택을 사용하는 폐루프 평가와 미사용 지도 평가를 수행하는 것이 효과적이다. 새로운 기능을 계속 추가하기보다 현재 Section V의 설계가 어떤 조건에서 성립하는지 먼저 확정해야 한다.

2. **성공 기준의 실패를 초록에서도 짧게 알릴 필요가 있다.** Section VII는 superiority 10/12, no-slowdown 99/126, byte 조건 13/14 충족과 종합 실패를 명확히 보고한다. 초록의 “최선 대비 최대 5.2%”는 별도의 기술 통계이므로, 이를 사전 성공 기준을 대체하는 검증 결과로 읽지 않도록 해야 한다. 동시에 no-slowdown 실패 중에는 약 1% 이하 차이도 포함되므로, 실패 횟수와 실질적인 성능 저하 크기를 함께 설명하는 것이 공정하다(Sections VI–VII, Table II).

3. **‘가장 빠른 arm’의 비교 집합을 명시해야 한다.** Table S12의 최선 기준은 window 제거 변형을 제외한 일곱 방법이다. 그러나 sub-GHz에서는 그 변형의 D95가 64.7로 전체 RAH의 67.9보다 작다. “전체 비교 방법 중 최선”으로 오해되지 않도록 초록·Section VII-A·결론의 표현을 통일하기 바란다(Tables S11–S12).

4. **window 제거 실험을 구성요소별로 보완하기 바란다.** 현재 제거 실험은 동시 전송 수, gates, stall cap과 triangle suppression의 hold time까지 바꾼다. 따라서 15.5%를 전체 묶음의 효과로 표현하는 것은 가능하지만, 개별 원인의 기여는 분리되지 않는다. 또한 Table S13에서 TCP-like의 선택 설정은 D95 score가 가장 낮은 설정과 다르므로, byte 절충으로 선택된 설정뿐 아니라 최소 D95 설정에 대한 민감도도 제시하면 비교가 강해진다(Section VII-C, Tables S3, S13).

5. **Algorithm 1의 상태 갱신을 보완해야 한다.** 완료·소진·포기된 메시지를 outstanding 집합에서 제거하는 단계와, 수신 셀을 relay pending 목록에 반영하는 절차를 명시하기 바란다. 본문의 설명으로 의도를 추정할 수 있지만 의사코드만으로는 충분하지 않다(Section V, Algorithm 1).

6. **작은 차이를 읽을 수 있는 수치 정밀도가 필요하다.** Table II의 1.000 및 Table S11의 0.0 s는 실제 동일성이나 무지연을 의미하지 않는다. 해당 값은 유효 자릿수를 늘리거나, 작은 지연은 ms로 표시하는 편이 좋다. 본문 마지막 페이지의 저자 약력과 사진 자리표시자도 최종 제출 전에 정리해야 한다(Table II, Table S11, 본문 p. 12).

**Overall Assessment**

**2 / 5 — Resubmit next cycle. TMC 관점에서는 대폭 수정 후 재심을 권고한다.**

용량 제한 조건에서의 일관된 개선, 지도 단위 대응 분석, 불리한 결과까지 공개한 점은 분명한 장점이다. 그러나 핵심 새로움인 적응적 전환의 독립적 효과와 혼합 모드의 전달 특성이 충분히 검증되지 않았고, window manager의 실제 전송 의미론 및 미사용 환경에 대한 근거도 부족하다. 따라서 현재 자료는 유망한 설계와 개발 환경의 실험 결과를 뒷받침하지만, TMC 게재를 지지할 수준의 시스템 검증에는 이르지 못한다.

점수는 동일 구성의 고정 모드 대비 이득, 혼합 모드 전달 문제의 해소, 실제 스택 폐루프 및 독립 지도에서의 재현이 확인되면 올라갈 수 있다. 반대로 이러한 비교에서 이득이 사라지거나 정상적인 혼합 모드에서도 정보 전파가 지속적으로 막힌다면 설계 자체의 수정이 필요하다.

**Limitations and Societal Impact**

저자들은 합성 링크, 개발 지도, 두 규칙 기반 정책, 16대의 고정 팀 크기라는 한계를 명시한다. 이는 적절하지만, 즉시 공유되는 coordination 정보와 단조롭게 증가하는 셀 지식에 의존하는 범위도 더 분명히 해야 한다. 관측값 수정, 동적 장애물, 위치 오차, 지도 정합 오차가 있는 시스템에 그대로 적용 가능한지는 확인하지 못했다(Sections III, V, VIII).

재난 대응이나 통신이 불안정한 시설 탐색에 도움이 될 가능성은 있다. 다만 실제 안전성·에너지 절감·현장 작업 효율을 검증한 결과는 없으며, 실내 지도와 로봇 위치의 기밀성, 잘못된 지도·summary 메시지의 영향을 다루는 논의도 보완할 필요가 있다(Sections I, III, V, VIII).

**Reproducibility**

**2 / 5 — Would be hard pressed to reproduce.**

Algorithm 1, 링크 파라미터, window 설정, tuning 후보, 지도 수와 seed, bootstrap 절차를 상세히 제공한 점은 유용하다(Section VI, Tables S1–S5, S13–S15). 그러나 지도 원본이나 생성기, 정확한 코드 revision에 접근할 링크, 원시 episode 결과, 실행 환경과 재생 harness가 확인되지 않았고, 센서·이동·초기 배치의 완전한 설정도 부족하다. “Gen.3.7”이라는 revision 표기만으로 동일 결과를 재현하기는 어렵다(Section S4).

또한 사전등록 또는 frozen plan의 공개 기록을 확인할 링크가 없어 그 시점과 내용을 독립적으로 검증하지 못했다. 현재 평가는 제공된 논문과 보충자료의 재현 가능성에 한정된다.

**Datasets**

**1 / 5 — No usable datasets submitted.**

지도 유형과 예시 이미지, 집계 결과는 제공되지만, 재사용 가능한 지도 파일·생성기·episode 단위 결과의 공개 링크는 확인하지 못했다(Fig. 4, Tables S3, S10–S13). 데이터의 외부 공개 여부와 접근 가능성은 확인하지 못했으며, 제출 자료 기준으로 평가한다.

**Software**

**1 / 5 — No usable software released.**

프로토콜 의사코드와 주요 설정은 제시되어 있으나, RAH 구현, simulator, 실제 스택 재생 도구의 공개 저장소나 배포 링크는 확인하지 못했다(Algorithm 1, Sections S4, S7). 따라서 소프트웨어의 접근 가능성·실행 가능성·라이선스는 확인하지 못했으며, 현재 제출 자료로는 사용 가능한 공개 소프트웨어에 해당하는 점수를 부여하기 어렵다.