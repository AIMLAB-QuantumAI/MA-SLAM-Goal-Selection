# LoCoBot 공식 URDF/xacro 스냅샷

Interbotix 공식 GitHub 저장소에서 그대로 내려받은 원문이다. **1차 출처**이며, 이 폴더의 상위
`docs/equipment/LoCoBot/SPEC_*.md` 문서들의 질량·관성·조인트 한계·기구학 수치는 전부 이 파일들에서
직접 뽑았다.

## 출처

| 항목 | 값 |
|---|---|
| 저장소 | [`Interbotix/interbotix_ros_rovers`](https://github.com/Interbotix/interbotix_ros_rovers) (LoCoBot 베이스·타워·배터리·팬틸트) + [`Interbotix/interbotix_ros_manipulators`](https://github.com/Interbotix/interbotix_ros_manipulators) (PincherX-100·WidowX-250 6DOF 단독 버전) |
| 브랜치 | `main` (다운로드 시점 HEAD, 2026-09-28 / WX250s 추가분 2026-09-28) |
| 원본 경로 | `interbotix_ros_xslocobots/interbotix_xslocobot_descriptions/urdf/**` (rovers 저장소), `interbotix_ros_xsarms/interbotix_xsarm_descriptions/urdf/{px100,wx250s}.urdf.xacro` (manipulators 저장소) |
| 다운로드 방법 | `raw.githubusercontent.com`에서 `curl`로 직접 GET (GitHub API `contents` 엔드포인트로 디렉터리 목록만 조회, 파일 본문은 raw로 받음) |
| 다운로드일 | 2026-09-28 |
| 라이선스 | 원 저장소의 라이선스(BSD 계열)를 따른다. 이 스냅샷은 사내 시뮬레이션 참고용이며 재배포 시 원 저장소 라이선스 확인 필요 |
| 무결성 | 파일별 SHA-256은 [`SHA256SUMS.txt`](SHA256SUMS.txt) |

## 이 폴더에서 다루는 조합

`docs/equipment/LoCoBot/`가 대상으로 하는 실물은
[`isaac_marl/assets/README.md`](../../../../../isaac_marl/assets/README.md)에 명시된 대로
**Interbotix LoCoBot on a Create3 base**이고, 팔은 확정된 **WidowX-250 6DOF(WX250s)**다
(`isaac_marl/assets/usd/locobot_wx250s.usd`와도 일치). 따라서 xacro의 조건 분기 중
`base_model=create3`, `arm_model=mobile_wx250s`, `camera_tower_size=large`(`arm_type ==
'mobile_wx250s'`일 때 자동 선택, `locobot.urdf.xacro` 참고) 경로가 실물에 해당한다.

> **PincherX-100(PX100) 관련 파일(`arms/mobile_px100.urdf.xacro`, `px100_standalone.urdf.xacro`,
> `kobuki_version/`)은 초기 조사 당시 참조 이미지가 PX100 도면이어서 함께 받았던
> 것이며, 이후 "시뮬레이션은 WX250s 기준"으로 정정됐다. 이 로봇의 실제 구성이
> **아니므로** 대조용으로만 남겨둔다 — `docs/equipment/LoCoBot/SPEC_ARM_WIDOWX250S.md`가 현재
> 유효한 팔 스펙 문서다.

## 파일 목록과 역할

| 경로 | xacro 매크로/역할 |
|---|---|
| `locobot.urdf.xacro` | 최상위 조립 파일. `base_model`/`arm_model`/`show_lidar` 인자를 받아 아래 조각을 순서대로 include하고, **각 조각의 실제 장착 위치(origin)와 질량/관성(inertial)을 여기서 오버라이드해서 호출**한다 — 개별 조각 파일 자체에는 origin이 비어 있는 경우가 많다 |
| `plate.urdf.xacro`, `battery.urdf.xacro`, `camera_tower.urdf.xacro`, `arm_cradle.urdf.xacro` | plate/battery/camera_tower/arm_cradle 매크로 정의(형상만, origin/inertial은 `locobot.urdf.xacro`가 호출 시 주입) |
| `lidar.urdf.xacro` | RPLIDAR 링크 매크로(자체 질량 포함) |
| `pan_and_tilt.urdf.xacro` | 팬틸트(2XL430-W250)·RealSense D435 카메라 링크/조인트 |
| `create3_version/locobot_create3.urdf.xacro` | Create3 베이스 본체(`base_link`), 범퍼, IMU, optical mouse, cliff sensor, IR proximity, 도킹 리시버, 바퀴/캐스터 장착 |
| `create3_version/wheel.urdf.xacro` | 바퀴 매크로(반지름 3.575 cm, 질량 0.2 kg — Gazebo 물리 안정화용 단순화 값) |
| `create3_version/caster.urdf.xacro` | 앞 캐스터 매크로(반지름 1 cm 구, 질량 0.01 kg — 더미 값) |
| `create3_version/common_properties.urdf.xacro` | `cm2m`/`deg2rad` 등 단위 변환 상수, 박스/원기둥/구 관성 계산 매크로 |
| `arms/mobile_arm.urdf.xacro` | LoCoBot 장착형 팔의 공통 스탠드(`arm_stand_link`, create3 한정 0.134 kg) + 팔별 xacro include. `arm_type` 분기 없이 create3 베이스라면 모든 팔에 동일 적용됨(WX250s 포함) |
| `arms/mobile_wx250s.urdf.xacro` | **WidowX-250 6DOF의 LoCoBot 장착 버전(실물 구성)**. waist~gripper 전체 링크(9서보, 14링크)의 질량/관성/조인트 한계 원본 |
| `wx250s_standalone.urdf.xacro` | (대조용) 벤치 거치형 WX250s — PoE 기구학(`M`, `Slist`, 6관절) 행렬 포함. 관절 각도 한계·서보 링크 질량은 mobile 버전과 동일, `arm_base_link`(베이스 마운트)만 다름(0.538736 kg vs mobile 0.379673 kg) |
| `arms/mobile_px100.urdf.xacro`, `px100_standalone.urdf.xacro`, `kobuki_version/locobot_kobuki.urdf.xacro`(Kobuki 베이스 본체, 질량 2.4kg) | (대조용, 이 로봇 미해당) PincherX-100·Kobuki — 위 경고 참고 |

## 이 스냅샷이 다루지 않는 것

- **irobot_create_description** 패키지(iRobot 공식) — Create3의 범퍼/IMU/optical mouse/cliff
  sensor/IR proximity/버튼/도킹 리시버가 쓰는 `xacro:inertial_cylinder_with_pose`,
  `xacro:wheel_with_wheeldrop`, `xacro:imu_sensor`, `xacro:cliff_sensor`, `xacro:ir_intensity`,
  `xacro:button`, `xacro:ir_opcode_receivers` 매크로의 **정의 자체**는 이 패키지에 있고, 여기
  스냅샷에는 포함하지 않았다. `create3_version/locobot_create3.urdf.xacro`에서 각 센서의 **장착
  위치(origin)**는 확인 가능하지만, 범퍼를 제외한 개별 센서의 질량/관성 수치는 이 스냅샷만으로는
  알 수 없다.
- 메쉬(STL) 파일 — 시각화/충돌 형상은 `package://interbotix_xslocobot_descriptions/meshes/...`로
  참조만 되어 있고 내려받지 않았다.

## 재현 방법

```bash
curl -sL "https://raw.githubusercontent.com/Interbotix/interbotix_ros_rovers/main/interbotix_ros_xslocobots/interbotix_xslocobot_descriptions/urdf/locobot.urdf.xacro"
# 나머지 파일도 같은 base URL 아래 경로만 바꿔서 받으면 된다. 디렉터리 목록은
# https://api.github.com/repos/Interbotix/interbotix_ros_rovers/contents/interbotix_ros_xslocobots/interbotix_xslocobot_descriptions/urdf 로 확인.
sha256sum -c SHA256SUMS.txt
```

## Isaac Lab로 가져가는 법 (권장)

이 xacro를 손으로 숫자만 옮겨적기보다, **실제로 xacro를 전개해 URDF로 만든 뒤 Isaac Lab의
URDF importer에 그대로 넣는 것**이 정확하다(질량·관성·COM을 엔진이 강체별로 자동 계산). 단,
전개하려면 위 "다루지 않는 것"에 적은 `irobot_create_description` 매크로 정의가 추가로 필요하다
(ROS 2 워크스페이스에 `ros-<distro>-irobot-create-msgs`/`irobot_create_description`,
`interbotix_xslocobot_descriptions`, `interbotix_xsarm_descriptions`를 모두 설치한 뒤
`xacro locobot.urdf.xacro base_model:=create3 arm_model:=mobile_wx250s robot_name:=locobot` 형태로
실행). `isaac_marl/isaac_marl/tasks/active_slam_lowlevel/robots.py`의 `LOCOBOT_USD` TODO가 바로 이
작업을 기다리고 있다.
