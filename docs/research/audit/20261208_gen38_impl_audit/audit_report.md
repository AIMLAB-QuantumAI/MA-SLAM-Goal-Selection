판정: PASS
감사 모델: claude-opus-5-5 (Claude), 대상 커밋 95974ce

# Gen.3.8 모듈 L, G, B 구현 독립 감사 보고 (S4 사전등록 v1.0의 0단계)

감사일: 2026-12-08. 대상: 가지 `2d-simul-project`, 커밋 `95974ce`(기준 커밋 `d9c37f2`). 정본: `docs/research/proposal/20261207_gen38_prereg.md` v1.0과 사양 JSON `docs/research/proposal/20261207_gen38_prereg.json`. 이 감사는 Antigravity 한도 소진으로 Claude가 맡았고, 이전 작업자의 부분 보고는 없었다(감사 시작 시 대상 폴더가 없었다).

## 1. 판정 요약

사전등록 3.2~3.7절의 결합 순서, 사유 우선순위, L의 창과 사본 규칙, G의 κ 정의, B의 허용량과 첫 송신 판정, 관문 순서, 옵션 표가 `sim2d_gen3/rah_modules.py`와 `sim2d_gen3/share.py`에 그대로 들어간 것을 코드로 확인했다. `off` 경로는 갈고리가 모두 `None` 검사로 건너뛰고, 리팩터링한 `order`, `batch`, `fit` 함수와 요약 관문의 호출 순서가 기준 코드와 같은 연산 순서를 가지며 난수를 쓰지 않는다. `shadow` 경로는 모드 결정, 송신, 순번, 송신 지점, 전송 상태를 바꾸는 호출이 없고 기록은 `extra_summary["modules"]`에만 쓴다. 3.6절의 시험 17개가 이름대로 있고 비트 동일 2개를 뺀 시험 45개(세 파일)가 통과했으며, 빈 단언과 건너뛰기는 없다. BLOCKER와 MAJOR는 없고, 시험 보강 MINOR 2건과 NOTE 7건을 남긴다. 6.1절 회귀 486 에피소드는 감사 종료 시점(2026-12-08 07:11)에 기준 코드 쪽 기록이 진행 중이었고 `regress_summary.json`이 없어 회귀 결과 칸은 "미확인(실행 중)"이다. 6번 항목은 코드 대조와 고정 자료 대조 시험의 구조로만 판정했다.

## 2. 지적 표

