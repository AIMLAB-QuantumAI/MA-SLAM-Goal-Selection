---
title: "TMC 투고용 관련 연구 비교표, Research Gap, 포지셔닝"
date: 2026-11-10
type: research_proposal
project: MA-SLAM-Goal-Selection
task: TASK-177
tags:
  - related-work
  - positioning
  - TMC
  - comparison-table
---

# TMC 투고용 관련 연구 비교표와 차별성 정리

작성일: 2026-11-10. 이 문서는 원고 작성을 위한 **제안 문서**이며 새 실험 결과를 주장하지 않는다. 코드, 노트북, 기존 `runs/`, `results/`, 원고 `.tex`는 건드리지 않았다.

본 연구의 수치는 모두 이미 저장된 산출물과 `docs/research/log/`의 TASK-162부터 TASK-174까지의 기록에서 가져왔다. 선행 연구의 사실관계는 가능한 한 `C:/AIMLAB/thesis/raw/`의 원문 추출본에서 직접 재확인했고, 원문에서 확인하지 못한 항목은 본문과 표에서 **미확인**으로 표기했다. 2차 자료인 `docs/reference/` 노트에만 근거한 항목도 그렇게 구분했다.

관련 문서: 고장 로봇 중계 재활용 쪽의 경계와 반대 근거는 [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261102_related_work_boundary_winfield|20261102 Winfield 경계 문서]]에 따로 정리돼 있다. 이 문서는 그 문서를 대체하지 않고, 통신 제약과 목표 선택 쪽의 비교표를 담당한다.

---

## 1. 비교표의 평가축 정의

표를 읽는 사람이 각 칸을 검증할 수 있도록 축의 뜻을 먼저 고정한다. 본 연구에만 유리한 축을 만들지 않기 위해, **우리가 가지지 못한 것(실기 로봇, 실제 무선 측정, 다중 시드 신뢰구간, 보류 지도 평가)도 네 개 축으로 넣었고 우리 칸에는 "없음"을 그대로 적었다**(`C:/AIMLAB/.claude/rules/paper_writing_rules.md` 5.3절의 편향 금지 조항).

| 축 | 정의와 판정 기준 |
|---|---|
| 통신 모델 충실도 | 세 등급으로 나눈다. (가) 이상적: 통신 비용과 지연이 없거나 완전 통신을 가정. (나) 반경 또는 윈도우 제한: 거리, 가시선, 일정, 바이트 예산으로 교환량을 제한하지만 패킷 단위 사건은 없음. (다) 패킷 수준: 분할, 큐, 손실 또는 재전송 중 하나 이상이 실제로 동작 |
| 로봇 수 | 평가에 실제로 투입된 수. 시뮬레이션과 실기를 분리해 적는다 |
| 지도 또는 환경 출처 | 합성 생성, 실제 건물 스캔, 물리 시뮬레이터 중 어디서 왔는지 |
| 실기 로봇 검증 | 실제 하드웨어 위에서 제안 기법을 돌렸는지 |
| 실제 무선 측정 | 실제 RF 채널의 처리량, 손실, 지연을 측정해 모델에 반영했는지 |
| 학습 여부와 알고리즘 | 정책 또는 통신 결정을 학습하는지, 어떤 알고리즘인지 |
| 조율 메커니즘 | 로봇 사이 목표 중복이나 통로 간섭을 다루는 명시적 장치가 있는지 |
| 고장 감내 | 로봇의 구동 정지, 노드 상실, 적대적 노드를 실험으로 다루는지 |
| 반복과 불확실성 보고 | 독립 반복 횟수와 분산, 표준편차, 신뢰구간 중 무엇을 보고하는지 |
| 보류 지도 평가 | 학습이나 설계에 쓰지 않은 지도 집합에서 성능을 보고했는지 |

---

## 2. 표 1. 문제 설정과 통신 모델

| 연구 | 통신 모델 충실도 | 로봇 수(시뮬 / 실기) | 지도 또는 환경 출처 | 실기 로봇 | 실제 무선 측정 |
|---|---|---|---|---|---|
| **본 연구(2026-11-10 상태)** | **(다) 패킷 수준.** 실제 직렬화 바이트, MTU 분할(fragment 헤더 12바이트), FIFO 큐와 용량 초과, 전송률 기반 송신 지연, ACK와 최대 3회 재전송(최초 포함 4회 시도), 재조립이 지도 델타에 적용된다. 단 네 가지 제한이 있다. tick과 초의 변환이 정의돼 있지 않고, 전송 tick이 결정 또는 미세 이동과 일대일이 아니며, 고장 사실과 이웃 정보는 즉시 전달되고, coverage와 보상은 관찰자용 전역 지도로 계산된다 | **16 / 0** | 합성 산업 지도 3종(office, factory, logistics), 160×240셀, 0.4 m/셀 | **없음** | **없음** |
| Sun 2024, DSMS | (나) 중앙 스케줄러가 총 바이트 예산 B를 나눠 준다. 실험은 B=64. 패킷 헤더, 큐, 손실, 재전송은 없음 | 4(포식자) 및 3(협력 내비) / 0 | 다중 에이전트 파티클 환경(지도 아님) | 없음 | 없음 |
| Ma 2024, Privileged RL | (나) 고정 크기 학습 메시지로 교환량을 제한. 상시 통신을 전제하고 간헐 통신은 저자들이 향후 과제로 남겼다 | 학습 4, 평가 8까지 / 0 | 100 m × 100 m 실내 지도 집합 | 없음 | 없음 |
| Chiun 2025, MARVEL | **(가) 완전 통신 가정**(원문 "We also assume perfect communication") | 4 / 3(Crazyflie 2.1, 4 m 실내) | 시뮬레이터 생성 지도, 최대 90 m × 90 m | 있음 | 없음 |
| Pongsirijinda 2025, MEF-Explore | (나) 2계층. 상시 저속으로 좌표만 공유하고 근접 시 고속으로 지도를 병합. 패킷 단위 사건은 미확인 | 2에서 5 / 있음(대수 미확인) | 시뮬레이션 지도와 실기 환경 | 있음 | 미확인 |
| Rossano 2026, MACE | (나) 가시선 통신과 적응형 통신 윈도우. 저자들이 전파 모델을 가시선 또는 원판으로 단순화했다고 밝힌다 | 3 / 0 | 공개 환경 4종(미로 250×250 m, 터널 500×350 m, 변형 터널, 도시 600×500 m) | 없음 | 없음 |
| Jamwal 2026, PPI와 멀티홉 | (나) 15 m 가시선 범위, 저대역폭 위치 공유에 멀티홉 계획 전파를 더함. 패킷 단위 사건은 미확인 | 5(표), 12(그림) / 3(TurtleBot3) | 환경 4종(숲, 도시, 터널 등) | 있음 | 미확인 |
| Silva 2025, MRE-CCIC | (나) 간헐 연결을 사전 랑데부 일정으로 처리. 대역폭과 패킷 모델 없음 | 3(Gazebo Pioneer) / 0 | Gazebo 시뮬레이션 약 65,000 m² | 없음 | 없음 |
| Tian 2025, MoRoCo | (나) 제한 통신에서 지연 한도 백본을 보장. 대역폭과 패킷 모델은 미확인 | 8과 운영자 2명(그림 1), 서론은 10대 이상과 운영자 3명 언급 / 4와 운영자 2명 | office와 지하 공동 시뮬, 실내 하드웨어 | 있음 | 미확인(ad hoc 네트워크 장치 사용) |
| Lozano-Cuadra 2025, GAT-MARL | (다) 패킷 수준 자체 시뮬레이터. 용량 B의 버퍼, FIFO 큐, 가득 차면 가장 오래된 패킷 폐기, 복제 없음. MAC 경합, 헤더, 재전송은 미확인 | 3(본선), 5와 10(확장) / 0 | 달 표면 시나리오, 이동 경로는 사전 고정 웨이포인트 | 없음 | 없음 |
| Yao 2026, RAG | (나) 제한 통신에서 분산 탐욕 라운드를 돌리고 라운드당 1/2 근사를 보장. 패킷과 큐 모델 없음 | 5 / 0 | 고충실도 지상 로봇 시뮬과 그리드월드 | 없음 | 없음 |
| Simmons 2000 | **(가) 중앙 실행기로 전역 통신 전제** | 시뮬 가변(1에서 3 비교) / 3 | 실제 실내 62 m × 43 m 지도와 무작위 생성 시뮬 지도 | 있음 | 없음 |
| Nettleton 2003 | (나) 임의 지연과 대역폭 제한을 가정하고 주기당 특징점 5개만 보내는 상수 시간 통신. 채널 필터와 공분산 교차로 이중 계산을 막는다. 패킷, 큐, 재전송은 모델에 없음 | 100(특징 100개, 1500 m × 1500 m) / 0 | 특징점 기반 추상 환경 | 없음 | 없음 |

