# M2a·M2b·M2c 휴리스틱 안내 모듈 구현 기록 (2026-11-18, 작업 L2)

- 상위 계약: `docs/research/stage1_experiment_framework_plan_20261118.md` 3절(모듈 목록), 4절(F1~F12), 6절(학습기),
  모듈 계약서 `docs/research/proposal/20261118_learn_module_contract.md`.
- 문제 정의: `docs/research/problem_definition.md` 2절 C2, 3.1절 M2a~M2c와 "귀속 주의" 문단.
- 근거 카드: `docs/reference/cards/G_method_20261118/`의 HEADER(`cao_2025_header.md`), Silver 2018, Rajeswaran 2018,
  Ross 2011, Tolstaya 2021. 이 문서의 문헌 수치는 카드에 적힌 것만 옮겼다.

## 1. 파일

| 파일 | 내용 |
|---|---|
| `sim2d_gen2/learn/modules/r1_teacher.py` | R1 교사 `R1Teacher`: 목표 칸, 경로 칸 목록, 이유 코드, 비용 측정 훅. 원본 R1 임포트 `reference_select`(시험용) |
| `sim2d_gen2/learn/modules/m2_guidance.py` | `HeuristicGuidanceChannels`(M2a), `ResidualLogitPolicy`(M2b), `BCAuxLoss`(M2c), `DAggerDataset`, `DAggerCollector`, `behavior_cloning_epoch`, `beta_schedule`, `teacher_requirements` |
| `sim2d_gen2/learn/modules/bc_runner.py` | M2c 실행기(E1 복제 전용, E2 복제 + PPO 미세조정) |
| `tests/gen2/test_m2_guidance.py` | 시험 18개 |
| `sim2d_gen2/experiment/registry.py` | M2 세 항목의 `factory_path`를 `m2_guidance`로, `status`를 `implemented`로(그 외 줄은 건드리지 않음) |

## 2. R1 교사

R1은 `scripts/posttraining_frontier.py`의 `select_actions`다. 원본 소스는 이 규칙이 "충실한 Yamauchi 재현이 아니고, 전체
지도 frontier 방법도 아니며, 비교 성능의 증거도 아니다"라고 스스로 밝힌다. 교사는 이 규칙을 바꾸지 않고 옮겼다.

- 입력: 정책 관측 `obs[:, 0:5]`(채널 0 장애물, 채널 1 빈 칸, 둘 다 0이면 미지)과 환경 `action_mask`. 보조 입력·KNN 채널은
  쓰지 않는다. 환경에 접근하지 않는다.
- 점수: 창 중심에서 관측된 빈 칸만 지나는 4연결 BFS 거리 `dist`, 유효 칸의 점수 = 창 안 4이웃 미지 칸 수 - 0.1 x `dist`.
  도달 불가 칸은 건너뛰고, 동점은 낮은 번호. 유효 칸이 하나면 그 칸, 도달 가능한 유효 칸이 없으면 가장 낮은 유효 번호.
- **동일성:** numba 커널로 다시 짰고, 원본 함수를 읽기 전용으로 임포트해 같은 입력에서 목표 칸이 같은지 시험한다
  (무작위 상태 320행, 실제 `Gen2Env` 상태, 이유 코드별 경우). 개발 중 무작위 1,200행에서도 불일치 0이었다.
- **경로:** 같은 BFS에서 처음 발견한 부모를 따라 중심에서 목표까지의 칸 번호(양 끝 포함). 최단 경로이며 이웃 순서가 원본과
  같아 결정적이다. 목표가 도달 불가(대체 칸)이거나 유효 칸이 없으면 빈 목록.
- **이유 코드:** `ok`(점수로 고름), `single_valid`, `unreachable_fallback`, `empty_mask`(목표 -1). 원본은 빈 마스크에서
  `ValueError`를 내지만 교사는 행 단위로 표시하고 계속한다.
- **E17:** `from_context(ctx)`는 `ctx.obs`와 `ctx.info["action_mask"]`만 읽는다. 시험은 `ctx.env`를 접근 즉시 실패하는
  객체로 바꿔 확인한다.
