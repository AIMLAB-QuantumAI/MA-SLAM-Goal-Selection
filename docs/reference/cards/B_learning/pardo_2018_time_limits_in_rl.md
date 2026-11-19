# Time Limits in Reinforcement Learning

## 서지
- 저자: Fabio Pardo, Arash Tavakoli, Vitaly Levdik, Petar Kormushev
- 제목: Time Limits in Reinforcement Learning
- venue(학술지·학회 전체 이름): Proceedings of the 35th International Conference on Machine Learning (ICML), Proceedings of Machine Learning Research (PMLR) vol. 80, Stockholm, Sweden (PMLR 목록 페이지 "Stockholmsmässan, Stockholm Sweden, 10-15 July 2018")
- 연도 / 권(호) / 쪽 / 월: 2018 / PMLR 80 / pp. 4045-4054 (PMLR 논문 페이지) / July. 참고: arXiv 목록의 journal-ref는 "PMLR 80: 4042-4051"로 쪽이 다르다. PMLR 페이지를 기준으로 삼는다
- DOI 또는 arXiv ID: DOI는 열람한 출처에 없음(확인하지 못함), arXiv:1712.00378v4
- 확인 수준: 원문 확인 (arXiv v4 PDF를 내려받아 텍스트 추출 후 대조. 로컬 thesis/raw에는 없음)
- 확인한 파일 또는 URL: https://arxiv.org/pdf/1712.00378 (PDF 텍스트 대조), https://proceedings.mlr.press/v80/pardo18a.html (서지), http://export.arxiv.org/api/query?id_list=1712.00378
- 원문 형태: arXiv v4 (증거: 원문 "arXiv:1712.00378v4", 1쪽 하단 "Proceedings of the 35th International Conference on Machine Learning, Stockholm, Sweden, PMLR 80, 2018. Copyright 2018 by the author(s)"). 저자 최종 원고 성격이나 출판사 판 쪽 대조는 하지 못했다.

## 문제 정의
강화학습에서 에이전트가 정해진 시간만 환경과 상호작용한 뒤 초기화하는 관행이 흔하다. 저자들은 과제가 (i) 고정 기간 안의 성능을 최대화하는 경우와 (ii) 시간 제한이 학습 경험을 다양화하려는 용도일 뿐 과제 자체는 무기한인 경우를 구분하고, 각각의 처리를 하지 않으면 상태 혼동(state aliasing)과 경험 재생(experience replay) 무효화가 생겨 준최적 정책과 학습 불안정이 생긴다고 논증한다(초록).

## 해결 방법과 핵심 아이디어
- (i) 시간 제한이 환경의 일부인 경우: 에이전트 입력에 남은 시간을 포함하는 시간 인식(time-awareness, TA)을 제안한다. 남은 시간을 -1에서 1로 정규화한 스칼라로 관측에 붙인다(Section 1, 2).
- (ii) 시간 제한이 학습 편의용인 경우: 시간 초과로 끝난 지점에서는 다음 상태 가치로 부트스트랩하는 부분 에피소드 부트스트래핑(partial-episode bootstrapping, PEB)을 제안한다. 환경 종료와 시간 초과를 구분한다(Section 3).
- 실험 알고리즘: 표 형태 Q-learning과 PPO(OpenAI Baselines 구현, Schulman et al. 2017의 하이퍼파라미터)(Section 1).

## 성능 기여
- 표 형태 Q-learning: Two-Goal Gridworld(T = 3)에서 시간 인식 없는 에이전트는 시간 초과를 환경 종료로 받아들여 시간이 부족해도 가까운 목표로 가려 하고, 시간 인식 에이전트는 제한 안에서 최적 정책을 학습한다고 서술(Section 2, Fig. 1).
- PPO, 시간 제한 과제(Section 2, Fig. 3): OpenAI Gym의 MuJoCo 연속 제어 9개 과제(T = 1000, Reacher는 T = 50)에서 시간 인식 PPO가 성능과 안정성을 향상시킨다고 서술. 할인율 0.99에서는 일부 과제(Walker2d-v1, Humanoid-v1)에서 일반 PPO가 처음에는 대등하다가 정체하고, 할인율 1에서는 시간 인식 없는 PPO가 크게 발산하는 일이 잦다고 서술한다. 구체 수치는 그림 위주로 이 카드는 적지 않는다.
- PEB(Section 3): 시간 제한 에피소드 200스텝으로 학습해도 Hopper-v1에서 10^6 스텝(두 시간) 이상 뛰는 정책을 학습했다고 서술(Section 1).
- 시드: 10개(0, 1000, ..., 9000)로 에이전트와 환경 난수를 초기화(Section 1).

