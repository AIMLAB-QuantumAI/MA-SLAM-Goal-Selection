# 관련 문헌 정리 (v0.1)

[환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md)(대규모 환경)와 [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md)(계층형 스택)에 나온 알고리즘의 근거 문헌을 `archive/papers/`에서 찾아 정리한다.

## 0. 확인 방법과 범위

- 검색은 `archive/scripts/find_paper.py`와 아카이브 PDF 674편 전체의 본문 텍스트 검색(PyMuPDF 추출)으로 했다. 색인 메타데이터만 보고 판단하지 않았고, 아래 표의 제목·저자·연도·게재지는 **PDF 본문에 인쇄된 표기**를 따랐다.
- `thesis/`의 정리 노트는 근거로 쓰지 않았다. 내려받기와 네트워크 접근은 하지 않았다.
- **원논문이 아니라 서베이·관련연구 문장으로만 확인된 것은 "2차 서술"로 표시한다.** 2차 서술은 해당 알고리즘의 원논문 내용을 검증한 것이 아니다.
- 본문에서 보지 못한 수치·저자·연도는 적지 않았다. 확인하지 못한 항목은 3절에 "미확인"으로 모았다.

## 1. 확인한 문헌 표

| # | 주제 | 제목 | 저자 | 연도 / 게재지 (원문 표기) | 아카이브 파일 | 확인한 내용 |
|---|---|---|---|---|---|---|
| A | 4, 6 | A survey on autonomous navigation for mobile robots: From traditional techniques to deep learning and large language models | A. Waga, S. Benhlima, A. Bekri, J. Abdouni, F. Z. Saber | 2025, Journal of King Saud University Computer and Information Sciences 37:198 | `A survey on autonomous navigation for mobile robots - From traditional techniques to deep learning and large language models.pdf` | RRT/RRT*(3.1절), DWA(3.3절), APF(4.1절)의 서술과 한계 서술을 읽었다. 2차 서술. |
| B | 1, 6, 7, 9 | A survey of autonomous robots and multi-robot navigation: Perception, planning and collaboration | W. Chen, W. Chi, S. Ji, H. Ye, J. Liu, Y. Jia, J. Yu, J. Cheng | 2025, Biomimetic Intelligence and Robotics 5, 100203 | `A survey of autonomous robots and multi-robot navigation -  Perception, planning and collaboration.pdf` (하이픈 뒤 공백 두 칸) | 정적 환경 계획(RRT/RRT*), 동적 환경(MPC), 다중 로봇 환경(3.4절)의 서술과 참고문헌 목록을 읽었다. 2차 서술. |
| C | 5, 7 | Large-Scale Battery-Conscious Collision-Free Path-Finding for Sustainable and Autonomous Multi-AGV Mobility Control | Y. Cho, S. Ahn, S. Park, J. Kim | 2026, IEEE Transactions on Vehicular Technology 75(4), DOI 10.1109/TVT.2025.3616656 | `Large-Scale Battery-Conscious Collision-Free Path-Finding for Sustainable and Autonomous Multi-AGV Mobility Control.pdf` | MAPF 알고리즘(BCSP)의 설계, 관련연구의 CBS 설명, 실험 규모(최대 100대)를 읽었다. |
| D | 9, 1 | Two-Stage MPC-Guided Imitation and Reinforcement Learning for Autonomous Underwater Vehicle Control in Dynamic Obstacle Environments | S. Kim, E. J. Roh, I. Song, J. Kwon, S. Kwon, Y. Kim, J. Kim | 2026, IEEE Access vol. 14, DOI 10.1109/ACCESS.2026.3709054 (지면에 "IEEE Vehicular Technology Society Section" 표기) | `Two-Stage MPC-Guided Imitation and Reinforcement Learning for Autonomous Underwater Vehicle Control in Dynamic Obstacle Environments.pdf` | MPC 전문가 시연으로 BC, DAgger, SAC를 잇는 구조와 MPC 서술을 읽었다. ORCA는 관련연구 한 문장과 참고문헌 항목으로만 나온다. |
| E | 3, 9 | Generative AI-based Offline Reinforcement Learning for Trajectory Planning | C. Im, B. Kim, J. Kim | 2025, 16th International Conference on ICT Convergence (ICTC 2025), DOI 10.1109/ICTC66702.2025.11388039 | `Generative AI-based Offline Reinforcement Learning for Trajectory Planning.pdf` | 궤적 확산 계획기(Diffuser 계열)의 정의, 노이즈 예측 손실, 보상 추정기 가이던스, 제어 방법 나열(PID, LQR, H-infinity, MPC, SMC)을 읽었다. |
| F | 3 | OpenVLA: An Open-Source Vision-Language-Action Model | Moo Jin Kim, Karl Pertsch, Siddharth Karamcheti 외 (Chelsea Finn까지) | 2024, arXiv:2406.09246v3 [cs.RO] | `OpenVLA - An Open-Source Vision-Language-Action Model.pdf` | Diffusion Policy를 기준선으로 비교한 실험 문단과 참고문헌 [3]을 읽었다. 2차 서술. |
| G | 2 | Hallucination-Aware Hierarchical LLM for Autonomous UAV Mobility Control: A Safe Reinforcement Learning Approach | H. Ahn, S. Oh, G. S. Kim, S. Park, S. Jung, J. Kim | 게재 승인본, "IEEE Transactions on Networking"(원문 표기), DOI 10.1109/TON.2026.3725648. 예비판은 IEEE GLOBECOM 2025 | `Hallucination-Aware Hierarchical LLM for Autonomous UAV Mobility Control - A Safe Reinforcement Learning Approach.pdf` | 계층 구조(전략 계획은 중앙, 경로 계산은 분산)와 안전 강화학습 종류를 나열한 관련연구 문단(CBF 언급)을 읽었다. 2차 서술. |
| H | 2 | Hallucination-Aware Generative Pretrained Transformer for Cooperative Aerial Mobility Control | H. Ahn, S. Oh, G. S. Kim, S. Jung, S. Park, J. Kim | 2025, IEEE Global Communications Conference: Cognitive Radio and AI-Enabled Network Symposium (GLOBECOM 2025) | `Hallucination-Aware Generative Pretrained Transformer for Cooperative Aerial Mobility Control.pdf` | 계획기 출력을 후단에서 덮어쓰는 RL 기반 안전 필터 구조(초록)를 읽었다. |
| I | 8 | 제약 구역을 고려한 동적계획법 기반 최적 중계소 배치 기법 (Optimal Relay Station Placement with Dynamic Programming under Restrict Area Consideration) | 이현수, 김영구, 하재경, 박수현, 김중헌 | 2023, The Journal of Korean Institute of Communications and Information Sciences, Vol. 48 No. 10, pp. 1227-, DOI 10.7840/kics.2023.48.10.1227 | `제약 구역을 고려한 동적계획법 기반 최적 중계소 배치 기법.pdf` | 격자 지도 모델, 연결 그룹 정의, 그룹 연결용 추가 중계소 배치 방법을 읽었다. |
| J | 8 | 최적의 중계소 배치를 위한 그리드 환경 설계 및 그룹핑 | 이현수, 김영구, 하재경, 박수현, 김중헌 | 2023, 한국통신학회 하계종합학술발표회 | `최적의 중계소 배치를 위한 그리드 환경 설계 및 그룹핑.pdf` | I의 예비 연구. 같은 격자 모델과 그룹 정의를 확인했다. |
| K | 8 | Efficient Architecture for Multi-Robot Visual SLAM Systems | Omar M. Salih, József Vásárhelyi | 2025, 26th International Carpathian Control Conference (ICCC), DOI 10.1109/ICCC65605.2025.11022950 | `Efficient Architecture for Multi-Robot Visual SLAM Systems.pdf` | 다중 로봇의 통신 부하 문제 제기와 로봇-엣지 분할 구조(초록, 서론)를 읽었다. |
| L | 7 | Scale-Reconfigurable Multi-Agent Reinforcement Learning for Aerial Networks in Dynamic Environments | G. S. Kim, E. J. Roh, S. Jung, S. Park, J. Kim | 게재 승인본, IEEE Transactions on Mobile Computing, DOI 10.1109/TMC.2026.3709180 | `Scale-Reconfigurable Multi-Agent Reinforcement Learning for Aerial Networks in Dynamic Environments.pdf` | 장치 수가 변하는 MARL의 문제 설정과 관련연구(고정 폭 신경망) 서술을 읽었다. 대상은 항공망 스케줄링이다. |
| M | 7 | Quantum Multi-Agent Actor-Critic Neural Networks for Internet-Connected Multi-Robot Coordination in Smart Factory Management | W. J. Yun, J. P. Kim, S. Jung, J.-H. Kim, J. Kim | arXiv:2301.04012v1 [quant-ph], 2023-01-04 (본문에 저널명 없음. 색인의 저널 표기는 PDF에서 확인하지 못함) | `Quantum Multiagent Actor-Critic Neural Networks for Internet-Connected Multirobot Coordination in Smart Factory Management.pdf` | 다중 로봇 MARL에서 비정상성 문제와 CTDE 설명(서론)을 읽었다. |

