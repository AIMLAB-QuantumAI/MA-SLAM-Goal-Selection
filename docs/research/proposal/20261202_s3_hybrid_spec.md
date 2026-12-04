# S3 하이브리드 설계 명세 v3.1 (2026-12-03)

## 0. 상태와 범위

- 상태는 **명세 v3.1**이다. v3는 A-I3 구현 감사(`32f9148`)와 train 서브 GHz 진단(`3c2743b`)을 바탕으로 큐 관문, 포기 조건과 RTT 관측을 개정했다. v3.1은 후속 train 진단과 연구 책임자 승인에 따라 TCP 포기 기준을 전송 시도와 맞췄다. 17절은 A-S3 명세 감사에 대한 v2 이력이다.
- 하이브리드는 Gen.3.7에 속한다. 팔 소스 동결은 v3 구현 감사와 진단 뒤에 진행한다.

| A-I3 지적 | v3 대응 |
|---|---|
| BLOCKER-1 공유 채널 | 10.1절의 큐 관문과 10.3절의 직렬화 식에 같은 국소 경쟁 수를 적용한다 |
| BLOCKER-1 출발지 프레임 잔류 | 10.2절의 출발지 처리 조건을 만족할 때만 포기한다 |
| BLOCKER-1 RTT 표본 고갈 | 10.3절의 메시지별 재전송 하한으로 정상 ACK를 기다릴 시간을 확보한다 |
| MAJOR-1, MINOR-1~4 | 도구 수정 `6db1bb0`에 반영됐다 |
| MINOR-5~8 | 직접 모드 정렬과 MTU 검사, 수신 위치 복사본, 발행 후보가 있는 쌍의 큐 지연 집계, `cluttered_degraded` 접근 시험을 반영한다. 실제 행 고정 입력 재생성은 소스 동결 단계에 둔다 |
- 짝 문서: 사전등록 `docs/research/proposal/20261202_s3_prereg.md`, 사양 `docs/research/proposal/20261202_s3_prereg.json`.
- 설계 원안: `outputs/gen3/p1_protocol_20261201/followup_20261201/L4_hybrid_design.md` 4절(설계 A, B), 5절(공통 규약), 6절(위험). 이 명세는 원안의 B를 주 구조로, A를 두 모드 모두의 메시지 관리로 결합한다(S1 결과 문서 5절의 사전 규칙 "H4 지지 → 설계 A 구현").
- 근거 표기: [저장] 저장된 원시 행이나 문서에서 다시 계산한 값, [코드] 현재 코드의 행 번호, [산술] 인코더나 식으로 계산한 값, [시운전] 이번 시운전 값(판정에 쓰지 않음).

## 1. 요약

하이브리드 정책 이름은 `hybrid_rah`(Regime-Adaptive Hybrid)다. 로봇마다 자기가 아는 값만으로 국소 부하 비 ρ̂를 계산하고, ρ̂가 크면 **중계 모드**(기존 Relay+syncb: 1홉 이웃 중계, 묶음 상한, 중복과 삼각 억제, 이웃 근처 우선, 영역 요약), 작으면 **직접 모드**(자기 칸을 같은 성분의 모든 구성원에게 직접 보내되 확인 장부로 잃은 칸을 다시 보내고 영역 요약으로 이미 아는 칸을 빼는 방식)로 동작한다. 두 모드 모두 설계 A의 메시지 관리(이웃별 창, 정지 상한, 적응 타이머, 보류 시간 분리)를 쓴다. 전송은 `tcp_like`로 고정하며 설정은 P1 TCP형 기준선과 같다. 하이브리드는 자기 연결의 전송 상태를 읽고 자기 메시지를 포기하는 **교차 계층 공유 정책**이다(4절).

| 모듈 | 입력 | 출력 | 근거 |
|---|---|---|---|
| B1 전송 고정 | 조건의 규약 이름과 매개변수 | `tcp_like`, `tcp_initial_rto_s` 1.0, 나머지 기본값 | P1 rate1e4에서 TCP형 위 제안 0.818과 e2e 위 0.810이 구별되지 않음, 보통 조건에서 TCP형 = 현행 |
| B2 국소 부하 비 ρ̂ | 자기 링크 행 속도, 성분 구성원(I0), 무전 상수(MAC 효율, 반송파 감지 범위), 자기 센서 반경, 팀 규모, 인코더 | 로봇별 ρ̂(마이크로스텝마다) | S1 v3 사전 산술 ρ(사전등록 4.4절)의 국소판 |
| B3 모드 판정 | ρ̂, 직전 모드, 전환 시각 | 로봇별 모드 R 또는 D | 히스테리시스(문턱 0.25 / 0.125)와 체류 30초 |
| R 중계 모드 | 자기 지식 로그, 이웃 목록, 확인 장부, 영역 요약 | 1홉 이웃에게 지도 메시지와 요약 | Relay+syncb(`share.py` 579~628행) |
| B4 직접 모드 | 자기 센싱 로그, 성분 구성원, 확인 장부, 영역 요약 | 성분 구성원에게 다중 홉 지도 메시지와 요약 | all_pairs의 영구 폐기(현행 33%, TCP형 14%) 제거 |
| B5 장부 통합 | 두 모드의 확인과 요약 | 공유 장부 `has`, 모드별 대기 목록 | 모드 전환과 혼합 모드의 일관성 |
| A1 이웃별 창과 늦은 묶음 | 대기 목록, 미결 목록, TCP 창, 자기 큐 | 서로 겹치지 않는 칸 묶음 최대 W개 | 창 1에 의한 정지(H4) |
| A2 정지 상한 | 미결 메시지의 나이, T_stall | `transport.abandon(key)`와 되감기 | E0 H4: 포기 15초가 123초보다 6.26결정 빠름 |
| A3 적응 타이머 | 자기 연결의 RTT 추정(SRTT, RTTVAR) | 쌍별 T_stall | 속도 제한에서 가짜 포기 방지 |
| A5 보류 시간 분리 | T_stall | 삼각 억제 보류 시간 | 규약 ACK 시간과의 교란 제거 |

설계 A의 선제 중복(원안 A4)은 넣지 않는다. 생성 바이트가 약 1.4~2배가 되어 G3 (c) 바이트 문턱 1.20(사전등록 7.5절)과 충돌한다.

## 2. 출발점과 설계 요구

### 2.1 확인된 사실

| 출처 | 사실 |
|---|---|
| S1 G1-S(`20261201_s1_results.md` 2절) | `sub_ghz_lowrate`에서 Relay+prio(e2e)는 현행 대비 0.865 [0.816, 0.916], TCP형 대비 0.989 [0.934, 1.050], DDS형 대비 0.941 [0.885, 1.004]. 시드 0~2 보조 분석의 TCP형 대비 구간 [0.950, 1.040]으로 5% 우위가 배제됨. TCP형 자체가 현행 대비 0.875 |
| S1 G1-N(같은 문서 3절) | 24칸 중 23칸 비열등, `sub_ghz_lowrate` R1의 TCP형 대비 1.006 [0.923, 1.102] 미입증 |
| E0(같은 문서 5절) | 기준 효과 a4 - a0 -6.33 [-14.87, +2.20] 재현 안 됨. H4 지지: b2 - b1(포기 15초 대 123초) -6.26 [-10.77, -1.76], b2 - b3 -6.01 [-11.41, -0.62], 검열 0. H5(억제 대기) 미결. 묶인 중복 억제 구성 b5 - b4 -13.54, 우선순위 b0 - b5 -20.58 |
| P1(사전등록 S1 v3 4.9절 표) | rate1e4: 제안 대 현행 0.810, TCP형 0.800, DDS형 0.828. loss30: TCP형 대 현행 0.836, 제안 0.909, TCP형 위 제안 0.921(`20261201_p1_protocol_results.md`) |

### 2.2 저장된 행의 재계산(설계 근거로만 쓴다, 판정과 무관)

E0 팔별 평균(train_v2 공장 18장 x 정책 2 x 시드 {0, 1}, 팔마다 72 에피소드, `outputs/gen3/s1_20261201/e0_*`) [저장]:

| 팔 | 설정 | 평균 D95 | 생성 응용 바이트 | 영구 폐기 비율 | 평균 지연 |
|---|---|---|---|---|---|
| a0 | all_pairs, e2e ACK 10초, 재시도 3 | 66.1 | 2.40 MB | 0.334 | 5.3초 |
| a2 | all_pairs, e2e ACK 2초, 재시도 19 | 55.1 | 1.77 MB | 0.169 | 2.5초 |
| a4 | all_pairs, `tcp_like`(TCP형) | 59.7 | 2.20 MB | 0.142 | 16.1초 |
| a7 | all_pairs, `tcp_like`, 혼잡 창 사실상 없음 | 58.7 | 1.93 MB | 0.163 | 4.5초 |
| b1 | Relay+prio, `tcp_like`, 포기 100초 | 64.2 | 1.39 MB | 0.011 | 1.9초 |
| b2 | Relay+prio, `tcp_like`, 포기 10초 | 58.0 | 1.84 MB | 0.074 | 0.6초 |

