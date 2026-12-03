# 로컬 환경 구성 보고서 (DESKTOP-1L44A8S)

- 작성일: 2026-09-21 (환경 구성 작업은 2026-09-17에 수행, 이후 상태 재확인)
- 대상 저장소: `C:\AIMLAB\projects\MA-SLAM-Goal-Selection`
- 목적: 이 머신에서 2D/3D 시뮬레이션을 돌리기 위해 무엇이 설치되어 있고, 무엇이 아직 없어서 업로드가 필요한지 한 곳에 기록한다.
- 관련 문서: [QUICKSTART.md](QUICKSTART.md)(실행 명령 모음), [vendor/THIRD_PARTY_ENVIRONMENT.md](vendor/THIRD_PARTY_ENVIRONMENT.md)(`environment/` 출처·무결성 기록)

---

## 1. 요약

| #   | 서브시스템                                    | 이 머신 상태                                                | 근거                                                                                      |
| --- | --------------------------------------------- | ----------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| 1   | 루트 2D 시뮬 (`env.py`/`train.py`/`model.py`) | 실행 가능 (GPU)                                             | 2 update 학습 스모크 통과(`device=cuda`, `invalid_goals=0`), 프론티어 시각화 30 step 통과 |
| 2   | Deploy 런타임 (`deploy/marl/marl_explore/`)   | 코드·가중치는 있음. 실제 배포 파이프라인(Docker+ROS)은 불가 | `deploy/marl/weights/agent_{3000,4000,5000}.pt` 존재. WSL2/Docker 미설치                  |
| 3   | Isaac Lab 이상화 태스크 (`active_slam_marl`)  | 불가                                                        | 해당 폴더가 이 머신에 없음(업로드 필요, 6.3절)                                            |
| 4   | `isaac_marl` 저수준 물리 태스크               | 부분 가능                                                   | 오프라인 월드 렌더 성공. 학습은 로봇 USD가 없어 환경 생성 단계에서 중단(6.2절)            |
| 5   | 벤더 2D + joint-Q / active3d                  | 부분 가능                                                   | pytest 763 통과, 6 실패·70 오류(원인은 전부`environment/` 부재로 확인·추정, 7절)          |

남은 블로커는 두 가지다. 둘 다 파일 업로드로만 풀린다.

