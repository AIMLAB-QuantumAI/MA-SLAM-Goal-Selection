# 20261104 학습 중단 원인 독립 감사 보고서

## 1. 목적 및 개요

본 문서는 `runs/active_exploration/iotj_training/20261103_170633_8eba8202fc90`에서 발생한 16-에이전트 100-업데이트 탐색적 학습 중단 사건에 대해 운영체제(OS) 이벤트 로그, 프로세스 수명주기, 윈도우 서브프로세스 플래그, 소스 형상(과거 스냅샷 vs 현재 수리본) 및 체크포인트 구조를 교차 검증한 독립 기술 감사 보고서다.
본 감사는 부재 증거로부터 특정 원인을 자의적으로 단정하지 않고 검증됨(Verified), 가설(Hypothesis), 알 수 없음(Unknown)으로 엄격히 구분하여 서술한다.
기존 실행 디렉터리의 18개 파일과 체크포인트는 바이트 단위로 보존되며 임의 수정, 재실행, 옵티마이저 가동, 환경 스텝 또는 GPU 연산은 일절 수행하지 않는다.

## 2. 기존 실행 파일 및 소스 형상 검증

### 2.1 기존 실행 산출물 무결성

기존 실행 경로의 18개 파일은 바이트 단위 및 SHA-256 해시로 확인되었으며 일체의 수정 없이 보존된다.

