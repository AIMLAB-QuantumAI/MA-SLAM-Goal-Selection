# 시간 노후화·충돌 누적 손상 설계 (`sim2d/faults.py` 확장)

이 문서는 기존 [SPEC_LARGE_SCALE_ENV.md](SPEC_LARGE_SCALE_ENV.md) 6절(장애 주입)의 무기억(memoryless)
확률 모델에, 두 가지 이력 의존적(history-dependent) 장애 경로를 옵트인으로 추가한
설계다: (1) 에피소드 경과 시간에 따라 무작위 고장 확률이 커지는 **시간 노후화**, (2) 벽·로봇 충돌이
쌓여 임계값을 넘으면 고장으로 이어지는 **충돌 누적 손상**. 구현은 이미 완료·테스트됐다(`sim2d/faults.py`,
`env.py`, `tests/test_faults.py`, `tests/test_env_features.py`) — 이 문서는 설계 근거와 하드웨어
그라운딩을 기록한다.

## 0. 배경

기존 `step_random`(무기억 확률)과 `on_collisions`(충격량 임계값 즉시 SHUTDOWN)만으로는 "복도에서
아슬아슬하게 스치는 행동"이나 "로봇을 오래 가동하는 행동" 자체에 아무 대가가 없었다. 실생활의
가전제품처럼 "오래 쓸수록", "반복 충격을 받을수록" 고장 확률이 올라가는 모델이 필요했고, 이를 로코봇
(Interbotix LoCoBot, iRobot Create® 3 베이스 + WidowX-250 6DOF)의 실제 하드웨어 스펙 관점에서
해석하려 했다.

## 1. 하드웨어 그라운딩 (`docs/equipment/LoCoBot/`)

별도로 조사·확보한 1차 출처 스펙 모음이 `docs/equipment/LoCoBot/`에 있다(README.md +
SPEC_SYSTEM_OVERVIEW/MOBILE_BASE_CREATE3/ARM_WIDOWX250S/PAN_TILT_CAMERA/COMPUTER_POWER/
LIDAR_OPTIONAL/MASS_SIMULATION.md + `vendor/`의 Interbotix 공식 URDF·RPLIDAR 데이터시트·치수 도면
원본). 이 설계와 직접 관련된 확인 사실(전부 원문 인용, `docs/equipment/LoCoBot/SPEC_MOBILE_BASE_CREATE3.md`
§1, `SPEC_COMPUTER_POWER.md` §2):

- **Create® 3 자체 배터리**: 26 Wh, 4S 리튬이온, 공칭 14.4V(12.0–16.8V), 12.0V에서 0% 보고,
  10.8V 이하에서 자체 차단. **구동 모터와 Create3 자체 센서 전용**이다.
- **MAXOAK K2 50,000mAh 파워뱅크**: NUC 컴퓨터·팔 서보·팬틸트·카메라·라이다("감지·연산 계통")
  전용 별도 전원이며, "보통 사용 기준 약 4시간" 지속된다고 iRobot/Trossen 공식 문서가 명시한다.
  **탐사 임무 관점에서 이쪽이 실제 병목일 가능성이 높다고 본다** — 이게 떨어지면 연산도 라이다도
  안 되므로, 구동 배터리가 남아 있어도 탐사 자체가 불가능해진다. (독립 검토 지적: 이 판단은
  **해석이며 실측한 것이 아니다** — 팔·팬틸트 배선이 `SPEC_COMPUTER_POWER.md` 자체에서도 "미확인"
  으로 남아 있고, 두 전원 중 어느 쪽이 먼저 바닥나는지 비교한 실측 근거는 없다.)
- **모터(토크·전류·기어비) 스펙은 이번에 조사한 범위(iRobot 공식 문서 + 별도로 확보한
  Trossen/Interbotix 공식 자료) 안에서는 찾지 못했다** — (독립 검토 지적: 원문
  (`SPEC_MOBILE_BASE_CREATE3.md` §3)도 "조사한 문서 범위 안에 없었다"고만 적을 뿐, "iRobot이
  어디에도 공개하지 않는다"거나 "열화 곡선이 아예 존재하지 않는다"는 더 강한 주장까지는 하지
  않는다 — 이 문서가 원문보다 단정적으로 고쳐 썼던 표현을 되돌렸다.)

