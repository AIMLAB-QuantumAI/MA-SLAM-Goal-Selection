# LIDAR — RPLIDAR A2 (선택 장착)

> **가정으로 채택(결정, 2026-09-28)**: Trossen 문서는 라이다를 "(Optional)"이라고 명시하며
> 실물 확인은 하지 못했다. 실물 확인 대신 **A2M8(방출창 빨간 띠)이 3대(`locobot_0/1/2`) 모두
> 장착돼 있다고 가정**하고 진행한다 — 아래 §3 참고. 나중에 실물이 A2M12거나 미장착으로 확인되면
> 이 문서와 `isaac_marl`의 lidar `prim_path`([`isaac_marl/assets/README.md`](../../../isaac_marl/assets/README.md))
> 설정을 함께 갱신해야 한다.

출처: [Specifications — RPLIDAR A2](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications.html#rplidar-a2-360-laser-range-scanner-optional),
공식 데이터시트: [`vendor/datasheets/SLAMTEC_RPLIDAR_A2M8_datasheet_v2.6_en.pdf`](vendor/datasheets/SLAMTEC_RPLIDAR_A2M8_datasheet_v2.6_en.pdf)
(Slamtec 공식, rev 2.6, 2021-04-02 — [원본 다운로드 링크](https://download.slamtec.com/api/download/rplidar-a2m8-datasheet/2.6?lang=en)).
URDF 1차 출처: [`vendor/urdf/lidar.urdf.xacro`](vendor/urdf/lidar.urdf.xacro).

## 1. 측정 성능 (공식 데이터시트 Figure 2-1, A2M8 기준)

| 항목 | Min | Typical | Max | 비고 |
|---|---:|---:|---:|---|
| 측정 거리 | 0.20 m | — | 12 m | 백색 물체·반사율 70% 기준 |
| 측정 각도 | — | 0–360° | — | |
| Scan Field Flatness | −1.5° | — | 1.5° | |
| 거리 분해능 | — | <0.5 mm(1.5m 이내) / <거리의 1% (전 범위) | — | |
| 각도 분해능 | 0.45° | 0.9° | 1.35° | 10Hz 스캔 기준 |
| 샘플 지속시간 | — | 0.125 ms | — | |
| 샘플레이트 | 2000 Hz | 8000 Hz | 8010 Hz | |
| 스캔레이트(회전수) | 5 Hz | 10 Hz(600rpm) | 15 Hz | 1회전당 데이터 |

> Trossen 문서 원문: "Each RPLIDAR A2 can take up to 8000 samples of laser ranging per second...
> perform 2D 360° scans within a range of 12 meters (18m with a bit of firmware adjustment)."
> — 18m는 펌웨어 조정 시의 확장치이며 데이터시트 정격(12m)과는 다르다.

## 2. 레이저/전기/기계 사양 (공식 데이터시트)

| 항목 | 값 |
|---|---:|
| 레이저 파장 | 775–785(typ)–795 nm (적외선) |
| 레이저 피크 출력 | 3–5 mW (typical 3mW) |
| 레이저 안전 등급 | FDA Class I |
| 전원 | 5V DC 별도 공급(코어/모터 분리), XH2.54-5P 커넥터 |
| MOTOCTL PWM 주파수 | 25,000 Hz (typical), duty cycle 0–100%(60%가 10Hz 스캔 시 typical) |
| **무게** | **190 g** (typical, min/max 미공개) — URDF 링크 질량 0.196kg과 거의 일치(교차검증됨) |
| 동작 온도 | 0–40 °C |
| 최대 지름 | ⌀76 mm (하단 케이스), 장착 서클 ⌀72.5mm |
| 높이 | 41 mm |
| 장착 나사 | M3 ×4 (주의: 바닥 나사 길이 4mm 초과 시 내부 모듈 손상) |
| 동작 방식 | 삼각측량(laser triangulation), 시계방향 회전 스캔 |

## 3. A2M8 vs A2M12 — 실물 확인 필요

Trossen 원문:

> "Your LoCoBot may have come with an A2M8 or an A2M12 depending on when it was purchased. The
> A2M8 has a red band around its emitter window, while the A2M12 has a purple band."

| 항목 | A2M8 | A2M12 |
|---|---|---|
| 방출창 색 띠 | 빨강 | 보라 |
| 측정 거리(공식) | 12 m | 12 m(문서상 A2 계열 공통 스펙, A2M12 세부 데이터시트는 이번 조사에서 확인하지 않음 — 미확인) |

**이 문서의 §1·§2 수치는 A2M8 데이터시트 기준이다.** 실물이 A2M12라면 별도로 해당 모델 데이터시트를
받아 대조해야 한다(A2M8/A2M12는 방출창 색과 발매 시기만 다르고 스펙은 거의 동일하다고 알려져 있으나,
A2M12 데이터시트를 직접 열람해 검증하지는 않았다).

## 4. URDF 시뮬레이션 파라미터

| 항목 | 값 |
|---|---:|
| 링크 질량 | 0.196 kg |
| 관성(대각) | Ixx=9.075e-5, Iyy=8.776e-5, Izz=1.268e-4 |
| 장착 위치(Create3+**large** 타워 — WX250s 전용, `camera_tower_link` 기준) | x=−0.066095, y=0, z=0.462 m |
| 조인트 타입 | `fixed`(라이다 몸체는 고정, 내부 회전 미러/코어만 실제로 회전) |
| `show_lidar` 인자 | `locobot.urdf.xacro`가 `show_lidar` 불리언으로 라이다 유무를 켜고 끌 수 있게 되어 있음(기본값 `true`) — 실물에 없으면 시뮬레이션에서도 `false`로 둬야 함 |

> WX250s는 `camera_tower_size=large`가 자동 적용되어(→ [`SPEC_PAN_TILT_CAMERA.md`](SPEC_PAN_TILT_CAMERA.md))
> 라이다 장착 z가 small 타워(0.402m, 다른 팔용)보다 6cm 높다.

지면 기준 절대 높이(≈62.7cm)는 팬틸트와 동일 레벨 — [`SPEC_MASS_SIMULATION.md`](SPEC_MASS_SIMULATION.md) 참고.

## 5. Isaac Lab RayCaster 설정 시 참고

RPLIDAR A2를 Isaac Lab의 `RayCasterCfg`(또는 LiDAR 센서)로 근사할 때 위 표의 수치를 그대로 쓸 수
있다: 360° FOV, 0.2–12m range, typical 0.9°(≈400포인트/회전) 또는 max 8000 sample/s ÷ 10Hz =
800포인트/회전(§1 "Scan Rate" 각주: "typical value is measured when RPLIDAR takes 800 samples per
scan"). 노이즈 모델은 데이터시트에 명시되지 않아 미확인 — 필요시 별도 실측 권장.
