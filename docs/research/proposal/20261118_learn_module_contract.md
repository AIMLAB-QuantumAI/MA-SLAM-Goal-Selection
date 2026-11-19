# gen2 학습기 모듈 작성 계약서 (2026-11-18, 작업 T)

- 대상: 방법 모듈을 구현하는 작업자(L1: M1, L2: M2a·M2b·M2c, L3: M3·M7a·M7b·M5m).
- 상위 계약: `docs/research/stage1_experiment_framework_plan_20261118.md` 3절(모듈 목록), 4절(공정성 F1~F12), 6절(학습기).
- 코드: `sim2d_gen2/learn/`. 이 문서의 이름과 서명은 `protocols.py`가 기준이며, 작업 T가 소유한다. L 작업자는 `protocols.py`,
  `policies.py`, `ppo.py`, `rollout.py`, `buffer.py`, `assembly.py`를 고치지 않고 쓴다. 바꿀 것이 있으면 의장에게 요청한다.
- 모듈 파일 위치: `sim2d_gen2/learn/modules/<소문자 이름>.py`(레지스트리 `sim2d_gen2/experiment/registry.py`의 경로 규칙).
  시험 위치: `tests/gen2/test_learn_<모듈>.py`.

## 1. 한눈에 보기

학습기 코어는 "아무 모듈도 켜지 않으면 봉인된 B0 학습과 같은 계산"을 한다. 이것은 시험으로 확인되어 있다
(`tests/gen2/test_learn_parity.py`: B0 래퍼와 봉인 `MARLActorCriticMasked`의 `state_dict`와 출력, gen2 GAE·PPO와 봉인
`train.compute_gae`·`train.ppo_update`의 값과 파라미터 변화가 CPU에서 **비트 단위로 같다**, 최대 차이 0). 모듈은 이 위에
한 아이디어만 더한다. 모듈을 끄면 다시 B0와 같아야 한다.

| 슬롯(spec `method.*`) | 프로토콜 | 이번 물결의 사용처 |
|---|---|---|
| `observation`(목록) | `ObservationModule` | M1 후보 노드, M2a 안내 채널, M7b 링크 상태 벡터 |
| `policy` | `PolicyModule`(nn.Module) | M1 `NodeAttentionPolicy`, M2b `ResidualLogitPolicy`(또는 B0 + 로짓 사전 훅) |
| `critic` | `CriticModule` | M3 특권 critic |
| `decoder` | `ActionCodec` | M1 노드 코덱(기본은 `cell_codec`) |
| `losses`(목록) | `LossModule` | M2c 행동 복제 보조 손실 |
| `mask_modifiers`(목록) | `MaskModifier` | M5m Voronoi 마스크 |
| `training_distribution`(목록) | `TrainingDistribution` | M7a 링크 무작위화, 메시지 드롭 |
| `coordination`, `comms` | (3물결) | 코어가 아직 연결하지 않는다. 넣으면 `NotImplementedError` |

## 2. 계획서 6.1절 서명에서 바꾸거나 더한 것과 이유

| 변경 | 이유 |
|---|---|
| `StepContext`에 `agent_active`, `step`, `episode_index`, `conditions`, `training`, `env_mask`, `meter` 추가 | 모듈이 환경 내부를 뒤지지 않고 필요한 것을 받게 한다. `training`은 특권 입력 차단, `meter`는 계획기 비용 기록(F6) |
| `ObservationModule.channel_mode`("concat" 또는 "extras")와 배열 키 규약 | 추가 채널을 정책 입력에 붙일지, 별도 사전으로 넘길지 모듈이 선언한다 |
| `PolicyModule.actor_logits(batch)` 추가 | 평가 경로는 critic을 부르지 않는다. 특권 critic 입력이 없어도 행동할 수 있어야 한다 |
| `CriticModule`(critic 슬롯) 추가 | critic 전용 입력(M3 정답 지도)을 정책 행동 경로와 구조적으로 분리한다 |
| `ActionCodec.encode` 선택 메서드 추가 | 교사(R1)의 환경 칸 행동을 정책 행동 번호로 옮긴다(M2c, M1과 함께 쓸 때) |
| `TrainingDistribution.sample(rng, episode_index, base)`의 `base` 인자 | 여러 분포 모듈을 사슬로 잇는다. 맨 앞은 코어 기본 표본기 |
| `LossModule.name`, `info_class`, 선택 훅 `on_rollout(buffer, update)` | 통계 이름 접두와 DAgger식 누적 |
| 모든 모듈의 `reset(ctx)`, `state_dict()`, `load_state_dict()` 선택 훅 | 에피소드 상태와 체크포인트·재개 |
| `EpisodeConditions`를 dataclass로 확정 | `map_id`, `link_profile`, `protocol`, `map_drop_prob`, `extra` |

## 3. 한 결정의 데이터 흐름

