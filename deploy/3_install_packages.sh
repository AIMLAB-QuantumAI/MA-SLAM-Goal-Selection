#!/bin/bash
# =============================================================================
#  3_install_packages.sh — 로봇 인프라 + MARL 패키지 설치 (컨테이너 *내부*, root 에서 실행)
#
#  베이스 이미지(ROS Noetic+Gazebo+/root/tesla) 위에 두 가지를 설치한다:
#   ① 로봇 인프라: 시뮬레이터 init.sh (interbotix LoCoBot + create3 + ros1_bridge + gazebo 모델/월드)
#                 + stretch_ros clone  ← 원래 시뮬레이터 매뉴얼 §4 의 "cd tesla; source init.sh"
#   ② MARL 패키지: ROS 의존(map-merge/teb/…) + PyTorch(CPU)
#  ※ init.sh 는 여러 repo clone+빌드라 수십 분 소요·네트워크 필요. 중간에 묻는 게 있으면 응답할 것.
#
#  ★ CUDA 설치 없음: MARL 추론은 CPU(PyTorch CPU 빌드)로 동작한다. GPU/CUDA 는 Gazebo
#    렌더링 가속용이며, 그것은 *베이스 이미지* 수준의 문제(1_build_base_image.sh)이다.
#
#  사용:  bash /mnt/MultiRRT/Deploy/3_install_packages.sh
# =============================================================================
set -euo pipefail

# ---- Deploy 위치 확인 (스크립트 위치에서 자동 감지 → 프롬프트로 확인/변경) ----
#   DEPLOY=/경로 로 미리 지정하면 묻지 않음. 비대화형(EOF)이면 자동감지값 사용.
_default_deploy="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
if [ -z "${DEPLOY:-}" ]; then
  printf "[pkg] Deploy 위치 [%s]: " "$_default_deploy"
  read -r _ans || _ans=""
  DEPLOY="${_ans:-$_default_deploy}"
fi
[ -d "$DEPLOY" ] || { echo "[pkg] Deploy 경로가 없습니다: $DEPLOY"; exit 1; }
echo "[pkg] Deploy = $DEPLOY"

# ---- 1) 로봇 인프라 (시뮬레이터 README §4: interbotix LoCoBot + stretch) ----
source /opt/ros/noetic/setup.bash
if [ -f /root/interbotix_ws/devel/setup.bash ]; then source /root/interbotix_ws/devel/setup.bash; fi
echo "[pkg] 1) 로봇 인프라 (시뮬레이터 README §4)"
if rospack find interbotix_xslocobot_gazebo >/dev/null 2>&1; then
  echo "       interbotix 이미 설치됨 — skip"
elif [ -f /root/tesla/init.sh ]; then
  echo "       === 시뮬레이터 init.sh 실행 (interbotix LoCoBot + create3 + gazebo 모델/월드) ==="
  echo ""
  echo "   ************************************************************************"
  echo "   *  안내: 설치 도중 Interbotix 가 [y/n] 을 물으면  'y' (또는 'yes') 입력! *"
  echo "   *        (README §4.1) 프롬프트가 여러 번 나올 수 있으니 그때마다 y.     *"
  echo "   *        오래 걸림(여러 repo clone+빌드) · 네트워크 필요.                *"
  echo "   ************************************************************************"
  echo ""
  # source 아님(bash subprocess) — init.sh 종료가 이 스크립트/셸을 죽이지 않도록. 프롬프트는 사용자에게 전달됨.
  # ★ '|| true': init.sh(xslocobot)가 비정상 종료코드로 끝나도 set -e 로 스크립트가 중단되지 않게 함
  #   (그래야 다음 stretch 블록까지 진행; 실제 설치 여부는 아래 검증에서 확인).
  bash /root/tesla/init.sh || echo "[pkg]    (init.sh 종료코드 비정상 — 계속 진행, 아래 검증으로 확인)"
else
  echo "[pkg] !! /root/tesla/init.sh 없음 — Multi-Agent-Simulator 베이스 이미지가 아닌 듯. 중단."; exit 1
fi

# ---- tesla_world_ketg_4 배치 (★ launch 가 쓰는 월드인데 시뮬레이터 repo 엔 없음 = 커스텀) ----
#   robot launch 의 world_path 기본값 = /root/tesla/worlds/tesla_world_ketg_4.
#   repo 엔 ketg/ketg_2 만 있어 init.sh 로는 안 깔림 → 없으면 gazebo 가 빈 월드를 로드(장애물 없음 →
#   라이다 max-range 링만, 탐사 불가). Deploy 번들에서 배치한다. (참조 모델 box/monitor/table/testbed_floor2 는 repo 에 있음)
if [ ! -f /root/tesla/worlds/tesla_world_ketg_4 ]; then
  echo "[pkg] 1-1) tesla_world_ketg_4 배치 (Deploy 번들 — repo 미포함 커스텀 월드)"
  mkdir -p /root/tesla/worlds
  cp -f "$DEPLOY/tesla_assets/worlds/tesla_world_ketg_4" /root/tesla/worlds/
  cp -f "$DEPLOY/tesla_assets/worlds/tesla_world_ketg_4" /usr/share/gazebo-11/worlds/ 2>/dev/null || true
fi
[ -f /root/tesla/worlds/tesla_world_ketg_4 ] || { echo "[pkg] !! tesla_world_ketg_4 배치 실패"; exit 1; }

