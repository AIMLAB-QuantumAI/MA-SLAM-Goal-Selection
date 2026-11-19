# 1물결 감사 결함 수정 노트 (작업 F1, 2026-11-18)

- 대상: `docs/research/audit/20261118_X3_gen2_wave1.md`(X301~X313)와 재검증 `docs/research/audit/20261118_X3b_verification.md`(X3b-01~06). 판정 범위는 **X3b 기준**이다(특히 X302는 X3b가 줄인 범위: `loss30`의 길이 보정 손실과 legacy ACK 시간 초과).
- 계약: `docs/research/stage0_gen2_plan_20261118.md`, `docs/research/stage1_experiment_framework_plan_20261118.md` 4~5절, `docs/research/proposal/20261118_link_model_parameter_sheet.md`.
- 실행 환경: `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe`, `NUMBA_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, `PYTHONDONTWRITEBYTECODE=1`. 학습, GPU, 백그라운드 실행, git 변경 명령은 쓰지 않았다.
- 시험 결과: 수정 전 `tests/gen2` **271 passed**(62.8초). 수정 후 `tests/gen2` **442 passed**(125.8초). 수정 후 개수에는 병행 작업자(T)가 그사이 추가한 시험이 포함된다. 이번 작업이 새로 만든 시험은 `test_f1_link.py` 66개, `test_f1_transport.py` 24개, `test_f1_env.py` 5개, `test_f1_records.py` 4개, `test_baselines.py` 추가 3개다.
- 기준선을 약하게 하거나 서로 달라 보이게 고친 곳은 없다. 원문 대비 다른 동작이 필요한 경우에는 기존 기준선을 바꾸지 않고 **새 이름의 명시 변형**으로 따로 두었다(4번).

## 0. 항목별 판정 요약

| 항목 | 판정 | 핵심 근거(시험) |
|---|---|---|
| X301 + X3b-01 벽 수 순서 의존·대각 누락 | 해결 | `test_f1_link.py::test_minimal_reproduction_is_order_independent`, `test_random_pairs_swap_invariance_and_no_diagonal_leak`, `test_diagonal_contact_cases`, `test_horizontal_and_vertical_segments_unchanged`, `test_link_matrix_is_permutation_covariant` |
| X302 loss30 고정 손실·legacy ACK 10초 | 해결(X3b 범위). ACK는 `levels.protocol_config()`를 쓰는 경로에서 적용(요청 1) | `test_f1_transport.py::test_lossless_legacy_matches_original_bytes_and_latency_exactly`, `test_loss30_chain_has_the_original_distribution`, `test_loss30_frame_loss_is_independent_of_frame_size`, `test_legacy_protocol_is_ack_10_seconds`, `test_f1_link.py::test_legacy_behaviour_comes_from_fields_not_names` |
| X3b-04 이름 문자열 분기 | 해결 | `test_legacy_behaviour_comes_from_fields_not_names`, `test_provenance_mirror_must_match_fields`, `test_renamed_legacy_copy_behaves_the_same_on_the_wire` |
| X304 그늘 상관 기준 | 해결(이동 거리 기준 채택) | `test_f1_link.py`의 그늘 시험 5개, `test_link_model.py::test_shadow_seed_same_time_reset_and_ar1_statistics`(새 의미로 수정) |
| X3b-02 Burgard = 최근접 | 조사 완료: **원문 충실 동작, 구현 결함 아님**. 명시 변형 추가 | `test_baselines.py`의 추가 3개, 4절 실행 출력 |
| X305 링크 상태 주입 순서 | 결함 없음 확인(코드 변경 없음, 통합 시험 추가) | `test_f1_env.py` 5개 |
| X309 결과 행·요약의 조건 기록 | 해결 | `test_f1_records.py::test_link_record_carries_every_required_field`, `test_summaries_keep_the_condition_fields`, `test_harness_rows_record_the_link_condition` |
| X303 물리 스칼라 유한성 | 해결 | `test_every_physical_scalar_rejects_nonfinite`(16필드 x 3값), `test_optional_legacy_fields_reject_invalid` |
| X306 + X3b-06 compact 범위·오류 종류 | 해결(인코더에서 거부) | `test_compact_roundtrip_at_the_delta_bounds`, `test_compact_encoder_rejects_deltas_the_decoder_cannot_read`, `test_compact_fuzz_with_boundaries`, `test_compact_error_kinds_are_documented_value_errors` |
| X3b-03 홉 재전송 재대기 순서 | 결함으로 판정, 해결 | `test_hop_retry_keeps_queue_order_and_records_one_wait_per_frame`, `test_hop_retry_is_not_dropped_by_a_full_queue` |
| X308 R2 동점 규칙 | 해결(설명을 실제 순서에 맞춤, 동작 불변) | `test_baselines.py::test_distance_advantage_prefers_isolated_frontier_over_a_close_one`(동점 규칙 단언 추가), `test_variant_is_declared_and_kinds_are_unchanged` |
| X313 약한 시험 | 해결(3종 보강, 변이 점검 4회) | 5절 |
| X3b-05 전파 지연 | 문서화(구현하지 않음) | `test_routing_cost_is_named_expected_airtime_with_a_compatible_alias` |
| X307 ETX 명칭 | 해결(별칭 추가, 이름 유지) | 같은 시험 |
| X310 describe 편차 | 해결(보충) | `test_variant_is_declared_and_kinds_are_unchanged` |
| X311 외부 지도 계약 예외 | 미해결: **사용자 결정 대기** | - |
| X312 D 드라이브 미러 범위 | 미해결: **사용자 결정 대기** | - |

## 1. X301 + X3b-01: 벽 수 계산

**선택한 방식: 끝점 정규 순서 + 4연결 supercover(격자 꼭짓점 통과 시 옆 두 칸을 한 위치로 묶음).** `sim2d_gen2/link_model.py`의 `_walls_between`.

- 두 칸 중심을 잇는 선분이 지나는 칸을 순서대로 방문한다. 다음 세로 경계와 가로 경계 중 선분이 먼저 만나는 쪽으로 한 칸 간다(정수 비교 `(1+2*ix)*dy` 대 `(1+2*iy)*dx`).
- 두 경계를 정확히 동시에 지나면(격자 꼭짓점) 꼭짓점에 닿은 옆 두 칸을 **하나의 위치**로 넣고, 둘 중 하나라도 벽이면 그 위치를 벽으로 본다. 두 칸을 따로 넣으면 넣는 순서에 따라 묶음 수가 달라지는 경우가 있다(앞 칸 벽, 옆 칸 하나 벽, 다른 옆 칸 자유, 뒤 칸 자유이면 순서에 따라 1 또는 2). 하나로 묶으면 이 모호함이 없다.
- 끝점을 (x, y) 사전순으로 정렬한 뒤 한 방향으로만 계산한다. 순회 자체도 기하적으로 방향에 무관하지만, 정렬로 교환 불변을 구성으로 보장한다.
- "연속한 벽 칸 묶음 수" 계약은 그대로다. 수평·수직 선분은 예전과 같은 칸을 지난다.

근거: 계약(계획서 4.2절)은 "직선이 지나는 연속한 벽 칸 묶음"이다. 선분이 지나는 칸 전체가 supercover이고, 예전 Bresenham은 그 일부만 표본했다. 감사자 둘 다 대칭 supercover를 권했다.

**검토한 대안과 실측(train_v2·val_v2 가족별 3장 x 2000쌍, 같은 방향의 예전 Bresenham 대비, `wall_alt.py` 스크래치):**

| 집합/가족 | supercover(채택) 바뀐 쌍 | 대각 걸음 옆 칸 OR | 대각 걸음 옆 칸 AND | 예전 순서 의존 쌍 |
|---|---|---|---|---|
| train_v2/office | 25.9%, 최대 +5, 0→양수 11 | 38.0%, 최대 +8 | 8.7%, 최대 +3, 0→양수 0 | 1.4% |
| train_v2/factory | 14.8%, 최대 +4, 0→양수 9 | 23.7% | 3.6% | 0.9% |
| train_v2/logistics | 11.8%, 최대 +4, 0→양수 12 | 19.4% | 2.5% | 0.9% |
| val_v2/office | 25.3%, 최대 +6, 0→양수 15 | 36.0% | 8.8% | 1.7% |
| val_v2/factory | 15.3%, 최대 +5, 0→양수 15 | 24.4% | 3.4% | 0.9% |
| val_v2/logistics | 11.6%, 최대 +4, 0→양수 12 | 18.6% | 3.0% | 0.6% |

- 모든 방식에서 바뀐 쌍은 벽 수가 **늘기만** 한다. supercover의 증가분 대부분은 예전 Bresenham이 계약 대비 덜 센 칸(비스듬히 문을 지날 때 스치는 문틀 칸, 벽 모서리를 스치는 칸)이다. 벽 하나당 기본 14 dB이므로 링크가 약해지는 방향의 변화다.
- OR 방식은 선분이 닿지 않는 옆 칸까지 세어 가장 많이 바뀐다. AND 방식은 변화가 가장 작지만 이번 표본에서 0→양수(누락 수정)를 한 건도 잡지 못했고 계약 문구("직선이 지나는 칸")와도 맞지 않는다.
- 결과를 보고 고른 것이 아니라 계약 문구로 골랐다. 이 실측은 영향 크기를 알리기 위한 것이다. 문틀 스침을 벽으로 세는 것이 물리적으로 과한지는 측정 근거가 없어 **확인하지 못함**이며, 바꾸려면 계약 문구 변경과 함께 사용자가 정할 일이다.

시험 근거:

- 최소 재현(3x4, `g[0,1]=-1`, 끝점 교환): 양쪽 1. `LinkModel.update`의 순서 교환도 같은 SNR.
- 무작위 격자 6장(30% 벽 + 대각 계단) x 600쌍 = 3600쌍: 교환 불변, **선분이 닿는 칸(닫힌 칸, 정수 분리축 판정으로 독립 계산) 중 벽이 있으면 그리고 그때만 벽 수 > 0**, 같은 방향 예전 Bresenham 값 이상.
- 대각 접촉: 대각으로만 닿은 두 벽, 6x6 반대각선 벽, 옆 칸 한쪽만 벽(양쪽 각각).
- 수평·수직 200건: 행·열 조각의 벽 묶음 수와 같음(예전 결과와 같음).
- 순열 공변성: 로봇 9대, 무작위 순열 20회, 그늘 0에서 거리·벽·SNR·속도·PER·인접 행렬이 모두 순열과 같이 움직임.

## 2. X302 + X3b-04: legacy 동작을 명시 필드로

`LinkProfile`에 두 필드를 추가했다(기본값 None은 예전 RF 프로필 동작과 같다).

- `hard_range_m`: 거리(미터)가 이 값보다 크면 속도 0(단절). 원본 `comm_graph`의 원판 반경과 같은 규칙.
- `fixed_frame_loss`: 연결된 모든 쌍의 프레임 손실 확률이 프레임 크기와 무관하게 이 값. 원본 `CommTransport.loss_probability`와 같은 규칙. `RealisticTransport.frame_loss_probability`가 이 필드를 본다.

프로필: `legacy_equivalent`는 `hard_range_m=20.0`(0.4 m/칸에서 50칸), `fixed_frame_loss=0.0`. `rate1e4`는 같은 필드에 속도 1e4. `loss30`은 `fixed_frame_loss=0.3`. 이름 문자열 분기(`p.name == 'legacy_equivalent'`)는 없앴다. 그래서 이름을 바꾼 사본과 `randomize`한 사본도 같은 반경·손실을 가진다. `provenance`의 `legacy_range_m`, `legacy_per_ref`는 설명용 거울 값으로 남기되, 필드와 다르면 생성자가 `ValueError`를 낸다(예전처럼 provenance만 고쳐 반경을 바꾸던 호출자가 조용히 무시되지 않게). 이 때문에 `tests/gen2/test_env.py`의 보조 함수 `legacy_with_range`를 필드를 쓰도록 고쳤다.

ACK: `sim2d_gen2/experiment/levels.py`에 `LEGACY_PROFILES`, `LEGACY_PROTOCOL_OVERRIDES = {"ack_timeout_s": 10.0}`, `protocol_overrides(cond)`, `protocol_config(cond)`, `legacy_protocol_config()`를 정의했다. legacy 프로필을 쓰는 모든 조건에 ACK 10초가 붙는다. 경로 비용은 'etx'(기대 공기시간)를 유지했다. legacy 링크는 모든 쌍의 속도·손실이 같아 최단 경로 집합은 홉 수 기준과 같다(동점 경로의 선택 순서는 원본 BFS와 다를 수 있으며 이번 사슬 시험에서는 차이가 없었다).

회귀 근거(X3b의 3노드 사슬: 0, 40, 80칸, 메시지 5개, `chain.py` 스크래치와 시험):

- 무손실 `legacy_equivalent` 대 원본 `CommTransport(TransportConfig())`: `bytes_generated 6823`, `bytes_attempted 13646`, `bytes_received 13646`, `bytes_delivered_unique 6490`, 지연 `[0.006816, 0.013216, 0.020256, 0.02616, 0.03]` 모두 같음.
- `loss30` 대 원본 `loss_probability=0.3`, 시드 200개: 종단 재시도 평균 10.13 대 10.13(표준편차 2.384 대 2.384), 전달 바이트 평균 4826.78 대 4826.78, 지연 평균 8.4115 대 8.4115. 이번 실행에서는 시드별 값까지 같았다(난수 소비 순서가 같았던 결과이며 시험은 이 일치를 요구하지 않고 시드 60개의 평균 차이가 표준오차 4배 이내인지만 본다). 수정 전(X3b)은 시드 1~3에서 재시도 2, 0, 6회로 원본 9, 9, 13회와 달랐다.
- 프레임 크기 무관 손실: 1칸 메시지와 100칸 메시지 각 2000프레임, `unreliable`, 손실 비율이 모두 0.3 ± 0.035 안(표준오차 약 0.010). 예전 길이 보정 규칙이면 100바이트 프레임은 0.0235였다.

## 3. X304: 그늘 상관을 이동 거리 기준으로

정의(`link_model.py` 모듈 설명): 시각이 증가한 `update`마다 쌍 (i, j)의 유효 상관 `rho_eff = shadow_rho ** d`, `d`는 직전 그늘 갱신 이후 두 끝점의 변위(칸 단위 유클리드) 합. 새 값은 `rho_eff * 이전 + sqrt(1 - rho_eff**2) * N(0, shadow_sigma_db)`. 첫 `update`는 정상 분포 표본. `shadow_rho = 0.915`는 파라미터 시트의 "한 칸 이동당 상관" 그대로이고, 시트도 쌍 단위 거리를 두 로봇 이동 거리 합으로 두는 것이 자연스럽다고 적었다(문헌 근거는 시트도 확인하지 못함).

- 난수 짝짓기: 이동이 0이어도 시각이 증가한 갱신마다 같은 개수의 정규 난수를 같은 순서로 소비한다. 그늘 갱신의 기준 위치(anchor)는 시각이 증가한 갱신 때만 바뀐다. 같은 시각의 반복 호출이나 다른 위치 호출은 난수도 그늘도 anchor도 바꾸지 않는다(환경의 `_share` 멱등성 유지).
- 시험(허용 오차는 시험 설명에 적음): 정지 로봇 그늘 불변과 난수 상태 동일, 시드 3000개에서 정상 분산 144 dB²에 대해 |표본 분산 - 144| < 15(표준오차 약 3.7), 누적 이동 1·4·12칸 뒤 표본 상관이 `0.915**d`와 0.05 이내이고 단조 감소, 6칸을 한 번에 이동한 경우와 2칸씩 세 번 나눈 경우의 상관·분산이 같음, 같은 시각 멱등, 같은 시드 같은 경로 재생.
- 한계(문서·`provenance['model_limits']`에 적음): 시간에 따른 빠른 페이딩 없음, 움직이는 장애물(사람, 다른 로봇 몸체)에 의한 변화 없음, 쌍마다 독립인 과정이라 위치에 고정된 공간 그늘장이 아님(같은 곳에 돌아와도 같은 값이 아님).
- 계약 차이: 계획서 4.2절은 "시간 상관은 1차 자기회귀"라고 적는다. 작업 지시의 권장안(이동 거리 기준)을 따랐으므로 계획서 문구 갱신이 필요하다(요청 4).
- 기존 시험 변경: `test_link_model.py::test_shadow_seed_same_time_reset_and_ar1_statistics`는 정지 로봇에서 lag-1 상관이 rho이기를 기대했다. 새 정의에서는 정지 로봇의 그늘이 변하지 않으므로, 로봇 0이 거리 변화 없이 2칸씩 오가도록 바꾸고 기대 상관을 `rho**2`로 바꿨다. 정지 쌍의 SNR이 하나의 값으로 유지되는지도 단언한다.
- 환경 영향: `Gen2Env`에서 닫기마다 `d`는 그 마이크로스텝의 두 로봇 이동 합이다. 둘 다 정지하면 그 쌍의 그늘은 고정되고, 둘 다 한 칸씩 움직이면 상관 `0.915**2 = 0.837`로 예전(닫기마다 0.915)보다 빨리 변한다. 같은 시드라도 정책마다 경로가 다르면 그늘 값이 다르다(난수 열은 같다). `env.py` 모듈 설명의 해당 두 문장만 이 의미에 맞게 고쳤다(동작 변경 없음).

## 4. X3b-02: Burgard 비용-효용 기준선 조사

**결론: 원문 충실 동작이며 구현 결함이 아니다.** 효용 감산은 적용되고 있다. 최근접과 같아지는 원인은 두 가지다.

1. 비용 단위. 원문 비용은 값 반복 누적 비용이고 한 칸 이동 비용이 "그 칸의 점유 확률 x 이동 거리"다(`thesis/raw/Coordinated Multi-Robot Exploration.md` 2쪽 191~200행, 입력 지도는 가우시안 평활). 알려진 자유 칸의 점유 확률은 1보다 훨씬 작아 원문 비용은 칸 수보다 작은 단위다. 구현은 3값 믿음 지도라 점유 확률이 없어 칸 단위 BFS 거리(점유 확률 1에 해당)를 쓰고 beta=1(같은 파일 3쪽 333~340행)을 쓴다. 효용은 1에서 시작해 앞선 배정 하나마다 최대 1(같은 칸이면 정확히 1) 줄어들므로, 앞선 배정이 하나면 1칸 이상 먼 후보가 이길 수 없다. 최근접과 달라지는 것은 같은 거리 동점이거나 앞선 배정 둘 이상의 감산 합이 1을 넘을 때뿐이다.
2. 감산 범위. 감산은 이미 배정된 목표에서 센서 범위(기본 `lidar_radius`, 이번 설정 5칸) 안이면서 시야가 트인 후보에만 작동한다. 로봇이 흩어져 있으면 조율이 거의 일어나지 않는다. 비용을 정규화한 변형도 4대 설정에서 거의 같은 목표를 낸 것이 이를 보여 준다.

실행 출력(`burgard_diag.py`, `burgard_16.py` 스크래치):

| 상태 | `r0_nearest` | `r0_cost_utility`(beta=1) | `r0_cost_utility_norm` |
|---|---|---|---|
| 합성 복도, 로봇 x=12, 20(로봇 1은 양 끝까지 10칸 동점) | (10,15), (10,15) | (10,15), **(30,15)** | (10,15), (30,15) |
| 합성 복도, 로봇 x=16, 18(로봇 1은 왼쪽 8칸, 오른쪽 12칸) | (10,15), (10,15) | (10,15), (10,15) | (10,15), **(30,15)** |
| X3b 설정 office, 4대, 창 33, 100결정 | 기준 | 100/100 같음, 로봇 목표 차이 0 | 100/100 같음 |
| X3b 설정 rack_warehouse, 4대, 100결정 | 기준 | 100/100 같음, 차이 0 | 98/100 같음, 로봇 목표 차이 2 |
| 16대 카탈로그 지도(`synthetic_office__n016_b11000`), 60결정, 최근접 정책으로 진행 | 기준 | 28/60 같음, 로봇 목표 960개 중 43개 다름 | 12/60 같음, 129개 다름 |

첫 행이 감산이 실제로 적용됨을 보인다(감산이 없으면 동점은 낮은 행 우선 인덱스로 왼쪽 끝이 된다). 4대 행은 X3b의 200/200을 재현한다. 평가 기본 설정(16대)에서는 `r0_cost_utility`도 최근접과 다른 목표를 내지만 차이가 작다(로봇 목표의 4.5%).

**명시 변형 `r0_cost_utility_norm`**(`baselines.py`, `VARIANT_KINDS`). 기존 `KINDS`는 바꾸지 않았다.

| 항목 | Burgard 2005 원문 | `r0_cost_utility` | `r0_cost_utility_norm` |
|---|---|---|---|
| 비용 V | 점유 확률 가중 8연결 누적 비용(값 반복, 평활 지도) | 4연결 BFS 칸 수 | 4연결 BFS 칸 수 / `cost_scale` |
| 비용 단위 | 점유 확률 x 거리(칸보다 작음) | 칸 | 센서 범위(기본 `lidar_radius` 칸) |
| beta | 1(일반 설정, [0.01, 50]에서 탐색 시간 거의 일정) | 1 | 1 |
| 효용 초기값과 감산 | 1, `U -= 1 - d/max_range`(시야 안, 거리 < 범위) | 같음 | 같음 |
| 배정 | 탐욕적 argmax(U - beta V) 반복 | 같음(성분 안) | 같음 |
| 중복 목표 금지 | 없음 | 없음 | 없음 |
| 통신 끊김 시 마지막 목표 기억 | 있음(확장) | 없음 | 없음 |

정규화 기준(센서 범위)은 원문 식 (2)의 `P(d)`가 센서 범위 단위라는 점에 맞춘 임의 선택이며 결과를 보기 전에 정했다. 4대 설정에서 변형도 거의 같은 목표를 낸 것(위 표)이 결과에 맞춰 고르지 않았다는 정황이다. 두 변형이 원문의 비용-효용 균형과 같은 점에 있는지는 **확인하지 못함**이다.

시험: 기본 beta=1에서 동점 상태가 최근접과 다른 목표를 내는 시험, 1칸 이상 우회면 최근접을 따르고 변형은 갈라지는 시험, 변형 선언·`KINDS` 불변·describe 내용 시험을 추가했다.

권고: 4대 설정 비교표에서는 `r0_cost_utility`를 최근접과 별개 기준선으로 세지 말 것. 16대에서도 차이가 작다는 점을 함께 보고할 것. 변형을 평가에 넣을지는 사용자와 레지스트리 소유자(P)가 정할 일이다(요청 2).

## 5. X305: 링크 상태 주입 순서(통합 점검)

코드 판독(`sim2d_gen2/env.py`): `_transport_share`는 호출되면 예외를 낸다. `_share`는 링크 모형 인접 행렬로 성분을 만든다. `ComponentMapEnv._compute_derived`는 `self._share`를 부르므로 파생 상태의 `comm_state`도 링크 기반이다. `_gen2_set_wire`는 능력 표의 endpoint와 SHUTDOWN 마스크를 **먼저** 링크 상태에 적용한 뒤 `set_link_state`를 부른다. `set_link_state`가 `adjacency`를 그 마스크된 상태로 덮으므로 마스크가 지워지지 않는다. 원판 거리 그래프는 어디서도 계산하지 않으므로 교집합이 생기지 않는다.

통합 시험(`test_f1_env.py`, X3b 7절 방식): `sim2d.comm.comm_graph`와 `ComponentMapEnv._transport_share`를 부르면 실패하도록 바꿔 놓고 `reset`·`step`을 돌린다.

- 원판 반경 1칸, 링크 반경 100 m, 로봇을 6칸 이상 떨어뜨림: 링크 인접은 모두 참, 전송 인접 = 링크 인접, 통신 성분 1개, 원판 계산 0회, `_transport_share` 0회.
- 원판 반경 200칸, 링크 반경 1 m: 전송 인접 모두 거짓, 성분 3개(원판이 아니라 링크를 따름).
- 로봇 1의 radio endpoint 능력 끔, 또는 SHUTDOWN: 두 결정 뒤 `transport.adjacency == link.adjacency & keep & keep.T`, 로봇 1의 행과 열은 거짓, 로봇 0-2는 참, 로봇 1과 주고받은 `_sent_upto` 변화 없음.
- 한 결정에서 `_gen2_set_wire`가 받은 링크 상태 시각이 `micro_step_s`의 1~`max_travel_per_decision`배 순서와 같음.

판정: 결함 없음. `env.py`의 동작은 바꾸지 않았다(3절의 설명 문장 두 곳만 고침).

## 6. X309: 결과 행과 지표 요약의 조건 기록

- `sim2d_gen2/metrics.py`: `link_record(profile, protocol, information_structure)`가 `profile_name`, `profile_hash`(이름·provenance를 뺀 파라미터의 정규 JSON SHA-256 앞 16자리, `link_profiles.profile_hash`), `measured`, `value_basis`, `ladder`, `randomization_spread`, `profile_params` 전체, `protocol`, `encoding`, `routing`, `protocol_config`, `information_structure`, 그늘 상관 기준과 벽 순회 이름을 담는다. `link_conditions(rows)`는 조건 조합별 행 수, 섞임 여부(`mixed`), 기록 없는 행 수(`missing`), `any_measured`를 낸다. `travel_summary`, `comm_summary`는 `link_conditions` 키를, `paired_ratio_bootstrap`은 `target_link_conditions`, `baseline_link_conditions` 키를 더한다(기존 키는 그대로).
- `scripts/gen2/eval_suite.py`: `run_episode`의 결과에 `link_record`를 넣는다. 하네스 행과 학습기(T)의 평가 행(`sim2d_gen2/learn/evaluate.py`가 같은 `run_episode`를 부름)이 모두 이 필드를 갖는다. 프로필 샘플러를 쓰면 에피소드별 실제 프로필이 기록된다. `ROW_KEYS`는 바꾸지 않고 `RECORD_KEYS = ("link_record",)`를 따로 두었다. T의 `make_row`가 `ROW_KEYS` 포함 여부를 검사하므로 `ROW_KEYS`에 넣으면 T의 행 생성이 깨지기 때문이다.
- `rate1e4`, `loss30`의 `profile.name`이 이제 사다리 이름 그대로다(예전에는 둘 다 `legacy_equivalent`로 남아 구별되지 않았다).

## 7. 나머지 항목

- **X303**: `pl0_db`, `tx_power_dbm`, `noise_figure_db`, `shadow_rho`를 포함해 모든 물리 스칼라가 유한하지 않으면 생성자가 거부한다. 새 필드 `hard_range_m`(음수·비유한 거부), `fixed_frame_loss`([0, 1] 밖·비유한 거부)도 검사한다.
- **X306 + X3b-06**: 인코더에서 거부하는 쪽을 택했다. 좌표 차분은 `[-2**63, 2**63-1]`(`COMPACT_DELTA_MIN`, `COMPACT_DELTA_MAX`)만 허용하고 밖이면 `ValueError`. 디코더(최대 10바이트 varint)가 받는 범위와 같다. 셀 목록을 먼저 검사해 파이썬 정수로 바꾼 뒤 헤더를 만들므로 넘파이 정수가 이제 왕복된다. 페이로드가 셀 목록이 아니면(None, 정수, 문자열) `ValueError`(예전에는 `TypeError`). 동작 변화: 예전에는 `[True, 2, 1]` 같은 불리언 셀과 `2**64` 좌표를 받았으나 이제 거부한다. MAP_DELTA가 아닌 종류와 `json` 인코딩(COM1)은 원본 규칙 그대로다(COM1은 여전히 넘파이 정수를 JSON이 거부한다).
- **X3b-03**: 재현 후 결함으로 판정했다. 수정 전(`p_order_repro.py`, X3b 시나리오) 시드 0~3의 전달 순서 `[0,3,4,5,6,7,1,2]`, `[0,1,4,5,6,7,3,2]`, `[1,3,4,7,0,5,6,2]`, `[1,2,4,5,0,3,6,7]`, 대기 기록 10, 12, 13, 12개(프레임 8개). 수정 후 네 시드 모두 `[0..7]`, 대기 기록 8개. 판정 이유: 계약은 지수 후퇴만 요구하지만, 같은 홉 재시도가 큐 끝으로 가면서 순서가 바뀌고, 재시도마다 대기 시간이 다시 기록되어 `queue_wait_s` 의미가 바뀌고, 이미 받아들인 프레임이 넘침 검사로 폐기될 수 있었다(시험 `test_hop_retry_is_not_dropped_by_a_full_queue`가 이 경우를 직접 만든다). 수정: 후퇴가 끝난 프레임은 큐 앞으로 돌아가고 대기 기록과 용량 재검사를 하지 않는다.
- **X308**: 동작은 바꾸지 않고(결정성 유지) 설명을 실제 순서에 맞췄다. R2 점수 동점은 더 가까운 후보, 그다음 낮은 행 우선 인덱스가 이긴다. `TIE_RULES`, `describe(kind)["tie_rule"]`, 모듈 설명에 적었다. 같은 점수에 거리가 다른 수치 반례는 만들지 않았고, 기존 R2 시험에서 최고 점수 후보들 중 (거리, 인덱스) 최소가 선택됨을 단언한다.
- **X3b-05**: 전파 지연은 구현하지 않았다. `transport.UNSUPPORTED_ORIGINAL_FEATURES`, `transport` 모듈 설명, 기본 프로필 `provenance['model_limits']`에 적었다. 현재 연구 설정은 0이라 대조에 차이가 없다.

| 원본 `TransportConfig` 항목 | gen2 지원 |
|---|---|
| `rate_bps` | 링크 상태 속도표로 대체 |
| `loss_probability` | `fixed_frame_loss` 필드로 지원(F1) |
| `ack_timeout` | `ProtocolConfig.ack_timeout_s`(legacy 10초는 `levels.protocol_config`) |
| `mtu`, `max_retries`, `queue_capacity_bytes`, `seed` | 지원 |
| `propagation_delay` | **미지원(항상 0)** |

- **X307**: 이름 'etx'는 하위 호환으로 두고, 실제 비용이 기대 공기시간(ETT 근사, 초/비트)임을 모듈 설명과 `ROUTING_METRICS`에 적었다. `RealisticTransport.expected_airtime_cost(u, v)`를 추가하고 예전 이름 별칭 `etx_cost`를 두었다. 계획서 4.3절 5항의 "ETX(기대 전송 횟수)" 문구는 갱신이 필요하다(요청 4).
- **X310**: `describe` 보충. R0 최근접: Yamauchi 원문의 영역 묶음·최소 크기 거름·방문 불가 목록이 없다는 점. R0 비용-효용: 원문 비용 정의, 단위 대체의 귀결(4절), 중복 목표 금지 없음. R2: 창 반경이 `local_window // 2`(33창 16칸, 15창 7칸)라는 식과 동점 규칙. R3: 자기 셀이 비면 다른 셀로 나오므로 배타적 예약이 아님, Hu 2020 원문은 로컬에 없어 확인하지 못함.
- **X311, X312**: 사용자 결정 대기. 이번 작업은 지도 파일을 읽기만 했다.

