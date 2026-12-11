판정: PASS
감사 모델: claude-opus-5-5, 대상 커밋 e1fe874

# S4 사전등록 v1.1 개정과 도구 수정(Gen.3.8) 독립 재감사 보고

대상 차이는 `git diff 82d641a e1fe874`(커밋 c116316, 0917f48, 0d7b45b, 87992d3, e1fe874)이고, 판정은 커밋된 내용으로 했다. 감사한 경로의 작업 트리는 e1fe874와 같다(`git status --short`가 비어 있음, 4절 명령 2).

## 1. 판정 요약

v1.1 개정은 v1.0 6.2절의 "신호 분리 실패" 규칙(사전등록 md:330, v1.0 md:323)에 따른 연구 책임자 결정이고, 결정 문서 2.3절 수치(10 kbit/s 발동 비율이 모든 문턱에서 0.44 이상이라 통과 값 없음, a 1.00, b 0.67로 b ≤ a)가 G 제외를 뒷받침하며, 문서에 조정·평가 결과 파일을 근거로 쓴 흔적은 없다. (a)의 sub-GHz 칸 삭제는 v1.0이 그 칸을 G의 목표로 정한 설계(v1.0 md:58)에서 따라 나오고, 2.5절 목업의 방향(sub-GHz에서 H-LB 68 대 H37 112)으로 보면 통과 가능성이 높은 칸을 뺀 것이어서 제안에 유리한 사후 선택으로 보기 어렵다. md, 사양 JSON, 판정기, 조정·대기열 실행기, 시운전 도구, 노트북 읽기 함수는 같은 2² 설계(네 팔, H38 격자 4설정, G4 69칸, 무익 검사는 30% 손실만)를 구현하고, 규모 산술과 시험의 수작업 기대값을 직접 다시 계산해 모두 맞았다. DC 메모리 수정은 MAP_DELTA이면서 DDS가 아닌 경우에만 전송 계층 사본의 칸 목록을 비우고, 전달은 받은 바이트를 해독하며, 구간 합집합은 기존 `canonical_cells`(이어 붙인 목록)와 같은 결과를 낸다(직접 대조 3,000건 불일치 0). 허용된 시험 129개가 모두 통과했고 BLOCKER와 MAJOR는 없으며, MINOR 5건과 NOTE 6건을 남긴다.

## 2. 지적 표

