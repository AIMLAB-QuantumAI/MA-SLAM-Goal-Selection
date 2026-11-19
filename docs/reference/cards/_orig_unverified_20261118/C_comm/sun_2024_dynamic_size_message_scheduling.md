# Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth

## 서지
- 저자: Qingshuang Sun, Denis Steckelmacher, Yuan Yao, Ann Nowé, Raphaël Avalos
- 제목: Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2024년 / 23권 12호 / 15080--15097쪽 / 12월
- DOI 또는 arXiv ID: DOI 10.1109/TMC.2024.3452986 (arXiv:2306.10134v1)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.md (PDF: archive/papers/Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.pdf)
- 원문 형태: arXiv 선공개본 (게재본 서지는 Crossref DOI 대조 확인)

## 문제 정의
대역폭이 제한된 다중 에이전트 강화학습(MARL) 환경에서 기존 통신 방식들은 에이전트에게 고정 크기 바이트를 전송하거나 아예 전송하지 않는 이진 선택(binary choice)만을 강제하여 가용 대역폭을 비효율적으로 사용한다는 문제를 다룬다. 한정된 공유 무선 대역폭 자원 아래에서 각 에이전트의 메시지 중요도에 따라 바이트 단위로 메시지 크기를 동적으로 배분하고 압축함으로써 통신 효율과 협력 성능을 동시에 극대화하는 스케줄링 기법을 제안한다.

## 해결 방법과 핵심 아이디어
동적 크기 메시지 스케줄링(Dynamic Size Message Scheduling, DSMS) 알고리즘을 제안한다 (원문 1~4쪽 Section 1 및 3).
1. 메시지 효용 평가(Individual Message Utility Assessment): 각 에이전트가 국소 관측-행동 이력을 인코딩한 후 메시지의 중요도(효용 $u_i$)를 계산하여 스케줄러에 전달한다 (Section 3).
2. 바이트 단위 대역폭 할당(Bandwidth Allocation): 중앙 스케줄러가 에이전트들의 효용 벡터를 바탕으로 총 대역폭 예산 $B$를 에이전트별 가변 대역폭 $b_i$로 분할한다 (Section 3).
3. 푸리에 변환 기반 동적 메시지 리사이징: 에이전트는 원래 크기의 메시지에 이산 푸리에 변환(DFT)을 적용한 뒤 할당된 대역폭 $b_i$에 맞춰 고주파수 성분을 클리핑(clipping)하여 전송하고, 수신 에이전트는 패딩 후 역이산 푸리에 변환(IDFT)으로 메시지를 복원한다 (Section 3, Fig. 3).

## 성능 기여
Multi-Agent Particle Environments의 Predator Prey(포식자 4, 먹이 1) 및 Cooperative Navigation(에이전트 3, 랜드마크 3) 환경에서 SchedNet 및 MD-MADDPG와 비교 평가했다 (원문 7~9쪽 Section 4).
1. 포식자-먹이 포획 빈도(Table 1, 7쪽): 50,000 에피소드 학습 후 에피소드당 평균 먹이 포획 횟수에서 DSMS는 11.42회를 기록하여 MD-MADDPG(1.97회) 및 SchedNet(0.97회) 대비 압도적인 성능 향상을 달성했다.
2. 협력 내비게이션(Table 2, 7쪽): 랜드마크 평균 도달 거리에서 DSMS는 0.799를 기록하여 MD-MADDPG(1.074) 및 SchedNet(1.581)보다 우수했으며 충돌률은 1.45% 수준을 유지했다.
3. 단계적 대역폭 축소 절제 실험(Fig. 9, 9쪽): 포식자-먹이 환경에서 대역폭을 완전 통신(full communication)부터 104, 72, 40, 24 바이트 및 무통신(0)으로 단계적으로 축소하며 평가했다. DSMS는 40 바이트 수준의 엄격한 제약 하에서도 완전 통신에 근접한 평균 보상을 안정적으로 유지했다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 스케줄러가 에이전트들의 효용을 취합하고 대역폭을 분배하는 과정에서 중앙 집중식 스케줄러 또는 추가적인 통신 오버헤드가 발생하며, 에이전트 수가 매우 커질 때 스케줄러 확장성에 과제가 남는다.
원문 검토 기반 한계: 통신 채널을 바이트 단위 예산으로만 모델링하여 실제 무선 네트워크에서의 패킷 단편화, 전송 큐 지연, 무작위 패킷 손실, ACK 수신 확인 및 재전송 제어와 같은 전송 계층의 비이상적 현상은 반영되지 않았다. 2D 격자 지도나 SLAM 환경이 아닌 단순 입자 시뮬레이션에 한정된다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절의 열린 질문 3번(링크 속도 저하와 패킷 손실에 강건한 다중 로봇 통신 설계)과 밀접하게 연관된다.
(a) 통신 모형 수준: 바이트 단위 유한 총 대역폭 예산(byte-level budget) 모형이다. 패킷 큐, 단편화, ACK, 재전송과 같은 하위 네트워크 프로토콜 스택은 포함하지 않는다.
(b) 강건성 획득 계층: 통신 스케줄링 및 신호 압축 계층이다. 효용 기반 대역폭 적응 할당과 푸리에 변환 기반 손실 압축을 결합하여 대역폭 제약에 강건성을 얻는다.
(c) 링크 속도·손실의 단계적 열화 평가 여부: 대역폭 예산의 단계적 축소(24~104 바이트 및 무통신)에 따른 성능 평가를 수행했다 (Fig. 9). 패킷 손실률에 대한 열화 평가는 포함되지 않았다.
본 연구와의 차별점: DSMS는 벡터 메시지를 DFT 주파수 영역에서 클리핑하는 방식인 반면, 본 연구는 능동 SLAM에서의 2D 점유 격자 지도 묶음(Map Bundle)과 프론티어 목표 선택을 다룬다. 본 연구의 패킷 수준 통신 모델에서 목표 양보 및 통로 우선권 신호의 가변 크기 압축 설계에 참고할 수 있다.