# TASK-169 학습 시점 앙상블 UCB 탐색 설계와 구현

작성일: 2026-11-08. 상태: PASS, 설계·구현과 CPU 합성 fixture 범위에 한정한다. GPU 학습, 실제 환경 생성·step·평가, 재학습은 실행하지 않았다. 맴돌기 해결이나 성능 개선은 아직 검증하지 않았다.

기존 `logs/TASK-169_next-training-priorities_20261104-151000+0900.md`와 사용자 지정 번호가 중복되어 이번 작업은 `training-ensemble-ucb_20261108` slug 및 Orca task `task_2ab1dd36eba4`로 구별한다. 기존 기록은 보존했다. 정본 작업 기록은 [[projects/MA-SLAM-Goal-Selection/docs/research/logs/TASK-169_training-ensemble-ucb_20261108-015700+0900|TASK-169 primary log]]다.

## 1. Akella 반증 체크리스트와 최종 선택

최종 선택은 `exploration_mechanism="ensemble_ucb"`다. 환경 보상, GAE 보상 입력, 상태가치 V 학습 타깃을 보존하고 후보별 Q 앙상블의 평균과 표준편차로 학습 중 행동분포를 보정한다. 기본값 `"none"`은 앙상블을 생성하거나 RNG를 소비하지 않는다. `potential_novelty`와 cyclophobic 보상은 구현하지 않았으며 알 수 없는 값은 거부한다.

| 반증 질문 | 판단과 조치 |
| --- | --- |
| 로봇별 새 보상을 만드는가? | 아니다. 기존 reward와 GAE를 그대로 사용하며 Q도 원래 return에 회귀한다. |
| Ng 조건 검증이 필요한가? | 선택안에는 새 보상이 없어 적용 대상이 아니다. 보상형 후보는 아래 조건을 검토한 뒤 이번 범위에서 제외했다. |
| 중앙 critic이나 joint action이 필요한가? | 아니다. 기존 로컬 관측 한 행과 해당 aux/mask만 사용한다. 로봇 차원의 pooling이나 mixing network가 없다. |
| 비정상성과 credit assignment 문제가 사라지는가? | 아니다. 새 보상에 따른 불일치를 피할 뿐 기존 IPPO의 한계는 남는다. |
| Akella가 모든 분산 알고리즘의 실패를 증명하는가? | 아니다. 특정 Simple Spread 설정의 경험적 경고로 읽는다. |
| TASK-166/168의 추론 벌점 실패가 보상형 학습 실패를 직접 증명하는가? | 아니다. 두 개입은 수학적으로 다르다. 국소 개입이 협업을 악화할 수 있다는 방향성 근거다. |