| 번호 | 등급 | 근거 위치 | 내용 | 고치는 방법 |
|-|-|-|-|-|
| MINOR-1 | MINOR | `docs/research/proposal/20261207_gen38_prereg.json`:1321(`scale.note`), 같은 파일 :1331(`execution.max_heavy_default` 4), :1332(`execution.rule`), md:505, md:529, `scripts/gen3/benchmark_s4_queue.py`:390~391, 560 | `scale.note`가 "the runner runs such shards one at a time (execution.heavy_units)"라고 적어 기본값 4(수정 뒤)와 어긋난다. md 12절 9항, 13절, 실행기는 모두 `--max-heavy` 기본 4다. 실행 동작에는 영향이 없는 낡은 문구다. | `scale.note`의 끝 구절을 "the runner runs at most --max-heavy such shards at a time (default 4 after dc_memory_fix)"로 고친다. |
| MINOR-2 | MINOR | md:471, md:3, md:561, 결정 문서 `20261208_gen38_stage0_pilot.md`:76, :102, :130, `git show c116316:`결정 문서 66~94행 | md 10.1절이 "G를 켠 팔은 G 제외 결정의 근거로 남긴다"고 적어, 결정 문서 2.5절의 "판정이나 선택에 쓰지 않는다"(:102)와 4절 비고(:130)와 어긋난다. 2.5절 목업(조정 지도 한 장의 팔별 D95와 바이트)은 2026-12-08 결정 요청(c116316)에 이미 있었으므로, md:3과 md:561의 "결과를 보기 전의 개정"은 "조정·평가 결과를 보기 전"으로 범위를 밝혀야 정확하다. md:471의 "H-LB가 v1.1의 H38과 같은 설정"도 첫 설정(φ 0.15, β 1.15, 결정 문서:78)에서만 성립한다. 개정 내용 자체는 6.2절 규칙만으로 정당하고 (a) 칸 삭제는 목업 방향과 반대라 판정은 바꾸지 않는다. | md 10.1절을 "G를 켠 팔은 결정 전 시연 자료로 남기며, 결정의 근거는 6.2절 규칙과 결정 문서 2.3절 시운전 수치다"로 고친다. md:3과 16절 v1.1 행의 "결과"를 "조정·평가 결과"로 쓰고, 목업이 결정 전에 있었으나 판정 칸 선택에 쓰지 않았음을 한 문장 더한다. H-LB 문장에 "첫 설정의"를 넣는다. |
| MINOR-3 | MINOR | `scripts/gen3/simulate_gen38.py`:37~40, 58~63, 323~330, 398(바뀌지 않음), `tests/gen3/test_simulate_gen38.py`의 `_v10_eight_arm_spec`과 `test_cache_reuse_and_summary`의 `monkeypatch.setattr(S, "load_spec", ...)`, 4절 명령 7 | 바꾸지 않은 목업 생성기는 v1.0 여덟 팔을 전제한다. 현행 v1.1 JSON으로 `arm_options(load_spec(), "H-G")`를 부르면 `KeyError 'H-G'`이고, H38 옵션에 `reach_kappa_min`이 없어 v1.0 목업의 H38(L+G+B)과 다르다(직접 실행). 시험은 v1.0 사양을 현행 JSON에서 다시 만들어 `load_spec`을 바꿔 끼우므로 이 비호환이 드러나지 않는다. md:471이 목업을 다시 돌리지 않는다고 적었지만, 05 목업을 재생성하거나 다시 요약하는 경로가 문서에 없다. | `simulate_gen38.py`가 v1.0 사양 사본(예: `git show 82d641a:docs/research/proposal/20261207_gen38_prereg.json`을 고정한 파일이나 `--spec` 옵션)을 읽게 하거나, md 10.1절과 JSON에 "목업 재생성은 82d641a의 사양 JSON과 0917f48의 코드로 한다"를 적는다. |
| MINOR-4 | MINOR | prereg.json:1337(`execution.dc_memory_fix.result_invariance`), 결정 문서:23~30, md:506, 커밋 87992d3 메시지("Steps (b) and (c) run the patched code against the reference code next") | JSON은 `baselines_r4` 24 에피소드 재대조를 "re-compared"로, Windows 60결정 결정별 요약 일치를 증거로 적었다. e1fe874 시점의 결정 문서 1.1절에는 가 단계 결과(264칸 중 263칸 일치)만 있고 나, 다 단계 결과는 없으며, 60결정 대조는 저장소 안에 기록 경로가 없다. md:506은 "다시 대조한다"(절차)로 적어 JSON보다 정확하다. 코드와 단위 시험으로 확인한 범위(전송 바이트, 전달, 지표, 장부 합집합)는 3절 12항대로 성립한다. | JSON 문구를 "to be re-compared (stage-0 doc 1.1 나, 다)"로 고친다. tune_a 전에 결정 문서 1.1절에 나, 다 결과와 WSL 비교 기록 경로, Windows 60결정 요약 파일 경로를 적는다. |
| MINOR-5 | MINOR | `scripts/gen3/analysis/g4_decide.py`:102(설명), :103~118(`spec_problems` 본문), :211~214, :264, :268~269, :281~285, :292, :295 | `spec_problems`의 설명은 "칸 수를 대조한다"고 하지만 `g4.cell_count`를 대조하는 코드가 없고, 팔 이름과 모듈 집합의 대응(H38={L,B}, H37=∅, H-L={L}, H-B={B})도 대조하지 않는다. `gate_g4`는 (a), (c), (d)에서 이름 "H38", "H37"을 그대로 쓰고 (b), (e)에서는 모듈 집합으로 찾으므로, 사양의 H38이나 H37 모듈 상태가 어긋나면 FAIL-FREEZE가 아니라 KeyError나 다른 대비가 된다. e1fe874의 JSON은 대응이 맞다(4절 명령 5, 9). | `spec_problems`에 `factorial_arms(prereg) == {frozenset({"L","B"}): "H38", frozenset(): "H37", frozenset({"L"}): "H-L", frozenset({"B"}): "H-B"}` 대조와 `g4.cell_count` 합계 대조를 넣고, 각각 변이 시험을 더한다. |
| NOTE-1 | NOTE | md:505, prereg.json:1332, `benchmark_s4_queue.py`:413, 429~430, 439~453, 480~481, 485~496 | 문서는 "제한값은 대기열 계획 파일에 적고"라고 하지만 제한값은 `queue_<단계>_limits.json`에 적히고(`max_heavy`, 실행 때 `run_max_heavy`), `queue_<단계>.json`에는 조각별 `heavy` 표시만 있다. `verify_queue`는 `heavy` 표시를 동결 계획과 대조하고, 제한값은 대조 대상이 아니다. 동작은 서로 어긋나지 않는다. | 문구를 "대기열 파일의 `heavy` 표시와 `queue_<단계>_limits.json`에 적는다"로 바꾼다. |
| NOTE-2 | NOTE | `g4_decide.py`:442~446, :613~620, md:411 | 사양과 판정기 상수의 어긋남을 세 관문 모두 FAIL-FREEZE로 처리하는 규칙이 md 9.3절 FAIL-FREEZE 행에 없다. 조정 중단 상태(STOP_STATES) 경로는 `spec_problems`를 부르지 않는다. 보고 동작에는 문제가 없다. | md 9.3절 FAIL-FREEZE 행에 "사양 JSON과 판정기 상수의 어긋남"을 더한다. |
| NOTE-3 | NOTE | `scripts/gen3/cells_benchmark.py`:2728, :2759 | 14절의 v1.1 문구는 맞지만, "구현과 평가를 아직 하지 않았으므로"(:2728)와 "표 14.1-1의 단계가 0이고 ... 구현, 조정, 평가는 시작하지 않은 상태다"(:2759)는 단계 1과 구현이 끝난 현재와 맞지 않는 v0 문구다. | 두 줄을 "조정과 평가 전이므로"와 "단계 1, 2단계 동결 전이면 조정과 평가는 시작하지 않은 상태다"로 고친다. |
| NOTE-4 | NOTE | `tests/gen3/test_dc_memory_fix.py`:47~56, :59~70, `sim2d_gen3/transport.py`:743 | 두 실행 비교 시험은 `tcp_like`, `hop_arq_only`에서 해제가 실제로 일어났는지를 그 시험 안에서 단언하지 않는다(해제 확인은 `e2e_message_arq` 한 규약의 별도 시험). 해제 조건이 DDS 외에는 규약과 무관하므로 결함은 아니다. | 비교 시험의 b 쪽에서 `_pending` 또는 큐에 남은 지도 사본의 `payload == ()`를 규약마다 단언한다. |
| NOTE-5 | NOTE | `tests/gen3/test_nbtools_studies.py`(0d7b45b 차이), `sim2d_gen3/nbtools/studies.py`:2083~2089 | `s4_status_rows`의 선행 연구 경계 행(미확인 Lakkakorpi 등, STAR, R3를 JSON에서 읽음)을 시험이 확인하지 않는다. 직접 호출 결과는 맞다(4절 명령 9). | 그 행이 세 이름과 확인 날짜를 담는지 단언을 더한다. |
| NOTE-6 | NOTE | `C:\AIMLAB\thesis\raw\Overview of Hybrid MANET-DTN Networking and its Potential for Emergency Response Operations.md`:141~149, md:74~75 | 개관이 전하는 Lakkakorpi 등은 출발지가 국소 정보(가용 대역 포함)로 MANET과 DTN을 고르고 종단 경로가 있어도 DTN을 고를 수 있다. 신규성 1의 "부하 비" 부분과 가장 가깝다. md는 이를 미확인으로 두고 원고 경계 문장을 원문 확인 뒤로 미뤘으므로 현재 서술은 범위를 넘지 않는다. | 원고 전에 Lakkakorpi 등(MSWiM 2010) 원문을 확보해 신규성 1 경계를 확정한다. |

