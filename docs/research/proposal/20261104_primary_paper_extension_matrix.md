# 원문 근거에 따른 19편 인사이트와 연구 확장 계획

## 1. 확인 범위와 해석 원칙

19편 모두 C:/AIMLAB/archive/papers의 PDF와 thesis/raw의 페이지 구분 추출본이 있다. 방법 요지는 각 원문의 p.1과 아래에 명시한 본문·결론을 근거로 정리했다. 쪽 번호는 추출본의 PDF 물리 쪽 번호다. 저자의 실제 한계·후속 과제와 현재 과제에 적용할 때 생기는 우리의 추론을 구분한다. 방법의 실험 결과를 이번 학습 결과로 옮기지 않는다.

표지에 외부 기관 소속이 표기되어 있으므로 단순히 보관돼 있다는 이유로 연구실 자체 논문으로 분류하지 않는다. AIMLAB 저자성은 이 자료만으로 확정하지 않는다. 최종 게재 연도·권호·쪽·DOI의 완전한 서지 검증은 미완료다. 특히 서베이 PDF의 placeholder DOI를 실제 DOI로 사용하지 않는다. 아래 저자는 원문 표지를 기준으로 식별하며, 긴 명단은 외로 줄였다.

초기 Antigravity 초안의 존재하지 않는 함수·노트북 경로, 전송 미구현 주장과 잘못된 한계 쪽 번호는 승인하지 않았다. 이 문서는 부모 에이전트가 원문의 결론과 실제 코드를 대조해 교체한 수정본이다. 원문 직접 한계가 확인되지 않은 항목은 미확인으로 남겼다. 직접 인용은 사용하지 않는다.

## 2. 현재 구현과 이번 학습의 범위

| 항목 | 현재 확인한 사실 | 확대 해석하지 않는 범위 |
|---|---|---|
| 개별 지도와 전송 | sim2d/component_maps.py:115,211,276,619,636의 ComponentMapEnv, 변경 셀 기록, 전송 지표와 로봇별 관측이 존재한다. sim2d/comm.py:294,371에 TransportConfig와 CommTransport가 있다. | 무제한 순간 병합만 있는 코드가 아니다. 작업 가치 기반 압축이나 학습 통신 선택을 완료했다는 증거도 아니다. |
| 학습 연결 | train.py:411,451의 전송 설정 해석과 환경 생성, sim2d/iotj_training.py:23,53의 옵션과 격리 준비 경로를 사용한다. | 현재 06은 16대 CPU, seed7, 100-update, component/transport, fault=none, relay=none이다. |
| 기존 조율 지원 | sim2d/relay_policy.py:67에 GreedyCDSPolicy, sim2d/rendezvous.py:106에 RendezvousEnv, sim2d/tasks.py:133에 TaskSyncEnv가 있다. | 해당 코드의 존재가 이번 학습에서 활성화됐거나 새 지도와 유한 전송 조건에서 검증됐다는 뜻은 아니다. |
| 공간 지표 | sim2d/coverage_metrics.py:9에 SpatialUnion95가 있다. | 전달된 정보량과 팀 공간 합집합을 같은 지표로 취급하지 않는다. |
| 후속 노트북 | notebooks/07_benchmark_models.ipynb,08_simul_mockup.ipynb와 scripts/task154_posttraining.py가 현재 실행을 대상으로 한다. | 완료한 생산 실행의 가중치로 검증·재생하는 경로다. 고전 기준선, 고장·중계 장면 및 실제 현장 결과는 아직 없다. |

## 3. 논문별 채용 아이디어와 검증 방법

### 1. A Frontier-Based Approach for Autonomous Exploration

저자: Brian Yamauchi. 원문: [[thesis/raw/A Frontier-Based Approach for Autonomous Exploration|페이지별 원문]], [[archive/papers/A Frontier-Based Approach for Autonomous Exploration.pdf|PDF]] (6쪽).

채용할 인사이트: 알려진 자유 공간과 미지 공간의 경계인 프런티어를 탐사 목표로 삼는다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.6 결론은 연속 위치추정과의 결합 및 그 평가를 후속 작업으로 설명한다. 원문이 위치추정 결합을 필수 조건으로 증명했다고 해석하지 않는다.

