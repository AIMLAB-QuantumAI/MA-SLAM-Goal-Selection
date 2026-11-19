# X4a 학습기, 방법 모듈, 설정층 독립 감사

작성일: 2026-11-19. 판정: 학습과 본 평가 시작 전 수정 필요.

## 1. 요약

결함 7건: 치명 1건, 중대 5건, 경미 1건이다. 아래 판정은 실행 중인 연구 결과가 아니라 현재 실험 틀의 계약과 실행 경로에 관한 것이다. 학습, GPU, 노트북 실행, 본 평가를 수행하지 않았다. 합성 버퍼 PPO 동치 시험과 짧은 CPU 환경 단위 시험만 수행했다. 작성자의 완료 보고를 검증 근거로 사용하지 않았다.

학습과 평가를 시작하기 전에 반드시 고칠 것:

- X4a-01: BC와 PPO의 총 환경 결정 수를 하나의 예산으로 계산하고 F2에서 검사한다.
- X4a-02: 롤아웃 올림 후 실제 사용 예산을 비교하거나 마지막 롤아웃을 자른다.
- X4a-03: 평가 factory의 실제 집합과 요청 집합을 대조하고 동결 검사를 별도로 수행한다.
- X4a-04: 지도 내용과 실행 시 해석된 링크 조건을 해시 또는 불변 manifest로 고정한다.
- X4a-05: M7 분류를 모듈 옵션까지 반영한 실제 학습 분포에서 산출한다.
- X4a-06: M1과 bc_aux의 충돌을 사전 선언하거나 노드 라벨 변환을 구현한다.

## 2. 영역별 결함

### 공정성과 선택 경로

| 번호 | 심각도 | 파일:줄 | 재현 근거 | 영향 | 권장 수정 |
|---|---|---|---|---|---|
| X4a-01 | 치명 | `sim2d_gen2/learn/modules/bc_runner.py:52`, `:197`, `:200`; `sim2d_gen2/experiment/fairness.py:395` | `x4a_extra.py`: B0와 M2c E1 모두 total_decisions=100000을 넣어 F2 결과 `[]`. `runner_args`는 4회 x 2048=8192결정이며 실제 E1 루프는 이 두 인자만 사용한다. 학습은 실행하지 않았고 예산 산출과 실행 루프를 대조했다 | S1-1과 B0가 동일 예산 검사를 통과하지만 실제 학습 상호작용 수가 다르다. E1+E2도 BC 비용이 PPO 예산에 추가된다. 해당 노트 103줄은 BC 비용 포함 여부를 결정 대기로 남기지만, 검증기는 이 미결정을 막거나 알리지 않는다 | E1/E2 총합을 공통 예산에 포함하거나 명시적 별도 예산 arm으로 표시하고 F2에서 검사한다. 미결정 동안 실행 차단 |
| X4a-02 | 중대 | `sim2d_gen2/learn/spec_adapter.py:156`; `sim2d_gen2/experiment/fairness.py:395` | `x4a_probe.py`의 `budget`: 요청 1000, rollout 128은 1024결정, rollout 513은 1026결정. F2 오류나 경고 없음. F7 경고만 발생 | F2의 환경 결정 수 동일 계약을 보장하지 않는다. 차이는 설정에 따라 증가한다. 현재 기본 arm이 모두 같은 rollout을 쓰는 경우에는 이 반례가 발생하지 않는다 | 실제 예산 산출 함수를 F2와 학습기가 공유한다. learn.total_updates와 budget_unit 덮어쓰기까지 검사 |
| X4a-03 | 중대 | `sim2d_gen2/learn/evaluate.py:271`, `:274`, `:297`, `:306` | `x4a_probe.py`의 `factory_bypass`: train_v2 factory, 요청 split=test_id, unlock=None으로 결과 `[{split:test_id,map_id:TRAIN_MAP,unlock:null}]`. 에피소드 실행과 행 변환만 stub으로 바꾸고 evaluate_policy의 분기와 반복문은 원본 실행 | 제공된 factory는 horizon만 검사한다. 학습 지도를 선택 또는 보류 평가로 오표기할 수 있고, 이미 열린 보류 factory도 요청 집합과 동결 기록을 다시 검증하지 않는다. 기본 trainer는 올바른 select_factory를 넘기므로 기본 경로에서 실제 보류 누설이 일어났다는 뜻은 아니다 | factory.split, purpose, suite 경로와 cfg 일치 검사. factory 유무와 무관하게 실제 split에 require_unlock 적용 |

