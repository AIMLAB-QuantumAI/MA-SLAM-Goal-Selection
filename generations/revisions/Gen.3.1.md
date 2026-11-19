---
revision: Gen.3.1
generation: gen3
status: approved
reason: Generation 3의 코드명 gen2를 gen3로 바꿔 패키지·디렉터리·클래스·결과 루트·환경변수를 공식 세대 번호와 맞춘다
approved_by: 연구 책임자(사용자)
approved_on: 2026-11-19
files:
  - sim2d_gen3/**
  - sim2d_gen2/__init__.py
  - scripts/gen3/**
  - tests/gen3/**
  - notebooks/10_gen2_experiment_design.ipynb
  - notebooks/11_gen2_train.ipynb
  - notebooks/12_gen2_simulate.ipynb
  - notebooks/13_gen2_benchmark.ipynb
  - generations/registry.json
  - generations/naming.json
  - docs/governance/**
---

# Gen.3.1 개정 선언

실행 계획과 실행 기록은 `docs/governance/RENAME_PLAN_gen2_to_gen3.md`(8절)에 있다.

## 변경 내용

- 바꾸는 것: 패키지 `sim2d_gen2` -> `sim2d_gen3`, `scripts/gen2` -> `scripts/gen3`, `tests/gen2` -> `tests/gen3`(`git mv`로 이력 보존), 클래스
  `Gen2Env` -> `Gen3Env`, 기본 결과 루트 `outputs/gen2` -> `outputs/gen3`, 환경변수 `MA_SLAM_GEN2_*` -> `MA_SLAM_GEN3_*`, 이 이름들을 쓰는 내부 식별자와 주석.
  노트북 10~13은 생성기로 다시 만들었다.
- 새로 만드는 것: 호환 안내 패키지 `sim2d_gen2/__init__.py`(경고 한 번, 하위 모듈 별칭), 별칭 `Gen2Env`·`train_gen2`, 옛 환경변수 읽기, 시험
  `tests/gen3/test_rename_compat.py`.
- 바꾸지 않는 것: 다른 세대(Generation 1·2), 봉인 공유 라이브러리, 지도 스위트 자료(`assets/map/**`), 결과 파일에 기록된 형식 이름(`gen2_*_v1`,
  행의 `gen2` 키, `gen2:` 정책 접두사 등), 노트북 파일 이름, 기존 결과 폴더(`outputs/gen2/**`).
- 결과 재현성에 미치는 영향: 학습·평가 동작은 바꾸지 않았다(이름 치환만). 그러나 소스 파일 내용이 바뀌므로 `run_manifest_sha256`과
  `eval_condition_sha256`이 이전 값과 다르다. 이름 변경 이전 결과 행·체크포인트는 이후 코드의 행과 짝 비교가 거부된다.
  확증 평가는 이 개정 이후 코드로 새로 돌린다.

## 검사 기록

- 변경 전 `tests/gen2`: 719 통과. 변경 후: 커밋 직전에 기록(`VERSIONS.md` 행 참고).
- `check_generations.py --staged`, `lint_notebooks.py --staged --fast`, `lint_names.py --staged`: 커밋 직전에 기록.
- 감사: 독립 재감사 결과를 받은 뒤 `VERSIONS.md`에 적고 태그를 단다.

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.1`
- 태그(감사 PASS 뒤): `Gen.3.1`
- 레지스트리 갱신: `revision`을 Gen.3.1로(완료). 활성 세대라 동결 해시 목록은 없다.
- `docs/governance/VERSIONS.md`에 행 추가
