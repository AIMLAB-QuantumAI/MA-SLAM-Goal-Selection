판정: PASS

# S4 사전등록 v1.3 독립 감사 보고 (2026-12-15)

- 대상: 가지 `2d-simul-project`, 커밋 `643e427`(직전 커밋 `ef7f481`). 바뀐 파일 7개(사전등록 md, 사양 JSON, `scripts/gen3/benchmark_s4_tune.py`, `scripts/gen3/benchmark_s4_queue.py`, `scripts/gen3/analysis/g4_decide.py`, `tests/gen3/test_benchmark_s4.py`, `tests/gen3/test_g4_decide.py`). 작업 트리에서 이 7개 파일은 커밋과 같다(`git status`에 나타나지 않음).
- 결론: BLOCKER 0, MAJOR 0, MINOR 5, NOTE 6. SELECTED 경로의 평가 계획과 판정은 `ef7f481`과 같고, H37 경로는 9.7절에 미리 적힌 갈래를 그대로 옮겼다. MINOR는 경로 사양 어긋남의 실패 코드 분류, 13절과 JSON의 에피소드 합계 문구, 보고의 범위 문장, 결정 근거 공개, 시험 빈칸이다.
- 열람 범위: tune_b 출력, 어떤 평가 결과 행, 봉인 분할(`test_id`, `test_family`, `test_external`, `test_arena`)도 열지 않았다. 모든 판정 대조는 합성 행으로 했다. 조정 기록 문서 `docs/research/proposal/20261215_gen38_tune_a_futility.md`(커밋된 tune_a 기록)는 1~3절과 6~7절을 읽었다.
- 감사용 스크립트와 출력은 저장소 밖 스크래치 폴더 `C:\Users\kylhs\AppData\Local\Temp\claude\30bb8605a15d8346\f0feb8ec-48c7-41f9-83ab-92baa4d6b306\scratchpad\audit_v13\`에 있다(`compare_old_new.py`, `compare_decide.py`, `hashes.py`, `route_report.py`와 각 출력, 옛 파일 사본 `old\`).

## 실행한 확인

1. 변경 범위: `git diff ef7f481 643e427 -- <7개 파일>`. 실행 코드(해시 대상)에는 변경이 없다.
2. 옛 파일 꺼내기: `cmd /c "git show ef7f481:<경로> > ...\audit_v13\old\<이름>"`(원본 바이트). 옛 `benchmark_s4_tune.py`, `benchmark_s4_queue.py`, `g4_decide.py`를 `__file__`만 저장소 경로로 두고 실행해 모듈로 읽었고, 서로의 모듈 캐시(`_MODS`)를 옛 사본끼리 가리키게 했다.
3. 평가 계획 대조(`compare_old_new.py`): 합성 선택값 다섯 가지(기존 방법 넷 모두 SELECTED, DC 실행 불가, `loss_unlatch` 거짓, 모두 T1, 넷 모두 실행 불가)와 건조 실행에서 옛 코드+옛 JSON, 옛 코드+새 JSON, 새 코드+새 JSON의 `stage_layout(prereg, "eval")`를 깊은 비교했다. 모두 같다. 기존 방법 넷이 SELECTED인 계획 539조각의 `plan_id`와 계획 요약 해시도 옛 판과 같다.
4. 판정 대조(`compare_decide.py`): 같은 합성 판정 행으로 `decide`를 11가지(통과, 선택 없음, DC 실행 불가, H38 행 결측, G2r FAIL-NEG, FAIL-XCHG, 검열, G4 실패, 앞 단계 FAIL-FREEZE, 계획 밖 팔 행, 사양 칸 수 어긋남), 시험 도우미로 만든 원 행으로 `judge_records`를 13가지 돌려 옛 판과 비교했다. 새 키(`route`, G2r의 `proposed_arm`)를 뺀 결과 사전과 `build_report`, `report_markdown` 문자열이 정상 상태 10가지 모두에서 같다. 달라진 것은 선택 상태가 비정상인 세 경우뿐이다(NOTE-2).
5. H37 경로 판정: 같은 값의 H38 행 이름을 H37로 바꿔 경로로 판정한 G2r 칸 전체(284칸, 교환 칸, 개별 문장, 보조 가설 8칸)가 전체 경로의 H38 판정과 같다(검열 칸 열 이름 `c_H38`과 `c_H37`만 다름).
6. 해시(`hashes.py`): `benchmark_s4_queue.code_hashes()`가 JSON `phase2_freeze`의 세 값과 같다.
7. 보고 렌더링(`route_report.py`): 경로 판정의 `build_report`, `report_markdown`, 노트북 읽기 함수(`sim2d_gen3/nbtools/studies.py`의 `s4_first_line_rows`, `s4_module_contribution_rows`)가 예외 없이 돈다.
8. 시험: `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -m pytest tests/gen3/test_benchmark_s4.py tests/gen3/test_g4_decide.py -q -p no:cacheprovider`(PowerShell, `PYTHONIOENCODING=utf-8`) 결과 `68 passed in 213.10s`.

## 지적

### MINOR-1. 경로 사양 어긋남과 동결 뒤 경로 끔이 FAIL-FREEZE가 아니다

- 파일과 줄: `scripts/gen3/analysis/g4_decide.py` 676~685행(중단 갈래), 695~697행, 789행. `scripts/gen3/benchmark_s4_tune.py` 82~109행.
- 근거: 상태 FAIL-FUTILE에서 `g2r.futile_route.when`을 `FAIL-INFEAS`로 바꾼 사양으로 `judge_records`를 돌리면 세 관문 모두 `["FAIL-FUTILE"]`이고, 오류에 `prereg spec: g2r.futile_route.when 'FAIL-INFEAS' is not 'FAIL-FUTILE'` 한 줄만 남는다(`compare_decide_out.json`의 `route_spec_mismatch_after_freeze`). `enabled`를 거짓으로 바꾸면 오류 줄도 없이 세 관문이 FAIL-FUTILE이다(`route_disabled_after_freeze`). 판정기는 동결된 `plans.eval`의 팔 집합이 경로(전체 또는 `g2r_h37`)와 맞는지도 대조하지 않는다. 합성 동결의 14팔 계획으로 경로를 판정해도 오류가 없다(`route_judge_records_all_arms_rows`). 9.3절 FAIL-FREEZE 행은 "사양 JSON과 판정기 상수가 어긋나도 세 관문 모두 이 코드"라고 정하는데, 경로 사양과 도구 상수의 어긋남은 이 규칙 밖에서 처리된다.
- 영향: 어느 경우든 G2r 상태는 FAIL이라 거짓 PASS는 생기지 않는다. 다만 평가 동결(phase 2) 뒤 사양 JSON을 고치면 이미 돈 평가가 FAIL-FREEZE 표시 없이 "평가하지 않음"으로 보고된다. 사양 JSON 자체는 동결 해시에 들지 않는다.
- 고치는 방향: 상태가 FAIL-FUTILE이고 `futile_route_problems`가 비어 있지 않으면 FAIL-FREEZE를 더한다. phase 2에서는 `plans.eval.condition_arm`의 팔 집합을 `route_of`가 정한 경로의 팔 집합(전체 경로의 17팔 또는 H37과 실행 가능한 기존 방법)과 대조해 다르면 FAIL-FREEZE로 한다.

### MINOR-2. 13절과 JSON `scale.futile_route`의 에피소드 합계 문구

- 파일과 줄: `docs/research/proposal/20261207_gen38_prereg.md` 553행, `docs/research/proposal/20261207_gen38_prereg.json` 1459행.
- 근거: JSON은 "H37 2,100 episodes ... plus 2,100 per feasible literature baseline ...; 4,200 to 8,400 episodes"라고 적어 합계를 4,200~8,400으로 읽게 한다. 새 도구로 만든 경로 계획은 기존 방법 둘이면 6,300 에피소드(105조각), 넷이면 10,500 에피소드(175조각)다(`compare_layout_out.json`의 `layout_route_dc_sh_out`, `layout_route_all`). md의 "기존 방법이 둘이면 4,200, 넷이면 8,400 에피소드"는 기존 방법 몫만 센 값으로 읽히지만 합계와 구분되지 않는다. 벽시계 "약 10~20시간"은 계획의 직렬 시간 97.65, 172.76시간을 동시 10개로 나눈 9.8~17.3시간과 맞는다.
- 고치는 방향: 합계를 "H37 포함 6,300~10,500 에피소드"로 적고, 기존 방법 몫을 따로 적는다.

### MINOR-3. 보고에 경로의 범위 문장과 제안 팔이 본문으로 드러나지 않는다

- 파일과 줄: `scripts/gen3/analysis/g4_decide.py` 614행(`statement_scope`), 845~849행(`build_report`), 870~884행(`report_markdown`의 G2r 절). JSON 1225행(`g2r.futile_route.statement_scope`).
- 근거: JSON은 경로의 범위를 "development-set (val_v2) new-seed comparison of H37 (S3 RAH, modules L and B off) against the literature baselines; no claim about the Gen.3.8 modules"로 정하지만, 판정기 결과의 `statement_scope`는 경로와 무관하게 `개발 세트(val_v2) 새 시드 비교`다. 경로 보고 md의 절 제목은 `## G2r superiority 3칸 (개발 세트(val_v2) 새 시드 비교)`처럼 제안 팔을 적지 않는다(`route_report_out.txt`의 `md_sections`). 제안 팔 H37은 첫 줄 대괄호, JSON의 `route`와 `proposed_arm`, 검열 칸의 `c_H37` 열에만 나타난다. 모듈 요약은 "계산 안 함(G4 FAIL-FUTILE)"이라 모듈에 대한 주장은 없다.
- 고치는 방향: 경로일 때 `statement_scope`를 JSON 문장으로 내거나, 첫 세 줄 다음에 "경로 g2r_h37: 제안 팔 H37(모듈 L, B 꺼짐), Gen.3.8 모듈에 대한 주장 없음" 한 줄을 넣고, G2r 절 제목에 "H37 대 기준선"을 붙인다.

