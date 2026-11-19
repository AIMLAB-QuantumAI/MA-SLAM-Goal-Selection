# 세대(Generation) 레지스트리 안내

작성 2026-11-19, 작업 GOV0(0단계). 기계용 원본은 `generations/registry.json`이고 이 문서는 사람이 읽는 설명이다.
두 문서가 다르면 레지스트리가 기준이며, 이 문서를 고친다.

## 1. 세대 정의

| 공식 명칭 | 비공식 | 코드 토큰 | 코드명 | 상태 | 현재 개정 | 노트북 | 핵심 계약 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Generation 1 | Gen 1 | `gen1` | 없음 | 동결(`frozen`) | Gen.1.0 | 01~05 | 즉시 공유 통신, 타일 합성 지도, Masked IPPO 원본 학습 흐름 |
| Generation 2 | Gen 2 | `gen2` | 없음 | 동결(`frozen`) | Gen.2.0 | 06~09 | transport 통신, 산업 지도(스위트 v1), 조율 규칙, IoTJ·TMC v0.2 실험 |
| Generation 3 | Gen 3 | `gen3` | 없음(옛 코드명 gen2) | 활성(`active`) | Gen.3.1 | 10~13 | 합성 링크와 패킷 전송, 새 환경 `Gen3Env`, ExperimentSpec, 스위트 v2 |

**노트북 위치.** `notebooks/`에는 역할 노트북 00~05만 있고, 표의 노트북 01~05(Generation 1), 06~09(Generation 2), 10~13(Generation 3)은 `notebooks/backup/`에 있다(Gen.1.3, Gen.2.2, Gen.3.5). 동결 세대의 원본은 내용이 바뀌지 않았고 동결 해시 목록의 경로만 새 위치다.

**옛 코드명 gen2(= Generation 3).** Gen.3.1(2026-11-19)에서 코드명을 `gen3`로 바꿨다. 패키지 `sim2d_gen3`, 디렉터리 `scripts/gen3`·`tests/gen3`,
클래스 `Gen3Env`, 결과 폴더 `outputs/gen3`(Gen.3.2에서 옛 결과도 이동), 환경변수 `MA_SLAM_GEN3_*`가 새 이름이다. 옛 이름 `sim2d_gen2`(호환 안내 패키지), `Gen2Env`와
`train_gen2`(별칭), `MA_SLAM_GEN2_*`(옛 환경변수 읽기)는 한 개정 동안 남긴다. 노트북 10~13 파일 이름의 `gen2`와 결과 파일에 기록된 형식
이름(`gen2_*_v1`, 행의 `gen2` 키, `gen2:` 정책 접두사)은 그대로다. 문장에서 `gen2`는 공식 번호의 Generation 2(노트북 06~09)만 뜻한다.

## 2. 소유자 종류

| 소유자 | 종류 | 보호 | 교차 변경 묶음(규칙 D) | 뜻 |
| :--- | :--- | :--- | :--- | :--- |
| `gen1`, `gen2` | 세대(동결) | 해시 목록 | 셈 | 바꾸려면 승인된 개정 선언 |
| `gen3` | 세대(활성) | 없음 | 셈 | 자유롭게 바꾸되 한 커밋에 한 세대 |
| `shared_sealed` | 봉인 공유 라이브러리 | 해시 목록 | 셈 | 여러 세대가 함께 읽는 원본 코드. 바꾸려면 승인된 개정 선언 |
| `shared_docs` | 공유 문서(대체 소유자) | 없음 | 세지 않음 | 세대를 특정하지 않은 문서·문헌·작업 로그·색인 |
| `assembly` | 역할 노트북 조립 | 없음 | 세지 않음 | 역할 노트북 00~05와 조립기(`scripts/assembly/`) |
| `governance` | 거버넌스 | 없음 | 셈 | 레지스트리, 검사기, 린터, 훅, 규칙 문서 |

소유 판정: 각 소유자의 glob(`include`, `notebooks`, `flat_scripts`, `tests`, `docs_sections`, `code`)에 걸리고 `exclude`에
걸리지 않으면 후보다. 일반 후보가 하나면 그 소유자, 없으면 대체 소유자(`shared_docs`), 일반 후보가 둘 이상이면 **모호**(A2 위반),
아무 데도 걸리지 않고 검사 범위 안이면 **미소유**(A1 위반)다. 검사 범위는 `scripts/`, `notebooks/`, `tests/`, `docs/`,
`sim2d/`, `sim2d_gen2/`, `sim2d_gen3/`, `generations/`, `controllers/`, `planners/`, `safety/`, 루트 `*.py`다.

