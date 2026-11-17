---
title: "The Exploration-Exploitation Dilemma Revisited: An Entropy Perspective"
authors: "Renye Yan, Yaozhong Gan, You Wu, Ling Liang, Junliang Xing, Yimao Cai, Ru Huang"
year: 2024
venue: "arXiv:2408.09974"
original_pdf: "archive/papers/The Exploration-Exploitation Dilemma Revisited An Entropy Perspective.pdf"
raw_text: "thesis/raw/The Exploration-Exploitation Dilemma Revisited An Entropy Perspective.md"
---

# The Exploration-Exploitation Dilemma Revisited: An Entropy Perspective

## 1. 핵심 아이디어 및 방법 요약

강화학습의 근본 문제인 탐색과 활용의 불균형을 엔트로피 관점에서 재해석하고, 상태별 숙련도에 따라 탐색 강도를 자율 조절하는 엔드투엔드 적응형 프레임워크 AdaZero를 제안한다.
상태 숙련도 인자 α(s) ∈ [0, 1]를 도입하여 적응형 벨만 방정식을 정의하며, 총 가치 함수는 Qtotal(s, a) = E[Σ γ^i (Rext(si, ai) + (1 - α(si)) Rint(si, ai))] 로 구성된다.
에이전트가 상태에 미숙한 초기 단계(α(s) → 0)에서는 오토인코더 재구성 오차 기반 내재적 보상 Rint를 극대화하고, 숙련도가 포화된 상태(α(s) → 1)에서는 외재적 보상 Rext의 활용에 집중한다.
Montezuma's Revenge 환경에서 기존 모델 대비 최종 보상을 최대 15배 향상시켰으며, 65개 Atari 및 MuJoCo 벤치마크 전반에서 단일 하이퍼파라미터 설정으로 우수한 성능을 입증한다.

## 2. MA-SLAM-Goal-Selection 적용점

MA-SLAM-Goal-Selection의 교착 상태는 로봇이 이미 지도를 대부분 완성한 구역(높은 숙련도 상태)에 머물면서도 국소 프론티어 간 가치 차이가 없어 argmax가 동일 왕복을 반복할 때 발생한다.
AdaZero의 상태 숙련도 개념을 SLAM 점유 격자 지도(occupancy grid)의 국소 미탐색 비율 및 belief 엔트로피에 대응시킬 수 있다.
구체적으로 로봇의 현재 위치 주변 격자 지도의 숙련도 α(s)가 매우 높은데도 전역 coverage 증가가 정체된 상태라면, 현재의 순수 외재적 이득 기반 argmax 결정을 강제로 차단하고 (1 - α(s))에 비례하는 탐색 무작위성(소프트맥스 온도 상승 또는 미방문 장거리 프론티어 우선 선택)을 주입하는 동적 전환 규칙을 설계할 수 있다.
이는 고착 지점에서 단순 휴리스틱 제외(tabu)에 의존하지 않고 상태 지식의 성숙도에 기반하여 합리적으로 탐색 모드로 전환하는 기준을 제공한다.

## 3. 연구의 한계 및 연구 공백

저자가 제시한 구조는 상태 오토인코더와 숙련도 평가 네트워크를 정책 네트워크와 병렬로 유지하고 지속적으로 학습시켜야 하므로 계산 자원 소모가 크다.
또한 단일 에이전트의 완전 관측 이미지 환경을 전제로 설계되어, 16대의 로봇이 통신 지연이나 단절로 인해 서로 다른 로컬 지도를 보유하고 있는 비동기 분산 SLAM 환경에서는 로봇 상호 간의 숙련도 동기화 문제가 발생한다.
이러한 한계는 다중 로봇 통신 제약 하에서 추가적인 무거운 오토인코더 네트워크 없이 경량 점유 격자 지도의 국소 엔트로피만으로 숙련도를 추정하고 탐색 행동을 조절하는 분산 적응 기법이라는 연구 공백을 드러낸다.
