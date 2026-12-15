# STAR 정식본 대조표 (WoWMoM 2011 대 arXiv 확장판)

## 대상
- 정식본: C:\AIMLAB\thesis\raw\STAR - Storage aware routing protocol for generalized delay tolerant networks (WoWMoM 2011).md. 추출본 4쪽이며 페이지 마커가 1-4쪽을 표시한다 (p.1-4). 저자는 Shweta Jain, Snehapreethi Gopinath, Dipankar Raychaudhuri이다 (p.1). 머리글에 "c 2011 IEEE"가 있다 (p.1).
- 정식본의 DOI, 권호, 월, 쪽 범위는 추출본에 없어 기재하지 않았다. 원문에서 찾지 못함.
- 기존 카드(확장판 기준): C:\AIMLAB\projects\MA-SLAM-Goal-Selection\docs\reference\cards\H_hybrid_routing_20261212\jain_2011_star_storage_aware_routing.md. 대조표 작성 때는 카드를 고치지 않았고, 같은 날 총괄이 이 표를 카드의 서지, 확인 수준, 검증 기록에 반영했다.
- 확장판 쪽 표기는 기존 카드의 쪽 번호를 그대로 옮겼다. 확장판 원문 쪽 확인은 이번 작업 범위가 아니다.

## 항목별 대조

