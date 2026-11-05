# 주장 정합성·과대주장 감사 (IoT-J 고장 노드 forwarding)

작성일: 2026-11-02. 이 문서는 독립 감사이며 실험 결과·실행 승인·재작성안이 아니다. 아래 지적은 기존 문서를 고치지 않고 별도로 기록한 것이다. 감사 중 코드·학습·시뮬레이션을 실행하지 않았고, 모든 코드 근거는 정적 읽기다.

## 0. 감사 범위와 근거 표기

| 표기 | 문서 |
|---|---|
| [F] | `docs/documents/review/proposal_feedback_iotj_20261022.md` (독립 검토, MUST FIX 5항) |
| [L] | `docs/research/literature_insights/comm_limited_relay_reuse.md` (문헌 정리) |
| [POS] | `docs/large_scale/REPORT_RESEARCH_POSITIONING.md` (프로젝트 자체 차별점 문서) |
| [R] | `docs/research/report/009_LARGE64_COMMON_BENCHMARK_AND_LARGE16_FAULT_TRAINING.md` (통계 방법론) |
| [C] | `docs/research/proposal/20261102_confirmatory_protocol.md` (확증 프로토콜) |
| [BN] | `docs/research/proposal/20261102_related_work_boundary_winfield.md` (경계 노트) |
| [W] | `C:/AIMLAB/thesis/raw/Safety in numbers - fault-tolerance in robot swarms.md` (일차 출처 추출본) |
| [PRO] | `docs/documents/proposal/iotj_proposal/research_proposal_iotj_20261022.md` (IoT-J 제안서 초안) |

코드 근거는 프로젝트 루트 상대경로다. [PRO]는 [F:16]이 검토 대상으로 지목한 문서이며, 지시 목록에는 없었으나 [C]의 일차 endpoint 변경을 판정하려면 필요해 함께 읽었다.

## 1. 먼저: 일차 출처 재대조 결과 (지어낸 인용 없음)

[BN]이 [W]에 건 인용을 원문 추출본에서 전수 대조했다. **확인한 범위에서 허위 인용·왜곡은 없다.**

- H1 서술: "Robot(s) with fault H1 become - in effect - stationary but, given that their wireless communication and other electronic systems continue to function, they remain within the wireless ad hoc network of the swarm. These robots continue to fully contribute to the swarm aggregation and ad hoc network emergent behaviours." ([W:405–411]) → [BN:7]의 "응집과 ad hoc network에는 계속 기여" 및 [BN:9]의 "원문은 aggregation과 ad hoc network에 대한 기여를 명시적으로 인정한다"는 정확하다.
- anchoring: "robots with motor failure will have the effect of physically anchoring the swarm, either impeding or, at worst, actually preventing the swarm from moving toward its target" ([W:414–420]), 효과 라벨 E1 ([W:423–425]). → 정확하다.
- H6: "They will be wirelessly disconnected from the swarm and will be treated, by the swarm, as static obstacles to be avoided. … it is the most benign as far as the overall swarm is concerned. … It is, in fact, the least serious hazard." ([W:524–533]) → [BN:7]의 "가장 온건한 고장" 정확하다.
- 결론부의 역순위: "remarkably tolerant to the complete failure of robot(s) but - perhaps counter-intuitively - is less tolerant to partially failed robots" ([W:723–726]) → [BN]이 주장하는 "이 프로젝트에 필요한 순위와 반대" 정확하다.
- 범위 한정: FSM 3계층(`forward`/`avoidance`/`coherence`)은 [W:492–496]에, 단일 홉 ID 방송과 "100 or 10,000"은 [W:199–205]에 있다. [BN:21]이 "'100 or 10,000'은 확장성 설명이지 검증 규모가 아님"이라고 미확인 처리한 것도 타당하다 — 원문 스스로 "FMEA is, at this stage, essentially qualitative"([W:331–332])라고 적고, H1/H6 비교에 고정 대수를 제시하지 않는다.
- Table 3([W:544–586])에서 H1은 Aggregation·Ad hoc network 열에 효과 없음(`-`)이고 E1은 Beacon taxis·Obstacle avoidance·Encapsulation 세 행에만 나온다. [BN:7]이 "beacon taxis처럼 군집이 이동해야 할 때"로 한정한 것은 표와 일치한다.

[R]에 건 인용도 전수 대조했고 모두 정확하다: 시드 짝 차이+평가 시드 재표집 부트스트랩과 학습 시드 미포함([R:78–79]), 사전 등록 바닥 `|C0 s13 − C0 s7|`와 보수적 3시드 바닥([R:80–84], 표 [R:94–98]), 16대 미도달 120 처리와 C0 시드 하나라 바닥 없음([R:186–189]), 팀 전체 지도 공유([R:259–260]), 2000~4000회 재표집([R:288]).

### 1.1 그러나 [BN]은 반대 근거를 과소 인용했다 (중대)

[BN:25]는 [W]에서 국소 연결·H1·FSM·H6·결론만 인용 경로로 올렸고, **§4.2 신뢰도 모델을 전혀 다루지 않았다.** 그 절은 이 프로젝트의 64대 arm에 정면으로 걸린다.

- 다중상태 신뢰도 모델 `R = (1 − p1)^N − p6^N` ([W:679–681]). `p1`은 H1(이동 불능·통신 유지) 확률이다. `(1 − p1)^N` 항 때문에 **N이 커지면 H1 때문에 신뢰도가 단조로 떨어진다.**
- "this analysis does give surprisingly low 'optimum' values for swarm size N. For example if p6 = 0.1 … and p1 = 0.001 we find the optimum swarm size is between 3 and 4 robots!" ([W:687–691])
- "this analysis strengthens the conclusion of the FMEA of the previous section, that we need to endeavour to minimise, or ameliorate, the likelihood of hazard H1." ([W:697–700])

