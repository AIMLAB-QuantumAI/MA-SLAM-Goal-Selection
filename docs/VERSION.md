<!-- 규칙: # 버전(Semantic Versioning) / ## 날짜 / ### 커밋 제목 (시각) / 본문은 변경 요약.
     리팩토링의 각 커밋마다 patch 버전을 올리고 항목을 파일 끝에 append한다. 기존 항목은 수정하지 않는다.
     커밋 해시는 적지 않는다. -->

# v0.1.0

## 2026-09-21

### chore: commit uncommitted changes before refactor (12:28)
- `isaac_marl.egg-info/SOURCES.txt` 갱신을 커밋(나머지 egg-info 2개는 줄바꿈 경고뿐이라 실질 변경 없음)
- `GUIDE.md`, `outputs/` 추적 등록
- 이 커밋을 `refactor-setup-projec`에 두고 `2d-simul-project` 브랜치를 분기, 이후 작업은 모두 그 브랜치에서 수행
- 영향 경로: `isaac_marl/isaac_marl.egg-info/`, `GUIDE.md`, `outputs/`

# v0.1.1

## 2026-09-21

### refactor: rename Deploy to deploy (13:14)
- `Deploy/` → `deploy/` 폴더명 소문자 통일(89개 파일, 내용 변경 없음)
- 경로 해석 코드 갱신: `shared_spec.py`, `world_sdf.py`, `probe_robot_usd.py`, `agent_snapshot.py`(제외 디렉토리 목록)
- 문서의 경로 참조 치환: `GUIDE.md`, `docs/QUICKSTART.md`, `docs/work-summary.md`, `docs/LOCAL_ENV_REPORT.md`,
  `isaac_marl/README.md`, `isaac_marl/assets/README.md` (QUICKSTART 경로 갱신을 이 커밋에 함께 처리)
- git 추적에서 제외된 로컬 파일도 갱신(커밋 없음): `CLAUDE.md`, `.claude/`·`.agents/`의 `spec-sync` 스킬,
  `docs/agents/contracts/C5·C6`
- 유지: 개념어("Deploy 런타임" 등), 식별자(`DEPLOY_WORLD_SDF`, `/World/DeployWorld`), 산출물명(`deploy_world_*.png`),
  이력 기록(`logs/`, `outputs/`의 과거 설정, `events.jsonl`, `snapshots/`, `TASK-002` 감사 문서),
  `deploy/` 내부의 컨테이너 경로(`/mnt/MultiRRT/Deploy`, Linux 대소문자 구분)
- 알려진 한계: git 트리는 `deploy/`이지만 이 머신의 디스크 폴더명은 `Deploy`로 남았다. `Deploy/src_overlay` 디렉토리에
  다른 프로세스의 핸들이 걸려 이름 변경이 거부된다(Windows는 대소문자를 구분하지 않아 동작에는 영향 없음). 핸들이 풀린 뒤
  `Deploy`를 `deploy`로 한 번 이름 변경하면 되며 git에는 변경으로 잡히지 않는다.
- 검증: `spec-sync` in sync, pytest 763 통과/6 실패/70 오류로 리네임 전 기준선과 동일(실패는 `environment/` 부재 때문)
- 영향 경로: `deploy/`, `isaac_marl/`(코드 4개, README 2개), `docs/`, `GUIDE.md`

# v0.1.2

## 2026-09-21

### refactor: unify docs/research naming convention (13:18)
- `docs/research/` 일반 문서 14개를 `NNN_CATEGORY_DESCRIPTION.md` 형식으로 `git mv`(001~014)
- 옛 파일명 참조 32곳 갱신: `GUIDE.md`, `docs/research/` 내부 링크, `agent_snapshot.py` 폴백 경로
- 로컬 파일 갱신(커밋 없음): `AGENTS.md`, `isaac_marl/AGENTS.md`, `docs/agents/{AGENT_PREAMBLE,AGENT_ROSTER,README}.md`,
  `.agents/skills/active-exploration-*/SKILL.md` 3개
- append-only 기록(`002`, `003`, `004`)은 이름만 변경, 내용은 그대로
- 제외: `docs/research/audits/`, `bundles/`(TASK-NNN 증거), `docs/agents/`, 자율 실행 상태(`queue.json`, `events.jsonl`,
  `snapshots/`, `queue_cli.py`의 시드 데이터). 이 이력 데이터에는 옛 파일명이 남아 있다
- 영향 경로: `docs/research/*`, `GUIDE.md`, `isaac_marl/tools/agent_snapshot.py`

# v0.1.3

## 2026-09-21

### feat: add notebooks directory (13:22)
- `notebooks/` 신설: `01_train_2d_ippo`, `02_analyze_visualize`, `03_launch_isaac_mappo` 노트북과 `README.md`
- 스크립트를 서브프로세스로 실행해 로그를 셀에 실시간 표시하고 `runs/active_exploration/notebook_logs/`에 저장,
  `metrics.jsonl` 기반 학습 곡선을 제자리 갱신(`notebooks/_nb_utils.py`)
- 검증: `nbformat` 유효성, 헬퍼 동작, 코드 셀 `DRY_RUN` 순차 실행. 실제 Jupyter 커널 실행과 학습 실행은 하지 않음
- 영향 경로: `notebooks/`

# v0.1.4

## 2026-09-21

### docs: define scripts directory roles (13:23)
- `scripts/README.md` 추가: 루트 `scripts/`(프로젝트 전역, 현재 비어 있음)와 `isaac_marl/scripts/`(isaac_marl 전용)의 역할 구분
- 영향 경로: `scripts/`

# v0.1.5

## 2026-09-21

### docs: add naming convention spec (13:23)
- `docs/NAMING_CONVENTION.md` 추가: `<NNN>_<CATEGORY>_<DESCRIPTION>.md`, 허용 카테고리 8종, `docs/` 전체 단일 순번(다음 015)
- 예외 명시: 고정 이름 문서, `docs/agents/`, `audits/`·`bundles/`, 에이전트 작업 로그(`TASK-*`는 `AGENTS.md` 규칙)
- 영향 경로: `docs/NAMING_CONVENTION.md`

# v0.1.6

## 2026-09-21

### docs: add VERSION.md (13:24)
- `docs/VERSION.md` 생성. v0.1.0~v0.1.5는 `git log` 커밋 시각으로 소급 기록
- 영향 경로: `docs/VERSION.md`

# v0.1.7

## 2026-09-21

### docs: refresh README (13:26)
- `README.md`에 저장소 구조 트리(`deploy/` 반영), `Notebooks`, `Scripts`, `Documentation` 절 추가
- `docs/VERSION.md`, `docs/NAMING_CONVENTION.md`, `docs/QUICKSTART.md`, `GUIDE.md`, `deploy/README.md` 링크 추가
- 기존 알고리즘·CLI 설명은 그대로 유지
- 영향 경로: `README.md`, `docs/VERSION.md`

# v0.1.8

## 2026-09-21

### feat: prepare 01 notebook for training (13:54)
- `01_train_2d_ippo.ipynb` 학습 준비 흐름 추가: 환경 점검(`nb.preflight()`) → 설정(`SMOKE` 스위치) → 체크포인트 보호 → 실행.
  기본 `DRY_RUN = True`라서 전체를 실행해도 학습이 시작되지 않는다
- `notebooks/_nb_utils.py`에 `preflight`(패키지, GPU 여유, `PPOConfig` 기본값, 기존 산출물), `backup_checkpoints` 추가.
  `train.py`가 체크포인트를 고정 이름으로 덮어쓰고 기본 `total_updates`가 50000이라는 점을 노트북에서 드러낸다
- 01·02번 노트북 커널을 `maslam-2d`(`.venvs` 환경)로 지정. `ipykernel`을 `.venvs`에 설치하고 커널을 등록(git 추적 밖)
- 디스크 폴더명 `Deploy` → `deploy` 반영 완료(v0.1.1의 알려진 한계 해소). 핸들을 잡고 있던 `cloudcode_cli`가 감시하는
  `deploy/src_overlay/m-explore-noetic`만 잠시 옮겼다가 되돌렸고 파일 43개는 이름·크기가 그대로다
- 검증: 실제 Jupyter 커널에서 01번 코드 셀 전체 실행, 실시간 스트리밍 도착 시각, 곡선 제자리 갱신, 백업 복사(임시 폴더).
  학습은 실행하지 않았다
- 영향 경로: `notebooks/`, `docs/VERSION.md`

# v0.1.9

## 2026-09-21

