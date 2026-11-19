# QMNet: Importance-Aware Message Exchange for Decentralized Multi-Agent Reinforcement Learning

정본 관계: 같은 논문의 카드가 `../C_comm/huang_2024_qmnet_importance_scheduling.md`에 있다. 그 카드는 `thesis/raw`의 arXiv v1 추출본을 읽었다. 이번 검증에서 `archive/papers`의 PDF는 게재본(13쪽)이고 `thesis/raw` 텍스트(14쪽)와 판본이 다르다는 것을 발견했다. 이 카드의 쪽 번호는 게재본 PDF를 기준으로 한다. 이 논문에서 평가 설정의 수치(Setting 1과 2, 16개 프로세스, 2,000 epoch, 100,000 에피소드, 70%와 2%)는 두 판본에서 같았다.

## 서지
- 저자: Xiufeng Huang, Sheng Zhou
- 제목: QMNet: Importance-Aware Message Exchange for Decentralized Multi-Agent Reinforcement Learning
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2024년 / 23권 5호 / 4739-4751쪽 / 2024년 5월
- DOI 또는 arXiv ID: 10.1109/TMC.2023.3296726 (arXiv:2307.09051v1)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\archive\papers\QMNet Importance-Aware Message Exchange for Decentralized Multi-Agent Reinforcement Learning.pdf(게재본 13쪽, 텍스트를 추출해 읽음), C:\AIMLAB\thesis\raw\QMNet Importance-Aware Message Exchange for Decentralized Multi-Agent Reinforcement Learning.md(arXiv v1 14쪽, 참고). 서지 독립 확인: https://api.crossref.org/works/10.1109/TMC.2023.3296726 (제목, 저자 2명, 23권 5호, 4739-4751쪽, 2024-05 일치)
- 원문 형태: 게재본 PDF (증거: PDF 1쪽 머리글 "IEEE TRANSACTIONS ON MOBILE COMPUTING, VOL. 23, NO. 5, MAY 2024", 쪽 번호 4739, "Manuscript received 28 April 2023; accepted 14 July 2023", "1536-1233 (c) 2023 IEEE" 저작권 문구). thesis/raw 텍스트는 arXiv v1("arXiv:2307.09051v1 [cs.AI] 18 Jul 2023")이다. 원문 각주는 이 논문의 학회판이 GLOBECOM 2022에 수락됐다고 쓴다.

## 문제 정의
분산 MARL에서 메시지 교환은 협력을 돕지만 무선 자원(시간 슬롯, 대역폭)을 소비한다. 송신자 중심 방송이나 고정 스케줄링은 수신자의 필요를 반영하지 못해 불필요한 메시지가 채널을 쓴다고 서술한다(Abstract, Section I).

## 해결 방법과 핵심 아이디어
QMNet은 수신 에이전트가 질의(query)를 먼저 보내고 송신 에이전트가 그 질의에 맞춘 짧은 메시지를 만드는 두 단계 구조, 메시지 중요도(영향도 기반과 차이 기반 두 근사) 기반 스케줄링, 중요도에 비례한 경합 확률을 쓰는 분산 다중 접속(CSMA 계열)을 결합한다. 스케줄되지 못해 메시지를 받지 못한 에이전트는 과거 메시지 이력으로 보완한다(메시지 예측). 학습은 A3C다(Section III-V). 세부는 정본 C 카드를 따른다. 질의 차원 16은 이전 카드의 서술이며 이번에 원문에서 다시 찾지 않았다.

## 성능 기여
- 중앙 스케줄링 환경(Traffic Junction)에서 성능 저하 2% 미만으로 통신 자원 약 70%를 절감한다고 서술한다(Section VI 중앙 스케줄링 절 끝의 요약과 Section VII, PDF 12쪽). 이 수치가 Abstract에 있는지는 확인하지 못함.
- 스케줄 가능 에이전트 수 N_c가 3(Setting 1) 또는 4(Setting 2)일 때 IC3Net과 SchedNet보다 10% 이상 좋다고 서술한다(Section VI, Fig. 9-10, PDF 10쪽). 지표는 교차로 평균 통과 시간(rounds)이다.
- 분산 다중 접속(Fig. 17-18, PDF 12쪽): 중요도 인지 경합 메커니즘이 일반 CSMA와 다른 비교 방식보다 낫고 중앙 스케줄링에 가까운 성능이라고 서술한다. "충돌 문제를 해결"했다는 이전 카드의 표현은 근거 부족이라 지웠다.

