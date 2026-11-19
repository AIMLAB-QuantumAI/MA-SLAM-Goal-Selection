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
GIF_FPS = 4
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
        _data = nbs.render_gif(_r, max_frames=MAX_FRAMES, fps=GIF_FPS)
        display(Markdown(f"**{_r['meta']['model']['label']}** (훅 {_r['meta'].get('visual_hooks', 0)}개)"))
        display(Image(data=_data, format="gif"))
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
_written = nbs.save_outputs(RECORDS, DIAGS, FIG_DIR, enabled=SAVE_OUTPUTS, max_frames=MAX_FRAMES,
                            overwrite=SAVE_OUTPUTS_OVERWRITE)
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

# ============================================================================================ 공개 함수
_H2 = re.compile(r"^## ", re.M)


def _demote(text: str) -> str:
    """역할 노트북에서는 ``## N. 제목``이 세대 절 안의 소절이다(``###``)."""
    return _H2.sub("### ", text)


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``(scope가 both 또는 role인 셀)."""
    out = []
    for c in _CELLS:
        if c["scope"] == "legacy":
            continue
        src = _demote(c["source"]) if c["cell_type"] == "markdown" else c["source"]
        out.append({"cell_type": c["cell_type"], "id": c["id"], "source": src, "tags": list(c["tags"])})
    return out


def legacy_cells() -> list:
    """옛 노트북 12의 셀 목록: ``[(종류, id, 소스, 태그), ...]``(scope가 both 또는 legacy인 셀, 소스는 그대로)."""
    return [(c["cell_type"], c["id"], c["source"], list(c["tags"])) for c in _CELLS if c["scope"] != "role"]
