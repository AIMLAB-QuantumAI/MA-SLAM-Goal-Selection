# 노트북 표준(역할 노트북 00~05)

작성 2026-11-19, 작업 GOV0. 노트북 10~13이 이미 쓰는 규칙(머리 주석 3줄, "결과를 읽는 법", 스위치 기본 False, 출력 비움,
커널 `env_2dsimul`)을 표준으로 올리고, 세대 절·동결 세대 잠금·저장된 결과 보기를 더했다. 린터: `scripts/governance/lint_notebooks.py`
(규칙 번호 N1~N10). 린터는 보고만 하고 노트북을 고치지 않는다.

## 1. 파일과 구성(N1)

- 파일 이름 `NN_<역할>.ipynb`: `00_setup`, `01_train`, `02_visualize`, `03_aux`, `04_benchmark`, `05_mockup`. `notebooks/`에는 이 여섯 개만 둔다.
  옛 노트북(동결 원본 01~09와 생성본 10~13)은 `notebooks/backup/`에 있다(2026-11-19 연구 책임자 지시, Gen.1.3, Gen.2.2, Gen.3.5). 조립기는 동결 원본을 그 위치에서 읽는다.
- 한 역할 노트북 안에 세대별 절이 모듈로 조립된다. 예: `00_setup` = Generation 1 절(옛 01 앞부분) + Generation 2 절(옛 06 앞부분)
  + Generation 3 절(옛 10). 각 세대 절의 셀은 `scripts/gen<N>/cells_<역할>.py`가 내고, 조립기 `scripts/assembly/`가 합친다.
- 역할 노트북은 조립 산출물이다. 손으로 고치지 않고 `cells_<역할>.py`를 고친 뒤 다시 조립한다.
  조립: `python scripts/assembly/build_role_notebooks.py --role all`(결정적, 같은 입력이면 바이트까지 같음), 확인: `--check`(쓰지 않고 같은지만, 다르면 종료 코드 1).
  Generation 3 절은 Gen.3.3에서, Generation 2 절은 Gen.2.1에서, Generation 1 절은 Gen.1.2에서 같은 조립기로 조립했다. 여섯 역할 노트북 `00_setup` ~ `05_mockup`이 모두 있고 절 순서는 Generation 3, 2, 1이다.
  결과 접근은 `scripts/governance/lib_results.py`의 `access_result`(`RESULTS_SCHEMA.md` 7절): 상대 경로, 있으면 읽고, 없으면 스위치가 켜졌을 때만 생성, 저장 후 읽기.

## 2. 헤더 셀(N2)

첫 셀은 마크다운이고 `# ` 제목으로 시작하며 아래 필드를 표로 둔다.

| 필드 | 쓰는 법 |
| :--- | :--- |
| 제목 | `# 01. 학습` |
| 역할 슬롯 | `01 train` |
| 포함 세대 | `Generation 1 (Gen.1.0), Generation 2 (Gen.2.0), Generation 3 (Gen.3.0)` |
| 입력 | 이 노트북이 읽는 파일·폴더(환경변수 이름 포함, 절대 경로 금지) |
| 출력 | 쓰는 위치(`outputs/<세대>/<역할>/<run>/`) |
| 선행 노트북 | `00_setup` 등 |
| 소요 시간 | 스위치를 모두 끈 상태와 켠 상태 |

## 3. 절 번호(N3)

- 공통 절: `## <번호>. <제목>`(예: `## 0. 개요와 실행 안내`).
- 세대 절: `## Generation N (Gen.N.R): <제목>`. 세대 절 안의 소절은 `###`.
- 한 단계 올린 세대 절(Gen.3.7, `00_setup`, `04_benchmark`, `05_mockup`): 세대 절 제목은 `# Generation N (Gen.N.R): <제목>`이고 그 안의 소절은 `##`부터 쓴다.
  조립기(`lib_assembly.H1_GENERATION_ROLES`)가 세대 절 안 마크다운 제목을 코드 울타리 밖에서 한 단계씩 올리고, 동결 세대 원문 셀의 `legacy_sha:` 태그를 올린 본문의 해시로 맞춘다.
  세대 검사기와 노트북 린터는 두 형식을 모두 세대 절로 본다(`# Generation N` 절은 다음 `# ` 제목에서, `## Generation N` 절은 다음 `## ` 제목에서 끝난다).