BLOCKER 0, MAJOR 0, MINOR 5, NOTE 6이다.

## 3. 항목별 확인 결과

| 번호 | 항목 | 확인 결과 | 근거 위치 | 요지 |
|-|-|-|-|-|
| 1 | 개정의 정당성 | 맞음(서술 보완 MINOR-2) | md:330(v1.0 md:323) 분리 실패 규칙, 결정 문서:52~61(G 표, 0.44 이상, a 1.00, b 0.67), :113, :125~130, v1.0 md:58(Q1 "G: sub-GHz"), md:404, md:364, 결정 문서:84, :88(sub-GHz H37 112, H-LB 68), `git show c116316` 결정 문서 66~94행과 103행, 4절 명령 3, 10 | G는 통과 값이 하나도 없고 b ≤ a라 규칙상 분리 실패이며 결정은 규칙이 정한 경로(연구 책임자 결정)를 따랐다. 문서가 인용한 결과는 S3 G3 보고(v1.0부터 있던 근거), 0단계 회귀, 시운전, 목업뿐이고 `outputs/gen3`에는 S4 조정·평가 폴더가 없다(`s4_mockup_20261208`만 있음, WSL 내용은 미확인). (a) sub-GHz 칸과 sub-GHz 무익 검사는 v1.0 설계에서 G의 목표 칸이었으므로 G와 함께 빠지는 것이 설계상 일관되고, 목업 방향으로는 v1.1 H38(=H-LB)에 유리한 칸이라 유리한 사후 선택이 아니다. 다만 교집합 칸 하나가 줄어 관문은 기계적으로 느슨해진다. 결정 문서 :130의 "목업을 판정 칸 선택에 쓰지 않음"은 실제 개정(유리한 칸 삭제)과 맞고, md:471 문구만 어긋난다. |
| 2 | md와 JSON 일치, 산술 | 맞음(MINOR-1) | JSON `arms.factorial`, `tuning.H38.{order,candidates,first,futility}`, `tuning.total_settings`, `g4.cell_count`, `g4.fail_codes`, `scale`, `decisions.items`, `amendment.v1.1`, md:249~261, :355~364, :392~421, :508~529, :541~551, :561, 4절 명령 5 | 네 팔의 모듈 상태는 H38(on, off, on), H37(off, off, off), H-L(on, off, off), H-B(off, off, on)(L, G, B 순)이고 어느 팔의 `added_share_options`에도 `mod_reach`, `reach_kappa_min`이 없다. 격자 φ {0.15, 0.25} x β {1.15, 1.05}, 후보 4개, 첫 설정 (0.15, 1.15), 무익 검사는 loss30만이다. 재계산: 79 x 84 = 6,636, 14 x 7 x 300 = 29,400, 0.45 + 0.08 + 10.97 = 11.50, 9.0 + 14.9 + 15.0 = 38.9, 0.4 + 0.1 + 11.5 + 38.9 + 3.2 = 54.1(약 54), 37,800 - 29,400 = 8,400(= 4팔 x 2,100), 6,972 - 6,636 = 336(= 4설정 x 84). G4는 1 + 4 + 2 + 14 + 21 + 14 + 13 = 69이고 v1.0의 80에서 (a) 1, (b-G) 4, (e) ME_G 6을 뺀 값과 같다. G3r 278, G2r 284는 v1.0 시험(`82d641a:tests/gen3/test_g4_decide.py`:115)과 v1.1 시험(:117)이 같다. 실패 코드 14개는 JSON과 `FAIL_ORDER["G4"]`(g4_decide.py:60~62)가 같고, 결정 7개, 개정 이력 v1.1 행이 있다. |
| 3 | 요인 효과(9.2절) | 맞음 | `g4_decide.py`:211~221, :224~256, :264~288, md:382~390, 시험 `test_g4_decide.py`:126~157 | `main_effect_arms`는 L에서 (H-L, H38) 대 (H37, H-B), B에서 (H-B, H38) 대 (H37, H-L)를 돌려주고 `data.ratio`가 지도 합의 비를 내므로 ME_L, ME_B 정의와 같다. 하나 더하기는 by[{X}] 대 by[∅], 하나 빼기는 by[{L,B}] 대 by[{L,B} - X]이고, 상호작용은 R(by[{L,B}] : by[{B}]) / R(by[{L}] : by[∅]) = R(H38 : H-B) / R(H-L : H37)이다. 이름과 집합의 대응은 집합으로 계산하는 부분에서는 뒤바뀌어도 값이 맞지만, 대응 자체의 실행 시 대조는 없다(MINOR-5). |
| 4 | G4 판정(9.3절)과 spec_problems | 맞음(MINOR-5, NOTE-2) | `g4_decide.py`:37~48(ALPHA 0.025, NI 1.05, BYTES 1.20, CENS 0.02, 0.05, POLICIES), :260~313, :101~118, :442~446, `g2_decide.py`:161~163, md:392~421, 시험 :165~253, :341 | (a) loss30 한 칸에서 p_sup ≤ 0.025와 R1, R1+AB 점추정 ≤ 1.00(:267~271), (b-L) ME_L 풀링 p_sup, 정책별 ME_L 점추정, R(H38 : H-B) 점추정(:273~283), (b-B) R_bytes(H38 : H-L)의 97.5% 분위수 < 1.00(loss30, wifi5_office, :285~288), (c) 7조건 x {bapp, bapp25} 점추정 ≤ 1.20, (d) 7조건 x 세 정책 집합의 no_worse_cell, (d-cens) c_H38 ≤ min(c_H37 + 0.02, 0.05), (e) 13칸 p_ni ≤ 0.025와 p_worse > 0.025로 문서와 같다. 어긋남은 세 관문 모두 FAIL-FREEZE와 빈 칸, `prereg spec:` 오류로 보고되고(시험 :247~253) 다른 코드 순서와 보고 키 계약(시험 :341)은 유지된다. |
| 5 | 조정 실행기 | 맞음 | `scripts/gen3/benchmark_s4_tune.py`:39~49, :80~106, :130~147, :284~291, :352~362, md:361~364, 시험 `test_benchmark_s4.py`:123, :142, :174, :242 | `h38_candidates`는 동결된 `pilot_replacements` 없이는 거부하고(:85~87), L x B 밖의 키(κ 포함)를 거부하며(:96~98), φ 오름차순 바깥, JSON β 순서 안쪽의 곱이면서 후보 수 2 또는 4만 받는다(:99~105). `proposal_options`는 `mod_reach`가 `off`가 아니면 거부하고 켠 모듈의 키만 넣는다(:138~146). F-C는 조건별 생성 바이트 합의 비 ≤ 1.15(:46, :284~291), 무익 검사는 loss30만, 지도별 평균 차의 6장 평균 ≥ 0이면 무익이다(:49, :352~362). |
| 6 | 무거운 조각 동시 실행 제한 | 맞음(NOTE-1) | `benchmark_s4_queue.py`:89~109(조정 조각의 `condition_arm`은 [팔, 조건]), :128~151, :380~414, :429~453, :456~503, :507~527, :556~569, `benchmark_s3_queue.py`:493~504, 시험 `test_benchmark_s4.py`:538, :632, :659, :729, :745, :768 | `is_heavy`는 조각의 조건 가운데 하나라도 (DC, rate1e4)이면 참이라 조정 조각은 7조건 묶음 전체, 평가 조각은 단일 조건으로 판별된다. `launchable`은 `heavy` 조각만, 도는 무거운 조각 수가 한도 이상일 때만 막는다(:519~520). 한도는 1 이상만 허용되므로(:433~436) 무거운 조각만 남고 도는 것이 없으면 항상 시작되어 교착이 없다. S3 루프는 거짓이면 `k += 1`로 다음 조각을 본다(s3:502~504). 패치는 모듈 속성 치환(:526~527)이라 S3 `cmd_run`의 전역 이름 조회에 반영되고 `finally`에서 한도를 되돌린다(:566~569). 계획 파일과 시드는 동결 계획과 다이제스트 대조를 거치고(:470~479) 실행 순서만 바뀐다. |
| 7 | 시운전 도구와 simulate_gen38 | 맞음(MINOR-3) | `scripts/gen3/gen38_pilot.py`:38, :220~235, :262~273, `benchmark_s4_tune.py`:90~92, 시험 `test_gen38_stage0_tools.py`:141, :154, :167, `simulate_gen38.py`:37~63, 4절 명령 7 | `pilot_replacements.axes`는 L 축(교체 뒤), `reach_kappa_min: "excluded (v1.1)"`, B 격자 그대로이고 `loss_unlatch`를 함께 적는다. 분리 실패 목록에서 G는 `blocking`에서 빠지고 L 실패는 후보를 `None`으로 만들어 `h38_candidates`가 거부하므로 조정이 막힌다. 목업 생성기는 v1.0 여덟 팔을 전제하고 시험이 v1.0 사양을 재구성해 이를 감싸므로, 현행 JSON으로는 05 목업을 재현할 수 없다(MINOR-3). |
| 8 | 노트북 읽기와 14절 문구 | 맞음(NOTE-3, NOTE-5) | `sim2d_gen3/nbtools/studies.py`:1959~1961, :1978~1989, :2005~2015, :2059~2089, :2093~2130, :2280~2304, :2344~2347, `scripts/gen3/cells_benchmark.py`:2720~2834, `scripts/gen3/cells_mockup.py`:1537, 4절 명령 9 | `S4_FACTORIAL_ORDER`, `S4_EVAL_MODULE_ORDER`, `S4_G4_PARTS`, `S4_PI_DECISIONS`(7항목, 1과 3은 v1.0 문장 유지로 md:551과 같음), 역할 라벨이 JSON과 같고 직접 호출 결과가 네 팔, 69칸 분할, 경계 행을 맞게 낸다. 목업 읽기(`S4_MOCKUP_ARM_STATES`, `S4_MODULE_ORDER`)는 v1.0 여덟 팔 기록을 그대로 읽고, 05 노트북은 `H-LB`를 G를 뺀 제안 팔로 보이므로 md:471과 충돌하지 않는다. 14절에 v0 문구 두 줄이 남았다(NOTE-3). |
| 9 | 선행 연구 경계(2절) | 맞음(NOTE-6) | md:64, :68~80, JSON `novelty_boundary`, thesis/raw 원문 행(4절 명령 11), `Get-ChildItem` 결과(4절 명령 10) | 표본 다섯 개를 원문 행으로 대조해 모두 맞았다. HYMAD: Dmax 지름 상한(298~299), 집단 안 거리 벡터와 집단 사이 Spray and Wait(113~114, 234), 집단 구성 제어 메시지 둘(215~230). Raffelsberger 혼합 방식: Pervasive Networks for Emergency Management 워크숍 2013(96), 라우팅 표 항목이 없을 때 저장(180~183), MaxLinkTimeout 동안 링크가 갱신되지 않으면 저장(193~196), 추가 제어 부담 없음(211~214). CoMANDR: 유효 항목이 없으면 버퍼와 유틸리티 전달(142~143). RAPID: 전송 기회 바이트 안에서 한계 효용 순 복제(83, 94, 305), 출발지는 확인 전 자기 패킷을 지우지 않음(372~373), 메타데이터가 전송 기회 일부를 씀(710). Scuttlebutt: 메시지당 mtu 튜플(163), 참가자별 최대 갱신률(591~592), AIMD와 넘침에 따른 조정(623, 636~641). Lakkakorpi 등, STAR, R3는 `thesis/raw`에 원문이 없고(검색 결과 없음 또는 무관한 파일) 개관의 2차 서술(141~149, 190, 228)뿐이며, md:74~75와 JSON `not_claimed`, `unverified_no_local_text`가 이들을 신규성 근거에서 뺐다. 신규성 2 문장은 "확인한 열 편에서 찾지 못했다"와 "열 편 밖은 범위가 아니다"로 한정해 범위를 넘지 않는다. |
| 10 | 시험 | 맞음(NOTE-4, NOTE-5) | `test_g4_decide.py`:117, :126~157, :165~211, :214~253, `test_benchmark_s4.py`(위 6항 행), `test_dc_memory_fix.py`:26~97, `test_nbtools_studies.py`(0d7b45b 차이), 4절 명령 4 | 수작업 기대값을 다시 계산했다: ME_L = (200 + 100) / (400 + 500) = 0.333, 하나 더하기 L 200/400 = 0.5, 하나 빼기 L 100/500 = 0.2, ME_B = (500 + 100) / (400 + 200) = 1.0, 하나 더하기 B 500/400 = 1.25, 하나 빼기 B 100/200 = 0.5, 상호작용 0.2/0.5 = 0.4, 재합산 시험 (2 x 600) / (2 x 2,100) = 0.2857, (c) 1,200/1,000 = 1.20 통과와 1,201/1,000 실패, (b-B) 900/900 = 1.00이면 97.5% 분위수 < 1.00 불충족, (d-cens) 30개 중 2개 = 0.067 > 0.05. 기대값은 구현에서 복사한 값이 아니라 손 계산이고, 빈 단언이나 무조건 건너뛰기는 찾지 못했다(`test_nbtools_studies`의 건너뛰기는 JSON이 없을 때만). |
| 11 | 범위 | 맞음 | 4절 명령 1의 `git diff --stat`, 3절 12항의 세 파일 차이 | `sim2d_gen3/rah_modules.py`, `share.py`, `env.py`, `scripts/gen3/simulate_gen38.py`, `eval_suite.py`, `run_benchmark.py`는 차이 목록에 없다. `share_baselines/`는 `common.py`(1줄)와 `delta_crdt.py`만 바뀌었다. 세 파일의 차이는 `enqueue`의 키워드와 설명, 해제 두 줄(transport.py:718~744), `_send_map`의 인자 하나(common.py:270), `_pack`, `_interval_cells`와 호출 세 곳(delta_crdt.py:42~56, 140, 187, 218)뿐으로 12절 10항 정의를 넘지 않는다. |
| 12 | DC 메모리 수정의 결과 불변 | 맞음(MINOR-4, NOTE-4) | 아래 (가)~(라) | (가) 부호화(:740~742) 뒤에만 비우고 조건은 `release_payload and kind == MAP_DELTA and not self._dds`(:743~744)다. 크기 장부는 부호화 길이(:758), 미결 장부는 [비운 사본, 부호화 바이트, 시도](:760), 송신은 부호화 프레임(:770~799), TCP는 부호화 길이(:1086~1090, :1109)를 쓴다. 도착은 재조립 바이트를 해독해 해독본을 전달하고(:966~1004) ACK 생성은 주소 필드만 읽는다. DDS 이력 재생(:1255~1262)은 조건으로 제외된다. 지표 갈고리 `m7_degradation.py`:325는 `_pending`의 키만 읽고, `env.py`:553~594와 정책 콜백의 `payload` 읽기는 모두 해독본이다. 호출자의 원래 메시지(common.py:271의 `stats.sent`)는 바뀌지 않는다. (나) `_interval_cells`는 `np.lexsort((x, y))`의 안정 정렬로 같은 (y, x)에서 먼저 나온 값을 남기고 (y, x) 오름차순으로 내므로 `canonical_cells`(common.py:154~161)와 같다. 빈 목록, 빈 항목 하나, 항목 하나 안의 중복, 항목 사이 충돌, 목록 입력을 직접 대조했고 무작위 3,000건도 불일치 0이다(4절 명령 8). 장부 길이(`len`)를 쓰는 수거 집계와 저장량도 행 수가 같아 바뀌지 않는다. (다) 시험은 같은 시드의 별개 전송 객체 둘을 해제 여부만 달리해 돌리고(:50~51) 전달 목록(비어 있지 않음), `metrics()`, `_sizes`, 호출자 원본을 비교하며 세 규약 x 압축과 JSON 부호화를 덮는다(:47~48). 해제가 실제로 일어남(:59~70)과 DDS 무시(:73~79)를 따로 확인하고 구간 합집합 200건(빈 항목과 0~5개 항목 포함, :82~89)을 대조한다. (라) 문서가 주장하는 범위(보내는 바이트, 전달, 장부 값과 순서)는 코드와 단위 시험이 덮는 범위 안이고, 에피소드 단위 재대조(결정 문서 1.1절 나, 다)는 아직 기록되지 않았다(MINOR-4). 세 파일이 `ARM_SOURCE_FILES`(`share_baselines/arm.py`:34~39)에 있어 `arm_id`가 바뀌고 2단계 동결 때 기록한다는 처리는 md:506, JSON `execution.dc_memory_fix.arm_id`(:1339), `generations/revisions/Gen.3.8.md` 추가 변경 절이 같게 적었다. |

