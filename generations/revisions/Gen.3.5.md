---
revision: Gen.3.5
generation: gen3
status: approved
reason: 노트북 폴더에는 역할 노트북 00~05만 두고 옛 노트북 10~13(Generation 3 생성본)을 notebooks/backup/으로 옮긴다
approved_by: 연구 책임자(사용자)
approved_on: 2026-11-19
files:
  - notebooks/10_gen2_experiment_design.ipynb
  - notebooks/11_gen2_train.ipynb
  - notebooks/12_gen2_simulate.ipynb
  - notebooks/13_gen2_benchmark.ipynb
  - notebooks/backup/1[0-3]_*.ipynb
  - scripts/gen3/build_notebook_1*.py
  - scripts/gen3/check_notebook_cells.py
  - tests/gen3/**
  - generations/registry.json
  - generations/naming.json
  - docs/governance/**
---

# Gen.3.5 개정 선언

승인 근거: 2026-11-19 연구 책임자 지시 "최종 구조 00-05만 유지하고 나머지 노트북은 notebooks/backup으로 이동해".

## 변경 내용

- 바꾸는 것: 옛 노트북 10~13(생성기 `scripts/gen3/build_notebook_1x.py`가 만드는 Generation 3 생성본)을 `git mv`로 `notebooks/backup/`으로 옮기고, 생성기의 기본 출력 위치와 시험이 읽는 위치를 새 위치로 바꾼다.
  역할 노트북 00~05는 그대로다(조립기가 만든다).
- 바꾸지 않는 것: 절 모듈 `scripts/gen3/cells_*.py`, 계산 코드, 다른 세대.
- 결과 재현성에 미치는 영향: 없음(파일 위치만 바뀐다).

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.5`
- 태그: `Gen.3.5`(검사 통과 뒤)
- 레지스트리 갱신: gen3 `revision`을 Gen.3.5로, 노트북 목록의 경로를 새 위치로
- `docs/governance/VERSIONS.md`에 행 추가
