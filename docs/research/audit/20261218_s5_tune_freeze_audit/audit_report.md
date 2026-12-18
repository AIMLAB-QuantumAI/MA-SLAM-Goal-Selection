판정: PASS (BLOCKER 0, MAJOR 0, MINOR 2, NOTE 8)

# S5 조정 동결 전 독립 감사 보고 (2026-12-18)

- 의뢰서: `C:\Users\kylhs\AppData\Roaming\orca\chat-scratch\0c1be7f56da466a9acbccfd57cef8e96\s5_tune_freeze_20261218\audit_spec_s5_tune_freeze.md`
- 저장소: `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`, 브랜치 `2d-simul-project`, HEAD `ee41547`. 감사 대상은 미커밋 S5 변경 다섯 파일(`scripts/gen3/benchmark_s5_tune.py`, `scripts/gen3/benchmark_s5_queue.py`, `docs/research/proposal/20261215_s5_plan_tuning.json`, `tests/gen3/test_s5_tune.py`, `tests/gen3/test_s5_queue.py`)이다.
- 열지 않은 것: 조정, 평가, 파일럿의 행 파일과 측정 보조 파일, 봉인 분할 지도, `outputs/gen3/s4_eval_*`. 시뮬레이션, 대기열 실행, `freeze-values --write`는 하지 않았다. 동결 쓰기는 `prepare_phase2`로 메모리 안에서만 흉내 냈고 파일은 그대로임을 바이트 비교로 확인했다.
- 감사 폴더에는 이 보고서와 `dryrun.json`만 남겼다. 시험과 미리 계산에 쓴 임시 하위 폴더(`tmp_out`, `tmp_numba`, `tmp_pytest_*`)는 끝난 뒤 지웠다.

## 요약

파일럿 (b)의 결정 `keep_period_2`(주기 {5, 2}, 단위 상한 4096)는 사양 JSON에 기록된 표에 규칙 함수를 다시 적용해도 같은 결과가 나온다. 첫 단계는 `period_fallback`(r 최댓값 2.385, 상한 하향 단계 건너뜀), 재측정 단계는 `keep_period_2`(r 최댓값 1.227)이다. 이전 계획과 새 계획의 차이는 IK 후보 9개의 `period_s`(1에서 2), 최상위 `ik_periods`, IK `axes` 설명의 11칸뿐이고 사전등록 v0.2.3 (6)이 허용한 범위다. 바뀐 파일은 동결 소스 해시 범위와 회귀 기록 밖이며 소스 해시 범위의 64개 파일은 회귀 커밋 `8a81b03` 이후 바뀌지 않았다. 조정 동결 미리 계산은 113조각(tune_a 11, tune_b 102), 791조건, F1 일정 150개를 내고 모두 의뢰서의 기대와 맞는다. S5 시험 여덟 파일 151개가 통과했고 바뀐 시험에서 약해진 단언은 없다. 조정 동결을 막을 결함은 찾지 못했다. MINOR 두 건은 기록의 공백이며 동결 쓰기 전에 처리하기를 권한다.

## 지적 사항

### MINOR

