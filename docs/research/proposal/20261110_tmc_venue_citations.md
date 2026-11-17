---
title: "IEEE TMC 게재 확인 논문 확보 결과와 Introduction 인용 후보"
date: 2026-11-10
tags:
  - TMC
  - venue-alignment
  - references
  - bibtex
---

# IEEE TMC 게재 확인 논문 확보 결과와 Introduction 인용 후보

TASK-177이 지목한 공백, 곧 `docs/reference/` 36개 노트 가운데 venue가 IEEE Transactions on Mobile Computing으로 확인되는 논문이 하나도 없다는 문제를 해소하기 위한 조사 결과다. 연구실 논문 작성 규칙 6.6절(타겟 venue 최근 1년에서 3년 내 논문 3편에서 5편을 Introduction 초반에 인용)과 6.1절(arXiv 선공개본과 정식 출판본이 모두 있으면 예외 없이 정식 출판본을 인용)을 충족시키는 것이 목적이다.

**결론 요약**

| 항목 | 결과 |
|---|---|
| TMC 게재가 확인된 관련 논문 | 13편. 전부 권, 호, 페이지, 게재 월, DOI를 API 응답에서 확인했다 |
| PDF 확보 완료 | 6편(이번 작업에서 신규 5편, 기존 보유 1편) |
| 메타데이터만 확보 | 7편. 전부 페이월 또는 봇 차단 |
| Sun 2024의 TMC 게재 여부 | **게재 확인됨.** TMC 23권 12호 15080에서 15097쪽, 2024년 12월 |
| Introduction 인용 후보 3편 이상 확보 | **확보함.** 1순위 5편에 예비 3편 |

6.6절 요건은 충족 가능하다. 아래 1순위 5편이 모두 2024년 5월에서 2026년 9월 사이 TMC 게재본이다.

## 1. 조사 방법과 범위

| 단계 | 내용 |
|---|---|
| venue 식별 | OpenAlex 소스 조회로 TMC를 확정했다. `S69141925`, ISSN `1536-1233`, `1558-0660`, `2161-9875` |
| 1차 검색 | Crossref `works`에 `filter=issn:1536-1233,from-pub-date:2023-01-01,type:journal-article`를 걸고 주제어 26종을 질의했다. 2023년 이후 TMC 저널 논문 437편을 중복 제거해 수집했다 |
| 2차 교차 검색 | OpenAlex `works`에 `primary_location.source.id:S69141925` 필터와 주제 검색어 4종을 적용했다. Crossref가 놓친 3편을 추가로 찾았다 |
| venue 재검증 | 필터만 믿지 않고 각 항목의 `container-title`에 "Mobile Computing"이 있는지 코드로 다시 확인했다. 최종 13편은 DOI 단건 조회로 권, 호, 페이지, 게재 월, 저자 전체를 재확인했다 |
| OA 판정 | Unpaywall과 Semantic Scholar로 공개 경로를 조회했다 |
| 접근 일자 | 2026-11-10 |

검색 주제는 과제가 지정한 네 가지다. 대역폭 및 통신 제약 하 다중 에이전트 강화학습 통신, 다중 로봇 협력 탐색 및 커버리지와 그 통신 오버헤드, 간헐적 연결성 하 분산 조율, 모바일 로봇 및 에지의 분산 SLAM 또는 지도 공유다.

**검색 범위에서 확인한 공백 하나.** 437편을 훑는 동안 지상 다중 로봇의 협력 탐색 또는 능동 SLAM을 정면으로 다룬 TMC 논문은 나오지 않았다. TMC의 다중 에이전트 논문은 무인기, 수중 운동체, 차량 협력 인지, 크라우드센싱 쪽에 몰려 있다. 지상 로봇 쪽은 분산 협력 지도 작성(Hermes)과 에지 보조 SLAM이 있고, 탐색 목표 선택 자체를 다루는 논문은 이 범위에서 찾지 못했다. 이것은 TASK-177이 좁힌 Research Gap을 보강하는 근거이면서, 동시에 우리 주제가 TMC에서 완전히 새로운 축이라는 뜻이므로 Introduction에서 venue 정합성을 통신 제약과 지도 공유 쪽으로 걸어야 한다는 뜻이기도 하다. "찾지 못했다"는 것과 "없다"는 것은 다르므로 단정하지 않는다.

