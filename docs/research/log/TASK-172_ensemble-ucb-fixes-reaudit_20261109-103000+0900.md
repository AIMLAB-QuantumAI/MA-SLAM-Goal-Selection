# TASK-172 ensemble UCB 필수 수정 독립 재감사

감사 완료 상태는 **PASS**이며, 06/07/08 노트북에 대한 최종 권고는 **CONDITIONAL PASS**다. 경계 KL guard, Q 비용 사전 거부, 표현·tail 설정, 두 대조군과 actor-only 평가를 직접 확인했다. **기본 `none`과 실행 비활성 gate를 유지한 실험적 옵션·설명 반영은 가능하다.** 실제 opt-in 실험을 활성화하기 전에는 아래의 미완성 진단 계측 계획을 보완하고, 별도 승인된 GPU smoke에서 peak/time을 확인해야 한다. 성능이 검증된 기본 학습법으로 채택하는 권고는 아니다.

TASK-171A/B의 결론을 증거로 대체하지 않았다. 현재 운영 소스를 읽고, 보고된 CPU 테스트 128개를 직접 재실행했으며, 기존 테스트를 import하지 않는 별도 `audit172.py`로 핵심 반례와 거부 동작을 재현했다. 운영 코드·기존 테스트·노트북·runs/results는 수정하지 않았다.

| TASK-170 §11 조건 | 판정 | 독립 확인 결과 |
| :--- | :--- | :--- |
| 1. 경계 분포 guard와 계측 | PASS | 정확한 masked categorical KL, max-row gate, Q·Adam 복원, 강도 backtracking과 trainer 연결을 확인했다. 순위 반전과 1→0 전환을 재현했다. 보장은 reference 행에 한정된다. |
| 2. Q 비용 preflight | PASS | 활성값·Adam·gradient·scratch·device data·reference/inference의 별도 Q 추정이 있다. 상한 이내 head/batch 증가로도 2 GiB 예산을 초과하면 학습 부작용 전에 ValueError가 발생했다. |
| 3. 표현·target·이전 조건 명세 | CONCERN | 요청된 표현 정정, terminal 명세, tail config/CLI, smoke warning과 실제 완료 카운터는 PASS다. 원래 §11이 추가로 요구한 head 다양성 등의 진단 계측 항목·판정 기준 준비는 불완전하다. |
| 4. 비교 대조군과 provenance | PASS | mean_only는 beta=0의 Q 평균, random_tilt는 Q·optimizer 없는 관측별 고정 무작위 보정이다. evaluate는 모든 mode에서 actor-only이며 HEAD와 AST도 같다. 신규 run/source identity 경로를 확인했다. |

이 표의 PASS는 구현과 제한된 CPU 검증에 대한 판정이다. 학습 성과, 전체 상태공간의 KL 제한, confidence calibration, 동등 계산 예산 또는 전체 trainer resume를 뜻하지 않는다.

## 1. 범위와 사전 상태

- 실제 저장소: `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`. Orca 작업트리에 프로젝트가 없어 dispatch가 사전 승인한 경로를 사용했다.
- HEAD: `29dde78272edc921b7f0a7a8268b53a7b7ca40cb`.
- 사전 미커밋 변경에는 `train.py`, task index, notebooks 05/06/07/08, TASK-169/170/171A/171B 문서와 새 탐색 모듈·테스트가 있었다. 기존 변경을 보존했다.
- 판정 기준: 네 조건의 실제 실행 연결 확인, 128개 CPU 회귀 묶음 재실행, 별도 합성 반례·preflight·대조군 검사, 보호 파일 보존이다. GPU·실제 환경 생성/step/rollout·실제 학습은 범위 밖이다.
- 상세 보고서는 이 파일이다. [primary log](../logs/TASK-172_ensemble-ucb-fixes-reaudit_20261109-103000+0900.md), [raw evidence](../logs/raw/TASK-172_ensemble-ucb-fixes-reaudit_20261109-103000+0900/), `docs/research/index/004_TASK_LOG.md`의 추기 행을 함께 남긴다.
- `AGENTS.md`가 가리킨 번호 포함 decision/template 파일은 없었다. 현재의 `docs/research/decision/DECISIONS.md`와 `docs/research/template/TASK_LOG.md`를 읽었다.

