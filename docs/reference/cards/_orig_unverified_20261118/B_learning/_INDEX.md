# Phase 1 문헌 조사 클러스터 B 색인: 학습 기반 탐색 정책과 휴리스틱 비교

본 문서는 Phase 1 문헌 조사 클러스터 B(학습 기반 탐색 정책이 휴리스틱을 이기거나 못 이기는 조건)의 14개 논문 카드에 대한 종합 색인 및 연구 가설 분석 보고서이다.

## 1. 논문 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 관련 열린 질문 | 한 줄 관련성 |
|---|---|---|---|---|---|---|---|
| [tan_2023_madenet.md](tan_2023_madenet.md) | Tan et al. | 2023 | IEEE RA-L | 원문 확인 | 게재본 | Q2 | 4개 매크로 행동으로 행동 공간을 압축하여 비학습 프론티어 휴리스틱 대비 30% 이상 탐색 시간을 단축한 선행 연구 |
| [chiun_2025_marvel.md](chiun_2025_marvel.md) | Chiun et al. | 2025 | IEEE ICRA | 원문 확인 | 게재본 | Q2 | 시야각 제약 하에서 정보 주도 행동 가지치기(Action Pruning)와 GAT 기반 MARL로 비학습 휴리스틱(NBVP)을 14.2% 앞선 연구 |
| [ma_2025_privileged.md](ma_2025_privileged.md) | Ma et al. | 2025 | DARS (SPAR) | 원문 확인 | arXiv 및 수록본 | Q2, Q3 | 토폴로지 그래프 기반 행동 축소와 특권 크리틱, 모멘텀 진동 방지 보상으로 비학습 mTSP 휴리스틱 대비 9.2% 이동 거리를 단축한 연구 |
| [niroui_2019_drl_robot_exploration.md](niroui_2019_drl_robot_exploration.md) | Niroui et al. | 2019 | IEEE RA-L | 원문 확인 | 게재본 | Q2 | 원시 제어가 아닌 프론티어 후보 선택으로 행동 공간을 축소하고 조기 탐색 우대 보상으로 고전 휴리스틱 대비 21.4% 시간을 단축한 원전 |
| [sartoretti_2019_primal.md](sartoretti_2019_primal.md) | Sartoretti et al. | 2019 | IEEE RA-L | 원문 확인 | 게재본 | Q1, Q2 | 순수 RL은 다중 로봇 교착 상태로 붕괴하지만 전문가 플래너(ODrM*)의 모방 학습(행동 복제)을 초기화로 주입하면 분산 정책이 안정 수렴함을 실증한 원전 |
| [yu_2022_surprising_effectiveness_ppo.md](yu_2022_surprising_effectiveness_ppo.md) | Yu et al. | 2022 | NeurIPS | 원문 확인 | 게재본 | Q2 | MAPPO 및 IPPO가 SOTA 오프폴리시를 능가하기 위해 최소 1천만~2천5백만 환경 스텝의 학습량과 가치 정규화, 적정 엔트로피(0.01)가 필수적임을 규명한 연구 |
| [huang_2022_invalid_action_masking.md](huang_2022_invalid_action_masking.md) | Huang & Ontanon | 2022 | FLAIRS | 원문 확인 | 게재본 | Q2 | 거대 이산 행동 공간에서 음수 보상 페널티가 붕괴하는 원인을 밝히고 로짓 마스킹(Masked PPO)의 수학적 정당성과 압도적 수렴성을 증명한 원전 |
| [pardo_2018_time_limits_in_rl.md](pardo_2018_time_limits_in_rl.md) | Pardo et al. | 2018 | ICML (PMLR) | 원문 확인 | arXiv 및 출판본 | Q2 | 시간 절단(Truncation)을 종료(Termination)로 처리 시 인공적 가치 붕괴가 발생해 속도 학습 신호가 파괴됨을 보이고 시간 인식 입력을 정립한 연구 |
| [chaplot_2020_active_neural_slam.md](chaplot_2020_active_neural_slam.md) | Chaplot et al. | 2020 | ICLR | 원문 확인 | 게재본 | Q2 | 36스텝 주기의 매크로 전역 목표 선택과 기하 국소 플래너를 결합해 10M 프레임 학습 후 비학습 프론티어 휴리스틱(FBE)을 17% 앞선 능동 SLAM 연구 |
| [ng_1999_policy_invariance_reward_shaping.md](ng_1999_policy_invariance_reward_shaping.md) | Ng et al. | 1999 | ICML | 원문 확인 | 게재본 | Q2 | 비잠재 기반의 임의 속도/거리 보상 성형이 최적 정책을 왜곡해 제자리 루프를 유발함을 증명하고 잠재 기반 보상 성형(PBRS)의 필요충분조건을 정립한 이론적 원전 |
| [patel_2025_confidence_controlled_exploration.md](patel_2025_confidence_controlled_exploration.md) | Patel et al. | 2025 | IEEE IROS | 원문 확인 | arXiv 및 수록본 | Q2 | 표준 엔트로피 정규화가 정책을 인위적으로 균등화시켜 방황과 지연을 초래함을 규명하고 신뢰도 기반 궤적 제어(CCE)로 18% 성공률 향상을 보인 연구 |
| [wagner_2023_cyclophobic_reinforcement_learning.md](wagner_2023_cyclophobic_reinforcement_learning.md) | Wagner et al. | 2023 | TMLR | 원문 확인 | 게재본 | Q2 | 희소/약한 보상에서 에이전트가 순환 루프에 갇히는 병리적 현상을 규명하고 상태-행동 순환에 음의 내재 벌점을 주어 100% 탐색 성공률을 달성한 연구 |
| [yan_2024_entropy_perspective_adazero.md](yan_2024_entropy_perspective_adazero.md) | Yan et al. | 2024 | arXiv | 원문 확인 | 선공개본 | Q2 | 고정 엔트로피 계수가 정책을 인위적인 균등 분포에 묶어 최적 행동 선택을 방해함을 실증하고 상태별 적응형 엔트로피로 성능을 40% 개선한 연구 |
| [ramakrishnan_2020_occupancy_anticipation.md](ramakrishnan_2020_occupancy_anticipation.md) | Ramakrishnan et al. | 2020 | ECCV (LNCS) | 원문 확인 | arXiv 및 출판본 | Q2 | 조기 종료 편향을 배제하는 고정 수평선 평가 및 누적 면적 적분(AUC) 보상 체계로 벽 주변 맴돌기를 극복하고 고전 프론티어를 능가한 연구 |

