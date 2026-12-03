# 시스템 개요

대상: **LoCoBot WidowX-250 6DOF (iRobot Create® 3 베이스)** — 확정(2026-09-28), `isaac_marl/assets/usd/locobot_wx250s.usd`와
일치. 출처:
[Specifications](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications.html) ·
[LoCoBot WidowX-250 6 DOF](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications/locobot_wx250s.html) ·
[LoCoBot Base](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications/locobot_base.html) ·
[Arms Specifications — In-Depth](https://docs.trossenrobotics.com/interbotix_xsarms_docs/specifications.html#in-depth-specifications)

> **정정 이력**: 초기 조사(2026-09-28 오전)는 참조용 PincherX-100 도면을
> 기준으로 PX100을 조사했으나, 이후 시뮬레이션 기준 로봇이 LoCoBot WidowX-250 6 DOF임을
> 확인해 정정했다. PX100 관련 원문은 `vendor/urdf/`에 대조용으로만 남아 있다.

## 구성 요소 한눈에 보기

Trossen 공식 문서(`specifications.html`)가 명시한 구성:

> "The rover is powered by an Intel® NUC. An Intel® RealSense™ Depth Camera D435 sits atop an
> independently controlled pan/tilt mechanism (2XL430-W250) at the top of the platform... The
> (optional) 360 degree LIDAR can further improve both mapping and scanning... Newer versions of
> the robot are built on the iRobot® Create® 3 mobile robotics platform."

| 구성 요소 | 모델 | 비고 |
|---|---|---|
| 모바일 베이스 | iRobot® Create® 3 | 구형은 Yujin Robot Kobuki(YMR-K01-W1). 본 로봇은 Create3 (`isaac_marl/assets/README.md`) |
| 팔 | Interbotix WidowX-250 6DOF (WX250s), Low-profile "Mobile" 버전 | 6 DOF + 그리퍼, 9서보(XM430-W350 ×7 + XL430-W250 ×2) |
| 컴퓨터 | Intel® NUC Mini PC | 8th Gen Dual-Core i3, 8GB DDR4, 240GB SSD, Ubuntu 20.04 |
| 카메라 | Intel® RealSense™ D435 | 팬틸트(2XL430-W250) 위에 장착, "large" 타워(WX250s 전용, §3) |
| LIDAR | RPLIDAR A2 (선택) | A2M8 또는 A2M12, 실물 확인 필요 |
| 전원(NUC용) | MAXOAK K2 50,000 mAh 파워뱅크 | NUC·주변기기 전용, 베이스 자체 배터리와 별개 |
| 프레임 | 20×20 압출 알루미늄 + 3 mm 아노다이즈 알루미늄 플레이트 | T-슬롯 방식 |
| 구조 통신 | DYNAMIXEL U2D2 + 6포트 Power Hub | 팔 서보용 USB-TTL 컨버터 + 전원 분배 |

## 공식 "Model Specifications Table" (Trossen, LoCoBot 전체 시스템 기준)

`specifications.html`의 표를 그대로 옮긴다:

| 모델 | 총중량 | 자유도 | Reach(mm) | Span(mm) | Repeatability(mm) | Payload(g) |
|---|---:|---:|---:|---:|---:|---:|
| LoCoBot Base | 6.95 kg | - | - | - | - | - |
| LoCoBot PincherX-100(참고, 이 로봇 아님) | 7.72 kg | 4 | 300 | 600 | 5 | 50 |
| LoCoBot WidowX-200 | 9.45 kg | 5 | 550 | 1100 | 1 | 200 |
| **LoCoBot WidowX-250 6DOF** | **11.25 kg** | **6** | **750** | **1500** | **1** | **250** |

> **주 (단위 오류로 추정)**: 원문 표의 "Height (mm)"/"Width (mm)" 열은 전 모델 공통으로 63 / 35라는
> 값을 쓰는데, 이는 도면 실측값(총높이 622.8 mm, 베이스 폭 350 mm — 아래 §2, WX250s·PX100 도면
> 공통)과 소수점만 다르고 자릿수가 정확히 10배 어긋난다. 즉 Trossen 표의 헤더 단위 표기가
> **"mm"가 아니라 "cm"의 오기**로 보인다(63 cm ≈ 630 mm ≈ 622.8 mm, 35 cm = 350 mm — 도면과
> 일치). 이 문서에서는 도면 실측값을 신뢰하고, 표의 Height/Width 열은 신뢰하지 않는다. 총중량(kg)
> 열은 이 오류와 무관한 별도 컬럼이라 그대로 인용했다.

**WX250s 자신의 스펙(650mm reach, 1300mm span — [`SPEC_ARM_WIDOWX250S.md`](SPEC_ARM_WIDOWX250S.md) §1)과
위 750/1500mm이 다른 이유**: 위 표는 LoCoBot 시스템 전체(바닥~마스트~팔) 관점, WX250s 자신의
스펙은 팔의 자체 베이스를 원점으로 한 수치다 — 마스트 높이만큼 실질 도달범위가 늘어나는 방향(750>650)과
정합적이다.

## 공식 치수 도면 (Trossen "LoCoBot WX250 6DOF Quick Specs", DWG No.15, Rev.0, 2021-02-05)

출처: [`vendor/drawings/Trossen_LoCoBot_WX250_6DOF_DWG15_drawing.png`](vendor/drawings/Trossen_LoCoBot_WX250_6DOF_DWG15_drawing.png)
(공식 사이트에서 직접 다운로드). **핵심 발견**: 이 도면은 PX100 도면(DWG13, 같은 발행일)과
**베이스·마스트 치수가 완전히 동일**하다 — 두 제품이 같은 베이스+마스트를 공유하고 팔(어깨~그리퍼)만
다르다는 뜻이다. 상세 근거는 [`vendor/drawings/README.md`](vendor/drawings/README.md).

**버전 채택(결정, 2026-09-28)**: 이 도면 세트는 발행일(2021-02-05)로 미루어 Kobuki
버전일 가능성도 있었지만, **Create3판으로 간주**하고 쓴다. Create3 버전의 독자적인 마스트 높이는
URDF 기준(`camera_tower_size=large`)으로 [`SPEC_MASS_SIMULATION.md`](SPEC_MASS_SIMULATION.md)
"설치 높이 스택"에 별도 정리했다(≈62.7cm — 이 도면의 62.28cm과 같은 자릿수).

### 베이스·마스트 치수 (PX100 도면과 공통)

| 치수 | 값 | 설명 |
|---|---:|---|
| 총높이 | 622.8 mm | 바닥~팔 최상단(카메라 마운트 포함 전체) |
| 마스트(수직 프레임) 높이 | 527.25 mm | 베이스 상판~팔 장착부 |
| 마스트 중간 구간 | 329.5 mm | |
| 베이스~마스트 하단 | 64.75 mm | |
| 베이스 높이 | 58 mm | |
| 카메라 돌출부 전체 길이 | 261.84 mm | 카메라 마운트 팔 포함 전방 돌출 |
| 카메라 돌출부(짧은 구간) | 198 mm | |
| 베이스 폭(정면) | 350 mm | 사각 프레임 하부 폭 |
| 원형 상판 최대 지름 | 334.39 mm | 평면도 |
| 원형 상판 중간 지름 | 286.35 mm | |
| 원형 상판 내측 지름 | 210 mm | |

### WX250s 팔 세그먼트 치수 (이 도면에서만, PX100과 다른 부분)

| 치수 | 값 | 설명 |
|---|---:|---|
| 어깨~팔꿈치 세로 구간 | 50 mm | |
| 팔꿈치~손목틸트 상완 구간 | 250 mm | |
| 손목틸트~손목회전 구간 | 68 mm | |
| 손목회전~그리퍼 구간 | 63 mm | |
| 팔꿈치 수직 낙차(그림 자세 기준) | 250 mm | 도면이 팔을 굽힌 특정 자세로 그려 투영값임(직선 링크 길이 아님) |
| 그리퍼 중심 오프셋(평면도) | 103 mm | PX100의 87.77mm보다 큼 |

정확한 관절 간 링크 길이(자세 무관)는 [`SPEC_ARM_WIDOWX250S.md`](SPEC_ARM_WIDOWX250S.md)의 URDF
조인트 원점 값과 PoE `M`/`Slist` 행렬을 쓴다.

## 총중량 대조 요약

세 가지 독립적인 방식으로 얻은 총중량을 [`SPEC_MASS_SIMULATION.md`](SPEC_MASS_SIMULATION.md)에서
비교한다 — (1) Trossen 공식 스펙표 **11.25 kg**, (2) Interbotix 공식 URDF 링크 질량 합산(라이다
포함 ≈10.00 kg / 미포함 ≈9.80 kg), (3) Create3 베이스 단독 공식 중량(2차 출처) 4.68 kg + Trossen
Base 총중량 6.95 kg 비교. 세 값이 정확히 일치하지 않는 이유와 시뮬레이션에서 어느 값을 쓸지
권장사항도 그 문서에 있다.
