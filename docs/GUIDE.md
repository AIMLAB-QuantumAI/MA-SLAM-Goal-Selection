# GUIDE — 로컬(DESKTOP-1L44A8S) 실행 환경 가이드

기준일: 2026-09-21(초판 2026-09-05). 이 저장소를 **이 머신**(`kylhs` 계정)에서 이어서 작업할 때 "무엇이 되고 무엇이 안 되는지", "어디서 무엇을
하는지", "이 머신에서 이미 겪은 함정"만 정리한다. 다른 문서와 역할이 겹치지 않게 나눴다.

| 알고 싶은 것 | 문서 |
|---|---|
| 저장소 전체 구조·컨벤션·서브시스템 정의(정식 소스) | `CLAUDE.md`(git 추적 제외, 로컬 전용) |
| 지금 실행할 수 있는 명령과 그 상태 | [QUICKSTART.md](QUICKSTART.md) |
| 설치된 환경 내역, 업로드가 필요한 파일 | [LOCAL_ENV_REPORT.md](LOCAL_ENV_REPORT.md) |
| 변경 이력 | [VERSION.md](VERSION.md) |
| 문서 이름 규칙 | [NAMING_CONVENTION.md](NAMING_CONVENTION.md) |
| 대규모 확장의 설계 | [환경 명세](large_scale/SPEC_LARGE_SCALE_ENV.md), [스택 명세](large_scale/SPEC_HIERARCHICAL_STACK.md) |

## 1. 서브시스템별로 이 머신에서 되는 것

서브시스템 번호는 `CLAUDE.md` 표를 따른다. 근거는 [LOCAL_ENV_REPORT.md](LOCAL_ENV_REPORT.md) 1절이다.

| # | 서브시스템 | 상태 | 비고 |
|---|---|---|---|
| 1 | 루트 2D 시뮬 | **실행 가능(GPU)** | 지금 이어갈 작업의 대부분이 여기서 나온다. 학습 준비는 [notebooks/01](../notebooks/README.md) |
| 2 | Deploy 런타임(`deploy/marl/marl_explore/`) | 코드·가중치는 있음, 배포 파이프라인은 **불가** | `deploy/*.sh`는 Docker+ROS+Gazebo 전제인데 WSL2/Docker가 없다 |
| 3 | Isaac Lab 이상화 태스크(`active_slam_marl`) | **불가** | 해당 폴더가 이 머신에 없다(다른 머신에만 있음) |
| 4 | `isaac_marl` 저수준 물리 태스크 | 부분 가능 | 월드 렌더는 성공. 학습은 로봇 USD 검증이 남아 막혀 있다(아래 참고) |
| 5 | 벤더 2D + joint-Q / active3d | 부분 가능 | `pytest isaac_marl/tests`가 763 통과 / 6 실패 / 70 오류이고 실패·오류는 `environment/` 부재 때문(2026-09-21 재확인) |

