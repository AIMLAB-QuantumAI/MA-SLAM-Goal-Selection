"""Generation 2 목업 절의 셀 목록(역할 노트북 05_mockup). 원본은 동결 노트북 08 전체다(개정 Gen.2.1).

셀 텍스트를 이 파일에 복사해 넣지 않는다. 조립 때 원본 노트북을 읽어(읽기만) 해시를 확인하고 셀 번호 구간으로 절을 만든다.
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "mockup"
PINS = {
    "08": llc.OriginalPin("08", "notebooks/backup/08_simul_mockup.ipynb", "928d5c869e408ccd90d0c4d0889efd0b35c2295ce58d65460871cdf6727e40eb"),
}
PARTS = [
    llc.PartSpec(
        key="08", ranges=[(0, 67)], title="외부 지도 시뮬레이션 목업",
        intro=("원본 노트북 08 전체다.\n\n"
               "분산 조율 규칙(규칙 A, 규칙 B, 다중 홉 중계)의 단위 목업, 원본 노트북 06이 학습한 모델의 외부 지도 시뮬레이션과 장면 진단, 1~5단계 측정 결과 종합, "
               "후속 연구 과제를 한 노트북에서 다룬다. 단위 목업 재생 환경을 준비하는 원본 셀 하나(셀 12)는 줄 맨 앞에 스위치 `RUN_LEGACY_MOCKUPS = True`가 적혀 있어 "
               "노트북 표준이 허용하지 않는다. 그 셀만 원본 코드를 줄마다 문자열로 싣고 실행하며 글자는 그대로다."),
    ),
]
SECTION = {
    "generation": 2,
    "title": "외부 지도 시뮬레이션 목업",
    "origin": {"number": 8, "file": "08_simul_mockup.ipynb"},
    "inputs": ["동결 원본 `notebooks/backup/08_simul_mockup.ipynb`(조립 때 읽기만)",
               "원본 코드가 읽는 학습 모델(`model/`)과 시뮬레이션 결과 캐시(`results/active_exploration/notebook08_scenes/`)"],
    "outputs": ["`outputs/gen2/mockup/legacy_08_simul_mockup/`(원본 08이 저장해 둔 출력의 보관본)",
                "원본 코드를 켜면 원본이 쓰던 위치(`results/active_exploration/notebook08_scenes/`, `assets/movie/08_simul_mockup/`)에 쓴다"],
    "prerequisites": ["`00_setup`", "`01_train`"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 08의 같은 셀과 같다(장면당 수 초에서 1분이라고 원본 셀이 적었다)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 2의 원본 노트북 08 전체를 `05_mockup`의 Generation 2 절로 옮긴 것이다. 소절 번호는 원본 노트북 08의 절 번호 그대로이다.")
    return llc.SectionSpec(generation=2, revision=llc.registry_revision(ROOT, "gen2"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
