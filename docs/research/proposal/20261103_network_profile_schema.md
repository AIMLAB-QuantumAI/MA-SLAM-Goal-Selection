# 네트워크 프로필 스키마와 소켓 수준 에뮬레이터 (`network-profile/1`)

작성일: 2026-11-03. 이 문서는 `sim2d/network_emulation/`의 **버전이 붙은 네트워크 프로필 스키마**와 그 프로필을 실제 소켓으로 실행하는 에뮬레이터, 그리고 `sim2d/comm.py`의 `CommTransport` 수치와 나란히 놓는 비교 보고서의 규약을 고정한다. 1단계 산출물이며, 다중 토폴로지 확증 캠페인이 아니다.

**이 스키마가 기술하는 것은 에뮬레이션된(EMULATED) 네트워크다. 실측된 무선 링크 프로필이 아니다.** 이 프로필에 기반한 어떤 주장도 "socket-level network emulation"이라고 써야 하며, "real Wi-Fi", "field measurement", "measured link", "hardware validation"이라고 쓸 수 없다. 근거: `docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md` 5절은 측정 도구(`scripts/measure_link.py`)를 **로봇에서 실행해 본 적이 없다**고 기록한다. 따라서 이 저장소에는 실측 링크 프로필이 존재하지 않는다. 스키마는 이 사실을 주석이 아니라 **검증 규칙**으로 강제한다(아래 1.2절).

## 1. 스키마

- 기계 판독용 정본: `sim2d/network_emulation/schema/network_profile.v1.schema.json` (JSON Schema draft 2020-12).
- 파이썬 정본: `sim2d/network_emulation/profile.py`의 `NetworkProfile` 및 하위 dataclass. `NetworkProfile.validate()`가 JSON Schema보다 강한 조건(관계 제약)까지 본다.
- 단위는 SI다. 대역폭은 bit/s, 시간은 s, 용량은 byte.
- 리더는 `schema_version != "network-profile/1"`이면 **추측하지 않고 거부한다**.

### 1.1 필드

| 필드 | 뜻 |
|---|---|
| `schema_version` | 정확히 `"network-profile/1"` |
| `profile_id` | 보고서 파일명에 쓰이는 비어 있지 않은 식별자 |
| `description` | 자유 서술 |
| `seed` | 이 실행의 모든 손실 결정을 정하는 정수 시드 |
| `horizon_s` | 전달 기한(초). 이보다 늦게 재조립된 메시지는 in-horizon 전달이 아니다 |
| `comparison.tick_seconds` | 시뮬레이터 tick 1개가 몇 초인가. `CommTransport` 비교 경로는 `1.0`만 허용 |
| `comparison.sim_engine` | 비교 대상 시뮬레이션 엔진 이름 |
| `comparison.counted_byte_layer` | 양쪽이 세는 바이트 계층(2.3절) |
| `provenance.kind` | 버전 1은 `"synthetic_emulation"`만 허용 |
| `provenance.measured` | 구조적으로 `false` |
| `provenance.claim_label` | `"emulation"`으로 고정 |
| `provenance.source` | 수치의 출처 |
| `topology.node_count` | 노드 수(>= 2) |
| `topology.node_ids` | 노드별 라벨, 유일 |
| `topology.links[].a` / `.b` | 무방향 링크의 두 노드 인덱스 |
| `topology.links[].bandwidth_bps` | 해당 링크의 직렬화 속도(bit/s) |
| `topology.links[].propagation_delay_s` | **단방향** 지연(초). 왕복 시간을 반으로 나눈 값이 아니다 |
| `topology.links[].loss_probability` | 프레임·홉마다 독립인 드롭 확률 |
| `topology.links[].queue_capacity_bytes` | 이 링크로 보내는 송신기의 대기 바이트 상한 |
| `topology.relay_nodes` | 실험이 중계로 선언한 노드. 링크가 2개 이상이어야 한다 |
| `topology.forward_enabled` | 노드별: 제3자의 메시지를 운반할 수 있는가 |
| `topology.radio_endpoint_enabled` | 노드별: 무선 자체가 살아 있는가. `false`면 그 노드의 모든 간선이 사라진다 |
| `transport.mtu_bytes` | 단편화 문턱. `CommTransport.mtu`와 같은 뜻 |
| `transport.ack_timeout_s` | 종단간 ACK 타임아웃(초) |
| `transport.max_retries` | 메시지당 재전송 예산 |
| `emulator.backend` | `"thread"`: 노드마다 스레드 하나, 각자 실제 소켓 하나 |
| `emulator.bind_host` | 노드 리스너가 bind하는 루프백 주소 |
| `emulator.blocked_transit_action` | `"drop"`(폐기 + REFUSE 통지) 또는 `"reset"`(TCP RST) |
| `emulator.kernel_traffic_shaping` | `false` 고정. tc/netem·QoS 정책을 설정하지 않는다 |
| `emulator.shaping_model` | 대역폭·지연을 정확히 어떻게 적용하는가 |
| `emulator.sleep_mode` | 수면을 어떻게 취하고 분해능이 얼마인가 |
| `emulator.loss_model` | 드롭 결정을 어떻게 뽑는가 |

