# MARVEL: Multi-Agent Reinforcement Learning for Constrained Field-of-View Multi-Robot Exploration in Large-Scale Environments

## 서지
- 저자: Jimmy Chiun, Shizhe Zhang, Yizhuo Wang, Yuhong Cao, Guillaume Sartoretti (PDF 1쪽 저자 줄과 Crossref 일치. 최초 카드의 저자 명단은 틀렸음)
- 제목: MARVEL: Multi-Agent Reinforcement Learning for Constrained Field-of-View Multi-Robot Exploration in Large-Scale Environments (PDF 1쪽 제목 표기는 "constrained field-of-View multi-robot Exploration in Large-scale environments")
- venue(학술지·학회 전체 이름): 2025 IEEE International Conference on Robotics and Automation (ICRA), Atlanta, GA, USA (PDF 1쪽 "May 19-23, 2025. Atlanta, USA", Crossref 행사 정보 2025-05-19~23)
- 연도 / 권(호) / 쪽 / 월: 2025 / 해당 없음 / pp. 11392-11398 / May
- DOI 또는 arXiv ID: 10.1109/ICRA55743.2025.11127700 (PDF 1쪽에 인쇄됨, Crossref 제목 일치), arXiv:2502.20217v1 [cs.RO] 27 Feb 2025(thesis/raw 텍스트의 판본)
- 확인 수준: 원문 확인 (게재본 PDF 7쪽을 모든 행에서 직접 대조함)
- 확인한 파일 또는 URL: C:\AIMLAB\archive\papers\MARVEL Multi-Agent Reinforcement Learning for constrained field-of-View multi-robot Exploration in Large-scale environments.pdf (PyMuPDF `sort=True`로 텍스트를 추출해 읽음). thesis\raw 텍스트는 arXiv v1이므로 쓰지 않았다. 서지 대조: https://api.crossref.org/works/10.1109/ICRA55743.2025.11127700
- 원문 형태: 게재본 (증거: PDF 1쪽 머리글 "2025 IEEE International Conference on Robotics and Automation (ICRA) May 19-23, 2025. Atlanta, USA", 쪽 번호 11392부터 시작(PDF 6쪽 인쇄 쪽 11397, PDF 7쪽은 참고문헌), "DOI: 10.1109/ICRA55743.2025.11127700", 저작권 줄 "979-8-3315-4139-2/25/$31.00 ©2025 IEEE"). 수락일 표기는 PDF 1쪽에서 찾지 못했다. 이전 카드가 읽은 arXiv v1(2025-02-27)과는 판본이 다르다.
- 쪽 표기: 이하 "PDF N쪽"은 게재본 PDF의 N번째 쪽이며 인쇄 쪽은 11391+N이다(PDF 1쪽 = 11392쪽). 이전 카드의 "p. N"(arXiv 쪽)은 이 표기로 바꿨다.

## 문제 정의
시야각(FoV)이 제한된 방향성 센서(카메라 등)를 가진 소형 로봇은 위치뿐 아니라 센서 방향도 정해야 해서 시점 계획의 행동 공간이 커진다. 저자들은 RL 탐색에서 (1) FoV 제약이 이미 큰 행동 공간을 더 키우고 (2) 새 영역을 볼 때만 주는 희소 보상이 학습을 어렵게 한다고 서술한다(Introduction, PDF 1쪽). 이를 그래프 어텐션 네트워크(GAT) 기반 분산 MARL과 정보 기반 행동 가지치기로 다룬다.

## 해결 방법과 핵심 아이디어
- 충돌 없는 위상 그래프의 이웃 노드와 방향 쌍 (v_j, a_q)를 행동으로 쓴다. 행동 공간 관리를 위해 이웃 노드마다 관측 가능한 프론티어 수 기준 상위 x개 방향만 남기며 x = 3이다(Section IV-A, PDF 4쪽).
- 학습은 soft actor-critic(SAC, 이산 행동용)이다. 비평자는 학습 시 전체 지도·그래프 같은 전역 정보(privileged)를 받고, 다른 에이전트의 현재·다음 시점 노드 특징을 받아 신용 할당을 돕는다(Section IV-B Critic decoder, PDF 5쪽). PPO가 아니다.
- 보상 r_i = r_o + a * r_h + r_t + r_f(Section IV-A, PDF 4쪽). r_o는 새 시점에서 관측되는 프론티어 수(정규화), r_h는 가장 가까운 프론티어로 가는 A* 경로와의 각도 편차의 코사인(a = 0.3), r_t는 팀이 관측한 프론티어 수 기반 공유 보상, r_f는 노드의 누적 유틸리티가 0이 되어 작업이 끝날 때 +10.
- 학습 설정(PDF 5쪽 Training details): 학습 5,663개 지도, 에피소드 최대 128 스텝, 할인율 1, 배치 256, 에피소드 버퍼 10,000, 학습 시작 2,000 스텝 이후, 목표 엔트로피 0.01 * log(k), 스텝당 1회 갱신, Adam 학습률 1e-5, 목표 비평자는 256 스텝마다 갱신.
- 가정: 에이전트 간 통신이 완전하고 공유 지도를 유지한다("We also assume perfect communication between agents, allowing them to exchange information and maintain a shared map", Section III, PDF 3쪽).