## 2. 조건 1: 경계 분포 guard — PASS

### 2.1 소스와 실행 순서

`sim2d/training_exploration.py:113-125`의 `categorical_kl`은 mask의 유효 행동만 대상으로 float64 `Categorical` 간 forward KL을 구한다. 전부 invalid인 행은 기존 actor와 같은 action-0 fallback을 쓴다. `_kl_stats`는 mean과 max를 모두 반환하고, gate는 평균 대신 **max**를 사용한다.

`fit_guarded`는 PPO가 끝난 actor를 한 번 평가해 고정하고, 직전 buffer의 처음 N개 active obs/mask/aux를 복제한다(`training_exploration.py:254-288`). Q와 Adam을 CPU에 snapshot한 뒤 실제 `fit`을 호출한다. 같은 강도에서 Q 변경 KL의 max가 `exploration_boundary_kl`을 넘으면 두 상태를 함께 복원한다(`:289-302`). 다음 강도의 적용에서는 Q 변경과 합친 KL 및 강도 변경 자체의 KL을 모두 검사하고 요청 강도로 이동하는 양을 반씩 줄인다(`:303-327`). 따라서 요청이 0이어도 이전 강도와의 사이 값으로 완화할 수 있다. actor-only→tilted, tilted→actor gap도 기록한다.

정상 trainer는 수집과 PPO 동안 Q/강도를 고정하고, `record_completed_update` 다음에 `fit_guarded`를 호출한다(`train.py:1015-1024`). 다음 반복 시작에서 무조건 `set_update`로 guard 결과를 덮어쓰는 호출은 없다. `set_update`는 공개 schedule helper로 남아 있으므로 외부 임의 호출까지 막는 API는 아니다.

### 2.2 독립 재현

별도 감사 fixture는 zero actor logits, 동일한 5개 head, 두 유효 행동, beta=1, 강도=1로 만들었다. 기존 테스트의 fixture나 helper를 import하지 않았다.

| 검사 | 제안 KL max | 적용 결과 |
| :--- | ---: | :--- |
| Q=(-1,1)→(1,-1) | 1.5231883119115295 | Q 제안 거부, Q·비어 있지 않은 Adam 상태 복원, 최종 KL=0 |
| 실제 Adam 회귀: 선택 행동 target=10, lr=3 | 0.404023867748317 | 첫 head가 (-1,1)→(1.2322692871,1)로 실제 순위 반전한 뒤 Q·Adam 복원, 최종 KL=0 |
| 고정 Q, 두 update의 강도 1→0 요청 | 0.32781332547273745 | 2회 backtrack, 적용 강도=0.75, 최종 KL=0.014883805928720968 |

NumPy float64 softmax와 직접 합산으로 구한 첫 반례의 KL은 1.5231883119115297이다. TASK-170의 인용값 1.5231882334와는 약 7.85×10⁻⁸ 차이가 있다. 같은 조건의 정밀도 차이이며 0.035 한계를 넘는다는 결론은 같다. `independent-probes.json`에 모든 경계 통계를 보존했다. 기존 테스트의 one-changing-row/64 fixture, float32 logits 합산 뒤 float64 KL, mask/aux, 작은 Q 변화와 강도 변화의 합산 검사도 이번 128개 실행에 포함됐다.

### 2.3 reference 범위 제한을 실제 반례로 확인

