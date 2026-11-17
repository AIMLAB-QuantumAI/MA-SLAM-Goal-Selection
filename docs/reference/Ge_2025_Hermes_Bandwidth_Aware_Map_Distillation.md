---
title: "Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation"
authors:
  - "Rui Ge"
  - "Huanghuang Liang"
  - "Zheng Gong"
  - "Chuang Hu"
  - "Xiaobo Zhou"
  - "Dazhao Cheng"
year: 2025
venue: "IEEE Transactions on Mobile Computing"
volume: 24
number: 8
pages: "7554-7567"
month: "August"
doi: "10.1109/TMC.2025.3549367"
system_name: "Hermes"
archive_path: "C:/AIMLAB/archive/papers/Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation.pdf"
raw_path: "C:/AIMLAB/thesis/raw/Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation.md"
tags:
  - TMC
  - closest-prior-work
  - collaborative-SLAM
  - bandwidth-aware
  - map-distillation
  - edge-assisted
  - visual-SLAM
---

# Ge et al. 2025 — Hermes: Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation

이 노트는 [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261110_tmc_venue_citations|20261110_tmc_venue_citations]] §4.2가 "우리 연구와 가장 가까운 TMC 게재 논문"으로 지목한 Hermes의 원문을 직접 읽고 작성했다. [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261110_tmc_related_work_and_positioning|20261110_tmc_related_work_and_positioning]]의 Research Gap 주장(§4.7)이 이 논문에 의해 선점되는지 판정하는 것이 이 노트의 목적이다. 페이지 번호는 `thesis/raw/`의 1:1 추출본에서 직접 확인한 IEEE 인쇄 쪽수(7554에서 7567)를 쓴다.

## 1. 기본 정보 및 서지 사항

- 논문 제목: Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation
- 저자: Rui Ge, Huanghuang Liang, Zheng Gong, Chuang Hu, Xiaobo Zhou, Dazhao Cheng (Wuhan University, Tianjin University, University of Macau)
- 게재지: IEEE Transactions on Mobile Computing, Vol. 24, No. 8, pp. 7554-7567, August 2025
- DOI: 10.1109/TMC.2025.3549367
- 시스템 이름: Hermes (agent-edge server 구조의 edge-assisted C-SLAM 프레임워크)
- 원본 파일:
  - PDF: `C:/AIMLAB/archive/papers/Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation.pdf`
  - 추출 텍스트: `C:/AIMLAB/thesis/raw/Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation.md` (14쪽, 페이지 구분자 포함)

## 2. 핵심 아이디어와 방법

Hermes는 다수의 로봇(Agent)이 각자 시각 SLAM으로 생성한 서브맵을 하나의 Edge-Server에 업로드해 전역 지도로 합치는 edge-assisted C-SLAM에서, 동시 업로드로 인한 망 혼잡이 핵심 정보 손실과 갱신 지연, 결국 지도 불일치로 이어진다는 문제(p.7554, Abstract)를 대역폭 인식 지도 증류(bandwidth-aware map distillation)로 완화한다.

(a) 중요도 정량화는 두 갈래다. 키프레임(KF) 지정은 실제 Shannon 이미지 엔트로피를 쓴다. 최근 k개 프레임을 FIFO 큐에 보관하고, 새 프레임의 이미지 정보 엔트로피를 큐 내 평균 엔트로피와 비교해 그 비율이 미리 정한 구간 [t_l, t_h]를 벗어나면 새 KF로 지정한다(p.7558, Section IV-A). 랜드마크(LM) 중요도는 이와 별개로 Theorem 1(p.7558-7559)에서 정의한 로그-행렬식 정보이득 q_a = f_det(Q), Q = W^T·W로 정량화한다. W는 포즈 추정의 선형화된 측정 모델에서 나온 정보 행렬이며, 이 값이 클수록 해당 랜드마크가 포즈 불확실성(신뢰 타원체 부피)을 줄이는 기여가 크다는 뜻이다. 즉 Abstract(p.7554)는 이를 "information entropy gain"이라고 통칭하지만, 실제 LM 쪽 정량화는 Shannon 엔트로피가 아니라 Fisher 정보 행렬류의 로그-행렬식(최적설계 이론의 D-optimality 기준)이고, Shannon 엔트로피는 KF 지정에만 쓰인다 — 두 메커니즘을 혼동하지 않아야 한다. LM은 안정성(관측 KF 수, Definition 1, p.7558)과 이 정보이득을 함께 가중합해 혼합정수선형계획(MILP, Eq 14, p.7559)으로 희소화하고, KF는 공간적 차이도(Eq 15)를 기준으로 별도 MILP(Eq 16)로 트리밍한다(p.7560).

