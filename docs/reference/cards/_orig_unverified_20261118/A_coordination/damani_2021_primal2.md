# PRIMAL2: Pathfinding via Reinforcement and Imitation Multi-Agent Learning - Lifelong

## 서지
- 저자: Mehul Damani, Zhiyao Luo, Emerson Wenzel, Guillaume Sartoretti
- 제목: PRIMAL2: Pathfinding Via Reinforcement and Imitation Multi-Agent Learning - Lifelong
- venue(학술지·학회 전체 이름): IEEE Robotics and Automation Letters
- 연도 / 권(호) / 쪽 / 월: 2021 / 6(2) / 2666--2673 / April 2021
- DOI 또는 arXiv ID: 10.1109/LRA.2021.3062803
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/PRIMAL2 - Pathfinding via Reinforcement and Imitation Multi-Agent Learning -- Lifelong.pdf (텍스트: C:/AIMLAB/thesis/raw/PRIMAL2 - Pathfinding via Reinforcement and Imitation Multi-Agent Learning -- Lifelong.md)
- 원문 형태: 게재본

## 문제 정의
목표 지점에 도달하자마자 즉시 새로운 작업 목표가 지속적으로 할당되는 평생 다중 에이전트 경로 탐색(Lifelong MAPF, LMAPF) 문제를 다룬다. 특히 실제 물류창고와 같이 장애물과 선반으로 인해 길고 좁은 통로가 복잡하게 얽힌 고도로 구조화된(highly structured) 환경에서, 결합형 및 분리형 전통 플래너가 잦은 온라인 재계획과 과도한 조율 연산으로 인해 확장성을 상실하는 문제를 해결하고자 한다.

## 해결 방법과 핵심 아이디어
PRIMAL 프레임워크를 구조화된 복도 환경과 LMAPF 과제에 맞추어 확장한 분산 강화학습 프레임워크 PRIMAL2를 제안한다 (Section III-V, pp. 2667-2670).
1. 국소 관측 공간 확장 (11x11 FOV): 기존 4채널에 더해 최단 경로 거리 맵(Path Length Map), 단일 에이전트 A* 기반 미래 위치 예측 맵(A* Map), 그리고 통로의 방향과 끝점을 나타내는 델타 맵(Delta Map: dX, dY)과 통로 내 다른 로봇의 재실 여부를 나타내는 블로킹 맵(Blocking Map)을 추가하였다 (Fig. 3, p. 2668).
2. 통로 협약(Corridor Conventions) 학습: 긴 통로 진입 전에 반대편에서 진입하는 에이전트가 있는지 블로킹 맵으로 확인하고, 진입 지점에서 일시 정지하여 상대 로봇이 통로를 완전히 빠져나올 때까지 대기해주는 통로 통행 우선 협약을 학습하도록 보상 및 모방 훈련을 설계하였다.
3. 무한 루프 억제: 에이전트가 동일 영역을 맴도는 루핑 행동을 감지하고 억제하는 손실 항목을 강화하였다.

## 성능 기여
원샷 MAPF 벤치마크(Section VI-A, Fig. 4, p. 2671)에서 256대 이상 대규모 에이전트 조건 시 중앙 집중식 최신 플래너(CBSH-RCT, ODrM*)를 성공률 면에서 상회하였으며, 최대 2,048대 에이전트까지 확장 가능한 실시간 온라인 추론을 달성하였다.
95% 성공률 기준 완화 메트릭 평가 시 에이전트 수가 2,048대로 증가해도 성공률 저하가 거의 발생하지 않는 강건성을 보였다.
Lifelong MAPF 물류창고 환경(Section VI-B, Fig. 5, p. 2672)에서 RHCR(Rolling-Horizon Collision Resolution) 및 PIBT 계열과 비교하여 실시간 재계획 속도를 유지하면서 대등하거나 우수한 작업 처리량(throughput)을 기록하였다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 분산 학습 정책의 불완전성으로 인해 소수의 에이전트가 좁은 공간에서 무한 루프나 교착(undesirable looping behaviour)에 빠져 100% 완전 성공률 메트릭에서는 성공률이 점진 하락하며, 중앙 집중식 플래너 대비 경로 길이가 유의미하게 길어진다 (Section VI, p. 2671).
원문 검토 기반 한계: 정적인 통로 구조 분석에 의존하며, 통로 끝점 정보를 구성하기 위해 맵 토폴로지에 대한 사전 지식이 요구된다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절의 열린 질문 1번(통로 우선권 및 예약 규칙과의 관계)에 매우 밀접한 대응 논문이다.
(a) 목표 양보 규칙 대응: 목표에 도착하면 새로운 목표가 지속 할당되는 LMAPF 구조이지만, 로봇 간 경로 경합 시 목표 자체를 교환하거나 양보하는 절차는 없으며 오직 통로 진입권의 일시적 양보만 다룬다.
(b) 통로나 다음 칸 예약 규칙 대응: 통로 끝점의 블로킹 맵(Blocking map)과 A* 기반 미래 위치 예측 맵을 관측에 명시적으로 투입하여 통로 진입 여부를 제어한다. 이는 본 연구가 사용하는 "통로 우선권(남은 경로 순으로 다음 칸을 예약하고 통로를 선점)" 규칙을 신경망 관측 및 정책 학습으로 구현하려는 시도와 목적이 완전히 동일하다. 본 연구는 이를 명시적 결정 규칙으로 강제하는 반면, PRIMAL2는 관측 텐서 인코딩을 통해 학습에 맡긴다.
(c) 통신 가정: 명시적 무선 패킷 통신은 배제되어 있으나, 통로 내 타 로봇 재실 여부(블로킹 맵)와 상대 로봇의 A* 미래 이동 궤적을 로컬 관측으로 완벽히 취득할 수 있다고 전제한다. 패킷 손실, 전송 대기열, 유한 대역폭 등의 통신 제약은 모델링되지 않았다.