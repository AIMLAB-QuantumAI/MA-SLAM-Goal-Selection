"""Generation 3 학습 절의 셀 목록(역할 노트북 01_train). 옛 노트북 11(``11_gen2_train.ipynb``)의 셀이 원본이다.

이 모듈은 두 곳이 같은 셀을 쓴다.

* 조립기 ``scripts/assembly/build_role_notebooks.py``: :func:`cells`가 돌려주는 셀을 ``notebooks/01_train.ipynb``의
  ``## Generation 3 (Gen.N.R): ...`` 절에 넣는다(조립기는 이 파일처럼 ``cells_<역할>.py``만 읽는다).
* 노트북 11 생성기 ``scripts/gen3/build_notebook_11.py``(얇은 래퍼): :func:`legacy_cells`가 돌려주는 셀로 옛 노트북을
  그대로 만든다(``--check``와 ``tests/gen3/test_notebook_11.py``가 계속 통과해야 한다).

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
    "title": "학습",
    "origin": {"number": 11, "file": "11_gen2_train.ipynb"},
    "inputs": ["`outputs/gen3/design_*/matrix.json`(`00_setup`의 출력, 또는 프리셋 목록)", "지도 스위트 v2"],
    "outputs": ["`outputs/gen3/learn/`의 `logs/`와 `model/`(학습기 출력 뿌리의 기본값, `TRAIN_OUT_ROOT`로 바꾼다)", "`outputs/gen3/train_*/`(시작 기록, 처리량, 모델 카드)"],
    "prerequisites": ["`00_setup`의 Generation 3 절(arm 행렬 저장)"],
    "duration": "스위치를 모두 끄면 약 15~45초(점검 표본 2초 포함), 켜면 처리량 측정 1~5분이고 학습은 독립 프로세스로 수십 분에서 수 시간이다",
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
md("nb11-title", scope="legacy", text="""
# 11. gen3 학습: arm별 독립 프로세스 시작, 감시, 중단·재개, 모델 카드

이 노트북은 1단계 모듈형 실험 틀(계약 `docs/research/stage1_experiment_framework_plan_20261118.md` 6절, 7절)의 **학습
노트북**이다. 노트북 10에서 저장한 arm 행렬(또는 프리셋 목록)을 불러 arm x 시드마다 학습기
(`python -m sim2d_gen3.learn.run`, M2c 복제 arm은 `python -m sim2d_gen3.learn.modules.bc_runner`)를 **노트북 커널과
독립된 프로세스**로 시작하고, 학습기가 쓰는 로그를 읽어 진행을 보여 준다. 커널을 닫아도 학습은 계속된다.
""")

md("intro", """
### 이 절의 위치

이 절은 옛 노트북 11(`11_gen2_train.ipynb`)의 Generation 3 학습 절이다. `00_setup`의 Generation 3 절에서 저장한 arm 행렬(또는 프리셋
목록)을 불러 arm x 시드마다 학습기(`python -m sim2d_gen3.learn.run`, 복제 학습 arm은 `python -m sim2d_gen3.learn.modules.bc_runner`)를
**노트북 커널과 독립된 프로세스**로 시작하고, 학습기가 쓰는 로그를 읽어 진행을 보여 준다. 커널을 닫아도 학습은 계속된다.
노트북 기록(시작 기록, 처리량, 모델 카드)은 프로젝트 루트 기준 `outputs/gen3/`에 쓰고, 학습기의 `logs/`와 `model/`은 `outputs/gen3/learn/`
(결과 폴더 아래 `learn`, 2소절의 `TRAIN_OUT_ROOT`로 바꾼다)에 쓴다. 학습기 출력 뿌리가 다른 곳에 있는 모델(이미 있는 실제 규모 학습은 `real_scale_20261119/learn_pilot`)을 04, 05에서 보려면
그 노트북의 `TRAIN_OUT_ROOT`를 그 상대 이름으로 바꾼다.

옛 노트북 번호와 역할 노트북의 대응은 다음과 같다. 이 절의 본문이 말하는 "노트북 11"이나 "5절" 같은 표기는
이 표와 이 절 안의 소절 번호(`### N.`)로 읽는다. 소절 번호는 옛 노트북의 절 번호를 그대로 쓴다.

| 옛 노트북 | 역할 노트북 | 하는 일 |
| :--- | :--- | :--- |
| 10 | `00_setup` | 실험 설계: 변수 선택, 미리보기, arm 행렬 |
| 11 | `01_train` | 학습: arm별 독립 프로세스 시작, 감시, 중단·재개, 모델 카드 |
| 12 | `05_mockup` | 모델별 시뮬레이션: 같은 시드 재생, 애니메이션, 장면 진단 |
| 13 | `04_benchmark` | 모델별 벤치마크: 같은 조건 평가, 짝 비교, 열화 사다리, 목표 판정 |
""", scope="role")

md("nb11-sec0", """
## 0. 개요와 실행 안내

<div style="border:3px solid #444; padding:10px; margin:6px 0;">
<b>고지. 학습 환경의 통신 링크는 문헌의 표준 모형(로그 거리 경로 손실, 다중 벽 감쇠, 로그 정규 그늘 페이딩,
SNR 기반 속도 선택)으로 만든 "실제와 비슷하게 설계한 합성 링크"이며 측정으로 보정되지 않았다.</b>
학습 곡선과 선택 평가 값은 이 합성 링크 위의 값이고 실측 일반화를 뜻하지 않는다. 모델 선택은 사전 규칙대로 검증 집합
(`val_v2`) 한 곳에서만 하며, 보류 시험 집합(`test_*`)은 학습·선택에 쓰지 않는다.
</div>

<div style="border:2px solid #444; padding:10px; margin:6px 0;">
<b>실행 manifest(F2).</b> 학습기는 실행마다 <code>run_manifest</code>(지도 스위트 내용 해시, 해석된 링크 조건, 소스 파일 해시)를 저장한다.
<b>지도·조건·소스가 학습 때와 다르면 재개와 평가가 거부된다(기본).</b> 의도적으로 넘기려면 7절 재개에서 2절
<code>ALLOW_MANIFEST_MISMATCH=True</code>(학습기에 <code>--allow-manifest-mismatch</code>, 시작 기록에 남음), 평가(노트북 12·13,
<code>eval_suite.py</code>)에서는 <code>--allow-manifest-mismatch</code>를 쓴다. 차이는 기록에 남는다.
</div>

### 운영 규칙(사용자 확정)

| 규칙 | 이 노트북에서 |
| :--- | :--- |
| 모든 실행 스위치 기본 `False` | `RUN_BENCH`, `START_TRAIN`, `WATCH_TRAIN`, `RUN_STOP`, `RUN_RESUME`, `SAVE_CARDS`, `SAVE_CARDS_OVERWRITE` |
| 저장된 결과가 있으면 읽어서 출력 | 처리량 측정 결과, 시작 기록, 학습 로그는 파일에서 읽는다. 같은 항목을 두 번 시작하지 않는다 |
| 긴 작업은 독립 프로세스 | 5절 시작 셀만 프로세스를 띄운다. 6절 감시 셀은 파일을 읽기만 한다 |
| 다른 프로젝트 GPU 학습 중이면 시작 거부 | 1절·5절 점검 표(GPU 프로세스, 커밋 여유, `cpu_gate`). 소속을 알 수 없는 GPU 점유가 `GPU_FOREIGN_MB_LIMIT`를 넘어도 시작하지 않는다 |
| 감시 셀은 메모리를 늘리지 않는다 | 기본은 한 번 읽기. 주기 감시는 최대 갱신 횟수·최대 시간 한도, 로그 꼬리만 읽고 읽은 위치를 기억, 매 갱신 그림을 닫음 |
| 중간 상태를 파일에 저장 | 학습기가 업데이트마다 `state.pt`를 쓰고, 노트북은 시작 기록을 `launches/`에 쓴다(재접속하면 그대로 읽는다) |

### 진행 순서

| 절 | 내용 | 실행 스위치 | 시간 대략 |
| :--- | :--- | :--- | :--- |
| **1** | 실행 환경(커널, 패키지, GPU·커밋·CPU 점검 표) | 읽기 전용 | 5~15초(점검 표본 2초 포함) |
| **2** | **실행 변수(핵심 셀)**: arm 출처, arm·시드 선택, 동시 실행 수, 장치, 출력 폴더 | 스위치 정의 | 1~5초(torch 임포트) |
| **3** | 계획표: arm x 시드, 해시, 정보 등급, 예산, 예상 시간, 기존 실행 상태, 공정성 요약 | 읽기 전용 | 1~3초 |
| **4** | 처리량 측정(선택) | `RUN_BENCH` | 꺼짐 0초, 켜면 1~5분(작은 설정 CPU) |
| **5** | 시작 전 점검과 **시작 셀(독립 프로세스)** | `START_TRAIN` | 점검 5~15초, 시작 수 초 |
| **6** | 상태·감시(한 번 읽기 기본, 주기 감시 선택) | `WATCH_TRAIN` | 한 번 1~3초, 감시는 한도까지 |
| **7** | 재개·중단 | `RUN_RESUME`, `RUN_STOP` | 수 초 |
| **8** | 모델 카드(arm별) | `SAVE_CARDS` | 1~3초 |
| **9** | 다음 단계와 학습 실패 점검표 | 읽기 전용 | 1초 |

셀은 위에서부터 차례로 실행한다. 아래 셀은 2절에서 만든 변수만 참조한다.

**실행 증거의 범위.** 저장소의 이 파일은 생성기(`scripts/gen3/build_notebook_11.py`)가 출력 없이 만든 것이다. 2026-11-19
J1a에서 F5 이전 판의 복사본(`outputs/gen3/real_scale_20261119/nb_exec/nb11_*.ipynb`)을 실제 커널에서 실행해 계획표,
GPU 처리량 측정, 실제 규모 B0 학습 시작(커널 종료 뒤에도 생존)까지 확인했다(`docs/research/proposal/20261119_real_scale_notes.md`).
F6에서 바꾼 자원 점검 셀은 복사본 실행으로 다시 확인하지 않았다(합성 입력 시험만, `tests/gen3/test_f6_resource_checks.py`).
""")

# ============================================================================================ 1. 실행 환경
md("nb11-sec1", scope="legacy", text="""
## 1. 실행 환경