## 성능 기여
- 조건: 90 m x 90 m 환경, 센서 반경 10 m, FoV 120도, 학습용 5,663개 무작위 대형 지도와 별도 미관측 지도 100개로 시험(PDF 5쪽). 성공은 128 스텝 안에 99% 커버리지이다(PDF 5쪽). 시드 수는 보고 없음. 표는 평균(±표준편차)을 싣는다.
- Table I(PDF 5쪽), 에이전트 4대, 궤적 길이(작을수록 좋음): MARVEL 357.5(±67.07), Nearest 417.92(±89.76), MMPF 427.30(±86.46), NBVP 416.50(±80.35), Learnt-Greedy 433.03(±96.89). 본문은 NBVP 대비 14.2% 우위라고 쓴다(PDF 6쪽). 4대 성공률: Nearest 99, MMPF 95, NBVP 100, Learnt-Greedy 92, MARVEL 100.
- Table I, 에이전트 2대: MARVEL 505.25 vs NBVP 533.94, MMPF 597.91. 8대: MARVEL 279.35 vs MMPF 311.21, NBVP 318.99, Nearest 319.57. 겹침 비율(overlap ratio)은 MMPF가 모든 조건에서 가장 낮다. MARVEL은 2대와 4대(Table I)와 FoV 변경(Table II)에서 2위이고 8대에서는 Learnt-Greedy(0.306)보다 높은 0.316으로 3위이다. 본문은 MARVEL이 "대부분의 시험에서 2위"라고 쓴다(PDF 6쪽).
- 비교한 NBVP는 정보 이득 기반으로 궤적을 샘플링하는 기법이고, 저자는 표본 수를 늘리면 성능이 좋아질 수 있으나 계산 비용이 크다고 쓴다(PDF 6쪽). 베이스라인의 계산 시간은 "효율 최적화를 하지 않았다"며 보고하지 않는다(PDF 6쪽). 베이스라인 하이퍼파라미터 튜닝 정도는 원문에 보고 없음.
- FoV 변경(Table II: 90도, 180도, 4대)에서는 4개 베이스라인과 비교하고, 센서 반경 변경(Table III: 12 m, 15 m)에서는 MARVEL 값만 싣는다. 둘 다 재학습 없이 시험했다고 보고한다(PDF 5~6쪽).
- 실물 확인(PDF 6쪽): Crazyflie 2.1 4대, 4 m x 4 m 비행장. 센서 커버리지는 드론의 실시간 위치로부터 시뮬레이션한 가상 지도 시험이다.
- 결정당 계산 시간 0.2초 미만이라고 보고한다(PDF 6쪽).

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 완전 통신 가정(PDF 3쪽), 2D 실내 환경이라는 한계와 3D로 확장하고 희소 그래프 표현을 쓰겠다는 계획(Conclusion, PDF 6쪽).
- 원문에서 해당 논의를 찾지 못한 것: 통신 지연, 패킷 손실에 대한 실험, 가지치기 유무에 대한 소거 실험(ablation).

