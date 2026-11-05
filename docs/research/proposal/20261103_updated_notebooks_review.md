---
tags: [MA-SLAM, IoTJ, notebook, independent-review]
date: 2026-11-03
---

# IoT-J 노트북 개정 독립 검토

## 판정

**PASS — 계획·준비·제한 실행 안내의 안전성 및 출처 계약. 과학적 준비 완료 판정은 아니다.** 지정한 `nb-cli`로 현재 노트북을 읽고, 계획·헬퍼·가이드·실행 증거를 검토했다. 실제 지도 준비, smoke, 학습, 새 진단 실행, 평가, OOD 접근은 이 검토에서 수행하지 않았다.

## 실행 진입점과 셀 위치

`notebooks/06_train_external_maps.ipynb`가 현재 준비·검증 진입점이다. 표의 위치는 Markdown 포함 1-based UI 번호이며 `nb read` 0-based index에 1을 더했다.

| UI 셀 | 안정 ID | 역할 및 기본 효과 |
|---:|---|---|
| 3 | `iotj-setup` | 프로젝트·커널 패키지 확인, 설치·CUDA 할당 없음 |
| 5 | `iotj-settings` | 16대 `density_matched` 기본값과 `Q_PREPARE`, `Q_VALIDATE_PREPARED`, `Q_LAUNCH_SMOKE`, `Q_WATCH`를 모두 False로 설정 |
| 7 | `iotj-plan` | catalog와 train/validation 선택을 preflight와 대조; 환경 reset/step 없음 |
| 9 | `iotj-prepare` | 준비·CLI 검증 스위치가 False면 새 폴더나 child process를 만들지 않음 |
| 11 | `iotj-launch` | 학습·watch 스위치가 False면 시작하지 않음; 시작 뒤에는 run/log/PID handle을 기록하며 재연결은 기존 log만 읽음 |

지금 안전한 기본 경로는 UI 3 → 5 → 7이다. coordinator의 `verification.json`은 UI 3–11 실행과 UI 3–7 실행이 각각 `env_2dsimul`에서 종료 코드 0이었고, `training_executed`, `environment_reset_or_step`, `protected_map_arrays_accessed`가 모두 false라고 기록한다. 이 실행은 기본 노트북 경로만 확인하며 실제 run preparation이나 학습을 확인하지 않는다. 4대 smoke는 새 4대 준비본에 명시적으로 실행 스위치를 켜야 하며 helper가 정확한 CPU 2-update 설정과 4대 team size만 허용한다. 16대는 현재 준비·검증 경로다. 64대는 연구 주 규모로 남아 있지만 이 helper가 제공하지 않는다. 128대는 탐색 규모다.

`notebooks/07_component_task_environments.ipynb`의 UI 3 `iotj07-setup` → UI 5 `iotj07-evidence`는 보관된 TASK-127 결과만 읽는다. UI 7 `iotj07-run`은 `RUN_MOVING_DIAGNOSTIC=False`가 기본이며, 사용자가 별도로 켤 때만 3대·최대 8 decision 진단을 만든다. 01번은 기존 공유 checkpoint를 쓰는 경로가 남아 있어 현재 연구 진입점으로 안내하지 않는다.

## 검토한 계약과 한계

- 계획은 16대와 64대를 모두 주 규모, `density_matched`를 주 트랙으로 둔다. 4대는 배선·비용 점검, 128대는 탐색이다. 검증된 network profile, training-time/phase mapping, 관측 누출이 없는 기준선, 이동 endpoint를 통합한 confirmatory runner와 잠금은 여전히 미구현 또는 미검증이라고 명시한다. 실제 산업 지도의 준비·학습 실행도 확인하지 않았다고 남긴다.
- `sim2d/iotj_workflow.py`는 import 시 시뮬레이션하지 않는다. `make_plan`은 같은 team/track/명시적 train·validation ID로 `train_split_plan` 기준 서명을 만들고, `preflight`가 일반 preflight 결과와 비교하며, `prepare`가 실제 `map_manifest.json`과 다시 비교한다. sidecar에는 team, track, profile, catalog/bundle/split identity가 들어가고 run identity에 sidecar hash를 둔다. `verify`는 sidecar, helper, 저장된 config/manifest, catalog provenance와 source snapshot을 다시 확인한다.
- `sim2d/external_training.py`의 재귀 `sim2d/**/*.py` source capture에 새 helper가 포함된다. `validate_prepared_run`은 기록된 source hash, map/config hash, 패키지 버전과 선택된 map/split을 확인한다. `launch`는 분리 CLI의 기존 exclusive `TRAINING_STARTED.lock` 경로를 거쳐 격리 run 안에서 시작한다. 보호된 map 배열이나 test/OOD map 파일을 기본 preflight에서 읽지 않는 경로다.
- 실행 스위치는 새 퀵스타트와 구형 참고 영역 모두 기본 OFF다. 기존 reset 셀은 `RUN_SNAPSHOT`, 평가 셀은 `RUN_EVALUATION`, OOD 카탈로그 미리보기는 `SHOW_HELDOUT_PREVIEW` 뒤에 있다. 전체 학습 진입점은 구형 셀에서 차단된다. 구형 참고 영역까지 Run All 대상으로 삼지 말라고 가이드가 분명히 알린다.
- 제한 smoke의 rate는 simulator tick 기준이다. 계획과 노트북은 tick 또는 bit/tick을 초 단위, 실제 Wi-Fi 측정, 전파 환경 성능으로 취급하지 않는다. 보관된 TASK-127 결과는 양 arm 각각 4회 실제 decision, 이동 발생, final coverage 0.18932038834951456, 95% 미도달을 보인다. 이 결과는 중계 효과를 입증하거나 반증하지 않는다.
- 퀵스타트는 준비와 선택적 4대 CPU smoke를 분리한다. 재시작 후에는 저장 run path를 지정하고 저장 handle에서 기존 PID/log를 복원한다. 이 경로는 log tail을 읽으며 process 생존을 보장하거나 새로 시작하지 않는다고 안내한다.

