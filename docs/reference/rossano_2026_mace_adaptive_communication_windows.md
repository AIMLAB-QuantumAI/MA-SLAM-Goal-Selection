---
title: Communication-Constrained Multi-Robot Exploration With Adaptive Communication Windows
authors: Ben Rossano, Jaein Lim, Jonathan P. How
year: 2026
venue: arXiv:2609.12502
archive_path: archive/papers/Communication-Constrained Multi-Robot Exploration With Adaptive Communication Windows.pdf
raw_text_path: thesis/raw/Communication-Constrained Multi-Robot Exploration With Adaptive Communication Windows.md
---

# Communication-Constrained Multi-Robot Exploration With Adaptive Communication Windows 레퍼런스 분석

## 1. 핵심 아이디어 및 방법 요약

이 연구는 통신이 간헐적으로 제한된 환경에서 다중 로봇 탐색의 정보 공유와 이동 효율성을 절충하기 위해 적응형 통신 윈도우 기반 탈중앙화 프레임워크 MACE(Multi-robot Adaptive Communication-aware Exploration)를 제안한다.
기존의 고정 랑데부(fixed rendezvous) 방식은 탐색을 중단하고 무조건 복귀하므로 불필요한 이동 낭비가 심하고, 순수 기회주의적(opportunistic) 방식은 통신 기회를 능동적으로 찾지 않아 장기간 정보 고립이 발생하는 문제를 지적한다.
MACE는 스케줄링된 통신 윈도우(t_c_ij) 시점에 로봇이 과거 통신 지점(C_ij)으로 복귀하는 결정을 차량 오리엔티어링 문제(Vehicle Orienteering Problem, VOP) 변형으로 정식화한다.
로봇은 통신 지점으로 이동하면서 경로 상에서 달성할 수 있는 프론티어 탐색 이득과 복귀에 소요되는 우회 비용(detour cost)을 함께 롤아웃으로 평가하여, 우회 비용이 적을 때만 통신을 적극 시도하고 비용이 과도하면 독립 탐색(tau_i <- argmax U_front)을 지속한다.
다양한 미로, 터널, 도시 격자 지도 시뮬레이션에서 MACE는 기존 간헐적 통신 기반 다중 로봇 탐색 기법 대비 전체 탐색 시간을 최대 23% 단축하는 성능을 달성한다.

## 2. MA-SLAM-Goal-Selection 연구에 빌려올 수 있는 구체적 아이디어

우리 연구(16대 로봇, 통신 transport 대역폭 제약, local window 33)에서 로봇들이 동료와의 지도 불일치로 인해 특정 영역에서 배회하거나 cycling에 빠지는 문제를 해결하는 데 MACE의 통신 조율 구조는 직접적인 단서를 제공한다.
MACE의 핵심인 '적응형 통신 윈도우'와 '우회 비용 기반의 통신/탐색 분기 논리'는, 우리 프레임워크에서 통신 패킷 교환 주기와 프론티어 목표 선택 주기를 결합하는 방식으로 이식될 수 있다.
특히 로봇이 통신을 무리하게 시도하느라 미탐색 영역 전진을 포기하고 후퇴하는 진동 현상을 방지하기 위해, 우리 DRL 에이전트의 목표 선택 시 통신 연결 가능성과 프론티어 접근성을 단일 가치 네트워크나 action mask에서 조건부로 분리 평가하는 구조를 도입할 수 있다.
또한 5셀 단위의 잦은 재선택 대신 통신 윈도우 주기 동안 목표 커밋을 유지하는 매크로 플래닝 방식을 적용하면, 현재 softmax 샘플링 후 156회까지 증가한 의사결정 횟수를 대폭 줄여 비학습 휴리스틱 수준의 압축된 경로 효율을 얻을 수 있다.

## 3. 이 연구의 한계와 우리 연구의 기여 포인트

저자가 명시한 한계로서 본 연구는 2D 그리드월드 시뮬레이션에 머물러 고충실도 3D 물리 시뮬레이터(Gazebo 등) 검증이 부재하며, 무선 전파 모델도 가시선 중심의 단순 모델을 사용한다.
또한 통신 지점 집합 C_ij를 로봇 쌍(pairwise)마다 유지하고 VOP를 온라인 휴리스틱으로 푸는 방식은, 로봇 수가 3~6대 수준을 넘어 우리 연구처럼 16대 고밀도 로봇 팀으로 확장될 경우 연산량과 조합 수가 급증하여 실시간 스케줄링 충돌을 유발할 수 있다(추정).
이러한 조합적 휴리스틱의 확장 한계는, 16대 대규모 로봇 팀의 대역폭 제약 협력 능동 SLAM을 종단간 강화학습(DRL) 정책으로 학습하여 온라인 계산 오버헤드 없이 즉각적인 목표 선택 및 교착 회피를 달성하려는 우리 연구의 독자적 가치와 기여도를 뒷받침한다.