- **비용:** 호출마다 초를 쌓고(`calls`, `rows`, `total_seconds`), `ctx.meter.planner(이름, 초)`로 학습기 용량 기록(F6)에
  남긴다. 이름은 `r1_local_window@<모듈>`. CPU 1스레드 측정: 16대 33x33 창 한 결정당 약 0.3 ms(numba, 첫 호출의 JIT
  컴파일 제외), 파이썬 원본은 약 19 ms. 같은 조건의 CPU 정책 순전파(2스레드)는 약 250 ms라서 교사 비용은 작다.

## 3. M2a: `HeuristicGuidanceChannels`

- HEADER는 지역 노드가 기준 경로 위에 있는지 나타내는 이진 입력 두 개를 노드 특징에 더한다(카드, 6쪽 IV-B). 이 연구는 노드가
  아니라 33x33 칸 격자이므로 채널 0 = R1 목표 칸 원핫, 채널 1 = 경로 위 칸 이진으로 옮겼다. 보상은 바꾸지 않는다.
- 좌표계는 관측과 같다(행 `y`, 열 `x`, 칸 번호 `y*W+x`, 봉인 `train.flat_to_xy` 규약). 시험이 목표 칸 위치, 경로 칸이 관측의
  빈 칸인지, 시작 칸이 창 중심인지 확인한다.
- R1의 행동 격자는 정책 창과 같으므로 목표가 창 밖일 수 없다. 유효 칸이 없는 행만 목표 채널이 0이고
  `goal_in_window`가 거짓이다.
- 추가 배열: `<이름>.goal`(int64), `<이름>.reason`(int8), `<이름>.goal_in_window`(bool). 버퍼와 `batch["extras"]`로 간다.
- 정책: 코어가 `SpatialPolicyV2(extra_channels=2)`를 만든다. 추가 채널 줄기가 0 초기화라 같은 시드에서 시작 시점의 정책
  함수가 B0와 같다(`assert_policy_matches_b0` 통과). 끄면(관측 목록에서 빼면) B0 그대로다.

## 4. M2b: `ResidualLogitPolicy`

- 로짓 = `prior_scale` x onehot(R1 선택) + 잔차, 그 뒤 마스크. 잔차는 B0와 같은 인코더·actor 머리이며 마지막 합성곱의
  가중치와 편향을 0으로 둔다(Silver 2018의 마지막 층 0 초기화, 카드 3쪽 IV-A). 나머지 파라미터는 같은 시드의 B0와 같은
  값이다(시험).
- **이산 변형은 원문에 없다.** Silver 2018은 연속 행동 공간을 전제하고 DDPG + HER를 쓴다(카드). "휴리스틱 행동의 로짓에
  보정 로짓을 더하는" 이 형태와 비평가 burn-in 생략은 이 연구의 선택이다.
- 사전은 정책이 배치의 `obs[:, :5]`와 `mask`에서 R1을 직접 계산한다. R1이 관측과 마스크만 쓰므로 롤아웃, PPO 재계산, 평가가
  같은 값을 본다(버퍼 왕복 시험 통과). 프리셋 `m2b_residual_logits`에 관측 모듈이 없어서 택한 방식이다. 원래 R1은 환경
  마스크를 받는데 여기서는 정책 공간 마스크를 받는다. `cell_codec`이고 마스크 수정기가 없으면 둘은 같다.
- **argmax와 표집:** 잔차가 0인 시작 시점에는 `prior_scale > 0`이면 argmax가 R1 선택과 같다(시험: 0.5, 2, 8). 표집 확률은
  `e^s / (e^s + 유효 칸 수 - 1)`이다(시험). 기본 `s = 8`에서 유효 칸 171~306개(작은 스모크 상태에서 관측한 범위)이면 R1 칸의
  표집 확률은 약 0.91~0.95(계산)다. 0 초기화만으로 학습 중 표집이 R1과 같다고 가정하지 않는다. 평가 디코더는 spec
  `eval.decoder`로 미리 정한다.