### 설정과 모듈 조합

| 번호 | 심각도 | 파일:줄 | 재현 근거 | 영향 | 권장 수정 |
|---|---|---|---|---|---|
| X4a-04 | 중대 | `sim2d_gen2/experiment/spec.py:73`, `:646`, `:731`; `sim2d_gen2/learn/spec_adapter.py:177`, `:230`; `sim2d_gen2/experiment/levels.py:127` | `x4a_probe.py`: MA_SLAM_SUITE_V2_ROOT를 suite_a, suite_b로 바꾸면 해시는 같고 해석된 경로는 다르다. register_condition('nominal', ..., replace=True)로 wifi5/e2e를 wifi24/unreliable로 바꿔도 같은 ExperimentSpec 해시다. 명시 suite_dir도 P 해시에서 제외된다 | 동일 해시만으로 동일 데이터와 조건을 보장할 수 없다. stamp는 선택 호출이고 현재 프리셋은 실제 파일 내용 고정을 강제하지 않는다. 두 가짜 경로에 다른 지도 데이터를 생성하거나 실행하지는 않았다. 다른 결과가 날 수 있다는 부분은 추정이고, 경로 및 조건의 달라짐은 직접 확인했다 | 경로 자체 대신 지도 파일 내용 manifest, 해석된 조건, 프로필 및 소스 버전 해시를 저장하고 실행과 재개 전에 재검증한다 |
| X4a-05 | 중대 | `sim2d_gen2/experiment/levels.py:196`; `sim2d_gen2/learn/modules/m7_degradation.py:76` | `x4a_extra.py`: link 목록은 기본값, module_options.link_randomizer.profiles=['wifi24_office']로 설정. 실제 모듈 profiles는 wifi24만인데 nominal(wifi5)을 `seen_seen`으로 분류한다 | 실제로 표본하지 않는 프로필을 본 조건으로 분류해 2x2 일반화 해석을 오염시킨다. 모듈 옵션은 정식으로 허용되는 경로다 | 생성된 모듈의 describe_training_distribution 또는 옵션을 정규화한 단일 분포 객체로 분류한다 |
| X4a-06 | 중대 | `sim2d_gen2/experiment/registry.py:360`; `sim2d_gen2/learn/modules/m2_guidance.py:347`, `:353` | `x4a_probe.py`: M1+M2c 조립과 정책 생성 성공. bc_aux.label에 15x15 관측과 64노드 마스크를 넘기면 `NotImplementedError: bc_aux supports cell actions only ... 225 ... got 64` | 학습 시작 전 조합 검사가 놓친다. 이 경로는 잘못된 결과를 조용히 내는 대신 PPO 보조 라벨 생성에서 중단한다. DAggerCollector는 codec.encode를 사용하므로 그 부분과 구분해야 한다 | bc_aux에 cell_codec 요구와 node_codec 충돌 추가. 지원하려면 저장된 노드 대표 칸과 교사 칸의 매핑으로 라벨 생성 |

### 용량 기록