### 표 1을 읽는 법

통신 충실도 (다) 등급은 본 연구와 Lozano-Cuadra 2025 둘뿐이다. 다만 **Lozano-Cuadra가 우리보다 앞서는 축이 있다**. 그쪽은 버퍼 포화와 패킷 폐기를 다루고 3대에서 학습한 정책을 10대 150개 미관측 시나리오에 재학습 없이 적용해 고유 전달률 97.5%를 보고했다. 우리는 보류 지도를 한 번도 열지 않았다.

**로봇 수만 보면 Nettleton 2003이 100대로 우리보다 크다.** 우리의 16대는 패킷 수준 전송과 격자 지도 병합을 함께 켠 상태의 규모라는 점에서 의미가 있지만, "가장 큰 규모"라는 주장은 할 수 없다.

---

## 3. 표 2. 방법과 평가의 엄밀성

| 연구 | 학습 여부와 알고리즘 | 조율 메커니즘 | 고장 감내 | 반복과 불확실성 보고 | 보류 지도 평가 |
|---|---|---|---|---|---|
| **본 연구(2026-11-10 상태)** | 있음. IPPO와 행동 마스크. 학습 시점 탐색 기구는 ensemble_ucb와 mean_only | **학습에는 없음.** 동결 체크포인트에 사후 오버레이로 규칙 A(목표 양보)와 규칙 B(통로 우선권)만 측정 | **없음.** `fault_preset='none'`, `relay_policy='none'` | **학습 시드 1개(seed 7, 보강 중), 평가 3에피소드(지도 3종 × 시드 20000에서 20002, 반복 없음), 신뢰구간 없음.** 부호 일관성 6쌍 중 6쌍만 근거로 제시 | **없음.** 평가에 쓴 3종이 체크포인트 선택에 쓰인 validation이다. 공개 지도 라이브러리는 분할만 준비하고 미개봉 |
| Sun 2024, DSMS | 있음. MADDPG 중앙 비평자와 Gumbel-Softmax 스케줄러, 이산 푸리에 변환 압축 | 통신 대역폭 배분 자체가 조율. 이동 간섭 조율은 없음 | 없음 | 서로 다른 시드 5개 평균, 학습 곡선으로 분산 제시 | 미확인(학습과 평가가 같은 시나리오) |
| Ma 2024, Privileged RL | 있음. 특권 비평자와 통신 학습 결합 DRL | 암묵적. 학습 메시지와 관성 보상으로 분산 유도 | 없음 | 미확인 | 미확인 |
| Chiun 2025, MARVEL | 있음. 그래프 어텐션 기반 MARL(중앙 학습 분산 실행) | 정보 주도 행동 프루닝과 가이드포스트. 완전 통신 하의 암묵 조율 | 없음 | 평균과 표준편차 보고 | **있음.** 미관측 지도 100개로 평가 |
| Pongsirijinda 2025, MEF-Explore | 없음. 엔트로피 필드 휴리스틱 | 엔트로피 필드 분산 유도와 지속 시간 적응형 목표 할당 | 없음 | 다중 trial 평균(반복 수는 미확인) | 미확인 |
| Rossano 2026, MACE | 없음. 차량 오리엔티어링 문제 롤아웃 휴리스틱 | 통신 윈도우 일정과 우회 비용 기반 분기 | 없음 | **다중 trial의 평균, 최솟값, 최댓값과 최악 25% 분리 보고**(반복 수는 미확인) | 해당 없음(학습 없음) |
| Jamwal 2026, PPI와 멀티홉 | 없음. 분산 몬테카를로 트리 탐색 | 확률적 동료 의도 맵으로 정보 이득 감쇄, 멀티홉 계획 전파 | 없음 | **10회 독립 실행 평균, 시드 일치 비교** | 미확인 |
| Silva 2025, MRE-CCIC | 없음. 혼합 정수 선형 계획과 여유 시간 추적 | 랑데부 일정과 여유 시간 마진 기반 복귀 | **없음.** 저자들이 임무 중 이상이 없는 정상 작동을 전제라고 밝힌다 | 미확인 | 해당 없음 |
| Tian 2025, MoRoCo | 없음. 그래프 분해와 합성 | 공동 휠 조율 그래프와 분산 분리 후 재합류 | 없음(운영자 개입 처리 중심) | 미확인 | 미확인 |
| Lozano-Cuadra 2025, GAT-MARL | 있음. 그래프 어텐션 MARL(모델 188 KB) | 라우팅 결정만. 이동 목표를 바꾸지 않는 수동적 통신 | 없음 | 몬테카를로 시뮬레이션(반복 수와 분산 보고는 미확인) | **있음.** 3에서 5대로 학습한 정책을 10대 150개 미관측 시나리오에 적용 |
| Yao 2026, RAG | 없음. 분산 서브모듈러 최적화 | 분산 탐욕 라운드 동기화 | 없음 | **10회 쌍체 그리드월드 절제** | 미확인 |
| Simmons 2000 | 없음. 효용 U = A - beta·L과 히스테리시스 비율 0.85 | **중앙 그리디 할당, 중복 영역 이득 감쇄, 히스테리시스로 목표 진동 억제** | 없음 | 로봇 수마다 시뮬 10회, 다른 조건은 무작위 지도 10개에 각 1회 | 해당 없음 |
| Nettleton 2003 | 없음. 정보 필터 분산 SLAM | 전송 대상 선별만. 목표 조율은 없음 | 없음 | 미확인 | 해당 없음 |