- 잔차가 사전을 이길 수 있음: 합성 이득 신호(R1이 아닌 칸에 +1)로 기울기를 주면 argmax가 그 칸으로 바뀐다(시험).
- 끈 설정: `prior_scale=0`, `zero_init_residual=False`이면 B0와 같은 계산 경로를 지나 같은 파라미터·출력을 낸다
  (`assert_off_equals_b0` 통과).

## 5. M2c: `BCAuxLoss`, DAgger, `bc_runner`

- **보조 손실(PPO 경로):** `w(update) x CE(R1 행동 | 마스크 로짓)`. Rajeswaran 2018은 BC 초기화 뒤 정책 경사에 데모 로그우도
  항을 더하고 가중치를 반복마다 감쇠시킨다(카드: `w = λ0 λ1^k max A`, λ0 = 0.1, λ1 = 0.95, 6쪽). 이 연구는 이산 마스크
  정책이므로 교차 엔트로피로 바꾸고, 가중치는 이점(advantage)에 곱하지 않고 상수 일정으로 둔다(원문과 다른 점).
  Tolstaya 2021도 전문가 모방에 교차 엔트로피를 쓴다(카드 4쪽 F절).
- **라벨:** `on_rollout`이 롤아웃 상태 전체에 R1 라벨을 한 번 붙인다. 정책이 방문한 상태에 교사 라벨을 붙이는 것은
  DAgger의 라벨링 원리다(Ross 2011, 카드 알고리즘 3.1). 미니배치는 `batch["index"]`로 꺼내고, 색인이 없으면 미니배치에서
  직접 계산한다(두 경로가 같은 손실, 시험).
- **가중치 0이면 PPO와 비트 단위로 같다**(시험: 같은 버퍼, 같은 순열 난수에서 `state_dict` 동일). 가중치가 0인 업데이트는
  교사를 부르지 않는다.
- **DAgger(`DAggerCollector`, `DAggerDataset`):** i회차에 로봇·결정마다 β_i 확률로 교사 행동, 아니면 학습 정책 행동(기본
  argmax)을 실행하고, 방문한 활성 로봇 상태에 교사 라벨을 붙여 누적한다(카드: π_i = β_i π* + (1 - β_i) π̂_i). 기본 β는
  단순형 β_i = I(i=1)이고 `exponential`(0.5^(i-1) 형태)도 고를 수 있다. 데이터는 용량을 넘으면 오래된 행부터 버린다.
  관측은 float16으로 저장한다(관측 값 0, 0.5, 1은 정확, 아니면 저장 전 오류).
- **`bc_runner`:** `python -m sim2d_gen2.learn.modules.bc_runner --spec <json> [--seed] [--out-root] [--run-name]`.
  `train.stages = ["bc_pretrain"]`(프리셋 `m2c_bc_only`, E1)이면 DAgger 반복과 복제 후 `e1_bc_last.pt`,
  `["bc_pretrain", "ppo"]`(프리셋 `m2c_bc_warmstart`, E2)이면 E1 가중치에서 PPO(+ `bc_aux`)를 이어 `e2_ppo_last.pt`와
  `e2_ppo_best.pt`(선택 규칙, 검증 집합)를 더 남긴다. 복제 손실, 교사 일치율(새로 모은 정책 상태에서의 on-policy 일치율과
  학습 데이터 일치율), β, 누적 행 수를 `bc_metrics.jsonl`과 `train.log`에 남긴다.

### 5.1 E1과 E2를 따로 남기는 이유와 방법

HEADER의 절제(카드, 표 I, 9쪽)에서 전문가 행동에 대한 행동 복제(BC 661 m)와 보상 형성 학습(RS 627 m)은 ARiADNE(606 m)보다
나빴다. "R1을 모방한 뒤 PPO"만으로는 부족할 수 있으므로, 복제 단계 자체의 D95(E1)와 PPO 미세조정 뒤의 D95(E2)를 따로
측정해야 원인을 나눌 수 있다(문제 정의 3.1절 귀속 주의).

