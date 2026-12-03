# TASK-178 보류 분할 평가기 구현과 수용 시험

**PASS. 사전등록서 §8.2가 요구한 다섯 수용 시험이 전부 통과했고, 관문 2는 충족됐다.** 공식 재현 시험은 `B0`와 `A1`의 결정 수, 탐색률, 보상, 거부된 이동을 세 시드 전부와 3시드 평균까지 비트 단위로 같은 값으로 재현했다(예: `B0` 평균 결정 562.3333333333334, 탐색률 0.8908664136657678, 보상 -340.87609698644275, 거부된 이동 11816.333333333334). 다만 짝 동일성 시험은 **학습 시드가 아직 1개(seed 7)뿐이어서 조건 7개와 사용 가능한 producer 2개(8관측/짝)까지만 확인**했다. 학습 시드 3개에 걸친 확인은 관문 1이 끝난 뒤에만 가능하다(§5.3의 한계 항목에 적었다).

**보류 분할은 열지 않았다.** 시험 1, 3, 4, 5는 validation 지도에서만 수행했고, 시험 2는 보류 record를 선택하고 사전검사만 했을 뿐 에피소드를 실행하지 않았다. 보류 역할은 평가기 안에서 사전등록서 §8.4의 동결 `protocol.json` 없이는 실행 자체가 차단된다.

실제 저장소는 `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`이다. Orca 작업트리에 이 프로젝트가 없어 조정자 승인에 따라 실제 저장소에서 작업했다. 기존 미커밋 변경(`train.py`, 노트북 4종, `docs/research/log/` 신규 보고서 등 32건)은 전부 보존했다. `git add`/`commit`/`push`는 실행하지 않았다.

## 1. 구현한 파일과 설계

### 1.1 새로 추가한 것만

| 경로 | SHA-256 | 역할 |
|---|---|---|
| `scripts/task178_heldout_eval.py` | `42e6956094a3e7005b43b7c9be95e78a4d0297c6fa4f6062ae3dd1d3223c9dd2` | 보류 분할 평가기(조건 7개, 역할 4개, 선택 전용 모드, 보류 잠금) |
| `scripts/task178_acceptance.py` | `384f77ab7d3f3573bd586aade5346dd46c3c00a057b1bb1785e95e871840bc98` | 수용 시험 5개 구동기, 증거 폴더 생성 |
| 본 보고서 | 해당 없음 | 통과 기록 |
| `results/active_exploration/posttraining/TASK178_acceptance_20261110T145500/` | 해당 없음 | 증거 일체 |

사전등록서 SHA-256은 `71994e9b7fa2842bc5cf4d9a98004602f654e1796a51a811b66ad5706d756533`이고, 평가기와 증거의 `identity.json`, `acceptance.json`에 모두 기록했다.

**수정하지 않은 동결 운영 파일**: `scripts/task154_posttraining.py`, `sim2d/external_maps.py`, `sim2d/research_environments.py`, `train.py`, `env.py`, `model.py`, `sim2d/coordination.py`, `sim2d/scale_suite.py`, `scripts/posttraining_frontier.py`, 노트북, 기존 `runs/`와 `results/`. 전부 읽기 전용으로만 썼다. `archive/scripts/sync_all.py`는 실행하지 않았다.

### 1.2 동결 경로를 읽기 전용으로 재사용한 방법

차단 지점은 두 개였다. `scripts/task154_posttraining.py`는 `split != 'validation'`을 `require_supported`와 `execute`의 인자 검사에서 거부하고, `sim2d/external_maps.read_map_plan`은 `train`과 `validation` 두 side만 만들며 다른 분할의 지도를 split leakage로 거부한다. 둘 다 감사된 동결 경로이므로 고치지 않고, 아래 네 가지로 우회했다.

**(a) 공식 인자 dict를 그대로 빌려 온다.** TASK-174 §2.1과 동일하다. `train.make_env(cfg, evaluation=True)`로 공식 `EpisodeMapEnv`를 만든 뒤 그 객체의 `_kwargs`를 그대로 복사한다. 이 dict에는 이미 `delivery_mode='transport'`와 해결된 `TransportConfig`가 들어 있어(`train.py:493-494`), TASK-163 §8이 지적한 노트북 08의 instant 우회가 구조적으로 발생할 수 없다. 생성자 인자를 손으로 다시 쓰는 코드는 한 줄도 없다. 빌려온 dict가 `delivery_mode='transport'`와 `transport_config`를 잃었으면 즉시 실패한다.

