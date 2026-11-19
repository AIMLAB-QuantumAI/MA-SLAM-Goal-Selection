# X3b 2세대 1물결 감사(X3)의 독립 재검증

검증일: 2026-11-18. 대상: `docs/research/audit/20261118_X3_gen2_wave1.md`(이하 X3)의 X301~X313과 8절 미응답 항목. X3 보고서와 `.tmp/x3_audit/`는 읽기만 했고 수정하지 않았다. X3 감사자의 추론을 근거로 삼지 않고, 코드를 직접 읽고 `.tmp/x3b_audit/`의 별도 스크립트로 다시 실행했다. 작업 C 파일(`sim2d_gen2/env.py`, `metrics.py`, `scripts/gen2/eval_suite.py`)과 그 시험은 열지도 실행하지도 않았다.

감사 대상 소스의 SHA-256은 X3 9절 표와 7개 파일 모두 같다(`sha256sum`으로 재계산). 따라서 X3과 같은 판의 코드를 검증했다.

## 1. 요약

X3 13개 항목 판정: **TRUE 12, PARTIAL 1(X302), FALSE 0, UNVERIFIED 0.** 다만 TRUE 중 X305와 X306은 X3의 근거 일부가 실제 영향과 다르다(아래 각 항목의 단서 참고).

새 결함 6건(X3b-01~06): 치명 0, 중대 1, 경미 3, 정보 2.

| 구분 | 치명 | 중대 | 경미 | 정보 |
|---|---:|---:|---:|---:|
| X3 항목(재판정 반영, X302는 범위 축소 후 중대 유지) | 0 | 3 | 6 | 4 |
| 새 결함 X3b | 0 | 1 | 3 | 2 |

작업 C와 학습 전에 반드시 고칠 것(X3 목록에 대한 수정과 추가):

1. **X301 + X3b-01(같은 수정으로 해결):** 벽 수 계산을 끝점 순서에 무관하고 대각 틈을 빠뜨리지 않는 대칭 순회(supercover 등)로 바꾼다. 실제 지도에서 무작위 쌍의 0.8~1.8%가 순서 의존, 최대 3벽(42 dB) 차이였다.
2. **X302(범위 축소):** 반경 50칸과 무손실 등가성은 문제가 아니다. 고쳐야 할 것은 `loss30`의 프레임 길이 보정 손실과 ACK 시간 초과 2초 대 10초의 차이뿐이다.
3. **X305:** 작업 C가 부모의 `_transport_share`를 그대로 쓰면 원판 거리 원 그래프와 링크 모형 그래프의 교집합만 남거나, `set_link_state` 호출 순서에 따라 능력(endpoint) 마스크가 지워진다. 어댑터 순서를 계약으로 고정하고 통합 시험을 둔다.
4. **X3b-02(평가 전 필수):** `r0_cost_utility`(Burgard, 기본 beta=1)는 실측 200결정 중 200결정에서 `r0_nearest`와 목표가 완전히 같았다. 지금 상태로는 별개 기준선이 아니다.

## 2. 재현 명령

