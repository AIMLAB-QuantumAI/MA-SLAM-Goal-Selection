# A Formal Analysis and Taxonomy of Task Allocation in Multi-Robot Systems

## 서지
- 저자: Brian P. Gerkey, Maja J. Mataric (원문 첫 쪽과 Crossref 일치. 발음 부호 표기: Matarić)
- 제목: A Formal Analysis and Taxonomy of Task Allocation in Multi-Robot Systems (원문 제목은 소문자 "A formal analysis and taxonomy of task allocation in multi-robot systems")
- venue(학술지·학회 전체 이름): The International Journal of Robotics Research (Crossref)
- 연도 / 권(호) / 쪽 / 월: 2004 / 23(9) / 939--954 / September (Crossref)
- DOI 또는 arXiv ID: 10.1177/0278364904045564 (Crossref에서 제목과 저자 일치)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/A Formal Analysis and Taxonomy of Task Allocation in Multi-Robot Systems.pdf, 텍스트 C:/AIMLAB/thesis/raw/A Formal Analysis and Taxonomy of Task Allocation in Multi-Robot Systems.md. 서지 출처: https://api.crossref.org/works/10.1177/0278364904045564
- 원문 형태: 저자 원고(게재 전 판). 증거: 원문 p.1 "To appear in the Intl. J. of Robotics Research. Also Technical Report CRES-03-013, Center for Robotics and Embedded Systems, USC, July 2003". 출판사 쪽 머리글과 저작권 문구가 없다. 아래 쪽 번호는 이 원고의 쪽 번호(1~15)이며 IJRR 쪽(939--954)이 아니다.

## 문제 정의
다중 로봇 조율 메커니즘의 이론적 측면이 거의 다뤄지지 않았고 MRTA 연구 대부분이 임시방편적이고 경험적이라는 문제의식에서, 다중 로봇 과제 할당(MRTA)에 초점을 맞춘 도메인 독립 분류 체계를 제시하고 많은 MRTA 문제를 잘 알려진 최적화 문제의 사례로 볼 수 있음을 보인다(p.1 초록).

## 해결 방법과 핵심 아이디어
- 세 축으로 MRTA 문제를 기술한다. 로봇이 동시에 과제 한 개(ST)인가 여러 개(MT)인가, 과제가 로봇 한 대(SR)로 되는가 여러 대(MR)가 필요한가, 할당이 즉시(IA)인가 미래 계획을 포함한 시간 확장(TA)인가이다(Sec. 4, p.5 부근). 각 조합을 최적화 문제에 대응시킨다.
- ST-SR-IA는 최적 배정 문제(OAP)의 사례이며 헝가리안 방법으로 O(mn^2) 시간에 최적해를 구한다(Sec. 5.1). 많은 문제는 ST-SR-IA를 반복하는 형태로 볼 수 있고, BLE 알고리즘은 이 반복 배정 문제에 그리디 알고리즘을 쓰며 OAP에 대해 그리디는 최적 이익의 1/2를 보장하는 2-경쟁적이다(Sec. 5.1.1).
- MT-MR-TA는 강한 NP-hard이며 알려진 휴리스틱이나 근사 알고리즘을 모른다고 쓴다(Sec. 5.7).

## 성능 기여
보고 없음(이론 분석 논문). 기존 아키텍처 분석 결과는 다음과 같다. 통신은 완전한 공유 방송 매체를 가정하고 메시지 수로 세며 해 품질은 경쟁 계수로 나타낸다(Sec. 6).
- 반복 배정(Table 1, p.12): ALLIANCE 계산 O(mn), 통신 O(m), 해 품질 적어도 2-경쟁적. BLE와 M+는 계산과 통신이 모두 O(mn)이며 2-경쟁적.
- 온라인 배정(Table 2, p.12): MURDOCH, 1순위 가격 경매(Dias & Stentz), 동적 역할 배정(Chaimowicz et al.)은 입찰자당 O(1), 경매자당 O(n) 계산, 과제당 통신 O(n), 3-경쟁적.
- 헝가리안 방법 구현 실험: Pentium III-700MHz에서 과제 수십 개 문제는 1 ms 미만, 로봇과 과제 300개 문제는 1초 미만(Sec. 5.1).

## 한계 및 후속 연구 과제
- 저자가 밝힌 것(Summary): 형식론은 일반성의 대가로 거친 특성만 제공하며 경쟁 계수는 최악 경우를 나타내 평균 경우와 다를 수 있다. 기존 아키텍처에 대한 계산, 통신, 해 품질 경계가 비교적 느슨하다. 향후 과제는 도메인 정보를 형식론에 넣어 경계를 조이는 것, 효용 분포("utility landscape")를 특성화해 그리디와 최적 배정의 기대 성능을 예측하는 것이다.
- 원문 검토 기반: 통신 분석은 완전한 공유 방송 매체를 가정한다(Sec. 6). 손실이나 지연, 네트워크 분할은 분류 기준에 포함되지 않는다. 원문에서 해당 논의를 찾지 못함.

## 본 연구와의 관련성 및 차별점
- 열린 질문 1에 관련된다(추정). 우리 능동 SLAM의 결정 시점별 목표 칸 선택은 반복되는 ST-SR-IA 형태로 볼 수 있다는 해석은 추정이며, 목표 칸이 로봇마다 하나이고 비용이 이동 거리 중심인지는 이 카드에서 판단하지 않았다. 목표 양보 규칙이 그리디 근사와 대응된다는 단정은 입증된 것이 아니다.
- 통로 충돌 회피 같은 이동 조율은 이 논문의 과제 할당 틀 밖이다(추정).

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지 필드 | 위 서지 | 확인됨 | Crossref |
| 원문 형태 | 게재본 | 수정 | 원문 p.1 "To appear in IJRR", 기술 보고서 CRES-03-013(2003-07) |
| 3축 ST/MT, SR/MR, IA/TA | 있음 | 확인됨 | Sec. 4 |
| "8가지 기본 범주" | 있음 | 수정 | 3축의 조합이나 "8가지"라는 표현은 원문 확인 못함. 삭제 |
| ST-SR-IA = OAP, 헝가리안 O(mn^2) | 있음 | 확인됨 | Sec. 5.1 |
| "BLE, M+ 등 분산 그리디 경매가 2-근사" | 있음 | 수정 | BLE와 M+의 2-경쟁적은 확인됨(Table 1). BLE는 방송 기반이며 경매가 아님 |
| "10여 개 이상 아키텍처를 Table 1-2에서 비교" | 있음 | 수정 | 6개(ALLIANCE, BLE, M+, MURDOCH, 1순위 경매, 동적 역할 배정) |
| "통신 복잡도 O(nm) 유지" | 있음 | 수정 | 아키텍처마다 다름(ALLIANCE O(m), BLE와 M+ O(mn), 온라인 O(n)) |
| "체계적으로 규명" 평가 문장 | 있음 | 삭제 | 과장 표현 |
| 한계: Section 7.2 p.951 교차 일정 의존성 | 있음 | 삭제 | 원문에 7.2절이 없고 해당 서술을 찾지 못함. Summary의 한계로 교체 |
| 통신 "완벽한 통신 메시지 교환을 가정" | 있음 | 확인됨 | Sec. 6의 "perfect shared broadcast communication medium" |
| 관련성 "정확히 분류", 목표 양보와 "해당" | 단정 | 수정 | 추정 표기 |
| 쪽 번호 pp.941-951 | 학술지 쪽 | 삭제 | 원고 쪽 번호만 남김 |
| 확인 수준 | 원문 확인 | 확인됨 | 유지(5.2~5.6절 상세는 읽지 않음) |
