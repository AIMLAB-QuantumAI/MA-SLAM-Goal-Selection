# TASK-170 학습 시점 ensemble UCB 독립 감사

작성일: 2026-11-08. 감사 완료 상태는 PASS이며, 설계의 06/07/08 반영 권고는 **CONDITIONAL PASS**다. 현재 opt-in 구현을 성능이 검증된 기본 학습 방식으로 바로 채택하는 것은 승인하지 않는다. 아래 필수 조건을 수정한 뒤 기본값 `none`을 유지하는 실험 옵션으로 반영할 수 있다. 운영 코드는 수정하지 않았다.

감사 대상은 `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`의 현재 작업 파일이며 HEAD는 `29dde78272edc921b7f0a7a8268b53a7b7ca40cb`다. TASK-169 설계자의 설명을 증거로 대체하지 않고 수정 전 snapshot, 현재 구현, Git 내용, 기존 준비 config, 원문과 CPU 합성 검사를 직접 대조했다. primary log는 [[projects/MA-SLAM-Goal-Selection/docs/research/logs/TASK-170_independent-ensemble-ucb-audit_20261108-021100+0900|감사 작업 기록]]이며, raw evidence는 `docs/research/logs/raw/TASK-170_independent-ensemble-ucb-audit_20261108-021100+0900/`에 있다.

## 1. 판정 요약과 검증 범위

| 질문 | 판정 | 핵심 근거 |
| --- | --- | --- |
| 1. Q/강도 고정, 동일 tilted PPO, 경계 KL | CONCERN | update 내부 정합성은 통과한다. Q/강도 변경은 KL 밖이며 actor 고정 반례에서 KL=1.523188이다. |
| 2. 로봇별 관측/aux/mask 정보 경계 | PASS | 기존 component-local 입력 경계를 넘는 새 Q 입력은 없다. 실제 trainer의 KNN/grid/relay/frontier gate를 확인했다. 통신 전부가 packet-accounted라는 뜻은 아니다. |
| 3. GAE Q 교사와 bootstrap 다양성 | CONCERN | 행동 조건부 lambda-return 회귀로는 타당하지만 편향과 표본 부족이 남는다. 0.8 membership은 독립 posterior나 충분한 다양성의 증명이 아니다. |
| 4. flat return 및 uniform covariance 수학 | PASS | 조건부 주장은 맞다. uniform에서 covariance=0, expected-return gradient=(-0.25,0.25)를 재현했다. |
| 5. none 동일성, AST/hash, 73 CPU tests | PASS | 문서가 한정한 수치/RNG fixture 및 AST 동일성을 직접 재확인했다. 전체 파일·GPU·모든 궤적의 완전 동일성은 주장할 수 없다. |
| 6. actor-only 이전 및 annealing | CONCERN | 원래 보상으로 actor를 갱신할 경로는 있지만 유용한 탐색의 잔존 보장은 없다. 마지막 한 update만 actor-only인 일정은 충분성 증거가 아니다. |
| 7. 16대 계약과 비용 | CONCERN | 로컬 공유 파라미터 IPPO 의미는 유지된다. Q 활성값/SGD 비용이 기존 buffer 추정 밖이며 실제 장치 예산은 미검증이다. |
| 8. potential novelty 보류 | PASS | 미정의 후보를 활성화하지 않은 판단에 동의한다. 다만 동적/부분관측 자체가 불가능성 근거는 아니다. |

PASS는 질문에 적힌 범위의 타당성을 뜻하며 학습 성능 PASS를 뜻하지 않는다. 이번에는 CPU fixture만 실행했다. 환경 생성·step·실제 rollout, GPU 호출·학습·평가, 노트북 실행·편집, 기존 runs/results 변경, Git add/commit/push를 수행하지 않았다. 06/07/08 셀의 현재 연결은 이번 감사 대상에 포함하지 않았으며, 향후 연결 조건을 제시한다.

허용 기준은 사전에 다음으로 두었다. 8개 질문과 추가 항목 모두에 근거를 남기고, 보고된 pytest를 재실행하며, 독립 AST/hash/합성 수학 검사를 수행하고, 운영 소스·보호 산출물을 보존해야 한다. 코드가 정적 검사에 통과했다는 사실과 과학적 효과가 있다는 주장을 구분한다.

## 2. 질문 1: PPO 정합성은 통과하지만 경계 KL은 CONCERN

확인한 호출 순서는 `train.py:953-955`의 `set_update` → `train.py:961-969`의 수집 → `train.py:1001-1010`의 GAE/PPO → Q fit이다. `EnsembleUCB.set_update`는 강도만 정하며 Q optimizer는 `fit`에서만 호출된다(`sim2d/training_exploration.py:94-115,117-153`). actor optimizer는 `model.parameters()`만 받는다(`train.py:941-946`). Q forward는 `@torch.no_grad()` 안에 있고 batch normalization, dropout, 로봇축 pooling이 없다. 따라서 정상 trainer 호출 경로에서는 수집부터 해당 PPO의 모든 epoch까지 Q 파라미터와 강도가 고정된다. 외부에서 explorer를 임의 변경하는 API 사용까지 강제 봉쇄한 것은 아니다.

