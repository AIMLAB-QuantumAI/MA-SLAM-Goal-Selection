# The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games

## 서지
- 저자: Chao Yu, Akash Velu, Eugene Vinitsky, Jiaxuan Gao, Yu Wang, Alexandre Bayen, Yi Wu
- 제목: The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games
- venue(학술지·학회 전체 이름): Advances in Neural Information Processing Systems 35 (36th Conference on Neural Information Processing Systems, NeurIPS 2022), Datasets and Benchmarks Track. 개최지 New Orleans, Louisiana, USA, 2022-11-28~12-09 (Crossref 행사 정보)
- 연도 / 권(호) / 쪽 / 월: 2022 / NeurIPS 35권 / pp. 24611-24624 / 11~12월(학회 기간)
- DOI 또는 arXiv ID: 10.52202/068431-1787 (Crossref 제목 일치), arXiv:2103.01955v4 [cs.LG] 4 Nov 2022
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games.md. 서지 대조: https://api.crossref.org/works/10.52202/068431-1787
- 원문 형태: arXiv 선공개본 (증거: 원문 49행 "arXiv:2103.01955v4 [cs.LG] 4 Nov 2022", 48행 "36th Conference on Neural Information Processing Systems (NeurIPS 2022) Track on Datasets and Benchmarks", 출판사 쪽 번호 없음). 게재 승인 후 버전으로 보이나 출판본 확인은 하지 못했다. 아래는 절과 표 번호로 인용한다.

## 문제 정의
저자들은 협력 다중 에이전트 RL에서 PPO가 오프폴리시 방법보다 표본 효율이 크게 낮다는 믿음이 있다고 서술하고(초록, 서론), 도메인 특화 변경 없이 PPO 기반 MAPPO(중앙 가치 함수)와 IPPO(지역 입력 가치 함수)가 네 가지 협력 벤치마크(MPE, SMAC, Google Research Football, Hanabi)에서 경쟁력 있는 성능을 내는지 실험으로 조사한다(Section 1, 3).

## 해결 방법과 핵심 아이디어
- 구현 요인 다섯 가지를 소거 실험으로 분석하고 권고(Suggestion)를 제시한다(Section 5): (1) 가치 정규화(PopArt 식의 가치 목표 표준화, Suggestion 1), (2) 가치 함수 입력에 지역 에이전트별 특징과 전역 특징을 함께 사용(Suggestion 2), (3) 에폭과 미니배치: 어려운 환경에서 10 에폭 이하, 쉬운 환경에서 15 에폭, 그리고 미니배치 분할 없이(1 미니배치) 학습하는 쪽이 대부분 맵에서 가장 좋음(Suggestion 3), (4) 클리핑 비율 epsilon을 0.2 미만으로 유지(Suggestion 4), (5) 큰 배치(Suggestion 5).
- 엔트로피 계수는 부록 하이퍼파라미터 표에서 격자 탐색 후보 [0.01, 1]에 포함되고, 채택값의 예로 Hanabi 표에 0.01, 0.015가 있다. 엔트로피 규제의 영향을 분석한 절은 없다.

## 성능 기여
- 비교 환경과 기준(Section 4): SMAC(QMix, RODE와 비교), GRF(QMix, CDS, TiKick), MPE(MADDPG, QMix), Hanabi(SAD, VDN). 부록 D에서 QPlex, CWQMix, AIQMix와도 비교.
- 시드와 예산: SMAC은 6개 시드의 중앙값 승률과 표준편차, 수렴 또는 1천만 환경 스텝까지 학습. GRF는 6개 시드 평균, 2개 시나리오(CA hard, Corner)는 5천만, 나머지는 2천5백만 환경 스텝. MPE는 10개 시드. Hanabi는 3개 이상 시드(Section 4.1~4.4, Table 1~3 설명).
- SMAC Table 1(열: MAPPO(FP), MAPPO(AS), IPPO, QMix, RODE*, MAPPO*(FP), MAPPO*(AS)): corridor MAPPO(FP) 100.0, MAPPO(AS) 98.4, IPPO 98.4, QMix 84.4. 27m_vs_30m MAPPO(FP) 93.8, IPPO 69.5, QMix 39.1. 3s5z_vs_3s6z MAPPO(FP) 84.4, MAPPO(AS) 63.3, IPPO 82.8, QMix 82.8. 본문은 MAPPO와 IPPO가 대부분 맵에서 QMix와 동등 이상이고 14개 맵 중 10개에서 RODE와 같거나 낫다고 서술한다(Section 4.3).
- GRF: MAPPO가 CDS와 비교해 다른 오프폴리시 방법보다 낫고, TiKick보다 5개 시나리오 중 4개에서 낫다고 서술한다(Section 4.4).
- 가치 정규화(Fig. 2): MPE Spread에서 에피소드 반환이 -200 아래에서 0 사이이며, 이 환경에서 가치 정규화가 "critical"이라고 서술한다. SMAC 일부 맵에서도 개선하거나 분산을 줄인다. 구체 반환값 수치(-50 등)는 본문에 없다. 저자는 가치 정규화가 학습을 "never hurts"라고 쓴다.