읽는 법(탐색적): (1) 손실 30%에서 TCP형의 지수 후퇴는 평균 지연을 16.1초로 늘린다. 고정 2초 재시도(a2)는 지연 2.5초, D95 55.1이다. (2) all_pairs는 폐기된 묶음을 다시 보내지 않아 현행 33%, TCP형 14%의 바이트가 영구 폐기된다. (3) 중계는 포기를 짧게 하면(b2) 빨라진다. 이 셋이 직접 모드의 확인 장부(B4)와 정지 상한(A2)의 근거다.

조건별 생성 응용 바이트(현행 대비 비, 정책 풀링) [저장]: S1(val_v2, 시드 {0, 1})과 P1(val_v2, 시드 0) 행에서. rate1e4 현행은 `outputs/gen3/diag_d1d2_20261124`의 compact 단위(시드 0)다.

| 조건 | 현행 | Relay+prio | Relay+syncb | 비(Relay+prio / 현행) |
|---|---|---|---|---|
| rate1e4 | 3.12 MB | 3.03 MB | 2.87 MB | 0.97 |
| `sub_ghz_lowrate` | 5.08 MB | 2.84 MB | 2.74 MB | 0.56 |
| loss30 | 2.64 MB | 1.48 MB | (없음) | 0.56 |
| rate1e5 | 1.83 MB | 4.77 MB | (없음) | 2.61 |
| `cluttered_degraded` | 1.11 MB | 2.42 MB | 2.39 MB | 2.17 |
| `wifi24_office` | 2.71 MB | 8.22 MB | 7.98 MB | 3.03 |
| `wifi5_office` | 1.98 MB | 5.16 MB | (없음) | 2.61 |

중계는 용량 제한 조건에서는 바이트가 같거나 적지만, 나머지 조건에서는 2.2~3.0배다. 그래서 바이트 문턱 1.20을 지키려면 비제한 조건에서 직접 모드여야 한다.

`sub_ghz_lowrate`의 진단값 [저장, S1 행 120개씩 평균]: 평균 성분 수는 모든 팔에서 1.00(모두 연결)이다. Relay+prio(e2e)는 받은 칸 중 중복 비율 0.72, 평균 지연 14.4초, 삼각 억제 보류 시간 2초(e2e ACK 2초에서 파생)이고, Relay+syncb는 0.71, 17.2초다. 현행과 TCP형은 중복 비율 0.31, 0.26이지만 평균 지연이 113초, 76초다. 중계는 지연이 짧은 대신 같은 칸을 여러 이웃에게서 받는다. 보류 시간이 평균 지연보다 훨씬 짧아 억제된 칸이 다시 중계될 수 있다는 점이 A5(보류 시간 분리)의 근거다(중복 중 삼각 억제 대체로 생긴 몫은 계측하지 않았다, 미확인).

### 2.3 설계 요구

| 번호 | 요구 | 담당 |
|---|---|---|
| Q1 | 용량 제한 조건(rate1e4, `sub_ghz_lowrate`)에서 중계 모드 | B2, B3, R |
| Q2 | 비제한 조건(rate1e5, `cluttered_degraded`, `wifi24_office`, `wifi5_office`)에서 생성 바이트를 현행 수준으로 | B4 |
| Q3 | 손실 조건(loss30)에서 영구 폐기와 지수 후퇴 정지 제거 | B4, A2, A3 |
| Q4 | `sub_ghz_lowrate`에서 TCP형보다 빠르게: 적응 RTO(B1), 중복 억제 유지(A5), 영역 요약 | B1, R, A5 |
| Q5 | 어느 조건에서도 음의 기여 없음: 모드 오분류의 비용을 제한 | B3, B5 |
| Q6 | 공통 계약(C1, C2, C4, C9, C10)과 정보 구조 I0 준수 | 12절 |

## 3. 전체 구조와 호출 순서

정책은 `Gen3Env`가 t = 0과 매 마이크로스텝 끝에 부르는 `enqueue(env, comm_state, t_s)` 안에서만 메시지를 낸다(계약 C1). 한 번의 `enqueue`는 다음 순서로 동작한다.

1. 자기 센싱 칸 흡수: `env._own_log[i]`의 새 항목을 지식 로그 `know[i]`(출처 i)와 직접 모드 원천 목록에 넣는다.
2. 위치 수신 복사본이 필요한 정보 조건이면 복사본을 갱신한다. 로봇마다 경쟁 수와 ρ̂를 계산하고 모드 상태 기계를 진행한다.
3. 두 모드의 미결 지도 메시지를 정산한다. `done`은 확인하고 `exhausted`는 되감는다. `pending`의 제출 나이가 T_stall에 이르면 전송 계층에 포기 가능 여부를 확인한다. TCP는 10.2절의 재전송과 ACK 대기 조건까지 적용한다. 포기에 성공하면 되감는다.
4. R 모드는 1홉 이웃에게(7절), D 모드는 성분 구성원에게(8절) A1 규칙으로 보낸다.
5. 각 모드의 대상에게 블록 요약을 보낸다. 새 연결이나 새 구성원에 대해 보내고, 이후에는 20결정마다 아는 칸이 늘었을 때 보낸다. 관문이 닫히면 다음 시점에 재시도한다.

콜백(`accept_map`, `on_delivered`, `on_other`)은 장부만 바꾸고 메시지를 내거나 포기하지 않는다. `on_delivered`는 받은 칸을 `know[수신자]`에 넣고 `has[(수신자, 송신자)]`에 그 메시지의 모든 칸을 넣는다(기존 중복 억제 규칙, `share.py` 318~324행). `on_other`는 블록 요약을 `has`에 합친다(`share.py` 611~628행). `accept_map`은 기본값 True다.

## 4. B1 전송 고정

- 규약 `tcp_like`, 인코딩 compact, 큐 `fifo`, 경로 비용 `etx`(기대 공기시간), `tcp_initial_rto_s` 1.0(사다리 프로필의 `LEGACY_LIKE_OVERRIDES` 10초를 덮어씀, `sim2d_gen3/experiment/levels.py` 34~37행). 나머지는 `ProtocolConfig` 기본값(최소 RTO 1초, 최대 60초, 포기 100초, 초기 창 10 MSS, `transport.py` 443~451행). 이 설정은 S1, P1의 TCP형 기준선(`tcp` 팔)과 같다.
- 하이브리드의 공통 `ProtocolConfig`는 P1 TCP형 설정을 쓴다. 설계 A는 자기 연결의 국소 전송 상태(`rtt_estimate`, `tcp_connection(i, j).admits`, `queued_bytes(i)`)와 무전 설정을 읽어 메시지별 포기와 RTO 하한을 제어한다. 이 하한은 10.3절의 고정식이다. 결과 해석에서는 이 교차 계층 제어를 밝힌다.
- 가드: 공유 정책 x 규약 가드(`levels.check_share_protocol`, `levels._validate`와 CLI가 같은 함수, C2)에서 `hybrid_rah`는 (1) 종단 확인이 있는 규약(`ACKED_PROTOCOLS`: `e2e_message_arq`, `fragment_selective_repeat`, `tcp_like`)만 허용하고(확인이 없는 규약의 낙관 모드는 장부를 무의미하게 만든다), (2) **compact 인코딩만 허용한다**(ρ̂의 메시지 크기 120 B와 직접 모드의 1프레임 맞춤이 모두 `encode_compact`를 전제한다). S3는 `tcp_like`만 쓴다. 다른 확인 규약에서는 A3가 정적 타이머로 대신한다(10.3절). S2에서 하이브리드를 T1(e2e) 행에 올릴 때 이 경로를 쓴다(16절 쟁점 2).

## 5. B2 국소 부하 비 ρ̂

### 5.1 정의

ρ̂는 "지금 이 로봇이 직접 모드로 자기 칸을 모든 구성원에게 보낸다면 자기 경쟁 영역이 내야 할 비트 수 대 채널 용량"의 국소 추정이다. 현재 모드의 실제 부하가 아니라 **직접 모드의 가상 부하**이므로, 모드를 바꿔도 ρ̂가 바뀌지 않아 되먹임 진동이 없다.

ρ̂_i(t) = n̂_dom,i(t) x 8 x F̂_i(t) x (S_msg(c) + S_ack) / Δt / (r̂_i(t) x η), Δt = 마이크로스텝 길이 `micro_step_s` = 1초(S1 판정기 `load_ratio`의 `step_s`와 같은 항, `benchmark_s1_judge.py` 96행)