## 2. 확보 완료 목록

`archive/papers/` 기준 상대경로다. 색인 재구축은 하지 않았다(3절 참고).

### 2.1 Sun et al. 2024, DSMS

- 파일: `archive/papers/Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth.pdf` (0.86 MB, 11쪽)
- **확보한 파일은 선공개본이다.** arXiv:2306.10134v1, 2023-06-16. 이번 작업에서 새로 받은 것이 아니라 기존 보유본이다
- 게재본 서지: IEEE Transactions on Mobile Computing, 23권 12호, 15080에서 15097쪽, 2024년 12월, DOI 10.1109/TMC.2024.3452986
- 저자: Qingshuang Sun, Denis Steckelmacher, Yuan Yao, Ann Nowé, Raphaël Avalos
- 선공개본 11쪽, 게재본 18쪽(15080에서 15097)으로 분량이 다르다. 수치와 표를 인용할 때는 게재본을 다시 확인해야 한다
- 관련성: 대역폭 상한 아래에서 에이전트별 메시지 크기를 학습으로 배분하는 연구다. 우리 연구가 전송 계층 제약 아래 어떤 목표 정보를 보낼지 고르는 문제와 같은 계열이며, TMC가 이 주제를 받아들인 직접적 선례다

### 2.2 Huang and Zhou 2024, QMNet

- 파일: `archive/papers/QMNet Importance-Aware Message Exchange for Decentralized Multi-Agent Reinforcement Learning.pdf` (1.17 MB, 14쪽)
- **확보한 파일은 선공개본이다.** arXiv:2307.09051
- 게재본 서지: IEEE Transactions on Mobile Computing, 23권 5호, 4739에서 4751쪽, 2024년 5월, DOI 10.1109/TMC.2023.3296726
- 저자: Xiufeng Huang, Sheng Zhou
- 관련성: 무선 자원 제약 아래 메시지 중요도를 재서 스케줄링하는 질의 메시지 구조를 제안한다. 메시지의 가치가 보내는 쪽만이 아니라 받는 쪽의 필요에 달려 있다고 본 점이 우리의 목표 선택 통신 설계와 직접 맞닿는다

### 2.3 Zhang et al. 2025, 저지연 에지 SLAM

- 파일: `archive/papers/Orchestrating Joint Offloading and Scheduling for Low-Latency Edge SLAM.pdf` (7.0 MB, 16쪽)
- **확보한 파일은 선공개본이다.** arXiv:2502.16495v2
- 게재본 서지: IEEE Transactions on Mobile Computing, 24권 8호, 6901에서 6917쪽, 2025년 8월, DOI 10.1109/TMC.2025.3547256
- 저자: Yao Zhang, Yuyi Mao, Hui Wang, Zhiwen Yu, Song Guo, Jun Zhang, Liang Wang, Bin Guo
- 관련성: 입력 과정이 확률적으로 변하는 조건에서 에지 보조 SLAM의 오프로딩과 스케줄링을 함께 정한다. 우리가 tick 단위 전송 지연과 재전송을 다루는 것과 같은 계열의 시스템 수준 지연 문제이며, TMC가 SLAM을 모바일 컴퓨팅 문제로 다루는 선례다

### 2.4 Zha et al. 2026, 희소 정보 확산 협력 인지

- 파일: `archive/papers/Breaking the Communication-Accuracy Trade-off A Sparsified Information Diffusion Framework for Multi-Agent Collaborative Perception.pdf` (9.38 MB, 16쪽)
- **확보한 파일은 선공개본이다.** arXiv:2605.00946v1, 라이선스 cc-by-nc-nd
- 게재본 서지: IEEE Transactions on Mobile Computing, 25권 9호, 14834에서 14848쪽, 2026년 9월, DOI 10.1109/TMC.2026.3689715
- 저자: Jirong Zha, Chenyu Zhao, Nan Zhou, Zhenyu Liu, Tao Sun, Bin Zhang, Xiaochun Zhang, Xinlei Chen
- 관련성: 사건 기반 통신에서 추정 정확도와 통신 비용 사이의 교환 관계를 다룬다. 통신을 줄이면 정확도가 깎인다는 교환 관계를 정면으로 측정한 최신 TMC 사례이므로, 우리가 통신 절감과 탐색 성능을 같이 보고해야 하는 이유의 근거로 쓸 수 있다

