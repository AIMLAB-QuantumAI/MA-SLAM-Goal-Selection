판정: PASS
감사 모델: claude-opus-5-5 (Claude), 대상 커밋 95974ce

# MA-SLAM S4 조정·평가 실행기와 판정기 독립 감사 (Gen.3.8)

대상은 `scripts/gen3/benchmark_s4_queue.py`, `scripts/gen3/benchmark_s4_tune.py`, `scripts/gen3/analysis/g4_decide.py`와 시험 `tests/gen3/test_benchmark_s4.py`, `tests/gen3/test_g4_decide.py`다. 정본은 `docs/research/proposal/20261207_gen38_prereg.md`(v1.0)와 사양 JSON `docs/research/proposal/20261207_gen38_prereg.json`이다. 모듈 구현(`sim2d_gen3/rah_modules.py`, `share.py`)과 0단계 도구는 범위 밖이며, 0단계 도구와 실행기의 접점 하나만 MINOR-3에 적었다. 작성자의 주석과 보고는 근거로 쓰지 않았고, 모든 판정은 코드, 사양, 직접 실행한 명령으로 확인했다. 결과 행(`*.jsonl`)의 지표 값은 읽지 않았다.

## 1. 판정 요약

조정 계획(tune_a 18설정 1,512 에피소드, tune_b 65설정 5,460 에피소드, 합 83설정 6,972 에피소드)과 평가 계획(필수 18팔 x 7조건 x 300 = 37,800, 보조 2,940)이 사전등록 7절, 8절, 13절과 건조 실행에서 정확히 일치한다. 선택식은 S3 5.5절 `selection_rule`을 그대로 부르고, F-C(조건마다 12 에피소드 바이트 합의 비 ≤ 1.15), 교환 완료율 0.50 필터, 전송 사전 선택 규칙, 무익 검사의 식이 7.1~7.3절과 사양 JSON `tuning`과 같다. 판정기의 G4 80칸, G3r 278칸, G2r 284칸의 구성, 문턱, 통계식, 요인 효과 정의, Holm 가족이 9.1~9.5절과 사양 JSON `g4`, `g3r`, `g2r`과 같고, 동결 대조(null 거부, CRLF 정규화 해시, 실행 전 대조)와 대기열 종료 전 열람 금지도 코드에서 확인했다. 작성자 해석 16건은 모두 사전등록과 어긋나지 않으나, 실행기 해석 (사)는 CUR 실패에 의한 FAIL-INFEAS를 기록하는 경로가 없어 일부만 구현되어 있다(MINOR-1). 판정을 바꾸는 결함은 없고, 고치면 좋은 MINOR 5건(실패 분기의 기록 경로, 무익 검사의 강제 시점, 시운전 null 접점, 동결 값 덮어쓰기 방지, 시험 보강)과 NOTE 5건이 있다. 시험 두 파일 38개는 모두 통과했다(436.63초).

## 2. 지적 표

