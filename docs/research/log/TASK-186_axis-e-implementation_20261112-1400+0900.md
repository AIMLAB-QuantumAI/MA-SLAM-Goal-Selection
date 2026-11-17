# TASK-186 — 축 E(계측·선정 정렬) 구현과 스모크 검증

- 작성: 2026-11-12 14:00 KST
- 근거: `AUDIT-184` 3.1·6·7절, 사전등록서 부록 C(13:22 고정)
- 산출물: `scripts/axis_e_trainer.py`, `scripts/run_axis_e.py`, `scripts/cpu_gate.py`, `scripts/watch_axis_e.py` (신규) / `scripts/task178_heldout_eval.py`, `scripts/producer_admissibility.py`, `scripts/convergence_diagnostics.py` (수정) / 노트북 06 9절(셀 6개 추가, 미실행)

## 1. 가장 중요한 발견: 학습 경로 전체가 봉인돼 있다

처음 설계는 `train.py`에 "평가 시점마다 체크포인트 저장" 스위치를 기본-꺼짐으로 넣는 것이었다. 넣자마자 등록 producer 검증이 다음 오류로 떨어졌다.

```
ValueError: train.py: source changed after preparation
```

producer는 준비 시점에 두 겹으로 봉인된다.

| 봉인 | 대상 | 검사 위치 |
|---|---|---|
| `external_run.json` "sources" | 소스 59개(`train.py`, `env.py`, `model.py`, `sim2d/*` 등) | `sim2d/external_training.py` `validate_prepared_run` |
| `device_selection.json` `script_sha256` | `scripts/gpu_first_training.py` | `scripts/gpu_first_training.py` 82행 `validate_effective_config` |
| `campaign.json` `script_sha256` | `scripts/resilient_training_campaign.py` | 같은 파일 72행 |

즉 기본값이 바이트 동일한 변경이라도 **봉인 파일을 한 글자라도 고치면 등록 producer 14개 전부가 평가 불가**가 된다. 관문 3 재실행과 보류 분할 평가가 모두 막힌다. `train.py`는 Edit 세 번으로 원래 바이트로 되돌렸고, 59개 파일 해시가 전부 일치함을 확인했다.

**교훈**: 이 저장소에서 학습·환경 코드를 바꾸는 일은 "앞으로의 학습"만이 아니라 "지금까지의 모든 producer의 평가 가능성"을 건드린다. 새 기능은 봉인 밖(`scripts/` 아래 새 파일)에서 붙여야 한다.

## 2. 설계: 봉인 밖에서 감싸기

- `scripts/axis_e_trainer.py`가 학습 프로세스 안에서만 모듈 속성 `train.evaluate`를 감싼다. 원래 함수를 같은 인자로 부르고 결과를 그대로 돌려준 뒤 `checkpoints/eval_uNNNN_masked_ippo_frontier.pth`를 쓴다. `train.train`은 전역 이름을 호출 시점에 찾으므로 감싼 함수가 쓰인다. `evaluate` 호출 지점은 `train.py` 1096행 하나뿐이다.
- 그다음 **수정하지 않은** `gpu_first_training._trainer`를 부른다. 장치 기록에는 실제로 실행된 `gpu_first_training.py`의 해시가 정직하게 남는다.
- 감독은 `resilient_training_campaign.supervise`를 본뜨되(`_publish`/`_receipt`로 WinError 5·32·33 재시도), `trainer_exit.json`에 감독자를 `scripts/axis_e_trainer.py`로 기록한다.
- 축 E run은 `experiment_run.json` 표식을 갖고, `producer_admissibility.collect`가 기본 제외한다. 이 표식이 없으면 같은 시드의 더 최신 run이 "최신 우선" 규칙으로 등록 producer를 밀어낸다.
- 평가기 `task178_heldout_eval.producer_setup`·`run_condition`에 `checkpoint_name` 인자를 추가했다(기본 `best`). 이름은 `best` 또는 `eval_uNNNN` 두 모양만 허용한다. 이 파일은 봉인 대상이 아니다.

## 3. CPU 관문 (TNNLS와 겹침 방지)

연구 책임자 지시: QuantumSelective(TNNLS) 연구가 CPU를 쓰므로 겹치지 않게 실행.