### 2.5 Wang et al. 2026, Aerial Shepherds

- 파일: `archive/papers/Aerial Shepherds Enabling Hierarchical Localization in Heterogeneous MAV Swarms.pdf` (9.99 MB, 18쪽)
- **확보한 파일은 선공개본이다.** arXiv:2506.08408. 다만 1쪽 머리글이 이미 `IEEE TRANSACTIONS ON MOBILE COMPUTING`으로 조판된 수락본 계열이다. Unpaywall 판정은 `submittedVersion`이다
- 게재본 서지: IEEE Transactions on Mobile Computing, 25권 3호, 3150에서 3167쪽, 2026년 3월, DOI 10.1109/TMC.2025.3616380
- 저자: Haoyang Wang, Jingao Xu, Chenyu Zhao, Yuhan Cheng, Xuecheng Chen, Chaopeng Hong, Xiao-Ping Zhang, Yunhao Liu, Xinlei Chen
- 저자 수 주의: 게재본 9명과 받은 PDF 1쪽의 저자 9명이 일치한다. arXiv API 응답만 8명으로 나오므로 API 값을 그대로 쓰면 Xinlei Chen이 빠진다. 인용 시 게재본 저자 목록을 쓴다
- 관련성: 성능이 다른 기체가 섞인 군집에서 상위 기체를 이동 측위 기준점으로 바꿔 하위 기체를 측위한다. 이질적 로봇 군집의 역할 분담과 측위 정보 공유를 TMC가 다룬 사례다

### 2.6 Nguyen et al. 2024, 분산 조율 데이터 수집

- 파일: `archive/papers/Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments.pdf` (4.25 MB, 17쪽)
- **확보한 파일은 저자 수락 원고다.** 토리노 대학교 기관 리포지토리 AperTO 및 IRIS 공개본으로, 1쪽에 "This is the author's manuscript"가 명기돼 있다. 출판사 최종본이 아니다. 출처 `https://hdl.handle.net/2318/2077259`
- 게재본 서지: IEEE Transactions on Mobile Computing, 23권 12호, 13963에서 13978쪽, 2024년 12월, DOI 10.1109/TMC.2024.3437360
- 저자: Nhat Nguyen, Duong Nguyen, Junae Kim, Gianluca Rizzo, Hung Nguyen
- 관련성: 동적 환경에서 탐색과 활용의 균형을 적응적으로 바꾸는 분산 몬테카를로 트리 탐색으로 다중 로봇의 능동 인지와 데이터 수집을 조율한다. 중앙 조율 없이 각자 행동을 최적화하면서 조율을 달성한다는 설정이 우리의 분산 목표 선택과 같은 문제 구조다

## 3. 색인 반영 상태

다섯 편 모두 `archive/papers/`에 파일로 들어가 있으나 **공용 색인에는 반영하지 않았다.** 다운로드 스크립트를 `--no-sync`로 실행했고 `archive/scripts/sync_all.py`도 실행하지 않았다. 과제 지시대로 통합 시점은 조정자가 관리한다.

파일 수준에서 확인한 상태는 다음과 같다. `papers_index.json`과 `INDEX.md`는 이번 작업 전 시각(14:12)에서 변하지 않았다. 다만 `_AIM_Lab_download_manifest.json`은 다운로드 스크립트가 수집 이력을 기록하면서 **갱신되었다**(14:50). `--no-sync`는 색인 재구축만 건너뛰고 manifest 등록은 막지 않는다. `archive/papers/`는 루트 `.gitignore` 186행으로 git 추적에서 제외돼 있어 이 변경들은 git 상태에 나타나지 않는다. 색인 반영이 필요한 시점에 `python archive/scripts/sync_all.py`를 돌리면 `papers_index.json`, `thesis_brain_index.json`, `thesis/raw/` 추출본, `thesis/List/` 노트가 함께 갱신된다. 기존 스텁까지 같이 채워지는 범위 문제가 있으므로 신규분만 처리할지는 그때 판단해야 한다.

