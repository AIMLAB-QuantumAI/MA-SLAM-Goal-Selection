# PRIMAL2: Pathfinding via Reinforcement and Imitation Multi-Agent Learning - Lifelong

## 서지
- 저자: Mehul Damani, Zhiyao Luo, Emerson Wenzel, Guillaume Sartoretti (원문 첫 쪽, Crossref 일치)
- 제목: PRIMAL2: Pathfinding via Reinforcement and Imitation Multi-Agent Learning - Lifelong (Crossref 제목 표기는 "PRIMAL$_2$: Pathfinding Via Reinforcement and Imitation Multi-Agent Learning - Lifelong")
- venue(학술지·학회 전체 이름): IEEE Robotics and Automation Letters (Crossref)
- 연도 / 권(호) / 쪽 / 월: 2021 / 6(2) / 2666--2673 / April (Crossref)
- DOI 또는 arXiv ID: 10.1109/LRA.2021.3062803 (Crossref에서 제목 일치). arXiv:2010.08184v3 [cs.RO], 2021-03-04 (원문 표기)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:/AIMLAB/archive/papers/PRIMAL2 - Pathfinding via Reinforcement and Imitation Multi-Agent Learning -- Lifelong.pdf, 텍스트 C:/AIMLAB/thesis/raw/PRIMAL2 - Pathfinding via Reinforcement and Imitation Multi-Agent Learning -- Lifelong.md. 서지 출처: https://api.crossref.org/works/10.1109/LRA.2021.3062803
- 원문 형태: arXiv 선공개본(게재 승인 원고 형태). 증거: 원문 p.1 하단 "arXiv:2010.08184v3 [cs.RO] 4 Mar 2021", 쪽 머리글 "IEEE ROBOTICS AND AUTOMATION LETTERS. PREPRINT VERSION. RECEIVED OCTOBER, 2020", "Accepted February, 19, 2021". 아래 쪽 번호는 이 원고의 쪽 번호(1~9)이며 RA-L 쪽(2666--2673)이 아니다.

## 문제 정의
에이전트가 목표에 도달하면 즉시 새 목표를 받는 평생 MAPF(LMAPF)를 밀집하고 구조화된 창고형 환경에서 다룬다. 이런 환경은 에이전트 간 비용이 큰 조율과 잦은 재계획이 필요해 결합형과 분리형 기존 방식 모두 어렵다고 저자는 쓴다(p.1 초록).

## 해결 방법과 핵심 아이디어
- PRIMAL을 확장한 분산 강화학습이며 에이전트는 완전 분산 정책으로 부분 관측 세계에서 온라인으로 경로를 계획한다(p.1). 관측 시야는 11 x 11이다(Sec. IV-A, p.3). 입력 채널은 장애물, 자신의 목표, 주변 에이전트와 그 목표 외에 경로 길이 맵, 단일 에이전트 A*로 예측한 주변 에이전트의 미래 위치 맵(n_pred = 3개), 복도 정보를 담는 델타 맵(dX, dY)과 블로킹 맵이다(Fig. 2, Sec. IV, p.3~4).
- 규약 학습(Convention Learning): 예를 들어 좁은 복도 안에서 반대 방향으로 움직이는 에이전트가 있으면 에이전트는 그 복도에 들어가지 않아야 하고, 복도 안에서는 교착이 아닌 한 갑자기 되돌아가지 않아야 한다. 이런 규약을 보상만으로는 학습하기 어렵다고 보아 규약에 어긋난 행동을 피하도록 가르치는 지도 손실(valid loss)을 쓰고, 학습이 진행되면 유효 행동 비율이 99.5%를 넘는다고 보고한다(Sec. V-A.1, p.5).
- 전문가 시연은 ODrM*에서 얻으며 RL과 IL 에피소드 비율은 약 50%로 유지한다. 학습은 약 10시간, 35k 에피소드에서 수렴하며 이전 연구 대비 에피소드 약 10배, 학습 시간 24배 짧다고 쓴다(Sec. V, p.5~6).

