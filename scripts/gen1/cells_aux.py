"""Generation 1 보조 실행 절의 셀 목록(역할 노트북 03_aux). 원본은 동결 노트북 03 전체다(개정 Gen.1.2).

셀 텍스트를 이 파일에 복사해 넣지 않는다. 조립 때 원본 노트북을 읽어(읽기만) 해시를 확인하고 셀 번호 구간으로 절을 만든다.
이 원본은 저장된 출력이 없어서 보관 폴더에는 색인만 있고 보기 셀은 "저장된 출력이 없다"고 알린다.
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "aux"
PINS = {
    "03": llc.OriginalPin("03", "notebooks/backup/03_launch_isaac_mappo.ipynb", "d6e3ff2d75d2885504e1df75393644af0896a1d2f391de761fdbdbded55b6bb1"),
}
PARTS = [
    llc.PartSpec(
        key="03", ranges=[(0, 6)], title="사전 점검, 설정과 실행, 알려진 후속 과제",
        intro=("원본 노트북 03 전체다.\n\n"
               "`isaac_marl/scripts/train.py`(Isaac Lab skrl 러너)를 실행하는 3D 학습 런처다. 원본 설명은 로컬 로봇 USD가 아직 없어서 기본값이 `DRY_RUN = True`이고 "
               "이 노트북의 실행 경로는 검증되지 않았다고 적었다(원문 그대로). 원본 코드의 `DRY_RUN`은 `True`이다. 노트북 표준이 정한 스위치 접두사(`RUN_`, `START_`, `WATCH_`, `SAVE_`)가 "
               "아니라서 이 변수는 앞머리 처리에 영향을 주지 않으며 원본 코드는 글자 그대로이다.\n\n"
               "잠금을 풀고 실행할 때의 영향: 셀 1과 셀 3은 프로젝트 루트를 찾고 `ISAAC_PYTHON`, `ISAACLAB_PATH`, 로봇 USD 환경변수의 설정 여부와 파일 존재만 출력한다(원본 설명 기준). "
               "셀 5는 `DRY_RUN = True`이므로 `isaac_marl/scripts/train.py`에 넘길 명령줄을 출력만 한다. `DRY_RUN`을 `False`로 바꾸면 `ISAAC_PYTHON` 자식 프로세스로 Isaac Lab 학습이 "
               "시작된다(원본은 로봇 USD를 준비하고 학습 실행을 승인받은 뒤에만 바꾸라고 안내한다). 원본 코드 셀 3의 `ISAAC_PYTHON` 기본값에는 이 머신의 절대 경로가 적혀 있다(원문)."),
    ),
]
SECTION = {
    "generation": 1,
    "title": "Isaac Lab MAPPO 학습 런처(3D)",
    "origin": {"number": 3, "file": "03_launch_isaac_mappo.ipynb"},
    "inputs": ["동결 원본 `notebooks/backup/03_launch_isaac_mappo.ipynb`(조립 때 읽기만)",
               "원본 코드가 읽는 환경변수(`ISAAC_PYTHON`, `ISAACLAB_PATH`, `LOCOBOT_USD`, `STRETCH_USD`)와 `isaac_marl/`의 학습 스크립트(Isaac Lab 설치와 로봇 USD는 이 조립이 확인하지 않는다)"],
    "outputs": ["`outputs/gen1/auxiliary/legacy_03_launch_isaac_mappo/`(원본 03에는 저장된 출력이 없어 색인만 있다. 역할 폴더 이름은 `auxiliary`다: `aux`는 Windows 예약 장치 이름이라 폴더로 만들 수 없다)",
                "원본 코드의 `DRY_RUN`을 `False`로 바꿔 실행하면 원본 안내 기준으로 `notebook_logs/`와 `logs/skrl/active_slam_lowlevel_direct/`에 쓴다"],
    "prerequisites": ["`00_setup`"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 03의 같은 셀과 같다(`DRY_RUN = True`인 동안은 명령 출력만 한다)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 1의 원본 노트북 03 전체를 `03_aux`의 Generation 1 절로 옮긴 것이다. 본선 흐름(설정, 학습, 벤치마크, 목업) 밖의 보조 실행(외부 시뮬레이터 연결)이라 "
             "보조 실행 역할에 둔다. 원본 03은 2D 시뮬레이터가 아니라 별개의 3D 코드(`isaac_marl/`)를 다룬다.")
    return llc.SectionSpec(generation=1, revision=llc.registry_revision(ROOT, "gen1"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