**불법 미러 사용 없음.** 다운로드 스크립트의 파이프라인 4단계가 sci-hub 미러 풀을 쓰도록 되어 있어, 해당 경로가 DOI 인자에서만 발동하는 것을 코드로 확인한 뒤(`try_scihub_download`가 `doi` 변수에 걸려 있음) arXiv ID와 직접 URL만 넘겨 호출했다. 페이월 논문에는 다운로드를 아예 시도하지 않았다. 미러 산출물은 생성되지 않았다.

## 4. 메타데이터만 확보 목록

기관 접근으로 직접 받을 수 있도록 그대로 복사해 쓸 수 있는 형태로 적었다. 7편 전부 TMC 게재가 확인된 논문이다.

### 4.1 Effective Multi-Agent Communication Under Limited Bandwidth

```
제목   : Effective Multi-Agent Communication Under Limited Bandwidth
저자   : Lebin Yu, Qiexiang Wang, Yunbo Qiu, Jian Wang, Xudong Zhang, Zhu Han
게재지 : IEEE Transactions on Mobile Computing
권/호  : vol. 23, no. 7
페이지 : pp. 7771-7784
게재   : 2024년 7월
DOI    : 10.1109/TMC.2023.3339213
URL    : https://doi.org/10.1109/TMC.2023.3339213
접근   : 페이월(Unpaywall closed)
```

관련성: 메시지를 양자화하고 이산 엔트로피를 줄여 대역폭 상한 아래 통신을 효율화한다. 초록이 무인 차량과 로봇의 통신 자원 제약을 명시적 동기로 든다.

### 4.2 Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation

```
제목   : Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation
저자   : Rui Ge, Huanghuang Liang, Zheng Gong, Chuang Hu, Xiaobo Zhou, Dazhao Cheng
게재지 : IEEE Transactions on Mobile Computing
권/호  : vol. 24, no. 8
페이지 : pp. 7554-7567
게재   : 2025년 8월
DOI    : 10.1109/TMC.2025.3549367
URL    : https://doi.org/10.1109/TMC.2025.3549367
접근   : 페이월(Unpaywall closed)
```

관련성: **우리 연구와 가장 가까운 TMC 게재 논문이다.** 여러 로봇이 지역 지도를 에지 서버에 올릴 때 동시 업로드가 망 혼잡을 일으켜 핵심 정보 손실과 갱신 지연, 결국 지도 불일치로 이어진다는 문제를 Hermes 시스템으로 다룬다. 우리가 패킷 분할, 큐, ACK, 재전송이 동작하는 전송 계층 안에서 로봇별 믿음 지도를 병합하는 설정과 문제 인식이 거의 같다. **원문 확보 우선순위 1위다.**

### 4.3 Reshaping Edge-Assisted Visual SLAM by Embracing On-Chip Intelligence

```
제목   : Reshaping Edge-Assisted Visual SLAM by Embracing On-Chip Intelligence
저자   : Danyang Li, Yishujie Zhao, Jingao Xu, Shengkai Zhang, Longfei Shangguan, Qiang Ma, Xuan Ding, Zheng Yang
게재지 : IEEE Transactions on Mobile Computing
권/호  : vol. 23, no. 12
페이지 : pp. 12983-12997
게재   : 2024년 12월
DOI    : 10.1109/TMC.2024.3424452
URL    : https://doi.org/10.1109/TMC.2024.3424452
접근   : 페이월(Unpaywall closed)
```

관련성: 추적은 단말, 지도 최적화는 에지로 나누는 기존 분할 방식의 한계를 짚고 edgeSLAM2로 재설계한다. 자율 군집 점검과 탐색 구조를 응용으로 명시한다.

### 4.4 A Distributed Competitive and Collaborative Coordination for Multirobot Systems

```
제목   : A Distributed Competitive and Collaborative Coordination for Multirobot Systems
저자   : Mei Liu, Yutong Li, Yingqi Chen, Yimeng Qi, Long Jin
게재지 : IEEE Transactions on Mobile Computing
권/호  : vol. 23, no. 12
페이지 : pp. 11436-11448
게재   : 2024년 12월
DOI    : 10.1109/TMC.2024.3397242
URL    : https://doi.org/10.1109/TMC.2024.3397242
접근   : 페이월(Unpaywall closed)
```

관련성: 다중 로봇의 경쟁과 협력 조율을 k승자독식 개념과 분산 해법으로 모델링한다. 목표 경합을 다루는 우리 규칙 기반 조율의 비교 대상이 될 수 있다.

### 4.5 Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing

