# 커밋·태그 정책

작성 2026-11-19, 작업 GOV0. 커밋·태그·푸시·훅 설치는 의장(또는 사용자)이 한다. 이 문서와 도구는 그 일을 돕고 막아야 할 것을 막는다.

## 1. 현재 상태(2026-11-19 12:3x 조사, 읽기 전용: `git status`, `git log`, `git diff --stat`)

브랜치 `2d-simul-project`. Generation 3 작업 전부가 미커밋이던 위험은 **2026-11-19 12:09~12:10의 커밋 6개로 해소되었다**
(이 작업 도중 의장이 커밋함): `49566f5` feat(gen3) 지도 스위트 v2, `8b1502f` feat(gen3) `sim2d_gen2`·시험·도구, `c1688e8` feat(gen3)
노트북 10~13, `7b74b34` fix(maps) 원시 지도 위치, `2aabf64` docs(gen3) 계획·감사·노트, `177c614` docs(research) 문헌 카드. 이어서
12:38에 `22040ed` docs(gen3) X7 재감사 기록·J1c 노트가 커밋되었다. `git status -sb` 기준 원격보다 7커밋 앞서 있다(푸시 전).

남은 미커밋 변경(거버넌스 산출물 제외, 12:40 기준):

| 묶음 | 파일 | 상태 | 판단 |
| :--- | :--- | :--- | :--- |
| 타 작업(노트북 04 대조군 그림 작업) | `notebooks/04_benchmark_models.ipynb`(+405 -152), `scripts/legacy_control_baselines.py`(+777 -63) | 수정 | **이 작업 범위 밖, 커밋 금지.** Generation 1 동결 파일이므로 커밋하려면 Gen.1.1 개정 선언이 필요(결정 필요 G-1) |
| 타 작업 | `assets/figure/04_benchmark_models/control_comparison/` 수정 4개, 새 그림 8개 | 수정·미추적 | 위와 같은 작업의 그림. 검사 범위 밖(`assets/`)이지만 같은 묶음으로 다룬다. 커밋 금지 |
| 거버넌스 | `generations/**`(5), `scripts/governance/**`(12 + 훅 2), `tests/governance/**`(5), `docs/governance/**`(8), `docs/research/proposal/20261119_gov0_notes.md` | 미추적 | 의장 검토 뒤 거버넌스 단독 커밋(명세 `20261119_GOV0_generation_governance_spec.md`는 이미 추적 중) |

검사기 결과(작업 트리 모드)는 위 상태 그대로 위반을 낸다: B1·E1 각 2건(노트북 04, `legacy_control_baselines.py`), D1(gen1과
거버넌스 묶음 혼재). 이것은 "섞어 커밋하지 말라"는 정상 경고다.

## 2. 다음 커밋 묶음 제안(의장 실행)

| 순서 | 커밋 | 파일 | 조건 |
| :--- | :--- | :--- | :--- |
| 1 | `chore(governance): Add generation registry, isolation checker, linters and hooks` | 거버넌스 묶음 전부(`git add generations scripts/governance tests/governance docs/governance docs/research/proposal/20261119_gov0_notes.md`) | 의장 검토, `check_generations.py --staged`가 거버넌스 단독임을 확인(D1 없음) |
| 2 | 훅 활성화: `python scripts/governance/install_hooks.py`(커밋 1 뒤, `--dry-run`으로 먼저 확인) | 저장소 설정만 | 커밋 1 완료 |
| 3 | (결정 G-1 뒤) `feat(gen1): ...` + `Gen: 1`, `Revision: Gen.1.1` | 노트북 04, `legacy_control_baselines.py`, 그림 | Gen.1.1 개정 선언 승인. 아니면 그 작업 담당이 별도로 정리 |

Generation 3 작업의 첫 스냅샷은 위 1절의 커밋 6개(+`22040ed`)로 이미 끝났으므로 따로 묶을 것이 없다. 다만 그 커밋들은 이 정책
이전이라 거버넌스 검사를 거치지 않았다. 커밋 1 뒤 `check_generations.py`(작업 트리)로 다시 보면 Generation 3 소유의 위반은 0이다
(동적 임포트 경고만 있음).

커밋 2 메시지 본문 예(저장소 관례: 영어 Conventional Commits, 대문자로 시작하는 요약, 본문은 무엇과 왜):

```
chore(governance): Add generation registry, isolation checker, linters and hooks

Record which files belong to Generation 1, 2 and 3, the sealed shared
library and the shared documents, with frozen hashes taken at 177c614.
Add a read-only checker for ownership, frozen integrity, import isolation
and cross-generation changes, name and notebook linters, a results
index format, a checkpoint reminder and pre-commit and commit-msg hooks.
Generation 3 keeps its current path names until revision Gen.3.1.
```

## 3. 커밋 단위와 메시지

