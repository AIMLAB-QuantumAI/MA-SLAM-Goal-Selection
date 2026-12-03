---
title: "비반복 맵 및 산업형 시뮬레이션 적용 계획"
date: 2026-10-22
tags:
  - ma-slam
  - generalization
  - experiment-design
---

# 맵 및 산업형 환경 적용 계획

## 연구 목표와 권고 순서

주 목적은 같은 타일 배치를 기억한 정책과 다른 공간 구조에서도 협력 탐사를 수행하는 정책을 구분하는 것이다. “현실적으로 보이는 3D 화면”과 “미지 구조로의 일반화”는 별도 검증 축이다. 우선 다양하고 비반복적인 2D 점유지도로 일반화를 검증하고, 산업형 3D 및 실제 무선·운동 실행을 다음 축으로 추가한다. 이번 작업은 데이터·참고 구현 수집이며 실행 대상이나 동결된 연구 계약을 바꾸지 않는다.

1. HouseExpo 표본으로 맵 로딩·연결성·시작 위치·학습 budget을 점검한다. 기존 수작업 타일은 회귀 검사용으로 유지한다.
2. 서로 다른 HouseExpo 원본을 완전히 분리한 ID 평가와, MapEx의 KTH 실제 건물·IPA 평면도 OOD 평가를 나눈다.
3. Arena의 factory·small_warehouse·hospital 및 캠퍼스 맵으로 공장/서비스 환경 구조에 대한 전이를 본다. 10개를 모두 test로 먼저 격리한다.
4. Open-RMF의 building·문·엘리베이터·다중 fleet 시나리오 또는 기존 Isaac 기반으로 물리·통신 비용을 검증한다. 이 단계는 새 구현·실험 과제다.

## 현재 코드에서 연결할 지점

| 근거 경로 | 현재 확인한 제약 | 필요한 후속 변경 |
|---|---|---|
| `env.py:523–532` | `map_tiles`에서 크기를 계산하고 다른 width/height를 거부한다 | `map_source`·map ID·해시로 임의 H×W 정답 지도를 구성하는 분기. 기존 타일 분기는 역사 재현을 위해 유지 |
| `env.py:589`, `env.py:645–659` | 생성자가 `_build_map`을 사용하고 기본 타일 또는 tile builder를 고른다 | 새 NPZ loader에서 값·shape·source identity를 검사. step/reset 후 `gt_map`만 덮어쓰는 방식은 파생 버퍼와 충돌하므로 사용하지 않음 |
| `env.py:604` | 자유 공간 전체를 분모로 계산한다 | `evaluation_mask` 및 시작 성분 도달 가능 영역의 coverage 정의. KTH 방 ID 마스크와 물리 장애물 분리 |
| `sim2d/tasks.py:76–90,120` | BASE_WIDTH/HEIGHT와 tile별 작업 수로 배치한다 | 평가 대상·도달 가능 자유 공간에 대한 면적/방/지역 기준 배치, task seed와 map seed 분리 |
| `sim2d/maps.py:3–20,59–75` | 기본 타일·seam·문 배치의 구조적 반복 | 외부 맵에 seam carving, 문 개방 보정, 고정 246×146 resize를 적용하지 않음 |
| 관측·KNN·aux·마스크·계획기 | 일부는 지역 창으로 크기 독립적이나 map 크기 및 좌표 정규화와 상호작용한다 | 모델 가중치 shape·좌표·aux 차원·global/local 모드 계약을 정적 및 bounded 단계별로 검증 |

새 loader는 정답 지도, 원본 unknown, 평가 마스크, 해상도, origin/frame, 지도 ID 및 변환·split identity를 반환하는 계약이 필요하다. source를 변경하면 기존 experiment identity를 재사용하지 않는다. 외부 정답이나 room labels를 정책에 제공하는 일은 정보 누출이다. 에이전트는 센싱과 실제로 허용한 통신으로만 belief를 갱신한다.

## 분할 및 비교 설계