### MINOR-4. 갈래 선택에 쓰인 정보의 공개가 불완전하다

- 파일과 줄: JSON 36행(`amendment.v1.3.timing`), md 576행(15절 결정 8), 조정 기록 문서 76행(7절 1항).
- 근거: `timing`은 "the tune_a futility result was known when the PI chose the branch"만 적는다. 연구 책임자가 승인한 의장 권고(기록 문서 7절 1항)는 "4절 조정 자료에서 H37의 전체 평균(0.917)은 기존 방법 네 종(1.088~1.346)보다 작다(판정 아님)"를 근거로 든다. 9.7절은 "돌릴지 연구 책임자가 정한다"만 정하고 기준을 두지 않았으므로, H37에 유리한 조정 기술 통계를 본 뒤 G2r을 돌리기로 한 셈이다. 평가 자료(val_v2 30장, 새 시드 5~9)는 조정 자료(train_v2 6장, 시드 0, 1)와 겹치지 않으므로 G2r 검정의 오류율 자체는 영향받지 않는다.
- 고치는 방향: `timing`과 결정 8에 "권고는 조정 자료의 H37 대 기존 방법 기술 점수도 근거로 들었다"를 적고, G2r 결과는 PASS와 FAIL에 관계없이 9.7절 표의 G2r 행대로 보고한다는 문장을 더한다.

