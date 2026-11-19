# Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments

## 서지
- 저자: Nhat Nguyen, Duong Nguyen, Junae Kim, Gianluca Rizzo, Hung Nguyen
- 제목: Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2024년 / 23권 12호 / 13963-13978쪽 / 2024년 12월
- DOI 또는 arXiv ID: 10.1109/TMC.2024.3437360
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments.md (원문 PDF: C:\AIMLAB\archive\papers\Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments.pdf)
- 원문 형태: 저자 수락 원고 (게재본 서지는 IEEE Transactions on Mobile Computing, Vol. 23, No. 12, pp. 13963-13978, 2024년 12월 확인)

## 문제 정의
조류나 해류에 의해 센서 노드 위치가 지속적으로 변동하는 수중 무선 센서 네트워크(UWSN) 환경에서 자율 수중 운동체(AUV) 군집이 데이터를 수집할 때, 중앙 조율기 없이 분산 방식으로 경로를 최적화해야 한다. 환경의 비정상성(non-stationarity)으로 인해 기존 감쇄 계수 기반 MCTS는 오래된 보상 정보를 신속히 잊지 못하고, 트리 리셋 방식은 탐색 초기화 오버헤드로 인해 준최적 경로에 갇히는 문제가 발생한다.

## 해결 방법과 핵심 아이디어
슬라이딩 윈도우 몬테카를로 트리 탐색(Sliding-Window MCTS, SW-MCTS)과 온라인 재계획 메커니즘을 제안한다 (원문 6-8쪽, Section 4).
1. 고정 윈도우 기반 망각: 과거의 보상 표본에 지수 감쇄를 주는 대신 고정 길이 슬라이딩 윈도우 tau를 두어 유효 기간이 지난 낡은 정보를 즉시 제거함으로써 환경 동역학 변화에 즉각 적응한다.
2. 주기적 상위 경로 교환: 에이전트 간 D2D 통신을 통해 매 50회 계획 반복마다 각 에이전트가 탐색한 최상위 10개 경로 후보를 브로드캐스트하여 분산 조율을 달성한다.
3. 비정상 환경 하의 후회(Regret) 상계 증명: 환경 변화 횟수에 대해 로그 인자(log-factor) 수준의 작은 후회 상계를 이론적으로 증명한다 (원문 8쪽 Section 5).

## 성능 기여
정상(Stationary) 환경뿐 아니라 상관 이동(Correlated) 및 무작위 동적(Dynamic) 환경 전반에서 SW-MCTS는 Dec-MCTS 대비 약 10%, Central-MCTS 대비 35% 향상된 순시 보상 커버리지(IRC)를 달성했다 (원문 10쪽, Section 6.2.1, Fig. 5).
통신 불완전성 실험에서 메시지 손실률이 90%에 달하는 극단적인 열악 통신 조건에서도 평균 보상 커버리지의 급격한 저하 없이 강건하게 협력 데이터 수집을 완수했다 (원문 11쪽, Fig. 6). AUV 수를 2대에서 20대로 확장했을 때도 지속적으로 baseline 대비 우수한 커버리지를 유지했다 (원문 12쪽, Fig. 7).

## 평가 규모와 관행
- 환경·데이터: 대규모 합성 수중 센서 네트워크(UWSN) 시뮬레이션 환경 (4,000 m × 4,000 m 면적, 수심 200 m). 해저면에 고정 앵커와 50 m 케이블로 연결된 200개 센서 노드. 400개 정점과 약 15,500개 간선을 갖는 Dubins 곡선 기반 확률적 로드맵(PRM) (원문 8-9쪽 Section 6.1). 3가지 환경 동역학 모델(Stationary, Correlated, Dynamic) 적용.
- 에이전트 수: 기본 10대 AUV 투입 (확장성 평가에서 2대부터 20대까지 다양하게 변경) (원문 10-12쪽, Fig. 7).
- 비교 기준선: 3개 (MCTS 기반 분산/중앙 플래너). 1) Central-MCTS (중앙 탐색 트리), 2) Dec-MCTS (감쇄 계수 기반 분산 MCTS), 3) Dec-MCTS-Res (환경 변화 시 트리 리셋) (원문 9-10쪽, Table 2).
- 반복·시드: 시뮬레이션 반복을 수행하여 95% 신뢰구간(Confidence Interval)을 산출함. 다만 구체적인 독립 실행 횟수(seed 수)는 본문에 수치로 명시되지 않음.
- 통계 보고: 95% 신뢰구간을 음영 영역(shaded area)으로 명시하여 모든 성능 곡선(Fig. 5, Fig. 6, Fig. 7, Fig. 8)에 보고함. 유의성 검정(p-value)은 별도 보고 없음.
- 보류 또는 일반화 평가: 머신러닝 학습 모델이 아니므로 훈련/테스트 세트 분할은 해당 없음. 센서 이동 모델(정상, 상관 표류, 동적 무작위), 이동 예산(5~20 에지), AUV 대수(2~20대), 센서 밀도(100~500개), 통신 손실률(0~100%) 등 광범위한 파라미터 스윕으로 알고리즘 일반화 능력 검증.
- 실제 장비·실측: 실제 AUV 없음(0대), 실제 음향 수중 통신 실측 없음. 1 kb 패킷 크기 및 5 kb/s 전송률에 따른 전송 시간(tau_trans = S/d)과 교차 시간(tau_trave) 비율을 수치 모델링함. 에이전트 간 통신은 임의 메시지 드롭 확률(0~100%)로만 모의하였으며, 패킷 분할, 전송 큐, ACK, 재전송 프로토콜은 없음 (원문 9-11쪽).
- 쪽수와 구성: 평가한 저자 수락본은 17쪽, 최종 게재본은 16쪽 (13963-13978쪽). Section 1. Introduction, Section 2. Related Work, Section 3. System Model and Problem Formulation, Section 4. The SW-MCTS Algorithm, Section 5. Theoretical Analysis of Regret Bound, Section 6. Numerical Assessment, Section 7. Conclusions.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 수중 음향 통신의 극단적 지연 및 비대칭 채널 특성을 완전히 통합하지 못하였으며, 센서 노드의 에너지 제약 및 3차원 입체 수중 기동 제약을 단순화하였다.
원문 검토 기반 한계: 실제 하드웨어 검증이 부재한 순수 수치 시뮬레이션이며, 격자 지도 병합이나 SLAM을 수반하지 않는 포인트 센서 수집 과업이다. 패킷 수준 네트워크 스택(분할, 큐, 재전송)이 생략되어 있다.

## 본 연구와의 관련성 및 차별점
본 연구의 열린 질문 1번(분산 의사결정 및 조율) 및 3번(통신 제약 협력)과 밀접하다. 중앙 서버 없이 에이전트들이 상위 경로 후보를 교환하며 능동적 정보 수집을 조율하고, 95% 신뢰구간을 명시하여 통계적 엄밀성을 갖춘 TMC의 대표적 분산 플래닝 선례다.
차별점: Nguyen 2024는 비학습 온라인 플래너(MCTS)이며 점 센서 방문 경로를 다룬다. 반면 본 연구는 신경망(IPPO) 기반의 목표 선택 학습 정책을 다루며, 2D 점유 격자 지도의 병합 및 패킷 수준(MTU 분할, 큐, ACK, 재전송) 무선 통신 스택 위에서 평가한다.