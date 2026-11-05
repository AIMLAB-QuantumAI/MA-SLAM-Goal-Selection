# LoCoBot (Interbotix, Create® 3 base + WidowX-250 6DOF) 하드웨어 스펙

`isaac_marl/assets/README.md`가 명시한 실물 로봇 — **Interbotix LoCoBot, iRobot Create® 3 베이스 +
WidowX-250 6DOF(WX250s) 팔** — 의 하드웨어 스펙을 시뮬레이션(Isaac Lab) 반영을 목표로 조사한
기록이다.

> **정정 이력(2026-09-28)**: 초기 조사는 참조용 PincherX-100 도면을 기준으로
> PX100을 조사했다. 이후 시뮬레이션 기준 로봇이 LoCoBot WidowX-250 6 DOF임을 확인해
> 전 문서를 WX250s 기준으로 갱신했다. `isaac_marl/assets/usd/locobot_wx250s.usd`와도
> 일치하는 구성이다. PX100 관련 원문은 [`vendor/urdf/`](vendor/urdf/)에 대조용으로만 남아 있다.

참조 자료:

- https://docs.trossenrobotics.com/interbotix_xslocobots_docs/ (전체 문서)
- https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications/locobot_wx250s.html
- https://docs.trossenrobotics.com/interbotix_xsarms_docs/specifications.html#in-depth-specifications
- https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications.html
- (초기 참조, 이 로봇 아님) PincherX-100 치수 도면 이미지 — `vendor/drawings/`에 대조용 보존

## 문서 구성

| 문서 | 내용 |
|---|---|
| [`SPEC_SYSTEM_OVERVIEW.md`](SPEC_SYSTEM_OVERVIEW.md) | 전체 시스템 구성, 총중량/치수, 공식 도면(WX250s DWG15) |
| [`SPEC_MOBILE_BASE_CREATE3.md`](SPEC_MOBILE_BASE_CREATE3.md) | iRobot Create® 3 베이스 — 공식 스펙 + Trossen URDF 시뮬 파라미터 + 센서(팔 종류 무관) |
| [`SPEC_ARM_WIDOWX250S.md`](SPEC_ARM_WIDOWX250S.md) | WidowX-250 6DOF 팔 — DOF/reach/payload, 조인트 한계, 서보(XM430-W350 등), 링크별 질량·관성, PoE 기구학 |
| [`SPEC_PAN_TILT_CAMERA.md`](SPEC_PAN_TILT_CAMERA.md) | 팬틸트(2XL430-W250) + RealSense D435 카메라 (WX250s용 "large" 타워 반영) |
| [`SPEC_COMPUTER_POWER.md`](SPEC_COMPUTER_POWER.md) | Intel NUC 컴퓨터, MAXOAK K2 파워뱅크, Create 3 자체 배터리 |
| [`SPEC_LIDAR_OPTIONAL.md`](SPEC_LIDAR_OPTIONAL.md) | RPLIDAR A2(선택 장착) — 공식 데이터시트 수치 (WX250s용 "large" 타워 반영) |
| [`SPEC_MASS_SIMULATION.md`](SPEC_MASS_SIMULATION.md) | 링크별 질량/장착 위치 종합표, 설치 높이 스택, 총중량 대조, `robots.py` 기존 가정과의 비교, Isaac Lab 반영 가이드 |
| [`SPEC_COMMUNICATION.md`](SPEC_COMMUNICATION.md) | 로봇 간 링크(NUC Wi-Fi), 베이스 내부 이더넷, ROS 1·2 구성, 전원과 통신 생존, 시뮬레이터에 쓸 때의 한계 |
| [`PROTOCOL_LINK_MEASUREMENT.md`](PROTOCOL_LINK_MEASUREMENT.md) | 링크 실측 절차(네트워크 구성, 측정값과 `CommConfig` 매개변수 대응, 배치, 명령, 측정 후 단계). 도구는 `scripts/measure_link.py` |
| [`vendor/`](vendor/) | 1차 출처 원문 스냅샷(Interbotix 공식 URDF/xacro, 공식 치수 도면, RPLIDAR 공식 PDF) + 체크섬 |

## 조사 원칙

