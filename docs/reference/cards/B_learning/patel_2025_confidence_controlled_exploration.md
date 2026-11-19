# Confidence-Controlled Exploration: Efficient Sparse-Reward Policy Learning for Robot Navigation

## 서지
- 저자: Bhrij Patel, Kasun Weerakoon, Wesley A. Suttle, Alec Koppel, Brian M. Sadler, Tianyi Zhou, Amrit Singh Bedi, Dinesh Manocha (원문 1쪽 저자 줄 순서: Zhou, Bedi, Manocha. Crossref는 Manocha, Bedi 순으로 적어 두 사람의 순서만 다르다. 이 카드와 bib는 원문 저자 줄 순서를 따른다)
- 제목: Confidence-Controlled Exploration: Efficient Sparse-Reward Policy Learning for Robot Navigation
- venue(학술지·학회 전체 이름): 2025 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS), Hangzhou, China (Crossref 행사 정보: 2025-10-19~25)
- 연도 / 권(호) / 쪽 / 월: 2025 / 해당 없음 / pp. 2337-2344 / October
- DOI 또는 arXiv ID: 10.1109/IROS60139.2025.11246149 (Crossref 제목 일치), arXiv:2306.06192v9 [cs.RO] 13 Mar 2025
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Confidence-Controlled Exploration Efficient Sparse-Reward Policy Learning for Robot Navigation.md. 서지 대조: https://api.crossref.org/works/10.1109/IROS60139.2025.11246149
- 원문 형태: arXiv 판 (증거: 원문 142행 "arXiv:2306.06192v9 [cs.RO] 13 Mar 2025", 1쪽 "Supplemental version with Appendix can be found at https://arxiv.org/abs/2306.06192"). 부록이 없는 본문판이고 출판사 머리글은 없다. 아래는 절 번호로 인용한다.

## 문제 정의
희소 보상 로봇 내비게이션에서 엔트로피 규제, 보상 성형, 호기심 기반 내재 보상은 모두 보상이나 목적함수를 바꾼다는 점을 저자들이 지적한다(Section I). 저자들은 보상 함수를 바꾸지 않고 탐색을 조절하는 방법이 부족하다고 서술한다.

## 해결 방법과 핵심 아이디어
- Confidence-Controlled Exploration(CCE)은 정책 엔트로피가 높으면(불확실) 궤적 길이를 짧게, 낮으면(확신) 길게 하는 방법이다. 정책 엔트로피를 마르코프 과정의 혼합 시간(mixing time)의 대리 지표로 쓴다는 이론적 동기를 제시한다(Section III-A).
- 엔트로피에서 궤적 길이 K로 가는 단조 감소 사상을 쓰고, 초기 엔트로피를 기준값으로 한다. 실험에서 CCE 궤적 길이는 180~200에서 시작해 300에서 끝난다(Section III, IV).
- REINFORCE, PPO, SAC에 적용했다(Section IV). PPO와 SAC에서는 재생 버퍼 크기를 적응적으로 바꾼다.

## 성능 기여
- 조건(Section IV): Unity 기반 야외 시뮬레이터에서 Clearpath Husky 로봇 모델, 평지 목표 도달과 울퉁불퉁한 지형 내비게이션, 100 m x 100 m 학습 영역. 학습 표본 예산은 6.0e4(150 에피소드, 에피소드당 최대 400 표본). 시험은 학습 환경과 다른 환경에서 시뮬레이터 100회, 실물 10회(Table I 캡션).
- 비교 기준: 고정 궤적 길이 200과 300, 길이 300 + 최대 엔트로피 규제, 고전 항법 Ego-graph(고도 기울기 비용 최소화)(Section IV).
- 초록: 고정 길이와 엔트로피 규제 기준 대비 성공률 18% 높음, 경로 20~38% 짧음, 고도 비용 9.32% 낮음. 이 수치의 기준 방법별 대응(어느 기준 대비 몇 %)은 본문 표에서 개별 확인하지 못했고 초록 서술만 옮긴다.
- 저자 서술(Section IV-B): 기준 정책들은 같은 표본 예산에서 일관되게 과제를 완료하지 못해 성공률이 낮고, 성공해도 경로가 길며 고리를 그린다. Remark에서 기준 방법도 표본이 더 많으면 성능이 오를 수 있고 이 시험은 학습 초기 정책을 일부러 평가한 것이라고 명시한다.
- 병목이 많은 MuJoCo PointMaze(Section IV-C, Fig. 6): PointMaze-Medium에서는 CCE가 기준보다 학습 성능이 높고 PointMaze-Large에서는 비슷했다. 저자는 병목이 많으면 혼합 시간과 정책 엔트로피의 상관이 약해지기 때문일 수 있다고 추정한다. 5회 시행.
- 실물: Clearpath Husky 로봇에서 10회씩 시험(Table I 캡션).

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 병목이 많은 환경에서는 CCE의 이점이 줄 수 있음(Section IV-C), 기준 방법도 표본이 더 많으면 성능이 오를 수 있음(Remark).
- 원문에서 해당 논의를 찾지 못한 것: 다중 로봇 확장, 통신, GPU 병렬 벡터 환경과의 결합.

