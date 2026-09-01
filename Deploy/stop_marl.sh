#!/bin/bash
# =============================================================================
#  stop_marl.sh — MARL 탐사/시뮬레이터 전체 정지 (5_run_marl.sh 가 띄운 모든 것 종료)
#
#  Gazebo + 로봇 스택 + 프론티어 파이프라인 + marl_assigner + RViz + roscore 까지
#  모두 내린다. (5_run_marl.sh 의 teardown 단계와 동일 — 재시작 없이 '정지'만)
#
#  사용:  bash /mnt/MultiRRT/Deploy/stop_marl.sh
# =============================================================================
set -u
SELF_TAG="stop_marl"
LEFTOVER_RE='gzserver|gzclient|rosmaster|roscore|roslaunch'
c(){ echo -e "\033[1;36m[marl-stop]\033[0m $*"; }
count_leftover(){ pgrep -af "$LEFTOVER_RE" 2>/dev/null | grep -v "$SELF_TAG" | wc -l; }

# 1) roslaunch 들에 SIGINT (graceful 종료 시도)
c "roslaunch SIGINT (graceful)..."
pkill -INT -f "bin/roslaunch" 2>/dev/null
for i in $(seq 1 10); do pgrep -f "bin/roslaunch" >/dev/null 2>&1 || break; sleep 1; done

# 2) 남은 것 강제 종료
c "잔여 프로세스 force-kill..."
for p in gzserver gzclient rtabmap map_merge move_base robot_state_publisher \
         controller_spawner spawner unpause_gazebo locobot_unstuck stretch_unstuck \
         cmd_vel_print scan_sanitize odom_relay base_footprint_tf set_locobot_arm_sleep \
         rrt_detector marl_assigner.py assigner.py filter.py boundary.py rviz \
         path_frame_relay stretch_scan_relay rosmaster roscore "bin/roslaunch"; do
  pkill -9 -f "$p" 2>/dev/null
done
sleep 2

# 3) 결과
if [ "$(count_leftover)" -eq 0 ]; then
  c "정지 완료 ✓ (gazebo/roscore/노드 모두 종료)"
else
  c "일부 잔여 — 확인:"; pgrep -af "$LEFTOVER_RE" | grep -v "$SELF_TAG"
fi
exit 0