1. `environment/` 서드파티 벤더 트리 전체 (207개 파일, 약 182 MiB)
2. `C:\IsaacLab\source\isaaclab_tasks\isaaclab_tasks\direct\active_slam_marl\` (다른 머신에만 있는 커스텀 태스크)

---

## 2. 머신 사양

| 항목               | 값                                                                                            |
| ------------------ | --------------------------------------------------------------------------------------------- |
| OS                 | Windows 10 Home 10.0.19045 (22H2)                                                             |
| CPU / RAM          | Intel i7-10700K (8코어 16스레드) / 32 GB                                                      |
| GPU                | NVIDIA GeForce RTX 3080 Ti, VRAM 12 GB, 드라이버 560.94                                       |
| Git                | 2.55.0.windows.3                                                                              |
| C: 여유 공간       | 176.6 GiB (Isaac 설치 전 약 195 GiB, 약 19 GiB 사용)                                          |
| `LongPathsEnabled` | 1 (2026-09-17에 관리자 PowerShell로 켬. Isaac Sim pip 패키지가 경로 260자를 넘기 때문에 필수) |
| WSL2 / Docker      | 둘 다 미설치                                                                                  |
| Isaac Lab          | `C:\IsaacLab`에 이번에 처음 설치함                                                            |

---

## 3. 설치된 환경

파이썬 환경은 두 개이며 섞어 쓰지 않는다.

### 3.1 인터프리터 경로

| 용도                    | 경로                                                                                                           |
| ----------------------- | -------------------------------------------------------------------------------------------------------------- |
| 루트 2D 시뮬            | `C:\AIMLAB\projects\MA-SLAM-Goal-Selection\.venvs\MA-SLAM-Goal-Selection\Scripts\python.exe` (CPython 3.11.15) |
| Isaac Lab /`isaac_marl` | `C:\Users\kylhs\miniconda3\envs\env_isaaclab\python.exe` (CPython 3.11.15)                                     |

주의: 이 머신은 PowerShell 프로필이 hermes-agent의 venv를 PATH 맨 앞에 올린다. `python`, `pip`를 이름만으로 호출하면 엉뚱한 환경이 잡히므로 항상 위의 전체 경로를 쓴다(8.3절).

### 3.2 루트 시뮬 venv 주요 패키지

`requirements.txt`(numpy, torch, gymnasium, matplotlib, pillow)에 `numba`가 추가로 필요하다(`env.py`가 import하지만 requirements에 빠져 있음).

| 패키지           | 버전                                              |
| ---------------- | ------------------------------------------------- |
| torch            | 2.13.0+cu126 (`torch.cuda.is_available()` = True) |
| numpy            | 2.4.6                                             |
| gymnasium        | 1.3.0                                             |
| matplotlib       | 3.11.1                                            |
| pillow           | 12.3.0                                            |
| numba / llvmlite | 0.67.0 / 0.49.0                                   |

이 venv에 torch(CUDA)를 설치할 때 경로 길이 오류(`WinError 206`)를 겪었고, 그때는 `subst V: <venv 경로>`로 venv를 짧은 드라이브 문자에 매핑해 설치했다. `LongPathsEnabled`를 켠 지금은 필요하지 않다.

### 3.3 `env_isaaclab` conda 환경 주요 패키지 (총 193개 중 핵심)

| 분류                      | 패키지                                                                                                                                                                                  | 버전                                   |
| ------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------- |
| Isaac Sim                 | `isaacsim` (+ `isaacsim-*` 24개 하위 패키지, `[all,extscache]`)                                                                                                                         | 5.1.0.0                                |
| Isaac Lab (소스 editable) | `isaaclab`                                                                                                                                                                              | 0.54.2                                 |
|                           | `isaaclab_assets` / `isaaclab_contrib` / `isaaclab_mimic`                                                                                                                               | 0.2.4 / 0.0.2 / 1.0.16                 |
|                           | `isaaclab_rl` / `isaaclab_tasks`                                                                                                                                                        | 0.4.7 / 0.11.12                        |
| 이 저장소                 | `isaac_marl` (editable)                                                                                                                                                                 | 0.1.0                                  |
| RL                        | `skrl`                                                                                                                                                                                  | 2.1.0                                  |
|                           | `gymnasium`                                                                                                                                                                             | 1.2.1                                  |
| 딥러닝                    | `torch` / `torchvision`                                                                                                                                                                 | 2.7.0+cu128 / 0.22.0+cu128             |
| 수치                      | `numpy`                                                                                                                                                                                 | 1.26.0 (isaacsim이`==1.26.0`으로 고정) |
|                           | `scipy` / `numba`                                                                                                                                                                       | 1.15.3 / 0.59.1                        |
| 그 외                     | `warp-lang` 1.17.0, `transformers` 4.57.6, `h5py` 3.16.0, `onnx` 1.22.0, `tensorboard` 2.21.0, `trimesh` 4.5.1, `opencv-python-headless` 4.11.0.86, `matplotlib` 3.10.3, `pytest` 9.1.1 |                                        |
| 빌드 도구                 | `setuptools`                                                                                                                                                                            | 80.10.2 (`<81`로 낮춤, 4절 참고)       |

Isaac Lab 소스는 `C:\IsaacLab`에 `git clone` 후 태그 `v2.3.2`(안정 릴리스)로 체크아웃했다(detached HEAD). `develop`과 `v3.0.0-*`는 이 저장소 문서가 전제하는 "Isaac Lab 2.x"와 맞지 않아 쓰지 않았다.

### 3.4 알려진 pip 의존성 경고 (현재 무시 중)

`env_isaaclab` 안에서만 발생하며 지금까지 수행한 검증(월드 렌더, 태스크 등록, 환경 생성 단계)에서는 문제가 나타나지 않았다.

| 경고                                                                       | 상태                                                       |
| -------------------------------------------------------------------------- | ---------------------------------------------------------- |
| `isaacsim-core 5.1.0.0 requires torchaudio==2.7.0, which is not installed` | `torchaudio` 미설치. 런타임 영향은 확인하지 못함           |
| `isaacsim-kernel` 이 `psutil==5.9.8`, `typing_extensions==4.12.2` 요구     | 현재 7.2.2 / 4.16.0                                        |
| `fastapi 0.115.7` 이 `starlette<0.46` 요구                                 | 현재 starlette 0.49.1 (isaaclab이`==0.49.1` 요구하여 충돌) |

---

## 4. 재현 절차 (실제 수행한 순서)

전제: `LongPathsEnabled=1`, git, miniconda3, NVIDIA 드라이버. 모든 명령은 `env_isaaclab` 전체 경로 인터프리터로 호출한다. `conda activate`는 쓰지 않는다.

```bash
ENVPY="C:/Users/kylhs/miniconda3/envs/env_isaaclab/python.exe"

