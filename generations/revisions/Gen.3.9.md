---
revision: Gen.3.9
generation: gen3
status: approved
reason: S5 평가를 위해 최신 지도 공유 기준선 세 종(KF HSBR형 실패 폴백, KT Kang 전환 규칙, IK 분산 배낭과 절제 변형 IK-B)과 1세대의 로봇 고장(구동부 파손, 셧다운)을 정해진 일정으로 재현하는 고장 조건 F1을 추가하고, S5 조정, 평가 대기열, 판정, 회귀 도구를 더한다
approved_by: 의장(연구 책임자(사용자) 2026-12-15 지시 "1번과 2번 모두 권고대로 진행해줘"에 따른 승인, 2번은 B 모듈 중심 S5 설계와 최신 기준선, 1세대 고장 조건, 새 시드)
approved_on: 2026-12-15
files:
  - sim2d_gen3/share_baselines/kang.py
  - sim2d_gen3/share_baselines/iknap.py
  - sim2d_gen3/share.py
  - sim2d_gen3/experiment/levels.py
  - sim2d_gen3/share_baselines/arm.py
  - sim2d_gen3/rah_modules.py
  - sim2d_gen3/env.py
  - env.py
  - scripts/gen3/eval_suite.py
  - scripts/gen3/benchmark_s5_tune.py
  - scripts/gen3/benchmark_s5_queue.py
  - scripts/gen3/regress_gen39.py
  - scripts/gen3/analysis/g5_decide.py
  - tests/gen3/**
  - docs/research/**
  - docs/governance/VERSIONS.md
---

# Gen.3.9 개정 선언

승인 근거: 2026-12-15 연구 책임자 지시에 따라 의장이 S5 설계를 진행했다. 구현 범위와 계약은 S5 충실 구현 명세 `docs/research/proposal/20261215_s5_baseline_fidelity_spec.md`(v0.4.2, 3절 새 기준선, 4절 F1, 5절 조정, 6절 구현 계약)와 S5 사전등록 `docs/research/proposal/20261215_s5_prereg.md`(v0.2.1, 규칙 커밋 `dc7559a`)를 따른다. 명세는 네 차례 독립 감사를 거쳐 v0.4.2에서 PASS를 받았고, 사전등록은 감사 보고 `docs/research/audit/20261215_s5_prereg_audit/audit_report.md`(FAIL), `audit_report_v02.md`(PASS)를 거쳤다.

코드 커밋 시점: 아래 "바꾸는 것"의 실행 코드는 모두 S4 동결 해시 범위 안이다. 그래서 S4 평가가 시작된 뒤에 커밋한다(명세 6.1절, 8.3절 위험 8). S4 평가는 2026-12-15 19:28에 평가 동결 커밋 `9367e9d`로 시작했고, 그 평가를 돌리는 WSL 작업 트리(`~/work/maslam_s4`)는 이 커밋에 고정되어 있다.

## 변경 내용

- 바꾸는 것:
  - `sim2d_gen3/share_baselines/kang.py`(새): KF(`kang_fallback`)와 KT(`kang_timer`). Kang and Chung 계열의 직접 송신과 중계 전환을 지도 공유 층으로 옮긴 것이다(명세 3.1절~3.3절).
  - `sim2d_gen3/share_baselines/iknap.py`(새): IK(`iknap_dist`)와 IK-B. 수신자별 다중 선택 배낭으로 보낼 지도 묶음을 고른다(명세 3.4절).
  - `sim2d_gen3/share.py`: 훅 여섯 개(`_rule_mode`, `_on_direct_outcome`, `_direct_plan`, `_direct_submitted`, `_direct_candidates`, `_direct_admit`)와 상수 `RULE_MODE`, `BUDGET_STRICT`, 새 정책 이름 등록과 옵션 스키마 분기. 기본값에서 훅은 아무 상태도 바꾸지 않는다(명세 6.2절 3항). 새 이름은 `PROPOSAL_SHARE_POLICIES`(하이브리드 계열)에 들고, 클래스는 처음 쓸 때 읽는다(새 모듈이 `share.py`를 임포트하므로).
  - `sim2d_gen3/experiment/levels.py`(명세 6.1절 표에 없던 추가): `check_share_protocol`의 하이브리드 조건(종단 확인 규약, compact 인코딩)을 `hybrid_rah` 하나에서 `PROPOSAL_SHARE_POLICIES` 전체로 넓힌다. 새 정책도 실행 중 `enqueue` 거부보다 앞서 계획 단계에서 막기 위해서다. 기존 정책의 판정은 그대로다.
  - `sim2d_gen3/share_baselines/arm.py`: `ARM_SOURCE_FILES`에 새 모듈 둘. 팔 소스 해시가 명시 목록만 해시하므로 이 항목이 없으면 새 정책 코드가 팔 식별에서 빠진다.
  - `sim2d_gen3/rah_modules.py`: `ByteBudget.remaining(i)`(IK-B가 로봇별 남은 예산을 읽는 읽기 전용 함수).
  - `sim2d_gen3/env.py`: `EPISODE_OVERRIDE_KEYS`에 `fault_schedule`, 별도 저장 칸, `fault_schedule` 없는 `reset`의 복원.
  - `env.py`(루트, 봉인 공유): `set_fault_config`. 3세대 환경이 에피소드마다 고장 설정과 주입기를 바꿔 끼우려면 생성자와 같은 규칙으로 주입기를 다시 만드는 함수가 필요하다. 덧붙이기만 한 메서드이고 기존 코드 어디서도 부르지 않으므로 1세대와 2세대의 동작은 바뀌지 않는다. 규정(`docs/governance/COMMIT_POLICY.md` 3절)에 따라 별도 커밋 `78b1ab5`(범위 `shared`)로 넣었다.
  - `scripts/gen3/eval_suite.py`: `--faults`, `reset_options`, 고장 사건 수집, 조건 해시와 manifest 이름, 고장 뒤 점검 시점 `s_f + 10`(명세 4.3절, 4.4절).
  - S5 도구(동결 해시 밖): 조정 선택(`benchmark_s5_tune.py`)과 동결 계획 JSON(`docs/research/proposal/20261215_s5_plan_tuning.json`), 평가 대기열(`benchmark_s5_queue.py`, 봉인 분할과 사용한 시드 거부, 60시간 자동 축소), G5와 G5F 판정(`analysis/g5_decide.py`), 회귀(`regress_gen39.py`), 시험.
- 바꾸지 않는 것: `scripts/gen3/tune_select.py`와 S2 동결 계획 `docs/research/proposal/20261201_s2_plan_tuning.json`(명세 8.1절 6항), `transport.py`, `run_benchmark.py`, 기존 지도 공유 방법의 정책 코드, 다른 세대, 봉인 공유 라이브러리 `sim2d`, 학습기 코어, 역할 노트북 01~05.
- 결과 재현성에 미치는 영향: 기존 정책(`all_pairs`, Relay 계열, MB, MO, DC, SH, `hybrid_rah`의 모든 옵션 조합)과 고장 없는 조건 F0에서 결과는 S4 평가 동결 커밋 `9367e9d`와 비트 단위로 같아야 한다(명세 6.2절, 6.3절 회귀 600 에피소드). 행의 키 집합도 같고, F1 키는 F1일 때만 생긴다. 소스 해시와 팔 소스 해시는 바뀌므로 S5 행은 S4 행과 짝 비교하지 않는다. S5는 새 시드로 모든 팔을 새로 돈다.

## 구현에서 정한 해석(구현 감사 대상)

명세가 값을 못 박지 않았거나 구현에서 처음 드러난 자리다. 구현 감사가 명세와 맞는지 본다.

- IK-B 결합: `iknap_dist`는 `mod_budget=on`과 `ik_cap=budget`을 함께만 받는다(한쪽만 주면 옵션 오류). 명세에 없던 검사다.
- IK: 용량 계수 `c`의 상한 1.0, 풀이 시간 기록 `solve_log`(파일럿 (b)용). 동적 계획의 용량 단위 상한은 첫 판의 상수 4096을 옵션 `ik_dp_max_units`(4096 또는 1024, 기본 4096)로 바꿔, 파일럿 (b)가 1024를 골라도 코드를 고치지 않는다(구현 감사 n1).
- KT: 미전달 칸 U_i는 `can_send_map`이 참인 모든 구성원(성분 안과 밖)의 미전달 칸 합집합이다(명세 3.3절 KT3, `kang.py`의 `_undelivered`). 2026-12-15 첫 판의 "같은 성분 구성원 전체"는 코드와 다른 서술이었다(구현 감사 m10). `kt_alt_phases`는 진입 구간과 경계 구간을 센 값이다. 옵션 `retry_s`를 받는다.
- KF와 KT의 실패 판정: 실제 흐름에서 실패는 정산의 `stall` 결과로 나타난다(추정, 구현 감사 m11에 따라 실제 `stall` 정산으로 R에 드는 시험을 더한다).
- 고장 일정만 준 덮어쓰기(구현 감사 m9): `reset(options={"gen2": {"fault_schedule": ...}})`처럼 세 키(`link_profile`, `protocol`, `map_drop_prob`) 없이 고장 일정만 주면 세 키 쪽은 덮어쓰기 없는 `reset`과 같이 처리되어, 앞선 세 키 덮어쓰기가 있었다면 생성자 값으로 돌아간다. 명세 4.3절 문장("남은 사전이 비면 세 키와 저장 튜플을 건드리지 않는다")과 다르지만 결과 값은 4.5절 시험이 요구하는 생성자 값과 같고, 평가 경로(`eval_suite.py`)는 세 키 덮어쓰기를 쓰지 않으므로 측정값에 영향이 없다.
- 새 기준선의 C3 공통값(구현 감사 M1): 첫 판의 조정 계획 JSON에 KF, KT, IK, IK-B의 `window` 3, `stall_floor_s` 10.0, `stall_kappa` 2.0이 빠져 하이브리드 기본값(5.0, 4.0)으로 돌 뻔했다. 명세 2.2절 C3대로 계획에 넣는다(조정 실행 전).
- 회귀 도구: S5 사전등록의 `base_commit`이 아직 빈칸이라 `regress_gen39.py`는 기준 커밋을 `--ref-commit`으로 받는다. 기준 커밋은 S4 평가 동결 커밋 `9367e9d`다. P5 경로는 H37 설정에 `mod_budget=on`, `budget_beta=1.15`, `budget_burst_bytes=1000`을 더하고, P5와 L 경로는 여기에 `mod_loss=on`을 더한다. 목표 세 조건은 F1을 쓰는 rate1e4, loss30, sub_ghz_lowrate다. `trimmed_sends`는 요약의 `modules.B`에서 읽는다. 기준 커밋 `9367e9d`가 `shadow`를 지원하므로 회귀는 `--shadow-base`로 양쪽 300, 합계 600 에피소드다(구현 감사 m6, S5 사전등록 개정 이력 v0.2.2).
- S4 도구 시험 6건(`tests/gen3/test_benchmark_s4.py`)은 S4 평가 동결 커밋이 실제 사전등록의 선택 칸을 채운 뒤부터 실패했다. S5와 무관한 시험 고정 문제이며 별도 커밋 `2227022`에서 시험의 메모리 사본만 고쳤다. 아래 "검사 기록"의 "기존 시험은 바꾸지 않는다"에서 이 한 파일만 예외다(구현 감사 n6).
- 동결 기록 쓰기: 실행기 `benchmark_s5_queue.py`는 `phase`와 `phase2_freeze` 말고는 사전등록의 가린 칸 11개(`f1.s_f_rule`의 두 칸, `f1.schedule_table`의 두 칸, `arms`의 포함과 설정 여섯 칸, `downscale.result`)만 쓰고 그 밖의 차이는 거부한다. 조정 동결 때 고장 시점과 일정표(평가 지도 30장 x 시드 5)를, 평가 동결 때 DC와 SH의 포함 여부, 문헌 기준선 설정, 축소 결과를 쓴다. 조건별 `s_f`를 쓰면 일정표의 단계 열은 null이고 `f1.s_f_rule.s_f`에는 파일럿 (c)의 합친 값이 기록으로 남는다(S5 사전등록 개정 이력 v0.2.3 (5)).
- 중단 판정(재감사 R-M1): 판정 도구는 `phase2_freeze.regress.state`, `selected.status`, `futility_status`에서 중단 코드를 읽고, 그 시점까지 있어야 하는 기록만 확인하며, 비교 집합은 S4 조정 기록에서 정한다. 회귀 요약은 0단계에서 `benchmark_s5_queue.py regress --write`로 적고, 조정 동결은 그 기록이 600 에피소드 그림자 기준 PASS일 때만 한다(R-m1). 파일럿 보고는 0단계에서만 쓴다(R-m2). 동결 일정표와 다른 고장 일정 행은 FAIL-DATA다(R-m3). 근거는 S5 사전등록 개정 이력 v0.2.3이다.
- 조정 계획 해시 상수: 파일럿 (b)가 단위 상한 1024나 주기 대안을 고르면 조정 계획 JSON을 다시 쓰고 `benchmark_s5_tune.py`의 `PLAN_SHA256`도 함께 바꾼다. 정책 코드는 바뀌지 않는다(재감사 N2).

## 레지스트리

레지스트리의 gen3 `revision`은 이번에도 올리지 않는다(Gen.3.7 유지). Gen.3.8 선언의 "레지스트리" 절과 같은 사정이다. 올리면 역할 노트북 00~05의 Generation 3 절 머리글을 다시 조립해야 하고 사용자가 고친 노트북의 출력이 지워진다. S4와 S5 판정 보고를 노트북에 반영할 때 재조립과 함께 올린다.

## 검사 기록

- 회귀 동결: `scripts/gen3/regress_gen39.py`로 기준 코드(`9367e9d`)와 새 코드를 대조한다. 표본은 명세 6.3절이다(S4 6.1절 표본 전체, P5 경로 18, P5와 L 경로 18). 결과와 P5 경로의 `trimmed_sends` 합은 VERSIONS.md 행과 S5 사전등록 12절에 적는다.
- 시험: 새 시험 94개(정책 61, F1과 도구 33)와 `tests/gen3` 전체. 기존 시험은 바꾸지 않고 통과해야 한다(명세 6.2절 4항).
- 감사: 구현 독립 감사 보고는 `docs/research/audit/` 아래에 둔다. 첫 감사(2026-12-15, 대상 `9367e9d..85eae67`)는 FAIL이었다(BLOCKER 0, MAJOR 3, MINOR 11, NOTE 8, 보고 `docs/research/audit/20261215_s5_impl_audit/audit_report.md`). 기본 동작 계약은 기준 사본 대조로 확인되었다. MAJOR 세 건(새 기준선의 C3 공통값 누락, 무익 검사 (ii)의 정규화 해석, 기본 비교 집합의 첫 줄과 일반 문장 허용)과 실행 단계 부재(m5)를 고쳤다(`cd1813d`). 재감사(2026-12-16, 대상 `cd1813d`)는 첫 감사 지적 20건이 해결되었다고 확인했지만 새 MAJOR 한 건(조정 중단 판정의 첫 줄) 때문에 FAIL이었다(MAJOR 1, MINOR 3, NOTE 9, 보고 `docs/research/audit/20261216_s5_impl_reaudit/audit_report.md`). 이를 고친 뒤 같은 감사자에게 재확인을 받는다.
- 파일럿 (b) 측정 수정(2026-12-16): 첫 실행의 보고가 FAIL-DATA(단위당 행 2개, 측정한 정책 기록 6개)로 멈췄다. 측정 훅이 `Gen3Env` 생성자가 만든 정책까지 센 것이 원인이다. `6e7bb2e`에서 `reset` 직후의 정책만 에피소드마다 기록하고 보고 도구에 풀이 수 대조를 더했으며, 독립 검토의 요청으로 KF00 행 모양 시험을 `3a696db`에 더했다. 규칙 문장과 판정 문턱은 바뀌지 않았다. 원인 진단 때 보고 도구 밖에서 읽은 값과 재실행 경로는 S5 사전등록 14절 "기록(파일럿 (b) 측정 수정)" 행에 적었다.

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.9`
- 태그: 구현 감사 PASS 뒤 연구 책임자 확인을 받아 붙인다
- `docs/governance/VERSIONS.md`에 행 추가
