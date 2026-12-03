# Matched Baseline Source Contract: PRoID-Safe-grid-heuristic 및 IR2-inspired-surplus 비교 어댑터 명세

작성 일자: 2026-11-03. 소속 과제: TASK-126.
참조 원본:
- PRoID: [[thesis/raw/PRoID - Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying.md|PRoID 원문 추출본]], [[archive/papers/PRoID - Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying.pdf|PRoID PDF 원본]], [[thesis/List/PRoID - Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying|PRoID 검토 노트]] (Kim 외 5인, arXiv:2604.10433v1 [cs.RO], 2026-04-12)
- IR2: [[thesis/raw/IR2 - Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity.md|IR2 원문 추출본]], [[archive/papers/IR2 - Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity.pdf|IR2 PDF 원본]], [[thesis/List/IR2 - Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity|IR2 검토 노트]] (Tan 외 5인, arXiv:2409.04730v3 [cs.RO], 2025-10-21)
- 소스 코드: [[projects/MA-SLAM-Goal-Selection/sim2d/relay_policy.py|sim2d/relay_policy.py]], [[projects/MA-SLAM-Goal-Selection/sim2d/component_maps.py|sim2d/component_maps.py]], [[projects/MA-SLAM-Goal-Selection/sim2d/research_environments.py|sim2d/research_environments.py]], [[projects/MA-SLAM-Goal-Selection/sim2d/comm.py|sim2d/comm.py]]
- 선행 검토: [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261102_codex_priority_feedback.md|20261102_codex_priority_feedback.md]] C항 및 [[projects/MA-SLAM-Goal-Selection/docs/documents/review/proposal_feedback_iotj_20261022.md|proposal_feedback_iotj_20261022.md]]

## 명명 원칙과 비교 한계 선언

본 명세에서 정의하는 비교 어댑터의 정식 명칭은 PRoID-Safe-grid-heuristic과 IR2-inspired-surplus로 고정한다. 이 이름들은 원저자들의 심층 신경망 학습 및 고유 메커니즘을 2D 격자 환경에 맞추어 단순화한 휴리스틱 파생형(heuristic adaptations)이며, 원논문의 완전한 학습 모델을 충실히 재현(faithful full-method reproduction)한 것이 아니다. 또한 원본 학습 정책에 대한 우월성을 주장하기 위한 목적이 아니며, 통신 제약 다중 로봇 탐사에서 제안하는 포워딩 인과효과(forwarding causal contrast)를 엄격히 한정된 국소 관측 경계 아래에서 대조하기 위한 공정한 비교 기준선으로 사용된다.

## PRoID-Safe-grid-heuristic 원전 검증 및 편차 대조

### PRoID 원전 검증 사실 (1차 출처: arXiv:2604.10433v1)