- E1 체크포인트(`kind = "e1_bc"`)와 E2 체크포인트(`kind = "e2_ppo_last"`, `"e2_ppo_best"`)는 이름과 `kind`가 다르고,
  `payload["m2c"]["stage"]`가 `"E1"` 또는 `"E2"`다. E2 기록은 `init_checkpoint`로 E1 파일을 가리킨다.
- E1은 검증 집합에서 고르지 않는다(마지막 체크포인트, 사전 지정). E1 끝에 검증 집합 평가를 한 번 기록만 한다.
- 두 체크포인트 모두 `eval_suite.py --policy gen2:<경로>`로 평가된다(스모크 확인, 8절). 평가 행의 `policy_meta`에
  `checkpoint_kind`(`e1_bc` 또는 `e2_ppo_last`)와 `info_class`(`heuristic_guided`)가 남는다.
- 결정 수 기록: `capacity.json`에 `env_decisions_bc`(교사·DAgger 롤아웃)와 `env_decisions_ppo`를 따로 적는다.
- **(2026-11-19 F2 결정, X4a-01) E1 결정 수는 F2 예산에 포함한다.** 기본 `train.budget_accounting="total_including_bc"`에서
  E2의 PPO 몫 = `train.total_decisions` - (`dagger_iterations` x `decisions_per_iteration`)이고, F2는 arm 사이 총 결정 수
  (BC + PPO, 올림 뒤)를 비교한다. 계산은 `sim2d_gen2/experiment/budget.py`의 `effective_decisions` 하나로 F2·학습기·`bc_runner`·
  `bc_aux` 가중치 일정이 공유한다. E1만 하는 arm(`m2c_bc_only`)은 예산 종류 `bc_only`로 F2 동일 예산 비교에서 빠지고
  정보로 보고된다. BC 비용을 따로 세려면 `train.budget_accounting="ppo_only"`(F2 경고, 결과표 표시). 사용자가 이 정책을
  바꾸는 위치는 spec의 `train.budget_accounting`이다. 자세한 내용은 `20261119_f2_fixes_notes.md`.

## 6. 기본값표

근거 구분: "카드"는 카드에서 온 값 또는 형태, "원본"은 R1 소스 값, "임의"는 임의 선택이며 민감도 대상이다.

| 모듈 | 인자 | 기본값 | 근거 |
|---|---|---|---|
| 교사(공통) | `distance_weight` | 0.1 | 원본(`posttraining_frontier.py`, 조정하지 않은 대리값) |
| M2a | `path_include_start` | 참(경로 채널에 로봇 칸 포함) | 임의 |
| M2b | `prior_scale` | 8.0 | 임의(시작 시점 R1 칸 표집 확률이 약 0.9가 되도록 고름) |
| M2b | `zero_init_residual` | 참 | 카드(Silver 2018 IV-A) |
| M2c | `weight0` | 0.5 | 임의(Rajeswaran의 λ0 = 0.1은 이점에 곱하는 값이라 단위가 다름) |
| M2c | `decay` | `linear` | 임의(감쇠한다는 점은 카드 Rajeswaran 2018) |
| M2c | `decay_fraction` | 0.5(전체 학습 결정 수의 절반에서 0) | 임의 |
| M2c | `exponential` 바닥 | `decay_fraction` 지점에서 1%, 그 뒤 0 | 임의 |
| bc_runner | `dagger_iterations` | 4 | 임의 |
| bc_runner | `decisions_per_iteration` | 2048(환경 결정) | 임의 |
| bc_runner | `beta_schedule`, `beta_decay` | `indicator`, 0.5 | 카드(Ross 2011 β_i = I(i=1), 0.5^(i-1)) |
| bc_runner | `bc_epochs`, `bc_minibatch` | 4, 512 | 임의 |
| bc_runner | `bc_lr`, `max_grad_norm` | 3e-4, 0.5 | 임의(PPO 기본값과 같은 값) |
| bc_runner | `dataset_capacity` | 30000 로봇 행(33x33 float16 관측 기준 약 330 MB) | 임의 |
| bc_runner | `policy_decoder` | `argmax` | 임의(평가 기본 디코더와 같게) |
| bc_runner | `select_eval` | 참(E1 끝 검증 평가 1회, 기록만) | 임의 |

