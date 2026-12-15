# Bringing Network Coding into Multi-Robot Systems: Interplay Study for Autonomous Systems over Wireless Communications

## 서지
- 저자: Anil Zaher, Kiril Solovey, Alejandro Cohen (Technion 소속, p.1)
- 제목: Bringing Network Coding into Multi-Robot Systems: Interplay Study for Autonomous Systems over Wireless Communications (p.1)
- venue(학술지·학회 전체 이름): 원문에서 찾지 못함. 추출본 p.1에는 학회나 학술지 이름이 없고 "arXiv:2603.17472v2 [cs.RO] 16 Jul 2026" 표기만 있다 (p.1). 작업 지시에 적힌 IROS 2026 정보는 추출본 어디에도 없어 기재하지 않았다. 학회 게재 여부는 미확인이다.
- 연도 / 권(호) / 쪽 / 월: 2026 (arXiv v2 표기, p.1) / 원문에서 찾지 못함 / 원문에서 찾지 못함 / 원문에서 찾지 못함
- DOI 또는 arXiv ID: arXiv:2603.17472v2 (p.1). DOI는 원문에서 찾지 못함.
- 확인 수준: 원문 확인 (추출본 전문, p.1-9). 학회 게재 여부와 DOI는 미확인.
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Bringing Network Coding into Multi-Robot Systems.md (본문과 참고문헌 전체). PDF 원본은 열지 않았다.
- 원문 형태: arXiv 버전. 소스 코드 저장소 github.com/AnilZaher/network-coding-mrs 주소가 p.1과 p.6에 적혀 있다.

## 문제 정의
다중 로봇 시스템은 로봇끼리 상태와 관측값을 무선으로 주고받는다. 무선 채널의 지연, 패킷 소거, 순서 정체는 추정과 안전 판단을 흔들 수 있다고 저자들은 본다 (p.1).

재전송 기반 신뢰 전송은 손실을 복구하려면 최소 한 번의 RTT를 기다려야 한다 (p.4). 순서대로 전달하는 과정에서 head-of-line blocking이 생긴다 (p.2, p.3).

저자들은 협동 위치추정과 추월 중 중단 판단이라는 두 사례로 통신 계층과 자율 계층을 함께 본다 (p.2).

## 해결 방법과 핵심 아이디어
저자들은 기존 연구 [16]의 적응형 인과적 랜덤 선형 네트워크 코딩(AC-RLNC)을 전송 프로토콜로 사용한다 (p.4).

손실을 특정 패킷의 재전송으로 메우지 않는다. 독립적인 부호 패킷을 충분히 받으면 원 패킷을 복호하는 자유도 누적 문제로 바꾼다 (p.4).

슬라이딩 코딩 창 안에서 사전(a-priori) FEC와 사후(post-priori) FEC로 중복성을 조정한다 (p.5). 전송률 계수는 β = 1 / max{1 - ε - α, λ}로 정의된다. ε는 패킷 소거 확률, α는 안전 여유, λ는 하한이다 (p.5). 소거 확률이 커지면 β가 커진다 (p.5).

창 크기는 SR-ARQ가 aβRTT, AC-RLNC가 bβRTT이다. 표 I의 값은 a = 2, b = 1.5, α = 0.11, λ = 0.15다 (p.5, p.9).

## 성능 기여
협동 위치추정 실험은 로봇 10대, 작업 공간 200 m, 2000 슬롯, RTT 4 슬롯으로 설정했다 (p.9, 표 I).

AC-RLNC는 시험한 소거 확률 가운데 1 미만인 모든 경우에서 거의 이상적인 성능을 유지했다 (p.7). SR-ARQ는 중간 소거에서는 잘 작동했지만 높은 손실에서 재전송 정체로 성능이 크게 떨어졌다 (p.7).

지연이 있는 경우 반복 재추정 방식 I-ReE가 나이브 EKF보다 오차를 크게 줄였다 (p.7).

추월 시나리오에서는 N = 1000 독립 시뮬레이션으로 Pr[T25 ≤ t]를 추정했다. 기한 110 슬롯에서 AC-RLNC는 약 80%, SR-ARQ는 약 60%의 성공률을 보였다 (p.8). 요구 패킷 수는 25개다 (p.8).

## 한계 및 후속 연구 과제
저자들은 지연이 협동 위치추정을 해치는 지배 요인이라고 결론짓는다 (p.7).

코딩으로 추가 전송 기회를 쓴다고만 적고, 추가 전송이 쓰는 대역의 비용은 정량화하지 않았다 (p.5).

협동 위치추정 결과는 하나의 시드 실현에 기반하며, 다른 시드에서도 같은 경향이라고만 적었다 (p.7).

통신 모델은 로봇 쌍 사이의 점대점 링크이며 고정 RTT를 쓴다. 다중 홉 중계 모델은 없다 (p.5).

