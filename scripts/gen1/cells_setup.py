"""Generation 1 설정 절의 셀 목록(역할 노트북 00_setup). 원본은 동결 노트북 01의 셀 0~20이다(개정 Gen.1.2).

셀 텍스트를 이 파일에 복사해 넣지 않는다. 조립 때 원본 노트북을 읽어(읽기만) 해시를 확인한 뒤 셀 번호 구간으로 절을 만든다
(``scripts/governance/lib_legacy_cells.py``). 구간, 원본 해시, 소절 설명만 이 파일이 정한다. 세대 개정 번호는 이 파일에 적지 않고
``generations/registry.json``에서 읽는다.
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "setup"
PINS = {
    "01": llc.OriginalPin("01", "notebooks/backup/01_train_2d_ippo.ipynb", "7a8a654a7d6a7c18d47a622e67d3b38516b9119a1af32d8a001e3584cce481d4"),
}
PARTS = [
    llc.PartSpec(
        key="01", ranges=[(0, 20)], title="환경 점검, 실행 스위치, 실험 설정, 지도와 에이전트 미리보기",
        intro=("원본 노트북 01의 도입(기존 실험 안내와 사용 순서), 1절(환경 점검), 2절(실행 스위치), 3~4절(실험 규모, 장애 주입, 통신, 보상, 경로 계획법, 제어기 선택), "
               "5절(PPO 하이퍼파라미터와 설정 확정), 6~9절(지도 로딩, 에이전트 불러오기, 경로 계획법과 제어 기법 미리보기)이다.\n\n"
               "학습 설정을 변수로 정해 하나의 설정 객체(`settings`)로 확정하고, 지도와 에이전트 배치와 계획기와 제어기를 그림으로 미리 보는 셀이다. 이 구간의 원본 코드는 "
               "학습 프로세스를 시작하지 않는다(원본 셀의 임포트와 호출을 읽어 확인했고 실제로 실행해 보지는 않았다). 다만 5절 셀(셀 12)은 확정한 설정을 "
               "`runs/active_exploration/notebook_logs/last_settings.json`에 파일로 남긴다(보조 코드 `nb.LOG_DIR`의 기본 위치). "
               "스위치 변수는 셀 6에서 `DRY_RUN = False`, `RUN_BENCH = False`, `RUN_SMOKE = False`, `BACKUP_CHECKPOINTS = True`로 저장되어 있다. "
               "원본 설명 표(셀 5)는 `DRY_RUN`의 기본값이 `True`라고 적었지만 코드는 `False`이므로, 이 값을 쓰는 학습 구간(`01_train`의 Generation 1 절)에서 "
               "잠금을 풀 때 주의한다."),
    ),
]
SECTION = {
    "generation": 1,
    "title": "기존 2D IPPO 실험 설정",
    "origin": {"number": 1, "file": "01_train_2d_ippo.ipynb"},
    "inputs": ["동결 원본 `notebooks/backup/01_train_2d_ippo.ipynb`(조립 때 읽기만)",
               "원본 코드가 읽는 보조 코드(`scripts/nb_settings.py`, `scripts/viz_scene.py`, `scripts/nb_utils.py`)와 루트의 `train.py`, `env.py`"],
    "outputs": ["`outputs/gen1/setup/legacy_01_train_2d_ippo/`(원본 01 셀 0~20이 저장해 둔 출력의 보관본, 저장된 결과 보기 셀이 읽는다)",
                "원본 코드를 켜면 `runs/active_exploration/notebook_logs/last_settings.json`을 쓴다"],
    "prerequisites": ["없음(첫 노트북)"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 01의 같은 셀과 같다(원본 셀의 실행 시간은 확인하지 못함)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 1의 원본 노트북 01 앞부분(설정과 미리보기)을 `00_setup`의 Generation 1 절로 옮긴 것이다. "
             "원본 노트북 01은 설정과 학습이 한 노트북이었으나 역할 노트북 체계에서는 설정(이 절)과 학습(`01_train`)으로 나뉜다. 원본의 제목과 사용 순서 안내(셀 0)는 "
             "원본 노트북 01 전체를 가리키므로 `01_train`으로 나뉜 뒤의 절 번호(10~14절)도 원본 그대로 적혀 있고, 안내문이 고르라고 한 커널 이름 "
             "`MA-SLAM 2D (.venvs)`는 원본 시점의 이름이다(이 노트북은 `env_2dsimul` 커널을 쓴다).")
    return llc.SectionSpec(generation=1, revision=llc.registry_revision(ROOT, "gen1"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
