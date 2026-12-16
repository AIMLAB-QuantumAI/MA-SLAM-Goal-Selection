"""Generation 3 목업 절의 셀 목록(역할 노트북 05_mockup). 옛 노트북 12(``12_gen2_simulate.ipynb``)의 셀이 원본이다.

이 모듈은 두 곳이 같은 셀을 쓴다.

* 조립기 ``scripts/assembly/build_role_notebooks.py``: :func:`cells`가 돌려주는 셀을 ``notebooks/05_mockup.ipynb``의
  ``## Generation 3 (Gen.N.R): ...`` 절에 넣는다(조립기는 이 파일처럼 ``cells_<역할>.py``만 읽는다).
* 노트북 12 생성기 ``scripts/gen3/build_notebook_12.py``(얇은 래퍼): :func:`legacy_cells`가 돌려주는 셀로 옛 노트북을
  그대로 만든다(``--check``와 ``tests/gen3/test_notebook_12.py``가 계속 통과해야 한다).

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
    "title": "모델별 시뮬레이션",
    "origin": {"number": 12, "file": "12_gen2_simulate.ipynb"},
    "inputs": ["학습 체크포인트(학습기 출력 뿌리의 `model/<실행 이름>/`)", "비학습 기준선(R0, R0b, R1, R2, R3, R1+AB)", "지도 스위트 v2"],
    "outputs": ["`outputs/gen3/simulate_*/`(`playback/` 재생 기록, `figures/` GIF와 그림. 환경변수 `MA_SLAM_GEN3_OUT`으로 폴더를 돌릴 수 있다)"],
    "prerequisites": ["`01_train`의 Generation 3 절(학습된 모델, 기준선만 재생하면 없어도 된다)"],
    "duration": "스위치를 모두 끄고 저장된 재생 기록이 없으면 약 10~30초, 기록이 있으면 GIF 표시가 모델당 5~20초, 켜면 재생이 모델당 수 분이다(16대, 1,200결정 기준은 확인하지 못함)",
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
md("nb12-title", scope="legacy", text="""
# 12. gen3 모델별 시뮬레이션: 같은 시드 재생, 애니메이션, 장면 진단

이 노트북은 1단계 모듈형 실험 틀(계약 `docs/research/stage1_experiment_framework_plan_20261118.md` 7절)의 **재생
노트북**이다. 학습이 끝난 모델(노트북 11)과 비학습 기준선(R0, R0b, R1, R2, R3, R1+AB)을 **같은 (지도, 로봇 배치, 링크)
시드에서** 한 에피소드씩 돌려 재생 기록을 저장하고, 애니메이션·장면 그림·진단으로 나란히 비교한다. **성능 비교는
노트북 13에서 한다.** 여기서는 동작을 눈으로 확인한다.
""")

md("intro", """
### 이 절의 위치

이 절은 옛 노트북 12(`12_gen2_simulate.ipynb`)의 Generation 3 모델별 시뮬레이션 절이다. 학습이 끝난 모델(`01_train`)과 비학습 기준선(R0, R0b,
R1, R2, R3, R1+AB)을 **같은 (지도, 로봇 배치, 링크) 시드에서** 한 에피소드씩 돌려 재생 기록을 저장하고, 애니메이션·장면 그림·진단으로
나란히 비교한다. **성능 비교는 `04_benchmark`의 Generation 3 절에서 한다.** 여기서는 동작을 눈으로 확인한다. 재생 기록은 프로젝트 루트 기준
`outputs/gen3/simulate_*/playback/`에 저장된다.

옛 노트북 번호와 역할 노트북의 대응은 다음과 같다. 이 절의 본문이 말하는 "노트북 11"이나 "5절" 같은 표기는
이 표와 이 절 안의 소절 번호(`### N.`)로 읽는다. 소절 번호는 옛 노트북의 절 번호를 그대로 쓴다.

| 옛 노트북 | 역할 노트북 | 하는 일 |
| :--- | :--- | :--- |
| 10 | `00_setup` | 실험 설계: 변수 선택, 미리보기, arm 행렬 |
| 11 | `01_train` | 학습: arm별 독립 프로세스 시작, 감시, 중단·재개, 모델 카드 |
| 12 | `05_mockup` | 모델별 시뮬레이션: 같은 시드 재생, 애니메이션, 장면 진단 |
| 13 | `04_benchmark` | 모델별 벤치마크: 같은 조건 평가, 짝 비교, 열화 사다리, 목표 판정 |
""", scope="role")

md("nb12-sec0", """
## 0. 개요와 실행 안내

<div style="border:3px solid #444; padding:10px; margin:6px 0;">
<b>고지. 통신 링크는 문헌의 표준 모형(로그 거리 경로 손실, 다중 벽 감쇠, 로그 정규 그늘 페이딩, SNR 기반 속도 선택)으로
만든 "실제와 비슷하게 설계한 합성 링크"이며 측정으로 보정되지 않았다.</b> 애니메이션의 연결선과 속도는 모형의 값이며
실측이 아니다. 보류 시험 집합(test_id, test_family, test_external, test_arena)은 사용자가 사전등록을 동결한 기록 없이는 고를 수 없다.
</div>

<div style="border:2px solid #c0504d; padding:8px; margin:6px 0;">
<b>짝 비교의 한계.</b> 같은 (지도, 에피소드 시드, 링크 조건)이면 지도, 로봇 배치, 링크 그늘 난수까지 모델 사이에서 같다.
<b>패킷 손실 사건은 트래픽에 따라 손실 난수를 쓰는 순서가 달라 모델 사이에서 같지 않다.</b>
</div>

<div style="border:2px solid #444; padding:8px; margin:6px 0;">
<b>실행 manifest(F2).</b> 학습 체크포인트에는 학습 때의 <code>run_manifest</code>(지도 스위트 내용 해시, 링크 조건 정의, 소스 파일 해시)가
저장되고, 재생도 평가와 같은 경로(<code>harness_setup</code>)라서 <b>지도·조건·소스가 학습 때와 다르면 재생을 거부한다(기본)</b>.
의도적으로 넘기려면 2절 <code>ALLOW_MANIFEST_MISMATCH=True</code>(노트북 11·13과 같은 스위치, 하네스의
<code>--allow-manifest-mismatch</code>와 같은 효과)를 쓴다. 켠 사실은 작업 파일과 재생 기록 메타(<code>allow_manifest_mismatch</code>)에,
하네스가 찾은 차이는 <code>policy_meta.run_manifest_mismatch</code>에 남는다. 기준선 재생에는 영향이 없다. 이미 저장된 재생 기록은
스위치와 무관하게 재사용되므로, 스위치를 켜고 다시 돌리려면 <code>RERUN_PLAYBACK=True</code>로 둔다.
평가 조건 일치(모델 사이 비교)는 학습 정체성인 <code>run_manifest</code>가 아니라 결과 행의 <code>eval_condition_sha256</code>(F4)으로
노트북 13이 검사한다.
</div>

<div style="border:2px solid #444; padding:8px; margin:6px 0;">
<b>자원 점검(F6).</b> 재생도 CPU와 커밋을 쓴다. 16대, 지평 1,200, 큰 Arena 지도에서는 짧은 작업이라고 보장할 수 없다. 그래서
4절의 재생 시작(독립 프로세스와 커널 재생 모두)은 노트북 11·13과 같은 공용 점검(<code>nbtools.train.preflight</code>, 용도
playback)을 시작 직전에 다시 하고, 다른 프로젝트 GPU 프로세스, 소속 미확인 GPU 점유, 커밋 부족(예상 커밋 + 예비 3 GB), 감시
프로젝트의 CPU 계산이 있으면 시작하지 않는다. 시작 함수(<code>start_job</code>, <code>get_or_run</code>, <code>run_playback</code>)도
통과한 최신 점검 결과가 없으면 거부한다(셀이 점검을 빠뜨려도 막힌다). 재생 작업은 한 번에 하나만 돈다.
</div>

### 평가 경로

학습된 모델은 `sim2d_gen3.learn.evaluate`의 평가 경로(`eval_suite.py --policy gen2:<체크포인트>`와 같은
`harness_setup`, `PolicyActor`, critic 입력 없음)를 지나고, 비학습 기준선은 `scripts/gen3/eval_suite.py`의 정책 함수와
같은 경로를 지난다. 에피소드 실행은 두 경우 모두 `eval_suite.run_episode`다. 기록기는 정책 호출과 환경 `step`을 감싸
상태를 읽기만 한다.

### 진행 순서

| 절 | 내용 | 실행 스위치 | 시간 대략 |
| :--- | :--- | :--- | :--- |
| **1** | 실행 환경 | 읽기 전용 | 1~3초 |
| **2** | **재생 변수(핵심 셀)**: 모델, 지도 집합, 지도·배치 시드, 팀 크기, 링크 조건, 최대 결정 수, 디코더 | 스위치 정의 | 1~3초 |
| **3** | 모델 스캔 표(체크포인트, 기준선) | 읽기 전용 | 1~3초 |
| **4** | 재생 시작 전 점검(GPU·커밋·CPU)과 재생 실행(기본은 독립 프로세스, 저장본이 있으면 재사용) | `RUN_PLAYBACK`, `RERUN_PLAYBACK` | 점검 5~15초. 꺼짐 0초, 켜면 모델당 수 분(16대, 1,200결정 기준 확인하지 못함) |
| **5** | 한눈에 비교 표 | 읽기 전용 | 1초 |
| **6** | 애니메이션(GIF)과 장면 그림, 나란히 비교 판 | 읽기 전용 | 모델당 5~20초(GIF) |
| **7** | 장면 진단(겹침, 막힌 이동, 맴돌기, 링크 단절, 정보 지연) | 읽기 전용 | 1~3초 |
| **8** | 저장(GIF·그림) | `SAVE_OUTPUTS` | 모델당 5~20초 |
| **9** | 다음 단계 | 읽기 전용 | 1초 |

셀은 위에서부터 차례로 실행한다.

**실행 증거의 범위.** 저장소의 이 파일은 생성기(`scripts/gen3/build_notebook_12.py`)가 출력 없이 만든 것이다. 2026-11-19
J1a에서 F5 이전 판의 복사본(`outputs/gen3/real_scale_20261119/nb_exec/nb12_a_switches_off.ipynb`)을 실제 커널에서 스위치를 끈 채
실행해 "저장된 기록 없음" 경로만 확인했다. 실제 재생(16대, 지평 1,200, Arena 지도)의 시간과 메모리, F6의 자원 점검 셀은
실행으로 확인하지 못했다(합성 입력 시험만).
""")

# ============================================================================================ 1. 실행 환경
md("nb12-sec1", scope="legacy", text="""
## 1. 실행 환경

커널은 **`MA-SLAM 2D (env_2dsimul)`**을 고른다. 아래 셀은 프로젝트 루트를 자동으로 찾고 패키지·스레드 표를 보인다.
""")

code("nb12-env", scope="legacy", text="""
# 이 셀이 하는 일: 루트를 찾아 sys.path에 넣고, 커널·패키지·스레드 설정을 확인하고, 한글 글꼴을 고른다.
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

from IPython.display import HTML, Image, Markdown, display
import matplotlib.pyplot as plt

from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import simulate as nbs
from sim2d_gen3.nbtools import train as nbt

ROOT = nbc.find_project_root(ROOT)
nbc.setup_paths(ROOT)
FONT = nbc.setup_korean_font(10)
ENV_REPORT = nbc.environment_report(ROOT)
display(Markdown(nbc.table(nbc.environment_rows(ENV_REPORT))))
display(Markdown(nbc.table(ENV_REPORT["packages"])))
print("한글 글꼴:", FONT or "없음(그림의 한글이 네모로 보일 수 있음)")
""")

md("nb12-sec1-gen3", """
### 1. 실행 환경(Generation 3 도구)

앞의 공통 `## 1. 실행 환경` 셀이 프로젝트 루트(`ROOT`)를 찾았다. 아래 셀은 그 `ROOT`로 Generation 3 노트북 도구(`sim2d_gen3.nbtools`)를 불러오고
패키지·스레드 표를 보인다. 이 절의 나머지 셀은 여기서 불러온 도구와 `ROOT`를 쓴다.
""", scope="role")

code("nb12-env-gen3", """
# 이 셀이 하는 일: Generation 3 노트북 도구를 불러오고, 커널·패키지·스레드 설정을 확인하고, 한글 글꼴을 고른다.
# 바꿔도 되는 값: 없음(프로젝트 루트 ROOT는 앞의 공통 실행 환경 셀이 정한다).
# 실행 시간 대략: 1~3초.
from IPython.display import HTML, Image, Markdown, display
import matplotlib.pyplot as plt

from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import simulate as nbs
from sim2d_gen3.nbtools import train as nbt
import importlib

if not all(hasattr(nbs, _k) for _k in ("initial_final_figure", "fig_to_png_bytes", "render_episode_gif")):
    nbs = importlib.reload(nbs)

ROOT = nbc.find_project_root(ROOT)
nbc.setup_paths(ROOT)
FONT = nbc.setup_korean_font(10)
ENV_REPORT = nbc.environment_report(ROOT)
display(Markdown(nbc.table(nbc.environment_rows(ENV_REPORT))))
display(Markdown(nbc.table(ENV_REPORT["packages"])))
print("한글 글꼴:", FONT or "없음(그림의 한글이 네모로 보일 수 있음)")
""", scope="role")

md("nb12-sec1-read", """
**결과를 읽는 법.** '판정'이 `정상`이면 다음 절로 간다. `torch`가 '아니오'면 학습된 모델은 재생할 수 없고 기준선만 된다.
""")

# ============================================================================================ 2. 재생 변수
md("nb12-sec2", """
## 2. 재생 변수 (이 노트북의 핵심 셀)

| 변수 | 무엇 | 바꿀 때 주의 |
| :--- | :--- | :--- |
| `MODELS` | 비교할 모델 목록: `"R0"`, `"R0b"`, `"R1"`, `"R2"`, `"R3"`, `"R1+AB"`, `"run:<실행 이름>"`(선택 체크포인트), `"run:<실행 이름>:last.pt"`, `"ckpt:<경로>"` | 학습 모델 이름은 3절 스캔 표의 '실행' 열. 비워 두면 기준선만 |
| `PLAYBACK_SET` | 지도 집합: `train_v2`(학습 확인용), `val_v2`(선택). 보류: `test_id`, `test_family`, `test_external`, `test_arena`(Arena 산업 OOD 보조, 지도 크기가 다름) | 보류(`test_*`)는 `UNLOCK_RECORD`(사용자가 만든 FROZEN 기록) 없이는 거부 |
| `UNLOCK_RECORD` | 보류 집합용 FROZEN 기록 경로(기본 `None`) | 동결 기록을 쓰려면 runbook 단계 4의 기록 경로를 **이 변수에 직접** 넣는다. spec의 `course.unlock_record`만 바꾸면 이 노트북은 여전히 잠겨 있다(감사 X5-04) |
| `MAP_INDEX`, `MAP_ID` | 지도(`MAP_ID`가 있으면 그것, 없으면 집합 안 순번) | 집합의 지도 id는 이름 순 |
| `EPISODE_SEED` | 지도·배치·그늘 난수 시드(모든 모델이 같은 값) | 짝 비교의 열쇠 |
| `N_ROBOTS` | 팀 크기 | 지도는 16대 프로필. 학습과 다른 크기면 학습 모델은 처음 보는 팀 크기다 |
| `CONDITION`, `CUSTOM_CONDITIONS` | 링크 조건(열화 사다리 이름) | 이름은 노트북 10 4절 (f) 표. 정보 구조 I0만 |
| `MAX_DECISIONS` | 최대 결정 수(지평) | 1,200이면 16대에서 모델당 수 분 걸릴 수 있다 |
| `DECODER`, `TEMPERATURE` | 학습 모델 디코더(`None`이면 spec 값, `argmax` 또는 `sample`+온도) | 기준선은 결정적이다 |
| `MAX_FRAMES`, `GIF_FPS`, `SHOW_GIFS` | 애니메이션 프레임 수 상한, 속도, 화면 표시 | 프레임이 많을수록 기록·GIF가 커진다 |
| `DIAG` | 진단 문턱(근접 반경, 고착 창·칸, 정보 격차 문턱, 최소 구간 길이) | 7절 |
| `PLAYBACK_MODE` | `"detached"`(독립 프로세스, 기본) 또는 `"kernel"`(커널 안, 작은 설정용) | 긴 재생은 독립 프로세스로. 두 방식 모두 시작 전 점검을 거친다 |
| `PLAYBACK_EXPECTED_COMMIT_GB`, `COMMIT_RESERVE_GB` | 재생 한 프로세스의 예상 커밋(`None`이면 팀 크기·지평·지도 크기로 추정: 기본 3.0 GB + 로봇별 배열 + 기록 배열, 실측 전)과 시작 뒤에도 남아야 할 예비분(3.0 GB) | 4절 점검 표의 '재생 예상 커밋' 줄에 값과 근거가 나온다. 실측하면 그 값으로 바꾼다 |
| `GPU_BUSY_MIB`, `GPU_FOREIGN_MB_LIMIT`, `CHECK_CPU_GATE` | GPU 목록이 비었을 때 사용량 한도, 소속 불명 GPU 프로세스가 있을 때 이 프로젝트 학습 몫을 뺀 사용량 한도(4,096 MiB), `cpu_gate` 사용 | 노트북 11·13과 같은 공용 점검 |
| `FORCE_START_UNCHECKED` | 점검 중 "확인하지 못함"(GPU 질의 실패, 소속 미확인 GPU 점유, 커밋 확인 불가, `cpu_gate` 불러오기 실패)이 있어도 재생할지(기본 `False`) | `True`는 위험을 알고 의도적으로 넘길 때만. 작업 파일·시작 기록에 `forced_unchecked`로 남는다. 실제로 막힌 점검은 넘기지 않는다 |
| `OUT_SUBDIR`, `TRAIN_OUT_ROOT` | 재생 기록·출력 폴더, 학습기 출력 뿌리(결과 폴더 `outputs/gen3` 아래 상대 이름, 기본 `learn`, 이미 있는 실제 규모 학습은 `real_scale_20261119/learn_pilot`. `None`이면 옛 규칙) | 상대 이름만 |
| `ALLOW_MANIFEST_MISMATCH` | 학습 체크포인트의 실행 manifest(지도 내용·조건·소스)가 지금과 다르거나, 없거나, 필수 항목이 빠져도 재생할지(기본 `False`: 거부, F5) | `True`면 하네스에 `allow_manifest_mismatch`. 작업 파일과 재생 기록에 남는다. 기준선에는 영향 없음 |
| 스위치 | `RUN_PLAYBACK`, `RERUN_PLAYBACK`, `SAVE_OUTPUTS`, `SAVE_OUTPUTS_OVERWRITE` | 기본 `False` |
""")

code("nb12-vars", """
# 이 셀이 하는 일: 재생 변수를 정하고 지도 집합 잠금을 확인한 뒤 에피소드 설정(EPISODE)을 만든다.
# 바꿔도 되는 값: 이 셀의 모든 대문자 변수. 바꾼 뒤에는 이 셀부터 아래로 다시 실행한다.
# 실행 시간 대략: 1~3초(지도 스위트 목록을 읽는다).

# --- 모델 ---------------------------------------------------------------------------------------
MODELS = ["R0", "R0b", "R1", "R2", "R3", "R1+AB"]    # 학습 모델 예: "run:<3절 '실행' 열 이름>"

# --- 지도와 시드 ---------------------------------------------------------------------------------
PLAYBACK_SET = "val_v2"           # train_v2(학습 확인용) | val_v2(선택) | test_id | test_family | test_external | test_arena(동결 기록 필요)
UNLOCK_RECORD = None              # 보류 집합용 FROZEN 기록 경로(사용자가 만든 것). runbook 단계 4의 같은 경로를 여기에 직접 넣는다
                                  # (spec의 course.unlock_record만 바꾸면 이 노트북은 잠긴 채다, X5-04). 이 노트북은 만들지 않는다
