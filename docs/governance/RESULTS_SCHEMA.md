# 결과 보관과 공통 요약 형식

작성 2026-11-19, 작업 GOV0. 코드: `scripts/governance/lib_results.py`(형식 검사, 인덱스 읽기), `scripts/governance/results_index.py`
(인덱스 생성·보기, 기본은 미리보기). 사용자 결정 2(b): 출력은 노트북에 넣지 않고 외부에 보관한 결과를 "저장된 결과 보기" 셀이 불러온다.

## 1. 폴더 구조

```
outputs/<세대>/                     세대 토큰 gen1, gen2, gen3
outputs/<세대>/index.json            세대별 실행 목록(results_index.py build --write가 만든다)
outputs/<세대>/<역할>/<run>/         역할 setup, train, visualize, aux, benchmark, mockup (aux의 폴더 이름은 auxiliary)
outputs/<세대>/<역할>/<run>/summary.json   공통 요약(이 문서 2절)
outputs/<세대>/<역할>/<run>/...      그 밖의 원시 파일(형식 자유, summary.json의 sources에서 가리킨다)
reports/<세대>/<YYYYMMDD>_<주제>.html   고정 시점의 노트북 HTML 스냅샷(사용자 결정 2(b))
```

역할 이름 `aux`는 폴더 이름으로 쓰지 않는다. Windows는 `aux`(CON, NUL 같은 장치 이름)라는 이름의 폴더를 만들 수 없고 `access_result`도 거부한다. 폴더는 `auxiliary`이고
`summary.json`의 `role` 값은 그대로 `aux`다(`lib_results.ROLE_DIR`, `role_dir_name`, Gen.2.1).

동결 세대의 노트북에 저장돼 있던 출력은 `outputs/<세대>/<역할 폴더>/legacy_<원본 파일 이름>/`에 `index.json`과 함께 꺼내 보관한다(원본에서 결정적으로 다시 만들 수 있는 파생 자료).

