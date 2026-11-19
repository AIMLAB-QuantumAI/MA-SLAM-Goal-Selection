# Confidence-Controlled Exploration: Efficient Sparse-Reward Policy Learning for Robot Navigation

## 서지
- 저자: Bhrij Patel, Kasun Weerakoon, Wesley A. Suttle, Alec Koppel, Brian M. Sadler, Tianyi Zhou, Amrit Singh Bedi, Dinesh Manocha
- 제목: Confidence-Controlled Exploration: Efficient Sparse-Reward Policy Learning for Robot Navigation
- venue(학술지·학회 전체 이름): IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS 2025)
- 연도 / 권(호) / 쪽 / 월: 2025 / pp. 2337-2344 / October 2025 (Hangzhou, China)
- DOI 또는 arXiv ID: 10.1109/IROS60139.2025.11246149 (arXiv:2306.06192)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Confidence-Controlled Exploration Efficient Sparse-Reward Policy Learning for Robot Navigation.md
- 원문 형태: arXiv 선공개본 및 IROS 2025 게재 목차 대조

## 문제 정의
실제 환경에서 로봇 내비게이션 및 자율 탐색은 목표 도달이나 신규 공간 개척 시에만 보상이 주어지는 극심한 희소 보상(sparse rewards) 구조를 갖는다. 이를 완화하기 위해 널리 사용되는 표준 기법인 엔트로피 정규화(entropy regularization, 목적함수에 엔트로피 보너스 추가)와 임의의 보상 성형(reward shaping)은 보상 함수를 왜곡하여 학습 불안정성을 초래한다. 특히 고정된 엔트로피 보너스는 정책 분포를 인위적으로 균등하게 펴는(uniform) 압력을 지속적으로 행사하여, 에이전트가 특정 경로로 확신을 갖고 나아가는 것을 방해하고 불필요한 제자리 방황과 지그재그 주행을 유발한다.

## 해결 방법과 핵심 아이디어
- 신뢰도 제어 탐색(Confidence-Controlled Exploration, CCE)(Section III, pp. 2-4):
  보상 함수나 목적함수를 전혀 변경하지 않고, 정책의 정보 엔트로피(policy entropy, 즉 정책의 불확실성/신뢰도)에 따라 상호작용 궤적의 길이(trajectory length)를 적응적으로 조절한다:
  1) 불확실성이 높을 때(엔트로피 높음, 신뢰도 낮음): 궤적 길이를 짧게 끊어(short horizon), 의미 없는 장거리 방황 데이터가 수집되는 것을 차단하고 다양한 초기 상태에서 탐색하도록 한다.
  2) 확신이 높을 때(엔트로피 낮음, 신뢰도 높음): 궤적 길이를 길게 연장하여(long horizon), 유망한 탐색 경로를 끝까지 밀고 나가는 활용(exploitation)을 극대화한다.
- 광범위한 호환성: REINFORCE, PPO, SAC 등 현대 온폴리시 및 오프폴리시 정책 경사 알고리즘에 수식 수정 없이 즉각 적용 가능하다(Section III-B, p. 4).

## 성능 기여
- 비교 대상:
  1) 고정 궤적 길이 기준선(Fixed-Trajectory Length Baselines; 짧은 고정 길이, 긴 고정 길이).
  2) 표준 엔트로피 정규화 정책(Entropy-Regularized PPO/SAC).
  3) 휴리스틱 거리 보상 성형(Distance-based Reward Shaping).
- 비교 환경: Unity 기반 복잡 지형 시뮬레이션 환경 및 Clearpath Jackal UGV 실제 야외 로봇 플랫폼(Section IV & V, pp. 4-7).
- 학습 예산: 150 에피소드 고정 샘플 예산(Fixed training sample budget), 다중 시드 평가.
- 정량 결과 (Section V, pp. 5-7, Fig. 3-5, Table I):
  - 동일한 표본 예산 하에서 CCE는 표준 엔트로피 정규화 기준선 대비 목표 도달 성공률을 18% 향상시킴.
  - 생성된 주행 경로의 총 길이를 20%~38% 단축하여 비효율적인 동선 낭비를 대폭 제거함.
  - 지형 고도 이동 비용(elevation cost)을 9.32% 절감함.
  - 실제 Jackal UGV 주행 검증에서, 엔트로피 정규화 에이전트는 불확실한 분기점에서 결정을 내리지 못하고 좌우로 흔들리며 속도가 저하되었으나, CCE 에이전트는 매끄럽고 빠른 직진 주행을 달성함.

## 한계 및 후속 연구 과제
- 저자가 밝힌 한계: 단일 에이전트 지상 주행 로봇을 대상으로 검증되었으며, 다수의 로봇이 통신을 주고받는 협력 탐색 MARL 환경으로의 직접적인 확장은 검증되지 않았다.
- 원문을 읽고 판단한 한계: 궤적 길이를 동적으로 변화시키는 방식은 GPU 기반 대규모 병렬 벡터 환경(Ray, Isaac Gym)에서 고정된 텐서 버퍼 크기를 전제로 하는 고속 롤아웃 파이프라인과 결합할 때 추가적인 패딩 처리가 요구된다.

## 본 연구와의 관련성 및 차별점
- 공통 지침 2절의 열린 질문 2번 중 가설 (4) 엔트로피 정규화가 정책을 균등하게 유지하여 수렴을 방해하는 현상에 대한 가장 직관적인 실증 논문이다.
- 차별점: 본 연구는 능동 SLAM에서의 목표 셀 선택(masked IPPO)을 다루는 반면, Patel et al.은 로봇 내비게이션의 궤적 길이 제어를 다룬다.
- 다섯 가지 가설에 대한 근거:
  - (1) 학습량 부족: 지지. 표본 예산이 150 에피소드로 제한된 조건에서도 탐색 방식을 바로잡으면 성공률이 급상승함을 보여준다.
  - (2) 큰 행동 공간: 간접 지지.
  - (3) 약한 속도 신호 보상: 지지. 희소 보상 환경에서 임의의 reward shaping을 가하는 것이 정책을 오히려 불안정하게 만듦을 지적했다.
  - (4) 엔트로피 정규화가 정책을 균등하게 유지: 결정적 지지. 목적함수에 엔트로피 보너스를 더하는 전통적인 엔트로피 정규화는 정책이 최적 행동으로 결정적 수렴을 하는 것을 지속적으로 방해하고, 후보 행동들 사이에 인위적인 균등 확률을 유지시켜 로봇이 단호한 전진을 하지 못하고 방황하게 만든다. 본 연구의 masked IPPO가 프론티어 휴리스틱보다 느린 주요 원인 중 하나로 엔트로피 정규화에 의한 정책 균등화 및 우회 주행이 강력히 지목된다.
  - (5) 모방 초기화의 효과: 근거 없음.