## 8. X313: 시험 보강과 변이 점검

보강:

1. 그늘 분산의 절대값: 시드 3000개 정상 분산 144 dB² 대비 허용 15(3절).
2. 독립 장부 값: 2홉 사슬(800, 1600 bit/s, 효율 1, 무손실, `unreliable`)에서 손으로 계산한 `bytes_attempted = bytes_received = 2L`, 응용 생성 = 전달 = L, 지연 `8L/800 + 8L/1600`초와 일치.
3. 지도 통계 재계산: 묶음의 NPZ 522개 전부를 읽어(에피소드 실행 없음) 자유 칸 = `gt_map == 0`, 자유 비율 = 자유 칸 / 전체 칸을 다시 계산했다. `suite_stats.json`의 지도별 `free_cells`, `free_ratio`와 집합별 평균·최솟값·최댓값이 일치하고, README 표의 집합별 "자유 비율 평균 [최소, 최대]"와 가족별 자유 비율 평균이 표기 자릿수(소수 셋째 자리)에서 일치했다. 벽 IoU 최댓값은 여전히 표본 비교뿐이며 전체 쌍 재계산은 하지 않았다.

변이 점검(원본 소스는 건드리지 않고 `sim2d_gen2`를 스크래치에 복사해 변이시킨 뒤 그 복사본으로 시험을 돌렸다. 동시에 작업 중인 T의 시험을 깨지 않기 위해서다. 변이 뒤 복사본을 원본으로 되돌리고 `diff`로 같음을 확인했다):

