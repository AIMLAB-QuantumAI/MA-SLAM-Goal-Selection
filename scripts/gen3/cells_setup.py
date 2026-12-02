"""Generation 3 설정 절의 셀 목록(역할 노트북 00_setup). 옛 노트북 10(``10_gen2_experiment_design.ipynb``)의 셀이 원본이다.

이 모듈은 두 곳이 같은 셀을 쓴다.

* 조립기 ``scripts/assembly/build_role_notebooks.py``: :func:`cells`가 돌려주는 셀을 ``notebooks/00_setup.ipynb``의
  ``## Generation 3 (Gen.N.R): ...`` 절에 넣는다(조립기는 이 파일처럼 ``cells_<역할>.py``만 읽는다).
* 노트북 10 생성기 ``scripts/gen3/build_notebook_10.py``(얇은 래퍼): :func:`legacy_cells`가 돌려주는 셀로 옛 노트북을
  그대로 만든다(``--check``와 ``tests/gen3/test_notebook_10.py``가 계속 통과해야 한다).

셀 정의는 이 파일에서만 관리한다. 셀마다 ``scope``가 있다.

* ``both``(기본): 두 곳에 모두 들어간다. 역할 노트북에서는 ``## N. 제목``이 ``### N. 제목``으로 내려간다(절 제목은 조립기가 만든다).
* ``legacy``: 옛 노트북에만 들어간다(제목 셀, 공통 절이 대신하는 실행 환경 셀).
* ``role``: 역할 노트북에만 들어간다(세대 절 머리말, 공통 실행 환경 셀 뒤의 세대별 도구 불러오기, 저장된 결과 보기).

셀 태그: ``nbcheck:light``(점검 도구가 스크래치 프로세스에서 실행, 스위치는 모두 False로 강제), ``nbcheck:heavy``(에피소드를 돌릴 수
있어 ``--include-heavy``일 때만 실행), ``nbcheck:skip``(실제 작업을 시작하는 셀, 정적 컴파일만). 노트북은 실행하지 않으며 출력은 항상 비어 있다.
세대 개정 번호는 이 파일에 적지 않는다(조립기가 ``generations/registry.json``에서 읽는다).
"""
from __future__ import annotations

import re
import textwrap

SECTION = {
    "generation": 3,
    "title": "실험 설계",
    "origin": {"number": 10, "file": "10_gen2_experiment_design.ipynb"},
    "inputs": ["지도 스위트 v2(`assets/map/scale_suite_v2_20261118`)", "방법·링크 프리셋(`sim2d_gen3/experiment`)"],
    "outputs": ["`outputs/gen3/design_*/`(`matrix.json`, `arms/*.json`, `fairness_report.json`, `PREREG_DRAFT.md`. 환경변수 `MA_SLAM_GEN3_OUT`으로 폴더를 돌릴 수 있다)"],
    "prerequisites": ["없음(첫 노트북)"],
    "duration": "스위치를 모두 끄면 약 10~30초(셀별 시간은 각 셀 머리 주석), 기준선 미리보기를 켜면 수십 초에서 수 분이 더 걸린다",
}

LIGHT, HEAVY, SKIP = "nbcheck:light", "nbcheck:heavy", "nbcheck:skip"
SCOPES = ("both", "legacy", "role")
_CELLS: list = []


def md(cell_id: str, text: str, scope: str = "both") -> None:
    assert scope in SCOPES, scope
    _CELLS.append({"cell_type": "markdown", "id": cell_id, "source": textwrap.dedent(text).strip("\n"), "tags": [],
                   "scope": scope})


def code(cell_id: str, text: str, tag: str = LIGHT, scope: str = "both") -> None:
    assert scope in SCOPES, scope
    _CELLS.append({"cell_type": "code", "id": cell_id, "source": textwrap.dedent(text).strip("\n"), "tags": [tag],
                   "scope": scope})


# ============================================================================================ 0. 개요
md("nb10-title", scope="legacy", text="""
# 10. gen3 실험 설계: 변수 선택, 미리보기, arm 행렬

이 노트북은 1단계 모듈형 실험 틀(계약 `docs/research/stage1_experiment_framework_plan_20261118.md`)의 **설계 노트북**이다.
로봇 수, 시험 코스, 통신 설계·제약, 방법 모듈 조립, 공정성 계약을 **2절의 셀 하나**에서 변수로 고르고, 그 결과를
즉시 검증하고 미리 본 뒤, arm 행렬과 사전등록 초안을 저장한다. 학습은 하지 않는다(노트북 11에서 한다).
""")

md("intro", """
### 이 절의 위치

이 절은 옛 노트북 10(`10_gen2_experiment_design.ipynb`)의 Generation 3 설정 절이다. 1단계 모듈형 실험 틀(계약
`docs/research/stage1_experiment_framework_plan_20261118.md`)의 설계 단계로, 로봇 수, 시험 코스, 통신 설계·제약, 방법 모듈 조립,
공정성 계약을 2소절의 셀 하나에서 변수로 고르고, 그 결과를 검증하고 미리 본 뒤 arm 행렬과 사전등록 초안을 저장한다.
학습은 하지 않는다(`01_train`의 Generation 3 절에서 한다). 결과는 프로젝트 루트 기준 `outputs/gen3/`에 저장되며,
환경변수 `MA_SLAM_GEN3_OUT`으로 다른 폴더로 돌릴 수 있다.

옛 노트북 번호와 역할 노트북의 대응은 다음과 같다. 이 절의 본문이 말하는 "노트북 11"이나 "5절" 같은 표기는
이 표와 이 절 안의 소절 번호(`### N.`)로 읽는다. 소절 번호는 옛 노트북의 절 번호를 그대로 쓴다.

| 옛 노트북 | 역할 노트북 | 하는 일 |
| :--- | :--- | :--- |
| 10 | `00_setup` | 실험 설계: 변수 선택, 미리보기, arm 행렬 |
| 11 | `01_train` | 학습: arm별 독립 프로세스 시작, 감시, 중단·재개, 모델 카드 |
| 12 | `05_mockup` | 모델별 시뮬레이션: 같은 시드 재생, 애니메이션, 장면 진단 |
| 13 | `04_benchmark` | 모델별 벤치마크: 같은 조건 평가, 짝 비교, 열화 사다리, 목표 판정 |
""", scope="role")

md("nb10-sec0", """
## 0. 개요와 실행 안내

<div style="border:3px solid #444; padding:10px; margin:6px 0;">
<b>고지. 이 노트북의 통신 링크는 문헌의 표준 모형(로그 거리 경로 손실, 다중 벽 감쇠, 로그 정규 그늘 페이딩,
SNR 기반 속도 선택)으로 만든 "실제와 비슷하게 설계한 합성 링크"이며 측정으로 보정되지 않았다.</b>
곡선, 연결 그래프, 규약 비교는 모형의 성질을 보여 줄 뿐 실측값이 아니며, 결과에서 실측 일반화를 주장하지 않는다.
보류 시험 집합(test_id, test_family, test_external, test_arena)은 사용자가 사전등록을 동결하기 전에는 지도 그림을 보지
않고 평가하지 않는다.
</div>

### 노트북 11~13과의 연결

| 노트북 | 하는 일 | 이 노트북에서 넘겨받는 것 |
| :--- | :--- | :--- |
| **10 (이 노트북)** | 변수 선택, 검증, 미리보기, arm 행렬·사전등록 초안 저장 | - |
| **11** `11_gen2_train.ipynb` | arm별 학습 시작 셀과 감시 셀(독립 프로세스) | `OUT_DIR/matrix.json`, `OUT_DIR/arms/*.json` |
| **12** `12_gen2_simulate.ipynb` | arm(모델)별 에피소드 재생, 같은 (지도, 배치, 링크) 시드에서 나란히 비교 | 같은 arm 파일과 학습 결과 |
| **13** `13_gen2_benchmark.ipynb` | arm별 벤치마크, 짝 비교, 열화 사다리와 2x2 일반화, 사전등록 판정 표 | `PREREG_DRAFT.md`(사용자가 동결한 뒤) |

### 진행 순서

| 절 | 내용 | 실행 스위치 | 실행 시간 대략 |
| :--- | :--- | :--- | :--- |
| **1** | 실행 환경(루트 탐색, 커널·패키지 점검) | 읽기 전용 | 1~3초 |
| **2** | **실험 변수 선택(핵심 셀 하나)** | 저장 스위치 정의 | 1초 |
| **3** | 시험 코스 미리보기(통계, 갤러리, 분포, 외부 집합 한계, Arena 산업 OOD 한계, 팀 크기와 밀도) | `SHOW_HELDOUT_PREVIEW` | 2~5초 |
| **4** | 통신 설계 미리보기(프로필, 곡선, 연결 그래프, 규약 시나리오, 인코딩, 2x2) | 읽기 전용 | 3~10초 |
| **5** | 방법 모듈 목록과 조립 점검 | 읽기 전용 | 1초 |
| **6** | 공정성 점검(F1~F12)과 arm 행렬 | 읽기 전용 | 1~2초 |
| **7** | 기준선 미리보기(선택, 환경 동작 확인) | `RUN_BASELINE_PREVIEW` | 꺼짐 0초, 켜면 수십 초~수 분 |
| **8** | 학습·평가 예산 계획표와 처리량 측정 명령 미리보기 | 읽기 전용 | 1초 |
| **9** | 저장과 내보내기(행렬, arm spec, 사전등록 초안) | `SAVE_MATRIX` | 1초 |
| **10** | 다음 단계 안내와 학습기 상태 | 읽기 전용 | 1초 |

모든 실행 스위치의 기본값은 `False`다. 저장된 결과가 있으면 다시 계산하지 않고 읽는다. 셀은 위에서부터 차례로 실행한다
(아래 셀은 2절에서 만든 변수만 참조한다).
""")

# ============================================================================================ 1. 실행 환경
md("nb10-sec1", scope="legacy", text="""
## 1. 실행 환경

커널은 **`MA-SLAM 2D (env_2dsimul)`**을 고른다. 아래 셀은 프로젝트 루트를 자동으로 찾아 `sys.path`에 넣고(경로를 코드에
적지 않는다), 필수 패키지 버전과 스레드 설정을 표로 보여 준다. 루트를 찾지 못하면 `MA_SLAM_GEN3_PROJECT_ROOT` 환경변수에
프로젝트 폴더를 지정한다.
""")

code("nb10-env", scope="legacy", text="""
# 이 셀이 하는 일: 프로젝트 루트를 찾아 sys.path에 넣고, 커널·패키지·스레드 설정을 확인하고, 한글 글꼴을 고른다.
# 바꿔도 되는 값: 없음(루트를 못 찾으면 MA_SLAM_GEN3_PROJECT_ROOT 환경변수로 지정한다).
# 실행 시간 대략: 1~3초.
import os
import sys
from pathlib import Path

os.environ.setdefault("NUMBA_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
_override = os.environ.get("MA_SLAM_GEN3_PROJECT_ROOT") or os.environ.get("MA_SLAM_GEN2_PROJECT_ROOT")
_here = Path.cwd().resolve()
_candidates = [Path(_override)] if _override else [q for p in (_here, *_here.parents)
                                                   for q in (p, p / "projects" / "MA-SLAM-Goal-Selection")]
ROOT = next((q.resolve() for q in _candidates if (q / "sim2d_gen3" / "nbtools" / "common.py").is_file()), None)
if ROOT is None:
    raise RuntimeError("프로젝트 루트를 찾지 못했다. 노트북을 프로젝트의 notebooks/ 폴더에서 열거나 "
                       "MA_SLAM_GEN3_PROJECT_ROOT 환경변수에 프로젝트 폴더를 지정한다.")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from IPython.display import HTML, Markdown, display
import matplotlib.pyplot as plt

from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import design as nbd

ROOT = nbc.find_project_root(ROOT)
nbc.setup_paths(ROOT)
FONT = nbc.setup_korean_font(10)
ENV_REPORT = nbc.environment_report(ROOT)
display(Markdown(nbc.table(nbc.environment_rows(ENV_REPORT))))
display(Markdown(nbc.table(ENV_REPORT["packages"])))
print("한글 글꼴:", FONT or "없음(영문 대체, 그림의 한글이 네모로 보일 수 있음)")
""")

md("nb10-sec1-gen3", """
### 1. 실행 환경(Generation 3 도구)

앞의 공통 `## 1. 실행 환경` 셀이 프로젝트 루트(`ROOT`)를 찾았다. 아래 셀은 그 `ROOT`로 Generation 3 노트북 도구(`sim2d_gen3.nbtools`)를 불러오고
패키지·스레드 표를 보인다. 이 절의 나머지 셀은 여기서 불러온 도구와 `ROOT`를 쓴다.
""", scope="role")

code("nb10-env-gen3", """
# 이 셀이 하는 일: 프로젝트 Generation 3 노트북 도구를 불러오고, 커널·패키지·스레드 설정을 확인하고, 한글 글꼴을 고른다.
# 바꿔도 되는 값: 없음(프로젝트 루트 ROOT는 앞의 공통 실행 환경 셀이 정한다).
# 실행 시간 대략: 1~3초.
from IPython.display import HTML, Markdown, display
import matplotlib.pyplot as plt

from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import design as nbd

ROOT = nbc.find_project_root(ROOT)
nbc.setup_paths(ROOT)
FONT = nbc.setup_korean_font(10)
ENV_REPORT = nbc.environment_report(ROOT)
display(Markdown(nbc.table(nbc.environment_rows(ENV_REPORT))))
display(Markdown(nbc.table(ENV_REPORT["packages"])))
print("한글 글꼴:", FONT or "없음(영문 대체, 그림의 한글이 네모로 보일 수 있음)")
""", scope="role")

