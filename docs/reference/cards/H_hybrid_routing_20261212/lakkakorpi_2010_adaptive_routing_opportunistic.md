# Adaptive Routing in Mobile Opportunistic Networks
## 서지
- 저자: Jani Lakkakorpi (Aalto University, Comnet), Mikko Pitkänen (Helsinki Institute of Physics), Jörg Ott (Aalto University, Comnet) (p.1)
- 제목: Adaptive Routing in Mobile Opportunistic Networks (p.1)
- venue(학술지·학회 전체 이름): Proceedings of the 13th ACM International Conference on Modeling, Analysis, and Simulation of Wireless and Mobile Systems (MSWiM '10), Bodrum, Turkey. 원문 p.1 머리글에는 약칭 "MSWiM’10"과 개최 정보(2010년 10월, Bodrum, Turkey)만 있고, 전체 이름은 Crossref 기록(2026-12-12 조회)으로 확인했다.
- 연도 / 권(호) / 쪽 / 월: 2010 / 해당 없음(학회 논문집) / 101-109 (Crossref) / 10월 (p.1)
- DOI 또는 arXiv ID: 10.1145/1868521.1868539 (Crossref). 원문 PDF에는 DOI 줄이 없다.
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Adaptive Routing in Mobile Opportunistic Networks.md (본문 전체 읽음). PDF(C:\AIMLAB\archive\papers\Adaptive Routing in Mobile Opportunistic Networks.pdf)는 열지 않았고 추출 텍스트를 기준으로 했다.
- 원문 형태: 학회 게재본. 근거는 p.1 하단의 "Copyright 2010 ACM 978-1-4503-0274-6/10/10 ...$10.00." 고지와 학회 이용 허가 문구이며, Crossref의 쪽 범위 101-109가 9쪽 분량과 맞는다.

## 문제 정의
MANET 라우팅(AODV)은 송신 노드에서 목적지까지 end-to-end 경로가 있어야 하며, 경로가 없으면 전송을 미룬다. 저자들은 노드가 매우 희박하거나 이동성이 높으면 이 조건을 만족하기 어렵다고 본다 (p.1). DTN 구조는 중간 노드가 메시지를 저장했다가 기회가 생길 때 전달하므로 경로가 순간적으로 없어도 전달할 수 있다 (p.1). 그러나 다중 복사 기반 DTN은 노드 밀도가 높으면 혼잡과 재전송을 낳는다 (p.1, p.7). 저자들은 노드 밀도, 메시지 크기, 목적지까지의 경로 길이에 따라 AODV(TCP)와 DTN(bundle protocol) 가운데 하나를 고르는 문제를 다룬다 (p.1).

## 해결 방법과 핵심 아이디어
제안 방식은 송신 노드가 전송할 때마다 AODV 또는 DTN을 고르는 응용 계층 결정이다. 중간 노드는 순수 DTN 또는 순수 AODV 기능만 지원하면 된다 (p.5). 알고리즘 1은 다음 순서다 (p.7).
1. 목적지로 probe 패킷을 보낸다. 이 probe는 AODV와 end-to-end 전송으로 보낸다 (p.7, 각주 2).
2. probe 응답 시간이 임계값 Tp보다 작으면 홉 수 k, 평균 이웃 수 n, 평균 링크 수명 Tl을 얻고 R = bw/k * n/nref를 계산한다. 이어서 파일 크기/R > Tl이면 DTN으로, 아니면 end-to-end로 보낸다 (p.7).
3. probe 응답이 없으면 DTN으로 보낸다 (p.7).

핵심 직관은 메시지가 크거나 노드가 빠르게 움직이면 경로 수명이 짧아지므로 DTN이 유리하다는 것이다 (p.6). 설정값은 bw = 5 Mbps, 기준 밀도 상수 8.5이다 (p.6). 원문 본문은 이 상수를 dref로, 알고리즘은 nref로 적는다. DTN 모드에서는 epidemic 또는 16 복사 binary spray and wait를 쓰며, DTN을 고르면 네트워크 안에서 DTN 방식을 하나로 통일한다 (p.3).

## 성능 기여
ns-2 기반 시뮬레이션이다. 802.11g 모델(dei80211mr, SINR 기반 PER)을 쓰고 MAC 혼잡을 모델링했다 (p.3-4). 무작위 경유점(RWP) 시나리오에서 40 또는 80개 노드, 최대 속도 2.5 또는 20 m/s, 영역 10 m 정사각형부터 2000 m 정사각형까지를 썼다 (p.3). 실제 궤적으로 샌프란시스코 택시 116대 궤적(5700 m x 6600 m, 3600 s)을 썼다 (p.7). 합성 궤적으로 ONE 시뮬레이터의 헬싱키 도심 116개 노드 시나리오를 썼다 (p.7). 메시지 크기는 10 kB, 100 kB, 500 kB이다 (p.3).

결과 요지는 다음과 같다. 저밀도에서 DTN과 bundle protocol은 AODV와 TCP보다 종단 지연이 짧고 전달률이 높다 (p.1). 고밀도에서는 AODV가 가장 낮은 지연을 보인다 (p.5, p.7). 매우 희박한 RWP에서 AODV 전달률은 60% 아래로 떨어진다 (p.4). 적응형 방식은 가장 밀도가 높은 경우를 제외하고 전체적으로 가장 좋은 결과를 보인다 (p.7). 실제 궤적에서 AODV는 메시지의 1%에만 쓰였다 (p.7). 합성 헬싱키 시나리오에서는 AODV가 약 5%의 메시지에 쓰였고 버퍼 점유, 전달률, 지연이 개선되었다 (p.7). 그림 3에서 11의 정확한 수치는 추출 텍스트에서 확인되지 않아 본 카드에 옮기지 않았다.

## 한계 및 후속 연구 과제
- probe는 응답이 있는 경로에서도 메시지 지연에 RTT 한 번을 더한다 (p.7).
- 가장 밀도가 높은 시나리오에서는 순수 AODV가 더 낮은 지연을 보인다 (p.7).
- 실제 궤적과 합성 궤적에서는 이득이 RWP만큼 뚜렷하지 않다 (p.7). 저자들은 군집형 실제 시나리오에서는 AODV를 더 자주 고를 것으로 예상하지만 검증하지 않았다 (p.7-8).
- 결정 상수 bw와 dref는 RWP 시뮬레이션과 문헌 [13]에서 가져왔다 (p.6).
- 모든 노드가 같은 통신 범위를 가진다고 가정한다 (p.6).
- DTN 혼잡 제어는 "The details of this mechanism are for further study." 라고 적혀 있어 후속 과제다 (p.8). 에피데믹 방식의 브로드캐스트 개선도 후속 과제다 (p.9).

## 본 연구와의 관련성 및 차별점
보조 검토 논문의 서술은 대체로 맞다. 원문은 송신 노드가 메시지마다 AODV와 DTN을 고르며 경로가 있어도 DTN을 고를 수 있다고 적는다 (p.1, p.7). 다만 "local information"은 저자의 주장이다 (p.1). 알고리즘은 목적지 probe 응답에서 홉 수를 얻으므로 완전히 로컬인 정보만 쓰는 것은 아니다 (p.7).

질문별 답은 다음과 같다.
1. 판정 신호는 다음 다섯 가지다 (p.6-7). (a) probe 응답 시간 Tprobe_reply와 임계값 Tp를 비교한다. Tp 값은 원문에서 찾지 못함. probe는 송신 노드가 보내고 목적지가 응답하므로 교환 정보다. (b) 홉 수 k는 probe 응답에서 얻는다. 교환 정보다. (c) 평균 이웃 수 n은 DTN 에이전트가 지수 평균으로 구하며 가중치는 0.02다 (p.7 각주 3). 로컬 측정이다. (d) 평균 링크 수명 Tl도 DTN 에이전트가 지수 평균으로 구하며 가중치는 0.02다. 로컬 측정이다 (p.7). (e) 메시지 크기는 로컬에서 알고 있다고 적는다 (p.9). 추가로 bw = 5 Mbps 상수와 기준 상수 8.5가 있다 (p.6). 밀도 추정식은 n/(pi r^2), r = 130 m이다 (p.7). RWP 평가에서는 밀도가 40/(500 m x 500 m)보다 크면 AODV, 아니면 epidemic을 쓴다는 별도 규칙도 있다 (p.7).
2. 결정 주체는 송신 노드다. 중간 노드는 결정하지 않는다 (p.5). 결정 단위는 메시지마다이며 (p.1), probe가 목적지마다 실행되므로 목적지 단위 정보도 쓴다 (p.7). DTN은 end-to-end 경로가 있어도 선택될 수 있다. 크기/R > Tl이면 probe가 성공해도 DTN을 쓴다 (p.7). 히스테리시스, 래치, 체류 시간은 없다. 지수 평균은 측정치를 완만하게 할 뿐이다.
3. 자기 전송 기록은 쓰지 않는다. 자기 노드의 end-to-end 전달 실패율이나 홉별 손실과 재전송 횟수는 결정 입력이 아니다. Tl은 링크 수명 기반이며 전송 결과 기반이 아니다 (p.7). DTN 재전송 타이머 1000초는 프로토콜 파라미터다 (p.3). 부하 대 용량 비율도 쓰지 않는다. R은 고정 bw와 이웃 수 비율로 용량을 추정하는 식이며 실제 부하를 재지 않는다 (p.6-7). 저자들은 혼잡 제어의 필요성만 언급한다 (p.8).
4. 결정을 위해 추가 제어 메시지는 probe 하나를 쓴다. 이는 AODV와 end-to-end 전송으로 보낸다 (p.7). DTN의 Hello 메시지는 100 ms마다 나가지만 전달 프로토콜용이며 결정 신호가 아니다 (p.3).

본 연구의 D/R 규칙과 비교하면 다음과 같다.
- 공통점: 두 모드가 같은 연결 네트워크 안에 있다. 하나는 end-to-end 방식이고 다른 하나는 홉별 저장 전달 방식이다. 결정 주체는 송신 측이다. 이 논문도 경로가 있어도 DTN을 고를 수 있다 (p.7).
- 차이 1: 판정 신호가 다르다. 원문은 메시지 크기, 밀도 추정, 링크 수명을 쓴다. 본 연구는 로컬 부하 비율 rho와 자기 전송 기록을 쓴다. 원문에는 부하 비율도 자기 전송 기록도 없다.
- 차이 2: 히스테리시스가 없다. 본 연구는 0.25와 0.125 임계값, 30초 체류 시간, 래치 임계값을 쓴다. 원문은 메시지마다 독립 판정이다 (p.7).
- 차이 3: 제어 메시지가 다르다. 원문은 메시지마다 probe를 보내고, 본 연구는 추가 제어 메시지가 없다.
- 차이 4: 전달 단위와 복제 제어다. 원문 DTN 모드는 메시지 사본 수를 정해 두는 다중 복사(epidemic 또는 16 복사 binary spray and wait)를 쓴다 (p.3). 본 연구의 R 모드는 메시지 사본 수를 세지 않는다. 지도 칸을 1홉 이웃에게 중계하고, 상대가 이미 가진 칸은 빼는 중복 억제를 쓴다 (sim2d_gen3/share.py의 neighbor_relay_syncb 계열).
- 보완 관계: 원문은 밀도가 높을 때 epidemic 혼잡이 지연과 전달률을 해친다고 보고하며 (p.5, p.7), 혼잡 제어를 후속 과제로 남긴다 (p.8). 본 연구가 부하 비율을 쓰는 방향은 이 빈칸과 맞닿는다 (추정).

## 원문 근거 줄
- "scheme that uses only local information" (p.1)
- "is chosen for each message adaptively on a case-by-case" (p.1)
- "is made on application level" (p.5)
- "send Probe to DST node" (p.7)
- "if sizefile/R > Tl then" (p.7)
- "is less than the estimated path lifetime" (p.6)
- "exponentially averaged link lifetime (Tl) is used as an" (p.7)
- "adaptive scheme adds one round-trip time (RTT) to the message" (p.7)
- "only rarely, only for one percent of all messages" (p.7)
- "make the assumption that all nodes in the network have the same" (p.6)
- "The details of this mechanism are for further study." (p.8)

## 검증 기록
| 날짜 | 항목 | 방법 | 결과 |
|---|---|---|---|
| 2026-12-12 | 원문 근거 줄 11개 | thesis/raw 추출본에서 문자열과 쪽 번호 대조 | 11개 모두 해당 쪽에서 확인 |
| 2026-12-12 | 알고리즘 1, bw 5 Mbps와 기준 상수 8.5, 지수 평균 가중치 0.02, probe의 AODV 전송, 16 복사 spray and wait | 원문 p.3, p.6, p.7 직접 대조 | 일치 |
| 2026-12-12 | 학회 전체 이름, 쪽 101-109, DOI | Crossref 기록 조회 | 일치, 서지에 반영 |
| 2026-12-12 | R 모드 서술(차이 4) | sim2d_gen3/share.py 구현 대조 | 사본 수 대신 칸 단위 중복 억제로 고침 |