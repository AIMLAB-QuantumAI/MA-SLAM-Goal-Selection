판정: PASS
감사 모델: claude-opus-5-5, 대상 커밋 9517d7a

# Gen.3.8 사전등록 v1.2 독립 감사 보고 (DC 지도 메시지 배열 부호화 경로)

대상: 가지 `2d-simul-project`, 차이 `git diff ae7e043 9517d7a`(커밋 `9c13edf` 코드, `cd9865a` 문서, `9517d7a` 거버넌스). 작업 트리의 감사 대상 경로(`sim2d_gen3`, `sim2d`, `tests`, `docs/research/proposal`, `generations`)는 `git diff 9517d7a --stat`이 비어 있어 커밋 내용과 같다. 시험과 계산은 이 상태에서 돌렸다.

## 1. 판정 요약

v1.2의 배열 부호화 경로는 DC가 실제로 넘기는 입력(정수 (k, 3) 배열, 좌표 0~65535, 값 {-1, 1}, 유효한 머리)에서 목록 경로와 같은 바이트를 낸다. 코드 추론(지그재그, varint 길이와 계속 비트, (0, 0) 시작 차분, 2비트 값의 낮은 비트부터 묶음과 0 채움, 칸 수 필드, 길이만 다른 머리)과 무작위 4,860건 및 경계 입력의 직접 대조에서 불일치가 없었고, `_interval_cells`, `_full_state`, `canonical_cells_array`도 원래 목록 결과와 같았다. 배열을 넘기는 호출자는 DC뿐이고 MARBLE형, MOCHA형, Shi형, 제안 계열, 전송 규약 팔은 목록을 넘겨 원래 줄을 지난다. 문서의 "오류 종류와 문구도 같다"와 `canonical_cells_array`의 "`tolist()`가 `canonical_cells`와 같다"는 DC가 만들 수 없는 입력(머리 오류와 값 오류의 동시 발생, 빈 비정형 배열, 객체 배열, (k, 4) 배열, 2^63 이상의 uint64)에서 틀려 MINOR로 적었다. 회귀 서술(263 + 1칸, 불일치 0, 커밋과 산출물 경로)은 네 문서와 JSON이 서로 맞고, 13절 산술은 다시 계산해 맞았으며 판정 칸, 문턱, 팔, 표본, 조정 격자는 바뀌지 않았다. BLOCKER와 MAJOR가 없으므로 PASS다.

## 2. 지적 표