| 변이 | 기존 시험 | 새 시험 |
|---|---|---|
| M1 그늘 혁신 표준편차 2배 | `test_link_model.py` 10개 **모두 통과**(약점 재현) | `test_stationary_variance_and_correlation_decays_with_distance`, `test_split_moves_have_the_same_distribution_as_one_move` 실패 |
| M2 꼭짓점 통과 시 옆 칸 한쪽만 검사 | - | 처음에는 `test_random_pairs_...`만 실패. 대각 사례 시험에 반대쪽 칸 사례를 보강한 뒤 `test_diagonal_contact_cases`도 실패 |
| M3 `fixed_frame_loss` 무시(길이 보정 손실로 돌아감) | `test_transport.py` 통과 | `test_loss30_chain_has_the_original_distribution`, `test_loss30_frame_loss_is_independent_of_frame_size`[1, 100] 실패 |
| M0 변이 없는 복사본 | 123개 통과 | 같음 |

## 9. 바뀐 동작과 이미 만든 결과·시험 기대값에 미치는 영향

| 변경 | 영향 |
|---|---|
| 벽 순회(supercover, 정규 순서) | 비스듬한 선분의 벽 수가 같거나 늘어 링크 행렬(SNR, 속도, 인접, 성분)이 달라진다. 실제 지도 무작위 쌍의 12~26%에서 +1~+6벽(1절 표). 수평·수직은 같다. |
| 그늘 이동 거리 기준 | 같은 시드라도 그늘 궤적이 예전과 다르다. 정지 쌍은 고정, 둘 다 움직이면 예전보다 빨리 변한다. 기존 시험 하나의 기대값을 바꿨다(3절). |
| `loss30` 고정 손실 | 작은 프레임(ACK, 작은 지도 변화분)의 손실이 크게 는다(100바이트 0.0235 → 0.3). `loss30` 조건의 결과가 예전과 다르다. |
| legacy 단절 쌍의 `per_ref` | 0 → 1. 단절 쌍은 경로에 쓰이지 않고 `mean_per_ref`는 연결 쌍만 평균하므로 전송 결과는 같다. |
| `rate1e4`, `loss30`의 `profile.name` | `legacy_equivalent` → 사다리 이름. `info["gen2"]["link_profile"]`과 요약의 표기가 바뀐다. |
| legacy ACK 10초 | `levels.protocol_config()`나 `legacy_protocol_config()`로 규약을 만드는 경로에서만 적용된다. 하네스(`eval_suite.make_protocol`)와 학습기(`learn.env_factory.protocol_config`)는 아직 이름으로 규약을 만들어 2초다(요청 1). |
| 홉 재시도 재대기 | 재시도가 있는 조건에서 전달 순서, 큐 대기 기록 수, 뒤 프레임 지연이 달라진다. |
| compact 인코더 | 불리언 셀과 64비트 밖 좌표 차분을 거부, None 등은 `ValueError`. |
| 결과 행·요약 | 새 키(`link_record`, `link_conditions` 등)만 추가. 기존 키와 값은 같다. |

