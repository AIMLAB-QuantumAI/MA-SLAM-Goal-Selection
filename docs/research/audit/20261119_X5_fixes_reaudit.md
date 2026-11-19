# X5 수정 독립 재감사와 CPU 소규모 점검

작성일: 2026-11-19. 판정: 변경 필요. 실제 규모 학습의 성능, 수렴 또는 논문 기여는 판정하지 않는다.

## 1. 요약

결함 4건이다. 치명 0건, 중대 3건, 경미 1건이다. 작성자의 완료 선언 대신 현재 소스, 이전 감사 입력의 재실행, 별도 경계 입력과 CPU 스모크를 근거로 삼았다.

학습과 평가를 시작하기 전에 반드시 고칠 것은 다음과 같다.

- X5-01: manifest 부재, 빈 manifest, 소스 항목 누락을 기본 거부하고 명시적인 호환 허용만 기록과 함께 제공한다.
- X5-02: 소스의 LF/CRLF 차이를 실행 조건 변화와 구별한다. 원시 바이트 해시는 보존하되 의미상 같은 텍스트의 비교 해시를 별도로 둔다.
- X5-03: 정상 자료가 여러 평가 집합에서 왔을 때 집합별로 나누어 무결성과 짝을 검사한다. 수정 전에는 한 번에 한 집합만 적재한다.
- X5-04: runbook에 노트북 12와 13의 UNLOCK_RECORD를 직접 설정해야 한다는 설명을 추가한다.

CPU에서 B0와 M3를 각각 2업데이트 학습하고 R1과 같은 지도 1장, 지평 5로 평가했다. JSONL 적재, 무결성, 짝 비교, 미동결 목표 표까지 연결됐다. 5개 학습 시드로 복제한 합성 행과 학습 시드가 없는 기준선의 비교도 차단되지 않았다. 이 복제는 통계 검정력이나 독립 시드 실험의 증거가 아니다.

## 2. 영역별 결함

| 번호 | 심각도 | 파일:줄 | 재현 근거 | 영향 | 권장 수정 |
|---|---|---|---|---|---|
| X5-01 | 중대 | sim2d_gen2/experiment/manifest.py:341, :354; sim2d_gen2/learn/evaluate.py:234; sim2d_gen2/learn/trainer.py:332 | boundary.py에서 None과 빈 사전은 no_saved_manifest를 반환하고 예외가 없다. 소스 항목만 뺀 manifest는 빈 차이 목록이다. extra_boundary.py가 실제 B0 체크포인트를 스크래치에 복사한 뒤 세 경우 모두 load_policy_checkpoint(device='cpu')에서 ACCEPTED를 얻었고, harness_missing.py의 실제 eval_suite 연결점 harness_setup도 모두 accepted=true였다. 소스 누락본은 run_manifest_mismatch=null이었다. final_probe.py에서 현재 소스 해시를 다르게 둔 완전 manifest는 ManifestMismatchError지만 소스 항목 누락본은 []다 | 소스 동일성을 확인할 수 없는 옛 또는 부분 체크포인트가 기본 거부 정책을 우회한다. 부재는 메타데이터에 표시될 수 있지만 부분 누락은 불일치도 사라진다. 다른 소스에서 생성된 결과일 수 있다는 영향은 추정이다 | 필수 구조와 형식, 핵심 항목 존재를 먼저 검사하고 누락도 불일치로 취급한다. 명시적 호환 옵션과 검증 불가 표지를 함께 남긴다 |
| X5-02 | 중대 | sim2d_gen2/experiment/manifest.py:88, :98, :196; sim2d_gen2/learn/evaluate.py:234 | boundary.py가 스크래치의 같은 Python 내용을 LF와 CRLF로 각각 기록하고 source_identity를 호출하면 newline_hash_diff=true다. 원본 소스를 바꾸지 않고 PROJECT_ROOT만 임시 대체했다. final_probe.py의 완전 기록에 소스 차이를 넣으면 기본 검증은 ManifestMismatchError다 | autocrlf가 다른 컴퓨터에서 정상 재개와 평가가 거부될 수 있다. 실제 다른 컴퓨터 실행은 확인하지 못했으며 코드 경로와 합성 파일로 재현한 오차단이다 | Python 텍스트의 줄바꿈을 정규화한 비교 해시와 원시 보관 해시를 분리한다 |
| X5-03 | 중대 | sim2d_gen2/nbtools/benchmark.py:1165, :1237, :1241 | more.py의 mixed_splits는 B0, M3, R1 각각에 val_v2와 test_id의 완전한 대응 행을 넣었다. 집합마다 조건 해시가 다른 것은 정상이나 integrity_check는 by_cond만 묶어 조건 불일치(평가 조건 해시)를 발생시키고 ('*','nominal') 전체를 차단한다 | 각 집합 안에서는 완전한 정상 자료도 복수 집합 적재 시 비교할 수 없다. 단일 집합 경로는 정상이다. 합성 test_id 행이며 실제 보류 지도를 실행하지 않았다 | (split, condition)별 검사와 통계를 제공하거나 적재 단계에서 명확히 한 집합 선택을 요구한다. 서로 다른 집합을 한 추정량으로 합치지 않는다 |
| X5-04 | 경미 | docs/research/proposal/20261119_gen2_runbook.md 단계 4; scripts/gen2/build_notebook_12.py:178, :207; scripts/gen2/build_notebook_13.py:220, :306 | runbook은 course.unlock_record에 경로를 지정하라고만 한다. 노트북 12와 13은 독립 변수 UNLOCK_RECORD=None을 초기화하고 이 값을 check_split, frozen_status, lock_check 및 계획 생성에 넘긴다 | 안내대로 spec만 바꿔도 보류 재생과 평가가 여전히 잠기고 목표 표가 미동결이다 | 각 노트북 2절 UNLOCK_RECORD에 동일한 기록 경로를 넣는 절차를 명시한다 |