- 공통 0절은 개요(`## 0. 개요와 실행 안내`), 노트북 구성(`### 0.1 노트북 구성`), 실행 규칙(`### 0.2 실행 규칙`) 세 셀로 나눈다(Gen.3.7).
- 세대 절 순서는 Generation 3, 2, 1(활성 세대가 위)로 한다(결정 필요 G-3, 기본 제안).

## 4. 코드 셀 머리 주석 3줄(N4)

```python
# 이 셀이 하는 일: <한 문장>
# 바꿔도 되는 값: <변수 이름 또는 '없음'>
# 실행 시간 대략: <스위치 꺼짐/켜짐>
```

## 5. 절 끝 "결과를 읽는 법"(N5)과 스위치(N6)

- 코드 셀이 있는 절은 마지막에 결과 안내 마크다운을 둔다. 새로 쓰는 셀은 `**결과 해석**`(결과를 보이는 셀), `**결과 확인**`(설정·환경 셀)으로 시작하고
  굵은 머리말 뒤에 마침표를 찍지 않는다(Gen.3.7). 이미 있는 셀의 옛 표기 `**결과를 읽는 법.**`도 린터가 받는다(`lint_notebooks.RESULT_GUIDE_LABELS`).
- 실행 스위치 접두사: `RUN_`(계산 실행), `START_`(독립 프로세스 시작), `WATCH_`(감시), `SAVE_`(파일 쓰기). 값은 `True`/`False`만,
  **기본값은 False**다. 접두사를 참·거짓이 아닌 변수(`RUN_DIR` 등)에 쓰지 않는다(경고).

## 6. 동결 세대 잠금(N7)

동결 세대(Generation 1·2) 절의 실행 셀은 스위치와 별도로 잠금 변수와 확인 문구를 가진다. 잠금이 풀려 있고 확인 문구가 정확히
`"<개정> 실행 확인"`일 때만 실행된다. 표준 코드 조각:

```python
# 이 셀이 하는 일: Generation 1 원본 학습을 다시 실행한다(동결 세대, 기본은 저장된 결과만 본다).
# 바꿔도 되는 값: RUN_GEN1_TRAIN, LEGACY_LOCK, LEGACY_CONFIRM
# 실행 시간 대략: 꺼짐 0초, 켜면 수 시간
from scripts.governance.lib_notebook_guard import require_legacy_unlock

RUN_GEN1_TRAIN = False
LEGACY_LOCK = True                 # 동결 세대 잠금. 다시 실행하려면 False로 바꾼다
LEGACY_CONFIRM = ""                # 다시 실행하려면 "Gen.1.0 실행 확인"을 그대로 적는다

if RUN_GEN1_TRAIN:
    require_legacy_unlock("Gen.1.0", LEGACY_LOCK, LEGACY_CONFIRM)   # 잠금이 남아 있거나 문구가 틀리면 LegacyLocked
    ...                            # 원본 실행 코드(동결 세대 소유 모듈만 호출)
else:
    print("꺼짐: 저장된 결과는 '저장된 결과 보기' 셀에서 본다.")
```

`require_legacy_unlock`은 `scripts/governance/lib_notebook_guard.py`에 있다(세대 코드가 임포트해도 되는 거버넌스 모듈).
확인 문구에 개정 표기가 들어가므로 다른 세대·개정의 문구를 복사하면 거부된다. 린터는 동결 세대 절에서 `RUN_`/`START_` 스위치가 있는
셀에 `LEGACY_LOCK = True`와 `require_legacy_unlock(` 호출이 있는지, `LEGACY_LOCK = False`가 저장되지 않았는지 본다.

