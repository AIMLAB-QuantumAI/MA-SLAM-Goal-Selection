"""Generation 1 벤치마크 절의 셀 목록(역할 노트북 04_benchmark). 원본은 동결 노트북 04 전체다(개정 Gen.1.2, 노트북 04는 Gen.1.1 개정판).

셀 텍스트를 이 파일에 복사해 넣지 않는다. 조립 때 원본 노트북을 읽어(읽기만) 해시를 확인하고 셀 번호 구간으로 절을 만든다.
원본 04는 코드 셀이 출력을 많이 가진 노트북(13 MB)이라 같은 파일을 여러 번 읽지 않도록 ``lib_legacy_cells``의 읽기 캐시를 쓴다.
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "benchmark"
PINS = {
    "04": llc.OriginalPin("04", "notebooks/backup/04_benchmark_models.ipynb", "1115755ff425977389cb2e518abb098700110e9565170501f38dbd6dfee7c231"),
}
PARTS = [
    llc.PartSpec(
        key="04", ranges=[(0, 140)], title="모델 대장과 카드, 학습 과정 비교, 대조군 비교, 공통 벤치마크, 순위표",
        intro=("원본 노트북 04 전체다.\n\n"
               "학습한 모델(원본 안내 기준 33개 run과 시도, 4개 규모 그룹)을 한곳에 기록하고 학습 과정 진단, 에이전트 작업 분담, 대조군 비교, 공통 벤치마크 성능, 순위표를 "
               "일관된 기준으로 비교하는 노트북이다. 이 원본은 개정 Gen.1.1에서 5.1.4절(제안 기준선 대 대조군 종합 정량 비교표, 셀 83~100)이 추가된 판이며 조립이 확인하는 해시는 그 판의 값이다.\n\n"
               "잠금을 풀고 실행할 때의 영향: 원본 코드는 모델 대장과 카드와 합성 패널과 순위표를 읽거나 새로 만들어 `outputs/benchmark/`, `outputs/<모델 이름>/benchmark/` 등 원본이 쓰던 위치에 저장한다"
               "(이 조립의 `outputs/gen1/`가 아니다). `RUN_MISSING_BENCHMARKS = False`라 빠진 평가 실행은 명령만 출력하지만 `MAKE_MISSING_SNAPSHOTS = True`라서 "
               "재생 결과가 없는 완료 모델은 새로 재생한다(원본 셀 6의 주석 기준). 5.1절의 대조군 비교는 `scripts/legacy_control_baselines.py`를 쓴다(셀 75). "
               "셀 15는 옛 위치 `notebooks/04_benchmark_models.ipynb`의 파일 자체를 읽어 모델 카드가 있는지 점검한다. 그 파일은 Gen.1.3에서 `notebooks/backup/`으로 옮겨졌고 "
               "원본 코드는 바뀌지 않아 잠금을 풀어도 이 점검은 옛 위치에서 파일을 찾지 못한다."),
    ),
]
SECTION = {
    "generation": 1,
    "title": "학습 모델 종합 비교와 대조군 비교",
    "origin": {"number": 4, "file": "04_benchmark_models.ipynb"},
    "inputs": ["동결 원본 `notebooks/backup/04_benchmark_models.ipynb`(조립 때 읽기만)",
               "원본 코드가 읽는 보관 모델(`model/`), 학습 기록(`runs/`), 모델별 분석 산출물(`outputs/<모델 이름>/`), 공통 벤치마크 에피소드 기록(`results/compare_episodes/`)"],
    "outputs": ["`outputs/gen1/benchmark/legacy_04_benchmark_models/`(원본 04가 저장해 둔 출력의 보관본)",
                "원본 코드를 켜면 원본이 쓰던 위치(`outputs/benchmark/`, `outputs/<모델 이름>/benchmark/`, `logs/<이름>/`)에 쓴다"],
    "prerequisites": ["`00_setup`", "`01_train`"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 04의 같은 셀과 같다(원본 셀의 실행 시간은 확인하지 못함)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 1의 원본 노트북 04 전체를 `04_benchmark`의 Generation 1 절로 옮긴 것이다. 소절 번호는 원본 노트북 04의 절 번호 그대로이다. "
             "원본의 모델 카드 마크다운(3절, 5절)은 길어서 분량이 크지만 글자는 바꾸지 않았다(제목 수준만 한 단계 내림).")
    return llc.SectionSpec(generation=1, revision=llc.registry_revision(ROOT, "gen1"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