이미 기록된 결과: 프로젝트 안에서 gen2 결과 JSONL(`gen2_eval_v1`)은 찾지 못했고, `notebooks/10_gen2_experiment_design.ipynb`는 저장된 출력이 없다(코드 셀 20개 중 출력 0). 따라서 무효화 표시할 수치는 없다. 감사 문서(X3, X3b)의 링크·전송 수치는 수정 전 코드의 값이며 그대로 둔다. 다른 작업자가 이번 수정 전 코드로 만든 비공개 산출물이 있다면 위 표의 변경에 해당하는 수치는 다시 만들어야 한다(확인하지 못함).

## 10. 공개 이름 추가 목록(이름 변경 없음, 서명 변경 없음)

- `link_profiles`: `LinkProfile.hard_range_m`, `LinkProfile.fixed_frame_loss`(기본 None), `profile_params`, `profile_hash`, `LADDER_PROFILES`.
- `link_model`: `count_walls`, `SHADOW_CORRELATION_BASIS`, `WALL_TRAVERSAL`(내부 `_walls_between`, `LinkModel._anchor`).
- `transport`: `COMPACT_DELTA_MIN`, `COMPACT_DELTA_MAX`, `ROUTING_METRICS`, `UNSUPPORTED_ORIGINAL_FEATURES`, `RealisticTransport.expected_airtime_cost`, 별칭 `RealisticTransport.etx_cost`, `RealisticTransport.frame_loss_probability`.
- `baselines`: `VARIANT_KINDS`, `ALL_KINDS`, `TIE_RULES`, 종류 `r0_cost_utility_norm`(매개변수 `cost_scale`), `describe()`의 `tie_rule` 키. `KINDS`는 그대로.
- `metrics`: `LINK_RECORD_SCHEMA`, `LINK_RECORD_KEYS`, `link_record`, `row_link_record`, `link_conditions`. 요약의 새 키 `link_conditions`, `target_link_conditions`, `baseline_link_conditions`.
- `experiment.levels`: `LEGACY_PROFILES`, `LEGACY_PROTOCOL_OVERRIDES`, `protocol_overrides`, `protocol_config`, `legacy_protocol_config`. legacy 두 조건의 `notes` 문구만 바뀜(`key()`는 같음).
- `scripts/gen2/eval_suite.py`: `RECORD_KEYS`, `link_record_for`, `run_episode` 결과의 `link_record`.