우리 연구에 적용할 때의 한계 또는 가설: 현재 이상적 SLAM 가정에서는 위치추정보다 같은 정보·후보 집합을 사용하는 비학습 기준선을 먼저 확보해야 한다.

보완 실험과 판정 자료: 동일 수신 지도·마스크·시드에서 비학습 프런티어 선택과 IPPO를 비교한다. 공간 도달 시간, 이동량, 중복 목표 비율을 측정한다.

### 2. Frontier-Based Exploration Using Multiple Robots

저자: Brian Yamauchi. 원문: [[thesis/raw/Frontier-Based Exploration Using Multiple Robots|페이지별 원문]], [[archive/papers/Frontier-Based Exploration Using Multiple Robots.pdf|PDF]] (7쪽).

채용할 인사이트: 로봇별 지도를 유지하고 관측 정보를 공유하면서 탐사 목적지는 독립적으로 선택한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.7 결론은 더 명시적인 조율의 절충 관계와 전략별 정량 비교를 후속 과제로 둔다.

우리 연구에 적용할 때의 한계 또는 가설: 독립 선택과 목표 협상은 별개다. 정보 공유만으로 현재 환경의 중복 목표가 줄어든다고 가정할 수 없다.

보완 실험과 판정 자료: 같은 전송 예산에서 독립 선택과 목표 예약을 비교한다. 중복 목표, 재계획, 탐사 시간과 예약 메시지 비용을 함께 기록한다.

### 3. Meeting-Merging-Mission - A Multi-robot Coordinate Framework for Large-Scale Communication-Limited Exploration

저자: Yuman Gao 외. 원문: [[thesis/raw/Meeting-Merging-Mission - A Multi-robot Coordinate Framework for Large-Scale Communication-Limited Exploration|페이지별 원문]], [[archive/papers/Meeting-Merging-Mission - A Multi-robot Coordinate Framework for Large-Scale Communication-Limited Exploration.pdf|PDF]] (8쪽).

채용할 인사이트: star-convex polytope와 Super Frontier Information으로 탐색 정보를 표현하고, 임무 기반 독립 탐사와 만남·정보 병합을 결합한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.8 결론은 위치추정 드리프트를 고려하는 탐사와 위치추정 품질을 높이는 계획을 후속 과제로 명시한다. p.7을 만남 지연의 명시적 한계 근거로 인용한 초안은 폐기했다.

우리 연구에 적용할 때의 한계 또는 가설: 우리 환경에서 만남 이동과 대기가 정보 공유의 이익을 상쇄할 가능성은 연구 가설이며, 이 논문 저자의 실패 결론이 아니다.

보완 실험과 판정 자료: 우연한 접촉 공유, 주기 만남, 정보 이득·이동 비용 기반 선택적 만남을 짝 비교한다. 순수 탐사 시간, 만남 이동·대기와 수신된 새 정보량을 분리한다.

### 4. Multi-agent Task-Driven Exploration via Intelligent Map Compression and Sharing

저자: Evangelos Psomiadis, Dipankar Maity, Panagiotis Tsiotras. 원문: [[thesis/raw/Multi-agent Task-Driven Exploration via Intelligent Map Compression and Sharing|페이지별 원문]], [[archive/papers/Multi-agent Task-Driven Exploration via Intelligent Map Compression and Sharing.pdf|PDF]] (15쪽).

채용할 인사이트: 압축된 지도 측정이 작업 로봇의 경로 계획에 주는 불확실성을 탐사 보상에 반영한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.12 결론은 센서의 계산 시간을 줄이는 더 나은 추상화 선택 탐색과 동적 환경 확장을 후속 과제로 둔다. p.14는 참고문헌이며 한계 근거가 아니다.

우리 연구에 적용할 때의 한계 또는 가설: 현재 변경분 전송이 구현됐다는 사실은 작업 가치에 따라 압축 또는 전송 우선순위를 최적화했다는 뜻이 아니다.

보완 실험과 판정 자료: 동일 bytes 예산에서 균일 변경분 전송과 작업 관련 변경분 우선 전송을 비교한다. 전송량, 수신 지연, 계획 오류와 작업 완료율을 함께 측정한다.

### 5. The Sound of Silence - Exploiting Information from the Lack of Communication