**(b) `EpisodeMapEnv`를 두 곳만 바꿔 상속한다.** `HeldoutEpisodeMapEnv`는 `_construct`에서 `make_variant_env` 대신 `CoordinatedEnv`를 만들고, 그 앞의 `map_environment_kwargs` 호출과 지도 선택, 스폰 시드 스트림은 상속받은 코드 그대로다. 따라서 미터에서 셀로의 변환(`sim2d/research_environments.py:53-75`)이 공식 경로와 **같은 코드**로 적용된다.

**(c) 역할별 record를 plan에 주입한다.** `read_map_plan`이 보류 side를 만들 수 없으므로, `_plan`을 property로 두어 부모의 `self._records = self._plan[split]`가 선언된 보류 역할을 찾게 했다. manifest 파일을 새로 쓰지도 않고, 다른 분할의 지도가 plan에 들어가지도 않는다. record 자체는 `sim2d/scale_suite.py`의 `heldout_records(root, agents, track, role)`가 고른다.

**(d) §4.3 선택 규약을 부모 코드로 돌린다.** `EpisodeMapEnv.reset`의 결정적 분기(지도 색인 `seed % len(records)`, 스폰 시드는 `default_rng(seed)`의 첫 추출)는 사전등록서 §4.3의 규약과 글자 그대로 같지만 `_split == 'validation'` 조건에 묶여 있다. 그대로 두면 보류 역할에서 무작위 색인을 뽑고 스폰 스트림까지 한 칸 밀린다. 그래서 `super().reset()` 호출 구간에서만 역할 이름을 교체하고, `_log`에서 선언된 실제 역할로 되돌린다. 선택 산술 자체는 상속 코드이며, 그 등가성은 시험 1과 시험 3이 실측으로 증명한다(시드 20000의 스폰 시드 1635134918이 TASK-174가 기록한 공식 값과 같다).

추가로, `read_map_plan`이 보류 side를 만들지 못해 `build_map_plan`의 record별 적격성 검사가 건너뛰어지는 문제를 조용히 넘기지 않고 `preflight_records`로 같은 검사를 다시 한다. 선언 SHA-256과 파일 일치, manifest의 `spawn_clearance_cells=1`에서 스폰 가능 칸이 로봇 수 이상, 선택된 성분 안에서 목표 coverage 도달 가능 여부를 확인하고 결과를 `identity.json`의 `record_preflight`에 남긴다.

### 1.3 보류 분할 잠금

`require_heldout_unlock`은 역할이 `validation`이 아닐 때 다음을 모두 요구한다. 사전등록서 §8.4의 `protocol.json` 경로가 주어질 것, 그 안의 `preregistration_sha256`이 현재 사전등록서 해시와 같을 것, `gates`의 `gate_1_training`, `gate_2_evaluator`, `gate_3_precalibration`이 모두 `PASS`일 것, `heldout_unlocked`가 `true`일 것. 하나라도 어긋나면 `RuntimeError: BLOCKED`로 끝난다. `--select-only`는 에피소드를 전혀 실행하지 않으므로 이 잠금을 거치지 않고 record 선택과 사전검사만 한다.

## 2. 7개 조건을 표현한 방법

조건마다 (a) 어느 producer의 체크포인트를 쓸지, (b) 행동 읽기 방식, (c) 조율 설정을 인자로 받는다. (a)는 요구 `exploration_mechanism`으로 선언하고, producer의 검증된 `training_config`와 일치하지 않으면 실행을 거부한다(실측: `B0` 조건에 `ensemble_ucb` producer를 주면 `ValueError: condition requires an exploration_mechanism='none' producer; this one is 'ensemble_ucb'`).