프로젝트 루트에서 실행. 모든 파이썬 실행에 `NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 NUMBA_CACHE_DIR=.tmp/x3b_audit/numba`를 적용했고 인터프리터는 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -B`다. 각 실행은 1분 이내였다.

| 스크립트 | 내용 |
|---|---|
| `.tmp/x3b_audit/p_links.py` | X301 최소 사례와 실제 지도 빈도, 대각 누락, X302 링크 측, X303, X304, 무작위화, provenance |
| `.tmp/x3b_audit/p_leak.py` | 대각 벽 누락의 지도별 빈도(X3b-01) |
| `.tmp/x3b_audit/p_transport.py` | X305 서명과 주입, X302 원본 `CommTransport`와의 동일 시나리오 대조, X306 퍼즈, 규약 변형, 같은 시각 멱등성, 시간 경계 |
| `.tmp/x3b_audit/p_order.py` | 홉 재전송 재대기 순서(X3b-03). 같은 호출에서 X3의 `probe.py transport`를 그대로 재실행해 X3 표 재현 |
| `.tmp/x3b_audit/p_base.py FAMILY 4 100` | 전송 모드 로봇 4대, 창 33, 가족 3종 각 100결정, 네 기준선의 마스크·결정성·시계 부작용 |
| `.tmp/x3b_audit/p_burgard.py` | `r0_cost_utility`와 `r0_nearest` 목표 일치율(X3b-02) |
| `.tmp/x3b_audit/p_maps.py` | 집합·분할 이름, 자유 비율 재계산, 구 로더 `train_map_ids` 누설 검사 |
| `.tmp/x3b_audit/p_extra.py` | 거리 경계 비교, 동적 재경로, 경로 중간 단절, 갇힌 로봇 |
| `pytest tests/gen2/test_link_model.py tests/gen2/test_transport.py tests/gen2/test_map_suite.py -q -p no:cacheprovider` | 48 passed |
| `pytest tests/gen2/test_baselines.py -q -p no:cacheprovider -k "not smoke_16"` | 23 passed, 4 deselected |

파이썬 실행은 총 15회다. 그중 1회는 내 퍼즈 스크립트의 난수 상한 오류(`int64` 범위 초과)로 중간에 멈췄고, 스크립트를 고쳐 다시 실행했다. 감사 대상 코드의 오류는 아니다.

## 3. X301~X313 판정

### X301 벽 수의 끝점 순서 의존: TRUE (중대 유지)

- 코드: `sim2d_gen2/link_model.py:136-158`. 쌍마다 `i<j`에 대해 `pos[i]`에서 `pos[j]`로만 Bresenham을 진행하고 결과를 `walls[i,j] = walls[j,i]`로 복사한다. 그래서 행렬은 대칭이지만 로봇 번호를 바꾸면 선이 바뀐다.
- 최소 재현: 3x4 지도, `g[0,1]=-1`. `[[0,0],[2,1]]` 벽 1, `[[2,1],[0,0]]` 벽 0(`p_links.py`). X3 수치와 같다.
- 실제 지도 빈도(새로 측정, 무작위 자유 칸 쌍 3,000개): office `b100000` 48쌍(1.6%) 최대 차 2벽, corridor_office `b410000` 55쌍(1.8%) 최대 2벽, rack_warehouse `b510000` 23쌍(0.8%) 최대 3벽. 기본 `wall_loss_db=14`이면 최대 42 dB 차이다.
- 기존 시험이 잡지 못하는 이유: `tests/gen2/test_link_model.py:10`은 수평 선분이며 순서를 바꾸지 않는다.

### X302 legacy 대조의 비동등: PARTIAL (범위를 줄여 중대 유지)

X3의 세 주장을 나눠 확인했다.

1. **반경 50칸 대 원본 기본 30칸: 주장은 문자 그대로 참이나 비교 대상이 잘못되었다.** `sim2d/comm.py:36`의 `CommConfig.comm_range` 기본값은 30칸이 맞다. 그러나 이 프로젝트의 1세대 연구 설정은 기본값을 쓰지 않는다. `sim2d/scale_suite.py:14-17`은 `comm_range_m=20.`, `sim2d/iotj_training.py:26`은 그 `component_range` 사례를 쓰고, `scripts/task178_acceptance.py:19-20`은 0.4 m/칸 지도에서 "comm_range=50.0 cells"를 수용 조건으로 적는다. 즉 `legacy_equivalent`의 20 m(50칸)는 실제 대조 대상과 같다. 정수 경계도 확인했다: 원본 `dx*dx+dy*dy <= 2500`(`sim2d/comm.py:108`)과 새 `sqrt(.)*0.4 <= 20` 비교를 제곱합 2300~2700인 정수 오프셋 299개에서 대조해 불일치 0이었다(`p_extra.py`).
2. **무손실 등가성: X3의 "rate1e4도 속도만 같으며 그래프 동등성은 없다"는 반증되었다.** 3노드 사슬(0-40-80칸, 1-2만 이웃 아님), 원본 `CommTransport(adjacency, TransportConfig())`와 `RealisticTransport(3, ProtocolConfig('e2e_message_arq'), legacy_equivalent)`에 같은 메시지 5개를 넣었다. 기본 규약(ACK 2초, `etx` 경로)과 `ack_timeout_s=10, routing='hops'` 모두에서 `bytes_generated 6823, bytes_attempted 13646, bytes_received 13646, bytes_delivered_unique 6490`, 지연 `[0.006816, 0.013216, 0.020256, 0.02616, 0.03]`이 원본과 완전히 같았다(`p_transport.py`). 동등성을 깨는 요인은 손실이 있을 때만 작동한다.
3. **손실 모형과 ACK 기본값: TRUE.** `link_model.py:205`는 `per_ref=0.3`을 기준 길이 1500바이트에 두고 `transport.py:268`이 `1-(1-0.3)^(size/1500)`으로 줄인다. 60바이트 프레임(ACK 크기 수준) 0.0142, 100바이트 0.0235, 400바이트 0.0907, 1500바이트 0.3이다. 원본은 `sim2d/comm.py:529`에서 모든 프레임에 0.3을 적용한다. `ProtocolConfig.ack_timeout_s` 기본 2.0(`transport.py:102`) 대 원본 `TransportConfig.ack_timeout` 10.0(`sim2d/comm.py:302`)과 연구 설정 10.0(`sim2d/iotj_training.py:30`)도 다르다. 같은 사슬에서 `loss30`을 시드 1, 2, 3으로 돌리면 원본 종단 재시도 9, 9, 13회(시드 3은 4744바이트만 전달) 대 새 구현 2, 0, 6회(모두 6490바이트 전달)였다.

결론: 고칠 대상은 `loss30` 한 가지다. 원본의 고정 프레임 손실을 재현하는 선택지(예: `per_ref_bytes`를 무시하는 legacy 분기)와 legacy 사다리의 ACK 10초를 명시해야 한다. 반경과 무손실 `legacy_equivalent`, `rate1e4`는 연구 설정과 동등하다고 볼 근거가 있다(단, 시험한 것은 고정 위치 사슬 하나이며 이동·고장 로봇·LOS 조건은 작업 C 통합 후 다시 봐야 한다).

### X303 물리 스칼라 유한성 검증 누락: TRUE (경미)

`link_profiles.py:32-40`의 검증 목록에 `pl0_db`, `tx_power_dbm`, `noise_figure_db`가 없다. `pl0_db=nan`이면 SNR nan, 연결 없음, `tx_power_dbm=inf`이면 SNR inf, 연결 있음으로 오류 없이 진행했다(`p_links.py`).

### X304 그늘 상관이 호출 횟수 기준: TRUE (경미)

`link_model.py:185-192`는 시각이 증가하기만 하면 간격과 무관하게 AR(1) 한 걸음을 간다. 같은 시드에서 호출 간격 1e-6초, 1초, 100초 모두 분산 145.12, lag-1 0.9163으로 같았다. 같은 시드라도 `t=0,1,2`로 부른 경우와 `t=0,2`로 부른 경우 `t=2`의 그늘 값이 달랐다. 파라미터 시트 70행과 96행은 `rho=exp(-0.4/4.5)`를 "한 칸 이동당" 상관으로 정의하므로, 계약이 말하는 "시간 상관"과 시트의 "거리 상관"이 다르다. provenance 문구(`link_profiles.py:58-59`)가 이 선택을 적고 있다는 점도 확인했다. 같은 시각 반복 호출과 위치만 바뀐 같은 시각 호출에서 그늘 값이 변하지 않는 멱등성은 성립했다.

### X305 원본 호출 규약 그대로 대체 불가: TRUE (중대 유지, 근거 일부 수정)

- 생성자: 원본 `(adjacency, config, forwarding_enabled)`, 새 `(num_nodes, protocol, profile, seed)`. 원본 방식 호출은 `TypeError: missing ... 'profile'`. `sim2d/component_maps.py:221`이 원본 방식으로 만든다.
- 인접 행렬만 주입: `adjacency`와 `forwarding_enabled`만 넣고 enqueue하면 `False`, `drop_reasons {'no_route': 1}`. `_route`가 `self._state`가 없으면 속도 0으로 본다(`transport.py:160`).
- **단서:** `advance(now=...)` 키워드는 실제로 `TypeError`지만 원본 호출처는 위치 인자 `transport.advance(self._transport_clock)`(`component_maps.py:266`)를 쓰므로 현재 호출 경로에는 영향이 없다.
- **추가로 확인한 통합 위험(X3이 "능력 마스크 적용 순서"로만 적은 부분의 구체화):** `component_maps.py:243-245`는 매 교환마다 `transport.adjacency`를 `comm_graph`의 거리 원 인접 행렬과 endpoint 마스크의 곱으로 다시 쓴다. 새 `_route`는 `adjacency[u,v]`와 `state.rate_bps[u,v] > 0`을 모두 요구하므로(`transport.py:158-162`), 작업 C가 부모 `_transport_share`를 그대로 두고 `set_link_state`만 추가하면 실제 그래프는 "원판 반경 ∩ 링크 모형"이 된다. 반대로 `set_link_state`를 나중에 부르면 `transport.py:147`이 `adjacency`를 링크 상태로 덮어 endpoint 마스크가 사라진다. 작업 C가 이를 이미 처리했는지는 범위 밖이라 확인하지 못했다.

### X306 큰 정수 왕복 실패: TRUE (경미, 실사용 영향은 사실상 없음)

`decode_compact`의 `shift > 63` 검사(`transport.py:80`) 때문에 70비트 이상이 필요한 좌표가 실패한다. 실측: `2^31, 2^62, 2^63-1, 2^63, 2^64, -(2^63)-1`은 왕복 성공, `2^70`은 `ValueError invalid varint`. X3의 "±2^63 통과, ±2^70 실패"와 맞다. 지도 좌표는 240 미만이므로 실제 경로에는 영향이 없다. 헤더 극값 퍼즈 300개(origin `[0,2^32)`, seq 최대 `2^64-1` 부근, 버전·TTL `[0,65536)`, 셀 0~49개, 좌표 ±2^40)는 모두 왕복 성공했다. MAP_DELTA 외 6종 MessageKind는 모두 COM1 그대로 왕복 성공했다.

### X307 ETX 명칭과 단위: TRUE (정보)

`transport.py:164`의 가중치 `1/(rate*mac_efficiency*success)`는 비트당 기대 공기시간(초/비트)이며, 기대 전송 횟수 ETX가 아니다. 계약(`stage0_gen2_plan_20261118.md` 4.3절 5항)은 "ETX(기대 전송 횟수) 최소 경로"라고 적는다. 모듈 설명(`transport.py:13`)은 실제 식을 적고 있어 문서 내부 불일치는 없다.

### X308 R2 동점 순서가 설명과 다름: TRUE (정적 판정, 경미)

`baselines.py:404`의 `np.lexsort((cand, dist[cand]))`는 거리 우선, 행 우선 인덱스 차선으로 정렬하고, `:413`의 엄격한 `>`는 첫 최댓값을 유지한다. 따라서 점수 동점은 "가까운 후보 우선, 그다음 낮은 인덱스"이고, 모듈 설명 `:18`과 `describe`의 "모든 동점은 낮은 행 우선 칸 인덱스"와 다르다. 결정성은 유지된다(아래 실행에서 같은 상태 반복 호출 불일치 0). 점수는 같고 거리가 다른 수치 반례는 만들지 않았다.

### X309 metrics에 프로필 출처 누락: TRUE (경미)

`transport.py:387-397`의 결과에 프로필 이름, 파라미터, provenance, 규약 이름이 없다(`encoding`만 있다). 추가로 `rate1e4`와 `loss30`은 `profile.name`이 모두 `legacy_equivalent`로 남아 이름만으로는 구별되지 않는다(`p_links.py` 출력 `name_field legacy_equivalent`). 구별 정보는 `provenance['ladder']`에만 있다.

### X310 R0/R2/R3 변형 서술: TRUE (정보, 단 X3b-02로 중대 결함 별도 추가)

- R0 최근접: Yamauchi 로컬 원문(`thesis/raw/Frontier-Based Exploration Using Multiple Robots.md` 2쪽, 187~193행)은 "인접한 경계 칸을 경계 영역으로 묶고 최소 크기(로봇 크기 정도) 이상인 영역만 frontier로 본다", 같은 쪽 203행은 "가장 가까운 접근 가능하고 방문하지 않은 frontier로 이동"이라고 적는다. 코드(`baselines.py:87-100`, `214-221`)는 묶음도 최소 크기 거름도 방문 목록도 없이 칸 단위 최근접이다. `describe`의 편차 서술(`:305`)은 중심점 차이만 적고 **최소 크기 거름과 방문·접근 불가 목록이 빠졌다는 점은 적지 않았다.** `gain_filter`가 1칸짜리 잡음 frontier를 일부 대신 거른다고 추정한다.
- R0 비용-효용: Burgard 로컬 원문(`thesis/raw/Coordinated Multi-Robot Exploration.md` 3쪽, 333~340행)에서 beta=1을 확인했다. 식 (1)(2)와 알고리즘 1의 탐욕 배정 구조는 코드(`baselines.py:354-389`, `126-134`)와 맞다.
- R2: Ericson 원문은 `thesis/raw`에서 찾지 못했다(파일명 검색 결과 없음). 반경이 `local_window//2`이고 33창에서 16, 15창에서 7인 것은 코드 `:393-394`로 확인했다.
- R3: Hu 2020 원문도 `thesis/raw`에서 찾지 못했다. 자기 분할에 후보가 없으면 전체 최근접으로 나오는 대체(`:430-432`)는 코드로 확인했다.

