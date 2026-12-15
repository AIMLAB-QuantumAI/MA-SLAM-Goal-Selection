판정: FAIL (BLOCKER 0, MAJOR 3, MINOR 11, NOTE 8)

# S5 구현 독립 감사 보고 (Gen.3.9)

- 감사일: 2026-12-15
- 저장소: `projects/MA-SLAM-Goal-Selection`, 브랜치 `2d-simul-project`
- 감사 방식: 읽기 전용이다. 결과 행(`*.jsonl`), `outputs/`, `maslam_out`, 봉인 분할(test_id, test_family, test_external, test_arena)은 열지 않았다. 상태를 바꾸는 git 명령은 쓰지 않았다. 기준 커밋 대조는 `git archive 9367e9d`로 뽑은 사본을 세션 임시 폴더에 풀어서 했다.
- 표기: [미확인]은 확인하지 못한 항목이다. [추정]은 코드에서 끌어낸 추론이다. 판정 도구(영역 4의 g5)와 조정, 대기열, 회귀 도구(영역 4의 나머지)는 하위 감사 두 건을 함께 돌렸다. 하위 감사가 낸 MAJOR와 BLOCKER 주장은 모두 본 감사가 해당 줄을 직접 읽어 다시 확인했다. 확인하지 못한 하위 감사 주장은 이 보고에 넣지 않았다.

## 대상 커밋

`git diff 9367e9d 85eae67`, 커밋 다섯 개다.

| 커밋 | 내용 |
|---|---|
| 2227022 | test(gen38): S4 도구 시험을 선택 전 상태로 유지 |
| 466a323 | docs(governance): Gen.3.9 선언 |
| 78b1ab5 | feat(shared): 루트 환경에 `set_fault_config` 추가 |
| f642a17 | feat(gen39): S5 기준선 KF, KT, IK와 F1 고장 경로 |
| 85eae67 | docs(governance): 봉인 `env.py` 변경 사유 |

기준 `9367e9d`는 S4 평가 동결 커밋이다. 변경 파일은 25개다(새 파일 15, 수정 10).

## 읽은 파일

- 구현
  - `sim2d_gen3/share.py`(변경분 전체와 훅 주변)
  - `sim2d_gen3/share_baselines/kang.py`(전체)
  - `sim2d_gen3/share_baselines/iknap.py`(전체)
  - `sim2d_gen3/rah_modules.py`, `sim2d_gen3/share_baselines/arm.py`, `sim2d_gen3/experiment/levels.py`(변경분)
  - `sim2d_gen3/env.py`(덮어쓰기, 시점 기록 부분)
  - 루트 `env.py`(`set_fault_config`, `reset`, `step`, 고장 주입 부분)
  - `sim2d/faults.py`(설정, 일정, 상한 우회 부분)
  - `sim2d/comm.py:409`, `sim2d_gen3/transport.py:629`(훅 인자 식의 부수효과 확인용)
  - `scripts/gen3/eval_suite.py`(변경분 전체)
- 도구
  - `scripts/gen3/benchmark_s5_tune.py`, `docs/research/proposal/20261215_s5_plan_tuning.json`
  - `scripts/gen3/benchmark_s5_queue.py`
  - `scripts/gen3/analysis/g5_decide.py`(148~609행, 나머지는 하위 감사)
  - `scripts/gen3/regress_gen39.py`(관련 부분, 전체는 하위 감사)
  - `scripts/gen3/benchmark_s4_tune.py:163-213, 285-302`
- 시험
  - `tests/gen3/test_s5_common_hooks.py`(전체), `tests/gen3/test_s5_f1.py`(전체)
  - `tests/gen3/test_s5_kang.py`, `tests/gen3/test_s5_iknap.py`, `tests/gen3/test_s5_judge.py`(관련 시험 본문)
  - `tests/gen3/test_benchmark_s4.py`(변경분)
  - `test_s5_tune.py`, `test_s5_queue.py`, `test_s5_regress.py`는 하위 감사가 읽었다.
- 기준 문서
  - `docs/research/proposal/20261215_s5_baseline_fidelity_spec.md` v0.4.2(2~6절)
  - `docs/research/proposal/20261215_s5_prereg.md`, `.json` v0.2.1
  - `docs/research/proposal/20261207_gen38_prereg.json:527-541`(S4 `arms.proposal_common`)
  - `docs/research/proposal/20261202_s3_prereg.md:123`(S3 5.5절 점수)
  - `generations/revisions/Gen.3.9.md`
  - 이전 감사 보고 `docs/research/audit/20261215_s5_fidelity_audit/`, `20261215_s5_prereg_audit/`

