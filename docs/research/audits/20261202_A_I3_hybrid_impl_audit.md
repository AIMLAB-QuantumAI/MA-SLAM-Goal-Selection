# A-I3: S3 하이브리드(hybrid_rah) 구현 코드 독립 감사

## 0. 종합 판정과 요약

**종합 판정은 수정 필요이다.** BLOCKER 1건(명세 설계 결함), MAJOR 1건(판정기 보조 팔 오류 격리 결함), MINOR 8건이다.

1. **구현 충실도와 정보 경계**: 커밋 `ad773ad`, `f6b484e`, `0d1935e`, `995a36a`의 구현 코드는 명세 `docs/research/proposal/20261202_s3_hybrid_spec.md` v2와 사전등록 `docs/research/proposal/20261202_s3_prereg.md` v2, `docs/research/proposal/20261202_s3_prereg.json`(커밋 `a710c82`)을 충실히 구현했다. 구현 자체의 명세 불일치 BLOCKER는 0건이며, 기존 정책의 102쌍 회귀 결과는 불변이고, 명세 시험 38개(파라미터 확장 포함 103건)는 `git archive 995a36a` 임시 사본에서 전부 통과했다.
2. **서브 GHz 포기 폭증 판정 (BLOCKER 1)**: 구현 보고서 5절의 `sub_ghz_lowrate` 포기 폭증(정지 포기 15,920회, 중복 칸 비율 0.93, 평균 지연 28.8초, 생성 바이트 15.68 MB = 현행 평균 5.08 MB의 3.09배)은 **(a) 구현 결함이 아니며 (b) 명세 15절 위험 5의 단순 늦은 도착(2배 재전송) 수준도 아닌, (c) 명세의 설계 결함**이다. 명세 10.1절 관문 (c)와 10.3절 직렬화 타이머가 공유 채널 경쟁 수 `n̂_dom = 16`을 빠뜨려 송신 큐에 45 KB(16배 경합 시 실제 배출 32초)를 허용하는 반면, `abandon`이 큐 프레임을 남긴 채 TCP `outstanding`과 창을 즉시 비우고 늦은 ACK의 `rtt_sample`을 건너뛰어 `tcp_rtt_samples = 0`과 `T_stall = 5.0초` 고착을 일으킨다. 12결정 진단 실행으로 `t = 15초` 시점 평균 큐 44,910 B, 포기 1,456회 중 79.8%(1,162회)가 송신 큐 대기 중 포기, `tcp_rtt_samples = 0`, `T_stall` 중앙값 5.0초, `drops = {'abandoned': 1954}`를 실측 확인했다. 조정 동결 전 명세·코드 개정 여부(또는 총괄의 12설정 서브 GHz 진단에서 폭주를 피하는 후보 존재 여부)를 확정해야 한다.
3. **도구 공정성과 우선순위 분리 (MAJOR 1)**: `benchmark_s3_tune.py`, `benchmark_s3_queue.py`, `analysis/g3_decide.py`에는 판정을 통과로 기울이는 재량(팔 제외, 결측 무시, CLI 문턱 변경)이 없다. 다만 `g3_decide.py`의 `read_records`와 `judge`는 우선순위 2·3 보조 팔 파일의 읽기 오류를 전체 `FAIL-KEYS`로 승격시켜 사전등록 7.6절의 우선순위 분리 규칙을 어긴다(거짓 통과가 아니라 거짓 실패 방향).

| 구분 | 건수 | 핵심 내용 | 대표 근거 |
|---|---|---|---|
| BLOCKER | 1 | `sub_ghz_lowrate` 포기 폭증: `(c) 명세의 설계 결함`(관문 (c)·직렬화 타이머의 `n̂_dom` 누락 + `abandon`의 큐 잔류·창 즉시 해제 + `abandon` 뒤 `rtt_sample` 고갈) | `docs/research/proposal/20261202_s3_hybrid_spec.md:88-91, 203, 210-212, 218-222, 360`(`a710c82`), `sim2d_gen3/share.py:704-714, 969-974, 1023-1028`(`ad773ad`), `sim2d_gen3/transport.py:793-801, 1018-1045, 1074-1083`(`ad773ad`) |
| MAJOR | 1 | `g3_decide.py`의 `read_records`/`judge`가 우선순위 2·3 보조 팔 파일 오류를 G3 전체 `FAIL-KEYS`로 승격 | `scripts/gen3/analysis/g3_decide.py:499-511, 528-532`(`0d1935e`), `docs/research/proposal/20261202_s3_prereg.md:221`(`a710c82`) |
| MINOR | 8 | `benchmark_s3_tune.py`의 `s3_expect["tune"]` 미대조, `g3_decide.py`의 "검열 의존" 표기 누락, `TCP` 규격 권고 밖 표시 누락, `phase2_problems` 중첩 null 미검사, `aux` 중복 키 덮어쓰기, `_send_direct` `sort_cells` 미적용, `rho_hat` S-I0b 위치 복사본 미사용, `gate_deferrals["queue"]` 빈 대기 과계산 등 | 6절 표 참조 |

## 1. 명세 충실도 감사

커밋 `ad773ad`, `f6b484e`, `995a36a`의 정책·전송·환경·가드 코드를 명세 v2(`docs/research/proposal/20261202_s3_hybrid_spec.md`, 커밋 `a710c82`) 및 재확인(`docs/research/audits/20261202_A_S3b_spec_recheck.md`, 커밋 `a46458f`)과 행 단위로 대조했다.

### 1.1 핵심 모듈 대조