"주제" 열의 번호는 2절의 주제 번호다.

## 2. 주제별 설계와의 관계

**(1) ORCA, NH-ORCA.** 아카이브에 ORCA·NH-ORCA 원논문이 없다. D의 관련연구에 "hybrid offline-online reinforcement-learning frameworks that integrate ORCA-based distributed collision avoidance for multi-AUV coordination"이라는 문장이 있고(참고문헌 [31]: T. Liu 외, Ocean Eng. vol. 341, no. 4, p. 122789, Sep. 2025), B의 참고문헌 [160]에 SRL-ORCA(Qin 외, IEEE RA-L 9(1), 2023)가 있다. 둘 다 참고문헌 항목과 한 문장뿐이어서 그 논문 본문은 확인하지 못했다. [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) §3의 ORCA 구성(호혜성 0.5, 정지 에이전트 1.0 부담, LP와 3D LP 폴백, `nh_tau`)은 이 문헌들로 검증되지 않는다. 구현 근거를 쓰려면 원논문이 필요하다.

**(2) 제어 장벽 함수(CBF)와 안전 필터.** CBF 원논문은 없다. G는 안전 강화학습의 한 갈래로 "control barrier function policies embed hard inequalities directly in the policy; shielding layers intercept unsafe actions through reachability analysis"라고 쓰고(인용 [32], [33]), 이런 기법은 저수준 제어에 초점이 있어 "global foresight"가 없다고 덧붙인다(2차 서술). 이는 [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) §4가 CBF 필터를 계획기 뒤의 저수준 안전 계층으로 두는 배치와 방향이 같다. H는 계획 결정을 후단에서 덮어쓰는 안전 필터를 RL로 구현했는데, 장벽 함수와 QP를 쓰지 않으므로 §4의 CBF-QP 근거는 아니다. §4의 "보장 범위" 문구(단일 적분기, margin, QP 가능 시)를 뒷받침할 원문은 없다.

