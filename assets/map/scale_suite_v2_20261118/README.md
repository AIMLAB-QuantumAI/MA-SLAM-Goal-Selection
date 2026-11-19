# 시험 지도 스위트 v2 (scale_suite_v2_20261118)

16대 프로필(160 x 240칸, 0.4 m/칸) 지도 모음이다. 학습 지도 확대, 검증, 분포 내 시험, 새 가족 시험, 외부 시험으로 이루어진다. **이 묶음의 어떤 지도에서도 에피소드를 돌리지 않았고 학습하지 않았다.** 생성과 통계 계산만 했다. 보류 시험 집합(`test_id`, `test_family`, `test_external`)은 사전등록과 동결 기록이 끝나기 전에는 평가에 쓰지 않는다.

## 구성

| 집합 | 내용 | 수 | 카탈로그 `split` | 카탈로그 파일 |
|---|---|---|---|---|
| train_v2 | BSP office, factory, logistics 새 시드 | 300 | train | catalog.json |
| val_v2 | 같은 생성기 새 시드 | 30 | validation | catalog.json |
| test_id | 같은 생성기 새 시드 | 100 | test_id | catalog.json |
| test_family | 새 가족 corridor_office, rack_warehouse | 60 | test_family | catalog.json |
| test_external | 변환한 외부 지도 | 32 | test_external | catalog_external.json |

- `suite_set` 필드가 v2 집합 이름(train_v2, val_v2, ...)이다. `split` 필드는 기존 로더가 아는 이름을 따랐다.
- 시드는 집합과 가족마다 분리된 구간(`train_v2` 100000대, `val_v2` 200000대, `test_id` 300000대, `test_family` 400000대)에서 연속으로 뽑았고, v1 스위트(학습 9, 검증 3, test_id 3, test_family 1, Arena 3)의 시드와 겹치지 않는다(생성 때 검사하며 겹치면 중단한다). 모든 지도의 건물 그룹은 `가족:building시드`이며 한 그룹은 한 집합에만 있다.

## 출처와 생성 방법

- train_v2, val_v2, test_id: `sim2d/industrial_maps.py`의 BSP 생성기(`generate_industrial_map(family, 16, seed)`)를 그대로 쓴다. 전역 확률적 이분 분할, 방마다 문 최대 2개, 가족별 장애물이다. 이 생성기는 수정하지 않았다.
- test_family: 새 생성기 `sim2d_gen2/map_families.py`.
  - `corridor_office`: 중앙 복도(폭 2~3칸)와 위아래 보조 복도, 복도에 문(폭 2~3칸)이 열리는 방 4줄, 교차 복도 1~2개(폭 2~3칸), 방 안 가구 블록. 방 폭, 줄 깊이, 문 위치가 시드마다 달라진다.
  - `rack_warehouse`: 평행 랙 줄(깊이 2~3칸)과 통로(폭 2~4칸), 정렬된 교차 통로(폭 2~4칸), 오른쪽 열린 작업 구역과 상자 블록. 랙 줄 수와 칸 길이, 작업 구역 폭이 시드마다 달라진다.
  - 두 가족 모두 160 x 240칸, 벽 두께 1칸, 값 `-1`(벽)과 `0`(자유), 단일 4방향 연결 성분이다. 연결성은 생성 뒤 벽 보수 없이 검사하며 실패하면 그 시드를 버린다.
- 자유 비율이 0.75~0.90 밖이거나 연결이 깨진 시드는 버리고 다음 시드를 쓴다. 버린 시드는 `suite_stats.json`의 `skipped_seeds`에 있다(이번 생성에서 버린 시드 0개).
- 재생성: `python scripts/gen2/make_map_suite.py --output <새 폴더>`. NPZ는 zip 시각을 고정해 저장하므로 같은 시드에서 바이트까지 같다. 기존 폴더는 덮어쓰지 않는다.
- 생성 당시 소스는 `generator_source_*.py.txt`이며 카탈로그의 `generator_sha256`에 해시가 있다.