```
제목   : Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing
저자   : Qi Xie, Xiaobo Zhou, Tianyu Hong, Wenkai Hu, Wenyu Qu, Tie Qiu
게재지 : IEEE Transactions on Mobile Computing
권/호  : vol. 24, no. 4
페이지 : pp. 2551-2563
게재   : 2025년 4월
DOI    : 10.1109/TMC.2024.3496856
URL    : https://doi.org/10.1109/TMC.2024.3496856
접근   : 페이월(Unpaywall closed)
```

관련성: 검출 정확도를 높이는 것이 곧 더 안전한 계획은 아니라는 지적 아래, 계획에 실제로 도움이 되는 특징만 공유하는 Plan2comm을 제안한다. 통신 절감의 기준을 하위 과제 성능으로 잡는 논리가 우리의 목표 선택 기준 설계와 닮았다.

### 4.6 Divide and Conquer: Advancing Large-Scale Multi-Agent Pathfinding With Hierarchical Reinforcement Learning

```
제목   : Divide and Conquer: Advancing Large-Scale Multi-Agent Pathfinding With Hierarchical Reinforcement Learning
저자   : Bing Li, Kaixin Chen, Zhaoyi Song, Rongqing Zhang, Xiang Cheng
게재지 : IEEE Transactions on Mobile Computing
권/호  : vol. 25, no. 1
페이지 : pp. 102-116
게재   : 2026년 1월
DOI    : 10.1109/TMC.2025.3592410
URL    : https://doi.org/10.1109/TMC.2025.3592410
접근   : 페이월(Unpaywall closed)
```

관련성: 다중 로봇 경로 탐색을 완전 분산 강화학습으로 풀 때 규모가 커지면 표본 효율이 떨어진다는 문제를 계층적 강화학습으로 다룬다. 16대 규모의 학습 기반 조율을 주장할 때 규모 확장 쪽 비교 기준이 된다.

### 4.7 PARE-MARL: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in UUV Swarms

```
제목   : PARE-MARL: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for
         Communication Topology Optimization in UUV Swarms
저자   : Jie Huang, Qiuming Ai, Yusha Liu, Zheng Peng, Jun-Hong Cui
게재지 : IEEE Transactions on Mobile Computing
권/호  : vol. 25, no. 12
페이지 : pp. 24563-24580
게재   : 2026년 12월
DOI    : 10.1109/TMC.2026.3736583
URL    : https://doi.org/10.1109/TMC.2026.3736583
접근   : 페이월. 아래 주의 사항 참고
```

관련성: 통신 커버리지, 연결 강건성, 통신 측 에너지 균형 사이의 다목적 교환 관계를 파레토 관점으로 최적화한다. 4대에서 64대 규모 실험을 보고하므로 규모 확장 서술의 참고가 된다.

**OA 메타데이터 오류 주의.** Unpaywall과 Semantic Scholar는 둘 다 이 논문을 hybrid, CC-BY 공개로 보고한다. 그러나 IEEE Xplore 문서 페이지 자체의 메타데이터는 `openAccessFlag = "F"`, `isFreeDocument = false`이며 페이지에 공개 접근 표시가 없다. 즉 집계 서비스 쪽 정보가 틀렸고 실제로는 구독이 필요하다. 로그인은 시도하지 않았다. 기관 접근이 있으면 받을 수 있고, 뒤에 IEEE 쪽 표시가 공개로 바뀔 수도 있으니 재확인 가치는 있다.

## 5. Introduction 인용 후보

규칙 6.6절은 타겟 venue의 최근 1년에서 3년 내 논문 3편에서 5편을 Introduction 초반에 전략적으로 인용하라고 한다. 아래 5편은 모두 2024년 5월에서 2026년 9월 사이 TMC 게재본이므로 2026년 11월 기준 요건을 만족한다. 억지로 수를 채우지 않았고, 각 편이 실제로 근거가 되는 문장을 함께 적었다.