`forward_enabled`와 `radio_endpoint_enabled`는 `sim2d/faults.py`의 `FaultCapabilities` 어휘를 그대로 쓴다. `radio_endpoint_enabled=True`이면서 `forward_enabled=False`인 노드는 자기 메시지는 주고받지만 **경유 트래픽만** 운반하지 못한다. 이것이 radio-only 짝 대조의 개입 지점이며, `NetworkProfile.with_forwarding(node, enabled)` 한 줄로 그 플래그만 바꾼 짝을 만든다.

### 1.2 출처(provenance) 검증 규칙

`ProvenanceBlock.validate()`는 다음을 **거부**한다.

- `kind="derived_from_measurement"` 또는 `"measured"`: 버전 1은 측정 메타데이터(측정점 id, 거리, 벽 개수, 대역, 링크 구성, 원본 CSV 참조)를 담을 자리가 없다. 담을 자리 없이 "실측"이라고 라벨하면 검증 불가능한 프로필이 된다. 실측 프로필은 자기 스키마 버전을 새로 받아야 한다.
- `measured=true`.
- `claim_label != "emulation"`.

`EmulatorSettings.validate()`는 `kernel_traffic_shaping=true`와 루프백이 아닌 `bind_host`를 거부한다. 커널 셰이퍼를 설정하지 않았으므로 커널 셰이핑 주장을 지탱할 수 없고, 다중 기계 테스트베드는 자기 타당성 서술이 필요한 별개 작업이다.

### 1.3 링크별 값과 `CommTransport`의 단일 설정

`CommTransport`는 그래프 전체에 대해 속도·지연·손실 확률·큐 용량을 **각각 하나씩** 갖는다. 따라서 링크별로 값이 다른 프로필은 충실한 단일 설정 이미지가 없다. `NetworkProfile.to_transport_config()`는 비균일 프로필을 **조용히 평균 내지 않고 거부한다**. 두 엔진을 비교하려면 균일 프로필을 쓰고, 링크별 프로필은 소켓 측 수치만 보고하면서 그렇다고 명시한다.

큐 용량은 스키마상 링크별 필드지만, 송신기는 노드가 소유한다(`CommTransport`의 "노드당 독립 송신기 1개"와 같다). 그러므로 노드의 실효 용량은 그 노드 출력 링크들의 **최솟값**이고(`node_queue_capacity`), 비교 경로는 값이 엇갈리면 거부한다.

## 2. 에뮬레이터

진입점: `sim2d/network_emulation/socket_relay.py`의 `SocketNetwork`.

### 2.1 메시지가 실제로 한 노드를 떠나 다른 노드에 도착하는 경로

