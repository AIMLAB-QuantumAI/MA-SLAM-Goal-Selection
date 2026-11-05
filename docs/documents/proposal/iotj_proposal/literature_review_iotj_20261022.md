---
title: "IoT-J 문헌 조사 및 검증 서지 목록"
date: 2026-10-22
tags:
  - ma-slam
  - literature-review
  - journal/iotj
---


# 문헌 조사 및 검증 서지 목록

## 조사 범위와 선정 규칙

이번 조사는 2026-10-22의 집중 범위 조사다. 체계적 문헌고찰이나 모든 DB의 전수 검색을 뜻하지 않는다. 중앙 `C:/AIMLAB/archive/papers`와 `find_paper.py` 색인을 먼저 검색했고, 웹 검색 후 저널 공식 페이지·arXiv·저자 연구실·대학 저장소의 1차 자료로 확인했다. IEEE Xplore·Google Scholar·Semantic Scholar 전체를 직접 검색했다고 주장하지 않는다.

최근 문헌은 2021–2026년을 우선한다. 제한 통신 탐사, 부분 고장, 데이터 전달, 목표 배정, 비용 있는 동기화와 직접 관련된 문헌을 선정했다. 기존 아이디어와 중복되는지를 확인하기 위해 P01(2005), P02(2019 프리프린트/2020 최종 서지), P12(2017 학위논문)를 예외로 포함했다. P12는 관련 장만 검토했다.

확보한 원문은 12편이다. 11편은 기존 중앙 원문을 SHA-256이 같은 사본으로 수집했고, P11 1편을 공개 기관 저장소에서 새로 내려받았다. 전문 텍스트 검토 11편, 부분 장 검토 1편이며 추가 M01 1편은 서지정보만 확인했다. 미검토 M01의 초록을 결과 근거로 사용하지 않는다.

파일명은 기존 중앙 원문의 제목 기반 이름을 유지하고, 새 P11도 제목 기반으로 저장했다. 논문별 PDF·쪽수·크기·해시·원출처·분석 노트는 [[projects/MA-SLAM-Goal-Selection/archive/papers/literature_manifest_20261022.json|수집 대장]]에서 확인한다. 전역 색인 및 sync_all.py는 신규 저장 위치 제한 때문에 수정·실행하지 않았다.

## 사용한 검색 표현과 출처

로컬 검색: `multi robot exploration communication failure`. 웹 탐색 표현은 `multi-robot exploration communication`, `Internet of Things Journal multi-robot`, `PRoID IR2 exploration`, `CARE Cooperative Autonomy`, `R-FAC Resilient Value Function`, `Coordinated Multi-Robot Exploration 2005` 및 DOI/제목 기반 확인이다. 관련성이 없는 검색 결과는 제외했다. 영어 중심이며 비영어 자료, 모든 최신 최종 판본, 2026년 후속작 전체를 포괄하지 않는다.

## 논문별 서지정보와 원문

연도는 프리프린트 최초 등록일·검토 판본일·최종 게재연도를 구분한다. 아래 원문 분석은 연구자의 보고 내용을 요약한 것이며 실험을 재현한 결과가 아니다.

### P01. Coordinated Multi-Robot Exploration

- 저자: Wolfram Burgard, Mark Moors, Cyrill Stachniss, Frank Schneider

- 연도: 2005

- 출처: IEEE Transactions on Robotics, 21(3); content inspected in author manuscript