저자: Matthew A. Schack, John G. Rogers, Neil T. Dantam. 원문: [[thesis/raw/The Sound of Silence - Exploiting Information from the Lack of Communication|페이지별 원문]], [[archive/papers/The Sound of Silence - Exploiting Information from the Lack of Communication.pdf|PDF]] (8쪽).

채용할 인사이트: 통신 부재를 관측으로 사용해 단절된 동료의 위치와 보유 정보를 추정하고 탐사·만남을 조율한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: pp.7–8은 예측 차원에 따른 계산 복잡도와 동료 집합 선택을 통한 확장성을 논의한다. p.7 실로봇 검증은 부정확한 통신 모형에서도 적응한 사례이므로 결정론적 통신이 필수라는 초안의 주장은 폐기했다.

우리 연구에 적용할 때의 한계 또는 가설: 우리의 패킷 손실·큐 지연도 침묵을 만들 수 있다. 침묵을 동료 부재로 단정하는 규칙은 별도 오판 검증이 필요하다.

보완 실험과 판정 자료: 거리 단절, 패킷 손실, 큐 지연을 구분한 상황에서 마지막 수신 시각만 사용한 규칙과 확률적 동료 추정을 비교한다. 위치 오차, 헛걸음과 메시지 비용을 잰다.

### 6. Fast and Communication-Efficient Multi-UAV Exploration Via Voronoi Partition on Dynamic Topological Graph

저자: Qianli Dong 외. 원문: [[thesis/raw/Fast and Communication-Efficient Multi-UAV Exploration Via Voronoi Partition on Dynamic Topological Graph|페이지별 원문]], [[archive/papers/Fast and Communication-Efficient Multi-UAV Exploration Via Voronoi Partition on Dynamic Topological Graph.pdf|PDF]] (8쪽).

채용할 인사이트: 동적 위상 그래프와 그래프 Voronoi 분할로 탐색 영역을 배정하고 공유할 정보를 줄인다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.7 결론은 위치추정 잡음을 고려하지 않았음을 직접 밝히며 이를 후속 과제로 둔다.

우리 연구에 적용할 때의 한계 또는 가설: 현재 격자 지도 전송과 위상 그래프 공유는 표현과 비용이 다르다. 격자 기준선보다 유리한 무비용 그래프를 제공하면 비교가 공정하지 않다.

보완 실험과 판정 자료: 같은 전달 예산에서 격자 변경분, 위상 요약, 위상 요약과 필요한 세부 지도 요청을 비교한다. bytes, 할당 중복과 재계획·탐사 시간을 기록한다.

### 7. Reinforcement Learning Driven Multi-Robot Exploration via Explicit Communication and Density-Based Frontier Search

저자: Gabriele Calzolari, Vidya Sumathy, Christoforos Kanellakis, George Nikolakopoulos. 원문: [[thesis/raw/Reinforcement Learning Driven Multi-Robot Exploration via Explicit Communication and Density-Based Frontier Search|페이지별 원문]], [[archive/papers/Reinforcement Learning Driven Multi-Robot Exploration via Explicit Communication and Density-Based Frontier Search.pdf|PDF]] (7쪽).

채용할 인사이트: 로봇 중심 관측과 프런티어·경로 정보를 이용하고 명시적 지도 공유를 분산 강화학습 탐사와 결합한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.6 결론은 이종 로봇 플랫폼으로의 확장을 후속 과제로 제시한다.

우리 연구에 적용할 때의 한계 또는 가설: 현재 목표 선택 정책의 성능과 별도로 공유 여부를 학습하는 성능을 분리해야 한다. 목표 후보 표현과 통신 제어를 한 번에 바꾸면 원인을 구분하기 어렵다.

보완 실험과 판정 자료: 현재 관측과 후보를 고정한 뒤 공유 결정만 추가한다. 자동 공유, 주기 공유와 학습 공유를 동일 bytes 예산 및 시나리오에서 비교한다.

### 8. Investigating the Impact of Communication-Induced Action Space on Exploration of Unknown Environments with Decentralized Multi-Agent Reinforcement Learning