## 통계

자유 비율, 방·문·통로 수, 최소 통로 폭, 평균 최단 경로 길이를 집합별로 적는다. 값은 `suite_stats.json`의 지도별 수치에서 계산했다.

- 방 수와 문 수: BSP 가족과 corridor_office는 생성기 기록 값이다. rack_warehouse는 방이 없어 `-`로 둔다. 외부 지도는 기록이 없어 `-`이다.
- 통로 수: corridor_office는 복도 3개(중앙 1, 보조 2)에 교차 복도 수를 더한 값, rack_warehouse는 (랙 줄 수 + 1)개의 가로 통로에 교차 통로 수를 더한 값이다. 다른 집합은 `-`이다.
- 최소 통로 폭: w x w 정사각형이 들어가는 위치들이 4방향으로 하나의 덩어리를 이루는 가장 큰 w(상한 8). 이보다 좁은 문이나 복도가 있으면 덩어리가 갈라지므로, 반드시 지나야 하는 가장 좁은 연결의 폭에 해당한다. 막다른 좁은 틈은 값을 낮추지 않는다.
- 설계 최소 폭: 생성기에 준 가장 좁은 통로 폭이다(BSP는 가족별 문 폭 상수 4/6/8칸, corridor_office는 복도·교차 복도·문 폭의 최솟값, rack_warehouse는 통로·교차 통로 폭의 최솟값). 외부 지도는 `-`이다.
- 최소 통로 폭은 rack_warehouse에서 통로가 막다른 가지처럼 취급되어 열린 작업 구역 폭(상한 8)이 나오므로, 랙 통로 폭은 이 열이 아니라 설계 최소 폭과 구조 시험으로 확인한다.
- 평균 최단 경로 길이: 지도마다 임의의 자유 칸 4개에서 모든 자유 칸까지 4방향 최단 거리의 평균을 구하고 4개를 평균한 값(칸 단위, 지도당 하나). 집합 안 분포를 요약한다.

| 집합 | 수 | 자유 비율 평균 [최소, 최대] | 방 수 평균 | 문 수 평균 | 통로 수 평균 | 최소 통로 폭 [최소, 중앙값, 최대] | 설계 최소 폭 [최소, 최대] | 평균 경로 길이 평균 (p10, 중앙값, p90) |
|---|---|---|---|---|---|---|---|---|
| train_v2 | 300 | 0.853 [0.799, 0.893] | 29.2 | 55.9 | - | [2, 4, 6] | [4, 8] | 169.0 (142.3, 166.3, 201.6) |
| val_v2 | 30 | 0.853 [0.806, 0.890] | 28.7 | 54.9 | - | [3, 4, 6] | [4, 8] | 170.7 (148.1, 169.5, 195.7) |
| test_id | 100 | 0.853 [0.808, 0.891] | 29.2 | 55.9 | - | [2, 4, 6] | [4, 8] | 170.4 (145.3, 168.8, 193.9) |
| test_family | 60 | 0.836 [0.776, 0.889] | 18.6 | 23.6 | 14.8 | [2, 3, 8] | [2, 4] | 146.7 (124.7, 147.1, 172.4) |
| test_external | 32 | 0.045 [0.016, 0.255] | - | - | - | [1, 1, 8] | - | 34.9 (21.8, 27.9, 53.6) |

가족별 값은 다음과 같다.

| 집합/가족 | 수 | 자유 비율 평균 | 최소 통로 폭 중앙값 | 평균 경로 길이 평균 |
|---|---|---|---|---|
| test_external/external_houseexpo | 30 | 0.034 | 1 | 31.5 |
| test_external/external_movingai | 2 | 0.201 | 2 | 86.0 |
| test_family/corridor_office | 30 | 0.857 | 2 | 160.8 |
| test_family/rack_warehouse | 30 | 0.815 | 8 | 132.5 |
| test_id/factory | 33 | 0.849 | 5 | 167.0 |
| test_id/logistics | 33 | 0.824 | 5 | 164.7 |
| test_id/office | 34 | 0.885 | 4 | 179.2 |
| train_v2/factory | 100 | 0.850 | 5 | 164.0 |
| train_v2/logistics | 100 | 0.824 | 4 | 163.7 |
| train_v2/office | 100 | 0.885 | 4 | 179.2 |
| val_v2/factory | 10 | 0.850 | 4 | 166.8 |
| val_v2/logistics | 10 | 0.823 | 4 | 164.4 |
| val_v2/office | 10 | 0.886 | 4 | 180.9 |