## 발견 사항

| ID | 등급 | 주장(한 줄) | 근거 위치 | 기준 | 수정 제안 |
|---|---|---|---|---|---|
| M1 | MAJOR | 새 기준선 KF, KT, IK(와 IK-B)가 C3의 공통값 `stall_floor_s` 10.0, `stall_kappa` 2.0이 아니라 하이브리드 기본값 5.0, 4.0으로 돈다 | `20261215_s5_plan_tuning.json:98, 292-294, 470`(`fixed_options`에 stall 값 없음), `benchmark_s5_tune.py:358-367`, `share.py:759-760`, 실측 `make_policy` 결과 네 정책 모두 5.0, 4.0 | 명세 2.2절 C3, 사전등록 JSON 219행, S4 사전등록 JSON 535-539행 | 세 방법의 `fixed_options`(IK-B 파생 포함)에 `window` 3, `stall_floor_s` 10.0, `stall_kappa` 2.0을 적는다. `PLAN_SHA256`(`benchmark_s5_tune.py:46`)을 다시 계산하고 `check_plan`에 C3 검사와 시험을 더한다 |
| M2 | MAJOR | 무익 검사 (ii)의 z를 조건 평균으로 정규화한다. 사전등록은 "같은 에피소드의 CUR D95로 나눈 D95"라고 적었고 두 해석은 FAIL-FUTILE 결과가 갈릴 수 있다 | `g5_decide.py:469-470, 488-492`, `benchmark_s4_tune.py:294-302` | 사전등록 8.7절(md 195행), JSON 886행 `rule_ii_baseline_gap.statistic` | 연구 책임자가 해석을 정하고 개정 이력에 남긴다. 그 해석대로 구현하고, 지도마다 CUR이 다른 시험을 더한다 |
| M3 | MAJOR | 기본 비교 집합(DC, SH 없음)으로 `decide`를 부르면 첫 줄에 제외 문구가 없고 `general_statement_allowed`가 참이다. 시험이 이 동작을 정답으로 고정했다 | `g5_decide.py:305-325, 349-354, 446-448`, `test_s5_judge.py:20, 89-90, 415` | 사전등록 8.6절(md 169-175행), JSON `g5.first_line_examples` | 제외 집합을 {DC, SH}에서 S를 뺀 값으로 도구가 직접 정하고 S와 겹치면 거부한다. 시험 415행을 고친다 |
| m1 | MINOR | 동결 대조의 규칙 커밋을 검사 대상 JSON의 가린 칸(`phase2_freeze.rules_commit.commit`)에서 읽는다. 가린 칸이라 포인터를 바꿔도 해시가 같다 | `g5_decide.py:564-583, 587-592`, JSON `freeze_mask.masked_paths`에 `phase2_freeze` 포함 | 사전등록 11절(md 262행), 12절(md 283행) | 규칙 커밋 `dc7559a75dcef7e2e8c8439be66ac5f0262f7835`를 상수로 두고 JSON의 값이 다르면 FAIL-FREEZE. `--reference-file`도 이 커밋과 대조하거나 없앤다 |
| m2 | MINOR | G5F의 `statements`가 C3 자격(검열 0.25 이하)과 G5F PASS 여부를 거르지 않는다 | `g5_decide.py:263-266, 284-290` | 사전등록 8.5절(md 163-164행) | `c3_statements`를 자격과 PASS로 걸러 따로 낸다 |
| m3 | MINOR | 판정 입력 검증이 비어 있다. `present_keys`가 빠진 키를 덮고 `pre_codes`가 없으면 코드 없이 칸 0개로 PASS가 난다. 무익 검사 입력은 키 검사 없이 `KeyError`로 끝난다. 정책 `("R1",)` 하나도 받는다 | `g5_decide.py:418-436`(관문 차단에 코드 없음), `473-498`(477행과 494행의 키 순회 기준이 다름), `152-157, 367` | 사전등록 8.6절(md 185행 FAIL-DATA), 9절(md 234행, 축소는 R1+AB 하나로만) | 차단되면 FAIL-DATA를 붙인다. 무익 검사 입력의 84키와 `included`를 검사한다. 정책 집합을 두 경우로 제한한다 |
| m4 | MINOR | F1 행 검사가 행의 `fault_spec.s_f`를 사전등록에 동결할 `s_f` 값과 대조하지 않고, 로봇 번호 상한(N 미만)을 보지 않으며, `carried`를 판정 행에 남기지 않아 8.9절의 `carried` 비율 보고를 만들 수 없다 | `g5_decide.py:175-201` | 명세 4.2절, 사전등록 4절, 8.5절(md 162행), 8.9절 | 조건별 동결 `s_f`와 일정 표를 대조하고, `carried`를 판정 행 키에 더한다 |
| m5 | MINOR | 실행 단계가 없다. 조정 실행기가 없어 `candidate_condition`은 어디서도 쓰이지 않는다. 대기열은 계획만 내고, 판정 도구에는 원 행 적재가 없다. 사전등록이 도구에 맡긴 검사(평가 지도 id와 해시 대조, 봉인 분할과 평가 계획 해시의 FAIL-FREEZE, F1 세 조건에만 `--faults f1`과 결정 25 + `s_f` + 10 시점 기록)를 확인할 코드가 아직 없다 | `benchmark_s5_tune.py:340-370`(호출처 없음), `benchmark_s5_queue.py:236-248`(247행 "the run command is not part of this tool yet", 시드 검사는 `--check-seeds` 선택), `g5_decide.py` 머리 설명 11-12행 | 사전등록 JSON 527행, 사전등록 8.6절(md 181행), 8.8절, 명세 4.4절 | 실행기와 원 행 적재를 만들고 동결 전에 이 부분만 다시 감사한다. 시드 검사는 실행 경로에서 기본으로 켠다 |
| m6 | MINOR | 회귀 표본의 기본이 558이다. 기준 `9367e9d`는 `shadow`를 지원하므로 명세대로면 양쪽을 맞춘 600이다. 기준 커밋 대조는 접두사 비교라 짧은 해시도 통과한다 | `regress_gen39.py:45-46, 118-130, 322, 412`, Gen.3.9 47행과 66행(558과 600 중 고르지 않음). 기준 사본에서 `mod_budget="shadow"` 설정이 실행됨(영역 1) | 명세 6.3절(662행), 사전등록 JSON 750행 | Gen.3.9에 600을 적고 `--shadow-base`로 돌리거나 기본으로 켠다. 커밋은 전체 해시로 대조한다 |
| m7 | MINOR | `s_f` 반올림이 파이썬 `round`(정확히 .5이면 짝수 쪽)다. 사전등록 md는 "반올림"이라 적었고 .5에서 값이 1 다르다 | `benchmark_s5_tune.py:554-578` | 명세 4.2절(454-455행), 사전등록 md 70행, JSON 240-241행 | 파일럿 (c) 전에 규약을 정해 개정 이력에 적고, 두 규약이 갈리는 값으로 시험한다 |
| m8 | MINOR | 파일럿 보고표의 원 행 SHA-256이 (d)에는 없고 (c)에서는 선택 인자다 | `benchmark_s5_tune.py:581-604` | 사전등록 md 74행("보고표에는 원 행 파일의 SHA-256을 함께 적는다") | 두 보고 모두 `rows_sha256`을 필수로 받는다 |
| m9 | MINOR | `fault_schedule`만 준 덮어쓰기가 기존 경로를 `None`으로 불러, 앞선 세 키 덮어쓰기를 되돌리고 저장 튜플을 비운다. 명세 문장은 "남은 사전이 비면 세 키와 저장 튜플을 건드리지 않는다"이다. Gen.3.9 해석 목록에 없다 | `sim2d_gen3/env.py:425-437, 459-465` | 명세 4.3절(464행), 4.5절 502행 | 결과 값은 4.5절 시험이 요구하는 생성자 값과 같고 평가 경로(`eval_suite.py:792`)는 세 키 덮어쓰기를 쓰지 않으므로 측정값 영향은 없다. Gen.3.9 해석 목록에 적거나 명세 문장을 맞춘다 |
| m10 | MINOR | Gen.3.9의 KT 해석 "미전달 칸 U_i는 같은 성분 구성원 전체의 합집합"이 코드와 다르다. 코드는 `can_send_map`이 참인 모든 구성원(성분 밖 포함)의 합집합이고 이것이 명세와 맞다 | `Gen.3.9.md:55`, `kang.py:179-201` | 명세 3.3절 KT3, 시험 표 299행 | 선언 문장을 코드에 맞춰 고친다 |
| m11 | MINOR | 시험이 약한 자리가 있다. 무익 검사 시험은 CUR이 어디서나 1000이라 M2의 두 해석을 가르지 못한다. C3 stall 값을 보는 시험이 없다. KF와 KT 진입 시험 대부분이 `_on_direct_outcome`에 사건을 직접 넣어, Gen.3.9가 실제 실패 형태라고 적은 `stall` 정산 경로를 끝에서 끝까지 타지 않는다 | `test_s5_judge.py:437-446`, `test_s5_kang.py:65-68, 437`(실제 소진 경로는 164-173행뿐) | 명세 6.4절, Gen.3.9 56행 | 지도마다 CUR이 다른 무익 검사 시험, C3 값 시험, 실제 `stall` 정산으로 R에 드는 KF와 KT 시험을 더한다 |
| n1 | NOTE | `DP_MAX_UNITS` 4096이 상수라 파일럿 (b)가 1024를 고르면 코드를 고쳐야 한다 | `iknap.py:34-35, 106-113` | 사전등록 12절(md 278행) | 상한을 옵션이나 계획 값으로 받는다 |
| n2 | NOTE | KT가 `retry_s`를 받고 계획이 20으로 고정한다. 선언된 해석이다 | `kang.py:164-176`, 계획 JSON 292-294행, Gen.3.9 55행 | 명세 3.3절 KT1 | 없음 |
| n3 | NOTE | 조건별 `s_f` 표를 쓰면 시점 기록 결정이 표의 모든 값 + 10이라, 한 조건의 행에 다른 조건의 `s_f` + 10 기록도 생긴다. 판정은 자기 `s_f` + 10만 읽으므로 영향이 없다 | `eval_suite.py:583-603, 657`, `g5_decide.py:189` | 명세 4.4절, 사전등록 8.5절(md 162행 "세 조건 값의 합집합") | 없음 |
| n4 | NOTE | 계획이 `ik_lookahead`를 고정하지 않아 기본값 8을 쓰고, IK가 명시한 `mod_budget="off"`를 받는다 | `iknap.py` 스키마, 계획 JSON 470행 | 명세 3.4절 | 동결 기록에 기본값을 적는다 |
| n5 | NOTE | `s_f`는 0부터 센 단계 번호이고 D95는 1부터 센 결정 번호라 한 결정 어긋난다. 명세대로다 | 루트 `env.py:785-792`, `sim2d_gen3/env.py:856` | 명세 4.2절, 4.5절 `test_f1_no_stream_shift` | 없음 |
| n6 | NOTE | Gen.3.9 67행은 "기존 시험은 바꾸지 않는다"고 적었지만 `test_benchmark_s4.py`가 바뀌었다. 58행에 사유를 밝혔고 메모리 사본만 고쳤으며 36건이 통과한다 | `tests/gen3/test_benchmark_s4.py:26-28`, `Gen.3.9.md:58, 67` | 명세 6.2절 4항 | 없음 |
| n7 | NOTE | 무익 검사의 경계 비교(`>= 0`, `>= 0.05`)에는 허용 오차가 없고 검열 칸은 1e-12를 둔다. 정확히 경계인 값에서만 차이가 난다 | `g5_decide.py:258, 480, 497` | 사전등록 8.7절 | 규약을 하나로 맞춘다 |
| n8 | NOTE | 동결 해시는 사양 JSON만 덮는다. 사전등록 md와 명세의 규칙 문장 변경은 감지하지 못한다. 사전등록 11절 문장 그대로다 | `g5_decide.py:564-583` | 사전등록 11절(md 262행) | 동결 감사에서 md와 명세의 `git diff dc7559a`를 함께 본다 |