커널은 **`MA-SLAM 2D (env_2dsimul)`**을 고른다. 아래 셀은 프로젝트 루트를 자동으로 찾고(경로를 코드에 적지 않는다),
패키지·스레드 표와 시작 전 점검 표(지금 상태, 시작 수 0으로 계산)를 보여 준다.
""")

code("nb11-env", scope="legacy", text="""
# 이 셀이 하는 일: 루트를 찾아 sys.path에 넣고, 커널·패키지·스레드와 GPU·커밋 여유·다른 프로젝트 CPU 계산을 표로 보인다.
# 바꿔도 되는 값: 없음(루트를 못 찾으면 MA_SLAM_GEN3_PROJECT_ROOT 환경변수로 지정한다).
# 실행 시간 대략: 5~15초(nvidia-smi 질의, cpu_gate 표본 2초, 첫 실행은 더 걸릴 수 있다).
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

from IPython.display import HTML, Markdown, clear_output, display
import matplotlib.pyplot as plt

from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import design as nbd
from sim2d_gen3.nbtools import train as nbt

ROOT = nbc.find_project_root(ROOT)
nbc.setup_paths(ROOT)
FONT = nbc.setup_korean_font(10)
ENV_REPORT = nbc.environment_report(ROOT, packages=nbc.DEFAULT_PACKAGES + ("psutil",))
display(Markdown(nbc.table(nbc.environment_rows(ENV_REPORT))))
display(Markdown(nbc.table(ENV_REPORT["packages"])))
_pf_now = nbt.preflight(ROOT, n_to_start=0, running=0, max_parallel=1)       # 상태 보기용(시작에는 쓸 수 없다)
display(Markdown("**지금 상태(시작 수 0으로 계산)**"))
display(Markdown(nbc.table(_pf_now.rows)))
_gpu_rows = [r for r in _pf_now.gpu_apps if r["소속"] != nbt.NOT_TRAINING]
display(Markdown(nbc.table(_gpu_rows) if _gpu_rows else "(학습 후보 GPU 프로세스 없음, 그래픽·일반 앱은 표에서 뺐다)"))
print("한글 글꼴:", FONT or "없음(그림의 한글이 네모로 보일 수 있음)")
""")

md("nb11-sec1-gen3", """
### 1. 실행 환경(Generation 3 도구)

앞의 공통 `## 1. 실행 환경` 셀이 프로젝트 루트(`ROOT`)를 찾았다. 아래 셀은 그 `ROOT`로 Generation 3 노트북 도구(`sim2d_gen3.nbtools`)를 불러오고
패키지·스레드 표와 시작 전 점검 표(지금 상태, 시작 수 0으로 계산)를 보인다. 이 절의 나머지 셀은 여기서 불러온 도구와 `ROOT`를 쓴다.
""", scope="role")

code("nb11-env-gen3", """
# 이 셀이 하는 일: Generation 3 노트북 도구를 불러오고, 커널·패키지·스레드와 GPU·커밋 여유·다른 프로젝트 CPU 계산을 표로 보인다.
# 바꿔도 되는 값: 없음(프로젝트 루트 ROOT는 앞의 공통 실행 환경 셀이 정한다).
# 실행 시간 대략: 5~15초(nvidia-smi 질의, cpu_gate 표본 2초, 첫 실행은 더 걸릴 수 있다).
from IPython.display import HTML, Markdown, clear_output, display
import matplotlib.pyplot as plt

from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import design as nbd
from sim2d_gen3.nbtools import train as nbt

ROOT = nbc.find_project_root(ROOT)
nbc.setup_paths(ROOT)
FONT = nbc.setup_korean_font(10)
ENV_REPORT = nbc.environment_report(ROOT, packages=nbc.DEFAULT_PACKAGES + ("psutil",))
display(Markdown(nbc.table(nbc.environment_rows(ENV_REPORT))))
display(Markdown(nbc.table(ENV_REPORT["packages"])))
_pf_now = nbt.preflight(ROOT, n_to_start=0, running=0, max_parallel=1)       # 상태 보기용(시작에는 쓸 수 없다)
display(Markdown("**지금 상태(시작 수 0으로 계산)**"))
display(Markdown(nbc.table(_pf_now.rows)))
_gpu_rows = [r for r in _pf_now.gpu_apps if r["소속"] != nbt.NOT_TRAINING]
display(Markdown(nbc.table(_gpu_rows) if _gpu_rows else "(학습 후보 GPU 프로세스 없음, 그래픽·일반 앱은 표에서 뺐다)"))
print("한글 글꼴:", FONT or "없음(그림의 한글이 네모로 보일 수 있음)")
""", scope="role")

md("nb11-sec1-read", """
**결과를 읽는 법.** '판정'이 `정상`이면 다음 절로 간다. GPU 점유가 `막힘`이면 다른 프로젝트의 파이썬 GPU 프로세스가 있다는
뜻이며 5절 시작이 거부된다(그 학습이 끝난 뒤 시작). Windows의 `nvidia-smi`는 탐색기·브라우저 같은 그래픽 앱도 GPU
프로세스로 보여 주므로, 실행 파일 이름이 파이썬 계열인 것만 학습 후보로 센다. 이 컴퓨터는 권한 문제로 소속을 읽을 수
없는 프로세스(`[Insufficient Permissions]`)를 항상 하나 보여 준다. 그래서 소속 불명 프로세스가 있다는 것만으로는 막지
않고, GPU 총 사용 메모리에서 이 프로젝트 학습 몫(메모리 표시가 없으면 학습 하나당 약 6,600 MiB, J1a 실측)을 뺀 값이
`GPU_FOREIGN_MB_LIMIT`(기본 4,096 MiB)를 넘을 때 '확인하지 못함'(소속 미확인 점유)으로 시작을 거부한다. 유휴 상태는
약 2.5 GiB다. 커밋 여유는 남은 커밋(GB)이며 시작에 필요한 값은 5절에서 계획표의 `expected_commit_gb`와 예비분으로
계산한다(이 셀은 시작 수 0이라 필요 0으로 보인다). `cpu_gate`가 '주의'면 연관 없는 파이썬이 CPU를 많이 쓰는 중이다
(다른 작업자일 수 있다, 시작은 막지 않는다).
""")

# ============================================================================================ 2. 실행 변수
md("nb11-sec2", """
## 2. 실행 변수 (이 노트북의 핵심 셀)

| 변수 | 무엇 | 바꿀 때 주의 |
| :--- | :--- | :--- |
| `ARM_SOURCE` | 노트북 10 출력 폴더 이름(`design_10`), `matrix.json` 경로, arm 파일 경로, 또는 `None` | 없으면 `ARM_PRESETS`를 쓴다 |
| `ARM_PRESETS` | `ARM_SOURCE`가 없을 때 쓸 프리셋 이름 목록 | 프리셋의 예산은 `None`이라 시작이 거부된다(처리량 측정 뒤 예산을 정한다) |
| `ARM_LABELS` | 계획에 넣을 arm 이름(`None`이면 전부) | 3절 계획표의 `arm` 열 이름 |
| `SEEDS` | 학습 시드(`None`이면 spec의 `train.seeds` 전부) | spec의 시드 목록 안에서만(F1) |
| `SPEC_OVERRIDES` | 모든 arm에 같은 점 표기 덮어쓰기(예: `{"train.total_decisions": 200000}`) | 해시가 노트북 10 행렬과 달라진다. 모든 arm에 같은 값(F2) |
| `LEARN_OVERRIDES` | 학습기 전용 `learn` 구획(예: `{"torch_threads": 2}`) | 바꾸면 학습기 해시가 바뀐다(새 실행) |
| `MAX_PARALLEL` | 동시에 도는 학습 수 한도(기본 1) | 커밋 여유와 GPU 점유를 보고 정한다 |
| `DEVICE` | `"auto"`(학습기 규칙: GPU 있으면 GPU), `"cpu"`, `"cuda"` | 다른 프로젝트 GPU 학습과 병렬 금지 |
| `EXPECTED_COMMIT_GB` | 학습 한 프로세스의 예상 커밋(GB). `None`이면 계획표의 `expected_commit_gb` 열(실제 규모 9.5, 스모크·작은 설정 3.0) | 9.5는 J1a 실측(실제 규모 B0 한 프로세스 `PrivatePageCount` 9,565,274,112 바이트, 약 8.91 GiB, `docs/research/proposal/20261119_real_scale_notes.md`)을 올림한 값이다. 실측값은 기계와 설정에 따라 다르므로 계획표의 expected_commit_gb를 바꿀 수 있다(근거를 남긴다) |
| `COMMIT_RESERVE_GB` | 시작 뒤에도 남아야 할 커밋 예비분(기본 3.0, 커널과 다른 할당) | 필요 = 새 시작의 예상 커밋 합 + 실행 중 학습의 남은 증가분 + 예비분 |
| `GPU_BUSY_MIB`, `GPU_FOREIGN_MB_LIMIT`, `CHECK_CPU_GATE` | GPU 목록이 비었을 때의 사용량 한도, 소속 불명 프로세스가 있을 때 이 프로젝트 학습 몫을 뺀 사용량 한도(기본 4,096 MiB), `cpu_gate` 사용 | 1절 설명 참고 |
| `FORCE_START_UNCHECKED` | 점검 중 "확인하지 못함"(GPU 질의 실패, 소속 미확인 GPU 점유, 커밋 확인 불가, `cpu_gate` 불러오기 실패)이 있어도 시작할지(기본 `False`) | `True`는 위험을 알고 의도적으로 넘길 때만. 시작 기록에 `forced_unchecked`로 남는다. 실제로 막힌 점검은 넘기지 않는다 |
| `ALLOW_MANIFEST_MISMATCH` | 7절 재개에서 저장된 실행 manifest(지도 내용·링크 조건·소스 해시)가 지금과 달라도 재개할지(기본 `False`: 거부) | `True`면 학습기에 `--allow-manifest-mismatch`. 시작 기록에 남는다 |
| `OUT_SUBDIR`, `TRAIN_OUT_ROOT` | 노트북 기록 폴더, 학습기 출력 뿌리(결과 폴더 `outputs/gen3` 아래 상대 이름, 기본 `learn`, 이미 있는 실제 규모 학습은 `real_scale_20261119/learn_pilot`. `None`이면 옛 규칙인 `MA_SLAM_GEN3_OUT_ROOT` 또는 프로젝트 루트) | 상대 이름만 |
| `BENCH`, `WATCH`, `STOP_TARGET`, `STOP_CONFIRM`, `RESUME_TARGET` | 4·6·7절 설정 | 각 절 설명 참고 |
| 스위치 | `RUN_BENCH`, `START_TRAIN`, `WATCH_TRAIN`, `RUN_STOP`, `RUN_RESUME`, `SAVE_CARDS`, `SAVE_CARDS_OVERWRITE` | 기본 `False` |
""")

code("nb11-vars", """
# 이 셀이 하는 일: 실행 변수를 정하고 arm 목록(ARMS), 출력 폴더(OUT_DIR), 학습기 출력 뿌리(LEARN_ROOT)를 만든다.
# 바꿔도 되는 값: 이 셀의 모든 대문자 변수. 바꾼 뒤에는 이 셀부터 아래로 다시 실행한다.
# 실행 시간 대략: 1~5초(학습기 spec 해석 때 torch를 처음 임포트하면 몇 초 걸린다).