독립 추가 검사에서 reference_size=1로 두고 첫 행의 Q 차이를 0, 나머지 행의 Q를 (-1,1)로 만들었다. Q를 반전해도 reference KL=0이므로 제안이 채택됐고 reference 밖 행의 KL은 1.5231883119였다. **guard는 표본 reference의 한계이며 모든 관측에 대한 제한이 아니다.** 이 결과는 코드의 명시된 범위와 일치하므로 구현 FAIL로 보지 않는다. 다만 노트북에서 이를 “전체 분포 KL 상한”으로 표현하면 안 된다. 시간·로봇 순서의 첫 N행은 대표성 보장도 없다.

## 3. 조건 2: 별도 비용 preflight — PASS

`estimate_ensemble_cost`는 파라미터와 gradient, Adam 두 moment에 16 bytes/parameter를 할당하고 optimizer scratch, 전체 head의 활성값, device fit 데이터와 membership, reference/inference 공간을 합산한다(`training_exploration.py:66-110`). membership 기대값으로 비용을 할인하지 않는다. fit/no-grad inference의 batch도 독립 `ensemble_batch_size`로 나눈다(`:234-245,366-384`). head 상한 8, Q batch 상한 256, reference 상한 256이 실제 validation에 연결된다(`:19-21,44-52`).

기존 rollout buffer gate는 `train.py:525-548,588-603`에 남아 있고, Q gate는 그 뒤 별도로 호출된다(`:604-607`). `train()`의 첫 호출이 이 validation이므로 logging/env/actor/Q 생성보다 앞선다(`train.py:924-931`). Q 생성자도 실제 aux dimension으로 다시 검증한다(`training_exploration.py:185-194`).

독립 검사에서 `setup_logging`, `make_env`, `build_model`, Q 생성자를 호출하면 실패하도록 교체하고 **실제 `train(bad_cfg)` 진입**을 호출했다. 모든 사례가 해당 부작용에 닿기 전에 ValueError로 끝났다. 실제 학습은 시작하지 않았다.

대표 shape는 16 agents, rollout=128, crop=33, aux=46, 5 heads, Q batch=128, PPO epochs=4다. 실제 head 파라미터 수와 비용 합계를 별도 산술로 대조했다.

| 항목 | 직접 확인한 결과 |
| :--- | :--- |
| Q parameter 수 | 64,325 |
| weight·gradient·Adam 두 moment | 1,029,200 bytes |
| forward/backward 활성값 allowance | 1,293,557,760 bytes |
| Q 추정 합계 | 1,488,236,472 bytes = 1.3860282227 GiB |
| Q MAC/update 추정 | 1,015,720,488,960 |
| head=8, 나머지 동일 | 상한 이내지만 Q 2.114 GiB > 기본 예산 2 GiB로 거부 |
| Q batch=256, 나머지 동일 | 상한 이내지만 Q 2.719 GiB > 2 GiB로 거부 |
| head=9 / Q batch=257 | 해당 정수 상한 위반으로 각각 거부 |
| MAC budget=1 | Q MAC 예산 초과로 거부 |
| 위 거부 사례의 기존 rollout buffer 추정 | 모두 0.04401016235 GiB, 기존 8 GiB gate 미만 |

두 gate의 거부 원인이 분리된 것을 직접 확인했다. 추정된 feature+concat 값은 활성값에 포함된 비교 항목이므로 합계에 중복 계산하지 않는다.

이 비용은 **Q 전용 공학적 추정**이다. actor, 전체 host stack 복제, CPU rollback, CUDA allocator/workspace 등을 합친 total VRAM 상한이나 실측 시간은 아니다. random_tilt의 Q 비용=0도 hashing/CPU 전송의 실제 비용=0이라는 뜻은 아니다. 이 한계를 문서에 명시하면 실험 옵션 소개를 막지 않는다. 실제 GPU 실행 전 별도 smoke/peak/time 확인은 여전히 필요하다.

## 4. 조건 3: 표현·target·tail — CONCERN

### 4.1 요청된 표현 정정은 PASS

