# Large-team map bundle v1

4/8/16/32/64/128대 root 2D 실험 준비용 맵 99개다. 실제 episode·학습 성능 결과는 포함하지 않는다.

## 내용

- `prepared/`: metric 0.4m/cell NPZ 99개. 합성 96개와 Arena coarse simulator 평가 3개다.
- `catalog.json`: split·building group·source/geometry/file hash·해상도·분모·도달성·프로필이다.
- `generator_source.py.txt`: 생성 당시 정확한 source bytes다. catalog의 generator SHA와 일치한다.
- `geometry_inventory.json`: 규모별 면적·구획·문 수 범위다.
- `overview.png`, `profile_128.png`: 학습용 seed 11000만 사용한 정적 지도 그림이다.
- `bundle_manifest.json`: 자신을 제외한 파일의 SHA-256이다.

현재 generator의 snapshot 저장 부분은 이후 Windows newline 정규화를 피하도록 `write_bytes`로 바꿨다. 원래 snapshot과 같은 map 생성 함수를 유지한다. bundle의 원본 snapshot·map hash를 현재 source hash로 소급 교체하지 않는다.

## 분할과 경로

각 N의 train 9, validation 3, test-ID 3, campus holdout 1개이며 같은 family/building seed는 다른 규모에서도 같은 split이다. Arena coarse 3개는 `test_industrial_sim`으로 학습/validation에서 제외한다. occupancy/unknown을 보수적으로 묶었으므로 원본과 같은 지도라고 해석하지 않는다. 원본 simulator 파일을 변경하지 않았다.

`MA_SLAM_LARGE_MAP_ROOT` 또는 notebook `MAP_ROOT`를 이 폴더로 지정한다. 상대 `prepared_file`로 이동 가능하다. 다른 맵을 넣을 때 NPZ mask·group·metric metadata와 split 계약을 맞춘다. held-out은 별도 평가 role로 선택한다.

## 출처와 한계

합성 자료는 프로젝트 자체 생성의 산업형 geometry이며 실측 공장이나 표준 산업 benchmark가 아니다. Arena 파생본의 source·license·upstream provenance는 기존 `assets/map`의 수집 대장과 각 catalog record에 남아 있다. [Arena simulation setup](https://github.com/Arena-Rosnav/arena-simulation-setup)을 참조한다. 원본 라이선스를 이 README로 대체하지 않는다.

상세 설계와 notebook 사용 순서는 [[projects/MA-SLAM-Goal-Selection/docs/documents/design/large_team_redesign_20261023|대규모 환경 재설계]]를 따른다.
