# LaCAM: Search-Based Algorithm for Quick Multi-Agent Pathfinding

## 서지
- 저자: Keisuke Okumura
- 제목: LaCAM: Search-Based Algorithm for Quick Multi-Agent Pathfinding
- venue(학술지·학회 전체 이름): Proceedings of the AAAI Conference on Artificial Intelligence
- 연도 / 권(호) / 쪽 / 월: 2023 / 37(10) / 11655--11662 / June 2023
- DOI 또는 arXiv ID: 10.1609/aaai.v37i10.26377
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/LaCAM - Search-Based Algorithm for Quick Multi-Agent Pathfinding.pdf (텍스트: C:/AIMLAB/thesis/raw/LaCAM - Search-Based Algorithm for Quick Multi-Agent Pathfinding.md)
- 원문 형태: 게재본

## 문제 정의
자동화 창고 등 대규모 다중 로봇 시스템에서 수백에서 수천 대에 이르는 에이전트에 대해 실시간 시간 제약(planning deadline) 내에 충돌 없는 경로를 빠르게 생성해야 하는 다중 에이전트 경로 탐색(MAPF) 문제를 다룬다. 최적 MAPF 알고리즘이 연산량 폭증으로 수백 대 규모를 다루지 못하는 한계를 극복하고, 준최적이지만 완전성(completeness)을 보장하며 극히 빠른 속도로 해를 도출하는 탐색 알고리즘을 설계하는 것을 목표로 한다.

## 해결 방법과 핵심 아이디어
저자는 2계층 구조의 지연 제약 추가 탐색(Lazy Constraints Addition search, LaCAM)을 제안한다 (Section 3, pp. 11656-11658).
1. 고수준 탐색(High-level): 에이전트 전체의 위치 튜플(전체 형상 configuration) 시퀀스를 깊이 우선 탐색(DFS) 방식으로 빠르게 탐색하여 목표 형상에 도달한다.
2. 저수준 탐색(Low-level): 고수준 노드가 확장될 때, 다음 시점의 에이전트 간 충돌을 방지하기 위한 위치 제약 조건을 너비 우선 탐색(BFS) 방식으로 최소한만 '게으르게(lazily)' 점진 생성한다.
3. 우선순위 상속 메커니즘 접목: 저수준에서 제약을 생성할 때 충돌이 예상되는 에이전트에게 이전 순서의 에이전트가 다른 행동을 취하도록 강제하는 PIBT(Priority Inheritance with Backtracking)의 로컬 조율 원리를 확장 탐색의 휴리스틱으로 활용한다.

## 성능 기여
Luna and Bekris (2011) 복잡 인스턴스 벤치마크(Table 1, p. 11659, 10초 제한)에서 기존 우선순위 계획(PP), EECBS, LNS2가 실패한 인스턴스를 포함하여 5회 무작위 시드 모두 100% 성공률을 달성하였다.
Stern et al. (2019) 표준 MAPF 벤치마크 12개 격자 지도(32x32 무작위 지도, 창고 지도, 방 구조 지도 등, Section 4.3, pp. 11659-11661, 30초 제한)에서 최대 400~1,000대 에이전트에 대해 기존 준최적 알고리즘들(PP, OD, EECBS, LNS2) 대비 압도적인 성공률과 초 단위 이하의 빠른 탐색 시간을 입증하였다. 밀집도가 극히 높은 random-32-32-20 환경의 400대 에이전트 인스턴스도 안정적으로 해결하였다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 빠른 탐색을 위해 짧은 계획 수평선(short planning horizon)과 탐욕적 휴리스틱을 사용하므로, 총 이동 비용(Sum of Costs, SOC) 측면에서 최적해나 고비용 개선 기법 대비 해의 경로 품질이 다소 희생된다 (Section 4.2-4.3).
원문 검토 기반 한계: 중앙 집중식 완전 정보 탐색 구조를 기반으로 하여 전역 맵과 모든 에이전트의 현재 위치를 중앙 시스템이 완전히 동기화하여 알고 있어야 한다. 분산된 로봇 간 패킷 손실이나 통신 단절에 대한 내성은 제공하지 않는다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절의 열린 질문 1번(조율 규칙과 MAPF 알고리즘의 차이)에 중요한 비교 기준을 제공한다.
(a) 목표 양보 규칙 대응: LaCAM의 각 에이전트는 고유한 최종 목표 지점이 고정되어 있으며, 충돌 발생 시 PIBT 메커니즘을 통해 상위 에이전트가 하위 에이전트를 밀어내거나 하위 에이전트가 일시적으로 다른 칸으로 우회/양보할 뿐 목표 자체를 재협상하거나 교환하지 않는다. 본 연구의 목표 양보는 프론티어 탐색 레벨에서 목표 자체를 양보하는 규칙이다.
(b) 통로나 다음 칸 예약 규칙 대응: 저수준 제약 추가 단계에서 다음 타임스텝의 한 칸 단위 위치 예약을 순차적으로 확정하는 방식을 취한다. 본 연구의 "남은 경로 순으로 다음 칸 예약" 규칙은 LaCAM의 저수준 1단계 제약 결정 로직과 목적 및 작동 방식이 매우 유사하지만, LaCAM은 이를 중앙 탐색 트리 백트래킹과 결합하여 완전성을 확보한다는 점이 다르다.
(c) 통신 가정: 중앙 집중식 실시간 계획기로서 무지연, 무손실의 완전 통신을 전제한다. 패킷 수준의 통신 큐, 지연, 부분 연결 그래프 분할 상황은 전혀 고려하지 않는다.