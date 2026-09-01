# 제어 속도와 BFS belief 경로 감사

## 1. 질문과 범위

이 문서는 TERRA-072 장기 physical 실행에서 로봇 이동이 느린 이유, BFS가 탐색되지 않은
UNKNOWN 셀을 통과하는지, inference에서 실제 map input이 무엇인지 읽기 전용으로 확인한다.
코드나 환경을 변경하지 않으며, 후속 ideal-motion 및 시각화 구현의 사전 근거다.

## 2. 확인된 사실

### 2.1 현재 이동 속도

`Isaac3DGoalConfig`의 nominal linear speed limit은 LoCoBot 3대가 `0.30 m/s`, Stretch가
`0.25 m/s`이고 option timeout은 8초다
(`isaac_marl/isaac_marl/integrations/isaac3d_goal/asset_contract.py:98`, `:106`).

하지만 follower는 항상 이 상한으로 전진하지 않는다. lookahead target에 대한 heading error로
`alignment=max(0, cos(error))`를 계산하고 `v=linear_gain*distance*alignment`를 사용한다. heading
error가 90도를 넘으면 `v=0`이며 그 뒤에만 speed limit으로 clamp한다
(`isaac_marl/isaac_marl/integrations/isaac3d_goal/goal_follower.py:129-140`). 이 body command가
wheel target으로 변환되고 PhysX wheel/contact dynamics가 실제 displacement를 결정한다
(`goal_follower.py:228-243`).

완료된 TERRA-072 held-out 720 decision을 cumulative distance와 option duration으로 다시
계산한 결과는 다음과 같다.

| 지표 | 값 |
|---|---:|
| non-IDLE robot-option | 2,742 |
| timed out / arrived | 2,733 / 9 |
| 로봇-option effective speed 평균 | 0.05543 m/s |
| 중앙값 / 90 percentile | 0.05767 / 0.11594 m/s |
| decision별 active-robot 평균속도 평균 | 0.05455 m/s |
| 설정 linear limit | 0.25–0.30 m/s |

따라서 “너무 느리다”는 관찰은 telemetry로 확인된다. 평균 effective speed는 nominal cap의
약 18–22%다. 원인으로 확인된 메커니즘은 heading alignment 감속, 코너에서의 zero-forward,
wheel/PhysX tracking, 8초 timeout의 결합이다. 각 요소의 개별 기여율은 이번 read-only 감사만으로
분리하지 않았다.

### 2.2 BFS는 UNKNOWN을 통과하지 않는다

Frontier 후보 자체는 FREE 셀 중 UNKNOWN에 인접한 셀이다. 실제 path traversable mask는 정확히
`(occupancy.belief == FREE) & occupancy.reachable_mask`로 만든다
(`isaac_marl/isaac_marl/integrations/isaac3d_goal/candidate_provider.py:190-204`). BFS는 이 mask가
true인 4-neighbor만 queue에 넣는다 (`candidate_provider.py:110-127`). predecessor를 따라
복원되는 path는 동일 BFS tree만 사용한다 (`candidate_provider.py:130-143`).

UNKNOWN은 `-1`, FREE는 `0`, OCCUPIED는 `1`로 서로 다른 값이다
(`isaac_marl/isaac_marl/integrations/isaac3d_goal/occupancy_projection.py:15-17`). belief update도
UNKNOWN을 RayCaster free ray에서 FREE로 단조 변경한다 (`occupancy_projection.py:169-220`).
따라서 생성 시점의 BFS path가 UNKNOWN 또는 OCCUPIED 셀을 포함할 수 없다.

5×7 synthetic belief의 UNKNOWN gap을 FREE 우회로로 둘러싼 독립 probe에서도 복원된 9개
path cell은 전부 FREE였고, 우회로 한 칸을 UNKNOWN으로 되돌리자 goal distance는 `-1`, path는
`None`이 됐다.

주의할 별도 사실은 follower의 실행 중 path validity check가 OCCUPIED만 차단한다는 점이다
(`goal_follower.py:177-185`). 현재 belief는 FREE에서 UNKNOWN으로 되돌아가지 않는 monotone
map이므로 이것이 UNKNOWN 통과를 허용하지는 않는다. 이후 동적/비단조 belief를 도입한다면 이
조건은 재검토해야 한다.

### 2.3 현재 inference map은 로봇별 local map이 아니다

현재 physical provider는 merged `GroundPlaneOccupancy` 전체를 128×128로 sampling해
free/unknown/occupied/robot-location 4개 channel을 한 번 생성한다
(`occupancy_projection.py:242-262`, `candidate_provider.py:282-290`). network adapter도 이
`map_features (B,4,128,128)`를 그대로 사용한다
(`isaac_marl/isaac_marl/active3d/policies/central_q/adapter.py:20-31`, `:86-94`).

즉 모델이 받는 것은 네 개의 독립 local SLAM map이 아니라 exact ideal-SLAM의 **공유 merged
belief 한 장**이다. 로봇별 정보는 pair features, scalar, type, scan에 있고 map tensor에는 네
robot location이 하나의 channel에 함께 표시된다. 후속 inference 화면은 이를 잘못 “4개의
local belief”라고 부르지 않고 다음을 함께 표시해야 한다.

1. 모델이 실제 소비하는 공유 4-channel merged map.
2. 같은 merged belief에서 잘라낸 네 robot-centric view.
3. 후보, 선택된 BFS path/goal, 그리고 path의 UNKNOWN/OCCUPIED cell count.

## 3. 후속 구현 결론

- 시각화는 policy input을 바꾸지 않는 inference-only instrumentation으로 분리한다.
- 이동 변경은 기존 PD/PhysX 모드를 보존한 별도 `ideal_path` task variant로 구현한다.
- `n`은 task-design parameter로 두고 초기 experiment 값은 `1.0 m/s`로 한다. canonical
  physical `V_MAX/W_MAX`를 바꾸지 않는다.
- ideal mode의 simulated option time은 동시 경로 중 최대 실제 이동거리 / `n`으로 계산하고,
  각 로봇은 알려진 FREE BFS polyline 위에서만 이동한다. 이 모드는 collision/wheel dynamics를
  모델링하지 않는다고 manifest와 telemetry에 명시해야 한다.