## 영역 1. 기본 동작 불변(명세 6.2절)

확인한 내용은 다음과 같다. 문제는 찾지 못했다.

- 상수 `RULE_MODE`, `BUDGET_STRICT`는 기본 거짓이다(`share.py:862-866`).
- `_update_modes`(`share.py:1027-1075`)의 새 갈래 `elif self.RULE_MODE:`는 `mode_lock` 갈래 뒤, `first` 갈래 앞에 있고, 거짓이면 들어가지 않는다.
- 기본 훅(`share.py:1077-1110`)은 상태를 바꾸지 않는다. `_direct_candidates`는 원래 반복을 그대로 옮긴 것이다.
- 훅 호출 자리의 인자 식에 부수효과가 없다.
  - `_on_direct_outcome`은 `_settle_all`(`share.py:1274-1318`)에서 `direct`가 참일 때만 부른다.
  - `_direct_plan`은 `_send_direct`(`share.py:1475-1566`)의 성분 없음 반환 뒤에서 부른다.
  - `_direct_submitted`의 바이트 인자 `transport._sizes.get(transport._key(message), 0)`에서 `_key`는 순수 함수이고(`sim2d/comm.py:409`) `_sizes`는 일반 사전이다(`transport.py:629`). 읽기만 한다.
- `_over_budget`(`share.py:1191-1198`)의 보호 송신 예외는 `BUDGET_STRICT`가 거짓이면 그대로다. 엄격 갈래(`_defer_map(); break`)는 참일 때만 탄다.
- `levels.check_share_protocol`은 `hybrid_rah`의 판정을 바꾸지 않고 새 이름에 같은 검사를 넓힌다(`levels.py:207-220`). 명세 6.1절 표에는 없지만 Gen.3.9 39행에 선언되어 있다. 팔 소스 해시가 바뀌는 것은 명세 6.1절이 예상한 변화다(`arm.py`).
- `eval_suite` F0 경로는 여전히 `env.reset(seed=int(seed))`를 부르고, `ROW_KEYS`는 그대로이며, F1 키는 `fault_spec`가 있을 때만 붙는다(`eval_suite.py:358-454`). manifest 접미사도 F1에서만 붙는다(838-851행).
- `sim2d_gen3/env.py`에서 덮어쓰기가 `None`이면 기존 경로를 지나고, 고장 저장 칸은 비어 있으므로 아무것도 하지 않는다(425-443행). 루트 `env.py`의 `set_fault_config`(1426-1440행)는 덧붙인 메서드이고 기존 코드에서 부르지 않는다.

