# 질량 분포 · 설치 높이 · 시뮬레이션 반영 가이드

이 문서는 [`SPEC_MOBILE_BASE_CREATE3.md`](SPEC_MOBILE_BASE_CREATE3.md),
[`SPEC_ARM_WIDOWX250S.md`](SPEC_ARM_WIDOWX250S.md),
[`SPEC_PAN_TILT_CAMERA.md`](SPEC_PAN_TILT_CAMERA.md),
[`SPEC_LIDAR_OPTIONAL.md`](SPEC_LIDAR_OPTIONAL.md)에서 뽑은 수치를 하나의 좌표계(`base_footprint`,
지면 원점)로 모아 **총중량·무게중심·설치 높이**를 정리하고, 기존 프로젝트 코드(`robots.py`)와
대조한다. 모든 수치의 1차 출처는 [`vendor/urdf/`](vendor/urdf/)의 Interbotix 공식 xacro다.
**대상 팔은 WidowX-250 6DOF(WX250s), `camera_tower_size=large` 조합이다** — 이전에 PX100/small
타워 기준으로 작성됐던 버전에서 정정(2026-09-28)에 따라 갱신했다.

## 1. 좌표계와 연결 관계 (핵심 근거)

`create3_version/locobot_create3.urdf.xacro`의 `base_joint`는 `base_footprint`→`base_link`를
**origin (0,0,0)**으로 고정한다(회전도 없음). 즉 **`base_link` 원점 = 지면(바퀴 접지면) 기준
원점**이다. 이 덕분에, 각 하위 부품이 자기 xacro 안에서 쓰는 `... + base_link_z_offset`
(`base_link_z_offset = 6.42 cm`) 형태의 z값은 **그대로 지면 기준 절대 높이**로 해석할 수 있다
(별도의 순방향 기구학 계산 없이 안전하게 체인으로 누적 가능 — 아래 표는 이 방식으로 만들었다).

## 2. 설치 높이 스택 (지면 = 0, Create3 + WidowX-250 6DOF "large" 타워 조합)

| 링크 | 부모 링크 | 부모 기준 로컬 z | 지면 기준 절대 높이 | 출처 xacro |
|---|---|---:|---:|---|
| `base_link`(Create3 섀시) | `base_footprint` | 0 | **0 cm** | `create3_version/locobot_create3.urdf.xacro` |
| `plate_link` | `base_link` | 9.34 cm | **15.76 cm** | `locobot.urdf.xacro`(plate 호출부) |
| `battery_link` | `plate_link` | 1.0763 cm | **16.84 cm** | 〃 |
| `arm_stand_link` | `plate_link` | 0.7763 cm | **16.54 cm** | `arms/mobile_arm.urdf.xacro`(팔 종류 무관 공통) |
| `arm_base_link`(WX250s 마운트) | `arm_stand_link` | 2.3 cm | **18.84 cm** | 〃 |
| `shoulder_link`(waist 조인트 축) | `arm_base_link` | **6.6175 cm** | **25.45 cm** | `arms/mobile_wx250s.urdf.xacro`(PX100은 4.293cm — §7 대조) |
| `camera_tower_link` | `base_link` | 10.087 cm | **16.51 cm** | `locobot.urdf.xacro`(camera_tower 호출부, create3+**large**, WX250s 전용) |
| `pan_link` | `camera_tower_link` | **46.2 cm** | **62.71 cm** | 〃(pan_and_tilt 호출부, large — 다른 팔의 small=40.2cm보다 6cm 높음) |
| `lidar_link`(장착 시) | `camera_tower_link` | **46.2 cm** | **62.71 cm** | 〃(lidar 호출부) — pan/tilt와 같은 층, x/y만 다름(뒤쪽 −6.6cm) |