## 11. 다른 소유자에게 요청(직접 고치지 않음)

1. **legacy ACK 10초 적용(하네스·학습기 소유자)**: `scripts/gen2/eval_suite.py`의 `make_protocol`과 `sim2d_gen2/learn/env_factory.py`의 `protocol_config`가 legacy 프로필(`levels.LEGACY_PROFILES`)이면 `levels.protocol_overrides(profile)`를 붙이도록. 이번 작업은 `eval_suite.py`에 기록 항목 추가만 허용되어 고치지 않았다.
2. **기준선 등록(레지스트리·프리셋 소유자 P, 사용자 결정)**: `r0_cost_utility_norm`을 `experiment/registry.py`, `eval_suite.BASELINES`, `nbtools/design.py`의 `PREVIEW_POLICIES`에 넣을지. 4대 설정에서 `r0_cost_utility`를 최근접과 별개로 세지 않도록 비교표 규칙에 반영할지.
3. **환경 머리 기록(env 소유자)**: `Gen2Env._gen2_header()`에 `profile_hash`와 `measured`를 넣으면 `info["gen2"]`만 저장하는 경로에서도 조건이 남는다. 지금은 결과 행의 `link_record`와 `gen2_summary()["profile_provenance"]`에 있다.
4. **계획서 문구(계획 소유자·사용자)**: 계획서 4.2절 "시간 상관 1차 자기회귀"를 이동 거리 상관으로, 4.3절 5항 "ETX(기대 전송 횟수)"를 기대 공기시간(ETT 근사)으로 고칠지.
5. **벽 순회 정의(사용자)**: 문틀 스침을 벽으로 세는 supercover(채택)와 변화가 작은 대안 사이의 선택이 물리 근거 없이 결과에 영향을 준다(1절 표). 바꾸려면 계약 문구와 함께 정한다.