즉 일차 출처는 H1에 대해 "해롭다"에 그치지 않고 **"규모가 커질수록 더 해롭다"**를 모델로 제시한다. [C:34]는 16대와 64대 둘 다 통과를 요구하므로, 반대 근거가 가장 강한 지점이 바로 전체 주장의 통과 조건이다. [BN:21]의 비교표 Winfield 행에도, [BN:36]의 "원고에 유지할 경계"에도 이 논증이 없다. 덧붙여 [L:173]이 우선순위 2번으로 올린 Bjerknes & Winfield 2010(규모가 커지면 부분 고장 하 신뢰도 저하)은 **여전히 미확인이고 [BN]에 등장조차 하지 않는다.** 규모 결합 규칙을 쓰려면 이 두 항목을 먼저 처리해야 한다.

### 1.2 [BN]이 빠뜨린 유리한 단서 (균형상 같이 적어야 한다)

[W]는 anchoring을 각주로 스스로 한정한다: "Simulation studies suggest that swarm taxis 'pull' can overcome the anchoring force, in some cases. This phenomenon needs further investigation." ([W:436–438]) [BN]은 이 완화 단서를 적지 않았다. 반대 근거를 인용할 때 원문의 자기 한정도 같이 적어야 양방향으로 정직한 인용이 된다.

### 1.3 [BN]이 기제 수준으로 논증하지 않아 약해진 부분

[BN:7]은 범위 축소 근거를 "reactive, emergent, beacon-taxis swarm 모델의 FMEA 결과이며, 학습된 frontier-selection policy와 명시적인 component-wise map sharing의 결과가 아니다"로만 적었다. 이는 **모델 이름이 다르다**는 논증이고, 심사위원에게는 약하다. 실제 기제는 더 구체적이고 더 유리하다.

- [W]에서 H1이 해로운 이유는 로봇의 **이동이 연결성에 결합**되어 있기 때문이다. 연결이 끊기면 β 문턱 규칙이 180° 선회를 강제하고([W:219–228]), 그 결합이 정지 노드를 "닻"으로 만든다.
- 이 프로젝트에는 그런 결합이 없다. 목표는 정책이 고르고 저수준 이동은 A*다. 오히려 `social_margin_bonus`는 "every sensed neighbour is at least 3 cells away"일 때 보너스를 주어 **분산을 보상한다**(`env.py:174`, 계수·거리 정의 `env.py:108–109`).

기제를 이렇게 쓰면 범위 축소가 훨씬 단단해진다. 반면 프로젝트에는 [W]에 없는 **다른** 물리 결합이 있다: 고장 로봇은 통과 불가 장애물이고([POS:19]), 아직 모르는 잔해로 경로를 짜면 move resolver가 그 자리에서 막는다(`sim2d/component_maps.py:17–19`). 16대 평가에서 거절 이동 교착이 이미 관찰됐다([R:229–230]). 이 경로는 아래 2.2의 confound와 맞물린다.

## 2. 내부 정합성 (지시 1)

### 2.1 [C]의 일차 endpoint는 프로젝트가 주장하려는 가치 경로를 측정하지 못한다 (최우선)

[C:16]은 일차 endpoint를 "생존 로봇들의 belief union이 처음 95% coverage에 도달하는 horizon-capped 결정 수"로 둔다. [F:26]도 "살아 있는 로봇 지도 합집합"이라고 썼다. 코드에서 이 합집합의 정의는 확정되어 있다.

- "`global_map` is the union of the beliefs of the robots that are not SHUTDOWN ('what the surviving robots hold between them'); coverage, the team reward term and termination are computed from it" (`sim2d/component_maps.py:25–27`).
- 통신 그래프 노드 자격도 `alive = status != AgentStatus.SHUTDOWN` (`sim2d/comm.py:158`)이고, ACTUATOR_FAILED는 노드로 남는다(`sim2d/comm.py:3–6`, `sim2d/component_maps.py:21–23`).

따라서 **ACTUATOR_FAILED 로봇이 관측한 셀은 forwarding ON/OFF와 무관하게 항상 합집합에 들어간다.** 결과는 두 가지다.

1. [L:137]이 이 주제의 남는 가치로 지목한 "넘기지 못한 지도의 보존"은 **일차 endpoint를 전혀 움직이지 못한다.** 보존 경로의 기여는 구조적으로 0이다. (SHUTDOWN에서는 보존이 endpoint에 보이지만 — "coverage can drop when a robot that held unshared cells shuts down", `sim2d/component_maps.py:26–27` — SHUTDOWN은 [C]의 개입 대상이 아니다.)
2. [C:20]은 "생성·저장된 정보와 생존 로봇에 실제 전달된 payload를 구분해 기록한다"고 요구하지만, 기록된 payload가 일차 endpoint에 도달하는 경로가 설계상 없다. 심사위원은 왜 재는지 물을 것이다.

남는 민감 경로는 **성분 병합(bridging)** 하나다. 즉 [C]가 실제로 재는 것은 "정지 노드 하나가 성분을 이어 주어 생존 이동 로봇들의 잔여 미탐사 셀 소거가 빨라지는가"다. 이는 [C:12]의 주 질문 문장과 [BN:17]의 비교표 행이 암시하는 범위보다 좁다. 두 문서 모두 이 축소를 적지 않았다.

