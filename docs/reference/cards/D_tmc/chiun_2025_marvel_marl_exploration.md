# MARVEL: Multi-Agent Reinforcement Learning for Constrained Field-of-View Multi-Robot Exploration in Large-Scale Environments

정본 관계: 같은 논문의 검증된 카드가 `../B_learning/chiun_2025_marvel.md`에 있다. 서지와 방법 서술은 그 카드를 정본으로 한다. 이번 검증에서 `archive/papers`의 PDF가 ICRA 게재 판본(7쪽, 머리글과 "979-8-3315-4139-2/25/$31.00 (c)2025 IEEE")이고 `thesis/raw` 텍스트는 arXiv v1 추출본이라는 점을 확인했다. 두 판본에서 Table I-III 값은 같았다.

## 서지
- 저자: Jimmy Chiun, Shizhe Zhang, Yizhuo Wang, Yuhong Cao, Guillaume Sartoretti
- 제목: MARVEL: Multi-Agent Reinforcement Learning for Constrained Field-of-View Multi-Robot Exploration in Large-Scale Environments
- venue(학술지·학회 전체 이름): 2025 IEEE International Conference on Robotics and Automation (ICRA), Atlanta, GA, USA
- 연도 / 권(호) / 쪽 / 월: 2025년 / 해당 없음 / 11392-11398쪽 / 2025년 5월(행사 2025-05-19~23)
- DOI 또는 arXiv ID: 10.1109/ICRA55743.2025.11127700 (arXiv:2502.20217v1)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\archive\papers\MARVEL Multi-Agent Reinforcement Learning for constrained field-of-View multi-robot Exploration in Large-scale environments.pdf(ICRA 판본 7쪽, 텍스트를 추출해 읽음), C:\AIMLAB\thesis\raw\ 같은 이름 .md(arXiv v1, 참고). 서지 독립 확인: https://api.crossref.org/works/10.1109/ICRA55743.2025.11127700 (제목, 저자 5명, 쪽 11392-11398, 2025-05-19 일치)
- 원문 형태: 게재본 PDF (증거: PDF 1쪽 머리글 "2025 IEEE International Conference on Robotics and Automation (ICRA) May 19-23, 2025. Atlanta, USA", 쪽 번호 11392부터, 저작권 줄 "979-8-3315-4139-2/25/$31.00 (c)2025 IEEE"). thesis/raw 텍스트는 arXiv v1("arXiv:2502.20217v1 [cs.RO] 27 Feb 2025")이다.

## 문제 정의
시야각(FoV)이 제한된 센서를 가진 로봇은 위치뿐 아니라 센서 방향도 정해야 해서 행동 공간이 커진다. 저자들은 이를 그래프 어텐션 네트워크(GAT) 기반 분산 MARL과 정보 기반 행동 가지치기로 다룬다(정본 B 카드).

## 해결 방법과 핵심 아이디어
정본 B 카드를 따른다. 요약하면 위상 그래프의 이웃 노드와 방향 쌍을 행동으로 쓰고, 노드마다 상위 x개(x=3) 방향만 남기며, 학습은 이산 행동용 soft actor-critic이고 비평자가 학습 시 전역 정보를 받는다. 완전 통신 가정을 명시한다("We also assume perfect communication", 3쪽).

## 성능 기여
- Table I(4대): 궤적 길이 MARVEL 357.5(±67.07), Nearest 417.92(±89.76), MMPF 427.30(±86.46), NBVP 416.50(±80.35), Learnt-Greedy 433.03(±96.89). 본문은 NBVP 대비 14.2% 우위라고 서술한다(5-6쪽). 2대와 8대 값은 B 카드 참조.
- FoV와 센서 반경을 바꾸어 재학습 없이 시험(Table II, III). 결정당 계산 시간 0.2초 미만(6쪽).