`outputs/`는 `.gitignore` 대상이다(결과는 git에 넣지 않는다). 대용량 결과는 연구실 규칙대로 `D:\AIMLAB\` 같은 상대 경로로
미러링하고, 코드는 경로를 하드코딩하지 않는다(레지스트리 `results_root` 또는 환경변수).

## 2. `summary.json` 공통 필드(`ma_slam_run_summary_v1`)

| 필드 | 형식 | 뜻 |
| :--- | :--- | :--- |
| `schema` | `"ma_slam_run_summary_v1"` | 형식 이름 |
| `generation` | `gen1`, `gen2`, `gen3` | 세대 토큰 |
| `revision` | `Gen.N.R` | 실행한 코드의 세대 개정(세대 번호가 `generation`과 같아야 한다) |
| `role` | 역할 6개 중 하나 | 폴더의 역할과 같아야 한다 |
| `run_name` | `run_naming.py` 규칙 이름 | 폴더 이름과 같아야 한다 |
| `created_at` | ISO 8601, 시간대 포함 | 예 `2026-11-19T09:33:10+09:00` |
| `metrics` | {공통 지표 이름: 수 또는 null} | 3절의 공통 이름만. 그 밖은 `x_` 접두사 |
| `conditions` | {`names`: [조건 이름], 그 밖의 키 자유} | 평가 조건(예 `nominal`, `legacy_rate100`), 기준선 이름은 `reference` |
| `scale` | {`n_robots`, `map_set`, `n_maps`, `n_seeds`, `horizon`} | 규모. 모르면 null |
| `sources` | [{`path`, `sha256`}] | 이 요약을 만든 원시 결과 파일과 해시 |
| `source_hash_scheme` | `"lf-normalized-v1"` | 해시 방식(텍스트는 CRLF를 LF로 바꾼 뒤 SHA-256) |
| `code` (선택) | {`commit`, `manifest_sha256`, `eval_condition_sha256`} | 코드 정체성(Generation 3은 run manifest 값을 옮긴다) |

## 3. 공통 지표 이름

| 이름 | 단위 | 좋은 방향 | 뜻 |
| :--- | :--- | :--- | :--- |
| `d95_mean` | 팀 결정 수 | 작을수록 | D95 평균, 검열 에피소드는 지평 값 |
| `d95_rmst` | 팀 결정 수 | 작을수록 | D95의 제한 평균 생존 시간(지평까지) |
| `d95_ratio_vs_ref` | 비 | 작을수록 | 지도별 D95 비(대상/기준선) 평균. 기준선은 `conditions.reference` |
| `success_rate` | 비율 | 클수록 | 지평 안에 목표 탐색률 도달 비율 |
| `censor_rate` | 비율 | 작을수록 | 검열 비율 |
| `coverage_final` | 비율 | 클수록 | 끝 시점 팀 합집합 탐색률 |
| `coverage_at_horizon` | 비율 | 클수록 | 공통 지평 시점 탐색률 |
| `t_union` | 팀 결정 수 | 작을수록 | 합집합 탐색률 목표 도달 결정 수(Generation 1·2 노트북 05·08의 측정) |
| `steps_mean` | 팀 결정 수 | 작을수록 | 에피소드 길이 평균 |
| `horizon` | 팀 결정 수 | 중립 | 공통 지평 |
| `collisions_mean`, `invalid_goals_mean` | 회 | 작을수록 | 에피소드당 평균 |
| `train_updates`, `team_decisions`, `episodes`, `seeds` | 회, 개 | 중립 | 학습·평가 규모 |

표준 이름은 `GLOSSARY.md`(초안)와 맞춘다. 용어가 확정되면 이 표도 함께 고친다.

## 4. 인덱스(`ma_slam_results_index_v1`)

`{"schema", "generation", "run_count", "runs": [{"run_name", "role", "revision", "created_at", "path", "conditions", "metrics",
"scale"}]}`. `results_index.py build --gen gen3`는 미리보기, `--write`일 때만 쓴다. 형식이 틀린 요약은 인덱스에 넣지 않고 보고한다
(종료 코드 1). "저장된 결과 보기" 셀은 `lib_results.load_index`와 `index_rows`를 쓴다(`NOTEBOOK_STANDARD.md` 8절).

## 5. 전환기 충돌: `outputs/gen2/`(Gen.3.2에서 해소)

Generation 3(코드명 gen2)은 지금 `outputs/gen2/`에 결과를 쓴다(`sim2d_gen2/nbtools/common.py` 305행, 기본 결과 루트). 새 구조에서
`outputs/gen2/`는 Generation 2의 자리다. 그래서 레지스트리는 Generation 3의 `results_legacy_locations`에 `outputs/gen2`를 적고,
`results_index.py`는 다른 세대의 옛 결과 위치와 같은 폴더에 인덱스를 쓰지 않는다(Generation 2 인덱스를 `outputs/gen2/index.json`에
쓰려 하면 거부). 해소: Gen.3.1 이름 변경(2026-11-19)에서 Generation 3의 기본 결과 루트를 `outputs/gen3/`로 바꿨다(`sim2d_gen3/nbtools/common.py`,
환경변수 `MA_SLAM_GEN3_OUT`). 기존 `outputs/gen2/real_scale_20261119/`는 Generation 3 결과이므로 Gen.3.2(2026-11-19, 연구 책임자 지시 "outputs은 각 세대별로 분리")에서
`outputs/gen3/real_scale_20261119/`로 옮겼다(334개 파일, 30,774,179바이트, 이동 전후 목록 해시 일치, 기록 `outputs/gen3/move_record_20261119.json`). 파일 안에 적힌 옛 절대 경로는
고쳐 쓰지 않았다(계획·결과 파일의 해시가 달라지기 때문). 레지스트리의 Generation 3 `results_legacy_locations`는 없앴고 `outputs/gen2/`는 Generation 2의 자리다.

## 6. 구세대 결과의 처리(아직 이동하지 않음, 조립 개정에서 이동 기록과 함께)

Generation 1·2 결과(`outputs/<run>` 46개 270 MB, `results/`, `runs/`, `logs/`)는 지금 옮기지 않는다. 어느 세대의 것인지 날짜만으로 가를 수 없고(예: 2026-11-17의 `CTRL1`
계열은 Generation 1 노트북 04의 것) 동결 원본 노트북이 옛 경로를 읽기 때문이다. 세대 판별 근거와 이동 기록, 필요하면 옛 경로 연결을 갖춰 조립 개정(Gen.1.x, Gen.2.x)에서
`outputs/gen1/`, `outputs/gen2/`로 옮긴다. 그 전에는 세대별 **읽기 전용 어댑터**가 기존 위치의 파일을 읽어 2절의
공통 요약으로 바꾼 뒤 `outputs/<세대>/<역할>/<run>/summary.json`만 새로 쓴다(원시 파일은 `sources`로 가리킨다). 어댑터 구현은 이
작업 범위 밖이다. 구현할 때는 해당 세대의 코드가 아니라 거버넌스 도구(`scripts/governance/`)로 두어 동결 세대를 건드리지 않는다
(결정 필요 G-7: 어댑터의 위치).

## 7. 노트북의 결과 접근 규칙(2026-11-19 연구 책임자 지시)

1. 결과는 세대별 폴더에 둔다: `outputs/gen1/`, `outputs/gen2/`, `outputs/gen3/`. 한 세대의 실행이 다른 세대 폴더에 쓰지 않는다.
2. 노트북은 프로젝트 루트(실행 환경 셀이 찾는 `ROOT`)에서 **상대 경로**로 접근한다: `outputs/gen<N>/<역할>/<run>/`. 절대 경로를 적지 않고 환경변수
(`MA_SLAM_GEN3_OUT` 등)는 폴더를 다른 곳으로 돌릴 때만 쓴다.
3. 접근 순서는 **있으면 읽고, 없으면 생성, 저장, 읽기**다. 결과가 이미 있으면 계산하지 않고 그것을 보인다(저장된 결과 보기). 없으면 실행 스위치가 켜져 있을 때만
생성해 폴더에 저장하고 저장된 파일을 다시 읽어 보인다. 스위치가 꺼져 있으면 무엇을 켜면 되는지 안내만 한다. 동결 세대(Generation 1·2)의 생성은
`LEGACY_LOCK`과 확인 문구가 있어야 한다(`NOTEBOOK_STANDARD.md` 6절).
4. 보여주는 값은 항상 저장된 파일에서 읽는다(방금 생성한 값도 저장 뒤 파일에서 읽는다). 그래서 다음 실행과 다른 노트북이 같은 값을 본다.
5. 이 순서를 한 줄로 부르는 공통 도우미(`lib_results`)는 역할 노트북 조립 개정(Gen.3.3)에서 거버넌스 라이브러리에 둔다.

## 부록 A. 세대별 기존 결과 파일 형식(2026-11-19 조사, 읽기 전용)

| 세대 | 위치 | 파일 | 형식과 주요 키 | 공통 요약으로의 대응 |
| :--- | :--- | :--- | :--- | :--- |
| Generation 1 | `outputs/<run>/training/` | `summary.json`, `summary.txt`, `eval_*.png` | 실행 이름을 키로 하는 사전: `num_train_rows`, `last_train_update`, `last_train_coverage`, `best_eval_coverage`, `last10_collisions_mean`, `source_files`(절대 경로) | `train_updates`, `coverage_final`, `collisions_mean`, role=train |
| Generation 1 | `outputs/<run>/benchmark/` | `episodes.jsonl`, `eval20_last.jsonl`, `model_info.json`, `card.md`, 그림 | 에피소드 행: `coverage`, `steps`, `success`, `collisions`, `condition`, `seed`, `map`, `faults`, `travel_cells` | `success_rate`, `steps_mean`, `coverage_final`, role=benchmark |
| Generation 1 | `outputs/<run>/episode_last/`, `agents_last/` | 그림, `known_map_final.npy`, `agent_comparison.csv/md` | 재생·로봇별 비교 | role=visualize, 지표 없음 |
| Generation 1 | `runs/<조건>_seed<k>_<시각>/` | `metrics.csv` | 갱신별 학습 기록 | `train_updates`, `sources` |
| Generation 1 | `logs/<run>/`, `model/<run>/`, `checkpoints/` | `train.log`, 체크포인트 | 학습 로그, 가중치 | `sources`만 |
| Generation 1 | `results/campaign/`, `results/campaign_stage2_pilot/` | `<조건>_seed<k>.log`, `campaign_manifest.jsonl` | 캠페인 실행 목록 | 실행 목록(인덱스 후보) |
| Generation 1 | `results/compare_episodes/bench_*` | 비교 에피소드 폴더 | 노트북 02 비교 | role=visualize |
| Generation 1 | `notebooks/benchmark/` | `leaderboard_*.csv`, `model_catalogue.csv`, `model_weights.csv`, `suites/*.json`, 그림 | 노트북 04 벤치마크 집계(git 추적) | role=benchmark, 집계 행 |
| Generation 1 | `outputs/benchmark/`, `outputs/analyze_visualize/`, `outputs/mockups/` | 그림, `control_comparison/` | 노트북 04·02·05 그림 | role=visualize·mockup |
| Generation 1 | `analysis_outputs/` | `summary.json`, `summary.txt`, 그림 | `analyze_logs.py` 출력 | role=visualize |
| Generation 2 | `results/active_exploration/posttraining/<시각>_<해시>/` | `identity.json`, `results.jsonl`, `map_episodes.jsonl`, `playback.json`, `runtime_device.json`, `checkpoint.pth`, `*_occupancy.npy`, 그림 | 에피소드 행: `coverage`, `steps`, `reward`, `collisions`, `invalid_goals`, `terminated`, `truncated`, `seed`, `source_map`, `information` | `coverage_final`, `steps_mean`, `success_rate`(terminated 기준인지 확인하지 못함) |
| Generation 2 | `results/active_exploration/posttraining/TASK1xx_*/`, `AXIS_E_*` | `analysis.json`, `campaign_state.json`, `trainseed_<k>/{B0,P,R1}/{identity.json, results.jsonl, map_episodes.jsonl}`, `pair_identity_probes.json` | 관문 분석: `mean_B0`, `mean_P`, `mean_R1`, `R_val`, `delta_bar`, `seeds` | `d95_ratio_vs_ref` 등(정의 대조 필요) |
| Generation 2 | `results/active_exploration/progress_reports/` | `TASK159_<시각>.json` | 학습 진행 보고 | role=train |
| Generation 2 | `results/active_exploration/notebook08_scenes/` | 장면별 폴더 | 노트북 08 목업 | role=mockup |
| Generation 2 | `results/coordination/`, `results/network_emulation/` | 날짜 폴더 | 조율·네트워크 에뮬레이션 측정 | role=aux |
| Generation 3 | `outputs/gen3/<묶음>/learn_*/logs/<run>/` | `run_manifest.json`, `metrics.jsonl`, `status.json`, `capacity.json`, `train.log`, `select/` | manifest(`manifest_sha256`, `hashed{format,suite,link,source}`, `record{source_files,...}`), 학습 지표 행 | `code.manifest_sha256`, role=train |
| Generation 3 | `outputs/gen3/<묶음>/benchmark_*/results/units/*.jsonl`, `plans/`, `cache/` | 단위 결과 JSONL | 에피소드 행: `d95`, `censored`, `horizon`, `coverage`, `coverage_trace`, `condition`, `method_name`, `map_id`, `seed`, `num_agents`, `eval_condition_sha256`, `run_manifest_sha256`, `information_structure` | `d95_mean`, `d95_rmst`, `censor_rate`, `success_rate`, `code.eval_condition_sha256` |
| Generation 3 | `outputs/gen3/<묶음>/design_*/` | `matrix.json`, `arms/*.json`, `fairness_report.json`, `PREREG_DRAFT.md`, `previews/` | 실험 설계 | role=setup |
| Generation 3 | `outputs/gen3/<묶음>/g0_analysis/`, `nb_exec/`, `bench_*.json` | 분석 JSON, 실행 노트북 사본과 `*.summary.json` | 탐색 분석, 노트북 검증 기록 | role=aux |

조사 한계: 각 위치에서 표본 1~3개만 열어 키를 확인했다. 모든 실행이 같은 키를 갖는지는 확인하지 못함.