# 1) 저장소 클론 + 안정 태그
git clone https://github.com/isaac-sim/IsaacLab.git C:/IsaacLab
git -C C:/IsaacLab checkout v2.3.2

# 2) conda 환경 (Python 3.11 필수: Isaac Sim 5.x)
C:/Users/kylhs/miniconda3/condabin/conda.bat create -n env_isaaclab python=3.11 -y

# 3) Isaac Sim 5.1.0 (약 수 GB~십수 GB 다운로드)
$ENVPY -m pip install --upgrade pip
$ENVPY -m pip install "isaacsim[all,extscache]==5.1.0" --extra-index-url https://pypi.nvidia.com

# 4) CUDA 12.8용 torch
$ENVPY -m pip install -U torch==2.7.0 torchvision==0.22.0 --index-url https://download.pytorch.org/whl/cu128

# 5) Isaac Lab 확장 + skrl (이 프로젝트는 skrl만 사용하므로 all 대신 skrl)
#    conda가 PATH에 없어도 되도록 CONDA_PREFIX만 지정한다 (isaaclab.bat이 이 변수로 python을 찾음)
CONDA_PREFIX="C:\Users\kylhs\miniconda3\envs\env_isaaclab" cmd //c "C:\IsaacLab\isaaclab.bat --install skrl"

# 6) 핵심 isaaclab 패키지 보완 (5단계에서 빠짐, 아래 "함정 1" 참고)
$ENVPY -m pip install "setuptools<81"
$ENVPY -m pip install -e C:/IsaacLab/source/isaaclab --no-build-isolation

# 7) 이 저장소의 isaac_marl
cd C:/AIMLAB/projects/MA-SLAM-Goal-Selection
$ENVPY -m pip install -e isaac_marl
```

6단계를 5단계보다 먼저 하면 한 번에 끝날 것으로 보이나, 그 순서는 직접 해보지 않았다. 위 순서가 실제로 검증된 것이다.

### 겪은 함정

1. **`isaaclab` 핵심 패키지만 설치가 안 됨.** `isaaclab.bat --install`이 나머지 확장은 설치하는데 `isaaclab`만 빠졌다(`ModuleNotFoundError: No module named 'isaaclab'`로 발견). 직접 설치해 보니 의존성 `flatdict==4.0.1`이 빌드 시 `pkg_resources`를 요구하는데 최신 setuptools에는 없어서 실패했다. `setuptools<81` + `--no-build-isolation`으로 해결.
2. **Omniverse EULA 프롬프트.** 처음 Kit이 뜰 때 `Do you accept the EULA? (Yes/No)`를 stdin으로 묻는다. 비대화형 실행에서는 `EOF` 오류가 난다. `yes "Yes" | <명령>`으로 1회 동의했고, 이후 실행에서는 프롬프트가 뜨지 않았다(스크린샷 실행은 stdin 미연결이었음).
3. **`h5py` DLL 충돌.** 5.1절 참고.
4. **`conda activate`가 PowerShell에서 안 먹힘.** 8.3절 참고.

---

## 5. 수정한 코드

두 파일 모두 이 저장소 소유 코드이며 `C:\IsaacLab`(벤더 클론)은 건드리지 않았다. 두 변경 모두 이 문서와 같은 PR에 포함된다.

### 5.1 `isaac_marl/scripts/train.py` — `h5py`를 Kit 부팅 전에 import

증상: `Failed to import python module isaaclab_tasks ... DLL load failed while importing _errors` (Kit 로그에 `[Error]`로만 찍히고 스크립트는 계속 진행되어 놓치기 쉬움).
원인: `isaaclab_tasks` → `isaaclab.utils.datasets` → `import h5py`가 Kit 부팅 이후에 실행되면 Kit이 이미 로드한 DLL이 h5py 것을 가려 실패한다. 일반 파이썬 프로세스에서는 `import h5py`가 정상.
효과: 수정 후 `isaaclab_tasks` 로드 오류가 사라지고 Hydra 설정 → 태스크 등록 → 환경 생성까지 진행됨.

```diff
 import runpy
 import sys
 from pathlib import Path

