---
title: "Summary: Confidence-Adaptive Selection and Deadlock Resolution for MA-SLAM"
date: "2026-11-07"
type: "research_synthesis"
project: "MA-SLAM-Goal-Selection"
---

# 신뢰도 적응형 행동 선택 기반 MA-SLAM 교착 해소 종합 고찰

## 1. 배경 및 문제 구조 요약

MA-SLAM-Goal-Selection 연구에서 확인된 logistics 지도의 영구 교착(coverage 76.9% 정체, decisions 1200 소모)은 feed-forward 액터의 넓고 평평한 확률 분포(이론상 최대치의 98.1-99.4%에 달하는 고엔트로피), 짧고 고정된 주행 구간(5셀/2m 이동 후 조기 재평가), 그리고 결정적 argmax 선택이 맞물려 형성된 결정론적 2-스텝 폐회로다.
온도 1의 소프트맥스 샘플링으로 coverage 95.2%를 달성하고 decisions를 156으로 대폭 줄였으나, 이는 여전히 순수 비학습 규칙 기반인 local_frontier 기준선(56 decisions)에 비해 약 2.8배 많은 결정을 소모하며 비효율적이다.
따라서 무작위성에만 전적으로 의존하는 단순 샘플링을 넘어, 정책의 불확실성(엔트로피/신뢰도)을 동적으로 모니터링하고 제어 방식을 지능적으로 전환하는 정교한 해결책이 요구된다.

## 2. 가장 유망한 하이브리드 조합 가설

10편의 선행 연구 문헌을 종합 검토한 결과, MA-SLAM의 argmax-vs-샘플링 교착을 해소하고 결정 효율을 56 decisions 수준으로 끌어올리기 위한 가장 유망한 아키텍처는 세 가지 방법론의 시너지 조합으로 판단된다.
이는 아직 실험적으로 직접 구현 및 검증되지 않은 이론적 추측에 근거한 제안이며, 본 문서에서는 이를 명확한 가설(Hypothesis)로 규정한다.

가설 1. 신뢰도 적응형 커밋먼트 및 행동 선택 (CCE + Go-Explore 원리)
Patel et al.(2023)의 Confidence-Controlled Exploration(CCE)과 Ecoffet et al.(2019)의 Go-Explore 원리를 융합하여 주행 구간과 결정 모드를 이원화한다.
정책의 정규화된 엔트로피 비율(H / Hmax)이 0.8 이하인 고신뢰도 상태에서는 긴 주행 구간(15-25셀) 동안 결정론적 argmax를 적용하여 목표 지점까지 탈선(derailment) 없이 완주하도록 보장한다.
반대로 엔트로피가 0.95를 초과하는 고불확실성 대칭 상태에서는 주행 구간을 짧게 제한하거나 동적으로 온도를 올려 소프트맥스 샘플링으로 빠르게 분기를 생성한다.

가설 2. 목표 공간 사이클 페널티 및 불안정화 (Cyclophobic RL + MRVF 원리)
Wagner et al.(2023)의 Cyclophobic Reinforcement Learning과 Tao et al.(2026)의 MRVF 원리를 결합하여 폐회로를 물리적으로 제거한다.
로봇별로 최근 10-12 스텝의 제안 목표 좌표 시퀀스 Hgoal을 메모리 버퍼로 유지하고, 현재 액터의 상위 후보가 이미 최근 제안되었으나 신규 coverage를 증가시키지 못한 목표일 경우 음의 사이클 페널티(rcycle = -l)를 로짓에 직접 부과하거나 마스크에서 임시 배제한다.
이는 준최적 안정점에 포획된 대칭적 왕복 행동을 강제로 불안정화(unstable)시켜 즉시 미방문 프론티어로 고개를 돌리게 만든다.

가설 3. 고착 시 국소 휴리스틱으로의 적응적 위임 (Learning to Defer 원리)
Madras et al.(2017)의 Learning to Defer 원리를 채택하여, 고엔트로피와 제안 목표 사이클이 동시에 감지되는 극한 교착 상태에서는 신경망의 확률적 샘플링에 의존하지 않고 고효율 비학습 기준선인 local_frontier 휴리스틱에게 목표 선택을 일시적으로 위임(defer)한다.
이 하이브리드 위임 구조는 광활한 공간에서는 신경망 정책의 전역 분산 조율 능력을 향상시키고, 복잡한 통로 교착에서는 local_frontier의 최단거리 돌파력(56 decisions)을 즉시 흡수함으로써 탐색 속도와 성공률을 극대화할 수 있을 것으로 추정된다.

## 3. 향후 구현 및 실증 로드맵

상기 가설을 실증하기 위해 후속 연구에서는 다음과 같은 단계적 검증을 제안한다.
1단계로는 추가 재학습 없이 추론 어댑터(runtime adapter) 레벨에서 '목표 공간 사이클 페널티 버퍼(Cyclophobic ring buffer)'와 '엔트로피 기반 적응적 온도(CCE adaptive temperature)'를 결합한 경량 스케줄러를 우선 배포하여 decisions 수치 변화를 측정한다.
2단계로는 교착 임계치 도달 시 local_frontier로 권한을 위임하는 규칙 기반 스위칭 모듈을 붙여 56 decisions와의 격차를 좁힌다.
마지막 3단계로는 16대 로봇의 통신 단절 및 패킷 지연 상황을 모사한 분산 환경에서 각 로봇이 독자적으로 엔트로피와 사이클을 판단해 탈출하는 분산 복원력(resilience)을 평가하는 것이다.
