---
title: "MA-SLAM 공개 맵 라이브러리"
date: 2026-10-22
tags:
  - ma-slam
  - maps
  - benchmark
---

# MA-SLAM 공개 맵 라이브러리

**권고 구성은 HouseExpo의 서로 다른 집 구조로 학습하고, 실제 KTH 건물과 IPA 평면도에서 일반화를 평가하며, Arena-Rosnav의 공장·창고·병원에서 산업형 시나리오를 추가 검증하는 방식이다.** 기존 타일 맵은 회귀·고장 메커니즘 진단용으로 보존한다. 현재 이 폴더는 맵 수집·변환·검증 패키지이며 기존 학습 런타임은 연결하거나 실행하지 않았다.

## 확보한 자료

| 자료 | 실제 수집·변환 범위 | 권고 용도 | 구분과 한계 |
|---|---:|---|---|
| [HouseExpo](https://github.com/TeaganLi/HouseExpo) | 전체 35,126개 JSON이 들어 있는 25,602,801-byte 압축 원본, 그중 256개를 추출·점유격자로 변환 | 다양한 구조의 초기 학습·동일 분포 평가 | SUNCG에서 파생한 사람이 설계한 주거 평면도다. 실제 공장 스캔이 아니다 |
| [MapEx의 KTH 맵](https://github.com/castacks/MapEx) | 실제 캠퍼스 건축 평면도 14개, 점유지도·방 ID 원본과 변환본 | 건물 분리 원칙의 실환경 구조 OOD 평가 | upstream `kth_test_maps`이므로 이 묶음은 학습에 사용하지 않는다. 14개 파일을 14개 독립 건물이라고 세지 않는다 |
| [Fraunhofer IPA](https://github.com/ipa320/ipa_coverage_planning) | scan·평면도·가구 변형 49개 PNG를 변환, 명명 규칙상 22개 그룹 | 배치·가구·건물 구조의 외부 평가 | 변형을 독립 건물로 세면 안 된다. 파일별 실측/도면 출처와 물리 해상도는 추가 확인 대상이다 |
| [Arena-Rosnav](https://github.com/Arena-Rosnav/arena-simulation-setup) | 공장·창고·병원·캠퍼스·식당·복도 10개 ROS 지도와 메타데이터 | 산업·서비스 로봇 시뮬레이션 구조 평가 | 실제 산업 현장에서 수집한 데이터라고 입증된 묶음은 아니다. 해당 시뮬레이션 환경의 지도다 |
| [Open-RMF](https://github.com/open-rmf/rmf_demos) | 사무실·진료소·호텔·공항·캠퍼스 5개 building YAML과 관련 이미지 | 다중 fleet·문·엘리베이터가 있는 후속 시스템 실험 | 구조화된 건물/교통 자료다. 점유격자 5개로 단순 변환하거나 완전한 실행 패키지를 설치한 것은 아니다 |
| [Explore-Bench](https://github.com/efc-robot/Explore-Bench) | 원본 blueprint 6쌍 수집, YAML 이미지 경로가 맞는 3쌍 변환 | 협력 탐사 기준선·좁은 통로·코너 진단 | 단순한 수작업 구조이므로 일반화의 주 근거로 쓰지 않는다. 나머지 3쌍은 upstream YAML의 다른 이미지명 참조를 기록하고 제외했다 |
| [MovingAI MAPF](https://movingai.com/benchmarks/mapf/index.html) | 창고 구조 4개 `.map`과 변환본 | 다수 로봇 혼잡·충돌·배정 스트레스 검사 | 반복 선반 구조이고 원래는 알려진 맵의 경로찾기 문제다. 미지 지도 탐사 또는 실환경 일반화 성능과 구분한다 |

점유격자로 변환한 맵은 총 **336개**다. HouseExpo 원본 전체를 변환했다고 주장하지 않는다. 수량과 해시는 [[projects/MA-SLAM-Goal-Selection/assets/map/catalog_20261022.json|카탈로그]] 및 [[projects/MA-SLAM-Goal-Selection/assets/map/provenance/raw_file_manifest_20261022.json|원본 파일 대장]]에 기록했다.

## 폴더와 사용 규약

```text
assets/map/
  raw/                    출처별 원본, 기존 내용 보존
  prepared/               출처별 NPZ 점유지도와 PNG 미리보기
  provenance/             Git commit, 라이선스 자료, 해시, 검사 결과
  references/             관련 논문 페이지별 텍스트와 분석 노트
  tools/                  수집·변환·정적 검증 도구
  catalog_20261022.json    맵별 형상·단위·연결성·출처
  splits_20261022.json     제안 학습/평가 구분
  ADOPTION_PLAN_20261022.md
```

`prepared/*.npz`는 `gt_map`(int8, 장애물 -1/빈 공간 0), `unknown_mask`(원본에서 불명확한 셀), `evaluation_mask`(coverage 평가 대상)를 담는다. KTH에는 `source_space_labels`도 보존한다. `gt_map`은 환경 내부 정답이며 정책 입력으로 직접 주면 안 된다. 정책의 미지 belief와 평가용 정답을 분리한다.

프로젝트 루트를 작업 폴더로 두고 다음처럼 지도 파일을 검사할 수 있다. 이 코드는 기존 환경을 실행하지 않는다. D 드라이브로 옮긴 경우 `MA_SLAM_MAP_ROOT`로 위치를 주입한다.

```python
import os, json
from pathlib import Path
import numpy as np

map_root = Path(os.environ.get("MA_SLAM_MAP_ROOT", "assets/map"))
catalog = json.loads((map_root / "catalog_20261022.json").read_text(encoding="utf-8"))
case = next(r for r in catalog["records"] if r["split"] == "train")
with np.load(map_root / case["prepared_file"], allow_pickle=False) as data:
    gt_map = data["gt_map"]
    evaluation_mask = data["evaluation_mask"]
    print(case["id"], gt_map.shape, np.unique(gt_map), evaluation_mask.sum())
```

KTH의 `occ_map.npy`는 0=장애물, 254=빈 공간이다. `valid_space.npy`의 0보다 큰 값은 공간 ID다. **방 ID가 0인 문·통로를 장애물로 바꾸지 않는다.** 방 ID는 평가 대상 마스크로만 사용한다. 원본 해상도를 유지했으며, 논문/코드의 2배 축소와 최종 0.1m/pixel을 통해 추정한 native 0.05m/pixel은 추정 상태로 표시했다.

Arena·Explore-Bench는 원본 ROS YAML의 resolution·origin·negate·occupied/free threshold를 사용한다. unknown은 이동 가능 공간으로 바꾸지 않고 별도 마스크를 보존한다. HouseExpo는 미터 단위 polygon을 0.05m/cell로 rasterize했다. IPA·MovingAI는 확인되지 않은 물리 해상도를 임의로 붙이지 않는다. 모든 미리보기는 원본 row 방향을 유지하고 ROS origin을 사용할 때의 y축 변환은 후속 loader에서 명시해야 한다.

여기서 unknown을 -1로 둔 것은 보수적인 사용 제외 처리다. 실제 벽임을 측정한 것이 아니다. occupancy scan의 미관측 영역을 완전한 건물 정답으로 간주하지 않으며, 원래 시뮬레이터와의 geometry 대응 또는 평가 영역 정의를 확인해야 한다. `unknown_mask`를 버리고 완전한 ground-truth map이라고 보고하면 안 된다.

## 제안 분할과 검사 결과

HouseExpo 256개 표본은 파일명 SHA-256 순서로 고르고, translation·90도 회전·반사를 정규화한 점유 형상 fingerprint로 묶어 train/validation/test를 정했다. 결과는 train 180, validation 39, test-ID 37이다. 같은 원본의 회전·반사를 다른 split에 넣지 않는다. 정확한 형상 중복에 대한 누출은 검출되지 않았지만 유사 평면도·동일 설계 계열의 근사 중복까지 없음을 증명하지는 않는다.

KTH 14개와 IPA 49개, 산업형 Arena 10개는 초기에는 외부 평가용으로 격리한다. 이 평가로 hyperparameter를 반복 선택하면 더 이상 최종 test가 아니므로 별도 validation·최종 건물 holdout을 다시 고정해야 한다.

점 로봇 4-neighbor 기준으로 HouseExpo 256개와 Arena 10개는 각각 자유 공간의 99% 이상이 한 성분에 연결된다. IPA는 49개 중 43개다. KTH는 평가 대상 공간의 99% 이상이 한 성분에 속하는 맵이 13개이며 `50010536_PLAN3`는 약 92.78%다. 외부 배경과 작은 성분이 있어 자유 셀 전체 비율과 평가 대상 도달률이 다르다. 임의로 벽을 뚫어 해결하지 않았다.

물리 해상도가 있는 자료에는 반경 0.20m 원형 footprint의 erosion 기반 통과 가능 셀 수도 계산했다. 이는 시작 위치·동역학·실제 로봇의 통과 성공을 보장하는 실험이 아니다. 특히 KTH의 미터 단위 판정은 추정 해상도에 의존한다. 고립 영역의 평가 분모, multi-spawn 배치와 팀별 도달 가능성은 런타임 연결 전에 확정한다.

## 관련 연구와 적용

[[projects/MA-SLAM-Goal-Selection/assets/map/references/REFERENCE_NOTES_20261022|논문·GitHub 근거]]는 HouseExpo, MapEx, Explore-Bench, Arena 4.0 원문과 현재 공식 저장소를 연결한다. 논문 PDF는 프로젝트 `archive/papers`에 보존했다. [[projects/MA-SLAM-Goal-Selection/assets/map/ADOPTION_PLAN_20261022|적용 계획]]에는 기존 타일 의존 코드, 기준선, 건물 단위 분할, 해상도·라이다·통신·로봇 크기 통일 조건을 적었다.

현재 자료는 맵 준비까지 완료한 것이다. 기존 `env.py`는 맵 크기를 타일 수와 대조하므로 이 NPZ 경로를 설정하는 것만으로 학습이 시작되지는 않는다. 학습·평가·시뮬레이션·기존 코드 변경은 하지 않았다.

## 라이선스와 저장 위치

원본 repository와 원데이터의 라이선스는 구분한다. HouseExpo에는 MIT, MapEx에는 Clear BSD, Open-RMF에는 Apache-2.0 저장소 라이선스가 있다. HouseExpo의 SUNCG 파생 데이터 및 KTH 원 평면도의 별도 권리 범위는 독립적으로 확인하지 못했다. IPA package에는 academic/non-commercial LGPL 및 상용 사용 별도 문의가 명시된다. Arena와 Explore-Bench package의 license는 `TODO`여서 데이터 재배포·상용 사용을 허용한다고 단정하지 않는다. MovingAI는 공식 페이지의 ODC Attribution 조건을 기록했다. [[projects/MA-SLAM-Goal-Selection/assets/map/provenance/SOURCE_REGISTRY_20261022.json|출처·권리 상태]]를 함께 확인한다.

현재 데이터 묶음은 약 90MB 미만 규모로 C 드라이브의 지정 경로에서 관리한다. 전체 HouseExpo JSON 35,126개 추출, 추가 3D USD·mesh·rosbag 수집처럼 파일 수나 용량이 커지는 후속 작업은 `D:/AIMLAB/projects/MA-SLAM-Goal-Selection/assets/map`에 같은 상대 경로로 미러링하고 설정으로 위치를 주입한다. 미리보기와 작은 manifest는 C에 남길 수 있다.

![맵 계열 미리보기](map_family_overview_20261022.png)