| 식별자 | 요구 `exploration_mechanism` | 행동 읽기 | 조율 | 역할 |
|---|---|---|---|---|
| `B0` | `none` | greedy argmax | 규칙 없음, `legacy_motion=True` | 1차 비교 기준 |
| `P` | `ensemble_ucb` | greedy argmax | 규칙 A와 B | 제안 구성, 1차 |
| `A1` | `ensemble_ucb` | greedy argmax | 규칙 없음, `legacy_motion=True` | 2차: 학습 시점 기구 단독 |
| `A2` | `none` | greedy argmax | 규칙 A와 B | 2차: 규칙 단독, 강화 기준선 1 |
| `A3` | `none` | 온도 1 softmax 샘플링 | 규칙 A와 B | 2차: 강화 기준선 2 |
| `A4` | `ensemble_ucb` | 온도 1 softmax 샘플링 | 규칙 A와 B | 2차: 읽기 방식 대칭성 |
| `R1` | 비학습 `local_frontier` | 해당 없음 | 규칙 없음, `legacy_motion=True` | 참조, 검정 대상 아님 |

규칙 설정은 `CoordinationConfig(goal_yield=True, passage_priority=True, yield_radius=5.0)`이고 나머지는 기본값이다. 증거 `conditions_contract.json`에 실현값을 기록했다. `lookahead=3`, `corridor_horizon=15`, `max_reselect=2`, `safety_distance=0`, `tiebreak_only=False`, `goal_oracle=False`로 사전등록서 §3과 일치한다.

- **규칙 A의 재선택**은 모든 조건에서 같은 학습 정책의 greedy argmax를 제한된 마스크 위에서 다시 호출한다(TASK-174 §2.3). 정보 이득 휴리스틱으로 되돌아가지 않는다. 샘플링 조건(`A3`, `A4`)에서도 재선택은 greedy다. 사전등록서 §3이 재선택을 greedy argmax로 고정했기 때문이며, 부수 효과로 재선택이 샘플링 난수 스트림을 소비하지 않아 읽기 난수가 결정적으로 유지된다.
- **금지 조합 거부**: 규칙을 모두 끄면서 조율 이동 루프만 켜는 설정(`legacy_motion=False` + 두 규칙 off)은 `coordination_config`가 거부한다. 실측 `ValueError: preregistration section 3 forbids both rules off with the coordinated motion loop (legacy_motion=False)`. 같은 성격의 `tiebreak_only=True` 대조군도 같은 이유로 거부된다. 근거는 TASK-174 §4(6에피소드 중 3개 검열, 결정당 간섭 3배)다.
- **샘플링 난수**: 에피소드 시작 전에 `torch.manual_seed(선택 시드)`로 고정하고 짝당 1회만 뽑는다. `identity.json`의 `runtime_probe.sampling_seed`에 기록한다. 실측 확인으로 `A3`를 같은 시드로 두 번 돌려 결정 6회 구간의 탐색률 0.2989와 보상 40.249가 완전히 같았고, 같은 체크포인트와 같은 조율에서 greedy인 `A2`(0.3604, 56.046)와는 달랐다. 샘플링이 실제로 샘플링이고 또한 재현 가능하다는 뜻이다.
- **7개 조건 실행 증거**: `conditions_smoke/`에 조건 7개 각각을 validation 시드 20000, `--max-steps 6`으로 실행한 기록이 있다(`A3`는 반복 2회). 전부 `status=COMPLETE`다.

매 에피소드 `identity.json`의 `runtime_probe`에 실현된 `lidar_radius`, `max_travel_per_decision`, `comm_range_cells`, `delivery_mode`, 지도 ID와 SHA-256, 스폰 시드, 선택 시드, 샘플링 시드, 해상도, 로봇 수를 남긴다. `results.jsonl`에는 에피소드별로 `d95`(§2.2의 1차 지표)와 `censored`(§4.4의 검열 표시)를 함께 기록한다. 검열 시 `d95`는 실행 지평값이며, 확증 패스에서는 `--max-steps`를 주지 않아 producer 한도 1200이 그대로 쓰인다.

## 3. 수용 시험 5개 결과

증거 폴더: `results/active_exploration/posttraining/TASK178_acceptance_20261110T145500/`. 요약은 `acceptance.json`이고 `gate_2: PASS`다.

### 3.1 시험 1 공식 재현: PASS

