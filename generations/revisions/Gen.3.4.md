---
revision: Gen.3.4
generation: gen3
status: approved
reason: 독립 감사 X9가 찾은 경미 결함 10건을 고친다(결과 접근 도우미, 세대 검사기, 학습 절 안내와 보기 셀, 시험, 문서)
approved_by: 연구 책임자(사용자)
approved_on: 2026-11-19
files:
  - scripts/governance/lib_results.py
  - scripts/governance/check_generations.py
  - tests/governance/**
  - docs/governance/**
  - generations/registry.json
  - scripts/gen3/cells_*.py
  - scripts/assembly/lib_assembly.py
  - notebooks/00_setup.ipynb
  - notebooks/01_train.ipynb
  - notebooks/04_benchmark.ipynb
  - notebooks/05_mockup.ipynb
  - notebooks/10_gen2_experiment_design.ipynb
  - notebooks/11_gen2_train.ipynb
  - notebooks/12_gen2_simulate.ipynb
  - notebooks/13_gen2_benchmark.ipynb
  - tests/gen3/**
  - docs/research/proposal/20261119_g33_notes.md
---

# Gen.3.4 개정 선언

승인 근거: 2026-11-19 연구 책임자 지시 "00~05 노트북 재구성까지 진행". 감사 보고서는 `docs/research/audit/20261119_X9_role_notebook_audit.md`(판정 PASS, 경미 10, 참고 8).
Generation 2, 1 절을 같은 조립기와 도우미에 얹기 전에 경미 결함을 먼저 닫는다.

## 변경 내용

- 고치는 것: X9-01(없는 드라이브 root에서 `run=True`가 끝나지 않음), X9-02(Windows 예약 장치 이름), X9-03(실패 정리가 이미 있던 0바이트 파일을 지움),
  X9-06(끝에 공백이나 점이 있는 조각), X9-07(코드 울타리 속 `## Generation N` 줄), X9-08(레지스트리에 없는 세대 제목에서 검사기가 죽음), X9-09(공통 절 셀이 `cells_*`를 임포트해도
  보고되지 않음), X9-10과 X9-11(학습 절 머리말과 보기 셀이 학습기 출력 기본값과 어긋남), X9-12(기본값 일치와 상대 이름 갈래를 확인하는 시험 없음), X9-13(개요 문구가
  분석 캐시 저장을 밝히지 않음), X9-04·X9-05·X9-17(동시 호출 비보장과 정리 범위를 문서에, 읽기 전용 안내 문구), X9-14·X9-16(보고서와 결과 문서 부록의 옛 경로 표기).
- 바꾸지 않는 것: 계산 코드 전부. X9-15(해시 캐시 키 `(경로, 크기, mtime)`)는 `manifest.py`가 소스 정체성 목록에 든 파일이라 계산 코드 개정에서 따로 고친다.
  X9-18(생성 셀이 `access_result`를 쓰지 않음)은 Generation 2, 1 절의 새 생성 셀부터 적용한다.
- 결과 재현성에 미치는 영향: 없음(계산·소스 정체성 목록의 파일을 바꾸지 않는다).

## 검사 기록

- 새 시험이 옛 코드에서 실패하고 수정 뒤 통과함을 확인(검사기 3개, 도우미 예약 이름 시험은 옛 코드에서 멈춤). 전체 시험 결과는 `VERSIONS.md` 행.

## 마무리

- 커밋 트레일러: `Gen: 3`, `Revision: Gen.3.4`(묶음별로 나눠 커밋)
- 태그: `Gen.3.4`(시험 통과 뒤)
- 레지스트리 갱신: `revision`을 Gen.3.4로
- `docs/governance/VERSIONS.md`에 행 추가