## 3. 소유 분류 결과(2026-11-19, HEAD `177c614` + 작업 트리, 추적·미추적 비무시 파일)

| 소유자 | 파일 수 | 내역 |
| :--- | ---: | :--- |
| `gen1` | 69 | notebooks 48(노트북 5, `notebooks/backup/` 1, `notebooks/benchmark/` 42), scripts 11, tests 10 |
| `gen2` | 66 | notebooks 4, scripts 43, tests 19 |
| `gen3` | 171(Gen.3.0 시점. Gen.3.1에서 폴더 이름이 `sim2d_gen3/`, `scripts/gen3/`, `tests/gen3/`로 바뀌고 호환 안내 파일 1개와 시험 1개가 늘었다) | `sim2d_gen3/` 53, `scripts/gen3/` 10, `tests/gen3/` 47, notebooks 4, docs 57 |
| `shared_sealed` | 127 | `sim2d/` 36, 루트 7, `controllers/` 14, `planners/` 15, `safety/` 3, scripts 3, tests 49 |
| `shared_docs` | 847 | docs 845, `notebooks/README.md`, `scripts/README.md` |
| `governance` | 23 | 이 작업의 산출물 |
| 미소유 | 0 | |
| 모호 | 0 | |

동결 해시 목록(frozen manifest)은 커밋 `177c614`의 blob 내용으로 계산했다(`freeze_manifest.py`, 해시 방식 `lf-normalized-v1`):
`gen1` 69개, `gen2` 66개, `shared_sealed` 127개. 작업 트리의 미커밋 변경은 기준에 섞지 않았다.

## 4. 평평한 스크립트의 소유 근거

이동·개명하지 않고 레지스트리가 소유를 정한다. 근거는 (1) 그 스크립트를 부르는 노트북(코드 셀 정적 조사), (2) 처음 추가된 커밋
(`git log --diff-filter=A`), (3) 스크립트 사이 임포트다. 둘 이상의 세대가 부르는 것은 봉인 공유 라이브러리로 올렸다.

| 스크립트 | 소유 | 근거 |
| :--- | :--- | :--- |
| `nb_settings`, `nb_utils`, `viz_scene`, `bench_env_fps` | gen1 | 노트북 01·02·03이 부름, 2026-09-22 추가 |
| `archive_run`, `compare_episodes`, `run_campaign`, `run_queue`, `check_relay_assignment` | gen1 | 노트북 02가 부름 또는 2026-09-29~30 추가(01~05 시기) |
| `model_benchmark`, `legacy_control_baselines` | gen1 | 노트북 04가 부름(`legacy_control_baselines`는 2026-11-17 추가지만 04 전용) |
| `gpu_first_training`, `resilient_training_campaign`, `run_seed_expansion`, `detailed_training_monitor`, `convergence_diagnostics` | gen2 | 노트북 06이 부름 |
| `posttraining_scenes`, `task154_posttraining`, `training_progress_report`, `training_result_summary`, `mockup_playback` | gen2 | 노트북 07·08이 부름 |
| `train_external_maps`, `spatial_endpoint_diagnostic` | gen2 | 노트북 09가 부름 |
| `build_large_team_notebooks` | gen2 | 노트북 06·07(옛 이름)을 만든다 |
| `measure_link`, `radio_relay_contrast`, `training_campaign` | gen2 | 2026-11-05 transport 통신 커밋(`0c18bb5`)으로 추가 |
| `axis_e_*`, `comm_stress_*`, `task174~188_*`, `tmc_*`, `run_axis_e`, `watch_*`, `cpu_yield`, `producer_admissibility`, `extend_confirmatory_producers`, `redo_none_s13`, `resume_seed_expansion_none`, `run_exploration_comparison`, `run_multiseed_exploration` | gen2 | 2026-11-17 커밋(`f32e41d`), TMC v0.2(노트북 06~08 대상) 실험 |
| `cpu_gate` | shared_sealed | 노트북 06(gen2)과 11·12·13, `sim2d_gen3/nbtools/train.py`(gen3)가 부름 |
| `posttraining_frontier` | shared_sealed | gen2 스크립트와 gen3 R1 기준선(`registry.py`), manifest `SOURCE_FILES`에 봉인 소스로 들어 있음 |
| `mockup` | shared_sealed | 노트북 05(gen1)와 08(gen2)이 부름 |

