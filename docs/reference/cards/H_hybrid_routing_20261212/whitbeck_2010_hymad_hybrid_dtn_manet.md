# HYMAD: Hybrid DTN-MANET routing for dense and highly dynamic wireless networks

## 서지
- 저자: John Whitbeck, Vania Conan (정식판 p.1)
- 제목: HYMAD: Hybrid DTN-MANET routing for dense and highly dynamic wireless networks (정식판 p.1)
- venue(학술지·학회 전체 이름): Computer Communications (Elsevier B.V., 정식판 p.1)
- 연도 / 권(호) / 쪽 / 월: 2010 / 33권 13호 / 1483-1492쪽 / 8월. 원문 p.1에는 권과 쪽, "Available online 11 March 2010"만 있고, 호와 월은 Crossref 기록(2026-12-12 조회)으로 보완했다.
- 앞선 학회본: J. Whitbeck, V. Conan, "HYMAD: Hybrid DTN-MANET routing for dense and highly dynamic wireless networks," 2009 IEEE WoWMoM Workshops (AOC), 2009년 6월, 1-7쪽, DOI 10.1109/WOWMOM.2009.5282448 (Crossref). 정식판 p.1 각주가 이 학회본의 확장판이라고 밝힌다.
- DOI 또는 arXiv ID: DOI 10.1016/j.comcom.2010.03.005 (정식판 p.1). 정식판의 arXiv ID는 원문에 표기 없음. 기존 판본의 arXiv ID는 arXiv:1006.3426v2 (기존 판본 p.1).
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: 정식판 텍스트 `C:\AIMLAB\thesis\raw\HYMAD - Hybrid DTN-MANET routing for dense and highly dynamic wireless networks.md`, 정식판 PDF `C:\AIMLAB\archive\papers\HYMAD - Hybrid DTN-MANET routing for dense and highly dynamic wireless networks.pdf`, 기존 판본 텍스트 `C:\AIMLAB\thesis\raw\HYMAD Hybrid DTN-MANET Routing for Dense and Highly Dynamic Wireless Networks.md`, 기존 판본 PDF `C:\AIMLAB\archive\papers\HYMAD Hybrid DTN-MANET Routing for Dense and Highly Dynamic Wireless Networks.pdf`. 이 카드는 추출 텍스트를 읽고 작성했으며 PDF 그림은 열지 않았다. 쪽 번호는 텍스트의 "--- Page N ---" 표시 기준이고 정식판 p.N은 PDF 쪽 번호다.
- 원문 형태: 정식 학술지 출판본이다. 정식판 p.1에 "Contents lists available at ScienceDirect", "Computer Communications", "Available online 11 March 2010", "doi:10.1016/j.comcom.2010.03.005", "2010 Elsevier B.V. All rights reserved." 표기가 있다. p.1 각주는 이 글이 IEEE WoWMoM AOC 2009 워크숍 논문의 확장판이라고 밝힌다. 기존 판본은 arXiv:1006.3426v2 [cs.NI] 28 Jun 2010 프리프린트다.

## 문제 정의
정식판은 DTN 프로토콜이 간헐적으로 연결된 희박한 망을, MANET 프로토콜이 비교적 안정적이고 완전히 연결된 망을 다룬다고 정리한다(p.1). 망이 잦게 나뉘어 진화하는 연결 그룹으로 쪼개지는 중간 상황에서는 두 패러다임 모두 만족스럽지 않다고 본다(p.1). 밀도가 높고 이동이 빠른 망에도 일시적으로 큰 부분망이 end-to-end 연결을 제공하는 경우가 있으며, 이때 MANET 방식은 국소적으로 성공할 수 있다고 주장한다(p.2). DTN은 만남 단위로 전달을 결정하므로 주변 토폴로지 정보를 충분히 쓰지 못한다는 점도 지적한다(p.1, p.4).

## 해결 방법과 핵심 아이디어
HYMAD는 개별 노드 대신 노드 그룹을 DTN 프로토콜의 단위로 삼는다(p.3). 그룹 내 전달은 거리 벡터(distance vector) 라우팅이고, 그룹 간 전달은 Spray-and-Wait 기반 DTN이다(p.2, p.4).

각 노드는 주기적으로 두 제어 메시지를 방송한다(p.3). 첫째는 그룹 구성 메시지(Group algorithm message)로, 개선된 거리 벡터, 노드 표시, 경계 노드(border node) 표시, 우선순위 점수를 담는다(p.3-4). 이 거리 벡터는 그룹 내 거리 벡터 라우팅에도 쓰인다(p.3). 둘째는 Messages-in-group 목록으로, 그룹이 가진 메시지, 각 메시지의 목적지와 보관자(custodian), 사본 수를 담는다(p.3).