| 항 | 정의 | 출처(로봇 i가 아는 값) |
|---|---|---|
| c | 2R + 1, R = 자기 센서 반경(칸) = 15, c = 31 | 자기 센서 설정(`env.lidar_radius`) |
| S_msg(c), S_ack | c칸 compact 지도 메시지와 그 ACK의 인코딩 바이트: 120, 60 [산술] | 인코더(`benchmark_s1_judge.message_sizes`와 같은 함수) |
| F̂_i | 같은 성분 구성원 수 - 1 | 성분 소속(I0, `comm_state.component_id`) |
| r̂_i | 현재 이웃 j(인접하고 속도 > 0)에 대한 `rate_bps[i, j]`의 중앙값. 이웃이 없으면 정의하지 않음 | 자기 링크 행(`wire_state.rate_bps[i]`) |
| η | MAC 효율 | 자기 무전 설정(`link_profile.mac_efficiency`) |
| n̂_dom,i | 반송파 감지 범위 cs = 0이면 1(자기 무전기). cs ≥ 지도 대각선이면 팀 규모 N. 그 사이면 1 + (같은 성분에서 거리 ≤ cs인 다른 구성원 수) | 자기 무전 설정(`link_profile.cs_range_m`), 지도 크기, 팀 규모, 구성원 위치(I0) |

위치를 쓰지 않는 조건에서는 같은 성분 전원을 경쟁 수의 상한으로 쓴다. 위치 수신이 불완전하면 자기 수신 복사본을 쓰고, 거리를 모르는 성분 구성원은 잠재 경쟁자로 센다.

읽지 않는 것: 다른 로봇의 링크 행(i 행 밖의 `rate_bps`, `adjacency`), 다른 로봇의 믿음과 정책 사전, 다른 출발지의 전송 결과. 시험 `test_rah_rho_hat_uses_local_information_only`가 막는다.

S1 v3 사전 산술 ρ와의 관계: F̂ = 15(모두 연결), r̂ = 속도표의 가장 빠른 속도, n̂_dom = S1의 영역 규칙이면 ρ̂ = ρ_lo다. 시험 `test_rah_rho_hat_matches_designation_arithmetic`가 7개 조건 모두에서 이 등식을 확인한다(사전등록 7.2절의 지정 근거와 하이브리드의 실행 시 판정이 같은 산술에서 나온다).

### 5.2 조건별 값 [산술]

K = 8 x (120 + 60) = 1,440비트, Δt = 1초. ρ̂ = n̂_dom x F̂ x 1,440 / (1 x r̂ x η).

| 조건 | n̂_dom | r̂ x η | F̂ = 1 | F̂ = 2 | F̂ = 3 | F̂ = 15 |
|---|---|---|---|---|---|---|
| rate1e4 | 1 | 1e4 | 0.144 | 0.288 | 0.432 | 2.160 |
| rate1e5 | 1 | 1e5 | 0.014 | 0.029 | 0.043 | 0.216 |
| loss30 | 1 | 1e6 | 0.001 | 0.003 | 0.004 | 0.022 |
| `sub_ghz_lowrate` | 16 | 0.15e6 x 0.6 ~ 0.30e6 x 0.6 | 0.128~0.256 | 0.256~0.512 | 0.384~0.768 | 1.92~3.84 |
| `cluttered_degraded` | ≤ F̂ + 1 | ≥ 6.5e6 x 0.45 | ≤ 0.001 | ≤ 0.003 | ≤ 0.006 | ≤ 0.118 |
| `wifi24_office` | 16 | ≥ 6.5e6 x 0.55 | ≤ 0.006 | ≤ 0.013 | ≤ 0.019 | ≤ 0.097 |
| `wifi5_office` | 16 | ≥ 6.5e6 x 0.55 | ≤ 0.006 | ≤ 0.013 | ≤ 0.019 | ≤ 0.097 |

비제한 조건의 최댓값은 rate1e5의 0.216(16대가 한 성분일 때)이고, 제한 조건은 F̂ ≥ 2에서 0.256 이상이다. 문턱 0.25는 이 틈 안에 있다(6절).

### 5.3 적용 범위와 한계(감사 MAJOR 1)

- ρ̂는 실제 채널 혼잡의 측정이 아니라 **7개 고정 합성 프로필의 무전 상수와 성분 크기에서 나오는 정적 분류**에 가깝다. 띠 근사(c = 31)와 인코더 크기는 S1의 사전 지정과 같은 값이며, `LinkProfile.mac_efficiency`, `cs_range_m` 정적 상수를 읽는다.
- 틈이 좁다: 위쪽 여유는 0.25 대 0.256(2.4%), 아래쪽은 0.216 대 0.25(15.7%)다. `sub_ghz_lowrate`의 F̂ = 1 빠른 속도 값 0.128과 θ_lo = 0.125의 틈은 0.003이다. 팀 규모가 19대 이상(F̂ ≥ 18)이면 rate1e5가 0.259로 R 모드에 들어가고, 링크 속도 무작위화(`link_profiles.py` 153~164행의 `randomize(spread=0.2)`)로 속도가 0.8배가 되면 rate1e5의 16대 성분이 0.270으로 오분류된다. S3 평가는 7개 고정 프로필, 16대, 센서 반경 15칸에 한정하며 보지 않은 중간 속도와 규모로 일반화하지 않는다(사전등록 14절).
- `cluttered_degraded`의 n̂_dom은 I0에서 위치를 아는 같은 성분 구성원만 센다. 전송 계층의 실제 경합(`transport.py` 838~840행, 감지 범위 안의 모든 송신자)과 다르다. 이 조건의 ρ̂는 상한 계산에서도 0.118 이하라 모드 판정에는 영향이 없다.

## 6. B3 모드 판정

- 상태: 로봇별 모드 m_i ∈ {R, D}와 마지막 전환 시각 s_i.
- 시작: 첫 `enqueue`(t = 0)에서 ρ̂_i가 정의되고 ≥ θ_hi이면 R, 아니면 D. s_i = 0.
- 매 `enqueue`: ρ̂_i가 정의되지 않으면(이웃 없음) 그대로 둔다. t - s_i < T_dwell이면 그대로 둔다. m_i = D이고 ρ̂_i ≥ θ_hi이면 R로, m_i = R이고 ρ̂_i ≤ θ_lo이면 D로 바꾸고 s_i = t. 그 밖은 그대로.
- 값(고정, 조정하지 않음): θ_hi = 0.25, θ_lo = 0.125, T_dwell = 30초(6결정).
- 값의 근거: (1) 5.2절 표에서 θ_hi = 0.25는 비제한 조건의 최댓값 0.216과 제한 조건의 F̂ = 2 값 0.256~0.288 사이에 있다. (2) θ_lo = θ_hi / 2는 rate1e4의 F̂ = 1 값 0.144와 `sub_ghz_lowrate`의 F̂ = 1 값 0.128보다 작아, 제한 조건에서 성분이 둘로 줄어도 R을 유지한다. (3) T_dwell은 성분 변화가 잦은 rate1e4(평균 성분 수 4.0, [저장])에서 전환 빈도를 결정 6개당 한 번 이하로 묶는다. 문턱을 조정 격자에 넣지 않는 이유는 ρ̂가 조건과 성분 크기에서 결정되는 산술이고, 틈이 사전에 계산되어 있어 train_v2 자료로 고를 정보가 없기 때문이다.
- 강제 옵션 `mode_lock` ∈ {`auto`, `relay`, `direct`}: 기본 `auto`. `relay`, `direct`는 기술 통계용 고정 모드 팔(사전등록 4절의 HR, HD)에만 쓴다.
- 시운전(사전등록 12절, 판정에 쓰지 않음): 기존 all_pairs 에피소드(train_v2 2장, 조건마다 2 에피소드)에서 이 상태 기계를 돌린 R 모드 로봇-초 비율은 rate1e4 0.981, `sub_ghz_lowrate` 1.000, 나머지 다섯 조건 0이었고 ρ̂ 최댓값은 5.2절 표와 같았다.

## 7. 중계 모드(R)

- 기반: `SyncBlockPolicy`(= Relay+syncb, `share.py` 579~628행)의 선택 규칙을 그대로 쓴다: 1홉 이웃 j마다 지식 로그의 대기 위치 중 (a) `has[(i, j)]`에 있는 칸은 대기에서 지움, (b) 삼각 억제(출처 A와 j가 서로 이웃으로 추정되고 보류 시간 안이면 이번에는 빼기), (c) 상한 K = 400칸, 이웃 근처 40칸 우선, 그다음 최근 칸. 블록 요약 B = 16, 주기 20결정, 새 연결이면 즉시.
- 바뀌는 것(설계 A, 10절): 이웃별 미결 1개 대신 최대 W개(A1), 보낼 때의 늦은 묶음 관문(A1), 정지 상한과 포기(A2, A3), 보류 시간(A5).
- 입력: `know[i]`, `pending_R[(i, j)]`, `has[(i, j)]`, 1홉 이웃(`wire_state.adjacency[i]`와 끝점 능력), 위치(I0), 자기 링크 거리.
- 출력: `MAP_DELTA` 메시지(compact, 메타 없음, `direct=False`), 요약 `PLAN` 메시지. 공유 기록 `stats.sent`.
- 요약 송신 능력: 송신자는 끝점과 내보내기, 수신자는 끝점(기존 `SyncRelayPolicy`, `share.py` 559행과 같은 규칙). 계약 C4의 제어 메시지 규칙(양 끝점)보다 엄격하므로 계약을 지킨다.
- 설계 A를 끈 경우(`design_a = False`)의 중계 모드는 `neighbor_relay_syncb`를 `tcp_like` 위에서 돌린 것과 같은 결과여야 한다(시험 `test_rah_design_a_off_equals_syncb_in_relay_mode`, 비교 범위는 13절 17번). 제거 팔 HB의 해석이 이 등식에 기댄다.