| 순위 | 논문 | 어느 문장의 근거로 쓸지 |
|---|---|---|
| 1 | Ge et al. 2025, Hermes (4.2절) | "여러 로봇이 지역 지도를 모아 하나의 지도로 합치는 과정은 통신 자원이 제한되면 핵심 정보 손실과 갱신 지연을 거쳐 지도 불일치로 이어진다"는 문제 제기 문장 |
| 2 | Sun et al. 2024, DSMS (2.1절) | "대역폭 상한 아래에서 어떤 에이전트에게 얼마만큼의 통신 자원을 줄지 학습으로 정하는 접근이 제시되었다"는 선행 흐름 문장 |
| 3 | Yu et al. 2024, Effective MAC (4.1절) | "메시지 자체를 양자화하거나 압축해 통신량을 줄이는 방향도 함께 연구되었다"는 대비 문장 |
| 4 | Huang and Zhou 2024, QMNet (2.2절) | "무엇을 언제 보낼지 중요도로 선별하는 스케줄링은 받는 쪽의 필요까지 고려해야 한다"는 설계 전제 문장 |
| 5 | Nguyen et al. 2024, 분산 조율 데이터 수집 (2.6절) | "중앙 조율자 없이 각 로봇이 스스로 행동을 정하면서도 팀 수준 조율을 달성하려는 분산 접근이 능동 인지에 적용되었다"는 문장 |

인용 배치는 6.4절을 따른다. 저자 이름을 주어로 삼지 않고 기술적 주장 뒤에 번호를 붙이며, 한 문장 말미에 묶어서 무더기로 인용하지 않는다.

**예비 후보 3편.** 위 다섯 편 중 원문 확보가 늦어지거나 서술 흐름이 바뀔 때 대체한다.

| 논문 | 쓸 자리 |
|---|---|
| Zhang et al. 2025, 저지연 에지 SLAM (2.3절) | SLAM을 지연 제약이 있는 모바일 컴퓨팅 문제로 다루는 흐름 |
| Zha et al. 2026, 희소 정보 확산 (2.4절) | 통신을 줄이면 정확도가 깎이는 교환 관계를 측정해야 한다는 근거 |
| Li et al. 2026, 계층적 MAPF (4.6절) | 완전 분산 학습의 규모 확장 한계 |

**venue 정합성 서술 시 주의.** 위 다섯 편은 통신 제약과 지도 공유 축의 선례이지 지상 다중 로봇 협력 탐색의 선례가 아니다. 1절에서 적은 대로 TMC에는 탐색 목표 선택을 정면으로 다룬 논문이 이 범위에서 보이지 않았다. Introduction은 "통신 제약 아래 다중 로봇의 정보 공유"를 TMC의 확립된 관심사로 걸고, 그 안에서 목표 선택 결정이 아직 다뤄지지 않은 자리임을 주장하는 순서로 쓰는 것이 안전하다.

## 6. BibTeX 초안

규칙 9.2절 저널 템플릿의 필드 구성과 순서(author, title, journal, volume, number, pages, month, year)를 따랐다. 6.3절대로 약어와 고유명사는 중괄호로 보호했다.

저널명은 6.2절이 "공식 이탤릭 약어"를 지정하므로 IEEE 공식 약어 `IEEE Trans. Mobile Comput.`을 썼다. 9.2절 예시는 전체 이름을 쓰고 있으므로, 팀이 전체 이름 표기를 택하면 `journal` 값을 `IEEE Transactions on Mobile Computing`으로 일괄 교체하면 된다. **둘 중 하나로 원고 전체를 통일해야 한다.**

9.2절 템플릿에 `doi` 필드가 없어 넣지 않았다. DOI는 2절과 4절 표에 전부 적어 두었다.

아래 13개 항목은 `maslam_ref.bib`에 그대로 붙일 수 있다. **이 작업에서는 `maslam_ref.bib`와 원고 `.tex`를 수정하지 않았다.** 또한 6.1절 본문 미인용 엔트리 제거 원칙에 따라, 실제로 `\cite`하는 항목만 골라 옮겨야 한다.