| 명세 항목 | 명세 기준 (커밋 a710c82) | 구현 확인 결과 | 판정 | 코드 근거 위치 |
|---|---|---|---|---|
| 호출 순서 1~6단계 | `spec.md:85-94`: 자기 칸 흡수 -> 미결 정산 -> 정지 포기 -> 모드 갱신 -> 송신(R/D) -> 요약, 콜백은 장부만 변경 | `enqueue`가 `_absorb_own` -> `_settle_all`(2·3단계) -> `_update_modes` -> `_send_relay`/`_send_direct` -> `_send_summaries` 순으로 실행. 콜백 `on_delivered`, `on_other`는 `self._acting` 설정 뒤 부모 장부 갱신만 수행 | 일치 | `sim2d_gen3/share.py:851-863, 1039-1066`(`ad773ad`) |
| B1 전송 고정·가드 | `spec.md:98-100`: `ACKED_PROTOCOLS`와 `compact`만 허용, `levels.check_share_protocol` 공통 가드 | `levels.check_share_protocol`과 `HybridRahPolicy.enqueue` 모두 `ACKED_PROTOCOLS`와 `compact` 강제 | 일치 | `sim2d_gen3/experiment/levels.py:216-220`(`ad773ad`), `sim2d_gen3/share.py:1041-1043`(`ad773ad`) |
| B2 국소 부하 비 ρ̂ | `spec.md:108-121`: `c=2R+1`, `S_msg=120`, `S_ack=60`, `F̂=|members|-1`, `r̂=median(row>0)`, `n̂_dom` 3분기, `Δt=micro_step_s` | `hybrid_message_sizes`, `rho_hat_value`, `robot_rate`, `rho_hat`이 S1 판정기 `load_ratio`와 같은 연산 순서·상수로 구현됨. 단, S-I0b(`position_receive_prob < 1`)에서 `rho_hat`이 `_pos_view[i]` 대신 `env.agent_positions`를 읽음(S3는 1.0 고정이라 무관, MINOR) | 일치 (MINOR 1) | `sim2d_gen3/share.py:669-683, 866-927`(`ad773ad`), `scripts/gen3/benchmark_s1_judge.py:75-111` |
| B3 모드 전환·체류 | `spec.md:147-152`: 시작 `ρ̂ >= θ_hi`면 R 아니면 D, `θ_hi=0.25`, `θ_lo=0.125`, `T_dwell=30초`, `ρ̂=None` 유지, `mode_lock` 3값 | `rah_mode_start`, `rah_mode_step`, `_update_modes`, `_hybrid_option_schema`가 문턱·체류·`mode_lock`과 로봇-초 누적을 정확히 구현 | 일치 | `sim2d_gen3/share.py:686-701, 744-747, 929-956`(`ad773ad`) |
| R 중계 모드 및 최적화 | `spec.md:157-162`: `SyncBlockPolicy` 선택 규칙(중복·삼각 억제, `cap=400`, `near_cells=40`, 블록 16, 주기 20결정), `design_a=False`에서 `neighbor_relay_syncb`와 비트 동일 | `f6b484e` 최적화에서 후보 1회 스캔 후 `ordered[taken:taken+cap]` 또는 `sorted(ordered[taken:])`로 분할해 이전 구현과 칸·순서 동일. 시험 17번으로 `neighbor_relay_syncb`와 RNG·믿음·장부 비트 동일성 확인 | 일치 | `sim2d_gen3/share.py:1068-1154`(`f6b484e`), `tests/gen3/test_share_hybrid.py:619-649`(`ad773ad`) |
| B4 직접 모드 | `spec.md:168-175`: 자기 센싱 칸만, 같은 성분 끝점 구성원, 분할 지속성(`pending_D` 미삭제), `has` 영구 제거 및 `sync_corrections`, `cap_direct=400`, 1프레임 맞춤(400/300/200/100), `direct=False`, 구성원 블록 요약 | `_send_direct`, `_queue_new_direct`, `_dropped_direct`, `rah_frame_fit`, `_send_summaries`가 명세와 일치. 단, `_send_direct`에 상속 스위치 `sort_cells`가 미적용(S3는 `False` 고정, MINOR) | 일치 (MINOR 1) | `sim2d_gen3/share.py:717-725, 1156-1291`(`ad773ad`) |
| B5 장부 통합 | `spec.md:189-192`: `has` 공유, 대기 목록(`pending`, `pending_D`) 분리, 모드 전환 시 이전 모드 미결(`out_R`, `out_D`) 계속 정산 | `_settle_all`이 모드와 무관하게 `out_R`, `out_D`를 모두 정산하고 공유 `self.has`에 반영 | 일치 | `sim2d_gen3/share.py:1003-1036`(`ad773ad`) |
| A1 창 W와 늦은 묶음 관문 | `spec.md:198-206`: 미결 최대 `W`개 서로소 위치, 관문 (a) `< W`, (b) `conn is None or (not conn.waiting and conn.admits(size))`, 순번 0 임시 메시지로 크기 측정 후 통과 시에만 `_msg_seq` 증가, (c) `queued_bytes*8/(r̂*η) <= 2초`, 요약도 관문 (b) 적용 | `_connection_gate`, `_queue_gate`, `_send_relay`, `_send_direct`, `_send_summaries`가 명세와 일치. `f6b484e`의 `conn.outstanding == 0` 단축 경로는 `TcpConnection.admits` 정의(`transport.py:555-556`)와 동치. 단, `_queue_gate`가 빈 `pend` 검사 전에 `gate_deferrals["queue"]`를 증가시킴(기능 불변, MINOR) | 일치 (설계 결함 3절, MINOR 1) | `sim2d_gen3/share.py:969-990, 1086-1154, 1183-1228, 1272-1289`(`f6b484e`), `sim2d_gen3/transport.py:555-556` |
| A2 정지 상한과 abandon | `spec.md:210-214`: `t - t0 >= T_stall`이면 `transport.abandon(key)` 호출 후 되감기, `abandon`은 `_pending` 제거·`_unack_exhausted` 추가·`abandoned` 증가·`conn.waiting` 제거·`conn.inflight` 시 `_tcp_leave` 호출, 비`pending` 키는 `False` 불변 | `_settle_all`과 `RealisticTransport.abandon`이 명세 문장과 1:1 일치. 단, 큐 프레임 잔류와 `_tcp_on_ack` RTT 누락이 결합해 서브 GHz 폭주를 유발(3절) | 명세 일치 (설계 결함 3절) | `sim2d_gen3/share.py:1023-1028`(`ad773ad`), `sim2d_gen3/transport.py:1018-1045`(`ad773ad`) |
| A3 적응 타이머 | `spec.md:218-221`: `clamp(κ(SRTT+4RTTVAR), T_lo, 30)`, 무표본·비TCP 시 `T_ser = 8*1500/(r̂_ij*η)+1초`, 속도 미상 시 `T_hi` | `rah_stall_timer`, `stall_timer`, `_pair_rate`, `transport.rtt_estimate`가 명세 식과 정확히 일치 | 명세 일치 (설계 결함 3절) | `sim2d_gen3/share.py:704-714, 882-889, 959-967`(`ad773ad`), `sim2d_gen3/transport.py:1009-1016`(`ad773ad`) |
| A5 보류 시간 분리 | `spec.md:226`: `design_a=True`이면 `hold = T_stall + 1초`, `False`이면 `protocol.ack_timeout_s` | `hold = (self.stall_timer(...) + 1.0) if self.design_a else hold_default` | 일치 | `sim2d_gen3/share.py:1079, 1089`(`ad773ad`) |
| 옵션 스키마·교차 검사·기록 | `spec.md:235-261`: 지연 `OptionSpec`, `validate_options` 분기, `theta_lo < theta_hi`, `stall_floor_s <= stall_cap_s`, `self.options = dict(given)` | `_LazyOptionSchema`, `_hybrid_option_schema`, `_hybrid_cross_check`, `validate_options` 분기, `self.options = dict(given)` 모두 일치. 18개 옵션 형·기본값·범위 일치 | 일치 | `sim2d_gen3/share.py:728-773, 806-812, 1341-1342, 1366-1370`(`ad773ad`) |
| C1 콜백 차단·지문 | `spec.md:271, 280`, `A_S3b_spec_recheck.md:73`: `_CALLBACK_BLOCKED`에 `abandon` 추가, `_transport_mark`에 `_pending`, `_unack_exhausted`, `_drops.get("abandoned", 0)`(키 미생성) 추가 | `env.py:150`에 `"abandon"` 추가, `env.py:162-165`에 `int(drops.get("abandoned", 0))`로 키 미생성 구현 | 일치 | `sim2d_gen3/env.py:150, 162-165, 259-277`(`ad773ad`) |