**M1. 계획 재생성과 도구 변경이 개정 이력에 아직 기록되지 않았다**
- 근거: `docs/research/proposal/20261215_s5_prereg.md:279`(12절 IK 행 끝 문장 "조정 동결 전에 다시 만든다"), `:320`(14절 마지막 행, 같은 미래형), `:264`(구현 오류 수정은 개정 이력에 커밋 해시와 한 줄 설명으로 적는다), `scripts/gen3/benchmark_s5_tune.py:49-51`(PLAN_SHA256 갱신), `:213-216`(IK axes 설명 수정), `:240-254`와 `:746-758`(`pilot_b_choice`, `--from-pilot-b`).
- 무엇이 문제인가: 계획은 이미 다시 썼고 해시 상수도 `a5c92a54…`로 바뀌었는데 사전등록 md 12절과 14절, JSON `change_log`에는 아직 "다시 만든다"만 있다. axes 설명 수정(대체 격자인데 [5, 1]을 적던 것)은 11절 정의상 구현 오류 수정이라 커밋 해시와 한 줄 설명을 이력에 남겨야 한다. 다섯 파일은 미커밋 상태다.
- 고치는 방법: 다섯 파일을 작업 트리의 무관한 변경(N1)과 분리해 먼저 커밋한다. 14절과 JSON `change_log`(가린 칸)에 한 행을 더한다. 이전 해시 `e05ed1a3…`, 새 해시 `a5c92a54…`, 바뀐 칸(IK 후보 9개 `period_s` 1에서 2, `ik_periods`, IK `axes`), 도구 추가(`pilot_b_choice`, `plan --write --from-pilot-b`), axes 설명 수정(읽는 도구 없음), 커밋 해시를 적는다. 12절 279행 끝 문장도 "다시 만들었다(해시, 커밋)"로 고친다. 그 커밋에서 `freeze-values --stage tune --write`를 실행한다.

**M2. 파일럿 (b) 합친 보고의 원 행 해시와 첫 단계 판정이 사양 JSON에 없다**
- 근거: `scripts/gen3/benchmark_s5_queue.py:1530-1537`(앞 폴더와 이번 폴더의 측정을 합쳐 표를 만든다), `:1547`(`rows_sha256`은 이번 폴더 바이트만의 해시), `docs/research/proposal/20261215_s5_prereg.json:2629`(`tables.max_w` 781), `:2660`(`rows_sha256` `606e3340…`, 재측정 폴더), `docs/research/proposal/20261215_s5_prereg.md:74`(4절 "보고표에는 원 행 파일의 SHA-256을 함께 적는다"), `:279`(첫 측정 최대 W 439, 첫 측정 원 행 해시 `5a346761…`).
- 무엇이 문제인가: `phase2_freeze.pilot_reports.b`의 표에는 첫 측정 폴더의 c0.5_p5, c0.5_p1, c1.0_p5, c1.0_p1, KF00 값이 들어 있으나 그 원 행 해시는 JSON에 없고 md 12절에만 있다. 첫 단계 판정 기록(`period_fallback`, `skipped_cap_step`)도 `--replace`로 덮여 md에만 남았다. JSON의 `max_w` 781은 두 측정을 합친 최댓값이라 md의 439와 숫자가 다르다. 판정 자체는 영향이 없다. 합친 표로 첫 단계 규칙을 다시 돌리면 같은 `period_fallback`이 나오고, 합친 최댓값 781이 첫 측정 최댓값의 상한이므로 1,024 이하 조건도 성립한다. 조정 동결이 `pilot_reports_sha256`으로 이 칸을 묶으면 그 뒤에는 고칠 수 없다.
- 고치는 방법: 위상 0인 지금 둘 중 하나를 한다. (가) 보고 도구가 합친 폴더마다 `rows_sha256`을 목록으로 싣고 첫 단계 판정을 함께 싣도록 고친 뒤 `report --pilot b --merge … --write --replace`로 다시 쓴다(행은 도구만 읽는다). 이 경로(after_period2와 `--merge`)의 시험도 더한다. 지금 시험 `tests/gen3/test_s5_queue.py:653-656`은 after_cap 합치기만 본다. (나) 도구를 고치지 않으면 md 12절 279행에 "JSON의 `max_w` 781은 두 측정을 합친 값이고 첫 측정만의 값은 439, 첫 측정 원 행 해시는 `5a346761…`로 JSON에 없다"를 적어 둔다.

### NOTE