old log-prob는 `select_actions`의 masked actor logits + Q bias 분포에서 저장되고, new log-prob도 `train.py:786-799`에서 같은 frozen bias를 더해 계산한다. mask와 aux는 buffer의 동일 입력이다. entropy와 approx KL도 이 tilted 분포 기준이다. PPO의 분모를 actor-only로 바꾸는 오류는 없다. 기존 replay/actor update/Q freeze fixture를 직접 재실행했다. Q fit 후 남아 있는 `.grad` 텐서의 유무와 PPO에서 새 Q gradient가 생성되는지는 구별해야 한다. 정합성에 필요한 것은 PPO가 Q를 변경하지 않는다는 사실이다.

경계에서 다음은 별개 분포다.

$$ \widetilde\pi_{k}^{+}(a\mid o)=\operatorname{softmax}(z_{\theta_k^+}(o,a)+b_{Q_k,\alpha_k}(o,a)),\qquad \widetilde\pi_{k+1}^{-}(a\mid o)=\operatorname{softmax}(z_{\theta_k^+}(o,a)+b_{Q_{k+1},\alpha_{k+1}}(o,a)) $$

기존 KL은 이 두 분포를 비교하지 않는다. 새 rollout은 새 분포에서 수집하므로 이것 자체가 off-policy PPO 버그는 아니다. 그러나 critic/Q target의 정책 변화와 학습 안정성에 중요한 추가 변화다. 독립 검사에서 actor logits=(0,0), 5개 Q의 예측=(-1,1) → (1,-1), 강도=1, beta=1로 두었다. 이전 분포는 (0.119203,0.880797), 다음 분포는 (0.880797,0.119203)이며 정확한 KL은 **1.5231882334**다. 같은 Q로 replay하는 PPO KL은 0이다. 기본 `target_kl=0.035`가 이를 제한하지 못한다. 실제 Q fit이 이만큼 바뀌었다는 관측이 아니라, 현재 설계가 허용하는 합성 반례다(`independent-probes.json:boundary`).

추가로 기존 `train.py:809-826`은 optimizer step 전에 계산한 ratio로 step 뒤 KL을 기록하고, 임계 초과 시에도 현재 minibatch loop를 즉시 탈출하지 않고 epoch 끝에 탈출한다. 이는 TASK-169가 만든 회귀가 아니라 보존한 기존 한계다. `target_kl`을 엄격한 모든-step 상한으로 설명해서는 안 된다. bias의 개별 상한만으로 경계 KL이 0.035 이하가 되지도 않는다.

반영 전 필요한 수정은 고정 reference obs/mask/aux에서 Q fit 전후 및 다음 강도 적용 후의 정확한 categorical KL과 actor-only/tilted 간 KL을 기록하고, 경계 변화가 설정 한계를 넘으면 다음 수집 전에 강도 축소 또는 Q 제안 갱신 보류로 제한하는 opt-in guard다. PPO 중간에 Q나 강도를 바꾸어 해결하면 안 된다. Q 순위 반전과 2-update 강도 1→0을 포함한 CPU fixture가 필요하다. 선택한 경계 임계값은 protocol에 명시해야 한다.

## 3. 질문 2: 기존 정보 경계 내에서 PASS

`LocalActionQ.forward`는 한 로봇의 crop과 해당 aux만 읽고 좌표 채널과 **그 crop 내부의** 평균 feature를 붙인다(`sim2d/training_exploration.py:64-87`). mask는 Q 네트워크 입력이 아니라 유효 행동에 bias를 적용하는 단계에 사용된다. 다른 batch 행, 다른 로봇 전체 crop, coverage, joint action, 중앙 critic, 환경 객체는 전달되지 않는다. row independence fixture도 재통과했다. critic은 기존 `model.py:70-111,156-189`의 로컬 입력 기반 공유 모델이다.

실제 정보 생성 경로도 확인했다.

- `sim2d/component_maps.py:494-500,537-569`는 component belief 또는 transport 모드의 자기 belief로 gain/flow와 mask를 만든다. 다른 component의 로봇 위치는 member가 감지한 경우만 mask의 장애물 위치로 드러내며 나머지는 hidden 좌표로 바꾼다.
- `component_maps.py:586-595` → `sim2d/knn.py:25-62,129-148`는 통신 가능한 상태, 같은 component, 반경, K개 이웃을 거른다. aux는 이웃 특징, 자기 상태, 해당 belief에서 계산한 frontier hint다. 지도 크기/정규화 ID는 기존 고정 사전정보이며 새로운 전역 지도 누출은 아니다.
- `component_maps.py:619-633`과 `sim2d/kernels.py:618-682`는 해당 belief/overlay의 로컬 crop과 선택된 이웃만 관측에 쓴다. crop helper가 전체 위치 배열을 인자로 받는다는 사실만으로 모든 위치가 네트워크 입력에 유출되는 것은 아니다.
- `sim2d/training_exploration.py:15-28`은 local/component와 `comm.enabled is True`를 요구한다. 통신 disabled는 `sim2d/comm.py:148-203`에서 complete graph를 뜻하므로 이 거부가 필요하다.
- KNN/grid/relay 없음은 새 validator 하나가 아니라 `train.validate_config` → `validate_environment_options`, 실제 `train()` → `validate_training_contract` 조합이 강제한다(`train.py:550-582,914-916`; `sim2d/research_environments.py:18-49`). component의 `frontier_utility_coef=0`도 후자에서 검사한다. 독립 preflight에서 all-neighbors, relay, kinematic, global/shared, 통신 disabled, frontier coefficient 0.004를 모두 거부하고 유효 설정만 통과했다.

