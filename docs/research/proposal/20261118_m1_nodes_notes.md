# M1 후보 노드 표현과 노드 어텐션 정책: 구현 노트 (2026-11-18, 작업 L1)

- 코드: `sim2d_gen2/learn/modules/m1_nodes.py`
- 시험: `tests/gen2/test_m1_nodes.py`(18개)
- 상위 계약: `docs/research/stage1_experiment_framework_plan_20261118.md` 3절 M1, 4절 F6, 6절. 모듈 계약서 `20261118_learn_module_contract.md`.
- 레지스트리 이름: `frontier_nodes`(관측), `node_attention`(정책), `node_codec`(디코더). 정보 등급은 셋 다 `self`.
- 프리셋: `ExperimentSpec.preset("m1_nodes")`.

## 1. 무엇을 바꾸는가

B0는 33x33 창의 원시 칸(유효 칸 약 251개)에서 CNN 로짓으로 목표 칸을 고른다. M1은 같은 관측과 같은 유효 마스크에서 **frontier 군집 노드를 최대 K개(기본 32)** 만들고, 노드 특징을 어텐션으로 서로 섞은 뒤 포인터 헤드로 노드 하나를 고른다. 고른 노드는 코덱이 대표 칸(환경 유효 칸)으로 바꿔 환경에 넘긴다. 비학습 계획기(R1 등)는 부르지 않는다.

가설(반증 가능, 보장 없음): 같은 학습 예산(`train.total_decisions`)에서 M1 정책의 D95가 B0보다 짧다. 이 작업은 구현과 계약 시험까지이며 성능은 재지 않았다.

문헌 근거(카드에 있는 사실만):
- ARiADNE 카드: 행동을 이웃 노드 최대 k=20으로 묶고, 노드 특징은 좌표, 관측 가능한 frontier 수(utility), 방문 여부, 정책은 6층 어텐션 인코더와 포인터 디코더(3쪽).
- Kool 2019 카드: 위치 인코딩 없는 어텐션 인코더(N=3층, 헤드 8, d_h=128), 마스크된 호환도를 tanh로 [-C, C](C=10)에 자른 뒤 softmax(식 6~8, 4쪽).
- Cai 2024 카드: frontier 칸을 Mean-Shift로 군집화하고 군집 중심 근처 frontier를 후보 목표로 둔다(4쪽 IV-A).
- Ye 2022 카드: frontier 노드는 frontier 칸 표본(4쪽 각주 1).
- Cao 2024, HEADER 카드: 같은 계열의 어텐션 그래프 정책. 이 모듈은 그 특권 critic(M3), guidepost(M2a) 요소는 담지 않는다.

이 모듈의 구조는 위 카드들의 아이디어를 이 연구의 칸 격자에 옮긴 변형이며, 어느 원문의 구현과도 같지 않다(그래프 간선 없음, 이웃 제한 없음, 군집화는 Mean-Shift가 아니라 격자로 자른 연결 성분).

## 2. 정의

### 2.1 후보 생성(`FrontierNodes`, `compute_nodes`)

입력은 `ctx.obs`(환경 5채널 창)와 `ctx.info["action_mask"]`(환경 유효 마스크)뿐이다. 로봇마다:

1. 미지 칸 = 채널 0(장애물, 창 밖, 알려진 고장 로봇 오버레이)과 채널 1(알려진 자유 칸)이 둘 다 0인 칸.
2. 후보 칸 P = 환경 유효 칸 중 **frontier 칸**: 자유 칸이면서 4이웃에 미지 칸이 있는 칸. 정의는 `sim2d_gen2/baselines.py`의 frontier와 같다. 이득 조건(`ig >= frontier_min_gain`)은 환경 마스크가 이미 걸어 둔다(`sim2d/kernels.py`의 `_local_action_masks`).
3. **폴백.** P가 비면 P = 환경 유효 칸 전체로 둔다. 환경 마스크는 이득 칸이 없을 때 "frontier 흐름장 값이 가장 작은 도달 칸 하나" 또는 "제자리(창 중앙)"만 허용하므로(B0가 쓰는 마스크 규칙), 폴백 노드는 B0가 그 상황에서 고를 수 있는 칸과 같다. 창 경계 밖에만 미지 칸이 있는 이득 칸처럼 유효 칸은 있지만 frontier 칸이 없을 때도 이 폴백을 쓰고, 특징 `is_frontier=0`으로 표시한다.
4. P를 8연결(기본) 성분으로 묶되 `tile_size`(기본 6) 격자 칸 경계를 넘지 않게 자른다. 긴 frontier 띠가 노드 하나로 뭉치지 않게 하려는 것이다.
5. 군집마다 대표 칸 = 군집 칸 중 군집 중심(칸 좌표 평균)에 가장 가까운 칸, 동점은 낮은 평면 번호. 군집 칸은 모두 환경 유효 칸이므로 **대표 칸은 항상 환경이 받아들이는 목표 칸**이다(시험: `test_decoded_cells_are_env_valid_and_match_build`, 실제 환경 3결정 x 32노드).
6. 군집이 K개를 넘으면 (군집 크기 큰 순, 대표 칸 경로 거리 짧은 순, 평면 번호 작은 순)으로 앞의 K개만 남긴다. 노드 번호는 이 순서다.
7. 환경 마스크가 한 칸도 허용하지 않는 행은 환경 커널상 생기지 않는다. 생기면 노드가 없고, 정책의 마스크 규칙(유효 행동이 없으면 0번을 연다, `policies._masked`)으로 0번 노드가 골라지며 코덱은 평면 칸 0을 낸다. B0가 같은 상황에서 칸 0을 고르는 것과 같다.

배열(모두 `extras`로 정책에 감): `frontier_nodes.features` float32 [A, K, 9], `frontier_nodes.cells` int64 [A, K](없는 자리 -1), `frontier_nodes.exists` bool [A, K].

### 2.2 노드 특징 (9개, 단위는 칸)

| 번호 | 이름 | 정의 | 출처 |
|---|---|---|---|
| 0 | dx | (대표 칸 x - 중앙 x) / 반창 | 관측 좌표 |
| 1 | dy | (대표 칸 y - 중앙 y) / 반창 | 관측 좌표 |
| 2 | path | 창 안 자유 칸(채널 1) 4연결 BFS 경로 길이 / (2 x 반창), 상한 4, 닿지 않으면 4 | 채널 1 |
| 3 | euclid | 중앙에서 대표 칸까지 유클리드 거리 / 반창 | 관측 좌표 |
| 4 | size | log(1 + 군집 칸 수) / log(1 + 창 칸 수) | 채널 0, 1, 마스크 |
| 5 | unknown | 대표 칸 주변 (2r+1)^2 정사각형(창 안) 중 미지 칸 비율, r = `utility_radius` | 채널 0, 1 |
| 6 | mate | 대표 칸에서 창 안 이웃 로봇(채널 3)까지 최소 유클리드 거리 / 반창, 상한 2, 없으면 2 | 채널 3 |
| 7 | is_frontier | frontier 군집 1, 폴백 군집 0 | 채널 0, 1, 마스크 |
| 8 | is_centre | 대표 칸이 자기 칸(제자리)이면 1 | 관측 좌표 |

경로 거리의 근거: 환경 마스크의 도달성은 계획 지도의 자유 칸 4연결 범람(`_local_action_masks`)이고, 창 관측 채널 1은 같은 계획 지도에서 오버레이를 뺀 자유 칸이므로 같은 연결성을 쓴다.

정책은 여기에 (a) `concat` 관측 모듈 채널(예: M2a 안내 채널)을 대표 칸에서 읽은 값을 특징으로 덧붙이고, (b) 환경 보조 벡터 `aux`(이웃 KNN 특징 8x5, 자기 상태 원핫 3, frontier 방향 힌트 3)를 임베딩해 모든 노드에 더한다. B0도 같은 `aux`를 모든 칸에 더한다.

**쓰지 않는 것.** 방문 여부, 방문 횟수, 직전 결정에서 같은 노드를 골랐는지 같은 이력 특징은 쓰지 않는다. 환경의 `visit_counts`는 정책 관측에 없으므로 쓰면 관측에 없는 상태를 만드는 것이 된다. 레지스트리의 `frontier_nodes` 설명 문구에는 "방문 여부"가 남아 있다(작업 P 소유 문구, 고치지 않음, 6절 요청 참고).

### 2.3 정보 등급 `self`의 근거