### 표 2를 읽는 법

**조율 메커니즘 축에서 우리는 고전 연구보다 뒤에 있다.** Simmons 2000은 2000년에 이미 히스테리시스 비율 0.85로 목표 진동을 억제했고, 우리는 2026년에 학습 정책이 같은 종류의 진동에 빠지는 것을 발견해 사후 규칙으로 막았다. 이 사실을 숨기지 않고 쓰는 것이 원고의 신뢰도에 유리하다. 우리 쪽의 차이는 "진동을 억제했다"가 아니라 "학습 정책에서 진동이 결정 효율 손실의 어느 몫을 차지하는지 분리 계측했다"는 데 있다.

**반복과 불확실성 보고 축에서 우리는 표의 13개 행 중 가장 약하다.** Jamwal 2026과 Yao 2026은 10회 독립 반복을, Sun 2024는 5시드를, MACE는 최악 25%까지 분리 보고한다. 우리는 평가 3에피소드에 반복이 없어 신뢰구간을 계산할 수 없다. 이 칸은 원고 투고 전에 반드시 메워야 하는 축이다.

**보류 지도 축에서도 우리는 뒤에 있다.** MARVEL은 미관측 지도 100개, Lozano-Cuadra는 미관측 시나리오 150개로 평가했다. 우리 저장소에는 공개 지도 라이브러리의 분할이 이미 준비돼 있다(HouseExpo 학습 180, validation 39, test_id 37, KTH 실제 건물 14, IPA 평면도 49, Arena 산업 시뮬 10). 분할 파일과 카탈로그는 있지만 본선 학습은 합성 지도로 돌렸고 보류 분할은 열지 않았다.

---

## 4. Research Gap

저자별 나열을 피하고 방법론 군집별로 서술한다(`C:/AIMLAB/.claude/rules/paper_writing_rules.md` 5.3절).

### 4.1 정보 이득 기반 능동 SLAM 계열

점유 격자의 엔트로피 감소량과 경로 비용을 효용으로 묶어 다음 목표를 고르는 계열이 이 문제의 기준선을 만들었다. 단일 로봇에서는 궤적 엔트로피와 지도 엔트로피를 분해해 탐색과 루프 종료를 하나의 효용 안에서 절충하는 수식 체계가 정립됐고, 다중 로봇으로 넘어오면 중앙 실행기가 중복 영역의 기대 이득을 감쇄하고 히스테리시스로 목표 진동을 막는 조율이 추가됐다. 저대역폭 쪽에서는 지도 공분산 전체를 보내는 이차 복잡도를 정보 필터와 공분산 교차로 피하고, 주기마다 정보 이득이 큰 특징점 몇 개만 골라 보내는 상수 시간 통신이 제시됐다. 이 계열은 중앙 조율자나 전역 통신을 전제하거나, 통신을 바이트 예산과 전송 주기로만 추상화한다. 패킷이 분할되고 큐에서 밀리고 ACK가 늦어 재전송되는 사건이 목표 선택의 품질을 바꾸는 경로는 모델에 없다. [[projects/MA-SLAM-Goal-Selection/docs/reference/simmons_2000_coordination_multi_robot_exploration|Simmons 2000]], [[projects/MA-SLAM-Goal-Selection/docs/reference/stachniss_2005_information_gain_rbpf_exploration|Stachniss 2005]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Nettleton_2003_Decentralised_SLAM|Nettleton 2003]]

### 4.2 조합 최적화와 시장 기반 할당 계열

목표를 작업으로 보고 할당 문제로 환원하는 계열은 문제의 계산 난이도를 정확히 규정했다. 분류 체계는 즉시 할당이 다항 시간 할당 문제로 환원되고 시간 확장 할당은 강한 NP 난해가 됨을 보였으며, 경매와 합의를 번갈아 돌리는 알고리즘은 연결 네트워크에서 충돌 없는 할당으로의 수렴과 전역 최적의 1/2 보장을 증명했다. 최근에는 고정 입찰 규칙을 학습된 입찰 정책으로 바꾸거나, 공정성 균형을 보상 성형으로 주입하거나, 통신 반경 제약 아래 협상과 실행을 교차 진행하는 변형이 나왔다. 이 계열의 공통 비용은 합의 메시지다. 입찰과 낙찰을 여러 라운드 교환해야 하므로 프론티어가 매 결정마다 생성되고 소멸하는 능동 SLAM에서는 라운드 대기와 전송량이 함께 늘고, 저자들 스스로 팀 규모 확장과 통신 오버헤드를 한계로 적는다. [[projects/MA-SLAM-Goal-Selection/docs/reference/Gerkey_2004_MRTA-Taxonomy|Gerkey 2004]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Choi_2009_CBBA-Consensus-Auctions|Choi 2009]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Dias_2006_Market-Coordination-Survey|Dias 2006]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Rodriguez_2026_Learned-Auction-Consensus|Rodriguez 2026]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Liu_2025_DISPATCH-Fair-Assignment|Liu 2025]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Liu_2026_CCOPI_Online_Task_Allocation|Liu 2026]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Yao_2026_Mobility-Budget-Submodular-Exploration|Yao 2026]]

### 4.3 통신 제약을 일정과 윈도우로 다루는 스케줄링 계열

연결이 끊기는 것을 전제로 두고 언제 다시 만나 정보를 합칠지를 설계하는 계열이다. 혼합 정수 계획으로 랑데부 일정을 세우고 남은 여유 시간이 복귀 시간보다 작아지는 순간 탐색을 멈추는 방식, 통신 지점 복귀의 우회 비용과 경로상 프론티어 이득을 함께 평가해 통신을 적극 시도할지 결정하는 방식, 지연 한도를 보장하는 백본 위에서 팀을 분리하고 다시 합치는 방식, 상시 저속으로 좌표만 보내고 근접할 때만 지도를 병합하는 2계층 방식이 있다. 이 계열은 통신 제약을 정면으로 다루지만 세 가지가 비어 있다. 첫째, 거의 모두 학습을 쓰지 않는다. 둘째, 평가 규모가 2대에서 5대에 머물고 저자들이 조합 복잡도 때문에 더 큰 팀에서 실행 불가능해진다고 밝힌다. 셋째, 제약을 거리, 가시선, 일정으로 표현하므로 분할된 패킷이 큐에서 대기하다 ACK 시한을 넘겨 재전송되는 사건이 믿음 지도의 갱신 시점을 미루는 경로는 없다. [[projects/MA-SLAM-Goal-Selection/docs/reference/Silva_2025_Intermittent_Rendezvous_MRE|Silva 2025]], [[projects/MA-SLAM-Goal-Selection/docs/reference/rossano_2026_mace_adaptive_communication_windows|Rossano 2026]], [[projects/MA-SLAM-Goal-Selection/docs/reference/tian_2025_moroco_topology_adaptive_coordination|Tian 2025]], [[projects/MA-SLAM-Goal-Selection/docs/reference/pongsirijinda_2025_mef_explore_entropy_field_duration_adaptive|Pongsirijinda 2025]]