```bibtex
@article{ge2025streamlining,
  author  = {Ge, Rui and Liang, Huanghuang and Gong, Zheng and Hu, Chuang and Zhou, Xiaobo and Cheng, Dazhao},
  title   = {Streamlining Data Transfer in Collaborative {SLAM} Through Bandwidth-Aware Map Distillation},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {24},
  number  = {8},
  pages   = {7554--7567},
  month   = {August},
  year    = {2025}
}

@article{sun2024dynamic,
  author  = {Sun, Qingshuang and Steckelmacher, Denis and Yao, Yuan and Now{\'e}, Ann and Avalos, Rapha{\"e}l},
  title   = {Dynamic Size Message Scheduling for Multi-Agent Communication Under Limited Bandwidth},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {23},
  number  = {12},
  pages   = {15080--15097},
  month   = {December},
  year    = {2024}
}

@article{yu2024effective,
  author  = {Yu, Lebin and Wang, Qiexiang and Qiu, Yunbo and Wang, Jian and Zhang, Xudong and Han, Zhu},
  title   = {Effective Multi-Agent Communication Under Limited Bandwidth},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {23},
  number  = {7},
  pages   = {7771--7784},
  month   = {July},
  year    = {2024}
}

@article{huang2024qmnet,
  author  = {Huang, Xiufeng and Zhou, Sheng},
  title   = {{QMNet}: Importance-Aware Message Exchange for Decentralized Multi-Agent Reinforcement Learning},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {23},
  number  = {5},
  pages   = {4739--4751},
  month   = {May},
  year    = {2024}
}

@article{nguyen2024decentralized,
  author  = {Nguyen, Nhat and Nguyen, Duong and Kim, Junae and Rizzo, Gianluca and Nguyen, Hung},
  title   = {Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {23},
  number  = {12},
  pages   = {13963--13978},
  month   = {December},
  year    = {2024}
}

@article{zhang2025orchestrating,
  author  = {Zhang, Yao and Mao, Yuyi and Wang, Hui and Yu, Zhiwen and Guo, Song and Zhang, Jun and Wang, Liang and Guo, Bin},
  title   = {Orchestrating Joint Offloading and Scheduling for Low-Latency Edge {SLAM}},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {24},
  number  = {8},
  pages   = {6901--6917},
  month   = {August},
  year    = {2025}
}

@article{zha2026breaking,
  author  = {Zha, Jirong and Zhao, Chenyu and Zhou, Nan and Liu, Zhenyu and Sun, Tao and Zhang, Bin and Zhang, Xiaochun and Chen, Xinlei},
  title   = {Breaking the Communication-Accuracy Trade-Off: A Sparsified Information Diffusion Framework for Multi-Agent Collaborative Perception},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {25},
  number  = {9},
  pages   = {14834--14848},
  month   = {September},
  year    = {2026}
}

@article{li2026divide,
  author  = {Li, Bing and Chen, Kaixin and Song, Zhaoyi and Zhang, Rongqing and Cheng, Xiang},
  title   = {Divide and Conquer: Advancing Large-Scale Multi-Agent Pathfinding With Hierarchical Reinforcement Learning},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {25},
  number  = {1},
  pages   = {102--116},
  month   = {January},
  year    = {2026}
}

@article{li2024reshaping,
  author  = {Li, Danyang and Zhao, Yishujie and Xu, Jingao and Zhang, Shengkai and Shangguan, Longfei and Ma, Qiang and Ding, Xuan and Yang, Zheng},
  title   = {Reshaping Edge-Assisted Visual {SLAM} by Embracing On-Chip Intelligence},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {23},
  number  = {12},
  pages   = {12983--12997},
  month   = {December},
  year    = {2024}
}

@article{liu2024distributed,
  author  = {Liu, Mei and Li, Yutong and Chen, Yingqi and Qi, Yimeng and Jin, Long},
  title   = {A Distributed Competitive and Collaborative Coordination for Multirobot Systems},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {23},
  number  = {12},
  pages   = {11436--11448},
  month   = {December},
  year    = {2024}
}

@article{xie2025towards,
  author  = {Xie, Qi and Zhou, Xiaobo and Hong, Tianyu and Hu, Wenkai and Qu, Wenyu and Qiu, Tie},
  title   = {Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {24},
  number  = {4},
  pages   = {2551--2563},
  month   = {April},
  year    = {2025}
}

@article{wang2026aerial,
  author  = {Wang, Haoyang and Xu, Jingao and Zhao, Chenyu and Cheng, Yuhan and Chen, Xuecheng and Hong, Chaopeng and Zhang, Xiao-Ping and Liu, Yunhao and Chen, Xinlei},
  title   = {Aerial Shepherds: Enabling Hierarchical Localization in Heterogeneous {MAV} Swarms},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {25},
  number  = {3},
  pages   = {3150--3167},
  month   = {March},
  year    = {2026}
}

@article{huang2026pare,
  author  = {Huang, Jie and Ai, Qiuming and Liu, Yusha and Peng, Zheng and Cui, Jun-Hong},
  title   = {{PARE-MARL}: Pareto-Aware Evolutionary Multi-Agent Reinforcement Learning for Communication Topology Optimization in {UUV} Swarms},
  journal = {IEEE Transactions on Mobile Computing},
  volume  = {25},
  number  = {12},
  pages   = {24563--24580},
  month   = {December},
  year    = {2026}
}
```