### 학습 집합과 시험 집합의 분포 차이

- test_id는 학습과 같은 생성기와 가족 비율이며 시드와 건물 그룹만 다르다. 자유 비율 평균은 학습 0.853, test_id 0.853이고 평균 경로 길이 평균은 169.0, 170.4칸이다. 분포 내 일반화를 보는 집합이다.
- test_family는 의도적으로 학습 분포 밖이다. 구조가 다르다: 긴 복도 하나에 방이 매달리거나(corridor_office), 평행 랙 줄 사이 폭 2~4칸 통로가 격자를 이룬다(rack_warehouse). 자유 비율 평균은 0.836(학습 0.853), 평균 경로 길이 평균은 146.7칸(학습 169.0칸), 최소 통로 폭 중앙값은 3칸(학습 4칸)이다. 자유 비율은 학습 범위와 겹치도록 맞췄으므로 차이는 면적이 아니라 연결 구조(통로 위주, 정렬된 반복)에서 온다.
- test_external은 houseexpo 30개, movingai 2개로 이루어진다(HouseExpo는 사람이 설계한 주거 평면, MovingAI는 창고 MAPF 격자). 160 x 240칸 안에 가운데 놓고 벽으로 채우므로 칸 전체 기준 자유 비율 평균이 0.045로 낮고(지도 외곽 사각형 안의 비율은 카탈로그의 `conversion.free_ratio_in_footprint`), 평균 경로 길이 평균도 34.9칸으로 학습 지도보다 훨씬 짧다. 0.4 m/칸으로 묶으면 주거 평면의 문이 1칸 폭이 되는 지도가 많아 최소 통로 폭 중앙값은 1칸이다. 즉 이 집합은 학습 분포와 크기, 방 밀도, 통로 폭이 모두 다른 보조 시험이며, 환산으로 기하가 바뀐 점을 함께 보고해야 한다.

## 외부 집합 변환 규칙

원본은 `assets/map/prepared/`의 변환본이며 원본 NPZ의 해시를 카탈로그 값과 대조한 뒤 쓴다(원본 파일은 수정하지 않았다). 규칙은 하나다.

1. **해상도 환산**: 원본 해상도 r에 대해 f = 0.4 / r이 정수일 때만 쓰고, f x f 칸을 보수적으로 묶는다(하나라도 막혀 있으면 막힘). 해상도가 선언되지 않은 원본은 1:1로 두고 **해상도 선언을 지키지 못함**으로 표시한다.
2. **크기**: 묶은 뒤 160 x 240칸 안에 들어가야 한다. 90도 회전하면 들어가는 지도는 회전한다. 크기를 조절(리샘플)하지 않고 큰 지도는 제외한다.
3. **연결**: 가장 큰 4방향 자유 성분만 남기고 나머지 자유 칸은 벽으로 바꾼다. 나머지가 자유 칸의 5%를 넘으면 제외한다.
4. **최소 크기**: 자유 칸 600개(약 96 m2) 이상.
5. **배치**: 가운데에 놓고 나머지는 벽으로 채워 160 x 240칸을 만든다.