## 성능 기여
- 일회성 MAPF(Fig. 4, p.7): 팀 크기 {4, 8, ..., 1024}, 세계 크기 {20, 40, 80, 160}, 밀도 {0.3, 0.65} 등을 시험하고, 기준은 CBSH-RCT(최적)와 ODrM*(epsilon = 10)이며 제한 시간 60초이다(Sec. VI-A, p.6). 팀 16~128대에서는 100% 성공 기준의 PRIMAL2가 중앙집중 계획기에 약간 뒤지고 128대 초과(그림 캡션은 256대 이상)에서는 앞선다고 서술한다. 95% 성공 기준의 PRIMAL2는 거의 일정하다고 서술한다(p.6~7). 경로 길이는 32대까지 ODrM*보다 평균 25~50%, 64~256대에서 75~125% 길다(p.7).
- LMAPF(Fig. 5, Table I, p.7~8): 기준은 CBSH-RCT, ODrM*(epsilon = 3), Windowed-PBS(w = 5, h = 5)이며 재계획마다 60초 제한이다. Windowed-PBS가 512대까지 거의 모든 시나리오에서 약간 더 높은 처리량을 내지만 재계획 시간은 PRIMAL2보다 한 자릿수 배 이상 크다고 쓴다. 최대 2048대까지 시험했다.
- 규약 학습 제거 실험(Fig. 6, p.8): 128대 이상에서 규약 학습을 뺀 변형보다 처리량이 10% 넘게 높다.

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 일부 에이전트가 반복 행동에 빠져 100% 성공 기준에서 성공률이 점차 떨어진다. 분산 정책이라 중앙집중 계획기보다 경로가 길다. 향후 과제는 순환 신경망 구조 개선, RL 대 IL 비율 탐구, 오프폴리시 학습(Sec. VI, VII, p.7~8).
- 원문에서 찾지 못함: 통신 손실, 지연에 대한 논의(통신 없이 지역 관측을 쓴다). 맵 토폴로지에 대한 사전 지식 요구 여부는 이 카드에서 검증하지 않았다. 다만 복도 끝점 정보가 관측 채널로 제공됨은 확인했다.

## 본 연구와의 관련성 및 차별점
- 열린 질문 1과 2에 관련된다(추정). 복도 진입 규약과 블로킹 맵은 우리 "통로 우선권"과 같은 상황(복도에서 두 로봇의 충돌)을 학습된 규약으로 다루는 것으로 보인다(추정). 우리 규칙은 남은 경로 길이 순서로 예약하는 명시적 규칙이고 이 논문은 규약을 학습시킨다는 점이 다르다고 보인다(추정).
- 목표 교환이나 양보 절차는 원문에서 찾지 못함.

## 검증 기록 (2026-11-18, 독립 검증)

| 항목 | 카드의 원래 주장 | 판정 | 근거 |
|---|---|---|---|
| 서지 필드 | 위 서지 | 확인됨 | Crossref |
| 원문 형태 | 게재본 | 수정 | arXiv:2010.08184v3, 쪽 머리글 PREPRINT VERSION |
| 11x11 FOV | 있음 | 확인됨 | Sec. IV-A |
| 경로 길이 맵, A* 맵, 델타 맵, 블로킹 맵 | 있음 | 확인됨 | Fig. 2, Sec. IV |
| 규약: 반대편 진입 확인 후 일시 정지 대기 | 있음 | 수정 | 원문은 복도 안에 반대 방향 에이전트가 있으면 들어가지 않고, 복도 안에서 되돌아가지 않는 규약. 지도 손실로 학습(Sec. V-A.1) |
| 루핑 억제 손실 강화 | 있음 | 삭제 | 원문에서 그런 손실 항목을 찾지 못함. 루핑은 한계로 서술됨 |
| 256대 이상에서 CBSH-RCT, ODrM*를 앞섬 | 있음 | 수정 | 본문은 128대 초과, 그림 캡션은 256대 이상. 100% 기준에서는 16~128대에서 약간 뒤짐 |
| "최대 2,048대 일회성 MAPF" | 있음 | 수정 | 초록과 결론의 2048대는 확인됨. 일회성 MAPF 시험 팀 크기는 최대 1024대(p.6 Sec. VI-A) |
| "95% 기준으로 2,048대에서도 저하 거의 없음" | 있음 | 수정 | 원문은 95% 기준 성능이 "거의 일정"(p.7). 2048대 값이라는 근거는 없음 |
| LMAPF 비교 대상 RHCR, PIBT 계열 | 있음 | 삭제 | 원문 비교 대상은 CBSH-RCT, ODrM*, Windowed-PBS. RHCR와 PIBT는 비교 대상이 아님 |
| "대등하거나 우수한 처리량" | 있음 | 수정 | Windowed-PBS가 512대까지 약간 높고, 큰 팀에서는 Windowed-PBS가 시간 초과 |
| 한계: 루핑, 경로 길이 | 있음 | 확인됨 | p.7 |
| "정적 통로 구조 분석에 의존, 사전 지식 요구" | 있음 | 삭제 | 원문에 해당 서술 없음(검증하지 못함) |
| 관련성 칸 "목적이 완전히 동일", 통신 가정 "완벽히 취득" | 단정 | 수정 | 추정 표기로 완화, 평가 문장 삭제 |
| 쪽 번호 pp.2667-2672 | 학술지 쪽 | 수정 | 원고 쪽 번호로 교체 |
| 확인 수준 | 원문 확인 | 확인됨 | 유지 |
