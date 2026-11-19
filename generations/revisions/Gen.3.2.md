---
revision: Gen.3.2
generation: gen3
status: approved
reason: 결과를 세대별 폴더로 분리해 Generation 3 결과를 outputs/gen3로 옮기고, 독립 감사 X8의 호환 패키지 경미 결함 둘을 고친다
approved_by: 연구 책임자(사용자)
approved_on: 2026-11-19
files:
  - sim2d_gen2/__init__.py
  - tests/gen3/**
  - scripts/gen3/build_notebook_1*.py
  - notebooks/10_gen2_experiment_design.ipynb
  - notebooks/11_gen2_train.ipynb
  - notebooks/12_gen2_simulate.ipynb
  - notebooks/13_gen2_benchmark.ipynb
  - generations/registry.json
  - scripts/governance/lint_names.py
  - tests/governance/**
  - docs/governance/**
---

# Gen.3.2 개정 선언

승인 근거: 2026-11-19 연구 책임자 지시 "outputs은 각 세대별로 분리. 노트북에서는 상대 경로를 통해 각 출력물에 접근(생성이 안 된 경우
생성, 저장, 접근의 순서로 진행)".

## 변경 내용

- 바꾸는 것:
  - Generation 3 결과 폴더 `outputs/gen2/real_scale_20261119/`(31 MB, 저장소 밖 산출물)를 `outputs/gen3/real_scale_20261119/`로 옮긴다
    (같은 드라이브의 이름 바꾸기, 이동 전후 파일 수·바이트·목록 해시 대조, `outputs/gen3/move_record_20261119.json`에 기록).
    결과 파일 안에 기록된 옛 절대 경로는 고쳐 쓰지 않는다(계획·결과 파일의 해시가 달라지기 때문).
  - 옛 위치를 읽는 시험 `tests/gen3/test_f5_fixes.py`의 경로와 노트북 생성기 설명 문구의 경로를 새 위치로 맞추고 노트북 10~13을 다시 생성한다.
  - 호환 패키지 `sim2d_gen2/__init__.py`: X8-02(`python -m sim2d_gen2.*` 실패)와 X8-03(별칭 임포트가 실제 모듈의 `__spec__`을 덮어씀, 다시 불러오면
    찾기 객체 중복)을 고치고 시험을 더한다.
  - 레지스트리의 Generation 3 `results_legacy_locations`를 없애고(`outputs/gen2`는 Generation 2의 자리로 돌아간다), 결과 문서와 용어집을 맞춘다.
- 바꾸지 않는 것: 학습·평가 동작, 결과 파일 내용, 형식 이름, Generation 1·2와 봉인 공유 라이브러리. 구세대 결과(`outputs/<run>`, `results/`, `runs/`, `logs/`)는
  이 개정에서 옮기지 않는다(Gen.1.x, Gen.2.x 조립 개정에서 세대 판별 근거와 함께 다룬다).
- 결과 재현성에 미치는 영향: 코드 변경은 호환 패키지뿐이라 소스 해시 목록에는 영향이 없다. 옮긴 결과 안에 기록된 절대 경로는 옛 위치를 가리킨다.

## 검사 기록

- 이동 전후 대조: 커밋 직전에 기록.
- `tests/gen3`: 커밋 직전에 기록(Gen.3.1 감사 때 732개 통과).
- 감사: 이동과 호환 수정은 작아서 별도 감사는 하지 않고 다음 개정(Gen.3.3, 역할 노트북 조립)의 감사가 함께 본다.

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.2`
- 태그: `Gen.3.2`(검사 통과 뒤)
- 레지스트리 갱신: `revision`을 Gen.3.2로
- `docs/governance/VERSIONS.md`에 행 추가