1. 연구 목적: 2D 실내 환경에서 시간 제약 T = 1000 안에 탐사한 미지 영역 지도를 고정 기지국 B (xb = x0)에 성공적으로 보고하는 MRER (Multi-Robot Exploration and Relaying) 문제로, 기지국 지도 I(Ob(T)) 극대화를 목적으로 한다 (p.1 Abstract, p.3 Sec. III-A).
2. 관측 및 통신: 개별 점유 격자 지도 Oi,t, 2D 위치 xi,t, 거리 10 m 이하 쌍별 통신 C(xi, xj) = 1 시 지도 합집합 즉시 융합, 동료 경로/계획 Ni,t를 공유하여 거리 epsilon 이내 프론티어 점수를 감점 gamma로 차감한다 (p.3-4 Sec. III-A, IV-A).
3. 의사결정: 고유 미보고 정보량 I_unreported = I(Oi,t \ (O_reported U O_delegated))과 기지국 복귀 시간 t_cur->base의 비율인 현재 보고율 Gamma_now, 그리고 심층 신경망 예측 지도 Mi,t <- G(Oi,t) 상에서 프론티어 경로를 따라 레이캐스팅한 예상 미래 획득량 E[I_pred]를 반영한 예측 보고율 Gamma_pred를 산출하여 Gamma_now > alpha * Gamma_pred일 때 복귀한다 (p.4-5 Sec. IV-B).
4. 생존 확률 반영 (PRoID-Safe): Weibull 수명 분포 F(t) = 1 - exp(-(t/lambda)^k)로부터 생존 함수 S(t) = exp(-(t/lambda)^k)를 적용하여, Gamma_now * S(t + t_cur->base) > alpha * Gamma_pred * S(t + t_cur->front + t_front->base)를 만족할 때 조기 복귀한다 (p.5 Sec. IV-C).
5. 중계 위임 (Relay Handoff): 복귀 중인 로봇 ri가 기지국에 더 가까운 로봇 rj (||xj - xb|| < ||xi - xb||)와 통신 범위에 들어가면 수집 정보를 넘기고 복귀 임무를 위임한 뒤 즉시 탐사를 재개한다 (p.4 Sec. IV-A).
6. 고장 가정: 로봇 고장은 영구적 완전 정지(permanently ceasing all operation)이며, 기지국에 전달하지 못한 정보는 완전히 영구 소실된다 (p.3 Sec. III-B).
7. 미확인 및 원전 한계: 프론티어 점수 동일 시 결정적 tie-breaking 규칙은 원문에 상세히 기술되어 있지 않다(미확인).

### PRoID-Safe-grid-heuristic 편차 및 격자 어댑터 정의

| 항목 | 원전 (PRoID / PRoID-Safe) | 제안 어댑터 (PRoID-Safe-grid-heuristic) | 편차 사유 및 구현 경계 |
|---|---|---|---|
| 목적 및 종점 | 기지국 도달 지도량 I(Ob(T)) 극대화 | 생존 로봇 합집합의 95% 공간 도달 결정 수 T_union^95 | 본 프로젝트는 고정 기지국이 없으며 전역 합집합 T_union^95가 동결된 주 평가량임 |
| 기지국 개념 | 초기 위치 xb = x0에 위치한 고정 기지국 | 본 프로젝트 환경에는 기지국이 존재하지 않음 (대체 정의 미결) | 초기 스폰 지점 또는 컴포넌트 중심점 등 임의 대체는 연구 결정 전까지 미결 사항임 |
| 지도 예측 모델 | 사전 학습된 영상 인페인팅 CNN (G) | 생략: 국소 점유 격자의 미탐사 영역(UNKNOWN) 기반 휴리스틱 상한 | GPU 인페인팅 의존성 배제 및 2D 격자 단일 실행 환경 적합성 유지 |
| 레이캐스팅 경로 평가 | 예측 지도 Mi,t 상의 A* 경로 다중 레이캐스팅 앙상블 | 국소 격자 상의 BFS 경로 길이 기반 시간 추정 t_cur->front | 앙상블 확률 계산 제거, 결정적 BFS 거리로 환산 |
| 고장 시 상태 및 정보 | 완전 정지 및 미전송 정보 영구 소실 | ACTUATOR_FAILED: 이동 정지, 라이다 센싱·저장·통신 중계 지속 | sim2d 환경의 실제 하드웨어 고장 의미론과 원전의 fail-stop 간의 근본적 차이 |
| 중계 위임 (Handoff) | 기지국에 더 가까운 로봇에게 복귀 의무 위임 | 기준점에 더 가까운 활성 로봇과 마주칠 때 복귀 플래그 양도 | 포워딩 ON/OFF 인과 개입과 독립된 상위 의사결정 계층으로 유지 |
| 관측 경계 누출 방지 | 국소 수신 지도 및 Weibull 파라미터 | 자신의 국소 점유 격자 beliefs[i], 자신의 생존확률 S(t), 직전 통신 위치 | 미수신된 타 로봇의 지도, 미래 고장 시점, 전역 정답 지도 접근 엄격 차단 |
| 결정적 동점 처리 | 원문 미상세 (미확인) | 최소 에이전트 인덱스(agent_id) 및 최소 프론티어 좌표 우선 | episode 시드 재현성 보장 |