# --- arm 출처 -----------------------------------------------------------------------------------
ARM_SOURCE = "design_10"          # 노트북 10의 OUT_SUBDIR(그 안의 matrix.json), 파일 경로, 또는 None
ARM_PRESETS = ["b0_nominal", "m2c_bc_only", "m2a_guidance_channels", "m3_privileged_critic",
               "m7a_degradation_training", "b0_degradation_matched"]     # ARM_SOURCE가 없을 때
ARM_LABELS = None                 # 예: ["b0_nominal", "m3_privileged_critic"]. None이면 전부
SEEDS = None                      # 예: [7]. None이면 spec의 train.seeds 전부
SPEC_OVERRIDES = {}               # 예: {"train.total_decisions": 200000} (모든 arm 같은 값)
LEARN_OVERRIDES = {}              # 예: {"torch_threads": 2}

# --- 실행 자원 ----------------------------------------------------------------------------------
MAX_PARALLEL = 1                  # 동시에 도는 학습 수 한도
DEVICE = "auto"                   # auto | cpu | cuda
EXPECTED_COMMIT_GB = None         # 학습 한 프로세스의 예상 커밋(GB). None이면 계획표 expected_commit_gb(실제 규모 9.5: J1a
                                  # 실측 8.91 GiB 올림, 스모크·작은 설정 3.0). 실측값은 기계와 설정에 따라 다르므로 바꿀 수 있다
COMMIT_RESERVE_GB = 3.0           # 시작 뒤에도 남아야 할 커밋 예비분(GB): 커널과 다른 할당
GPU_BUSY_MIB = 2000               # GPU 프로세스 목록이 비었을 때 이 값보다 GPU 메모리를 쓰면 막는다
GPU_FOREIGN_MB_LIMIT = 4096       # 소속 불명 GPU 프로세스가 있을 때 '이 프로젝트 학습 몫'을 뺀 사용량이 이 값을 넘으면 막는다
CHECK_CPU_GATE = True             # scripts/cpu_gate.py로 감시 프로젝트의 CPU 계산을 확인
FORCE_START_UNCHECKED = False     # True면 '확인하지 못함' 점검을 넘기고 시작한다(시작 기록에 남음). 기본 False
ALLOW_MANIFEST_MISMATCH = False   # 7절 재개: True면 저장 manifest(지도·조건·소스)가 달라도 재개한다. 기본 False(거부)

# --- 출력 ---------------------------------------------------------------------------------------
OUT_SUBDIR = "train_11"           # 노트북 기록(시작 기록, spec 사본, 처리량, 카드)
TRAIN_OUT_ROOT = "learn"         # 학습기 logs/·model/ 뿌리. 결과 폴더(outputs/gen3) 아래 상대 이름. None이면 옛 규칙(MA_SLAM_GEN3_OUT_ROOT 또는 프로젝트 루트)

# --- 4·6·7절 설정 --------------------------------------------------------------------------------
BENCH = {"arm": None, "decisions": 20, "robots": None, "device": "cpu"}    # arm None이면 첫 학습 arm
WATCH = {"refresh_s": 60, "max_refresh": 30, "max_minutes": 30, "stall_minutes": 15, "tail_lines": 5}
STOP_TARGET = None                # 예: ("b0_nominal", 7)
STOP_CONFIRM = ""                 # 중단하려면 7절 표의 '실행 이름'을 그대로 적는다(다르면 거부)
RESUME_TARGET = None              # 예: ("b0_nominal", 7)

# --- 실행 스위치(기본 False) ---------------------------------------------------------------------
RUN_BENCH = False                 # 4절: 처리량을 아주 작게 한 번 잰다(저장본이 있으면 읽기만)
START_TRAIN = False               # 5절: 선택한 arm x 시드를 독립 프로세스로 시작
WATCH_TRAIN = False               # 6절: 주기 감시(한도까지). False면 한 번만 읽는다
RUN_STOP = False                  # 7절: STOP_TARGET 학습을 끝낸다(STOP_CONFIRM 필요)
RUN_RESUME = False                # 7절: RESUME_TARGET 학습을 재개
SAVE_CARDS = False                # 8절: 모델 카드를 OUT_DIR/cards/에 쓴다
SAVE_CARDS_OVERWRITE = False      # 8절: 같은 이름 카드를 덮어쓴다

ARM_PATH, ARM_SOURCE_NOTE = nbt.resolve_arm_source(ARM_SOURCE, root=ROOT)
ARMS = nbt.load_arms(ARM_PATH, presets=ARM_PRESETS if ARM_PATH is None else (), spec_overrides=SPEC_OVERRIDES,
                     labels=ARM_LABELS, learn_overrides=LEARN_OVERRIDES)
OUT_DIR = nbc.output_dir(OUT_SUBDIR, root=ROOT)        # 경로만 정한다(시작·저장할 때 만든다)
LAUNCH_DIR = OUT_DIR / "launches"
LEARN_ROOT = (nbc.output_root(ROOT) / TRAIN_OUT_ROOT).resolve() if TRAIN_OUT_ROOT else nbt.learn_out_root(ROOT)
print("arm 출처:", ARM_PATH or "프리셋 목록", "|", ARM_SOURCE_NOTE)
print(f"arm {len(ARMS)}개:", ", ".join(a.label for a in ARMS))
print("노트북 기록 폴더(아직 만들지 않음):", OUT_DIR)
print("학습기 출력 뿌리(logs/, model/):", LEARN_ROOT)
display(Markdown(nbc.table(nbc.switch_report(globals()))))
""")

md("nb11-sec2-read", """
**결과를 읽는 법.** 'arm 출처'가 노트북 10 출력이면 그 행렬의 arm이, 아니면 `ARM_PRESETS`가 쓰인다. `SpecError`가 나면
`SPEC_OVERRIDES`의 점 표기 오타다(메시지의 가까운 후보를 본다). 학습기 출력 뿌리는 결과 폴더 아래 `learn`(`outputs/gen3/learn`)이 기본이다. 스위치 표의 '규약'이 `부적합`이면 `True`/`False`가 아닌 값을 넣은 것이다.
""")

# ============================================================================================ 3. 계획표
md("nb11-sec3", """
## 3. 계획표

arm x 시드마다 실행기, spec 해시(노트북 10의 P 해시와 학습기 해시), 정보 등급, 학습 예산(`total_decisions`), 예산 종류
(`budget_kind`)와 예산 계산 방식(`train.budget_accounting`), 실제 총 환경 결정 수, 업데이트 수, 예상 시간, 이미 있는 실행의 상태를 보인다. 예상 시간은 4절 처리량 측정 결과가 있을 때만 계산하고, 없으면 `미정`이다(임의
값을 만들지 않는다). **학습 예산이 `None`인 arm이 선택에 있으면 5절 시작 셀이 거부한다.**
""")

code("nb11-plan", """
# 이 셀이 하는 일: 계획표(arm x 시드)와 공정성 점검 요약(F1~F12)을 보인다. 처리량 저장본이 있으면 예상 시간을 계산한다.
# 바꿔도 되는 값: 2절의 ARM_*, SEEDS, SPEC_OVERRIDES, LEARN_OVERRIDES, BENCH.
# 실행 시간 대략: 1~3초.
ITEMS = nbt.plan(ARMS, seeds=SEEDS, root=ROOT, out_root=LEARN_ROOT, launch_dir=LAUNCH_DIR)
BENCH_RESULTS = {}
for _a in ARMS:
    _bp = nbt.bench_path(_a, OUT_DIR, BENCH["decisions"], BENCH["device"])
    _b = nbc.read_cached(_bp, build=False)
    if _b is not None:
        BENCH_RESULTS[_a.label] = _b
display(Markdown(nbc.table(nbt.plan_rows(ITEMS, BENCH_RESULTS))))
FAIR_OK, FAIR_ROWS = nbt.fairness_rows(ARMS)
print("공정성 점검(arm 묶음):", "통과" if FAIR_OK else "오류 있음")
if FAIR_ROWS:
    display(HTML(nbd.html_table(FAIR_ROWS, "등급")))
_none = sorted({it.arm.label for it in ITEMS if it.runner in ("core", "bc_runner")
                and it.budget.get("total_decisions") is None and it.budget.get("override_updates") is None})
if _none:
    print("학습 예산이 None인 arm(시작 거부 대상):", ", ".join(_none))
""")

md("nb11-sec3-read", """
**결과를 읽는 법.** '실행기'가 `core`면 학습기 코어(PPO), `bc_runner`면 M2c 복제 실행기(E1, 단계에 ppo가 있으면 E2까지),
`heuristic`은 비학습 기준선(학습하지 않음, 노트북 12·13), `unsupported`는 미구현(3물결 모듈 등)이다. '학습기 해시'는 학습기
실행 이름 끝 8자리라서 같은 arm·시드의 기존 실행을 찾는 열쇠다. '상태'가 `실행 중`인 항목은 다시 시작하지 않고, `완료`는
spec을 바꿔 새 해시로만 다시 학습한다. 공정성 점검에서 F2(예산), F8(열화 일치 기준선) 오류가 보이면 노트북 10에서
고친다. 프리셋만 쓰면 '일부 arm만 예산' 같은 오류가 날 수 있다. '예산 종류'는 `ppo`(PPO만), `bc_plus_ppo`(BC 뒤 PPO),
`bc_only`(BC만)이고 '예산 계산'의 기본 `total_including_bc`는 BC 결정도 총 예산에 넣는다는 뜻이다. '실제 총 환경 결정(BC 포함)'은
`experiment.budget.effective_decisions(spec)`의 값(업데이트 올림 이후)이며 예상 시간도 이 값으로 계산한다. '예산 종류'가 `오류`면
BC 비용이 총 예산보다 커서 PPO 몫이 남지 않는 등 예산이 성립하지 않는 것이다(노트북 10에서 고친다).
""")

# ============================================================================================ 4. 처리량 측정
md("nb11-sec4", """
## 4. 처리량 측정 (선택)

