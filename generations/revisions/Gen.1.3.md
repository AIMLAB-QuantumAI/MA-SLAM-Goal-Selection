---
revision: Gen.1.3
generation: gen1
status: approved
reason: 노트북 폴더에는 역할 노트북 00~05만 두고 옛 노트북 01~05 원본을 notebooks/backup/으로 옮긴다
approved_by: 연구 책임자(사용자)
approved_on: 2026-11-19
files:
  - notebooks/01_train_2d_ippo.ipynb
  - notebooks/02_analyze_visualize.ipynb
  - notebooks/03_launch_isaac_mappo.ipynb
  - notebooks/04_benchmark_models.ipynb
  - notebooks/05_simul_mockup.ipynb
  - notebooks/backup/0[1-5]_*.ipynb
  - scripts/gen1/cells_*.py
  - scripts/legacy_control_baselines.py
  - tests/test_notebook_train_settings.py
---

# Gen.1.3 개정 선언

승인 근거: 2026-11-19 연구 책임자 지시 "최종 구조 00-05만 유지하고 나머지 노트북은 notebooks/backup으로 이동해".

## 변경 내용

- 바꾸는 것: Generation 1 노트북 원본 5개(01~05)를 `git mv`로 `notebooks/backup/`으로 옮긴다(이력 보존, 파일 내용 불변). Generation 1 절 모듈 `scripts/gen1/cells_*.py`가 원본을 읽는 경로를
  새 위치로 바꾼다(고정한 해시는 그대로). `scripts/legacy_control_baselines.py`가 노트북 04를 기본으로 찾는 경로 세 곳과 `tests/test_notebook_train_settings.py`가 노트북 01을 읽는 경로도 새 위치로 바꾼다.
- 바꾸지 않는 것: 원본 노트북의 내용(해시 불변), 다른 세대, 학습·평가 코드, 결과 폴더.
- 결과 재현성에 미치는 영향: 없음(파일 위치만 바뀐다).

## 마무리

- 커밋 트레일러: `Gen: 1`, `Revision: Gen.1.3`
- 태그: `Gen.1.3`(검사 통과 뒤)
- 레지스트리 갱신: gen1 `revision`을 Gen.1.3으로, 노트북 목록과 동결 해시 목록의 경로를 새 위치로(`freeze_manifest.py --owner gen1 --write`)
- `docs/governance/VERSIONS.md`에 행 추가
