# PARE-MARL: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms

## 서지
- 저자: Jie Huang, Qiuming Ai, Yusha Liu, Zheng Peng, Jun-Hong Cui (원문 1쪽 저자 줄과 일치)
- 제목: PARE-MARL: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2026 / 25(12) / 24563--24580 / 12월 (원문 쪽 머리글 "VOL. 25, NO. 12, DECEMBER 2026", 첫 쪽 번호 24563, 마지막 쪽 번호 24580. Crossref 값과 일치)
- DOI 또는 arXiv ID: 10.1109/TMC.2026.3736583 (원문 1쪽 Digital Object Identifier와 일치)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: `C:\AIMLAB\thesis\raw\PARE-MARL Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms.md`, `C:\AIMLAB\archive\papers\PARE-MARL Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms.pdf` (Table II~VIII과 Fig. 3, 4, 7, 9는 PDF 쪽을 이미지로 렌더링해 확인)
- 원문 형태: 게재본(12월 호 머리글이 인쇄된 호 배정본). 증거: 1쪽 머리글 "IEEE TRANSACTIONS ON MOBILE COMPUTING, VOL. 25, NO. 12, DECEMBER 2026"와 쪽 번호 24563, 각주 "Received 29 January 2026; revised 10 June 2026; accepted 18 September 2026. Date of publication 22 September 2026; date of current version 5 November 2026", 저작권 문구 "1536-1233 (c) 2026 IEEE". 12월 호 날짜는 현재 버전 날짜(2026-11-05)와 PDF 다운로드 날짜(2026-11-18, 하단 표기)보다 뒤이지만, 게시일은 2026-09-22로 이들보다 앞선다. "Early Access" 표기는 추출 텍스트 전체에서 찾지 못함(grep 확인). 호 날짜가 미래라는 점은 출판사가 먼저 호를 배정한 것으로 보이나 그 이유는 원문에서 확인하지 못함.

## 문제 정의
협력 무인 수중 이동체(UUV) 군집은 임무 단계마다 통신 커버리지, 연결 강건성, 통신 측 에너지 균형 사이에 다른 절충을 요구한다. 위상은 이동체 위치와 송신 전력으로 함께 결정되어 고차원 비볼록 문제가 되고, 하나의 고정 스칼라 효용은 한 가지 선호만 나타낸다(1~2쪽). 이 논문은 위치와 송신 전력을 함께 최적화해 비지배 위상 해집합(파레토 근사)을 단일 학습 과정으로 만드는 문제를 푼다.

## 해결 방법과 핵심 아이디어
- 문제식(Section III, 4~6쪽): 방향성 가중 그래프, 간선 조건은 거리 ≤ 최대 통신 반경이고 SNR ≥ gamma_th(식 1). 수중 음향 채널은 Thorp 흡수, 구형·원통 확산 지수 k, 주변 소음(난류, 선박, 풍파, 열) 모형으로 SNR을 계산(식 2~11). 세 목표: 커버리지 f1(몬테카를로로 합집합 체적 추정), 강건성 f2(차수 기반 순차 노드 제거 후 최대 연결 성분 비율 평균), 에너지 균형 f3(식 12~21). 제약: 송신 전력 상한, 최소 이격, 깊이 범위, 전체 연결(식 22~25).
- 알고리즘(Section IV, 7~10쪽, Algorithm 1~3): 진화 알고리즘(적응 교차)과 선호 조건부 MAPPO의 결합. 세대마다 (1) 비대칭 노드 단위 양방향 교차(우수 개체는 열등 개체에서 멀어지고 열등 개체는 우수 개체에 다가감, 식 29~32, 연결성 유지 시에만 수용), 성공 이력 기반으로 교차 매개변수 평균을 갱신(식 33), (2) 선호 벡터 K개마다 부모 개체를 받아 선호 조건부 MAPPO로 정련해 자식 생성, (3) 비지배 정렬과 혼잡도 거리로 환경 선택.
- 학습 구성(IV-C, 8~10쪽): 행동은 6개 이산 행동(상하좌우 100 m 이동 4개, 전력 +1 W, -1 W). 관측은 노드당 (x, y, z, 송신 전력) 4차원. 보상은 3차원 벡터이고 선호 가중합의 단계 간 변화량(식 38). 연결이 끊기면 보상 0(식 37). 액터와 크리틱은 FiLM으로 선호 조건화된 트랜스포머 인코더이며 액터는 인접 행렬로 만든 주의 마스크를 쓰고 크리틱은 마스크 없이 전체 주의를 쓴다(식 39~46). 한 선호당 짧은 on-policy 학습(수집 길이 256).
- 통신 모형: 위상 최적화 단계에서는 수중 음향 링크 수준(SNR 임계값, Thorp 감쇠, 소음 모형, 반송파 24 kHz, 대역폭 6 kHz)이며 패킷 수준 동역학(MAC, 대기열)은 학습에 포함하지 않는다고 결론에서 명시(24575~24578쪽). 별도로 Aqua-Sim-NG에서 패킷 수준 검증을 한다. 전파 지연과 손실 확률을 학습 내 모형에 넣었는지는 확인하지 못함(식에서 지연 항을 찾지 못함).