md("nb10-sec1-read", """
**결과를 읽는 법.** 마지막 줄 '판정'이 `정상`이면 다음 절로 간다. `확인 필요`에 "env_2dsimul 환경이 아니다"가 보이면
커널 선택이 잘못된 것이다(오른쪽 위 커널을 `MA-SLAM 2D (env_2dsimul)`로 바꾸고 다시 실행). `torch`가 '아니오'여도
이 노트북은 동작한다(학습은 노트북 11). 한글 글꼴이 '없음'이면 그림 제목이 네모로 보일 뿐 계산은 같다.
""")

# ============================================================================================ 2. 실험 변수
md("nb10-sec2", """
## 2. 실험 변수 선택 (이 노트북의 핵심 셀)

아래 **한 셀**에 모든 변수가 있다. 프리셋(`BASE_PRESET`)에서 시작해 점 표기 사전(`TEAM`, `COURSE`, `LINK`, ...)으로
덮어쓴다. 아래 절들은 이 셀이 만든 `SPEC`와 변수만 참조하므로, 값을 바꾼 뒤에는 이 셀부터 다시 실행한다.

| 변수 | 무엇 | 바꿀 때 주의 |
| :--- | :--- | :--- |
| `BASE_PRESET` | 시작 프리셋(`b0_nominal`, `m7a_degradation_training`, `r1_local_window`, `smoke` 등) | 목록은 `python -m sim2d_gen3.experiment.cli list-presets` |
| `METHOD_PRESET`, `METHOD` | 방법 모듈 조립(프리셋 하나를 덮고, 그 위에 슬롯별 모듈을 점 표기로) | 정보 등급(`method.info_class`)이 레지스트리 도출 값과 같아야 한다(F5) |
| `TEAM` | 로봇 수, 배치 방식 | 지도는 16대 프로필이다. 바꾸면 밀도가 바뀐다(3절 표) |
| `COURSE` | 학습·선택·평가 집합, 가족, 지도 수 | `test_*`는 동결 기록 없이는 평가 목록에 못 넣는다(F10) |
| `LINK`, `CUSTOM_CONDITIONS` | 학습 프로필·규약(분포), 평가 조건(열화 사다리), 정보 구조 | 2x2 배정은 학습 전에 정하고 결과를 본 뒤 바꾸지 않는다 |
| `FAIRNESS` | 공정성 계약의 허용 오차 | 오류급 항목을 끄면 `FX` 경고가 남는다 |
| `TRAIN` | 학습 예산 표지(`total_decisions`), 학습 시드, 선택 규칙 | 예산은 처리량을 잰 뒤에만 숫자로 쓴다(지금은 `None`) |
| `EVAL` | 평가 지평, 지도당 시드, 디코더 | 모든 arm이 같아야 한다(F3) |
| `MATRIX_FACTORS`, `MATRIX_MODE` | arm 행렬 요인(`"stage1"` = 계약 3절 기본 17 arm) | 평가 관련 필드는 요인에 넣지 않는다(F3) |
| `PREVIEW_*`, `BASELINE_PREVIEW` | 미리보기용 지도·팀 크기·시드 | 미리보기는 `train_v2`, `val_v2`에서만 |
| `OUT_SUBDIR` | 출력 폴더 이름(`MA_SLAM_GEN3_OUT` 또는 `<프로젝트>/outputs/gen3` 아래) | 상대 이름만 허용 |
| 스위치 | `SHOW_HELDOUT_PREVIEW`, `RUN_BASELINE_PREVIEW`, `RERUN_BASELINE_PREVIEW`, `SAVE_MATRIX`, `SAVE_OVERWRITE` | 기본 `False` |
""")

code("nb10-vars", """
# 이 셀이 하는 일: 실험 변수를 한곳에서 정하고 프리셋 + 점 표기 덮어쓰기로 SPEC(ExperimentSpec)을 만든다.
# 바꿔도 되는 값: 이 셀의 모든 대문자 변수. 바꾼 뒤에는 이 셀부터 아래로 다시 실행한다.
# 실행 시간 대략: 1초.

# --- 기준 프리셋과 방법 조립 ---------------------------------------------------------------
BASE_PRESET = "b0_nominal"        # 시작 프리셋
METHOD_PRESET = None              # 방법만 다른 프리셋으로 바꿀 때 이름(예: "m2a_guidance_channels"). None이면 그대로
METHOD = {}                       # 모듈 조립 덮어쓰기. 예: {"method.mask_modifiers": ["voronoi_mask"]}

# --- 팀 ------------------------------------------------------------------------------------
TEAM = {"team.n_robots": 16, "team.spawn_mode": "random"}

# --- 시험 코스 -----------------------------------------------------------------------------
COURSE = {"course.train_set": "train_v2", "course.select_set": "val_v2", "course.eval_sets": ["val_v2"],
          "course.families": None, "course.max_maps": None, "course.train_max_maps": None}

# --- 통신 설계와 제약(학습 분포, 평가 조건, 규약, 정보 구조) ----------------------------------
LINK = {"link.train_profiles": ["wifi5_office", "wifi24_office"],
        "link.train_protocols": ["e2e_message_arq", "fragment_selective_repeat"],
        "link.train_encoding": "json",
        "link.eval_conditions": ["nominal", "legacy_rate100", "legacy_loss30", "office24", "cluttered", "subghz",
                                 "proto_fragment_selective_repeat", "proto_hop_arq_only", "proto_unreliable",
                                 "cluttered_hop_arq_only", "subghz_unreliable"],
        "link.info_structure": "I0"}
CUSTOM_CONDITIONS = {}            # 새 평가 조건 예: {"subghz_frag": {"profile": "sub_ghz_lowrate",
                                  #   "protocol": "fragment_selective_repeat"}} 를 넣고 LINK의 eval_conditions에도 추가

# --- 공정성 계약 ---------------------------------------------------------------------------
FAIRNESS = {"fairness.capacity_ratio_warn": 2.0, "fairness.budget_rel_tol": 0.0}

# --- 학습 예산 표지, 시드, 선택 규칙 --------------------------------------------------------
TRAIN = {"train.total_decisions": None,          # 처리량 측정 뒤에만 숫자로 쓴다(8절)
         "train.seeds": [7, 13, 29, 41, 53],
         "train.selection_rule": "best_val_d95_rmst"}

# --- 평가 ----------------------------------------------------------------------------------
EVAL = {"eval.horizon": 1200, "eval.seeds_per_map": 1, "eval.decoder": "argmax"}

# --- arm 행렬 ------------------------------------------------------------------------------
MATRIX_FACTORS = "stage1"         # "stage1" 또는 {"method.preset": ["m2a_guidance_channels"], "team.n_robots": [8, 32]}
MATRIX_MODE = "one_at_a_time"     # one_at_a_time | full_factorial | explicit

# --- 미리보기 ------------------------------------------------------------------------------
PREVIEW_SET = "val_v2"            # train_v2 또는 val_v2만
PREVIEW_MAP_INDEX = 0
PREVIEW_TEAM_SIZES = [8, 16, 32]
PREVIEW_SEED = 0
GALLERY_PER_FAMILY = 1
BASELINE_PREVIEW = {"n_robots": 8, "max_decisions": 40, "condition": "nominal",
                    "policies": ["r0_nearest", "r0_cost_utility", "r1_local_window", "r2_distance_advantage", "r3_voronoi"]}

# --- 출력 ----------------------------------------------------------------------------------
OUT_SUBDIR = "design_10"

# --- 실행 스위치(기본 False) ----------------------------------------------------------------
SHOW_HELDOUT_PREVIEW = False      # True면 보류 집합의 통계만 보인다(지도 그림 없음)
RUN_BASELINE_PREVIEW = False      # True면 7절에서 기준선을 짧게 돌린다(저장본이 있으면 읽기만)
RERUN_BASELINE_PREVIEW = False    # True면 저장본이 있어도 다시 돌린다
SAVE_MATRIX = False               # True면 9절에서 행렬·arm spec·사전등록 초안을 쓴다
SAVE_OVERWRITE = False            # True면 같은 OUT_SUBDIR의 기존 matrix.json을 덮어쓴다

SPEC = nbd.compose_spec(BASE_PRESET, TEAM, COURSE, LINK, FAIRNESS, TRAIN, EVAL, METHOD,
                        method_preset=METHOD_PRESET, custom_conditions=CUSTOM_CONDITIONS)
OUT_DIR = nbc.output_dir(OUT_SUBDIR, root=ROOT)   # 경로만 정한다(아직 만들지 않음)
display(Markdown(SPEC.describe(markdown=True)))
display(Markdown(nbc.table(nbc.switch_report(globals()))))
print("spec_sha256:", SPEC.spec_sha256())
print("출력 폴더(아직 만들지 않음):", OUT_DIR)
""")

md("nb10-sec2-read", """
**결과를 읽는 법.** 요약표의 '공정성 점검'이 `통과`면 이 spec 하나는 계약을 지킨다(행렬 단위 점검은 6절). 위 셀에서
`SpecError`가 나면 메시지의 경로 이름과 '가까운 후보'를 보고 오타를 고친다. `SpecTypeError`는 값의 타입이 틀린 것이다
(목록 필드에 문자열 하나를 넣는 경우가 흔하다: `["wifi5_office"]`처럼 목록으로 넣는다). 스위치 표의 '규약'이 `부적합`이면
`True`/`False`가 아닌 값을 넣은 것이다.
""")

# ============================================================================================ 3. 시험 코스
md("nb10-sec3", """
## 3. 시험 코스 미리보기

지도 스위트 `scale_suite_v2_20261118`은 16대 프로필(160 x 240칸, 0.4 m/칸)이다. 통계는 스위트를 만들 때 계산한
`suite_stats.json` 값이며 에피소드 결과가 아니다. 보류 집합은 기본으로 통계도 숨기고(`SHOW_HELDOUT_PREVIEW=False`),
켜더라도 통계만 보이고 지도 그림은 그리지 않는다.

`test_arena`(F5, 2026-11-19 추가)는 Arena NUS 시뮬레이터 건물 3장의 **보조 산업 OOD** 보류 집합이다(노트북 06의
`test_industrial_sim`과 같은 파일, `catalog_arena.json`). 지도 크기가 지도마다 다르고(375x375, 500x500, 625x625칸) 학습 지도와
달라 학습 분포와 직접 비교되지 않는다. 주 시험이 아니며 동결 기록이 있어야 평가한다. 아래 표는 카탈로그 값만 쓴다(지도 그림 없음).
""")

code("nb10-course-stats", """
# 이 셀이 하는 일: 지도 스위트 위치를 정하고 집합별·가족별 통계표를 보인다.
# 바꿔도 되는 값: 2절의 COURSE, SHOW_HELDOUT_PREVIEW.
# 실행 시간 대략: 1초.
from sim2d_gen3.experiment import resolve_suite_dir
from sim2d_gen3.map_suite import load_suite_catalog

SUITE_DIR, SUITE_SOURCE = resolve_suite_dir(SPEC)
CATALOG = load_suite_catalog(SUITE_DIR)
STATS = nbd.load_suite_stats(SUITE_DIR)
OPEN_SETS = list(dict.fromkeys([SPEC.course.train_set, SPEC.course.select_set,
                                *[s for s in SPEC.course.eval_sets if s not in nbd.HELD_OUT_SETS]]))
print(f"지도 스위트: {SUITE_DIR} (출처 {SUITE_SOURCE})")
display(Markdown(nbc.table(nbd.course_stats_rows(STATS, OPEN_SETS))))
display(Markdown(nbc.table(nbd.family_stats_rows(STATS, OPEN_SETS))))
if SHOW_HELDOUT_PREVIEW:
    display(Markdown("**보류 집합 통계(지도 그림 없음, 생성 때 계산한 값)**"))
    display(Markdown(nbc.table(nbd.course_stats_rows(STATS, nbd.HELD_OUT_SETS))))
else:
    print("보류 집합 통계는 숨김(SHOW_HELDOUT_PREVIEW=False)")
""")

code("nb10-course-gallery", """
# 이 셀이 하는 일: 학습·선택 집합의 가족별 지도 그림(보류 집합은 그리지 않는다).
# 바꿔도 되는 값: 2절의 GALLERY_PER_FAMILY.
# 실행 시간 대략: 1~3초.
fig = nbd.gallery_figure(CATALOG, [s for s in OPEN_SETS if s not in nbd.HELD_OUT_SETS], per_family=GALLERY_PER_FAMILY)
plt.show()
""")

code("nb10-course-dist", """
# 이 셀이 하는 일: 학습 분포 대 선택(·보류) 분포의 자유 비율, 평균 경로 길이, 최소 통로 폭 비교 그림.
# 바꿔도 되는 값: 2절의 SHOW_HELDOUT_PREVIEW(켜면 보류 집합 통계 분포를 겹쳐 그린다. 지도 그림은 아님).
# 실행 시간 대략: 1초.
_sets = OPEN_SETS + (list(nbd.HELD_OUT_SETS) if SHOW_HELDOUT_PREVIEW else [])
fig = nbd.distribution_figure(STATS, _sets)
plt.show()
""")

code("nb10-course-external", """
# 이 셀이 하는 일: 외부 집합(test_external, 보조 시험)의 한계를 숨기지 않고 표로 보인다(생성 때 통계, 평가 결과 아님).
# 바꿔도 되는 값: 없음.
# 실행 시간 대략: 1초 미만.
display(Markdown(nbc.table(nbd.external_limits_rows(STATS, CATALOG))))
""")

