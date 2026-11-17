---
title: "Unifying Count-Based Exploration and Intrinsic Motivation"
authors: "Marc G. Bellemare, Sriram Srinivasan, Georg Ostrovski, Tom Schaul, David Saxton, Remi Munos"
year: 2016
venue: "NeurIPS 2016 (arXiv:1606.01868)"
original_pdf: "archive/papers/Unifying Count-Based Exploration and Intrinsic Motivation.pdf"
raw_text: "thesis/raw/Unifying Count-Based Exploration and Intrinsic Motivation.md"
---

# Unifying Count-Based Exploration and Intrinsic Motivation

## 1. 핵심 아이디어 및 방법 요약

연속적이거나 고차원인 비테이블형(non-tabular) 강화학습 환경에서 고전적 방문 횟수 기반 탐색을 일반화하기 위해, 임의의 밀도 모델(density model)로부터 의사 계수(pseudo-count)를 도출하는 수학적 프레임워크를 제안한다.
새로운 상태 관측 시 밀도 모델의 확률 변화인 재부호화 확률(recoding probability) ρ'n(x)을 정의하고, 연립 방정식 체계를 풀어 의사 계수 N^n(x) = ρn(x)(1 - ρ'n(x)) / (ρ'n(x) - ρn(x)) 를 유도한다.
도출된 의사 계수를 탐색 보너스 r+ = (N^n(x) + c)^(-1/2) 형태로 변환하여 내재적 동기(intrinsic motivation)와 카운트 기반 탐색 이론을 통합한다.
DQN 및 A3C 알고리즘과 결합하여 극단적 희소 보상 환경인 Montezuma's Revenge를 비롯한 다수의 Atari 2600 게임에서 탐색 성능을 비약적으로 향상시킨다.

## 2. MA-SLAM-Goal-Selection 적용점

이 연구는 MA-SLAM-Goal-Selection에서 상태 및 목표의 '방문 빈도'를 어떻게 모델링해야 하는지에 대한 본질적인 통찰을 제공한다.
TASK-165의 실험 결과, 로봇의 물리적 방문 경계 셀(boundary cell)을 카운트하여 제외하는 방식은 240 decisions 동안 단 하나의 유효 행동도 걸러내지 못해 교착 탈출에 완전히 실패했다.
반면 로봇이 정책을 통해 제안했던 '제안 목표 좌표(proposed goal)'의 빈도를 추적하여 제외했을 때는 8,992개의 비효율적 후보가 성공적으로 제거되어 즉시 루프를 탈출했다.
이는 Bellemare et al.의 이론대로 탐색 제어의 카운트 대상이 단순한 물리적 에이전트 위치 x가 아니라, 에이전트의 의도와 행동 공간을 포괄하는 '목표 제안 공간'이어야 함을 보여준다.
따라서 SLAM 지도 상에서 프론티어 후보군에 대한 의사 계수 N^(g)를 실시간 갱신하고, 빈번히 제안되었으나 coverage를 넓히지 못한 프론티어의 탐색 가치를 (N^(g))^(-1/2) 형태로 급격히 감쇠시키는 카운트 기반 프론티어 필터링 메커니즘을 구축할 수 있다.

## 3. 연구의 한계 및 연구 공백

저자가 지적했듯이 밀도 모델의 표현력에 따라 상태 공간 거리 척도(metric)가 왜곡될 수 있으며, 밀도 모델의 학습 속도와 심층 가치 함수의 수렴 속도 간의 불일치(timescale mismatch) 문제가 존재한다.
또한 단일 에이전트 환경만을 다루었기 때문에 통신이 제한된 분산 다중 로봇 시스템에서 16대 로봇의 비동기적 방문 이력을 전역 밀도 모델 없이 어떻게 통합하고 정규화할 것인가는 다루지 않았다.
이는 16대 로봇이 각자의 부분 지도와 제한된 통신 패킷을 활용해 분산적으로 프론티어 의사 계수를 동기화하고 의사결정에 반영하는 메커니즘이라는 연구 공백을 제시한다.
