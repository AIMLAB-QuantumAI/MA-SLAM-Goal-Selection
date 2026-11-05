---
title: 외부 맵 학습 연결 설계와 검증
date: 2026-10-22
tags:
  - ma-slam
  - external-maps
  - training-preparation
---

# 외부 맵 학습 연결 설계와 수용 기준

이번 변경은 기존 루트 2D IPPO의 점유지도 입력을 확장한다. 연구 제안서의 새 통신·작업 배정 알고리즘과 canonical Isaac 학습 계약은 변경하지 않는다. 학습을 실행하지 않는다.

구현 전 수용 기준은 다음과 같다.

1. 기존 타일 생성·기본 설정·보상 계수를 보존한다. 외부 맵은 생성자에서 읽어 모든 버퍼 크기를 함께 설정한다.
2. NPZ 경로 또는 카탈로그 ID로 지도를 지정한다. 원본 SHA-256, split, group, 좌표와 해상도를 기록하며 서로 다른 크기는 고정 local 관측으로 연결한다.
3. unknown은 통행 불가로 유지하고 평가 마스크는 관측에 넣지 않는다. KTH의 비평가 자유 공간을 벽으로 바꾸지 않는다. coverage의 원본 평가 분모와 시작 성분에서의 도달 가능 비율을 구별한다.
4. 학습과 validation의 원본·그룹·회전/반사 중복을 거부하고 test 카탈로그 맵의 학습·튜닝 유입을 막는다. 연결성을 고치거나 맵을 resize하지 않는다.
5. 새 노트북은 기본적으로 파일 준비·학습 실행을 모두 끈다. 명시적으로 준비한 새 실행 폴더에서만 학습할 수 있게 하며, 기존 공용 체크포인트 경로를 사용하지 않는다.
6. 검증은 입력·마스크·시작 배치·고정 관측 크기·실행 격리의 CPU 단위 검사와 정적 노트북 검사로 제한한다. optimizer, 학습 루프, 전체 episode rollout은 실행하지 않는다.

경로는 `MA_SLAM_MAP_ROOT` 또는 노트북의 `MAP_ROOT`, `TRAIN_PATHS`, `VALIDATION_PATHS`에서 바꾼다. 새 맵은 동일한 NPZ 스키마로 제공한다. 그 밖의 이미지/ROS YAML을 직접 런타임에서 해석하는 기능은 이번 범위에 포함하지 않는다.

## 구현 결과와 사용 순서

진입점은 [[projects/MA-SLAM-Goal-Selection/notebooks/06_train_external_maps.ipynb|06_train_external_maps]]다. 실제 기존 폴더명인 `notebooks/`에 저장했다.

1. 경로·지도 ID 또는 직접 NPZ 목록, 에이전트 수·seed·학습 budget을 설정하고 입력 검사·정적 그림 셀을 실행한다. 기본은 train 180개, validation 39개다. 준비와 학습 스위치는 모두 False다.
2. 입력을 확정한 뒤 `PREPARE_RUN=True`로 새 실행 폴더를 만든다. 원본 지도·카탈로그·런타임 소스·패키지 버전·학습 config의 identity를 보존한다. 소스·지도·설정이 바뀌면 새 폴더를 준비한다.
3. 다른 학습 종료 후에만 `RUN_TRAINING=True`, `CONFIRM_LAUNCH="START_EXTERNAL_MAP_IPPO"`로 실행한다. GPU가 필요하면 준비 전에 `PPO_OPTIONS["cuda"]=True`와 GPU_ID를 정한다. 노트북은 새 프로세스의 cwd를 UUID 실행 폴더로 설정한다.

`runs/external_maps/<timestamp_UUID>/` 아래에만 이 학습의 checkpoint·log·metrics를 쓴다. `TRAINING_STARTED.lock`을 독점 생성해 동일 폴더 재시작·덮어쓰기를 거부한다. 자동 resume나 기존 weight 로딩은 제공하지 않는다. 기본 노트북 검증에서는 실행 폴더조차 생성하지 않았다.

## 연결 계약