그룹은 지름(diameter) 제약으로 만든다. 노드는 그룹 지름이 네트워크 전역 최대값 Dmax보다 작을 때 새 멤버를 받아들이고, 내부 링크 실패로 지름이 늘면 일부 멤버를 제외한다(p.3). 이 과정은 Ducourthial et al.의 자기 안정화 알고리즘을 쓰며 O(Dmax) 반복 안에 수렴한다(p.3).

그룹 내에서 다음 홉을 잃으면 메시지를 버리지 않고 보관(custody)하여 그룹 멤버에게 알린다(p.3). 그룹 간 전달에서는 경계 노드가 이웃 그룹과 메시지 목록을 비교해 사본을 요청하거나 넘긴다. 그룹이 가진 사본이 둘 이상이면 이웃 그룹 수에 맞춰 max(1, ceil(nc/(nb+1)))개를 넘긴다(수식은 p.4). 사본 수 조정은 Copy Request와 Reduce Number of Copies 두 가지 제어 메시지로 하며, 사본 수는 전달 직전에 정한다(p.4-5).

## 성능 기여
평가는 ONE DTN 시뮬레이터에서 분산 방식으로 구현해 수행했다(p.6). 기본 설정은 버퍼 100 MB, 메시지 10 kB, 전송 속도 100 kB/s, TTL 무한, 초당 메시지 1개 생성이다(p.6). Random Waypoint 시나리오는 30개 노드, ONE 기본 이동 파라미터(최저 0.5 m/s, 최고 1.5 m/s, 대기 2 s)를 쓴다(p.6). 각 결과는 20회 평균이며 95% 신뢰구간은 대체로 ±0.02 수준으로 그림에는 표시하지 않았다(p.6). 비교 대상은 Epidemic과 Spray-and-Wait다(p.6).

실제 궤적은 Rollernet을 썼다. 62명 참가자에게 Intel iMotes 접촉 로거를 달았고 샘플링 주기는 15 s다(p.8). 3000 s를 재생했고 HYMAD와 Spray-and-Wait는 사본 5개를 썼다(p.9). Spray-and-Wait는 15분을 넘게 기다려도 메시지의 약 5%를 전달하지 못했다(p.9-10). 평균 지연은 Spray-and-Wait 210 ± 14 s, HYMAD 120 ± 6 s다(p.10). 15 s 시점의 전파 예시에서 HYMAD는 목적지에 도달했고, Spray-and-Wait는 목적지까지 525 s가 걸린다(p.10).

Random Waypoint 결과는 그림으로만 제시되고 텍스트에는 구체적 전달률 수치가 없다. 희박한 망에서는 HYMAD의 그룹 메커니즘이 전달률을 낮췄다(p.8). 밀도가 높아지면 Spray-and-Wait를 넘고 Epidemic에 가까워졌다(p.8). 전송 속도가 1 kB/s로 낮아지면 Epidemic은 포화로 성능이 무너지고 Spray-and-Wait가 가장 좋았다(p.8). 그룹 알고리즘 메시지 주기는 기본 100 ms로 두었고 오버헤드는 합리적이라고 보고했다(p.7). Dmax를 바꿔도 전체 오버헤드는 거의 변하지 않았다(p.8).

## 한계 및 후속 연구 과제
저자가 명시한 한계는 다음과 같다. 희박한 망에서는 그룹 메커니즘이 Spray-and-Wait보다 전달률을 낮춘다(p.8). 전송 속도가 낮으면 HYMAD의 오버헤드와 그룹 분할 때 생기는 불필요한 재전송이 성능을 떨어뜨린다(p.8). Dmax는 복사 분포 범위와 전달 속도, 그룹 수렴 시간과 오버헤드 사이의 절충이며, 극단적 이동성은 노드가 알 수 있는 토폴로지를 근본적으로 제한할 수 있다(p.6). 후속 과제로 Dmax를 네트워크 전역 값으로 둘 필요가 있는지, 동적으로 바꿀지, 노드들이 합의해야 하는지를 든다(p.10). 다른 그룹 분할 알고리즘과 다른 DTN/MANET 조합도 탐구할 가치가 있다고 쓴다(p.10). Rollernet의 아코디언 효과는 Rollernet 특유일 수 있다고 덧붙인다(p.8). 평가는 시뮬레이션과 두 궤적에 한정되며 실제 테스트베드 구현은 원문에서 찾지 못했다. 종단 확인응답과 재전송 메커니즘도 원문에서 찾지 못했다.