**N1. 작업 트리에 S5와 무관한 미커밋 변경이 많다**
- 근거: `git status`(notebooks 4개, `scripts/gen1/cells_visualize.py`, `scripts/gen3/cells_benchmark.py`, `cells_mockup.py`, `make_s3_replay.py`, `simulate_gen38.py`, `sim2d_gen3/nbtools/` 5개, `tests/gen3/test_role_notebooks.py`, 미추적 `tests/gen3/test_nbtools_simcache.py`, `outputs.zip`).
- 확인: 모두 `SOURCE_GLOBS`(`scripts/gen3/benchmark_s3_queue.py:52-53`, pathlib 비재귀 glob이라 `sim2d_gen3/nbtools/`는 범위 밖) 밖이다. 계획 생성 경로가 쓰는 `nbtools/benchmark.py`는 바뀌지 않았고 `nbtools/common.py`는 추가만 있으며 `nbtools/simulate.py`의 변경은 그림 함수뿐이라 `suite_ids`가 그대로다. 미리 계산 값에 영향이 없다.
- 권고: 동결 커밋에 섞지 않는다. M1의 S5 커밋과 동결 커밋은 이 변경들과 따로 만든다.

**N2. 회귀 기록 `new_sources`가 새 기준선 소스를 묶지 않는다**
- 근거: `scripts/gen3/benchmark_s5_queue.py:659-672`, `docs/research/proposal/20261215_s5_prereg.json:2677`.
- 확인: `new_sources` 42개에는 `share_baselines/kang.py`, `iknap.py`, `arm.py`, `no_map.py`, `sim2d_gen3/baselines.py`, `scripts/gen3/run_benchmark.py` 등 `SOURCE_GLOBS` 22개 파일이 없다(회귀가 옛 팔만 불러서다). 그래서 `check_regress`는 이 파일을 대조하지 않는다. 이번에는 `SOURCE_GLOBS` 64개 파일 전부를 `git show 8a81b03:<파일>`과 `HEAD`에 대조해 차이가 0임을 확인했으므로 영향이 없다. 조정 동결이 `source_sha256`(`b5e057e8…`)으로 이 파일들을 묶는다.

**N3. 사양 JSON과 md 6절의 IK 격자는 {5, 1}로 남는다**
- 근거: `docs/research/proposal/20261215_s5_prereg.json:391-405`(`tuning.grids.IK.order`의 `period_s` [5, 1]), `docs/research/proposal/20261215_s5_prereg.md:92`.
- 확인: 이 칸은 가린 칸이 아니라 바꾸면 규칙 변경이므로 그대로 두는 것이 맞다. S5 도구는 이 칸을 읽지 않는다(`regress_gen39.py:85`는 P5 격자만 읽는다). 실효 격자 {5, 2}는 `pilot_reports.b.effective`와 계획 파일에만 있으므로 결과 문서에 대체 사실과 근거(12절)를 함께 적는다.

**N4. 재측정 비 r의 분모는 첫 측정 실행의 KF00 시간이다**
- 근거: `scripts/gen3/benchmark_s5_queue.py:1531-1537`, 명세 `20261215_s5_baseline_fidelity_spec.md:595`(KF 기준 재사용).
- 확인: 명세가 정한 재사용이고 r 최댓값 1.227은 기준 2.0과 여유가 커서 판정은 실행 사이 부하 차이에 견고하다. 다만 period 2의 c 1.0 시간(46.2초)이 period 5(50.0초, 첫 실행)보다 짧은 것은 실행 사이 부하 차이일 수 있으므로 평가 시간 T 계산에 쓸 때 이 점을 보고에 적는다.

**N5. `check_pilots`는 결정 값을 다시 계산하지 않는다**
- 근거: `scripts/gen3/benchmark_s5_queue.py:599-611`.
- 확인: `effective`가 있고 계획과 같으면 통과한다. 계획은 같은 `effective`에서 만들었으므로 이 대조만으로는 동어반복에 가깝다. 이번 감사는 JSON 표에 `ik_period_rule`을 다시 적용해 결정이 규칙의 출력임을 따로 확인했다. 보강안: `check_pilots`에서 `tables`로 규칙을 다시 돌려 `decision.periods`와 `effective`가 같은지 본다.

