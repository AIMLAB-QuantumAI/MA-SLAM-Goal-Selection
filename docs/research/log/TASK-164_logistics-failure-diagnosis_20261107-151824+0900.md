# TASK-164 logistics 실패의 playback 진단

## 1. 판정과 작업 신원

작업 상태는 **PASS**다. 요청한 두 playback을 새 폴더에서 완료하고 네 가지 질문을 trace로 검증했다. **직접 확인된 실패 양상은 정책의 반복 목표, 일부 로봇의 교착, 나머지 로봇의 짧은 주기 왕복이다. 지속적인 재전송이나 미전달 backlog가 coverage 정체를 유지했다는 설명은 관측과 맞지 않는다.** 다만 통신 설정을 바꾼 대조 실험을 수행하지 않았으므로, 일시적인 지연이 이후 궤적에 미친 영향까지 없다고 단정하지 않는다.

- 날짜: 2026-11-07, Asia/Seoul. 작업 시작: 15:18:24+09:00.
- 작성자: Codex, Orca worker `task_6a044d9c4cb5`, dispatch `ctx_17d5a493a7d0`.
- 실제 저장소: `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`.
- 기준 HEAD: `29dde78272edc921b7f0a7a8268b53a7b7ca40cb`.
- Orca 시작 작업트리에는 이 중첩 저장소가 없어 실제 저장소를 사용했다.
- producer: `runs/active_exploration/iotj_training/20261105_020801_2626ae18e828`, 학습 seed 7, checkpoint `best`.
- 실행 방법: 기존 `scripts/task154_posttraining.py::execute`, `mode='playback'`, `split='validation'`, `seeds=(20000,)`, `max_steps=1200`, `policy='trained'` 및 `'local_frontier'`. 모델 추론은 원래 adapter의 CPU 경로다. GPU 재학습이나 추가 학습은 실행하지 않았다.
- 사전 변경: task index와 notebooks 05/07의 기존 수정, TASK-162/163의 기존 미추적 보고서가 있었다. 이를 보존했다.
- 사용자 지정 단수 `docs/research/log/`에 이 보고서를 유일한 primary log로 둔다. 일반 규칙의 복수 `logs/`에 중복 문서를 만들지 않는다. 기존 `TASK-164` CPU 감사와 구별하도록 색인 ID는 `TASK-164-LOGISTICS`를 사용한다.

사전 수락 기준은 동일 지도와 spawn, 동일 best checkpoint 및 전체 평가 설정, 양 정책의 완전한 decision trace, 네 질문의 수치 근거, 재평가 10분 이내 종료, 운영 코드·노트북·기존 runs/results 보존이다. 모두 충족했다. 인과적 무관성의 증명은 이번 관측 비교의 수락 기준에 포함하지 않는다.

## 2. 새 산출물과 재현 확인

아래 경로는 저장소 루트 기준이다.

| 약칭 | 새 평가 폴더 | 정책 | 소요 시간 |
| --- | --- | --- | ---: |
| T | `results/active_exploration/posttraining/20261107T061955_e0d6d35b455f40e9a7d46e774e0ae95b/` | trained_greedy | 315.687초 |
| F | `results/active_exploration/posttraining/20261107T061918_e53f1ef3735d4116932c6b959bb6cbe5/` | local_frontier | 38.656초 |
| A | `results/active_exploration/posttraining/TASK164_diagnosis_20261107T151824/` | 실행·분석 증거 | 재평가 전체 359.656초 |

전체 재평가 subprocess에 590초 timeout을 설정했다. 종료 코드 0, timeout=false로 완료했다. 운영 adapter를 변경하지 않았으며 `movie_root`를 지정하지 않아 GIF나 외부 movie 폴더를 만들지 않았다. 분석은 이후 저장 trace만 읽었다.

두 평가의 `map_episodes.jsonl` 첫 reset은 selection seed 20000, spawn seed 1635134918, 지도 `synthetic_logistics__n016_b21000`, 지도 SHA-256 `07660b6425066c769ab237c10ef84646a7440b7446d90947342f5209bb83b84f`로 같다. 전체 source_map, 초기 로봇 위치, 초기 occupancy도 동일하다. 지도는 160×240 raster, 셀당 0.4 m, 평가 대상 FREE 31,184셀의 합성 검증 지도다. 실제 건물이나 물리 로봇 결과가 아니다.