## IR2-inspired-surplus 원전 검증 및 편차 대조

### IR2 원전 검증 사실 (1차 출처: arXiv:2409.04730v3)

1. 연구 목적: 간헐적이고 희소한 통신 제약 아래에서 n개 로봇이 각자의 지도 신념에서 지상 실측 자유 공간 99%를 탐사(Mi = Mg)하면서 최장 궤적 길이 max L(psi_i)를 최소화한다 (p.2 Sec. III, Eq. 1).
2. 관측 및 계층 그래프: 조밀 국소 그래프(반경 2ds 상자 내 kNN 시야선 연결)와 희소 전역 그래프(프론티어 중심점들로 향하는 A* 경로)를 결합한 G_i^t를 구축한다. 각 정점은 5개 특징 (v_ij, u_ij, g_ij, p_ij, s_ij)을 가진다 (p.3-4 Sec. IV-A, IV-B).
3. 잉여 지도 효용 (Map-Surplus Utility s_ij): 로봇 i가 로봇 k에 대해 인지하는 지도 면적 차이 Delta M_ik = M_ii - M_ik가 임계값 Delta M_min 이상일 때, 로봇 k로 향하는 A* 경로 상의 노드에 대해 거리가 가까워질수록 선형 증가하는 효용 s_ij = (d_ij / d_ik)*(Delta M_ik - s_min) + s_min을 부여한다 (p.4 Eq. 3).
4. 보상 및 학습: Multi-Head Self-Attention 인코더와 Cross-Attention + Pointer Network 디코더를 Soft Actor-Critic (SAC) 및 2단계 커리큘럼(16,000개 절차적 맵, A5000 4대 78시간)으로 학습한다. 학습 시 미통신 전역 프론티어 변화량 rf를 특권 정보(privileged ground-truth information)로 보상에 사용한다 (p.4-5 Sec. IV-D, V-A, V-B).
5. 메시지 및 통신: 통신 범위 내 접촉 시 지도 합집합, 전역 그래프 노드, 위치를 교환하며, 중간 로봇을 통한 다중 홉 정보 호핑(information hopping)을 허용한다. 바이트 회계나 패킷 손실 모델은 다루지 않으며 향후 과제로 남김 (p.5 Sec. VI-A, p.8 Sec. VII).
6. 고장 가정: 검토한 원전 섹션(Sec. I-VII 전반)에 로봇 고장 모델이나 장애 평가 메커니즘이 포함되어 있지 않다(no evaluated failure mechanism found in inspected sections).
7. 미확인 및 원전 한계: 평가 시 포인터 네트워크 logit의 완전 일치 시 동점 처리 라이브러리 내부 규칙 미상세 (미확인).

### IR2-inspired-surplus 편차 및 격자 어댑터 정의

