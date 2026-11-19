# 게재본 PDF 기준 재검증 보고 (2026-11-18)

대상 3편: Sun 2024(DSMS), Huang 2024(QMNet), Chiun 2025(MARVEL). `archive/papers`의 PDF를 PyMuPDF `sort=True`로 새로 추출해 읽었다. thesis/raw 텍스트(arXiv v1)는 쓰지 않았다. Table II, III, Fig. 5, 6(Sun)과 Fig. 9-11, 17-18(Huang)은 쪽 이미지를 직접 열어 확인했다. 쪽 번호는 게재본 PDF 쪽이다.

## 원문 형태 변경
세 편 모두 "arXiv 선공개본"에서 "게재본"으로 바꿨다.
- Sun: PDF 1쪽 TMC 23권 12호 머리글, 쪽 15080, 수락일 27 August 2024, 1536-1233 저작권 문구.
- Huang: TMC 23권 5호 머리글, 쪽 4739, 수락일 14 July 2023, 저작권 문구. 1쪽 각주는 "Part of the paper has been accepted by GLOBECOM 2022"(이전 카드는 "the paper"로 옮겼음).
- Chiun: ICRA 2025 머리글(May 19-23, Atlanta), 쪽 11392, DOI, 저작권 줄 "979-8-3315-4139-2/25/$31.00 ©2025 IEEE". 수락일 표기는 없음.

## 게재본에서 달라진 수치와 사실
| 카드 | 항목 | 이전(arXiv v1 기준) | 게재본 |
|---|---|---|---|
| Sun | Table II MD-MADDPG 먹이 접촉 | 1.97 | 3.10 |
| Sun | Table III MD-MADDPG(N, L = 3) | 1.074, 충돌 1.72% | 0.928, 충돌 1.60% |
| Sun | Cooperative Navigation 설정 | N, L = 3 한 가지 | N, L = 3과 4(N, L = 4: DSMS 1.009와 2.09%, MD-MADDPG 1.184와 2.24%, SchedNet 1.368과 2.40%) |
| Sun | 빠른 먹이(30%) 설정 | 없음 | DSMS 7.72, MD-MADDPG 2.47, SchedNet 1.06 |
| Sun | 평균 전역 보상 | (v1 서술 MD-MADDPG -10) | DSMS 약 40, MD-MADDPG 약 0, SchedNet 약 -20 |
| Sun | 학습 곡선 통계 | 언급 없음 | 평균 반환과 표준오차 음영, 5시드 |
| Sun | 표 번호와 머리글 | Table 1, "Collisions" | Table II, "Touches" |
| Sun | 대역폭 절제 | PP 24, 40, 72, 104. CN 22, 38, 68, Fig. 9 | CN은 22, 38, 70. 무통신과 완전 통신(PP 128, CN 96), 세분 설정 PP 11개, CN 10개, Fig. 11-13(PDF 15~17쪽). Fig. 9는 CN 통신 분석 그림 |
| Sun | 대역폭 단위 | 바이트, 최소 2바이트 | 단위(units), 실수 1개 = 1 단위, 복소수 1개 = 2 단위, 최소 2 단위. 바이트 표현은 원문에 없음 |
| Sun | 한계와 향후 과제 | 분산 스케줄러, 추가 환경, VDN, QMIX | 분산 스케줄러(지연 한 스텝 뒤 softmax 계산 구상), LAN 또는 QMIX 통합, 전력 배분과 신호 열화 제약. VDN과 "추가 환경" 문장은 게재본에 없음 |
| Huang | ACK의 역할 | "ACK를 받은 에이전트가 이후 라운드의 슬롯 순서를 정한다" | ACK는 질의 슬롯의 점유 확인이며 받은 에이전트는 같은 슬롯을 계속 쓴다. 메시지 단계 순서는 질의 기반 중요도 스케줄링이 정한다 |
| Huang | GLOBECOM 각주 | the paper | Part of the paper |
| Huang | 70% 절약과 2% 저하의 쪽 | PDF 11쪽, 13쪽 | PDF 12쪽(요약 문장과 결론 모두) |
| Huang | 보강 | 없음 | Setting 1, 2 파라미터(L, Nmax, V, p, E), QMIX 비교, 메시지 예측이 약 60% 자원으로 같은 성능, 비교한 Nc 값 |
| Chiun | 쪽 체계 | arXiv 판 p. 1~7 | 게재본 PDF 쪽(성공 정의 PDF 5쪽, 14.2% 본문 PDF 6쪽 등) |
| Chiun | 겹침 비율 순위 | MARVEL "대체로 2위" | 2대, 4대, Table II에서 2위, 8대에서 3위(0.316 > Learnt-Greedy 0.306). MMPF는 모든 조건에서 최저 |
| Chiun | 보강 | 없음 | Table III은 MARVEL 값만 있음, Table II는 90도와 180도, 베이스라인 계산 시간은 싣지 않는다는 서술, 학습 시작 2,000 스텝 등 |