### docs: move work-summary to docs/legacy (14:10)
- `docs/work-summary.md` → `docs/legacy/work-summary.md` (사용자가 수행한 이동을 반영)
- 이동된 문서 안의 상대 링크 4개를 한 단계 깊어진 경로(`../../`)로 수정
- 경로 참조 갱신: `README.md` 구조 트리, `docs/NAMING_CONVENTION.md` 예외표(`docs/legacy/**` 항목), `isaac_marl/tools/agent_snapshot.py`의 추적 파일 목록
- 이력 기록(`docs/agents/snapshots/`, v0.1.1 항목)의 옛 경로는 그대로 둔다
- 영향 경로: `docs/legacy/`, `README.md`, `docs/NAMING_CONVENTION.md`, `isaac_marl/tools/agent_snapshot.py`, `docs/VERSION.md`

# v0.2.0

## 2026-09-21

### feat: import USD assets (14:13)
- 마일스톤 시작: 대규모 다중에이전트(1~128) 확장과 계층형 제어/경로계획 프레임워크(v0.2.x). 이 항목부터 minor 버전을 올린다
- `C:\Users\kylhs\Downloads\usd\usd` 의 USD 23개 파일(60.6 MB)을 `isaac_marl/assets/usd/`로 복사. 원본과 복사본의 sha256이 파일마다 일치함을 확인
- 재배포 허용 여부를 확인하지 못해 바이너리는 `.gitignore`로 추적 제외하고 `README.md`(출처, 내용, 사용법)와 `SHA256SUMS.txt`만 추적한다(`environment/`와 같은 방침)
- `isaac_marl/assets/README.md`에 로컬 복사본 안내 추가. Isaac Lab에서 열어 확인하지는 않았고 `WHEEL_JOINTS`·라이다 `prim_path` 검증은 남아 있다
- 영향 경로: `isaac_marl/assets/usd/`, `isaac_marl/assets/README.md`, `.gitignore`, `docs/VERSION.md`

# v0.2.1

## 2026-09-21

### docs: add large-scale env and hierarchical stack specs (14:24)
- `docs/015_SPEC_LARGE_SCALE_ENV.md`: 1~128대, 250x150(5x5 타일) 맵과 이음매 통로·연결성, local 관측(크롭)과 KNN, 장애 주입, 통신·릴레이, 보상 v2, 성능 방안, 검증 계획, 알려진 한계
- `docs/016_SPEC_HIERARCHICAL_STACK.md`: 전역·지역 플래너, CBF 안전 필터, 제어기 10종의 인터페이스와 모듈별 수용 기준, 키네마틱 실행 백엔드
- 호환 규칙: 기본 인자의 환경은 기존과 동일하게 동작하며 새 기능은 전부 옵트인
- 영향 경로: `docs/015_SPEC_LARGE_SCALE_ENV.md`, `docs/016_SPEC_HIERARCHICAL_STACK.md`, `docs/VERSION.md`

# v0.2.2

## 2026-09-21

### feat: add planner, controller and safety interfaces (14:24)
- `planners/`(공용 타입 `Costmap`·`Path`·`Obstacles`·`RobotLimits`, 전역·지역 기본 인터페이스, 레지스트리), `controllers/`(`BaseController`, 트위스트 플랜트 `PlanarBody`, 레지스트리), `safety/`(`BaseSafetyFilter`), `sim2d/` 패키지 뼈대
- `planners/global`은 파이썬 예약어 때문에 `import planners.global`이 불가능하다. 디렉토리는 그대로 두고 `get_global_planner`와 별칭 `planners.global_planners`로 접근한다(테스트로 고정)
- 기존 `env.py` 동작의 골든 기록 `tests/data/legacy_env_golden.npz`(6개 설정 x 시드 3개, 재실행 결정적 확인)와 생성 스크립트 `tests/tools/make_legacy_golden.py`
- `requirements.txt`에 코드가 임포트하는 `numba` 추가, `requirements-dev.txt` 신설(pytest, ipykernel)
- 검증: `tests/test_skeleton.py` 9 통과(구현 전이라 계획기·제어기 등록 10건은 건너뜀)
- 영향 경로: `planners/`, `controllers/`, `safety/`, `sim2d/`, `tests/`, `requirements*.txt`, `docs/VERSION.md`

# v0.2.3

## 2026-09-21

### docs: move GUIDE to docs and refresh it (14:36)
- `GUIDE.md` → `docs/GUIDE.md`(파일명은 대문자 유지)로 이동하고 2026-09-21 기준으로 다시 썼다. 초판(2026-09-05)의 "`env_isaaclab` 없음", "Isaac Lab 미설치" 등 낡은 서술을 `LOCAL_ENV_REPORT.md`와 이번에 확인한 사실로 바로잡았다
- 명령 목록은 `QUICKSTART.md`에 위임해 이 문서는 서브시스템별 가능 여부, 머신 사양, 파이썬 환경 두 개, 작업 위치, 이 머신의 함정(`CUDA_VISIBLE_DEVICES=-1` 크래시, GPU 점유, IDE 폴더 감시로 인한 이름 변경 거부 등), 이력만 다룬다
- `README.md`(구조 트리, 문서 표)와 `docs/NAMING_CONVENTION.md`(고정 이름 문서 목록)의 경로 참조 갱신
- 영향 경로: `docs/GUIDE.md`, `README.md`, `docs/NAMING_CONVENTION.md`, `docs/VERSION.md`

# v0.2.4

## 2026-09-21

### docs: keep root scripts in place and record why (14:51)
- 루트 `env.py`, `model.py`, `train.py`, `visualize_episode.py`, `analyze_logs.py`를 `scripts/`로 옮기는 안을 독립 감사 두 건으로 검토해 **옮기지 않기로 결정**. 근거를 `scripts/README.md`에 기록(라이브러리와 진입점 분류, 참조 약 27개 파일·150줄, 노트북 3개 실패, 부트스트랩 필요, 산출물 오배치 위험, `env.py` 대폭 수정과의 충돌)
- 분리가 꼭 필요해지면 라이브러리는 패키지로, 진입점은 `scripts/`로 옮기는 D안을 통합 종료 후 이름 변경 전용 커밋으로 진행한다는 조건을 남김
- `scripts/`에 새로 두는 스크립트는 저장소 루트를 `sys.path`에 넣는 부트스트랩이 필요하다는 규칙 추가
- 동결 오라클 `tests/legacy_env_reference.py`(기존 `env.py`의 복사본, 동등성 테스트 기준)를 추가하고, `tests/tools/make_legacy_golden.py`의 기본 입력을 재작성될 `env.py`가 아니라 이 오라클로 변경(순환 검증 방지)
- 영향 경로: `scripts/README.md`, `tests/legacy_env_reference.py`, `tests/tools/make_legacy_golden.py`, `docs/VERSION.md`

# v0.2.5

## 2026-09-22

### docs: move large-scale docs to docs/large_scale (08:28)
- `docs/015_SPEC_LARGE_SCALE_ENV.md`, `docs/016_SPEC_HIERARCHICAL_STACK.md`를 `docs/large_scale/SPEC_LARGE_SCALE_ENV.md`, `SPEC_HIERARCHICAL_STACK.md`로 옮기고 번호를 없앴다(`git mv`). 코드·테스트·노트북·README의 참조를 모두 갱신
- 새 문서: `REPORT_RELATED_WORK.md`(아카이브에서 원문으로 확인한 문헌과 미확인을 구분, 내려받을 후보 목록), `REPORT_SCALE_BENCHMARK.md`(수치는 지도가 250x150이던 때의 값이며 재측정이 필요하다고 명시), `README.md`(색인)
- 명세 3절 갱신: 이웃한 타일이 테두리 벽 한 겹을 공유(5x5 타일 = 246x146), 세로 벽마다 통로 2개·가로 벽마다 통로 3개, 통로 배치 `door_layout` = `even`(균등 간격, 모든 이음매 동일, 기본) / `random`
- `NAMING_CONVENTION.md`에 `docs/large_scale/**` 예외 행 추가(순번 없음, `docs/` 순번 카운터에 넣지 않음). `QUICKSTART.md`에 2.4절(대규모 설정, 스모크 명령은 실제 실행으로 확인), `GUIDE.md` 링크 갱신
- 영향 경로: `docs/`

# v0.2.6

## 2026-09-22

### feat: add map builder, fields, kernels, fault and comm models (08:28)
- `sim2d/maps.py`: 이웃한 타일이 테두리 벽을 공유하는 타일링(`tiled_shape`, 5x5 = 246x146), 세로 벽 통로 2개·가로 벽 통로 3개(폭 2칸), `door_layout` even(균등 간격, 모든 이음매 동일)/random, 연결성 보정, `verify_map`, `door_mask`
- `sim2d/fields.py`(배치 A*, 필드 캐시, 프런티어 흐름장), `sim2d/kernels.py`(이동 충돌 해결 `resolve_moves`와 사유 코드, 정보이득, 라이다, 로컬 관측, 지도 관측), `sim2d/knn.py`, `sim2d/ids.py`(`agent_001`..`agent_128`)
- `sim2d/faults.py`(ACTIVE / ACTUATOR_FAILED / SHUTDOWN 상태 사다리, 확률·일정·충돌 기반 고장), `sim2d/comm.py`(통신 그래프와 지표)
- 테스트 554개: `test_maps`, `test_fields`, `test_kernels`, `test_faults`, `test_comm_knn`
- 영향 경로: `sim2d/`, `tests/`

