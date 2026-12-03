# Active SLAM RL → Isaac Lab 이행 작업 요약

작성일: 2026-06-29

이 문서는 `active_slam_rl_v3` 저장소에 대해 수행한 작업을 요약합니다. 목표는 (1) Deploy에 정의된
환경을 **Isaac Lab 환경으로 이행하는 작업을 준비**하고, (2) 코드 리뷰 기반으로 **CLAUDE.md**를
작성하며, (3) 반복 작업을 **스킬**로 정리하는 것이었습니다. 진행 중 사용자 요청으로 **Deploy의 3D
Gazebo 월드를 Isaac Lab에서 재현하고 로봇을 렌더링**하는 작업이 추가되었습니다.

---

## 1. 배경: 저장소 구조 파악

코드 리뷰 결과, 동일한 협동 active-SLAM 과제가 **여러 곳**에 구현되어 있음을 확인했습니다.

| 서브시스템 | 위치 | 시뮬 | RL | 액션 / 관측 |
|---|---|---|---|---|
| 루트 2D 시뮬 | `env.py`/`train.py`/`model.py` | Numba 2D 그리드월드 | Masked IPPO | MultiDiscrete 셀 목표 · map obs `[A,5,H,W]` |
| Deploy 런타임 | `deploy/marl/marl_explore/` | 2D 그리드월드(벡터화) | MAPPO/CTDE (skrl) | K=32 프론티어 + IDLE · 470-d obs |
| 기존 Isaac 과제 | `C:\IsaacLab\...\direct\active_slam_marl\` | Isaac, **이상화 내비**(물리 없음) | IPPO/MAPPO | 목표 `(x,y,θ)` · 141-d obs |
| **`isaac_marl` (신규)** | 저장소 `isaac_marl/` | Isaac, **실제 물리** | MAPPO (skrl) | **저수준** base `[v,ω]` · lidar/occupancy obs |

- 물리 상수의 정전(正典, single source of truth)은 [deploy/marl/marl_explore/config.py](../../deploy/marl/marl_explore/config.py).
- `deploy/README.md` §1.11이 "2D 학습 → Isaac Sim 학습"을 권고하며, 신규 `isaac_marl`가 그 저수준 물리 버전입니다.

### 주요 발견
- **이미 성숙한 Isaac Lab 과제가 존재**했음: `Isaac-ActiveSLAM-Frontier-4A-Direct-v0` (이상화 goal-only).
  사용자 결정에 따라 이를 직접 수정하지 않고, 저수준 물리 버전을 **저장소 내 독립 패키지**로 신규 구축.
- **Deploy 월드 에셋은 번들되어 있음**: `deploy/tesla_assets/worlds/tesla_world_ketg_4` (확장자 없는 SDF).
- **로봇 3D 메시는 저장소/디스크에 없음**: LoCoBot/Stretch 메시는 컨테이너에 설치되는 ROS 패키지에만 존재.
- 이 PC는 **Omniverse 에셋 서버/인터넷 오프라인**이라 클라우드 USD(GroundPlane, Jetbot 등)를 받을 수 없음.

---

## 2. CLAUDE.md (저장소 루트)

[CLAUDE.md](../../CLAUDE.md) 작성 — 공식 가이드 형식(간결, 자동 로드). 포함 내용:
- 4개 서브시스템 개요 + Isaac 이행 목표
- 환경 설정(루트 시뮬용 / Isaac용 `env_isaaclab`), 자주 쓰는 명령
- 아키텍처 포인터, 코드 컨벤션, **shared-spec 규칙**(물리 상수는 `config.py`가 정전)
- 스킬 목록 및 **gotchas**(아래 §6과 동일)

---

## 3. 스킬 (`.claude/skills/`)

반복 작업을 자동 호출 가능한 Agent Skill로 정리.

| 스킬 | 용도 |
|---|---|
| `spec-sync` | 루트/deploy/`isaac_marl` 사이 **물리 상수 드리프트 검사**. `check_spec.py` 동봉. **검증: in sync** |
| `train-run` | `train.py` 학습 실행(시드/스폰모드/프리셋, 런 명명 표준화) |
| `viz-compare` | `visualize_episode.py`로 trained/frontier/random 정책 비교(GIF + 표). `run_compare.py` 동봉 |
| `analyze-run` | `analyze_logs.py`로 `runs/` 요약·학습곡선 플롯 |

---

## 4. `isaac_marl` 패키지 (신규, 저수준 물리 active-SLAM)

pip 설치 가능한 Isaac Lab 외부 과제. 과제 ID **`Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0`**
(4 에이전트: LoCoBot ×3 + Stretch ×1). **등록 검증 완료.**

```
isaac_marl/
  isaac_marl/
    shared_spec.py        # Deploy config.py에서 물리 상수 재노출(중복 선언 금지)
    world_sdf.py          # tesla_world_ketg_4 SDF → 3D Isaac 박스 콜라이더로 재구성
    scene_build.py        # 공용 씬 빌더(월드 + fleet 프록시 로봇)
    tasks/active_slam_lowlevel/
      env.py / env_cfg.py # DirectMARLEnv: [v,ω] 저수준 제어 + 레이캐스트 lidar + occupancy
      robots.py           # LoCoBot/Stretch ArticulationCfg + diff-drive 변환
      occupancy.py        # 벡터화 belief occupancy 그리드(active-SLAM 신호)
      agents/skrl_{mappo,ippo}_cfg.yaml
  scripts/
    screenshot_world.py   # 자동 캡처(월드+로봇 → PNG)
    view_world.py         # 인터랙티브 뷰어(직접 카메라 이동 + P로 스크린샷)
    train.py / play.py    # Isaac Lab skrl 러너에 위임
  assets/README.md  README.md  pyproject.toml  outputs/