**한계(표시해야 할 사실)**:
- 보수적 묶음은 벽을 한 칸(0.4 m)으로 두껍게 하고, 묶음 칸 정렬에 따라 좁은 문을 닫거나 넓힐 수 있다. 0.4 m/칸 선언은 환산으로 성립하지만 기하 충실도는 원본보다 낮다.
- 선언 해상도가 없는 원본(MovingAI)은 0.4 m/칸이 근거 없는 가정이다. 해당 지도는 카탈로그의 `conversion.resolution_declaration_holds`가 false이다.
- 패딩된 벽 영역은 평가 마스크에 포함되지 않는다. 칸 전체 기준 자유 비율이 0.75~0.90 계약에서 벗어나는 것은 이 때문이며 계약 위반이 아니라 외부 집합에서 의도적으로 허용한 예외다.

### 라이선스 상태에 따른 선별

레지스트리(`assets/map/provenance/SOURCE_REGISTRY_20261022.json`)의 `license_status`가 구체적인 라이선스를 적은 출처만 후보로 했다.

| 출처 | 레지스트리 상태 | 처리 |
|---|---|---|
| houseexpo | MIT repository; SUNCG-derived data terms not independently established | 후보 |
| kth_mapex | BSD-3-Clause-Clear repository; original floorplan terms not separately established | 후보 |
| movingai | ODC Attribution according to publisher-operated index | 후보 |
| ipa_floorplans | package.xml: LGPL for academic/non-commercial; commercial use contact Fraunhofer IPA | 후보 |
| arena_rosnav | package.xml license TODO; dataset license unresolved | 제외(라이선스 미해결) |
| explore_bench | package.xml license TODO; dataset license unresolved | 제외(라이선스 미해결) |
| open_rmf | Apache-2.0 repository/package; source notices retained | 제외(점유 격자로 정규화된 지도가 아니라 변환 대상이 아님) |

- HouseExpo와 KTH는 저장소 라이선스가 있으나 원 데이터(SUNCG 파생, 원 평면도) 조건은 별도로 확정되지 않았다고 레지스트리가 적고 있다. 내부 연구 평가용으로만 쓰며 재배포하지 않는다.
- ipa_floorplans(LGPL, 학술·비상업 조건)는 후보였으나 선언 해상도가 없어 1:1로 두면 크기 규칙을 넘어 대부분 제외된다. 제외 사유는 `catalog_external.json`의 `rejected_candidates`에 지도별로 있다.

### 선택 결과: 32 external maps (minimum 30 reached)

- 출처별 수: houseexpo 30개, movingai 2개.
- 해상도 선언을 지키지 못한 지도: 2개 (external_movingai__warehouse-10-20-10-2-2, external_movingai__warehouse-10-20-10-2-1).
- 변환 규칙 때문에 제외한 후보: 111개(사유는 `catalog_external.json`의 `rejected_candidates`).
- KTH MapEx: 후보 14개가 모두 규칙에서 탈락해 0개가 들어갔다(사유는 `rejected_candidates`). HouseExpo는 test_id에서 규칙을 통과한 지도가 17개뿐이라 나머지 13개는 HouseExpo validation에서 채웠다.
- 선택 순서: HouseExpo test_id를 먼저, 다음 KTH와 MovingAI, 최소 수에 못 미칠 때만 HouseExpo validation을 쓴다(각 풀 안에서는 id 해시 순서).

## 중복 검사

- 경로, 파일 내용 해시, 내용(gt_map) 해시, 회전 반사(D4) 형상 해시가 묶음 안에서 모두 유일하다(생성 때 검사). v1 스위트 지도와의 D4 형상 해시 일치도 없다.
- 건물 그룹은 집합 사이에 겹치지 않는다(생성 때 검사).
- 근접 중복 점검: 집합 쌍마다 모든 지도 쌍의 막힌 칸 Jaccard 겹침(바깥 벽 제외)의 최댓값과 평균이다. 값이 클수록 같은 모양에 가깝다.

| 집합 쌍 | 지도 쌍 수 | 최대 겹침 | 평균 겹침 |
|---|---|---|---|
| train_v2 vs val_v2 | 9000 | 0.149 | 0.074 |
| train_v2 vs test_id | 30000 | 0.146 | 0.074 |
| train_v2 vs test_family | 18000 | 0.137 | 0.076 |
| train_v2 vs test_external | 9600 | 0.185 | 0.128 |
| val_v2 vs test_id | 3000 | 0.139 | 0.074 |
| val_v2 vs test_family | 1800 | 0.134 | 0.076 |
| test_id vs test_family | 6000 | 0.126 | 0.076 |
| test_id vs test_external | 3200 | 0.181 | 0.128 |