`B0`(producer `20261109_141441_c9541bd60806`, `none`, seed 7)와 `A1`(producer `20261109_174744_ca8dc52badef`, `ensemble_ucb`, seed 7)을 validation 3지도, 선택 시드 20000~20002, `max_steps`는 producer 한도 1200으로 돌렸다. 비교 대상은 2026-11-09 공식 폴더 `20261109T132946_841fbeabcd9548e2bbc84d1a0d375b5a`와 `20261109T134827_2427ac0184a54cb9b6d34e5a34db979d`다. 아래 값은 `repr` 수준에서 완전히 같다(`equal: true`).

| 조건 | 선택 시드 | 지도 | 결정 수 | 탐색률 | 보상 | 거부된 이동 |
|---|---|---|---|---|---|---|
| `B0` | 20000 | logistics | 1200 = 1200 | 0.769465110312981 = 0.769465110312981 | -1092.9276418224908 = -1092.9276418224908 | 27023 = 27023 |
| `B0` | 20001 | office | 267 = 267 | 0.9501981427810966 = 0.9501981427810966 | -55.33937254040211 = -55.33937254040211 | 6088 = 6088 |
| `B0` | 20002 | factory | 220 = 220 | 0.9529359879032258 = 0.9529359879032258 | 125.63872340356465 = 125.63872340356465 | 2338 = 2338 |
| `A1` | 20000 | logistics | 203 = 203 | 0.9542393535146229 = 0.9542393535146229 | 122.16434927145019 = 122.16434927145019 | 2579 = 2579 |
| `A1` | 20001 | office | 237 = 237 | 0.950227716330514 = 0.950227716330514 | 77.38716752891196 = 77.38716752891196 | 4482 = 4482 |
| `A1` | 20002 | factory | 220 = 220 | 0.9516759072580645 = 0.9516759072580645 | 98.57583925783547 = 98.57583925783547 | 3227 = 3227 |

3시드 평균도 같다(왼쪽이 공식, 오른쪽이 보류 평가기 재현).

| 조건 | 결정 수 | 탐색률 | 보상 | 거부된 이동 | 무효 목표 |
|---|---|---|---|---|---|
| `B0` | 562.3333333333334 = 562.3333333333334 | 0.8908664136657678 = 0.8908664136657678 | -340.87609698644275 = -340.87609698644275 | 11816.333333333334 = 11816.333333333334 | 0.0 = 0.0 |
| `A1` | 220.0 = 220.0 | 0.9520476590344004 = 0.9520476590344004 | 99.37578535273254 = 99.37578535273254 | 3429.3333333333335 = 3429.3333333333335 | 0.0 = 0.0 |

지도 ID와 지도 SHA-256도 시드별로 공식과 일치한다. 과제 요청서가 적은 참조값(`B0` 562.333/0.8908664136657678/-340.87609698644275/11816.333333333334, `A1` 220.0/0.9520476590344004/99.37578535273254/3429.333333333333)과 대조해도 어긋남이 없다. 요청서의 `A1` 거부된 이동 `3429.333333333333`은 저장된 값 `3429.3333333333335`의 표기 절단이며, 비교는 저장된 공식 `results.jsonl`과 `identity.json`을 직접 읽어 수행했다.

부수 확인으로 `B0`의 결정당 간섭(거부된 이동 기준)은 평균 18.649312507093406, pooled 21.013040901007706이고 TASK-174 §4의 공식 `none` 행(18.65, 21.01)과 같다. 조율 통계는 `B0`에서 전부 0이며, 규칙이 꺼진 조건에서 규칙이 발동하지 않았다는 확인이다.

에피소드별 벽시계 시간은 `B0` 268.8초, 71.2초, 58.3초, `A1` 57.0초, 67.1초, 64.6초다. 최장 4.5분으로 10분 제한 안이다. 1200결정 검열 에피소드가 가장 느렸다. 전량을 3시드로 돌릴 필요는 없었고 요청서가 허용한 축소 경로를 쓰지 않았다. 시드 3개를 한 번에 완주했다.

### 3.2 시험 2 분할 누출 거부: PASS

거부 확인 7건이 모두 기대한 예외를 냈다(`acceptance.json`의 `refusals`).

