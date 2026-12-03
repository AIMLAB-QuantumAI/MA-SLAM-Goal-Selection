#!/bin/bash
# =============================================================================
#  2_run_container.sh — MARL 배포 컨테이너 생성/시작 (호스트에서 실행)
#
#  -v 로 호스트 폴더를 컨테이너에 link 한다. MARL 배포엔 /mnt 한 개면 충분:
#    /mnt/Shared2026 → /mnt   (MultiRRT 소스 + Deploy 번들 + 가중치가 여기 있음)
#  컨테이너 안에서는 /mnt/MultiRRT 에서 소스를 copy 해 catkin_ws 를 만든다.
#  (원래 레퍼런스의 /mnt/Shared→/mnt 마운트는 MARL 에 불필요해 제거. 필요하면 직접 -v 추가)
#
#  베이스 이미지(1단계에서 빌드)로 직접 컨테이너를 만든다. MARL 의존성은 컨테이너 안에서
#  3_install_packages.sh 로 설치한다(원래 시뮬레이터 매뉴얼 흐름과 동일).
#
#  사용:
#    ./2_run_container.sh                       # img_mas1.8-cuda 로 ct_marl2026 생성
#    IMAGE=img_mas1.8 ./2_run_container.sh       # 비-CUDA 베이스로
#    USE_GPU=0 ./2_run_container.sh              # GPU 플래그 없이(무 GPU 환경)
#    PRIVILEGED=0 ./2_run_container.sh           # --privileged 없이(순수 sim 이면 보통 OK)
#  이미 컨테이너가 있으면:  docker start -ai ct_marl2026
# =============================================================================
set -euo pipefail

IMAGE="${IMAGE:-img_mas1.8-cuda}"
NAME="${NAME:-ct_marl2026}"
# 호스트의 공유 폴더 경로(사용자 환경에 맞게). 컨테이너 내부 경로는 /mnt 고정 권장.
HOST_SHARED2026="${HOST_SHARED2026:-/mnt/Shared2026}"
# GPU 사용 여부. MARL 추론은 GPU 불필요 — GPU 는 Gazebo 렌더링 가속용(권장이나 필수 아님).
#   USE_GPU=0 ./2_run_container.sh  → GPU 플래그 없이 실행(nvidia-docker 미설치/무 GPU 환경).
USE_GPU="${USE_GPU:-1}"
GPU_FLAGS=()
if [ "$USE_GPU" = "1" ]; then
  GPU_FLAGS=(--gpus all -e NVIDIA_VISIBLE_DEVICES=all -e NVIDIA_DRIVER_CAPABILITIES=all)
fi
# --privileged: 순수 시뮬레이션엔 보통 불필요(실로봇/특수 device·커널접근용). 기본 유지하되 끌 수 있음.
#   PRIVILEGED=0 ./2_run_container.sh  → --privileged 없이 실행. (X11/GPU 는 위 -v/-e 로 이미 처리)
PRIVILEGED="${PRIVILEGED:-1}"
PRIV_FLAG=()
if [ "$PRIVILEGED" = "1" ]; then
  PRIV_FLAG=(--privileged)
fi

mkdir -p /tmp/runtime-root && chmod 700 /tmp/runtime-root || true

echo "[run] image=$IMAGE name=$NAME gpu=$USE_GPU priv=$PRIVILEGED  mount: $HOST_SHARED2026→/mnt"
sudo docker run -it "${GPU_FLAGS[@]}" "${PRIV_FLAG[@]}" --net=host --ipc=host --shm-size=2g \
  -e DISPLAY="$DISPLAY" \
  -e XDG_RUNTIME_DIR=/tmp/runtime-root \
  -e QT_X11_NO_MITSHM=1 \
  -v /tmp/.X11-unix:/tmp/.X11-unix \
  -v "$HOME/.Xauthority":/root/.Xauthority:rw \
  -v "$HOST_SHARED2026":/mnt \
  --name "$NAME" "$IMAGE"