- 모든 수치는 출처(URL 또는 로컬 vendor 파일 경로)를 표기했다. 원문에서 직접 확인하지 못하고
  검색 요약·2차 출처로만 얻은 수치는 문서에 **"(미확인 — 2차 출처)"**로 표시했다(연구실 문헌 인용 규칙).
- Trossen 공식 문서(`docs.trossenrobotics.com`)에 수치가 없는 항목(Kobuki/Create3 상세 제원,
  RealSense D435, RPLIDAR, Dynamixel 서보)은 각 제조사(iRobot, Intel, Slamtec, Robotis) 공식
  자료를 직접 찾아 인용했다.
- Interbotix 공식 URDF(xacro)에서 뽑은 질량/관성/조인트 한계는 **Gazebo 물리 시뮬레이션용으로
  이미 검증된 1차 데이터**이므로 가장 신뢰도가 높다. 다만 일부 값(바퀴 0.2 kg, 캐스터 0.01 kg 등)은
  명백히 단순화된 근사치이며, 이는 각 문서에서 그렇게 명시했다.
- 로봇 구성이 정정되면(이번처럼) **문서를 새로 쓰지 않고 항목별로 갱신**한다 — 베이스처럼
  팔 종류와 무관한 부분은 그대로 두고, 팔·타워 등 실제로 달라지는 부분만 고친다
  ([`SPEC_MASS_SIMULATION.md`](SPEC_MASS_SIMULATION.md)가 그 경계를 명시한다).

## 결정 사항 (2026-09-28, 실물 확인 대신 채택한 가정)

아래 항목은 실물을 직접 확인할 수 없어 "이 가정으로 진행"하기로 결정했다. 실물 확인이
아니라 **의도적으로 채택한 가정**이므로, 각 문서에도 그렇게 표기했다 — 나중에 실물이 다르다고
확인되면 이 결정을 뒤집고 해당 문서만 갱신한다.

1. **RPLIDAR 실장 여부와 변종** → **A2M8(방출창 빨간 띠)이 3대 모두 장착돼 있다고 가정**한다.
   → [`SPEC_LIDAR_OPTIONAL.md`](SPEC_LIDAR_OPTIONAL.md).
2. **Create 3 총중량/치수** → 공식 PDF 원문을 확인하지 못해 1차 수치 대신, **2차 출처
   값(무게 4.68 kg, 최고속도 0.460 m/s)을 그대로 채택**한다. → [`SPEC_MOBILE_BASE_CREATE3.md`](SPEC_MOBILE_BASE_CREATE3.md).
3. **공식 치수 도면(622.8 mm 총높이 등)의 버전** → 발행일(2021-02-05)로는 Kobuki 버전일 가능성이
   있었지만, **Create3판으로 간주**하고 쓴다. → [`SPEC_SYSTEM_OVERVIEW.md`](SPEC_SYSTEM_OVERVIEW.md).
4. **실물 3대(`locobot_0/1/2`)의 구성 동일성** → **3대 모두 동일 모델(구성)로 가정**한다(부품
   마모·개조 이력에 따른 개체차는 고려하지 않는다).
5. **총중량 불일치(11.25kg 공식표 vs 9.8~10.0kg URDF 합산) 중 어느 값을 쓸지** → 원인은 여전히
   미확정이지만, **단일 대표값으로 11.25kg(공식 스펙표)을 채택**한다. →
   [`SPEC_MASS_SIMULATION.md`](SPEC_MASS_SIMULATION.md) §4·§8.

## 확인이 필요한 채 남은 항목

- **Intel NUC 정확한 SKU** — Trossen 문서는 "8th Gen Intel Dual-Core i3, 8GB DDR4, 240GB SSD,
  Intel Iris Plus Graphics 655..."로만 서술하고 모델명을 명시하지 않는다. 이 조합(듀얼코어 i3 +
  Iris Plus 655)은 Intel Core i3-8109U와 일치해 NUC8i3BEH 계열로 추정되지만 **미확인**이다. 정확한
  무게/치수가 필요하면 실물 라벨이나 `sudo dmidecode`로 확인 필요. → [`SPEC_COMPUTER_POWER.md`](SPEC_COMPUTER_POWER.md).
  (현재 시뮬레이션 파라미터에 직접 영향이 없어 보류 중.)