| 항목 | 원전 (IR2) | 제안 어댑터 (IR2-inspired-surplus) | 편차 사유 및 구현 경계 |
|---|---|---|---|
| 목적 및 종점 | 각 로봇 개별 신념 99% 달성 시 최대 이동거리 최소화 | 생존 로봇 합집합의 95% 공간 도달 결정 수 T_union^95 | 본 프로젝트의 평가 종점 규칙 준수 |
| 행동 결정 메커니즘 | SAC 학습된 어텐션 신경망 + 포인터 레이어 | 프론티어 점수에 잉여 지도 항 s_ij를 가산하는 결정적 휴리스틱 점수기 | SAC 학습 모델 및 파이토치 신경망 파이프라인 배제 |
| 그래프 표현 | 조밀 국소 + 희소 전역 계층 그래프 (kNN, Dijkstra 가지치기) | 2D 점유 격자 및 BFS 프론티어 클러스터 | sim2d 표준 프론티어 후보 생성 인터페이스 유지 |
| 잉여 지도 계산 | 최근 접촉 시 교환된 M_ik 기반 Delta M_ik 계산 | 최근 정상 통신 시 수신된 로봇 k의 알려진 자유 공간 셀 수 기반 차분 | 국소 수신 이력만 읽으며 비통신 동료의 실시간 지도 크기 조회 금지 |
| 경로 상 효용 전파 | 그래프 정점별 선형 보간 s_ij | 동료 k의 최근 알려진 위치로 향하는 BFS 경로 셀에 가산 보정치 부여 | 격자 기반 경로 거리 d_ij, d_ik 대치 |
| 특권 정보 보상 (rf) | 학습 시 전역 지상 실측 지도 (M1 U ... U Mn) 차분 사용 | 완전 배제: 온라인 의사결정에 전역 정답 정보 일절 미사용 | 정보 누출 방지 원칙 준수 |
| 고장 로봇 대응 | 고장 평가 부재 (no evaluated failure) | ACTUATOR_FAILED 로봇은 이동 불가하므로 잉여 전달 대상에서 분리 처리 | 고장 로봇을 추격하는 무한 루프 방지 |
| 관측 경계 누출 방지 | 국소 그래프 및 직전 통신 이력 | 자신의 점유 격자, 직전 통신 시 동료의 위치 및 수신된 지도 셀 수 | 현재 연결되지 않은 동료의 실시간 위치·신념 접근 차단 |
| 결정적 동점 처리 | 원문 미상세 (미확인) | 가산 점수 동일 시 프론티어 인덱스 오름차순 우선 | 재현성 보장 |

## 국소 관측 경계 및 비누출 불변조건

두 어댑터 모두 다음의 비누출 불변조건(No-Leakage Invariants)을 엄격히 준수해야 한다.

1. 미수신 동료 신념 누출 금지: 현재 통신 컴포넌트 외부에 있는 동료의 점유 격자(`beliefs[j]`)나 최근 탐사 셀을 직접 조회하지 않는다. 모든 상대적 비교(미보고 면적, 잉여 면적)는 과거에 유효하게 수신된 마지막 스냅샷의 메타데이터(셀 수 등)만을 사용한다.
2. 미래 고장 시점 및 대상 누출 금지: 환경의 고장 스케줄러(`AgentStatus` 주입 시점, 고장 대상 로봇 인덱스)를 정책이 미리 읽어서는 안 된다. PRoID-Safe의 생존 함수는 오직 경과 시간 t와 사전에 공개된 Weibull 파라미터(k, lambda)만을 입력으로 받는다.
3. 미래 연결성 및 위상 누출 금지: 미래 스텝에서 어느 로봇과 연결될지, 혹은 컴포넌트가 어떻게 분할/합쳐질지를 선험적으로 가정하지 않는다.
4. known_failed 공유 이상화의 유지: 현재 `ComponentMapEnv` (라인 339)에서 고장 정보가 컴포넌트 단위로 무비용 즉시 합집합(`self.known_failed[g] = self.known_failed[g].any(axis=0)`)되는 현실적 한계(A항)는 모든 비교군에 동일하게 유지되며, 어댑터가 이를 편법으로 악용하지 않는다.

## 다음 단계 구현 명세 (코드 미수정 및 읽기 전용 유지)

본 작업은 조사 및 소스 검증 계약 작업이므로 런타임 코드를 직접 수정하거나 시뮬레이션을 실행하지 않는다. 후속 구현 작업자가 새 모듈을 작성할 때 따라야 할 협소한 명세는 다음과 같다.

### 모듈 배치 및 클래스 인터페이스

1. 신규 어댑터 파일: `sim2d/baseline_adapters.py` (신규 파일로 분리하여 `relay_policy.py`의 핵심 코드를 오염시키지 않음).
2. 클래스 정의:
   - `PRoIDSafeGridHeuristicAdapter`: `RelayAssignmentPolicy` 프로토콜 또는 목표 선택 보정 인터페이스를 구현한다.
   - `IR2InspiredSurplusAdapter`: 프론티어 점수 가중 인터페이스를 구현한다.
3. 비활성 기본값(Disabled Default): `relay_policy="none"` 또는 `NoOpRelayPolicy`를 기본값으로 유지하여 기존 시스템의 거동이 바뀌지 않도록 한다.

