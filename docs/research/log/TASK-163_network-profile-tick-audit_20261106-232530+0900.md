# TASK-163 NetworkProfile와 환경 tick 매핑 읽기 전용 감사

## 1. 식별, 범위와 감사 결과

- 작업 식별자: `TASK-163-NET` (기존 TASK-163 학습 진행 보고서와 구분한다).
- 요청 task/dispatch: `task_93c4a1801263` / `ctx_25a366e44c13`.
- 감사일: 2026-11-06 KST. 감사 완료 상태: `PASS`. 구현 정합성의 종합 판정: `FAIL`.
- 실제 분석 저장소: `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`.
- 기준 HEAD: `29dde78272edc921b7f0a7a8268b53a7b7ca40cb`.
- Orca 작업 디렉터리에는 해당 중첩 저장소가 없어 위 실제 저장소를 분석했다. 코드 복사나 worktree 생성은 하지 않았다.
- 소유 범위: 이 새 보고서와 기존 작업 색인의 append 행만 작성한다. 사용자가 지정한 단수 `docs/research/log/`를 이 작업의 primary report 위치로 사용하며, `logs/`에 중복 보고서를 만들지 않는다.
- 운영 코드, 노트북, `results/`, `runs/`, 외부 환경을 수정하지 않았다. 학습, 정책 평가, 환경 reset/step/episode, 실제 소켓 실험은 실행하지 않았다. 프로젝트 메서드의 생성자 없는 fixture와 순수 전송 단위 검사만 실행했다.

공식 06 학습, 07 벤치마크, 08의 4.1 기본 재생은 전송 엔진에 연결돼 있다. 그러나 08의 4.3 이후 외부 지도 규칙/고장 비교 helper는 전송 옵션을 빠뜨려 기본 instant로 실행된다. 또한 환경 시간과 통신 시간이 통합돼 있지 않고, 통신 시간은 이동·센싱 및 derived-state 캐시 재계산 여부에 의존한다. 따라서 전체 경로를 설정대로 적용된다고 판정할 수 없다.

| 요청 항목 | 판정 | 핵심 근거와 의미 |
|---|---|---|
| 1. tick와 초, decision/micro-step 대응 | FAIL | `TransportConfig`는 tick 단위이고 물리적 초 변환은 현재 grid 경로에 없다. `_transport_share` 호출당 1 tick이며 모든 micro-step이나 decision마다 증가하지 않는다. `sim2d/comm.py:295`, `sim2d/component_maps.py:265-266`, `env.py:1046-1048`, `env.py:1489-1502` |
| 2. rate, queue, MTU의 실제 지도 공유 적용 | PASS | 공식 경로의 MAP_DELTA는 직렬화, 분할, FIFO 대기, 송신 지연, 재조립을 거쳐 수신 belief에 반영된다. `sim2d/comm.py:436-505`, `sim2d/component_maps.py:263-274`. 08 별도 helper의 우회는 별도 FAIL이다. |
| 3. 손실 0이면 재전송이 실행되지 않는가 | FAIL | 손실 0은 확률적 frame drop만 제거한다. 같은 설정의 저장 벤치마크에 재전송 227/87회가 존재한다. ACK/재전송 구조 자체는 구현돼 있고, 양의 손실률 경로는 코드 리딩으로 확인했다. `sim2d/comm.py:513-532`, 아래 원시 결과 1-3행 |
| 4. 미터에서 셀로 변환 | PASS | 동일 해상도 0.4 m/cell로 센싱 6 m→15셀, 이동 2 m→5셀, 통신 20 m→50셀을 얻는다. `sim2d/research_environments.py:53-75`. 공간 단위의 PASS이며 시간 정합성까지 뜻하지 않는다. |

## 2. 사전 상태와 조사 경로

시작 시 Git 변경은 `notebooks/05_simul_mockup.ipynb`, `notebooks/07_benchmark_models.ipynb` 두 개였다. 감사 도중 다른 작업의 `docs/research/log/TASK-162_local-frontier-fairness-audit_20261106-232202+0900.md`가 추가됐으며 건드리지 않았다. 코드와 노트북 73개 SHA-256, `runs/` 375개와 `results/` 709개 파일의 크기 및 수정 시각을 검증 fixture 실행 전후 비교했다. 모두 동일했다. 결과 파일 전체의 내용 해시 동일성까지 검사했다는 뜻은 아니다.

