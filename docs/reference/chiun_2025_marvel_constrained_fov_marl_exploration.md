---
title: MARVEL: Multi-Agent Reinforcement Learning for constrained field-of-View multi-robot Exploration in Large-scale environments
authors: Jimmy Chiun, Shizhe Zhang, Yizhuo Wang, Yuhong Cao, Guillaume Sartoretti
year: 2025
venue: arXiv:2502.20217
archive_path: archive/papers/MARVEL Multi-Agent Reinforcement Learning for constrained field-of-View multi-robot Exploration in Large-scale environments.pdf
raw_text_path: thesis/raw/MARVEL Multi-Agent Reinforcement Learning for constrained field-of-View multi-robot Exploration in Large-scale environments.md
---

# MARVEL: Multi-Agent Reinforcement Learning for constrained field-of-View multi-robot Exploration in Large-scale environments 레퍼런스 분석

## 1. 핵심 아이디어 및 방법 요약

이 연구는 드론과 같이 시야각(Field-of-View, FoV)이 제한된 카메라 센서를 장착한 다중 로봇 팀이 미지의 대규모 실내 환경을 효율적으로 탐색하기 위한 탈중앙화 MARL 프레임워크 MARVEL을 제안한다.
환경의 통행성과 연결성을 나타내는 토폴로지 그래프 G_t 상에서 프론티어 분포와 최적 관측 방향(informative heading h_k)을 융합하는 그래프 주의집중 네트워크(GAT)를 구축한다.
관측점(viewpoint)과 센서 방향의 결합으로 인해 폭발적으로 증가하는 행동 공간을 제어하기 위해, 관측 가능한 프론티어 수 기준으로 상위 x개(논문에서는 3개) 최적 방향만을 선별하는 정보 주도 행동 프루닝(information-driven action pruning) 전략을 도입한다.
또한 프론티어가 국소 시야에 잡히지 않는 장거리 구간에서 로봇이 방황하는 것을 방지하기 위해, 최근접 프론티어로 향하는 A* 경로 상의 노드를 나타내는 이진 가이드포스트 신호(guidepost signal g_k)를 노드 특징으로 주입한다.
시뮬레이션 및 실제 드론 3대 배치 실험을 통해 최대 90m x 90m 대규모 실내 환경에서 기존 탐색 플래너 대비 뛰어난 탐색 시간과 커버리지 성능을 달성한다.

## 2. MA-SLAM-Goal-Selection 연구에 빌려올 수 있는 구체적 아이디어

우리 연구실의 최근 난제인 logistics 지도 cycling 현상(평평한 행동 확률 분포 하에서 argmax 취득 시 5셀 이동 후 반대 방향으로 되돌아가는 현상)에 대해 MARVEL의 가이드포스트 신호(guidepost signal g_k)와 행동 프루닝 전략은 결정적인 돌파구를 제공한다.
우리 에이전트가 좁은 복도나 프론티어가 먼 영역에 위치할 때, 최근접 프론티어까지의 최단 A* 경로를 따라가는 방향의 행동에 가이드포스트 플래그를 제공함으로써 정책이 불필요한 왕복 진동 없이 목표로 직진하도록 유도할 수 있다.
또한 정보 주도 행동 프루닝 기법은 우리 모델의 action mask 메커니즘을 고도화하여, 기대 정보량이 전무하거나 역방향 회귀를 유발하는 비효율적 프론티어 후보를 마스킹 단계에서 사전에 걸러내는 데 활용할 수 있다.
이러한 구조적 유도는 현재 softmax 온도 1 샘플링으로 76.9%에서 95.2%로 향상된 커버리지를 유지하면서도, 의사결정 수(156 decisions)를 비학습 휴리스틱(56 decisions) 수준으로 대폭 압축하는 데 직접적으로 기여한다.

## 3. 이 연구의 한계와 우리 연구의 기여 포인트

저자가 밝힌 한계로서 본 논문은 2D 실내 환경에 국한되어 3D 고도 변화를 포함하는 입체 탐색을 다루지 못하며, 3~4대 규모의 소형 드론 편대에서만 검증되었다.
더욱 결정적인 한계는 모든 로봇의 위치와 그래프 정보를 전역 완전 통신(all-to-all communication)으로 완벽하게 공유한다고 가정하여, 실제 지하 및 재난 현장의 극단적인 대역폭 제약과 간헐적 통신 환경을 전혀 반영하지 못했다는 점이다.
이러한 통신 가정의 결함은, 통신 대역폭이 엄격히 제한된 Ad-hoc 네트워크 상에서 16대 대규모 로봇 팀이 능동 SLAM 협력 탐색을 수행하고, 제한된 국소 통신 하에서도 cycling 없는 고효율 목표 선택을 완수하는 우리 연구의 현실적 우수성과 기여도를 극명하게 보여준다.