## 한계 및 후속 연구 과제
- 저자가 밝힌 한계 서술: Section 4 Discussion과 Section 5 Conclusion에 있으나 이 카드는 세부 문구를 확인하지 못했다.
- 이 논문은 고정된 시간 제한(T)과 시간 초과 종료를 다룬다. 탐색률 임계값 도달 같은 상태 의존적 종료를 다룬 서술은 원문에서 찾지 못했다.

## 본 연구와의 관련성 및 차별점
- 열린 질문 2에서 에피소드 종료와 가치 부트스트랩 처리와 관련되는 것으로 보임(추정). 본 연구가 에피소드 종료를 어떻게 처리하는지는 이 작업의 입력에 없으므로 이 논문과의 대응은 판정하지 않는다.
- 이 논문이 보인 것은 고정 시간 제한 과제에서 남은 시간 입력과 PEB가 PPO의 성능과 안정성에 영향을 줄 수 있다는 점이다. 속도 보상 신호의 소멸, 가치 붕괴, 95% 조기 종료의 영향은 이 논문이 말하는 범위 밖이다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지(저자, 제목, ICML 2018, PMLR 80, 쪽 4045-4054, Stockholm) | 위와 같음 | 확인됨 | PMLR 논문 페이지와 volume 목록 페이지 |
| arXiv와 PMLR의 쪽 차이 | 카드에 없음 | 확인됨 | arXiv journal-ref는 4042-4051, PMLR 페이지는 4045-4054 |
| DOI | 확인하지 못함 | 확인됨 | 열람한 출처에 DOI 없음 |
| 원문 형태 | arXiv 및 PMLR 대조 | 수정 | 열람한 것은 arXiv v4 PDF만. PMLR PDF는 열지 않음 |
| 인공적 가치 붕괴(artificial value collapse), 종료 직전 학습 신호 파괴 | 정량 결과 | 삭제 | 해당 표현과 주장이 원문에 없음. 원문은 일관되지 않은 반환과 상태 혼동 서술 |
| 시간 인식과 PEB로 전 환경에서 비약적 상승, 분산 대폭 감소 | 정량 결과 | 수정 | 원문은 TA가 시간 제한 과제에서 개선, 일부 과제에서 대등 후 정체, 할인율 1에서 발산 방지. "전 환경 비약적 상승" 근거 없음 |
| OpenAI Gym 0.26과 Gymnasium의 terminated/truncated 분리의 근본적 토대 | 정량 결과 | 삭제 | 원문에 없음 |
| 환경: Hopper, Walker2d, HalfCheetah, Reacher, InvertedPendulum 등 | 위와 같음 | 확인됨 | Fig. 3, 본문 |
| 수백만 스텝, 다중 시드 | 학습 예산 | 수정 | 시드 10개(0~9000) 확인. 스텝 수는 과제별(축에 2 x 10^6, 5 x 10^6 등)이라 일괄 표기 삭제 |
| Termination/Truncation 수식 y_t 표기 | Section 3 | 수정 | 원문은 환경 종료와 시간 초과 종료의 구분과 PEB를 설명. 카드의 표기를 원문 문구로 교체 |
| 저자 한계: 연속 제어 위주, SLAM 등 미포함 | 저자가 밝힌 한계 | 삭제 | 해당 서술을 찾지 못함(Section 4~5 문구는 확인하지 못함) |
| 탐색률 임계값 95% 조기 종료 경계 왜곡 | 원문 판단 | 삭제 | 근거 없는 추측. 원문이 다루지 않음 |
| 본 연구의 masked IPPO가 95% 도달 시 V=0 절단이라는 서술, 속도 신호 소멸을 증명 | 가설 3 | 삭제 | 이 연구의 설정은 입력에 없고 원문도 증명하지 않음 |
| 16대 로봇 | 본 연구 서술 | 삭제 | 입력에 없는 설정 |
| 쪽 번호 4046-4052 | Section 쪽 | 삭제 | 확인하지 못함 |
