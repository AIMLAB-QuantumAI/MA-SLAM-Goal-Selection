# TASK-175 TMC 확증 평가 사전등록서 작성

**PASS — 문서 작성만 수행했다.** 보류 분할 평가, 학습, 노트북 실행, 운영 코드 변경은 하지 않았다. 새 산출물은 사전등록서 [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261110_tmc_confirmatory_preregistration|20261110 TMC 확증 평가 사전등록서]]와 이 작업 기록 2개다.

실제 저장소는 `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`이다. Orca 작업트리에 이 프로젝트가 없어 조정자 승인에 따라 실제 저장소에서 작업했다. 기존 미커밋 변경은 전부 보존했고 `git add`, `commit`, `push`는 실행하지 않았다.

## 1. 요청과 범위

TMC 투고 수준의 확증 평가 사전등록서를 결과를 보기 전에 작성한다. 1차 가설과 1차 지표를 각 1개로 고정하고, 측정 조건, 통계 방법, 사전 고정 판정 문턱을 숫자로 적고, 규칙 B 충돌 지표의 취급과 한계 목록을 규정한다. 평가 실행은 범위 밖이다.

## 2. 읽은 자료

`docs/research/log/`의 TASK-162, 163, 164, 165, 166, 167, 168, 169, 173, 174 보고서와 `docs/research/proposal/20261102_confirmatory_protocol.md`, `20261102_limitations_known_failed.md`를 읽었다. 코드와 자료는 `sim2d/scale_suite.py`(`heldout_records`), `sim2d/external_maps.py`(`read_map_plan`, `EpisodeMapEnv.reset`), `sim2d/coordination.py`(`CoordinationConfig`, `_STAT_KEYS`), `scripts/task154_posttraining.py`, `scripts/run_multiseed_exploration.py`, `assets/map/scale_suite_v1_20261023/catalog.json`, 2026-11-09 공식 벤치마크 4건과 `local_frontier` 벤치마크의 `identity.json`, 네 producer의 `training_config.json`과 `job_state.json`을 확인했다.

## 3. 작성 중 확인한 사실

문서 본문의 설계 근거로 직접 확인한 사항이다.

- **보류 분할 평가기가 없다.** `scripts/task154_posttraining.py`는 `split != 'validation'`을 명시적으로 거부하고, `sim2d/external_maps.py:126-165`의 `read_map_plan`은 `train`과 `validation` 두 side만 만들며 다른 분할의 record가 들어오면 split leakage로 거부한다. 보류 평가는 `heldout_records()`로 선택한 record를 직접 받는 새 구현이 필요하다. 사전등록서는 이를 선행 조건으로 식별만 하고 구현하지 않았다.
- **지도 선택과 스폰 시드 규약.** `EpisodeMapEnv.reset`은 validation에서 지도 색인을 `seed % len(records)`로, 스폰 시드를 `default_rng(seed).integers(0, 2**31-1)`로 정한다. catalog record 순서가 office, factory, logistics여서 기존 공식 시드 20000, 20001, 20002가 각각 logistics, office, factory가 되는 것과 일치한다. 이 규약을 보류 분할에 그대로 적용해 선택 시드 30000~30029가 지도 3종에 각 10회 배정되도록 설계했다.
- **보류 지도 제원.** `test_id` 16대 프로필 3종의 자유 칸은 33934, 32633, 31023으로 validation 16대 프로필(31184~33814)과 거의 같아 결정 수 절대 비교가 가능하다. `test_family` 16대 프로필은 campus 지도 **1개뿐**이어서 지도 모집단 일반화를 검정할 수 없다. `test_industrial_sim` 3종은 16대 프로필이 없고 자유 칸이 15935, 92082, 48206이며 4연결 통신 성분이 1, 36, 73개다. 따라서 이 집합의 지표를 `D95`가 아니라 지평 종료 시 coverage로 사전 고정했다.
- **학습 시드 상태.** `scripts/run_multiseed_exploration.py`가 seed 13과 29를 `ensemble_ucb`와 `none` 두 설정에만 추가한다. 2026-11-10 14:19 기준 `ensemble_ucb` seed 13이 `20261110_141508_5d55ae8faea7`에서 RUNNING(update 8/100)이고 나머지 3건은 큐에 있다. 따라서 3시드가 확보되는 조건은 `ensemble_ucb`와 `none`뿐이고, `mean_only`와 `random_tilt`는 seed 7 하나뿐이다. 이에 따라 두 단일 시드 조건을 확증 분석에서 전면 제외했다.
- **producer 설정 동일성.** `20261105_020801_2626ae18e828`과 `20261109_174744_ca8dc52badef`의 `training_config.json`을 비교해 차이가 탐색 기구 관련 항목과 지도 manifest 경로뿐임을 확인했다. 환경 관련 설정은 같다.
- **1차 지표의 조작적 정의가 기존 기록과 일치한다.** 환경이 coverage 0.95 도달 시 `terminated`를 세우고 평가 루프가 그 결정에서 끝나므로 성공 에피소드의 95% 도달 결정 수는 기존 `steps` 값과 같다.