| 지표 | T | F |
| --- | ---: | ---: |
| 초기 coverage | 14.430477% | 14.430477% |
| decisions | 1200 | 56 |
| 최종 coverage | 76.946511% | 95.177014% |
| 관측된 평가 FREE 셀 | 23,995 | 29,680 |
| collision, 거부된 이동 시도 | 27,023 | 55 |
| invalid goals | 0 | 0 |
| reward, 로봇 평균 누적값 | -1092.9276418224908 | 237.20417637587525 |
| terminated / truncated | false / true | true / false |

기존 TASK-162의 T benchmark `20261105T130047_ab84cbf877154e23bcd3910d2e092cff`와 F benchmark `20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb`의 seed 20000 행에 대해 steps, coverage, collisions, invalid_goals, reward, terminated, truncated를 재비교했다. 위 값은 모두 정확히 일치한다. 근거는 A의 `analysis-summary.json` 각 정책 `benchmark_reproduction`이다.

Trace 정의: `positions_xy[d]`, `coverage[d]`, `information[d]`는 decision d 직후 상태이고 index 0은 reset이다. `goals_xy[d-1]`, `step_collisions[d-1]`는 decision d의 제안 목표와 거부 시도 횟수다. 좌표는 x가 오른쪽, y가 아래쪽인 셀 좌표다. 목표는 제안값이며 목표 도착을 뜻하지 않는다. 위치 간 직선은 decision 경계의 연결로 실제 micro-step 경로나 물리 궤적을 뜻하지 않는다(`scripts/task154_posttraining.py:255-302`).

## 3. 질문 1: 몰려서 정지하는가, 움직여도 발견하지 못하는가

**두 현상이 함께 나타난다. 4대는 고정되고 12대는 작은 위치 집합을 반복 방문한다. 팀 전체가 멈춘 것은 아니다.**

| decision | T coverage | F coverage |
| ---: | ---: | ---: |
| 10 | 43.605695% | 50.894690% |
| 20 | 51.606593% | 68.342740% |
| 25 | 54.402899% | 75.298230% |
| 40 | 59.973063% | 87.993843% |
| 56 | 64.193176% | 95.177014%, 성공 종료 |
| 100 | 70.975500% | 종료 |
| 157 | 76.924064% | 종료 |
| 158 | 76.946511% | 종료 |
| 159–1200 | 76.946511%, 증가 0 | 종료 |

T의 마지막 coverage 증가는 decision 158이다. 이후 1042 decisions, 전체 예산의 86.8333%에서 새로운 평가 FREE 셀이 한 개도 늘지 않았다. 이 기간 모든 decision에 12대의 경계 위치가 바뀌었고, 경계 이동은 총 12,504 agent-decisions였다. 자기 위치를 목표로 선택한 횟수는 0이다. 따라서 단순한 전원 IDLE 실패가 아니다.

| 로봇 ID | 반복 시작 경계 | 위치 반복의 최소 주기 | 좌표 근거 |
| --- | ---: | ---: | --- |
| 6, 9 | 67 | 1, 고정 | 각각 `(63,18)`, `(64,17)` |
| 0, 2 | 97 | 1, 고정 | 각각 `(47,92)`, `(48,91)` |
| 7 | 3 | 2 | `(220,87)` ↔ `(215,87)` |
| 1 | 104 | 2 | `(89,90)` ↔ `(84,90)` |
| 4 | 106 | 2 | `(87,90)` ↔ `(82,90)` |
| 10, 12 | 106 | 2 | 10: `(88,90)` ↔ `(90,87)`; 12: `(86,90)` ↔ `(90,89)` |
| 13 | 154 | 2 | `(204,58)` ↔ `(209,58)` |
| 3, 5, 8, 14 | 각각 153,155,156,160 | 4 | 3/5/14는 위상만 다른 `(208,17)→(213,17)→(212,21)→(208,22)` 순환; 8은 인접한 4개 위치 순환 |
| 11, 15 | 각각 154,157 | 6 | 위상만 다른 `(206,17)→(211,17)→(210,21)→(208,24)→(203,24)→(203,19)` 순환 |