| 시도 | 결과 |
|---|---|
| `build_map_plan`에 `test_id` 지도를 validation side로 넣기 | `ValueError: split leakage: synthetic_office__n016_b31000 belongs to test_id, not validation` |
| 같은 지도를 train side로 넣기 | `ValueError: split leakage: synthetic_office__n016_b31000 belongs to test_id, not train` |
| 역할을 `test_id`로 선언하고 validation record를 주기 | `ValueError: record synthetic_office__n016_b21000 declares split 'validation', not the requested role 'test_id'` |
| producer validation side에 `test_id` 지도를 주입한 plan으로 record 해결 | `ValueError: split leakage: held-out record synthetic_office__n016_b31000 shares id with the producer train/validation side` |
| `--protocol` 없이 `test_id` 실행 | `RuntimeError: BLOCKED: a held-out role requires --protocol ...` |
| 관문 3이 `NOT_RUN`인 `protocol.json`으로 실행 | `RuntimeError: BLOCKED: gates 1-3 must all record PASS; not satisfied: ['gate_3_precalibration']` |
| 다른 문서를 동결한 `protocol.json`으로 실행 | `RuntimeError: BLOCKED: protocol.json does not freeze this preregistration (expected sha256 71994e...)` |

역할과 다른 분할 record의 거부는 지도 파일을 읽기 전에 일어난다. 선언한 역할과 record의 `split`이 다르면 환경 생성자에서 즉시 실패한다.

지도 순수성은 보류 record를 **선택하고 사전검사만** 한 세 폴더(`test2_select_test_id`, `test2_select_test_family`, `test2_select_test_industrial_sim`)로 확인했다. 세 폴더 모두 `status=COMPLETE_SELECT_ONLY`이고 `results.jsonl`이 존재하지 않는다. 즉 에피소드를 하나도 실행하지 않았다.

| 역할 | 지도 ID | 지도 SHA-256(앞 16자리) | 해상도 | 도달 가능 비율 | 스폰 가능 칸(clearance 1) |
|---|---|---|---|---|---|
| `test_id` | `synthetic_office__n016_b31000` | `a76cc0c2e0771662` | 0.4 | 1.0 | 27110 |
| `test_id` | `synthetic_factory__n016_b31000` | `d3edeebe29c51897` | 0.4 | 1.0 | 27283 |
| `test_id` | `synthetic_logistics__n016_b31000` | `11c6ca5e13c1a11b` | 0.4 | 1.0 | 24943 |
| `test_family` | `synthetic_campus__n016_b41000` | `f4ee1fe2d357e577` | 0.4 | 1.0 | 25357 |
| `test_industrial_sim` | `arena_coarse4__arena_nus_com1_building` | `4507e25bc3fd5ae5` | 0.4 | 0.994728584876059 | 11349 |
| `test_industrial_sim` | `arena_coarse4__arena_nus_com2_building` | `035f758f9609c512` | 0.4 | 0.9996199039986099 | 79449 |
| `test_industrial_sim` | `arena_coarse4__arena_nus_com3_building` | `0727c3e0d52e2616` | 0.4 | 0.9881757457577894 | 37265 |

producer validation 지도는 `synthetic_office__n016_b21000`, `synthetic_factory__n016_b21000`, `synthetic_logistics__n016_b21000`이다. 보류 선택과 겹치는 ID는 0개, 겹치는 SHA-256은 producer train과 validation 전체에 대해 0개다. 평가기는 record 해결 단계에서 ID, 준비 SHA-256, 파일 경로, D4 기하 해시, 건물 그룹의 다섯 축으로 producer side와의 교집합을 검사하고 하나라도 겹치면 실패한다. 건물 생성 시드도 다르다(보류 31000과 41000 대 validation 21000).

`spawn_clearance_cells`는 catalog의 0이 아니라 producer manifest의 1이 쓰였다. 사전등록서 §4.3의 요구와 같다.

### 3.3 시험 3 짝 동일성: PASS(범위 축소 있음)

validation 선택 시드 20000~20002에 대해, 조건 7개와 사용 가능한 producer 2개의 조합을 에피소드 실행 없이 reset만 수행해 실현된 (지도 ID, 지도 SHA-256, 스폰 시드)를 수집했다. 짝당 관측 8건이고 전부 단일 값이다.

| 선택 시드 | 관측 수 | 지도 ID | 지도 SHA-256(앞 16자리) | 스폰 시드 |
|---|---|---|---|---|
| 20000 | 8 | `synthetic_logistics__n016_b21000` | `07660b6425066c76` | 1635134918 |
| 20001 | 8 | `synthetic_office__n016_b21000` | `1f103c2b40805841` | 1462267863 |
| 20002 | 8 | `synthetic_factory__n016_b21000` | `e3873ca7181c40fd` | 1053468800 |

