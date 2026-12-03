# TASK-173 탐색 진단 계측 구현과 CPU 검증

**PARTIAL — 계측 구현과 CPU 검증은 PASS이며, 병행 notebook 변경 때문에 전체 보호 gate는 FAIL이다.** TASK-172 §4.3과 §9의 다섯 항목을 기본 off인 기록 경로로 연결했다. 변경 전 **128 passed, 1 skipped, 1 deselected**, 변경 후 **150 passed, 1 skipped, 1 deselected in 13.60s, exit 0**이다. 새 22개 CPU 사례가 포함된다. 실제 환경 생성·step·rollout, GPU, 실제 학습은 실행하지 않았다.

실제 저장소는 `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`이다. 기존 `train.py`, 탐색 모듈/테스트와 노트북의 미커밋 변경을 보존했다. 수정한 운영 파일은 `sim2d/training_exploration.py`와 최소 로깅 연결을 추가한 `train.py`다. `env.py`, `model.py`, 노트북, 기존 runs/results는 수정하지 않았다. Git staging/commit/push도 하지 않았다.

## 1. Opt-in API와 기록 위치

`PPOConfig.exploration_diagnostics=False`가 기본값이며 CLI는 `--exploration-diagnostics`다. 별도 검증 관측을 공급하는 선택 인자는 `--exploration-diagnostics-reference <validation-reference.npz>`다. NPZ의 필수 배열은 `obs: [rows,5,H,W]`, `mask: [rows,H*W]`이고 actor가 aux를 쓰면 `aux: [rows,aux_dim]`도 제공한다. pickle을 허용하지 않는다.

reference는 **Q 학습에 쓰지 않는 validation 관측 풀**에서 사전에 준비해야 한다. test/OOD 자료를 사용하지 않는다. 이번 CPU 검증의 reference는 합성 fixture이며 실제 검증 풀을 수집한 것이 아니다. 별도 관측 파일을 공급하지 않은 경우 `reference.available=false, reason="not supplied"`를 기록한다. fresh fit rollout의 첫 행들을 held-out으로 부르지 않는다.

직접 호출하는 API도 있다.

```python
recorder = ExplorationDiagnostics(reference_size=64)
recorder.set_reference(obs, mask, aux, provenance="declared never-fit validation pool")
result = explorer.fit_guarded(model, buffer, returns, next_update, diagnostics=recorder)
```

`fit`/`fit_guarded`는 기존 `q_loss`, `q_samples`, `boundary`를 보존하고 켜진 경우에만 `diagnostics` dict를 덧붙인다. trainer는 기존 `q_stats` JSON 로그에 이 dict를 기록한다. 수집 action 로그, 정규화 전 advantage와 완료 episode 자료는 PPO/Q 입력을 바꾸지 않고 recorder로 전달한다. actor-only 평가는 기존 `evaluate` 결과만 읽으며, 평가 episode 수가 0이면 가짜 성과 표본을 만들지 않는다. 요약 JSON은 `exploration_usefulness`라는 로그 항목으로 기록한다.

진단 이력과 reference는 Q/Adam 체크포인트 및 guard 입력에 포함하지 않는다. 재시작하면 진단의 previous-rollout/상관 이력이 새로 시작하므로 여러 세션을 분석할 때는 저장된 로그를 사용해야 한다.

## 2. 다섯 계측 항목

### 2.1 Head별 포함 표본 수와 loss

`fit`이 원래 생성하던 **동일한 membership draw**에서 active 행 중 실제 포함된 수를 head별로 센다. `heads[].included_samples`는 기존 `q_samples`와 달리 head별 bootstrap 포함 수다. inactive 행은 세지 않는다. 포함 표본이 없는 head는 count=0, mse=null이다.

`heads[].mse`는 각 minibatch의 **step 직전 선택 행동 오차를 포함 표본 수로 가중한 평균**이다. 회귀 중 Q가 바뀌므로 최종 Q의 전체 데이터 재평가 loss는 아니다. 기존 참여 head 평균과 공동 gradient clipping/Adam 갱신은 그대로다. 기존 `q_loss`의 mean-of-batches도 바꾸지 않았다. guard가 fit을 거부한 경우에도 이 count/loss는 제안된 fit의 기록이라는 `head_loss_scope`가 붙는다.

