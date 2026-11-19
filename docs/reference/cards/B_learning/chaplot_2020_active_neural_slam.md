# Learning to Explore using Active Neural SLAM

## 서지
- 저자: Devendra Singh Chaplot, Dhiraj Gandhi, Saurabh Gupta, Abhinav Gupta, Ruslan Salakhutdinov (arXiv 목록 순서)
- 제목: Learning to Explore using Active Neural SLAM
- venue(학술지·학회 전체 이름): International Conference on Learning Representations (ICLR 2020). arXiv 코멘트 "Published in ICLR-2020", 검색으로 확인한 DBLP식 목록은 제8회 ICLR 2020, 출판 OpenReview.net, OpenReview forum id HklXn1BKDH
- 연도 / 권(호) / 쪽 / 월: 2020 / 권·쪽 없음 / 월 확인하지 못함 (개최지와 월은 열람한 출처에 명시가 없어 삭제. 이전 카드의 "April 2020, Addis Ababa"는 확인하지 못함)
- DOI 또는 arXiv ID: DOI는 열람한 출처에 없음, arXiv:2004.05155v1 [cs.CV] 10 Apr 2020
- 확인 수준: 원문 확인 (arXiv PDF를 내려받아 텍스트 추출 후 대조. 로컬 thesis/raw에는 없음)
- 확인한 파일 또는 URL: https://arxiv.org/pdf/2004.05155 (PDF 텍스트 대조), http://export.arxiv.org/api/query?id_list=2004.05155 (저자, 코멘트), 웹 검색 결과로 확인한 서지 목록(researchr.org/publication/ChaplotG00S20, mlanthology.org/iclr/2020/chaplot2020iclr-learning). OpenReview 페이지는 인증 화면이 떠서 열람하지 못함
- 원문 형태: arXiv 선공개본 (증거: 원문 "arXiv:2004.05155v1 [cs.CV] 10 Apr 2020"). 아래 쪽 번호는 arXiv 판 쪽이다.

## 문제 정의
저자들은 RGB 영상과 운동 센서로 미지의 3D 실내 환경을 탐색해 커버리지(탐색 면적)를 최대화하는 문제를 다룬다. 엔드투엔드 RL은 수백만 프레임의 경험이 필요하다고 서술하며(초록), 학습 기반 모듈과 해석적 경로 계획기를 결합한 모듈형 계층 구조를 제안한다.

## 해결 방법과 핵심 아이디어
- 구성(Section 4): Neural SLAM 모듈(지도와 자세 추정), Global policy(지도와 자세를 입력으로 장기 목표를 출력), Local policy(해석적 경로 계획기가 준 단기 목표로 이동)(p. 4).
- Global policy 입력은 8 x G x G 텐서이고 출력은 G x G 공간의 장기 목표 한 곳이다. G = 240이다(Section 4, Appendix D~E).
- Global policy는 25 타임스텝마다 새 목표를 샘플링하고 PPO로 학습한다. 보상은 커버리지 증가량(m2)에 0.02를 곱한 값이다. 병렬 스레드 72개, 호라이즌 40 스텝, 학습률 2.5e-5, 할인율 0.99, 엔트로피 계수 0.001(Appendix E, p. 18).
- 비교한 기준 RL 정책들도 같은 커버리지 증가 보상을 받는 PPO이다(Section 5, p. 6).

## 성능 기여
- 조건(Section 6, p. 7): 모든 모델을 Gibson 학습 장면에서 1천만 프레임 학습. Gibson 검증 14개 미지 장면에서 994 에피소드 평균, 에피소드 길이 1,000 스텝 고정. 시드 수는 보고 없음.
- Table 1 (Gibson Val, 커버리지 비율 / 면적 m2): RL + 3LConv 0.737 / 22.838, RL + Res18 0.747 / 23.188, RL + Res18 + AuxDepth 0.779 / 24.467, RL + Res18 + ProjDepth 0.789 / 24.863, ANS 0.948 / 32.701. MP3D 테스트(Gibson 학습 모델 영역 일반화): ANS 0.521 / 73.281, 최선 기준 0.378 / 54.775.
- 소거 실험 Table 2 (Gibson Val Overall, Large, Small): ANS 0.948(Large 0.862, Small 0.983). Global policy를 프론티어 기반 탐색(FBE, 가장 가까운 프론티어 선택)으로 교체한 변형 0.925(Large 0.782, Small 0.982). 본문은 FBE가 작은 장면에서는 비슷하고 큰 장면에서는 약 10% 낮다고 서술한다(p. 8). 이 FBE 비교는 학습된 Neural SLAM과 Local policy를 공유하는 소거 변형에서의 결과이다. 순수 FBE 단독 기준의 별도 수치는 이 논문에 보고 없음.
- 실물: Locobot으로 아파트 거실 탐색(Fig. 5, p. 9). PointGoal 과제로의 전이 결과도 있다(p. 9, 이 카드의 범위 밖).

