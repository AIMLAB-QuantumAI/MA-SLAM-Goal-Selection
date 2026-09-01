#!/bin/bash
# =============================================================================
#  5_run_marl.sh — MARL 탐사 실행 (컨테이너 *내부*에서 실행)
#
#  로봇 스택(Gazebo + LoCoBot×3 + Stretch + rtabmap SLAM + move_base) 을 띄우고,
#  그 위에 프론티어 파이프라인 + 학습된 MARL 정책(marl_assigner) 을 올린다.
#  가중치는 미리 만들어진 체크포인트(Deploy/marl/weights/agent_4000.pt)를 load 한다.
#
#  옵션은 모두 환경변수로 덮어쓸 수 있다(README "실행 옵션" 참조). 예:
#    DRY_RUN=true ./5_run_marl.sh        # 정책 결정만 로그(주행X, 안전 검증)
#    CKPT=/path/agent_6000.pt ./5_run_marl.sh
#    DISPLAY=:10.0 ./5_run_marl.sh        # RViz 디스플레이 지정
# =============================================================================
set -u
DEPLOY=/mnt/MultiRRT/Deploy
SETUP="$HOME/catkin_ws_exploration/setup_4robots_exploration.sh"

# ---- 실행 옵션 (환경변수로 override) ----
PLANNER="${PLANNER:-global_planner/GlobalPlanner}"   # move_base 전역 플래너 (navfn/NavfnROS 도 가능)
CKPT="${CKPT:-$DEPLOY/marl/weights/agent_4000.pt}"   # MARL 가중치 (autoregressive 베스트)
MARL_PKG="${MARL_PKG:-$DEPLOY/marl}"                 # marl_explore(정책망+상수) 위치
DRY_RUN="${DRY_RUN:-false}"                          # true=결정만 로그, false=실제 주행
RVIZ="${RVIZ:-false}"; GUI="${GUI:-false}"           # 로봇 bringup 의 rviz/gazebo-gui (7단계서 MARL rviz 별도)
DEVICE="${DEVICE:-cpu}"                              # 정책 추론 디바이스 (배포=cpu)
export DISPLAY="${DISPLAY:-:10.0}"
export XAUTHORITY="${XAUTHORITY:-/root/.Xauthority}"
export ROS_MASTER_URI="${ROS_MASTER_URI:-http://localhost:11311}"

ROBOT_LAUNCH_LOG=/tmp/marl_robot.log
EXP_LAUNCH_LOG=/tmp/marl_exp.log
SELF_TAG="5_run_marl"
BOUNDARY_PTS=( "-12.0 -9.0" "12.0 -9.0" "12.0 7.5" "-12.0 7.5" )
LEFTOVER_RE='gzserver|gzclient|rosmaster|roscore|roslaunch'
c(){ echo -e "\033[1;36m[marl-run]\033[0m $*"; }
cw(){ echo -e "\033[1;33m[marl-run]\033[0m $*"; }
count_leftover(){ pgrep -af "$LEFTOVER_RE" 2>/dev/null | grep -v "$SELF_TAG" | wc -l; }

# 1) teardown (idempotent)
c "1) 기존 stack 정리 (SIGINT roslaunch + force-kill)..."
pkill -INT -f "bin/roslaunch" 2>/dev/null
for i in $(seq 1 12); do pgrep -f "bin/roslaunch" >/dev/null 2>&1 || break; sleep 1; done
for p in gzserver gzclient rtabmap map_merge move_base robot_state_publisher \
         controller_spawner spawner unpause_gazebo locobot_unstuck stretch_unstuck \
         cmd_vel_print scan_sanitize odom_relay base_footprint_tf set_locobot_arm_sleep \
         rrt_detector marl_assigner.py assigner.py filter.py boundary.py \
         path_frame_relay stretch_scan_relay rosmaster roscore "bin/roslaunch"; do
  pkill -9 -f "$p" 2>/dev/null
done
for i in $(seq 1 20); do [ "$(count_leftover)" -eq 0 ] && break; sleep 1; done
if [ "$(count_leftover)" -ne 0 ]; then cw "leftover 안 죽음:"; pgrep -af "$LEFTOVER_RE"|grep -v "$SELF_TAG"; exit 1; fi
c "   clean"; sleep 3
# stale rtabmap DB 삭제 — 누적되면 stretch rtabmap이 /stretch_0/map 을 못 내 → map_merge 연결 실패
#   → stretch 정지. (재시작 반복 시 핵심 원인)
rm -f /root/.ros/rtabmap_*.db 2>/dev/null && c "   stale rtabmap DB 삭제 (fresh SLAM)"

# 2) env
source "$SETUP" >/dev/null 2>&1
c "2) env sourced"