| 항목 | 구현 |
|---|---|
| 지도 입력 | `sim2d/external_maps.py`: 경로, 카탈로그 ID, 원본 SHA-256, bool mask와 -1/0 encoding 검사 |
| 기존 환경 | `env.py`: 생성자 `map_source` 분기에서 H×W 전체 버퍼를 구성하고 평가 mask와 시작 후보를 적용 |
| 에피소드 간 크기 변경 | `EpisodeMapEnv`: reset마다 새 환경을 구성하며 local 관측·action grid의 shape는 유지 |
| 학습기 | `train.py`: map_manifest가 없으면 기존 분기, 있을 때 train/validation의 별도 환경 생성 |
| 실행 격리 | `sim2d/external_training.py`, `scripts/train_external_maps.py`: 준비 identity 재검증, 새 cwd와 독점 lock |
| 지도별 귀속 | 실행 시 `map_episodes.jsonl`: split, 지도 ID·해시, 선택·spawn seed, 완료 시 coverage·steps·reward 기록 |

validation은 연속 seed modulo 지도 수로 순회한다. num_eval_episodes가 validation 지도 수와 같을 때 전 지도를 한 번씩 평가한다. 학습 지도는 에피소드마다 균등 복원 추출한다. map 크기별로 동일 interaction 수를 보장하는 표본화는 아니다.

coverage 분모는 source evaluation_mask 전체이며 선택한 자유 성분에 도달 가능한 target 비율을 별도 기록한다. 도달률이 목표보다 작으면 준비를 거부한다. 평가 대상이 아닌 free 셀도 물리적으로 통행할 수 있다. team_delta_free와 다른 보상 계수는 기존대로 전체 새 free 발견을 사용하며, 목표 도달 판정만 평가 mask를 따른다. 원본·unknown·평가 mask를 정책 채널에 주입하지 않는다.

## 검증과 한계

신규 단위 검사와 기존 설정 회귀 검사 92개가 통과했다. 실제 219개 HouseExpo 입력 검사와 노트북 기본 경로 검사, nbformat 검사도 통과했다. optimizer나 실제 train 루프, 실제 환경 env.step, 전체 episode rollout은 실행하지 않았다. sampler reset/step·launcher 검사는 mock을 사용했다. 학습 성능과 수렴은 미검증이다.

기존 타일 기본 크기·관측과 config 파싱은 검사했지만 역사적 전체 trajectory 회귀는 실행하지 않았다. 기존 사용자 수정 노트북 01의 SHA-256은 작업 전후 동일했고, 공용 best/last checkpoint의 크기와 수정 시각도 동일했다. 외부 맵 원본이나 기존 실험 결과를 쓰지 않았다.

현재는 루트 shared-map IPPO만 연결한다. ComponentMapEnv/TaskSyncEnv는 자체 coverage·belief·작업 배치 계약의 별도 구현 전 외부 맵을 거부한다. 새 통신 비용·작업 배정·failure causal intervention 또는 Isaac 3D 연결을 완료한 것으로 해석하지 않는다.

기존 notebook 04 benchmark와 녹화 도구는 이번에 외부 맵으로 연결하지 않았다. 새 checkpoint의 외부 map_manifest를 무시한 채 기존 tile 환경으로 평가하지 않도록 주의하며, 이번 노트북의 별도 validation 경로를 사용한다.

grid는 점 로봇이며 spawn_clearance_cells는 시작점 검사다. 라이다·이동·통신은 기존 cell 단위다. 해상도에 따른 미터/초 조건 정합, 유한 반경 경로 충돌, 구조 family별 평가, 학습 seed와 통계 계획은 실험 전에 정해야 한다. 알려진 카탈로그 test는 경로 또는 동일 파일 해시로도 학습 유입을 거부하지만, 외부에서 가져온 지도와 기존 데이터의 구조적 유사성·건물 lineage는 사용자가 추가 검토해야 한다.

수집 카탈로그의 `NOT CONNECTED` 문구는 자료 수집 시점의 동결 기록이다. 그 파일과 당시 deliverables manifest를 소급 수정하지 않았으며, 이후 연결 상태는 이 문서를 따른다.