**N6. `plan` 명령의 사용상 함정**
- 근거: `scripts/gen3/benchmark_s5_tune.py:746-770`, `:248`.
- 확인: `plan --from-pilot-b`만 주면 조용히 무시하고 검사만 한다(직접 실행해 PASS 출력을 확인). `--from-pilot-b` 없이 `plan --write`를 하면 기본 {5, 1} 계획으로 덮어쓴다(해시 상수와 달라져 `load_plan`이 막기는 한다). `pilot_b_choice`는 주기를 정수로 바꾸지 않아 [5.0, 2.0] 같은 값이 들어오면 해시가 다른 계획이 만들어질 수 있다(지금 값은 정수라 영향 없음). CLI 경로 자체의 시험은 없고 `test_s5_plan_sha256_matches_regenerated_plan`이 같은 계산(`pilot_b_choice`, `build_plan`, `plan_text`)을 재현한다. 보강안: `--from-pilot-b`에 `--write`를 요구하고, 파일럿 (b) 결정이 있으면 플래그 없는 `--write`를 거부하며, 주기를 `int`로 바꾼다.

**N7. 사전등록 md의 상태 문구가 낡았다**
- 근거: `docs/research/proposal/20261215_s5_prereg.md:1-3`(v0.2.1 0단계 초안, 파일럿 아직 없음), `:288`(12절 봉인 세트 행이 10절 `:245`의 결정과 기록 시각을 반영하지 않음), `:254`(11절 5단계 "12절을 채우고").
- 확인: 12절의 DC와 SH 포함, MB와 MO 설정, 축소 결과, 시드 확인은 도구 설계상 평가 동결 때 채우는 칸이다(`benchmark_s5_queue.py:878-910`). 동결 커밋 때 머리말 상태와 288행을 갱신하고 "평가 동결 때 채움"인 행을 구분해 적어 두면 감사 추적이 쉽다.

**N8. F1 일정표는 NumPy 2.4.6으로 만든다**
- 근거: `scripts/gen3/eval_suite.py:511-524`, `benchmark_s5_queue.py:863-875`.
- 확인: 평가 동결이 같은 환경에서 일정표를 다시 만들어 대조하므로 동결 쪽은 막혀 있다. 평가 에피소드를 다른 환경(예: WSL)에서 돌리면 그 환경의 NumPy가 같은 `default_rng(...).choice` 결과를 내는지 미리 확인한다. 다르면 판정 도구의 일정 대조에서 FAIL-DATA가 된다.

## 확인 항목별 기록

**1. 규칙 출력의 정확성**
- 읽은 것: 사전등록 md 103행(6절 (b))과 279행(12절), 320행(14절 기록), 사양 JSON `pilot.b_ik_time`(492행부터)과 `phase2_freeze.pilot_reports.b`(2504행부터 2660행), 명세 5.5절 (b) 표(`20261215_s5_baseline_fidelity_spec.md:588-597`)와 19항(764행), 도구 `ik_time_tables`, `ik_period_rule`(`benchmark_s5_tune.py:533-595`), 보고 함수 `pilot_report`(`benchmark_s5_queue.py:1522-1547`).
- 실행한 것: JSON의 `tables.r`, `tables.max_w`에 `ik_period_rule`을 initial과 after_period2로 다시 적용했다. initial은 `period_fallback`(r_max 2.3854, c0.5_p1 cluttered_degraded, 건너뜀 참, 주기 [5, 2]), after_period2는 `keep_period_2`(r_max 1.2275, c0.5_p2 wifi5_office)로 기록된 `decision`과 같다. 설정별 최댓값은 c1.0_p1 1.911, c0.5_p2 1.227, c1.0_p2 1.218이다. 합친 `max_w` 781은 1,024 이하라 상한 하향 단계 생략이 맞고, 합친 값이 첫 측정 값의 상한이므로 md의 439와도 모순이 없다(M2). `effective`는 {5, 2}와 4096이고 `ik_s_by_period`(5: 49.98초, 2: 46.22초, 1: 60.62초)는 md 280행과 같다. md 103행, JSON 규칙 문장, 명세 5.5절 (b), 19항의 규칙 문장(문턱 2.0, W가 1,024를 넘을 때만 1단계, 다음 {5, 2}, 대체 뒤 재측정)은 서로 같다.