# v0.2.7

## 2026-09-22

### feat: add global and local planners (08:28)
- 전역 계획기 6종: A*, Dijkstra, 흐름장(Flow Field), RRT, RRT*, CBS (`planners/global/`). 레지스트리 이름으로만 임포트
- 지역 계획기 4종: DWA, TEB, APF, ORCA(선택적 NH-ORCA 변형) (`planners/local/`)
- 알려진 한계는 각 모듈 docstring과 테스트에 명시: DWA는 국소 최소에서 멈출 수 있고, ORCA는 밀집 군중에서 겹침이 남는다
- 테스트 417개: `test_global_planners_a/b`, `test_local_planners_a`, `test_local_orca`
- 영향 경로: `planners/`, `tests/`

# v0.2.8

## 2026-09-22

### feat: add controllers and the CBF safety filter (08:28)
- 제어기 10종: PID, LQR, SMC, MRAC, MPC, WBC, DOB, DRL(해석적 초기화), GP 보정, Diffusion (`controllers/`), 공용 QP 도구 `qp_utils.py`
- `safety/cbf.py`: 제어 장벽 함수 기반 QP 안전 필터(로봇 쌍과 정적 셀 제약, 실패 시 제동 대체)
- 알려진 한계는 docstring과 테스트에 명시: DOB는 이득 불일치에서 불안정해질 수 있고, DRL 초기화는 90 % 상자 밖에서 정확하지 않으며, CBF의 정적 셀은 원형 근사다
- 테스트 346개: `test_controllers_classical/modern/ai`, `test_safety_cbf`
- 영향 경로: `controllers/`, `safety/`, `tests/`

# v0.2.9

## 2026-09-22

### feat: integrate the large-scale environment, kinematic backend, model and trainer (08:28)
- `env.py`: 에이전트 1~128대와 ID, 5x5 타일 지도, 로컬 관측(크롭)·KNN·보조 벡터, 장애 상태와 통신 그래프, 보상 v2, 배치 계산 커널, 실행 백엔드 선택(`grid` / `kinematic`)
- `sim2d/presets.py`(보상·장애·통신 프리셋과 덮어쓰기), `sim2d/execution.py`(키네마틱 실행기: 전역 계획 → ORCA → CBF → 제어기 → 플랜트)
- `model.py`: `aux_dim` 입력. `aux_dim=0`이면 기존 모델과 파라미터 이름·순서·초기값이 같고 기존 체크포인트가 그대로 로드된다. `train.py`: 대규모 옵션과 메모리 가드(map 관측 롤아웃 8 GiB 초과 거부), 비활성 에이전트를 PPO 손실에서 제외
- `scripts/bench_env_fps.py`(처리량 벤치마크). 벤치마크 재측정과 전체 감사는 아직 실행하지 않았다
- 하위 호환: 기본 인자 환경이 동결 오라클 기록(`tests/data/legacy_env_golden.npz`)과 관측·마스크 바이트 단위로 같고 보상은 atol 1e-5 안에서 같다
- 알려진 결함은 `tests/test_spawn_safety.py`의 xfail(strict)로 추적: 알 수 없는 `spawn_mode`가 조용히 random으로 처리됨, 자유 셀보다 많은 clustered 에이전트, 고립 영역 스폰 검사 없음, 짝수 타일에서 clustered가 여러 타일로 갈라짐
- 테스트 966개: `test_env_*`, `test_execution`, `test_stack_integration`, `test_presets`, `test_model_aux`, `test_train_loop`, `test_spawn_safety`, `test_bench_script`
- 영향 경로: `env.py`, `model.py`, `train.py`, `sim2d/`, `scripts/bench_env_fps.py`, `tests/`

# v0.2.10

## 2026-09-22

### feat: notebook 01 with map, agent, planner and controller previews (08:28)
- `notebooks/01_train_2d_ippo.ipynb`: 설정(에이전트 수·프리셋·관측·장애·통신·보상·계획법·제어기) → 지도 로딩 그림 → 에이전트 배치 그림(에이전트마다 다른 색과 번호) → 계획법·제어기 미리보기 → 벤치마크 → 체크포인트 백업과 2 update 스모크 → 학습. 모든 코드 셀에 한국어 주석, 기본 `DRY_RUN = True`
- `scripts/nb_utils.py`(`notebooks/_nb_utils.py`에서 이동: 실시간 출력, 학습 곡선, 환경 점검, 체크포인트 백업, 커널 코드 변경 경고), `scripts/nb_settings.py`(`TrainSettings`: 검증·메모리 추정·`train.py` 명령줄 생성·프리셋 `legacy_4`, `large_4/16/64/128`, `resilient_128`), `scripts/viz_scene.py`(지도·에이전트·계획법·제어기 그림)
- 통로는 자유 공간과 같은 색으로 그린다(주황 강조와 타일 경계선은 옵션). 코드를 고친 뒤 커널을 재시작하지 않으면 경고한다
- 검증: 실제 Jupyter 커널(`env_2dsimul`)에서 코드 셀 전체를 실행, 스모크(2 update, CPU)와 소형 벤치를 실행, 체크포인트 백업 후 복원 해시 일치 확인. 스모크보다 긴 학습과 GPU 학습은 실행하지 않았다
- conda 환경 `env_2dsimul`(Python 3.11, torch 2.13+cu126)을 만들고 `.venvs`와 같은 결과를 확인. `notebooks/README.md`, `scripts/README.md` 갱신
- 테스트 109개: `test_nb_utils`, `test_notebook_train_settings`, `test_viz_scene`
- 영향 경로: `notebooks/`, `scripts/`, `tests/`

# v0.2.11

## 2026-09-22

### feat: add relay role assignment as an extension point for future quantum mesh policies (17:20)
- `sim2d/relay_policy.py` 신설: `AgentRole`(NORMAL/RELAY), `RelayAssignmentPolicy` 인터페이스, `NoOpRelayPolicy`(기본, 추가 배정 없음), `GreedyCDSPolicy`(연결 지배 집합 기반 릴레이 선정)
- `env.py`에 `relay_policy` 생성자 인자 추가. `None`(기본값)이면 기존 동작과 바이트 단위로 같다. 설정 시에만 `info["agent_role"]` 제공
- 이번 단계는 관측 전용이다 — 마스크·보상·행동에는 아직 반영하지 않는다(보상 반영은 v0.2.21)
- 영향 경로: `sim2d/relay_policy.py`, `env.py`, `tests/`

# v0.2.12

## 2026-09-22

### fix: plot the real A* corridor between decision steps instead of a straight line (17:21)
- `visualize_episode.py`가 에이전트의 결정 지점 사이를 직선으로 그리던 것을, 실제로 이동한 A* 경로를 재구성해 그리도록 수정
- 영향 경로: `visualize_episode.py`

# v0.2.13

## 2026-09-22

### docs: add literature review for reward design, cooperation credit, fault tolerance and evaluation methodology (17:21)
- `docs/large_scale/REPORT_RELATED_WORK_REWARD_DESIGN.md`, `REPORT_RELATED_WORK_COOPERATION_CREDIT.md`, `REPORT_RELATED_WORK_FAULT_TOLERANCE.md`, `REPORT_RELATED_WORK_EVALUATION_METHODOLOGY.md` 신설 — `archive/papers/` 원문으로 확인한 인용만 포함하고, 확인 못한 주장은 미확인으로 표시
- 이후 진행한 보상 스케일링·RELAY 협업 보너스 설계(v0.2.17, v0.2.21)의 문헌적 근거
- 영향 경로: `docs/large_scale/`

# v0.2.14

## 2026-09-29

### docs: reorganize numbered docs into category subfolders (00:35)
- `docs/research/`의 번호 매긴 문서들을 카테고리별 하위 폴더로 재배치
- 영향 경로: `docs/research/`

# v0.2.15

## 2026-09-29

### fix: rebuild the eval env/model with train.py's own config-driven builders (00:35)
- `visualize_episode.py`가 자체적으로 환경·모델을 새로 만들던 것을, `train.py`의 `make_env`/`build_model`을 그대로 재사용하도록 수정. 그전에는 기본값이 아닌 설정(맵 타일링, 관측 모드, aux)으로 학습한 체크포인트를 평가하면 조용히 잘못된 환경에서 평가되고 있었다
- 영향 경로: `visualize_episode.py`

# v0.2.16

## 2026-09-29

