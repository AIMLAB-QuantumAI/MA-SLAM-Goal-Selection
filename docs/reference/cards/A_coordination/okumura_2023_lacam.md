# LaCAM: Search-Based Algorithm for Quick Multi-Agent Pathfinding

## 서지
- 저자: Keisuke Okumura (원문과 Crossref 일치)
- 제목: LaCAM: Search-Based Algorithm for Quick Multi-Agent Pathfinding
- venue(학술지·학회 전체 이름): Proceedings of the AAAI Conference on Artificial Intelligence (Crossref)
- 연도 / 권(호) / 쪽 / 월: 2023 / 37(10) / 11655--11662 / 2023-02 (학회 개최월. Crossref의 2023-06-26은 온라인 게재일). 개최지 Washington, DC, USA, 2023-02-07~14
- DOI 또는 arXiv ID: 10.1609/aaai.v37i10.26377 (Crossref에서 제목 일치). arXiv:2211.13432v1 [cs.AI], 2022-11-24 (원문 표기)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/LaCAM - Search-Based Algorithm for Quick Multi-Agent Pathfinding.pdf, 텍스트 C:/AIMLAB/thesis/raw/LaCAM - Search-Based Algorithm for Quick Multi-Agent Pathfinding.md. 서지 출처: https://api.crossref.org/works/10.1609/aaai.v37i10.26377 , 개최지와 일자: https://ojs.aaai.org/index.php/AAAI/issue/view/557 (웹 검색 결과 요약으로 확인)
- 원문 형태: arXiv 선공개본. 증거: 원문 p.1 하단 "arXiv:2211.13432v1 [cs.AI] 24 Nov 2022". 아래 쪽 번호는 이 선공개본의 쪽 번호이며 AAAI 쪽(11655--11662)이 아니다.

## 문제 정의
수천 대에 이르는 에이전트가 있는 MAPF에서 계획 시간 제한이 있는 실시간 상황은 최적 알고리즘이 다루지 못하므로 빠른 준최적 알고리즘이 필요하다는 문제의식이다(p.1 Introduction). 완전성(풀 수 있는 인스턴스에서 해를 반환하고, 아니면 없음을 보고)을 보장하면서 빠르게 푸는 알고리즘을 제안한다.

## 해결 방법과 핵심 아이디어
- LaCAM은 2단계 탐색이다. 하위 단계는 에이전트 위치에 대한 제약을 탐색하고, 상위 단계는 하위 단계가 지정한 제약을 따르는 전체 에이전트 위치(configuration)의 시퀀스를 탐색한다(p.1 초록). 상위 단계의 각 노드는 처음에 후속 configuration을 하나만 만들고 필요할 때 점진적으로 더 만든다(Conclusion의 "Why is LaCAM quick?"). 하위 단계는 너비 우선 탐색, 상위 단계는 깊이 우선 형태의 Algorithm 1이다(Sec. 3).
- 후속 configuration 생성에는 PIBT 같은 기법을 쓸 수 있고 실험 구현은 PIBT를 사용한다(Sec. 3, p.4). 초기 상위 노드의 에이전트 순서는 시작과 목표의 거리 내림차순이다.

