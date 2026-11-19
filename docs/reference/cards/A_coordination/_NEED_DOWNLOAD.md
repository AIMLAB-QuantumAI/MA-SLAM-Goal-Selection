# 내려받기 요청 논문 목록 (_NEED_DOWNLOAD.md)

이 문서는 클러스터 A에서 로컬 아카이브(archive/papers/)에 원문이 없어 카드를 만들지 못했으나 비교 기준으로 확보할 가치가 있는 논문 목록이다. 2026-11-18 독립 검증에서 작성자 원본의 서지 오류를 고쳤다. 아래 항목은 제목, 저자, venue, 연도와 식별자를 Crossref 또는 arXiv 페이지로 직접 열어 확인한 것만 남겼다. 직접 내려받아 `archive/papers`에 넣지 않았다.

## 1. Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks
- 저자(Crossref 기준): Roni Stern, Nathan Sturtevant, Ariel Felner, Sven Koenig, Hang Ma, Thayne Walker, Jiaoyang Li, Dor Atzmon, Liron Cohen, T. K. Satish Kumar, Roman Barták, Eli Boyarski (arXiv 목록은 마지막 두 명의 순서가 Eli Boyarski, Roman Bartak으로 다르다)
- venue와 연도: Proceedings of the International Symposium on Combinatorial Search (SoCS), 12th Annual Symposium(arXiv 주석 "Accepted to SoCS 2019"), 2019. Crossref 권호 10(1), 151--158
- 식별자: DOI 10.1609/socs.v10i1.18510, arXiv:1906.08291
- 확인한 출처: https://api.crossref.org/works/10.1609/socs.v10i1.18510 , https://arxiv.org/abs/1906.08291
- 정정 사항: 원본 목록의 DOI 10.1609/socs.v10i1.18512는 다른 논문(Holte et al., "Error Analysis and Correction for Weighted A*'s Suboptimality")을 가리킨다. 저자 명단의 "Glenn Wagner"는 arXiv와 Crossref에 없다.
- 필요 사유: MAPF 문제의 표준 정의와 충돌 유형, 벤치마크 정의 논문으로 열린 질문 1의 비교 기준 확립에 쓸 수 있다.

## 2. Robust Multi-Agent Path Finding and Executing
- 저자: Dor Atzmon, Roni Stern, Ariel Felner, Glenn Wagner, Roman Barták, Neng-Fa Zhou
- venue와 연도: Journal of Artificial Intelligence Research, vol. 67, pp. 549--579, 2020 (Crossref 게재일 2020-03-12)
- 식별자: DOI 10.1613/jair.1.11734. arXiv 번호는 확인하지 못함
- 확인한 출처: https://api.crossref.org/works/10.1613/jair.1.11734
- 정정 사항: 원본 목록의 제목 끝말 "Executions"는 "Executing"이다. 원본의 DOI 10.1613/jair.1.11744는 Crossref에 존재하지 않고, 원본의 arXiv:1907.03784는 전혀 다른 논문(Buckmaster et al., 압축성 오일러 방정식의 충격파 형성)이다. 저자 명단의 "Nathan R. Sturtevant"는 Crossref에 없고 Neng-Fa Zhou가 있다.
- 필요 사유: 실행 중 지연이 있을 때 충돌을 막는 k-robust MAPF 프레임워크 논문으로 패킷 지연과의 관련성 검토에 쓸 수 있다(추정).

## 3. Priority Inheritance with Backtracking for Iterative Multi-Agent Path Finding
- 저자: Keisuke Okumura, Manao Machida, Xavier Défago, Yasumasa Tamura
- venue와 연도: Artificial Intelligence, vol. 310, article 103752, September 2022 (Crossref). 선행 학회판은 IJCAI 2019 (DOI 10.24963/ijcai.2019/76, pp. 535--542)
- 식별자: DOI 10.1016/j.artint.2022.103752. arXiv 번호는 확인하지 못함
- 확인한 출처: https://api.crossref.org/works/10.1016/j.artint.2022.103752 , https://api.crossref.org/works/10.24963/ijcai.2019/76
- 정정 사항: 원본 목록의 제목 "for Cooperative Pathfinding"은 틀리며 Crossref 제목은 "for Iterative Multi-Agent Path Finding"이다. 원본의 arXiv:1904.02872는 전혀 다른 논문(Kim and Ye, Mumford-Shah 손실)이다.
- 필요 사유: LaCAM의 후속 생성기로 쓰이는 PIBT의 원천 알고리즘이며 좁은 복도 교착 처리에서 우리 통로 우선권과 비교해 볼 수 있다(추정).
