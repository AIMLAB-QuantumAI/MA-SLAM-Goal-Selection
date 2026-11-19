# 방법론 문헌 카드 독립 검증 보고 (검증-G5, 2026-11-18)

대상: `G_method_20261118`의 카드 6편. 인터넷 접근은 가능했고, 6편 모두 arXiv PDF를 `C:\AIMLAB\.tmp\verify_G5\pdf\`(빈 폴더)에 받아 `python -I`로 읽었다(스크립트는 스크래치 폴더). 표와 그림의 값은 쪽을 렌더링해 확인했다. `archive\papers`와 `thesis\raw`에는 이 6편이 없었고 쓰지 않았다.

## 카드별 결과

행은 각 카드 "검증 기록" 표의 행 수이며, 같은 판정의 주장을 묶은 행이 있어 개별 주장 수는 이보다 많다.

| 카드 | 서지 변경 | 원문 형태 변경 | 검사한 행 | 확인됨 | 수정 | 삭제 | 확인하지 못함 | 추가 | 최종 확인 수준 |
|---|---|---|---|---|---|---|---|---|---|
| kim_2019_message_dropout | 게재 페이지 URL 근거 추가(내용 변경 없음) | 없음 | 15 | 8 | 6 | 0 | 0 | 1 | 원문 확인 |
| hu_2022_laurel_practical_communication | 없음 | 없음 | 17 | 13 | 3 | 0 | 1 (venue) | 0 | 원문 확인 |
| xue_2026_task_oriented_3d_semantics | 없음 | 없음 | 18 | 13 | 3 | 0 | 1 (venue) | 1 | 원문 확인 |
| agarwal_2021_statistical_precipice | proceedings 권 34, 쪽 29304--29320 확인 | 없음 | 18 | 14 | 3 | 0 | 1 (부록) | 0 | 원문 확인(본문), 부록 미확인 |
| colas_2018_how_many_seeds | 없음 | 없음 | 14 | 11 | 2 | 0 | 1 (venue) | 0 | 원문 확인 |
| roupassov_2026_survival_dynamics_erl | 원 테스트베드 연도 표기 보정 | 없음 | 16 | 12 | 2 | 0 | 1 (venue) | 1 | 원문 확인 |

6편 모두 절반 이상이 근거 없는 카드는 없어서 확인 수준을 낮추지 않았다. 숫자와 서지 필드를 날조한 사례는 발견하지 못했다. 오류는 쪽 번호, 조건 한정, 과일반화, 원문에 없는 형용 표현이었다.

## 가장 심각했던 오류 3건

1. **Hu et al. 그림 3 서술의 과일반화.** 카드는 "온폴리시와 오프폴리시 모두에서 LAUREL이 기준선보다 스텝 수가 짧고 분산이 작다"고 썼다. 원문 10쪽은 오프폴리시에서 "LAUREL and TarMAC both converge to similar number of steps. However, LAUREL converges faster and with smaller variance"라고 쓴다. 개선 근거로 쓰기 전에 가장 먼저 바로잡아야 했던 항목이다. TarMAC은 Lumberjacks에서 학습에 실패한다는 점도 함께 적었다.
2. **Xue et al. 전제 조건의 근거 없는 서술.** 카드는 "로봇이 목표 후보와 자기 위치를 정확히 알아야 한다"고 썼으나 원문은 주행거리계 기반 상태 추정과 국소 충돌 회피(2쪽 II-A절)만 서술하며 정확도 요구나 오차 모형이 없다. 방법의 적용 조건을 과장하는 문장이어서 고쳤다.
3. **Kim et al. 학습 설정과 시드 수 오기.** 입실론 감소 구간을 "4x10^5 또는 2x10^6"으로 뭉뚱그렸으나 pursuit는 2x10^6, cooperative navigation은 4x10^5(9쪽 부록)이다. 시드 7개도 waterworld에는 적용되지 않는다(원문이 시드 수를 적지 않음). 추가로 식 (4), (6)의 마스크 표기 b ~ Bernoulli(p)가 본문의 드롭 확률 p와 어긋나는 점을 구현 주의로 적었다.

## 그 밖의 수정

- Agarwal et al.: DM Control의 "경우가 많고"를 원문대로 "대부분의 알고리즘"으로, IQM 구간 그림 쪽 번호(4쪽 그림 2, 6쪽 그림 6)를 바로잡았다.
- Colas et al.: 경험적 오류율 절차의 T=1000은 원문의 예시값이다. 성능 지표 정의는 4쪽이다.
- Roupassov-Ruiz et al.: 표 1의 같은 학습률과 돌연변이율은 신경과 프로그램 에이전트 사이에서만 확인되고, 원 테스트베드 연도는 초록 1992, 참고문헌 1991이다.

## 서지 대조 결과

- Kim et al.: AAAI OJS 게재 페이지와 Crossref 모두 제목, 저자, 33권 1호, 6079--6086쪽, DOI 일치. 개최 도시와 월은 두 출처에 없음.
- Agarwal et al.: NeurIPS proceedings 페이지 메타에서 Advances in Neural Information Processing Systems 34, 29304--29320, 게재일 2021-12-06, 저자 5명 확인. DOI와 개최 도시는 이 페이지에 없음.
- Hu, Xue, Colas, Roupassov-Ruiz: arXiv 초록 페이지에서 제목, 저자 순서와 철자, 제출일 일치. Crossref 제목 검색 상위 2건에 게재본이 나오지 않아 arXiv 항목으로 두었다(게재본이 없다는 증명은 아님).

## bib 항목 수

`_part_G5.bib` 6개 항목. 2편은 게재본(`@inproceedings`), 4편은 arXiv. 포함한 필드는 모두 위 출처로 확인했고 확인하지 못한 개최 도시와 월은 넣지 않았다.

## 확인하지 못한 항목

- Agarwal et al. 부록 A(13쪽 이후)와 부록 그림 A.13~A.18, A.32. 카드 수치는 모두 본문에서 가져온 것이다.
- Kim et al. 그림 3~7과 Hu et al. 그림 3~5의 곡선 값(그림에만 있고 읽지 않음). Kim et al.의 개최 도시와 월, 게재본과 arXiv v1의 본문 차이.
- Hu et al.의 표 1, 표 2 "±" 정의와 표 1의 온폴리시 여부(원문에 없음).
- Hu, Xue, Colas, Roupassov-Ruiz의 게재본 존재 여부.
- Xue et al.의 시뮬레이터 이름, B_max 값, 이벤트 임계값, 반복·시드 수(원문 전체에서 찾지 못함).

## 참고 사항

- `_part_G5_NEED_DOWNLOAD.md`는 허용된 쓰기 범위 밖이라 고치지 않았다. 내용("없음"과 Agarwal의 proceedings 정보 필요)은 이제 부분적으로 낡았다(proceedings 권과 쪽은 확인됨, AAAI 개최 도시와 월만 남음).
- 작업 파일은 `C:\AIMLAB\.tmp\verify_G5\`(PDF, 추출 텍스트, 렌더링 PNG)에 있고 보존 대상이 아니다. 카드 편집 스크립트는 스크래치 폴더에 있다.