1. `checkpoints/best_masked_ippo_frontier.pth` (3,004,703 bytes): `c1c1750a1567a326eb5580d3335f5c6ea2a7cfc6de5c461040d5cc934067360b`
2. `job_state.json` (89 bytes): `b3b488c190006edfc16f7ab0c601b4a476cc5fb3e91a0f4eb6dcd8219d133c25`
3. `training_handle.json` (524 bytes): `f9cc8603d8c02a03d485fdfabaec73c0bb848f4774a28d413bb06157e94f5e60`
4. `external_run.json` (7,288 bytes): `73271841096b8cda242f32273c416d5e81fda351c764cd856aed805dd48b4328`
5. `research_selection.json` (23,065 bytes): `5389c08442f2da9e7c72c3fbfebb85dcb7a4cc53eb00498b0706c46630030cdd`
6. `map_manifest.json` (21,598 bytes): `a1b2b35eb5d5532c0ad11eb4ba76945732c331b5b2e226e678d4e18e59e7fade`
7. `scale_protocol.json` (566 bytes): `3da7863dc6e5a21750657b6b1fd2b7982f9e2cea490a5da8a29afc222055fe4a`
8. `training_config.json` (1,816 bytes): `c1fd5dd917bfa97f28a20cfaa4e328e4006d4397c70fa877c839338213b4d247`
9. `TRAINING_LAUNCH.lock` (32 bytes): `1194f5dc751530464f9adcf1dade2c797573e3cc0d57d404ec4f09dfd12e92a2`
10. `TRAINING_STARTED.lock` (65 bytes): `3685e72057cbab3f0ad5ba9b74ef1a67c980e0ed7ed3c9f9308675fe0ec00d08`
11. `training.log` (0 bytes): `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
12. `map_episodes.jsonl` (172,717 bytes): `1fdba3388eb0b740fe18cb239c2141c2b41c2e564b3868d55cabf2d879a9cfa1`
13. `runs/.../metrics.jsonl` (38,441 bytes): `8cb3165b5e47ce9e76861d1cc443b84cab689953e8058ca8597b2d9b95040eb9`
14. `runs/.../metrics.csv` (16,648 bytes): `8bf7f7f84113c0278c2084a098475cee5976016837cf0e718c0e5d5d7a76cebb`
15. `runs/.../fault_metrics.jsonl` (12,085 bytes): `d66d470b57553ab43bc0ec991759bfda71e72885a492278530be237ab7700f47`
16. `runs/.../train.log` (9,334 bytes): `4525cffa1745d2ca6b30ce983add327fc9b5da63335e540061cdb1a0966e6ee3`
17. `runs/.../config.json` (1,816 bytes): `c1fd5dd917bfa97f28a20cfaa4e328e4006d4397c70fa877c839338213b4d247`
18. `logs/.../train.log` (9,334 bytes): `4525cffa1745d2ca6b30ce983add327fc9b5da63335e540061cdb1a0966e6ee3`

### 2.2 런타임 소스와 실행 스냅샷 형상 차이

과거 실행 시작 시점(2026-11-03 17:06:33 KST)의 `external_run.json`에 기록된 `sim2d/iotj_training.py`의 실제 스냅샷 해시는 `a56446bab390b6092cf32dbd5366a5144c2937c17f69e6abf89904fef5940cc9`이다.
당시 역사적 구현(TASK-145)에서:
1. 래퍼 프로세스는 기동 직후 `job_state.json`에 `{"state": "RUNNING", "pid": 25052, "process_create_time": 1793693198.1457798}`을 1회 기록한 후 `child.wait()`로 단순 블로킹 대기 상태에 진입했다.
2. 7시간 동안 71번째 업데이트까지 학습이 진행되었으나, 주기적 하트비트 갱신이나 내부 트레이너 PID(51236) 동적 추적 메커니즘이 코드에 전혀 없었다.
3. 루트 `training.log`가 0바이트인 이유는 정상 가동 중 래퍼 스크립트가 표준 출력/에러로 문자열을 출력하지 않고 내부 트레이너는 자체 서브디렉터리의 `train.log`에만 기록했기 때문이다.
반면 현재 런타임 소스(`2d2b445fbd2710acc28923d2d0e4f7b40b1c8f805b5904ae371c8c36e5a4b88a`)는 Terra(TASK-149)와 루트 TDD 통합을 거쳐 `job_state.json` 하트비트 루프, 트레이너 PID 추적, 타임아웃 대기, 독립 잡 탈출 플래그 및 persistent monitor 위임이 구현된 상태다.

## 3. 윈도우 OS 및 이벤트 로그 포렌식 분석

2026-11-04 00:02:00 KST부터 00:15:00 KST까지의 선택된 System/Application 이벤트, 신뢰성 기록 및 WER 경로 조회 결과는 다음과 같다. 모든 운영체제 기록을 조사한 것은 아니다.

1. 시스템 재부팅 및 셧다운 부재: 운영체제 최종 부팅 시각은 `2026-10-29 15:50:11 KST`로 시스템 가동시간이 5일 이상 유지되고 있다. Event ID 1074, 6006, 6008, 41 등 재부팅/비정상 셧다운 이벤트는 0건이다. (검증됨)
2. 선택 채널 내 애플리케이션 크래시 로그 부재: Application 이벤트 로그에서 해당 구간 오류, 경고, Event ID 1000(Application Error), Event ID 1001(WER)이 0건이다. (검증됨: 단, 이는 선택 채널에 기록된 크래시가 없다는 사실을 의미할 뿐, OS 이벤트에 기록되지 않는 비정상 강제 종료의 부재를 뜻하지 않는다.)
3. 윈도우 에러 보고(WER) 덤프 부재: `C:\ProgramData\Microsoft\Windows\WER` 및 `%LOCALAPPDATA%\CrashDumps`에 2026-11-03 야간부터 2026-11-04 새벽 사이 생성된 크래시 덤프 파일은 0건이다. (검증됨)
4. 신뢰성 모니터(`Win32_ReliabilityRecords`) 부재: 해당 시간대 프로세스 비정상 종료 레코드가 기록되지 않았다. (검증됨)
5. 시스템 로그: 00:11:12 KST에 DCOM 권한 경고(Event ID 10016)가 1건 조회되었으나 이는 일반적인 쉘 경험 호스트 COM 호출 권한 경고로 파이썬 프로세스와 무관하다.

## 4. 프로세스 수명주기 및 윈도우 서브프로세스 동작 분석

### 4.1 역사적 실행 스냅샷 플래그와 현재 수리 플래그 비교

1. 역사적 실행 스냅샷(`a564...`, TASK-145):
   - 래퍼 프로세스 기동 플래그(`child=False`): `flags = CREATE_NO_WINDOW (0x08000000) | CREATE_NEW_PROCESS_GROUP (0x00000200)`.
   - 내부 트레이너 프로세스 기동 플래그(`child=True`): `flags = CREATE_NO_WINDOW (0x08000000)`.
   - 역사적 스냅샷 코드에는 래퍼와 트레이너 모두에 `CREATE_BREAKAWAY_FROM_JOB` 플래그가 전혀 포함되어 있지 않았다.
2. 현재 수리본(TASK-149):
   - 래퍼 프로세스(`child=False`): `flags = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB (0x01000000)` 플래그를 적용하여 상위 IDE/터미널의 잡 객체로부터 독립적으로 분리된다.
   - 내부 트레이너 프로세스(`child=True`): 플래그는 `CREATE_NO_WINDOW`만을 유지한다. 내부 트레이너가 독자적인 breakaway 플래그를 새로 설정하는 것이 아니라, 이미 잡 객체로부터 탈출한 래퍼 프로세스의 독립된 환경을 그대로 상속받는다.

### 4.2 잡 객체 상속 및 돌연 소멸 가설 분석

1. 코드상 확인된 위험: 역사적 스냅샷에서 트레이너 프로세스(PID 51236) 및 래퍼(PID 25052)는 독립 잡 분리 플래그 없이 생성되었다. 윈도우 잡 객체(Job Object) 모델에서 잡 제한 플래그 중 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`가 활성화된 잡에 상위 쉘이나 터미널이 속해 있었을 경우, 해당 잡 객체의 마지막 핸들이 닫히면 커널이 하위 프로세스 전체를 즉시 강제 종료한다.
2. 부재 증거의 한계: `job_state.json`에 종료 코드나 트레이스백이 없고 루트 로그가 비어 있다는 사실은 오직 "종료 코드나 에러 트레이스백이 파일에 기록되지 않았다"는 사실만을 증명한다. 래퍼가 종료 코드를 수신하기 전에 소멸했는지, 혹은 수신 직후 쓰기 전에 소멸했는지, 두 프로세스의 정확한 개별 종료 시각과 순서는 기록되지 않았다.
3. 따라서 잡 객체 회수나 외부 터미널/세션 닫힘에 의한 종료는 가능성 있는 가설(Hypothesis)로 다루며, 역사적 실행의 실제 종료 유발 원인은 공식적으로 '알 수 없음(Unknown)'으로 분류한다.