부가로 용어가 미정의다. [C]는 "생존 로봇"을 정의하지 않는다. 코드 규약(비SHUTDOWN)을 따르면 위와 같고, 이동 가능 로봇만으로 좁히면 고장 시점에 합집합 coverage가 **감소**할 수 있어 "처음 95% 도달"이라는 최초 도달시간 자체가 비단조 수열에서 모호해진다. 어느 쪽이든 명시가 필요하다.

### 2.2 "forwarding만 바꾼다"가 성립하지 않는다 — `known_failed` 자기보고 confound (최우선)

[C:20]은 "지도, 초기 배치, 고장 로봇, 고장 시점, 고장 위치, 센싱 상태 및 저장 내용을 짝지어 forwarding만 바꾼다"고 선언한다. 그런데 고장 로봇의 **위치 지식**이 같은 성분 병합 채널을 타고 흐른다.

> "A robot knows the cell of a failed robot when the two were in one component at the moment it failed, when an ACTUATOR_FAILED robot is in its component (it reports itself), or when it detects the body" (`sim2d/component_maps.py:13–16`)

ON에서는 고장 로봇이 자기 성분에 **자기 위치를 보고**하므로 그 성분 로봇들은 잔해를 피해 경로를 짠다. OFF에서 forwarding이 성분 병합 참여를 끊는 방식으로 구현되면 그 보고가 사라지고, 로봇들은 잔해를 눈으로 탐지할 때까지 그 셀로 경로를 짜 move resolver에 막힌다(`sim2d/component_maps.py:17–19`). 즉 측정되는 ON−OFF 차이는 **(i) 지도 중계와 (ii) 잔해 위치 지식에 따른 막힘 감소**를 묶는다.

이것은 [F:36–40]과 승인 조건 3([F:66])의 핵심을 깨뜨린다. [F:40]은 "'고장 노드가 relay를 유지했기 때문'이라는 해석은 radio-only 대조가 그 효과를 식별한 뒤에만 사용한다"고 못 박았다. 현재 설계는 radio-only 대조를 선언하지만 실제로는 두 인자를 묶은 대조다. [C]·[BN] 어느 쪽도 `known_failed` 채널을 언급하지 않는다.

### 2.3 OFF arm을 만들 스위치가 현재 평가 경로에 없다

- `sim2d/comm.comm_graph`에는 **노드별 forwarding 토글이 없다.** 노드 자격은 `status != SHUTDOWN` 하나로 결정되고(`sim2d/comm.py:158`), 반환되는 `relay_ids`는 ACTUATOR_FAILED 집합을 그대로 쓴다(`sim2d/comm.py:188`).
- `forwarding_enabled`는 `CommTransport`에만 있다(`sim2d/comm.py:301,304–311,459–462`). 그런데 `CommTransport`는 저장소 전체에서 **`tests/test_comm_transport.py`에서만 쓰인다**(`tests/test_comm_transport.py:86`이 유일한 토글 사용처). 환경·평가 경로에 연결되어 있지 않다.
- ComponentMapEnv의 통신 모델은 즉시·무손실 병합이다: "instant lossless component union; no packet/latency model" (`sim2d/external_maps.py:216`), 성분 병합 규칙은 `sim2d/component_maps.py:7–10`.
- 기존 수단으로 "통신만 끄기"에 가장 가까운 것은 SHUTDOWN이지만, 그것은 센싱·저장·합집합 소속까지 함께 바꾸므로 [C:12]가 스스로 금지한 confound다.

따라서 OFF arm은 **"합집합 소속·센싱은 유지하되 성분 병합 참여만 끄는" 신규 노드 플래그를 새로 구현해야 한다.** [C:48]의 480 episode 시작 예산과 [C:3]의 D+5 잠금 일정은 이 미구현 개입을 전제로 적혀 있고, 구현·검증 항목으로 적혀 있지 않다. [F:94]는 이미 "실제 실험에서 위치·센싱·저장 내용을 고정한 채 forwarding만 전환하고, payload 생성부터 수신까지 같은 기록으로 확인하기 전에는 relay-only 인과효과가 입증되지 않았다"고 적었다.

### 2.4 [C]의 통계·판정 규칙이 [F]보다 강한 곳과 약한 곳

**[F]보다 강한 곳 (적절하며 그대로 유지할 만하다).**

- 실용 효과 문턱의 출처 분리와 잠금 일정: 5%가 동결 상수가 아니라는 명시, D+1 근거·D+5 잠금([C:3,26,28]). [F:52,68]은 pilot 기반 반복수만 요구했으므로 이는 요구 이상이다.
- 009 수치의 **재사용 거부**: "기존 전역 지도 실험의 잡음 바닥 수치를 수정 없이 재사용하지 않는다"([C:26])는 [R:259–260](통신과 무관하게 팀 전체 지도 공유)·[R:186–187](16대 바닥 없음)에 비추어 정확하다. 이 문서에서 가장 잘 된 판단이다.
- 부호 규약 고정과 009 표 부호 복사 금지([C:18] vs [R:78]).
- MUST FIX 1의 해소 방향: coverage를 일차 임무로 되돌린 것은 [F:28]이 제시한 "범위를 좁히려면" 선택지와 일치한다.
- 사후 구제 금지([C:38])와 null의 자동 승격 금지([C:52]), 그리고 [C:54]에서 그 금지 규칙이 피드백 원문에 없는 이번 지시의 요구임을 구분한 것.