주기는 마지막 일부 구간만 맞춰 추정한 값이 아니다. 각 시작 경계부터 decision 1200까지 해당 간격의 위치 배열 전체를 비교했다. 팀 위치 전체도 decision 160부터 12-decision 주기를 유지하고, 제안 목표 전체는 decision 161부터 12-decision 주기를 유지한다. 이는 관측한 고정 checkpoint의 결정적 재생에서의 주기이며 다른 seed의 보편적 성질로 확대하지 않는다.

공간적으로도 여러 작은 집단이 형성된다. decision 1200에서 로봇 1/4/10/12는 `(89,90)/(87,90)/(88,90)/(86,90)`에 모이고, 3/5/8/11/14/15는 x=203–213, y=17–22의 작은 상자 안에 있다. 0/2와 6/9는 각각 대각선으로 인접한 고정 쌍이다. 이들은 지도 전체의 한 점으로 몰린 것이 아니라, 여러 구역의 교착과 순환에 갇혔다.

목표도 반복된다. decision 1200의 0/2 목표는 `(63,92)/(64,92)`, 6/9 목표는 `(77,34)/(77,33)`으로 현재 위치와 다르지만 경계 위치는 위 표처럼 고정이다. 1/4는 모두 `(92,86)`, 10/12는 모두 `(78,92)`를 제안한다. decision 56에는 3/5/8/11의 제안 목표가 모두 `(163,4)`였다. 이 사실은 분산된 목표 할당의 실패를 시사하지만, 제안 목표 중복 자체를 실제 충돌과 동일시하지 않는다.

근거: T `playback.json`의 위 index, A `trained_greedy-agents.csv`, `cycle-and-network-detail.json:trained_greedy.agent_periods`, `crosschecks-stdout.txt`. 정지한 로봇별 충돌 원인 코드는 이 trace에 없으므로 특정 상대가 길을 막았다는 개별 인과까지 판정하지 않는다.

## 4. 질문 2: collision은 언제 집중되는가

collision은 `env.py:1012-1032`가 각 micro-step의 움직이려던 제안 중 거부된 수를 더한 값이다. 물리 접촉 횟수나 충돌한 고유 로봇 쌍 수가 아니다. 한 로봇이 한 decision에서 여러 번 집계될 수 있다.

| T decision 구간 | coverage 증가, percentage points | collision 합계 | decision당 평균 |
| --- | ---: | ---: | ---: |
| 1–10 | 29.175218 | 0 | 0 |
| 11–25 | 10.797204 | 62 | 4.1333 |
| 26–56 | 9.790277 | 64 | 2.0645 |
| 57–100 | 6.782324 | 1117 | 25.3864 |
| 101–158 | 5.971011 | 1814 | 31.2759 |
| 159–1200 | 0 | 23,966 | 23.0000 |

**초반보다 정체 구간에 집중된다.** 정체 이후 1042 decisions의 거부 시도가 전체의 88.6874%다. decision 159–1200은 홀수 decision에서 24회, 짝수 decision에서 22회로 각각 521번 반복된다. 반복 궤적과 반복 거부가 함께 유지된다.

같은 첫 56 decisions에서 T는 126회, F는 55회다. F는 decision 1–25에서 collision이 0이고 26–56에서 55회만 발생한다. 따라서 단순히 T가 오래 실행되어 합계만 큰 문제가 아니며, 후기에는 단위 decision당 거부율도 높다. 반대로 첫 56회 비교의 차이 126 대 55만으로 1200회 실패 전체를 설명하지도 않는다.

근거: A의 두 `*-decisions.csv`에서 `collisions` 열을 구간별 합산했다. 저장 helper가 collision subtype과 로봇별 거부 원인을 남기지 않아 벽/로봇/동적 장애물별 빈도와 개별 상대 ID는 관측할 수 없다. `sim2d/kernels.py:219-241`의 여러 거부 사유가 존재한다는 코드 사실과 실제 subtype 집계를 구분한다.