## 5. 체크포인트 점검 및 재개 가능성 검증

### 5.1 체크포인트 내용물 안전 검사

안전한 역직렬화(`weights_only=True`)를 통해 `checkpoints/best_masked_ippo_frontier.pth`를 분석한 결과 다음 키가 확인되었다.
- 최상위 키: `['model_state_dict', 'config', 'eval_stats']`
- `model_state_dict`: 48개 파라미터 텐서
- `eval_stats`: `{'reward': -2300.8419503246746, 'coverage': 0.9082616581313641, 'steps': 1200.0, 'invalid_goals': 0.3333333333333333, 'collisions': 64794.666666666664}` (업데이트 20 검증 평가치와 일치)

### 5.2 71번째 업데이트 재개 불가능성 확인

`train.py`의 저장 구조상 `torch.save`는 옵티마이저 내부 상태(`optimizer.state_dict()`), 난수 생성기 시드 상태(`torch/numpy/random RNG state`), 및 현재 학습 진행 업데이트 인덱스를 포함하지 않는다.
따라서 71번째 업데이트 지점에서의 완벽한 상태 재개는 수학적 및 구조적으로 불가능하다. (검증됨)
본 체크포인트는 가중치 초기화(Warm-start) 외의 상태 재개용으로 사용할 수 없으며, 학습률 스케줄 및 옵티마이저 모멘텀은 0부터 재시작된다.