| 번호 | 등급 | 근거 위치 | 내용 | 고치는 방법 |
|:--|:--|:--|:--|:--|
| MINOR-1 | MINOR | `sim2d_gen3/transport.py:84~96`(배열 경로: 모양과 자료형 검사, 값 검사 :94~95, 머리 :96), `:137~150`(목록 경로: 칸 형 검사, 머리 `encode_message` :145, 값 검사 :149~150), 사전등록 md:511 (가), JSON `execution.dc_encoding_array_path.change`, `transport.py:81~82` 설명, 4절 명령 4 출력 | 정수 2차원 (k, 3) 배열과 유효한 머리에서는 예외 종류와 문구가 같다. 그 밖에서는 같은 칸의 목록(`cells.tolist()`)과 다르다. (가) 머리 오류와 값 오류가 함께 있으면 배열 경로는 `compact cell value`, 목록 경로는 `created_tick must be finite and nonnegative` 또는 `invalid fragment information`을 낸다(검사 순서가 다르다). (나) 빈 (0, 4), (0, 2), (0,) 배열, 빈 실수 (0, 3) 배열, 정수 객체 배열은 배열 경로만 예외를 내고 목록 경로는 정상 봉투를 만든다. (다) 0차원 배열은 문구가 다르다. DC는 `_send_map`이 늘 int64 (k, 3) 배열을 넘기고(common.py:168~176, 285) 생성 시각이 `float(t_s)`라 이 입력에 닿지 않으므로 결과는 바뀌지 않는다. 문서 서술이 코드가 보장하는 범위보다 넓다 | `_encode_compact_array` 첫머리에서 2차원 정수 (k, 3)이 아닌 배열은 `encode_compact(replace(message, payload=cells.tolist()))`로 넘기고 `head` 계산을 값 검사 앞으로 옮긴다. 또는 서술을 "정수 (k, 3) 배열과 유효한 머리에서 같다"로 좁힌다. 위 경계를 시험에 더한다 |
| MINOR-2 | MINOR | `sim2d_gen3/share_baselines/common.py:165~176`, `transport.py:86~87`, 4절 명령 5 출력 | `canonical_cells_array`는 `reshape(-1, 3)` 때문에 (k, 4) 배열(4k가 3의 배수)과 길이 3k의 1차원 배열을 다른 칸으로 읽고(`canonical_cells`는 예외), 불 배열은 예외를 내며(`canonical_cells`는 1, 0으로 받음), 2^63 이상의 uint64 값은 `astype(np.int64)`에서 음수로 감긴다(직접 실행: [[2^63+5, 1, 1]]이 [[-9223372036854775803, 1, 1]]). 마지막 경우는 `_send_map`을 거치면 전송 계층의 부호 없는 목록 전환(transport.py:86~87)도 지나치지 않는다. 설명의 "`tolist()`가 `canonical_cells`의 결과와 같다"는 이 입력에서 틀리다. DC 입력(int32, int64 (k, 3))에서는 15,000건 무작위 대조 불일치 0이라 결과에는 영향이 없다 | 2차원 (k, 3)이 아니거나 불 배열이거나 부호 없는 값이 int64 범위를 넘으면 `canonical_cells(a.tolist())`로 넘기거나 같은 예외를 낸다. 경계 시험을 더한다 |
| MINOR-3 | MINOR | `tests/gen3/test_compact_array_path.py:81~82`, `:101~104`, `:120~125`, 4절 명령 5 출력 | (가) 머리 검사 시험은 `ValueError`가 나는지만 보고 문구와 검사 순서를 보지 않는다. (나) `force_list`의 원래 경로는 새 `_interval_cells`와 `_full_state`의 `tolist()`다. `_interval_cells`는 v1.1의 반환이 원래 `s[keep].tolist()`라 같지만, `_full_state`는 원래 목록 내포(ae7e043 delta_crdt.py)와 독립 대조가 아니다. 감사자가 ae7e043의 원래 코드를 불러 무작위 믿음 400건을 대조해 불일치 0을 확인했다. (다) 시나리오는 `_sizes`(길이)를 비교하고 부호화 바이트 자체는 비교하지 않는다(바이트는 단위 시험이 덮는다). (라) MINOR-1, 2의 경계와 COM3 표현 1, 2에 배열을 넣는 경우가 없다 | 원래 `_full_state` 내포를 시험에 복사해 기준으로 쓰고, 시나리오에서 `encode_com3` 출력이나 미결 장부의 부호화 바이트를 모아 비교하며, 경계 시험을 더한다 |
| MINOR-4 | MINOR | 결정 문서 `20261208_gen38_stage0_pilot.md:42`, 4절 명령 8 출력 | "`tests/gen3/test_compact_array_path.py` 26개"라 적었으나 이 파일의 시험은 16개다(매개변수 5 + 단독 3 + 시나리오 8). 26개는 `test_dc_memory_fix.py`의 10개를 합친 수다 | "16개(`test_dc_memory_fix.py`와 합쳐 26개)"로 고친다 |
| MINOR-5 | MINOR | 결정 문서:44, 사전등록 md:534, JSON `scale.measured_dc_rate1e4_s`, 4절 명령 10 출력 | 13절 산술의 평균 233초와 "약 18~23배"의 근거인 여섯 칸의 개별 값이 문서에 없다(범위 54~878초와 평균만 있다). 범위와 평균은 모순되지 않지만(나머지 네 칸 평균 116.5초) 평균과 23배는 문서만으로 검증할 수 없다. 짝을 끝값끼리 맞추면 1,109/54 = 20.5, 15,725/878 = 17.9다 | 1.2절과 JSON에 여섯 칸(지도, 정책, 수정 전 초, 수정 뒤 초)을 표로 적는다 |
| MINOR-6 | MINOR | 사전등록 md:1, md:3, md:508~509, md:567, JSON `version`, `execution.heavy_units[0].reason`, `execution.dc_memory_fix.result_invariance`, `git show ae7e043:docs/research/proposal/20261207_gen38_prereg.json` | 제목과 JSON `version`은 v1.2인데 상태 줄의 굵은 표지는 "1단계 동결(v1.1, 2026-12-12)"이다. 16절 v1.2 행은 이 차이에서 바뀐 12절 9항(RSS 근거), 10항(검증과 결과 문장), JSON `execution.heavy_units[0].reason`, `execution.dc_memory_fix.result_invariance`와 `not_included`를 적지 않았다. v1.1 행은 ae7e043에서 이미 "`result_invariance`를 실제 근거로 고침"이라 적었으나 ae7e043의 JSON에는 Windows 141결정과 405 MB 문구가 남아 있었고 실제 수정은 `cd9865a`다 | 상태 표지를 "1단계 동결(v1.1), 개정 v1.2"처럼 고치고, v1.2 행에 위 항목(v1.1 재감사 MINOR-4 반영의 실제 커밋 포함)을 더한다 |
| NOTE-1 | NOTE | `common.py:282~289`, `env.py:209`, `env.py:692~696`, `delta_crdt.py:168` | `_send_map`에서 `env._ensure_transport()`가 칸 정리보다 앞으로 옮겨졌고 이 순서는 목록을 넘기는 MARBLE형과 MOCHA형에도 적용된다. 발행 단계에서는 `_PolicyPhase.__init__`(env.py:209)와 각 정책의 `enqueue`가 먼저 전송 계층을 만들고 `_ensure_transport`는 이미 있으면 그대로 돌려주므로 부작용은 없다. "목록과 튜플은 원래 코드 그대로"는 `encode_compact`에서는 정확하고 `_send_map`에서는 순서 하나가 다르다 | 12절 11항 (나)에 순서 이동과 무영향 근거를 한 문장 더한다 |
| NOTE-2 | NOTE | `transport.py:31~33`, `:304~305`, `common.py:292`, `delta_crdt.py:69~75` | 모듈 설명은 "페이로드가 셀 목록이 아니면 ValueError"라 적혀 있어 v1.2의 배열 허용과 맞지 않는다. COM3 표현 1, 2(`_encode_box_area`)는 여전히 배열을 거부하지만 DC는 표현 인자를 넘기지 않고(표현 0) 옵션 스키마에 `representation`이 없어 닿지 않는다 | 모듈 설명을 고치고 표현 1, 2의 배열 미지원을 적는다 |
| NOTE-3 | NOTE | `sim2d_gen3/experiment/levels.py:212~213`, `env.py:200~201` | 기준선 정책은 `dds_reliable_like`와 함께 돌 수 없으므로 `_send_map`의 DDS 목록 변환은 방어 코드다. 변환 결과의 `repr`은 원래 목록과 같다(4절 명령 11) | 없음 |
| NOTE-4 | NOTE | 결정 문서:39~40, md:511, md:534, md:567, S3 사전등록 11.1절 표 | (가) 233초는 WSL 동시 8개 측정이고 RS 열은 동시 10개 정의다. (나) 16절 v1.2 행의 "지평에 따라 시간이 약 1.6제곱"은 구간 제한이 없으나 300에서 1200 구간은 약 0.95제곱이다(4,187초에서 15,725초). 결정 문서와 JSON은 100~200 구간으로 한정했다. (다) md:511의 "약 94%" 뒤에 나열한 세 항목의 합은 90.9%이고 94%는 결정 문서의 `tolist` 71초까지 더한 값(93.6%)이다. (라) 지평별 시간은 "일정 판단용이며 판정 근거가 아니다"(결정 문서:39)라 적었으나 프로파일에는 그런 표시가 없다(판정 근거로 쓰인 곳도 없다) | 문구를 맞춘다 |
| NOTE-5 | NOTE | 사전등록 md:304, md:306 | v1.2 문단의 "위 나의 기준 기록"은 결정 문서 1.1절 나를 가리키지만 사전등록 6.1절의 v1.1 문단에는 "나" 표지가 없다 | "결정 문서 1.1절 나의 기준 기록"으로 적는다 |
| NOTE-6 | NOTE | 결정 문서:27, :34, :43 | 메모리 수정 전 기록이 없는 한 칸(DC b110000 `off`)은 수정 자체의 에피소드 단위 결과 불변을 확인할 수 없고 단위 시험과 다의 23칸(DC 10 kbit/s 5칸 포함)에 기댄다. v1.1에서 이미 받아들인 한계이며 v1.2로 넓어지지 않았다 | 없음 |