### MINOR-5. 시험이 확인하지 않는 경우

- 파일과 줄: `tests/gen3/test_g4_decide.py` 622~646행(641행), 649~665행. `tests/gen3/test_benchmark_s4.py` 105~145행, 518행 이후.
- 근거: 경로의 `judge` 시험(641행)은 `read_records`를 행을 돌려주는 함수로 바꿔 두므로 "종료 기록 전에 행을 읽지 않음"을 직접 확인하지 않는다(전체 경로 시험 658행은 호출되면 실패하는 함수를 쓴다). 감사 스크립트로는 두 경로 모두 종료 전 읽기 횟수 0을 확인했다(`judge_new_FAIL-FUTILE`의 `reads_before_end` 0). 다음 경우는 시험에 없다: `when`과 `route` 어긋남(시험은 `proposed_arm`만), 불리언이 아닌 `enabled`(`"true"`, 1), `judge_records`의 새 동작(상태 없음이나 INVALID면 FAIL-FREEZE, 695~697행), 경로와 봉인 출력 경로, 실행 가능한 기존 방법이 없는 경로 계획, 경로 판정의 `report_markdown`, G2r 칸 전체가 H38 자리에 H37을 넣은 것과 같은지(시험은 칸 수와 비 하나만 본다). 이 경우들은 감사 스크립트로 모두 기대대로 동작함을 확인했다.
- 고치는 방향: 위 경우를 시험으로 옮기고, 경로의 종료 전 시험은 호출되면 실패하는 `read_records`로 바꾼다.

