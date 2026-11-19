"""노트북 10(``notebooks/10_gen2_experiment_design.ipynb``)을 결정적으로 생성한다.

셀 내용은 이 파일에서만 관리한다. 노트북을 손으로 고쳤다면 이 파일에 옮긴 뒤 다시 생성한다.

    python scripts/gen3/build_notebook_10.py            # 노트북을 (다시) 쓴다(출력 없음)
    python scripts/gen3/build_notebook_10.py --check    # 현재 .ipynb가 이 파일이 만드는 것과 같은지만 확인(쓰지 않음)
    python scripts/gen3/build_notebook_10.py --out <경로> # 다른 위치에 쓴다(시험용)

셀 태그(``nbcheck:light``, ``nbcheck:heavy``)는 ``scripts/gen3/check_notebook_cells.py``가 읽는다. 가벼운 셀은 점검
도구가 스크래치 프로세스에서 실행하고, 에피소드를 돌릴 수 있는 셀은 ``--include-heavy``일 때만 실행한다.
노트북은 실행하지 않으며 출력은 항상 비어 있다.
"""
from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "notebooks" / "10_gen2_experiment_design.ipynb"
LIGHT, HEAVY = "nbcheck:light", "nbcheck:heavy"

KERNELSPEC = {"display_name": "MA-SLAM 2D (env_2dsimul)", "language": "python", "name": "env_2dsimul"}
LANGUAGE_INFO = {"codemirror_mode": {"name": "ipython", "version": 3}, "file_extension": ".py",
                 "mimetype": "text/x-python", "name": "python", "nbconvert_exporter": "python",
                 "pygments_lexer": "ipython3", "version": "3.11.16"}

CELLS: list = []


def md(cell_id: str, text: str) -> None:
    CELLS.append(("markdown", cell_id, textwrap.dedent(text).strip("\n"), []))


def code(cell_id: str, text: str, tag: str = LIGHT) -> None:
    CELLS.append(("code", cell_id, textwrap.dedent(text).strip("\n"), [tag]))


# ============================================================================================ 0. 개요
md("nb10-title", """
# 10. gen3 실험 설계: 변수 선택, 미리보기, arm 행렬

이 노트북은 1단계 모듈형 실험 틀(계약 `docs/research/stage1_experiment_framework_plan_20261118.md`)의 **설계 노트북**이다.
로봇 수, 시험 코스, 통신 설계·제약, 방법 모듈 조립, 공정성 계약을 **2절의 셀 하나**에서 변수로 고르고, 그 결과를
즉시 검증하고 미리 본 뒤, arm 행렬과 사전등록 초안을 저장한다. 학습은 하지 않는다(노트북 11에서 한다).
""")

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
md("nb10-sec1", """
## 1. 실행 환경

커널은 **`MA-SLAM 2D (env_2dsimul)`**을 고른다. 아래 셀은 프로젝트 루트를 자동으로 찾아 `sys.path`에 넣고(경로를 코드에
적지 않는다), 필수 패키지 버전과 스레드 설정을 표로 보여 준다. 루트를 찾지 못하면 `MA_SLAM_GEN3_PROJECT_ROOT` 환경변수에
프로젝트 폴더를 지정한다.
""")

code("nb10-env", """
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
# 이 셀이 하는 일: Arena 산업 OOD 보조 집합(test_arena)의 지도 크기, 자유 비율, 해상도 근거, 로봇 1대당 자유 면적을
# 학습 집합 중앙값과 나란히 보인다(카탈로그 값, 지도 그림 없음, 평가 결과 아님). 한계 문구를 함께 보인다.
# 바꿔도 되는 값: 2절의 TEAM(로봇 1대당 면적의 팀 크기).
# 실행 시간 대략: 1초 미만.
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
#   첫 표는 프로필 기본(링크 재전송 7회), 둘째 표는 링크 재전송을 끈 경우(종단 재전송의 효과가 드러난다).
# 바꿔도 되는 값: 아래 per_values, rate_bps, n_messages, cells_per_message.
# 실행 시간 대략: 1~2초(RealisticTransport 직접 호출, 에피소드 아님).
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
#   spec 전체(SPEC)를 넘겨 모듈 옵션(method.module_options.link_randomizer)까지 반영한 실제 학습 분포로 분류한다(F2 연계).
# 바꿔도 되는 값: 2절의 LINK(학습 프로필·규약, 평가 조건), CUSTOM_CONDITIONS, METHOD(모듈 옵션).
# 실행 시간 대략: 1초.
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


# ============================================================================================ 생성
def build_notebook():
    import nbformat
    from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook
    cells = []
    for kind, cid, src, tags in CELLS:
        if kind == "markdown":
            c = new_markdown_cell(src)
        else:
            c = new_code_cell(src)
            c.metadata["tags"] = list(tags)
        c["id"] = cid
        cells.append(c)
    nb = new_notebook(cells=cells)
    nb.metadata = {"kernelspec": dict(KERNELSPEC), "language_info": dict(LANGUAGE_INFO),
                   "gen2_notebook": {"number": 10, "role": "experiment design",
                                     "generator": "scripts/gen3/build_notebook_10.py",
                                     "executed_by_agent": False,
                                     "contract": "docs/research/stage1_experiment_framework_plan_20261118.md"}}
    nb.nbformat, nb.nbformat_minor = 4, 5
    nbformat.validate(nb)
    return nb


def render() -> str:
    import nbformat
    return nbformat.writes(build_notebook()) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="build notebooks/10_gen2_experiment_design.ipynb deterministically")
    ap.add_argument("--check", action="store_true", help="compare only; exit 1 if the notebook differs")
    ap.add_argument("--out", default=None, help="output path (default notebooks/10_gen2_experiment_design.ipynb)")
    args = ap.parse_args(argv)
    out = Path(args.out) if args.out else DEFAULT_OUT
    text = render()
    if args.check:
        current = out.read_text(encoding="utf-8") if out.is_file() else None
        if current != text:
            print(f"DIFFERS: {out} is not what build_notebook_10.py generates (run without --check to rebuild)")
            return 1
        print(f"OK: {out} matches build_notebook_10.py ({len(CELLS)} cells)")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"wrote {out} ({len(CELLS)} cells)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
