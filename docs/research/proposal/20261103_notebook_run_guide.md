---
tags: [MA-SLAM, IoTJ, notebook, execution-guide]
date: 2026-11-03
---

# 다음 연구와 노트북 실행 안내

2026-11-03 추가 요청으로 새 지도 학습과 실시간 모니터링이 확장되었다. **현재 실행 순서와 셀 위치는 [[projects/MA-SLAM-Goal-Selection/docs/research/proposal/20261103_external_training_visual_guide|새 지도 학습·시각화 안내]]를 따른다.** 아래는 TASK-140 시점의 준비/4대 smoke 전용 경로 기록이며 현재 셀 위치·기능 안내로 사용하지 않는다.

현재는 실험 장비를 연결하고 작동 여부를 확인하는 단계에 해당한다. 통신 지연을 계산하고 여러 로봇이 알아낸 공간을 중복 없이 세는 코드는 마련했다. 그러나 중계 로봇 덕분에 탐사가 더 빨라졌다는 결론은 아직 없다. 기존 3대·4결정 진단은 양쪽 모두 이동했고 최종 탐사율이 약 18.93%로 같았다. 유용한 중계 위치가 만들어진 진단도 아니므로 효과의 존재나 부재를 판정하지 않는다.

연구 계획은 [[projects/MA-SLAM-Goal-Selection/docs/plans/2026-11-03-iotj-next-research-plan|IoT-J 다음 연구 실행계획]]이다. 4대에서 배선과 비용을 점검하고, 전송 시간 단위·비학습 기준선·평가기와 프로토콜을 검증하고 고정한 뒤, 16대와 64대 각각에서 같은 정책의 forwarding ON/OFF를 짝 맞춰 비교한다. 16/64 모두 주 규모다. 128대는 선택적 탐색이다. 2D ideal-SLAM 결과이며 실제 무선·배터리·3D 물리 성능을 뜻하지 않는다.

## 지금 실행할 노트북과 셀

파일은 `notebooks/06_train_external_maps.ipynb`다. 커널은 **MA-SLAM 2D (env_2dsimul)**을 선택한다. 아래 번호는 Markdown을 포함해 맨 위부터 세는 1-based 셀 위치다. 실행 횟수인 `[1]` 번호와 다르다. 셀 ID를 함께 적어 삽입 후에도 식별할 수 있게 했다. 맨 앞 퀵스타트만 실행한다.

| 순서 | 셀 위치 | 셀 ID | 실행 결과 |
|---|---:|---|---|
| 1 | 3 | `iotj-setup` | 프로젝트와 Python, 패키지 존재 확인 |
| 2 | 5 | `iotj-settings` | 기본 16대·density_matched와 모든 실행 스위치 False 설정 |
| 3 | 7 | `iotj-plan` | 선택된 train/validation 지도만 읽어 독립 산업 선택과 preflight를 대조 |
| 4 | 9 | `iotj-prepare` | 기본값이면 폴더 생성·준비본 검증을 생략 |
| 5 | 11 | `iotj-launch` | 기본값이면 명령 상태만 표시하고 학습·로그 감시를 생략 |

**지금의 다음 행동은 3 → 5 → 7번 셀이다.** 이 기본 경로는 실제 커널에서 통과했다. 기본 선택은 train 9개, validation 3개다. 정적 메모리 추정은 실측 peak가 아니다. test/OOD NPZ, 환경 생성·reset·step, GPU, 학습과 평가는 실행하지 않는다.

## 준비 폴더를 만들 때

먼저 3·5·7번을 실행한다. 다음으로 별도 셀 또는 현재 커널에서 `Q_PREPARE=True`, `Q_VALIDATE_PREPARED=True`를 지정하고 9번만 실행한다. 5번 전체를 다시 실행하면 스위치와 `Q_RUN_DIR`가 기본값으로 초기화되므로 주의한다. 새 UUID 폴더는 `runs/active_exploration/iotj_smoke/` 아래에 만들어진다. 16대 선택은 이 준비·검증까지다.