## 8. B4 직접 모드(D)

### 8.1 동작

- 대상: 같은 성분(`comm_state.component_id`)의 다른 구성원 j 중 끝점 능력이 있는 로봇. 송신자는 끝점과 내보내기 능력이 있어야 한다(C4).
- 내용: **자기 센싱 칸만**(`env._own_log[i]`). 받은 칸은 직접 모드에서 다시 보내지 않는다(all_pairs와 같은 내용 규칙).
- 장부: 구성원 j마다 대기 위치 목록 `pending_D[(i, j)]`(자기 로그 위치)와 큐에 넣은 지점 `seen_D[(i, j)]`. 새 자기 칸은 모든 j의 대기 목록에 들어간다. j가 지금 성분 밖이어도 지우지 않는다(**분할 지속성**): 다시 같은 성분이 되면 남은 대기분을 보낸다.
- 대기 목록 정리: 선택 때 `has[(i, j)]`에 있는 칸은 `pending_D[(i, j)]`에서 **영구히 지운다**(R 모드의 `_dropped`와 같은 규칙). 그중 요약으로 알게 된 칸은 `sync_corrections`에 센다. 그래서 대기 목록은 아직 확인되지 않고 상대가 가졌다고 모르는 칸만 담아 무한히 커지지 않는다.
- 선택: 대기 위치 중 미결 메시지에 실린 것과 `has[(i, j)]`에 있는 칸을 뺀 나머지를 로그 순서(오래된 것 먼저)로 최대 K_D = 400칸. **1프레임 맞춤**: 만든 메시지의 인코딩 크기가 MTU(1,500 B)를 넘으면 칸 수를 400, 300, 200, 100 순으로 줄여 처음 맞는 것을 쓴다. 400칸은 이어진 띠 952 B, 무작위 흩어짐 1,327 B로 보통 한 프레임이다 [산술].
- 경로: 기존 다중 홉 경로(`direct=False`, ETT 최단 경로). all_pairs와 같다.
- 정산: `done`이면 실린 위치를 대기에서 지우고 칸을 `has[(i, j)]`에 넣는다. `exhausted` 또는 포기(A2)면 위치를 대기에 남긴다(되감기, 다음 선택에 다시 실림).
- 요약: 성분 구성원에게 블록 요약(B = 16, 104 B [산술])을 보낸다. 새 구성원이 생기면 즉시, 아니면 20결정마다 아는 칸이 늘었을 때. 송신 능력은 R 모드와 같다(송신자 끝점과 내보내기, 수신자 끝점). 요약도 10.1절 관문 (b)를 거친다. 받은 쪽은 R 모드와 같은 규칙으로 `has`에 합친다(완전한 블록의 칸만, 합집합만).

### 8.2 기존 all_pairs와 다른 점과 이유

| 성질 | all_pairs(현행, TCP형) | 직접 모드 | 이유 |
|---|---|---|---|
| 폐기된 묶음 | 다시 보내지 않음(`share.py` 9~12행) | 대기에 남아 다시 보냄 | 영구 폐기 비율 현행 0.334, TCP형 0.142 [저장 2.2절] |
| 경로 없음(성분 밖) | 보낸 지점을 앞으로 옮겨 잃음 | 대기 유지, 재합류 뒤 보냄 | 원안 6절: `no_route` 폐기는 지속성으로 줄지 않음 |
| 메시지 크기 | 보낸 지점부터 로그 끝 전부(재합류 때 수천 칸, 여러 프레임) | 최대 400칸, 한 프레임 | `tcp_like`는 시도마다 조각을 새로 모음(`transport.py` 947행). 손실 0.3에서 n프레임 메시지가 한 홉을 통과할 확률 0.7^n |
| 이미 아는 칸 | 보냄 | 요약과 확인으로 뺌 | 중복 바이트 절감 |
| 미결 관리 | 없음(전송 계층의 창만) | A1, A2, A3 | 지수 후퇴 정지 제거(E0 a4 지연 16.1초) |

## 9. B5 장부 통합과 혼합 모드

- `has[(i, j)]`(j가 가졌다고 i가 아는 칸)는 두 모드가 공유한다. 출처는 j가 보낸 칸, j가 확인한 i의 메시지, j의 요약이다.
- 대기 목록은 모드별로 따로 둔다: `pending_R[(i, j)]`(지식 로그 위치, 1홉 이웃), `pending_D[(i, j)]`(자기 로그 위치, 구성원). 선택 때 `has`로 거르므로 한 모드에서 확인된 칸은 다른 모드에서 다시 나가지 않는다.
- 모드를 바꿔도 이전 모드의 미결 메시지는 계속 정산한다(3단계는 모드와 무관).
- 혼합 모드: 같은 성분 안에서 로봇마다 모드가 다를 수 있다(체류 시간과 링크 속도 차이). 수신 처리는 모드와 무관하므로 안전하다. 사슬 A(R) - i(D) - C(R)에서는 i가 A의 칸을 C에게 중계하지 않는 구간이 생기지만, 그 성분은 F̂ ≥ 2라 제한 조건에서는 i도 체류 시간(30초) 안에 R로 바뀌고, i의 중계 대기 목록은 지식 로그 처음부터 쌓이므로 밀린 칸을 그때 보낸다. 비제한 조건에서는 모두 D라 이 경우가 생기지 않는다(5.2절). 시험 `test_rah_mixed_modes_eventually_deliver`.

## 10. 설계 A(두 모드 공통 메시지 관리)

### 10.1 A1 이웃별 창과 늦은 묶음

- 쌍 (i, j)마다 미결 메시지 목록(최대 W개). 각 항목은 (전송 키, 실린 위치 집합, 제출 시각). 실린 위치는 서로 겹치지 않으며, 미결 메시지에 실린 위치는 새 선택에서 뺀다. 그래서 앞 메시지의 손실이 뒤 메시지의 확인을 막지 않는다(메시지 단위 선택 확인).
- R 모드의 쌍은 1홉 이웃, D 모드의 쌍은 구성원이다.
- 늦은 묶음 관문(셋 모두 만족할 때만 새 메시지를 만든다):
  - (a) 쌍의 미결 지도 메시지 수 < W.
  - (b) 연결 관문: `conn = transport.tcp_connection(i, j)`(읽기 전용)일 때 `conn is None or (not conn.waiting and conn.admits(size))`. 첫 메시지 전에는 연결이 없어(None) 통과한다. `size`는 고른 칸으로 만든 메시지의 인코딩 크기이며, 봉투 머리가 고정 길이라 순번과 무관하므로 순번 0의 임시 메시지로 잰다. **관문을 통과한 뒤에만 `env._msg_seq`를 올리고 실제 메시지를 만든다**(관문 탈락 시 순번, 전송 장부, 공유 기록 모두 불변). `tcp_like`가 아니면 (b)는 항상 통과.
  - (c) 자기 송신 큐의 선행 대기 시간을 공유 채널 서비스율로 환산한다. 문턱은 τ_q = 2초다.

$$ \frac{8\,Q_i\,\hat n_{\mathrm{dom},i}}{\hat r_i\,\eta}\le \tau_q $$

  Q_i는 새 메시지 제출 직전의 큐 바이트다. 진행 중 프레임은 Q_i에서 빠지며 이웃이 없으면 관문을 닫는다. 새 제출 이후에는 제출한 메시지, 전송 ACK, 재시도, 중계 프레임만큼 큐가 증가할 수 있다.
- 관문을 못 넘으면 칸을 묶지 않고 다음 마이크로스텝에 다시 본다. 칸을 미리 묶어 큐에 오래 두지 않으므로 우선순위와 억제가 최신 장부로 적용된다.
- 요약(`PLAN`)도 지도와 연결을 공유하므로 (b)와 (c)를 거친다. 창 W에는 세지 않는다. 탈락 시 보낼 요약 표시를 남겨 다시 본다. 지도 큐 지연은 실제 발행 후보가 있을 때 집계한다.
- `design_a = False`이면 W = 1, 관문 (b), (c) 없음(기존 동작).

### 10.2 A2 정지 상한

- 미결 지도 메시지가 제출 뒤 T_stall 이상 지났으면 전송 계층에 포기를 요청한다. 현재 시도의 출발지 프레임이 큐, 송신, 링크 후퇴 대기에 있으면 창을 유지한다.
- S3의 TCP 지도는 최초 시도의 재전송 타이머가 한 번 만료하고 재전송을 시작한 뒤 정책 포기를 허용한다. 전송 계층이 재시도를 소진하면 정책은 소진 상태를 정산한다. 현재 재전송의 출발지 처리가 끝나면 해당 시도의 RTO와 같은 기산점을 쓴다. 경로 없음으로 시도가 끝나면 그 실패를 RTO에 등록한 시각을 쓴다.

