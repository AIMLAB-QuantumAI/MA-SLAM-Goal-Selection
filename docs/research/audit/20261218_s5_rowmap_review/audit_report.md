판정: FAIL (수정 커밋 d024529 자체는 통과, 뒤 단계인 평가 동결과 판정에 BLOCKER 1건) / BLOCKER 1, MAJOR 0, MINOR 3, NOTE 4

# S5 조정 행 연결 수정(d024529) 독립 검토

## 범위와 방법

- 대상: `2d-simul-project` 브랜치 HEAD `d0245298113ca69f5491846fa51999c0ff567f16` ("Map S5 tuning rows to shard conditions by link profile").
- 읽은 코드
  - `scripts/gen3/benchmark_s5_queue.py`, `benchmark_s5_tune.py`
  - `benchmark_s3_queue.py`, `benchmark_s3_tune.py`, `benchmark_s4_tune.py`
  - `eval_suite.py`, `run_benchmark.py`
  - `analysis/g3_decide.py`, `analysis/g5_decide.py`
  - `sim2d_gen3/share_baselines/arm.py`
- 읽은 시험: `tests/gen3/test_s5_queue.py`, `test_s5_judge.py`, `test_s5_f1.py`.
- 조정·평가 결과 행 파일(`*.jsonl`)은 열지 않았다. 시뮬레이션과 노트북도 돌리지 않았다. 코드, 시험, 문서는 고치지 않았다.
- 실행한 시험: `tests/gen3/test_s5_queue.py` 하나, 26개 통과(82.61초).
- "추측"이라고 적은 곳은 코드로 끝까지 확인하지 못한 판단이다.

## 1. 수정 자체의 정확성 (결론: 맞다)

**행이 어느 조각의 것인지는 폴더 단위로 이미 정해진다.**
- `tuning_episodes`는 조각 하나만 든 보기(view)로 S3 `read_stage_rows`를 조각마다 따로 부르고, 돌아온 행에 그 조각을 붙인다(`benchmark_s5_queue.py:1212-1218`).
- `read_stage_rows`는 그 조각 폴더의 단위 파일만 읽는다. 단위 메타의 계획 ID, 하네스 해시, 지도 목록을 동결 값과 대조한다(`benchmark_s3_tune.py:515-537`).
- 행마다 그 단위 조건의 동결 기대값과 실효 설정을 비교한다(`benchmark_s3_tune.py:538-545`, `tune_settings_problem` 444-465). 여기에는 링크 해시, 규약 설정 해시, 공유 정책이 든 `conditions`가 포함된다.
- 따라서 수정 코드가 할 일은 "조각 안의 어느 조건인가"를 정하는 것뿐이다.

**같은 조각 안에서 프로필이 겹치는 경우.**
- 조각 조건 가운데 `custom[c]["profile"]`이 행의 `link_profile`과 같은 것을 고른다(`benchmark_s5_queue.py:1230`).
- 정확히 하나가 아니면(0개 또는 2개 이상) 문제로 남기고 그 행을 버린다(1231-1235). 안전한 쪽으로 실패한다.
- 조정 조각의 조건은 사전등록의 7개 조건에 하나씩 대응한다. 프로필도 7개가 서로 다르다. 그래서 지금 계획에서는 늘 정확히 하나가 고른다. `prof_cond` 역사전이 겹치지 않는다는 것이 근거다(1222).

**다른 조각의 행이 섞이는 경우.**
- 다른 조각의 계획 ID로 만든 단위면 메타 대조에서 걸린다(`benchmark_s3_tune.py:532-534`).
- 같은 링크의 다른 설정 행이 내용만 섞여 들어오면 팔 식별자 대조에서 걸린다(`benchmark_s5_queue.py:1237-1239`).
- 팔 식별자에는 공유 정책, 정규화한 공유 옵션, 규약 기록(`protocol_record`), 프로필, 프로필 해시, 소스가 들어간다(`sim2d_gen3/share_baselines/arm.py:41-42`, 100-104). 옵션이 다른 설정, 전송만 다른 설정(T1 대 TCP08)이 모두 구별된다.
- 시험도 이 경우를 다룬다. KF00_T1 행을 KF00_TCP08 조각에 섞으면 `row arm id differs`가 나온다(`tests/gen3/test_s5_queue.py:472-473`).

