# 검증-W2 보고서 (2026-11-18)

대상 카드 세 개를 원문(PDF를 `get_text(sort=True)`로 다시 추출), Crossref API, arXiv 목록과 대조해 제자리에서 고쳤다. 표 값은 PNG로 렌더링해 눈으로 확인했다(PIBT 표 1, Robust 표 1·8·9, Stern 표 1). AAAI OJS(Stern 게재본 페이지)는 봇 확인 화면에 막혀 열지 못했고 우회하지 않았다.

## 카드별 결과

| 카드 | 서지 변경 | 원문 형태 변경 | 검사한 주장 행 수 | 확인됨 | 수정 | 삭제 | 확인하지 못함 | 최종 확인 수준 |
|---|---|---|---|---|---|---|---|---|
| `okumura_2022_pibt.md` | 없음(확인 URL 추가) | 없음 (arXiv v5 선공개본 유지) | 46 | 43 | 3 | 0 | 0 | 원문 확인 |
| `atzmon_2020_robust_mapf.md` | 인쇄 쪽 범위 550~575를 550~579로 정정 | 없음 (게재본 유지) | 50 | 45 | 5 | 0 | 0 | 원문 확인 |
| `stern_2019_mapf_definitions.md` | 연도 근거 출처 정정(Crossref가 아니라 arXiv 주석과 저작권 문구), 게재본 저자 순서는 확인하지 못함으로 변경 | 없음 (arXiv v1 선공개본 유지) | 20 | 15 | 3 | 0 | 2 | 원문 확인 |

세 카드 모두 절반 이상이 근거 없는 경우는 없어 "초록만 확인"으로 낮추지 않았다. 수치 자체가 틀린 곳은 발견하지 못했다. 이전 조사에서 있었던 지어낸 수치, 저자, DOI는 이번 카드에는 없었다.

## 가장 심각했던 오류 3건

1. Robust 카드의 통신 지연 정리 범위 과대 서술. "T-robust replan, T-All, T-Selective repair를 쓰면 robust"라고 썼으나 원문은 정리 7.1(Eager, Reasonable, Lazy의 T-replan)과 정리 7.2(Eager T-All, Reasonable T-All, Reasonable T-Selective)만 증명한다(쪽 572). 수정함.
2. PIBT와 Stern 카드의 "원문을 읽고 판단한 한계" 단정. "통신의 지연·손실은 모형에 들어 있지 않다", "통신 모형, 관측 부분성은 범위에 없다"를 원문에서 서술을 찾지 못했다는 형태(검색어와 범위 명시)로 낮추고 근거 위치를 붙임. 수정함.
3. Stern 카드의 서지 근거 귀속 오류와 관행 서술 과대. 연도 2019를 "Crossref 기준"이라 했으나 Crossref의 issued는 2021-09-01이고 개최 연도는 arXiv 주석과 저작권 문구로만 확인된다. 또 "컴파일 기반과 pebble motion 계열은 following도 금지"를 원문 표현("일부 컴파일 기반 연구", "pebble motion으로 보는 모든 연구")대로 정정함. (이 밖에 Robust 카드가 MAPF-DP와 1-robust의 동등성을 쪽 553으로 적었으나 실제 위치는 쪽 567과 574여서 정정함.)

## 부분 파일

- `_part_W2.bib`: 2개 항목 유지(`okumura2022pibt`, `atzmon2020robust`). 두 항목 모두 Crossref에서 제목, 저자, 학술지, 권, 쪽(논문 번호), 연도, 월, DOI를 직접 열어 확인함. Stern 항목은 제외 유지.
- `_part_W2_index.md`: 검증 결과에 맞게 갱신함(연도 근거, 저자 순서 차이, 확인하지 못한 항목, 서지 미완).

## 확인하지 못한 항목

- Stern et al. 2019: 개최 월(AAAI OJS 접근 불가, 다른 출처 미확인).
- Stern et al. 2019: 게재본의 마지막 두 저자 순서(arXiv는 Boyarski, Barták, Crossref는 Barták, Boyarski).
- Stern et al. 2019: 쪽 범위(Crossref 151-158, Atzmon 등 2020의 참고문헌 목록 151–159). Crossref를 채택했으나 출판 사이트로는 확인하지 못함.
- PIBT 호(issue) 번호: Crossref에도 없음.
- 모든 카드의 게재본과 arXiv 선공개본의 본문 동일 여부(PIBT v5, Stern v1)는 확인하지 못함.