한정 사항이 있다. SHUTDOWN 행은 `component_maps.py:629-632`에서 global union 관측을 받는다. 그러나 singleton mask이며 PPO/Q는 active 행만 학습한다(`train.py:767-778`; `training_exploration.py:127-143`). Q에 batch normalization/행간 결합이 없어 그 행에서 다른 active 행으로 새 정보가 전달되지 않는다. 모든 행이 무조건 local belief만 본다는 문장은 부정확하지만, 학습하는 active 로봇의 경계는 유지된다.

또한 transport 모드에서도 현재 KNN 위치와 `known_failed` 정보는 별도 `MAP_DELTA` 지연을 거치지 않는다(`component_maps.py:299-343,588-595`). 기존 환경의 정보 가정이다. 이번 Q는 이를 추가하지 않지만 `comm.enabled=True`만으로 모든 정보의 실제 전송비용·지연이 모델링된다는 주장은 할 수 없다. instantaneous component 공유도 허용되므로 현재 IoT-J의 transport 조건은 `sim2d/iotj_training.py:34-40`의 별도 preflight까지 유지해야 한다. 완전한 통신 프로토콜 검증이나 기존 환경 전역의 무누출 증명은 이번 PASS 범위가 아니다.

## 4. 질문 3: GAE 회귀와 head 다양성은 CONCERN

`train.py:707-735`의 GAE-return은 수집 당시 V를 사용한 lambda-return이고, Q fit은 그 원래 return의 선택된 행동 열에만 squared error를 계산한다(`training_exploration.py:117-153`). actor PPO가 끝난 뒤 fit하더라도 target tensor는 old V에서 만든 값으로 고정된다. optimum Q-learning, EMAX TD target, 무편향 Monte Carlo return으로 부르는 것은 잘못이다. target에 미래행동을 모두 greedy 최적으로 가정하는 연산은 없다.

다음은 관측한 코드로부터의 추론이다. lambda<1, 부정확한 V, 부분관측 aliasing, 다른 로봇의 정책 변화 때문에 target bias가 생긴다. 선택된 행동만 관측하는 것은 action-conditional on-policy 회귀로서는 허용되며, 무작정 inverse propensity weighting을 추가할 필요는 없다. 하지만 거의 선택되지 않은 후보의 값을 검증해 주지 않으며 UCB에 의한 표본 선택과 오차가 서로 강화될 수 있다. fresh rollout 한 번의 chronological minibatch pass만 사용하고 replay/독립 검증 분할도 없다. 연속 시간과 16개 로봇 행의 상관을 Bernoulli row mask가 없애지는 않는다.

종료 경계는 특히 명시해야 한다. `train.py:967-968`은 terminated 또는 truncated를 같은 done으로 buffer에 넣고 `compute_gae`는 bootstrap을 0으로 만든다. 독립 한-step fixture에서 reward=0, V=10, last V=10, done=True이면 target=0이다. continuing time-limit로 해석하면 참고 target은 gamma×10=9.9가 된다. 반대로 명시된 finite-horizon objective의 실제 terminal이면 0이 맞다. 따라서 무조건 버그라고 판정하지 않지만, 지금 문서만으로 허용할 bias인지 결정할 수 없다. 기존 PPO에도 있는 처리를 Q가 그대로 물려받는다.

초기 파라미터와 membership의 난수 추출은 head별로 다르다. 그러나 **하나의 Adam 객체**가 전체 Q parameter를 관리하고 head loss를 평균한 뒤 **전체 Q의 단일 gradient norm**으로 clip한다(`training_exploration.py:90-91,135-151`). Adam moment 자체는 parameter별이지만 독립 optimizer 5개와 같은 구현이라고 쓰면 안 된다. global norm/평균 loss 때문에 유효 step 크기가 결합된다. TASK-169의 “독립 Adam” 표현은 수정해야 한다.

membership 0.8이면 두 head가 모두 포함하는 행은 기대상 전체의 0.64, 포함 행 집합의 큰 표본 Jaccard 근사는 2/3이다. 모든 5개 head에서 제외되는 확률은 0.00032다. 이는 대부분 데이터를 공유한다는 뜻이며 정확도나 유효 epistemic uncertainty의 calibration 증거는 아니다. 같은 bootstrap 교사 오차를 공유하므로 다 같이 틀리면서 표준편차가 작아질 수 있다. `ensemble_size>=2`도 다양성 하한을 보장하지 않는다. Q 평균에 큰 공통 return offset이 있으면 raw absolute score로 정규화하는 분모가 커져 같은 상대 차이도 약해진다(`training_exploration.py:54-58`). reward shift에 탐색 강도가 불변인 설계도 아니다.