**결론적으로 이 설계가 가져다 쓸 수 있는 것은 "배터리는 유한하고 시간이 지나면 고갈된다"는 사실
자체이지, 정확한 소모율이나 모터 열화 곡선이 아니다.** 그래서 아래 두 메커니즘의 위상이 다르다:

- **시간 노후화(`hazard_growth`)**: 실제 배터리가 유한하다는 사실에 근거한 **물리적으로 타당한
  동기**는 있지만, "에피소드 하나가 실제 몇 분에 해당하는지"에 대한 변환 기준이 이 저장소 어디에도
  없어(2D 시뮬레이션은 애초에 로코봇을 흉내내도록 만들어진 게 아님, §2 참고) 정확한 계수를 스펙에서
  역산할 수 없다. 계수 자체는 실험 파라미터로 남긴다.
- **충돌 누적 손상(`wear_*`)**: 모터 열화 곡선을 이번에 조사한 범위 안에서는 찾지 못했으므로(위 1절
  정정 — "공식적으로 존재하지 않는다"고 단정하지 않는다), 증분·임계값 전부 **명시적인 모델링 가정**이다
  (문헌·스펙 근거 없음 — 미확인으로 표시). 보수적인 기본값(여러 번 부딪혀야 고장)으로 설계했다.

## 2. 왜 정확한 실측치를 못 만드는가 (범위의 한계)

