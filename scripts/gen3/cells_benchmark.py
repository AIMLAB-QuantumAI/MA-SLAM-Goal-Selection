"""Generation 3 벤치마크 절의 셀 목록(역할 노트북 04_benchmark). 옛 노트북 13(``13_gen2_benchmark.ipynb``)의 셀이 원본이다.

이 모듈은 두 곳이 같은 셀을 쓴다.

* 조립기 ``scripts/assembly/build_role_notebooks.py``: :func:`cells`가 돌려주는 셀을 ``notebooks/04_benchmark.ipynb``의
  ``## Generation 3 (Gen.N.R): ...`` 절에 넣는다(조립기는 이 파일처럼 ``cells_<역할>.py``만 읽는다).
* 노트북 13 생성기 ``scripts/gen3/build_notebook_13.py``(얇은 래퍼): :func:`legacy_cells`가 돌려주는 셀로 옛 노트북을
  그대로 만든다(``--check``와 ``tests/gen3/test_notebook_13.py``가 계속 통과해야 한다).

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
    "title": "벤치마크",
    "origin": {"number": 13, "file": "13_gen2_benchmark.ipynb"},
    "inputs": [
        "학습 체크포인트와 학습 기록(`outputs/gen3/**/model/<실행>/`, `logs/<실행>/`)",
        "저장된 평가 결과(`outputs/gen3/**/results/units/*.jsonl`)",
        "`outputs/gen3/design_*/arms/` 및 지도 스위트 v2",
    ],
    "outputs": [
        "`outputs/gen3/catalog_16/`(`figures/*.png`, `summary.csv`)",
        "`outputs/gen3/benchmark_*/`(`plans/`, `results/units/`, `cache/`, `exports/`. 환경변수 `MA_SLAM_GEN3_OUT`으로 폴더를 돌릴 수 있다)",
    ],
    "prerequisites": [
        "`01_train`의 Generation 3 절(학습된 모델, 기준선만 평가하면 없어도 된다)",
        "`00_setup`의 Generation 3 절(arm 파일)",
    ],
    "duration": "스위치를 모두 끄고 저장된 결과를 읽으면 약 5~30초, 평가 시작 스위치를 켜면 독립 프로세스로 오래 걸린다",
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
md("nb13-title", scope="legacy", text="""
# 13. gen3 모델별 벤치마크: 같은 조건 평가, 짝 비교, 열화 사다리, 2x2 일반화, 목표 판정, TMC 근거 현황

이 노트북은 1단계 모듈형 실험 틀(계약 `docs/research/stage1_experiment_framework_plan_20261118.md` 4절, 5절, 7절)의
**벤치마크 노트북**이다. 학습된 모델(노트북 11의 선택 체크포인트)과 비학습 기준선(R0, R0b, R1, R2, R3, R1+AB)을 **같은
지도·같은 에피소드 시드·같은 지평·같은 팀·같은 링크 조건**에서 평가 하네스(`scripts/gen3/eval_suite.py`)로 평가하고, 결과
JSONL을 읽어 표와 그림을 만든다. 평가는 노트북 커널과 독립된 프로세스(`scripts/gen3/run_benchmark.py`)가 하고, 커널을 닫아도
계속된다.
""")

md("intro", """
### 이 절의 위치

이 절은 옛 노트북 13(`13_gen2_benchmark.ipynb`)의 Generation 3 벤치마크 절이다. 학습된 모델(`01_train`)과 비학습 기준선(R0, R0b, R1, R2, R3,
R1+AB)을 같은 조건에서 평가(독립 프로세스)하고, 저장된 결과를 읽어 모델별 표, 짝 비교, 열화 사다리, 2x2 일반화, 성능 목표 판정을 본다.
평가 결과는 프로젝트 루트 기준 `outputs/gen3/benchmark_*/results/units/`에 단위별로 저장되며, 이미 저장된 단위는 다시 계산하지 않는다.

옛 노트북 번호와 역할 노트북의 대응은 다음과 같다. 이 절의 본문이 말하는 "노트북 11"이나 "5절" 같은 표기는
이 표와 이 절 안의 소절 번호(`### N.`)로 읽는다. 소절 번호는 옛 노트북의 절 번호를 그대로 쓴다.

| 옛 노트북 | 역할 노트북 | 하는 일 |
| :--- | :--- | :--- |
| 10 | `00_setup` | 실험 설계: 변수 선택, 미리보기, arm 행렬 |
| 11 | `01_train` | 학습: arm별 독립 프로세스 시작, 감시, 중단·재개, 모델 카드 |
| 12 | `05_mockup` | 모델별 시뮬레이션: 같은 시드 재생, 애니메이션, 장면 진단 |
| 13 | `04_benchmark` | 모델별 벤치마크: 같은 조건 평가, 짝 비교, 열화 사다리, 목표 판정 |
""", scope="role")

md("nb13-sec0", """
## 0. 개요와 실행 안내

<div style="border:3px solid #444; padding:10px; margin:6px 0;">
<b>고지 1. 통신 링크는 문헌의 표준 모형(로그 거리 경로 손실, 다중 벽 감쇠, 로그 정규 그늘 페이딩, SNR 기반 속도 선택)으로 만든
"실제와 비슷하게 설계한 합성 링크"이며 측정으로 보정되지 않았다.</b> 모든 표의 값은 이 합성 링크 위의 값이고 실측
일반화를 뜻하지 않는다.<br><br>
<b>고지 2. 성능 주장은 사전등록과 동결 뒤에만 한다.</b> 동결 기록(사용자가 만든 FROZEN 기록)이 없으면 11절 판정표의 모든 줄에
"미동결: 참고용"이 붙는다. 검증 집합(`val_v2`)에서 여러 arm을 고르는 데 쓴 구간은 확증 구간이 아니다. 보류 시험
집합(`test_*`)은 동결 기록이 있을 때만 평가할 수 있고, 이 노트북은 동결 기록을 만들지 않는다.
</div>

<div style="border:3px solid #a33; padding:10px; margin:6px 0;">
<b>경고(검정력). 학습 시드 5개, 지도 100개의 구별력은 학습 시드 사이 변동에 크게 좌우된다.</b> 사전등록 전에 개발 자료(검증 집합)로
학습 시드 사이 변동을 추정하고 필요하면 학습 시드를 늘린다. 근거: 감사 X4b 5절의 <b>합성 조건부 추정</b>(정책을 실행하지 않고 지도
100개 x 학습 시드 5개의 상대 D95를 만든 계산, 지도효과 표준편차 0.10, 배치 변동·검열 없음)에서 학습 시드효과 표준편차가 0.05면 10%
단축을 98%, 0.15면 44%의 비율로 구별했다(95% 구간 상단이 1 미만). <b>이 수치는 실제 실험의 검정력 보장이 아니다.</b>
</div>

<div style="border:2px solid #444; padding:10px; margin:6px 0;">
<b>판정 차단 규칙(F3).</b> 다음 비교는 계산 결과를 보이더라도 11절 목표 판정에서 <b>판정 불가</b>로 막힌다. (1) 무결성 오류가 있는
(arm, 조건): "무결성 오류로 판정 불가(이유)". (2) 짝 안에서 지도 내용 해시, 창, 센서 반경, 이동량, 지평, 규칙, 규약·링크 조건이 다른
비교: 계산 자체를 막는다. (3) 지도 x 학습 시드 격자가 불완전한 비교(한쪽에만 있는 지도·시드, 빈 칸): 점추정만 보이고
"판정 불가: 짝 불완전(이유)". (4) 조건 기록(`conditions`)이 없는 옛 형식 결과: 탐색용 표에만 쓰고 "판정 불가: 조건 검증 불가".
</div>

<div style="border:2px solid #444; padding:10px; margin:6px 0;">
<b>실행 manifest(F2).</b> 학습 체크포인트에는 학습 때의 <code>run_manifest</code>(지도 스위트 내용 해시, 링크 조건 정의, 소스 파일 해시)가
저장된다. 평가 하네스는 체크포인트를 읽을 때 지금 값과 대조해 <b>지도·조건·소스가 학습 때와 다르면 평가를 거부한다(기본)</b>.
의도적으로 넘기려면 2절 <code>ALLOW_MANIFEST_MISMATCH=True</code>(실행기가 하네스에 <code>--allow-manifest-mismatch</code>를 넘김, 계획
이름이 달라짐)를 쓰고, 차이는 결과 행 <code>policy_meta.run_manifest_mismatch</code>에 남는다.
<b>평가 조건 해시(F4).</b> 모델 사이 평가 조건 일치는 결과 행의 <code>eval_condition_sha256</code>(지도 집합, 해석된 링크 조건, 지평·목표
탐색률·규칙·팀·배치·창·센서·이동량·보상 설정, 환경·링크·전송·지표 소스. 학습 링크 분포·학습 시드·모델 구조는 넣지 않음)으로
검사한다. 같은 규칙의 arm 사이에서 이 값이 다르면 5절 무결성 표가 <code>오류</code>로 그 조건의 비교를 막는다. 학습 정체성 값인
<code>run_manifest_sha256</code>은 모델마다 학습 분포가 다르면 다른 것이 정상이라 모델 사이 차이는 <code>정보</code>로만 보이고(같은 arm
안의 혼합만 경고), 짝 비율 표의 정보 열에 나온다.
</div>

### 운영 규칙(사용자 확정)

| 규칙 | 이 노트북에서 |
| :--- | :--- |
| 모든 실행 스위치 기본 `False` | `START_EVAL`, `WATCH_EVAL`, `RUN_STOP_EVAL`, `RERUN_COMPARE`, `SAVE_TABLES`, `SAVE_TABLES_OVERWRITE` |
| 저장된 결과가 있으면 읽어서 출력 | 끝난 평가 단위는 다시 돌리지 않는다(내용 해시가 같으면 다른 계획에서도 재사용). 짝 비교·열화 비는 결과 지문이 같으면 저장본을 읽는다 |
| 긴 작업은 독립 프로세스 | 4절 시작 셀만 평가 실행기를 띄운다. 상태 셀은 진행 파일과 표준 출력 끝 몇 줄만 읽는다 |
| 다른 프로젝트 GPU 학습 중이면 시작 거부 | 1절·4절 점검 표(GPU 프로세스, 커밋 여유, `cpu_gate`). 점검이 "확인하지 못함"이어도 시작하지 않는다(의도적으로 넘기려면 `FORCE_START_UNCHECKED=True`, 시작 기록에 남음) |
| 감시 셀은 메모리를 늘리지 않는다 | 기본은 한 번 읽기. 주기 감시는 최대 갱신 횟수·최대 시간 한도, 매 갱신 화면을 지우고 그림을 닫음, 상태를 쌓지 않음 |
| 중간 상태를 파일에 저장 | 단위마다 결과 파일과 진행 파일(`plans/<계획>.progress.json`)을 쓴다. 중단 뒤 다시 시작하면 남은 단위만 돈다 |
| 보류 집합은 동결 기록이 있을 때만 | 3절 잠금 상태 표, 4절 시작 거부(이유 표시). 실행기도 하네스의 FROZEN 규칙으로 다시 확인한다 |

### 진행 순서

| 절 | 내용 | 실행 스위치 | 시간 대략 |
| :--- | :--- | :--- | :--- |
| **1** | 실행 환경(커널, 패키지, GPU·커밋·CPU 점검 표) | 읽기 전용 | 5~15초 |
| **2** | **벤치마크 변수(핵심 셀)**: 모델, 지도 집합, 팀, 조건, 지평, 시드, 기준 모델, 부트스트랩, 출력 폴더 | 스위치 정의 | 1~10초(체크포인트 해시) |
| **3** | 평가 계획표: 에피소드 수, 이미 있는 결과, 예상 시간, 보류 잠금, 공정성 요약 | 읽기 전용 | 1~5초 |
| **4** | 평가 시작(독립 프로세스)과 진행 상태 | `START_EVAL`, `WATCH_EVAL`, `RUN_STOP_EVAL` | 시작 수 초, 평가 자체는 수 분~수 시간 |
| **5** | 결과 적재와 무결성 검사 | 읽기 전용 | 행 수에 비례(수만 행이면 수십 초) |
| **6** | 모델별 벤치마크 표(정보 등급 병기) | 읽기 전용 | 수 초 |
| **7** | 짝 비교: 비·차이·층화 부트스트랩 구간·개선 확률, forest plot, 지도별 산점도 | `RERUN_COMPARE` | 처음은 비교 수 x 수 초, 다음부터 저장본 |
| **8** | 열화 사다리와 규약 변형 | `RERUN_COMPARE` | 7절과 비슷 |
| **9** | 일반화 2x2 | 읽기 전용 | 1초 |
| **10** | 용량표와 비용 | 읽기 전용 | 1초 |
| **11** | 성능 목표 판정표(동결 전에는 "미동결: 참고용") | 읽기 전용 | 1초 |
| **12** | TMC 근거 현황(자동 판정 없음)과 금지 표현 검사 | 읽기 전용 | 1초 |
| **13** | 내보내기(CSV, 마크다운, PDF) | `SAVE_TABLES` | 수 초 |
| **14** | 다음 단계 | 읽기 전용 | 1초 |

셀은 위에서부터 차례로 실행한다. 아래 셀은 2절에서 만든 변수만 참조한다.

**실행 증거의 범위.** 저장소의 이 파일은 생성기(`scripts/gen3/build_notebook_13.py`)가 출력 없이 만든 것이다. 2026-11-19
J1a에서 F5 이전 판의 복사본(`outputs/gen3/real_scale_20261119/nb_exec/nb13_*.ipynb`)을 실제 커널에서 실행해 결과 없음 경로,
기준선 G0 평가 시작(커널 종료 뒤 생존), 멈춤 요청을 확인했다(`docs/research/proposal/20261119_real_scale_notes.md`).
F5의 적재 분기(`nb13-load`)와 F6의 자원 점검 변경은 복사본 실행으로 다시 확인하지 않았다(합성 입력 시험만).
""")

# ============================================================================================ 1. 실행 환경
md("nb13-sec1", scope="legacy", text="""
## 1. 실행 환경

커널은 **`MA-SLAM 2D (env_2dsimul)`**을 고른다. 아래 셀은 프로젝트 루트를 자동으로 찾고(경로를 코드에 적지 않는다),
패키지·스레드 표와 시작 전 점검 표(지금 상태)를 보여 준다. 평가는 CPU로 돌지만, 다른 프로젝트의 GPU 학습이 돌고 있으면
4절 시작이 거부된다(사용자 운영 규칙).
""")

code("nb13-env", scope="legacy", text="""
# 이 셀이 하는 일: 루트를 찾아 sys.path에 넣고, 커널·패키지·스레드와 GPU·커밋 여유·다른 프로젝트 CPU 계산을 표로 보인다.
# 바꿔도 되는 값: 없음(루트를 못 찾으면 MA_SLAM_GEN3_PROJECT_ROOT 환경변수로 지정한다).
# 실행 시간 대략: 5~15초(nvidia-smi 질의, cpu_gate 표본 2초).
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

from sim2d_gen3.nbtools import benchmark as nbb
from sim2d_gen3.nbtools import claims as nbcl
from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import design as nbd
from sim2d_gen3.nbtools import simulate as nbs
from sim2d_gen3.nbtools import train as nbt

ROOT = nbc.find_project_root(ROOT)
nbc.setup_paths(ROOT)
FONT = nbc.setup_korean_font(10)
ENV_REPORT = nbc.environment_report(ROOT, packages=nbc.DEFAULT_PACKAGES + ("psutil",))
display(Markdown(nbc.table(nbc.environment_rows(ENV_REPORT))))
display(Markdown(nbc.table(ENV_REPORT["packages"])))
_pf_now = nbt.preflight(ROOT, n_to_start=0, running=0, max_parallel=1, purpose="eval")   # 상태 보기용(시작에는 쓸 수 없다)
display(Markdown("**지금 상태(시작 수 0으로 계산)**"))
display(Markdown(nbc.table(_pf_now.rows)))
_gpu_rows = [r for r in _pf_now.gpu_apps if r["소속"] != nbt.NOT_TRAINING]
display(Markdown(nbc.table(_gpu_rows) if _gpu_rows else "(학습 후보 GPU 프로세스 없음, 그래픽·일반 앱은 표에서 뺐다)"))
print("한글 글꼴:", FONT or "없음(그림의 한글이 네모로 보일 수 있음)")
""")

md("nb13-sec1-gen3", """
### 1. 실행 환경(Generation 3 도구)

앞의 공통 `## 1. 실행 환경` 셀이 프로젝트 루트(`ROOT`)를 찾았다. 아래 셀은 그 `ROOT`로 Generation 3 노트북 도구(`sim2d_gen3.nbtools`)를 불러오고
패키지·스레드 표와 시작 전 점검 표(지금 상태, 시작 수 0으로 계산)를 보인다. 이 절의 나머지 셀은 여기서 불러온 도구와 `ROOT`를 쓴다.
""", scope="role")

code("nb13-env-gen3", """
# 이 셀이 하는 일: Generation 3 노트북 도구를 불러오고, 커널·패키지·스레드와 GPU·커밋 여유·다른 프로젝트 CPU 계산을 표로 보인다.
# 바꿔도 되는 값: 없음(프로젝트 루트 ROOT는 앞의 공통 실행 환경 셀이 정한다).
# 실행 시간 대략: 5~15초(nvidia-smi 질의, cpu_gate 표본 2초).
from IPython.display import HTML, Markdown, clear_output, display
import matplotlib.pyplot as plt

from sim2d_gen3.nbtools import benchmark as nbb
from sim2d_gen3.nbtools import claims as nbcl
from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import design as nbd
from sim2d_gen3.nbtools import simulate as nbs
from sim2d_gen3.nbtools import train as nbt

ROOT = nbc.find_project_root(ROOT)
nbc.setup_paths(ROOT)
FONT = nbc.setup_korean_font(10)
ENV_REPORT = nbc.environment_report(ROOT, packages=nbc.DEFAULT_PACKAGES + ("psutil",))
display(Markdown(nbc.table(nbc.environment_rows(ENV_REPORT))))
display(Markdown(nbc.table(ENV_REPORT["packages"])))
_pf_now = nbt.preflight(ROOT, n_to_start=0, running=0, max_parallel=1, purpose="eval")   # 상태 보기용(시작에는 쓸 수 없다)
display(Markdown("**지금 상태(시작 수 0으로 계산)**"))
display(Markdown(nbc.table(_pf_now.rows)))
_gpu_rows = [r for r in _pf_now.gpu_apps if r["소속"] != nbt.NOT_TRAINING]
display(Markdown(nbc.table(_gpu_rows) if _gpu_rows else "(학습 후보 GPU 프로세스 없음, 그래픽·일반 앱은 표에서 뺐다)"))
print("한글 글꼴:", FONT or "없음(그림의 한글이 네모로 보일 수 있음)")
""", scope="role")

md("nb13-sec1-read", """
**결과를 읽는 법.** '판정'이 `정상`이면 다음 절로 간다. GPU 점유가 `막힘`이면 다른 프로젝트의 파이썬 GPU 프로세스가 있다는
뜻이며 4절 시작이 거부된다. 평가 자체는 CPU로 돌지만(하네스가 정책을 CPU에서 부른다) 다른 프로젝트 학습과 자원을 다투지
않게 같은 규칙을 쓴다. 이 컴퓨터는 소속을 읽을 수 없는 GPU 프로세스(`[Insufficient Permissions]`)를 항상 하나 보여 주므로,
소속 불명 프로세스가 있고 이 프로젝트 학습 몫을 뺀 GPU 사용량이 `GPU_FOREIGN_MB_LIMIT`(기본 4,096 MiB)를 넘을 때만
'확인하지 못함'(소속 미확인 점유)으로 시작을 거부한다. 커밋 여유가 작으면 평가 실행기 하나도 메모리 부족으로 죽을 수 있다.
""")

# ============================================================================================ 2. 벤치마크 변수
md("nb13-sec2", """
## 2. 벤치마크 변수 (이 노트북의 핵심 셀)

| 변수 | 무엇 | 바꿀 때 주의 |
| :--- | :--- | :--- |
| `BASELINES` | 비학습 기준선 이름(R0, R0b, R0b-norm, R1, R2, R3, R1+AB) | 모두 같은 하네스·조건(F9) |
| `TRAINED` | `"scan"`(학습기 출력의 모든 실행, 선택 체크포인트), `["run:<실행 이름>", "ckpt:<경로>"]`, 또는 `[]` | 실행 이름은 노트북 11의 '실행 이름' |
| `TRAIN_OUT_ROOT` | 학습기 출력 뿌리(결과 폴더 `outputs/gen3` 아래 상대 이름, 기본 `learn`, 이미 있는 실제 규모 학습은 `real_scale_20261119/learn_pilot`. `None`이면 옛 규칙) | 노트북 11과 같은 값 |
| `EVAL_SET` | `val_v2`(기본, 선택용). `test_id`, `test_family`, `test_external`, `test_arena`(Arena 산업 OOD 보조, 주 시험 아님)는 `UNLOCK_RECORD`(동결 기록)가 있을 때만 | 노트북은 동결 기록을 만들지 않는다 |
| `UNLOCK_RECORD` | 보류 집합용 FROZEN 기록 경로(기본 `None`). 목표 판정표(11절)의 동결 여부도 이 값으로 정한다 | 동결 기록을 쓰려면 runbook 단계 4의 기록 경로를 **이 변수에 직접** 넣는다. spec의 `course.unlock_record`만 바꾸면 이 노트북은 여전히 잠겨 있다(감사 X5-04) |
| `ANALYSIS_SPLIT` | 결과에 평가 집합이 여럿 섞였을 때(`LOAD_SCOPE="all"`, `EXTRA_RESULT_FILES`) 6~12절에서 분석할 한 집합. `None`(기본)이면 `EVAL_SET`을 분석한다. 단 읽은 결과의 집합이 하나뿐이고 그것이 `EVAL_SET`이 아니면(예: 다른 집합 결과만 읽음) 그 유일한 집합을 분석한다(5절에 '분석 집합'으로 표시) | 5절 무결성 표는 모든 집합을 집합별로 검사한다(X5-03). 집합을 섞은 한 추정량은 만들지 않는다 |
| `SUITE_DIR`, `MAX_MAPS`, `MAP_PROFILE` | 지도 스위트 위치(`None`이면 기본), 앞에서부터 쓸 지도 수(`None`이면 전부), 지도 프로필 | 지도는 id 정렬 순서 |
| `N_ROBOTS`, `SPAWN_MODE` | 팀 크기, 배치(`random`/`clustered`) | 모든 모델 같은 값(F3) |
| `TARGET_SPEC` | 목표(P-min, P-robust)와 2x2 배정, 기본 조건 목록을 읽을 spec(프리셋 이름 또는 spec JSON 경로) | 사전등록과 같은 spec |
| `CONDITIONS`, `CUSTOM_CONDITIONS` | 평가 링크 조건 이름(`None`이면 spec의 `link.eval_conditions`), 새 조건 | 이름은 `experiment/levels.py`의 사다리 |
| `NOMINAL`, `LADDER` | 열화 비의 분모 조건, 8절 곡선의 조건 순서 | |
| `HORIZON`, `SEEDS_PER_MAP`, `EVAL_SEED_BASE` | 지평(결정), 지도당 에피소드 시드 수와 시작 번호 | 바꾸면 새 평가 단위 |
| `REFERENCE` | 짝 비교의 분모(기본 R1) | G0 판정 뒤 사용자가 가장 강한 기준선으로 바꾼다 |
| `BOOTSTRAP` | 반복 수, 난수 시드, 유의 수준 | spec의 `eval.bootstrap`(10,000회)은 확증용, 탐색에는 2,000회 |
| `LOAD_SCOPE`, `EXTRA_RESULT_FILES` | `"plan"`(이 계획의 단위만) 또는 `"all"`(결과 폴더 전부), 추가로 읽을 JSONL | |
| `EXPECTED_COMMIT_GB`, `COMMIT_RESERVE_GB` | 평가 실행기 한 프로세스의 예상 커밋(기본 4.0 GB, 추정: 실측 전)과 시작 뒤에도 남아야 할 예비분(기본 3.0 GB). 필요 = 예상 + 예비 | 노트북 11과 같은 공용 점검(`nbtools.train.preflight`, 용도 eval). 실측값은 기계와 설정에 따라 다르므로 바꿀 수 있다 |
| `GPU_BUSY_MIB`, `GPU_FOREIGN_MB_LIMIT`, `CHECK_CPU_GATE`, `MAX_UNITS` | GPU 목록이 비었을 때 사용량 한도, 소속 불명 프로세스가 있을 때 이 프로젝트 학습 몫을 뺀 사용량 한도(4,096 MiB), `cpu_gate` 사용, 한 번에 돌릴 최대 단위 수(`None`이면 전부) | |
| `FORCE_START_UNCHECKED` | 점검 중 "확인하지 못함"(GPU 질의 실패, 소속 미확인 GPU 점유, 커밋 확인 불가, `cpu_gate` 불러오기 실패)이 있어도 시작할지(기본 `False`) | `True`는 위험을 알고 의도적으로 넘길 때만. 시작 기록에 `forced_unchecked`로 남는다 |
| `ALLOW_MANIFEST_MISMATCH` | 학습 체크포인트의 실행 manifest(지도 내용·조건·소스)가 지금과 다르거나, 없거나, 필수 항목이 빠져도 평가할지(기본 `False`: 거부, F5) | `True`면 하네스에 `--allow-manifest-mismatch`. 결과 행의 `manifest_status`(`missing`/`partial`/`mismatch_allowed`)가 5절에서 검증 불가로 표시된다 |
| `OUT_SUBDIR`, `WATCH`, `PHRASE_CHECK_FILE` | 출력 폴더, 감시 한도, 금지 표현 검사 대상 파일 | 상대 이름만 |
| 스위치 | `START_EVAL`, `WATCH_EVAL`, `RUN_STOP_EVAL`, `RERUN_COMPARE`, `SAVE_TABLES`, `SAVE_TABLES_OVERWRITE` | 기본 `False` |
""")

code("nb13-vars", """
# 이 셀이 하는 일: 벤치마크 변수를 정하고 모델 목록(MODELS), 조건(CONDS), 목표 spec(SPEC0), 출력 폴더(OUT_DIR)를 만든다.
# 바꿔도 되는 값: 이 셀의 모든 대문자 변수. 바꾼 뒤에는 이 셀부터 아래로 다시 실행한다.
# 실행 시간 대략: 1~10초(학습된 체크포인트가 많으면 해시 계산이 몇 초 걸린다).

# --- 평가할 모델 -----------------------------------------------------------------------------------
BASELINES = ["R0", "R0b", "R1", "R2", "R3", "R1+AB"]
TRAINED = "scan"                  # "scan" | ["run:<실행 이름>", "ckpt:<경로>"] | []
TRAIN_OUT_ROOT = "learn"         # 결과 폴더(outputs/gen3) 아래 상대 이름(노트북 11과 같다). None이면 옛 규칙(MA_SLAM_GEN3_OUT_ROOT 또는 프로젝트 루트)

# --- 지도·팀 ---------------------------------------------------------------------------------------
EVAL_SET = "val_v2"               # val_v2 | train_v2 | test_id | test_family | test_external | test_arena(동결 기록 필요)
UNLOCK_RECORD = None              # 사용자가 만든 FROZEN 기록 경로. runbook 단계 4의 같은 경로를 여기에 직접 넣는다
                                  # (spec의 course.unlock_record만 바꾸면 잠긴 채다, X5-04). 노트북은 만들지 않는다
SUITE_DIR = None                  # None이면 기본 스위트(MA_SLAM_SUITE_V2_ROOT 또는 assets/map)
MAX_MAPS = None                   # None이면 전부(val_v2 30장)
MAP_PROFILE = 16
N_ROBOTS = 16
SPAWN_MODE = "random"

# --- 링크 조건과 목표 ---------------------------------------------------------------------------------
TARGET_SPEC = "b0_nominal"        # 목표·2x2 배정·기본 조건을 읽을 spec(프리셋 이름 또는 spec JSON 경로)
CONDITIONS = None                 # None이면 TARGET_SPEC의 link.eval_conditions(사다리 11개)
CUSTOM_CONDITIONS = {}            # 예: {"office24_compact": {"profile": "wifi24_office", "protocol": "e2e_message_arq", "encoding": "compact"}}
NOMINAL = "nominal"
LADDER = ["nominal", "office24", "cluttered", "subghz", "legacy_rate100", "legacy_loss30"]

# --- 평가 길이 --------------------------------------------------------------------------------------
HORIZON = 1200                    # 결정 수(이 안에 95%에 못 가면 검열)
SEEDS_PER_MAP = 1
EVAL_SEED_BASE = 0

# --- 비교 ------------------------------------------------------------------------------------------
REFERENCE = "R1"                  # 짝 비교의 분모. G0 판정 뒤 사용자가 가장 강한 기준선으로 바꾼다
BOOTSTRAP = {"n_boot": 2000, "seed": 0, "alpha": 0.05}

# --- 결과 읽기 --------------------------------------------------------------------------------------
LOAD_SCOPE = "plan"               # plan: 이 계획의 단위만 | all: 결과 폴더의 모든 단위
EXTRA_RESULT_FILES = []           # 다른 곳에서 만든 하네스 결과 JSONL(같은 형식)
ANALYSIS_SPLIT = None             # None이면 EVAL_SET(읽은 집합이 하나뿐이고 EVAL_SET이 아니면 그 집합). 여러 평가 집합을
                                  # 읽었을 때 6~12절에서 분석할 한 집합(X5-03)

# --- 실행 자원 ------------------------------------------------------------------------------------
EXPECTED_COMMIT_GB = 4.0          # 평가 실행기 한 프로세스의 예상 커밋(GB). 추정(실측 전). 기계와 설정에 따라 바꿀 수 있다
COMMIT_RESERVE_GB = 3.0           # 시작 뒤에도 남아야 할 커밋 예비분(GB). 필요 = 예상 + 예비
GPU_BUSY_MIB = 2000
GPU_FOREIGN_MB_LIMIT = 4096       # 소속 불명 GPU 프로세스가 있을 때 '이 프로젝트 학습 몫'을 뺀 사용량이 이 값을 넘으면 막는다
CHECK_CPU_GATE = True
FORCE_START_UNCHECKED = False     # True면 '확인하지 못함' 점검을 넘기고 시작한다(시작 기록에 남음). 기본 False
ALLOW_MANIFEST_MISMATCH = False   # True면 학습 manifest(지도·조건·소스)가 달라도 체크포인트를 평가한다. 기본 False(거부)
MAX_UNITS = None                  # 한 번에 돌릴 최대 단위 수(None이면 남은 단위 전부)

# --- 출력과 기타 -------------------------------------------------------------------------------------
OUT_SUBDIR = "benchmark_13"
WATCH = {"refresh_s": 60, "max_refresh": 30, "max_minutes": 30, "tail_lines": 6}
PHRASE_CHECK_FILE = None          # 12절 금지 표현 검사 대상(원고 .tex/.md 경로). None이면 예시 문장만 검사

# --- 실행 스위치(기본 False) ---------------------------------------------------------------------
START_EVAL = False                # 4절: 남은 평가 단위를 독립 프로세스로 시작
WATCH_EVAL = False                # 4절: 주기 감시(한도까지). False면 한 번만 읽는다
RUN_STOP_EVAL = False             # 4절: 실행기에 멈춤 요청(지금 단위를 끝낸 뒤 멈춘다)
RERUN_COMPARE = False             # 7·8절: 저장된 짝 비교·열화 비를 무시하고 다시 계산
SAVE_TABLES = False               # 13절: 표(CSV, 마크다운)와 그림(PDF)을 저장
SAVE_TABLES_OVERWRITE = False     # 13절: 같은 이름 파일을 덮어쓴다

SPEC0 = nbb.load_target_spec(TARGET_SPEC)
LEARN_ROOT = (nbc.output_root(ROOT) / TRAIN_OUT_ROOT).resolve() if TRAIN_OUT_ROOT else nbt.learn_out_root(ROOT)
MODELS_BASE = nbb.baseline_models(BASELINES)
MODELS_TRAINED, SCAN = nbb.trained_models(TRAINED, LEARN_ROOT)
MODELS = MODELS_BASE + MODELS_TRAINED
CONDS = nbb.resolve_conditions(list(CONDITIONS) if CONDITIONS is not None else list(SPEC0.link.eval_conditions),
                               CUSTOM_CONDITIONS)
SEEDS = list(range(int(EVAL_SEED_BASE), int(EVAL_SEED_BASE) + int(SEEDS_PER_MAP)))
OUT_DIR = nbc.output_dir(OUT_SUBDIR, root=ROOT)        # 경로만 정한다(시작·저장할 때 만든다)
DIRS = nbb.bench_dirs(OUT_DIR)
if REFERENCE not in [m.label for m in MODELS] and REFERENCE not in nbb.BASELINE_MODELS:
    print(f"주의: 기준 모델 {REFERENCE!r}이 평가 목록에 없다. 결과에 이 arm이 없으면 7절 비교가 비어 있다.")
display(Markdown(nbc.table(nbb.model_rows(MODELS))))
display(Markdown(nbc.table(nbb.condition_rows(CONDS))))
print("학습기 출력 뿌리:", LEARN_ROOT, "| 스캔한 학습 실행:", len(SCAN))
print("노트북 출력 폴더(아직 만들지 않음):", OUT_DIR)
display(Markdown(nbc.table(nbc.switch_report(globals()))))
""")

md("nb13-sec2-read", """
**결과를 읽는 법.** 첫 표는 평가할 모델이다. 학습된 정책의 '정보 등급'과 '디코더'는 체크포인트 옆 `spec.json`에서 읽은 값이며,
없으면 '알 수 없음'이다. 둘째 표는 평가 조건이다. '평가 가능'이 `아니오(I2)`인 조건은 Gen3Env에 정보 구조 I2가 없어 계획에서
제외된다(3물결). 학습된 실행이 0개면 노트북 11에서 학습이 끝났는지, `TRAIN_OUT_ROOT`가 노트북 11과 같은지 본다.
""")

# ============================================================================================ 3. 평가 계획표
md("nb13-sec3", """
## 3. 평가 계획표