실험용 proxy로 사용하는 것은 가능하다. 반영 전에는 문서의 optimizer/target 표현을 바로잡고, head별 loss/표본 수/쌍별 prediction correlation, 유효 후보의 disagreement와 bias 범위, 선택 확률·방문 빈도, 원래 advantage 분산과 timeout 비율을 기록하도록 준비해야 한다. 시간·episode·map 단위로 분리한 Q 회귀 검증 및 beta=0 mean-only/고정 무작위 tilt 비교 계획도 필요하다. 0.8을 임의로 다른 수로 바꾸거나 distillation을 추가하는 것은 이 감사의 결론이 아니다. 다양성이 충분하다는 경험적 판단은 향후 승인 실험까지 미확인이다.

## 5. 질문 4: 수학적 주장은 조건부 PASS

local 원문 `thesis/raw/The Entropy Mechanism of Reinforcement Learning for Reasoning Language Models.md`의 PDF p.8 Lemma 1, p.9 Proposition 1/Theorem 1과 대조했다. 고정 상태의 tabular vanilla expected policy gradient에서 다음은 맞다. 신경망 파라미터 공유·clipped PPO 전체에 대한 등호는 아니다.

$$ \Delta H\approx-\operatorname{Cov}_{a\sim\pi}(\log\pi(a),\Delta z_a),\qquad \Delta z_a=\eta\pi(a)A(a) $$

두 행동에서 logits=(0,0), 원래 expected return=(0,1)이면 다음과 같다.

$$ \pi=(1/2,1/2),\quad A=(-1/2,1/2),\quad \nabla_z J=\pi\odot A=(-1/4,1/4),\quad \operatorname{Cov}_{\pi}(\log\pi,\pi A)=0 $$

독립 float64 autograd에서도 gradient=(-0.25,0.25), covariance=0을 얻었다. eta=0.01 update 후 entropy는 0.69314718056 → 0.69314405557로 감소한다. uniform은 entropy의 정지점이므로 일차 변화가 0이고 이차 변화가 남는다는 뜻이지 policy gradient 자체가 0이라는 뜻이 아니다. `independent-probes.json:uniform`에 값을 보존했다.

고정 상태·동일 continuation policy에서 **모든 유효 행동의 참 expected Q가 동일**하면 expected advantage는 0이다. Q의 임의 불일치나 bias가 참 보상 차이를 창조하지 못한다는 서술은 옳다. 다만 한 rollout에서 return이 우연히 같다는 관측과 이 조건은 다르다. stochastic GAE의 유한표본 gradient, critic 오차, entropy bonus, 다른 로봇 정책의 동시 변화까지 모두 0이라는 뜻도 아니다. 현재 joint policy에서 동률이라고 모든 이후 joint policy에서도 동률인 것은 아니다. TASK-169의 한계는 이 조건부 의미로 읽어야 한다.

## 6. 질문 5: none 경로의 제한된 동일성은 PASS