저자: Gabriele Calzolari, Vidya Sumathy, Christoforos Kanellakis, George Nikolakopoulos. 원문: [[thesis/raw/Investigating the Impact of Communication-Induced Action Space on Exploration of Unknown Environments with Decentralized Multi-Agent Reinforcement Learning|페이지별 원문]], [[archive/papers/Investigating the Impact of Communication-Induced Action Space on Exploration of Unknown Environments with Decentralized Multi-Agent Reinforcement Learning.pdf|PDF]] (28쪽).

채용할 인사이트: 통신과 탐사 사이의 선택을 행동 공간에 포함하고 여러 보상 설계로 그 절충 관계를 분석한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: pp.23–24 결론은 Gymnasium과 Gazebo 사이의 도전 과제를 언급하고 실제 자료, 정책 개선, 이종 에이전트를 후속 방향으로 둔다.

우리 연구에 적용할 때의 한계 또는 가설: 현재 IPPO의 공간 목표 행동과 이 논문의 통신 포함 행동 공간은 같지 않다. 통신 헤드 추가는 재학습이 필요한 알고리즘 변경이다.

보완 실험과 판정 자료: 이동 정책을 고정한 통신 선택 실험과 이동·통신 공동 재학습을 분리한다. 탐사·수신 성과, 중복, 통신량 및 학습 시드 간 변동을 비교한다.

### 9. Swarm Relays - Distributed Self-Healing Ground-and-Air Connectivity Chains

저자: Vivek Shankar Varadharajan, David St-Onge, Bram Adams, Giovanni Beltrame. 원문: [[thesis/raw/Swarm Relays - Distributed Self-Healing Ground-and-Air Connectivity Chains|페이지별 원문]], [[archive/papers/Swarm Relays - Distributed Self-Healing Ground-and-Air Connectivity Chains.pdf|PDF]] (9쪽).

채용할 인사이트: 이종 지상·공중 로봇의 통신 사슬을 만들고 단절 시 사슬을 복구하는 분산 방법을 제안한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.7 결론은 지역·이웃 정보 기반 사슬과 고장 후 복구, 시뮬레이션·실로봇 검증을 요약한다. 해당 절에서 직접 명시한 실패 한계는 이번 확인 범위에서 미확인이다.

우리 연구에 적용할 때의 한계 또는 가설: 지상·공중 로봇을 섞는 사슬과 현재 동종 2D 탐사는 다르다. 연결 유지에 묶인 로봇의 탐사 기회비용도 측정해야 한다.

보완 실험과 판정 자료: 먼저 동종 2D 조건에서 중계 역할의 이동 비용과 복구 시간을 측정한다. 이후 이종성은 별도 실험으로 확장하며 원방법 재현이라고 부르지 않는다.

### 10. Robust connectivity maintenance for fallible robots

저자: Jacopo Panerati 외. 원문: [[thesis/raw/Robust connectivity maintenance for fallible robots|페이지별 원문]], [[archive/papers/Robust connectivity maintenance for fallible robots.pdf|PDF]] (19쪽).

채용할 인사이트: 고장과 패킷 손실이 있는 로봇 팀에서 연결성과 강건성을 유지하는 제어 및 이득 선택을 분석한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.16 결론은 패킷 손실 시 군집 수축으로 연결성이 높아지는 대신 공간 커버리지가 감소하는 현상을 보고한다. 실제 ad-hoc 망 및 다른 하드웨어를 후속 방향으로 둔다.

우리 연구에 적용할 때의 한계 또는 가설: 연결성 증가를 탐사 개선과 동일시하면 안 된다. 현재 전송 설정 역시 현장 무선 검증을 대신하지 못한다.

보완 실험과 판정 자료: 같은 고장·손실 실현값에서 연결 유지 강도를 바꾸고 연결성, 공간 탐사와 전달 정보량의 Pareto 관계를 제시한다.

### 11. Failure-Tolerant Connectivity Maintenance for Robot Swarms

저자: Vivek Shankar Varadharajan, Bram Adams, Giovanni Beltrame. 원문: [[thesis/raw/Failure-Tolerant Connectivity Maintenance for Robot Swarms|페이지별 원문]], [[archive/papers/Failure-Tolerant Connectivity Maintenance for Robot Swarms.pdf|PDF]] (20쪽).