`RUN_BENCH=True`면 `python -m sim2d_gen3.learn.bench --spec <arm spec> --decisions 20 --with-update`를 자식 프로세스로 한 번
돌려 결정당 초와 PPO 갱신 시간을 보인다(기본 CPU, 작은 설정). 결과는 `OUT_DIR/bench/`에 남고 다음부터는 읽기만 한다.
**이 값으로 예산을 정하는 것은 사용자 몫이다.** 작은 설정의 값은 실제 학습(지도 크기, 16대, GPU, 스레드 수)과 크게 다를
수 있다. 다른 프로젝트 GPU·CPU 계산이 돌고 있으면 측정값도 흔들린다(1절 표).
""")

code("nb11-bench", """
# 이 셀이 하는 일: (켰을 때만) 처리량을 한 번 재고 저장한다. 저장본이 있으면 읽기만 한다.
# 바꿔도 되는 값: 2절의 BENCH(arm, decisions, robots, device), RUN_BENCH.
# 실행 시간 대략: 꺼져 있으면 0초, 켜면 1~5분(첫 numba 컴파일 포함, CPU).
_learned = [a for a in ARMS if nbt.runner_of(a.spec, ROOT)[0] in ("core", "bc_runner")]
BENCH_ARM = next((a for a in _learned if a.label == BENCH["arm"]), _learned[0] if _learned else None)
if BENCH_ARM is None:
    print("측정할 학습 arm이 없다.")
else:
    _bp = nbt.bench_path(BENCH_ARM, OUT_DIR, BENCH["decisions"], BENCH["device"])
    _bench = nbc.read_cached(_bp, lambda: nbt.run_bench(BENCH_ARM, root=ROOT, out_dir=OUT_DIR,
                                                        decisions=BENCH["decisions"], robots=BENCH["robots"],
                                                        device=BENCH["device"]), build=RUN_BENCH)
    if _bench is None:
        print(f"저장된 측정이 없고 RUN_BENCH=False라 재지 않았다({BENCH_ARM.label}):", _bp)
        print("명령 미리보기(실행하지 않음):",
              " ".join(nbt.bench_command(Path("<spec.json>"), decisions=BENCH["decisions"], robots=BENCH["robots"],
                                         device=BENCH["device"])))
    else:
        BENCH_RESULTS[BENCH_ARM.label] = _bench
        _cap = _bench.get("capacity") or {}
        display(Markdown(nbc.table([
            {"항목": "arm", "값": BENCH_ARM.label}, {"항목": "결정 수", "값": _bench.get("decisions")},
            {"항목": "로봇 수", "값": _bench.get("n_robots")}, {"항목": "장치", "값": _bench.get("device")},
            {"항목": "결정당 초(수집)", "값": _bench.get("seconds_per_decision")},
            {"항목": "PPO 갱신 1회 초", "값": _bench.get("ppo_update_s", "-")},
            {"항목": "결정당 정책 추론 초", "값": _cap.get("policy_inference_s_per_decision")},
            {"항목": "학습 가능 파라미터", "값": (_bench.get("params") or {}).get("trainable_params")},
            {"항목": "주의", "값": _bench.get("note")}])))
        _spd = _bench.get("seconds_per_decision")
        if _spd:
            display(Markdown(nbc.table([{"예산(결정 수)": f"{n:,}", "수집만 대략": nbt.fmt_duration(n * _spd)}
                                        for n in (10_000, 100_000, 1_000_000)])))
""")

md("nb11-sec4-read", """
**결과를 읽는 법.** '결정당 초'에 예산(결정 수)을 곱하면 수집 시간의 대략이 나온다(PPO 갱신 시간, 선택 평가 시간은 따로
더해진다). 예산을 정했다면 노트북 10 2절 `TRAIN`의 `train.total_decisions`에 같은 값을 넣어 행렬을 새 해시로 다시 저장하고
이 노트북 2절부터 다시 실행한다(또는 `SPEC_OVERRIDES`로 모든 arm에 같은 값을 준다). 측정이 실패하면 오류 끝부분이
출력된다(흔한 원인: 지도 스위트 위치, 메모리 부족).
""")

# ============================================================================================ 5. 시작
md("nb11-sec5", """
## 5. 시작 (독립 프로세스)

시작 대상은 2절 선택 중 학습 가능한(`core`, `bc_runner`) 항목 가운데 상태가 `없음`인 것이다. `MAX_PARALLEL`에서 실행 중인
수를 뺀 만큼만 시작하고 나머지는 '대기'로 보인다(앞의 학습이 끝난 뒤 이 셀을 다시 실행한다). 복제 실행기 arm(M2c)을 먼저
시작한다. 시작 전 점검(동시 실행 수, 다른 프로젝트 GPU 프로세스, 커밋 여유, `cpu_gate`)을 통과해야 하고, 학습 예산이
`None`인 항목이 있으면 거부한다. 점검 중 하나라도 **확인하지 못함**(GPU 질의 실패, 소속 미확인 GPU 점유, 커밋 확인 불가,
`cpu_gate` 불러오기 실패)이면 시작하지 않는다(F3). GPU가 없는 컴퓨터는 `DEVICE="cpu"`로 두면 GPU 점검이 통과한다. 위험을 알고 의도적으로 넘기려면
`FORCE_START_UNCHECKED=True`(시작 기록에 남음). 같은 항목의 중복 시작은 잠금을 잡은 뒤 최신 시작 기록·살아 있는 pid·완료 상태를
다시 읽어 막는다(셀을 다시 실행해도 `건너뜀: 이미 실행 중`). 학습기의 `run.lock`도 막는다.

**커밋 계산.** 필요 커밋 = 이번에 시작할 항목의 `expected_commit_gb` 합(3절 계획표 열, 또는 2절 `EXPECTED_COMMIT_GB`)
+ 실행 중인 학습이 아직 다 쓰지 않은 증가분(예상 커밋 - 지금 커밋, 학습은 시작 1분 뒤 약 2 GB에서 첫 업데이트 뒤 약
8.9 GB로 커진다) + 예비분 `COMMIT_RESERVE_GB`(3.0). 즉 "이번 시작 뒤에도 예비분이 남는지"를 본다. 예: 실제 규모 학습
하나가 이미 돌고(지금 커밋 약 8.9 GB) 하나를 더 시작하면 필요는 약 9.5 + 0.6 + 3.0 = 13.1 GB이며, 남은 커밋이 8.7 GB면
거부된다. 시작 함수(`start_runs`, `resume_run`)는 셀과 별도로 점검 결과가 통과했는지, 이번 시작 수를 허락했는지, 15분
안의 것인지 다시 확인한다(오래되면 5절 점검 셀을 다시 실행한다).
""")

code("nb11-start-check", """
# 이 셀이 하는 일: 시작 대상과 대기 목록, 시작 전 점검 표, 시작을 막는 이유를 보인다(아무것도 시작하지 않는다).
# 바꿔도 되는 값: 2절의 MAX_PARALLEL, EXPECTED_COMMIT_GB, COMMIT_RESERVE_GB, GPU_BUSY_MIB, GPU_FOREIGN_MB_LIMIT, CHECK_CPU_GATE, DEVICE.
# 실행 시간 대략: 5~15초(nvidia-smi, cpu_gate 표본).
RUNNING_N, RUNNING_PIDS = nbt.running_count(LAUNCH_DIR)
_eligible = [it for it in ITEMS if it.runner in ("core", "bc_runner") and it.state.get("code") == "none"]
_eligible.sort(key=lambda it: (it.runner != "bc_runner", it.arm.label, it.seed))
_slots = max(0, int(MAX_PARALLEL) - RUNNING_N)
TO_START, WAITING = _eligible[:_slots], _eligible[_slots:]
_commit_of = lambda it: float(EXPECTED_COMMIT_GB) if EXPECTED_COMMIT_GB is not None else nbt.item_commit_gb(it)[0]
PREFLIGHT = nbt.preflight(ROOT, n_to_start=len(TO_START), running=RUNNING_N, max_parallel=MAX_PARALLEL,
                          expected_commit_gb=[_commit_of(it) for it in TO_START], reserve_gb=COMMIT_RESERVE_GB,
                          running_expected_gb=max([_commit_of(it) for it in ITEMS], default=None),
                          gpu_busy_mib=GPU_BUSY_MIB, gpu_foreign_mb_limit=GPU_FOREIGN_MB_LIMIT, own_pids=RUNNING_PIDS,
                          check_cpu_gate=CHECK_CPU_GATE, device=DEVICE, force_unchecked=FORCE_START_UNCHECKED)
display(Markdown(nbc.table([{"arm": it.arm.label, "시드": it.seed, "실행기": it.runner, "정보 등급": it.arm.info_class}
                            for it in TO_START]) if TO_START else "(지금 시작할 항목 없음)"))
if WAITING:
    print(f"대기 {len(WAITING)}개(동시 실행 한도 {MAX_PARALLEL}):", ", ".join(f"{w.arm.label}/s{w.seed}" for w in WAITING))
display(Markdown(nbc.table(PREFLIGHT.rows)))
BLOCKERS = nbt.start_check(TO_START) + PREFLIGHT.reasons
if BLOCKERS:
    display(Markdown("**시작이 막히는 이유**\\n\\n" + "\\n".join(f"- {p}" for p in BLOCKERS)))
else:
    print("시작 가능:", len(TO_START), "개" if TO_START else "(시작할 항목이 없다)")
""")

code("nb11-start", """
# 이 셀이 하는 일: START_TRAIN=True일 때만 TO_START를 독립 프로세스로 시작하고 pid·로그 경로를 보인다.
# 바꿔도 되는 값: 2절의 START_TRAIN. (이 셀은 점검 도구에서 실행하지 않는다: 실제 학습을 시작하는 셀)
# 실행 시간 대략: 수 초(프로세스만 띄운다. 학습 자체는 수십 분~수 시간, 노트북과 무관하게 계속된다).
if START_TRAIN:
    STARTED = nbt.start_runs(TO_START, enabled=True, root=ROOT, out_root=LEARN_ROOT, out_dir=OUT_DIR,
                             max_parallel=max(0, int(MAX_PARALLEL) - RUNNING_N), device=None if DEVICE == "auto" else DEVICE,
                             preflight_report=PREFLIGHT, total_max_parallel=MAX_PARALLEL)
    display(Markdown(nbc.table(STARTED)))
    print("6절 셀로 상태를 본다. 커널을 닫아도 학습은 계속된다.")
