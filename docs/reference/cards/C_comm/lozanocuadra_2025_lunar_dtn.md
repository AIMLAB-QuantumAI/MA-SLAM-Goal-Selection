# Learning Decentralized Routing Policies via Graph Attention-Based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks

## 서지
- 저자: Federico Lozano-Cuadra, Beatriz Soret, Marc Sanchez Net, Abhishek Cauligi, Federico Rossi
- 제목: Learning Decentralized Routing Policies via Graph Attention-Based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks
- venue(학술지·학회 전체 이름): Proc. International Conference on Space Robotics (iSpaRo)
- 연도 / 권(호) / 쪽 / 월: 2025년 / 322--328쪽 / 12월
- DOI 또는 arXiv ID: DOI 10.1109/ISPARO66239.2025.11437303 (arXiv:2510.20436)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: 서지 독립 확인: https://api.crossref.org/works/10.1109/ISPARO66239.2025.11437303 (제목, 저자 5명, 2025 International Conference on Space Robotics (iSpaRo) 논문집, 322-328쪽, 게시 2025-12-01 일치), https://export.arxiv.org/api/query?id_list=2510.20436 (제목, 저자 일치, 제출 2025-10-23). 개최지와 기간: 일본 센다이, 2025-12-01~04(https://ras.papercept.net/conferences/conferences/ICRS25/program/, https://www.proceedings.com/84971.html 검색 결과 열람). 로컬 원문: C:\AIMLAB\thesis\raw\Learning Decentralized Routing Policies via Graph Attention-based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks.md (PDF: archive/papers/Learning Decentralized Routing Policies via Graph Attention-based Multi-Agent Reinforcement Learning in Lunar Delay-Tolerant Networks.pdf)
- 원문 형태: arXiv 선공개본 (증거: 원문 1쪽 "arXiv:2510.20436v1 [stat.ML] 23 Oct 2025", 쪽 번호 없음, 출판사 머리글 없음)

## 문제 정의
달 지연 감내 네트워크(LDTN)에서 여러 탐사 로버가 수집한 데이터 패킷을 착륙선으로 전달하는 라우팅 문제를 다룬다. 로버는 자체 버퍼에 패킷을 보관하다가 착륙선으로 가는 링크가 생길 때 전달한다(II장, PDF 2쪽). 기존 방법은 전역 토폴로지 지식이나 패킷 복제가 필요하다고 서술하며(Abstract, PDF 1쪽), 국소 정보만으로 분산 라우팅을 학습하는 것이 목표다.

## 해결 방법과 핵심 아이디어
그래프 어텐션 기반 다중 에이전트 강화학습(GAT-MARL)이며 CTDE 구조다(Abstract, IV장, PDF 4쪽).
1. 시스템 모델(II장, PDF 2~4쪽): 로버는 frontier 기반 탐색으로 각자 다음 목표 frontier를 독립적으로 고르고(PDF 3쪽), 일정 시간 단계마다 패킷을 하나 만들어 용량 B의 FIFO 버퍼에 넣는다. 버퍼가 가득 차면 가장 오래된 패킷을 버리고, 각 시간 단계에 min(R(i,j)·t, |B_r|)개까지 이웃에게 전송한다(PDF 4쪽). 패킷마다 보관(hold), 이웃으로 전달(forward), 복제 후 전달의 선택이 있다.
2. 패킷 중심 모델과 TTL(IV장, PDF 4~5쪽): 노드 특징에 TTL, 버퍼 크기, 착륙선까지 거리 등이 포함되며, 단기 이동 예측의 목표 지평 O로 TTL을 계산한다(PDF 4쪽, 6쪽).
3. 모델(V장, PDF 6쪽): 2층 GAT(8 헤드)와 MLP 헤드, 직렬화 크기 188KB.

