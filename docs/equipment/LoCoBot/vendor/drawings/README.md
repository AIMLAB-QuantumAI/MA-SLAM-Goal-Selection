# LoCoBot 공식 치수 도면(Technical Drawing) 스냅샷

Trossen Robotics 공식 문서 사이트에서 그대로 내려받은 PNG 원문. 출처·다운로드일·체크섬:

| 파일 | 출처 | DWG No. | 발행일 | 비고 |
|---|---|---:|---|---|
| `Trossen_LoCoBot_WX250_6DOF_DWG15_drawing.png` | [locobot_wx250s.html](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications/locobot_wx250s.html) → `_images/locobotwx250s_drawing.png` | 15 | 2021-02-05 | **본 프로젝트가 실제로 쓰는 구성**(WX250s 6DOF 팔) |
| `Trossen_LoCoBot_PX100_DWG13_drawing.png` | [locobot_px100.html](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications/locobot_px100.html) → `_images/locobotpx100_drawing.png` | 13 | 2021-02-05 | 대조용(초기 조사 당시 참조로 받았던 도면과 동일 — 이 로봇에는 해당하지 않음, `README.md` 참고) |
| `Trossen_LoCoBot_Base_drawing.png` | [locobot_base.html](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications/locobot_base.html) → `_images/locobotbase_drawing.png` | — | — | 팔 없는 베이스 단독 도면 |

다운로드일: 2026-09-28. 무결성: [`SHA256SUMS.txt`](SHA256SUMS.txt).

## 핵심 관찰

PX100 도면(DWG13)과 WX250s 도면(DWG15)은 **베이스·마스트 치수가 완전히 동일**하다(총높이
622.8mm, 마스트 527.25mm, 베이스 폭 350mm, 원형 상판 지름 334.39/286.35/210mm 전부 일치) — 둘 다
같은 발행일(2021-02-05)의 **Kobuki 버전** 도면 세트로 보이며, 팔 장착부 이후(어깨~그리퍼)만
다르다. 즉 이 두 도면은 "베이스+마스트는 공용, 팔만 다른" 제품 라인업을 보여준다.

**주의**: 이 도면들은 Kobuki 버전으로 추정되고(발행일이 Create3 LoCoBot 출시 이전), 실제 로봇은
Create3 베이스를 쓴다. Create3 버전의 마스트(camera tower) 높이는 이 도면과 다를 수 있다 —
Interbotix 공식 URDF(`vendor/urdf/`)에서 뽑은 수치를 우선 신뢰한다. 자세한 근거는
[`../../SPEC_MASS_SIMULATION.md`](../../SPEC_MASS_SIMULATION.md) "설치 높이 스택" 참고.

## WX250s 도면에서 읽은 팔 세그먼트 치수 (DWG15, 측면도)

| 구간 | 값 |
|---|---:|
| 어깨~팔꿈치 세로 구간 | 50 mm |
| 팔꿈치~손목 상완 구간 | 250 mm |
| 손목틸트~손목회전 구간 | 68 mm |
| 손목회전~그리퍼 구간 | 63 mm |
| 팔꿈치 수직 낙차(그림 자세 기준) | 250 mm |
| 그리퍼 중심 오프셋(평면도) | 103 mm |

이 값들은 도면이 그려진 특정 자세(팔이 앞으로 뻗어 아래로 꺾인 자세) 기준의 투영 치수이며,
관절 사이 직선 거리(링크 길이)와는 다르다 — 정확한 링크 길이·조인트 오프셋은
[`../urdf/arms/mobile_wx250s.urdf.xacro`](../urdf/arms/mobile_wx250s.urdf.xacro)를 쓴다
(`../../SPEC_ARM_WIDOWX250S.md`에 정리됨).
