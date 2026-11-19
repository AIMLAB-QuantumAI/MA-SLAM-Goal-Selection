# Phase 2b L2 색인: 로컬 원문 보유 논문 카드 (2026-11-18, 독립 검증 반영)

작업 범위: 로컬 `archive\papers` 원문이 있는 8편. 2026-11-18에 독립 검증자가 8편 모두 PDF 원문과 대조해 카드를 고쳤다(`_VERIFICATION_REPORT_L2.md`). 표와 그림 값은 해당 쪽을 PNG로 렌더링해 눈으로 대조했다. 8편 모두 검증 뒤에도 원문을 읽어 쓴 카드로 볼 수 있어 확인 수준은 "원문 확인"을 유지한다. 각 카드 맨 아래에 검증 기록 표가 있다.

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 다루는 병목 | 성능 증거 요약(사실만) |
|---|---|---|---|---|---|---|---|
| calzolari_2025_graph_rl_frontier_potential.md | Calzolari et al. | 2025 (arXiv v1, 읽은 판본 v3 2026-07-06) | arXiv 주석상 24th ECC 게재 승인(개최 정보 미확인) | 원문 확인 | arXiv 선공개본 | B2에 가까운 보상 설계(직접 병목 없음) | 비학습 frontier 기준선 2개 대비 2,500 스텝 평균 커버리지 약 97% 대 88%, 78%(1,000 환경). 기준선 곡선은 약 500 스텝에서 평탄. 학습 시드 수와 보상 항 ablation 보고 없음 |
| zhang_2025_optimistic_epsilon_greedy.md | Zhang et al. | 2025 (arXiv v1, 읽은 판본 v2 2026-05-04) | 미확인 | 원문 확인 | arXiv 선공개본 | 직접 병목 없음(B1과 느슨한 연결, 추정) | 학습 기준선 5개, 시드 5개, 중앙값과 사분위, 결과는 그래프 위주(표 값은 행렬 게임 가치 추정뿐). SMAC 4개 지도는 최종 승률이 겹치고 차이는 수렴 속도 |
| abboud_2026_arms_reward_shaping.md | Abboud et al. | 2026 (arXiv v1) | 미확인 | 원문 확인 | arXiv 선공개본 | B1의 보상 신호 측면 | 학습 지도 1장 POGEMA에서 IPPO 16대 누적 원보상 2155.95(ARMS) 대 1212.87(무성형), 1306.50(PBRS), 시드 10개. 같은 설정(추정 α=0.023)의 ARMS 처리량 0.002~0.010. 휴리스틱 계획기 기준선 없음 |
| akella_2025_decentralized_reward_shaping_limits.md | Akella | 2025 (arXiv v1) | 미확인 | 원문 확인 | arXiv 선공개본 | 직접 병목 없음(분산 학습형 성형은 IPPO와 차이가 없었다는 보고) | 시드 3개, 환경 1개, 3 에이전트. DMARL-RSA 대 IPPO 차이 1.01, p=0.421. 표 2에서 MAPPO와 나머지의 학습률·에폭이 다름 |
| pathak_2017_icm_curiosity.md | Pathak et al. | 2017 | ICML 2017 (PMLR 70, 2778--2787) | 원문 확인 | arXiv 선공개본(v1) | 희소 보상 탐색(B1과 가까움, 직접 병목 아님) | VizDoom 희소 보상 수렴 점수 A3C 0.0%, TRPO 26.0%, VIME+TRPO 46.1%, ICM+A3C 100.0%. 3개 독립 실행, 지도 탐색 평가 아님 |
| stachniss_2005_info_gain_rbpf_exploration.md | Stachniss et al. | 2005 | RSS 2005 (Robotics: Science and Systems I) | 원문 확인 | 기타(출판사 머리글 없음) | B2(정보 이득 효용), B7 설계 근거(추정) | 정량 비교 보고 없음, 실제 로봇 1회와 시뮬레이션 사례 |
| oskolkov_2025_sgn_cirl.md | Oskolkov et al. | 2025 (arXiv v1) | arXiv 초록에는 없음. Crossref에 Optical Memory and Neural Networks 35(S1), 2026-10 | 원문 확인(arXiv v1) | arXiv 선공개본 | B1(모방, 커리큘럼 요소) | 장면 그래프 유무만 비교, 표 II 복잡 장면 최대 +22%p. 시드 보고와 IL·CL 개별 ablation 없음. 본문과 표의 수치 집계 조건이 연결되지 않음 |
| kim_2026_mpc_guided_il_rl_auv.md | Kim et al. | 2026 | IEEE Access vol. 14, pp. 99636--99648 | 원문 확인 | 게재본 | B1(모방 초기화 후 RL), B2 | 50,000 스텝 체크포인트 성공률 98.3% 대 84.7%(처음부터 SAC), 시드 1042 한 실행. MPC 대비 최종 98.19% 대 99.27%(그림 5, 평가 에피소드 50,000개) |

