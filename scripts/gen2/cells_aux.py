"""Generation 2 보조 실행 절의 셀 목록(역할 노트북 03_aux). 원본은 동결 노트북 06의 셀 84~94와 노트북 09 전체다(개정 Gen.2.1).

한 절이 원본 둘에서 온다. 두 구간은 같은 절 안의 소절로 나란히 놓는다(``PartSpec`` 둘). 셀 텍스트는 복사하지 않고 조립 때 원본을 읽는다.
노트북 06의 셀 95(부록 A.4 메모)는 부록 A에 속하므로 ``04_benchmark``에 둔다(``cells_benchmark.py``).
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "aux"
PINS = {
    "06": llc.OriginalPin("06", "notebooks/backup/06_train_external_maps.ipynb", "8bfdd38eebd7d07bdc102bd4fcf10846920604c27e9fe48d1e75b7df6f62f29a"),
    "09": llc.OriginalPin("09", "notebooks/backup/09_component_task_environments.ipynb", "b69c39c05d81089346d4e0fe14d9afa6bc527c8108de63240da3290e5485b9cb"),
}
PARTS = [
    llc.PartSpec(
        key="06", ranges=[(84, 94)], title="탐색 메커니즘 비교 캠페인, 다중 시드 확장, 축 E 점검",
        intro=("원본 노트북 06의 7절(탐색 메커니즘 비교 캠페인), 8절(다중 학습 시드 확장과 확증 평가 관문), 9절(축 E: 체크포인트 선정 규칙 정렬 검증)이다.\n\n"
               "본선 학습 흐름 밖에서 돌던 캠페인의 진행 현황을 읽는 셀이다. 코드 셀은 상태 파일을 읽기만 하며 새 프로세스를 시작하지 않는다(원본 셀의 머리 주석 기준). "
               "원본 셀 일부는 `ROOT`와 `md_table`을 쓰는데 원본 노트북 06 안에는 이 이름을 정의하는 셀이 없다(원본의 미해결 이름이며 이 조립이 고치지 않는다). "
               "`ROOT`는 이 노트북의 `## 1. 실행 환경` 셀이 같은 뜻으로 정의하지만 `md_table`은 정의하는 곳이 없어, 잠금을 풀고 실행하면 그 셀은 원본과 같이 `NameError`로 멈춘다."),
    ),
    llc.PartSpec(
        key="09", ranges=[(0, 109)], title="중계와 공간 합집합의 진단",
        intro=("원본 노트북 09 전체다(파일 이름은 09이고 노트북 안의 제목은 07로 적혀 있다).\n\n"
               "대형 외부 지도 위의 성분별 믿음 지도, 통신 조건 짝 비교, 작업 배치와 배정, 장애 주입, 성분 학습과 작업 평가 계약을 한 노트북에서 점검하는 진단 노트북이다. "
               "원본 코드 셀은 자체 스위치(`PREPARE_RUN`, `RUN_TRAINING`, `RUN_SNAPSHOT`, `RUN_EVALUATION`, `RUN_MOVING_DIAGNOSTIC` 등)를 기본으로 꺼 두었다."),
    ),
]
SECTION = {
    "generation": 2,
    "title": "탐색 메커니즘 캠페인, 다중 시드 확장, 중계와 공간 합집합 진단",
    "origin": [{"number": 6, "file": "06_train_external_maps.ipynb"}, {"number": 9, "file": "09_component_task_environments.ipynb"}],
    "inputs": ["동결 원본 `notebooks/backup/06_train_external_maps.ipynb`(셀 84~94), `notebooks/backup/09_component_task_environments.ipynb`(조립 때 읽기만)",
               "원본 코드가 읽는 상태 파일(`runs/active_exploration/`)과 대형 외부 지도 묶음(환경변수 `MA_SLAM_LARGE_MAP_ROOT`)"],
    "outputs": ["`outputs/gen2/auxiliary/legacy_06_train_external_maps/`, `outputs/gen2/auxiliary/legacy_09_component_task_environments/`"
                "(원본이 저장해 둔 출력의 보관본. 역할 폴더 이름은 `auxiliary`다: `aux`는 Windows 예약 장치 이름이라 폴더로 만들 수 없다)"],
    "prerequisites": ["`00_setup`"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 06, 09의 같은 셀과 같다(원본 셀의 실행 시간은 확인하지 못함)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 2의 원본 노트북 06 뒷부분(7~9절)과 원본 노트북 09 전체를 `03_aux`의 Generation 2 절로 옮긴 것이다. "
             "두 원본은 본선(설정, 학습, 벤치마크, 목업) 밖의 보조 실행이라 같은 절에 소절로 나란히 놓았다. 소절 번호는 각 원본 노트북의 절 번호 그대로이므로 "
             "두 소절의 번호는 서로 겹친다(소절 머리의 원본 노트북 번호로 구분한다).")
    return llc.SectionSpec(generation=2, revision=llc.registry_revision(ROOT, "gen2"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
