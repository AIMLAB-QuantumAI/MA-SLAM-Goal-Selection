#!/bin/bash
# =============================================================================
#  1_build_base_image.sh — Multi-Agent-Simulator 베이스 이미지 빌드 (호스트에서 실행)
#
#  GitHub 에서 시뮬레이터를 받아 베이스 이미지(ROS Noetic + Gazebo + LoCoBot/Interbotix
#  + Stretch + tesla world)를 만든다. MARL 은 이 베이스 위에서 동작한다.
#
#  CUDA 여부:
#    - MARL 정책 추론은 CPU 라 CUDA 불필요. GPU/CUDA 는 Gazebo 렌더링 가속용(권장, 필수 아님).
#    - CUDA=1(기본): 레포 Dockerfile 의 'FROM ubuntu:20.04' → nvidia/cuda 로 바꿔 img_mas1.8-cuda 빌드.
#    - CUDA=0      : 레포 Dockerfile 그대로 img_mas1.8 빌드(비-CUDA, GPU 불필요 환경).
#
#  사용:
#    ./1_build_base_image.sh                 # CUDA 베이스(img_mas1.8-cuda)
#    CUDA=0 ./1_build_base_image.sh          # 비-CUDA 베이스(img_mas1.8)
#    CUDA_BASE=nvidia/cuda:11.3.1-devel-ubuntu20.04 ./1_build_base_image.sh   # CUDA 버전 변경
# =============================================================================
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/mhpark-etri/Multi-Agent-Simulator.git}"
WORKDIR="${WORKDIR:-$HOME/Multi-Agent-Simulator}"
CUDA="${CUDA:-1}"
CUDA_BASE="${CUDA_BASE:-nvidia/cuda:11.8.0-devel-ubuntu20.04}"   # 필요시 11.3.1 등으로 변경
IMAGE_CUDA="${IMAGE_CUDA:-img_mas1.8-cuda}"
IMAGE_PLAIN="${IMAGE_PLAIN:-img_mas1.8}"

# 1) GitHub 에서 받기 (있으면 skip)
if [ ! -d "$WORKDIR/.git" ]; then
  echo "[base] git clone $REPO_URL → $WORKDIR"
  git clone "$REPO_URL" "$WORKDIR"
else
  echo "[base] 이미 받아져 있음: $WORKDIR (clone skip)"
fi
cd "$WORKDIR"

# 2) 이미지 빌드
if [ "$CUDA" = "1" ]; then
  echo "[base] CUDA 베이스 빌드: $CUDA_BASE → $IMAGE_CUDA"
  # 레포 Dockerfile 의 FROM 라인만 nvidia/cuda 로 바꾼 사본으로 빌드 (원본 보존)
  sed "s|^FROM ubuntu:20.04|FROM ${CUDA_BASE}|" Dockerfile > Dockerfile.cuda
  sudo docker build --no-cache -f Dockerfile.cuda -t "$IMAGE_CUDA" .
  echo "[base] done: $IMAGE_CUDA"
else
  echo "[base] 비-CUDA 베이스 빌드 → $IMAGE_PLAIN"
  sudo docker build --no-cache -t "$IMAGE_PLAIN" .
  echo "[base] done: $IMAGE_PLAIN"
fi

# 3) clone 한 레포는 이미지에 이미 구워졌으니 더 필요 없음 — 직접 지우지 않고 위치만 안내한다.
#    (자동 삭제 X. 공간 회수가 필요하면 사용자가 아래 경로를 직접 rm 하면 됨, ~1GB)
echo "[base] 안내: clone 한 시뮬레이터 레포는 이미지에 포함되어 더 이상 필요하지 않습니다(약 1GB)."
echo "[base]        위치: $WORKDIR"
echo "[base]        공간을 비우려면 직접 삭제하세요:   rm -rf \"$WORKDIR\""

echo "[base] 다음: ./2_run_container.sh  (IMAGE 기본 = $IMAGE_CUDA)"
