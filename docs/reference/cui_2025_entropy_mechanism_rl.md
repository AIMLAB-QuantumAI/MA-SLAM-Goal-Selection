---
title: "The Entropy Mechanism of Reinforcement Learning for Reasoning Language Models"
authors: "Ganqu Cui, Yuchen Zhang, Jiacheng Chen, Lifan Yuan, Zhi Wang, Yuxin Zuo, Haozhan Li, Yuchen Fan, Huayu Chen, Weize Chen, Zhiyuan Liu, Hao Peng, Lei Bai, Wanli Ouyang, Yu Cheng, Bowen Zhou, Ning Ding"
year: 2025
venue: "arXiv:2505.22617"
original_pdf: "archive/papers/The Entropy Mechanism of Reinforcement Learning for Reasoning Language Models.pdf"
raw_text: "thesis/raw/The Entropy Mechanism of Reinforcement Learning for Reasoning Language Models.md"
---

# The Entropy Mechanism of Reinforcement Learning for Reasoning Language Models

## 1. 핵심 아이디어 및 방법 요약

추론 언어 모델을 위한 강화학습 과정에서 초기에 정책 엔트로피가 급감하는 엔트로피 붕괴(entropy collapse) 현상과 그로 인한 탐색 능력 저하 및 성능 포화를 규명한다.
엔트로피 H와 다운스트림 성능 R 사이에 성립하는 경험적 변환 방정식 R = -a exp(H) + b 를 정립하여 성능 상한이 엔트로피 소진에 의해 결정됨을 이론적·실험적으로 보인다.
소프트맥스 정책에서 1스텝 엔트로피 변화량은 행동 로그 확률과 행동 로짓 변화(advantage에 비례) 간의 공분산에 의해 결정됨을 증명한다: H(πk+1|s) - H(πk|s) ≈ -η Cov[log π(a|s), π(a|s) A(s, a)].
공분산이 양수로 크게 나타나는 고확신-고이득 행동의 과도한 업데이트를 제한하는 Clip-Cov 및 KL-Cov 기법을 제안하여 엔트로피 붕괴를 방지하고 탐색을 지속시킴으로써 추론 성능을 개선한다.

## 2. MA-SLAM-Goal-Selection 적용점

MA-SLAM-Goal-Selection의 로봇 정책 네트워크는 소프트맥스 출력 형태의 feed-forward 액터로 동작한다.
이 논문의 이론적 도출은 우리 고착 지점에서 나타난 관측치(1·2위 로짓 차이가 0.005-0.030에 불과하고 엔트로피가 이론상 최대치의 98.1-99.4%에 달함)의 수식적 배경을 제공한다.
유효 프론티어 행동들의 advantage 차이가 거의 없는 대칭적 환경에서는 공분산 항 Cov[log π, π A]이 0에 수렴하여 엔트로피가 더 이상 감소하지 않고 평평한 분포로 정체된다.
이러한 상태에서 greedy argmax를 적용하면 극히 미세한 로짓 차이로 인해 5셀 전진 후 반대 방향 프론티어가 다시 1위로 뒤바뀌는 결정론적 폐회로가 필연적으로 형성된다.
따라서 정책의 공분산 및 엔트로피 비율을 실시간 모니터링하여, 공분산이 0에 가깝고 엔트로피가 상한선에 도달한 상태에서는 argmax를 엄격히 차단하고 소프트맥스 샘플링을 강제하거나 유효 액션 클러스터링을 거치도록 하는 추론 스케줄링 규칙을 도출할 수 있다.

## 3. 연구의 한계 및 연구 공백

이 연구는 자기회귀 대규모 언어 모델의 텍스트 토큰 생성이라는 단일 에이전트의 이산 시퀀스 생성 환경에 초점을 맞추고 있다.
16대의 물리적 로봇이 2D 격자 지도 상에서 이동하며 센서 데이터를 수집하고 통신 패킷 지연 및 드롭을 겪는 다중 에이전트 능동 SLAM 환경의 동역학적 특성은 반영되지 않았다.
이러한 한계는 다중 로봇 통신 제약 하에서 각 로봇의 국소 정책 엔트로피 역학과 이웃 로봇과의 목표 중복도를 결합하여 분산적으로 행동 선택 메커니즘을 조율하는 본 연구의 핵심 기여 영역을 명확히 한다.