**전송만 다른 경우.**
- 규약 기록이 팔 식별자에 들어가므로 위와 같이 걸린다.
- 그 전에 `read_stage_rows`의 규약 설정 해시 대조에서도 걸린다(`benchmark_s3_tune.py:540`).

**S3, S4와의 비교.**
- S3 `collect`(`benchmark_s3_tune.py:257-292`)와 S4 `collect`(`benchmark_s4_tune.py:241-284`)는 행 전체를 한 표에서 찾는다. 키는 (조건, 팔 식별자, `protocol_params` 키)이다.
- S4는 설정 사이에 키가 겹치면 예외를 낸다(`benchmark_s4_tune.py:249-250`).
- 두 도구 모두 행의 `link_profile`을 사전등록 조건 이름으로 바꿔 쓴다. 행의 `condition` 칸은 읽지 않는다(`benchmark_s3_tune.py:261`, 277 / `benchmark_s4_tune.py:251`, 264).
- S5 수정은 조각 폴더로 설정을 정한 뒤 팔이 같은지 확인한다. 행을 설정에 연결하는 데는 S3, S4와 같거나 더 엄격하다.
- S5는 `protocol_params` 키를 따로 비교하지 않는다. 다만 매개변수가 다르면 규약 기록과 규약 설정 해시가 달라지므로 위 두 대조가 잡는다. 이 판단은 규약 기록에 매개변수가 모두 들어간다는 전제를 둔다(추측, `transport.protocol_record`의 필드 목록은 끝까지 대조하지 않았다).

**에피소드 키.**
- `k3 = (prof_cond[link_profile], map_id, seed)`(`benchmark_s5_queue.py:1250`)는 S3, S4의 키 모양과 같다.
- 무익 검사에서 S4 쪽 에피소드와 키가 맞는 근거가 이것이다.

## 2. 지적

### B1 [BLOCKER] F1 평가 기대값의 `fault_config_sha256`이 F0 값으로 동결된다

**위치**
- 기대값 생성: `scripts/gen3/benchmark_s3_queue.py:230`, `:247`, `:272`
- S5 래퍼: `scripts/gen3/benchmark_s5_queue.py:469-477`, `:480-489`, `:946-948`
- 실제 행: `scripts/gen3/eval_suite.py:415`, `:492-493`
- 판정: `scripts/gen3/analysis/g3_decide.py:195-198`, `scripts/gen3/analysis/g5_decide.py:823-830`, `:927-934`, `:976-978`

**무엇이 문제인가**
- S5 `expectations`(480-489)는 `run_benchmark.unit_args`만 `f1_unit_args`로 감싼다(469-477). 그래서 F1 조각에서는 `args.faults = "f1"`과 `args.fault_s_f`가 들어간다.
- 그런데 조건 값을 만드는 S3 `expectations`는 `h.episode_conditions(env, int(args.horizon))`을 `fault_spec` 없이 부른다(`benchmark_s3_queue.py:247`). 이렇게 부르면 `fault_config_sha256`이 F0 식 `_digest(_config_dict(env.fault_config))`로 계산된다(`eval_suite.py:492`).
- 실제 F1 행은 하네스가 `episode_conditions(env, horizon, fault_spec=fault_spec)`로 만들므로 `_digest({"f1": fault_spec})`를 담는다(`eval_suite.py:415`, 493).
- 두 값이 다르다는 것은 기존 시험이 이미 단정한다(`tests/gen3/test_s5_f1.py:315-316`).
- 모든 조건의 기대값이 같은 F0 값이 되므로 S3 인수분해에서 이 키는 `conditions_common`에 들어간다(`benchmark_s3_queue.py:272`).

