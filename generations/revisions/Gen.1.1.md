---
revision: Gen.1.1
generation: gen1
status: approved
reason: 노트북 04 5.1.4절(구세대 기준선 대 대조군 종합 비교표)에 8종 단일 시각화와 해석을 더하고 이를 만드는 스크립트 함수와 그림 파일을 추가한다
approved_by: 연구 책임자(사용자)
approved_on: 2026-11-19
files:
  - notebooks/04_benchmark_models.ipynb
  - scripts/legacy_control_baselines.py
  - assets/figure/04_benchmark_models/control_comparison/**
---

# Gen.1.1 개정 선언

## 변경 내용

- 바꾸는 것: 노트북 04의 5.1절 셀(5.1.4 표와 시각화 8종, 해석 문단), 대조군 스크립트의 5.1.4절 함수
  (`_collect_section5_1_4_records`, `plot_section5_1_4_figures`, `_build_section5_1_4_cells`, `update_section5_1_4_only`),
  `assets/figure/04_benchmark_models/control_comparison/` 아래 그림(기존 4개 갱신, `fig5_1_4_01`~`08` 8개 추가).
- 바꾸지 않는 것: Generation 1의 다른 노트북(01~03, 05)과 스크립트, 학습·평가 코드, 봉인 공유 라이브러리, Generation 2·3.
- 결과 재현성에 미치는 영향: 학습·평가 결과를 새로 만들지 않는다. 기존 저장 결과를 읽어 표와 그림을 다시 그리는 변경이라
  옛 체크포인트·결과 수치는 그대로다. 노트북 04의 출력 셀과 그림 파일 내용은 바뀐다.

## 검사 기록

- `check_generations.py --staged` 결과: 커밋 직전에 기록(본문 아래 커밋 메시지와 `VERSIONS.md` 행 참고).
- 시험: `tests/governance` 전체, 노트북 04 JSON 구조 확인.
- 감사: 없음(시각화 보완이며 수치 생산 코드 변경이 아님).

## 마무리

- 커밋 트레일러: `Gen: 1`, `Revision: Gen.1.1`
- 태그: `Gen.1.1`
- 레지스트리 갱신: `revision`을 Gen.1.1로, `freeze_manifest.py --owner gen1 --write`로 해시 목록 재작성
- `docs/governance/VERSIONS.md`에 행 추가