### NOTE-1. 실행 가능한 기존 방법이 없을 때의 경로 계획

- 파일과 줄: `scripts/gen3/benchmark_s4_queue.py` 128~133행.
- 근거: 상태 FAIL-FUTILE이고 기존 방법 넷이 모두 실행 불가면 계획은 H37 하나(2,100 에피소드)다(`layout_route_all_infeasible`). 이때 G2r은 통계 없이 FAIL(FAIL-INFEAS)이므로 평가가 판정에 보태는 것이 없다.
- 방향: 이 경우 계획을 거부하거나 연구 책임자 확인을 받도록 한다.

### NOTE-2. `judge_records`의 "평가 경로 없음이면 FAIL-FREEZE"는 비정상 상태에서만 동작을 바꾼다

- 파일과 줄: `scripts/gen3/analysis/g4_decide.py` 695~697행.
- 근거: 옛 판은 `selected`가 빈 사전이거나 상태가 INVALID여도 판정했고, 빈 사전이면 기존 방법 넷을 모두 실행 가능으로 보아 합성 통과 행에서 세 관문이 PASS였다. 새 판은 세 관문 FAIL-FREEZE다(`judge_records_status_none_empty_selected`, `judge_records_status_INVALID`). `selected`가 null이면 두 판 모두 FAIL-FREEZE이고 새 판이 오류 한 줄을 더한다. `select --write`는 INVALID를 쓰지 않으므로(`benchmark_s4_tune.py` 637~641행) 정상 경로(SELECTED)의 판정은 바뀌지 않는다. 더 엄격해진 수정이다.

### NOTE-3. 결과와 보고 JSON의 새 키

- 근거: 전체 경로에서도 `decide`와 `judge_records` 결과에 `route`("full"), G2r에 `proposed_arm`("H38")이 생기고 보고 JSON에 `route`가 생긴다. 판정 값과 첫 줄은 같다. 노트북 읽기 함수는 `first_lines`와 `module_summary`만 읽는다(`sim2d_gen3/nbtools/studies.py` 2267~2315행).

### NOTE-4. md 3행 상태 표지

- 근거: 제목은 v1.3인데 3행 굵은 상태 표지는 "1단계 동결(v1.1), 개정 v1.2(2026-12-12)"다. v1.3 설명은 같은 문단 끝에 붙어 있다.
- 방향: 상태 표지에 "개정 v1.3(2026-12-15)"을 더한다.

### NOTE-5. 감사 뒤 평가 동결은 절차 규칙이고 도구 파일은 해시 밖이다

- 근거: md 477행은 "평가 동결과 평가 시작은 이 개정의 독립 감사 PASS 뒤"라고 하지만 `freeze-values --stage eval --write`(`benchmark_s4_queue.py` 303~304행)는 JSON `amendment.v1.3.audit_status`를 보지 않는다. 세 도구 파일은 동결 해시 밖이라(항목 7) 평가 동결과 판정에 쓴 도구의 커밋은 해시로 고정되지 않는다. 평가 계획은 `plan_id`와 계획 해시로 고정된다. S3와 같은 설계다.
- 방향: 평가 동결 커밋과 판정 보고에 도구 커밋(감사 대상 `643e427` 또는 그 뒤 수정 커밋)을 적는다.

### NOTE-6. G2r FAIL-INFEAS 가능성(규칙은 바뀌지 않음)

