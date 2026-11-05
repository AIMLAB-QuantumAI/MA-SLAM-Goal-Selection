---
tags: [MA-SLAM, IoTJ, notebook, training, visualization]
date: 2026-11-03
---

# 외부 지도 기반 다중 로봇 학습 실행 안내

정본은 `notebooks/06_train_external_maps.ipynb`다. 노트북의 목차 링크와 아래 섹션명을 기준으로 진행한다. 실행 셀 번호는 안내 기준으로 사용하지 않는다. 01번은 기존 타일 지도 학습, 02번은 보관 모델 분석, 06번은 새 합성 지도 학습과 실행 관찰을 담당한다.

## 목차

1. 실행 환경 및 학습 설정
2. 지도 데이터 사전 검증
3. 지도 비교 및 공간 구조 분석
4. 학습 실행 준비
5. 백그라운드 학습 실행
6. 학습 모니터링 및 실행 재연결
7. 부록 A. 확장 실험 설정 및 진단

## 1. 실행 환경 및 학습 설정

### 1.1 프로젝트 경로 및 실행 환경 확인

커널 **MA-SLAM 2D (env_2dsimul)**을 선택하고 해당 하위 절을 실행한다. 프로젝트 경로와 Python·패키지를 확인한다. 학습이나 GPU 연산을 시작하지 않는다.

### 1.2 팀 구성 및 학습 하이퍼파라미터 설정

팀 4/16/64, seed, CPU/CUDA, update·rollout·episode 상한을 지정한 뒤 이 하위 절을 실행한다. 기본은 16대·CPU·100 updates·rollout 128이다. team decisions 12,800과 agent decisions 204,800은 실행 예시이며 수렴이나 확정 연구 예산을 뜻하지 않는다. validation은 10 updates마다 3 episodes이며 반복 모델 검토용이다.

#### 설정 변경 시점

GPU 사용과 학습량·지도 선택은 준비 전에 정한다. 이 설정을 다시 실행하면 Q_RUN_DIR가 초기화되므로 이미 준비한 절대 경로는 보관한다. 준비·학습 시작·관찰 옵션은 각 실행 섹션에서 지정하며 이 절을 반복 실행해서 전환하지 않는다. 다음 단계는 「지도 데이터 사전 검증」이다.

## 2. 지도 데이터 사전 검증

### 2.1 학습·검증 분할 및 입력 무결성 확인

선택된 train/validation의 산업 지도 계획과 실제 preflight를 대조한다. 기본 16대 선택은 train 9개와 validation 3개다. source·catalog·bundle·지도 hash, split·profile·기하·그룹과 정적 메모리 추정을 확인한다. 환경 reset/step이나 준비 폴더 생성을 수행하지 않는다.

검사가 통과하면 「지도 비교 및 공간 구조 분석」으로 진행한다. static memory estimate는 실측 peak나 FPS가 아니다. test/OOD 배열은 이 경로에서 읽지 않는다.

## 3. 지도 비교 및 공간 구조 분석

이 절의 네 하위 절을 순서대로 실행한다. 정적 그림과 보관 이미지를 확인하며 새 checkpoint를 불러오거나 episode를 재생하지 않는다.

### 3.1 기존 지도와 외부 지도의 구조 비교

기존 5×5 반복 타일 지도 재구성과 선택된 합성 train/validation 지형을 나란히 본다. 01 학습·02 분석·06 새 지도 학습의 입력·통신·출력 차이도 표로 확인한다. 기존 그림은 현재 생성기와 보관 설정에 따른 재구성으로, 과거 episode 픽셀 재현을 검증한 것은 아니다.

### 3.2 합성 산업 지도군의 학습·검증 분포

factory/logistics/office의 train·validation 대표 6장을 본다. 대표 ID는 각 지도군·split의 사전순 첫 ID이며 유리한 결과를 선택하지 않는다. 미터 좌표는 합성 catalog의 선언 해상도다. 기존 지도에는 검증되지 않은 미터 해상도를 부여하지 않는다.

### 3.3 평가 대상 및 초기 배치 영역 분석

같은 지도의 GT, 평가 mask, 배치 후보 영역, source unknown을 구분한다. 흰 지형은 통행 가능한 GT이며 정책이 이미 아는 belief가 아니다. unknown은 입력 자료의 미확인 영역으로 로봇의 미탐사 영역과 다르다. 배치 mask는 실제 로봇의 경로나 센서 가시성이 아니다.

### 3.4 기존 모델의 보관 초기 상태 확인

02번 선택 모델의 기존 initial_map.png를 읽는다. 파일이 없으면 재생하지 않고 생략한다. MODEL_LABEL을 변경했다면 「기존 지도와 외부 지도의 구조 비교」에 있는 V_MODEL_LABEL도 맞춘다. 검토가 끝나면 「학습 실행 준비」로 진행한다.

## 4. 학습 실행 준비

### 4.1 실행 폴더 생성 및 설정 무결성 검증

2026-11-04 수정 후에는 Q_EXISTING_PREPARED_RUN에 검증된 새 준비본 경로가 지정되어 있다. **Q_PREPARE=False를 유지한 채 실행하여 READY를 확인한다.** 현재 학습 설정과 준비본 설정이 다르면 자동으로 다른 설정을 실행하지 않고 중단한다. 수정된 모듈 적용을 위해 먼저 커널을 재시작하고 「실행 환경 및 학습 설정」과 「지도 데이터 사전 검증」을 실행한다. 복구 범위와 경로는 [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261104_restart_and_monitor_fix|학습 복구 및 모니터링 수정 결과]]를 따른다.

