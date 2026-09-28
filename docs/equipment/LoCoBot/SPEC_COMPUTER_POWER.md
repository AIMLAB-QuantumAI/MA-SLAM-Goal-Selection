# 컴퓨터 & 전원

## 1. Intel® NUC Mini PC

출처: [Specifications — Intel NUC Mini PC](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications.html#intel-nuc-mini-pc)
(Trossen 공식 문서 원문 그대로, 정확한 SKU는 명시되지 않음):

> "8th Gen Intel Dual-Core i3, 8GB DDR4 Ram, 240GB Solid State Drive (SSD), Intel Iris Plus
> Graphics 655, Wifi, Bluetooth 5.0, Gigabit Ethernet, 4k Support, Card Reader, Dual monitor
> Capable, HDMI, USB, Thunderbolt 3, Ubuntu 20.04."

| 항목 | 값 |
|---|---|
| CPU | 8세대 Intel Core, 듀얼코어 i3 |
| GPU(내장) | Intel Iris Plus Graphics 655 |
| RAM | 8 GB DDR4 |
| 저장장치 | 240 GB SSD |
| 무선 | Wi-Fi, Bluetooth 5.0 |
| 유선 | Gigabit Ethernet |
| 영상 출력 | HDMI, 4K 지원, 듀얼 모니터 가능, Thunderbolt 3 |
| 기타 I/O | 카드리더, USB |
| OS | Ubuntu 20.04 |

**정확한 SKU 미확인**: "8th Gen Dual-Core i3 + Iris Plus Graphics 655" 조합은 Intel Core
i3-8109U(2코어/4스레드, 내장 Iris Plus Graphics 655 탑재 — 통상 i3에는 Iris Plus가 잘 안 붙는데
i3-8109U는 예외)와 정확히 일치한다. 이 CPU를 쓰는 NUC은 **NUC8i3BEH** 계열로 추정되지만, Trossen
문서에 모델명이 없어 **단정하지 않는다**. 무게·정확한 치수가 시뮬레이션에 필요하면 실물 라벨 또는
`sudo dmidecode -t system`으로 확인 요청.

## 2. MAXOAK K2 50,000mAh 파워뱅크 (NUC 전용 전원)

출처: [Specifications — MAXOAK K2](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications.html#maxoak-k2-50-000mah-power-bank)

> "The MAXOAK K2 Power Bank is designed to power laptop computers for long durations. This 50kAh
> (50,000Ah) power bank can keep the NUC and all peripherals running for 4h with moderate usage."
>
> (원문의 "50,000Ah"는 "50,000mAh"의 오기로 보인다 — 섹션 제목 자체가 "50,000mAh Power Bank"임)

| 항목 | 값 |
|---|---|
| 용량 | 50,000 mAh |
| NUC+주변기기 연속 사용 시간 | 약 4시간(보통 사용 기준) |
| 출력 포트 | 20V 5A / 12V 2.5A 배럴잭 각 1, 5V 2.1A USB-A ×2, 5V 1A USB-A ×2 |
| 제품 페이지 | [maxoak.net/products/maxoak-k2-50000mah-power-bank](https://maxoak.net/products/maxoak-k2-50000mah-power-bank) |

**용도**: NUC 컴퓨터와 주변기기(카메라, 라이다, 팬틸트 서보 등 "머리" 계통) 전용 전원이며, **Create3
베이스 구동 모터/바퀴는 별도로 자체 내장 배터리(26Wh, [`SPEC_MOBILE_BASE_CREATE3.md`](SPEC_MOBILE_BASE_CREATE3.md)
참고)를 쓴다.** 즉 LoCoBot 1대는 전원 계통이 최소 2개로 분리되어 있다:

1. **Create3 자체 배터리**(26Wh, 14.4V 4S Li-ion) → 구동 모터, Create3 자체 센서
2. **MAXOAK K2 파워뱅크**(50,000mAh, 다중 출력) → NUC, 팔 서보(U2D2 경유), 팬틸트, 카메라, 라이다

[Hardware Setup 가이드](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/getting_started/hardware.html)에서
확인 가능한 배선 정보는 라이다 전원선 언급 하나뿐이다: "Wrap the lidar's thinner power cable around
the back of the LoCoBot's base and insert it into the 2.1A port on the left side of the battery." —
즉 라이다는 MAXOAK K2의 5V 2.1A USB-A 포트에서 전원을 받는다. 팔 서보(XL430-W250, 동작전압
6.5–12V)와 팬틸트(2XL430-W250) 전원 계통의 정확한 배선도는 이 문서만으로 확인 못 했다(미확인).

## 3. 전체 전력 예산 관련 참고 수치

시뮬레이션에서 배터리 소모 모델링이 필요할 경우 참고할 수 있는 1차 출처 수치 모음(각 컴포넌트 문서에
이미 있는 값의 재정리):

| 소자 | 전압 | 스톨 전류(참고 상한) |
|---|---:|---:|
| XL430-W250 ×5(팔) | 11.1V 권장 | 1.3A ×5 = 6.5A(전부 스톨 동시 발생 시 이론 상한, 실사용은 훨씬 낮음) |
| 2XL430-W250(팬틸트) | 11.1V 권장 | 1.3A |
| Create3 배터리 | 14.4V 공칭 | 26Wh 용량 기준, 정격 전류 미공개 |

이 표는 "이론적 최대"이며 실제 평균 소비전력과는 다르다. 정밀한 전력 시뮬레이션이 필요하면 실측
권장.
