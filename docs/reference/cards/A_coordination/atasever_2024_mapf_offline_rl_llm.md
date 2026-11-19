# Multi-Agent Path Finding via Offline RL and LLM Collaboration

## 서지
- 저자: Merve Atasever, Matthew Hong, Mihir Nitin Kulkarni, Qingpei Li, Jyotirmoy V. Deshmukh (원문, arXiv, Crossref 일치)
- 제목: Multi-Agent Path Finding via Offline RL and LLM Collaboration
- venue(학술지·학회 전체 이름): Springer 장 "Multi-Agent Systems" (Lecture Notes in Computer Science), 책 부제 "23rd European Conference, EUMAS 2026, Malmö, Sweden, September 23-25, 2026, Proceedings" (Crossref). 카드의 원래 기재(EUMAS 2024, LNCS 15380)는 틀렸다.
- 연도 / 권(호) / 쪽 / 월: 2026 / LNCS 권 번호 확인하지 못함 / 20--36 / 2026-09-25 온라인 게재 (Crossref 장 레코드. 책 레코드의 issued는 2027)
- DOI 또는 arXiv ID: 10.1007/978-3-032-39395-1_2 (Crossref에서 제목과 저자 일치). arXiv:2509.22130v1 [cs.MA], 2025-09-26 제출
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/Multi-Agent Path Finding via Offline RL and LLM Collaboration.pdf, 텍스트 C:/AIMLAB/thesis/raw/Multi-Agent Path Finding via Offline RL and LLM Collaboration.md. 서지 출처: https://api.crossref.org/works/10.1007/978-3-032-39395-1_2, https://api.crossref.org/works/10.1007/978-3-032-39395-1, https://arxiv.org/abs/2509.22130. Springer 장 페이지는 인증 리디렉션으로 열람하지 못함.
- 원문 형태: arXiv 선공개본. 증거: 원문 p.1 하단 "arXiv:2509.22130v1 [cs.MA] 26 Sep 2025". 원문에 EUMAS, LNCS, DOI 표기는 없다. 게재본과 선공개본의 내용이 같은지는 대조하지 않았다.

## 문제 정의
부분 관측 환경의 다중 에이전트 경로 탐색(MAPF)에서 분산 강화학습 방법은 에이전트가 자기 중심적으로 행동해 충돌이 잦고, 통신 모듈 때문에 학습이 길어진다고 저자들은 쓴다(원문 p.1 초록). 이를 Decision Transformer 기반 오프라인 학습으로 줄이고, 동적 환경 변화에 GPT-4o로 적응시키려 한다.

## 해결 방법과 핵심 아이디어
- 전문가 궤적은 중앙집중 MAPF 해법 ODrM*로 생성한다. 에이전트 수 (4, 16, 32, 64), 격자 크기 (10, 20, 40, 80), 장애물 밀도 (0, 0.1, 0.2)의 각 조합마다 무작위 환경 80개, 맥락 길이 50으로 궤적을 자르고 총 133K 에피소드(p.4~5).
- 관측을 처리하기 위해 Decision Transformer의 선형층을 합성곱 인코더로 바꾼다(p.5). GPT-4o는 동적 변화 때 에이전트 정책을 안내하는 데 쓰인다(Fig. 1, p.3). 프롬프트 구성 세부는 이 카드에서 검증하지 않았다.
- 학습 비용: Table 1(p.3)은 PRIMAL 약 20일, 3.8M 에피소드, 13M 파라미터, DCC 약 1일, 128K 에피소드, 1M 파라미터, DT 약 3시간, 133K 에피소드, 1.3M 파라미터로 보고한다.