조건 x 모델 x 에피소드 시드가 하나의 **평가 단위**이고, 한 단위는 지도 전부를 돈다. 단위 이름은 내용(모델 정체, 조건, 시드,
지도 목록, 팀, 지평, 배치)의 해시라서 같은 단위는 다른 계획에서도 다시 돌리지 않는다. 예상 시간은 **이미 끝난 단위의 실제
시간**이 있을 때만 계산하고, 없으면 `미정`이다(임의 값을 만들지 않는다). 보류 집합은 잠금 상태를 먼저 보인다.
""")

code("nb13-plan", """
# 이 셀이 하는 일: 보류 잠금을 확인하고 평가 계획(PLAN)을 만들어 총량·모델 x 조건별 진행·예상 시간·공정성 요약을 보인다.
# 바꿔도 되는 값: 2절의 모델·지도·팀·조건·지평·시드 변수.
# 실행 시간 대략: 1~5초(지도 목록 읽기).
FROZEN = nbb.frozen_status(ROOT, UNLOCK_RECORD, EVAL_SET)
LOCK = nbb.lock_check(ROOT, EVAL_SET, UNLOCK_RECORD)
display(Markdown(nbc.table([{"항목": "평가 집합 잠금", "값": LOCK["message"]},
                            {"항목": "동결 기록", "값": FROZEN["message"]}])))
PLAN = None
if LOCK["open"]:
    _maps = nbs.suite_ids(ROOT, EVAL_SET, SUITE_DIR, MAP_PROFILE)
    _maps = _maps[:int(MAX_MAPS)] if MAX_MAPS else _maps
    PLAN = nbb.make_plan(models=MODELS, conditions=CONDS, split=EVAL_SET, maps=_maps, seeds=SEEDS,
                         n_robots=N_ROBOTS, horizon=HORIZON, spawn_mode=SPAWN_MODE, map_profile=MAP_PROFILE,
                         suite_dir=SUITE_DIR, unlock_record=UNLOCK_RECORD, custom_conditions=CUSTOM_CONDITIONS,
                         reference=REFERENCE, allow_manifest_mismatch=ALLOW_MANIFEST_MISMATCH)
    EP_SECONDS = nbb.episode_seconds_from_meta(PLAN, DIRS["units"])
    display(Markdown(nbc.table([{"항목": k, "값": v} for k, v in nbb.plan_totals(PLAN, DIRS["units"], EP_SECONDS).items()])))
    display(Markdown(nbc.table(nbb.plan_status_rows(PLAN, DIRS["units"], EP_SECONDS, models=MODELS), max_rows=60)))
    FAIR_ROWS = nbb.plan_fairness_rows(PLAN, MODELS, lock=LOCK, grid_link=SPEC0.to_dict())   # spec 전체: 모듈 옵션 반영
    display(HTML(nbd.html_table(FAIR_ROWS, "등급")))
else:
    EP_SECONDS = {}
    print("계획을 만들지 않았다:", LOCK["message"])
""")

md("nb13-sec3-read", """
**결과를 읽는 법.** '에피소드 총수'는 (조건 x 모델 x 시드) 단위 수에 지도 수를 곱한 값이고, '최대 결정 수'는 그 에피소드가 모두
지평까지 갈 때의 상한이다. '남은 예상 시간'이 `미정`이면 아직 그 모델의 단위가 하나도 끝나지 않은 것이다(4절에서 `MAX_UNITS=1`로
한 단위만 돌려 처리량을 잰 뒤 다시 보면 계산된다). 학습 모델 행의 '예산 종류'(`ppo`, `bc_plus_ppo`, `bc_only`), '예산 계산'
(`train.budget_accounting`), '실제 총 환경 결정'은 `experiment.budget.effective_decisions(spec)`의 값(BC 포함, 업데이트 올림 이후)이며
노트북이 따로 계산하지 않는다. `bc_only` 모델은 PPO 모델과 예산이 같은 비교가 아니다. 공정성 표의 F3은 모든 모델이 같은 격자를 쓰는지, F4는 디코더 종류, F5는
정보 등급, F8은 열화 일치 기준선, F9는 기준선이 같은 하네스인지, F10은 보류 잠금이다. `오류`가 있으면 시작 전에 고친다.
'2x2' 경고는 학습 모델의 학습 프로필·규약이 9절 분류 배정과 달라 그 모델의 칸 해석에 주의가 필요하다는 뜻이다.
""")

# ============================================================================================ 4. 평가 시작
md("nb13-sec4", """
## 4. 평가 시작(독립 프로세스)과 진행 상태

시작 셀은 계획을 `plans/<계획>.json`에 쓰고 `python scripts/gen3/run_benchmark.py --plan <계획>`을 독립 프로세스로 띄운다. 실행기는
남은 단위를 차례로 돌리고, 단위마다 결과 파일(`results/units/<단위>.jsonl`)과 진행 파일을 쓴다. 한 번에 실행기 하나만 돈다
(`results/run.lock`). 시작 셀은 시작 잠금(`results/start.lock`)을 잡은 뒤 실행기 잠금과 최근 시작 기록의 살아 있는 pid를 다시 읽어,
셀을 다시 실행해도 같은 평가를 두 번 띄우지 않는다(`건너뜀: 이미 실행 중`). 시작 전 점검은 노트북 11과 같은 공용 함수
(`nbtools.train.preflight`, 용도 eval)이며 "확인하지 못함"이 있으면 시작하지 않는다. 시작 함수(`start_eval`)는 셀과 별도로 점검
결과가 통과했는지, 용도가 평가인지, 15분 안의 것인지 다시 확인한다(오래되면 점검 셀을 다시 실행한다). **멈춤**은 프로세스를 죽이지 않고 `results/STOP` 파일을 남겨 지금 단위가 끝난 뒤 멈추게 한다(결과 손실
없음). 다시 시작하면 남은 단위만 돈다.
""")

code("nb13-start-check", """
# 이 셀이 하는 일: 시작 전 점검(GPU·커밋·cpu_gate), 실행 중인 실행기, 보류 잠금, 남은 단위를 보이고 시작을 막는 이유를 모은다.
# 바꿔도 되는 값: 2절의 EXPECTED_COMMIT_GB, COMMIT_RESERVE_GB, GPU_BUSY_MIB, GPU_FOREIGN_MB_LIMIT, CHECK_CPU_GATE, MAX_UNITS.
# 실행 시간 대략: 5~15초(nvidia-smi, cpu_gate 표본).
OWNER = nbb.lock_owner(OUT_DIR)
PREFLIGHT = nbt.preflight(ROOT, n_to_start=1, running=1 if OWNER["alive"] else 0, max_parallel=1,
                          expected_commit_gb=EXPECTED_COMMIT_GB, reserve_gb=COMMIT_RESERVE_GB, gpu_busy_mib=GPU_BUSY_MIB,
                          gpu_foreign_mb_limit=GPU_FOREIGN_MB_LIMIT,
                          own_pids=[OWNER["pid"]] if OWNER["alive"] else [], check_cpu_gate=CHECK_CPU_GATE,
                          device="cpu", force_unchecked=FORCE_START_UNCHECKED,
                          purpose="eval")    # 평가는 CPU(노트북 11·12와 같은 공용 점검)
display(Markdown(nbc.table(PREFLIGHT.rows)))
BLOCKERS = list(PREFLIGHT.reasons)
if PLAN is None:
    BLOCKERS.append("계획이 없다(3절): " + LOCK["message"])
else:
    _pending = [u for u in PLAN["units"] if u["supported"] and nbb.unit_state(DIRS["units"], u["unit_id"]) != "완료"]
    print(f"남은 단위 {len(_pending)}개 / 평가 가능 {sum(u['supported'] for u in PLAN['units'])}개"
          + (f"(이번 시작은 최대 {MAX_UNITS}개)" if MAX_UNITS else ""))
    if not _pending:
        BLOCKERS.append("남은 단위가 없다(모두 완료). 5절부터 결과를 본다")
if OWNER["alive"]:
    BLOCKERS.append(f"평가 실행기가 이미 돌고 있다(pid {OWNER['pid']}, 계획 {OWNER.get('plan_id')})")
if BLOCKERS:
    display(Markdown("**시작이 막히는 이유**" + "".join(f"<br>- {b}" for b in BLOCKERS)))
else:
    print("시작 가능. START_EVAL=True로 바꾸고 2절, 3절, 4절 순서로 실행한다.")
""")

code("nb13-start", """
# 이 셀이 하는 일: START_EVAL=True일 때만 평가 실행기를 독립 프로세스로 시작하고 pid·로그 경로를 보인다.
# 바꿔도 되는 값: 2절의 START_EVAL, MAX_UNITS. (이 셀은 점검 도구에서 실행하지 않는다: 실제 평가를 시작하는 셀)
# 실행 시간 대략: 수 초(프로세스만 띄운다. 평가는 노트북과 무관하게 계속된다).
if START_EVAL:
    if PLAN is None:
        print("시작하지 않았다:", LOCK["message"])
    else:
        STARTED = nbb.start_eval(PLAN, enabled=True, root=ROOT, out_dir=OUT_DIR, preflight_report=PREFLIGHT,
                                 max_units=MAX_UNITS)
        display(Markdown(nbc.table([STARTED])))
        print("아래 상태 셀로 진행을 본다. 커널을 닫아도 평가는 계속된다.")
else:
    print("START_EVAL=False: 아무것도 시작하지 않았다.")
""", tag=SKIP)

code("nb13-status", """
# 이 셀이 하는 일: 진행 파일과 표준 출력 끝 몇 줄을 한 번 읽어 상태 표를 보인다(파일을 바꾸지 않는다).
# 바꿔도 되는 값: 2절의 WATCH["tail_lines"].
# 실행 시간 대략: 1초 미만.
if PLAN is None:
    print("계획이 없다(3절).")
else:
    STATUS = nbb.eval_status(PLAN, OUT_DIR, tail=WATCH["tail_lines"])
    display(Markdown(nbc.table(nbb.status_rows(STATUS))))
    if STATUS["tail"]:
        print("--- 표준 출력 끝", len(STATUS["tail"]), "줄")
        print(os.linesep.join(STATUS["tail"]))
""")

code("nb13-watch", """
# 이 셀이 하는 일: WATCH_EVAL=True일 때만 주기 감시. 갱신마다 화면을 지우고 상태 표를 다시 그린다(상태를 쌓지 않는다).
# 바꿔도 되는 값: 2절의 WATCH(refresh_s, max_refresh, max_minutes), WATCH_EVAL.
# 실행 시간 대략: 꺼져 있으면 0초, 켜면 최대 WATCH['max_minutes']분(실행기가 끝나면 먼저 멈춘다).
def _show(st):
    clear_output(wait=True)
    display(Markdown(nbc.table(nbb.status_rows(st))))
    if st["tail"]:
        print(os.linesep.join(st["tail"]))

if WATCH_EVAL and PLAN is not None:
    _n = nbb.watch_loop(lambda: nbb.eval_status(PLAN, OUT_DIR, tail=WATCH["tail_lines"]), _show,
                        refresh_s=WATCH["refresh_s"], max_refresh=WATCH["max_refresh"],
                        max_seconds=WATCH["max_minutes"] * 60, done=lambda st: not st["alive"])
    print(f"감시 끝: {_n}번 갱신(한도 {WATCH['max_refresh']}번, {WATCH['max_minutes']}분). 이어 보려면 다시 실행한다.")
else:
    print("WATCH_EVAL=False: 주기 감시를 하지 않았다(위 셀이 한 번 읽은 결과를 본다).")
""")

code("nb13-stop", """
# 이 셀이 하는 일: RUN_STOP_EVAL=True일 때만 실행기에 멈춤을 요청한다(results/STOP 파일, 지금 단위가 끝난 뒤 멈춘다).
# 바꿔도 되는 값: 2절의 RUN_STOP_EVAL. (이 셀은 점검 도구에서 실행하지 않는다: 실행 중인 평가를 멈추는 셀)
# 실행 시간 대략: 1초 미만(실제 멈춤은 지금 단위가 끝날 때).
if RUN_STOP_EVAL:
    display(Markdown(nbc.table([nbb.request_stop(OUT_DIR)])))
    print("다시 시작하면 STOP 파일은 지워지고 남은 단위만 돈다.")
else:
    print("RUN_STOP_EVAL=False: 아무것도 하지 않았다.")
""", tag=SKIP)

md("nb13-sec4-read", """
**결과를 읽는 법.** 상태가 `RUNNING`이고 '최근 갱신'이 계속 바뀌면 정상이다. `COMPLETED`는 남은 단위를 모두 끝낸 것,
`COMPLETED_WITH_FAILURES`는 일부 단위가 실패한 것이다(실패 단위는 `results/units/<단위>.failed.json`에 오류 끝부분이 있고, 다시
시작하면 다시 시도한다). `STOPPED`는 멈춤 요청으로 멈춘 것, `중단(비정상 종료)`는 프로세스가 기록 없이 끝난 것(컴퓨터 재시작,
메모리 부족)이다. 어느 경우든 다시 시작하면 끝난 단위는 건너뛴다. 실행기가 보류 집합 잠금으로 거부하면 표준 출력에
`BLOCKED`가 찍힌다.
""")

# ============================================================================================ 5. 결과 적재
md("nb13-sec5", """
## 5. 결과 적재와 무결성 검사

결과 JSONL을 한 줄씩 읽어 **얇은 행**(탐색률 궤적과 로봇별 배열을 버린 행)으로 바꾼다. 궤적을 버리기 전에 D95를 다시 계산해
기록과 대조하고 99% 시점을 구한다. 메타데이터 키(`method_name`, `spec_sha256`, `info_class`, `needs_teacher_at_inference`,
`decoder`, `params`, `per_decision_inference_ms`, `training_seed`, `link_record`)가 없으면 '알 수 없음'으로 두고 경고한다(기본값을
채우지 않는다). 무결성 검사에서 `오류`가 난 (arm, 조건)은 이후 표의 '경고' 열에 `! 무결성 오류`로 표시되고, **7·8·11·12절의
비교·열화 비·목표 판정·근거 현황 계산에서 빠진다**(`FLAGGED`를 넘긴다). 결과 행의 실현 조건 기록(`conditions`: 지도 내용 해시, 창,
센서 반경, 이동량, 지평, 규칙, 규약·링크)도 읽어 같은 지도·배치 시드의 arm 사이에서 다르면 오류로 잡는다.
""")

code("nb13-load", """
# 이 셀이 하는 일: 결과를 읽고(RES), 무결성 검사 표(누락·중복·조건 불일치·검열·지평·디코더·보류)와 짝 비율 표를 보인다.
# 바꿔도 되는 값: 2절의 LOAD_SCOPE, EXTRA_RESULT_FILES, REFERENCE.
# 실행 시간 대략: 행 수에 비례(수천 행 수 초, 수만 행 수십 초).
_ids = [u["unit_id"] for u in PLAN["units"]] if (PLAN is not None and LOAD_SCOPE == "plan") else None
RES_ALL = nbb.load_results([DIRS["units"], *EXTRA_RESULT_FILES], unit_ids=_ids, custom_conditions=CUSTOM_CONDITIONS)
# 무결성은 평가 집합별로 검사한다(X5-03). 6~12절은 한 집합(ANALYSIS)만 쓴다: 서로 다른 집합을 한 추정량으로 합치지 않는다.
INTEGRITY, FLAGGED_ALL, PAIR_ROWS = nbb.integrity_check(RES_ALL, plan=PLAN, reference=REFERENCE, units_dir=DIRS["units"])
_splits = RES_ALL.splits()
ANALYSIS = ANALYSIS_SPLIT or (EVAL_SET if (EVAL_SET in _splits or len(_splits) != 1) else _splits[0])
RES = nbb.split_results(RES_ALL, ANALYSIS) if _splits else RES_ALL
FLAGGED = nbb.flagged_for(FLAGGED_ALL, ANALYSIS)
INFO = nbb.arm_info(RES)
SUMM = nbb.summaries(RES)
print(f"읽은 행 {len(RES_ALL.rows)}개(집합 {_splits or '-'}), 분석 집합 {ANALYSIS}의 행 {len(RES.rows)}개, 파일 {len(RES.files)}개, "
      f"arm {len(RES.arms())}개, 조건 {len(RES.conditions())}개")
display(HTML(nbd.html_table(INTEGRITY, "등급")))
if PAIR_ROWS:
    display(Markdown(nbc.table(PAIR_ROWS, max_rows=80)))
""")

md("nb13-sec5-read", """
**결과를 읽는 법.** '오류 없음'이면 다음 절로 간다. '중복'은 같은 결과를 두 번 읽은 것(예: `EXTRA_RESULT_FILES`에 결과 폴더의 파일을
또 넣음), '조건 불일치'는 같은 조건 이름인데 지평·팀·배치·링크 파라미터가 다른 행이 섞인 것이다(F3, 짝 비교가 깨진다).
'조건 불일치(짝)'은 같은 지도·배치 시드인데 arm 사이 지도 내용·창·센서·이동량 등이 다른 것이며 그 조건의 비교를 막는다.
'조건 검증 불가'는 F3 수정 전 결과처럼 조건 기록이 없는 행이다(탐색용 표에만 쓰고 목표 판정은 막힌다).
'조건 불일치(평가 조건 해시)'는 같은 규칙의 arm 사이 `eval_condition_sha256`이 다른 것(다른 지도 집합·링크 조건·환경 설정·소스의
평가)이며 그 조건의 비교를 막는다. '평가 조건 해시 없음(검증 불가)'는 F4 수정 전 결과로, 해시 검사에서만 빠진다. '실행 manifest
다름(모델 사이)'는 `정보`이며 모델마다 학습 분포가 다르면 정상이다. 짝 비율 표의 '평가 조건 해시'와 '학습·평가 manifest(정보)' 열은
arm별 값의 앞 12자리다.
[F5] 결과에 평가 집합이 여럿이면 '평가 집합 여럿(집합별 검사)' 행이 뜨고 모든 검사 행에 `집합` 열이 붙는다. 한 집합의 오류는 그
집합만 막는다. '평가 조건 해시 방식 혼합'은 F5 이전에 만든 옛 방식(`legacy-raw`) 행과 새 방식(`lf-normalized-v1`) 행이 한 조건에
섞인 것이며 그 조건의 비교를 막는다(옛 결과 단위를 지금 코드로 다시 평가하거나 한 방식만 읽는다). 옛 방식 행끼리는 '옛 방식 평가 조건
해시'(정보)로 허용한다. '실행 manifest 검증 불가'는 manifest 없음·부분 누락·불일치를 `ALLOW_MANIFEST_MISMATCH=True`로 허용해 평가한
체크포인트 행(`manifest_status`가 `missing`/`partial`/`mismatch_allowed`)이며 그 행이 든 비교는 탐색용이다.
'검열 처리'나 'D95 재계산' 오류는 결과 파일이 손상됐거나 하네스가 바뀐 경우다. '메타데이터' 경고는 I1 통합 전에 만든 결과일
수 있다(해당 칸은 '알 수 없음'). 짝 비율 표의 '기준과 짝 비율'이 1보다 작으면 기준 모델의 (지도, 시드) 중 일부가 그 arm에 없다.
""")

# ============================================================================================ 6. 벤치마크 표
md("nb13-sec6", """
## 6. 모델별 벤치마크 표

조건마다 arm별 D95(RMST, 중앙값), 성공률, 검열 비율, 90%·99% 시점, 겹침 비율, 이동 거리, 충돌·거절, 통신 요약을 보인다. 열 이름의
`↓`는 작을수록 좋음, `↑`는 클수록 좋음이다. **정보 등급**과 **실행 때 교사(비학습 계획기) 호출 여부**를 함께 적는다(F5):
`heuristic_guided` arm의 이득은 안내 신호의 이득일 수 있으므로 `self` arm과 섞어 읽지 않는다. 단위와 정의는 첫 표에 있다.
""")

code("nb13-table", """
# 이 셀이 하는 일: 열 안내 표와 조건별 모델 벤치마크 표를 보인다(명목 조건을 먼저).
# 바꿔도 되는 값: 2절의 NOMINAL. 다른 조건만 보려면 아래 _show_conds를 바꾼다.
# 실행 시간 대략: 수 초.
display(Markdown(nbc.table(nbb.column_guide_rows())))
_show_conds = [NOMINAL] + [c for c in RES.conditions() if c != NOMINAL]
if not RES.rows:
    print("결과가 없다(4절에서 평가를 시작하거나 EXTRA_RESULT_FILES를 지정한다).")
for _c in _show_conds:
    _rows = nbb.benchmark_rows(RES, _c, flagged=FLAGGED, summ=SUMM)
    if _rows:
        display(Markdown(f"**조건 {_c}**"))
        display(Markdown(nbc.table(_rows)))
""")

md("nb13-sec6-read", """
**결과를 읽는 법.** 지평 1,200에서 검열한 D95의 평균은 제한 평균 생존 시간(RMST)과 같다(환경 감사 U5). 그래서 RMST만으로는
새 정보가 없고 검열 비율·성공률을 함께 읽는다. 중앙값이 `-`면 절반 이상이 검열된 것이다. 99% 시점은 환경이 목표 탐색률 0.95에서
에피소드를 끝내므로 보통 관측되지 않는다(도달 0/N). 이동 거리와 바이트는 같은 성능일 때의 비용이며 단독 우열 지표가 아니다.
'교사 호출(실행 때)'이 참인 arm은 실행 때 R1 계산이 필요하므로 10절의 비용과 함께 본다.
""")

# ============================================================================================ 7. 짝 비교
md("nb13-sec7", """
## 7. 짝 비교 (핵심)

기준 모델(`REFERENCE`) 대비 같은 (지도, 에피소드 시드)의 짝으로 D95 **비**(모델 평균 / 기준 평균)와 **차이**(모델 - 기준)의
점추정, **층화 부트스트랩 95% 구간**(지도를 복원 추출하고, 학습 시드는 반복마다 한 번 뽑아 모든 지도에 공유, 그 안에서 에피소드
시드를 복원 추출: `metrics.paired_ratio_bootstrap`), 그리고 **개선 확률**(짝에서 모델이 더 작은 D95를 낼 확률, 동률 0.5)을
보인다. 구간은 **완전 격자**(모델과 기준의 지도 집합, 배치 시드, 학습 시드, 지도 x 학습 시드 칸별 개수가 모두 같음)일 때만 낸다.
불완전하면 점추정만 보이고 '자료 성격' 열에 `탐색용(확증 판정 불가): 짝 불완전(이유)`가 붙는다. 기준이 비학습이면 모델의 모든 학습 시드와 같은 기준 값이 짝이 된다. **구간이 1(비) 또는 0(차이)을 포함하면 "구별되지
않음"으로 그대로 적는다.** 계산 결과는 결과 지문과 설정이 같으면 저장본(`cache/`)을 읽는다.

<div style="border:3px solid #a33; padding:10px; margin:6px 0;">
<b>경고(검정력). 학습 시드 5개, 지도 100개의 구별력은 학습 시드 사이 변동에 크게 좌우된다.</b> 사전등록 전에 개발 자료(검증 집합)로
학습 시드 사이 변동을 추정하고 필요하면 학습 시드를 늘린다. 근거: 감사 X4b 5절의 <b>합성 조건부 추정</b>(정책을 실행하지 않고 지도
100개 x 학습 시드 5개의 상대 D95를 만든 계산, 지도효과 표준편차 0.10, 배치 변동·검열 없음)에서 학습 시드효과 표준편차가 0.05면 10%
단축을 98%, 0.15면 44%의 비율로 구별했다(95% 구간 상단이 1 미만). <b>이 수치는 실제 실험의 검정력 보장이 아니다.</b>
</div>
""")

code("nb13-compare", """
# 이 셀이 하는 일: 모든 (조건, arm)의 기준 대비 짝 비교(COMPS)를 계산하거나 저장본을 읽고, 명목 조건 표와 forest plot, 지도별 산점도를 보인다.
# 바꿔도 되는 값: 2절의 REFERENCE, BOOTSTRAP, RERUN_COMPARE.
# 실행 시간 대략: 처음은 비교 수 x 1~5초(반복 2,000회), 저장본이 있으면 1초.
COMPS = nbb.compare_all(RES, reference=REFERENCE, n_boot=BOOTSTRAP["n_boot"], seed=BOOTSTRAP["seed"],
                        alpha=BOOTSTRAP["alpha"], cache_dir=DIRS["cache"] if RES.rows else None,
                        rerun=RERUN_COMPARE, flagged=FLAGGED)        # 무결성 오류 (arm, 조건)은 계산하지 않는다
if not COMPS:
    print(f"짝 비교가 없다(결과가 없거나 기준 {REFERENCE}만 있다).")
else:
    display(Markdown(f"**명목 조건({NOMINAL}), 기준 {REFERENCE}**"))
    display(Markdown(nbc.table(nbb.comparison_rows(COMPS, condition=NOMINAL, info=INFO, flagged=FLAGGED))))
    _fig = nbb.forest_figure(COMPS, NOMINAL, info=INFO)
    plt.show()
    plt.close(_fig)
    _fig = nbb.map_scatter_figure(RES, NOMINAL, REFERENCE, info=INFO)
    plt.show()
    plt.close(_fig)
    display(Markdown("**모든 조건**"))
    display(Markdown(nbc.table(nbb.comparison_rows(COMPS, info=INFO, flagged=FLAGGED), max_rows=120)))
""")

md("nb13-sec7-read", """
**결과를 읽는 법.** D95 비가 1보다 작으면 모델이 기준보다 빨리 95%에 닿는다(작을수록 좋음). '비 판정'은 구간만 보고 정한다:
구간 전체가 1 아래면 `기준보다 작음(개선 쪽)`, 1을 포함하면 `구별되지 않음`, 전체가 1 위면 `기준보다 큼(악화 쪽)`이다. 차이도 같은
방식으로 0을 기준으로 읽는다. 개선 확률 0.5는 반반이다. forest plot의 색은 정보 등급(self 파랑, heuristic_guided 주황,
train_privileged 초록, 둘 다 보라)이고, 지도별 산점도에서 점이 대각선 아래면 그 지도에서 모델이 기준보다 좋다. **여러 arm 중
가장 좋은 것을 이 표로 고르면 그 구간은 확증 구간이 아니다**(11절). 지도 수·학습 시드 수가 적으면 구간이 넓다.
""")

# ============================================================================================ 8. 열화 사다리
md("nb13-sec8", """
## 8. 열화 사다리와 규약 변형

arm마다 **열화 비** `D95(조건) / D95(명목) - 1`을 같은 arm의 같은 (지도, 시드, 학습 시드) 짝으로 계산하고 구간을 붙인다(비의
구간에서 1을 뺀 것). 0이면 열화가 없고 클수록 많이 나빠진다. **절대 RMST와 성공률을 함께 보인다**: 명목에서 기준보다 나쁜 arm은
열화 비가 작아도 좋은 결과로 표시하지 않는다('주의' 열). 아래에 같은 프로필(wifi5_office)의 규약 변형(`e2e`, `fragment`, `hop`,
`unreliable`)별 표가 있다.
""")

code("nb13-ladder", """
# 이 셀이 하는 일: 열화 비(DEGS)를 계산하거나 저장본을 읽고, 열화 표·사다리 곡선·규약 변형 표를 보인다.
# 바꿔도 되는 값: 2절의 NOMINAL, LADDER, BOOTSTRAP, RERUN_COMPARE.
# 실행 시간 대략: 처음은 (arm x 조건) x 1~5초, 저장본이 있으면 1초.
DEGS = nbb.degradation_all(RES, nominal=NOMINAL, n_boot=BOOTSTRAP["n_boot"], seed=BOOTSTRAP["seed"],
                           alpha=BOOTSTRAP["alpha"], cache_dir=DIRS["cache"] if RES.rows else None, rerun=RERUN_COMPARE,
                           flagged=FLAGGED)
_deg_rows = nbb.degradation_rows(RES, DEGS, COMPS, reference=REFERENCE, nominal=NOMINAL, summ=SUMM)
display(HTML(nbd.html_table(_deg_rows, "주의")) if _deg_rows else Markdown("(열화 비를 계산할 결과가 없다)"))
_fig = nbb.ladder_figure(RES, LADDER, info=INFO, summ=SUMM)
plt.show()
plt.close(_fig)
_proto = nbb.protocol_rows(RES, summ=SUMM)
display(Markdown("**규약 변형(wifi5_office, json)**"))
display(Markdown(nbc.table(_proto) if _proto else "(규약 변형 결과가 없다)"))
""")

md("nb13-sec8-read", """
**결과를 읽는 법.** 열화 비 0.20은 그 조건에서 D95가 명목보다 20% 길다는 뜻이다. 판정이 `명목보다 큼(악화 쪽)`이면 구간 전체가 0
위다. '기준 열화 비'와 비교해 모델의 열화가 더 작은지 볼 수 있다. 두 열화 비의 차이에 대한 구간은 이 표가 아니라 11절이
**공동 재표집**(`metrics.degradation_ratio_bootstrap`: 모델과 기준의 명목·열화 D95를 같은 재표집 인덱스로 함께 뽑음)으로 낸다. 열화가 심한 조건에서는 검열이 늘어 D95가
지평(1,200)에 몰리므로 열화 비가 상한에 눌린다(성공률 열을 함께 본다). 사다리 곡선은 조건 순서가 열화 정도의 순서를 뜻하지는
않는다(프로필마다 속도·손실 구조가 다르다).
""")

# ============================================================================================ 9. 일반화 2x2
md("nb13-sec9", """
## 9. 일반화 2x2

각 평가 조건을 `experiment.levels.classify_condition`으로 학습 분포 기준 네 칸(`seen_seen` 분포 내, `seen_unseen_protocol` 규약
일반화, `unseen_profile_seen_protocol` 링크 일반화, `unseen_both` 둘 다 미본)으로 나눈다. 배정은 `TARGET_SPEC`의 **실제 학습 분포**
(`experiment.levels.training_distribution_of`: 학습 분포 모듈 `link_randomizer`의 모듈 옵션에 프로필·규약이 있으면 그것, 없으면
`link.train_profiles`, `link.train_protocols`)다(학습 전에 동결하는 배정, 계약 5.3절). 칸 안의 조건들은 같은 짝을 여러 번 쓰므로 **합치지 않고**
조건마다 따로 센다.
""")

code("nb13-grid", """
# 이 셀이 하는 일: 2x2 칸별 arm의 기준 대비 비(조건별 범위, 구간이 1 아래·위인 조건 수)와 칸별 그림을 보인다.
# 바꿔도 되는 값: 2절의 TARGET_SPEC(2x2 배정), CUSTOM_CONDITIONS.
# 실행 시간 대략: 1초.
GRID_LINK = SPEC0                 # spec 전체: 모듈 옵션까지 반영한 실제 학습 분포로 분류(F2 연계)
_dist = nbb.training_distribution(SPEC0)
display(Markdown(f"학습 프로필 {list(_dist['profiles'])}, 학습 규약 {list(_dist['protocols'])} (출처: {_dist['source']})"))
_grid = nbb.generalization_rows(COMPS, GRID_LINK, custom_conditions=CUSTOM_CONDITIONS, summ=SUMM)
display(Markdown(nbc.table(_grid) if _grid else "(2x2로 나눌 짝 비교가 없다)"))
_fig = nbb.generalization_figure(COMPS, GRID_LINK, custom_conditions=CUSTOM_CONDITIONS, info=INFO)
plt.show()
plt.close(_fig)
""")

md("nb13-sec9-read", """
**결과를 읽는 법.** 같은 arm이 `seen_seen`에서 기준보다 좋고 `unseen_*` 칸에서 구별되지 않거나 나빠지면 이득이 학습 분포 안에
한정된 것이다. 비학습 기준선은 학습 분포가 없으므로 칸 이름은 "그 조건이 학습 arm 기준으로 어느 칸인가"를 뜻한다. 학습 모델마다
학습 분포가 다르면(3절 '2x2' 경고) 그 모델의 칸 해석이 바뀐다. 링크는 합성이므로 '링크 일반화'는 합성 프로필 사이의 일반화다.
""")

# ============================================================================================ 10. 용량
md("nb13-sec10", """
## 10. 용량표와 비용

arm마다 학습 가능 파라미터 수와 B0 대비 비(F6: 2배 넘게 다르면 경고), 결정당 추론 시간(평가 중 잰 정책 호출 시간), 실행 때 교사
호출 여부, 학습 중 비학습 계획기 호출 비용과 학습 처리량(노트북 11 학습기의 `logs/<실행>/capacity.json`), 평가 에피소드 시간을
모은다.
""")

code("nb13-capacity", """
# 이 셀이 하는 일: 용량·비용 표를 보인다.
# 바꿔도 되는 값: 2절의 TRAIN_OUT_ROOT.
# 실행 시간 대략: 1초.
_cap = nbb.capacity_rows(RES, learn_root=LEARN_ROOT)
display(Markdown(nbc.table(_cap) if _cap else "(결과가 없다)"))
""")

md("nb13-sec10-read", """
**결과를 읽는 법.** 비학습 기준선의 '결정당 추론'은 계획기 자체의 시간이고 파라미터는 0이다. 학습 arm의 '교사 호출(실행 때)'이
참이면(M2a, M2b) 실행 때도 R1을 계산하므로 결정당 시간에 R1 비용이 들어 있다. 'B0 대비 비'가 2를 넘거나 0.5보다 작으면 새 구조
비교 전에 용량을 맞추는 것이 원칙이다(F6). '학습 처리량'은 학습 중 값이며 평가 시간과 다르다. 결정당 시간은 이 컴퓨터의
부하에 따라 흔들린다.
""")

# ============================================================================================ 11. 목표 판정
md("nb13-sec11", """
## 11. 성능 목표 판정표 (동결 전에는 "미동결: 참고용")

`TARGET_SPEC`의 `targets`(P-min 기본 10%, P-robust 기본 15%, 판정 규칙 `paired_stratified_bootstrap_ci_excludes_zero`)를 읽어 자동으로
계산한다. **동결 기록이 없거나 spec의 `targets.status`가 `frozen`이 아니면 모든 줄에 "미동결: 참고용"이 붙는다.**

* P-min: 명목 조건에서 기준 대비 D95 RMST 상대 단축 `1 - 비`가 목표 이상이고 짝 차이 구간이 0 밖이면 `성립`, 구간이 0을
  포함하면 `구별 안 됨`, 구간이 0 밖이지만 악화이거나 크기 미달이면 `미성립`.
* P-robust: Rate/100(`legacy_rate100`)과 Loss 0.3(`legacy_loss30`)에서 상대 감소 (기준 열화 비 - 모델 열화 비) / 기준 열화 비가 목표
  이상이고 열화 비 차이(기준 - 모델)의 **공동 재표집** 구간이 0 밖이면 `성립`이다(`nbb.robust_all`, `metrics.degradation_ratio_bootstrap`).
  단, **명목에서 기준보다 나쁜 모델**(명목 D95 비 점추정 > 1 또는 성공률이 낮음)은 열화 비가 작아도 `성립`으로 표시하지 않고, 명목
  비열등을 구간으로 확인하지 못해도(명목 비 구간 상단 > 1 + 여유, 성공률 차이 구간 하단 < -여유) `성립`이 아니다. 여유는 사전등록에
  값이 없어 0이다(`targets.p_robust_nominal_margin`이 생기면 그 값).