**실제 행에서 어떻게 드러나는가**
- 평가 동결 `freeze_values(stage="eval")`가 이 기대값을 `expect.eval`로 적는다(`benchmark_s5_queue.py:946`, 948).
- 평가가 끝난 뒤 판정기 `judge`가 행을 읽어 `judge_records`에 넘긴다(`g5_decide.py:1012-1014`). 기본 행 대조는 `default_row_check`이다(823-830).
- 그 안의 `G3.settings_problem`이 F1 행마다 `effective conditions differ from s3_expect: ['fault_config_sha256']`를 돌려준다(`g3_decide.py:195-198`).
- 이 사유는 FAIL-FREEZE로 기록된다(`g5_decide.py:976-978`). FAIL-FREEZE는 칸 층과 관계없이 모든 관문에 붙는다(933).
- 결과: F1 3칸의 행 전부 때문에 G5와 G5F가 모두 FAIL-FREEZE가 된다. F0 행은 기대값과 맞아 이 문제가 없다.
- 평가 대기열 전체를 돌린 뒤에야 드러난다. 동결된 `expect.eval`을 그때 고치면 사후 변경이 된다.

**왜 지금까지 걸리지 않았나**
- 평가 동결 쓰기 전 검사 `judge_freeze_problems`(`benchmark_s5_queue.py:1003-1019`)는 행과 기대값을 대조하지 않는다. 보는 것은 위상, 계획 해시, 일정표, 비교 집합, 무익 값뿐이다.
- 평가 실행 `cmd_run`(`benchmark_s3_queue.py:445-538`)은 행을 검사하지 않는다.
- F1 기대값 시험(`tests/gen3/test_s5_queue.py:328-348`)은 조건 목록과 note만 본다. `fault_config_sha256` 값은 보지 않는다.
- 동결 쓰기 시험은 `expectations`를 대역으로 바꾼다(`tests/gen3/test_s5_queue.py:1147-1148`).
- 판정 시험은 `row_check=lambda *a: None`으로 행 대조를 끈다(`tests/gen3/test_s5_judge.py:1191`).
- 파일럿 (d) 보고는 행을 기대값과 대조하지 않고 `f1_cur_pilot_report`로 바로 읽는다(`benchmark_s5_queue.py:1558`, 1565-1568).
- 조정(tune_a, tune_b)은 F0만 돌리므로 이 경로를 밟지 않는다.

**고치는 방향**
- 반드시 `freeze-values --stage eval --write` 전에 고친다.
- 고칠 곳은 S5 대기열 쪽이어야 한다.
  - 소스 묶음 해시에 들어가는 파일(`benchmark_s3_queue.py:52-53`의 `SOURCE_GLOBS`)에는 `eval_suite.py`, `run_benchmark.py`, `sim2d*`가 있고 대기열 스크립트는 없다.
  - 그래서 `benchmark_s5_queue.py`를 고치면 조정 동결 해시가 그대로다.
  - 반대로 `eval_suite.py`를 고치면 `source_problems`가 평가 동결을 거부한다(`benchmark_s5_queue.py:935-937`).
- 안 1(권장): S5 `expectations` 래퍼에서 `h.episode_conditions`도 잠시 감싼다. 감싼 `unit_args`가 만든 `args`를 보관해 두었다가 `fault_spec=h.fault_spec_for(args, profile)`(`eval_suite.py:574-580`)를 넘긴다. 하네스와 같은 함수로 값을 만들게 된다.
- 안 2: S3 `expectations`가 돌려준 결과에서 F1 조각 조건의 `fault_config_sha256`을 `_digest({"f1": spec})`로 바꾸고, 이 키를 `conditions_common`에서 `by_condition`으로 옮긴다. 이때 `expected_unit` 합성(`g3_decide.py:174-176`)이 그대로 맞는지 함께 확인한다.
- 더할 시험
  - (가) `test_s5_f1.py` 방식의 작은 환경에서 하네스가 만든 F1 행과 F0 행을 `expectations` 결과와 `G3.settings_problem`으로 대조한다.
  - (나) `row_check`를 대역으로 바꾸지 않고 `default_row_check`로 F0 1칸과 F1 1칸을 판정한다.