기준 커밋과의 독립 대조도 했다.

- `git archive 9367e9d`로 기준 소스를 세션 임시 폴더에 풀었다(저장소 상태는 바뀌지 않는다).
- 시험과 같은 절차로 기준 코드에서 지문을 다시 쟀다.
  - 하이브리드 여섯 설정(두 모드, 창, B 켠 경로 둘, 모듈 L과 G와 `shadow` B와 `tcp_like`)의 지문과 메시지 수가 `test_s5_common_hooks.py:41-48`의 `GOLDEN`과 여섯 개 모두 같다(예: `auto_fast` `357688831d949489`, 636).
  - F0 합성 에피소드의 키 집합, `fault_config_sha256` `74234e98…`, 조건 해시 `f6fc2cb9…`, 시점 기록 없음과 {3}의 요약 해시 `d9511a62…`, `1a3f72ef…`가 `test_s5_f1.py:324-332`의 `GOLDEN_F0`와 같다.
- HEAD에서 같은 시험이 통과한다(영역 5). 따라서 이 표본에서 기본 경로는 기준과 같다.
- 명세 6.3절의 회귀 표본(558 또는 600 에피소드)은 이 감사에서 돌리지 않았다 [미확인]. 표본 크기 문제는 m6에 적었다.

## 영역 2. 기준선 충실도(명세 3절)