```
 Gen2Env 상태 (obs [A,5,H,W], info: action_mask [A,H*W], aux [A,d], agent_active ...)
   |
   |  prepare_step (상태마다 한 번만. 결과는 버퍼와 bootstrap이 함께 쓴다)
   v
 1) 코덱 마스크      codec.mask(ctx) -> bool [A, n_actions]          (cell_codec이면 action_mask 그대로)
 2) 마스크 수정기    modifier(mask, ctx) -> 부분집합만 허용
                      코어 안전장치: 원래 칸이 있던 로봇이 0칸이 되면 그 로봇만 수정 전 마스크로 되돌리고 횟수 기록
 3) 관측 모듈       module.build(ctx) -> {"<이름>.channels", "<이름>.aux", "<이름>.<기타>"}
 4) [학습만] critic  critic.build(ctx) -> {"<이름>.critic_channels", "<이름>.<기타>"}
   |
   |  BatchLayout.step_batch: obs = cat(obs5, concat 채널들), aux = cat(env aux, 모듈 aux들),
   |                          extras = 그 밖의 모듈 배열, critic_obs = critic 채널(학습만)
   v
 policy(batch) -> logits [A, n_actions] (마스크 적용), value [A]
   |  표본: Categorical과 같은 절차, 정책 전용 torch 생성기(평가는 argmax 또는 고정 온도)
   v
 actions (정책 행동 번호) --codec.decode--> 환경 평면 칸 [A] --(x=c%W, y=c//W)--> env.step
   |
   v
 버퍼에 저장: obs, mask(수정 뒤, 정책 공간), aux, 모듈 배열, critic 배열, actions(정책 공간), log_probs, values,
             rewards, done, active(봉인 train.acting_mask 규칙)
   |
 롤아웃 끝: loss.on_rollout(buffer) -> GAE(봉인 식) -> PPO(같은 BatchLayout으로 펴서 재계산, 보조 손실을 더함)
```

호출 순서(에피소드 단위):

1. `TrainingDistribution` 사슬: 코어 기본 표본기 -> 모듈1 -> 모듈2 … 결과 `EpisodeConditions`.
2. 지도별 `Gen2Env`를 꺼내 `reset(seed=에피소드 시드, options={"gen2": {링크 프로필, 규약, 드롭 확률}})`.
3. 모든 모듈의 `reset(ctx)`(관측, critic, 코덱, 손실, 수정기, 분포 순서는 `MethodBundle.all_modules()` 순).
4. 결정마다 위 그림. 롤아웃 끝마다 `on_rollout`, PPO.

## 4. 프로토콜별 의미

### 4.1 `ObservationModule`
- 속성: `name`(레지스트리 이름과 같아야 함, 다르면 조립 오류), `info_class`, `extra_channels`, `extra_aux_dim`, `channel_mode`.
- `build(ctx) -> dict[str, np.ndarray]`. 모든 키는 `"<name>."`으로 시작하고 첫 축은 로봇 수 `A`다.
  - `<name>.channels`: float [A, extra_channels, H, W]. `concat`이면 정책 `obs`의 6번째 채널부터 조립 순서로 붙는다.
  - `<name>.aux`: float [A, extra_aux_dim]. 환경 `aux` 뒤에 조립 순서로 붙는다.
  - 그 밖의 키(`extras` 모드 채널 포함)는 `batch["extras"]["<name>.<키>"]`로 정책과 손실 모듈에 간다.
- `build`는 상태마다 한 번 불린다. 같은 상태에서 다시 부르지 않는다(6절 E17). 모듈 안에서 환경을 바꾸지 않는다.
- 정책 입력 크기: `b0_masked_cnn` 정책을 쓰면 코어가 자동으로 `SpatialPolicyV2(extra_channels=합, aux_dim=env+합)`를 만든다.
  추가 채널은 **0으로 초기화한 별도 합성곱**으로 들어가므로, 같은 시드에서 시작 시점의 정책 함수가 B0와 같다(공정성:
  같은 출발점). 공유 부분의 파라미터 값도 같은 시드의 B0와 같다(`assert_policy_matches_b0`).

### 4.2 `PolicyModule`
- `forward(batch) -> (logits [B, n_actions], value [B])`, `actor_logits(batch) -> logits`. 마스크는 정책이 적용한다
  (`policies._masked`와 같은 규칙: 유효 칸이 없는 행은 0번 칸을 연다).
- 팩토리 키워드: `map_width, map_height, hidden_dim, aux_dim, extra_channels, critic_extra_channels` + 레지스트리 `factory_kwargs`.
- 새 정책은 `SpatialPolicyV2`를 상속하거나 감싸는 것을 권한다. M2b는 별도 정책 없이 `SpatialPolicyV2(logit_prior_key=...)`의
  사전 훅을 쓸 수 있다: 관측 모듈이 `extras`로 `"<name>.prior"`(float [A, n_actions])를 내고, 정책이 그 키를 마스크 전
  로짓에 더한다. 훅을 끄면(키 None) 영향이 없다(시험됨). 0 초기화 잔차가 필요하면 `actor_head` 마지막 층을 0으로 두는
  하위 클래스를 만든다.
