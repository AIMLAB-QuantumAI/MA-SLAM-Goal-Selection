# Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth

정본 관계: 같은 논문의 카드가 `../C_comm/sun_2024_dynamic_size_message_scheduling.md`에 있다. 그 카드는 `thesis/raw`의 arXiv v1 추출본을 읽었다. 이번 검증에서 `archive/papers`의 PDF는 arXiv본이 아니라 게재본(18쪽)이고 `thesis/raw` 텍스트(11쪽)와 판본이 다르다는 것을 발견했다. 이 카드의 수치와 쪽 번호는 게재본 PDF 텍스트를 기준으로 하고, arXiv v1과 다른 곳은 표시한다.

## 서지
- 저자: Qingshuang Sun, Denis Steckelmacher, Yuan Yao, Ann Nowé, Raphaël Avalos
- 제목: Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2024년 / 23권 12호 / 15080-15097쪽 / 2024년 12월
- DOI 또는 arXiv ID: 10.1109/TMC.2024.3452986 (arXiv:2306.10134v1)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\archive\papers\Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.pdf(게재본 18쪽, PyMuPDF로 텍스트 추출해 읽음), C:\AIMLAB\thesis\raw\Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.md(arXiv v1 11쪽, 참고). 서지 독립 확인: https://api.crossref.org/works/10.1109/TMC.2024.3452986 (제목, 저자 5명, 23권 12호, 15080-15097쪽, 2024-12 일치)
- 원문 형태: 게재본 PDF (증거: PDF 1쪽 머리글 "IEEE TRANSACTIONS ON MOBILE COMPUTING, VOL. 23, NO. 12, DECEMBER 2024", 쪽 번호 15080, "Received 13 February 2024; revised 4 August 2024; accepted 27 August 2024", "1536-1233 (c) 2024 IEEE" 저작권 문구, PDF 메타데이터 subject에 같은 DOI). 단 thesis/raw 텍스트는 arXiv v1("arXiv:2306.10134v1 [cs.LG] 16 Jun 2023")이라 판본이 다르다.

## 문제 정의
대역폭이 제한된 MARL 통신에서 기존 알고리즘이 고정 크기 메시지를 보내거나 아예 보내지 않는 이진 선택을 제공한다고 서술한다(Abstract). 에이전트별 메시지 크기를 가변으로 조절해 대역폭을 더 세밀하게 쓰는 것이 목표다.

## 해결 방법과 핵심 아이디어
DSMS(Dynamic Size Message Scheduling)는 중앙 스케줄러가 에이전트가 낸 메시지 유용도 점수로 총 대역폭 예산 B(단위 기반)를 에이전트별로 나누고, 각 에이전트가 메시지를 이산 푸리에 변환(DFT)해 할당량에 맞춰 고주파 성분을 잘라 보내며 수신 쪽이 역변환으로 복원한다(Section III-IV). 중앙 비평자를 쓰는 중앙 학습, 분산 실행 구조다. 세부는 정본 C 카드를 따른다.

## 성능 기여
- 대역폭 B=64에서 Predator Prey(포식자의 먹이 접촉 보상 기반 전역 보상)의 최종 평균 전역 보상이 DSMS는 약 40이고 MD-MADDPG와 SchedNet은 각각 약 0과 약 -20이라고 서술한다(게재본 PDF 13쪽 Section V-C, Fig. 5). arXiv v1 텍스트는 이를 -10과 -20으로 적어 값이 다르다.
- 먹이 접촉 횟수(Table II, PDF 12쪽 표): 먹이 속도가 같은 설정에서 DSMS 11.42, MD-MADDPG 3.10, SchedNet 0.97. 먹이가 30% 빠른 설정에서 DSMS 7.72, MD-MADDPG 2.47, SchedNet 1.06. arXiv v1 표에는 MD-MADDPG 1.97, 빠른 먹이 설정이 없다.
- Cooperative Navigation(Table III, PDF 13쪽): N, L = 3에서 DSMS의 평균 최소 거리 0.799와 충돌률 1.45%, N, L = 4에서 1.009와 2.09%. SchedNet은 N, L = 3에서 충돌률이 가장 낮은 1.16%이나 성능은 낮다고 서술한다(PDF 13쪽).
- 대역폭 변화 소거 실험(Fig. 11-13, PDF 14-15쪽): 본문 서술로는 모든 0이 아닌 대역폭에서 완전 통신에 가까운 성능을 보인다. 게재본은 11개 대역폭에서 학습 마지막 1,000 에피소드 평균 보상(5개 시드 평균)을 정규화해 비교한다.