`wording-grep.txt`에 운영 코드와 TASK-169의 line-number 포함 검색 결과를 저장했다. 오래된 표현이 검색된다는 이유만으로 미수정이라고 판정하지 않았다. 문장의 긍정/부정과 정오표의 우선순위를 직접 읽었다.

- `training_exploration.py:6`은 disagreement를 unvalidated heuristic으로, calibrated confidence가 아니라고 명시한다. `train.py:114`도 unvalidated UCB의 opt-in 옵션이다.
- `training_exploration.py:192-193,377-383`은 하나의 공유 Adam, 표본이 있는 head의 평균 loss, 전체 head의 단일 norm clipping이다. 독립 Adam 5개라는 구현은 없다.
- `training_exploration.py:345-351`은 action-conditional lambda-return 회귀이며 optimal Q-learning 또는 unbiased MC가 아님을 적는다. 실제 target은 기존 GAE return이다. std 계산의 `unbiased=False`는 분산 추정 옵션이므로 무편향 return 주장으로 혼동하지 않았다.
- TASK-169의 기존 “독립 Adam”(`:90`)과 “마지막 update는 actor-only”(`:76`)는 역사적 본문에 남아 있다. 그러나 §11 첫 문단(`:202`)이 충돌하는 본문을 정오표로 대체한다고 명시하며, §11.1–11.4(`:206-242`)가 optimizer, calibration, target, annealing 잔존 보장 및 평가/provenance를 정확하게 정정한다. 이번 작업에서 원문은 수정하지 않았다.
- terminal/time-limit은 둘 다 bootstrap을 끊고 일반 rollout 절단은 next-active old V로 bootstrap한다는 현재 의미가 문서화됐다. continuing-task time-limit 보정을 새로 구현했다는 주장은 없다. 해당 CPU target fixture도 이번 실행에서 통과했다.

### 4.2 tail 설정과 경고도 PASS

`exploration_actor_only_tail_updates`는 config, CLI와 parse 경로에 연결된다(`train.py:119,1183-1185,1249`). `scheduled_strength`는 total_updates=10, tail=3에서 update 8/9/10의 강도 0을 요청했다. 독립 호출의 전체 schedule은 JSON에 보존했다.

total_updates=1, tail=1의 실제 로깅 함수 호출 결과는 다음과 같다.

```text
incomplete annealing (smoke): total_updates=1 retains start strength; actor-only transfer is unverified
actor-only tail incomplete: completed=0 requested=1; annealing alone does not establish actor-only performance
```

강도는 1이며 완료 tail은 0이다. 완료 카운터는 collection/PPO에서 사용한 강도로 **다음 경계 변경 전**에 기록된다(`train.py:1020-1022`, `training_exploration.py:220-231`). 따라서 마지막 PPO 뒤에만 0이 된 경우를 완료 tail로 세지 않는다. guard가 0 요청을 지연하면 실제 tail이 짧을 수 있다는 warning도 구현되고 테스트됐다. 요청 tail과 완료 tail을 같은 값으로 제시해서는 안 된다.

### 4.3 원래 §11의 진단 계측 준비는 미완성

TASK-170 §11 조건 3은 표현 정정 외에 **head 다양성·Q fit·원래 advantage·actor-only 검증의 계측 항목과 기준 준비**도 요구했다. TASK-169 `:183`에는 disagreement, 보정 크기, advantage 분산과 empirical covariance, actor-only 성능의 후속 측정 계획과 정성적 기각 기준이 있다. 그러나 TASK-171A/B의 소스와 정오표에는 head별 membership/표본 수·loss·쌍별 prediction correlation, 회귀 검증 분할 및 그 판정 기준의 구체적 준비가 없다.

현재 `fit`이 반환하는 것은 집계 `q_loss`, active `q_samples`뿐이다(`training_exploration.py:364-385`). 후자는 head별 bootstrap 포함 표본 수가 아니다. 경계 KL/gap과 tail 카운터는 새로 기록하지만, head별 진단이나 원래 advantage의 분산을 기록하는 경로로 확대되지는 않았다. 그러므로 **“필수 수정 3 전체가 모두 완료됐다”는 TASK-171B의 요약은 원래 §11 전체 기준보다 넓다.** 사용자 요청의 표현·tail·warning 재현 범위는 충족했다.

