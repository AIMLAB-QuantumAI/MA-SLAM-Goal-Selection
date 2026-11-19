# Cyclophobic Reinforcement Learning

## 서지
- 저자: Stefan Sylvius Wagner, Peter Arndt, Jan Robine, Stefan Harmeling (mlanthology 서지 목록, 원문 1쪽 표기는 Stefan Wagner)
- 제목: Cyclophobic Reinforcement Learning
- venue(학술지·학회 전체 이름): Transactions on Machine Learning Research (TMLR)
- 연도 / 권(호) / 쪽 / 월: 2023 / 권·호·쪽 없음(TMLR은 논문 단위 발행) / August 2023 (원문 머리글 "Published in Transactions on Machine Learning Research (08/2023)")
- DOI 또는 arXiv ID: arXiv:2308.15911 (검색 결과), DOI 확인하지 못함. OpenReview ID: 83rgSFPpws (mlanthology 서지 페이지. 이전 카드의 "83"은 원문 줄바꿈으로 잘린 값)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Cyclophobic Reinforcement Learning.md. 서지 대조: https://mlanthology.org/tmlr/2023/wagner2023tmlr-cyclophobic (제목, 저자 4명, 저널, 2023, OpenReview ID 83rgSFPpws). arXiv ID와 2023-08은 웹 검색 결과 요약으로 확인
- 원문 형태: 게재본 (증거: 모든 쪽 머리글 "Published in Transactions on Machine Learning Research (08/2023)", 1쪽 "Reviewed on OpenReview"). 쪽 번호는 원문 쪽 1~11 등 TMLR 판 쪽이다.

## 문제 정의
저자들은 희소 보상 환경에서 탐색의 두 목표인 새로움 탐색과 체계적 탐색이 경쟁한다고 서술한다. 호기심 기반 방법은 새로움은 찾지만 상태 공간 전체를 체계적으로 탐색하지 못하는 경우가 있다고 지적하고, 새로움에 보상하는 대신 중복(순환)에 벌을 주는 방법을 제안한다(초록, Section 1).

## 해결 방법과 핵심 아이디어
- 순환 벌점(Section 2.1, p. 3): 에피소드 이력에서 현재 상태-행동 쌍이 이미 이력에 있으면(순환) 순환 직전의 상태-행동 쌍에 -1의 벌점을 준다(식 1). 순환이 l번 반복되면 -l이다.
- 학습 방법은 표 형태 SARSA 갱신이다(식 2). 총 보상은 r(s, a) = rho * r_ex + r_cycle이다(식 3). PPO가 아니다.
- 계층적 상태 표현(Section 2.2, pp. 3-5): 에이전트의 잘라낸 관측 창을 여러 크기로 두고, 각 관측 창별 Q 함수를 방문 횟수 기반 가중합으로 섞는다.

## 성능 기여
- 환경(Section 3, p. 6): MiniGrid와 MiniHack. 학습은 3회(시드를 달리한 3번 실행). 전이 실험에서는 환경당 5백만 스텝 사전 학습, MultiEnv 합계 1천5백만 스텝(p. 6~7). 평가 지표는 에피소드 외재 보상(0~1).
- 비교 기준: MiniGrid는 Parisi 등(2021)이 제공한 C-BET, RND, RIDE, 호기심(ICM) 기준과 NovelD. MiniHack은 Samvelyan 등(2021)의 IMPALA, RIDE, RND. Skill 과제는 IMPALA만 비교(p. 7).
- 결과 서술(Section 3.1~3.2, pp. 8-9): MiniGrid에서 처음부터 학습할 때 6개 환경 중 3개에서 경쟁 방법보다 빠르게 수렴한다. KeyCorridorS3R3, MultiRoom, ObstructedMaze-2Dlhb는 어려웠고 저자는 표 형태 방법이 객체 변이(예: 색 무작위 변경)가 많은 환경을 다루지 못하기 때문이라고 서술한다. MultiRoom에서는 C-BET와 NovelD만 수렴했다. MiniHack Navigation에서는 RIDE와 RND보다 빠르게 수렴하고 River 환경에서는 이 방법만 수렴했다고 서술한다. RoomUltimate에서는 표 형태 때문에 실패한다고 서술한다. 구체 수치는 그림(Fig. 2~4)으로만 보고되어 이 카드는 적지 않는다.
- 소거 실험(Section 4, Fig. 5~7, pp. 9-10): 계층적 상태 표현이 순환 벌점과 낙관적 초기화 모두에서 성능을 높인다. 관측 복잡도를 줄이면(색 제거) KeyCorridor 대형 환경도 해결한다. 저자는 탐색 성공이 내재 보상 자체보다 학습된 표현에 크게 기인할 수 있고 계층적 표현이 해결에 중요하다고 쓴다(p. 10).

