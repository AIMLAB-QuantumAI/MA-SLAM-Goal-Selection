# 문서 이름 규칙

`docs/` 아래에 **새로 만드는** 모든 `.md` 파일은 이 규칙을 따른다. 에이전트는 문서를 만들기 전에 이 파일을 먼저 본다.

## 원칙: 주제 폴더 + 폴더 안에서만 번호

새 문서는 **항상 주제에 맞는 폴더**에 둔다. `docs/` 루트에는 고정 이름 문서([아래](#docs-루트-고정-이름)) 외에 새 파일을 직접 만들지 않는다 — 프로젝트 전체를 아우르는 하나의 순번 카운터는 없다. 순번(`NNN`)을 쓰는 폴더는 **그 폴더 하나 안에서만** 1부터 매긴다. 다른 폴더의 번호와는 무관하다.

기존 폴더 중 어디에도 안 맞으면 [새 폴더를 만든다](#새-주제-폴더-만들기).

## `docs/` 루트 고정 이름

| 파일 | 규칙 |
|---|---|
| `docs/NAMING_CONVENTION.md`, `docs/VERSION.md`, `docs/QUICKSTART.md`, `docs/GUIDE.md` | 고정 이름(순번 없음) |
| `docs/LOCAL_ENV_REPORT.md` | 기존 문서, 리네임하지 않음 |

## 주제 폴더 목록과 각 폴더의 이름 규칙

| 폴더 | 용도 | 이름 규칙 |
|---|---|---|
| `docs/research/` | 일반 연구 문서(명세·보고서·로그·가이드·템플릿·의사결정·색인·감사) | 문서 종류별 **하위 폴더**에 두고(`docs/research/<CATEGORY>/`), 파일명에는 카테고리를 반복하지 않는다: `NNN_DESCRIPTION.md`. 순번은 **`docs/research/` 전체에서 하나**로 매긴다(하위 폴더가 나뉘어도 같은 카운터를 쓴다 — 파일이 어느 카테고리든 만들어진 순서를 그대로 보여주기 위해서다). 다음 번호는 `docs/research/`의 모든 하위 폴더를 통틀어 가장 큰 `NNN` + 1이다(지금은 **015**). 하위 폴더 이름은 [허용 카테고리](#docsresearch의-하위-폴더-허용-카테고리) 중 하나 |
| `docs/large_scale/` | 대규모 환경(1~128대) 설계 문서 | **순번 없이** `CATEGORY_DESCRIPTION.md`(예: `SPEC_LARGE_SCALE_ENV.md`). 색인은 `docs/large_scale/README.md` |
| `docs/agents/**` | multi-agent 체계 문서(`AGENT_PREAMBLE.md` 등) | 리네임하지 않음(기존 파일명 유지) |
| `docs/legacy/**` | 보관 문서(`work-summary.md` 등) | 리네임하지 않음 |
| `docs/vendor/**` | 제3자 출처·무결성 기록 | 기존 이름 유지 |
| `docs/equipment/**` | 실물 하드웨어(로봇 등) 스펙 조사 | 로봇별 하위 폴더(`docs/equipment/<로봇명>/`)에 두고, **순번 없이** `SPEC_CATEGORY_DESCRIPTION.md`(`docs/large_scale/`와 동일 패턴). 색인은 `docs/equipment/<로봇명>/README.md`. 1차 출처 원문(xacro/PDF 등)은 `docs/equipment/<로봇명>/vendor/`에 보존하고 `docs/vendor/**`와 동일하게 출처·무결성을 README로 기록 |

### `docs/research/`의 하위 폴더(허용 카테고리)

| 하위 폴더 | 용도 |
|---|---|
| `spec/` | 설계 명세 |
| `report/` | 실험·감사 보고서 |
| `log/` | 태스크·실험 로그 |
| `guide/` | 가이드·튜토리얼 |
| `template/` | 템플릿 |
| `decision/` | 의사결정 기록 |
| `index/` | 색인 |
| `audit/` | 감사·검증 보고서(문서 하나짜리 사람이 쓴 감사). **`docs/research/audits/`(복수형, 아래 예외)와는 다른 폴더**다 — 그쪽은 `TASK-NNN` 자동 증거 산출물이고, `audit/`(단수형)는 이 규칙을 따르는 일반 감사 문서다 |

예시: `docs/research/spec/001_PROJECT_SCOPE.md`, `docs/research/index/004_TASK_LOG.md`, `docs/research/report/009_EXACT_MATCHING_JOINT_Q_TRAINING.md`

새 카테고리가 필요하면 이 표에 하위 폴더를 추가한다(소문자, 단수형).

### `docs/research/` 안의 예외

| 대상 | 규칙 |
|---|---|
| `docs/research/audits/**`(복수형), `docs/research/bundles/**` | `TASK-NNN` 증거 산출물, 동결. 이름 변경 금지. 위 `audit/`(단수형, 사람이 쓰는 감사 문서)와 혼동하지 않는다 |
| `docs/research/logs/TASK-*` | **에이전트 작업 로그.** `AGENTS.md`의 `TASK-<number>_<slug>_<YYYYMMDD-HHMMSS+offset>.md` 규칙을 따른다. 기존 로그는 이름을 바꾸지 않는다 |

에이전트 작업 로그를 이 규칙에서 뺀 이유: `AGENTS.md`, `.agents/skills/`, `docs/agents/`, 자율 실행 큐(`queue.json`의 `result_log`)와 `docs/research/index/004_TASK_LOG.md`의 링크 형식이 모두 `TASK-<id>_...` 이름에 묶여 있다. 사람이 쓰는 보고서·명세·가이드는 위 `docs/research/<category>/NNN_DESCRIPTION.md` 형식을 쓴다.

## 새 주제 폴더 만들기

기존 폴더(`agents`, `handoff`, `large_scale`, `legacy`, `research`, `vendor`) 어디에도 안 맞으면 `docs/<주제>/`를 새로 만든다. 만들 때 그 폴더만의 이름 규칙(순번을 쓸지, 날짜를 쓸지, 아예 안 쓸지)을 정하고 이 문서의 ["주제 폴더 목록" 표](#주제-폴더-목록과-각-폴더의-이름-규칙)에 행을 추가한다. 순번을 쓰기로 하면 **그 폴더 안에서만** 3자리로 1부터 매긴다 — 다른 폴더의 번호를 이어받지 않는다. 색인이 필요하면 그 폴더에 `README.md`를 둔다(`docs/large_scale/README.md` 참고).

## 기존 문서 리네임 이력 (`docs/research/`)

리팩토링(v0.1.2)에서 역할별로 아래처럼 바꿨다. 옛 이름은 `git log --follow`로 추적된다.

| 번호 | 이전 이름 | 새 이름 |
|---|---|---|
| 001 | `PROJECT_SCOPE.md` | `001_SPEC_PROJECT_SCOPE.md` |
| 002 | `DECISIONS.md` | `002_DECISION_DECISIONS.md` |
| 003 | `EXPERIMENT_LOG.md` | `003_LOG_EXPERIMENT.md` |
| 004 | `TASK_LOG_INDEX.md` | `004_INDEX_TASK_LOG.md` |
| 005 | `TASK_LOG_TEMPLATE.md` | `005_TEMPLATE_TASK_LOG.md` |
| 006 | `CODEX_REPORT_TEMPLATE.md` | `006_TEMPLATE_CODEX_REPORT.md` |
| 007 | `CHECKPOINT_PHYSICAL_RECORDING_GUIDE.md` | `007_GUIDE_CHECKPOINT_PHYSICAL_RECORDING.md` |
| 008 | `CONTROL_SPEED_AND_BFS_PATH_AUDIT.md` | `008_AUDIT_CONTROL_SPEED_BFS_PATH.md` |
| 009 | `EXACT_MATCHING_JOINT_Q_FULL_TRAINING_REPORT.md` | `009_REPORT_EXACT_MATCHING_JOINT_Q_TRAINING.md` |
| 010 | `IDEAL_PATH_TRAINING_ENVIRONMENT_SPEC.md` | `010_SPEC_IDEAL_PATH_TRAINING_ENV.md` |
| 011 | `ISAAC3D_ENVIRONMENT_IMPLEMENTATION_SPEC.md` | `011_SPEC_ISAAC3D_ENV_IMPLEMENTATION.md` |
| 012 | `ISAAC3D_JOINT_Q_PRETRAINING_MODEL_IO_SPEC.md` | `012_SPEC_ISAAC3D_JOINT_Q_PRETRAINING_IO.md` |
| 013 | `TERRA-085_LONG2_RESULT_KO.md` | `013_REPORT_TERRA085_LONG2_RESULT.md` |
| 014 | `TERRA051_COVERAGE_DIAGNOSIS.md` | `014_REPORT_TERRA051_COVERAGE_DIAGNOSIS.md` |

`002`, `003`, `004`는 append-only 기록이다. 이름만 바뀌었고 내용은 그대로이며, 이후에도 기존 항목을 수정하지 않는다.

위 표는 v0.1.2 시점의 리네임 기록이라 그대로 둔다. 이후 2026-09-22에 같은 14개 문서를 다시
카테고리별 하위 폴더로 옮기고 파일명에서 `CATEGORY` 태그를 뺐다 — 번호(`NNN`)와
`DESCRIPTION` 부분은 그대로다. 예를 들어 위 표의 "새 이름" 칸에 있는
`007_GUIDE_CHECKPOINT_PHYSICAL_RECORDING.md`는 현재 `docs/research/guide/007_CHECKPOINT_PHYSICAL_RECORDING.md`다.
변환 규칙은 `NNN_CATEGORY_DESCRIPTION.md` → `<category-lowercase>/NNN_DESCRIPTION.md`이며,
14개 전체의 현재 경로는 위 [하위 폴더 허용 카테고리](#docsresearch의-하위-폴더-허용-카테고리) 표와
저장소의 실제 디렉터리 구조를 보면 된다.

## 이 문서의 변경 이력

- v0.1.2: `docs/research/`의 일반 문서 14개를 `NNN_CATEGORY_DESCRIPTION.md`로 리네임, 규칙 최초 도입(당시는 "`docs/` 전체에서 하나의 카운터"로 서술).
- 2026-09-22: `docs/large_scale/`, `docs/handoff/` 두 주제 폴더가 생기면서 "폴더 하나에 카운터 하나"라는 실제 관행과 규칙 문서 서술(전체 공용 카운터)이 어긋난 것을 바로잡았다. **순번은 프로젝트 전체가 아니라 폴더 안에서만 쓴다**로 원칙을 명확히 하고, 폴더별 규칙을 표로 정리했다. `docs/research/` 안의 기존 001~014 번호와 파일명은 바뀌지 않았다.
- 2026-09-22 (2차): `docs/research/` 하위에 파일을 직접 두지 않기로 하고, 14개 문서를 전부
  카테고리별 하위 폴더(`spec/`, `report/`, `log/`, `guide/`, `template/`, `decision/`,
  `index/`, `audit/`)로 옮기면서 파일명에서 `CATEGORY` 태그를 뺐다(`NNN_CATEGORY_DESC.md` →
  `<category>/NNN_DESC.md`). 순번은 여전히 `docs/research/` 전체에서 하나로 공유한다(하위
  폴더별로 다시 1부터 매기지 않음). 문서 간 상호 참조와 외부 거버넌스 문서
  (`AGENTS.md`, `docs/agents/**`, `.agents/skills/**`)의 경로도 함께 갱신했다.