**조립 노트북의 동결 세대 절(Gen.2.1부터, Generation 2와 1).** 원본 노트북 셀을 옮긴 절은 원본 코드를 한 글자도 바꾸지 않는다. 셀마다 `# ----- 원본 코드 시작: Generation N -----` 표지 줄 위에
앞머리(머리 주석 3줄, `LEGACY_LOCK = True`, `require_legacy_gate()`, 스위치가 켜졌을 때 `require_legacy_unlock(...)`)를 두고 아래에 원본 코드를 그대로 둔다.
절 첫 셀(제어 셀)이 실행 게이트(`install_legacy_gate`, IPython 입력 변환기)를 걸어 두고, 스위치 `RUN_GEN<N>_SECTION`이 꺼진 동안 표지 줄 아래를 빈 줄로 바꿔 아무 일 없이(오류 없이) 끝나게 한다.
게이트가 없으면 앞머리의 `require_legacy_gate()`가 원본 코드보다 먼저 `LegacyGuardMissing`으로 멈춘다. 풀려면 제어 셀에서 `GEN<N>_UNLOCKED = True`, `RUN_GEN<N>_SECTION = True`로
바꾸고 세대별 확인 문구 변수(`GEN2_CONFIRM`, `GEN1_CONFIRM`. 표준 셀은 `LEGACY_CONFIRM`)에 `"<개정> 실행 확인"`을 적는다(문구 앞뒤 공백은 무시한다). 한 노트북의 두 동결 절이 서로의 문구를 지우지 않도록 변수가 세대마다 다르다.
원본 코드 셀 앞머리의 `require_legacy_gate()`는 현재 셀의 입력에 정확한 표지 줄이 있는지도 확인하고(P0-1), 린터 N7은 `require_legacy_gate(`가 있는 셀이 정확한 표지 줄과 그 세대의 스위치를 갖는지 본다.
표지 줄 확인은 변환기가 셀 입력을 셸에 적어 두는 방식이라 `store_history=False`로 실행해도 동작하고(X11-01), 표지 줄의 세대 번호가 앞머리가 말하는 세대와 다르면 멈춘다(X11-02).
게이트의 한계(독립 감사 X10): `exec`, `%run`, 스크립트로 내보낸 뒤 실행하는 의도적 우회는 막지 못하고, 표지 줄을 문자 그대로 담은 일반 셀은 그 줄 아래가 지워진다. 한 커널은 세대 절들이 이름 공간을 공유하므로 한 번에 한 세대만 실행하고
다른 세대를 실행하려면 커널을 다시 시작한다. 구현은 `scripts/governance/lib_legacy_cells.py`와 `lib_notebook_guard.py`다. (지시서가 쓰려던
`IPython.core.error.StopExecution`은 이 환경의 IPython 9.18.1에 없고, 사용자 정의 예외로 끝낸 셀은 실제 커널에서 오류 출력이 되어 게이트 방식으로 바꿨다.)

## 7. 커널(N8)과 출력 비움(N9)

- 커널 이름 `env_2dsimul`(표시 이름 `MA-SLAM 2D (env_2dsimul)`).
- 저장된 노트북의 코드 셀은 `outputs: []`, `execution_count: null`. 결과는 노트북에 넣지 않고 외부에 보관한다. 고정 시점의 화면은
  `reports/`에 HTML 스냅샷으로 남긴다(사용자 결정 2(b)).
- 작업 중에 셀을 실행해 출력이 생긴 노트북은 커밋 전에 조립기로 다시 만들어 출력을 비운다. 비우기 전 화면을 남겨야 하면 노트북 사본을
  결과 폴더(`outputs/<세대>/`, git 추적 밖)에 둔다. 예: 2026-11-30 리팩토링 시점의 실행 사본 `outputs/gen3/notebook_snapshots_20261130/`(Gen.3.7).

## 8. "저장된 결과 보기" 셀(N10)

각 세대 절에 하나 이상 둔다(세대 절이 없는 노트북은 하나 이상). 결과 인덱스(`outputs/<세대>/index.json`, `RESULTS_SCHEMA.md`)를 읽어
표·그림을 보이고, 없으면 안내만 한다. 계산하지 않으므로 스위치가 필요 없다.

동결 세대(Generation 1·2) 절의 보기는 원본 노트북에 저장돼 있던 출력(그림·GIF·표·텍스트)을 `outputs/gen<N>/<역할 폴더>/legacy_<원본 파일 이름>/`에 `index.json`과 함께 꺼내 보관한 것을
`access_result`로 읽는다(없으면 `SAVE_GEN<N>_OUTPUTS`가 켜졌을 때만 원본에서 꺼내 저장한다). 역할 폴더 이름은 역할과 같지만 `aux`만 `auxiliary`다
(Windows는 `aux`라는 폴더를 만들 수 없다. `lib_results.role_dir_name`).

