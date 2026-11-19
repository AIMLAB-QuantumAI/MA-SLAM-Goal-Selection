# Multi-Agent Path Finding via Offline RL and LLM Collaboration

## 서지
- 저자: Merve Atasever, Matthew Hong, Mihir Nitin Kulkarni, Qingpei Li, Jyotirmoy V. Deshmukh
- 제목: Multi-Agent Path Finding via Offline RL and LLM Collaboration
- venue(학술지·학회 전체 이름): European Conference on Multi-Agent Systems (EUMAS 2024 / LNCS 15380)
- 연도 / 권(호) / 쪽 / 월: 2024 / LNCS 15380 / 18--34 / September 2024
- DOI 또는 arXiv ID: 10.1007/978-3-032-39395-1_2 (arXiv:2509.22130)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/Multi-Agent Path Finding via Offline RL and LLM Collaboration.pdf (텍스트: C:/AIMLAB/thesis/raw/Multi-Agent Path Finding via Offline RL and LLM Collaboration.md)
- 원문 형태: 게재본

## 문제 정의
부분 관측 격자 환경에서 다중 에이전트 강화학습(MARL) 기반의 경로 계획 기법이 직면하는 두 가지 근본적 난제, 즉 에이전트 간 자기중심적(self-centered) 행동으로 인한 잦은 충돌 및 희소 보상 환경에서의 장기 신용 할당(credit assignment) 실패 문제, 그리고 에이전트 간 복잡한 통신 모듈로 인해 훈련 시간이 수 주일(수천만 스텝)에 달하는 연산 비효율 문제를 해결하고자 한다. 아울러 동적 환경 변화(작업 도중 목표 지점 변경 등)에 신속히 적응하는 유연성을 확보하는 것을 목표로 한다.

## 해결 방법과 핵심 아이디어
오프라인 강화학습(Offline RL) 모델인 Decision Transformer (DT)를 백본으로 하고 대형 언어 모델(GPT-4o)을 결합한 하이브리드 분산 플래닝 프레임워크를 제안한다 (pp. 3-5).
1. Decision Transformer 기반 반응형 계획: 다중 에이전트 오프라인 전문가 궤적 데이터를 반환값(return-to-go), 로컬 관측, 행동의 토큰 시퀀스로 인과적 트랜스포머(causal self-attention)에 입력하여 자기회귀적으로 최적 행동을 생성한다.
2. 훈련 시간의 극적 단축: 온라인 환경 상호작용 및 무선 통신 모듈 훈련 없이 오프라인 데이터셋으로 지도학습하듯 훈련하여, 기존 온라인 MARL 플래너 대비 훈련 시간을 수 주(PRIMAL 약 20일)에서 약 3시간(133K 에피소드, 파라미터 1.3M)으로 대폭 압축하였다 (Table 1, p. 4).
3. GPT-4o 협업을 통한 동적 적응: 환경 변화로 인해 목표가 급변하거나 교착이 예상될 때, GPT-4o를 호출하여 상황 요약 프롬프트로부터 에이전트 정책을 동적으로 가이드하는 고수준 의사결정을 주입한다.

## 성능 기여
Pogema 벤치마크 기반의 무작위 지도(Random) 및 미로 지도(Mazes) 환경(에이전트 8~64대, pp. 6-7)에서 기존 분산 MARL 베이스라인(DCC, SCRIMP) 대비 전반적으로 높은 목표 도달 성공률(CSR)과 낮은 총 비용(Sum of Costs)을 달성하였다.
동적 목표 변경 시나리오(Table 2, p. 7, 20x20, 40x40, 80x80 격자에서 실행 도중 목표가 25% 또는 50% 변경되는 720개 테스트 환경)에서 DT 단독 모델 대비 GPT-4o 협업 시 성공률이 2~7%p 향상되고 충돌률이 유의미하게 감소함을 확인하였다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 대형 언어 모델(GPT-4o) 호출 시 네트워크 지연이 발생하며, LLM 특유의 환각(hallucination) 현상으로 인해 상황에 맞지 않는 안내가 주어질 위험이 있다 (Conclusion, p. 8).
원문 검토 기반 한계: 오프라인 데이터셋의 질적 분포에 성능이 크게 좌우되며, 극단적 밀집 환경에서 LLM의 개입 빈도가 높아지면 API 비용과 실시간성 유지가 어려워진다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절 열린 질문 1번 및 2번(학습 정책의 구조와 동적 적응)에 중요한 통찰을 제공한다.
(a) 목표 양보 규칙 대응: 실행 도중 목표가 변경되는 동적 과제를 다루지만, 에이전트 간의 자율적 조율(경로 길이에 기반한 목표 양보)이 아니라 외부의 목표 변경 이벤트나 LLM의 프롬프트 안내에 따라 목표를 갱신한다.
(b) 통로나 다음 칸 예약 규칙 대응: 명시적인 다음 칸 예약 테이블이나 통로 선점 메커니즘을 사용하지 않고, 트랜스포머의 인과적 어텐션 메커니즘을 통해 충돌 없는 다음 이동을 국소 추론한다.
(c) 통신 가정: 분산 이동 시 에이전트 간의 명시적인 패킷 통신 모듈을 완전히 배제하고 독립 추론을 수행한다. 다만 동적 안내를 위한 LLM API 통신은 클라우드 서버와의 즉각적 통신을 전제하며, 무선 패킷 손실이나 대기열 지연 모형은 다루지 않는다.