- 용량(F6): `capacity.json`에 학습 가능 파라미터 수와 같은 크기 B0 대비 비가 기록되고 2배 넘게 다르면 로그에 경고가 남는다.

### 4.3 `CriticModule`(critic 슬롯)
- `critic_extra_channels`, `build(ctx) -> {"<name>.critic_channels": [A, k, H, W], ...}`.
- 코어는 `critic_extra_channels>0`이면 별도 critic 인코더(actor 입력 + critic 입력)를 만들고 actor 인코더는 critic 입력을
  보지 않는다. 롤아웃, PPO 재계산, bootstrap에 함께 전달되고, 평가(`evaluate.PolicyActor`)는 critic `build`를 부르지 않는다.
- `train_privileged` 정보는 **critic 슬롯에서만** 쓴다. 관측 모듈·수정기·손실이 `train_privileged`이면 공용 점검이 실패한다.
- 기본 critic 이름 `shared_value_head`는 "추가 입력 없음"을 뜻하며 조립 결과 `bundle.critic`은 `None`이다.

### 4.4 `ActionCodec`
- `n_actions(ctx)`, `mask(ctx) -> bool [A, n_actions]`, `decode(actions, ctx) -> int64 [A]`(환경 로컬 창 평면 칸
  `y * action_width + x`), 선택 `encode(cells, ctx)`.
- 디코드 결과는 환경 `action_mask`에서 유효한 칸이어야 한다(평가 하네스 `run_episode`가 검사하고 위반이면 오류).
- 버퍼와 로그 확률은 **정책 행동 공간**이다. 노드 코덱이면 같은 상태의 노드 목록을 디코드에 다시 써야 하므로 노드 배열을
  관측 모듈 배열로 버퍼에 남기고 `decode`는 `ctx`의 현재 상태만 쓴다.

### 4.5 `LossModule`
- `__call__(model, batch, step) -> (스칼라 Tensor, dict[str, float])`. 미니배치마다 PPO 손실에 더해진다.
- `batch`: 정책 입력(`obs`, `mask`, `aux`, `extras`, `critic_obs`) + `logits`(현재 모델, 마스크 적용), `new_values`,
  `actions`, `old_log_probs`, `advantages`(정규화 뒤), `returns`, `old_values`, `index`([T*N] 위치), `update`.
- 교사 행동은 관측 모듈 배열(예: `"m2c_teacher.action"`)로 버퍼에 남겨 `batch["extras"]`에서 읽는다.
- 손실 모듈은 학습 가능한 파라미터를 갖지 않는다(최적화기는 정책 파라미터만 안다). 감쇠 일정은 `step`으로 계산한다.
- 통계는 `metrics.jsonl`에 `loss.<name>.<키>`로 남는다.

### 4.6 `MaskModifier`
- `__call__(mask, ctx) -> bool 같은 형상`. 칸을 **지우기만** 한다(더하면 오류). 로봇이 0칸이 되면 코어가 그 로봇만
  되돌리고 `mask_reverts`, `mask_reverts.<name>`을 센다(`metrics.jsonl`).

### 4.7 `TrainingDistribution`와 `EpisodeConditions`
- `sample(rng, episode_index, base) -> EpisodeConditions`. `base`는 앞 단계 결과다. 지도는 `course.train_set`의 학습 지도
  중에서만 고를 수 있다(다른 지도면 오류). `rng`는 에피소드마다 학습 시드와 번호에서 파생된다(정책·PPO 난수와 분리).
- `link_profile`은 이름이나 구체적 `LinkProfile`로 준다. 함수(`f(rng)`)도 환경은 받지만 **재개 상태에 저장할 수 없다**.
  M7a는 `link_profiles.randomize(profile, rng, spread)`로 `LinkProfile`을 만들어 넣는다.
- `map_drop_prob`는 수신 측 지도 메시지 드롭(이번에 `Gen2Env`에 추가, 기본 0이면 난수도 쓰지 않음).
- 코어 기본 표본기는 `link.train_profiles`, `link.train_protocols`에서 균등 표본, 인코딩 `link.train_encoding`, 드롭 0.
  `link.train_randomize_spread`, `link.train_map_drop_prob`는 모듈이 읽는다(코어는 무시하고 경고만 남김).

## 5. 조립과 등록

- `assemble(method_spec, registry=None)`: 레지스트리에서 슬롯, 팩토리 경로, 정보 등급, `requires`, `conflicts`를 읽는다.
  팩토리는 `factory(**factory_kwargs)`로 부르고, 인자 이름에 `context`가 있으면 학습기 설정 사전
  (`{"method", "link", "team", "train", "eval", "learn", "course"}`)을 넘긴다.