## 한계 및 후속 연구 과제
- 저자가 밝힌 한계: 방법이 표 형태라서 관측 변이가 큰 환경(색 변화, RoomUltimate 등)을 다루지 못한다(pp. 8-9).
- 원문에서 해당 논의를 찾지 못한 것: 다중 에이전트, 실제 로봇.

## 본 연구와의 관련성 및 차별점
- 열린 질문 2에서 보상 설계와 관련되는 것으로 보임(추정). 이 논문은 이산 격자 환경에서 표 형태 SARSA에 순환 벌점을 더한 방법이 일부 MiniGrid와 MiniHack 과제에서 기존 내재 보상 방법보다 빨리 수렴한 사례이다.
- 본 연구의 설정(다중 로봇, 점유 지도, PPO)과는 알고리즘과 환경이 모두 다르다. 순환 벌점이 PPO 기반 탐색에서 어떻게 작동하는지는 이 논문이 보이지 않았다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 저자 4명, 제목, TMLR 2023-08 | 위와 같음 | 확인됨 | 원문 1쪽, mlanthology 서지 |
| OpenReview ID 83 | 위와 같음 | 수정 | mlanthology: 83rgSFPpws |
| 원문 형태 | 게재본 | 확인됨 | TMLR 머리글 |
| 수식 r_cyc = -sum 1(s_tau = s_t, a_tau = a_t) lambda^(t-tau) | 식 1 | 수정 | 원문 식 (1)은 r_cycle = -1(순환 직전 쌍에 -1). 감쇠 합 수식은 없음 |
| PPO 통합 | 온폴리시 PPO로 최적화 | 수정 | 원문은 표 형태 SARSA(식 2). PPO 언급 없음 |
| 비교 대상 Vanilla PPO, ICM, RND | 위와 같음 | 수정 | 실제 기준: C-BET, RND, RIDE, ICM(Parisi 2021 제공), NovelD, IMPALA |
| 환경당 10M 스텝, 5~10 시드 | 학습 예산 | 수정 | 시드 3회 실행. 사전 학습 5M 스텝(환경당), MultiEnv 합계 15M |
| PPO와 ICM이 성공률 0%로 완전히 실패 | 정량 결과 | 삭제 | 원문에 해당 실험·수치 없음 |
| 10M 스텝 이내에 전 환경 100% 탐색 성공 | 정량 결과 | 삭제 | 원문은 6개 중 3개에서 빠른 수렴, 일부 환경은 어려움 |
| 기존 SOTA를 압도 | 정량 결과 | 삭제 | 원문 서술은 일부 환경에서 더 빠르게 수렴 |
| 저자 한계: 연속 고차원 시각 센서에서 잠재 공간 양자화 필요 | 저자가 밝힌 한계 | 삭제 | 원문에 없음. 실제 한계는 표 형태 방식의 관측 변이 한계 |
| 에피소드 수평선이 길면 메모리 비용 증가 | 원문 판단 | 삭제 | 근거 없는 추측 |
| masked IPPO의 thrashing을 완벽히 설명, 순환 벌점이 없으면 휴리스틱을 이길 수 없음을 실증 | 가설 3 | 삭제 | 원문 범위 밖(필요조건 서술, 이 연구 설정 입력 없음) |
| 단순 엔트로피 보너스는 디더링만 부추김을 확인 | 가설 4 | 삭제 | 엔트로피 보너스 실험이 원문에 없음 |
| 10M 스텝 이상 학습해도 루프에 갇힘(가설 1) | 가설 1 | 삭제 | 원문에 없음 |
| 쪽 번호(Section 2.1 pp. 3-4 등) | Section 쪽 | 수정 | 원문 쪽 구분자와 대응(2.1은 p. 3) |