code("nb10-course-arena", """
# 이 셀이 하는 일: Arena 산업 OOD 보조 집합(test_arena)의 지도 크기, 자유 비율, 해상도 근거, 로봇 1대당 자유 면적을 학습 집합 중앙값과 나란히 보인다.
# 바꿔도 되는 값: 2절의 TEAM(로봇 1대당 면적의 팀 크기).
# 실행 시간 대략: 1초 미만.
# 카탈로그 값만 쓰며 지도 그림과 평가 결과는 없다. 한계 문구를 함께 보인다.
display(Markdown("> " + nbd.ARENA_NOTICE))
display(Markdown(nbc.table(nbd.arena_limits_rows(SUITE_DIR, team_size=SPEC.team.n_robots))))
""")

code("nb10-course-density", """
# 이 셀이 하는 일: 팀 크기를 바꾸면 지도 면적이 아니라 로봇 밀도가 바뀐다는 것을 1대당 자유 면적으로 보인다.
# 바꿔도 되는 값: 2절의 PREVIEW_TEAM_SIZES, TEAM.
# 실행 시간 대략: 1초 미만.
_sizes = sorted(set(PREVIEW_TEAM_SIZES) | {SPEC.team.n_robots})
display(Markdown(nbc.table(nbd.density_rows(STATS, _sizes, set_name=SPEC.course.train_set,
                                            suite_team=SPEC.team.suite_team_profile))))
""")

md("nb10-sec3-read", """
**결과를 읽는 법.** 학습(`train_v2`)과 선택(`val_v2`)의 자유 비율·경로 길이 분포가 겹치면 정상이다(같은 생성기, 다른 시드).
외부 집합 표의 자유 비율 0.045, 통로 폭 1칸은 결함이 아니라 변환 규칙의 결과이며 결과 보고에 함께 적어야 한다.
밀도 표에서 32대는 1대당 면적이 16대의 절반이다. 팀 크기를 바꾼 결과는 "같은 건물, 더 붐비는 팀"으로 읽는다.
`지도 스위트` 출처가 `MA_SLAM_LARGE_MAP_ROOT`이고 경로가 v1 폴더면 이상 신호다(그 환경변수를 지운다).
Arena 표에서 로봇 1대당 자유 면적이 학습 지도 중앙값보다 작거나(com1) 훨씬 크면(com2, com3) 같은 16대라도 밀도가 다르다는
뜻이다. 큰 지도는 지평 1200 안에 95%에 닿지 못할 수 있으므로 이 집합의 결과는 항상 검열 비율과 함께 읽는다.
""")

# ============================================================================================ 4. 통신 설계
md("nb10-sec4", """
## 4. 통신 설계 미리보기

(a) 프로필 파라미터와 근거 구분, (b) 거리·벽 수에 따른 SNR·속도·오류율 곡선, (c) 선택한 지도 위 t=0 연결 그래프,
(d) 규약 비교 시나리오, (e) 인코딩 바이트, (f) 열화 사다리와 2x2 일반화 배정. 모두 합성 링크 모형의 성질이다.
""")

code("nb10-link-profiles", """
# 이 셀이 하는 일: (a) 프로필별 전체 파라미터와 근거 구분(문헌 값 / 임의 선택 / 분류 표기 없음), 측정 여부.
# 바꿔도 되는 값: 없음(프로필 값은 sim2d_gen3/link_profiles.py, 근거는 파라미터 시트).
# 실행 시간 대략: 1초 미만.
display(Markdown(nbc.table(nbd.profile_rows())))
""")

code("nb10-link-curves", """
# 이 셀이 하는 일: (b) 열린 공간과 벽 1~3겹에서 거리별 평균 SNR, 선택 속도, 기준 프레임 오류율(그늘 페이딩 제외).
# 바꿔도 되는 값: 아래 max_distance_m.
# 실행 시간 대략: 2~5초(첫 실행은 numba 컴파일 포함).
fig = nbd.link_curves_figure(nbd.RF_PROFILES, max_distance_m=80.0)
plt.show()
display(Markdown(nbc.table(nbd.max_range_rows(nbd.RF_PROFILES))))
""")

code("nb10-link-graph", """
# 이 셀이 하는 일: (c) 선택한 지도 한 장에 팀 크기만큼 로봇을 놓았을 때 프로필별 연결 그래프와 성분 수(t=0 스냅샷).
# 바꿔도 되는 값: 2절의 PREVIEW_SET, PREVIEW_MAP_INDEX, PREVIEW_SEED, PREVIEW_TEAM_SIZES.
# 실행 시간 대략: 1~3초.
from sim2d_gen3.map_suite import load_map

if PREVIEW_SET in nbd.HELD_OUT_SETS:
    raise ValueError("PREVIEW_SET은 train_v2 또는 val_v2만 쓴다(보류 집합 지도는 보지 않는다).")
PREVIEW_MAP_ID = CATALOG.ids(PREVIEW_SET)[PREVIEW_MAP_INDEX]
PREVIEW_MAP = load_map(PREVIEW_MAP_ID, catalog=CATALOG, allowed_sets=(PREVIEW_SET,))
_pos = nbd.sample_positions(PREVIEW_MAP.spawn_mask, SPEC.team.n_robots, PREVIEW_SEED)
fig = nbd.connectivity_figure(PREVIEW_MAP.gt_map, _pos, nbd.RF_PROFILES, seed=PREVIEW_SEED)
plt.show()
_rows = []
for _n in sorted(set(PREVIEW_TEAM_SIZES) | {SPEC.team.n_robots}):
    _p = nbd.sample_positions(PREVIEW_MAP.spawn_mask, _n, PREVIEW_SEED)
    for _prof in nbd.RF_PROFILES:
        _s = nbd.connectivity_snapshot(PREVIEW_MAP.gt_map, _p, _prof, seed=PREVIEW_SEED)
        _rows.append({"팀 크기": _n, "프로필": _prof, "성분 수": _s["n_components"], "고립 로봇": _s["isolated"],
                      "평균 이웃 수": round(_s["mean_degree"], 2), "연결 쌍": _s["connected_pairs"]})
print("지도:", PREVIEW_MAP_ID)
display(Markdown(nbc.table(_rows)))
""")

code("nb10-link-protocols", """
# 이 셀이 하는 일: (d) 손실이 있는 한 링크 위에서 같은 지도 변화분 10개(각 300칸)를 규약 4종으로 보낸 결과.
# 바꿔도 되는 값: 아래 per_values, rate_bps, n_messages, cells_per_message.
# 실행 시간 대략: 1~2초(RealisticTransport 직접 호출, 에피소드 아님).
#   첫 표는 프로필 기본(링크 재전송 7회), 둘째 표는 링크 재전송을 끈 경우(종단 재전송의 효과가 드러난다).
PROTO_ROWS = nbd.protocol_scenario(per_values=(0.0, 0.1, 0.3), rate_bps=2e6, n_messages=10, cells_per_message=300)
display(Markdown(nbc.table(PROTO_ROWS)))
fig = nbd.protocol_scenario_figure(PROTO_ROWS)
plt.show()
PROTO_ROWS_NO_LINK_ARQ = nbd.protocol_scenario(per_values=(0.3,), link_retries=0)
display(Markdown("**링크 계층 재전송을 끈 경우(max_link_retries=0, 오류율 0.3)**"))
display(Markdown(nbc.table(PROTO_ROWS_NO_LINK_ARQ)))
""")

code("nb10-link-encoding", """
# 이 셀이 하는 일: (e) 같은 지도 변화분의 json 대 compact 부호화 바이트(봉투 포함)와 복원 일치.
# 바꿔도 되는 값: 아래 cells_list.
# 실행 시간 대략: 1초 미만.
display(Markdown(nbc.table(nbd.encoding_rows(cells_list=(10, 100, 300, 1000)))))
""")

code("nb10-link-ladder", """
# 이 셀이 하는 일: (f) 평가 조건(열화 사다리) 표와 classify_condition으로 본 2x2 일반화 배정 그림.
# 바꿔도 되는 값: 2절의 LINK(학습 프로필·규약, 평가 조건), CUSTOM_CONDITIONS, METHOD(모듈 옵션).
# 실행 시간 대략: 1초.
#   spec 전체(SPEC)를 넘겨 모듈 옵션(method.module_options.link_randomizer)까지 반영한 실제 학습 분포로 분류한다(F2 연계).
_dist = nbd.training_distribution(SPEC)
print("실제 학습 분포:", _dist["profiles"], "/", _dist["protocols"], "(출처:", _dist["source"] + ")")
display(Markdown(nbc.table(nbd.ladder_rows(SPEC))))
fig = nbd.generalization_figure(SPEC)
plt.show()
""")

md("nb10-sec4-read", """
**결과를 읽는 법.** (b) 곡선은 거리가 멀수록, 벽이 많을수록 SNR이 낮아지고 속도가 계단처럼 떨어져야 정상이다. 최대 거리
표의 값은 그늘 페이딩을 뺀 평균이므로 실제 에피소드의 연결은 이보다 들쭉날쭉하다. (c)에서 `cluttered_degraded`는 성분이
많고 `sub_ghz_lowrate`는 대개 하나로 이어진다(속도는 매우 낮다). (d)에서 `unreliable`은 오류율이 오르면 전달률이 떨어지고,
링크 재전송이 있으면 `hop_arq_only`와 종단 확인 규약의 전달률은 비슷하며 차이는 공중 바이트와 지연에서 난다. 링크 재전송을
끄면 `hop_arq_only`는 `unreliable`과 같아진다(손실을 복구할 수단이 없다). (e)의 compact는 칸당 약 3바이트로 json의 약
30%다. (f)의 네 색 칸이 모두 하나 이상의 평가 조건을 가져야 2x2를 보고할 수 있다. 칸이 비면 `LINK`의 평가 조건을 늘린다.
(f)의 분류 기준은 `link.train_*`가 아니라 **실제 학습 분포**다. 학습 분포 모듈 `link_randomizer`의 모듈 옵션에 프로필·규약이
있으면 그것이 기준이다(출처가 위 줄에 찍힌다).
""")

# ============================================================================================ 5. 방법 모듈
md("nb10-sec5", """
## 5. 방법 모듈 목록

논문 핵심 아이디어 하나가 모듈 하나다. 정보 등급은 `self`(자기 관측만), `heuristic_guided`(비학습 계획기의 출력을 입력·
사전·감독으로 받음), `train_privileged`(학습 때만 정답 정보)다. 구현 상태 `planned`는 아직 학습·평가할 수 없다는 뜻이다.
""")

code("nb10-modules", """
# 이 셀이 하는 일: 레지스트리 표(ID, 핵심 아이디어, 슬롯, 정보 등급, 구현 상태)와 선택한 조립의 점검.
# 바꿔도 되는 값: 2절의 METHOD_PRESET, METHOD.
# 실행 시간 대략: 1초 미만.
display(Markdown(nbc.table(nbd.module_rows())))
ASSEMBLY = nbd.assembly_check(SPEC)
display(Markdown("**선택한 조립**"))
display(Markdown(nbc.table(ASSEMBLY["rows"])))
print(f"정보 등급: 선언 {ASSEMBLY['declared_info_class']}, 레지스트리 도출 {ASSEMBLY['derived_info_class']}, "
      f"{'일치' if ASSEMBLY['info_class_ok'] else '불일치(F5 오류)'}")
display(Markdown(nbc.table(ASSEMBLY["findings"])))
""")

md("nb10-sec5-read", """
**결과를 읽는 법.** 조립 표의 '등록'이 모두 `예`이고 정보 등급이 `일치`면 정상이다. 점검 표의 `R5` 참고(계획 단계)는
학습기·모듈이 구현되기 전의 정상 상태다. `R3`(요구 불충족)이나 `R4`(충돌)가 `오류`로 보이면 메시지의 고치는 방법대로
모듈을 더하거나 뺀다. `heuristic_guided` arm의 이득은 `self` arm과 섞어 보고하지 않는다(귀속 주의).
""")

# ============================================================================================ 6. 공정성
md("nb10-sec6", """
## 6. 공정성 점검

계약 4절의 F1~F12를 단일 spec과 arm 행렬에 대해 점검한다. 오류는 빨강, 경고는 노랑이다. 단일 spec에서는 arm 사이를
비교하는 항목이 '행렬에서 점검'으로 표시되고, 행렬 점검에서 결과가 나온다.
""")

code("nb10-fairness", """
# 이 셀이 하는 일: SPEC에 validate()를 실행하고 F1~F12 결과와 전체 점검 목록을 보인다.
# 바꿔도 되는 값: 2절의 모든 변수.
# 실행 시간 대략: 1초 미만.
REPORT = SPEC.validate()
display(HTML(nbd.html_table(nbd.fairness_summary(REPORT, single=True, spec=SPEC), "결과")))
display(HTML(nbd.html_table(nbd.finding_rows(REPORT.all()), "등급")))
""")

code("nb10-matrix", """
# 이 셀이 하는 일: 요인 선택기(MATRIX_FACTORS, MATRIX_MODE)로 arm 행렬을 만들고 행렬 단위 공정성을 점검한다.
# 바꿔도 되는 값: 2절의 MATRIX_FACTORS, MATRIX_MODE.
# 실행 시간 대략: 1~2초.
MATRIX = nbd.build_design_matrix(SPEC, MATRIX_FACTORS, MATRIX_MODE)
MATRIX_REPORT = MATRIX.validate()
print(f"arm {len(MATRIX)}개, 공정성 {'통과' if MATRIX_REPORT.ok else '실패'} "
      f"(오류 {len(MATRIX_REPORT.errors)}, 경고 {len(MATRIX_REPORT.warnings)})")
if MATRIX.dropped_duplicates:
    print("내용이 같아 빠진 arm:", MATRIX.dropped_duplicates)
display(HTML(nbd.html_table(nbd.fairness_summary(MATRIX_REPORT, single=False, spec=SPEC), "결과")))
_problems = [f for f in MATRIX_REPORT.all() if f.severity in ("error", "warning")]
if _problems:
    display(HTML(nbd.html_table(nbd.finding_rows(_problems), "등급")))
display(Markdown("**arm 표**"))
display(Markdown(nbc.table(MATRIX.rows())))
display(Markdown("**arm 사이에 다른 필드만**"))
display(Markdown(nbc.table(nbd.matrix_diff_rows(MATRIX))))
""")