## 4. 사전등록서의 핵심 결정

- **1차 가설 1개**: 보류 `test_id` 16대 지도에서 `ensemble_ucb` + 규칙 A와 B가 `none` 기준선보다 95% 도달 결정 수를 25% 이상 줄인다.
- **1차 지표 1개**: `D95`(95% coverage 최초 도달 결정 수), 추정량은 짝 평균의 비 `R`.
- **후보 (b) 비학습 기준선 비열등을 2차로 내린 근거**: 결정 수에서는 validation 격차가 2.64배여서 통과시킬 마진이 무의미해지고, 성공률이나 최종 coverage에서는 거의 자동 통과한다. 그래서 성공률과 최종 coverage에 한정한 비열등 검정으로만 남기고 결정 수 동등성 주장을 사전에 금지했다.
- **사전 고정 문턱**: 성공은 `R` 95% 구간 상한 < 0.75, 짝 차이 점추정 >= 20결정, 학습 시드 부호 일관성 3/3, 비열등 관문 2개 통과를 모두 충족할 때다. 반증은 하한 > 0.75, 유해는 하한 > 1.00, 그 사이는 불확정이다. 관문은 성공률 짝 차이 하한 >= -0.05와 풀링 성공률 >= 0.90, 최종 coverage 짝 차이 하한 >= -0.010이다.
- **무익 판정은 validation 사전 보정 단계에서만** 내린다(`R_val` > 0.60 또는 부호 일관성 미달). 보류 분할 안에서는 중간 분석과 적응적 중단을 금지했다.
- **문턱의 유일한 사전 상향 규칙**: validation 사전 보정의 스폰 시드 변동 계수가 12.5%를 넘으면 보류 분할을 열기 전에만 문턱을 측정값의 2배로 상향한다. 하향은 금지다.
- **규칙 B 충돌 지표**: 규칙이 켜진 조건이 포함된 비교에서 `collisions`와 결정당 충돌을 1차도 2차도 아닌 것으로 규정했다. 대신 결정 수(1차), 보상(2차, 회계 한계 명시), 결정당 간섭 부하 `(collisions + waits + pushes + retreats + backoffs) / 결정 수`(2차, 상한 포괄값), `coord_stats` 발동 횟수(서술)를 쓴다.
- **통계**: 재표집 단위는 (지도, 스폰 시드) 짝이고 지도별 층화 부트스트랩 10000회, 고정 난수 시드 175, percentile 구간을 1차로 쓴다. 학습 시드는 짝 안에서 먼저 평균하고 별도로 부호 일관성 3/3을 요구한다. 2차 8개 검정은 Holm으로 family-wise 0.05를 통제한다. 구간이 고정 3지도와 고정 3학습 시드에 조건부라는 제한을 명시했다.
- **한계 19개**를 열거했다. tick과 초 변환 미정의, 손실률 0에서의 재전송, 단일 팀 규모 16대, 고장과 중계 미실험, 합성 지도와 비실측 RF를 포함한다.

## 5. 변경 범위

| 항목 | 상태 |
|---|---|
| `docs/research/proposal/20261110_tmc_confirmatory_preregistration.md` | 신규 |
| `docs/research/log/TASK-175_tmc-confirmatory-preregistration_20261110-142847+0900.md` | 신규(이 문서) |
| `docs/research/index/004_TASK_LOG.md` | 행 1개 append |
| 운영 코드, 노트북, `runs/`, `results/`, 지도, 체크포인트 | 변경 없음 |

평가 실행, 학습 시작과 중단, GPU 사용, `archive/scripts/sync_all.py` 실행, git staging과 commit과 push는 하지 않았다. 읽기 전용 조회에 사용한 Python은 `C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe`이며 catalog와 저장된 JSON만 읽었다. 환경 생성, reset, step, 모델 로딩은 하지 않았다.

## 6. 다음 단계

사전등록서 §8의 세 관문 순서대로 진행한다. 관문 1은 seed 13과 29 학습 4건의 완료, 관문 2는 보류 분할 평가기 구현과 수용 시험 5개 통과, 관문 3은 validation 사전 보정과 무익 판정이다. 세 관문을 통과하고 §8.4 동결 기록을 남긴 뒤에 보류 분할을 한 번만 연다.
