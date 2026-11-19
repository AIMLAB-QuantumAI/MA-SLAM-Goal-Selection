# W2 카드 색인 (E_added_20261118, 2026-11-18)

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 관련 열린 질문 | 한 줄 관련성 |
|---|---|---|---|---|---|---|---|
| `okumura_2022_pibt.md` | Okumura et al. | 2022 | Artificial Intelligence 310, 논문 번호 103752 (Crossref) | 원문 확인 | arXiv 선공개본 v5 (arXiv:1901.11282v5, 27 Jun 2022) | 1 (3은 간접) | 한 단계 우선순위 계획과 우선순위 상속·되돌림으로 다음 칸 충돌을 푸는 방식. 동기·이상적 통신을 전제로 한 분산 구현 논의 포함 |
| `atzmon_2020_robust_mapf.md` | Atzmon et al. | 2020 | Journal of Artificial Intelligence Research 67, 549--579 | 원문 확인 | 게재본 (JAIR 머리글, "published 03/2020", 인쇄 쪽 549~579) | 1, 3 (약) | 지연 최대 k번을 견디는 계획과 실행 정책. 통신은 주기 T마다 상태를 공유하는 지연 통신 모형(손실 모형 없음) |
| `stern_2019_mapf_definitions.md` | Stern et al. | 2019 | SoCS 2019, 10권 1호, 151--158 (Crossref) | 원문 확인 | arXiv 선공개본 v1 (arXiv:1906.08291v1, 19 Jun 2019) | 1 (용어 정리) | 충돌 유형·목적함수·변형·벤치마크 정의 논문. 자체 알고리즘 성능 없음, ICBS 기준선만 보고 |

## 원문 형태 증거 줄
- PIBT: 첫 쪽 가장자리 "arXiv:1901.11282v5 [cs.MA] 27 Jun 2022". 출판사 머리글·저널 쪽·수락일 없음. 쪽 번호는 arXiv 문서 쪽.
- Robust MAPF: 첫 쪽 "Journal of Artificial Intelligence Research 67 (2020) 549-579 / Submitted 09/2019; published 03/2020", "©2020 AI Access Foundation". 쪽 번호는 인쇄 쪽.
- Stern 2019: 첫 쪽 가장자리 "arXiv:1906.08291v1 [cs.AI] 19 Jun 2019", 저작권 문구 "Copyright 2019, Association for the Advancement of Artificial Intelligence". 쪽 번호는 arXiv 문서 쪽.

## 읽지 못한 절, 확인하지 못한 항목
- PIBT: 그림 6, 8, 9, 11, 12(곡선)와 그림 1~5, 10 이미지는 눈으로 확인하지 않음. 본문 서술과 표 1~3 값만 사용. MAPD 세부 수치(서비스 시간, makespan)는 그림에만 있어 카드에 옮기지 않음. 참고문헌 목록은 존재만 확인하고 정독하지 않음. 학술지 권·쪽·월과 DOI는 로컬 PDF에 없고 Crossref 확인 서지에만 의존. 호(number)는 확인하지 못함.
- Robust MAPF: 절 5.1(Picat 모형 서술)은 훑기만 함. 표 1, 2, 3, 5, 6, 7, 8, 9의 숫자 열은 추출 텍스트에서 줄이 섞여 표를 눈으로 열지 않았고, 본문 서술에 나온 수치만 카드에 사용. 부록 A의 두 번째 방향 증명 미정독. DOI는 로컬 PDF에서 찾지 못해 Crossref 확인 서지에만 의존.
- Stern 2019: 그림 1~6 이미지는 열지 않음(텍스트 설명만). SoCS 게재본 본문과 arXiv v1이 같은지 확인하지 못함. 학회 월과 개최지 확인하지 못함.

## Crossref 확인 서지와 원문 첫 쪽의 차이
- Stern 2019: 저자 마지막 두 저자 순서가 다름. 로컬 arXiv PDF는 "Eli Boyarski, Roman Barták" 순서이고, Crossref 확인 서지는 "Roman Barták, Eli Boyarski" 순서(작업 지시문 기준). 카드에는 원문 순서를 적고 차이를 명시함.
- PIBT: 서지 항목에서 원문 첫 쪽과 Crossref 값 사이의 충돌은 없음. 단, 원문이 arXiv v5라서 학술지 이름·권·논문 번호·월·DOI는 원문에서 직접 확인하지 못했고 Crossref 값만 사용함.
- Robust MAPF: 충돌 없음. 권, 쪽, 연도, 월이 원문 첫 쪽 머리글과 일치. DOI는 원문에서 확인하지 못함.
- 제목 표기: PIBT 원문 첫 쪽은 "Multi-agent"(소문자), Crossref 확인 서지와 .bib는 "Multi-Agent". 파일명은 Stern 제목에서 콜론과 쉼표가 빠진 형태.

## 서지 미완 (.bib 제외)
| 논문 | 사유 |
|---|---|
| Stern et al. 2019 (SoCS) | 개최 월과 개최지(도시, 국가)를 확인하지 못했고 저자 마지막 두 순서가 출처마다 다름. 연구실 규칙상 필수 필드가 비어 .bib에 넣지 않음. 확인 후 `@inproceedings`로 추가할 것 |

## .bib 항목 주의
- `okumura2022pibt`: AIJ는 논문 번호 103752를 쓰므로 `pages`에 넣고 `number`를 생략함. 호 번호를 확인하지 못했음.
- `atzmon2020robust`: JAIR는 호가 없으므로 `number` 생략.

## 다른 클러스터와 겹침
없음. `A_coordination`, `B_learning`, `C_comm`, `D_tmc` 어디에도 세 논문의 카드가 없음을 Glob과 grep으로 확인함. LaCAM 카드(`A_coordination/okumura_2023_lacam.md`)는 읽지 않았고 파일 이름으로만 참조함.

## 지시된 TMC 소절
세 논문 모두 비TMC로 지정되어 "평가 규모와 관행" 소절을 추가하지 않음.