**2. 계획 차이**
- 실행한 것: 이전 사본(`20261215_s5_plan_tuning.before_p52.json`), `git show HEAD:` 계획, 새 계획을 줄바꿈 정규화 해시와 필드 단위 재귀 비교로 대조했다. 이전 사본과 HEAD는 같은 `e05ed1a3…`, 새 계획은 `a5c92a54…`로 `PLAN_SHA256` 상수와 같다. 차이는 정확히 11칸이다. `/ik_periods[1]` 1에서 2, `/methods/IK/axes[1][1][1]` 1에서 2, IK 후보 인덱스 3, 4, 5, 9, 10, 11, 15, 16, 17(IK03~05, IK09~11, IK15~17)의 `period_s` 1에서 2. 나머지(후보 이름과 순서, c와 묶음, 고정 옵션의 C3 값, `ik_dp_max_units` 4096, 실행 63회와 5,292 에피소드, 조정 지도, 전송, IK-B 파생 설명)는 같다. `benchmark_s5_tune.py plan`(검사 모드)은 새 파일에 PASS, 이전 사본에 해시 불일치 FAIL을 냈다.
- 판단: v0.2.3 (6)(md 316행)은 파일럿 (b)가 주기 대안을 고르면 계획 JSON을 다시 쓰고 `PLAN_SHA256`을 바꾸라고 정한다. 바뀐 칸은 그 대안이 정하는 값과 그 설명뿐이라 허용 범위 안이다. axes 설명은 어느 도구도 읽지 않음을 grep으로 확인했고 `check_plan`이 계획과 코드의 재구성을 통째로 비교하므로 후보와 설명이 일치해야 통과한다.

**3. 동결 범위 영향**
- 읽은 것: `SOURCE_GLOBS`와 `source_digest`(`benchmark_s3_queue.py:52-53`, `:104-118`), `check_regress`와 `regress_source_changes`(`benchmark_s5_queue.py:630-672`), JSON `phase2_freeze.regress`.
- 실행한 것: `source_digest`로 범위 안 파일 64개 목록을 만들어 바뀐 다섯 파일이 없음을 확인했다. 64개 각각을 `git show 8a81b03:`과 `git show HEAD:`의 정규화 해시와 비교해 차이 0개, `new_sources` 42개 모두 지금 파일과 같음(불일치 0개)을 확인했다. 회귀 기록은 PASS, 기준 커밋 `9367e9d…`, 그림자 기준 참, 300 + 300이다. 회귀 기록의 `source_sha256`(`cf59b515…`)이 지금 소스 해시(`b5e057e8…`)와 다른 것은 회귀 도구가 불러온 파일만 해시하기 때문이라 문제가 아니다(`regress_gen39.py:426`). 0단계 회귀 PASS는 유효하다(N2 참조).