else:
    print("START_TRAIN=False: 아무것도 시작하지 않았다. 시작하려면 2절에서 True로 바꾸고 2절, 3절, 5절 순서로 실행한다.")
""", tag=SKIP)

md("nb11-sec5-read", """
**결과를 읽는 법.** 시작하면 arm, 시드, pid, 실행 이름, 표준 출력 파일이 표로 나온다. 학습기 로그는
`<학습기 출력 뿌리>/logs/<실행 이름>/`(train.log, metrics.jsonl, status.json), 체크포인트는 `model/<실행 이름>/`에 생긴다.
"시작을 거부한다"가 나오면 메시지의 이유를 고친다: 예산 `None`(4절 측정 뒤 노트북 10에서 예산 기록), 이미 실행 중,
다른 프로젝트 GPU 프로세스, 커밋 여유 부족. 표준 출력 파일 끝에 `RESULT {...}`가 찍히면 학습기가 정상으로 끝난 것이다.
""")

# ============================================================================================ 6. 상태·감시
md("nb11-sec6", """
## 6. 상태와 감시

기본은 **한 번 읽기**다. 학습기 `metrics.jsonl`을 읽은 위치부터만 읽고(최근 4,000행만 메모리에 둔다), `train.log`와 표준
출력은 끝 몇 줄만 읽는다. 곡선은 arm끼리 겹쳐 그리며 **색은 정보 등급**(self 파랑, heuristic_guided 주황, train_privileged
초록, 둘 다 보라), 선 모양은 시드다. `WATCH_TRAIN=True`면 `WATCH`의 간격으로 다시 읽되 최대 갱신 횟수와 최대 시간에서
멈추고, 매 갱신 그림을 닫고 화면을 지운다.
""")

code("nb11-status", """
# 이 셀이 하는 일: 실행 상태를 한 번 읽어 감시 표, 실패 점검 표, 곡선, 표준 출력 꼬리를 보인다.
# 바꿔도 되는 값: 2절의 WATCH(tail_lines, stall_minutes).
# 실행 시간 대략: 1~3초(로그가 크면 첫 읽기만 조금 더).
ITEMS = nbt.plan(ARMS, seeds=SEEDS, root=ROOT, out_root=LEARN_ROOT, launch_dir=LAUNCH_DIR)
VIEWS = nbt.views_from_plan(ITEMS)
for _v in VIEWS:
    _v.refresh()
if not VIEWS:
    print("아직 실행 기록이 없다(5절에서 시작하면 여기에 나온다).")
else:
    display(Markdown(nbc.table(nbt.watch_rows(VIEWS))))
    _health = [f for _v in VIEWS for f in nbt.health_findings(_v, stall_minutes=WATCH["stall_minutes"])]
    display(HTML(nbd.html_table(_health, "등급")) if _health else Markdown("실패 점검: 문제 없음"))
    _fig = nbt.curves_figure(VIEWS)
    plt.show()
    plt.close(_fig)
    for _v in VIEWS:
        _rec = _v.record or {}
        if _rec.get("stdout_log"):
            _lines = nbt.tail_lines(_rec["stdout_log"], WATCH["tail_lines"])
            if _lines:
                print(f"--- {_v.label} s{_v.seed} 표준 출력 끝 {len(_lines)}줄")
                print("\\n".join(_lines))
""")

code("nb11-watch", """
# 이 셀이 하는 일: WATCH_TRAIN=True일 때만 주기 감시. 갱신마다 화면을 지우고 표·곡선을 다시 그린 뒤 그림을 닫는다.
# 바꿔도 되는 값: 2절의 WATCH(refresh_s, max_refresh, max_minutes), WATCH_TRAIN.
# 실행 시간 대략: 꺼져 있으면 0초, 켜면 최대 WATCH['max_minutes']분(모든 학습이 끝나면 먼저 멈춘다).
def _show(views):
    clear_output(wait=True)
    display(Markdown(nbc.table(nbt.watch_rows(views))))
    _h = [f for v in views for f in nbt.health_findings(v, stall_minutes=WATCH["stall_minutes"])]
    if _h:
        display(HTML(nbd.html_table(_h, "등급")))
    fig = nbt.curves_figure(views)
    plt.show()
    plt.close(fig)

if WATCH_TRAIN:
    if not VIEWS:
        print("감시할 실행이 없다.")
    else:
        _n = nbt.watch_loop(VIEWS, show=_show, refresh_s=WATCH["refresh_s"], max_refresh=WATCH["max_refresh"],
                            max_seconds=WATCH["max_minutes"] * 60)
        print(f"감시 끝: {_n}번 갱신(한도 {WATCH['max_refresh']}번, {WATCH['max_minutes']}분). 이어 보려면 다시 실행한다.")
else:
    print("WATCH_TRAIN=False: 주기 감시를 하지 않았다(위 셀이 한 번 읽은 결과를 본다).")
""")

md("nb11-sec6-read", """
**결과를 읽는 법.** 감시 표의 '업데이트'가 늘고 '결정/초'가 일정하면 정상이다. 커버리지는 최근 학습 에피소드의 값이라
들쭉날쭉하다. 엔트로피는 서서히 줄고 KL은 대개 0.01~0.03 근처, 클립 비율은 0.1~0.3 근처에 머문다(봉인 학습기의
`target_kl` 0.035를 크게 넘으면 그 업데이트가 일찍 끊긴다). '선택 평가'는 검증 집합(`val_v2`)의 D95 RMST 기준 선택용
값이며 성능 비교 결과가 아니다(노트북 13). 실패 점검 표에 빨간 행이 있으면 9절 점검표대로 대처한다. 곡선 색으로
`heuristic_guided` arm과 `self` arm을 섞어 읽지 않는다.
""")

# ============================================================================================ 7. 재개·중단
md("nb11-sec7", """
## 7. 재개와 중단

아래 표는 노트북이 시작한 실행의 상태와 재개 가능 여부다. **중단**은 `STOP_TARGET`의 학습 프로세스(와 자식)를 끝낸다.
실수를 막기 위해 `STOP_CONFIRM`에 표의 '실행 이름'을 그대로 적어야 하고, 다르면 거부한다(기본 거부). 학습기는
업데이트마다 `state.pt`를 쓰므로 마지막 업데이트 경계부터 **재개**할 수 있다(`--resume --break-stale-lock`, 같은 spec 해시를
학습기가 확인). 복제 실행기(M2c)는 재개하지 않는다(새 이름으로 다시 시작). 학습기는 저장된 실행 manifest(지도 내용·링크
조건·소스 해시)가 지금과 다르면 재개를 거부한다(기본). 의도적으로 넘기려면 2절 `ALLOW_MANIFEST_MISMATCH=True`로 둔다
(`--allow-manifest-mismatch`, 시작 기록에 `allow_manifest_mismatch`로 남는다).
""")

code("nb11-control-table", """
# 이 셀이 하는 일: 재개·중단 후보 표(상태, 업데이트, state.pt 시각, 재개 가능 여부)를 보인다.
# 바꿔도 되는 값: 없음.
# 실행 시간 대략: 1초.
ITEMS = nbt.plan(ARMS, seeds=SEEDS, root=ROOT, out_root=LEARN_ROOT, launch_dir=LAUNCH_DIR)
_rows = nbt.resume_rows(ITEMS)
display(Markdown(nbc.table(_rows) if _rows else "(재개·중단 후보 없음)"))
print("STOP_TARGET:", STOP_TARGET, "| RESUME_TARGET:", RESUME_TARGET)
""")

code("nb11-control", """
# 이 셀이 하는 일: RUN_STOP=True면 STOP_TARGET을 끝내고(확인 문자열 필요), RUN_RESUME=True면 RESUME_TARGET을 재개한다.
# 바꿔도 되는 값: 2절의 STOP_TARGET, STOP_CONFIRM, RESUME_TARGET, RUN_STOP, RUN_RESUME.
# 실행 시간 대략: 수 초(중단은 최대 30초 기다린 뒤 강제 종료).
#   (이 셀은 점검 도구에서 실행하지 않는다: 실제 프로세스를 끝내거나 시작하는 셀)
def _pick(target):
    if not target:
        return None
    return next((it for it in ITEMS if it.arm.label == target[0] and it.seed == int(target[1])), None)

if RUN_STOP:
    _it = _pick(STOP_TARGET)
    if _it is None or _it.record is None:
        print("중단 대상이 없다(STOP_TARGET이 노트북이 시작한 실행인지 확인).")
    else:
        print(nbt.stop_run(_it.record, confirm=STOP_CONFIRM, launch_dir=LAUNCH_DIR))
if RUN_RESUME:
    _it = _pick(RESUME_TARGET)
    if _it is None:
        print("재개 대상이 없다.")
    else:
        _n, _pids = nbt.running_count(LAUNCH_DIR)
        _exp = float(EXPECTED_COMMIT_GB) if EXPECTED_COMMIT_GB is not None else nbt.item_commit_gb(_it)[0]
        _pf = nbt.preflight(ROOT, n_to_start=1, running=_n, max_parallel=MAX_PARALLEL, expected_commit_gb=_exp,
                            reserve_gb=COMMIT_RESERVE_GB, gpu_busy_mib=GPU_BUSY_MIB,
                            gpu_foreign_mb_limit=GPU_FOREIGN_MB_LIMIT, own_pids=_pids,
                            check_cpu_gate=CHECK_CPU_GATE, device=DEVICE, force_unchecked=FORCE_START_UNCHECKED)
        display(Markdown(nbc.table(_pf.rows)))
        print(nbt.resume_run(_it, enabled=True, root=ROOT, out_dir=OUT_DIR, preflight_report=_pf,
                             device=None if DEVICE == "auto" else DEVICE,
                             allow_manifest_mismatch=ALLOW_MANIFEST_MISMATCH))
if not (RUN_STOP or RUN_RESUME):
    print("RUN_STOP=False, RUN_RESUME=False: 아무것도 하지 않았다.")