## 5. 질문 3: 통신 이벤트와 정체가 시간적으로 일치하는가

**decision 단위 관측이 가능하다.** adapter는 `_information`으로 매 decision의 transport 객체를 저장하고, `CommTransport.metrics()`는 누적 카운터와 `drop_reasons`의 복사본을 반환한다(`scripts/task154_posttraining.py:143-146,271-275`, `sim2d/comm.py:569-585`). 인접 decision의 차이로 이벤트 발생 decision을 계산했다. packet별 종류·송신자·수신자·정확한 transport tick은 trace에 없으며, decision을 초 단위로 해석하지 않는다.

### 5.1 T: 혼잡은 decision 79–81에 한정되고 82에 해소된다

| decision 직후 | coverage | retry 누적 | overflow 누적 | 미전달 메시지 | 미확인 ACK | 대기 byte |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 78 | 66.999102% | 0 | 0 | 0 | 0 | 0 |
| 79 | 67.024756% | 0 | 0 | 90 | 95 | 1,447,002 |
| 80 | 67.024756% | 0 | 0 | 38 | 109 | 225,862 |
| 81 | 67.104926% | 106 | 71 | 24 | 58 | 397,760 |
| 82 | 67.380708% | 106 | 71 | 0 | 0 | 0 |
| 158 | 76.946511% | 106 | 71 | 0 | 0 | 0 |
| 159–1200 | 76.946511% | 106, 증가 없음 | 71, 증가 없음 | 0 | 0 | 0 |

전체 trace에서 retry 증가 106회와 overflow 증가 71회는 모두 decision 81에 기록됐다. no_route, retry_exhausted, stochastic loss는 reset부터 종료까지 모두 0이다. 대기 byte는 여러 송신기의 합이므로 decision 79의 합계가 단일 송신기 용량 1,000,000 byte보다 큰 것은 그 자체로 용량 위반이 아니다.

일시적인 정체는 실제로 있다. 79→80에서 coverage가 같고 데이터 backlog가 있다. 그러나 82에는 완전히 비고, 이후 마지막 증가 158까지 coverage가 9.565803 percentage points 더 오른다. 장기 정체는 마지막 retry 증가에서 78 decisions 뒤인 159에 시작한다. 159–1200에는 generated/delivered byte와 radio_active_ticks까지 전부 그대로이며, 이미 82부터 데이터·ACK·큐 backlog가 0이다. 따라서 pending 데이터가 쌓여 장기 정체를 지속시켰다는 증거는 없다.

정책의 실패 징후는 혼잡보다 먼저 나타난다. 로봇 7은 decision 3부터 왕복하고, 6/9는 67부터 고정된다. 두 시점에는 retry/drop/backlog가 전부 0이다. decision 56에서도 T는 F보다 coverage가 30.983838 percentage points 낮은데 T의 통신 카운터와 backlog는 모두 0이다.

### 5.2 F: 더 많은 retry와 no_route가 있어도 계속 탐색한다

- retry 증가: decision 19에 132, 20에 47, 23/25/26에 각각 16, 합계 227회.
- no_route 증가: decision 22/23/25/26에 각각 16, 합계 64회.
- retry_exhausted 증가: decision 27에 4, 28에 12, 합계 16회.
- 미전달 backlog는 decision 18에 337, 19에 181이며 20부터 종료까지 0이다.
- decision 27/28의 coverage는 각각 77.074782%/78.915469%다. 이후에도 모든 decision에서 coverage가 증가해 56에 95.177014%를 달성한다.

TASK-163이 인용한 `20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb`는 **성공한 local_frontier benchmark**다. 그 episode의 retry/no_route 수치를 실패한 trained_greedy의 값으로 옮겨 쓰면 안 된다.