CPU 검증: membership count가 [1,2,0]이면 head MSE가 [1,0.5,null], 기존 q_samples=64 및 q_loss=0.75였다. 크기가 2와 1인 두 minibatch에서는 head MSE=14/3, 기존 집계 q_loss=5.75로 나와 표본 가중 진단과 기존 학습 통계를 구분했다. active 표본이 0이면 RNG를 소비하지 않았다.

### 2.2 고정 검증 행의 pairwise correlation과 disagreement

`ExplorationDiagnostics.set_reference`는 obs/mask/aux를 CPU에 복사하고 한 번만 설정한다. Q fit이 시작된 뒤 교체할 수 없다. 최대 `exploration_reference_size`개, 절대 상한 256행을 유지하며 추가 Q forward도 기존 `ensemble_batch_size`로 나눈다.

`prediction_diagnostics`는 유효 행동 셀을 펼쳐 모든 head pair의 Pearson correlation과 prediction MSE, 행별 masked argmax disagreement를 계산한다. 5개 head면 10쌍이다. 유효 셀별 head population std의 평균·분산·분위수도 기록한다. 상수 예측의 Pearson은 0이 아니라 null이다. all-invalid 행은 기존 policy의 action-0 fallback과 같다.

매 fit에서 **모든 active fit 입력**의 obs/aux 해시를 fixed reference와 대조한다. 같은 입력이 발견되면 reference를 영구적으로 오염 표시하고 해당 검증 결과를 unavailable로 남긴다. 학습 행을 제거하거나 membership을 바꾸지 않는다. 이 검사는 실행 중 관측한 정확한 입력 중복 검사이며, 공급자의 never-fit 선언이나 데이터의 의미적 독립성을 증명하지는 않는다.

`fit_guarded`는 제안 fit 뒤 진단 외에 **Q/Adam rollback이 끝난 실제 적용 Q**로 reference와 held-out MSE를 다시 계산한다. `q_state="applied_after_guard"`, `q_fit_rejected`가 붙는다.

CPU 검증: 5-head의 10쌍, 동일 head의 std/MSE=0, 부호 반전 head의 correlation=-1 및 argmax disagreement=1, 상수 head의 null correlation, invalid 셀 제외와 fallback을 확인했다. reference 복사 보존, 입력 중복 발견 시 영구 오염 표시, 거부·복원 뒤 실제 적용 Q의 disagreement=0도 통과했다.

### 2.3 Bias 크기와 선택·방문 분포

실제 수집에 사용한 actor logits, 적용 bias와 이미 뽑은 action을 기록한다. 추가 행동 표본을 뽑지 않는다. active 행의 유효 후보에 대해 실제 signed tilt의 평균·분산·p05/p50/p95와 절댓값 분포를 기록한다. 별도로 `strength * beta * head_std`의 **중심화·스케일링 전** 불확실성 항도 기록하며, 실제 적용 크기인 `bias`와 혼동하지 않도록 scope를 적는다. mean_only에서는 이 불확실성 항이 0이다.

actor baseline masked argmax와 tilted masked argmax의 변경 비율, 두 후보 histogram 및 차이를 기록한다. `argmax_count_delta`의 양수/음수는 어느 **로봇 중심 local action slot**이 결정론적 argmax 기준으로 늘거나 줄었는지를 뜻한다. 실제 sampled action histogram과 baseline 대비 다른 비율도 따로 있다. 이것만으로 동일 난수의 반사실적 sampled 행동이나 bias의 인과 효과를 증명하지 않는다.

또한 map content hash별로 active 로봇의 **decision 종료 시 실제 cell 위치** 방문 횟수를 기록한다. 이는 전체 경로의 방문 횟수나 continuous coverage가 아니다. map hash 및 위치 정보는 진단용이고 Q/actor 입력에는 전달하지 않는다.

CPU 검증: 한 후보의 bias를 올린 fixture에서 argmax 변경 비율=0.5, count delta=[-1,+1,0], 실제 선택 histogram=[0,2,0]이었다. invalid 셀과 inactive 행을 제외한 bias 분산=2, 불확실성 항 평균=2를 확인했다. 동일 지도 hash, 다른 지도 hash와 active 종료 위치 방문 count=[2,1]도 검증했다.

### 2.4 정규화 전 advantage 분산과 timeout 비율

`compute_gae` 직후, `ppo_update` 전에 active raw advantage의 population variance와 분포를 기록한다. 정규화된 minibatch advantage를 역산하지 않는다. 완료 episode에 한해 원래 reward 누적 return, success, timeout과 other 비율을 기록한다. fleet-lost 종료는 timeout과 구분하며, rollout 길이 때문에 잘린 미완료 episode는 분모에 넣지 않는다. 성공과 시간 한계가 동시에 참이면 성공으로 분류한다.