1. `start()`가 노드마다 `socket.socket(AF_INET, SOCK_STREAM)` → `bind((bind_host, 0))`(포트 0이므로 OS가 루프백 포트를 배정) → `listen()`을 호출하고 accept 스레드를 띄운다. `SocketNetwork.ports()`가 배정된 포트를 돌려준다.
2. 모든 리스너가 올라온 뒤, 노드마다 이웃별로 **나가는 TCP 연결 1개**를 `connect()`로 연다(`TCP_NODELAY` 설정). 연결 직후 4바이트 hello로 발신 노드 id를 알린다. accept 측은 연결마다 리더 스레드 하나를 띄운다. 즉 링크는 방향별로 분리된 실제 TCP 스트림이다.
3. `inject()`가 시뮬레이터 자신의 `sim2d.comm.encode_message`로 직렬화하고, 프로필 MTU에서 `CommTransport`와 **같은 방식**으로(`FRG1` 헤더, 같은 struct) 단편화하고, 시뮬레이터와 **같은 BFS**로 경로를 정해 발신 노드의 단일 송신 큐에 넣는다. 대기 바이트가 큐 용량을 넘기면 `overflow` 드롭이다.
4. 발신 노드의 송신 스레드가 단편을 꺼내 `8 * bytes / bandwidth_bps`만큼 잠들고(해당 링크의 airtime), 손실 결정을 뽑고, 살아남으면 그 링크 소켓에 **`sendall()`** 한다. 와이어 형식은 `uint32 길이 접두사 || NET1 헤더 || 경로 id들 || 프레임 바이트`다. **노드 사이를 건너는 바이트는 이것뿐이며, 메모리 내 전달 경로는 존재하지 않는다.**
5. 상대의 리더 스레드가 길이 접두사와 정확한 프레임을 **`recv()`** 하고, 링크의 `propagation_delay_s`를 적용한 뒤 `time.perf_counter()`와 `time.time_ns()`로 도착 시각을 찍는다. 시뮬레이션 tick이 아니라 OS 시계다.
6. 받은 노드가 중간 홉이면 `forward_enabled`를 본다. 허용이면 그 노드의 송신 큐에 들어가 4번이 다음 링크에서 반복된다. 불허면 노드는 **이미 소켓에서 읽은 바이트를 폐기**하고 `forwarding_disabled` 드롭을 기록한 뒤, `blocked_transit_action`에 따라 앞 홉에 `REFUSE` 통지를 쓰거나(`"drop"`) 인바운드 연결을 `SO_LINGER 0`으로 끊어 앞 홉이 TCP 리셋을 관측하게 한다(`"reset"`).
7. 목적지에서 단편을 재조립하고 `decode_message`로 파싱한 뒤, 같은 큐·셰이핑·손실을 거쳐 종단간 ACK를 돌려보낸다. 발신 측 이벤트 스레드가 ACK 타임아웃에 `max_retries`까지 재전송한다.

### 2.2 셰이핑의 실제 구현과 그 한계