학습–validation–test는 episode seed가 아니라 **원본 건물·집 구조 단위**로 분리한다. 같은 건물의 층, 가구 유무, crop, 회전·반사·스케일 변형은 같은 그룹에 둔다. KTH는 같은 건물의 floor plan을 섞지 않은 MapEx의 원칙(PDF 4쪽)을 따른다. 현재 공개 14개는 모두 upstream test 묶음이므로 본 연구 학습에 사용하지 않는다. 원본 건물 대응표가 없는 파일명은 근사 group으로만 기록하고 독립 건물 수로 주장하지 않는다.

최소 실험은 다음 네 묶음을 구분한다.

| 묶음 | 학습 | 평가 | 답하는 질문 |
|---|---|---|---|
| A 역사 재현 | 기존 타일 | 동일 계열의 과거 설정 | 기존 수치와의 호환성 |
| B 구조 다양화 | HouseExpo train 180개부터 시작 | 고정 validation 39, test-ID 37 | 같은 데이터 계열의 미지 집 구조 전이 |
| C 실제 도면 OOD | B와 동일; KTH·IPA 미노출 | KTH 및 미리 고정한 IPA building group | 인간 설계/실측 평면도 계열로의 zero-shot 전이 |
| D 산업형 OOD | B와 동일 | Arena 공장·창고·병원 등 10개 | 산업형 시뮬레이션 구조로의 전이 |

작은 표본은 파이프라인 점검용이다. HouseExpo 전체 35,126개 archive는 확보했지만 파일별 구조 검증·중복 그룹 검사를 끝내지 않았고 모두를 즉시 훈련 집합이라고 선언하지 않는다. 규모를 늘릴 때 원본 ID와 분할 hash를 보존하고 미래 held-out을 침범하지 않는다.

산업형 fine-tuning이 필요하면 C/D의 zero-shot 결과와 분리한 실험을 만든다. 예를 들어 공장/사무실로 보정하고 창고/병원을 최종 평가에 남기는 식으로 환경 family를 나누되, source가 같은 건물의 변형인 경우 함께 묶는다. test를 보고 변환 규칙·threshold·학습 hyperparameter를 고르면 그 test는 개발 데이터가 된다.

## 물리 단위와 난이도

라이다와 통신 반경, 로봇 반경, 한 결정의 이동거리·물리 시간은 미터·초로 정의해 각 맵의 cell 크기에 맞게 변환한다. 20셀을 모든 맵에서 같은 무선 거리로 취급하지 않는다. KTH native scale은 코드/논문을 통한 추정이므로 원본 좌표·출처와 추가 대조하기 전 물리 지표를 확정하지 않는다. IPA·MovingAI에는 임의의 미터 해상도를 넣지 않는다.

팀 수 4/8/16/32 등의 비교에는 자유 면적 대비 로봇 밀도를 함께 보고한다. 작은 주거 구조에 64대를 넣는 것은 현실적 확장성이 아니라 혼잡 스트레스일 수 있다. 시작 위치는 footprint로 팽창한 장애물을 피하고 동일 도달 성분에 놓는 조건과 여러 출입구에 나누는 조건을 구분한다. 동일 map·spawn·고장·센싱 seed를 기준선끼리 짝짓는다.

고립된 방이나 닫힌 문이 있는 지도를 자동으로 연결하지 않는다. 원래 문제에서 벽이 아닌 문인지, 여닫힘을 모델링할지, 접근 불가능 영역을 평가에서 제외할지 먼저 정한다. KTH `50010536_PLAN3`의 점 로봇 평가 대상 도달률 약 92.78%를 숨긴 채 95% 성공을 요구하면 항상 실패할 수 있다. 반면 서로 다른 로봇을 여러 성분에 배치하는 정의를 택하면 팀 도달 가능성은 다시 계산해야 한다.

## 기준선과 측정

기본 기준선은 random feasible frontier, nearest-frontier, 정보량/거리 utility, 기존 IPPO, IPPO+같은 조율 규칙이다. MapEx의 map-prediction-based 선택기는 추가로 검토하지만 외부 map predictor의 훈련 데이터가 현재 test 건물을 포함했는지 확인한다. 주거 데이터에 훈련된 정책과 KTH에 fine-tune된 predictor를 zero-shot이라는 이름으로 직접 비교하지 않는다.

