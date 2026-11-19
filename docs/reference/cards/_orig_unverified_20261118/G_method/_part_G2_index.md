# G2 색인 (외부 공개 논문 카드 5편, 2026-11-18)

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 다루는 병목 | 성능 증거의 강도 (한 줄) |
|---|---|---|---|---|---|---|---|
| cao_2023_ariadne.md | Cao et al. | 2023 | ICRA 2023 | 원문 확인 | arXiv v1 | B1 | TARE Local 대비 4.9%(표 I), 표준편차보다 훨씬 작음, 시드·검정 없음: 약함(추정) |
| cao_2024_large_scale_drl_exploration.md | Cao et al. | 2024 | IEEE RA-L 9(5) | 원문 확인(보충자료 제외) | arXiv v1 | B1(특권 critic), 규모 확장 | TARE Local 대비 11.7%(소규모 100개), TARE 대비 실내 11.9%(10회), 야외 시간 효율은 동등: 중간(추정) |
| cao_2025_header.md | Cao et al. | 2025 | 게재 정보 확인 못함 (arXiv) | 원문 확인 | arXiv v1 | B1, B2 | ARiADNE 대비 12.7%, TARE 대비 7.1~24.3%(10회, 표준편차 보고), 절제로 BC와 RS가 오히려 나쁨을 보임, HEADER도 환경별 조정: 중간~높음(추정) |
| ye_2022_neuralcomapping.md | Ye et al. | 2022 | CVPR 2022 | 원문 확인 | arXiv v2 | B3, B1 | CoScan 대비 Gibson 0.6~10.5%, Matterport3D 13.0~32.6%, 측지 친화도 절제 대비 15.8%, 시드·표준편차 없음: 큰 장면에서 강함, 중간(추정) |
| cai_2024_enhanced_hierarchical_multirobot.md | Cai et al. | 2024 | 게재 정보 확인 못함 (arXiv) | 원문 확인 | arXiv v1 | B1, B3, B4 | CoScan 대비 13.0%, 19.9%, 1.6%(장면 3개, 장면당 10회 평균만): 약함(추정) |

## 읽지 못한 절 / 확인하지 못한 항목
- cao_2024 (RA-L): 본문이 가리키는 supplemental material(critic 절제 세부, 그래프 희소화 의사코드 설명)은 arXiv PDF에 없다. 알고리즘 1은 본문 부록(8쪽)에 있어 읽었다. critic 절제의 "약 10배, 약 10%"는 4쪽 서술과 8쪽 그림 8 캡션에서만 확인했다.
- cao_2025_header: 식 (8)의 정확한 형태는 텍스트 층이 깨져 PNG로 확인하지 못했다(카드에 그렇게 표시). 그림 8의 "statistically lower" 검정 종류는 본문에서 찾지 못함.
- ye_2022: 표 1, 표 2는 PNG로 확인했다. 표 3, 표 4, 표 6은 텍스트 층 값만 사용했다. 표 4가 장면 크기별로 나뉘는지, 평가 장면 수, 반복 횟수는 원문에서 찾지 못함.
- cai_2024: 로봇 수, 시험 장면이 학습 장면과 분리인지, 기준선 재현 방법은 원문에서 찾지 못함. 표 I과 표 II는 PNG로 확인했다.
- cao_2023: 학습 지도 수와 시드는 찾지 못함. 표 I은 PNG로 확인했다. cao_2024의 표 I과 표 II, III은 PNG로 확인했고, 표 I의 나머지 기준선 값은 cao_2023과 같다.
- 모든 논문: 게재본과 arXiv 선공개본 사이의 차이는 대조하지 못했다.

## 서지 미완 항목
| 항목 | 미완 내용 |
|---|---|
| cao_2025_header | 게재 venue, 권, 쪽을 확인하지 못해 `_part_G2.bib`에 `@misc` arXiv 항목으로만 넣음. 게재본이 있으면 교체 필요 |
| cai_2024_enhanced_hierarchical_multirobot | 같은 이유로 `@misc` arXiv 항목 |

서지 대조 결과: ARiADNE(Crossref DOI 10.1109/icra48891.2023.10160565, 행사 London 2023-05-29 시작, 쪽 10219-10225), 대규모 탐색 RA-L(Crossref DOI 10.1109/lra.2024.3379804, 9권 5호 4631-4638, 2024-05), NeuralCoMapping(Crossref DOI 10.1109/cvpr52688.2022.01442, New Orleans 2022-06, 쪽 14819-14828). Cai et al.의 참고문헌 목록은 NeuralCoMapping 쪽을 14839-14848로 적었으나 Crossref 값이 다르므로 Crossref를 따랐다. 세 논문의 저자 명단은 arXiv 초록 페이지와 PDF 첫 쪽으로 대조했다.

## 원문 수치와 서술 사이의 불일치 (원문에 적힌 대로 기록)
- cao_2024: 초록의 "계획 시간 60% 감소"가 표 II의 TARE 대비(0.24 대 0.15 s, 37.5%)로 재현되지 않음. DSVP 대비는 83%.
- cao_2025_header: 캠퍼스 거리 단축을 본문은 6%로 쓰나 표 값은 7.1%. RS 대비 "20% 짧다"는 표 값 15.6%. 서론의 "평균 20% 높은 효율"은 표에서 재현하지 못함(거리 단축 네 값의 평균 약 16%). 효율의 정의가 쪽마다 다를 수 있어 확정하지 않음.

## 판단이 어려웠던 점
- 성능 증거의 강도 등급은 시드·검정이 보고되지 않아 모두 "추정"으로 표시했다. HEADER의 강도를 중간~높음으로 둔 것은 10회 반복과 표준편차 보고, 강한 비학습 기준선, 절제가 있기 때문이나 학습 시드 수가 없다는 점은 같다.
- NeuralCoMapping과 Cai et al. 사이에서 같은 기준선(NeuralCoMapping, CoScan)의 순위가 다르다(Cai 표 I의 큰 장면에서 NeuralCoMapping 1524.8 > CoScan 1175.0, 반대로 Ye 표 1에서는 NeuralCoMapping 882.0 < CoScan 985.0). 장면과 설정이 달라 직접 비교할 수 없으나 기준선 재현 설정이 Cai 쪽에는 기록되지 않았다.
- 다중 로봇 논문 두 편(Ye, Cai)은 통신을 즉시 공유 또는 누적 KB로만 다뤄 이 연구의 패킷 수준 통신 열화와 직접 겹치는 증거가 없다.