* 무결성 오류, 짝 불완전, 조건 검증 불가인 줄은 성립 여부를 계산하지 않고 '판정 불가(이유)'를 적는다.
""")

code("nb13-targets", """
# 이 셀이 하는 일: 사전등록 목표의 자동 판정표를 보인다(동결 전에는 모든 줄 '미동결: 참고용').
# 바꿔도 되는 값: 2절의 TARGET_SPEC, UNLOCK_RECORD, REFERENCE, NOMINAL.
# 실행 시간 대략: 저장본이 있으면 1초, 처음은 (arm x 열화 조건) x 1~5초(P-robust 공동 재표집).
TARGETS = SPEC0.targets.to_dict()
display(Markdown(nbc.table([{"항목": k, "값": v} for k, v in TARGETS.items()])))
ROBUST = nbb.robust_all(RES, reference=REFERENCE, nominal=NOMINAL, n_boot=BOOTSTRAP["n_boot"], seed=BOOTSTRAP["seed"],
                        alpha=BOOTSTRAP["alpha"], cache_dir=DIRS["cache"] if RES.rows else None, rerun=RERUN_COMPARE,
                        flagged=FLAGGED)                       # P-robust 공동 재표집(무결성 오류는 빠진다)
TARGET_ROWS = nbb.target_rows(COMPS, DEGS, targets=TARGETS, frozen=FROZEN, reference=REFERENCE, nominal=NOMINAL,
                              info=INFO, flagged=FLAGGED, robust=ROBUST)
display(Markdown(nbc.table(TARGET_ROWS) if TARGET_ROWS else "(판정할 비교가 없다)"))
""")

md("nb13-sec11-read", """
**결과를 읽는 법.** '표지'가 `미동결: 참고용`이면 이 표는 개발 중 방향을 보는 참고이며 성능 주장의 근거가 아니다. 문제 정의 4절의
G1은 여러 arm 가운데 후보를 고르는 게이트이므로 여기서 `성립`이 나와도 그것은 탐색 결과다. 확증은 동결 뒤 보류 집합에서 선정된
주가설 하나만 평가한다('구간 성격' 열). 기준이 G0 판정 전 기본값(R1)이면, R2나 R3가 더 강할 때 목표 분모가 바뀐다.
""")

# ============================================================================================ 12. TMC 근거 현황
md("nb13-sec12", """
## 12. TMC 근거 현황 (자동 판정 없음)

문제 정의 5절의 기여 후보(CA: 후보 구조화·안내 학습 정책의 성능 개선, CB: 통신 교환·재동기화 설계, CE: 평가 프로토콜·기준선
감사)마다 필요한 증거와 현재 확보 상태(없음/부분/있음), 근거(표 번호, 결과 파일)를 보인다. 상태는 **입력 데이터에서만** 계산한다.
**기여가 입증되었다는 판정은 하지 않으며 문장 초안도 만들지 않는다.** 아래 금지 표현 검사는 원고(`PHRASE_CHECK_FILE`)에서 문제 정의
1.7절과 계약 5.3절의 표현을 찾기만 한다.
""")

code("nb13-claims", """
# 이 셀이 하는 일: 기여 후보별 근거 현황표와 요약, 금지 표현 검사 결과를 보인다.
# 바꿔도 되는 값: 2절의 PHRASE_CHECK_FILE.
# 실행 시간 대략: 1초.
EVIDENCE = nbcl.Evidence(rows=RES.rows, comparisons=COMPS, degradations=DEGS, integrity=INTEGRITY, frozen=FROZEN,
                         reference=REFERENCE, nominal=NOMINAL, n_files=len(RES.files), flagged=FLAGGED, robust=ROBUST,
                         reference_note="기준이 R1이면 G0 판정 전 기본값이다." if REFERENCE == "R1" else "")
EV_ROWS = nbcl.evidence_rows(EVIDENCE)
display(Markdown(nbc.table(nbcl.summary_rows(EV_ROWS))))
display(Markdown(nbc.table(EV_ROWS)))
if PHRASE_CHECK_FILE:
    _text = Path(PHRASE_CHECK_FILE).read_text(encoding="utf-8", errors="replace")
    _src = str(PHRASE_CHECK_FILE)
else:
    _text = "예시: 제안 정책은 실제 무선 환경과 보지 않은 건물에서 일반화된다."
    _src = "예시 문장(PHRASE_CHECK_FILE=None)"
_hits = nbcl.check_phrases(_text)
print("금지 표현 검사 대상:", _src)
display(Markdown(nbc.table(_hits) if _hits else "금지 표현을 찾지 못했다."))
""")

md("nb13-sec12-read", """
**결과를 읽는 법.** '확보 상태'는 "그 증거에 해당하는 결과가 있는가, 구간이 귀무값 밖인가"만 뜻한다. `있음`이 많아도 기여가
성립했다는 뜻이 아니며 '판정' 열은 항상 자동 판정을 하지 않는다. 예를 들어 CA-2가 `있음`이어도 동결 전 검증 집합의 탐색 결과다.
CB-4는 P-robust 공동 재표집 구간이 있는 arm이 있으면 `있음`이다. 무결성 오류가 있는 (arm, 조건)의 행·비교와 짝이 불완전한 비교는
이 표의 계산에서 빠진다. 금지 표현이 나오면 원고에서 그 문장을 고친다(이 도구는 고치지 않는다).
""")

# ============================================================================================ 13. 내보내기
md("nb13-sec13", """
## 13. 내보내기

`SAVE_TABLES=True`면 표를 CSV(UTF-8, 엑셀용 BOM)와 마크다운으로, 그림을 **벡터 PDF**로 `OUT_DIR/exports/`에 쓰고 목록을 보인다.
그림은 논문 설정(세리프 글꼴, 본문과 비슷한 8~9 pt, 글꼴 내장 형식 42)과 **영문 라벨**로 다시 그린다. 같은 이름 파일은
`SAVE_TABLES_OVERWRITE=True`일 때만 덮어쓴다.
""")

code("nb13-export", """
# 이 셀이 하는 일: SAVE_TABLES=True일 때만 표와 그림을 파일로 쓰고, 꺼져 있으면 저장할 목록만 보인다.
# 바꿔도 되는 값: 2절의 SAVE_TABLES, SAVE_TABLES_OVERWRITE.
# 실행 시간 대략: 수 초.
TABLES = {"t05_integrity": INTEGRITY, "t05_pairing": PAIR_ROWS,
          "t06_benchmark_nominal": nbb.benchmark_rows(RES, NOMINAL, flagged=FLAGGED, summ=SUMM),
          "t07_paired_comparison": nbb.comparison_rows(COMPS, info=INFO, flagged=FLAGGED),
          "t08_degradation": nbb.degradation_rows(RES, DEGS, COMPS, reference=REFERENCE, nominal=NOMINAL, summ=SUMM),
          "t08_protocols": nbb.protocol_rows(RES, summ=SUMM),
          "t09_generalization": nbb.generalization_rows(COMPS, SPEC0, custom_conditions=CUSTOM_CONDITIONS, summ=SUMM),
          "t10_capacity": nbb.capacity_rows(RES, learn_root=LEARN_ROOT), "t11_targets": TARGET_ROWS,
          "t12_evidence": EV_ROWS}
FIGURES = {"fig07_forest_nominal": lambda: nbb.forest_figure(COMPS, NOMINAL, info=INFO, english=True),
           "fig07_map_scatter_nominal": lambda: nbb.map_scatter_figure(RES, NOMINAL, REFERENCE, info=INFO, english=True),
           "fig08_ladder": lambda: nbb.ladder_figure(RES, LADDER, info=INFO, summ=SUMM, english=True),
           "fig09_generalization": lambda: nbb.generalization_figure(COMPS, SPEC0, custom_conditions=CUSTOM_CONDITIONS,
                                                                     info=INFO, english=True)}
if SAVE_TABLES:
    _w = nbb.export_tables({k: v for k, v in TABLES.items() if v}, DIRS["exports"], overwrite=SAVE_TABLES_OVERWRITE)
    _w += nbb.export_figures(FIGURES, DIRS["exports"], overwrite=SAVE_TABLES_OVERWRITE)
    display(Markdown(nbc.table([{"파일": str(p)} for p in _w]) if _w else "새로 쓴 파일이 없다(이미 있음, 덮어쓰기 꺼짐)."))
else:
    print("SAVE_TABLES=False: 쓰지 않았다. 저장 위치:", DIRS["exports"])
    print("표:", ", ".join(k for k, v in TABLES.items() if v) or "(비어 있음)", "| 그림:", ", ".join(FIGURES))
""")

md("nb13-sec13-read", """
**결과를 읽는 법.** 파일 이름 앞의 `t06`, `fig07`은 이 노트북의 절 번호다. 마크다운 표 머리에는 합성 링크 고지가 들어간다. PDF는
벡터라서 원고에 그대로 넣을 수 있지만, 한글 라벨은 영문으로 바뀌어 있다(논문용). 결과가 바뀌면(새 단위가 끝나면) 덮어쓰기를
켜고 다시 저장한다.
""")

# ============================================================================================ 14. 다음 단계
md("nb13-sec14", """
## 14. 다음 단계

1. **G0(기준선 감사):** 기준 `R1`로 R0, R2, R3의 짝 비교를 본다. 구간이 1 아래인 더 강한 기준선이 있으면 사용자가 `REFERENCE`를
   바꾼다(사전 규칙에 따라 검증 집합에서만).
2. **G1(방법 선정):** 학습 arm의 명목 짝 비교와 원인 대조 쌍(S1-7 대 S1-0 학습량, S1-4 대 S1-0 critic)을 본다. 이 선택에 쓴 구간은
   확증 구간이 아니다.
3. **동결(사용자만):** 주가설, 기준선, 목표, 판정 규칙, 시드·지도 수를 사전등록 문서에 쓰고 해시를 담은 FROZEN 기록을 만든다. 노트북과
   에이전트는 동결 기록을 만들지 않는다.
4. **확증:** 동결 기록을 `UNLOCK_RECORD`에 넣고 `EVAL_SET`을 보류 집합으로 바꿔 한 번 평가한다.
""")

code("nb13-next", """
# 이 셀이 하는 일: 결과 해석 때 주의할 점(검열, 시드 수, 다중 비교 등)을 표로 보인다.
# 바꿔도 되는 값: 없음.
# 실행 시간 대략: 1초 미만.
_cautions = [
    {"주의": "검열", "내용": "지평에서 검열된 D95의 평균은 RMST와 같다. 검열 비율·성공률을 함께 보고, 열화 조건에서 검열이 많으면 비가 1 쪽으로 눌린다"},
    {"주의": "시드 수", "내용": "학습 시드가 적으면(5개 미만) 학습 시드 층의 불확실성이 작게 잡힌다. 지도 수가 적으면 구간이 넓다"},
    {"주의": "검정력", "내용": "학습 시드 5개, 지도 100개의 구별력은 시드 사이 변동에 크게 좌우된다(감사 X4b 5절 합성 조건부 추정: 시드효과 표준편차 0.05면 10% 단축 98%, 0.15면 44%). 실제 검정력 보장이 아니다. 사전등록 전에 개발 자료로 시드 변동을 추정한다"},
    {"주의": "다중 비교", "내용": "여러 arm·조건을 한 번에 보면 우연히 구간이 1 아래인 칸이 나온다. 선택에 쓴 구간은 확증이 아니다"},
    {"주의": "정보 등급", "내용": "heuristic_guided arm의 이득을 self arm의 이득과 섞어 쓰지 않는다(F5)"},
    {"주의": "패킷 손실 난수", "내용": "같은 (지도, 시드)면 지도·배치·링크 그늘 난수는 같지만 손실 사건은 트래픽에 따라 정책 사이에서 다르다"},
    {"주의": "합성 링크", "내용": "모든 값은 측정으로 보정되지 않은 합성 링크 위의 값이다. 실측 일반화를 주장하지 않는다"},
    {"주의": "사후 변경", "내용": "결과를 본 뒤 지평·문턱·기준·조건을 바꾸면 새 spec(새 해시)이며 사후 변경으로 기록한다(계약 9절)"},
]
display(Markdown(nbc.table(_cautions)))
""")

md("nb13-sec14-read", """
**결과를 읽는 법.** 이 표는 결과를 원고로 옮기기 전에 다시 확인할 항목이다. 원고 문장은 12절의 금지 표현 검사를 거친다.
""")

# ============================================================================================ 15. 저장된 결과 보기(역할 노트북 전용)
md("view-md", """
### 15. 저장된 결과 보기

이 소절은 계산하지 않고 이미 저장된 평가 결과만 읽는다. 출력 폴더 아래의 평가 결과(`benchmark_*/results/units/`)를 찾아 모델별 벤치마크 표(한 집합,
한 조건)를 보인다. 결과가 없으면 무엇을 켜면 되는지 안내만 하고 아무것도 만들지 않는다. 평가를 시작하는 셀은 4소절이며 `START_EVAL`을 켰을 때만
시작한다. 무결성 검사와 짝 비교는 5소절 이후에서 한다.
""", scope="role")

code("view", """
# 이 셀이 하는 일: 저장된 결과 보기. 출력 폴더 아래의 평가 결과(benchmark_*/results/units)를 찾아 모델별 벤치마크 표(한 집합, 한 조건)를 보인다(계산하지 않음).
# 바꿔도 되는 값: VIEW_SUBDIR, VIEW_SPLIT(평가 집합), VIEW_CONDITION(조건 이름), VIEW_MAX_FOLDERS.
# 실행 시간 대략: 1~5초(결과 행 수에 비례, 파일 읽기만).
from scripts.governance.lib_results import access_result

VIEW_SUBDIR = None                # 예: "real_scale_20261119/benchmark_pilot_b0". None이면 benchmark_* 전부
VIEW_SPLIT = None                 # 평가 집합 이름. None이면 결과에 든 첫 집합
VIEW_CONDITION = None             # 조건 이름. None이면 nominal이 있으면 그것, 없으면 첫 조건
VIEW_MAX_FOLDERS = 3              # 한 번에 보일 결과 폴더 수 상한

VIEW_ROOT = nbc.output_root(ROOT)                      # MA_SLAM_GEN3_OUT, 없으면 프로젝트 루트 기준 outputs/gen3
if VIEW_SUBDIR:
    VIEW_TARGETS = [VIEW_SUBDIR.strip("/") + "/results/units/"]
else:
    VIEW_TARGETS = sorted({p.relative_to(VIEW_ROOT).as_posix() + "/" for pat in ("benchmark_*/results/units", "*/benchmark_*/results/units")
                           for p in (VIEW_ROOT.glob(pat) if VIEW_ROOT.is_dir() else []) if p.is_dir()})
    VIEW_TARGETS = VIEW_TARGETS or [globals().get("OUT_SUBDIR", "benchmark_13") + "/results/units/"]   # 없으면 2소절의 저장 위치를 안내한다

for _rel in VIEW_TARGETS[:VIEW_MAX_FOLDERS]:
    _res, _state = access_result(VIEW_ROOT, _rel, read=lambda p: nbb.load_results([p]), label="평가 결과(4소절 START_EVAL=True로 평가)")
    if _res is None:
        display(Markdown(_state.message))
        continue
    _splits = _res.splits()
    _split = VIEW_SPLIT or (_splits[0] if _splits else None)
    _part = nbb.split_results(_res, _split) if _split else _res
    _conds = _part.conditions()
    _cond = VIEW_CONDITION or ("nominal" if "nominal" in _conds else (_conds[0] if _conds else None))
    display(Markdown(f"**{_rel}**: 행 {len(_res.rows)}개, 집합 {_splits or '-'}, arm {len(_part.arms())}개, 조건 {len(_conds)}개(표는 집합 {_split}, 조건 {_cond})"))
    if _cond is not None:
        display(Markdown(nbc.table(nbb.benchmark_rows(_part, _cond))))
    for _w in _res.warnings:
        print("경고:", _w)
