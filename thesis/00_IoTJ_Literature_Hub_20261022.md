---
title: "MA-SLAM IoT-J 문헌 허브"
date: 2026-10-22
tags:
  - ma-slam
  - moc
  - journal/iotj
---


# MA-SLAM IoT-J 문헌 허브

이 폴더는 `C:/AIMLAB` Obsidian 볼트 안에 직접 저장되어 있다. 별도 볼트·심볼릭 링크·외부 폴더 등록은 필요하지 않다. 루트 `.obsidian/app.json`의 제외 목록에는 새 thesis 및 archive/papers, docs/documents 경로가 없다. 원문과 요약을 위키링크로 연결했다.

[[projects/MA-SLAM-Goal-Selection/docs/documents/handoff/SESSION_CONTEXT_IOTJ_20261022|향후 세션 진입 문서]] · [[projects/MA-SLAM-Goal-Selection/docs/documents/iotj_proposal/research_proposal_iotj_20261022|연구 제안서]] · [[projects/MA-SLAM-Goal-Selection/docs/documents/iotj_proposal/literature_review_iotj_20261022|검증 서지 및 검색 범위]]

## 논문 목록

- [[projects/MA-SLAM-Goal-Selection/thesis/P01_Coordinated_Multi-Robot_Exploration|P01 Coordinated Multi-Robot Exploration]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P02_CARE_Cooperative_Autonomy|P02 CARE - Cooperative Autonomy for Resilience and Efficiency of Robot Teams for Complete Coverage of Unknown Environments under Robot Failures]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P03_R-FAC_V2DN|P03 R-FAC - Resilient Value Function Factorization for Multirobot Efficient Search With Individual Failure Probabilities]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P04_ACHORD|P04 ACHORD - Communication-Aware Multi-Robot Coordination with Intermittent Connectivity]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P05_IR2|P05 IR2 - Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P06_PRoID|P06 PRoID - Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P07_WiSER-X|P07 WiSER-X - Wireless Signals-based Efficient Decentralized Multi-Robot Exploration without Explicit Information Exchange]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P08_C2-Explorer|P08 C2-Explorer - Contiguity-Driven Task Allocation with Connectivity-Aware Task Representation for Decentralized Multi-UAV Exploration]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P09_MAGEC|P09 Graph Neural Network-based Multi-agent Reinforcement Learning for Resilient Distributed Coordination of Multi-Robot Systems]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P10_MADE-Net|P10 Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P11_BiRL_IoTJ|P11 Scalable Bi-Level Reinforcement Learning for Multirobot Coverage Path Planning in Unseen Environments With Obstacles]]

- [[projects/MA-SLAM-Goal-Selection/thesis/P12_Khadidos_Failed_Robot_Relays|P12 Exogenous Fault Detection And Recovery Solutions in Swarm Robotics]]

## Dataview 자동 목록

Dataview가 켜진 기존 볼트에서 이 폴더의 paper_id가 있는 노트를 자동 집계한다. 실제 Obsidian 화면 렌더링은 이번 작업에서 확인하지 않았다.

```dataview
TABLE paper_id AS ID, status AS 검토상태, date AS 작성일
FROM "projects/MA-SLAM-Goal-Selection/thesis"
WHERE paper_id
SORT paper_id ASC
```

## 참조 가능성과 세션 자동 주입의 구분

파일은 다음 세션에서도 보관·검색·링크 참조할 수 있다. 그러나 모든 LLM 채팅에 자동으로 이 내용을 주입하는 설정은 만들지 않았다. 기존 루트 AGENTS.md나 앱·볼트 설정 변경은 이번 지정 산출물 범위에 포함하지 않는다. 새 세션에서 위 진입 문서를 지정하면 최신 근거와 미확인 사항을 함께 읽을 수 있다. Dataview 자동 집계와 LLM 자동 문맥 로딩은 서로 다른 기능이다.
