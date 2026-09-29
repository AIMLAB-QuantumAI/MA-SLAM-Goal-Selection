#!/bin/bash
# =============================================================================
#  4_setup_marl.sh — catkin_ws_exploration 구성 + 빌드 (컨테이너 *내부*에서 실행)
#
#  Deploy 번들에서 소스를 풀어 ~/catkin_ws_exploration 를 만들고 catkin_make 한다.
#  (모든 소스가 Deploy 안에 있어 Deploy 만 배포하면 됨 — 외부 /mnt/MultiRRT 경로 의존 없음.)
#
#  포함 패키지:
#    - aws-robomaker-{small-house,bookstore}-world : Gazebo 월드 (git clone, public)
#    - multi-robot-rrt-exploration-noetic          : marl_assigner + frontier + ros_multi_locobot(런치/rviz)
#                                                    ← Deploy/src/*.tar.gz 에서 추출 (.git·ros_multi_tb3 제외)
#    - global_planner (오버레이)                    : GridPath::getPath SIGSEGV 패치  ← Deploy/src_overlay 에서 copy
#    - m-explore-noetic/map_merge (오버레이)        : 정렬 패치된 map_merge (known-init-pose 월드좌표 합성)
#                                                    ← Deploy/src_overlay 에서 copy. apt 2.1.4 를 덮어씀(정렬 버그 수정)
#
#  전제: 베이스 이미지에 interbotix_ws(LoCoBot) + stretch_ros 가 이미 있어야 한다.
#  사용:  bash /mnt/MultiRRT/Deploy/4_setup_marl.sh
# =============================================================================
set -euo pipefail

# ---- Deploy 위치 확인 (스크립트 위치에서 자동 감지 → 프롬프트로 확인/변경) ----
#   DEPLOY=/경로 로 미리 지정하면 묻지 않음. 비대화형(EOF)이면 자동감지값 사용.
_default_deploy="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
if [ -z "${DEPLOY:-}" ]; then
  printf "[setup] Deploy 위치 [%s]: " "$_default_deploy"
  read -r _ans || _ans=""
  DEPLOY="${_ans:-$_default_deploy}"
fi
[ -d "$DEPLOY" ] || { echo "[setup] Deploy 경로가 없습니다: $DEPLOY"; exit 1; }
[ -f "$DEPLOY/src/multi-robot-rrt-exploration-noetic.tar.gz" ] || {
  echo "[setup] 번들 tar 가 없습니다: $DEPLOY/src/multi-robot-rrt-exploration-noetic.tar.gz"; exit 1; }
echo "[setup] Deploy = $DEPLOY"
WS=~/catkin_ws_exploration

source /opt/ros/noetic/setup.bash

echo "[setup] 1) src 디렉토리"
mkdir -p "$WS/src"
cd "$WS/src"

echo "[setup] 2) AWS Gazebo 월드 (git clone, 있으면 skip)"
[ -d aws-robomaker-small-house-world ] || git clone https://github.com/aws-robotics/aws-robomaker-small-house-world.git
[ -d aws-robomaker-bookstore-world  ] || git clone https://github.com/aws-robotics/aws-robomaker-bookstore-world.git

echo "[setup] 3) multi-robot-rrt-exploration-noetic (Deploy 번들 tar 에서 추출)"
rm -rf multi-robot-rrt-exploration-noetic
tar xzf "$DEPLOY/src/multi-robot-rrt-exploration-noetic.tar.gz" -C "$WS/src"

echo "[setup] 4) global_planner 오버레이 (Deploy 번들에서 copy — GridPath 패치)"
rm -rf global_planner
cp -rf "$DEPLOY/src_overlay/global_planner" global_planner

# ---- m-explore-noetic/map_merge 오버레이 (★ 정렬 패치된 map_merge) ----
#   apt ros-noetic-multirobot-map-merge(2.1.4) 는 known-init-pose 다로봇 병합에서 grids↔transforms
#   짝이 어긋나(맵 미발행 로봇의 NULL grid 포함) 합친 /map 이 어긋난다. 이 오버레이(2.1.5)는
#   ① robot_name 정렬로 결정적 순서, ② NULL grid skip 으로 짝 유지, ③ known-init-pose 시 각 격자
#   info.origin(미터 월드좌표) 기준으로 셀을 직접 합성(composeGridsWorldStamp) — OpenCV warp 의
#   Y축/픽셀 변환 어긋남을 회피. catkin overlay 라 빌드되면 ROS_PACKAGE_PATH 상 apt 2.1.4 를 덮어쓴다.
#   (explore 서브패키지는 CATKIN_IGNORE 로 빌드 제외 — map_merge 만 필요.)
if [ -d "$DEPLOY/src_overlay/m-explore-noetic" ]; then
  echo "[setup] 4-b) m-explore-noetic/map_merge 오버레이 (정렬 패치된 map_merge)"
  rm -rf m-explore-noetic
  cp -rf "$DEPLOY/src_overlay/m-explore-noetic" m-explore-noetic
else
  echo "[setup] !! 경고: src_overlay/m-explore-noetic 없음 → apt map_merge 2.1.4 사용(병합 어긋날 수 있음)"
fi

echo "[setup] 5) env setup 스크립트 배치"
cp -f "$DEPLOY/env/setup_4robots_exploration.sh" "$WS/setup_4robots_exploration.sh"

echo "[setup] 6) catkin_make"
cd "$WS"
[ -f ~/interbotix_ws/devel/setup.bash ] && source ~/interbotix_ws/devel/setup.bash
catkin_make
echo "[setup] 완료 ✓  →  build/devel 생성. 다음: bash $DEPLOY/5_run_marl.sh"
