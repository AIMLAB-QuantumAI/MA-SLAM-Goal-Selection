"""Generation 2 설정 절의 셀 목록(역할 노트북 00_setup). 원본은 동결 노트북 06의 셀 0~53이다(개정 Gen.2.1).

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
    "06": llc.OriginalPin("06", "notebooks/backup/06_train_external_maps.ipynb", "8bfdd38eebd7d07bdc102bd4fcf10846920604c27e9fe48d1e75b7df6f62f29a"),
}
PARTS = [
    llc.PartSpec(
        key="06", ranges=[(0, 53)], title="실행 환경과 학습 설정, 지도 사전 검증, 지도 비교와 공간 구조 분석",
        intro=("원본 노트북 06의 1절(실행 환경 및 학습 설정), 2절(지도 데이터 사전 검증), 3절(지도 비교 및 공간 구조 분석)이다.\n\n"
               "학습을 시작하기 전에 팀 규모, 지도 트랙, 학습 시드, 예산을 정하고, 외부 산업 지도 묶음의 분할과 무결성, 팀 규모별 메모리 예산, 지도 구조와 초기 배치를 "
               "읽기 전용으로 확인하는 셀이다. 원본 노트북 06은 이 구간에서 학습을 시작하지 않는다. 노트북의 제목과 목차는 원본 노트북 06 전체를 가리키므로 "
               "다른 역할 노트북(`01_train`, `03_aux`, `04_benchmark`)으로 나뉜 뒤의 절 번호도 원본 그대로 적혀 있다."),
    ),
]
SECTION = {
    "generation": 2,
    "title": "외부 지도 학습 설정과 지도 검증",
    "origin": {"number": 6, "file": "06_train_external_maps.ipynb"},
    "inputs": ["동결 원본 `notebooks/backup/06_train_external_maps.ipynb`(조립 때 읽기만)",
               "대형 외부 지도 묶음(원본 기본값 `assets/map/scale_suite_v1_20261023`, 환경변수 `MA_SLAM_LARGE_MAP_ROOT`)"],
    "outputs": ["`outputs/gen2/setup/legacy_06_train_external_maps/`(원본 06 셀 0~53이 저장해 둔 출력의 보관본, 저장된 결과 보기 셀이 읽는다)"],
    "prerequisites": ["없음(첫 노트북)"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 06의 같은 셀과 같다(원본 셀의 실행 시간은 확인하지 못함)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 2의 원본 노트북 06 앞부분(학습 설정과 지도 검증)을 `00_setup`의 Generation 2 절로 옮긴 것이다. "
             "원본 노트북 06은 하나의 노트북이었으나 역할 노트북 체계에서는 설정(이 절), 학습(`01_train`), 보조 실행(`03_aux`), 벤치마크(`04_benchmark`)로 나뉜다.")
    return llc.SectionSpec(generation=2, revision=llc.registry_revision(ROOT, "gen2"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