md("nb10-sec6-read", """
**결과를 읽는 법.** 행렬 결과가 `통과`이고 빨간 행이 없으면 학습으로 넘어갈 수 있는 설계다. F6이 '학습 뒤 점검'인 것은
정상이다(파라미터 수는 학습기 구현 뒤에 안다). 흔한 오류: F2(한 arm만 학습 예산이 다름, 학습량 요인은
`budget_factor_tag` 필요), F3(평가 필드를 요인에 넣음), F8(열화 강건 arm에 `b0_degradation_matched`가 없음),
F10(`test_*`를 평가 집합에 넣음). 'arm 사이에 다른 필드' 표에 의도하지 않은 필드가 보이면 요인 설정을 다시 본다.
""")

# ============================================================================================ 7. 기준선 미리보기
md("nb10-sec7", """
## 7. 기준선 미리보기(선택)

**이것은 성능 비교가 아니라 환경·기준선 동작 확인이다.** 지도 한 장, 작은 팀, 짧은 지평에서 R0, R0b, R1, R2, R3를
`Gen3Env`로 돌려 탐색률이 늘어나는지와 행동 마스크 위반이 0인지만 본다. 기본은 꺼져 있다(`RUN_BASELINE_PREVIEW=False`).
저장본이 있으면 다시 돌리지 않고 읽는다. 켜면 첫 실행은 numba 컴파일 때문에 수십 초에서 몇 분이 걸릴 수 있다.
""")

code("nb10-baseline-preview", """
# 이 셀이 하는 일: (켰을 때만) 비학습 기준선을 짧게 돌려 탐색률 곡선과 마스크 위반 수를 보인다. 저장본이 있으면 읽는다.
# 바꿔도 되는 값: 2절의 BASELINE_PREVIEW, PREVIEW_SET, PREVIEW_MAP_INDEX, PREVIEW_SEED, RUN_/RERUN_BASELINE_PREVIEW.
# 실행 시간 대략: 꺼져 있으면 0초, 켜면 수십 초~수 분(CPU, 에피소드 실행).
import hashlib, json as _json
_bp = dict(BASELINE_PREVIEW, map_id=CATALOG.ids(PREVIEW_SET)[PREVIEW_MAP_INDEX], split=PREVIEW_SET, seed=PREVIEW_SEED)
_key = hashlib.sha256(_json.dumps(_bp, sort_keys=True).encode("utf-8")).hexdigest()[:12]
BASELINE_PREVIEW_PATH = nbc.safe_join(OUT_DIR, "previews", f"baseline_preview_{_key}.json")
BASELINE_PREVIEW_RESULT = nbc.read_cached(
    BASELINE_PREVIEW_PATH,
    lambda: nbd.baseline_preview(ROOT, _bp["map_id"], n_robots=_bp["n_robots"], policies=_bp["policies"],
                                 max_decisions=_bp["max_decisions"], seed=_bp["seed"], split=_bp["split"],
                                 condition=_bp["condition"], custom_conditions=SPEC.link.custom_conditions),
    rerun=RERUN_BASELINE_PREVIEW, build=RUN_BASELINE_PREVIEW)
if BASELINE_PREVIEW_RESULT is None:
    print("저장된 미리보기가 없고 RUN_BASELINE_PREVIEW=False라 실행하지 않았다:", BASELINE_PREVIEW_PATH)
else:
    print("미리보기 결과:", BASELINE_PREVIEW_PATH)
    display(Markdown("**성능 비교가 아님: 환경·기준선 동작 확인**"))
    display(Markdown(nbc.table(nbd.baseline_preview_rows(BASELINE_PREVIEW_RESULT))))
    fig = nbd.baseline_preview_figure(BASELINE_PREVIEW_RESULT)
    plt.show()
""", tag=HEAVY)

md("nb10-sec7-read", """
**결과를 읽는 법.** 모든 기준선의 탐색률이 결정이 지날수록 늘고 '마스크 위반'이 0이면 환경과 기준선이 정상으로 연결된
것이다. 위반이 0보다 크면 기준선이 마스크 밖 목표를 고른 것이므로 결과를 쓰지 말고 보고한다. 기준선 사이의 탐색률 차이는
지도 1장, 시드 1개의 값이라 성능 순위로 읽지 않는다.
""")

# ============================================================================================ 8. 예산
md("nb10-sec8", """
## 8. 학습·평가 예산 계획표

학습 예산은 환경 **결정 수**(`train.total_decisions`)로 정의하며 모든 arm이 같다(F2). 처리량을 재기 전에는 `None`이고
임의 값을 만들지 않는다. 처리량은 측정 도구 `sim2d_gen3.learn.bench`(인자 `--spec`, `--decisions`, `--robots`, `--with-update`,
`--device`, `--out`)로 잰다. 노트북 11의 4절이 이 도구를 작게 한 번 돌린다. **이 노트북은 명령을 보여 주기만 하고 실행하지 않는다.**
2026-11-19 J1a에서 이 도구로 실제 규모(16대, GPU) B0의 처리량을 한 번 쟀고, 그 값으로 정한 파일럿 예산(20,000결정)은 복사본
실행에만 쓰였다(`docs/research/proposal/20261119_real_scale_notes.md`). 저장소 행렬의 예산은 사용자가 정하기 전까지 `None`이다.

<div style="border:3px solid #a33; padding:10px; margin:6px 0;">
<b>경고(검정력). 학습 시드 5개, 지도 100개의 구별력은 학습 시드 사이 변동에 크게 좌우된다.</b> 사전등록 전에 개발 자료(검증 집합)로
학습 시드 사이 변동을 추정하고 필요하면 학습 시드를 늘린다(학습 예산이 시드 수에 비례해 는다). 근거: 감사 X4b 5절의 <b>합성 조건부
추정</b>(정책을 실행하지 않고 지도 100개 x 학습 시드 5개의 상대 D95를 만든 계산, 지도효과 표준편차 0.10, 배치 변동·검열 없음)에서 학습
시드효과 표준편차가 0.05면 10% 단축을 98%, 0.15면 44%의 비율로 구별했다. <b>이 수치는 실제 실험의 검정력 보장이 아니다.</b>
</div>
""")

code("nb10-budget", """
# 이 셀이 하는 일: arm별 학습 예산 표지와 평가 규모(지도 x 조건 x 지평), 처리량 측정 명령 미리보기, 학습기 파일 상태.
# 바꿔도 되는 값: 2절의 TRAIN, EVAL, COURSE.
# 실행 시간 대략: 1초 미만.
SET_COUNTS = nbd.eval_set_counts(CATALOG, SPEC.course.eval_sets, SPEC.course.families, SPEC.course.max_maps)
display(Markdown(nbc.table(nbd.budget_rows(MATRIX, SET_COUNTS))))
display(Markdown(nbc.table(nbd.learner_status(ROOT))))
_bench = ROOT / "sim2d_gen3" / "learn" / "bench.py"
print("처리량 측정 명령 미리보기(실행하지 않음, 노트북 11 4절이 같은 도구를 쓴다):")
print("  " + nbd.bench_command(str(nbc.safe_join(OUT_DIR, "arms", "<arm>.json"))))
print("  상태:", "도구 있음" if _bench.is_file() else "도구 준비 중(sim2d_gen3/learn/bench.py 없음)")
""")

md("nb10-sec8-read", """
**결과를 읽는 법.** '예산 종류'는 `ppo`(PPO만), `bc_plus_ppo`(BC 뒤 PPO), `bc_only`(BC만, PPO 없음)이고 '예산 계산'은
`train.budget_accounting`(기본 `total_including_bc`: BC 결정도 총 예산에 넣는다)이다. '실제 총 환경 결정(BC 포함)'은
`experiment.budget.effective_decisions(spec)`가 BC 결정과 PPO 업데이트 올림을 반영해 계산한 값이며 노트북에서 따로 계산하지 않는다.
`bc_only` arm은 PPO arm과 같은 예산 비교에 넣지 않는다(F2). '학습 결정 수'가 모두 `미정`이면 지금 단계에서는 정상이다. 처리량을 잰 뒤 2절 `TRAIN`의
`train.total_decisions`에 같은 값을 넣고 다시 실행하면 모든 학습 arm에 같은 숫자가 보여야 한다(학습량 요인 arm만 배수).
평가 최대 결정 수는 지평까지 모두 쓴다고 가정한 상한이다.
""")

# ============================================================================================ 9. 저장
md("nb10-sec9", """
## 9. 저장과 내보내기

`SAVE_MATRIX=True`일 때만 출력 폴더(`OUT_DIR`)에 `matrix.json`, `arms/<arm>_<해시8>.json`, `PREREG_DRAFT.md`,
`fairness_report.json`을 쓴다. 같은 폴더에 `matrix.json`이 있으면 `SAVE_OVERWRITE=True`가 아닌 한 거부한다.
**동결(FROZEN 기록)은 사용자만 한다.** 이 노트북은 동결 기록 파일을 만들지 않는다. 초안을 검토하고 성능 목표 수치를
R0/R2 재측정 뒤 확정한 다음, 사용자가 동결 기록을 따로 만든다.
""")

code("nb10-save", """
# 이 셀이 하는 일: 사전등록 초안을 만들어 앞부분을 보여 주고, SAVE_MATRIX=True면 행렬·arm spec·초안을 OUT_DIR에 쓴다.
# 바꿔도 되는 값: 2절의 SAVE_MATRIX, SAVE_OVERWRITE, OUT_SUBDIR.
# 실행 시간 대략: 1초.
import datetime as _dt
PREREG_TEXT = nbd.prereg_draft(MATRIX, MATRIX_REPORT, SPEC, created=_dt.datetime.now().isoformat(timespec="seconds"))
display(Markdown("\\n".join(PREREG_TEXT.splitlines()[:40]) + "\\n\\n(초안 앞부분만 표시)"))
if SAVE_MATRIX:
    if not MATRIX_REPORT.ok:
        raise ValueError("행렬 공정성 점검에 오류가 있어 저장하지 않는다. 6절의 빨간 행을 먼저 고친다.")
    WRITTEN = nbd.export_design(MATRIX, OUT_DIR, PREREG_TEXT, report=MATRIX_REPORT, overwrite=SAVE_OVERWRITE)
    print(f"{len(WRITTEN)}개 파일을 썼다:")
    for _p in WRITTEN:
        print("  ", _p)
else:
    print("SAVE_MATRIX=False: 아무 파일도 쓰지 않았다. 저장하려면 2절에서 SAVE_MATRIX=True로 바꾼다. 위치:", OUT_DIR)
""")

md("nb10-sec9-read", """
**결과를 읽는 법.** 저장 뒤에는 쓴 파일 목록이 나온다. arm 파일 이름 끝의 8자리는 spec 해시이며 노트북 11이 이 파일을
읽는다. 초안의 '성능 목표'에 `미동결`이 보이는 것이 정상이다. "이미 있다" 오류는 덮어쓰기 방지이며, 새 설계라면
`OUT_SUBDIR`를 바꾼다.
""")

# ============================================================================================ 10. 다음 단계
md("nb10-sec10", """
## 10. 다음 단계 안내

1. 이 노트북에서 행렬을 저장한다(`SAVE_MATRIX=True`).
2. 사전등록 초안을 검토하고 사용자가 동결한다(성능 목표 수치는 R0/R2 재측정 뒤 확정).
3. 처리량을 재고(8절 명령) `train.total_decisions`를 정한 뒤 행렬을 새 해시로 다시 저장한다.
4. **노트북 11**(`11_gen2_train.ipynb`)에서 arm별 학습을 독립 프로세스로 시작하고 감시한다.
5. **노트북 12**(`12_gen2_simulate.ipynb`)에서 arm별 에피소드를 같은 시드로 나란히 재생한다.
6. **노트북 13**(`13_gen2_benchmark.ipynb`)에서 짝 비교, 열화 사다리, 2x2 일반화, 정보 등급별 결과를 본다.

지금 막혀 있는 것은 아래 셀이 보여 준다(학습기 파일과 모듈 구현 상태).
""")

code("nb10-next", """
# 이 셀이 하는 일: 학습기 구현 상태(파일 존재만 확인, 임포트하지 않음)와 구현되지 않은 모듈 목록.
# 바꿔도 되는 값: 없음.
# 실행 시간 대략: 1초 미만.
display(Markdown(nbc.table(nbd.learner_status(ROOT))))
_pending = [r for r in nbd.module_rows() if r["구현 상태"] != "implemented"]
print(f"구현 대기 모듈 {len(_pending)}개:", ", ".join(r["이름"] for r in _pending))
""")

md("nb10-sec10-read", """
**결과를 읽는 법.** `run.py`, `bench.py`가 '도구 준비 중'이면 학습을 아직 시작할 수 없다(작업 T 진행 중). 구현 대기
모듈이 선택한 arm에 들어 있으면 그 arm은 학습기·모듈 구현 뒤에만 노트북 11에서 돌릴 수 있다.
""")