파라미터 수(33x33, hidden 96, 보조 46차원): B0 746,210. M2a 747,938(비 1.0023, 추가 줄기 2x96x3x3). M2b 746,210(비 1.0).
M2c는 B0 정책 그대로(비 1.0). 모두 F6 경고 범위(0.5~2배) 안이다.

### 6.1 spec에서 바꾸는 법

관측·손실 모듈과 `bc_runner`는 `method.module_args.<등록 이름>` 사전을 읽는다. 예:

```json
"method": {"losses": ["bc_aux"], "teacher": "r1_local_window",
           "module_args": {"bc_aux": {"weight0": 0.2, "decay": "exponential"},
                           "bc_runner": {"dagger_iterations": 6, "beta_schedule": "exponential"}}}
```

모르는 키는 오류다. 생성자 인자와 spec 값이 서로 다르면 오류다. `spec_adapter`는 `method.module_args`를 "모르는 키"로
경고만 하고 그대로 넘긴다. 정책 슬롯(`residual_logits`)은 코어 `build_policy`가 `context`를 넘기지 않아 spec에서 바꿀 수
없다(레지스트리 `factory_kwargs`로만 가능, 9절 요청 2).

## 7. 정보 등급과 귀속

- 세 모듈 모두 `info_class = "heuristic_guided"`이고 레지스트리 선언과 같다(조립 시 표지 검사, 시험). 조립 결과
  `bundle.info_class`가 `heuristic_guided`이며 학습 로그(`bundle=`), 체크포인트, `eval_suite` 행의 `policy_meta.info_class`로
  따라간다(스모크 확인).
- `needs_teacher_at_inference`: M2a 참, M2b 참(실행 때도 R1 출력을 입력으로 받는다), M2c 거짓(학습 때만 교사를 쓴다).
  `m2_guidance.teacher_requirements(bundle, policy)`가 `{"info_class", "teacher", "needs_teacher_at_inference",
  "teacher_at_inference_modules"}`를 만든다. `bc_runner`는 이것을 `train.log`, `capacity.json`, 체크포인트 `m2c`에 남긴다.
- **귀속 주의(문제 정의 3.1절):** M2a, M2b가 R1에 가까워지는 것은 학습의 이득이 아니라 안내 신호의 이득일 수 있다. R1 대비
  우위는 "안내 신호 + 학습 보정"의 합으로만 해석하고 `self` 등급 arm(M1, M3, M7)과 섞지 않는다. M2b는 시작 시점 argmax가
  이미 R1이므로, 학습 곡선의 출발점이 R1 수준인 것은 구성상 당연하다. M2c는 E1과 E2를 따로 낸다.

## 8. 시험과 스모크 기록(2026-11-18, CPU)

- `python -m pytest tests/gen2/test_m2_guidance.py -q -p no:cacheprovider`: 18개 통과(약 60초, 가장 긴 시험 약 18초).
- `tests/gen2/` 전체: 442개 중 440개 통과, 2개 실패. 실패 둘은 이 작업 밖이다. (1) `test_experiment_spec.py::
  test_every_plan_id_is_registered`는 학습 항목이 모두 `planned`라고 가정해, 작업 T가 이미 `implemented`로 둔
  `b0_masked_cnn`(목록 첫 항목)에서 먼저 실패한다. (2) `test_m1_nodes.py::test_policy_is_equivariant_to_node_order[0-False]`는
  M1 작업자의 모듈 시험이다.