## 4. 직접 실행한 명령과 출력

모든 명령은 저장소 루트 `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`에서 읽기 전용으로 실행했다. 파이썬은 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe`, 환경 변수 `PYTHONIOENCODING=utf-8`이다.

명령 1. 커밋 목록과 차이 규모.

```
git log --oneline 82d641a..e1fe874
e1fe874 docs(governance): Record the v1.1 scope and DC memory fix in Gen.3.8
87992d3 fix(gen38): Release DC map payloads after encoding to cap memory
0d7b45b docs(gen38): Amend S4 prereg to v1.1 with an L x B factorial
0917f48 feat(notebooks): Show the S4 mockup results in 05
c116316 docs(s4): Record the Gen.3.8 stage-0 pilot and the G decision request

git diff --stat 82d641a e1fe874
 docs/research/proposal/20261207_gen38_prereg.json  | 286
 docs/research/proposal/20261207_gen38_prereg.md    | 116
 .../proposal/20261208_gen38_stage0_pilot.md        | 132
 generations/revisions/Gen.3.8.md                   |  15
 notebooks/04_benchmark.ipynb                       |  30
 notebooks/05_mockup.ipynb                          | 178
 scripts/gen3/analysis/g4_decide.py                 |  52
 scripts/gen3/benchmark_s4_queue.py                 | 107
 scripts/gen3/benchmark_s4_tune.py                  |  24
 scripts/gen3/cells_benchmark.py                    |  30
 scripts/gen3/cells_mockup.py                       | 134
 scripts/gen3/gen38_pilot.py                        |  33
 sim2d_gen3/nbtools/studies.py                      | 261
 sim2d_gen3/share_baselines/common.py               |   2
 sim2d_gen3/share_baselines/delta_crdt.py           |  23
 sim2d_gen3/transport.py                            |  10
 tests/gen3/test_benchmark_s4.py                    | 429
 tests/gen3/test_dc_memory_fix.py                   |  97
 tests/gen3/test_g4_decide.py                       | 151
 tests/gen3/test_gen38_stage0_tools.py              |  54
 tests/gen3/test_nbtools_studies.py                 |  72
 tests/gen3/test_simulate_gen38.py                  |  37
 22 files changed, 1899 insertions(+), 374 deletions(-)