**[F]보다 약한 곳 (보완이 필요하다).**

1. **PRoID-Safe·IR2 정합 기준선이 없다.** MUST FIX 2([F:30–34])와 승인 조건 2([F:65])는 두 선행을 "목적·관측·메시지·비용 조건을 맞춘 기준선"으로 두라고 요구했고, 2차 검토([F:86])는 그 변형 설계를 실험 프로토콜에 고정하라고 요구했다. [C:48]의 두 정책은 "learned + non-learned frontier baseline"이고 둘 중 어느 것도 PRoID-Safe·IR2 변형이 아니다.
2. **IoT 통신 증거가 요구사항에 들어 있지 않다.** [F:46]은 메시지 종류·payload byte·재전송·패킷 손실·지연·큐·전송 완료·radio 가동시간 계측 또는 에뮬레이터 연결을, [F:54]·[F:93]은 투고 전 최소 조건으로 못 박았다. [C]에는 "통신 반경과 비용 조건은 평가 전에 고정한다"([C:20])와 payload 구분 기록만 있다. 역설적으로 계측 자산은 이미 있다 — `CommTransport`는 지연·대기·radio 점유·드롭·goodput·재시도를 전부 집계한다(`sim2d/comm.py:323–328`). 다만 "no interference or shared-channel contention is modeled"(`sim2d/comm.py:296–297`)이므로 검증된 에뮬레이터는 아니다. **현 상태로 [C]를 그대로 실행하면 비용 0의 즉시 성분 동기화 결과만 나오고, 이는 [F:54]가 "그 근거가 부족하다"고 지적한 바로 그 조건을 재생산한다.**

   감사 시점에 실물 링크 쪽 자산이 별도로 존재한다(미추적 신규 문서): `docs/equipment/LoCoBot/SPEC_COMMUNICATION.md`(하드웨어 공칭값, 1–4행에서 "링크 품질(RSSI, 패킷 손실, 처리량)을 실측한 자료는 이 저장소에 없다"고 명시)와 `docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md`(측정 절차, 측정값을 `CommConfig` 매개변수로 옮기는 표, 도구 `scripts/measure_link.py`). **절차와 도구는 있고 측정값은 아직 없다.** [C]는 두 문서를 참조하지 않는다. [F:46,93]을 충족하는 가장 짧은 경로는 이 절차로 얻은 실측값을 `CommConfig`에 넣고 `CommTransport`를 평가 경로에 연결하는 것이므로, [C]의 D+5 잠금 항목에 이 연결을 넣을지 결정해야 한다.
3. **학습 시드·체크포인트 반복이 없고 분포 외 평가 문제가 미처리다.** [C:48]은 규모·정책당 60쌍만 배정하고 "학습 반복이나 별도의 pilot 비용이 이 산식에 자동 포함되는 것도 아니다"라고 적는다. [PRO:173]은 5개 독립 학습 시드를 예산안으로 잡았고, [R:263]은 학습 시드 하나짜리 결과를 학습 조건의 효과로 일반화하지 말라고 한정했다. 더 큰 문제는 기존 체크포인트가 **팀 전체 지도 공유 환경**에서 학습된 것이라는 점이다([R:259–260]). component-map은 다른 환경이므로 재학습하거나 분포 외 평가임을 명시해야 하는데 [C]는 어느 쪽도 적지 않았다.
4. **정책 간 상호작용 검정이 없다.** [C:38]은 "비학습 기준선 결과로 학습 정책의 실패를 대체하지 않고, 두 정책의 ON/OFF 결과를 구분해 보고한다"까지만 정한다. [C:42–44]의 통계는 조건별 짝 차이 부트스트랩뿐이고 정책 간 효과 차이를 검정하는 절차가 없다. 그런데 [L:201–202]는 "그래프에 남기기만 해도 이득의 대부분이 나온다면 학습의 몫이 없다"고 적었고, [L:159–160]의 빈틈 문장은 "학습된 목표 선택 정책의 16~64대 팀에서"를 포함한다. 비학습 기준선의 이득이 같거나 크면 빈틈 문장의 "학습된"이 역할을 못 한다. 그 경우의 판정이 사전 등록되어 있지 않다. 참고로 [R:272–273]은 학습 정책이 단순 그리디 frontier보다 나은지조차 아직 공통 벤치마크로 확인되지 않았다고 적는다.
5. **혼합 결과의 판정 이름이 없다.** [C:34–37]의 판정은 성공·반증·불확정·유해 네 가지이고, 전체 주장은 두 규모 동시 통과를 요구한다. "64대 실패·16대 통과"는 어느 판정에도 속하지 않으며, [C:38]의 사후 구제 금지 때문에 규모 의존성으로 재서술하는 것도 막혀 보인다. 그런데 [R:257–258]은 **"64대는 과제가 포화돼 있다. 모든 조건에서 성공하고 가장 큰 효과가 R0.5의 약 2스텝이다. 통신·고장·보상 개입의 차이를 보려면 더 어려운 설정이나 16대 규모가 필요하다"**고 적는다. [C:10]의 인용 범위(`257–266`)는 이 두 행을 형식상 포함하지만, 붙은 설명은 "미도달 horizon 처리 및 일반화 한계"뿐이고 **[C] 본문 어디에도 포화 판정이 언급되지 않는다.** 규모·바닥을 실제로 논하는 [C:26]의 인용은 `259–264`로 시작해 포화 행을 비껴간다. 즉 전체 주장이 자기 보고서가 포화라고 판정한 규모의 통과에 걸려 있는데 그 판정이 계획에 반영되지 않았다. 반대 방향으로 16대는 천장이 가깝다 — 실패 에피소드의 coverage가 0.82~0.95이고 대부분 0.9를 넘는다([R:203]) — 그래서 OFF arm의 검열 비율이 유의미할 수 있는데 [C]에는 검열률이 높을 때의 사전 규칙이 없다. 요컨대 두 규모가 서로 반대 이유로 여유가 좁은데, 두 규모 결합 규칙이 그 위에 올라가 있다.