| 번호 | 등급 | 영향 단계 | 근거 위치 | 내용 | 고치는 방법 |
|---|---|---|---|---|---|
| MINOR-1 | MINOR | 조정(선택 기록), 판정 | `benchmark_s4_tune.py:545-551`, `:314-315`; `benchmark_s4_queue.py:337-338`; `g4_decide.py:694-700`; 사전등록 9.3절 코드 표 FAIL-INFEAS 행("CUR 기준 실패") | CUR이 재실행 뒤에도 실패하면 `preselect`가 FAIL-INFEAS를 돌려주지만 `cmd_select`는 사전 선택이 SELECTED가 아니면 `select_all`에 이르기 전에 거부하고(1을 돌려줌) `phase2_freeze.selected`를 쓰지 않는다. tune_b도 `transports_of`가 거부하므로 열리지 않는다. 그래서 판정기는 `selected.status`를 받지 못하고, `judge`는 평가 대기열 종료 기록이 없다는 이유로 거부해 사전등록이 정한 `G4: FAIL (FAIL-INFEAS)` 첫 줄을 낼 수 없다. 평가는 올바르게 막히므로 결과나 판정 값이 틀어지지는 않는다. 실행기 해석 (사)의 "FAIL-INFEAS도 기록"은 H38 후보 전체 실행 불가에서만 성립한다 | 사전 선택 상태가 FAIL-INFEAS이면 `select --write`가 tune_b 없이 `{"status": "FAIL-INFEAS", "reason", "arm_source_sha256", "loss_unlatch"}`를 쓰게 하고, 이 경로를 시험에 넣는다. H37 실패(INVALID)에도 연구 책임자 결정 전 상태를 남기는 방법을 정해 두면 좋다 |
| MINOR-2 | MINOR | 조정 | `benchmark_s4_tune.py:530-542`(`cmd_preselect`만 `early_futility`를 계산하고 `analysis/s4_futility.json`을 씀); `benchmark_s4_queue.py:325-346`(`transports_of`는 `preselect_from`만 부름), `:371-395`; 사전등록 15절 6("무익 검사는 첫 하위 단계가 끝나면 바로 계산한다") | 실행기 문서의 절차(`plan --stage tune_b --tune-a ...`)는 무익 검사를 계산하지 않는다. 운영자가 `benchmark_s4_tune.py preselect`를 따로 돌리지 않으면 15절 6의 "바로 계산"이 빠진 채 tune_b가 시작될 수 있다. 평가를 막는 판정은 `select`의 FAIL-FUTILE이 하므로 결과는 바뀌지 않는다 | `transports_of`(또는 `plan --stage tune_b`)에서 `early_futility`를 함께 계산해 `analysis/s4_futility.json`에 남기고, 계산할 수 없으면(INVALID) tune_b 계획을 거부한다. FAIL-FUTILE은 해석 (바)대로 보고만 하고 tune_b를 막지 않는다 |
| MINOR-3 | MINOR | 조정(시작 조건) | `benchmark_s4_queue.py:317-319`; `g4_decide.py:538`; `gen38_pilot.py:61-66`(`quantile`이 총 가중치 0이면 None), `:103-116`(구간 a, b 미정의), `:253-261`(`pilot_replacements`에 구간과 분위수를 담음); 사전등록 6.2절 "두 격자 값이 모두 통과하면 b ≤ a여도 보고만 한다" | 실행기는 `pilot_replacements` 안의 null을 모두 거부하고 판정기도 FAIL-FREEZE (1)로 센다. 그런데 0단계 시운전 도구는 정의되지 않은 분위수나 구간 끝을 None으로 쓴다. 두 격자 값이 모두 통과해 조정이 진행되어야 하는 경우에도 a나 b가 미정의이면 실행기가 조정을 거부하고, 동결 기록을 손으로 "undefined"로 고쳐야 한다. 실패는 안전한 쪽(거부)이다 | 시운전 도구가 None을 문자열 "undefined"로 바꿔 쓰게 하거나, 실행기와 판정기의 null 검사에 시운전 분위수 필드만 허용 목록으로 둔다. 둘 중 하나를 정하고 접점 시험을 더한다 |
| MINOR-4 | MINOR | 조정 뒤 동결, 평가 | `benchmark_s4_tune.py:570-572`(`--write`가 `selected`의 기존 값과 `phase`를 보지 않음); `benchmark_s4_queue.py:281-282`(덮어쓰기 방지는 `--stage tune`에만 있음); `benchmark_s3_tune.py:81-101`(`write_phase2`는 필드 덮어쓰기를 허용) | 평가 동결(phase 2) 뒤에도 `select --write`가 `selected`를, `freeze-values --stage eval --write`가 `plans.eval`과 `expect.eval`을 다시 쓸 수 있다. 같은 조정 출력이면 결과가 같으므로 정상 운영에서는 문제가 없으나, 잘못된 폴더로 다시 실행하면 판정기가 읽는 실행 가능 기존 방법 목록과 평가 계획이 어긋날 수 있다 | `select --write`는 `selected`가 이미 있거나 `phase`가 2면 거부하고, `freeze-values --stage eval --write`는 `phase`가 1이고 `plans.eval`이 없을 때만 쓰게 한다 |
| MINOR-5 | MINOR | 조정, 평가(시험) | `tests/gen3/test_benchmark_s4.py`, `tests/gen3/test_g4_decide.py` 전체 | 다음 계약은 시험이 없다. (1) `read_rows`의 거부: 대기열 미종료, `stopped`, `skipped`, 단계 불일치. (2) `transports_of`의 기록 불일치 거부. (3) `freeze_values`의 null 거부와 평가 동결의 해시 불일치 거부. (4) `plan_shards`와 `verify_queue`가 동결과 다른 계획을 거부하는지(현재 시험은 `plan_id`가 바뀌는지만 본다, `test_benchmark_s4.py:236-244`). (5) G2r 보조 가설에서 실행 불가 기준선이 p = 1로 Holm 가족 8에 남는지. (6) (a)의 정책별 점추정 규칙만 어긋나는 경우. (7) `cmd_select --write`가 FAIL-INFEAS, FAIL-FUTILE을 기록하는지 | 위 일곱 경우를 합성 입력으로 시험에 더한다. 빈 단언, 구현을 복사한 기대값, 건너뛰기는 없었다(9항목) |
| NOTE-1 | NOTE | 평가(시드 대조) | `benchmark_s4_queue.py:215-227` | 시드 대조는 `"split"`과 `"seed"`가 든 결과 행을 `json.loads`로 통째로 해석하지만, 쓰는 값은 `split`, `seed` 두 키뿐이고 지표 값은 어떤 계산이나 출력에도 들어가지 않는다. 계획 JSON 해석(`:210`)은 예외 처리가 없어 깨진 파일이 있으면 거부로 끝난다 | 엄격히 하려면 두 키만 정규식으로 뽑는다. 깨진 계획 파일은 경로와 함께 보고한다 |
| NOTE-2 | NOTE | 판정 | `g4_decide.py:57-64`, `:587-594`; 사양 JSON `g2r.fail_codes` | 조정 중단 상태(FAIL-REGRESS, FAIL-INFEAS, FAIL-FUTILE)를 G3r과 G2r에도 같은 코드로 적는다(해석 다). `g2r.fail_codes`에는 FAIL-FUTILE, FAIL-REGRESS, FAIL-FREEZE가 없으나, 평가를 하지 않았으므로 어느 쪽이든 FAIL이고 판정은 바뀌지 않는다. 9.7절의 "FAIL-FUTILE이면 H37을 제안 팔로 하는 G2r" 경로는 도구에 없다(연구 책임자 결정 사항) | 보고 문구에 "평가 안 함"을 함께 적으면 읽기 쉽다 |
| NOTE-3 | NOTE | 평가(대기열) | `benchmark_s4_queue.py:63`, `:419-428`; S3 사전등록 13.2절(우선순위 3, 시작 18시간 마감) | S4는 우선순위 3(HR, HD)에 마감을 두지 않는다(해석 다). S4 사전등록에는 마감 규칙이 없고 13절 규모가 HR, HD를 포함한 전체 설계이므로 어긋나지 않는다 | 없음 |
| NOTE-4 | NOTE | 조정 | `benchmark_s4_tune.py:402-405`, `:428-430` | H37 조각이 재실행 뒤에도 실패하면 INVALID로 멈춘다(해석 마). 사전등록은 이 경우를 정하지 않았고, 무익 검사를 계산할 수 없으므로 멈추는 것이 안전하다. 다음 단계는 연구 책임자 결정이다 | 운영 문서에 이 분기를 적어 둔다 |
| NOTE-5 | NOTE | 판정(보고) | `g4_decide.py:392`; 사전등록 9.6절 | 첫 줄은 `G4: <PASS|FAIL> (<사유>) [개발 세트(val_v2) 새 시드 비교]` 형식이다(해석 자). 9.6절의 첫 줄 형식과 "모든 문구에 표시" 규칙을 함께 만족시키는 선택이며, 노트북 읽기 함수 시험(`test_g4_decide.py:250-267`)이 이 형식을 확인한다 | 없음 |

