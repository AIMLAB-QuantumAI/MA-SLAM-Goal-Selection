# G5 외부 공개 논문 카드 색인 (2026-11-18, 독립 검증 반영)

6편 모두 공개 arXiv 원문을 받아 읽었다(PDF는 스크래치 폴더에만 두었고 `archive\papers`에는 넣지 않음). 독립 검증(검증-G5)에서 6편 모두 원문을 다시 열어 카드의 주장을 대조했고, 표의 값은 쪽을 렌더링해 확인했다. 검증 내용은 각 카드 맨 아래 "검증 기록" 소절과 `_VERIFICATION_REPORT_G5.md`에 있다.

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 다루는 병목 | 성능 증거의 강도 (한 줄) |
|---|---|---|---|---|---|---|---|
| kim_2019_message_dropout.md | Kim et al. | 2019 | AAAI-19 (33(1), 6079--6086, DOI 10.1609/aaai.v33i01.33016079, AAAI 게재 페이지와 Crossref 확인) | 원문 확인 | arXiv 1902.06527 v1 | B5 | 같은 계열 변형(단순 DCC, FDC, MADDPG)과 비교, pursuit와 navigation 7시드 평균(waterworld는 시드 수 명시 없음), 수치는 그림에만 있고 구간·검정 없음 |
| hu_2022_laurel_practical_communication.md | Hu et al. | 2022 | 게재 확인 못함(원문 "Under Review") | 원문 확인 | arXiv 2209.01288 v1 | B5, B4 | 무선 모형(경쟁·간섭·손실) 아래 QMix, TarMAC, CommNet, IC3Net과 비교, 5시드, 표 2 IC3Net 대비 평균 스텝 차 5.08, 5.68, 11.67, 오프폴리시에서 TarMAC과는 수렴 스텝이 비슷하고 수렴 속도와 분산에서 차이, 검정 없음 |
| xue_2026_task_oriented_3d_semantics.md | Xue et al. | 2026 | 게재 확인 못함 | 원문 확인 | arXiv 2602.08624 v1 | B4, B3 | 기준선은 원시 데이터 주기 전송 하나, 6대에서 통신량 858.6 Mb 대 4.0 Mb, 완료 1,054 대 281 스텝(4대는 370 대 324), 반복·통계 보고 없음 |
| agarwal_2021_statistical_precipice.md | Agarwal et al. | 2021 | NeurIPS 2021, Advances in Neural Information Processing Systems 34, 29304--29320 (proceedings 페이지 확인) | 원문 확인(본문 1~12쪽), 부록 미확인 | arXiv 2108.13264 v4 | B6 | 성능 개선 주장이 아닌 평가 방법론, Atari 100k 알고리즘당 100실행 재현 실험이 근거 |
| colas_2018_how_many_seeds.md | Colas et al. | 2018 | 게재 확인 못함(튜토리얼) | 원문 확인 | arXiv 1806.08295 v2 | B6 | 성능 개선 주장 없음, Half-Cheetah DDPG 한 쌍과 42개 측정값으로 시드 수 산정 예시 |
| roupassov_2026_survival_dynamics_erl.md | Roupassov-Ruiz et al. | 2026 | 게재 확인 못함 | 원문 확인 | arXiv 2601.04365 v2 | B6, B1(추정) | 인공생명 단일 환경, 정책당 4000 시행, PERL 대 NERL RMST 차 201.69 스텝, 이 연구 조건과 멀다 |

## 독립 검증에서 수정한 주요 사항