> `camera_tower_link` 자체의 부착 위치(base_link 기준 10.087cm)는 large/small 타워 공통이다 —
> 타워 **질량·무게중심**만 다르고(§3), 타워 **꼭대기의 pan/tilt·lidar 장착 높이**가 large에서
> 6cm 더 높다. WX250s의 더 긴 팔이 카메라/라이다와 충돌하지 않도록 한 설계로 보인다.
>
> 바퀴 접지 높이·캐스터 높이는 URDF 내부 `wheel_height` 프로퍼티 값을 이번 조사에서 확정하지
> 못했다(참조만 있고 정의를 못 찾음). 물리적으로는 바퀴 반지름(3.575cm)이 곧 축 높이의 근사치다.
> `tilt_link`→`camera_link`(D435 실장) 사이의 추가 오프셋도 몇 cm 수준이나 정확한 값을 이번에는
> 못 뽑았다 — 로봇 총높이는 대략 **65~70 cm**로 추정된다(PX100/small 조합의 60~65cm보다 큼, 타워가
> 6cm 더 높고 팔 자체도 더 길기 때문).

## 3. 링크별 질량 종합표

Create3 + WidowX-250 6DOF(mobile) + 팬틸트 + D435 + (라이다 포함 시) 전체. 순서는 §2 트리 구조를
따른다.

