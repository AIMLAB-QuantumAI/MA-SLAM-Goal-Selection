판정: PASS / BLOCKER 0, MAJOR 0, MINOR 2, NOTE 3

# S5 F1 기대값 수정(12651c1) 독립 재검토

## 범위와 방법

- 대상: 커밋 `12651c1` ("Give S5 F1 expectations the harness fault spec hash"). 바뀐 파일은 `scripts/gen3/benchmark_s5_queue.py`의 `expectations`와 `tests/gen3/test_s5_queue.py`다. 그 뒤 커밋 `b8e670c`는 문서만 바꿨고, 검토한 코드 파일에는 작업 트리 변경이 없다.
- 읽은 코드: `benchmark_s5_queue.py`, `benchmark_s3_queue.py`, `benchmark_s3_tune.py`, `benchmark_s5_tune.py`(`candidate_condition`), `eval_suite.py`, `run_benchmark.py`, `analysis/g5_decide.py`, `analysis/g3_decide.py`, `analysis/g4_decide.py`(`flatten_row`), `sim2d_gen3/share_baselines/arm.py`, `sim2d_gen3/nbtools/benchmark.py`(단위의 `profile`).
- 결과 행 파일(`*.jsonl`)은 열지 않았다. 코드, 시험, 문서는 고치지 않았다. 시뮬레이션과 노트북은 돌리지 않았다.
- 실행한 것
  - `tests/gen3/test_s5_queue.py`: 26개 통과(121.45초).
  - 저장소 밖 임시 확인 스크립트 두 개(`chat-scratch/.../r2_out/check_mixed_f0_f1.py`, `check_tune_expect_subset.py`). 둘 다 `benchmark_s3_queue.expectations`처럼 환경을 만들고 `reset`만 한다. 에피소드 결정은 한 번도 돌리지 않았다.
- 현재 사양 JSON 상태: 위상 1, `f1.s_f_rule.s_f` 16(단일), `s_f_per_condition` 없음. 조건 이름과 링크 프로필 이름이 일곱 조건 모두 같다.
- "추측"이라고 적은 곳은 코드로 끝까지 확인하지 못한 판단이다.

## 질문별 답

### 1. 동결 F1 기대값이 실제 F1 행과 같아지는가 (결론: 같다)

**호출 순서와 단위별 상태.**
- `benchmark_s3_queue.expectations`의 단위 반복(`benchmark_s3_queue.py:225-247`)은 다음 순서다.
  1. 이미 본 (조건, 모델) 키면 `continue`(227-229). 이때는 래퍼 함수를 하나도 부르지 않는다.
  2. `rb.unit_args`(230)
  3. `h.build_plan`(231)
  4. 환경 생성과 `reset`(242-246)
  5. `h.episode_conditions(env, horizon)`(247)
- 새 래퍼의 `unit_args`는 `cur`를 비우고 그 단위의 `profile`을 넣는다(`benchmark_s5_queue.py:494-497`). `build_plan`은 하네스 계획의 `fault_specs`를 넣는다(499-502). `episode_conditions`는 그 둘로 `fault_spec`을 정한다(504-507).
- 단위마다 1단계에서 상태를 비우므로 앞 단위의 `fault_specs`가 다음 단위로 넘어가지 않는다. 원래 `run_benchmark.unit_args`(`run_benchmark.py:86-119`)는 `build_plan`을 부르지 않는다. 그래서 2단계와 3단계 사이에 상태가 바뀌지 않는다.

**값이 하네스와 같은 이유.**
- 실제 실행의 `fault_spec`은 하네스 계획의 `fault_specs[profile_name]`이다(`eval_suite.py:748`, 789).
- 그 표는 `plan_faults(args, profiles)`가 만든다(`eval_suite.py:600`, 655, 679).
- `profile_name`은 `--link-profile unit["profile"]`에서 온다(`run_benchmark.py:90`, `eval_suite.py:643`, 755).
- 래퍼는 같은 `run_benchmark.unit_args` + `f1_unit_args`로 만든 인자로 같은 `build_plan`을 부르고, 같은 `unit["profile"]` 키로 꺼낸다.
- 실행 인자와 다른 점은 `--dry-run`과 `--out`뿐이다(`run_benchmark.py:112-115`). `plan_faults`는 이 둘을 읽지 않는다.
- 행의 해시는 `episode_conditions(..., fault_spec=fspec)`가 `_digest({"f1": fault_spec})`로 쓴다(`eval_suite.py:415`, 492-493). 래퍼도 같은 함수에 같은 값을 넘긴다.