## 두 판본 비교
- 서지: 정식판은 Computer Communications 33 (2010) 1483-1492, DOI 10.1016/j.comcom.2010.03.005를 가진 Elsevier 출판본이다(정식판 p.1). 기존 판본은 arXiv:1006.3426v2 [cs.NI], 28 Jun 2010 날짜의 프리프린트이며 학술지명이 없다(기존 판본 p.1). 기존 판본 p.1에는 "Preprint submitted to Elsevier August 16, 2018"이라는 문구도 있는데, 템플릿이 자동으로 넣은 날짜로 보인다(추정).
- 제목: 정식판은 "routing"을 소문자로 쓴다(정식판 p.1). 기존 판본은 "Routing"을 대문자로 쓴다(기존 판본 p.1). 내용상 차이는 없다.
- 프로토콜 기술: 두 판은 같다. 두 주기 제어 메시지, 지름 제약 그룹, 그룹 간 Spray-and-Wait, 사본 조정 메커니즘과 결정 시점, 보관 규칙이 모두 같다(정식판 p.3-5, 기존 판본 p.6-11).
- 파라미터: Dmax 기본값 2, 버퍼와 메시지 크기와 속도와 TTL, 그룹 메시지 주기 100 ms, Table 2 크기 공식이 모두 같다(정식판 p.6-7, 기존 판본 p.12-14).
- 결과: Rollernet 수치가 같다. 노드 차수 2.9에서 7.8(평균 4.8), 링크 수명 26 s, 최단 경로 수명 15.5 s가 같다(정식판 p.8, 기존 판본 p.18). 평균 지연 210 ± 14 s와 120 ± 6 s, 525 s 예시도 같다(정식판 p.10, 기존 판본 p.19-20).
- 차이로 확인된 것은 그림 라벨과 표기뿐이다. 기존 판본은 Fig. 6 하위 패널에 희박(d̄ = 0.6, R = 400 m), 중간(d̄ = 1.6, R = 700 m), 밀집(d̄ = 6.7, R = 1 km) 값을 적었고(기존 판본 p.16), Fig. 7 패널에 5 copies와 15 copies를 적었다(기존 판본 p.17). 정식판 텍스트에는 이 라벨이 없다. 정식판 그림에 같은 값이 있는지는 PDF에서 확인이 필요하며 미확인이다. 정식판 p.8의 "Fig. 8a and a"는 기존 판본 p.18의 "Figures 8a and 8b"와 다르고 정식판의 오기로 보인다(추정).
- 결론: 프로토콜 규칙, 파라미터, 시뮬레이션 수치는 두 판에서 같다. 차이는 서지 정보, 제목 표기, 그림 라벨 노출, 편집상 표기에 그친다. 정식판은 기존 프리프린트와 같은 내용을 학술지 형식으로 낸 판본으로 보는 것이 타당하다(추정).

## 본 연구와의 관련성 및 차별점

질문 1. 그룹 구성.
- 그룹 기준은 지름이다. 네트워크 전역 최대 지름 Dmax를 쓰며 기본값은 2다(p.3, p.6). 시뮬레이션에서 Dmax 1, 2, 4를 비교했다(p.8).
- 그룹 구성 메시지는 미리 정한 주기로 방송되며 시뮬레이션 기본값은 100 ms다(p.5, p.7). Messages-in-group 목록은 2 s 주기 설정도 실험했다(p.5).
- 제어 메시지는 그룹 구성 메시지(거리 벡터, 노드 표시, 경계 표시, 우선순위 점수)와 Messages-in-group 목록 두 주기 메시지, 그리고 Copy Request와 Reduce Number of Copies 두 요청성 메시지다(p.3-4). 원문은 그룹 내 거리 벡터 라우팅과 그룹 구성이 같은 방송 메시지를 공유한다고 쓴다(p.3).
- 그룹 내/외 분리는 원문이 "Intra-group delivery is performed by a conventional ad-hoc routing protocol and inter-group delivery by a DTN protocol"이라고 명시한다(정식판 p.2). 어떤 메시지를 어느 쪽으로 보낼지는 목적지가 그룹 안에 있는지와 경계 노드가 본 이웃 그룹의 메시지 목록으로 정한다(p.4).

질문 2. 결정 주체와 시점, 히스테리시스.
- 결정 주체는 각 노드다. 노드는 그룹 알고리즘을 주기적으로 실행하고(p.4), 경계 노드가 사본 요청과 전달을 결정하며(p.4), 사본 수는 전달 직전에 정한다(p.5).
- 그룹 내 목적지에 DTN(Spray-and-Wait)을 쓸 수 있는지는 원문에서 명시한 문장을 찾지 못했다. 사본 분배는 이웃 그룹 사이에서 일어난다고 기술되어 있으므로, 같은 그룹의 목적지는 거리 벡터 경로로 전달된다고 보는 것이 자연스럽다(추정).
- 전환 임계값, 체류 시간, 완충 구간 같은 히스테리시스는 원문에서 찾지 못했다. 대신 그룹 멤버십 안정화 규칙이 있다. 각 노드의 우선순위를 그룹에 들어간 시각 또는 현재 시각으로 정해, 이미 안정된 그룹이 새 노드 때문에 쪼개지지 않게 한다(p.4). 이는 모드 전환의 히스테리시스가 아니다.