### 1.2 명세 시험 38개 표본 점검 및 독립 실행 결과

명세 13절(`spec.md:301-340`, 커밋 `a710c82`)의 38개 시험 이름이 `tests/gen3/test_share_hybrid.py`(1~26번 + 18번 보조)와 `tests/gen3/test_s3_decide.py`(27~38번 + 28번 보조)에 빠짐없이 구현됐으며, 형식적 단언(항진 검사) 없이 실제 성질과 경계값을 검사하는지 전수 확인했다.

```powershell
# 실행 명령 (git archive 995a36a를 %TEMP% 새 폴더에 풀어 실행, PYTHONDONTWRITEBYTECODE=1)
C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -m pytest tests/gen3/test_share_hybrid.py tests/gen3/test_s3_decide.py tests/gen3/test_share_baselines_common.py tests/gen3/test_share_baselines_contract.py -q -p no:cacheprovider
```

```text
........................................................................ [ 69%]
...............................                                          [100%]
103 passed in 139.39s (0:02:19)
EXIT=0
```

| 시험 구간 | 실제 성질 검증 점검 결과 | 미비점(표본 관찰) | 근거 위치 |
|---|---|---|---|
| 1~5번 (ρ̂·모드) | 7개 프로필 `load_ratio["rho_lo"]` 상대오차 `1e-12` 일치, 비국소 값 변조 불변·국소 값 변경 반영, 5.2절 표, 체류·히스테리시스·`None` 궤적, `mode_lock` 검증 | 없음 | `tests/gen3/test_share_hybrid.py:100-192`(`ad773ad`) |
| 6~11번 (직접 모드·장부) | 자기 칸 전용·성분 한정·`direct=False`·MTU 검증, `exhausted`/포기 되감기와 분할 지속성의 `all_pairs` 대조, 420칸 흩어짐 축소, 완전/부분 블록 요약과 `sync_corrections`, 모드 전환 정산, R-D-R 사슬 전달 검증 | 없음 | `tests/gen3/test_share_hybrid.py:196-403`(`ad773ad`) |
| 12~17번 (설계 A·동등성) | `W=3` 서로소·독립 확인, `conn is None`/`waiting`/`admits`/`queue`/요약 관문 및 실제 에피소드 `max(waiting)==0`, 정확히 4초 대기/5초 포기, TCP 후퇴 RTO 격리, `ack_timeout_s` 2초/10초 불변, 30스텝 `Gen3Env` 비트 동일성 검증 | 없음 | `tests/gen3/test_share_hybrid.py:407-649`(`ad773ad`) |
| 18~20번 (전송 추가분) | 3개 확인 규약 포기·모르는/확인 키 불변·늦은 ACK, `conn.waiting` 미송신·`inflight` 방출, 미사용 시 `abandoned` 키 부재·지표/RNG 불변, `rtt_estimate` 읽기 전용 검증 | 없음 | `tests/gen3/test_share_hybrid.py:674-760`(`ad773ad`) |
| 21~26번 (계약·경계) | 3개 콜백 x `{send, abandon}` 부작용 전 차단, `_transport_mark` 우회 변조 검출, SHUTDOWN/비내보내기 능력, 17개 잘못된 옵션 3경로 거부·가드, `arm_id` 정규화·런타임 검사, 14개 사전+`wire_state`+`beliefs`+6개 전송 접근자 소유권 대리 객체 검증 | 26번에 `cluttered_degraded` 조건(`share.py:913-916` 경로)이 빠져 있음(MINOR) | `tests/gen3/test_share_hybrid.py:764-1080`(`ad773ad`) |
| 27~38번 (판정·조정·동결) | 8x7x30x5x2 완전 행렬 PASS, FAIL 코드 10종 개별 주입, 비열등 3조건 경계, `B=10000` `k=249/250` 및 정책별 `1.0001` 경계, `g2_decide` 색인 SHA-256 일치, 바이트 `1.201`/`1.20`, 실제 하네스 행 고정 입력(`s3_real_rows.jsonl`) 식별·값 검사, 13개 값 변조, 우선순위 분리, 선택식·지도 군집 SE·0 분모·CUR 실패, 동결 거부 검증 | 35번(`test_g3_priority_split`)이 `judge_records`만 호출해 `read_records`의 보조 팔 파일 읽기 오류 승격(MAJOR 1)을 놓침 | `tests/gen3/test_s3_decide.py:68-556`(`0d1935e`) |

## 2. 정보 경계와 공정성 감사

