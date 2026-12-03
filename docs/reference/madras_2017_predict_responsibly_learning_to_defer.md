---
title: "Predict Responsibly: Improving Fairness and Accuracy by Learning to Defer"
authors: "David Madras, Toniann Pitassi, Richard Zemel"
year: 2017
venue: "NeurIPS 2018 (arXiv:1711.06664)"
original_pdf: "archive/papers/Predict Responsibly Improving Fairness and Accuracy by Learning to Defer.pdf"
raw_text: "thesis/raw/Predict Responsibly Improving Fairness and Accuracy by Learning to Defer.md"
---

# Predict Responsibly: Improving Fairness and Accuracy by Learning to Defer

## 1. 핵심 아이디어 및 방법 요약

기계학습 모델이 모든 상황에서 단독으로 결정을 내리지 않고, 자신의 예측 신뢰도와 외부 의사결정자(Decision-Maker, DM)의 특성을 고려하여 판단을 하류의 대체 결정자에게 위임(pass/defer)하는 '위임 학습(Learning to Defer)' 프레임워크를 제안한다.
기존의 단순 거절 학습(rejection learning)을 확장하여, 외부 결정자의 예측 비용 및 잠재적 편향(bias)까지 포함하는 목적함수 Ldefer = Σ E[(1 - si) ℓ(Yi, Y^M,i; θ) + si ℓ(Yi, Y^D,i)] 를 정의하고 최적 위임 확률 π(X)를 모델과 결합하여 학습한다.
임계치 기반의 후처리 기법 및 엔드투엔드 혼합 전문가(Mixture-of-Experts) 구조를 통해 외부 결정자에게 넘길 최적의 데이터 영역을 분할한다.
인간 평가자가 불일치하거나 심한 편향을 지닌 환경에서도 위임 모델을 통해 전체 의사결정 파이프라인의 분류 정확도와 공정성을 동시에 크게 향상시킬 수 있음을 입증한다.

## 2. MA-SLAM-Goal-Selection 적용점

이 연구는 MA-SLAM-Goal-Selection에서 학습된 정책과 비학습 고전 휴리스틱 간의 성능 격차를 해소하는 실용적인 하이브리드 아키텍처를 제시한다.
선행 연구 데이터에 따르면, 비학습 고전 규칙인 local_frontier 기준선은 불과 56 decisions만에 coverage 95%를 달성하는 압도적인 효율성을 보인다.
반면 학습된 신경망 정책은 결정적 argmax 평가 시 1,200 decisions 동안 영구 교착(coverage 76.9%)에 빠졌으며, T=1 소프트맥스 샘플링으로 탈출한 뒤에도 156 decisions가 소요되어 local_frontier보다 여전히 2.8배 많은 결정을 소모했다.
Madras et al.의 Learning to Defer 원리를 우리 로봇의 목표 선택 루프에 다음과 같이 적용할 수 있다.
신경망 정책의 출력 엔트로피가 95% 이상으로 높거나 최근 N회 내에 왕복 사이클이 감지되는 '저신뢰도 불확실성 상태'가 발생하면, 신경망이 억지로 샘플링 결정을 내리는 대신 신뢰할 수 있는 결정론적 백업 전문가(DM인 local_frontier 휴리스틱)에게 해당 스텝의 목표 선택 권한을 위임(defer)한다.
이러한 적응적 위임(adaptive deferral) 구조를 통해, 개방 공간에서는 학습된 신경망의 협력적 장거리 목표 배분을 활용하고, 복도나 대칭 구조의 교착 구역에서는 고효율 local_frontier로 즉각 전환하여 156 decisions를 56 decisions 수준으로 대폭 단축시킬 수 있다.

## 3. 연구의 한계 및 연구 공백

저자가 제시한 모델은 외부 결정자의 가용성과 성능이 사전에 정적으로 고정되어 있거나 즉각적으로 호출 가능하다고 가정하며, 단일 분류(classification) 문제에 국한되어 있다.
16대의 이동 로봇이 통신 지연과 패킷 유실을 겪는 분산 능동 SLAM 환경에서는 언제 어떤 동료 로봇이나 로컬 휴리스틱에 결정을 위임해야 할지 실시간 통신 상태에 따라 동적으로 달라진다.
통신 단절 시 로봇 개별 관측 신뢰도에 기반하여 신경망 정책과 분산 로컬 휴리스틱 간의 위임 타이밍을 자율적으로 전환하는 분산 협력형 위임 기법은 본 연구가 개척해야 할 독창적인 연구 공백이다.