- **대역폭**: 송신 스레드가 프레임 전송 전에 `8 * bytes / bandwidth_bps`만큼 잠든다. `CommTransport`와 같이 노드당 송신기 1개이므로 한 노드의 프레임들은 직렬화된다. 손실 결정은 `CommTransport`처럼 직렬화가 **끝난 뒤** 뽑으므로 손실된 프레임도 airtime과 `bytes_attempted`를 소모한다.
- **전파 지연**: 바이트가 소켓을 건넌 **뒤** 수신 측에서 적용한다. 지연이 0보다 크면 리더 스레드에서 잠들지 않고 공유 이벤트 스레드에 due time과 함께 넘긴다. 리더 스레드는 TCP 스트림 하나를 담당하므로 거기서 잠들면 같은 링크의 뒤따르는 프레임이 앞 프레임의 지연 뒤에 줄을 서는 head-of-line 블로킹이 생기고, 이는 단일 이벤트 힙을 쓰는 `CommTransport`에는 없는 현상이다. 지연이 0이면 리더 스레드에서 즉시 처리해 무장애 경로(= 측정 바닥)를 최대한 빠르게 유지한다.
- **수면 방식**: `time.sleep`은 이 환경에서 약 1 ms 초과 수면한다. 그래서 마지막 1.5 ms는 `time.perf_counter()`를 보며 도는데, 매 회 `time.sleep(0)`으로 GIL을 놓는다. GIL을 쥔 채 도는 순수 `pass` 스핀은 리더·송신 스레드를 굶겨 측정 바닥을 **두 자릿수 배로** 부풀린다(실제로 처음 구현이 그랬다: 93 ms → 1.2 ms). 실행 중에는 `sys.setswitchinterval`을 0.5 ms로 낮추고 `stop()`에서 되돌린다.
- **이벤트 대기**: `Condition.wait(timeout)`은 **쓰지 않는다**. 알림으로 깨는 wait는 즉시 반환하지만 타임아웃으로 깨는 wait는 Windows 시스템 타이머 틱(약 15 ms) 분해능의 락 획득을 거쳐서, 모든 지연 도착이 약 10 ms 늦어졌다. 대신 짧은 `time.sleep` 조각으로 폴링하면서 절대 due time에서 남은 시간을 매번 다시 계산하고(조각의 초과 수면이 누적되지 않는다), 마지막 접근만 정밀 수면한다.
- **커널 셰이핑은 하지 않는다.** `tc`/`netem` qdisc(Linux), Windows QoS 정책, `dummynet`/`pf`(BSD/macOS) 중 어느 것도 설정하지 않는다. 셰이핑은 전부 파이썬 사용자 공간의 수면이다.
- **손실 모델**: `blake2b(seed, 링크, 메시지 identity, 단편 index, attempt)`에서 뽑는 프레임·홉별 독립 베르누이다. 공유 순차 RNG를 쓰면 모든 드롭 결정이 스레드 교차 순서에 의존해 같은 프로필의 두 실행이 서로 다른 프레임을 잃는다. 키 기반 추출은 스레드 순서와 무관하게 재현되는 대신, 연속 손실 사이의 시간 상관(버스트)을 포기한다.

### 2.3 세는 바이트 계층

양쪽 컬럼은 **애플리케이션 봉투**(`COM1` 헤더 + JSON payload)와, 단편화된 경우 `FRG1` 단편 헤더를 센다. `CommTransport`가 세는 것과 바이트 단위로 같다. 에뮬레이터의 `uint32` 길이 접두사, `NET1` 라우팅 헤더, TCP/IP 헤더는 **제외**하고 `wire_bytes_sent`로 따로 보고한다. 이 계층 문장은 보고서 본문에 인쇄되므로 독자가 착각할 여지가 없다.

`sim2d/comm.py`의 봉투 struct는 private이므로 `sim2d/network_emulation/comm_formats.py`가 그것을 다시 적고 **import 시점에 원본과 대조**한다. `sim2d/comm.py`가 봉투 형식을 바꾸면 두 컬럼이 다른 것을 세기 전에 `FrameFormatDrift`로 실패한다.

### 2.4 시간 측정 규약

- 지연(latency)은 `완료 시각 - 예정 주입 시각`이고, 둘 다 한 프로세스의 `time.perf_counter()`에서 나온다. **왕복 시간을 반으로 나누지 않으며**, 외부 ping 도구를 쓰지 않는다. 경로 대칭성 가정이 필요 없다.
- 예정 주입 시각과 실제 호출 시각의 차이는 `max_injection_skew_s`로 보고한다.
- 모든 이벤트는 `t_mono_s`(단조 시계)와 `t_unix_ns`(OS 벽시계)를 함께 기록한다.
- 매 실행 전에 무장애 2노드 링크로 탐침을 보내 단방향 전달 시간을 재고 `loopback_floor_s`로 보고한다. 이 값이 그 실행의 **분해능 한계**다. 설정 지연이나 지연 차이가 이 값 이하이면 측정이 아니라 잡음이며, 보고서가 그 행을 `below_measurement_floor`로 표시하고 해석하지 않는다. 탐침은 별도 네트워크 인스턴스에서 돌아 본 실행의 계수기를 오염시키지 않는다.