## 보존 및 검증 근거

`nb read --no-output` 결과를 cell sentinel과 stable ID 기준으로 독립 비교했다. 06번은 기존 89개에서 100개가 됐으며 11개 cell이 추가되고 6개 stable ID의 본문이 바뀌었고 삭제된 cell은 없다. 변경 ID는 `large-06-000`, `large-06-009`, `large-06-010`, `large-06-024`, `large-06-059`, `large-06-066`이다. 07번은 기존 103개에서 110개가 됐으며 7개 cell이 추가되고 9개 stable ID의 본문이 바뀌었고 삭제된 cell은 없다. 01번은 39개 cell을 유지했으며 `071a5a58` 도입부만 바뀌었다. 기존 원본 `.ipynb`와 trusted Markdown export는 `docs/research/logs/raw/TASK-139_notebook-research-update/`에 보존되어 있다.

TASK-140 `verification.json`은 변경하지 않은 기존 cell의 metadata/output 보존 및 Python code AST 검사 PASS를 기록한다. `nb --json`이 전체 notebook metadata를 노출하지 않아 전체 notebook metadata 동일성은 미확인으로 남겼다. 이 reviewer는 notebook cell을 실행하거나 테스트를 실행하지 않았다. coordinator 기록의 safe-cell export/실행은 06 UI 3–11, 07 UI 3–8, `env_2dsimul`에 한정된다. helper fixture 테스트 9개 PASS 역시 coordinator가 보관한 결과이며, 실제 지도 실험이 아니다.

## 도구 경계 기록

초기 코드 위치 확인 중 한 차례 `rg -n` 명령에 `.ipynb` 파일을 포함했다. 이는 지정된 `nb` 전용 notebook 열람 규칙에 어긋나므로 그 검색 결과는 판정 근거에서 제외했다. 셀 내용·위치·실행 guard와 보존 비교는 trusted `nb read`/`nb search` AI Markdown export 및 coordinator의 TASK-140 verification 기록으로 확인했다. 원본 notebook JSON을 직접 파싱하거나 수정하지 않았다.

## 고정 해시

아래 값은 2026-11-03 UTC 06:21경 검토한 작업 트리의 SHA-256이다.

| 파일 | SHA-256 |
|---|---|
| `sim2d/iotj_workflow.py` | `A728CB2ED9525E5EB6F8F09734AC2FE661FDFCB6257D35C6145D21977CBD5C7D` |
| `notebooks/06_train_external_maps.ipynb` | `7171365503376C66899961F00807E0055640323DBB34D64944B46DA4516525C0` |
| `notebooks/07_component_task_environments.ipynb` | `B69C39C05D81089346D4E0FE14D9AFA6BC527C8108DE63240DA3290E5485B9CB` |
| `notebooks/01_train_2d_ippo.ipynb` | `7A8A654A7D6A7C18D47A622E67D3B38516B9119A1AF32D8A001E3584CCE481D4` |
| `docs/plans/2026-11-03-iotj-next-research-plan.md` | `0EA1C9EAE35A2038C82A244C127F883503B336099F5EC745028F4F8BB66E12E9` |
| `docs/research/proposal/20261103_notebook_run_guide.md` | `CCA05C4235266541B3EC34894ABF5BDC9B19007A4D5E7F4AA33D70AE774C19BC` |
| `notebooks/README.md` | `FEB55E50ACC68766D921DB9CB192A69DD5C5F1E43E66191EA7132AF718283158` |
| trusted `nb.exe` 0.0.10 | `F64AE44FB391F263F7CE6C6C2B5103615FFDFE9E85621B3CA469DD10DE38F8DE` |

다음 과학 단계에는 실제 train/validation map bundle에서 준비·검증을 별도 실행하고, 프로필과 비학습 기준선을 검증·잠그고, paired endpoint runner 및 실용 문턱·표본 예산·중단 규칙을 승인하는 일이 남아 있다. 그 뒤에야 반복 학습, confirmatory 평가, held-out/OOD 검증을 수행할 수 있다. 현재 PASS는 안내·기본 보호·fixture 경로에 대한 판정이며 forwarding 효과, 네트워크 타당성, field KPI 또는 과학적 재현성을 뜻하지 않는다.
