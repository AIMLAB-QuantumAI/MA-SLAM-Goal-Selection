---
revision: Gen.N.R
generation: genN
status: draft
reason: 이 개정이 필요한 이유 한 줄(무엇을 왜 바꾸는가)
approved_by:
approved_on:
files:
  - 바꿀 파일의 저장소 상대 경로(이 세대 소유 파일만, 봉인 공유 라이브러리 파일은 따로 근거를 적는다)
---

# Gen.N.R 개정 선언

복사해서 `generations/revisions/Gen.N.R.md`로 저장한다(밑줄로 시작하는 이 파일은 검사기가 읽지 않는다).

## 머리말 필드 규칙

| 필드 | 규칙 |
| :--- | :--- |
| `revision` | 파일 이름과 같은 `Gen.N.R`. R은 직전 개정보다 1 크다 |
| `generation` | `gen<N>`, revision의 N과 같다 |
| `status` | `draft`(작성 중, 검사기는 무시하고 위반으로 본다) 또는 `approved` |
| `reason` | 비우면 위반 |
| `approved_by` | 승인한 사람(연구 책임자). 비우면 위반 |
| `approved_on` | `YYYY-MM-DD` |
| `files` | 바꿀 파일 목록(glob 허용). 목록에 없는 동결 파일을 바꾸면 위반 |

## 변경 내용

- 바꾸는 것:
- 바꾸지 않는 것(같은 세대의 다른 파일, 다른 세대):
- 결과 재현성에 미치는 영향(옛 결과·체크포인트와 비교 가능한가):

## 검사 기록

- `check_generations.py --staged` 결과:
- 시험(해당 세대 시험만):
- 감사(있다면 보고서 경로):

## 마무리

- 커밋 트레일러: `Gen: N`, `Revision: Gen.N.R`
- 태그(감사 PASS 뒤): `gen-N.R`
- 레지스트리 갱신: `revision`을 Gen.N.R로, 동결 세대면 `freeze_manifest.py --owner genN --write`로 해시 목록 재작성
- `docs/governance/VERSIONS.md`에 행 추가(append)
