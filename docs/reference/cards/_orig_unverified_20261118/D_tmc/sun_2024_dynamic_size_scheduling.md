# Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth

## 서지
- 저자: Qingshuang Sun, Denis Steckelmacher, Yuan Yao, Ann Nowé, Raphaël Avalos
- 제목: Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2024년 / 23권 12호 / 15080-15097쪽 / 2024년 12월
- DOI 또는 arXiv ID: 10.1109/TMC.2024.3452986 (arXiv:2306.10134v1)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.md (원문 PDF: C:\AIMLAB\archive\papers\Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.pdf)
- 원문 형태: arXiv 선공개본 (게재본 서지는 IEEE Transactions on Mobile Computing, Vol. 23, No. 12, pp. 15080-15097, 2024년 12월 확인)

## 문제 정의
제한된 무선 공유 매체 아래에서 다중 에이전트 강화학습(MARL) 에이전트들이 통신할 때 가용 대역폭 상한을 초과할 수 없다. 기존의 스케줄러(예: SchedNet)는 고정 크기 메시지를 전송할 k개의 에이전트를 이진 선택하는 방식을 취하여 채널 활용도가 떨어지고 중요한 부분 정보를 가진 에이전트의 통신이 완전히 차단되는 한계가 있다.

## 해결 방법과 핵심 아이디어
이산 푸리에 변환(DFT)을 활용하여 에이전트별 메시지 크기를 바이트 단위로 동적 조절하는 동적 크기 메시지 스케줄링(Dynamic Size Message Scheduling, DSMS)을 제안한다 (원문 3-6쪽, Section 3).
1. 메시지 효용 기반 중앙 스케줄러: 각 에이전트가 생성한 스칼라 중요도 점수를 중앙 스케줄러가 수집하고, 소프트맥스 연산으로 총 가용 바이트 예산 B를 각 에이전트에게 연속적인 크기로 배분한다.
2. DFT 기반 메시지 크기 조절: 에이전트의 잠재 메시지를 DFT를 통해 주파수 영역으로 변환한 뒤, 할당된 바이트 예산에 맞춰 고주파수 성분을 절단(truncation)하여 전송 크기를 줄인다.
3. 역 DFT 수신 복원: 수신 에이전트는 잘린 주파수 계수를 역변환(IDFT)하여 저주파수 핵심 정보가 복원된 메시지를 복원하여 의사결정에 반영한다.

## 성능 기여
총 대역폭 B=64 바이트 조건에서, Predator-Prey 시나리오 기준 DSMS는 평균 글로벌 리턴 40을 달성하여 기존 baseline인 MD-MADDPG(-10) 및 SchedNet(-20)을 크게 상회했다 (원문 7쪽, Section 4.2, Fig. 6(a)). 에피소드당 먹이 포획 빈도에서 SchedNet(2.5회 미만) 대비 DSMS는 평균 11.42회를 기록했다 (원문 7쪽, Table 1).
Cooperative Navigation 시나리오에서도 DSMS는 50,000 에피소드 이후에도 지속적으로 성능이 향상되어 baseline보다 높은 팀 총 보상을 달성했다 (원문 7쪽, Fig. 6(b)). 절제 연구에서 대역폭을 24, 40, 72 바이트로 줄여도 완전 통신에 근접한 성능을 유지함을 입증했다 (원문 9쪽, Fig. 9).

## 평가 규모와 관행
- 환경·데이터: 2차원 부분 관측 다중 에이전트 파티클 환경(MPE) 2종. 1) Predator Prey (4 포식자, 1 먹이, 1 장애물, 2 은폐 숲, 관측 반경 25% 제한), 2) Cooperative Navigation (3 에이전트 중 1대 리더 50% 시야, 2대 팔로워 25% 시야, 3개 랜드마크) (원문 6-7쪽 Section 4.1).
- 에이전트 수: 3 에이전트(Cooperative Navigation) 및 4 에이전트(Predator-Prey) (원문 6-7쪽).
- 비교 기준선: 2개 (학습 기반 통신 스케줄링 기법). 1) SchedNet (상위 k 에이전트 고정 크기 메시지 스케줄링), 2) MD-MADDPG (순차적 공유 메모리 공간 접근 기법) + 통신 없음/완전 통신 절제 기준선 (원문 7쪽, 9쪽).
- 반복·시드: 서로 다른 5개 독립 무작위 시드(5 seeds)로 학습. Predator-Prey 50,000 에피소드, Cooperative Navigation 150,000 에피소드 학습. 최종 평가는 시드당 200 에피소드씩 총 1,000 에피소드 실행 (원문 7쪽 Section 4.2).
- 통계 보고: 5개 시드에 대한 평균 학습 곡선 및 음영 오차 밴드(분산) 보고 (원문 7쪽 Fig. 6, 9쪽 Fig. 9). 최종 정책 성능은 1,000 에피소드에 대한 평균과 통계치(Table 1, 2) 보고. 별도 가설 검정(p-value)은 없음.
- 보류 또는 일반화 평가: 보류된 미관측 환경 평가 없음. 학습에 사용된 동일한 2D MPE 파티클 시나리오에서 평가.
- 실제 장비·실측: 실제 로봇 없음(0대), 실제 무선 측정 없음. 총 대역폭 B 바이트(예: B=64)를 수학적으로 분할하는 이상적 공유 채널 가정. 패킷 헤더, 큐, 손실, 재전송 없음 (원문 7쪽).
- 쪽수와 구성: 평가한 선공개본은 11쪽, 최종 게재본은 18쪽 (15080-15097쪽). Section 1. Introduction, Section 2. Related Work, Section 3. Dynamic Size Message Scheduling, Section 4. Experiments (Environments, Results, Communication Analysis, Ablations), Section 5. Conclusions.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 스케줄러가 중앙 집중형으로 동작하여 모든 에이전트의 효용을 중앙에서 수집해야 하며, 향후 에이전트가 스스로 대역폭을 예약하는 완전 분산 스케줄링 및 VDN, QMIX 등 오프폴리시 가치 기반 MARL로의 확장이 필요하다.
원문 검토 기반 한계: 3~4대의 극히 작은 toy particle 환경에서만 실험되었고, 격자 지도나 능동 SLAM 문제를 다루지 않는다. 통신 채널 역시 패킷 손실이나 전송 지연이 없는 단순 바이트 합산 모델이다.

## 본 연구와의 관련성 및 차별점
본 연구의 열린 질문 2번(학습 정책의 통신 효율) 및 3번(링크 속도 저하에 강건한 통신)과 관련된다. TMC가 대역폭 제약 하의 메시지 스케줄링과 동적 크기 조절을 받아들인 핵심 선례다.
차별점: DSMS는 중앙 스케줄러가 총 바이트 B를 연속 분할하고 이상적 채널에서 3~4대의 연속 입자 상태를 전송한다. 반면 본 연구는 중앙 스케줄러 없이 분산 로봇들이 각자의 연결 성분 안에서 패킷 분할, 큐, 재전송이 동작하는 실제 전송 계층을 통해 16대 규모의 격자 지도를 협력 교환하고 목표를 선택한다.