## 3. 항목별 확인 결과

| 항목 | 확인 결과 | 근거 위치 | 내용 |
|:--|:--|:--|:--|
| 1. 바이트 일치 | 맞음 | `transport.py:97~120`과 `:146~161`, `:49~55`(`_varint`), `sim2d/comm.py:342`, `:346~358`, 4절 명령 3, 6 | 지그재그는 int64 차분에서 `np.where(d >= 0, 2d, -2d-1)` 뒤 uint64로 바꾸며 목록 경로의 식과 같다. 좌표 절댓값이 2^60 이하일 때만 배열 경로를 지나므로 차분은 2^61 이하, 지그재그 값은 2^62 이하라 넘침이 없다(2^60 초과와 2^60 초과 uint64는 :86~91에서 목록 경로로 넘긴다. 감시 함수로 작은 좌표에서는 목록 경로 호출 0회, 2^60+1에서 1회를 확인했다). varint 길이 `nb`는 0이면 1, 아니면 7비트 묶음 수로 `_varint`와 같고 마지막 묶음을 뺀 모든 묶음에 계속 비트 128을 둔다(:107). 행 우선 불 색인(:108)이 (dx0, dy0, dx1, dy1, ...) 순서를 지켜 목록 경로의 x, y 차분 순서(:151)와 같다. 차분 시작값은 `prepend` 0(:98)으로 (0, 0)이다. 2비트 값은 칸 i를 바이트 i//4의 비트 2(i%4)에 두어(:114) `values[i//4] |= (v+1) << (2*(i%4))`(:156)와 같고 끝은 0으로 채운다(:110~112, 길이 (n+3)//4). 칸 수 필드는 `!I`로 같다(:117, :158). 머리 12필드 중 칸에 따라 바뀌는 것은 마지막 길이 필드 하나이고(직접 확인: 다른 필드 번호 [11]) 두 경로 모두 이를 본문 길이로 바꾼다(:119, :160). 무작위 4,860건(int8~int64, uint8~uint64, 칸 0~1001개, 4의 배수 아닌 칸 수, 같은 칸 반복, 음수, Fortran 순서, 연속 아닌 보기)과 경계(±2^60, ±(2^60+1), int64 최대와 최소, uint64 최대, 2^63 uint64, 큰 값)에서 바이트나 예외가 모두 같았다 |
| 2. 오류 동치 | 틀림(범위 밖 입력, MINOR-1) | `transport.py:84~96`, `:137~150`, 4절 명령 4 | 값 밖, 실수, 불, 복소수, (k, 2), (k, 4), (k, 3, 1), 1차원 한 칸에서는 예외 종류와 문구가 같다. 머리 검사는 배열 경로에서도 일어나지만(:96) 값 검사(:94~95) 뒤라 두 오류가 함께 있으면 문구가 다르다. 빈 비정형 배열, 빈 실수 배열, 객체 배열, 0차원 배열에서 한쪽만 예외를 내거나 문구가 다르다. v1.1까지 배열은 `compact MAP_DELTA payload must be a list...` 예외였다. 이 문구나 배열 거부에 기대는 호출자와 시험은 없고(`git grep` 결과 transport.py:138 정의뿐), 배열을 넘기는 호출자는 DC뿐이라 기존 호출자에 영향이 없다 |
| 3. 호출자 범위 | 맞음 | `git grep`(4절 명령 12), `marble.py:236~243, 309, 336~339, 465, 501~508`, `mocha.py:290~299, 319~325, 358, 460~473`, `shi.py:184~185, 203, 239~245, 315~326`, `share.py:184, 249, 475, 1130, 1157~1159, 1187, 1349, 1448~1458, 1544`, `nbtools/design.py:434~435, 510~511`, `scripts/gen3/benchmark_s1_judge.py:77~79`, `scripts/gen3/tune_select.py:133~135` | `encode_compact`, `encode_com3`, `_send_map`의 호출자 가운데 배열을 넘기는 것은 `delta_crdt.py:226`뿐이다. MARBLE형은 `canonical_cells` 목록과 해독 목록을 보관해 넘기고, MOCHA형은 목록 조각과 해독 목록을 넘기며(표현 2는 `canonical_cells` 목록으로 `enqueue` 직접 호출), Shi형은 `_as_array` 뒤 `.tolist()`로 바꿔 `enqueue`와 `encode_com3`에 넘긴다(`compact_com3_size`는 부호화하지 않는다). 제안 계열과 전송 규약 팔(`share.py`)은 파이썬 목록만 만든다. 표현 1, 2(`_encode_box_area`)는 목록만 받고 배열 호출자가 없다. 다른 팔은 `encode_compact`에서 `isinstance` 검사 한 줄(:134) 뒤 원래 줄을 그대로 지나고, `_send_map`에서는 NOTE-1의 순서 하나만 다르다 |
| 4. `canonical_cells_array`와 `_send_map` | 맞음(도달 입력), 경계는 MINOR-2 | `common.py:154~176`, `:275~294`, `transport.py:636, 795~796, 818~819, 1307~1308`, `share.py:95~101`, `sim2d/comm.py:409~410`, `env.py:186~190, 235~247, 584`, `tests/gen3/baseline_fake.py:62~64`, 4절 명령 5, 11 | `np.lexsort((x, y))`는 마지막 키가 주 키라 (y, x) 오름차순이고, numpy 설명 첫 줄이 "Perform an indirect stable sort"라 같은 (x, y)에서 먼저 나온 행이 남는다(`canonical_cells`의 첫 항목 규칙과 같다). int8~int64와 int64 범위 안의 부호 없는 값은 int64 변환에서 값이 바뀌지 않는다. 무작위 15,000건과 int64 극값에서 `canonical_cells`와 같았다. `_ensure_transport` 이동은 부작용이 없다(NOTE-1). DDS에서는 `payload.tolist()`가 파이썬 정수 목록이라 이력 재생의 `repr(payload)` 키가 원래 목록과 같다(500건 불일치 0). 송신 쪽 원래 메시지의 배열 payload는 `stats.sent`(키와 주소만 읽음), `_key`(payload 없음), 환경의 발행 감싸기(종류, 주소, 메타만 읽음)가 읽지 않고, 전송 계층 사본은 비워지거나(DDS 외) 목록이며, 수신 쪽은 받은 바이트의 해독본을 쓴다(transport.py:1023~1027, 1056). 시험 보조 기록은 배열을 목록으로 바꿔 비교한다(test_compact_array_path.py:121) |
| 5. δ-CRDT | 맞음 | `delta_crdt.py:47~57`, `:131~144`, `:147~152`, `:215~226`, 4절 명령 5 | `_interval_cells`는 v1.1 반환(`s[keep].tolist()`)과 2,000건 무작위 대조 불일치 0이고, 빈 경우는 (0, 3) int32 배열로 칸 0개 봉투가 목록 `[]`와 같은 바이트다(명령 3의 n=0). `_full_state`는 ae7e043의 목록 내포와 무작위 int8 믿음 400건에서 값과 순서가 같고(`np.nonzero` 행 우선 = (y, x) 오름차순) 자료형은 int64, 모두 미지이면 (0, 3)이다. `enqueue` 안의 사용처는 `len(cells)`(:219, 행 수가 목록 길이와 같음), `_send_map`(:226)뿐이다. `on_delivered`(:131~144)는 이 차이에서 바뀌지 않았고 해독된 목록 payload를 `_pack`으로 보관한다 |
| 6. 시험 | 맞음(보강 권고 MINOR-3, MINOR-4) | `tests/gen3/test_compact_array_path.py:31~145`, `tests/gen3/test_dc_memory_fix.py:93~101`, 4절 명령 7, 8 | 바이트 시험은 배열과 `arr.tolist()`의 서로 다른 두 경로를 비교하고(:39~41, :44) 복호도 본다. 자료형과 목록 전환 경계(:49~63), 오류 문구(:72~80)를 본다. 시나리오는 monkeypatch가 모듈 전역 `_interval_cells`와 클래스 메서드 `_full_state`를 바꿔 실제로 목록을 넘기게 하고(:101~104), 원래 경로의 배열 수 0(:137), 새 경로의 배열 사용(:141, DDS는 0), 전체 상태 발행과 구간 발행이 모두 일어남(:142)을 단언한 뒤 보낸 메시지, 크기, 지표, 계수, 저장 정점, 믿음을 비교한다(:143~145). 전송 규약은 e2e, TCP, 홉 ARQ, DDS 넷이며 S4 기준선의 전송 후보(T1 e2e, TCP08)를 덮는다. 빈 단언이나 같은 경로 이중 비교는 없다. `test_dc_memory_fix.py`의 수정은 독립 기준(`canonical_cells` 연결)과의 비교를 유지한다. 허용 범위 시험 86개가 통과했다 |
| 7. 회귀와 측정의 서술 | 맞음(MINOR-5, NOTE-4, NOTE-5) | 결정 문서:12, :25~35, :39~45, 사전등록 md:302, :306, :509, :511, JSON `stage0.regression.result`, `amendment.v1.2.evidence`, `generations/revisions/Gen.3.8.md:55~60` | 네 곳 모두 264칸 = 263칸(수정 전 기준 기록과 대조) + 1칸(나의 기준 기록, 10항 수정을 적용한 `d9c37f2`와 대조), 불일치 0, 커밋 `d9c37f2`, `87992d3`, `9c13edf`, 산출물 `~/maslam_out/gen38_regress_speed_20261212/logs/compare.log`와 `cell/logs/compare.log`를 같게 적었다. md:306의 "수정 전 기준 기록(221칸)"은 기준 코드 222칸(md:302)에서 기록이 없는 한 칸을 뺀 값이고, 비교 263칸은 H37 `off`와 `shadow`가 같은 기준 42칸을 쓰기 때문이라 모순이 없다. 라는 최종 코드(`9c13edf`)를 Gen.3.8 변경 전 `d9c37f2` 기록과 직접 대조하므로 Gen.3.8 변경, 메모리 수정, 배열 경로를 한꺼번에 덮어 6.1절 목적에 맞다. 나머지 한 칸은 두 쪽에 같은 메모리 수정을 둔 대조라 Gen.3.8 변경과 배열 경로의 무변화를 보인다. 세 코드 파일은 `d9c37f2` 이후 `87992d3`와 `9c13edf`에서만 바뀌었으므로(명령 2) 나의 기준 사본(세 파일을 `87992d3`와 같은 SHA-256으로 맞춤)은 정확히 "기준 코드 + 메모리 수정"이다. 지평별 시간은 "일정 판단용이며 판정 근거가 아니다"(결정 문서:39)라 적었다. 회귀 산출물은 WSL에만 있어 재실행하지 않았고 수치는 문서 기록을 근거로 했다 |
| 8. 13절 산술 | 맞음(평균의 개별 값은 불충분, MINOR-5) | 사전등록 md:534, JSON `scale.measured_dc_rate1e4_s`, `tuning.literature.settings.DC`, `tuning.seeds`, `tuning.maps`, S3 사전등록 11.1절 rate1e4 행, 4절 명령 10 | 492 x (233 - 35) = 97,416초 = 27.06 프로세스 시간, 10으로 나누면 2.71시간, 54 + 2.7 = 56.7 ≈ 57시간, 상한 4에서 492 x 233 / 4 = 28,659초 = 7.96 ≈ 8시간으로 모두 맞다. 192 = DC 16설정 x (지도 6 x 시드 2 x R1)이고 평가 300과 합쳐 492다. RS 가정 35초는 S3 표와 같다. 측정 범위의 한계(회귀 지도 세 장, 16대)를 md:534와 JSON `scale.note`에 적었다. 평균 233초는 결정 문서:44의 범위 54~878초와 모순되지 않으나 여섯 칸 개별 값이 없어 확인하지 못했다(미확인) |
| 9. 개정의 정당성과 범위 | 맞음 | JSON 키 경로 대조(4절 명령 9), `phase`, `phase2_freeze`, `sim2d_gen3/share_baselines/arm.py:34~39, 48~61`, md:3, md:567 | ae7e043 대비 바뀐 JSON 키는 `version`, `amendment.v1.2`(추가), `stage0.regression.result`(추가), `scale.note`, `scale.measured_dc_rate1e4_s`(추가), `execution.heavy_units`, `execution.dc_memory_fix.result_invariance`, `execution.dc_memory_fix.not_included`, `execution.dc_encoding_array_path`(추가)뿐이고 판정 칸, 문턱, 팔, 표본, 조정 격자(`g4`, `g3r`, `g2r`, `arms`, `conditions`, `tuning`, `evaluation`, `statistics`)는 그대로다. `phase`는 1이고 `phase2_freeze`의 일곱 값은 모두 null이다(`selected`, `plans` 포함). 세 파일은 `ARM_SOURCE_FILES`에 있고 `arm_source_sha256`이 이 목록의 파일 해시를 묶으므로 `arm_id`가 바뀌며 2단계 동결의 `phase2_freeze.arm_source_sha256`에 기록된다는 서술이 코드와 맞다. 조정과 평가 결과 이전이라는 점은 동결 기록이 비어 있고 저장소에 S4 조정 산출물이 없다는 데까지 확인했고, WSL 쪽 상태는 미확인이다. 결과 불변 가속이라 개정 사유가 정당하다 |
| 10. 범위 | 맞음(NOTE-1) | `git diff ae7e043 9517d7a --stat`(4절 명령 1), 커밋별 `git show --stat` | 바뀐 파일은 코드 세 개(`transport.py`, `common.py`, `delta_crdt.py`), 시험 두 개(`test_compact_array_path.py`, `test_dc_memory_fix.py`), 문서 네 개(사전등록 md와 JSON, 결정 문서, `Gen.3.8.md`)뿐이다. `9c13edf`가 코드와 시험만, `cd9865a`가 문서 세 개, `9517d7a`가 `Gen.3.8.md`만 바꿔 회귀에 쓴 `9c13edf`와 대상 커밋의 코드가 같다. 코드 차이는 `_ARRAY_COORD_LIMIT`, `_encode_compact_array`, `encode_compact`의 배열 분기, `canonical_cells_array`, `_send_map`의 배열 분기와 `_ensure_transport` 순서, `_interval_cells`와 `_full_state`의 배열 반환, 설명 문자열이며 12절 11항 정의를 넘는 동작 변경은 없다 |