시험 파일은 시험 대상 모듈의 소유를 따른다(평평한 스크립트의 시험은 그 스크립트의 세대, `sim2d/`·루트 원본·`controllers/`·
`planners/`·`safety/`의 시험은 봉인 공유). 세대 3 문서는 2026-11-18 이후 계획·감사·명세·노트(`docs/research/proposal/2026111[89]_*`,
`docs/research/audit/2026111[89]_*`, `docs/research/audit/specs/2026111[89]_*`)와 문제 정의·로드맵 문서 13개다. Generation 1·2의
문서는 세대별로 가르지 않고 `shared_docs`에 두었다(결정 필요 G-5).

## 5. 임포트 정책

| 소유자 | 허용 | 금지 |
| :--- | :--- | :--- |
| `gen1` | gen1, shared_sealed, 거버넌스 실행 보조(`lib_notebook_guard`, `lib_results`, `lib_legacy_cells`) | gen2, gen3 |
| `gen2` | gen2, shared_sealed, 거버넌스 실행 보조 | gen1, gen3 |
| `gen3` | gen3, shared_sealed, 거버넌스 실행 보조 | gen1, gen2 |
| `assembly`(조립기 `scripts/assembly/`) | 각 세대의 `cells_*.py`, shared_sealed | 세대의 그 밖의 모듈 |
| `assembly`(역할 노트북의 공통 절 셀) | shared_sealed, 거버넌스 실행 보조 | 세대의 모듈 전부 |
| `assembly`(역할 노트북의 `## Generation N (Gen.N.R)` 절 셀) | 그 절의 세대 N 규칙을 따른다(gen N, shared_sealed, 거버넌스 실행 보조) | 다른 세대 |

역할 노트북의 세대 절 셀은 그 세대의 코드를 부르는 것이 정의이므로, 검사기(Gen.3.3)는 `## Generation N (Gen.N.R)` 제목 아래 코드 셀을 세대 N 소유로 본다
(다음 `##` 제목에서 끝). 공통 절(`## 0.`, `## 1.` 등)의 셀은 조립 소유로 남아 `cells_*`를 포함한 세대 모듈을 임포트하지 못한다(조립기 `.py`만 `cells_*`를 임포트할 수 있다).
코드 울타리(```, ~~~) 안의 `## Generation N` 줄은 제목이 아니다(조립기와 같은 규칙). 레지스트리에 없는 세대 제목은 C4 경고로 보고하고 그 아래 셀을 공통 절로 검사한다.
한계: `%run`, `!python` 같은 매직 줄은 검사하지 않는다(`lg.notebook_code`가 주석 처리). 시험은 `tests/governance/test_assembled_notebook_sections.py`다.

모듈 이름 해석: 점 표기 전체 이름(`sim2d_gen3.learn.ppo`)과, `sys.path`에 `scripts/`를 넣고 맨 이름으로 부르는 관례(`import cpu_gate`,
`from scripts import cpu_gate`)를 모두 해석한다. 노트북은 코드 셀을 따로 파싱한다(`%`, `!` 매직 줄은 제외).
동적 임포트(`importlib.import_module`, `__import__`, `exec`, `spec_from_file_location` 등)는 인자가 문자열 상수이고 다른 세대
모듈로 풀리면 C1 위반, 풀 수 없으면 C3 경고다.

## 6. 세대 3이 봉인 공유에 기대는 지점

실제 저장소의 정적 임포트 조사에서 세대 사이 임포트 위반(C1)은 0건이다. Generation 3은 다음 봉인 공유만 쓴다.
`env.py`, `train.py`, `model.py`, `episode_runtime.py`, `run_naming.py`, `sim2d/{comm,coordination,faults,component_maps,external_maps,
industrial_maps,maps,research_environments}`, `scripts/cpu_gate.py`, `scripts/posttraining_frontier.py`.
따라서 봉인 공유를 바꾸면 Generation 1·2·3의 재현성이 함께 흔들리므로 규칙 F가 막는다.

## 7. 레지스트리 고치는 법

1. 소유 glob을 바꾸면 `python scripts/governance/check_generations.py --rules A`로 미소유·모호가 0인지 본다.
2. 동결 세대 개정이 끝나면 `freeze_manifest.py --owner genN --write`로 해시 목록을 다시 만든다(개정 커밋 안에서).
3. 레지스트리 변경은 거버넌스 묶음이므로 세대 파일과 같은 커밋에 넣지 않는다.