### 2.5 horizon 경계 규칙

마지막 단편이 `horizon_s` 뒤에 재조립된 메시지는 **어느 쪽에서도 전달이 아니다**. `CommTransport.advance(now)`는 "clock 이후의 도착은 전달이 아니다"로 이미 그렇게 동작한다. 소켓 실행은 같은 규칙을 벽시계 완료 시각에 적용하고, 늦은 완료를 `delivered_after_horizon`으로 **따로** 보고한다(합계에 접지 않는다). 에뮬레이터는 horizon 뒤에도 잠시 더 돌아 늦은 완료가 보이지 않는 채로 사라지지 않게 한다.

## 3. 재생기와 비교 보고서

- `sim2d/network_emulation/trace.py`: `PayloadTrace`/`TraceRecord`가 메시지 identity(origin, receiver, kind, seq, payload_version), payload **원본**, 주입 tick을 담는다. 길이만이 아니라 payload를 보관하는 이유는, 길이만 같고 JSON이 다른 근사 payload로도 바이트 합계는 맞출 수 있지만 "수신자가 같은 바이트를 받았는가"라는 내용 비교가 공허해지기 때문이다. `simulate_trace()`가 **수정하지 않은** `CommTransport`를 같은 트레이스로 구동한다.
- `sim2d/network_emulation/replay.py`: `replay_trace()`가 각 레코드를 예정 시각에 실제 소켓으로 밀어넣고, 정적(quiescent) 상태가 되거나 `horizon_s + post_horizon_s`가 지나면 멈춘다. 시뮬레이터 지표를 일절 참조하지 않으므로 같은 트레이스에 대한 **독립적인 두 번째 측정**이다.
- `sim2d/network_emulation/compare.py`: `ComparisonReport`가 바이트·전달·지연 분포·드롭·백로그·재시도를 양쪽 컬럼으로 놓고, 소켓만이 보고할 수 있는 양(와이어 바이트, 소켓 읽기 바이트, TCP 연결 수, 관측된 리셋, REFUSE 통지, 측정 바닥)을 따로 싣는다. `report.json`, `report.md`, `profile.json`, `trace.json`, `socket_events.jsonl`을 쓴다.

보고서가 **가정하지 않고 강제하는** 것: 양쪽 같은 바이트 계층(2.3절), 양쪽 같은 horizon 규칙(2.5절), 측정 바닥 아래 지연 차이는 해석하지 않음(2.4절), 손실 조건에서 두 엔진의 드롭이 일치한다고 주장하지 않음(두 엔진이 서로 다른 출처에서 손실을 뽑으므로 설계상 다른 프레임을 잃는다 — 이때 행 라벨은 `same regime only`가 된다).

## 4. 실행 방법

```
python -m sim2d.network_emulation schema                                  # JSON Schema 출력
python -m sim2d.network_emulation demo --out results/network_emulation    # 조건 전체 + 보고서
python -m sim2d.network_emulation compare --condition lossy --no-forward --out results/network_emulation
python -m pytest tests/test_network_emulation.py -q                       # 27개 테스트
```

인터프리터는 `C:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe`다(PATH의 맨 앞 `python`이 아니다).

## 5. 관측된 수치 (2026-11-03, 3노드 체인 A-B-C, B 중계, seed 7, 4개 MAP_DELTA 메시지 500 봉투 바이트)

산출물: `results/network_emulation/20261103_015951/`. 아래 값은 이 보관 실행의 조건별 `report.json`에서 추출했으며, 시간은 초에서 ms로 변환해 소수점 여섯 자리로 반올림했다. 새 실행으로 교체하지 않았다. 구현과 실행은 이전 작업자의 산출물이며, TASK-123은 문서 수치와 인수 기록을 복구한 작업이다.