- 정보 등급: 레지스트리에 선언한 등급과 객체의 `info_class`가 다르면 조립 오류("표지 불일치"). 결과표의 F5 표기는
  `bundle.info_class`(교사가 있으면 `heuristic_guided` 포함)에서 온다.
- 레지스트리 파일(`experiment/registry.py`)은 작업 P 소유다. 구현이 끝나면 P(또는 의장)에게 `status="implemented"`와
  `factory_path` 확정을 요청한다. 시험에서는 `testing.FakeRegistry`로 주입한다.

## 6. 공용 시험 도구(`sim2d_gen2.learn.testing`)

| 점검 | 함수 | 쓰는 법 |
|---|---|---|
| (1) 끄면 B0와 같음 | `assert_off_equals_b0(method_off, registry=...)` | 모듈의 "끈" 설정(예: 채널 0, 세기 0)으로 조립해 B0와 파라미터·출력 비교. 정책을 넓힌 경우 `assert_policy_matches_b0(policy, seed, extra_channels=k)` |
| (2) 켠 상태의 결정성 | `assert_deterministic(run)` | `run()`이 같은 시드로 수집한 배열 사전을 돌려주게 하고 두 번 비교 |
| (3) 마스크 유효성 | `assert_mask_valid(modifier, ctx, mask)` | 부분집합, 칸이 있던 로봇은 최소 한 칸 |
| (4) 정보 등급 표지 | `assert_info_class_honest(bundle, arrays)` | 특권 정보가 critic 슬롯에만 있고 행동 배치에 critic 입력이 없음 |
| (5) 상태 왕복 | `assert_state_roundtrip(module)` | `state_dict` -> `torch.save`(weights_only 읽기) -> 복원 -> 같음 |
| (6) 버퍼 왕복 | `assert_buffer_roundtrip(policy, layout, buffer)` | 수집한 버퍼를 PPO와 같은 방식으로 펴서 재계산한 로그 확률·가치가 수집 때와 같음 |

보조: `small_spec(**덮어쓰기)`(로봇 3대, 학습 지도 2장, 롤아웃 4결정, 2업데이트, CPU), `make_collector(spec, registry=,
method=)`, 더미 모듈 `NoOpObservation`, `ShrinkMask`. 시험은 CPU만, 한 시험 60초 이내.

## 7. 최소 예제: 관측 모듈 하나

```python
# sim2d_gen2/learn/modules/example.py
import numpy as np
from sim2d_gen2.learn.protocols import ObservationModule

class FrontierDensity(ObservationModule):
    """로컬 창의 미지 칸 비율을 채널 하나로(예시, 계획서 모듈 아님)."""
    info_class = "self"
    extra_channels = 1
    channel_mode = "concat"

    def __init__(self, name="frontier_density", context=None):
        self.name = name

    def build(self, ctx):
        unknown = (ctx.obs[:, 0:1] == 0).astype(np.float32)      # 채널 의미는 env.py의 관측 정의를 확인할 것
        return {f"{self.name}.channels": unknown}
```

```python
# tests/gen2/test_learn_example.py
from sim2d_gen2.learn.testing import (FakeEntry, FakeRegistry, make_collector, assert_buffer_roundtrip,
                                      assert_policy_matches_b0, assert_info_class_honest)
from sim2d_gen2.learn.modules.example import FrontierDensity

def test_example_module():
    reg = FakeRegistry([FakeEntry("frontier_density", "observation", FrontierDensity)])
    col, policy, bundle, layout, cfg, factory = make_collector(registry=reg, method={"observation": ["frontier_density"]})
    buf, *_ = col.collect()
    assert "frontier_density.channels" in buf.keys()
    assert_policy_matches_b0(policy, seed=7, extra_channels=1)   # make_collector는 seed 7로 정책을 만든다
    assert_info_class_honest(bundle, col.pending)
    assert_buffer_roundtrip(policy, layout, buf)
    factory.close()
```

## 8. 학습기 사용(노트북 11의 시작 셀이 부르는 것)

- spec: 계획서 2절 사전(P의 `ExperimentSpec.to_json()`). 학습기 전용 손잡이는 선택 구획 `learn`(기본값 `spec_adapter.LEARN_DEFAULTS`):
  `max_episode_steps`(기본 `eval.horizon`), `budget_unit`(`env_decisions` 기본, 또는 `robot_decisions`),
  `select_max_maps`, `select_seeds`, `select_horizon`, `checkpoint_every`, `log_every`, `reward_preset`, `env_cache_size`,
  `comm_range_m`·`sensor_range_m`·`travel_distance_m`(eval_suite의 공식 생산 값과 같음), `torch_threads`, `total_updates`(스모크 전용).