## 한계 및 후속 연구 과제
- 저자가 밝힌 한계(Section 6): 벤치마크가 모두 이산 행동, 협력 과제, 대체로 동질적 에이전트이다. 경쟁 게임, 연속 행동, 이질적 에이전트는 향후 과제. 이 연구는 주로 실험적이고 PPO의 이론을 직접 분석하지 않는다.
- 원문에서 해당 논의를 찾지 못한 것: 물리 로봇이나 느린 시뮬레이터에서 학습 시간이 길다는 서술, 공간 로보틱스에서의 인코더 설계 문제.

## 본 연구와의 관련성 및 차별점
- 열린 질문 2와 관련되는 것으로 보임(추정). 이 논문은 IPPO와 MAPPO 구현 요인 다섯 가지를 게임 벤치마크에서 점검한 사례이다. 본 연구의 IPPO 설정을 이 권고에 대응시키는 점검 목록으로 쓸 수 있다는 것은 카드 작성자의 추정이다.
- 학습량(환경 스텝)이 많아야 한다거나 엔트로피 계수 범위가 성능을 좌우한다고 이 논문이 주장하는 것은 아니다. 1천만~2천5백만은 실험에 쓴 예산이다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지(저자 7명, 제목, 쪽 24611-24624, NeurIPS 35) | 위와 같음 | 확인됨 | Crossref: proceedings-article, 행사 New Orleans, 2022-11-28~12-09 |
| 원문 형태 | 게재본 | 수정 | 원문 49행 arXiv v4 표기 |
| 최소 1천만~2천5백만 스텝이 필수 | 가설 1 | 삭제 | 원문은 사용한 예산을 적었을 뿐 필요 최소량을 주장하지 않음 |
| 수십만~수백만 스텝 PPO는 필연적으로 휴리스틱에 진다 | 가설 1 | 삭제 | 원문에 없음, 이 연구의 상태에 대한 입력 밖 가정 |
| 엔트로피 0.01 필수, 0.01~0.015 통제 | 엔트로피 계수 관리, 가설 4 | 삭제 | 원문에 엔트로피 영향 분석 없음. 계수는 격자 탐색 후보 [0.01, 1]과 채택값 표에만 있음 |
| 무효 행동 마스킹을 기본 적용하여 경사 분산 억제 | 가설 2 | 삭제 | 마스킹 서술을 찾지 못함. 원문 600행은 가치 입력에 available actions를 포함한다는 것뿐 |
| 가치 정규화: 정책 경사 소실을 실험으로 증명 | 가설 3 | 수정 | 원문은 MPE Spread에서 critical, SMAC 일부 맵 개선이라고 서술. 정책 경사 소실 서술 없음 |
| 훈련 데이터 분할 및 에폭 10~15 | Suggestion 3 | 수정 | 원문: 미니배치 분할 없이 1 미니배치가 22/23 맵에서 최선, 어려운 환경 10 에폭 이하, 쉬운 환경 15 에폭 |
| epsilon = 0.2 클리핑 | Suggestion 4 | 수정 | 원문: 클리핑 비율을 0.2 아래로 유지 |
| -200 이하로 급락, -50 수준으로 급상승 | Fig. 2 | 삭제 | 본문에 -50 수치 없음. -200은 반환 범위 서술 |
| 3s5z_vs_3s6z MAPPO 84.4 vs QMIX 63.3 | Table 1 | 수정 | 63.3은 MAPPO(AS). QMix는 82.8 |
| corridor 100.0 vs 84.4, 27m_vs_30m 93.8 vs 39.1 | Table 1 | 확인됨 | 원문 Table 1(MAPPO(FP) 열과 QMix 열) |
| 6개 시드, 10M~25M(50M) 스텝 | 학습 예산 | 수정 | SMAC 6시드 중앙값 10M, GRF 6시드 25M(일부 50M), MPE 10시드, Hanabi 3시드 이상 |
| 비교 대상 QMIX, VDN, QTRAN, CW-QMIX, AI-QMIX, MADDPG, RODE, CDS | 위와 같음 | 수정 | 환경별 기준이 다름(위 성능 기여 참조). QTRAN은 본문에서 찾지 못함 |
| 저자 한계: 물리 로봇에서 학습 시간 과도 | 위와 같음 | 수정 | 원문 한계는 이산·협력·동질 에이전트 벤치마크와 실험 중심(Section 6) |
| 공간 로보틱스에서 인코더 설계 필요 | 판단 | 삭제 | 원문 근거 없는 추측 |
| Table 9-12, pp. 24623 등 출판본 쪽 | 출판본 쪽 | 수정 | 쪽 번호 확인 불가, 절·표 번호로 교체 |