""", tag=SKIP)

md("nb11-sec7-read", """
**결과를 읽는 법.** 중단 결과의 `terminated`는 정상 종료 요청으로 끝난 것, `killed`는 기다린 뒤 강제로 끝낸 것이다. 중단한
실행은 상태가 `중단`으로 바뀌고 재개 표에 '재개 가능'이 보인다. 재개가 "재개 spec이 처음 spec과 다르다"로 실패하면 spec을
바꾼 것이므로 새 실행으로 시작해야 한다. "manifest가 다르다"로 실패하면 학습 뒤 지도 스위트, 링크 조건 정의, 소스 파일 중 하나가
바뀐 것이다. 그대로 이어 학습하면 앞뒤 조건이 섞이므로 보통은 새 실행으로 시작하고, 차이가 무해함을 확인한 경우에만
`ALLOW_MANIFEST_MISMATCH=True`로 재개한다. `중단(비정상 종료)`는 프로세스가 기록 없이 끝난 경우다(컴퓨터 재시작, 메모리
부족 등). 표준 출력 끝을 보고 원인을 확인한 뒤 재개한다.
""")

# ============================================================================================ 8. 모델 카드
md("nb11-sec8", """
## 8. 모델 카드 (arm별)

실행마다 spec 해시, 학습 가능 파라미터 수와 B0 대비 비(F6), 결정당 추론 시간, 학습 곡선 요약, 마지막·선택 체크포인트
경로(선택은 사전 규칙대로 검증 집합에서만), 정보 등급, 알려진 한계를 한 장에 모은다. `SAVE_CARDS=True`일 때만
`OUT_DIR/cards/<실행 이름>.json`과 `.md`를 쓴다.
""")

code("nb11-cards", """
# 이 셀이 하는 일: 실행 기록이 있는 arm x 시드의 모델 카드를 보이고, SAVE_CARDS=True면 파일로 쓴다.
# 바꿔도 되는 값: 2절의 SAVE_CARDS, SAVE_CARDS_OVERWRITE.
# 실행 시간 대략: 1~3초.
ITEMS = nbt.plan(ARMS, seeds=SEEDS, root=ROOT, out_root=LEARN_ROOT, launch_dir=LAUNCH_DIR)
CARDS = [nbt.model_card(_v) for _v in nbt.views_from_plan(ITEMS)]
if not CARDS:
    print("카드를 만들 실행이 없다.")
for _c in CARDS:
    display(Markdown(nbt.card_markdown(_c)))
if SAVE_CARDS and CARDS:
    for _p in nbt.write_cards(CARDS, OUT_DIR, overwrite=SAVE_CARDS_OVERWRITE):
        print("썼다:", _p)
elif CARDS:
    print("SAVE_CARDS=False: 카드를 파일로 쓰지 않았다. 위치:", OUT_DIR / "cards")
""")

md("nb11-sec8-read", """
**결과를 읽는 법.** '선택 체크포인트'가 학습기가 사전 규칙(`train.selection_rule`)으로 검증 집합에서 고른 것이며 노트북
12·13은 기본으로 이것을 쓴다. 'B0 대비 비'가 2를 넘거나 0.5보다 작으면 F6 경고가 한계에 적힌다(새 구조 비교 전 용량을
맞춘다). '결정당 추론 시간'은 학습 중 잰 정책 추론 시간이다. 한계 목록의 합성 링크 고지는 모든 카드에 들어간다.
""")

# ============================================================================================ 9. 다음 단계
md("nb11-sec9", """
## 9. 다음 단계와 학습 실패 점검표

1. 학습이 끝나면(상태 `완료`) 8절 카드에서 선택 체크포인트를 확인한다.
2. **노트북 12**(`12_gen2_simulate.ipynb`)에서 학습된 모델과 비학습 기준선을 같은 (지도, 배치, 링크) 시드로 재생해
   동작을 눈으로 확인한다(성능 비교가 아니다).
3. **노트북 13**(`13_gen2_benchmark.ipynb`)에서 짝 비교, 열화 사다리, 2x2 일반화, 정보 등급별 결과를 본다. 판정 표는
   사용자가 동결한 사전등록을 따른다.
""")

code("nb11-next", """
# 이 셀이 하는 일: 학습 실패 점검표(증상, 확인할 곳, 대처)를 보인다.
# 바꿔도 되는 값: 없음.
# 실행 시간 대략: 1초 미만.
display(Markdown(nbc.table(nbt.FAILURE_CHECKLIST)))
""")

md("nb11-sec9-read", """
**결과를 읽는 법.** 6절 실패 점검 표에 나온 증상을 이 표에서 찾아 대처한다. 같은 이름으로 재개해서 고칠 수 있는 것은
비정상 종료뿐이다. 하이퍼파라미터·예산을 바꾸는 것은 새 spec(새 해시)이며 결과를 본 뒤 바꾸면 사후 변경이 된다(계약 9절).
""")

# ============================================================================================ 10. 저장된 결과 보기(역할 노트북 전용)
md("view-md", """
### 10. 저장된 결과 보기

이 소절은 계산하지 않고 이미 저장된 학습 결과만 읽는다. 시작 기록(`train_*/launches/`)과 학습 실행(`logs/<실행 이름>/status.json`)을 출력 폴더와
학습기 출력 뿌리 아래에서 찾아 상태와 갱신 수를 표로 보인다. 결과가 없으면 무엇을 켜면 되는지 안내만 하고 아무것도 만들지 않는다.
학습을 시작하는 셀은 5소절이며 `START_TRAIN`을 켰을 때만 시작한다.
""", scope="role")

code("view", """
# 이 셀이 하는 일: 저장된 결과 보기. 시작 기록(train_*/launches)과 학습 실행(logs/<실행 이름>/status.json)을 찾아 상태와 갱신 수를 표로 보인다(계산하지 않음).
# 바꿔도 되는 값: VIEW_SUBDIR(출력 폴더 안의 하위 폴더 상대 경로, None이면 전부), VIEW_MAX_RUNS, VIEW_MAX_FOLDERS.
# 실행 시간 대략: 1초 미만(파일 읽기만).
from scripts.governance.lib_results import access_result

VIEW_SUBDIR = None                # 예: "real_scale_20261119/learn_pilot". None이면 출력 폴더 전체에서 찾는다
VIEW_MAX_RUNS = 40                # 표에 보일 학습 실행 수 상한
VIEW_MAX_FOLDERS = 5              # 한 번에 보일 시작 기록 폴더 수 상한

VIEW_ROOT = nbc.output_root(ROOT)                      # MA_SLAM_GEN3_OUT, 없으면 프로젝트 루트 기준 outputs/gen3
VIEW_LEARN_ROOT = globals().get("LEARN_ROOT") or (nbc.output_root(ROOT) / "learn")   # 2소절을 실행했다면 그 LEARN_ROOT, 아니면 기본값
VIEW_LAUNCH_DIRS = sorted({p.relative_to(VIEW_ROOT).as_posix() + "/" for pat in ("train_*/launches", "*/train_*/launches")
                           for p in (VIEW_ROOT.glob(pat) if VIEW_ROOT.is_dir() else []) if p.is_dir()})
if VIEW_SUBDIR:
    VIEW_LAUNCH_DIRS = [r for r in VIEW_LAUNCH_DIRS if r.startswith(VIEW_SUBDIR.strip("/") + "/")]
VIEW_LAUNCH_DIRS = VIEW_LAUNCH_DIRS or [globals().get("OUT_SUBDIR", "train_11") + "/launches/"]   # 없으면 2소절의 저장 위치를 안내한다
for _launch_rel in VIEW_LAUNCH_DIRS[:VIEW_MAX_FOLDERS]:
    _records, _state = access_result(VIEW_ROOT, _launch_rel, read=nbt.launch_records, label="시작 기록(5소절 START_TRAIN=True로 시작)")
    if _records is None:
        display(Markdown(_state.message))
    else:
        display(Markdown(f"**시작 기록** {_launch_rel}: {len(_records)}개(표는 최근 10개까지)"))
        display(Markdown(nbc.table([{"시작": r.get("started_at"), "arm": r.get("arm"), "시드": r.get("seed"), "실행기": r.get("runner"),
                                     "실행 이름": r.get("run_name")} for r in _records[:10]])))

_rows, _seen = [], set()
for _kind, _base, _pats in (("출력 폴더", VIEW_ROOT, ("logs/*/status.json", "*/logs/*/status.json", "*/*/logs/*/status.json")),
                            ("학습기 출력 뿌리", VIEW_LEARN_ROOT, ("logs/*/status.json",))):
    _rels = sorted({p.relative_to(_base).as_posix() for pat in _pats for p in (_base.glob(pat) if _base.is_dir() else [])})
    if VIEW_SUBDIR:
        _rels = [r for r in _rels if r.startswith(VIEW_SUBDIR.strip("/") + "/")]
    for _rel in _rels:
        _key = (_base / _rel).resolve()
        if _key in _seen:
            continue
        _seen.add(_key)
        _run, _ = access_result(_base, _rel, read=lambda p: nbt.run_state(p.parent))
        _st = _run["status"] or {}
        _rows.append({"위치": _kind, "실행": _rel.rsplit("/", 2)[-2], "상태": _run["상태"],
                      "갱신": f"{_run['update']}/{_run['total_updates']}" if _run["update"] is not None else "-",
                      "시드": _st.get("seed"), "끝난 시각": _st.get("finished_at") or "-"})
if _rows:
    display(Markdown(f"**학습 실행** {len(_rows)}개(표는 {min(len(_rows), VIEW_MAX_RUNS)}개까지)"))
    display(Markdown(nbc.table(_rows, max_rows=VIEW_MAX_RUNS)))
else:
    display(Markdown("**학습 실행**: 저장된 학습 기록(logs/<실행 이름>/status.json)이 없다. 5소절에서 START_TRAIN=True로 학습을 시작하면 만들어진다."))
""", scope="role")

md("view-read", """
**결과를 읽는 법.** '시작 기록'은 5소절이 시작한 학습의 기록이고, '학습 실행' 표의 상태(`완료`, `실행 중`, `중단`, `실패` 등)와 갱신 수(`지금/전체`)로
진행을 본다. 두 곳 모두 비어 있으면 아직 학습한 적이 없는 것이다. 안내가 보이면 5소절에서 `START_TRAIN = True`로 시작한 뒤 이 셀을 다시 실행한다. 이 셀은
파일을 만들지 않고 학습을 시작하지도 않는다. '실행' 열의 이름은 `05_mockup`과 `04_benchmark`의 Generation 3 절에서 학습 모델을 `run:<실행 이름>`으로
고를 때 쓴다.
""", scope="role")

md("study-s3-tune-md", """
### 11. S3 하이브리드 통신 매개변수 조정 결과 (train_v2)

