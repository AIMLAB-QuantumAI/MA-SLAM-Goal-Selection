# 병합 BibTeX 클러스터 간 값 충돌 (2026-11-18)

병합 항목 45개(원 항목 58개). 같은 논문이 둘 이상의 클러스터에 있는 경우 11편.

| 논문 | 필드 | 값(정규화) : 클러스터 |
|---|---|---|
| Privileged Reinforcement and Communication Learnin | year | {'2024': ['C', 'D'], '2025': ['B']} |
| Privileged Reinforcement and Communication Learnin | booktitle | {'proc international symposium on distributed autonomous robotic systems': ['C', 'D'], 'distributed autonomous robotic systems': ['B']} |

## 충돌 항목의 처리 (의장 메모)

- Ma 2025(Privileged Reinforcement and Communication Learning ...): 같은 논문을 C, D 클러스터는 "DARS 2024 학회 논문(2024년 10월, 뉴욕)"으로, B 클러스터는 "Springer 장(Crossref 온라인 게시 2025-11-02, 인쇄 2026)"으로 인용했다. 사실의 충돌이 아니라 인용 형식의 차이다. 병합 항목은 학회 형식(C, D)을 정본으로 하고 DOI와 출판사 필드를 B에서 채웠다. 원고에 넣을 때 연도를 2024로 쓸지 2025로 쓸지는 투고처 참고문헌 양식에 맞춰 그때 정한다. Springer 권 번호는 어느 클러스터에서도 확인하지 못했다.
- 이 병합은 값을 채우거나 정본을 고르기만 했고 서지를 새로 확인한 것이 아니다. 각 항목의 서지 확인 수준은 해당 클러스터 `_verified.bib`와 카드의 검증 기록을 따른다.
- 새로 받은 8편 중 7편(E 폴더: Liu 2024, Li 2026, PIBT, Atzmon 2020, Li 2024, Xie 2025, PARE-MARL)은 각각 독립 검증을 거친 `_part_W*.bib`에서 합쳤다. Stern 2019는 월, 개최지, 게재본 저자 순서를 확인하지 못해 이 파일에 없다(`cards/E_added_20261118/`의 색인에 "서지 미완"으로 기록).
- 이 스크립트를 다시 실행하면 이 메모가 지워진다. 메모는 스크립트 밖의 수동 기록이다.

## 정본에 없어 다른 클러스터 항목에서 채운 필드

| 논문 | 필드 | 채운 출처 |
|---|---|---|
| Deep Reinforcement Learning for Decentra | doi | B |
| Privileged Reinforcement and Communicati | series | B |
| Privileged Reinforcement and Communicati | publisher | B |
| Privileged Reinforcement and Communicati | doi | B |

## 중복 논문과 정본

| 정본 키 | 출처 |
|---|---|
| chiun2025marvel | B:chiun2025marvel, D:chiun2025marvel |
| ge2025streamlining | C:ge2025streamlining, D:ge2025streamlining |
| huang2024qmnet | C:huang2024qmnet, D:huang2024qmnet |
| ma2025privileged | C:ma2025privileged, B:ma2025privileged, D:ma2025privileged |
| nguyen2024decentralized | C:nguyen2024decentralized, D:nguyen2024decentralized |
| sartoretti2019primal | A:sartoretti2019primal, B:sartoretti2019primal |
| sun2024dynamic | C:sun2024dynamic, D:sun2024dynamic |
| tan2023deep | C:tan2023deep, B:tan2023madenet, D:tan2023deep |
| yu2024effective | C:yu2024effective, D:yu2024effective |
| zha2026breaking | C:zha2026breaking, D:zha2026breaking |
| zhang2025orchestrating | C:zhang2025orchestrating, D:zhang2025orchestrating |
