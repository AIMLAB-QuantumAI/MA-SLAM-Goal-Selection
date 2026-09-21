# 문서 이름 규칙

`docs/` 아래에 **새로 만드는** 모든 `.md` 파일은 이 규칙을 따른다. 에이전트는 문서를 만들기 전에 이 파일을 먼저 본다.

## 형식

```
<NNN>_<CATEGORY>_<DESCRIPTION>.md
```

| 부분 | 규칙 |
|---|---|
| `NNN` | 3자리 순번(001, 002, ...). **`docs/` 전체에서 하나의 카운터**를 쓴다. 다음 번호는 현재 존재하는 가장 큰 `NNN` + 1이다(지금은 **015**). |
| `CATEGORY` | 아래 표의 허용 값 중 하나(UPPER_SNAKE_CASE). |
| `DESCRIPTION` | 영문 대문자와 밑줄(UPPER_SNAKE_CASE)로 쓴 설명. 한글·공백·소문자를 쓰지 않는다. |

### 허용 카테고리

| CATEGORY | 용도 |
|---|---|
| `SPEC` | 설계 명세 |
| `REPORT` | 실험·감사 보고서 |
| `LOG` | 태스크·실험 로그 |
| `GUIDE` | 가이드·튜토리얼 |
| `TEMPLATE` | 템플릿 |
| `DECISION` | 의사결정 기록 |
| `INDEX` | 색인 |
| `AUDIT` | 감사·검증 |

### 예시

- `001_SPEC_PROJECT_SCOPE.md`
- `004_INDEX_TASK_LOG.md`
- `009_REPORT_EXACT_MATCHING_JOINT_Q_TRAINING.md`

## 적용 범위와 예외

새 문서에 적용되는 규칙이며, 아래는 이 규칙에서 **제외**한다. 이름을 바꾸면 참조가 깨지거나 다른 규칙과 충돌하기 때문이다.

| 대상 | 규칙 |
|---|---|
| `docs/NAMING_CONVENTION.md`, `docs/VERSION.md`, `docs/QUICKSTART.md`, `docs/GUIDE.md` | 고정 이름(순번 없음) |
| `docs/LOCAL_ENV_REPORT.md` | 기존 문서, 리네임하지 않음 |
| `docs/large_scale/**` | 대규모 환경 문서 모음. **순번 없이** `CATEGORY_DESCRIPTION.md`(예: `SPEC_LARGE_SCALE_ENV.md`)로 쓰고 색인은 `docs/large_scale/README.md`에 둔다. 이 폴더는 `docs/` 순번 카운터에 넣지 않는다 |
| `docs/legacy/**` | 보관 문서(`work-summary.md` 등), 리네임하지 않음 |
| `docs/vendor/**` | 제3자 출처·무결성 기록, 기존 이름 유지 |
| `docs/agents/**` | multi-agent 체계 문서(`AGENT_PREAMBLE.md` 등), 리네임하지 않음 |
| `docs/research/audits/**`, `docs/research/bundles/**` | `TASK-NNN` 증거 산출물, 동결. 이름 변경 금지 |
| `docs/research/logs/TASK-*` | **에이전트 작업 로그.** `AGENTS.md`의 `TASK-<number>_<slug>_<YYYYMMDD-HHMMSS+offset>.md` 규칙을 따른다. 기존 로그는 이름을 바꾸지 않는다. |

에이전트 작업 로그를 제외한 이유: `AGENTS.md`, `.agents/skills/`, `docs/agents/`, 자율 실행 큐(`queue.json`의 `result_log`)와
`004_INDEX_TASK_LOG.md`의 링크 형식이 모두 `TASK-<id>_...` 이름에 묶여 있다. 사람이 쓰는 보고서·명세·가이드는 위 형식을 쓴다.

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