남은 블로커는 파일 업로드로만 풀린다.
1. `environment/` 서드파티 벤더 트리(207개 파일). 재배포 허용 여부가 미확인이라 git에도 넣지 않는다.
2. `C:\IsaacLab\...\active_slam_marl\`(다른 머신에만 있는 커스텀 태스크).

**로봇 USD:** 2026-09-21에 `isaac_marl/assets/usd/`로 USD 23개(60.6 MB)를 이관했다(sha256 일치 확인, 출처와 사용법은 [assets/usd/README.md](../isaac_marl/assets/usd/README.md)).
Isaac Lab에서 열어 확인하지는 않았고 `WHEEL_JOINTS`·라이다 `prim_path` 검증이 남아 있다. 바이너리는 재배포 허용 여부가 미확인이라 git에서 제외했다.

## 2. 머신 사양

| 항목 | 값 |
|---|---|
| OS | Windows 10 Home 10.0.19045 (22H2) |
| CPU / RAM | Intel i7-10700K(8코어 16스레드) / 32 GB |
| GPU | NVIDIA GeForce RTX 3080 Ti, VRAM 12 GB, 드라이버 560.94 |
| C: 여유 | 약 168 GiB(2026-09-21 측정) |
| `LongPathsEnabled` | 1(2026-09-17 설정). 깊은 경로의 패키지 설치가 가능하다 |
| WSL2 / Docker | 둘 다 미설치 |
| Isaac Lab | `C:\IsaacLab`, Isaac Sim 5.1.0.0(`env_isaaclab` 안) |

## 3. 파이썬 환경은 두 개이며 섞어 쓰지 않는다

| 용도 | 경로 |
|---|---|
| 루트 2D 시뮬, 노트북, `tests/` | `C:\AIMLAB\projects\MA-SLAM-Goal-Selection\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe` (CPython 3.11.15, torch 2.13.0+cu126, numba, pytest, ipykernel) |
| Isaac Lab / `isaac_marl` | `C:\Users\kylhs\miniconda3\envs\env_isaaclab\python.exe` (CPython 3.11.15) |

- **`python`, `pip`를 이름만으로 부르지 않는다.** 이 머신은 PowerShell의 PATH 맨 앞이 다른 도구(hermes-agent)의 venv라 엉뚱한 환경이 잡힌다. 항상 위 전체 경로로 실행한다([QUICKSTART](QUICKSTART.md) 0절의 `$RPY`, `$IPY`).
- 노트북 커널은 `maslam-2d`("MA-SLAM 2D (.venvs)")이며 루트 2D 시뮬 환경을 가리킨다. 설치법은 [notebooks/README.md](../notebooks/README.md).
- conda는 PATH에 없다. `C:\Users\kylhs\miniconda3\envs\`에 `SD-RDS-ENV`, `aimlab`, `env_isaaclab`이 있다.

## 4. 어디서 무엇을 하나

| 하고 싶은 일 | 위치 |
|---|---|
| 학습을 준비·실행하고 로그·곡선을 보기 | `notebooks/01_train_2d_ippo.ipynb`(기본 `DRY_RUN=True`, 체크포인트 자동 백업) |
| 학습 로그 분석, 에피소드 시각화 | `notebooks/02_analyze_visualize.ipynb` |
| 스크립트를 직접 실행 | [QUICKSTART.md](QUICKSTART.md)의 명령 |
| 테스트 | 루트 패키지는 `& $RPY -m pytest tests -q`, `isaac_marl`은 `& $IPY -m pytest isaac_marl\tests -q` |
| 스크립트를 어디에 둘지 | [scripts/README.md](../scripts/README.md) |
| 새 문서를 만들 때 | [NAMING_CONVENTION.md](NAMING_CONVENTION.md)(주제 폴더에 두고, 순번은 그 폴더 안에서만: `docs/research/`는 카테고리 하위 폴더 안에 `docs/research/<category>/<NNN>_<DESCRIPTION>.md`, `docs/large_scale/`·`docs/handoff/`는 각자 규칙) |

## 5. 이 머신에서 겪은 함정

- **`CUDA_VISIBLE_DEVICES=-1`로 GPU를 숨기면 안 된다.** torch가 첫 스레드를 만드는 시점에 거의 항상 0xC0000005로 죽고 "python.exe - 응용 프로그램 오류" 창이 뜬다(2026-09-21에 세 환경 모두에서 재현). CPU로 돌리려면 `--no-cuda`를 쓴다.
- **GPU를 다른 학습 작업이 오래 점유할 수 있다.** 12 GB 중 9 GB 이상을 쓰는 경우가 있으니 시작 전에 `nvidia-smi`를 본다(노트북의 환경 점검 셀이 여유가 4 GiB 미만이면 경고한다).
- **IDE의 폴더 감시가 상위 폴더 이름 변경을 막는다.** 하위 폴더에 핸들이 열려 있으면 NTFS가 상위 폴더 이름 변경을 거부한다(`Deploy` → `deploy`가 이 때문에 막혔고, 감시 중인 하위 폴더만 잠시 밖으로 옮겼다 되돌려 해결했다).
- **콘솔이 cp949**라 스크립트가 한글·특수문자를 출력하면 `UnicodeEncodeError`가 난다. `$env:PYTHONUTF8 = "1"`을 먼저 설정한다.
- **numba 첫 호출은 JIT 컴파일이라 느리다.** 벤치마크는 워밍업 뒤에 잰다. 캐시는 소스 옆 `__pycache__`에 저장된다.
- **git에 없는 것들.** `CLAUDE.md`, `AGENTS.md`, `docs/agents/`, `.claude/`, `.agents/`(에이전트 지침·기록·도구), `environment/`, USD 바이너리는 추적하지 않는다. 다른 체크아웃에는 이 파일들이 없을 수 있다.
- `deploy/` 안의 `/mnt/MultiRRT/Deploy/...`는 Linux 컨테이너 경로(대소문자 구분)라 폴더명을 소문자로 바꿔도 그대로다.

## 6. Isaac Lab 계열(#3~#5)을 더 진행하려면

- `environment/`와 `active_slam_marl` 업로드가 선행돼야 한다(위 1절).
- 로봇 USD는 이관됐으므로 `LOCOBOT_USD`, `STRETCH_USD`를 설정하고 링크·관절 이름을 검증한다([assets/usd/README.md](../isaac_marl/assets/usd/README.md)).
- `isaac_marl/pyproject.toml`은 의도적으로 런타임 의존성이 없다. `env_isaaclab`이 `isaaclab`·`isaacsim`·`torch`·`gymnasium`을 제공한다고 가정한다.
- `docs/agents/`(git 추적 제외)의 기록에는 다른 머신에서 진행된 물리 디버깅 작업도 들어 있다. 이 머신에서 이어가려면 위 업로드가 먼저다.
- Deploy 배포 파이프라인(#2)을 돌리려면 WSL2, Ubuntu, Docker Desktop이 필요하다([deploy/README.md](../deploy/README.md)).

## 7. 이력

- **2026-09-05:** 루트 시뮬 venv의 torch가 CPU 전용(2.13.0+cpu)이라 `train.py`가 항상 CPU로 떨어지고 있어 CUDA 빌드(2.13.0+cu126)로 교체했다. `train.py --total-updates 2`가 `device=cuda`로 정상 종료하고 `metrics.csv`에 지표가 남는 것까지 확인했다. 당시 경로 길이(260자) 오류는 `subst`로 우회했지만 `LongPathsEnabled`를 켠 지금은 필요 없다.
- **2026-09-17:** Isaac Sim 5.1.0과 Isaac Lab을 `env_isaaclab`에 설치하고 월드 렌더까지 확인했다(자세한 내역은 [LOCAL_ENV_REPORT.md](LOCAL_ENV_REPORT.md)).
- **2026-09-21:** 저장소 구조를 정리하고(`deploy/`, 문서 이름 규칙, `notebooks/`, `scripts/`), USD 에셋을 이관했으며, 대규모 다중에이전트 확장의 설계 명세를 추가했다(자세한 이력은 [VERSION.md](VERSION.md)).