시드 20000의 스폰 시드 1635134918은 TASK-174 §2.2가 기록한 공식 `ComponentMapEnv` 값과 같다. 조율 설정이 다른 조건들(규칙 on/off), 읽기 방식이 다른 조건들(greedy, 샘플링, `local_frontier`), 그리고 두 체크포인트가 모두 같은 짝을 만든다.

**범위 축소**: 사전등록서의 문장은 "모든 조건과 모든 학습 시드"다. 2026-11-10 기준 완료된 producer는 두 설정 모두 seed 7 하나뿐이고 seed 13과 29는 관문 1에서 아직 완료되지 않았으므로, 학습 시드 축의 확인은 **1개 시드에 대해서만 실측**했다. 선택 경로가 체크포인트에 의존하지 않고 상속된 부모 코드라는 구조적 근거는 있지만 그것은 실측이 아니다. 관문 1이 끝난 뒤 같은 명령을 seed 13과 29 producer로 다시 돌려 이 표를 채워야 한다.

보조 자료로 보류 역할의 짝을 **산술만으로** 예측해 `acceptance.json`의 `predicted_heldout_pairs_no_episode`에 남겼다. 지도도 읽지 않고 환경도 만들지 않으며 에피소드도 실행하지 않는다. 예를 들어 `test_id` 선택 시드 30000은 색인 0의 `synthetic_office__n016_b31000`과 스폰 시드 1909674375, 30001은 색인 1의 `synthetic_factory__n016_b31000`과 1687618142, 30002는 색인 2의 `synthetic_logistics__n016_b31000`과 1807718571이다. record 순서는 catalog 순서(office, factory, logistics)를 유지한다.

### 3.4 시험 4 전송 활성: PASS

여섯 에피소드 전부에서 (i) producer 설정의 `delivery_mode`가 `transport`, (ii) 빌려온 인자 dict에 해결된 `TransportConfig`가 존재, (iii) 런타임 환경의 `delivery_mode`가 `transport`, (iv) 에피소드 종료 시점 `information.delivery_mode`가 `transport`, (v) 전송 지표가 비어 있지 않음이 모두 성립했다. instant로 떨어지면 `transport`가 빈 dict가 된다.

| 조건 | 선택 시드 | `bytes_generated` | `bytes_delivered_unique` | `radio_active_ticks` | 재전송 |
|---|---|---|---|---|---|
| `B0` | 20000 | 5583733 | 4865571 | 118.72798399956643 | 106 |
| `B0` | 20001 | 8035594 | 6667274 | 182.89978399990716 | 0 |
| `B0` | 20002 | 8124163 | 6719623 | 153.40133599939486 | 0 |
| `A1` | 20000 | 7590361 | 6303018 | 155.50502399983642 | 210 |
| `A1` | 20001 | 7678787 | 6583632 | 207.53164799993607 | 391 |
| `A1` | 20002 | 7506214 | 6351469 | 141.95291199952345 | 7 |

빌려온 `TransportConfig`는 `rate_bps=1000000.0`, `propagation_delay=0.0`, `loss_probability=0.0`, `queue_capacity_bytes=1000000`, `mtu=1500`, `ack_timeout=10.0`, `max_retries=3`, `seed=7`이다. 손실률 0에서도 재전송이 발생하는 것은 TASK-163 §6이 보고한 ACK 지연 때문이며 새 현상이 아니다. `ack_timeout=10.0`은 10초가 아니라 10 tick이다. `A1` 시드 20000의 값은 TASK-174가 기록한 같은 구성의 값(`bytes_generated=7590361`, `bytes_delivered_unique=6303018`, `radio_active_ticks=155.505...`)과 같다.

### 3.5 시험 5 단위 변환: PASS

여섯 에피소드 전부에서 실현값이 `lidar_radius=15`, `max_travel_per_decision=5`, `comm_range_cells=50.0`이고, 같은 `cfg`로 만든 공식 `ComponentMapEnv`의 값도 동일하다. 지도 해상도는 세 지도 모두 0.4 m/cell이다. 변환은 `sim2d/research_environments.map_environment_kwargs`의 코드 그대로이며, 센서 6.0 m / 0.4 = 15칸(올림), 이동 2.0 m / 0.4 = 5칸(내림), 통신 20.0 m / 0.4 = 50.0칸이다.

