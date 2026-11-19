"""Generation 2 학습 절의 셀 목록(역할 노트북 01_train). 원본은 동결 노트북 06의 셀 54~77이다(개정 Gen.2.1).

셀 텍스트를 이 파일에 복사해 넣지 않는다. 조립 때 원본 노트북을 읽어(읽기만) 해시를 확인하고 셀 번호 구간으로 절을 만든다. 이 구간이 쓰는 이름을
앞쪽 설정 셀이 정의하므로 그 셀들은 전제 셀로 구간 앞에 같은 변환으로 들어간다(정적 분석, ``lib_legacy_cells.analyze_prerequisites``).
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "train"
PINS = {
    "06": llc.OriginalPin("06", "notebooks/backup/06_train_external_maps.ipynb", "8bfdd38eebd7d07bdc102bd4fcf10846920604c27e9fe48d1e75b7df6f62f29a"),
}
PARTS = [
    llc.PartSpec(
        key="06", ranges=[(54, 77)], title="학습 준비, 백그라운드 학습 시작, 학습 모니터링",
        intro=("원본 노트북 06의 4절(학습 실행 준비), 5절(백그라운드 학습 실행), 6절(학습 모니터링 및 실행 재연결)이다.\n\n"
               "격리된 실행 폴더를 준비하고 설정과 코드와 지도의 해시를 기록하는 셀, 캠페인 계획 대장, 커널과 독립된 백그라운드 학습 프로세스를 시작하고 상태를 읽는 셀, "
               "학습 곡선과 로그를 감시하는 셀로 이루어진다. 원본 코드는 새 폴더 준비(`Q_PREPARE`)와 캠페인 시작(`Q_START_CAMPAIGN`)을 `False`로 두었으므로 이 절의 "
               "잠금을 풀어도 그 스위치를 켜기 전에는 새 프로세스를 시작하지 않는다. 다만 원본의 감시 스위치 `Q_WATCH`는 `True`이고 `Q_WATCH_MAX_POLLS`는 `None`이라, "
               "잠금을 풀고 실행하면 감시 셀은 캠페인이 끝날 때까지 상태를 읽으며 끝나지 않는다(읽기 전용이지만 오래 걸린다)."),
    ),
]
SECTION = {
    "generation": 2,
    "title": "외부 지도 학습 실행",
    "origin": {"number": 6, "file": "06_train_external_maps.ipynb"},
    "inputs": ["동결 원본 `notebooks/backup/06_train_external_maps.ipynb`(조립 때 읽기만)", "`00_setup`의 Generation 2 절이 확인한 학습 설정과 지도 묶음"],
    "outputs": ["`outputs/gen2/train/legacy_06_train_external_maps/`(원본 06 셀 54~77이 저장해 둔 출력의 보관본)",
                "원본 코드를 켜면 원본이 쓰던 위치(`runs/active_exploration/iotj_training/`, `runs/active_exploration/iotj_campaigns/`)에 쓴다"],
    "prerequisites": ["`00_setup`"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 06의 같은 셀과 같다(학습은 원본 스위치를 켠 경우 독립 프로세스로 오래 돈다)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 2의 원본 노트북 06 학습 실행 부분(4~6절)을 `01_train`의 Generation 2 절로 옮긴 것이다. 이 구간의 원본 셀은 앞쪽 셀이 "
             "정의한 변수(`Q_ROOT`, `Q_OPTIONS`, `Q_RUN_DIR`, `table` 등)를 쓰므로, 그 이름을 정의하는 설정 셀을 정적 분석으로 찾아 전제 셀로 먼저 옮겼다.")
    return llc.SectionSpec(generation=2, revision=llc.registry_revision(ROOT, "gen2"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