### 4.4 통신량을 학습으로 압축하는 다중 에이전트 강화학습 계열

교환할 내용을 사람이 정하지 않고 학습시키는 계열이다. 효용 스칼라를 중앙 스케줄러에 모아 바이트 예산을 가변 배분하고 주파수 영역에서 메시지를 잘라 보내는 방식, 믿음 지도를 고정 크기 잠재 벡터로 인코딩해 전역 지도 공유 대비 통신량을 99.2% 줄이면서 이동 거리 증가를 2.4%로 억제한 방식, 버퍼와 큐를 가진 패킷 수준 시뮬레이터에서 복제 없는 전달 정책을 학습한 방식, 시야각 제약 아래 그래프 어텐션으로 관측점과 방향을 함께 고르는 방식이 있다. 이 계열에서 두 가지가 비어 있다. 첫째, 채널 가정이 관대하다. 완전 통신을 명시적으로 가정하거나, 상시 통신을 전제하고 간헐 통신을 저자들이 향후 과제로 남긴다. 둘째, 통신을 학습한 쪽은 이동 목표를 바꾸지 않고(라우팅만 최적화하고), 이동 목표를 학습한 쪽은 통신을 이상적으로 둔다. 통신 성분과 목표 선택이 같은 정책 안에서 서로를 제약하는 설정에서 학습 정책이 비학습 규칙에 지는 구간과 그 원인 분해는 이 계열에서 보고되지 않았다. [[projects/MA-SLAM-Goal-Selection/docs/reference/Sun_2024_Dynamic_Size_Message_Scheduling|Sun 2024]], [[projects/MA-SLAM-Goal-Selection/docs/reference/ma_2024_privileged_rl_bandwidth_limited_exploration|Ma 2024]], [[projects/MA-SLAM-Goal-Selection/docs/reference/LozanoCuadra_2025_GAT_MARL_Lunar_DTN|Lozano-Cuadra 2025]], [[projects/MA-SLAM-Goal-Selection/docs/reference/chiun_2025_marvel_constrained_fov_marl_exploration|Chiun 2025]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Zhu_2026_Dual-Attention-HGNN-Search|Zhu 2026]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Yuan_2026_CommHG-Heterogeneous-Task-Allocation|Yuan 2026]]

### 4.5 고장 감내와 중계 계열

간헐 통신에서 합의와 대형을 유지하거나 적대적 노드를 격리하는 계열이다. 시간 적분 관점의 연결성 조건으로 매 시점 연결이 끊겨도 주기 안에 정보 경로가 형성되면 수렴을 보장하는 이론, 잔차 기반 분산 관측기로 악의적 노드를 격리하는 구조, 대수적 연결성과 측정 혁신을 함께 보는 적응형 이벤트 구동 통신이 있다. 이 계열은 고장과 공격을 **배제하고 격리하는** 방향이며 선형 또는 저차 합의 동역학을 다룬다. 격자 지도 작성, 프론티어 선택, 이산 목표 결정을 포함하지 않는다. 고장 로봇을 정적 중계로 재활용하는 쪽의 선행 연구와 반대 근거는 별도 문서에 정리했고, 그 문서의 결론은 "통신을 유지하는 정지 고장이 항상 유리하다고 주장해서는 안 된다"는 것이다. **본 연구는 아직 고장과 중계를 실험하지 않았으므로 이 군집에 대한 차별성은 현재 주장할 수 없다.** [[projects/MA-SLAM-Goal-Selection/docs/reference/Bahrami_2024_Resilient_Cooperation_Intermittent_Comm|Bahrami 2024]], [[projects/MA-SLAM-Goal-Selection/docs/reference/Tasooji_2025_Fault_Tolerant_Cooperative_Localization|Tasooji 2025]], [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261102_related_work_boundary_winfield|Winfield 경계 문서]]

### 4.6 학습 시점과 추론 시점의 탐색 활용 계열

고착과 반복을 다루는 일반 기구들이다. 밀도 모델에서 의사 계수를 끌어내 방문 빈도를 일반화하는 방식, 유망 상태로 결정론적으로 복귀한 뒤 탐색을 시작해 탈선을 피하는 방식, 사이클 이력에 벌점을 누적하는 방식, 열등한 안정점을 여러 라운드로 불안정화하는 방식, 신뢰도 비율로 커밋 길이와 선택 방식을 바꾸는 방식, 소프트맥스 정책의 엔트로피 변화가 로그 정책과 이득의 공분산으로 결정된다는 분석, 저신뢰도에서 결정을 백업 전문가에게 위임하는 방식이 있다. 이 계열은 단일 에이전트 완전 관측 환경이나 분류 문제에서 만들어졌다. 16대가 대역폭 제한 아래 각자의 믿음 지도로 비동기 결정하는 환경에서 어떤 기구가 작동하고 어떤 기구가 작동하지 않는지는 이 계열이 다루지 않는다. **우리는 그 검증을 실제로 했고, 추론 시점 패치 5종이 전부 실패했다는 음의 결과를 가지고 있다.** [[projects/MA-SLAM-Goal-Selection/docs/reference/bellemare_2016_unifying_count_based_exploration|Bellemare 2016]], [[projects/MA-SLAM-Goal-Selection/docs/reference/ecoffet_2019_go_explore|Ecoffet 2019]], [[projects/MA-SLAM-Goal-Selection/docs/reference/wagner_2023_cyclophobic_reinforcement_learning|Wagner 2023]], [[projects/MA-SLAM-Goal-Selection/docs/reference/tao_2026_breakthrough_suboptimal_stable_point|Tao 2026]], [[projects/MA-SLAM-Goal-Selection/docs/reference/patel_2023_confidence_controlled_exploration|Patel 2023]], [[projects/MA-SLAM-Goal-Selection/docs/reference/cui_2025_entropy_mechanism_rl|Cui 2025]], [[projects/MA-SLAM-Goal-Selection/docs/reference/yan_2024_entropy_perspective_adazero|Yan 2024]], [[projects/MA-SLAM-Goal-Selection/docs/reference/madras_2017_predict_responsibly_learning_to_defer|Madras 2017]], [[projects/MA-SLAM-Goal-Selection/docs/reference/zhang_2025_optimistic_epsilon_greedy|Zhang 2025]], [[projects/MA-SLAM-Goal-Selection/docs/reference/haarnoja_2018_soft_actor_critic|Haarnoja 2018]], [[projects/MA-SLAM-Goal-Selection/docs/reference/summary_confidence_adaptive_selection|신뢰도 적응 선택 종합]]