## 4. 직접 실행한 명령과 출력

PowerShell에서 저장소 루트를 작업 디렉터리로 두고 실행했다. 파이썬은 `C:\Users\kylhs\miniconda3\envs\env_2dsimul\python.exe`(numpy 2.4.6, Python 3.11.16), 환경 변수 `PYTHONIOENCODING=utf-8`, 계산 스크립트는 표준 입력으로 넘기고 파일로 남기지 않았다.

명령 1. 범위와 커밋

```
git log --oneline ae7e043..9517d7a
9517d7a docs(governance): Record the v1.2 DC array encoding path in Gen.3.8
cd9865a docs(gen38): Record the passed regression and amend the prereg to v1.2
9c13edf perf(gen38): Encode DC map cells through a byte-identical array path

git diff ae7e043 9517d7a --stat
 docs/research/proposal/20261207_gen38_prereg.json  |  60 ++++++++-
 docs/research/proposal/20261207_gen38_prereg.md    |  18 ++-
 .../proposal/20261208_gen38_stage0_pilot.md        |  25 +++-
 generations/revisions/Gen.3.8.md                   |   9 ++
 sim2d_gen3/share_baselines/common.py               |  26 +++-
 sim2d_gen3/share_baselines/delta_crdt.py           |  15 ++-
 sim2d_gen3/transport.py                            |  52 ++++++++
 tests/gen3/test_compact_array_path.py              | 145 +++++++++++++++++++++
 tests/gen3/test_dc_memory_fix.py                   |   7 +-
 9 files changed, 328 insertions(+), 29 deletions(-)

git show --stat 9c13edf / cd9865a / 9517d7a
9c13edf: common.py, delta_crdt.py, transport.py, test_compact_array_path.py, test_dc_memory_fix.py
cd9865a: prereg.json, prereg.md, 20261208_gen38_stage0_pilot.md
9517d7a: generations/revisions/Gen.3.8.md

git rev-parse HEAD
9517d7a4e6fbaaac1351996bb18da9220a9239f4
git diff 9517d7a --stat -- sim2d_gen3 sim2d tests docs/research/proposal generations
(출력 없음)
```