Chiun의 Table I-III 수치(357.5, 416.50, 14.2%, 성공률 등)와 학습 설정은 arXiv v1과 같았다. Huang도 평가 수치(10%, 70%, 2%, T 값, 설정)는 같았다.

## 고친 파일
- 카드 3개: 본문 수치와 쪽 번호 교체, "원문 형태"와 "확인한 파일" 갱신, 기존 검증 기록 뒤에 `## 판본 재검증 기록 (2026-11-18, 게재본 PDF 기준)` 추가.
- `C_comm/_INDEX.md`: Sun, Huang 행의 원문 형태를 "게재본"으로 바꿈. Sun 행 설명의 "바이트 예산", "Fig. 9"를 "단위 예산", "Fig. 11-13"으로 정정. 종합 절의 Sun 인용 문장("바이트 예산을 24~104")을 PP 24~104, CN 22~70, 단위로 정정. Huang 인용 문장(70%, 2%)은 수치가 같아 그대로 둠.
- `B_learning/_INDEX.md`: Chiun 행의 원문 형태를 "게재본"으로 바꿈. 5.1절 표의 Chiun 행은 수치가 같아 그대로 둠. 원문 형태 집계 문장("arXiv 계열 10편")을 "게재본 3편, arXiv 계열 9편"으로 갱신(이 카드의 원문 형태 변경에 따른 계수 정정).
- `C_comm/_verified.bib`(sun2024dynamic, huang2024qmnet)와 `B_learning/_verified.bib`(chiun2025marvel)에서 `note = {Verified against arXiv preprint}` 삭제(앞 항목의 쉼표도 정리).

## 게재본 PDF에서도 확인하지 못한 항목
- Sun: 패킷 손실, ACK, 재전송 서술(없음). 별도 유의성 검정 서술(없음, Table II, III은 평균만).
- Huang: 시드 수, 오차막대, 신뢰구간(없음). 2% 저하의 비교 기준(원문 미명시). 질의 차원 16은 PDF 9쪽 "sQ = 16"으로 확인했으나 이전 카드는 이 값을 적지 않았다.
- Chiun: 시드 수(없음), 가지치기 소거 실험(없음), 통신 지연과 패킷 손실 서술(없음), 수락일(없음). 표의 ± 값이 표준편차인지 분산인지는 캡션("standard deviation")과 본문("variance")이 불일치하여 확정하지 못함.

## 범위 밖에서 발견한 것(수정하지 않음)
- `C_comm/_INDEX.md` 53행은 "D 카드의 수치는 별도 검증 전까지 인용하지 않는 것이 안전하다"고 쓰고 Sun, Huang, Chiun의 정본을 C로 권고한다. 이제 D 카드의 Sun 값이 게재본 기준이며 C 카드도 게재본 기준으로 맞춰졌으므로 이 문장은 갱신이 필요하다. 이번 작업 범위(해당 행과 인용 문장) 밖이라 고치지 않았다.
- D 카드 Sun의 대역폭 절제 쪽 표기("Fig. 11-13, PDF 14-15쪽")는 실제 PDF 15~17쪽이고, "한계 PDF 8쪽 부근"은 IV-B 서술(PDF 8쪽)과 맞다. D 폴더는 읽기 전용이라 수정하지 않았다.
- D 카드 Sun은 MD-MADDPG의 Table III 값(0.928, 1.60% / 1.184, 2.24%)을 적지 않았다.