다음 경로를 조사했다.

- `train.py`, `env.py`, `episode_runtime.py`: PPO 옵션, 환경 factory, decision, grid micro-step, sensing과 derived 캐시.
- `sim2d/comm.py`, `sim2d/component_maps.py`, `sim2d/coordination.py`: 직렬화, 큐, 이벤트, 재전송, 지도 반영, 기본 모드 상속.
- `sim2d/research_environments.py`, `sim2d/external_maps.py`, `sim2d/external_training.py`: 거리 변환, 외부 지도 factory, provenance 단위 표기.
- `sim2d/scale_suite.py`, `sim2d/iotj_training.py`, `sim2d/iotj_workflow.py`, `scripts/gpu_first_training.py`: 학습 설정 생성 및 보존.
- `sim2d/network_emulation/profile.py`, `trace.py`, `replay.py`, 패키지 `__init__.py`: SI 프로필과 별도의 전송 비교 경로.
- `scripts/task154_posttraining.py`, `scripts/mockup_playback.py`, `scripts/mockup.py`: 공식 평가/재생과 legacy 장면 helper의 구분.
- `notebooks/06_train_external_maps.ipynb`, `07_benchmark_models.ipynb`, `08_simul_mockup.ipynb`: trusted `nb 0.0.10`의 source export만 사용했다. 원시 notebook JSON을 직접 읽거나 수정하지 않았다.
- `tests/test_comm_transport.py`, `tests/test_capability_transport.py`, `tests/test_network_emulation.py`, `tests/test_training_transport_config.py`: 현재 테스트가 확인하는 범위와 빠진 clock 검증.
- 저장 producer의 `training_config.json`과 공식 완료 벤치마크 `identity.json`, `results.jsonl`, `map_episodes.jsonl`: 현재 설정과 실제 전송 카운터.
- 저장소 `AGENTS.md`, 읽기 전용 감사 스킬, `isaac_marl/AGENTS.md`, 프로젝트 scope, decision 및 vendor provenance 문서: 소유권과 실행 범위.

수락 기준은 네 요청 항목의 판정, 모든 FAIL의 코드 줄 근거와 구체적인 재현 조건, 공식 경로와 우회 경로 구분, 운영 파일 무수정, 지정 폴더의 새 보고서 작성으로 정했다.

## 3. 설정이 전달되는 공식 경로: PASS

1. `sim2d/scale_suite.py:21-31`에서 거리 설정을 만들고, `sim2d/iotj_training.py:23-30`이 요청의 transport 필드를 넣는다. `scripts/gpu_first_training.py:25-26`은 이를 그대로 호출한다.
2. `train.py:411-448`이 `transport_json`을 엄격하게 검증한 뒤 `TransportConfig`를 만든다. component 환경과 실제 boolean `comm.enabled=True`가 필요하다. instant 모드와 transport JSON의 혼용은 거부한다.
3. `train.py:478-488`이 `delivery_mode`와 `transport_config`를 `EpisodeMapEnv`에 넘긴다. `sim2d/external_maps.py:195-210`이 kwargs를 유지하고 지도별 거리 변환을 수행한다.
4. `sim2d/research_environments.py:82-84`가 실제 `ComponentMapEnv(**kwargs)`를 생성한다. `env.py`의 base class가 delivery_mode를 직접 파싱하는 구조가 아니다. 자식 클래스가 이를 소비하고, base `step`의 `_sense` 및 `_compute_derived` 호출에서 자식 구현으로 dispatch된다.
5. `ComponentMapEnv.__init__`은 `sim2d/component_maps.py:120-128`에서 설정을 보존한다. `:331-341`은 instant일 때만 belief 전체를 직접 합치고, transport이면 `_transport_share`를 호출한다. `:499-500`은 transport의 planning/observation belief group을 로봇별로 분리한다. `:599-633`의 경로와 관측은 해당 로봇의 belief를 쓴다.
6. 07 셀 `nb07-sec5-code`의 `post.execute`는 `scripts/task154_posttraining.py:205-206`에서 component/transport를 요구한다. 같은 파일 `:65-67`, `:241`은 `train.make_env(cfg, evaluation=True)`를 사용한다.
7. 08 셀 `nb08-sec4-exec`의 `mockup.execute_mockup`은 `scripts/mockup_playback.py:60-70`에서 같은 `post.execute`를 호출한다. GPU backend는 추론만 바꾸고 환경 factory를 바꾸지 않는다.