### feat: add opt-in time-hazard and collision-wear fault dynamics (00:36)
- `FaultConfig`에 `hazard_growth`(에피소드 진행에 따라 고장 확률이 선형 증가)와 `wear_enabled`/`wear_per_wall_hit`/`wear_per_agent_hit`/`wear_actuator_threshold`/`wear_shutdown_threshold`(충돌 누적 마모가 ACTIVE→ACTUATOR_FAILED→SHUTDOWN을 승격시킴) 추가
- 둘 다 기본값이 꺼짐/0이라 옵트인 전에는 기존 동작과 바이트 단위로 같다
- 영향 경로: `sim2d/faults.py`, `tests/`

# v0.2.17

## 2026-09-29

### feat: add opt-in team-reward scaling by agent count (00:36)
- `RewardConfig.team_scaling_mode`("none"/"inv_n"/"inv_sqrt_n")와 `team_scaling_terms`(`TEAM_SCALING_ELIGIBLE_TERMS` = success_bonus/frontier_utility_coef/progress_coef/social_margin_bonus의 부분집합) 추가
- 브레인스토밍 1번 대응: 일부 보상 항의 팀 전체 합계가 에이전트 수(N)에 그대로 비례해 불어나는 문제 — 과제 자체는 에이전트가 많을수록 구조적으로 쉬워지는데도
- 기본값 `team_scaling_mode="none"`은 기존 동작과 바이트 단위로 같음(`tests/test_env_legacy_equivalence.py` 23/23 재확인)
- 영향 경로: `env.py`, `tests/`

# v0.2.18

## 2026-09-29

### docs: concretize Stage 2/3 comparison and ablation specs (00:37)
- `SPEC_EPISODE_COMPARISON_FRAMEWORK.md`, `SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md` 초판(이후 독립 검토로 방법론이 크게 정정됨, v0.2.27/28 참고)
- 영향 경로: `docs/large_scale/`

# v0.2.19

## 2026-09-29

### docs: document fault dynamics; flesh out analysis and isaac-launch notebooks (00:37)
- 장애 원인 동역학(v0.2.16) 문서화, `02_analyze_visualize.ipynb`·`03_launch_isaac_mappo.ipynb` 보강
- 영향 경로: `docs/`, `notebooks/`

# v0.2.20

## 2026-09-29

### feat: ground V_MAX/W_MAX, wheel geometry and RobotLimits in real LoCoBot specs (00:38)
- `deploy/marl/marl_explore/config.py`: `V_MAX[LOCOBOT]` 0.30 → 0.460 m/s(Create3 실측 최고속도, 기존 값은 의도적 안전마진), `W_MAX[LOCOBOT]`은 트랙 폭 기반 차동구동 기하 역산값으로 재계산
- `isaac_marl` `robots.py`: `WHEEL_RADIUS`/`WHEEL_BASE`를 Interbotix 공식 URDF 값으로 교체
- 루트 2D 시뮬: 새 옵트인 `RobotLimits` 오버라이드 경로(`REALISTIC_LOCOBOT_LIMITS`, "1칸=1미터" 전제) 추가 — 기본 `RobotLimits()`는 그대로, 아직 어떤 학습에도 쓰이지 않음
- 영향 경로: `deploy/marl/marl_explore/config.py`, `isaac_marl/isaac_marl/tasks/active_slam_lowlevel/robots.py`, `train.py`, `scripts/nb_settings.py`, `docs/large_scale/`

# v0.2.21

## 2026-09-29

### feat: add a functional cost for the RELAY role (Stage 1b P0-P3) (00:58)
- `RewardConfig.relay_bonus_coef`(정책이 배정한 RELAY 역할 에이전트에게 매 결정마다 더하는 고정 보너스)와 `relay_exploration_scale`(RELAY 역할 에이전트의 `frontier_utility_coef`/`individual_discovery_coef`에 곱하는 배율) 추가. 둘 다 기본값이 무동작(0.0/1.0)
- v0.2.11에서 관측 전용이던 RELAY 역할(`sim2d/relay_policy.py`)이 이제 실제로 보상에 반영된다
- 영향 경로: `env.py`, `tests/`

# v0.2.22

## 2026-09-29

### feat: add the RELAY-assignment diversity pre-check (P4) (01:02)
- `scripts/check_relay_assignment.py`: mesh 통신 반경에서 `GreedyCDSPolicy`가 항상 같은 로봇만 고르는 식으로 퇴화하지 않는지 확인(10 에피소드, 로봇 4대 중 5가지 서로 다른 RELAY 조합) — "ideal" 통신 프리셋(완전 그래프)에서는 결정론적으로 항상 같은 로봇이 뽑히는 것과 대비
- 영향 경로: `scripts/check_relay_assignment.py`

# v0.2.23

## 2026-09-29

### feat: implement the multi-axis episode comparison framework (Stage 2) (01:15)
- `episode_runtime.py` 신설: `visualize_episode.py`의 matplotlib 비의존 순수 로직 12개 함수를 분리(헤드리스 스윕이 matplotlib을 불러오지 않도록)
- `scripts/compare_episodes.py` 신설: (에이전트 수 × 장애 프리셋 × 맵 크기) 그리드를 시드 여러 개로 완주시켜 `grid.json`/`episodes.jsonl`/`summary.json`/`summary.csv`를 기록
- 영향 경로: `episode_runtime.py`, `scripts/compare_episodes.py`, `visualize_episode.py`, `tests/`

# v0.2.24

## 2026-09-29

### feat: add the checkpoint-protected campaign runner (Stage 3 prereq) (01:18)
- `scripts/run_campaign.py` 신설: `train.py`가 `--run-name`과 무관하게 항상 고정 경로(`checkpoints/best_*.pth`/`last_*.pth`)에 저장해, 여러 설정을 연달아 돌리면 앞 런의 결과를 보호되기도 전에 덮어쓰는 문제를 막는다. `run_one()`이 실행 전 백업 → 실행 → `checkpoints/campaign/<run_name>_<git커밋>/`로 복사 + sha256 검증까지 마친 뒤에야 다음 런으로 넘어간다
- 영향 경로: `scripts/run_campaign.py`, `tests/`

# v0.2.25

## 2026-09-29

### docs: record the Stage 1a pilot result; add the screening grid config (01:40)
- `docs/large_scale/campaign_stage1a_grid.json`: C0/C0b/C1/C2/C3/C4 × 시드{7,13,29} 18런 스크리닝 그리드
- 영향 경로: `docs/large_scale/`

# v0.2.26

## 2026-09-29

### docs: record Stage 1a Phase 1 screening results (18/18 runs) (05:14)
- 18런 스크리닝 캠페인 완주, 최초 결과 해석 기록(이후 잘못된 비교 절차를 썼던 것으로 드러나 v0.2.28에서 정정)
- 영향 경로: `docs/large_scale/`, `results/campaign/`

# v0.2.27

## 2026-09-29

### fix: address findings from an independent review of the Stage 0-3 work (10:03)
- Stage 0~3 작업 전체를 코드/통계 검토 2건과 문서 정합성 검토 1건으로 교차 검증
- `compare_episodes.py`의 버그 2개 수정: `total_collisions`가 마지막 스텝의 `info`만 읽던 것을 매 스텝 누적하도록, 에이전트 상태를 `env.step()` 전이 아니라 후에 세도록
- `run_campaign.py`의 버그 2개 수정: `total_updates < eval_interval`일 때 이전 런의 낡은 "best" 체크포인트를 그대로 보호 경로에 잘못 복사할 수 있던 것을 mtime 검사로 차단, 같은 `run_name`을 재사용하면 이미 보호된 체크포인트를 조용히 덮어쓸 수 있던 것을 차단
- 영향 경로: `scripts/compare_episodes.py`, `scripts/run_campaign.py`, `env.py`, `tests/`

# v0.2.28

## 2026-09-29

### docs: correct staleness and methodology found in an independent review (10:04)
- v0.2.26의 결론("커버리지는 사실상 변화 없다")이 틀렸음을 확인 — 사전등록한 절차(시드별 짝지은 Δ, update 375·400 평균, 표본표준편차)를 쓰지 않고 update 400 시점의 독립적인 조건별 평균만 비교한 탓이었다. 올바른 절차로 재계산하면 5개 비-기준 조건 전부가 C0보다 일관된 방향으로 낫다 — 다만 효과 크기가 로그 정밀도 수준이라 시사적일 뿐 확정적이지 않다고 명시하고, 승격 판단은 보류했다
- 같은 감사가 찾은 다른 문서 7개의 오래된 서술도 함께 정정
- 영향 경로: `docs/large_scale/`

# v0.2.29

## 2026-09-29

### feat: add cross-N team-sum diagnostics for reward scaling (10:45)
- `env.py`에 옵트인 `track_scaling_terms` 계측 추가(기본 꺼짐, 기존 동작과 바이트 단위로 같음) — `info["scaling_term_sums"]`로 `TEAM_SCALING_ELIGIBLE_TERMS` 각 항목의 팀 전체(이미 스케일 적용된) 합계를 스텝마다 보고
- `compare_episodes.py`가 이를 에피소드 누적/스텝당 정규화 두 형태로 기록
- 실제 진단(C3 대 C0, N=4→16 제로샷)에서 `success_bonus`는 에피소드 총합 기준 정확히 불변, `frontier_utility_coef`/`progress_coef`는 스텝당으로 정규화해야만 근사 불변임을 확인(에피소드 길이 자체가 N에 따라 줄어들어 단순 에피소드 총합 비교는 착시를 만든다)
- 영향 경로: `env.py`, `scripts/compare_episodes.py`, `tests/`, `docs/large_scale/`