CPU 검증: active raw advantage=[0,2], inactive outlier=1000일 때 분산=1이며 원본 tensor는 바뀌지 않았다. 성공·timeout·기타 한 건씩이면 각각 1/3, 완료 episode가 없으면 timeout_fraction=null이었다.

### 2.5 이전 update rollout의 회귀 검증 경로

진단을 켜면 직전 update의 active rollout에서 고정된 첫 N개 obs/aux/action/return을 CPU에 복사한다. 다음 update의 fresh rollout을 Q fit에 사용하면서, 이전 표본의 **선택 행동 Q와 당시 GAE-return target 간 MSE**를 현재 fit 전후에 평가한다. 원래 Q 학습에 replay를 추가하지 않는다. guard 거부 뒤 after 값은 복원된 Q로 덮어쓴다.

로그에는 previous_update와 time_disjoint, 전체/head별 MSE, 현재 fit의 **전체 active 행 metadata**와 비교한 episode_disjoint 및 map_disjoint 부분집합의 행 수/MSE가 있다. episode ID는 수집 시의 완료 episode 순번이고 map ID는 grid shape/dtype/content의 SHA-256이다. 같은 지도를 다른 이름으로 공급해도 같은 hash로 묶인다. metadata가 없거나 실제로 분리된 행이 없으면 0행/null이며 분리를 추정하지 않는다.

이 자료는 **이전 update에서 이미 Q 학습에 사용된 historical validation**이다. 현재 fit에는 포함되지 않지만 전체 학습 이력에서 untouched인 일반화 시험셋은 아니다. 시간적 drift/망각을 볼 수 있는 간단한 진단이고, 엄격한 episode/map 일반화 성능은 별도 never-fit 분할이 필요하다. 첫 N행 표본의 대표성도 보장하지 않는다.

CPU 검증: 이전 두 표본의 fit 전 MSE=2.5가 Q 개선 후 0으로 줄었고, 다른 episode/map 한 표본의 MSE는 1→0이었다. previous_update=1, time_disjoint=true, 버퍼 원본 재사용 후에도 snapshot 유지, metadata 미확인 시 분리 0행/null을 확인했다.

## 3. 기각 기준을 위한 사람용 요약

`summarize_exploration_usefulness(updates, actor_only_evaluations)`는 인접 actor-only 평가 사이의 **이전 평가보다 뒤이고 현재 평가보다 앞인** update 진단을 모은다. 같은 update에서 Q fit 뒤 계산된 disagreement가 그 update의 이미 끝난 actor 학습 성과를 설명한 것처럼 연결하지 않는다.

각 구간에서 disagreement 평균, 이후 actor-only 원래 return 변화, 완료 training episode의 원래 return 평균 변화와 사용한 update ID를 반환한다. 구간 간 disagreement와 두 변화의 Pearson 상관도 반환한다. 원래 return 변화는 구간 내 관측 변화이며 bias의 인과 효과가 아니다. 표본 부족·상수 신호·결측 자료는 correlation=null이다. **자동 채택/기각 verdict는 생성하지 않는다.**

사람은 Q disagreement가 커져도 원래 return이나 actor-only 성능 변화가 개선되지 않는지를 보고 TASK-169 §8의 기각 기준을 검토할 수 있다. 같은 map/split/seed/보상/결정 예산의 none 대조군과 불확실성 보고가 여전히 필요하다. correlation 하나로 탐색 유용성을 인과적으로 주장할 수 없다.

CPU 검증: 세 구간의 disagreement 증가와 이후 actor-only/원래 return 변화가 함께 증가한 fixture에서 두 상관=1이었다. 같은 update의 과대 disagreement=999는 제외했다. 빈 자료 및 상수 신호의 미정 상관은 null로 남겼다.

## 4. 학습 동작 보존과 CPU 결과

변경 전 원본은 raw 경로의 `train.before.py`, `training_exploration.before.py`, `test_training_exploration.before.py`에 보존했다. 기존 테스트 함수는 수정하지 않고 새 fixture와 테스트를 덧붙였다.

- 변경 전 기준 묶음: 128 passed, 1 skipped, 1 deselected in 34.10s, exit 0.
- 최초 새 진단 선별 검사: 16 passed, 79 deselected in 15.85s, exit 0.
- 방문·가중치·원본 비교를 보강한 첫 전체 검사: 150 passed, 1 skipped, 1 deselected in 11.87s, exit 0.
- 최종 전체 검사: **150 passed, 1 skipped, 1 deselected in 13.60s, exit 0**.

