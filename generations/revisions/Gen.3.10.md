---
revision: Gen.3.10
generation: gen3
status: approved
reason: S6 제안 팔 P6(출처 인지 중계)과 절제 팔 P6s(단순형), 기제 확인 변형 P6a와 P6r을 위해 hybrid_rah에 중계 범위 옵션 relay_scope와 scope_relay_first를 더하고, 출처를 싣는 COM3 메타 태그 7을 등록한다
approved_by: 의장(연구 책임자(사용자) 2026-12-21 지시 "권장안대로 진행해줘"에 따른 승인. S6 방향 A 분할 인식 중계, 조건과 기준선별 주장 범위, 세밀형 제안과 단순형 절제, 조정 표본 지도 6장 x 시드 4개). 설계 초안 v0.1 독립 감사 PASS with fixes(2026-12-21) 반영 뒤 구현
approved_on: 2026-12-21
files:
  - sim2d_gen3/share.py
  - sim2d_gen3/transport.py
  - sim2d_gen3/share_baselines/common.py
  - sim2d_gen3/share_baselines/arm.py
  - scripts/gen3/regress_gen310.py
  - tests/gen3/**
  - docs/research/**
  - docs/governance/VERSIONS.md
---

# Gen.3.10 개정 선언

승인 근거: 2026-12-21 연구 책임자가 S6 방향 초안(`docs/research/proposal/20261221_s6_direction_draft.md` 4절)의 권장안 네 가지를 정했다. 구현 범위와 계약은 S6 설계 초안 `docs/research/proposal/20261221_s6_design_draft.md`(v0.2, 2절 정의, 4절 구현과 회귀)를 따른다.

감사 순서: 이 선언은 설계 초안 v0.1과 함께 먼저 썼고, 독립 감사(`docs/research/audit/20261221_s6_design_audit/audit_report.md`)는 그 뒤에 받았다. 판정은 PASS with fixes(BLOCKER 0, MAJOR 10, MINOR 11, NOTE 6)다. 감사가 지적한 코드 항목(P6s의 정보 경계 M4, 태그 7 전송 M5, 스키마 누수와 교차 검사 m3, 회귀 범위 m8, 순서 변형 M1, 기제 제거 변형 M9)은 이 개정의 구현에 반영했고, 설계 초안 v0.2의 9절이 항목별 대응을 적는다(감사 m4).

코드 커밋 시점: 아래 실행 코드는 S5 동결 해시 범위 안이다. S5는 무익 검사 FAIL-FUTILE(커밋 `3e28faa`)로 평가 없이 끝났으므로 동결 해시가 지킬 평가가 없다. S5 탐색 진단은 WSL 작업 트리 `~/work/maslam_s5n`(커밋 `3e28faa`)에서 돌고, 이 개정의 커밋에 영향받지 않는다.

## 변경 내용

- 바꾸는 것:
  - `sim2d_gen3/share.py`: `hybrid_rah`의 옵션 `relay_scope` {`all`, `origin`, `split`, `own`}(기본 `all`)와 `scope_relay_first`(기본 거짓). `origin`(P6)은 규칙이 R을 고른 로봇이 자기 칸을 D 경로로 보내고, 출처가 자기 성분 밖인 칸만 1홉 이웃에게 메타 태그 7을 달아 중계하며, 블록 요약을 성분 구성원에게 보낸다. `own`(P6a)은 같되 성분 안 출처도 중계한다. `split`(P6s)은 규칙이 R을 골라도 자기 성분의 구성원 수가 팀 규모이면 그 마이크로스텝을 D로 보낸다. `scope_relay_first`(P6r)는 `origin`, `own`에서 중계를 D보다 먼저 보낸다. 지식 로그와 같은 길이의 출처 목록, 성분 안 출처 위치의 보관과 되돌림, 범위 송신의 관문 이월 나눔(`scope_gate`)을 둔다. 새 기록 키(`gen2.share.scope`)는 기본값에서 만들지 않는다. S5 새 기준선(KF, KT, IK)의 옵션 스키마는 새 키를 빼서 Gen.3.9와 같다.
  - `sim2d_gen3/transport.py`: `COM3_META_LAYOUT`에 태그 7(가변 배치 [구간 수 u8, 구간마다 (출처 u8, 칸 수 u16)]), 전용 함수 `pack_origin_runs`와 `origin_runs`, 해독 검사(구간 칸 수의 합과 본문 칸 수, 출처와 그래프 노드 수). 태그 7은 compact 표현에서만 부호화한다.
  - `sim2d_gen3/share_baselines/common.py`: `META_TAGS`에 `origin_runs`(7, 가변). 두 표는 시험이 대조한다.
  - `sim2d_gen3/share_baselines/arm.py`: 출처 메타를 쓰는 범위(`origin`, `own`)는 compact 인코딩만 받는다. 선언 표현은 "compact"(표현 태그 0)로 바뀌지 않는다.
  - `scripts/gen3/regress_gen310.py`(새): S5 새 기준선 묶음 회귀 도구(설계 초안 4.2절).
- 바꾸지 않는 것: 기존 메타 태그 1~6의 배치, compact 부호화, 다른 지도 공유 방법의 정책 코드, `run_benchmark.py`, `eval_suite.py`, `env.py`(3세대와 루트), 봉인 공유 라이브러리 `sim2d`, 다른 세대, 역할 노트북 01~05.
- 결과 재현성에 미치는 영향: `relay_scope`가 기본값이면 모든 기존 정책(KF, KT, IK, IK-B 포함)의 결과가 S5 무익 검사 커밋 `3e28faa`와 비트 단위로 같아야 한다. 행의 키 집합도 같다. 소스 해시와 팔 소스 해시는 바뀌므로 S6 행은 S5 행과 짝 비교하지 않는다.

## 구현에서 정한 해석(구현 감사 대상)

1. 출처 걸러내기의 검사 순서: 새 로그 위치를 대기 목록에 넣고, 출처 걸러내기를 먼저 한 뒤 `has` 중복 제거와 삼각 억제를 한다. 미결 메시지에 실린 위치는 옮기지 않는다.
2. 성분 안 출처 위치는 지우지 않고 쌍별 출처별로 보관한다. 출처가 성분을 떠나면 그 출처의 보관분을 로그 순서로 대기 목록에 되돌린다.
3. 출처는 처음 받은 사본이 담은 출처다. 같은 칸이 본문에 두 번 있으면 첫 칸의 출처를 쓴다. 메타가 없는 지도 메시지의 출처는 `message.origin`이다.
4. 출처 메타를 정하지 못하거나 해독하지 못한 칸은 직전 송신자를 출처로 두고 `origin_unknown`, `origin_decode_errors`로 센다.
5. 요약 대상은 이 마이크로스텝의 송신 방식으로 정한다. 출처 인지 송신('O')과 P6s의 D 송신은 구성원에게 보낸다.
6. 출처 인지 중계가 예산을 넘으면 남길 자기 칸이 없으므로 그 쌍의 송신을 이월한다.
7. `scope_direct_robot_s`는 P6s에서 팀 전체가 한 성분이라 D로 보낸 로봇초, P6·P6a·P6r에서 중계할 대기 위치가 없던 로봇초다.

## 레지스트리

레지스트리의 gen3 `revision`은 이번에도 올리지 않는다(Gen.3.8, Gen.3.9 선언의 "레지스트리" 절과 같은 사정).

## 검사 기록

- 2026-12-21 `tests/gen3/test_share_relay_scope.py` 21개 통과(env_2dsimul, Windows).
- 2026-12-21 `tests/gen3/test_transport_com3_decode.py`, `tests/gen3/test_share_hybrid.py` 68개 통과(구현 중간 점검).
- 2026-12-21 전체 `tests/gen3`(`test_role_notebooks.py`, `test_nbtools_simcache.py` 제외, 커밋하지 않는 노트북 정리 작업의 시험): 1060개 통과, 4개 건너뜀, 1개 실패 뒤 `-x`로 멈춤. 실패한 `test_s3_decide.py::test_s3_tune_rows_follow_the_tuning_freeze`는 이 개정 전 커밋 `3e28faa`의 깨끗한 WSL 작업 트리에서도 같은 이유로 실패한다. 고정 행 파일 `tests/gen3/fixtures/s3_real_rows.jsonl`(커밋 `245de1a`, 12-04)이 기록한 하네스 해시(`8327dce0…`)가 Gen.3.9 커밋 `f642a17`(12-15)에서 바뀐 `scripts/gen3/eval_suite.py`의 지금 해시(`cb3d9db2…`)와 달라서 "run record (env) differs"가 난다. 이 개정과 무관한 기존 실패이며, 고정 행 재생성은 이 개정 범위 밖이다. 이 시험만 빼고 다시 돌린 결과는 아래에 적는다.
- 2026-12-21 같은 범위에서 위 기존 실패만 빼고 다시 돌렸다: 1638개 통과, 4개 건너뜀, 1개 실패. 실패한 `test_share_hybrid_gen38.py::test_budget_gate_order`는 이 개정의 결함이었다. 중계 경로가 메타가 없을 때도 `_connection_gate`에 다섯 번째 인자(`meta=None`)를 넘겨, 네 인자로 바꿔 끼운 시험 함수가 `TypeError`를 냈다. 메타가 있을 때만 그 인자를 넘기도록 고쳤다(`_over_budget`도 같다). 기본 경로의 호출 인자는 이제 개정 전과 같다.
- 2026-12-21 수정 뒤 관련 시험 파일 6개(`test_share_hybrid_gen38.py`, `test_share_relay_scope.py`, `test_s5_iknap.py`, `test_share_hybrid.py`, `test_s5_kang.py`, `test_transport_com3_decode.py`) 166개 통과. 나머지 시험은 직전 전체 실행에서 통과했고 이 수정이 닿지 않는다.
- 2026-12-22 00:13 S5 새 기준선 묶음(`regress_gen310.py`, KF14, KT00, IK04, IK-B, 기준 `3e28faa` 72 대 새 코드 `aa19afe` 72): 72쌍 비교, 불일치 0, PASS(WSL 작업 트리 `~/work/maslam_s5n`, 출력 `~/maslam_out/gen310_regress_20261221/s5base/`).
- 2026-12-22 01:59 S5 회귀 600(`regress_gen39.py --shadow-base`, 기준 `3e28faa` 300 대 새 코드 `aa19afe` 300): 묶음 7개(C10 102, H37_off 42, H37_shadow 42, HB_HR_HD 54, baselines_r4 24, P5_path 18, P5L_path 18) 모두 불일치 0, B 잘라낸 송신 합 P5 49,128과 P5L 59,808이 양쪽 같다. PASS. 기준 쪽은 12-21 22:43, 새 쪽은 12-22 01:59에 끝났다(출력 `~/maslam_out/gen310_regress_20261221/`).
- 따라서 `relay_scope` 기본값의 모든 기존 정책은 `3e28faa`와 비트 단위로 같다(위 두 회귀, 합 372쌍).
- 설계 파일럿 결과와 점검 (a)~(c)는 설계 초안 `docs/research/proposal/20261221_s6_design_draft.md` 5.1절에 있다(출처 메타 해독 오류 0, 동일성 점검 통과).

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.10`
- 태그: 구현 감사 PASS 뒤 연구 책임자 확인을 받아 붙인다
- `docs/governance/VERSIONS.md`에 행 추가