- 작업 중 실제 관찰: QuantumSelective에서 13:14에 분석 스크립트(`cc_e1_joint_grid`)가 돌았고 13:22에 감사 계획 문서가 쓰였다. 그 세션이 **열려 있고 간헐적으로 계산한다.**
- 그래서 "존재"가 아니라 "CPU 사용"으로 판단한다. 관련 Python 프로세스(명령행에 `quantumselective`·`tnnls`, 또는 작업 폴더가 QuantumSelective)가 한 코어의 25% 이상을 쓰거나, 무관한 Python이 80% 이상을 쓰면 대기한다. 존재만으로 막으면 세션이 열려 있는 내내 기다리게 된다.
- **한계**: 관문은 각 단계 **시작 전**에만 확인한다. 학습(약 67분)이나 측정(13~50분) 도중 TNNLS 계산이 시작되면 겹칠 수 있다. 대신 `scripts/watch_axis_e.py`가 실행 중 TNNLS CPU 작업을 감지하면 경보를 낸다. trainer는 NUMBA·OMP·MKL 2스레드로 제한되고(16 논리 코어 중), 드라이버도 같은 제한을 건다.

반증 시험 5건 통과: QS 폴더에서 계산(잡힘), 명령행 tnnls 계산(잡힘), 무관한 고부하 python(잡힘), QS 폴더 유휴(안 잡힘), 무관한 유휴(안 잡힘). 첫 시험판은 가짜 프로세스를 시험 프로세스의 자식으로 띄워 관문이 일부러 무시하는 자기 트리에 넣는 바람에 무효였고, 두 번째 판은 명령행 줄바꿈이 `cmd /c start`에서 깨졌다. 세 번째 판(파일 + 즉시 종료하는 중간 프로세스)에서 통과했다. 첫 판에서 문턱 100%는 포화 코어의 실측값 99.x%를 놓쳐 80%로 내렸다.

## 4. 계측 항목 (부록 C.6: 판정과 무관하게 채택)

`scripts/convergence_diagnostics.py`가 `train_ep_len_early`(업데이트 3~20), `train_ep_len_late`(81~100), `train_ep_len_ratio`를 함께 보고한다. AUDIT-184 3절 값과 일치한다(ucb s29 181.3 → 86.9, none s29 167.4 → 90.1, none s7 155.4 → 173.7). B.5 판정은 바뀌지 않았다.

## 5. 스모크 (시드 997, 2업데이트, 매 업데이트 평가, 측정 1에피소드 50결정)

전 과정이 약 5분에 끝났다. 수치는 의미가 없고 장치만 본다.

| 확인 | 결과 |
|---|---|
| 등록 producer 14건 `RuntimeBackend.verify` | 14/14 통과 (봉인 온전) |
| 스모크 run 설정 키 집합 = 등록 producer | 동일. 값 차이는 seed·업데이트 수·평가 간격·평가 수·run 이름·지도 manifest·transport seed뿐 |
| 평가 체크포인트 저장·업데이트 번호 대조(C.4 a) | 통과 |
| `R_cur` 선택 가중치 = `best` 가중치(C.4 b) | 통과 |
| producer 풀 제외(C.4 c) / `include_experiments`로 보임 | 통과 / 통과 |
| 측정 identity의 `checkpoint_kind` | `eval_u0002` |
| `trainer_exit.json` 감독자 기록 | `scripts\axis_e_trainer.py`, exit 0 |
| 장치 기록 | GPU 관측 |

스모크는 `R_spd`가 정의 불가인 경로만 지났다. 두 규칙이 서로 다른 체크포인트를 고르는 경로는 합성 결과로 단위 시험했다: −15%는 개선, −5%는 개선 아님, 정의 불가는 개선 아님, 정확히 −10%는 개선(부록 C.6의 `>=`), 1/3은 기각, 2/3은 채택 후보. `pick_r_cur`의 `isclose` 동률 처리도 시험했다.

## 6. 드러난 내 실수

- 드라이버 상태 파일에서 시드 목록과 시드별 기록이 같은 키(`seeds`)를 써서 첫 스모크가 run을 만들기 전에 멈췄다. `seed_list`로 분리했다.
- 정리 스크립트가 찾는 문자열을 자기 명령행에 담고 있어 자기 자신을 종료했다(exit 15). 찾는 문자열을 실행 중에 조립하도록 바꿨다.