### 4.7 우리가 메우는 빈틈(좁은 특정)

위 여섯 군집을 겹쳐 보면 다음 세 문장으로 좁혀진다.

> 패킷 분할, 큐, ACK, 재전송이 실제로 동작하는 전송 계층 안에서만 로봇별 믿음 지도가 병합되는 16대 능동 SLAM 설정에서, 학습된 목표 선택 정책이 비학습 프론티어 규칙보다 결정을 11배 많이 쓰는 구간을 재현하고 그 손실을 목표 선택 성분과 조율 성분으로 분리 계측한 보고를, 본 프로젝트가 자산화한 44편 범위에서는 찾지 못했다. 통신을 학습으로 압축하는 계열은 완전 통신 또는 상시 통신을 전제하고 간헐 통신을 향후 과제로 남기며, 통신 제약을 정면으로 다루는 스케줄링 계열은 학습을 쓰지 않고 평가 규모가 2대에서 5대에 머문다. 본 연구가 메우려는 빈틈은 그 교차점, 곧 전송 계층을 켠 상태에서 학습 정책의 결정 낭비 중 조율 성분이 어느 정도인지 분리해 보이고, 그 성분을 재학습 없이 경량 규칙으로 회수한 뒤 남은 목표 선택 성분을 다음 과제로 명시하는 것이다.

이 주장에 쓸 수 있는 자기 수치는 다음과 같다. 결정당 거부된 이동이 15.59회에서 0.00회가 되고 결정 수가 220.0회에서 134.7회로 줄었으며(`ensemble_ucb` 3시드 평균), 탐색률은 0.9520에서 0.9516으로 유지됐다. `mean_only`는 19.29에서 0.00, 201.7에서 139.3이고 탐색률은 0.9513에서 0.9533이다. 다만 결정 수는 여전히 비학습 기준선 51.0회의 2.6배에서 2.7배다([[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-174_rule-overlay-diagnosis_20261110-125800+0900|TASK-174]]).

### 4.8 쓰지 말아야 하는 표현

- **"최초" 또는 "유일"을 쓰지 않는다.** 44편 범위에서 반증을 찾지 못한 것과 선행 연구가 없다는 것은 다르다. 특히 Lozano-Cuadra 2025가 버퍼와 큐를 가진 패킷 수준 모델에서 학습 정책을 돌렸고, Nettleton 2003이 100대 규모를 다뤘고, Simmons 2000이 목표 진동 억제를 이미 제시했다.
- **"충돌을 0으로 만들었다"를 단독으로 인용하지 않는다.** 규칙 B는 미세 이동 전에 칸을 예약하므로 중앙 해결기가 거부할 거리가 사라진다. 거부된 이동이 대기, 후퇴, 밀어내기로 **형태를 바꾼 것**이며 그 양은 규칙 발동 횟수 표에 남는다. 공정한 지표는 결정 수와 보상이다([[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-174_rule-overlay-diagnosis_20261110-125800+0900|TASK-174]] 6.1절).
- **보상 개선폭을 학습에 그대로 외삽하지 않는다.** 오버레이 클래스는 규칙이 작동하기 전에 보상을 계산하므로, 규칙을 학습에 넣으면 보상 회계가 달라진다.
- **초 단위 시간이나 종단간 지연을 주장하지 않는다.** 전송 설정은 tick 단위이고 tick과 초의 변환이 현재 격자 경로에 없다. `ack_timeout=10.0`은 10초가 아니라 전송 tick 10회다([[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-163_network-profile-tick-audit_20261106-232530+0900|TASK-163]] 4.1절).
- **"무손실 지도 동기화"를 주장하지 않는다.** 손실률 0에서도 ACK 지연 때문에 재전송이 발생하며(저장 벤치마크에 227회, 87회), 재전송이 소진되면 상위 계층이 그 델타를 재공지하지 않는다.
- **전송 계층이 모든 정보에 적용된다고 쓰지 않는다.** 고장 사실, 이웃 위치, 보조 특징은 즉시 전달되고 coverage와 보상은 관찰자용 전역 지도로 계산된다.

---

## 5. TMC 포지셔닝

### 5.1 세 가지 심사 요건에 대한 대응

Call for Papers는 인공지능과 기계학습 논문에 세 요건을 요구한다(`C:/AIMLAB/publications/TMC_INIT_MA_SLAM_Goal_Selection__Heonseong_Lee_/Refferene/IEEE_TMC_Call_for_Papers.md` 3절, 77행에서 82행).

**요건 1. 모바일 컴퓨팅 문제에 명확히 기반을 둘 것.**

원고에서 문제를 "강화학습 정책을 개선한다"가 아니라 "대역폭 제한 ad hoc 무선에서 고용량 점유 격자 델타를 나누어 보내는 전송 제약이 이동 로봇의 온라인 목표 결정 품질을 어떻게 떨어뜨리는가"로 세운다. 이것이 Call for Papers의 알고리즘과 프로토콜 설계 항목 중 제한된 대역폭 환경과 간헐적 연결 환경에 직접 대응한다. 쓸 수 있는 구체 설정은 다음과 같다. 해상도 0.4 m/셀, 통신 20 m가 50셀, 센싱 6 m가 15셀, 결정당 이동 2 m가 5셀, 지도 160×240셀, 로봇 16대, 목표 coverage 0.95, 결정 상한 1200회.

**요건 2. 시스템 관점의 비판적 분석(이점, 한계, 자원 오버헤드, 강건성)을 포함할 것.**

이미 측정해 둔 시스템 수치가 있다. 저장 벤치마크의 전송 카운터는 생성 바이트 6,209,562와 고유 전달 바이트 5,456,984, 재전송 227회, 경로 없음 64회와 116회, 재전송 소진 16회와 29회다(세 에피소드 중 한 에피소드는 재전송 0회). 합성 트래픽 재현에서는 기본 설정으로 큐 초과 208회와 재전송 208회가 발생했다. 규칙 오버헤드는 단독 실행 기준 약 0.27초/결정이고, 학습 시점 탐색 기구의 Q 비용 사전 추정은 대표 형상에서 1.3860 GiB로 기본 예산 2 GiB 안이다. 실패 모드 쪽에서는 저엔트로피 조건이 12개 조합 전체에서 0건이었고(정규화 엔트로피 최솟값 0.9579, 평균 0.9902), 1위와 2위 로짓 격차가 평균 0.0387, 중앙값 0.0252였으며, 한 지도에서는 coverage가 결정 750에서 소수점 15자리까지 동결된 채 450결정을 소모했다. 이 수치들이 "자원 오버헤드와 강건성" 칸을 채운다.