+import h5py  # noqa: F401  must load before Kit boots: isaaclab_tasks pulls it in transitively via
+# isaaclab.utils.datasets, and Kit's own bundled DLLs shadow h5py's if h5py loads after Kit starts
+# (DLL load failed while importing _errors), silently disabling the isaaclab_tasks extension.
+
 sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
```

`screenshot_world.py`에는 적용하지 않았다. 이 스크립트는 `isaaclab_tasks`에 의존하지 않아 같은 오류가 로그에 뜨지만 동작에는 무해했다. 태스크 레지스트리를 쓰는 다른 스크립트를 새로 만들면 같은 import가 필요하다.

### 5.2 `isaac_marl/isaac_marl/tasks/active_slam_lowlevel/env.py` — `self.types` 초기화 순서

증상: `AttributeError: 'ActiveSlamLowLevelEnv' object has no attribute 'types'` (`_setup_scene`, env.py 70행).
원인: `DirectMARLEnv.__init__`이 내부에서 `_setup_scene()`을 호출하는데, `self.types`는 `super().__init__()` 다음 줄에서야 설정되고 있었다. 로봇 USD 유무와 무관한 순서 버그다.

```diff
     def __init__(self, cfg: ActiveSlamLowLevelEnvCfg, render_mode: str | None = None, **kwargs):
+        # must be set before super().__init__(): it calls _setup_scene() internally, which reads
+        # self.types. self.cfg isn't assigned yet at this point either, so read the local `cfg`.
+        self.types = [S.agent_type(i) for i in range(len(cfg.possible_agents))]
         super().__init__(cfg, render_mode, **kwargs)

         self.agent_names = list(self.cfg.possible_agents)
-        self.types = [S.agent_type(i) for i in range(len(self.agent_names))]
         self.spawns = torch.tensor(S.SPAWNS_WORLD, dtype=torch.float32, device=self.device)  # (R,2)
