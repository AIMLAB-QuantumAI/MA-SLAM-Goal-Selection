# W2 카드 색인 (E_added_20261118, 2026-11-18, 독립 검증 반영)

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 관련 열린 질문 | 한 줄 관련성 |
|---|---|---|---|---|---|---|---|
| `okumura_2022_pibt.md` | Okumura et al. | 2022 | Artificial Intelligence 310, 논문 번호 103752 (Crossref 확인) | 원문 확인 | arXiv 선공개본 v5 (arXiv:1901.11282v5, 27 Jun 2022) | 1 (3은 간접) | 한 단계 우선순위 계획과 우선순위 상속·되돌림으로 다음 칸 충돌을 푸는 방식. 분산 구현은 메시지 수 분석만 있고 통신 지연·손실 서술은 원문에서 찾지 못함 |
| `atzmon_2020_robust_mapf.md` | Atzmon et al. | 2020 | Journal of Artificial Intelligence Research 67, 549--579 (Crossref 확인) | 원문 확인 | 게재본 (JAIR 머리글, "published 03/2020", 인쇄 쪽 550~579, 첫 쪽은 549쪽에 해당) | 1, 3 (약) | 지연 최대 k번을 견디는 계획과 실행 정책. 통신은 주기 T마다 상태를 공유하는 모형 하나이고 패킷 손실 서술은 원문에서 찾지 못함 |
| `stern_2019_mapf_definitions.md` | Stern et al. | 2019 (arXiv 주석과 저작권 문구로 확인, Crossref issued는 2021) | Proceedings of the International Symposium on Combinatorial Search, 10권 1호, 151--158 (Crossref), 개최 월 확인하지 못함 | 원문 확인 | arXiv 선공개본 v1 (arXiv:1906.08291v1, 19 Jun 2019) | 1 (용어 정리) | 충돌 유형·목적함수·변형·벤치마크 정의 논문. 자체 알고리즘 성능 없음, ICBS 기준선만 보고 |

## 원문 형태 증거 줄 (검증 후 재확인)
- PIBT: 첫 쪽 가장자리 "arXiv:1901.11282v5 [cs.MA] 27 Jun 2022". 출판사 머리글·저널 쪽·수락일 없음. 쪽 번호는 arXiv 문서 쪽.
- Robust MAPF: 첫 쪽 "Journal of Artificial Intelligence Research 67 (2020) 549-579 / Submitted 09/2019; published 03/2020", "©2020 AI Access Foundation". 쪽 번호는 인쇄 쪽.
- Stern 2019: 첫 쪽 가장자리 "arXiv:1906.08291v1 [cs.AI] 19 Jun 2019", 저작권 문구 "Copyright 2019, Association for the Advancement of Artificial Intelligence". 쪽 번호는 arXiv 문서 쪽.

## 읽지 못한 절, 확인하지 못한 항목
- PIBT: 그림 6, 8, 9, 11, 12(곡선)와 그림 1~5, 10 이미지는 눈으로 확인하지 않음. 본문 서술과 표 1~3 값만 사용(표 1은 검증에서 PNG로 확인). MAPD 세부 수치(서비스 시간, makespan)는 그림에만 있어 카드에 옮기지 않음. 호(number)는 Crossref에도 없어 확인할 수 없음.
- Robust MAPF: 절 5.1(Picat 모형 서술)은 훑기만 함. 표 1, 8, 9는 검증에서 PNG로 확인했고 표 2~7은 텍스트 층 값을 본문 서술과 대조함. 부록 A의 두 번째 방향 증명 미정독. DOI는 로컬 PDF에 없고 Crossref로 확인함.
- Stern 2019: 그림 1~6 이미지는 열지 않음(텍스트 설명만). SoCS 게재본 본문과 arXiv v1이 같은지 확인하지 못함. 개최 월과 게재본의 저자 순서는 확인하지 못함(AAAI OJS가 봇 확인 화면에 막힘).

## 출처 사이의 차이
- Stern 2019 저자 순서: arXiv 목록과 PDF는 마지막 두 저자가 "Eli Boyarski, Roman Barták", Crossref는 "Roman Barták, Eli Boyarski"이다. 게재본 순서는 확인하지 못함.
- Stern 2019 연도: Crossref의 issued 날짜는 2021-09-01(OJS 온라인 게시일)이다. 개최 연도 2019는 arXiv 주석 "Accepted to SoCS 2019"와 원문 저작권 문구로 확인함.
- Stern 2019 쪽: Crossref는 151-158이고 Atzmon 등(2020)의 참고문헌 목록은 151–159로 적었다. Crossref를 따름.
- PIBT: 서지 항목에서 원문 첫 쪽과 Crossref 사이의 충돌은 없음. 원문이 arXiv v5라서 학술지 이름·권·논문 번호·월·DOI는 원문이 아니라 Crossref(와 arXiv 목록의 DOI)로 확인함.
- 제목 표기: PIBT 원문 첫 쪽은 "Multi-agent"(소문자), Crossref는 문장형 대소문자 제목이며 .bib는 Title Case "Multi-Agent"로 통일함. 파일명은 Stern 제목에서 콜론과 쉼표가 빠진 형태.

## 서지 미완 (.bib 제외)
| 논문 | 사유 |
|---|---|
| Stern et al. 2019 (SoCS) | 개최 월을 확인하지 못했고 개최지(Napa, California)는 Atzmon 등(2020) 참고문헌 목록으로만 확인했으며 게재본의 저자 마지막 두 순서가 출처마다 다름. 연구실 규칙상 필수 필드가 비어 .bib에 넣지 않음. 확인 후 `@inproceedings`로 추가할 것 |

## .bib 항목 주의
- 수록 2개(`okumura2022pibt`, `atzmon2020robust`). 모두 Crossref에서 제목, 저자, 학술지, 권, 쪽(논문 번호), 연도, 월, DOI를 독립 확인함.
- `okumura2022pibt`: AIJ는 논문 번호 103752를 쓰므로 `pages`에 넣고 `number`를 생략함. Crossref에 호 번호가 없음.
- `atzmon2020robust`: JAIR는 호가 없으므로 `number` 생략.

## 다른 클러스터와 겹침
없음. `A_coordination`, `B_learning`, `C_comm`, `D_tmc` 어디에도 세 논문의 카드가 없음을 Glob과 grep으로 확인함. LaCAM 카드(`A_coordination/okumura_2023_lacam.md`)는 읽지 않았고 파일 이름으로만 참조함.

## 지시된 TMC 소절
세 논문 모두 비TMC로 지정되어 "평가 규모와 관행" 소절을 추가하지 않음.

## 검증 기록 (2026-11-18, 독립 검증)
세 카드를 원문과 Crossref, arXiv 목록으로 대조해 제자리에서 고쳤다. 카드별 판정 표는 각 카드 맨 아래에 있고 종합은 `_VERIFICATION_REPORT_W2.md`에 있다.
- 수정: 서지의 출처 귀속(Stern 연도), 단정 완화(PIBT와 Stern의 "원문을 읽고 판단한 한계"), 정리 범위(Robust 정리 7.1, 7.2), 출처 쪽 번호(Robust), 인쇄 쪽 범위(Robust).
- 확인하지 못함: Stern 개최 월, Stern 게재본 저자 순서.