(b) 대역폭 적응은 Bandwidth Coordinator 모듈이 담당한다. 각 Agent가 실시간 대역폭 B_t를 모니터링하고, Eq (17)(p.7560)로 LM 희소화 인자 K와 KF 트리밍 임계값 T_he를 가용 대역폭에 맞춰 동적으로 조정한다. 데이터 전송 주기 Δt는 5초로, 서브맵을 5초마다 증류해 다음 5초 동안 전송한다(p.7560).

(c) 시스템 구조는 N개의 Agent와 1개의 Edge-Server가 Communication Pipeline(각 agent의 소켓과 서버 측 핸들러)으로 연결된다(Section III, p.7557). Agent 쪽은 VO 프런트엔드로 서브맵을 만들고 Map Buffer와 Bandwidth Monitor를 둔 소켓을 통해 서버에 업로드하며, Edge-Server는 Map Fusion(디스크립터 유사도 기반 장소 인식)과 Map Manager(신뢰도 내림차순으로 전역 PGO 병합)를 수행한다. Congestion-Response 단계의 Credibility-based Submap Assessor(CSA, p.7561)는 통신 여건이 좋은 Agent가 다른 Agent를 위한 relay 역할(최소 대역폭 1 Mbps/로봇 요구)을 할 수 있게 하지만, 이는 에지 서버로 가는 경로상의 중계이며 최종 지도 병합 자체는 여전히 Edge-Server에서 일어난다.

## 3. 실험 설정과 결과 수치