# v0.2.30

## 2026-09-29

### docs: record Phase 1 promotion decision, prepare Phase 2 grid (14:16)
- 사전등록한 기계적 규칙(전 조건이 승격 조건을 만족하면 짝지은 Δ 평균이 가장 큰 조건 1개만 승격)을 적용해 C3(inv_n 팀 스케일링을 4개 대상 항 전부에 적용)를 승격
- `campaign_stage2_pilot_grid.json`(1200-update 스케줄 재확인 파일럿 1런), `campaign_stage2_confirm_grid.json`(C0 대 C3 × 새 시드 5개 × 1200-update 확인 캠페인 10런) 준비
- 영향 경로: `docs/large_scale/`

# v0.2.31

## 2026-09-29

### feat: manage all training from 01_train_2d_ippo.ipynb, not a background shell (14:40)
- `nb_utils.start_training()`과 `run_campaign.run_grid()`(`main()`의 반복문에서 분리, 중단 후 재실행 시 이미 끝난 런을 건너뛰는 `skip_existing` 포함) 추가 — 노트북의 단일 런(12절)과 새 그리드/캠페인 절(14절) 모두 실시간 로그·학습 곡선을 같은 방식으로 내고, 학습 시작 지점이 각각 한 줄이라 주석 처리로 쉽게 끌 수 있다
- 이전에 백그라운드 셸로 캠페인 러너를 띄웠던 방식을 대체한다
- 영향 경로: `scripts/nb_utils.py`, `scripts/run_campaign.py`, `notebooks/01_train_2d_ippo.ipynb`, `notebooks/README.md`, `tests/`

# v0.2.32

## 2026-09-30

### feat: unattended large_64 training queue, per-model outputs folder in notebook 02 (01:40)
- `scripts/run_queue.py` 신설: JSON 큐를 `run_campaign.run_one()`으로 하나씩 돌리고 끝날 때마다 `archive_run.archive_run()`으로 `model/<run>_<커밋>/`에 보관(불변 보호 사본에서 복사). 매 run 전 큐 파일 재읽기, 보관된 run 건너뛰기(커밋 무관), 보호만 되고 보관이 안 된 run은 재학습 없이 보관, 실패 1회 재시도 후 다음 항목, `STOP` 파일로 정지, 다른 작업(프로세스·잠금 폴더) 종료 대기, GPU 여유 메모리 대기, Windows 절전 방지
- `docs/large_scale/campaign_large64_queue.json`: large64 C0/C3/shutdown/mesh + large16 C0(seed 7, 2000 update). 작업 스케줄러로 예약, FGA Gate A 큐 종료 후 시작(보고서 006)
- `archive_run.archive_run()`에 `checkpoints_dir` 인자 추가(기본은 기존대로 `checkpoints/` 별칭)
- `notebooks/02_analyze_visualize.ipynb`: `MODEL_LABEL` 한 줄로 run·로그 경로를 manifest에서 파생, 모든 그림·표를 `outputs/<학습시작일시>_<WxH>_<N>agents[_<run>]/{training,episode,agents,compare_grid}/`에 저장, 결과가 있으면 다시 만들지 않고 표시(`REGENERATE`), 에피소드 재생은 커버리지 정체까지·CPU 기본, 에이전트별 비교 표(4.5) 추가, 64대에서도 그림이 읽히게 처리, 그리드 스윕은 `RUN_COMPARE_GRID=True`일 때만
- `visualize_episode.py`: 지도 눈금을 지도 크기에 맞춰 12개 이하 정수 칸으로(246x146에서 라벨이 겹치던 문제), 16대 초과면 에이전트별 범례 생략
- `analyze_logs.py`: 이동평균이 양 끝을 0으로 채워 학습 곡선의 처음·끝 3점이 0쪽으로 끌려가던 버그 수정(끝난 run이 마지막 update에 무너진 것처럼 보였다)
- 보고서 004의 최고 평가 커버리지 update 번호 정정(825→800, 표 전체가 25씩 밀려 있었음), 결정론적 재현 확인 추가. 보고서 006(큐 계획) 신설
- `.gitignore`에 `outputs/` 추가, `requirements.txt`에 `psutil` 추가
- 영향 경로: `scripts/run_queue.py`, `scripts/archive_run.py`, `analyze_logs.py`, `visualize_episode.py`, `notebooks/02_analyze_visualize.ipynb`, `docs/large_scale/`, `docs/research/report/`, `docs/QUICKSTART.md`, `tests/`, `.gitignore`, `requirements.txt`

# v0.2.33

## 2026-09-30

### feat: logs/·model/·outputs/에서 학습 run 하나를 같은 이름으로 저장 (10:25)
- `run_naming.py` 신설: `<YYYYMMDD>_<HHMMSS>_<W>x<H>_<N>agents[_<run 이름>]`(학습 시작 시각이 맨 앞 → 이름순 = 학습 순서, `train.py` 기본 run 이름 `masked_ippo_frontier`는 생략)을 한 곳에 정의
- `train.py`: `logs/<run>_<ts>.log` 대신 `logs/<이름>/train.log`에 쓴다(`runs/<run>_<ts>/`는 그대로)
- `scripts/archive_run.py`: `model/<label>_<커밋>/` 대신 `model/<이름>/`(`--label`은 manifest에 남는 메모), 로그는 새 위치를 먼저 찾고 옛 위치도 찾는다
- `scripts/run_queue.py`: 보관 여부를 폴더 이름이 아니라 manifest의 run 이름으로 판정, run의 표준 출력 캡처를 `logs/<이름>/stdout.log`로 옮김
- `notebooks/02_analyze_visualize.ipynb`: `outputs/<이름>/`이 모델 폴더와 같은 이름(`MODEL_LABEL`을 그대로 씀)
- `analyze_logs.py`: 기본 입력을 `runs/`만으로(`logs/`는 같은 로그의 사본이라 두 번 세지 않도록), `train.log`의 run 이름은 부모 폴더 이름
- 기존 산출물 이동(코드 밖, 한 번): `logs/*.log` 30개 → `logs/<이름>/train.log`, `model/` 3개, 큐 폴더 → `logs/20260930_010643_queue_large64`, manifest·`run_info.json`의 경로 갱신. `logs/skrl/`(Isaac skrl 로그), `outputs/2026-09-17/`(Hydra 로그), `outputs/analyze_visualize/`(수동 보관 폴더)는 이 파이프라인 산출물이 아니라 그대로 둠
- 영향 경로: `run_naming.py`, `train.py`, `analyze_logs.py`, `scripts/archive_run.py`, `scripts/run_queue.py`, `scripts/nb_utils.py`, `notebooks/02_analyze_visualize.ipynb`, `README.md`, `notebooks/README.md`, `docs/QUICKSTART.md`, `docs/research/report/`, `tests/`

# v0.2.34

## 2026-09-30

### feat(viz): per-agent reward/discovery replay data and new agent-behaviour views in notebook 02 (10:57)
- `visualize_episode.py`: 에피소드 시작 전 상태 `initial_map.png`(스폰 위치 + 첫 라이다 스캔), 재생 끝의 팀 지도 `known_map_final.npy` 저장. `trajectory.csv`에 에이전트별 스텝 보상(`agent<i>_reward`), 새로 밝힌 칸 몫(`agent<i>_discovered`, 환경의 `discovery_share` -- 같이 본 칸은 1/c, 합 = `new_free + new_obstacles`), 이동한 마이크로스텝(`agent<i>_moved`), 상태(`agent<i>_status`) 추가. 값은 env.py를 고치지 않고 `DecisionProbe`가 이 env 인스턴스의 `_execute_decision` 결과에서 읽는다(합이 환경 보고값과 같음을 테스트로 고정). `summary.json`에 `num_agents`, `initial_coverage`, `initial_positions`
- `notebooks/02_analyze_visualize.ipynb`: 모든 주요 코드 블록에 세부 절(0.1~6.3) 추가. 3절: `CHECKPOINT_KIND`(best/last)·`SEED` 선택(결과는 `episode_last/`, `episode_seed<n>/` 등으로 따로 저장), 3.3 시작 전 상태(그림 + 스폰 간격), 3.4 재생 결과 표시를 실행 셀과 분리. 4절 신규: 4.5 에이전트별 보상 곡선(누적 + 스텝별 히트맵), 4.6 에이전트별 탐색 영역 곡선(누적 + 팀 발견량 쌓기), 4.7 기여도 분포(정렬 막대·로렌츠 곡선·지니), 4.8 방문 밀도 지도와 정지·왕복(A-B-A) 비율, 4.9 고장 타임라인, 4.10 비교 표에 보상·발견량·정지·왕복 열 추가. 16대 초과면 그림이 읽히도록 선 요약·정수 눈금·범례 생략
- 영향 경로: `visualize_episode.py`, `notebooks/02_analyze_visualize.ipynb`, `tests/test_visualize_episode.py`, `README.md`, `docs/QUICKSTART.md`