## 본 연구와의 관련성 및 차별점
- 열린 질문 2와 관련되는 것으로 보임(추정). 이 논문은 지도 공유가 완전한 조건에서 학습 정책이 휴리스틱 세 종류보다 짧은 궤적을 보고한 사례이다.
- 차이: 이 논문은 SAC, 위상 그래프 노드(이웃 노드 x 방향 3개) 행동이고, 본 연구는 마스크 PPO(IPPO)와 33x33 창 안의 칸이다. 통신 조건도 다르다(완전 통신 대 패킷 수준 모형).
- 행동 가지치기, 코사인 헤딩 보상, 낮은 목표 엔트로피가 각각 얼마나 기여했는지 분리하는 실험은 원문에서 찾지 못했다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 저자 | Chuan-en Chiun, Ting-Hao Wang 외 | 수정 | 원문 1쪽 저자 줄과 Crossref: Jimmy Chiun, Shizhe Zhang, Yizhuo Wang, Yuhong Cao, Guillaume Sartoretti |
| 제목, venue, 쪽, DOI | 위와 같음 | 확인됨 | Crossref(위 URL): proceedings-article, 쪽 11392-11398, 2025-05-19 |
| 원문 형태 | 게재본 | 수정 | 원문 92행 arXiv 표기 |
| 1,048.2 m, NBVP 1,221.7 m 등 Table I 수치 | MARVEL 1,048.2 m 등 | 삭제 | 실제 Table I(4대)는 357.5 / 416.50 등. 카드 수치는 원문에 없음 |
| 14.2% 단축 | NBVP 대비 14.2% | 확인됨 | p. 6 본문, 4대 기준. (416.50-357.5)/416.50 = 14.2% |
| 26.0% 단축, 90% 커버리지 789.4 m 등 | 위와 같음 | 삭제 | 해당 수치 원문에 없음. 실제 90% 커버리지(4대) MARVEL 294.21 |
| 성공률 MARVEL 100 vs NBVP 92, MMPF 88, Nearest 81 | 위와 같음 | 수정 | 4대 실제: NBVP 100, MMPF 95, Nearest 99, Learnt-Greedy 92, MARVEL 100 |
| 5,663개 대형 맵 | 학습 예산 | 확인됨 | p. 5 Training details |
| 128 스텝, 감마 1, 배치 256, 버퍼 10,000, 학습률 1e-5 | 위와 같음 | 확인됨 | p. 5 |
| 엔트로피 0.01 log(k) | 위와 같음 | 확인됨 | p. 5. 목표 엔트로피(SAC)임 |
| 비교 대상 4종 | NF, MMPF, NBVP, Learnt-Greedy | 확인됨 | p. 5 설명 |
| 로봇 4대, 반경 10 m, FoV 120도, 90 m x 90 m, 100개 지도 | 위와 같음 | 확인됨 | p. 5 |
| 코사인 헤딩 보상 a = 0.3 | 위와 같음 | 확인됨 | p. 4 |
| r_f 설명: 99% 커버리지 시 +10 | 위와 같음 | 수정 | 원문: 노드 누적 유틸리티가 0이 될 때 +10 |
| 가지치기: 비유망 후보 소거 | 위와 같음 | 수정 | 원문: 노드마다 상위 x = 3 방향 선택 |
| 가지치기 없이는 수렴하지 않음을 실증 | 가설 2 근거 | 삭제 | 소거 실험이 원문에 없음 |
| 알고리즘 | MAPPO/중앙 비평자 암시 | 수정 | SAC(이산)임, p. 5 |
| Crazyflie 4대 4 m x 4 m 안정적 협력 탐색 검증 | 위와 같음 | 수정 | 가상 센서 커버리지 시험으로 서술됨(p. 6) |
| 완전 통신 가정 | 원문 215행 | 확인됨 | p. 3 |
| 패킷 손실 시 정책 성능 급락 위험 | 판단 | 삭제 | 근거 없는 추측. 해당 논의를 찾지 못했다 |
| "유망하지 않은 후보를 소거하지 않으면 수렴하지 않음" 등 가설 1~4 서술 | 가설별 지지 | 삭제 | 인과를 분리한 실험이 없음 |
| Section III-A 등 쪽(11393-11395) | 출판본 쪽 | 수정 | arXiv 판 쪽(p. 3~5)으로 교체. 출판본 쪽 대응은 확인하지 못함 |

## 판본 재검증 기록 (2026-11-18, 게재본 PDF 기준)

위 검증 기록은 arXiv v1 텍스트(thesis/raw)로 한 것이다. 이번에는 게재본 PDF(7쪽)를 새로 추출해 카드의 모든 수치와 사실 주장을 다시 찾았다. 표 수치(Table I-III)와 학습 설정은 두 판본에서 같았고, 달라진 것은 원문 형태와 쪽 번호 체계, 절 번호 몇 건이다. "PDF N쪽"은 게재본 PDF의 N번째 쪽이다.