| 번호 | 등급 | 근거 위치 | 내용 | 고치는 방법 |
|---|---|---|---|---|
| 1 | MINOR | `sim2d_gen3/share.py:1065-1074`, `tests/gen3/test_rah_modules.py:72-93` | `test_loss_q1_snapshots`는 `LossSwitch`에 이웃 배열과 사본을 직접 넣어 시험한다. 정책 쪽의 사본 구성(모든 j ≠ i, `tcp_connection`이 `None`이면 (0, 0))과 N1 = {인접이고 끝점인 j} 계산(`adjacency & endpoint`, i 제외)은 어떤 시험도 거치지 않는다. 코드 자체는 3.3절과 맞다. | 가짜 전송(연결 하나는 `None`, 하나는 계수 있음)과 끝점이 아닌 인접 로봇을 둔 정책 수준 시험을 더해 q̂_1 값과 사본 배열을 단언한다. |
| 2 | MINOR | `sim2d_gen3/share.py:1225-1234`, `tests/gen3/test_share_hybrid_gen38.py:181-206` | f̂_D의 실패 정의 중 정지 포기(`transport.abandon`이 참)는 시험되지 않는다. `test_loss_settle_order`는 `done`과 `exhausted`만 넣는다. 코드는 포기 분기에서 실패를 관측한다. | `pending` 상태와 `abandon`이 참을 돌려주는 가짜 전송으로, 포기 결과가 실패로 창에 들어가고 (j, 순번) 정렬을 따르는지 단언하는 사례를 더한다. |
| 3 | NOTE | `sim2d_gen3/rah_modules.py:56, 180, 229`, `sim2d_gen3/share.py:878-892`, 사전등록 3.2절 1단계 | 해석 (가): `mode_lock`에서 L, G만 기록 전용이고 B는 `on`이면 송신을 제한한다. 3.2절 1단계 문장("모듈은 `shadow`처럼 기록만 한다")을 글자대로 읽으면 B도 포함되지만, 이 단계는 모드 결정 단계이고 사전등록의 고정 팔 HR, HD는 모듈이 모두 `off`다(5.4절, JSON `arms.auxiliary`). 사전등록된 실행에는 영향이 없다. | 해석을 결정 기록이나 사전등록 16절 개정 이력에 한 줄로 남긴다. |
| 4 | NOTE | `sim2d_gen3/rah_modules.py:63-66`, JSON `stage0.pilot.shadow_records.L_virtual_latches.rule` | 해석 (바): 가상 걸쇠는 ψ_lo만 0.10으로 고정하고 N_L, m_L, ρ_L, T_q, m_q는 팔의 옵션값을 쓴다. 사양은 "나머지는 3.3절 고정값"이다. 시운전 팔(`gen38_pilot.shadow_options`)은 매개변수 키를 넘기지 않아 기본값이 곧 고정값이므로 6.2절 결과는 같다. | 가상 걸쇠 생성 시 고정값을 상수로 쓰거나, 시운전 분석기가 기록의 매개변수가 기본값인지 확인하게 한다. |
| 5 | NOTE | `sim2d_gen3/share.py:791-809`, `scripts/gen3/benchmark_s4_tune.py:124-140` | 해석 (사): `mod_*="off"`를 명시로 주면 허용하고 `options`에 남긴다. 같은 동작이 다른 `share_options`와 팔 식별을 가질 수 있다. 조정과 평가 실행기는 꺼진 모듈의 키를 넣지 않아(`proposal_options`) H37의 `share_options`는 S3 H와 같다. | 명시 `off`를 정규화에서 지우거나 오류로 하는 안을 2단계 동결 전에 정한다. 지금 실행 경로에는 영향이 없다. |
| 6 | NOTE | `sim2d_gen3/share.py:1062-1076`, 사전등록 6.2절 | L의 막대그림과 가상 걸쇠가 받는 p는 G 3단계를 거친 값이다. 6.2절의 "기존 제안 p"와는 G가 `on`일 때만 다르고, 시운전은 세 모듈이 모두 `shadow`라 같다. | 다른 설정에서 가상 걸쇠를 읽을 일이 생기면 2단계 p를 따로 넘긴다. |
| 7 | NOTE | `scripts/gen3/regress_gen38.py:262-300, 352-360` | 회귀 대조는 6.1절 비교 항목(`regress_gen37.run_one` 지문)과 `extra_summary`, `gate_deferrals` 키 집합을 판정에 쓰고, `extra_summary` 값 차이는 참고(`record_value_notes`)로만 남긴다. 6.1절이 요구하는 범위는 충족한다. 반면 비트 동일 시험(`test_gen38_off_bitexact`, `test_gen38_shadow_bitexact`)은 `share_summary` 값까지 비교한다. | 회귀 보고를 읽을 때 `record_value_notes`가 `off` 묶음에서 비어 있는지 함께 확인한다. |
| 8 | NOTE | `tests/gen3/test_share_hybrid_gen38.py:21-26, 134-177` | 비트 동일 시험 2개의 표본은 train_v2 앞 2장 x 시드 0 x R1 x 3조건(30% 손실, sub-GHz, 사무실 5 GHz), 60결정 6 에피소드다. 6.1절 표본(486 에피소드, 1200결정)은 `regress_gen38.py`가 맡는다. 시험은 `git archive`로 푼 `d9c37f2` 코드를 별도 프로세스에서 돌려 만든 고정 자료와 비교하므로 구현을 복사한 기대값이 아니다. | 없음. 계약 3.6절의 "비교 항목"은 같다. |
| 9 | NOTE | `tests/gen3/test_rah_modules.py:120-160` | `test_shadow_virtual_latches`는 가상 걸쇠와 `on` 상태 기계가 같은 `_advance` 함수를 쓰므로 배선 확인에 가깝다. 계약 문구("같은 입력의 `on` 상태 기계 계산과 같음")는 충족한다. | φ 하나에 대해 손으로 계산한 발동 로봇-초 기대값 사례를 더하면 독립성이 커진다. |