이 공식 경로에서 설정만 저장하고 모든 MAP_DELTA를 instant로 합치는 우회는 발견되지 않았다. 기존 보고 문자열 문제의 수정도 `sim2d/external_maps.py:216-218`에서 확인했다. 문자열만으로 판정하지 않고 위 실제 호출과 수신 belief 반영 지점을 확인했다.

## 4. 항목 1: 시간 단위와 clock 진행 — FAIL

### 4.1 물리적 초와 grid 시간의 연결이 없다

`sim2d/comm.py:295`의 명시적 계약은 시간은 tick, `rate_bps`는 bits per tick이다. `propagation_delay`와 `ack_timeout`에는 `_s` 접미사가 없으며 실제로 tick 값 그대로 더한다(`:481`, `:532`). 환경의 decision은 `env.py:786-787`에서 `step_count`를 1 올리고, grid 실행은 `:1013`에서 `max_travel_per_decision`번 반복한다. 현재 grid mode에는 초/decision, 초/micro-step, 로봇 m/s를 네트워크와 연결하는 매개변수가 없다. `env.py:713-720`의 `_tick`은 CPU 실행 시간 profiling helper이며 시뮬레이션 clock이 아니다.

SI 단위의 `NetworkProfile`은 별도 소켓 에뮬레이션/비교용이다. `sim2d/network_emulation/profile.py:313-326`은 `tick_seconds`를 정의하고, `:419-432`는 정확히 1.0일 때만 값 복사를 허용한다. 현재 학습 factory는 `NetworkProfile.to_transport_config()`를 호출하지 않고 `TransportConfig`를 직접 만든다. 따라서 NetworkProfile의 1초 가정을 현재 grid micro-step의 1초 정의로 사용할 수 없다. fixture에서는 `tick_seconds=0.1`의 변환이 명시적으로 거부됨을 확인했다.

일반적인 시간 변환이 필요하다면 다음 관계가 필요하지만, 현재 grid 학습 경로에는 이를 적용하는 코드가 없다. 여기서 tau는 tick당 초다.

$$ R_{\mathrm{bits/tick}}=R_{\mathrm{bits/s}}\tau,\qquad d_{\mathrm{tick}}=d_{\mathrm{s}}/\tau,\qquad T_{\mathrm{ACK,tick}}=T_{\mathrm{ACK,s}}/\tau $$

따라서 요청의 `ack_timeout=10.0`은 현재 10초로 검증된 값이 아니라 10 전송 tick이다. `sim2d/external_training.py:127-129`의 준비 기록도 이를 `simulator ticks; rate_bps is bits per tick`이라고 명시한다.

### 4.2 전송 tick은 micro-step과 일대일이 아니다

`sim2d/component_maps.py:265-266`은 `_transport_share` 호출당 clock을 1.0 올린다. 호출 지점은 `_sense_transport`의 사전 `_share`(`:451`)와 derived-state 재계산의 `_share`(`:494`)다.

- 실제로 움직여 sensing할 로봇이 있는 micro-step만 `env.py:1046-1048`에서 `_sense`를 호출한다. 모두 IDLE이거나 움직임이 막히고 모두 ACTIVE이면 해당 micro-step에는 통신이 진행되지 않는다.
- derived-state cache가 유효하면 `env.py:1494-1500`은 재계산을 생략한다. step_count와 통신 backlog는 캐시 무효화 조건이 아니다. IDLE이 계속되면 decision만 증가하고 네트워크는 멈출 수 있다.
- 반대로 dirty 상태나 위치 변경으로 derived를 재계산하면 움직임을 추가로 실행하지 않아도 `component_maps.py:494`에서 전송 tick이 추가된다. 초기 reset도 `env.py:759-761`을 통해 이 경로에 들어간다. 그러므로 5 micro-step decision을 항상 5 전송 tick 또는 고정 초 수로 해석할 수 없다.
- 해상도를 0.4에서 0.2로 바꾸면 같은 이동 상한 2 m가 5에서 10 micro-step이 된다. 모두 이동할 때 전송 라운드 수까지 바뀌지만, rate나 timeout에 공간 해상도/물리 이동 시간 보정은 적용되지 않는다.

