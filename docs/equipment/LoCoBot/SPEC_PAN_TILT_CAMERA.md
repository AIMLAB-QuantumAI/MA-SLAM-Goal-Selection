# 팬틸트 + RealSense D435 카메라

출처: [Specifications — Pan & Tilt](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications.html#pan-tilt),
[Specifications — RealSense D435](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications.html#intel-realsense-depth-camera-d435).
URDF 1차 출처: [`vendor/urdf/pan_and_tilt.urdf.xacro`](vendor/urdf/pan_and_tilt.urdf.xacro).

## 1. 팬틸트 서보 — DYNAMIXEL 2XL430-W250

Trossen 설명:

> "The DYNAMIXEL 2XL can control two axis with a single module... 360 degrees control mode with its
> contactless magnetic encoder and hollow back case assembly structure and Metal gear (Powder
> Metallurgy)..."

공식 스펙 (출처: [Robotis e-Manual — 2XL430-W250](https://emanual.robotis.com/docs/en/dxl/x/2xl430-w250/), 듀얼 모터 중 1채널 기준):

| 항목 | 9.0 V | 11.1 V(권장) | 12.0 V |
|---|---:|---:|---:|
| Stall Torque | 1.0 N·m | 1.4 N·m | 1.5 N·m |
| Stall Current | 1.0 A | 1.3 A | 1.4 A |
| No-load Speed | 47 rpm | 57 rpm | 61 rpm |

| 항목 | 값 |
|---|---:|
| 동작 전압 | 6.5–12.0 V(권장 11.1V) |
| 무게(모듈 전체, 2채널) | 98.2 g |
| 위치 분해능 | 4096 pulse/rev |
| 감속비 | 257.4 : 1 |

LoCoBot 전 모델 공통 서보 ID(`locobot_base.html`/`locobot_wx250s.html` 등 모든 팔 변형에서 10/11로 동일):

| ID | 조인트명 | 모델 | Baudrate |
|---|---|---|---|
| 10 | pan | 2XL430-W250 | 1 Mbps |
| 11 | tilt | 2XL430-W250 | 1 Mbps |

## 2. 조인트 한계 및 질량 (URDF 1차 출처, Create3+"large" 타워 조합)

`locobot.urdf.xacro`는 `arm_type == 'mobile_wx250s'`일 때 `camera_tower_size`를 자동으로
**"large"**로 선택한다(다른 모든 팔은 "small"). WX250s의 더 긴 팔이 카메라·라이다와 간섭하지
않도록 타워를 더 높인 것으로 보인다.

| 조인트 | 회전축 | Min | Max | effort | velocity | 링크 질량 |
|---|---|---:|---:|---:|---:|---:|
| `pan` | z | −90° | +90° | 2 | π rad/s | 0.098997 kg |
| `tilt` | (틸트축) | −90° | +75° | 2 | π rad/s | 0.019845 kg |
| `camera`(D435 장착, fixed) | — | — | — | — | — | 0.072 kg |

팬틸트 타워 장착 위치(`camera_tower_link` 기준, Create3+**large** 조합):
`origin xyz = (0.061228, 0, 0.462)` m — small 타워(다른 팔용)보다 z가 6cm 높다(0.402→0.462).
지면 기준 절대 높이는 [`SPEC_MASS_SIMULATION.md`](SPEC_MASS_SIMULATION.md)의 "설치 높이 스택"
참고(≈62.7 cm).

## 3. Intel® RealSense™ Depth Camera D435

Trossen 설명: "Part of the Intel® RealSense™ D400 series of cameras... Perfect for developers,
makers, and innovators looking to bring depth sensing to devices." 상세 수치는 Trossen 문서에
없어 Intel 공식 제품 페이지에서 직접 확인했다.

출처: [Intel 공식 제품 스펙 페이지](https://www.intel.com/content/www/us/en/products/sku/128255/intel-realsense-depth-camera-d435/specifications.html)

| 항목 | 값 |
|---|---|
| 깊이 기술 | Active Stereoscopic(IR 스테레오, Global Shutter) |
| 깊이 출력 해상도 | 최대 1280×720 |
| 깊이 FOV | 85.2° × 58°(± 오차 있음, D400 시리즈 데이터시트 기준 87°±3° × 58°±1°) |
| 권장 동작 거리 | 약 0.3 – 3 m (최대 이론치 10 m, 반사율/조도에 따라 저하) |
| RGB 센서 | 있음(최대 1920×1080, 웹 자료 — Intel 스펙 페이지엔 해상도 수치 없음, 미확인) |
| 프레임레이트 | 최대 90 fps(깊이), 웹 자료, 미확인 |
| 카메라 본체 크기 | 90 mm × 25 mm × 25 mm |
| 인터페이스 | USB 3.0 Type-C |
| 무게 | Intel 페이지에 미기재. URDF 링크 질량(0.072 kg = 72 g)이 공개적으로 알려진 D435 실측 무게(~72g)와 일치해 교차검증됨 |
| 프로세서 | Intel® RealSense™ Vision Processor D4 + D430 모듈 |

전체 데이터시트: [Intel RealSense D400 Series Datasheet (PDF)](https://www.intelrealsense.com/wp-content/uploads/2020/06/Intel-RealSense-D400-Series-Datasheet-June-2020.pdf)
(Trossen 문서가 직접 링크한 원문. Intel 제품 페이지로 핵심 수치를 교차검증했고, PDF
자체는 열람하지 않았다 — 더 정밀한 FOV/노이즈 특성이 필요하면 이 PDF를 직접 확인 권장.)
