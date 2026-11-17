---
title: "Confidence-Controlled Exploration: Efficient Sparse-Reward Policy Learning for Robot Navigation"
authors: "Bhrij Patel, Kasun Weerakoon, Wesley A. Suttle, Alec Koppel, Brian M. Sadler, Tianyi Zhou, Amrit Singh Bedi, Dinesh Manocha"
year: 2023
venue: "arXiv:2306.06192"
original_pdf: "archive/papers/Confidence-Controlled Exploration Efficient Sparse-Reward Policy Learning for Robot Navigation.pdf"
raw_text: "thesis/raw/Confidence-Controlled Exploration Efficient Sparse-Reward Policy Learning for Robot Navigation.md"
---

# Confidence-Controlled Exploration: Efficient Sparse-Reward Policy Learning for Robot Navigation

## 1. 핵심 아이디어 및 방법 요약

희소 보상 환경의 로봇 내비게이션에서 보상 함수를 인위적으로 변경하지 않고 정책 엔트로피를 통해 탐색 효율을 극대화하는 신뢰도 기반 탐색 제어(Confidence-Controlled Exploration, CCE)를 제안한다.
정책 엔트로피와 마르코프 체인의 혼합 시간(mixing time) 사이의 반비례 관계에 착안하여, 정책의 불확실성이 높을 때는 궤적 길이를 줄여 빠른 상태 리셋과 다각적 탐색을 유도하고, 신뢰도가 높을 때는 궤적 길이를 연장하여 목표 도달 활용(exploitation)을 극대화한다.
엔트로피 기반 궤적 길이 결정식은 Kc = round(α - (Hc / H0) * (α - K0)) 형태의 단조 감소 선형 매핑을 사용한다.
REINFORCE, PPO, SAC 알고리즘과 결합하여 시뮬레이션 및 Clearpath Husky 실로봇 환경에서 고정 궤적 기준선 대비 성공률 18% 향상, 경로 길이 20-38% 단축, 고도 비용 9.32% 절감을 입증한다.

## 2. MA-SLAM-Goal-Selection 적용점

이 연구는 MA-SLAM-Goal-Selection에서 발생한 argmax-vs-샘플링 교착 문제를 해결하는 데 가장 직접적으로 적용 가능한 핵심 방법론을 제공한다.
TASK-165 분석에서 확인된 교착의 물리적 핵심 메커니즘은 로봇이 계획 경로(예: 37셀)의 극히 일부인 5셀(2m)만 이동한 뒤 다음 decision에서 즉시 반대 방향 목표(예: 15셀 경로)로 전환하며 동일 구간을 왕복하는 조기 목표 재선택(premature replanning)이었다.
우리 시스템의 환경 루프(env.py:1013-1035) 및 추론 어댑터의 두 가지 구체적 결정 지점에 CCE 원리를 직접 결합할 수 있다.
첫째, 주행 실행 구간(commitment horizon)의 동적 결정 지점이다.
정책 네트워크의 유효 행동 분포 엔트로피 Hc와 최대 엔트로피 Hmax의 비율(Hc / Hmax)을 계산하여, 특정 프론티어 방향으로 확률이 집중된 경우(저엔트로피 상태) 실행 스텝 수를 기본 5셀에서 15-25셀로 동적으로 확장함으로써 목표 완주 전 섣부른 역방향 전환을 물리적으로 차단한다.
둘째, 의사결정 방식의 동적 전환(action readout) 지점이다.
TASK-165 로그에서 확인된 로봇 7의 엔트로피 비율 0.9816 또는 군집 로봇의 0.993-0.994처럼 엔트로피 비율이 임계치(예: 0.95)를 초과하는 고불확실성 상태에서는 결정적 argmax 대신 온도 T=1의 소프트맥스 샘플링을 적용하여 대칭적 폐회로를 분기시키고, 엔트로피가 낮은 확신 상태에서는 온도를 0으로 낮추어(argmax) 불필요한 무작위 방황 없이 최단 경로로 전진하도록 제어할 수 있다.

## 3. 연구의 한계 및 연구 공백

저자가 직접 밝힌 바에 따르면, CCE는 병목 구간이 심하고 상태 간 이동 경로가 제한된 환경(예: MuJoCo 미로 환경)에서는 고정 궤적 기준선 대비 성능 개선 폭이 크지 않다.
또한 실로봇 실험에서 동역학적으로 불가능한 속도 명령이 출력되어 심한 모터 진동이 발생하는 한계가 있으며, 완전 관측 단일 로봇 내비게이션에 국한되어 연구되었다.
16대의 로봇이 통신 단절 및 부분 관측 SLAM 지도 상에서 서로의 탐색 영역을 분할해야 하는 다중 에이전트 협력 환경에서는 개별 로봇의 엔트로피뿐 아니라 로봇 간 상호 간섭과 통신 상태를 함께 고려한 신뢰도 기반 궤적 제어가 필수적이므로, 이는 우리 연구가 해결해야 할 독자적인 학술적 공백이다.