`FrontierNodes.reads`에 적은 네 입력만 읽는다: `ctx.obs` 채널 0, 1, 3과 `ctx.info["action_mask"]`. 시험 `test_features_read_only_observation_channels_0_1_3_and_the_mask`가 (1) 채널 2, 4를 바꿔도 출력이 같음, (2) 채널 3 변화는 특징 6만 바꿈, (3) `ctx.env`에 어떤 속성 접근을 해도 실패하는 객체를 넣어도 동작함을 확인한다. 정답 지도, 다른 성분 로봇, 비학습 계획기 출력은 쓰지 않는다. 코덱도 같은 입력만 쓴다.

### 2.4 코덱(`NodeCodec`)

- `n_actions = K`, `mask(ctx)` = 노드 존재 [A, K].
- `decode(actions, ctx)` = 같은 상태에서 노드를 다시 계산해 대표 칸을 낸다. 계산은 결정적이라 `FrontierNodes.build`가 버퍼에 남긴 `frontier_nodes.cells`와 같다(시험으로 확인).
- `encode(cells, ctx)` = 그 칸이 대표 칸인 노드, 아니면 대표 칸이 유클리드 거리로 가장 가까운 노드(동점은 낮은 번호). 교사 행동을 노드 공간으로 옮길 때 쓰며 근사다.
- 한 결정에서 노드 계산은 세 번(코덱 마스크, 관측 모듈, 디코드) 일어난다. 16대 기준 한 번에 약 0.59 ms라서 캐시를 두지 않았다(캐시가 없으면 상태 일치 오류가 생길 여지도 없다).

### 2.5 정책(`NodeAttentionPolicy`)

노드 특징(9 + 추가 채널 수) -> Linear-ReLU-Linear -> (+ aux 임베딩) (+ 지도 문맥, 선택) -> 사전 정규화 자기 어텐션 `n_layers`층(헤드 `n_heads`, 앞먹임 `ff_mult x d`, 드롭아웃 없음, 위치 인코딩 없음) -> LayerNorm -> 포인터 로짓 `C * tanh(q(g) . k(h_i) / sqrt(d))`(g = 존재 노드 평균 임베딩, C = `logit_clip`) -> 마스크. 가치 = [평균, 최대] 풀링 -> Linear-ReLU-Linear.

- **등변성:** 노드별 연산, 마스크 어텐션, 순서 불변 풀링만 쓰므로 노드 순서를 섞으면 같은 노드가 같은 로짓을 받고 가치는 같다(시험, 추가 채널과 지도 문맥을 켠 경우 포함).
- **초기화:** 질의 층은 직교 이득 0.01(B0의 마지막 로짓 층과 같은 이득)이라 시작 로짓이 0 근처, 즉 존재 노드 위에서 거의 균등이다. 시험에서 엔트로피 / log(존재 노드 수)의 최솟값이 0.999를 넘는다. 가치 마지막 층은 B0처럼 직교 이득 1.0, 편향 0.
- **어텐션 직접 구현:** `nn.TransformerEncoderLayer`와 `nn.MultiheadAttention`은 평가 모드에서 다른 계산 경로(빠른 경로)를 탈 수 있어 수집 때와 재계산 때 값이 달라질 위험이 있다. 그래서 같은 식을 직접 썼다.
- **노드가 없는 행:** 어텐션과 풀링에서 0번 노드를 참여시켜 값이 유한하게 유지된다(그 로짓은 마스크 규칙을 따른다).
- **critic 전용 입력(M3와 결합할 때):** `critic_extra_channels > 0`이면 [관측, critic 입력]을 작은 CNN으로 요약한 값 항을 가치에 더한다. 마지막 층이 0으로 시작하고 다른 층을 모두 만든 뒤 만들어서, 같은 시드의 시작 함수가 critic 경로 없는 정책과 같다. `actor_logits`는 critic 입력 없이 동작한다.
- **`use_map_context`(기본 False):** 켜면 정책 입력 창(5 + 추가 채널)을 작은 CNN으로 요약한 벡터를 모든 노드 임베딩에 더한다. 기본 M1(순수 노드 정보)은 끈 상태이고, 켠 상태는 별도 arm 후보다(지도 패턴을 직접 보는 정보가 더해지므로 결과표에서 따로 표기). 마지막 층 0 초기화로 켜도 같은 시드의 시작 함수는 끈 상태와 같다(시험).

## 3. 기본값표

