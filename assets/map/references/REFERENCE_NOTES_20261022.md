---
title: "맵·실험 환경 선정의 논문 및 구현 근거"
date: 2026-10-22
tags:
  - ma-slam
  - literature
  - maps
---

# 논문 및 구현 근거

아래 네 논문은 중앙 원문 보관소에서 먼저 존재 여부를 찾은 뒤 공개 arXiv 원문을 새로 확보했다. PDF는 프로젝트 `archive/papers`에, 페이지별 텍스트와 수집 대장은 이 폴더에 보존했다. 아래 분석은 맵·플랫폼 선정에 필요한 절을 읽은 결과이며 논문 전체의 실험 수치 재현이 아니다. 원문의 성능 향상 수치를 본 연구의 예상 성능으로 옮기지 않는다.

## 1. HouseExpo

Tingguang Li, Danny Ho, Chenming Li, Delong Zhu, Chaoqun Wang, Max Q.-H. Meng, **HouseExpo: A Large-scale 2D Indoor Layout Dataset for Learning-based Algorithms on Mobile Robots**, arXiv:1903.09845. 검토 원문은 2019 arXiv 계열이고 [저자 저장소](https://github.com/TeaganLi/HouseExpo)는 IROS2020으로 소개한다. PDF 판본과 최종 게재 서지는 구분한다.

원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/houseexpo_1903.09845.pdf|PDF]] · [arXiv](https://arxiv.org/abs/1903.09845) · [GitHub](https://github.com/TeaganLi/HouseExpo).

PDF 1–3쪽에서 대규모 2D 구조의 필요성과 SUNCG에서의 생성 과정을 확인했다. 35,126개 집 평면도와 252,550개 방을 제공한다. 도면은 3D 사람이 설계한 주거 모델에서 ground/door cross-section을 사용해 만들고, 출입문·연결성·작은 구멍 처리 후 2D boundary를 저장한다. 단순한 상부 투영은 lintel 때문에 방 연결을 잘못 표현할 수 있다고 설명한다. PseudoSLAM은 주로 단일 이동 로봇의 탐사·회피 훈련을 위한 Gym 계열 시뮬레이터다.

적용은 **지도 구조만 가져오고 기존 연구의 여러 로봇·성분별 지도·고장·조율을 유지하는 방식**이 적합하다. HouseExpo가 다중 로봇 장애 내성 벤치마크를 이미 제공한다고 해석하지 않는다. 주거와 실제 공장은 다른 도메인이므로 산업형 OOD 평가가 추가로 필요하다. 데이터가 SUNCG에서 파생되었다는 사실과 저장소 MIT 라이선스는 함께 기록하되 원데이터의 별도 권리 범위를 확인한 것으로 간주하지 않는다.

실제 받은 `json.tar.gz`는 35,126개 JSON을 포함한다. JSON의 `verts`와 `room_num`, `bbox`, 방 category가 있는지 확인했고 256개만 추출·변환했다. source `jsonReader.py`의 contour fill 규약을 읽었으나 오래된 TensorFlow/Gym 환경이나 upstream 코드를 실행·설치하지 않았다.

## 2. MapEx와 KTH floor plans

Cherie Ho, Seungchan Kim, Brady Moon, Aditya Parandekar, Narek Harutyunyan, Chen Wang, Katia Sycara, Graeme Best, Sebastian Scherer, **MapEx: Indoor Structure Exploration with Probabilistic Information Gain from Global Map Predictions**, arXiv:2409.15590(2024). [저자 저장소](https://github.com/castacks/MapEx)는 ICRA2025로 표시한다.

원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/mapex_2409.15590.pdf|PDF]] · [arXiv](https://arxiv.org/abs/2409.15590) · [GitHub](https://github.com/castacks/MapEx).

PDF 4쪽의 실험 설정은 KTH 캠퍼스 도면에서 반복 도면을 제거한 149개 XML 평면도를 사용하고, occupancy 변환·수동 보정·0.1m/pixel 축소를 설명한다. 훈련/평가의 80:20 분할에서 같은 건물의 도면이 두 쪽에 섞이지 않도록 했다. 이것이 이번 연구에서 가장 직접적으로 적용할 일반화 평가 원칙이다. 논문은 10개 held-out 지도와 4개 시작점을 이용한 평가를 설명하지만, 현재 GitHub에는 `kth_test_maps` 폴더 14개가 있다. **논문의 149개 전체 또는 논문 평가 10개와 현재 공개 14개가 정확히 같은 구성이란 주장은 하지 않는다.**

현재 저장소의 `scripts/sim_utils.py:29–67`는 occupancy 0=장애물/254=free, valid-space 0=영역 아님/>0=공간 ID, 2배 block reduction을 사용한다. native 파일은 0.05m/pixel로 추정되지만 원데이터 metric correspondence를 독립 확인하지 못했으므로 카탈로그에 추정으로 표시했다. 변환에서는 native shape를 유지하고 valid-space ID를 별도 scoring mask로 둔다. 방 ID=0이라고 물리적으로 막으면 문과 통로가 사라진다.

MapEx 자체의 중심은 지도 예측에 기반한 exploration scoring이며, 다중 로봇 partial failure를 동일 설정으로 평가하는 기본 환경이 아니다. 이미 공개 test로 부른 도면들을 본 연구의 훈련에 섞으면 외부 비교가 약해진다. 14개 모두 초기 OOD 평가로 격리한다.

## 3. Explore-Bench

Yuanfan Xu, Jincheng Yu, Jiahao Tang, Jiantao Qiu, Jian Wang, Yuan Shen, Yu Wang, Huazhong Yang, **Explore-Bench: Data Sets, Metrics and Evaluations for Frontier-based and Deep-reinforcement-learning-based Autonomous Exploration**, arXiv:2202.11931(2022). 최종 venue는 이 노트에서 확정하지 않는다.

원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/explore_bench_2202.11931.pdf|PDF]] · [arXiv](https://arxiv.org/abs/2202.11931) · [GitHub](https://github.com/efc-robot/Explore-Bench).

PDF 2–3쪽은 loop, 좁은 복도, corner, 여러 방, 조합 구조를 정리한다. 이들은 특정 탐사 실패 기제를 드러내는 데 유용하지만 구조 다양성 자체의 강한 근거는 아니다. PDF 3쪽은 90%/99% 탐사 시간과 탐색 면적의 로봇 간 편차·중복 탐색을 다룬다. PDF 3–4쪽은 grid simulator–Gazebo–실제 testbed의 3단계 흐름을 설명한다. 저장소에는 MAPPO 계열 코드도 있으므로 탐사 기준선과 실행 계층의 비교 참고로 삼을 수 있다.

이번에는 blueprint 6개와 YAML을 수집했다. `loop.yaml`, `loop_with_corridor.yaml`, `room.yaml`은 이 폴더에 없는 다른 파일명을 image로 참조한다. 원본을 바꾸지 않고 이 3쌍을 prepared에서 제외했다. 나머지 corridor, corner, room_with_corner 3개를 변환했다. package license가 TODO이고 시스템은 ROS Melodic·오래된 Python 구성을 설명하므로 신규 runtime 전체를 그대로 설치하지 않았다. 단순 지도와 재현 플랫폼을 조사한 것이며 원 논문 전체 benchmark를 재현한 결과가 아니다.

## 4. Arena 4.0 및 산업형 맵

Volodymyr Shcherbyna, Linh Kästner, Diego Diaz, Huu Giang Nguyen, Maximilian Ho-Kyoung Schreff, Tim Seeger, Jonas Kreutz, Ahmed Martban, Huajian Zeng, Harold Soh, **Arena 4.0: A Comprehensive ROS2 Development and Benchmarking Platform for Human-centric Navigation Using Generative-Model-based Environment Generation**, arXiv:2409.12471v1(2024).

원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/arena4_2409.12471.pdf|PDF]] · [arXiv](https://arxiv.org/abs/2409.12471) · [프로젝트](https://github.com/Arena-Rosnav) · [맵 자산](https://github.com/Arena-Rosnav/arena-simulation-setup).

PDF 1–3쪽은 ROS2 전환, 생성·배치 단계의 환경 생성, semantic 3D model 데이터베이스와 navigation benchmark 구성을 설명한다. 이 논문과 현재 공식 프로젝트는 여러 시뮬레이터·로봇·planners를 연결하는 방향을 보여준다. 그러나 자료의 중심은 human-centric navigation이며 협력 탐사와 정보 공유·구동부 고장 기능은 이 연구 쪽에서 연결해야 한다.

현재 맵 수집은 `arena-simulation-setup`의 default master commit에서 factory, small_warehouse, hospital, 두 추가 병원, 세 NUS building, hawker centre, corridor의 map.pgm/YAML을 가져온 것이다. 이 snapshot이 최신 ROS2 runtime과 그대로 호환된다고 검증한 것은 아니다. 전체 USD·mesh·모델 의존성·보행자 실행은 다운로드하거나 실행하지 않았다. package.xml에 license TODO가 있어 맵 재배포 권리는 미확정으로 남겼다.

## 추가 공식 자료

- [Open-RMF](https://www.open-rmf.org/)와 [rmf_demos](https://github.com/open-rmf/rmf_demos): 다중 fleet과 건물 인프라의 시스템 적용 참고다. 현재 5개 건물의 YAML·이미지와 Apache-2.0 고지를 수집했다. occupancy map과 traffic graph는 다른 데이터다.
- [MovingAI](https://www.movingai.com/benchmarks/index.html): 공개 pathfinding benchmark와 ODC Attribution 조건을 확인했다. warehouse 4개는 다중 로봇 혼잡용이며 반복 구조 일반화의 대체 근거가 아니다. 원 자료가 요구하는 Nathan Sturtevant, “Benchmarks for Grid-Based Pathfinding,” 2012 인용을 제공하되 이 논문의 PDF는 이번에 확보하지 않았다.
- [Isaac Sim 5.1 다중 로봇 navigation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_multi_navigation.html): Hospital/Office world와 occupancy generation 절차를 확인했다. 새 물리 실행을 수행하지 않았다.
- [MIT-SPARK Kimera-Multi-Data](https://github.com/MIT-SPARK/Kimera-Multi-Data): 실제 여러 로봇의 센서·궤적 자료다. 현재 rosbag download는 request이며 이번에 데이터 요청 또는 전체 자료 수집을 수행하지 않았다. 고정 궤적 데이터와 새로운 goal policy를 실행하는 simulation map은 구분한다.
- [BYU/CMU 2026 indoor exploration competition](https://github.com/BYU-FROST-Lab/indoor-exploration-competition): 제한 통신과 기지국 지도 전달을 평가하는 2–5대 설정 및 7개 공개 맵을 확인했다. 이 7개 맵의 occupancy·valid-space 14개 파일은 MapEx 묶음과 Git blob SHA-1이 동일함을 확인했으므로 독립 환경 수를 더하지 않았다. 대응표는 `provenance/cross_source_duplicates.json`에 남겼다. README의 학습 데이터 Google Drive 링크는 출처 자료로 기록했지만 대규모 training-pair 파일은 이번에 받지 않았다.

## 최소 읽기 경로

HouseExpo PDF 1–3쪽으로 다양성 확보 방식을 이해하고, MapEx PDF 4쪽으로 건물 단위 분리와 단위 변환 원칙을 고정한다. Explore-Bench PDF 3–4쪽으로 협력 탐사 지표와 grid/3D/testbed 관계를 정리한다. 이후 Arena 4.0 PDF 2–3쪽, Open-RMF·Isaac 공식 자료로 산업형 실행 계층을 선택한다. 맵 다양성·실제 도면 전이·물리 실행·무선 비용은 각각 독립된 증거로 보고한다.