이 점검은 지도 전쌍에 대한 전수 계산이다(표본이 아님). 겹침 값에 대한 합격 기준은 사전에 정하지 않았고 위 값을 그대로 보고한다. 큰 값이 보이는 쌍은 판정 전에 해당 지도를 직접 확인해야 한다.

## 로더와 호환성

- 기존 `sim2d.map_sources_industrial`은 `train`, `validation`, `test_id`, `test_family`, `test_industrial_sim`만 아는 분할 이름으로 받아들이며, 아는 목록에 없는 이름은 `load_catalog`에서 ValueError로 거부한다. 그래서 v2 집합 이름 `train_v2`, `val_v2`, `test_external`을 `split`에 그대로 쓰지 않았다. 앞의 네 집합은 기존 이름으로 `catalog.json`에 넣어 기존 로더로 읽히고, `test_external`은 `catalog_external.json`에 따로 두어 기존 로더가 거부할 이름이 `catalog.json`에 섞이지 않게 했다.
- 기존 로더 사용: `MA_SLAM_LARGE_MAP_ROOT`를 이 폴더로 지정하거나 `load_catalog(map_root)`에 넘기면 `train_map_ids(team_size=16)`, `heldout_map_ids(...)`가 동작한다.
- v2 집합 이름으로 고르거나 외부 카탈로그를 읽으려면 `sim2d_gen2/map_suite.py`를 쓴다(기존 모듈은 수정하지 않았다).
- 단위: 기존 규약과 같이 해상도는 메타데이터이며 시야, 통신 범위, 로봇 크기는 칸 수 상수다.

## 한계

- 합성 지도 전부는 프로젝트가 만든 절차적 배치이며 실측 건물이 아니다. test_family도 두 개의 절차적 구조일 뿐이므로 "새 구조 일반화"의 증거 범위는 이 두 가족에 한정된다.
- 최소 통로 폭과 평균 경로 길이는 위에 정의한 근사 지표다.
- BSP 가족은 같은 생성기에서 나온 새 시드이므로 test_id는 생성기 분포 안 일반화만 본다.
- 근접 중복 점검은 막힌 칸 겹침만 보며 의미적 유사성(방 배치 순서 등)은 보지 않는다.
- 외부 지도는 환산으로 기하가 바뀌었다. 위 변환 규칙과 한계를 결과 보고에 함께 적어야 한다.
- 이 묶음에서 에피소드를 돌린 적이 없으므로 환경이 모든 지도에서 `reset`과 탐색을 끝낼 수 있는지는 시험한 범위(학습, 검증 일부 스모크)에서만 확인했다.

## Arena 산업 OOD 보조 집합 (test_arena, 2026-11-19 추가)

이 집합은 스위트 생성기(`make_map_suite.py`)가 만든 것이 아니라 나중에 붙인 **보조 산업 OOD 보류 집합**이다. 위 다섯 집합의 개수, `suite_stats.json`, 생성 규칙은 바뀌지 않았다. `sim2d_gen2.map_suite.load_suite_catalog(..., include_arena=True)`로만 읽히며 기본 적재에는 들어가지 않는다.