## 3. 항목별 확인 결과

| 항목 | 확인 결과 | 근거 위치 |
|---|---|---|
| 1. 결합 순서 | 맞음 | 1단계 고정: `share.py:1050-1053`(`lock`이면 p와 사유 `lock`, `rah_modules.py:56, 180`의 `locked`로 L, G는 `acts` 거짓). 2단계: 첫 `enqueue`는 `rah_mode_start`(1054-1055), 그 밖은 `rah_mode_step(mode, -inf, rho, t, θ_hi, θ_lo, 0.0)`으로 문턱 부분만(1056-1058). 3단계 G(1062-1064), 4단계 L(1065-1076), 5단계 체류 시간(1077-1087, `t - since ≥ dwell_s`). 사유 우선순위는 `reason = why or reason`의 덮어쓰기 순서(start/rho → reach → loss)와 `lock`에서 L, G가 사유를 내지 않는 구조로 `lock > loss > reach > start > rho`가 된다. 체류 중과 p = 현재 모드일 때 `self.reason[i]`를 바꾸지 않는다(1081-1083 분기 밖). 첫 `enqueue`: `reason = ["start"]*n`(1008-1009), L 창이 비어 걸쇠 불가(`fail_rate`가 m_L ≥ 1 미만이면 `None`, `rah_modules.py:102-104`). 모두 `off`/`shadow`일 때의 동치: 기존은 `rho is None or t - since < dwell`이면 유지, 아니면 문턱(`share.py:691-701`). 새 경로는 문턱으로 p를 낸 뒤 `p != mode and t - since ≥ dwell`일 때만 바꾸므로 같은 모드, 같은 `since`, 같은 `mode_switches`를 낸다. `test_module_order`(`test_share_hybrid_gen38.py:382-416`)가 L 우선, 체류 시간, `reach > start`, `lock` 우선을 단언한다. JSON `modules.composition_order`, `modules.reasons`와 같다. |
| 2. L | 맞음 | 창: `deque(maxlen=N_L)`와 결과 누계 `total`, 해제 위치 `since`로 최근 min(N_L, total - since)개(`rah_modules.py:59-60, 96-105`). 실패와 성공: `done`이면 성공(`share.py:1216-1218`), 정지 포기 참(1229-1234)과 `exhausted`(1237-1239)는 실패. `out_D`만 관측(`observe = self.loss if direct else None`, 1215). 정렬: `_settle_all` 끝의 `flush`가 (j, 순번)으로 정렬해 넣는다(`share.py:1245-1246`, `rah_modules.py:78-86`, 순번은 `key[3]` = `Message.seq`, `sim2d/comm.py:409-410`). 한 마이크로스텝 지연: `enqueue`에서 `_update_modes`가 `_settle_all`보다 먼저다(`share.py:1266-1267`). q̂_1 사본: 매 `_update_modes`의 걸쇠 판단 전에 모든 j에 대해 `tcp_connection(i, j)`의 `timeouts`, `samples`, 없으면 (0, 0)(`share.py:1066-1072`). 기준 사본: `observe_snapshot`이 t - T_q 이하의 가장 최근 사본 하나만 앞에 남기고(`rah_modules.py:88-93`), `loss_ratio`는 그 사본이 t - T_q 이하일 때만 빼고 아니면 (0, 0) 기준(107-118). N1: `adjacency & endpoint`에서 i 제외(`share.py:1073-1074`). m_q 미만이면 `None`(118). 걸쇠 세 조건(`rah_modules.py:130-135`: p = D, ρ̂ 정의·≤ ρ_L, κ 정의·< 1, f̂_D 정의·≥ φ). 한 방향 갱신: 진입 상태로 해제만 또는 걸기만 검사(124-136). 해제와 창 비움: `loss_unlatch`, q̂_1 정의·≤ ψ_lo이면 `since = total`(125-128). 규약 오류: `mod_loss == "on"`이고 `tcp_like`가 아니면 `enqueue`에서 `ValueError`(`share.py:1254-1255`). 연결 상태 불변: `tcp_connection`은 사전 조회만 한다(`transport.py:1012-1014`), 연결 생성은 `_tcp_conn`(1005-1010)뿐이다. |
| 3. G | 맞음 | κ: `members = (comp == comp[i]) & endpoint`, `members[i] = False`, N_i = members & 자기 링크 행(`rah_modules.py:188-197`). `comp[i] < 0`이나 구성원 0이면 `None`(190-196). 규칙: p ≠ R이거나 κ 미정의면 그대로, `design_a` 거짓이면 그대로, κ ≥ κ_min이면 `acts`일 때만 D와 `reach`(199-212). 교차 검사: `mod_reach == "on"`이고 `design_a` 거짓이면 오류(`share.py:803-804`). κ 미정의에서 L이 걸지 않는 것은 `_advance`의 `kappa is None` 조건(`rah_modules.py:130`). |
| 4. B | 맞음 | A_i: `_update_allowance`가 i의 끝점·내보내기·`comp ≥ 0`, j는 같은 성분 끝점(j ≠ i), 모듈 커서 뒤 `log[start:]` 전체로 순번 0 메시지를 만들어 `encode_compact` 길이를 더한다(`share.py:1137-1161`). `all_pairs`(`share.py:164-186`)와 조건, 내용, 부호화가 같고, 봉투 머리는 고정 길이 구조체(`sim2d/comm.py:342, 355-358`, `transport.py:75-111`)라 순번과 수신자에 무관하다. `env._msg_seq`, `env._sent_upto`, 전송에 쓰지 않는다. 호출 위치는 `_absorb_own`(1261) 뒤, 송신(1271-1279)과 요약(1281) 전(1269-1270). S_i: `_submit`이 `transport._sizes`로 더한다(1108-1114). F_ij: 키 `(x << 16) | y`, R과 D가 같은 사전 `_first[(i, j)]`(`rah_modules.py:248-266`, `share.py:1116-1122`). 보호 송신은 검사 생략(`share.py:1124-1131`). 축소: R은 `cand`에서 출처 i이고 F_ij에 없는 칸을 같은 `order`, `batch`로(1363-1372), D는 `pending_D` 전체를 앞에서부터 `busy`, `has`, F_ij를 빼고 최대 `cap_direct`개를 모아 `fit`(`rah_frame_fit`)으로(1465-1482). 빈 축소: `_defer_map`이 `gate_deferrals["budget"]`과 `deferred_map`을 올리고 `break`(1133-1135, 1367-1369, 1477-1479). 축소 송신 뒤 `trimmed_sends`를 올리고 `break`(1384-1386, 1494-1496). 관문 순서: 큐 관문(기존 위치) → 예산 → 연결 관문(축소한 최종 `payload`로, 1373-1376, 1483-1486). 요약: `queue_ok` → `acts`일 때 예산 검사, 넘으면 `sync_deferred`와 `gate_deferrals["budget"]`, `deferred_summary`, `continue` → 연결 관문(1541-1555). 요약 크기는 `encode_compact`가 요약 종류에 `encode_message`를 쓰므로 전송 장부와 같다(`transport.py:79-80, 702-703`). `test_budget_*` 6개가 각 규칙을 단언한다. |
| 5. 옵션 | 맞음 | 14개 키의 형, 범위, 기본값(`share.py:767-781`)이 3.7절 표와 JSON `modules.options`와 같다. `loss_min_n`의 스키마 상한 200과 교차 검사 `loss_min_n ≤ loss_window`(806-808)로 [1, `loss_window`]가 된다. `off` 모듈의 매개변수 키 오류(797-801, 접두어 `loss_`, `reach_`, `budget_`는 기존 키와 겹치지 않는다). 정규화는 기존 유일 경로 `validate_options`(1644-1648)와 `normalize_option_values`를 지난다. 기록에는 준 옵션만(`self.options = dict(given)`, 862). H37: 조정 실행기 `proposal_options`(`benchmark_s4_tune.py:124-140`)가 H10 옵션만 넣으므로 `share_options`는 S3 H와 같다. 팔 식별 규칙은 같고 소스 해시만 `ARM_SOURCE_FILES` 추가로 달라진다(4절이 예고한 차이). `test_gen38_options_schema`가 정규화, 범위, 열거, 교차 검사, 기록을 단언한다. |
| 6. 비트 동일 | 코드 대조 맞음, 회귀 결과 미확인(실행 중) | `off`: 모듈 객체가 `None`이고 `_modules` 거짓이라 `_update_modes`의 기존 분기(1030-1042), `_settle_all`의 관측(`observe`가 `None`), 허용량 계산, 예산 분기가 모두 건너뛰어진다. `_send_relay`의 `order`(1334-1342)는 기존 `if cap and len > cap and prio` 조건의 부정을 조기 반환으로 쓴 같은 정렬이고, `batch`(1344-1352)와 `_send_direct`의 `fit`(1447-1462)은 기존 본문과 같은 연산이다. `_submit`의 기존 본문은 `_transmit`으로 이름만 바뀌었다(1163-1172). 요약 관문은 `design_a`일 때 큐 관문을 먼저 부르고 실패하면 연결 관문을 부르지 않는 기존 단락 평가와 같다(1541-1549). 난수를 쓰는 새 호출은 없다(`rah_modules.py`는 난수를 쓰지 않고, 새 코드의 넘파이 호출은 결정적 연산뿐이다). `shadow`: 모드는 `acts` 거짓으로 바뀌지 않고, `_update_allowance`와 `_over_budget`의 임시 메시지는 제출하지 않으며 순수 부호화만 한다. `tcp_connection`은 연결을 만들지 않는다. 키 집합: `modules`는 `_modules`일 때만(918-919), `budget` 키는 `budget.acts`일 때만(889-890). 고정 자료 `tests/gen3/fixtures/gen38_base_d9c37f2.json`은 `base_commit` d9c37f2892f0, 6 에피소드, 비교 항목에 `env_rng`, `transport_rng`, `state_digest`, `share_summary`가 있다. 구현 작업자 보고: 비트 동일 시험 2개 통과(2510초, 1885초), 감사자는 재실행하지 않았다. 회귀 요약 `regress_summary.json`: 미확인(실행 중, 2026-12-08 07:11 기준 기준 코드 쪽 20조각 기록 중, 새 코드 24조각 대기). |
| 7. 정보 경계 | 맞음 | 모듈이 읽는 것: 자기 링크 행 `wire_state.adjacency[i]`(1060), 성분 `comp`, 능력 표의 끝점(Gen.3.7과 같은 `endpoint_export`), 자기 연결 `tcp_connection(i, j)`(1069), 자기 로그 `env._own_log[i]`(1145), 자기 제출 메시지의 `_sizes` 항목(1113, Gen.3.7 요약 코드와 같은 방식), 출발지 i의 키 결과(`_settle_all`의 `_acting = pair[0]`). 모듈 상태는 로봇 i 또는 쌍 (i, j) 색인만 읽는다(`rah_modules.py` 전체). 다른 로봇의 전송 상태나 실제 지도를 읽는 곳은 없다. `test_gen38_info_boundary`(세 조건, 세 모듈 `on`, `mode_lock` relay 포함)가 기존 대리 객체(`test_share_hybrid.py:1050-1190`)로 통과한다. |
| 8. shadow 기록 | 맞음 | 칸: `unit_bin`은 100칸, 1.0은 마지막 칸(`rah_modules.py:30-32`), `rho_bin`은 500칸과 5 초과 넘침 칸(35-36, `share.py:1049-1050`). 가중치는 `enqueue`의 dt(로봇-초). f̂_D는 정의되고 p = D, q̂_1은 정의, κ는 정의되고 p = R(`rah_modules.py:141-145, 201-203`). 가상 걸쇠: φ 19개 x {해제 ψ_lo 0.10, 해제 끔}, 각자 `since`로 자기 창만 비움, 같은 `_advance`로 한 방향 갱신, 체류 시간 없음, 발동은 걸림이고 p = D(17-18, 63-66, 151-156). G 가상 발동 11개, p = R, `design_a`, κ ≥ v(19-20, 204-208). B 가상 초과: β 2개, 제출 직전 S_i로 판정, 보호 송신 제외, 구성 `summary`, `with_relay`, `resend_only`(21-22, 224, 252-266, `share.py:1116-1122`). 시운전 분석기: 분위수는 누적 비율이 처음 q 이상인 칸의 오른쪽 경계, 총 가중치 0이면 `None`(`gen38_pilot.py:60-73`). 순서 1은 엄격 부등식(76-80), 순서 2는 목표 0.5 이상, 빠른 네 조건 0.05 이하, G는 10 kbit/s 0.10 이하(83-95, 196-203), 순서 3 교체는 통과 값 안에서 중점 또는 3등분점, 같은 거리면 큰 값(98-140), 교체 뒤 재정렬(L 오름차순, G 내림차순), 분리 실패는 교체가 필요할 때만(111-121), 후보는 φ → κ → β 순 곱(213-220). JSON `stage0.pilot`과 같다. `test_gen38_stage0_tools.py`가 경계와 동률 사례를 단언한다. |
| 9. 시험 | 맞음(MINOR 2건) | 17개 이름이 모두 있다(`test_rah_modules.py` 4개, `test_share_hybrid_gen38.py` 13개). `skip`, `xfail`, `importorskip` 없음. 기대값은 합성 입력에서 손으로 정한 값(예: `test_rah_modules.py:32, 84, 100, 170-173`)이거나 `all_pairs` 실제 실행(`test_share_hybrid_gen38.py:226-247`), 기준 코드 고정 자료(134-177)다. 비트 동일 시험은 `git archive`로 푼 `d9c37f2`를 별도 프로세스에서 돌린 지문(S2 15.3절 항목과 `share_summary`)과 비교한다. 보강할 곳은 지적 1, 2. |
| 10. 범위 | 맞음 | `git diff d9c37f2 95974ce --stat -- scripts/gen3/eval_suite.py scripts/gen3/run_benchmark.py sim2d_gen3/transport.py sim2d_gen3/env.py sim2d_gen3/share_baselines/` 결과는 `arm.py` 1줄 변경뿐이다. `arm.py`는 `ARM_SOURCE_FILES`에 `"sim2d_gen3/rah_modules.py"` 한 항목만 더했다(`--numstat` 1 1). |
| 11. 작성자 해석 | 맞음(NOTE 3건) | (가) 지적 3: 사전등록 팔에 영향 없음, 기록 권고. (나) 막대그림은 비우지 않는 창(`fail_rate`의 `since` 기본 0, `rah_modules.py:99-100`), 가상 걸쇠는 각자 `since`: 6.2절의 신호 분포와 가상 걸쇠 규칙에 어긋나지 않는다. (다) L `virtual`은 `acts` 거짓일 때만, G와 B `virtual`은 늘: 6.2절은 `shadow` 기록만 정하고 `on`의 추가 기록은 판정에 쓰이지 않는다. (라) `reason_switches`는 실제 전환(`share.py:1084-1087`), `latch_count` 등은 설정값 걸쇠: 3.2절 "모듈 사유 전환 수", 9.6절 "걸쇠 수"와 맞다. (마) 갱신 전 사유에 dt: `relay_robot_s`, `direct_robot_s`와 같은 누적(3.2절 기록 규칙). (바) 지적 4. (사) 지적 5. (아) `shadow`에서도 구성별로 나눠 셈: `shadow` 시험이 `sum_S = protected_bytes + budget_bytes = app_bytes_generated`를 단언하고(`test_share_hybrid_gen38.py:175-176`) 송신에 영향이 없다. |