# v0.2.35

## 2026-09-30

### docs: large_64 C0 결과와 large_4 목표 왕복 분석 보고서 (12:55)
- `docs/research/report/007_LARGE64_C0_RESULT_AND_LARGE4_GOAL_DITHERING.md`: large_64 C0 학습 결과(커버리지 0.95를 처음부터 달성, 학습은 목표 도달 스텝·충돌을 개선, `best` 선택 기준 포화), large_4 정체의 직접 원인이 목표 왕복임을 에이전트별 발견량·왕복 비율로 확인
- `docs/research/report/006_…`: 7절 진행 기록에 C3 스냅샷 추가
- 영향 경로: `docs/research/report/`

# v0.2.36

## 2026-09-30

### chore: 로컬 작업 메모(docs/handoff/)를 추적에서 빼고 노트북 01 변경과 커밋 해시 대응표 반영 (14:54)
- 작업 브랜치를 `2d-simul-project` 하나로 정리. #2 병합 뒤(2026-09-21 이후) 커밋 전부의 메시지와 일부 문서·주석 문구를 다시 써서 그 커밋들의 해시가 바뀌었다(코드 동작은 그대로)
- `.gitignore`: `docs/handoff/`(로컬 작업 메모) 추가
- `notebooks/01_train_2d_ippo.ipynb`: 기본 프리셋 `large_64`, 13.1 핵심 로그 / 13.2 방금 학습한 모델로 에피소드 시뮬레이션 셀 추가, 14절 결과 확인 제목 정리. `DRY_RUN` 기본값은 `True` 그대로(전체 실행해도 학습이 시작되지 않음), 셀 출력은 커밋하지 않음
- `docs/research/report/006_…` 7절: 옛 해시와 현재 해시 대응표(로컬 manifest·체크포인트 폴더 이름에 남은 해시를 찾아가기 위함), C3 보관 재시도 예상
- `docs/research/report/004_…`, `007_…`, `docs/large_scale/SPEC_ABLATION_…`의 해시 언급 옆에 현재 해시 병기
- 영향 경로: `.gitignore`, `notebooks/01_train_2d_ippo.ipynb`, `docs/research/report/`, `docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md`, `docs/VERSION.md`

# v0.2.37

## 2026-09-30

### fix: 마모 고장 샘플 유지, 고장·통신 기록, 조건별 비교 평가, 큐 보관 해시 (17:43)
- `train.py`: `acting_mask`가 이동 중이나 뒤에 생기는 고장(충돌 고장 `collision`, 마모 `agent`/`wall`)의 결정을 학습 샘플에 남긴다. 이전에는 `collision`만 남기고 마모로 고장 난 로봇의 실행된 결정을 빼고 있었다(`POST_MOVE_FAULT_CAUSES`)
- `train.py`: 고장이나 통신이 켜진 run은 `runs/<run>/fault_metrics.jsonl`에 update마다 원인·종류별 고장 수, PPO 샘플 비율, 통신 성분 수를, 평가마다 에피소드당 고장 수·결과(성공/fleet_lost/시간 초과)·끝날 때 비활성 로봇 수·고장 상한 도달 에피소드 수를 남긴다. `train.log`에도 `Faults |`, `EvalFaults |` 줄로 남는다. `metrics.csv` 열과 고장이 없는 run의 출력은 그대로다. `evaluate()`는 반환값이 같고 `extra` 인자로만 추가 정보를 준다
- `scripts/compare_episodes.py`: `--conditions`(이름 붙은 `fault_json`/`comm_json` 조건). 셀의 고장 축을 명시적으로 정해, `fault_json`으로 학습한 체크포인트를 `none` 셀에서 평가해도 학습 때 고장이 켜지지 않는다. 기대 고장 수를 실제 에피소드 스텝과 `fault_json`을 반영한 확률로 계산하고, 확률 없는 고장(충돌·마모·주입)은 관측된 고장 수로 표본 부족을 판정한다. 에피소드별 통신 성분 수 기록
- `scripts/run_queue.py`: 학습 도중 HEAD가 바뀌어도 `run_one`이 실제로 만든 보호 폴더에서 보관한다(이전에는 시작 시점 해시로 폴더를 찾아 한 번 실패한 뒤 재시도로 보관됐다)
- `docs/large_scale/conditions_fault_screen.json`: 고장 조합 선별용 조건 12개(보고서 008 4.3)
- 영향 경로: `train.py`, `scripts/compare_episodes.py`, `scripts/run_queue.py`, `tests/test_train_loop.py`, `tests/test_compare_episodes.py`, `tests/test_run_queue.py`, `docs/GUIDE.md`, `docs/QUICKSTART.md`, `docs/large_scale/conditions_fault_screen.json`, `docs/VERSION.md`

# v0.2.38

## 2026-09-30

### fix: compare_episodes 조건 검증·기대 고장 수와 run_queue 보관 복구 보강 (19:48)
- `scripts/compare_episodes.py --conditions`
  - `comm_preset` 없이 `comm_json`만 준 조건은 조용히 무시되던 것을 오류로 바꿨다(`comm_preset`을 명시해야 한다).
  - 조건 이름은 비어 있지 않고 `[A-Za-z0-9_.+-]`만 쓸 수 있다. JSON의 중복 키(중첩 객체 포함)는 오류로 처리하고, `main()`에서
    그리드 셀 키가 모두 고유한지 확인한다.
  - 에피소드를 돌리기 전에 모든 (에이전트 수, 조건) 조합의 고장·통신 설정을 미리 만들어 본다(`validate_grid`). 스케줄 고장의 로봇
    index가 뒤쪽 셀의 대수를 넘는 경우처럼 스윕이 중간에 멈춰 `episodes.jsonl`만 부분적으로 남는 일을 막는다.
  - 인자가 `{`로 시작하면 인라인 JSON, 아니면 파일 경로로 본다(작업 폴더, 저장소 루트 순으로 찾고, 확장자 대소문자 무관, BOM 허용).
    없는 파일은 `--conditions file not found: ...`로 알린다. PowerShell 5.1은 인라인 JSON의 따옴표를 지우므로 파일을 쓰라고
    `--help`와 `docs/QUICKSTART.md`에 적었다.
  - 기대 고장 수가 `hazard_growth`를 반영한다: `sim2d/faults.py`의 스텝별 배율을 에피소드가 실제로 밟은 스텝만큼 합산한다
    (`expected_fault_events`). 확률 고장과 `collision_breakdown`·`wear_enabled`가 함께 켜진 조건은 기대 총합과 관측 총합 중 큰 쪽으로
    표본 부족을 판정한다. `docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md` 3.2.1도 이 규칙으로 고쳤다.
- `scripts/run_queue.py`, `scripts/run_campaign.py`(러너를 다시 시작해야 적용된다)
  - `run_one`은 체크포인트마다 `<최종 이름>.partial`에 복사해 원본과 해시를 맞춘 뒤 `os.replace`로 최종 이름을 붙이고, 두 파일이 다
    끝나면 보호 폴더에 `protected.json`(두 파일의 sha256)을 원자적으로 남긴다. 복사 도중 멈추면 최종 이름이 생기지 않는다.
    `archive_run.py`는 `.pth` 두 개와 `config.json`만 이름으로 복사하므로 `.partial`과 `protected.json`은 `model/`로 가지 않는다.
  - "학습·보호는 끝났지만 보관 안 됨" 확인을 커밋 해시와 무관하게 한다. `checkpoints/campaign/<이름>_<해시>` 중 보호가 완료된 폴더
    (`protected.json`이 있으면 해시 일치, 없으면 v0.2.38 이전 코드가 만든 폴더로 보고 `best`·`last`가 모두 있을 것)를, 그 폴더의 가장
    오래된 체크포인트보다 먼저 쓰인 `config.json`을 가진 가장 최근 `runs/<이름>_*`와 짝짓는다(`protected.json`에 기록된 학습 시작
    시각 `train_started_at`이 있으면 그 뒤에 쓰인 `config.json`만 인정해, 만든 run 폴더가 지워졌을 때 더 이른 같은 이름의 run과
    잘못 짝짓지 않는다. 마커가 없는 옛 폴더에는 이 확인이 없다). 짝이 있는 것 중 가장 최근 보호를 그
    run 폴더에서 보관하므로, 나중 시도가 `config.json`만 남기고 멈췄어도 이미 끝난 run을 다시 학습하지 않는다. 찾은 짝은 시도 사이에
    기억한다(`self._protected`).
  - 다시 학습하기 전에, 그 이름의 미완료 보호 폴더(파일이 하나뿐이거나 해시 불일치)는 `<폴더>__incomplete_<시각>`으로, 짝지을 run
    폴더가 없는 완료 보호 폴더는 `<폴더>__unpaired_<시각>`으로 이름만 바꿔 치운다(지우지 않는다). 같은 커밋에서 재학습할 때
    `run_one`의 "이미 보호된 체크포인트" 거부에 막히지 않게 하기 위해서다.
  - 찾은 run의 `config.json`이 항목의 override와 확실히 다르면(이름을 다른 설정으로 다시 쓴 경우) 재학습도 보관도 하지 않고 다른
    키를 밝히는 오류를 낸다. `-`를 `_`로 바꿔 대응하는 필드만 비교하고, `map-tiles`는 `TXxTY`를 풀어 `map_tiles_x/y`와, `*-json`은
    파싱해서 비교하며, 항목에서 빠진 `*-json`이 config에 값으로 남아 있어도 불일치로 본다. 대응 필드가 없거나 풀 수 없는 값은 건너뛴다.
  - 매니페스트에 시작 해시(`git_commit_start`)와 끝 해시(`git_commit`)를 모두 남긴다. 복구 경로에서 `git_commit`은 보호 폴더 이름의
    해시이고, `git_commit_start`는 같은 러너가 그 학습을 시작했을 때의 해시이며 모르면 `null`이다.
