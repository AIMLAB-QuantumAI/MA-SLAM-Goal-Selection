# 명명 규칙(세대·스크립트·노트북)

작성 2026-11-19, 작업 GOV0. 기계용 규칙은 `generations/naming.json`, 린터는 `scripts/governance/lint_names.py`.
문서 파일 이름 규칙은 기존 `docs/NAMING_CONVENTION.md`를 그대로 따른다(이 문서는 세대 표기와 코드·노트북 이름만 다룬다).
`docs/governance/`는 새 주제 폴더이므로 `docs/NAMING_CONVENTION.md`의 주제 폴더 표에 행을 추가해야 한다(기존 파일 수정이라
이 작업에서는 하지 않았다. 의장 처리 항목).

## 1. 세대 표기

| 쓰임 | 표기 | 예 |
| :--- | :--- | :--- |
| 공식 문장(논문, 보고서, 노트북 절 제목) | `Generation N` | Generation 3 |
| 구어, 표 머리, 짧은 메모 | `Gen N`(띄어 씀) | Gen 3 |
| 세대 개정 | `Gen.N.R`, 정규식 `^Gen\.[1-9][0-9]*\.(0|[1-9][0-9]*)$` | Gen.1.0, Gen.3.2 |
| 코드·경로 토큰 | 소문자 ASCII `gen1`, `gen2`, `gen3` | `scripts/gen3/`, `outputs/gen3/` |
| git 태그 | `Gen.N.R` | `Gen.3.1` |
| 커밋 범위 | `gen1`, `gen2`, `gen3`, `governance` | `feat(gen3): ...` |

**금지 표기:** `g1/g2/g3`(T1), `구세대/신세대`(T2, 레지스트리 별칭표와 거버넌스 문서만 예외), 문장 속 모호한 `gen2` 단독(T3,
코드명으로 쓸 때는 "코드명 gen2(= Generation 3)"), R이 빠진 개정 `Gen.3`(T4 오류), 붙여 쓴 `Gen3`(T4 경고, 클래스 이름 `Gen3Env`는 제외).
한 줄만 예외로 둘 때는 그 줄에 `<!-- lint-names: allow -->`를 붙인다.

## 2. scripts 코드 이름 규칙(새 파일과 이름을 바꾸는 파일에만)

- 디렉터리: `scripts/gen<N>/`(세대가 디렉터리로 드러난다). 거버넌스는 `scripts/governance/`, 역할 노트북 조립기는 `scripts/assembly/`.
- 파일: `<역할>_<주제>.py`, 역할은 다음 여섯 개다.

| 역할 | 노트북 번호 | 예 |
| :--- | :--- | :--- |
| `setup` | 00 | `setup_paths.py` |
| `train` | 01 | `train_ppo_runner.py` |
| `visualize` | 02 | `visualize_episode_grid.py` |
| `aux` | 03 | `aux_isaac_launch.py` |
| `benchmark` | 04 | `benchmark_eval_suite.py` |
| `mockup` | 05 | `mockup_scene_replay.py` |

- 노트북 조립용: `cells_<역할>.py`(그 세대 절의 셀 목록을 내는 모듈), `build_<역할>.py`(그 세대 절만 미리보기로 조립). 공용: `lib_<주제>.py`.
- 소문자 스네이크만. 파일 이름 끝에 세대·버전 숫자를 붙이지 않는다(`_v2`, `_gen3`, `_3` 금지, P5). 세대는 디렉터리가 나타낸다.
- `scripts/` 바로 아래에 새 `.py`를 만들지 않는다(P2). 기존 평평한 스크립트는 이동·개명하지 않고 레지스트리가 소유를 지정한다.
- 시험: `tests/gen<N>/test_<주제>.py`(P6). 거버넌스 시험은 `tests/governance/`.

## 3. 노트북 이름

