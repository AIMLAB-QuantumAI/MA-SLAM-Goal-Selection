# The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games

## 서지
- 저자: Chao Yu, Akash Velu, Eugene Vinitsky, Jiaxuan Gao, Yu Wang, Alexandre Bayen, Yi Wu
- 제목: The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games
- venue(학술지·학회 전체 이름): Advances in Neural Information Processing Systems (NeurIPS 2022), Datasets and Benchmarks Track
- 연도 / 권(호) / 쪽 / 월: 2022 / vol. 35 / pp. 24611-24624 / November 2022 (New Orleans, LA, USA)
- DOI 또는 arXiv ID: 10.52202/068431-1787 (arXiv:2103.01955)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games.md
- 원문 형태: 게재본

## 문제 정의
협력 다중 에이전트 강화학습(MARL) 연구에서 온폴리시(on-policy) PPO는 오프폴리시(off-policy) 가치 기반 기법(QMIX 등)에 비해 표본 효율성이 현저히 떨어지고 다중 로봇 협동에 적합하지 않다는 통념이 지배적이었다. 이로 인해 많은 연구들이 복잡한 가치 분해나 도메인 특화 구조에 매달렸다. 본 논문은 도메인 특화 알고리즘 수정 없이 표준 PPO(중앙 비평자를 쓰는 MAPPO 및 독립 비평자를 쓰는 IPPO)에 몇 가지 핵심적인 구현 세부사항(implementation details)을 올바르게 적용하는 것만으로도 오프폴리시 SOTA 알고리즘들과 대등하거나 그 이상의 성능을 낼 수 있음을 엄밀히 입증하고자 한다.

## 해결 방법과 핵심 아이디어
- 프레임워크: 중앙 집중식 비평자를 가진 MAPPO와 독립적인 가치망을 갖는 IPPO를 수립하고, 클리핑 목적함수와 GAE(Generalized Advantage Estimation)를 적용한다(Section 3, pp. 24613-24614).
- PPO 성능을 좌우하는 5대 핵심 구현 권장안(Section 5, pp. 24618-24620):
  1. 가치 정규화(Value Normalization): 에피소드 실현 수익의 분산이 큰 환경에서 가치 함수의 회귀 타겟을 러닝 평균과 표준편차로 정규화한다(Suggestion 1, p. 24618). GAE 계산 시 이를 다시 역정규화함으로써 가치망 붕괴를 원천 방지한다.
  2. 에이전트별 전역 상태(Agent-Specific Global State, AS): 중앙 비평자의 입력으로 전체 전역 상태에 각 에이전트의 국소 관측을 결합하여 에이전트 식별성과 전역 문맥을 동시에 확보한다(Suggestion 2, p. 24619).
  3. 훈련 데이터 분할 및 적정 에폭: 수집된 롤아웃 데이터를 미니배치로 분할하고 에폭 수를 10~15회로 유지하여 과도한 정책 갱신에 의한 붕괴를 막는다(Suggestion 3, p. 24619).
  4. 정책 및 가치 클리핑: $\epsilon=0.2$ 클리핑을 통해 정책 이동 폭을 제한한다(Suggestion 4, p. 24620).
  5. 배치 크기: 충분히 큰 배치 크기를 사용하여 정책 경사 추정의 분산을 낮춘다(Suggestion 5, p. 24620).
- 엔트로피 계수 관리: 엔트로피 정규화 가중치 $\sigma$를 0.01~0.015 수준으로 낮게 통제하여, 지나친 엔트로피 보너스로 인해 정책이 균등 분포에 갇히는 현상을 방지한다(Table 9-12, p. 24623).

