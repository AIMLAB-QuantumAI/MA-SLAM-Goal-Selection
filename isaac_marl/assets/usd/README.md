# USD 에셋

Isaac Lab용 로봇·월드 USD 모음이다. `config.yaml`에 따르면 Isaac Lab `UrdfConverter`가 2026-06-10에 생성한 변환물이며,
원본 URDF는 다른 머신(`/workspace/rrt_marl/import/stretch.isaac.urdf`)에 있었다.

## 출처와 무결성

| 항목 | 값 |
|---|---|
| 원본 위치 | `C:\Users\kylhs\Downloads\usd\usd`(`usd.zip`을 풀면 `usd/usd`로 한 번 더 중첩됨. 안쪽 폴더를 그대로 복사) |
| 복사일 | 2026-09-21 |
| 규모 | 23개 파일, 60.6 MB |
| 검증 | 원본과 복사본의 sha256이 파일마다 일치함을 확인. 체크섬은 [`SHA256SUMS.txt`](SHA256SUMS.txt) |
| 원 제작자, 재배포 허용 여부 | **미확인** |

이 폴더에서 다음으로 무결성을 다시 확인한다.

```bash
sha256sum -c SHA256SUMS.txt
```

## 내용

| 경로 | 내용 |
|---|---|
| `locobot_wx250s.usd`, `stretch.usd` | 로봇 진입점 USD |
| `configuration/` | 로봇별 `*_base`, `*_physics`, `*_robot`, `*_sensor` 레이어(`stretch_base.usd`가 34 MB로 가장 큼) |
| `tesla_world.usd`, `tesla_world_textured.usd` | 월드 |
| `furniture/` | `box`, `monitor`, `table`과 텍스처 |
| `textures/` | 벽 텍스처 |
| `config.yaml`, `.asset_hash` | 변환 설정과 변환 시점의 해시 |

진입점 USD가 `configuration/` 등을 다른 파일로 참조할 수 있으므로 **디렉토리 구조를 그대로 유지**한다.

## git에서의 취급

바이너리는 추적하지 않는다(`.gitignore`). 재배포 허용 여부를 아직 확인하지 못해 `environment/`와 같은 방침을 따른다. 이 README와
`SHA256SUMS.txt`만 추적하므로 다른 머신에서는 같은 파일을 받은 뒤 위 명령으로 검증한다. 재배포가 확인되면 `.gitignore`의
`isaac_marl/assets/usd` 규칙을 지운다.

## 사용

```powershell
$env:LOCOBOT_USD = "$PWD\isaac_marl\assets\usd\locobot_wx250s.usd"
$env:STRETCH_USD = "$PWD\isaac_marl\assets\usd\stretch.usd"
```

이관만 했고 Isaac Lab에서 열어 확인하지는 않았다. 링크·관절 이름을 `tasks/active_slam_lowlevel/robots.py`의 `WHEEL_JOINTS`와
`env.py`의 라이다 `prim_path`에 맞추는 검증이 남아 있다([`../README.md`](../README.md) 참고).

## 저장 위치에 대해

외부에서 내려받은 데이터는 `D:\AIMLAB\`으로 미러링하는 프로젝트 규칙이 있다. 이번 이관은 프로젝트 내부 경로에 두기로 했고 규모가
60.6 MB로 작다. D: 미러가 필요하면 같은 상대 경로로 복사하고 이 폴더에는 README만 남기면 된다.