| 항목 | 내용 |
|---|---|
| 카탈로그 | `catalog_arena.json`(레코드 3개). `scripts/gen2/make_arena_catalog.py`가 만들고 `--check`로 다시 대조한다 |
| 출처 | Arena-Rosnav `arena-simulation-setup`(커밋 `55fb30840f2ba69c5d31fbb3a2f13bc1c6474adc`)의 NUS 건물 3장. 출처 기록 `assets/map/provenance/SOURCE_REGISTRY_20261022.json`의 `arena_rosnav` |
| 파일 | v1 스위트 `scale_suite_v1_20261023`의 `test_industrial_sim` 분할(노트북 06의 산업 OOD 집합)과 **같은 준비 파일**을 가리킨다. v1 파일은 복사하거나 고치지 않았다. 레코드의 `prepared_file`은 이 폴더 기준 상대 경로(`../scale_suite_v1_20261023/prepared/...`), `source_suite_file`은 v1 폴더 기준 경로다. v1 위치가 다르면 환경변수 `MA_SLAM_SUITE_V1_ROOT`로 준다 |
| 해시 | 세 파일의 SHA-256은 v1 카탈로그의 `prepared_sha256`, `sha256`, v1 `bundle_manifest.json` 값과 같음을 확인했고, 이 폴더의 `bundle_manifest.json`에 같은 상대 경로 키로 넣었다. 로더가 열 때마다 다시 대조한다 |
| 변환 | 원본 ROS 래스터 해상도 x 정수 4의 보수적 묶음(`coarse4`, 0.4 m/칸). 묶음 칸은 원본 칸이 모두 자유일 때만 자유다. 크기 조정, 여백 채우기, 벽 수리는 하지 않았고 ROS 미지 칸은 통과 불가로 남겼다. 원본 해상도 0.1 m/칸은 v1 기록(`resolution_status`)과 묶음 배수에서 나온 값이다 |
| 잠금 | 이름이 `test_`로 시작하므로 다른 보류 집합과 같이 동결 기록(FROZEN) 없이는 평가·재생·평가 목록에 넣을 수 없고, 학습·선택에는 아예 쓸 수 없다(F10) |
| 라이선스 | 출처 라이선스 미해결("package.xml license TODO; dataset license unresolved"). **내부 연구 평가용으로만 쓰고 재배포하지 않는다**(HouseExpo와 같은 처리) |

지도 3장(카탈로그 값, 16대 팀 기준)과 학습 집합 비교:

| 지도 | 크기(칸) | 크기(m) | 자유 칸 | 자유 비율(래스터 전체) | 자유 면적(m²) | 로봇 1대당 자유 면적(m², 16대) |
|---|---|---|---|---|---|---|
| arena_nus_com1_building | 375 x 375 | 150 x 150 | 15,935 | 0.113 | 2,550 | 159 |
| arena_nus_com2_building | 625 x 625 | 250 x 250 | 92,082 | 0.236 | 14,733 | 921 |
| arena_nus_com3_building | 500 x 500 | 200 x 200 | 48,206 | 0.193 | 7,713 | 482 |
| (참고) train_v2 300장 | 160 x 240 | 64 x 96 | 중앙값 32,620 | 중앙값 0.849 | 중앙값 5,219 | 중앙값 326 [최소 307, 최대 343] |

한계(결과 보고에 함께 적는다):

- 지도 크기가 학습 지도(160 x 240칸)와 모두 다르고 래스터의 대부분이 건물 밖 막힌 칸이다. 학습 지도 분포와 직접 비교되지 않는다.
- 같은 16대라도 로봇 1대당 자유 면적이 학습 지도의 약 0.5배(com1)에서 2.8배(com2)까지 다르다. 밀도가 다른 시험이다.
- 큰 지도(com2, com3)는 지평 1200 결정 안에 95% 도달이 어려울 수 있다. 이 집합의 결과는 **검열 비율을 반드시 함께 보고**한다.
- 보조 관측의 가까운 탐색 경계 거리는 봉인 환경(`env.py`)이 지도 대각선으로 나누어 0~1로 줄인다. 지도가 크면 같은 미터 거리가 더 작은 값으로 보인다(정책 입력 33 x 33칸 창과 행동 공간은 지도 크기와 무관하다).
- 시뮬레이터 건물의 보수적 파생 래스터이며 **실측 현장이나 실제 RF 증거가 아니다**.
- 보류 집합이므로 동결 전에는 지도 그림을 보지 않는다. 노트북 10은 카탈로그 통계만 보인다.