## 2. 미확인 항목
본 조사에서 목표로 한 14편의 핵심 대상 논문은 모두 원문(로컬 텍스트 추출본 또는 오픈 액세스 게재본)을 직접 열람하여 내용을 검증하였으므로, 미확인으로 분류된 항목은 없다.

## 3. 서지 미완 항목
다음 4편은 원문 검증을 완료하였으나, 출판 형태의 특수성(온라인 오픈액세스 전용 학술대회로 연속 쪽 번호 미부여, 저널 권/호 미부여, 또는 arXiv 선공개본 상태)으로 인해 공통 지침 6절의 완전 서지 요건(권, 호, 쪽 번호 전체 일치) 중 일부가 공식 부여되지 않아 _verified.bib에서 제외하고 본 표에 사유를 명시한다.

| 논문 식별자 | 제1저자 et al. | 연도 | venue | 미완 사유 |
|---|---|---|---|---|
| huang2022closer | Huang & Ontanon | 2022 | FLAIRS 35 | 온라인 공개 프로시딩으로 연속 쪽 번호가 없으며, 전자 논문 번호(article ID: 130584) 및 DOI(10.32473/flairs.v35i.130584)로 게재됨 |
| chaplot2020learning | Chaplot et al. | 2020 | ICLR 2020 | OpenReview 기반 공개 학술대회로 인쇄본 쪽 번호가 공식 배정되지 않음 |
| wagner2023cyclophobic | Wagner et al. | 2023 | TMLR | Transactions on Machine Learning Research 저널은 연간 권/호 및 쪽 번호 없이 논문 단위(OpenReview ID: 83)로 발행됨 |
| yan2024exploration | Yan et al. | 2024 | arXiv:2408.09974 | 정식 저널 또는 학회 게재 전인 선공개본(preprint) 상태로 권, 호, 쪽 번호 미부여 |

