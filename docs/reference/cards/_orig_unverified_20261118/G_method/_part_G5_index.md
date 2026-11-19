# G5 외부 공개 논문 카드 색인 (2026-11-18)

6편 모두 공개 arXiv 원문을 받아 읽었다(PDF는 스크래치 폴더에만 두었고 `archive\papers`에는 넣지 않음). 서지는 원문 1쪽과 arXiv 초록 페이지(제목, 저자, 제출일)로 대조했고, Kim 등과 Agarwal 등은 Crossref 제목 조회도 했다.

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 다루는 병목 | 성능 증거의 강도 (한 줄) |
|---|---|---|---|---|---|---|---|
| kim_2019_message_dropout.md | Kim et al. | 2019 | AAAI-19 (Crossref: 33(1), 6079--6086) | 원문 확인 | arXiv 1902.06527 v1 | B5 | 같은 계열 변형(단순 DCC, FDC, MADDPG)과 비교, 7시드 평균, 수치는 그림에만 있고 구간·검정 없음 |
| hu_2022_laurel_practical_communication.md | Hu et al. | 2022 | 게재 확인 못함(원문 "Under Review") | 원문 확인 | arXiv 2209.01288 v1 | B5, B4 | 무선 모형(경쟁·간섭·손실) 아래 QMix, TarMAC, CommNet, IC3Net과 비교, 5시드, 표 2 평균 스텝 차 5.08, 5.68, 11.67, 검정 없음 |
| xue_2026_task_oriented_3d_semantics.md | Xue et al. | 2026 | 게재 확인 못함 | 원문 확인 | arXiv 2602.08624 v1 | B4, B3 | 기준선은 원시 데이터 주기 전송 하나, 6대에서 통신량 858.6 Mb 대 4.0 Mb, 완료 1,054 대 281 스텝, 반복·통계 보고 없음 |
| agarwal_2021_statistical_precipice.md | Agarwal et al. | 2021 | NeurIPS 2021 (35th) | 원문 확인(본문), 부록 읽지 못함 | arXiv 2108.13264 v4 | B6 | 성능 개선 주장이 아닌 평가 방법론, Atari 100k 알고리즘당 100실행 재현 실험이 근거 |
| colas_2018_how_many_seeds.md | Colas et al. | 2018 | 게재 확인 못함(튜토리얼) | 원문 확인 | arXiv 1806.08295 v2 | B6 | 성능 개선 주장 없음, Half-Cheetah DDPG 한 쌍과 42개 측정값으로 시드 수 산정 예시 |
| roupassov_2026_survival_dynamics_erl.md | Roupassov-Ruiz et al. | 2026 | 게재 확인 못함 | 원문 확인 | arXiv 2601.04365 v2 | B6, B1(추정) | 인공생명 단일 환경, 정책당 4000 시행, PERL 대 NERL RMST 차 201.69 스텝, 이 연구 조건과 멀다 |

## 읽지 못한 절
- Agarwal et al.: 부록 A(A.2 ~ A.7)와 본문이 인용한 부록 그림(A.13 ~ A.18, A.32), 참고문헌 12쪽 이후. 카드의 모든 수치는 본문 1~10쪽에서만 가져왔다.
- 그 밖의 5편은 본문, 부록, 참고문헌까지 전체를 읽었다.
- 그림(곡선)만으로 제시된 값은 읽지 않았다: Kim et al. 그림 3~7, Hu et al. 그림 3~5(그림 6은 형태만 확인). 해당 카드에는 "수치는 그림만"으로 표시했다.

## 확인하지 못한 항목
- Xue et al.: 시뮬레이터 이름, B_max 값, 이벤트 임계값(δ_p, δ_θ, δ_E), 반복·시드 수, PiDiNet 학습 여부, 통신 지연과 손실 모형. 원문에서 찾지 못함.
- Hu et al.: 표 1과 표 2의 "±"가 표준편차인지 분산인지, 표 1이 온폴리시인지 오프폴리시인지, 학습 시간·통신량 보고.
- Kim et al.: 게재본(AAAI Proceedings)과 arXiv v1의 본문 차이, 그림 3의 구체적 수치.
- Colas et al.: 정식 게재 여부(원문에 venue 없음).

## 서지 미완 항목
| 논문 | 미확인 필드 | 처리 |
|---|---|---|
| Kim et al. 2019 | 개최 도시(Honolulu 여부), 개최 월 | `_part_G5.bib`에는 AAAI 항목을 넣지 않고 arXiv 항목만 임시로 넣음 |
| Agarwal et al. 2021 | NeurIPS proceedings 권, 쪽, 개최 도시, 월 (Crossref에서 DOI를 찾지 못함) | arXiv 항목만 임시로 넣음 |
| Hu et al. 2022, Xue et al. 2026, Colas et al. 2018, Roupassov-Ruiz et al. 2026 | 게재본 존재 여부 | arXiv 항목으로만 넣음. Hu 등은 원문 머리글이 "Under Review" |

## 판단이 어려웠던 점
- Xue et al.의 초록 대표 수치(858.6 Mb 대 4.0 Mb, 1,054 대 281 스텝)가 6대 확장 설정의 값이다. 기본 4대 설정은 통신량 205.2 Mb 대 5.4 Mb, 스텝 370 대 324이다. 카드에 둘 다 적었다.
- Colas et al. 원문 안에서 부트스트랩 검정의 최소 표본 기준이 16쪽("<10")과 18~19쪽("20 미만")에서 다르다. 카드에 불일치로 적었다.
- Roupassov-Ruiz et al.은 PERL의 검열 비율(902/4000)이 NERL(479/4000)보다 높아 RMST가 2000 스텝 상한에 의존한다. 정책 크기와 튜닝 노력의 동등성은 원문에서 찾지 못했다.
- Agarwal et al.과 Colas et al.은 성능 개선 논문이 아니라 평가 방법 논문이어서 "성능 증거의 강도"를 개선율이 아닌 근거 규모로 적었다.
- Kim et al.과 Hu et al.의 핵심 곡선 값이 그림에만 있어 개선 폭을 쪽·표 번호로 인용할 수 없는 항목이 있다(Hu et al.은 표 1, 표 2가 있어 일부 인용 가능).