또한 **no_route나 retry_exhausted가 있다고 해서 MAP_DELTA의 영구 미전달이 확인되는 것은 아니다.** `_send`는 데이터와 ACK에 공통으로 no_route를 기록하고(`sim2d/comm.py:451-464`), 데이터를 고유 수신 처리한 다음 ACK를 따로 보낸다(`:550-563`). 미확인 pending은 timeout 소진 때도 제거되지 않는다(`:513-522`). 반면 `undelivered_backlog`는 non-ACK submitted에서 seen을 뺀 개수다(`:443-449,556-558,581-582`). F의 종료값은 미전달 0, 미확인 ACK 16이다. 즉 이번 재생에서는 모든 제출 데이터 key가 수신됐지만 송신 측 확인이 남았다. ACK 장애와 데이터 미수신을 구별해야 한다. 개별 no_route 이벤트가 ACK인지 데이터인지 분류할 packet trace는 없다.

## 6. 질문 4: local_frontier에는 왜 56 decisions면 충분한가

**같은 이동·센싱 한도를 새 구역 발견에 사용하고, 초기 간섭이 작으며, T처럼 짧은 순환에 고정되지 않았기 때문이다.** 이는 trace에 나타난 동작 설명이며 학습 손실이나 optimizer의 원인을 알아냈다는 뜻은 아니다.

F는 56개 decision 모두 coverage가 증가한다. 로봇별 경계 위치는 51–57개로 다양하고, 로봇 7은 reset 포함 57개 경계 위치가 전부 다르다. T의 같은 로봇은 1201개 경계를 통틀어 위치가 5개뿐이다. F의 로봇 7은 decision 20에 `(204,48)`, 27에 `(226,35)`, 28에 `(226,30)`, 56에 `(233,57)`로 진행한다. T는 동일 로봇이 `(220,87)`과 `(215,87)`만 왕복한다.

목표 분산의 구체적 비교도 다음과 같다.

- decision 20의 F 목표는 로봇 0 `(183,108)`, 4 `(202,154)`, 7 `(207,46)`, 15 `(41,4)` 등 서로 다른 구역에 있고 16대의 제안 목표가 모두 다르다. T는 같은 시점에 1/2가 `(57,110)`, 5/14가 `(91,5)`를 중복 제안한다.
- decision 56의 T는 3/5/8/11이 `(163,4)`를 함께 제안하고, 북동 구역의 군집과 여러 고정/순환 집단으로 이어진다. F는 최종 경계 위치가 x=49–233, y=31–154에 걸쳐 분포하며 남동쪽까지 도달한다. T의 최종 경계 위치 y 범위는 17–92로 제한된다. 경계 위치 범위가 센싱된 전체 영역과 같다는 뜻은 아니다.
- 초기 25 decisions에서 F의 중복 목표 쌍 합계는 7, T는 33이다. 한 decision에서 같은 좌표를 제안한 로봇 k대는 k(k−1)/2쌍으로 센다. 이는 서로 다른 시점의 중복을 합한 기술 통계다.
- 첫 56 decisions에서 로봇 간 경계 거리 5셀 미만인 쌍은 F가 decision당 평균 1.7143, T가 3.8036이다. 5셀=2 m는 이 분석의 근접도 기준이며 충돌 반경이나 물리 접촉 판정이 아니다. 이 구간 실제 거부 시도는 F 55회, T 126회다.

**목표 중복만으로 결과를 설명하지 않는다.** 첫 56 decisions 전체의 중복 목표 쌍은 오히려 F 134, T 88이다. F도 마지막 구역에 모일 때 목표가 겹치지만 coverage는 계속 증가하고 거부 시도는 적다. decision 20의 목표 간 평균 거리도 F 93.272셀, T 94.106셀로 비슷하다. 따라서 단순한 전역 분산 거리나 중복 횟수보다, 제안한 경로가 새로운 영역으로 이어지는지와 근접 집단에서 빠져나오는지가 구분되는 관측이다.

F의 규칙은 제공된 local observation과 동일 mask에서 인접 UNKNOWN 수와 알려진 FREE 경로 거리를 이용한다(`scripts/posttraining_frontier.py:27-78`). 실제 trace는 그 규칙이 이번 지도에서 새 구역을 연속 발견했다는 결과를 보인다. 전역 최적 탐색, 모든 지도에서의 우월성, 특정 논문 알고리즘의 충실한 재현을 뜻하지 않는다.

## 7. 근거 파일, 실행 명령과 검증

A 아래 주요 파일은 다음과 같다.