- 업데이트 수 = 올림(`total_decisions x budget_factor / (rollout_steps x [로봇 수])`). 같은 `total_decisions`이면 모든 arm이
  같은 환경 상호작용 수를 쓴다(F2).
- 실행: `python -m sim2d_gen2.learn.run --spec spec.json --seed 7 [--out-root DIR] [--device cpu|cuda]`.
  재개: `--run-name <이름> --resume`(같은 spec이어야 함, 해시 확인). 출력 구조와 잠금 규칙은 `trainer.py` 머리말.
- 선택: `train.selection_rule`을 `course.select_set` 한 곳에서만 적용한다. `best.pt`(규칙에 따른 최고), `last.pt`(항상).
- 평가: `scripts/gen2/eval_suite.py --policy gen2:<체크포인트>` 또는 `evaluate.evaluate_policy(checkpoint=...)`.
  보류 집합은 `FROZEN` 기록(`--unlock-record`) 없이 열리지 않는다.
- 처리량: `python -m sim2d_gen2.learn.bench --spec spec.json --decisions 20 [--with-update]`.

## 9. 금지 사항과 흔한 함정

1. **관측을 다시 부르지 않는다(E17).** 원본 환경은 관측·info 조회가 전송 시계를 움직였다. `Gen2Env`는 고쳤지만, 모듈이
   `env`의 조회 함수나 `_share`를 같은 상태에서 또 부르면 내부 카운터·캐시가 달라질 수 있다. 필요한 것은 `ctx.obs`,
   `ctx.info`, `ctx.mask`에서 읽고, 계산 결과는 모듈 배열로 남긴다. `build`가 상태마다 한 번이라는 가정에 기대도 된다.
2. 환경을 바꾸지 않는다(`env.step`, `env.reset`, 속성 대입 금지). 재개는 같은 시드로 reset한 뒤 행동을 다시 실행해
   상태를 만들고 관측 해시로 확인한다. 모듈이 환경을 바꾸면 재개 확인이 실패한다.
3. 난수는 `ctx.rng`(모듈 전용)만 쓴다. 전역 `np.random`, 전역 `torch` 난수, 파이썬 `random`을 쓰면 재현성과 재개가 깨진다.
4. 특권 정보(정답 지도 `env.gt_map` 등)는 critic 슬롯에서만, `ctx.training`이 참일 때만 읽는다.
5. 모듈 상태(`state_dict`)에는 텐서, numpy 배열, 사전, 목록, 튜플, 기본 자료형만 넣는다(`torch.load(weights_only=True)`).
6. 배열 키는 `"<등록 이름>."`으로 시작한다. 첫 축은 로봇 수다. 같은 롤아웃 안에서 키 집합이 바뀌면 버퍼가 거부한다.
7. 칸 좌표 규약: 로컬 창 평면 번호 `c = y * action_width + x`(봉인 `train.flat_to_xy`).
8. `policies.py`(B0 래퍼, `SpatialPolicyV2`)를 고치지 않는다. 확장이 필요하면 상속하고 동치 시험을 같이 낸다.
9. 비학습 계획기(R1 등)를 부르는 모듈은 `ctx.meter.planner(이름, 초)`로 비용을 남긴다(F6 용량표).
10. 학습 중 규칙 A·B(`coordination`)와 정보 구조 I2는 코어가 지원하지 않는다(3물결).
11. GPU는 학습 실행에서만(사용자가 노트북으로 시작). 시험은 `train.device="cpu"`(`small_spec` 기본).

## 10. 확인하지 못한 것, 열린 항목

- (I1에서 해결, 11.5절) ~~`train.stages`의 `bc_pretrain`(M2c의 복제 단계 E1)은 코어에 단계 훅이 없다.~~ 아래는 옛 기록이다. L2가
  `LossModule`만으로 E1을 표현할 수 없다면(예: PPO 손실을 끄는 단계) 의장에게 코어 확장을 요청한다.
- 레지스트리의 B0 세 항목(`b0_masked_cnn`, `shared_value_head`, `cell_codec`)은 `sim2d_gen2/learn/modules/b0.py`로 해석되지만
  P의 레지스트리 상태 표기는 아직 `planned`다(조립은 상태와 무관하게 동작한다).
- 실제 학습 처리량(16대, GPU)은 재지 않았다. CPU 1~2스레드 스모크 값은 예산 근거로 쓰지 않는다.

## 11. I1 통합 보완(2026-11-18, 추가형)

이 절은 작업 I1이 코어·설정층에 더한 확장 지점이다. 기본 동작과 기존 프리셋의 `spec_sha256`은 바뀌지 않는다(빈 기본값은
해시에서 빠진다). 근거 시험은 `tests/gen2/test_i1_integration.py`, 결합 스모크 표는 `docs/research/proposal/20261118_integration_notes.md`.

### 11.1 모듈 옵션 `method.module_options`