- 조정 동결값 `expect.tune`은 F0만 담으므로 영향이 없다.

### M1 [MINOR] 수정의 시험이 실제 읽기 경로와 실제 행 모양을 거치지 않는다

**위치**: `tests/gen3/test_s5_queue.py:411-427`, `:446-447`, `scripts/gen3/benchmark_s5_queue.py:1233-1235`

**무엇이 문제인가**
- `read_stage_rows`를 대역으로 바꾼다(446-447). 그래서 조각 폴더, 단위 메타, 계획 파일을 거치는 실제 읽기와 수정 코드의 결합은 시험되지 않는다.
- 합성 행 `_tune_row`(411-427)에 실제 행이 가진 키가 빠져 있다. `protocol`, `conditions`, `env`, `gen2.protocol_config`, `link_record`이다.
- 표시 이름의 전송은 `e2e_message_arq`로 고정되어 있다(422). TCP08 조각의 행에도 그렇다. 수정 뒤에는 이 칸을 읽지 않으므로 지금 결과에는 영향이 없다.
- 프로필이 0개 또는 2개 이상 맞는 분기(1233-1235)를 단정하는 시험이 없다.

**실제 행에서 어떻게 드러나는가**
- 이번 결함은 합성 행의 `condition`이 실제와 달라서 놓쳤다. 남은 빈 키들도 같은 종류의 위험이다.
- 다만 이번 수정은 실제 tune_a 출력으로 읽기 확인을 거쳤다(배경 설명 기준: 11개 설정 x 84 에피소드, 문제 0). 그래서 지금 당장의 위험은 낮다.

**고치는 방향**
- `tmp_path`에 조각 폴더(계획 파일, 단위 메타, 단위 행)를 만든다. `read_stage_rows`를 바꾸지 않은 채 `tuning_episodes`를 부르는 시험을 하나 더한다.
- 합성 행의 표시 이름은 `custom["protocol"]`로 만들고 `protocol` 키를 넣는다.
- 프로필이 겹치는 조각과 빠진 조각으로 1233-1235 분기를 단정한다.

### M2 [MINOR] tune_c(파생 단계) 읽기 분기는 시험이 없다

**위치**: `scripts/gen3/benchmark_s5_queue.py:1198-1203`, 호출 1360, 1376

**무엇이 문제인가**
- tune_c는 동결 계획이 아니다. 단계 기록에서 계획을 다시 만들고(`derived_context`) 기대값을 지금 코드로 다시 계산한다(1199-1203).
- 이 분기를 지나는 시험이 없다. `test_s5_queue.py`의 `tuning_episodes` 시험은 tune_a와 tune_b만 부른다(454-470).

**실제 행에서 어떻게 드러나는가**
- 행 연결 코드(1226-1255)는 tune_a, tune_b와 같다. 그래서 이번 종류의 결함이 다시 나올 가능성은 낮다.
- 그러나 다음 두 가지는 실제 tune_c 출력이 생긴 뒤에야 드러난다(추측): 기대값 재계산 경로가 IK-B 옵션을 담은 `custom_conditions`와 맞는가, `derived_context`가 돌려주는 `frozen`에 `custom_conditions`가 있는가.

**고치는 방향**
- 작은 tune_c 단계 기록과 조각 폴더로 1198-1203을 지나는 시험을 하나 더한다.
- 아니면 tune_c 실행 직후 `select`를 `--write` 없이 먼저 돌려 문제 목록을 확인한다.

### M3 [MINOR] 선택과 무익 검사는 행 읽기를 대역으로 바꾼 시험만 있다

**위치**: `tests/gen3/test_s5_queue.py:752-787`(`tuning_episodes` 대역 763), `:1458-1547`(`tuning_episodes` 대역 1511, 1544, `s4_side` 대역 1546), `scripts/gen3/benchmark_s5_queue.py:1348-1389`, `:1393-1407`, `:1428-1471`