**(3) Diffusion Policy와 확산 기반 제어.** Diffusion Policy 원논문은 없다. F는 Diffusion Policy를 기준선으로 쓰며 "Diffusion Policy exhibits strong performance on narrow single-instruction tasks"라고 보고하고, 정교한 과제에서 "still shows smoother and more precise trajectories"라고 적는다. 원논문 서지는 F의 참고문헌 [3]에서 Chi 외, Proceedings of Robotics: Science and Systems (RSS), 2023으로 확인했다. E는 궤적에 노이즈를 더하는 정방향 과정, DDIM 역과정, 노이즈 예측 손실, 보상 추정기 기울기 가이던스를 쓰고, 관련연구에서 확산 방식이 "multimodal behavior modeling but with heavy computational cost"라고 쓴다. [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) §5 #10은 DDPM 샘플러와 후보 여러 개 중 비용 최소 선택이라 E의 방식(학습된 궤적 확산, DDIM, 기울기 가이던스)과 다르다. 다만 다중 후보의 근거와 계산비용 경고(128대가 마이크로스텝마다 실행)는 E의 서술이 뒷받침한다. §5의 "학습하지 않으며 성능 우월성을 주장하지 않는다"는 그대로 유지한다.

**(4) DWA, TEB.** DWA는 A의 3.3절에서 확인했다. Fox 외(1997)가 개발했고(A의 표기), 선속도·각속도로 짧은 구간 궤적을 모사하여 "obstacle avoidance, position relative to goal, and keeping an ongoing motion" 세 기준으로 점수를 매긴다. 한계로 "DWA faces challenges in multi-robot coordination, handling robot formations, and adapting to multi-objective scenarios"가 적혀 있는데, 이는 [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md)에서 다중 로봇 기본 지역 계획기를 DWA가 아닌 ORCA로 잡은 판단과 모순되지 않는다. 비용 세 항(진척, 여유, 속도)은 §3의 DWA 요구와 대응한다. APF는 A의 4.1절이 Khatib(1985)의 인력·척력 합 `U(q)=Uatt+Urep`로 소개하고 국소 최소점 문제를 지적해, §3 APF의 "국소 최소점 탈출" 요구와 맞는다. TEB는 아카이브 전체 텍스트에서 "elastic band"와 "TEB"가 한 번도 나오지 않아 근거가 없다.

