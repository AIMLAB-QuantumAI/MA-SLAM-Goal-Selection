---
revision: Gen.3.6
generation: gen3
status: approved
reason: 산업형 전송 기준선(TCP형, DDS 신뢰형)과 지도 변화분 공유 규약 변형(이웃 단위 전파와 되감기, 우선순위, 요약 재동기화)을 스위치로 추가하고 중간 속도 사다리 프로필과 지식 지표를 더한다
approved_by: 연구 책임자(사용자)
approved_on: 2026-12-01
files:
  - sim2d_gen3/env.py
  - sim2d_gen3/transport.py
  - sim2d_gen3/share.py
  - sim2d_gen3/link_profiles.py
  - sim2d_gen3/metrics.py
  - sim2d_gen3/experiment/levels.py
  - sim2d_gen3/experiment/spec.py
  - sim2d_gen3/nbtools/benchmark.py
  - scripts/gen3/eval_suite.py
  - scripts/gen3/run_benchmark.py
  - scripts/gen3/benchmark_*.py
  - scripts/gen3/real_protocol/**
  - tests/gen3/**
  - docs/research/**
  - generations/registry.json
  - docs/governance/VERSIONS.md
---

# Gen.3.6 개정 선언

승인 근거: 2026-12-01 연구 책임자 지시 "통신 규격은 제안한 대로 시뮬레이터 안에 산업형 기준선을 추가하고, 최종 결과에서 실제 통신 프로토콜을 적용해보는 방식으로 진행하자", 그리고 "통신 규약 설계를 구현하고 평가하여 TMC 논문 초안을 작성한다". 구현 범위의 세부(변형 종류, 평가 조건)는 설계 문서 `docs/research/proposal/20261124_p1_design_gen36.md`와 `20261130_d6_results.md`를 따른다.

## 변경 내용

- 바꾸는 것:
  - 전송 계층에 산업형 기준선 규약 두 가지(`tcp_like`: 응답 대기 시간 자동 조절과 보내는 양 조절, `dds_reliable_like`: 못 받은 것만 요청, 오래된 데이터 폐기, 늦게 합류한 쪽에 최근 분 재전송)를 추가한다. 실제 구현이 아니라 동작의 모사이며 문서에서도 그렇게 부른다.
  - 환경에 지도 변화분 공유 정책 스위치(`share_policy`)를 추가한다. 기본값은 현재 동작(성분 안 모든 쌍 단독 전송)이며 기본값에서 결과는 이 개정 이전과 비트 단위로 같아야 한다. 추가 정책은 이웃 단위 전파와 홉별 확인·되감기, 우선순위와 크기 상한, 요약 교환 재동기화다.
  - 중간 속도 사다리 프로필(`rate1e5`)과 지식 지표(가장 모르는 로봇의 지식 비율, 중복 전달 비율, 링크별 바이트)를 추가한다.
  - 평가 조건과 계획에 선택 필드 `share`를 더한다. 기본값이면 기존 조건과 단위 해시가 바뀌지 않는다.
- 바꾸지 않는 것: 다른 세대, 학습기 코어, 봉투 `sim2d`의 봉인 소스, 기본 동작.
- 결과 재현성에 미치는 영향: 소스 해시가 바뀌므로 이 개정 이후에 학습한 모델의 실행 manifest는 이전 체크포인트와 다르다. 개정 이전 학습 체크포인트(D5)를 새 코드로 평가하면 `ALLOW_MANIFEST_MISMATCH`가 필요하고 탐색용으로만 쓴다. 규칙 기준선의 기본 동작 결과는 비트 단위로 같아야 하며 시험으로 확인한다.

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.6`
- 태그: `Gen.3.6`(검사 통과 뒤)
- 레지스트리 갱신: gen3 `revision`을 Gen.3.6으로
- `docs/governance/VERSIONS.md`에 행 추가
