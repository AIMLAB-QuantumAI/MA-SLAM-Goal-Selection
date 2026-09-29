# LoCoBot 실측 물리 상수 반영 (`config.py` / `robots.py` / 루트 2D 시뮬레이션)

`docs/equipment/LoCoBot/`에서 확보한 LoCoBot(Interbotix, Create®3 베이스 + WidowX-250 6DOF) 실측
스펙을, 서로 다른 세 서브시스템에 2026-09-29 결정에 따라 반영한 기록이다. 세 서브시스템은
독립적으로 관리되므로 반영 방식도 각각 다르다.

## 1. `deploy/marl/marl_explore/config.py` (정본, subsystem #2) — 기본값 직접 교체

`V_MAX`/`W_MAX`는 실제 하드웨어 정격이 아니라 정책 학습/배포용 값이었다(`docs/equipment/LoCoBot/SPEC_MASS_SIMULATION.md`
§7 — `deploy/marl/marl_explore/config.py`의 이 값들을 직접 대조·확인한 기록). 기존
`V_MAX[LOCOBOT]=0.30 m/s`는 실측 최고속도(0.460 m/s, 2차 출처)보다 35% 낮춘 의도적 안전마진이었다.

- **`V_MAX[LOCOBOT]`**: 0.30 → **0.460 m/s** — 안전마진 제거, 실측 최고속도 그대로 채택.
- **`W_MAX[LOCOBOT]`**: 1.0 → **2·V_MAX/track_width ≈ 3.9485 rad/s** — iRobot이 Create3 스핀 스펙을
  공개하지 않아 실측치가 없다. 차동구동 기하학 역산값(계산 추정치, 스펙 아님)으로 대신했다.
- Stretch 쪽 값은 이번 조사 범위 밖이라 손대지 않았다.
- `isaac_marl/shared_spec.py`는 `config.py`를 파일에서 직접 로드해 재노출하므로(하드코딩 복사가
  아님) 별도 동기화 작업 없이 자동으로 따라온다 — 물리 상수 일치 검사를 다시 돌려 확인했다(drift 없음).
- `config.py`의 reward-balance import-time assert(`W_AREA`/`A_NORM_TEAM`/`W_DIST`/`L_NORM`)는
  `V_MAX`/`W_MAX`와 독립적이라 이 변경으로 깨지지 않는다(확인됨).
- **남은 우려**: WX250s는 팔 질량이 PincherX-100의 2.6배(`docs/equipment/LoCoBot/SPEC_MASS_SIMULATION.md`
  §3)라, 안전마진 없이 급회전하면 전복 위험이 이전보다 커진다. 정량적 안전 한계는 미확인 —
  실물 로봇에 검증 없이 그대로 적용하지 말 것(시뮬레이션/정책 학습 전용 결정).

## 2. `isaac_marl/isaac_marl/tasks/active_slam_lowlevel/robots.py` (subsystem #4) — 기본값 직접 교체

이미 미터 단위(실물리 시뮬레이션)라 셀 크기 변환이 필요 없다.

- `WHEEL_RADIUS[TYPE_LOCOBOT]`: 0.035 → **0.03575 m** (Interbotix 공식 URDF)
- `WHEEL_BASE[TYPE_LOCOBOT]`: 0.230 → **0.233 m** (Interbotix 공식 URDF)
- Stretch 쪽은 손대지 않음.
- **건드리지 않은 것(파일 소유·계약 변경 규칙)**: 같은 값(0.035/0.230)이
  `isaac_marl/isaac_marl/integrations/isaac3d_goal/asset_contract.py`(공식 계약 + 테스트)와
  `isaac_marl/tools/probe_isaac3d_support_contacts.py`(TERRA 역할 소유 진단 도구)에도 독립적으로
  박혀 있다. 계약 변경은 CCR 절차가 필요하고 TERRA 소유 파일은 역할 밖이라, 이번에는 갱신하지
  않았다 — 필요하면 별도 CCR로 처리해야 한다.

## 3. 루트 2D 시뮬레이션 (`planners/types.py::RobotLimits`, subsystem #1) — 새 옵트인 오버라이드

이 서브시스템은 `deploy`/`isaac_marl`을 전혀 import하지 않는 완전히 제네릭한 추상화이고, "1칸 = 몇
미터"라는 기준이 애초에 없었다(`SPEC_AGENT_WEAR_AND_HAZARD_MODEL.md` §2). 기존 프리셋과 방금 복구한
체크포인트를 포함한 모든 학습 결과의 비교 기준을 흔들지 않기 위해, **기본값은 절대 바꾸지 않고**
새 옵트인 오버라이드 경로만 추가했다(하자드/마모 기능과 같은 원칙).

### 구현