## 4. 직접 실행한 명령과 출력

모든 명령은 저장소 루트 `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`에서 실행했다. git 상태를 바꾸는 명령은 쓰지 않았다.

1. `git log --oneline -5`, `git branch --show-current`

```
95974ce feat(gen3): Add the S4 stage-0, queue and verdict tools
0c779ce feat(gen3): Add the Gen.3.8 modules L, G and B to hybrid_rah
d83124e docs(s4): Freeze phase 1 of the Gen.3.8 preregistration
79be54b docs(governance): Declare the Gen.3.8 revision
af310b7 feat(notebooks): Show the S4 Gen.3.8 preregistration in 04 and 05
2d-simul-project
```

2. `git diff d9c37f2 95974ce --stat` (발췌)

```
 sim2d_gen3/nbtools/studies.py                      |  382 ++++-
 sim2d_gen3/rah_modules.py                          |  279 ++++
 sim2d_gen3/share.py                                |  311 ++++-
 sim2d_gen3/share_baselines/arm.py                  |    2 +-
 29 files changed, 8837 insertions(+), 35 deletions(-)
```

3. `git diff d9c37f2 95974ce --stat -- scripts/gen3/eval_suite.py scripts/gen3/run_benchmark.py sim2d_gen3/transport.py sim2d_gen3/env.py sim2d_gen3/share_baselines/` 와 `--numstat -- sim2d_gen3/share_baselines/`