$$ t_{\mathrm{now}} - t_{\mathrm{attempt}} \ge \max(T_{\mathrm{stall}}, T_{\mathrm{floor,msg}}) $$

  T_floor,msg는 10.3절에서 메시지별로 등록한 재전송 하한이며, 하한이 없는 메시지는 0초다. 포기 검사 전에 같은 시각까지의 전송 사건을 처리하므로 경계의 ACK나 재전송이 먼저 처리된다. 후속 재전송은 새 기산점을 갖는다. TCP 자체의 소진 규칙은 전체 미결 수명을 제한한다.
- 다른 확인 규약의 정책 포기는 제출 나이와 출발지 처리 조건을 쓴다. 성공한 메시지를 되감고 창을 비우며 `abandoned`를 센다. 이미 출발지를 떠난 프레임은 전송을 마칠 수 있다.
- 늦은 ACK는 소진 상태를 `done`으로 바꾼다. 이미 정산한 메시지는 정책 정산, TCP RTT와 혼잡 창에 다시 반영하지 않는다. 출발 후의 늦은 도착으로 중복이 남을 수 있다.
- 해상도: 정책은 마이크로스텝(1초)마다 불리므로 정지 상한은 1초 단위다.
- `design_a = False`이면 정지 상한 없음(전송 계층의 포기 100초만).

### 10.3 A3 적응 타이머

- T_stall(i, j) = clamp(κ x (SRTT_ij + 4 RTTVAR_ij), T_lo, T_hi).
- SRTT, RTTVAR: 자기 연결 (i, j)의 RFC 6298 추정(재전송한 메시지의 왕복은 표본에서 뺌, `transport.py` 1040행). 새 읽기 전용 접근자 `transport.rtt_estimate(origin, receiver)`가 (SRTT, RTTVAR) 또는 None을 준다. 지수 후퇴로 키운 RTO가 아니라 표본 기반 값을 쓰므로, 손실에 의한 후퇴가 정지 상한을 늘리지 않는다.
- 표본이 없거나 `tcp_like`가 아닌 규약은 T_ser를 표본 기반 항 대신 쓴다. S_max는 1,500 B이며 쌍의 직접 링크가 없으면 로봇의 국소 중앙 속도를 쓴다. 이웃이 없으면 T_stall은 상한이다.

$$ T_{\mathrm{ser},ij}=\frac{8\,S_{\max}\,\hat n_{\mathrm{dom},i}}{\hat r_{ij}\,\eta}+1\,\mathrm{s} $$

- 설계 A는 TCP 지도와 요약을 처음 제출할 때 아래 대기 하한을 고정한다. T_ser는 경쟁을 반영한 직렬화 규모이며 τ_q는 역방향 ACK 큐 여유의 근사다. 확인, 포기 또는 재시도 소진 때 메시지별 하한을 제거한다.

$$ T_{\mathrm{retry}}=\max\!\left(T_{\mathrm{TCP}},\,\min(T_{\mathrm{TCP,max}},\,T_{\mathrm{ser},ij}+\tau_q)\right) $$

- RTT는 해당 시도의 마지막 출발지 프레임 처리를 끝낸 때부터 잰다. 출발지 큐 대기는 제외하고 이후의 경로와 ACK 대기는 포함한다. 종단 재전송 전 정상 ACK만 표본으로 쓴다(Karn). 늦은 ACK를 표본으로 추가하는 대신 추정된 대기 여유를 준다. 이 여유는 다중 홉 지연이나 실제 채널 점유의 상한이 아니다.
- 값: T_hi = 30초(고정, E0에서 포기 31초가 123초보다 빠르지 않았음), T_lo ∈ {2, 5, 10}초와 κ ∈ {2, 4}는 조정 격자(사전등록 5.3절).
- T_stall은 정책 계산값이다. 실제 TCP 포기 시점은 10.2절의 재전송 순서, 해당 시도의 출발지 처리 시각, 메시지별 하한을 따른다.

### 10.4 A5 보류 시간 분리

- 삼각 억제의 보류 시간: `design_a = True`이면 hold_ij = T_stall(i, j) + 1초. 규약의 ACK 시간(`protocol.ack_timeout_s`)을 읽지 않는다. `design_a = False`이면 기존 규칙(`hold_s` 옵션, 없으면 `protocol.ack_timeout_s`, `share.py` 397행).
- 근거는 A2와 같은 시간 척도로 삼각 억제를 유지하는 데 있다. T_stall은 포기 검사 문턱이며 실제 포기 시점은 출발지 프레임 처리에 따라 늦어질 수 있다. `sub_ghz_lowrate`에서 기존 보류 2초는 평균 지연 14.4초보다 짧았다(2.2절). E0에서 보류 10초 대 2초(b1 - b6)는 미결이었다. H 대 HB는 설계 A의 묶음 효과를 비교한다.

### 10.5 원안 A4(선제 중복)를 넣지 않는 이유

loss30에서 홉 성공 확률을 0.49에서 0.74로 올리지만(원안 1.4절) 생성 바이트가 약 1.4~2배가 된다. G3 (c)의 현행 대비 1.20 문턱(사전등록 7.5절)을 넘으므로 넣지 않는다.

## 11. 매개변수

| 이름(옵션 키) | 형 | 기본값 | 범위 | 조정 | 근거 |
|---|---|---|---|---|---|
| `design_a` | bool | true | | 아니오(HB 팔은 false) | 제거 실험 |
| `mode_lock` | str | `auto` | {`auto`, `relay`, `direct`} | 아니오 | 고정 모드 기술 팔 |
| `theta_hi` | float | 0.25 | (0, 10] | 아니오 | 6절 |
| `theta_lo` | float | 0.125 | (0, `theta_hi`) | 아니오 | 6절 |
| `dwell_s` | float | 30.0 | [0, 600] | 아니오 | 6절 |
| `window` | int | 3 | [1, 8] | **예** {1, 3} | A1 |
| `stall_floor_s` | float | 5.0 | [1, 60] | **예** {2, 5, 10} | A3 T_lo |
| `stall_kappa` | float | 4.0 | (0, 20] | **예** {2, 4} | A3 κ |
| `stall_cap_s` | float | 30.0 | [`stall_floor_s`, 120] | 아니오 | A3 T_hi |
| `queue_limit_s` | float | 2.0 | (0, 60] | 아니오 | A1 관문 (c) |
| `cap` | int | 400 | [1, 38400] | 아니오 | R 상한, 과거 M2 선택값 |
| `cap_direct` | int | 400 | [1, 38400] | 아니오 | D 상한, 1프레임 |
| `near_cells` | float | 40.0 | (0, 1000] | 아니오 | 과거 M2 선택값 |
| `block` | int | 16 | [1, 64] | 아니오 | 과거 M4 선택값 |
| `sync_period` | float | 20.0 | (0, 1200] | 아니오 | 과거 M4 선택값(결정 단위) |
| `i0_positions` | bool | true | | 아니오 | S2의 S-I0 민감도용(상속) |
| `position_receive_prob` | float | 1.0 | (0, 1] | 아니오 | S2의 S-I0b 민감도용(상속) |
| `sort_cells` | bool | false | | 아니오 | S2의 S-ORD 민감도용(상속) |

`hold_s` 옵션은 받지 않는다(`design_a = True`이면 보류 = T_stall + 1초, `False`이면 규약 ACK 시간, 10.4절).

**정규화와 기록(감사 BLOCKER 3).**
- 스키마: `HybridRahPolicy.OPTION_SCHEMA`는 기준선과 같은 `share_baselines.common.OptionSpec`(형, 기본값, 열거, 범위, 열린 하한)으로 위 표를 정의한다. `share.py`는 모듈 수준에서 `share_baselines.common`을 임포트하지 않는다(순환 임포트 회피): 스키마는 처음 쓸 때 지연 임포트로 한 번 만든다.
- 정규화 경로: `share.option_schema("hybrid_rah")`는 이 스키마를 돌려준다. `share.validate_options("hybrid_rah", options)`는 `share_baselines.common.normalize_option_values`로 형·열거·범위를 검사하고 정규화한 뒤 **교차 검사**(`theta_lo < theta_hi`, `stall_floor_s ≤ stall_cap_s`, 둘 중 한쪽만 준 경우 나머지는 기본값과 비교)를 한다. 그래서 생성자 없이 부르는 경로(`arm.normalized_share_options`, `levels.normalize_share_options`)에서도 범위 밖 값과 교차 오류가 거부된다. 기존 정책의 `_LEGACY_OPTION_TYPES` 경로는 바꾸지 않는다.
- 기록: `HybridRahPolicy.__init__`은 `super().__init__(...)`를 부른 뒤 `self.options = dict(given)`(정규화한, 준 옵션만)으로 덮어쓴다. `SyncBlockPolicy`가 채우는 기본값(`cap`, `near_cells`, `hold_s`, `sync_period`, `block`)이 `gen2.share.options`에 남지 않으므로 행의 `share_options`와 `gen2.share.options`가 같다.