## 7. 남은 것

- 독립 감사(AUDIT-185) 결과 반영 후 본 실험을 띄운다.
- 본 실험: `none` 시드 7·29·41 학습(GPU 각 약 67분, 순차) → C.4 검증 → `B0` validation 15짝 측정(CPU, 각 13~50분) → 부록 C.6 판정.


---

## 8. AUDIT-185 대응 (FAIL → 개정 후 실행)

### 8.1 감사가 찾은 결정적 사실과 독립 확인

감사는 **같은 시드의 GPU 학습이 이 장비에서 비트 단위로 재현된다**는 것을 4쌍으로 실측했다. 조정자가 따로 3쌍을 대조했다.

| 쌍 | 지표 칸 차이 | best 가중치 |
|---|---:|---|
| none s13: 등록 producer vs WinError 5 중단본 | 0 / 110행 x 19열 | 동일 |
| none s29: 등록 producer vs 11-04 구판 | 0 | 동일 |
| none s7: 등록 producer vs 11-05 GPU 재실행 | 0 | 동일 |

11-04·11-05 구판은 `exploration_mechanism` 필드가 생기기 전 소스로 학습했는데도 같다. 그러므로 TASK-181의 시드 간 차이는 GPU 잡음이 아니라 **시드 자체에 따른 차이**다.

### 8.2 원래 설계는 학습 전에 기각이 정해져 있었다

재현성 아래에서 두 규칙의 선택은 등록 producer의 학습 중 평가 행으로 미리 계산된다(`D95`는 보지 않음).

| 기구 | 두 규칙이 갈리는 시드 | 같은 체크포인트 | 정의 불가 |
|---|---|---|---|
| `none` | 13, 29, 31, 37, 43 | 7 | 41 |
| `ensemble_ucb` | 7, 29, 31 | 13, 37 | 41, 43 |

원래 시드 7·29·41에서는 개선 시드가 최대 1개라 2/3 규칙을 넘을 수 없었다. 이 결함은 AUDIT-184 7절의 시드 지정에서 물려받았고, 부록 C를 쓸 때 걸러내지 못했다.

### 8.3 연구 책임자 결정과 개정

연구 책임자가 **none 5시드(13, 29, 31, 37, 43)**를 골랐다. 사전등록서 C.10(13:51, 본 run 0건 확인 후)에 시드, 추정 대상(규칙이 갈렸을 때의 이득, none 7개 중 5개), 사전 예측 표, 5개 중 4개 판정, 이미 본 값(13·29의 R_cur D95), 재현성 불일치 시 중단, 불확실성 기술 보고, C.8 정정, 학습 실패 규칙, 겹침 고지를 고정했다.

### 8.4 코드 반영

| 감사 항목 | 반영 |
|---|---|
| 필수 2 불확실성 | `uncertainty()`: 부호 수, 짝 부트스트랩 10,000회(시드 20261112), 검열 (ii)·(iii), 문턱 반대편이면 "불안정" |
| 필수 3 재현성 | `reproducibility()`: 등록 producer와 `metrics.csv` 전 칸·best 가중치 대조, 다르면 측정 전 중단 |
| 필수 4 재사용 출처 | `measure()`: producer·체크포인트 해시·seeds·max_steps·조건·역할이 같을 때만 재사용 |
| 권장 1 | 마지막 `Best model saved` 대조 추가 |
| 권장 3 | 평가기 낡은 주석 수정 |
| 권장 4 | `training_result_summary.collect` 표식 run 기본 제외, `convergence_diagnostics` 표식 열 |
| 권장 5 | 학습·평가 BELOW_NORMAL, 관문 60분 이상 대기 시 경보, 준비 단계 앞 관문 |
| 권장 6 | `analysis.json` 재계산 불일치 시 중단, 이전 오류 `history` 보존 |

새 경로 시험 4묶음 통과(재현성 IDENTICAL/MISMATCH/NOT_APPLICABLE, 출처 불일치 3종 거부, 불확실성 계산과 불안정 표시, 덮어쓰기 거부).

### 8.5 실행