```
 sim2d_gen3/share_baselines/arm.py | 2 +-
 1 file changed, 1 insertion(+), 1 deletion(-)
1	1	sim2d_gen3/share_baselines/arm.py
```

4. `git diff d9c37f2 95974ce -- sim2d_gen3/share.py sim2d_gen3/share_baselines/arm.py`: 전체를 읽어 3절 표의 행 번호와 대조했다.

5. `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -m pytest tests/gen3/test_rah_modules.py tests/gen3/test_share_hybrid_gen38.py tests/gen3/test_gen38_stage0_tools.py -q -p no:cacheprovider -k "not bitexact"`

```
.............................................                            [100%]
45 passed, 2 deselected in 183.53s (0:03:03)
```

6. 시험 이름과 건너뛰기 확인: `grep -n "skip\|xfail\|importorskip"` 세 시험 파일(출력 없음), `grep -n "def test_" tests/gen3/test_rah_modules.py tests/gen3/test_share_hybrid_gen38.py | wc -l`

```
17
```

7. 고정 자료 읽기(읽기 전용 파이썬)

```
d9c37f2892f039406ed7d8b598b4ea13b2c7cd10 python tests/gen3/test_share_hybrid_gen38.py --make-fixture {'decisions': 60, 'maps': 2, 'profiles': ['loss30', 'sub_ghz_lowrate', 'wifi5_office'], 'protocol': 'tcp_like', 'rules': 'off', 'seed': 0, 'share_options': {'stall_floor_s': 10.0, 'stall_kappa': 2.0, 'window': 3}, 'split': 'train_v2'}
6 [...]
['belief_sha256', 'censored', 'condition', 'coverage_hex', 'coverage_trace', 'd95', 'env_rng', 'initial', 'moves', 'new_known', 'share_summary', 'state_digest', 'state_digest16', 'steps', 'transport', 'transport_rng']
```