## 한계 및 후속 연구 과제
- 저자가 밝힌 향후 과제(Conclusion, p. 10): 의미(semantic) Neural SLAM으로 Semantic Goal Navigation, Embodied Question Answering로 확장, 이전에 만든 지도에서 재위치 추정과 결합.
- 원문에서 해당 논의를 찾지 못한 것: 다중 로봇, 통신 제약.

## 본 연구와의 관련성 및 차별점
- 열린 질문 2와 관련되는 것으로 보임(추정). 이 논문의 소거 결과는 "학습된 Global policy가 같은 파이프라인의 FBE 교체보다 Gibson Val 전체에서 0.948 대 0.925, 큰 장면에서 0.862 대 0.782"라는 것이다. 순수 엔드투엔드 RL 기준(0.737~0.789)은 ANS보다 낮지만 FBE와 직접 비교된 값은 아니다.
- 이 논문이 학습량, 행동 공간 크기, 보상 구조의 영향을 분리해 보인 실험은 원문에서 찾지 못했다. 저자는 계층 구조가 장기 탐색 문제의 호라이즌을 줄인다고 서술한다(p. 7).
- 차이: 단일 로봇 RGB 시각 탐색과 장기 목표 선택 구조, 25스텝 주기. 본 연구는 다중 로봇 격자 지도 목표 선택이다.

## 검증 기록 (2026-11-18, 독립 검증)
| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 저자 5명, 제목, ICLR 2020 | 위와 같음 | 확인됨 | arXiv 목록(저자와 코멘트 "Published in ICLR-2020"), 검색으로 확인한 목록 |
| April 2020, Addis Ababa | 위와 같음 | 확인하지 못함 | 열람한 서지 출처에 월과 개최지가 명시되지 않음 |
| 원문 형태 | 게재 승인 원고 | 수정 | PDF에 arXiv v1(10 Apr 2020) 표기, 승인 원고 증거 없음 |
| 36스텝 주기 | 전역 정책이 36스텝마다 결정 | 수정 | 25 타임스텝(Appendix E). 36은 PPO 미니배치 수 |
| 10M 프레임 | 위와 같음 | 확인됨 | Section 6, p. 7 |
| 17% 앞섬 | FBE 대비 상대 17.0% | 삭제 | 원문에 없음. 순수 FBE 단독 수치도 없음 |
| FBE 81.0%(26.2 m2) | 위와 같음 | 삭제 | 원문에 없음 |
| Neural SLAM + FBE 88.1%(28.9 m2) | 위와 같음 | 수정 | 실제 Table 2의 FBE 교체 변형은 0.925 / 30.981 |
| ANS 94.8%, 32.70 m2 | 위와 같음 | 확인됨 | Table 1 |
| RL+Res18 74.7%(23.4 m2) | 위와 같음 | 수정 | 0.747 / 23.188 |
| MP3D ANS 52.1%(73.28 m2) vs RL+Res18 35.0%(49.1 m2) | 위와 같음 | 수정 | RL+Res18은 0.341 / 49.175. 최선 기준은 0.378 / 54.775 |
| RL+Res18이 FBE에 완패 | 가설 2 | 삭제 | 두 방법을 직접 비교한 수치가 원문에 없음. RL 기준은 ANS보다 낮음 |
| 비교 에피소드 459 | MP3D 에피소드 수 | 삭제 | 원문에서 찾지 못함 |
| 고정 지평 1,000스텝 | 위와 같음 | 확인됨 | Section 5 |
| 저자 한계: 단일 로봇, 다중 로봇 미포함 | 저자가 밝힌 한계 | 수정 | 저자가 한계로 서술한 것이 아님. 원문에서 다중 로봇 논의를 찾지 못했다고 서술 |
| Curiosity 기준 | 비교 대상 | 삭제 | 원문 Table 1에 호기심 기반 기준이 없음 |
| 보상이 면적 증분 | 위와 같음 | 확인됨 | Appendix E, p. 18 |
| 1,000만 프레임이 있어야 휴리스틱을 이김(가설 1), 후보 축소가 승패 요인(가설 2) | 가설 서술 | 삭제 | 원인 분리 실험 없음 |
| 쪽 번호 3-6, 6-8 등 | Section 쪽 | 수정 | arXiv 판 쪽으로 교체 |
