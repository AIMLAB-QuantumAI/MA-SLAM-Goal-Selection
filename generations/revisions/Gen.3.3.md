---
revision: Gen.3.3
generation: gen3
status: approved
reason: 역할 노트북 00~05 조립을 시작한다. 조립기와 결과 접근 도우미를 만들고 Generation 3의 절(설정, 학습, 벤치마크, 목업)을 역할 노트북으로 조립한다
approved_by: 연구 책임자(사용자)
approved_on: 2026-11-19
files:
  - scripts/assembly/**
  - scripts/gen3/cells_*.py
  - scripts/gen3/build_notebook_1*.py
  - scripts/gen3/check_notebook_cells.py
  - sim2d_gen3/nbtools/**
  - tests/gen3/**
  - notebooks/00_setup.ipynb
  - notebooks/01_train.ipynb
  - notebooks/04_benchmark.ipynb
  - notebooks/05_mockup.ipynb
  - notebooks/10_gen2_experiment_design.ipynb
  - notebooks/11_gen2_train.ipynb
  - notebooks/12_gen2_simulate.ipynb
  - notebooks/13_gen2_benchmark.ipynb
  - scripts/governance/lib_results.py
  - tests/governance/**
  - generations/**
  - docs/governance/**
---

# Gen.3.3 개정 선언

승인 근거: 2026-11-19 연구 책임자 지시 "감사 통과 시 00~05 노트북으로 리팩토링하며, 각 세대별 순차적 조립 진행"과 "노트북에서는 상대 경로를 통해
각 출력물에 접근(생성이 안 된 경우 생성, 저장, 접근의 순서로 진행)". 작업 지시서는 `docs/research/audit/specs/20261119_G33_role_notebook_assembly_spec.md`.

## 변경 내용

- 새로 만드는 것: 조립기 `scripts/assembly/`, Generation 3 절 모듈 `scripts/gen3/cells_<역할>.py`(설정, 학습, 벤치마크, 목업), 역할 노트북
  `notebooks/00_setup.ipynb`, `01_train.ipynb`, `04_benchmark.ipynb`, `05_mockup.ipynb`(지금은 Generation 3 절만 담는다. 02, 03은 Generation 3에 해당 절이 없어 만들지 않는다),
  결과 접근 도우미(`scripts/governance/lib_results.py`, 거버넌스 라이브러리), 시험.
- 바꾸는 것: 노트북 10~13 생성기를 절 모듈을 쓰는 얇은 래퍼로(노트북 10~13의 동작은 그대로, 빠진 머리 주석만 채울 수 있다), 노트북 점검 도구가 역할 노트북도 점검하도록.
- 바꾸지 않는 것: 학습·평가·환경·링크 소스의 동작, Generation 1·2, 봉인 공유 라이브러리, 노트북 01~09 원본, 기존 결과 폴더. 노트북 10~13 파일은 이 개정에서 지우지 않는다
  (역할 노트북이 감사를 통과한 뒤 폐기 여부를 따로 정한다).
- 결과 재현성에 미치는 영향: 계산 코드는 바꾸지 않는다. 소스 정체성 목록(`manifest.SOURCE_FILES`)에 들어가는 파일을 바꾸면 해시가 달라지므로 그 목록의 파일은 건드리지 않는다.

## 검사 기록

- 작업 지시서의 인수 조건(조립 결정성, 린터 오류 0, 시험, 실제 커널 실행)과 독립 감사 X9 결과를 `VERSIONS.md`에 적는다.

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.3`(묶음별로 나눠 커밋)
- 태그(감사 PASS 뒤): `Gen.3.3`
- 레지스트리 갱신: `revision`을 Gen.3.3으로, 조립 산출물 노트북 소유 확인
- `docs/governance/VERSIONS.md`에 행 추가