## 성능 기여
보고된 수치만 적는다(기준선 4개: MOEA/D, EvoMA-DR-DLMA, EvoMA-DQNEn, PARE-MARL-Plain-RL).
- 4노드(Section V-C, 24573쪽, 6회 독립 실행, 100세대, Table III): HV(높을수록 좋음)와 IGD(낮을수록 좋음) PARE-MARL 0.166, 0.253, HV 개선 배수 1.271, IGD 개선 배수 1.464. MOEA/D 0.149, 0.297. EvoMA-DR-DLMA 0.136, 0.350. EvoMA-DQNEn 0.153, 0.309. Plain-RL 0.155, 0.285.
- 규모 8, 16, 32, 64노드(V-D, 24575쪽, 3회 독립 실행, Table IV): HV PARE-MARL 0.136, 0.115, 0.096, 0.076. 같은 규모에서 가장 높은 기준선 HV는 EvoMA-DR-DLMA 0.125(8), Plain-RL 0.092(16), Plain-RL 0.072(32), Plain-RL 0.060(64). HV 개선 배수 1.352(8), 2.581(16), 4.525(32), 8.583(64). IGD 개선 배수 1.378~1.433.
- 지배 비율(Fig. 4, 24573쪽, 4노드): PARE-MARL이 다른 네 방법의 해를 지배하는 비율 C(PARE-MARL, 상대)는 MOEA/D 0.64, EvoMA-DR-DLMA 0.67, EvoMA-DQNEn 0.58, Plain-RL 0.62(초기 개체군에 대해서는 0.87). 저자는 이 순위가 HV와 IGD 순위와 완전히 일치하지 않는다고 직접 서술하며(Plain-RL은 HV, IGD에서 2위인데 지배 비율에서는 EvoMA-DQNEn이 2위) 전선의 정체와 다양성 부족으로 해석한다(24574쪽).
- 교차 연산 비용(Table V, 24576쪽): 세대당 시간 Tgen이 N=4에서 PARE-MARL 8.067 대 Plain-RL 8.206(분), N=64에서 122.641 대 107.194. N=64에서는 95% 도달 세대가 PARE-MARL 37, Plain-RL 24로 더 늦음. HV 이득률은 모든 규모에서 PARE-MARL이 높다고 서술. 본문의 "generally increases runtime"과 달리 N=4에서는 PARE-MARL의 시간이 더 짧다(표 값 기준).
- 네트워크 수준 검증(Aqua-Sim-NG, 4노드 위상만, Table VII 24577쪽, Table VIII 24578쪽): TDMA+VBF 처리량 1.6791 KB/s, 유효 처리량 0.3749 KB/s, 패킷 손실률 0.3093(최고, 기준선 1.4911, 0.3717, 0.3851 등). TDMA+DBR 유효 처리량은 MOEA/D 0.3669가 PARE-MARL 0.3637보다 높음. Aloha+DBR에서 손실률은 EvoMA-DR-DLMA 0.3564가 가장 낮음. Bellhop 설정 Aloha+VBF에서 PARE-MARL 유효 처리량 0.0752, Plain-RL 0.0753.

