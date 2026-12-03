# 로봇팔 — Interbotix WidowX-250 6DOF (WX250s)

> **이 로봇이 실제로 쓰는 팔이다** — 확정(2026-09-28): 시뮬레이션은 LoCoBot WidowX-250 6
> DOF 기준이다. `isaac_marl/assets/usd/locobot_wx250s.usd`와도 일치한다. 이전에
> 조사했던 PincherX-100(PX100)은 초기 참조 이미지 기반 추정이었고 **이 로봇 구성이 아니다** —
> `vendor/urdf/`에 대조용으로만 남겨뒀다.

출처: [LoCoBot WidowX-250 6 DOF](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications/locobot_wx250s.html) →
[WidowX-250 6DOF 상세 스펙](https://docs.trossenrobotics.com/interbotix_xsarms_docs/specifications/wx250s.html) (Interbotix X-Series Arms 문서),
[Arms Specifications — In-Depth](https://docs.trossenrobotics.com/interbotix_xsarms_docs/specifications.html#in-depth-specifications).
LoCoBot에는 **"Mobile" 저프로파일 버전**이 장착된다. URDF 1차 출처:
[`vendor/urdf/arms/mobile_wx250s.urdf.xacro`](vendor/urdf/arms/mobile_wx250s.urdf.xacro).
공식 치수 도면: [`vendor/drawings/Trossen_LoCoBot_WX250_6DOF_DWG15_drawing.png`](vendor/drawings/Trossen_LoCoBot_WX250_6DOF_DWG15_drawing.png).

> "The WidowX-250 6DOF Robot Arm belongs to the Interbotix X-Series family of arms... The main
> advantage to using a 6 degree of freedom arm is the increased maneuverability it provides... each
> of these six factors [x,y,z,roll,pitch,yaw] can be controlled independently with a 6DOF arm, one
> or more of them must be constrained with lower dof arms."

## 1. 공식 제원 (팔 자체 기준, 팔 자신의 베이스 원점)

| 항목 | 값 |
|---|---:|
| 자유도(DOF) | 6 (waist / shoulder / elbow / forearm_roll / wrist_angle / wrist_rotate) + 그리퍼 |
| Reach | 650 mm |
| Total Span | 1300 mm |
| Repeatability | 1 mm |
| Accuracy | 5–8 mm |
| Working Payload | 250 g* |
| Total Servos | 9 |
| Wrist Rotate | **있음**(PX100과의 핵심 차이 — 8번째 서보가 전용) |

\* "250 g은 최대 reach 이내 기준. 250g 하중을 쓸 경우 팔 확장을 최대 reach의 50% 이내로 쓸 것을
권장"(원문 각주, PX100과 동일한 문구 패턴).

> **LoCoBot "Model Specifications Table"(`SPEC_SYSTEM_OVERVIEW.md`)의 750mm/1500mm와 다르다 —
> 모순 아님.** 위 650/1300mm는 **팔 자신의 베이스**를 원점으로 한 수치이고, LoCoBot 표의
> 750/1500mm는 **LoCoBot 전체 시스템**(바닥 기준, 베이스+마스트+팔) 관점의 수치로 보인다. 마스트
> 높이만큼 팔의 도달범위가 실질적으로 늘어나는 것과 일치하는 방향(750>650)이다.

인터페이스: DYNAMIXEL U2D2(USB-TTL 컨버터) + 6포트 Power Hub Board를 통해 DYNAMIXEL
Wizard·ROS와 통신 ([Arms Specifications — Hardware](https://docs.trossenrobotics.com/interbotix_xsarms_docs/specifications.html#hardware)).

## 2. 관절별 도달거리 breakdown (공식, "Arm Reach" 표)

출처: [Arms Specifications — Arm Reach](https://docs.trossenrobotics.com/interbotix_xsarms_docs/specifications.html#arm-reach).
팔 베이스에서 완전히 편 자세로 각 관절/말단까지의 직선거리(mm):

| 팔 모델 | B: Elbow | C: Wrist Tilt | D: Wrist Rotate | E: Gripper Rail | F: Finger Tip |
|---|---:|---:|---:|---:|---:|
| PincherX-100(참고) | 106 | 206 | N/A | 292 | 335 |
| **WidowX-250 6DOF** | **255** | **505** | **570** | **636** | **679** |

Finger Tip 도달거리(679mm)가 "Total Span"(1300mm)의 절반과 대략 일치한다 — Span은 waist 360°
회전 시 양쪽 끝 사이 지름(2×reach 근사)으로 해석하면 정합적이다.

## 3. 조인트 한계 (공식, `Default Joint Limits`)

기준: 서보 중앙(0°)에서의 상대 각도. `shoulder`/`elbow`는 각각 2개 서보(주+shadow)가 기계적으로
연동되어 **하나의 자유도**로 움직인다(shadow 서보는 별도 관절이 아니라 반대편에서 같은 축을 보조
구동 — 더 큰 토크가 필요한 대형 팔의 통상적인 설계).

| 조인트 | Min | Max | 서보 ID | URDF effort | URDF velocity |
|---|---:|---:|---:|---:|---:|
| Waist | −180° | 180° | 1 | 10 | π rad/s |
| Shoulder | −108° | 114° | 2+3(shadow) | 20 | π rad/s |
| Elbow | −123° | 92° | 4+5(shadow) | 15 | π rad/s |
| Forearm Roll | −180° | 180° | 6 | 2 | π rad/s |
| Wrist Angle | −100° | 123° | 7 | 5 | π rad/s |
| Wrist Rotate | −180° | 180° | 8 | 1 | π rad/s |
| Gripper(회전형 구동축) | — | — | 9 | 1 | π rad/s |
| Gripper(핑거 간격, 파생값) | 30 mm | 74 mm | 9 | — | — |
| Left finger(프리즘 조인트) | 15 mm | 37 mm | (9에서 링크) | 5 | 1 m/s |
| Right finger(프리즘 조인트) | −37 mm | −15 mm | (9에서 링크) | 5 | 1 m/s |

> URDF `effort` 값은 PX100(1~2 범위)보다 훨씬 크다(waist=10, shoulder=20, elbow=15) — Gazebo
> `SimpleTransmission`의 상대 스케일이지만, 실제 서보 토크 등급 차이(XM430-W350의 스톨 토크가
> XL430-W250의 약 3배, §5)와 방향이 일치한다.

## 4. 서보 구성 (9개, LoCoBot 서보 ID 1~9 + 팬틸트 10~11)

| ID | 조인트명 | 서보 모델 | Baudrate |
|---|---|---|---|
| 1 | waist | XM430-W350 | 1 Mbps |
| 2 | shoulder | XM430-W350 | 1 Mbps |
| 3 | shoulder_shadow | XM430-W350 | 1 Mbps |
| 4 | elbow | XM430-W350 | 1 Mbps |
| 5 | elbow_shadow | XM430-W350 | 1 Mbps |
| 6 | forearm_roll | XM430-W350 | 1 Mbps |
| 7 | wrist_angle | XM430-W350 | 1 Mbps |
| 8 | wrist_rotate | XL430-W250 | 1 Mbps |
| 9 | gripper | XL430-W250 | 1 Mbps |

**XM430-W350 7개 + XL430-W250 2개** — PX100(전부 XL430-W250 5개)보다 훨씬 고토크 구성이다.
(팬틸트용 2XL430-W250은 팔이 아니라 카메라 마운트에 있음 — [`SPEC_PAN_TILT_CAMERA.md`](SPEC_PAN_TILT_CAMERA.md))

## 5. DYNAMIXEL 서보 공식 스펙

### XM430-W350 (waist/shoulder×2/elbow×2/forearm_roll/wrist_angle, 7개)

출처: [Robotis e-Manual — XM430-W350](https://emanual.robotis.com/docs/en/dxl/x/xm430-w350/)

| 항목 | 11.1 V | 12.0 V | 14.8 V(권장) |
|---|---:|---:|---:|
| Stall Torque | 3.8 N·m | 4.1 N·m | 4.8 N·m |
| Stall Current | 2.1 A | 2.3 A | 2.7 A |
| No-load Speed | 43 rpm | 46 rpm | 57 rpm |

| 항목 | 값 |
|---|---:|
| 동작 전압 범위 | 10.0–14.8 V |
| 무게 | 82 g |
| 위치 분해능 | 4096 pulse/rev |
| 감속비 | 353.5 : 1 |
| 동작 온도 | −5 ~ +80 °C |
| 제어 모드 | 전류 / 속도 / 위치 / 확장 위치(다중회전) / 전류기반 위치 / PWM |

XL430-W250(wrist_rotate, gripper — 2개)은 PX100과 동일 서보다. 스펙 요약(전체 표는
[Robotis e-Manual — XL430-W250](https://emanual.robotis.com/docs/en/dxl/x/xl430-w250/)):

| 항목 | 11.1V(권장) |
|---|---:|
| Stall Torque | 1.4 N·m |
| 무게 | 57.2 g |
| 감속비 | 258.5 : 1 |

**서보 총 무게(대략)** = 82g × 7 + 57.2g × 2 ≈ **688.4 g** (PX100의 서보 총합 286g 대비 2.4배).

## 6. Product of Exponentials 기구학 (공식, 벤치 거치형 기준, 6관절)

출처: [WidowX-250 6DOF — Kinematic Properties](https://docs.trossenrobotics.com/interbotix_xsarms_docs/specifications/wx250s.html#kinematic-properties).
**주의**: 벤치 거치형(standalone) 베이스 기준이다. LoCoBot 장착형은 §8의 오프셋으로 원점을
재계산해야 한다.

Home 위치 변환 행렬 M (space frame → end-effector, 단위 m):

```
M = [[1.0, 0.0, 0.0, 0.458325],
     [0.0, 1.0, 0.0, 0.0     ],
     [0.0, 0.0, 1.0, 0.36065 ],
     [0.0, 0.0, 0.0, 1.0     ]]
```

스크류 축 리스트 Slist (각 행 = 한 관절의 `[ωx ωy ωz | vx vy vz]`, 원문 전치 표기, 실사용 시 열벡터로):

```
Joint 1 (waist):         [0, 0, 1,  0.0,     0.0,     0.0    ]
Joint 2 (shoulder):      [0, 1, 0, -0.11065, 0.0,     0.0    ]
Joint 3 (elbow):         [0, 1, 0, -0.36065, 0.0,     0.04975]
Joint 4 (forearm_roll):  [1, 0, 0,  0.0,     0.36065, 0.0    ]
Joint 5 (wrist_angle):   [0, 1, 0, -0.36065, 0.0,     0.29975]
Joint 6 (wrist_rotate):  [1, 0, 0,  0.0,     0.36065, 0.0    ]
```

PX100(4관절, waist/shoulder/elbow/wrist_angle뿐)과 비교하면 forearm_roll·wrist_rotate 2축이
추가되어 6DOF 풀 포즈(x,y,z,roll,pitch,yaw) 제어가 가능해진다.

## 7. 링크별 질량·관성 (LoCoBot 장착형, `mobile_wx250s.urdf.xacro` 1차 출처)

| 링크 | 질량(kg) | 비고 |
|---|---:|---|
| `arm_base_link`(LoCoBot 저프로파일 마운트) | 0.379673 | PX100 mobile형과 수치가 동일 — 같은 부품 번호(공용 마운트 브래킷)로 추정 |
| `shoulder_link` | 0.480879 | |
| `upper_arm_link`(elbow 이전) | 0.430811 | |
| `upper_forearm_link`(forearm_roll 이전) | 0.234589 | PX100엔 없는 링크(4DOF라 forearm_roll 자체가 없음) |
| `lower_forearm_link`(wrist_angle 이전) | 0.220991 | |
| `wrist_link`(wrist_rotate 이전) | 0.084957 | |
| `gripper_link` | 0.072885 | |
| `ee_arm_link`(더미) | 0.001 | |
| `gripper_prop_link` | 0.00434 | |
| `ar_tag_link` | 0.016507 | PX100과 동일 |
| `gripper_bar_link` | 0.034199 | PX100과 동일 |
| `fingers_link`(더미) | 0.001 | |
| `left_finger_link` | 0.016246 | PX100과 동일(같은 그리퍼 핑거 부품) |
| `right_finger_link` | 0.016246 | PX100과 동일 |
| `ee_gripper_link`(더미, TCP 기준) | 0.001 | |

**팔 체인 전체(더미 링크 3개 포함) 질량 합계 ≈ 1.9953 kg** — PX100(0.7687 kg)의 약 2.6배.

> 참고: 벤치 거치형(`wx250s_standalone.urdf.xacro`)의 `arm_base_link` 질량은 0.538736 kg으로
> LoCoBot형(0.379673 kg)과 다르다. shoulder~그리퍼 이하 링크는 완전히 동일(교차검증됨) — PX100과
> 같은 패턴이다.

관성 텐서 전체 값은 [`vendor/urdf/arms/mobile_wx250s.urdf.xacro`](vendor/urdf/arms/mobile_wx250s.urdf.xacro)
원문 참고(문서 길이 관계로 이 표에서는 질량만 정리).

## 8. LoCoBot 위 장착 오프셋 (Create3 스택 기준)

`arm_stand_link_joint`(plate→stand) → `arm_base_link_joint`(stand→arm_base) →
`waist`(arm_base→shoulder)로 연결되며, 처음 두 조인트는 base_type=create3이면 **팔 종류와 무관하게
고정된 오프셋**(`arms/mobile_arm.urdf.xacro`)이다. 마지막 `waist` 조인트 원점만 팔마다 다르다:

| 조인트 | 원점(부모 기준, m) | PX100 대비 |
|---|---:|---|
| `waist`(arm_base→shoulder) | z = **0.066175** | PX100은 z=0.04293 — WX250s가 2.3cm 더 높음(더 큰 서보 본체 높이를 벗어나려는 것으로 추정) |

상세 누적 계산과 전체 높이 스택은 [`SPEC_MASS_SIMULATION.md`](SPEC_MASS_SIMULATION.md) 참고. 요약:
WX250s의 `waist` 회전축은 지면 기준 약 **25.5 cm** 높이에 위치한다(Create3 베이스 + plate +
arm_stand + arm_base_link + 0.066175 누적, URDF 1차 출처).
