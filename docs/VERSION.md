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