### 런타임 통합 제약사항 해제 계획

1. `sim2d/component_maps.py` 라인 133-134의 예외 해제:
   현재 `if self.relay_policy is not None: raise ValueError("ComponentMapEnv does not support a relay policy yet")`로 차단되어 있다. 이를 어댑터 인터페이스와 안전하게 연결하는 작업은 단일 통합 소유자(Wave 3)가 수행해야 한다.
2. `sim2d/research_environments.py` 라인 30-31의 유효성 검사기 해제:
   현재 `relay_policy != 'none'`일 때 예외를 발생시키므로, 승인된 비교 어댑터 명칭(`proid_safe_grid`, `ir2_surplus`)을 화이트리스트에 추가하는 작업이 선행되어야 한다.

### 고장 로봇, 중계 역할 및 포워딩 불변조건

1. `ACTUATOR_FAILED` 로봇은 정책이 어떤 플래그를 반환하든 `resolve_agent_roles`에 의해 항상 강제 중계(forced backbone) 역할로 설정된다.
2. 역할 할당과 포워딩 차단 능력의 엄격한 분리: `sim2d/relay_policy.py`의 `AgentRole.RELAY` 지정(강제 고장 중계 또는 활성 로봇 릴레이 지정)은 에이전트의 역할 분류일 뿐이며, 전송 계층(`sim2d/comm.py:535-548`)의 포워딩 OFF 설정을 무력화(override)하지 못한다. 포워딩 OFF 시 제3자 릴레이 패킷 포워딩은 지정된 역할과 무관하게 엄격히 차단된다.
3. BFS 탐색 시 연결되지 않거나 기존 환경에서 설정된 유효성 조건을 만족하지 못하는 도달 불가 경로는 후보 유효성 마스크(`valid_mask`)에서 즉시 0으로 제거된다.

## 방법적 차단 모호성 및 미결 사항 보고

조사 결과 다음의 세 가지 사항은 사전에 임의로 결정할 수 없는 방법론적 모호성(Methodological Ambiguity)으로 확인되었으며, 사용자 또는 코디네이터의 공식적인 연구 결정이 내려지기 전까지는 충실한 어댑터 구현이 완료될 수 없음을 명시한다.

1. 기지국(Base Station) 대행 기준점의 미결:
   PRoID는 모든 로봇이 고정 기지국 xb로 복귀하는 MRER 구조다. 그러나 본 프로젝트는 기지국이 없는 분산 합집합 커버리지 과제다. PRoID-Safe 어댑터 구현 시 복귀 대상 위치를 (1) 에이전트 초기 스폰 좌표 (x0, y0), (2) 가장 가까운 `ACTUATOR_FAILED` 정지 중계 로봇 위치, (3) 현재 컴포넌트 내 동료들의 기하학적 중심점 중 무엇으로 둘 것인지 명시적 연구 결정이 필요하다.
2. IR2 잉여 추적 시 통신 단절된 동료의 이동성 및 TTL 미결:
   원전 IR2는 동료가 이동할 때 오래된 위치로 추적하다가 낭패를 보는 현상이 보고되었다 (p.6). 고장 나지 않은 동료 로봇은 계속 움직이므로, 마지막 접촉 좌표를 향해 이동하는 것이 오히려 탐사 시간을 낭비할 수 있다. 추적을 시작하는 최소 잉여 임계치 Delta M_min 및 오래된 좌표의 폐기 시한(TTL)을 둘 것인지 공식 결정이 필요하다.
3. 포워딩 인과 개입과 어댑터 내부 릴레이 로직의 계층 충돌:
   PRoID의 릴레이 위임(handoff)은 상위 응용 계층의 탐사/복귀 의무 전달이고, 본 프로젝트의 포워딩 ON/OFF는 네트워크 전송 계층의 제3자 패킷 중계 허용 여부다. 포워딩 OFF 조건에서 어댑터가 릴레이 위임을 시도하더라도 네트워크 전송 계층의 불변조건이 침해되지 않도록 계층 간 독립성이 보장되어야 한다.