MAP_INDEX = 0
MAP_ID = None                     # 지도 id를 직접 줄 때
EPISODE_SEED = 0                  # 지도·배치·그늘 난수 시드(모든 모델 같은 값)
N_ROBOTS = 16
CONDITION = "nominal"             # 열화 사다리 이름(nominal, office24, cluttered, subghz, proto_unreliable 등)
CUSTOM_CONDITIONS = {}            # 예: {"subghz_frag": {"profile": "sub_ghz_lowrate", "protocol": "fragment_selective_repeat"}}
MAX_DECISIONS = 1200

# --- 디코더와 그림 -------------------------------------------------------------------------------
DECODER = None                    # None이면 체크포인트 spec의 eval.decoder. "argmax" | "sample"
TEMPERATURE = None                # DECODER="sample"이면 양수
MAX_FRAMES = 60                   # 정보 보유 지도와 GIF 프레임 상한
GIF_FPS = 2.5                     # 결정당 0.4초 재생 속도(천천히 한눈에 보기)
SHOW_GIFS = True                  # 6절에서 GIF를 화면에 보인다(저장은 8절 SAVE_OUTPUTS)
DIAG = {"near_radius": 2, "stuck_window": 15, "stuck_cells": 3.0, "gap_threshold": 0.10, "min_len": 3}

# --- 실행 방식과 출력 ----------------------------------------------------------------------------
PLAYBACK_MODE = "detached"        # detached(독립 프로세스) | kernel(커널 안, 작은 설정만)
PLAYBACK_EXPECTED_COMMIT_GB = None   # 재생 한 프로세스의 예상 커밋(GB). None이면 팀·지평·지도 크기로 추정(실측 전)
COMMIT_RESERVE_GB = 3.0           # 시작 뒤에도 남아야 할 커밋 예비분(GB)
GPU_BUSY_MIB = 2000               # GPU 프로세스 목록이 비었을 때 이 값보다 GPU 메모리를 쓰면 막는다
GPU_FOREIGN_MB_LIMIT = 4096       # 소속 불명 GPU 프로세스가 있을 때 '이 프로젝트 학습 몫'을 뺀 사용량이 이 값을 넘으면 막는다
CHECK_CPU_GATE = True             # scripts/cpu_gate.py로 감시 프로젝트의 CPU 계산을 확인
FORCE_START_UNCHECKED = False     # True면 '확인하지 못함' 점검을 넘기고 재생한다(작업 파일에 남음). 기본 False
OUT_SUBDIR = "simulate_12"
TRAIN_OUT_ROOT = "learn"         # 학습기 logs/·model/ 뿌리. 결과 폴더(outputs/gen3) 아래 상대 이름. None이면 옛 규칙(MA_SLAM_GEN3_OUT_ROOT 또는 프로젝트 루트)

# --- 실행 스위치(기본 False) ---------------------------------------------------------------------
RUN_PLAYBACK = False              # 4절: 저장본이 없는 모델만 재생한다
RERUN_PLAYBACK = False            # 4절: 저장본이 있어도 다시 재생한다
SAVE_OUTPUTS = False              # 8절: GIF와 그림을 OUT_DIR/figures/<에피소드 키>/에 쓴다
SAVE_OUTPUTS_OVERWRITE = False    # 8절: 같은 이름 파일을 덮어쓴다
ALLOW_MANIFEST_MISMATCH = False   # 4절: True면 학습 manifest(지도·조건·소스)가 달라도 체크포인트를 재생한다. 기본 False(거부)

UNLOCK_INFO = nbs.check_split(ROOT, PLAYBACK_SET, UNLOCK_RECORD)     # 보류 집합이면 FROZEN 기록 없이는 여기서 멈춘다
_ids = nbs.suite_ids(ROOT, PLAYBACK_SET)
_map = MAP_ID or _ids[MAP_INDEX]
EPISODE = nbs.episode_config(map_id=_map, split=PLAYBACK_SET, seed=EPISODE_SEED, n_robots=N_ROBOTS,
                             condition=CONDITION, max_decisions=MAX_DECISIONS, unlock_record=UNLOCK_RECORD,
                             custom_conditions=CUSTOM_CONDITIONS, max_frames=MAX_FRAMES)
OUT_DIR = nbc.output_dir(OUT_SUBDIR, root=ROOT)            # 경로만 정한다
PLAYBACK_DIR = OUT_DIR / "playback"
PLAYBACK_CHECK_KW = dict(expected_commit_gb=PLAYBACK_EXPECTED_COMMIT_GB, reserve_gb=COMMIT_RESERVE_GB,
                         gpu_busy_mib=GPU_BUSY_MIB, gpu_foreign_mb_limit=GPU_FOREIGN_MB_LIMIT,
                         check_cpu_gate=CHECK_CPU_GATE, force_unchecked=FORCE_START_UNCHECKED)   # 4절 공용 점검 인자
LEARN_ROOT = (nbc.output_root(ROOT) / TRAIN_OUT_ROOT).resolve() if TRAIN_OUT_ROOT else nbt.learn_out_root(ROOT)
display(Markdown(nbc.table([{"항목": k, "값": v} for k, v in EPISODE.items() if k != "unlock_record"]
                           + [{"항목": "에피소드 키", "값": nbs.episode_key(EPISODE)},
                              {"항목": "집합의 지도 수", "값": len(_ids)}])))
display(Markdown(nbc.table(nbc.switch_report(globals()))))
print("재생 기록 폴더(아직 만들지 않음):", PLAYBACK_DIR)
""")

md("nb12-sec2-read", """
**결과를 읽는 법.** 표의 '에피소드 키'는 (지도, 집합, 시드, 팀 크기, 조건, 최대 결정 수, 프레임 간격)의 해시이며, 같은
키의 재생 기록은 다시 계산하지 않고 읽는다. `PLAYBACK_SET`에 보류 집합을 넣으면 "보류 집합이다"로 멈추는 것이 정상이다.
`frame_every`는 정보 보유 지도를 몇 결정마다 저장하는지다(`MAX_FRAMES`에서 계산).
""")

# ============================================================================================ 3. 모델 스캔
md("nb12-sec3", """
## 3. 모델 스캔 표

학습기 출력 뿌리의 `model/<실행 이름>/`에서 체크포인트와 `spec.json`이 있는 실행을 찾는다(파일만 읽는다). 비학습 기준선은
학습이 없고 정보 등급은 모두 `self`다. 2절 `MODELS`가 이 표의 이름으로 풀린다.
""")

code("nb12-scan", """
# 이 셀이 하는 일: 학습된 체크포인트 표와 비학습 기준선 표를 보이고, MODELS를 실행 설명(MODEL_REFS)으로 푼다.
# 바꿔도 되는 값: 2절의 MODELS, TRAIN_OUT_ROOT.
# 실행 시간 대략: 1~3초(체크포인트 해시 계산 포함).
SCAN = nbs.scan_models(LEARN_ROOT)
display(Markdown("**학습된 모델(체크포인트)**"))
display(Markdown(nbc.table([{k: v for k, v in r.items() if not k.startswith("_")} for r in SCAN])
                 if SCAN else "(학습된 체크포인트 없음: 노트북 11에서 학습이 끝나면 나온다)"))
display(Markdown("**비학습 기준선**"))
display(Markdown(nbc.table(nbs.baseline_rows())))
MODEL_REFS = [nbs.resolve_model(m, SCAN, LEARN_ROOT) for m in MODELS]
display(Markdown(nbc.table([{"모델": r["label"], "종류": r["kind"], "정책": r["policy"][:60], "규칙": r["rules"],
                             "정보 등급": r["info_class"]} for r in MODEL_REFS])))
""")

md("nb12-sec3-read", """
**결과를 읽는 법.** '상태'가 `COMPLETED`가 아닌 실행도 체크포인트가 있으면 재생할 수 있다(학습 중간 확인용). '선택
체크포인트'는 학습기가 검증 집합에서 사전 규칙으로 고른 것이며 `run:<실행 이름>`은 이것을 쓴다. 모델 이름을 못 찾는다는
오류가 나면 '실행' 열의 이름을 그대로 복사한다. 정보 등급이 `heuristic_guided`인 모델은 R1 안내 신호를 받는다(self와
섞어 읽지 않는다).
""")

# ============================================================================================ 4. 재생 실행
md("nb12-sec4", """
## 4. 재생 실행

모델마다 같은 (지도, 배치, 링크 시드)에서 에피소드 하나를 `Gen3Env`로 돌려 **재생 기록**(결정별 로봇 위치와 선택 목표,
링크 인접 행렬과 속도, 로봇별 믿음 탐색률, 무효 목표·충돌, 전송 지표, 일정 간격의 정보 보유 지도)을
`OUT_DIR/playback/<에피소드 키>/<모델 키>.json/.npz`에 저장한다. 같은 설정의 기록이 있으면 재사용한다.
`PLAYBACK_MODE="detached"`(기본)면 독립 프로세스 작업으로 돌리고(커널을 닫아도 계속), 모델 하나가 끝날 때마다 기록과
진행 파일이 저장되어 재접속할 수 있다. 아래 첫 셀은 상태만 보이고, 둘째 셀은 시작 전 공용 점검(GPU 소속, 커밋, CPU)과
재생 예상 커밋을 보이며, 셋째 셀이 실제로 시작한다. 셋째 셀은 시작 직전에 같은 점검을 다시 하고(커널 재생은 모델마다),
통과하지 못하면 시작하지 않는다.
""")

code("nb12-playback-status", """
# 이 셀이 하는 일: 모델별 재생 기록 유무(캐시)와 이 에피소드의 재생 작업 진행을 보인다(아무것도 돌리지 않는다).
# 바꿔도 되는 값: 없음.
# 실행 시간 대략: 1초.
_rows = []
for _m in MODEL_REFS:
    _b = nbs.record_base(PLAYBACK_DIR, EPISODE, _m, DECODER, TEMPERATURE)
    _rows.append({"모델": _m["label"], "기록": "있음(재사용)" if _b.with_suffix(".json").is_file() else "없음",
                  "파일": _b.name})
display(Markdown(nbc.table(_rows)))
_jobs = nbs.job_status(PLAYBACK_DIR, EPISODE)
display(Markdown(nbc.table([{k: v for k, v in j.items() if not k.startswith("_")} for j in _jobs])
                 if _jobs else "(이 에피소드의 재생 작업 없음)"))
for _j in _jobs[:1]:
    if _j.get("_log"):
        _lines = nbt.tail_lines(_j["_log"], 5)
        if _lines:
            print("최근 작업 표준 출력 끝:\\n" + "\\n".join(_lines))
""")

code("nb12-playback-check", """
# 이 셀이 하는 일: 재생 시작 전 공용 점검(동시 재생 수, GPU 소속, 커밋, cpu_gate)과 재생 예상 커밋을 보인다(아무것도 돌리지 않는다).
# 바꿔도 되는 값: 2절의 PLAYBACK_EXPECTED_COMMIT_GB, COMMIT_RESERVE_GB, GPU_BUSY_MIB, GPU_FOREIGN_MB_LIMIT, CHECK_CPU_GATE.
# 실행 시간 대략: 5~15초(nvidia-smi, cpu_gate 표본).
_pf = nbs.playback_preflight(ROOT, PLAYBACK_DIR, EPISODE, **PLAYBACK_CHECK_KW)
display(Markdown(nbc.table(_pf.rows)))
if _pf.reasons:
    display(Markdown("**재생을 막는 이유**" + "".join(f"<br>- {r}" for r in _pf.reasons)))
else:
    print("점검 통과. 시작 셀은 시작 직전에 같은 점검을 다시 한다.")
""")

code("nb12-playback-run", """
# 이 셀이 하는 일: RUN_PLAYBACK=True일 때만 기록이 없는(또는 RERUN_PLAYBACK이면 전부) 모델을 재생한다.
# 바꿔도 되는 값: 2절의 RUN_PLAYBACK, RERUN_PLAYBACK, PLAYBACK_MODE. (이 셀은 점검 도구에서 실행하지 않는다)
# 실행 시간 대략: detached는 수 초, kernel은 모델당 수 초~수 분.
#   detached: 독립 프로세스 작업을 시작하고 바로 돌아온다(위 셀을 다시 실행해 진행을 본다).
#   kernel: 이 커널에서 차례로 돌린다(작은 설정에서만 권장).
#   두 방식 모두 시작 직전에 공용 점검(nbs.playback_preflight)을 다시 하고, 통과하지 못하면 시작하지 않는다.
if RUN_PLAYBACK:
    _todo = [m for m in MODEL_REFS if RERUN_PLAYBACK or nbs.load_record(
        nbs.record_base(PLAYBACK_DIR, EPISODE, m, DECODER, TEMPERATURE)) is None]
    _alive = [j for j in nbs.job_status(PLAYBACK_DIR, EPISODE) if j["_alive"]]
    if _alive:
        print("이 에피소드의 재생 작업이 이미 돌고 있다:", _alive[0]["작업"], "(끝난 뒤 다시 실행한다)")
    elif not _todo:
        print("모든 모델의 기록이 이미 있다(재사용). 다시 돌리려면 RERUN_PLAYBACK=True.")
    elif PLAYBACK_MODE not in ("detached", "kernel"):
        raise ValueError("PLAYBACK_MODE는 detached 또는 kernel.")
    else:
        PLAYBACK_PREFLIGHT = nbs.playback_preflight(ROOT, PLAYBACK_DIR, EPISODE, **PLAYBACK_CHECK_KW)   # 시작 직전 점검
        display(Markdown(nbc.table(PLAYBACK_PREFLIGHT.rows)))
        if not PLAYBACK_PREFLIGHT.ok:
            display(Markdown("**재생을 시작하지 않았다(점검 실패)**" + "".join(f"<br>- {r}" for r in PLAYBACK_PREFLIGHT.reasons)))
        elif PLAYBACK_MODE == "detached":
            _job = nbs.write_job(PLAYBACK_DIR, ROOT, EPISODE, _todo, decoder=DECODER, temperature=TEMPERATURE,
                                 rerun=RERUN_PLAYBACK, allow_manifest_mismatch=ALLOW_MANIFEST_MISMATCH)
            display(Markdown(nbc.table([nbs.start_job(_job, enabled=True, root=ROOT, preflight_report=PLAYBACK_PREFLIGHT)])))
        else:
            for _i, _m in enumerate(_todo):
                if _i:                                  # 커널 재생은 모델마다 다시 점검한다(앞 모델이 메모리를 늘렸을 수 있다)
                    PLAYBACK_PREFLIGHT = nbs.playback_preflight(ROOT, PLAYBACK_DIR, EPISODE, **PLAYBACK_CHECK_KW)
                    if not PLAYBACK_PREFLIGHT.ok:
                        display(Markdown(f"**{_m['label']}부터 재생하지 않았다(점검 실패)**"
                                         + "".join(f"<br>- {r}" for r in PLAYBACK_PREFLIGHT.reasons)))
                        break
                _r, _how = nbs.get_or_run(ROOT, PLAYBACK_DIR, _m, EPISODE, run=True, rerun=RERUN_PLAYBACK,
                                          decoder=DECODER, temperature=TEMPERATURE,
                                          allow_manifest_mismatch=ALLOW_MANIFEST_MISMATCH,
                                          preflight_report=PLAYBACK_PREFLIGHT)
                print(f"{_m['label']}: {_how} ({_r['meta']['wall_seconds']:.1f}s)")
else:
    print("RUN_PLAYBACK=False: 재생하지 않았다. 저장된 기록만 아래 절에서 읽는다.")
""", tag=SKIP)

md("nb12-sec4-read", """
**결과를 읽는 법.** 시작 셀은 먼저 점검 표를 보인다. '재생을 시작하지 않았다(점검 실패)'가 나오면 이유를 고친다: 다른
프로젝트 GPU 프로세스나 소속 미확인 GPU 점유(그 작업이 끝난 뒤), 커밋 여유 부족(다른 작업이 끝나기를 기다리거나 지평·팀
크기를 줄인다), 이미 도는 재생 작업. 독립 프로세스로 시작하면 작업 파일 이름, pid, 표준 출력 파일이 나온다. 위 상태 셀을 다시 실행하면
'진행'(끝난 모델 수/전체)과 '현재 모델'이 보인다. '중단(비정상 종료)'은 작업 프로세스가 기록 없이 끝난 것이며 표준 출력
끝에서 원인을 본다. 이미 끝난 모델의 기록은 남아 있으므로 `RUN_PLAYBACK=True`로 다시 실행하면 남은 모델만 돈다. 정책이 행동
마스크 밖을 고르면 하네스가 오류로 멈춘다(그 모델의 결과를 쓰지 말고 보고한다). 학습 모델이 "저장된 실행 manifest와 ... 다르다"로
실패하면 학습 뒤 지도 스위트, 링크 조건 정의, 소스 파일 중 하나가 바뀐 것이다. 의도한 변경일 때만 2절 `ALLOW_MANIFEST_MISMATCH=True`로
두고 다시 시작한다(차이는 기록 메타에 남는다).
""")

# ============================================================================================ 5. 비교 표
md("nb12-sec5", """
## 5. 한눈에 비교 표

**단일 에피소드 결과다. 성능 비교가 아니라 동작 확인이며, 성능은 노트북 13에서 본다.** D95는 탐색률 0.95에 처음 닿은
결정 수(못 닿으면 '검열'), 이동 거리는 모든 로봇의 합(m), 겹침 비율은 두 대 이상이 스스로 발견한 칸의 비율, 전송 지표는
합성 링크·전송 모형의 값이다.
""")

code("nb12-compare", """
# 이 셀이 하는 일: 저장된 재생 기록(RECORDS)을 읽어 모델별 한눈에 비교 표를 보인다(환경을 부르지 않는다).
# 바꿔도 되는 값: 없음(2절 변수로 정한 에피소드의 기록을 읽는다).
# 실행 시간 대략: 1초(기록 수에 비례).
RECORDS = []
for _m in MODEL_REFS:
    _r = nbs.load_record(nbs.record_base(PLAYBACK_DIR, EPISODE, _m, DECODER, TEMPERATURE))
    if _r is not None:
        RECORDS.append(_r)
_missing = [m["label"] for m in MODEL_REFS if m["label"] not in {r["meta"]["model"]["label"] for r in RECORDS}]
display(Markdown(f"**{nbs.SINGLE_EPISODE_NOTE}**"))
display(Markdown(f"*{nbs.PAIRING_NOTE}*"))
if RECORDS:
    display(Markdown(nbc.table(nbs.summary_rows(RECORDS))))
if _missing:
    print("기록이 없는 모델(4절에서 재생):", ", ".join(_missing))
""")

md("nb12-sec5-read", """
**결과를 읽는 법.** 같은 줄에 있는 모델들은 지도·배치·그늘 난수가 같다. 한 에피소드의 D95 차이는 우연일 수 있으므로 순위로
읽지 않는다. '정보 등급'이 다른 모델(self, heuristic_guided, train_privileged)은 섞어 결론 내지 않는다. 무효 목표나 충돌이
기준선보다 눈에 띄게 많으면 7절 진단에서 어느 구간인지 확인한다.
""")

# ============================================================================================ 6. 애니메이션과 장면
md("nb12-sec6", """
## 6. 애니메이션과 장면

모델마다 (a) GIF: 지도(검은 벽), 최근 경로 꼬리, 링크 연결선(색은 속도의 로그, 밝을수록 빠름), 정보 보유 지도(파랑이 진할수록
그 칸을 아는 로봇이 많다), 선택 목표(x), (b) 1x3 그림: 지도·전체 경로, 탐색률 곡선(팀 전체, 로봇 믿음 평균·최소), 링크
그래프 성분 수, (c) 모델들을 나란히 놓은 비교 판. 방법 모듈이 시각화 훅(`describe_visual`, 선택)을 주면 GIF에 모듈 표시(예:
M1 노드 후보)를 더한다. 지금 등록된 모듈에는 훅이 없어서 건너뛴다(기록의 `visual_hooks`가 0).
""")

code("nb12-scenes", """
# 이 셀이 하는 일: 모델별 1x3 장면 그림(진단 구간을 칠함)을 보인다. 그림은 보인 뒤 바로 닫는다.
# 바꿔도 되는 값: 2절의 DIAG.
# 실행 시간 대략: 모델당 1~2초.
DIAGS = [nbs.diagnose(_r, **DIAG) for _r in RECORDS]
if not RECORDS:
    print("그릴 재생 기록이 없다(4절에서 재생).")
for _r, _d in zip(RECORDS, DIAGS):
    _fig = nbs.scene_figure(_r, _d)
    plt.show()
    plt.close(_fig)