**4. 동결 미리 계산**
- 실행한 것: `benchmark_s5_queue.py freeze-values --stage tune --out <감사 폴더>\dryrun.json`(쓰기 없음, 3분 36초, 종료 코드 0). 출력은 harness `cb3d9db2…`, source `b5e057e8…`, arm source `b241c621…`, tuning plan `a5c92a54…`, `plans.tune` 113조각, `expect.tune` 791조건, 규칙 칸 4개다. 실행 전후 사양 JSON과 계획 파일의 SHA-256이 같았다.
- 조각: tune_a 11(CUR 1, H37 1, P5 3, KF, KT, IK 첫 설정 x T1과 TCP08 6), tune_b 102(KF, KT, IK 각 17 x 두 전송). 모든 조각이 시드 (0, 1), 정책 R1, 7조건, 고장 F0, 단위 14개다. 조건 791 = 113 x 7이고 `custom_conditions`와 `expect.tune.by_condition`이 각각 791개다. 봉인 분할 이름은 나타나지 않는다.
- 조정 지도: `plans.tune.maps` 6장이 S4 사전등록 `tuning.maps.ids`와 같고 계획 파일의 `maps.sha256`이 S4의 해시 6개와 같다(모두 공장 지도).
- 고정 옵션: KF, KT, IK의 조건 756개와 기대값 모두에 window 3, stall_floor_s 10.0, stall_kappa 2.0이 있고 KT에는 retry_s 20이 있다. IK 조건의 `period_s`는 5.0이 126개, 2.0이 126개이고 `ik_dp_max_units`는 넘기지 않는다(기본 4096). IK-B는 tune_c에서 따로 만들며 계획의 `IKB.fixed_options`에 C3 값이 있다. TCP08 조건 378개의 전송 값은 (1.0, 0.2, 10.0, 100.0)이다.
- F1 규칙 칸: `s_f` 16, 조건별 표 null, NumPy 2.4.6, 일정 150개. 파일럿 (c) 보고(단일 규칙, `s_f` 16, `pooled_s_f` 16, Q1 49, 67, 47로 모두 16보다 큼)와 같다. 일정 키는 S4 평가 지도 30장(공장, 물류, 사무실 각 10) x 시드 10~14와 정확히 같다. 4절 규칙(`sha256("s5-f1|v1|<지도>|<시드>|16")` 앞 8바이트 빅 엔디언으로 `default_rng`, `choice(16, 3, replace=False)`, 앞 둘 구동부 고장, 셋째 셧다운)을 하네스와 독립으로 다시 구현해 150개 전부를 대조했고 불일치 0개, 세 로봇은 모두 서로 다르다.
- 세 검사가 통과하는 이유. `check_pilots`: 보고 a, b, c, d가 있고 b의 `effective`({5, 2}, 4096)가 계획과 같다. 계획을 다시 쓰기 전에는 {5, 1}이라 실패했을 것이므로 우연한 통과가 아니고, 결정 값 자체는 항목 1에서 따로 검증했다(N5). `check_regress`: 기록 필드 네 가지가 상수와 같고 `new_sources` 42개가 모두 지금 파일과 같다(항목 3). `check_rules_commit`: `g5_decide.freeze_check`를 직접 돌려 지금 JSON과 규칙 커밋 `dc7559a…`의 JSON의 가린 해시가 둘 다 `35a28d3b…`이고 해석하지 못한 경로가 없음을 확인했다. 가린 경로에 `tuning.grids`는 없으므로 규칙 칸은 바뀌지 않았다.
- 동결 쓰기 흉내: `prepare_phase2(사양, dryrun 값, phase=1, rule_values=규칙 칸)`을 메모리에서 돌려 정규 배치 검사와 허용 경로 검사를 통과하고, 쓴 뒤의 사양도 가린 해시가 규칙 커밋과 같음을 확인했다. 파일은 바뀌지 않았다.