## 6. 중단 원인 분류

1. 검증됨 (Verified):
   - 운영체제 수준의 커널 패닉, 정전, 시스템 재부팅은 발생하지 않았다 (가동시간 5일 이상 유지).
   - 선택된 OS 채널(System, Application, WER)에 기록된 크래시 이벤트 및 크래시 덤프는 0건이다.
   - `job_state.json`에 정상 종료 코드나 파이썬 예외 트레이스백이 기록되지 않았다.
   - 역사적 실행 스냅샷(`a564...`)에는 잡 탈출 플래그(`CREATE_BREAKAWAY_FROM_JOB`)가 결여되어 있었다.
   - 체크포인트에 옵티마이저 및 난수 생성기 상태가 저장되지 않아 71회차 exact resume은 불가능하다.
2. 가설 (Hypothesis):
   - 외부 세션 종료(터미널 닫힘, 개발 도구 세션 종료) 또는 윈도우 잡 객체 핸들 회수로 인해 자식 프로세스가 동반 종료되었을 가능성.
   - 메모리 할당 실패 시 OS 이벤트 로그 없이 프로세스가 무언으로 탈출했을 가능성.
3. 알 수 없음 (Unknown):
   - 프로세스 종료를 유발한 구체적인 외부 행위자 또는 트리거 이벤트.
   - 두 프로세스의 종료 선후 관계 및 초 단위 정확한 종료 시각.
   - 역사적 실행의 실제 종료 메커니즘.

## 7. 복구 계약 및 신규 실행 준비성 검토

1. 수명주기 래퍼 개선 (Terra, TASK-149 및 루트 TDD 통합):
   - 래퍼 프로세스 기동 시 `CREATE_BREAKAWAY_FROM_JOB` 및 `CREATE_NEW_PROCESS_GROUP` 적용 확인.
   - 내부 트레이너는 이미 분리된 래퍼의 환경을 상속하여 실행됨을 확인.
   - `_worker` 루프 내 주기적 `heartbeat_at` 기록 및 트레이너 PID 추적 추가 확인.
   - `child.wait(timeout=5)` 타임아웃 루프를 통해 진행 상황 동기화 확인.
   - 루트 TDD를 통해 래퍼 로그 중복 기록 문제를 수정하고 48개 결합 테스트 패스를 달성함.
2. 비휘발성 모니터 분리 (Luna, TASK-150):
   - `sim2d/training_monitor.py`로 분리하여 노트북 전체 출력 삭제(`clear_output`) 및 그래프 재생성 깜빡임을 방지함.
   - 실제 주피터 3-폴 렌더러 프로브를 통해 2개 초기 디스플레이, 1개 그래프 업데이트, 2개 상태 업데이트로 출력 누적 없는 동작 확인.
3. 신규 실행 준비 프로토콜:
   - 이전 18개 실행 파일은 일체의 변경 없이 보존한다.
   - 사용자가 승인한 신규 실행 준비 프로토콜에 따라 깨끗한 새 디렉터리 `runs/active_exploration/iotj_training/20261104_003150_e6ab2b82d7e2`가 구성되었다 (`fresh_from_scratch`).
   - 노트북 06의 `Q_EXISTING_PREPARED_RUN`이 해당 새 경로로 지정되었으며, `Q_PREPARE`, `Q_VALIDATE_PREPARED`, `Q_ENABLE_EXPLORATORY_TRAINING` 등 모든 실행 플래그가 `False`로 고정되어 있다.
   - 실제 학습 시작(Launch)은 사용자의 명시적 조치에 의해 통제되며 자동 시작 게이트는 비활성화 상태로 유지된다.