### 2.5 미기록 결정: 일차 임무가 두 문서에서 다르다

[PRO:106]은 "주 목적은 고정 임무 시간 `H` 내 완료한 작업 비율 `C_H`"이고 [PRO:179]는 "주 지표는 고정 시간 내 작업 완료율이다"다. [C:16]은 `T_union95`다. 수신자도 다르다 — [PRO:110]은 고정 관제 노드, [C:16]·[BN:17]은 생존 로봇 belief union이다.

이 자체는 모순이 아니다. [PRO:110]이 스스로 "이 임무 변경을 채택하지 않으면 coverage를 주 지표로 하는 별도 프로토콜을 작성해야 하며 두 임무를 하나의 확인적 검정으로 합치지 않는다"고 예고했고, [C]는 그 별도 프로토콜에 해당한다. **문제는 채택 결정이 어디에도 기록되지 않았다는 것이다.** [C]는 작업 임무 비채택을 선언하지 않고 [F:26,44,52]만 인용한다. [PRO:209]의 "추가로 필요한 결정"에는 여전히 그 선택이 열려 있고, [F:85]와 [F:103]은 이 범위 결정을 1·5·7·10절과 제목까지 정합시키라고 요구했다. 현 상태로는 제안서 제목·§6.3의 비용 인지 점수 `V(a)`([PRO:118–124])·§8 원고 구조([PRO:193])가 모두 작업 조율 기반이고, [C]는 그 방법을 전부 뺀 채 환경 특성의 2수준 절제만 남긴다.

여기서 더 큰 문제가 파생된다 — 3.2 참조.

## 3. 과대주장 점검 (지시 2)

### 3.1 주장 문장 자체는 좁다

[C:12]의 주 질문과 [BN:17]의 비교표 행은 수신자·개입·규모를 명시한 좁은 문장이다. [BN:7]은 "이 프로젝트는 '통신 가능한 고장 로봇을 남기는 것이 항상 유익하다'고 주장해서는 안 된다"고 명시적으로 금지하고, 양의 효과를 얻어도 anchoring 위험을 부정하지 않는다고 적는다. [L:150–155]의 "더는 할 수 없는 주장" 목록과도 충돌하지 않는다. 즉 **지시가 우려한 "고장 로봇이 통신을 유지하면 일반적으로 유익하다"는 읽기는 본문 주장 문장에서는 막혀 있다.** 남은 누출 지점은 아래 셋이다.

1. **[C]의 제목.** "IoT-J confirmatory protocol: 고장 노드 forwarding의 실용 효과"([C:1])에는 component-map, 생존 로봇 합집합, 16/64대, 고정 지도, 비용 0 통신 가정이 전부 빠져 있다. 원고 제목·abstract로 그대로 올라가면 [BN:7]이 금지한 일반 주장으로 읽힌다. [POS]·[PRO]에 축소 전 제목이 남아 있는 상황에서는 더 위험하다.
2. **"전체 주장"이 글로 적혀 있지 않다.** [C:34]는 "두 규모 모두 통과해야 **전체 주장**을 수용한다"고 하지만 그 전체 주장 문장이 [C] 어디에도 없다. 사전 등록에서 수용 대상 문장이 미기재인 것은 결함이다 — 사후에 범위를 넓혀 쓰는 것을 막는 장치가 없다.
3. **보존 경로를 암시하는 서술.** [C:20]의 "저장 내용"·"실제 전달된 payload" 기록은 보존 가치가 측정되는 듯 읽히지만 2.1에서 보인 대로 endpoint에 경로가 없다.

### 3.2 그러나 심사위원이 받아들일지는 (b)에서 걸린다

PRoID-Safe·IR2·Khadidos 2017·Winfield & Nembrini를 아는 심사위원을 가정하면:

- **(c) Winfield 반례를 견딜 만큼 좁은가 — 대체로 그렇다.** 기제가 다르다(1.3). 단 64대 arm은 [W:679–700]의 규모 논증에 직접 걸리므로 1.1을 처리해야 한다.
- **(a) 비자명한가 — 조건부로 그렇다.** 효과 크기에 달려 있다는 [L:5–7,162]의 판단이 그대로 유효하다.
- **(b) 기존 문헌이 이미 답하지 않았는가 — 여기서 가장 크게 걸린다.** 2.1에서 보인 대로 endpoint를 `T_union95`로 고정하고 고장 로봇을 합집합 안에 두면, 측정되는 것은 **"정적 노드 하나를 통신 그래프에 추가했을 때의 연결성 섭동이 탐사 시간을 줄이는가"**로 환원된다. 이 질문의 선행은 희박하지 않다. C2-Explorer는 통신 범위 5/10/15 m에서 탐색 시간 43.0/36.2/31.8초를 보고했고([L:89–90]), SubT 현장 시스템은 의도적으로 통신 노드를 떨어뜨리며 그것이 늘 도움이 되지는 않는다는 근거까지 남겼고([L:93–96]), 무선 센서망에는 정지 중계 배치 문헌이 쌓여 있다([L:71,151]). 프로젝트 자체도 R0.5/LOS30 스윕으로 연결성→스텝 관계를 이미 측정했다([R:112–117]).

  이 환원 아래에서 신규성은 "그 정적 노드가 의도적으로 배치된 것이 아니라 **고장 난 로봇**이다"라는 한 가지에만 기댄다. 그런데 측정되는 인과 채널이 순수 그래프 연결성이라면, "고장"은 노드의 **출처**에 대한 서술이고 **기제**의 차이가 아니다. 심사위원은 정확히 이 지점을 공격할 것이고, [C]·[BN] 어느 쪽도 이 반론을 예상하지 않는다. [L:159–160]의 빈틈 문장이 "감지·통신은 되는 로봇을 정지 노드로 남겼을 때의 효과"라고 쓴 것과, [C]가 그중 보존 채널을 endpoint에서 떨어뜨린 것 사이의 간격이 여기서 비용으로 나타난다.