**평가 배치가 만들 수 있는 F1 칸.**
- `cells_of`(216-221)의 F1 칸은 `evaluation.faults.F1`의 세 조건이다.
- `eval_stage_layout`(587-609)은 조각마다 조건 하나(`s5e_<팔>_<접두>_f1`), 시드 하나, 정책 둘을 둔다. 사용자 정의 조건 값은 F0 칸과 같은 사전이다(605). `fault_s_f`는 배치 하나에 하나다(609).
- F1 계획은 `make_plan`이 `add_f1`로 만든다(458-462).
- 조건별 표를 쓰면 `fault_text`가 `rate1e4`, `sub_ghz_lowrate`, `loss30` 키로 표를 만든다(524-529). 하네스는 이를 링크 프로필 이름으로 찾는다(`eval_suite.py:556-561`). 지금 사양에서 두 이름은 같다. 이름이 다르면 동결 계산 중 `build_plan`이 예외를 낸다. 평가 전에 드러나므로 조용히 틀리지 않는다.

**임시 확인 스크립트 결과(`check_mixed_f0_f1.py`).**
- 평가 배치와 같은 모양으로 확인했다. 조각마다 조건 하나, 정책 R1과 R1+AB, F0 칸 셋(r4, l30, r5)과 F1 칸 둘(r4_f1, l30_f1)을 한 배치에 넣었다.
- 단일 `s_f` "16"과 조건별 표 "rate1e4=16,sub_ghz_lowrate=18,loss30=21" 두 경우를 봤다. 조각 순서는 F0과 F1 섞기, F1 먼저 두 가지다.
- 각 단위의 기대값(`benchmark_s3_tune.expected_unit`)을 하네스 경로 값과 비교했다. 하네스 경로는 4.2절 일정으로 `reset`한 뒤 `episode_conditions(fault_spec=...)`를 부른다.
  - 40단위 모두 조건 차이가 없었다. 실행 기록(`env`)도 같았다.
  - 고치기 전 래퍼는 F1 16단위 모두 `fault_config_sha256`만 달랐고, F0 24단위는 같았다.
  - 조건별 표에서는 r4_f1(`s_f` 16)과 l30_f1(`s_f` 21)의 해시가 서로 다르게 `by_condition`에 들어갔다.
  - F1 단위의 시점 기록 결정은 단일이면 [25, 26], 표이면 [25, 26, 28, 31]이다.

### 2. F0 기대값과 함수 복구 (결론: F0은 그대로, 복구도 된다)

**F0은 비트 단위로 같다.**
- F0 하네스 계획에는 `fault_specs` 키가 없다(`eval_suite.py:678-680`). 그래서 래퍼는 `orig_cond(env, horizon, fault_spec=None)`을 부른다(`benchmark_s5_queue.py:505-507`). 예전 호출 `episode_conditions(env, horizon)`과 같다.
- 인자 쪽 `f1_unit_args`는 예전 래퍼에도 있던 것이다.

**동결된 `expect.tune` 대조(`check_tune_expect_subset.py`).**
- 지금 코드의 소스 해시 문제는 0이었다.
- 동결 조정 조각 넷(`s5t_CUR`, `s5t_H37`, `s5t_KF00_TCP08`, `s5t_IK00_T1`)의 계획 이름이 동결 값과 같았다.
- 새 래퍼로 기대값을 다시 계산했다. 56단위의 `expected_unit`과 `by_condition`의 팔, 규약 칸이 동결 `expect.tune`과 모두 같았다. F0 해시는 `74234e98...`(`_digest(None)`)이다.
- 평가 F0 칸은 위 1의 확인대로 예전 래퍼 값과 단위마다 같다.

**복구.**
- 바꿔 끼운 직후 `try`에 들어가고 `finally`에서 세 함수를 모두 되돌린다(509-513). 예외가 나도, 키보드 중단이 와도 되돌린다.
- 임시 스크립트로 `custom`에서 F1 조건을 뺀 배치를 넣어 `KeyError`를 냈다. 그 뒤 `rb.unit_args`, `h.build_plan`, `h.episode_conditions`가 원래 객체로 돌아와 있었다.

### 3. 인수분해와 `expected_unit` (결론: 성립한다)