- `python -m sim2d_gen2.learn.run --spec <프리셋 + 작은 설정>`(로봇 3대, 학습 지도 2장, 2업데이트, CPU):
  `m2a_guidance_channels`, `m2b_residual_logits` 완료. `m2c_bc_warmstart`는 `spec_adapter`가 `train.stages`의
  `bc_pretrain`을 거부해 `run.py`로는 돌지 않는다(`NotImplementedError`, 코어 설계대로). 같은 프리셋의 `train.stages`만
  `["ppo"]`로 바꾼 것(보조 손실만, 복제 초기화 없음)은 `run.py`로 완료.
- `python -m sim2d_gen2.learn.modules.bc_runner`: `m2c_bc_only`(E1)와 `m2c_bc_warmstart`(E1 + E2) 완료.
- `scripts/gen2/eval_suite.py --policy gen2:<체크포인트> --horizon 5`: 위 다섯 체크포인트(M2a, M2b, M2c PPO 전용, E1, E2)가
  모두 5결정 평가를 마쳤다. 학습 성능은 보지 않았다.

## 9. 계약에서 바꾸거나 더한 것, 코어 확장 요청

바꾸거나 더한 것(코어 파일은 고치지 않음):

1. 레지스트리 `factory_path`: 계약서의 경로 규칙(`m2a`, `m2b`, `m2c`)과 달리 지시서가 정한 한 파일 `m2_guidance`로 맞췄다.
2. M2b의 사전은 관측 모듈이 아니라 정책 안에서 계산한다(프리셋에 관측 모듈이 없음). 계약서 4.2절의 `logit_prior_key` 훅은
   쓰지 않았다. 대신 `prior_key` 인자로 외부 배열도 받을 수 있다.
3. 교사 라벨은 관측 모듈 배열이 아니라 손실 모듈의 `on_rollout`이 버퍼에서 직접 만든다(계약서 4.5절은 관측 모듈 배열을
   권장). 같은 이유(프리셋에 관측 모듈이 없음)다.
4. 모듈 인자를 `method.module_args.<이름>`에서 읽는다(spec 스키마에 없는 키).
5. `bc_runner`는 `trainer.py`의 비공개 도우미(`_logger`, `_close_logger`, `_write_json`)와 `RunLock`을 임포트해 쓴다.

코어에 필요한 확장 지점(고치지 않고 요청만 한다):

1. `sim2d_gen2/learn/spec_adapter.py` `adapt()`와 `trainer.py` `_train()`: `train.stages = ["bc_pretrain", "ppo"]`를 받거나,
   `learn.init_checkpoint: Optional[str]`(정책 `state_dict`를 불러 시작) 손잡이. 그러면 E2를 `bc_runner` 안의 PPO 반복이
   아니라 코어 학습기(재개, 잠금, 선택 규칙 전부)로 돌릴 수 있다. 지금 `bc_runner`의 E2는 재개를 지원하지 않는다.
2. `assembly.build_policy(bundle, ..., context=None)`: 정책 팩토리에도 `context`(또는 `method.module_args[정책 이름]`)를
   넘기는 것. 지금은 M2b의 `prior_scale`을 spec에서 바꿀 수 없다.
3. `sim2d_gen2/experiment/spec.py` `MethodSpec`: `module_args: Mapping[str, Mapping[str, Any]]` 필드. 지금은 사전 spec에서만
   쓰이고 `ExperimentSpec.from_dict`는 이 키를 모를 수 있다(`p_spec_sha256`이 None이 될 수 있음, 확인하지 못함).
4. 정책이 계획기 비용을 남기는 길: `rollout.Collector`와 `evaluate.PolicyActor`가 정책에 `meter`를 알려 주는 것(예:
   `policy.meter = self.meter`를 수집 시작에 한 번). 지금 M2b의 R1 비용은 `policy.teacher.stats()`에만 쌓이고
   `capacity.json`에 들어가지 않는다. 손실 모듈(`bc_aux`)도 같은 문제로 비용을 `metrics.jsonl`의 `loss.bc_aux.teacher_seconds`로만
   남긴다(`bc_runner`의 E2는 이를 `meter.planner`로 옮겨 적는다).