명령 2. 세 코드 파일의 이력

```
git diff --stat d9c37f2 87992d3~1 -- sim2d_gen3/transport.py sim2d_gen3/share_baselines/common.py sim2d_gen3/share_baselines/delta_crdt.py
(출력 없음)
git diff --stat 87992d3 ae7e043 -- (같은 세 파일)
(출력 없음)
git log --oneline d9c37f2..9517d7a -- (같은 세 파일)
9c13edf perf(gen38): Encode DC map cells through a byte-identical array path
87992d3 fix(gen38): Release DC map payloads after encoding to cap memory
```

명령 3. 배열 경로와 목록 경로의 바이트 대조(무작위와 경계). `encode_compact(msg(arr))`와 `encode_compact(msg(arr.tolist()))`의 (결과 바이트 또는 예외 종류와 문구)를 비교했다. 범위 9종(0~2, 0~64, 0~70000, -500~500, ±2^31, ±2^40, -2^60~2^60+1, 2^60-3~2^60+1, -2^60~-2^60+3), 칸 수 18종(0~9, 15, 16, 17, 63, 64, 65, 255, 1001), 자료형 10종, C 순서와 Fortran 순서, 칸 0과 1을 같게 둔 반복 칸.

```
numpy 2.4.6 python 3.11.16
noncontig view equal True False
random cases 4860 mismatch 0
BND x=2^60 equal ok ok
BND x=-2^60 equal ok ok
BND x=2^60+1 equal ok ok
BND x=-2^60-1 equal ok ok
BND swing 2^60/-2^60 equal ok ok
BND int64 max/min equal ValueError compact coordinate delta outside signed 64-bit range
BND int64 max only equal ok ok
BND uint64 2^60 equal ok ok
BND uint64 2^60+1 equal ok ok
BND uint64 max equal ValueError compact coordinate delta outside signed 64-bit range
BND uint64 v big equal ValueError compact cell value
BND int64 v big equal ValueError compact cell value
BND uint64 2^63 equal ValueError compact coordinate delta outside signed 64-bit range
```