| 번호 | 심각도 | 파일:줄 | 재현 근거 | 영향 | 권장 수정 |
|---|---|---|---|---|---|
| X4a-07 | 경미 | `sim2d_gen2/learn/evaluate.py:100`; `sim2d_gen2/learn/capacity.py:81` | `x4a_probe.py`: 15창 hidden16 aux0에서 B0 sum=21586, M3 sum=42034이며 capacity 기록과 일치. 평가 행에는 params=42034, info_class=train_privileged만 있고 actor_params 또는 params_scope 없음 | 파라미터 수 산술은 맞다. 다만 결과 행만 읽으면 M3 실행 정책 용량과 학습 critic 포함 용량을 구분할 수 없다. 모듈 노트 159줄의 표기 요구가 행 스키마에 명시적으로 반영되지 않았다 | trainable_params, actor_params, params_scope를 명시하고 표에도 학습 critic 포함을 표시 |

이전 X3/X3b의 링크와 전송 결함은 새 결함으로 반복하지 않았다. 수정 노트의 해결 선언만으로 재검증 통과를 주장하지도 않는다. 이번 범위에서 BC 예산 미결정과 M1+M2c 미지원은 실행 전 검사까지 해결되지 않았다는 점이 핵심이다.

## 3. F1부터 F12까지 위반 입력

`x4a_probe.py`가 각 위반 spec을 직접 생성해 검증기를 호출했다. F6은 설계대로 외부 capacity_record를 넘겼다.

| 항목 | 직접 넣은 위반 | 실제 검출 |
|---|---|---|
| F1 | 학습 시드 변경 | 오류 |
| F2 | 한 arm만 total_decisions 지정 | 오류 |
| F3 | 같은 집합 이름에 max_maps=2 | 오류 |
| F4 | argmax와 sample/온도1 혼합 | 경고 |
| F5 | B0를 train_privileged로 선언 | 오류 |
| F6 | B0 대비 파라미터 3배 | 경고 |
| F7 | 학습률 변경 | 경고 |
| F8 | M7a만 추가하고 일치 기준선 누락 | 오류 |
| F9 | R1 평가 지평 600으로 변경 | 오류 |
| F10 | unlock 없이 test_id 평가 목록 지정 | 오류 |
| F11 | selection_split=test_family | 오류 |
| F12 | 보고 통계를 rmst만으로 제한 | 경고 |

학습 시드 목록을 역순으로만 바꿔도 F1 오류가 발생한다. 따라서 순서 변경 누락은 없다. 같은 시드 집합을 허용하려면 정렬 후 비교할 수 있으나 현재 엄격한 목록 비교를 오염 결함으로 세지는 않았다. 같은 이름의 평가 지도 집합에 max_maps가 다른 경우 F3가 잡는다. suite_dir 차이는 F1/F3 필드에 포함되지 않는다. 동일 방법 두 arm에서는 중복 해시 M1 오류가 우연히 막지만 서로 다른 방법 사이의 지도 내용 동일성을 증명하는 검사는 아니다.

## 4. 모든 모듈 쌍 조립 결과

목록 슬롯은 합집합, 비기본 단일 슬롯은 유지하여 8종의 28쌍을 만들었다. 성공은 조립과 정책 생성만 의미하며 모든 조합의 학습이나 평가 성공을 뜻하지 않는다. 정책 슬롯이 충돌하는 M1+M2b는 별도로 residual_logits+node_codec을 만들어 실제 거부도 확인했다.

| 첫 모듈 | 상대 모듈별 결과 |
|---|---|
| M1 | M2a 성공, M2b 사전 거부, M2c 조립 성공 후 bc_aux 실패(X4a-06), M3 성공, M5m 성공, M7a 성공, M7b 성공 |
| M2a | M2b 성공, M2c 성공, M3 성공, M5m 성공, M7a 성공, M7b 성공 |
| M2b | M2c 성공, M3 성공, M5m 성공, M7a 성공, M7b 성공 |
| M2c | M3 성공, M5m 성공, M7a 성공, M7b 성공 |
| M3 | M5m 성공, M7a 성공, M7b 성공 |
| M5m | M7a 성공, M7b 성공 |
| M7a | M7b 성공 |

M1+M5m의 실제 노드 마스크 적용은 I1 해당 시험으로 별도 확인했다. M1+M3의 actor와 critic 입력 분리, M1+M7b의 추가 보조 입력 초기화도 모듈 시험과 I1 시험 범위에서 확인했다. M2c의 전체 BC 단계는 실행하지 않았다.