- 플랫폼(p.7562): Edge-Server는 Intel Ultra7-155H, RAM 32 GB, Ubuntu 20.04 노트북. Agent는 UGV 4대(Nvidia Jetson AGX Orin 32 GB + RealSense D455 또는 Astra Pro 뎁스카메라)와 MAV 3대(RockChip RK3588 + 커스텀 스테레오 카메라)로 총 7대. 4G IoT 라우터로 서버에 연결.
- 데이터셋(p.7562): ICL-NUIM(I_N), EuRoC, S3E(공개 데이터셋 3종, S3E는 SwarmMap·Swarm-SLAM 비교를 위해 KITTI 포맷으로 재구성), 그리고 ContextCapture로 제작한 캠퍼스 3D 모델을 Gazebo 시뮬레이션에 임포트한 자체 수집 데이터.
- 비교 대상(p.7562): SwarmMap(NSDI'22), COVINS-G(ICRA'23), Swarm-SLAM(RAL'24). Swarm-SLAM은 완전 분산 시스템이라 중앙 라우터 대역폭 통제 비교에서는 제외하고 ATE와 단일 노드 통신 대역폭만 비교했다고 명시한다(p.7562).
- 지표(p.7562): Absolute Trajectory Error(ATE, m), Bandwidth Usage, Agent Lost Rate.
- 핵심 수치(원문 확인, 쪽 번호 병기):
  - Abstract의 총괄 주장: SwarmMap 대비 대역폭 사용률 50% 개선(유사한 정확도 유지), COVINS-G 대비 궤적 오차 65% 감소(고도로 제한된 네트워크 자원 조건, p.7554). 같은 65% 수치가 Introduction에도 반복된다(p.7555).
  - 실내(ICL-NUIM): SwarmMap 대비 대역폭 사용량 50% 절감, 정확도 저해 없음(p.7563).
  - 실외(S3E, College·Square 시퀀스): SwarmMap의 "약 절반" 대역폭만 사용(p.7563).
  - 대역폭 하강 실험(Square 시퀀스, Fig. 13): 30 Mbps에서 COVINS-G가 먼저 정확도 저하, 10 Mbps에서는 Hermes만 전역 지도 병합을 완료(p.7563).
  - KF 지정 제거 실험(Lv1 시퀀스): 핵심 위치에 KF 8개만 추가해 매핑 오차를 원래의 8.3%로 줄임(p.7563).
  - LM 정량화 제거 실험(EuRoC MH05): 안정성 기준만으로 LM을 300개에서 50개로 줄이면 급격한 카메라 움직임에서 위치추정 오차가 150% 이상 증가(p.7563).
  - CSA 제거 실험(Square 시퀀스, 15 Mbps, 3 agent): CSA 적용 시 루프 제약 5개를 추가로 확보해 오차 32.9% 감소(p.7564).
  - 실외 캠퍼스 실측(7 agent, 궤적 약 3,100 m): 최종 지도에 KF 1,973개와 MP(랜드마크) 51,190개 선택, 평균 대역폭 사용량 972 kB/s, 최대 1,477 kB/s(p.7565).
  - 실내 WiFi Direct 실측: 4 agent(p.7565).
- 확인 못 한 항목(미확인):
  - 확장성 분석(Section VI-D, Gazebo 시뮬레이션, 에지 서버 대역폭 상한 50 Mbps)에서 실제로 테스트한 로봇 수의 상한. 원문은 "incrementally increasing the number of robots"라고만 서술하고 구체적 최대 대수를 텍스트로 제시하지 않는다(p.7565 부근).
  - Table I(평균 실행 시간)의 구체적 수치. 표 형태로만 존재하며 추출 텍스트에 숫자 값이 남아 있지 않다.
  - 각 실험의 반복 횟수와 분산·신뢰구간. 원문에 다중 시드 또는 반복 실행에 대한 언급이 없다.

## 4. 우리 연구와의 구조적 차이

- **중앙 집중 대 분산.** Hermes는 N개 Agent가 1개 Edge-Server에 지도를 업로드하는 구조다(p.7557). CSA의 relay 기능(p.7561)으로 일부 데이터가 Agent 간 한 홉을 거칠 수 있지만 최종 전역 병합은 여전히 Edge-Server에서 이뤄진다. 저자들은 Related Work에서 완전 분산 Swarm-SLAM을 "전역 조율자가 없어 매핑 정확도가 낮아진다"고 명시적으로 비판한다(p.7556) — 즉 이 논문은 중앙집중 구조를 정확도상 더 낫다고 보는 입장이다. 우리 연구는 중앙 서버가 전혀 없고, 통신 연결 성분(connected component) 내에서만 로봇별 믿음 지도를 병합한다. Hermes가 다루지 않는 지점은 서버 장애에 대한 복원력과 연결성이 수시로 바뀌는 상황에서의 재병합이다.
- **무엇을 줄이는가.** Hermes는 전송할 지도 콘텐츠 자체를 선별·압축한다 — KF 엔트로피 임계값(p.7558), LM 정보이득 기반 MILP 희소화(p.7558-7559), KF 트리밍 MILP(p.7560)를 대역폭에 연동해 "무엇을 보낼지"를 최적화한다. 우리 연구는 지도 콘텐츠를 선별 압축하지 않고 믿음 지도 델타를 그대로 패킷 분할해 보내며, 대신 로봇이 "어디로 갈지"(목표 선택)와 조율 방식을 바꿔 재방문·충돌·결정 수를 줄임으로써 통신 수요 자체를 낮춘다. 두 연구는 같은 "통신 제약" 문제의 서로 다른 계층 — 보낼 콘텐츠의 선별 대 콘텐츠를 만들어내는 행동의 선택 — 을 다룬다.
- **목표 선택 여부.** 원문 14쪽 전체(Abstract, Introduction, Background, System Modeling, Methods, Implementation, Evaluation, Case Studies, Conclusion)를 통독했으나 경로 계획, 탐사 목표, 프론티어 선택에 관한 언급이 단 한 곳도 없다. Hermes는 로봇이 이미 주어진 경로로 이동한다는 것을 전제하고 "무엇을 전송할지"만 결정하는 순수 데이터 전송 계층 기법이다. 로봇이 어디로 이동할지를 결정하는 메커니즘은 이 논문의 범위에 전혀 없다.
- **SLAM 종류.** Hermes는 ORB-SLAM3 기반 시각 SLAM으로 구현됐다(p.7561, Section V). 키프레임과 랜드마크(특징점) 구조를 다루는 연속 공간 포즈 추정 문제다. 우리 연구는 2D 점유 격자 기반 능동 SLAM으로 시각 특징점이 전혀 없고, 격자 셀 단위의 이산 믿음 지도 델타가 전송 대상이다. 전송되는 데이터의 본질적 구조부터 다르다.
- **학습 여부.** 원문 전체에 강화학습, 신경망, 학습된 정책이라는 표현이 등장하지 않는다. 핵심 메커니즘은 (i) Shannon 이미지 엔트로피 임계값 규칙(KF 지정), (ii) 로그-행렬식 정보이득과 submodularity 증명에 기반한 두 단계 MILP(LM 희소화·KF 트리밍), (iii) 이를 Gurobi 상용 솔버로 매 전송 주기(5초)마다 푸는 비학습(non-learned) 최적화·휴리스틱 시스템이다(p.7558-7561). 우리 연구는 IPPO 기반 학습 정책이 목표를 선택한다.

## 5. 이 논문의 한계

원문에 별도의 "Limitations" 절이나 "Future Work" 절은 없다. Conclusion(Section VIII, p.7566-7567)도 성과 요약 한 단락뿐이며 한계를 자체적으로 적시하지 않는다. 따라서 아래는 저자가 직접 밝힌 것이 아니라 **추정**이다.

- **추정.** 시각 SLAM(카메라) 의존. ORB-SLAM3 프런트엔드를 쓰므로 질감이 있는 시각 환경과 카메라 센서가 필요하며, 라이다 전용이나 질감이 부족한 환경에는 그대로 적용하기 어렵다.
- **추정.** 에지 서버 단일 의존. CSA가 relay를 허용하지만 전역 병합 자체는 여전히 Edge-Server 하나에 집중되어 있다. 서버 장애나 서버까지의 경로 전체 단절 시 시스템이 어떻게 동작하는지는 원문에서 다루지 않는다.
- **추정.** MILP를 상용 솔버(Gurobi)로 매 5초마다 풀어야 하므로, LM·KF 수가 더 커지는 대규모 환경에서의 계산 확장성은 Table I의 평균 실행 시간 수치(추출 텍스트에는 값이 남아 있지 않음, 미확인) 이상으로는 원문에서 정량적으로 다루지 않는다.
- **원문 근거 있음(저자가 스스로 비판한 것은 아니지만 명시적 서술).** 저자들은 완전 분산 설계(Swarm-SLAM)를 "전역 조율자 부재로 정확도가 낮다"고 지적하며(p.7556) 중앙집중 구조를 택했다. 이는 저자들이 인지한 트레이드오프이지만, 역으로 중앙집중 구조가 가지는 단일 장애점 문제에 대한 논의는 원문에 없다.

이 한계들은 우리 연구의 기여 여지와 직접 연결된다. 우리는 서버 없는 분산 병합을 택함으로써 Hermes가 비판한 "전역 조율자 부재로 인한 정확도 저하"를 정면으로 감당해야 하는 입장이지만, 동시에 Hermes가 다루지 않는 단일 장애점 회피와 연결성 변화 대응이라는 축에서 차별점을 가질 수 있다.

## 6. 우리 Research Gap 주장에 대한 판정

[[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261110_tmc_related_work_and_positioning|20261110_tmc_related_work_and_positioning]] §4.7이 특정한 빈틈은 "패킷 분할·큐·ACK·재전송이 실제로 동작하는 전송 계층 안에서, 학습된 목표 선택 정책이 비학습 규칙보다 결정을 더 많이 쓰는 구간을 재현하고 그 손실을 목표 선택 성분과 조율 성분으로 분리 계측하는 것"이다.

**선점되지 않았다.** Hermes는 §4절에서 정의한 핵심 전제인 "목표 선택(어디로 갈지)"을 전혀 다루지 않는다 — 4절에서 확인했듯 원문 14쪽 어디에도 경로 계획이나 탐사 목표 결정이 등장하지 않는다. 또한 학습을 전혀 쓰지 않는 수작업 최적화·휴리스틱 시스템이므로, "학습된 정책의 결정 낭비를 조율 성분과 목표 선택 성분으로 분리 계측"하는 우리의 핵심 주장과 기술적으로 겹치는 지점이 없다. 통신 모델도 Hermes는 실제 하드웨어(4G IoT 라우터, WiFi Direct, SD-WAN)에서 측정한 대역폭 제한이고, 우리처럼 MTU 분할·FIFO 큐·ACK·재전송을 명시적으로 모델링한 패킷 수준 시뮬레이션은 아니다.

**부분적으로 겹치는 지점.** 문제 동기(motivation) 서술 수준에서는 겹친다. Hermes의 Abstract(p.7554)가 제시하는 "동시 업로드로 인한 망 혼잡이 핵심 정보 손실·갱신 지연·지도 불일치로 이어진다"는 문장은 우리 Introduction이 쓰려는 동기 문장과 본질적으로 같은 주장이다. 이는 결함이 아니라 예상된 것이다 — 바로 이 때문에 [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261110_tmc_venue_citations|20261110_tmc_venue_citations]]가 이 논문을 TMC venue 정합성의 1순위 인용 후보로 지목했다. 다만 이 겹침을 정직하게 인정해야 한다. 우리 Introduction이 "통신 제약이 다중 로봇 지도 작성의 품질을 떨어뜨린다"는 문제 제기를 우리만의 독창적 관찰로 과장해서는 안 되며, Hermes를 그 문제 제기의 TMC 선례로 인용하고 우리의 기여는 그다음 질문(그 제약 아래에서 학습된 목표 선택이 왜, 어떻게 실패하는가)에 있다고 명확히 좁혀야 한다.