| 손잡이 | 기본값 | 근거 구분 |
|---|---|---|
| `max_nodes`(K) | 32 | 계획서 3절 M1 "최대 K개, 기본 32" |
| `tile_size` | 6 | 임의 선택, 민감도 대상 |
| `connectivity` | 8 | 임의 선택, 민감도 대상 |
| `utility_radius`(r) | 5 | 임의 선택(팀 기본 `lidar_radius_cells=5`에 맞춤), 민감도 대상 |
| 경로 거리 정규화와 상한 | 2 x 반창, 상한 4 | 임의 선택 |
| 팀원 거리 상한 | 2 반창 | 임의 선택 |
| 군집 우선순위 | 크기, 경로 거리, 평면 번호 | 임의 선택, 민감도 대상 |
| `n_layers` | 2 | 이 작업 지시서 기본(ARiADNE·HEADER는 6층, Kool 2019는 3층) |
| `n_heads` | 4 | 이 작업 지시서 기본(Kool 2019는 8) |
| `ff_mult` | 4 | 임의 선택(Transformer 관례) |
| `d_model` | None -> 자동: 같은 크기 B0 파라미터 수에 가장 가까운 8과 `n_heads`의 공배수. 33x33, hidden 96, aux 46이면 160 | F6(용량 맞추기) |
| `logit_clip`(C) | 10.0 | Kool 2019 카드(C=10) |
| 질의 층 초기화 이득 | 0.01 | B0 로짓 층과 같은 이득 |
| `use_map_context` | False | 지시서(끈 상태가 기본 M1) |
| `map_context_channels` | 32 | 임의 선택(켤 때만, critic 경로 CNN 폭과 공용) |

용량(F6): 33x33 창, hidden 96, aux 46에서 M1 정책 782,561개, B0 746,210개, 비 1.049. 시험(`test_parameter_count_matches_b0_scale_and_formula`)이 해석식과 실제 수의 일치와 비 0.5~2를 확인한다. `hidden_dim`을 바꾸면 자동 `d_model`도 같은 크기 B0에 맞춰 다시 정해진다.

추론 시간(이 노트북 CPU, torch 1스레드, 16대, 한 상태, 평균, 참고값):
- 노드 계산 `compute_nodes` 1회 약 0.59 ms(한 결정에 3회).
- 정책 순전파 약 12.4 ms. 같은 조건의 B0 순전파 약 382 ms. B0는 33x33 전체에 96채널 합성곱 9층이고 M1은 노드 32개 위 어텐션 2층이라 생긴 차이다. GPU와 다른 스레드 수에서는 재지 않았다.

## 4. 사용 방법

```python
from sim2d_gen2.experiment.spec import ExperimentSpec
spec = ExperimentSpec.preset("m1_nodes")           # observation=[frontier_nodes], policy=node_attention, decoder=node_codec
spec = spec.with_(**{"team.n_robots": 16})
```

- 학습: `python -m sim2d_gen2.learn.run --spec spec.json`(노트북 11의 시작 셀). 평가: `scripts/gen2/eval_suite.py --policy gen2:<체크포인트>`.
- M1+M2a(`m1_m2a_nodes_guided`): M2a의 `concat` 채널은 정책이 대표 칸에서 읽어 노드 특징으로 쓴다(`extra_channels`가 자동으로 들어온다).
- 노드 정의 손잡이 바꾸기: 지금은 사전 spec의 `method.module_options.frontier_nodes`(예: `{"max_nodes": 16, "tile_size": 4}`)로만 가능하다. P의 `ExperimentSpec.method`에는 이 키가 없어 `with_`가 거부한다(6절 요청 1). 학습기 `spec_adapter`는 이 키를 "모르는 키" 경고와 함께 통과시키고, `FrontierNodes`와 `NodeCodec`은 같은 규칙(`resolve_node_params`)으로 값을 읽으므로 둘이 어긋나지 않는다.
- 정책 손잡이(`d_model`, `n_layers`, `n_heads`, `logit_clip`, `use_map_context`)는 생성자 인자다. 정책 팩토리는 학습기 설정을 받지 않으므로(`assembly.build_policy`) 지금은 레지스트리 `factory_kwargs`로만 바꿀 수 있다(6절 요청 2).

## 5. 알려진 한계와 위험