준비본에는 지도·소스·설정과 산업 선택 sidecar hash를 기록한다. helper의 `verify`가 이 추가 sidecar를 검사한다. 일반 CLI 검증만으로 sidecar까지 검사했다고 해석하지 않는다. 현재 실제 지도에 대한 준비 폴더 생성은 수행하지 않았고, 임시 합성 fixture에서 준비·검증·변경 거부를 확인했다.

## 이후 4대 공학 점검

일회성 CPU smoke 경로는 마련했다. 본 학습이 아니다. 실행 전 wall-clock 중단 기준과 자원 관찰 방법을 정하고 기록한다. 현재 코드는 업데이트·rollout·episode 길이를 제한하지만 별도 wall-clock watchdog은 제공하지 않는다. 이를 과학적 예산으로 사용하지 않는다.

사용자가 이 제한 실행을 시작할 때는 5번에서 `Q_TEAM=4`로 바꾼 뒤 5 → 7번을 다시 실행하고, 새 4대 준비본을 9번에서 만든다. 예산은 CPU 2 updates, rollout 16, episode 최대 32, PPO epoch 1이다. 16대 준비본을 smoke로 재사용하지 않는다. 이후 `Q_LAUNCH_SMOKE=True`로 지정하고 11번을 실행한다. 16대·64대 본 학습은 이 경로가 제공하지 않는다.

학습을 시작하면 새 run에 `notebook_smoke_handle.json`으로 run·log 경로와 PID, 시작 시각을 기록한다. **로그만 다시 보려면 `Q_LAUNCH_SMOKE=False`, `Q_WATCH=True`로 바꾸고 11번을 실행한다.** 커널 재시작 후에는 3·5번을 실행하고, `Q_RUN_DIR`를 보관한 run의 절대 경로로 지정한 뒤 같은 스위치로 11번을 실행한다. 기존 로그 끝부분만 읽으며 학습을 다시 시작하거나 프로세스 생존을 보장하지 않는다. 반복 실행하면 로그가 갱신된다. 공용 plot helper의 다른 run 곡선을 섞지 않는다.

## 기존 진단 결과를 확인할 때

`notebooks/07_component_task_environments.ipynb`에서 3번 `iotj07-setup` → 5번 `iotj07-evidence`를 실행한다. 기존 TASK-127 결과와 당시 source hash의 현재 일치 여부를 표시한다. 7번 `iotj07-run`은 `RUN_MOVING_DIAGNOSTIC=False`가 기본이며 새 이동을 만들지 않는다. 명시적으로 True로 바꾸면 3대·H=4의 제한 진단을 새 UUID 결과 폴더에서 실행한다. 이는 비용·효과 확증이 아니다.

06번의 12번 셀, 07번의 8번 셀 이후는 구형 참고 영역이다. 전체 Run All 경로로 사용하지 않는다. 기존 환경 reset은 06번 73번 셀, 07번 90번 셀의 `RUN_SNAPSHOT=False` 뒤에 남아 있고, 기존 평가는 별도 `RUN_EVALUATION` 뒤에 있다. 기존 held-out 카탈로그 미리보기도 `SHOW_HELDOUT_PREVIEW=False` 뒤로 묶었다. 01번은 기존 공유 checkpoint를 쓰는 실행 셀이 남아 있으므로 이번 연구의 실행 진입점으로 사용하지 않는다.

## 확인 범위

공식 `nb-cli` 0.0.10으로 편집했고, 지정 커널에서 06번 새 퀵스타트와 07번 새 진단 절의 기본 경로를 실행했다. 새 helper fixture 테스트 9개가 통과했다. 기존 셀의 허용된 변경 외 source·출력·셀 metadata 보존과 모든 코드의 구문을 nb 출력으로 대조했다. 전체 notebook metadata는 nb JSON 출력에 노출되지 않아 독립 비교하지 않았다. 본 학습, smoke, 새 이동 진단, 실제 지도 준비본 생성과 확증/OOD 평가는 실행하지 않았다.
