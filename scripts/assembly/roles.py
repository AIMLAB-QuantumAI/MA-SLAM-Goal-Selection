"""역할 노트북 표: 번호, 이름, 한국어 제목, 한 줄 설명, 헤더 필드의 기본값.

번호와 이름은 ``generations/naming.json``의 ``roles``와 같아야 한다(``tests/gen3/test_role_notebooks.py``가 확인한다).
헤더의 입력, 출력, 선행 노트북, 소요 시간은 각 세대 절 모듈의 ``SECTION``이 채우고, 절이 값을 주지 않을 때만 이 표의 기본값을 쓴다.
문서: docs/governance/NOTEBOOK_STANDARD.md 1~2절.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class Role:
    number: str                      # "00"
    slug: str                        # "setup"
    title: str                       # "설정"
    summary: str                     # 공통 개요 절과 헤더 아래에 쓰는 한두 문장
    inputs: Tuple[str, ...]          # 헤더 기본값
    outputs: Tuple[str, ...]
    prerequisites: Tuple[str, ...]
    duration: str

    @property
    def filename(self) -> str:
        return f"{self.number}_{self.slug}.ipynb"

    @property
    def heading(self) -> str:
        return f"{self.number}. {self.title}"

    @property
    def slot(self) -> str:
        return f"{self.number} {self.slug}"


ROLES: Tuple[Role, ...] = (
    Role("00", "setup", "설정",
         "실험을 시작하기 전에 정하는 단계다. 변수를 고르고, 시험 코스와 통신 설계를 미리 보고, 공정성 계약을 점검한 뒤 실험 설계(arm 행렬과 사전등록 초안)를 저장한다. 학습과 평가는 하지 않는다.",
         ("프로젝트 코드와 지도 스위트(환경변수 이름은 세대 절에 적는다)",), ("`outputs/<세대>/`의 설계 결과",), ("없음(첫 노트북)",),
         "세대 절에 적는다"),
    Role("01", "train", "학습",
         "설계한 arm별로 학습을 시작하고, 진행을 감시하고, 중단하고 재개하고, 모델 카드를 만든다. 긴 학습은 노트북 커널과 독립된 프로세스로 돈다.",
         ("`00_setup`의 설계 결과",), ("`outputs/<세대>/`의 학습 기록, 학습기 출력(`logs/`, `model/`)",), ("`00_setup`",),
         "세대 절에 적는다"),
    Role("02", "visualize", "시각화",
         "학습과 평가가 남긴 결과를 그림과 표로 본다. 새로 계산하지 않고 저장된 결과만 읽는다.",
         ("`01_train`, `04_benchmark`의 저장된 결과",), ("`outputs/<세대>/`의 그림",), ("`01_train` 또는 `04_benchmark`",),
         "세대 절에 적는다"),
    Role("03", "aux", "보조 실행",
         "본선 흐름 밖의 보조 실행(예: 외부 시뮬레이터 연결)을 한다.",
         ("세대 절에 적는다",), ("세대 절에 적는다",), ("`00_setup`",), "세대 절에 적는다"),
    Role("04", "benchmark", "벤치마크",
         "학습된 모델과 비학습 기준선을 같은 조건에서 평가하고, 모델별 표, 짝 비교, 열화 사다리, 일반화 표, 성능 목표 판정을 본다.",
         ("`01_train`의 학습 모델", "`00_setup`의 arm 파일"), ("`outputs/<세대>/`의 평가 결과",), ("`00_setup`", "`01_train`"),
         "세대 절에 적는다"),
    Role("05", "mockup", "목업",
         "같은 시드에서 모델별로 한 에피소드씩 재생하고 애니메이션, 장면 그림, 진단으로 동작을 눈으로 확인한다. 성능 비교는 하지 않는다.",
         ("`01_train`의 학습 모델", "비학습 기준선"), ("`outputs/<세대>/`의 재생 기록과 그림",), ("`00_setup`", "`01_train`"),
         "세대 절에 적는다"),
)

BY_SLUG = {r.slug: r for r in ROLES}


def get(slug: str) -> Optional[Role]:
    return BY_SLUG.get(slug)


def slugs() -> Tuple[str, ...]:
    return tuple(r.slug for r in ROLES)
