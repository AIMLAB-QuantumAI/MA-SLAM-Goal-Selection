---
title: "Cyclophobic Reinforcement Learning"
authors: "Stefan Sylvius Wagner, Peter Arndt, Jan Robine, Stefan Harmeling"
year: 2023
venue: "Transactions on Machine Learning Research (08/2023)"
original_pdf: "archive/papers/Cyclophobic Reinforcement Learning.pdf"
raw_text: "thesis/raw/Cyclophobic Reinforcement Learning.md"
public_metadata: "https://arxiv.org/abs/2308.15911"
updated: 2026-11-07
tags: [reinforcement-learning, cycle-avoidance, inference-adaptation, TASK-168]
---

# Cyclophobic Reinforcement Learning

## 원문에서 확인한 설계

로컬 원문 `thesis/raw/Cyclophobic Reinforcement Learning.md`의 페이지 구분자와 `archive/papers/Cyclophobic Reinforcement Learning.pdf`를 정본으로 삼는다. PDF는 첫 저자를 Stefan Wagner로 표기하며, [공식 arXiv 서지](https://arxiv.org/abs/2308.15911)는 Stefan Sylvius Wagner로 표기한다. frontmatter는 확인된 전체 이름을 보존한다. 공동 저자는 Peter Arndt, Jan Robine, Stefan Harmeling이고 원문과 공식 서지의 게재지는 TMLR 08/2023이다.

§2.1, p.3은 episode 내 상태-행동 이력에서 반복을 검출하고, 사이클 직전 상태-행동 쌍에 매 반복마다 음의 내재 보상 -1을 부여한다. 원문의 식 (1)은 다음과 같다.

$$ r_{\mathrm{cycle}}(s,a;\mathcal{H}_{\mathrm{episodic}})=-1. \tag{1} $$

같은 쌍에 사이클이 여러 번 발생하면 총 페널티는 반복 수에 비례해 누적되며 각 반복의 증분은 -1이다. 원문은 이 누적을 무한히 계속할 수 있다고 설명한다. §2.1의 식 (2)는 보상을 SARSA로 전파한다.

$$ Q(s,a)\leftarrow(1-\eta)Q(s,a)+\eta\left[r(s,a)+\gamma Q(s',a')\right]. \tag{2} $$

식 (3)은 외재 보상과 사이클 보상을 합한다.

$$ r(s,a)=\rho r_{\mathrm{ex}}(s,a)+r_{\mathrm{cycle}}(s,a;\mathcal{H}_{\mathrm{episodic}}). \tag{3} $$

§2.2와 §3은 크기가 다른 cropped observation을 계층적으로 사용해 국소 반복에 대한 지식을 다른 위치로 일반화한다. 이는 단순히 목표 좌표를 tabu 목록에 넣는 방법과 다르다.

## TASK-168에서 채용한 아이디어와 차이

[[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-165_inference-cycling-fix_20261107-154130+0900.md|TASK-165]]의 목표 이력 제외와 [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-166_confidence-hybrid-inference_20261107-165200+0900.md|TASK-166]]의 단일 -4 로짓 차감에 이어, [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-167_h1-h2-root-cause-analysis_20261107-173702+0900.md|TASK-167]]은 반복에 비례한 누적 차감과 동적 마스크를 제안했다. [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-168_recalibrated-h1-h2_20261107-174800+0900.md|TASK-168]]은 재학습 없이 이 두 추론 변형을 비교한다.

TASK-168 누적 변형은 로봇별 제안 목표 좌표의 zero-local-gain 선택 횟수를 episode 동안 누적한다. 최근 12 decisions의 실패 목표 이력에 있는 후보에만 그 누적 횟수만큼 로짓을 차감한다. 첫 실패 뒤 같은 후보가 다시 나오면 -1, 추가 실패 선택 뒤 -2가 되며 누적 장부는 잘라내지 않는다. 12-decision 활성 창에서 목표가 사라지면 차감을 일시 중단한다. 이는 원문의 반복당 -1 누적 아이디어를 차용한 **목표 좌표 기반 추론 근사**다. 상태-행동 사이클 보상, SARSA 전파, 계층적 표현 또는 원 논문의 재현이 아니다.