## 평가 규모와 관행
- 환경·데이터: 한 변 90 m 지도 하나를 가정한 훈련 5,663개 지도, 별도 미관측 지도 100개로 시험. 센서 반경 10 m, FoV 120도(5쪽 Training details). 실기 공간 4 m x 4 m(6쪽).
- 에이전트 수: 표 I에서 2, 4, 8대. 실기 Crazyflie 2.1 4대.
- 기준선: 4개(Nearest, MMPF, NBVP, Learnt-Greedy; 고전 3 + 학습 1)(5쪽).
- 반복·시드: 학습 시드 수에 대한 서술을 찾지 못했다. 시험은 100개 미관측 지도 평균. 지도 100개 각각의 결과로 평균과 변동을 계산했는지, 시드를 반복했는지는 원문에서 확인하지 못함.
- 통계 보고: Table I-III은 "평균(±)" 형식이고 본문은 "average and variance"라고 적는다. 표의 ± 값이 표준편차인지 분산인지는 본문 표기가 일치하지 않아 확실하지 않다(Table I 캡션은 "average and standard deviation"). 검정은 찾지 못함.
- 보류·일반화 평가: 훈련 지도와 분리된 미관측 100개 지도, FoV와 센서 반경 변화(5-6쪽).
- 실제 장비·실측: Crazyflie 2.1 4대, 4 m x 4 m 공간, 센서 커버리지는 드론 위치로부터 시뮬레이션한 가상 지도 시험(6쪽, B 카드 서술). 통신 지연이나 손실 모형은 원문에서 찾지 못함(완전 통신 가정).
- 쪽수: 7쪽(11392-11398, Crossref).

## 한계 및 후속 연구 과제
정본 B 카드를 따른다. 저자가 밝힌 것은 완전 통신 가정, 2D 한계와 3D 확장 계획이다. 통신 지연이나 패킷 손실 실험은 원문에서 찾지 못함.

## 본 연구와의 관련성 및 차별점
- 관련 질문 2번과 닿는 것으로 보인다(추정). 지도 공유가 완전한 조건에서 학습 정책이 세 가지 휴리스틱보다 짧은 궤적을 보고한 사례다.
- 차이: 이 논문은 SAC와 위상 그래프 노드 행동, 본 연구는 마스크 PPO와 33x33 창 안의 칸이다. 통신 조건도 다르다(완전 통신 대 패킷 수준 모형).

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지(제목, 저자, 쪽, 월, DOI, 행사) | 위와 같음 | 확인됨 | Crossref(위 URL), B 카드 |
| 원문 형태 | arXiv 선공개본 | 수정 | archive/papers의 PDF는 ICRA 게재 판본(머리글, 저작권 줄). thesis/raw만 arXiv v1 |
| Table I 수치(4대), 14.2% | 위와 같음 | 확인됨 | PDF Table I와 본문 |
| 90% 커버리지 4대: Nearest 346.50, MMPF 358.56, NBVP 329.75, MARVEL 294.21 | 위와 같음 | 확인됨 | PDF Table I |
| "5,663개 훈련 지도, 100개 시험 지도, 90 m, 10 m, 120도, 128 스텝" | 위와 같음 | 확인됨 | PDF 5쪽 |
| 기준선 4개, 2·4·8대 | 위와 같음 | 확인됨 | PDF Table I, 5쪽 |
| FoV 90, 120, 180도와 센서 반경 10, 12, 15 m | 보류·일반화 | 확인됨 | Table II, III |
| 시드 수 명시 없음 | 위와 같음 | 확인됨 | 원문 텍스트 검색에서 seed 없음 |
| "표준편차를 정밀 보고" | 통계 | 수정 | 표 캡션은 standard deviation, 본문 문장은 variance. 지도 100개 각각의 평균인지 시드 반복인지는 확인하지 못함 |
| Crazyflie 4대, 4 m x 4 m, HIL 가상 매핑 | 위와 같음 | 확인됨(수정) | B 카드와 PDF 6쪽. "HIL"이라는 용어는 확인하지 못함. "가상 센서 시험"으로 표기 |
| 쪽수 7쪽 | 위와 같음 | 확인됨 | Crossref 11392-11398 |
| "패킷 손실, 큐잉에서 성능 저하가 불가피" | 원문 검토 기반 | 삭제 | 근거 없는 추측. B 카드도 같은 사유로 삭제 |
| "학습 기반 정책이 최근접 프론티어 대비 크게 단축시킴을 엄밀하게 입증" | 관련성 | 수정 | 100개 지도 평균 보고 사례로 표현 완화 |
