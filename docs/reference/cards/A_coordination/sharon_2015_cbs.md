# Conflict-based search for optimal multi-agent pathfinding

## 서지
- 저자: Guni Sharon, Roni Stern, Ariel Felner, Nathan R. Sturtevant (원문 첫 쪽, Crossref 일치)
- 제목: Conflict-based search for optimal multi-agent pathfinding
- venue(학술지·학회 전체 이름): Artificial Intelligence (Elsevier)
- 연도 / 권(호) / 쪽 / 월: 2015 / 219 / 40--66 / February (Crossref). 호 번호는 Crossref와 원문 머리글에 없음
- DOI 또는 arXiv ID: 10.1016/j.artint.2014.11.006 (Crossref에서 제목 일치)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/Conflict-based search for optimal multi-agent pathfinding.pdf, 텍스트 C:/AIMLAB/thesis/raw/Conflict-based search for optimal multi-agent pathfinding.md. 서지 출처: https://api.crossref.org/works/10.1016/j.artint.2014.11.006
- 원문 형태: 게재본. 증거: 쪽 머리글 "Artificial Intelligence 219 (2015) 40-66", "(c) 2014 Elsevier B.V. All rights reserved", Available online 2 December 2014. 아래 쪽 번호는 학술지 쪽(원문 텍스트 Page N은 학술지 쪽 N+39).

## 문제 정의
시작 정점과 목표 정점이 각각 주어진 여러 에이전트가 서로 충돌하지 않는 경로를 찾는 다중 에이전트 경로 탐색(MAPF)을 다룬다. 비용은 주로 경로 길이의 합(sum of costs, SIC)이며 makespan 변형도 언급한다(Sec. 2). MAPF 최적해 탐색은 NP-hard이고 상태 공간이 에이전트 수에 따라 지수적으로 커진다고 쓴다(Sec. 1).

## 해결 방법과 핵심 아이디어
- CBS는 2단계 알고리즘이다. 상위 단계는 충돌 트리(CT)에서 탐색하며 각 노드는 에이전트별 제약 집합, 이를 만족하는 해, 비용을 가진다. 충돌이 있으면 충돌한 두 에이전트 각각에 제약을 하나씩 추가한 두 자식 노드로 분기한다. 하위 단계는 에이전트 한 대씩 제약을 만족하는 경로를 단일 에이전트 탐색으로 구한다(Sec. 4.2, 4.3).
- MA-CBS는 충돌 횟수가 한계 B를 넘은 에이전트 쌍을 메타 에이전트로 묶는 일반화이며, B = 0이면 Independence Detection, B = 무한대이면 CBS와 같다(Sec. 8, p.62의 Sec. 10 요약).

## 성능 기여
- 8 x 8 격자, 100개 인스턴스 평균(Table 1, p.55): 서로 종속적인 에이전트 수 k'가 4일 때 A* 생성 노드 3965개, CBS 상위 24개와 하위 1048개이고 실행 시간은 A* 207 ms, CBS 14 ms이다. 저자는 CBS가 EPEA*보다 최대 2배, ICTS보다 최대 3배 빨랐다고 쓰고 CBS가 ICTS보다 빠른 것은 11대 초과일 때라고 쓴다(Sec. 6.2.1).
- Dragon Age: Origins 지도 3개(den520d, ost003d, brc202d): 결과는 혼재하며 우승자가 없다고 쓴다. CBS는 개방 공간이 큰 den520d에서 3위, ost003d에서 중간, 병목이 많은 brc202d에서 최고이다(Sec. 6.2.2, Fig. 9).
- MA-CBS: B가 중간값이면 A*, EPEA*, CBS를 앞서고 대부분의 경우 ICTS도 앞선다(Sec. 9.1, p.62). 일부 설정에서 MA-CBS(무한대) 대비 최대 한 자릿수 배 빠른 사례를 보고한다(Sec. 8의 실험).

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 개방 공간에서는 CBS가 비효율적이다(Sec. 5.3.2). 상위 단계 트리를 안내하는 휴리스틱이 현재 없다(Sec. 10 향후 과제 1).
- 원문 검토 기반: 원문은 Sec. 3의 제목처럼 중앙집중형 MAPF를 다루며 통신 모형에 대한 논의는 원문에서 찾지 못함. 문제 정의에서 각 에이전트의 목표는 주어진 값으로 고정된다.

## 본 연구와의 관련성 및 차별점
- 열린 질문 1에 관련된다(추정). CBS는 목표가 고정된 경로 충돌 해소이고 우리 조율 규칙은 목표 칸 선택 단계에서 겹침을 다루는 것으로 보인다(추정). 상위 단계 제약 부과와 우리 통로 우선권이 시공간 예약이라는 점에서 유사한지는 이 카드에서 판단하지 않는다.
- 통신 지연이나 손실은 원문에서 찾지 못함.

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지 필드 전부 | 위 서지 | 확인됨 | Crossref, 원문 첫 쪽 머리글 |
| 원문 형태 게재본 | 게재본 | 확인됨 | Elsevier 머리글, 저작권 문구 |
| 8x8, CBS 7 ms | A* 207 ms 대 CBS 7 ms | 수정 | Table 1 k'=4 행의 CBS는 14 ms (7 ms는 k'=3 행) |
| "EPEA*, ICTS 대비 1~2 orders of magnitude 단축" | 있음 | 삭제 | 원문은 CBS가 최대 2배, 3배 빠름이며 DAO는 혼재(Sec. 6.2). "two orders of magnitude"는 ICTS 선행 연구 설명(Sec. 3)에 나옴 |
| DAO 맵 이름과 CBS 효율 | 있음 | 수정 | 맵 이름은 확인됨. CBS 순위는 맵별로 다름 |
| 한계: 개방 공간, 고수준 휴리스틱 부재 | 있음 | 확인됨 | Sec. 5.3.2, 6.2.2, 10 |
| 쪽 번호 pp.44-50, 58-62 | 있음 | 수정 | 확인한 쪽(55, 62)만 남기고 나머지는 절 번호로 교체 |
| "통신 두절, 지연 환경 직접 적용 불가" | 단정 | 수정 | 원문에 통신 논의가 없다는 사실로 완화 |
| "실시간 목표 재선택 불가" | 단정 | 수정 | 목표가 문제 입력으로 고정됨으로 완화 |
| 관련성 단정 | 단정 | 수정 | 추정 표기 |
| 확인 수준 | 원문 확인 | 확인됨 | 유지 |
