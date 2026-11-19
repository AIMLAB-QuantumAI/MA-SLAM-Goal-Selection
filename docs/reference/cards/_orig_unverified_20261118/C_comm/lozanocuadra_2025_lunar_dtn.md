# Learning Decentralized Routing Policies via Graph Attention-Based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks

## 서지
- 저자: Federico Lozano-Cuadra, Beatriz Soret, Marc Sanchez Net, Abhishek Cauligi, Federico Rossi
- 제목: Learning Decentralized Routing Policies via Graph Attention-Based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks
- venue(학술지·학회 전체 이름): Proc. International Conference on Space Robotics (iSpaRo)
- 연도 / 권(호) / 쪽 / 월: 2025년 / 322--328쪽 / 12월
- DOI 또는 arXiv ID: DOI 10.1109/ISPARO66239.2025.11437303 (arXiv:2510.20436)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Learning Decentralized Routing Policies via Graph Attention-based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks.md (PDF: archive/papers/Learning Decentralized Routing Policies via Graph Attention-based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks.pdf)
- 원문 형태: arXiv 선공개본 (게재본 서지는 Crossref DOI 대조 확인)

## 문제 정의
달 탐사 환경(Lunar Delay-Tolerant Network, LDTN)에서 다수의 자율 탐사 로버(rover)가 수집한 과학 데이터를 착륙선(lander)으로 전송할 때, 지형 차폐와 이동성으로 인한 극심한 간헐적 연결성(intermittent connectivity)과 미지의 이동 패턴 문제를 다룬다. 전역 토폴로지 브로드캐스트나 패킷 무제한 복제(flooding)는 네트워크 대역폭과 저장 버퍼를 급격히 고갈시키므로, 로버의 국소 관측과 유한 버퍼 제약 아래서 패킷 손실을 최소화하고 전송 성공률을 극대화하는 분산 라우팅 정책이 필요하다.

## 해결 방법과 핵심 아이디어
그래프 어텐션 기반 분산 강화학습(GAT-MARL) 라우팅 프레임워크를 제안한다 (원문 1~5쪽 Section II~IV).
1. DTN 저장-운반-전달(Store-Carry-and-Forward) 및 큐 관리 모델링: 각 로버는 용량 $B$를 갖는 FIFO 버퍼 $B_r$를 운영하며, 버퍼가 가득 차면 가장 오래된 패킷(oldest packet)을 폐기(drop)한다. 시간 단계 $t$마다 링크 최대 전송률 $R(i, j)$ 한도 내에서 패킷을 전송한다 (Section II, 4쪽 식 (1)-(2)).
2. 단기 이동성 예측 기반 수명(TTL) 추정: 로버의 미래 단기 목적지 $O$개에 대한 이동성 예측을 활용하여 패킷의 생존 시간(TTL)을 정량화하고 국소 이웃 노드의 신뢰도를 평가한다 (Section IV-B).
3. 중앙 집중식 훈련-분산 실행(CTDE): 로버의 국소 이웃 그래프를 GAT로 인코딩하여 패킷의 보관(hold) 또는 특정 이웃으로의 전달(forward)을 독립 결정하도록 훈련한다 (Section IV-C).

## 성능 기여
몬테카를로 무작위 탐사 시나리오에서 고전 그리디(Greedy) 및 제어 플러딩(Spray and Wait) 알고리즘과 비교 평가했다 (원문 6~8쪽 Section V).
1. 패킷 전달 성공률 및 중복 제거(원문 7쪽 Fig. 3a-c): 미래 이동성 지평 $O=5$ 설정 시, GAT-MARL은 Greedy 대비 6.4%, Spray and Wait 대비 10.0% 더 높은 고유 패킷 전달률을 달성했다. Spray and Wait가 에피소드당 평균 424개의 중복 패킷을 전송하여 망을 혼잡시킨 반면, GAT-MARL은 패킷 복제 없이(0 duplication) 패킷 전달률(delivery ratio) 75.96%를 기록했다 (Greedy 70.36%, Spray and Wait 48.54%).
2. 미학습 대규모 환경 확장성(원문 7쪽 Fig. 3d): 3~5대 로버로만 훈련된 단일 GAT-MARL 모델을 추가 훈련 없이 에피소드당 토폴로지 변경이 평균 156회 발생하는 10대 로버 대규모 미검증 시나리오 150회에 투입했다. Spray and Wait가 버퍼 포화로 5,498개 패킷 중 4,278개(77.8%) 전달에 그친 반면, GAT-MARL은 5,362개(97.5%)를 완벽히 전달하여 탁월한 확장성과 혼잡 제어 능력을 입증했다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 로버의 이동 궤적이 사전에 정해진 웨이포인트 이동 패턴을 따르며, 통신 라우팅 정책이 로버의 물리적 이동 결정(목표 탐색 정책)에 피드백을 주어 이동 경로 자체를 바꾸지는 않는다.
원문 검토 기반 한계: 버퍼 초과 시 최고령 패킷 폐기(drop) 모델은 구현되었으나, 손실된 패킷의 재전송(ARQ) 및 수신 확인(ACK) 프로토콜은 DTN 특성상 배제되어 있다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절의 열린 질문 3번(패킷 손실과 전송 큐 모델링 하의 통신 강건성)에 대한 중요한 네트워크 계층 선행 연구다.
(a) 통신 모형 수준: 지연 감내 네트워크(DTN) 기반 패킷 수준 큐잉 모형이다. 유한 FIFO 버퍼 $B$, 버퍼 포화 시 최고령 패킷 폐기(drop), 유한 링크 속도 $R(i,j)$를 엄밀히 포함한다. 단, ACK/재전송 계층은 없다.
(b) 강건성 획득 계층: 통신 네트워크 라우팅 계층이다. GAT 기반 MARL을 통해 채널 단절 시 패킷을 버퍼에 보관하고 적절한 조우 시점에 전달하도록 학습하여 강건성을 얻는다.
(c) 링크 속도·손실의 단계적 열화 평가 여부: 미래 이동 예측 지평 $O$ (1~5) 및 네트워크 규모(3~5대에서 10대로 확장, 토폴로지 변경 156회)에 따른 패킷 손실률과 전달 성공률을 평가했다 (Fig. 3).
본 연구와의 차별점: Lozano-Cuadra et al.은 통신 패킷 라우팅 자체를 MARL로 학습하는 반면, 본 연구는 이동 로봇의 탐색 목표 선택을 MARL(PPO)로 학습하고 패킷 교환은 결정론적 통신 계층(지도 묶음 패킷, 큐, ACK, 재전송)에서 처리한다. Lozano-Cuadra et al.의 유한 FIFO 버퍼 및 패킷 폐기 모델은 본 연구의 버려진 지도 묶음 영구 손실 문제 분석에 직접적인 비교 기준을 제공한다.