질문 3. 자기 전송 이력 또는 부하 신호.
- 자기 전송 이력(D 모드 실패율, 1홉 시도 손실률)을 쓰는 결정은 없다. 원문에서 찾지 못했다. 다음 홉 상실 시 보관하는 규칙은 경로 상태에 따른 것이지 전송 실패 통계가 아니다(p.3).
- 제공 부하 대 링크 용량 비율도 결정 신호로 쓰이지 않는다. 시뮬레이터에서는 측정한 평균 링크 오버헤드를 링크 용량에서 빼고 결과를 얻는다(p.8). 메시지 목록 주기가 짧으면 메시지가 전달되는 속도보다 빨리 늘어나 목록이 길어진다는 관찰은 있으나, 이를 제어 입력으로 쓰지 않는다(p.7).

비교 (우리 D/R 규칙과의 관계).
- 같은 점: 한 연결 성분 안에서 두 가지 전달 방식을 쓴다는 발상은 같다. HYMAD의 그룹 내 거리 벡터 전달은 우리 D 모드의 경로 전달에, 다음 홉 상실 시 보관은 우리 R 모드의 홉별 보관 전달에 대응한다(추정). HYMAD도 이웃 정보만 쓰지 않고 그룹 단위 토폴로지 정보를 쓴다.
- 다른 점 1: HYMAD에는 모드 전환이 없다. 두 기능이 항상 함께 돈다. 우리 규칙은 노드가 자기 부하 비율 rho로 D와 R을 고르고, rho 0.25 상향과 0.125 하향, 30 s 체류 시간을 둔다. 원문에는 이런 임계값과 체류 시간이 없다.
- 다른 점 2: HYMAD는 자기 전송 기록으로 래치하지 않는다. 우리 규칙의 종단 실패율과 1홉 손실률 래치(0.15 또는 0.25 상향, 0.10 하향)에 해당하는 것이 원문에 없다.
- 다른 점 3: HYMAD는 주기 방송과 요청 메시지로 상당한 제어 오버헤드를 쓴다(Table 2, p.7). 우리 규칙은 추가 제어 메시지를 쓰지 않는다.
- 다른 점 4: 종단 확인응답과 재전송은 HYMAD 원문에서 찾지 못했다. 우리 D 모드는 종단 확인응답과 재전송을 쓴다.
- 현재 문서 대조: "distance-vector routing inside connected groups bounded by a diameter limit and Spray and Wait between groups"는 정식판과 일치한다(p.3-4). "separate control messages to build the groups"는 부정확하다. 정식판에서 그룹 구성 정보는 그룹 내 거리 벡터 라우팅에 쓰이는 같은 방송 메시지에 실려 있으며, 그룹 구성 전용 메시지는 따로 없다(p.3). 이 구분을 문서에 반영하는 것이 맞다.

## 원문 근거 줄
- "HYMAD periodically scans for network" (p.2)
- "Each node u regularly broadcasts, not necessarily with the same" (p.3)
- "A group will accept new members as long as its diameter is less" (p.3)
- "instead of discarding the message" (p.3)
- "the time when it joined its current group" (p.4)
- "Border nodes take care of most of the inter-group DTN routing." (p.4)
- "the number of copies to send at the last possible moment" (p.5)
- "values of Dmax yield only a small improvement of the delivery ratio" (p.6)
- "In the rest of this paper, 100 ms will be the" (p.7)
- "The average lifetime of a given link is 26 s." (p.8)
- "with Spray-and-Wait (210 ± 14 s) is nearly double that of HYMAD" (p.10)
- "does Dmax need to be a network-wide parameter?" (p.10)

## 검증 기록
| 날짜 | 항목 | 방법 | 결과 |
|---|---|---|---|
| 2026-12-12 | 원문 근거 줄 12개 | 정식판 thesis/raw 추출본에서 문자열과 쪽 번호 대조 | 12개 모두 해당 쪽에서 확인 |
| 2026-12-12 | 그룹 내 ad-hoc, 그룹 간 DTN 명시 문장, Rollernet 62명과 15 s 샘플링, 사본 5개, 지연 210 ± 14 s와 120 ± 6 s | 정식판 p.2, p.8-10 직접 대조 | 일치 |
| 2026-12-12 | 학술지 서지(33권 13호, 1483-1492, 2010년 8월호)와 2009 학회본(WoWMoM, 1-7쪽, DOI 10.1109/WOWMOM.2009.5282448) | Crossref 기록 조회 | 일치. 호와 월은 Crossref 기준으로 보완 |