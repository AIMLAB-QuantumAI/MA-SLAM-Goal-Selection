# Prioritized Planning Algorithms for Trajectory Coordination of Multiple Mobile Robots

## 서지
- 저자: Michal Čáp, Peter Novák, Alexander Kleiner, Martin Selecký
- 제목: Prioritized Planning Algorithms for Trajectory Coordination of Multiple Mobile Robots
- venue(학술지·학회 전체 이름): IEEE Transactions on Automation Science and Engineering
- 연도 / 권(호) / 쪽 / 월: 2015 / 12(3) / 835--849 / July 2015
- DOI 또는 arXiv ID: 10.1109/TASE.2015.2445780
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/Prioritized Planning Algorithms for Trajectory Coordination of Multiple Mobile Robots.pdf (텍스트: C:/AIMLAB/thesis/raw/Prioritized Planning Algorithms for Trajectory Coordination of Multiple Mobile Robots.md)
- 원문 형태: 게재본

## 문제 정의
대규모 물류창고나 사무실 등에서 자율 이동 로봇 군집의 충돌을 방지하기 위해 널리 사용되는 우선순위 계획(Prioritized Planning, PP) 방식이 본질적으로 불완전(incomplete)하여 특정 교착 상황에서 해를 찾지 못하는 이론적 결함을 해결하고자 한다. 또한 기존 우선순위 계획이 중앙 집중식 구조에 의존하여 단일 장애점(single point of failure)과 연산 병목을 유발하는 문제를 극복하고, 분산 환경에서 비동기적으로 실행 가능한 완전성 보장 다중 로봇 궤적 조율 알고리즘을 구축하는 것을 목표로 한다.

## 해결 방법과 핵심 아이디어
두 가지 핵심 기여를 제시한다 (Section IV-V, pp. 837-844).
1. 개정된 우선순위 계획 (Revised Prioritized Planning, RPP): 상위 로봇이 목표점에 도착했을 때 그 자리에 정적으로 멈춰서 하위 로봇의 진로를 영구적으로 차단하는 문제를 방지하기 위해, 하위 로봇의 통행을 방해할 경우 지정된 안전 대기 구역(parking area / safe endpoint)으로 비켜주는 규칙을 도입하였다. 이를 통해 '잘 구조화된 인프라(well-formed infrastructure)' 그래프 환경에서 우선순위 계획의 완전성(completeness)을 수학적으로 증명하였다 (Section IV, pp. 837-841).
2. 비동기 분산 우선순위 계획 (Asynchronous Decentralized Prioritized Planning, ADPP): 로봇들이 중앙 서버 없이 비동기적 메시지 교환(토큰 패싱 및 궤적 브로드캐스트)을 통해 각자 자신의 궤적을 계획하고, 하위 로봇은 수신된 상위 로봇의 궤적을 동적 장애물로 간주하여 비동기 재계획(asynchronous replanning)을 수행한다 (Section V, pp. 841-844).

## 성능 기여
실제 실내 환경 지도(빈 홀 Empty hall, 사무실 복도 Office corridor, 물류창고 Warehouse)에서 최대 60대 로봇을 대상으로 각 세팅당 25~26개 인스턴스 벤치마크 실험을 수행하였다 (Section VI, Fig. 12, pp. 845-846).
성공률(Coverage): 구조화된 인프라 과제에서 RPP 및 ADPP는 100% 성공률을 달성하여, 기존 고전적 PP와 널리 쓰이는 반응형 충돌 회피 기법인 ORCA가 교착 상태로 실패하는 좁은 복도 및 창고 환경을 완벽하게 해결하였다.
연산 속도: 비동기 분산 ADPP는 각 로봇의 분산 연산 자원을 활용함으로써 중앙 집중식 순차 계획 대비 2~6배의 연산 시간 단축(speed-up)을 달성하였다.
재계획 횟수: 비동기 실행 중 로봇당 평균 재계획 횟수는 1.2~1.8회 수준으로 낮게 유지되어 통신 및 연산 오버헤드가 적음을 입증하였다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: RPP의 완전성 증명은 전용 대기소와 일방통행 등이 정의된 '잘 구조화된 인프라' 조건을 전제하므로, 임의의 미지 개방 공간이나 일반 격자 그래프에서는 여전히 불완전할 수 있다.
원문 검토 기반 한계: 비동기 분산 통신 과정에서 로봇 간 메시지 전달이 유실되지 않는 신뢰성 있는 통신 네트워크를 가정한다. 패킷 손실률이 높거나 링크가 자주 끊기는 열악한 무선 애드혹 네트워크 환경에 대한 명시적 복원 메커니즘은 다루지 않는다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절 열린 질문 1번(우선순위 계획과 조율 규칙의 이론적 관계)에 대한 핵심 답변 근거이다.
(a) 목표 양보 규칙 대응: 로봇의 본래 작업 목표는 고정되어 있으나, 상위 로봇이 목표에 도달한 후 하위 로봇의 진로를 방해할 때 다른 안전 위치(parking area)로 '자리를 양보'하는 규칙을 명시적으로 도입하였다. 이는 본 연구에서 목표가 경합할 때 남은 경로가 긴 로봇이 다른 프론티어 목표 칸으로 '목표를 양보'하는 규칙과 목표 지점에서의 교착 방지라는 수학적 원리가 직결된다.
(b) 통로나 다음 칸 예약 규칙 대응: 상위 로봇이 계획한 시공간 궤적을 하위 로봇이 회피하도록 예약하는 모델을 비동기식으로 구현하였다. 본 연구의 통로 우선권 및 다음 칸 예약 규칙은 ADPP의 시공간 예약 개념을 능동 SLAM의 한 칸 단위 반응형 계획으로 단순화한 분산 특수형에 해당한다.
(c) 통신 가정: 로봇 간 비동기 메시지 패싱(상위 로봇의 궤적 전송)을 사용하지만, 통신 단절이나 패킷 손실이 발생하는 열악한 무선 채널(패킷 큐, 단편화, ACK 손실 등)을 고려하지 않고 메시지가 보장 전달되는 환경을 가정한다.