| 조건 | 전달 (소켓/sim) | bytes_attempted (소켓/sim) | 평균 지연 (소켓/sim) | 드롭 (소켓) | 측정 바닥 |
|---|---|---|---|---|---|
| 무장애 | 4 / 4 | 1448 / 1448 | 3.434450 ms / 0.945000 ms | 없음 | 1.331900 ms |
| 대역폭 제한 (20 kbit/s) | 4 / 4 | 1448 / 1448 | 190.240275 ms / 189.000000 ms | 없음 | 1.070100 ms |
| 지연 (홉당 50 ms) | 4 / 4 | 1448 / 1448 | 102.676825 ms / 100.865000 ms | 없음 | 1.285800 ms |
| 손실 (0.5, 재시도 1) | 2 / 2 | 2224 / 1539 | 3004.285750 ms / 0.734000 ms | loss 6, retry_exhausted 2 | 1.214400 ms |
| 무장애 + B 중계 차단 | 0 / 0 | 1000 / 1000 | — / — (전달 없음) | forwarding_disabled 8, retry_exhausted 4 | 1.143700 ms |

같은 바이트 계층(2.3절)에서의 추가 회계는 다음과 같다. 각 셀은 소켓 / 시뮬레이션이다. 지연 분포의 min/median/p95/max와 전체 이벤트는 해당 조건의 보관 보고서에 있다.

| 조건 | bytes_received | bytes_delivered_unique | 재시도 | 미전달 백로그 | ACK 미완료 백로그 |
|---|---|---|---|---|---|
| 무장애 | 1448 / 1448 | 500 / 500 | 0 / 0 | 0 / 0 | 0 / 0 |
| 대역폭 제한 | 1448 / 1448 | 500 / 500 | 0 / 0 | 0 / 0 | 0 / 0 |
| 지연 | 1448 / 1448 | 500 / 500 | 0 / 0 | 0 / 0 | 0 / 0 |
| 손실 | 1478 / 673 | 254 / 246 | 4 / 4 | 2 / 2 | 0 / 4 |
| B 중계 차단 | 1000 / 1000 | 0 / 0 | 4 / 4 | 4 / 4 | 0 / 4 |

읽는 법:

- 무장애·대역폭 제한·지연의 이 고정 트레이스에서 **바이트 4종(generated/attempted/received/delivered_unique)이 모두 정확히 일치**하고, 전달된 봉투의 바이트 다이제스트도 트레이스와 일치한다. 이는 이 실행의 회계 일치 증거다. 다른 트레이스나 조건의 동등성을 입증하지 않는다.
- 지연 조건의 평균 차이는 1.811825 ms이고, 같은 보고서의 무장애 루프백 탐침 값은 1.285800 ms다. 이 탐침 값은 오차 범위나 신뢰구간이 아니다. 이 관측만으로 지연 차이의 원인을 식별하거나 모델 오차와 실행 오버헤드를 분리할 수 없으므로 원인은 미확인으로 남긴다.
- 무장애 조건의 평균은 3.434450 vs 0.945000 ms다. 시뮬레이션 평균이 탐침 값 1.331900 ms 아래여서 보고서가 `below_measurement_floor`로 표시한다. 이는 구현의 비교 보류 규칙이며, 그 탐침으로 시간 정확도나 통계적 분해능이 검증됐다는 뜻은 아니다.
- 손실 조건은 두 엔진이 서로 다른 프레임을 잃는다(설계상). 전달 수는 둘 다 2지만 **어느 메시지가** 전달됐는지는 다르고, 보고서의 `delivered_identity_set_equal` 행이 `no`로 나온다. 반면 `delivered_payload_matches_trace`는 양쪽 모두 `yes`다. 손실은 메시지를 잃게 하지만 훼손하지는 않는다는 점이 여기서 확인된다.
- 손실 조건의 평균 지연은 전달된 서로 다른 부분집합에 대한 값이다. 소켓 3004.285750 ms와 시뮬레이션 0.734000 ms를 같은 메시지의 시간 오차로 해석하지 않는다. 손실 드롭은 소켓 6 / 시뮬레이션 8, 재시도 소진은 2 / 4다.
- 중계 차단 조건에서 A→C 전달이 0이다. 드롭은 노드 1(B)에 기록되고, B가 소켓에서 **읽은 뒤** 폐기한 바이트가 드롭 이벤트의 `envelope_bytes`에 남는다. 같은 트레이스에서 A→B와 B→C 직접 전달은 영향을 받지 않는다(테스트가 이를 확인한다).
- 손실과 중계 차단 조건의 ACK 미완료 백로그는 소켓 0 / 시뮬레이션 4로 다르다. 이는 지표 정의 또는 정리 처리와 관련된 불일치로 남겨 두며, 이 복구 작업에서는 원인을 확정하지 않는다. 백로그까지 동일하다고 주장하지 않는다. 보관 보고서의 `exact match expected`는 행의 비교 정책 라벨이며, 실제 일치 여부는 수치와 delta로 확인해야 한다.