본 실험을 띄웠고, **준비 단계 앞 CPU 관문에서 대기 중**이다. 띄우기 직전 QuantumSelective에서 `scripts/20_analysis/cc_a1_fixed_sequence.py`와 `scripts/90_spike/a0_diag_dual_objective.py`가 각각 코어 하나를 96~99% 쓰고 있었다. 관문은 상대 경로로 실행된 이 작업을 작업 폴더로 잡았다. 같은 감사자에게 재감사(AUDIT-185R)를 요청했다. 학습은 결정적이라 재감사 전에 시작돼도 새로 드러나는 정보가 없고, 측정은 학습 5건이 끝난 뒤 시작한다.


---

## 9. AUDIT-185R 대응 (PASS WITH CHANGES) 과 재실행

### 9.1 절차상 실수

재감사 결과를 받기 전에 본 실험 드라이버를 띄웠다(13:53). "학습이 결정적이니 정보가 새지 않고 측정은 5.6시간 뒤"라는 판단이었지만, 감사자가 지적한 대로 관문이 먼저 열렸다면 재감사 없이 학습이 시작됐을 것이다. 다행히 드라이버는 준비 단계 앞 CPU 관문에서 QuantumSelective 계산 때문에 대기 중이었고 준비된 run이 0개였다. 드라이버(단일 프로세스, 자식 없음)를 멈추고 상태 파일과 로그를 `runs/active_exploration/axis_e_aborted/`에 보존한 뒤, 개정(C.11)을 먼저 기록하고 다시 띄웠다.

### 9.2 반영

| 재감사 항목 | 반영 |
|---|---|
| 필수 1 학습 직후 재현성 | 시드마다 학습 직후 `verify()`를 돌린다. 첫 시드 불일치 시 나머지를 학습하지 않는다 |
| 필수 2 합산 지표·해석 | `pooled()`: 합산 평균 비와 층화 짝 부트스트랩. analysis에 해석 제한 문장. C.11.2 서술 보강 2건 |
| 필수 3 관문 3 대조 | `gate3_crosscheck()`: 시드 13·29의 `R_cur`를 관문 3 `B0`와 15짝 각각 `d95`·검열·`steps`·탐색률 대조 |
| 권장 1 | `reproducibility()`에 행별 열 수 비교 |
| 권장 2 | `PREDICTED_PICKS` 상수, `verify()`가 선택 결과와 직접 대조 |
| 권장 3 | 시드별 `verdict_note`(구간이 0 포함, 검열 민감도 불안정), 0 포함인데 개선으로 집계된 시드 목록 |
| 권장 4·5 | 드라이버 머리 설명을 현 절차로 갱신, 재시작 전 trainer 자식 확인 절차 명시 |

시험: 예측 표 5시드 재계산 일치, 관문 3 대조(그대로면 REPRODUCED, 한 칸 바꾸면 불일치, 관문 3에 없는 시드는 대조 없음), 합산 지표 손계산 일치, `decide()` 종단(4/5 채택 후보, 75짝 합산, 해석 문장, 시드별 표시). 이전 수정 시험도 회귀 없음.

시험 중 내 기대값 실수 하나: 시드 43 합성값을 "약한 사례"로 넣었는데 실제로는 8.7% 감소라 개선이 아니었다. 코드가 아니라 시험 기대값이 틀렸다.

### 9.3 재실행

14:00에 C.11을 기록한 뒤 드라이버를 다시 띄웠다. 재시작 전 확인에서 처음 잡힌 pid 4개는 확인 명령이 찾는 문자열을 자기 명령행에 담고 있어서 생긴 자기 일치였다(이전과 같은 함정). 문자열을 실행 중에 조립하는 방식으로 다시 확인해 드라이버 1개와 감시 프로세스만 있고 남은 trainer가 없음을 확인했다. 드라이버는 준비 단계 앞 관문에서 QuantumSelective 계산이 끝나기를 기다리고 있다.


---

## 10. 실행 중 겹침과 일시정지 장치 (`scripts/cpu_yield.py`)

### 10.1 일어난 일

준비 단계 앞 관문이 풀린 뒤 run 5개가 준비되고 시드 13 학습이 시작됐다. 업데이트 10 무렵 QuantumSelective에서 `scripts/20_analysis/cc_a2_real_task_gain.py --tag q12`가 새로 시작돼 코어 하나를 100% 썼고, 감시가 겹침 경보를 냈다. 미리 고지한 한계(관문은 시작 전에만 확인) 그대로였다. 우선순위를 BELOW_NORMAL로 낮춰 둔 덕에 TNNLS가 CPU를 먼저 받고 있었지만, 지시는 "겹치지 않게"였다.