재현 조건: 현재 기본 TransportConfig로 1 tick 안에 완료되지 않는 큰 MAP_DELTA를 보낸다. 이후 두 ACTIVE 로봇이 자신 위치를 목표로 선택하고, fault/위치/지도/derived cache가 바뀌지 않는 상태를 유지한다. 이 경우 센싱이 호출되지 않고 캐시도 재계산되지 않으므로 pending 메시지가 대기해도 시계가 증가하지 않는다.

실행한 생성자 없는 메서드 fixture에서는 20,000개 triple의 합성 MAP_DELTA를 현재 기본 rate/queue/MTU/ACK/retry 설정으로 enqueue하고 1 tick 진행했다. 그 뒤 실제 `_execute_grid`를 20회, 각 5 micro-step 실행하고 실제 캐시 판정 메서드를 호출했다. 결과는 `sense_calls=0`, `derived_recomputes=0`, `clock 1.0→1.0`, `undelivered_backlog=1`이었다. 전체 Gym reset/step을 실행한 결과로 확대 해석하지 않는다. base step의 전후 호출과 캐시 조건은 코드로 확인했다(`env.py:797`, `:899-912`, `:1489-1502`).

### 4.3 소수 tick 지연은 0으로 잘리지 않는다: PASS

`sim2d/comm.py:503`의 송신 완료 시각은 부동소수점이며, `:511-512`의 heap도 실수 시각을 그대로 처리한다. propagation delay를 정수 tick으로 내림하는 코드는 없다. 단일 54-byte 메시지는 기본 전송률에서 `0.000432 tick` 후 도착했다. 직전 시각에는 미도착이고 정확한 도착 시각에는 전달됐다.

환경은 한 라운드 끝에서 `advance(clock+1)` 뒤 수신분을 반영하므로, 1 tick보다 빠른 작은 메시지는 같은 통신 라운드 안에 전달된다. 이것이 외형상 즉시 공유처럼 보일 수 있으나, 송신 시간이 0이거나 engine을 우회했다는 뜻은 아니다. 이번 FAIL은 물리 시간 매핑과 clock 진행 조건에 관한 것이다.

## 5. 항목 2: rate, queue, MTU와 belief 반영 — PASS

| 요소 | 실제 코드와 확인 내용 |
|---|---|
| 패킷 크기 | `sim2d/comm.py:346-358`, `:436`: 고정 binary envelope와 compact UTF-8 JSON payload의 실제 byte 길이를 사용한다. 셀 개수를 byte 수로 임의 대체하지 않는다. |
| MTU | `:455-459`: 큰 메시지는 MTU에서 12-byte fragment header를 뺀 payload 크기로 나눈다. 완전한 fragment 집합이 재조립돼야 decode한다(`:542-548`). |
| 대역폭 | `:497-505`: 각 transmitter가 frame당 `8*bytes/rate_bps` 시간을 사용한다. FIFO 대기 및 ACK도 같은 송신기/전송률을 쓴다. |
| 큐 용량 | `:483-500`: 대기 byte 합과 용량을 비교하고 overflow를 기록한다. 현재 송신 중 frame은 대기 용량에서 제외한다는 계약이 `:378`에 있다. |
| 지도 반영 | `sim2d/component_maps.py:260-274`: MAP_DELTA enqueue → advance → apply_delivered → 수신 belief의 UNKNOWN 셀 갱신 순서다. 미도착 payload를 미리 합치지 않는다. |

실제 `_transport_share` 메서드의 작은 fixture에서 기본 1,000,000 bits/tick이면 1라운드 뒤 수신 셀이 1로 바뀌고, rate만 8 bits/tick으로 바꾸면 수신 셀은 UNKNOWN=0, delivered byte는 0, backlog는 1이었다. 같은 메서드에서 전송률이 belief 갱신 시점을 바꾼다는 직접 증거다.

