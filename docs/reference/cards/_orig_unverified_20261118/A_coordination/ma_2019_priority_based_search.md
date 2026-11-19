# Searching with Consistent Prioritization for Multi-Agent Path Finding

## 서지
- 저자: Hang Ma, Daniel Harabor, Peter J. Stuckey, Jiaoyang Li, Sven Koenig
- 제목: Searching with Consistent Prioritization for Multi-Agent Path Finding
- venue(학술지·학회 전체 이름): Proceedings of the AAAI Conference on Artificial Intelligence
- 연도 / 권(호) / 쪽 / 월: 2019 / 33(01) / 7643--7650 / July 2019
- DOI 또는 arXiv ID: 10.1609/aaai.v33i01.33017643
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/Searching with Consistent Prioritization for Multi-Agent Path Finding.pdf (텍스트: C:/AIMLAB/thesis/raw/Searching with Consistent Prioritization for Multi-Agent Path Finding.md)
- 원문 형태: 게재본

## 문제 정의
기존 우선순위 다중 에이전트 경로 탐색(Prioritized MAPF) 알고리즘들은 경험적 휴리스틱(예: 경로가 긴 로봇 우선, 무작위 우선순위 등)을 사용하여 사전에 모든 에이전트의 전체 우선순위 순서(total priority ordering)를 고정한다. 그러나 고정된 우선순위는 특정 순서에서 교착이 발생할 경우 해결 불가능한 실패로 이어지며(불완전성), 해의 최적성(Sum of Costs 또는 Makespan)이 크게 저하되는 한계가 있다.

## 해결 방법과 핵심 아이디어
사전에 전체 우선순위를 고정하지 않고, 충돌 기반 탐색(CBS) 프레임워크와 결합하여 부분 우선순위 순서(partial priority ordering) 공간을 조합적으로 체계 탐색하는 2계층 알고리즘인 PBS(Priority-Based Search)를 제안한다 (Section 4, pp. 7646-7647).
1. 고수준 우선순위 트리(Priority Tree, PT): 고수준 노드는 부분 우선순위 관계 집합을 유지한다. 두 에이전트 간 충돌이 발생하면, 에이전트 i가 상위인 경우와 에이전트 j가 상위인 경우로 분기하여 트리를 확장한다.
2. 저수준 탐색(Low-level Search): 고수준에서 결정된 부분 우선순위를 위상 정렬(topological sorting)하고, 상위 에이전트의 계획된 경로를 시공간 장애물로 간주하여 하위 에이전트의 경로를 깊이 우선 탐색으로 재계획한다.
3. 이론적 분석: 우선순위 계획이 갖는 완전성 및 최적성의 한계를 수학적 정리(Theorems 1-6)로 공식 규명하였다 (Section 3, pp. 7644-7646).

## 성능 기여
32x32 빈 격자, 10% 장애물 격자 및 Dragon Age 게임 맵(brc202d, den520d 등)에서 1분 제한 시간 내 벤치마크 평가를 수행하였다 (pp. 7648-7649).
성공률: 고정 우선순위를 사용하는 변종들(FIX, LH: longest path first, SH: shortest path first)이 에이전트 수 증가에 따라 실패율이 급증하는 반면, PBS는 거의 100%에 달하는 월등한 해결 성공률을 달성하였다.
확장성: 대규모 게임 맵 brc202d에서 최대 600대 에이전트까지 90% 이상의 성공률을 유지하며 확장 가능함을 입증하였다.
해의 품질 및 속도: 최적 플래너인 CBS 대비 실행 시간이 수 자릿수(orders of magnitude) 이상 빠르며, 최적 총 이동 비용 대비 오차(Flowtime ratio)는 1~3% 이내로 최적해에 극히 근접한 해를 산출하였다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 우선순위 순서 공간을 탐색함으로써 고전적 PP의 실패 확률을 대폭 줄였으나, 우선순위 기반 모델 자체가 본질적으로 모든 인스턴스를 풀 수 있는 것은 아니므로 이론적 완전성(completeness)은 여전히 보장되지 않는다 (Theorem 1, 3).
원문 검토 기반 한계: 중앙 집중식 탐색 트리 기반 구조이며, 분산 로봇 환경에서의 비동기 협상이나 통신 제약은 고려하지 않는다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절 열린 질문 1번(우선순위 계획 휴리스틱과 체계적 조율의 차이)에 대한 직접적 비교 기준을 제시한다.
(a) 목표 양보 규칙 대응: 목표는 사전에 고정되어 있으며, 경로 충돌 시 두 에이전트 중 누가 상위 우선순위를 가질 것인가를 고수준 트리에서 분기 탐색한다. 본 연구가 충돌 시 "남은 경로가 긴 로봇이 목표 자체를 양보"하는 단일 고정 휴리스틱을 사용하는 것과 대조적으로, PBS는 우선순위의 역전(i가 먼저 가거나 j가 먼저 가거나)을 트리 분기로 모두 탐색하여 교착을 회피한다.
(b) 통로나 다음 칸 예약 규칙 대응: 상위 우선순위 에이전트가 점유하는 시공간 셀을 하위 에이전트가 절대 점유할 수 없도록 엄격히 예약 배제한다.
(c) 통신 가정: 중앙 집중식 완전 정보 공유를 전제하며, 무선 패킷 통신 손실이나 지연, 단절된 네트워크 그래프는 다루지 않는다.