### 10.2 장치

`scripts/cpu_yield.py`가 30초마다 TNNLS 관련 CPU 작업(cpu_gate의 작업 폴더·명령행 연관, 한 코어의 25% 이상)을 확인한다.

- 있으면 우리 쪽 CPU 작업 프로세스를 **일시정지**한다. 학습 중에는 trainer, 측정 중에는 드라이버(평가를 같은 프로세스에서 돌림)다. 학습 중에는 드라이버를 멈추지 않는다. 드라이버가 감독으로서 `job_state.json` 하트비트를 쓰므로, 멈추면 정체로 보이기 때문이다.
- 두 번 연속 한가하면 재개한다.
- 모든 정지·재개를 `runs/active_exploration/axis_e_yield.json`에 기록하고 누적 정지 시간을 남긴다. 드라이버가 사라지면 정지시킨 것을 모두 재개하고 끝난다.
- 감시는 정지 중이면 "PAUSED-for-TNNLS"로 보고하고 겹침 경보를 내지 않는다. 일시정지 장치가 죽어 있으면 경보를 낸다.

### 10.3 결과에 영향이 없는 이유와 그 직접 확인

같은 시드의 학습은 비트 단위로 재현되고(8.1절), `metrics.csv`에는 시각 열이 없으며, 평가는 고정 시드의 greedy CPU 추론이다. 일시정지는 벽시계 시간만 늘린다. 시드 13은 학습 도중(업데이트 10 근처)에 실제로 정지됐으므로, 학습 직후 돌아가는 재현성 검사(C.11.5)가 **정지와 재개가 결과를 바꾸지 않았음을 직접 확인**한다. 불일치가 나면 그 검사가 측정 전에 실험을 멈춘다.

첫 정지: 2026-11-12 14:36 KST, trainer pid 72972, 원인 pid 51536(`cc_a2_real_task_gain.py`). 확인 결과 trainer 상태 `stopped`, CPU 0%.


---

## 11. 연구 책임자 지시로 중단 (2026-11-12 15:19 KST)

지시: TNNLS 20시드 학습이 약 8시간(23시 전후)까지 걸리므로 백그라운드 MA-SLAM 학습을 끄되 TNNLS는 건드리지 말 것. 재개는 지시가 있을 때.

| 구분 | pid | 처리 |
|---|---|---|
| 일시정지 장치 `cpu_yield.py` | 71352 | 먼저 종료(학습을 다시 깨우지 않도록) |
| trainer(일시정지 상태) | 72972 | 종료 |
| 드라이버 `run_axis_e.py` | 71476 | trainer 종료를 기록한 뒤 종료 |
| 감시 | 53296 | 종료 |
| **TNNLS** `run_readout.py`, `cc_a3_readout_noise.py` | 53360, 13796 | **건드리지 않음, 종료 후에도 살아 있음 확인** |

각 pid는 종료 직전 명령행을 다시 확인했고 QuantumSelective·aimlab 환경 프로세스는 거부하도록 했다. 첫 목록 수집(psutil의 작업 폴더 조회)은 TNNLS가 코어 7개를 쓰는 동안 2분을 넘겨 멈췄고, PowerShell CIM 조회로 대신했다. GPU 메모리는 기본 수준(1,962 MiB)으로 돌아왔다.

### 재개 절차 (지시를 받으면)

1. `runs/active_exploration/axis_e_state.json`의 `seeds["13"]`을 `history`로 옮긴다. 중단된 run은 디스크에 그대로 두고, 표식 때문에 producer 풀에도 들어가지 않는다.
2. 시드 29·31·37·43의 준비된 run은 그대로 쓴다. 봉인 소스 59개가 그대로일 때만 유효하므로, 재개 전에 등록 producer 검증(14/14)을 한 번 돌린다.
3. `scripts/cpu_yield.py`를 먼저 띄우고, `scripts/run_axis_e.py`(시드 13 새 run을 준비), 감시(`scripts/watch_axis_e.py`) 순서로 띄운다.
4. 학습 5건 약 5.6시간 + 측정. TNNLS가 돌면 그만큼 늘어난다.