[Akella 원문 §3.3, §5.1](https://arxiv.org/html/2511.00034v1)은 개별 학습 보상을 평가한다. 이번 설계는 그 추가 보상 항을 도입하지 않는다. 이 논문을 shaping의 일반적 불가능성 정리나 이번 PPO 설계의 안전성 보증으로 인용하지 않는다.

### 1.1 보상형 후보를 제외한 이유

고정된 Markov 상태와 같은 할인율을 사용하는 엄격한 potential shaping은 다음 형태여야 한다.

$$ F_i(x_t,x_{t+1})=\gamma\Phi_i(x_{t+1})-\Phi_i(x_t) $$

$$ \sum_{t=0}^{T-1}\gamma^tF_i(x_t,x_{t+1})=-\Phi_i(x_0)+\gamma^T\Phi_i(x_T) $$

무한 할인 지평에서는 bounded potential과 1보다 작은 할인율이 필요하다. 유한 episode에서는 terminal potential을 0으로 고정하거나 정책에 독립인 경계항을 보장해야 한다. truncation을 terminal로 취급할지 bootstrap할지도 일치해야 한다. 의사계수나 누적 방문 기억을 쓰면 상태를 count·이력·시간까지 확장하고 양 끝 potential의 시간 인덱스도 맞춰야 한다. 단순 `1/sqrt(count)`나 누적 cycle 벌점을 매 step 더하는 것은 이 검증을 통과한 것으로 볼 수 없다.

엄격한 stationary potential shaping에서 이상적으로 학습된 가치는 같은 상태의 모든 행동에 동일한 offset만 더한다.

$$ Q_i^{\prime\pi}(x,a)=Q_i^\pi(x,a)-\Phi_i(x),\qquad V_i^{\prime\pi}(x)=V_i^\pi(x)-\Phi_i(x),\qquad A_i^{\prime\pi}(x,a)=A_i^\pi(x,a) $$

따라서 엄격한 potential shaping이 실제 action advantage 차이를 반드시 만든다는 주장도 성립하지 않는다. 학습 초기의 표현·전파를 도울 가능성은 있지만 부분관측 belief와 비정상적인 count를 쓰는 새 함수의 정책 불변성·경계를 이번 범위에서 증명하지 못했으므로 (a)를 보류했다. (c)의 누적 cyclophobia와 다중 라운드 개입도 검증을 완료하지 않아 채택하지 않았다.

원문 확인 자료는 `thesis/raw/Policy Invariance Under Reward Transformations - Theory and Application to Reward Shaping.md`와 `thesis/raw/Theoretical Considerations of Potential-Based Reward Shaping for Multi-Agent Systems.md`다. 위 telescope와 advantage 관계는 이번 설계의 직접 유도다. 보류 후보를 Ng 정리의 적용이 입증된 설계로 표시하지 않는다.

## 2. 현재 코드에서 확인한 출발점

`model.py:70`의 공유 파라미터 IPPO는 spatial action logits와 상태가치 V 하나를 출력한다. V 앙상블은 같은 상태의 모든 후보에 동일한 값을 주므로 후보를 구분하지 못한다. 별도의 action-conditional Q CNN을 추가한 이유다.

`train.py:692`의 기존 선택기는 masked categorical sample과 그 분포의 log-probability를 저장한다. `train.py:738`의 PPO는 저장 log-probability와 새 log-probability의 비율을 사용한다. 선택기만 UCB argmax로 바꾸면 이 분포 정합성이 깨진다. 이번 구현은 수집과 PPO 양쪽에서 동일한 tilted categorical 분포를 사용한다.

TASK-167에 기록된 평균 top-logit gap 약 0.039와 높은 entropy는 기존 보고서의 관찰값이다. 이번 작업은 그 trace나 생산자 run을 재계산하지 않았다. 작은 logit 차이만으로 실제 advantage나 Cui 공분산이 작다고 확정하지 않는다.

## 3. 정확한 알고리즘

로봇 i의 입력은 기존 local crop, aux와 mask다. 각 Q head는 독립 초기화한 7→32→32 convolution과 spatial 출력 head를 가진다. 입력 7채널은 기존 관측 5개와 crop 내부 좌표 2개다. aux가 있으면 별도 선형 임베딩을 더한다. 한 행 안의 공간 평균 context만 사용하고 로봇 사이를 pooling하지 않는다.

### 3.1 평균, 불일치와 bounded UCB 보정

head 개수 기본값은 5이며 population 표준편차를 쓴다.

$$ \mu_i(o_i,a)=\frac{1}{M}\sum_{m=1}^{M}Q_m(o_i,a),\qquad \sigma_i(o_i,a)=\sqrt{\frac{1}{M}\sum_{m=1}^{M}(Q_m(o_i,a)-\mu_i(o_i,a))^2} $$

$$ u_i(o_i,a)=\mu_i(o_i,a)+\beta\sigma_i(o_i,a) $$

유효 후보의 평균을 빼고 공통 양의 scale로 나눈다. per-row 표준편차로 나누지 않아 아주 작은 차이를 무조건 크게 키우지 않는다.

$$ \bar u_i=\frac{1}{|\mathcal A_i|}\sum_{a\in\mathcal A_i}u_i(o_i,a),\qquad d_i=\max\left(1,\max_{a\in\mathcal A_i}|u_i(o_i,a)|\right),\qquad b_i(o_i,a)=\alpha_k\frac{u_i(o_i,a)-\bar u_i}{d_i} $$

$$ |b_i(o_i,a)|\leq2\alpha_k,\qquad \widetilde\pi_{\theta,k}(a\mid o_i)=\operatorname{softmax}_{a\in\mathcal A_i}\bigl(z_\theta(o_i,a)+\operatorname{stopgrad}(b_i(o_i,a))\bigr) $$

무효 후보의 mask는 기존 모델이 적용하고 그 보정항은 0으로 둔다. 단일 후보면 보정은 0이다. all-invalid는 기존 actor와 같은 action 0 fallback을 사용한다. 후보가 하나인 고착 상태에 새 탈출 행동을 추가하는 기법은 아니다.

[EMAX §3, 식4–6](https://arxiv.org/html/2302.03439v7)의 평균·불일치 탐색을 참고한 PPO용 독자적 적응이다. 원법의 greedy UCB, mean TD target, majority-vote 평가를 재현한 구현은 아니다. [CoopTS §2–3](https://arxiv.org/html/2404.10728v2)의 parallel MDP, 서버 데이터 공유, regret 보장도 이 상호작용 환경에 옮기지 않았다. Zhang의 optimistic exploration은 후보 조사 배경에 한정하며 이번에 확인하지 않은 수치·정리를 근거로 쓰지 않는다.

### 3.2 PPO 분포 정합성과 순서

update k 시작에 탐색 강도를 정하고 Q 가중치를 rollout과 모든 PPO epoch 동안 고정한다.

$$ f_k=\min\left(1,\max\left(0,\frac{k-1}{\max(1,U-1)}\right)\right),\qquad \alpha_k=(1-f_k)\alpha_{\mathrm{start}}+f_k\alpha_{\mathrm{end}} $$

기본값은 start=1, end=0이다. 여러 update를 수행할 때 마지막 update는 actor-only다. U=1이면 start를 유지하므로 annealing을 마친 정책으로 취급하지 않는다.

$$ \rho_{i,t}(\theta)=\frac{\widetilde\pi_{\theta,k}(a_{i,t}\mid o_{i,t})}{\widetilde\pi_{\theta_{\mathrm{old}},k}(a_{i,t}\mid o_{i,t})} $$

이 비율로 기존 clipped PPO loss를 계산한다. entropy와 KL 통계도 tilted distribution 기준이다. actor-only 분포의 log-probability로 대체하지 않는다. Q는 actor optimizer에 포함되지 않으며 보정항으로 gradient를 흘리지 않는다.

update 내부에서는 같은 정책족을 사용하지만 update 사이의 Q 재추정과 강도 변경은 추가 정책 변화를 만든다. 기존 KL 임계치는 그 경계 변화를 측정하지 못한다.

### 3.3 원래 return으로 Q 학습

PPO 종료 후 실행된 행만 사용해 원래 GAE-return으로 Q를 회귀한다. action-conditional lambda-return regression이며 최적 Q 학습이나 SARSA/EMAX TD target 구현은 아니다.

$$ y_{i,t}=\widehat A_{i,t}^{\mathrm{GAE}}+V_{\theta_{\mathrm{old}}}(o_{i,t}),\qquad \mathcal L_{Q_m}=\frac{1}{|\mathcal B_m|}\sum_{(i,t)\in\mathcal B_m}\left(Q_m(o_{i,t},a_{i,t})-\operatorname{stopgrad}(y_{i,t})\right)^2 $$

각 head의 rollout 행에 독립 Bernoulli membership을 만든다. 기본 확률은 0.8, 한 번의 minibatch pass, 독립 Adam, 학습률 0.0003이다. 선택 행이 없는 head는 해당 minibatch에서 갱신하지 않는다. inactive 및 실행 전에 고장 난 행은 기존 active mask로 제외한다. 실제 선택한 행동에만 손실을 계산하며 나머지 후보에 가상의 교사를 만들지 않는다.

원래 reward와 done/active bootstrap, GAE를 그대로 쓴다. 부분관측·기존 truncation 처리·V 오차의 target bias는 남는다. 모든 head가 같은 target으로 학습해 불일치가 사라질 위험도 있다.

평가는 기존 actor-only greedy다. checkpoint의 `model_state_dict` 형식을 유지하고 opt-in일 때만 Q, Q optimizer, 현재 강도를 `exploration_state_dict`에 추가한다. Q state roundtrip은 fixture로 확인했지만 trainer 전체 재개 기능을 새로 구현한 것은 아니다.

## 4. 16대 분산 구조와의 정합성

`sim2d/component_maps.py:1–34,619–636`의 기존 관측은 component belief와 통신으로 알게 된 근접 로봇으로 구성된다. 다만 통신 비활성은 전원 완전공유를 뜻한다. 따라서 opt-in은 local + component + `comm.enabled is True`를 요구한다. 전역 공유 설정으로 조용히 넘어가지 않는다. KNN, grid, relay 없음과 `frontier_utility_coef=0`은 기존 training contract가 검사한다.

새 Q는 동일한 관측 행·aux·mask만 입력받는다. global map, coverage, 다른 로봇의 private crop, joint action, 중앙 critic 접근을 추가하지 않는다. component 내부 기존 공유 및 환경의 team reward는 유지한다. team reward가 환경 내부의 전역량을 사용하는 것과 critic이 global state를 입력받는 것은 구별한다.

기존 IPPO처럼 로봇 행을 batch로 묶고 파라미터를 공유한다. 독립 16 optimizer나 통신 없는 분산 훈련 시스템을 구현했다고 주장하지 않는다. row independence fixture는 다른 행의 관측 변경이 대상 행의 Q 출력에 영향을 주지 않음을 확인한다. 기존 환경의 모든 정보 흐름에 대한 신규 감사 증거는 아니다.

## 5. Cui 공분산에 주입하는 신호와 조건

원문 `thesis/raw/The Entropy Mechanism of Reinforcement Learning for Reasoning Language Models.md`의 §3, Appendix E.2–E.3을 확인했다. tabular softmax의 일차 근사 관계는 다음과 같다.

$$ \Delta H(\pi\mid o)\approx-\operatorname{Cov}_{a\sim\pi}\bigl(\log\pi(a\mid o),\Delta z(o,a)\bigr),\qquad \Delta z(o,a)=\eta\pi(a\mid o)A(o,a) $$

직접 바꾸는 것은 advantage나 보상이 아니라 행동별 log-odds다.

$$ \log\frac{\widetilde\pi(a\mid o)}{\widetilde\pi(a'\mid o)}=z_\theta(o,a)-z_\theta(o,a')+b(o,a)-b(o,a') $$

UCB가 후보별로 다르고 강도가 양수라면 actor가 일양분포여도 수집 분포에 차이를 줄 수 있다. 그 탐색에서 서로 다른 원래 return을 얻으면 GAE 및 actor 갱신에도 후보별 신호가 생길 가능성이 있다. 기존 정책이 놓친 행동을 시험하도록 방향을 주는 가설이다.

**비영 공분산을 보장하지 않는다.** 정확한 일양분포는 log probability가 상수여서 advantage가 달라도 일차 entropy covariance가 0일 수 있다. policy gradient 자체는 비영일 수 있다. 모든 행동의 실제 return이 같으면 임의 Q 차이나 UCB만으로 유용한 advantage를 만들 수 없다.

합성 두 행동 예에서 원래 logits=(0,0), 보정=(0,1), 원래 return=(0,1)이면 보정 정책은 약 (0.269,0.731)이다. 이 분포의 중심화 advantage를 사용한 공분산과 expected-return gradient가 비영임을 검사했다. 같은 보정이라도 return=(1,1)이면 advantage는 0이다. 수학적 존재 예이며 16대 실제 환경에서 그 신호가 생긴 증거는 아니다. 신경망·clipped PPO·entropy 항·공유 파라미터에서는 tabular 근사를 등호의 보장으로 쓰지 않는다.

## 6. 구현 파일과 기본 동작 보존

| 파일 | 역할 |
| --- | --- |
| `sim2d/training_exploration.py` | 설정 gate, 로컬 action Q 앙상블, bounded UCB, 수집 분포, Q 회귀와 state 저장·복원. |
| `train.py` | config/CLI, 선택·PPO의 opt-in hook, PPO 이후 Q 갱신·로그, 추가 checkpoint state. |
| `tests/test_training_exploration.py` | 수정 전 trainer와의 byte 비교 및 신규 동작 27 사례. |
| `docs/research/logs/raw/TASK-169_training-ensemble-ucb_20261108/train.before.py` | 이번 수정 직전 trainer의 byte 원본. hash와 함께 보존한다. |
| 같은 evidence의 `verify_artifacts.py` | AST, 보호 파일 목록·크기·수정시각, hash, Markdown 수식의 정적 검사. 환경 import 없음. |

`build_model`, `make_env`, `compute_gae`, `evaluate`의 AST는 수정 전과 같다. 선택기·PPO에서 추가 opt-in branch만 제거하면 수정 전 AST와 같다. `env.py`, `model.py`는 수정 전후 SHA-256이 같다.

`none`의 byte 동일성은 CPU fixture의 수치·모델·optimizer·RNG 범위다. 새 config 항목이 `asdict`에 포함되므로 config JSON과 checkpoint의 config metadata는 구버전과 byte 일치하지 않는다. 출력 파일 전체나 GPU kernel, 모든 환경 궤적의 동일성을 입증한 것은 아니다.

다음은 향후 opt-in 설정 예다. 작업 중 job을 준비하거나 실행하지 않았다. 지도·보상·통신거리·계산 예산은 승인된 기존 protocol과 맞춰야 한다.

```json
{
  "exploration_mechanism": "ensemble_ucb",
  "ensemble_size": 5,
  "ensemble_beta": 1.0,
  "exploration_strength_start": 1.0,
  "exploration_strength_end": 0.0,
  "ensemble_lr": 0.0003,
  "ensemble_bootstrap_prob": 0.8,
  "num_agents": 16,
  "env_variant": "component",
  "obs_mode": "local",
  "neighbor_obs": "knn",
  "comm_json": "{\"enabled\":true}",
  "reward_json": "{\"frontier_utility_coef\":0}"
}
```

## 7. CPU unit test 실제 결과

최종 명령은 repository root에서 실행했다.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; $env:CUDA_VISIBLE_DEVICES=''; $env:OMP_NUM_THREADS='1'; $env:MKL_NUM_THREADS='1'; & .venvs/MA-SLAM-Goal-Selection/Scripts/python.exe -B -m pytest tests/test_training_exploration.py tests/test_model_aux.py tests/test_training_transport_config.py -k 'not real_component_constructor' -q -rs -p no:cacheprovider --basetemp docs/research/logs/raw/TASK-169_training-ensemble-ucb_20261108/pytest-tmp-delivery
```

**73 passed, 1 skipped, 1 deselected in 5.84s, exit 0**이다. 새 27 사례를 포함한다. skip은 기존 checkpoint가 aux 입력을 사용하므로 aux-free 구모델 비교가 적용되지 않은 항목이다. deselect는 실제 환경을 생성하는 기존 constructor test다. 출력은 `pytest-delivery.txt`에 보존했다.

| 검증 항목 | 실제 확인 |
| --- | --- |
| none: seed 7/29 × aux 차원 0/3, 로봇 16행 | 초기·갱신 후 파라미터, 행동/log-prob/V, GAE/return, Adam tensor, torch/NumPy/Python RNG가 수정 전과 byte 일치. |
| 새 선택 분포 | 평균·불일치 보정, 무효 후보, singleton, all-invalid fallback, 강도 0에서 기존 sample/RNG 일치. |
| PPO 정합성 | 재계산 log-prob 완전 일치. lr=0 replay의 KL이 1e-7 미만. 정상 lr의 합성 갱신에서 actor는 바뀌고 Q는 고정. |
| Q 학습 | PPO 중 Q gradient 없음. 이후 회귀는 Q만 갱신하고 원래 reward bytes와 actor 파라미터 보존. inactive 행을 크게 바꿔도 동일 갱신. |
| 분산·설정 gate | 다른 행의 관측이 대상 행 Q에 영향 없음. global/shared 및 통신 비활성 거부. 올바른 16대 설정은 환경 실행 없이 preflight 통과. |
| 저장·복원 | Q weights와 Q optimizer state roundtrip 일치. 전체 trainer 재개는 미검증. |

첫 검사는 **1 failed, 22 passed**였다. 정규화한 UCB에 대해 beta를 늘리면 보정 크기도 반드시 커진다고 가정한 fixture가 잘못됐다. 평균이 같고 분산이 다른 후보로 수정해 불일치 항의 영향을 검사했다. 실패를 숨기거나 테스트를 삭제하지 않았다. 중간 25 passed 및 71 passed 결과도 별도 이름으로 남겼다.

## 8. 예상 효과, 한계와 반증 조건

기대하는 변화는 near-uniform actor가 학습 중 서로 다른 탐색 방향을 시험하고 원래 보상으로 유용한 궤적을 발견할 기회가 늘어나는 것이다. 그 궤적으로 actor가 갱신된다는 점에서 추론 전용 순위 변경과 다르다. 개선량은 아직 없다.

초기 Q 오차, head 불일치 소멸, 부분관측 aliasing, 타 로봇의 변동·충돌을 유용한 불확실성으로 오인하는 문제, 공유 정책의 대칭적 목표 선택이 위험이다. Q/V 표현 차이, bootstrap bias, update 경계 정책 변화, actor-only 평가 전환도 남는다. forced-singleton 탈출을 위한 mask·navigation·위임은 추가하지 않았다.

추가 CNN 5개와 Q 회귀, PPO 중 재계산 때문에 시간·메모리는 증가한다. 기존 rollout memory estimate는 Q activation·optimizer 메모리를 포함하지 않는다. 실제 GPU 메모리·속도·wall time·최적 head 수·강도를 측정하지 않았다. 짧거나 급한 annealing은 탐색 성과가 actor에 남기 전에 끝날 수 있다.

후속 승인 실험은 동일 관측·보상·지도 split·seed·결정 예산의 none과 비교하고 Q 연산 비용까지 보고해야 한다. local_frontier 격차, 실패·censoring 포함 episode 분포, coverage 정체 길이, 목표 반복, forced-singleton, 충돌, Q disagreement, 보정 크기, 원래 return의 advantage 분산과 empirical covariance를 측정해야 한다. Q 차이만 커지고 원래 return이나 actor-only 성능이 개선되지 않으면 이 가설을 기각한다. 이번 작업은 어떤 환경 실험도 실행하지 않았다.

## 9. 독립 감사에 넘길 질문

1. Q와 강도가 rollout·PPO 내내 고정되고 old/new log-prob가 같은 정책족을 사용하는가. update 경계와 KL의 사각지대에 추가 대책이 필요한가.
2. component 관측·aux·mask 생성에 기존 제약을 넘는 전역 정보 누출이 없는가. 통신·KNN·frontier utility gate가 충분한가.
3. GAE-return의 action Q 교사 사용에 따른 bias와 선택 표본 편향을 허용할 수 있는가. head 독립성·bootstrap 다양성이 충분한가.
4. 원래 return이 같으면 유용한 signal을 만들 수 없다는 한계와, 일양분포에서 일차 covariance 0이 gradient 0을 뜻하지 않는다는 설명이 정확한가.
5. none의 AST 및 CPU byte 비교 범위가 충분한가. config metadata 변경을 포함해 운영상 필요한 호환성 기준을 충족하는가.
6. actor-only 평가와 마지막 annealing만으로 탐색 성과가 actor에 남는가. 별도 distillation을 추가하기 전에 무엇을 측정해야 하는가.
7. 추가 Q 메모리·연산과 공유 SGD가 기존 16대 IPPO 계약을 지키는가. 단순 모델 용량 증가와 탐색 효과를 구별할 통제가 있는가.
8. 보류한 potential novelty를 선택하려면 확장 Markov state, 할인율, terminal/truncation, 동적 potential을 정의하고 Ng 조건을 실제로 증명할 수 있는가. 증명 전에 해당 모듈을 활성화해서는 안 된다.

## 10. 보호 범위와 완료 판단

git 명령, add/commit/push를 실행하지 않았다. 노트북·기존 runs/results·제삼자 `environment/`를 편집하지 않았다. 보호 대상 `notebooks/`, `runs/`, `results/`의 2,406개 파일은 작업 전 목록·크기·수정시각과 대조한다. 전체 내용 hash 비교는 아니다. 새 evidence와 pytest 임시 fixture는 이번 `docs/research/logs/raw/` 안에 둔다.

PASS는 설계·구현 및 제한된 CPU fixture의 완료다. 학습 안정성, 재학습 완료, local_frontier 초과, 실제 맴돌기 해소는 모두 미검증이다.

## 11. TASK-171B 정오표: 학습 target, 이전 조건과 대조군

2026-11-09에 TASK-170 §11의 3·4번을 반영했다. 위 본문은 당시 설계와 검증 이력으로 보존하며, 충돌하는 표현은 이 정오표로 대체한다. 경계 KL과 비용 preflight는 별도 TASK-171A가 구현한 내용이며 이번 작업은 이를 유지한다.

### 11.1 optimizer와 불확실성 표현 정정

§3.3의 “독립 Adam”은 잘못된 설명이다. 정확한 구현은 **하나의 공유 Adam optimizer가 기본 5개 head를 관리하고, 각 minibatch에서 표본이 있는 head의 평균 loss를 backward한 뒤 전체 head 파라미터의 단일 gradient norm으로 clip한다**. 기본 학습률은 0.0003이다. 독립인 것은 head 초기화와 bootstrap membership이며 optimizer 또는 gradient clipping이 아니다.

이 UCB는 **아직 실험적으로 검증하지 않은 탐색 설계**다. head 간 불일치는 calibrated confidence나 통계적으로 유효한 신뢰상한으로 검증되지 않았다. bounded centering과 reference KL 제한은 confidence calibration 또는 학습 성능의 근거가 아니다.

### 11.2 target과 terminal/time-limit 명세

정확한 이름은 **action-conditional lambda-return 회귀**다. 원래 GAE advantage에 rollout 때의 old V를 더한 target을 실행된 행동의 Q에 회귀한다. optimal Q-learning 또는 unbiased Monte Carlo return 추정으로 부르지 않는다. 부분관측, old V 오차, 선택 표본 편향과 다중 agent 비정상성은 남는다.

기존 trainer는 `done = terminated or truncated`로 두므로 실제 terminal과 episode time-limit 모두 다음 V 및 GAE bootstrap을 끊는다. 이 time-limit은 해당 episode의 유한 horizon 경계로 처리되며 continuing-task의 time-limit 보정을 새로 구현한 것이 아니다. 일반 rollout buffer 절단은 done이 아니면 next-active agent의 old V로 bootstrap한다. inactive 행은 Q 손실에서 제외하고 다음 행에서 비활성화된 agent는 GAE bootstrap에서도 제외한다. 원래 reward, done, active 및 GAE 계산은 변경하지 않았다.

### 11.3 actor-only tail과 smoke 명세

§3.2의 “여러 update의 마지막 update는 actor-only”는 TASK-171A 경계 guard 이후 일반적으로 보장되지 않는다. §8·§9의 annealing 관련 문구도 **annealing만으로 탐색 성과가 actor에 남는다는 결론으로 사용하지 않는다**. actor-only 성능 개선과 적정 tail 길이는 별도 실험에서 확인해야 한다.

새 config `exploration_actor_only_tail_updates`는 마지막 N회의 수집/PPO update에 강도 0을 요청한다. 기본값 0은 기존 endpoint schedule을 유지하며, end=0이면 마지막 update에서 처음 0을 요청한다. N=1도 같은 요청 schedule이다. N>0은 end=0이어야 하고, 여러 update에서는 탐색 update를 최소 1회 남겨야 한다. 예를 들어 total_updates=10, N=3이면 update 8·9·10의 강도 0을 요청한다. tail은 첫 zero-bias 수집을 포함해 실제로 수행된 PPO update 수로 센다.

TASK-171A의 KL guard가 급격한 0 전환을 완화하면 양의 강도가 남을 수 있다. 따라서 설정값은 요청 길이이며 보장 길이가 아니다. `actor_only_updates`와 `actor_only_tail_completed`를 수집·PPO 당시 실제 강도에서 세고 마지막 update에서 로그로 남긴다. 완료 tail이 요청보다 짧으면 warning을 기록한다. 마지막 PPO 이후 강도가 0이 되었다는 사실은 완료한 actor-only update로 세지 않는다. total_updates=1은 start 강도를 유지하며 `incomplete annealing (smoke)` 경고를 남긴다.

### 11.4 대조군, 평가와 provenance

기본값 `none`은 유지한다. `mean_only`는 같은 수·구조의 Q head, 공유 Adam, 회귀 target과 KL guard를 사용하며 logits 보정에서 beta를 0으로 고정한다. 따라서 UCB 불일치 보너스 유무를 같은 Q 용량에서 비교할 수 있다. 평균 Q 보정 자체도 행동을 바꾸므로 none 대비 순수 용량 효과만을 측정하는 대조라고 주장하지 않는다.

`random_tilt`는 Q head와 Q optimizer 없이 유효 행동의 logits에 uniform[-1,1] 기반 보정을 더한다. 같은 centering/mask 규칙, 강도 schedule과 절댓값 2×강도 상한을 쓴다. seed 및 각 local obs/aux의 hash로 private CPU 난수열을 정해 동일 관측의 보정이 수집과 shuffled/chunked PPO 재계산에서 같다. global RNG를 소비하지 않으며 같은 관측은 같은 잡음을 받는다. Q-free 조건에서 실제 Q tilt와 표본별 RMS·분산 또는 계산 비용을 일치시켰다는 뜻은 아니다. 추가 CPU hashing/전송 비용도 측정하지 않았다.

세 opt-in mode는 모두 새 run 준비의 config에서만 선택한다. 기존 external_run.json, manifest, training_config와 checkpoint를 소급 수정하지 않는다. 기존 source identity를 새 코드에 맞춰 다시 쓰지 않으며 변경된 source 때문에 기존 준비 run의 검증이 거부된다면 새 run을 준비해야 한다. 이번 작업은 실제 run을 준비하거나 실행하지 않았다.

`evaluate`는 모든 config에서 기존 actor-only greedy이며 함수 본문도 변경하지 않았다. Q state가 checkpoint에 있거나 exploration config가 켜져 있어도 평가 logits에 Q나 random tilt를 섞지 않는다. 향후 none/UCB/mean_only/random_tilt 비교는 같은 map/split/seed/원래 reward/결정 예산을 맞추고 실제 계산 비용을 함께 보고해야 한다.

CPU 검증은 TASK-171B 리포트에 기록한다. GPU 학습, 환경 rollout, 성능 향상, calibration 및 전체 trainer resume를 검증한 결과는 없다.