| 점검 항목 | 확인 결과 | 판정 | 근거 위치 |
|---|---|---|---|
| ρ̂의 국소 정보 한정 | `rho_hat`은 `comm_state.component_id`(I0), `wire_state.rate_bps[i]`와 `adjacency[i]`(i 행만), `link_profile.{cs_range_m, cell_size_m, mac_efficiency}`, `beliefs[i].shape`, `agent_positions[others]`(같은 성분 구성원, I0), `lidar_radius`, `micro_step_s`만 읽는다. 다른 로봇의 링크 행·믿음·정책 사전을 읽지 않는다 | 적합 (S-I0b 경로만 MINOR) | `sim2d_gen3/share.py:872-928`(`ad773ad`), `tests/gen3/test_share_hybrid.py:114-138, 914-1080`(`ad773ad`) |
| 타이머·관문 국소 정보 한정 | `stall_timer`는 `transport.rtt_estimate(i, j)`(자기 연결 `(i, j)` 표본 `srtt`, `rttvar`만, 읽기 전용)와 `_pair_rate(i, j)`(i 행만)를 읽는다. `_queue_gate`는 `transport.queued_bytes(i)`, `_connection_gate`는 `transport.tcp_connection(i, j)`만 읽는다. `_settle_all`은 자기 `out_R`/`out_D` 키(`key[0] == i`)에만 `abandon`을 부른다 | 적합 | `sim2d_gen3/share.py:959-990, 1009-1036`(`ad773ad`), `sim2d_gen3/transport.py:1004-1045`(`ad773ad`) |
| 다른 로봇 객체 직접 접근 경로 | `HybridRahPolicy` 전체에서 `env.beliefs[i]`, `env._own_log[i]`, `know[i]`, `stamp[i]`, `own_ptr[i]`는 모두 처리 중인 로봇 `i`(`self._acting`)로만 색인되며, 콜백에서는 `message.receiver`로만 색인된다. 다른 로봇의 내부 상태를 읽는 우회 경로 없음 | 적합 | `sim2d_gen3/share.py:775-1292`(`ad773ad`), `tests/gen3/test_share_hybrid.py:1044-1080`(`ad773ad`) |
| 기준선 대비 하이브리드 전용 정보 | `hybrid_rah`는 `rtt_estimate`, `tcp_connection`, `queued_bytes`, `abandon`, `wire_state.rate_bps[i]`, `LinkProfile.{mac_efficiency, cs_range_m}`를 읽는다(`all_pairs`, `RP`, `RS`는 미사용). 모두 로봇 자신의 국소 정보(I0 범위)이며 명세 4절·5.3절·12.3절·16절과 사전등록 0절·14절에 교차 계층 기여와 한계로 사전 공개되어 있다 | 사전 공개된 교차 계층 비대칭(위반 아님) | `docs/research/proposal/20261202_s3_hybrid_spec.md:99, 141, 295, 368`(`a710c82`), `docs/research/proposal/20261202_s3_prereg.md:10, 346`(`a710c82`) |
| 기존 정책 경로의 `abandon`/`rtt_estimate` 미호출 | `git grep` 전수 검색 결과 `sim2d_gen3/`와 `scripts/`에서 `abandon`과 `rtt_estimate` 호출처는 `HybridRahPolicy`(`share.py:963, 1025`)뿐이다. `env.py:165`는 `drops.get("abandoned", 0)`로 키를 만들지 않으며 기존 정책은 `_guarded_policy` 밖이다 | 적합 | `sim2d_gen3/share.py:963, 1025`(`ad773ad`), `sim2d_gen3/env.py:150-165`(`ad773ad`), `tests/gen3/test_share_hybrid.py:735-743`(`ad773ad`) |

## 3. 서브 GHz 포기 폭증 원인 분석 (중요)

구현 보고서 5절(`docs/research/proposal/20261202_s3_impl_report.md:46, 53`, 커밋 `2207995`)의 `sub_ghz_lowrate` 스모크 결과(정지 포기 15,920회, 중복 칸 비율 0.93, 평균 지연 28.8초, 생성 바이트 15.68 MB, 벽시계 515.3초; 현행 평균 5.08 MB의 3.09배)를 코드와 명세로 분석하고 짧은 진단 실행으로 검증했다.

### 3.1 판정: (c) 명세의 설계 결함

| 후보 원인 | 판정 | 근거 |
|---|---|---|
| (a) 구현 결함 | **아님** | `_queue_gate`(`share.py:974`), `rah_stall_timer`(`share.py:708-714`), `_settle_all`(`share.py:1024-1028`), `enqueue` 순서(3단계 포기 -> 5단계 송신, `share.py:1051-1062`), `transport.abandon`(`transport.py:1026-1045`, 큐 프레임 유지 + `_tcp_leave`) 모두 명세 v2 문장과 1:1 일치한다. |
| (b) 명세대로의 동작(명세 15절 위험 5) | **불충분(과소 서술)** | 명세 15절 위험 5(`spec.md:360`)는 "포기된 메시지가 늦게 도착하면 같은 칸이 두 번 갈 수 있다"는 산발적 이중 송신만 예상했고, 10.3절(`spec.md:222`)은 "큐 대기 포함 SRTT 수 초에서는 `κ(SRTT+4RTTVAR)`가 `T_lo`보다 커서 가짜 포기를 줄인다"고 전제했다. 실제 현상은 이 전제가 구조적으로 깨지며 일어나는 양의 되먹임 혼잡 붕괴(중복률 0.93, 생성 바이트 3.09배)다. |
| **(c) 명세의 설계 결함** | **해당 (BLOCKER 1)** | 명세의 세 규칙(10.1절 관문 (c), 10.2절 `abandon`, 10.3절 적응 타이머)이 `sub_ghz_lowrate`의 16대 단일 CSMA 채널(`cs_range_m = 7000 m`, `n̂_dom = 16`)과 `transport.py`의 RTT 계측 시점(`_source_done`)에서 구조적으로 충돌한다. |

### 3.2 세 가지 구조적 결함의 연쇄 기전

| 번호 | 명세 결함 위치 (커밋 a710c82) | 코드 동작 위치 | 산술 및 기전 |
|---|---|---|---|
| 1 | 10.1절 관문 (c)(`spec.md:203`): `queued_bytes(i) x 8 / (r̂_i x η) <= 2초`; 10.3절 직렬화 타이머(`spec.md:220`): `T_ser = 8 x 1500 / (r̂_ij x η) + 1초` | `sim2d_gen3/share.py:711, 974`(`ad773ad`), `sim2d_gen3/transport.py:838-843` | 두 식 모두 공유 채널 경쟁 수 `n̂_dom = 16`을 나누지 않는다. `sub_ghz_lowrate`(`r̂ ∈ [150k, 300k]`, `η = 0.6`)에서 관문 (c)는 송신 큐에 `2.0 x 180,000 / 8 = 45,000 B`(150 kbps에서는 22,500 B)를 허용하지만, 16대 경합(`finish = now + base*(1+15)`)에서 실제 배출 시간은 `2.0 x 16 = 32.0초`다. 반면 `T_ser`는 1.07~1.13초라 `κ = 4`에서도 `T_stall = T_lo = 5.0초`로 고정된다. |
| 2 | 10.3절 적응 타이머 전제(`spec.md:218-222`): "큐 대기 포함 SRTT 수 초에서는 ... 가짜 포기를 줄인다" | `sim2d_gen3/transport.py:793-801, 1029, 1067, 1074-1083`(`ad773ad`), `sim2d_gen3/share.py:1024, 1150`(`ad773ad`) | 첫째, `_tcp_start[key]`는 프레임이 **송신 큐를 다 빠져나간 뒤**(`_source_done`) 기록되므로 `SRTT`에 송신 큐 대기가 들어가지 않는다(명세 10.3절 전제와 불일치). 둘째, `t - t0 >= T_stall(5초)`에 `abandon`이 `_pending[key]`를 지우므로(`transport.py:1029`), 늦게 돌아온 ACK에서 `_tcp_on_ack`이 `pending is None`으로 조기 반환해(`transport.py:1075-1077`) **`conn.rtt_sample`이 한 번도 불리지 않는다**(RTT 표본 고갈). 그래서 `T_stall`이 `T_lo = 5초`에 영구 고착된다. |
| 3 | 10.2절 `abandon`(`spec.md:211-212`) + 3절 호출 순서(`spec.md:88-91`): 큐 프레임은 남기고 `_tcp_leave`로 미결 바이트와 창을 비운 직후 5단계 송신 | `sim2d_gen3/transport.py:1029-1036, 1089-1091`(`ad773ad`), `sim2d_gen3/share.py:1024-1028, 1051, 1062`(`ad773ad`) | 송신 큐에 32초 분량이 쌓인 상태에서 5초마다 `abandon`이 큐 프레임을 남긴 채 `out_R` 창과 `conn.outstanding`을 즉시 비운다(`cwnd` 축소도 없음). 같은 `enqueue`의 5단계에서 `_send_relay`가 같은 칸을 새 메시지로 즉시 재발행해 45 KB 큐를 다시 채우므로, 같은 칸이 5초마다 복제되어 채널과 ACK 큐를 포화시킨다. |