## 5. 질문별 판정

| 질문 | 판정 | 근거와 범위 |
|---|---|---|
| A1 | 결함(X4a-01, X4a-02, X4a-04) | F1~F12 기본 위반은 모두 검출. 실제 예산과 데이터 정체성은 불완전 |
| A2 | 결함(X4a-03, X4a-04) | train/select의 test_id, test_family, test_external 지정 6가지가 adapt에서 거부됨. 기본 공급기의 학습 300개, 선택 30개 ID 교집합 0. 노트북 10~13의 기본 변수는 train/val이며 명시 unlock 인자가 있다. 전체 지도 픽셀 해시 중복과 모든 우회 로더 경로는 확인하지 못함 |
| A3 | 결함(X4a-03) | 기본 trainer는 select_set 하나로 평가하고 best를 갱신한다. isolated_bundle의 깊은 복사와 원본 모듈 상태 불변을 직접 확인. policy는 공유하지만 eval/train 모드 복귀가 있다. 외부 factory 경로는 집합 검사가 부족 |
| A4 | 확인됨(문제 없음) | 검사한 기본 모듈 경로 한정. M1은 obs 0/1/3과 환경 마스크, M5m은 자기 계획 지도와 I0 성분 위치, M7b는 로봇별 로컬 링크/큐/ACK/정보 나이. M3 actor는 critic 입력에 불변이며 평가에서는 critic 입력을 만들지 않는 시험 통과. eval_suite 체크포인트 전체 CLI 재실행은 확인하지 못함 |
| A5 | 결함(X4a-05) | 기본 평가 전용 이름 거부와 M7 표본 시험 통과. randomize는 지수, 벽 손실, 그늘 표준편차, 속도만 바꾸므로 기본 평가 전용 프로필의 모든 필드와 같아지지는 않는다. 연속 값 근접의 거리 기준은 계약에 없고 모든 spread의 분포 겹침은 확인하지 못함 |
| A6 | 확인됨(문제 없음) | 원본 비교 시험 13개 통과. 추가로 합성 버퍼 시드 100/101/102, 매 시점 활성 행 변동, 번갈아 에피소드 종료로 변이하여 PPO 파라미터 최대 차이 0을 3회 확인. 수렴이나 학습 성능 동치 주장은 아님 |
| A7 | 확인됨(문제 없음) | M1 시험 18개 통과. codec mask, 관측 build, decode는 동일 obs와 원래 환경 action_mask에서 결정적으로 계산. 수집은 decode 뒤 env.step, 버퍼에는 노드 번호와 그 번호의 log_prob 저장. PPO는 저장 입력을 재사용. M5m이 있으면 action_cells 계산이 추가되어 항상 정확히 세 번이라는 표현은 맞지 않지만 대응 오류는 확인되지 않음 |
| A8 | 확인됨(문제 없음) | M2a 정렬, M7b 0 초기화, M3 수집/재계산/bootstrap 시험 통과. 비활성 행과 종료 처리는 A6 추가 변이로 확인 |
| A9 | 확인하지 못함(전체 재개 범위) | 정책/환경/조건/모듈/PPO salt가 분리됨. DAgger 혼합 salt도 별도. M7b 수집기 재개 시험 통과. 시드7/13의 첫 환경 시드가 387352343/2091321873이고 지도와 관측 해시도 다름. 실제 trainer 중단/재개와 BC 단계 재개는 학습 금지로 실행하지 않음. 분포 모듈끼리는 하나의 조건 RNG를 순차 소비하므로 모듈마다 완전히 독립이라는 주장은 할 수 없음 |
| A10 | 결함(X4a-06) | R1 원본 대비 무작위 창/실제 상태 시험 및 별도 16행 경계/조밀한 이웃/고장 정지 단일후보 변이에서 불일치 0. 복원 경로의 연결성과 자유 칸 통과는 확인. 환경 미세 이동 경로와 완전 일치는 확인하지 못함. 추론 교사 필요 표지는 I1 시험 통과 |
| A11 | 결함(X4a-07) | 실제 파라미터 합은 기록과 같으나 실행 actor와 학습 critic 포함 표기가 행에 분리되어 있지 않음 |
| A12 | 확인됨(문제 없음) | 무조건 서로소인 모듈은 아니다. 문서대로 belief_path는 서로 다른 믿음에서 겹칠 수 있고 폴백은 원래 마스크를 유지. 직접 유클리드 반례에서 실제 겹침 2칸, fallback_rate=0.5, overlap_cells=0 확인. overlap_cells가 폴백을 제외한다고 이미 문서화되어 있어 새 결함으로 세지 않음. 학습 행에는 collect_module_stats로 폴백 비율 기록. 평가 행의 동일 통계 노출은 확인하지 못함 |
| A13 | 결함(X4a-04) | 모듈 옵션 해시와 with_ 형식/범위 검증 시험은 통과. with_는 from_dict로 되돌아가며 형식 검증을 우회하지 않음. 다만 생성만으로 공정성 validate가 자동 실행되지는 않고 데이터/전역 레지스트리 외부 상태가 해시 밖 |
| A14 | 결함(X4a-06) | 28쌍 조립 표 참조. M2b+M1 거부 확인. 나머지 조립 성공을 전체 학습 성공으로 확대하지 않음 |
| A15 | 결함(X4a-01) | 프리셋 24종 확인. S1-0~7, S1-9~11의 방법 정의는 계획서와 일치하고 S1-8은 요인으로 생성. 학습 시드 기본 7/13/29/41/53, train_v2/val_v2 공유. 예산은 대부분 None, S1-7은 명시 x5, smoke만 256/시드7. 따라서 실행 가능한 동일 예산이 확정됐다는 판정은 할 수 없으며 BC는 지정 후에도 별도 예산 사용 |