1. **K 자르기가 실제로 일어난다.** 16대 첫 상태 한 번에서 자르기 전 군집 수가 13~37개였고 두 로봇이 32를 넘었다. 넘는 군집은 우선순위(큰 군집 먼저)로 버려지므로 가까운 작은 frontier가 빠질 수 있다. `tile_size`를 키우거나 K를 늘리면 줄어든다. 학습 중 잘린 비율은 기록하지 않는다(`FrontierNodes.last_n_raw`에만 남음, 지표 연결은 요청 3).
2. **창 안 정보만 쓴다.** frontier, 경로 거리, 팀원 거리는 33x33 창 안에서만 계산된다. 창 밖 frontier는 노드가 될 수 없고, 이는 환경 행동 공간 자체의 제약(목표는 창 안 칸)과 같다.
3. **행동 공간이 B0의 부분집합이다.** B0는 유효 칸 약 251개 어디든 고를 수 있지만 M1은 대표 칸만 고른다. frontier가 아닌 이득 칸(벽 너머 미지 칸을 라이다로 볼 수 있는 내부 칸)은 frontier 칸이 하나라도 있으면 후보가 되지 않는다. 이것이 이득인지 손실인지는 학습 결과로만 알 수 있다.
4. **mask modifier와 함께 쓸 때.** 수정기는 정책 행동 공간 [A, K]의 마스크를 받는다. 칸 공간 [A, H*W]를 가정한 수정기(예: M5m Voronoi 마스크)를 그대로 붙이면 모양이 맞지 않는다(코어 `prepare_step`은 모양이 다른 결과를 오류로 거부한다. M5m과 실제로 결합해 보지는 않았다). 노드 공간 수정기는 `extras`의 `frontier_nodes.cells`로 칸을 알아야 하는데, 수정기는 관측 모듈보다 먼저 불리므로(`rollout.prepare_step`) 그 배열을 볼 수 없다. 수정기가 `ctx`에서 노드를 다시 계산하면 된다(`compute_nodes(ctx.obs, ctx.info["action_mask"])`).
5. **M2b(잔차 로짓)와는 함께 쓸 수 없다.** 레지스트리의 `residual_logits`가 `node_codec`과 충돌로 등록되어 있다(칸 공간 사전).
6. **교사 행동 변환은 근사다.** `encode`는 교사의 칸을 가장 가까운 대표 칸 노드로 옮긴다. M1과 M2c를 결합하면 복제 대상이 원래 교사 행동과 다르다.
7. **결정성 전제:** 노드 계산은 순수 함수이고 난수를 쓰지 않는다. numba 커널은 `cache=True`라 처음 호출 때 컴파일 캐시 파일을 `sim2d_gen2/learn/modules/__pycache__`에 쓴다(코어의 다른 커널과 같은 관례).
8. 같은 상태에서 노드 계산을 세 번 하는 것은 `ctx.obs`, `ctx.info`만 읽으므로 환경 상태를 바꾸지 않는다(계약서 9절 E17).

## 6. 코어·설정층에 필요한 확장 지점 (요청, 고치지 않음)

1. `sim2d_gen2/experiment/spec.py`의 `MethodSpec`에 `module_options: Mapping[str, Mapping[str, Any]] = {}`(모듈 이름 -> 생성자 인자) 필드. 학습기 `spec_adapter.DEFAULTS["method"]`에도 같은 키(경고 없이 통과). 그래야 "모든 임계값·크기는 `ExperimentSpec.method`에서 바꿀 수 있어야 한다"를 프리셋 경로에서도 지킬 수 있다. 지금 모듈은 이 키를 이미 읽는다.
2. `sim2d_gen2/learn/assembly.py`의 `build_policy(bundle, *, map_width, map_height, hidden_dim, env_aux_dim)`이 정책 팩토리에 `method.module_options[<정책 이름>]`을 키워드로 더해 넘기기(레지스트리 `factory_kwargs`보다 우선). 정책 손잡이를 spec에서 바꾸는 유일한 길이다.
3. `sim2d_gen2/learn/rollout.py`의 `Collector.collect`가 관측 모듈의 선택 훅(예: `module.stats() -> dict[str, float]`)을 롤아웃마다 읽어 `metrics.jsonl`에 `module.<이름>.<키>`로 남기기. M1은 자른 군집 비율과 폴백 비율을 낼 수 있다.
4. (작업 P) 레지스트리 `frontier_nodes` 설명 문구의 "방문 여부"를 빼기(이 구현은 이력 특징을 쓰지 않는다).
5. (작업 P) `tests/gen2/test_experiment_spec.py::test_every_plan_id_is_registered`는 학습 모듈이 모두 `planned`이기를 요구한다. 구현 작업자들이 상태를 `implemented`로 바꾸면서(B0 세 항목 포함 14개) 이 시험이 실패한다. 시험을 "`status in (planned, implemented)`이고 `implemented`면 `factory_path`가 임포트됨"으로 바꿔야 한다.

