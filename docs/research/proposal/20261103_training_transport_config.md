# TASK-131 전송 설정 계약

명시적으로 component 전송을 선택할 때만 TransportConfig 필드와 기본값을 적용하고, instant 및 shared 기존 인자와 기본 동작을 보존한다. 오류 설정은 환경 생성 전에 거부하며 외부 맵 팩토리와 준비된 실행 식별 정보에 동일한 유효 설정을 전달한다. 시간은 시뮬레이터 tick이며 전송률은 tick당 비트다. 학습, rollout, 평가 및 외부 환경 사용은 범위 밖이다.

검증은 먼저 실패하는 테스트를 기록한 뒤 CLI, 잘못된 값, 실제 생성자, 외부 팩토리 spy, 준비 manifest 및 기존 관련 단위 테스트만 수행한다.

학습 진입점의 전송 모드는 명시적 통신 토폴로지를 요구하므로 `comm.enabled`의 불리언 `true`를 필수로 한다. 기존 구성요소 자체에서 `enabled=false`는 비활성 전송을 뜻하지 않으며 완전 연결 그래프를 사용하는 별도의 기존 동작이다. 유한 전송은 맵 메시지에 적용되며 기존 실패 정보 공유는 즉시 이뤄진다.

## 설정 인터페이스

`PPOConfig.env_variant` 기본값은 `shared`, `delivery_mode`는 `instant`, `transport_json`은 `None`이다. CLI 이름은 `--env-variant`, `--delivery-mode`, `--transport-json`이며 `transport_json`은 `TransportConfig` 필드 객체를 표현하는 JSON 문자열이다. 전송은 `component`, local 관측, KNN 이웃 관측, grid 실행, relay policy `none`, 불리언 `comm.enabled=true`를 요구한다. 실제 학습 진입에는 기존의 `frontier_utility_coef=0` 조건도 적용된다. instant 모드에 `transport_json`을 주거나 shared/task 변형에 transport를 지정하면 거부한다.

다음은 구성 검증만 수행하는 예시이며 학습을 시작하지 않는다.

```python
from train import parse_args, validate_config

cfg = parse_args([
    "--env-variant", "component", "--obs-mode", "local",
    "--neighbor-obs", "knn", "--comm-json", '{"enabled": true}',
    "--reward-json", '{"frontier_utility_coef": 0}',
    "--delivery-mode", "transport", "--transport-json", '{"mtu": 200, "seed": 4}',
])
validate_config(cfg)
```

생략한 필드는 `sim2d/comm.py`의 `TransportConfig` 기본값을 사용한다. 현재 기본값은 `rate_bps=1000000.0`, `propagation_delay=0.0`, `loss_probability=0.0`, `queue_capacity_bytes=1000000`, `mtu=1500`, `ack_timeout=10.0`, `max_retries=3`, `seed=0`이다. 시간은 시뮬레이터 tick, `rate_bps`는 tick당 비트이며 물리적 초로 변환하지 않는다.

새 외부 실행의 `external_run.json`은 `delivery_mode`, 기본값까지 반영한 `transport_config`, `transport_units`, `communication_model`을 기록한다. 기존 manifest는 변경하지 않는다. NetworkProfile과의 연결, 산업 환경 통합, 프로토콜과 자원 예산 검증은 이 작업에 포함되지 않으며 실행 준비 완료를 뜻하지 않는다.
