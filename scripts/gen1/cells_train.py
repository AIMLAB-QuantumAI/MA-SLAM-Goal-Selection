"""Generation 1 학습 절의 셀 목록(역할 노트북 01_train). 원본은 동결 노트북 01의 셀 21~38이다(개정 Gen.1.2).

셀 텍스트를 이 파일에 복사해 넣지 않는다. 조립 때 원본 노트북을 읽어(읽기만) 해시를 확인하고 셀 번호 구간으로 절을 만든다. 이 구간이 쓰는 이름을
앞쪽 설정 셀이 정의하므로 그 셀들은 전제 셀로 구간 앞에 같은 변환으로 들어간다(정적 분석, ``lib_legacy_cells.analyze_prerequisites``).
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "train"
PINS = {
    "01": llc.OriginalPin("01", "notebooks/backup/01_train_2d_ippo.ipynb", "7a8a654a7d6a7c18d47a622e67d3b38516b9119a1af32d8a001e3584cce481d4"),
}
PARTS = [
    llc.PartSpec(
        key="01", ranges=[(21, 38)], title="처리 속도 벤치마크, 체크포인트 보호, 학습 실행, 백그라운드 학습, 결과 확인, 캠페인 그리드",
        intro=("원본 노트북 01의 10절(처리 속도 벤치마크), 11절(체크포인트 보호와 2 update 스모크), 12절(학습 실행), 12-B절(백그라운드 학습과 추종), 13절(결과 확인), "
               "14절(캠페인 그리드 실행과 결과 확인)이다.\n\n"
               "이 구간의 원본 셀은 앞쪽 셀이 정한 변수(`settings`, `DRY_RUN`, `RUN_BENCH`, `RUN_SMOKE`, `BACKUP_CHECKPOINTS` 등)를 쓰므로 그 이름을 정의하는 설정 셀(원본 셀 1, 2, 6, 8, 10, 12)을 "
               "정적 분석으로 찾아 전제 셀로 먼저 옮겼다. **주의: 원본 코드의 `DRY_RUN`은 `False`로 저장되어 있다**(원본 설명 표는 기본값이 `True`라고 적었지만 코드 셀 6은 `DRY_RUN = False`이다). "
               "그래서 잠금을 풀고 12절 셀(`nb.start_training`)이나 12-B절 셀(`nb.start_detached`)을 실행하면 실제 학습이 시작되고 `checkpoints/`의 고정 이름 파일을 덮어쓴다. "
               "11절 셀도 `DRY_RUN`이 `False`이면 체크포인트를 `checkpoints/backups/`로 실제로 복사한다. 13.2절 셀은 `visualize_episode.py`를 실제로 실행한다. "
               "학습을 시작할 뜻이 없으면 전제 셀의 `DRY_RUN`을 `True`로 바꾼 뒤 실행한다. 12-B절의 추종 셀(`nb.watch_log`)은 학습 프로세스가 끝날 때까지 돌고, "
               "14절의 `CAMPAIGN_DRY_RUN`은 `True`라 그리드 실행은 명령만 보여 준다. 원본 노트북은 12절, 12-B절, 14절을 동시에 켜지 말라고 안내한다(셋 다 같은 체크포인트 경로를 쓴다).\n\n"
               "정적 분석이 앞쪽에서 정의를 찾지 못한 이름은 `RUN_NAME`(셀 33) 하나다. 그 셀은 `'RUN_NAME' in dir()`로 정의 여부를 먼저 확인하고 쓰므로 정의가 없어도 오류가 아니다."),
    ),
]
SECTION = {
    "generation": 1,
    "title": "기존 2D IPPO 학습 실행",
    "origin": {"number": 1, "file": "01_train_2d_ippo.ipynb"},
    "inputs": ["동결 원본 `notebooks/backup/01_train_2d_ippo.ipynb`(조립 때 읽기만)", "`00_setup`의 Generation 1 절이 정한 학습 설정(전제 셀이 같은 변수를 다시 정의한다)"],
    "outputs": ["`outputs/gen1/train/legacy_01_train_2d_ippo/`(원본 01 셀 21~38이 저장해 둔 출력의 보관본)",
                "원본 코드를 켜면 원본이 쓰던 위치(`checkpoints/`, `runs/active_exploration/`, `logs/`, `visualizations/`, `results/campaign_stage2_pilot/`)에 쓴다"],
    "prerequisites": ["`00_setup`"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 01의 같은 셀과 같다(학습은 원본 코드의 `DRY_RUN`이 `False`라서 켜면 바로 시작될 수 있다)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 1의 원본 노트북 01 학습 실행 부분(10~14절)을 `01_train`의 Generation 1 절로 옮긴 것이다. 소절 번호는 원본 노트북 01의 절 번호 그대로이다.")
    return llc.SectionSpec(generation=1, revision=llc.registry_revision(ROOT, "gen1"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