| 조건 | 선택 시드 | 지도 | 오버레이 `CoordinatedEnv` | 공식 `ComponentMapEnv` |
|---|---|---|---|---|
| `B0`, `A1` | 20000 | logistics 0.4 m/cell | 15 / 5 / 50.0 | 15 / 5 / 50.0 |
| `B0`, `A1` | 20001 | office 0.4 m/cell | 15 / 5 / 50.0 | 15 / 5 / 50.0 |
| `B0`, `A1` | 20002 | factory 0.4 m/cell | 15 / 5 / 50.0 | 15 / 5 / 50.0 |

### 3.6 다섯 시험 요약

| 시험 | 판정 | 범위 |
|---|---|---|
| 1 공식 재현 | **PASS** | validation, `B0`와 `A1`, 3시드 전량, 소수점까지 일치 |
| 2 분할 누출 거부 | **PASS** | 거부 7건 + 보류 record 선택 3역할, 에피소드 0건 |
| 3 짝 동일성 | **PASS** | validation 3짝 x 조건 7개 x producer 2개. 학습 시드 축은 1개만 실측 |
| 4 전송 활성 | **PASS** | validation 6에피소드 전량 |
| 5 단위 변환 | **PASS** | validation 6에피소드 전량 |
| **관문 2** | **충족** | 통과 기록은 본 보고서와 `acceptance.json` |

## 4. 솔직한 한계와 주의

1. **짝 동일성의 학습 시드 축은 미완이다**(§3.3). seed 13과 29 producer가 없어서 실측이 1시드에 머물렀다. 관문 1 완료 후 재실행이 필요하며, 그 전에는 이 시험을 "3학습 시드에서 확인됨"으로 서술할 수 없다.
2. **보류 분할은 열지 않았다.** 따라서 보류 지도에서 평가기가 끝까지 도는 것은 **아직 실측되지 않았다.** 지도 로딩, 스폰 적격성, 단위 변환은 선택 전용 사전검사로 확인했지만 1200결정 에피소드 전체를 보류 지도에서 돌려 본 적은 없다. 사전등록서 §8.3의 validation 사전 보정이 실행 환경의 최종 점검을 맡는다.
3. **`R1`의 producer를 사전등록서가 지정하지 않았다.** `R1`은 체크포인트 가중치를 쓰지 않지만 producer의 `cfg`에서 보상, 통신, 전송 설정을 가져온다. 2026-11-05 공식 `local_frontier` 벤치마크는 또 다른 producer(`20261105_020801_2626ae18e828`)를 썼다. 평가기는 완료된 component/transport producer면 받아들이고 `identity.json`에 기록하지만, 확증 패스에서 어느 producer가 `R1`의 환경 설정을 공급하는지는 `protocol.json`에서 고정해야 한다. 본 보고서의 `R1` 스모크는 `none` seed 7 producer를 썼다.
4. **전송 난수 시드가 학습 시드를 따라간다.** `sim2d/iotj_training.py:28-29`가 `transport_json`의 `seed`를 학습 시드와 같은 값으로 넣는다. 따라서 같은 짝(지도, 스폰 시드)이라도 학습 시드 7, 13, 29에서 전송 RNG 시드는 7, 13, 29로 달라진다. 시험 3이 요구한 지도 ID, 지도 SHA-256, 스폰 시드 동일성은 성립하지만 통신 스트림은 학습 시드마다 다르다. 공식 학습 경로의 성질이며 평가기가 만든 것이 아니다. §5.1이 학습 시드를 먼저 평균하는 구조에서는 producer 단위 변동의 일부로 들어간다. seed 13과 29가 완료되면 실측으로 확인해야 한다.
5. **플랫폼 간 비트 단위 결정성은 입증되지 않았다**(TASK-162 §5). 같은 기계 같은 환경에서의 재현만 보였다.
6. **통계 절차는 구현하지 않았다.** 사전등록서 §5의 부트스트랩, Holm 절차, 부호 일관성 판정은 이 과제의 범위가 아니다. 평가기는 `d95`, `censored`, 성공률, 최종 coverage, 조율 통계를 에피소드 단위로 남기는 것까지만 한다.
7. **검열 대입값은 실행 지평을 따른다.** `--max-steps`를 줄여 돌리면 `d95`의 검열값도 그 값이 된다. 확증 패스는 `--max-steps`를 주지 않아야 하고 그때 1200이 쓰인다.
8. **규칙 B의 거부된 이동 0은 정의상의 결과를 포함한다**(사전등록서 §7.1). 평가기는 `collisions`와 `coord_stats`를 전량 기록하지만, 이 값을 규칙 on 조건이 포함된 비교의 지표로 쓰지 않는다는 규정은 그대로 유효하다.
9. **`A3`와 `A4`의 읽기 난수 표본은 짝당 1개**다(사전등록서 §3, §12의 14번).