### 3.3 짧은 진단 스모크 검증 (사본 1회, 12결정 상한)

`git archive 995a36a` 임시 사본에서 `sub_ghz_lowrate` 16대 짧은 에피소드(최대 12결정, 기본 소형 지도라 4결정 20초에 종료, 벽시계 약 10초)에 `abandon` 호출 시 송신 큐 잔류 여부 추적기를 붙여 실행했다.

```powershell
# 실행 명령 (임시 사본 s3_audit_10830aaf에서 실행, PYTHONDONTWRITEBYTECODE=1)
# Gen3Env(num_agents=16, link_profile='sub_ghz_lowrate', share_policy='hybrid_rah',
#         protocol=ProtocolConfig('tcp_like', encoding='compact', tcp_initial_rto_s=1.0))
# 최대 12결정, FrontierBaseline('r0_nearest'), seed=0
```

```text
dec=1 t=5s q_mean=12318B q_max=17250B abandons=59 in_q=59/59 conns=240 sampled=0 srtt_med=None T_stall_med=5.0 dup=8882/22979 app_gen=201700 gates={'connection': 1, 'queue': 0, 'summary': 0}
dec=3 t=15s q_mean=44910B q_max=45932B abandons=1456 in_q=1162/1456 conns=240 sampled=0 srtt_med=None T_stall_med=5.0 dup=45174/63166 app_gen=872046 gates={'connection': 156, 'queue': 334, 'summary': 0}
FINAL: lat_mean= 5.197 lat_max= 13.956 tcp_rtt_samples= 0 tcp_timeouts= 457 drops= {'abandoned': 1954} app_gen= 975108 app_deliv= 304089
```

실측 결과는 3.2절 산술과 정확히 일치한다: `t = 15초`에 평균 큐가 이론 상한 45,000 B에 정확히 수렴(`44,910 B`)했고, 포기 1,456건 중 1,162건(79.8%, `t = 5초`에는 59/59 = 100%)이 아직 송신자 자기 큐에서 출발조차 못한 채 포기됐으며, 240개 연결 전체에서 `tcp_rtt_samples = 0`, `T_stall_med = 5.0초`에 고착됐다. 손실·단절·오버플로 폐기는 0건이고 폐기 1,954건 전부가 자가 유발 `abandoned`였다.

## 4. 도구 감사 (조정 선택기, 실행기, G3 판정기)

커밋 `0d1935e`의 `scripts/gen3/benchmark_s3_tune.py`, `scripts/gen3/benchmark_s3_queue.py`, `scripts/gen3/analysis/g3_decide.py`, `sim2d_gen3/share_baselines/arm.py`, `scripts/gen3/run_benchmark.py`와 고정 입력 `tests/gen3/fixtures/s3_real_rows.jsonl`을 사전등록 v2(`20261202_s3_prereg.md`, `20261202_s3_prereg.json`, 커밋 `a710c82`)와 대조했다.