KF(`kang.py:45-160`)를 명세 KF1~KF10과 대조했다. 다음이 모두 맞다.

- 계수 범위가 `pair`와 `robot`이다. `retry_s` 간격 이상일 때만 센다(98-107행).
- `pair`에서 마지막으로 센 실패로부터 2 x `retry_s`를 넘으면 사슬이 만료된다(85-97행). 진입 판정이 만료 판정보다 먼저다.
- R은 t_e부터 `phase_s`를 초로 잰다(136-147행).
- R 중 정산은 세지 않는다(148-157행). `done`은 해당 키를 지운다.
- C9의 한 마이크로스텝 지연은 `_update_modes`가 `_settle_all`보다 먼저 도는 기존 순서로 생기고, 시험(`test_kf_time_in_seconds`)이 확인한다.

KT(`kang.py:164-267`)를 KT1~KT8과 대조했다.

- 진입 신호를 KF와 공유한다.
- 진입 `enqueue`에서 U_i가 비면 들어가지 않고 계수와 `failed`를 지운다(`entry_skipped`).
- 위상 경계가 t_e + k `phase_s`다. U_i가 비면 교대를 끝낸다.
- R 위상에서 정산된 실패도 `failed`에 든다.
- U_i는 성분 안과 밖의 구성원을 모두 포함하는 합집합이고 `can_send_map`이 거짓인 구성원은 뺀다(179-201행). 명세 KT3과 맞는다. Gen.3.9의 서술만 다르다(m10).

IK(`iknap.py`)를 IK1~IK16과 대조했다.

- 선택지는 k 묶음 접두다. 비용은 `rah_frame_fit`로 다시 나눈 `encode_compact` 길이다(70-104행). 시험이 실제 제출 바이트와 같음을 확인한다.
- 무게는 16 B 단위로 올림하고 용량은 내림한다. 4096 단위를 넘으면 단위를 키운다(106-113행).
- 모두 들어가는 경우의 단축 판정은 단위로 한다(339행).
- 동점은 (가치, 실제 바이트의 음수)로, 다음은 (j - i - k) mod N 회전으로 정한다.
- 용량은 c x 추정 속도 x MAC 효율 x `period_s` / (8 x 도메인 수)다(265-273행). 시험이 rate1e4 c 0.5의 3125, 1250, 625 B를 확인한다.
- 선택 칸은 주기별 이월에 들고, 제출 때 허용량을 보며, `ik_used`는 실제 제출 바이트를 센다(207-264행).

