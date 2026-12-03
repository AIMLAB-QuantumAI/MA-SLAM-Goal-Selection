---
title: "Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth"
authors:
  - "Qingshuang Sun"
  - "Denis Steckelmacher"
  - "Yuan Yao"
  - "Ann Nowé"
  - "Raphaël Avalos"
year: 2024
venue: "IEEE Transactions on Mobile Computing (TMC)"
archive_path: "archive/papers/Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.pdf"
raw_path: "thesis/raw/Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.md"
tags:
  - MARL
  - Bandwidth-Constrained
  - Message-Scheduling
  - Fourier-Transform
  - TMC
---

# Sun 2024 — Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth

## 1. 기본 정보 및 서지 사항

- 논문 제목: Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth
- 저자: Qingshuang Sun, Denis Steckelmacher, Yuan Yao, Ann Nowé, Raphaël Avalos (AI Lab, Vrije Universiteit Brussel & Northwestern Polytechnical University)
- 발표 연도: 2024년 (arXiv 선공개 2023년)
- 게재지: IEEE Transactions on Mobile Computing (TMC)
- 원본 파일 경로:
  - PDF 원본: [Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.pdf](file:///C:/AIMLAB/archive/papers/Dynamic%20Size%20Message%20Scheduling%20for%20Multi-Agent%20Communication%20Under%20Limited%20Bandwidth.pdf)
  - 추출 텍스트: [Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.md](file:///C:/AIMLAB/thesis/raw/Dynamic%20Size%20Message%20Scheduling%20for%20Multi-Agent%20Communication%20Under%20Limited%20Bandwidth.md)

## 2. 핵심 아이디어 및 방법론 요약

이 논문은 기존 협력 멀티에이전트 강화학습(MARL) 통신 기법(SchedNet, MD-MADDPG 등)이 채널 할당 시 고정 크기 메시지를 전송하거나 아예 전송하지 못하는 이진(binary) 선택 구조로 인해 대역폭 낭비와 핵심 에이전트의 통신 차단을 초래한다는 한계를 극복하고자 동적 크기 메시지 스케줄링(DSMS)을 제안한다. 각 에이전트는 이전 수신 메시지와 스케줄러 가중치가 포함된 관측-행동 이력을 LSTM으로 압축하고 개별 MLP를 통해 메시지 효용 스칼라 u_i를 평가한다. 중앙 스케줄러는 검벨-소프트맥스(Gumbel-Softmax)를 통해 가중치 w_i를 계산한 뒤 전체 대역폭 B와 에이전트 수 n에 대해 b_i = 2 * soft_ceil((B/2 - n) * w_i) 식을 사용하여 바이트 단위의 대역폭 b_i를 동적으로 할당한다(각 에이전트당 최소 2바이트 보장 및 총합 B 이하 보장). 에이전트가 생성한 p차원(실험에서 p=32) 실수 메시지는 이산 푸리에 변환(DFT)을 거치며, 실수 신호의 에르미트 대칭성(Hermitian symmetry) 덕분에 양의 주파수 성분(0 ~ floor(p/2))만 남긴 후 할당된 대역폭에 맞춰 상위 b_i/2개 복소 주파수 성분만 클리핑(clipping)하여 전송한다. 수신 에이전트는 역 푸리에 변환(IDFT)으로 메시지를 복원하여 평균 집계 후 행동 정책에 반영하며, 전체 시스템은 MADDPG의 중앙 비평자(centralized critic)가 스케줄러 가중치를 함께 입력받아 종단간(end-to-end)으로 학습된다. 부분 관측 환경의 포식자-피식자(Predator Prey, 4대 포식자) 및 협력 내비게이션(Cooperative Navigation, 3대 에이전트) 실험에서 대역폭 B=64 설정 하에 DSMS는 포식자-피식자 평균 포획률 11.42회(MD-MADDPG 1.97회, SchedNet 0.97회 대비 대폭 향상)와 협력 내비게이션 평균 목표 거리 0.799(MD-MADDPG 1.074, SchedNet 1.581 대비 우수)를 달성했다.

## 3. MA-SLAM-Goal-Selection 연구와의 연결 및 TMC 투고 전략 포지셔닝

Sun et al.의 연구는 우리 MA-SLAM-Goal-Selection 연구가 목표로 하는 IEEE Transactions on Mobile Computing (TMC)의 가장 직접적인 게재 선례이자 포지셔닝 기준점이다.

TMC 투고 시 우리 연구의 학술적 포지셔닝 전략과 인용 방안은 다음과 같다.

첫째, TMC 게재 적합성(venue alignment) 논거 구축이다. 모바일 다중 에이전트 시스템에서 무선 대역폭 제약 하의 적응형 통신 스케줄링과 자원 할당 문제가 IEEE TMC의 핵심 관심사임을 입증하는 직접적 선례로 Sun et al.을 본문에 인용한다. 즉, 협력 이동 에이전트 간의 통신 최적화와 모바일 컴퓨팅 자원 제약이 결합된 MARL 시스템 연구가 TMC의 최신 연구 흐름에 정확히 부합함을 서론(Introduction)과 관련 연구(Related Work)에서 명시한다.

둘째, 동적 통신 압축 및 자원 할당 아이디어의 확장이다. DSMS는 신경망 잠재 벡터의 주파수 도메인 압축(DFT)을 사용했으나, 능동 SLAM 환경에서는 지도 프론티어(frontier), 센서 관측 그리드, 목표 입찰(bid) 메시지의 의미론적 가치(semantic value)가 매우 상이하다. 우리는 Sun et al.의 가변 크기 스케줄링 개념을 지도 탐색 맥락으로 발전시켜, 대역폭 상태에 따라 공간 불확실성 감소량이 큰 핵심 목표 후보 정보만을 압축·선별 전달하는 통신 인식형 목표 선택 정책 설계의 모티브로 삼는다.

셋째, 차별점 극대화를 통한 기여도 부각이다. Sun et al.이 3~4대의 단순 파티클 환경(MPE)에서 이상화된 바이트 단위 중앙 스케줄러를 검증한 반면, 우리 연구는 16대의 실제 이동 로봇 스웜 규모에서 2D/3D 연속 공간 능동 SLAM을 수행하며 실제 무선 전송 계층의 패킷 드롭과 전송 지연을 반영한다는 점에서 모바일 컴퓨팅 시스템 수준의 실용성과 확장성을 한 단계 격상시켰음을 논문의 주요 차별점으로 내세운다.

## 4. 연구의 한계 및 우리 연구의 기여 공백 분석

저자가 직접 밝힌 명시적 한계로, DSMS는 모든 에이전트의 효용 u_i를 수집하여 대역폭을 나누어주는 중앙 집중형 스케줄러(centralized scheduler)에 의존하고 있어 에이전트 수가 늘어날 때 중앙 병목이 발생할 수 있으며 저자들은 이를 분산 예약 방식으로 전환하는 것을 향후 과제로 남겼다. 또한 가치 기반 오프폴리시 알고리즘(VDN, QMIX, LAN)과의 결합이나 다양한 복잡 환경에서의 검증이 이루어지지 못했다.

이와 더불어 본 논문이 다룬 환경은 3~4대의 에이전트가 움직이는 2D 단순 파티클 환경(MPE)에 국한되어 있어 수십 대 단위의 대규모 로봇 편대 확장성 검증이 부재하다.

가장 중요한 시스템적 한계는 실제 모바일 컴퓨팅 네트워크의 물리적 특성인 무선 전송 계층(transport layer) 프로토콜, 패킷 헤더 오버헤드, 네트워크 혼잡에 따른 패킷 손실, 큐잉 및 전송 지연 분산 등을 전혀 모델링하지 않고 추상적인 바이트 수치로만 대역폭을 단순화했다는 점이다.

이러한 한계는 우리 MA-SLAM-Goal-Selection 연구의 핵심 기여 공백을 완벽하게 정의한다. 우리 연구는 16대 로봇 규모의 실질적 확장성을 다루고, UDP 패킷 수준의 손실·지연 모델을 포함하는 정밀한 전송 계층 통신 모델을 구축하며, 협력 능동 SLAM의 공간 탐색 목표 선택 정책과 통신 스케줄링을 분산형 강화학습으로 결합함으로써 Sun et al.의 이상화된 한계를 극복하고 실세계 모바일 시스템 연구로서의 완성도를 달성한다.

## 5. 정오표 (2026-11-10, TASK-179)

위 1절에서 4절의 본문은 작성 당시 그대로 보존한다. 아래는 서지 사항에 관한 정정과 보강이다.

### 5.1 TMC 게재본 서지 확정

이 노트의 frontmatter와 1절이 적은 게재지 "IEEE Transactions on Mobile Computing"은 **옳았다.** TASK-177이 이를 "미확인"으로 내렸던 것은 보유 PDF에 저널 헤더가 없었기 때문이며, 게재본 자체는 존재한다. Crossref DOI 단건 조회로 확인한 게재본 서지는 다음과 같다.

| 항목 | 값 |
|---|---|
| 게재지 | IEEE Transactions on Mobile Computing |
| 권, 호 | 23권 12호 |
| 페이지 | 15080에서 15097쪽 |
| 게재 월 | 2024년 12월 (`published-print`) |
| DOI | 10.1109/TMC.2024.3452986 |
| 저자 | Qingshuang Sun, Denis Steckelmacher, Yuan Yao, Ann Nowé, Raphaël Avalos |
| 유형 | journal-article |

확인 경로는 `https://api.crossref.org/works/10.1109/tmc.2024.3452986`이고 접근 일자는 2026-11-10이다.

### 5.2 보유 PDF는 arXiv 선공개본이다

`archive/papers/Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.pdf`는 **arXiv:2306.10134v1(2023-06-16) 선공개본이며 저널 게재본이 아니다.** 추출본 53행이 `arXiv:2306.10134v1 [cs.LG] 16 Jun 2023`이고 본문에 저널 헤더와 권, 호, 페이지가 없다. Unpaywall 판정도 `green`, `submittedVersion`이다.

연구실 논문 작성 규칙 6.1절은 동일 논문의 arXiv 선공개본과 정식 출판본이 모두 존재하면 예외 없이 정식 출판본을 인용하라고 정한다. 따라서 **인용은 5.1절의 게재본 서지로 한다.**

### 5.3 선공개본으로 본문을 읽을 때의 주의

보유 선공개본은 11쪽이고 게재본은 18쪽 분량(15080에서 15097)이다. 7쪽 차이가 있으므로 다음을 지킨다.

- 2절에 적힌 수치(포획률 11.42회, MD-MADDPG 1.97회, SchedNet 0.97회, 목표 거리 0.799 등)는 선공개본 기준이다. 원고에 옮길 때는 게재본에서 다시 확인한다.
- 표 번호, 그림 번호, 절 번호를 선공개본 기준으로 인용하지 않는다.
- 4절에 적은 저자 명시 한계(중앙 집중형 스케줄러 병목, 가치 기반 오프폴리시 미결합)도 게재본에서 재확인이 필요하다. 심사 과정에서 한계 서술이 바뀌는 경우가 흔하다.

게재본 PDF는 페이월 때문에 확보하지 못했다. 기관 접근으로 받으면 위 항목들을 갱신해야 한다.

### 5.4 TMC 게재 선례 서술 정정

3절은 이 논문을 "TMC의 가장 직접적인 게재 선례이자 포지셔닝 기준점"이라고 적었다. 게재본이 확인되었으므로 이 서술 자체는 유지할 수 있다. 다만 TASK-179 조사에서 우리 주제에 더 가까운 TMC 게재 논문이 확인되었으므로, Introduction의 venue 정합성 근거는 이 논문 단독이 아니라 아래와 함께 구성하는 것이 낫다.

- Ge et al. 2025, Hermes. 대역폭 인식 지도 증류로 협력 SLAM의 전송량을 줄인다. 통신 혼잡이 지도 불일치로 이어지는 문제 인식이 우리와 거의 같다. TMC 24권 8호 7554에서 7567쪽, DOI 10.1109/TMC.2025.3549367
- Yu et al. 2024. 대역폭 상한 아래 메시지 양자화와 엔트로피 감소. TMC 23권 7호 7771에서 7784쪽, DOI 10.1109/TMC.2023.3339213
- Huang and Zhou 2024, QMNet. 중요도 기반 메시지 스케줄링. TMC 23권 5호 4739에서 4751쪽, DOI 10.1109/TMC.2023.3296726

전체 목록과 BibTeX 초안은 [[../research/proposal/20261110_tmc_venue_citations|20261110_tmc_venue_citations]]에 있다.