**(5) CBS, 다중 에이전트 경로 탐색(MAPF).** CBS 원논문은 없다. C의 관련연구는 CBS를 "two-level approach with a conflict tree (CT) to impose constraints"이며 "guarantees both optimality and completeness"라고 서술한다(2차). C 자체는 CBS를 쓰지 않고, 시간 예약표, 반경 3(맨해튼)의 국소 관측, 옥타일 거리 휴리스틱(그림 예시는 8방향 이동)으로 분산 방식 MAPF를 하며 32x32 미로 8대, 128x128 미로 20대, 256x256 도시 지도 50대와 100대(Boston, Paris)까지 실험한다. 비교 대상은 IMOA-star, SD-JPS, RCSPP이며 CBS는 없다. 즉 C는 [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md) §11의 "CBS는 수십 대 이상에서 확장되지 않는다"를 뒷받침하지 않는다. 그 문장은 이 프로젝트의 측정값으로 쓰거나 원문을 확보하기 전까지 근거 없이 단정하지 않는 편이 안전하다. 옥타일 휴리스틱과 국소 관측 크기는 [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) §2 A*와 [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md) §4 local 모드와 비교할 만하다.

**(6) RRT, RRT\*.** 원논문은 없고 A와 B의 2차 서술만 있다. A는 "RRT finds a viable path, but not necessarily the best path"라 하고, RRT*(Karaman과 Frazzoli 2011로 인용)가 Choose-Parent와 Rewire로 점근 최적이 되지만 "at the cost of significant computational time"이라고 쓴다. B는 "While RRT generates suboptimal paths, its variant, RRT*, achieves asymptotic optimality"라 쓰고 RRT의 출처로 LaValle, "Rapidly-exploring random trees: a new tool for path planning", Ann. Res. Rep. (1998)을 든다. 점근 최적성은 표본 수 무한대에서의 성질이므로 [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) §2가 요구하는 "고정 시드 평균에서 RRT* 비용 ≤ RRT 비용"은 유한 `max_iter`에서 통계적으로 확인할 사항이다(이 부분은 문헌이 아니라 해석이다).

**(7) 다중 로봇 탐사, 프런티어 할당, MARL, 대규모 군집.** 프런티어 기반 탐사나 프런티어 할당을 다룬 문헌은 없다("frontier" 검색 결과는 모두 무관한 문서였다). B는 다중 로봇에서 "As the number of robots increases, the computational and logistical demands escalate"라고 쓰고 MADDPG로 다중 UAV의 목표 배정과 경로 계획을 함께 푼 연구([177])와 통신이 제한된 환경의 계층 프레임워크([178])를 소개한다. 두 논문 자체는 아카이브에 없다. 통신 제한 환경의 다중 로봇 탐사 논문 MR-TopoMap도 참고문헌 [110]에 항목만 있다. C는 100대 규모 실험과, CTDE가 중앙 조정으로 혼잡과 안정적 통신 가정을 낳는다는 논지를 제공한다. L은 "a firm limit to the number of NTN devices that must be fixed during training and inference"라며 장치 수가 변하는 MARL을 신경망 구조를 바꾸어 다루는데, [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md) §4는 local 크롭과 KNN으로 입력 크기를 에이전트 수와 무관하게 고정하므로 문제의식은 같고 방법은 다르다. M은 CTDE로 MARL의 비정상성을 다룬다고 설명하며, 본 프로젝트의 학습 루프는 IPPO 계열([환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md) §9)이다. L과 M의 대상은 각각 항공망 스케줄링과 스마트 팩토리 제어이며 탐사가 아니다.