- 형식: `{모듈 이름: {생성자 인자: 값}}`. 노트북: `spec.with_(**{"method.module_options.frontier_nodes.max_nodes": 16})`
  (이 하위 트리만 없는 키를 새로 만들 수 있다). 옛 이름 `method.module_args`는 읽기용 별칭이며 `module_options`가 우선한다
  (같은 키에 다른 값이면 경고).
- 조립(`assembly.assemble`, `build_policy`)이 그 모듈 팩토리에 키워드로 넘긴다. 우선순위: `module_options` > 레지스트리
  `factory_kwargs` > 생성자 기본값. 정책도 같다(`module_options.<정책 이름>`). 학습기가 정하는 인자(`map_width`, `map_height`,
  `hidden_dim`, `aux_dim`, `extra_channels`, `critic_extra_channels`, `extra_aux_dim`, `context`, `name`)는 옵션으로 바꿀 수 없다.
- 오류: 등록되지 않은 모듈 이름, 팩토리 서명에 없는 인자 이름은 `AssemblyError`(허용 인자 목록과 가까운 후보). 설정층
  `validate()`는 R8(등록되지 않은 이름은 오류, 켜지 않은 모듈의 옵션은 경고)로 알린다. `bc_runner`는 모듈이 아닌 실행기 키다
  (`bc_aux`가 있을 때만 쓰임). `frontier_nodes`의 옵션은 `node_codec`도 함께 읽는다(노드 정의 공유).
- 모듈 작성자: 생성자 인자를 키워드로 받으면 된다. `context["method"]["module_options"][이름]`을 직접 읽어도 되지만(M1 방식),
  같은 값이 키워드로도 들어오므로 둘이 다르면 생성자 인자를 따른다.

### 11.2 보조 벡터 0 초기화(`extra_aux_dim`)

- `SpatialPolicyV2(aux_dim=<환경 몫>, extra_aux_dim=<모듈 몫>)`. 환경 `aux`는 원래 `aux_embed`(봉인 B0와 같은 층)로, 관측 모듈의
  보조 벡터는 **0으로 초기화한** `nn.Linear(extra_aux_dim, hidden_dim, bias=False)`(`extra_aux_embed`)로 들어가 특징에 더해진다.
  이 층은 다른 모든 층 뒤에 만들어 공유 파라미터의 난수 흐름을 보존한다. 그래서 M7b를 켠 직후 같은 시드의 시작 함수(로짓·가치)가
  B0와 같다(`assert_policy_matches_b0`가 모듈 몫에 0이 아닌 난수를 넣고 확인).
- `batch["aux"]` 규약은 그대로다: `[env aux | 모듈 aux(조립 순서)]`. 정책이 앞 `aux_dim`과 뒤 `extra_aux_dim`으로 나눈다.
- `build_policy`: `b0_masked_cnn`은 위 규칙. 다른 정책 팩토리는 서명에 `extra_aux_dim`이 있으면 같은 규칙(`NodeAttentionPolicy`,
  `ResidualLogitPolicy`에 추가함), 없으면 예전처럼 `aux_dim=환경+모듈`을 받는다.
- 바뀐 관측값: 예전에는 M7b가 `aux_embed`의 입력 폭을 넓혀 시작 함수가 B0와 달랐다. 이번 변경 전 M7b 체크포인트는 구조가 달라
  새 코드로 읽을 수 없다. 프로젝트 기본 출력 위치(`model/`)에는 gen2 실행이 없었다(2026-11-19 확인). 다른 출력 뿌리(`MA_SLAM_GEN2_OUT_ROOT`)의 산출물은 확인하지 못함.

### 11.3 모듈 통계 `stats()`와 `on_episode_end`

- 선택 메서드 `stats() -> dict[str, float]`: 학습기가 **업데이트마다 PPO 갱신 뒤 한 번** 모든 모듈(관측, critic, 코덱, 손실,
  마스크 수정기, 학습 분포)과 정책에서 읽어 `metrics.jsonl`의 train 행에 `module.<이름>.<키>`로 넣는다(`rollout.collect_module_stats`).
  `bc_runner`의 E2 행도 같다.
- 계수기 규약은 모듈이 정하고 설명에 적는다. **창 규약**(읽으면 0으로): M1 `frontier_nodes`(`robot_states`, `clip_robot_frac`,
  `dropped_cluster_frac`, `fallback_frac`), M7a `link_randomizer`(`episodes`, `profile.<이름>`, `protocol.<이름>`),
  `message_dropout`(`episodes`, `mean_drop_prob`, `episodes_ended`, `map_drops`), M2c `bc_aux`(`bc_loss`, `teacher_agree`,
  `minibatches`, `weight`, `rollout_agree`, `teacher_seconds` 등). **누적 규약**: M5m `voronoi_mask`(`calls`, `robot_decisions`,
  `fallbacks`, `fallback_rate`, `overlap_cells`, 체크포인트 상태에 들어 있음). 창 규약 모듈은 체크포인트 직전에 이미 읽혀 0이므로
  계수기를 상태에 넣지 않는다.