전송 모델은 MAP_DELTA만을 제약한다. `known_failed`는 `component_maps.py:339`에서 성분 전체에 즉시 합치고, KNN 위치/고장 상태와 aux는 `:587-595`에서 현재 상태로 만든다. `global_map`은 살아 있는 belief의 관찰자용 union이고 reward/coverage/termination에 사용된다(`:25-33`, `env.py:876-885`). 이들을 전부 packetized communication이라고 주장하면 안 된다. 실패 지식의 instant 전달은 현재 manifest에도 명시돼 있어 설정 누락 버그와 구분한다.

## 6. 항목 3: 손실과 재전송 — 전제 FAIL, 구조 PASS

`loss_probability=0.0`일 때 `sim2d/comm.py:529-532`의 Bernoulli loss 분기는 발생하지 않는다. 그러나 `:479-481`, `:513-522`는 ACK가 제때 오지 않으면 손실 원인과 관계없이 재전송한다. 큐 overflow, no_route, TTL/forwarding 차단 또는 긴 queue/RTT로 ACK가 늦어지는 경우도 포함한다.

양의 손실률일 때의 구조는 코드로만 확인했다. 각 hop/frame 완료 시 손실을 추첨하고, 마지막 source fragment의 송신 완료 뒤 timeout을 예약한다(`:525-532`). ACK가 도착하면 pending을 제거하고(`:553-554`), 도착하지 않으면 최대 3회 재시도해 최초 전송 포함 최대 4 attempts가 된다(`:517-522`). 완전한 데이터는 `_seen`으로 중복 적용을 막고 중복 데이터에도 ACK를 보낸다(`:556-563`). 이번 감사에서는 양의 loss 설정의 새 실행을 하지 않았다.

실제 저장 증거는 다음과 같다.

- Producer: `runs/active_exploration/iotj_training/20261105_020801_2626ae18e828/training_config.json:50-54`.
- 완료 benchmark: `results/active_exploration/posttraining/20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb/`.
- `identity.json`의 `evaluation_config`는 요청한 rate/delay/loss/queue/MTU/timeout/retries 및 6/20/2 m 설정과 일치한다. status는 COMPLETE, mode는 benchmark다.

| results.jsonl 행 | retry_count | drop_reasons | bytes_generated | bytes_delivered_unique |
|---|---:|---|---:|---:|
| 1 | 227 | no_route=64, retry_exhausted=16 | 6,209,562 | 5,456,984 |
| 2 | 87 | no_route=116, retry_exhausted=29 | 5,297,528 | 4,624,190 |
| 3 | 0 | 없음 | 6,003,138 | 5,256,662 |

이 byte 두 열은 같은 정의가 아니다. generated에는 ACK/frame 비용이 포함되고 unique goodput은 application envelope이므로 두 값의 차이를 손실 byte로 해석하지 않는다(`sim2d/comm.py:460-461`, `:558`, `:563`, `:570-585`). no_route가 원시 결과에 존재하며 재전송 0 가정이 실제 저장 실행에서도 틀렸다는 점만 결론낸다. 모든 과거 실행의 retry 횟수를 조사한 것은 아니다.

구체적 재현: 현재 기본 TransportConfig 그대로 동일 송신자에서 1,400 ASCII 문자 payload 메시지 900개를 시간 0에 enqueue하고 45 tick까지 advance한다. fixture 결과는 최초 overflow 208, 재전송 208, loss drop 0, 고유 전달 900개였다. 합성 트래픽 fixture이며 실제 탐색 workload의 통계로 쓰지 않는다.

재전송이 소진되면 `_sent_upto`가 이미 이동했으므로 해당 delta를 상위 계층이 재공지하지 않는다(`component_maps.py:233-238`, `:262`). 따라서 0 stochastic loss만으로 lossless map synchronization이 보장되지 않는다.

## 7. 항목 4: 공간 단위 변환 — PASS

`sim2d/research_environments.py:57-62`가 한 지도 metadata의 동일한 양의 resolution을 읽는다. `:63-67`에서 통신 거리, `:68-74`에서 센싱과 이동 거리를 모두 그 resolution으로 나눈다. 센싱은 epsilon을 둔 ceil, 이동은 epsilon을 둔 floor, 통신은 float 비율 그대로다.