IK-B도 대조했다.

- 용량이 `ByteBudget.remaining(i)`다(`rah_modules.py`, `iknap.py:265-273`).
- `BUDGET_STRICT`가 참이라 보호 송신 예외와 첫 송신 칸 축소가 꺼진다(192행).
- `mod_budget=on`과 `ik_cap=budget`을 함께만 받는다(168-178행).

공통 규칙 C1~C9 중 C3만 어긋난다(M1). 새 정책의 스키마는 stall 두 값을 받으므로 계획에서 넘기면 되지만 계획과 `candidate_condition` 어디에서도 넘기지 않는다. 그래서 실측한 `make_policy("kang_fallback"|"kang_timer"|"iknap_dist", 4).opt` 값이 모두 `stall_floor_s` 5.0, `stall_kappa` 4.0이다. H37과 P5는 S4 `arms.proposal_common`의 10.0, 2.0으로 돈다(`benchmark_s5_tune.py:349-357`).

stall 타이머는 D 메시지의 실패 판정이다. 따라서 KF와 KT의 진입 신호와 IK의 되감기가 제안 팔과 다른 타이머로 정해진다. Gen.3.9 56행도 실제 흐름의 실패는 `stall` 정산으로 나타난다고 적었다. 영향의 방향은 재지 않았다 [추정: 정책별로 다를 수 있다]. 측정 대상이 명세와 달라지므로 MAJOR로 둔다.

## 영역 3. F1(명세 4절)

다음이 모두 명세와 맞다.

- **일정**
  - `f1_schedule`(`eval_suite.py:511-526`)은 `sha256("s5-f1|v1|{map_id}|{seed}|{N}")` 앞 8바이트 big-endian을 `default_rng`에 넣고 `choice(N, 3, replace=False)`로 고른다.
  - 순서는 구동부 고장 둘, 셧다운 하나이고 모두 `s_f`다.
  - 시험이 규칙 문장 그대로의 독립 계산과 대조한다(`test_s5_f1.py:137-152`). 150개 동결 표는 아직 비어 있어 표 대조 갈래는 돌지 않는다 [미확인, 동결 뒤 확인].
- **전달과 주입**
  - 일정은 `reset(options={"gen2": {"fault_schedule": ...}})`로 넘긴다(`eval_suite.py:792`). `FaultConfig(enabled=True, schedule)` 외 필드는 기본값이다.
  - 일정 주입은 상한을 우회하고(`sim2d/faults.py:405-415`), 확률이 0이면 무작위 주입은 바로 끝난다(427-428행).
  - 고장 난수는 `np_random`을 진행하지 않고 갈라 쓴다(루트 `env.py:723-741`).
  - 시험이 결정 `s_f` - 1까지 F0과 F1이 같고, 고장이 지평 밖이면 끝 난수 상태까지 같음을 확인한다(`test_f1_no_stream_shift`).
- **시점 기록**
  - `plan_faults`가 서로 다른 `s_f`마다 + 10을 시점 기록에 더한다(`eval_suite.py:583-603, 657`).
  - 지나간 시점은 결정 직후 `carried` 거짓으로 적는다(`sim2d_gen3/env.py:856`).
  - 일찍 끝난 에피소드는 요약 때 `carried` 참으로 이어 쓴다(930-935행).
  - 시점 기록을 더해도 위치, 무선 시도 바이트, 환경과 전송 난수 상태, 믿음, 생성 바이트가 같음을 시험이 확인한다(`test_s5_f1.py:422-461`).
- **행과 해시**
  - F1 행만 다섯 키(`FAULT_ROW_KEYS`, 131행)를 더한다.
  - `fault_config_sha256`은 `_digest({"f1": fault_spec})`이고 조건 안에서 상수다(492행).
  - manifest 이름에 `|faults=f1|spec=<12자>`가 붙는다(851행).
- **복원**
  - `fault_schedule`이 없는 모든 `reset`에서 고장 저장 칸을 되돌린다(`sim2d_gen3/env.py:436-443`).
  - 다른 키만 있는 덮어쓰기도 포함된다(`test_f1_restore_when_override_without_fault_schedule`).
  - 세 키 저장 튜플의 처리만 명세 문장과 다르다(m9).

