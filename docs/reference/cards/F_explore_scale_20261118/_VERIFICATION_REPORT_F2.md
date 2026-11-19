# 검증-F2 보고 (2026-11-18, 독립 검증)

대상: `F_explore_scale_20261118`의 카드 5편, `_part_F2_index.md`, `_part_F2.bib`. 각 카드 맨 아래에 "검증 기록" 표를 추가했다. 원문은 arXiv PDF 5건을 새 스크래치 폴더에 받아 `get_text(sort=True)`로 전문 추출하고, 표와 그림 쪽을 렌더링해 눈으로 확인했다. 서지는 Crossref와 arXiv 초록 페이지로 대조했다(DBLP는 봇 차단 응답이라 열지 못함).

## 카드별 결과

| 카드 | 서지 변경 | 원문 형태 변경 | 검사한 주장 행 | 확인됨 | 수정 | 삭제 | 확인하지 못함 | 최종 확인 수준 |
|---|---|---|---|---|---|---|---|---|
| Tan 2024 IR2 | 개최지 채움(Abu Dhabi) | 증거 위치 정정(1쪽 좌측 여백 표기) | 26 | 19 | 7 | 0 | 0 | 원문 확인 |
| Pongsirijinda 2025 MEF-Explore | 없음(호와 월은 여전히 미확인) | 없음 | 22 | 17 | 4 | 0 | 1 | 원문 확인 (부록 A, B 미독) |
| Gao 2022 Meeting-Merging-Mission | 개최지 채움(Kyoto) | 없음 | 17 | 13 | 4 | 0 | 0 | 원문 확인 |
| Jadhav 2024 WiSER-X | venue를 IEEE RA-L 11(9), 10983--10990, 2026-09로 채움(Crossref) | 없음(읽은 것은 arXiv v2) | 18 | 14 | 3 | 0 | 1 | 원문 확인 (arXiv v2 기준, 게재본 미독) |
| Tian 2025 MoRoCo | 없음(게재 venue 미확인 유지) | 없음 | 17 | 15 | 1 | 0 | 1 | 원문 확인 (방법 8~11쪽 미독) |

작성자가 지어낸 수치, 저자, DOI는 이번 5편에서 발견되지 않았다. Table 값, 그림 막대값, 날짜, 저자 명단은 모두 원문과 일치했다. 오류는 쪽 번호, 서술 순서, 출처 표기, 그리고 "본 연구는 외부 산업 지도" 문구에 있었다. 모든 카드에서 "외부 산업 지도"를 지정 문구(프로젝트가 직접 생성한 산업형 합성 지도, 단일 BSP 생성기, 학습 9장, 16대), 통신(범위 20 m 이진 연결, 패킷 수준 전송 모형, 지도 칸만 거침), 알고리즘(마스크 IPPO(PPO))으로 고쳤다.

## 가장 심각했던 오류 3건

1. WiSER-X의 venue "확인하지 못함"이 틀렸다. Crossref에 IEEE Robotics and Automation Letters 11(9), 10983--10990, 2026년 9월 게재본(DOI 10.1109/LRA.2026.3711857, 제목은 "Wireless Signal-Based Decentralized ..."로 약간 다름)이 있다. 카드의 수치는 arXiv v2 기준이라 게재본과 차이가 있을 수 있고 게재본 본문은 읽지 못했다. `.bib`를 @misc에서 @article로 바꿨다.
2. IR2의 거리 효율 개선율 순서가 뒤바뀌었다. 원문은 Preplanned 대비 최소 27.0%, Pursuit 대비 최소 6.6%인데 카드는 Pursuit, Preplanned 순으로 적어 대응이 반대였다. 같은 카드에서 시험 벤치마크를 "Explore-Bench 계열 [13]"이라 적은 것도 틀렸다. 참고문헌 [13]은 Cao et al. Science Robotics 2023이고 Explore-Bench는 [29]로 Map-Merge 문장에서 인용된다. 학습 설정 쪽 번호(4쪽)도 5쪽이 맞다.
3. Meeting-Merging-Mission의 평가 규모를 "환경 크기 3종 x 로봇 수 3종 시나리오"로 적은 것은 틀렸다. Table II는 로봇 수 3종(환경 크기 미명시), Table III은 환경 크기 3종(로봇 수 미명시)의 별도 표다. 표 사이 불일치(Burgard 반복 탐색 63.6 대 70.3)에 더해 독립 탐색 비율과 Rooker 값도 다르다는 점을 추가했다. (차순위: MEF-Explore의 H_r에 인력 항을 곱한다는 서술은 H_f 쪽이 맞다.)

## 평가 규모와 관행 소절 요약

"보고 없음"으로 적힌 칸(IR2의 학습 시드·칸 해상도, MEF-Explore의 시드, Gao의 시뮬레이터명·반복 횟수·지표 정의, WiSER-X의 칸 해상도, MoRoCo의 지연·손실 모형)은 원문 전체 키워드 검색(seed, resolution, packet, bandwidth, delay, simulator 등)으로 없음을 확인했다. 오차막대 칸은 IR2 Table I(표준편차 인쇄), MEF-Explore 그림 5, 6, 8~10, 12, Gao Fig. 9, WiSER-X Fig. 3(c), MoRoCo Table V~VI과 Fig. 16을 열어 확인했고 카드의 서술(없음, 있음)이 맞았다. 추가 관찰로 MEF-Explore는 로봇당 면적 50 m^2 서술과 10대·15대 실험(Map 1 218.6 m^2)의 면적이 맞지 않고, WiSER-X는 1.65배, 34%, 22%와 56%가 서로 환산되지 않는다. 두 관찰 모두 카드에 추가했고 원문에 설명은 없다.

## bib

4개 항목(IR2, Meeting-Merging-Mission, WiSER-X @article, MoRoCo @misc). MEF-Explore는 호와 월을 독립 출처로 확인하지 못해 제외하고 색인의 "서지 미완"에 적었다. IR2와 Meeting-Merging-Mission의 address는 Crossref event 필드로 채웠다.

## 확인하지 못한 항목

- MEF-Explore의 호와 월(Crossref에 없음, DBLP 차단).
- MoRoCo의 게재 venue(Crossref 검색에 게재본 없음, arXiv comments는 TRO 제출).
- IR2, Meeting-Merging-Mission, WiSER-X의 게재본 본문과 arXiv 본문의 차이(게재본을 열지 못함).
- MEF-Explore 부록 A, B와 MoRoCo 본문 8~11쪽(카드와 동일하게 미독).
- 다른 클러스터 카드와의 중복(작성자 기록을 재검색하지 않음).

## 수정한 파일

- `tan_2024_ir2_implicit_rendezvous.md`, `pongsirijinda_2025_mef_explore.md`, `gao_2022_meeting_merging_mission.md`, `jadhav_2024_wiser_x.md`, `tian_2025_moroco.md`
- `_part_F2_index.md`, `_part_F2.bib`, `_VERIFICATION_REPORT_F2.md`
- 그 밖의 폴더와 `archive\papers`, `thesis\raw`에는 쓰지 않았다. 받은 PDF와 추출 텍스트, 렌더링 PNG는 스크래치 폴더(`...\scratchpad\pdf_f2`, `out_f2`, `scripts_f2`)에 있다.