- 파일: `NN_<역할>.ipynb` = `00_setup`, `01_train`, `02_visualize`, `03_aux`, `04_benchmark`, `05_mockup`(P3, 번호와 역할 일치).
- 노트북 안의 세대 절 제목: `## Generation N (Gen.N.R): <제목>`. 공통 절은 `## <번호>. <제목>`.
- 노트북 폴더 `notebooks/`에는 역할 노트북 `00_setup` ~ `05_mockup` 여섯 개만 둔다. 옛 노트북 01~13의 기존 이름은 `notebooks/backup/`에 그대로 보관하는 전환 예외다(Gen.1.3, Gen.2.2, Gen.3.5).

## 4. 기존 이름과 새 이름의 충돌(전환 예외, 위반으로 세지 않음)

| 기존 이름 | 실제 세대 | 새 규칙의 이름(계획) | 처리 시점 |
| :--- | :--- | :--- | :--- |
| `sim2d_gen2/`(패키지) | Generation 3 | `sim2d_gen3/`(옛 이름은 재노출 안내 모듈) | Gen.3.1 완료 |
| `scripts/gen2/` | Generation 3 | `scripts/gen3/` | Gen.3.1 완료 |
| `tests/gen2/` | Generation 3 | `tests/gen3/` | Gen.3.1 완료 |
| `Gen2Env`(클래스) | Generation 3 | `Gen3Env`(옛 이름은 별칭) | Gen.3.1 완료 |
| `outputs/gen2/`(결과 폴더) | Generation 3 | `outputs/gen3/`(Gen.3.1에서 기본 결과 루트 변경, Gen.3.2에서 옛 결과 `real_scale_20261119`도 이동) | Gen.3.2 완료 |
| `MA_SLAM_GEN2_*`(환경변수) | Generation 3 | `MA_SLAM_GEN3_*`(옛 이름도 읽음) | Gen.3.1 완료 |
| `scripts/gen2/build_notebook_10.py` 등 | Generation 3 | `scripts/gen3/build_<역할>.py` | Gen.3.1 또는 역할 노트북 조립 때 |
| 노트북 `10_gen2_*`~`13_gen2_*` | Generation 3 | 역할 노트북 00~05의 Generation 3 절 | 역할 노트북 조립 때 |
| 노트북 `01_*`~`09_*` | Generation 1·2 | 역할 노트북 00~05의 Generation 1·2 절(원본 동결 보존) | 역할 노트북 조립 때 |
| 평평한 `scripts/*.py`(57개) | Generation 1·2·공유 | 이동하지 않음 | 없음 |
| 결과 파일에 기록된 이름: `gen2_*_v1` 형식 이름, 행의 `gen2` 키와 `gen2_episode` 키, `gen2:` 정책 접두사, `gen2_checkpoint` 종류, 노트북 메타데이터 `gen2_notebook` | Generation 3 | 바꾸지 않는다(기록된 형식 이름, 옛 결과를 읽어야 한다) | 없음 |

## 5. 린터 사용

문장 규칙(T1~T4)은 셀 메타데이터 태그 `legacy_original_text`와 `legacy_sha:<셀 소스 sha256의 앞 16자리>`가 모두 있고 해시가 현재 셀 소스와 같은 노트북 마크다운 셀(동결 원본에서 옮긴 원문 보존 셀)에는 적용하지 않는다.
손으로 고친 셀과 태그만 붙인 셀은 제외되지 않는다. `generations/naming.json`의 `text_rule_exempt`의 노트북 항목은 옛 원본 노트북 9개의 정확한 파일 이름뿐이고(문서 파일 경로 항목은 따로 있다) 역할 노트북(`00_setup` ~ `05_mockup`)은 면제하지 않는다.
역할 노트북의 나머지 마크다운(우리가 쓴 안내 문구)은 규칙을 그대로 받는다.

```
python scripts/governance/lint_names.py              # 작업 트리의 바뀐 파일
python scripts/governance/lint_names.py --staged     # 스테이징된 파일(pre-commit 훅)
python scripts/governance/lint_names.py --all --json # 전체 보고(전환 예외 제외)
```