$$ r_{\mathrm{lidar}}=\left\lceil 6.0/0.4-10^{-9}\right\rceil=15,\qquad L_{\mathrm{decision}}=\left\lfloor 2.0/0.4+10^{-9}\right\rfloor=5,\qquad r_{\mathrm{comm}}=20.0/0.4=50.0 $$

fixture는 실제 함수를 호출해 `(15,5,50.0)`을 얻었고, resolution 0.2에서는 `(30,10,100.0)`을 얻었다. 원래 CommConfig를 replace하므로 기존 셀 단위 값을 다시 나누는 누적 변환도 아니다. 저장 benchmark의 `map_episodes.jsonl:1,3,5`에서도 resolution 0.4, realized sensor 15, travel 5, comm 50을 확인했다.

일반적인 비정수 비율에서 센싱은 최대 1셀 미만 크게, 이동 상한은 최대 1셀 미만 작게 양자화된다. 이 동작은 공식 자체에 드러나며 현재 요청 값은 정확한 정수 셀이다. meter→cell 변환은 공간 변환일 뿐 초나 속도를 만들지 않는다. 시간 쪽 FAIL을 이 공간 변환의 오류로 돌릴 수 없다.

06의 설명 Markdown 일부에는 4.8 m 센싱과 24 m 통신이 적혀 있지만, 현재 options 생성 코드와 확인한 저장 실행은 6.0/20.0 m다. 이는 별도의 설명문 불일치이며 이번 작업에서는 노트북을 수정하지 않았다.

## 8. 발견된 instant 우회: 08 외부 지도 규칙/고장 비교 — FAIL

문제 위치는 `notebooks/08_simul_mockup.ipynb`의 셀 ID `nb08-sec4-rules-code` (index 35), 셀 코드 기준 30-44행이다. trusted nb export의 전체 문서 기준으로는 `notebook08-source.md:879-893`이다. notebook raw JSON 줄 번호와 혼동하지 않는다.

이 셀은 `er.load_checkpoint`로 `_ext_cfg`를 읽지만, `run_external_policy`의 `CoordinatedEnv(...)` 생성자에는 `delivery_mode`와 `transport_config`를 전달하지 않는다. `sim2d/coordination.py:106-113`의 자식 생성자는 kwargs를 그대로 부모로 넘기므로 `sim2d/component_maps.py:120`의 기본값 instant가 적용된다. 따라서 `_ext_cfg.delivery_mode='transport'`, 유효한 transport_json이 있어도 이 함수 내부 환경은 instant다. 코드 AST에서도 실제 생성자 keyword 목록에 두 필드가 없음을 확인했다.

재현 시나리오: 08의 현재 producer 설정을 읽은 뒤 4.3절에서 `run_external_policy`를 한 번 호출한다. 생성 직후 `env.delivery_mode`는 instant, `env.transport_metrics()`는 빈 dict가 된다. 4.3의 규칙 off/A+B와 4.4의 actuator/shutdown 비교는 같은 helper를 재사용한다. 공식 4.1 재생은 이 함수 대신 `mockup.execute_mockup`을 쓰므로 영향 범위를 구분해야 한다.

설명문은 통신 거리만 의도적으로 좁힌다고 적지만 실제로는 지도 전달 방식도 달라진다. 이 helper의 결과를 06/07과 동일 transport 조건의 규칙 단독 효과로 비교할 수 없다. 이번 감사는 이 셀을 실행하지 않았고, 생성자 생략과 상속 기본값으로 동작을 판정했다.

## 9. 추가 수신 생명주기 확인 — UNCERTAIN

현재 transport는 enqueue 때 route를 정하고 packet tuple에 보존한다(`sim2d/comm.py:454`, `:472`). 진행 중인 packet의 도착 처리는 현재 receiver endpoint/status를 다시 확인하지 않고 완료 메시지를 내놓는다(`:524-548`). `component_maps.py:267-274`의 수신 belief 적용에도 shutdown 검사가 없다. 모듈 설명의 SHUTDOWN belief frozen 계약(`:22-23`)과 충돌할 여지가 있다.

