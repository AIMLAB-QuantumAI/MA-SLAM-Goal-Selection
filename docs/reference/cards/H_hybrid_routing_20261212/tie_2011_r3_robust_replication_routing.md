# R3: Robust Replication Routing in Wireless Networks with Diverse Connectivity Characteristics

## 서지
- 저자: Xiaozheng Tie, Arun Venkataramani (University of Massachusetts Amherst), Aruna Balasubramanian (University of Washington) (p.1)
- 제목: R3: Robust Replication Routing in Wireless Networks with Diverse Connectivity Characteristics (p.1)
- venue(학술지·학회 전체 이름): Proceedings of the 17th Annual International Conference on Mobile Computing and Networking (MobiCom '11), Las Vegas, Nevada, USA. 원문 표기는 "MobiCom'11, September 19-23, 2011, Las Vegas, Nevada, USA" (p.1)이고, 전체 이름은 Crossref 기록(2026-12-12 조회)으로 확인했다.
- 연도 / 권(호) / 쪽 / 월: 2011 / 해당 없음(학회 논문집) / 181-192 (원문 쪽 번호와 Crossref 일치) / 9월
- DOI 또는 arXiv ID: 10.1145/2030613.2030634 (Crossref). 원문 PDF에는 DOI가 없고 p.1에 ACM ISBN 978-1-4503-0492-4만 있다.
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\R3 - robust replication routing in wireless networks with diverse connectivity characteristics.md (추출 텍스트 전문을 읽음). 원본 PDF는 C:\AIMLAB\archive\papers\R3 - robust replication routing in wireless networks with diverse connectivity characteristics.pdf 경로에 있으며, 이번 작업에서는 추출 텍스트로 확인함
- 원문 형태: 학회 게재본. p.1에 MobiCom'11 학회 일정과 "Copyright 2011 ACM 978-1-4503-0492-4/11/09 ...$10.00" 저작권 블록이 있고, 쪽 번호 181-192가 Crossref의 쪽 범위와 같다.

## 문제 정의
무선 라우팅 프로토콜은 대개 메쉬, MANET, DTN 중 한 환경만 겨냥하며, 목표 밖의 환경에서는 성능이 크게 떨어진다고 저자들은 보고한다(p.1-p.2). 메쉬용 링크 상태 라우팅은 동시에 존재하는 종단 간 경로가 없는 DTN에서 무너지고, DTN용 복제 기법은 잘 연결된 메쉬에서 지연을 늘린다(p.1). 실험에서 RAPID 복제는 잘 연결된 메쉬에서 최고의 forwarding 프로토콜인 OLSR보다 지연을 약 2배 늘렸다(p.2). 실제 망도 시간에 따라(Haggle) 또는 위치에 따라(DieselNet-Hybrid) 연결성이 크게 달라진다(p.2). 논문은 이런 다양한 연결성 전반에서 견고하게 동작하는 단일 라우팅 프로토콜이 가능한지를 묻는다(p.1).

## 해결 방법과 핵심 아이디어
저자들은 먼저 분석 모델을 세운다. 복제 이득 µ/µ(1)은 평균 지연이 아니라 경로 지연의 분포에 의존하며, 이득이 크려면 지연의 예측 불가능성(predictability ε가 작음)이 커야 한다(p.4). 정리 1은 독립 동일 분포 경로에서 낮은 ε가 큰 복제 이득을 뜻함을 보인다(p.4). 트레이스 분석에서는 두 경로만 써도 최대 이득의 65%에서 75%를 얻는다(p.5).

R3는 세 부분으로 구성된다(p.5). 첫째, 각 링크의 지연 분포를 probe로 측정하고 경로 지연 분포를 링크 분포의 합성곱(convolution)으로 계산한다(p.5-p.6). 둘째, 최단 경로를 1차 경로로 쓰고, 2차 경로는 두 경로 복제의 기대 지연 D1,i가 가장 작은 후보로 고른다(p.6). 셋째, 실제 두 경로 지연이 추정치의 배수 임계값을 넘으면 복제를 끄고 최단 경로 하나로 전달한다(p.6).

## 성능 기여
- 메쉬 테스트베드 16개 노드, DieselNet-DTN 실제 배포(차량 35대 중 매일 평균 20대 운행)에서 구현을 검증했다(p.7).
- 트레이스 기반 시뮬레이션(QualNet)에서 SWITCH 대비 Haggle 지연 최대 1.6배, goodput 최대 1.3배 개선을 보고한다(p.8).
- DieselNet-Hybrid에서 SWITCH 대비 지연 최대 2.1배 개선, 에뮬레이션 메쉬에서 SWITCH 대비 지연 최대 2배 개선을 보고한다(p.9).
- 부하를 바꾼 실험에서 Haggle은 최대 1.8배, DieselNet-Hybrid는 최대 2.2배 지연 개선을 보고한다(p.9).
- 희박한 DTN에서 고부하일 때 RAPID 대비 지연 1.4배, goodput 1.3배 개선을 보고한다(p.11).
- 잘 연결된 메쉬에서는 OLSR과 비슷하며 RAPID 대비 지연 최대 2배, goodput 2.2배 개선을 보고한다(p.11).
- 제어 오버헤드는 전체 데이터의 0.5% 미만이라고 보고한다(p.2, p.10).

## 한계 및 후속 연구 과제
저자들은 평가가 소수의 실제 망 트레이스와 합성 에뮬레이션 연결 패턴에 한정되어 일반화가 보장되지 않는다고 밝힌다. 두 경로면 충분하다는 관찰도 다른 연결 패턴에서는 성립하지 않을 수 있고, 그 경우 k>2로 확장하면 복잡도가 커진다(p.12). 모델은 부하와 간섭 효과를 무시하며, 이를 포함하도록 확장하는 일은 열린 문제로 남긴다(p.12). 비교 대상도 구현 가능한 소수 프로토콜로 제한되었다(p.12). 지리 기반 라우팅이 더 적합한 환경에서는 R3가 비효율적일 수 있다고 적는다(p.12). 교차 계층 최적화와의 결합은 아직 연구가 필요하다고 한다(p.12). 이 밖에 모델은 경로 지연이 독립이라고 가정하며, 이는 경로가 완전히 분리되고 간섭이 없다는 단순화라고 적는다(p.3). R3는 링크 지연이 짧은 기간 안에서 정상(stationary)이라고 가정한다(p.6).

## 본 연구와의 관련성 및 차별점

**1. 복제 수준과 경로를 정하는 신호.** 원문에서 확인한 신호는 다음과 같다.
- 링크 지연 분포: 링크 지연은 가용성 지연 X와 패킷 전송 지연(재전송 포함)의 합으로 정의된다(p.5). 가용성 지연 분포는 명시적으로 측정한다(p.5).
- 측정 방법: 각 노드가 이웃에게 1초마다 broadcast probe를 보내고, 이웃은 즉시 확인응답을 보낸다. 응답을 받으면 왕복 시간의 절반을 지연으로 보고, 응답이 없으면 응답받지 못한 probe를 보낸 시각부터 다음 응답까지의 시간을 지연으로 본다(p.5).
- 요약: 이웃별로 평균과 10분위값 10개, 합계 11개 값을 링크 상태 광고(LSA)로 보낸다(p.6). LSA 주기는 10초다(표 1, p.6).
- 경로 지연: 경로 지연 분포는 구성 링크 분포의 합성곱으로 계산한다(p.6).
- 2차 경로 선택: 최단 기대 지연 경로를 1차 경로로 쓰고, D1,i = 적분 P[X1>x]P[Xi>x]dx(이산식 식 7)가 최소인 후보를 2차 경로로 고른다(p.6).
- 복제 조건: 2차 경로로 복제하는 것은 D1,i < 0.9 E[X1]일 때만이다. 즉 복제 이득이 1.1 이상일 때다(p.6).
- 경로 수와 가지치기: 경로는 최대 2개다(p.6). 후보는 1차 경로 홉 수에서 임계값 2 이내만 본다(표 1, p.6).
- 부하 조건: 출발 노드는 목적지가 보낸 확인응답으로 가장 먼저 도착한 사본의 실제 두 경로 지연을 측정한다. 실제 지연이 추정 두 경로 지연의 복제 임계값(표 1의 값 2) 이상이면 혼잡으로 보고 최단 경로 단일 전달로 바꾼다(p.6). 2차 경로로 드문드문 probe를 보내 실제 지연을 계속 감시하며, 임계값 아래로 내려가면 복제로 되돌린다(p.6).
- 예측 불가능성: 원문 4장 설계 절은 Definition 1의 ε를 계산하지 않는다. 설계는 지연 분포로 계산한 D1,i 검사를 쓴다(원문 확인 기준).
- 결론: 2차 검토 자료의 "경로 지연 변동에 따라 복제한다"는 서술은 절반만 맞다. 초록은 "uncertainty in network path delays"에 맞춰 복제를 조절한다고 쓰지만(p.1), 실제 결정 규칙은 분산이나 변동 지표가 아니라 지연 분포에서 계산한 기대 두 경로 지연 D1,i의 비교다(p.6). 분산은 가용성 지연 모델의 식 5에만 나온다(p.5).

**2. 누가, 어떤 단위로 결정하는가.** 결정 주체는 출발(source) 노드다(p.6). 2차 경로 선택과 부하 감시는 목적지별로 이뤄진다(p.6). 원문은 패킷 단위인지 흐름 단위인지를 명시하지 않는다. 데이터 패킷은 전체 경로를 헤더에 실어 보내는 source routing을 쓴다(p.6). 안정 경로에서는 전달 지연이 지배적이며 메쉬에서는 가용성 지연이 0이다(p.5). 가용성 지연이 큰 간헐 연결에서는 가용성 지연 분포가 기대 지연을 좌우한다(p.5). 예측 가능한 메쉬에서는 두 사본으로 지연이 절반으로 줄지 않는다고 적는다(p.4). 원문은 "store-and-forward"라는 용어를 쓰지 않는다. 중간 노드는 제한된 버퍼를 가지며 가득 차면 오래된 패킷을 버린다(p.7). 이 버퍼 사용이 곧 hop 단위 store-and-forward라고 볼 근거는 원문에 없다(추정). 히스테리시스 밴드나 평균 창은 명시되지 않는다. 복제로 돌아가는 기준과 끄는 기준이 같은 임계값 하나이다(p.6). 경로 재계산은 30초 주기다(표 1, p.6). LSA는 기대 지연이나 10분위값이 10% 이상 바뀔 때만 보낸다(p.7).

**3. 자기 전송 이력과 부하 신호.** 자기 전송 이력은 쓴다. probe의 응답 여부와 응답 시간으로 링크 지연을 얻고, 재전송으로 생긴 손실 지연도 지연 값에 포함된다(p.5). 목적지 확인응답으로 실제 두 경로 지연을 측정한다(p.6). 링크별 손실률은 따로 쓰지 않고 지연 분포 안에 녹여 넣는다(p.5). 제공 부하 대 용량이나 큐 길이는 결정 신호로 쓰지 않는다. 큐 길이는 SWITCH와 비교하는 분석 그림에서만 측정한다(p.10). 부하 신호는 실제 지연과 추정 지연의 비율뿐이다(p.6).

**4. 추가 제어 메시지.** 1초 주기 링크 probe와 그에 대한 확인응답이 있다(p.5). LSA는 probe에 실려 전파되며 주기는 10초다(p.6). 변화가 10%를 넘을 때만 LSA를 보낸다(p.7). 목적지는 경로별 수신 시각을 담은 확인응답을 보낸다(p.6). 2차 경로의 probe는 드물게 보낸다(p.6). 제어 오버헤드는 전체 트래픽의 0.5% 미만이며, DTLSR과 OLSR보다 높다(p.10).

**본 연구(D/R 규칙)와의 같은 점과 다른 점.**
- 같은 점: 두 송신 모드 사이를 노드가 자기 관측으로 전환한다는 구조가 같다. R3도 목적지 확인응답으로 자기 패킷의 실제 지연을 재고, 그 비율이 임계값을 넘으면 복제를 끈다(p.6). 우리의 종단 실패율 래치와 같은 종류의 자기 전송 기록 신호다(추정). 혼잡 해제 후 probe로 되돌아가는 방식은 우리의 상향·하향 임계값 전환과 목적이 비슷하다(추정).
- 다른 점 1: R3에는 1홉 이웃 단위로 중계하는 모드가 없다. 단일 경로 모드도 전체 경로를 source routing으로 보내는 종단 간 전송이다(p.6). 우리의 R 모드(1홉 이웃에게 지도 칸을 중계, sim2d_gen3/share.py의 neighbor_relay_syncb 선택 규칙)에 대응하는 원문 기법은 없다.
- 다른 점 2: R3는 두 경로 복제 여부를 기대 지연 비교로 정한다. 우리의 부하 비율 rho(추정 제공 비트율과 링크 속도 곱하기 MAC 효율)는 R3에 없다. R3의 부하 신호는 지연 비율뿐이다(p.6).
- 다른 점 3: R3는 1초 probe와 10초 LSA라는 제어 메시지가 있다(p.5-p.6). 우리 설계는 추가 제어 메시지가 없으므로 이 부분은 직접 대응하지 않는다.
- 다른 점 4: R3에는 30초 체류 시간(dwell) 개념이 없고, 30초는 경로 재계산 주기다(표 1, p.6). R3의 임계값 전환에는 상향과 하향을 나누는 밴드가 없다(p.6).
- 인용 가치: R3는 "잘 연결된 망에서는 복제가 지연을 늘린다"는 근거(p.2)와 "복제 이득 1.1 미만이면 복제하지 않는다"는 설계 예(p.6)로 쓸 수 있다. 0.25와 0.125라는 우리 임계값을 R3가 뒷받침한다고 쓰는 것은 근거가 없다.

## 원문 근거 줄
- "which makes replication decisions based on the delay" (p.4)
- "R3 explicitly measures the availability delay" (p.5)
- "The total link delay is measured using link probes." (p.5)
- "node broadcasts probes every second and one-hop neighbors" (p.5)
- "constitute a link-state advertisement (LSA)." (p.6)
- "A node picks as the secondary path" (p.6)
- "path to replicate packets only when" (p.6)
- "Each source node tracks the actual delay of replicating" (p.6)
- "treats it as a sign of network congestion" (p.6)
- "sending infrequent probe packets on the second path." (p.6)
- "only if the expected delay or any of the decile values change" (p.7)
- "is limited to connectivity traces from a small number of" (p.12)

## 검증 기록
| 날짜 | 항목 | 방법 | 결과 |
|---|---|---|---|
| 2026-12-12 | 원문 근거 줄 12개 | thesis/raw 추출본에서 문자열과 쪽 번호 대조 | 12개 모두 해당 쪽에서 확인 |
| 2026-12-12 | 1초 probe, 10초 LSA, 경로 최대 2개, 복제 조건 D1,i < 0.9 E[X1], 혼잡 판정 배수 2 | 원문 p.5-6과 표 1 직접 대조 | 일치 |
| 2026-12-12 | 학회 전체 이름, 쪽 181-192, DOI | Crossref 기록 조회 | 일치, 서지에 반영 |