- 근거: 조정 기록 문서 2절에서 DC(교환 완료율 0.027)와 SH(0.339)는 첫 설정이 실행 불가였다. tune_b 뒤에도 하나라도 실행 불가면 9.5절과 S2 명세 12.3절대로 G2r은 H37의 성능과 관계없이 FAIL(FAIL-INFEAS)이고 개별 우위 문장은 없다(`route_dc_infeasible`에서 확인). v1.3은 이 규칙을 바꾸지 않았다. 평가 10~17시간을 쓰기 전에 연구 책임자가 알고 있어야 할 사실이다.

## 항목별 확인

1. 경로 켜짐 조건: `eval_route`는 상태 SELECTED면 `full`, 상태 FAIL-FUTILE이고 `enabled is True`이며 `proposed_arm`, `when`, `route`가 도구 상수와 같을 때만 `g2r_h37`, 그 밖은 None이다. 21가지 조합(FAIL-INFEAS, FAIL-REGRESS, INVALID, 상태 없음, 선택 없음, 경로 끔, `"true"`와 1, 세 필드 어긋남, 경로 항목 없음)에서 None이면 평가 계획이 QueueError로 거부되고, SELECTED는 경로 사양이 어긋나도 `full`이다(`compare_layout_out.json`의 `route_cases`). 경로 사양 어긋남의 판정기 실패 코드는 MINOR-1이다.
2. 전체 경로 무변경: SELECTED 합성 선택값 다섯 가지와 건조 실행의 평가 계획(조각, 사용자 정의 조건, 우선순위, 필수 여부, 시드, 예상 시간)이 `ef7f481`과 같고, 539조각의 `plan_id`와 계획 해시도 같다. `decide` 11가지, `judge_records` 정상 상태 10가지의 결과와 보고 문자열이 새 키를 빼면 같다. "상태 없음이면 FAIL-FREEZE"는 SELECTED 경로를 바꾸지 않고 비정상 상태에서만 동작한다(NOTE-2).
3. H37 경로의 평가 계획: 팔은 H37과 SELECTED인 기존 방법뿐이고(DC, SH를 뺀 경우 H37, MB, MO), H37의 7개 조건 사전과 105조각의 `plan_id`가 전체 계획의 해당 조각과 같으며 `share_options`에 `mod_loss`, `mod_budget`, `loss_phi_hi`, `budget_beta`, `loss_unlatch`가 없다(`loss_unlatch` 거짓 선택에서도 같음). val_v2 30장, 시드 5~9, R1과 R1+AB, 모두 우선순위 1 필수, 팔과 조건마다 300 에피소드다.
4. G2r 판정: 경로의 G2r 칸 전체(우위 4, 무해 84, 검열 56, 지식 84, 기준선 검열 56, 교환), 문턱, 실패 코드, 개별 문장 Holm, 보조 가설 8칸 Holm이 같은 값의 H38 판정과 같다. 실행 불가 기준선은 FAIL-INFEAS, 개별 문장 없음, 보조 가설에서 p 1.0 자리 유지로 전체 경로와 같다. 입력 완전성은 `required_arms`가 G4, G3r에 빈 목록, G2r에 H37과 실행 가능한 기존 방법만 둔다(H37 행 하나 결측이면 G2r만 FAIL-DATA, G4 앞 단계 FAIL-VALUE는 FAIL-FUTILE로 대체됨을 확인).
5. G4와 G3r 보고: 경로에서 두 관문은 통계 없이 `FAIL (FAIL-FUTILE)`이고, 앞 단계 동결 문제, 사양 칸 수 어긋남, H37 단위의 계획 ID 어긋남, 봉인 출력 경로, 봉인 행에서 `FAIL (FAIL-FREEZE, FAIL-FUTILE)`이 된다. 첫 줄은 `G4: FAIL (FAIL-FUTILE) [평가 안 함, 9.7절; 개발 세트(val_v2) 새 시드 비교]`, `G2r: ... [제안 팔 H37, 9.7절 경로(v1.3); 개발 세트(val_v2) 새 시드 비교]`로 9.6절 형식과 md 475행 문구를 따른다. 전체 경로의 첫 줄은 옛 판과 같다.
6. 열람 규칙: 경로에서도 `judge`는 `queue_state.json`의 `ended`가 참이 아니면 RuntimeError로 거부하고, 감사 스크립트의 읽기 횟수는 종료 전 0이다. 봉인 이름의 출력 경로는 행을 읽지 않고(읽기 0) FAIL-FREEZE다. `eval_layout`의 `refuse_sealed(ev["split"])`과 `_out()`의 거부는 바뀌지 않았다.
7. 동결 해시 범위: 세 도구 파일은 `SOURCE_GLOBS`(8개 패턴, 62개 파일)와 `ARM_SOURCE_FILES`(13개 파일) 밖이다. 지금 작업 트리의 `code_hashes()`는 harness `8327dce0...`, source `e009dfd9...`, arm source `c00385cf...`로 JSON `phase2_freeze`와 같고 `source_problems`는 빈 목록이다. 작업 트리에서 고쳐진 노트북, `scripts/gen1/cells_visualize.py`, `docs/research/index/004_TASK_LOG.md`는 해시 범위 밖이다. `phase2_freeze` 값은 `ef7f481`과 같다(현재 `selected`는 null).
8. 문서와 코드의 일치: md 9.7절 v1.3 문단, 13절, 15절 결정 8, 16절 v1.3 행, JSON `g2r.futile_route`, `g4.input_completeness.G2r_futile_route`, `amendment.v1.3`, 결정 항목이 코드 동작과 맞는다. 사양 JSON에서 v1.3 새 키(`amendment.v1.3`, `docs.tune_a_futility`, `g2r.futile_route`, `scale.futile_route`, `g4.input_completeness.G2r_futile_route`, 결정 항목 하나, `version`)를 빼면 `ef7f481`의 JSON과 완전히 같아 판정 칸, 문턱, 표본, 조정 격자를 바꾸지 않았다는 주장은 사실이다. 판정기의 문턱 상수와 실패 코드 순서도 바뀌지 않았다. 문구 차이는 MINOR-2, MINOR-3, NOTE-4다.
9. 방법론: 9.7절 표 G4 FAIL 행이 FAIL-FUTILE 뒤 "H37을 제안 팔로 하는 G2r만 돌릴지"를 연구 책임자에게 미리 맡겼으므로 이 갈래는 미리 정한 범위 안이다. G4는 다시 계산하지 않고, G2r 칸과 문턱은 그대로이며, 평가 자료는 아직 쓰지 않은 새 시드라 "같은 자료로 문턱이나 칸을 바꿔 다시 판정하지 않는다"를 어기는 곳은 찾지 못했다. md 475행과 JSON `statement_scope`가 Gen.3.8 모듈에 대한 주장을 막고, 판정기도 경로에서 요인 효과 표를 내지 않으며 모듈 요약을 "계산 안 함"으로 둔다. 결정 근거 공개는 MINOR-4, 보고 본문의 범위 문장은 MINOR-3이다.
10. 시험: 두 파일 68개가 통과했다(213.10초). 새 시험은 경로 켜짐과 꺼짐, 다른 중단 상태의 거부, `proposed_arm` 어긋남, 경로 계획의 팔과 에피소드 수, H37 조건의 동일성과 모듈 키 부재, 경로 판정의 코드와 첫 줄, 실행 불가 기준선, 원 행 판정과 종료 전 거부를 확인한다. 빠진 경우는 MINOR-5다.

## 미확인

- 연구 책임자의 2026-12-15 승인은 md 15절 결정 8과 JSON 결정 항목의 기록으로만 확인했다. 별도 승인 기록은 보지 않았다.
- 실제 tune_b 결과로 `select --write`가 FAIL-FUTILE 기록을 쓰고 `freeze-values --stage eval`이 경로 계획을 동결하는 실제 실행은 돌리지 않았다(tune_b가 진행 중이고 결과를 열지 않는 규칙 때문). 합성 선택값과 시험의 합성 기록으로만 확인했다.
- 13절의 에피소드 시간은 S3 표의 가정값이며 이 감사에서 측정하지 않았다.