동적 마스크 변형은 TASK-165에서 가져온 프로젝트 구현이다. 최근 12개의 모든 제안 목표를 gain과 무관하게 제공 mask에서 제외하고, 모든 후보가 지워지면 원래 mask로 복귀한다. **원문에서 로짓 차감 또는 동적 마스크 제거를 직접 제안했다는 근거는 확인하지 못했다.** 본문에 `logit` 또는 `mask` 설계가 있는 것으로 이전 노트와 TASK-167을 읽어서는 안 된다. 두 변형의 차이는 강도뿐 아니라 실패 이력만 쓰는지 모든 제안 이력을 쓰는지도 포함하므로 순수한 페널티 강도 비교가 아니다.

## 한계와 해석 경계

원문 §5.1, pp.11–12는 tabular 방식의 관측 불변성 부족, 물체 종류와 색이 많은 환경에서의 수렴 어려움, 전체 관측 이력 저장 부담을 밝힌다. 원문은 MiniGrid와 MiniHack의 단일 에이전트 결과를 제시한다. 16대 동시 이동, 통신 지연, 서로 길을 막는 현상이나 프로젝트의 5셀 실행 후 재선택 계약을 검증한 논문은 아니다.

목표 재제안은 실제 목표 도착이나 동일 상태 재방문을 뜻하지 않는다. 5셀 뒤 새로 관측한 free 셀이 없다고 유익한 장거리 이동이 무가치한 것도 아니다. 누적 차감과 tabu는 필요한 재방문까지 억제할 수 있고, 고정 checkpoint의 기존 확률 정책을 바꾼다. 원문의 내재 보상 누적이 이 추론 변형의 최적성, 수렴 또는 성공을 보장하지 않는다. 프로젝트 actor는 행동별 Q값이 아닌 logits를 출력하므로 critic state-value를 특정 목표의 가치로 보고 직접 깎을 근거도 없다.

제공 mask의 후보가 1개라면 원래 mask를 사용하는 local_frontier 역시 같은 행동만 반환한다(`scripts/posttraining_frontier.py:49–52`). N-decision 후 위임을 트리거해도 대안 행동이 생기지 않는다. 원래 mask 바깥 행동이나 환경의 후보 생성 변경 없이 이 개별 로봇의 탈출을 보장할 수 없으며, 팀 성공과 해당 로봇의 탈출 여부를 구분해야 한다.

TASK-168의 H2mask RNG165 office는 N=8 singleton 안전장치를 추가한 뒤 기존 TASK-165의 209 decisions에서 258로 늘었다. 첫 목표 차이는 decision45의 로봇0이며, 이때 원래/축소 후보 수가 모두 24로 회복됐는데도 최대 4-decision 위임의 잔여분이 이어졌다. 단일 후보 중의 위임은 같은 행동만 만들고, 후보 회복 뒤의 지속 위임은 필요한 기존 선택까지 바꿀 수 있다는 별도 부작용이다. 또한 직전 제안 목표를 제외하는 mask와 같은 목표를 유지하려는 H1 commitment는 충돌하므로, 함께 켰다는 이유만으로 두 아이디어의 장점을 모두 얻는다고 해석할 수 없다. 상세 실측과 일반화 한계는 위 TASK-168 링크에 둔다.

## 보강 이력

2026-11-07 TASK-168에서 p.3의 누적 내재 보상과 pp.11–12의 한계를 원문으로 재확인했다. 이전의 “동적 마스크도 원 설계”, “실험을 완벽히 뒷받침”, “재발을 원천 방지”, 행동별 critic 감쇠 주장 대신 출처와 프로젝트 변형의 경계를 명시했다. 새 외부 논문 다운로드나 `sync_all.py` 실행은 없었다.