| # | 링크 | 질량(kg) | 출처 |
|---:|---|---:|---|
| 1 | `base_link`(Create3 섀시 셸) | 2.300 | `create3_version/locobot_create3.urdf.xacro` |
| 2 | `left_wheel` + `right_wheel` | 0.400 (0.2×2) | `create3_version/wheel.urdf.xacro` |
| 3 | `front_caster` | 0.010 | `create3_version/caster.urdf.xacro` |
| 4 | `bumper`(범퍼) | 0.100 | `create3_version/locobot_create3.urdf.xacro` |
| 5 | `plate_link`(상판) | 0.807674 | `locobot.urdf.xacro`(create3 plate) |
| 6 | `battery_link`(외장 배터리팩 — 아래 §5 해석 참고) | 1.194 | `battery.urdf.xacro` |
| 7 | `arm_stand_link` | 0.134 | `arms/mobile_arm.urdf.xacro` |
| 8 | WX250s 팔 체인 전체(waist~그리퍼, 더미 링크 포함) | **1.995323** | `arms/mobile_wx250s.urdf.xacro`(내역은 [`SPEC_ARM_WIDOWX250S.md`](SPEC_ARM_WIDOWX250S.md) §7) |
| 9 | `camera_tower_link`(**large** 타워 구조 + **NUC 컴퓨터 추정 포함**) | **2.514064** | `locobot.urdf.xacro`(create3+**large** camera_tower, WX250s 전용) |
| 10 | `lidar_tower_link`(라이다 마운트 브래킷) | 0.155485 | `camera_tower.urdf.xacro` |
| 11 | `pan_link` | 0.098997 | `pan_and_tilt.urdf.xacro` |
| 12 | `tilt_link` | 0.019845 | 〃 |
| 13 | `camera_link`(RealSense D435) | 0.072 | 〃 |
| 14 | `lidar_link`(RPLIDAR, 장착 시만) | 0.196 | `lidar.urdf.xacro` |
| | **합계(라이다 포함)** | **≈ 9.997 kg** | |
| | **합계(라이다 미포함, #14 제외)** | **≈ 9.801 kg** | |

(참고: 동일 조합에서 팔만 PX100/타워만 small로 바꾸면 각각 8.687 / 8.491 kg — 팔+타워 차이로
총합이 약 1.31 kg 늘었다.)

## 4. 총중량 대조 — 세 가지 독립적 추정치

| 방법 | 값 | 성격 |
|---|---:|---|
| Trossen 공식 "Model Specifications Table"(LoCoBot WidowX-250 6DOF) | **11.25 kg** | 완제품 실측/카탈로그 값(라이다 포함 여부 불명) |
| Interbotix URDF 링크 질량 합산(§3) | **9.80 ~ 10.00 kg** | Gazebo 시뮬레이션용 근사치 |
| Create3 단독 공식 무게(2차 출처) + Trossen "LoCoBot Base" 총중량 | 4.68 kg (Create3만) / 6.95 kg (Base 완제품) | 2.27kg 차이 = NUC+타워+배터리팩+팬틸트+카메라(+라이다) 무게로 해석 가능 |

**이번에는 URDF 합산(≈9.8~10.0kg)이 공식 스펙표(11.25kg)보다 약 1.3~1.5kg 가볍다** — PX100
조합에서는 반대로 URDF가 공식치보다 0.8~1kg *무거웠던* 것과 방향이 뒤집혔다. 이는 팔 교체만으로
설명하기 어려운 비선형적 차이다:

- 공식 총중량 증가폭(7.72→11.25kg, +3.53kg)이 URDF 팔 체인 질량 증가폭(0.769→1.995kg, +1.226kg)
  보다 훨씬 크다.
- 가능한 설명(모두 미확인, 가설): (1) WX250s급 팔을 지탱하려면 실제로는 더 튼튼한 마운트/보강
  구조가 들어가는데 URDF의 `arm_stand_link`(0.134kg)·`arm_base_link`(0.379673kg)는 **PX100과
  완전히 동일한 값**을 그대로 재사용하고 있어(§7 하단 참고) 실제 강화된 하드웨어 질량을
  과소평가했을 가능성, (2) 배터리(`battery_link`, 1.194kg)가 무거운 팔을 오래 구동하기 위해 실제로는
  더 큰 배터리팩으로 교체됐을 가능성, (3) 공식 총중량 자체가 다른 옵션(더 큰 그리퍼, 추가 마운팅
  하드웨어 등)을 포함했을 가능성.
- 어느 쪽이든 **바퀴(0.2kg)·캐스터(0.01kg) 같은 명백한 단순화는 여전히 남아 있다**(§3 각주 패턴,
  PX100 문서에서와 동일).

**채택(결정, 2026-09-28)**: 불일치 원인은 여전히 미확정이지만, 시뮬레이션에서 단일 총중량
값이 필요할 때는 **11.25kg(공식 스펙표)을 대표값으로 쓴다** — URDF 합산(9.80~10.00kg)은 참고용으로
남긴다.

## 5. `battery_link`(1.194 kg)의 정체 — 해석(미확정)

URDF의 `battery_link`은 `plate_link`의 자식이며 **Create3 본체 바깥, 상판 위**에 장착된다. Create3
자체 배터리(26Wh, [`SPEC_MOBILE_BASE_CREATE3.md`](SPEC_MOBILE_BASE_CREATE3.md))는 Create3 섀시
내부에 밀봉되어 있어 `base_link`(2.3kg, §3 #1)에 이미 포함되어 있어야 한다. 따라서 이
`battery_link`은 **[`SPEC_COMPUTER_POWER.md`](SPEC_COMPUTER_POWER.md)의 MAXOAK K2 50,000mAh
파워뱅크**(NUC 전용 외장 배터리)를 모델링한 것으로 추정된다 — 실제 시판 50,000mAh 파워뱅크의
전형적인 무게가 1.0~1.3kg대인 것과 대체로 부합한다. **다만 Interbotix 문서가 이 링크를 명시적으로
"MAXOAK" 또는 "external battery"라고 이름 붙이지 않아 확정은 아니다(미확인, 정황 근거만 있음).**
이 값은 팔 종류와 무관하게 URDF상 동일(`battery.urdf.xacro`는 arm_type 분기가 없음) — §4의
가설(2)처럼 실물에서 WX250s용으로 배터리가 커졌다면 URDF에는 반영되지 않았다는 뜻이다.

## 6. 무게중심(COM) — 정밀 계산은 보류함

**전체 로봇의 단일 무게중심(x,y,z)은 이번 조사에서 계산하지 않았다.** 이유:

- §3의 각 링크 질량과 §2의 위치는 있지만, `pan`/`tilt`/팔 6관절처럼 **가동 관절이 여럿 끼어 있어
  로봇 자세(포즈)에 따라 COM이 달라진다** — "정지 자세(waist=0, shoulder=0, ...) 기준 COM"이라는
  전제를 명시해야 의미가 있다. WX250s는 팔 자체 질량이 PX100의 2.6배(1.995kg)라 **자세에 따른 COM
  이동폭도 PX100보다 훨씬 크다** — 이 문서 범위를 넘어서는 정밀 분석이 필요하다.
- 일부 센서(범퍼 제외 IMU/optical mouse/cliff/IR 등, [`SPEC_MOBILE_BASE_CREATE3.md`](SPEC_MOBILE_BASE_CREATE3.md) 참고)는
  위치만 있고 질량이 없어(`irobot_create_description` 패키지 미보유, [`vendor/urdf/README.md`](vendor/urdf/README.md)) 완전한
  합산이 불가능하다.
- 손으로 9단계 변환을 체인 계산하면 부호·회전 실수가 나기 쉽다. 이런 계산은 **엔진이 하게 하는 것이
  정답**이다.

**권장 절차** (정확한 COM이 필요할 때):

1. `interbotix_xslocobot_descriptions` + `interbotix_xsarm_descriptions` + iRobot의
   `irobot_create_description`을 ROS 2 워크스페이스에 설치.
2. `xacro locobot.urdf.xacro base_model:=create3 arm_model:=mobile_wx250s robot_name:=locobot
   show_lidar:=true`로 완전한 URDF를 전개.
3. Isaac Lab의 URDF importer(`isaaclab.sim.converters.UrdfConverter` 등)로 USD 변환 — 임포터가
   각 강체의 COM·관성을 자동 계산해 USD에 기록한다. 이 값이 §3의 손계산보다 신뢰도가 높다.
4. 특정 관절 자세의 COM이 필요하면(WX250s는 자세별 편차가 커서 특히 중요) Isaac Sim에서 그 자세로
   세팅한 뒤 `UsdPhysics.MassAPI` 또는 PhysX 질량 프로퍼티 쿼리로 읽는다.

이 절차는 [`isaac_marl/isaac_marl/tasks/active_slam_lowlevel/robots.py`](../../../isaac_marl/isaac_marl/tasks/active_slam_lowlevel/robots.py) 상단의
기존 TODO("point `LOCOBOT_USD` at local robot USDs... convert the Interbotix LoCoBot (Create3 base)
... URDFs with Isaac Lab's URDF importer")와 정확히 같은 작업이다 — 이 문서가 그 변환에 필요한
1차 소스(§ 전체, [`vendor/urdf/`](vendor/urdf/))를 모아놓은 것으로 보면 된다. 이미 변환된
`isaac_marl/assets/usd/locobot_wx250s.usd`가 있다면(출처 미확인, [`isaac_marl/assets/usd/README.md`](../../../isaac_marl/assets/usd/README.md) 참고)
그 USD를 Isaac Sim에서 직접 열어 COM을 쿼리하는 편이 이 xacro를 처음부터 다시 전개하는 것보다 빠를
수 있다 — 단, 그 USD가 이 문서와 같은 Create3+WX250s+large 조합으로 변환됐는지는 확인 필요.

## 7. 기존 `robots.py` 가정과의 대조

[`isaac_marl/isaac_marl/tasks/active_slam_lowlevel/robots.py`](../../../isaac_marl/isaac_marl/tasks/active_slam_lowlevel/robots.py)의
현재 하드코딩 값:

```python
WHEEL_RADIUS = {TYPE_LOCOBOT: 0.035, TYPE_STRETCH: 0.050}   # [m]
WHEEL_BASE   = {TYPE_LOCOBOT: 0.230, TYPE_STRETCH: 0.340}   # track width [m]
```

| 항목 | `robots.py` 현재값 | 이번 조사 공식값(URDF) | 차이 |
|---|---:|---:|---:|
| Wheel radius | 0.035 m | **0.03575 m** | −0.00075 m (−2.1%) |
| Wheel base(track width) | 0.230 m | **0.233 m** | −0.003 m (−1.3%) |

이 두 값은 **베이스(Create3) 소관**이라 팔을 PX100→WX250s로 바꿔도 변하지 않는다(공통 확인됨,
§2). 두 값 모두 거의 정확했다(오차 2% 이내) — 정밀도가 중요한 실험이면 공식값으로 갱신을
권장하되, 지금까지의 실험 결과가 이 오차로 무효화될 수준은 아니다.

`deploy/marl/marl_explore/config.py`의 속도 상한(정책 학습/배포에 쓰는 값, 하드웨어 정격이 아님
— 참고용). **결정(2026-09-29)으로 안전마진을 제거하고 다음 값으로 갱신했다**:

```python
V_MAX = {TYPE_LOCOBOT: 0.460, TYPE_STRETCH: 0.25}   # [m/s] — Create3 실측 최고속도 그대로(§1, 2차 출처)
W_MAX = {TYPE_LOCOBOT: 3.9485, TYPE_STRETCH: 0.8}   # [rad/s] — ω=2·v/track_width 기하학 역산(계산값, 스펙 아님)
```

(기존값은 `V_MAX=0.30`/`W_MAX=1.0` — Create3 실제 최고속도(0.460 m/s, 2차 출처)보다 35% 낮춘
의도적 안전마진이었다.)

**⚠ 남은 우려(제거되지 않음)**: WX250s는 팔 자체 질량이 커서(§3, 1.995kg vs PX100 0.769kg) 같은
`V_MAX`/`W_MAX`로 주행할 때 **관성·전복 위험이 PX100보다 크다** — 팔을 뻗은 자세에서 급회전할 때
특히 유의. 안전마진을 없앤 지금은 이 위험이 이전보다 더 커졌다는 뜻이다. 정량적 안전 마진
재계산(전복 임계 각속도 등)은 이번 조사 범위 밖이며 여전히 미확인이다 — 실제 로봇으로 검증 없이
실물에 그대로 적용하는 것은 권장하지 않는다(시뮬레이션/정책 학습 용도로만 결정됨).

## 8. 요약 — 시뮬레이션에 바로 쓸 수 있는 값

| 파라미터 | 권장값 | 출처 |
|---|---:|---|
| 바퀴 반지름 | 0.03575 m | URDF 1차(베이스 소관, 팔 무관) |
| 트랙 폭(좌우 바퀴 간격) | 0.233 m | URDF 1차(베이스 소관, 팔 무관) |
| 베이스 섀시 반지름(충돌 근사) | 0.164 m | URDF 1차(베이스 소관, 팔 무관) |
| 전체 질량(단일 값이 필요할 때) | **11.25 kg**(공식 스펙표) | 결정(2026-09-28)으로 채택 — URDF 합산 9.80~10.00 kg은 참고용, §4 |
| WX250s waist 축 지면 높이 | 0.2545 m | URDF 1차(§2) |
| 카메라/팬틸트/라이다 장착 높이 | 0.627 m | URDF 1차(§2, large 타워) |
| 팔 조인트 한계·토크·서보 스펙 | [`SPEC_ARM_WIDOWX250S.md`](SPEC_ARM_WIDOWX250S.md) | Trossen + Robotis 공식 |
| 라이다 FOV/range/rate | [`SPEC_LIDAR_OPTIONAL.md`](SPEC_LIDAR_OPTIONAL.md) | Slamtec 공식 데이터시트 |

정밀한 무게중심·관성 텐서가 실험 결과에 영향을 줄 정도로 중요하다면 §6의 절차(실제 xacro 전개 +
Isaac Lab URDF importer, 또는 기존 `locobot_wx250s.usd` 직접 쿼리)를 실행하는 별도 작업을
제안한다 — 이 문서의 손 정리 수치보다 신뢰도가 높다.
