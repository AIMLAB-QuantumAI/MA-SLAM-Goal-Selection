# 논문 원문 다운로드 요청 (2026-11-18, Phase 1 취합)

> **처리 상태 (2026-11-18 13:30 확인): 8편 수령 완료, 재추출 3편 완료.** 사용자가 8편을 `archive/papers/`에 넣었고(11-18 12:50~12:58) `thesis/raw/`에 텍스트를 추출했다(12:59). 의장이 파일을 직접 확인했다. 8편 모두 PDF와 raw가 있고 raw가 PDF 텍스트와 단어 집합 98~100% 일치한다. 원문 형태는 첫 쪽 증거로 보면 TMC 5편(Liu 2024, Li 2026, Li 2024, Xie 2025, Huang 2026)과 Atzmon 2020(JAIR 67권 549-579쪽 머리글)은 게재본이고 Okumura PIBT 2022와 Stern 2019는 arXiv 표기가 있는 판본이다. Huang 2026(PARE-MARL)의 PDF 머리글에 "VOL. 25, NO. 12, DECEMBER 2026"이 인쇄되어 있다. 재추출한 Sun 2024, Huang 2024(QMNet), Chiun 2025(MARVEL)의 raw는 게재본 텍스트다(Sun raw에 게재본의 "3.10"과 머리글 "VOL. 23, NO. 12"가 있고 arXiv v1의 "1.97"은 없음). 이 8편의 카드 작성과 독립 검증은 2026-11-18 14:00에 끝났다(`cards/E_added_20261118/`, 병합 BibTeX에는 7편이 들어갔고 Stern 2019는 월, 개최지, 게재본 저자 순서를 확인하지 못해 제외). 이 문서에서 더 요청하는 논문은 없다.