- Hu et al.: 그림 3 서술이 "기준선보다 짧다"로 과일반화되어 있었다. 오프폴리시에서 TarMAC과는 수렴 스텝 수가 비슷하고 LAUREL이 더 빨리, 더 작은 분산으로 수렴한다는 것이 원문 서술이다(10쪽).
- Kim et al.: 입실론 감소 구간(pursuit 2x10^6, navigation 4x10^5), waterworld 시드 수 미명시, 모델 구조 서술과 그림 3의 쪽 번호를 바로잡았다. 식 (4)와 식 (6)의 마스크 표기(Bernoulli(p))와 본문의 드롭 확률 p가 어긋나는 점을 추가했다.
- Xue et al.: "목표 후보와 자기 위치를 정확히 안다"는 전제는 원문에 근거가 없어 주행거리계 기반 상태 추정과 국소 충돌 회피로 고쳤다. 비트 예산 절 번호(III-B)와 4대 스텝 차이의 쪽 번호(4쪽)를 바로잡았다.
- Colas et al.: 경험적 오류율 절차의 반복 수 T=1000은 원문의 예시값이다. 성능 지표 정의는 4쪽이다.
- Agarwal et al.: DM Control 서술을 원문대로 "대부분의 알고리즘이 일관되게 높은 순위에 있지 않다"로 고쳤다. proceedings 권과 쪽을 확인했다.
- Roupassov-Ruiz et al.: 원 테스트베드 연도 표기(초록 1992, 참고문헌 1991)와 표 1의 학습률·돌연변이율 서술 범위를 바로잡았다.

## 읽지 못한 절
- Agarwal et al.: 부록 A(13쪽 이후)와 본문이 인용한 부록 그림(A.13 ~ A.18, A.32). 카드의 모든 수치는 본문 1~12쪽에서만 가져왔다.
- 그 밖의 5편은 본문, 부록, 참고문헌까지 전체를 읽었다.
- 그림(곡선)만으로 제시된 값은 읽지 않았다: Kim et al. 그림 3~7, Hu et al. 그림 3~5(그림 6은 형태만 확인).

## 확인하지 못한 항목
- Xue et al.: 시뮬레이터 이름, B_max 값, 이벤트 임계값(δ_p, δ_θ, δ_E), 반복·시드 수, PiDiNet 학습 여부, 통신 지연과 손실 모형. 원문 전체에서 찾지 못함.
- Hu et al.: 표 1과 표 2의 "±"가 표준편차인지 분산인지(원문은 부록 C.2에서 "평균과 분산"이라고만 씀), 표 1이 온폴리시인지 오프폴리시인지, 학습 시간·통신량 보고.
- Kim et al.: 게재본(AAAI Proceedings)과 arXiv v1의 본문 차이, 그림 3의 구체적 수치, 개최 도시와 월.
- Agarwal et al.: NeurIPS 개최 도시와 DOI(proceedings 페이지에 DOI 없음).
- Colas et al., Hu et al., Xue et al., Roupassov-Ruiz et al.: 게재본 존재 여부(Crossref 제목 검색 상위 2건과 arXiv 초록 페이지에서 찾지 못했을 뿐 없다는 증명은 아님).

## 서지 처리 (`_part_G5.bib`)
- 6개 항목 모두 직접 열어 본 출처로 확인한 필드만 포함한다. Kim 등과 Agarwal 등은 게재본 항목(`@inproceedings`)으로 교체했고, 개최 도시와 월은 확인한 출처에 없어 넣지 않았다. 나머지 4편은 arXiv 항목이다.

## 판단이 어려웠던 점
- Xue et al.의 초록 대표 수치(858.6 Mb 대 4.0 Mb, 1,054 대 281 스텝)가 6대 확장 설정의 값이다. 기본 4대 설정은 통신량 205.2 Mb 대 5.4 Mb, 스텝 370 대 324이다(4쪽, 그림 2).
- Colas et al. 원문 안에서 부트스트랩 검정의 최소 표본 기준이 16쪽("<10")과 18~19쪽("20 미만")에서 다르다.
- Roupassov-Ruiz et al.은 PERL의 검열 비율(902/4000)이 NERL(479/4000)보다 높아 RMST가 2000 스텝 상한에 의존한다. 정책 크기와 튜닝 노력의 동등성은 원문에서 찾지 못했다.
- Agarwal et al.과 Colas et al.은 성능 개선 논문이 아니라 평가 방법 논문이어서 "성능 증거의 강도"를 개선율이 아닌 근거 규모로 적었다.
- Kim et al.과 Hu et al.의 핵심 곡선 값이 그림에만 있어 개선 폭을 쪽·표 번호로 인용할 수 없는 항목이 있다(Hu et al.은 표 1, 표 2가 있어 일부 인용 가능).