- F0과 F1이 한 배치에 있으면 `fault_config_sha256`이 조건마다 다르다. 그래서 공통 칸(`benchmark_s3_queue.py:272`)에서 빠지고 `by_condition`으로 간다(278-280).
- 이 해시는 조건 안에서 모델과 무관하다(프로필로만 정해진다). `by_model`에는 `rules_config`만 남으므로 인수분해 검사(281-283)를 통과한다.
- 실행 기록(`env`) 동일성 검사(273-275)도 통과한다. F1이 더하는 것은 `checkpoint_decisions`뿐이고 기록 칸에 들어가지 않는다.
- `expected_unit`은 `{공통, by_condition, by_model}`을 합친다(`benchmark_s3_tune.py:435-441`). 그래서 해시가 공통에 있든 조건별에 있든 같은 값이 나온다. 위 1의 40단위 비교가 이를 직접 보였다.
- 다른 소비자 확인: `conditions_common`을 읽는 곳은 `benchmark_s1_judge.py:148`과 `benchmark_s3_tune.py:439` 두 곳이다. 둘 다 같은 합성 방식이다.

### 4. F1 행이 판정기에서 다르게 걸릴 수 있는 다른 곳 (결론: 코드상 없다, 실행 근거는 CUR뿐)

판정기의 행 대조 순서는 단위 메타, `default_row_check`, `flatten_row`다(`g5_decide.py:960-983`). 하나씩 보았다.

- **단위 메타**(`g5_decide.py:961-963`): 메타의 하네스 해시는 원 바이트(`run_benchmark.py:236`, `eval_suite.py:140-141`)이고 기대값은 줄바꿈을 맞춘 값(`benchmark_s3_queue.py:109`, 117)이다. F1과 무관하다. 아래 N3을 보라.
- **조건**(`g3_decide.py:195-198`): 고장 해시 말고는 F1이 바꾸는 조건 칸이 없다.
  - `episode_conditions`의 칸은 환경 생성 값과 정적 설정뿐이다(`eval_suite.py:477-495`).
  - 고장은 `env.num_agents`를 바꾸지 않는다. `sim2d_gen3/env.py`에서 F1 일정은 `FaultConfig`와 상태 배열로만 다룬다(408-455).
- **실행 기록**(`g3_decide.py:199-200`): 행의 `env`(`eval_suite.py:805-809`)와 기대값의 칸이 같고, F1 인자와 무관하다. 위 1의 비교에서 같았다.
- **규약 설정**(`g3_decide.py:201-202`): `make_protocol(args, protocol, profile)`은 고장 인자를 읽지 않는다. 임시 확인에서 예전 값과 같았다.
- **팔 식별**(`g3_decide.py:160-171`, `benchmark_s3_tune.py:173-`): 팔 식별자는 공유 정책, 옵션, 규약 기록, 프로필, 소스로 정해진다. F1과 무관하다.
- **`flatten_row`**(`g5_decide.py:307-373`)
  - S3 규칙은 체크포인트 25만 본다(`g3_decide.py:109-112`). F1 계획에도 25가 남는다(`eval_suite.py:657`).
  - F1 규칙은 `s_f + 10` 체크포인트를 본다(`g5_decide.py:360-363`). 하네스가 `post_fault_checkpoints`로 더한다(`eval_suite.py:601-603`, 656-657).
  - 단일 `s_f`이면 `fault_spec.s_f_table`은 None이고, 동결 쪽도 표가 없다(`g5_decide.py:345-350`, `eval_suite.py:569-571`).
  - 일정 대조는 동결 `entries`의 (로봇, 종류)만 본다(351-357). 키 모양 `"<지도>|<시드>"`가 양쪽에서 같다(`benchmark_s5_queue.py:868`).
  - S4 교환 완료율 규칙의 필수 조건은 `rate1e4` 라벨뿐이라(`g4_decide.py:657`) `rate1e4+f1` 칸에서는 선택이다.
- **실제 F1 행 근거**: 실제 F1 행이 나온 것은 파일럿 (d)의 CUR(`all_pairs` 공유, 공유 키 없음)뿐이다. 커밋 설명의 "36행 모두 `default_row_check` 통과"는 행을 열지 말라는 조건 때문에 재현하지 않았다. 그 밖의 팔은 아래 m2를 보라.

### 5. 바꿔 끼운 모듈이 S3 경로가 쓰는 객체인가 (결론: 같은 객체다)

- `Q3`는 S5가 따로 읽은 S3 대기열 인스턴스다(`benchmark_s5_queue.py:127`). `Q3.harness()`와 `Q3.runner()`는 그 인스턴스의 `_MODS` 캐시에서 같은 모듈 객체를 돌려준다(`benchmark_s3_queue.py:67-76`, 87-92).
- `Q3.expectations`는 모듈 전역 `harness()`, `runner()`로 같은 객체를 얻는다(220). 그리고 `h.build_plan`, `h.episode_conditions`, `rb.unit_args`를 속성으로 찾는다(230, 231, 247). 그래서 바꿔 끼운 함수가 쓰인다.
- `Q3.s3tune`을 `SimpleNamespace`로 바꾼 것(`benchmark_s5_queue.py:136-138`)은 이 경로에 영향이 없다. `Q3.expectations`가 `s3tune()`에서 쓰는 것은 `expected_arm_id`뿐이고(`benchmark_s3_queue.py:261`), 대역이 원래 함수를 그대로 싣는다.
- 판정기는 자기 인스턴스(`g3_s3_tune`)의 `expected_unit`을 쓴다. 코드는 같은 파일이다.
- 자식 프로세스는 따로 `rb.unit_args`를 `f1_unit_args`로 감싼다(1851-1857). 같은 프로세스에서 두 번 감싸도 같은 칸을 같은 값으로 쓰므로 결과가 같다.

