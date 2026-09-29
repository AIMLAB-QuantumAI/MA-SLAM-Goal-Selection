# GUIDE.md — 로컬(DESKTOP-1L44A8S) 실행 환경 가이드

작성일: 2026-09-05. 이 문서는 이 저장소를 **현재 로컬 머신**(`kylhs` 계정, `DESKTOP-1L44A8S`)에서
이어서 작업하기 위한 현황 스냅샷이다. [CLAUDE.md](CLAUDE.md)가 저장소 전체의 정식 가이드이고,
이 문서는 그 위에 "이 특정 머신에서 뭐가 되고 뭐가 안 되는지"만 덧붙인다. 내용이 바뀌면
CLAUDE.md 쪽을 우선 갱신하고 이 문서는 필요할 때만 손본다.

## 1. 로컬 머신 사양

| 항목 | 값 |
|---|---|
| OS | Windows 10 Home 10.0.19045 |
| GPU | NVIDIA GeForce RTX 3080 Ti (VRAM 12GB) |
| 드라이버 / CUDA | Driver 560.94 / CUDA 12.6 |
| Python (root 시뮬용) | `.venvs/MA-SLAM-Goal-Selection` — CPython 3.11.15 (uv로 설치) |
| conda | PATH에 없음. `C:\Users\kylhs\miniconda3`에 설치돼 있고, 기존 env는 `SD-RDS-ENV`, `aimlab` 둘뿐 — **`env_isaaclab`은 이 머신에 없음** |
| `C:\IsaacLab` | 없음 (CLAUDE.md/STATUS_BOARD가 가정하는 기존 Isaac Lab 설치는 다른 머신 것) |
| WSL2 / Docker | 둘 다 미설치 (`wsl --status`, `docker --version` 모두 실패) |

## 2. 오늘 바꾼 것: root 시뮬 GPU 활성화

`.venvs/MA-SLAM-Goal-Selection`에 **CPU 전용 torch(2.13.0+cpu)**가 깔려 있어서, `train.py`가
`cuda: bool = True`가 기본값인데도 실제로는 항상 CPU로 떨어지고 있었다(`torch.cuda.is_available()`
== False). 이 머신엔 RTX 3080 Ti가 있으므로 CUDA 빌드로 교체했다.

### 겪은 문제 — Windows 경로 길이(260자) 제한

`pip install torch==2.13.0+cu126`을 저장소 안 venv 경로(`C:\AIMLAB\projects\MA-SLAM-Goal-Selection\
.venvs\MA-SLAM-Goal-Selection\...`)에 그대로 설치하면 실패한다. torch 휠 안의 라이선스 파일 경로가
매우 깊게 중첩돼 있어서(`...\torch-2.13.0+cu126.dist-info\licenses\third_party\kineto\libkineto\
third_party\dynolog\third_party\prometheus-cpp\3rdparty\civetweb\src\third_party\duktape-1.5.2\...`),
저장소 경로 접두사(71자)와 합치면 Windows 기본 MAX_PATH(260자)를 넘겨 `[WinError 206]`이 난다.

**해결(관리자 권한 불필요)**: `subst` 명령으로 venv 디렉터리를 짧은 드라이브 문자에 매핑한 뒤 그
드라이브로 설치했다.

```powershell
subst V: "C:\AIMLAB\projects\MA-SLAM-Goal-Selection\.venvs\MA-SLAM-Goal-Selection"
V:\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cu126 torch==2.13.0+cu126
subst V: /D   # 끝나면 매핑 해제 (재부팅하면 어차피 사라짐, 비영구적)
```

처음 시도가 경로 길이 오류로 중간에 실패하면서 `torch-2.13.0+cu126.dist-info`(RECORD 파일 없음)와
기존 `torch-2.13.0.dist-info`(cpu판)가 동시에 남는 반쯤 깨진 상태가 됐다 — `pip`가 "already
satisfied"라고 답하는데 실제로는 `torch.__version__`이 `+cpu`로 나오는 증상이었다. `site-packages`의
`torch*`, `functorch`, `torchgen` 디렉터리를 전부 지우고 위 `subst` 경로로 처음부터 다시 설치해서
해결했다.

**영구적으로 이 문제를 없애려면**(선택, 관리자 PowerShell 필요 — 이 세션은 비관리자라 직접 못 함):