8. 회귀 출력 폴더 확인: `ls //wsl.localhost/Ubuntu-22.04/home/oldcast1e/maslam_out/gen38_regress_20261208` (2026-12-08 07:11)

```
base_d9c37f2
jobs.txt
logs
```

`regress_summary.json`과 `record_*.json`이 아직 없다. `jobs.txt`는 기준 코드 20조각(`--record base --shard i/20`)과 새 코드 24조각(`--record new --shard i/24`) 44줄이고, `logs/base_6.log`는 `7/11 H37_off|H37@cluttered_degraded|off|...`까지 진행했다. `logs/make_base.log`의 기준 커밋은 `d9c37f2892f039406ed7d8b598b4ea13b2c7cd10`이다.

9. 사양 JSON 읽기(읽기 전용 파이썬): `modules`(`common`, `options`, `composition_order`, `reasons`, `L`, `G`, `B`), `arms`(`proposal_common`, `factorial`, `auxiliary`, `literature_baselines`), `implementation`, `stage0`을 출력해 3절 표와 대조했다. T1(`e2e_message_arq`)은 `protocol_overrides`의 legacy ACK 10초와 `ProtocolConfig.max_retries` 기본 3(`transport.py:437-438`, `experiment/levels.py:40-50`)으로, 회귀의 기준선 묶음이 `protocol_params` 없이도 T1 설정이 됨을 확인했다.

## 5. 남은 확인

- 6.1절 회귀 486 에피소드의 `regress_summary.json`(`state`가 `PASS`, 묶음별 `mismatched` 0, `off` 묶음의 `record_value_notes`)은 총괄이 따로 확인한다.
- 비트 동일 시험 2개는 감사자가 재실행하지 않았다(작업 지시의 제약).