### 3.3 제안 방법이 없는데 알고리즘 기여를 기대할 수 없다

[C:48]의 두 정책은 **같은** ON/OFF 개입을 받는다. 즉 대조는 정책이 아니라 환경 특성이다. 설계상 "제안 방법이 기준선보다 낫다"를 보일 arm이 존재하지 않는다. [F:95]는 "기준선을 넘지 못하면 논문은 유용한 측정·실패 분석을 제공할 수 있어도 독립적인 조율 알고리즘 우월성을 주장할 수 없다"고 적었다. 현 [C]는 그 기준선 비교를 수행하지 않으므로, **양의 결과가 나와도 알고리즘 기여가 아니라 환경 특성 측정이다.**

[C:52]는 null을 방법론 기여로 자동 승격하는 것을 금지한다. 그런데 대칭 금지가 빠져 있다 — positive 결과를 알고리즘 기여로 승격하는 것도 금지해야 한다. [L:162]("새로움은 생각이 아니라 이 조합과 측정에 있다")와 [C]는 "측정 논문" 노선에서 일치하고, [F:34,65,95]와 [PRO]는 "알고리즘 기여" 노선을 요구한다. **세 문서가 같은 노선을 가리키지 않는다.** 어느 노선인지 먼저 결정해야 하며, 측정 노선을 택한다면 [F]의 승인 조건 2를 충족하지 못한 채 투고하게 된다는 사실을 명시해야 한다.

## 4. [POS] 대비 공백 (지시 3)

**질문에 대한 답: [C]는 `AgentRole=RELAY` 라벨에 기대지 않는다. 올바르게 벗어났다.** 근거는 셋이다.

1. [C] 전문에 `AgentRole`·`RelayAssignmentPolicy`·`GreedyCDSPolicy`·역할 배정이 한 번도 나오지 않는다. 개입은 forwarding ON/OFF 하나다([C:12,20]). [BN:17]의 프로젝트 행도 같다.
2. 실제로 기대는 것은 하드웨어로 강제되는 노드 자격이다 — ACTUATOR_FAILED는 그래프 노드로 남고 성분을 이을 수 있다(`sim2d/component_maps.py:21–23`, `sim2d/comm.py:3–6`). [POS:19]가 "하드웨어 사실에 따라 자동으로 이미 일어나는 실제 동작"이라고 구분한 쪽이다.
3. 애초에 쓸 수 없다. 본선 환경은 relay policy를 거부한다: `raise ValueError("ComponentMapEnv does not support a relay policy yet")` (`sim2d/component_maps.py:94–95`), scope에도 "no relay policy"(`sim2d/component_maps.py:30`). [PRO:165]도 "동적 relay 정책은 현재 `GreedyCDSPolicy`를 포함하되 성분 지도 통합을 먼저 구현·검증해야 한다"고 적는다.

**그러나 [POS] 자체가 갱신되지 않은 채 남아 있고, 이것이 실질적 위험이다.**

- [POS:7] 차별점 1은 "고장 로봇의 이중 인식(장애물이자 동시에 통신 릴레이) — 4개 REPORT 전부에서 전례가 확인되지 않음"이고, [POS:21]은 "미확인 문헌 범위 내에서는 없음", [POS:26]은 "직접 전례 없음"이다. 그런데 [L:150]은 **"'고장 로봇을 통신 중계로 다시 쓰는 생각이 새롭다.' Khadidos 2017이 제안하고 시뮬레이션했다"**고 못 박고, [L:118–119]는 "이 논문이 같은 문장을 먼저 썼다. 비교 설계도 우리가 하려던 것과 같다"고 적는다. [POS]는 2026-09-29 커밋이고 [L]은 2026-10-06 작성·10-22 커밋이다. **[POS]에는 폐기·대체·정정 표시가 없다.** 엄밀히는 [POS]가 "이번에 읽은 15편 어디에도 없다"로 범위를 한정했으므로 거짓 진술은 아니지만, 제목 문장과 §2의 "전례 없음"은 신규성 주장으로 읽히고 심사위원은 Khadidos로 반박할 것이다.
- [POS:11] 차별점 3(GreedyCDSPolicy, CDS 기반 릴레이 배정)과 [POS:30]은 여전히 차별점으로 제시되어 있다. 본선 환경에서 사용 불가이고([POS:19] 스스로 "라벨일 뿐", `sim2d/component_maps.py:94–95`) [C]가 쓰지 않는 기능이다.
- [POS:46]은 `relay_exploration_scale`로 RELAY 역할의 기능적 비용이 정의·구현됐다고 적지만, 같은 줄에서 이동·통신·관측 구성은 여전히 제약하지 않는다고 정정한다. 이 기능은 본선 환경에서 쓸 수 없다(위와 같음).
- **용어 위험:** 코드가 ACTUATOR_FAILED 집합 자체를 `relay_ids`라 부르고(`sim2d/comm.py:45,188`) `AgentRole.RELAY`는 별개다. 원고에서 "relay"가 두 뜻으로 읽힐 수 있다. 어느 쪽을 가리키는지 고정하고, 정책 배정 역할은 범위 밖임을 명시해야 한다.
- 부수적으로 [L:172]의 우선순위 표는 Winfield를 아직 "미확인. 출판사·EPFL 저장소가 자동 내려받기를 막는다"로 적고 있다. [BN:9]가 원문 확인을 밝혔으므로 이 행은 이제 낡았다. [BN:9]는 "기존 노트를 수정하지 않는다"고 적었으니 의도된 분리이지만, 두 문서를 따로 읽는 사람에게는 상충으로 보인다.

