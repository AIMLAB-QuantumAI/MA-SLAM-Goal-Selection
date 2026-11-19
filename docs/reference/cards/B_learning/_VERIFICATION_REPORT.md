# 클러스터 B 독립 검증 보고서 (2026-11-18)

대상: `docs\reference\cards\B_learning\` 의 논문 카드 14편, `_INDEX.md`, `_verified.bib`, `_NEED_DOWNLOAD.md`. 방법: 카드를 믿지 않고 주장마다 원문에서 근거 줄을 찾았다. 로컬 원문이 있는 10편(Tan, Chiun, Ma, Niroui, Sartoretti, Yu, Patel, Wagner, Yan, Ng)은 `thesis\raw` 또는 `archive\papers`를 읽었고(Ng는 raw 텍스트가 깨져 `archive\papers` PDF를 PyMuPDF로 다시 추출), 로컬에 없는 4편(Huang, Chaplot, Pardo, Ramakrishnan)은 arXiv PDF를 내려받아 텍스트를 추출해 대조했다. 서지는 Crossref API, PMLR, mlanthology, arXiv 목록, kt.ijs.si, DARS 2024 CFP 페이지를 열어 확인했다. `archive\papers`에는 아무 파일도 넣지 않았다(내려받은 PDF는 스크래치 폴더에만 있다).

## 1. 카드별 결과

"검사한 주장 수"는 각 카드 맨 아래 검증 기록 표의 행 수이다(행 하나가 주장 한 건 또는 묶음). 판정 열은 확인됨 / 수정 / 삭제 / 확인하지 못함 순서이다.

| 카드 | 서지에서 바뀐 필드 | 원문 형태 변경 | 검사한 주장 수 | 판정(확인/수정/삭제/불가) | 최종 확인 수준 |
|---|---|---|---|---|---|
| Tan 2023 | 없음(전부 Crossref로 확인) | 게재본 유지(증거 줄 추가) | 17 | 9 / 5 / 3 / 0 | 원문 확인 |
| Chiun 2025 (MARVEL) | 저자 5명 전부 교체 | 게재본 → arXiv 선공개본 | 22 | 9 / 8 / 5 / 0 | 원문 확인(재작성) |
| Ma 2025 | 권 34, 학회 이름, 개최월을 확인하지 못함으로 변경 | arXiv 및 수록본 → arXiv 선공개본 | 18 | 7 / 7 / 3 / 1 | 원문 확인(재작성) |
| Niroui 2019 | 저자 3번째 Navid Kashiri → Zendai Kashino | 게재본 → 게재 승인 원고 | 17 | 4 / 8 / 5 / 0 | 원문 확인(재작성) |
| Sartoretti 2019 (PRIMAL) | DOI 10.1109/LRA.2019.2900861(존재하지 않음) → 10.1109/LRA.2019.2903261 | 게재본 → arXiv 선공개본 | 19 | 7 / 6 / 5 / 1 | 원문 확인(재작성) |
| Yu 2022 | 없음(서지는 맞음). venue 표기를 NeurIPS 2022 Datasets and Benchmarks Track 35권으로 정리 | 게재본 → arXiv 선공개본 | 17 | 2 / 9 / 6 / 0 | 원문 확인(재작성) |
| Huang 2022 | 개최지(Hutchinson Island) 삭제, 쪽 없음 확인 | 게재본 → arXiv 판(v3) | 18 | 2 / 7 / 8 / 1 | 원문 확인(재작성) |
| Pardo 2018 | 쪽 불일치 기록(PMLR 4045-4054, arXiv 4042-4051), DOI 확인하지 못함 | arXiv 및 PMLR 대조 → arXiv v4 | 15 | 4 / 4 / 7 / 0 | 원문 확인(발췌 대조, 결론 절 세부 미확인) |
| Chaplot 2020 | 월과 개최지(April 2020, Addis Ababa) → 확인하지 못함 | 게재 승인 원고 → arXiv 선공개본 | 19 | 5 / 7 / 6 / 1 | 원문 확인(재작성) |
| Ng 1999 | 개최지와 월(Bled, June)을 kt.ijs.si에서 확인, 쪽 확인 | 게재본 → 확인하지 못함 | 14 | 4 / 5 / 5 / 0 | 원문 확인(발췌 대조, 실험 수치는 텍스트에서 숫자 소실로 미확인) |
| Patel 2025 | 저자 순서 불일치 기록(원문 Bedi, Manocha / Crossref Manocha, Bedi) | arXiv 및 수록본 → arXiv 판(v9) | 15 | 3 / 8 / 4 / 0 | 원문 확인(재작성) |
| Wagner 2023 | OpenReview ID 83 → 83rgSFPpws, 제1저자 이름 Stefan Sylvius | 게재본 유지 | 16 | 2 / 6 / 8 / 0 | 원문 확인(재작성) |
| Yan 2024 | 없음 | 선공개본 유지 | 15 | 2 / 5 / 8 / 0 | 원문 확인(재작성) |
| Ramakrishnan 2020 | LNCS 권 12350, Glasgow, August → 확인하지 못함 | arXiv 및 출판본 → arXiv 판(v2) | 16 | 2 / 4 / 9 / 1 | 원문 확인(재작성) |

최종 확인 수준: 14편 전부 "원문 확인" 유지. 다만 이 검증으로 카드를 직접 원문 기준으로 다시 썼으므로 "(재작성)"으로 표시한 카드는 수정 전 카드와 내용이 크게 다르다. 수정 전 카드는 절반 이상이 근거 없는 주장이어서 그대로라면 "초록만 확인"으로 낮춰야 했던 카드가 많다(MARVEL, Niroui, Wagner, Yan, Ramakrishnan, Huang, Chaplot, Yu 등). 재작성 뒤 카드의 수치는 모두 이 검증에서 읽은 원문에서 나온 것이다. 확인 수준 칸이 비어 있던 4개 카드(Chaplot, Ng, Pardo, Wagner)는 "원문 확인"으로 채웠고 검증 범위는 `_INDEX.md` 표에 따로 적었다.

## 2. 가장 심각했던 오류 5건

1. **MARVEL 카드의 Table I 수치가 원문에 없다.** 카드는 "MARVEL 1,048.2 m, NBVP 1,221.7 m, 최근접 대비 26.0% 단축, 성공률 100 대 92, 88, 81"을 적었다. 원문 Table I(4대)은 MARVEL 357.5, NBVP 416.50, Nearest 417.92, MMPF 427.30, Learnt-Greedy 433.03이고 성공률은 99, 95, 100, 92, 100이다. 14.2%만 원문 서술과 맞는다. 저자 명단도 Chuan-en Chiun 외 5명이 아니라 Jimmy Chiun, Shizhe Zhang, Yizhuo Wang, Yuhong Cao, Guillaume Sartoretti이다. 알고리즘도 SAC인데 카드는 이를 밝히지 않았다.
2. **Niroui 카드의 "21.4% 시간 단축, 주행 거리 17.8%, Burgard 대비 12.6%, 15분 안에 95% 이상"이 원문에 없다.** 원문은 정규화 목적함수 평균 A3C 0.67 대 Hybrid 0.65이고, 실물 시험은 15 x 15 m에서 97% 커버리지, 프론티어 44곳, 95 m, 835초이다. 액터는 프론티어를 직접 고르지 않고 스칼라 거리 가중치 하나를 출력한다. 저자 3번째 이름과 bib의 저자도 틀렸다(Kashino, Zendai).
3. **Wagner 카드가 방법을 잘못 설명한다.** 카드는 "순환 벌점 + PPO", 감쇠 합 수식, "PPO와 ICM이 0%로 실패, 10M 스텝에 전 환경 100% 성공, 시드 5~10개"를 적었다. 원문은 표 형태 SARSA이고 벌점은 -1(식 1)이며 시드는 3회 실행, 사전 학습 5M 스텝, 비교 기준은 C-BET, NovelD, RIDE, RND, IMPALA이다. 6개 MiniGrid 환경 중 3개에서 빨리 수렴하고 일부 환경은 표 형태 방법이 다루지 못한다고 저자가 쓴다.
4. **Ma 2025 카드의 "99.2% 통신 절감 모델이 mtsp 대비 이동 거리 7.0% 단축"이 틀렸다.** 7.0%는 원문 어디에도 없다. Table 1의 N = 4에서 메시지 전용 모델은 205.7, mtsp_based는 200.8로 오히려 약 2.4% 길다(초록은 "2.4% 희생"). 카드는 2.4%를 지도 공유 변형 대비 증가로 잘못 귀속했고, 9.2%는 지도 공유 변형 대 mtsp의 값이다. 저자 한계로 적은 "상시 통신 가정(665행)"도 원문에 없다(그 줄은 간헐적 통신을 향후 과제로 적은 것).
5. **Chaplot, Ramakrishnan 카드의 휴리스틱 비교 수치와 평가 설명이 지어낸 값이다.** Chaplot 카드의 "FBE 81.0%, 전역 정책을 FBE로 바꾼 변형 88.1%, 17% 앞섬, 전역 정책 주기 36스텝"에서 원문은 FBE 교체 변형 0.925(ANS 0.948), 큰 장면 0.782 대 0.862, 주기 25 스텝(36은 PPO 미니배치 수)이다. Ramakrishnan 카드는 FBE와 Curiosity를 비교 대상으로, 95% 조기 종료 배제와 AUC 평가 체계를 해결책으로 적었으나 원문에 이 비교와 AUC가 없고 Chaplot의 994/459 에피소드 수를 가져다 썼다.

차순위 오류: PRIMAL의 DOI(10.1109/LRA.2019.2900861)는 Crossref에 존재하지 않는다(정정 DOI 10.1109/LRA.2019.2903261). Yan 2024 카드는 AdaZero가 고정 엔트로피 계수를 조절하는 방법이라고 썼으나 원문은 내재 보상 세기를 상태 숙달도로 조절한다. Huang 카드의 환경(µRTS 8x8, 16x16)과 "승률", 5M~10M 스텝 수치도 원문에 없다(실제: 4x4~24x24 자원 채취, 500,000 스텝, 반환). Ng 카드의 자전거 균형 제어 실험은 원문의 실험이 아니라 인용된 선행 사례이다.

종합 절(수정 전 `_INDEX.md` 5절)의 "결정적으로 지지", "필연적", "완패" 등은 카드 안의 근거 없는 서술과 문헌 몇 편의 보고를 일반 법칙으로 쓴 것이었다. 5절을 가설마다 일치하는 보고, 상충 또는 무관한 보고, 한계 순서로 다시 썼다.

## 3. `_verified.bib` 변경

- 수정 전: 10개 항목 + `_INDEX.md` "서지 미완" 4편.
- 수정 후: 14개 항목, 지운 항목 0개. 서지 미완 4편(Huang, Chaplot, Wagner, Yan)은 온라인 전용 학회·저널 서지로 필드를 독립 출처에서 확인한 만큼만 적어 항목으로 만들었다.
- 기존 10개 항목에서 고친 것: MARVEL 저자 전체, Niroui 저자 1명, PRIMAL DOI, Ma 항목은 `@incollection`으로 바꾸고 확인하지 못한 권, 학회 이름, 개최지, 월 필드를 뺌, Ramakrishnan 항목도 `@incollection`으로 바꾸고 LNCS 권 12350, 개최지, 월을 뺌, Patel은 저자 순서 불일치를 note에 기록.
- 확인하지 못해 필드를 적지 않은 목록은 `_INDEX.md` 3절 표에 있다.
- `_NEED_DOWNLOAD.md`: 항목 1개 유지. 저자를 "J. Li et al."에서 Bing Li, Kaixin Chen, Zhaoyi Song, Rongqing Zhang, Xiang Cheng으로 정정(Crossref에서 제목, 저자, vol 25, no 1, 쪽 102-116, 2026-01 일치).

## 4. 독립 출처로 확인하지 못해 "확인하지 못함"으로 둔 항목

- Ma 2025: SPAR 권 번호(34), 이 장이 DARS 2024 논문집에 속한다는 출판사 확인, 개최월. 출판사 페이지(link.springer.com)가 로그인 단계로 연결되어 열리지 않았다. DARS 2024 자체(Cornell Tech, 2024-10-28~30)는 CFP 페이지로 확인했다.
- Ramakrishnan 2020: LNCS 권 번호, 개최지, 월(Crossref 레코드에 없음).
- Chaplot 2020: 월, 개최지, OpenReview 페이지 직접 열람(인증 화면), DOI(없음으로 보임, 확인하지 못함).
- Huang & Ontañón 2022: 쪽 번호(없는 것으로 보임), 개최지. 출판본과의 쪽 단위 대조.
- Pardo 2018: DOI. 논문 후반(Section 4 Discussion, Section 5 Conclusion)의 저자 한계 문구.
- Ng 1999: DOI, 원문 형태(출판사 머리글 없음), 실험 결과 수치(텍스트 추출에서 숫자 소실).
- Wagner 2023: DOI. arXiv ID와 정확한 월은 원문 머리글과 검색 결과에 의존.
- Yan 2024: 게재본 존재 여부(제목과 저자가 다른 IJCAI 2026 논문이 같은 연구의 게재본인지 확인하지 못함).
- Tan 2023: NF의 총 스텝과 이동 거리, 0% CSP 수치는 Fig. 4, Fig. 5 이미지에만 있어 읽지 못했고 카드에서 뺐다.
- 대부분의 arXiv 판 카드: 출판본 쪽 번호와의 대응(카드의 쪽 번호는 arXiv 판 또는 원고 판의 쪽이다).
- 모든 카드: 시드 수. 원문이 보고하지 않은 경우 "보고 없음"으로 적었다.

## 5. 참고: 다른 클러스터와 겹치는 카드

PRIMAL(A_coordination), Tan(C_comm, D_tmc), MARVEL(D_tmc), Ma(C_comm, D_tmc)는 다른 폴더에도 카드가 있다. 이 폴더 밖이라 열람만 했고 수정하지 않았다. 훑어본 범위에서 PRIMAL DOI, MARVEL 저자, Ma Table 1의 205.7 대 200.8 해석은 이 검증과 일치했다. 나머지 내용은 대조하지 않았다.