# 3) robot stack (segfault 시 1회 retry)
wait_robot_ready(){
  local models=0 i
  for i in $(seq 1 60); do
    grep -qi "Segmentation fault" "$ROBOT_LAUNCH_LOG" 2>/dev/null && { cw "   gazebo segfault"; return 1; }
    if rosnode list >/dev/null 2>&1; then
      models=$(rosservice call /gazebo/get_world_properties 2>/dev/null | grep -oE 'locobot_[0-9]|stretch_0' | sort -u | wc -l)
      [ "$models" -ge 4 ] && pgrep -x gzserver >/dev/null && { c "   gazebo + ${models}/4 robots up"; return 0; }
    fi
    sleep 2
  done
  cw "   timeout (got ${models:-0}/4)"; return 1
}
start_robot(){ c "3) robot stack 띄움 (rviz=$RVIZ gui=$GUI DISPLAY=$DISPLAY planner=$PLANNER)..."
  nohup roslaunch ros_multi_locobot four_robots_ketg_rtabmap1.launch \
    rviz:="$RVIZ" gui:="$GUI" stretch_slam_method:=rtabmap global_planner_plugin:="$PLANNER" \
    >"$ROBOT_LAUNCH_LOG" 2>&1 & disown; }
ATTEMPT=1
while :; do
  : > "$ROBOT_LAUNCH_LOG"; start_robot
  wait_robot_ready && break
  [ "$ATTEMPT" -ge 2 ] && { cw "robot stack 실패 — $ROBOT_LAUNCH_LOG 확인"; exit 1; }
  cw "   retry robot stack..."; pkill -INT -f "bin/roslaunch" 2>/dev/null; sleep 5
  for p in gzserver gzclient "bin/roslaunch" rosmaster roscore; do pkill -9 -f "$p" 2>/dev/null; done
  until [ "$(count_leftover)" -eq 0 ]; do sleep 1; done; sleep 3; ATTEMPT=2
done

# 4) settle + unpause + physics
c "4) 25s settle..."; sleep 25
c "   Gazebo unpause (force+verify)..."
for i in $(seq 1 20); do
  rosservice call /gazebo/unpause_physics "{}" >/dev/null 2>&1; sleep 0.5
  [ "$(timeout 3 rosservice call /gazebo/get_physics_properties 2>/dev/null | grep -oE 'pause: (True|False)')" = "pause: False" ] && { c "   unpaused ✓"; break; }
  sleep 0.5
done
gz physics --step-size 0.001 >/dev/null 2>&1
c "   10s SLAM 초기 map..."; sleep 10

# 4b) stretch 가 전역 map 트리에 연결될 때까지 대기 (marl 이 stretch SLAM 보다 먼저 시작돼 분리되는 것 방지)
c "4b) stretch 가 전역 map 에 연결될 때까지 대기 (최대 150s)..."
PYTHONNOUSERSITE=1 python3 - <<'PYGATE'
import sys, time, rospy, tf2_ros
rospy.init_node('stretch_map_gate', anonymous=True, disable_signals=True)
buf = tf2_ros.Buffer(); tf2_ros.TransformListener(buf)
t0 = time.time(); ok = False
while time.time() - t0 < 150:
    try:
        buf.lookup_transform('map', 'stretch_0/base_footprint', rospy.Time(0)); ok = True; break
    except Exception:
        rospy.sleep(2.0)
print('CONNECTED after %.0fs' % (time.time() - t0) if ok else 'TIMEOUT (150s) — stretch still unconnected')
sys.exit(0 if ok else 1)
PYGATE
if [ $? -eq 0 ]; then c "   stretch map 연결됨 ✓ — marl 탐색 시작"; else cw "   stretch map 연결 타임아웃 — 그래도 진행"; fi

# 5) MARL exploration (marl_assigner = 학습 정책)
c "5) MARL 탐색 띄움: dry_run=$DRY_RUN ckpt=$(basename $CKPT) marl_pkg=$MARL_PKG"
: > "$EXP_LAUNCH_LOG"
nohup roslaunch rrt_exploration four_robots_marl.launch \
  global_planner_plugin:="$PLANNER" dry_run:="$DRY_RUN" ckpt:="$CKPT" \
  marl_pkg:="$MARL_PKG" device:="$DEVICE" \
  >"$EXP_LAUNCH_LOG" 2>&1 & disown
for i in $(seq 1 25); do rosnode list 2>/dev/null | grep -q "^/marl_assigner$" && { c "   marl_assigner up (${i}s)"; break; }; sleep 2; done

# 6) boundary points (탐사 경계 4점)
c "6) boundary 4점 publish..."; sleep 2
for pt in "${BOUNDARY_PTS[@]}"; do
  x="${pt% *}"; y="${pt#* }"
  timeout 3 rostopic pub -1 /clicked_point geometry_msgs/PointStamped "header: {frame_id: 'map'}
point: {x: $x, y: $y, z: 0.0}" >/dev/null 2>&1
done

# 7) MARL 전용 RViz (전역경로 + frontier 표시)
MARL_RVIZ="$HOME/catkin_ws_exploration/src/multi-robot-rrt-exploration-noetic/ros_multi_locobot/rviz/four_robots_marl.rviz"
c "7) MARL RViz 띄움 (DISPLAY=$DISPLAY)..."
pkill -9 -x rviz 2>/dev/null; sleep 1
nohup rviz -d "$MARL_RVIZ" >/tmp/marl_rviz.log 2>&1 & disown
c "DONE. robot log: $ROBOT_LAUNCH_LOG  exp log: $EXP_LAUNCH_LOG"