Explore-Bench의 90%/99% 도달 시간, 로봇별 탐색 면적 편차, 중복 탐색 지표는 참고할 만하다(PDF 3쪽). 현재 연구의 95% 임계치와 자동으로 교체하지 않는다. 완료시간에는 horizon 실패를 포함한 cap 또는 검열 규칙을 명시한다. 서로 다른 map size의 raw step을 한 평균에 섞는 대신 map별 paired 효과와 구조 family별 요약을 보고한다.

일반화 결과에는 복수 학습 seed, 건물 group 수, map별 seed, 실제/합성/산업형 구분, 지도 해상도와 면적, footprint 통과 영역·통신 연결 정도, training interaction 및 tuning budget을 함께 제시한다. 기존 단일 체크포인트의 반복 평가만으로 학습 일반화를 주장하지 않는다.

## 산업형 실행 환경 선택

[Arena-Rosnav](https://github.com/Arena-Rosnav)는 기존 산업·서비스형 지도와 ROS2/여러 시뮬레이터 연결을 확인할 좋은 출발점이다. 그러나 기본 목적은 navigation·social navigation이며 본 연구의 map sharing·partial failure·고수준 goal selection을 자동으로 제공하는 동일 benchmark는 아니다. 동적 사람을 추가하는 것은 별도 연구 요인으로 분리한다.

[Open-RMF](https://github.com/open-rmf/rmf_demos)는 서로 다른 fleet, 작업 dispatch, 문·엘리베이터·building 교통 자원을 다루는 시스템 검증에 적합하다. 중앙 fleet 조정기를 그대로 쓰면서 본 연구의 완전 분산 조율이라고 보고하면 안 된다. 수집한 building YAML·이미지는 환경 기술 자산이며 해당 repo와 의존성 설치·world 생성을 수행한 것은 아니다.

[Isaac Sim 5.1 다중 로봇 ROS2 navigation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_multi_navigation.html)은 Hospital/Office scene과 occupancy generator 연결을 설명한다. 이를 기존 Isaac 계보의 후속 물리 실험 참고로 삼을 수 있다. 3D에서 뽑은 점유격자와 현재 2D kinematic 실행은 동일한 물리 검증이 아니다. USD·텍스처·충돌체와 실기 검증은 후속 작업이다.

[AWS small warehouse](https://github.com/aws-robotics/aws-robomaker-small-warehouse-world)는 2026-07-21 보관 상태이며 지원 종료 문서가 있다. 과거 `ros1` branch는 참고할 수 있지만 새 실행 스택의 기본 권고로 두지 않는다. 현재 수집한 Arena의 small_warehouse도 simulator map이며 실제 창고의 현장 수집이라고 부르지 않는다.

[Kimera-Multi-Data](https://github.com/MIT-SPARK/Kimera-Multi-Data)는 실제 여러 지상 로봇의 측정·궤적·SLAM 검증 참고다. 현재 download 표의 rosbag은 request 상태이며 이번에 다운로드·요청 메일을 보내지 않았다. 고정된 recorded trajectory만으로 goal policy를 counterfactual 학습할 수는 없고, 정적 맵 재구성·도달 가능성·데이터 권리·새 시뮬레이션 구축이 필요하다.

## 다음 구현 작업의 수용 기준

후속 단일 변경은 기존 타일 경로를 보존하는 외부 점유지도 입력 계약이다. source ID·해시·split·좌표·mask를 검증하고, 시작 위치와 coverage 분모를 함께 적용하며, 구동·센싱·통신·보상은 그 과제에서 동시에 바꾸지 않는 편이 적절하다. 최소 수용 기준은 기존 타일 결과 보존, 임의 H×W 입력의 버퍼 일치, footprint와 시작 위치 검사, 미지 belief와 정답 분리, 읽기 전용 source 보존이다. 구현 및 rollout은 이번 자료 수집에서 수행하지 않았다.