```

명령 2. 감사 경로의 작업 트리 상태와 기준 커밋 존재.

```
git status --short -- tests/gen3 scripts/gen3 sim2d_gen3 docs/research/proposal
(출력 없음)
git rev-parse --abbrev-ref HEAD; git rev-parse --short HEAD
2d-simul-project
e1fe874
git cat-file -t 95974ce; git log --oneline -1 95974ce
commit
95974ce feat(gen3): Add the S4 stage-0, queue and verdict tools
```

명령 3. 목업이 결정 요청 시점에 있었는지와 (가) 안의 원래 문구.

```
git log -3 --format='%h %ad %s' --date=iso 0d7b45b
0d7b45b 2026-12-12 05:14:44 +0900 docs(gen38): Amend S4 prereg to v1.1 with an L x B factorial
0917f48 2026-12-12 03:59:39 +0900 feat(notebooks): Show the S4 mockup results in 05
c116316 2026-12-08 09:48:24 +0900 docs(s4): Record the Gen.3.8 stage-0 pilot and the G decision request
git show c116316:docs/research/proposal/20261208_gen38_stage0_pilot.md | Select-String ...
c116316 66: ### 2.5 목업 재생 (10.1절, 시연용, 판정 아님)
c116316 78: | H-LB(G 없음) | 61 | 68 | 56 | 56 |
c116316 103: | (가) G를 빼고 L, B의 2² 요인으로 줄인다(권고) | ... (a)의 sub-GHz 칸과 하나 빼기 비의 대상 팔 변경 ...
git show 82d641a:docs/research/proposal/20261207_gen38_prereg.md | Select-String 'Q1\.'
v1.0 58: - **Q1.** 세 모듈은 각자 목표 조건에서 RAH를 빠르게 하거나(L: 30% 손실, G: sub-GHz) 바이트를 줄이는가(B: 30% 손실의 R 모드, 사무실 5 GHz)?
```

명령 4. 허용된 시험.

```
C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe -m pytest tests/gen3/test_g4_decide.py tests/gen3/test_benchmark_s4.py tests/gen3/test_gen38_stage0_tools.py tests/gen3/test_nbtools_studies.py tests/gen3/test_simulate_gen38.py tests/gen3/test_dc_memory_fix.py -q -p no:cacheprovider
129 passed, 26 warnings in 161.92s (0:02:41)
```

경고 26개는 그림 글꼴의 한글 글리프 누락 경고다. 여섯 파일에 `bitexact` 시험은 없다(Grep 결과 없음).

명령 5. 사양 JSON(e1fe874) 산술과 키 확인(읽기 전용 파이썬, `git show`로 읽음).

```
g4.cell_count {'a': 1, 'b_L': 4, 'b_B': 2, 'c': 14, 'd': 21, 'd_cens': 14, 'e': 13, 'total': 69}
fail_codes ['FAIL-FREEZE', 'FAIL-REGRESS', 'FAIL-INFEAS', 'FAIL-FUTILE', 'FAIL-KEYS', 'FAIL-DATA', 'FAIL-VALUE', 'FAIL-GAIN', 'FAIL-MOD-L', 'FAIL-MOD-B', 'FAIL-BYTES', 'FAIL-REG', 'FAIL-CENS', 'FAIL-MISFIRE']
a [['loss30', 'pooled']] | b_L loss30 ['ME_L pooled', 'ME_L R1', 'ME_L R1+AB', 'R(H38:H-B) pooled'] | b_B [['loss30', 'pooled'], ['wifi5_office', 'pooled']]
e {'ME_L': 6, 'ME_B': 7} count 13
H38 order [['loss_phi_hi', [0.15, 0.25]], ['budget_beta', [1.15, 1.05]]], 후보 4개, first {'loss_phi_hi': 0.15, 'budget_beta': 1.15}, futility "condition loss30 only ..."
total_settings 79 total_episodes 6636 6636
scale: tuning 6636 / 11.5 h, evaluation_required 29400 / 38.9 h, auxiliary 2940 / 3.2 h, regression 0.4, pilot 0.1, total_h 54
arms any reach key []
decisions 7
factorial: H38 ('proposal (judged); L + B', on, off, on), H37 (off, off, off), H-L (on, off, off), H-B (off, off, on)
```

명령 6. 실행 한도와 DC 수정의 JSON 기록.

```
execution keys ['heavy_units', 'max_heavy_default', 'rule', 'dc_memory_fix']
heavy_units [{'arm': 'DC', 'condition': 'rate1e4', ...}], max_heavy_default 4
scale.note: "... so the arithmetic can be exceeded; the runner runs such shards one at a time (execution.heavy_units)"
dc_memory_fix.result_invariance: "... stage-0 regression bundle baselines_r4 (24 episodes) re-compared against the reference code"
dc_memory_fix.arm_id: "the files are in ARM_SOURCE_FILES, so every arm_id changes; arm source hashes are recorded at the phase-2 freeze"
```

명령 7. 바꾸지 않은 목업 생성기를 현행 JSON으로 읽기(시뮬레이션 없음).

```
python -c "import sys; sys.path.insert(0,'scripts/gen3'); import simulate_gen38 as s; sp=s.load_spec(); ..."
first {'loss_phi_hi': 0.15, 'budget_beta': 1.15}
H38 {'stall_floor_s': 10.0, 'stall_kappa': 2.0, 'window': 3, 'mod_loss': 'on', 'loss_phi_hi': 0.15, 'mod_budget': 'on', 'budget_beta': 1.15}
H-LB in spec False
H-G -> KeyError 'H-G'
```

명령 8. 구간 합집합과 기존 규칙의 직접 대조.

```
python -c "... _interval_cells(parts) vs canonical_cells(concat) ..."
empty_list [] [] True
one_empty [] [] True
one_part_dup [[0, 0, 1], [2, 1, 1], [3, 1, 2]] [[0, 0, 1], [2, 1, 1], [3, 1, 2]] True
two_parts_conflict [[4, 5, 0], [5, 5, 1]] [[4, 5, 0], [5, 5, 1]] True
lists_not_arrays [[0, 2, 0], [1, 2, 1]] [[0, 2, 0], [1, 2, 1]] True
random mismatches 0 of 3000
```

명령 9. 노트북 읽기 함수 직접 호출(쓰기 없음).

```
python -c "from sim2d_gen3.nbtools import studies as st; ..."
[{'항목': '선행 연구 경계', '값': '로컬 원문 확인(2026-12-08; hybrid MANET-DTN and replication/flow-control families 2026-12-12), 사전등록 2절. 원문 없어 미확인: Lakkakorpi et al., STAR, R3'}]
[('H38', 'on', 'on', '제안(판정 대상), L과 B'), ('H37', 'off', 'off', 'Gen.3.7 기준(S3의 H와 같은 동작)'), ('H-L', 'on', 'off', '하나 더하기(L), B를 뺀 H38'), ('H-B', 'off', 'on', '하나 더하기(B), L을 뺀 H38')]
[('(a) 개정 이득', 1, 'FAIL-GAIN'), ('(b-L) L 기여', 4, 'FAIL-MOD-L'), ('(b-B) B 기여', 2, 'FAIL-MOD-B'), ('(c) 바이트', 14, 'FAIL-BYTES'), ('(d) 무회귀', 21, 'FAIL-REG'), ('(d-cens) 검열', 14, 'FAIL-CENS'), ('(e) 오작동 없음', 13, 'FAIL-MISFIRE')]
```

명령 10. 조정·평가 결과 흔적과 문헌 원문 파일.

```
git show e1fe874:<md, 결정 문서, JSON> | Select-String 's4_tune|s4_eval_|tune_a|tune_b|outputs/gen3|maslam_out'
  md: S3 G3 보고(outputs/gen3/s3_eval_20261204), 실행기 이름, 시드 규칙, 12절 9항의 tune_a, tune_b(절차 문구)만 나온다
  결정 문서: WSL gen38_regress_20261208, gen38_pilot_20261208, s4_mockup_20261208 경로와 :131의 다음 순서 문구만 나온다