- 영향 경로: `scripts/compare_episodes.py`, `scripts/run_queue.py`, `scripts/run_campaign.py`, `tests/test_compare_episodes.py`,
  `tests/test_run_queue.py`, `tests/test_run_campaign.py`, `docs/QUICKSTART.md`, `docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md`,
  `docs/VERSION.md`

# v0.2.39

## 2026-10-05

### chore: 64대 큐 재계획(A+H 구동부 고장률, C0 시드 29, 정지 고장 5e-3)과 로컬 메모 제외 (21:23)
- `docs/large_scale/campaign_large64_queue.json`: 2026-09-30 23:14에 바꾼 큐 파일. 큐는 이 내용으로 2026-10-02 07:49에 끝났다
  - `large16_actuatorhazard_seed7_2000upd`의 `actuator_rate` 1e-3 → 8e-4. 16대 에피소드는 거의 120스텝까지 가므로
    `hazard_growth` 3의 평균 배율(약 2.5)을 곱하면 구동부 고장 run(2e-3)과 노출이 비슷해진다
  - `large64_C0_seed29_2000upd` 추가(시드 13 뒤): 64대 C0를 시드 3개로 돌려 학습 시드 간 차이(잡음 바닥)를 잰다
  - `large64_shutdown_seed7_2000upd`(프리셋 `shutdown_light`, 정지율 5e-4) → `large64_shutdown5e3_seed7_2000upd`
    (`fault-preset none` + `fault-json` 정지율 5e-3, `max_failed_fraction` 0.5). 64대 에피소드는 20스텝 안팎이라 5e-4로는
    에피소드당 기대 고장이 1건이 안 된다
- `.gitignore`: `docs/NOTE.md`(로컬 메모) 추가
- 영향 경로: `docs/large_scale/campaign_large64_queue.json`, `.gitignore`, `docs/VERSION.md`

# v0.2.40

## 2026-10-05

### feat: 노트북 04 — 학습한 모델 대장과 공통 벤치마크 비교 (21:24)
- `notebooks/04_benchmark_models.ipynb` 신설. 셀 출력은 커밋하지 않음
  - 2절 모델 대장: `runs/`의 학습 run을 `model/`·`checkpoints/campaign/` 보관본과 연결한 목록, 학습 조건 용어표,
    모델별 초기화/종료 스냅샷(1x2), 카드 초안
  - 3절 모델 카드(그룹 `###`, 모델 `####`), 4절 학습 곡선
  - 5절 공통 벤치마크: 그룹마다 같은 로봇 수·지도·평가 시드(20000~20019)·이름 붙은 조건으로 잰다. 결과는 조건 이름이 아니라
    실제 평가 환경(장애 설정, 통신, 실행 방식)으로 맞춘다. `RUN_MISSING_BENCHMARKS`(기본 `False`)가 켜졌을 때만 빠진 평가를
    CPU·가장 낮은 프로세스 우선순위로 돌리고, `BENCH_WORKERS`로 동시에 돌릴 수를 정한다
  - 스위트: `large16_faults`(none/A/W/AH), `large64_comm`(ideal/R0.5/LOS30), `large64_faults`(none/A/S, 통신 `ideal` 고정),
    `large4`, `stage1a_4a_1x1`
  - 6절 비교 그림(히트맵, 기준 모델과 시드 짝 비교, 부트스트랩 구간, 결과 전이, 실패 에피소드 커버리지, 충돌·고장·이동 효율),
    7절 순위표, 8절 해석 주의와 모델 추가 절차
- `scripts/model_benchmark.py`: 04가 쓰는 모듈. 모델별 자료는 `run_naming.py`의 공용 이름 폴더에 저장하고 다시 쓴다
  - `outputs/<이름>/benchmark/`: `model_info.json`(원본 파일 크기·수정 시각 지문이 같으면 재사용), 스냅샷, `episodes.jsonl`
    (`results/compare_episodes/`와 양방향 동기화, 내용이 바뀔 때만 원자적으로 다시 씀), `card.md`
  - `logs/<이름>/nb04_*.log`: 그 모델로 돌린 재생·평가 로그. `model/`에는 쓰지 않는다
  - 평가 프로세스는 `CUDA_VISIBLE_DEVICES` 빈 문자열, 스레드 2, Windows 가장 낮은 우선순위. 동시 실행 시 출력 줄에 모델 꼬리표를
    붙이고, 셀을 중단하면 진행 중인 평가를 모두 멈춘다
- `tests/test_model_benchmark.py`: 환경 기준 결과 맞추기, 칸별·시드 짝 통계, 실행기(시험 실행은 아무것도 쓰지 않음, 조건 파일은
  바뀔 때만 다시 씀, 동시 실행은 작업 순서대로 종료 코드를 돌려줌)
- `notebooks/README.md`: 04 행, 02와 04의 역할, 모델별 자료 저장 구조 표, `model_benchmark.py` 설명
- 영향 경로: `notebooks/04_benchmark_models.ipynb`, `notebooks/README.md`, `scripts/model_benchmark.py`,
  `tests/test_model_benchmark.py`, `docs/VERSION.md`


# v0.2.41

## 2026-10-22

### feat: 보상 프리셋 v2.1 추가 및 기본 이동 충돌 판정을 캐스케이드로 변경 (14:06)
- `env.py`, `sim2d/presets.py`: `RewardConfig.v2_1()`(프리셋 이름 `"v2.1"`) 추가. `v2`에서 `social_margin_dist`만 3.0에서 4.0으로 바꿔, 근접 벌점(`proximity_penalty_near`, 4칸 미만)과 안전 거리 보너스가 3~4칸 거리에서 동시에 붙던 구간 겹침을 없앴다. 기존 `v2`로 학습한 모델과의 비교를 위해 `v2`는 그대로 두었다
- `env.py`: `MultiAgentExplorationEnv`의 `strict_moves` 기본값(`None`)이 지도 크기·관측 방식과 무관하게 항상 캐스케이드 이동 판정(`resolve_moves(cascade=True)`)을 쓰도록 변경해 두 로봇이 한 칸에 겹치지 않는다. 예전 판정 방식은 `strict_moves=False`를 명시할 때만 쓰며, 레거시 골든 기록 재생(`tests/test_env_legacy_equivalence.py`)은 `strict_moves=False`로 유지한다
- `docs/GUIDE.md`, `docs/QUICKSTART.md`, `docs/large_scale/SPEC_LARGE_SCALE_ENV.md`, `tests/test_presets.py`, `tests/test_env_features.py` 갱신
- 영향 경로: `env.py`, `sim2d/presets.py`, `tests/test_presets.py`, `tests/test_env_features.py`, `tests/test_env_legacy_equivalence.py`, `docs/GUIDE.md`, `docs/QUICKSTART.md`, `docs/large_scale/SPEC_LARGE_SCALE_ENV.md`, `docs/VERSION.md`

# v0.2.42

## 2026-10-22