- 선택 훅 `on_episode_end(info, conditions)`: 학습 롤아웃에서 에피소드가 끝난 직후 끝난 상태의 `info`로 한 번(예: M7a가
  `info["gen2"]["map_drops"]`를 센다). 환경을 바꾸지 않는다.
- 평가(선택 평가 포함)는 **조립의 깊은 사본**으로 한다(`evaluate.isolated_bundle`). 학습 롤아웃의 모듈 상태와 통계 계수기는
  평가의 영향을 받지 않는다. 이전에는 같은 객체를 써서, 학습 중 선택 평가 뒤 학습이 이어지면 M7b가 "transport message ledger shrank"로
  멈췄다(4대 3업데이트 스모크에서 확인, 3대 2업데이트에서는 평가가 마지막이라 드러나지 않았음).

### 11.4 행동 번호 -> 칸 사상 `action_cells`

- `StepContext.action_cells`: int64 `[A, n_actions]`, 정책 행동 k가 가리키는 로컬 창 평면 칸, 없는 행동은 -1. 코어
  `prepare_step`이 코덱 마스크 직후, 마스크 수정기를 부르기 전에 `codec.action_cells(ctx)`로 채운다(수정기가 없으면 계산하지
  않음). 모양·범위가 틀리면 오류.
- `ActionCodec.action_cells(ctx)`(선택, 기본 None): `CellCodec`은 항등, `NodeCodec`은 노드 대표 칸(`decode`와 같은 목록).
- 마스크 수정기는 `ctx.action_cells`로 정책 행동을 칸으로 옮겨 판정한다. `VoronoiMask`(M5m)는 행동 수가 창 칸 수와 다르면 이
  사상을 쓴다. 그래서 M1 + M5m이 동작한다(노드 대표 칸이 같은 성분 로봇 사이에서 서로소, `euclidean`이거나 믿음이 같을 때).

### 11.5 단계 실행(M2c E1 -> E2)과 `train.init_checkpoint`

- `train.init_checkpoint`(설정층 `TrainSpec` 필드, 기본 None): 새로 시작할 때 그 gen2 체크포인트의 정책 `state_dict`를 불러 시작한다.
  정책 클래스와 `policy.config()`가 같아야 한다. 학습기·재개·잠금·선택 규칙은 그대로. 출처(경로, SHA-256, 종류)는 `train.log`,
  `metrics.jsonl`의 `mode="init"` 행, `status.json`, 체크포인트 `init` 항목에 남는다.
- 실행기 `python -m sim2d_gen2.learn.run`(`run.run_stages`)이 `train.stages`를 읽는다: `["ppo"]`는 코어 그대로, `["bc_pretrain"]`은
  `bc_runner`로 E1만, `["bc_pretrain", "ppo"]`는 E1(`<이름>_e1`) 뒤 원래 spec에 `stages=["ppo"]`, `init_checkpoint=<E1 절대 경로>`를
  넣은 파생 spec으로 코어 E2. 원래 arm 해시(`arm_spec_sha256`)와 E1 실행 이름·체크포인트는 `status.json`의 `stages`와 체크포인트의
  `stages` 항목에 남는다. 재개는 E2 실행 이름으로(`--resume --run-name <E2 이름>`, 저장된 파생 spec 사용). E1은 재개하지 않는다.
- `bc_runner` 안의 PPO 반복(재개 미지원)은 호환을 위해 남겼고 새 실험은 코어 경로를 권장한다. `spec_adapter.adapt`는 여전히
  `["ppo"]`만 받는다(코어 학습기 한 단계).

### 11.6 결과 행 메타데이터와 정보 등급 규칙

- 모든 결과 행(학습 체크포인트, 비학습 기준선, 옛 체크포인트)에 `eval_suite.ROW_META_KEYS`: `method_name`, `spec_sha256`(설정층
  해시, 단계 실행이면 원래 arm 해시, 기준선 None), `info_class`, `needs_teacher_at_inference`, `decoder`, `params`(학습 가능 파라미터 수,
  기준선 0, 옛 체크포인트 None), `per_decision_inference_ms`(그 에피소드의 정책 호출 평균), `training_seed`. `ROW_KEYS`는 그대로다.
- 규칙: `info_class`는 조립의 등급 합(레지스트리 선언, 교사가 있으면 `heuristic_guided` 포함). `needs_teacher_at_inference`는 **평가 때
  불리는** 모듈(관측, 코덱, 수정기)과 정책의 메타데이터 `needs_teacher_at_inference`에서 계산한다(손실·학습 분포·critic은 평가에서
  쓰지 않으므로 제외). 현재 값: M2a 참, M2b 참, M2c 거짓(손실만), 그 밖 거짓. 기준선 R0~R3과 R1은 거짓(자기 자신이 계획기).