## 읽지 못한 절

- zhang_2025: 참고문헌 절 중 문헌 [16] 이후는 읽지 않음(본문, 부록 A·B는 읽음). 부록 증명의 정오는 검증하지 않았다.
- abboud_2026: 참고문헌 절 중 앞부분만 읽음(본문 §1~7과 표·그림은 읽음).
- pathak_2017: 참고문헌 절 중 앞부분만 읽음(본문, 표, 토의는 읽음).
- stachniss_2005: 참고문헌 절 중 앞부분만 읽음(본문은 읽음).
- calzolari, akella, oskolkov, kim: 본문과 참고문헌을 읽음.

## 확인하지 못한 항목

- calzolari_2025: ECC 게재본의 개최 연도, 개최지, 쪽, 월과 DOI. 학습 시드 수. 그림 3(b) 음영의 의미. 기준선 곡선이 평탄해지는 이유. 학습/평가 분할 규칙.
- zhang_2025: 게재 venue. 그림 5의 가로축 단위(×10^2)가 다른 그림(×10^4)과 다른 이유.
- abboud_2026: 표 1의 탐색 계수 α(§6.3의 "all previous experiments ... 0.023"에서 읽은 해석은 추정). No, PBRS의 처리량 값. 학습·계산 시간. 게재 venue.
- akella_2025: 표 1 "Training Final Reward"의 정의(원 보상인지 성형 포함인지), 성형망 손실식. 게재 venue. §3.2와 표 2의 학습률 불일치의 원인.
- pathak_2017: 게재본 PDF 판본과의 차이(읽은 것은 arXiv v1). DOI. PMLR 페이지의 개최지 표기(개최지는 PDF p.1에서만 확인).
- stachniss_2005: 게재 쪽, 개최지. PDF 판본 표기. 건물 79 실험의 실제 로봇 여부.
- oskolkov_2025: 표 II와 §IV-C·D 본문 평균의 집계 차이, 표 III 괄호 값의 기준 행, 시드 수, 풀링 차원(512 대 518), Optical Memory and Neural Networks 게재본과의 차이.
- kim_2026: 그림 5·8의 학습 시드 수. 학습 총 시간. 호(number).

## 서지 미완 항목

| 논문 | 사유 | `_part_L2.bib` |
|---|---|---|
| Stachniss, Grisetti, Burgard 2005 | Crossref에 쪽 없음, 개최지는 열어 본 페이지에서 확인하지 못함 | 제외 |
| arXiv 전용 4편(Calzolari, Zhang, Abboud, Akella) | 게재본 서지를 확인하지 못해 `@misc` arXiv 항목으로만 수록. arXiv 초록 페이지로 제목, 저자, 번호, 날짜 확인 | 수록(note에 명시) |
| Oskolkov et al. | Crossref에서 게재본(Optical Memory and Neural Networks) 서지를 확인해 `@article`로 수록. 저자 순서가 arXiv와 다르고 내용은 arXiv v1을 읽음 | 수록(note에 명시) |
| Kim et al. 2026 | 호(number)는 Crossref에 없음. 월은 PDF 첫 쪽 게재일 | 수록(note에 명시) |
| Pathak et al. 2017 | 쪽과 월은 PMLR 페이지, 개최지는 PDF 첫 쪽 | 수록 |

## 판단이 어려웠던 점

- zhang_2025와 akella_2025는 이 연구의 조건(다중 로봇 지도 탐색, 마스크 후보 선택)과 환경이 멀어 "직접 다룬 병목 없음"으로 적었다. 가설은 추정으로 표시했다.
- 그림에만 있는 결과(zhang, abboud MAPPO 수치, calzolari 기준선 곡선, pathak 그림 8)는 눈금 판독이며 "추정"으로 표시했다.
- abboud_2026의 표 1 누적 보상 값과 같은 설정(추정 α=0.023)에서의 처리량 값이 함께 보고되어 있어 카드에 두 사실을 모두 적었다.
- kim_2026의 평가 에피소드 수(50,000, 500,000)는 환경 무작위성 표본이고 학습 시드 반복이 아니라고 구분했다.
