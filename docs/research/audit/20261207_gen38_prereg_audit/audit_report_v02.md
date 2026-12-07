판정: PASS
감사 모델: gemini-4-carbon (Antigravity), 대상 커밋 db0e9bd

## 1. 판정 요약

S4 사전등록 초안 v0.2(`docs/research/proposal/20261207_gen38_prereg.md`, `docs/research/proposal/20261207_gen38_prereg.json`)를 v0.1과의 차이(`git diff 0047a2f db0e9bd`), 기준 코드, 이전 사전등록(S2, S3), S3 평가 원시 행, 1차 감사 보고 원문과 직접 대조한 결과 BLOCKER 0건, MAJOR 0건, 새 MINOR 2건, 새 NOTE 2건을 확인하여 PASS로 판정한다. 1차 감사에서 지적한 MAJOR 5건, MINOR 4건, NOTE 3건 총 12건은 작성자의 반영 표에 의존하지 않고 원문과 직접 대조한 결과 모두 해소되었음을 확인하였다. 특히 6.2절 시운전의 38개 가상 걸쇠와 11개 가상 발동 및 비중복 교체·축 축소 규칙(MAJOR-1), 모듈 L의 한 마이크로스텝 지연 정산과 `(수신자 j, 순번 seq)` 창 정렬 및 `q̂_1` 기준 사본(MAJOR-2), 모듈 B의 쌍별 키 집합 `F_ij`·전체 대기 목록 축소·관문 순서·`while` 반복 종료 규칙(MAJOR-3), 사양 JSON `designation`·`H37` 옵션 불변·`arm.py` 해시 목록 추가(MAJOR-4), G4 `(b-L)`·`(b-G)`의 정책별 주효과 및 하나 빼기 비열화 조건(MAJOR-5)이 모두 모순 없이 고정되었다. v0.2에서 새로 인용한 모든 코드 행(`share.py`, `transport.py`, `arm.py`)과 6.2절 S3 평가 모드 비율 참고 수치(2,100행 재계산) 및 문서와 사양 JSON의 변경 구간은 원문과 정확히 일치하며, `off`와 `shadow`의 비트 동일 계약도 6.1절 회귀 비교 항목과 충돌하지 않는다. 구현 단계의 해석 여지를 더 줄이기 위한 경미한 보완 사항(6.2절 막대그림 분위수 경계와 단일 교체 시 정렬 순서, 3.3절 한 `enqueue` 내 걸기·해제 상호 배타 분기 명시)만 MINOR 2건과 NOTE 2건으로 기록하며, 이는 1단계 동결을 가로막지 않는다.

## 2. 1차 지적 12건 해소 표