## 5. 심사위원이 물을 것 중 아직 답이 없는 것 (지시 4)

| # | 질문 | 기존 문서에 답이 있는가 |
|---|---|---|
| Q1 | 고장 로봇이 합집합에 포함되는데(`sim2d/component_maps.py:25`) forwarding이 `T_union95`를 어떤 경로로 움직이나? 기록한 payload([C:20])는 왜 endpoint에 영향이 없나? | **진짜 공백.** [C]·[BN]·[F]·[L] 어디에도 없다. 2.1 참조. |
| Q2 | ON이 지도 중계와 함께 잔해 위치 지식(`known_failed` 자기보고, `sim2d/component_maps.py:13–16`)까지 주면 radio-only 인과 주장이 성립하나? | **진짜 공백.** 요구는 있으나([F:36–40,66,94]) 이 채널을 식별한 문서가 없다. 2.2 참조. |
| Q3 | 비용 0의 즉시 성분 병합(`sim2d/external_maps.py:216`)에서 얻은 결과가 IoT-J 기여인가? payload·지연·손실·큐·radio 가동시간은? | **부분적 답.** 요구는 [F:46,54,93]과 [PRO:157](E4)에 있고 계측 자산은 `sim2d/comm.py:323–328`에 있다. 그러나 [C]의 요구사항에 들어 있지 않고 `CommTransport`는 평가 경로에 연결되지 않았다(2.3). 실질 공백이다. |
| Q4 | 정적 노드 하나를 추가하는 것이 통신 반경 스윕([L:89–90], [R:112–117])이나 의도적 중계 배치([L:93–96,151])와 왜 다른 기여인가? | **진짜 공백.** [L:159–160]은 조합의 빈틈을 적었지만 endpoint 축소 후의 이 반론은 다루지 않는다. 3.2 참조. |
| Q5 | 64대에서 효과가 없으면(자체 포화 판정 [R:257–258], Winfield 규모 논증 [W:679–700]) 무엇을 주장하나? 16대만 통과한 결과의 판정은? | **부분적 답.** [C:38]의 사후 구제 금지로 정직성은 확보됐으나 혼합 결과의 판정 이름이 없고([C:34–37]) [R:257–258]이 인용되지 않았다. 2.4-5 참조. |
| Q6 | 평가하는 학습 정책은 component-map 환경에서 학습한 것인가? 학습 시드는 몇 개인가? | **진짜 공백.** 기존 체크포인트는 팀 전체 지도 공유에서 학습됐고([R:259–260]) 일반화 한정도 적혀 있다([R:263]). [PRO:173]은 5시드 예산을 적었지만 [C:48]은 학습 반복을 예산에 넣지 않았다. |
| Q7 | 비학습 기준선의 ON−OFF 이득이 학습 정책과 같거나 크면 "학습된 목표 선택"이라는 빈틈 한정([L:159–160])은 남는가? | **부분적 답.** [L:201–202]가 질문을 제기했고 [C:38]이 대체 보고를 금지했지만, 정책 간 상호작용 검정 절차가 [C:42–44]에 없다. |

## 6. 최종 판정

**투고 준비 완료가 아니다. 제출 전 고쳐야 할 항목을 심각도 순으로 적는다.** (1~3은 실험 설계가 측정하려는 것을 측정하지 못하거나 수행 불가인 문제이고, 4~6은 판정·venue·기여 경계 문제, 7~9는 문서 정합성 문제다.)