TASK-169 §7의 environment 변수, interpreter, pytest 인자와 `--basetemp`까지 그대로 재실행했다. 기존 TASK-169 출력 파일은 덮어쓰지 않았고 이번 stdout만 새 raw root에 저장했다. pytest가 재생성하는 기존 `pytest-tmp-delivery`의 6개 fixture 파일, 총 6,567 bytes는 먼저 새 evidence로 복사해 보존했다. 이 과거 scratch의 재생성 외에 TASK-169 기록을 수정하지 않았다.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; $env:CUDA_VISIBLE_DEVICES=''; $env:OMP_NUM_THREADS='1'; $env:MKL_NUM_THREADS='1'; & .venvs/MA-SLAM-Goal-Selection/Scripts/python.exe -B -m pytest tests/test_training_exploration.py tests/test_model_aux.py tests/test_training_transport_config.py -k 'not real_component_constructor' -q -rs -p no:cacheprovider --basetemp docs/research/logs/raw/TASK-169_training-ensemble-ucb_20261108/pytest-tmp-delivery
```

결과: **73 passed, 1 skipped, 1 deselected in 5.69s, exit 0**. skip은 `tests/test_model_aux.py:157`의 aux checkpoint에 대한 aux-free legacy comparison 미적용이다. checkpoint의 strict loading 이후 skip하는 구조지만 이 skip이 aux-free 출력 동등성을 검증한 것은 아니다. deselect는 실제 component constructor test이며 제약상 실행하지 않았다. `pytest-exact-rerun.txt`, `pytest-exact-exit.txt`에 보존했다.

독립 검사 스크립트는 TASK-169의 verifier를 import/실행하지 않고 별도로 작성했다. 결과는 다음과 같다(`independent-source-verification.json`).

- 수정 전 snapshot의 SHA-256이 보존된 직전 train hash와 같다.
- `build_model`, `compute_gae`, `evaluate`, `make_env` AST가 원본과 같다.
- selector/PPO의 문서화된 opt-in branch와 인자만 제거하면 AST가 같다.
- 기존 검사보다 추가로 `train`과 `validate_config`를 default-none 분기 및 빈 checkpoint unpack에 한해 정규화한 AST도 원본과 같다. 이것은 기본 흐름의 정적 증거이며 실제 장시간 end-to-end 실행 증거는 아니다.
- fixture는 seed 7/29 × aux 0/3 × 16행의 초기화, sample/log-prob/V, GAE, PPO 후 model/Adam/RNG byte 동일성을 확인한다. 신규 Q 모듈은 none 경로에서 생성되지 않으므로 해당 RNG 소비도 없다.

| 파일 | TASK-169 직전과 현재 작업 파일 SHA-256 | Git 검사 |
| --- | --- | --- |
| env.py | `94b25431079d0a988f7a41aae610b3c659d7dfd68d117fcd1e215016c706eab3` | HEAD blob과도 byte 동일 |
| model.py | `8c35c909f9bc9c0963a93c67a866cc5c7e2c80dba664779bf5b7008c5aaee43f` | diff 없음, HEAD는 LF/작업 파일은 CRLF 차이가 있으며 정규화하면 동일 |

`git diff -- env.py model.py`는 exit 0이고 출력이 없다. model HEAD blob의 raw SHA-256은 `bda39da6cd96ce28e9a32d932b15f7c2dfc42e09b901988538ee8d217889ef7b`다. 따라서 “수정 전후 hash 동일”은 참이나 “두 파일 모두 HEAD raw bytes까지 같다”는 결론은 거짓이다. 이 차이를 감추지 않았다.

새 dataclass 항목이 config JSON과 checkpoint config metadata에 추가되므로 **전체 artifact 완전 동일**은 아니다. 또한 기존 준비 run의 source identity에 새 파일과 변경 train이 없으므로 옛 run을 현재 소스로 재사용할 수 없다. 표본 `20261104_174310_646b3aee7af9/external_run.json`을 읽어 새 module이 source set에 추가됨을 확인했다. 기존 `sim2d/external_maps.py` hash 차이도 있었으며 이는 이번 감사나 Q 모듈이 만든 변경으로 귀속하지 않는다. 신규 준비의 `_collect_source_paths`는 새 module을 포함한다(`sim2d/external_training.py:25-55`; `sim2d/iotj_training.py:70-84`). 과거 manifest를 새 hash로 덮어써 해결해서는 안 된다. 향후 opt-in에는 새 run preparation이 필요하다.

## 7. 질문 6: actor에 남는다는 보장은 CONCERN

tilt가 고정된 동안 actor logits의 policy gradient가 원래 return으로 갱신되므로 유용한 trajectory를 actor에 학습시킬 **경로**는 있다. 별도 teacher action 모방이 반드시 있어야 하는 설계는 아니다. 하지만 학습 objective의 정책은 tilted이고 추론 정책은 actor-only라 분포가 다르다. 탐색기만 더 좋은 결정을 하고 actor가 그 차이를 충분히 내재화하지 못할 수 있다.

현재 선형 schedule의 독립 재현은 total_updates=1 → [1], 2 → [1,0], 3 → [1,0.5,0]이다. U>1이면 마지막 update에서만 정확히 0이다. “마지막 update가 0”과 “충분한 actor-only 적응”은 다르다. U=1은 아예 0에 도달하지 않는다. 기존 100-update config라도 최종 무보정 구간은 한 update뿐이다. 마지막 update의 learning rate도 `train.py:761-765`에서 줄어든다. 마지막 수집과 actor-only 평가의 greedy/sampling 차이도 남는다.

`evaluate`는 실제로 actor-only greedy이며 best checkpoint도 이 결과로 선택한다(`train.py:841-909,1092-1104`). 이는 적절한 검증 기준이다. 다만 best checkpoint는 annealing 끝보다 앞선 update일 수 있다. 최종 last와 actor-only best를 따로 보고해야 하며 저장된 Q를 benchmark에서 조용히 다시 붙여서는 안 된다.

반영 전에는 actor-only tail 길이를 명시할 수 있게 하고, “완료된 annealing으로 actor transfer를 평가하는 실험”은 end=0 및 충분한 tail을 요구해야 한다. 필요한 tail 길이는 CPU 검사로 추정해 확정할 수 없으므로 protocol에 정하고 후속 승인 실험에서 검증한다. U=1은 smoke 또는 미완료 annealing으로 명시해야 한다. update별 actor-only validation return/coverage/실패, actor-only↔tilted KL, 원래 advantage와 행동분포를 기록할 계획을 준비해야 한다.

지금 distillation을 의무 추가할 근거는 없다. 먼저 matched none 대비 actor-only 성과와 gap을 측정하고, gap이 계속 남을 때 독립 변경으로 검토하는 것이 맞다. distillation은 잘못된 Q 선호를 actor에 고정할 수도 있다. 현재 상태로 “성과가 남는다”는 실증 결론은 미확인이다.

## 8. 질문 7: IPPO 의미는 유지되나 자원 계약은 CONCERN

`docs/large_scale/SPEC_LARGE_SCALE_ENV.md:88-109,186-201`의 로컬 관측과 aux 계약, 기존 training_config를 직접 대조했다. `sim2d/iotj_training.py:24-40`의 component/local/KNN/grid/transport/relay-none preflight를 거치면 새 Q가 그 의미를 깨지는 않는다. 16개 행을 공유 파라미터/SGD로 처리하는 것도 기존 IPPO와 같다. 16대별 독립 optimizer나 통신 없는 분산 학습이라고 주장해서는 안 된다.

`docs/research/spec/001_PROJECT_SCOPE.md`와 decision의 주된 계약은 Isaac3D/exact matching 연구다. 이번 root `train.py`는 기존 별도 2D spatial-IPPO 트랙이며 Q 추가가 그것을 canonical 3D matching 학습으로 바꾸지 않는다. 그 문서의 서로 다른 실행 트랙을 동일 계약이라고 간주하지 않았다.

기존 준비 config 8개를 읽었고 공통 shape는 16대, crop=33, hidden=96, aux=46, rollout=128, minibatch=512, PPO epochs=4였다. 대표 config는 `runs/active_exploration/iotj_training/20261104_174310_646b3aee7af9/training_config.json`, SHA-256 `29a5b61132c577357b51430bc21cf8e48618dc3971ce51b8e567c8c01e7e3f9f`다. run은 읽기만 했다. 독립 parameter count와 Conv MAC 산술 결과는 다음과 같다.

| 항목 | 계산 결과 | 해석 |
| --- | --- | --- |
| actor-critic parameter | 746,210 | 기존 구조 |
| Q head / 5-head parameter | 12,865 / 64,325 | 기존 대비 +8.6202% |
| Q FP32 weights+grad+Adam 2 moment | 1,029,200 bytes | 약 0.982 MiB, allocator/workspace 제외 |
| 기존 rollout estimate | 47,255,552 bytes | 약 45.066 MiB 또는 0.044010 GiB |
| Q의 32채널 feature 하나를 5×512×33×33 보존 | 356,843,520 bytes | 전체 membership 기준 약 340.313 MiB |
| feature+64채널 concat만 5 head에 유지 | 1,070,530,560 bytes | 전체 membership 기준 약 1020.938 MiB; 0.8 선택 기대치는 약 816.75 MiB |
| Q rollout+4 epoch 재계산 Conv forward | 629,828,812,800 MAC/update | early stop 없음, 강도>0 기준 |
| Q fit의 선택 행 Conv forward 기대량 | 100,772,610,048 MAC/update | p=0.8; backward/Adam 비용 제외 |

activation 수치는 전체 GPU peak 실측도, 전부를 합산한 정밀 상한도 아니다. 각 head의 loss graph를 모두 모은 뒤 backward하므로 선택된 여러 head의 activation이 동시에 살아 있다(`training_exploration.py:137-151`). 앞선 conv/ReLU 저장, 입력 복사, autograd, CUDA allocator/workspace가 추가되며 실제 chosen 수는 랜덤이다. `torch.no_grad`인 PPO용 Q 재계산은 그 head들의 backward graph를 만들지 않는다. 큰 parameter 증가가 없다는 사실만으로 peak 메모리가 작다고 판단할 수 없다. 작은 head 5개를 actor 모델 5배와 같은 비용으로 과장해서도 안 된다.

`train.py:519-540,583-594`의 8 GiB gate는 원래부터 **rollout buffer**에 대한 것이며 total VRAM 보증이 아니다. 따라서 숫자만으로 8 GiB 계약 위반/OOM을 확정하지 않는다. 그러나 새 학습 메모리는 그 추정에 전혀 없고 장치 여유/처리량도 측정하지 않았으므로 자원 적합성을 PASS할 수 없다. bias의 finite 검사도 GPU에서 동기화를 유발할 수 있어 MAC만으로 wall time을 예측할 수 없다.

반영 전 Q parameter/optimizer와 선택 minibatch activation을 포함한 보수적 추정, 명시한 Q batch/head 한도, 자원 예산을 넘을 때 실행을 막는 preflight가 필요하다. 현재 rollout estimate를 total memory로 표시하지 않아야 한다. GPU peak/wall time 측정은 이번 금지 범위이므로 하지 않았으며, 향후 별도 승인된 bounded smoke를 통과하기 전 본 학습을 enable하지 않는 실행 조건을 두어야 한다. matched 결정 예산과 함께 wall time/peak memory를 보고하고, beta=0 mean-only, 무작위 tilt 또는 동등 계산 예산 비교를 등록해 단순 용량/추가 계산 효과와 분리해야 한다.

## 9. 질문 8: novelty 보류는 PASS, 불가능성 주장은 금지

Ng·Harada·Russell 원문, Devlin·Kudenko의 multi-agent 확장과 dynamic potential 원문을 로컬에서 확인했다. 보상 추가를 한다면 같은 할인율 아래 올바른 시점의 potential 차이를 써야 한다.

$$ F_t=\gamma\Phi_{t+1}(h_{t+1})-\Phi_t(h_t),\qquad \sum_{t=0}^{T-1}\gamma^t F_t=-\Phi_0(h_0)+\gamma^T\Phi_T(h_T) $$

stationary Markov potential이면 TASK-169의 Q/V offset과 advantage 불변 유도는 맞다. 유한 episode의 할인된 terminal 경계항이 정책과 독립이어야 하며 terminal potential 0은 안전한 충분조건이다. 종료시각이 달라질 때 단지 terminal potential을 동일한 nonzero 상수로 정하는 것만으로는 할인 경계가 독립이 되지 않는다. truncation은 terminal인지 bootstrap인지 명시해야 한다.

count/history를 쓰는 함수는 정확한 확장 상태나 history와 시간 인덱스, 초기화·reset 시점, potential 상한, terminal 정의를 명시해야 한다. 동적으로 함수를 교체하면서 같은 경계 potential 값을 앞뒤 transition에 불일치하게 사용하면 telescope가 깨진다. reward로 추가 private 정보를 전달하거나 정책이 활용할 정보 집합을 바꾸는지, shaped target과 critic bootstrap을 일관되게 처리하는지도 별도 확인해야 한다. per-robot 추가항이 현재 팀 reward와 어떤 objective 관계를 갖는지도 남는다.

다만 “비정상 count 또는 부분관측이므로 Ng류 invariance가 원천적으로 불가능하다”는 결론은 과도하다. pathwise telescope 자체는 Markov성 없이도 올바르게 연결된 bounded history/time potential과 경계 조건으로 성립할 수 있다. Markov 확장은 표준 정리 적용에 편리한 충분한 분석 틀이며 유일한 방식은 아니다. 로컬 `Dynamic Potential-Based Reward Shaping` p.4의 동적 potential 정식화가 바로 이 구분을 뒷받침한다. multi-agent 원문의 Nash equilibrium 보존 역시 특정 IPPO 수렴·동일한 학습 trajectory·더 좋은 equilibrium 선택을 보증하지 않는다.

현재 보류 후보는 완성된 함수와 경계가 없으므로 증명 불가가 아니라 **아직 증명할 대상이 충분히 명세되지 않음**에 가깝다. 단순 inverse-count bonus나 누적 cycle penalty를 potential-based라고 부르지 않은 판단은 타당하다. 현재 구현에서 허용되는 mechanism은 none/ensemble_ucb뿐이며 potential_novelty는 거부된다. 새 보상항이 없으므로 현 선택안에 Ng reward-invariance 증명을 요구할 이유는 없다. 반대로 Ng가 적용되지 않는다는 사실이 PPO 안정성/성과를 보증하지도 않는다.

## 10. 추가 확인: Akella, 보상 보존, 문서 중복

Akella의 로컬 원본 PDF `archive/papers/On the Fundamental Limitations of Decentralized Learnable Reward Shaping in Cooperative Multi-Agent Reinforcement Learning.pdf`를 pdftotext로 직접 읽고 [공식 arXiv 원문 §3.3/§5.1](https://arxiv.org/html/2511.00034v1)과 대조했다. library index는 raw mirror를 가리키지만 현재 해당 `thesis/raw` 파일은 없었다. §3.3의 방법은 기존 heuristic 보상 위에 로봇별 learned scalar shaping을 더하는 것이며, 이 실험 결과를 모든 분산 탐색 방식의 불가능성 정리로 확장할 수 없다. TASK-169 체크리스트는 이를 안전성 보증으로 사용하지 않는다는 범위에서 논리적으로 타당하다. [EMAX 공식 원문](https://arxiv.org/html/2302.03439v7)의 value-based target/평가 방식과 현재 PPO 적응을 같다고 부르지도 않았다.

`git diff -- train.py`의 변경은 opt-in 선택, PPO logits bias, PPO 후 Q fit, 설정/로그/추가 checkpoint state다. `env.step`의 reward 반환, `buffer.append` reward 인자, compute_gae 원래 reward 경로는 보존된다. `EnsembleUCB.fit`은 rewards에 쓰지 않고 returns를 읽는다. test에서도 rewards byte가 보존된다. 따라서 **새 로봇별 학습 보상을 추가하지 않는다**는 주장은 코드상 참이다. 기존 환경에는 개별 discovery/collision 등의 reward가 이미 존재한다(`env.py:409-423,816-892`; `component_maps.py:389-434`). “원래부터 모두 동일 보상뿐이다” 또는 “보상 분포·GAE 수치가 opt-in에서도 none과 같다”는 주장은 아니다. 행동 변화 때문에 실제로 얻는 원래 보상/학습 target의 분포는 달라질 수 있다.

Ng 적용 대상이 아니라는 체크와 중앙 critic을 추가하지 않는다는 체크는 이 선택의 분류이지 성능 반증을 통과했다는 증거가 아니다. 비정상성·credit assignment는 남고, 다른 로봇 행동을 바꾸는 tilt도 협업을 악화시킬 수 있다. TASK-166/168의 추론 벌점 결과로 보상형 학습 일반의 실패를 결론 내릴 수 없다는 구분도 맞다.

동일 basename의 `log/`와 `logs/` 파일을 실제로 읽고 hash를 비교했다. `log/`는 한국어 상세 설계/§9 질문이며 hash는 `f1c2861432b92431ed6198da72c72c018147eaa64bcf1df25d1f0b886c1b6425`다. `logs/`는 governance primary log와 delivery addendum이며 hash는 `f6c13784554d0c84f2adda5f84a89e3efc2ab220cf9c190def11d6f9240d4318`이다. **byte 중복 파일이 아니며 서로 링크한다.** index는 logs/를 가리킨다. basename과 TASK 번호 재사용은 검색 혼동을 만들지만 지금 치명적인 충돌이나 결과 모순은 아니다. 정리·이동·삭제하지 않았다. primary log의 과거 test hash는 delivery addendum이 최종 hash로 명시적으로 대체한다.

## 11. 반영 전 필수 조건과 최종 권고

06/07/08에 바로 기본 적용하는 권고는 **CONDITIONAL PASS**다. 실험 모듈로서 수학적 목적과 PPO 내부 정합성은 수용할 수 있으나 아래 항목을 먼저 반영해야 한다.

1. **경계 분포 guard와 계측:** Q fit/강도 변경 전후의 고정 reference KL 및 actor-only gap을 기록하고, protocol에 정한 한계를 넘을 때 다음 rollout 전에 opt-in bias를 제한한다. CPU 순위반전/annealing fixture로 검증한다.
2. **비용 preflight:** Q activation과 optimizer를 포함한 보수적 비용 추정 및 batch/head 한도, 예산 초과 거부를 추가한다. rollout buffer 추정을 total VRAM으로 표시하지 않는다. 실제 GPU smoke/peak/time은 향후 별도 승인 조건이며 이번에 검증한 것으로 표시하지 않는다.
3. **학습 target·이전 조건 명세:** terminal/time-limit objective와 bootstrap을 명시하고, end=0/actor-only tail/짧은 smoke의 구분을 설정한다. “독립 Adam”, “calibrated UCB”, “annealing만으로 성과 잔존” 등의 과잉 표현을 고친다. head 다양성·Q fit·원래 advantage·actor-only 검증의 계측 항목과 기준을 준비한다.
4. **비교와 provenance:** 기본 `none`을 유지하고 신규 run으로 준비한다. 기존 manifests/checkpoint/config/source identity는 수정하지 않는다. 같은 map/split/seed/원래 reward/결정 예산의 none 및 평균-only/추가 계산 통제를 등록하고, 평가 정책은 actor-only임을 명시한다. 07/08에서 Q를 조용히 붙이는 것은 별도 알고리즘 변경이다.

1–4의 코드·문서·CPU 검증이 끝나기 전에는 opt-in 실행 기능의 반영을 보류한다. 설명만 추가하거나 비활성 placeholder로 보여 주는 것과 검증 완료된 학습 경로로 활성화하는 것은 구분한다. GPU 학습, 성능 향상, 맴돌기 해소, local_frontier 초과, 유효 confidence calibration, 적정 head 수·tail 길이, 전체 trainer resume는 모두 미확인이다. 추가 distillation과 potential novelty 구현은 이번 권고의 필수 수정이 아니다.

## 12. 재현과 보존 증거

독립 감사 스크립트는 raw root의 `audit_checks.py`다. `snapshot`, `verify`, `probes`, `final` 모드를 CPU에서 실행했다. `verify`의 초기 실패는 model.py HEAD의 CRLF/LF 구분을 놓친 감사 fixture였고, 다음 시도의 실패는 관련 없는 기존 dictionary unpack을 transformer가 거부한 감사 fixture였다. 운영 코드나 원래 tests를 고쳐 통과시키지 않았다. 실패 stdout과 최종 통과 출력을 각각 `source-verification.txt`, `source-verification-corrected.txt`, `source-verification-final.txt`로 보존했다. 최초 probes 비용의 전체 membership 표현을 기대값과 구분하도록 증거 필드명을 보완하고 재실행했다.

pytest 외 핵심 실행은 다음 형태이며 각 exit 및 출력은 primary log에 기록했다.

```powershell
& .venvs/MA-SLAM-Goal-Selection/Scripts/python.exe -B docs/research/logs/raw/TASK-170_independent-ensemble-ucb-audit_20261108-021100+0900/audit_checks.py verify
& .venvs/MA-SLAM-Goal-Selection/Scripts/python.exe -B docs/research/logs/raw/TASK-170_independent-ensemble-ucb-audit_20261108-021100+0900/audit_checks.py probes
& .venvs/MA-SLAM-Goal-Selection/Scripts/python.exe -B docs/research/logs/raw/TASK-170_independent-ensemble-ucb-audit_20261108-021100+0900/audit_checks.py final
```

최종 `integrity-final.json`은 감사 전후 운영 관련 5개 파일의 SHA-256과 notebooks/runs/results 2,406개 파일의 목록·크기·mtime 보존을 보여 준다. 이 checkout에는 `environment/` subtree가 없어 외부 hash 목록은 0개이며, 이를 외부 207개 원본의 실제 검증으로 세지 않는다. metadata 검사는 보호 파일 전체 내용 hash의 대체물이 아니다. 최종 산출물은 이 보고서, primary log, 새 raw evidence와 index 추기뿐이다.
