# G4 카드 색인 (Phase 2b, 외부 공개 논문 6편 중 4편 카드, 2편 원문 미확보)

## 카드 목록

| 파일 | 제1저자 et al. | 연도 | venue | 확인 수준 | 원문 형태 | 다루는 병목 | 성능 증거의 강도 한 줄 |
|---|---|---|---|---|---|---|---|
| otte_2020_auctions_comm_limited.md | Otte et al. | 2020 | Autonomous Robots 44(3-4) | 원문 확인(5, 6절 유도와 부록은 읽지 못함) | 게재본 | B3, B4 | 경매 6종 상호 비교, 비경매 기준선 없음, 로봇 5대와 과제 10개에서 점당 50회 평균, 수치는 그림으로만 제시, 하드웨어 20회 |
| ma_2017_mapf_delay_probabilities.md | Ma et al. | 2017 | AAAI-17 | 원문 확인 | 게재본 | B3 | 35대에서 AME 평균 메이크스팬이 Push and Swap의 약 1/11(random 1: 71.28 대 812.41), Adapted CBS는 20개 중 2개(random 5, random 8)만 풀림, 실행 1,000회 95% 신뢰구간, 학습 기준선 없음 |
| chen_2020_delay_aware_marl.md | Chen et al. | 2020 | arXiv 선공개(게재본 미확인) | 원문 확인 | arXiv v2 | B5 | 지연 무시 변형 대비 비교, MPE 5시드, 교차로 성공률 지연 0.8 s에서 MA 약 22%와 DAMA 약 88%(그림 읽은 근사), 교차로 시드 수와 통계 검정 확인하지 못함 |
| zhang_2020_temporal_message_control.md | Zhang et al. | 2020 | NeurIPS 2020 | 원문 확인(보충 자료 없음) | arXiv v2 | B4, B5 | SMAC 6맵 15회 학습 95% 신뢰구간, 손실 하 VBC와 SchedNet 승률 0, 기준선은 손실 없이 학습되어 비교가 TMC 구조에 유리(추정), 그림 5에서 AC(light), AC(heavy)가 일부 맵에서 TMC와 비슷하거나 높게 보임(눈으로 읽음), 서론의 "23%와 80%" 산출 근거 미확인 |

## 원문 미확보로 카드를 쓰지 않은 논문 (`_part_G4_NEED_DOWNLOAD.md`)
- Hollinger and Singh 2012, IEEE Transactions on Robotics, DOI 10.1109/TRO.2012.2190178
- Kaul, Yates, and Gruteser 2012, IEEE INFOCOM, DOI 10.1109/INFCOM.2012.6195689

두 편 모두 Crossref로 존재와 서지(제목, 저자, venue, 연도, 쪽)를 확인했다.

## 읽지 못한 절
- Otte et al.: 5절 Analysis와 6절 Extensions의 수식 유도(12~18쪽, 5.1절 첫 부분만 읽음), 그림 5~11의 수치(20~25쪽, 그림 설명만 확인), 부록 A와 추가 그림(30~38쪽).
- Zhang et al.: 본문이 참조하는 보충 자료는 arXiv PDF에 포함되지 않아 읽지 못함.
- Chen et al., Ma et al.: 본문 전체를 읽음.

## 확인하지 못한 항목
- 표 II의 "±"가 표준편차인지 표준오차인지(Chen), 교차로 실험의 시드 수(Chen).
- Chen 그림 8의 성공률은 렌더링한 그래프에서 눈으로 읽은 근사값이며 표 값이 아니다. Otte 그림 12, 13도 같다.
- 서론(2쪽)의 "23% higher average winning rates, up to 80% reduction"의 산출 근거(Zhang 본문 표와 그림에서 찾지 못함, 초록에는 없음), 학습 에피소드 수 표기 불일치(본문 ten million 대 그림 4 축 1e8).
- Ma 2017 표 1에서 Adapted CBS가 풀지 못한 인스턴스는 "-"로 표시된 것을 그대로 읽은 것이다.

## 서지 미완 항목 (`_part_G4.bib`에서 제외)

| 논문 | 확인한 것 | 확인하지 못한 것 |
|---|---|---|
| Ma, Kumar, Koenig 2017 (AAAI-17) | 제목, 저자, DOI 10.1609/aaai.v31i1.11035, 31권 1호, PDF 쪽 표기 3605~3612, 2017-02-12 온라인 게재일(Crossref) | 개최 도시와 월 |
| Zhang, Lin, Zhang 2020 (NeurIPS 2020) | 제목, 저자 3명, arXiv 2010.14391, 34th NeurIPS Vancouver Canada 표기, arXiv 날짜 | 프로시딩 권, 쪽, 개최 월, 정식 출판본 주소 |
| Chen et al. 2020 | 제목, 저자 5명, arXiv 2005.05441 v2, 날짜. bib에는 arXiv 항목으로만 등록함 | 게재본 존재 여부(Crossref 제목 검색에서 못 찾음, 완전한 검색은 아님) |

## 판단이 어려웠던 점
- 두 논문(Hollinger 2012, Kaul 2012)은 공개 원문이 없어 카드를 쓰지 못했다. 이 둘은 B3(통신 두절 중 조율)와 정보 나이(AoI) 근거로 후보에 올랐으나 이번에는 평가할 수 없었다.
- 후보 파일의 "초록에서 읽은 정량 개선 문장"과 병목별 평가는 사용하지 않았다. 4편 모두 원문 수치만 적었다.
- Chen 논문은 "지연"이 고정 정수 행동 지연이어서 이 연구의 패킷 손실 지연에 어떻게 대응시킬지는 모두 추정이다. TMC와 Otte도 마찬가지로 이 연구와 구조가 달라 가설은 모두 "추정"으로 표시했다.
- 네 편 모두 이 연구와 같은 조건(대규모 이산 후보, 마스크 PPO, 패킷 수준 통신)에서 성능 개선을 보인 증거는 아니다. 증거의 강도는 각 카드의 "성능 증거의 강도" 소절에 사실로만 적었다.

## 독립 검증 결과 (2026-11-18)
- 4편 모두 공개 PDF를 새로 내려받아 서지, 수치, 표와 그림 값을 대조했다. 각 카드 맨 아래 "검증 기록"과 `_VERIFICATION_REPORT_G4.md` 참고.
- 정정한 사실 오류: Ma 2017의 Adapted CBS 해결 수(1개가 아니라 2개), Otte 2020의 8.7절 인용과 Combinatorial 근거 위치, Zhang 2020의 하이퍼파라미터(w_s는 SMAC에서 공통)와 23%, 80%의 출처 위치(초록이 아니라 서론), 통신량 비교 표현.
- 확인 수준은 4편 모두 "원문 확인"을 유지했다.
- Zhang 2020의 정식 출판본(권, 쪽, 월)은 Crossref 제목 검색과 arXiv 초록 페이지에서 확인하지 못했고 DBLP는 봇 차단 화면이라 열지 못했다.
- `_part_G4.bib`는 서지 필드를 독립 출처로 모두 확인한 Otte 2020과 Chen 2020(arXiv 항목) 두 개만 남겼다.