## 12. 기존 코드와 Gen.3.7 공통 기반과의 연결

### 12.1 바뀌는 파일(구현 단계)

| 파일 | 변경 | 기본 동작 |
|---|---|---|
| `sim2d_gen3/share.py` | `HybridRahPolicy(SyncBlockPolicy)` 추가, `SHARE_POLICIES`와 `_POLICIES`에 `hybrid_rah` 등록(기준선 등록부가 아니라 제안 정책), `OptionSpec` 스키마(지연 생성)와 `option_schema`·`validate_options`의 `hybrid_rah` 분기(11절). **기존 클래스의 본문과 `_LEGACY_OPTION_TYPES` 경로는 고치지 않는다**(창, 정지, 직접 모드는 새 클래스에서 덮어씀) | 불변 |
| `sim2d_gen3/transport.py` | `abandon(key, wait_for_source=..., tcp_stall_s=...) -> bool`(10.2절, `conn.waiting` 제거 포함), `enqueue(..., tcp_rto_floor_s=...)`(10.3절), 읽기 전용 `rtt_estimate(origin, receiver)`, 폐기 사유 `abandoned` | 부르지 않으면 불변(`drop_reasons`에 키가 생기지 않음) |
| `sim2d_gen3/env.py` | C1 콜백 차단 목록 `_CALLBACK_BLOCKED`(148행)에 `abandon` 추가. 사후 검출 지문 `_transport_mark`(156~160행)에 `len(_pending)`, `len(_unack_exhausted)`, `_drops["abandoned"]`(없으면 0)를 더함 | 불변(기존 정책의 콜백은 이 값들을 바꾸지 않음) |
| `sim2d_gen3/experiment/levels.py` | `check_share_protocol`(202~212행)에 `hybrid_rah`는 확인 규약(`ACKED_PROTOCOLS`)과 compact 인코딩만 | 불변 |
| `scripts/gen3/eval_suite.py` | 변경 없음(`--share hybrid_rah --share-opts ...`는 기존 형 지정 경로, 비기본 공유 팔이라 `arm_id`와 `arm_identity`를 행에 씀). 기본 `all_pairs` 행은 계약 C9대로 `arm_id`를 쓰지 않으며, 판정기가 동결 값으로 재계산해 대조한다(사전등록 10절) | 불변 |
| `tests/gen3/test_share_hybrid.py`(새) | 13절 시험 | |

### 12.2 공통 계약 대응

| 계약 | 하이브리드의 대응 | 시험 |
|---|---|---|
| C1 호출 순서, 콜백 송신 금지 | `strict_callbacks = True`. 콜백은 장부만 바꿈. 송신과 포기는 `enqueue`에서만. 환경이 `abandon`도 콜백 동안 막고 지문으로 사후 검출 | `test_rah_callbacks_do_not_send_or_abandon` |
| C2 옵션 스키마와 가드 | `OptionSpec` 스키마와 교차 검사(11절), 모르는·형이 틀린·범위 밖·열거 밖 키 거부, 정규화 값(준 옵션만) 기록. 확인 규약과 compact 가드 | `test_rah_option_schema_and_guard` |
| C3 병합 전 수용 | 기본 True(거부 없음). `report_accept = True`로 수용 장부를 적음 | `test_app_ledgers_balance`(기존, 하이브리드 에피소드 추가) |
| C4 능력 집행 | `enforce_capabilities = True`. 지도는 송신자 끝점 + 내보내기와 수신자 끝점(`share_baselines.common.BaselinePolicy.can_send_map`과 같은 규칙, 지연 임포트로 같은 함수 사용). 요약은 기존 `SyncRelayPolicy`와 같이 송신자 끝점 + 내보내기와 수신자 끝점(제어 규칙인 양 끝점보다 엄격). direct는 쓰지 않음 | `test_rah_capabilities_enforced` |
| C5 메타데이터 | 쓰지 않음(지도는 `COM2` compact, 요약은 `PLAN` JSON). 수신 공통 디코더 검증(`transport.py` 955~964행)을 그대로 받음 | `test_rah_information_boundary` |
| C6 장부 | 지도 `stats.sent`, 요약은 `extra_summary`의 `sync_*`와 `pair_bytes` | `test_app_ledgers_balance` |
| C9 팔 식별자 | `share.py` 정책이라 `arm.arm_traits`가 표현 = 규약 인코딩(compact), direct = False를 준다. 에피소드 뒤 `arm.check_arm_runtime`이 direct 미사용을 확인. 행의 `share_options`, `arm_identity.share_options`, `gen2.share.options`가 모두 같은 정규화 옵션(기본값 없음) | `test_rah_arm_identity` |
| C10 회귀 | 기존 팔 102 에피소드 지문(`scripts/gen3/regress_gen37.py`) 불일치 0 | 회귀 도구 |
| C11 시점 기록 | `--checkpoints 25`로 25결정 지식과 바이트 기록 | 기존 시험 |
| 정보 구조 I0 | 5.1절 표의 값만 읽음. 다른 로봇의 정책 사전, 믿음, 링크 행, 전송 결과를 읽지 않음. 전송 접근자(`message_state`, `rtt_estimate`, `tcp_connection`, `queued_bytes`, `abandon`)는 로봇 i를 처리하는 동안 출발지 i의 키와 연결에만 쓴다. 정책은 처리 중인 로봇을 `self._acting`에 두고, 시험의 대리 객체가 모든 접근자 호출과 `wire_state` 행 읽기의 소유자를 대조한다 | `test_rah_rho_hat_uses_local_information_only`, `test_rah_information_boundary` |

### 12.3 순서 의존(구현과 실행 일정)

- 팔 식별자의 `source`는 `share.py`, `transport.py`, `env.py`를 포함한다(`share_baselines/arm.py` 34~39행). 하이브리드 구현이 이 파일들을 바꾸므로, Gen.3.7의 팔 소스 동결(선언 문서 "팔 식별자의 소스 동결 절차")은 **세 기준선 구현과 하이브리드 구현이 모두 끝나고 감사를 받은 뒤 한 번** 해야 한다. 그 전에 동결하면 S2와 S3의 행이 다른 `source`를 갖게 된다.
- 회귀 동결(C10)의 기준 코드는 Gen.3.7 착수 직전 커밋 그대로이며, 하이브리드 추가 뒤에도 기존 팔 102 에피소드가 같아야 한다.
- S2로 옮길 때의 선행 과제(감사 MAJOR 5): (1) S2 T1은 모든 팔을 `e2e_message_arq`에 둔다(S2 명세 4.5절). e2e 위의 `hybrid_rah`는 A3가 정적 타이머로, A1 관문 (b)가 항상 통과로 바뀌어 G3에서 검증한 정책과 다르다. S2 개정에서 e2e 위 하이브리드를 따로 검증하거나 S2 주 비교에 `tcp_like` 행을 대칭으로 둔다. (2) 하이브리드가 읽는 국소 전송 상태(`rtt_estimate`, `admits`, `queued_bytes`)와 무전 상수는 MARBLE형, MOCHA형, Shi형이 실행 중 속도 대신 정적 `r_floor`만 쓰도록 한 S2 규칙(4.1절)과 비대칭이므로 S2 명세 4.4절(정보 구조와 비대칭)에 기록한다.

## 13. 단위 시험 이름과 기대 결과

`tests/gen3/test_share_hybrid.py`(정책, 전송, 환경 추가분)와 `tests/gen3/test_s3_decide.py`(판정, 조정, 동결 도구).

v3 성질 시험은 공유 채널의 큐 문턱과 직렬화 시간(`test_rah_shared_channel_queue_and_timer`), 출발지 큐와 진행 중 프레임의 창 유지(`test_rah_abandon_keeps_window_during_source_transmission`), 초기 RTO보다 늦은 단일 시도의 ACK 표본 채택과 재전송 표본 배제(`test_rah_rtt_samples_when_ack_takes_longer_than_initial_rto`)를 검증한다.