- **한 커밋에 한 세대.** 공유(봉인 공유 라이브러리)와 거버넌스는 각각 별도 커밋. `shared_docs`(작업 로그, 문헌)와 역할 노트북 조립
  산출물은 묶음 계산에 넣지 않는다(검사기 규칙 D).
- 범위(scope): `gen1`, `gen2`, `gen3`, `governance`, `shared`(봉인 공유 개정), 그 밖의 기존 관례(`maps`, `research`, `benchmark`)도 허용.
- 제목: `<type>(<범위>): <대문자로 시작하는 요약>`, 72자 이하. type은 feat, fix, docs, chore, refactor, test, perf, build, ci, style, revert.
- 개정 커밋은 트레일러 두 줄: `Gen: N`, `Revision: Gen.N.R`(commit-msg 훅이 검사).
- 금지 표현: AI·에이전트·도구 표기(`Co-Authored-By`, `Generated with`, 모델·도구 이름), "사용자 요청/결정/지시", "이 세션", "킥오프",
  "하위 작업자" 같은 작업 경위(저장소 규칙, commit-msg 훅이 검사). 하네스가 자동으로 붙이는 `Co-Authored-By`도 훅이 막으므로 지운다.
- 푸시는 사용자가 요청할 때만.

## 4. 커밋 주기

1. 작업 단위마다: 작업자 완료 보고와 의장 검증이 끝난 직후.
2. 세션 종료 전.
3. 구조 변경 직전: 이름 변경(Gen.3.1), 훅 활성화, 개정 시작, 대량 이동. 이때는 로컬 백업 브랜치 `backup/<YYYYMMDD>-<주제>`도 만든다.
4. 감사 PASS 직후: 태그 `gen-N.R`(개정 완료) 또는 `gen-N.R-audit-<id>`(중간 감사).

미커밋 경고: `python scripts/governance/checkpoint_status.py`(읽기 전용). 미커밋 변경이 기본 4시간 또는 30개 파일을 넘거나 여러 소유
묶음에 걸치면 경고한다(`--hours`, `--files`, `--strict`). 2026-11-19 현재 결과: 미커밋 38개(거버넌스 산출물 포함), 경고 2건(파일 수, 여러 묶음).

## 5. 개정(동결 세대·봉인 공유 수정) 절차

1. `generations/revisions/_TEMPLATE.md`를 `Gen.N.R.md`로 복사, `files`와 `reason`을 채우고 `status: draft`.
2. 연구 책임자 승인 뒤 `status: approved`, `approved_by`, `approved_on`.
3. 해당 세대 소유 파일만 바꾼다. 검사기 `--staged`가 B·E·F 위반 0인지 본다.
4. 개정 커밋(트레일러 포함) 안에서 레지스트리 `revision` 갱신과 `freeze_manifest.py --owner genN --write`(동결 세대).
   레지스트리는 거버넌스 묶음이지만 개정 커밋에는 `cross_gen_exceptions.json`의 예외 선언 없이도 함께 넣을 수 있게 하려면
   예외 항목을 하나 승인해 둔다(결정 필요 G-8). 아니면 개정 커밋 다음에 거버넌스 커밋을 따로 한다.
5. `VERSIONS.md`에 행 추가, 감사 PASS 뒤 태그.

## 6. 훅

| 훅 | 하는 일 |
| :--- | :--- |
| `scripts/governance/hooks/pre-commit` | `check_generations.py --staged`(규칙 A~F), `lint_notebooks.py --staged --fast`(N6 스위치, N7 잠금, N9 출력), `lint_names.py --staged` |
| `scripts/governance/hooks/commit-msg` | `check_commit_msg.py`(제목 형식, 금지 표현, 개정 트레일러) |

설치는 `python scripts/governance/install_hooks.py`(`core.hooksPath`를 `scripts/governance/hooks`로), 미리보기 `--dry-run`, 해제
`--uninstall`(이전 값이 있었다면 `--restore <값>`). 2026-11-19 현재 `core.hooksPath`는 설정되어 있지 않다(미리보기만 실행).
훅은 `MA_SLAM_PYTHON` 환경변수의 파이썬(없으면 `python`, `python3`)을 쓰며 검사기는 표준 라이브러리만 쓴다. 이 컴퓨터는 PATH의
`python`이 다른 가상환경일 수 있으므로 `MA_SLAM_PYTHON`에 env_2dsimul 파이썬 경로를 지정하기를 권한다.

전환기 예외: 거버넌스 부트스트랩 커밋을 위한 예외 `GOV-BOOT-001`을 `generations/cross_gen_exceptions.json`에 승인 전 상태(빈
`approved_by`)로 넣어 두었다. `--staged` 모드에서는 거버넌스 파일만 스테이징하면 예외 없이도 통과하므로, 이 예외는 작업 트리 모드
점검에서 거버넌스 묶음을 빼고 볼 때만 필요하다. 승인하지 않으면 경고(D2) 1건으로 남는다.