A4, A7, A8의 확인됨은 적은 CPU 시험과 정적 경로 확인에 한정한다. 전체 런타임이나 미래 모듈의 모든 입력을 증명하지 않는다.

## 6. 실행 근거와 재현 방법

작업 디렉터리는 프로젝트 루트다. 모든 파이썬은 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe`를 썼다. runner와 재현 스크립트는 NUMBA_NUM_THREADS=1, OMP_NUM_THREADS=1, PYTHONDONTWRITEBYTECODE=1, NUMBA_CACHE_DIR=.tmp/x4_audit/numba, CUDA_VISIBLE_DEVICES 빈 값을 설정한다. 토치 스레드는 1 또는 2다. pytest 캐시는 끄고 임시 산출물을 지정 폴더로 보낸다. 시험 프로세스 제한은 파일당 55초다.

검증 실행 명령은 14회다. 시험 파일 실행 10회, 재현 스크립트 실행 4회이며 첫 probe는 ValidationReport.all 메서드를 속성으로 읽은 감사 스크립트 오류로 실패했다. 이를 스크래치에서 고친 뒤 재실행했다. 이 수는 파일 읽기, 검색, 스냅샷, git 상태 확인 명령을 제외한 검증 프로세스 수다. 셸 중괄호 경로와 rg 와일드카드 오류도 있었으나 구현 오류로 세지 않았다.

```powershell
& C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -B .tmp/x4_audit/x4a_runner.py test tests/gen2/<아래 시험 파일>
& C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -B .tmp/x4_audit/x4a_probe.py probe
& C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -B .tmp/x4_audit/x4a_extra.py probe
& C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -B .tmp/x4_audit/x4a_mutation.py probe
```

| 시험 파일 | 결과 | 추가 인자 |
|---|---|---|
| test_learn_parity.py | 13 통과 | 없음 |
| test_experiment_fairness.py | 17 통과 | 없음 |
| test_m1_nodes.py | 18 통과 | 없음 |
| test_m2_guidance.py | 16 통과, 2 제외 | `-k 'not bc_runner and not bc_fits'` |
| test_m3_privileged.py | 11 통과 | 없음 |
| test_m7_degradation.py | 12 통과 | 없음 |
| test_i1_integration.py | 17 통과, 7 제외 | `-k 'not trains_and_evaluates and not two_stages and not rows_of_learned and not spawn_mode'` |
| test_m5_partition_mask.py | 10 통과 | 없음 |
| test_experiment_spec.py | 51 통과 | 없음 |
| test_experiment_matrix.py | 8 통과 | 없음 |

합계 173개 통과, 9개 제외다. 파일별 로그와 재현 출력은 `.tmp/x4_audit/`의 각 test 이름.log, x4a_probe.log, x4a_extra.log, x4a_mutation.log에 있다. 마지막 matrix 시험의 CLI 필수 인자 오류 메시지는 해당 실패 조건을 검사하는 시험의 예상 출력이며 8개 모두 통과했다.

## 7. 확인하지 못한 것

- 실제 학습, 성능 평가, 수렴, GPU, 전체 trainer 재개, BC 최적화 단계의 중단 복구. 요청에서 금지했다.
- test_id/test_family/test_external 픽셀을 읽는 전수 해시 중복 감사. 보류 집합을 열지 않았다. 기본 train/select 지도 ID 교집합만 직접 확인했다.
- 모든 지도 및 상태에서 R1 교사 경로와 환경의 실제 이동 경로가 완전히 같은지. 목표 선택과 자유 칸 경로 성질만 확인했다.
- 전역 레지스트리나 지도 경로 변경 전후의 실제 성능 차이. 같은 해시로 해석된 실행 조건이 달라지는 것까지만 재현했다.
- M7 spread의 연속 분포가 평가 조건과 어느 거리까지 가까운지에 대한 전수 판정. 이름 기반 미본과 수치적 분포 분리를 구분해야 한다.
- 모든 쌍의 전체 수집/PPO/체크포인트/평가 실행. 조립 및 일부 조합 시험만 확인했다.
- `smoke.py`, `bench.py` 및 노트북의 전체 실행. 기존 결과나 저자 완료 보고로 대체하지 않았다.

## 8. 변경 범위 검증

프로젝트 구현, 시험, 노트북은 수정하지 않았다. 이번 감사가 작성한 영구 산출물은 이 보고서 하나이며 나머지는 `.tmp/x4_audit/`이다. 시작 시 이미 sim2d_gen2, tests/gen2, 여러 연구 문서와 노트북이 미추적 상태였고 기존 그림, legacy_control_baselines.py, 04 노트북 등에 변경이 있었다. 따라서 단순히 미추적 디렉터리가 보인다는 이유로 이번 감사의 변경으로 세지 않았다. 코드와 시험 SHA-256 스냅샷 및 종료 상태 대조 결과는 아래에 추가한다.

종료 검증: 구현 및 시험 86개 파일의 SHA-256 변경 0건이다. `git status --short` 시작/종료 차이는 다음과 같다.

```text
?? docs/research/audit/20261119_X4a_learner_modules_config.md
```

감사 결론: 결함 7건(치명 1, 중대 5, 경미 1)이다. 치명 항목은 BC 예산의 F2 누락이며, 중대 항목은 롤아웃 올림 예산 차이, 평가 factory 집합 검증 누락, 외부 실행 조건의 해시 누락, 실제 M7 분포와 분류 불일치, M1과 bc_aux 충돌 선언 누락이다. 검증 실행 명령 14회에서 시험 173개가 통과했고 프로젝트 구현 및 시험 파일의 무변경을 SHA-256과 git 상태로 확인했다. 새 감사 산출물은 이 보고서와 무시된 .tmp/x4_audit 자료이며, 시작 시 존재하던 다른 작업자의 변경은 그대로 유지됐고 이번 상태 차이에 별도 병행 산출물은 없었다.