`sim2d/`, `planners/`, `controllers/`(이 저장소의 2D 시뮬레이션, subsystem #1)는 `deploy/marl/marl_explore/config.py`
(실제 LoCoBot/Stretch 물리 스펙이 있는 "Deploy runtime", subsystem #2)를 **전혀 import하지 않는다** —
`grep`으로 직접 확인했다. `RobotLimits`(`planners/types.py`)의 `v_max=4.0`(셀/초), `radius=0.35`(셀)는
로코봇 실측치와 무관한 제네릭 값이다. 이번 설계는 그 스펙을 "장애 확률이 왜 이력에 의존하는가"에 대한
서술적 근거로만 쓴다 — `RobotLimits`의 기본값 자체는 바꾸지 않는다.

**후속(2026-09-29)**: 셀/초 단위 물리량을 실측치로 교체하는 별도 결정은 이후 진행됐다 —
[SPEC_LOCOBOT_REALISTIC_DYNAMICS.md](SPEC_LOCOBOT_REALISTIC_DYNAMICS.md) 참고(기본값은 그대로 두고
`--robot-limits-json`/`REALISTIC_LOCOBOT_LIMITS` 옵트인 오버라이드로만 반영, "1칸=1미터" 가정).

## 3. 메커니즘 1 — 시간 노후화 (`FaultConfig.hazard_growth`)

`FaultInjector.step_random(step, max_steps)`가 유효 확률을
`rate * (1 + hazard_growth * min(1, step / max_steps))`로 계산한다 — 에피소드 시작(step=0)엔
배율 1(변화 없음), 마지막으로 실행되는 스텝(`step = max_steps - 1`)에선 `1 + hazard_growth *
(max_steps-1)/max_steps`배로, `1+hazard_growth`배에 점근한다(정확히 그 배율에 도달하는 건
step 인덱스가 `max_steps`까지 갈 때뿐이며, 실제로 실행되는 마지막 스텝은 `max_steps-1`이다 —
독립 검토가 짚은 오차 이내의 표현 정정). `env.py`의 `_start_of_step_faults`가
`self.max_episode_steps`를 `max_steps`로 넘긴다. 기본값 `hazard_growth=0.0`은 기존 무기억 모델과
바이트 단위로 같다(독립 검토가 변경 전 `HEAD` 구현과 2,400회 호출을 대조해 상태·이벤트·억제
카운트·RNG 상태까지 동일함을 확인).

**해석**: 한 에피소드를 완주하는 동안 로봇이 배터리를 소모하며, 배터리가 줄어들수록(=에피소드가
진행될수록) 고장 여유가 줄어든다는 것을 표현한다. 정확한 방전 곡선이 없으므로 선형 증가로 단순화했고,
계수(`hazard_growth`)는 실험자가 정하는 파라미터다.

## 4. 메커니즘 2 — 충돌 누적 손상 (`FaultConfig.wear_enabled`, `wear_per_wall_hit`, `wear_per_agent_hit`, `wear_actuator_threshold`, `wear_shutdown_threshold`)

- `FaultInjector.accumulate_wear(step, amounts, cause)`가 에이전트별 숨은 손상치(`_wear`, 절대 `info`에
  노출 안 됨)에 `amounts`를 더하고, `wear_shutdown_threshold`를 넘으면 즉시 SHUTDOWN(중간 단계 건너뜀),
  아니면 `wear_actuator_threshold`를 넘으면 ACTUATOR_FAILED로 전이시킨다. 두 경로 모두 기존
  `max_failed_fraction`/`protect_last_active` 캡을 그대로 따른다.
- `env.py`가 두 백엔드 모두에서 호출한다: 그리드 백엔드는 `_account_collisions`(벽 wear는
  `reason==1`인 진짜 벽만 — 잔해/동적 장애물(`reason==5`, 이미 SHUTDOWN된 로봇)은 벽이 아니라
  **로봇 접촉(agent wear)으로** 부딪힌 쪽만 charge한다, 키네마틱 백엔드가 멈춰 선 로봇을 그냥
  `pairs`의 한 항목으로 다루는 것과 같은 취급), 키네마틱 백엔드는 `_execute_kinematic`(`kin.wall_hit`,
  `kin.pairs`, 한 결정(decision) 안에서 같은 로봇이 두 쌍(pair)에 걸치면 `np.unique`로 한 번만
  charge — 그리드 백엔드의 `np.union1d` 중복 제거와 맞춘 것). **증분은 그리드·키네마틱 모두
  고정값이다**(충격 크기에 비례하지 않음) — 그리드 백엔드는 이동이 항상 정확히 1칸이라 "충격
  크기"라는 개념 자체가 의미가 없기 때문에(모든 충돌이 동일 크기), 두 백엔드에 같은 방식을
  적용하는 쪽을 택했다.
  - **알려진 한계(독립 검토 지적, 아직 고치지 않음)**: 키네마틱 백엔드는 wear를 **결정
    전체가 끝난 뒤** 한 번에 반영한다 — 결정 하나가 여러 마이크로스텝으로 나뉘는데(`_run_kinematic`),
    그 결정 도중 wear가 임계값을 넘어도 그 결정이 끝날 때까지는 기존 상태로 계속 움직이고
    센싱한다(반면 충돌 붕괴(`collision_breakdown`)는 이미 결정 도중에 상태를 갱신한다). 최대
    지연은 결정 하나 분량(`max_travel_per_decision` 마이크로스텝)이며, 다음 결정부터는 정상
    반영된다 — 옵트인 기능이고 아직 어떤 실험에도 쓰이지 않아 지금 당장 고치기보다 알려진
    사실로 남긴다.
- **관측 불가 설계**: 실제 전자제품의 내부 손상을 뜯어보지 않고는 알 수 없듯,
  **마모 수치(`_wear`) 자체**는 `info` 딕셔너리에도, 관측 채널에도 절대 노출하지 않는다.
  `FaultInjector.wear` 프로퍼티는 테스트·디버깅 전용이며(값을 복사해서 반환하므로 밖에서 건드려도
  내부 상태에 영향 없음) 환경의 관측/정보 계약의 일부가 아니다. **정정(독립 검토 지적)**: 숨기는
  것은 마모의 연속값뿐이다 — 마모가 임계값을 넘어 생기는 상태 전이(`ACTUATOR_FAILED`/`SHUTDOWN`)
  자체는 기존 장애 시스템과 똑같이 `agent_status`·`fault_events`·보조 관측치에 **직접** 노출된다
  (원래도 그랬다 — 이 설계가 새로 감춘 것이 아니다). "간접적으로만 경험한다"는 예전 표현은 부정확해
  정정한다.

## 5. 검증 상태

- 단위 테스트: `tests/test_faults.py`. 통합 테스트: `tests/test_env_features.py`(그리드 백엔드에서
  벽·로봇 충돌이 실제로 wear를 쌓고 임계값에서 승격시키는지, `hazard_growth`가
  `self.max_episode_steps`를 타고 실제로 전달되는지, `"wear"`가 `info`에 없는지).
- 회귀: 전체 테스트 스위트 재실행, `tests/test_env_legacy_equivalence.py` 23/23 그대로 통과(신규
  필드 전부 기본값이 무동작이므로).

### 독립 검토 결과 (2026-09-28)

설계 문서·구현(`sim2d/faults.py`, `env.py`)·`docs/equipment/LoCoBot/` 인용 근거를 대조한
독립 검토를 받았다. **확인되어 통과한 것**:

- `hazard_growth` 공식과 확률 클램프, `hazard_growth=0.0`일 때 변경 전 `HEAD`와의 바이트 단위
  동치(2,400회 호출 대조).
- `accumulate_wear`의 `reaches_shutdown` 제외 로직(이중 카운트도, 놓친 승급도 없음, 기존 cap과의
  상호작용 포함).
- 마모 수치 자체가 관측/`info`/보조 벡터 어디에도 새지 않음(광범위하게 훑어 확인 — 단, 상태
  전이는 원래도 직접 노출됨, 위 4절 정정 참고).
- `reason==1`/`reason==5` 디코딩(1=벽/맵 밖, 5=동적 장애물)과 하드웨어 수치(Create3 배터리,
  MAXOAK 사양) 자체는 원문과 정확히 일치.
- reset·검증: injector reset 시 wear 초기화, 음수·임계값 역전 거부, 0 horizon에서 0-나누기 없이
  growth 비활성화.

**감사가 찾아 고친 것**:

1. **(medium) 그리드 백엔드에서 잔해(`reason==5`) 충돌이 마모를 전혀 쌓지 않던 문제** —
   `_account_collisions`가 `reason==1`만 벽 마모로 charge하고 `agent` 마스크는 `reason 2-4`만
   포함해 `reason==5`를 완전히 빠뜨리고 있었다(주석은 "agent-agent contact로 처리된다"고 주장했지만
   실제로는 어디서도 처리되지 않았음). 부딪힌 쪽(mover)에 `wear_per_agent_hit`을 charge하도록
   고쳤다(위 4절).
2. **(medium) 키네마틱 백엔드에서 한 결정 안에 같은 로봇이 두 쌍에 걸리면 마모가 두 배로
   붙던 문제** — `pairs.reshape(-1)`을 그대로 넘겨 같은 에이전트 인덱스가 중복되면 `np.add.at`이
   중복 가산했다. `np.unique`로 그리드 백엔드의 `np.union1d`와 같은 "한 번만 charge" 규칙에
   맞췄다.
3. **(medium) `hazard_growth=inf`가 조용히 전체 셧다운을 유발하던 문제** — 유효성 검사가
   `>= 0`만 보고 무한대를 통과시켰는데, `1 + inf * 0 = nan`이 되고 `min(1.0, cfg.shutdown_rate *
   nan)`이 `shutdown_rate=1.0`으로 평가돼(파이썬 `min`의 NaN 처리 특성) `shutdown_rate=0`으로
   설정해도 전원이 즉시 셧다운됐다. `hazard_growth`에 유한성 검사를 추가했다.
4. **(medium) `accumulate_wear`에 NaN을 넣으면 그 에이전트의 마모 비교가 영구히 무효화되던
   문제** — 음수만 거부하고 있었는데 NaN은 `< 0.0`이 항상 False라 통과했다. 유한성 검사를
   추가했다.
5. **(low) `test_hazard_growth_reaches_step_random_via_max_episode_steps`가 실제와 다른 rng를
   기준으로 기댓값을 계산하고 있었음** — "인젝터의 rng는 항상 seed 0"이라는 주석이 틀렸다(실제는
   `_fork_fault_rng`가 `np_random`에서 파생시킨 별도 스트림). 우연히 같은 개수(4/5건)가 나와
   통과하고 있었을 뿐이라, 실제 인젝터의 rng를 `copy.deepcopy`로 떠서 기댓값을 계산하도록 고쳤다.
6. **(low) `FaultInjector.wear`의 read-only 뷰가 `flags.writeable = True`로 우회 가능했음** —
   테스트·디버깅 전용이라는 문서화된 용도에 맞게, 뷰 대신 독립된 복사본(`.copy()`)을 반환하도록
   바꿔 근본적으로 닫았다.
7. **(low) "iRobot이 모터 스펙을 어디에도 공개하지 않는다"는 문구가 원문보다 단정적이었음** —
   원문은 "조사한 문서 범위 안에는 없었다"는 수준이라, 위 1절 문구를 정정했다.
8. **(medium, 문서 정정) MAXOAK 파워뱅크가 "실제 병목"이라는 문장이 해석을 사실처럼 적고
   있었음** — 팔/팬틸트 배선 자체가 원문에서 미확인이고 두 전원의 실측 비교도 없어, 위 1절에서
   "해석이며 실측이 아니다"로 명시했다.

**감사가 찾았지만 이번엔 고치지 않고 알려진 한계로 남긴 것** (옵트인 기능이라 아직 실제 실험에
쓰이지 않았고, 고치려면 `_run_kinematic`의 결정-내부 루프 구조를 건드려야 해 위험 대비 효용이
낮다고 판단):

- **(high, 타이밍) 키네마틱 백엔드의 결정-끝-후 wear 반영 지연** — 위 4절 "알려진 한계" 참고.
- 잔해 충돌·다중 접촉·`hazard_growth`+`wear` 동시 사용·`protect_last_active`와 wear의 상호작용을
  직접 재현하는 통합 테스트는 아직 없다(위 1·2번 수정은 코드 추론과 기존 유사 로직(그리드
  `union1d`, 키네마틱 `pairs`)과의 대조로 검증했지만, 전용 시나리오 테스트는 아직 못 만들었다 —
  A* 계획기가 알려진 동적 장애물을 미리 피해가 버려서 `reason==5` 거부를 직접 유발하는 시나리오
  구성이 예상보다 까다로웠다). 다음에 이 기능을 더 다룰 때 우선순위로 남긴다.

## 6. 확인이 필요한 채 남아 있는 것 (임의로 채우지 않음)

- `docs/equipment/LoCoBot/README.md`가 자체적으로 남긴 6개 미확인 항목(RPLIDAR 실장 여부, Intel
  NUC 정확한 SKU, Create3 무게/치수 1차 확인 실패, 공식 도면의 버전, WX250s 조합 총중량 불일치,
  실물 3대의 구성 동일성) — 이번 설계에는 직접 영향 없지만 향후 물리 상수를 실제로 들여올 때는
  다시 봐야 한다.
- `hazard_growth`를 "에피소드당 몇 %"로 구체적으로 잡을지는 실측 근거가 없어 실험자가
  정해야 한다 — 이 문서는 "왜 이런 형태의 함수인지"만 근거를 댄다.
- 2D 시뮬레이션의 물리 상수(`RobotLimits.v_max` 등)를 로코봇 실측치로 교체할지는 이번 설계의
  범위 밖이며 별도 결정 사항이다(§2).

## 7. 지켜야 할 규칙

- 기본 인자 경로는 바이트 단위로 기존과 같다 — 신규 필드는 전부 기본값이 기존 동작을 재현한다.
- 하드웨어 수치는 `docs/equipment/LoCoBot/`이 확인한 원문 근거만 인용하고, 그 문서 자체가
  "미확인"이라 표시한 항목은 이 문서에서도 확정된 사실처럼 쓰지 않는다.
- 양자 확장과는 무관 — 언급하지 않는다.