**요건 3. 명확한 모바일 시스템 교훈을 제시할 것.**

현재 결과가 지지하는 교훈은 다음 한 문장으로 쓸 수 있다. 전송 제약을 켠 다중 로봇 능동 SLAM에서 학습 정책의 결정 낭비는 목표 선택 자체보다 상호 간섭 조율의 부재에서 더 크게 오고, 그 성분은 재학습 없이 결정당 0.27초 수준의 경량 규칙으로 회수되지만 목표 선택 성분은 절반이 남는다. 근거는 보상 격차의 91%에서 94%가 사후 규칙만으로 메워지는 반면 결정 수 격차는 50.5%와 41.4%만 줄어든다는 비교다. 이 교훈은 "통신 제약 환경에서 학습 정책을 쓸 때 조율 규칙을 분리된 경량 계층으로 두는 설계가 유효하다"는 시스템 설계 지침으로 이어진다.

### 5.2 TMC 심사에서 바로 지적될 약점과 대응 방향

| 예상 지적 | 현재 상태 | 대응 |
|---|---|---|
| tick이 몇 초인지 모르면 종단간 성능을 주장할 수 없다 | tick과 초의 변환이 격자 경로에 없다 | 시간 축 주장을 결정 수와 바이트로 한정하거나, 변환 관계를 정의하고 재측정한다 |
| 학습 시드 1개로 학습 기법의 효과를 말할 수 없다 | seed 7 하나, 보강 중 | 다중 독립 시드 확보 전에는 기법 효과를 주장하지 않는다 |
| 평가 3에피소드에 신뢰구간이 없다 | 반복 없음, 부호 일관성 6/6만 제시 | 시드 반복으로 구간을 확보한다 |
| 합성 지도만으로 일반화를 말할 수 없다 | 보류 분할은 준비됐으나 미개봉 | test_id 37, KTH 14, IPA 49, Arena 10을 순서대로 개봉한다 |
| 실제 무선 특성이 없다 | 측정 없음 | 모델 기반이라는 범위를 명시하고, 전송 파라미터의 출처를 밝힌다 |
| 고장과 중계를 다루지 않았다 | 미실험 | 범위 밖임을 명시하거나 별도 논문으로 분리한다 |

### 5.3 Introduction 초반 인용 후보에 관한 확인 결과

**주의: `docs/reference/`의 36개 노트를 전수 확인한 결과, venue가 IEEE TMC로 확인되는 논문은 사실상 없다.**

| 후보 | 노트상 venue | 원문 확인 결과 |
|---|---|---|
| [[projects/MA-SLAM-Goal-Selection/docs/reference/Sun_2024_Dynamic_Size_Message_Scheduling\|Sun 2024, DSMS]] | IEEE Transactions on Mobile Computing | **미확인.** 보유 PDF의 추출본은 `arXiv:2306.10134v1, 16 Jun 2023` 선공개본이며 저널 헤더나 권, 호, 페이지가 없다. 본문 어디에도 Mobile Computing 문구가 없다 |
| 나머지 35편 | arXiv, T-RO, T-ASE, IROS, TMLR, Proc. IEEE, IJRR, RSS, AAAI, NeurIPS, ICML, FSR | TMC 해당 없음 |

따라서 **"TMC 최근 게재 논문 3편에서 5편"을 지금 지목할 수 없다.** 다음 두 가지가 필요하다.

1. Sun et al.의 **TMC 게재본**(권, 호, 페이지가 찍힌 최종 출판 버전)을 받아야 한다. [[projects/MA-SLAM-Goal-Selection/docs/reference/Sun_2024_Dynamic_Size_Message_Scheduling|노트]]는 arXiv 선공개 2023년, 게재 2024년이라고 적고 있으나 이것은 2차 자료의 기술이다. 게재본을 확인하기 전에는 원고에서 "TMC 게재 선례"로 인용하지 않는다.
2. 실제 최근 TMC 논문을 새로 확보해야 한다. 요청 목록은 6절에 정리했다.

그 사이에 Introduction 초반에서 쓸 수 있는, **원문에서 venue가 확인된** 동료 심사 문헌은 다음과 같다.

| 논문 | 원문에서 확인된 venue | Introduction에서 맡는 역할 |
|---|---|---|
| [[projects/MA-SLAM-Goal-Selection/docs/reference/pongsirijinda_2025_mef_explore_entropy_field_duration_adaptive\|Pongsirijinda 2025, MEF-Explore]] | IEEE Transactions on Automation Science and Engineering, DOI 10.1109/TASE.2025.3575237(추출본 96행에 명기) | 통신 제약 다중 로봇 탐색이 최근 IEEE 저널의 관심사임을 보이는 동료 심사 선례. 2계층 통신과 목표 지속성이 우리 설계와 직접 맞닿는다 |
| [[projects/MA-SLAM-Goal-Selection/docs/reference/Choi_2009_CBBA-Consensus-Auctions\|Choi 2009, CBBA]] | IEEE Transactions on Robotics, Vol. 25, No. 4, August 2009, pp. 912-926(추출본 20행에 명기) | 합의 기반 할당의 수렴과 1/2 보장을 기준선으로 세우고, 합의 메시지 비용이 우리 설정에서 왜 문제인지로 넘어가는 자리 |
| [[projects/MA-SLAM-Goal-Selection/docs/reference/Tasooji_2025_Fault_Tolerant_Cooperative_Localization\|Tasooji 2025]] | IROS 2025(노트 기준, arXiv:2507.06750) | 적응형 이벤트 구동 통신으로 대역폭을 아끼는 최신 흐름 |
| [[projects/MA-SLAM-Goal-Selection/docs/reference/wagner_2023_cyclophobic_reinforcement_learning\|Wagner 2023]] | Transactions on Machine Learning Research, 2023년 8월(노트 기준) | 사이클 벌점의 원 설계를 밝히고 우리 변형과의 차이를 적는 자리 |
| [[projects/MA-SLAM-Goal-Selection/docs/reference/Sun_2024_Dynamic_Size_Message_Scheduling\|Sun 2024, DSMS]] | **미확인**(보유본은 arXiv 선공개) | 게재본 확인 후에만 TMC 선례로 쓴다. 그전에는 선공개본으로 인용하고 venue를 arXiv로 적는다 |

추가로 두 건의 venue 표기도 보유 원문에서 확인되지 않았으므로 인용 전에 확인이 필요하다. [[projects/MA-SLAM-Goal-Selection/docs/reference/Dias_2006_Market-Coordination-Survey|Dias 2006]]의 보유 추출본은 "A version of this paper will appear in the Proceedings of the IEEE"라고 적힌 기술 보고서 판본이고, [[projects/MA-SLAM-Goal-Selection/docs/reference/Hespanha_2007_Networked_Control_Systems|Hespanha 2007]]의 추출본에는 저널 헤더가 없다. 노트에 적힌 권, 호, 페이지는 2차 자료 기술이다.