재현 조건: propagation_delay=2 tick으로 MAP_DELTA를 전송한 뒤 수신자를 SHUTDOWN으로 바꾸고 다른 로봇의 활동으로 clock을 계속 진행한다. 메서드 fixture에서 수신자의 component를 -1, adjacency를 0으로 바꾼 뒤 clock 3에서 수신 belief가 UNKNOWN→FREE로 바뀌었다. 다만 fixture의 capability/state는 수동 구성한 것으로, 실제 fault injector를 포함한 전체 환경 재현은 실행하지 않았으므로 이 항목은 UNCERTAIN으로 둔다. 이미 송신된 packet이 연결 해제 후 도착하는 것 자체를 모두 잘못이라고 판정한 것은 아니다. 확인할 문제는 전원이 꺼진 수신자의 frozen belief에 계속 쓰는지 여부다.

## 10. 실행 명령과 증거

검증용 스크립트와 모든 캐시는 저장소 밖 `C:/AIMLAB/.tmp/TASK-163-network-profile-20261106/`에만 뒀다. 스크래치는 보존을 보장하지 않으며 핵심 수치와 재현 조건은 위 본문에 기록했다.

| 명령 | 종료와 주요 결과 |
|---|---|
| `git rev-parse HEAD`, `git status --short` (실제 저장소 cwd) | 0. 위 HEAD 및 기존 notebook 변경 확인. add/commit/push는 실행하지 않았다. |
| `orca skills get orca-cli --json`, `orca skills get orchestration --json` | 각각 0. 버전 일치 가이드 확인. 다른 에이전트 생성/통신은 하지 않았다. 최종 완료 통지만 별도로 보낸다. |
| `C:/Users/kylhs/.nb-cli/bin/nb.exe --version` | 0. `nb 0.0.10` |
| `nb.exe read notebooks/06_train_external_maps.ipynb --no-output` 및 동일한 07/08 명령 | 각각 0. stdout을 스크래치의 `notebook06-source.md`, `notebook07-source.md`, `notebook08-source.md`에 저장했다. |
| `C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe -B C:/AIMLAB/.tmp/TASK-163-network-profile-20261106/audit_network_profile.py` | 최종 0. 송신 지연, 실제 map-delivery 메서드, IDLE clock 정지, 기본 설정 overflow/재전송, 거리 변환, profile guard, notebook constructor AST, 파일 무결성 assert 통과. |
| `C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe -B -m pytest -q -p no:cacheprovider --basetemp C:/AIMLAB/.tmp/TASK-163-network-profile-20261106/pytest-temp tests/test_comm_transport.py -k 'single_link_serialized_bytes_and_exact_latency or capacity_limited_fifo_wait_and_overflow or horizon_boundary_requires_complete_reassembly or codec_distinct_kinds_and_canonical_payload'` | 0. `10 passed, 4 deselected in 0.46s`. 소켓이나 environment rollout이 없는 선택 검사다. 양의 loss 설정을 실행하는 검사는 제외했다. |
| `C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe -B C:/AIMLAB/.tmp/TASK-163-network-profile-20261106/inspect_saved.py` | 0. 저장 identity/config 및 results.jsonl 3행의 전송 카운터만 읽었다. 새 평가 결과는 만들지 않았다. |

검증 환경은 `PYTHONDONTWRITEBYTECODE=1`, `NUMBA_NUM_THREADS=2`, `NUMBA_CACHE_DIR`와 `MPLCONFIGDIR`를 위 스크래치로 설정했다. 사용 interpreter는 numpy 2.4.6, pytest 9.1.1, numba 0.67.0이었다.

초기 검사 스크립트는 `NetworkProfile.chain`의 기본 대역폭을 1 Mbps라고 잘못 가정한 assert에서 Python exit 1로 끝났다. 검사용 스크립트에서 `bandwidth_bps=1000000.0`을 명시해 바로잡았으며 운영 파일 변경은 없다. 처음 지정한 project 결정/template 경로 일부가 실제로 없어 현재 존재하는 `docs/research/decision/DECISIONS.md`, `docs/research/template/TASK_LOG.md`를 확인했다. 존재하지 않는 테스트/스크립트 경로에 대한 일부 탐색 rg는 exit 2였고, 실행된 테스트 명령에는 존재하는 경로만 사용했다. 초기 실패 stderr는 스크래치의 `audit-initial-failed.txt`에 보존했다. 보고서 쓰기용 임시 helper도 처음에는 문자열 escaping SyntaxError로 exit 1이었고, 임시 helper만 바로잡은 뒤 새 보고서 쓰기는 exit 0으로 끝났다.

