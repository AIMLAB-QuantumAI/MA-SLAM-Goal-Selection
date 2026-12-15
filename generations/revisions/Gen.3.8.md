---
revision: Gen.3.8
generation: gen3
status: approved
reason: Gen.3.7 하이브리드(hybrid_rah)의 모드 규칙에 서로 독립으로 켜고 끌 수 있는 모듈 세 개(L 손실 인지 R 전환, G 직접 도달 D 허용, B 로봇별 바이트 예산)를 옵션으로 더하고, 모듈별 기여를 2³ 요인 배치로 분리해 기존 지도 공유 방법 네 종과 함께 평가하는 S4 도구를 추가한다
approved_by: 의장(연구 책임자(사용자) 2026-12-08 지시 "너가 의장으로서 결정이 필요한 항목을 결정하고 오케스트레이션을 진행하라"에 따른 승인)
approved_on: 2026-12-08
files:
  - sim2d_gen3/rah_modules.py
  - sim2d_gen3/share.py
  - sim2d_gen3/share_baselines/arm.py
  - sim2d_gen3/share_baselines/common.py
  - sim2d_gen3/share_baselines/delta_crdt.py
  - sim2d_gen3/transport.py
  - sim2d_gen3/nbtools/studies.py
  - scripts/gen3/regress_gen38.py
  - scripts/gen3/gen38_pilot.py
  - scripts/gen3/benchmark_s4_queue.py
  - scripts/gen3/benchmark_s4_tune.py
  - scripts/gen3/simulate_gen38.py
  - scripts/gen3/cells_benchmark.py
  - scripts/gen3/cells_mockup.py
  - scripts/gen3/analysis/**
  - tests/gen3/**
  - docs/research/**
  - docs/governance/VERSIONS.md
---

# Gen.3.8 개정 선언

승인 근거: 2026-12-08 연구 책임자 지시에 따라 의장이 S4 사전등록(`docs/research/proposal/20261207_gen38_prereg.md`, 15절)의 결정 항목 여섯 개를 정했고, 그 첫 항목으로 이 개정의 범위를 승인했다. 결정 내용은 사전등록 15절과 사양 JSON `decisions`에 있다. 구현 범위와 계약은 사전등록 3절(모듈 정의), 3.6절(시험 계약), 3.7절(옵션 표), 4절(구현 구조)과 독립 감사 보고 `docs/research/audit/20261207_gen38_prereg_audit/audit_report.md`(v0.1, FAIL), `audit_report_v02.md`(v0.2, PASS)를 따른다.

## 변경 내용

- 바꾸는 것:
  - `sim2d_gen3/rah_modules.py`(새): 모듈 L, G, B의 순수 상태 기계. 환경과 전송에 쓰지 않는다.
  - `sim2d_gen3/share.py`: `_hybrid_option_schema`에 옵션 14개(`mod_loss`, `mod_reach`, `mod_budget`과 매개변수), `HybridRahPolicy`의 모드 갱신, 정산, 지도와 요약 송신, 제출, 요약 기록 갈고리. 옵션이 `off`면 갈고리는 아무것도 하지 않는다.
  - `sim2d_gen3/share_baselines/arm.py`: `ARM_SOURCE_FILES`에 `sim2d_gen3/rah_modules.py` 한 항목. 팔 소스 해시가 명시 목록만 해시하므로 이 항목이 없으면 모듈 코드가 팔 식별에서 빠진다.
  - S4 도구: 회귀(`regress_gen38.py`), 시운전(`gen38_pilot.py`), 조정과 평가 실행기(`benchmark_s4_queue.py`, `benchmark_s4_tune.py`), 판정기(`analysis/g4_decide.py`), 목업 재생(`simulate_gen38.py`), 노트북 읽기 함수와 절 모듈, 시험.
- 바꾸지 않는 것(2026-12-12 예외는 아래 "추가 변경"): 하니스(`scripts/gen3/eval_suite.py`, `run_benchmark.py`), `transport.py`, `env.py`, 기존 지도 공유 방법의 정책 코드, 다른 세대, 봉인 공유 라이브러리 `sim2d`, 학습기 코어, 역할 노트북 01~03.
- 결과 재현성에 미치는 영향: 세 모듈이 모두 `off`(기본)거나 `shadow`면 결과는 Gen.3.7(커밋 `d9c37f2`)과 비트 단위로 같아야 한다(사전등록 6.1절 회귀 486 에피소드). 소스 해시와 팔 소스 해시는 바뀌므로 S3 결과 행을 S4 행과 짝 비교하지 않고 S4의 모든 팔을 새로 돈다. S3 동결 대조(`source_problems`)는 S3 동결 커밋 `d9c37f2`의 코드에서만 성립하며, S3 재현은 그 커밋의 사본으로 한다.

## 추가 변경 (2026-12-12, 사전등록 v1.1)

- 범위 축소: 6.2절 시운전의 G 신호 분리 실패에 따라 의장이 결정 문서 `docs/research/proposal/20261208_gen38_stage0_pilot.md`의 안 (가)를 채택했다. G(`mod_reach`)의 코드는 남기고 S4의 모든 팔에서 `off`로 두며, 평가는 L과 B의 2² 요인 배치다. 모듈 코드는 바뀌지 않는다.
- DC 메모리 수정(결과 불변): 기존 방법 DC의 10 kbit/s 에피소드가 전송 계층이 붙잡는 지도 메시지 사본의 칸 목록 때문에 6~15 GB 이상을 써서 WSL 메모리 한도(16 GB) 안에서 끝나지 않았다. 다음 세 파일을 고친다.
  - `sim2d_gen3/transport.py`: `enqueue`에 키워드 `release_payload`(기본 거짓)를 더한다. 참이면 부호화한 뒤 전송 계층 사본의 칸 목록만 비우고, `dds_reliable_like`에서는 무시한다.
  - `sim2d_gen3/share_baselines/common.py`: `_send_map`만 `release_payload=True`를 넘긴다.
  - `sim2d_gen3/share_baselines/delta_crdt.py`: 장부 항목을 int32 배열로 보관하고, 확인 전 구간은 `canonical_cells`와 같은 규칙의 합집합으로 합친다.
- 보내는 바이트, 전달 내용, 장부 값과 순서는 같아야 한다. 정의와 검증은 사전등록 12절 10항, 시험은 `tests/gen3/test_dc_memory_fix.py`, 회귀는 6.1절의 `baselines_r4` 묶음 재대조(결정 문서 1절)다. 제안 계열과 전송 규약 팔은 `release_payload`를 넘기지 않으므로 코드 경로가 같다.
- 세 파일이 팔 소스 목록에 있어 모든 팔의 `arm_id`가 다시 바뀐다. S4는 S3 행과 짝 비교하지 않고, 팔 소스 해시는 2단계 동결 때 기록하므로 동결 절차는 그대로다.

## 추가 변경 (2026-12-12, 사전등록 v1.2)

- 6.1절 회귀 통과: 수정 전 코드로 264칸 중 263칸, 남은 DC 10 kbit/s 한 칸은 메모리 수정을 두 쪽에 적용해, 모두 불일치 0이다(결정 문서 1.1절).
- DC 배열 부호화 경로(결과 불변, 커밋 `9c13edf`): 메모리 수정 뒤에도 DC 10 kbit/s 에피소드 하나가 약 4.4시간 걸렸고, 시간의 약 94%가 지도 메시지 부호화의 파이썬 반복문이었다. 같은 세 파일에 같은 바이트를 내는 numpy 경로를 더한다.
  - `sim2d_gen3/transport.py`: `encode_compact`가 정수 배열 (k, 3) 칸을 `_encode_compact_array`로 부호화한다. 목록과 튜플은 원래 경로다.
  - `sim2d_gen3/share_baselines/common.py`: `canonical_cells_array`와 `_send_map`의 배열 분기(`dds_reliable_like`는 목록으로 넘김).
  - `sim2d_gen3/share_baselines/delta_crdt.py`: 구간 합집합과 전체 상태가 배열을 돌려준다.
- 배열을 넘기는 호출자는 DC뿐이다. 정의는 사전등록 12절 11항, 시험은 `tests/gen3/test_compact_array_path.py`, 회귀는 새 코드 264칸 재대조(결정 문서 1.2절 라, 불일치 0)다. 같은 여섯 DC 칸이 54~878초로 줄었다.
- v1.2 독립 감사 PASS(BLOCKER와 MAJOR 없음, MINOR 6, 보고 `docs/research/audit/20261212_gen38_v12_audit/audit_report.md`, 대상 커밋 `9517d7a`). 실행 코드는 `9c13edf` 그대로 두고, 보장 범위(정수 (k, 3) 배열과 유효한 머리)를 문서에 좁혀 적고 시험을 보강했다(결정 문서 1.3절).

## 추가 변경 (2026-12-15, 사전등록 v1.3)

- tune_a 무익 검사가 G4 FAIL-FUTILE이 되어(기록 문서 `docs/research/proposal/20261215_gen38_tune_a_futility.md`), 연구 책임자가 사전등록 9.7절의 갈래를 골랐다. H37을 제안 팔로 하는 G2r만 평가한다(커밋 `643e427`).
- 바뀐 도구는 `scripts/gen3/benchmark_s4_tune.py`(경로 함수), `scripts/gen3/benchmark_s4_queue.py`(경로 평가 계획, 실행 가능한 기존 방법이 없으면 거부), `scripts/gen3/analysis/g4_decide.py`(제안 팔 인자, 경로 판정, 경로 사양과 계획 팔 대조의 FAIL-FREEZE, 범위 문장), `sim2d_gen3/nbtools/studies.py`(15절 결정 8 요약)와 시험이다. 모두 동결 해시 밖이며 실행 코드, 판정 칸, 문턱, 표본, 조정 격자는 그대로다.
- v1.3 독립 감사 PASS(BLOCKER와 MAJOR 없음, MINOR 5, NOTE 6, 보고 `docs/research/audit/20261215_gen38_v13_audit/audit_report.md`, 대상 커밋 `643e427`). 반영 커밋은 `8ee2cb4`이며 tune_b와 평가 행을 읽기 전에 했다. 평가 동결 커밋과 판정 보고에 이 도구 커밋을 적는다.

## 레지스트리

레지스트리의 gen3 `revision`은 이번에는 올리지 않는다(Gen.3.7 유지). 올리면 역할 노트북 00~05의 Generation 3 절 머리글을 다시 조립해야 하고, 사용자가 실행 중인 01 노트북의 출력이 지워진다. S4 판정 보고를 노트북에 반영할 때 재조립과 함께 올린다(Gen.3.7 선언의 "레지스트리" 절과 같은 사정).

## 검사 기록

- 회귀 동결: `scripts/gen3/regress_gen38.py`로 기준 코드 222 에피소드와 새 코드 264 에피소드를 대조한다(결과는 VERSIONS.md 행).
- 시험: `tests/gen3` 전체(결과는 VERSIONS.md 행).
- 감사: 구현 독립 감사(Antigravity carbon) 보고는 `docs/research/audit/` 아래에 둔다.

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.8`
- 태그: 구현 감사 PASS 뒤 연구 책임자 확인을 받아 붙인다
- `docs/governance/VERSIONS.md`에 행 추가