| 도구·항목 | 사전등록 기준 (커밋 a710c82) | 구현 확인 결과 | 판정 | 근거 위치 |
|---|---|---|---|---|
| `benchmark_s3_tune.py`: 선택식 (5.5절) | CUR 정규화 `z`, 84에피소드 평균, 검열 `<= 2/12`, 지도 6장 군집 `SE = sd(d, ddof=1)/sqrt(6)`, 대역 `S`, 25결정 생성 바이트 및 제어 바이트 정규화(분모 CUR 25결정 생성 바이트), 분모 0 규칙, 동결 순서, CUR 2회 실패 시 `FAIL-INFEAS` | `selection_rule`, `feasibility`, `_ratio`, `select_all`이 모든 항·분모 0 규칙·동결 순서를 정확히 구현. `check_d95_censor`(짧은 궤적 검열 거부 포함)와 `_episode_of` 재사용 | 일치 | `scripts/gen3/benchmark_s3_tune.py:296-403`(`0d1935e`), `scripts/gen3/tune_select.py:349-366, 538-559` |
| `benchmark_s3_tune.py`: 두 식별 경로 (5.6절) | `all_pairs` 행은 팔 키 부재(C9) 확인 뒤 `protocol_record` 정규화 재계산, 비기본 팔은 `arm_id_of_identity` 재해시, `CUR`과 `E2E00/E2E03` 구분 | `arm.protocol_record_of_config`, `arm.all_pairs_identity_of_row`, `row_arm_id`, `tuning_table`의 `(cond, arm_id, params_key)` 3원 키로 정확히 구분. `s3_real_rows.jsonl`로 실증 | 일치 | `sim2d_gen3/share_baselines/arm.py:147-172`(`0d1935e`), `scripts/gen3/benchmark_s3_tune.py:173-233`(`0d1935e`), `tests/gen3/test_s3_decide.py:461-493`(`0d1935e`) |
| `benchmark_s3_tune.py`: 동결 검사 범위 | 사전등록 10절 6: 조정 단계도 같은 동결 사용 | `read_stage_rows`가 `queue_state.json` `ended`, `meta.plan_id`, `meta.harness_sha256`을 검사하나, `benchmark_s3_queue.py:324`가 동결한 `s3_expect["tune"]`과 `source_problems`, `plan_file_problems`, `meta.maps`는 읽지 않음 | MINOR | `scripts/gen3/benchmark_s3_tune.py:418-483`(`0d1935e`), `scripts/gen3/benchmark_s3_queue.py:324-325`(`0d1935e`) |
| `benchmark_s3_tune.py`: TCP 규격 권고 밖 표시 | 사전등록 5.3절(`prereg.md:104`): `tcp_max_rto_s` 10초·2초 선택 시 "규격 권고 밖 조정" 표시 | `selected_record`에 해당 표시 로직 없음(선택 결과에는 무관) | MINOR | `scripts/gen3/benchmark_s3_tune.py:406-414`(`0d1935e`), `docs/research/proposal/20261202_s3_prereg.md:104`(`a710c82`) |
| `benchmark_s3_queue.py`: 2단계 동결·계획·실행 | 사전등록 1절·10절·13절: 조정/평가 2단계 동결(`phase2_freeze`, 1단계 불변), `checkpoints: [25]`, 하네스·소스·팔 소스 해시 불일치 및 계획 파일 변조 시 거부, `stdout=DEVNULL`, 스레드 1, 우선순위 1->2->3 및 18시간 마감, 1회 자동 재시도 | `write_phase2`(1단계 불변 단언 및 정규 레이아웃 확인), `cmd_freeze`, `expectations`, `plan_shards`, `verify_queue`, `launchable`, `cmd_run` 모두 일치. 실제 `s3_real_rows.jsonl` 3행 대조에서 `expectations()`가 `conditions`·`env`·`protocol_config` 완전 일치(`cond_diff={}`, `env_diff={}`, `pc_diff=False`) | 일치 | `scripts/gen3/benchmark_s3_queue.py:104-530`(`0d1935e`), `scripts/gen3/run_benchmark.py:104-105`(`0d1935e`) |
| `g3_decide.py`: FAIL 코드 10종과 순서 | 사전등록 7.6절(`prereg.md:208-222`, `prereg.json:934-945`): 10개 코드, `PASS`/`FAIL` 이진 상태, 보류 없음 | `FAIL_ORDER` 10개 코드·순서·이진 상태·첫 줄 형식(`G3: <PASS|FAIL> (...)`) 일치. 동결/조정/키/결측/값 코드 존재 시 통계 미계산 | 일치 | `scripts/gen3/analysis/g3_decide.py:54-56, 257-259, 390-402`(`0d1935e`) |
| `g3_decide.py`: (a) 12칸, (b) 126/84/42칸, (c) 14칸 | (a) 12칸 풀링 `p_sup <= 0.025` 및 R1·R1+AB 점추정 `<= 1.00`; (b) 126칸 `no_worse_cell` 3조건, 84칸 `c_H <= min(c_B+0.02, 0.05)`, 42칸 `c_B <= 0.25`(`FAIL-BCENS`); (c) 7조건 x 2지표 `<= 1.20`; 부트스트랩 `g2_decide` 재사용(`B=10000`, `PCG64(20261201)`, 공통 색인 1회 생성) | 모든 칸 수(12, 126, 84, 42, 14), 문턱, `g2_decide` 재사용, 부호 방향, 보고 항목(정책별 24칸, 25결정 지식 비, 제거 비교, 무선 시도 바이트) 일치. 단, 검열 민감도에서 표시 변화 시 `"검열 의존"` 라벨 비교가 누락됨(MINOR) | 일치 (MINOR 1) | `scripts/gen3/analysis/g3_decide.py:38-46, 209-218, 263-394`(`0d1935e`), `scripts/gen3/analysis/g2_decide.py:100-164` |
| `g3_decide.py`: 우선순위 2·3 분리 | 사전등록 7.6절(`prereg.md:221`, `prereg.json:908`): 보조 팔 결측·오류는 해당 보조 표만 생략하고 G3 상태를 바꾸지 않음 | `judge_records` 내부는 올바르게 격리하나, 디스크 로더 `read_records`가 우선순위 2·3 샤드의 읽기 오류(`OSError`/`ValueError`)와 미계획 단위를 `problems`에 넣고 `judge()`가 이를 무조건 `FAIL-KEYS`·`FAIL`로 승격시킴(임시 폴더 재현 확인). `decide_table`도 보조 팔 중복 키를 생략 대신 덮어씀(MINOR) | **MAJOR 1** (MINOR 1) | `scripts/gen3/analysis/g3_decide.py:245-247, 483-533`(`0d1935e`) |
| 판정 통과 우회 재량 점검 | CLI·함수에 팔 제외, 결측 무시, 문턱/표본수 완화 인자가 없어야 함 | 세 도구 CLI 모두 `--out-root`, `--prereg`, `--out`/`--stage`/`--write` 등 필수 경로·실행 인자만 받으며, 문턱·팔 목록·`B=10000`은 코드 상수·사양 JSON에 고정되어 통과로 기울일 재량 없음 | 적합 | `scripts/gen3/benchmark_s3_tune.py:486-499`, `scripts/gen3/benchmark_s3_queue.py:555-576`, `scripts/gen3/analysis/g3_decide.py:536-562`(`0d1935e`) |
| 실제 행 고정 입력 검사 | 실제 하네스 행(`tests/gen3/fixtures/s3_real_rows.jsonl`)으로 식별·값 경로 검증 | 4행(CUR, E2E00, hybrid 기본, H00; 모두 `train_v2`, `rate1e4`, `d95=68/68/56/56`, `checkpoints["25"]` 포함)으로 시험 33·34·37번 통과. 단, 3·4행의 `arm_identity.source`는 `0d1935e` 직전 해시(`c5e935c5...`)라 시험이 고정 입력 내부에서 `src`를 꺼내 대조함(MINOR) | 일치 (MINOR 1) | `tests/gen3/fixtures/s3_real_rows.jsonl:1-4`, `tests/gen3/test_s3_decide.py:348-355, 383-385, 461-470`(`0d1935e`) |

```powershell
# 도구 대조 검증 명령 (임시 사본 s3_audit_10830aaf에서 실행)
# 1) s3_real_rows.jsonl 0(CUR), 1(E2E00), 3(H00) vs benchmark_s3_queue.expectations()
# 2) 우선순위 3 샤드(s3e_HR_r4_s0) 손상 jsonl에 대한 g3_decide.read_records() 호출
```