## 평가 규모와 관행
- 환경·데이터: 자체 합성 UUV 시뮬레이션(음향 SNR 기반 위상 환경, Table II 24573쪽 매개변수: 인구 55, 선호 벡터 55, 최대 100세대, Pmax 140 W, gamma_th 5 dB, 반송파 24 kHz, 대역폭 6 kHz). 네트워크 검증은 NS-3 기반 Aqua-Sim-NG, 실제 해저 수심과 음속 단면을 Bellhop에 넣은 설정(12 km x 12 km 격자 100 x 100, 수심 약 1.37~2.87 km, 24577~24578쪽). 공개 벤치마크 사용은 아님.
- 에이전트 수: 4, 8, 16, 32, 64노드. 4노드만 6회, 나머지는 3회 반복.
- 비교 기준선: 4개. 학습 기반 3개(EvoMA-DR-DLMA, EvoMA-DQNEn은 DQN 기반 진화 변형, PARE-MARL-Plain-RL은 자체 소거 변형)와 순수 진화 1개(MOEA/D). 비학습 규칙 기반 휴리스틱 기준선은 원문에서 찾지 못함.
- 반복·시드: 4노드 6회, 8~64노드 3회 독립 실행. 시드 값 명시는 원문에서 찾지 못함. 학습 시드 수와 실행 수의 구분은 확인하지 못함.
- 통계 보고: Fig. 3, 7에 평균 곡선과 ±1 표준편차 음영(그림 설명문과 이미지에서 확인). 표 III, IV는 평균 한 개 값만 있고 표준편차와 신뢰구간, 유의성 검정은 원문에서 찾지 못함.
- 보류 또는 일반화 평가: 학습에 쓰지 않은 시나리오 평가는 원문에서 찾지 못함. 규모별 확장성 실험은 있으나 각 규모에서 따로 최적화를 실행하는 방식으로 보임(추정).
- 실제 장비·실측: 없음(시뮬레이션). 네트워크 검증도 소프트웨어 시뮬레이터.
- 쪽수와 구성: 24563--24580으로 18쪽(참고문헌 포함). 절 구성: I Introduction, II Related Work, III System Model, IV Design of the PARE-MARL Algorithm, V Simulation and Results, VI Conclusion.

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 패킷 수준 동역학은 MARL 학습에 포함되지 않아 위상 수준 최적화와 패킷 수준 동역학 사이에 간극이 있다. 네트워크 검증은 선택된 프로토콜과 트래픽에 국한되고 개별 MAC, 대기열 효과를 분리하지 않았다. 앞으로 연속 행동, 패킷 수준 피드백 통합, 장애물과 배터리 고려, 도플러와 시변 연결성, 위상 최적화와 MAC 라우팅의 공동 설계를 제시(24578쪽). 전체 연결 제약(C3)이 보수적이어서 지연·단절 허용 임무에서는 완화가 필요하다는 점도 본문에서 언급(24568쪽).
- 읽고 판단한 것(추정 포함): 위상 최적화는 임무 단계마다 한 번 정적 구성을 산출하는 사전 계획 문제이며 군집이 실제로 이동하면서 실시간 통신을 하는 상황이 아니다(원문이 "optimization iterates rather than physical trajectories"라고 서술, 24566쪽). 결과 표에는 분산이 없고 반복이 3회여서 규모별 순위의 불확실성을 표로 판단하기 어렵다.

## 본 연구와의 관련성 및 차별점
- 관련 열린 질문: 3(통신 제약)과 2(학습 정책 대 비학습)에 부분적으로 연결. 학습 기반(MARL+진화)과 순수 진화 기준선을 같은 조건에서 비교한 점이 질문 2의 방법론 비교와 닿지만 비교 대상이 비학습 휴리스틱이 아니라 진화 알고리즘이다.
- (a) 목표 양보·재선택: 해당 규칙 없음. 에이전트는 이동 위치와 전력을 조정하는 위상 설계 에이전트이고 탐색 목표를 고르지 않는다.
- (b) 통로·다음 칸 예약: 해당 규칙 없음. 최소 이격 제약(dsafe)이 있으나 예약 규칙은 아니다.
- (c) 통신 가정: 위상 최적화 단계는 SNR 임계값으로 링크 존재를 정하는 확률적 손실이 아닌 결정적 링크 모형(감쇠와 소음 수식 기반)이다. 패킷 수준 스택(TDMA, Aloha, VBF, DBR)은 학습 후 검증 단계에서 별도로 사용한다. 통신 모형 수준 이름: 링크 예산(SNR 임계값) 수준 모형, 패킷 수준 스택은 사후 검증에만 사용.
- 같은 점과 다른 점(추정): 선호 조건부 단일 정책으로 여러 절충을 근사하는 방식과 마스크된 MAPPO 학습, 4~64대 규모 평가는 본 연구의 학습 설정과 구조적으로 닿는다. 다만 이 논문의 행동 공간은 6개 이산 행동으로 작고 본 연구의 1,089칸 마스크 행동과 크기가 크게 다르며, 통신 제약을 학습에 넣는 방식도 다르다.
- 읽지 못한 절: 참고문헌 목록의 [28] 이후(24579~24580쪽, 존재 확인 수준으로만 훑음). Fig. 5, 6(파레토 전선과 토폴로지 그림)은 설명문만 읽고 이미지 값은 평가하지 않음.