5. `evaluate.harness_setup`의 `meta`와 `trainer`의 `bundle=` 줄에 `needs_teacher_at_inference`(`teacher_requirements`)를
   넣는 것. 지금은 모듈 속성과 도우미로만 제공한다.
6. 레지스트리에 실행기 경로 필드(예: `runner`). 지금은 `BCAuxLoss.runner` 클래스 속성으로만 `bc_runner`를 가리킨다.
7. `tests/gen2/test_experiment_spec.py::test_every_plan_id_is_registered`(작업 P 소유): 학습 항목이 `implemented`일 수
   있게 고쳐야 한다.

## 10. 알려진 한계와 놓치기 쉬운 점

- M2b는 정책 순전파마다(PPO 미니배치 포함) R1을 CPU에서 다시 계산한다. 배치 텐서를 CPU로 옮기므로 GPU 학습에서 동기화가
  생긴다. numba 비용 자체는 작다(2절).
- 마스크 수정기(M5m 등)와 결합하면 M2b의 사전과 `bc_aux` 라벨은 수정된 정책 마스크 위의 R1이 되어 원래 R1과 다를 수 있다.
  M2a는 환경 마스크로 R1을 계산하므로 목표가 수정된 마스크 밖일 수 있다.
- `bc_aux`와 M2b는 `cell_codec`(행동 = 환경 칸)만 지원한다. **M1+M2c는 미지원 조합으로 선언했다(2026-11-19 F2, X4a-06)**:
  레지스트리의 `bc_aux`가 `slot:decoder=cell_codec`를 요구하고 `node_codec`과 충돌하므로 `validate()`(R3·R4)와 `assemble()`이
  학습 시작 전에 한국어 이유와 함께 거부한다. 지원하려면 노드 대표 칸과 교사 칸의 매핑이 필요하다(후속 과제). 노드 코덱(M1)과
  결합하려면 상태별 `codec.encode` 결과를 관측 모듈 배열로 버퍼에 남겨야 한다. M2a는 코덱과 무관하다. `DAggerCollector`는 `codec.encode`를 부르므로 코덱이 encode를
  지원하면 동작한다(노드 코덱 결합은 시험하지 않음).
- PPO 경로의 `bc_aux`는 직전 롤아웃 상태만 라벨링한다. 이전 롤아웃의 누적 재생은 `bc_runner`의 E1에만 있다.
- 가중치 일정은 업데이트 번호 기준이다. `learn.total_updates`로 스모크 업데이트 수를 바꾸면 감쇠 길이도 따라 바뀐다.
- numba 커널은 `cache=False`라서 프로세스마다 첫 호출에 수 초의 JIT 컴파일이 든다. 스모크의 `capacity.json` 계획기
  시간(결정당 0.17 s)은 이 컴파일 시간이 대부분이며 정상 상태 비용이 아니다.
- `DAggerDataset`은 메모리에만 있고 체크포인트에 저장하지 않는다. `bc_runner`는 재개를 지원하지 않는다(같은 이름으로 다시
  시작하면 `FileExistsError`, 단계 실행의 E1 이름이나 E2 상태가 없는 이름으로 `--resume`하면 `run_stages`가 명확한 오류).
  E2(코어 PPO) 재개는 지원한다(2026-11-19 CPU 스모크 시험 `tests/gen2/test_f2_resume.py`).
- E1 결정 수는 F2 예산에 포함한다(2026-11-19 결정, 5절 참고).

## 11. 확인하지 못한 것

- 실제 학습 성능(D95, E1과 E2의 차이)은 보지 않았다. 스모크는 끝까지 도는지만 확인했다.
- GPU에서의 동작과 처리량, 16대 팀에서의 `bc_runner` 메모리 사용량.
- `ExperimentSpec.from_dict`가 `method.module_args`를 받는지.
- M2a를 M1(노드 정책)과 결합한 프리셋 `m1_m2a_nodes_guided`, `combo_m1_m2a_m3`의 학습. 실제 레지스트리로 조립까지는
  확인했다(정보 등급 `heuristic_guided`, `heuristic_guided+train_privileged`, 추가 채널 2).