이것은 설명과 비활성 옵션을 노트북에 반영하는 것을 막을 코드 결함은 아니다. 다만 실제 opt-in 실험을 열기 전에 별도 계측/분석 계획에서 다음을 준비해야 한다. head별 포함 표본 수와 loss, 고정 검증 행의 쌍별 prediction correlation/disagreement, bias와 선택/방문 분포, 정규화 전 advantage 분산 및 timeout 비율, 시간·episode·map 단위 회귀 검증 분할, 실제 완료 tail과 actor-only 평가를 기록할 위치·시점·판정 기준이다. 결과를 보고 유리하게 기준을 바꾸지 않도록 실험 전에 정해야 한다. 이번 감사가 그 운영 계측을 구현하거나 calibration 임계값을 검증한 것은 아니다.

## 5. 조건 4: 대조군·actor-only 평가·provenance — PASS

### 5.1 mean_only

`_unit_bias`는 mode가 mean_only이면 config의 beta와 관계없이 beta=0을 사용한다(`training_exploration.py:241-244`). Q head와 shared Adam, 회귀, 비용 gate는 UCB와 같다.

독립 fixture에서 두 head의 유효 행동 예측을 (0.5,-0.5), (0.5,1.5)로 두었다. 두 행동의 평균은 같고 disagreement만 다르다. config beta=100이어도 mean_only bias=(0,0)이었다. 같은 Q를 UCB, beta=1로 해석하면 bias=(-0.33333334,0.33333334)였다. UCB 보너스가 mean_only에 남아 있지 않음을 직접 확인했다. 기존 collect/PPO replay/실제 fit CPU fixture도 통과했다.

### 5.2 random_tilt

`RandomTilt`는 빈 ModuleList와 optimizer=None을 사용하고 fit은 0개 표본을 반환한다(`training_exploration.py:412-440`). obs/aux와 seed의 SHA-256으로 private CPU generator를 만들고 uniform[-1,1] noise를 centering/mask한다(`:421-437`). Q 예측은 읽지 않는다. 두 동일 synthetic score를 `ucb_bias`의 정규화 helper에 전달하는 것은 학습 Q 앙상블 할당이 아니다.

독립 검사에서 Q 생성자와 Adam을 실패 sentinel로 막아도 생성과 bias 계산이 통과했다. parameter=0, optimizer=None, fit samples=0, nonzero bias와 global torch RNG 불변, 행 역순 replay의 정확한 동일성을 확인했다. 기존 테스트는 aux 변경·chunk/permutation·checkpoint·global NumPy/Python RNG까지 추가 검사한다.

같은 관측은 같은 잡음을 받는다. 매번 새 독립 잡음을 주입하는 정책이나 실제 Q tilt의 표본별 RMS/분산·계산 시간을 맞춘 대조군은 아니다. 이 차이는 TASK-169 정오표와 모듈 docstring에 명시됐다. 이 범위에서 실험 대조군으로 수용한다.

### 5.3 evaluate와 신규 run identity

`train.evaluate`는 모델 logits에 곧바로 argmax를 적용한다(`train.py:874-883`). exploration 생성·bias·select_actions 호출은 없다. HEAD의 evaluate AST와 현재 AST가 같다. 독립 mock evaluator에서 탐색 factory, 두 bias 메서드와 train.select_actions를 모두 실패 sentinel로 교체한 상태로 4개 mode를 실행했고 모두 actor의 지정 argmax 행동만 전달했다. 기존 8개 aux×mode mock fixture도 통과했다. mock의 보상/coverage 수치는 합성 검사 입력이며 환경 성과가 아니다.