# ============================================================================================ 11. 저장된 결과 보기(역할 노트북 전용)
md("view-md", """
### 11. 저장된 결과 보기

이 소절은 계산하지 않고 이미 저장된 설계 결과만 읽는다. 출력 폴더(프로젝트 루트 기준 `outputs/gen3/`, 환경변수 `MA_SLAM_GEN3_OUT`으로 돌릴 수 있다)
아래의 `design_*/matrix.json`을 찾아 arm 표와 공정성 판정을 보인다. 결과가 없으면 무엇을 켜면 되는지 안내만 하고 아무것도 만들지 않는다.
설계 결과를 만들어 저장하는 셀은 9소절이며 `SAVE_MATRIX`를 켰을 때만 쓴다.
""", scope="role")

code("view", """
# 이 셀이 하는 일: 저장된 결과 보기. 출력 폴더 아래의 설계 결과(design_*/matrix.json)를 찾아 arm 표와 공정성 판정을 보인다(계산하지 않음).
# 바꿔도 되는 값: VIEW_SUBDIR(보고 싶은 설계 폴더의 상대 경로, None이면 찾은 것 전부), VIEW_MAX_FOLDERS.
# 실행 시간 대략: 1초 미만(파일 읽기만).
import json

from scripts.governance.lib_results import access_result

VIEW_SUBDIR = None                # 예: "design_10", "real_scale_20261119/design_real_scale". None이면 design_* 전부
VIEW_MAX_FOLDERS = 5              # 한 번에 보일 설계 폴더 수 상한

VIEW_ROOT = nbc.output_root(ROOT)                      # MA_SLAM_GEN3_OUT, 없으면 프로젝트 루트 기준 outputs/gen3
try:
    print("결과 폴더(프로젝트 루트 기준):", VIEW_ROOT.relative_to(ROOT).as_posix())
except ValueError:
    print("결과 폴더: MA_SLAM_GEN3_OUT으로 돌린 폴더")
if VIEW_SUBDIR:
    VIEW_TARGETS = [VIEW_SUBDIR.strip("/") + "/matrix.json"]
else:
    VIEW_TARGETS = sorted({p.relative_to(VIEW_ROOT).as_posix() for pat in ("design_*/matrix.json", "*/design_*/matrix.json")
                           for p in (VIEW_ROOT.glob(pat) if VIEW_ROOT.is_dir() else [])})
    VIEW_TARGETS = VIEW_TARGETS or [globals().get("OUT_SUBDIR", "design_10") + "/matrix.json"]   # 없으면 2소절의 저장 위치를 안내한다


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


for _rel in VIEW_TARGETS[:VIEW_MAX_FOLDERS]:
    _matrix, _state = access_result(VIEW_ROOT, _rel, read=_read_json, label="설계 행렬(9소절 SAVE_MATRIX=True로 저장)")
    if _matrix is None:
        display(Markdown(_state.message))
        continue
    _fair, _ = access_result(VIEW_ROOT, _rel.rsplit("/", 1)[0] + "/fairness_report.json", read=_read_json)
    _arms, _factors = _matrix.get("arms", []), _matrix.get("factors", [])
    _verdict = "확인하지 못함(fairness_report.json 없음)"
    if _fair is not None:
        _verdict = "통과" if _fair.get("ok") else "실패"
        _verdict += f"(오류 {len(_fair.get('errors', []))}, 경고 {len(_fair.get('warnings', []))})"
    display(Markdown(f"**{_rel}**: arm {len(_arms)}개, 방식 {_matrix.get('mode')}, 공정성 {_verdict}"))
    display(Markdown(nbc.table([{"arm": a.get("label"), "spec 해시(앞 8자)": str(a.get("spec_sha256", "-"))[:8],
                                 "요인": {k: v for k, v in (_factors[i] if i < len(_factors) else {}).items() if k != "_label"}}
                                for i, a in enumerate(_arms)], max_rows=40)))
""", scope="role")

md("view-read", """
**결과를 읽는 법.** 폴더 이름, arm 수, 공정성 판정(`통과` 또는 `실패`와 오류·경고 수)이 보이면 저장된 설계가 있는 것이다. arm 표의 '요인'은 그 arm이
기준 spec과 다르게 둔 값이다. '저장된 결과가 없다' 안내가 보이면 2소절에서 변수를 고르고 9소절에서 `SAVE_MATRIX = True`로 저장한 뒤 이 셀을 다시
실행한다. 이 셀은 파일을 만들지 않는다.
""", scope="role")

# ============================================================================================ 공개 함수 및 역할 노트북(0~5절 통합)
_H2 = re.compile(r"^## ", re.M)


def _demote(text: str) -> str:
    """역할 노트북에서는 ``## N. 제목``이 세대 절 안의 소절이다(``###``)."""
    return _H2.sub("### ", text)


def _nw(text: str) -> str:
    """마크다운 표 첫 번째 열의 줄바꿈을 막는다."""
    return f'<span style="white-space: nowrap;">{text}</span>'


def _legacy_cell(cell_id: str) -> dict:
    for c in _CELLS:
        if c["id"] == cell_id:
            return c
    raise KeyError(cell_id)


def _inject_nowrap(src: str) -> str:
    """역할 노트북 코드 셀의 ``nbc.table(...)``와 ``nbd.html_table(...)`` 호출에 ``nowrap_first=True``를 더한다."""
    import ast

    tree = ast.parse(src)
    lines = src.splitlines(keepends=True)
    offsets = [0]
    for ln in lines:
        offsets.append(offsets[-1] + len(ln))
    inserts = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if not (isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name)):
            continue
        if (fn.value.id, fn.attr) not in {("nbc", "table"), ("nbd", "html_table")}:
            continue
        if any(kw.arg == "nowrap_first" for kw in node.keywords):
            continue
        line_str = lines[node.end_lineno - 1]
        char_col = len(line_str.encode("utf-8")[:node.end_col_offset].decode("utf-8"))
        end_pos = offsets[node.end_lineno - 1] + char_col
        inserts.append(end_pos - 1)
    out = src
    for pos in sorted(set(inserts), reverse=True):
        out = out[:pos] + ", nowrap_first=True" + out[pos:]
    compile(out, "<_inject_nowrap>", "exec")
    return out


_SECTION_REF_REPLACEMENTS = (
    ("# 바꿔도 되는 값: 2절의 ", "# 바꿔도 되는 값: 1.1절의 "),
    ("숫자로 쓴다(8절)", "숫자로 쓴다(4.4절)"),
    ("True면 7절에서", "True면 4.3절에서"),
    ("True면 9절에서", "True면 5.1절에서"),
    ("6절의 빨간 행을 먼저 고친다.", "4.2절의 빨간 행을 먼저 고친다."),
    ("저장하려면 2절에서 SAVE_MATRIX=True로 바꾼다.", "저장하려면 1.1절에서 SAVE_MATRIX=True로 바꾼다."),
)


def _update_section_refs(src: str) -> str:
    """역할 노트북 통합 절 번호(0~5절 + 하위 번호 X.Y)에 맞춰 코드 셀 주석·안내 문구의 절 참조를 갱신한다."""
    out = src
    for old, new in _SECTION_REF_REPLACEMENTS:
        out = out.replace(old, new)
    return out


def _role_md(cell_id: str, text: str) -> dict:
    return {"cell_type": "markdown", "id": cell_id, "source": textwrap.dedent(text).strip("\n"), "tags": []}


def _role_code(cell_id: str, text: str, tag: str = LIGHT) -> dict:
    """역할 노트북에만 있는 새 코드 셀(옛 노트북 10에는 없다)."""
    return {"cell_type": "code", "id": cell_id, "source": textwrap.dedent(text).strip("\n"), "tags": [tag]}


def _role_legacy_code(cell_id: str) -> dict:
    c = _legacy_cell(cell_id)
    return {"cell_type": "code", "id": cell_id, "source": _update_section_refs(_inject_nowrap(c["source"])), "tags": list(c["tags"])}