명령 4. 오류 동치(배열 경로 대 `tolist()` 목록 경로)

```
bad value                same=True  array=('ValueError', 'compact cell value')
floats                   same=True  array=('ValueError', 'compact cells must be integer triples')
bools                    same=True  (같은 문구)
complex                  same=True  (같은 문구)
shape (2,2)              same=True  (같은 문구)
shape (2,4)              same=True  (같은 문구)
shape (0,4)              same=False array=('ValueError', 'compact cells must be integer triples')  list=('ok', 49 B)
shape (0,2)              same=False array=('ValueError', ...)  list=('ok', 49 B)
shape (0,)               same=False array=('ValueError', ...)  list=('ok', 49 B)
shape (3,) one cell 1-D  same=True
0-d                      same=False array=('ValueError', 'compact cells must be integer triples')  list=('ValueError', 'compact MAP_DELTA payload must be a list of [x, y, value] cells')
shape (2,3,1)            same=True
object ints              same=False array=('ValueError', ...)  list=('ok', 54 B)
float empty (0,3)        same=False array=('ValueError', ...)  list=('ok', 49 B)
{'tick': nan}            same=False array=('ValueError', 'compact cell value') list=('ValueError', 'created_tick must be finite and nonnegative')
{'tick': -1.0}           same=False array=('ValueError', 'compact cell value') list=('ValueError', 'created_tick must be finite and nonnegative')
{'fragment_index': 3}    same=False array=('ValueError', 'compact cell value') list=('ValueError', 'invalid fragment information')
{'tick': nan} valid cells same=True ('ValueError', 'created_tick must be finite and nonnegative')
{'fragment_index': 3} valid cells same=True ('ValueError', 'invalid fragment information')
COM3 representation 1, 2 with ndarray: ('ValueError', 'COM3 box payload must be a list of [x, y, value] cells'); list: 74 B
```