## 12. 남은 위험과 확인하지 못한 것

- 벽 순회 변경으로 링크가 약해지는 쪽으로 바뀌었다. `wall_loss_db` 등은 임의 선택 값이라 재보정 근거가 없다. 16대 에피소드에서 성분 수·전송량이 얼마나 바뀌는지는 실행하지 않았다(확인하지 못함).
- 그늘을 이동 거리 기준으로 바꾼 뒤 정지가 많은 정책(고장 로봇 등)의 링크가 고정되는 효과가 학습·평가에 주는 영향은 확인하지 못했다.
- `loss30` 원본 대조는 고정 위치 3노드 사슬 하나다. 이동, 고장, 다중 경로가 있는 조건의 동등성은 확인하지 못했다.
- Burgard 정규화 변형이 원문의 비용-효용 균형과 같은 점인지는 확인하지 못했다. 16대 측정은 최근접 정책으로 진행한 한 지도 60결정뿐이다.
- 변이 점검은 네 가지만 했다. 전체 쌍 벽 IoU 재계산, 방·문 수·통로 폭 분위수 재계산은 하지 않았다.
- 실행 중 병행 작업자의 파일(`sim2d_gen2/experiment/registry.py`, `tests/gen2/test_m*.py`)이 바뀌면서 중간 전체 실행 한 번에서 `test_experiment_spec.py::test_every_plan_id_is_registered`, `test_m1_nodes.py`, `test_m5_partition_mask.py`가 실패했다. 이 파일들은 이번 작업이 건드리지 않았고, 마지막 전체 실행(442 passed)에서는 모두 통과했다.
- 스크래치 스크립트(`chain.py`, `burgard_diag.py`, `burgard_16.py`, `wall_impact.py`, `wall_alt.py`, `p_order_repro.py`)는 세션 스크래치 폴더에만 있으며 보존되지 않는다. 핵심 출력은 이 문서에 옮겼다.