## 성능 기여
- 비교 대상: QMIX, VDN, QTRAN, CW-QMIX, AI-QMIX, MADDPG, RODE, CDS 등 주요 오프폴리시 SOTA 알고리즘 일체.
- 비교 환경: StarCraft Multi-Agent Challenge(SMAC 14개 맵), Google Research Football(GRF 6개 시나리오), Particle-World(MPE 4개 시나리오), Hanabi 벤치마크(Section 4, pp. 24614-24618).
- 학습 예산: 시나리오당 10M~25M(어려운 환경은 50M) 환경 단계(environment steps), 6개 무작위 시드(seeds) 평균 및 표준편차 보고(Table 1, 2, pp. 24616-24617).
- 정량 결과:
  - SMAC Hard 및 Super-Hard 맵에서 MAPPO는 QMIX를 일관되게 능가함(Table 1: 3s5zvs3s6z 맵에서 MAPPO 84.4% vs QMIX 63.3%; corridor 맵에서 MAPPO 100.0% vs QMIX 84.4%; 27mvs30m 맵에서 MAPPO 93.8% vs QMIX 39.1%).
  - GRF 축구 환경에서 25M 스텝 훈련 시 오프라인 사전훈련 모델(TiKick)이나 내재 보상 모델(CDS)에 필적하는 득점률을 표준 MAPPO가 달성함(Table 2).
  - 가치 정규화 아블레이션(Fig. 2, p. 24618): MPE Spread 환경에서 가치 정규화가 없을 경우 보상이 -200 이하로 곤두박질치며 학습이 완전히 실패했으나, 가치 정규화 적용 시 보상이 즉각 -50 수준으로 급상승하며 안정적으로 수렴함.

## 한계 및 후속 연구 과제
- 저자가 밝힌 한계: 온폴리시 알고리즘의 본질적 특성상 최소 수천만(10M~50M) 단계 이상의 환경 표본을 요구하므로, 물리 로봇이나 느린 시뮬레이터 환경에서는 학습 시간이 과도하게 길어질 수 있다.
- 원문을 읽고 판단한 한계: 관측과 행동이 정형화된 게임 환경(SMAC, 축구) 위주로 실험되었으며, 미지의 공간에서 지도를 확장해 나가는 SLAM 탐색처럼 관측 차원과 기하학적 토폴로지가 실시간으로 변화하는 공간 로보틱스 도메인에는 직접 적용 시 공간적 인코더 설계가 추가로 요구된다.

## 본 연구와의 관련성 및 차별점
- 공통 지침 2절의 열린 질문 2번(masked IPPO가 비학습 휴리스틱보다 느린 원인)에 대한 구현론적·샘플 효율론적 핵심 벤치마크이다.
- 차별점: 본 연구는 능동 SLAM 목표 선택을 위해 33x33 지도 채널을 관측하는 masked IPPO인 반면, Yu et al.은 게임 벤치마크를 위한 표준 MAPPO/IPPO 구현 최적화를 분석한다.
- 다섯 가지 가설에 대한 근거:
  - (1) 학습량 부족: 결정적 지지. 온폴리시 PPO가 복잡한 다중 에이전트 협력에서 의미 있는 정책을 형성하기 위해서는 최소 10,000,000~25,000,000(1천만~2천5백만) 환경 스텝의 막대한 학습량이 전제되어야 한다. 수십만~수백만 스텝 미만으로 훈련된 PPO는 정책이 미성숙하여 비학습 프론티어 휴리스틱에 압도당하는 것이 필연적이다.
  - (2) 큰 행동 공간: 지지. 복잡한 환경(SMAC, Hanabi)에서 무효 행동 마스킹(Action Masking)을 기본 적용하여 유효 행동 집합만을 표집함으로써 경사 분산을 억제했다.
  - (3) 약한 속도 신호 보상: 지지. 가치 정규화(Value Normalization)가 없으면 탐색 과정의 불균일한 보상 크기로 인해 가치 함수가 왜곡되고 정책 경사가 소실됨을 실험적으로 명확히 증명했다.
  - (4) 엔트로피 정규화가 정책을 균등하게 유지: 지지. 엔트로피 계수를 0.01~0.015 이하로 철저히 제한하지 않고 크게 두면, 에이전트가 행동 선택에서 확신을 갖지 못하고 균등 분포에 머물러 탐색 속도가 늦어지는 현상을 방지해야 함을 시사한다.
  - (5) 모방 초기화의 효과: 근거 없음.