## 7. Sun 2024 서지 정정

TASK-177은 Sun 2024의 venue를 "미확인"으로 두고 게재본 확보를 요청했다. 이번 조사로 **게재본 존재가 확인되었다.**

| 항목 | TASK-177 기록 | 이번 확인 결과 |
|---|---|---|
| TMC 게재 여부 | 미확인. 추출본이 arXiv:2306.10134v1 | **게재 확인.** Crossref DOI 단건 조회에서 `container-title`이 IEEE Transactions on Mobile Computing, `type`이 journal-article |
| 권, 호, 페이지 | 없음 | 23권 12호, 15080에서 15097쪽 |
| 게재 월 | 없음 | 2024년 12월(`published-print`) |
| DOI | 없음 | 10.1109/TMC.2024.3452986 |
| 보유 PDF | arXiv 선공개본 | 변동 없음. 선공개본이며 11쪽. 게재본은 18쪽 분량 |

따라서 규칙 6.1절에 따라 **인용은 게재본 서지로 하고, 보유 PDF는 선공개본임을 전제로 읽어야 한다.** 선공개본과 게재본의 분량 차이가 7쪽이므로 수치, 표 번호, 절 번호를 그대로 옮기면 안 된다.

정정을 다음 두 문서에 정오표 형식으로 덧붙였다. 기존 본문은 보존했다.

- `docs/research/log/TASK-177_tmc-related-work-positioning_20261110-143204+0900.md`
- `docs/reference/Sun_2024_Dynamic_Size_Message_Scheduling.md`

## 8. 남은 작업과 판단이 필요한 항목

1. **Hermes(4.2절) 원문 확보.** 우리 설정과 가장 가까운 TMC 논문이다. 기관 접근으로 받아 비교표에 넣을지 판단이 필요하다.
2. 4절 나머지 6편 가운데 Introduction과 Related Work에 실제로 쓸 것을 골라 기관 접근으로 확보.
3. 색인 반영 시점 결정(3절). `sync_all.py`는 조정자 판단으로 실행한다.
4. `maslam_ref.bib`에 6절 항목 이관. 저널명 표기를 약어와 전체 이름 중 어느 쪽으로 통일할지 먼저 정해야 한다.
5. 확보한 선공개본 5편의 `thesis/List/` 노트 작성 여부. 작성한다면 원문 사실관계는 게재본 기준으로 적어야 한다.

---

## 부록. 조정자 정정 (2026-11-10): 저널명 표기 규칙 확정

초안은 저널명을 약어(`IEEE Trans. Mobile Comput.`)로 적었다. 작업 기록이 지적한 규칙 충돌(§6.2 "공식 이탤릭 약어" 대 §9.2 템플릿 예시의 전체 이름)을 조정자가 다음 근거로 **전체 이름**으로 확정했다.

- `paper_writing_rules.md` §1.2의 우선순위 4번은 "최근 연구실 출판 논문의 관행"이다. 같은 폴더의 기존 출판용 `ref.bib`를 집계하면 저널명이 전부 전체 이름이며, `IEEE Transactions on Mobile Computing`이 16회 등장한다. 약어 표기는 0회다.
- §9.2의 저널 표준 템플릿 예시 자체도 `journal = {IEEE Journal on Selected Areas in Communications}`로 전체 이름이다.
- 따라서 §6.2 본문의 "공식 이탤릭 약어"는 **최종 PDF에서 렌더링되는 형태**(IEEEtran 서식이 처리)를 가리키는 것으로 읽고, `.bib` 엔트리에는 전체 이름을 적는다.

위 BibTeX 엔트리 13개의 `journal` 필드를 전체 이름으로 정정했다. 나머지 필드(권·호·페이지·월·연도·DOI)와 중괄호 보호는 초안 그대로 유지했다.