## 6. 테스트

`tests/test_network_emulation.py`, 27개. 코디네이터가 실행한 기존 검증은 exit 0, **27 passed in 8.34s**다. 명령과 출력은 `docs/research/logs/raw/TASK-122_orca-network-evidence-review_20261103-022230+0900/pytest.txt`에 보존돼 있다. TASK-123 문서 복구에서는 런타임을 변경하지 않았고 테스트나 캠페인을 다시 실행하지 않았다.

- 스키마: JSON Schema 자체 유효성, 프로필 왕복, 문서화된 필드 집합, provenance 가드(측정 라벨 거부), 커널 셰이핑·비루프백 거부, 중계 선언 제약, 비균일 프로필의 `to_transport_config` 거부, 노드 큐 용량 = 출력 링크 최솟값, `sim2d.comm`과의 바이트 형식 패리티 검사.
- 소켓이 실제임: 노드마다 배정된 루프백 포트에 외부에서 `create_connection`이 된다. 비교 대상 바이트가 모두 소켓을 건넜고 와이어 바이트가 그보다 많다.
- (a) 중계 게이트: `drop`·`reset` 두 모드에서 A→C가 B에서 막히고 A→B·B→C는 영향이 없다. `drop`은 REFUSE 통지가 B에서 나가 A에 도착하고, `reset`은 B가 연결을 끊고 A가 리셋을 관측해 재연결한다. 시뮬레이터와 메시지 단위로 일치한다. `with_forwarding` 플래그 하나만 바꿔 A→C 통과가 뒤집힌다.
- (b) 조건 구분: 무장애는 바이트 4종 델타가 0. 대역폭 제한은 지연·airtime이 크게 오르고 airtime이 시뮬레이터와 5% 내로 맞는다. 지연은 홉당 1회씩 더해져 100 ms ± 15 ms이고 보고서가 그 행을 `comparable`로 표시한다. 손실은 양쪽에서 드롭이 생기고 전달이 줄며 보고서가 델타를 오차로 제시하지 않는다. 네 조건이 서로 구분된다.
- (c) horizon 경계: 한 홉도 못 끝내는 horizon에서 `delivered_in_horizon`이 0이고 늦은 완료는 `delivered_after_horizon`에 1로 따로 보인다. `CommTransport`도 같은 경계에서 0을 보고한다. 넉넉한 horizon에서는 양쪽 1이다.
- (d) 결정성: 같은 프로필·트레이스·시드로 두 번 재생하면 `deterministic_digest()`가 같다. 프레임별 전송/드롭 결정 집합, 전달 identity, 드롭 사유, 재시도 수, 바이트 합계가 모두 같다. 벽시계 시간은 다르고 다이제스트에서 의도적으로 제외된다. 시드를 바꾸면 드롭 집합이 바뀐다.