""", scope="role")

md("view-read", """
**결과를 읽는 법.** 폴더별 요약 줄의 행 수, 집합, arm 수, 조건 수가 평가 결과의 크기다. 표는 한 집합과 한 조건의 모델별 값이며 열 안내는 6소절의
열 안내 표를 본다. 이 표는 무결성 검사(5소절)와 짝 비교(7소절)를 거치지 않은 빠른 확인이므로 목표 판정이나 논문 수치로 쓰지 않는다. 안내가 보이면
4소절에서 `START_EVAL = True`로 평가한 뒤 이 셀을 다시 실행한다. 이 셀은 파일을 만들지 않고 평가를 시작하지도 않는다.
""", scope="role")

# ============================================================================================ 공개 함수 및 역할 노트북(0~8절 통일)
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


def _role_md(cell_id: str, text: str) -> dict:
    return {"cell_type": "markdown", "id": cell_id, "source": textwrap.dedent(text).strip("\n"), "tags": []}


def _role_code(cell_id: str, text: str, tag: str = LIGHT) -> dict:
    return {"cell_type": "code", "id": cell_id, "source": textwrap.dedent(text).strip("\n"), "tags": [tag]}


def _role_legacy_code(cell_id: str) -> dict:
    c = _legacy_cell(cell_id)
    return {"cell_type": "code", "id": cell_id, "source": _inject_nowrap(c["source"]), "tags": list(c["tags"])}


def _build_role_cells() -> list:
    """역할 노트북 ``04_benchmark.ipynb`` Generation 3 절(1·2세대와 통일된 0~8절 + 저장된 결과 보기)."""
    env_code = _inject_nowrap(_legacy_cell("nb13-env-gen3")["source"]).replace(
        "from sim2d_gen3.nbtools import benchmark as nbb\n",
        "from sim2d_gen3.nbtools import benchmark as nbb\nfrom sim2d_gen3.nbtools import catalog as nbcat\n",
        1,
    )
    view_code = _inject_nowrap(_legacy_cell("view")["source"])

    return [
        # ------------------------------------------------------------------------------------ 절 소개
        _role_md("intro", f"""
        **Generation 3: 벤치마크**
        - 이 절은 노트북 13(`13_gen2_benchmark.ipynb`)의 정식 벤치마크와 모델 카탈로그·시각화를 1·2세대와 동일한 **0~8절** 구조로 통합한 Generation 3 벤치마크 절이다.
        - 학습된 모델(`01_train`)과 비학습 기준선(R0, R0b, R1, R2, R3, R1+AB)의 카탈로그·모델 카드·학습 곡선·평가 시각화를 확인하고, 같은 조건에서 정식 평가(독립 프로세스), 짝 비교, 열화 사다리, 2x2 일반화, 성능 목표 판정을 본다.
        - 평가 결과는 프로젝트 루트 기준 `outputs/gen3/benchmark_*/results/units/`에 단위별로 저장되며, 카탈로그 그림은 `outputs/gen3/catalog_16/figures/`에 보관해 재사용한다.

        옛 노트북 번호와 역할 노트북의 대응은 다음과 같다.
        - 이 절의 본문이 말하는 "노트북 11" 같은 표기는 아래 대응표로, "N절" 표기는 이 Generation 3 절 안의 소절 번호(`## N.`)로 읽는다.

        | 옛 노트북 | 역할 노트북 | 하는 일 |
        | :--- | :--- | :--- |
        | {_nw("10")} | `00_setup` | 실험 설계: 변수 선택, 미리보기, arm 행렬 |
        | {_nw("11")} | `01_train` | 학습: arm별 독립 프로세스 시작, 감시, 중단·재개, 모델 카드 |
        | {_nw("12")} | `05_mockup` | 모델별 시뮬레이션: 같은 시드 재생, 애니메이션, 장면 진단 |
        | {_nw("13")} | `04_benchmark` | 모델별 벤치마크: 카탈로그·모델 카드·학습 비교·같은 조건 평가·짝 비교·열화 사다리·목표 판정 |
        """),

        # ------------------------------------------------------------------------------------ 0. 개요와 실행 안내 (사용자 수정 구조 보존)
        _role_md("nb13-sec0", """
        ### 0. 개요와 실행 안내

        <div style="border:3px solid #444; padding:12px; margin:8px 0;">
          <b>고지 1. 합성 링크 기반 결과 (실측 일반화 불가)</b>
          <ul style="margin:6px 0 12px 0;">
            <li>통신 링크는 문헌의 표준 모형(로그 거리 경로 손실, 다중 벽 감쇠, 로그 정규 그늘 페이딩, SNR 기반 속도 선택)으로 만든 <b>"실제와 비슷하게 설계한 합성 링크"</b>이며 측정으로 보정되지 않았다.</li>
            <li>모든 표의 값은 이 합성 링크 위의 값이고 실측 일반화를 뜻하지 않는다.</li>
          </ul>

          <b>고지 2. 성능 주장 제한 및 동결 기록 필수</b>
          <ul style="margin:6px 0 0 0;">
            <li><b>성능 주장은 사전등록과 동결 기록(사용자가 만든 FROZEN 기록) 뒤에만 한다.</b></li>
            <li>동결 기록이 없으면 7.2절 판정표의 모든 줄에 <code>"미동결: 참고용"</code>이 붙는다.</li>
            <li>검증 집합(<code>val_v2</code>)에서 여러 arm을 고르는 데 쓴 구간은 확증 구간이 아니다.</li>
            <li>보류 시험 집합(<code>test_*</code>)은 동결 기록이 있을 때만 평가할 수 있고, 이 노트북은 동결 기록을 만들지 않는다.</li>
          </ul>
        </div>
        """),

        _role_md("sec0-power", """
        <div style="border:3px solid #a33; padding:12px; margin:8px 0;">
          <b>경고(검정력). 학습 시드 변동에 따른 구별력 제한</b>
          <ul style="margin:6px 0 0 0;">
            <li><b>학습 시드 5개, 지도 100개의 구별력은 학습 시드 사이 변동에 크게 좌우된다.</b></li>
            <li>사전등록 전에 개발 자료(검증 집합)로 학습 시드 사이 변동을 추정하고 필요하면 학습 시드를 늘린다.</li>
            <li><b>근거 (감사 X4b 5절 합성 조건부 추정):</b> 정책을 실행하지 않고 지도 100개 x 학습 시드 5개의 상대 D95를 만든 계산(지도효과 표준편차 0.10, 배치 변동·검열 없음)에서 학습 시드효과 표준편차가 0.05면 10% 단축을 98%, 0.15면 44%의 비율로 구별했다(95% 구간 상단이 1 미만).</li>
            <li><b>이 수치는 실제 실험의 검정력 보장이 아니다.</b></li>
          </ul>
        </div>
        """),

        _role_md("sec0-f3", """
        <div style="border:2px solid #444; padding:12px; margin:8px 0;">
          <b>판정 차단 규칙(F3).</b> 다음 비교는 계산 결과를 보이더라도 7.2절 목표 판정에서 <b>판정 불가</b>로 막힌다.
          <ul style="margin:6px 0 0 0;">
            <li><b>무결성 오류가 있는 (arm, 조건):</b> <code>"무결성 오류로 판정 불가(이유)"</code>로 표시된다.</li>
            <li><b>짝 내부 조건 불일치:</b> 짝 안에서 지도 내용 해시, 창, 센서 반경, 이동량, 지평, 규칙, 규약·링크 조건이 다른 비교는 계산 자체를 막는다.</li>
            <li><b>불완전한 격자(지도 x 학습 시드):</b> 한쪽에만 있는 지도·시드나 빈 칸이 있는 비교는 점추정만 보이고 <code>"판정 불가: 짝 불완전(이유)"</code>로 처리된다.</li>
            <li><b>옛 형식 결과:</b> 조건 기록(<code>conditions</code>)이 없는 결과는 탐색용 표에만 쓰고 <code>"판정 불가: 조건 검증 불가"</code>로 처리된다.</li>
          </ul>
        </div>
        """),

        _role_md("sec0-f2f4", """
        <div style="border:2px solid #444; padding:12px; margin:8px 0;">
          <b>실행 manifest(F2) 및 평가 조건 해시(F4) 검증</b>
          <ul style="margin:6px 0 0 0;">
            <li><b>실행 manifest(F2) 저장:</b> 학습 체크포인트에는 학습 때의 <code>run_manifest</code>(지도 스위트 내용 해시, 링크 조건 정의, 소스 파일 해시)가 저장된다.</li>
            <li><b>불일치 시 평가 거부(기본):</b> 평가 하네스는 체크포인트를 읽을 때 지금 값과 대조해 <b>지도·조건·소스가 학습 때와 다르면 평가를 거부한다</b>.</li>
            <li><b>의도적 우회 방법:</b> 차이를 넘기려면 1.2절 <code>ALLOW_MANIFEST_MISMATCH=True</code>(실행기가 하네스에 <code>--allow-manifest-mismatch</code>를 넘김, 계획 이름이 달라짐)를 쓴다.</li>
            <li><b>우회 기록 남김:</b> 우회한 차이는 결과 행의 <code>policy_meta.run_manifest_mismatch</code>에 남는다.</li>
            <li><b>평가 조건 해시(F4) 검사:</b> 모델 사이 평가 조건 일치는 결과 행의 <code>eval_condition_sha256</code>으로 검사한다.
              <ul>
                <li><b>포함 항목:</b> 지도 집합, 해석된 링크 조건, 지평·목표 탐색률·규칙·팀·배치·창·센서·이동량·보상 설정, 환경·링크·전송·지표 소스</li>
                <li><b>제외 항목:</b> 학습 링크 분포·학습 시드·모델 구조</li>
              </ul>
            </li>
            <li><b>평가 조건 불일치 처리:</b> 같은 규칙의 arm 사이에서 이 값이 다르면 5.4절 무결성 표가 <code>오류</code>로 그 조건의 비교를 막는다.</li>
            <li><b>학습 정체성 값(<code>run_manifest_sha256</code>) 안내:</b> 모델마다 학습 분포가 다르면 다른 것이 정상이라 모델 사이 차이는 <code>정보</code>로만 보인다(같은 arm 안의 혼합만 경고).</li>
            <li><b>정체성 값 출력 위치:</b> 해당 차이는 짝 비율 표의 정보 열에 나온다.</li>
          </ul>
        </div>
        """),

        _role_md("sec0-rules", f"""
        #### 0.1 운영 규칙(사용자 확정)

        | 규칙 | 이 노트북에서 |
        | :--- | :--- |
        | {_nw("모든 실행 스위치 기본 `False`")} | `SAVE_CATALOG_FIGURES`, `RERUN_CATALOG_FIGURES`, `SAVE_CATALOG_TABLES`,<br>`START_EVAL`, `WATCH_EVAL`, `RUN_STOP_EVAL`, `RERUN_COMPARE`, `SAVE_TABLES`, `SAVE_TABLES_OVERWRITE` |
        | {_nw("저장된 결과가 있으면 읽어서 출력")} | 끝난 평가 단위 재실행 방지(내용 해시가 같으면 다른 계획에서도 재사용),<br>저장된 카탈로그 PNG와 결과 지문 일치 시 짝 비교·열화 비 저장본 로드 |
        | {_nw("긴 작업은 독립 프로세스")} | 5.3절 시작 셀에서만 평가 실행기 구동,<br>상태 셀은 진행 파일과 표준 출력 끝 몇 줄만 조회 |
        | {_nw("다른 프로젝트 GPU 학습 중이면 시작 거부")} | 0.3절·5.3절 점검 표(GPU 프로세스, 커밋 여유, `cpu_gate`) 확인 후 점검 상태가 "확인하지 못함"이어도 실행 차단<br>(의도적 우회 시 `FORCE_START_UNCHECKED=True` 설정 및 시작 기록 저장) |
        | {_nw("감시 셀은 메모리를 늘리지 않는다")} | 기본 1회 읽기, 주기 감시 시 최대 갱신 횟수·최대 시간 제한, 매 갱신마다 화면 초기화 및 그림 닫기, 상태 누적 방지 |
        | {_nw("중간 상태를 파일에 저장")} | 단위별 결과 파일 및 진행 파일(`plans/<계획>.progress.json`) 기록, 중단 후 재시작 시 남은 단위만 실행 |
        | {_nw("보류 집합은 동결 기록이 있을 때만")} | 5.2절 잠금 상태 표 확인 및 5.3절 시작 거부(사유 표시), 실행기에서도 하네스의 FROZEN 규칙 재검증 |
        """),

        _role_md("sec0-order", f"""
        #### 0.2 진행 순서

        | 절 | 내용 | 실행 스위치 | 시간 대략 |
        | :--- | :--- | :--- | :--- |
        | {_nw("**0**")} | **개요와 실행 환경**: 고지·규칙(0.1~0.2), Generation 3 도구·자원 점검(0.3) | 읽기 전용 | 5~15초 |
        | {_nw("**1**")} | **분석 및 평가 대상 선택**: 카탈로그·시각화 스캔(1.1), 정식 벤치마크 변수(1.2) | 스위치 정의 | 1~10초 |
        | {_nw("**2**")} | **모델 카탈로그**: 학습 실행 목록·용어 해설(2.1), 체크포인트 해시·누락 검증(2.2) | 읽기 전용 | 1~3초 |
        | {_nw("**3**")} | **모델별 카드 (Model Cards)**: 실행별 모델 카드 표, 선택 평가 표, 체크포인트별 4패널 시각화 | `SAVE_CATALOG_FIGURES`, `RERUN_CATALOG_FIGURES` | 저장 PNG 읽기 1초 / 재생성 수 초 |
        | {_nw("**4**")} | **학습 과정 비교 및 에이전트 분석**: 6패널 학습 곡선(4.1), 5구간 요약표(4.2), 선택 평가 추이(4.3) | `SAVE_CATALOG_FIGURES`, `RERUN_CATALOG_FIGURES` | 1~5초 |
        | {_nw("**5**")} | **공통 벤치마크 평가 실행 및 결과 적재**: 평가 인벤토리(5.1), 평가 계획표(5.2), 평가 시작·진행(5.3), 결과 적재·무결성 검사(5.4) | `START_EVAL`, `WATCH_EVAL`, `RUN_STOP_EVAL` | 시작 수 초 / 평가 수 분~수 시간 |
        | {_nw("**6**")} | **평가 결과 표와 비교 그림**: 카탈로그 비교 그림 5종(6.1), 모델별 표(6.2), 짝 비교(6.3), 열화 사다리(6.4), 일반화 2x2(6.5), 용량·비용(6.6) | `RERUN_COMPARE`, `SAVE_CATALOG_FIGURES` | 저장본 수 초 / 최초 계산 비교 수 x 수 초 |
        | {_nw("**7**")} | **종합 판정·순위표 및 내보내기**: 카탈로그 종합 요약표·CSV(7.1), 목표 판정표(7.2), TMC 근거 현황(7.3), 정식 표·PDF 내보내기(7.4) | `SAVE_CATALOG_TABLES`, `SAVE_TABLES` | 수 초 |
        | {_nw("**8**")} | **결과 해석 및 후속 확인**: 수치 요약·탐색적 한계(8.1), 다음 단계·해석 주의사항(8.2) | 읽기 전용 | 1초 |
        | {_nw("**9**")} | **통신 규약 연구 결과 (P1, S1)**: 용어(9.1), P1 주 조건(9.2), P1 시드 재현과 보조 프로필(9.3), S1a 판정(9.4), S1 기술 통계와 E0 가설 판정(9.5) | 읽기 전용 | 1~3초 |
        | {_nw("**10**")} | **기존 방법 기준선 조정과 G2 판정 (S2)**: 조정 계획 확인(10.1), 조정 선택과 G2 판정(10.2), 끝으로 저장된 결과 보기 | `RUN_S2_SELECT`, `RUN_G2_JUDGE` | 꺼짐 1~3초 / 켜면 수 분 |
        | {_nw("**11**")} | **S3 하이브리드 조정 결과와 G3 평가 준비**: 조정 선택 결과(11.1), G3 평가 동결 상태와 실행·판정 명령(11.2) | 읽기 전용 | 1~2초 |
        | {_nw("**12**")} | **대조군 설정 및 통신·지도 공유 비교 실험 (S3 중심)**: 구성(12.0), 팔별 시뮬레이션 카드(12.1~12.2), 종합 대시보드(12.3), 정량 비교표 3종·8종 단일 시각화(12.4) | 읽기 전용(`S3_CMP_SHOW_GIFS`) | 10~40초(GIF 포함) |
        | {_nw("**13**")} | **TMC 원고 독립 감사 대응 실험**: 지적 분류(13.1), 모드 고정 팔 비교(13.2), 조정·개발 밖 지도(13.3), 시드 1~4 확인(13.4) | 읽기 전용 | 1초 미만 |
        | {_nw("**14**")} | **S4 사전등록과 결과 (Gen.3.8 모듈형 모드 규칙, 9.7절 경로)**: 모듈·팔·단계 상태(14.1), 판정 칸과 사전 예상(14.2), 판정 첫 줄과 모듈 기여 요약(14.3), G2r 판정 결과(14.4), 팔별 평균 지표와 S5 연결(14.5) | 읽기 전용 | 1~2초 |
        | {_nw("**15**")} | **상황별 비교군 반복 결과 (규칙, 고장, 통신 방식)**: 지도 3장 x 시드 2개의 기록 상태, 비교군별 평균 표와 에피소드 점 그림 | `RUN_SCENARIO_GRID`, `RERUN_SCENARIO_GRID` | 저장본 읽기 5~30초 / 켜면 66 에피소드 1~2시간 |

        - 카탈로그·모델 카드·비교 시각화만 확인할 때는 **0.3절 → 1.1절**만 실행한 뒤 2~4절, 5.1절, 6.1절, 7.1절, 8.1절을 바로 실행한다.
        - 정식 벤치마크 평가·짝 비교·목표 판정은 **0.3절 → 1.2절**부터 순서대로 실행한다.
        - 통신 규약 연구 결과(9절), 기준선 조정 계획(10절), S3 조정 결과와 동결 상태(11절), 감사 대응 실험(13절), S4 사전등록과 결과(14절), 상황별 비교군 반복(15절)은 **0.3절**만 실행한 뒤 바로 실행한다.
        - **실행 증거의 범위:** 저장소의 이 파일은 조립기(`scripts/assembly/build_role_notebooks.py`)가 출력 없이 만든 것이다. 2026-11-19 J1a에서 F5 이전 판의 복사본을 실제 커널에서 실행해 기준선 G0 평가 시작·생존·멈춤을 확인했다(`docs/research/proposal/20261119_real_scale_notes.md`). F5 적재 분기와 F6 자원 점검 변경은 합성 입력 시험으로 확인했다.
        """),

        _role_md("nb13-sec1-gen3", """
        #### 0.3 실행 환경 (Generation 3 도구)

        - 앞의 공통 `## 1. 실행 환경` 셀이 프로젝트 루트(`ROOT`)를 찾는다.
        - 아래 셀은 그 `ROOT`로 Generation 3 노트북 도구(`sim2d_gen3.nbtools`, 카탈로그 도구 `catalog` 포함)를 불러오고 패키지·스레드 표와 시작 전 점검 표(지금 상태, 시작 수 0으로 계산)를 보인다.
        - 이 절의 나머지 셀은 여기서 불러온 도구와 `ROOT`를 쓴다.
        """),

        _role_code("nb13-env-gen3", env_code),

        _role_md("nb13-sec1-read", """
        **결과를 읽는 법.**
        - '판정'이 `정상`이면 다음 절로 간다.
        - GPU 점유가 `막힘`이면 다른 프로젝트의 파이썬 GPU 프로세스가 있다는 뜻이며 5.3절 평가 시작이 거부된다(평가는 CPU로 돌지만 자원 경합을 막기 위해 같은 규칙을 쓴다).
        - 소속 불명 GPU 프로세스(`[Insufficient Permissions]`)가 있고 이 프로젝트 학습 몫을 뺀 GPU 사용량이 `GPU_FOREIGN_MB_LIMIT`(기본 4,096 MiB)를 넘으면 '확인하지 못함'으로 시작을 거부한다.
        - 커밋 여유가 작으면 평가 실행기 하나도 메모리 부족으로 종료될 수 있으므로 실행 전에 여유 메모리를 확인한다.
        """),

        # ------------------------------------------------------------------------------------ 1. 분석 및 평가 대상 선택
        _role_md("cat-select-md", f"""
        ### 1. 분석 및 평가 대상 선택

        #### 1.1 카탈로그·시각화 대상 스캔 및 설정

        - `outputs/gen3/` 아래에서 학습 실행(`model/` + `logs/`)과 저장된 평가 폴더(`results/units/`)를 자동 스캔해 모델 카탈로그와 시각화 대상(`CAT_*`)을 적재한다.
        - **추가 학습이나 재평가를 수행하지 않으며**, 이미 저장된 학습 로그와 평가 JSONL·PNG만 읽는다.

        | 변수 | 의미 | 비고 |
        | :--- | :--- | :--- |
        | {_nw("`CATALOG_CONDITION`")} | 카탈로그 평가 비교 조건 | 기본 `"nominal"` |
        | {_nw("`CATALOG_SPLIT`")} | 카탈로그 평가 지도 집합 | 기본 `"val_v2"` |
        | {_nw("`CATALOG_RUNS`")} | 표시할 학습 실행 이름 필터 | `None`이면 스캔된 모든 실행 |
        | {_nw("`CATALOG_OUT_SUBDIR`")} | 카탈로그 그림·표 저장 폴더(`outputs/gen3/` 아래 상대 경로) | 기본 `"catalog_16"` |
        | {_nw("`CATALOG_BOOT`")} | 기준선 대비 D95 비의 가족 층화 부트스트랩 설정 | 기본 `n_boot=2000, seed=0` |
        | {_nw("`SAVE_CATALOG_FIGURES`")} | 없는 그림을 `figures/*.png`로 저장할지(기본 `False`) | 저장된 PNG가 있으면 스위치와 무관하게 즉시 읽어 표시 |
        | {_nw("`RERUN_CATALOG_FIGURES`")} | 저장된 PNG를 무시하고 그림을 다시 그릴지(기본 `False`) | |
        | {_nw("`SAVE_CATALOG_TABLES`")} | 7.1절 요약표를 CSV로 저장할지(기본 `False`) | |
        """),

        _role_code("cat-select", """
        # 이 셀이 하는 일: outputs/gen3 아래 학습 실행, 평가 폴더, 시뮬레이션 재생 기록을 자동 스캔해 카탈로그·시각화 대상을 적재한다.
        # 바꿔도 되는 값: CATALOG_CONDITION, CATALOG_SPLIT, CATALOG_RUNS, CATALOG_OUT_SUBDIR, CATALOG_BOOT, SAVE_*/RERUN_* 스위치.
        # 실행 시간 대략: 1~5초(저장된 학습 로그·평가 JSONL·시뮬레이션 기록 읽기 및 요약 부트스트랩).
        CATALOG_CONDITION = "nominal"
        CATALOG_SPLIT = "val_v2"
        CATALOG_RUNS = None                # None이면 스캔된 모든 학습 실행, 부분 확인은 실행 이름 목록 지정
        CATALOG_OUT_SUBDIR = "catalog_16"
        CATALOG_BOOT = {"n_boot": 2000, "seed": 0}
        CATALOG_SIM_DIAG = {"near_radius": 2, "stuck_window": 15, "stuck_cells": 3.0, "gap_threshold": 0.10, "min_len": 3}

        SAVE_CATALOG_FIGURES = False       # True면 그림 PNG를 outputs/gen3/<CATALOG_OUT_SUBDIR>/figures/에 저장
        RERUN_CATALOG_FIGURES = False      # True면 기존 PNG를 무시하고 그림을 다시 그림
        SAVE_CATALOG_TABLES = False        # True면 7.1절 종합 요약표를 CSV로 저장

        CAT_OUT_ROOT = nbc.output_root(ROOT)
        CAT_LEARN_ROOTS = nbcat.find_learn_roots(CAT_OUT_ROOT)
        CAT_EVAL_FOLDERS = nbcat.find_eval_folders(CAT_OUT_ROOT)
        _all_runs = nbcat.scan_runs(CAT_LEARN_ROOTS)
        CAT_RUNS = [r for r in _all_runs if (CATALOG_RUNS is None or r.name in CATALOG_RUNS)]
        CAT_EV = nbcat.load_eval(CAT_EVAL_FOLDERS, condition=CATALOG_CONDITION, split=CATALOG_SPLIT)
        CAT_AMAPS = nbcat.analysis_maps(CAT_EV, CAT_RUNS)
        CAT_SMAPS = nbcat.selection_map_ids(CAT_EV, CAT_RUNS)
        CAT_SUMM = nbcat.summary_rows(CAT_EV, CAT_RUNS, n_boot=CATALOG_BOOT["n_boot"], seed=CATALOG_BOOT["seed"]) if CAT_AMAPS else []
        CAT_SIM_EP_KEY, CAT_SIM_RECS = nbcat.load_simulation_records(CAT_OUT_ROOT)
        CAT_SIM_DIAGS = [nbs.diagnose(_r, **CATALOG_SIM_DIAG) for _r in CAT_SIM_RECS] if CAT_SIM_RECS else []
        CAT_FIG_REL = f"{CATALOG_OUT_SUBDIR.strip('/')}/figures"
        _existing_pngs = sorted((CAT_OUT_ROOT / CAT_FIG_REL).glob("*.png")) if (CAT_OUT_ROOT / CAT_FIG_REL).is_dir() else []

        _scan_summary = [
            {"항목": "출력 뿌리", "값": CAT_OUT_ROOT.name},
            {"항목": "학습 출력 뿌리", "값": ", ".join(p.relative_to(CAT_OUT_ROOT).as_posix() for p in CAT_LEARN_ROOTS) or "(없음)"},
            {"항목": "스캔된 학습 실행", "값": f"{len(CAT_RUNS)}개 (체크포인트 {sum(len(r.checkpoints) for r in CAT_RUNS)}개)"},
            {"항목": "평가 폴더", "값": ", ".join(p.relative_to(CAT_OUT_ROOT).as_posix() for p in CAT_EVAL_FOLDERS) or "(없음)"},
            {"항목": "평가 조건 / 집합", "값": f"{CATALOG_CONDITION} / {CATALOG_SPLIT} (평가 유닛 {len(CAT_EV.units)}개)"},
            {"항목": "분석 지도 / 선택 지도", "값": f"{len(CAT_AMAPS)}장 / {len(CAT_SMAPS)}장 (선택용 지도 제외)"},
            {"항목": "저장된 시뮬레이션 기록", "값": f"{len(CAT_SIM_RECS)}개 모델 (에피소드 키 {CAT_SIM_EP_KEY or '-'})"},
            {"항목": "사전 생성된 그림 PNG", "값": f"{len(_existing_pngs)}장 ({CAT_FIG_REL}/)"},
        ]
        display(Markdown(nbc.table(_scan_summary, nowrap_first=True)))
        """),

        _role_md("cat-select-read", """
        **결과를 읽는 법.**
        - '스캔된 학습 실행'과 '분석 지도 / 선택 지도'가 0보다 크면 2~4절, 5.1절, 6.1절, 7.1절, 8.1절을 바로 실행할 수 있다.
        - 분석 지도는 기준선 `R1`이 평가된 지도에서 어떤 학습 실행이든 체크포인트 선택에 쓴 지도(`select/upd_*.jsonl`)를 제외한 집합이다.
        - '사전 생성된 그림 PNG'가 존재하면 `SAVE_CATALOG_FIGURES=False` 상태에서도 아래 시각화 셀이 저장된 이미지를 즉시 불러와 보여 준다.
        """),

        _role_md("nb13-sec2", f"""
        #### 1.2 정식 벤치마크·평가 실행 변수

        - 아래 변수는 5.2~5.4절의 독립 프로세스 평가 실행과 6.2~6.6절·7.2~7.4절의 정식 짝 비교·열화 사다리·2x2 일반화·목표 판정에 쓰인다.

        | 변수 | 무엇 | 바꿀 때 주의 |
        | :--- | :--- | :--- |
        | {_nw("`BASELINES`")} | 비학습 기준선 이름(R0, R0b, R0b-norm, R1, R2, R3, R1+AB) | 모두 같은 하네스·조건(F9) |
        | {_nw("`TRAINED`")} | `"scan"`(학습기 출력의 모든 실행), <br>`["run:<실행 이름>", "ckpt:<경로>"]`, 또는 `[]` | 실행 이름은 노트북 11(`01_train`)의 '실행 이름' |
        | {_nw("`TRAIN_OUT_ROOT`")} | 학습기 출력 뿌리<br>(`outputs/gen3` 아래 상대 이름, 기본 `learn`, 실제 규모 파일럿은 `real_scale_20261119/learn_pilot`) | `01_train`과 같은 값 |
        | {_nw("`EVAL_SET`")} | `val_v2`(기본, 선택용). `test_id`, `test_family`, `test_external`, `test_arena`는 `UNLOCK_RECORD`가 있을 때만 | 노트북은 동결 기록을 만들지 않는다 |
        | {_nw("`UNLOCK_RECORD`")} | 보류 집합용 FROZEN 기록 경로(기본 `None`). <br>7.2절 목표 판정표의 동결 여부도 이 값으로 정한다 | runbook 단계 4의 경로를 직접 입력(X5-04) |
        | {_nw("`ANALYSIS_SPLIT`")} | 평가 집합이 여럿 섞였을 때 6.2~7.3절에서 분석할 한 집합<br>(기본 `None` -> `EVAL_SET`) | 집합을 섞은 한 추정량은 만들지 않는다(X5-03) |
        | {_nw("`SUITE_DIR`, `MAX_MAPS`, `MAP_PROFILE`")} | 지도 스위트 위치(`None`이면 기본), 앞에서부터 쓸 지도 수, 지도 프로필 | 지도는 id 정렬 순서 |
        | {_nw("`N_ROBOTS`, `SPAWN_MODE`")} | 팀 크기, 배치(`random`/`clustered`) | 모든 모델 같은 값(F3) |
        | {_nw("`TARGET_SPEC`")} | 목표(P-min, P-robust), 2x2 배정, <br>기본 조건을 읽을 spec(프리셋 이름 또는 JSON 경로) | 사전등록과 같은 spec |
        | {_nw("`CONDITIONS`, `CUSTOM_CONDITIONS`")} | 평가 링크 조건 이름(`None`이면 spec의 `link.eval_conditions`), <br>사용자 정의 조건 | 이름은 `experiment/levels.py`의 사다리 |
        | {_nw("`NOMINAL`, `LADDER`")} | 열화 비의 분모 조건, 6.4절 사다리 곡선의 조건 순서 | |
        | {_nw("`HORIZON`, `SEEDS_PER_MAP`, `EVAL_SEED_BASE`")} | 지평(결정), 지도당 에피소드 시드 수와 시작 번호 | 바꾸면 새 평가 단위 |
        | {_nw("`REFERENCE`")} | 짝 비교의 분모(기본 R1) | G0 판정 뒤 사용자가 가장 강한 기준선으로 바꾼다 |
        | {_nw("`BOOTSTRAP`")} | 반복 수, 난수 시드, 유의 수준 | 확증은 10,000회, 탐색은 2,000회 |
        | {_nw("`LOAD_SCOPE`, `EXTRA_RESULT_FILES`")} | `"plan"`(이 계획의 단위만) 또는 `"all"`(결과 폴더 전부), 추가 JSONL | |
        | {_nw("`EXPECTED_COMMIT_GB`, `COMMIT_RESERVE_GB`")} | 평가 실행기 1개 예상 커밋(4.0 GB)과 예비분(3.0 GB) | `nbtools.train.preflight` 공용 점검 |
        | `GPU_BUSY_MIB`, `GPU_FOREIGN_MB_LIMIT`, <br>`CHECK_CPU_GATE`, `MAX_UNITS` | GPU 점유 한도, `cpu_gate` 사용 여부, 한 번에 돌릴 최대 단위 수 | |
        | {_nw("`FORCE_START_UNCHECKED`")} | 점검 "확인하지 못함"을 의도적으로 우회할지(기본 `False`) | 시작 기록에 `forced_unchecked`로 남음 |
        | {_nw("`ALLOW_MANIFEST_MISMATCH`")} | 학습 manifest 불일치 허용 여부(기본 `False`: 거부, F5) | 허용 시 5.4절에서 검증 불가로 표시 |
        | {_nw("`OUT_SUBDIR`, `WATCH`, `PHRASE_CHECK_FILE`")} | 출력 폴더, 감시 한도, 7.3절 금지 표현 검사 대상 파일 | 상대 이름만 |
        | {_nw("실행 스위치")} | `START_EVAL`, `WATCH_EVAL`, `RUN_STOP_EVAL`, `RERUN_COMPARE`, `SAVE_TABLES`, `SAVE_TABLES_OVERWRITE` | 모두 기본 `False` |
        """),

        _role_legacy_code("nb13-vars"),

        _role_md("nb13-sec2-read", """
        **결과를 읽는 법.**
        - 첫 표는 정식 벤치마크 평가 대상 모델이다. 학습 정책의 '정보 등급'과 '디코더'는 체크포인트 옆 `spec.json`에서 읽은 값이며, 없으면 '알 수 없음'으로 표시된다.
        - 둘째 표는 평가 링크 조건이다. '평가 가능'이 `아니오(I2)`인 조건은 Gen3Env에 정보 구조 I2가 없어 계획에서 제외된다(3물결).
        - 학습된 실행이 0개면 `01_train`에서 학습이 끝났는지, `TRAIN_OUT_ROOT`가 실제 학습 폴더(예: `real_scale_20261119/learn_pilot` 또는 `diag_d5_learn_20261124`)를 가리키는지 확인한다.
        """),

        # ------------------------------------------------------------------------------------ 2. 모델 카탈로그
        _role_md("cat-list-md", f"""
        ### 2. 모델 카탈로그

        #### 2.1 학습 실행 목록 및 지표 용어 해설

        - 3세대에서 학습한 모든 실행(`CAT_RUNS`)의 시드, 방법, 정보 등급, 완료 상태, 학습 예산, 파라미터 수, 선택 업데이트, 평가 유닛 수를 한 표로 모은다.

        | 용어 | 설명 |
        | :--- | :--- |
        | {_nw("`best.pt` / `last.pt`")} | 학습 중 선택 평가(`select/upd_*.jsonl`)에서 가장 낮은 D95를 낸 업데이트의 가중치(`best.pt`)와 최종 업데이트 가중치(`last.pt`) |
        | {_nw("같은 가중치")} | `best.pt`의 선택 업데이트와 최종 업데이트가 같으면 두 체크포인트는 동일한 가중치다 |
        | {_nw("분석 지도 / 선택 지도")} | `val_v2` 평가 지도에서 체크포인트 선택에 쓴 지도(3장)를 뺀 나머지(27장)가 분석 지도다 |
        | {_nw("D95 (RMST)")} | 팀 커버리지 95% 도달 결정 수(지평 1,200에서 도달하지 못하면 1,200으로 검열) |
        | {_nw("R1 / R1+AB 대비 비")} | 분석 지도에서 모델 평균 D95를 기준선 평균 D95로 나눈 값과 지도 가족 층화 부트스트랩 95% 구간(1 미만이면 기준선보다 빠름) |
        """),

        _role_code("cat-list", """
        # 이 셀이 하는 일: 스캔된 3세대 학습 실행 전체의 모델 카탈로그 표를 출력한다.
        # 바꿔도 되는 값: 1.1절의 CATALOG_RUNS, CATALOG_CONDITION, CATALOG_SPLIT.
        # 실행 시간 대략: 1초 미만.
        if not CAT_RUNS:
            display(Markdown("스캔된 3세대 학습 실행이 없다. `outputs/gen3/` 아래 학습 폴더(`model/` + `logs/`) 존재 여부를 확인한다."))
        else:
            display(Markdown(nbc.table(nbcat.catalog_rows(CAT_RUNS, CAT_EV), nowrap_first=True)))
        """),

        _role_md("cat-check-md", """
        #### 2.2 체크포인트 해시 명세 및 누락 검증

        - 각 실행의 `best.pt`·`last.pt` 파일 크기, SHA-256 앞 12자리, 동일 가중치 여부를 확인한다.
        - 상태 파일, `spec.json`, 용량 파일, `run_manifest.json`, 학습 지표 행 수, 선택 평가 횟수, 평가 완료 체크포인트 누락 여부를 함께 검증한다.
        """),

        _role_code("cat-check", """
        # 이 셀이 하는 일: 체크포인트별 파일 크기·SHA12 명세 표와 실행별 산출물 누락 검증 표를 보인다.
        # 바꿔도 되는 값: 1.1절의 CATALOG_RUNS.
        # 실행 시간 대략: 1~2초(체크포인트 SHA-256 계산).
        if not CAT_RUNS:
            print("표시할 학습 실행이 없다.")
        else:
            display(Markdown("**체크포인트 명세 및 무결성 해시**"))
            display(Markdown(nbc.table(nbcat.checkpoint_rows(CAT_RUNS), nowrap_first=True)))
            display(Markdown("**카탈로그 아티팩트 누락 검증**"))
            display(Markdown(nbc.table(nbcat.completeness_rows(CAT_RUNS, CAT_EV), nowrap_first=True)))
        """),

        _role_md("cat-list-read", """
        **결과를 읽는 법.**
        - 누락 검증 표의 모든 열이 `있음`·`예`이고 '평가 결과가 있는 체크포인트'에 `best.pt, last.pt`가 표시되면 3~8절 시각화에 필요한 자료가 완비된 상태다.
        - 체크포인트 명세 표에서 '같은 가중치' 열이 `같은 업데이트(같은 가중치)`인 실행(예: `s29` 업데이트 157)은 `best.pt`와 `last.pt`의 해시와 평가 결과가 동일하다.
        """),

        # ------------------------------------------------------------------------------------ 3. 모델별 카드
        _role_md("cat-cards-md", """
        ### 3. 모델별 카드 (Model Cards)

        - 스캔된 각 3세대 학습 실행마다 **모델 카드 표**(학습 설정·해시·파라미터·처리량·커버리지 변화)와 **학습 중 선택 평가 표**(업데이트별 선택 지도 D95)를 출력한다.
        - 평가 결과가 존재하는 체크포인트(`best.pt`, `last.pt`)마다 아래 두 종류의 시각화를 함께 표시한다:
          - **4패널 평가 시각화**: 분석 지도별 D95, 팀 커버리지 곡선(25~75% 띠), 지도 가족별 D95 평균, R1 대비 산점도
          - **1x3 시뮬레이션 장면 스냅샷**: 같은 대표 시드(`val_v2` 지도, 시드 0, 16대)의 실제 궤적·탐색률 곡선·통신 연결 성분 수(1·2세대 모델별 스냅샷 대응)
        """),

        _role_code("cat-cards", """
        # 이 셀이 하는 일: 각 3세대 학습 실행의 모델 카드 표, 선택 평가 표, 체크포인트별 4패널 평가 시각화와 시뮬레이션 1x3 장면 스냅샷을 출력한다.
        # 바꿔도 되는 값: 1.1절의 CATALOG_RUNS, SAVE_CATALOG_FIGURES, RERUN_CATALOG_FIGURES.
        # 실행 시간 대략: 저장 PNG 읽기 1~2초, 그림 새로 생성 시 체크포인트당 약 1~3초.
        def _sim_slug(s):
            return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(s)).strip("_")

        if not CAT_RUNS:
            display(Markdown("표시할 학습 실행이 없다."))
        else:
            for _idx, _run in enumerate(CAT_RUNS, 1):
                display(Markdown(f"### 3.{_idx} 모델 카드 #{_idx:02d}: `{_run.name}` ({_run.label()})"))
                display(Markdown(nbc.table(nbcat.card_rows(_run), nowrap_first=True)))
                _sel_rows = nbcat.selection_rows(_run)
                if _sel_rows:
                    display(Markdown("**학습 중 선택 평가 기록**"))
                    display(Markdown(nbc.table(_sel_rows, nowrap_first=True)))
                for _key in nbcat.checkpoint_keys(_run):
                    if _key not in CAT_EV.rows:
                        display(Markdown(f"- `{_key}`: 조건 `{CATALOG_CONDITION}` / 집합 `{CATALOG_SPLIT}` 평가 결과가 없다."))
                        continue
                    _mlab = nbcat.model_label(_key, CAT_RUNS)
                    _fname = nbcat.figure_name(_key, CAT_RUNS)
                    _rel = f"{CAT_FIG_REL}/{_fname}"
                    _st = nbcat.show_figure(
                        CAT_OUT_ROOT, _rel,
                        lambda k=_key: nbcat.model_card_figure(k, CAT_EV, CAT_RUNS),
                        save=SAVE_CATALOG_FIGURES, rerun=RERUN_CATALOG_FIGURES, display=display,
                    )
                    print(f"[{_mlab}] 평가 카드 그림 상태: {_st} ({_rel})")
                    _rec = nbcat.match_record_for_key(_key, CAT_SIM_RECS, CAT_RUNS) if CAT_SIM_RECS else None
                    if _rec is not None:
                        _rec_lab = _rec["meta"]["model"]["label"]
                        _srel = f"{CAT_FIG_REL}/sim_scene_{_sim_slug(_rec_lab)}.png"
                        _sst = nbcat.show_figure(
                            CAT_OUT_ROOT, _srel,
                            lambda r=_rec: nbs.scene_figure(r, nbs.diagnose(r, **CATALOG_SIM_DIAG)),
                            save=SAVE_CATALOG_FIGURES, rerun=RERUN_CATALOG_FIGURES, display=display,
                        )
                        print(f"[{_mlab}] 시뮬레이션 장면 스냅샷 상태: {_sst} ({_srel})")
        """),

        _role_md("cat-cards-read", """
        **결과를 읽는 법.**
        - 지도별 D95(좌상)와 산점도(우하)에서 빨간 점(학습 모델)이 회색선(`R1`)·초록선(`R1+AB`)보다 아래에 있으면 해당 지도에서 더 빠르게 95%에 도달한 것이다.
        - `X` 표시는 지평(1,200 결정) 내에 95%에 도달하지 못한 검열 에피소드이며, 가족별 막대(좌하) 위 `검열 N` 표기와 함께 확인한다.
        - 그림 상태가 `read`면 `outputs/gen3/catalog_16/figures/`에 저장된 PNG를 바로 읽은 것이고, `shown`이면 저장 없이 화면에만 그린 것이다.
        """),

        # ------------------------------------------------------------------------------------ 4. 학습 과정 비교
        _role_md("cat-train-md", """
        ### 4. 학습 과정 비교 및 에이전트 분석

        - 3세대 학습 실행들의 PPO 내부 지표, 선택 평가 추이, 그리고 동일 시드 시뮬레이션 기반 에이전트 조율·통신 진단을 함께 비교한다(1세대 4.1~4.5절 및 2세대 4.1~4.5절 구성 대응).
        - 구성:
          - **4.1 PPO 학습 곡선 비교**: 에피소드 보상, 학습 중 커버리지, 정책 엔트로피, 업데이트당 충돌, 근사 KL, 가치 손실(6패널)
          - **4.2 학습 구간별 동적 요약표**: 각 실행을 5개 업데이트 구간으로 나눈 평균 지표 표
          - **4.3 학습 중 선택 평가 추이**: 업데이트별 선택용 지도 D95 평균과 선택된 체크포인트(별표)
          - **4.4 시뮬레이션 기반 에이전트 조율·통신 진단 비교**: 동일 에피소드 재생 요약표, 목표 겹침·막힌 이동·고착·통신 단절·정보 격차 진단표, 나란히 비교 판 및 대표 진단 시계열 그림
        """),

        _role_code("cat-train-curves", """
        # 이 셀이 하는 일: 4.1 PPO 학습 과정 6패널 곡선을 저장 PNG에서 읽거나 그려 표시한다.
        # 바꿔도 되는 값: 1.1절의 CATALOG_RUNS, SAVE_CATALOG_FIGURES, RERUN_CATALOG_FIGURES.
        # 실행 시간 대략: 저장 PNG 읽기 1초 미만, 재생성 1~2초.
        if not CAT_RUNS:
            print("학습 곡선을 그릴 실행이 없다.")
        else:
            _rel = f"{CAT_FIG_REL}/training_curves.png"
            _st = nbcat.show_figure(
                CAT_OUT_ROOT, _rel, lambda: nbcat.training_curves_figure(CAT_RUNS),
                save=SAVE_CATALOG_FIGURES, rerun=RERUN_CATALOG_FIGURES, display=display,
            )
            print(f"[4.1 학습 곡선] 그림 상태: {_st} ({_rel})")
        """),

        _role_code("cat-train-intervals", """
        # 이 셀이 하는 일: 4.2 실행별 학습 5구간 동적 요약표(보상·커버리지·엔트로피·충돌·KL·손실)를 출력한다.
        # 바꿔도 되는 값: 1.1절의 CATALOG_RUNS.
        # 실행 시간 대략: 1초 미만.
        _irows = [row for _r in CAT_RUNS for row in nbcat.interval_rows(_r, bins=5)]
        if not _irows:
            print("구간 요약표를 만들 학습 지표가 없다.")
        else:
            display(Markdown("**4.2 학습 구간별 탐색·PPO 지표 요약표**"))
            display(Markdown(nbc.table(_irows, nowrap_first=True)))
        """),

        _role_code("cat-train-select", """
        # 이 셀이 하는 일: 4.3 업데이트별 학습 중 선택 평가(선택용 지도 D95 평균) 추이 그림을 표시한다.
        # 바꿔도 되는 값: 1.1절의 CATALOG_RUNS, SAVE_CATALOG_FIGURES, RERUN_CATALOG_FIGURES.
        # 실행 시간 대략: 저장 PNG 읽기 1초 미만, 재생성 1초.
        if not CAT_RUNS:
            print("선택 평가 곡선을 그릴 실행이 없다.")
        else:
            _rel = f"{CAT_FIG_REL}/selection_curve.png"
            _st = nbcat.show_figure(
                CAT_OUT_ROOT, _rel, lambda: nbcat.selection_curve_figure(CAT_RUNS),
                save=SAVE_CATALOG_FIGURES, rerun=RERUN_CATALOG_FIGURES, display=display,
            )
            print(f"[4.3 선택 평가 추이] 그림 상태: {_st} ({_rel})")
        """),

        _role_code("cat-sim-analysis", """
        # 이 셀이 하는 일: 4.4 저장된 시뮬레이션 재생 기록으로 에피소드 요약표, 에이전트 조율·통신 진단표, 나란히 비교 판과 진단 시계열 그림을 보인다.
        # 바꿔도 되는 값: 1.1절의 CATALOG_SIM_DIAG, SAVE_CATALOG_FIGURES, RERUN_CATALOG_FIGURES.
        # 실행 시간 대략: 저장 PNG 읽기 1~2초, 재생성 2~5초.
        def _sim_slug_4(s):
            return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(s)).strip("_")

        if not CAT_SIM_RECS:
            display(Markdown("저장된 3세대 시뮬레이션 재생 기록이 없다(`05_mockup` 4절에서 `RUN_PLAYBACK=True`로 생성)."))
        else:
            display(Markdown(f"**4.4 동일 시드 시뮬레이션 비교 및 에이전트 진단** (에피소드 키 `{CAT_SIM_EP_KEY}`, 모델 {len(CAT_SIM_RECS)}개)"))
            display(Markdown(f"*{nbs.SINGLE_EPISODE_NOTE}*"))
            display(Markdown(nbc.table(nbs.summary_rows(CAT_SIM_RECS), nowrap_first=True)))
            display(Markdown("**에이전트 조율·고착·통신 연결 진단 표**"))
            display(Markdown(nbc.table(nbs.diagnosis_rows(CAT_SIM_RECS, CAT_SIM_DIAGS), nowrap_first=True)))
            _key_recs = [r for r in CAT_SIM_RECS if r["meta"]["model"]["label"] in ("R1", "R1+AB")
                         or "ckpt" in r["meta"]["model"].get("kind", "") or "gen2:" in r["meta"]["model"].get("policy", "")]
            _brel = f"{CAT_FIG_REL}/sim_comparison_board.png"
            _bst = nbcat.show_figure(
                CAT_OUT_ROOT, _brel, lambda: nbs.comparison_board(_key_recs or CAT_SIM_RECS),
                save=SAVE_CATALOG_FIGURES, rerun=RERUN_CATALOG_FIGURES, display=display,
            )
            print(f"[4.4 나란히 비교 판] 그림 상태: {_bst} ({_brel})")
            for _rec, _dg in zip(CAT_SIM_RECS, CAT_SIM_DIAGS):
                _lab = _rec["meta"]["model"]["label"]
                if _lab not in ("R1", "R1+AB") and "gen2:" not in _rec["meta"]["model"].get("policy", ""):
                    continue
                _drel = f"{CAT_FIG_REL}/sim_diag_{_sim_slug_4(_lab)}.png"
                _dst = nbcat.show_figure(
                    CAT_OUT_ROOT, _drel, lambda r=_rec, d=_dg: nbs.diagnosis_figure(r, d),
                    save=SAVE_CATALOG_FIGURES, rerun=RERUN_CATALOG_FIGURES, display=display,
                )
                print(f"[4.4 진단 시계열: {_lab}] 그림 상태: {_dst} ({_drel})")
        """),

        _role_md("cat-train-read", """
        **결과를 읽는 법.**
        - 4.1절 6패널에서 옅은 선은 업데이트별 원 값, 굵은 선은 이동평균(창 9), 세로 점선은 `best.pt`가 선택된 업데이트다.
        - 4.2절 구간표로 초반·중반·후반의 엔트로피 감소, 근사 KL 안정성, 충돌 변화 추이를 시드별로 대조한다.
        - 4.3절 선택 평가 곡선의 별표는 `best.pt` 선택 시점이며, '검열 포함' 주석은 선택 지도 중 하나 이상이 지평(1,200)에 도달했음을 뜻한다.
        - 4.4절 시뮬레이션 비교 판과 진단 시계열은 같은 대표 지도·시드에서 기준선과 학습 모델의 궤적, 목표 겹침, 막힌 이동, 통신 성분 수, 정보 격차를 직접 대조하는 동작 진단 자료다.
        """),

        # ------------------------------------------------------------------------------------ 5. 공통 벤치마크 평가 실행 및 결과 적재
        _role_md("cat-inv-md", """
        ### 5. 공통 벤치마크 평가 실행 및 결과 적재

        #### 5.1 저장된 평가 데이터 인벤토리

        - 1.1절에서 스캔한 모든 평가 폴더(`outputs/gen3/**/results/units/`)의 모델·조건·집합·지도 수 현황을 먼저 확인한다.
        - 이미 평가가 완료된 조건·모델은 다시 돌릴 필요 없이 6~8절에서 바로 분석할 수 있다.
        """),

        _role_code("cat-inv", """
        # 이 셀이 하는 일: 저장된 평가 유닛 전체의 모델·조건·집합·지도 수·출처 폴더 인벤토리 표를 출력한다.
        # 바꿔도 되는 값: 1.1절의 CATALOG_CONDITION, CATALOG_SPLIT.
        # 실행 시간 대략: 1초 미만.
        _inv = nbcat.inventory_rows(CAT_EV, CAT_RUNS)
        if not _inv:
            print("저장된 평가 유닛이 없다. 아래 5.2~5.3절에서 평가를 시작한다.")
        else:
            display(Markdown(f"조건 `{CATALOG_CONDITION}` / 집합 `{CATALOG_SPLIT}`: 분석 지도 {len(CAT_AMAPS)}장, 선택용 지도 {len(CAT_SMAPS)}장"))
            display(Markdown(nbc.table(_inv, max_rows=80, nowrap_first=True)))
        """),

        _role_md("cat-inv-read", """
        **결과를 읽는 법.**
        - 인벤토리 표는 평가 폴더 전체의 모든 조건을 함께 보여 준다.
        - 추가 조건이나 새 학습 모델을 같은 프로토콜로 평가해야 할 때만 아래 5.2~5.4절을 실행한다.
        """),

        _role_md("nb13-sec3", """
        #### 5.2 평가 계획표 및 공정성 점검

        - 조건 x 모델 x 에피소드 시드가 하나의 **평가 단위**이고, 한 단위는 지정된 지도 전부를 돈다.
        - 단위 이름은 내용(모델 정체, 조건, 시드, 지도 목록, 팀, 지평, 배치)의 해시이므로 이미 끝난 단위는 다른 계획에서도 다시 돌리지 않는다.
        - 예상 시간은 **이미 끝난 단위의 실제 시간**이 있을 때만 계산하며, 없으면 `미정`으로 표시한다.
        - 보류 집합(`test_*`)은 동결 기록(`UNLOCK_RECORD`) 잠금 상태를 먼저 확인한다.
        """),

        _role_legacy_code("nb13-plan"),

        _role_md("nb13-sec3-read", """
        **결과를 읽는 법.**
        - '에피소드 총수'는 (조건 x 모델 x 시드) 단위 수에 지도 수를 곱한 값이고, '최대 결정 수'는 모든 에피소드가 지평까지 갈 때의 상한이다.
        - '남은 예상 시간'이 `미정`이면 그 모델의 완료 단위가 아직 없는 것이다(5.3절에서 `MAX_UNITS=1`로 한 단위를 돌려 처리량을 잰 뒤 다시 확인).
        - 학습 모델의 '예산 종류'(`ppo`, `bc_plus_ppo`, `bc_only`)와 '실제 총 환경 결정'은 `experiment.budget.effective_decisions(spec)` 값이다. `bc_only` 모델은 PPO 모델과 예산이 같은 비교가 아니다.
        - 공정성 표의 F3(같은 격자), F4(디코더), F5(정보 등급), F8(열화 일치 기준선), F9(기준선 동일 하네스), F10(보류 잠금)에 `오류`가 있으면 시작 전에 고친다.
        - '2x2' 경고는 학습 모델의 학습 프로필·규약이 6.5절 분류 배정과 달라 칸 해석에 주의가 필요함을 뜻한다.
        """),

        _role_md("nb13-sec4", """
        #### 5.3 평가 시작(독립 프로세스)과 진행 상태

        - 시작 셀은 계획을 `plans/<계획>.json`에 쓰고 `python scripts/gen3/run_benchmark.py --plan <계획>`을 독립 프로세스로 띄운다.
        - 실행기는 남은 단위를 차례로 돌리고, 단위마다 결과 파일(`results/units/<단위>.jsonl`)과 진행 파일을 쓴다. 한 번에 실행기 하나만 돈다(`results/run.lock`).
        - 시작 셀은 시작 잠금(`results/start.lock`)을 잡은 뒤 실행기 잠금과 최근 시작 기록의 살아 있는 pid를 다시 읽어, 셀을 다시 실행해도 같은 평가를 두 번 띄우지 않는다(`건너뜀: 이미 실행 중`).
        - 시작 전 점검은 노트북 11과 같은 공용 함수(`nbtools.train.preflight`, 용도 eval)이며 "확인하지 못함"이 있으면 시작하지 않는다.
        - 시작 함수(`start_eval`)는 셀과 별도로 점검 결과가 통과했는지, 용도가 평가인지, 15분 안의 것인지 다시 확인한다(오래되면 점검 셀을 다시 실행한다).
        - **멈춤**은 프로세스를 죽이지 않고 `results/STOP` 파일을 남겨 지금 단위가 끝난 뒤 멈추게 한다(결과 손실 없음). 다시 시작하면 남은 단위만 돈다.
        """),

        _role_legacy_code("nb13-start-check"),
        _role_legacy_code("nb13-start"),
        _role_legacy_code("nb13-status"),
        _role_legacy_code("nb13-watch"),
        _role_legacy_code("nb13-stop"),

        _role_md("nb13-sec4-read", """
        **결과를 읽는 법.**
        - `RUNNING`이고 '최근 갱신'이 계속 바뀌면 정상 진행 중이다. `COMPLETED`는 남은 단위를 모두 끝낸 상태다.
        - `COMPLETED_WITH_FAILURES`는 일부 단위가 실패한 상태이며 `results/units/<단위>.failed.json`에서 원인을 확인하고 재시작하면 실패 단위만 다시 시도한다.
        - `STOPPED`는 멈춤 요청에 따른 정상 중단, `중단(비정상 종료)`는 기록 없이 프로세스가 끝난 상태다. 어느 경우든 다시 시작하면 완료된 단위는 건너뛴다.
        - 실행기가 보류 집합 잠금으로 거부하면 표준 출력에 `BLOCKED`가 기록된다.
        """),

        _role_md("nb13-sec5", """
        #### 5.4 결과 적재와 무결성 검사

        - 정식 벤치마크 결과 JSONL을 한 줄씩 읽어 **얇은 행**(탐색률 궤적과 로봇별 배열 제외)으로 적재하며, 궤적을 버리기 전에 D95를 재계산해 대조하고 99% 시점을 구한다.
        - 메타데이터 키(`method_name`, `spec_sha256`, `info_class`, `decoder`, `params`, `training_seed`, `link_record` 등)가 없으면 기본값을 채우지 않고 '알 수 없음'으로 경고한다.
        - 무결성 검사에서 `오류`가 난 (arm, 조건)은 이후 정식 표에 `! 무결성 오류`로 표시되고, **6.3~6.4절·7.2~7.3절 계산에서 제외된다**(`FLAGGED`).
        - 실현 조건 기록(`conditions`)과 평가 조건 해시(`eval_condition_sha256`)를 대조해 조건이 다른 짝 비교를 차단한다.
        """),

        _role_legacy_code("nb13-load"),

        _role_md("nb13-sec5-read", """
        **결과를 읽는 법.**
        - '오류 없음'이면 6.2절 이후 정식 표와 비교를 진행한다.
        - '중복'은 같은 결과 파일이 두 번 읽힌 경우이며, '조건 불일치'·'조건 불일치(짝)'·'조건 불일치(평가 조건 해시)'는 같은 조건 안에서 환경·링크·지평 등이 달라 비교가 차단된 상태다.
        - [F5] 평가 집합이 여럿이면 집합별로 검사하며 한 집합의 오류는 그 집합만 막는다. '평가 조건 해시 방식 혼합'은 `legacy-raw`와 `lf-normalized-v1`이 섞인 경우다.
        - '실행 manifest 검증 불가'는 `ALLOW_MANIFEST_MISMATCH=True`로 허용 평가한 체크포인트 행이며 해당 비교는 탐색용이다.
        - '기준과 짝 비율'이 1보다 작으면 기준 모델의 일부 (지도, 시드)가 대상 arm에 빠져 있음을 뜻한다.
        """),

        # ------------------------------------------------------------------------------------ 6. 평가 결과 표와 비교 그림
        _role_md("cat-figs-md", """
        ### 6. 평가 결과 표와 비교 그림

        #### 6.1 카탈로그 모델별 비교 그림 6종

        - 1.1절에서 적재한 3세대 학습 체크포인트와 기준선(`R1`, `R1+AB` 등)의 분석 지도(선택 지도 제외) 성능을 6종 그림으로 나란히 비교한다(1세대 7절 및 2세대 6절 대응).
          - **그림 1 (Forest Plot)**: `R1`·`R1+AB` 대비 D95 평균 비와 가족 층화 부트스트랩 95% 구간
          - **그림 2 (가족별 히트맵)**: `factory`, `logistics`, `office`별 `R1` 대비 D95 비
          - **그림 3 (커버리지 겹쳐 보기)**: 모델별 분석 지도 중앙값 커버리지 곡선(실선 `best.pt`, 점선 `last.pt`)
          - **그림 4 (선택 대 분석 산점도)**: 체크포인트 선택용 지도 점수와 나머지 분석 지도 점수의 관계
          - **그림 5 (충돌·겹침 막대)**: 결정당 충돌 평균과 경로 겹침 비율 평균
          - **그림 6 (다목적 파레토 프런티어)**: 속도(D95) 대 안전성(충돌) 및 속도 대 탐색 효율(겹침 비율)
        """),

        _role_code("cat-figs", """
        # 이 셀이 하는 일: 6.1 카탈로그 모델별 비교 그림 6종을 저장 PNG에서 읽거나 그려 순차 표시한다.
        # 바꿔도 되는 값: 1.1절의 SAVE_CATALOG_FIGURES, RERUN_CATALOG_FIGURES.
        # 실행 시간 대략: 저장 PNG 읽기 1~2초, 재생성 3~6초.
        if not CAT_SUMM:
            display(Markdown("비교 그림을 그릴 카탈로그 평가 요약이 없다. 1.1절의 스캔 결과를 확인한다."))
        else:
            _specs = [
                ("그림 1. 기준선 대비 D95 비 (Forest Plot)", "forest.png", lambda: nbcat.forest_figure(CAT_SUMM)),
                ("그림 2. 지도 가족별 R1 대비 D95 비 (Heatmap)", "family_heat.png", lambda: nbcat.family_heat_figure(CAT_EV, CAT_RUNS)),
                ("그림 3. 모델별 커버리지 곡선 겹쳐 보기", "coverage_overlay.png", lambda: nbcat.coverage_overlay_figure(CAT_EV, CAT_RUNS)),
                ("그림 4. 선택용 지도 대 분석 지도 D95 산점도", "selection_vs_heldout.png", lambda: nbcat.selection_vs_heldout_figure(CAT_SUMM)),
                ("그림 5. 결정당 충돌 및 겹침 비율 비교", "collision_overlap.png", lambda: nbcat.collision_overlap_figure(CAT_SUMM)),
                ("그림 6. 다목적 파레토 프런티어 (속도 대 안전성·효율)", "pareto_efficiency.png", lambda: nbcat.pareto_efficiency_figure(CAT_SUMM)),
            ]
            for _title, _fname, _maker in _specs:
                display(Markdown(f"**{_title}**"))
                _rel = f"{CAT_FIG_REL}/{_fname}"
                _st = nbcat.show_figure(
                    CAT_OUT_ROOT, _rel, _maker,
                    save=SAVE_CATALOG_FIGURES, rerun=RERUN_CATALOG_FIGURES, display=display,
                )
                print(f"그림 상태: {_st} ({_rel})")
        """),

        _role_md("cat-figs-read", """
        **결과를 읽는 법.**
        - Forest Plot에서 1보다 왼쪽이면 기준선보다 빠름, 오른쪽이면 느림이며 가로 막대가 1을 가로지르면 95% 구간에서 구별되지 않는다.
        - 가족별 히트맵은 1 미만(초록)이 R1보다 빠른 영역, 1 초과(노랑·빨강)가 느린 영역이다.
        - 선택 대 분석 산점도에서 같은 선택 점수인데 분석 지도 점수가 크게 다르면 선택용 3장의 과적합·변동 가능성을 시사한다.
        """),

        _role_md("nb13-sec6", """
        #### 6.2 모델별 벤치마크 표 (정식 하네스 집계)

        - 조건마다 arm별 D95(RMST, 중앙값), 성공률, 검열 비율, 90%·99% 시점, 겹침 비율, 이동 거리, 충돌·거절, 통신 요약을 보인다.
        - 열 이름의 `↓`는 작을수록 좋음, `↑`는 클수록 좋음이다.
        - **정보 등급**과 **실행 때 교사 호출 여부**를 병기한다(F5): `heuristic_guided` arm의 이득은 안내 신호의 이득일 수 있으므로 `self` arm과 섞어 읽지 않는다.
        """),

        _role_legacy_code("nb13-table"),

        _role_md("nb13-sec6-read", """
        **결과를 읽는 법.**
        - 지평 1,200에서 검열한 D95 평균은 제한 평균 생존 시간(RMST)과 같다(U5). 검열 비율·성공률을 반드시 함께 읽는다.
        - 중앙값이 `-`이면 절반 이상이 검열된 상태다. 99% 시점은 환경이 목표 탐색률 0.95에서 종료하므로 보통 관측되지 않는다.
        - 이동 거리와 바이트는 같은 성능일 때의 비용이며 단독 우열 지표가 아니다. 교사 호출이 참인 arm은 6.6절 비용과 함께 본다.
        """),

        _role_md("nb13-sec7", """
        #### 6.3 짝 비교 (핵심)

        - 기준 모델(`REFERENCE`) 대비 같은 (지도, 에피소드 시드)의 짝으로 D95 **비**(모델/기준)와 **차이**(모델-기준), **층화 부트스트랩 95% 구간**(`metrics.paired_ratio_bootstrap`), **개선 확률**을 보인다.
        - 구간은 **완전 격자**(지도 집합, 배치 시드, 학습 시드, 칸별 개수 일치)일 때만 계산하며, 불완전하면 점추정만 보이고 `탐색용(확증 판정 불가): 짝 불완전`으로 표시한다.
        - 구간이 1(비) 또는 0(차이)을 포함하면 "구별되지 않음"으로 적는다. 결과 지문과 설정이 같으면 `cache/` 저장본을 읽는다.

        <div style="border:3px solid #a33; padding:10px; margin:6px 0;">
          <b>경고(검정력).</b> 학습 시드 5개, 지도 100개의 구별력은 학습 시드 사이 변동에 크게 좌우된다(감사 X4b 5절 합성 조건부 추정: 시드효과 표준편차 0.05면 98%, 0.15면 44%). <b>실제 실험의 검정력 보장이 아니다.</b>
        </div>
        """),

        _role_legacy_code("nb13-compare"),

        _role_md("nb13-sec7-read", """
        **결과를 읽는 법.**
        - D95 비가 1 미만이면 모델이 기준보다 빠르다. 구간 전체가 1 아래면 `기준보다 작음(개선 쪽)`, 1을 포함하면 `구별되지 않음`, 전체가 1 위면 `기준보다 큼(악화 쪽)`이다.
        - Forest plot 색은 정보 등급(`self` 파랑, `heuristic_guided` 주황, `train_privileged` 초록, 둘 다 보라)이며, 지도별 산점도에서 대각선 아래가 개선이다.
        - 여러 arm 중 가장 좋은 것을 이 표로 고르면 그 구간은 확증 구간이 아니다(7.2절 참조).
        """),

        _role_md("nb13-sec8", """
        #### 6.4 열화 사다리와 규약 변형

        - arm마다 **열화 비** `D95(조건) / D95(명목) - 1`을 같은 (지도, 시드, 학습 시드) 짝으로 계산하고 구간을 붙인다(0이면 열화 없음, 클수록 악화).
        - **절대 RMST와 성공률을 함께 표시**하며, 명목에서 기준보다 나쁜 arm은 열화 비가 작아도 '주의' 열로 경고한다.
        - 아래에 같은 프로필(`wifi5_office`)의 규약 변형(`e2e`, `fragment`, `hop`, `unreliable`)별 표를 함께 보인다.
        """),

        _role_legacy_code("nb13-ladder"),

        _role_md("nb13-sec8-read", """
        **결과를 읽는 법.**
        - 열화 비 0.20은 해당 조건에서 D95가 명목보다 20% 길다는 뜻이다.
        - 두 열화 비의 차이에 대한 구간은 7.2절에서 **공동 재표집**(`metrics.degradation_ratio_bootstrap`)으로 계산한다.
        - 열화가 심한 조건에서는 검열이 늘어 D95가 지평(1,200)에 몰리므로 열화 비가 상한에 눌린다. 성공률 열을 함께 확인한다.
        """),

        _role_md("nb13-sec9", """
        #### 6.5 일반화 2x2

        - 각 평가 조건을 `experiment.levels.classify_condition`으로 학습 분포 기준 네 칸(`seen_seen`, `seen_unseen_protocol`, `unseen_profile_seen_protocol`, `unseen_both`)으로 분류한다.
        - 배정은 `TARGET_SPEC`의 실제 학습 분포(`training_distribution_of`) 기준이며, 같은 짝을 여러 번 쓰는 조건들은 합치지 않고 조건별로 따로 센다.
        """),

        _role_legacy_code("nb13-grid"),

        _role_md("nb13-sec9-read", """
        **결과를 읽는 법.**
        - `seen_seen`에서만 개선되고 `unseen_*`에서 구별되지 않거나 악화하면 이득이 학습 분포 안에 한정된 것이다.
        - 비학습 기준선은 학습 분포가 없으므로 칸 이름은 "학습 arm 기준으로 어느 칸인가"를 뜻한다.
        - 링크는 합성 모형이므로 '링크 일반화'는 합성 프로필 사이의 일반화를 의미한다.
        """),

        _role_md("nb13-sec10", """
        #### 6.6 용량표와 비용

        - arm별 학습 가능 파라미터 수, B0 대비 용량 비(F6: 2배 초과 차이 시 경고), 결정당 추론 시간, 실행 시 교사 호출 여부, 학습 처리량(`capacity.json`), 평가 에피소드 시간을 모은다.
        """),

        _role_legacy_code("nb13-capacity"),

        _role_md("nb13-sec10-read", """
        **결과를 읽는 법.**
        - 비학습 기준선은 파라미터가 0이고 '결정당 추론'은 계획기 자체의 실행 시간이다.
        - 교사 호출이 참인 arm(M2a, M2b)은 추론 시간에 R1 계산 비용이 포함된다.
        - 'B0 대비 비'가 2를 넘거나 0.5 미만이면 구조 비교 전에 용량을 맞추는 것이 원칙이다(F6).
        """),

        # ------------------------------------------------------------------------------------ 7. 종합 판정·순위표 및 내보내기
        _role_md("cat-rank-md", """
        ### 7. 종합 판정·순위표 및 내보내기

        #### 7.1 카탈로그 종합 시각 순위표·요약표 및 CSV 내보내기

        - 1.1절에서 스캔한 3세대 기준선과 학습 체크포인트의 분석 지도(27장) 종합 시각 순위표 대시보드(D95 순위 막대 + 다중 지표 정규화 히트맵)와 요약표를 출력한다(1세대 8절·2세대 7절 대응).
        - `SAVE_CATALOG_TABLES=True`일 때 `outputs/gen3/<CATALOG_OUT_SUBDIR>/summary.csv`로 엑셀 호환 UTF-8(BOM) CSV를 저장한다.
        """),

        _role_code("cat-rank", """
        # 이 셀이 하는 일: 7.1 다중 지표 시각 순위표 대시보드와 카탈로그 종합 요약표를 출력하고, SAVE_CATALOG_TABLES=True일 때만 CSV로 내보낸다.
        # 바꿔도 되는 값: 1.1절의 SAVE_CATALOG_FIGURES, RERUN_CATALOG_FIGURES, SAVE_CATALOG_TABLES, CATALOG_OUT_SUBDIR.
        # 실행 시간 대략: 저장 PNG 읽기 1초 미만, 재생성 1~2초.
        if not CAT_SUMM:
            display(Markdown("표시할 카탈로그 종합 요약표가 없다."))
        else:
            _rrel = f"{CAT_FIG_REL}/ranking_dashboard.png"
            _rst = nbcat.show_figure(
                CAT_OUT_ROOT, _rrel, lambda: nbcat.ranking_dashboard_figure(CAT_SUMM),
                save=SAVE_CATALOG_FIGURES, rerun=RERUN_CATALOG_FIGURES, display=display,
            )
            print(f"[7.1 종합 시각 순위표] 그림 상태: {_rst} ({_rrel})")
            _trows = nbcat.summary_table_rows(CAT_SUMM)
            display(Markdown(nbc.table(_trows, nowrap_first=True)))
            _csv_path = CAT_OUT_ROOT / CATALOG_OUT_SUBDIR / "summary.csv"
            if SAVE_CATALOG_TABLES:
                _csv_path.parent.mkdir(parents=True, exist_ok=True)
                nbcat.write_csv(_csv_path, _trows)
                print("CSV 저장 완료:", _csv_path.relative_to(ROOT).as_posix())
            else:
                print("SAVE_CATALOG_TABLES=False: 저장하지 않았다. 저장 예정 경로:", _csv_path.relative_to(ROOT).as_posix())
        """),

        _role_md("cat-rank-read", """
        **결과를 읽는 법.**
        - 표의 D95 평균·중앙값·검열·충돌·겹침은 모두 선택용 지도를 제외한 분석 지도 기준이며, 마지막 열 '선택 지도 D95 평균'은 체크포인트 선택에 쓰인 지도의 하네스 평가 평균이다.
        - 모든 수치는 시드 1개·검증 집합(`val_v2`) 기반의 탐색적 요약이며 사전등록 확증 수치가 아니다.
        """),

        _role_md("nb13-sec11", """
        #### 7.2 성능 목표 판정표 (동결 전에는 "미동결: 참고용")

        - `TARGET_SPEC`의 `targets`(P-min 기본 10%, P-robust 기본 15%)를 읽어 자동 계산한다. **동결 기록이 없거나 `targets.status != "frozen"`이면 모든 줄에 "미동결: 참고용"이 붙는다.**
        - **P-min**: 명목 조건에서 기준 대비 D95 RMST 상대 단축(`1 - 비`)이 목표 이상이고 짝 차이 구간이 0 밖이면 `성립`.
        - **P-robust**: `legacy_rate100`과 `legacy_loss30`에서 상대 열화 감소가 목표 이상이고 공동 재표집 구간(`nbb.robust_all`)이 0 밖이며 명목 비열등을 만족하면 `성립`.
        - 무결성 오류, 짝 불완전, 조건 검증 불가인 줄은 '판정 불가(이유)'로 막힌다.
        """),

        _role_legacy_code("nb13-targets"),

        _role_md("nb13-sec11-read", """
        **결과를 읽는 법.**
        - '표지'가 `미동결: 참고용`이면 개발 중 방향을 보는 참고이며 성능 주장의 근거가 아니다.
        - G1은 여러 arm 중 후보를 고르는 게이트이므로 여기서 `성립`이 나와도 탐색 결과이며, 확증은 동결 뒤 보류 집합에서 주가설 하나만 평가한다.
        """),

        _role_md("nb13-sec12", """
        #### 7.3 TMC 근거 현황 (자동 판정 없음)

        - 기여 후보(CA: 후보 구조화·안내 학습 정책, CB: 통신 교환·재동기화 설계, CE: 평가 프로토콜·기준선 감사)별 필요 증거와 확보 상태(없음/부분/있음)를 입력 데이터에서만 계산한다.
        - **기여 입증 판정이나 원고 문장 초안은 만들지 않으며**, 아래 금지 표현 검사는 `PHRASE_CHECK_FILE`에서 금지 표현을 찾기만 한다.
        """),

        _role_legacy_code("nb13-claims"),

        _role_md("nb13-sec12-read", """
        **결과를 읽는 법.**
        - '확보 상태'는 해당 증거 결과가 있고 구간이 귀무값 밖인지 여부만 뜻하며, `있음`이 많아도 기여 성립을 자동 판정하지 않는다.
        - 무결성 오류가 있는 (arm, 조건)과 불완전한 짝 비교는 계산에서 제외된다.
        """),

        _role_md("nb13-sec13", """
        #### 7.4 정식 표·벡터 PDF 내보내기

        - `SAVE_TABLES=True`면 정식 표를 CSV(UTF-8 BOM)·마크다운으로, 그림을 **벡터 PDF**(영문 라벨, 세리프 8~9 pt, 글꼴 내장 형식 42)로 `OUT_DIR/exports/`에 저장한다.
        - 같은 이름 파일은 `SAVE_TABLES_OVERWRITE=True`일 때만 덮어쓴다.
        """),

        _role_legacy_code("nb13-export"),

        _role_md("nb13-sec13-read", """
        **결과를 읽는 법.**
        - 파일 이름 앞의 번호(`t06`, `fig07` 등)는 정식 하네스 내보내기 규약을 유지한다.
        - 마크다운 표 머리에는 합성 링크 고지가 포함되며, 새 평가 단위가 끝나면 덮어쓰기를 켜고 다시 저장한다.
        """),

        # ------------------------------------------------------------------------------------ 8. 결과 해석 및 후속 확인
        _role_md("cat-notes-md", """
        ### 8. 결과 해석 및 후속 확인

        #### 8.1 카탈로그 수치 요약 및 탐색적 한계

        - 1.1절과 7.1절에서 계산된 분석 지도 성능을 원인 추정 없이 사실 그대로 문장으로 옮기고, 탐색 단계의 해석 한계를 함께 표시한다.
        """),

        _role_code("cat-notes", r"""
        # 이 셀이 하는 일: 8.1 계산된 카탈로그 성능의 사실 서술 요약과 탐색적 한계 표를 출력한다.
        # 바꿔도 되는 값: 없음(1.1절의 CAT_SUMM 사용).
        # 실행 시간 대략: 1초 미만.
        _notes = nbcat.descriptive_notes(CAT_SUMM) if CAT_SUMM else []
        if not _notes:
            display(Markdown("요약할 카탈로그 평가 결과가 없다."))
        else:
            display(Markdown("**계산 값 기준 요약 (원인 추정 없음)**\n" + "\n".join(f"- {x}" for x in _notes)))
        _limits = [
            {"항목": "에피소드 시드", "내용": "현재 카탈로그 평가 결과는 지도당 에피소드 시드 1개 기준의 탐색적 측정이다"},
            {"항목": "선택 지도 분리", "내용": "체크포인트 선택에 쓴 지도(3장)를 제외한 분석 지도(27장)로 집계했으나 검증 집합(val_v2) 내부다"},
            {"항목": "동결·확증", "내용": "성능 주장은 사전등록·FROZEN 동결 기록 후 보류 집합(test_*) 1회 평가로만 확정한다"},
            {"항목": "합성 링크", "내용": "모든 통신 지표와 D95는 실측 보정되지 않은 합성 링크 모형 위의 값이다"},
        ]
        display(Markdown(nbc.table(_limits, nowrap_first=True)))
        """),

        _role_md("cat-notes-read", """
        **결과를 읽는 법.**
        - 위 문장은 분석 지도에서 관찰된 D95 평균·검열·R1 대비 비 구간만 사실대로 정리한다.
        - 학습 시드 변동, 검열 지도 원인, 설계 변경 판단은 아래 8.2절의 절차와 개별 진단 보고서를 함께 확인한다.
        """),

        _role_md("nb13-sec14", """
        #### 8.2 다음 단계 및 해석 주의사항

        1. **G0(기준선 감사):** 기준 `R1`로 R0, R2, R3의 짝 비교를 확인하고, 구간이 1 아래인 더 강한 기준선이 있으면 검증 집합에서 `REFERENCE`를 바꾼다.
        2. **G1(방법 선정):** 학습 arm의 명목 짝 비교와 원인 대조 쌍을 확인한다(선택에 쓴 구간은 확증 구간이 아니다).
        3. **동결(사용자만):** 주가설, 기준선, 목표, 판정 규칙, 시드·지도 수를 사전등록 문서에 적고 FROZEN 기록을 만든다.
        4. **확증:** 동결 기록을 `UNLOCK_RECORD`에 넣고 `EVAL_SET`을 보류 집합으로 바꿔 한 번 평가한다.
        """),

        _role_legacy_code("nb13-next"),

        _role_md("nb13-sec14-read", """
        **결과를 읽는 법.**
        - 위 표는 결과를 원고로 옮기기 전에 다시 확인할 핵심 주의 항목이다.
        - 원고 문장은 7.3절의 금지 표현 검사를 거친다.
        """),

        # ------------------------------------------------------------------------------------ 9. 통신 규약 연구 결과 (P1, S1)
        _role_md("study-sec9", f"""
        ### 9. 통신 규약 연구 결과 (P1, S1)

        - 이 절은 지도 공유 규약 연구의 두 단계 결과를 저장된 파일에서 읽어 표와 그림으로 보인다.
            - P1: 지도 공유 규약 구현과 평가(Gen.3.6)
            - S1: 현실 통신 프로필 재평가(S1a)와 원인을 가르는 실험 E0(S1b)
        - 새 시뮬레이션을 실행하지 않는다.
        - G1-S, G1-N, E0 가설 판정은 판정기가 저장한 출력을 그대로 보이며 이 노트북에서 다시 계산하지 않는다.
        - 모든 수치는 개발 세트의 값이고 봉인된 시험 집합(`test_*`)은 열지 않았다.
            - P1과 S1a: `val_v2` 30장
            - E0: `train_v2` 앞 18장
        - 링크는 측정으로 보정하지 않은 합성 링크다.
        - 근거 문서
            - P1: `docs/research/proposal/20261201_p1_protocol_results.md`
            - S1: `docs/research/proposal/20261201_s1_results.md`, 사전등록 `docs/research/proposal/20261201_s1_prereg.md` v3

        #### 9.1 용어

        | 표기 | 코드 이름 | 뜻 |
        | :--- | :--- | :--- |
        | {_nw("현행 방식")} | `all_pairs`<br>(`e2e_message_arq`, compact 인코딩) | 같은 연결 성분 안의 모든 로봇 쌍에 지도 변화분을 따로 보내는 기존 공유 방식이다.<br>이 절의 모든 비의 분모다. |
        | {_nw("TCP형 전송")} | `tcp_like` | TCP의 재전송 시간 계산(RFC 6298)과 혼잡 제어(RFC 5681)를 시뮬레이터 안에서 모사한 전송 규약이다.<br>실제 TCP 구현이 아니다. |
        | {_nw("DDS형 전송")} | `dds_reliable_like` | DDS 신뢰 전달(하트비트, ACKNACK, 이력과 수명, 늦게 합류한 쪽에 재전송)을 모사한 전송 규약이다. |
        | {_nw("이웃 중계")} | `neighbor_relay` | 지도 변화분을 1홉 이웃에게만 보내고 받은 이웃이 다시 전하는 공유 정책이다. |
        | {_nw("이웃 중계+묶음 상한")} | `neighbor_relay_cap` | 이웃 중계에 메시지당 칸 수 상한(400칸)을 더한다. |
        | {_nw("이웃 중계+중복 억제")} | `neighbor_relay_dedup` | 묶음 상한에 이웃이 이미 아는 칸과 다른 이웃이 직접 전할 칸(삼각 억제)의 억제를 더한다. |
        | {_nw("이웃 중계+근접 우선")} | `neighbor_relay_prio` | 중복 억제에 이웃 위치 근처 40칸 우선을 더한다.<br>P1의 사전 지정 제안이다. |
        | {_nw("이웃 중계+비트맵 요약")} | `neighbor_relay_sync` | 근접 우선에 아는 칸 비트맵 요약 교환을 더한다. |
        | {_nw("이웃 중계+영역 요약")} | `neighbor_relay_syncb` | 근접 우선에 16x16 칸 영역 요약 교환(20결정 주기)을 더한다.<br>S2와 S3의 주 제안 계열이다. |
        | {_nw("이상 링크 참조")} | `legacy_ideal` | 1e6 bit/s, 반경 20 m, 무작위 프레임 손실 0인 링크에서 현행 방식을 돌린 참조다. |
        | {_nw("D95")} | `d95_mean` | 팀이 자유 공간의 95%를 아는 시점(팀 결정 수)이다.<br>작을수록 빠르다. |
        | {_nw("기준 대비 비")} | - | 지도별 D95 비(대상 / 기준)의 평균과 지도 계열 안에서 지도를 복원 추출한 부트스트랩 95% 구간이다.<br>1 미만이면 기준보다 빠르다. |
        | {_nw("R1, R1+AB")} | `r1_local_window` | R1은 로컬 창 frontier 휴리스틱(로컬 창 점수, 최근접 frontier 아님)이다.<br>R1+AB는 R1에 규칙 A(목표 양보)와 B(통로 우선권)를 붙인 정책이다.<br>두 정책 합산은 지도별로 두 정책의 값을 평균한 것이다. |
        | {_nw("rate1e4, rate1e5, loss30, nominal")} | 링크 프로필 | P1의 열화 사다리 조건이다.<br>rate1e4는 1e4 bit/s(주 조건), rate1e5는 1e5 bit/s, loss30은 1e6 bit/s에 프레임 손실 0.30, nominal은 보통 Wi-Fi 링크다. |
        | {_nw("현실 프로필")} | `sub_ghz_lowrate`, `cluttered_degraded`,<br>`wifi24_office`, `wifi5_office` | 반송파, 대역폭, 속도 표, 경로 손실, 벽 감쇠, 그늘 페이딩을 가진 S1의 링크 프로필이다.<br>`sub_ghz_lowrate`(서브 GHz 저속)만 실행 전 산술로 용량 제한 조건에 지정됐다. |
        """),

        _role_md("study-p1-md", """
        #### 9.2 P1 주 조건 결과 (rate1e4, compact 인코딩)

        - P1 분석기(`scripts/gen3/benchmark_p1_analysis.py`)가 저장한 요약 `results_summary.json`을 읽는다.
        - 표는 팔마다 두 정책 합산의 D95, 현행 방식 대비 비와 95% 구간, 더 빠른 지도와 느린 지도 수, 검열, 전달 비율, 생성 바이트를 보인다.
        - 그림은 현행 방식을 뺀 팔의 비와 구간이다.
            - 초록: 구간 전체가 1 미만(현행 방식보다 빠름)
            - 빨강: 구간 전체가 1 초과(현행 방식보다 느림)
            - 회색: 구간이 1을 포함(구별되지 않음)
        - 결과 위치는 `P1_EVAL_REL`(`outputs/gen3` 아래 상대 경로)로 바꿀 수 있다.
        """),

        _role_code("study-p1", """
        # 이 셀이 하는 일: 저장된 P1 분석 요약(시드 0과 시드 0, 1, 2 합산)을 읽어 주 조건 팔별 표와 비 그림을 보인다(계산·저장 없음).
        # 바꿔도 되는 값: P1_EVAL_REL, P1_POLICIES
        # 실행 시간 대략: 1~2초
        from sim2d_gen3.nbtools import studies as nbst

        P1_EVAL_REL = nbst.P1_EVAL_REL          # outputs/gen3 아래 P1 평가 결과 폴더
        P1_POLICIES = ["pooled"]                # 표에 보일 정책: "pooled"(두 정책 합산), "r1", "r1ab"

        P1_SUMMARIES = nbst.load_p1_summaries(ROOT, P1_EVAL_REL)
        _p1 = P1_SUMMARIES.get("시드 0")
        if not _p1:
            display(Markdown(f"저장된 P1 분석 요약이 없다(`outputs/gen3/{P1_EVAL_REL}/analysis_p1/results_summary.json`). 결과 문서를 확인한다."))
        else:
            display(Markdown("**표 9.2-1. P1 주 조건 팔별 결과(시드 0, 기준 = 현행 방식)**"))
            display(Markdown(nbc.table(nbst.p1_main_rows(_p1, P1_POLICIES), nowrap_first=True)))
            _fig = nbst.p1_ratio_figure(_p1, "그림 9.2-1. P1 주 조건: 현행 방식 대비 D95 비(시드 0, 두 정책 합산)")
            display(_fig)
            display(Markdown("**표 9.2-2. 팔과 평가 조건 이름**"))
            display(Markdown(nbc.table(nbst.p1_conditions(_p1), nowrap_first=True)))
        """),

        _role_md("study-p1-read", """
        **결과 해석**
        - '기준 대비 비'가 1보다 작고 95% 구간의 위끝도 1보다 작으면 그 팔은 현행 방식보다 D95가 짧다고 구별된 것이다.
        - P1 결과 문서는 이 조건에서 이웃 중계에 묶음 상한, 중복 억제, 근접 우선을 더한 팔들이 현행 방식보다 빨랐다고 보고한다.
            - 이웃 중계+중복 억제 0.814 [0.768, 0.864], 이웃 중계+근접 우선 0.810 [0.762, 0.862], 이웃 중계+영역 요약 0.784 [0.732, 0.843](시드 0)
            - 이상 링크 참조는 0.783 [0.731, 0.838]이다.
        - TCP형 전송과 DDS형 전송은 이 조건에서 구간이 1을 포함해 현행 방식과 구별되지 않았다.
        - '전달 %'와 '생성 MB'는 같은 조건의 통신 비용이므로 D95와 함께 읽는다.
        """),

        _role_md("study-p1-seeds-md", """
        #### 9.3 P1 시드 재현과 보조 프로필

        - 시드 0, 1, 2를 합친 요약(`analysis_p1_seeds012`)에서 세 제안 팔의 정책별 결과를 보인다.
        - 보조 프로필(rate1e5, loss30, nominal)에서 현행 방식, TCP형 전송, DDS형 전송, 사전 지정 제안(이웃 중계+근접 우선)의 두 정책 합산 결과를 보인다.
        """),

        _role_code("study-p1-seeds", """
        # 이 셀이 하는 일: 저장된 P1 요약에서 시드 0, 1, 2 합산 표와 보조 프로필 표를 보인다(계산·저장 없음).
        # 바꿔도 되는 값: 없음(9.2절의 P1_SUMMARIES 사용)
        # 실행 시간 대략: 1초
        _p1s = P1_SUMMARIES.get("시드 0, 1, 2 합산")
        if not _p1s:
            display(Markdown("저장된 시드 0, 1, 2 합산 요약이 없다."))
        else:
            display(Markdown("**표 9.3-1. 시드 0, 1, 2 합산(정책별과 두 정책 합산)**"))
            display(Markdown(nbc.table(nbst.p1_main_rows(_p1s, ["r1", "r1ab", "pooled"]), nowrap_first=True)))
        _aux = nbst.p1_aux_rows(P1_SUMMARIES.get("시드 0"))
        display(Markdown("**표 9.3-2. 보조 프로필(시드 0, 두 정책 합산, 기준 = 같은 프로필의 현행 방식)**"))
        display(Markdown(nbc.table(_aux, nowrap_first=True) if _aux else "저장된 보조 프로필 요약이 없다."))
        """),

        _role_md("study-p1-seeds-read", """
        **결과 해석**
        - 세 시드 합산에서 이웃 중계+중복 억제는 0.839 [0.809, 0.870], 이웃 중계+영역 요약은 0.790 [0.759, 0.825]로 현행 방식보다 빠른 방향이 유지됐다.
        - 이웃 중계+근접 우선은 시드 1의 R1 한 에피소드(`synthetic_logistics__n016_b220001`)가 지평 1200까지 95%에 도달하지 못해 합산 구간이 넓다.
            - P1 결과 문서의 진단은 공유 지도의 불일치가 아니라 규칙을 끈 R1의 목표와 이동 교착이다.
        - 보조 프로필에서 rate1e5와 nominal은 링크가 이미 이상 링크 수준이라 팔 사이 차이가 작다.
        - loss30에서는 혼잡 제어가 있는 TCP형 전송의 이득이 컸다(문서 값 0.836 [0.778, 0.901]).
        """),

        _role_md("study-s1-md", """
        #### 9.4 S1a 판정: G1-S와 G1-N

        - S1 판정기(`scripts/gen3/benchmark_s1_queue.py analyze`)가 저장한 `outputs/gen3/s1_20261201/analysis/report.json`을 읽는다.
        - G1-S(우위): 실행 전 산술로 지정한 용량 제한 프로필(`sub_ghz_lowrate`)에서 제안(이웃 중계+근접 우선)이 현행 방식, TCP형 전송, DDS형 전송 세 기준선 모두보다 5% 이상 빠른지(비의 95% 구간 위끝 < 0.95, 두 정책 합산) 본다.
        - G1-N(음의 기여 없음): 4개 프로필 x 정책 2개 x 기준선 3종 = 24칸 모두에서 비의 95% 구간 위끝 < 1.05(5% 한계 비열등)이고 칸마다 제안만 검열된 쌍이 1 이하인지 본다.
        - 표의 '판정기 표시'와 '칸 판정'은 판정기 출력 문구 그대로다.
        """),

        _role_code("study-s1", """
        # 이 셀이 하는 일: 저장된 S1 판정기 원문을 읽어 판정 요약, G1-S 표, G1-N 24칸 표를 보인다(재계산·저장 없음).
        # 바꿔도 되는 값: S1_REPORT_REL
        # 실행 시간 대략: 1초
        S1_REPORT_REL = nbst.S1_REPORT_REL     # outputs/gen3 아래 S1 판정기 원문
        S1_REPORT = nbst.load_s1_report(ROOT, S1_REPORT_REL)
        if not S1_REPORT:
            display(Markdown(f"저장된 S1 판정기 원문이 없다(`outputs/gen3/{S1_REPORT_REL}`)."))
        else:
            display(Markdown("**표 9.4-1. 판정기 상태와 요약**"))
            display(Markdown(nbc.table(nbst.s1_status_rows(S1_REPORT), nowrap_first=True)))
            display(Markdown("**표 9.4-2. G1-S(사전 지정 `sub_ghz_lowrate`, 두 정책 합산)**"))
            display(Markdown(nbc.table(nbst.s1_g1s_rows(S1_REPORT), nowrap_first=True)))
            display(Markdown("**표 9.4-3. G1-N(프로필 x 정책 x 기준선, 5% 한계)**"))
            display(Markdown(nbc.table(nbst.s1_g1n_rows(S1_REPORT), nowrap_first=True)))
        """),

        _role_md("study-s1-read", """
        **결과 해석**
        - 판정 요약 줄은 사전등록대로 G1-S와 G1-N을 한 줄로 함께 보인다.
        - G1-S는 세 기준선 모두에서 '5% 이상 빠름'일 때만 통과다.
            - 현행 방식 대비는 이 조건을 충족했고, TCP형 전송과 DDS형 전송 대비는 구간이 0.95와 1.00을 걸쳐 '미결'로 표시됐다.
            - '미결'은 정밀도 부족일 수 있으며 사전등록 4.8절에 따라 이 판정을 다시 내리지 않는다.
        - G1-N에서 '미입증' 칸은 열세의 증거가 아니라 판단할 정밀도가 모자란 칸이며 S3의 재확인 목록으로 넘어간다.
        - 다음 단계는 사전등록 4.8절과 5.5절의 규칙을 따르며 S1 결과 문서 8절에 정리되어 있다.
        """),

        _role_md("study-s1-more-md", f"""
        #### 9.5 S1 기술 통계와 E0 가설 판정

        - 기술 통계는 판정에 쓰지 않는다.
            - H는 현행 방식 D95를 이상 링크 참조 D95로 나눈 여유 비다.
            - 전파 점유율, 평균 지연, 전달 비율, 평균 성분 수는 현행 방식 팔의 통신 상태다.
        - E0는 손실 조건(loss30)에서 전송 설정을 하나씩 바꾼 팔들의 지도 단위 D95 차이(결정)로 원인을 가르는 탐색적 실험이다.
        - E0 팔(사전등록 5.2절, 프로필 loss30, compact 인코딩)

        | 팔 | 전송, 공유 정책 | 바꾼 설정 |
        | :--- | :--- | :--- |
        | {_nw("a0")} | `e2e_message_arq`, 현행 방식 | 없음(ACK 10초, 재시도 3, 기준) |
        | {_nw("a1")} | `e2e_message_arq`, 현행 방식 | 재시도 9(지속성 약 100초) |
        | {_nw("a2")} | `e2e_message_arq`, 현행 방식 | ACK 2초, 재시도 19(재시도 간격) |
        | {_nw("a3")} | `e2e_message_arq`, 현행 방식 | ACK 2초, 재시도 49(지속성과 간격 모두) |
        | {_nw("a4")} | TCP형 전송, 현행 방식 | 초기 RTO 1초(참조) |
        | {_nw("a5")} | TCP형 전송, 현행 방식 | 시간 기반 포기 제거(지속성 제거) |
        | {_nw("a6")} | TCP형 전송, 현행 방식 | 초기 RTO와 최소 RTO 10초(타이머 둔화) |
        | {_nw("a7")} | TCP형 전송, 현행 방식 | 최대 세그먼트 크기 1e8 바이트(큰 창) |
        | {_nw("b0")} | `e2e_message_arq`, 이웃 중계+근접 우선 | 없음(P1 제안) |
        | {_nw("b1")} | TCP형 전송, 이웃 중계+근접 우선 | 억제 대기 10초 |
        | {_nw("b2")} | TCP형 전송, 이웃 중계+근접 우선 | b1에 포기 10초(약 15초) |
        | {_nw("b3")} | TCP형 전송, 이웃 중계+근접 우선 | b1에 포기 30초(약 31초) |
        | {_nw("b4")} | `e2e_message_arq`, 이웃 중계+묶음 상한 | 억제와 우선 없음 |
        | {_nw("b5")} | `e2e_message_arq`, 이웃 중계+중복 억제 | 이미 아는 칸 제외와 삼각 억제 |
        | {_nw("b6")} | TCP형 전송, 이웃 중계+근접 우선 | 억제 대기 2초 |
        """),

        _role_code("study-s1-more", """
        # 이 셀이 하는 일: S1 판정기 원문에서 기술 통계 표, E0 대비 표, E0 가설 판정과 S3 행동 표를 보인다(재계산·저장 없음).
        # 바꿔도 되는 값: 없음(9.4절의 S1_REPORT 사용)
        # 실행 시간 대략: 1초
        if not S1_REPORT:
            display(Markdown("저장된 S1 판정기 원문이 없다."))
        else:
            display(Markdown("**표 9.5-1. S1a 기술 통계(판정에 쓰지 않음)**"))
            display(Markdown(nbc.table(nbst.s1_descriptive_rows(S1_REPORT), nowrap_first=True)))
            display(Markdown("**표 9.5-2. E0 대비(평균은 결정 단위, 음수면 앞 팔이 빠름)**"))
            display(Markdown(nbc.table(nbst.e0_contrast_rows(S1_REPORT), nowrap_first=True)))
            display(Markdown("**표 9.5-3. E0 가설 판정과 S3 행동(판정기 출력 그대로)**"))
            display(Markdown(nbc.table(nbst.e0_hypothesis_rows(S1_REPORT), nowrap_first=True)))
        """),

        _role_md("study-s1-more-read", """
        **결과 해석**
        - 기술 통계에서 `sub_ghz_lowrate`만 현행 방식의 전파 점유율이 포화에 가깝고 지연이 길어, 사전 산술 지정과 실측이 맞는다.
        - E0에서 기준 효과(a4 - a0)가 재현되지 않아 원인 분해 비율은 판정하지 않았다.
        - 중계에서 포기 시간을 짧게 한 b2가 b1, b3보다 빨라 H4(포기 시간)가 지지됐고, 판정기 규칙에 따라 S3에서 설계 A(이웃별 창과 정지 상한)를 구현한다.
        - E0 결론은 설계 선택을 위한 탐색적 근거이며 원고의 주장으로 쓰지 않는다(사전등록 5.4절).
        """),

        # ------------------------------------------------------------------------------------ 10. 기존 방법 기준선 조정과 G2 판정 (S2)
        _role_md("study-sec10", """
        ### 10. 기존 방법 기준선 조정과 G2 판정 (S2)

        - S2는 기존 다중 로봇 지도 공유 방법 다섯 종을 같은 시뮬레이터 조건에서 제안과 비교하는 단계다.
            - 비교 대상: MARBLE형(`marble_diff`), MOCHA형(`mocha_pull`), δ-CRDT형(`delta_crdt`), Shi형(`shi_ogm_sync`), 지도 미공유 대조군(`no_map`)
            - 메커니즘, 팔 설정, 원문 근거는 `00_setup` Generation 3 절의 6절에 있다.
        - 조정은 방법마다 동결된 후보 격자에서 설정 하나를 고르는 일이다(명세 11절).
        - G2는 고른 설정으로 제안의 우위와 음의 기여 없음을 개발 세트에서 판정하는 사전 판정이다(명세 12절).
        - 긴 평가는 스크립트가 돌리고, 이 절은 동결 계획을 확인하고 저장된 선택 기록과 판정을 읽는다.
        - 근거 문서: `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` v3.1
        """),

        _role_md("study-s2-plan-md", """
        #### 10.1 조정 계획 확인 (실행 없음)

        - 동결 조정 계획 `docs/research/proposal/20261201_s2_plan_tuning.json`을 조정 도구의 공개 함수(`tune_select.load_tuning_plan`)로 읽는다.
        - 계획 파일의 해시가 도구에 고정된 값과 다르면 오류로 멈추며, 그 경우 조정을 시작하지 않는다.
        - 표는 조정 조건과 방법별 후보 수, 부하 검사(F-A, 명세 11.1절) 판정 값, 실행 후보 수를 보인다.
        """),

        _role_code("study-s2-plan", """
        # 이 셀이 하는 일: 동결 조정 계획을 읽어 조정 조건 표와 방법별 후보 표를 보인다(평가 실행·파일 쓰기 없음).
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1~3초(조정 도구 불러오기)
        S2_TUNE = nbst.load_tuning_plan_module(ROOT)
        try:
            S2_PLAN = S2_TUNE.load_tuning_plan()
        except Exception as _exc:
            S2_PLAN = None
            display(Markdown(f"동결 조정 계획을 읽지 못했다: `{type(_exc).__name__}: {_exc}`"))
        if S2_PLAN:
            display(Markdown("**표 10.1-1. 조정 조건(명세 11.3절)**"))
            display(Markdown(nbc.table(nbst.tuning_condition_rows(S2_PLAN), nowrap_first=True)))
            display(Markdown("**표 10.1-2. 방법별 후보(동결 순서, 명세 11.4절)**"))
            display(Markdown(nbc.table(nbst.tuning_plan_rows(S2_PLAN), nowrap_first=True)))
            print("계획 해시(고정값):", S2_TUNE.TUNING_PLAN_SHA256[:16], "...")
        """),

        _role_md("study-s2-plan-read", """
        **결과 해석**
        - '후보 수'는 명세 11.4절의 동결 격자와 같아야 한다(MARBLE형 18, MOCHA형 18, δ-CRDT형 15, Shi형 18, 제안 9).
        - 'F-A 판정 값'의 `pass`는 실행 후보, `boundary`는 MOCHA형 최대 헤더 수 경계 후보(실행함), `excluded`는 부하 검사에서 빠진 후보다.
        - 조정 조건은 모든 방법에 같다(train_v2 앞 6장 x 시드 2, R1, rate1e4, `e2e_message_arq`, compact).
        """),

        _role_md("study-s2-run-md", """
        #### 10.2 조정 선택과 G2 판정 (기본은 계획 출력)

        - 조정 평가 행(`scripts/gen3/eval_suite.py` 결과 JSONL)이 생기면 아래 순서로 판정한다.
            1. `tune_select.py select`: 방법마다 공통 선택식(명세 11.3절)으로 설정 하나를 고른다.
            2. `g2_decide.py write-plan`: 다섯 선택 기록으로 고정 M 계획을 만든다(계획은 커밋해 동결하므로 이 노트북에서 쓰지 않는다).
            3. `g2_decide.py judge`: 고정 M 계획과 G2 평가 행으로 판정한다.
        - `RUN_S2_SELECT`, `RUN_G2_JUDGE`가 `False`(기본)이면 실행할 명령만 보인다.
        - 스위치를 켜면 저장된 평가 행을 읽는 분석 스크립트만 자식 프로세스로 실행하고 결과 JSON을 `S2_OUT_SUBDIR` 폴더에 쓴다(평가 시뮬레이션은 실행하지 않는다).
        - 결과 폴더에 선택 기록(`selection_<방법>.json`)이나 판정(`g2_judge*.json`)이 있으면 읽어서 보인다.
        """),

        _role_code("study-s2-run", """
        # 이 셀이 하는 일: S2 선택과 G2 판정 명령을 보이고(기본), 스위치를 켜면 저장된 평가 행으로 분석 스크립트를 실행한 뒤 저장된 결과를 읽어 보인다.
        # 바꿔도 되는 값: S2_OUT_SUBDIR, S2_ROWS, S2_FAILURES, G2_ROWS, G2_LEDGER, RUN_S2_SELECT, RUN_G2_JUDGE
        # 실행 시간 대략: 꺼짐 1초, 선택은 방법당 수 초, 판정은 부트스트랩 10,000회로 수 분
        import subprocess
        import sys

        S2_OUT_SUBDIR = None      # outputs/gen3 아래 S2 결과 폴더 이름. None이면 s2_* 가운데 이름순 마지막 폴더를 읽는다
        S2_ROWS = {}              # 방법 -> 조정 평가 행 JSONL 경로 목록(프로젝트 루트 기준). 예: {"marble_diff": ["outputs/gen3/s2_tune/marble.jsonl"]}
        S2_FAILURES = {}          # 방법 -> 실행 실패 장부 JSON 경로(선택)
        G2_ROWS = []              # G2 평가 행 JSONL 경로 목록(프로젝트 루트 기준)
        G2_LEDGER = None          # 재실행 장부 JSON 경로(선택)
        RUN_S2_SELECT = False     # True면 S2_ROWS가 있는 방법마다 tune_select.py select를 실행한다
        RUN_G2_JUDGE = False      # True면 고정 M 계획과 G2_ROWS로 g2_decide.py judge를 실행한다

        S2_G2 = nbst.load_g2_module(ROOT)
        _tune_py = "scripts/gen3/tune_select.py"
        _g2_py = "scripts/gen3/analysis/g2_decide.py"
        _out = nbc.output_dir(S2_OUT_SUBDIR, root=ROOT) if S2_OUT_SUBDIR else None
        _out_txt = f"outputs/gen3/{S2_OUT_SUBDIR}" if S2_OUT_SUBDIR else "outputs/gen3/<S2 결과 폴더>"
        _methods = sorted(S2_TUNE.GRID_KEYS) if S2_PLAN else []
        _cmds = [{"단계": "1. 선택", "명령": f"python {_tune_py} select --method {m} --rows <평가 행 JSONL> --out {_out_txt}/selection_{m}.json"}
                 for m in _methods]
        _cmds.append({"단계": "2. M 계획", "명령": f"python {_g2_py} write-plan --selections <선택 기록 다섯 개> (기본 출력: docs/research/proposal/20261201_s2_plan_g2.json)"})
        _cmds.append({"단계": "3. 판정", "명령": f"python {_g2_py} judge --rows <G2 평가 행 JSONL> --out {_out_txt}/g2_judge.json"})
        display(Markdown("**표 10.2-1. 실행할 명령(프로젝트 루트에서)**"))
        display(Markdown(nbc.table(_cmds, nowrap_first=True)))
        print("고정 M 계획:", "있음" if S2_G2.M_PLAN_PATH.is_file() else "아직 없음(조정이 끝난 뒤 만든다)")

        if (RUN_S2_SELECT or RUN_G2_JUDGE) and _out is None:
            print("실행하지 않음: S2_OUT_SUBDIR에 결과 폴더 이름을 정한다.")
        elif RUN_S2_SELECT or RUN_G2_JUDGE:
            _out.mkdir(parents=True, exist_ok=True)
            if RUN_S2_SELECT:
                for _m, _rows in S2_ROWS.items():
                    _cmd = [sys.executable, _tune_py, "select", "--method", _m, "--rows", ",".join(_rows),
                            "--out", str(_out / f"selection_{_m}.json")]
                    if S2_FAILURES.get(_m):
                        _cmd += ["--failures", S2_FAILURES[_m]]
                    _r = subprocess.run(_cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
                    print(f"선택 {_m}: 종료 코드 {_r.returncode} (0 = SELECTED, 1 = INFEASIBLE, 2 = INVALID)")
            if RUN_G2_JUDGE:
                if not G2_ROWS or not S2_G2.M_PLAN_PATH.is_file():
                    print("판정하지 않음: G2_ROWS가 비었거나 고정 M 계획이 없다.")
                else:
                    _cmd = [sys.executable, _g2_py, "judge", "--rows", ",".join(G2_ROWS), "--out", str(_out / "g2_judge.json")]
                    if G2_LEDGER:
                        _cmd += ["--ledger", G2_LEDGER]
                    _r = subprocess.run(_cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
                    print(f"G2 판정: 종료 코드 {_r.returncode} (0 = PASS)")

        S2_FOUND = nbst.find_s2_outputs(ROOT, S2_OUT_SUBDIR)
        if S2_FOUND["folder"] is None:
            display(Markdown("저장된 S2 결과 폴더가 아직 없다(`outputs/gen3/s2_*`). 조정이 끝나면 이 셀이 선택 기록과 판정을 읽는다."))
        else:
            display(Markdown(f"**표 10.2-2. 저장된 선택 기록** (`{S2_FOUND['folder'].relative_to(nbc.output_root(ROOT)).as_posix()}`)"))
            _sel = nbst.selection_rows(S2_FOUND["selections"])
            display(Markdown(nbc.table(_sel, nowrap_first=True) if _sel else "선택 기록이 없다."))
            _judge = nbst.g2_result_rows(S2_FOUND["judge"])
            display(Markdown("**표 10.2-3. G2 판정(판정기 출력 그대로)**"))
            display(Markdown(nbc.table(_judge, nowrap_first=True) if _judge else "판정 결과가 없다."))
        """),

        _role_md("study-s2-run-read", """
        **결과 해석**
        - 결과가 아직 없으면 명령 표와 안내만 보이며 이것이 정상이다.
        - 선택 기록의 '상태'는 `SELECTED`(설정 하나 선택), `INFEASIBLE`(실행 가능한 후보 없음), `INVALID`(입력 오류, 선택 없음) 가운데 하나다.
        - G2 판정의 `state`가 `PASS`가 아니면 `codes`에 명세 12.3절의 실패 코드가 정해진 순서로 나온다.
        - 판정 출력은 판정기 산출을 그대로 옮긴 것이며 이 노트북은 판정을 다시 계산하지 않는다.
        """),

        # ------------------------------------------------------------------------------------ 11. S3 하이브리드 조정 결과와 G3 평가 준비
        _role_md("study-s3-md", """
        ### 11. S3 하이브리드 조정 결과와 G3 평가 준비

        - 이 절은 완료된 S3 조정 대기열(`s3_tune_20261204`, 40개 조각, 3,360 에피소드)의 선택 결과와 2단계 평가 동결(`phase: 2`, 329개 조각) 상태를 보인다.
        - 평가 시뮬레이션은 WSL2 대기열 스크립트(`scripts/gen3/benchmark_s3_queue.py`)가 실행하며, 이 노트북은 저장된 JSON 결과만 읽는다.
        - 근거 문서: `docs/research/proposal/20261202_s3_hybrid_spec.md` v3.1, `docs/research/proposal/20261202_s3_prereg.md` v3.1

        #### 11.1 조정 선택 결과 (train_v2, 3,360 에피소드)
        """),

        _role_code("study-s3-tune", """
        # 이 셀이 하는 일: S3 조정 선택 요약 표, 후보별 정규화 D95 점수 그림, 방법별 전체 후보 표를 보인다(읽기 전용).
        # 바꿔도 되는 값: 없음.
        # 실행 시간 대략: 1~2초.
        from sim2d_gen3.nbtools import studies as nbst

        S3_PREREG = nbst.load_s3_prereg(ROOT)
        S3_TUNE = nbst.load_s3_tune_report(ROOT)

        _sel_rows = nbst.s3_selected_rows(S3_PREREG, S3_TUNE)
        if not _sel_rows:
            display(Markdown("저장된 S3 조정 선택 결과가 아직 없다."))
        else:
            display(Markdown("**표 11.1-1. S3 네 조정 팔 선택 요약 (`train_v2`, 기준 `CUR = 1.000`)**"))
            display(Markdown(nbc.table(_sel_rows, nowrap_first=True)))

        if not S3_TUNE:
            display(Markdown("저장된 조정 상세 보고가 없다(`outputs/gen3/s3_tune_20261204/analysis/s3_tune_select.json`)."))
        else:
            display(_fig := nbst.s3_tune_score_figure(S3_TUNE))
            del _fig
            for _m in nbst.S3_METHOD_ORDER:
                display(Markdown(f"**표 11.1-2 ({_m}). {nbst.S3_METHOD_LABELS.get(_m, _m)} 후보 전체 표**"))
                display(Markdown(nbc.table(nbst.s3_candidate_rows(S3_TUNE, _m), nowrap_first=True)))
        """),

        _role_md("study-s3-tune-read", """
        **결과 해석**
        - 조정 점수는 `train_v2` 6장 x 시드 2 x 7개 조건(후보당 84 에피소드)에서 조건별 `CUR` 평균으로 정규화한 D95 평균이며, 1.000 미만이면 `CUR`보다 빠르다.
        - 네 방법 모두 모든 후보가 실행 가능 기준(검열 한도 조건당 2개 이하)을 통과했고, `H10`, `TCP08`, `DDS00`, `E2E01`이 1 SE 띠 안에서 최소 25결정 바이트 기준으로 선택됐다.
        - 이 표의 수치는 `train_v2` 조정 분할의 값이며, 본 평가는 `val_v2` 30장 x 5시드(`phase: 2`)에서 독립으로 수행한다.
        """),

        _role_md("study-s3-eval-md", """
        #### 11.2 G3 평가 동결 상태와 실행·판정 명령 (기본은 읽기 전용)

        - 평가 동결 상태(`docs/research/proposal/20261202_s3_prereg.json` `phase: 2`)와 WSL2 실행 명령, 저장된 G3 판정 결과 여부를 확인한다.
        - `S3_EVAL_SUBDIR`가 `None`이면 `outputs/gen3/s3_eval_*` 가운데 이름순 마지막 폴더의 판정 보고(`g3_report.json`)를 찾는다.
        """),

        _role_code("study-s3-eval", """
        # 이 셀이 하는 일: S3 평가 동결 상태 표, WSL2 실행·판정 명령 표, 저장된 G3 판정 결과 요약을 보인다(읽기 전용).
        # 바꿔도 되는 값: S3_EVAL_SUBDIR
        # 실행 시간 대략: 1초 미만.
        S3_EVAL_SUBDIR = None

        _prereg = globals().get("S3_PREREG") or nbst.load_s3_prereg(ROOT)
        _freeze_rows = nbst.s3_eval_freeze_rows(_prereg)
        if _freeze_rows:
            display(Markdown("**표 11.2-1. S3 2단계 평가 동결 상태**"))
            display(Markdown(nbc.table(_freeze_rows, nowrap_first=True)))
        else:
            display(Markdown("S3 사전등록 사양 파일을 읽지 못했다."))

        _s3_cmds = [
            {"단계": "1. 계획 생성", "명령 (WSL2 ~/work/MA-SLAM-Goal-Selection)": "MA_SLAM_GEN3_OUT=~/maslam_out/s3_eval_20261204 python scripts/gen3/benchmark_s3_queue.py plan --stage eval"},
            {"단계": "2. 대기열 실행", "명령 (WSL2 ~/work/MA-SLAM-Goal-Selection)": "MA_SLAM_GEN3_OUT=~/maslam_out/s3_eval_20261204 python scripts/gen3/benchmark_s3_queue.py run --stage eval"},
            {"단계": "3. 상태 확인", "명령 (WSL2 ~/work/MA-SLAM-Goal-Selection)": "MA_SLAM_GEN3_OUT=~/maslam_out/s3_eval_20261204 python scripts/gen3/benchmark_s3_queue.py status --stage eval"},
            {"단계": "4. G3 판정", "명령 (WSL2 ~/work/MA-SLAM-Goal-Selection)": "MA_SLAM_GEN3_OUT=~/maslam_out/s3_eval_20261204 python scripts/gen3/benchmark_s3_queue.py analyze --stage eval"},
        ]
        display(Markdown("**표 11.2-2. S3 평가 실행 및 G3 판정 명령**"))
        display(Markdown(nbc.table(_s3_cmds, nowrap_first=True)))

        _ev_found = nbst.find_s3_eval_decision(ROOT, S3_EVAL_SUBDIR)
        if _ev_found["decision"] is None:
            display(Markdown("저장된 S3 G3 평가 판정이 아직 없다(`outputs/gen3/s3_eval_*`). 위 대기열 완료 뒤 `g3_report.json`을 읽는다."))
        else:
            _dec = _ev_found["decision"]
            _ev_rows = [
                {"항목": "결과 폴더", "판정기 출력": _ev_found["folder"].name if _ev_found["folder"] else "-"},
                {"항목": "G3 상태", "판정기 출력": _dec.get("state")},
                {"항목": "요약 줄", "판정기 출력": _dec.get("first_line")},
                {"항목": "실패 코드", "판정기 출력": ", ".join(_dec.get("codes") or ()) or "없음"},
                {"항목": "비고", "판정기 출력": "; ".join(_dec.get("notes") or ()) or "-"},
            ]
            display(Markdown("**표 11.2-3. 저장된 G3 판정 요약**"))
            display(Markdown(nbc.table(_ev_rows, nowrap_first=True)))
        """),

        _role_md("study-s3-eval-read", """
        **결과 확인**
        - '사전등록 단계(phase)'가 `2`, '조정 선택 상태'가 `SELECTED`이고 동결 평가 조각이 모두 채워져 있으면 WSL2 평가 대기열을 시작할 수 있는 상태다.
        - 평가 완료 전에는 "저장된 S3 G3 평가 판정이 아직 없다"로 보이는 것이 정상이며 `val_v2` 결과 행을 열람하지 않는다(사전등록 1.4절).
        """),

        # ------------------------------------------------------------------------------------ 12. 대조군 설정 및 통신·지도 공유 비교 실험 (S3 중심)
        _role_md("study-s3cmp-md", """
        ### 12. 대조군 설정 및 통신·지도 공유 비교 실험 (S3 중심)

        - 1세대 `5. 대조군 설정 및 비교 실험`과 동일한 연구·시각화 규격으로 3세대 통신·지도 공유 알고리즘의 우위와 설계 기여를 검증한다.
        - G3 판정 보고(`g3_report.json`)가 있으면 본 평가(`val_v2` 30장 x 시드 5 x 정책 2, 조건마다 팔당 300 에피소드) 수치와 대표 재생 기록(`simulate_s3_eval_*`)을 읽는다. 보고가 없으면 `val_v2` 결과 행을 열지 않고(사전등록 1.4절) `train_v2` 조정 분할(`s3_tune_20261204`, 선정 5팔 x 84에피소드)과 `simulate_s3_20261204`를 읽는다.
        - S3 본 평가의 G3 판정은 `FAIL (FAIL-SUP, FAIL-NEG, FAIL-BYTES)`이다. 칸별 표와 다음 단계 규칙은 `docs/research/proposal/20261205_s3_results.md`에 있고, 이 절의 표와 그림은 판정에 쓰지 않는 기술 비교다.

        #### 12.0 알고리즘 분석 및 대조군 구성

        - **Track A (공정·현실적 대조군)**: 제안 하이브리드 `H(H10)`와 동일한 16대·탐색 정책(`r1_local_window`) 위에서 전송 규약이나 중계·요약 규칙만 달리한 경쟁군(`TCP`, `DDS`, `E2E`, `CUR`, `RP`, `RS` 및 10절 S2 문헌 기준선 `MARBLE형`, `MOCHA형`, `δ-CRDT형`, `Shi형`, `no_map`).
        - **Track B (구성 요소 제거 대조군)**: 설계 A 제거(`HB`), 중계 모드 고정(`HR`), 직접 모드 고정(`HD`)으로 B1-B5와 A1-A5의 기여를 분리한다.
        """),

        _role_code("study-s3cmp-load", """
        # 이 셀이 하는 일: 12절 S3 통신·지도 공유 비교 묶음과 대표 시연 재생 기록을 읽고(읽기 전용) 방법론·대조군 분류표를 보인다.
        # 바꿔도 되는 값: S3_CMP_EVAL_SUBDIR, S3_CMP_TUNE_SUBDIR, S3_CMP_DEMO_SUBDIR
        # 실행 시간 대략: 1~3초(JSONL 집계만 수행)
        import importlib
        from IPython.display import HTML, Image, Markdown, display
        from sim2d_gen3.nbtools import simulate as nbs
        from sim2d_gen3.nbtools import studies as nbst

        if not hasattr(nbst, "load_s3_comparison_bundle"):
            nbst = importlib.reload(nbst)
        if not all(hasattr(nbs, _k) for _k in ("initial_final_figure", "fig_to_png_bytes", "render_episode_gif")):
            nbs = importlib.reload(nbs)

        S3_CMP_EVAL_SUBDIR = None
        S3_CMP_TUNE_SUBDIR = "s3_tune_20261204"
        S3_CMP_DEMO_SUBDIR = None

        S3_CMP = nbst.load_s3_comparison_bundle(ROOT, eval_subdir=S3_CMP_EVAL_SUBDIR, tune_subdir=S3_CMP_TUNE_SUBDIR)
        S3_CMP_DEMO = nbst.load_s3_best_demo(ROOT, demo_subdir=S3_CMP_DEMO_SUBDIR)
        _src_lbl = S3_CMP["folder"].name if S3_CMP.get("folder") else "없음"
        print(f"[12.0 S3 비교 적재] 단계={S3_CMP['stage']} | 분할={S3_CMP['split']} | 출처={_src_lbl} | 집계 팔 수={len(S3_CMP['records'])}")
        display(Markdown("**표 12.0-1. 제안 하이브리드 방식(`hybrid_rah`)의 4대 핵심 구성 요소**"))
        display(Markdown(nbc.table(nbst.s3_method_rows())))
        display(Markdown("**표 12.0-2. 3세대 통신·지도 공유 비교군 분류표 (Proposed, Track A, Track B, S2 문헌 기준선)**"))
        display(Markdown(nbc.table(nbst.s3_control_taxonomy_rows(S3_CMP))))
        """),

        _role_md("study-s3cmp-load-read", """
        **결과 확인**
        - 상단 요약 줄의 `단계`가 `eval`(`val_v2`)이면 본 평가 9팔(`H`, `HB`, `CUR`, `TCP`, `DDS`, `E2E`, `RP`, `RS`, `TCP_P1`) 집계다. `tune`(`train_v2`)이면 판정 보고가 없어 조정 5팔(`H`, `TCP`, `DDS`, `E2E`, `CUR`)을 읽은 것이다.
        - `표 12.0-2`의 상태 열에서 본 평가에 없는 팔을 확인한다. `DDS_P1`은 재조정 선택값이 P1 설정과 같아 계획에 없고, `HR`과 `HD`(우선순위 3)는 시작 18시간 규칙으로 건너뛰었고, 같은 동결 계획을 따로 실행한 결과는 13.2절에 있다.
        """),

        _role_md("study-s3cmp-cards-md", """
        #### 12.1 제안 방식 및 공정·현실적 대조군 시뮬레이션 카드 (Track A)

        - 각 팔의 대표 에피소드(`rate1e4`, `loss30` 등 주요 조건)에 대해 **요약 표**, **그림 1. 시뮬레이션(초기·종료 지도)**, **대표 에피소드 재생 영상(GIF)**, **그림 4. 에피소드 탐색·통신·16대 이동 거리 분담 2x2 그림**을 같은 형식으로 배치한다.
        - `H(H10)`은 부하 비 히스테리시스에 따른 R/D **모드 전환 타임라인**을 함께 보인다.

        #### 12.2 구성 요소 제거 대조군 (Track B: HB, HR, HD)

        - `HB`(설계 A 끔)는 본 평가(`val_v2`) 정량 표와 차트에 합산된다. `HR`(중계 고정)과 `HD`(직접 고정)는 본 평가에서 건너뛰었으므로 대표 재생 기록(`rate1e4`, 지도 1장, 시드 0)에만 있다.
        """),

        _role_code("study-s3cmp-cards", """
        # 이 셀이 하는 일: 저장된 S3 대표 시연 재생 기록에서 팔별 시뮬레이션 카드(그림 1, 대표 재생 GIF, 그림 4, 모드 타임라인)와 Track B 상태를 보인다.
        # 바꿔도 되는 값: S3_CMP_SHOW_GIFS
        # 실행 시간 대략: GIF 켜짐 시 10~35초, 꺼짐 시 2~5초
        S3_CMP_SHOW_GIFS = True

        if not S3_CMP_DEMO or not S3_CMP_DEMO.get("records"):
            display(Markdown("저장된 S3 대표 재생 기록이 아직 없다(`outputs/gen3/simulate_s3_*`)."))
        else:
            _man = S3_CMP_DEMO["manifest"]
            _recs = S3_CMP_DEMO["records"]
            _arm_picks = [
                ("rate1e4__H", "제안 하이브리드 H(H10)", "용량 제한(rate1e4) 환경 대표 에피소드"),
                ("rate1e4__CUR", "Track A: 현행 기준 방식(CUR)", "동일 용량 제한(rate1e4) 환경 비교 기준"),
                ("rate1e4__TCP", "Track A: 재조정 TCP형(TCP08)", "동일 용량 제한(rate1e4) 환경 TCP형 비교"),
                ("loss30__E2E", "Track A: 재조정 E2E-ARQ(E2E01)", "패킷 손실(loss30) 환경 재조정 ARQ 비교"),
            ]
            _shown_cards = 0
            for _stem, _title, _desc in _arm_picks:
                _r = _recs.get(_stem)
                if _r is None:
                    continue
                _shown_cards += 1
                display(Markdown(f"**{_title} (`{_stem}`)** : {_desc}"))
                display(Markdown(nbc.table(nbs.summary_rows([_r]))))
                display(Markdown("- **그림 1. 시뮬레이션** (왼쪽 초기화, 오른쪽 종료)"))
                _f1 = nbs.initial_final_figure(_r)
                display(Image(data=nbs.fig_to_png_bytes(_f1, dpi=110), format="png"))
                del _f1
                if S3_CMP_SHOW_GIFS:
                    display(Markdown("- **대표 에피소드 재생 영상** (`6.0 fps`, 전체 폭)"))
                    _g = nbs.render_episode_gif(_r, max_frames=120, fps=6.0, dpi=88, width_in=10.5)
                    display(HTML(nbs.gif_html(_g, caption=f"{_title} ({_stem}, 6.0 fps)")))
                    del _g
                display(Markdown("- **그림 4. 에피소드 탐색·연결·16대 이동 거리 분담 분석**"))
                _f4 = nbst.s3_arm_episode_figure(_r)
                display(Image(data=nbs.fig_to_png_bytes(_f4, dpi=110), format="png"))
                del _f4
                if "hybrid_mode" in _r.get("arrays", {}):
                    display(Markdown("- **부록. 하이브리드 R/D 모드 전환 타임라인**"))
                    _fm = nbst.s3_hybrid_mode_figure(_r)
                    display(Image(data=nbs.fig_to_png_bytes(_fm, dpi=110), format="png"))
                    del _fm
            if _shown_cards == 0:
                display(Markdown("선택한 대표 시연 키와 일치하는 재생 기록이 없다."))
            _tb = [r["arm"] for r in S3_CMP.get("records", []) if r.get("track") == "Track B"]
            if _tb:
                display(Markdown(f"**Track B 절제 팔 집계 완료:** `{', '.join(_tb)}`"))
            else:
                display(Markdown("**Track B 상태:** 읽은 묶음에 `HB`, `HR`, `HD` 집계가 없다(조정 단계이거나 본 평가 결과가 적재되지 않음)."))
        """, HEAVY),

        _role_md("study-s3cmp-cards-read", """
        **결과 해석**
        - `rate1e4` 같은 용량 제한 조건에서는 전쌍 직접 전송(`CUR`, `TCP`)의 대기열이 차서 D95가 늘어나고, `H(H10)`은 중계 모드(R)로 바꿔 D95를 줄인다. 본 평가 `rate1e4`의 D95 평균은 `H` 61.9결정, `CUR` 77.0, `TCP` 79.7이다(G3 (a) 비 0.804, 0.777). 같은 조건에서 순수 중계 `RS`(60.2)는 `H`보다 짧다.
        - `그림 4` 왼쪽 아래 막대와 상단의 `Gini`, `Min/Mean` 지표로 16대 로봇 간 이동 거리 균등성과 경로 중복(`Overlap`)을 함께 확인한다.
        """),

        _role_md("study-s3cmp-dash-md", """
        #### 12.3 그림 5. 통신 조건별 다중 지표 종합 대시보드

        - 7개 통신 조건(`rate1e4`부터 `wifi5_office`)에 걸친 평균 D95 프로파일, 용량 제한 대 비제한 영역의 `CUR` 대비 정규화 D95 비, 25결정 최소 로봇 지식 대 총 생성 트래픽(MB), 경로 중복률과 이동 불균등(`Gini`)을 2x2 한 판에 종합한다.
        """),

        _role_code("study-s3cmp-dash", """
        # 이 셀이 하는 일: 그림 5(통신 조건별 다중 지표 2x2 종합 대시보드)를 생성해 표시한다.
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1~2초
        _fdash = nbst.s3_cmp_dashboard_figure(S3_CMP)
        display(Image(data=nbs.fig_to_png_bytes(_fdash, dpi=130), format="png"))
        del _fdash
        """),

        _role_md("study-s3cmp-dash-read", """
        **결과 해석**
        - `(a)` 패널에서 용량 제한 조건(`rate1e4`, `sub_ghz`)에서는 `H(H10)`이 전쌍 팔보다 크게 앞서고, 통신이 병목이 아닌 조건(`cluttered`, `wifi24`, `wifi5`)에서는 곡선이 거의 겹친다. 겹치는 구간의 0.1~1.1% 차이는 칸 단위 판정 G3 (b)에서 실패 칸으로 잡혔다(결과 문서 3절). `loss30`에서는 `TCP`(63.8결정)가 `H`(67.1)보다 짧다.
        - `(c)` 패널에서는 작은 총 트래픽과 높은 초반 지식을 동시에 유지하는 균형점을 본다.
        """),

        _role_md("study-s3cmp-tables-md", """
        #### 12.4 제안 기준선 대 대조군 종합 정량 비교표 및 8종 단일 시각화

        - 1세대 `5.1.4`절 구성에 맞춰 **정량 비교표 3종**(`표 12.4-1` 기본 종합, `표 12.4-2` 조건별·25결정 심화, `표 12.4-3` 영문 알고리즘 명칭·근거·효율)을 출력하고, 8개 핵심 지표를 데이터 특성에 맞춘 **8종 단일 차트(1x1)**로 분리해 해설한다.
        """),

        _role_code("study-s3cmp-tables", """
        # 이 셀이 하는 일: 12.4절 종합 정량 비교표 3종을 출력하고 8종 1x1 단일 차트를 메모리에 준비한다(파일 쓰기 없음).
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 2~4초
        if not S3_CMP.get("records"):
            S3_CMP_FIGS = {}
            display(Markdown("비교할 S3 정량 데이터가 아직 없다."))
        else:
            display(Markdown(f"**표 12.4-1. 제안 기준선 대 대조군 기본 정량 비교표 (`{S3_CMP['split']}`)**"))
            display(Markdown(nbc.table(nbst.s3_cmp_basic_table_rows(S3_CMP))))
            display(Markdown(f"**표 12.4-2. 조건별 D95 및 25결정 지식·오버헤드·공정성 심화 비교표 (`{S3_CMP['split']}`)**"))
            display(Markdown(nbc.table(nbst.s3_cmp_condition_table_rows(S3_CMP))))
            display(Markdown("**표 12.4-3. 영문 알고리즘 명칭·근거 및 속도·트래픽 효율 지표표**"))
            display(Markdown(nbc.table(nbst.s3_cmp_provenance_table_rows(S3_CMP))))
            S3_CMP_FIGS = nbst.s3_cmp_single_figures(S3_CMP)
            print("8종 단일 시각화 준비 완료:", ", ".join(S3_CMP_FIGS.keys()))
        """),

        _role_md("study-s3cmp-tables-read", """
        **결과 확인**
        - 세 표는 모두 `CUR`을 정규화 기준(`1.0000`)으로 삼아 조건별 평균 비와 25결정 체크포인트, 16대 이동 거리 분포를 동일 정의로 집계한다.
        - 아래 8개 셀은 각 비교 축을 단일 차트(`1x1`)로 확대해 제시한다.
        """),

        _role_code("study-s3cmp-fig01", """
        # 이 셀이 하는 일: 시각화 1(탐색 완주율 및 최종 지도 커버리지 비교) 단일 차트를 보인다.
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        if "fig01_completion_coverage" in globals().get("S3_CMP_FIGS", {}):
            display(Image(data=nbs.fig_to_png_bytes(S3_CMP_FIGS["fig01_completion_coverage"], dpi=130), format="png"))
        else:
            print("표시할 시각화 1 그림이 없다.")
        """),

        _role_md("study-s3cmp-fig01-read", """
        **결과 해석**
        - 시각화 1(그룹 막대 + 표준편차 오차막대): 지평(1,200 결정) 내 95% 완주율(%)과 최종 커버리지 평균±표준편차를 대조한다. 본 평가(`val_v2`, 팔마다 2100 에피소드)에서 `RP`(99.9%)를 뺀 모든 팔이 100% 완주했고 최종 커버리지는 95.2~95.3%로 같다. 모든 팔이 같은 목표에 도달하므로 D95 비교의 전제가 성립한다.
        """),

        _role_code("study-s3cmp-fig02", """
        # 이 셀이 하는 일: 시각화 2(D95 완료 결정 분포 및 꼬리 지연 p90·Max 비교) 단일 차트를 보인다.
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        if "fig02_d95_distribution" in globals().get("S3_CMP_FIGS", {}):
            display(Image(data=nbs.fig_to_png_bytes(S3_CMP_FIGS["fig02_d95_distribution"], dpi=130), format="png"))
        else:
            print("표시할 시각화 2 그림이 없다.")
        """),

        _role_md("study-s3cmp-fig02-read", """
        **결과 해석**
        - 시각화 2(가로 박스플롯 + 개별 에피소드 산점도 + 평균·p90 마커): 단순 평균 뒤에 숨은 꼬리 지연(`p90`, `Max`)을 확인한다. 본 평가에서 `H(H10)`의 D95 평균(61.9)과 `p90`(85.0)은 9팔 가운데 가장 작고, 중앙값(58.0)은 `RP`, `RS`, `HB`와 같다. 전쌍 팔의 `p90`은 91.0~100.0이다.
        """),

        _role_code("study-s3cmp-fig03", """
        # 이 셀이 하는 일: 시각화 3(통신 조건별 D95 범위 덤벨 차트) 단일 차트를 보인다.
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        if "fig03_condition_dumbbell" in globals().get("S3_CMP_FIGS", {}):
            display(Image(data=nbs.fig_to_png_bytes(S3_CMP_FIGS["fig03_condition_dumbbell"], dpi=130), format="png"))
        else:
            print("표시할 시각화 3 그림이 없다.")
        """),

        _role_md("study-s3cmp-fig03-read", """
        **결과 해석**
        - 시각화 3(연결 덤벨 범위 플롯): 가장 빠른 조건(`Min`), 전체 평균(`Mean`), 용량 제한 조건 평균(`Cap`), 가장 느린 조건(`Max`)을 한 선에 연결했다. `H(H10)`의 가장 느린 조건(`sub_ghz_lowrate`, 67.9결정)은 다른 팔의 가장 느린 조건보다 짧다(다음은 `RS` 72.8). 조건이 나빠질 때 D95가 덜 늘어난다는 뜻이다.
        """),

        _role_code("study-s3cmp-fig04", """
        # 이 셀이 하는 일: 시각화 4(25결정 최소 로봇 지식 및 CUR 정규화 D95 비 롤리팝 차트) 단일 차트를 보인다.
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        if "fig04_knowledge_overhead_lollipop" in globals().get("S3_CMP_FIGS", {}):
            display(Image(data=nbs.fig_to_png_bytes(S3_CMP_FIGS["fig04_knowledge_overhead_lollipop"], dpi=130), format="png"))
        else:
            print("표시할 시각화 4 그림이 없다.")
        """),

        _role_md("study-s3cmp-fig04-read", """
        **결과 해석**
        - 시각화 4(이중 클리블랜드 롤리팝): 25결정 체크포인트의 최소 로봇 지식(%)과 `CUR` 대비 정규화 D95 비를 나란히 둔다. `H(H10)`의 정규화 D95 비는 0.921로 가장 낮다. 25결정 최소 로봇 지식 평균은 32.7%로 전쌍 팔(33.7~34.7%)보다 조금 낮고 중계 팔(30.3%)보다 높다. 조건별로는 `sub_ghz_lowrate`에서 `H`의 25결정 최소 지식이 기준선보다 크게 낮다(보호 지표, 결과 문서 6절).
        """),

        _role_code("study-s3cmp-fig05", """
        # 이 셀이 하는 일: 시각화 5(16대 로봇 이동 거리 균등성 및 경로 중복 불릿 차트) 단일 차트를 보인다.
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        if "fig05_balance_bullet" in globals().get("S3_CMP_FIGS", {}):
            display(Image(data=nbs.fig_to_png_bytes(S3_CMP_FIGS["fig05_balance_bullet"], dpi=130), format="png"))
        else:
            print("표시할 시각화 5 그림이 없다.")
        """),

        _role_md("study-s3cmp-fig05-read", """
        **결과 해석**
        - 시각화 5(불릿 진행도 막대 + Gini/CV 마커): 100% 완전 균등 트랙 대비 최소/평균 로봇 이동 비율과 불평등 지수(`Gini`, `CV`), 경로 중복률을 보인다. `H(H10)`의 경로 중복률(11.4%)은 중계 팔(10.4~10.7%)과 비슷하고 전쌍 팔(16.4~19.8%)보다 낮다. 지도가 빨리 퍼지면 두 로봇이 같은 칸을 탐색하는 일이 줄어드는 것으로 보이며, 인과는 따로 검증하지 않았다.
        """),

        _role_code("study-s3cmp-fig06", """
        # 이 셀이 하는 일: 시각화 6(총 응용 트래픽 MB 및 25결정 데이터·제어 바이트 누적 구성 차트) 단일 차트를 보인다.
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        if "fig06_traffic_stacked" in globals().get("S3_CMP_FIGS", {}):
            display(Image(data=nbs.fig_to_png_bytes(S3_CMP_FIGS["fig06_traffic_stacked"], dpi=130), format="png"))
        else:
            print("표시할 시각화 6 그림이 없다.")
        """),

        _role_md("study-s3cmp-fig06-read", """
        **결과 해석**
        - 시각화 6(그룹·누적 구성 막대): 에피소드 총 응용 트래픽(MB)과 전송 증폭비(`wire/app`), 그리고 25결정 시점의 순수 지도 데이터 바이트 대 영역 요약 제어 바이트(`Ctrl`) 비중을 분해한다. `H(H10)`의 생성 응용 트래픽은 2.68 MB로 `CUR`(2.60 MB)보다 3% 많고 중계 팔(3.77~3.87 MB)보다 적다. 조건별 바이트 비는 결과 문서 5절에 있고, 사무실 5 GHz에서 상한 1.20을 넘었다(1.270).
        """),

        _role_code("study-s3cmp-fig07", """
        # 이 셀이 하는 일: 시각화 7(탐색 속도 1000/D95 및 MB당 커버리지 효율 비례 버블 롤리팝 차트) 단일 차트를 보인다.
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        if "fig07_efficiency_bubble" in globals().get("S3_CMP_FIGS", {}):
            display(Image(data=nbs.fig_to_png_bytes(S3_CMP_FIGS["fig07_efficiency_bubble"], dpi=130), format="png"))
        else:
            print("표시할 시각화 7 그림이 없다.")
        """),

        _role_md("study-s3cmp-fig07-read", """
        **결과 해석**
        - 시각화 7(비례 버블 롤리팝 + 다이아몬드 마커): 스템 길이로 탐색 속도(`1000/D95`), 원 면적으로 최종 커버리지(%), 다이아몬드로 생성 MB당 커버리지 효율, 텍스트로 총 이동 거리를 동시에 대조한다. `H(H10)`의 탐색 속도(16.14)는 9팔 가운데 가장 높고, MB당 커버리지 효율(35.5)은 전쌍 팔(36.6~39.5)과 `HB`(39.0)보다 낮으며 중계 팔(24.6~25.3)보다 높다.
        """),

        _role_code("study-s3cmp-fig08", """
        # 이 셀이 하는 일: 시각화 8(CUR 대비 용량 제한·비제한 영역별 D95 상대 단축률 양방향 차트) 단일 차트를 보인다.
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        if "fig08_gain_diverging" in globals().get("S3_CMP_FIGS", {}):
            display(Image(data=nbs.fig_to_png_bytes(S3_CMP_FIGS["fig08_gain_diverging"], dpi=130), format="png"))
        else:
            print("표시할 시각화 8 그림이 없다.")
        """),

        _role_md("study-s3cmp-fig08-read", """
        **결과 해석**
        - 시각화 8(0 기준선 양방향 막대): `CUR`을 0% 기준으로 두어 오른쪽 양(+) 값이 클수록 더 빠른 단축이다. `CUR` 대비 `H(H10)`의 평균 단축률은 용량 제한 영역 20.4%, 비제한 영역 3.6%다. 용량 제한 영역에서는 `HB`(22.8%)가, 비제한 영역에서는 `TCP`(4.3%)가 `H`보다 크다. 비제한 영역 이득은 대부분 `loss30`에서 오고 벽이 많은 환경(`cluttered_degraded`)에서는 `H`가 `CUR`보다 0.6% 느리다. 영역 평균이 양수여도 칸 단위 판정 G3 (b)는 실패했다.
        """),

        # ------------------------------------------------------------------------------------ 13. TMC 원고 독립 감사 대응 실험
        _role_md("study-audit-md", """
        ### 13. TMC 원고 독립 감사 대응 실험

        - TMC 원고 v0.6의 독립 감사(2026-12-07, 총평 2/5)가 지적한 항목을 코드와 원고에 대조해 분류했고, 실험이 필요한 두 항목을 추가로 측정했다.
        - 감사 원문과 분류 문서: `docs/research/audit/20261207_tmc_v06_review/`의 `review_codex_astra.md`, `triage.md`
        - 두 추가 실험은 G3 판정과 별개인 기술 비교이며, 판정기와 같은 엔진(지도별 평균 D95의 지도 합 비, 지도 부트스트랩 B = 10,000, 같은 씨앗)으로 분석한다.

        #### 13.1 감사 지적의 분류와 조치
        """),

        _role_code("study-audit-triage", """
        # 이 셀이 하는 일: 감사 지적별 판정(타당, 부분 타당, 반영하지 않음)과 이번 개정의 조치 표를 보인다(읽기 전용).
        # 바꿔도 되는 값: 없음.
        # 실행 시간 대략: 1초 미만.
        import importlib
        from IPython.display import Markdown, display
        from sim2d_gen3.nbtools import studies as nbst

        if not hasattr(nbst, "s3_audit_triage_rows"):
            nbst = importlib.reload(nbst)
        S3_AUDIT = nbst.load_s3_audit_reports(ROOT)
        display(Markdown("**표 13.1-1. 독립 감사 지적의 분류와 조치**"))
        display(Markdown(nbc.table(nbst.s3_audit_triage_rows(), nowrap_first=True)))
        """),

        _role_md("study-audit-triage-read", """
        **결과 확인**
        - 실험이 필요한 항목은 W1(모드 전환 효과 분리)과 W4(개발 지도 반복 사용) 두 개이며, 13.2절과 13.3절이 그 결과다.
        - 13.4절은 13.2절에서 고르지 않은 모드가 빨랐던 두 칸을 시드 1~4로 다시 잰 확인이다.
        - 나머지 항목은 원고 서술 정정으로 처리했다. 봉인 시험 지도 사용, S2 문헌 기준선 실행, 코드 공개, 초록의 판정 서술은 연구 책임자 결정 항목이다.
        """),

        _role_md("study-audit-modelock-md", """
        #### 13.2 모드 고정 팔 비교 (W1, `val_v2` 30장, 시드 0, 두 정책)

        - 사전등록 8.2절의 모드 고정 팔 `HR`(중계 모드 R 고정)과 `HD`(직접 모드 D 고정)를 동결 계획 그대로 실행한 결과(`outputs/gen3/s3_modelock_20261207`)를 같은 시드의 `H`와 비교한다.
        - 비는 H/고정 팔이며 1 미만이면 `H`가 빠르다. '빠른 고정 모드' 열은 결과를 본 뒤 고른 사후 비교라 기술용이다.
        """),

        _role_code("study-audit-modelock", """
        # 이 셀이 하는 일: 조건별 H, HR, HD의 평균 D95와 H/HR, H/HD 비, 고정 팔과 같은 구조의 기존 팔 비 표를 보인다(읽기 전용).
        # 바꿔도 되는 값: 없음(보고 위치는 nbst.S3_MODELOCK_REPORT_REL).
        # 실행 시간 대략: 1초 미만.
        S3_AUDIT = globals().get("S3_AUDIT") or nbst.load_s3_audit_reports(ROOT)
        _ml_rows = nbst.s3_modelock_rows(S3_AUDIT["modelock"])
        if not _ml_rows:
            display(Markdown("모드 고정 비교 보고가 아직 없다(`s3_modelock_20261207/analysis/s3_modelock_report.json`)."))
        else:
            display(Markdown("**표 13.2-1. 모드 고정 팔과 RAH의 비교 (`val_v2`, 시드 0)**"))
            display(Markdown(nbc.table(_ml_rows, nowrap_first=True)))
            display(Markdown("**표 13.2-2. 구성요소를 맞춘 비교와 가장 빠른 기존 팔 대비 비: 고정 팔(또는 H)/기존 팔 (`val_v2`, 시드 0)**"))
            display(Markdown(nbc.table(nbst.s3_modelock_matched_rows(S3_AUDIT["modelock"]), nowrap_first=True)))
        """),

        _role_md("study-audit-modelock-read", """
        **결과 해석**
        - 빠른 링크 네 조건(`rate1e5`, `cluttered_degraded`, `wifi24_office`, `wifi5_office`)에서 `H`는 `HD`와 같은 궤적을 내고, `HR`과의 D95 비는 0.965~1.020이며 네 구간 모두 1을 포함한다.
        - 같은 네 조건에서 `HR`의 에피소드당 생성 응용 바이트는 `H`의 2.5~3.2배이므로, D 모드는 같은 속도를 훨씬 적은 생성 바이트로 낸다(링크 송신 바이트는 다중 홉 전달과 재전송이 더해져 `HR`의 0.84~1.40배다).
        - `rate1e4`에서 `H`의 D95는 `HR`(1.017, [0.998, 1.040])과도 `HD`(0.938, [0.866, 1.027])와도 구분되지 않지만, `HD`의 전달률은 79.8%로 `H`의 98.5%보다 낮고 평균 지연은 5.09초로 `H`의 1.65초보다 길다.
        - `loss30`에서는 부하 비가 D를 고르지만 `HR`이 더 빠르며, H/HR 1.132([1.015, 1.268])는 `HR`이 결정 수를 11.7% 줄인다는 뜻이고, 이는 D 모드 다중 홉 경로에서 프레임 손실이 누적되는 것과 일관된다(전달률 76.7% 대 98.0%).
        - 같은 조건에서 `HR`은 같은 중계 내용을 종단 확인 전송으로 보내는 `RS`보다 결정 수가 16.8% 적어(HR/RS 0.832, [0.774, 0.900]), 창 관리자와 TCP형 전송, 장부를 묶은 R 모드 구성이 손실 조건에서 이득을 낸다(`rate1e4`에서는 HR/RS 1.086).
        - `loss30`의 `HR`은 생성 바이트가 3.79 MB로 `H`(1.89 MB)의 2.0배이므로, 손실을 읽는 모드 규칙은 바이트 예산과 함께 둔다.
        - `sub_ghz_lowrate`에서는 부하 비가 R을 고르지만 `HD`가 더 빠르며, H/HD 1.089([1.048, 1.135])는 `HD`가 결정 수를 8.1% 줄인다는 뜻이고 생성 바이트도 2.37 MB로 `H`의 5.25 MB보다 적다.
        - 이 결과는 창 관리자의 게이트가 D 모드의 부하를 묶어 주는데 부하 비는 게이트 없는 직접 공유를 가정한다는 점과 일관된다(`HD`는 부하 비 최대 3.4에서도 전달률 99.3%).
        - `sub_ghz_lowrate`에서 `H`는 시간 전부를 R 모드로 보내므로 `HR`과 같은 궤적을 내며, 두 정책 모두 D95, 바이트, 전달률이 정확히 같다(H/HR 1.000, [1.000, 1.000]).
        - 구성요소를 맞춘 비교에서 `HD`는 같은 직접 구조의 재조정 `TCP`보다 `rate1e4`에서 0.832배, `sub_ghz_lowrate`에서 0.741배의 결정 수로 끝나며, 이 차이는 D 모드의 내용 처리와 창 관리자를 묶은 구성에서 나온다.
        - 부하 비 규칙은 용량 제한 조건과 빠른 링크를 나누고, `loss30`과 `sub_ghz_lowrate`에서는 고르지 않은 모드가 빠르므로 자기 연결의 프레임 손실과 대기열 상태를 함께 읽는 모드 규칙이 다음 개선이며, 위 두 값(11.7%, 8.1%)은 시드 0에서 잰 고정 팔의 이득이다(시드 1~4 확인은 13.4절).
        - `H`/고정 팔 비교와 '빠른 고정 모드' 열은 시드 0 한 개의 기술 비교이며 G3 판정을 바꾸지 않는다.
        """),

        _role_md("study-audit-unseen-md", """
        #### 13.3 조정 격자와 개발 세트 밖의 지도에서의 재측정 (W4, `train_v2` 12장, 시드 0, 두 정책)

        - 평가 실행기는 분할의 정렬 앞 N장만 받으므로 `train_v2` 앞 18장을 돌리고, 조정에 쓴 앞 6장을 뺀 12장(`synthetic_factory__n016_b110006`~`b110017`, 공장 계열)만 비교에 쓴다.
        - 같은 18장은 S1의 E0 탐색 비교(시드 0과 1, RAH 없음)에도 쓰였고 그 평균이 직접 모드의 확인 장부와 정지 상한의 근거가 됐으므로, 이 12장은 조정 격자와 개발 세트에 대해서만 독립이다.
        - 일곱 주 팔(`H`, `CUR`, `TCP`, `DDS`, `E2E`, `RP`, `RS`)의 설정은 동결 평가 계획을 그대로 쓰고 분할과 지도만 바꿨다(`outputs/gen3/s3_unseen_20261207`).
        """),

        _role_code("study-audit-unseen", """
        # 이 셀이 하는 일: 조정·개발 밖 지도 12장의 조건별 H/비교 팔 비와 최속 팔 대비 부족분, 초록 지표 요약 표를 보인다(읽기 전용).
        # 바꿔도 되는 값: 없음(보고 위치는 nbst.S3_UNSEEN_REPORT_REL).
        # 실행 시간 대략: 1초 미만.
        S3_AUDIT = globals().get("S3_AUDIT") or nbst.load_s3_audit_reports(ROOT)
        _un_rows = nbst.s3_unseen_rows(S3_AUDIT["unseen"], "unseen")
        if not _un_rows:
            display(Markdown("조정·개발 밖 지도 보고가 아직 없다(`s3_unseen_20261207/analysis/s3_unseen_report.json`)."))
        else:
            display(Markdown("**표 13.3-1. 조정·개발 밖 지도 12장에서 RAH와 비교 팔의 D95 비 (H/비교 팔, 95% 부트스트랩 구간)**"))
            display(Markdown(nbc.table(_un_rows, nowrap_first=True)))
            display(Markdown("**표 13.3-2. 초록 지표의 조정·개발 밖 지도 값과 조정 지도 값(참고)**"))
            display(Markdown(nbc.table(nbst.s3_unseen_summary_rows(S3_AUDIT["unseen"]), nowrap_first=True)))
        """),

        _role_md("study-audit-unseen-read", """
        **결과 해석**
        - `rate1e4`에서 `H`는 전대전 네 팔(`CUR`, `TCP`, `DDS`, `E2E`)보다 결정 수가 25.4~26.7% 적고, 네 구간이 모두 1 아래다.
        - `loss30`에서 `H`는 `CUR`보다 12.6% 적고(0.874, [0.776, 0.986]), 가장 빠른 `E2E`보다 1.1% 많다.
        - `sub_ghz_lowrate`에서 `H`는 일곱 팔 중 평균 D95가 가장 작지만, 지도 12장이라 `DDS`(0.979), `TCP`(0.887), `E2E`(0.845)와는 구간이 1을 포함하고 `CUR`(0.847, [0.722, 0.981])만 1 아래다.
        - 조건별 최속 팔 대비 `H`의 최대 부족분은 4.2%(`rate1e5`, `RS` 대비)이고, 중계 두 팔은 최소 11.5%, 전대전 네 팔은 최소 36.8% 부족한 조건이 있다.
        - 개발 지도 30장의 같은 지표(5.2%, 10.4%, 24.9%)와 순서가 같으므로, 조건마다 최속 팔 가까이 머무는 RAH의 성질은 조정 격자와 개발 세트 밖의 지도에서도 순서 수준에서 유지된다(최대 부족분이 나온 조건은 개발 지도의 `loss30`에서 `rate1e5`로 바뀐다).
        - 범위는 공장 계열 한 종류, 시드 0, 두 정책이며, 계열 일반화는 봉인 시험 분할(`test_family`)의 몫이다.
        """),

        _role_md("study-audit-seeds-md", """
        #### 13.4 빠른 고정 모드의 시드 1~4 확인 (`val_v2` 30장, 두 정책)

        - 13.2절에서 부하 비가 고르지 않은 모드가 더 빨랐던 두 칸(`loss30`의 `HR`, `sub_ghz_lowrate`의 `HD`)을 발견에 쓰지 않은 시드 1~4로 다시 쟀다(`outputs/gen3/s3_modelock_seeds_20261207`).
        - 판단 기준은 실행 전에 `docs/research/proposal/20261207_s3_modelock_seeds_protocol.md`에 고정했다: H/고정 팔 비의 95% 구간 하한이 1보다 크고, 두 정책의 점 비가 모두 1보다 크면 확인이다.
        - 같은 두 조건에서 다른 고정 팔은 `H`와 같으므로(`loss30`에서 `H`는 늘 D, `sub_ghz_lowrate`에서 늘 R) 실행하지 않았고, `H`와 기존 여섯 팔은 본 평가의 같은 시드 단위를 쓴다.
        - 이 표의 비는 H/고정 팔이라 1보다 크면 고정 팔이 빠르다(13.2절 표와 방향이 같다).
        """),

        _role_code("study-audit-seeds", """
        # 이 셀이 하는 일: 두 칸의 시드 묶음별 H/고정 팔 비와 사전 기준 판정, 시드 1~4에서 고정 팔과 H의 기존 여섯 팔 대비 비를 보인다(읽기 전용).
        # 바꿔도 되는 값: 없음(보고 위치는 nbst.S3_MODELOCK_SEEDS_REPORT_REL).
        # 실행 시간 대략: 1초 미만.
        if not hasattr(nbst, "s3_modelock_seeds_rows"):
            nbst = importlib.reload(nbst)
        S3_AUDIT = nbst.load_s3_audit_reports(ROOT)
        _sd_rows = nbst.s3_modelock_seeds_rows(S3_AUDIT["modelock_seeds"])
        if not _sd_rows:
            display(Markdown("시드 1~4 확인 보고가 아직 없다(`s3_modelock_seeds_20261207/analysis/s3_modelock_seeds_report.json`)."))
        else:
            display(Markdown("**표 13.4-1. 빠른 고정 모드의 시드 묶음별 H/고정 팔 비와 사전 기준 판정 (`val_v2`)**"))
            display(Markdown(nbc.table(_sd_rows, nowrap_first=True)))
            display(Markdown("**표 13.4-2. 시드 1~4에서 고정 팔과 H의 기존 여섯 팔 대비 D95 비 (앞의 팔/기존 팔, 95% 부트스트랩 구간)**"))
            display(Markdown(nbc.table(nbst.s3_modelock_seeds_baseline_rows(S3_AUDIT["modelock_seeds"]), nowrap_first=True)))
        """),

        _role_md("study-audit-seeds-read", """
        **결과 해석**
        - 두 칸 모두 사전 기준을 통과했다.
        - `loss30`에서 H/HR은 시드 1~4 합산 1.060([1.027, 1.094])이고, 정책별 점 비는 FP 1.039, FP+C 1.084, 시드별 점 비는 1.036~1.103이다.
        - `sub_ghz_lowrate`에서 H/HD는 1.083([1.059, 1.108])이고, 정책별 점 비는 FP 1.078, FP+C 1.090, 시드별 점 비는 1.027~1.114이다.
        - 시드 0 값(1.132, 1.089)은 13.2절과 똑같이 재현됐고, 시드 0~4 합산은 1.075와 1.084다.
        - `loss30`의 `HR`은 가장 빠른 기존 팔 `TCP`와 같은 수준이고(0.990, [0.963, 1.017]), 나머지 다섯 기존 팔보다는 구간이 모두 1 아래다.
        - 같은 조건, 같은 시드에서 `H`는 `TCP`보다 5.0% 느리므로(1.050, [1.014, 1.090]), 손실을 읽어 R로 가는 규칙은 RAH가 유일하게 뒤지는 이 차이를 메운다.
        - `sub_ghz_lowrate`의 `HD`는 가장 빠른 기존 팔 `RS`보다 결정 수가 13.2% 적고(0.868, [0.838, 0.899]), 기존 여섯 팔 모두와 구간이 1 아래다.
        - `HD`의 생성 바이트는 `CUR`의 0.47배, `H`의 0.45배이고, 최소 지식 로봇의 끝 지식 비율은 0.942로 `H`의 0.317보다 높다.
        - `loss30`의 `HR`은 전달률이 97.9%로 `H`의 75.0%보다 높지만, 생성 바이트가 `CUR`의 1.45배라 S3 바이트 기준(1.2배)을 넘으므로 이 규칙은 바이트 예산과 함께 둔다.
        - 사전 기준표에 따라 두 규칙(손실을 읽어 R로 가는 규칙, sub-GHz에서 D를 허용하는 규칙)을 함께 Gen.3.8 개정안으로 올리며, 채택은 연구 책임자가 정한다.
        - 이 비교는 G3 판정과 별개인 기술 비교이며 G3 결과(FAIL)를 바꾸지 않는다.
        """),

        # ------------------------------------------------------------------------------------ 14. S4 사전등록 (Gen.3.8)
        _role_md("study-s4-md", """
        ### 14. S4: Gen.3.8 모듈형 모드 규칙 사전등록과 기존 방법 비교 결과

        - 이 절은 13.4절에서 확인한 손실을 읽어 R로 가는 규칙(L)과 바이트 예산(B)을 독립 모듈 둘로 나눈 Gen.3.8 개정안의 사전등록과 그 평가 결과를 보인다.
        - sub-GHz에서 D를 허용하는 규칙(G, `mod_reach`)은 0단계 시운전에서 신호 분리에 실패해 v1.1에서 평가 설계에서 뺐다. G의 구현은 코드에 남고 모든 팔에서 `off`다.
        - 근거 문서는 `docs/research/proposal/20261207_gen38_prereg.md`와 같은 이름의 사양 JSON이고, 독립 감사 보고는 `docs/research/audit/20261207_gen38_prereg_audit/`에 있다.
        - 결과 문서는 `docs/research/proposal/20261216_s4_results.md`이며, 이 절의 표는 판정기가 쓴 판정 보고를 그대로 옮긴다.
        - 원래 설계는 2² 요인 배치 네 팔(H38 = L과 B, H37 = 모두 끔, H-L, H-B)을 같은 표본에서 돌려 모듈별 D95 기여와 바이트 기여를 따로 읽는 것이었다.
        - 조정 첫 단계(tune_a)의 무익 검사가 FAIL-FUTILE로 끝나, 사전등록 9.7절에 미리 적어 둔 경로를 따랐다.
            - 무익 검사는 조정 자료에서 제안 팔이 목표 조건 이득을 낼 가망이 없으면 평가를 멈추는 사전 규칙이다.
            - 9.7절 경로는 모듈을 모두 끈 H37(S3 하이브리드 RAH)을 제안 팔로 두고 기존 지도 공유 방법 네 종과 비교하는 G2r 판정만 돌린다.
            - G4와 G3r은 통계 없이 FAIL(FAIL-FUTILE)로 기록하고 평가하지 않았다.
        - 평가는 2026-12-15 19:32부터 2026-12-16 09:43까지 14.2시간 동안 `val_v2` 30장, 새 시드 5~9, 정책 R1과 R1+AB로 175조각(팔 5 x 조건 7 x 시드 5)을 돌렸다.
        - 14.1~14.3절은 사전등록 내용과 판정 첫 줄, 14.4절은 G2r 판정 결과, 14.5절은 팔별 평균 지표와 다음 연구(S5)로의 연결을 보인다.

        #### 14.1 모듈, 팔, 단계 상태
        """),

        _role_code("study-s4-prereg", """
        # 이 셀이 하는 일: S4 사전등록 사양 JSON을 읽어 단계와 감사 상태, 모듈 정의(L, B), 요인 배치 네 팔, 비교 팔 표를 보인다(읽기 전용).
        # 바꿔도 되는 값: 없음(사양 위치는 nbst.S4_PREREG_REL).
        # 실행 시간 대략: 1초 미만.
        import importlib
        from IPython.display import Markdown, display
        from sim2d_gen3.nbtools import studies as nbst

        if not hasattr(nbst, "load_s4_prereg"):
            nbst = importlib.reload(nbst)
        S4_PREREG = nbst.load_s4_prereg(ROOT)
        if not S4_PREREG:
            display(Markdown("S4 사전등록 사양 파일을 읽지 못했다(`docs/research/proposal/20261207_gen38_prereg.json`)."))
        else:
            display(Markdown("**표 14.1-1. S4 사전등록 단계와 독립 감사 상태**"))
            display(Markdown(nbc.table(nbst.s4_status_rows(S4_PREREG), nowrap_first=True)))
            display(Markdown("**표 14.1-2. Gen.3.8 평가 모듈 정의 (기본 `off`, `shadow`는 기록만, `on`은 모드와 송신을 바꾼다. G는 v1.1에서 평가 설계에서 뺐다)**"))
            display(Markdown(nbc.table(nbst.s4_module_rows(S4_PREREG), nowrap_first=True)))
            display(Markdown("**표 14.1-3. 제안 계열 2² 요인 배치 (모듈 값은 조정에서 고른 하나를 네 팔이 함께 쓴다, G는 모든 팔에서 `off`)**"))
            display(Markdown(nbc.table(nbst.s4_factorial_rows(S4_PREREG), nowrap_first=True)))
            display(Markdown("**표 14.1-4. 비교 팔 (전송 규약 여섯, 기존 지도 공유 방법 넷, 보조 셋)**"))
            display(Markdown(nbc.table(nbst.s4_comparator_rows(S4_PREREG), nowrap_first=True)))
        """),

        _role_md("study-s4-prereg-read", """
        **결과 확인**
        - 표 14.1-1의 단계는 2이고 2단계 동결 행에 조정 선택(`selected`)과 평가 계획(`plans`)이 기록되어 있으므로, 조정과 평가 설정이 결과를 보기 전에 고정된 상태다.
        - v0.1 독립 감사의 지적 12건을 v0.2에 반영해 재감사 PASS를 받았고(권고 4건은 v0.2.1에 반영), v1.1 개정(G 제외와 DC 메모리 수정)도 독립 재감사 PASS를 받았다(표 14.1-1의 감사 행).
        - v1.2 조정 동결은 독립 감사 PASS를 받았다(표 14.1-1의 감사 행).
        - v1.3 9.7절 경로 개정도 평가 행을 읽기 전에 독립 감사 PASS를 받았다(사전등록 개정 이력, `docs/research/audit/20261215_gen38_v13_audit/audit_report.md`).
        - 표 14.1-3에서 H37은 모듈을 모두 끈 팔로 S3의 H와 같은 옵션을 쓰므로 Gen.3.7 기준 역할을 한다.
        - H-L과 H-B는 모듈 하나만 켠 효과(하나 더하기)와 H38에서 다른 모듈을 끈 효과(하나 빼기)를 함께 보인다. 모듈이 둘이라 하나 더하기 팔과 하나 빼기 팔이 같은 팔이다.
        - 표 14.1-2의 G는 평가 설계에서 빠졌으므로 표에 없다(사전등록 15절 결정 7).
        - 기존 지도 공유 방법 네 종은 S2 명세 v3.1의 이식 구현이며 S4 조정에서 처음 조정한다.
        """),

        _role_md("study-s4-gates-md", """
        #### 14.2 판정 칸과 사전 예상

        - 세 판정은 결과를 보기 전에 칸과 문턱을 고정했으며, 통과 조건 열은 사양 JSON의 규칙 문자열을 그대로 옮긴 것이다.
        - 사전 예상 표는 결과를 보기 전에 적은 예보이며 판정에 쓰지 않고 결과를 본 뒤에도 고치지 않는다.
        """),

        _role_code("study-s4-gates", """
        # 이 셀이 하는 일: G4 부분별 칸과 통과 조건, 세 판정 요약, 사전 예상과 위험 칸 예보, 실행 규모 표를 보인다(읽기 전용).
        # 바꿔도 되는 값: 없음.
        # 실행 시간 대략: 1초 미만.
        S4_PREREG = globals().get("S4_PREREG") or nbst.load_s4_prereg(ROOT)
        if not S4_PREREG:
            display(Markdown("S4 사전등록 사양 파일을 읽지 못했다."))
        else:
            display(Markdown("**표 14.2-1. G4 개정 채택 판정의 부분별 칸과 통과 조건 (모두 교집합, 다중성 보정 없음)**"))
            display(Markdown(nbc.table(nbst.s4_g4_rows(S4_PREREG), nowrap_first=True)))
            display(Markdown("**표 14.2-2. 세 판정의 역할과 칸 수**"))
            display(Markdown(nbc.table(nbst.s4_verdict_rows(S4_PREREG), nowrap_first=True)))
            display(Markdown("**표 14.2-3. 사전 예상과 위험 칸 예보 (사전등록 11절, 판정과 무관)**"))
            display(Markdown(nbc.table(nbst.s4_pre_expectation_rows(), nowrap_first=True)))
            display(Markdown("**표 14.2-4. 실행 규모 (사전등록 13절, 기존 방법과 NM의 에피소드 시간은 미측정 가정)**"))
            display(Markdown(nbc.table(nbst.s4_scale_rows(S4_PREREG), nowrap_first=True)))
        """),

        _role_md("study-s4-gates-read", """
        **결과 확인**
        - G4는 목표 조건의 개정 이득(a), 모듈별 기여(b-L, b-B), 바이트(c), H37 대비 무회귀(d, d-cens), 비목표 조건 오작동 없음(e)을 모두 만족해야 통과한다(v1.1은 69칸).
        - (b-L)은 묶은 주효과의 우위에 더해 정책별 점추정과 하나 빼기 비가 1.00 이하여야 하므로, 다른 배경에서 생긴 이득에 끌려 통과하는 경우를 막는다. (b-B)는 하나 빼기 비로 직접 판정한다.
        - G3r은 G3 규칙을 문턱 그대로 다시 적용하는 보고용 판정이고, Gen.3.8 채택은 G4만 정한다.
        - 사전 예상 표는 30% 손실 대 TCP 우위(G3r a)를 R 고정 상한이 TCP와 같은 수준(0.990)인 칸으로 미리 적어 두었다.
        """),

        _role_md("study-s4-report-md", """
        #### 14.3 판정 보고와 모듈 기여 요약

        - 세 판정의 첫 줄과 모듈 기여 요약을 판정 보고(`outputs/gen3/s4_eval_20261215/analysis/g4_report.json`)에서 그대로 옮긴다.
        - `S4_EVAL_SUBDIR`가 `None`이면 `outputs/gen3/s4_eval_*` 가운데 이름순 마지막 폴더를 찾는다.
        - 원본 행(125 MB)은 WSL에 두고 Windows에는 판정 보고와 대기열 기록만 복사했으므로, 이 셀은 판정 보고만 읽는다.
        """),

        _role_code("study-s4-report", """
        # 이 셀이 하는 일: S4 판정 보고를 찾아 세 판정의 첫 줄, 모듈 기여 요약, 연구 책임자 결정 항목 표를 보인다(읽기 전용).
        # 바꿔도 되는 값: S4_EVAL_SUBDIR
        # 실행 시간 대략: 1초 미만.
        S4_EVAL_SUBDIR = None

        S4_PREREG = globals().get("S4_PREREG") or nbst.load_s4_prereg(ROOT)
        S4_REPORT = nbst.find_s4_eval_report(ROOT, S4_EVAL_SUBDIR)
        if S4_REPORT["report"] is None:
            display(Markdown("저장된 S4 판정 보고가 아직 없다(`outputs/gen3/s4_eval_*/analysis/g4_report.json`). 아래 표의 결과 칸은 평가 전이다."))
        else:
            display(Markdown(f"판정 보고: `{S4_REPORT['file']}`"))
        display(Markdown("**표 14.3-1. 세 판정의 첫 줄 (보고 원문)**"))
        display(Markdown(nbc.table(nbst.s4_first_line_rows(S4_REPORT["report"]), nowrap_first=True)))
        display(Markdown("**표 14.3-2. 모듈 기여 요약 (같은 요인 배치와 같은 부트스트랩 색인 행렬)**"))
        display(Markdown(nbc.table(nbst.s4_module_contribution_rows(S4_PREREG, S4_REPORT["report"]), nowrap_first=True)))
        display(Markdown("**표 14.3-3. 연구 책임자 결정 항목 (사전등록 15절, 항목 7은 v1.1에서 추가)**"))
        display(Markdown(nbc.table(nbst.s4_pi_decision_rows(), nowrap_first=True)))
        """),

        _role_md("study-s4-report-read", """
        **결과 확인**
        - 표 14.3-1의 첫 줄은 G4와 G3r이 FAIL(FAIL-FUTILE, 평가 안 함), G2r이 FAIL(FAIL-NEG, FAIL-KNOW)이다.
        - G2r의 두 실패 코드는 sub-GHz 조건의 두 약점에서 나왔으며, 칸별 내용은 14.4절에서 본다.
        - 9.7절 경로는 요인 배치 네 팔을 돌리지 않았으므로 표 14.3-2의 결과 칸은 "계산 안 함(G4 FAIL-FUTILE)"이다.
        - 따라서 이번 평가는 Gen.3.8 모듈(L, B)의 기여에 대해 아무 주장도 하지 않는다.
        - 표 14.3-3의 항목 1~6은 2026-12-08에, 항목 7(G 모듈 제외)은 2026-12-12에, 항목 8(9.7절 경로)은 2026-12-15에 연구 책임자가 정했다.
        """),

        # ------------------------------------------------------------------------------------ 14.4 G2r 판정 결과
        _role_md("study-s4-g2r-md", """
        #### 14.4 G2r 판정 결과: H37 대 기존 지도 공유 방법

        - G2r은 제안 팔 H37을 S2의 기존 지도 공유 방법 네 종과 일곱 링크 조건에서 비교하는 판정이다.
            - MB는 MARBLE형(광고와 차분 교환), MO는 MOCHA형(삽입과 주기 동기), DC는 δ-CRDT형(변화분 병합), SH는 Shi형(점유 격자 묶음 동기)이다.
            - 기준선마다 전송과 설정은 S4 조정(`train_v2`)에서 사전 규칙으로 하나씩 골랐다.
        - 비는 R(H37 : B) = Σ D95(H37) / Σ D95(B)이며, 지도 30장과 시드 5개에 걸친 합의 비다.
            - D95는 팀이 아는 자유 칸이 95%에 이른 결정 수이고, 비가 1보다 작으면 H37이 더 적은 결정으로 95%에 닿는다(더 빠르다).
            - 95% 구간은 지도 단위 부트스트랩(B = 10,000)으로 구했고, 판정 칸마다 같은 재표집 색인 행렬을 쓴다.
        - K25는 25결정 시점에 가장 적게 아는 로봇 하나의 지식(정답 자유 칸 중 자기가 아는 비율)이며, 지식 칸의 비는 1보다 클수록 H37의 최저 로봇이 더 많이 안다.
        - 풀링은 정책 R1과 R1+AB를 합친 칸이다.
        - 통과 조건 열은 사양 JSON의 규칙 문자열을 그대로 옮긴 것이며, 검열 보호 규칙의 `c_H38`은 9.7절 경로에서 제안 팔 H37의 검열률을 뜻한다.
        """),

        _role_code("study-s4-g2r", """
        # 이 셀이 하는 일: S4 판정 보고에서 G2r 상태, 칸 종류별 통과 수, 10 kbit/s 우위, 실패 칸, 조건별 비 표, 보조 가설, 교환 완료율, 비 그림을 보인다(읽기 전용).
        # 바꿔도 되는 값: S4_G2R_POLICY("pooled", "R1", "R1+AB": 표 14.4-4, 14.4-5와 그림의 정책)
        # 실행 시간 대략: 1~2초.
        import importlib

        if not hasattr(nbst, "s4_g2r_summary_rows"):
            nbst = importlib.reload(nbst)
        S4_G2R_POLICY = "pooled"

        S4_PREREG = globals().get("S4_PREREG") or nbst.load_s4_prereg(ROOT)
        S4_REPORT = globals().get("S4_REPORT") or nbst.find_s4_eval_report(ROOT, None)
        _rep = S4_REPORT["report"]
        if _rep is None:
            display(Markdown("저장된 S4 판정 보고가 없다(`outputs/gen3/s4_eval_*/analysis/g4_report.json`)."))
        else:
            _pol = nbst.S4_POLICY_LABELS.get(S4_G2R_POLICY, S4_G2R_POLICY)
            display(Markdown("**표 14.4-1. G2r 판정 상태 (보고 원문)**"))
            display(Markdown(nbc.table(nbst.s4_g2r_status_rows(_rep), nowrap_first=True)))
            display(Markdown("**표 14.4-2. 칸 종류별 통과 수 (모든 칸이 통과해야 G2r 통과)**"))
            display(Markdown(nbc.table(nbst.s4_g2r_summary_rows(_rep, S4_PREREG), nowrap_first=True)))
            display(Markdown("**표 14.4-3. 핵심 목표 조건 10 kbit/s의 우위 (풀링, 비 R(H37 : 기준선), 1 미만이면 H37이 빠름)**"))
            display(Markdown(nbc.table(nbst.s4_g2r_superiority_rows(_rep), nowrap_first=True)))
            display(Markdown(f"**표 14.4-4. 조건별 D95 비 ({_pol}, 1 미만이면 H37이 빠름, \\"(실패)\\"는 무해 칸 실패)**"))
            display(Markdown(nbc.table(nbst.s4_g2r_matrix_rows(_rep, "no_harm", S4_G2R_POLICY), nowrap_first=True)))
            display(Markdown(f"**표 14.4-5. 조건별 K25 비 ({_pol}, 1 초과면 H37의 최저 로봇이 더 앎, \\"(실패)\\"는 지식 칸 실패)**"))
            display(Markdown(nbc.table(nbst.s4_g2r_matrix_rows(_rep, "knowledge", S4_G2R_POLICY), nowrap_first=True)))
            display(Markdown("**표 14.4-6. 무해 칸 실패 (정책별과 풀링)**"))
            display(Markdown(nbc.table(nbst.s4_g2r_failed_rows(_rep, "no_harm"), nowrap_first=True)))
            display(Markdown("**표 14.4-7. 지식 칸 실패 (정책별과 풀링)**"))
            display(Markdown(nbc.table(nbst.s4_g2r_failed_rows(_rep, "knowledge"), nowrap_first=True)))
            display(Markdown("**표 14.4-8. 사전 지정 보조 가설 (sub-GHz와 30% 손실의 우위, 8칸 Holm, 판정과 별개)**"))
            display(Markdown(nbc.table(nbst.s4_g2r_secondary_rows(_rep), nowrap_first=True)))
            display(Markdown("**표 14.4-9. 10 kbit/s 교환 완료율 (S2 명세 12.3절, 300 에피소드 합)**"))
            display(Markdown(nbc.table(nbst.s4_g2r_exchange_rows(_rep), nowrap_first=True)))
            display(Markdown(f"**그림 14.4-1. 조건별 D95 비와 K25 비 ({_pol}, 초록은 통과, 빨강은 실패)**"))
            display(_fig := nbst.s4_g2r_ratio_figure(_rep, S4_G2R_POLICY))
            del _fig
        """),

        _role_md("study-s4-g2r-read", """
        **결과 해석**
        - 핵심 목표 조건인 10 kbit/s에서 H37은 네 기준선 모두보다 빨랐다(표 14.4-3).
            - 비는 MB 0.915, MO 0.784, DC 0.731, SH 0.813이며, 네 칸 모두 p_sup < 0.0001이고 Holm 개별 우위 문장 대상이다.
            - 평균 D95로 보면 H37 67.5결정, MB 73.8, MO 86.1, DC 92.4, SH 83.1결정이다.
            - 정책 R1과 R1+AB 각각에서도 같은 방향이므로, 한 정책에만 기댄 우위가 아니다.
        - 사전 지정 보조 가설에서도 sub-GHz의 MB, DC, SH 대비와 30% 손실의 네 기준선 대비, 모두 7칸이 Holm 기각되었다(표 14.4-8).
        - 무해 84칸 중 82칸이 통과했고, 82칸 모두 점추정이 1.00 미만이다(표 14.4-4).
            - 실패 2칸은 sub-GHz의 MO 대비 R1(1.032)과 풀링(0.986)이며, 구간 위쪽이 무해 문턱 1.05를 넘었다(표 14.4-6).
            - 두 칸은 H37의 검열 에피소드 하나(150개 중 1개)에 기대는 "검열 의존" 칸이고, 같은 조건의 R1+AB 칸은 0.937로 통과했다.
        - 최저 로봇 지식 K25는 84칸 중 69칸이 통과했다(표 14.4-5).
            - 다섯 조건(10 kbit/s, 100 kbit/s, 30% 손실, 사무실 2.4 GHz, 사무실 5 GHz)에서는 H37의 K25가 네 기준선 모두보다 높다(비 1.08~5.33).
            - 실패 15칸 중 12칸은 sub-GHz의 네 기준선 대비이고, 3칸은 혼잡 Wi-Fi의 SH 대비(0.903)다.
        - 검열 보호 56칸, 기준선 검열 56칸, 교환 완료율 4칸은 모두 통과했다(표 14.4-2, 14.4-9).
        - 정리하면, H37은 목표 조건에서 최신 기준선 네 종보다 8.5~26.9% 빠르고, 판정을 FAIL로 만든 것은 sub-GHz에서 가장 뒤처진 로봇 하나의 지식이다.
        - 이 결과는 개발 세트(`val_v2`) 새 시드 비교이며, 봉인 시험 세트는 열지 않았다.
        """),

        # ------------------------------------------------------------------------------------ 14.5 팔별 평균 지표
        _role_md("study-s4-arms-md", """
        #### 14.5 팔별 평균 지표와 다음 연구(S5)로의 연결

        - 판정 보고의 팔별 평균(지도 30장 x 시드 5개, 정책별 150 에피소드, 풀링 300 에피소드)을 조건별로 보인다.
        - 생성 응용 바이트는 에피소드 동안 응용 계층이 만든 지도 공유 메시지의 바이트 합이며, 판정 칸이 아닌 보고용 지표다.
        - 검열률은 지평 1,200결정 안에 95%에 닿지 못한 에피소드의 비율이다.
        """),

        _role_code("study-s4-arms", """
        # 이 셀이 하는 일: 판정 보고의 팔별 평균 D95, K25, 에피소드 생성 바이트, 25결정까지 생성 바이트, 검열률을 조건별 표로 보인다(읽기 전용).
        # 바꿔도 되는 값: S4_ARM_POLICY("pooled", "R1", "R1+AB")
        # 실행 시간 대략: 1초 미만.
        S4_ARM_POLICY = "pooled"

        _rep = (globals().get("S4_REPORT") or nbst.find_s4_eval_report(ROOT, None))["report"]
        if _rep is None:
            display(Markdown("저장된 S4 판정 보고가 없다."))
        else:
            _pol = nbst.S4_POLICY_LABELS.get(S4_ARM_POLICY, S4_ARM_POLICY)
            for _k, (_metric, (_label, _fmt, _scale)) in enumerate(nbst.S4_ARM_METRICS.items(), start=1):
                display(Markdown(f"**표 14.5-{_k}. 팔별 평균 {_label} ({_pol})**"))
                display(Markdown(nbc.table(nbst.s4_arm_metric_rows(_rep, _metric, S4_ARM_POLICY), nowrap_first=True)))
        """),

        _role_md("study-s4-arms-read", """
        **결과 해석**
        - D95는 일곱 조건 모두에서 H37이 다섯 팔 중 가장 작다(표 14.5-1).
        - sub-GHz에서 H37의 K25는 0.113으로 MB 0.421, MO 0.400, SH 0.316보다 낮고, 다른 여섯 조건에서는 H37의 K25가 다섯 팔 중 가장 높거나 SH 다음이다(표 14.5-2).
            - sub-GHz는 16대가 채널 하나를 나눠 쓰는 저속 조건이고, S4 조정 자료에서 H37은 이 조건에서 늘 R(1홉 이웃 중계) 모드였다(R 모드 비율 1.000).
            - 이웃 중계는 팀 전체의 지식을 빨리 모으지만 멀리 떨어진 로봇 하나에게 지도가 늦게 닿을 수 있다(조정 자료의 관찰이며 인과를 확인한 것은 아니다).
        - 에피소드 생성 바이트는 sub-GHz에서 H37이 다섯 팔 중 가장 적고(5.62 MB), 10 kbit/s에서는 DC보다 적고 MB, MO, SH보다 많다(표 14.5-3).
        - 같은 S4 조정 자료에서 모듈 L과 B를 함께 켠 팔(H38_01)은 sub-GHz의 최저 로봇 지식을 0.284에서 0.637로 올렸고, 조정 문서는 이를 B의 효과로 보았다.
        - 다음 연구 S5의 제안 P5는 H37에 바이트 예산 B를 더한 팔이며, S5의 G5 판정의 지식 칸이 이 약점을 메우는지를 사전등록된 규칙으로 검증한다.
        - S5 규칙은 S4 결과를 열기 전에 커밋했고(`dc7559a`), 이 결과를 보고 바꾸지 않는다.
        """),

        # ------------------------------------------------------------------------------------ 15. 상황별 비교군 반복
        _role_md("study-inter-grid-md", """
        ### 15. 상황별 비교군 반복 결과 (규칙, 고장, 통신 방식, 시연용)

        - 이 절은 `05_mockup` 8절의 비교군을 지도 여러 장과 시드 여러 개에서 반복해, 에피소드 하나의 우연을 줄인 평균을 보인다.
        - 비교군은 세 가지이며 기준 변형(R1+AB, 통신 팔 H37, 고장 없음)을 함께 써서 모두 11개 변형이다.
            - 규칙 비교군은 규칙 없음(R1), 규칙 A만(R1+A), 규칙 A와 B(R1+AB)다.
            - 고장 비교군은 고장 없음, 구동부 고장 2대, 셧다운 1대, 구동부 고장 2대와 셧다운 1대다.
            - 통신 방식 비교군은 CUR(전체 쌍 공유), H37(S3 하이브리드 RAH), MB(MARBLE형), MO(MOCHA형), DC(δ-CRDT형), SH(Shi형)다.
        - 상호작용의 뜻(양보, 기다림, 밀어내기, 물러남, 간격 유지, 중계 필요)과 고장의 동작은 `05_mockup` 8.1절의 표와 같다.
        - 반복 범위는 결과를 보기 전에 정한 규칙으로 고른다.
            - S4 평가 계획(`val_v2`)의 앞 지도 세 장과 앞 평가 시드 두 개(5, 6)이며, 16대, 지평 1,200결정, 조건 10 kbit/s다.
            - 통신 팔의 설정은 S4 사전등록 사양 JSON에 동결된 값이고, 고장 일정은 S5 사전등록의 F1 규칙(고장 시점 16결정)이다.
        - 봉인 시험 세트, S5 평가 시드(10~14), S5의 새 팔은 쓰지 않으며, 도구가 고르려 하면 거부한다.
        - S5의 규칙과 판정은 이미 동결되어 있고, 이 절의 결과로 바꾸지 않는다.
        - 기록이 없으면 `RUN_SCENARIO_GRID = True`로 바꿔 이 커널에서 재생한다.
            - 저장 위치는 `outputs/gen3/scenario_grid_20261216/playback/`이고, 같은 설정의 기록은 다시 돌리지 않고 읽는다.
            - 지도 3장 x 시드 2개 x 11개 변형은 66 에피소드이며 1~2시간 걸린다.
            - 기록을 작게 두려고 지도 프레임은 처음과 끝만 남기므로, 이 절의 기록으로는 GIF를 만들지 않는다.
            - 에피소드마다 시작 전에 공용 점검(동시 재생 수, GPU 소속, 커밋, `cpu_gate`)을 하고, 통과하지 못하면 그 뒤로는 재생하지 않는다.
        - 평균은 6 에피소드의 기술 통계이며 판정이나 논문 수치로 쓰지 않는다.
        """),

        _role_code("study-inter-grid", """
        # 이 셀이 하는 일: 지도 3장 x 시드 2개에서 비교군 11개 변형의 재생 기록을 읽어 비교군마다 평균 표와 에피소드 점 그림을 보인다(RUN_SCENARIO_GRID=True면 기록이 없는 것만 재생해 저장한다).
        # 바꿔도 되는 값: RUN_SCENARIO_GRID, RERUN_SCENARIO_GRID, SCENARIO_GRID_GROUPS, SCENARIO_GRID_CONDITION, SCENARIO_GRID_MAPS, SCENARIO_GRID_SEEDS
        # 실행 시간 대략: 저장본 읽기 5~30초, 켜면 에피소드당 1분 안팎(66 에피소드 1~2시간)
        import importlib
        from sim2d_gen3.nbtools import interactions as nbi
        from sim2d_gen3.nbtools import studies as nbst

        nbs = importlib.reload(nbs) if not hasattr(nbs, "rules_kwargs") else nbs
        nbi = importlib.reload(nbi) if not hasattr(nbi, "grid_plans") else nbi
        RUN_SCENARIO_GRID = False         # True면 기록이 없는 에피소드만 재생해 저장한다
        RERUN_SCENARIO_GRID = False       # True면 기록이 있어도 다시 재생한다(RUN_SCENARIO_GRID도 켜야 한다)
        SCENARIO_GRID_GROUPS = ("rules", "faults", "comm")
        SCENARIO_GRID_CONDITION = "rate1e4"
        SCENARIO_GRID_MAPS, SCENARIO_GRID_SEEDS = 3, 2   # S4 평가 계획의 앞에서부터 몇 장, 몇 개
        SCENARIO_GRID_ROBOTS, SCENARIO_GRID_HORIZON = 16, 1200

        S4_PREREG = globals().get("S4_PREREG") or nbst.load_s4_prereg(ROOT)
        SCENARIO_GRID_PLANS = nbi.grid_plans(ROOT, S4_PREREG, n_maps=SCENARIO_GRID_MAPS, n_seeds=SCENARIO_GRID_SEEDS,
                                             groups=SCENARIO_GRID_GROUPS, condition=SCENARIO_GRID_CONDITION,
                                             n_robots=SCENARIO_GRID_ROBOTS)
        SCENARIO_GRID_DIR = nbc.output_dir(nbi.SCENARIO_GRID_REL, root=ROOT) / "playback"     # 경로만 정한다
        _out = nbi.run_grid(ROOT, SCENARIO_GRID_PLANS, SCENARIO_GRID_DIR, run=RUN_SCENARIO_GRID,
                            rerun=RERUN_SCENARIO_GRID, horizon=SCENARIO_GRID_HORIZON)
        SCENARIO_GRID = _out["records"]
        display(Markdown(f"**반복 범위:** 집합 `{SCENARIO_GRID_PLANS[0]['split']}`, 조건 "
                         f"{nbi.COND_LABELS[SCENARIO_GRID_CONDITION]}, {SCENARIO_GRID_ROBOTS}대, 지평 {SCENARIO_GRID_HORIZON}결정, "
                         f"변형 {len(SCENARIO_GRID_PLANS[0]['variants'])}개"))
        if _out["stopped"]:
            display(Markdown(f"**{_out['stopped'][0]}부터 재생하지 않았다(점검 실패)**"
                             + "".join(f"<br>- {r}" for r in _out["stopped"][1])))
        display(Markdown("**표 15-1. 지도와 시드별 기록 상태**"))
        display(Markdown(nbc.table(_out["status"], nowrap_first=True)))
        if not any(SCENARIO_GRID.values()):
            print("저장된 기록이 없다. RUN_SCENARIO_GRID = True로 바꿔 다시 실행한다.")
        else:
            for _k, _g in enumerate(SCENARIO_GRID_PLANS[0]["groups"], start=2):
                display(Markdown(f"**표 15-{_k}. {nbi.GROUP_TITLES[_g]} 반복 평균 (기술 통계, 판정 아님)**"))
                display(Markdown(nbc.table(nbi.grid_rows(SCENARIO_GRID_PLANS, SCENARIO_GRID, _g), nowrap_first=True)))
                display(Markdown(f"**그림 15-{_k - 1}. {nbi.GROUP_TITLES[_g]}: 에피소드별 D95, K25, 셋째 지표**"))
                display(_fig := nbi.grid_figure(SCENARIO_GRID_PLANS, SCENARIO_GRID, _g))
                del _fig
        """, HEAVY),

        _role_md("study-inter-grid-read", """
        **결과 확인**
        - 표 15-1의 기록 있음 열이 모두 11/11이면 반복이 끝난 것이며, 일부만 있으면 평균 표의 에피소드 열이 6보다 작게 나온다.
        - D95 평균은 검열된 에피소드를 지평(1,200결정)으로 넣어 계산하므로, 검열 열이 0이 아니면 실제 평균보다 작게 나온 값이다.
        - 그림의 점 하나가 에피소드 하나이고 가로선이 평균이므로, 점이 넓게 퍼진 변형은 지도와 시드에 따라 결과가 크게 달라진다는 뜻이다.
        - 규칙 비교군에서는 규칙 사건 수와 D95를 함께 보면 규칙이 충돌을 줄이는 만큼 탐색 속도에 어떤 대가를 치르는지 알 수 있다.
        - 고장 비교군에서는 정상 로봇이 줄어든 만큼 D95가 늘고, 셧다운보다 구동부 고장이 지도 퍼뜨리기(K25)에 덜 해로운지를 본다.
        - 통신 방식 비교군의 H37과 기존 네 팔은 S4 평가(지도 30장 x 시드 5개)의 정책 R1+AB 에피소드 일부를 다시 돌린 것이므로, 방향은 14.4절과 14.5절의 평가 값을 기준으로 읽는다.
        """),

        # ------------------------------------------------------------------------------------ 저장된 결과 보기 (거버넌스 N10)
        _role_md("view-md", """
        ### 저장된 결과 보기

        - 이 셀은 계산하지 않고 `outputs/gen3/` 아래 저장된 평가 폴더(`benchmark_*/results/units/`)만 읽어 한 집합·한 조건의 모델별 벤치마크 표를 빠르게 보인다.
        - 결과가 없으면 5.3절에서 `START_EVAL`을 켜도록 안내만 하고 아무 파일도 만들지 않는다.
        """),

        _role_code("view", view_code),

        _role_md("view-read", """
        **결과를 읽는 법.**
        - 폴더별 요약 줄의 행 수, 집합, arm 수, 조건 수가 저장된 평가 결과의 크기다.
        - 이 표는 5.4절 무결성 검사와 6.3절 짝 비교를 거치지 않은 빠른 확인이므로 목표 판정이나 논문 수치로 쓰지 않는다.
        - 안내가 보이면 5.3절에서 `START_EVAL = True`로 평가한 뒤 다시 실행한다. 이 셀은 파일을 쓰지 않는다.
        """),
    ]


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: 1·2세대와 통일된 0~8절 + 저장된 결과 보기."""
    return _build_role_cells()


def legacy_cells() -> list:
    """옛 노트북 13의 셀 목록: ``[(종류, id, 소스, 태그), ...]``(scope가 both 또는 legacy인 셀, 소스는 그대로)."""
    return [(c["cell_type"], c["id"], c["source"], list(c["tags"])) for c in _CELLS if c["scope"] != "role"]