**무엇이 문제인가**
- `cmd_select`와 `cmd_futility`의 시험은 `tuning_episodes`와 `s4_side`를 합성 에피소드 사전으로 바꾼다.
- 실제 행에서 `select_tuning`이나 `futility_check`의 입력 키까지 이어지는 경로는 코드 대조로만 확인된다. 대조한 내용은 다음과 같다.
  - S5 키 `(prof_cond[...], map_id, seed)`(1250)와 S4 `collect` 키 `(profile_cond[...], map_id, seed)`(`benchmark_s4_tune.py:264`, 278)는 모양이 같다.
  - 설정 키 `f"{candidate}_{transport}"`(1415)는 조각 설정 이름과 같다.

**실제 행에서 어떻게 드러나는가**
- 코드 대조로는 맞다.
- `s4_side`는 이미 실제 S4 행으로 쓰인 S4 도구(`read_rows`, `collect`)를 그대로 부른다(1399-1403). 그래서 위험은 낮다.
- 남는 위험은 S5와 S4 에피소드 사전을 합칠 때의 키 불일치이다. 실제 행에서 처음 드러날 수 있다(추측).

**고치는 방향**
- 실제 출력이 생긴 뒤 `select`와 `futility`를 먼저 `--write` 없이 돌린다. `s5_selection.json`과 `s5_futility.json`의 문제 목록과 포함 목록을 확인한 뒤에 쓴다.
- 시험으로는 M1의 폴더 기반 시험 결과를 `cmd_select`까지 이어 붙이는 것이 가장 싸다.

### N1 [NOTE] 에피소드 키의 조건 이름을 조각 조건이 아니라 사전등록 프로필 역사전으로 만든다

**위치**: `scripts/gen3/benchmark_s5_queue.py:1222`, `:1250`

- 행의 조각 조건 `cname`을 이미 구했는데, 키는 `prof_cond[row["link_profile"]]`로 다시 만든다.
- 조정 조각은 모두 F0이고 7개 프로필이 서로 다르다. 그래서 지금은 `condition_arm[cname]`의 칸 이름과 같은 값이다.
- 같은 프로필의 F1 조정 조각이 생기면 F0와 같은 키가 된다. 그 경우 중복으로 걸리므로(1252-1254) 안전한 쪽으로 실패한다.
- 고칠 필요는 없다. 조각 조건과 키의 관계를 문서화 주석으로 남기면 충분하다.

### N2 [NOTE] `cmd_futility`에는 `cmd_select`에 있는 소스 해시 대조가 없다

**위치**: `scripts/gen3/benchmark_s5_queue.py:1354-1356`(`cmd_select`), `:1428-1471`(`cmd_futility`)

- 조정 동결 뒤 코드가 바뀐 상태에서 무익 검사 값이 기록될 수 있다.
- 다만 평가 동결이 `source_problems`로 거부하므로(935-937) 그 상태로 평가까지 가지는 않는다.
- `cmd_futility` 첫머리에 같은 대조를 넣으면 더 일찍 멈춘다.

### N3 [NOTE] 설정 사이 팔 식별자 중복 검사가 S5에는 없다

**위치**: `scripts/gen3/benchmark_s4_tune.py:249-250`(S4에는 있음), `scripts/gen3/benchmark_s5_tune.py:279-316`(`check_plan`에 없음), `scripts/gen3/benchmark_s5_queue.py:1226-1255`

- S5는 행을 조각 폴더로 설정에 연결한다. 그래서 두 설정의 팔이 같아도 행 귀속은 틀리지 않는다.
- 다만 같은 팔을 두 후보로 조정하는 계획 실수는 잡지 못한다.
- 행 연결에는 필요 없다. 계획 점검(`check_plan`)에 같은 검사를 넣을지는 선택이다.

### N4 [NOTE] 단위 메타의 하네스 해시는 원 바이트, 동결 해시는 줄바꿈을 맞춘 값이다

**위치**: `scripts/gen3/run_benchmark.py:236`과 `scripts/gen3/eval_suite.py:140-141`(원 바이트), `scripts/gen3/benchmark_s3_queue.py:109`, `:117`(CRLF를 LF로 바꾼 값)