## 7. 계약에서 바꾸거나 더한 것

- 시험 파일 이름: 계약서 예시는 `test_learn_<모듈>.py`이지만 작업 지시서대로 `tests/gen2/test_m1_nodes.py`로 두었다.
- 레지스트리 경로: 작업 P가 제안한 `sim2d_gen2.learn.modules.m1:<클래스>`를 실제 파일에 맞춰 `...m1_nodes:<클래스>`로 바꾸고(작업 지시서 7b), 세 항목의 상태를 `implemented`로 바꿨다. 프리셋은 건드리지 않았다.
- "끄면 B0와 같음": M1은 정책과 코덱을 통째로 바꾸므로 세기 0 같은 내부 스위치가 없다. "끈 상태"는 세 모듈이 빠진 조립(B0)이며, 레지스트리 `requires`가 세 모듈을 함께 묶는다. 시험은 M1 항목이 등록된 레지스트리에서 B0 조립이 봉인 B0와 같은지(`assert_off_equals_b0`, 최대 차이 0)를 확인한다.
- 정책 생성자에 `critic_extra_channels`를 받아 critic 전용 경로를 넣었다(프리셋 `combo_m1_m2a_m3`이 M3와 결합하므로). M3와의 실제 결합 조립은 시험하지 않았다.

## 8. 시험과 스모크 기록 (2026-11-18)

- `python -m pytest tests/gen2/test_m1_nodes.py -q -p no:cacheprovider`: 18개 통과(단독 6.3초, `test_learn_smoke.py`와 함께 24개 통과).
- 시험 목록: 합성 창 정의, K 자르기 순서, 폴백(후보 하나, 후보 없음), 입력 채널 한정과 `ctx.env` 미접근, 창 크기 7·15·33과 팀 5대, 손잡이 해석과 코덱 일치·`encode` 왕복, 노드 섞기 등변(2구성), 시작 엔트로피와 가치 초기화, 파라미터 수, 지도 문맥·critic 경로의 시작 함수, B0 동치와 조립, 실제 환경 수집(2대, 4대: 버퍼 키, 모든 로봇 최소 1노드, 마스크 유효, 정보 등급, 버퍼 왕복 1e-5 이하, 기록된 행동의 디코드 칸 = 환경에 넘긴 칸), 디코드 칸의 환경 유효성(3결정 x 32노드), 같은 시드 결정성, 모듈 상태·체크포인트 왕복, 실제 레지스트리와 `m1_nodes` 프리셋 조립.
- CPU 스모크 학습: `m1_nodes` 프리셋에 로봇 4대, 학습 지도 2장, 롤아웃 32, `learn.total_updates=3`으로 `python -m sim2d_gen2.learn.run --spec ... --device cpu`가 3 업데이트를 마치고 `COMPLETED`, 선택 체크포인트 저장(약 16초). 로그의 파라미터 수 782,561, 무효 목표 0. 학습 성능은 보지 않았다.
- 평가 하네스: `scripts/gen2/eval_suite.py --split val_v2 --policy gen2:<best.pt> --seeds 0 --max-maps 1 --agents 4 --horizon 5 --link-profile wifi5_office`가 결과 행 1개를 냈다(5결정, 무효 목표 0, 충돌 0).

## 9. 확인하지 못한 것

- 학습 성능(D95 등)과 B0 대비 우위: 재지 않았다(이 작업 범위 밖).
- GPU에서의 동작과 처리량, 16대 전체 학습 처리량.
- 자른 군집 비율, 폴백 비율의 학습 전 구간 분포(첫 상태 하나만 봄).
- M1+M2a, M1+M2a+M3 결합 조립의 실제 환경 수집(정책 쪽 경로는 단위 시험만 함).
- `use_map_context=True` arm의 실제 환경 수집과 스모크 학습.
- 노드 표현이 B0의 행동 공간을 줄여 생기는 손실(5절 3)의 크기.
