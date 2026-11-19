# Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments

## 서지
- 저자: Nhat Nguyen, Duong Nguyen, Junae Kim, Gianluca Rizzo, Hung Nguyen
- 제목: Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2024년 / 23권 12호 / 13963--13978쪽 / 12월
- DOI 또는 arXiv ID: DOI 10.1109/TMC.2024.3437360
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: 서지 독립 확인: https://api.crossref.org/works/10.1109/TMC.2024.3437360 (제목, 저자 5명, 23권 12호, 13963-13978쪽, 2024-12 일치). 로컬 원문: C:\AIMLAB\thesis\raw\Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments.md (PDF: archive/papers/Decentralized Coordination for Multi-Agent Data Collection in Dynamic Environments.pdf)
- 원문 형태: 저자 원고(author's manuscript) (증거: 원문 1쪽이 AperTO 토리노 대학 기관 리포지토리 표지이며 "This is the author's manuscript", "Published version: DOI:10.1109/tmc.2024.3437360"라고 적음. 출판사 머리글과 쪽 번호 없음. 수락 원고인지 제출 원고인지는 원문에서 확인하지 못함)

## 문제 정의
수중 센서망에서 여러 자율 수중 이동체(AUV)가 센서 데이터를 수확하는 문제를 다룬다. 보상이 시간에 따라 바뀌는 동적 환경에서 중앙 조정자 없이 각 에이전트가 자신의 행동을 최적화하면서 어느 정도의 조율을 달성하는 분산 계획이 목표다(Abstract, PDF 2쪽).

## 해결 방법과 핵심 아이디어
슬라이딩 윈도우 분산 몬테카를로 트리 탐색(SW-MCTS)을 제안한다. 슬라이딩 윈도우 상수 τ로 오래된 표본을 걸러 내고(6장 알고리즘 절, PDF 6~7쪽), 이론적으로 동적 환경에서 최신 분산 계획법보다 시간 단계 기준 로그 인자만큼 작은 후회(regret)를 보인다고 서술한다(Abstract). 에이전트는 AUV 간 D2D 전체 연결(all-to-all) 통신망에서 계획 반복 50회마다 상위 경로 10개를 서로 교환한다(PDF 10~11쪽). 평가에서 각 센서는 반경 R=50 m, 전송 속도 5 kb/s, 패킷 크기 1 kb로 가정하며, 센서 데이터 수확은 전송 시간 τ_trans=S/d가 AUV의 센서 통신 영역 횡단 시간 τ_trave 이하일 때 성공한다(PDF 10쪽). 이 패킷 전송 시간 모형은 센서에서 AUV로의 수확에 대한 것이며 로봇 간 메시지의 전송 지연 모형이 아니다.

## 성능 기여
환경은 센서 200개가 4000 m x 4000 m 수중에 놓인 Stationary, Correlated, Dynamic 세 모델이고(PDF 9쪽), 비교 대상은 Dec-MCTS, Dec-MCTS-Res, Central-MCTS이다. 신뢰구간은 95%이다(Fig. 5~7 캡션). 기본 계획 시간은 500 반복이다(PDF 11쪽).
- 기본 설정(PDF 11쪽): 평균 IRC(instantaneous reward coverage)가 Dec-MCTS보다 10%, Central-MCTS보다 35% 크다고 서술한다.
- 통신 손실(6.2.2, Fig. 6, PDF 12~13쪽): 각 에이전트가 보낸 메시지의 일정 비율을 무작위로 버렸다. 통신이 전혀 없으면 Stationary, Correlated 모델에서 SW-MCTS가 Central-MCTS와 같고, 성공률 5%만 있어도 중앙 방식 대비 30% 이상 개선이 있으며, 통신의 90%가 유실되어도 평균 보상 커버리지의 유의한 저하가 없다고 서술한다.
- 매개변수 영향(6.2.3, Fig. 7, PDF 13쪽): τ_trans/평균 횡단 시간 비율을 0에서 1.4까지 올리면 모든 알고리즘 성능이 떨어지지만 Dec-MCTS 대비 SW-MCTS의 개선폭이 커진다(Fig. 7g-i). 이동 예산 증가에 따라 discounted 방식 대비 개선이 5%에서 10%로 커진다(Fig. 7a-c).

## 한계 및 후속 연구 과제
저자가 밝힌 향후 과제(결론, PDF 15쪽): 보상 변화가 큰 긴 과도기, 변화의 빈도와 공간 분포의 비정상성, 트리가 불균형한 설정으로의 확장. 또한 AUV 간 all-to-all 통신 가정은 실제 적용에서 제한적이므로 접촉 시에만 정보를 공유하는 기회적(opportunistic) 통신 모형이나 통신의 가치를 경로 계획 효용에 넣는 것을 향후 과제로 든다.
원문 검토 기반 한계: 메시지 손실은 무작위 제거로 모사하며(6.2.2), 패킷 단편화, 큐, ACK, 재전송을 다루는 줄은 찾지 못했다. 과제는 센서 데이터 수확이며 점유 격자 탐색이 아니다.

## 본 연구와의 관련성 및 차별점
질문 3과 관련되는 것으로 보인다(추정).
(a) 통신 모형: AUV 간 all-to-all 통신에 메시지 무작위 손실을 적용했고, 센서 수확에는 패킷 전송 시간 모형을 별도로 썼다. 각 통신 시도에서 메시지를 한 번만 전송한다고 가정한다(PDF 10쪽).
(b) 강건성 획득 계층: 분산 계획 계층(슬라이딩 윈도우 MCTS).
(c) 단계적 열화 평가: 통신 성공률 변화(Fig. 6)와 τ_trans 비율 변화(Fig. 7g-i).
차이(추정): 본 연구는 학습 정책과 패킷 수준 모형 아래에서의 탐색 목표 선택이다. 무작위 메시지 제거로 열화를 주는 평가 방식은 참고가 될 수 있다(추정).

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지 전 필드 | TMC 23(12) 13963-13978, 2024-12, DOI | 확인됨 | Crossref 열람(위 URL), 원문 1쪽 표지의 DOI |
| 원문 형태 | 저자 수락 원고 | 수정 | 원문 표지는 "author's manuscript"이며 수락본 여부는 확인하지 못함. 저자 원고로 표기 |
| 해류, 폭풍으로 인한 센서 표류 | 문제 정의 | 삭제 | 해당 서술을 확인하지 못함. 환경 모델은 Stationary, Correlated, Dynamic이며 Dynamic의 구체 내용은 확인하지 못함 |
| R=50 m, d=5 kb/s, S=1 kb, τ_trans=S/d | 확인됨 | 확인됨(해석 수정) | PDF 10쪽. 단 센서-AUV 수확 모형이며 로봇 간 통신 지연 모형이 아님 |
| 통신 손실 "최대 90%", "5% 성공률에서 중앙 MCTS 대비 30% 이상" | Fig. 6 | 확인됨 | PDF 12쪽 |
| "95% 유실에서도 30% 이상 우위" | 카드 서술 | 수정 | 원문은 성공률 5%에서 30% 이상 개선, 90% 유실에서는 유의한 저하 없음. 95% 유실 문구는 근거 없음 |
| "통신 보장" 표현 | 안정적 커버리지 보장 | 삭제 | 보장이라는 서술 없음(후회 이론 결과만 있음) |
| 패킷 전송 시간 비율 영향 "5~10% 마진" | Fig. 7g-i | 수정 | 5~10%는 Fig. 7a-c의 이동 예산 효과. 7g-i는 비율 0~1.4에서 개선폭 증가 |
| 한계 서술 | 다중 홉, 페이딩, 음향 지연 | 수정 | 원문 향후 과제는 기회적 통신, 통신 가치의 계획 반영, 과도기, 비정상성. 다중 홉, 페이딩은 근거 없음 |
| 슬라이딩 윈도우 | Section 4, 5 | 수정 | 절 번호 불확실하여 PDF 쪽으로 대체 |
| 비교 대상 | Dec-MCTS, Central-MCTS | 확인됨 | PDF 11쪽, Dec-MCTS-Res 추가 |