```

### Deploy 3D 월드 재구성 (`world_sdf.py`)
- `tesla_world_ketg_4` SDF를 파싱해 **221개 박스 콜라이더**의 world-frame 3D 포즈(model→link→collision
  합성)와 크기를 추출 → Isaac `CuboidCfg`로 스폰. 외부 메시/USD 불필요(인라인 박스 기반).

### 로봇
- 실제 LoCoBot/Stretch 메시가 없으므로, `config.py`의 `COSTMAP`/`LIDAR` 치수에 맞춘 **치수-정확 대체
  모델**(LoCoBot=둥근 디프드라이브+360° lidar, Stretch=키 큰 리프트 마스트+암+낮은 lidar)을 생성.
- 실제 메시는 interbotix/stretch URDF를 Isaac URDF 임포터로 변환해 `LOCOBOT_USD`/`STRETCH_USD`로 연결 가능.

---

## 5. 렌더링 결과물 (`isaac_marl/outputs/`)

GUI 모드 Isaac Lab에서 실제로 렌더링·캡처해 산출:

| 파일 | 내용 |
|---|---|
| `deploy_world_proxy.png` | 복도 교차점의 로봇(hero 뷰) |
| `deploy_world_top.png` | 전체 맵 탑뷰 + fleet |
| `deploy_fleet_top.png` | 탑뷰, LoCoBot ×3 vs Stretch ×1 구분 |
| `deploy_stretch.png` | Stretch 근접(리프트 마스트 + 암) |

![전체 맵 탑뷰](../../isaac_marl/outputs/deploy_world_top.png)

![로봇 hero 뷰](../../isaac_marl/outputs/deploy_world_proxy.png)

### 실행 명령
```bat
conda activate env_isaaclab
pip install -e isaac_marl

:: 자동 캡처
python isaac_marl\scripts\screenshot_world.py --view top
python isaac_marl\scripts\screenshot_world.py --view hero --spawn_index 3

:: 인터랙티브 뷰어 (직접 카메라 이동 후 P로 스크린샷)
python isaac_marl\scripts\view_world.py --view fleet
```

---

## 6. 알아둘 점 (gotchas)

- **이미지 캡처는 GUI 모드에서만 동작** (Isaac Sim 5.1 헤드리스 replicator/synthetic-data 버그). 캡처 후
  GUI `close()`가 오래 멈출 수 있어 `screenshot_world.py`는 저장 직후 `os._exit`로 빠르게 종료.
- **에셋 서버 오프라인**: `GroundPlaneCfg`·Nucleus USD 사용 불가 → 절차적 프리미티브 사용. Deploy 월드는 무에셋.
- **콘솔 cp949**(한글 윈도우): 스크립트 stdout은 ASCII만 사용(스킬 스크립트가 이 규칙 준수).
- **editable 패키지 cwd 그림자**: 저장소 루트에서 `python -c "import isaac_marl"`는 외부 `isaac_marl/`
  디렉터리(네임스페이스)로 잡혀 과제 등록 실패 → import 검사는 중립 디렉터리(`%TEMP%`)에서 수행.
- Isaac Lab은 **2.x**(`isaaclab` 네임스페이스). 공용 `C:\IsaacLab` 설치는 수정하지 않음.

---

## 7. 검증 상태

- ✅ Deploy 월드 3D 재구성(221 박스) + 로봇 Isaac 렌더링 (위 PNG)
- ✅ 과제 gym 등록 (`Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0`), `pip install -e` 성공
- ✅ `spec-sync` 물리 상수 일치(in sync), 전체 신규 `.py` 컴파일 통과
- ✅ 인터랙티브 뷰어/자동 캡처 동작

### 남은 작업(TODO)
- 실제 LoCoBot/Stretch USD 연결(현재 오프라인으로 대체 모델 사용)
- `env.py` fidelity: 환경별 월드 복제, ray→log-odds occupancy, 접촉 기반 충돌, reachable 면적 정규화,
  임포트된 USD에 맞춘 wheel-joint/base-link 이름
- 실제 학습 실행(로봇 USD 확보 후)

---

## 8. 변경/추가 파일 맵

- 루트: `CLAUDE.md`, `docs/work-summary.md`(본 문서)
- 스킬: `.claude/skills/{spec-sync,train-run,viz-compare,analyze-run}/`
- 패키지: `isaac_marl/**`
- (참고) 기존 Isaac 과제는 `C:\IsaacLab\source\isaaclab_tasks\isaaclab_tasks\direct\active_slam_marl\`
  에 있으며 수정하지 않았습니다.
