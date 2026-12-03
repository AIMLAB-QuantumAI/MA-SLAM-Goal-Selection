---
title: "Soft Actor-Critic: Off-Policy Maximum Entropy Deep Reinforcement Learning with a Stochastic Actor"
authors: "Tuomas Haarnoja, Aurick Zhou, Pieter Abbeel, Sergey Levine"
year: 2018
venue: "ICML 2018 (arXiv:1801.01290)"
original_pdf: "archive/papers/Soft Actor-Critic Off-Policy Maximum Entropy Deep Reinforcement Learning with a Stochastic Actor.pdf"
raw_text: "thesis/raw/Soft Actor-Critic Off-Policy Maximum Entropy Deep Reinforcement Learning with a Stochastic Actor.md"
---

# Soft Actor-Critic: Off-Policy Maximum Entropy Deep Reinforcement Learning with a Stochastic Actor

## 1. 핵심 아이디어 및 방법 요약

표준 강화학습의 기대 보상 최대화 목적함수에 정책 엔트로피 항을 결합한 최대 엔트로피 강화학습 프레임워크를 제안한다.
목적함수는 J(π) = Σ E[r(st, at) + α H(π(·|st))] 로 정의되며, 온도 파라미터 α를 통해 보상 획득과 엔트로피 최대화(무작위 탐색) 사이의 균형을 조절한다.
이 목적함수 하에서 정책은 동등하게 유망한 여러 행동 모달에 확률 질량을 분배하므로 다중 모달 행동을 효과적으로 포착할 수 있다.
이론적으로 수렴성이 보장되는 Soft Policy Iteration을 도출하고, 이를 오프폴리시 심층 액터-크리틱 구조로 구현하여 연속 제어 벤치마크에서 높은 샘플 효율성과 안정성을 달성한다.

## 2. MA-SLAM-Goal-Selection 적용점

MA-SLAM-Goal-Selection에서 관측된 추론 교착 문제는 학습된 피드포워드 액터가 최대 엔트로피의 98~99%에 달하는 평평한 확률 분포를 출력할 때, 이를 argmax로 강제 압축하면서 발생한다.
이 논문에서 제시하는 엔트로피-보상 트레이드오프 수식 J(π)은 학습 시 주입된 엔트로피 정규화가 평가 시 어떻게 다중 모달 확률을 형성하는지 명확히 설명한다.
특히 추론 단계에서 행동을 선택할 때 단일 고정 규칙(순수 argmax 또는 고정 T=1 샘플링)을 일률적으로 적용하지 않고, 정책 분포의 국소 엔트로피 H(π(·|st)) 크기에 따라 유효 온도 T 또는 argmax 전환 임계치를 동적으로 조절하는 적응적 온도 스케줄링(adaptive temperature) 설계에 직접 차용할 수 있다.
결과적으로 대칭적 후보가 많은 고엔트로피 상태에서는 엔트로피 탐색을 유지하고, 단일 목표가 명확한 저엔트로피 상태에서는 결정적 선택을 수행하도록 유도할 수 있다.

## 3. 연구의 한계 및 연구 공백

본 연구에서 제시된 온도 파라미터 α는 고정 하이퍼파라미터로 설정되어 도메인별 미세 튜닝이 요구되며, 주로 단일 에이전트의 연속 행동 공간을 대상으로 검증되었다.
또한 환경 전체가 완전 관측 가능하다고 가정한 단일 MDP 프레임워크에 기반하므로, 16대의 로봇이 비동기 통신 제약 및 국소 관측 하에서 협력하는 다중 로봇 SLAM 환경에서의 이산적 프론티어 목표 선택 문제에 곧바로 적용하기에는 구조적 한계가 존재한다.
이러한 한계는 16대 다중 로봇의 국소 신뢰도와 통신 단절을 고려하여 분산적으로 의사결정 온도를 적응 제어하는 우리 연구의 독자적인 기여 공백을 형성한다.