- LF로 checkout한 곳(WSL)에서는 두 값이 같다. 실제 tune_a도 통과했다.
- CRLF로 checkout한 Windows 작업 트리에서 평가를 돌리면 사정이 다르다. 모든 단위가 `plan id or harness hash differs`(`benchmark_s3_tune.py:532-533`)로 걸리고, 판정에서는 FAIL-FREEZE(`g5_decide.py:961-963`)가 된다.
- 기존 동작이고 이번 수정과 무관하다. 평가도 조정과 같은 WSL 경로에서 돌리면 된다.

## 3. 그 밖에 확인해서 문제가 없던 것

- 판정기는 행의 `condition` 칸이 아니라 단위 메타의 `unit["condition"]`으로 팔과 칸을 정한다(`g5_decide.py:949-952`). 그래서 이번과 같은 표시 이름 결함은 판정에 없다.
- F1 값 읽기(`flatten_row`, `g5_decide.py:307-373`)가 기대하는 모양은 하네스와 같다.
  - `fault_schedule`의 소문자 종류, `fault_events`의 키와 단계(`s_f`와 같음), 점검 결정 `s_f + 10`이 해당한다.
  - 단일 `s_f`일 때 `s_f_table`이 None인 것도 같다(`eval_suite.py:417-419`, 567-571).
- 평가 실행에서 F1 인자는 `f1_unit_args`로 하네스에 닿는다. `test_s5_queue.py:342-344`가 래퍼가 있을 때와 없을 때를 모두 단정한다.
- 무익 검사의 S4 쪽 입력은 S4 도구(`read_rows`, `collect`)와 S4 동결 팔 소스 해시로 읽는다(`benchmark_s5_queue.py:1399-1403`).
- 조정 동결값(`expect.tune`)은 F0 조건만 담는다. 그래서 B1과 무관하고, 실제 tune_a 행과도 맞았다.

## 남은 단계별 실제 행 위험

| 단계 | 읽는 함수 | 실제 행 대조 여부 | 위험 |
|---|---|---|---|
| tune_b plan | `preselect`(`tuning_episodes` tune_a 결과 사용, `benchmark_s5_queue.py:1263`) | 실제 tune_a 행으로 확인됨(배경 설명) | 낮음 |
| tune_b 결과 읽기 | `tuning_episodes`(tune_b, 1191-1197 동결 분기) | 같은 함수, 실제 tune_b 행은 아직 없음 | 낮음 |
| tune_c plan | `make_stage_record`(1656-1668)가 tune_a, tune_b 결과를 읽음 | `tuning_episodes` 경유, 실제 행 확인은 tune_a뿐 | 낮음 |
| tune_c 결과 읽기 | `tuning_episodes` 파생 분기(1198-1203) | 시험 없음, 실제 행 없음(M2) | 낮음에서 중간 |
| select | `cmd_select`(1348-1389), `select_tuning` | 대역 시험만(M3) | 낮음 |
| futility | `cmd_futility`(1428-1471), `s4_side`(1393-1407), `futility_sets`(1419-1425), `g5_decide.futility_check` | 대역 시험만, S4 도구는 실제 S4 행으로 쓰였음(M3, N2) | 낮음에서 중간 |
| eval freeze | `freeze_values`(913-951), `expectations`(480-489), `judge_freeze_problems`(1003-1019) | 기대값을 실제 행과 대조하는 곳 없음, F1 기대값 결함(B1) | BLOCKER |
| eval 실행 | `cmd_run`, `f1_unit_args`(469-477), 하네스 `run_episode` | 파일럿 (d)로 F1 실행 경로 확인, 행 검사는 하지 않음 | 낮음(N4는 WSL에서 돌리면 해당 없음) |
| 판정 | `g3_decide.read_records`, `g5_decide.judge_records`(833-995), `default_row_check`(823-830), `flatten_row`(307-373) | 판정 시험은 `row_check` 대역(test_s5_judge.py:1191) | F1 행 전부 FAIL-FREEZE(B1), BLOCKER |