```powershell
# 관리자 PowerShell에서 1회 실행, 재부팅 불필요(재로그인 정도는 권장)
New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" `
  -Name "LongPathsEnabled" -PropertyType DWord -Value 1 -Force
```

이걸 해두면 앞으로 이 프로젝트든 다른 프로젝트든 `.venvs\<긴 이름>` 같은 깊은 경로에 패키지를 깔 때
매번 `subst`를 안 써도 된다. 안 해도 되고, 필요할 때마다 위 `subst` 두 줄을 다시 쓰면 된다.

### 검증

```
python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"
# 2.13.0+cu126 True NVIDIA GeForce RTX 3080 Ti
```

`train.py --total-updates 2 --eval-interval 100`을 실행해 `device=cuda` 로그와 함께 2개 update가
정상적으로 끝나고 `runs/masked_ippo_frontier_20260905_152258/metrics.csv`에 실제 학습 지표(reward,
coverage, policy_loss 등)가 찍히는 것까지 확인했다. `runs/`는 `.gitignore` 대상이라 이 스모크 런은
커밋되지 않는다.

## 3. 서브시스템별 로컬 실행 가능 여부

CLAUDE.md §1의 5개 서브시스템 기준.

| # | 서브시스템 | 이 머신에서 | 비고 |
|---|---|---|---|
| 1 | **Root 2D 시뮬** (`env.py`/`train.py`/`model.py`) | ✅ 즉시 가능, GPU 사용 | 오늘 고친 부분. 아래 §4 참고 |
| 2 | **Deploy 런타임** (`deploy/marl/marl_explore/`, Docker+ROS Noetic+Gazebo) | ⚠️ 정책 추론 자체는 CPU 코드라 별도 파이썬 환경만 있으면 로컬에서 단독 테스트 가능하지만, **실제 배포 파이프라인**(`deploy/*.sh`)은 Linux+Docker 전제라 이 Windows 머신엔 WSL2/Docker가 없어 그대로는 못 돌림 | 필요하면 WSL2 Ubuntu + Docker Desktop 설치부터 (별도 큰 작업) |
| 3 | **기존 Isaac Lab idealized task** (`C:\IsaacLab\...\active_slam_marl\`) | ❌ | 이 경로 자체가 이 머신에 없음. 다른 머신(STATUS_BOARD/AGENTS 기록에 나오는 개발 머신)의 Isaac Lab 설치를 가리킴 |
| 4 | **`isaac_marl`** (저수준 물리, Isaac Lab 필요) | ❌ | `env_isaaclab` conda env 없음. Isaac Lab/Isaac Sim 자체가 미설치 |
| 5 | **`environment/rrt_marl` + `isaac_marl/.../active3d`** (joint-Q, active3d) | 부분적 | `NullIsaacBackend`/`active3d/synthetic.py` 경로는 Isaac 없이도 도는 설계(AGENTS.md 참고)라 코드 리딩·유닛테스트 수준은 가능해 보이나, `isaac_marl/tests`를 실제로 돌리려면 결국 `env_isaaclab`이 있어야 함(pytest는 그 conda 인터프리터로 돌리라고 CLAUDE.md에 명시) |

**요약**: 지금 당장, 별도 설치 없이 로컬에서 정상 가동하는 건 **서브시스템 #1 (root 2D 시뮬)**뿐이다.
CLAUDE.md도 이걸 "active dev"로 표시하고 있으니 당장 이어갈 작업은 대부분 여기서 나올 것이다.

## 4. 로컬에서 바로 할 수 있는 것 (서브시스템 #1)

venv 활성화:

```powershell
C:\AIMLAB\projects\MA-SLAM-Goal-Selection\.venvs\MA-SLAM-Goal-Selection\Scripts\Activate.ps1
```

학습 / 시각화 / 로그 분석 ([README.md](README.md), CLAUDE.md §"Common commands"에 있는 것과 동일):

```bash
python train.py --total-updates 2000 --eval-interval 25
python train.py --spawn-mode clustered --total-updates 2500
python visualize_episode.py --checkpoint checkpoints/best_masked_ippo_frontier.pth \
    --policy trained --gif --out-dir visualizations/trained_ep
python analyze_logs.py --out-dir analysis_outputs
```

가능하면 직접 커맨드보다 `.claude/skills/{train-run,viz-compare,analyze-run}`를 쓰는 편이 낫다 —
시드/런 이름 규칙 등을 대신 맞춰준다.

GPU가 잡혔는지는 학습 시작 로그의 `device=cuda`로 바로 확인 가능하고, `nvidia-smi`로 실제 사용률도
볼 수 있다.

## 5. Isaac Lab 계열(#2~#5)을 이 머신으로 가져오고 싶다면

**오늘은 설치하지 않았다** — Isaac Sim/Isaac Lab 설치는 수십 GB 다운로드 + Omniverse 라이선스 동의
+ 상당한 설정 시간이 드는 별도 작업이라, 하드웨어(GPU/드라이버) 자체는 충분해 보이지만(RTX 3080 Ti
12GB, CUDA 12.6 — Isaac Sim 최소 요구는 대체로 만족) 실행 전 명시적으로 요청받고 진행하는 게 맞다고
판단했다. 필요해지면 아래를 참고해서 다시 요청하면 된다.

- C: 여유 공간은 208GB(전체 466GB 중) — 용량 자체는 충분.
- 필요한 것: Isaac Lab 2.x 설치(레포 클론 + `isaaclab.bat --install` 계열) → `env_isaaclab`이라는
  이름의 conda env 생성 → 그 안에 `pip install -e isaac_marl`.
- `docs/agents/STATUS_BOARD.md`의 최신 항목(TERRA-039, 2026-08-25, PARTIAL — LoCoBot 업라이트
  구속/구동 관련 물리 디버깅 진행 중)은 **다른 머신에서 진행된 작업**이다. 이 로컬 머신에서 그 이어서
  작업을 재현하려면 Isaac Lab 설치가 선행돼야 하고, 그 전까지는 `docs/agents/`, `docs/research/`의
  기록을 읽고 맥락만 파악하는 정도가 된다.
- `isaac_marl/pyproject.toml`은 의도적으로 런타임 의존성이 없다(`env_isaaclab`이 `isaaclab`/
  `isaacsim`/`torch`/`gymnasium`을 이미 제공한다고 가정) — Isaac Lab 설치 없이 `pip install -e
  isaac_marl`만 해봐야 의미 없다.
- Deploy 배포 파이프라인(서브시스템 #2)을 로컬에서 돌리려면 별도로 WSL2 + Ubuntu 배포판 +
  Docker Desktop이 필요하다(`deploy/README.md` 참고).

## 6. 알아두면 좋은 것

- **콘솔이 cp949(한글 Windows)**: 새 스크립트를 만들 때 stdout에 non-ASCII를 그대로 찍으면
  `UnicodeEncodeError`가 난다(CLAUDE.md gotchas와 동일 — 기존 스킬 스크립트들이 ASCII만 쓰는 이유).
- **numba 첫 호출은 JIT 컴파일**로 느리다(`env.py`의 A*/LiDAR/reachability). 한 번 캐시되면 빨라진다.
- **`.venvs/MA-SLAM-Goal-Selection` 자체가 경로가 길다** — 앞으로 이 venv에 뭔가 새로 설치하다
  `[WinError 206]`을 다시 보면 §2의 `subst` 트릭을 재사용하면 된다.
- 저장소 루트가 `env_isaaclab` 관련 커맨드를 언급하는 부분(CLAUDE.md "Common commands (Isaac Lab
  `isaac_marl`)")은 전부 §5가 갖춰지기 전까지는 이 머신에서 그대로 실행되지 않는다.

## 7. 참고

- [CLAUDE.md](CLAUDE.md) — 저장소 전체 구조/컨벤션/서브시스템 5개 정의(정식 소스).
- [AGENTS.md](AGENTS.md) — 소유권 경계, frozen research contract, 작업 로그 규칙.
- [docs/agents/README.md](docs/agents/README.md), [STATUS_BOARD.md](docs/agents/STATUS_BOARD.md),
  [BLOCKERS.md](docs/agents/BLOCKERS.md) — 멀티 에이전트 작업 이력(다른 머신 포함).
- [docs/research/001_SPEC_PROJECT_SCOPE.md](docs/research/001_SPEC_PROJECT_SCOPE.md),
  [docs/research/002_DECISION_DECISIONS.md](docs/research/002_DECISION_DECISIONS.md) — active-exploration 연구 트랙 배경.
