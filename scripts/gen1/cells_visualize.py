"""Generation 1 시각화 절의 셀 목록(역할 노트북 02_visualize). 원본은 동결 노트북 02 전체다(개정 Gen.1.2).

셀 텍스트를 이 파일에 복사해 넣지 않는다. 조립 때 원본 노트북을 읽어(읽기만) 해시를 확인하고 셀 번호 구간으로 절을 만든다.
Generation 1의 노트북 02에서 처음 생기는 역할 노트북이다(Generation 2에는 이 역할의 절이 없다).
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "visualize"
PINS = {
    "02": llc.OriginalPin("02", "notebooks/backup/02_analyze_visualize.ipynb", "69028831bc3ec3ea316ff647d9a9ef65d16e0931797d8950fa6c92a40b1ca20b"),
}
PARTS = [
    llc.PartSpec(
        key="02", ranges=[(0, 56)], title="모델 고르기, 로그 분석, 에피소드 시각화, 에이전트 행동 분석, 그리드 비교, 장애 원인 분석",
        intro=("원본 노트북 02 전체다.\n\n"
               "`model/`에 보관된 학습 결과 하나(`MODEL_LABEL`)를 골라 학습 곡선(`analyze_logs.py`), 에피소드 재생(`visualize_episode.py`), 에이전트별 행동 비교를 만들고 "
               "그림과 표를 `outputs/<모델 이름>/`에 저장하는 노트북이다. 원본 안내문은 `MODEL_LABEL`이 `20260929_162719_246x146_4agents`를 가리킨다고 적었지만, "
               "원본 코드 셀 4의 값은 `20260930_180203_246x146_16agents_large16_C0_seed7_2000upd`(16대, 5x5 지도)이다.\n\n"
               "잠금을 풀고 실행할 때의 영향: 셀 6이 `outputs/<모델 이름>/`을 만들고 `run_info.json`을 쓴다(이 조립의 `outputs/gen1/`가 아니라 원본이 쓰던 위치). "
               "원본 코드의 `DRY_RUN`은 `False`이고 `REGENERATE`는 `False`라서, 2절 분석 셀은 저장된 결과(`summary.txt`)가 없을 때 `analyze_logs.py`를 실제로 실행하고 "
               "3절 재생 셀은 `visualize_episode.py`로 재생을 실제로 실행할 수 있다(재생은 `USE_GPU = False`가 기본이라 CPU 추론이다. 재생 셀이 저장된 결과를 건너뛰는 조건은 확인하지 못함). "
               "5절의 그리드 비교는 `RUN_COMPARE_GRID = False`라 건너뛰고, 6절의 장애 원인 분석은 셀의 임포트와 설정 변수로 볼 때 체크포인트를 읽어 환경 에피소드를 직접 돌리는 코드다"
               "(`FA_EPISODES = 5`, 실행해 확인하지는 않았다)."),
    ),
]
SECTION = {
    "generation": 1,
    "title": "로그 분석과 에피소드 시각화",
    "origin": {"number": 2, "file": "02_analyze_visualize.ipynb"},
    "inputs": ["동결 원본 `notebooks/backup/02_analyze_visualize.ipynb`(조립 때 읽기만)",
               "원본 코드가 읽는 보관 모델(`model/<모델 이름>/`)과 학습 기록(`runs/`, `logs/`)"],
    "outputs": ["`outputs/gen1/visualize/legacy_02_analyze_visualize/`(원본 02가 저장해 둔 출력의 보관본, 그림과 움직이는 그림(GIF)을 포함한다)",
                "원본 코드를 켜면 원본이 쓰던 위치(`outputs/<모델 이름>/`)에 쓴다"],
    "prerequisites": ["`01_train`"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 02의 같은 셀과 같다(원본 셀의 실행 시간은 확인하지 못함)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 1의 원본 노트북 02 전체를 `02_visualize`의 Generation 1 절로 옮긴 것이다. 소절 번호는 원본 노트북 02의 절 번호 그대로이다. "
             "원본 02의 저장된 출력에는 움직이는 그림(GIF)이 있다. 보관 폴더로 꺼낼 때 파일 그대로 보관하고 이 절 끝의 보기 셀이 그림으로 보여 준다.")
    return llc.SectionSpec(generation=1, revision=llc.registry_revision(ROOT, "gen1"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
