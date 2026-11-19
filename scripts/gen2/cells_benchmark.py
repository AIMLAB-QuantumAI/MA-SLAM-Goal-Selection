"""Generation 2 벤치마크 절의 셀 목록(역할 노트북 04_benchmark). 원본은 동결 노트북 06의 부록 A(셀 78~83, 95)와 노트북 07 전체다(개정 Gen.2.1).

한 절이 원본 둘에서 온다. 고정 정책 평가 프로토콜(06 부록 A)을 먼저, 통합 벤치마크(07)를 뒤에 소절로 놓는다. 06의 셀 95는 `### A.4` 메모라 부록 A와 함께 둔다
(원본 순서로는 노트북 맨 끝에 있다). 셀 텍스트는 복사하지 않고 조립 때 원본을 읽는다.
"""
from __future__ import annotations

from pathlib import Path

from scripts.governance import lib_legacy_cells as llc

ROOT = Path(__file__).resolve().parents[2]
ROLE = "benchmark"
PINS = {
    "06": llc.OriginalPin("06", "notebooks/backup/06_train_external_maps.ipynb", "8bfdd38eebd7d07bdc102bd4fcf10846920604c27e9fe48d1e75b7df6f62f29a"),
    "07": llc.OriginalPin("07", "notebooks/backup/07_benchmark_models.ipynb", "ac2bfac8580e681ae4e91f21536f9cbf5072e653185ad5ee5d1c1765f272d397"),
}
PARTS = [
    llc.PartSpec(
        key="06", ranges=[(78, 83), (95, 95)], title="고정 정책 평가 프로토콜(부록 A)",
        intro=("원본 노트북 06의 부록 A(고정 정책 평가 입력과 짝 짓기 계약, 명시적 고정 정책 평가, 후속 노트북 연계)와 `A.4` 추론 방식 이슈 메모(셀 95)이다.\n\n"
               "학습이 끝난 체크포인트를 고정 정책으로 불러 평가하는 절차와 그 계약을 적은 구간이다. 코드 셀의 평가 실행은 원본 스위치 `RUN_EVALUATION`이 기본으로 꺼져 있다. "
               "셀 95는 원본 노트북의 맨 끝에 있으나 부록 A의 네 번째 항목이라 이 소절에 함께 둔다."),
    ),
    llc.PartSpec(
        key="07", ranges=[(0, 51)], title="외부 지도 모델 통합 벤치마크",
        intro=("원본 노트북 07 전체다.\n\n"
               "원본 노트북 06이 학습한 모델을 모아 카탈로그와 모델 카드를 만들고, 학습 과정을 비교하고, 고정 정책을 같은 검증 조건에서 평가해 종합 순위표를 보는 노트북이다. "
               "고정 정책 평가는 원본 스위치 `RUN_EVALUATION`으로, 비교 결과 내보내기는 `EXPORT_COMPARISON`으로 켜며 둘 다 원본 코드가 `False`로 두었다."),
    ),
]
SECTION = {
    "generation": 2,
    "title": "고정 정책 평가 프로토콜과 외부 지도 모델 통합 벤치마크",
    "origin": [{"number": 6, "file": "06_train_external_maps.ipynb"}, {"number": 7, "file": "07_benchmark_models.ipynb"}],
    "inputs": ["동결 원본 `notebooks/backup/06_train_external_maps.ipynb`(부록 A), `notebooks/backup/07_benchmark_models.ipynb`(조립 때 읽기만)",
               "원본 코드가 읽는 학습 실행(`runs/active_exploration/iotj_training/`)과 고정 정책 평가 결과(`results/active_exploration/posttraining/`)"],
    "outputs": ["`outputs/gen2/benchmark/legacy_06_train_external_maps/`, `outputs/gen2/benchmark/legacy_07_benchmark_models/`(원본이 저장해 둔 출력의 보관본)",
                "원본 코드를 켜면 원본이 쓰던 위치(`results/active_exploration/posttraining/`)에 쓴다"],
    "prerequisites": ["`00_setup`", "`01_train`"],
    "duration": "스위치를 모두 끄면 1~3초(원본 코드 셀은 실행되지 않는다). 켜면 원본 06, 07의 같은 셀과 같다(원본 셀의 실행 시간은 확인하지 못함)",
}


def _spec() -> llc.SectionSpec:
    intro = ("이 절은 동결 세대 Generation 2의 원본 노트북 06 부록 A(고정 정책 평가 프로토콜)와 원본 노트북 07 전체(통합 벤치마크)를 `04_benchmark`의 Generation 2 절로 "
             "옮긴 것이다. 평가 절차(06 부록 A)를 앞에, 그 절차로 만든 벤치마크(07)를 뒤에 소절로 놓았다. 소절 번호는 각 원본 노트북의 절 번호 그대로이다.")
    return llc.SectionSpec(generation=2, revision=llc.registry_revision(ROOT, "gen2"), role=ROLE, root=ROOT, pins=PINS, parts=PARTS, intro=intro)


def assembled() -> llc.Assembled:
    return llc.assemble_section(_spec())


def cells() -> list:
    """역할 노트북 세대 절의 셀 목록: ``[{"cell_type", "id", "source", "tags"}, ...]``."""
    return assembled().cells


def describe() -> dict:
    """대응표와 전제 셀 분석 결과(보고서와 시험이 쓴다)."""
    return assembled().report