`PPOConfig`/CLI의 기본값은 여전히 none이다(`train.py:114,1177-1178`). `sim2d/external_training.py:25-55,57-72,96-115,137-147`은 신규 config를 asdict로 준비하고 현재 sim2d 소스를 수집하며, 기록된 config/source hash의 변경을 거부한다. 새 모듈도 수집 대상이다. `iotj_training._verify`의 source set 검사도 남아 있다. source snapshot CPU 회귀 3개와 새 mode preflight fixture가 이번 128개에 포함됐다. 실제 prepared run을 만들지 않았고 기존 identity를 덮어쓰지 않았다.

비교의 동일 map/split/seed/원래 reward/결정 예산 및 비용 별도 보고는 TASK-169 §11.4에 명시됐다. actual matched experiment의 등록·실행 완료를 뜻하지 않는다. 옛 prepared run의 source identity를 현재 코드로 고쳐 재사용해서는 안 되며 신규 run이 필요하다.

## 6. CPU 재실행과 감사 자체의 실패 이력

프로젝트 interpreter를 사용하고 `CUDA_VISIBLE_DEVICES=''`, `PYTHONDONTWRITEBYTECODE=1`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`로 실행했다. PyTorch build는 `2.13.0+cu126`이지만 이 감사의 tensor/device와 테스트는 CPU다. CUDA build라는 사실을 GPU 실행으로 세지 않는다.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; $env:CUDA_VISIBLE_DEVICES=''; $env:OMP_NUM_THREADS='1'; $env:MKL_NUM_THREADS='1'
& .venvs/MA-SLAM-Goal-Selection/Scripts/python.exe -B -m pytest tests/test_training_exploration.py tests/test_model_aux.py tests/test_training_transport_config.py tests/test_external_source_snapshot.py -k 'not real_component_constructor' -q -rs -p no:cacheprovider --basetemp docs/research/logs/raw/TASK-172_ensemble-ucb-fixes-reaudit_20261109-103000+0900/pytest-tmp
```

결과는 **128 passed, 1 skipped, 1 deselected in 10.55s, exit 0**다. skip은 `tests/test_model_aux.py:157`의 aux checkpoint에 aux-free legacy 비교가 적용되지 않는 항목이다. deselect는 실제 component constructor다. 전체 저장소 테스트나 실제 환경 검증으로 확대하지 않는다. `pytest.txt`와 `pytest-exit.txt`를 새 raw 경로에 저장했고 과거 fixture scratch를 재사용하지 않았다.

독립 `audit172.py probes`의 최초 실행은 인용 반례 KL과 float64 계산값에 1e-10 동일성을 요구한 감사 assertion 때문에 exit 1이었다. 허용오차를 1e-6으로 수정한 뒤 모든 독립 probe가 exit 0으로 끝났다. 최초 `probes.txt`/`probes-exit.txt`와 최종 `probes-corrected.txt`/`probes-corrected-exit.txt`를 모두 보존했다. 운영 코드나 기존 tests를 고쳐 통과시킨 경우는 없다.

보조 source-evidence 생성의 첫 stdin 시도는 PowerShell pipe의 한글 패턴 손상으로 `re.error: nothing to repeat`가 났다. 이 실패는 guard/pytest의 실패가 아니다. 같은 호출에서 뒤의 무결성 검사는 exit 0이었다. evidence 추출을 UTF-8 파일의 별도 subcommand로 옮긴 뒤 `audit172.py evidence`는 exit 0이었다. 누락된 번호 포함 decision/template 경로 읽기도 현재 실제 파일로 대체했다.

## 7. 보호 파일과 이전 수정 결과 확인

감사 전후 `before.json`/`after.json`에서 **2,412개 파일, 2,752,509,883 bytes**의 경로·크기·mtime와 전체 내용 SHA-256을 비교했다. 변경은 0개다. 이 안의 기존 notebooks/runs/results는 2,406개 파일이다(54/375/1,977개). 이번 감사의 hash 검사는 과거의 metadata-only 검사보다 강하지만, 과거 수정 시점 전체 내용 hash를 소급 증명하지는 않는다.