- `reevaluate.py`, `execution-command.json`, `execution-result.json`, `evaluation-stdout.txt`, `evaluation-stderr.txt`: stock playback 호출, 환경 변수와 590초 제한, 종료 0의 증거.
- `analyze.py`, `analysis-summary.json`, `analysis-stdout.txt`, `analysis-stderr.txt`: 구간별 coverage/collision/통신 증가분과 기존 benchmark 대조.
- `trained_greedy-decisions.csv`, `local_frontier-decisions.csv`: decision 0을 포함한 모든 경계의 coverage, 통신 카운터, 이동한 로봇 수, 목표 중복과 근접도.
- `trained_greedy-agents.csv`, `local_frontier-agents.csv`: decision·agent별 이전 위치, 목표, 이후 위치. 예를 들어 T 로봇 7의 decision 159/160은 agent CSV의 해당 decision/agent 열로 직접 조회할 수 있다.
- 두 `*-compact-trace.json`: 원본에서 누적 `queue_wait_ticks` 및 `end_to_end_latency_ticks` 배열만 제외한 분석 사본. 원본 playback은 변경하지 않았다.
- `cycle-and-network-detail.json`, `detail-stdout.txt`, `crosschecks-stdout.txt`: 모든 주기 시작점, 상세 좌표, backlog가 남은 decision 목록, 초기 occupancy 일치 확인.
- `protected-before-sha256.json`, `protected-after-sha256.json`, `existing-before-inventory.json`, `integrity.json`, `final-verification.json`: 보존 검사.

기존 helper는 각 decision에 성장하는 latency/wait 배열을 반복 저장한다. 그 결과 T 원본 `playback.json`은 1,740,636,036 byte, F는 91,949,096 byte다. 이는 trace 기록 형식의 비용이며 새로운 학습이나 10분 초과 실행이 아니다. 사용자 지정 새 results 경로에만 원본을 보존했다.

| 명령 또는 확인 | 종료와 결과 |
| --- | --- |
| `orca skills get orchestration`, `orca skills get orca-cli` | 각각 0. 위임 규칙을 확인했다. 보조 에이전트는 생성하지 않았다. |
| `git status --short`, `git rev-parse HEAD` | 0. 사전 변경 및 위 HEAD를 확인했다. |
| `C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe -B results/active_exploration/posttraining/TASK164_diagnosis_20261107T151824/reevaluate.py` | 0. 내부 child 두 평가를 총 359.656초에 완료. |
| `C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe -B results/active_exploration/posttraining/TASK164_diagnosis_20261107T151824/analyze.py` | 초기 1, 수정 후 0. 최초 실패는 진단 스크립트의 numpy int64 JSON 직렬화였고 이 신규 분석 파일만 수정했다. 초기 stdout/stderr를 `analysis-initial-*.txt`에 보존했다. 평가를 재실행하지 않았다. |
| 저장 compact trace를 읽은 상세 주기/통신 및 crosscheck Python stdin 명령 | 각각 0. 결과는 위 detail/crosscheck 파일이다. 환경이나 모델을 다시 실행하지 않았다. |
| `C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe -B results/active_exploration/posttraining/TASK164_diagnosis_20261107T151824/verify_final.py` | 0. 보존, 평가 동일 조건, CSV/trace 집계, 주기와 보고서 수락 기준 검사. 상세는 `final-verification.json`. |

사용한 주요 환경 변수는 `PYTHONDONTWRITEBYTECODE=1`, `NUMBA_NUM_THREADS=2`, `OMP_NUM_THREADS=2`, `MKL_NUM_THREADS=2`, `PYTHONHASHSEED=0`, `MPLBACKEND=Agg`다. numba와 matplotlib 캐시는 A의 새 `cache/` 아래로 지정했다. CPU torch intra/inter-op thread는 2/1이다. 외부 `environment/`의 파일이나 모듈은 사용하지 않고 프로젝트 소유 root/sim2d runtime과 읽기 전용 NPZ 지도를 사용했다.

원시 trace SHA-256:

- T: `168602149cd6cee4598434a3a94e42950597692c9727c08981d504aea675ed4e`.
- F: `d62c8c2c8b39e6bf6725c027f9b7d541a08f2946905a239f0edfe10c52362bd9`.
- best checkpoint, producer 및 두 평가 snapshot 공통: `0940798f53046fd3c95373cc63eac709d80e049f4bdfd59f9735ed5d1cbc0655`.
- producer config: `81c1e8c86c514b54b54ed142d92f5de0e3d008c310d1d1fc618e2eafc08a058a`.
- map manifest: `a1b2b35eb5d5532c0ad11eb4ba76945732c331b5b2e226e678d4e18e59e7fade`.
- stock `task154_posttraining.py`: `22915375b92b3047db790f1ac55c6e5029eee06f9fb900be4a9137a7eea8f466`.

106개 보호 파일의 SHA-256이 평가 전후 동일하다. 기존 runs 파일 375개와 results 파일 709개는 크기·수정시각 및 존재 여부가 모두 보존됐다. 보호 파일에는 root/sim2d/scripts의 Python 소스, 노트북, 해당 producer 전체 파일, 두 기존 benchmark 전체 파일이 포함된다. 기존 runs 전체의 모든 byte를 전수 해시했다는 뜻은 아니다. 변경은 새 평가 폴더 2개, 신규 분석 폴더 A, 이 보고서, task index의 신규 append 행뿐이다. add/commit/push와 운영 코드 수정은 수행하지 않았다.

그래프와 공간 비교는 저장 후 직접 열어 확인했다.

![[projects/MA-SLAM-Goal-Selection/results/active_exploration/posttraining/TASK164_diagnosis_20261107T151824/paired-curves.png]]

위 그림은 coverage, decision별 거부 시도, 누적 retry를 동일한 decision 축에서 비교한다. F의 선은 성공한 decision 56에서 끝난다.

![[projects/MA-SLAM-Goal-Selection/results/active_exploration/posttraining/TASK164_diagnosis_20261107T151824/paired-positions.png]]

위 그림의 회색은 UNKNOWN, 흰색은 알려진 FREE, 검정은 알려진 장애물이다. 선은 경계 위치 연결이며 실제 벽 통과나 물리 궤적의 증거로 해석하지 않는다. 군집의 중첩 라벨은 3절의 개별 좌표 표와 agent CSV로 확인한다.

## 8. 인과 해석의 한계와 최종 결론

확인한 사실은 다음과 같다. 실패한 T에서는 4대 고정과 12대의 주기 순환이 발생했고, 장기 coverage 정체 구간에 반복 거부 시도가 집중됐다. 중요한 정책 실패 징후가 혼잡 전에 시작됐고, T의 혼잡은 82에 해소됐다. 성공한 F에는 오히려 더 많은 retry와 no_route가 있었다. 따라서 이번 결과는 **정책/탐색 전략의 교착과 순환을 주된 설명으로 강하게 지지하며, 지속 통신 혼잡이나 최종 미전달을 실패 원인으로 삼는 설명을 지지하지 않는다.**

그러나 두 정책의 궤적이 달라지면 통신 그래프와 트래픽도 달라진다. 동일 설정의 두 정책 비교는 통신 원인만을 조작한 실험이 아니다. T의 decision 79–81 지연이 이후 일부 로봇의 관측과 결정 경로를 바꿨는지, 또는 완전한 무지연 공유에서도 동일 궤적과 실패가 생기는지는 확인하지 않았다. 개별 belief/관측/마스크 변화, packet 종류별 trace, micro-step 충돌 사유와 학습 시 손실·gradient 원인도 이번 산출물에 없다. 따라서 관측된 직접 실패 기제와 엄밀한 인과적 무관성은 구분한다. 이를 구분하려면 같은 best checkpoint·지도·spawn을 유지한 통신 조건 대조가 별도로 필요하며 이번에는 실행하지 않았다.

이번 범위로는 원인을 특정할 수 없다 - 이유: 정책의 교착과 주기 탐색은 직접 확인했고 지속 혼잡설은 지지되지 않지만, 통신 조건을 바꾼 동일 정책 대조가 없어 일시적 지연의 경로 의존적 영향을 완전히 배제할 수 없다.