명령 5. 정렬 규칙과 δ-CRDT 반환값. `_full_state`와 `_interval_cells`의 원래 코드는 `git show ae7e043:sim2d_gen3/share_baselines/delta_crdt.py`를 메모리에서 실행해 불렀다.

```
lexsort doc stable: True
['Perform an indirect stable sort using a sequence of keys.', ...]
canonical random 15000 mismatch 0
int64 extremes equal: True
(2,4) int      array=[[0, 1, 5], [6, 1, 1], [1, 2, 1], [0, 3, 4]]  list=('ValueError', 'too many values to unpack (expected 3)')
1-D len 6      array=[[1, 2, 1], [3, 4, 0]]  list=('TypeError', 'cannot unpack non-iterable numpy.int64 object')
bool (1,3)     array=('ValueError', 'canonical_cells_array needs integer cells')  list=[[1, 0, 1]]
uint64 2^63+5  array=[[-9223372036854775803, 1, 1]]  list=[[9223372036854775813, 1, 1]]
float empty    array=[]  list=[]
full_state random 400 mismatch 0 | all-unknown new shape (0, 3) old []
interval_cells random 2000 mismatch 0 | empty parts new (0, 3) int32 old []
```

명령 6. 목록 경로로의 전환 여부와 머리 필드

```
small coords -> list-path calls: []
coord 2^60+1 -> list-path calls: ['list']
header fields differing: [11] of 12 !4sBIIIQdHHHHI
zigzag at |d|=2^61: [4611686018427387904, 4611686018427387903] fits int64: True
```