## 본 연구와의 관련성 및 차별점
- 열린 질문 2에서 학습 안정성과 엔트로피 관련 논의와 관련되는 것으로 보임(추정). 이 논문은 엔트로피를 정규화 항이 아니라 궤적 길이 조절 신호로 쓰는 방법을 보고했다.
- 원문은 "엔트로피 보너스가 정책을 균등 분포로 만들어 방황을 일으킨다"고 주장하지 않는다. 서론은 엔트로피 규제가 목적함수를 바꾸고 조정이 부적절하면 학습을 불안정하게 할 수 있다는 일반 서술(출처 [17])을 한다.
- 본 연구의 엔트로피 설정이 이 논문의 대상과 같은지는 이 작업의 입력에 없어 판정하지 않는다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 저자 8명, 제목, 쪽 2337-2344, IROS 2025, Hangzhou, DOI | 위와 같음 | 확인됨 | Crossref. 마지막 두 저자의 순서만 원문 저자 줄과 다름(Crossref: Manocha, Bedi / 원문: Bedi, Manocha) |
| 원문 형태 | arXiv 및 IROS 대조 | 수정 | 원문 142행 arXiv v9 표기. IROS 게재 목차 대조는 하지 못함 |
| 18%, 20~38%, 9.32% | 위와 같음 | 확인됨 | 초록 및 서론. 기준 방법별 대응은 확인하지 못함 |
| 표준 엔트로피 정규화 기준선 대비 18% | 위와 같음 | 수정 | 초록은 "고정 길이와 엔트로피 규제 기준"이라고만 서술 |
| 정책 분포를 균등하게 펴 방황과 지그재그를 유발 | 문제 정의 | 삭제 | 원문에 없음. 원문은 목적함수를 바꾸고 부적절 조정 시 학습이 불안정해질 수 있다고만 서술 |
| 엔트로피 정규화가 masked IPPO 지연의 주요 원인으로 강력히 지목됨 | 가설 4 | 삭제 | 원문에 없음. 이 연구의 설정은 입력에 없음 |
| 로봇 Clearpath Jackal UGV | 위와 같음 | 수정 | 원문은 Clearpath Husky |
| 150 에피소드 고정 샘플 예산, 다중 시드 | 학습 예산 | 수정 | 150 에피소드, 에피소드당 최대 400, 총 6.0e4 확인. 시드 수는 보고 없음(시험 100회/10회) |
| REINFORCE, PPO, SAC 적용 | 위와 같음 | 확인됨 | Section IV |
| 비교 기준 3종(엔트로피 PPO/SAC, 거리 보상 성형) | 위와 같음 | 수정 | 원문 기준은 고정 길이 200, 300, 300+최대 엔트로피, Ego-graph. 거리 보상 성형 기준은 찾지 못함 |
| 실물에서 엔트로피 에이전트가 좌우로 흔들림 vs CCE가 매끄러운 직진 | 정량 결과 | 수정 | 원문은 기준 정책들이 일관되지 못하고 경로에 고리가 있다고 서술. "엔트로피 에이전트가 분기점에서 흔들림"은 찾지 못함 |
| 저자 한계: 단일 에이전트, MARL 미검증 | 저자가 밝힌 한계 | 수정 | 저자가 한계로 서술한 문장은 없음. 실제 한계는 병목 환경과 Remark |
| 동적 궤적 길이와 GPU 병렬 환경 패딩 | 원문 판단 | 삭제 | 근거 없는 추측 |
| 150 에피소드로 학습량 부족 지지(가설 1), 임의 보상 성형이 불안정(가설 3) | 가설 서술 | 삭제 | 원문이 말하는 범위 밖. 서론은 보상 성형이 최적 정책을 바꿀 수 있다고 일반 서술 |
| 쪽 번호 pp. 2-4 등 | Section 쪽 | 수정 | 절 번호로 교체 |