## 7. 검증 한계 (validity limits)

이 절은 `sim2d/network_emulation/compare.py`의 `VALIDITY_LIMITS`와 동일하며, 모든 보고서 `report.md`·`report.json`에 그대로 실린다.

- 이것은 한 대의 기계에서 루프백(127.0.0.1) 소켓으로 돌아가는 **소켓 수준 에뮬레이션**이다. 측정된 물리 무선 채널이 아니다.
- Wi-Fi, 안테나, RSSI, 경로 손실, 벽 감쇠, 간섭, MAC 경쟁·백오프, 라우팅 프로토콜 수렴은 **모델링하지도 측정하지도 않는다**. 이 수치는 LoCoBot의 무선이 어떻게 동작할지에 대해 아무것도 말하지 않는다.
- 배터리, 소비 전력, 열 거동은 전혀 관여하지 않는다.
- 모든 노드는 하나의 OS 프로세스 안 스레드이고 GIL 하나를 공유한다. 각자 실제 소켓을 bind하고 바이트는 OS 루프백 스택을 지나지만, 별개의 기계도 별개의 프로세스도 아니다.
- 대역폭과 전파 지연은 사용자 공간 수면(개략 수면 + 스핀 꼬리)으로 적용한다. 커널 트래픽 셰이퍼를 설정하지 않는다: tc/netem qdisc(Linux), Windows QoS 정책, dummynet/pf(BSD/macOS) 모두 없다. 커널 수준 셰이핑 주장을 지탱하지 못한다.
- 시간 충실도는 보고서에 실린 측정 루프백 바닥이 상한이다. 그 값 이하의 설정 지연이나 지연 차이는 분해되지 않으므로 해석해서는 안 된다.
- 손실은 시드 기반의 프레임·홉별 독립 베르누이다. 버스트 구조도, 거리·벽 의존성도 없으며, 같은 손실 확률에서도 개별 결과가 `CommTransport`의 RNG 흐름과 일치하기를 기대하지 않는다.
- `network-profile/1` 프로필은 구조적으로 합성이다(`provenance.kind == "synthetic_emulation"`, `provenance.measured == false`). 어떤 값도 하드웨어에서 측정하지 않았다. `docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md` 5절이 측정 도구를 로봇에서 실행한 적이 없다고 기록한다.
- 이 근거로 세운 주장은 "socket-level network emulation"이라고 써야 한다. "real Wi-Fi", "field measurement", "measured link", "hardware validation"이라고 쓸 수 없다.
- 실제 LoCoBot 하드웨어, 다중 기계 테스트베드, 커널 수준 셰이핑으로 올리는 것은 각자의 스키마 버전·측정 절차·타당성 서술을 갖는 **별개 작업**이다. 여기서는 아무것도 주장하지 않는다.

## 8. 이 단계의 범위 밖

- 실측 링크 프로필과 그 스키마 버전(`network-profile/2` 이후). 측정 메타데이터 필드와 `scripts/measure_link.py` CSV 연결이 필요하다.
- 프로세스 백엔드(`emulator.backend="process"`). 스레드 대신 별개 OS 프로세스를 쓰면 GIL 공유가 사라지지만, Windows의 spawn 직렬화와 결과 수집 IPC가 추가 작업이다.
- 다중 토폴로지 캠페인(체인 외의 메시, 노드 수 확장, 홉별 대역폭 분할).
- `env.py` 및 `sim2d/coordination.py`와의 결합(에피소드 중 실시간 공동 시뮬레이션). 이 단계는 트레이스 재생까지만 한다.
- `CommTransport`나 `sim2d/comm.py` 자체의 수정. 이 작업은 전부 `sim2d/network_emulation/`의 추가 코드이며 기존 모듈은 읽기만 했다.