## 4. 다른 클러스터와 중복된 논문 목록
조사 시작 전 및 카드 작성 시점에 `docs/reference/cards/A_coordination/`, `C_comm/`, `D_tmc/` 폴더를 전수 확인하였으며, 타 클러스터에 기 생성된 카드가 없어 중복 배제된 논문은 없다.

## 5. B 클러스터 종합: 다섯 가지 가설에 대한 문헌 검증

본 연구의 학습 정책(masked IPPO)이 비학습 frontier 휴리스틱보다 느린 원인을 규명하기 위해 문헌이 다섯 가지 가설에 대해 제공하는 이론적·실증적 근거는 다음과 같이 요약된다.

1. 가설 1 (학습량 부족): 문헌은 강력히 지지한다. 온폴리시 PPO 및 액터-크리틱이 휴리스틱을 능가한 선행 연구들은 최소 1천만~2천5백만 환경 스텝(Yu 2022), 25만 에피소드 및 350시간(Tan 2023), 5,663개 대형 맵(Chiun 2025), 또는 1천만 프레임(Chaplot 2020)의 대규모 표본을 요구했다. 현재 본 연구의 학습량이 수십만~수백만 스텝 수준이라면 정책 미성숙으로 인해 비학습 휴리스틱에 뒤처지는 것이 필연적이다.
2. 가설 2 (큰 행동 공간): 문헌은 결정적으로 지지한다. 원시 행동 공간을 그대로 쓴 DRL 정책(Tan 2023의 DME-DRL, Chaplot 2020의 RL+Res18)은 비학습 휴리스틱에 완패했다. 반면 휴리스틱을 능가한 모든 성공 연구는 프론티어를 4개 매크로 행동으로 압축(Tan 2023), 정보 주도 시점 가지치기(Chiun 2025), 토폴로지 인접 노드 24개로 한정(Ma 2025), 또는 36스텝 단위 장기 목표 선택(Chaplot 2020) 등 후보 축소를 필수로 채택했다. 1,089개 후보 창에서 마스킹만 씌우고 수백 개의 유효 셀을 남겨두는 방식은 정책 경사의 분산을 키워 학습을 극도로 지연시킨다(Huang 2022).
3. 가설 3 (약한 속도 신호 보상): 문헌은 결정적으로 지지한다. 탐색률 임계값(95%) 조기 종료는 인공적 가치 붕괴와 경계 편향을 유발해 속도 신호를 파괴하며(Pardo 2018, Ramakrishnan 2020), PBRS 잠재 구조를 따르지 않는 임의의 속도/거리 보상은 최적 정책을 왜곡해 제자리 맴돌기를 낳는다(Ng 1999). 성공 연구들은 A* 경로 헤딩 코사인 보상(Chiun 2025), 이동 벡터 내적 기반 모멘텀 보상(Ma 2025), 또는 순환 혐오 벌점(Wagner 2023)을 명시적으로 결합해 직진 속도를 강제했다.
4. 가설 4 (엔트로피 정규화가 정책을 균등하게 유지): 문헌은 결정적으로 지지한다. 고정된 엔트로피 보너스는 에이전트가 확신을 갖고 특정 후보를 선택하는 결단을 방해하며, 마스킹된 유효 후보들 사이에서 정책 확률을 억지로 평평하게(uniform) 펴 놓아 우회 주행과 방황을 유발한다(Patel 2025, Yan 2024). 엔트로피 계수를 0.01 이하로 바운딩하거나 상태별로 소멸시키는 적응형 제어가 없으면 결정론적 프론티어 휴리스틱의 직진 속도를 이길 수 없다(Yu 2022, Chiun 2025).
5. 가설 5 (모방 초기화의 효과): 문헌은 강력히 지지한다. 다중 로봇 시스템에서 스크래치 순환 탐색은 극심한 교착 상태와 신용 할당 실패를 겪지만, 중앙 집중식 전문가 플래너의 시연을 행동 복제(BC)로 초기화한 뒤 RL로 미세조정하는 모방 학습 결합이 분산 협력 정책을 안정적으로 수렴시키는 핵심 열쇠임을 확인했다(Sartoretti 2019). 본 연구에서도 비학습 프론티어 휴리스틱을 교사로 삼는 모방 학습 초기화가 가장 유망한 돌파구가 될 수 있음을 시사한다.