skip은 aux checkpoint에 legacy aux-free 비교가 적용되지 않는 기존 항목이고, deselect는 실제 component constructor다. 전체 저장소 테스트나 실제 환경 성능 검사로 확대하지 않는다.

none의 기존 legacy action/GAE/PPO/parameter/optimizer/RNG byte 비교가 그대로 통과했다. ensemble_ucb, mean_only, random_tilt 각각에 대해서도 진단 on/off의 action·Q fit·guard 결과·Q/Adam 상태·RNG를 비교했다. 추가로 이번 작업 **이전 탐색 모듈 원본을 직접 import**하여 별도 reference와 이전 rollout 검증이 활성화된 두 연속 guarded fit을 비교했고 모든 상태와 RNG가 같았다. 이 결과는 제한된 CPU fixture의 동일성이다.

보호 파일 전체의 session 내 불변 gate는 **FAIL**이다. 최초 source 작업 전 SHA-256과 최종 CPU 검사 전 metadata에 비해 `notebooks/06_train_external_maps.ipynb`, `notebooks/08_simul_mockup.ipynb`가 실행 도중 바뀌었다. 이 작업의 파일 쓰기 대상에는 노트북이 없으며 외부 writer의 신원은 검증하지 않았다. 다른 작업의 신규 `scripts/run_exploration_comparison.py`도 실행 중 관측됐다. 해당 변경들을 되돌리거나 수정하지 않았다. 이 보고서의 PASS는 요청된 계측 소스와 CPU 검증의 완료 범위이며, 병행 변경된 노트북의 무결성/실행 승인을 포함하지 않는다.

raw의 `integrity.json`에 보호 파일 SHA-256/metadata 대조 및 변경 전후 소스 hash를 기록했다. 2,408개 중 위 두 notebook만 변경됐고 나머지 2,406개는 size/mtime/SHA-256이 같았다. `env.py`, `model.py`, vendor environment 및 기존 runs/results도 이 불변 집합에 포함된다. `compute_gae`, `ppo_update`, trainer의 `select_actions`, `evaluate` AST 및 기존 43개 top-level 테스트/fixture/helper 함수가 변경 전과 같았다. 이번 변경의 source delta는 `*.task173.diff`에 따로 보존했다. 최초 verification runner는 PowerShell의 native stderr를 중단 예외로 취급하는 설정 때문에 traceback을 온전히 저장하지 못하고 exit 1이었다. stderr 수집 방식을 고친 뒤 전체 보호 gate의 실패 및 구체적인 변경 파일을 그대로 기록했고, 이 실패를 성공으로 바꾸지 않았다.

재현 명령은 실제 실행한 `logs/raw/TASK-173_exploration-diagnostics_20261109-135500+0900/final_cpu.ps1`이다. 프로젝트 Python, CPU tensor, CUDA_VISIBLE_DEVICES 비움, PYTHONDONTWRITEBYTECODE=1, OMP/MKL thread=1을 사용했다. 최종 pytest exit 0과 별도 전체 보호 gate exit 1을 분리해 남긴다. source AST/hash 및 diff-check 증거도 보존한다.

## 5. 남은 실행 검증과 결론

추가 reference forward, CPU snapshot/hash, exact quantile과 로그 때문에 진단을 켠 실행의 시간·메모리 비용은 늘어난다. 기존 Q 비용 gate의 수치를 실측 total VRAM이나 진단 비용 포함 상한으로 확장하지 않았다. GPU peak/time, 실제 학습 효과, calibration, actor-only 개선, 충분한 episode/map 일반화는 아직 검증하지 않았다.

다섯 계측 경로와 기각 기준 요약 함수가 준비됐으므로, **계측 측면에서는 never-fit validation reference를 공급한 새 opt-in 실행에서 GPU 사전 점검인 bounded smoke test를 시작할 수 있다.** 병행 변경된 06/08 노트북을 launch에 쓰려면 조정자가 그 변경 주체와 최종 source identity를 확인해야 한다. 이번 작업은 GPU 점검이나 실제 학습을 실행하지 않았다. Primary log는 `docs/research/logs/TASK-173_exploration-diagnostics_20261109-135500+0900.md`이며 task index에 완료 범위를 추기한다.