""")

code("nb12-gifs", """
# 이 셀이 하는 일: SHOW_GIFS=True면 모델별 GIF를 메모리에서 만들어 보인다(파일은 8절에서만 쓴다).
# 바꿔도 되는 값: 2절의 SHOW_GIFS, MAX_FRAMES, GIF_FPS.
# 실행 시간 대략: 모델당 5~20초(프레임 수에 비례).
if SHOW_GIFS:
    for _r in RECORDS:
        _data = nbs.render_gif(_r, max_frames=max(MAX_FRAMES, 120), fps=GIF_FPS)
        display(Markdown(f"**{_r['meta']['model']['label']}** (훅 {_r['meta'].get('visual_hooks', 0)}개, {GIF_FPS:g} fps)"))
        display(HTML(nbs.gif_html(_data)))
        del _data
else:
    print("SHOW_GIFS=False: GIF를 그리지 않았다.")
""")

code("nb12-board", """
# 이 셀이 하는 일: 같은 시드의 모델들을 나란히 놓은 비교 판(위 지도·경로, 아래 탐색률 곡선).
# 바꿔도 되는 값: 없음.
# 실행 시간 대략: 1~3초.
if RECORDS:
    _fig = nbs.comparison_board(RECORDS)
    plt.show()
    plt.close(_fig)
else:
    print("비교할 기록이 없다.")
""")

md("nb12-sec6-read", """
**결과를 읽는 법.** GIF에서 로봇들이 같은 곳으로 몰리거나(x가 겹침) 같은 자리에서 맴돌면 7절 진단에서 그 구간을 확인한다.
탐색률 그림에서 팀 전체(검정)와 로봇 믿음 평균(파랑)의 간격이 크면 지도 정보가 팀에 늦게 퍼지는 것이다(링크 단절이나 낮은
속도). 성분 수가 1보다 큰 구간이 길면 팀이 여러 무리로 나뉜 것이다. 비교 판은 같은 배치에서 시작한 모습을 나란히 보여 줄
뿐 성능 순위가 아니다.
""")

# ============================================================================================ 7. 장면 진단
md("nb12-sec7", """
## 7. 장면 진단

진단은 저장된 재생 기록에서만 계산한다(환경을 다시 부르지 않는다). 항목: **같은 목표 겹침**(다른 로봇과 목표 칸이 같음,
근접은 `near_radius` 칸 안), **막힌 이동**(목표가 제자리가 아닌데 그 결정에서 0칸 이동), **맴돌기(고착)**(`stuck_window` 결정
동안 순 변위가 `stuck_cells` 칸 이하), **링크 단절 구간**(통신 성분 수 > 1, 성분 수 변화 횟수), **지도 정보 늦게 도착**
(팀 전체 탐색률 - 로봇 믿음 평균이 `gap_threshold` 이상).
""")

code("nb12-diagnose", """
# 이 셀이 하는 일: 모델별 진단 요약 표, 긴 구간 목록, 진단 시계열 그림(구간 칠함)을 보인다.
# 바꿔도 되는 값: 2절의 DIAG.
# 실행 시간 대략: 1~3초.
if RECORDS:
    display(Markdown(nbc.table(nbs.diagnosis_rows(RECORDS, DIAGS))))
    _segs = [s for _r, _d in zip(RECORDS, DIAGS) for s in nbs.segment_rows(_r, _d, limit=5)]
    display(Markdown(nbc.table(_segs) if _segs else "(문턱을 넘는 구간 없음)"))
    for _r, _d in zip(RECORDS, DIAGS):
        _fig = nbs.diagnosis_figure(_r, _d)
        plt.show()
        plt.close(_fig)
else:
    print("진단할 기록이 없다.")
""")

md("nb12-sec7-read", """
**결과를 읽는 법.** '같은 목표 결정 비율'이 높으면 로봇들이 같은 frontier를 노린다(조율 부족). '막힌 이동'이 많으면 경로가
막히거나 서로 길을 막는다. '고착 로봇 수'는 한 자리에 머문 로봇 수이며 탐색이 끝난 뒤의 정지도 포함될 수 있다(탐색률 곡선과
함께 본다). '링크 단절 결정 비율'과 '최대 정보 격차'는 합성 링크 조건에서의 정보 확산 상태다. 문턱(`DIAG`)은 진단용이며 결과를
본 뒤 바꿔도 성능 결론과 무관하다(성능 판정은 노트북 13의 사전등록 규칙).
""")

# ============================================================================================ 8. 저장
md("nb12-sec8", """
## 8. 저장

`SAVE_OUTPUTS=True`일 때만 모델별 GIF(`<모델>.gif`), 장면 그림(`<모델>_scene.png`), 진단 그림(`<모델>_diagnosis.png`)과
비교 판(`comparison_board.png`)을 `OUT_DIR/figures/<에피소드 키>/`에 쓰고 목록을 출력한다. 같은 이름이 있으면
`SAVE_OUTPUTS_OVERWRITE=True`가 아닌 한 거부한다. 재생 기록 자체는 4절에서 이미 저장되어 있다.
""")

code("nb12-save", """
# 이 셀이 하는 일: SAVE_OUTPUTS=True면 GIF와 그림을 쓰고 목록을 출력한다.
# 바꿔도 되는 값: 2절의 SAVE_OUTPUTS, SAVE_OUTPUTS_OVERWRITE, MAX_FRAMES.
# 실행 시간 대략: 꺼져 있으면 0초, 켜면 모델당 5~20초.
FIG_DIR = nbc.safe_join(OUT_DIR, "figures", nbs.episode_key(EPISODE))
_written = nbs.save_outputs(RECORDS, DIAGS, FIG_DIR, enabled=SAVE_OUTPUTS, max_frames=max(MAX_FRAMES, 120),
                            fps=GIF_FPS, overwrite=SAVE_OUTPUTS_OVERWRITE)
if _written:
    print(f"{len(_written)}개 파일을 썼다:")
    for _p in _written:
        print("  ", _p)
else:
    print("SAVE_OUTPUTS=False 또는 기록 없음: 아무 파일도 쓰지 않았다. 위치:", FIG_DIR)
""")

md("nb12-sec8-read", """
**결과를 읽는 법.** "이미 있다" 오류는 덮어쓰기 방지다. 다른 시드·조건의 그림은 에피소드 키가 달라 다른 폴더에 저장된다.
""")

# ============================================================================================ 9. 다음 단계
md("nb12-sec9", """
## 9. 다음 단계

1. 동작이 이상한 모델(마스크 오류, 고착, 과도한 겹침)은 노트북 11의 학습 곡선과 카드를 다시 본다.
2. 다른 조건(예: `CONDITION="cluttered"`, `"subghz"`)과 시드로 몇 장면을 더 본다(같은 에피소드 키는 재사용된다).
3. **노트북 13**(`13_gen2_benchmark.ipynb`)에서 여러 지도·시드의 짝 비교(비, 차이, 층화 부트스트랩 구간, 개선 확률),
   열화 사다리와 2x2 일반화, 정보 등급별 결과를 본다. 판정은 사용자가 동결한 사전등록 규칙을 따른다.
""")

code("nb12-next", """
# 이 셀이 하는 일: 이 에피소드의 기록 수와 위치, 노트북 13으로 넘길 정보(에피소드 키, 모델 목록)를 요약한다.
# 바꿔도 되는 값: 없음.
# 실행 시간 대략: 1초 미만.
print("에피소드 키:", nbs.episode_key(EPISODE), "| 기록", len(RECORDS), "/", len(MODEL_REFS))
print("재생 기록 폴더:", PLAYBACK_DIR / nbs.episode_key(EPISODE))
print("노트북 13에서는 같은 모델 목록(MODELS)과 여러 지도·시드로 벤치마크한다.")
""")

md("nb12-sec9-read", """
**결과를 읽는 법.** 기록 수가 모델 수보다 적으면 4절에서 남은 모델을 재생한다. 이 노트북의 결과는 단일 에피소드의 동작
확인이며 논문 결과표에 쓰지 않는다.
""")

# ============================================================================================ 10. 저장된 결과 보기(역할 노트북 전용)
md("view-md", """
### 10. 저장된 결과 보기

이 소절은 계산하지 않고 이미 저장된 재생 기록만 읽는다. 출력 폴더 아래의 재생 기록(`simulate_*/playback/<에피소드 키>/<모델>.json`)을 찾아
에피소드별 모델 요약 표를 보인다. 결과가 없으면 무엇을 켜면 되는지 안내만 하고 아무것도 만들지 않는다. 재생을 만들어 저장하는 셀은
4소절이며 `RUN_PLAYBACK`을 켰을 때만 돌린다.
""", scope="role")

code("view", """
# 이 셀이 하는 일: 저장된 결과 보기. 출력 폴더 아래의 재생 기록(playback/<에피소드 키>/<모델>.json)을 찾아 에피소드별 모델 요약 표를 보인다(계산하지 않음).
# 바꿔도 되는 값: VIEW_SUBDIR(출력 폴더 안의 하위 폴더 상대 경로, None이면 전부), VIEW_MAX_FOLDERS.
# 실행 시간 대략: 1~3초(기록 수에 비례, 파일 읽기만).
from scripts.governance.lib_results import access_result

VIEW_SUBDIR = None                # 예: "simulate_12". None이면 출력 폴더 전체에서 찾는다
VIEW_MAX_FOLDERS = 5              # 한 번에 보일 에피소드 폴더 수 상한

VIEW_ROOT = nbc.output_root(ROOT)                      # MA_SLAM_GEN3_OUT, 없으면 프로젝트 루트 기준 outputs/gen3
_pats = ("playback/*", "*/playback/*", "*/*/playback/*", "playback_*/*", "*/playback_*/*")
VIEW_TARGETS = sorted({p.relative_to(VIEW_ROOT).as_posix() for pat in _pats for p in (VIEW_ROOT.glob(pat) if VIEW_ROOT.is_dir() else [])
                       if p.is_dir() and any(p.glob("*.json"))})
if VIEW_SUBDIR:
    VIEW_TARGETS = [r for r in VIEW_TARGETS if r.startswith(VIEW_SUBDIR.strip("/") + "/")]
if not VIEW_TARGETS:                                   # 없으면 2소절의 재생 기록 위치를 안내한다
    VIEW_TARGETS = [(VIEW_SUBDIR.strip("/") if VIEW_SUBDIR else globals().get("OUT_SUBDIR", "simulate_12")) + "/playback/"]


def _read_records(path):
    recs = [nbs.load_record(p.with_suffix("")) for p in sorted(path.glob("*.json"))]
    return [r for r in recs if r is not None]


for _rel in VIEW_TARGETS[:VIEW_MAX_FOLDERS]:
    _recs, _state = access_result(VIEW_ROOT, _rel.rstrip("/") + "/", read=_read_records, label="재생 기록(4소절 RUN_PLAYBACK=True로 재생)")
    if _recs is None:
        display(Markdown(_state.message))
    elif not _recs:
        display(Markdown("**" + _rel + "**: 읽을 수 있는 재생 기록이 없다(형식이 다르거나 배열 파일 .npz가 없다)."))
    else:
        display(Markdown(f"**{_rel}**: 모델 {len(_recs)}개"))
        display(Markdown(nbc.table(nbs.summary_rows(_recs))))
