---
title: "Go-Explore: a New Approach for Hard-Exploration Problems"
authors: "Adrien Ecoffet, Joost Huizinga, Joel Lehman, Kenneth O. Stanley, Jeff Clune"
year: 2019
venue: "arXiv:1901.10995 (Nature 2021: First return, then explore)"
original_pdf: "archive/papers/Go-Explore a New Approach for Hard-Exploration Problems.pdf"
raw_text: "thesis/raw/Go-Explore a New Approach for Hard-Exploration Problems.md"
---

# Go-Explore: a New Approach for Hard-Exploration Problems

## 1. 핵심 아이디어 및 방법 요약

고난도 탐색 환경에서 기존 내재적 동기 강화학습이 겪는 근본적 한계인 분리(detachment: 과거 유망한 프론티어를 망각하는 현상)와 탈선(derailment: 유망 상태로 복귀하는 도중 탐색 노이즈로 인해 경로를 이탈하는 현상)을 해결하는 새로운 패러다임 Go-Explore를 제안한다.
알고리즘은 세 가지 기본 원칙으로 구성된다: (1) 방문한 유망 상태들을 아카이브(archive)에 보존, (2) 임의의 탐색 노이즈 없이 결정론적으로 해당 상태로 먼저 복귀(Return)한 뒤 그 지점에서 새로운 탐색(Explore)을 개시, (3) 발견된 성공 궤적을 모방 학습을 통해 강인화(Robustify).
Montezuma's Revenge에서 사전 지식 없이도 기존 최고 기록의 약 4배인 43,000점 이상, 도메인 지식 결합 시 인간 세계 기록을 10배 이상 능가하는 평균 650,000점(최고 1,800만 점)을 기록하며 초인간적 성능을 달성한다.

## 2. MA-SLAM-Goal-Selection 적용점

Go-Explore의 '탈선(derailment)'과 '먼저 도달 후 탐색(first return, then explore)' 개념은 MA-SLAM-Goal-Selection의 교착 현상을 해석하고 해결하는 결정적인 단서를 제공한다.
TASK-165 보고서의 분석에 따르면, 로봇 7은 (215,87)에서 오른쪽 목표 (224,74)까지 총 37셀의 경로가 계획되어 있었으나, 5셀 이동 후 곧바로 왼쪽 (209,90) 목표로 전환하여 원점으로 복귀하는 탈선을 반복했다.
즉, 목표를 완주하여 미지의 영역에 도달하기도 전에 너무 빈번하게 목표 재평가와 행동 전환이 개입함으로써 탐색 궤적이 제자리에서 탈선하는 것이다.
Go-Explore의 원칙을 적용하여 두 가지 개선 구조를 설계할 수 있다.
첫째, 로봇이 선택한 프론티어 목표 지점에 실제로 도달하거나 물리적으로 경로가 차단되기 전까지는 중간 목표 재선택을 일시 유예하고 해당 목표로의 전진을 보장하는 'Commit-then-Explore' 실행 규칙이다.
둘째, 로봇 개별 관측 버퍼에 미방문 프론티어 stepping stone을 아카이브로 보관하고, 국소 교착 상태에 진입했을 때 과거 아카이브된 고가치 프론티어로 결정론적으로 이동한 뒤 탐색을 재개하는 복귀 메커니즘을 도입할 수 있다.

## 3. 연구의 한계 및 연구 공백

저자가 명시했듯이 Go-Explore의 1단계 탐색은 시뮬레이터를 원하는 상태로 임의 리셋하거나 결정론적으로 재생할 수 있는 환경(settability)을 크게 활용하므로, 물리적 시간이 단방향으로 흐르는 실제 로봇의 온라인 주행 환경에는 직접 적용할 수 없다.
또한 상태 공간을 이산적 셀(cell)로 추상화하는 휴리스틱에 의존한다.
16대의 실제 자율이동 로봇이 각자 비가역적인 물리 주행을 수행하며 패킷 손실이 발생하는 통신 환경에서, 중앙 아카이브 리셋 없이 분산 로컬 플래너 수준에서 '탈선 방지 및 완주 보장'을 구현하는 기법은 본 연구의 중요한 차별화 공백이다.