주요 스크래치 증거: `audit_network_profile.py`, `audit-results.json`, `audit-stdout.txt`, `pytest-stdout.txt`, `before-hashes.json`, `before-results-runs-inventory.json`, `nb08-sec4-rules-code.numbered.txt`, `saved-evidence.txt`.

## 11. 무결성, 변경 범위와 미검증 사항

핵심 코드/노트북의 확인한 SHA-256은 다음과 같다.

| 파일 | SHA-256 |
|---|---|
| `sim2d/comm.py` | `561a3a2dbbe9e5e967ae5035e689f8117cc910dfa29872c2d9d5874722f8b7e6` |
| `sim2d/component_maps.py` | `373c2ef86ef5d3acb7bc8dfe7f3d09d5225b9aa83c9e33eca0c8b44ab31557df` |
| `sim2d/research_environments.py` | `a099c8cdee2ef6a33609760ee83708e587da56ae7cbbc35118d0afdca3275210` |
| `env.py` | `94b25431079d0a988f7a41aae610b3c659d7dfd68d117fcd1e215016c706eab3` |
| `train.py` | `fe084608e98b15d90d82aa50158d4df243ffd576c5b318273841f7b5333154b0` |
| `notebooks/06_train_external_maps.ipynb` | `11d717c480ed45ce6db0b6a32f287432b9d33e7df3976344c9828c1ee3877e8e` |
| `notebooks/07_benchmark_models.ipynb` | `079f0904b8850b23be034037588d508cab700e9fa8e3b392f4a057fca6f05ac0` |
| `notebooks/08_simul_mockup.ipynb` | `efb9c442a88477980a6268272c4dbf8b68427401119da5ed48288c8a9a5b7a35` |

원시 저장 증거의 SHA-256:

- 위 benchmark `identity.json`: `b79f187bbe1b449e2d803228ec2c2467cef09656d36f6e454dc24afd2e1a13ef`.
- 위 benchmark `results.jsonl`: `7b344ae1ffa1c4663ce05fbe4dcc29c7ddeb6ded38b5a8e781a3855279ceabbf`.
- 최종 검증 스크립트: `176cd347caaec288523161e308936f7e7bf77d23ae76a3f15e297576e83cd803`.
- `audit-results.json`: `b2f5640fc062f504c90c41cb81b61ddf07196dbdcd4c488f57bfaf2bd39ef0fe`.

이번 쓰기 범위는 이 Markdown 1개와 `docs/research/index/004_TASK_LOG.md`의 신규 append 행이다. 운영 코드나 설정의 호환성 변경은 없다. 외부 `environment/`를 import하거나 실행하지 않아 별도의 vendor-tree 실행 전후 해시는 필요하지 않았다. fixture가 import한 모듈은 프로젝트 소유 root/sim2d 코드다.

물리적 robot/network 시간 보정, 실제 무선 성능, 전체 environment episode의 clock trace, 양의 loss에서의 새 실행, 모든 저장 run의 전수 재평가, 학습 수렴/성능의 인과 영향은 검증하지 않았다. 저장 benchmark의 카운터는 저장된 증거이며 이번 작업에서 동일 episode를 재실행해 재현한 값이 아니다. 08 우회와 시간 정합성 문제는 수정하지 않았으며, 후속 별도 구현 작업의 대상이다.

감사 산출물 수락 기준은 모두 충족했다. 기술적 FAIL을 감사 작업 미완료와 혼동하지 않으며, 작업 색인에는 감사 완료 상태 PASS와 기술 판정 FAIL을 함께 기록한다.

다음 지점에서 설정과 실제 동작이 불일치한다: 08 외부 지도 규칙·고장 비교 helper의 transport 옵션 누락에 따른 instant 실행, decision/micro-step과 독립된 전송 clock 및 미정의된 초 변환, 손실률 0에서도 발생하는 재전송.