종합하면, 우리가 메우려는 구체적 빈틈(패킷 수준 전송 계층 + 학습 기반 목표 선택 + 조율 성분 분리 계측)은 Hermes에 의해 선점되지 않았다. 다만 "대역폭 제약이 협력 SLAM의 지도 품질을 떨어뜨린다"는 1단계 동기 주장은 Hermes가 TMC에서 이미 정립한 문제의식이므로, 우리 Introduction에서 이를 우리만의 새로운 관찰처럼 쓰지 않아야 한다.

## 7. 관련 문서

- [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261110_tmc_venue_citations|20261110 TMC venue citations]] — 이 논문을 Introduction 인용 1순위로 지목한 조사 문서(§4.2).
- [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261110_tmc_related_work_and_positioning|20261110 TMC related work and positioning]] — 우리 Research Gap 주장(§4.7)과 비교표(표 1, 표 2)가 담긴 문서.
- [[projects/MA-SLAM-Goal-Selection/docs/reference/Sun_2024_Dynamic_Size_Message_Scheduling|Sun 2024, DSMS]] — 같은 TMC 게재, 통신 압축을 학습으로 다루는 가장 가까운 비교 논문(§4.4 군집).
- [[projects/MA-SLAM-Goal-Selection/docs/reference/LozanoCuadra_2025_GAT_MARL_Lunar_DTN|Lozano-Cuadra 2025, GAT-MARL]] — 패킷 수준 버퍼·큐 모델을 쓰는 학습 기반 라우팅 비교 논문.
- [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-174_rule-overlay-diagnosis_20261110-125800+0900|TASK-174]] — 우리 측 조율 규칙 오버레이 수치(§4.7에서 인용하는 자기 수치의 출처).
