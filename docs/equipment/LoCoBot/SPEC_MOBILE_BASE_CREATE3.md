# 모바일 베이스 — iRobot® Create® 3

`isaac_marl/assets/README.md`가 명시한 실물 베이스. Trossen 문서는 Create3를 다음과 같이 설명한다
(출처: [Specifications — Hardware](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications.html#hardware)):

> "The Create® 3 is an affordable, mobile robotics platform for educators, students, and
> developers... entirely based on ROS 2... provides some autonomous behaviors out of the box, such
> as docking, wall-follow and reactions to obstacles... configurable via a webserver."

## 1. 공식 제원 (iRobot 1차/2차 출처)

Trossen 문서 자체에는 Create3의 수치 스펙이 없어(정성적 설명만 있음), iRobot 공식 자료에서 직접
찾았다.

| 항목 | 값 | 출처 | 신뢰도 |
|---|---|---|---|
| 배터리 종류 | Roomba® e/i 시리즈용 리튬이온 스마트배터리팩, 4S | [Create³ Docs — Electrical](https://iroboteducation.github.io/create3_docs/hw/electrical/) | 1차(공식 문서) |
| 배터리 용량 | 26 Wh (공칭 14.4 V, 최소 12.0 V, 최대 16.8 V) | 위와 동일 | 1차 |
| 배터리 용량(mAh 환산) | 약 1800 mAh @ 14.4V (26Wh÷14.4V) | Adafruit 제품 페이지("1800 mAh Li-Ion") 값과 독립적으로 정합 | 1차+2차 교차검증 |
| 0% 컷오프 | 총전압 12.0 V | Create³ Docs — Electrical | 1차 |
| 자동 차단 | 10.8 V 이하 | Create³ Docs — Electrical | 1차 |
| 최대 탑재 하중(payload) | "9 kg directly above the center of gravity of the chassis" | [Create³ Docs — Mechanical](https://iroboteducation.github.io/create3_docs/hw/mechanical/) | 1차 |
| 휠 드롭(서스펜션) 이동거리 | 약 30 mm | 위와 동일 | 1차 |
| 무게 | **4.68 kg (10.3 lb)** | 웹 자료(iRobot 공식 데이터시트 인용) | 2차 출처(공식 PDF 원문은 확인하지 못함) — **이 값을 채택하기로 결정(2026-09-28)**, 공식 PDF 재시도는 보류 |
| 최고 속도 | **0.460 m/s** (세이프티 완전 해제 시) | 웹 자료 | 2차 출처 — **이 값을 채택하기로 결정(2026-09-28)** |
| 치수 | ~~14.29 × 40.64 × 47.31 cm~~ | Adafruit 제품 페이지 | **신뢰 안 함 — 포장 박스 치수로 추정** (원반형 로봇이 47 cm 높이일 수 없음. 실제 섀시 치수는 §2의 URDF 근사치 참고) |

**출시 배경**: Create 3는 iRobot Roomba i3 진공청소기 플랫폼을 기반으로 2022년 출시됐다(웹
자료, 미확인). 원형 섀시 형태를 물려받았다.

### 센서 (Create³ Docs 공식, 수치 스펙 없이 목록만)

[Hardware Overview](https://iroboteducation.github.io/create3_docs/hw/overview/)에 명시된 구성:

- 버튼 3개(중앙 전원 버튼 + RGB LED 링 6개)
- IR 근접 센서 쌍 7개(충돌/장애물 감지)
- Cliff 센서 4개(추락 방지)
- 광학 odometry 센서(optical mouse 방식)
- IMU(3축 자이로 + 3축 가속도계, 휠 엔코더·광학 센서와 결합해 odometry 추정)
- 구동 휠 2개(전류 센서 + 엔코더 내장)
- 충전 접점(도킹 스테이션용)
- Bluetooth Low Energy(Adapter Board 경유)

## 2. Interbotix 공식 URDF의 시뮬레이션 파라미터 (1차 출처, Gazebo 검증됨)

출처: [`vendor/urdf/create3_version/locobot_create3.urdf.xacro`](vendor/urdf/create3_version/locobot_create3.urdf.xacro),
[`wheel.urdf.xacro`](vendor/urdf/create3_version/wheel.urdf.xacro),
[`caster.urdf.xacro`](vendor/urdf/create3_version/caster.urdf.xacro). Trossen이 Gazebo 물리
시뮬레이션용으로 실제 배포하는 URDF에서 그대로 뽑은 값이며, 이 문서 전체에서 **가장 신뢰도 높은
1차 시뮬레이션 소스**다. 단, 일부 값은 "정확한 실측"이 아니라 물리 안정화를 위한 단순화된 근사치임을
같이 표기한다.

### 본체(`base_link`)

| 항목 | 값 | 비고 |
|---|---:|---|
| `body_mass` | 2.300 kg | 섀시 셸(껍데기)만의 근사 질량으로 추정 — 배터리·바퀴 등은 별도 링크로 분리되어 있어 이 값이 Create3 "총중량"은 아님 |
| `body_radius` | 16.4 cm | 충돌용 원기둥 반지름 → **지름 32.8 cm**. iRobot 공식 치수를 직접 확인 못 했으나(§1), Roomba i-시리즈 통상 지름(~33-34 cm)과 같은 오더 |
| `body_cog_x_offset` | 0 cm | 무게중심 x오프셋 없음(중심 대칭으로 근사) |
| `base_link_z_offset` | 6.42 cm | `base_link` 좌표계 자체는 `base_footprint`(지면)와 원점이 일치(`base_joint` origin = 0,0,0). 이 값은 각 하위 부품의 "지면 기준 높이"를 만들기 위해 내부적으로 더해지는 보정값 |
| 관성 텐서 | 원기둥 근사(`inertial_cylinder_with_pose`, mass=2.3, radius=16.4cm) | 실측이 아닌 형상 기반 계산값 |

### 바퀴 (좌/우 각 1개, `wheel_with_wheeldrop` 매크로)

| 항목 | 값 |
|---|---:|
| 반지름 | 3.575 cm |
| 폭 | 1.5 cm |
| 질량(개당) | **0.2 kg** ← 단순화된 근사치(실제 iRobot 구동휠 질량 비공개) |
| 좌우 바퀴 간격(track width) | 23.3 cm (`distance_between_wheels`) |
| 조인트 타입 | `continuous`(회전 무제한), 축 `z` |
| 접지 마찰(Gazebo) | `mu1=mu2=1.0` |

> 기존 프로젝트 코드 [`isaac_marl/isaac_marl/tasks/active_slam_lowlevel/robots.py`](../../../isaac_marl/isaac_marl/tasks/active_slam_lowlevel/robots.py)의
> `WHEEL_RADIUS[TYPE_LOCOBOT] = 0.035`, `WHEEL_BASE[TYPE_LOCOBOT] = 0.230`은 공식값(3.575cm,
> 23.3cm)과 각각 0.025cm, 0.3cm 차이로 거의 일치한다. 정밀도가 중요하면 공식값(0.03575,
> 0.233)으로 갱신을 권장한다. 상세 대조는 [`SPEC_MASS_SIMULATION.md`](SPEC_MASS_SIMULATION.md).

### 앞 캐스터 (`caster` 매크로, 1개)

| 항목 | 값 |
|---|---:|
| 형상 | 구(sphere) |
| 반지름 | 1 cm |
| 질량 | 0.01 kg ← 더미값(실측 아님) |
| 장착 위치(base_link 기준) | x=+12.5 cm, z=−5.2 cm(+`base_link_z_offset`) |
| 조인트 타입 | `fixed`(자유회전 캐스터를 단순 구로 근사 — 조향/자유회전 물리 없음) |

### 범퍼

| 항목 | 값 |
|---|---:|
| 질량 | 0.1 kg |
| 관성(비대각 포함) | `ixx=0.001348, iyy=0.000252, izz=0.001544` (박스 근사) |
| 장착 위치 | base_link 기준 z=−2.5cm(+offset), 전방 범퍼 |

### 기타 센서 장착 위치(질량은 URDF에 미기재 — `irobot_create_description` 패키지 소관, [`vendor/urdf/README.md`](vendor/urdf/README.md) 참고)

| 센서 | 위치(base_link 기준, x y z[cm], `+base_link_z_offset`는 생략 표기) |
|---|---|
| IMU | (5.06, 4.37, 2.02) |
| Optical mouse(odometry) | (10.15, 8.70, −5.50), yaw −45° |
| Cliff sensor ×4 | side_left/right, front_left/right — 반경 16cm/4.5cm 부근, pitch 80° 경사 장착 |
| IR proximity ×7 | front_center_left/right, front_left/right, left/right, side_left — 반경 4~15cm 부채꼴 배치, 각 센서 FOV 90°(전방) / 220°(옴니 리시버) |
| 버튼 ×3 | (6.0, ±3.7, 8.0) 및 (6.0, 0, 8.0) |
| 도킹 IR 리시버 | (15.3, 0, 3.5) |

## 3. 모터/구동계

**iRobot이 Create3 구동 모터의 상세 스펙(토크·전류·기어비)을 공개하지 않는다** — 문서에서도 찾지
못했다(§1의 iRobot 공식 문서 어디에도 모터 사양 표가 없음). 간접적으로 확인 가능한 것:

- 구동 방식: 차동 구동(differential drive) 2륜 + 자유회전 앞 캐스터 1개
- 각 휠에 전류 센서 + 엔코더 내장 (Hardware Overview)
- 휠 서스펜션("wheel drop") 탑재, 이동거리 약 30mm — 단차/카펫 대응용
- 최고 속도 0.460 m/s(§1, 2차 출처)로 역산하면 휠 각속도 ≈ 0.460 / 0.03575 ≈ **12.87 rad/s**
  (≈123 rpm) — 순수 계산값이며 iRobot이 공식 발표한 수치는 아님

**시뮬레이션에서 모터를 직접 모사할 때**: 정확한 토크 한계를 모르므로, 관측된 최고 선속도
(0.460 m/s, 미확인) 또는 실측 주행 테스트로 속도 상한을 캘리브레이션하는 것을 권장한다. Trossen
URDF 자체도 Gazebo에서 이 조인트에 `transmission`을 명시적으로 비워두고(순수 velocity actuator),
토크 한계를 강제하지 않는다.
