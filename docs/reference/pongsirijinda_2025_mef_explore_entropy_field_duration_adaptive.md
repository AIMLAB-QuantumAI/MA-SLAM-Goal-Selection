---
title: MEF-Explore: Communication-Constrained Multi-Robot Entropy-Field-Based Exploration
authors: Khattiya Pongsirijinda, Zhiqiang Cao, Billy Pik Lik Lau, Ran Liu, Chau Yuen, U-Xuan Tan
year: 2025
venue: IEEE Transactions on Automation Science and Engineering (IEEE T-ASE), DOI: 10.1109/TASE.2025.3575237
archive_path: archive/papers/MEF-Explore Communication-Constrained Multi-Robot Entropy-Field-Based Exploration.pdf
raw_text_path: thesis/raw/MEF-Explore Communication-Constrained Multi-Robot Entropy-Field-Based Exploration.md
---

# MEF-Explore: Communication-Constrained Multi-Robot Entropy-Field-Based Exploration 레퍼런스 분석

## 1. 핵심 아이디어 및 방법 요약

이 연구는 현실적인 통신 제약 환경에서 다중 지상 로봇의 협력 탐색 효율과 성공률을 높이기 위해 2계층 통신 인식 정보 공유 전략과 엔트로피 필드 기반 탐색 전략으로 구성된 MEF-Explore를 제안한다.
상시 연결이 보장되는 저속 통신으로는 각 로봇의 현재 좌표(coordinates)만을 경량 브로드캐스트하고, 로봇 간 거리가 일정 범위 이내로 근접했을 때만 고속 통신을 활성화하여 점유 격자 지도를 병합하는 2계층 동적 그래프 네트워크를 운영한다.
미지의 영역에 대한 인력(attractiveness)과 동료 로봇 간 분산 및 암묵적 랑데부(implicit rendezvous)를 유도하기 위해 프론티어 엔트로피와 로봇 엔트로피를 결합한 목적 함수를 정립한다.
특히 내비게이션 스택이 빈번한 목표 교체로 인해 교착(stuck)되는 문제를 해결하기 위해, 현재 목표에 완전히 도달했거나(Pos_cur(i) = g_cur(i)) 최소 기준 이동 시간(t >= t_ref = k_ref * d(Pos_pre, g_cur) / v_max) 이상 경과했을 때만 새 목표로 전환을 허용하는 지속 시간 적응형 목표 할당(duration-adaptive goal-assigning) 모듈을 적용한다.
시뮬레이션 및 실기 로봇 실험에서 기존 기법 대비 21.32% 빠른 탐색 시간과 16.67% 높은 성공률을 입증한다.

## 2. MA-SLAM-Goal-Selection 연구에 빌려올 수 있는 구체적 아이디어

우리 연구실의 TASK-165 현안인 logistics 지도 cycling 문제(단기 5셀/2m 이동 후 목표를 재평가할 때 반대 방향으로 되돌아가는 현상)에 대해 MEF-Explore의 수식 (13)~(16)은 가장 본질적인 메커니즘을 제공한다.
논문이 정확히 지적하듯, 목표 지점에 완전히 도달하기 전에 중간 경로에서 새로운 목표를 지나치게 자주 갱신하면 내비게이션 스택과 플래너가 폐회로 진동(stuck)에 빠진다.
따라서 MEF-Explore의 지속 시간 적응형 기준(t >= t_ref)을 차용하여, 우리 DRL 추론 파이프라인에서 한 번 선택된 프론티어 목표에 대해 최소 이동 셀 수(또는 타임스텝 수) 동안 목표 커밋(commitment)을 강제하는 매크로 액션 윈도우를 도입할 수 있다.
또한 저속 위치 공유와 근접 지도 병합으로 나뉜 2계층 통신 모델은 우리 프로젝트의 대역폭 제한 transport 모델과 구조적으로 완벽히 일치하여, 통신 대역폭 부하를 최소화하면서도 동료 로봇의 대략적 위치를 반영한 상호 간섭 회피 마스크를 생성하는 데 직접 활용할 수 있다.
이러한 목표 지속성 제어는 softmax 샘플링 하에서 156회까지 치솟은 의사결정 수(decisions)를 비학습 휴리스틱(56회) 수준으로 억제하는 핵심 열쇠가 된다.

## 3. 이 연구의 한계와 우리 연구의 기여 포인트

저자가 결론에서 밝힌 한계로서 본 기법은 동종 지상 로봇(UGV) 환경에만 국한되어 있으며, 가변적인 통신 강도와 이기종 센서 구성에 대한 적응성 분석이 추가로 필요하다.
또한 엔트로피 필드와 포텐셜 필드 형태의 수치적 휴리스틱에 기반하므로, 복잡한 물류 창고나 미로와 같은 환경에서 장애물의 기하학적 형태에 대한 장기적 공간 추론 능력이 결여되어 지역 최적해에 머무를 위험이 있다(추정).
이러한 휴리스틱의 한계는 대규모 복잡 지도에서 종단간 심층 강화학습(DRL)을 통해 비선형적 공간 토폴로지와 동료 조율을 동시에 학습하고, 여기에 지속 시간 적응 메커니즘을 통합하여 16대 로봇의 통신 제약 능동 SLAM 탐색 효율을 극대화하려는 우리 연구의 독보적인 연구 공백과 기여를 입증한다.