- `sim2d/faults.py`류 기존 JSON 오버라이드 패턴을 그대로 따른다. `train.py`에 `PPOConfig.robot_limits_json`
  필드 + `--robot-limits-json` CLI 인자를 추가했고, `_execution_config()`가
  `RobotLimits()`(기본값) 위에 `sim2d.presets.apply_overrides`로 얹는다. `execution_mode="kinematic"`
  일 때만 의미가 있다(그리드 백엔드는 `RobotLimits`를 쓰지 않음).
- `scripts/nb_settings.py`의 `TrainSettings.robot_limits_overrides`(dict) + `REALISTIC_LOCOBOT_LIMITS`
  상수가 노트북 쪽 진입점이다. 어떤 `SCALE_PRESETS` 항목에도 기본으로 얹지 않았다 — 명시적으로
  `execution_mode="kinematic", robot_limits_overrides=REALISTIC_LOCOBOT_LIMITS`를 넘겨야 켜진다.
- 기본 인자 경로(오버라이드 없음)는 기존 `RobotLimits()` 기본값과 바이트 단위로 같다(스모크 테스트로
  확인: `v_max=4.0, w_max=3.0, a_max=8.0, alpha_max=12.0, radius=0.35`).

### `REALISTIC_LOCOBOT_LIMITS`의 값과 근거

**전제(결정, 2026-09-29): 1칸 = 1미터.** 근거가 되는 스펙은 없다 — 이 프로젝트가 처음
채택하는 임의의 기준점이며, 다른 값으로 언제든 바뀔 수 있다.

| 필드 | 값 | 성격 | 근거 |
|---|---:|---|---|
| `v_max` | 0.460 cells/s (=m/s) | 실측(2차 출처) | Create3 최고속도, `SPEC_MOBILE_BASE_CREATE3.md` §1 |
| `radius` | 0.164 cells (=m) | 실측(1차, URDF) | Create3 섀시 충돌 반지름, 〃 §2 |
| `w_max` | 3.9485 rad/s | **계산 추정치**(스펙 아님) | `2·v_max/track_width`, track_width=0.233m(`SPEC_MASS_SIMULATION.md` §8) |
| `a_max` | 0.920 cells/s² | **명시적 모델링 가정** | 기존 제네릭 기본값의 `a_max/v_max=2.0` 비율을 유지 — 실측 가속도 스펙은 존재하지 않음(모터 토크/전류 비공개) |
| `alpha_max` | 15.794 rad/s² | **명시적 모델링 가정** | 위와 같은 방식, `alpha_max/w_max=4.0` 비율 유지 |

### 아직 남은 과제(이번 범위 밖, 실제 학습 전 필요)

- **이 프리셋은 아직 어떤 학습에도 쓰이지 않았다.** `v_max`가 기존 기본값(4.0)의 약 1/9로 줄고
  `radius`도 거의 절반으로 바뀌므로, `max_episode_steps`/`rollout_steps` 등 하이퍼파라미터를
  그대로 쓰면 에이전트가 에피소드 안에 맵을 거의 못 돈다. 실제로 이 프리셋으로 학습을 돌리려면
  스텝 예산 재조정이 먼저 필요하다 — 이번에는 물리 상수 오버라이드 경로만 만들었고, 하이퍼파라미터
  재조정은 별도 작업으로 남겨둔다.
- "1칸 = 1미터"라는 전제 자체가 다른 값(예: 로봇 지름 기준)으로 바뀔 수 있다 — 근거 있는 스펙이
  아니라 합의해 정한 시작점이라는 점을 문서에 남겨둔다.

## 4. 검증

- `train.py`/`nb_settings.py` 플러밍 전체를 스모크 테스트로 확인: 기본 경로가 `RobotLimits()` 기본값과
  정확히 같음, 오버라이드 경로가 `_execution_config()`/`make_env()`까지 정확히 전달됨, 잘못된
  필드명이 `validate_config()`에서 조기에 `ValueError`로 잡힘.
- `tests/test_train_loop.py`, `tests/test_notebook_train_settings.py`, `tests/test_execution.py`,
  전체 스위트 재실행 — 회귀 없음.
- 물리 상수 일치 검사 재실행 — `deploy/config.py`↔`isaac_marl/shared_spec.py` 여전히 일치.

## 5. 지켜야 할 규칙

- 기본 인자 경로는 바이트 단위로 기존과 같다(루트 2D 시뮬레이션의 `RobotLimits` 기본값은 절대
  바뀌지 않았다).
- `asset_contract.py`/TERRA 소유 진단 도구는 CCR 없이 건드리지 않는다(§2).
- 하드웨어 수치는 `docs/equipment/LoCoBot/`이 확인한 원문 근거만 인용하고, 계산 추정치·명시적
  모델링 가정은 스펙 값과 구분해 표시한다.