실행기에서 F1을 목표 세 조건에만 켜고 `--checkpoints 25`와 함께 쓰는지는 실행기가 없어 확인하지 못했다 [미확인, m5].

## 영역 4. 도구(사전등록 대조)

- **`g5_decide.py`**
  - 하위 감사가 사전등록 8.1~8.9절과 대조했고, 본 감사가 주요 줄을 다시 읽었다. 다음은 맞다.
    - 우월 칸은 풀링 집합, p ≤ 0.025, 모든 칸 통과이고, 개별 문장은 |S| x 2 Holm이다(232-266행).
    - 무해와 무회귀 칸, 검열 상한 `min(c + 0.02, 0.05)`, FAIL-BCENS는 G5에서만 본다.
    - 지식 칸은 G5에서 `k25`, G5F에서 `kf10`이다.
    - 같은 재표본 행렬 하나를 쓴다(424-426행).
    - C2와 C4는 판정에 들지 않는다.
    - 무익 검사 (i)은 sub_ghz_lowrate의 지도 평균 d_m이 0 이상이면 실패다.
    - CUR 동일성 대조는 84키 D95를 비교한다(452-466행).
    - F1 일정이 팔 사이에서 같은지 대조한다(400-413행).
    - 실패 코드 순서가 JSON과 같고, 가린 해시의 직렬화가 맞다.
  - 하위 감사가 HEAD JSON과 `dc7559a`의 가린 해시가 같음(`35a28d3b…`)을 확인했다. 본 감사는 이 값을 다시 재지 않았다 [미확인].
  - 어긋난 점은 M2, M3, m1~m4이고 원 행 적재가 없는 점은 m5다.
  - M2의 영향은 손으로 계산해 확인했다. 지도 여섯 장의 CUR D95가 40, 60, 80, 100, 200, 400(두 시드 같음)이고 P5 = 0.9 x CUR, X = CUR - 13인 정수 예다.
    - 도구 방식(조건 평균 146.67로 나눔)의 Delta는 (13 - 14.667) / 146.67 = -0.011로 통과한다.
    - 같은 에피소드 방식의 Delta는 -0.1 + 13 x 평균(1/CUR) = +0.055로 FAIL-FUTILE이다.
  - 사전등록 md 194행 (i)과 JSON 886행의 괄호 "S3 5.5절 점수"는 조건 평균 정의(`20261202_s3_prereg.md:123`)를 가리킨다. 따라서 사전등록 자체가 엇갈린다. 도구가 기록 없이 한쪽을 골랐으므로 MAJOR로 둔다.
- **`benchmark_s5_tune.py`와 계획 JSON**
  - 격자, 순서, 개수가 명세 5.1절과 같다. 하위 감사가 덤프 대조했고, 본 감사가 KF00, KF17, KT00, IK00, IK17과 `fixed_options`를 확인했다.
  - 실행 63회, 에피소드 5,292, 전송 후보 T1과 TCP08(rto 1.0, 0.2, 10.0, 100), P5 β 세 값과 `budget_burst_bytes` 1000이 맞다.
  - `PLAN_SHA256`이 LF 정규화 파일과 같다는 결과는 하위 감사의 것이다.
  - 어긋난 점은 M1, m7, m8이다.
- **`benchmark_s5_queue.py`**
  - 봉인 분할과 사용한 시드 거부, T = max(P / 10, H) 추정, 60시간 초과 때 R1+AB로 줄이는 자동 규칙은 하위 감사가 도구 함수로 재현했다. 실행 명령은 없다(m5).
- **`regress_gen39.py`**
  - 묶음(C10 102, H37 off 42, H37 shadow 42, HB HR HD 54, 기준선 24, P5 18, P5 + L 18)과 기준 258, 새 코드 300이 명세 6.3절과 같다.
  - P5 경로 설정은 Gen.3.9 57행과 같다. `trimmed_sends`도 보고한다.
  - 어긋난 점은 m6이다.

## 영역 5. 시험

실행 결과는 다음과 같다. 모두 `env_2dsimul` 파이썬, `-p no:cacheprovider`, `PYTHONDONTWRITEBYTECODE=1`로 돌렸다.

| 파일 | 결과 | 실행자 |
|---|---|---|
| `test_s5_common_hooks.py`, `test_s5_kang.py`, `test_s5_iknap.py`, `test_s5_f1.py` | 74건 통과, 240초 | 본 감사 |
| `test_s5_judge.py` | 13건 통과, 35초 | 하위 감사 |
| `test_s5_tune.py`, `test_s5_queue.py`, `test_s5_regress.py` | 12건 통과, 6초 | 하위 감사 |
| `test_benchmark_s4.py`(변경된 S4 시험, `not bitexact`) | 36건 통과, 27초 | 본 감사 |