보기 셀의 임시 이름은 `_view_`로 시작한다(원본 코드의 이름을 덮어쓰지 않는다). 보관 색인의 `source_sha256`이 고정 해시와 다르거나 색인의 파일 이름이 폴더 밖을 가리키면 보기 셀은 안내만 한다.
`image/png`, `image/gif`, `image/jpeg`, `image/svg+xml`은 파일로 보관해 그림으로 보이고, 처리하지 못하는 MIME는 원본 데이터를 json으로 보관해 "표시 형식 없음"으로 알린다.

```python
# 이 셀이 하는 일: 저장된 결과 보기. Generation 3 결과 인덱스를 읽어 표로 보인다(계산하지 않음).
# 바꿔도 되는 값: VIEW_ROLE(역할 필터), VIEW_METRICS(보일 지표)
# 실행 시간 대략: 1초
from IPython.display import Markdown, display
from scripts.governance.lib_results import index_rows, load_index

VIEW_ROLE = "benchmark"
VIEW_METRICS = ["d95_mean", "success_rate", "censor_rate", "horizon"]
INDEX = load_index(ROOT / "outputs" / "gen3" / "index.json")     # ROOT는 1절 실행 환경 셀이 정한다
if INDEX is None:
    display(Markdown("저장된 결과가 없다. 실행 뒤 `python scripts/governance/results_index.py build --gen gen3 --write`로 인덱스를 만든다."))
else:
    rows = index_rows(INDEX, VIEW_ROLE, VIEW_METRICS)
    head = list(rows[0]) if rows else ["run"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join("" if r[k] is None else str(r[k]) for k in head) + " |" for r in rows]
    display(Markdown("\n".join(lines) if rows else "조건에 맞는 실행이 없다."))
```

## 9. 현재 노트북 01~13 점검 결과(2026-11-19, 보고만)

`python scripts/governance/lint_notebooks.py`(작업 트리). 노트북 01~13 모두 기존 이름이라 N1은 전환 예외 경고다.

| 노트북 | 오류 규칙(건수) |
| :--- | :--- |
| 01 | N2 1, N3 3, N4 21, N5 16, N8 1, N9 28, N10 1 |
| 02 | N2 1, N4 26, N5 7, N6 3(경고), N8 1, N9 44, N10 1 |
| 03 | N2 1, N3 3, N4 3, N5 2, N8 1, N10 1 |
| 04 | N2 1, N4 42, N5 8, N6 2(경고), N8 1, N9 72, N10 1 |
| 05 | N2 1, N4 13, N5 8, N6 1(`RUN_POLICY_SCENES = True`), N8 1, N9 25, N10 1 |
| 06 | N2 1, N3 1, N4 49, N5 10, N6 1(경고), N8 1, N9 65, N10 1 |
| 07 | N2 1, N3 1, N4 25, N5 8, N6 1(경고), N8 1, N9 45, N10 1 |
| 08 | N2 1, N4 23, N5 7, N6 2(`RUN_LEGACY_MOCKUPS = True` 포함), N8 1, N9 32, N10 1 |
| 09 | N2 1, N4 39, N5 13, N6 1(경고), N8 1, N9 6, N10 1 |
| 10 | N2 1, N4 3, N10 1 |
| 11 | N2 1, N4 2, N10 1 |
| 12 | N2 1, N4 1, N10 1 |
| 13 | N2 1, N10 1 |

읽는 법: 노트북 10~13은 헤더 필드 이름(N2)과 "저장된 결과 보기"(N10)만 새 표준과 다르고, 머리 주석이 빠진 셀이 1~3개다.
노트북 01~09는 출력이 저장되어 있고(N9), 커널 이름이 `python3`이며(N8), 머리 주석·결과를 읽는 법이 없는 셀이 많다. 01~09는 동결
원본이므로 고치지 않고, 역할 노트북으로 조립할 때 `cells_<역할>.py`가 표준 형태로 다시 쓴다(이행 계획의 입력).
린터는 `generations/naming.json`의 `sealed_original_notebooks`에 적힌 동결 원본(01~09와 `notebooks/backup/`)의 위반을 오류가 아니라
경고로만 보고한다. 그래서 Gen.1.1 같은 개정 커밋이 이 원본의 저장된 출력 때문에 훅에 막히지 않는다. 역할 노트북과 노트북 10~13에는
그대로 적용된다.