def _build_role_cells() -> list:
    """역할 노트북 ``00_setup.ipynb`` Generation 3 절(교집합 통합 0~5절 + 하위 번호 X.Y).
    조립기가 세대 절을 ``# Generation 3``으로 올리면서 아래 ``###``/``####`` 제목을 ``##``/``###``으로 1단계 승격한다."""
    return [
        # ------------------------------------------------------------------------------------ 절 소개
        _role_md("intro", f"""
        **Generation 3: 실험 설계**
        - 이 절은 옛 노트북 10(`10_gen2_experiment_design.ipynb`)의 Generation 3 실험 설계 절을 교집합 기준 **0~5절**과 명시적 하위 번호로 통합한 구성이다.
        - 6절(기존 지도 공유 방법 기준선)과 7절(Linux 복제본 실행 안내)은 통신 규약 연구(S2, S1, S3)를 위해 더한 절이다.
        - 로봇 수, 시험 코스, 통신 설계·제약, 방법 모듈 조립, 공정성 계약을 `1.1` 핵심 셀에서 변수로 정하고, 검증·미리보기 뒤 arm 행렬과 사전등록 초안을 저장한다.
        - 학습은 `01_train`의 Generation 3 절에서 수행하며, 결과는 프로젝트 루트 기준 `outputs/gen3/`(또는 `MA_SLAM_GEN3_OUT`)에 저장된다.

        **옛 노트북 번호와 역할 노트북의 대응**
        - 이 절의 본문이 말하는 "노트북 11~13"은 아래 대응표로, "N절" 표기는 이 Generation 3 절 안의 소절 번호(`## N.`)로 읽는다.

        | 옛 노트북 | 역할 노트북 | 하는 일 |
        | :--- | :--- | :--- |
        | {_nw("10")} | `00_setup` | 실험 설계: 변수 선택, 미리보기, arm 행렬 |
        | {_nw("11")} | `01_train` | 학습: arm별 독립 프로세스 시작, 감시, 중단·재개, 모델 카드 |
        | {_nw("12")} | `05_mockup` | 모델별 시뮬레이션: 같은 시드 재생, 애니메이션, 장면 진단 |
        | {_nw("13")} | `04_benchmark` | 모델별 벤치마크: 같은 조건 평가, 짝 비교, 열화 사다리, 목표 판정 |
        """),

        # ------------------------------------------------------------------------------------ 0. 개요 및 실행 환경
        _role_md("nb10-sec0", f"""
        ### 0. 개요 및 실행 환경

        #### 0.1 고지 및 노트북 간 연결

        <div style="border:3px solid #444; padding:12px; margin:8px 0;">
          <b>고지. 합성 링크 기반 모형 및 보류 시험 집합 제한</b>
          <ul style="margin:6px 0 0 0;">
            <li>통신 링크는 문헌의 표준 모형(로그 거리 경로 손실, 다중 벽 감쇠, 로그 정규 그늘 페이딩, SNR 기반 속도 선택)으로 만든 <b>"실제와 비슷하게 설계한 합성 링크"</b>이며 측정으로 보정되지 않았다.</li>
            <li>곡선, 연결 그래프, 규약 비교는 모형의 성질을 보여 줄 뿐 실측값이 아니며, 결과에서 실측 일반화를 주장하지 않는다.</li>
            <li>보류 시험 집합(<code>test_id</code>, <code>test_family</code>, <code>test_external</code>, <code>test_arena</code>)은 사용자가 사전등록을 동결하기 전에는 지도 그림을 보지 않고 평가하지 않는다.</li>
          </ul>
        </div>

        | 노트북 | 하는 일 | 이 노트북에서 넘겨받는 것 |
        | :--- | :--- | :--- |
        | {_nw("**00_setup (10)**")} | 변수 선택, 검증, 미리보기, arm 행렬·사전등록 초안 저장 | - |
        | {_nw("**01_train (11)**")} | arm별 학습 시작 셀과 감시 셀(독립 프로세스) | `OUT_DIR/matrix.json`, `OUT_DIR/arms/*.json` |
        | {_nw("**05_mockup (12)**")} | arm(모델)별 에피소드 재생, 같은 시드 나란히 비교 | 같은 arm 파일과 학습 결과 |
        | {_nw("**04_benchmark (13)**")} | arm별 벤치마크, 짝 비교, 열화 사다리, 2x2 일반화, 목표 판정 | `PREREG_DRAFT.md`(사용자 동결 뒤) |
        """),

        _role_md("nb10-sec0-order", f"""
        #### 0.2 진행 순서

        | 절 | 내용 | 실행 스위치 | 실행 시간 대략 |
        | :--- | :--- | :--- | :--- |
        | {_nw("**0**")} | **개요 및 실행 환경**: 고지·연결(0.1), 진행 순서(0.2), Generation 3 도구 점검(0.3) | 읽기 전용 | 1~3초 |
        | {_nw("**1**")} | **실험 변수 및 방법 모듈 설계**: 핵심 변수 선택(1.1), 방법 모듈 목록·조립 점검(1.2) | 스위치 정의 | 1~2초 |
        | {_nw("**2**")} | **시험 코스 및 지도 데이터 검증**: 통계표(2.1), 갤러리(2.2), 분포(2.3), 외부 한계(2.4), Arena 한계(2.5), 밀도(2.6) | `SHOW_HELDOUT_PREVIEW` | 2~5초 |
        | {_nw("**3**")} | **통신 설계 및 링크·규약 검증**: 프로필(3.1), 곡선(3.2), 연결 그래프(3.3), 규약 비교(3.4), 부호화(3.5), 사다리·2x2(3.6) | 읽기 전용 | 3~10초 |
        | {_nw("**4**")} | **공정성 검증, 동작 확인 및 예산 계획**: 단일 공정성(4.1), 행렬 공정성(4.2), 기준선 미리보기(4.3), 예산 계획표(4.4) | `RUN_BASELINE_PREVIEW` | 꺼짐 2~4초 / 켜면 수십 초~수 분 |
        | {_nw("**5**")} | **설계 저장, 결과 조회 및 다음 단계**: 행렬·초안 저장(5.1), 다음 단계·구현 상태(5.2), 저장된 결과 보기(5.3) | `SAVE_MATRIX`, `SAVE_OVERWRITE` | 1~2초 |
        | {_nw("**6**")} | **기존 지도 공유 방법 기준선 (S2)**: 메커니즘과 원문 근거(6.1), 팔 설정과 조정 격자(6.2), 옵션 스키마와 팔 식별자 확인(6.3) | 읽기 전용 | 1~3초 |
        | {_nw("**7**")} | **Linux(WSL2) 복제본 실행 안내**: 환경과 작업 흐름(7.1), 복제본 준비 규칙과 점검(7.2), WSL 유지 프로세스와 대기열 실행(7.3) | 읽기 전용 | 1초 |

        - 모든 실행 스위치의 기본값은 `False`다. 저장된 결과가 있으면 다시 계산하지 않고 읽는다.
        - 셀은 위에서부터 차례로 실행한다(아래 절들은 `1.1`에서 만든 `SPEC`과 변수만 참조한다).
        """),

        _role_md("nb10-sec1-gen3", """
        #### 0.3 실행 환경 (Generation 3 도구)

        - 앞의 공통 `## 1. 실행 환경` 셀이 프로젝트 루트(`ROOT`)를 찾는다.
        - 아래 셀은 그 `ROOT`로 Generation 3 노트북 도구(`sim2d_gen3.nbtools`)를 불러오고 패키지·스레드 표와 한글 글꼴 설정을 보인다.
        - 이 절의 나머지 셀은 여기서 불러온 도구와 `ROOT`를 쓴다.
        """),

        _role_legacy_code("nb10-env-gen3"),

        _role_md("nb10-sec1-read", """
        **결과를 읽는 법.**
        - 마지막 줄 '판정'이 `정상`이면 다음 절로 간다.
        - `확인 필요`에 "env_2dsimul 환경이 아니다"가 보이면 오른쪽 위 커널을 `MA-SLAM 2D (env_2dsimul)`로 바꾸고 다시 실행한다.
        - `torch`가 '아니오'여도 이 노트북은 동작하며(학습은 `01_train`), 한글 글꼴이 '없음'이면 그림 제목만 영문 대체될 뿐 계산은 같다.
        """),

        # ------------------------------------------------------------------------------------ 1. 실험 변수 및 방법 모듈 설계
        _role_md("nb10-sec2", f"""
        ### 1. 실험 변수 및 방법 모듈 설계

        #### 1.1 실험 변수 선택 (이 노트북의 핵심 셀)

        - 아래 **한 셀**에 모든 설계 변수가 모여 있다. 프리셋(`BASE_PRESET`)에서 시작해 점 표기 사전(`TEAM`, `COURSE`, `LINK`, ...)으로 덮어쓴다.
        - 아래 절들은 이 셀이 만든 `SPEC`과 변수만 참조하므로, 값을 바꾼 뒤에는 이 셀부터 다시 실행한다.

        | 변수 | 무엇 | 바꿀 때 주의 |
        | :--- | :--- | :--- |
        | {_nw("`BASE_PRESET`")} | 시작 프리셋(`b0_nominal`, `m7a_degradation_training`, `r1_local_window`, `smoke` 등) | 목록은 `python -m sim2d_gen3.experiment.cli list-presets` |
        | {_nw("`METHOD_PRESET`, `METHOD`")} | 방법 모듈 조립(프리셋 하나를 덮고 슬롯별 모듈을 점 표기로 지정) | 정보 등급(`method.info_class`)이 레지스트리 도출 값과 같아야 한다(F5) |
        | {_nw("`TEAM`")} | 로봇 수, 배치 방식 | 지도는 16대 프로필이다. 바꾸면 밀도가 바뀐다(2.6절 표) |
        | {_nw("`COURSE`")} | 학습·선택·평가 집합, 가족, 지도 수 | `test_*`는 동결 기록 없이는 평가 목록에 못 넣는다(F10) |
        | {_nw("`LINK`, `CUSTOM_CONDITIONS`")} | 학습 프로필·규약(분포), 평가 조건(열화 사다리), 정보 구조 | 2x2 배정은 학습 전에 정하고 결과를 본 뒤 바꾸지 않는다 |
        | {_nw("`FAIRNESS`")} | 공정성 계약의 허용 오차 | 오류급 항목을 끄면 `FX` 경고가 남는다 |
        | {_nw("`TRAIN`")} | 학습 예산 표지(`total_decisions`), 학습 시드, 선택 규칙 | 예산은 처리량을 잰 뒤에만 숫자로 쓴다(지금은 `None`) |
        | {_nw("`EVAL`")} | 평가 지평, 지도당 시드, 디코더 | 모든 arm이 같아야 한다(F3) |
        | {_nw("`MATRIX_FACTORS`, `MATRIX_MODE`")} | arm 행렬 요인(`"stage1"` = 계약 3절 기본 17 arm) | 평가 관련 필드는 요인에 넣지 않는다(F3) |
        | {_nw("`PREVIEW_*`, `BASELINE_PREVIEW`")} | 미리보기용 지도·팀 크기·시드 | 미리보기는 `train_v2`, `val_v2`에서만 |
        | {_nw("`OUT_SUBDIR`")} | 출력 폴더 이름(`MA_SLAM_GEN3_OUT` 또는 `<프로젝트>/outputs/gen3` 아래) | 상대 이름만 허용 |
        | {_nw("실행 스위치")} | `SHOW_HELDOUT_PREVIEW`, `RUN_BASELINE_PREVIEW`, `RERUN_BASELINE_PREVIEW`, `SAVE_MATRIX`, `SAVE_OVERWRITE` | 모두 기본 `False` |
        """),

        _role_legacy_code("nb10-vars"),

        _role_md("nb10-sec2-read", """
        **결과를 읽는 법.**
        - 요약표의 '공정성 점검'이 `통과`면 이 단일 `SPEC`은 계약을 지킨다(행렬 단위 점검은 4.2절).
        - `SpecError`가 나면 메시지의 경로 이름과 '가까운 후보'를 보고 오타를 고치고, `SpecTypeError`는 목록 필드에 문자열 하나를 넣지 않았는지 확인한다.
        - 스위치 표의 '규약'이 `부적합`이면 `True`/`False`가 아닌 값을 넣은 것이다.
        """),

        _role_md("nb10-sec5", """
        #### 1.2 방법 모듈 목록 및 조립 점검

        - 논문 핵심 아이디어 하나가 모듈 하나에 대응한다.
        - 정보 등급 구분:
          - `self`: 자기 관측만 사용
          - `heuristic_guided`: 비학습 계획기의 출력을 입력·사전·감독으로 받음
          - `train_privileged`: 학습 때만 정답 정보 사용
        - 구현 상태 `planned`는 아직 학습·평가할 수 없는 상태다.
        """),

        _role_legacy_code("nb10-modules"),

        _role_md("nb10-sec5-read", """
        **결과를 읽는 법.**
        - 조립 표의 '등록'이 모두 `예`이고 정보 등급이 `일치`면 정상이다.
        - `R3`(요구 불충족)이나 `R4`(충돌)가 `오류`로 보이면 메시지의 안내에 따라 모듈을 조정한다.
        - `heuristic_guided` arm의 이득은 `self` arm과 섞어 보고하지 않는다(귀속 주의).
        """),

        # ------------------------------------------------------------------------------------ 2. 시험 코스 및 지도 데이터 검증
        _role_md("nb10-sec3", """
        ### 2. 시험 코스 및 지도 데이터 검증

        - 지도 스위트 `scale_suite_v2_20261118`은 16대 프로필(160 x 240칸, 0.4 m/칸)이며, 통계는 스위트 생성 시 계산한 `suite_stats.json` 값이다(에피소드 평가 결과 아님).
        - 보류 집합(`test_*`)은 기본으로 통계도 숨기고(`SHOW_HELDOUT_PREVIEW=False`), 켜더라도 통계만 보이고 지도 그림은 그리지 않는다.
        - `test_arena`(F5)는 Arena NUS 건물 3장(375x375, 500x500, 625x625칸)의 **보조 산업 OOD** 보류 집합으로 주 시험이 아니며 동결 기록이 있어야 평가한다.

        #### 2.1 지도 스위트 통계표 (집합별·가족별)
        """),

        _role_legacy_code("nb10-course-stats"),

        _role_md("nb10-sec3-2", """
        #### 2.2 가족별 지도 갤러리
        """),

        _role_legacy_code("nb10-course-gallery"),

        _role_md("nb10-sec3-3", """
        #### 2.3 학습·선택·보류 분포 비교
        """),

        _role_legacy_code("nb10-course-dist"),

        _role_md("nb10-sec3-4", """
        #### 2.4 외부 집합(test_external) 한계 분석
        """),

        _role_legacy_code("nb10-course-external"),

        _role_md("nb10-sec3-5", """
        #### 2.5 Arena 산업 OOD(test_arena) 한계 분석
        """),

        _role_legacy_code("nb10-course-arena"),

        _role_md("nb10-sec3-6", """
        #### 2.6 팀 크기별 로봇 밀도 분석
        """),

        _role_legacy_code("nb10-course-density"),

        _role_md("nb10-sec3-read", """
        **결과를 읽는 법.**
        - 학습(`train_v2`)과 선택(`val_v2`)의 자유 비율·경로 길이 분포가 겹치면 정상이다(같은 생성기, 다른 시드).
        - 외부 집합(2.4)의 자유 비율 0.045, 통로 폭 1칸은 결함이 아니라 변환 규칙의 결과이며 결과 보고 시 함께 적는다.
        - 밀도 표(2.6)에서 32대는 1대당 면적이 16대의 절반이므로, 팀 크기 변경은 "같은 건물, 더 붐비는 팀"으로 해석한다.
        - `지도 스위트` 출처가 `MA_SLAM_LARGE_MAP_ROOT`이고 v1 폴더를 가리키면 해당 환경변수를 지운다.
        - Arena 표(2.5)에서 1대당 자유 면적이 학습 지도와 크게 다르고 대형 지도는 지평 1,200 안에 95%에 못 닿을 수 있으므로 검열 비율과 함께 읽는다.
        """),

        # ------------------------------------------------------------------------------------ 3. 통신 설계 및 링크·규약 검증
        _role_md("nb10-sec4", """
        ### 3. 통신 설계 및 링크·규약 검증

        - 프로필 파라미터(3.1), 거리·벽 감쇠 곡선(3.2), 지도 위 t=0 연결 그래프(3.3), 규약 비교 시나리오(3.4), 부호화 바이트(3.5), 열화 사다리 및 2x2 배정(3.6)을 순서대로 검증한다.
        - 모든 결과는 실측 보정되지 않은 합성 링크 모형의 성질이다.

        #### 3.1 링크 프로필 파라미터 및 근거
        """),

        _role_legacy_code("nb10-link-profiles"),

        _role_md("nb10-sec4-2", """
        #### 3.2 거리·벽 감쇠별 SNR·속도·오류율 곡선
        """),

        _role_legacy_code("nb10-link-curves"),

        _role_md("nb10-sec4-3", """
        #### 3.3 지도 위 초기(t=0) 통신 연결 그래프
        """),

        _role_legacy_code("nb10-link-graph"),

        _role_md("nb10-sec4-4", """
        #### 3.4 전송 규약 4종 시나리오 비교
        """),

        _role_legacy_code("nb10-link-protocols"),

        _role_md("nb10-sec4-5", """
        #### 3.5 부호화(json 대 compact) 바이트 비교
        """),

        _role_legacy_code("nb10-link-encoding"),

        _role_md("nb10-sec4-6", """
        #### 3.6 열화 사다리 및 2x2 일반화 배정
        """),

        _role_legacy_code("nb10-link-ladder"),

        _role_md("nb10-sec4-read", """
        **결과를 읽는 법.**
        - 3.2 곡선은 거리가 멀수록·벽이 많을수록 SNR이 낮아지고 속도가 계단처럼 떨어져야 정상이다(최대 거리 표는 그늘 페이딩 제외 평균).
        - 3.3 그래프에서 `cluttered_degraded`는 성분이 많고 `sub_ghz_lowrate`는 대개 하나로 이어지되 속도가 매우 낮다.
        - 3.4 규약 비교에서 `unreliable`은 오류율이 오르면 전달률이 떨어지고, 링크 재전송을 끄면 `hop_arq_only`도 `unreliable`과 같아진다.
        - 3.5 `compact` 부호화는 칸당 약 3바이트로 `json`의 약 30% 크기다.
        - 3.6 2x2 일반화 배정은 `link_randomizer` 모듈 옵션까지 반영한 **실제 학습 분포** 기준이며, 네 칸이 모두 비지 않아야 2x2 보고가 가능하다.
        """),

        # ------------------------------------------------------------------------------------ 4. 공정성 검증, 동작 확인 및 예산 계획
        _role_md("nb10-sec6", """
        ### 4. 공정성 검증, 동작 확인 및 예산 계획

        - 설계 저장 전 필수 검증 단계(공정성 계약 F1~F12, 환경·기준선 동작 확인, 학습·평가 예산 계획)를 하나의 섹션에서 순서대로 수행한다.

        #### 4.1 단일 spec 공정성 점검 (F1~F12)

        - 단일 `SPEC`에 `validate()`를 실행한다(오류 빨강, 경고 노랑). arm 간 비교 항목은 4.2 행렬 점검에서 판정한다.
        """),

        _role_legacy_code("nb10-fairness"),

        _role_md("nb10-sec6-2", """
        #### 4.2 arm 행렬 생성 및 행렬 공정성 점검

        - `MATRIX_FACTORS`와 `MATRIX_MODE`로 arm 행렬을 생성하고 행렬 단위 공정성(F1~F12)과 arm별 차이 필드를 확인한다.
        """),

        _role_legacy_code("nb10-matrix"),

        _role_md("nb10-sec6-read", """
        **결과를 읽는 법.**
        - 행렬 결과가 `통과`이고 빨간 행이 없으면 학습으로 넘어갈 수 있는 설계다(F6 '학습 뒤 점검'은 정상).
        - 흔한 오류: F2(예산 불일치, 학습량 요인은 `budget_factor_tag` 필요), F3(평가 필드 요인화), F8(열화 강건 arm에 `b0_degradation_matched` 누락), F10(`test_*` 평가 집합 포함).
        - 'arm 사이에 다른 필드' 표에 의도하지 않은 필드가 보이면 `1.1` 요인 설정을 수정한다.
        """),

        _role_md("nb10-sec7", """
        #### 4.3 기준선 동작 미리보기 (선택)

        - **성능 비교가 아니라 환경·기준선 동작 확인이다.** 지도 1장, 작은 팀, 짧은 지평에서 R0, R0b, R1, R2, R3의 탐색률 증가와 행동 마스크 위반 0 여부를 확인한다.
        - 기본값은 `RUN_BASELINE_PREVIEW=False`이며, 저장본이 있으면 다시 돌리지 않고 읽는다(첫 실행은 numba 컴파일 포함 수십 초~수 분).
        """),

        _role_legacy_code("nb10-baseline-preview"),

        _role_md("nb10-sec7-read", """
        **결과를 읽는 법.**
        - 모든 기준선의 탐색률이 결정이 지날수록 늘고 '마스크 위반'이 0이면 환경과 기준선이 정상 연결된 것이다.
        - 마스크 위반이 0보다 크면 결과를 쓰지 말고 보고한다. 단일 지도·단일 시드 값이므로 성능 순위로 해석하지 않는다.
        """),

        _role_md("nb10-sec8", """
        #### 4.4 학습·평가 예산 계획표 및 처리량 명령

        - 학습 예산은 환경 **결정 수**(`train.total_decisions`)로 정의하며 모든 arm이 같다(F2). 처리량 측정 전에는 `None`으로 두고 임의 값을 넣지 않는다.
        - 처리량은 `sim2d_gen3.learn.bench`(`01_train` 4절)로 측정하며, 이 노트북은 명령만 표시하고 실행하지 않는다.

        <div style="border:3px solid #a33; padding:12px; margin:8px 0;">
          <b>경고(검정력). 학습 시드 변동에 따른 구별력 제한</b>
          <ul style="margin:6px 0 0 0;">
            <li><b>학습 시드 5개, 지도 100개의 구별력은 학습 시드 사이 변동에 크게 좌우된다.</b></li>
            <li>사전등록 전에 검증 집합으로 학습 시드 변동을 추정하고 필요하면 시드 수를 늘린다(학습 예산은 시드 수에 비례).</li>
            <li><b>근거(감사 X4b 5절 합성 조건부 추정):</b> 지도효과 표준편차 0.10 기준, 시드효과 표준편차 0.05면 10% 단축 98%, 0.15면 44% 구별. <b>실제 검정력 보장이 아니다.</b></li>
          </ul>
        </div>
        """),

        _role_legacy_code("nb10-budget"),

        _role_md("nb10-sec8-read", """
        **결과를 읽는 법.**
        - '예산 종류'는 `ppo`, `bc_plus_ppo`, `bc_only`이며, '실제 총 환경 결정(BC 포함)'은 `experiment.budget.effective_decisions(spec)`가 계산한다(`bc_only` arm은 PPO arm과 같은 예산 비교 제외).
        - 처리량 측정 전 '학습 결정 수'가 `미정`인 것은 정상이며, 측정 후 `1.1`의 `train.total_decisions`에 숫자를 넣어 다시 확인한다.
        - 평가 최대 결정 수는 모든 에피소드가 지평까지 진행한다고 가정한 상한이다.
        """),

        # ------------------------------------------------------------------------------------ 5. 설계 저장, 결과 조회 및 다음 단계
        _role_md("nb10-sec9", """
        ### 5. 설계 저장, 결과 조회 및 다음 단계

        #### 5.1 사전등록 초안 및 행렬 저장·내보내기

        - `SAVE_MATRIX=True`일 때만 `OUT_DIR`에 `matrix.json`, `arms/<arm>_<해시8>.json`, `PREREG_DRAFT.md`, `fairness_report.json`을 저장한다.
        - 기존 `matrix.json`이 있으면 `SAVE_OVERWRITE=True`가 아닌 한 덮어쓰기를 거부한다.
        - **동결(FROZEN 기록)은 사용자만 작성하며**, 이 노트북은 동결 기록을 만들지 않는다.
        """),

        _role_legacy_code("nb10-save"),

        _role_md("nb10-sec9-read", """
        **결과를 읽는 법.**
        - 저장 후 생성된 파일 목록이 표시되며, arm 파일명 끝 8자리 spec 해시를 `01_train`이 읽는다.
        - 사전등록 초안의 '성능 목표'에 `미동결`이 표시되는 것이 정상이다.
        """),

        _role_md("nb10-sec10", """
        #### 5.2 다음 단계 안내 및 구현 상태 점검

        1. `5.1`에서 `SAVE_MATRIX=True`로 행렬과 사전등록 초안을 저장한다.
        2. 사전등록 초안을 검토하고 사용자가 동결한다(성능 목표 수치는 R0/R2 재측정 뒤 확정).
        3. 처리량을 측정(`4.4` 명령, `01_train` 4절)해 `train.total_decisions`를 정한 뒤 행렬을 새 해시로 다시 저장한다.
        4. **`01_train`**에서 arm별 학습을 독립 프로세스로 시작하고 감시한다.
        5. **`05_mockup`**에서 같은 시드의 모델별 재생·장면 진단을 확인한다.
        6. **`04_benchmark`**에서 모델 카탈로그, 짝 비교, 열화 사다리, 2x2 일반화, 목표 판정을 확인한다.
        """),

        _role_legacy_code("nb10-next"),

        _role_md("nb10-sec10-read", """
        **결과를 읽는 법.**
        - `run.py`, `bench.py`가 '도구 준비 중'이면 학습을 시작할 수 없으며, 구현 대기 모듈이 포함된 arm은 구현 완료 후 `01_train`에서 실행한다.
        """),

        _role_md("view-md", """
        #### 5.3 저장된 결과 보기

        - 계산하지 않고 `outputs/gen3/` 아래 이미 저장된 설계 결과(`design_*/matrix.json`)만 읽어 arm 표와 공정성 판정을 보인다.
        - 결과가 없으면 `5.1`에서 `SAVE_MATRIX=True`로 저장하도록 안내만 하고 아무 파일도 만들지 않는다.
        """),

        _role_legacy_code("view"),

        _role_md("view-read", """
        **결과를 읽는 법.**
        - 폴더 이름, arm 수, 공정성 판정(`통과`/`실패` 및 오류·경고 수)으로 저장된 설계 현황을 확인한다.
        - '저장된 결과가 없다'가 보이면 `1.1`에서 변수를 정하고 `5.1`에서 `SAVE_MATRIX = True`로 저장한 뒤 다시 실행한다. 이 셀은 파일을 쓰지 않는다.
        """),

        # ------------------------------------------------------------------------------------ 6. 기존 지도 공유 방법 기준선 (S2)
        _role_md("study-sec6", f"""
        ### 6. 기존 지도 공유 방법 기준선 (S2)

        - 이 절은 S2에서 제안과 비교할 기존 다중 로봇 지도 공유 방법 다섯 종의 메커니즘, 팔 설정, 원문 근거를 정리한다.
        - 다섯 종은 원 시스템 전체가 아니라 원문의 지도 교환 메커니즘을 같은 2D 시뮬레이터의 공유 정책으로 옮긴 것이다.
            - 이름 끝의 '형'은 이렇게 옮긴 기준선이라는 뜻이다.
            - 현장 시스템 전체에 대한 우위는 주장하지 않는다(명세 12.1절).
        - 근거 문서: 명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` v3.1(원문 판 3절, 방법별 6~10절, 조정 11절)
        - 구현: `sim2d_gen3/share_baselines/`(등록부 `REGISTRY`), 조정 도구 `scripts/gen3/tune_select.py`, 판정 도구 `scripts/gen3/analysis/g2_decide.py`
        - 조정과 판정 결과는 `04_benchmark` Generation 3 절의 10절에서 본다.

        #### 6.1 메커니즘과 원문 근거

        | 표기(정책 이름) | 원문(서지 키, 확인한 쪽) | 원 메커니즘 | 이 시뮬레이터로 옮긴 방식 |
        | :--- | :--- | :--- | :--- |
        | {_nw("MARBLE형")}<br>`marble_diff` | Ohradzansky 외, Field Robotics 2 (2022) 1068-1104<br>(`ohradzansky2022multiagent`, arXiv 판 7~8쪽, 23~24쪽) | - 일정 주기(10초)로 그 구간의 지도 변화분(diff)을 만들어 저장한다.<br>- 1초마다 보유 diff 요약을 방송하고, 요약과 비교해 빠진 diff를 요청해 받는다.<br>- 받은 diff를 저장했다가 필요한 로봇에게 다시 보낸다. | - diff 주기와 광고 주기를 조정 격자에서 고른다.<br>- 광고는 출처별 보유 순번 구간을 8구간씩 쪽으로 나눠 돌린다.<br>- 요청 기한은 재요청 예산 식(명세 6.2절 MD6)으로 정한다.<br>- 범위는 1홉 또는 연결 성분 전체다. |
        | {_nw("MOCHA형")}<br>`mocha_pull` | Cladera 외, ICRA 2024 2610-2616<br>(`cladera2024mocha`, arXiv 판 2~4쪽) | - 로봇마다 키-값 저장소를 두고 6바이트 헤더(로봇, 주제, 시각)로 판을 구별한다.<br>- 동기 채널에서 헤더 목록을 교환한 뒤 더 새로운 판을 요청해 받는다(끌어오기).<br>- 출처와 주제별 최신 판만 전한다. | - 주제(지도 전체, 32칸 타일, 16칸 타일), 동기 주기, 삽입 주기를 조정 격자에서 고른다.<br>- 세션 상태표(명세 7.4절)로 기한, 단절 중 시계 정지, 재전송, 중단을 정한다. |
        | {_nw("δ-CRDT형")}<br>`delta_crdt` | Almeida 외, JPDC 111 (2018) 162-173<br>(`almeida2018delta`, arXiv 판 Algorithm 2, 12쪽) | - 상태 기반 복제 자료형(CRDT)의 델타 전파다.<br>- 지역 변화마다 델타를 순번으로 저장한다.<br>- 주기마다 무작위 이웃 하나에게 그 이웃이 확인한 순번 뒤 델타의 합(없으면 전체 상태)을 보내고, 받은 쪽은 확인을 회신한다.<br>- 확인 장부의 최솟값까지 델타를 수거한다. | - 지도 칸 집합을 합칠 수 있는 상태(결합 반격자)로 본다.<br>- 발행 주기와 수거 주기를 조정 격자에서 고른다. |
        | {_nw("Shi형")}<br>`shi_ogm_sync` | Shi 외, IROS 2024 8489-8496<br>(`shi2024realtime`, IEEE 판 PDF 4~5쪽) | - 상태가 바뀐 칸을 모아 수량 또는 시간 문턱에서 번호 붙은 꾸러미로 묶어 저장한다.<br>- 요청자가 출처별 보유 번호 구간을 주기적으로 게시하면 응답자가 없는 꾸러미를 보낸다.<br>- 빠진 범위가 문턱을 넘으면 전체 지도를 보낸다(전체 지도 후퇴). | - 요청 주기, 전체 지도 후퇴 문턱, 꾸러미 시간 문턱을 조정 격자에서 고른다.<br>- 주 팔은 compact 표현(Shi-C)이고, 원문의 2비트 부호 표현(Shi-R)은 민감도 팔이다. |
        | {_nw("지도 미공유 대조군")}<br>`no_map` | Bayer와 Faigl, Autonomous Robots 50:7 (2026)<br>(`bayer2025decentralized`, 출판사 판 1~2쪽, 9쪽) | - 로봇당 약 100 B/s의 저대역 조건에서 조밀한 지도 공유를 쓰지 않고 위치만 방송해 조율한다. | - 지도 메시지를 보내지 않는 제거 대조군만 둔다.<br>- 위치와 목표는 정보 구조 I0로 계속 공유된다.<br>- 원 방법의 목표 선택 규칙은 구현하지 않았고 그 방법보다 빠르다고 주장하지 않는다. |

        - 정보 구조 I0: 같은 연결 성분 안의 로봇은 위치, 목표, 계획 경로, 이동 우선순위 협상, 고장 정보를 비용 없이 즉시 공유한다고 두는 가정이다.
            - 모든 팔에 같다(명세 4.4절).
        - 연결 성분: 지금 무선 링크로 서로 닿는 로봇의 무리다.
        """),

        _role_md("study-arms-md", f"""
        #### 6.2 팔 설정과 조정 격자

        - 팔(arm)은 공유 정책, 그 옵션, 전송 규약, 인코딩, 큐, direct 사용, 정보 구조, 링크 프로필의 묶음이다.
        - 팔 식별자는 이 묶음과 선언 소스 파일 해시를 정규 JSON으로 만든 SHA-256 앞 12자다(명세 C9, `sim2d_gen3/share_baselines/arm.py`).
        - direct: 1홉 의미를 가진 기준선 메시지를 직접 간선으로만 보내는 전송 경로다(명세 C4).
        - 주 비교(T1)의 모든 팔은 `e2e_message_arq`, compact 인코딩, FIFO 큐를 쓴다(명세 4.5절).
        - 조정은 train_v2 앞 6장 x 시드 2, R1(규칙 끔), rate1e4에서 방법마다 아래 격자의 후보를 돌려 공통 선택식(명세 11.3절)으로 하나를 고른다.

        | 방법 | 조정 격자(동결 순서, 바깥부터) | 실행 설정 수 |
        | :--- | :--- | :--- |
        | {_nw("MARBLE형")} | 광고 주기 {{5, 10, 20}}초 → diff 주기 {{5, 10, 20}}초 → 범위 {{1홉, 성분}} | 18 |
        | {_nw("MOCHA형")} | 주제 {{전체, 32칸 타일, 16칸 타일}} → 동기 주기 {{10, 20, 40, 120}}초 → 삽입 주기 {{1, 5}}초<br>(부하 검사 통과 칸과 경계 후보만) | 18 |
        | {_nw("δ-CRDT형")} | 발행 주기 {{1, 2, 5, 10, 20}}초 → 수거 주기 {{발행 주기와 같음, 30초, 끔}} | 15 |
        | {_nw("Shi형(Shi-C)")} | 요청 주기 {{5, 10, 20}}초 → 전체 지도 후퇴 문턱 {{8, 32, 무한대}} → 꾸러미 시간 문턱 {{1, 5}}초 | 18 |
        | {_nw("제안(이웃 중계+영역 요약)")} | 영역 크기 {{4, 8, 16}} → 요약 주기 {{5, 10, 20}}결정 | 9 |
        | {_nw("지도 미공유 대조군")} | 옵션 없음 | 0 |

        - 부하 검사(F-A, 명세 11.1절): 제어 메시지의 최대 크기와 팬아웃으로 계산한 채널 부하가 1을 넘는 후보는 실행하지 않는다.
        - 원문 시간값(MARBLE 광고 1초 등)을 그대로 넣은 팔은 선택과 판정에 쓰지 않는 진단 팔이다(명세 11.6절).
        """),

        _role_md("study-schema-md", """
        #### 6.3 옵션 스키마와 팔 식별자 확인

        - 아래 셀은 기준선 등록부와 정책별 옵션 스키마, 기본 옵션 설정의 팔 식별자를 코드에서 읽어 보인다.
        - 공개 함수만 부른다: `share_baselines.REGISTRY`, `share.option_schema`, `share_baselines.arm.arm_identity_from_setting`.
        - 팔 식별자의 소스 해시는 지금 작업 폴더의 파일 내용으로 계산한다.
            - 동결 기록(개정 선언 `generations/revisions/Gen.3.7.md`)과 대조할 때는 동결 커밋에서 다시 계산한다.
        """),

        _role_code("study-schema", """
        # 이 셀이 하는 일: 기준선 등록부, 정책별 옵션 스키마, 기본 옵션 설정의 팔 식별자를 표로 보인다(시뮬레이션·파일 쓰기 없음).
        # 바꿔도 되는 값: ARM_PROFILE, ARM_PROTOCOL
        # 실행 시간 대략: 1~3초(소스 파일 해시 계산)
        from sim2d_gen3.nbtools import studies as nbst

        ARM_PROFILE = "rate1e4"            # 팔 식별자를 계산할 링크 프로필(조정 조건)
        ARM_PROTOCOL = "e2e_message_arq"   # 주 비교(T1)의 전송 규약

        display(Markdown("**표 6.3-1. 기준선 등록부**"))
        display(Markdown(nbc.table(nbst.baseline_registry_rows(), nowrap_first=True)))
        display(Markdown("**표 6.3-2. 정책별 옵션 스키마**"))
        display(Markdown(nbc.table(nbst.baseline_option_rows(), nowrap_first=True)))
        display(Markdown(f"**표 6.3-3. 기본 옵션 설정의 팔 식별자** ({ARM_PROFILE}, {ARM_PROTOCOL}, compact)"))
        display(Markdown(nbc.table(nbst.baseline_arm_rows(ARM_PROFILE, ARM_PROTOCOL), nowrap_first=True)))
        """),

        _role_md("study-schema-read", """
        **결과 확인**
        - 등록부의 다섯 정책이 모두 '구현: 됨'이면 S2 조정을 시작할 수 있다.
            - '자리만'이 보이면 그 정책은 아직 구현되지 않아 평가 하니스가 명확한 예외로 멈춘다.
        - 옵션 이름은 조정 격자의 키(`tune_select.GRID_KEYS`)와 같아야 한다.
            - MARBLE형 `advert_s`, `diff_s`, `scope`
            - MOCHA형 `topic`, `sync_s`, `insert_s`
            - δ-CRDT형 `period_s`, `gc`, `gc_period_s`
            - Shi형 `request_s`, `theta_fb`, `package_s`
        - 팔 식별자는 정책마다 달라야 하며, 지도 미공유 대조군은 지도 표현이 `none`이다.
        - 기준선은 direct가 참이고 현행 방식과 제안은 거짓이다(명세 21절의 실행 행 규칙).
        """),

        # ------------------------------------------------------------------------------------ 7. Linux(WSL2) 복제본 실행 안내
        _role_md("study-sec7", f"""
        ### 7. Linux(WSL2) 복제본 실행 안내

        - 긴 대기열 실험(S1, S3)과 실제 통신 프로토콜 실험은 같은 PC 안의 Ubuntu 22.04(WSL2) 복제본에서 돌린다.
        - 이 절은 그 복제본을 준비하고 실행하는 규칙을 정리한다.
        - 노트북 셀은 WSL을 시작하거나 바꾸지 않는다.
        - 근거 문서: `docs/research/proposal/20261201_wsl_linux_environment.md`, S1 결과 문서 1절, S3 사전등록 13절

        #### 7.1 환경과 작업 흐름

        | 항목 | 값 |
        | :--- | :--- |
        | {_nw("배포판")} | Ubuntu 22.04.5 LTS(WSL2, ROS 2 Humble과 맞춘 판)<br>D 드라이브의 `WSL\\Ubuntu-22.04` 폴더에 설치 |
        | {_nw("자원")} | 16코어, 메모리 15 GB(기본값, `.wslconfig` 없음) |
        | {_nw("망 모사")} | 네트워크 이름 공간(`netns`), 가상 이더넷(`veth`), 지연·손실 모사(`netem`)<br>`netem`은 모듈이며 `/etc/modules-load.d/netem.conf`로 자동 적재 |
        | {_nw("파이썬")} | Miniforge의 conda 환경 `env_2dsimul`(Windows 환경과 같은 패키지 판) |
        | {_nw("복제본")} | `~/work/MA-SLAM-Goal-Selection` |
        | {_nw("결과 폴더")} | `~/maslam_out/<실행 이름>`(환경변수 `MA_SLAM_GEN3_OUT`)<br>보관할 것만 Windows `outputs/gen3/<실행 이름>/`로 옮긴다 |

        1. 코드는 Windows 메인 폴더에서 고치고 커밋한다(임시 폴더와 임시 worktree를 쓰지 않는다).
        2. Linux 복제본은 `/mnt/c` 아래의 Windows 저장소를 원격으로 삼아 `git pull --ff-only`로 받는다(GitHub로는 보내지 않는다).
        3. 판정 실험은 동결 커밋으로 `git checkout --detach <커밋>`한 뒤 `git status`가 깨끗한지 확인하고 시작한다.
        4. 결과는 대기열이 끝난 뒤 `rsync`로 Windows `outputs/gen3/`에 옮기고 원본과 차이가 없는지 확인한다.
        """),

        _role_md("study-clone-md", """
        #### 7.2 복제본 준비 규칙

        - **지도 번들 줄바꿈(`.git/info/attributes`)**
            - 지도 번들 매니페스트(`assets/map/scale_suite_v2_20261118/bundle_manifest.json`)의 파일 해시는 Windows 작업 폴더의 CRLF 파일 원시 바이트 기준이다.
            - Linux에서 그대로 체크아웃하면 `bundle manifest disagreement`로 지도 로딩이 막힌다.
            - 복제본의 `.git/info/attributes`(저장소에 커밋되지 않는 로컬 규칙)에 Windows에서 CRLF인 `assets/map` 아래 파일을 `text eol=crlf`로 적고 다시 체크아웃한다.
            - 확인: `catalog.json`의 원시 바이트 해시가 `9eb2c8a3`으로 시작하면 Windows와 같다.
        - **프로젝트 루트 판정 파일(`CLAUDE.md` 사본)**
            - 노트북 도구의 루트 판정(`sim2d_gen3/nbtools/common.py`의 `is_project_root`)은 `sim2d_gen3/__init__.py`와 `CLAUDE.md`(또는 `pyproject.toml`)가 있는 폴더를 프로젝트 루트로 본다.
            - `CLAUDE.md`는 `.gitignore` 대상이라 복제본에 없으므로 Windows 메인 폴더에서 복사한다.
            - 복사한 파일은 계속 무시 대상이라 `git status`는 깨끗하다.
        - **커밋 규칙 훅**
            - `python scripts/governance/install_hooks.py`로 설치한다.
            - 훅 파일이 실행 권한 없이 저장되어 있어 `chmod +x scripts/governance/hooks/*`가 필요하다(없으면 Linux git이 훅을 건너뛴다).
        - 새로 복제할 때마다 위 세 가지를 다시 적용한다.
        - 아래 셀은 지금 커널이 도는 폴더에서 이 규칙이 지켜졌는지 읽기만 해서 점검한다(Windows에서는 해시 일치만 의미가 있다).
        """),

        _role_code("study-clone", """
        # 이 셀이 하는 일: 지금 커널의 운영체제, 루트 판정 파일, 지도 번들 원시 해시, 결과 폴더, 훅 실행 권한을 점검한다(쓰기 없음).
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초
        from sim2d_gen3.nbtools import studies as nbst

        display(Markdown("**표 7.2-1. 복제본 점검**"))
        display(Markdown(nbc.table(nbst.clone_check_rows(ROOT), nowrap_first=True)))
        """),

        _role_md("study-clone-read", """
        **결과 확인**
        - '지도 번들 원시 바이트 해시'가 '일치'여야 지도 스위트를 읽을 수 있다.
            - Linux 복제본에서 '불일치'가 보이면 `.git/info/attributes` 규칙을 적고 다시 체크아웃한다.
        - '프로젝트 루트 판정 파일'이 '없음'이면 `CLAUDE.md`를 복사한다.
        - Linux 복제본에서 훅이 '실행 권한 없음'이면 `chmod +x`를 한다.
        """),

        _role_md("study-wsl-md", """
        #### 7.3 WSL 유지 프로세스와 대기열 실행

        - Windows 쪽에 열린 `wsl.exe` 세션이 하나도 없으면 WSL이 Ubuntu를 멈출 수 있다.
        - 그래서 긴 대기열은 두 프로세스로 돌린다(S1 실행 기록, S3 사전등록 13.1절).
            - 대기열 프로세스: 숨긴 창의 `wsl.exe`에서 대기열 스크립트를 앞쪽으로 실행한다.
            - 유지 프로세스: 숨긴 창의 `wsl.exe`에서 `sleep`을 띄워 Ubuntu를 깨워 둔다.
        - 두 프로세스의 PID를 결과 폴더에 적어 두고(S1의 `windows_pids.txt`), 대기열이 끝나면 유지 프로세스만 멈춘다.
        - 대기열 규칙(S1 v3 실행기와 S3 사전등록 13.2절)
            - 동시 10개, 가용 메모리 하한 2.5 GB, `NUMBA_NUM_THREADS=1`, `OMP_NUM_THREADS=1`
            - 실패 조각 자동 재시도 1회, 사건 기록 `queue_events.jsonl` 누적, `STOP_QUEUE` 파일로 정지
            - 대기열이 끝나기 전에는 완료 수, 사건, 메모리만 보고 D95나 결과 파일을 열지 않는다
        - 예시(PowerShell, 노트북에서 실행하지 않는다)

        ```powershell
        # 유지 프로세스
        Start-Process wsl.exe -ArgumentList '-d','Ubuntu-22.04','--','sleep','infinity' -WindowStyle Hidden -PassThru
        # 대기열 프로세스(스크립트는 복제본 안의 경로)
        Start-Process wsl.exe -ArgumentList '-d','Ubuntu-22.04','--','bash','<대기열 스크립트>' -WindowStyle Hidden -PassThru
        ```

        - 대기열 스크립트 예: `outputs/gen3/s1_20261201/run_s1.sh`(conda 환경 활성화, `MA_SLAM_GEN3_OUT` 지정, 실행 커밋 기록, `plan`과 `run`)
        """),
    ]


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록(교집합 통합 0~5절 + 하위 번호 X.Y)."""
    return _build_role_cells()


def legacy_cells() -> list:
    """옛 노트북 10의 셀 목록: ``[(종류, id, 소스, 태그), ...]``(scope가 both 또는 legacy인 셀, 소스는 그대로)."""
    return [(c["cell_type"], c["id"], c["source"], list(c["tags"])) for c in _CELLS if c["scope"] != "role"]