| 항목 | arXiv 확장판 (기존 카드 기준) | 정식본 쪽과 내용 | 일치 여부 |
|---|---|---|---|
| 2-D 지표 (단기 EPTT와 장기 평균 EPTT) | 단기 값은 최근 보고 EPTT, 장기 값은 이동평균 (확장판 p.5) | p.1은 단기와 장기 경로 비용 및 하류 라우터의 저장 여유로 이루어진 2차원 지표를 쓴다. p.2는 단기 값을 가장 최근 메시지의 EPTT로, 장기 값을 후속 메시지 EPTT의 이동평균으로 정의한다. | 일치 |
| 저장 규칙 (직선 y = x - β, 하류 저장 여유 γ 미만) | 기하 표현 y = x - β로 전달 영역과 저장 영역을 나누고, 하류 저장 여유가 γ보다 낮으면 전달하지 않는다 (확장판 p.5) | p.2는 차이가 ±β × ste 이내면 전송 후보, -β × ste보다 작으면 기회적 전송 후보, β × ste보다 크게 벌어지면 쓰지 않는다고 쓴다. 전송 후보는 하류 최소 가용 공간이 γ보다 커야 쓴다 (p.2). "직선"이라는 기하 표현은 정식본에서 찾지 못함. 느린 최선 경로의 데이터는 임시 저장한다 (p.2). | 부분 일치 (조건은 같고 직선 표현은 원문에서 찾지 못함) |
| "판정 지표는 두 가지뿐이다" | 확장판 p.6: "The forwarding decision in STAR only uses two indicators" | 정식본에서 찾지 못함. 정식본은 2차원 지표를 제시할 뿐 두 지표만 쓴다는 문장이 없다 (p.1-2, p.4). | 불일치 (정식본에 없음) |
| Table I 값 (이동평균 창 10 등) | 이동평균 창 10, β 0.9 (확장판 Table I) | Table I (p.2): 프레임 1024 bytes, 전송률 1, 2, 5.5, 6, 11 Mbps, 저장 공간 2560 Mbytes, 파일 크기 256 Mbytes, γ 1280 Mbytes, 이동평균 창 10, β 0.9, 시뮬레이션 1000 s. | 일치 (창 10, β 0.9, 시뮬레이션 1000 s). 저장 공간과 파일 크기 단위는 정식본이 Mbytes로 쓴다. |
| 파일 크기와 저장 단위 (확장판 "256 KB", "2560 KB", "1280 KB") | 확장판 카드는 KB 단위로 적었다 | 정식본 Table I (p.2)은 Mbytes로 적는다. | 불일치 (단위) |
| 시뮬레이션 반복 10회 | 확장판 Table I 설명 | 정식본에서 반복 횟수는 찾지 못함 (p.2-3). | 불일치 (정식본에 없음) |
| 후보 경로: 최단 경로보다 최대 1홉 긴 경로 | 확장판 p.5 | p.2는 최단(최소 고정 비용) 경로를 찾고 "여러 경로"를 찾는 수정 너비 우선 탐색을 쓴다고만 쓴다. 1홉 길이 제한 문장은 없다. | 불일치 (정식본에 없음) |
| 연속 3개 메시지 미수신 규칙 | 확장판 p.5 | 정식본에서 찾지 못함 (p.2-4). 정식본은 단기 값을 가장 최근 메시지의 EPTT로만 정의한다 (p.2). | 불일치 (정식본에 없음) |
| OLSR Hello/TC 확장 | 확장판 p.5: Hello에 이웃 목록, 이웃별 전송률, 저장 공간. TC에 저장 공간과 2홉 Hello 정보 | p.2: Hello에 이웃 목록, 이웃별 최고 전송률, 자기 가용 저장 공간을 넣는다. TC에는 가용 저장 공간과 목적지별 EPTT를 넣는다. TC의 2홉 Hello 정보는 정식본에서 찾지 못함. | 부분 일치 (Hello는 일치, TC의 2홉 정보는 없음) |
| 평가 도구 (ns-2, ORBIT) | ns-2 시뮬레이션과 ORBIT 테스트베드 (확장판 p.7, p.9-11) | ns-2 시뮬레이션 (p.2), ORBIT 테스트베드 개념 증명 (p.3). | 일치 |
| 시뮬레이션 구성 | 확장판: 10노드 선형, 25노드 정적 메쉬, 25노드 TLW DTN, 25노드 Manhattan, 12노드 테스트베드 (p.8-11) | 정식본: 10노드 선형 (p.2), 25노드 TLW DTN (p.3), 12노드 멀티홉 테스트베드 (p.3). 정적 메쉬와 Manhattan 시나리오는 없다. | 부분 일치 |
| 17.8%, 18% (정적 메쉬, 확장판 p.8) | 확장판 p.8 | 정식본에 정적 메쉬 시뮬레이션이 없어 해당 수치도 없다 (p.2-3). | 불일치 (정식본에 없음) |
| 89.66%, 79.17% (DTN 전달률) | 확장판 Table III (p.9) | 정식본 Table III (p.3): OLSR 72.34와 66.67, STAR 89.66과 79.17 (평균 도착 간격 10초와 50초). | 일치 |
| DTN 처리량 1.70과 1.59 Mbps | 확장판 Table III (p.9) | 정식본 Table III (p.3)은 파일 전달률과 파일 지연만 싣는다. 처리량은 원문에서 찾지 못함. | 불일치 (정식본에 없음) |
| 선형 토폴로지 처리량 0.548과 0.897 Mbps (도착 간격 10초) | 확장판 p.8 | 정식본 Table II (p.2). 표 추출 순서상 OLSR 열이 먼저다. | 일치 (표 추출 순서 기준) |
| 초록의 처리량 향상 (확장판 40-50%) | 확장판 초록 p.1 | 정식본 초록 (p.1)은 OLSR 대비 처리량 20% 향상과 DTN 파일 20% 증가를 말한다. 40-50%는 없다. | 불일치 |
| ORBIT 테스트베드 피크 처리량 25% | 확장판 초록 | 정식본 초록 (p.1)의 25% 문장과 일치. | 일치 |
| 테스트베드 STAR 약 20 Mbps, TCP 약 3 Mbps | 확장판 p.10 | 정식본 p.3은 그림 5에서 오프로드 대 처리량을 보인다고만 쓰며, 수치는 원문에서 찾지 못함. | 불일치 (정식본에 없음) |
| 판정 시 저장 여유 지표 | 확장판: 하류 가용 공간 비율이 γ 이상이어야 함 | 정식본 p.2: 하류 최소 가용 공간이 γ보다 커야 함. | 일치 |

## 정식본 원문 인용

- "that uses a two-dimensional routing cost metric and storage" (p.1)
- "show that STAR achieves 20% higher throughput compared" (p.1)
- "25% higher peak throughput compared to" (p.1)
- "STAR uses the Optimized Link State Routing protocol" (p.2)
- "with additional ﬁelds in the messages" (p.2)
- "is within ±β × ste, it is a candidate forwarding path." (p.2)
- "greater than a threshold γ." (p.2)
- "Moving average window size" (p.2)
- "File deliver fraction" (p.3)
- "make store or forward routing decision. Through extensive" (p.4)

## 검증 기록
| 날짜 | 항목 | 방법 | 결과 |
|---|---|---|---|
| 2026-12-15 | 정식본 원문 인용 | 정식본 추출본에서 문자열과 쪽 번호를 기계 대조 | 10개 모두 해당 쪽에서 확인. 1차 실패 1개는 줄바꿈 때문이어서 한 줄 안의 문구로 바꾼 뒤 통과 |
| 2026-12-15 | 항목별 대조 | 정식본 추출본 1-4쪽 전문 읽기와 키워드 검색(consecutive, one hop, static, Manhattan, two indicators 등) | 확장판에만 있는 문장은 정식본에서 찾지 못함 |