| 파일 | 현재 SHA-256 및 확인 |
| :--- | :--- |
| env.py | `94b25431079d0a988f7a41aae610b3c659d7dfd68d117fcd1e215016c706eab3` |
| model.py | `8c35c909f9bc9c0963a93c67a866cc5c7e2c80dba664779bf5b7008c5aaee43f` |

두 hash는 TASK-170/171A에 기록된 값 및 TASK-171B의 사전 보호 inventory와 같고 `git diff -- env.py model.py`도 출력 없이 exit 0이다. model.py의 HEAD raw bytes까지 동일하다는 주장은 하지 않는다. 기존에 기록된 CRLF/LF 차이와 Git diff의 의미를 혼동하지 않았다.

추가로 TASK-171B `integrity-final.json`의 네 수정 파일 사후 hash(train/module/test/TASK-169)를 현재 파일에서 직접 재계산해 모두 일치시켰다. 그 문서의 Boolean 결과를 믿는 대신 실제 hash를 대조한 것이다. TASK-171B `before-protected.json`의 2,408개 항목도 현재 env/model hash 또는 notebooks/runs/results 경로·크기·mtime와 모두 맞았다. 과거 notebook/runs/results 내용까지 당시 hash로 비교한 것은 아니다.

이번 checkout의 environment 파일 수는 0이다. 제삼자 원본 207개의 전체 무결성을 검증했다고 주장하지 않는다. 실제 환경/외부 코드는 실행하지 않았다. 노트북 셀을 읽거나 수정하지 않았고 기존 runs/results와 manifest/checkpoint도 쓰지 않았다. Git은 status/diff/show/rev-parse의 읽기 전용 확인만 사용했으며 add/commit/push는 실행하지 않았다.

## 8. 최종 권고와 남은 우려의 수준

**최종 권고는 CONDITIONAL PASS다.** 06/07/08에 `none` 기본값, 명시적 실험 옵션, actor-only 평가와 아래 한계를 설명하는 비활성 config/UI를 반영할 수 있다. 이번 감사에서 노트북 자체의 셀 연결·실행을 검증한 것은 아니다.

| 남은 항목 | 노트북 반영에 대한 판단 |
| :--- | :--- |
| sampled reference 밖 KL, 첫 N행의 대표성 부족 | 문서에 명시하며 옵션 반영 가능. 전역 KL 보장·수렴 증거로 표시하지 않는다. |
| 요청 tail보다 실제 완료 tail이 짧을 수 있음 | 요청/실제 카운터와 warning을 함께 설명하면 반영 가능. end=0만으로 이전 완료를 주장하지 않는다. |
| random_tilt가 RMS/시간 일치 대조군은 아님 | 대조군 의미와 실제 비용 별도 보고를 명시하면 반영 가능. |
| head 다양성·회귀 검증·원래 advantage의 계측/기준 준비 부족 | 비활성 설명/config 반영을 막지는 않는다. **실제 opt-in 실험 활성화 전 보완해야 할 남은 조건**이다. TASK-170 전체 조건 무조건 완료로 표기하면 안 된다. |
| 실제 GPU peak/time 미검증 | 소개를 막지는 않는다. **실제 GPU 학습 전 별도 승인된 bounded smoke 확인 조건**을 유지한다. |
| 과학적 효과·calibration·적정 head/tail·전체 resume 미확인 | 실험적이라는 설명과 함께 반영 가능. 성과가 입증된 기본법으로 전환하는 근거는 없다. |

07/08의 평가에 Q나 random tilt를 추가하는 것은 이 권고 범위 밖의 알고리즘 변경이다. 이번 재감사는 코드를 고치는 과제가 아니므로 남은 계측이나 노트북 연결을 구현하지 않았다. 작성한 산출물은 새 TASK-172 상세 보고서, primary log, raw evidence와 task index 추기뿐이다.