### X311 외부 집합의 계약 예외: TRUE (정보)

`p_maps.py` 재계산: test_external 32장 모두 160x240, 자유 비율 평균 0.044601(최소 0.0162, 최대 0.2546), 자유 칸 최소 621개. 계약의 0.75~0.90과 크게 다르다. 평균 경로 34.9칸은 다시 계산하지 않았다(X3이 독립 BFS로 계산한 값을 확인하지 못함으로 둔다).

### X312 외부 파생 지도의 D 드라이브 미러: TRUE (정보, 맥락 추가)

`D:\AIMLAB\projects\MA-SLAM-Goal-Selection\` 아래에는 `assets/movie`만 있고 `assets/map`은 없다. 맥락: v2 묶음만의 문제가 아니다. 외부 원본 `assets/map/raw`(74 MB)도 C에 있으며, `assets/map/README.md:86`은 "현재 약 90MB 미만 규모로 C 드라이브에서 관리하고 커지는 후속 작업만 D로 미러"라고 프로젝트 차원에서 이미 정했다. 루트 `CLAUDE.md`의 2026-08-26 규칙("외부 원천 데이터는 크기와 무관하게 D")과 이 README 결정이 충돌하므로 v2 묶음은 기존 프로젝트 관행을 따른 것이다. 어느 쪽을 적용할지는 사용자 결정이다. 로더는 `MA_SLAM_SUITE_V2_ROOT` 환경변수로 위치를 바꿀 수 있어 하드코딩 금지 규칙은 지킨다(`map_suite.py:25,31-35`).

### X313 시험의 변이 탐지력: TRUE (경미)

- `tests/gen2/test_link_model.py:33-49`: SNR 계열의 시드 일치, lag-1 상관, 쌍 간 상관만 단언한다. AR(1)의 lag-1 상관은 혁신 분산과 무관하게 rho이므로 혁신 sigma를 두 배로 바꿔도 통과한다고 판단한다. 분산 절대값 단언이 없다.
- `tests/gen2/test_transport.py:189-202`: `app_bytes_in_flight`가 나머지로 정의되므로(`transport.py:396`) 보존식은 대수적으로 항상 성립한다. 다만 마지막 `in_flight==0`과 `:205-215`의 독립 장부 시험이 있어 전면적으로 약하지는 않다. X3 서술과 같다.
- `tests/gen2/test_map_suite.py:118-126`: 표본 최대가 저장 최대 이하인지만 본다. 저장값을 과대 기록해도 통과한다.
- 추가: `tests/gen2/test_baselines.py:159-167`은 beta=0과 beta=50만 시험하고 **기본값 beta=1은 시험하지 않는다.** 그래서 X3b-02를 잡지 못한다. 링크 시험에는 끝점 순서 교환이나 대각 벽 사례가 없다.

## 4. 새 결함

| 번호 | 심각도 | 파일:줄 | 재현 근거 | 영향 | 권장 수정 |
|---|---|---|---|---|---|
| X3b-01 | 경미 | sim2d_gen2/link_model.py:144-157 | `p_links.py`: 벽 `g[0,1]=g[1,0]=-1`, `(0,0)→(1,1)` 벽 0. 6x6 반대각선 벽을 `(0,0)→(5,5)`로 가로질러도 벽 0. `p_leak.py`: 무작위 2,000쌍 중 Bresenham은 0벽인데 선분이 벽 칸을 지나는(4연결 순회, 모서리 접촉 포함) 쌍이 office 2, factory 8, logistics 4, corridor_office 2, rack_warehouse 2, HouseExpo 30(1.5%), MovingAI 1 | 대각으로만 닿은 벽 칸 사이를 8연결 선이 빠져나가 벽을 세지 않는다. 계약(계획서 4.2절 "직선이 지나는 연속한 벽 칸 묶음")과 다르며, 대각 계단 벽이 많은 외부 변환 지도에서 가장 잦다. 모서리 접촉까지 센 내 측정은 상한 추정이다 | X301과 같이 대칭 supercover 순회로 교체. 대각 모서리 사례와 순서 교환 시험 추가 |
| X3b-02 | 중대(평가 전) | sim2d_gen2/baselines.py:32-35, 354-389 | `p_burgard.py`: 로봇 4대, 창 33, 거리 50칸 즉시 공유 환경에서 매 결정마다 두 정책의 `last_targets`를 비교. office 100/100, rack_warehouse 100/100 결정에서 beta=1 비용-효용이 최근접과 완전히 같다. beta=0.01(원문이 성능이 거의 같다고 한 범위의 하한)도 100/100, 97/100. `p_base.py`의 중복 목표 결정 수도 두 정책이 같다(office 1과 1, rack 3과 3) | 효용 감산은 최대 1이고 비용은 정수 칸 거리라 거리 1칸 차이도 감산을 이긴다고 추정한다. 현재 R0 비용-효용은 조율 기준선으로 기능하지 않으며 비교표에 사실상 같은 기준선이 둘 들어간다. `describe`(`:314-315`)는 "조율 효과가 약할 수 있다"고만 적는다 | 비용 정규화(예: 최대 경로 길이 또는 센서 범위로 나눔) 또는 beta를 사전등록에서 조정하는 절차를 확정하고, 기본값에서 두 정책이 달라지는 사례 시험 추가 |
| X3b-03 | 경미 | sim2d_gen2/transport.py:291-295, 238-248 | `p_order.py`: `hop_arq_only`, per_ref 0.4(기준 60바이트), 링크 재시도 5회, 프레임 8개를 같은 시각에 넣으면 시드 0 전달 순서 `[0,3,4,5,6,7,1,2]`, 시드 2 `[1,3,4,7,0,5,6,2]`. `queue_wait_s` 항목 수가 프레임 8개보다 많은 10~13개 | 후퇴가 끝난 재전송 프레임을 `_queue`로 큐 끝에 다시 넣는다. 그래서 순서가 뒤바뀌고, 재시도마다 대기 시간이 한 번 더 기록되며, 재시도 프레임이 넘침 검사로 `overflow` 폐기될 수 있다. 계약은 지수 후퇴만 요구하므로 명시 위반은 아니나 지연·대기 지표의 의미가 바뀐다. 지도 변화분은 같은 칸 값이 바뀌지 않아 믿음 내용 오류는 없다고 추정한다 | 재시도 프레임은 큐 앞(`appendleft`)에 두고 대기 기록과 용량 재검사를 건너뛰거나, 현재 동작을 문서와 지표 정의에 명시 |
| X3b-04 | 경미 | sim2d_gen2/link_model.py:203-205 | `p_links.py`: `replace(get_profile('legacy_equivalent'), name='legacy_copy')`는 99칸에서 연결, per 1.2e-107. 무작위화한 legacy는 이름이 유지되어 60칸에서 단절 | legacy의 반경 차단과 고정 손실이 프로필 이름 문자열로만 켜진다. 이름을 바꾼 사본은 무한 반경 무손실 링크가 된다. 같은 분기가 단절 링크의 `per_ref`도 1 대신 legacy 값으로 덮는다(현재 영향 없음) | `legacy_range_m` 같은 명시 필드로 분기하고, 사다리 이름도 `profile.name`에 반영(X309와 함께) |
| X3b-05 | 정보 | sim2d_gen2/transport.py:250-271 | `inspect.getsource(RealisticTransport)`에 `propagation_delay`가 없음(`p_transport.py` 출력 False). 원본은 `sim2d/comm.py:532`에서 사용 | 원본 `TransportConfig.propagation_delay`를 0이 아닌 값으로 쓴 설정은 재현할 수 없다. 현재 연구 설정은 0이므로(`iotj_training.py:29`) 지금 차이는 없다 | 미지원임을 문서에 적거나 링크 상태에 전파 지연 항 추가 |
| X3b-06 | 정보 | sim2d_gen2/transport.py:42, 49 | `p_transport.py`: 셀 값이 `np.int64`이면 `TypeError: Object of type int64 is not JSON serializable`, 페이로드 `None`이면 `TypeError`(ValueError 아님) | `encode_compact`가 먼저 JSON 부호화를 하므로 49행의 `np.integer` 허용 분기는 도달하지 않는다. 원본 환경은 파이썬 정수 목록을 보내므로 현재 경로에는 영향 없다 | 헤더 필드만 따로 묶어 JSON 선부호화를 없애거나, 허용 범위를 문서와 맞춤 |

## 5. X3 8절 미응답 항목에 대한 답

| X3 8절 항목 | 이번 답 |
|---|---|
| 작업 C 통합 | 여전히 범위 밖. 다만 X305에 부모 `_transport_share`와의 교집합·덮어쓰기 위험을 구체적으로 적었다 |
| Yamauchi, Ericson, Hu 원문 대조 | Yamauchi는 로컬 원문을 찾아 확인했다(X310). 최소 영역 크기 거름과 방문 목록이 코드와 `describe`에 없다. Ericson, Hu는 `thesis/raw`에 없어 확인하지 못했다 |
| 2대보다 큰 팀 실행 | 전송 모드(`delivery_mode='transport'`) 로봇 4대, 창 33, 반경 50칸으로 office, corridor_office, rack_warehouse 각 100결정 실행. 네 정책 모두 마스크 위반 0, 같은 상태 반복 호출 불일치 0, `act()` 호출로 전송 시계가 움직인 횟수 0, 로봇 자기 칸이 자기 계획 지도에서 자유가 아닌 경우 0. 16대 실행은 하지 않았다 |
| 모든 MessageKind와 헤더 극값 퍼즈 | 6종 비MAP_DELTA 왕복 성공, MAP_DELTA 헤더 극값 300개 성공(X306). 잘린 바이너리 퍼즈는 하지 않았다 |
| 동적 재경로 | `p_extra.py`: 0-1만 이웃이고 2가 고립된 상태에서 0→2 전송 후 0.5초에 사슬 0-1-2를 열면 `e2e_message_arq`는 종단 재시도 1회로 전달, `hop_arq_only`는 `no_route` 1회로 미전달. 경로 중간 단절 후 복구에서도 `e2e`는 `link_down` 1회 뒤 전달, `hop_arq_only`는 226바이트 폐기. X3 서술과 맞다 |
| 완전히 갇힌 활성 로봇 | 믿음 지도에서 사방이 벽인 로봇은 허용 행동이 중앙 1개뿐이었고 네 정책 모두 그 행동(112)을 반환했다 |
| R2 점수 동점의 수치 반례 | 만들지 않았다. 코드 정적 판정으로 X308 TRUE |
| 장기 메모리 | `_sizes`, `_live`, `_acked`, `_submitted`, 실패 메시지의 `_parts`는 삭제되지 않고 메시지 수에 비례해 늘어난다. 원본 환경은 `reset`마다 전송 객체를 버린다(`component_maps.py:187`)는 것을 확인했으므로 증가는 에피소드 단위로 제한된다고 추정한다. Gen2Env가 같은지는 확인하지 못했다 |
| README 방·문 수, 통로 폭 분위수, 전체 Jaccard, BSP 평균 경로 | 다시 계산하지 않았다 |
| 웹 라이선스 | 확인하지 못했다 |
| 합성·미보정 표기 | 7개 프로필 모두 `measured=False`(`p_links.py`). `metrics` 누락은 X309 |

## 6. 지도 로더 누설 재확인

- 집합과 구 분할 이름 대응: train_v2→`train` 300, val_v2→`validation` 30, test_id→`test_id` 100, test_family→`test_family` 60, test_external→`test_external` 32. `catalog.json`에는 외부 32장이 없다.
- 구 로더 `sim2d.map_sources_industrial.load_catalog(v2 묶음)` 후 `train_map_ids(cat, team_size=16)`는 300개, 모두 train_v2였다. 구 로더는 `validation`, `test_id`, `test_family`를 보류 분할로 취급한다(`map_sources_industrial.py:90-91`). 구 로더의 기본 지도 루트는 v2 묶음을 가리키지 않는다.
- 새 로더 `map_suite.load_map`의 기본 허용 집합은 `train_v2`, `val_v2`(`map_suite.py:27`)라서 **학습 샘플러가 기본값을 쓰면 검증 지도가 학습 후보에 섞일 수 있다.** 현재 학습 호출자는 작업 C 이후에 생기므로 확인하지 못했다. 학습 경로에서는 `allowed_sets=('train_v2',)`를 명시하도록 권한다(X3 6절과 같은 지적).
- 자유 비율 재계산 평균은 suite_stats와 다섯 집합 모두 일치했다(train_v2 0.852866, val_v2 0.853177, test_id 0.853152, test_family 0.835697, test_external 0.044601).

## 7. 확인하지 못한 것

- 작업 C 파일과 그 시험, Gen2Env의 시계·이동·어댑터 동작.
- 16대 기준선 실행, 보류 지도 에피소드, 학습 성능.
- Ericson 2025, Hu 2020 원문(로컬 `thesis/raw`에 없음).
- X3b-01의 정확한 빈도: 내 비교 순회는 모서리 접촉도 벽으로 세므로 상한 추정이다. 그리고 4연결 순회가 벽 묶음을 더 잘게 나누는 경우가 있어 "Bresenham이 더 적게 셈"(지도별 9~30%) 수치는 결함 크기로 쓰지 않았다.
- X3b-02의 원인: 비용 단위가 지배한다는 것은 추정이며, 비용을 정규화했을 때 두 정책이 갈라지는지는 실행하지 않았다.
- X3b-03이 실제 16대 실험의 지연 지표를 얼마나 바꾸는지.
- 외부 집합 평균 경로 34.9칸의 재계산.

## 8. 변경 범위

쓰기는 이 파일과 `.tmp/x3b_audit/`(스크립트와 Numba 캐시)뿐이다. X3 보고서와 `.tmp/x3_audit/`는 수정하지 않았다(X3의 `probe.py transport`를 실행만 했고, Numba 캐시 경로는 `.tmp/x3b_audit/numba`로 돌렸다). 프로젝트 구현·데이터·시험 파일은 수정하지 않았다. `.tmp`는 git ignore 대상이다.

종료 시점 확인: 감사 대상 7개 파일의 SHA-256 앞 12자리가 시작 시점과 같았다(`89c2de86fac0`, `93f47f189825`, `562f24f4c140`, `9150bf794e5a`, `8ae73a52ca98`, `58293f7f13e4`, `68b63495cac6`). `git status --short` 비교에서 이번 작업으로 새로 생긴 추적 대상 경로는 이 보고서 하나다. 같은 기간에 병행 작업자가 만든 `docs/research/proposal/20261118_experiment_spec_reference.md`가 새로 보였으나 이 감사의 산출물이 아니다.