1. **일차 endpoint가 보존 채널을 측정하지 못한다.** ACTUATOR_FAILED가 합집합에 항상 포함되므로(`sim2d/component_maps.py:25–27`, `sim2d/comm.py:158`) [L:137]이 지목한 가치의 기여가 구조적으로 0이다. "생존 로봇"을 정의하고(비단조 coverage의 최초 도달시간 처리 포함), endpoint가 bridging 채널만 잰다는 사실을 [C]와 [BN:17]에 명시하거나, 보존 채널을 보는 보조 endpoint를 별도로 정의해야 한다. (2.1)
2. **"forwarding만 바꾼다"가 성립하지 않는다.** `known_failed` 자기보고가 같은 채널을 타므로 ON−OFF는 지도 중계와 잔해 위치 지식을 묶는다(`sim2d/component_maps.py:13–19`). MUST FIX 3([F:36–40,66])의 단일 인자 분리가 깨진다. 위치 지식을 양 arm에 동일하게 주는 조건을 추가해야 한다. (2.2)
3. **OFF arm을 만들 스위치가 평가 경로에 없다.** `comm_graph`에 노드별 토글이 없고(`sim2d/comm.py:158,188`), `forwarding_enabled`는 테스트 전용 `CommTransport`에만 있다(`tests/test_comm_transport.py:86`). 유일한 기존 대안 SHUTDOWN은 [C:12]가 금지한 confound다. 480 episode 예산과 D+5 잠금 전에 구현·계약 검증 항목을 넣어야 한다. (2.3)
4. **두 규모 결합 규칙이 자체 포화 판정 위에 서 있다.** [R:257–258]("64대는 과제가 포화돼 있다 … 16대 규모가 필요하다")은 [C:10]의 인용 범위에 형식상 들어 있으나 [C] 본문에서 다뤄지지 않고, [C:26]의 인용은 `259–264`로 그 행을 비껴간다. 16대는 반대로 천장이 가깝다([R:203]). 혼합 결과의 판정 이름과 검열률 사전 규칙을 추가하고, 결합 규칙을 유지할 근거를 [R:257–258]과 대조해 적어야 한다. (2.4-5)
5. **IoT-J 통신 증거가 요구사항에 없다.** [F:46,54,93]이 투고 전 최소 조건으로 못 박은 payload·지연·손실·큐·radio 가동시간이 [C]에 없고, 현 평가 경로는 비용 0의 즉시 병합이다(`sim2d/external_maps.py:216`). 계측 자산은 있으므로(`sim2d/comm.py:323–328`) 연결·보고를 요구사항으로 올리고, 간섭·경쟁 미모델링(`sim2d/comm.py:296–297`) 한계를 함께 적어야 한다. 실물 링크 측정 절차·도구도 이미 있으나(`docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md`, `scripts/measure_link.py`) 측정값은 아직 없고 [C]가 참조하지 않는다. (2.4-2)
6. **기여 노선이 결정되지 않았다.** 두 정책이 같은 개입을 받으므로 알고리즘 우월성을 보일 arm이 없다. [F:34,65,95]의 PRoID-Safe·IR2 정합 기준선이 없고, [PRO:118–124]의 `V(a)` 방법은 빠졌다. [C:52]의 null 승격 금지에 대칭인 **positive 결과를 알고리즘 기여로 승격하는 것에 대한 금지**를 추가하고, 측정 노선을 택한다면 승인 조건 2 미충족을 명시해야 한다. (3.3)
7. **[BN]의 반대 근거 인용이 불완전하다.** Winfield §4.2의 규모 논증(`R=(1−p1)^N − p6^N`, [W:679–681,687–700])이 비교표·경계 서술에 없고, [L:173]의 Bjerknes & Winfield 2010은 여전히 미확인이며 [BN]에 등장하지 않는다. 반대로 [W:436–438]의 자기 한정("swarm taxis 'pull' can overcome the anchoring force, in some cases")도 빠졌다. 양방향을 모두 적어야 한다. 기제 수준 논증(β 문턱 결합 vs `social_margin_bonus`의 분산 보상, [W:219–228] vs `env.py:174`)으로 바꾸면 범위 축소가 더 단단해진다. (1.1~1.3)
8. **임무·수신자 변경 결정이 기록되지 않았다.** [PRO:106,110,179]의 `C_H`·관제 수신자와 [C:16]의 `T_union95`·생존 로봇 합집합이 다르다. [PRO:110]의 예고를 행사한 것이므로 모순은 아니나, [PRO:209]의 결정 항목이 열려 있고 [F:85,103]이 요구한 절 간 정합이 미완이다. 비채택 결정을 명시적으로 기록해야 한다. (2.5)
9. **[POS]가 갱신되지 않았다.** [POS:7,21,26]의 "전례 없음"은 [L:118–119,150]의 Khadidos 선점과 상충하고, [POS:11,30]의 `GreedyCDSPolicy` 차별점은 본선 환경에서 사용 불가다(`sim2d/component_maps.py:94–95`). 폐기·대체 표시 또는 범위 한정을 붙여야 한다. 코드가 ACTUATOR_FAILED를 `relay_ids`라 부르므로(`sim2d/comm.py:45,188`) 원고의 "relay" 용어도 고정해야 한다. (4절)

**인정할 점.** [C]는 009 수치를 재사용하지 않겠다는 판단([C:26] vs [R:259–260,186–187]), 부호 규약의 명시적 재정의([C:18]), 5%의 미동결 선언과 D+5 잠금([C:3,26,28]), 사후 구제 금지([C:38]), null의 자동 승격 금지와 그 규칙의 출처 구분([C:52,54])에서 [F]가 요구한 수준을 넘는다. [BN]은 일차 출처 인용이 정확하고 "항상 유익하다"는 주장을 명시적으로 금지한다([BN:7]). [C]가 `AgentRole=RELAY` 라벨에 기대지 않는 것도 올바른 전환이다(4절). 위 1~3이 해소되면 남은 항목은 문서 작업과 예산 재산정 수준이다.

**사실 확인 범위.** 코드 인용은 정적 읽기이며 실행으로 검증하지 않았다. [W]는 `thesis/raw` 추출본을 기준으로 대조했고 PDF 원본과 재대조하지 않았다. [L]의 2차 서술 항목(Bjerknes & Winfield 2010 등)과 [L:172]가 미확인으로 둔 문헌은 이 감사에서도 미확인이다. [POS]가 근거로 든 4개 REPORT_RELATED_WORK 문서는 읽지 않았으므로, [POS]의 "15편 범위 내 전례 없음"이라는 한정 자체의 타당성은 미확인이다.