```

### 5.3 git에 잡히는 그 외 변경 (의도하지 않은 부산물)

| 항목                                                                      | 내용                                                                  | 권장                                                               |
| ------------------------------------------------------------------------- | --------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `isaac_marl/isaac_marl.egg-info/{SOURCES,dependency_links,top_level}.txt` | `pip install -e`가 다시 써서 tracked 파일이 수정됨                    | 커밋하지 말고 되돌리기 (egg-info가 추적되는 것 자체가 부적절)      |
| `outputs/` (저장소 루트)                                                  | 2026-09-17`train.py` 테스트가 남긴 Hydra 출력 2건. 제가 만든 스크래치 | 삭제하거나 `.gitignore`에 추가 |
| `isaac_marl/outputs/`                                                     | 스크린샷 결과.`.gitignore` 대상                                       | 그대로                                                             |

---

## 6. 로컬에 없어서 업로드가 필요한 것

### 6.1 우선순위

| 우선순위 | 항목                                                                                          | 없으면 막히는 것                                                                                  |
| -------- | --------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| P0       | `environment/rrt_marl/usd/` 중 `locobot_wx250s.usd`, `stretch.usd`, `configuration/*.usd` 8개 | `isaac_marl` 3D 학습(로봇 스폰)                                                                   |
| P1       | `environment/rrt_marl/map_pohang_open.pgm` + `.yaml`                                          | 고정 학습 맵을 하드코딩 경로로 읽는`isaac_marl` 테스트·스폰 분할·active3d (pytest 70 오류의 원인) |
| P1       | `environment/rrt_marl/marl_explore/` (13개)                                                   | 벤더 2D 참조 구현.`isaac_marl` 진단·raymarch 코드와 테스트가 라인 단위로 참조                     |
| P2       | `environment/` 나머지 (`import/` 121개, 최상위 스크립트 등)                                   | 필수는 아니나 트리 완전성과 USD 재생성용. 통째로 받는 것을 권장                                   |
| P0       | `active_slam_marl/` 폴더                                                                      | 서브시스템#3 (이상화 Isaac Lab 태스크)                                                            |

### 6.2 `environment/` 서드파티 벤더 트리 전체

- 규모: 정규 파일 207개, 190,884,990 바이트(약 182 MiB). 스냅샷 시각 2026-07-16T13:12:20+09:00.
- 로컬에 남아 있는 정확한 목록과 체크섬: **`docs/vendor/environment_snapshot.sha256`** (207줄, `해시  경로` 형식).
- 이 저장소에서 없는 이유: `.gitignore`에 `environment/`가 있고 git 히스토리에도 없다(`docs/vendor/THIRD_PARTY_ENVIRONMENT.md`: 다른 기관 제공, 라이선스·재배포 허용 여부 미확인이라 의도적으로 제외).
- 받을 위치: `C:\AIMLAB\projects\MA-SLAM-Goal-Selection\environment\` (코드가 저장소 루트 기준 상대경로 `environment/rrt_marl/...`를 하드코딩)

하위 구성:

| 경로                                                                         | 파일 수 | 내용                                                                                                                                                                                             |
| ---------------------------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `environment/{MANIFEST.txt, README2.md, README_TRANSFER.md, SHA256SUMS.txt}` | 4       | 전달 메타데이터                                                                                                                                                                                  |
| `environment/rrt_marl/usd/`                                                  | 23      | 로봇·월드 USD (`locobot_wx250s.usd`, `stretch.usd`, `configuration/` 8개, `tesla_world*.usd`, `furniture/*.usd`, 텍스처, `.asset_hash`, `config.yaml`)                                           |
| `environment/rrt_marl/import/`                                               | 121     | 원본 URDF(`locobot_wx250s.urdf`, `.isaac.urdf`, `stretch*.urdf`)와 메시(interbotix, stretch, irobot_create, realsense2), `tesla_furniture/`, `tesla_world.sdf`                                   |
| `environment/rrt_marl/marl_explore/`                                         | 13      | 벤더 2D MARL 참조 구현 (`env.py`, `config.py`, `frontier.py`, `planner.py`, `sensing.py`, `models.py`, `connected.py`, `gridworld.py`, `visual_*.py`, `env_skrl.py`, `README.md`, `__init__.py`) |
| `environment/rrt_marl/map_pohang_open.{pgm,yaml}`                            | 2       | 고정 학습 맵                                                                                                                                                                                     |
| `environment/rrt_marl/` 최상위 스크립트·문서                                 | 43      | `train_*.py`, `eval_*.py`, `build_*.py`, `sdf_to_usd_*.py`, `urdf_to_usd_standalone.py`, `*.sh`, `MARL_DESIGN.md` 등                                                                             |
| `environment/rrt_marl/.cache/`                                               | 1       | `reach_fd0a501b635064cc.pt` (사전계산 reachability 캐시, 없어도 재계산됨)                                                                                                                        |

받은 뒤 무결성 확인(저장소 루트에서):

```bash
sha256sum -c docs/vendor/environment_snapshot.sha256          # Git Bash
```

```powershell
Get-Content docs\vendor\environment_snapshot.sha256 | ForEach-Object {
  $h, $p = $_ -split '  ', 2
  if ((Get-FileHash $p -Algorithm SHA256).Hash.ToLower() -ne $h) { "MISMATCH $p" } }   # PowerShell
```

이 체크섬은 "이 프로젝트가 예전에 받은 트리"의 기록이라, 보내는 쪽 트리가 그 뒤에 바뀌었다면 불일치가 날 수 있다.

업로드 요청 전에 확인할 것:

- 재배포·공개 허용 여부는 아직 확인되지 않았다(`THIRD_PARTY_ENVIRONMENT.md`). 전달 경로와 범위를 정할 때 이 점을 상대에게 알린다.
- 이 트리는 불변 업스트림 취급이다. 이 프로젝트 산출물을 `environment/` 아래에 쓰지 않는다.
- 외부에서 받은 데이터라 `C:\AIMLAB\CLAUDE.md`의 "D: 미러링" 규칙 대상이다. 코드가 상대경로를 쓰므로 `D:\AIMLAB\projects\MA-SLAM-Goal-Selection\environment`에 두고 `C:` 쪽에 정션(junction)을 거는 방식이 안전하다.

### 6.3 `active_slam_marl/` (서브시스템 #3)

- 경로: `C:\IsaacLab\source\isaaclab_tasks\isaaclab_tasks\direct\active_slam_marl\` (다른 개발 머신에만 존재)
- 이 저장소 어디에도 커밋된 적이 없고, 파일 목록·체크섬도 남아 있지 않다. 폴더 통째 zip이 유일한 방법이다.
- 함께 확인할 것: 태스크 등록 ID `Isaac-ActiveSLAM-Frontier-4A-Direct-v0` (기존 작업 기록), 필요한 Isaac Lab 버전(현재 이 머신은 v2.3.2).
- 넣을 위치: 위 경로. 다만 `C:\IsaacLab`은 `git clone`한 작업본이라 `git status`에 untracked로 보인다.

### 6.4 업로드를 받은 뒤 할 일

1. 로봇 USD 경로 지정 (cmd 기준)
   ```bat
   set LOCOBOT_USD=C:\AIMLAB\projects\MA-SLAM-Goal-Selection\environment\rrt_marl\usd\locobot_wx250s.usd
   set STRETCH_USD=C:\AIMLAB\projects\MA-SLAM-Goal-Selection\environment\rrt_marl\usd\stretch.usd
   ```
2. **관절·링크 이름 검증** (SCOUT V-03, 아직 미검증): `robots.py` 29~32행의 `WHEEL_JOINTS`(`left_wheel_joint`/`right_wheel_joint`)와 `env.py`의 `_lidar_cfg` 안 base link `prim_path`는 자리표시자다. 실제 USD의 이름과 다르면 첫 스폰에서 실패한다. `environment/rrt_marl/probe_stretch.py`가 참고가 될 수 있다.
3. 스모크 학습 → 정상이면 `--num_envs 16`:
   ```bat
   set CONDA_PREFIX=C:\Users\kylhs\miniconda3\envs\env_isaaclab
   C:\Users\kylhs\miniconda3\envs\env_isaaclab\python.exe isaac_marl\scripts\train.py ^
       --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 --algorithm MAPPO --headless --num_envs 1
   ```
4. pytest 재실행: 아래 7.2절의 76건(실패 6 + 오류 70)이 해소되는지 확인.

---

## 7. 검증 기록

### 7.1 무엇을 실행해 무엇을 확인했나

| 항목             | 명령                                                                                                                    | 결과                                                                                                                                            |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| 루트 학습        | `train.py --total-updates 2 --eval-interval 100`                                                                        | `device=cuda`, 2 update 완료, `metrics.csv`에 reward/coverage 기록, `invalid_goals=0`                                                           |
| 루트 시각화      | `visualize_episode.py --policy frontier --steps 30`                                                                     | 정상 종료, coverage 0.766                                                                                                                       |
| Isaac Lab 기동   | `create_empty.py --headless` (40초 후 종료)                                                                             | EULA 수락,`Using device: cuda:0`, 시뮬 컨텍스트 로드. 잔존 프로세스 없음                                                                        |
| 3D 월드 렌더     | `isaac_marl/scripts/screenshot_world.py --robot proxy`                                                                  | Deploy 월드 박스 221개 스폰,`isaac_marl/outputs/deploy_world_proxy.png` 저장(505,018 바이트, 복도 교차로에 프록시 로봇이 보이는 것을 직접 확인) |
| 태스크 학습 진입 | `isaac_marl/scripts/train.py --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 --headless --num_envs 1 --algorithm MAPPO` | 태스크 등록·Hydra 설정·환경 생성·씬 구성 진행 후`FileNotFoundError: No robot USD for type 0` (LOCOBOT_USD 미설정). **예상된 정지 지점**         |

### 7.2 `isaac_marl` pytest 기준선 (환경 구성 직후, `environment/` 없음)

`python -m pytest isaac_marl/tests -q` (2회 실행, 결과 동일): **763 통과 / 6 실패 / 70 오류 / 1 건너뜀 / 서브테스트 476 통과**, 약 2분 45초.

- 오류 70건: 샘플로 확인한 것은 모두 `FileNotFoundError: ...environment\rrt_marl\map_pohang_open.pgm`. 대상 파일은 `test_spawn_suite.py`, `test_training_spawn_split.py`, `test_training_spawn_split_repair.py`, `a3d/test_room_coverage.py`. 나머지도 같은 원인으로 추정(개별 확인은 안 함).
- 실패 6건: `a3d/test_telemetry_writer.py`(2), `test_isaac3d_goal_contract.py`(3), `test_spawn_suite.py::ArtifactAndStaticTests::test_no_tensor_persisted`(1). 이름상 벤더 트리 존재를 전제하는 테스트로 보이나 개별 원인은 확인하지 않았다.

---

## 8. 알려진 문제와 주의사항

### 8.1 미해결

- `torchaudio` 미설치 (3.4절).
- Deploy 배포 파이프라인(`deploy/*.sh`, Docker+ROS Noetic+Gazebo)은 WSL2와 Docker Desktop이 없어 실행 불가. 파일이 아니라 인프라 문제라 업로드 대상이 아니다.
- 서브시스템 #3·#4의 실제 로봇 스폰·학습은 위 업로드 후에야 검증할 수 있다.
- hermes-agent venv에서 원래 있던 문서 라이브러리 22개가 사라진 상태다(8.2절). 이 프로젝트 자체와는 무관하지만 이 머신의 다른 작업에 영향을 준다.

### 8.2 사고 기록: hermes-agent 환경 오염 (2026-09-17, 부분 복구, 잔여 피해 있음)

`env_isaaclab` 대신 hermes-agent(작업 스케줄러 `Hermes_Gateway`로 상시 구동되는 자동화 도구)의 venv에 `isaacsim` 전체가 잘못 설치됐다. 원인은 PowerShell에서 `conda.bat activate`를 `&`로 부른 것이다. 자식 `cmd.exe`에서 실행되어 활성화가 부모 세션에 전파되지 않았고, 새 PowerShell 프로필이 PATH 앞에 올려둔 hermes-agent의 `python`이 그대로 쓰였다.

**1차 피해와 복구 (해결됨)**

- 그 venv의 고정 버전 패키지 8개(cryptography 48.0.1, pydantic 2.13.4, packaging 26.0, pillow 12.3.0, psutil 7.2.2, pyyaml 6.0.3, requests 2.33.0, websockets 15.0.1)가 낮은 버전으로 바뀌고 용량이 10.4 GB로 늘었다.
- 사용자가 `uv sync --extra all --locked`를 `UV_PROJECT_ENVIRONMENT`=`venv`로 실행했다(제가 안내한 명령). 복구 후 `isaacsim` 없음, cryptography 48.0.1, pydantic 2.13.4를 확인했고 2026-09-21 재확인에서도 같다. 이 단계에서 `--active`만 쓰면 lock의 기본 그룹만 복원되어 mcp, google 등이 빠지므로 `--extra all`이 맞다(`setup-hermes.sh` 245행 근거).

**2차 피해 (미해결, 제 보고가 틀렸던 부분)**
`uv sync`는 lock에 없는 패키지를 전부 제거한다. 그 결과 isaacsim과 무관하게 원래 그 venv에 깔려 있던 패키지 22개가 함께 사라졌고 복원되지 않았다. 앞서 제가 "extras 전부 복원, 완전히 복구"라고 보고한 것은 잘못이었다(제거 목록과 복원 목록을 끝까지 대조하지 않았음).

| 제거된 뒤 복원 안 된 패키지 (제거 직전 버전)                                                                                                                            |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `python-hwpx` 6.3.0, `python-pptx` 1.0.2, `markitdown` 0.1.7, `openpyxl` 3.1.5, `xlsxwriter` 3.2.9, `pymupdf` 1.28.2, `pypdf` 6.16.2                                    |
| `beautifulsoup4` 4.15.0, `soupsieve` 2.9.2, `lxml` 6.1.3, `markdownify` 1.2.3, `magika` 0.6.3, `tabulate` 0.10.0, `et-xmlfile` 2.0.0                                    |
| `edge-tts` 7.2.7, `onnxruntime` 1.20.1, `coloredlogs` 15.0.1, `humanfriendly` 10.0, `flatbuffers` 25.12.19, `websocket-client` 1.9.2, `pyreadline3` 3.5.6, `pip` 26.2.1 |

이 패키지들이 isaacsim 때문에 들어온 것이 아니라는 근거: 사고 당시 pip의 `Successfully installed` 목록에 없다.
영향: 2026-09-21에 이 세션의 PowerShell에서 `(Get-Command python).Source`가 `...\hermes-agent\venv\Scripts\python.exe`였고, 그 python으로 `hwpx`, `pptx`, `markitdown`, `openpyxl`, `fitz`(pymupdf), `pypdf`, `bs4`, `lxml`을 import하면 모두 `ModuleNotFoundError`였다. 이름만 쓴 `python`으로 문서 라이브러리를 부르는 스킬(hwpx, pptx, xlsx, pdf 처리 등)이 있다면 실패한다. 어떤 스킬이 실제로 이 python을 쓰는지는 확인하지 못했다.
일부는 hermes가 처음 쓸 때 스스로 다시 깐다(`tools/lazy_deps.py`의 `tts.edge`=edge-tts, `onnxruntime`). 나머지는 lazy 목록에 없어 자동으로 돌아오지 않는다.

제안 복구 명령 (**아직 실행하지 않았고 검증도 못 했음**. hermes-agent 환경 수정은 제가 하면 자동 차단되므로 사용자가 직접 실행). `uv export`로 만든 constraints 파일이 hermes의 고정 버전을 지켜준다:

```powershell
cd "C:\Users\kylhs\AppData\Local\hermes\hermes-agent"
$py = "C:\Users\kylhs\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe"
$uv = "C:\Users\kylhs\AppData\Local\hermes\bin\uv.exe"
& $uv export --frozen --extra all --no-hashes --no-emit-project -o "$env:TEMP\hermes-constraints.txt"
& $uv pip install --python $py -c "$env:TEMP\hermes-constraints.txt" `
  python-hwpx==6.3.0 python-pptx==1.0.2 markitdown==0.1.7 openpyxl==3.1.5 xlsxwriter==3.2.9 `
  pymupdf==1.28.2 pypdf==6.16.2 beautifulsoup4==4.15.0 lxml==6.1.3 markdownify==1.2.3 `
  magika==0.6.3 tabulate==0.10.0 edge-tts==7.2.7 onnxruntime==1.20.1 websocket-client==1.9.2
```

실행 후 `& $py -c "import hwpx, pptx, markitdown, openpyxl, fitz, pypdf, bs4, lxml"`로 확인하고, hermes 고정 버전(cryptography 48.0.1, pydantic 2.13.4)이 유지되는지 다시 본다. 추후 문서 스킬용 패키지는 hermes venv가 아니라 별도 환경에 두는 편이 안전하다.

**그 밖의 잔여 항목**

- uv가 잘못 만든 별도 폴더 `C:\Users\kylhs\AppData\Local\hermes\hermes-agent\.venv`가 남아 있다. hermes-agent 사용에는 영향이 없으나 삭제하는 것이 좋다(사용자가 직접).
- hermes-agent 프로세스는 2026-09-21 09:56에 새로 시작된 것으로 보인다(이전 PID 1480은 사라짐). 동작 상태 자체는 확인하지 못했다(`log.txt`가 비어 있음).

### 8.3 이 머신에서 파이썬을 부를 때의 규칙

- `python`, `pip`를 이름만으로 호출하지 않는다. PATH 앞이 hermes-agent venv일 수 있다.
- PowerShell에서 `conda.bat activate`는 효과가 없다. 대신 인터프리터 전체 경로를 쓴다.
- `isaaclab.bat`은 `CONDA_PREFIX` 환경변수만 있으면 그 환경의 python을 쓴다(`conda` 명령 불필요). Git Bash에서 부를 때는 `cmd //c "C:\IsaacLab\isaaclab.bat ..."` 형태로, `cd /d ... && ...` 같은 복합 명령은 따옴표 처리가 깨져 실패했으므로 전체 경로 단일 명령으로 부른다.
- 콘솔이 cp949라 새 스크립트는 stdout을 ASCII로 유지한다.

---

## 9. 자주 쓰는 명령

```bash
# 루트 2D 시뮬 (Git Bash 기준, 저장소 루트에서)
RPY="./.venvs/MA-SLAM-Goal-Selection/Scripts/python.exe"
$RPY train.py --total-updates 2000 --eval-interval 25
$RPY train.py --spawn-mode clustered --total-updates 2500
$RPY visualize_episode.py --checkpoint checkpoints/best_masked_ippo_frontier.pth --policy trained --gif --out-dir visualizations/trained_ep
$RPY visualize_episode.py --policy frontier --steps 100 --gif --out-dir visualizations/frontier_ep
$RPY analyze_logs.py --out-dir analysis_outputs

# 3D 월드 렌더 (로봇 USD 불필요)
CONDA_PREFIX="C:\Users\kylhs\miniconda3\envs\env_isaaclab" \
  cmd //c "C:\Users\kylhs\miniconda3\envs\env_isaaclab\python.exe isaac_marl\scripts\screenshot_world.py --robot proxy"

# isaac_marl 테스트
C:/Users/kylhs/miniconda3/envs/env_isaaclab/python.exe -m pytest isaac_marl/tests -q
```
