---
revision: Gen.1.2
generation: gen1
status: approved
reason: 역할 노트북 00~05 조립의 마지막 단계로 Generation 1 절(노트북 01~05 원본의 셀)을 조립하고 원본의 저장된 출력을 outputs/gen1/로 꺼내 보관한다
approved_by: 연구 책임자(사용자)
approved_on: 2026-11-19
files:
  - scripts/gen1/cells_*.py
---

# Gen.1.2 개정 선언

승인 근거: 2026-11-19 연구 책임자 지시 "00~05 노트북 재구성까지 진행"(각 세대별 순차적 조립, 결과는 세대별로 분리하고 상대 경로로 접근). 작업 지시서는
`docs/research/audit/specs/20261119_G12_gen1_assembly_spec.md`. Generation 2 조립(Gen.2.1)과 같은 방식이다.

## 변경 내용

- 새로 만드는 것: Generation 1 절 모듈 `scripts/gen1/cells_<역할>.py`(설정, 학습, 시각화, 보조, 벤치마크, 목업). 이 모듈은 셀을 복사해 넣지 않고 조립 때 **원본 노트북 01~05를 읽어**
  원본의 `lf-normalized-v1` 해시를 확인한 뒤 셀 번호 구간으로 절을 만든다(노트북 04는 Gen.1.1 개정판). 코드 셀은 원본 바이트를 바꾸지 않고 앞에 잠금 앞머리(꺼짐이면 아무 일 없이 끝나고,
  켜졌어도 잠금과 확인 문구 `Gen.1.2 실행 확인`이 맞아야 실행)를 붙인다.
- 같은 개정에서 다른 소유 묶음에 생기는 것(별도 커밋): 공용 라이브러리와 린터의 보완(Generation 2 조립 감사 X10의 경미 결함 수정과 Generation 1 출력의 GIF 처리), 조립기 확장, 역할 노트북 재조립
  (`02_visualize` 신설, Generation 2 절 재조립 포함), 시험.
- 바꾸지 않는 것: **노트북 01~05 원본과 Generation 1의 기존 파일 전부**(해시 목록과 같음), 구세대 결과 폴더(`outputs/<run>`, `results/`, `runs/`, `logs/`, `model/`), Generation 2·3의 계산 코드, 봉인 공유 라이브러리.
  원본의 저장된 출력은 원본 파일에 그대로 두고 복사본을 `outputs/gen1/`에 꺼낸다.
- 결과 재현성에 미치는 영향: 없음(계산을 다시 하지 않는다).

## 검사 기록

- 작업 지시서의 인수 조건(원본 충실도 전수 대조, 린터 오류 0, 실제 커널 잠금 실행 오류 0, 출력 추출 결정성, 시험)과 독립 감사 X11 결과를 `VERSIONS.md`에 적는다.

## 마무리

- 커밋 트레일러: 이 개정의 모든 커밋(묶음별로 나눈 거버넌스, 조립, Generation 3 포함)에 `Gen: 1`, `Revision: Gen.1.2`
- 태그(감사 PASS 뒤): `Gen.1.2`
- 레지스트리 갱신: gen1 `revision`을 Gen.1.2로(완료), 동결 해시 목록은 새 파일 `scripts/gen1/cells_*.py`를 넣어 `freeze_manifest.py --owner gen1 --write`로 다시 쓴다(커밋 뒤)
- `docs/governance/VERSIONS.md`에 행 추가