### docs: 64대 공통 벤치마크·16대 고장 학습 보고서 009와 중계 재활용 문헌·연구 제안서 추가 (14:07)
- `docs/research/report/009_LARGE64_COMMON_BENCHMARK_AND_LARGE16_FAULT_TRAINING.md`: 64대 6개 모델(C0 시드 7·13·29, C3, shutdown5e3, meshlos)과 16대 4개 모델(C0, 구동부 고장, 마모, 구동부 고장+노후화)을 공통 평가 시드(20000~20019)와 조건으로 교차 비교한 분석 보고서
- `docs/research/literature_insights/comm_limited_relay_reuse.md`, `docs/research/literature_insights/README.md`: 통신 제한 탐색에서 고장 로봇을 정지 중계로 재활용하는 주제의 선행 문헌 검토와 남는 연구 빈틈 정리
- `docs/research/proposal/261012_entanglement_assisted_coordination.md`: 통신이 끊기는 다중 로봇 탐색에서 얽힘을 소모·보충하는 조율 자원으로 쓰는 연구 제안서
- 영향 경로: `docs/research/report/`, `docs/research/literature_insights/`, `docs/research/proposal/`, `docs/VERSION.md`

# v0.2.43

## 2026-10-22

### feat: 통신 성분별 지도 공유와 분산 조율·작업 수행·합류 실험 환경 추가 (14:07)
- `sim2d/component_maps.py`, `tests/test_component_maps.py`: `ComponentMapEnv` 추가. 전체 팀 단일 지도 대신 로봇별 신념 지도를 두고 매 마이크로스텝 통신 연결 성분 안에서만 지도를 병합하며, 구동부 고장 로봇이 통신 중계로 남는 조건과 완전 정지 조건을 비교할 수 있게 한다
- `sim2d/coordination.py`, `tests/test_coordination.py`: `CoordinatedEnv` 추가. 같은 칸 진입·자리 맞바꾸기 충돌 시 우선순위로 한쪽을 통과시키는 대칭 깨기(규칙 A)와 막힌 주머니 입구 문지기 양보(규칙 B) 구현
- `sim2d/tasks.py`, `tests/test_tasks.py`: `TaskSyncEnv` 추가. 타일당 미지 작업 배치·발견·완료 추적과 주기적 전역 동기화 오라클(`sync_period`) 구현
- `sim2d/rendezvous.py`, `tests/test_rendezvous.py`: `RendezvousEnv` 추가. 서로 다른 통신 성분이 만났을 때 열린 작업 소유권을 배정하는 만남 분담(`encounter_split`)과 짝 합류(`pair_rendezvous`) 구현
- 영향 경로: `sim2d/component_maps.py`, `sim2d/coordination.py`, `sim2d/tasks.py`, `sim2d/rendezvous.py`, `tests/test_component_maps.py`, `tests/test_coordination.py`, `tests/test_tasks.py`, `tests/test_rendezvous.py`, `docs/VERSION.md`

# v0.2.44

## 2026-10-22

### feat: 조율 장면 재현 모듈(mockup.py)과 노트북 05 실험 시각화·결과 해석 추가 (14:07)
- `scripts/mockup.py`: 수제 미로 장면(막힌 주머니, 통로 맞섬, 고장 중계, 양갈래 문지기)과 학습된 정책 에피소드 장면을 마이크로스텝 단위로 기록하고 나란히 GIF·확대 크롭으로 렌더링하는 도구 추가
- `notebooks/05_simul_mockup.ipynb`: 0~7절 계층 번호 체계로 통일·세분화하고, 수제 장면 검증(1~3절), 16대 학습 정책 에피소드 및 교착 구역 확대 비교(4절), 20시드 대칭 깨기·구동부 고장 중계 통계 검증(5절), 미지 작업 수행·동기화 오라클 비교(6절), 만남 시 작업 분담과 짝 합류 실험(7절)의 실행 출력 및 로그 기반 결과 해석 정리
- 영향 경로: `scripts/mockup.py`, `notebooks/05_simul_mockup.ipynb`, `docs/VERSION.md`

# v0.2.45

## 2026-10-22

### feat(viz): 노트북 02 에이전트 탐색 중복 막대그래프 개선과 고장 시뮬레이션 절 보강 (14:08)
- `notebooks/02_analyze_visualize.ipynb`: 4.2절 에이전트별 탐색 영역·경로 중복 막대그래프(`exploration_area_bar.png`)의 하단 눈금을 숫자만 표시하고 좌측에 `Agent` 라벨을 배치하며, 평균 점선과 제목 설명을 보강해 시인성을 높였다. 6절 고장 시뮬레이션은 대상 모델의 학습 설정(`fault_preset`, `fault_json`)과 체크포인트를 그대로 불러와 원인·시점·에피소드별 커버리지와 활성 로봇 수를 1x3 그림(`fault_sim.png`)으로 그리도록 갱신했다
- 영향 경로: `notebooks/02_analyze_visualize.ipynb`, `docs/VERSION.md`

# v0.2.46

## 2026-10-22

### feat: 노트북 04 전수 모델 자료 재사용·가중치 표·다중 지표 시각 순위표와 벤치마크 산출물 추가 (14:08)
- `scripts/model_benchmark.py`, `notebooks/04_benchmark_models.ipynb`
  - 전역 자료 재활용 파이프라인(`INFO_VERSION = 3`): 기존 `runs/`·`model/`·`outputs/<모델 이름>/` 자료를 우선 재사용하고, 빠진 학습 곡선·에이전트 분석 산출물만 저장된 로그(`metrics.csv`, `trajectory.csv`, `known_map_final.npy`)에서 재실행 없이 합성해 캐시한다
  - 2.3~3.4절 모델 카드 시각화 배치 개편: 초기화/종료 지도(1x2), 학습·평가 진행(1x2 2장), PPO 진단(1x2 3장), 에피소드 커버리지·보상 곡선(1x2 1장)으로 나누고 에이전트별 분석 그림 8종은 개별 원본 이미지를 한 장씩 표시한다
  - 학습별 주요 가중치 정리(`weights.json`, `model_weights.csv`): PPO 하이퍼파라미터, 실효 보상 가중치(스케일링 반영), 체크포인트(`best`·`last`) 파라미터 L2 노름 및 이동 거리를 전수 대조표(2.5절)와 모델 카드 표(3절)로 수록한다
  - 4절 학습·PPO·표본 효율성(AULC)·에이전트 공정성(Gini·경로 중복·최하위 기여) 비교, 6절 공통 벤치마크 세부 세션(6.1~6.11) 비교 방법 설명과 파레토 프런티어·조건 일반화 행렬·저하 후회 그림, 7절 트랙 A(전체 33개 학습 시도 전수 대시보드·Stage 1a 시드 집계)와 트랙 B(공통 벤치마크 스위트 다중 지표 시각 순위표·`best` 대 `last` 교차 비교) 추가
- `notebooks/benchmark/`: 다중 모델 비교 그림(PNG 31장), 순위표·대장·가중치 CSV 6종, 스위트 조건 JSON 2종 추적 등록
- 영향 경로: `scripts/model_benchmark.py`, `notebooks/04_benchmark_models.ipynb`, `notebooks/benchmark/`, `docs/VERSION.md`

# v0.2.47

## 2026-10-22

### docs: 노트북 04·05 해설 수치를 원시 로그에 맞춰 정정하고 모델·장면별 mp4 추가 (17:06)
- `notebooks/05_simul_mockup.ipynb`
  - 원시 로그(`results/`) 재집계로 정정: 정보만 공유한 `T_irr_P40`의 성분 간 중복 배정 127.0 → 231.5, 작업 수행 60시드 기준선 122.4 → 122.1, 5.5절 `T_largest` 문턱 라벨 0.90 → 0.95, 5.1절 고장 중계 이득(149.3 대 165.5, +16.2; 64대 행은 근거 로그가 없어 미확인으로 변경), 5.2절 규칙 A+B(5칸) 완전 정지 137.9 → 138.4와 회수 여지 +6.7 → +7.2
  - 8절에 체크포인트·원시 로그·집계 정의(`T_union`, `T_largest`, `T_task95`)와 정정 내역을 고정하고 9절에 추가 연구 사항 5건을 기록
  - 6.2절 `render_tasks`를 3행 1열에서 1행 3열 배치로 바꾸고 6.3절에 시뮬레이션 설명을 추가
- `notebooks/04_benchmark_models.ipynb`: 4.3·4.5·6.10·6.11·8.1절 해설 수치를 저장된 요약표와 `episodes.jsonl` 재집계 값에 맞추고(`16a C0 s7` best 99.0스텝·92.5%, 64대 best 저장 update 475~2000 등), 7.2절 순위 기준의 스텝이 실패 에피소드의 마지막 스텝을 포함한 중앙값임을 명시하며, 8.3절에 집계 기준과 정정 내역을 추가
- `assets/movie/04_benchmark_models/`: 체크포인트가 있는 31개 모델의 `last`·시드 7 재생 영상(저장된 `episode_last` 요약·`trajectory.csv`와 31개 모두 일치)
- `assets/movie/05_simul_mockup/`: 노트북 05 장면 11개 영상(6.3절은 1행 3열)
- 영향 경로: `notebooks/04_benchmark_models.ipynb`, `notebooks/05_simul_mockup.ipynb`, `assets/movie/`, `docs/VERSION.md`
