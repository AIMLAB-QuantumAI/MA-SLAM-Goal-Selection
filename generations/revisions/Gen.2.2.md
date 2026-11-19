---
revision: Gen.2.2
generation: gen2
status: approved
reason: 노트북 폴더에는 역할 노트북 00~05만 두고 옛 노트북 06~09 원본을 notebooks/backup/으로 옮긴다
approved_by: 연구 책임자(사용자)
approved_on: 2026-11-19
files:
  - notebooks/06_train_external_maps.ipynb
  - notebooks/07_benchmark_models.ipynb
  - notebooks/08_simul_mockup.ipynb
  - notebooks/09_component_task_environments.ipynb
  - notebooks/backup/0[6-9]_*.ipynb
  - scripts/gen2/cells_*.py
---

# Gen.2.2 개정 선언

승인 근거: 2026-11-19 연구 책임자 지시 "최종 구조 00-05만 유지하고 나머지 노트북은 notebooks/backup으로 이동해".

## 변경 내용

- 바꾸는 것: Generation 2 노트북 원본 4개(06~09)를 `git mv`로 `notebooks/backup/`으로 옮긴다(이력 보존, 파일 내용 불변). Generation 2 절 모듈 `scripts/gen2/cells_*.py`가 원본을 읽는 경로를
  새 위치로 바꾼다(고정한 해시는 그대로).
- 바꾸지 않는 것: 원본 노트북의 내용(해시 불변), 다른 세대, 학습·평가 코드, 결과 폴더.
- 결과 재현성에 미치는 영향: 없음(파일 위치만 바뀐다).

## 마무리

- 커밋 트레일러: `Gen: 2`, `Revision: Gen.2.2`
- 태그: `Gen.2.2`(검사 통과 뒤)
- 레지스트리 갱신: gen2 `revision`을 Gen.2.2로, 노트북 목록과 동결 해시 목록의 경로를 새 위치로(`freeze_manifest.py --owner gen2 --write`)
- `docs/governance/VERSIONS.md`에 행 추가