""", scope="role")

md("view-read", """
**결과를 읽는 법.** 폴더 이름의 해시는 에피소드 키(지도, 집합, 시드, 팀 크기, 조건, 최대 결정 수, 프레임 간격)이고, 표는 그 에피소드를 모델마다 한 번씩
재생한 요약이다. 모델 사이의 D95 차이는 에피소드 하나의 값이므로 성능 순위로 읽지 않는다(성능 비교는 `04_benchmark`). 안내가 보이면 4소절에서
`RUN_PLAYBACK = True`로 재생한 뒤 이 셀을 다시 실행한다. 이 셀은 파일을 만들지 않고 재생하지도 않는다.
""", scope="role")

# ============================================================================================ 공개 함수 및 역할 노트북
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
    """역할 노트북 코드 셀의 ``nbc.table(...)`` 호출에 ``nowrap_first=True``를 더한다."""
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


#: 역할 노트북의 통합 절 번호(0~5절 + 하위 번호)에 맞춰 옛 코드 셀의 주석·안내 문구가 가리키는 절 번호를 바꾼다.
#: 옛 노트북 12의 절 번호(2절 재생 변수, 3절 모델 스캔, 4절 재생 실행, 6절 애니메이션, 8절 저장 등)가 이 목록의 왼쪽 문구다.
SECTION_REF_REPLACEMENTS = (
    ("# 바꿔도 되는 값: 없음(2절 변수로", "# 바꿔도 되는 값: 없음(1.1절 변수로"),
    ("# 바꿔도 되는 값: 2절의 ", "# 바꿔도 되는 값: 1.1절의 "),
    ("# 학습 모델 예: \"run:<3절 '실행' 열 이름>\"", "# 학습 모델 예: \"run:<1.2절 '실행' 열 이름>\""),
    ("# 6절에서 GIF를 화면에 보인다(저장은 8절 SAVE_OUTPUTS)", "# 4절에서 GIF를 화면에 보인다(저장은 5.1절 SAVE_OUTPUTS)"),
    ("RUN_PLAYBACK = False              # 4절:", "RUN_PLAYBACK = False              # 2.3절:"),
    ("RERUN_PLAYBACK = False            # 4절:", "RERUN_PLAYBACK = False            # 2.3절:"),
    ("SAVE_OUTPUTS = False              # 8절:", "SAVE_OUTPUTS = False              # 5.1절:"),
    ("SAVE_OUTPUTS_OVERWRITE = False    # 8절:", "SAVE_OUTPUTS_OVERWRITE = False    # 5.1절:"),
    ("ALLOW_MANIFEST_MISMATCH = False   # 4절:", "ALLOW_MANIFEST_MISMATCH = False   # 2.3절:"),
    ("force_unchecked=FORCE_START_UNCHECKED)   # 4절 공용 점검 인자", "force_unchecked=FORCE_START_UNCHECKED)   # 2.2절 공용 점검 인자"),
    ("기록이 없는 모델(4절에서 재생):", "기록이 없는 모델(2.3절에서 재생):"),
    ("# 없으면 2소절의 재생 기록 위치를 안내한다", "# 없으면 1.1절의 재생 기록 위치를 안내한다"),
    ("label=\"재생 기록(4소절 RUN_PLAYBACK=True로 재생)\"", "label=\"재생 기록(2.3절 RUN_PLAYBACK=True로 재생)\""),
)

#: 옛 노트북 12에서 역할 노트북으로 올 때 모델별 소절(4절)과 합친 기록 요약(3.2)·진단 요약(3.4)으로 나뉘어 대신 들어간 셀
SPLIT_LEGACY_IDS = ("nb12-scenes", "nb12-gifs", "nb12-diagnose")


def update_section_refs(src: str) -> str:
    """옛 코드 셀의 절 번호 참조를 역할 노트북의 통합 절 번호로 바꾼다(코드는 건드리지 않고 주석·문구만 바뀐다)."""
    out = src
    for old, new in SECTION_REF_REPLACEMENTS:
        out = out.replace(old, new)
    return out


def _role_md(cell_id: str, text: str) -> dict:
    return {"cell_type": "markdown", "id": cell_id, "source": textwrap.dedent(text).strip("\n"), "tags": []}


def _role_code(cell_id: str, text: str, tag: str = LIGHT) -> dict:
    return {"cell_type": "code", "id": cell_id, "source": _inject_nowrap(textwrap.dedent(text).strip("\n")), "tags": [tag]}


def _role_legacy_code(cell_id: str) -> dict:
    c = _legacy_cell(cell_id)
    return {"cell_type": "code", "id": cell_id, "source": update_section_refs(_inject_nowrap(c["source"])), "tags": list(c["tags"])}


def _model_cells(number: str, label: str, description: str) -> list:
    """모델 하나의 소절: 제목·설명 마크다운과 ``show_model(label)`` 코드 셀(저장된 재생 기록만 읽는다)."""
    slug = re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-").lower()
    md_cell = _role_md(f"nb12-model-{slug}-md", f"##### {number} {label}\n\n- {description}")
    header = (f"# 이 셀이 하는 일: 모델 {label}의 요약 표, 그림 1(시뮬레이션), 대표 에피소드 재생 영상, 그림 2(학습·평가 진행), 그림 3(PPO 진단)을 보인다(저장된 기록만 읽는다).\n"
              "# 바꿔도 되는 값: 1.1절의 SHOW_GIFS.\n"
              "# 실행 시간 대략: 3~15초(GIF 포함).\n")
    code_cell = {"cell_type": "code", "id": f"nb12-model-{slug}", "source": header + f'show_model("{label}")',
                 "tags": [HEAVY]}
    return [md_cell, code_cell]


def _build_role_cells() -> list:
    """역할 노트북 ``05_mockup.ipynb`` Generation 3 절(사용자 수정 보존, 표 첫 열 nowrap, 글머리 기호 정리).
    조립기가 세대 절을 ``# Generation 3``으로 올리면서 아래 ``###``/``####`` 제목을 ``##``/``###``으로 1단계 승격한다."""
    return [
        # ------------------------------------------------------------------------------------ 절 소개 (사용자 수정 보존)
        _role_md("intro", f"""
        **Generation 3 모델별 시뮬레이션**
        - 이 절은 옛 노트북 12(`12_gen2_simulate.ipynb`)의 Generation 3 모델별 시뮬레이션 절이다.
        - 학습이 끝난 모델(`01_train`)과 비학습 기준선(R0, R0b, R1, R2, R3, R1+AB)을 **같은 (지도, 로봇 배치, 링크) 시드에서** 한 에피소드씩 돌려 재생 기록을 저장하고, 애니메이션·장면 그림·진단으로 나란히 비교한다.
        - **성능 비교는 `04_benchmark`의 Generation 3 절에서 한다.** 여기서는 동작을 눈으로 확인한다.
        - 재생 기록은 프로젝트 루트 기준 `outputs/gen3/simulate_*/playback/`에 저장된다.

        **옛 노트북 번호와 역할 노트북의 대응**
        - 이 절의 본문이 말하는 "노트북 11"은 아래 표로, "N절" 표기는 이 절 안의 소절 번호(`## N.`)로 읽는다.
        - 이 절은 옛 노트북 12의 절 번호(0~10)를 0~5절과 하위 번호로 통합했다. 옛 번호와의 대응은 다음과 같다.
          - 옛 2절 -> 1.1, 옛 3절 -> 1.2, 옛 4절 -> 2(2.1~2.3)
          - 옛 5절 -> 3.1~3.2, 옛 6절 -> 3.3과 4절(모델별), 옛 7절 -> 3.4와 4절(모델별)
          - 옛 8절 -> 5.1, 옛 9절 -> 5.2, 옛 10절(저장된 결과 보기) -> 5.3

        | 옛 노트북 | 역할 노트북 | 하는 일 |
        | :--- | :--- | :--- |
        | {_nw("10")} | `00_setup` | 실험 설계: 변수 선택, 미리보기, arm 행렬 |
        | {_nw("11")} | `01_train` | 학습: arm별 독립 프로세스 시작, 감시, 중단·재개, 모델 카드 |
        | {_nw("12")} | `05_mockup` | 모델별 시뮬레이션: 같은 시드 재생, 애니메이션, 장면 진단 |
        | {_nw("13")} | `04_benchmark` | 모델별 벤치마크: 같은 조건 평가, 짝 비교, 열화 사다리, 목표 판정 |
        """),

        # ------------------------------------------------------------------------------------ 0. 개요와 실행 안내 (사용자 수정 보존)
        _role_md("nb12-sec0", """
        ### 0. 개요 및 실행 환경

        #### 0.1 고지 및 실행 제한 사항

        <div style="border:3px solid #444; padding:12px; margin:8px 0;">
          <b>고지. 합성 링크 기반 모형 및 보류 시험 집합 제한</b>
          <ul style="margin:6px 0 0 0;">
            <li><b>합성 링크 모형:</b> 통신 링크는 로그 거리 경로 손실, 다중 벽 감쇠, 로그 정규 그늘 페이딩, SNR 기반 속도 선택 모형으로 만든 <b>"실제와 비슷하게 설계한 합성 링크"</b>다.</li>
            <li><b>보정 및 실측 여부:</b> 이 링크는 측정으로 보정되지 않았으며, 애니메이션의 연결선과 속도 역시 모형의 값일 뿐 실측이 아니다.</li>
            <li><b>보류 시험 집합 제한:</b> <code>test_id</code>, <code>test_family</code>, <code>test_external</code>, <code>test_arena</code>는 사용자가 사전등록을 동결한 기록 없이는 고를 수 없다.</li>
          </ul>
        </div>

        <div style="border:2px solid #c0504d; padding:12px; margin:8px 0;">
          <b>짝 비교의 한계.</b>
          <ul style="margin:6px 0 0 0;">
            <li><b>동일 난수 조건:</b> 같은 (지도, 에피소드 시드, 링크 조건)이면 지도, 로봇 배치, 링크 그늘 난수까지 모델 사이에서 같다.</li>
            <li><b>패킷 손실 불일치:</b> <b>패킷 손실 사건은 트래픽에 따라 손실 난수를 쓰는 순서가 달라 모델 사이에서 같지 않다.</b></li>
          </ul>
        </div>

        <div style="border:2px solid #444; padding:12px; margin:8px 0;">
          <b>실행 manifest(F2) 및 평가 조건 일치 검증</b>
          <ul style="margin:6px 0 0 0;">
            <li><b>실행 manifest 저장:</b> 학습 체크포인트에는 학습 때의 <code>run_manifest</code>(지도 스위트 내용 해시, 링크 조건 정의, 소스 파일 해시)가 저장된다.</li>
            <li><b>불일치 시 재생 거부(기본):</b> 재생도 평가와 같은 경로(<code>harness_setup</code>)를 쓰므로 <b>지도·조건·소스가 학습 때와 다르면 재생을 거부한다</b>.</li>
            <li><b>의도적 우회 방법:</b> 차이를 넘기려면 1.1절 <code>ALLOW_MANIFEST_MISMATCH=True</code>(노트북 11·13 스위치, 하네스 <code>--allow-manifest-mismatch</code>와 동일)를 쓴다.</li>
            <li><b>우회 사실 기록:</b> 스위치를 켠 사실은 작업 파일과 재생 기록 메타(<code>allow_manifest_mismatch</code>)에 남는다.</li>
            <li><b>차이 내역 기록:</b> 하네스가 찾은 차이는 결과 행의 <code>policy_meta.run_manifest_mismatch</code>에 남으며, 기준선 재생에는 영향이 없다.</li>
            <li><b>저장 기록 재사용 주의:</b> 이미 저장된 재생 기록은 스위치와 무관하게 재사용되므로, 스위치를 켜고 다시 돌리려면 <code>RERUN_PLAYBACK=True</code>로 둔다.</li>
            <li><b>모델 간 평가 조건 비교:</b> 모델 사이 비교 시 조건 일치는 <code>run_manifest</code>가 아니라 결과 행의 <code>eval_condition_sha256</code>(F4)으로 노트북 13이 검사한다.</li>
          </ul>
        </div>

        <div style="border:2px solid #444; padding:12px; margin:8px 0;">
          <b>자원 점검(F6).</b>
          <ul style="margin:6px 0 0 0;">
            <li><b>자원 소모 주의:</b> 재생도 CPU와 커밋을 쓰며, 16대·지평 1,200·큰 Arena 지도에서는 짧은 작업이라고 보장할 수 없다.</li>
            <li><b>시작 직전 공용 점검:</b> 2.3절의 재생 시작(독립 프로세스, 커널 재생 모두)은 공용 점검(<code>nbtools.train.preflight</code>, 용도 playback)을 시작 직전에 다시 한다.</li>
            <li><b>시작 차단 조건:</b> 다른 프로젝트 GPU 프로세스, 소속 미확인 GPU 점유, 커밋 부족(예상 커밋 + 예비 3 GB), 감시 프로젝트의 CPU 계산이 있으면 시작하지 않는다.</li>
            <li><b>함수 수준 이중 차단:</b> 시작 함수(<code>start_job</code>, <code>get_or_run</code>, <code>run_playback</code>)도 통과한 최신 점검 결과가 없으면 거부한다(셀이 점검을 빠뜨려도 막힘).</li>
            <li><b>순차 실행 원칙:</b> 재생 작업은 한 번에 하나만 돈다.</li>
          </ul>
        </div>
        """),

        _role_md("nb12-sec0-path", """
        #### 0.2 평가 경로

        - 학습된 모델: `sim2d_gen3.learn.evaluate`의 평가 경로(`eval_suite.py --policy gen2:<체크포인트>`와 같은 `harness_setup`, `PolicyActor`, critic 입력 없음)를 지난다.
        - 기준선: `scripts/gen3/eval_suite.py`의 정책 함수와 같은 경로를 지난다.

        > 에피소드 실행은 두 경우 모두 `eval_suite.run_episode`다. 기록기는 정책 호출과 환경 `step`을 감싸 상태를 읽기만 한다.
        """),

        _role_md("nb12-sec0-order", f"""
        #### 0.3 진행 순서

        | 절 | 내용 | 실행 스위치 | 시간 대략 |
        | :--- | :--- | :--- | :--- |
        | {_nw("**0**")} | 개요 및 실행 환경:<br>- 고지, 평가 경로, 진행 순서<br>- 실행 환경(Generation 3 도구) | 읽기 전용 | 1~3초 |
        | {_nw("**1**")} | 재생 변수 및 모델 구성:<br>- 1.1 **재생 변수 선택(핵심 셀)**: 모델, 지도 집합, 지도·배치 시드, 팀 크기, 링크 조건, 최대 결정 수, 디코더<br>- 1.2 모델 스캔 표(체크포인트, 기준선) | 스위치 정의 | 1~3초 |
        | {_nw("**2**")} | 재생 실행 및 기록 관리:<br>- 2.1 재생 기록 및 작업 상태 조회<br>- 2.2 재생 시작 전 자원 점검(GPU·커밋·CPU)<br>- 2.3 재생 실행(기본은 독립 프로세스, 저장본이 있으면 재사용) | `RUN_PLAYBACK`, `RERUN_PLAYBACK` | 점검 5~15초. 꺼짐 0초,<br>켜면 모델당 수 분<br>(16대, 1,200결정 기준 확인하지 못함) |
        | {_nw("**3**")} | 전체 모델 비교:<br>- 3.1 선택 모델 비교 표<br>- 3.2 저장된 재생 기록 전체 요약<br>- 3.3 같은 시드 나란히 비교 판<br>- 3.4 장면 진단 요약 | 읽기 전용 | 1~3초 |
        | {_nw("**4**")} | 모델별 시뮬레이션 결과(`04_benchmark` Generation 1 형식):<br>- 그림 1. 시뮬레이션(초기·종료)<br>- 대표 에피소드 재생 영상(마이크로스텝 GIF)<br>- 그림 2. 학습·평가 진행(학습 모델)<br>- 그림 3. PPO 진단(학습 모델) | 읽기 전용(GIF 표시는 `SHOW_GIFS`) | 모델당 3~15초(GIF) |
        | {_nw("**5**")} | 결과 저장 및 다음 단계:<br>- 5.1 그림·GIF 저장<br>- 5.2 다음 단계 안내<br>- 5.3 저장된 결과 보기 | `SAVE_OUTPUTS` | 저장 시 모델당 5~20초 |
        | {_nw("**6**")} | 하이브리드 공유 정책 시연(S3):<br>- 6.1 설계 요약<br>- 6.2 구현 상태 확인과 저장된 시연 보기(비교 판, 모드 전환 타임라인, 전체 폭 GIF) | 읽기 전용 | 모델당 5~20초(GIF) |
        | {_nw("**7**")} | Gen.3.8 모듈 목업(S4):<br>- 7.1 모듈 설계 요약<br>- 7.2 구현 상태와 목업 계획<br>- 7.3 재생 목업 결과(32 에피소드, 시연용)<br>- 7.4 합성 신호 목업<br>- 7.5 S4 평가 장면 재생(H37 대 기존 방법, 시연용) | 7.5만 `RUN_S4_SCENES`, `RERUN_S4_SCENES` | 저장본 읽기 5~30초.<br>켜면 에피소드당 1분 이상 |
        | {_nw("**8**")} | 로봇 사이 상호작용과 상황별 비교(시연용):<br>- 8.1 기록하는 상호작용과 비교군(규칙, 고장, 통신 방식)<br>- 8.2 비교군별 요약 표와 곡선<br>- 8.3 변형별 상호작용 자세히 보기(시간표, 로봇 쌍 행렬, 사건 표, GIF) | 8.1만 `RUN_SCENARIOS`, `RERUN_SCENARIOS` | 저장본 읽기 5~10초, GIF 변형당 20~60초.<br>켜면 11개 변형 15~30분 |

        - 셀은 위에서부터 차례로 실행한다.
        - **실행 증거의 범위:** 저장소의 이 파일은 조립기(`scripts/assembly/build_role_notebooks.py`)가 출력 없이 만든 것이다. 2026-11-19 J1a에서 F5 이전 판의 복사본(`outputs/gen3/real_scale_20261119/nb_exec/nb12_a_switches_off.ipynb`)을 실제 커널에서 스위치를 끈 채 실행해 "저장된 기록 없음" 경로만 확인했다. 실제 재생(16대, 지평 1,200, Arena 지도)의 시간과 메모리, F6의 자원 점검 셀은 합성 입력 시험으로만 확인했다.
        """),

        # ------------------------------------------------------------------------------------ 1. 실행 환경
        _role_md("nb12-sec1-gen3", """
        #### 0.4 실행 환경 (Generation 3 도구)

        - 앞의 공통 `## 1. 실행 환경` 셀이 프로젝트 루트(`ROOT`)를 찾는다.
        - 아래 셀은 그 `ROOT`로 Generation 3 노트북 도구(`sim2d_gen3.nbtools`)를 불러오고 패키지·스레드 표와 한글 글꼴 설정을 보인다.
        - 이 절의 나머지 셀은 여기서 불러온 도구와 `ROOT`를 쓴다.
        """),

        _role_legacy_code("nb12-env-gen3"),

        _role_md("nb12-sec1-read", """
        **결과를 읽는 법.**
        - '판정'이 `정상`이면 다음 절로 간다.
        - `torch`가 '아니오'면 학습된 모델은 재생할 수 없고 기준선만 재생할 수 있다.
        """),

        # ------------------------------------------------------------------------------------ 2. 재생 변수
        _role_md("nb12-sec2", f"""
        ### 1. 재생 변수 및 모델 구성

        - 이 절은 재생할 에피소드(지도, 시드, 팀 크기, 링크 조건)와 모델 목록을 정하고, 재생 가능한 모델을 스캔한다.
        - 값을 바꾼 뒤에는 1.1의 변수 셀부터 아래로 다시 실행한다.

        #### 1.1 재생 변수 선택 (이 노트북의 핵심 셀)

        | 변수 | 무엇 | 바꿀 때 주의 |
        | :--- | :--- | :--- |
        | {_nw("`MODELS`")} | 비교할 모델 목록: `"R0"`, `"R0b"`, `"R1"`, `"R2"`, `"R3"`, `"R1+AB"`, `"run:<실행 이름>"`(선택 체크포인트), `"run:<실행 이름>:last.pt"`, `"ckpt:<경로>"` | 학습 모델 이름은 1.2절 스캔 표의 '실행' 열. 비워 두면 기준선만 |
        | {_nw("`PLAYBACK_SET`")} | 지도 집합: `train_v2`(학습 확인용), `val_v2`(선택). 보류: `test_id`, `test_family`, `test_external`, `test_arena`(Arena 산업 OOD 보조) | 보류(`test_*`)는 `UNLOCK_RECORD`(FROZEN 기록) 없이는 거부 |
        | {_nw("`UNLOCK_RECORD`")} | 보류 집합용 FROZEN 기록 경로(기본 `None`) | runbook 단계 4의 경로를 직접 넣는다(spec의 `course.unlock_record`만 바꾸면 잠긴 채다, X5-04) |
        | {_nw("`MAP_INDEX`, `MAP_ID`")} | 지도(`MAP_ID`가 있으면 그것, 없으면 집합 안 순번) | 집합의 지도 id는 이름 순 |
        | {_nw("`EPISODE_SEED`")} | 지도·배치·그늘 난수 시드(모든 모델이 같은 값) | 짝 비교의 열쇠 |
        | {_nw("`N_ROBOTS`")} | 팀 크기 | 지도는 16대 프로필. 학습과 다른 크기면 학습 모델은 처음 보는 팀 크기다 |
        | {_nw("`CONDITION`, `CUSTOM_CONDITIONS`")} | 링크 조건(열화 사다리 이름) | 이름은 노트북 10 4절 (f) 표. 정보 구조 I0만 |
        | {_nw("`MAX_DECISIONS`")} | 최대 결정 수(지평) | 1,200이면 16대에서 모델당 수 분 걸릴 수 있다 |
        | {_nw("`DECODER`, `TEMPERATURE`")} | 학습 모델 디코더(`None`이면 spec 값, `argmax` 또는 `sample`+온도) | 기준선은 결정적이다 |
        | {_nw("`MAX_FRAMES`, `GIF_FPS`, `SHOW_GIFS`")} | 애니메이션 프레임 수 상한, 속도, 화면 표시 | 프레임이 많을수록 기록·GIF가 커진다 |
        | {_nw("`DIAG`")} | 진단 문턱(근접 반경, 고착 창·칸, 정보 격차 문턱, 최소 구간 길이) | 3.4절, 4절 |
        | {_nw("`PLAYBACK_MODE`")} | `"detached"`(독립 프로세스, 기본) 또는 `"kernel"`(커널 안, 작은 설정용) | 긴 재생은 독립 프로세스로. 두 방식 모두 시작 전 점검을 거친다 |
        | {_nw("`PLAYBACK_EXPECTED_COMMIT_GB`, `COMMIT_RESERVE_GB`")} | 재생 한 프로세스의 예상 커밋(`None`이면 팀·지평·지도 크기로 추정)과 시작 뒤 예비분(3.0 GB) | 2.2절 점검 표의 '재생 예상 커밋' 줄에 근거가 나온다 |
        | {_nw("`GPU_BUSY_MIB`, `GPU_FOREIGN_MB_LIMIT`, `CHECK_CPU_GATE`")} | GPU 점유 한도, 소속 불명 GPU 점유 한도(4,096 MiB), `cpu_gate` 사용 | 노트북 11·13과 같은 공용 점검 |
        | {_nw("`FORCE_START_UNCHECKED`")} | 점검 "확인하지 못함"을 의도적으로 우회할지(기본 `False`) | 작업 파일·시작 기록에 `forced_unchecked`로 남는다. 실제로 막힌 점검은 넘기지 않는다 |
        | {_nw("`OUT_SUBDIR`, `TRAIN_OUT_ROOT`")} | 재생 기록·출력 폴더, 학습기 출력 뿌리(`outputs/gen3` 아래 상대 이름, 기본 `learn`, 실제 규모 학습은 `real_scale_20261119/learn_pilot`) | 상대 이름만 |
        | {_nw("`ALLOW_MANIFEST_MISMATCH`")} | 학습 체크포인트의 실행 manifest 불일치 허용 여부(기본 `False`: 거부, F5) | 허용 시 작업 파일·재생 기록에 남는다. 기준선에는 영향 없음 |
        | {_nw("실행 스위치")} | `RUN_PLAYBACK`, `RERUN_PLAYBACK`, `SAVE_OUTPUTS`, `SAVE_OUTPUTS_OVERWRITE`, `RUN_S4_SCENES`, `RERUN_S4_SCENES` | 모두 기본 `False` |
        """),

        _role_legacy_code("nb12-vars"),

        _role_md("nb12-sec2-read", """
        **결과를 읽는 법.**
        - 표의 '에피소드 키'는 (지도, 집합, 시드, 팀 크기, 조건, 최대 결정 수, 프레임 간격)의 해시이며, 같은 키의 재생 기록은 다시 계산하지 않고 읽는다.
        - `PLAYBACK_SET`에 보류 집합을 넣으면 동결 기록 없이는 "보류 집합이다"로 멈추는 것이 정상이다.
        - `frame_every`는 정보 보유 지도를 몇 결정마다 저장하는지다(`MAX_FRAMES`에서 계산).
        """),

        # ------------------------------------------------------------------------------------ 3. 모델 스캔 표
        _role_md("nb12-sec3", """
        #### 1.2 모델 스캔: 학습 체크포인트 및 비학습 기준선

        - 학습기 출력 뿌리의 `model/<실행 이름>/`에서 체크포인트와 `spec.json`이 있는 실행을 찾는다(파일만 읽는다).
        - 비학습 기준선은 학습이 없고 정보 등급은 모두 `self`다.
        - 1.1절 `MODELS` 목록이 이 표의 이름으로 해석된다.
        """),

        _role_legacy_code("nb12-scan"),

        _role_md("nb12-sec3-read", """
        **결과를 읽는 법.**
        - '상태'가 `COMPLETED`가 아닌 실행도 체크포인트가 있으면 재생할 수 있다(학습 중간 확인용).
        - '선택 체크포인트'는 학습기가 검증 집합에서 사전 규칙으로 고른 것이며 `run:<실행 이름>`은 이것을 쓴다.
        - 모델 이름을 못 찾는 오류가 나면 '실행' 열의 이름을 그대로 복사한다.
        - 정보 등급이 `heuristic_guided`인 모델은 R1 안내 신호를 받으므로 `self` 모델과 섞어 읽지 않는다.
        """),

        # ------------------------------------------------------------------------------------ 4. 재생 실행
        _role_md("nb12-sec4", """
        ### 2. 재생 실행 및 기록 관리

        - 모델마다 같은 (지도, 배치, 링크 시드)에서 에피소드 하나를 `Gen3Env`로 돌려 **재생 기록**(로봇 위치·선택 목표·링크 인접 행렬·속도·믿음 탐색률·무효 목표·충돌·전송 지표·정보 보유 지도)을 `OUT_DIR/playback/<에피소드 키>/<모델 키>.json/.npz`에 저장한다.
        - 같은 설정의 기록이 이미 있으면 재사용한다.
        - `PLAYBACK_MODE="detached"`(기본)면 독립 프로세스 작업으로 실행되어 커널을 닫아도 계속되며, 모델 하나가 끝날 때마다 기록과 진행 파일이 저장된다.
        - 2.1은 캐시·진행 상태만 조회하고, 2.2는 시작 전 공용 점검(GPU·커밋·CPU)과 예상 커밋을 보이며, 2.3이 실제로 시작한다(시작 직전 점검 재확인).
        """),

        _role_md("nb12-sec4-status", """
        #### 2.1 재생 기록 및 작업 상태 조회

        - 모델별 재생 기록 유무(캐시)와 이 에피소드의 재생 작업 진행 상태를 보인다.
        - 아무것도 돌리지 않는다.
        """),

        _role_legacy_code("nb12-playback-status"),

        _role_md("nb12-sec4-check", """
        #### 2.2 재생 시작 전 자원 점검

        - 동시 재생 수, GPU 소속, 커밋, `cpu_gate`를 점검하고 재생 예상 커밋을 보인다.
        - 아무것도 돌리지 않는다.
        """),

        _role_legacy_code("nb12-playback-check"),

        _role_md("nb12-sec4-run", """
        #### 2.3 재생 실행

        - `RUN_PLAYBACK=True`일 때만 기록이 없는 모델(또는 `RERUN_PLAYBACK=True`이면 전부)을 재생한다.
        - 시작 직전에 2.2와 같은 공용 점검을 다시 하고, 통과하지 못하면 시작하지 않는다.
        """),

        _role_legacy_code("nb12-playback-run"),

        _role_md("nb12-sec4-read", """
        **결과를 읽는 법.**
        - 시작 셀은 먼저 점검 표를 보인다. '재생을 시작하지 않았다(점검 실패)'가 나오면 GPU 점유·커밋 여유·중복 재생 작업 원인을 먼저 해소한다.
        - 독립 프로세스로 시작하면 작업 파일 이름, pid, 표준 출력 파일이 출력되며, 위 상태 셀을 다시 실행해 '진행'(끝난 모델 수/전체)과 '현재 모델'을 확인한다.
        - '중단(비정상 종료)'은 기록 없이 프로세스가 끝난 상태다. 이미 끝난 모델 기록은 유지되므로 `RUN_PLAYBACK=True`로 다시 실행하면 남은 모델만 돈다.
        - 정책이 행동 마스크 밖을 고르면 하네스가 오류로 멈춘다(해당 모델 결과는 사용하지 않고 보고한다).
        - 학습 모델이 "저장된 실행 manifest와 ... 다르다"로 실패하면 학습 뒤 지도·조건·소스 중 하나가 바뀐 것이며, 의도한 변경일 때만 1.1절 `ALLOW_MANIFEST_MISMATCH=True`로 두고 다시 시작한다.
        """),

        # ------------------------------------------------------------------------------------ 3. 전체 모델 비교
        _role_md("nb12-sec5", """
        ### 3. 전체 모델 비교

        - 같은 에피소드에서 재생한 모델들을 표와 비교 판으로 한눈에 비교한다.
        - 모든 값은 저장된 재생 기록에서 읽으며 환경을 다시 부르지 않는다.
        - **단일 에피소드 결과다. 성능 비교가 아니라 동작 확인이며, 성능은 `04_benchmark`에서 본다.**

        #### 3.1 선택 모델 비교 표 (`MODELS` 기준)

        - 1.1절 `MODELS`로 고른 모델만 보인다.
        - 지표 의미:
          - **D95**: 팀 탐색률 0.95에 처음 닿은 결정 수(못 닿으면 '검열')
          - **이동 거리**: 모든 로봇의 이동 거리 합(m)
          - **겹침 비율**: 두 대 이상이 스스로 발견한 칸의 비율
          - **전송 지표**: 합성 링크·전송 모형의 값
        """),

        _role_legacy_code("nb12-compare"),

        _role_md("nb12-sec5-read", """
        **결과를 읽는 법.**
        - 같은 표의 모델들은 지도·배치·그늘 난수가 같다. 한 에피소드의 D95 차이는 우연일 수 있으므로 순위로 읽지 않는다.
        - '정보 등급'이 다른 모델(`self`, `heuristic_guided`, `train_privileged`)은 섞어 결론 내지 않는다.
        - 무효 목표나 충돌이 기준선보다 눈에 띄게 많으면 3.4절과 4절의 모델별 진단에서 어느 구간인지 확인한다.
        """),

        _role_md("nb12-all-md", """
        #### 3.2 저장된 재생 기록 전체 요약 (비학습 기준선 및 학습 모델)

        - 이 에피소드 폴더에 저장된 모든 모델의 재생 기록을 읽어 `RECORDS`에 합친다.
        - 순서는 비학습 기준선(`R0`, `R0b`, `R1`, `R2`, `R3`, `R1+AB`)이 먼저, 학습 모델은 시드·체크포인트 순이다.
        - 이후 3.3 비교 판, 3.4 진단 요약, 4절 모델별 결과, 5.1 저장은 합쳐진 `RECORDS`를 쓴다.
        - 기록은 읽기만 하며 새로 재생하지 않는다.
        """),

        _role_code("nb12-all-records", """
        # 이 셀이 하는 일: 이 에피소드 폴더에 저장된 모든 모델의 재생 기록을 RECORDS에 합치고(기준선 먼저, 학습 모델은 시드·체크포인트 순) 전체 요약 표를 보인다.
        # 바꿔도 되는 값: 없음(1.1절 변수로 정한 에피소드 키의 폴더를 읽는다).
        # 실행 시간 대략: 1~3초(기록 수에 비례).
        import re

        _BASELINE_ORDER = ["R0", "R0b", "R1", "R2", "R3", "R1+AB"]
        _EP_DIR = PLAYBACK_DIR / nbs.episode_key(EPISODE)
        _by_label = {r["meta"]["model"]["label"]: r for r in RECORDS}
        for _p in (sorted(_EP_DIR.glob("*.json")) if _EP_DIR.is_dir() else []):
            _r = nbs.load_record(_p.with_suffix(""))
            if _r is not None:
                _by_label.setdefault(_r["meta"]["model"]["label"], _r)


        def _model_order(label):
            if label in _BASELINE_ORDER:
                return (0, [_BASELINE_ORDER.index(label)], label)
            return (1, [int(x) for x in re.findall(r"\\d+", label)], label)


        RECORDS = [_by_label[_l] for _l in sorted(_by_label, key=_model_order)]
        _n_base = sum(r["meta"]["model"]["kind"] == "baseline" for r in RECORDS)
        display(Markdown(f"저장된 재생 기록 **{len(RECORDS)}개**(비학습 기준선 {_n_base}개, 학습 모델 {len(RECORDS) - _n_base}개). 에피소드 키: `{nbs.episode_key(EPISODE)}`"))
        if RECORDS:
            _rows = []
            for _r, _row in zip(RECORDS, nbs.summary_rows(RECORDS)):
                _kind = "비학습 기준선" if _r["meta"]["model"]["kind"] == "baseline" else "학습 모델"
                _rows.append({"모델": _row["모델"], "구분": _kind, **{k: v for k, v in _row.items() if k != "모델"}})
            display(Markdown(nbc.table(_rows)))
        else:
            print("저장된 재생 기록이 없다(2.3절에서 재생).")
        """),

        _role_md("nb12-all-read", """
        **결과를 읽는 법.**
        - '구분'이 `비학습 기준선`이면 학습 없이 하네스 정책만으로 재생한 모델이고, `학습 모델`이면 학습 체크포인트를 재생한 모델이다.
        - 학습 모델의 `s<시드> best(<갱신>)`은 검증 집합에서 사전 규칙으로 고른 체크포인트, `last(<갱신>)`은 마지막 체크포인트다.
        - D95가 '검열(>1200)'이면 최대 결정 수 안에 탐색률 0.95에 닿지 못한 것이다.
        - 이 표는 에피소드 하나의 동작 확인이며 성능 순위가 아니다(성능 비교는 `04_benchmark`).
        """),

        _role_md("nb12-sec6-board", """
        #### 3.3 같은 시드 나란히 비교 판

        - 같은 시드에서 시작한 모델들의 지도·경로(위)와 탐색률 곡선(아래)을 한 판에 나란히 놓는다.
        - 합쳐진 `RECORDS` 전체를 그린다.
        """),

        _role_legacy_code("nb12-board"),

        _role_md("nb12-sec6-read", """
        **결과를 읽는 법.**
        - 비교 판은 같은 배치에서 시작한 모습을 나란히 보여 줄 뿐 성능 순위가 아니다.
        - 탐색률 곡선이 빨리 올라가는 모델이 D95가 작지만, 한 에피소드의 차이는 우연일 수 있다.
        - 곡선이 중간에 멈추거나 길게 평평하면 4절 모델별 진단에서 막힌 이동이나 맴돌기를 확인한다.
        """),

        _role_md("nb12-sec7", """
        #### 3.4 장면 진단 요약

        - 진단은 저장된 재생 기록에서만 계산한다(환경을 다시 부르지 않는다).
        - 진단 항목:
          - **같은 목표 겹침**: 다른 로봇과 목표 칸이 같음(근접은 `near_radius` 칸 안)
          - **막힌 이동**: 목표가 제자리가 아닌데 그 결정에서 0칸 이동
          - **맴돌기(고착)**: `stuck_window` 결정 동안 순 변위가 `stuck_cells` 칸 이하
          - **링크 단절 구간**: 통신 성분 수 > 1, 성분 수 변화 횟수
          - **지도 정보 늦게 도착**: 팀 전체 탐색률 - 로봇 믿음 평균이 `gap_threshold` 이상
        - 이 소절은 모델별 요약 표만 보이고, 구간 목록과 시계열 그림은 4절의 모델별 결과에서 본다.
        """),

        _role_code("nb12-diag-summary", """
        # 이 셀이 하는 일: 합친 재생 기록(RECORDS)마다 장면 진단(DIAGS)을 계산하고 모델별 진단 요약 표를 보인다(기록만 읽는다).
        # 바꿔도 되는 값: 1.1절의 DIAG.
        # 실행 시간 대략: 1~3초.
        DIAGS = [nbs.diagnose(_r, **DIAG) for _r in RECORDS]
        if RECORDS:
            display(Markdown(nbc.table(nbs.diagnosis_rows(RECORDS, DIAGS))))
        else:
            print("진단할 재생 기록이 없다(2.3절에서 재생).")
        """),

        _role_md("nb12-sec7-read", """
        **결과를 읽는 법.**
        - '같은 목표 결정 비율'이 높으면 로봇들이 같은 frontier를 노리는 조율 부족을 뜻한다.
        - '막힌 이동'이 많으면 경로가 막히거나 로봇끼리 길을 막는 상황이다.
        - '고착 로봇 수'는 탐색이 끝난 뒤의 정지도 포함될 수 있으므로 탐색률 곡선과 함께 본다.
        - '링크 단절 결정 비율'과 '최대 정보 격차'는 합성 링크 조건에서의 정보 확산 상태다.
        - 문턱(`DIAG`)은 진단용이며 성능 판정(`04_benchmark`)과 무관하다.
        """),

        # ------------------------------------------------------------------------------------ 4. 모델별 시뮬레이션 결과
        _role_md("nb12-sec6", """
        ### 4. 모델별 시뮬레이션 결과

        - `04_benchmark` Generation 1의 모델별 시뮬레이션 출력 구성에 맞춰 모델마다 아래 네 항목을 같은 순서로 보인다.
          - **그림 1. 시뮬레이션**: 초기 상태(리셋 직후)와 종료 상태 1x2 지도 비교(탐색 완료 영역과 전체 이동 경로)
          - **대표 에피소드 재생 영상**: 마이크로스텝 단위 1칸 이동과 LiDAR 탐색 영역 확장을 즉시 반영한 전체 폭 GIF(`6.0 fps`, `SHOW_GIFS=False`면 생략)
          - **그림 2. 학습·평가 진행**: Train Coverage, Eval Coverage, Eval Steps(D95), Train Invalid Goals & Collisions (학습 모델)
          - **그림 3. PPO 진단**: Train Return · Policy Entropy, Value Loss · Approx KL, Policy Loss · Eval Return (학습 모델)
        - 비학습 기준선(`R0`~`R1+AB`)은 학습 과정이 없으므로 그림 1과 대표 에피소드 재생 영상을 보이고, 그림 2와 그림 3은 기준선 안내를 표시한다.
        - 모델 순서는 4.1 비학습 기준선, 4.2 학습 모델(체크포인트별), 4.3 그 밖의 저장 모델이며, 1x3 장면 진단 그래프와 시계열 진단 표는 3절 요약과 저장 기록에서 확인한다.
        - 모든 그림과 영상은 저장된 재생 기록 및 학습 로그에서 그리며, 기록이 없는 모델은 안내만 보인다.

        #### 4.0 모델별 보기 함수 정의
        """),

        _role_code("nb12-show-def", """
        # 이 셀이 하는 일: 합친 재생 기록(RECORDS)에서 모델 하나의 요약 표, 그림 1(시뮬레이션), 대표 에피소드 재생 영상(GIF), 그림 2(학습·평가 진행), 그림 3(PPO 진단)을 보이는 함수 show_model을 정의한다.
        # 바꿔도 되는 값: SMOOTH_GIF_FPS, SMOOTH_MAX_FRAMES(표시 ON/OFF는 1.1절 SHOW_GIFS).
        # 실행 시간 대략: 정의는 1초 미만. 모델 하나를 보이는 데 3~15초(GIF 포함).
        import importlib
        from pathlib import PurePath
        from IPython.display import HTML, Image, Markdown, display
        from sim2d_gen3.nbtools import catalog as nbcat

        _REQUIRED_NBS = (
            "initial_final_figure", "fig_to_png_bytes", "render_episode_gif",
            "find_learn_run_for_record", "training_progress_figures", "ppo_diagnostic_figures",
        )
        if not all(hasattr(nbs, _k) for _k in _REQUIRED_NBS):
            nbs = importlib.reload(nbs)

        RECORD_BY_LABEL = {r["meta"]["model"]["label"]: r for r in RECORDS}
        DIAG_BY_LABEL = {r["meta"]["model"]["label"]: d for r, d in zip(RECORDS, globals().get("DIAGS") or [])}
        SHOWN_LABELS = set()
        LEARN_RUNS = nbcat.scan_runs(nbcat.find_learn_roots(nbc.output_root(ROOT)))
        SMOOTH_GIF_FPS = 6.0
        SMOOTH_MAX_FRAMES = 240


        def _checkpoint_name(model):
            ck = model.get("checkpoint")
            if not ck:
                return "-"
            p = PurePath(str(ck).replace(chr(92), "/"))
            return f"{p.parent.name}/{p.name}"


        def show_model(label):
            rec = RECORD_BY_LABEL.get(label)
            if rec is None:
                display(Markdown(f"**{label}**: 이 에피소드의 재생 기록이 없다(2.3절에서 재생)."))
                return
            SHOWN_LABELS.add(label)
            meta = rec["meta"]
            model = meta["model"]
            row = nbs.summary_rows([rec])[0]
            is_base = model["kind"] == "baseline"
            card = [{"항목": "모델", "값": model["label"]},
                    {"항목": "구분", "값": "비학습 기준선" if is_base else "학습 모델"},
                    {"항목": "정책" if is_base else "학습 실행 및 체크포인트", "값": model["policy"] if is_base else _checkpoint_name(model)},
                    {"항목": "분산 조율 규칙", "값": model.get("rules", "-")},
                    {"항목": "정보 등급", "값": model.get("info_class", "-")},
                    {"항목": "디코더", "값": row["디코더"]}]
            if not is_base:
                card.append({"항목": "학습 manifest 불일치 허용", "값": "예" if meta.get("allow_manifest_mismatch") else "아니오"})
            card += [{"항목": k, "값": v} for k, v in row.items() if k not in ("모델", "정보 등급", "디코더")]
            display(Markdown("**모델 요약**"))
            display(Markdown(nbc.table(card)))

            _ep_seed = meta["episode"]["seed"]
            _n_rob = meta["num_agents"]
            display(Markdown(f"- **그림 1. 시뮬레이션** (시드 {_ep_seed}, {_n_rob}대): 왼쪽 초기화(리셋 직후), 오른쪽 종료"))
            _fig1 = nbs.initial_final_figure(rec)
            display(Image(data=nbs.fig_to_png_bytes(_fig1, dpi=120), format="png"))
            del _fig1

            if globals().get("SHOW_GIFS", True):
                display(Markdown(f"- **대표 에피소드 재생 영상** (시드 {_ep_seed}, {SMOOTH_GIF_FPS:g} fps, 마이크로스텝 연속 재생):"))
                _data = nbs.render_episode_gif(rec, max_frames=SMOOTH_MAX_FRAMES, fps=SMOOTH_GIF_FPS)
                display(HTML(nbs.gif_html(_data, caption=f"{model['label']} 대표 에피소드 ({SMOOTH_GIF_FPS:g} fps)")))
                del _data

            _run, _ck = nbs.find_learn_run_for_record(rec, LEARN_RUNS)
            if _run is not None:
                display(Markdown("- **그림 2. 학습·평가 진행**: Train/Eval Coverage, Eval Steps(D95), Train Invalid Goals & Collisions"))
                for _fig2 in nbs.training_progress_figures(_run, ckpt_name=_ck):
                    display(Image(data=nbs.fig_to_png_bytes(_fig2, dpi=120), format="png"))
                    del _fig2
                display(Markdown("- **그림 3. PPO 진단**: Train Return · Policy Entropy, Value Loss · Approx KL, Policy Loss · Eval Return"))
                for _fig3 in nbs.ppo_diagnostic_figures(_run, ckpt_name=_ck):
                    display(Image(data=nbs.fig_to_png_bytes(_fig3, dpi=120), format="png"))
                    del _fig3
            elif is_base:
                display(Markdown("- **그림 2. 학습·평가 진행**: 비학습 기준선(학습 과정 없음)"))
                display(Markdown("- **그림 3. PPO 진단**: 비학습 기준선(PPO 학습 지표 없음)"))
            else:
                display(Markdown("- **그림 2. 학습·평가 진행**: 해당 실행의 학습 로그(`metrics.jsonl`)를 찾지 못했다."))
                display(Markdown("- **그림 3. PPO 진단**: 해당 실행의 학습 로그(`metrics.jsonl`)를 찾지 못했다."))


        print("show_model(label) 정의 완료. 기록이 있는 모델:", ", ".join(RECORD_BY_LABEL) or "없음")
        """),

        _role_md("nb12-sec6-base", """
        #### 4.1 비학습 기준선 (R0, R0b, R1, R2, R3, R1+AB)

        - 학습이 없는 하네스 정책 6종이며 정보 등급은 모두 `self`다.
        - 같은 (지도, 로봇 배치, 링크) 시드에서 결정적으로 재생한다.
        - `R1+AB`는 `R1` 정책에 분산 조율 규칙 A, B(`rules=ab`)를 더한 변형이다.
        """),

        *_model_cells("4.1.1", "R0", "하네스 정책 `r0_nearest`. 분산 조율 규칙 없음."),
        *_model_cells("4.1.2", "R0b", "하네스 정책 `r0_cost_utility`. 분산 조율 규칙 없음."),
        *_model_cells("4.1.3", "R1", "하네스 정책 `r1_local_window`. 분산 조율 규칙 없음."),
        *_model_cells("4.1.4", "R2", "하네스 정책 `r2_distance_advantage`. 분산 조율 규칙 없음."),
        *_model_cells("4.1.5", "R3", "하네스 정책 `r3_voronoi`. 분산 조율 규칙 없음."),
        *_model_cells("4.1.6", "R1+AB", "하네스 정책 `r1_local_window`에 분산 조율 규칙 A, B(`rules=ab`)를 켠 변형."),

        _role_md("nb12-sec6-base-read", """
        **결과를 읽는 법.**
        - 기준선끼리는 정책만 다르고 지도, 로봇 배치, 링크 그늘 난수가 같다.
        - 그림 1(초기·종료 지도)과 대표 에피소드 재생 영상에서 로봇들이 한쪽 구석에 몰리거나 막히는 양상, 3.4절 진단 요약의 '같은 목표'·'고착' 수치를 함께 본다.
        - 비학습 기준선은 학습 과정이 없어 그림 2와 그림 3 대신 기준선 안내를 표시한다.
        """),

        _role_md("nb12-sec6-trained", """
        #### 4.2 학습 모델 (B0 마스크 CNN 정책, 체크포인트별)

        - 학습 실행의 시드 7, 13, 29에서 얻은 체크포인트를 재생한다. 정책은 `b0_masked_cnn`, 디코더는 `argmax`다.
        - 이름 규칙:
          - `s<시드> best(<갱신>)`: 검증 집합에서 사전 규칙(`best_val_d95_rmst`)으로 고른 체크포인트(`best.pt`)
          - `s<시드> last(<갱신>)`: 학습 마지막 체크포인트(`last.pt`)
        - 시드 7 체크포인트는 manifest 불일치 허용(`allow_manifest_mismatch=True`)으로 재생했다(모델 카드의 해당 행 참고).
        """),

        *_model_cells("4.2.1", "s7 best(80)", "시드 7 학습 실행의 선택 체크포인트(갱신 80)."),
        *_model_cells("4.2.2", "s7 last(157)", "시드 7 학습 실행의 마지막 체크포인트(갱신 157)."),
        *_model_cells("4.2.3", "s13 best(120)", "시드 13 학습 실행의 선택 체크포인트(갱신 120)."),
        *_model_cells("4.2.4", "s13 last(157)", "시드 13 학습 실행의 마지막 체크포인트(갱신 157)."),
        *_model_cells("4.2.5", "s29 best(157)", "시드 29 학습 실행의 선택 체크포인트(갱신 157). 선택과 마지막이 같은 갱신이다."),

        _role_md("nb12-sec6-trained-read", """
        **결과를 읽는 법.**
        - 학습 모델의 한 에피소드 결과는 학습 시드와 체크포인트에 따라 크게 다를 수 있다. 같은 시드의 `best`와 `last` 차이도 우연일 수 있다.
        - D95가 '검열(>1200)'이거나 '충돌'이 매우 큰 모델은 최대 결정 수까지 목표를 찾지 못하고 막혀 있는 상태이므로 그림 1·재생 영상의 궤적과 3.4절 진단의 '막힌 이동', '고착' 수치를 확인하고, 그림 2·그림 3에서 해당 체크포인트 업데이트(`ckpt upd`) 시점의 학습·평가·PPO 지표를 대조한다.
        - 학습 모델과 기준선의 성능 비교는 이 에피소드 하나로 하지 않고 `04_benchmark`에서 한다.
        """),

        _role_md("nb12-sec6-extra", """
        #### 4.3 그 밖의 저장 모델

        - 4.1과 4.2에 없는 모델(예: `MODELS`에 직접 넣은 `run:<실행 이름>`, `ckpt:<경로>`)의 저장 기록이 있으면 같은 형식으로 이어서 보인다.
        - 없으면 안내만 보인다.
        """),

        _role_code("nb12-model-extra", """
        # 이 셀이 하는 일: 4.1~4.2에서 보이지 않은 저장 모델이 있으면 같은 형식(그림 1, 재생 영상, 그림 2~3)으로 차례로 보인다.
        # 바꿔도 되는 값: 1.1절의 SHOW_GIFS.
        # 실행 시간 대략: 추가 모델이 없으면 1초 미만, 있으면 모델당 3~15초.
        _extra = [_l for _l in RECORD_BY_LABEL if _l not in SHOWN_LABELS]
        if not _extra:
            print("4.1~4.2에 없는 저장 모델이 없다.")
        for _l in _extra:
            display(Markdown(f"**{_l}**"))
            show_model(_l)
        """, HEAVY),

        # ------------------------------------------------------------------------------------ 5. 결과 저장 및 다음 단계
        _role_md("nb12-sec8", """
        ### 5. 결과 저장 및 다음 단계

        #### 5.1 그림·GIF 저장

        - `SAVE_OUTPUTS=True`일 때만 모델별 GIF(`<모델>.gif`), 장면 그림(`<모델>_scene.png`), 진단 그림(`<모델>_diagnosis.png`), 비교 판(`comparison_board.png`)을 `OUT_DIR/figures/<에피소드 키>/`에 저장한다.
        - 같은 이름 파일이 이미 있으면 `SAVE_OUTPUTS_OVERWRITE=True`가 아닌 한 덮어쓰기를 거부한다.
        - 재생 기록 자체는 2.3절에서 이미 저장되어 있다.
        """),

        _role_legacy_code("nb12-save"),

        _role_md("nb12-sec8-read", """
        **결과를 읽는 법.**
        - "이미 있다" 오류는 기존 파일 덮어쓰기 방지다.
        - 다른 시드·조건의 그림은 에피소드 키가 달라 다른 하위 폴더에 저장된다.
        """),

        _role_md("nb12-sec9", """
        #### 5.2 다음 단계 안내

        1. 동작이 이상한 모델(마스크 오류, 고착, 과도한 겹침)은 `01_train`의 학습 곡선과 카드를 다시 확인한다.
        2. 다른 조건(예: `CONDITION="cluttered"`, `"subghz"`)과 시드로 몇 장면을 더 본다(같은 에피소드 키는 재사용된다).
        3. **`04_benchmark`**(`13_gen2_benchmark.ipynb`)에서 여러 지도·시드의 짝 비교(비, 차이, 층화 부트스트랩 구간, 개선 확률), 열화 사다리와 2x2 일반화, 정보 등급별 결과를 본다. 판정은 사용자가 동결한 사전등록 규칙을 따른다.
        """),

        _role_legacy_code("nb12-next"),

        _role_md("nb12-sec9-read", """
        **결과를 읽는 법.**
        - 기록 수가 모델 수보다 적으면 2.3절에서 남은 모델을 재생한다.
        - 이 노트북의 결과는 단일 에피소드의 동작 확인이며 논문 결과표에 쓰지 않는다.
        """),

        _role_md("view-md", """
        #### 5.3 저장된 결과 보기

        - 이 소절은 계산하지 않고 이미 저장된 재생 기록(`simulate_*/playback/<에피소드 키>/<모델>.json`)만 읽어 에피소드별 모델 요약 표를 보인다.
        - 결과가 없으면 2.3절에서 `RUN_PLAYBACK`을 켜도록 안내만 하고 아무 파일도 만들지 않는다.
        """),

        _role_legacy_code("view"),

        _role_md("view-read", """
        **결과를 읽는 법.**
        - 폴더 이름의 해시는 에피소드 키(지도, 집합, 시드, 팀 크기, 조건, 최대 결정 수, 프레임 간격)이고, 표는 그 에피소드를 모델마다 한 번씩 재생한 요약이다.
        - 모델 사이의 D95 차이는 에피소드 하나의 값이므로 성능 순위로 읽지 않는다(성능 비교는 `04_benchmark`).
        - 안내가 보이면 2.3절에서 `RUN_PLAYBACK = True`로 재생한 뒤 다시 실행한다. 이 셀은 파일을 만들지 않고 재생하지도 않는다.
        """),

        # ------------------------------------------------------------------------------------ 6. 하이브리드 공유 정책 시연 (S3)
        _role_md("study-sec6", f"""
        ### 6. 하이브리드 공유 정책 시연 (S3)

        - 이 절은 S3 하이브리드 공유 정책(`hybrid_rah`, 조정 선택 `H10`)의 동작을 저장된 재생 기록(`outputs/gen3/simulate_s3_20261204/`)에서 읽어 보인다.
        - `hybrid_rah`는 명세 v3.1 기준으로 구현·독립 감사(PASS)·조정(`train_v2`, 3,360 에피소드)을 완료했고 2단계 평가 동결(`phase: 2`) 상태다.
        - 시연은 평가 대기열 실행 전 `val_v2` 결과 열람 금지 규칙(사전등록 1.4절)을 지키기 위해 **`train_v2` 지도 0, 시드 0**에서 재생한 저장 기록만 읽는다.
        - 근거 문서: 명세 `docs/research/proposal/20261202_s3_hybrid_spec.md` v3.1, 사전등록 `docs/research/proposal/20261202_s3_prereg.md` v3.1

        #### 6.1 설계 요약

        - 정책 이름은 `hybrid_rah`(Regime-Adaptive Hybrid, 링크 상태 적응 하이브리드)다.
        - 로봇마다 자기가 아는 값만으로 국소 부하 비를 계산해 두 모드 가운데 하나로 동작한다.
            - 중계 모드(R): 부하가 크면 기존 이웃 중계+영역 요약(`neighbor_relay_syncb`)처럼 1홉 이웃에게 중계한다.
            - 직접 모드(D): 부하가 작으면 자기 칸을 같은 성분의 모든 구성원에게 직접 보내되, 확인 장부로 잃은 칸을 다시 보내고 영역 요약으로 이미 아는 칸을 뺀다.
        - 전송은 TCP형 전송(`tcp_like`, 초기 RTO 1초)으로 고정하며, 설계 A가 연결별 RTT 추정 기반 정지 상한(`stall_floor_s`, `stall_kappa`)과 이웃별 창 `window`를 제어한다.

        | 모듈 | 하는 일 | 정해진 값과 근거 |
        | :--- | :--- | :--- |
        | {_nw("B1 전송 고정")} | 조건의 전송 규약을 `tcp_like`로 고정한다. | P1 rate1e4에서 TCP형 전송 위 제안과 `e2e_message_arq` 위 제안이 구별되지 않았다. |
        | {_nw("B2 국소 부하 비")} | 마이크로스텝마다 로봇별 부하 비를 계산한다. | 자기 링크 행 속도, 성분 구성원(I0), 무전 상수, 센서 반경, 팀 규모, 인코더 크기만 읽는다. |
        | {_nw("B3 모드 판정")} | 부하 비로 모드 R 또는 D를 정한다. | 히스테리시스 문턱 0.25(D에서 R로)와 0.125(R에서 D로), 체류 시간 30초 |
        | {_nw("B5 장부 통합")} | 두 모드의 확인과 요약을 하나의 장부로 합친다. | 모드 전환과 혼합 모드의 일관성 |
        | {_nw("A1 이웃별 창")} | 이웃마다 겹치지 않는 칸 묶음을 최대 W개까지 동시에 보낸다. | S1 E0의 H4 지지(포기 시간이 짧을수록 빠름) |
        | {_nw("A2 정지 상한")} | 미결 메시지가 정지 상한보다 오래되면 포기하고 칸을 다시 대기시킨다. | E0: 포기 15초가 123초보다 6.26결정 빠름 |
        | {_nw("A3 적응 타이머")} | 자기 연결의 왕복 시간 추정으로 쌍별 정지 상한을 정한다. | 속도 제한 조건에서 가짜 포기를 막는다. |
        | {_nw("A5 보류 시간 분리")} | 삼각 억제의 보류 시간을 정지 상한에서 정한다. | 규약 ACK 시간과의 교란을 없앤다. |

        - 조정 선택 값(`H10`): `window = 3`, `stall_floor_s = 10.0`초, `stall_kappa = 2.0`.
        """),

        _role_md("study-hybrid-md", """
        #### 6.2 구현 상태 확인과 저장된 시연 보기

        - 첫 셀은 `hybrid_rah` 등록 여부, 옵션 스키마, `H10` 선택 설정을 확인한다(실행·파일 쓰기 없음).
        - 둘째 셀은 저장된 시연 기록(`simulate_s3_20261204`)을 읽어 요약 표, 조건별 나란히 비교 판, `H10` 로봇별 R/D 모드 전환 타임라인, 전체 폭 느린 재생 GIF(결정당 0.4초, 2.5 fps)를 보인다.
        """),

        _role_code("study-hybrid-status", """
        # 이 셀이 하는 일: 하이브리드 공유 정책(hybrid_rah)의 등록 상태, 옵션 스키마, S3 조정 선택값(H10)을 확인한다(실행·파일 쓰기 없음).
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        from sim2d_gen3.nbtools import studies as nbst

        HYBRID = nbst.hybrid_status()
        if not HYBRID["registered"]:
            print(f"구현 전: 공유 정책 목록에 {HYBRID['policy']!r}가 아직 없다(명세 v3.1).")
        else:
            print(f"등록됨: {HYBRID['policy']!r}, 옵션 {len(HYBRID['options'])}개")
            display(Markdown(nbc.table([{"옵션": f"`{o}`"} for o in HYBRID["options"]], nowrap_first=True)))
            if HYBRID.get("options_error"):
                print("옵션 스키마를 읽지 못했다:", HYBRID["options_error"])
        _pre = nbst.load_s3_prereg(ROOT)
        _sel_rows = nbst.s3_selected_rows(_pre, nbst.load_s3_tune_report(ROOT))
        if _sel_rows:
            display(Markdown("**S3 조정 선택 요약 (`train_v2`, 3,360 에피소드)**"))
            display(Markdown(nbc.table(_sel_rows, nowrap_first=True)))
        """),

        _role_code("study-hybrid-demo", """
        # 이 셀이 하는 일: 저장된 S3 하이브리드 시연 기록(train_v2 지도 0, 시드 0)을 읽어 비교 표, 비교 판, 모드 전환 그림, 전체 폭 GIF를 보인다(환경 실행 없음).
        # 바꿔도 되는 값: S3_DEMO_SUBDIR, S3_SHOW_GIFS
        # 실행 시간 대략: GIF 생성 포함 조건당 5~20초(저장 기록 없으면 1초 미만)
        from sim2d_gen3.nbtools import studies as nbst

        S3_DEMO_SUBDIR = "simulate_s3_20261204"
        S3_SHOW_GIFS = True

        S3_DEMO = nbst.load_s3_demo(ROOT, S3_DEMO_SUBDIR)
        if S3_DEMO is None or not S3_DEMO["records"]:
            print(f"저장된 S3 시연 기록이 없다(outputs/gen3/{S3_DEMO_SUBDIR}/manifest.json).")
        else:
            _man = S3_DEMO["manifest"]
            display(Markdown(f"**S3 시연 대상:** 집합 `{_man.get('split')}`, 지도 `{_man.get('map_id')}`, 시드 `{_man.get('seed')}`, {_man.get('n_robots')}대, 정책 `{_man.get('policy')}` (단일 에피소드 동작 확인용)"))
            display(Markdown(nbc.table(nbst.s3_demo_summary_rows(S3_DEMO), nowrap_first=True)))

            _fps = float(globals().get("GIF_FPS", 2.5))
            _mf = max(int(globals().get("MAX_FRAMES", 60)), 120)
            for _cond in _man.get("conditions") or []:
                _prof = _cond["profile"]
                _arms = _cond.get("arms") or []
                _recs = [S3_DEMO["records"][f"{_prof}__{a}"] for a in _arms if f"{_prof}__{a}" in S3_DEMO["records"]]
                if not _recs:
                    continue
                display(Markdown(f"**{_cond.get('profile_label') or _prof}**"))
                _bfig = nbs.comparison_board(_recs)
                plt.show()
                plt.close(_bfig)
                _h_rec = S3_DEMO["records"].get(f"{_prof}__H")
                if _h_rec is not None:
                    display(_mfig := nbst.s3_hybrid_mode_figure(_h_rec))
                    del _mfig
                if S3_SHOW_GIFS:
                    for _a in ("H", "CUR"):
                        _r = S3_DEMO["records"].get(f"{_prof}__{_a}")
                        if _r is None:
                            continue
                        _gdata = nbs.render_gif(_r, max_frames=_mf, fps=_fps)
                        display(HTML(nbs.gif_html(_gdata, caption=f"{_r['meta']['model']['label']} ({_fps:g} fps, 결정당 프레임)")))
                        del _gdata
        """, HEAVY),

        _role_md("study-hybrid-read", """
        **결과 해석**
        - 이 절은 `train_v2` 첫 지도(시드 0) 한 에피소드의 동작 확인이며 성능 판정(`val_v2` 30장 x 5시드 G3 판정)으로 읽지 않는다.
        - 용량 제한 조건(`rate1e4`, `sub_ghz_lowrate`)에서는 `H(H10)`이 국소 부하 비에 따라 중계 모드(R)로 동작하고, 손실 조건(`loss30`)과 보통 Wi-Fi 조건(`wifi5_office`)에서는 직접 모드(D) 중심으로 전환되는지 모드 타임라인과 GIF 상단 `모드 R/D` 표시로 함께 확인한다.
        - GIF는 결정마다 갱신된 프레임과 코드 블록 전체 가로 폭(`1008 x 744`), 결정당 0.4초(`2.5 fps`) 속도로 재생한다.
        """),

        # ------------------------------------------------------------------------------------ 7. Gen.3.8 모듈 목업 (S4)
        _role_md("study-s4-mock-md", f"""
        ### 7. Gen.3.8 모듈 목업 (S4)

        - 이 절은 S4 사전등록(`docs/research/proposal/20261207_gen38_prereg.md` 10.1절)이 정한 Gen.3.8 모듈 목업의 설계, 구현 상태, 목업 결과를 보인다.
        - Gen.3.8은 6절의 `hybrid_rah` 모드 규칙에 서로 독립으로 켜고 끌 수 있는 모듈 세 개(L, G, B)를 더한다.
        - 모듈마다 옵션 하나가 `off`(Gen.3.7과 같은 동작), `shadow`(신호를 계산하고 기록만 함), `on`(모드와 송신을 바꿈) 중 하나를 받는다.
        - 목업은 요인 여덟 팔을 같은 지도와 시드로 재생하는 재생 목업(7.3절)과, 모듈마다 규칙 자체를 보이는 합성 신호 목업(7.4절) 두 가지다.
        - 목업은 시연용이며 판정에 쓰지 않는다.
        - 신호 시운전(사전등록 6.2절) 결과에 따라 G는 평가 설계에서 빼고, 평가는 L과 B의 2² 요인 배치로 한다(결정 문서 `docs/research/proposal/20261208_gen38_stage0_pilot.md` 4절).
            - 7.3절의 G를 켠 팔은 그 결정의 근거 자료로 남긴다.

        #### 7.1 모듈 설계 요약

        | 모듈 | 하는 일 | 겨냥 조건과 근거 |
        | :--- | :--- | :--- |
        | {_nw("L 손실 인지 R 전환")} | D 모드 지도 메시지의 종단 실패율이 높은데 부하 비가 혼잡을 예측하지 않으면 R 모드로 걸쇠를 건다.<br>1홉 시도 손실률이 낮아지면 걸쇠를 풀어 D로 돌아올 수 있게 한다. | 30% 손실.<br>R 고정 팔이 RAH보다 빨랐다(시드 1~4 H/HR 1.060). |
        | {_nw("G 직접 도달 D 허용")} | 부하 비가 높아도 같은 성분 구성원 대부분이 1홉 이웃이면(직접 도달 비 κ ≥ κ_min) D 모드를 유지한다. | sub-GHz.<br>D 고정 팔이 RAH보다 빨랐다(시드 1~4 H/HD 1.083). |
        | {_nw("B 로봇별 바이트 예산")} | 자기 칸의 첫 송신은 보호하고, 중계 칸, 재송신 칸, 블록 요약은 전대전 등가 바이트의 β배 안에서만 보낸다. | 30% 손실과 사무실 5 GHz의 생성 바이트.<br>사무실 5 GHz 바이트 초과분의 97.4%가 블록 요약이다. |

        - 두 모듈이 함께 켜지면 L이 G보다 우선한다.
        - 세 모듈 모두 기존 체류 시간(30초)을 따르며, 새 메시지 없이 로봇이 이미 아는 값만 읽는다.
        - G는 시운전 뒤 평가 설계에서 뺐고, 구현(`mod_reach`)은 `off` 기본값으로 남는다.
        """),

        _role_code("study-s4-mock-status", """
        # 이 셀이 하는 일: Gen.3.8 구현 파일과 hybrid_rah 모듈 옵션의 등록 여부, 사전등록의 모듈 표와 목업 계획 표를 보인다(실행·파일 쓰기 없음).
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        import importlib
        from sim2d_gen3.nbtools import studies as nbst

        if not hasattr(nbst, "s4_impl_status"):
            nbst = importlib.reload(nbst)
        S4_PREREG = nbst.load_s4_prereg(ROOT)
        S4_IMPL = nbst.s4_impl_status(ROOT, S4_PREREG)
        print("Gen.3.8 구현 상태:", "구현됨" if S4_IMPL["implemented"] else "구현 전(사전등록 0단계, 연구 책임자 승인 대기)")
        display(Markdown("**표 7.2-1. Gen.3.8 구현 파일과 모듈 옵션 등록 상태**"))
        display(Markdown(nbc.table(nbst.s4_impl_rows(S4_IMPL), nowrap_first=True)))
        if S4_PREREG:
            display(Markdown("**표 7.2-2. 모듈 정의 (사양 JSON, 조정 격자와 고정 값)**"))
            display(Markdown(nbc.table(nbst.s4_module_rows(S4_PREREG), nowrap_first=True)))
        display(Markdown("**표 7.2-3. 목업 계획 (사전등록 10.1절, 7.3절과 7.4절이 보이는 것, 판정에 쓰지 않음)**"))
        display(Markdown(nbc.table(nbst.s4_mockup_plan_rows(), nowrap_first=True)))
        """),

        _role_md("study-s4-mock-read", """
        **결과 확인**
        - 구현(`0c779ce`) 뒤에는 표 7.2-1의 모든 항목이 "있음" 또는 "등록됨"으로 보인다.
        - 재생 목업은 조정 분할(`train_v2`)의 지도 한 장만 쓰고 개발 세트(`val_v2`)와 봉인 시험은 쓰지 않는다.
        - 모듈 기여의 판정은 `04_benchmark` 14절의 G4가 맡는다.
        """),

        # ------------------------------------------------------------------------------------ 7.3 재생 목업 결과
        _role_md("study-s4-mock-play-md", """
        #### 7.3 재생 목업 결과 (32 에피소드, 시연용)

        - 요인 여덟 팔(L, G, B 각각 켬과 끔)을 네 조건(30% 손실, sub-GHz, 사무실 Wi-Fi 5 GHz, 10 kbit/s)에서 한 에피소드씩 재생한 기록이다.
        - 지도는 조정 분할 `train_v2`의 첫 지도, 시드는 0, 로봇 정책은 R1, 지평은 1,200결정이다.
        - 모듈 값은 사전등록 조정 격자의 첫 후보(`loss_phi_hi=0.15`, `reach_kappa_min=1.0`, `budget_beta=1.15`)다.
        - 기록은 `scripts/gen3/simulate_gen38.py`가 `outputs/gen3/s4_mockup_20261208/`에 쓴 저장본이며, 이 셀은 다시 돌리지 않고 읽기만 한다.
        - 용어는 다음과 같다.
            - D95는 탐색률 95%에 이른 결정 수이며 작을수록 빠르다.
            - 생성 바이트는 에피소드 동안 응용 계층이 만든 지도 메시지 바이트이며 작을수록 통신을 덜 쓴다.
            - 하나 더하기 비는 모듈 하나만 켠 팔을 Gen.3.7 기준(H37)으로 나눈 값이다.
            - 하나 빼기 비는 세 모듈을 모두 켠 H38을 그 모듈만 끈 팔로 나눈 값이다.
            - 두 비 모두 1보다 작으면 그 모듈이 값을 줄였다는 뜻이다.
        """),

        _role_code("study-s4-mock-play", """
        # 이 셀이 하는 일: 저장된 S4 재생 목업 32 에피소드의 D95, 생성 바이트, 전달률, 모듈 기여 비, 모듈 발동을 표로 보인다(실행·파일 쓰기 없음).
        # 바꿔도 되는 값: S4_MOCK_REL(목업 기록 폴더), S4_MODULE_ARM(표 7.3-5의 팔)
        # 실행 시간 대략: 1초 미만
        import importlib
        from sim2d_gen3.nbtools import studies as nbst

        if not hasattr(nbst, "load_s4_mockup"):
            nbst = importlib.reload(nbst)
        S4_MOCK_REL = nbst.S4_MOCKUP_REL
        S4_MODULE_ARM = "H-LB"   # G를 뺀 설계의 제안 팔(L과 B). "H38"이면 세 모듈을 모두 켠 팔
        S4_MOCK = nbst.load_s4_mockup(ROOT, S4_MOCK_REL)
        if S4_MOCK is None:
            print(f"저장된 목업이 없다: {nbst.gen3_out(ROOT) / S4_MOCK_REL}")
        else:
            print(f"목업 기록: {S4_MOCK['dir']} (에피소드 {len(S4_MOCK['episodes'])}개)")
            display(Markdown("**표 7.3-1. 목업 실행 정보**"))
            display(Markdown(nbc.table(nbst.s4_mockup_info_rows(S4_MOCK), nowrap_first=True)))
            display(Markdown("**표 7.3-2. 팔별 D95 (결정 수, 작을수록 빠름)**"))
            display(Markdown(nbc.table(nbst.s4_mockup_metric_rows(S4_MOCK, "d95r"), nowrap_first=True)))
            display(Markdown("**표 7.3-3. 팔별 생성 응용 바이트 (MB, 작을수록 적게 보냄)**"))
            display(Markdown(nbc.table(nbst.s4_mockup_metric_rows(S4_MOCK, "bytes"), nowrap_first=True)))
            display(Markdown("**표 7.3-4. 모듈별 하나 더하기 비와 하나 빼기 비 (위: D95, 아래: 생성 바이트)**"))
            display(Markdown(nbc.table(nbst.s4_mockup_ratio_rows(S4_MOCK, "d95r"), nowrap_first=True)))
            display(Markdown(nbc.table(nbst.s4_mockup_ratio_rows(S4_MOCK, "app_bytes_generated"), nowrap_first=True)))
            display(Markdown(f"**표 7.3-5. {S4_MODULE_ARM} 팔의 모드 사유와 모듈 발동 (조건별)**"))
            display(Markdown(nbc.table(nbst.s4_mockup_module_rows(S4_MOCK, S4_MODULE_ARM), nowrap_first=True)))
            display(Markdown("**표 7.3-6. 팔별 전달률 (%, 전달 바이트/생성 바이트)**"))
            display(Markdown(nbc.table(nbst.s4_mockup_metric_rows(S4_MOCK, "delivery"), nowrap_first=True)))
        """),

        _role_code("study-s4-mock-timeline", """
        # 이 셀이 하는 일: 저장된 목업 에피소드에서 로봇별 중계(R)/직접(D) 모드 타임라인을 그린다(실행·파일 쓰기 없음).
        # 바꿔도 되는 값: S4_TIMELINE_CASES(그릴 (조건, 팔) 목록)
        # 실행 시간 대략: 그림당 1초 안팎
        S4_TIMELINE_CASES = [("loss30", "H37"), ("loss30", "H-LB"), ("sub_ghz_lowrate", "H37"), ("sub_ghz_lowrate", "H-G")]
        if S4_MOCK is None:
            print("저장된 목업이 없어 타임라인을 그리지 않는다")
        else:
            for _k, (_cond, _arm) in enumerate(S4_TIMELINE_CASES, start=1):
                _rec = S4_MOCK["episodes"].get((_cond, _arm))
                if _rec is None:
                    print(f"기록 없음: {_cond}__{_arm}")
                    continue
                _title = (f"그림 7.3-{_k}. {nbst._cond_label(_cond)}, {_arm}({nbst._arm_state_text(_arm)}): "
                          f"D95 {_rec.get('d95r')}, 생성 {float(_rec.get('app_bytes_generated') or 0) / 1e6:.2f} MB")
                _fig = nbst.s4_mockup_mode_figure(_rec, title=_title)
                display(_fig)
                del _fig
        """),

        _role_md("study-s4-mock-play-read", """
        **결과 해석**
        - 30% 손실에서 L을 켠 팔(H-L, H-LB)은 로봇-시간의 71~74%를 L 걸쇠로 R 모드에 두며, D95가 H37의 63에서 57~61로 줄었다.
            - 그림 7.3-1에서 H37은 끝까지 D 모드에 머물고, 그림 7.3-2에서 H-LB는 30초 안팎에 걸쇠가 걸려 R 모드로 넘어간다.
        - B를 켠 팔은 sub-GHz와 10 kbit/s에서 생성 바이트를 약 40% 줄였고(하나 더하기 비 0.58, 0.62), 같은 조건의 D95도 늘지 않았다.
        - sub-GHz에서 H37은 끝까지 R 모드였고(그림 7.3-3), G만 켠 팔(H-G)은 로봇-시간의 약 40%를 D 모드로 보내며 D95가 두 배(224 대 112)였다(그림 7.3-4).
            - 이 기록과 시운전 결과가 G를 설계에서 뺀 근거다.
        - G를 뺀 L과 B 조합(H-LB)은 네 조건 모두에서 D95가 H37보다 크지 않았다.
        - 모든 값은 지도 한 장, 시드 하나의 시연 값이며, 모듈 기여의 크기와 신뢰 구간은 `04_benchmark` 14절의 평가가 정한다.
        """),

        # ------------------------------------------------------------------------------------ 7.4 합성 신호 목업
        _role_md("study-s4-mock-syn-md", """
        #### 7.4 합성 신호 목업

        - 시뮬레이터 없이 `sim2d_gen3.rah_modules`의 세 모듈 클래스에 합성 입력을 넣어 규칙 자체의 동작을 보인다.
        - L은 처음 150초 동안 D 모드 메시지가 실패하다가 링크가 나아지는 입력에서 걸쇠가 걸리고 풀리는 시점을 보인다.
        - G는 로봇 다섯 대의 인접 행렬 세 가지(완전 연결, 사슬, 허브)에서 직접 도달 비 κ와 모드를 보인다.
        - B는 매초 허용량이 1,000바이트씩 늘 때 보호 송신, 요약, 중계 송신이 한도 β·A + B0 안에서 보내지거나 미뤄지는 시점을 보인다.
        """),

        _role_code("study-s4-mock-syn", """
        # 이 셀이 하는 일: 목업 요약에 저장된 합성 신호 목업 L, G, B의 결과를 표로 보인다(실행·파일 쓰기 없음).
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        if S4_MOCK is None:
            print("저장된 목업이 없다")
        else:
            _syn = S4_MOCK["summary"].get("synthetic") or {}
            print("L 매개변수:", (_syn.get("loss") or {}).get("params"))
            display(Markdown("**표 7.4-1. 합성 신호 목업 L (모드와 걸쇠가 바뀐 시점)**"))
            display(Markdown(nbc.table(nbst.s4_synthetic_loss_rows(S4_MOCK), nowrap_first=True)))
            display(Markdown(f"**표 7.4-2. 합성 신호 목업 G (κ_min = {(_syn.get('reach') or {}).get('kappa_min')})**"))
            display(Markdown(nbc.table(nbst.s4_synthetic_reach_rows(S4_MOCK), nowrap_first=True)))
            _b = _syn.get("budget") or {}
            display(Markdown(f"**표 7.4-3. 합성 신호 목업 B (β = {_b.get('beta')}, B0 = {_b.get('burst_bytes')}바이트, 처음 두 시점과 미룸 시점)**"))
            display(Markdown(nbc.table(nbst.s4_synthetic_budget_rows(S4_MOCK), nowrap_first=True)))
        """),

        _role_md("study-s4-mock-syn-read", """
        **결과 해석**
        - L은 실패가 이어진 25초에 걸쇠를 걸어 R 모드로 가고, 1홉 손실률 q̂_1이 0.10 이하로 내려간 185초에 걸쇠를 풀어 D 모드로 돌아온다.
        - G는 같은 성분의 모든 구성원이 1홉 이웃인 로봇(완전 연결의 다섯 대, 허브의 0번)만 D 모드를 유지한다.
        - B는 자기 칸의 보호 송신은 항상 보내고, 사용량이 한도에 닿는 시점부터 중계 송신과 요약을 번갈아 미룬다.
        """),

        # ------------------------------------------------------------------------------------ 7.5 S4 평가 장면 재생
        _role_md("study-s4-scene-md", """
        #### 7.5 S4 평가 장면 재생 (H37 대 기존 지도 공유 방법, 시연용)

        - S4 평가는 9.7절 경로로 H37(S3 하이브리드 RAH, 모듈 L과 B 꺼짐)을 기존 지도 공유 방법 네 종과 비교했다(`04_benchmark` 14.4절).
            - MB는 MARBLE형, MO는 MOCHA형, DC는 δ-CRDT형, SH는 Shi형이며, 설정은 S4 조정에서 고른 값이다.
        - 판정 결과는 10 kbit/s에서 H37이 네 기준선보다 8.5~26.9% 빨랐지만, sub-GHz에서 가장 뒤처진 로봇 하나의 지식(K25)이 낮아 FAIL이었다.
        - 이 절은 두 조건(10 kbit/s, sub-GHz)에서 다섯 팔의 에피소드 하나씩을 재생해, 팀 전체의 탐색과 가장 뒤처진 로봇의 지식이 어떻게 다르게 자라는지 보인다.
        - 재생할 에피소드는 결과를 보기 전에 정한 규칙으로 고른다.
            - 규칙은 S4 평가 계획의 첫 지도(`synthetic_factory__n016_b210000`), 평가 시드 목록의 첫 시드(5), 정책 R1이다.
            - 조건 설정은 사전등록 사양 JSON에 동결된 평가 조건(`s4e_<팔>_r4`, `s4e_<팔>_sg`)을 그대로 쓴다.
        - 같은 규칙으로 돌린 H37의 10 kbit/s 에피소드는 평가 원본 행과 D95(46), K25(0.371), 생성 바이트(1,903,911)가 같았다(2026-12-16 확인).
        - K25는 25결정 시점에 활성 로봇마다 정답 자유 칸 중 자기가 자유로 아는 비율을 구해 그 최솟값을 낸 값이다(S2 명세 12.4절).
        - 기록이 없으면 `RUN_S4_SCENES = True`로 바꿔 이 커널에서 재생한다.
            - 저장 위치는 `outputs/gen3/s4_eval_scenes_20261216/playback/`이고, 같은 설정의 기록은 다시 돌리지 않고 읽는다.
            - 에피소드 하나는 H37 10 kbit/s 기준 약 1분이며, DC처럼 바이트가 많은 팔은 더 오래 걸릴 수 있다.
            - 시작 전에 공용 점검(동시 재생 수, GPU 소속, 커밋, `cpu_gate`)을 하고, 통과하지 못하면 재생하지 않는다.
        - 에피소드 하나의 시연이며 판정이나 논문 수치로 쓰지 않는다.
        """),

        _role_code("study-s4-scene", """
        # 이 셀이 하는 일: S4 평가 장면(첫 지도, 시드 5, R1)의 재생 기록을 읽어 요약 표, 탐색률·최저 로봇 지식 곡선, 비교 판, GIF를 보인다(RUN_S4_SCENES=True면 기록이 없는 팔만 재생해 저장한다).
        # 바꿔도 되는 값: RUN_S4_SCENES, RERUN_S4_SCENES, S4_SCENE_CONDITIONS, S4_SCENE_ARMS, S4_SCENE_GIF_ARMS, S4_SCENE_SHOW_GIFS
        # 실행 시간 대략: 저장본 읽기와 그림 5~30초(GIF 포함), 켜면 에피소드당 1분 이상(팔과 조건에 따라 다름)
        import importlib
        from sim2d_gen3.nbtools import studies as nbst

        if not hasattr(nbst, "s4_scene_plan"):
            nbst = importlib.reload(nbst)
        RUN_S4_SCENES = False             # True면 기록이 없는 장면만 재생해 저장한다
        RERUN_S4_SCENES = False           # True면 기록이 있어도 다시 재생한다(RUN_S4_SCENES도 켜야 한다)
        S4_SCENE_CONDITIONS = ("rate1e4", "sub_ghz_lowrate")
        S4_SCENE_ARMS = ("H37", "MB", "MO", "DC", "SH")
        S4_SCENE_GIF_ARMS = ("H37", "MB")  # GIF로 보일 팔(조건마다)
        S4_SCENE_SHOW_GIFS = True
        S4_SCENE_ROBOTS, S4_SCENE_HORIZON = 16, 1200

        S4_PREREG = globals().get("S4_PREREG") or nbst.load_s4_prereg(ROOT)
        S4_SCENE_PLAN = nbst.s4_scene_plan(S4_PREREG, S4_SCENE_CONDITIONS, S4_SCENE_ARMS)
        S4_SCENE_DIR = nbc.output_dir(nbst.S4_SCENE_REL, root=ROOT) / "playback"     # 경로만 정한다
        S4_SCENE_RECORDS = {}
        if not S4_SCENE_PLAN["entries"]:
            print("S4 평가 계획을 읽지 못했다(사전등록 사양 JSON의 phase2_freeze.plans.eval).")
        else:
            display(Markdown(f"**재생 대상:** 집합 `{S4_SCENE_PLAN['split']}`, 지도 `{S4_SCENE_PLAN['map_id']}`, "
                             f"시드 {S4_SCENE_PLAN['seed']}, 정책 {S4_SCENE_PLAN['policy']}, {S4_SCENE_ROBOTS}대, 지평 {S4_SCENE_HORIZON}결정"))
            if S4_SCENE_PLAN["missing"]:
                print("사양에 없는 평가 조건(건너뜀):", ", ".join(S4_SCENE_PLAN["missing"]))
            _model = nbs.resolve_model(S4_SCENE_PLAN["policy"], [], S4_SCENE_DIR.parent)
            _status = []
            for _e in S4_SCENE_PLAN["entries"]:
                _ep = nbs.episode_config(map_id=S4_SCENE_PLAN["map_id"], split=S4_SCENE_PLAN["split"],
                                         seed=S4_SCENE_PLAN["seed"], n_robots=S4_SCENE_ROBOTS,
                                         condition=_e["condition_name"], max_decisions=S4_SCENE_HORIZON,
                                         custom_conditions={_e["condition_name"]: _e["custom"]}, frame_every=1)
                _rec, _how = nbs.get_or_run(ROOT, S4_SCENE_DIR, _model, _ep, run=False, rerun=False)
                if (_rec is None or RERUN_S4_SCENES) and RUN_S4_SCENES:
                    _pf = nbs.playback_preflight(ROOT, S4_SCENE_DIR, _ep)               # 시작 직전 점검(에피소드마다)
                    if not _pf.ok:
                        display(Markdown(f"**{_e['label']}부터 재생하지 않았다(점검 실패)**"
                                         + "".join(f"<br>- {r}" for r in _pf.reasons)))
                        break
                    _rec, _how = nbs.get_or_run(ROOT, S4_SCENE_DIR, _model, _ep, run=True, rerun=RERUN_S4_SCENES,
                                                preflight_report=_pf)
                    print(f"{_e['label']}: {_how} ({_rec['meta']['wall_seconds']:.0f}초)")
                if _rec is not None:
                    S4_SCENE_RECORDS[_e["file_stem"]] = _rec
                _status.append({"장면": _e["label"], "평가 조건": f"`{_e['condition_name']}`",
                                "기록": "있음" if _rec is not None else "없음(RUN_S4_SCENES=True로 재생)"})
            display(Markdown("**표 7.5-1. 장면 재생 기록 상태**"))
            display(Markdown(nbc.table(_status, nowrap_first=True)))
            if S4_SCENE_RECORDS:
                display(Markdown("**표 7.5-2. 장면 요약 (에피소드 하나의 시연 값, 판정 아님)**"))
                display(Markdown(nbc.table(nbst.s4_scene_summary_rows(S4_SCENE_PLAN, S4_SCENE_RECORDS), nowrap_first=True)))
                _fps = float(globals().get("GIF_FPS", 2.5))
                _mf = max(int(globals().get("MAX_FRAMES", 60)), 120)
                for _k, _cond in enumerate(S4_SCENE_CONDITIONS, start=1):
                    _recs = [S4_SCENE_RECORDS[e["file_stem"]] for e in S4_SCENE_PLAN["entries"]
                             if e["condition"] == _cond and e["file_stem"] in S4_SCENE_RECORDS]
                    if not _recs:
                        continue
                    display(Markdown(f"**그림 7.5-{_k}. {nbst._cond_label(_cond)}: 팔별 팀 탐색률과 최저 로봇 지식**"))
                    display(_kfig := nbst.s4_scene_knowledge_figure(S4_SCENE_PLAN, S4_SCENE_RECORDS, _cond))
                    del _kfig
                    _bfig = nbs.comparison_board(_recs)
                    plt.show()
                    plt.close(_bfig)
                    if S4_SCENE_SHOW_GIFS:
                        for _a in S4_SCENE_GIF_ARMS:
                            _r = S4_SCENE_RECORDS.get(f"{_cond}__{_a}")
                            if _r is None:
                                continue
                            _gdata = nbs.render_gif(_r, max_frames=_mf, fps=_fps)
                            display(HTML(nbs.gif_html(_gdata, caption=f"{nbst.s4_arm_label(_a)} [{nbst._cond_label(_cond)}] "
                                                                       f"({_fps:g} fps, 결정당 프레임)")))
                            del _gdata
        """, HEAVY),

        _role_md("study-s4-scene-read", """
        **결과 확인**
        - 기록이 없으면 표 7.5-1에 "없음"만 보이고 그림은 나오지 않는 것이 정상이며, `RUN_S4_SCENES = True`로 재생한 뒤 다시 실행한다.
        - 표 7.5-2의 D95는 팀 전체가 아는 자유 칸이 95%에 이른 결정 수이고, 에피소드는 그 시점에 끝난다.
        - 그림 7.5-1과 7.5-2의 왼쪽은 팀 전체의 탐색률, 오른쪽은 결정마다 가장 적게 아는 로봇의 지식이며, 세로 점선이 K25를 읽는 25결정이다.
        - 평가 평균(`04_benchmark` 표 14.5-2)으로는 sub-GHz에서 H37의 K25가 0.113으로 MB 0.421, MO 0.400, SH 0.316보다 낮았다.
            - 이 장면에서 sub-GHz의 H37 곡선이 왼쪽에서는 빨리 오르지만 오른쪽에서는 낮게 머무는지 보면, 판정을 FAIL로 만든 약점이 어떤 모습인지 알 수 있다.
        - 이 값은 지도 한 장과 시드 하나의 시연이며, 크기와 신뢰 구간은 `04_benchmark` 14.4절의 판정이 정한다.
        - 이 약점은 S5의 제안 P5(H37에 바이트 예산 B를 더한 팔)가 겨냥하는 지점이고, S5 판정의 지식 칸이 사전등록된 규칙으로 검증한다.
        """),

        # ------------------------------------------------------------------------------------ 8. 상호작용과 상황별 비교
        _role_md("study-inter-md", f"""
        ### 8. 로봇 사이 상호작용과 상황별 비교 (시연용)

        - 이 절은 3세대 시뮬레이션에서 로봇끼리 주고받는 일(규칙 A와 B, 지도 메시지 통신, 고장)이 언제, 어느 로봇 사이에서 일어나는지 보인다.
        - 같은 지도와 시드에서 조건 하나만 바꾼 비교군을 재생해 결과를 나란히 놓는다.
        - 재생 기록기는 시뮬레이터가 이미 남기는 기록을 읽기만 하며, 정책, 판정 규칙, 평가 코드는 바꾸지 않는다.

        #### 8.1 기록하는 상호작용과 비교군

        | 상호작용 | 뜻 |
        | :--- | :--- |
        | {_nw("양보 (규칙 A)")} | 서로를 아는 두 로봇의 목표가 5칸 안에 있으면, 남은 경로가 긴 로봇이 목표를 넘기고 새 목표를 고른다. |
        | {_nw("기다림 (규칙 B)")} | 한 로봇이 다른 로봇 때문에 그 마이크로스텝에 멈춘다.<br>우선인 로봇(남은 경로가 짧은 로봇)이 곧 지나갈 칸이거나, 앞 로봇이 비키지 못하는 칸일 때다. |
        | {_nw("밀어내기 (규칙 B)")} | 한 로봇이 길을 막은 로봇을 옆 칸으로 비키게 한다.<br>비킨 쪽에는 비켜남이 따로 기록되며, 같은 사건이라 합계에서는 뺀다. |
        | {_nw("물러남 (규칙 B)")} | 좁은 통로에서 마주 오는 로봇을 위해 한 로봇이 통로 밖으로 물러난다. |
        | {_nw("간격 유지 (규칙 B)")} | 한 로봇이 우선인 로봇과의 안전 거리 안으로 들어가지 않으려고 멈춘다. |
        | {_nw("중계 필요")} | 규칙 사건의 두 로봇이 구동부가 고장 난 로봇을 거친 통신으로만 서로를 알았을 때 센다. |
        | {_nw("지도 메시지 통신")} | 결정마다 로봇 쌍별로 보낸 바이트(지도 메시지와 제어·동기 메시지), 도착한 지도 메시지 수, 그 메시지로 받는 로봇이 새로 알게 된 칸 수를 센다. |
        | {_nw("고장")} | 결정마다 로봇 상태(정상, 구동부 고장, 셧다운)를 남긴다.<br>구동부 고장 로봇은 움직이지 못하지만 감지와 통신 중계는 계속하고, 셧다운 로봇은 모든 동작을 멈춘다. |

        | 비교군 | 바꾸는 것 | 나머지 설정 |
        | :--- | :--- | :--- |
        | {_nw("규칙 비교군")} | 규칙 없음(R1), 규칙 A만(R1+A), 규칙 A와 B(R1+AB) | 통신 팔 H37, 고장 없음 |
        | {_nw("고장 비교군")} | 고장 없음, 구동부 고장 2대, 셧다운 1대, 구동부 고장 2대와 셧다운 1대 | 정책 R1+AB, 통신 팔 H37 |
        | {_nw("통신 방식 비교군")} | CUR(전체 쌍 공유), H37(S3 하이브리드 RAH), MB(MARBLE형), MO(MOCHA형), DC(δ-CRDT형), SH(Shi형) | 정책 R1+AB, 고장 없음 |

        - R1은 지역 창 휴리스틱으로 목표를 고르는 정책이고, 규칙 A와 B는 그 위에 얹는 조율 규칙이다.
            - R1+A는 이 절의 보기용 조합이며, 규칙 A의 반경은 R1+AB와 같은 5칸이다.
        - 세 비교군이 함께 쓰는 기준 변형(R1+AB, H37, 고장 없음)은 한 번만 재생하므로 재생할 변형은 모두 11개다.
        - 통신 팔의 설정은 S4 사전등록 사양 JSON에 동결된 값을 그대로 쓴다.
            - CUR은 S4 조정 계획의 `s4t_CUR_<접미사>`, 나머지 팔은 S4 평가 계획의 `s4e_<팔>_<접미사>` 조건이다.
        - 고장 로봇과 시점은 S5 사전등록의 고장 일정 규칙(F1)에서 가져온다.
            - F1 일정은 지도, 시드, 팀 크기로 정해지며 앞의 두 로봇이 구동부 고장, 셋째 로봇이 셧다운이고, 시점은 S5 파일럿이 정한 16결정이다.
            - 부분 비교군(구동부 고장만, 셧다운만)은 같은 일정에서 해당 항목만 남긴다.
        - 재생할 지도와 시드는 결과를 보기 전에 정한 규칙으로 고른다.
            - 기본은 S4 평가 계획의 첫 지도(`synthetic_factory__n016_b210000`)와 첫 평가 시드(5), 16대, 지평 1,200결정, 조건 10 kbit/s다.
        - 봉인 시험 세트와 S5 평가 시드(10~14)는 쓰지 않으며, 도구가 고르려 하면 거부한다.
            - S5의 새 팔(KF, KT, IK, IK-B, P5)은 S5 판정 전이라 통신 비교군에 넣지 않는다.
        - 기록이 없으면 `RUN_SCENARIOS = True`로 바꿔 이 커널에서 재생한다.
            - 저장 위치는 `outputs/gen3/scenario_compare_20261216/playback/`이고, 같은 설정의 기록은 다시 돌리지 않고 읽는다.
            - 에피소드 하나는 1분 안팎이므로 11개를 모두 재생하면 15~30분 걸린다(DC처럼 바이트가 많은 팔은 더 걸릴 수 있다).
            - 에피소드마다 시작 전에 공용 점검(동시 재생 수, GPU 소속, 커밋, `cpu_gate`)을 하고, 통과하지 못하면 그 뒤로는 재생하지 않는다.
        - 결과는 지도 한 장과 시드 하나의 시연이며 판정이나 논문 수치로 쓰지 않는다.
            - 같은 비교군을 지도 세 장과 시드 두 개로 반복한 평균은 `04_benchmark` 15절에서 본다.
        """),

        _role_code("study-inter-run", """
        # 이 셀이 하는 일: 비교군 재생 목록(11개 변형)을 만들고 저장된 재생 기록을 읽는다(RUN_SCENARIOS=True면 기록이 없는 변형만 재생해 저장한다).
        # 바꿔도 되는 값: RUN_SCENARIOS, RERUN_SCENARIOS, SCENARIO_GROUPS, SCENARIO_CONDITION, SCENARIO_MAP_INDEX, SCENARIO_SEED_INDEX, SCENARIO_ROBOTS, SCENARIO_HORIZON
        # 실행 시간 대략: 저장본 읽기 2~10초, 켜면 변형당 1분 안팎(11개 15~30분)
        import importlib
        from sim2d_gen3.nbtools import interactions as nbi
        from sim2d_gen3.nbtools import studies as nbst

        nbs = importlib.reload(nbs) if not hasattr(nbs, "rules_kwargs") else nbs
        nbi = importlib.reload(nbi) if not hasattr(nbi, "scenario_plan") else nbi
        RUN_SCENARIOS = False             # True면 기록이 없는 변형만 재생해 저장한다
        RERUN_SCENARIOS = False           # True면 기록이 있어도 다시 재생한다(RUN_SCENARIOS도 켜야 한다)
        SCENARIO_GROUPS = ("rules", "faults", "comm")   # 규칙, 고장, 통신 방식 비교군
        SCENARIO_CONDITION = "rate1e4"    # 링크 조건(rate1e4, rate1e5, loss30, sub_ghz_lowrate, cluttered_degraded, wifi24_office, wifi5_office)
        SCENARIO_MAP_INDEX, SCENARIO_SEED_INDEX = 0, 0  # S4 평가 계획의 몇 번째 지도와 시드인지(0부터)
        SCENARIO_ROBOTS, SCENARIO_HORIZON = 16, 1200

        S4_PREREG = globals().get("S4_PREREG") or nbst.load_s4_prereg(ROOT)
        SCENARIO_PLAN = nbi.scenario_plan(ROOT, S4_PREREG, groups=SCENARIO_GROUPS, condition=SCENARIO_CONDITION,
                                          map_index=SCENARIO_MAP_INDEX, seed_index=SCENARIO_SEED_INDEX,
                                          n_robots=SCENARIO_ROBOTS)
        SCENARIO_DIR = nbc.output_dir(nbi.SCENARIO_REL, root=ROOT) / "playback"     # 경로만 정한다
        display(Markdown(f"**재생 대상:** 집합 `{SCENARIO_PLAN['split']}`, 지도 `{SCENARIO_PLAN['map_id']}`, "
                         f"시드 {SCENARIO_PLAN['seed']}, 조건 {nbi.COND_LABELS[SCENARIO_CONDITION]}, "
                         f"{SCENARIO_ROBOTS}대, 지평 {SCENARIO_HORIZON}결정, 고장 시점 {SCENARIO_PLAN['s_f']}결정"))
        display(Markdown("**표 8.1-1. 재생할 변형 목록**"))
        display(Markdown(nbc.table(nbi.plan_rows(SCENARIO_PLAN), nowrap_first=True)))
        _out = nbi.run_variants(ROOT, SCENARIO_PLAN, SCENARIO_DIR, run=RUN_SCENARIOS, rerun=RERUN_SCENARIOS,
                                horizon=SCENARIO_HORIZON, frame_every=1)
        SCENARIO_RECORDS = _out["records"]
        if _out["stopped"]:
            display(Markdown(f"**{_out['stopped'][0]}부터 재생하지 않았다(점검 실패)**"
                             + "".join(f"<br>- {r}" for r in _out["stopped"][1])))
        display(Markdown("**표 8.1-2. 재생 기록 상태**"))
        display(Markdown(nbc.table(_out["status"], nowrap_first=True)))
        if not SCENARIO_RECORDS:
            print("저장된 기록이 없다. RUN_SCENARIOS = True로 바꿔 다시 실행한다.")
        """, HEAVY),

        _role_md("study-inter-run-read", """
        **결과 확인**
        - 표 8.1-1의 변형 이름은 `정책__통신 팔__고장` 순서이며, 아래 셀에서 변형을 고를 때 이 이름을 쓴다.
        - 고장 일정 열은 고장 비교군의 변형에서만 채워지고, 결정 번호는 그 결정의 행동이 끝난 직후에 고장이 난다는 뜻이다.
        - 표 8.1-2에 "없음"만 보이면 정상이며, `RUN_SCENARIOS = True`로 재생한 뒤 다시 실행한다.
        - "옛 형식"은 상호작용 배열이 없는 이전 기록이라는 뜻이며, `RERUN_SCENARIOS = True`와 함께 다시 재생한다.
        """),

        _role_md("study-inter-groups-md", """
        #### 8.2 비교군별 요약 표와 곡선

        - 비교군마다 요약 표 하나와 곡선 그림 하나를 보인다.
        - D95는 팀 전체가 아는 자유 칸이 95%에 이른 결정 수(작을수록 빠름)이고, 지평 안에 닿지 못하면 "검열"로 적는다.
        - K25 최저 로봇 지식은 25결정 시점에 셧다운이 아닌 로봇마다 정답 자유 칸 중 자기가 아는 비율을 구해 그 최솟값을 낸 값이다(클수록 좋음).
        - 사건 수는 에피소드 전체의 합이다.
        - 보낸 MB는 지도 공유 정책이 보낸 모든 메시지(지도 메시지와 제어·동기 메시지)의 바이트 합이고, 도착 메시지는 도착한 지도 메시지 수다.
        - 곡선 그림의 셋째 칸은 비교군마다 다르다.
            - 규칙 비교군은 누적 규칙 사건 수, 고장 비교군은 정상 로봇 수, 통신 방식 비교군은 누적 보낸 MB다.
        """),

        _role_code("study-inter-groups", """
        # 이 셀이 하는 일: 8.1절에서 읽은 기록으로 비교군마다 요약 표와 탐색률·최저 로봇 지식·셋째 지표 곡선을 보인다(읽기 전용).
        # 바꿔도 되는 값: 없음(비교군은 8.1절의 SCENARIO_GROUPS를 따른다)
        # 실행 시간 대략: 2~5초
        _recs = globals().get("SCENARIO_RECORDS") or {}
        if not _recs:
            print("기록이 없다. 8.1절 셀을 먼저 실행한다.")
        else:
            for _k, _g in enumerate(SCENARIO_PLAN["groups"], start=1):
                display(Markdown(f"**표 8.2-{_k}. {nbi.GROUP_TITLES[_g]} 요약 (에피소드 하나의 시연 값, 판정 아님)**"))
                display(Markdown(nbc.table(nbi.group_rows(SCENARIO_PLAN, _recs, _g), nowrap_first=True)))
                display(Markdown(f"**그림 8.2-{_k}. {nbi.GROUP_TITLES[_g]}: 팀 탐색률, 최저 로봇 지식, 셋째 지표**"))
                display(_fig := nbi.compare_figure(SCENARIO_PLAN, _recs, _g))
                del _fig
        """),

        _role_md("study-inter-groups-read", """
        **결과 확인**
        - 규칙 비교군에서 R1의 규칙 사건 열이 모두 0이고, R1+A는 양보만, R1+AB는 양보와 규칙 B 사건이 함께 나오면 규칙이 의도대로 켜진 것이다.
        - 고장 비교군에서 고장 열(구동부/셧다운)이 고장 없음 0/0, 구동부 고장 2/0, 셧다운 0/1, 둘 다 2/1로 나오면 일정이 그대로 적용된 것이다.
            - 셧다운 로봇은 지도를 더 받지 못하므로 최저 로봇 지식에서 뺀다.
            - 중계 필요 열은 구동부 고장 로봇이 통신을 이어 준 덕분에 일어난 규칙 사건 수다.
        - 통신 방식 비교군에서는 팔마다 보낸 MB와 도착 메시지 수가 크게 다르며, 같은 바이트로 지도를 얼마나 빨리 퍼뜨리는지가 D95와 K25에 드러난다.
        - 곡선의 빨간 점선은 고장 시점(결정 16 직후)이고, 회색 점선은 95% 선이다.
        - 에피소드 하나의 차이는 지도와 시드에 따라 뒤집힐 수 있으므로, 방향을 판단할 때는 `04_benchmark` 15절의 반복 평균을 함께 본다.
        """),

        _role_md("study-inter-detail-md", """
        #### 8.3 변형별 상호작용 자세히 보기 (시간표, 로봇 쌍 행렬, 사건 표, GIF)

        - 고른 변형마다 네 가지를 보인다.
            - 시간표: 결정마다 규칙 사건 수, 보낸 kB와 도착 메시지, 로봇 상태, 팀 탐색률과 최저 로봇 지식을 위아래로 맞춰 그린다.
            - 로봇 쌍 행렬: 어느 로봇이 어느 로봇에게 양보했는지, 규칙 B로 누가 누구 때문에 멈추거나 비켰는지, 누가 누구에게 몇 MB를 보냈는지 보인다.
            - 사건 표: 고장 사건 전부와 규칙 사건 종류마다 가장 이른 세 건을 쉬운 문장으로 시간 순서대로 적는다.
            - GIF: 결정마다 그 사이에 일어난 양보, 규칙 B, 도착한 지도 메시지, 고장을 지도 위에 겹쳐 그린다.
        - 시간표 상태 줄의 R과 D는 H37 같은 하이브리드 팔의 모드이며, R은 1홉 이웃 중계, D는 직접 전달이다.
        - GIF는 변형당 20~60초가 걸리므로 기본으로 두 변형만 만든다.
        """),

        _role_code("study-inter-detail", """
        # 이 셀이 하는 일: 고른 변형마다 상호작용 시간표, 로봇 쌍 행렬, 쉬운 말 사건 표, 상호작용 GIF를 보인다(읽기 전용, 파일 쓰기 없음).
        # 바꿔도 되는 값: SCENARIO_DETAIL_KEYS, SCENARIO_GIF_KEYS, SCENARIO_SHOW_GIFS, SCENARIO_GIF_FRAMES
        # 실행 시간 대략: 변형당 그림 3~5초, GIF 20~60초
        SCENARIO_DETAIL_KEYS = ("R1+AB__H37__none", "R1+A__H37__none", "R1+AB__H37__both", "R1+AB__MB__none")
        SCENARIO_GIF_KEYS = ("R1+AB__H37__none", "R1+AB__H37__both")
        SCENARIO_SHOW_GIFS = True
        SCENARIO_GIF_FRAMES = 120         # GIF 최대 프레임 수(D95까지를 고르게 나눈다)

        _recs = globals().get("SCENARIO_RECORDS") or {}
        _by_key = {v["key"]: v for v in SCENARIO_PLAN["variants"]} if "SCENARIO_PLAN" in globals() else {}
        _fps = float(globals().get("GIF_FPS", 2.5))
        _shown = 0
        for _key in SCENARIO_DETAIL_KEYS:
            _v, _r = _by_key.get(_key), _recs.get(_key)
            if _v is None or _r is None:
                print(f"{_key}: 재생 목록에 없거나 기록이 없다(8.1절 표 확인)")
                continue
            _shown += 1
            _name = f"{nbi.RULE_LABELS[_v['model_ref']]}, {nbi.COMM_LABELS[_v['arm']]}, {nbi.FAULT_LABELS[_v['fault']]}"
            display(Markdown(f"**그림 8.3-{_shown}a. 상호작용 시간표: {_name}**"))
            display(_fig := nbi.timeline_figure(_r))
            del _fig
            display(Markdown(f"**그림 8.3-{_shown}b. 로봇 쌍 행렬 (빨간 번호는 고장 난 로봇): {_name}**"))
            display(_fig := nbi.pair_figure(_r))
            del _fig
            display(Markdown(f"**표 8.3-{_shown}. 사건 표 (고장 전부와 종류별 첫 세 건): {_name}**"))
            display(Markdown(nbc.table(nbi.event_rows(_r), nowrap_first=True)))
            if SCENARIO_SHOW_GIFS and _key in SCENARIO_GIF_KEYS:
                _gdata = nbi.interaction_gif(_r, max_frames=SCENARIO_GIF_FRAMES, fps=_fps, label=_key)
                display(HTML(nbs.gif_html(_gdata, caption=f"{_name} ({_fps:g} fps)")))
                del _gdata
        """, HEAVY),

        _role_md("study-inter-detail-read", """
        **결과 확인**
        - 시간표 첫 칸의 주황 막대가 양보, 보라 막대가 규칙 B 사건이며, R1+A 변형에서는 보라 막대가 없어야 한다.
        - 둘째 칸의 파란 막대는 그 결정에 보낸 kB(지도 메시지와 제어·동기 메시지), 검은 선은 그 결정에 도착한 지도 메시지 수다.
            - 막대가 있는데 선이 0에 머무는 구간은 보낸 메시지가 아직 도착하지 않았거나 도중에 잃은 구간이다.
        - 셋째 칸에서 주황 줄은 구동부 고장 로봇, 검은 줄은 셧다운 로봇이며, 고장 비교군에서는 빨간 점선 바로 뒤에서 색이 바뀐다.
        - 로봇 쌍 행렬은 행 로봇이 한 일을 열 로봇 기준으로 센 것이므로, 한 줄에 칸이 몰리면 그 로봇이 특정 로봇에게 자주 양보하거나 막힌다는 뜻이다.
        - 사건 표의 "(구동부가 고장 난 로봇의 중계로 서로를 알았다)"는 고장 로봇이 통신 다리 역할을 한 사건이다.
        - GIF 위쪽 글줄은 그 프레임까지의 결정 번호, 탐색률, 직전 프레임 뒤에 일어난 양보, 규칙 B, 도착 메시지 수와 고장 로봇 수다.
        """),
    ]


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록(사용자 수정 보존, 표 첫 열 nowrap, 글머리 기호 정리)."""
    return _build_role_cells()


def legacy_cells() -> list:
    """옛 노트북 12의 셀 목록: ``[(종류, id, 소스, 태그), ...]``(scope가 both 또는 legacy인 셀, 소스는 그대로)."""
    return [(c["cell_type"], c["id"], c["source"], list(c["tags"])) for c in _CELLS if c["scope"] != "role"]