명령 7. 허용 범위 시험

```
python -m pytest tests/gen3/test_compact_array_path.py tests/gen3/test_dc_memory_fix.py tests/gen3/test_share_baselines_delta_crdt.py tests/gen3/test_share_baselines_common.py tests/gen3/test_transport_com3_decode.py -q -p no:cacheprovider
86 passed in 10.04s
```

명령 8. 새 시험 파일의 시험 수

```
python -m pytest tests/gen3/test_compact_array_path.py -q -p no:cacheprovider --collect-only
16 tests collected in 0.72s
python -m pytest tests/gen3/test_compact_array_path.py tests/gen3/test_dc_memory_fix.py -q -p no:cacheprovider
26 passed in 8.31s
```

명령 9. 사양 JSON 키 경로 대조(ae7e043 대 9517d7a, `git show`로 읽어 재귀 비교)

```
phase 1 1
phase2_freeze {'pilot_replacements': None, 'selected': None, 'plans': None, 'expect': None, 'harness_sha256': None, 'source_sha256': None, 'arm_source_sha256': None}
added /amendment/v1.2
added /execution/dc_encoding_array_path
changed /execution/dc_memory_fix/not_included
changed /execution/dc_memory_fix/result_invariance
changed /execution/heavy_units
added /scale/measured_dc_rate1e4_s
changed /scale/note
added /stage0/regression/result
changed /version
```

명령 10. 13절 산술 재계산

```
episodes 492 extra s 97416 extra process h 27.06 at 10: 2.71 total 56.7
DC only at cap 4 h 7.96 | 16 settings x 12 = 192 | 6x84 check 84
profile shares [61.3, 21.0, 8.6, 2.7] sum3 90.9 sum4 93.6
horizon exponent 100->200 1.64 200->300 1.34 300->1200 0.95
speedups 20.5 17.9 21.9 | 4x1.43 GB 5.72 | 15725-16075 s in h 4.37 4.47
mean 233 x 6 = 1398 remaining four mean if min 54 and max 878: 116.5
```

명령 11. DDS 목록 변환의 `repr` 대조(`_interval_cells` 출력을 `canonical_cells_array(...).tolist()`와 `canonical_cells(arr.tolist())`로 비교, 원소 자료형이 파이썬 `int`인지 포함)

```
dds repr mismatch 0 of 500
```

명령 12. 호출자 탐색(읽기 전용)

```
git grep -n -E "encode_compact\(|encode_com3\(|_send_map\(|_encode_compact_array" 9517d7a -- "*.py"
git grep -n -E "MessageKind.MAP_DELTA, " 9517d7a -- sim2d_gen3 scripts/gen3
git grep -n -E "_interval_cells|_full_state|canonical_cells_array|_encode_compact_array|_ARRAY_COORD_LIMIT" 9517d7a -- .
git grep -n -E "must be a list of \[x, y, value\]|payload must be a list" 9517d7a -- tests scripts sim2d_gen3
git grep -n -A12 "def check_share_protocol" 9517d7a -- sim2d_gen3/experiment/levels.py
```

배열을 만드는 지도 송신은 `delta_crdt.py:216`, `:221`에서 `:226`의 `_send_map`으로 가는 경로뿐이었다. 나머지 지도 메시지 생성 지점(`share.py:187, 254, 479, 1130, 1159, 1374, 1378, 1458, 1484, 1488`, `mocha.py:471`, `shi.py:244, 320`, `nbtools/design.py:435`, `scripts/gen3/benchmark_s1_judge.py:77`, `scripts/gen3/real_protocol/lib_real_conditions.py:62`)은 모두 파이썬 목록 payload다. 배열 거부 문구는 `transport.py:138`과 `:305`의 정의에만 있었다. `check_share_protocol`은 기본 공유 정책이 아니면 `dds_reliable_like`를 거부한다(`levels.py:212~213`).