```text
EXPECT_KEYS: ['s3t_CUR_r4', 's3t_E2E00_r4', 's3t_H00_r4']
REAL[0] vs s3t_CUR_r4: cond_diff={} env_diff={} pc_diff=False id_bad=None
REAL[1] vs s3t_E2E00_r4: cond_diff={} env_diff={} pc_diff=False id_bad=None
REAL[3] vs s3t_H00_r4: cond_diff={} env_diff={} pc_diff=False id_bad=arm_identity source differs from the frozen arm source
P3_UNREADABLE_PROBS: ['s3e_HR_r4_s0/u1: unreadable (Expecting property name enclosed in double quotes: line 1 column 2 (char 1))']
```

## 5. 기존 결과 불변 확인 (102쌍 회귀)

구현 보고서 4절(`docs/research/proposal/20261202_s3_impl_report.md:32-37`)과 `outputs/gen3/gen37_regress_20261202/`의 `cmp3_0~7.json`, `cmp4_0~7.json`, `cmp3_run.log` 및 Git 트리 해시를 직접 대조했다.

| 회귀 묶음 | 기록 트리 해시 (`cmp3_run.log`) | 대응 커밋 트리 해시 (`git rev-parse`) | 기준 커밋 | 비교 쌍 합계 | 불일치 / 문제 | 판정 | 근거 위치 |
|---|---|---|---|---|---|---|---|
| `cmp3_0~7.json` | `b851af3a254770192a2a3707fdf3077319884d79` | `ad773ad^{tree}` = `b851af3a254770192a2a3707fdf3077319884d79` | `96e920d190de26a7a076a826e34242d800038f21` | `13 x 6 + 12 x 2 = 102` | `0 / 0` (8/8 PASS) | 일치 | `outputs/gen3/gen37_regress_20261202/cmp3_run.log:1-2`, `cmp3_0.json`~`cmp3_7.json` |
| `cmp4_0~7.json` | `29410598ab1903c9d3b3c80cb68da9c3957136a5` | `995a36a^{tree}` = `29410598ab1903c9d3b3c80cb68da9c3957136a5` | `96e920d190de26a7a076a826e34242d800038f21` | `13 x 6 + 12 x 2 = 102` | `0 / 0` (8/8 PASS) | 일치 | `outputs/gen3/gen37_regress_20261202/cmp3_run.log:3-4`, `cmp4_0.json`~`cmp4_7.json` |

`HEAD` 커밋 `2207995`는 `docs/research/proposal/20261202_s3_impl_report.md`만 추가했으므로 모든 코드 파일은 `995a36a`와 동일하며, 기존 팔 102쌍 회귀 불변이 확인된다.

## 6. 발견 사항 목록 (BLOCKER, MAJOR, MINOR)

### 6.1 BLOCKER (1건)

| ID | 대상 | 결함 요약과 근거 | 정확한 수정 문장 |
|---|---|---|---|
| BLOCKER-1 | `docs/research/proposal/20261202_s3_hybrid_spec.md:203, 211-212, 218-222`(`a710c82`), `sim2d_gen3/share.py:704-714, 969-974, 1023-1028`(`ad773ad`), `sim2d_gen3/transport.py:1018-1045, 1074-1083`(`ad773ad`) | `sub_ghz_lowrate` 포기 폭증은 **(c) 명세의 설계 결함**이다. 관문 (c)와 직렬화 타이머가 공유 채널 경쟁 수 `n̂_dom = 16`을 빠져 45 KB(실제 배출 32초)를 허용하고, `abandon`이 큐 프레임을 남긴 채 `conn.outstanding`과 창을 즉시 비우며 `_tcp_on_ack`의 `rtt_sample`을 건너뛰어 `tcp_rtt_samples = 0`과 `T_stall = 5.0초` 고착을 만든다. 현 상태로 조정·평가를 진행하면 `sub_ghz_lowrate`에서 바이트 3배 이상 폭증(G3 (c) 1.20배 실패 위험)과 에피소드당 벽시계 약 8배 팽창(515초 대 추정 64.9초)을 초래한다. | 조정 동결 전 명세 v2를 v3로 개정해 다음 세 가지를 반영한 뒤 구현과 회귀를 다시 검증한다(단, 총괄의 12설정 서브 GHz 진단에서 현 격자 후보 중 폭주와 1.20배·벽시계 초과가 모두 해소됨이 실증되면 그 근거를 기록해 v2 진행 여부를 결정한다): (1) 10.1절 관문 (c)의 큐 대기 시간 식을 `queued_bytes(i) x 8 x n̂_dom,i / (r̂_i x η) <= τ_q`로, 10.3절 무표본 직렬화 식을 `T_ser = 8 x S_max x n̂_dom,i / (r̂_ij x η) + 1초`로 수정해 공유 채널 경합을 반영한다; (2) 10.2절 `abandon(key)`은 아직 송신 시작 전인 자기 큐(`_queues[origin]`)의 해당 키 프레임을 제거해(`_queued_bytes`와 `_live`, `_source_left` 정합성 유지) 포기된 메시지가 송신 큐에서 계속 전파·복제되는 현상을 차단하거나, 송신 큐에 남아 있는 동안에는 `abandon`하지 않도록 정지 나이 기산·조건을 제한한다; (3) 10.3절 적응 타이머가 큐 대기와 늦은 ACK 지연을 반영하도록 `abandon`된 메시지의 늦은 ACK에서도 비재전송 표본을 반영하거나, 큐 대기 상한이 `T_stall`을 넘지 않도록 (1)로 상한을 묶는다. |

### 6.2 MAJOR (1건)

| ID | 대상 | 결함 요약과 근거 | 수정 방향 |
|---|---|---|---|
| MAJOR-1 | `scripts/gen3/analysis/g3_decide.py:499-511, 528-532`(`0d1935e`), `docs/research/proposal/20261202_s3_prereg.md:221`(`a710c82`) | `read_records`가 우선순위 2·3 보조 팔 샤드(`TCP_P1`, `DDS_P1`, `HR`, `HD`)의 손상된 `.jsonl`/`.meta.json` 또는 미계획 단위를 전역 `problems` 목록에 추가하고, `judge()`가 이를 무조건 `FAIL-KEYS`와 `state = "FAIL"`로 승격시킨다. 18시간 마감이나 `STOP_QUEUE` 중 보조 팔 파일이 깨지면 우선순위 1이 완전해도 G3가 거짓 FAIL이 된다. | `read_records`에서 `s.get("arm")`이 `P2_ARMS + P3_ARMS`인 샤드의 읽기 오류·미계획 단위는 전역 `problems`(`FAIL-KEYS`) 대신 별도 `aux_problems[arm]`으로 반환해 `judge_records`의 `aux_errors`로 넘기고, `test_g3_priority_split`에 `judge()`/`read_records()` 경로 시험을 추가한다. |