채용할 인사이트: 중복 통신 링크를 가진 backbone을 분산적으로 구성해 고장 후 연결을 복구한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: pp.17–18 결론은 움직이는 목표를 조사하지 않았으며 매우 적은 에이전트와 실제 로봇 배치를 후속 과제로 둔다.

우리 연구에 적용할 때의 한계 또는 가설: 현재 CDS 지원이 존재해도 k-연결성이나 해당 논문의 내고장 보장을 제공한다고 볼 수 없다. 현재 실행은 relay=none이다.

보완 실험과 판정 자료: 우선 같은 정보 경계에서 중계 수와 링크 중복을 제한한 비교를 설계한다. 복구 시간, 추가 이동, 중계 점유와 수신 정보량을 측정한다.

### 12. Fast k-connectivity Restoration in Multi-Robot Systems for Robust Communication Maintenance

저자: Md Ishat-E-Rabban, Guangyao Shi, Griffin Bonner, Pratap Tokekar. 원문: [[thesis/raw/Fast k-connectivity Restoration in Multi-Robot Systems for Robust Communication Maintenance|페이지별 원문]], [[archive/papers/Fast k-connectivity Restoration in Multi-Robot Systems for Robust Communication Maintenance.pdf|PDF]] (17쪽).

채용할 인사이트: 로봇 이동량을 줄이면서 손상된 통신 토폴로지의 k-연결성을 복원하는 최적화 문제를 다룬다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.14 결론은 근사성 증명, 장애물이 있는 환경과 분산형 대응을 후속 과제로 명시한다.

우리 연구에 적용할 때의 한계 또는 가설: 유클리드 이동량이 작은 복원도 우리 지도에서는 벽이나 미수신 영역 때문에 실행 불가능할 수 있다.

보완 실험과 판정 자료: 알려진 자유 공간에서 실제로 갈 수 있는 경로 비용을 적용한 복원과 단순 거리 기반 복원을 비교한다. 불가능 목표, 경로 길이와 복구 시간을 기록한다.

### 13. Fault-Tolerant Multi-Robot Coordination with Limited Sensing within Confined Environments

저자: Kehinde O. Aina, Hosain Bagheri, Daniel I. Goldman. 원문: [[thesis/raw/Fault-Tolerant Multi-Robot Coordination with Limited Sensing within Confined Environments|페이지별 원문]], [[archive/papers/Fault-Tolerant Multi-Robot Coordination with Limited Sensing within Confined Environments.pdf|PDF]] (15쪽).

채용할 인사이트: 제한된 센싱과 협소 공간에서 접촉 정보를 이용하는 Active Contact Response로 고장 로봇에 의한 간섭을 줄인다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.12 결론은 더 큰 팀, 더 복잡하고 동적인 환경, 다른 방법과의 비교와 국소 정보 교환을 후속 방향으로 둔다.

우리 연구에 적용할 때의 한계 또는 가설: 현재 격자 실행은 접촉 힘이나 로봇을 밀어 이동시키는 물리 효과를 검증하지 않는다. 원방법의 물리적 효과를 구현했다고 주장할 수 없다.

보완 실험과 판정 자료: 먼저 막힌 통로 탐지와 우회·목표 재선택만 별도 2D 진단으로 검증한다. 실제 접촉 복구는 별도 물리 실행·하드웨어 과제로 남긴다.

### 14. Failure-Aware Multi-Robot Coordination for Resilient and Adaptive Target Tracking

저자: Peihan Li, Jiazhen Liu, Yuwei Wu, Lifeng Zhou. 원문: [[thesis/raw/Failure-Aware Multi-Robot Coordination for Resilient and Adaptive Target Tracking|페이지별 원문]], [[archive/papers/Failure-Aware Multi-Robot Coordination for Resilient and Adaptive Target Tracking.pdf|PDF]] (14쪽).

채용할 인사이트: 일시적·영구적 센싱 및 통신 고장을 구분하고 팀 상태에 따라 추적 조율을 적응시킨다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: pp.12–13 결론은 적대적으로 움직이는 표적, 동적 위험 영역, 부분 성능 저하와 확률적 고장 전파 등을 후속 과제로 제시한다.

우리 연구에 적용할 때의 한계 또는 가설: 표적 추적의 목적 함수와 우리 탐사·정보 전달 목적은 다르다. 센싱·저장·이동·통신 기능을 분리하지 않은 고장 비교도 피해야 한다.