---

## 6. 사용자에게 요청할 논문

TMC 포지셔닝을 완성하려면 아래가 필요하다. `archive/papers/`에 넣어 주면 원문 기준으로 이 문서를 갱신한다.

1. **Sun, Steckelmacher, Yao, Nowé, Avalos, "Dynamic Size Message Scheduling for Multi-Agent Communication under Limited Bandwidth"의 IEEE TMC 게재본.** 권, 호, 페이지가 찍힌 최종 버전이 필요하다(현재 보유본은 arXiv:2306.10134v1).
2. **최근 3년 이내 IEEE TMC에 게재된 다중 로봇 또는 다중 에이전트 협력 논문 3편에서 5편.** 다음 조건 중 하나 이상을 만족하는 것이 좋다. (가) 대역폭 또는 패킷 제약 아래의 분산 협력, (나) 이동 로봇 또는 무인기 군집의 온라인 결정, (다) 강화학습 기반 모바일 시스템의 자원 오버헤드 분석. Introduction 초반 세 문단과 Related Work의 투고처 정합성 근거로 쓴다.
3. (선택) **Dias, Zlot, Kalra, Stentz, "Market-Based Multirobot Coordination: A Survey and Analysis"의 Proceedings of the IEEE 게재본**과 **Hespanha, Naghshtabrizi, Xu, "A Survey of Recent Results in Networked Control Systems"의 Proceedings of the IEEE 게재본.** 현재 보유본은 각각 기술 보고서 판본과 헤더 없는 추출본이어서 권, 호, 페이지를 원문에서 확인할 수 없다.

---

## 7. 원고 구성 제안

대상 파일은 `C:/AIMLAB/publications/TMC_INIT_MA_SLAM_Goal_Selection__Heonseong_Lee_/TMC_INIT_MASLAM_main.tex`다. **이 문서는 제안이며 해당 `.tex`를 수정하지 않았다.**

원고 폴더의 현재 상태로 먼저 두 가지를 적어 둔다. 우리 쪽 참고문헌 파일 `maslam_ref.bib`는 **항목이 0개**다(같은 폴더의 `ref.bib` 50개 항목과 `Figure/` 아래 그림 13개는 모두 다른 논문의 자산이다). 따라서 우리 원고에는 아직 그림이 하나도 없다.

### 7.1 섹션별로 들어갈 내용과 수치 대응표

| 섹션 | 들어갈 내용 | 준비된 수치와 근거 | 아직 없는 것 |
|---|---|---|---|
| Title, Abstract | 5단계 구조(배경, 기존 한계, 제안, 핵심 정량 결과, 함의)로 150에서 250단어 | 없음 | 다중 시드와 신뢰구간이 확정되기 전에는 비워 둔다. 현재 비어 있는 상태가 옳다 |
| Introduction | 넓은 배경에서 전송 제약 아래 격자 지도 공유 문제로 축소, 4절 군집별 Research Gap, 실패 모드 관찰, 핵심 아이디어, 기여, 구성 | 실패 모드: 결정 1200회 소모에 coverage 76.9%, 로짓 격차 평균 0.0387. 격차: 결정 562.3회 대 51.0회. 회수: 134.7회 | TMC 게재 선례 3편에서 5편(5.3절), 기여 문장에 넣을 확정 수치 |
| Related Work | 2절과 3절의 두 표를 IEEE 2단 폭에 맞게 축약, 4절의 군집별 서술. 저자별 나열 금지 | 표 1과 표 2 전체 13행 | `maslam_ref.bib` 항목 0개이므로 BibTeX 입력이 먼저 필요하다. 저널 항목은 권, 호, 페이지 필수 |
| System Model | 로봇 집합, 믿음 지도 표현, 통신 성분, 전송 모형, 기호표, 미터에서 셀로의 변환 규칙 | 16대, 160×240셀, 0.4 m/셀, 센싱 6 m가 15셀, 이동 2 m가 5셀, 통신 20 m가 50.0셀, 전송 설정(전송률, MTU, 큐 용량, ACK 시한, 재시도 3회), coverage 0.95, 결정 상한 1200 | **tick과 초의 변환(tick당 초 수), 로봇 속도 m/s.** 이 둘이 없으면 시간 축 수식을 쓸 수 없다 |
| Proposed Method | 프레임워크 구조도, 모듈 입출력, 학습 절차, 보상 구성, 조율 규칙 설계 | IPPO와 행동 마스크. 보상 항: 스텝 -0.03, 전진 없음 -0.25, 충돌 -0.35, 재방문 -0.015, 이동 -0.01, 성공 +35. 규칙 파라미터: 양보 반경 5.0, 전방 확인 3, 통로 지평 15, 재선택 상한 2 | **구조도 그림이 없다.** 규칙을 학습 안으로 넣는 설계와 그 보상 회계도 없다(현재 오버레이는 규칙 작동 전에 보상을 계산한다) |
| Performance Evaluation | 공정성 검증, 기준선 비교, 조율 조건 절제, 전송 오버헤드, 지도별 분해 | TASK-174의 조건 10개 × 3시드 = 30에피소드 전체 표. 탐색률, 결정 수, 보상, 거부 이동, 결정당 충돌, 목표 달성, 규칙 발동 횟수(양보, 재선택, 후보 소진, 대기, 밀어내기, 후퇴, 비킴). 전송 카운터. 공정성 감사 4항목 통과(TASK-162) | **다중 학습 시드, 신뢰구간, 보류 지도, OOD 지도, 고장과 중계 실험, 초 단위 오버헤드 환산.** 그림도 없다 |
| Discussion and Limitations | 한계와 범위의 솔직한 정리 | TASK-174의 한계 10개(규칙 B 충돌 0의 정의상 성격, 보상 회계, 재선택 정책 차이, 로봇 정지 부작용, 표본 3에피소드, best 체크포인트만, 이동 루프 단독 금지, 규칙 계산 비용, 긴 에피소드, 고장과 중계 미포함). TASK-163의 기술 판정 FAIL 3건 | 없음. 이 섹션은 지금 바로 쓸 수 있다 |
| Concluding Remarks | Introduction과 같은 어휘로 1에서 2문단 | 없음 | Abstract와 함께 마지막에 쓴다 |

### 7.2 준비된 수치를 한곳에 모은 표

원고의 Performance Evaluation에 그대로 옮길 수 있는 3시드 평균이다. 출처는 [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-174_rule-overlay-diagnosis_20261110-125800+0900|TASK-174]] 4절이다.