후속 과제로 작업 기한, 신선도, 관련성, 우선순위를 공식화하고, 데이터의 시의성에 따라 중복성을 배분하는 스트리밍 코딩을 든다 (p.8).

## 본 연구와의 관련성 및 차별점
이 논문은 모드 선택 연구가 아니다. 로봇 쌍 사이 점대점 전송에서 코딩 중복성을 정하는 전송 계층 연구다.

본 연구의 방식은 다음과 같다. 한 연결 성분의 로봇은 R 모드(1홉 이웃에게 칸 지도를 중계하고 중복을 억제)와 D 모드(자기 칸을 종단 간 ACK와 함께 전송) 가운데 하나를 고른다. 선택은 제공 부하 대 링크 용량 비율로 정하며 히스테리시스를 둔다. 비율 0.25 이상이면 R 모드로 가고, 0.125 이하가 되면 돌아오며, 체류 시간은 30 s다. 모듈 L은 자기 종단 실패율과 1홉 손실에 래치한다. 모듈 B는 같은 궤적의 전체 대 전체 등가 바이트를 기준으로 한 로봇별 바이트 예산이다.

질문별 답은 다음과 같다.
1. 판정 신호: 모드를 고르는 판정은 없다. 전송률 계수 β는 패킷 소거 확률 ε에서 계산된다 (p.5). 반응형 중복성은 피드백을 따른다고 적혀 있으나 세부 식은 원문에서 찾지 못함 (p.4).
2. 자기 전달 기록 사용 여부: 부분적으로 쓴다. 역방향 채널이 ACK 또는 NACK을 보내며, 저자들은 이 채널이 신뢰할 수 있다고 가정한다 (p.5). 다만 우리 모듈 L처럼 자기 종단 실패율로 모드를 래치하는 규칙은 없다.
3. 제공 부하 대 용량 비율: 쓰지 않는다. β는 소거 보상 계수이며 부하 대 용량 비율이 아니다. 전송률을 유효 채널 용량과 호환되게 한다고만 적고 용량 추정식은 없다 (p.5).
4. 히스테리시스: 원문에서 찾지 못함. 모드 전환이 없고 β는 ε에 따라 연속으로 변한다 (p.5).

2D 격자 16대 점유 칸 시뮬레이터에서 모드 선택 베이스라인으로 쓰기에는 맞지 않는다. 대신 D 모드의 전송 계층 대조군으로는 쓸 수 있다. 가장 가까운 대상은 ACK 기반 선택적 재전송인 SR-ARQ다 (p.3). 논문 코드 저장소(p.1)는 확인하지 않았으므로 구현은 새로 해야 한다.

같은 점은 다음과 같다. 두 연구 모두 로봇 팀의 정보 교환이 손실과 지연에 약하다는 문제에서 출발한다 (p.1). 두 연구 모두 피드백을 복구에 쓴다 (p.5). 우리 D 모드의 ACK 사용과 비슷하다.

다른 점은 다음과 같다. 첫째, 코딩은 전송률을 β배로 높이고 추가 부호 패킷을 보낸다 (p.5). 우리 모듈 B는 바이트 예산을 넘지 않도록 하므로 이 방식은 예산과 충돌한다. 둘째, 논문 모델은 로봇 쌍 사이 점대점 링크이며 중계 노드가 없다 (p.5). 우리 R 모드는 1홉 중계와 칸 단위 중복 억제를 쓴다. 셋째, 논문의 평가 지표는 위치추정 오차와 추월 기한 성공률이다 (p.7-8). 점유 격자의 커버리지는 측정하지 않는다.

## 원문 근거 줄
- "satisfies the overtaking abort deadline in about 80%" (p.1)
- "and causal network coding, which proactively injects coded" (p.1)
- "them to the application only in order, even if later packets" (p.3)
- "specific missing packets after feedback, coupling recovery" (p.4)
- "Feedback is provided via a backward" (p.5)
- "When network quality deteriorates" (p.5)
- "Each such transmission contributes a degree of" (p.5)
- "owing to its adaptive coded redundancy and steady delivery" (p.7)
- "well under moderate erasure but degrades sharply at high loss" (p.7)
- "single seeded realization of the randomized robot motions" (p.7)
- "In the scenario tested, AC-RLNC achieves a" (p.8)

## 검증 기록
| 날짜 | 항목 | 방법 | 결과 |
|---|---|---|---|
| 2026-12-15 | 원문 근거 줄 | 추출본에서 문자열과 쪽 번호를 기계 대조 | 11개 모두 해당 쪽에서 확인. 1차 실패 5개는 줄바꿈에 걸린 문구여서 한 줄 안의 문구로 바꾼 뒤 통과 |
| 2026-12-15 | venue, 쪽, DOI | 추출본 p.1 전체와 전문 검색(IROS, DOI 문자열) | 원문에서 찾지 못함, 작업 지시값은 기재하지 않음 |
