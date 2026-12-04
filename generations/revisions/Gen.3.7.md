---
revision: Gen.3.7
generation: gen3
status: approved
reason: 기존 다중 로봇 지도 공유 방법(MARBLE형, MOCHA형, δ-CRDT형, Shi형)과 무지도 대조군을 같은 조건의 공유 정책으로 비교하기 위한 공통 기반(옵션 검증, 병합 전 수용 단계, 직접 경로, 메타데이터 바이트 운반, 우선 큐, 세 장부, 시점 기록, 원시 관측, 팔 식별자)과 기준선 정책을 스위치로 추가한다
approved_by: 총괄(연구 책임자(사용자) 2026-12-01 지시 "가상환경 설치 후 연구를 이어서 주관하라"에 따른 승인)
approved_on: 2026-12-01
files:
  - sim2d_gen3/share.py
  - sim2d_gen3/share_baselines/**
  - sim2d_gen3/transport.py
  - sim2d_gen3/env.py
  - sim2d_gen3/metrics.py
  - sim2d_gen3/experiment/levels.py
  - sim2d_gen3/experiment/manifest.py
  - scripts/gen3/eval_suite.py
  - scripts/gen3/run_benchmark.py
  - scripts/gen3/regress_gen37.py
  - scripts/gen3/tune_select.py
  - scripts/gen3/benchmark_s3_tune.py
  - scripts/gen3/benchmark_s3_queue.py
  - scripts/gen3/analysis/**
  - tests/gen3/**
  - docs/research/**
  - docs/governance/VERSIONS.md
---

# Gen.3.7 개정 선언

승인 근거: 2026-12-01 연구 책임자 지시 "가상환경 설치 후 연구를 이어서 주관하라"에 따라 총괄이 승인했다. 구현 범위와 계약은 명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md`(v3.1)와 감사 `docs/research/audits/20261201_A_S2_fidelity_audit.md`, `20261201_A_S2b_fidelity_recheck.md`, `20261201_A_S2c_fidelity_final.md`를 따른다.

## 변경 내용

- 바꾸는 것(1단계):
  - 공통 기반: 공유 정책 옵션 스키마와 검증, 공유 정책과 규약의 공통 가드, 병합 전 수용 훅(`accept_map`), 직접 1홉 경로(`direct`, 재전송·TCP 대기창·ACK 포함), 지도 메시지 메타데이터 봉투(`COM3`)와 수신 측 읽기 전용 접근자, 우선 큐(`queue_discipline`, 기본 `fifo`), 응용·무선·수용 세 장부, 25결정 시점 기록(선택), 원시 관측 기록(선택), 팔 식별자와 정규화 공유 옵션 기록, 회귀 동결 스크립트, 조정 선택식과 G2 판정 도구.
  - 기준선 정책: `sim2d_gen3/share_baselines/` 꾸러미. δ-CRDT형(`delta_crdt`)과 무지도 대조군(`no_map`)을 구현하고, MARBLE형(`marble_diff`), MOCHA형(`mocha_pull`), Shi형(`shi_ogm_sync`)은 등록부에 자리만 만든다(호출 시 명확한 예외). 이후 단계에서 각 모듈 파일만 채운다.
- 바꾸는 것(S3, 명세 `docs/research/proposal/20261202_s3_hybrid_spec.md` v3.1, 사전등록 `20261202_s3_prereg.md` v3.1): 제안 공유 정책 `hybrid_rah`(`HybridRahPolicy`, 용량 적응 하이브리드와 이웃별 창), 전송 접근자 `abandon`과 읽기 전용 `rtt_estimate`, 콜백 동안 `abandon` 차단과 전송 지문 보강, `hybrid_rah`의 확인 규약·compact 가드, `all_pairs` 행의 팔 식별 재계산 도우미, 실행기의 25결정 기록 전달(계획에 `checkpoints`가 있을 때만), S3 조정 선택 도구, 실행기와 G3 판정기. 기존 정책의 결과는 회귀 102쌍으로 불변을 확인한다.
- 바꾸지 않는 것: 다른 세대, 봉인 공유 라이브러리 `sim2d`, 학습기 코어, 역할 노트북과 그 생성 파일, 기존 공유 정책과 규약의 기본 동작.
- 결과 재현성에 미치는 영향: 기본 설정(공유 정책 `all_pairs`와 기존 Relay 계열 기본값, `fifo`, direct 미사용, 메타 꼬리 없음, 수용 훅 기본 True, 시점 기록과 원시 관측 꺼짐)에서 결과는 Gen.3.6과 비트 단위로 같아야 한다(명세 15.2~15.3절, `scripts/gen3/regress_gen37.py`). 평가 조건 해시(`eval_condition_sha256`)와 실행 매니페스트 해시는 소스 해시를 포함하므로 바뀌는 것이 정상이다. 규약 설정 기록(`protocol_record`)과 그 해시는 기본값에서 바뀌지 않는다.

## 팔 식별자의 소스 동결 절차 (감사 A-I1 B3)

팔 식별자(명세 C9)의 `source`는 선언 소스 집합 `sim2d_gen3.share_baselines.arm.ARM_SOURCE_FILES`(공유 정책, 기준선 다섯 모듈과 `shi_codec.py`, `arm.py`, `transport.py`, `env.py`)의 줄바꿈 정규화 내용 해시다. 팔의 나머지 값은 유효 설정에서 구한다. 옵션은 정책 옵션 스키마(`share.validate_options`)로 정규화하고, 표현과 direct 사용은 정책 클래스의 선언(`BaselinePolicy.arm_traits`, 기존 정책은 규약 인코딩과 direct 없음)에서, 큐는 규약 기록에서, 프로필은 이름과 매개변수 해시에서 구한다.

1. 세 기준선 구현과 그 감사가 끝난 커밋을 동결 커밋으로 정한다.
2. 그 커밋에서 `python -m sim2d_gen3.share_baselines.arm --source-only`를 실행해 `source`와 파일별 해시를 이 절 아래 "동결 기록"에 덧붙인다(이 문서의 다른 줄은 고치지 않는다).
3. 조정과 G2 실행 계획의 모든 팔(`eval_suite --dry-run`의 `arms`, 결과 행의 `arm_identity.source`)이 기록한 `source`와 같은지 대조한다. 다르면 실행하지 않고 원인을 기록한다.
4. 결과 행의 `arm_id`는 `arm.arm_id_of_identity(row["arm_identity"])`로, 설정에서는 `arm.arm_id_from_setting(setting, profile)` 또는 `python -m sim2d_gen3.share_baselines.arm --share ... --options ...`로 다시 계산해 같아야 한다. 평가 하니스는 실행 전에 실제 환경의 팔과 계획의 팔을 대조하고, 에피소드 뒤 direct 사용을 선언과 대조한다.

동결 기록:
- 동결 커밋: `c46302235bb19423b3095e5b74addb3ed8535dc0`
- 동결 일시: `2026-12-04`
- `source`: `ce605b1d8783eab6d71122e38472c9e4cdf54f2db4feaf671d43d4ef62a5e63c`
- 파일별 SHA-256:
  - `sim2d_gen3/share.py`: `8603d64fcb86d9dfe5c1fa6c6b6b2fe8fd3c64e7b2477e9d950b7678a2947e24`
  - `sim2d_gen3/share_baselines/__init__.py`: `3148772b758d8e2585b04119eb22a47682459dc641c025b58f893a7e73a2ee01`
  - `sim2d_gen3/share_baselines/common.py`: `a2aa8a865fd1e46e2a406253cb52c2411ba35f02d1df3b5a58ebc7f5eb5c5cc8`
  - `sim2d_gen3/share_baselines/delta_crdt.py`: `cc43fa0d38ee2be5aeda5418f8096d18f087fa6afd8913f67b75c0b7c86b91c9`
  - `sim2d_gen3/share_baselines/no_map.py`: `f79553c12f52e5820e4e6b0da2e5f3d782eaae8f097923d575c9c7c367f167a3`
  - `sim2d_gen3/share_baselines/marble.py`: `7c48a57c0a1800c70dd497502e50f2487592c4a73ed1f775e6c8f17bfab7564c`
  - `sim2d_gen3/share_baselines/mocha.py`: `7b073c53160477bfa50496d61092d15ebe7bb765e38a9fb9c502168a4c50eab2`
  - `sim2d_gen3/share_baselines/shi.py`: `f9ae947a87c7aa0196fe2df99195a1508e0cb4b866642c9d682e240411ec2e8e`
  - `sim2d_gen3/share_baselines/shi_codec.py`: `96333bc05cc438d24bbeab2c4463b1af098ca2d3aa262ee054459a4617ca7972`
  - `sim2d_gen3/share_baselines/arm.py`: `61a5c59132d80dd05bae767252ee8ddd1865d115b9b4c22a8b0a7764e408fd1e`
  - `sim2d_gen3/transport.py`: `5a2a3a9661dc2dbc4fadbdde32a026023fc010f4ffeb5cdd7b3da9979fac464d`
  - `sim2d_gen3/env.py`: `0a458302f712e25541fa0b714bc6e4c659373d76c7b2ce4da9d46afe30c9075d`

## 레지스트리

레지스트리의 gen3 `revision`은 이번에도 올리지 않는다(Gen.3.5 유지). 올리면 역할 노트북 00~05의 Generation 3 절 머리글이 레지스트리와 달라 `tests/gen3/test_role_notebooks.py`가 실패하는 기존 사정(VERSIONS.md의 "Gen.3.6 보류" 행)이 그대로이고, 역할 노트북 리팩토링이 다른 작업에서 진행 중이기 때문이다. 리팩토링이 끝난 뒤 재조립과 함께 올린다.

## 검사 기록

- 회귀 동결: 개정 전 코드로 기록한 지문과 개정 뒤 지문을 `regress_gen37.py --compare`로 대조(결과는 VERSIONS.md 행).
- 시험: `tests/gen3` 전체(결과는 VERSIONS.md 행).

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.7`
- 태그: `Gen.3.7`(기준선 구현이 모두 끝나고 감사 통과 뒤)
- `docs/governance/VERSIONS.md`에 행 추가