| 실행 | 탐색률 | 결정 수 | 보상 | 결정당 충돌 | 목표 달성 |
|---|---|---|---|---|---|
| 비학습 `local_frontier` | 0.9534 | 51.0 | 246.3 | 1.69 | 3/3 |
| 학습 `none`(탐색 기구 없음) | 0.8909 | 562.3 | -340.9 | 21.01 | 2/3 |
| 학습 `random_tilt` | 0.8017 | 1200.0 | -1046.4 | 24.38 | 0/3 |
| 학습 `mean_only` | 0.9513 | 201.7 | 91.4 | 19.29 | 3/3 |
| 학습 `ensemble_ucb` | 0.9520 | 220.0 | 99.4 | 15.59 | 3/3 |
| `mean_only` + 규칙 A와 B | 0.9533 | 139.3 | 236.6 | 0.00 | 3/3 |
| `ensemble_ucb` + 규칙 A와 B | 0.9516 | 134.7 | 233.4 | 0.00 | 3/3 |

이 표를 쓸 때 반드시 함께 적어야 하는 것은 두 가지다. 규칙 B가 켜진 조건의 결정당 충돌 0은 상당 부분 정의상의 결과이고, 규칙을 끈 오버레이 조건이 공식 벤치마크를 소수점까지 재현했으므로 이 비교는 오버레이 구성 오류가 아니다.

### 7.3 작성 순서 제안

1. **Discussion and Limitations를 먼저 쓴다.** 지금 바로 쓸 수 있고, 이 섹션이 다른 섹션의 주장 범위를 자동으로 제한해 준다.
2. **Related Work를 두 번째로 쓴다.** 이 문서의 두 표와 군집 서술이 준비돼 있다. 단 BibTeX 입력이 선행 조건이다.
3. **System Model을 세 번째로 쓴다.** tick과 초의 변환만 결정되면 나머지는 저장 산출물에서 확정된다.
4. **Proposed Method는 구조도 그림을 먼저 만든 뒤 쓴다.**
5. **Performance Evaluation, Abstract, Introduction의 기여 문장, Conclusion은 다중 시드와 신뢰구간이 확보된 뒤에 쓴다.** 현재 비어 있는 상태를 유지하는 것이 옳다.

---

## 8. 확인 상태 요약

### 8.1 원문에서 직접 확인한 항목

`C:/AIMLAB/thesis/raw/`의 추출본에서 다음을 직접 확인했다. Sun 2024의 포식자 4대와 협력 내비 3대, B=64, 시드 5개 평균, arXiv:2306.10134v1 표기. Ma 2024의 학습 N=4와 평가 N=8, 100 m × 100 m 실내 지도, 통신량 99.2% 절감과 이동 거리 2.4% 증가, 간헐 통신이 향후 과제라는 서술. Chiun 2025의 완전 통신 가정 문장, 4 에이전트, 90 m × 90 m, 미관측 지도 100개, Crazyflie 2.1, 평균과 표준편차 보고. Pongsirijinda 2025의 T-ASE DOI와 실기 21.32% 및 16.67%, 지도별 2에서 5대. Rossano 2026의 3대와 가시선 통신, 환경 4종 크기, 최악 25% 분리 보고, 최대 23% 단축. Jamwal 2026의 5대 표와 10회 독립 실행, 15 m 가시선, TurtleBot3 3대. Silva 2025의 Pioneer 3대, Gazebo 65,000 m², 완전 오도메트리 가정, 큰 팀에서 실행 불가라는 서술. Tian 2025의 시뮬 8대와 운영자 2명, 하드웨어 4대와 운영자 2명. Lozano-Cuadra 2025의 로버 3대와 5대, 10대 확장, 버퍼 용량과 FIFO 폐기, 75.96%와 97.5%. Yao 2026의 로봇 5대와 10회 쌍체 절제. Simmons 2000의 히스테리시스 0.85, 중앙 실행기, 실기 3대, 로봇 수마다 10회 시뮬. Nettleton 2003의 100대와 100개 특징, 1500 m. Choi 2009의 IEEE T-RO 권, 호, 페이지.

### 8.2 미확인으로 남긴 항목

- Sun 2024의 IEEE TMC 게재 사실(보유본은 선공개본).
- Dias 2006과 Hespanha 2007의 Proceedings of the IEEE 권, 호, 페이지.
- Pongsirijinda 2025, Rossano 2026, Tian 2025, Lozano-Cuadra 2025, Nettleton 2003의 독립 반복 횟수.
- Ma 2024, Pongsirijinda 2025, Jamwal 2026, Tian 2025, Yao 2026의 보류 지도 분리 여부.
- Pongsirijinda 2025의 실기 로봇 대수, Pongsirijinda 2025와 Jamwal 2026, Tian 2025의 실제 무선 측정 여부.
- Tian 2025의 평가 로봇 수(그림 1의 8대와 서론의 10대 이상 서술이 서로 다르다. 원고 인용 시 재확인 필요).

### 8.3 본 연구 수치의 출처

| 항목 | 출처 |
|---|---|
| 비교 공정성 4항목 통과, 기준선 대 학습 정책 3시드 재집계 | [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-162_local-frontier-fairness-audit_20261106-232202+0900\|TASK-162]] |
| 전송 계층 구현 판정, tick과 초 변환 부재, 손실 0에서의 재전송, 미터에서 셀 변환 | [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-163_network-profile-tick-audit_20261106-232530+0900\|TASK-163]] |
| 실패 모드 진단, 추론 시점 패치 5종 결과 | [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-164_logistics-failure-diagnosis_20261107-151824+0900\|TASK-164]], [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-165_inference-cycling-fix_20261107-154130+0900\|TASK-165]], [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-166_confidence-hybrid-inference_20261107-165200+0900\|TASK-166]] |
| 엔트로피 분포, 로짓 격차, coverage 동결, 학습 로그 분석 | [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-167_h1-h2-root-cause-analysis_20261107-173702+0900\|TASK-167]], [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-168_recalibrated-h1-h2_20261107-174800+0900\|TASK-168]] |
| 학습 시점 탐색 기구 구현과 독립 감사, Q 비용 추정 | [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-169_training-ensemble-ucb_20261108-015700+0900\|TASK-169]], [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-170_independent-ensemble-ucb-audit_20261108-021100+0900\|TASK-170]], [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-172_ensemble-ucb-fixes-reaudit_20261109-103000+0900\|TASK-172]] |
| 탐색 진단 계측 | [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-173_exploration-diagnostics_20261109-135500+0900\|TASK-173]] |
| 조율 규칙 사후 오버레이 전체 수치 | [[projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-174_rule-overlay-diagnosis_20261110-125800+0900\|TASK-174]] |
| 공개 지도 라이브러리 분할 수 | `assets/map/splits_20261022.json`, `assets/map/catalog_20261022.json`, `sim2d/map_sources.py` |
| 본선 학습의 지도 분할(학습 9, validation 3) | `runs/active_exploration/iotj_training/20261109_174744_ca8dc52badef/map_manifest.json` |