- 서지 확인: [1차 출처](https://www.ipb.uni-bonn.de/people/cyrill-stachniss/index.html)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/Coordinated Multi-Robot Exploration.pdf|PDF]], 12쪽, 760,800 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P01_Coordinated_Multi-Robot_Exploration|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P02. CARE: Cooperative Autonomy for Resilience and Efficiency of Robot Teams for Complete Coverage of Unknown Environments under Robot Failures

- 저자: Junnan Song, Shalabh Gupta

- 연도: 2019 preprint; 2020 final-publication metadata

- 출처: arXiv:1905.12191v1; Autonomous Robots 44:647–671 (author metadata only)

- 서지 확인: [1차 출처](https://linkslab.engr.uconn.edu/wp-content/uploads/sites/246/2020/09/CARE_Presentation.pdf)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/CARE - Cooperative Autonomy for Resilience and Efficiency of Robot Teams for Complete Coverage of Unknown Environments under Robot Failures.pdf|PDF]], 21쪽, 9,313,395 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P02_CARE_Cooperative_Autonomy|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P03. R-FAC: Resilient Value Function Factorization for Multirobot Efficient Search With Individual Failure Probabilities

- 저자: Hongliang Guo, Qi Kang, Wei-Yun Yau, Chee-Meng Chew, Daniela Rus

- 연도: 2025

- 출처: IEEE Transactions on Robotics 41:3385–3401; DOI 10.1109/TRO.2025.3567478

- 서지 확인: [1차 출처](https://oar.a-star.edu.sg/storage/o/ozwd2yo250/guoh-r-fac-preprint.pdf)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/R-FAC - Resilient Value Function Factorization for Multirobot Efficient Search With Individual Failure Probabilities.pdf|PDF]], 17쪽, 4,332,022 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P03_R-FAC_V2DN|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P04. ACHORD: Communication-Aware Multi-Robot Coordination with Intermittent Connectivity

- 저자: Maira Saboia, Lillian Clark, Vivek Thangavelu, Jeffrey A. Edlund, Kyohei Otsu, Gustavo J. Correa, Vivek Shankar Varadharajan, Angel Santamaria-Navarro, Thomas Touma, Amanda Bouman, Hovhannes Melikyan, Torkom Pailevanian, Sung-Kyun Kim, Avak Archanian, Tiago Stegun Vaquero, Giovanni Beltrame, Nils Napp, Gustavo Pessin, Ali-akbar Agha-mohammadi

- 연도: 2022

- 출처: arXiv:2206.02245v1; final venue unconfirmed

- 서지 확인: [1차 출처](https://arxiv.org/abs/2206.02245)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/ACHORD - Communication-Aware Multi-Robot Coordination with Intermittent Connectivity.pdf|PDF]], 8쪽, 1,474,973 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P04_ACHORD|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P05. IR2: Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity

- 저자: Derek Ming Siang Tan, Yixiao Ma, Jingsong Liang, Yi Cheng Chng, Yuhong Cao, Guillaume Sartoretti

- 연도: 2024; inspected v3 dated 2025-10-21

- 출처: arXiv:2409.04730v3; final venue unconfirmed

- 서지 확인: [1차 출처](https://arxiv.org/pdf/2409.04730.pdf)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/IR2 - Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity.pdf|PDF]], 8쪽, 8,768,750 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P05_IR2|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P06. PRoID: Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying

- 저자: Seungchan Kim, Seungjae Baek, Micah Corah, Graeme Best, Brady Moon, Sebastian Scherer

- 연도: 2026

- 출처: arXiv:2604.10433v1; final venue unconfirmed

- 서지 확인: [1차 출처](https://arxiv.org/abs/2604.10433)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/PRoID - Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying.pdf|PDF]], 9쪽, 2,317,776 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P06_PRoID|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P07. WiSER-X: Wireless Signals-based Efficient Decentralized Multi-Robot Exploration without Explicit Information Exchange

- 저자: Ninad Jadhav, Meghna Behari, Robert J. Wood, Stephanie Gil

- 연도: 2024; inspected v2 dated 2025-12-04

- 출처: arXiv:2412.19876v2; final venue unconfirmed

- 서지 확인: [1차 출처](https://arxiv.org/pdf/2412.19876.pdf)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/WiSER-X - Wireless Signals-based Efficient Decentralized Multi-Robot Exploration without Explicit Information Exchange.pdf|PDF]], 9쪽, 3,664,708 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P07_WiSER-X|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P08. C2-Explorer: Contiguity-Driven Task Allocation with Connectivity-Aware Task Representation for Decentralized Multi-UAV Exploration

- 저자: Xinlu Yan, Mingjie Zhang, Yuhao Fang, Yanke Sun, Jun Ma, Youmin Gong, Boyu Zhou, Jie Mei

- 연도: 2026

- 출처: arXiv:2603.07699v1; final venue unconfirmed

- 서지 확인: [1차 출처](https://arxiv.org/pdf/2603.07699.pdf)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/C2-Explorer - Contiguity-Driven Task Allocation with Connectivity-Aware Task Representation for Decentralized Multi-UAV Exploration.pdf|PDF]], 9쪽, 5,513,854 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P08_C2-Explorer|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P09. Graph Neural Network-based Multi-agent Reinforcement Learning for Resilient Distributed Coordination of Multi-Robot Systems

- 저자: Anthony Goeckner, Yueyuan Sui, Nicolas Martinet, Xinliang Li, Qi Zhu

- 연도: 2024

- 출처: arXiv:2403.13093v1; final venue unconfirmed

- 서지 확인: [1차 출처](https://arxiv.org/abs/2403.13093)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/Graph Neural Network-based Multi-agent Reinforcement Learning for Resilient Distributed Coordination of Multi-Robot Systems.pdf|PDF]], 8쪽, 1,149,172 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P09_MAGEC|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P10. Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions

- 저자: Aaron Hao Tan, Federico Pizarro Bejarano, Yuhan Zhu, Richard Ren, Goldie Nejat

- 연도: 2023

- 출처: IEEE Robotics and Automation Letters 8(1):272–279; DOI 10.1109/LRA.2022.3224667

- 서지 확인: [1차 출처](https://arxiv.org/pdf/2110.02181.pdf)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/Deep Reinforcement Learning for Decentralized Multi-Robot Exploration With Macro Actions.pdf|PDF]], 8쪽, 1,687,517 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P10_MADE-Net|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P11. Scalable Bi-Level Reinforcement Learning for Multirobot Coverage Path Planning in Unseen Environments With Obstacles

- 저자: Changsheng Qu, Gangyan Xu, Pengfu Wan

- 연도: 2026

- 출처: IEEE Internet of Things Journal 13(17):39641–39655; DOI 10.1109/JIOT.2026.3708006

- 서지 확인: [1차 출처](https://ira.lib.polyu.edu.hk/handle/10397/121084)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/Scalable Bi-Level Reinforcement Learning for Multirobot Coverage Path Planning in Unseen Environments With Obstacles.pdf|PDF]], 15쪽, 6,056,598 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P11_BiRL_IoTJ|논문별 분석]]

- 검토 범위: PDF 전문 텍스트; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

### P12. Exogenous Fault Detection And Recovery Solutions in Swarm Robotics

- 저자: Adil Khadidos

- 연도: 2017

- 출처: University of Southampton, PhD thesis; selected chapters reviewed

- 서지 확인: [1차 출처](https://eprints.soton.ac.uk/422425/1/Final_submission_Thesis_2017.pdf)

- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/Exogenous Fault Detection And Recovery Solutions in Swarm Robotics.pdf|PDF]], 204쪽, 25,956,854 bytes; [[projects/MA-SLAM-Goal-Selection/thesis/P12_Khadidos_Failed_Robot_Relays|논문별 분석]]

- 검토 범위: 관련 장 한정; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다.

## 접근 제한 및 서지정보만 확인한 문헌

M01. Kai Dong, Sergiy A. Vorobyov, Hao Yu, Tarik Taleb, “Beamforming Design for Integrated Sensing, Over-the-Air Computation, and Communication in Internet of Robotic Things,” IEEE Internet of Things Journal, 11(20), 32478–32489, 2024. DOI: 10.1109/JIOT.2024.3433390. [기관 서지정보](https://oulurepo.oulu.fi/handle/10024/51591). 공개 페이지는 확인했지만 직접 수집 요청이 HTTP 403으로 실패했다. 접근 제한 원인이 유료 장벽인지 서버 정책인지는 미확인이다. 원문 결과·알고리즘은 미검토이며 PDF 수집 수에 포함하지 않는다.

## 연구 포지셔닝과 읽기 순서

최소 경로는 P06 PRoID-Safe → P05 IR2 → P12 학위논문 8장 → P11 BiRL이다. 먼저 가장 가까운 relay·재접속·고장 노드 재활용·IoT-J 계층 탐사와 겹치는 범위를 제거한다. 이어 P02 CARE와 P03 R-FAC로 고장·재배정 기준선을 설계하고, P04 ACHORD로 실제 전송 큐·지연·배치 비용의 수준을 확인한다. P07·P08·P09·P10은 무선 관측·임시 host·통신 교란·학습형 탐사 대안을 비교하는 데 쓴다. P01은 frontier 효용과 중복 억제의 기본 계보다.

“실패를 다룬다”, “연결 성분 안에서 지도를 공유한다”, “정지 relay를 쓴다”, “목표 선택에 RL을 쓴다”는 단독 기여가 되기 어렵다. 새 주장에는 같은 정보와 비용에서 작업 중복 감소·전달 완료·회수 지연을 함께 검증하는 근거가 필요하다. 수집한 문헌에서 직접 확인하지 못한 기능을 그 분야 전체에 존재하지 않는다고 단정하지 않는다.