네 조사 클러스터의 `_NEED_DOWNLOAD.md`를 하나로 합쳤다. 이 8편은 제목, 저자, venue, 연도, 권(호), 쪽, DOI를 Crossref(`https://api.crossref.org/works/<DOI>`)에서 직접 열어 확인했다. 원문은 로컬에 없어 카드를 쓰지 못했다. "요청 사유"는 제목에서 짐작한 것이고 초록이나 본문을 읽고 확인한 내용이 아니다(추정). 받으시면 `C:\AIMLAB\archive\papers\`에 두시고 알려 주시면 카드를 만들고 `COMPARISON.md`를 갱신한다.

## 우선순위 높음 (TMC 게재, 조율 또는 MAPF)

| # | 제목 | 저자 | venue, 연도(권호, 쪽) | DOI | 요청 사유(제목 기반 추정) |
|---|---|---|---|---|---|
| 1 | A Distributed Competitive and Collaborative Coordination for Multirobot Systems | Mei Liu, Yutong Li, Yingqi Chen, Yimeng Qi, Long Jin | IEEE Transactions on Mobile Computing, 2024년 12월(23권 12호, 11436--11448) | 10.1109/TMC.2024.3397242 | 다중 로봇 조율을 다루는 TMC 논문으로 보임. 질문 1과 TMC 인용 후보 |
| 2 | Divide and Conquer: Advancing Large-Scale Multi-Agent Pathfinding With Hierarchical Reinforcement Learning | Bing Li, Kaixin Chen, Zhaoyi Song, Rongqing Zhang, Xiang Cheng | IEEE Transactions on Mobile Computing, 2026년 1월(25권 1호, 102--116) | 10.1109/TMC.2025.3592410 | 계층적 강화학습으로 대규모 MAPF를 다루는 TMC 논문으로 보임. 질문 1, 2와 TMC 인용 후보 |

## 다중 에이전트 경로 탐색(MAPF) 기준 논문

| # | 제목 | 저자 | venue, 연도(권호, 쪽) | 식별자 | 요청 사유(제목 기반 추정) |
|---|---|---|---|---|---|
| 3 | Priority Inheritance with Backtracking for Iterative Multi-Agent Path Finding | Keisuke Okumura, Manao Machida, Xavier Défago, Yasumasa Tamura | Artificial Intelligence, 2022년 9월(310권, 논문 번호 103752) | DOI 10.1016/j.artint.2022.103752 | LaCAM의 후속 생성기로 쓰이는 PIBT의 원천 알고리즘. 좁은 복도 처리와 비교 |
| 4 | Robust Multi-Agent Path Finding and Executing | Dor Atzmon, Roni Stern, Ariel Felner, Glenn Wagner, Roman Barták, Neng-Fa Zhou | Journal of Artificial Intelligence Research, 2020(67권, 549--579) | DOI 10.1613/jair.1.11734 (arXiv 번호는 확인하지 못함) | 실행 지연이 있을 때 충돌을 막는 k-robust MAPF. 패킷 지연과의 관련성 검토용 |
| 5 | Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks | Roni Stern, Nathan Sturtevant, Ariel Felner, Sven Koenig, Hang Ma, Thayne Walker, Jiaoyang Li, Dor Atzmon, Liron Cohen, T. K. Satish Kumar, Roman Barták, Eli Boyarski | Proceedings of the International Symposium on Combinatorial Search (SoCS), 2019(10권 1호, 151--158) | DOI 10.1609/socs.v10i1.18510, arXiv:1906.08291 | MAPF 문제 정의, 충돌 유형, 벤치마크의 표준 정의 논문 |

## 평가 규모와 통신 관련 TMC 논문 (참고)

| # | 제목 | 저자 | venue, 연도(권호, 쪽) | DOI | 요청 사유(제목 기반 추정) |
|---|---|---|---|---|---|
| 6 | Reshaping Edge-Assisted Visual SLAM by Embracing On-Chip Intelligence | Danyang Li, Yishujie Zhao, Jingao Xu, Shengkai Zhang, Longfei Shangguan, Qiang Ma, Xuan Ding, Zheng Yang | IEEE Transactions on Mobile Computing, 2024년 12월(23권 12호, 12983--12997) | 10.1109/TMC.2024.3424452 | 에지 보조 시각 SLAM 계열 TMC 논문. 평가 규모 비교용 |
| 7 | Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing | Qi Xie, Xiaobo Zhou, Tianyu Hong, Wenkai Hu, Wenyu Qu, Tie Qiu | IEEE Transactions on Mobile Computing, 2025년 4월(24권 4호, 2551--2563) | 10.1109/TMC.2024.3496856 | 계획과 연결된 특징 공유로 통신 효율을 다루는 논문으로 보임. 질문 3 |
| 8 | PARE-MARL: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms | Jie Huang, Qiuming Ai, Yusha Liu, Zheng Peng, Jun-Hong Cui | IEEE Transactions on Mobile Computing, Crossref 기록 2026년 12월(25권 12호, 24563--24580) | 10.1109/TMC.2026.3736583 | 수중 로봇 군집 통신 토폴로지 MARL. 참고 규모 확인용. **주의**: Crossref의 호 날짜가 오늘(2026-11-18)보다 뒤이며 사전 게시 호인지 확인하지 못했다. DOI 페이지에서 직접 확인이 필요하다 |

## 이미 있지만 다시 만들어야 하는 것 (원문 재추출 요청)

`archive/papers`의 PDF는 게재본으로 교체되었는데 `thesis/raw`의 같은 이름 텍스트가 arXiv v1 시절에 추출된 것이다. 아래 3편은 PDF 기준으로 카드를 다시 검증했으나, `thesis/raw` 텍스트 자체는 오래된 상태다. `archive/scripts/sync_all.py`는 전체를 건드리므로 쓰지 않고, 이 3편만 다시 추출하는 방법을 사용자가 정해 주셔야 한다.

| 논문 | PDF 수정 시각 | raw 수정 시각 |
|---|---|---|
| Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth (Sun 2024) | 11-14 20:25 | 11-07 |
| QMNet: Importance-Aware Message Exchange for Decentralized Multi-Agent Reinforcement Learning (Huang 2024) | 11-14 20:25 | 11-10 |
| MARVEL: Multi-Agent Reinforcement Learning for Constrained Field-of-View Multi-Robot Exploration in Large-Scale Environments (Chiun 2025) | 11-14 20:26 | 11-07 |
