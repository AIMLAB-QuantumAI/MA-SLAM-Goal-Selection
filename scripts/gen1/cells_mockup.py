"""Generation 1 목업 절의 셀 목록(역할 노트북 05_mockup). 원본은 동결 노트북 05 전체다(개정 Gen.1.2).

셀 텍스트를 이 파일에 복사해 넣지 않는다. 조립 때 원본 노트북을 읽어(읽기만) 해시를 확인하고 셀 번호 구간으로 절을 만든다.
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "mockup"
PINS = {
    "05": llc.OriginalPin("05", "notebooks/backup/05_simul_mockup.ipynb", "42662ea32d287cd1267cd895741456c0b480c53fff0a5596293cc811efec9e41"),
}
PARTS = [
    llc.PartSpec(
        key="05", ranges=[(0, 52)], title="단위 규칙 검증, 학습 정책 기본 확인, 본 측정 종합, 작업 수행 환경, 새 장면 템플릿",
        intro=("원본 노트북 05 전체다.\n\n"
               "규칙, 정책, 환경을 바꾼 뒤 그 결과를 로그 수치와 움직이는 그림(GIF)으로 확인하고, 다중 로봇 분산 조율 연구의 1~6단계 측정을 단계별로 점검하는 노트북이다"
               "(0~9절). 실행 환경 셀(셀 6)은 줄 맨 앞에 스위치 `RUN_POLICY_SCENES = True`가 적혀 있어 노트북 표준이 허용하지 않는다. 그 셀만 원본 코드를 줄마다 문자열로 "
               "싣고 실행하며 글자는 그대로다.\n\n"
               "잠금을 풀고 실행할 때의 영향: `RUN_POLICY_SCENES`가 `True`로 저장되어 있어 4절과 6절의 학습 정책 장면이 실제로 돌고(장면당 1~2분이라고 원본 주석이 적었다), "
               "원본 코드가 정한 위치(`outputs/mockups/`, `assets/movie/05_simul_mockup/`)에 GIF와 그림을 만든다. 정책 장면은 `model/` 아래 체크포인트를 읽는다. "
               "정책 장면을 돌리지 않으려면 문자열로 실린 셀 6의 `RUN_POLICY_SCENES = True`를 `False`로 바꾼 뒤 실행한다."),
    ),
]
SECTION = {
    "generation": 1,
    "title": "시뮬레이션 목업과 분산 조율 종합 확인",
    "origin": {"number": 5, "file": "05_simul_mockup.ipynb"},
    "inputs": ["동결 원본 `notebooks/backup/05_simul_mockup.ipynb`(조립 때 읽기만)",
               "원본 코드가 읽는 학습 모델(`model/`)과 목업 모듈(`scripts/mockup.py`, `sim2d/coordination.py`)"],
    "outputs": ["`outputs/gen1/mockup/legacy_05_simul_mockup/`(원본 05가 저장해 둔 출력의 보관본)",
                "원본 코드를 켜면 원본이 쓰던 위치(`outputs/mockups/`, `assets/movie/05_simul_mockup/`)에 쓴다"],
    "prerequisites": ["`00_setup`", "`01_train`"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 05의 같은 셀과 같다(정책 장면은 장면당 1~2분이라고 원본 셀이 적었다)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 1의 원본 노트북 05 전체를 `05_mockup`의 Generation 1 절로 옮긴 것이다. 소절 번호는 원본 노트북 05의 절 번호 그대로이다. "
             "원본의 마크다운 해석 문단은 측정 결과를 해설하는 글이며 글자는 바꾸지 않았다.")
    return llc.SectionSpec(generation=1, revision=llc.registry_revision(ROOT, "gen1"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