다른 설정으로 새로 준비하려면 Q_EXISTING_PREPARED_RUN=None, Q_PREPARE=True를 지정한다. 새 UUID run이 `runs/active_exploration/iotj_training/` 아래 생성되고 출력된 Q_RUN_DIR 절대 경로를 보관한다. helper가 설정·지도 manifest·산업 선택 sidecar·소스 hash를 고정하고 검증한다. 추가 명시 검증은 같은 섹션의 Q_VALIDATE_PREPARED=True로 지정한다.

#### 실행 준비와 학습 시작의 구분

기본 Q_PREPARE=False에서는 폴더를 만들지 않는다. 준비 완료만으로 학습이 시작되지 않는다. 설정·코드·입력이 바뀌면 새로 준비한다. 준비 뒤 「실행 환경 및 학습 설정」을 다시 실행하지 않고 「백그라운드 학습 실행」으로 진행한다.

## 5. 백그라운드 학습 실행

### 5.1 학습 프로세스 시작 및 실행 상태 확인

준비된 Q_RUN_DIR를 유지하고 이 섹션 코드 상단의 **Q_START_TRAINING=True**로 변경해 한 번 실행한다. 출처를 재검증하고 노트북과 분리된 숨김 학습 프로세스를 시작한다. PID와 run 경로를 확인한 뒤 「학습 모니터링 및 실행 재연결」로 진행한다.

#### 실행 격리와 중복 시작 방지

로그는 해당 run의 training.log, handle과 job state는 run별 JSON, checkpoint와 trainer metrics는 그 내부 경로에 기록한다. 같은 run의 중복 시작은 launch/training lock으로 거부한다. 기계 재부팅 후 자동 재개나 checkpoint 이어 학습은 제공하지 않는다. 다른 학습을 시작하려면 새 UUID로 준비한다.

## 6. 학습 모니터링 및 실행 재연결

### 6.1 실시간 로그 및 학습 지표 관찰

이 섹션 코드 상단의 **Q_WATCH=True**로 변경한다. 현재 커널에서 방금 시작한 실행을 보려면 Q_MONITOR_RUN=None을 유지한다. 선택한 run의 stdout 로그, 최신 train/validation 수치와 coverage·reward·policy/value loss·entropy·approximate KL을 갱신한다. 다른 전역 run으로 대체하거나 없는 값을 0으로 채우지 않는다.

기본 Q_WATCH_POLL_SECONDS=2이며 Q_WATCH_MAX_POLLS=None이면 완료·오류 또는 관찰 interrupt까지 추종한다. stop/interrupt는 관찰만 중단하고 학습을 종료하지 않는다. 이후 이 섹션을 다시 실행해 같은 run에 연결한다.

그래프는 같은 출력 위치를 유지하며 실제 지표가 바뀔 때만 갱신한다. 로그·상태는 별도 고정 높이 패널에서 갱신한다. wrapper·trainer PID/생존 정보, heartbeat, native 종료 코드와 실제 trainer 로그를 구분한다. 새 wrapper의 job 분리가 거부되면 실패 안내를 따르며 학습 시작 성공으로 간주하지 않는다.

### 6.2 커널 재시작 후 기존 실행 재연결

「실행 환경 및 학습 설정」을 실행하고 모니터링 코드의 Q_MONITOR_RUN에 보관한 run 절대 경로를 지정한 뒤 Q_WATCH=True로 실행한다. 「학습 실행 준비」와 「백그라운드 학습 실행」을 반복하지 않는다.

#### 상태 해석

COMPLETE·FAILED와 LOST·UNKNOWN을 구분한다. wrapper를 확인할 수 없다고 별도 trainer가 종료됐거나 완료됐다고 간주하지 않는다. 코드가 바뀐 뒤에도 기존 로그 읽기는 가능하며 학습 재시작을 뜻하지 않는다. 반복 validation 곡선은 최종 held-out 결과나 forwarding 효과 검증을 대신하지 않는다.

## 부록 A. 확장 실험 설정 및 진단

추가 규모·배치·통신·자원·학습 로그·평가를 살펴보는 독립 보조 도구다. 주 학습 절차와 변수 구성이 다르므로 필요한 하위 절의 선행 설정부터 선택한다. 부록의 이전 학습 시작 경로는 비활성이고 snapshot·평가는 별도 명시 옵션 뒤에 있다. 새 학습을 시작하려면 본문의 「학습 실행 준비」와 「백그라운드 학습 실행」을 사용한다.

## 연구 적용 범위와 검증

component-local/KNN/grid/transport·enabled communication·relay none·frontier utility coefficient 0 계약을 유지한다. 통신은 합성 tick 설정이며 실제 공장·무선·배터리·3D 물리 결과가 아니다. 물리 profile 매핑, 비학습 기준선, SpatialUnion95 paired evaluator와 선등록은 별도 연구 과제다.

TASK-146은 목차/제목 계층과 섹션별 실행 옵션을 재구성하고, 지정 커널에서 기본값 경로를 실행했다. 기존 그림과 변경하지 않은 코드/출력, 모든 셀 ID·순서·metadata를 보존했다. 학습·준비·관찰 시작 옵션은 False로 두었으며 실제 학습·환경 reset/step은 실행하지 않았다. 백그라운드 학습 helper의 기존 30개 테스트와 benign OS probe 근거는 TASK-142/145에 보존한다.
