# Decentralized Multi-Robot Exploration With Probabilistic Peer Intent and Multi-Hop Plan Propagation

## 서지
- 저자: Saurbh Singh Jamwal, Nived Chebrolu, Shivaram Kalyanakrishnan
- 제목: Decentralized Multi-Robot Exploration With Probabilistic Peer Intent and Multi-Hop Plan Propagation
- venue(학술지·학회 전체 이름): arXiv preprint
- 연도 / 권(호) / 쪽 / 월: 2026년 / 9쪽 / 9월
- DOI 또는 arXiv ID: arXiv:2609.22726
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation.md (PDF: archive/papers/Decentralized Multi-Robot Exploration with Probabilistic Peer Intent and Multi-hop Plan Propagation.pdf)
- 원문 형태: arXiv판

## 문제 정의
통신 범위가 제한된 환경에서 분산 다중 로봇 탐색을 수행할 때, 직접 1홉 통신 반경 안에 있는 로봇들끼리만 계획을 공유하면 네트워크 전체로의 정보 확산이 늦어져 다자간 중복 탐색이 발생한다는 문제를 다룬다. 특히 동료 로봇의 계획 궤적을 단순 이산 지점으로 반영하면 경로 지연이나 실행 오차에 취약하므로, 동료의 의도를 공간적 확률장으로 표현하고 시변 애드혹 연결망을 통해 다중 홉(Multi-Hop)으로 전파하는 분산 조율 메커니즘을 해결하고자 한다.

## 해결 방법과 핵심 아이디어
확률적 동료 의도(PPI) 및 멀티홉(MH) 계획 전파 기반 분산 MCTS 프레임워크를 제안한다 (원문 1~5쪽 Section III 및 IV).
1. 확률적 동료 의도(Probabilistic Peer Intent, PPI): 통신으로 수신된 동료의 이동 궤적을 가우시안 공간 확산(spatial spread $\sigma$)을 갖는 연속 확률장으로 변환하여, 로봇의 국소 MCTS 탐색 목적함수에서 해당 영역의 기대 정보 이득을 적응적으로 감쇄시킨다 (Section III-B).
2. 멀티홉(MH) 계획 전파: 통신 범위가 제한되고 연결성이 시변적으로 변하는 환경에서, 수신된 동료의 궤적 메시지를 중계(relay)하여 직접 통신이 불가능한 원거리 동료에게까지 계획을 전파한다 (Section III-C).
3. 의도 페널티 가중치 $\lambda_{PPI}$: 동료 의도와 국소 탐색 이득 사이의 충돌을 완화하기 위해 민감도 가중치를 설계하여 병목 통로에서의 불필요한 회피를 억제한다 (Section IV-F, Table V).

## 성능 기여
Open, Forest, Urban, Tunnel의 4종 시뮬레이션 환경(5대 및 12대 로봇, 10회 독립 실행 평균)과 실제 미지 실내 환경에서의 TurtleBot3 로봇 3대 실기 배치를 통해 기존 DMCE와 비교 평가했다 (원문 5~8쪽 Section V).
1. 통신 페이로드 및 릴레이 비율(Table III, 7쪽): 5대 로봇 기준 직렬화된 ROS 페이로드 속도는 DMCE가 46.61~78.11 kB/s인 반면 PPI+MH는 230.66~342.37 kB/s를 소비했다. 이때 PPI+MH가 처리한 전체 계획 중 26.15~54.15%가 직접 이웃이 아닌 멀티홉 릴레이를 통해 수신되어 원거리 정보 확산 효과를 입증했다.
2. 팀 지식 균일성(Table IV, 7쪽): 95% 탐색 완료 시점($T_{95}$)에서 가장 정보가 부족한 최하위 로봇의 지식(Worst K.)이 Urban 환경에서 76.30%에서 87.86%로 11.56%p 향상되었고, 최우수-최하위 로봇 간 지식 격차(Gap)가 18.66%에서 7.61%로 11.05%p 축소되었다.
3. 실기 검증(원문 8쪽): 물리 TurtleBot3 3대 배치 실험에서 시뮬레이션과 동일한 분산 MCTS, PPI, Multi-hop 통신 스택이 안정적으로 구동됨을 실증했다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 좁은 통로(corridor)나 병목 지형에서는 멀티홉 전파가 과도한 의도 페널티를 유발하여 로봇들이 통로 통과 자체를 기피하는 역효과가 발생할 수 있어, 지형 위상에 따른 적응적 상호작용 제어가 향후 과제다.
원문 검토 기반 한계: 궤적 교환만을 멀티홉으로 전파하고 대용량 점유 격자 지도는 전파하지 않으므로 전역 지도 불일치가 여전히 남는다. 또한 패킷 손실률에 따른 재전송이나 지연 누적 등 네트워크 계층의 세부 오버헤드는 고려되지 않았다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절의 열린 질문 1번(조율 규칙과 계획 공유 범위) 및 3번(통신 제약 하 조율 설계)과 직결된다.
(a) 통신 모형 수준: 통신 반경 제약($r_{comm}$) 및 시변 애드혹 연결망 하에서의 멀티홉(Multi-Hop) 패킷 릴레이 전송 모형이다. 물리 패킷 손실률이나 재전송 제어 스택은 없다.
(b) 강건성 획득 계층: 계획 및 의도 공유 계층이다. 확률적 공간 의도 필드(PPI)와 멀티홉 궤적 확산을 통해 국소 통신 단절을 극복한다.
(c) 링크 속도·손실의 단계적 열화 평가 여부: 전송률이나 손실률의 단계적 열화 평가는 수행하지 않았다. 릴레이 수신 비율과 페이로드 대역폭 소비량, 최하위 로봇의 지식 도달률을 측정했다 (Table III, IV).
본 연구와의 차별점: Jamwal et al.은 통신 범위 밖의 동료에게도 멀티홉으로 계획을 중계하는 반면, 본 연구는 동일 연결 성분(connected component) 안에서만 정보를 교환하는 엄격한 파티션 모델을 취한다. 본 연구의 목표 양보 및 통로 우선권 규칙이 같은 연결 성분 내에서만 공유된 계획을 쓸 때의 유효 범위 한계를 규명하는 핵심 비교 대상이다.