## 성능 기여
- 정적 환경: Pogema의 Random과 Mazes 지도, 격자 17과 21, 에이전트 {8, 16, 24, 32, 48, 64}, 지표는 sum-of-costs와 CSR(Fig. 4~5, p.5~6). 저자는 에이전트 48대를 제외한 모든 설정에서 DT가 기준 방법보다 성공률이 높고, 경로는 약간 길지만 SoC는 낮다고 쓴다. 수치는 그래프에만 있어 이 카드에 옮기지 않았다.
- 동적 목표 변경: 격자 {20, 40, 80}, 에이전트 {8, 16, 32, 64}, 장애물 밀도 {0, 0.1, 0.2}로 총 720개 환경, 15, 30, 50번째 스텝에 에이전트의 1/4 또는 1/2의 목표를 변경(Table 2, p.7). 저자는 GPT-4o 결합이 대부분 설정에서 makespan을 줄이고 성공률이 같거나 높으며 충돌률이 낮다고 쓴다(p.6). Table 2에 값이 있으나 이 카드는 구체 증감 폭을 검증하지 않았다.

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: LLM이 가끔 환각을 낼 수 있음을 언급하고, 텍스트 입력만 썼으므로 시각 입력과 VLM으로의 확장이 향후 과제(Conclusion, p.7).
- 원문에서 찾지 못함: 카드의 원래 문장인 "네트워크 지연", "API 비용", "데이터셋 분포 의존" 한계는 원문에 서술이 없다. 원문은 오히려 다양한 무작위 환경으로 분포 이동 위험을 줄였다고 주장한다(Discussion, p.6).

## 본 연구와의 관련성 및 차별점
- 열린 질문 2(학습 정책이 휴리스틱을 이기는 조건)와 일부 질문 1에 관련된다(추정). 이 논문은 학습 정책이 중앙집중 해법의 궤적을 모방하는 설정이고 우리 연구는 목표 칸 선택에 IPPO를 쓰므로 직접 비교 대상은 아니다(추정).
- 에이전트 간 통신 모듈을 쓰지 않는 점과 동적 목표 변경을 다루는 점이 보인다. 무선 패킷 손실이나 지연 모형은 원문에서 찾지 못함. 명시적 다음 칸 예약 구조는 원문에서 찾지 못함.

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 저자와 제목 | 위 서지 | 확인됨 | 원문 p.1, arXiv abs, Crossref |
| venue | EUMAS 2024, LNCS 15380 | 수정 | Crossref 책 레코드: EUMAS 2026, Malmö. 2024와 15380은 어떤 열어 본 출처에서도 확인되지 않음 |
| 쪽 | 18--34 | 수정 | Crossref 장 레코드 page 20-36 |
| 월 | September 2024 | 수정 | Crossref 장 published 2026-09-25 |
| LNCS 권 번호 | 15380 | 확인하지 못함 | Crossref 레코드에 volume 없음 |
| 원문 형태 | 게재본, "DOI 있음" | 수정 | 원문 p.1에 arXiv 표기, 원문에 EUMAS, LNCS, DOI 없음 |
| 학습 시간 PRIMAL 약 20일, DT 약 3시간, 133K, 1.3M | 있음 | 확인됨 | Table 1 (p.3). 카드의 "p.4"는 p.3으로 수정 |
| 에이전트 8~64대, 베이스라인 DCC, SCRIMP | 있음 | 확인됨 | p.5~6 |
| 720개 테스트 환경, 목표 25%와 50% 변경 | 있음 | 확인됨 | p.6, Table 2 (p.7) |
| "성공률 2~7%p 향상" | 있음 | 삭제 | 본문에 이 수치가 없고 검증하지 못함 |
| 한계: 네트워크 지연, API 비용, 데이터 분포 | 있음 | 삭제 | 원문에 없음. Conclusion은 환각 언급과 VLM 향후 과제 |
| Conclusion 쪽 p.8 | p.8 | 수정 | p.7 |
| 관련성 칸 단정 | 단정 | 수정 | 추정 표기로 완화 |
| 확인 수준 | 원문 확인 | 확인됨 | 유지(주요 수치 근거 확인). 단 Table 2의 개별 값은 미검증 |