## 성능 기여
- 작은 난해 인스턴스(Luna and Bekris 2011의 인스턴스, Table 1): 실행 시간 제한 10초, 비결정성 때문에 시드를 바꿔 5회 실행. 저자는 기준 방법 대부분이 일부 인스턴스에서 실패했지만 LaCAM은 시드와 무관하게 모두 풀었고 SOC 품질은 PP, EECBS, LNS2보다 나쁘다고 쓴다(Sec. 4.2, p.6).
- MAPF 벤치마크(Stern et al. 2019): 12개 격자, 격자마다 "random scenarios" 25개, 에이전트 수를 50씩 늘려 최대까지, 제한 30초, 설정마다 5회 실행. 대부분 시나리오에서 PP, OD, EECBS, LNS2보다 성공률과 실행 시간이 앞서고 해 품질은 희생한다고 보고(Sec. 4.3, Fig. 2, p.6). 32 x 32 격자 20% 장애물에서 400대 인스턴스를 모두 풀었고 중앙값 실행 시간이 1초라고 서술(p.1).
- 확장성: 에이전트 최대 10,000대까지 실험하며 수십 초 안에 풀었다고 보고(Conclusion, Sec. 4의 확장성 실험).

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 해 품질(SOC)이 짧은 계획 수평선 때문에 일부 기준 방법보다 나쁘다(Sec. 4.2). random-64-64-20과 warehouse-20-40-10-2-1 같은 일부 격자에서 성능이 낮았고, 원인으로 폭이 1인 좁은 복도에서 두 에이전트가 자리를 바꿔야 하는 상황을 지목하며 적대적 인스턴스에서 상위 탐색 반복 횟수가 에이전트 2, 4, 6대에서 각각 128, 23,907, 287,440이라고 보고한다(Sec. 4.4, Table 2).
- 원문에서 찾지 못함: 통신 모형, 패킷 손실, 지연, 부분 관측에 대한 논의.

## 본 연구와의 관련성 및 차별점
- 열린 질문 1에 관련된다(추정). 에이전트의 목표는 문제 입력으로 고정되고, 충돌은 configuration 탐색에서 해소된다. 좁은 복도의 교착이 약점으로 분석된 점은 우리 통로 우선권이 다루는 상황과 대응되는 것으로 보인다(추정).
- 우리 연구의 "남은 경로 순 다음 칸 예약"과 LaCAM 하위 단계의 작동 방식이 유사한지는 이 카드에서 검증하지 않았다.

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지(저자, 제목, venue, 권호, 쪽, 연도, DOI) | 위 서지 | 확인됨 | Crossref |
| 월 | June | 수정 | June은 Crossref 온라인 게재일(2023-06-26). 학회 개최월은 2023년 2월(AAAI-23, 2월 7~14일, Washington, DC) |
| 원문 형태 | 게재본 | 수정 | 원문 p.1에 arXiv:2211.13432v1 표기 |
| "수백에서 수천 대", 실시간 | 있음 | 확인됨 | p.1 |
| 상위 DFS, 하위 BFS | 있음 | 수정 | 상위는 depth-first 형태, 하위는 breadth-first(Sec. 3). 상위/하위 설명 문장을 원문대로 교체 |
| "PIBT의 원리를 휴리스틱으로 활용, 이전 에이전트가 다른 행동을 하도록 강제" | 있음 | 수정 | 원문은 PIBT를 후속 configuration 생성 기법의 하나로 쓴다고만 서술 |
| Table 1, 5회 시드 100% | 있음 | 수정 | 10초 제한, 5회 실행, 모두 풀었음은 확인됨. 쪽 번호는 선공개본 p.6 |
| "PP, EECBS, LNS2가 실패한 인스턴스" | 있음 | 확인됨 | Sec. 4.2 "most baseline methods failed several instances" |
| 12개 격자, 30초, 400~1,000대 | 있음 | 수정 | 12개 격자, 30초는 확인됨. "400~1,000대"는 근거 없음(에이전트 수는 50씩 증가하여 최대까지) |
| "random-32-32-20 400대" | 있음 | 확인됨 | p.1, Sec. 4.3 |
| "초 단위 이하의 탐색 시간" | 있음 | 삭제 | 근거 줄 없음. 400대 중앙값 1초만 확인 |
| 한계: SOC 품질 | 있음 | 확인됨 | Sec. 4.2 |
| 한계: 좁은 복도 | 카드에 없음 | 수정(추가) | Sec. 4.4, Table 2 |
| "중앙집중, 완전 통신, 패킷 손실 내성 없음" | 단정 | 수정 | 통신 논의 없음으로 완화 |
| 관련성 칸 단정 | 단정 | 수정 | 추정 표기, 유사성 주장은 미검증으로 표시 |
| 확인 수준 | 원문 확인 | 확인됨 | 유지 |
