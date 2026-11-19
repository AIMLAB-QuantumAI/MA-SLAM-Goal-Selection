# 내려받기 요청 논문 목록 (_NEED_DOWNLOAD.md)

이 문서는 Phase 1 문헌 조사 클러스터 A (다중 로봇 경로 계획, 우선순위 계획, 목표 조율) 작업 중 로컬 아카이브(archive/papers/)에 원본 PDF가 없어 카드를 만들지 못했으나, 연구 문제 및 TMC 논문 완성을 위해 추가 확보가 필요한 핵심 선행 연구 목록이다.

## 1. Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks
- 전체 제목: Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks
- 저자: Roni Stern, Nathan R. Sturtevant, Ariel Felner, Sven Koenig, Hang Ma, Thayne T. Walker, Jiaoyang Li, Dor Atzmon, Liron Cohen, T. K. Satish Kumar, Roman Bartak, Glenn Wagner
- 연도 / venue: 2019 / Proceedings of the International Symposium on Combinatorial Search (SoCS 2019), pp. 151--158
- DOI 또는 arXiv ID: arXiv:1906.08291 / DOI: 10.1609/socs.v10i1.18512
- 필요 사유: MAPF 분야의 표준 공식 문제 정의, 충돌 유형 분류(vertex/edge conflict), 및 전 세계 표준 벤치마크 맵 스위트의 정의 논문으로, 본 연구의 조율 규칙과 MAPF 표준 분류 간의 공식 비교 기준선 확립에 필수적임.

## 2. Robust Multi-Agent Path Finding and Executions
- 전체 제목: Robust Multi-Agent Path Finding and Executions
- 저자: Dor Atzmon, Roni Stern, Ariel Felner, Glenn Wagner, Roman Bartak, Nathan R. Sturtevant
- 연도 / venue: 2020 / Journal of Artificial Intelligence Research (JAIR), vol. 67, pp. 549--579
- DOI 또는 arXiv ID: 10.1613/jair.1.11744 (arXiv:1907.03784)
- 필요 사유: 실행 중 에이전트의 이동 지연(imperfect execution, delay probability)이 발생할 때 충돌을 방지하는 k-robust MAPF 프레임워크의 정본 논문으로, 본 연구의 무선 패킷 지연 및 전송 큐 지연 상황과의 이론적 결합 분석에 필요함.

## 3. Priority Inheritance with Backtracking for Cooperative Pathfinding
- 전체 제목: Priority Inheritance with Backtracking for Cooperative Pathfinding
- 저자: Keisuke Okumura, Manao Machida, Xavier Défago, Yasumasa Tamura
- 연도 / venue: 2022 / Artificial Intelligence, vol. 310, p. 103752
- DOI 또는 arXiv ID: 10.1016/j.artint.2022.103752 (arXiv:1904.02872)
- 필요 사유: LaCAM 및 최근 실시간 MAPF에서 국소 우선순위 상속(PIBT)을 통해 복도 대치와 교착을 즉각 해소하는 원천 알고리즘으로, 본 연구의 통로 우선권 규칙과의 엄밀한 알고리즘적 비교에 유용함.