## 5. 명령과 증거

증거 폴더는 `results/active_exploration/posttraining/TASK178_acceptance_20261110T145500/`다. 루트에 `acceptance.json`(다섯 시험 전체와 `gate_2`), `conditions_contract.json`(7조건 실현값과 금지 조합 거부)이 있고, `test1_B0/`와 `test1_A1/`에 `identity.json`, `results.jsonl`, `map_episodes.jsonl`, `test2_select_*/`에 선택 전용 `identity.json`, `conditions_smoke/`에 조건 8회 실행 기록이 있다. 기존 `runs/`와 `results/` 항목은 읽기만 했다.

| 명령 | 종료와 주요 결과 |
|---|---|
| `python scripts/task178_acceptance.py results/active_exploration/posttraining/TASK178_acceptance_20261110T145500` | 0. 시험 2, 3, 1, 4, 5 순서로 전부 PASS, `gate 2: PASS` |
| `python scripts/task178_heldout_eval.py --producer <none s7> --condition B0 --role validation --out <...>/conditions_smoke/B0 --seeds 20000 --max-steps 6` 및 조건 `P`, `A1`, `A2`, `A3`, `A4`, `R1`, `A3`(반복) | 전부 0. 7조건 실행과 `A3` 재현 일치 확인 |
| `python scripts/task178_heldout_eval.py --producer <ucb s7> --condition B0 ...` | 비0. 요구 `exploration_mechanism` 불일치 거부 확인 |
| `python scripts/task178_heldout_eval.py --condition P --role test_id ...`(`--protocol` 없음) | 비0. `BLOCKED` 확인 |
| `git status --short`, `git branch --show-current` | 0. 브랜치 `2d-simul-project`, 기존 미커밋 32건 보존, 신규 미추적 항목은 두 스크립트와 본 보고서 3건(`results/`는 `.gitignore:24`로 제외됨). `add`/`commit`/`push`는 실행하지 않았다 |

실행 환경은 `CUDA_VISIBLE_DEVICES=''`(빈 문자열), `PYTHONDONTWRITEBYTECODE=1`, `OMP_NUM_THREADS=4`, `MKL_NUM_THREADS=4`, CPU 추론 전용, 직렬 실행이다. 값 `-1`은 이 환경에서 torch를 종료시키므로 쓰지 않았다. GPU 학습은 하지 않았다. 구성 확인용 스모크 중 수용 시험 폴더 밖에 만든 것은 삭제했다.

## 6. 다음 단계에 필요한 것

1. **관문 1 완료 후 시험 3 재실행**: seed 13과 29의 `none`, `ensemble_ucb` producer 4개가 `COMPLETE`, `exit_code=0`이 되면 같은 명령으로 짝 동일성 표를 3학습 시드까지 채운다(§4의 1번).
2. **`protocol.json` 작성 시 결정할 것**: `R1`의 환경 설정을 공급할 producer(§4의 3번), 그리고 `gates`와 `heldout_unlocked` 기록. 평가기는 이 파일 없이는 보류 역할을 실행하지 않는다.
3. **관문 3(validation 사전 보정)**: 이 평가기로 조건 `B0`, `P`, `R1`, 선택 시드 20000~20014, 학습 시드 3개를 돌리는 작업이다. 무익 판정과 문턱 사전 상향 여부가 여기서 결정된다. 본 과제의 범위 밖이다.