| 항목 | 이전 카드(arXiv v1 기준) | 판정(게재본과 같음, 수정, 삭제, 확인하지 못함) | 게재본 PDF의 근거(쪽과 그림·표) |
|---|---|---|---|
| 원문 형태 | arXiv 선공개본, 쪽은 arXiv 판 1~7쪽 | 수정: 게재본(ICRA 머리글, 쪽 번호 11392, 저작권 줄). 쪽은 게재본 PDF 쪽으로 교체 | PDF 1쪽 |
| 저자, 제목, venue, DOI, 쪽 범위 | 위와 같음 | 게재본과 같음 | PDF 1쪽 |
| Table I 4대 궤적 길이 | MARVEL 357.5(±67.07), Nearest 417.92, MMPF 427.30, NBVP 416.50, Learnt-Greedy 433.03 | 게재본과 같음 | Table I, PDF 5쪽 |
| 14.2% 우위 | NBVP 대비, 4대 | 게재본과 같음 | 본문, PDF 6쪽 |
| 4대 성공률 | Nearest 99, MMPF 95, NBVP 100, Learnt-Greedy 92, MARVEL 100 | 게재본과 같음 | Table I, PDF 5쪽 |
| 2대와 8대 궤적 길이 | 2대 505.25 / 533.94 / 597.91. 8대 279.35 / 311.21 / 318.99 / 319.57 | 게재본과 같음 | Table I, PDF 5쪽 |
| 겹침 비율 | "MMPF가 다수 조건에서 가장 낮고 MARVEL은 대체로 2위" | 수정(보충): MMPF는 모든 조건에서 최저, MARVEL은 2대, 4대, Table II에서 2위, 8대에서 3위(0.316 > Learnt-Greedy 0.306) | Table I, II, PDF 5쪽. 본문 "second in most tests" PDF 6쪽 |
| FoV 변경과 센서 반경 변경 | Table II, III 재학습 없이 | 수정(보충): Table II는 90도와 180도 4대에서 4개 베이스라인과 비교, Table III은 12 m, 15 m의 MARVEL 값만 있음 | Table II, III, PDF 5~6쪽 |
| 시험 조건과 성공 정의 | 90 m, 10 m, 120도, 5,663개 학습 지도, 100개 시험 지도, 128 스텝 안 99% | 게재본과 같음(쪽만 수정: 성공 정의는 PDF 5쪽) | PDF 5쪽 |
| 학습 설정 | 128 스텝, 감마 1, 배치 256, 버퍼 10,000, 학습률 1e-5, 목표 엔트로피 0.01 log(k) | 게재본과 같음. 학습 시작 2,000 스텝 후, 스텝당 1회 갱신, 목표 비평자 256 스텝 갱신 추가 | Training details, PDF 5쪽 |
| SAC, 비평자의 전역 정보와 타 에이전트 행동 | Section III-B, pp. 4-5 | 게재본과 같음(절 번호는 IV-B, 쪽은 PDF 5쪽) | PDF 5쪽 |
| 행동 가지치기 x = 3 | Section III, p. 4 | 게재본과 같음(절 번호는 IV-A, 쪽은 PDF 4쪽) | PDF 4쪽 |
| 보상 r_i = r_o + a * r_h + r_t + r_f, a = 0.3, +10 | Section III-A, p. 4 | 게재본과 같음(절 번호는 IV-A, 쪽은 PDF 4쪽) | PDF 4쪽 |
| 완전 통신 가정 | Section III, p. 3 | 게재본과 같음(PDF 3쪽) | PDF 3쪽 |
| 실물 확인 | Crazyflie 2.1 4대, 4 m x 4 m, 가상 지도 시험 | 게재본과 같음 | Section V-C와 Fig. 4, PDF 6쪽 |
| 결정당 계산 시간 | 0.2초 미만 | 게재본과 같음 | PDF 6쪽 |
| 시드 수 | 보고 없음 | 게재본에서도 찾지 못함(PDF 텍스트에 "seed" 없음) | PDF 전체 검색 |
| 통계 표기 | 표는 평균(±표준편차) | 게재본과 같음. 표 캡션은 "average and standard deviation", 본문 문장은 "average and variance"로 불일치. 검정은 찾지 못함 | Table I 캡션 PDF 5쪽, 본문 PDF 5쪽 |
| 베이스라인 계산 시간 | 언급 없음 | 추가: 베이스라인은 효율 최적화를 하지 않아 계산 시간을 싣지 않는다고 서술 | PDF 6쪽 |
| 한계(완전 통신, 2D, 3D 확장 계획) | PDF 3쪽과 6쪽 | 게재본과 같음 | Conclusion, PDF 6쪽 |
| 소거 실험, 통신 지연·패킷 손실 서술 | 찾지 못함 | 게재본에서도 찾지 못함(확인하지 못함) | PDF 전체 텍스트 검색 |
| 수락일 | 없음 | 게재본 PDF 1쪽에서 수락일 표기를 찾지 못함(확인하지 못함) | PDF 1쪽 |