보완 실험과 판정 자료: 현재 capability 구분과 일치하는 고장 시나리오를 먼저 고정한다. 같은 고장 위치·시점에서 정책 변경의 효과를 공간·정보·복구 비용으로 분리한다.

### 15. Role-Based Autonomous Multi-Robot Exploration

저자: Julian de Hoog, Stephen Cameron, Arnoud Visser. 원문: [[thesis/raw/Role-Based Autonomous Multi-Robot Exploration|페이지별 원문]], [[archive/papers/Role-Based Autonomous Multi-Robot Exploration.pdf|PDF]] (6쪽).

채용할 인사이트: 탐사자와 중계자 역할을 나누고 만남으로 정보를 중앙 지휘 지점에 전달한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: pp.5–6 결론은 역할 기반 탐사와 지휘 지점으로의 정보 회수를 정리한다. 여기서 직접 명시한 실패 한계는 이번 확인 범위에서 미확인이다.

우리 연구에 적용할 때의 한계 또는 가설: 우리의 팀 공간 합집합과 기지국에 실제 전달된 지도는 다른 목적이다. 기지국 없는 현재 실행을 원논문과 동일 문제라고 부를 수 없다.

보완 실험과 판정 자료: 먼저 지정 수신자를 둔 정보 전달 목적을 별도 프로토콜로 정의한다. 이동·통신 중계 비용을 포함한 전달된 고유 셀 수와 탐사량을 함께 보고한다.

### 16. Stop, Think, and Roll - Online Gain Optimization for Resilient Multi-robot Topologies

저자: Marco Minelli, Marcel Kaufmann, Jacopo Panerati, Cinara Ghedini, Giovanni Beltrame, Lorenzo Sabattini. 원문: [[thesis/raw/Stop, Think, and Roll - Online Gain Optimization for Resilient Multi-robot Topologies|페이지별 원문]], [[archive/papers/Stop, Think, and Roll - Online Gain Optimization for Resilient Multi-robot Topologies.pdf|PDF]] (14쪽).

채용할 인사이트: 회복력 있는 다중 로봇 토폴로지를 위한 제어 이득을 온라인으로 예측·최적화한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.12 결론은 비행 로봇과 coverage 외의 제어 목적에 대한 검증을 후속 과제로 둔다.

우리 연구에 적용할 때의 한계 또는 가설: 고정 정책과 온라인 적응 정책의 차이에 최적화 계산 시간이 숨겨질 수 있다. 향상된 연결성이 추가 계산·정지 비용을 상쇄하는지 확인해야 한다.

보완 실험과 판정 자료: 같은 계산·시간 예산에서 고정 이득, 주기 튜닝, 사건 기반 튜닝을 비교한다. 연결성뿐 아니라 계획 지연과 누적 탐사·전달 성과도 기록한다.

### 17. Wireless Cloud Networks for the Factory of Things Connectivity Modeling and Layout Design

저자: Stefano Savazzi, Vittorio Rampa, Umberto Spagnolini. 원문: [[thesis/raw/Wireless Cloud Networks for the Factory of Things Connectivity Modeling and Layout Design|페이지별 원문]], [[archive/papers/Wireless Cloud Networks for the Factory of Things Connectivity Modeling and Layout Design.pdf|PDF]] (15쪽).

채용할 인사이트: 산업 설비 배치와 차폐를 이용해 무선 연결성을 예측하고 실제 정유 시설 측정으로 모델을 검증한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: pp.1–2는 설비 배치 기반 연결 예측, 간섭 및 현장 검증의 범위를 설명한다. 이를 근거로 현재 합성 설정이 현장 검증됐다고 볼 수 없다. 직접 명시된 일반적 한계는 이번 확인 범위에서 미확인이다.

우리 연구에 적용할 때의 한계 또는 가설: 거리·LOS와 합성 전송률만으로 벽 재질, 주파수, 간섭과 현장 장비의 효과를 보장할 수 없다.

보완 실험과 판정 자료: 가장 먼저 tick·시간·bytes 단위를 확정하고, 이후 별도 현장 자료로 차폐·손실·지연을 보정한다. 시뮬레이터 적합도와 실제 링크 예측 오차를 구분한다.