Get-ChildItem outputs\gen3 -Directory (s4*, *gen38*)
  s4_mockup_20261208  2026-12-12 03:49:08
Get-ChildItem C:\AIMLAB\thesis\raw -Filter *<핵심어>*
  HYMAD Hybrid DTN-MANET Routing for Dense and Highly Dynamic Wireless Networks.md
  Combined Mobile Ad-Hoc and DelayDisruption-Tolerant Routing.md
  A hybrid MANET-DTN routing scheme for emergency response scenarios.md
  Overview of Hybrid MANET-DTN Networking and its Potential for Emergency Response Operations.md
  Spray and wait.md
  Efficient Routing in Intermittently Connected Mobile Networks The Multiple-Copy Case.md
  Replication Routing in DTNs A Resource Allocation Approach.md
  Efficient reconciliation and flow control for anti-entropy protocols.md
  Epidemic Routing for Partially Connected Ad Hoc Networks.md
  RFC 4838 Delay-Tolerant Networking Architecture.md
  Lakkakorpi: 없음, R3, Robust Replication: 없음, STAR: 무관한 파일 4개(STAR-RIS, S-Star, QSTAR, SGDR)
```

명령 11. 문헌 원문 행 대조(Grep, Select-String).

```
HYMAD  113~114 "with a self-stabilizing group service ... and the multi-copy Spray-and-Wait protocol as the DTN routing scheme"
HYMAD  215~230 "two control messages: 1. An "enhanced distance vector" ... 2. A list of the messages held by members of its group"
HYMAD  298~299 "A group will accept new members as long as its diameter is less than a predefined network-wide maximum diameter parameter (Dmax)"
Hybrid scheme 96 "Third International Workshop on Pervasive Networks for Emergency Management 2013, San Diego"
Hybrid scheme 180~183 "a data packet is dropped if the routing table does not contain an entry ... packets need to be buffered until a route is available"
Hybrid scheme 193~196 "defines a MaxLinkTimeout parameter and stores packets if the link was not active ... in the last MaxLinkTimeout seconds"
Hybrid scheme 211~214 "rely on information that is already provided by the routing protocol, since no additional control overhead needs to be introduced"
CoMANDR 142~143 "packet buffering and utility-based forwarding. If the routing table contains no valid entry for a packet's destination"
RAPID  372~373 "a source never deletes its own packet unless it receives an acknowledgment for the packet"
RAPID  710 "seminating metadata using a fraction of the transfer opportunity"
Scuttlebutt 163 "most mtu (Maximum Transmission Unit) tuples"
Scuttlebutt 591~592 "a desired update rate ρp, but will not submit updates faster than a maximum update rate, τp"
Scuttlebutt 623, 636~641 "Additive Increase Multiplicative Decrease" ... "larger than mtu, then ... smaller than mtu, then τ'p = min(τp + β, mtu)"
Overview 141~149 "Lakkakorpi et al. [LPO10] ... choose between a reactive MANET ... and a DTN ... could also select DTN routing in the presence of an end-to-end path"
Overview 190 "The Storage Aware Routing (STAR) protocol [JGR11]", 228 "The Robust Replication Routing (R3) protocol [TVB11]"
```

명령 12. 팔 소스 목록과 DC 수정 세 파일의 차이.

```
Grep "ARM_SOURCE_FILES\s*=" → sim2d_gen3/share_baselines/arm.py:34~39
  ("sim2d_gen3/share.py", ..., "sim2d_gen3/share_baselines/common.py", "sim2d_gen3/share_baselines/delta_crdt.py", ..., "sim2d_gen3/transport.py", "sim2d_gen3/env.py", "sim2d_gen3/rah_modules.py")
git diff 82d641a e1fe874 -- sim2d_gen3/transport.py sim2d_gen3/share_baselines/common.py sim2d_gen3/share_baselines/delta_crdt.py
  transport.py: enqueue 서명에 release_payload 추가, 설명 4줄, "if release_payload and message.kind == MessageKind.MAP_DELTA and not self._dds: message = replace(message, payload=())"
  common.py: transport.enqueue(message, direct=direct, meta=meta, release_payload=True)
  delta_crdt.py: _pack, _interval_cells 추가, 장부 저장 두 곳(_pack), 확인 전 구간 한 곳(_interval_cells)
Grep "\.payload" (transport.py) → 83, 93, 343~344(부호화), 950(ACK 생성), 980, 1171(해독본), 1255~1256(DDS 이력)
```