### 6. 새 시험의 의미 (결론: 고치기 전 래퍼에서 실패한다, 범위는 좁다)

- `tests/gen3/test_s5_queue.py`를 지정한 환경변수로 한 번 돌렸다. 26개 통과, 121.45초.
- 362행(`want1` 고장 해시 == `_digest({"f1": fspec})` != F0 해시)과 387행(하네스 경로 조건 == `want1`)은 고치기 전 래퍼에서 실패한다. 예전 F1 기대값은 F0 해시를 담기 때문이다. 위 1의 확인에서 예전 래퍼의 F1 단위가 정확히 이 칸만 달랐다.
- 354행은 같은 F0 배치에서 예전 래퍼와 새 래퍼의 값이 같다고 단정한다.
- 348행은 정상 경로에서 함수 복구를 단정한다.
- 517-527행은 이전 검토 M1의 0개, 2개 분기를 단정한다.
- 좁은 점은 m1에 적었다.

### 7. 그 밖에 평가가 끝난 뒤에야 드러날 것

이번 수정이 고친 경로에서 새 결함은 찾지 못했다. 남은 위험은 m2(추측)와 N3이다.

## 지적

### m1 [MINOR] 새 시험이 평가 배치의 모양을 다루지 않는다

**위치**: `tests/gen3/test_s5_queue.py:328-388`

**무엇이 문제인가**
- 시험 배치는 F1 조건 하나, 정책 R1 하나, 단일 `s_f`, 지도 1장이다. 실제 평가 배치는 F0 7칸과 F1 3칸이 한 배치에 들고 정책이 둘이다. 다음은 시험이 지나지 않는다.
  - 고장 해시가 공통에서 조건별로 옮겨 가는 인수분해
  - F1 다음 F0 순서의 단위 상태
  - 조건별 `s_f` 표
  - 예외 때의 함수 복구
- 388행 `want0 != row_cond`는 고치기 전 F1 기대값을 F0 배치 값으로 대신한다. 두 값이 같다는 것은 코드상 맞지만 시험이 직접 보이지는 않는다.
- 판정기 경로(`g5_decide.default_row_check`)를 거치는 단정이 아직 없다. 이전 검토 B1이 제안한 시험 (나)이다.

**실제 행에서 어떻게 드러나는가**
- 지금 코드는 위 임시 확인에서 이 경우를 모두 통과했다. 그래서 당장의 위험은 없다.
- 다만 평가 동결은 한 번만 쓰는 값이다. 나중에 S3 `expectations`나 래퍼가 바뀌면 이 경우가 회귀 시험 없이 깨질 수 있다.

**고치는 방향**
- `check_mixed_f0_f1.py`와 같은 작은 시험을 하나 더한다. F0과 F1 두 조건씩, 정책 둘, 조건별 표 한 경우면 충분하다.
- 그 안에서 `expected_unit` 값을 하네스 경로 값과 비교한다.
- 일부러 예외를 내는 배치로 함수 복구를 단정한다.
- 가능하면 하네스 경로로 만든 합성 행 하나를 `default_row_check`에 넣는다.

### m2 [MINOR, 추측] F1은 `all_pairs` 공유(CUR)로만 실행된 적이 있다

**위치**
- 실행 경로: `eval_suite.py:776-795`(`env_arm`, `run_episode`, `check_arm_runtime`)
- 시험: `tests/gen3/test_s5_f1.py:35-49`(`tiny_env`, 기본 공유 정책)
- 사양: `docs/research/proposal/20261215_s5_prereg.md` 107행(파일럿 (d)는 CUR만)과 161행("F1을 돌려 본 적이 없어")