## 평가 규모와 관행
- 환경·데이터(게재본 PDF 11쪽 Section V-A): 다중 입자 환경(MPE) 2종에 부분 관측을 추가. Predator Prey는 포식자 4대, 먹이 1대, 장애물 1개, 숲 2개, 포식자 관측은 환경의 최대 25%. 먹이 속도는 포식자와 같은 경우와 30% 빠른 경우 두 가지. Cooperative Navigation은 N 에이전트와 L 랜드마크(N, L = 3과 4)이고 리더 에이전트 관측은 환경의 최대 50%, 나머지 25%.
- 에이전트 수: PP 포식자 4대, CN 3대 또는 4대. 이전 표의 "3~4대"는 맞다.
- 기준선: 2개(MD-MADDPG, SchedNet). CN에는 최적 보상 상한선(Optimal Reward Upper Bound)이 그림에 추가로 표시되고(Fig. 6), 소거 실험에 무통신, 완전 통신이 있다.
- 반복·시드: 5개 서로 다른 시드의 평균(PDF 12쪽). 학습 PP 50,000 에피소드(에피소드당 50스텝), CN 150,000 에피소드(N, L = 3은 20스텝, N, L = 4는 25스텝). 최종 정책은 시드당 200 에피소드, 총 1,000 에피소드로 평가해 Table II, III을 얻는다(PDF 13쪽).
- 통계 보고(게재본): Fig. 5와 6 캡션이 "평균 반환과 표준오차(standard error)"를 서술하고 그림에 음영 밴드가 있다(Fig. 5, 6을 직접 열어 확인). Table II는 평균만 있고 표준편차 열이 없다(표를 직접 열어 확인). 유의성 검정(p-value)은 찾지 못했다. arXiv v1 텍스트에는 표준오차 서술이 없다.
- 보류·일반화 평가: 같은 시나리오에서 학습과 평가. 원문에서 보류 환경 평가를 찾지 못함.
- 실제 장비·실측: 시뮬레이션만. 총 대역폭 B를 단위로 나누는 모형(게재본 PDF 8쪽: 실수 1개의 전송이 1 단위, 게재본 PDF에 "byte" 표현은 없음)이며 패킷 헤더, 큐, 손실, 재전송에 대한 서술을 찾지 못함.
- 쪽수: 게재본 18쪽(15080-15097, Crossref). arXiv v1은 11쪽(별도 표기).

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 대역폭 할당이 중앙 스케줄러에서 관리되며 분산 방식은 향후 연구로 계획한다고 서술(PDF 8쪽 부근 서술), Conclusion은 DSMS를 LAN이나 QMIX 같은 오프폴리시 가치 기반 방식과 통합하는 것을 향후 연구로 쓴다(PDF 17쪽). arXiv v1은 VDN, QMIX, LAN을 든다.
- 원문 검토 기반(추정): 규모가 3~4대 입자 환경이고 격자 지도 탐색이나 능동 SLAM은 다루지 않는다.

## 본 연구와의 관련성 및 차별점
- 관련 질문 3번(대역폭 한도 아래 메시지 크기 조절)과 닿는 것으로 보인다(추정). 질문 2와의 관련은 확인하지 못함.
- 차이: 이 논문은 총 대역폭 예산(단위 기반)을 에이전트들에게 나누는 이상화된 공유 채널이고 에이전트 3~4대의 입자 환경이다. 본 연구는 패킷 수준 모형과 점유 격자 탐색이다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지(제목, 저자, 권, 호, 쪽, 월, DOI) | 위와 같음 | 확인됨 | Crossref(위 URL) |
| 원문 형태 | arXiv 선공개본 | 수정 | archive/papers의 PDF는 게재본(머리글, 수락일, 저작권). thesis/raw 텍스트만 arXiv v1 |
| "평가한 선공개본은 11쪽" | 쪽수 칸 | 수정 | thesis/raw는 11쪽이나 PDF는 18쪽 게재본 |
| 평균 반환 40, MD-MADDPG -10 | Fig. 6(a) | 수정 | 게재본은 약 0과 -20(PDF 13쪽). -10은 arXiv v1 서술 |
| 먹이 접촉 11.42, SchedNet "2.5회 미만" | Table 1 | 수정 | 게재본 Table II: 11.42, 3.10, 0.97, 빠른 설정 7.72, 2.47, 1.06 |
| "Cooperative Navigation에서 baseline보다 높은 총 보상" | Fig. 6(b) | 확인됨 | PDF 13쪽 서술, Fig. 6에 상한선 곡선 있음 |
| 절제 연구 대역폭 24, 40, 72 | Fig. 9 | 수정 | 게재본은 11개 대역폭, Fig. 11-13, PDF 14-15쪽(arXiv v1은 24, 40, 72, 104 / 22, 38, 68) |
| MPE 2종, PP 포식자 4대, CN 3대 | 위와 같음 | 확인됨 | PDF 11쪽 |
| CN "3 에이전트 중 1대 리더 50%, 2대 25%" | 위와 같음 | 수정 | 게재본은 N, L = 3과 4 두 설정 |
| 기준선 2개 SchedNet, MD-MADDPG | 위와 같음 | 확인됨 | PDF 11쪽 |
| 5개 시드, PP 5만, CN 15만 에피소드, 시드당 200, 총 1,000 | 위와 같음 | 확인됨 | PDF 12-13쪽 |
| "5개 시드 분산 밴드" | 통계 | 수정 | 게재본 캡션은 표준오차 밴드. 분산이라 쓴 곳은 arXiv v1에도 없음 |
| "1,000 에피소드 평균 및 표준편차 표" | 통계 | 수정 | 표는 평균만, 표준편차 열 없음(Table II 직접 열람) |
| 유의성 검정 없음 | 위와 같음 | 확인됨 | 원문 텍스트 검색에서 검정 서술 없음 |
| 보류 환경 없음 | 위와 같음 | 수정 | "원문에서 찾지 못함"으로 완화 |
| 실제 로봇 0대, 이상적 공유 채널 | 위와 같음 | 확인됨 | 모형 서술 |
| "toy particle 환경", "TMC가 받아들인 핵심 선례" 평가 표현 | 위와 같음 | 삭제 | 근거 없는 평가 표현 |
| 한계 "중앙 스케줄러, 분산 방식과 VDN·QMIX 확장" | 저자가 밝힌 한계 | 수정 | 게재본 PDF 17쪽은 LAN 또는 QMIX 통합을 쓰고 VDN은 arXiv v1에만 있음 |