이 절은 위 1~9소절의 강화학습(PPO) 학습과는 별도로, WSL2 복제본에서 실행 완료된 **S3 통신 매개변수 조정 대기열**(`s3_tune_20261204`, 40개 조각, 3,360 에피소드)의 결과를 읽기 전용으로 요약한다.

- **대상:** 하이브리드 공유 정책 `H`(`hybrid_rah`, 후보 12개), 재조정 `TCP`형(후보 12개), 재조정 `DDS`형(후보 6개), 재조정 `e2e`(`E2E`, 후보 9개) 및 고정 현행 기준선 `CUR`
- **데이터 분할:** `train_v2` 앞 6장(공장 계열) x 시드 {0, 1} x 7개 조건 (`rate1e4`, `rate1e5`, `loss30`, `sub_ghz_lowrate`, `cluttered_degraded`, `wifi24_office`, `wifi5_office`)
- **사전등록 근거:** `docs/research/proposal/20261202_s3_prereg.md` v3.1, 선택 결과 기록 `docs/research/proposal/20261202_s3_prereg.json`
""", scope="role")

code("study-s3-tune", """
# 이 셀이 하는 일: 완료된 S3 조정 선택 결과(H, TCP, DDS, E2E)와 평가 동결 상태, 후보별 조정 점수 그림을 출력한다(읽기 전용).
# 바꿔도 되는 값: 없음.
# 실행 시간 대략: 1~2초.
from sim2d_gen3.nbtools import studies as nbst

S3_PREREG = nbst.load_s3_prereg(ROOT)
S3_TUNE = nbst.load_s3_tune_report(ROOT)

_sel_rows = nbst.s3_selected_rows(S3_PREREG, S3_TUNE)
if not _sel_rows:
    display(Markdown("저장된 S3 조정 선택 결과가 아직 없다(`docs/research/proposal/20261202_s3_prereg.json` 또는 `outputs/gen3/s3_tune_20261204/analysis/s3_tune_select.json`)."))
else:
    display(Markdown("**표 11-1. S3 조정 선택 결과 (train_v2, 정규화 기준 CUR = 1.000)**"))
    display(Markdown(nbc.table(_sel_rows, nowrap_first=True)))
    _fr_rows = nbst.s3_eval_freeze_rows(S3_PREREG)
    if _fr_rows:
        display(Markdown("**표 11-2. S3 평가 동결 상태 요약**"))
        display(Markdown(nbc.table(_fr_rows, nowrap_first=True)))
    if S3_TUNE:
        import io
        from IPython.display import Image as _IPyImage
        _buf = io.BytesIO()
        _obs_fig = nbst.s3_tune_score_figure(S3_TUNE)
        _obs_fig.savefig(_buf, format="png", dpi=110)
        display(_IPyImage(data=_buf.getvalue()))
        del _obs_fig, _buf