- 노트북 13: 정보 등급(`info_class`)과 실행 시 교사 필요 여부(`needs_teacher_at_inference`)를 따로 표시한다.

### 11.7 legacy 규약, 평가 전용 목록, 배치

- 규약 설정: 프로필이 legacy(`levels.LEGACY_PROFILES`: `legacy_equivalent`, `rate1e4`, `loss30`)이면 ACK 시간 초과 10초
  (`levels.protocol_overrides`). 학습 기본 표본기, M7a `LinkRandomizer`, `EnvFactory.default_protocol`, 평가기 `evaluate_policy`,
  하네스 `eval_suite.make_protocol`(프로필 인자) 모두 같은 규칙. 프로필을 주지 않은 호출은 예전과 같다(2초).
- `link.eval_only_profiles`, `link.eval_only_protocols`(기본 빈 목록 = 선언 안 함): 선언하면 M7a가 그 목록으로 누수 점검을 하고
  공정성 L6이 학습 목록과의 겹침(오류), 어느 목록에도 없는 평가 조건(경고)을 알린다. 비어 있으면 M7a는 계획서 5.3절 기본 배정을 쓴다.
  2x2 칸 분류(`levels.classify_condition`)는 학습 목록에서만 도출하며 이 목록을 쓰지 않는다(`levels.py`는 F1 소유였다).
- 배치: 학습·선택 평가는 spec `team.spawn_mode`. 하네스는 `--spawn-mode`(모든 정책에 같은 배치), 없으면 gen2 체크포인트의 학습 spec,
  그 밖은 `random`. 한 실행에서 정책마다 배치가 다르면 오류(짝 비교 F3). 행 `env.spawn_mode`에 남는다. 하네스는 학습 팀 크기와
  `--agents`가 다르면 경고하고 `policy_meta.trained_n_robots`를 남긴다.

### 11.8 전송 계층·환경 읽기 접근자(F1 뒤 추가, 상태 불변)

`RealisticTransport.queued_bytes(node)`, `message_count()`, `message_keys(start)`, `message_state(key)`,
`message_outcomes(origin) -> (acked, exhausted, pending)`, `Gen2Env.last_map_rx_s`(수신 측 마지막 새 지도 칸 반영 시각, 사본),
`Gen2Env.wire_state`, `Gen2Env.transport`. M7b는 이 접근자를 쓰고, 접근자가 없는 환경(시험용 가짜 환경)에서는 예전 비공개 경로를 쓴다.
M7b `info_age`는 이제 환경이 기록한 수신 마이크로스텝 시각 기준이다(예전: 결정 시점에 믿음 칸 수 증가를 보고 그 결정의 시각).


## 12. F2 감사 대응(2026-11-19, 추가형, 상세: `20261119_f2_fixes_notes.md`)

- **예산(8절 업데이트 수 규칙 갱신):** 업데이트 수는 `experiment.budget.effective_decisions`(F2 검증기와 공유)의 `ppo_updates`다.
  기본 `train.budget_accounting="total_including_bc"`에서 M2c BC 단계 결정 수(`dagger_iterations x decisions_per_iteration`)를 총
  예산에서 뺀 몫으로 PPO를 돈다. F2는 올림 뒤 실제 총 결정 수를 arm 사이에서 비교한다(같은 `total_decisions`여도 롤아웃 길이가
  다르면 오류). 학습기 키 `learn.prior_stage_decisions`는 단계 실행기가 E2 파생 spec에 채운다.
- **실행 manifest:** `experiment.manifest.run_manifest`(지도 스위트 내용, 해석된 링크 조건, 소스 해시). 학습 시작 때 저장, 재개와
  체크포인트 평가 때 대조, 다르면 거부(`--allow-manifest-mismatch`, eval_suite 경로는 `MA_SLAM_GEN2_ALLOW_MANIFEST_MISMATCH=1`).
- **평가 공급기:** `evaluate_policy(factory=...)`는 `check_eval_factory`로 집합·목적·스위트·동결 기록을 검사한다. 동결 검사는 공급기
  유무와 무관하다.
- **결과 행(학습 정책):** `trainable_params`(= `params`), `actor_params`, `params_scope`, `train_budget`, `run_manifest_sha256`.
- **2x2 분류:** spec 전체를 넘기면 모듈 옵션을 반영한 실제 학습 분포로 분류한다(`levels.training_distribution_of`). 11.7절의 "학습
  목록에서만 도출" 설명은 링크 구획만 넘기는 호출에 해당한다.
- **조립:** M1 + M2c(`bc_aux` + `node_codec`)는 학습 전에 거부한다(레지스트리 선언).
- **조건 난수:** 학습 분포 모듈은 이름별 독립 하위 스트림(`rollout.condition_rngs`). 새 분포 모듈도 자동으로 독립 스트림을 받는다.