# ---- Stretch2 (시뮬레이터 README §4.4) ----
#   catkin_ws_stretch2/src 에 stretch_ros + realsense_gazebo_plugin + stretch_tutorials 클론 후 빌드.
#   ★ stretch_ros '-b noetic' = 명시적 브랜치 핀(repo 기본 HEAD 도 noetic 이라 plain clone 도 동일하지만, 미래
#     기본브랜치 변경 대비해 고정). noetic·master 둘 다 stretch_gazebo 포함 — 브랜치 때문에 깨지지 않음.
#   ★ README §4.4 대비 교정(=시뮬레이터 repo 이슈로 보고): catkin_make 1회 — README 는 2회(빈 src 초기빌드
#     → 본빌드)이고, 첫 'cd ws루트 → stretch_tutorials clone → 빈 빌드' 는 src 가 아니라 무의미·중복 → 생략.
#   ★ realsense_gazebo_plugin 은 C++ → 빌드 필요(그래서 catkin_make). melodic-devel = noetic 브랜치가 없어서.
#   ★ 런타임 인식: setup_4robots_exploration.sh 가 catkin_ws_stretch2/devel 을 source → stretch_ros(소스) +
#     realsense_gazebo_plugin(.so) 가 ROS_PACKAGE_PATH/GAZEBO_PLUGIN_PATH 에 올라감. (별도 symlink 불필요)
if [ ! -d ~/catkin_ws_stretch2/src/stretch_ros/stretch_gazebo ]; then
  echo "[pkg] 1-2) Stretch2 설치 (README §4.4 — catkin_ws_stretch2 빌드)"
  mkdir -p ~/catkin_ws_stretch2/src
  cd ~/catkin_ws_stretch2/src
  [ -d stretch_ros ]             || git clone -b noetic https://github.com/hello-robot/stretch_ros
  [ -d realsense_gazebo_plugin ] || git clone -b melodic-devel https://github.com/pal-robotics/realsense_gazebo_plugin
  [ -d stretch_tutorials ]       || git clone https://github.com/hello-robot/stretch_tutorials.git
  cd ~/catkin_ws_stretch2
  rosdep install --from-paths src --ignore-src -r -y || echo "[pkg]    (rosdep 일부 실패 — 계속)"
  catkin_make -DCATKIN_ENABLE_TESTING=OFF -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    || echo "[pkg]    (catkin_ws_stretch2 빌드 일부 실패 — stretch_gazebo 소스는 사용 가능)"
fi
# 검증
source /opt/ros/noetic/setup.bash
if [ -f /root/interbotix_ws/devel/setup.bash ]; then source /root/interbotix_ws/devel/setup.bash; fi
rospack find interbotix_xslocobot_gazebo >/dev/null 2>&1 || {
  echo "[pkg] !! interbotix 미설치 — init.sh 진행/(§4.1 y 입력) 확인 필요"; exit 1; }
[ -d ~/catkin_ws_stretch2/src/stretch_ros/stretch_gazebo ] || { echo "[pkg] !! stretch_ros(stretch_gazebo) 누락"; exit 1; }
echo "[pkg]    로봇 인프라 OK (interbotix + stretch)"

echo "[pkg] 2) MARL ROS 의존 패키지 (apt)"
apt-get update
apt-get install -y --no-install-recommends \
  ros-noetic-multirobot-map-merge \
  ros-noetic-teb-local-planner \
  ros-noetic-octomap-rviz-plugins \
  ros-noetic-global-planner \
  ros-noetic-navigation \
  ros-noetic-realsense2-camera \
  ros-noetic-map-msgs \
  libopencv-dev \
  python3-sklearn python3-sklearn-lib \
  python3-pip python3-catkin-tools \
  build-essential git rsync vim
#  - multirobot-map-merge : 4대 로컬맵 → 전역 /map 병합 (marl_assigner 입력). ★ 단, 실제 실행은
#                           4_setup 의 m-explore-noetic 오버레이(정렬 패치된 2.1.5)가 이 apt(2.1.4)를 덮어씀.
#                           apt 본체는 런타임/메시지 의존성(map_msgs 등) 확보용으로 유지.
#  - map-msgs, libopencv-dev : ★ m-explore-noetic/map_merge 오버레이를 소스 빌드(4_setup)하는 데 필요한
#                           헤더. apt map_merge 바이너리만 깔면 dev 헤더(libopencv-dev)가 없어 빌드 실패함.
#  - teb-local-planner    : move_base 로컬 플래너
#  - octomap-rviz-plugins : RViz 표시
#  - global-planner       : 전역 플래너(우리 오버레이가 4_setup 에서 덮어씀 — 빌드 의존성 확보)
#  - sklearn              : frontier filter.py 클러스터링

echo "[pkg] 3) PyTorch (CPU) — user-site 설치"
#  ★ user-site(--user, /root/.local) 에 설치하는 이유:
#    frontier filter.py/boundary.py 는 '시스템 numpy 1.17'(np.typeDict 필요)을 써야 하고
#    (launch 가 PYTHONNOUSERSITE=1 로 강제), marl_assigner 만 user-site torch + numpy 1.24 를
#    쓴다. user-site 로 분리하면 둘이 충돌하지 않는다.
#  ★ --extra-index-url 사용(주의): --index-url 로 pytorch 인덱스만 보면 의존성(typing-extensions 등)도
#    거기 '최신'만 끌어와, Python 3.8 환경에서 typing-extensions 4.15(>=3.9 요구) 충돌이 난다.
#    --extra-index-url 로 PyPI 를 1순위로 두면 python_requires 에 맞는 3.8-호환 버전이 선택된다.
#    typing-extensions 는 3.8 마지막 호환판 4.12.2 로 명시 고정(재현성).
pip3 install --user --no-cache-dir \
  "typing-extensions==4.12.2" \
  torch==2.4.1+cpu \
  --extra-index-url https://download.pytorch.org/whl/cpu
pip3 install --user --no-cache-dir numpy==1.24.4

echo "[pkg] 완료 ✓  다음: bash $DEPLOY/4_setup_marl.sh"