## 평가 규모와 관행
- 환경·데이터: 합성 Traffic Junction. Setting 1은 L=14, N_max=10, V=0, p=0.1, E=40, Setting 2는 L=18, N_max=15, V=1, p=0.1, E=60(PDF 9쪽 Section VI-A 목록).
- 에이전트 수: 동시에 존재하는 차량의 최대 수 10(Setting 1)과 15(Setting 2).
- 기준선: 중앙 스케줄링 비교는 QMIX, IC3Net, SchedNet 3개와, 구조 소거용 CommNet 및 CommNet + message block 비교(Fig. 7-8). 이전 표의 "4개"는 CommNet까지 센 값이다. 분산 다중 접속 비교는 일반 CSMA, IC3Net의 CSMA, SchedNet의 CSMA 3개(PDF 12쪽 Section VI-C 서술).
- 반복·시드: A3C, 16개 프로세스, 2,000 epoch 학습. 평가는 100,000 에피소드 평균(PDF 9쪽). 시드 수와 시드별 분산에 대한 보고를 찾지 못했다.
- 통계 보고: 본문에서 오차막대, 신뢰구간, 검정 언급을 찾지 못했다. Fig. 9-11(PDF 10쪽)을 직접 열어 확인했고 오차막대 없는 선 그래프였다. Fig. 7-8, 12-18은 열어 보지 않았다.
- 보류·일반화 평가: 같은 환경 파라미터에서 자원 제약(N_c, T)과 메시지 크기만 바꾼다. 원문에서 보류 환경 평가를 찾지 못함.
- 실제 장비·실측: 시뮬레이션만, 시간 슬롯 단위 다중 접속 모형. 패킷 손실에 대한 대응과 재전송을 고려한 스케줄링, 에이전트 계산 비용을 함께 고려하는 설계가 향후 과제라고 Section VII에 서술한다(PDF 12쪽).
- 쪽수: 게재본 13쪽(4739-4751, Crossref). arXiv v1은 14쪽(별도 표기).

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 패킷 손실 대처, 재전송을 고려한 스케줄링 정책, 에이전트 계산 비용 고려를 향후 연구로 제시(Section VII, PDF 12쪽).
- 원문 검토 기반(추정): 단일 환경(Traffic Junction)에서만 평가하고 지도 탐색은 다루지 않는다.

## 본 연구와의 관련성 및 차별점
- 관련 질문 3번(제한된 무선 자원에서의 메시지 선택)과 닿는 것으로 보인다(추정). 질문 1과의 관련은 이 논문에서 확인하지 못함.
- 차이: 이 논문은 시간 슬롯 기반 모형이고 패킷 손실과 재전송을 향후 과제로 둔다. 본 연구는 패킷 수준 모형이다. 본 연구 모형의 세부(MTU 분할, 큐, 최대 재전송 횟수)는 이 논문에서 다루지 않는 영역이다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지(제목, 저자, 권, 호, 쪽, 월, DOI) | 위와 같음 | 확인됨 | Crossref(위 URL) |
| 원문 형태 | arXiv 선공개본 | 수정 | archive/papers의 PDF는 게재본(머리글, 수락일, 저작권). thesis/raw만 arXiv v1 |
| "평가한 선공개본 14쪽, 게재본 13쪽" | 쪽수 칸 | 수정 | PDF 13쪽(게재본)과 thesis/raw 14쪽(arXiv v1)을 구분해 표기 |
| 통신 자원 70% 절감, 성능 저하 2% 이내 | Section 6.2.2 | 확인됨(수정) | Section VI 요약 문장과 Conclusion(PDF 12쪽). "less than 2%"로 서술. 절 번호 "6.2.2"는 확인하지 못해 삭제, "11쪽"은 PDF 12쪽 |
| IC3Net, SchedNet 대비 10% 이상 향상(N_c=3, 4) | Fig. 9, 10 | 확인됨 | PDF 10쪽 서술, Fig. 9-10 |
| "일반 CSMA의 충돌 문제를 해결하고 중앙 스케줄링에 필적" | Fig. 17, 18 | 수정 | 원문은 outperforms와 "almost the same" 수준의 서술(PDF 12쪽). "해결"은 삭제 |
| Setting 1과 2 파라미터(L, N_max, V, p, E) | 위와 같음 | 확인됨 | PDF 9쪽 |
| 중앙 기준선 "4개 QMIX, CommNet, IC3Net, SchedNet" | 위와 같음 | 수정 | QMIX, IC3Net, SchedNet 3개 + CommNet 구조 소거 비교 |
| 분산 기준선 3개(CSMA 계열) | 위와 같음 | 확인됨 | PDF 12쪽 |
| A3C 16 프로세스, 100,000 에피소드, 시드 보고 없음 | 위와 같음 | 확인됨 | PDF 9쪽, "seed" 검색 결과 없음. 2,000 epoch는 추가 |
| 오차막대·CI·검정 없음 | 위와 같음 | 확인됨(부분) | Fig. 9-11 열람 확인, 나머지 그림 미열람 |
| 보류 평가 없음 | 위와 같음 | 수정 | "원문에서 찾지 못함"으로 완화 |
| 패킷 손실과 재전송은 향후 과제 | 원문 13쪽 | 확인됨 | PDF 12쪽 Conclusion |
| 질의 16차원, 상위 N_c 선택 | 해결 방법 | 확인하지 못함 | 이번에 원문 재확인하지 않음(질의 크기) |
| "분산/오차 범위 표현이 생략" 한계 | 원문 검토 기반 | 확인됨 | 위 통계 행과 같은 근거 |