### 6.3 MINOR (8건)

| ID | 대상 | 결함 요약과 근거 | 수정 방향 |
|---|---|---|---|
| MINOR-1 | `scripts/gen3/benchmark_s3_tune.py:418-483`(`0d1935e`), `scripts/gen3/benchmark_s3_queue.py:324`(`0d1935e`) | `freeze --stage tune`이 `phase2_freeze.s3_expect["tune"]`을 동결하지만 `benchmark_s3_tune.py`의 `select`는 `s3_expect["tune"]`, `source_problems`, `plan_file_problems`, `meta["maps"]`를 대조하지 않는다. | `cmd_select`에서 `source_problems`, `plan_file_problems`, `meta["maps"]`와 `s3_expect["tune"]` 대조를 추가한다. |
| MINOR-2 | `scripts/gen3/analysis/g3_decide.py:293-308, 326, 341`(`0d1935e`), `docs/research/proposal/20261202_s3_prereg.md:228`(`a710c82`) | 검열 민감도 보고에서 주 분석과 표시가 다를 때 `"검열 의존"`을 붙이라는 사전등록 7.7절 규칙이 구현되지 않았고, `cells["no_harm"]`에 주 분석 6단계 표시가 빠져 있다. | `cells["no_harm"]`에 주 분석 `label`을 추가하고 `excl_censored`가 사전일 때 `label != main_label`이면 `censor_dependent: True`("검열 의존")를 기록한다. |
| MINOR-3 | `scripts/gen3/benchmark_s3_tune.py:406-414`(`0d1935e`), `docs/research/proposal/20261202_s3_prereg.md:104`(`a710c82`) | `TCP` 선택값이 `tcp_max_rto_s` 10초 또는 2초일 때 "규격 권고 밖 조정" 표시를 남기는 로직이 없다. | `selected_record`의 `TCP` 항목에 `rfc6298_outside_advisory` 표시를 덧붙인다. |
| MINOR-4 | `scripts/gen3/analysis/g3_decide.py:130-137, 245-247, 439, 458`(`0d1935e`) | (a) `phase2_problems`가 `phase2_freeze` 필수 키 6개 누락 및 중첩 `null`을 검사하지 않음; (b) `decide_table`이 보조 팔 중복 키를 생략 대신 조용히 덮어씀; (c) `rec["rows"]`에 비사전 JSON 행이 섞이면 `zip(rec["rows"], all_keys)`가 어긋남. | 필수 키 집합·재귀 `null` 검사, 보조 팔 중복 키 시 `aux_errors` 격리, `row_keys` 길이 일치 보장을 추가한다. |
| MINOR-5 | `sim2d_gen3/share.py:1212-1223`(`ad773ad`), `docs/research/proposal/20261202_s3_hybrid_spec.md:254`(`a710c82`) | 상속 옵션 `sort_cells=True`가 `_send_relay`에는 적용되나 `_send_direct`에는 미적용이다(S3는 `False` 고정). | S2 S-ORD 확장 전 `_send_direct`에도 `sort_cells` 정렬을 적용한다. |
| MINOR-6 | `sim2d_gen3/share.py:913, 1052-1055`(`ad773ad`), `docs/research/proposal/20261202_s3_hybrid_spec.md:253`(`a710c82`) | `position_receive_prob < 1.0`(S-I0b)일 때 `_update_modes`가 `_update_position_view`보다 먼저 불리고 `rho_hat`이 `_pos_view[i]` 대신 `env.agent_positions`를 읽는다(S3는 1.0 고정). | S2 S-I0b 확장 전 `_update_position_view`를 `_update_modes` 앞으로 옮기고 `rho_hat`이 `lossy` 시 `_pos_view[i]`를 읽게 한다. |
| MINOR-7 | `sim2d_gen3/share.py:1091-1093, 1188-1190`(`f6b484e`) | `gate_deferrals["queue"]`가 `pend`·`cand` 비어 있음 확인 전에 증가해 실제로 보낼 칸이 없는 쌍까지 관문 지연으로 센다(송신 결정 불변). | `if not pend:` 또는 `if not cand:` 이후로 관문 (c) 집계 시점을 옮긴다. |
| MINOR-8 | `tests/gen3/test_share_hybrid.py:1056`(`ad773ad`), `tests/gen3/fixtures/s3_real_rows.jsonl:3-4`(`0d1935e`) | `test_rah_information_boundary`에 `cluttered_degraded`(`share.py:913-916` 경로)가 없고, `s3_real_rows.jsonl` 3·4행의 `arm_identity.source`가 `0d1935e` 이전 해시라 현재 `code_hashes()["arm_source_sha256"]`와 다르다. | `cluttered_degraded` 파라미터를 추가하고, 팔 소스 동결 후 `s3_real_rows.jsonl`을 재생성한다. |

## 7. 확인 범위와 UNVERIFIABLE

| 항목 | 내용 |
|---|---|
| 감사 대상 커밋 | `ad773ade0f2c7e185a4b351d76325860f803dfe8`, `f6b484ee5b564eb0d1b608d9650c2c60636126dd`, `0d1935e6b37a1b1924aed960e730f16e475d5d8c`, `995a36a3e3361e3fb0f0cb96ee6741b1fba56315`(코드 트리 `29410598ab1903c9d3b3c80cb68da9c3957136a5`). 기준 명세·사전등록 커밋 `a710c822f6a1cde8cd36e3d50bbff91a3b0472db`, 재확인 커밋 `a46458f`, 구현 보고서 커밋 `2207995`. |
| 실행 검증 | `git archive 995a36a` 임시 사본(`%TEMP%`)에서 단위 시험 4개 파일 103건 전부 통과(`EXIT=0`), `sub_ghz_lowrate` 12결정 상한 진단 스모크 1회, `expectations()` 및 `read_records()` 검증 스크립트 1회. 실행 후 임시 사본 삭제 및 작업 트리 무변경 확인. |
| UNVERIFIABLE | (1) `sub_ghz_lowrate` 조정 격자 12설정(`W=1`, `T_lo=10` 포함)의 실제 `train_v2` 1200결정 바이트·벽시계·포기 횟수(총괄이 별도 진단 실행 중이라 반복하지 않음). (2) Ubuntu WSL2 복제본에서의 동시 10개 대기열 실행, 메모리 RSS, `STOP_QUEUE` 및 18시간 마감 동작. (3) 아직 미생성인 2단계 동결 `phase2_freeze` JSON과 실제 조정·평가 출력에 대한 종단 간 실행. |