**(8) 내고장성, 통신 릴레이, 메시.** 로봇 팀의 내고장성·복원력 문헌은 없다. 릴레이 쪽은 I가 가장 가깝다. 2차원 격자 `m x n`에서 셀 0은 배치 가능, 1은 지형·장애물로 배치 불가인 제약 구역이고, 두 중계소의 중심 거리가 커버리지 직경 `2r` 이하면 직접 연결이며 간접 연결까지 묶어 그룹으로 정의하고, 그룹을 잇도록 추가 중계소를 최소 개수로 배치한다(J에 예비 결과). [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md) §7이 거리 조건으로 통신 그래프를 만들어 연결 성분을 계산하고 구동부 고장 로봇을 릴레이로 남기는 구조와 개념이 같다. 다만 I는 고정 중계소의 사전 배치 문제이며 이동·고장·지도 공유를 다루지 않는다. K는 다중 로봇이 늘면 로봇 간 계산·통신 부하가 커진다고 지적하며, 이는 [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md) §7이 범위 밖으로 둔 "성분별 지도 융합"이 실제 후속 과제임을 보여 준다. 메시 통신을 로봇 팀에 적용한 문헌은 없다.

**(9) MPC, 슬라이딩 모드, MRAC, 외란 관측기, GP, 전신 제어.** MPC는 D에서 "computes a control action by predicting future states over a finite horizon"이며 성능이 "model fidelity, cost-function design, and parameter tuning"에 크게 의존하고 반복적 온라인 최적화가 필요하다고 서술한다. 이는 [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) §5 #5(지평 10, FISTA)의 계산비용 유의점과 통한다. D는 MPC 시연에서 BC, DAgger, SAC로 정책을 만드는데, 전문가 제어기로 정책을 초기화한다는 점에서 #8 DRL의 해석적 초기화와 발상이 비슷하나 방식은 다르다(D는 시연 학습, 명세는 가중치 해석 설정). E는 PID, LQR, H-infinity, MPC, SMC를 학습 이전의 제어법으로 나열하고 공통 단점으로 "strong model dependence, poor adaptability to nonlinear or uncertain dynamics, and high computational or tuning burdens"를 든다(인용 [10], 2차). B는 MPC로 계획을 수행하면서 동시에 재계획하는 구조를 설명하고, 가우시안 프로세스는 동적 장애물의 운동 모델 예측에 쓰인 사례([153])로만 나오며 제어기 보정용이 아니다. SMC, MRAC, 외란 관측기, 잔차 학습 GP, 전신 제어(WBC)는 본문에서 확인한 논문이 없다.

**(10) 다중 에이전트 항법용 흐름장·벡터장.** 해당 문헌이 없다. "flow field", "vector field" 검색 결과는 유체·무선 문서로 무관했다. A는 A*, Dijkstra, APF를 다루지만 목표 키 비용장을 공유하는 흐름장 방식은 없다. [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) §2의 Flow Field 계획기와 [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md) §5의 프런티어 다중 소스 BFS는 문헌 근거 없이 설계한 상태이며 수용 기준(Dijkstra 비용 일치, 속도 측정)으로만 검증된다.

## 3. 아카이브에 없는 문헌(미확인)

아래 항목은 원문을 확인하지 못했다. 본 프로젝트 문서에서 이 주제를 문헌으로 인용하지 않고, 인용이 필요하면 "미확인"으로 표시한다.