| 번호 | 시험 | 기대 결과 |
|---|---|---|
| 1 | `test_rah_rho_hat_matches_designation_arithmetic` | F̂ = 15, r̂ = 가장 빠른 속도, n̂_dom = S1 영역 규칙, Δt = 1초일 때 ρ̂가 7개 조건 모두에서 `benchmark_s1_judge.load_ratio(profile)["rho_lo"]`와 상대 오차 1e-12 안에서 같다 |
| 2 | `test_rah_rho_hat_uses_local_information_only` | i 행 밖의 `rate_bps`·`adjacency`, 다른 로봇의 믿음과 정책 사전을 바꿔도 ρ̂_i 불변. i 행이나 성분 소속을 바꾸면 변함 |
| 3 | `test_rah_rho_hat_table` | 5.2절 표의 대표 칸(rate1e4 F̂ 1, 2, 15, rate1e5 F̂ 15, `sub_ghz_lowrate` F̂ 1의 두 속도)이 표 값과 같다 |
| 4 | `test_rah_mode_hysteresis_and_dwell` | 합성 ρ̂ 수열(0.3, 0.2, 0.1, 정의 안 됨, 0.3)과 시각에 대해 6절의 상태 궤적과 같다(체류 30초 전 전환 없음, 문턱 사이 유지, 정의 안 됨 유지) |
| 5 | `test_rah_mode_lock` | `relay`, `direct`는 ρ̂와 무관하게 고정 |
| 6 | `test_rah_direct_sends_own_cells_to_members` | D 모드 메시지는 자기 로그 칸만, 같은 성분 구성원에게만, `direct=False`, 칸 수 ≤ 400, 인코딩 ≤ MTU, (x, y) 중복 없음 |
| 7 | `test_rah_direct_rewinds_and_persists` | `exhausted`와 포기 뒤 같은 칸이 다시 나감. 성분 밖 구성원의 대기분이 지워지지 않고 재합류 뒤 나감. 같은 장면에서 all_pairs는 다시 보내지 않음(대조) |
| 8 | `test_rah_direct_frame_fit` | 인코딩이 MTU를 넘는 칸 집합에서 400, 300, 200, 100 순 축소 규칙대로 처음 맞는 수 |
| 9 | `test_rah_summary_suppresses_known_blocks` | 완전한 블록의 칸만 `pending_D`에서 영구히 빠지고 `sync_corrections`에 세며, 부분 블록은 남음. 합집합만 |
| 10 | `test_rah_mode_switch_ledger_consistency` | 한 모드에서 확인된 칸이 다른 모드에서 같은 상대에게 다시 나가지 않음. 이전 모드의 미결이 정산됨 |
| 11 | `test_rah_mixed_modes_eventually_deliver` | 사슬 R - D - R에서 D 로봇이 체류 시간 뒤 R로 바뀌어 밀린 칸이 끝 로봇에 도달 |
| 12 | `test_rah_window_disjoint_positions` | W = 3에서 쌍별 미결 ≤ 3, 실린 위치 집합이 서로소, 첫 메시지 손실이 둘째·셋째의 확인을 막지 않음 |
| 13 | `test_rah_late_binding_gates` | 연결이 없으면(None) 관문 (b) 통과. 연결 대기열이 비어 있지 않거나 `admits(size)`가 거짓이면, 또는 자기 큐 대기 > 2초면 새 메시지를 만들지 않고 `env._msg_seq`, 전송 장부, 공유 기록이 불변. 요약도 관문 (b)에 걸리면 미뤄짐. 에피소드 내내 정책 때문에 `conn.waiting`에 메시지가 쌓이지 않음 |
| 14 | `test_rah_stall_cap_abandons_and_rewinds` | 첫 TCP 재전송 전에 창이 유지되며 재전송 직후에도 메시지별 대기 하한을 보장한다. 이후 포기, 되감기, 재발행과 응용 장부 등식을 검증한다 |
| 15 | `test_rah_adaptive_timer` | 주어진 (SRTT, RTTVAR, κ, T_lo, T_hi)에서 식 값, 표본 없을 때 직렬화 식 값, 후퇴로 커진 RTO가 T_stall에 들어가지 않음 |
| 16 | `test_rah_hold_separated_from_ack_timeout` | `design_a = True`에서 `ack_timeout_s`를 2초와 10초로 바꿔도 억제 결정 불변(보류 = T_stall + 1초). `design_a = False`에서는 기존 규칙 |
| 17 | `test_rah_design_a_off_equals_syncb_in_relay_mode` | 고장 없는 기본 능력, `design_a = False`, `mode_lock = relay`, `tcp_like`, 같은 시드에서 `neighbor_relay_syncb`와 다음 다섯 묶음이 비트 단위로 같음: D95와 탐색률 궤적, 응용 장부 4항목, 무선 시도 바이트, 폐기 사유별 수와 재전송 수, 끝 전송·환경 난수 상태. 공유 요약 키는 비교하지 않음(`report_accept`가 `gen2.share.accept`를 더하고 정책 이름이 다르다) |
| 18 | `test_transport_abandon` | `e2e_message_arq`, `fragment_selective_repeat`, `tcp_like`에서 `pending` 키를 포기하면 상태 `exhausted`, 폐기 사유 `abandoned`. `tcp_like`에서 `conn.waiting`에 있던 키는 대기열에서 지워져 송신되지 않고, 송신 중인 키는 미결 바이트가 풀리고 대기열이 방출됨. 모르는 키, `done` 키는 False이고 상태 불변. 늦은 ACK가 오면 `done`. 응용 장부 등식 유지 |
| 19 | `test_transport_abandon_unused_unchanged` | `abandon`을 부르지 않은 에피소드의 지표 키와 값이 추가 전과 같음(폐기 사유에 `abandoned` 키 없음) |
| 20 | `test_transport_rtt_estimate_readonly` | 연결이 없거나 표본이 없으면 None, 있으면 (SRTT, RTTVAR). 호출 전후 전송 상태 불변 |
| 21 | `test_rah_callbacks_do_not_send_or_abandon` | 세 콜백 안에서 송신이나 포기를 하면 부작용 전에 `ShareContractError` |
| 22 | `test_env_callback_mark_covers_abandon` | 차단 목록을 우회해 콜백 안에서 `_pending`이나 `_unack_exhausted`를 바꾸면 `_transport_mark` 비교로 사후 검출되어 `ShareContractError`. 기존 정책 에피소드의 지문 비교 결과는 불변 |
| 23 | `test_rah_capabilities_enforced` | SHUTDOWN 로봇은 대상이 아니고, 내보내기 능력이 없는 로봇은 지도도 요약도 보내지 않음. 수신자는 끝점 능력이 있어야 함 |
| 24 | `test_rah_option_schema_and_guard` | `validate_options("hybrid_rah", {"mode_lock": "relay"})`가 `{"mode_lock": "relay"}`를 돌려줌. 모르는 키, 형 오류, 열거 밖, 범위 밖, `theta_lo ≥ theta_hi`, `stall_floor_s > stall_cap_s`를 생성자 없이(`arm.normalized_share_options`, `levels.normalize_share_options`) 거부. `unreliable`, `hop_arq_only`, json 인코딩과의 조합 거부. 에피소드 요약 `gen2.share.options`에 기본값이 없고 행의 `share_options`와 같음 |
| 25 | `test_rah_arm_identity` | 표현 compact, direct False, 같은 설정의 다른 형(3과 3.0)이 같은 `arm_id`. 에피소드 뒤 `check_arm_runtime` 통과 |
| 26 | `test_rah_information_boundary` | 대리 객체로 감싼 환경에서 에피소드 완료: 정책이 다른 로봇의 정책 내부 사전이나 믿음을 읽거나, `message_state`, `rtt_estimate`, `tcp_connection`, `queued_bytes`, `abandon`을 처리 중인 로봇(`self._acting`)이 아닌 출발지로 부르거나, `wire_state`의 다른 행을 읽으면 실패 |
| 27 | `test_g3_full_matrix_pass` | 합성 완전 배열(필수 8팔 x 7조건 x 지도 30 x 시드 5 x 정책 2)에서 PASS와 저장된 구간·p값 |
| 28 | `test_g3_fail_injection` | 사전등록 7.6절 FAIL 코드를 하나씩 주입하면 그 코드만 나옴(FAIL-FREEZE의 다섯 하위 경우, FAIL-VALUE의 하위 경우 포함) |
| 29 | `test_g3_noninferiority_three_conditions` | p_ni = 0.025 경계(통과), p_worse = 0.025 경계(실패), 점추정 1.0001(실패) |
| 30 | `test_g3_superiority_rule` | 풀링 칸에서 #{R* ≥ 1.00} = 249(p_sup = 0.02500)면 통과, 250(p_sup = 0.02510)이면 실패. 풀링 통과여도 한 정책의 점추정 1.0001이면 실패 |
| 31 | `test_g3_shares_g2_resampling` | 같은 지도와 계열에서 색인 행렬이 `g2_decide.bootstrap_indices`와 같음 |
| 32 | `test_g3_bytes_rule` | 조건 하나의 전체 생성 바이트 비 1.201이면 FAIL-BYTES, 25결정 바이트 비 1.201이어도 FAIL-BYTES |
| 33 | `test_g3_all_pairs_identity_recompute` | `all_pairs` 행(`arm_id` 키 없음)에서 행의 규약 설정, 프로필 이름과 해시, 정보 구조, 동결 팔 소스 해시로 다시 구한 `arm_id`가 동결값과 같으면 통과. 규약 설정 한 필드를 바꾸면 FAIL-FREEZE. `all_pairs` 행에 `arm_id` 키가 있으면 FAIL-FREEZE(계약 C9 위반) |
| 34 | `test_g3_value_checks` | `censored`가 불이 아님, `(d95, censored)`가 `coverage_trace`의 `d95_with_censoring`과 다름, `checkpoints["25"]` 없음, `decision ≠ 25`, `carried`가 불이 아님, `0 ≤ control_app_bytes ≤ app_bytes_generated(25) ≤ 에피소드 app_bytes_generated` 위반, `min_robot_knowledge`가 [0, 1] 밖 각각이 FAIL-VALUE |
| 35 | `test_g3_priority_split` | 우선순위 2, 3 행이 없어도 FAIL-DATA 아님. 우선순위 2 행 하나가 값 규칙을 어기면 그 보조 표만 생략되고 오류 목록에 남으며 G3 상태는 불변 |
| 36 | `test_s3_tuning_selection_rule` | 사전등록 5.5절 선택식: 현행 정규화 점수, 지도 군집 SE(6장), 25결정 생성 바이트 정규화와 제어 바이트의 현행 25결정 생성 바이트 분모, 분모 0 규칙, 동결 순서. 현행 기준 팔이 같은 시드로 다시 돌려도 실패하면 조정 무효(FAIL-INFEAS) |
| 37 | `test_s3_tuning_identity_paths` | 조정 선택기가 `all_pairs` 후보(TCP, DDS, E2E)는 33번과 같은 재계산 경로로, `hybrid_rah` 후보는 행의 `arm_id`로 찾고 `protocol_params`가 있는 행을 받아들임 |
| 38 | `test_s3_plan_freeze_refuses_changed_settings` | S1 v3와 같은 동결 대조: 계획 파일 내용 해시, 실효 설정, 하네스 해시, 소스 묶음, 팔 식별자 중 하나라도 다르면 계획과 실행 거부 |

