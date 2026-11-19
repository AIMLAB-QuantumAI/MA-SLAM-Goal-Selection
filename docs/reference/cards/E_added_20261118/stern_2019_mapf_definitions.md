# Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks

## 서지
- 저자: Roni Stern, Nathan R. Sturtevant, Ariel Felner, Sven Koenig, Hang Ma, Thayne T. Walker, Jiaoyang Li, Dor Atzmon, Liron Cohen, T. K. Satish Kumar, Eli Boyarski, Roman Barták (로컬 arXiv PDF 첫 쪽 순서와 arXiv 목록 순서가 같고 마지막 두 저자가 Eli Boyarski, Roman Barták이다. Crossref(출판사 등록 정보)는 Roman Barták, Eli Boyarski 순서라서 마지막 두 저자 순서가 다르다. 게재본의 순서는 출판 사이트를 열지 못해 확인하지 못함)
- 제목: Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks (원문 첫 쪽 표기. 로컬 파일명에는 콜론과 쉼표가 없음)
- venue(학술지·학회 전체 이름): Proceedings of the International Symposium on Combinatorial Search (SoCS) (Crossref 확인 서지 기준. 로컬 PDF에는 학회 이름이 인쇄되어 있지 않고 저작권 문구는 "Copyright 2019, Association for the Advancement of Artificial Intelligence")
- 연도 / 권(호) / 쪽 / 월: 2019 / 10권 1호 / 151--158쪽 / 월 확인하지 못함 (권, 호, 쪽은 Crossref 기준이다. Crossref의 issued 날짜는 2021-09-01로 AAAI OJS 온라인 게시일이며 개최 연도가 아니다. 개최 연도 2019는 arXiv 목록의 주석 "Accepted to SoCS 2019: The 12th Annual Symposium on Combinatorial Search"와 원문 저작권 문구 "Copyright 2019"로 확인했다. 개최 월은 확인하지 못함. arXiv 제출일은 19 Jun 2019)
- DOI 또는 arXiv ID: DOI 10.1609/socs.v10i1.18510 (Crossref 확인 서지), arXiv:1906.08291 (로컬 PDF 첫 쪽 "arXiv:1906.08291v1 [cs.AI] 19 Jun 2019")
- 확인 수준: 원문 확인 (arXiv v1 전체. 그림 1~6은 텍스트 설명만 읽고 이미지는 열지 않음)
- 확인한 파일 또는 URL: `C:\AIMLAB\thesis\raw\Multi-Agent Pathfinding Definitions Variants and Benchmarks.md` (PDF 원본은 `C:\AIMLAB\archive\papers\` 동명 파일). 독립 검증(2026-11-18)에서 PDF를 다시 추출해 대조했고 Crossref(`https://api.crossref.org/works/10.1609/socs.v10i1.18510`)와 arXiv 목록(`https://arxiv.org/abs/1906.08291`)을 열었다. AAAI OJS 페이지는 봇 확인 화면에 막혀 열지 못했다.
- 원문 형태: arXiv 선공개본(v1). 증거 줄: 첫 쪽 왼쪽 가장자리 "arXiv:1906.08291v1 [cs.AI] 19 Jun 2019". 학회 머리글과 SoCS 쪽 번호가 없다. 아래 쪽 번호는 arXiv 문서의 쪽 번호(1~8쪽)이며 SoCS 쪽(151~158)이 아니다. 게재본과 내용이 같은지 이 카드는 확인하지 못했다.

## 문제 정의
MAPF 논문마다 에이전트에 대한 가정(같은 길을 동시에 지날 수 있는지 등)과 목적함수(makespan, sum of costs)가 암묵적이거나 비형식적으로 서술되어, 비교 기준 설정과 관련 논문 찾기가 어렵다는 문제를 다룬다 (초록, 절 1, 쪽 1). 이 논문은 통일된 용어를 제안하고 벤치마크를 소개하는 것을 목적으로 하며 알고리즘 조사(survey)가 아니라고 스스로 밝힌다 (쪽 1).

## 해결 방법과 핵심 아이디어
- 고전 MAPF의 정의: 무방향 그래프 G=(V,E), 출발 s, 목표 t로 이루어진 ⟨G,s,t⟩, 이산 시간, 에이전트마다 wait 또는 move 행동 (절 2, 쪽 1~2).
- 충돌 유형(절 2.1, 그림 1, 쪽 2): vertex conflict(같은 시각 같은 정점), edge conflict(같은 시각 같은 간선을 같은 방향으로 이동), following conflict(한 에이전트가 직전 시각에 다른 에이전트가 있던 정점으로 이동), cycle conflict(여러 에이전트가 같은 시각에 순환 형태로 이동), swapping conflict(두 에이전트가 자리를 맞바꿈, 문헌에서 edge conflict라 부르기도 함). 금지하면 허용되는 범위가 줄어드는 포함 관계(예: vertex 충돌을 금지하면 edge 충돌도 금지됨, following 충돌을 금지하면 cycle과 swapping도 금지됨)를 서술. 탐색 기반 MAPF 연구 대부분은 swapping을 금지하고 following은 허용하며, 일부 컴파일 기반 연구와 MAPF를 pebble motion 문제로 보는 모든 연구는 following도 금지한다고 서술 (쪽 2).
- 목표 도달 후 행동(절 2.2, 쪽 2~3): stay at target(모두 도착할 때까지 목표에 머묾) 대 disappear at target.
- 목적함수(절 2.3, 쪽 3): makespan(max |π_i|), sum of costs(Σ|π_i|, flowtime이라고도 함). 목표에 머무는 대기를 비용에 어떻게 세는지의 관행도 서술.
- 고전 MAPF를 넘는 변형(절 3, 쪽 3~4): 가중 그래프(2k이웃 격자, 유클리드 공간), 가능성 규칙(robustness 규칙으로 k-robust, 지연 확률, formation 규칙으로 통신 연결 유지 포함), 큰 에이전트·운동학 제약, 과업과 에이전트 구조(anonymous, colored, online MAPF의 warehouse 모형과 intersection 모형).
- 벤치마크(절 4, 쪽 4~6): 지도 유형(DAO, 열린 N×N, 무작위 장애물 격자, 창고 격자), 출발·목표 지정 방식(random, clustered, designated), 격자 기반 MAPF 벤치마크 24개 지도(도시, DAO·DAO2, 열린 격자, 미로, 방 지도, 표 1)와 각 지도 25개 시나리오, 시나리오당 최대 1,000개 출발·목표 쌍. 사용법은 에이전트를 순서대로 하나씩 추가하며 알고리즘이 푸는 최대 에이전트 수를 보고하는 것. Asprilo 창고 시뮬레이션 프레임워크도 소개 (쪽 6).

## 성능 기여
자체 알고리즘의 성능 주장은 없다. 보고한 것은 벤치마크 난이도 확인용 기준선 하나뿐이다.
- 기준선 실험 (절 4.3, 표 1, 쪽 6): ICBS를 시간 제한 30초로 24개 지도 전체에서 실행. 설정은 4이웃 격자, edge·vertex·swapping 충돌 금지, following·cycle 충돌 허용, 목적함수 sum of costs, 목표 도달 후 stay at target. 표 1의 "Solved"는 해결한 문제 수이고 "Min"과 "Max"는 지도의 25개 시나리오 중 ICBS가 해결한 에이전트 수가 가장 작았던 시나리오와 가장 컸던 시나리오의 값이다 (쪽 6). 지도마다 보고됨. 예: brc202d(481×530)는 Min 2, Max 22(본문 서술, 쪽 6), 표에서 읽은 예로 empty-8-8은 Solved 528, Min 18, Max 25, random-32-32-20은 Solved 862, Min 15, Max 46. 저자는 해결한 문제 수가 많지만 못 푼 문제도 많아 벤치마크가 현대 MAPF 해법에 도전이 된다고 서술 (쪽 6). 반복·시드와 통계 보고는 없고 시나리오 단위 최대 해결 에이전트 수만 보고함.

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 제시한 충돌 정의가 가능한 모든 충돌의 완전한 집합이 아니고 (쪽 2), 제시한 목적함수가 전부가 아니며 (쪽 3), 벤치마크가 완벽하지 않고 편향이 있을 수 있어 사용과 연구로 발견·교정되기를 기대한다고 서술 (쪽 1).
- 원문을 읽고 판단한 것: 원문에서 에이전트 간 통신 모형, 지도가 미지인 탐색 설정, 학습 기반 해법 평가에 대한 서술은 찾지 못했다(8쪽 전체 대조). 통신과 가장 가까운 항목은 통신 링크 유지를 요구하는 formation 규칙을 예로 든 한 문장이다 (절 3.2, 쪽 4). 불확실성과 관련해서는 지연 확률이 알려진 경우의 robustness 규칙을 언급한다 (절 3.2, 쪽 4).

## 본 연구와의 관련성 및 차별점
관련 열린 질문: 1(조율 규칙과 MAPF의 용어·충돌 정의 정리에 쓰임). 2와 3과는 직접 관련이 약함.
- (a) 목표 양보·재선택: 이 논문의 변형 정리에서 목표를 고르는 문제와 가장 가까운 것은 anonymous MAPF와 colored MAPF(목표를 에이전트에 일대일로 배정하는 변형)와 online MAPF(목표 완료 후 새 과업)이다 (절 3.4, 쪽 4). 겹침을 감지해 한 쪽이 목표를 다시 고르는 규칙은 서술하지 않음.
- (b) 통로·다음 칸 예약: 충돌 유형 정의(vertex, swapping, following 등)는 다음 칸 예약 규칙이 어떤 충돌을 막는지 말할 때 쓸 수 있는 용어다 (절 2.1). 추정: 한 단계 다음 칸 예약은 vertex 충돌과 swapping 충돌을 막는 규칙으로 서술할 수 있으나, 본 연구 규칙이 following, cycle 충돌을 허용하는지 여부는 이 카드에서 판단하지 않았다.
- (c) 통신 가정: 다루지 않는다. 정의 논문이며 에이전트 간 통신 모형이 없다. formation 규칙 예시로 통신 링크 유지를 언급하는 한 문장이 있다 (쪽 4). 따라서 통신 모형 수준 분류에 해당하지 않는다.
- 이 카드의 정의는 본 연구가 MAPF 용어로 자신의 설정(탐색, 연결 성분 단위 공유)을 기술할 때 비교 기준으로 쓸 수 있다. 본 연구의 설정이 이 정의에 들어맞는지는 단정하지 않는다.

## 검증 기록 (2026-11-18, 독립 검증)
원문(PDF를 `get_text(sort=True)`로 다시 추출), Crossref, arXiv 목록을 열어 대조했다. 표 1(쪽 6)은 PNG로 렌더링해 셀 값을 눈으로 확인했다. 검사한 주장 20개 중 확인됨 15, 수정 3, 삭제 0, 확인하지 못함 2이다. 수정 외에 표 1의 Min과 Max 열의 정의를 원문 쪽 6에서 찾아 보강했다.

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 제목과 저자 12명의 철자 | 원문 첫 쪽 순서(마지막 두 저자 Boyarski, Barták) | 확인됨 | PDF 첫 쪽, `arxiv.org/abs/1906.08291` 저자 목록(같은 순서) |
| 저자 순서 | Crossref 순서(Barták, Boyarski)와 다름, 최종 서지 재확인 필요 | 확인하지 못함 | Crossref `api.crossref.org/works/10.1609/socs.v10i1.18510`는 Barták, Boyarski 순서이고 arXiv는 반대이다. 게재본이 어느 쪽인지는 AAAI OJS가 봇 확인 화면에 막혀 열지 못했다 |
| venue, 권(호), 쪽 | Proceedings of the International Symposium on Combinatorial Search, 10권 1호, 151--158 | 확인됨 | Crossref(container-title, volume 10, issue 1, page 151-158). 참고로 Atzmon 등(2020, JAIR)의 참고문헌 목록은 쪽을 151–159로 적었다 |
| 연도 | "2019 (Crossref 확인 서지 기준)" | 수정 | Crossref의 issued는 2021-09-01(OJS 온라인 게시일)이고 개최 연도를 주지 않는다. 2019는 arXiv 목록 주석 "Accepted to SoCS 2019: The 12th Annual Symposium on Combinatorial Search"와 원문 첫 쪽 "Copyright 2019"로 확인했다. 근거 출처를 바로잡음 |
| 개최 월 | 월 확인하지 못함 | 확인하지 못함 | 월을 적은 원문 또는 출처를 열지 못함. 카드의 기존 표기를 유지 |
| 원문 형태 | arXiv v1 선공개본, "arXiv:1906.08291v1 [cs.AI] 19 Jun 2019", 학회 머리글 없음 | 확인됨 | PDF 첫 쪽 |
| 문제 정의 | 가정과 목적함수가 암묵적이라 비교와 문헌 탐색이 어려움, 알고리즘 조사가 아님 | 확인됨 | 초록, 절 1(쪽 1) |
| 충돌 유형 5가지와 포함 관계 | vertex, edge, following, cycle, swapping, 금지 시 포함 관계, swapping을 edge conflict라 부르기도 함 | 확인됨 | 절 2.1, 그림 1(쪽 2) |
| 알고리즘 계열별 following 관행 | "컴파일 기반과 pebble motion 계열은 following도 금지" | 수정 | 원문은 "Some work on compilation-based ... as well as all work that consider MAPF as a pebble motion problem"이다(쪽 2). 컴파일 기반은 일부 연구이고 pebble motion은 모든 연구이다. 탐색 기반은 "Most work"라서 "대부분"으로 고침 |
| 목표 도달 후 행동과 목적함수 | stay at target 대 disappear at target, makespan, sum of costs(flowtime) | 확인됨 | 절 2.2, 2.3(쪽 2~3) |
| 변형 정리(절 3) | 가중 그래프, 가능성 규칙(k-robust, 지연 확률, formation, 통신 링크 유지 예), 큰 에이전트, 운동학 제약, anonymous, colored, online MAPF의 warehouse와 intersection 모형 | 확인됨 | 절 3.1~3.4(쪽 3~4) |
| 벤치마크 구성 | 지도 유형 4가지, 지정 방식 random, clustered, designated, 24개 지도, 지도당 25 시나리오, 시나리오당 최대 1,000쌍 | 확인됨 | 절 4.1~4.3(쪽 5~6) |
| 사용법과 Asprilo | 에이전트를 하나씩 추가하며 최대 해결 에이전트 수 보고, Asprilo 소개 | 확인됨 | 절 4.3(쪽 6) |
| 기준선 실험 설정 | ICBS, 30초, 4이웃, edge·vertex·swapping 금지, following·cycle 허용, sum of costs, stay at target | 확인됨 | 절 4.3(쪽 6) |
| 표 1 수치 | brc202d Min 2 Max 22, empty-8-8 Solved 528 Min 18 Max 25, random-32-32-20 Solved 862 Min 15 Max 46 | 확인됨 | 쪽 6 PNG 렌더링 |
| 저자가 밝힌 한계 | 충돌 정의와 목적함수가 완전하지 않음, 벤치마크 편향 가능성 | 확인됨 | 쪽 1, 쪽 2, 쪽 3 |
| 원문을 읽고 판단한 한계 | "통신 모형, 연결 제약, 관측 부분성은 범위에 없다", "학습 기반 해법 평가 서술 없음" | 수정 | 범위에 없다는 단정을 원문 8쪽 전체에서 서술을 찾지 못했다는 형태로 낮춤. 통신 링크 유지 formation 규칙 한 문장(쪽 4)과 지연 확률 robustness 규칙 언급(쪽 4)을 함께 적음 |
| 관련성 (a) | anonymous, colored, online MAPF가 가장 가까움, 목표 재선택 규칙 서술 없음 | 확인됨 | 절 3.4(쪽 4) |
| 관련성 (b) | 충돌 용어를 쓸 수 있음, following·cycle 허용 여부는 판단하지 않음 | 확인됨 | 절 2.1. 카드가 "추정"으로 표시했고 유지 |
| 관련성 (c) | 통신 모형 없음, formation 규칙 한 문장 | 확인됨 | 절 3.2(쪽 4) |
| 최종 확인 수준 | 원문 확인(arXiv v1) | 유지 | 근거 없는 수치 없음. 수정 3건은 출처 귀속 정정과 단정 완화이고 서지 두 항목은 확인하지 못함으로 남김 |
