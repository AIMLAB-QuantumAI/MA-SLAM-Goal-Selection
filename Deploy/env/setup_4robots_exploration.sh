#!/bin/bash
# Source before roslaunch ros_multi_locobot ...
# Order matters: interbotix first, then catkin_ws with --extend (else ROS_PACKAGE_PATH drops interbotix).
source /opt/ros/noetic/setup.bash
[ -f /root/interbotix_ws/devel/setup.bash ] && source /root/interbotix_ws/devel/setup.bash
# Stretch2 ws (README §4.4): stretch_ros + realsense_gazebo_plugin(.so) 을 ROS_PACKAGE_PATH/GAZEBO_PLUGIN_PATH 에 올림.
[ -f /root/catkin_ws_stretch2/devel/setup.bash ] && source /root/catkin_ws_stretch2/devel/setup.bash --extend
source /root/catkin_ws_exploration/devel/setup.bash --extend

#export ROS_PACKAGE_PATH="/root/catkin_ws_exploration/src:/root/interbotix_ws/src:/root/stretch_ros:/opt/ros/noetic/share:${ROS_PACKAGE_PATH:-}"
#export ROS_PACKAGE_PATH="/root/catkin_ws_exploration/src:/root/interbotix_ws/src:/root/stretch_ros:/opt/ros/noetic/share"

#cd ~/catkin_ws_exploration
#source /opt/ros/noetic/setup.bash
#source devel/setup.bash
export ROS_PACKAGE_PATH="$HOME/catkin_ws_exploration/src/multi-robot-rrt-exploration-noetic:$HOME/catkin_ws_exploration/src:$HOME/interbotix_ws/src:$ROS_PACKAGE_PATH"
#catkin_make -DCATKIN_WHITELIST_PACKAGES=ros_multi_locobot


export INTERBOTIX_XSLOCOBOT_BASE_TYPE="${INTERBOTIX_XSLOCOBOT_BASE_TYPE:-create3}"
# Keep Gazebo's default resource path (/usr/share/gazebo-11): dropping it leaves gzclient
# without the default rendering media and it aborts on startup (rendering::Camera
# "Assertion `px != 0' failed"). Prepend the interbotix package so LoCoBot's
# Custom/Interbotix material loads (otherwise the LoCoBots render white).
export GAZEBO_RESOURCE_PATH="$(rospack find interbotix_xslocobot_gazebo 2>/dev/null):/usr/share/gazebo-11:${GAZEBO_RESOURCE_PATH:-}"

# Terminal 1 (default: no world pause; Stretch fixed-arm URDF):
#   roslaunch ros_multi_locobot four_robots_ketg_rtabmap1.launch rviz:=true stretch_slam_method:=rtabmap
# Slow spawn (only if Stretch arm sim still blows up without exploration_fixed_arm):
#   roslaunch ... gazebo_paused:=true slam_start_delay:=32 unpause_delay:=16
#
# Preflight (robot launch must be running):
#   python3 $(rospack find rrt_exploration)/scripts/verify_locobot_exploration.py
#   rosrun rrt_exploration check_exploration_ready.py _robot_ns:=locobot_0