**5. 시험**
- 실행한 것: 저장소 폴더에서 `python -X utf8 -m pytest -q -p no:cacheprovider --basetemp <감사 폴더 임시>` 로 `tests/gen3/test_s5_common_hooks.py`, `test_s5_f1.py`, `test_s5_iknap.py`, `test_s5_judge.py`, `test_s5_kang.py`, `test_s5_queue.py`, `test_s5_regress.py`, `test_s5_tune.py`를 돌렸다(`PYTHONDONTWRITEBYTECODE=1`, `MA_SLAM_GEN3_OUT`과 `NUMBA_CACHE_DIR`은 감사 폴더 하위). 151 passed, 96.5초.
- 바뀐 시험 검토: `test_s5_tune.py:56-60`은 {5, 2} 격자와 함께 `ik_periods`와 axes 설명까지 단언해 강해졌다. `:459-467`은 `pilot_b_choice`가 ((5, 2), 4096)인지, 기본 격자 계획의 해시가 상수와 다른지를 더했다. `:470-481`은 새 거부 시험(결정 없음, 주기 [5, 3], 상한 2048, 상한 True)이다. `test_s5_queue.py:301-306`은 파일럿 (b) 첫 측정 배치를 {5, 1} 계획으로 명시해 같은 단언(5조각 70, 2조각 28, 라벨 다섯 개)을 유지했다. `:511-513`, `:1074`, `:1158`은 키 "1"을 "2"로 바꾼 것뿐이고, `:683`은 불일치 사례를 [5, 2]에서 [5, 1]로 바꿔 같은 거부를 본다. 단언을 빼거나 넓힌 곳은 없다. 공백은 after_period2 합치기 보고 경로(M2)와 CLI 경로(N6)의 직접 시험이 없다는 점이며 이번 변경 전부터의 공백이다.

**6. 그 밖의 결함 점검**
- 6절과 7절: 조정 지도, 시드, 7조건, F0, 전송 사전 선택(첫 설정만 두 전송), 새 기준선 18설정(19회), P5 β 3값, 실행 63회와 5,292 에피소드가 계획과 미리 계산에 그대로다. 주기 대체는 7절이 예상한 대체 격자(17설정이 세 목표 조건에서 묶음을 보낼 수 있다는 추정)와 같은 경우다.
- 8절과 11절: 조정 동결은 회귀 PASS, 파일럿 보고, 규칙 커밋 대조를 모두 요구하고 셋 다 실질적으로 통과한다. 11절 5단계의 커밋 절차는 M1로 처리한다.
- 9절 예산 시간: IK와 IK-B 시간은 고른 주기의 c 1.0 측정값을 쓰며(`eval_run_spec`, `benchmark_s5_queue.py:512-534`) {5, 2} 격자에서는 두 주기 값(50.0초, 46.2초)이 모두 있다. 둘 다 64초 가정보다 짧다. 조정 동결에는 영향이 없고 평가 동결에서 적용된다(N4).
- IK-B 파생: `ikb_options`(`benchmark_s5_tune.py:143-147`)는 IK가 고른 `period_s`와 `ik_bundle`, P5의 β, 계획의 상한, C3 값을 쓰며 이번 변경과 무관하게 규칙과 같다. 주기 2는 정책 스키마(`iknap.py:152`, 0 초과 600 이하 실수)에서 허용되고 풀이 시점은 `floor(t / period_s)` 경계다(`iknap.py:219-222`).
- 파일럿 (c) CUR 재사용: CUR 계획은 이번 변경과 무관하다.
- 막을 결함은 찾지 못했다.

## 실행한 명령 요약
- `git status`, `git diff`(다섯 파일과 `sim2d_gen3/nbtools/common.py`, `simulate.py`), `git log 8a81b03..HEAD`, `git show --stat`(6e7bb2e, 3a696db, 679bded, 57b4756).
- 표준 입력으로 넘긴 읽기 전용 파이썬 점검(`python -I -X utf8 -`): 계획 비교, 파일럿 (b) 규칙 재적용, 소스 범위와 회귀 파일 대조, `freeze_check`, dry run 분석, F1 일정 독립 재계산, `prepare_phase2` 흉내.
- `scripts/gen3/benchmark_s5_tune.py plan`(새 계획, 이전 사본, `--from-pilot-b`만 준 경우).
- `scripts/gen3/benchmark_s5_queue.py freeze-values --stage tune --out …\dryrun.json`.
- S5 시험 여덟 파일.