## 14. 구현 규모 추정

| 묶음 | 코드(추정) | 시험 수 |
|---|---|---|
| `HybridRahPolicy`: ρ̂ 40, 모드 기계 40, 직접 모드 장부와 선택 130, 설계 A(창, 관문, 정지, 타이머, 보류) 150, 구성원 요약 40, `OptionSpec` 스키마와 교차 검사 40 | 약 440행 | 17(1~17) |
| `transport.py` 추가(`abandon`과 대기열 제거 40, `rtt_estimate` 10), `env.py` 콜백 차단과 지문 15, `levels.py` 가드 10, `share.py` 정규화 분기 15 | 약 90행 | 3(18~20) |
| 계약 시험(21~26) | | 6 |
| 분석과 실행 도구: `scripts/gen3/analysis/g3_decide.py`(G3 판정, `g2_decide`의 통계 부품 재사용, `all_pairs` 식별 재계산, 값 검사, 우선순위 분리) 320, `scripts/gen3/benchmark_s3_queue.py`(S1 v3 실행기 구조, 2단계 대기열과 동결 대조) 280, `scripts/gen3/benchmark_s3_tune.py`(조정 선택식, 지도 군집 SE, 두 식별 경로) 150. `tune_select.py`는 고치지 않는다 | 약 750행 | 12(27~38) |
| 합계 | 약 1,280행 | 38 |

시험 코드는 약 1,050행으로 본다(추정, 기존 기준선 시험의 행당 비율에서).

## 15. 위험과 대안

1. **`sub_ghz_lowrate`의 우위.** S1에서 Relay+prio는 TCP형과 구별되지 않았다(0.989). 하이브리드가 여기서 이기려면 `tcp_like` 위 중계(적응 RTO), 영역 요약(보조 결과 Relay+syncb 0.818, 시드 0), 보류 시간 분리(A5)가 함께 효과를 내야 한다. 근거가 약한 칸이며 실패하면 G3가 통과하지 않는다. 대안(이번 사전등록 밖): 한 채널을 공유하는 조건의 방송 기반 설계 C(원안 4절).
2. **loss30의 우위와 조정형 e2e.** v2에서 조정형 e2e(E2E)가 비교 상대에 들어갔다. E0 재계산에서 고정 2초 재시도 e2e(a2)는 TCP형(a4)보다 지도 18장 쌍별 평균 -4.65결정 빨랐다(95% t 구간 [-8.26, -1.05], 비 0.922, 감사 재계산). 직접 모드는 a2와 같은 효과(T_lo 2초 재발행)에 확인 장부, 분할 지속성, 1프레임 상한을 더한 것이지만, 조정된 E2E가 a2 수준에 이르면 이 칸의 차이는 작다. 가장 근거가 약한 칸이다.
3. **모드 오분류.** 문턱 틈이 좁다(5.3절). 비제한 조건에서 R이 되면 바이트가 2~3배가 되어 G3 (c)를 실패한다. 평가 조건은 16대, 고정 프로필이라 산술상 오분류가 없다(5.2절, 시운전).
4. **혼합 모드 지연.** 9절의 사슬 경우는 체류 시간(30초) 동안 지연을 만들 수 있다. 시운전 전환 수로 빈도를 본다.
5. **포기와 늦은 도착.** 포기된 메시지가 늦게 도착하면 같은 칸이 두 번 갈 수 있다. 바이트 증가는 G3 (c)로 감시한다.
6. **조정 지도의 계열.** 조정은 train_v2 앞 6장(모두 공장)에서 한다(S2 11.3절과 같은 지도). 사무실과 물류 계열의 성분 구조가 다르면 선택값이 덜 맞을 수 있다. 재조정 비교 상대가 비공장 지도에서 깨지는 경우는 FAIL-BCENS가 막는다(사전등록 7.4절).
7. **S2와의 전송 차이.** 12.3절의 선행 과제.

## 16. 남은 쟁점(다음 감사)

1. **loss30에서 E2E 대비 우위.** 조정 격자가 E0 최선 설정(a2)을 포함하므로 하이브리드의 직접 모드와 가까운 경쟁이 된다. 실패하면 FAIL-SUP이며, 이것은 사전에 정한 엄격한 비교의 결과로 보고한다.
2. **조정 SE를 지도 군집으로 바꾼 것.** S2 11.3절은 12개 에피소드를 독립으로 보았고(sqrt(12)), S3 v2는 7개 조건이 같은 6장을 공유하므로 지도 6장 단위로 SE를 계산한다(사전등록 5.5절). 대역 S가 넓어져 바이트 동률 깨기가 더 자주 작동한다.
3. **교차 계층 정보 비대칭.** 하이브리드는 자기 연결의 표본 RTT, 혼잡 창 수용 여부, 자기 큐, 무전 상수를 읽는다. I0 허용 범위(자기 송신 결과) 안이지만 표준 전송 기준선에는 없는 정보이며, 결과 서술과 S2 이관에서 그대로 밝힌다(4절, 12.3절).

## 17. 감사 A-S3 지적과 v2 변경 위치(명세)

사전등록의 대응 표는 사전등록 17절에 있다. 명세에 걸린 항목만 적는다.

| 감사 항목 | 내용 | v2 변경 위치 |
|---|---|---|
| BLOCKER 2 | `all_pairs` 팔의 `arm_id` 부재 | 12.1절 `eval_suite.py` 행(코드 변경 없음, 판정기 재계산), 13절 33, 37번. 판정 경로는 사전등록 10절 |
| BLOCKER 3 | 옵션 스키마의 문자열 거부·범위 검사 부재, 기본값 기록 오염 | 11절 표(`hold_s` 제외, 상속 스위치 형 명시)와 "정규화와 기록", 12.1절 `share.py` 행, 12.2절 C2와 C9 행, 13절 24번 |
| MAJOR 1 | ρ̂ 좁은 틈과 프로필 상수 결합 | 5.3절 신설, 15절 3 |
| MAJOR 4 | `abandon`과 `conn.waiting`, 요약의 연결 공유, 콜백 지문, compact 가드, 접근자 소유권 | 10.1절 관문 (b) 식과 순번 불변, 요약의 관문, 10.2절 `abandon` 동작, 4절 가드, 12.1절 `env.py`·`levels.py` 행, 12.2절 C1·I0 행, 13절 13, 18, 22, 26번 |
| MAJOR 5 | "차이는 공유 정책뿐" 과장, S2 T1 연계, HB 해석 한계 | 1절과 4절 교차 계층 문장, 12.3절 S2 선행 과제, 16절 3. HB 해석은 사전등록 8.1절 |
| MINOR 1 | 분할 지속성 오기, `pending_D` 정리 | 8.1절 "지우지 않는다"와 대기 목록 정리 문단, 13절 7, 9번 |
| MINOR 3 | 팔 이름 표기 | 6, 7, 10.4, 11절의 HB, HR, HD |
| MINOR 5 | `design_a=False` 동등성의 능력·키 범위 | 7절 요약 송신 능력(송신자 내보내기 포함), 12.2절 C4 행, 13절 17번 비교 범위 |
| MINOR 6 | B2 식의 `micro_step_s` | 5.1절 식의 Δt, 5.2절 K 문장 |
| 감사 3절 (c) 범위 | 무선 시도 바이트와 정책별 바이트 | 사전등록 7.5절(보고 항목) |