명세 3.2, 3.3, 3.4, 4.5, 6.4절 표에 이름이 있는 시험은 모두 있다. `test_f1_s_f_rule_quartile_check`는 `test_s5_tune.py`에, `test_g5_check_same_schedule_across_arms`는 `test_s5_judge.py`에 있다(`test_s5_f1.py` 머리 설명 5-6행).

강한 시험은 다음과 같다.

- 기본 동작 불변 시험은 기준 코드에서 잰 지문과 대조한다. 그 지문이 실제로 기준 코드의 값임을 영역 1에서 확인했다.
- `test_f0_rows_unchanged`는 키 집합, 조건 해시, 요약 해시, 계획 키, manifest 이름까지 기준 값과 대조한다.
- `test_f1_post_fault_checkpoint_read_only`는 결정별 위치와 무선 시도 바이트, 두 난수 상태, 믿음을 비교한다.
- `test_ik_option_cost_equals_submitted_bytes`는 30개 무작위 표본에서 정렬 유무 둘 다 대조한다.
- `test_ik_target_condition_capacity_arithmetic`과 `test_ikb_*`는 산술과 엄격 모드 갈래를 직접 확인한다.

약한 시험은 m11과 M3에 적었다.

- 무익 검사 시험은 CUR이 상수라 정규화 정의를 검증하지 못한다.
- 첫 줄 시험 415행은 사전등록과 반대되는 동작을 정답으로 둔다.
- C3 값을 보는 시험이 없어 M1이 통과했다.

## 영역 6. 관리(Gen.3.9)

- **파일 목록**
  - 선언의 `files`(9-24행)가 변경 파일 25개를 모두 덮는다. `tests/gen3/**`가 `test_benchmark_s4.py`와 새 시험 8개를, `docs/research/**`가 계획 JSON을 덮는다.
  - 봉인 공유 `env.py`는 별도 커밋 `78b1ab5`(범위 `shared`)로 넣었다고 적었고, 커밋 목록과 같다.
  - 선언 31행의 기준 `9367e9d`와 커밋 시점(S4 평가 시작 뒤)도 커밋 이력과 맞는다. 평가 시작 시각 자체는 확인하지 않았다 [미확인].
- **해석 목록(49-58행)**
  - IK-B 결합 검사는 명세에 없는 추가 검사다. 측정값을 바꾸지 않고 잘못된 조합만 막으므로 타당하다.
  - `c`의 상한 1.0과 단위 상한 4096은 명세 격자, 3.4절과 맞는다. `solve_log`도 맞다.
  - `kt_alt_phases`의 계수 방식도 맞다.
  - KT U_i 문장은 코드, 명세와 다르다(m10).
  - "실제 실패는 `stall`로 나타난다"는 [추정]이고 시험이 이 경로를 끝에서 끝까지 타지 않는다(m11). 이 주장이 맞다면 M1의 영향이 더 커진다.
  - 회귀 도구 해석은 m6을 빼면 명세와 맞다.
  - S4 시험 수정은 선언되어 있고 결과에 영향이 없다(n6).
- **빠진 해석**
  - `fault_schedule`만 준 덮어쓰기가 세 키 저장 튜플을 되돌리는 동작(m9)이 해석 목록에 없다.
  - 회귀 표본을 558과 600 중 무엇으로 할지 정하지 않았다(m6).
  - 새 기준선의 stall 값을 어떻게 정했는지 적지 않았다(M1).
- **결과 재현성 문장(47행)**
  - 기존 정책과 F0의 비트 동일성 주장은 영역 1의 표본 대조와 맞는다.
  - 전체 회귀 결과는 아직 없다 [미확인].

## 판정 근거 요약

BLOCKER는 없다. 기본 동작 계약은 기준 코드 대조로 확인했다.

MAJOR는 세 건이다. 동결 전에 고쳐야 한다.

- 새 기준선 세 종이 C3의 공통 stall 값과 다른 값으로 돈다. 측정 대상이 바뀐다.
- 무익 검사 (ii)의 정규화가 사전등록 문장과 다르다. 평가 시작 여부가 바뀔 수 있다.
- 기본 비교 집합에서 판정 첫 줄과 일반 문장 허용이 사전등록 8.6절과 반대로 나온다.

세 건을 고치고 실행 단계(m5)를 만든 뒤 해당 부분을 다시 감사하면 PASS 조건을 다시 볼 수 있다.