## 성능 기여
- 평가(V장, PDF 5~7쪽): 자체 제작 Python 패킷 수준 시뮬레이터, 몬테카를로 30 에피소드(3~5대, 3단계 커리큘럼, 각 단계 10 에피소드), 비교 대상 Greedy forwarding과 Spray and Wait. 저자는 두 기준선이 각각 최신 토폴로지를 공짜로 안다는 가정, 복사본 보유 여부를 공짜로 안다는 가정으로 성능을 과대평가할 수 있다고 서술한다(PDF 6쪽).
- Fig. 3a~c(PDF 7쪽): 고유 패킷 전달량이 O=1에서 Greedy보다 4.2%, Spray and Wait보다 7.8% 많고, O=5에서 6.4%, 10%이다. Spray and Wait는 에피소드당 평균 최대 424개 중복 패킷을 전달한다. 전달 비율은 GAT-MARL O=1 74.35%, O=5 75.96%, Greedy 70.36%, Spray and Wait 48.54%이다. GAT-MARL의 중복은 없다.
- Fig. 3d(PDF 7쪽): 3~5대로 학습한 모델을 재학습 없이 10대 로버 새 에피소드 150개에 적용했다. Spray and Wait는 5498개 중 4278개(77.8%), GAT-MARL은 5362개(97.5%)를 전달했다. 이 실험에서 Greedy는 그림에서 제외했다(GAT-MARL과 비슷한 성능이나 전역 토폴로지 정보에 의존). 10대 환경에서 토폴로지는 에피소드당 평균 156회 변한다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 별도의 한계 절이나 향후 과제 문장을 찾지 못했다. 기준선이 과대평가될 수 있다는 가정(위)만 서술한다.
원문 검토 기반 한계: 패킷은 FIFO 버퍼 폐기와 링크 속도 R(i,j)로 모형화되며 ACK와 재전송은 모형에 없는 것으로 보인다(해당 줄을 찾지 못함). 통신 라우팅 정책이 로버의 탐색 목표 선택에 피드백을 주는지는 원문에서 확인하지 못했다.

## 본 연구와의 관련성 및 차별점
질문 3과 관련되는 것으로 보인다(추정).
(a) 통신 모형: 유한 FIFO 버퍼, 오래된 패킷 폐기, 링크 속도를 포함한 패킷 수준 시뮬레이션. ACK와 재전송은 확인하지 못함.
(b) 강건성 획득 계층: 통신 라우팅 계층(GAT-MARL).
(c) 단계적 열화 평가: 목표 지평 O 변화와 로버 수 확장(3~5대에서 10대)이며 링크 열화 단계 평가는 아님.
차이(추정): 본 연구는 패킷 라우팅이 아니라 탐색 목표 선택을 학습한다. 유한 버퍼와 오래된 패킷 폐기 모형은 본 연구 통신 모형과의 비교 참고가 될 수 있다(추정).

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지: 학회명, 쪽, 월 | iSpaRo, 322-328, 12월 | 수정 | Crossref: 2025 iSpaRo 논문집, 322-328쪽, 게시 2025-12-01. 개최지는 Sendai, Japan, 2025-12-01~04로 확인(위 URL) |
| arXiv ID, 원문 형태 | arXiv:2510.20436, 선공개본 | 확인됨 | 원문 1쪽 표기, arXiv 목록 열람 |
| FIFO 버퍼, 최고령 패킷 폐기, 링크 속도 | 식 (1)-(2) | 확인됨(식 번호 수정) | II장, PDF 4쪽. 식 번호는 확인하지 못해 삭제 |
| 6.4%, 10.0%, 424개 중복, 75.96/70.36/48.54% | Fig. 3a-c | 확인됨 | PDF 7쪽 |
| "패킷 복제 없이(0 duplication)" | 서술 | 확인됨 | PDF 7쪽 "no duplications" |
| 10대, 150 에피소드, 5498 중 4278(77.8%), 5362(97.5%), 156회 | Fig. 3d | 확인됨 | PDF 7쪽 |
| "3~5대로만 훈련" | 서술 | 확인됨 | PDF 7쪽(20 에피소드로 학습) |
| "완벽히 전달, 탁월한 확장성 입증" | 평가어 | 삭제 | 수치만 유지, 원문은 Greedy를 그림에서 제외했다는 점을 추가 |
| "단기 이동성 예측 TTL, 국소 이웃 신뢰도 평가" | Section IV-B | 수정 | TTL 계산은 확인, "이웃 신뢰도 평가"는 근거 없어 삭제. 절 번호는 PDF 쪽으로 대체 |
| 저자가 밝힌 한계 | 웨이포인트 이동 패턴, 이동 결정 미피드백 | 삭제 | 원문에서 로버는 frontier 기반 탐색(PDF 3쪽)이며 웨이포인트 가정 근거 없음. 별도 한계 문장 없음 |
| "ARQ/ACK는 DTN 특성상 배제" | 단정 | 수정(완화) | 해당 서술을 찾지 못했다로 변경 |
| "(c) O 1~5, 패킷 손실률" | 서술 | 수정 | O 1과 5의 결과만 확인(1~5 전 구간은 확인하지 못함), "패킷 손실"은 버퍼 폐기 수 |