| 주제 | 상태 |
|---|---|
| ORCA / NH-ORCA 원논문 | 없음. 참고문헌 항목(D의 [31], B의 [160])만 봄. |
| CBF / CBF-QP 원논문 | 없음. G의 관련연구 한 문장만 봄. |
| Diffusion Policy 원논문, DDPM 원논문 | 없음. F의 참고문헌 항목과 비교 실험 문단만 봄. |
| TEB | 아카이브 텍스트 전체에서 언급 자체가 없음. |
| DWA 원논문 | 없음. A의 서술과 "Fox et al. (1997)" 인용 표기만 봄. |
| CBS 원논문 | 없음. C의 관련연구 설명만 봄. CBS의 확장성 한계는 문헌으로 확인하지 못함. |
| RRT, RRT\* 원논문 | 없음. A와 B의 서술만 봄. |
| 프런티어 기반 탐사, 다중 로봇 프런티어 할당, 다중 로봇 탐사 MARL | 없음. |
| 로봇 팀의 내고장성, 복원력, 메시 통신 | 없음. 릴레이 배치(I, J)만 있고 로봇 팀이 아니라 고정 중계소 문제다. |
| SMC, MRAC, 외란 관측기, 잔차 학습 GP 제어, 전신 제어(WBC) | 없음. |
| 흐름장·벡터장 기반 다중 에이전트 항법 | 없음. |

## 4. 다운로드 요청

원문을 내려받아 확인할 후보다. **제목은 검색용 후보이며 서지사항은 내려받은 원문에서 확정한다.** 우선순위는 명세의 수용 기준과 직접 연결되는 순서다.

1. ORCA 원논문 "Reciprocal n-Body Collision Avoidance" — [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) §3 ORCA 반평면 구성 근거.
2. NH-ORCA "Optimal Reciprocal Collision Avoidance for Multiple Non-Holonomic Robots" — `nh_tau` 옵션 근거.
3. CBF-QP "Control Barrier Function Based Quadratic Programs for Safety Critical Systems"와 "Control Barrier Functions: Theory and Applications" — §4 장벽 제약과 보장 범위 근거.
4. "Diffusion Policy: Visuomotor Policy Learning via Action Diffusion"(F의 참고문헌 [3], RSS 2023)와 "Denoising Diffusion Probabilistic Models" — §5 #10 근거.
5. "Conflict-Based Search for Optimal Multi-Agent Pathfinding" — CBS 계획기와 [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md) §11 확장성 서술 근거.
6. "The Dynamic Window Approach to Collision Avoidance"(Fox 외, 1997로 A에 인용)와 TEB 원논문(예: Rösmann 외의 시간 탄성 밴드 논문, 제목 확인 필요) — §3 DWA와 TEB 근거.
7. "Rapidly-Exploring Random Trees: A New Tool for Path Planning"(B의 참고문헌 [117])과 RRT\* 원논문("Sampling-based algorithms for optimal motion planning", Karaman과 Frazzoli, A가 2011년으로 인용) — §2 RRT/RRT\* 근거.
8. 프런티어 탐사 "A Frontier-Based Approach for Autonomous Exploration"(Yamauchi)와 다중 로봇 확장("Coordinated Multi-Robot Exploration" 등) — 015의 프런티어 흐름장·정보이득 마스크와 목표 배정 근거.
9. 협력 MARL 기준선 "The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games"(MAPPO) — IPPO 학습 루프 비교 근거.
10. 흐름장 계획 "Continuum Crowds" 등 다중 에이전트 흐름장 항법 논문(제목 확인 필요) — Flow Field 계획기 근거.
11. 외란 관측기 개관 논문("Disturbance-Observer-Based Control and Related Methods" 등, 제목 확인 필요), SMC·MRAC 교과서적 개관, GP 잔차 학습 제어, 메카넘 로봇 전신 제어 — §5 제어기 근거. 제목이 확정되지 않아 주제 단위로 요청한다.
12. 로봇 팀 복원력 문헌("resilient" 다중 로봇, 고장 시 성능 저하 분석) — 015 §6 장애 주입 설계의 근거. 제목 미정, 주제 검색 필요.
13. Ocean Eng. 2025 "Adaptive multi-AUV navigation via hybrid offline-online reinforcement learning with ORCA integration"(D의 참고문헌 [31]) — 선택. ORCA를 학습 기반 다중 로봇에 결합한 사례.