**무엇이 문제인가**
- 평가의 F1 칸은 공유 정책이 다른 팔도 돌린다. H37과 P5는 `hybrid_rah`, KF와 KT는 `kang_*`, IK와 IK-B는 `iknap_dist`이고, MB, MO, DC, SH는 S4 문헌 팔이다.
- 이 정책들이 구동부 고장과 셧다운이 있는 에피소드에서 돌아간 시험이나 실행 기록을 찾지 못했다. 찾은 범위는 `tests/` 전체의 `fault_schedule` 검색과 파일럿 (d) 설명이다.
- 행 대조 칸(조건, 실행 기록, 규약 설정, 팔 식별)은 코드상 F1과 무관하다. 그래서 동결 기대값 자체는 맞다.
- 남는 위험은 실행 중 오류다.
  - 공유 정책이 셧다운 로봇을 다루다 예외를 낼 수 있다.
  - 에피소드 뒤 `check_arm_runtime`(`sim2d_gen3/share_baselines/arm.py:186-200`)이 선언과 다른 송신을 잡을 수 있다.
  - 두 경우 모두 코드로 끝까지 확인하지 못했다(추측).

**실제 행에서 어떻게 드러나는가**
- 그런 팔의 F1 단위가 실패하면 그 키가 결측이 된다. 그러면 G5F가 FAIL-DATA가 된다.
- 대기열 진행 기록에서 실패는 실행 중에 보인다. 그러나 평가는 동결 뒤라 되돌릴 수 없다.

**고치는 방향**
- 평가 동결 전에, 동결과 무관한 출력 폴더에서 F1 짧은 점검을 한 번 돌린다. 팔마다 train_v2 지도 1장, 시드 1개, 지평은 `s_f + 12` 정도면 된다.
- 그 행을 `default_row_check`와 `flatten_row(f1=True)`에 넣어 문제가 0인지 본다.
- 이것은 시뮬레이션 실행이므로 연구 책임자가 정한다.

### N1 [NOTE] 래퍼가 S3 `expectations`의 호출 순서에 기댄다

**위치**: `benchmark_s5_queue.py:492-507`, `benchmark_s3_queue.py:227-247`

- `cur` 상태는 "같은 단위에 대해 `unit_args` 다음 `build_plan` 다음 `episode_conditions`" 순서를 전제한다.
- `benchmark_s3_queue.py`는 소스 해시 범위(`SOURCE_GLOBS`, 52-53) 밖이다. 그래서 그 순서가 바뀌어도 동결 해시는 바뀌지 않는다.
- 지금은 맞다. 다만 순서가 바뀌면 다른 단위의 고장 사양이 조용히 쓰일 수 있다.
- 래퍼의 `unit_args`에서 만든 `args`를 보관해 두고 `h.fault_spec_for(args, profile)`(`eval_suite.py:574-580`)로 값을 구하면 결합이 줄어든다. 또는 `build_plan`에 들어온 `args`가 방금 `unit_args`가 만든 객체인지 단정하는 방법도 있다.

### N2 [NOTE] 평가 동결 쓰기 전에 기대값과 하네스 경로를 대조하는 곳이 없다

**위치**: `benchmark_s5_queue.py:1011-1017`(`judge_freeze_problems` 호출), 1027-1043

- 쓰기 전 검사는 위상, 계획 해시, 일정표, 비교 집합, 무익 값만 본다.
- `freeze_values(stage="eval")` 끝에 F0 단위 하나와 F1 단위 하나를 하네스 경로(`reset` + `episode_conditions(fault_spec=...)`)로 계산해 `expected_unit`과 비교하는 검사를 둘 수 있다. 환경 둘을 만드는 비용이다.
- 이번 결함 같은 종류를 동결 시점에 잡는다.

### N3 [NOTE] 하네스 해시 원 바이트 대 정규화 값(이전 검토 N4, 그대로)

**위치**: `eval_suite.py:140-141`, 741, `run_benchmark.py:236`, `benchmark_s3_queue.py:109`, 117

- 이 Windows 작업 트리는 `core.autocrlf=true`이다. 그래도 `git ls-files --eol`에서 `eval_suite.py`, `benchmark_s3_queue.py`, `benchmark_s5_queue.py`가 모두 `w/lf`다.
- 사양 기록대로 평가를 WSL 작업 트리에서 돌리면 해당 없다.
- CRLF 작업 트리에서 돌리면 모든 단위가 메타 대조(`g5_decide.py:961-963`)에서, 모든 행이 실행 기록 대조에서 FAIL-FREEZE가 된다.
- 평가 실행 직전에 `git ls-files --eol scripts/gen3/eval_suite.py`가 `w/lf`인지 확인하면 된다.

## 확인하지 못한 것

- 파일럿 (d) 실제 F1 행 36개의 `default_row_check` 통과(커밋 설명). 결과 행을 열지 말라는 조건 때문에 재현하지 않았다.
- CUR 밖 팔의 F1 실행 결과(m2).