| 지적 | 해소 여부 | v0.2 근거 위치 | 남은 문제 |
|---|---|---|---|
| MAJOR-1 (6.2절 시운전 격자 교체의 중복 후보 충돌 및 단일 `shadow` 실행의 문턱별 발동 비율 미정의) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:191, 294-316, 344`; `docs/research/proposal/20261207_gen38_prereg.json:830, 1201-1309, 1340` (`tuning.H38.count_rule`, `stage0.pilot`, `phase2_freeze.pilot_replacements`); `scripts/gen3/benchmark_s3_tune.py:221-233` | 단일 14에피소드 `shadow` 실행에서 `Φ`(19개) x 해제 설정 2개 = 38개 독립 가상 걸쇠(자기 창만 비움, 체류 시간 미적용)와 `K`(11개) 가상 발동을 병렬 누적해 `gen2.share.modules`만으로 발동 비율 계산이 가능하고, 교체 값을 남은 값과 다른 통과 값에서만 고르며 통과 값이 1개뿐이면 축을 1개로 줄여(후보 8에서 4 또는 2) 중복 후보(`ValueError`)가 원천 차단됨. 막대그림 칸 경계의 분위수 산출 방향 및 한 값 교체 시 축 정렬 순서만 새 MINOR-1로 보완 권고. |
| MAJOR-2 (모듈 L의 `enqueue` 내 정산 시점, 동시 정산 창 삽입 순서, 미생성 TCP 연결 기준값 및 `N1` 미정의) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:99, 110-118, 124-125, 178-179`; `docs/research/proposal/20261207_gen38_prereg.json:350, 353, 373-380` (`modules.composition_order[3]`, `modules.enqueue_order`, `modules.L`); `sim2d_gen3/share.py:1071, 1076-1077, 1095`; `sim2d_gen3/transport.py:1007-1014` | `_update_modes` 뒤 `_settle_all` 순서(`share.py:1076-1077`)를 유지해 한 마이크로스텝 지연으로 고정했고, `_settle_all` 뒤 `(수신자 j 오름차순, 순번 seq 오름차순)` 완전 순서로 `N_L` 창에 넣으며, `tcp_connection(i, j)`가 `None`이면 `(0, 0)` 사본을 기록하고 `t - T_q` 이하 최근 사본(없으면 `(0, 0)`)과의 차분 및 `N1(i, t) = {j != i : adjacency[i, j] and endpoint[j]}`를 확정함. 한 `enqueue` 안에서 걸기와 해제의 상호 배타 분기(`if/elif`) 명시만 새 MINOR-2로 보완 권고. |
| MAJOR-3 (모듈 B의 모드 간 첫 송신 판정, `cap_direct` 앞 재송신 칸 적체 시 새 칸 보호, 관문 순서, 미룸 계수 모호성) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:12, 148, 151-166, 183-187`; `docs/research/proposal/20261207_gen38_prereg.json:412-436` (`modules.B`); `sim2d_gen3/share.py:1026, 1090-1176, 1190-1257, 1265-1320` | 쌍 `(i, j)`별 제출 자기 칸 좌표 키 집합 `F_ij`(`(x << 16) | y`, R·D 공유)로 첫 송신을 정의하고, 예산 초과 축소 시 R은 `cand` 전체에서 첫 송신 칸만 추려 동일 정렬·상한을, D는 `pending_D` 전체에서 `busy`·`has`를 빼고 첫 송신 칸 최대 `cap_direct`개를 모아 `rah_frame_fit`을 적용하며, 큐 관문 → 예산 검사 → 연결 관문 순서와 빈 축소 시에만 `gate_deferrals["budget"] += 1`(축소 송신은 `modules.B`에 별도 계수), 빈 축소 또는 축소 제출 직후 해당 쌍의 `while` 송신 루프 종료(`break`)가 한 가지로 읽힘. 남은 문제 없음. |
| MAJOR-4 (사양 JSON `designation` 누락, `H37` 옵션 기록 모순, `arm.py` 해시 목록 누락, JSON 팔 키 불일치) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:79, 223, 230-233, 239, 271, 394, 423, 480`; `docs/research/proposal/20261207_gen38_prereg.json:81-180, 207, 321-344, 450-721, 1102, 1136, 1154-1161` (`designation`, `modules.common.option_record_rule`, `arms`, `implementation`, `g4.freeze_checks`, `g2r.exchange`) | JSON `designation`이 `20261202_s3_prereg.json`과 일치하고 `g3_decide.designation_problems` 재계산을 오류 0건으로 통과하며, 모든 팔 키가 `share`, `protocol`, `encoding`으로 통일되고 `NM` 규약과 `g2r.exchange`가 추가됨. `off` 모듈 키 미전달 규칙과 `arms.factorial.H37.added_share_options = {}`로 `H37`의 `share_options`가 S3 `H`(`{"stall_floor_s": 10.0, "stall_kappa": 2.0, "window": 3}`)와 같아지며, `arm.py`의 `ARM_SOURCE_FILES`에 `"sim2d_gen3/rah_modules.py"` 한 항목 추가가 4절·12절·JSON에 일관되게 서술됨. 남은 문제 없음. |
| MAJOR-5 (`G4 (b-L)`, `(b-G)`가 4배경 합산 주효과만 보고 `H38`의 하나 빼기 비열화를 검사하지 않음) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:380-381, 388`; `docs/research/proposal/20261207_gen38_prereg.json:1003-1022` (`g4.b_L`, `g4.b_G`) | `(b-L)`에 정책별(`R1`, `R1+AB`) `ME_L` 점추정 `<= 1.00`과 하나 빼기 `R(H38 : H-GB)`(풀링) 점추정 `<= 1.00`이, `(b-G)`에 정책별 `ME_G` 점추정 `<= 1.00`과 `R(H38 : H-LB)`(풀링) 점추정 `<= 1.00`이 추가되어 1차 감사 반례(`R(H38 : H-LB) = 94 / 93 = 1.0108 > 1.00`)를 직접 차단함. 남은 문제 없음. |
| MINOR-1 (`off`/`shadow`의 `gen2.share` 요약 불변 범위 및 모드 사유 우선순위 미명시) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:80-83, 100-102, 175-176, 188`; `docs/research/proposal/20261207_gen38_prereg.json:208-210, 354-369` (`modules.common`, `modules.reasons`) | 세 모듈 모두 `off`일 때 `extra_summary`와 `gate_deferrals`(`connection`, `queue`, `summary`) 키 집합 불변, `shadow`/`on` 기록의 `extra_summary["modules"]` 격리, `mod_budget == "on"`일 때만 `gate_deferrals["budget"]` 생성, 모드 사유 우선순위(`lock > loss > reach > start > rho`) 및 비전환·체류 대기 중 사유 유지 규칙이 명시됨. 남은 문제 없음. |
| MINOR-2 (`(b-B)` 지표 명시, 바이트 요인 효과 표 누락, 4절 파일 표 누락, 10.1절 에피소드 수 오기) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:225-227, 373, 382, 429, 453, 459-461`; `docs/research/proposal/20261207_gen38_prereg.json:705-709, 983-987, 1034` (`implementation.changed_files`, `g4.factorial_effects`, `g4.b_B.stat`) | `(b-B)` 지표에 `gen2.transport.app_bytes_generated` 에피소드 생성 응용 바이트가 명시되고, 9.2·9.6·10.2절에 바이트 요인 효과 표가 추가되었으며, 4절 표와 JSON에 `studies.py`, `cells_*.py`, 두 노트북이 포함되고 10.1절이 "같은 4 조건(팔마다 4 에피소드, 합 32 에피소드)"으로 수정됨. 남은 문제 없음. |
| MINOR-3 (9.3절 `(e)`에서 `점추정 <= 1.00` 생략 근거의 논리 오류) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:389`; `docs/research/proposal/20261207_gen38_prereg.json:1082` (`g4.e_misfire.no_point_rule_reason`) | 활성 근영(near-null) 칸(최대 19칸)의 `1 - 0.5^k` 잡음 거짓 탈락 방지와 `p_ni(1.05) <= 0.025`, `p_worse > 0.025`에 의한 실질 악화 상한 및 요인 효과 표 보고로 정확히 고쳐짐. 남은 문제 없음. |
| MINOR-4 (요약 비중 표현, 표 1-1 출처, 바이트 합산 문구, 이항 확률 표기, 옵션 스키마 표 누락, 신규성 2 경계 및 개발 이력 비대칭 누락) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:13, 34, 39, 51, 70-72, 129, 169, 193-214, 512`; `docs/research/proposal/20261207_gen38_prereg.json:214-345, 396` (`modules.options`, `modules.module_params`, `modules.option_cross_checks`, `modules.L.binomial_note`) | 여섯 세부 항목이 문서와 JSON 전반에 일관되게 반영됨(`loss_unlatch` 포함 14개 옵션 전체 스키마 표 추가, 정확 이항 확률 `0.012`·`0.930`, 요약 비중 97% 이상 및 지도 차 0.7% 이내, 신규성 2 "미확인" 병기, 14절 개발 이력 비대칭 추가). 남은 문제 없음. |
| NOTE-1 (`outputs/gen3/` 내 강화학습 `spec.json` 학습 시드와 벤치마크 평가 시드 대조 범위 구분) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:352`; `docs/research/proposal/20261207_gen38_prereg.json:944` (`evaluation.seed_rule`) | 벤치마크 평가 계획 JSON 및 결과 행의 `(분할, 시드)`만 대조하고 강화학습 `spec.json`의 `"seeds"`는 제외한다고 명시됨. 남은 문제 없음. |
| NOTE-2 (단절 로봇 `comp[i] < 0`의 `κ_i` 미정의 처리) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:124, 134, 177, 181`; `docs/research/proposal/20261207_gen38_prereg.json:350, 379, 401` (`modules.composition_order[2]`, `modules.L.latch`, `modules.G.signal_kappa`) | `comp[i] < 0`이거나 `|M_i| = 0`이면 `κ_i`를 정의하지 않고 G는 `p`를 바꾸지 않으며 L은 걸쇠를 걸지 않는다고 명시됨. 남은 문제 없음. |
| NOTE-3 (7.2절 전송 사전 선택의 두 전송 점수 및 실행 가능 여부 보고) | 해소 | `docs/research/proposal/20261207_gen38_prereg.md:332`; `docs/research/proposal/20261207_gen38_prereg.json:854` (`tuning.literature.transport_preselection.report`) | 조정 보고에 방법마다 `T1`과 `TCP08` 두 전송의 점수 및 실행 가능 여부를 함께 적도록 명시됨. 남은 문제 없음. |

## 3. 새 지적 표

| 번호 | 등급 | 근거 위치 | 내용 | 고치는 방법 |
|---|---|---|---|---|
| MINOR-1 | MINOR | `docs/research/proposal/20261207_gen38_prereg.md:297, 308, 311-312`; `docs/research/proposal/20261207_gen38_prereg.json:1211-1216, 1297, 1301-1302` (`stage0.pilot`) | 6.2절 시운전 절차에 구현자 간 미세한 수치·순서 차이를 낼 수 있는 세부 표현 두 가지가 있다. 첫째, `[0, 1]` 범위 신호(`f̂_D`, `q̂_1`, `κ`)의 칸 폭 `0.01` 막대그림에서 끝점 `1.0`이 마지막 칸 `[0.99, 1.00]`에 들어가는지(100칸) 별도 칸에 들어가는지(101칸), 그리고 "분위수는 막대그림의 칸 경계로 읽는다"가 누적 로봇-초 비율 `>= q`가 되는 첫 칸의 왼쪽 경계인지 오른쪽 경계인지(또한 총 가중치가 0일 때 미정의 처리)가 적혀 있지 않다. 둘째, 311행(한 값만 어긋날 때 "그 자리를 바꾼다")과 312행(두 값 모두 어긋날 때 "축의 순서는 L 오름차순, G 내림차순이다")에서 한 값만 교체한 결과 두 값의 대소가 뒤바뀔 때도 축 순서 정렬(L 오름차순, G 내림차순)을 적용하는지 불분명하다. | 구현 단계(`rah_modules.py` 및 시운전 분석 함수)에서 `[0, 1]` 막대그림을 100칸(`[0.00, 0.01), ..., [0.99, 1.00]`, 총 가중치 0이면 분위수 미정의로 분리 실패)으로 고정하고 분위수 경계 방향(예: 누적 비율 `>= q`인 첫 칸의 오른쪽 경계 또는 선형 보간)과 교체 후 축 정렬 규칙(한 값 교체 뒤에도 L 오름차순, G 내림차순 정렬)을 단위 시험으로 고정한다. |
| MINOR-2 | MINOR | `docs/research/proposal/20261207_gen38_prereg.md:94, 121-125, 298`; `docs/research/proposal/20261207_gen38_prereg.json:379-380` (`modules.L.latch`, `modules.L.unlatch`) | 3.3절에서 "걸쇠"(걸쇠가 풀려 있고...)와 "걸쇠 해제"(`loss_unlatch`가 참이고, 걸쇠가 걸려 있고...)가 연속된 두 항목으로 서술되어 있다. 상태 기계 전이로서 현재 상태에 따른 상호 배타 분기(`if latched: ... else: ...`)가 의도된 규칙이나, 한 번의 `_update_modes` 안에서 걸기 `if` 뒤에 해제 `if`를 순차 실행하도록 구현하면 `q̂_1 <= ψ_lo`인 시점에 방금 건 걸쇠가 같은 마이크로스텝 안에서 즉시 풀리고 `f̂_D` 창만 비워져 `p = R` 전환이 누락될 수 있다(가상 걸쇠도 동일). | 한 번의 `enqueue` 걸쇠 갱신에서는 진입 시점의 걸쇠 상태에 따라 걸기(풀려 있을 때) 또는 해제(걸려 있을 때) 중 하나만 검사한다고 `rah_modules.LossSwitch` 문서화 및 `test_loss_latch_rules`에 명시한다. |
| NOTE-1 | NOTE | `docs/research/proposal/20261207_gen38_prereg.md:220, 480`; `docs/research/proposal/20261207_gen38_prereg.json:1339-1346` (`phase2_freeze`); `scripts/gen3/benchmark_s3_tune.py:88-94, 469` | 문서 12절 4항은 2단계 동결에서 "실효 설정 기대값"을 `phase2_freeze`에 적는다고 서술했으나, JSON `phase2_freeze`에는 `pilot_replacements`, `selected`, `plans`, `harness_sha256`, `source_sha256`, `arm_source_sha256` 6개 키만 있고 S3의 `s3_expect`에 대응하는 최상위 키가 없다(`write_phase2`는 `phase2_freeze`에 미리 선언된 키만 허용함). 또한 4절 220행 `share.py` 갈고리 목록에 3.5절 165행의 `_send_summaries`가 생략되어 있다. | `benchmark_s4_queue.py` 구현 시 실효 설정 기대값을 `phase2_freeze.plans` 하위 사전에 저장하거나, S3의 최상위 구조를 그대로 재사용할 경우 1단계 동결 커밋에서 `phase2_freeze`에 `"s4_expect": null` 키를 추가한다. |
| NOTE-2 | NOTE | `docs/research/proposal/20261207_gen38_prereg.md:300, 398, 422`; `docs/research/proposal/20261207_gen38_prereg.json:1268` | 9.3절 398행은 G4의 `FAIL-KEYS, FAIL-DATA, FAIL-VALUE` 대상을 `우선순위 1의 18팔 x 7조건 x 300` 전체로 적었는데, 문헌 기준선 4종 중 하나가 7.2절 조정에서 `INFEASIBLE`이 되어 평가에서 제외될 경우 문헌 기준선을 쓰지 않는 G4와 G3r이 결측(`FAIL-DATA`)으로 함께 실패하지 않도록 구분할 필요가 있다. 아울러 6.2절 300행 B 시운전 기록의 분류 `(요약, 중계 칸 포함, 재송신 칸만)`에서 중계 칸 없이 첫 송신 칸과 재송신 칸이 함께 실린 D 모드 혼합 메시지가 세 번째 분류에 포함됨을 구현 시 유의할 필요가 있다. | `g4_decide.py` 구현 시 입력 완전성 검사를 관문별 필수 팔 집합(G4: 요인 8팔 + `CUR` 9팔, G3r: `H38` + 전송 6팔, G2r: `H38` + 문헌 4팔)으로 분리하고, B 시운전의 세 번째 분류를 "중계 칸 없고 재송신 칸 포함"으로 집계한다. |

## 4. 6개 항목별 확인 결과 표

| 항목 | 확인 결과 | 근거 위치 |
|---|---|---|
| 1. 1차 지적 12건의 해소 (MAJOR-1~5, MINOR-1~4, NOTE-1~3) | 맞음 | 2절 표 전 항목 대조 완료. MAJOR-1(`20261207_gen38_prereg.md:294-316`, JSON `stage0.pilot`, `benchmark_s3_tune.py:221-233`), MAJOR-2(`20261207_gen38_prereg.md:99, 110-118`, JSON `modules.L`), MAJOR-3(`20261207_gen38_prereg.md:151-166`, JSON `modules.B`, `share.py:1152-1176, 1209-1257, 1302-1306`), MAJOR-4(`20261207_gen38_prereg.md:79, 223, 230-239, 394, 480`, JSON `designation`·`arms`·`implementation`·`g2r.exchange`), MAJOR-5(`20261207_gen38_prereg.md:380-381, 388`, JSON `g4.b_L`·`g4.b_G`, 5.3절 반례 재계산), MINOR-1~4 및 NOTE-1~3 모두 원문에서 해소를 확인함(구현 세부 보완만 새 MINOR-1, MINOR-2). |
| 2. 새 문제 및 새로 인용한 코드 행 검증 | 맞음 | `git diff 0047a2f db0e9bd -- docs/research/proposal/` 전 구간 대조 결과 BLOCKER·MAJOR급 새 모순·사실 오류·코드 인용 오류 없음. 새로 인용한 모든 행 대조 확인: `sim2d_gen3/share.py` `810, 816`(`validate_options` 및 준 옵션만 기록), `841`(`gate_deferrals` 3키), `928~933`(`_components`), `1026`·`1219`(`(x << 16) | y` 키 형식), `1071`·`1081`·`1095`(`endpoint`, `export`, 1홉 이웃 `nbrs`), `1076~1077`(`_update_modes` 뒤 `_settle_all`), `1118~1135`·`1136`·`1142~1162`·`1153`(`_send_relay` 후보·큐 관문·정렬·상한·페이로드), `1196`·`1285`(`comp[i] < 0` 확인), `1213~1230`·`1231`·`1234~1246`·`1245`(`_send_direct` 후보·큐 관문·`rah_frame_fit` 메시지 구성), `1302~1306`(`_send_summaries` 두 관문과 `sync_deferred`); `sim2d_gen3/transport.py` `1007~1009`(`_tcp_conns` 쌍별 1회 생성 불변); `sim2d_gen3/share_baselines/arm.py` `34~39, 57~60`(`ARM_SOURCE_FILES`와 `arm_source_sha256`) 모두 실제 코드 내용과 정확히 일치함. 4절 추가 파일(`studies.py`, `cells_benchmark.py`, `cells_mockup.py`, `build_role_notebooks.py`, `04_benchmark.ipynb`, `05_mockup.ipynb`) 실재 확인. |
| 3. `off`/`shadow` 비트 동일의 실현 가능성 및 6.1절 회귀 호환성 | 맞음 | `docs/research/proposal/20261207_gen38_prereg.md:79-83, 114-119, 147-149, 278-291`, `sim2d_gen3/transport.py:75-110, 1012-1014`, `sim2d/comm.py:342-358`, `sim2d_gen3/env.py:844-881`, `scripts/gen3/regress_gen37.py:243-285`, `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md:825-830` 대조 확인. 가상 걸쇠, 신호 막대그림, `F_ij`, `q̂_1` 사본(`tcp_connection` 읽기 전용 `.get`), `A_i`(순번 0 `encode_compact`, 45 B 고정 헤더 `_MESSAGE_HEADER`로 길이 불변)는 난수·`env._msg_seq`·`env._sent_upto`·`transport._tcp_conns`를 건드리지 않는다. 모두 `off`일 때 `extra_summary`와 `gate_deferrals` 키 집합이 기준 코드와 같고, `shadow`는 `gen2.share.modules` 하위 사전에만 쓰며 S2 15.3절 및 `regress_gen37.py`의 궤적·장부·난수 비교 항목은 `gen2.share.modules`를 비교하지 않으므로 6.1절 `H37(shadow)` 대 `H37(off)` 회귀와 충돌하지 않는다. |
| 4. 문서와 사양 JSON의 일치 (v0.2 변경 구간) | 맞음 | 3.7절 옵션 표 14개(`20261207_gen38_prereg.md:195-213`)와 JSON `modules.options`·`module_params`·`option_cross_checks`(`20261207_gen38_prereg.json:214-345`), 6.2절(`292-316`)과 JSON `stage0.pilot`(`1201-1309`), 9.3절(`375-406`)과 JSON `g4`(`975-1104`), 9.5절(`422-424`)과 JSON `g2r.exchange`·`g2r.superiority.individual_statements`(`1136, 1154-1161`), 8절(`352`)과 JSON `evaluation.seed_rule`(`944`) 모두 1:1 일치하며, `OptionSpec`(`sim2d_gen3/share_baselines/common.py:73-118`)의 닫힌 상한 및 `lo_open` 규격과 JSON 정규 들여쓰기(`indent=1`, `benchmark_s3_tune.py:88`)도 만족함(`phase2_freeze`의 기대값 키 배치 참고만 NOTE-1). |
| 5. 6.2절 S3 평가 모드 비율 참고 수치 재계산 | 맞음 | `docs/research/proposal/20261207_gen38_prereg.md:301` 및 `20261207_gen38_prereg.json:1272` 대조 확인. `outputs/gen3/s3_eval_20261204/s3e_H_<조건>_s*/results/units/*.jsonl`(7조건 x 300행 = 2,100행)의 `gen2.share.relay_fraction` 재계산 결과 `l30`, `r5`, `cl`, `w24`, `w5` 모두 300행 전수 `0.000`(D 모드 비율 `1.000`), `sg` 300행 전수 `1.000`(R 모드 비율 `1.000`), `r4` 300행 평균 `0.967599`(반올림 `0.968`, 최솟값 `0.873770`, 최댓값 `1.000000`)로 문서 및 JSON 수치와 정확히 일치함(5.1절). |
| 6. 바뀌지 않은 부분의 보존 확인 | 맞음 | `git diff 0047a2f db0e9bd -- docs/research/proposal/` 및 5.4절 대조 결과, 1차 감사에서 일치로 확인된 표 1-1·표 1-2 수치, 13절 실행 규모와 벽시계 산술(회귀 486, 시운전 14, 조정 6,972/11.9시간, 평가 필수 37,800/47.9시간, 보조 2,940/3.2시간, 총 64시간), 조정 지도 6장 및 평가 지도 30장의 ID와 SHA-256 해시, 평가 시드 `{5, 6, 7, 8, 9}`가 v0.1 및 S3 사전등록과 동일하게 보존됨을 확인함. |

## 5. 다시 계산한 수치와 명령

### 5.1 6.2절 S3 평가 H 팔 모드 비율 참고 수치 재계산

실행 명령(저장소 루트 `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`, 읽기 전용):

```powershell
C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -c "import json, pathlib, statistics; root=pathlib.Path('outputs/gen3/s3_eval_20261204'); conds=['l30','w5','w24','cl','r5','sg','r4'];
for c in conds:
    vals=[json.loads(ln)['gen2']['share']['relay_fraction'] for p in sorted(root.glob(f's3e_H_{c}_s*/results/units/*.jsonl')) for ln in p.read_text(encoding='utf-8').splitlines() if ln.strip()]
    print(c, len(vals), f'relay_mean={statistics.fmean(vals):.6f}', f'direct_mean={1-statistics.fmean(vals):.6f}', f'min={min(vals):.6f}', f'max={max(vals):.6f}')"
```

출력:

```text
l30 300 relay_mean=0.000000 direct_mean=1.000000 min=0.000000 max=0.000000
w5 300 relay_mean=0.000000 direct_mean=1.000000 min=0.000000 max=0.000000
w24 300 relay_mean=0.000000 direct_mean=1.000000 min=0.000000 max=0.000000
cl 300 relay_mean=0.000000 direct_mean=1.000000 min=0.000000 max=0.000000
r5 300 relay_mean=0.000000 direct_mean=1.000000 min=0.000000 max=0.000000
sg 300 relay_mean=1.000000 direct_mean=0.000000 min=1.000000 max=1.000000
r4 300 relay_mean=0.967599 direct_mean=0.032401 min=0.873770 max=1.000000
```

### 5.2 MAJOR-4 사양 JSON designation 일치 및 S1/S3 판정기 재계산 검증

실행 명령:

```powershell
C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -c "import json, sys; sys.path.insert(0, '.'); from scripts.gen3.analysis import g3_decide; s4=json.load(open('docs/research/proposal/20261207_gen38_prereg.json',encoding='utf-8')); s3=json.load(open('docs/research/proposal/20261202_s3_prereg.json',encoding='utf-8')); print('designation_eq_s3:', s4['designation']==s3['designation']); print('designation_problems:', g3_decide.designation_problems(s4)); print('H37_base_eq_S3_H10:', s4['arms']['proposal_common']['share_options']==s3['phase2_freeze']['selected']['H']['share_options'] and s4['arms']['factorial']['H37']['added_share_options']=={})"
```

출력:

```text
designation_eq_s3: True
designation_problems: []
H37_base_eq_S3_H10: True
```

### 5.3 MAJOR-5 G4 (b-G) 반례 차단 재계산

실행 명령:

```powershell
C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -c "y={'H37':100.0,'H-L':100.0,'H-G':92.0,'H-LG':92.0,'H-B':93.0,'H-LB':93.0,'H38':94.0,'H-GB':94.0}; r_gain=y['H38']/y['H37']; me_g=(y['H-G']+y['H-LG']+y['H-GB']+y['H38'])/(y['H37']+y['H-L']+y['H-B']+y['H-LB']); loo_g=y['H38']/y['H-LB']; print(f'R(H38:H37)={r_gain:.6f}, ME_G={me_g:.6f}, R(H38:H-LB)={loo_g:.6f}, v01_pass={me_g<=1.0}, v02_pass={(me_g<=1.0 and loo_g<=1.0)}')"
```

출력:

```text
R(H38:H37)=0.940000, ME_G=0.963731, R(H38:H-LB)=1.010753, v01_pass=True, v02_pass=False
```

### 5.4 사양 JSON 정규 레이아웃, 옵션 14개, 시운전 문턱 목록 및 불변 항목 대조

실행 명령:

```powershell
C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -c "import json, subprocess, pathlib; root=pathlib.Path('.'); text=(root/'docs/research/proposal/20261207_gen38_prereg.json').read_bytes().decode('utf-8').replace('\r\n','\n'); obj=json.loads(text); v01=json.loads(subprocess.check_output(['git','show','0047a2f:docs/research/proposal/20261207_gen38_prereg.json']).decode('utf-8')); s3=json.load(open('docs/research/proposal/20261202_s3_prereg.json',encoding='utf-8')); print('canonical_indent1:', json.dumps(obj,ensure_ascii=False,indent=1)+'\n'==text or json.dumps(obj,ensure_ascii=False,indent=1)==text); opts=obj['modules']['options']; mp=sum(obj['modules']['module_params'].values(),[]); print('options_14:', len(opts)==14, sorted(mp)==sorted(o['key'] for o in opts if not o['key'].startswith('mod_'))); phis=obj['stage0']['pilot']['shadow_records']['L_virtual_latches']['phi']; kappas=obj['stage0']['pilot']['shadow_records']['G_virtual']['kappa_min']; print('sweep_19_11:', len(phis)==19 and phis==[round(0.05+0.025*k,3) for k in range(19)], len(kappas)==11 and kappas==[round(0.5+0.05*k,2) for k in range(11)]); print('maps_seeds_scale_unchanged:', v01['tuning']['maps']==obj['tuning']['maps']==s3['tuning']['maps'], v01['evaluation']['maps']==obj['evaluation']['maps']==s3['evaluation']['maps'], obj['evaluation']['seeds']==[5,6,7,8,9], all(v01['scale'][k]==obj['scale'][k] for k in ('regression_h','pilot_h','tuning','evaluation_required','evaluation_auxiliary','total_h')))"
```

출력:

```text
canonical_indent1: True
options_14: True True
sweep_19_11: True True
maps_seeds_scale_unchanged: True True True True
```