## 3. 항목별 확인 결과

| 항목 | 확인 결과 | 근거 위치 |
|---|---|---|
| 1-1 tune_a 구성 | 맞음 | `benchmark_s4_tune.py:178-193`: CUR, H37, H38 후보(시운전 동결 값), 기존 방법 네 종의 첫 설정(k = 0) x T1, TCP08. 건조 실행 18조각 1,512 에피소드(4절 명령 3) |
| 1-2 tune_b 구성 | 맞음 | 같은 함수: 기존 방법 k > 0 x 두 전송(동결), 실행은 사전 선택 전송만(`benchmark_s4_queue.py:149-161`). 건조 실행 65조각 5,460 에피소드(명령 4). 격자 크기 MB 18, MO 18, DC 15, SH 18이 사양 `grid_count`와 S2 동결 계획(`tune_select.frozen_candidates`)에서 같고 F-A 제외 칸이 없다(명령 9). 사양 `tuning.literature.settings` 19, 19, 16, 19 = 2 + 17, 2 + 17, 2 + 14, 2 + 17 |
| 1-3 팔 설정 | 맞음 | `benchmark_s4_tune.py:125-175`: 제안 계열은 H10 + 켠 모듈의 `mod_*`와 조정 매개변수만, `loss_unlatch`는 거짓일 때 L이 켜진 팔에만. H37 옵션이 S3 `selected.H.share_options`와 같음(명령 6, `test_benchmark_s4.py:97-111`). T1은 CUR과 같은 `e2e_message_arq` 기본(사다리 10초, 현실 2초, 재시도 3), TCP08은 사양 `tuning.literature.transport_preselection.TCP08` |
| 1-4 조건, 지도, 시드, 정책 | 맞음 | `benchmark_s4_queue.py:84-104`: 사양 `tuning`의 7조건, train_v2 지도 6장(S3와 해시 같음, 명령 8), 시드 {0, 1}, R1. 설정마다 7 x 6 x 2 x 1 = 84 |
| 1-5 83설정 x 84 = 6,972 | 맞음 | 건조 실행 18 + 65 = 83조각, 1,512 + 5,460 = 6,972(명령 3, 4), 사양 `tuning.total_settings` 83, `total_episodes` 6,972 |
| 1-6 train_v2만 사용 | 맞음 | `tune_layout`의 분할은 `tuning.split`(train_v2), `refuse_sealed`(`:88`), 행 검사 `benchmark_s3_tune.check_tune_row`(분할, 지도 해시, 시드, R1, `role`의 봉인 이름) |
| 1-7 조정 순서(15절 6) | 맞음(무익 검사 강제는 MINOR-2) | tune_a 뒤 `preselect`, tune_b는 `transports_of`가 tune_a 결과로 전송을 다시 계산하고 기록과 대조(`benchmark_s4_queue.py:325-346`). CUR 조각 우선순위 0(`:101`) |
| 2-1 F-C 비 | 맞음 | `benchmark_s4_tune.py:277-284`, `:326-342`: 조건마다 12 에피소드 생성 바이트 합의 비(후보 대 CUR), 1.15 초과면 상태 `bytes`(실행 불가). 사양 `tuning.H38.feasibility`. 1.15 정확히는 통과(`test_benchmark_s4.py:130-139`) |
| 2-2 선택 규칙과 동률 | 맞음 | `select_h38`과 기존 방법 선택 모두 `benchmark_s3_tune.selection_rule`(`benchmark_s3_tune.py:316-359`): CUR 정규화 z 평균, 지도 군집 SE, 25결정 바이트, 제어 바이트, 동결 순서. 실행 가능성 `feasibility`(`:302-313`, 검열 ≤ 2/12, 재실행 뒤 실패 없음) |
| 2-3 전송 사전 선택 | 맞음 | `benchmark_s4_tune.py:288-304`: 실행 가능한 쪽의 점수 최소, 같으면 T1(`TRANSPORTS` 순서), 둘 다 불가면 T1. 두 전송의 점수, 상태, 교환 완료율을 기록. 교환 완료율 0.50 필터는 rate1e4 12 에피소드 분자 합 / 분모 합(`:265-274`), 분모 0은 미달 |
| 2-4 무익 검사 식 | 맞음 | `benchmark_s4_tune.py:345-355`: loss30, sub_ghz_lowrate 각각 지도별 평균(z(H38) - z(H37))(시드 2), 6장 평균 ≥ 0이면 무익, 어느 조건이든 무익이면 FAIL-FUTILE. H38은 선택된 후보 |
| 2-5 무익 검사 시점 | 불충분(MINOR-2) | `early_futility`(`:412-432`)는 tune_a 행만으로 같은 값을 내고 `cmd_preselect`가 기록한다. tune_b 계획 경로는 부르지 않는다 |
| 2-6 FAIL-INFEAS 조건과 기록 | 맞음(CUR 실패 기록은 MINOR-1) | H38 후보 전체 실행 불가 또는 CUR 실패에서 FAIL-INFEAS(`:370-371`, `:398-399`). `selected_record`(`:435-461`)가 `phase2_freeze.selected.status`로 기록, 기존 방법 실행 불가는 방법별 `g2r: FAIL-INFEAS`. 평가 계획은 SELECTED가 아니면 거부(`benchmark_s4_queue.py:115-117`) |
| 2-7 FAIL-FUTILE 기록 위치 | 맞음 | `select_all`(`:406-408`) → `selected_record` → `select --write`가 `phase2_freeze.selected` |
| 3-1 val_v2 시드 5~9, 37,800 | 맞음 | `benchmark_s4_queue.py:123-146`: 요인 8팔 + 전송 규약 6팔 + 실행 가능 기존 방법(최대 4) 각 7조건 x 시드 5 x 정책 2 x 지도 30. 건조 실행 P1 630조각 37,800 에피소드(명령 5) |
| 3-2 보조 2,940 | 맞음 | NM 우선순위 2 시드 5~9(2,100), HR과 HD 우선순위 3 시드 {5}(각 420). 건조 실행 P2 2,100 + P3 840(명령 5) |
| 3-3 실행 불가 기존 방법 제외 | 맞음 | `eval_values`(`:118-119`)가 SELECTED 방법만 넣음. `test_benchmark_s4.py:81-93`(DC 제외 시 17팔 35,700) |
| 3-4 시드 대조 | 맞음(NOTE-1) | `used_pairs`(`:188-228`)가 `outputs/gen3/` 아래 `plans/*.json`과 결과 행의 (분할, 시드)만 모으고 `spec.json`은 읽지 않음. `freeze-values --stage eval`, `plan --stage eval`, `run`(검증)에서 대조. 건조 실행 결과 val_v2 사용 시드 [0, 1, 2, 3, 4](명령 5) |
| 4-1 동결 필드 생성 | 맞음 | `freeze_values`(`benchmark_s4_queue.py:252-272`): tune은 해시 셋, `plans.tune`, `expect.tune`. eval은 `plans.eval`, `expect.eval`와 `phase` 2. `selected`는 `select --write`, `pilot_replacements`는 시운전. 7필드가 `benchmark_s4_tune.PHASE2_FIELDS`와 사양 JSON `phase2_freeze`의 키와 같음 |
| 4-2 null 거부 | 맞음(MINOR-3 접점) | 쓰기 전 `refuse_nulls`(`benchmark_s3_queue.py:313-317`), 실행 전 `pilot_replacements` null 거부(`benchmark_s4_queue.py:317-319`), 판정기 FAIL-FREEZE (1)(`g4_decide.py:529-539`, 허용 키는 `benchmark_s3_tune.NULLABLE_KEYS`) |
| 4-3 CRLF 정규화 해시 | 맞음 | 소스 묶음 `benchmark_s3_queue.py:104-111`(`replace(b"\r\n", b"\n")`), 하네스 해시는 그 묶음의 `eval_suite.py` 값, 팔 소스 `sim2d_gen3/share_baselines/arm.py:47-60`. `ARM_SOURCE_FILES`에 `sim2d_gen3/rah_modules.py`가 있음(명령 7). 사양 JSON은 indent 1 정규 형식이라 `write_phase2`가 다시 쓸 수 있음(명령 7) |
| 4-4 실행 전 대조 실패 시 거부 | 맞음 | `check_stage`(`:306-322`, 해시 셋), `plan_shards`(`:371-395`, 계획 ID, 내용 해시, 단위), `verify_queue`(`:398-416`, 대기열 JSON, 계획 파일, 평가 시드), `Q3.cmd_run`의 조각 시작 직전 `plan_file_problems`(`benchmark_s3_queue.py:508-511`). `Q3.verify_queue`, `Q3.launchable` 치환이 S3 `cmd_run`의 전역 이름 조회로 적용됨(`test_benchmark_s4.py:281`) |
| 5-1 봉인 분할 경로 없음 | 맞음 | 계획: `refuse_sealed`(분할, 출력 폴더, 계획 경로), `Q3.build_plan`의 `test` 분할 거부(`benchmark_s3_queue.py:192-193`). 조정 행: `check_tune_row`. 판정: `TEST_PATH`로 출력 경로, 조각 이름, 행의 `split`과 `role` 검사(`g4_decide.py:584`, `:644`, `:658`). 봉인 분할을 계획하거나 읽는 코드 경로는 없음 |
| 5-2 대기열 종료 전 결과 행 미열람 | 맞음 | 판정: `judge`가 `queue_state.json`의 `ended`가 참이 아니면 `read_records` 전에 거부(`g4_decide.py:697-700`, `test_g4_decide.py:447-463`). 조정: `read_stage_rows`가 미종료를 문제로 남기고(`benchmark_s3_tune.py:500-501`) `preselect_from`과 `cmd_select`가 문제가 있으면 지표 계산 전에 거부(`benchmark_s4_tune.py:519-527`, `:555-557`). `stopped`, `skipped`도 거부(`:514-515`) |
| 6-1 G4 80칸 | 맞음 | `gate_g4`(`g4_decide.py:239-292`): (a) 2, (b-L) 4, (b-G) 4, (b-B) 2, (c) 14, (d) 21, (d-cens) 14, (e) 19. 칸 목록은 사양 JSON `g4.a_gain.cells`, `b_L`, `b_G`, `b_B.cells`, `e_misfire.cells`에서 읽음 |
| 6-2 G4 문턱 | 맞음 | (a) p_sup ≤ 0.025와 정책별 점추정 ≤ 1.00, (b-L)/(b-G) 풀링 ME p_sup ≤ 0.025와 정책별 ME, 하나 빼기 R(H38 : H-GB), R(H38 : H-LB) 점추정 ≤ 1.00, (b-B) R_bytes(H38 : H-LG) 97.5% 분위수 < 1.00, (c) H38 : CUR 점추정 ≤ 1.20, (d) `no_worse_cell`(p_ni(1.05) ≤ 0.025, p_worse > 0.025, 점추정 ≤ 1.00, `g2_decide.py:161-163`), (d-cens) c_H38 ≤ min(c_H37 + 0.02, 0.05), (e) p_ni ≤ 0.025와 p_worse > 0.025(점추정 조건 없음). 사양 JSON 규칙 문자열과 같음 |
| 6-3 G3r 278칸 | 맞음 | `gate_g3r`(`g4_decide.py:296-317`)가 S3 `decide_table`(`g3_decide.py:224-415`)과 S3 사양 JSON의 G3 판정 칸 정의(최상위 키 이름은 소문자 g와 3)를 그대로 씀: 우위 12(rate1e4, sub_ghz_lowrate, loss30 x CUR, TCP, DDS, E2E), 무해 126, 검열 84, 비교 상대 검열 42(TCP, DDS, E2E), 바이트 14. 비교 상대 목록 일치를 검사(`:303-304`) |
| 6-4 G2r 284칸 | 맞음 | `gate_g2r`(`:321-373`): 우위 4(rate1e4 풀링 p_sup), 무해 84, 검열 56, 최저 로봇 지식 84(p_kni(0.95) = (1 + #{R*_K ≤ 0.95}) / (B + 1)), 기준선 검열 56(> 0.25면 FAIL-BCENS). 교환 완료율은 rate1e4 두 정책 300 에피소드의 분자 합 / 분모 합, 분모 0이나 < 0.50이면 FAIL-XCHG. `cell_counts`가 80, 278, 284(`test_g4_decide.py:97-115`) |
| 6-5 통계(9.1절) | 맞음 | D95r = min(D95, 1200), 지도 30장 합의 비, 재표집마다 분자와 분모를 다시 합함(`g2_decide.ratio_draws`), 계열 층화 B = 10,000, PCG64(20261201)(`g2_decide.py:100-112`), 선형 분위수와 +∞ 규칙, p_sup, p_ni, p_worse(`:140-145`). 색인 행렬은 한 번 만들고 G3r 엔진의 행렬 해시와 대조(`g4_decide.py:469-471`, `:314-315`) |
| 6-6 요인 효과(9.2절) | 맞음 | `main_effect_arms`(`:195-199`): X를 뺀 네 배경 s에 대해 Σ_s Σ_m Y_{s ∪ X} / Σ_s Σ_m Y_s. 하나 더하기, 하나 빼기, `with_<Y>`, 상호작용 R(XY : Y) / R(X : H37), D95r와 바이트 두 지표(`:202-235`). 손 계산 시험 `test_g4_decide.py:124-150` |
| 6-7 Holm 가족 | 맞음 | 개별 우위 문장: 4 기준선 p_sup, 실행 불가는 p = 1, 교환 불능은 문장에서 제외(`:363-364`). 보조 가설: 8칸, 실행 불가 칸 p = 1, 교환 불능 기준선은 기각 목록에서 제외(`:366-372`). `holm`은 S2 12.5절 7과 같은 단계 하강(`g2_decide.py:148-158`) |
| 6-8 실패 코드 | 맞음 | G4 15코드가 사양 JSON `g4.fail_codes`와 같음(`g4_decide.py:59-60`). G2r는 FAIL-PSEL 없음. G3r는 S3 코드. 순서 정렬은 `_verdict`(`:389-393`) |
| 6-9 관문별 입력 완전성 | 맞음 | `required_arms`(`:384-386`): G4 요인 8팔 + CUR, G3r H38 + 전송 규약 6팔, G2r H38 + 실행 가능 기존 방법. 사양 JSON `g4.input_completeness`와 같음. 시험 `test_g4_decide.py:229-246` |
| 7 판정기 해석 9건 | 맞음(아래 표) | |
| 8 실행기 해석 7건 | 맞음, (사)는 일부 불충분(MINOR-1) | 아래 표 |
| 9 시험 | 맞음(보강은 MINOR-5) | 38개 통과(명령 2). 건너뛰기 없음. 기대값은 사양 JSON 칸 수, 손 계산 비, 합성 입력의 경계값(1.15, 1.20, 0.50, 6/30 검열 등)으로 정해 구현을 복사하지 않았다. `test_benchmark_s4.py:37-48`의 옵션 대리 함수는 `share.py`에 모듈 옵션이 있으면 쓰이지 않으며 95974ce에는 있다 |

### 판정기 해석 9건

| 해석 | 판정 | 근거 |
|---|---|---|
| (가) G3r은 S3 `decide_table`에 H38 행을 H로, HB 자리에 사본을 넣고 `ablation`을 버림 | 맞음 | S3 엔진의 우선순위 1 팔이 H, HB를 포함한다(`g3_decide.py:51`). HB는 `ablation` 칸에만 쓰이고(`:391-395`) 우위, 무해, 검열, 바이트 칸과 코드에는 들어가지 않는다. 9.4절 "규칙과 문턱을 바꾸지 않고 H를 H38로" |
| (나) FAIL-FREEZE는 세 관문 모두, 보조 팔의 그 밖의 문제는 표만 생략 | 맞음 | 9.3절 표에서 관문별 분리는 KEYS, DATA, VALUE에만 적용된다. 보조 팔의 동결·값 문제는 표만 생략하는 것이 5.4절과 S3 `judge_records`(`g3_decide.py:462-468`)와 같다. 봉인 분할 행은 보조 팔이어도 전체 FAIL-FREEZE(`g4_decide.py:658-661`) |
| (다) 조정 중단 상태는 `selected.status`로 받아 세 관문 모두에 같은 코드 | 맞음(NOTE-2) | 평가를 하지 않으므로 어느 관문도 PASS가 될 수 없다. 9.3절 코드 표, 9.7절 |
| (라) G2r 실행 불가는 FAIL-INFEAS만, 남은 칸은 기술 값, Holm 가족 8 유지, 실행 불가 칸 p = 1 | 맞음 | S2 12.3절(기준선 3개로 판정하지 않음)과 S2 판정기(실행 불가면 통계 코드를 더하지 않음, `g2_decide.py:714-719`). 9.5절 보조 가설 "가족 8개" |
| (마) 보조 가설에서 FAIL-XCHG 기준선 칸을 기각 목록에서 뺌 | 맞음 | 9.5절과 S2 12.5절 끝 "교환 불능 기준선에 대한 개별 문장은 쓰지 않는다"(S2 명세 728행). 가족 크기는 그대로 8 |
| (바) (b-L), (b-G)의 칸별 통과: 풀링 ME는 p_sup, 나머지 셋은 점추정 ≤ 1.00 | 맞음 | 사양 JSON `g4.b_L.rule`, `g4.b_G.rule` 문자열과 같다 |
| (사) 검열 민감도는 G4, G2r의 D95r 판정 칸과 G3r에만 | 맞음 | 9.6절 "S3 7.7절과 같다", S3 7.7절은 판정 칸의 (a), (b)에 붙이고 판정은 주 분석으로만 한다. 요인 효과 표는 보고용이다 |
| (아) "나머지 두 배경 대비" = R(H-XY : H-Y) | 맞음 | 네 배경 중 공집합(하나 더하기)과 나머지 두 모듈(하나 빼기)을 뺀 두 배경 {Y}, {Z}의 대비다 |
| (자) 보고 문장 끝에 "개발 세트(val_v2) 새 시드 비교" | 맞음(NOTE-5) | 9.6절, 8절, 사양 JSON `evaluation.label` |

### 실행기 해석 7건

| 해석 | 판정 | 근거 |
|---|---|---|
| (가) 조정 동결 한 번, tune_b 두 전송 모두 동결, 사전 선택 전송만 실행 | 맞음 | 12절 4는 조정 계획 ID와 해시를 조정 전에 적으라고 하고 하위 단계별 동결을 요구하지 않는다. 두 전송을 미리 동결해야 사전 선택 결과를 본 뒤 계획을 새로 만들지 않는다. 동결 148설정(18 + 2 x 65)(`test_benchmark_s4.py:67`, 명령 6) |
| (나) F-C 비는 조건마다 그 조건의 12 에피소드 | 맞음 | 사양 JSON `tuning.H38.feasibility` "per-condition Bapp(c) / Bapp(CUR) over 6 maps" |
| (다) P3(HR, HD)에 마감 없음 | 맞음(NOTE-3) | S4 사전등록에 마감 규칙이 없고 13절이 전체 설계를 돈다 |
| (라) FAIL-FREEZE (5) 지정 ρ 재계산은 판정기 | 맞음 | 9.3절 FAIL-FREEZE 행은 판정 코드다. `g3_decide.designation_problems`를 S4 `designation`으로 부른다(`g4_decide.py:586`), 값은 S3와 같다(명령 8) |
| (마) H37 실패 INVALID, CUR 실패 FAIL-INFEAS, 중단·건너뛴 조각이면 선택 거부 | 맞음(NOTE-4) | 9.3절 FAIL-INFEAS "CUR 기준 실패", S3 5.1절. H37은 사전등록에 규정이 없고 무익 검사를 계산할 수 없어 멈추는 것이 안전하다. 거부는 `benchmark_s4_tune.py:514-515` |
| (바) 무익 검사는 `preselect`에서 보고만, 평가를 막는 것은 `select`의 FAIL-FUTILE | 맞음(MINOR-2) | 7.3절은 "평가 대기열을 시작하지 않고 보고"이며 tune_b 중단을 요구하지 않는다. 다만 15절 6의 계산 시점을 도구가 강제하지 않는다 |
| (사) `select --write`가 FAIL-INFEAS, FAIL-FUTILE도 기록하고 평가 계획 거부 | 불충분(MINOR-1) | H38 전체 실행 불가와 FAIL-FUTILE은 기록되고 평가 계획이 거부된다(`benchmark_s4_queue.py:115-117`, `test_benchmark_s4.py:90-93`). CUR 실패의 FAIL-INFEAS는 `cmd_select`가 먼저 거부해 기록되지 않는다 |

## 4. 직접 실행한 명령과 출력

모든 명령은 저장소 루트 `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`에서 실행했다. 파이썬은 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe`(명령 8의 사양 비교는 표준 라이브러리만 쓰는 읽기 계산)다.

1. `git log --oneline -3`: 첫 줄 `95974ce feat(gen3): Add the S4 stage-0, queue and verdict tools`. 작업 트리의 수정 파일은 노트북 두 개와 다른 감사 폴더뿐이며 대상 파일은 커밋 상태와 같다.
2. `python -m pytest tests/gen3/test_benchmark_s4.py tests/gen3/test_g4_decide.py -q -p no:cacheprovider`(한 번 실행): `38 passed in 436.63s (0:07:16)`, 종료 코드 0.
3. `python scripts/gen3/benchmark_s4_queue.py plan --stage tune_a --dry-run`: `split train_v2, maps 6, custom_conditions 126, shards 18, episodes 1512`, `P0(required)` 1조각 84 에피소드, `P1(required)` 17조각 1,428 에피소드.
4. `python scripts/gen3/benchmark_s4_queue.py plan --stage tune_b --dry-run`: `custom_conditions 455, shards 65, episodes 5460`, 모두 `P1(required)`, `dry run: T1 stands in for the preselected transport`.
5. `python scripts/gen3/benchmark_s4_queue.py plan --stage eval --dry-run`(`MA_SLAM_GEN3_OUT` 없음): `split val_v2, maps 30, custom_conditions 147, shards 679, episodes 40740`, `P1(required)` 630조각 37,800, `P2` 35조각 2,100, `P3` 14조각 840. `seed check: plans 644, row_files 1885, rows 35298, split val_v2, used_seeds [0, 1, 2, 3, 4]`. 이 대조는 행의 `split`, `seed` 키만 썼다.
6. 메모리 안 계산(파일 쓰기 없음): 사양 JSON 사본의 `pilot_replacements`에 사양 후보 8개를 넣고 `benchmark_s4_tune.tuning_settings`와 `collect([], ...)`를 실행했다. 출력 `settings 148 stages {'tune_a': 18, 'tune_b': 130} collect ok, errors []`(7조건 x 148설정의 (조건, arm_id, protocol_params) 키 충돌 없음). H37 옵션 `{'stall_floor_s': 10.0, 'stall_kappa': 2.0, 'window': 3}`, H38 첫 후보 옵션은 여기에 `mod_loss`, `mod_reach`, `mod_budget` `on`과 `loss_phi_hi` 0.15, `reach_kappa_min` 1.0, `budget_beta` 1.15를 더한 것, MB TCP08 설정은 `tcp_like`와 TCP08 매개변수 네 개.
7. 사양 JSON 형식과 팔 소스 목록 확인: `crlf False canonical True phase 1`, `rah_modules in ARM_SOURCE_FILES: ['sim2d_gen3/rah_modules.py']`.
8. S4 사양과 S3 동결 사양 비교: `designation equal True`, `tune maps equal True`, `eval maps equal True`, `conditions equal True`, S3 평가 시드 [0, 1, 2, 3, 4], 조정 시드 [0, 1], S3 `selected.H.share_options`가 H10 세 값, TCP08, DDS00, E2E01 매개변수가 S4 `arms.transport_comparators`와 같음.
9. S2 동결 조정 계획(`tune_select.load_tuning_plan`) 후보 수: `marble_diff 18`, `mocha_pull 18`(경계 후보 4개는 `boundary`), `delta_crdt 15`, `shi_ogm_sync 18`, 모두 `pass` 또는 `boundary`(제외 칸 없음). `EXCHANGE_METHODS`는 네 기준선.
10. 읽기 전용 확인: `gen38_pilot.py`의 `quantile`(61~73행)과 `replace_axis`(103~133행), `pilot_replacements` 구성(253~261행)을 읽어 MINOR-3의 null 접점을 확인했다. S2 명세 665~686행(12.3절), 710행(Holm), 728행(교환 불능 문장), S3 사전등록 225~232행(7.7절)과 338행(우선순위 3 마감)을 대조했다.