R 영역의 원래 결함은 아래 표처럼 대부분 고쳐졌다. X5-01과 X5-02는 manifest 수정의 잔여 경계다. E 영역의 단일 집합 끝에서 끝까지 점검에서는 별도 오류가 없었다.

## 3. R1 이전 결함 재현

공통 명령 형식은 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -B .tmp/x5_audit/runner.py <로그이름> <스크립트와 인자>`다. 실제 인자와 초 단위 시간, 종료 코드는 `.tmp/x5_audit/commands.jsonl`에 보존했다. 이전 스크립트는 x4 경로를 x5 경로로 치환해 복사했고 실제 프로세스 시작을 대체한 launch 재현을 유지했다.

| 이전 번호 | 수정 전 증상 | 지금 결과 | 판정 |
|---|---|---|---|
| X4a-01 | BC 결정 수가 총 예산에서 빠짐 | BC 비용 8192 기록, E1 전용은 명시적 bc_only 예외. 8191과 8192 총예산은 PPO 몫 부족으로 거부 | 확인됨. 실제 BC 학습은 실행하지 않음 |
| X4a-02 | 롤아웃 올림 차이 미검출 | 요청 1000에서 1024와 1026의 실제 예산 차이를 F2가 오류로 검출. CPU 실행 요청 7은 실제 8 | 확인됨 |
| X4a-03 | train factory를 test_id로 표시 | 원래 재현은 purpose 누락에서 먼저 EvaluationSetError. 집합, 목적, suite.split, 지도 목록과 잠금 재검증 분기를 직접 읽음 | 확인됨. 전체 시험의 test_f2_eval_factory로 보완 |
| X4a-04 | spec 해시가 지도와 해석된 조건을 고정하지 못함 | spec 해시는 여전히 경로와 별개이며 run_manifest가 별도로 생성됨. 변조한 NPZ는 SHA-256 mismatch로 거부 | 결함(X5-01, X5-02) |
| X4a-05 | M7 실제 학습 프로필과 2x2 분류 불일치 | 이전처럼 link만 주면 seen_seen이나 전체 spec을 주는 현재 호출은 unseen_profile_seen_protocol | 확인됨. 링크 구획만으로 모듈 옵션을 복원할 수 없음 |
| X4a-06 | M1+M2c가 실행 뒤 실패 | 원래 조합 재현에서 AssemblyError로 사전 거부. M1+M2b도 거부 | 확인됨 |
| X4a-07 | actor와 critic 포함 용량 미분리 | 실제 평가 행과 재현에서 trainable_params, actor_params, params_scope 존재 | 확인됨 |
| X4B-01 | 지도와 환경 조건을 적재 중 소실 | 서로 다른 지도 해시, 창, 센서, 이동량을 오류로 검출하고 목표 판정 불가 | 확인됨 |
| X4B-02 | 불완전 짝을 버리고 통계 계산 | 원래 repro의 잉여 기준선에서 incomplete paired grid 예외 발생. 완전한 5시드 모델 대 무시드 기준선은 통과 | 확인됨 |
| X4B-03 | 무결성 오류 뒤에도 목표 성립 | b_extra의 지도와 지평 불일치 결과 모두 판정 불가. 정상 E1 경로 flags는 빈 목록 | 확인됨 |
| X4B-04 | 자원 점검 실패를 통과 처리 | GPU 없는 CPU, 정상 GPU 질의는 통과. 질의 실패는 CPU에서도 거부하며 명시 정책과 같음 | 확인됨 |
| X4B-05 | 시작 셀 반복 시 중복 프로세스 | b_launch에서 launch_calls=1, 두 번째는 건너뜀. 실제 자식 시작 없음. 죽은 PID의 시작 잠금은 _claim=True | 확인됨 |
| X4B-06 | 줄바꿈 없는 로그의 무한 누적 | 2 MiB 입력 후 partial=0, oversize=1. 100000바이트는 기본 1 MiB 상한 아래여서 보존됨 | 확인됨 |
| X4B-07 | 지평에서 성공한 관측의 중앙값 None | [3,3] 성공은 3, 모두 검열 및 가운데 하나 검열은 None | 확인됨 |

F1 대표 재현은 전체 시험의 test_f1_link와 test_f1_transport에 포함된 최소 링크 순서 반례, loss30 크기 독립 손실, 정지와 이동 거리 그늘, compact 경계, hop 재전송 순서 시험으로 확인한다. 시험 소스의 입력과 단언을 읽었으며 결과는 마지막 전체 시험 기록에 기재한다.

## 4. 질문별 판정

| 질문 | 판정 | 근거와 범위 |
|---|---|---|
| R1 | 결함(X5-01, X5-02) | 위 14항목 표. 원래 스크립트가 수정 후 의도된 예외로 종료한 것은 미실행 구간의 통과를 뜻하지 않는다. 경계 재현과 전체 시험으로 보완 |
| S1 | 확인됨 | B0와 M3의 train 로그 누적 env_decisions=[4,8], effective_decisions=8. BC 총예산 8191/8192는 거부, 8193은 1롤아웃 올림. total_updates=2는 의도적인 스모크 우선 덮어쓰기라 BC 부족 검사보다 우선하며 total_updates_overridden에 기록 |
| S2 | 결함(X5-01, X5-02) | NPZ 변조 거부, 지도 해시와 지평, 창, 보상 및 규약 설정 해시 변화 검출. 학습 시드, 모델 구조, 절대 경로, 시각 필드 추가는 평가 해시 불변. 실물 다른 컴퓨터는 확인하지 못함 |
| S3 | 확인됨 | check_eval_factory의 요청 집합 대조 및 잠금 재검증, eval_suite와 benchmark와 replay의 require_unlock 연결. 빈 기록과 DRAFT 거부. 최소 FROZEN+64자리 해시는 형식 계약상 통과하며 실질 사전등록의 증명이 아님 |
| S4 | 결함(X5-03) | 실제 기준선 대 모델과 합성 5시드 비교는 정상. 기준선에서 training_seed, train_budget, actor_params, params_scope, run_manifest_sha256을 빼도 통과. 복수 집합은 전체 차단. 서로 다른 max_maps를 의도적으로 섞은 부분집합 비교는 불완전 짝이므로 거부가 정상 |
| S5 | 확인됨 | 기준 명목 100, 열화 125, 모델 명목 90, 열화 99: 모델 열화 0.10, 기준 열화 0.25, 차이 0.15, 상대 감소 0.60. 공동 재표집 구간도 상수 입력에서 같은 값. 기본 allow_incomplete는 잉여 행 거부 |
| S6 | 확인됨 | absent+cpu와 정상 질의 통과, 질의 실패 거부. 중복 시작은 1회, 죽은 PID 잠금 재획득. FORCE 기록은 test_f3_train의 가짜 실행기 시험 범위 |
| S7 | 확인됨(제한 있음) | 정지 4로봇, 20시각의 연결 성분 수는 모두 1. 같은 배치 평행 이동도 모두 1. legacy 무작위화 후 hard_range_m=20과 fixed_frame_loss=0 또는 0.3 유지. 분포 다양성이 충분한지는 확인하지 못함 |
| E1 | 확인됨 | B0, M3의 2업데이트 학습, R1과 5결정 평가, 적재와 짝 비교, 미동결 표 완료 |
| E2 | 확인됨 | AST 직접 import와 모듈 속성 검사 오류 0. 생성기 10~13 --check 모두 일치 |
| E3 | 결함(X5-04) | 아래 문서 대조와 잔여 범위 참고 |

## 5. 끝에서 끝까지 점검

실행기는 모든 Python 자식에 NUMBA_NUM_THREADS=1, OMP_NUM_THREADS=1, PYTHONDONTWRITEBYTECODE=1과 지정 캐시 경로를 주었다. 학습은 --device cpu, torch_threads=1이다. NUMBA_CACHE_DIR은 .tmp/x5_audit/numba다. CUDA_VISIBLE_DEVICES=-1은 사용하지 않았다. 원본 재현 래퍼의 빈 문자열 설정은 허용 범위다.

학습 지도가 2장으로 제한됐다는 것은 factory의 maps(train)=2 로그로 확인했다. 8결정 안에 두 지도 모두를 실제 방문했다는 뜻은 아니다. 평가 선택은 학습 중 지도 1장, 3결정이며 독립 평가는 지도 1장, 5결정이다.

| 단계 | 실제 명령 인자(공통 Python 실행기 생략) | 초 | 결과 |
|---|---|---:|---|
| setup | `.tmp/x5_audit/setup.py` | 5.04 | 종료 0 |
| train_b0 | `-m sim2d_gen2.learn.run --spec .tmp/x5_audit/b0_nominal.json --out-root .tmp/x5_audit/out --run-name b0 --device cpu` | 42.13 | 종료 0 |
| train_m3 | `-m sim2d_gen2.learn.run --spec .tmp/x5_audit/m3_privileged_critic.json --out-root .tmp/x5_audit/out --run-name m3 --device cpu` | 10.55 | 종료 0 |
| ast_fixed | `.tmp/x5_audit/ast_probe.py` | 2.86 | 종료 0 |
| check_10 | `scripts/gen2/build_notebook_10.py --check` | 2.58 | 종료 0 |
| check_11 | `scripts/gen2/build_notebook_11.py --check` | 2.42 | 종료 0 |
| check_12 | `scripts/gen2/build_notebook_12.py --check` | 2.0 | 종료 0 |
| check_13 | `scripts/gen2/build_notebook_13.py --check` | 2.81 | 종료 0 |
| nominal_b0 | `.tmp/x5_audit/eval_nominal.py b0` | 5.5 | 종료 0 |
| nominal_m3 | `.tmp/x5_audit/eval_nominal.py m3` | 5.99 | 종료 0 |
| nominal_r1 | `.tmp/x5_audit/eval_nominal.py r1` | 5.08 | 종료 0 |
| pipeline_nominal | `.tmp/x5_audit/pipeline_nominal.py` | 0.44 | 종료 0 |
| fulltests | `.tmp/x5_audit/fulltests.py` | 266.39 | 종료 1 |

전체 시험은 677 통과, 1 실패, 경고 7개, pytest 표시 261.87초다. 래퍼를 포함하면 266.39초다. 전체 재실행은 하지 않았다. spec 생성은 smoke의 team, 예산, 평가 크기를 줄이고 b0_nominal과 m3_privileged_critic의 method를 넣은 뒤 ExperimentSpec.from_dict와 validate를 호출했다. 두 arm의 행렬 오류는 없고 시드 1개 등의 경고만 있다.

처음 eval_suite 기본 프로필 legacy_equivalent로 평가했을 때도 두 비교가 통과했다. 목표 표는 nominal만 선택하므로 비어 있었으며, 명시적으로 wifi5_office를 준 두 번째 평가에서 nominal 목표 표를 확인했다. 이것은 감사 호출의 보완이며 프로그램 결함으로 세지 않았다.

명목 조건의 B0, M3, R1 평가 해시는 모두 d03c1e9a57c2a102a5254d0b60cae93002c3734e7be8028ca7edac7f7e781be7다. 각 비교는 1쌍, D95 비 1, 차이 0이며 목표 표는 '구별 안 됨', '미동결: 참고용'이다. 통계적 의미를 부여하지 않는다.

run_manifest_sha256의 행 의미에는 경로 차이가 있다. learn.evaluate는 학습 manifest를 쓰지만 eval_suite는 최상위 값을 평가 manifest로 덮어쓰고 학습 해시는 policy_meta 안에 보존한다(eval_suite.py:606). 따라서 최상위 값만 학습 정체성이라고 해석하면 안 된다. 평가 조건 비교는 별도 eval_condition_sha256을 사용하므로 이번 짝 비교를 막지는 않았다.

## 6. 문서와 코드 대조

- START_TRAIN, START_EVAL, RUN_PLAYBACK, RUN_BENCH, WATCH_TRAIN, WATCH_EVAL, RUN_RESUME, RUN_STOP, FORCE_START_UNCHECKED, ALLOW_MANIFEST_MISMATCH가 존재하며 기본 False를 확인했다.
- 노트북 10의 변수 2절, 공정성 6절, 예산 8절, 저장 9절과 노트북 11의 처리량 4절은 생성기와 일치한다.
- runbook의 TRAIN.seeds, TRAIN.selection_rule은 실제 사전의 점 표기 키 train.seeds, train.selection_rule을 줄여 쓴 설명이다. 실행 가능한 속성 접근으로 복사하지 말고 실제 사전 키를 고쳐야 한다.
- BC 포함과 ppo_only 경고, M1+M2b 및 M1+M2c 사전 거부, FROZEN 형식은 코드와 일치한다. total_updates의 스모크 우선 덮어쓰기는 runbook에 별도로 설명되지 않았다.
- 동결 경로 지정은 X5-04처럼 노트북 독립 변수 설명이 빠졌다.
- 재개와 평가가 지도와 소스 변경을 기본 거부한다는 문장은 완전한 manifest가 있을 때에 한정해야 한다(X5-01).
- '학습과 평가는 한 번도 돌리지 않았다', 'F1~F3까지 끝났다', 'X5는 한도 복귀 뒤 권장'은 현재 감사와 병행 실행 이후의 현황 설명으로는 오래됐다. 과거 시점 기록임을 날짜로 명시하거나 갱신해야 한다. 과거 B0 12800결정 문장의 실제 원시 근거는 이번 범위에서 확인하지 못했다.
- 문헌이나 외부 지도 수치, GPU 처리량 권고의 타당성은 이번 소스 대조 범위에서 확인하지 못했다.

## 7. 확인하지 못한 것과 한계

- 실제 규모 학습, GPU 실행, 장기 수렴, 외부 현장 일반화, 통계 검정력은 확인하지 못했다.
- BC 실제 단계 실행과 모든 덮어쓰기 조합, 모든 환경변수 오설정, 모든 운영체제 잠금 경합은 확인하지 못했다. 알려진 경계와 계약 시험에 한정한다.
- 서로 다른 실제 컴퓨터 간 이동은 수행하지 않았다. 줄바꿈과 경로 사례는 스크래치 및 시험의 대체 입력이다.
- S7의 정지 링크는 공간 그늘 모형의 의도된 성질이다. 빠른 시간 페이딩을 모델링하지 않는 한계가 있고, 다양성이 과도하게 줄어드는지는 더 넓은 지도와 시드의 연결 분포로 판단해야 한다는 추정이다.
- 독립 노트북 커널 실행은 하지 않았다. 다만 전체 시험 내부가 셀 코드를 실행했으며 이는 아래 제약 이탈에 명시한다. AST는 직접 모듈 속성만 검사하며 동적 반환 객체까지 보장하지 않는다. 최초 AST 스크립트는 sys.path 누락으로 거짓 임포트 오류를 냈고 수정 후 다시 검사했다. more.py는 scipy 미설치와 기본 cp949 읽기 오류를 감사 스크립트 안에서 수정했다. 모두 명령 장부에 남겼다.
- 전체 tests/gen2 실행은 명시적으로 허용된 예외다. 시험 내부의 CPU 스모크와 시험용 자식 실행은 포함되며 실제 규모 학습이나 사용자 프로세스 중단을 호출하지 않았다. 전체 시험 내부의 모든 자식별 GPU 호출 여부를 별도 계측하지는 않았다.

## 8. 실행 및 무변경 검증

최종 검증 결과는 아래에 자동으로 붙인다. 감사자가 직접 지정한 출력 위치는 이 보고서와 .tmp/x5_audit뿐이다. 전체 시험 내부의 운영체제 임시 폴더는 아래 제약 이탈을 참고한다. Git 상태 요약만으로 기존 미추적 폴더 안의 변경을 증명할 수 없어 시작 해시와 의장 제공 manifest도 함께 비교했다.

### 전체 시험의 실패와 실행 제약

`tests/gen2/test_nbtools_common.py:36`의 test_find_root_fails_with_korean_hint는 tmp_path가 프로젝트 밖이라는 가정으로 예외를 기대한다. 이번 --basetemp는 사용자 지시대로 프로젝트 내부 .tmp/x5_audit/pytest_full이므로 find_project_root가 상위 프로젝트를 정상 발견했다. root_failure.py에서 내부 경로는 FOUND, 쓰기 없이 C:/Windows를 시작점으로 주면 NotebookToolError를 확인했다. 현재 결과를 678 통과로 바꾸어 적지 않는다. 시험을 저장 위치와 독립적으로 만들 필요가 있으나 제품 회귀 결함 수에는 포함하지 않았다.

전체 tests/gen2를 한 번 실행하라는 지시를 우선 적용했지만 내부에 test_notebook_11~13의 셀 실행, check_notebook_cells 자식 실행, 100결정 기준선 스모크가 포함돼 있었다. 따라서 전체 실행에는 노트북 실행 금지와 개별 20결정 제한을 엄격히 적용하지 못한 제약 이탈이 있다. check_notebook_cells.py:128은 tempfile.mkdtemp로 운영체제 임시 폴더에 만들고 :159에서 정리한다. NUMBA_CACHE_DIR도 그 자식에서 바뀐다. 이 내부 경로까지 x5 폴더로 통제하지 못했다. 해당 임시 폴더의 파일별 삭제 완료는 확인하지 못했다. 직접 수행한 학습, 평가, 재현 및 pytest basetemp 산출물은 모두 x5 아래다. 실제 사용자 학습과 평가 프로세스는 중단하거나 변경하지 않았다.

### 최종 상태

의장 제공 129개 파일 manifest 대비 변경: 0개다. 자체 시작 스냅샷에서 변경된 기존 파일은 다음과 같다. 이 파일은 감사자가 수정하지 않았으며 병행 작업 변경으로 분류한다. 해당 문서에 관한 판정은 변경 후 재확인 필요다.

- `docs\research\logs\TASK-197_stage0-gen2-env-and-baselines_20261118-2215+0900.md`

Git 상태의 추가 줄은 다음과 같다. 기존 미추적 폴더 안의 산출물은 별도 해시 비교로 확인했다.

- `?? docs/research/audit/20261119_X5_fixes_reaudit.md`

관측한 감사 Python PID 및 하위 PID: 15972, 38964, 73676, 87932다. 종료 뒤 process_after.json에서 해당 PID, 그 자식과 x5 경로 프로세스의 잔존은 0개다. 다른 작업자의 커널과 실행 프로세스는 살아 있으며 건드리지 않았다. 최종 프로세스 목록과 Git 상태는 스크래치에 보존했다.

최종 보고: 결함 4건(치명 0, 중대 3, 경미 1)이다. 중대 항목은 manifest 누락의 기본 허용, LF/CRLF 소스 해시 오차단, 복수 평가 집합의 전체 차단이다. 기록된 재현·시험·학습·평가·생성기 Python 명령은 31개이며 파일 읽기와 보고서 작성 명령은 제외했다. B0와 M3의 2업데이트 CPU 학습 및 R1 짝 비교는 완료했으며 전체 시험은 677 통과와 위치 가정에 따른 1실패다. 프로젝트 소스·시험·노트북은 의장 manifest와 동일하고 감사자가 직접 만든 파일은 지정 보고서와 x5 스크래치뿐이며 학습 출력은 모두 그 아래로 보냈다. 전체 시험 내부 셀 실행과 운영체제 임시 경로 사용은 위에 공개한 제약 이탈이다. 관측한 시험·스모크 Python 프로세스의 잔존은 0개다.