### 18. Multi-Robot System for Cooperative Exploration in Unknown Environments - A Survey

저자: Chuqi Wang 외. 원문: [[thesis/raw/Multi-Robot System for Cooperative Exploration in Unknown Environments - A Survey|페이지별 원문]], [[archive/papers/Multi-Robot System for Cooperative Exploration in Unknown Environments - A Survey.pdf|PDF]] (36쪽).

채용할 인사이트: 협력 탐사를 모듈과 방법별로 분류하고 시스템 구성, 도전 과제와 후속 연구를 정리한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.29 결론은 분류·응용·연구 방향을 제공하는 서베이임을 정리한다. 개별 알고리즘의 성능 우위를 검증하는 대조 실험으로 해석하지 않는다.

우리 연구에 적용할 때의 한계 또는 가설: 서로 다른 지형·센서·통신·목표 정의의 수치를 한 순위표에 섞으면 기여를 분리할 수 없다.

보완 실험과 판정 자료: 07에서 지도·시드·관측·환경 설정이 같은 결과만 비교한다. 후보 생성, 정책, 조율, 전달 계층을 구분한 절제 실험 표를 동결한다.

### 19. Multi-UAV exploration with limited communication and battery

저자: Kyle Cesare, Ryan Skeele, Soo-Hyun Yoo, Yawei Zhang, Geoffrey Hollinger. 원문: [[thesis/raw/Multi-UAV exploration with limited communication and battery|페이지별 원문]], [[archive/papers/Multi-UAV exploration with limited communication and battery.pdf|PDF]] (6쪽).

채용할 인사이트: 제한된 통신과 배터리 아래 explore, meet, sacrifice, relay 상태로 탐사와 정보 회수를 조율한다. 기본 방법 근거는 p.1이다.

원문에서 확인한 한계·후속 과제: p.5 결론은 지도 작성 개선, 환경별 파라미터 영향과 더 큰 팀을 후속 과제로 제시한다.

우리 연구에 적용할 때의 한계 또는 가설: 이동량은 실제 배터리 소모가 아니며, 회수하지 못한 지도와 로봇 손실도 비용이다. 현재 실행에 검증된 배터리 모형이 포함됐다고 주장하지 않는다.

보완 실험과 판정 자료: 에너지 모형을 먼저 별도 정의한 뒤 탐사량, 수신 지도, 에너지와 회수 성공률을 비교한다. 실제 배터리 성능은 실측 없이 보고하지 않는다.

## 4. 채택 순서와 중단 조건

1. 06 학습 종료와 검증 기록을 확인한 뒤 07·08에서 같은 지도·설정·시드의 결과를 확보한다. 한 학습 시드의 높은 학습 coverage로 일반화나 정책 우월성을 판정하지 않는다.
2. 먼저 같은 정보와 행동 마스크의 비학습 프런티어 기준선을 구현한다. 이를 확보하기 전 학습 정책의 독립적 이득을 주장하지 않는다.
3. 현재 전송의 bytes·queue·delay·retry·수신 시점 회계를 점검하고, 같은 예산에서 변경분 선택·압축·작업 관련 정보 우선화를 한 가지씩 비교한다.
4. 우연한 접촉과 선택적 만남, 정보 갱신과 담당 만료를 비교한다. 이동·대기 비용 때문에 순이득이 사라지면 고정 주기 만남을 확대하지 않는다.
5. 고장·중계·연결성은 별도 시나리오와 비용을 동결한 뒤 검증한다. 더 높은 연결성이 더 적은 탐사 또는 전달 정보로 이어지는 결과도 그대로 보고한다.
6. 최종 test/OOD는 개발·모델 선택에 사용하지 않는다. 독립 학습 시드와 평가 반복 수는 검증 결과·비용 및 pilot 변동을 바탕으로 정한다.

구체적 다음 단계는 [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261104_posttraining_research_plan|후속 연구 계획]]에 정리했다. 현재 결과, 코드 경로의 구현, 아직 실행하지 않은 검증을 분리한 기록은 [[projects/MA-SLAM-Goal-Selection/docs/research/logs/TASK-157_posttraining-research-integration_20261104-011100+0900|통합 작업 기록]]을 따른다.