""", LIGHT, scope="role")

md("study-s3-tune-read", """
**결과 해석**
- 각 방법의 '조정 점수'는 7개 조건의 `CUR` 평균 D95로 정규화한 값이며, 1.000보다 작을수록 현행 방식보다 빠르다.
- 최적 점수 후보(`c*`)의 1 SE(지도 군집 표준오차) 띠 안에서 25결정 누적 응용 바이트 비가 가장 작은 후보가 자동 선택 규칙(사전등록 5.5절)에 따라 뽑혔다(`H10`, `TCP08`, `DDS00`, `E2E01`).
- `TCP08`의 최대 RTO 상한(10초)은 RFC 6298 2.5 권고(60초 이상) 밖 설정이므로 규격 권고 밖 조정으로 함께 표시된다.
- 이 절의 수치는 모두 `train_v2` 조정 분할의 결과이며 `val_v2` 본 평가(`04_benchmark` 11절)와는 분리된다.
""", scope="role")

# ============================================================================================ 공개 함수
_H2 = re.compile(r"^## ", re.M)


def _demote(text: str) -> str:
    """역할 노트북에서는 ``## N. 제목``이 세대 절 안의 소절이다(``###``)."""
    return _H2.sub("### ", text)


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``(scope가 both 또는 role인 셀)."""
    role_overrides = {
        "intro": textwrap.dedent("""
            - 이 절은 옛 노트북 11(`11_gen2_train.ipynb`)의 Generation 3 학습 절이다.
            - `00_setup`의 Generation 3 절에서 저장한 arm 행렬(또는 프리셋 목록)을 불러 arm x 시드마다 학습기(`python -m sim2d_gen3.learn.run`, 복제 학습 arm은 `python -m sim2d_gen3.learn.modules.bc_runner`)를 **노트북 커널과 독립된 프로세스**로 시작하고, 학습기가 쓰는 로그를 읽어 진행을 보여 준다. 커널을 닫아도 학습은 계속된다.
            - 노트북 기록(시작 기록, 처리량, 모델 카드)은 프로젝트 루트 기준 `outputs/gen3/`에 쓰고, 학습기의 `logs/`와 `model/`은 `outputs/gen3/learn/`(결과 폴더 아래 `learn`, 2소절의 `TRAIN_OUT_ROOT`로 바꾼다)에 쓴다.
            - 학습기 출력 뿌리가 다른 곳에 있는 모델(이미 있는 실제 규모 학습은 `real_scale_20261119/learn_pilot`)을 04, 05에서 보려면 그 노트북의 `TRAIN_OUT_ROOT`를 그 상대 이름으로 바꾼다.

            옛 노트북 번호와 역할 노트북의 대응은 다음과 같다.
            이 절의 본문이 말하는 "노트북 11"이나 "5절" 같은 표기는 이 표와 이 절 안의 소절 번호(`### N.`)로 읽는다. 소절 번호는 옛 노트북의 절 번호를 그대로 쓴다.

            | 옛 노트북 | 역할 노트북 | 하는 일 |
            | :--- | :--- | :--- |
            | 10 | `00_setup` | 실험 설계: 변수 선택, 미리보기, arm 행렬 |
            | 11 | `01_train` | 학습: arm별 독립 프로세스 시작, 감시, 중단·재개, 모델 카드 |
            | 12 | `05_mockup` | 모델별 시뮬레이션: 같은 시드 재생, 애니메이션, 장면 진단 |
            | 13 | `04_benchmark` | 모델별 벤치마크: 같은 조건 평가, 짝 비교, 열화 사다리, 목표 판정 |
        """).strip("\n"),
        "nb11-sec0": textwrap.dedent("""
            ### 0. 개요와 실행 안내

            <div style="border:3px solid #444; padding:10px; margin:6px 0;">
            <b>고지. 학습 환경의 통신 링크는 문헌의 표준 모형(로그 거리 경로 손실, 다중 벽 감쇠, 로그 정규 그늘 페이딩,
            SNR 기반 속도 선택)으로 만든 "실제와 비슷하게 설계한 합성 링크"이며 측정으로 보정되지 않았다.</b>
            학습 곡선과 선택 평가 값은 이 합성 링크 위의 값이고 실측 일반화를 뜻하지 않는다. 모델 선택은 사전 규칙대로 검증 집합
            (`val_v2`) 한 곳에서만 하며, 보류 시험 집합(`test_*`)은 학습·선택에 쓰지 않는다.
            </div>

            <div style="border:2px solid #444; padding:10px; margin:6px 0;">
            <b>실행 manifest(F2).</b> 학습기는 실행마다 <code>run_manifest</code>(지도 스위트 내용 해시, 해석된 링크 조건, 소스 파일 해시)를 저장한다.
            <b>지도·조건·소스가 학습 때와 다르면 재개와 평가가 거부된다(기본).</b> 의도적으로 넘기려면 7절 재개에서 2절
            <code>ALLOW_MANIFEST_MISMATCH=True</code>(학습기에 <code>--allow-manifest-mismatch</code>, 시작 기록에 남음), 평가(노트북 12·13,
            <code>eval_suite.py</code>)에서는 <code>--allow-manifest-mismatch</code>를 쓴다. 차이는 기록에 남는다.
            </div>
        """).strip("\n"),
        "nb11-sec2": textwrap.dedent("""
            ### 2. 실행 변수 (이 노트북의 핵심 셀)

            | 변수 | 무엇 | 바꿀 때 주의 |
            | :--- | :--- | :--- |
            | <span style="white-space: nowrap;">`ARM_SOURCE`</span> | 노트북 10 출력 폴더 이름(`design_10`), `matrix.json` 경로, arm 파일 경로, 또는 `None` | 없으면 `ARM_PRESETS`를 쓴다 |
            | <span style="white-space: nowrap;">`ARM_PRESETS`</span> | `ARM_SOURCE`가 없을 때 쓸 프리셋 이름 목록 | - 프리셋의 예산은 `None`이라 시작이 거부된다<br>- 처리량 측정 뒤 예산을 정한다 |
            | <span style="white-space: nowrap;">`ARM_LABELS`</span> | 계획에 넣을 arm 이름(`None`이면 전부) | 3절 계획표의 `arm` 열 이름 |
            | <span style="white-space: nowrap;">`SEEDS`</span> | 학습 시드<br>(`None`이면 spec의 `train.seeds` 전부) | spec의 시드 목록 안에서만(F1) |
            | <span style="white-space: nowrap;">`SPEC_OVERRIDES`</span> | 모든 arm에 같은 점 표기 덮어쓰기<br>(예: `{"train.total_decisions": 200000}`) | - 해시가 노트북 10 행렬과 달라진다<br>- 모든 arm에 같은 값(F2) |
            | <span style="white-space: nowrap;">`LEARN_OVERRIDES`</span> | 학습기 전용 `learn` 구획(예: `{"torch_threads": 2}`) | 바꾸면 학습기 해시가 바뀐다(새 실행) |
            | <span style="white-space: nowrap;">`MAX_PARALLEL`</span> | 동시에 도는 학습 수 한도(기본 1) | 커밋 여유와 GPU 점유를 보고 정한다 |
            | <span style="white-space: nowrap;">`DEVICE`</span> | `"auto"`(학습기 규칙: GPU 있으면 GPU), <br>`"cpu"`, `"cuda"` | 다른 프로젝트 GPU 학습과 병렬 금지 |
            | <span style="white-space: nowrap;">`EXPECTED_COMMIT_GB`</span> | - 학습 한 프로세스의 예상 커밋(GB)<br>- `None`이면 계획표의 `expected_commit_gb` 열 사용(실제 규모 9.5, 스모크·작은 설정 3.0) | - 9.5는 J1a 실측(실제 규모 B0 한 프로세스 `PrivatePageCount` 9,565,274,112 바이트, 약 8.91 GiB, `docs/research/proposal/20261119_real_scale_notes.md`)을 올림한 값이다<br>- 실측값은 기계와 설정에 따라 다르므로 계획표의 `expected_commit_gb`를 바꿀 수 있다(근거를 남긴다) |
            | <span style="white-space: nowrap;">`COMMIT_RESERVE_GB`</span> | 시작 뒤에도 남아야 할 커밋 예비분<br>(기본 3.0, 커널과 다른 할당) | 필요 = 새 시작의 예상 커밋 합 + 실행 중 학습의 남은 증가분 + 예비분 |
            | `GPU_BUSY_MIB`, `GPU_FOREIGN_MB_LIMIT`, <br>`CHECK_CPU_GATE` | - `GPU_BUSY_MIB`: GPU 목록이 비었을 때의 사용량 한도<br>- `GPU_FOREIGN_MB_LIMIT`: 소속 불명 프로세스가 있을 때 이 프로젝트 학습 몫을 뺀 사용량 한도(기본 4,096 MiB)<br>- `CHECK_CPU_GATE`: `cpu_gate` 사용 | 1절 설명 참고 |
            | <span style="white-space: nowrap;">`FORCE_START_UNCHECKED`</span> | - 점검 중 "확인하지 못함"이 있어도 시작할지(기본 `False`)<br>- 해당 항목: GPU 질의 실패, 소속 미확인 GPU 점유, 커밋 확인 불가, `cpu_gate` 불러오기 실패 | - `True`는 위험을 알고 의도적으로 넘길 때만 사용한다<br>- 시작 기록에 `forced_unchecked`로 남는다<br>- 실제로 막힌 점검은 넘기지 않는다 |
            | <span style="white-space: nowrap;">`ALLOW_MANIFEST_MISMATCH`</span> | - 7절 재개에서 저장된 실행 manifest가 지금과 달라도 재개할지(기본 `False`: 거부)<br>- manifest 항목: 지도 내용·링크 조건·소스 해시 | - `True`면 학습기에 `--allow-manifest-mismatch` 전달<br>- 시작 기록에 남는다 |
            | <span style="white-space: nowrap;">`OUT_SUBDIR`, `TRAIN_OUT_ROOT`</span> | - `OUT_SUBDIR`: 노트북 기록 폴더<br>- `TRAIN_OUT_ROOT`: 학습기 출력 뿌리(`outputs/gen3` 아래 상대 이름, 기본 `learn`, 기존 실제 규모 학습은 `real_scale_20261119/learn_pilot`)<br>- `None`이면 옛 규칙인 `MA_SLAM_GEN3_OUT_ROOT` 또는 프로젝트 루트 사용 | 상대 이름만 |
            | `BENCH`, `WATCH`, `STOP_TARGET`, <br>`STOP_CONFIRM`, `RESUME_TARGET` | 4·6·7절 설정 | 각 절 설명 참고 |
            | <span style="white-space: nowrap;">스위치</span> | - `RUN_BENCH`, `START_TRAIN`, `WATCH_TRAIN`<br>- `RUN_STOP`, `RUN_RESUME`, `SAVE_CARDS`, `SAVE_CARDS_OVERWRITE` | 기본 `False` |

        """).strip("\n"),
        "nb11-sec3-read": textwrap.dedent("""
            **결과를 읽는 법.**
            - '실행기'가 `core`면 학습기 코어(PPO), `bc_runner`면 M2c 복제 실행기(E1, 단계에 ppo가 있으면 E2까지), `heuristic`은 비학습 기준선(학습하지 않음, 노트북 12·13), `unsupported`는 미구현(3물결 모듈 등)이다.
            - '학습기 해시'는 학습기 실행 이름 끝 8자리라서 같은 arm·시드의 기존 실행을 찾는 열쇠다. '상태'가 `실행 중`인 항목은 다시 시작하지 않고, `완료`는 spec을 바꿔 새 해시로만 다시 학습한다.
            - 공정성 점검에서 F2(예산), F8(열화 일치 기준선) 오류가 보이면 노트북 10에서 고친다.
            - 프리셋만 쓰면 '일부 arm만 예산' 같은 오류가 날 수 있다. '예산 종류'는 `ppo`(PPO만), `bc_plus_ppo`(BC 뒤 PPO), `bc_only`(BC만)이고 '예산 계산'의 기본 `total_including_bc`는 BC 결정도 총 예산에 넣는다는 뜻이다.
            - '실제 총 환경 결정(BC 포함)'은 `experiment.budget.effective_decisions(spec)`의 값(업데이트 올림 이후)이며 예상 시간도 이 값으로 계산한다. '예산 종류'가 `오류`면 BC 비용이 총 예산보다 커서 PPO 몫이 남지 않는 등 예산이 성립하지 않는 것이다(노트북 10에서 고친다).
        """).strip("\n"),
        "nb11-sec4": textwrap.dedent("""
            ### 4. 처리량 측정 (선택)

            - `RUN_BENCH=True`면 `python -m sim2d_gen3.learn.bench --spec <arm spec> --decisions 20 --with-update`를 자식 프로세스로 한 번 돌려 결정당 초와 PPO 갱신 시간을 보인다(기본 CPU, 작은 설정). 결과는 `OUT_DIR/bench/`에 남고 다음부터는 읽기만 한다.

            - **이 값으로 예산을 정하는 것은 사용자 몫이다.**
                - 작은 설정의 값은 실제 학습(지도 크기, 16대, GPU, 스레드 수)과 크게 다를 수 있다.
                - 다른 프로젝트 GPU·CPU 계산이 돌고 있으면 측정값도 흔들린다(1절 표).
        """).strip("\n"),
    }
    sec0_rules_extra = textwrap.dedent("""
        ### 운영 규칙(사용자 확정)

        | 규칙 | 이 노트북에서 |
        | :--- | :--- |
        | 모든 실행 스위치 기본 `False` | `RUN_BENCH`, `START_TRAIN`, `WATCH_TRAIN`, `RUN_STOP`, `RUN_RESUME`, `SAVE_CARDS`, `SAVE_CARDS_OVERWRITE` |
        | 저장된 결과가 있으면 읽어서 출력 | 처리량 측정 결과, 시작 기록, 학습 로그는 파일에서 읽는다. 같은 항목을 두 번 시작하지 않는다 |
        | 긴 작업은 독립 프로세스 | 5절 시작 셀만 프로세스를 띄운다. 6절 감시 셀은 파일을 읽기만 한다 |
        | 다른 프로젝트 GPU 학습 중이면 시작 거부 | 1절·5절 점검 표(GPU 프로세스, 커밋 여유, `cpu_gate`). 소속을 알 수 없는 GPU 점유가 `GPU_FOREIGN_MB_LIMIT`를 넘어도 시작하지 않는다 |
        | 감시 셀은 메모리를 늘리지 않는다 | 기본은 한 번 읽기. 주기 감시는 최대 갱신 횟수·최대 시간 한도, 로그 꼬리만 읽고 읽은 위치를 기억, 매 갱신 그림을 닫음 |
        | 중간 상태를 파일에 저장 | 학습기가 업데이트마다 `state.pt`를 쓰고, 노트북은 시작 기록을 `launches/`에 쓴다(재접속하면 그대로 읽는다) |

        ### 진행 순서

        | 절 | 내용 | 실행 스위치 | 시간 대략 |
        | :--- | :--- | :--- | :--- |
        | **1** | 실행 환경(커널, 패키지, GPU·커밋·CPU 점검 표) | 읽기 전용 | 5~15초(점검 표본 2초 포함) |
        | **2** | **실행 변수(핵심 셀)**: arm 출처, arm·시드 선택, 동시 실행 수, 장치, 출력 폴더 | 스위치 정의 | 1~5초(torch 임포트) |
        | **3** | 계획표: arm x 시드, 해시, 정보 등급, 예산, 예상 시간, 기존 실행 상태, 공정성 요약 | 읽기 전용 | 1~3초 |
        | **4** | 처리량 측정(선택) | `RUN_BENCH` | 꺼짐 0초, 켜면 1~5분(작은 설정 CPU) |
        | **5** | 시작 전 점검과 **시작 셀(독립 프로세스)** | `START_TRAIN` | 점검 5~15초, 시작 수 초 |
        | **6** | 상태·감시(한 번 읽기 기본, 주기 감시 선택) | `WATCH_TRAIN` | 한 번 1~3초, 감시는 한도까지 |
        | **7** | 재개·중단 | `RUN_RESUME`, `RUN_STOP` | 수 초 |
        | **8** | 모델 카드(arm별) | `SAVE_CARDS` | 1~3초 |
        | **9** | 다음 단계와 학습 실패 점검표 | 읽기 전용 | 1초 |

        셀은 위에서부터 차례로 실행한다. 아래 셀은 2절에서 만든 변수만 참조한다.

        **실행 증거의 범위.** 저장소의 이 파일은 생성기(`scripts/gen3/build_notebook_11.py`)가 출력 없이 만든 것이다. 2026-11-19
        J1a에서 F5 이전 판의 복사본(`outputs/gen3/real_scale_20261119/nb_exec/nb11_*.ipynb`)을 실제 커널에서 실행해 계획표,
        GPU 처리량 측정, 실제 규모 B0 학습 시작(커널 종료 뒤에도 생존)까지 확인했다(`docs/research/proposal/20261119_real_scale_notes.md`).
        F6에서 바꾼 자원 점검 셀은 복사본 실행으로 다시 확인하지 않았다(합성 입력 시험만, `tests/gen3/test_f6_resource_checks.py`).
    """).strip("\n")

    out = []
    for c in _CELLS:
        if c["scope"] == "legacy":
            continue
        if c["id"] in role_overrides:
            src = role_overrides[c["id"]]
        else:
            src = _demote(c["source"]) if c["cell_type"] == "markdown" else c["source"]
        out.append({"cell_type": c["cell_type"], "id": c["id"], "source": src, "tags": list(c["tags"])})
        if c["id"] == "nb11-sec0":
            out.append({"cell_type": "markdown", "id": "nb11-sec0-rules", "source": sec0_rules_extra, "tags": []})
    return out


def legacy_cells() -> list:
    """옛 노트북 11의 셀 목록: ``[(종류, id, 소스, 태그), ...]``(scope가 both 또는 legacy인 셀, 소스는 그대로)."""
    return [(c["cell_type"], c["id"], c["source"], list(c["tags"])) for c in _CELLS if c["scope"] != "role"]
