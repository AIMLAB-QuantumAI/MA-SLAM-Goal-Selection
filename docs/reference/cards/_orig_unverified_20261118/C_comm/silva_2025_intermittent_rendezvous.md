# Intermittent Rendezvous Plans With Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration

## 서지
- 저자: Alysson Ribeiro da Silva, Luiz Chaimowicz
- 제목: Intermittent Rendezvous Plans With Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration
- venue(학술지·학회 전체 이름): Proc. IEEE International Conference on Advanced Robotics (ICAR)
- 연도 / 권(호) / 쪽 / 월: 2025년 / 147--154쪽 / 12월
- DOI 또는 arXiv ID: DOI 10.1109/ICAR65334.2025.11338679 (arXiv:2511.12237)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Intermittent Rendezvous Plans with Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration.md (PDF: archive/papers/Intermittent Rendezvous Plans with Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration.pdf)
- 원문 형태: arXiv 선공개본 (게재본 서지는 Crossref DOI 대조 확인)

## 문제 정의
사전 지도가 전혀 없는 대규모 미지 환경(수중, 지하, 스텔스 작전 등)에서 통신 반경 제약으로 인해 상시 통신이 불가능한 다중 로봇 탐색(MRE-CCIC) 문제를 다룬다. 기회주의적 접촉 방식은 정보 교환 시점을 예측하기 어렵고 고정 랑데부 스케줄링은 사전 지도가 필요하다는 모순이 존재하므로, 사전 지도 없이도 동적으로 랑데부 일정을 최적화하고 실제 내비게이션 궤적의 불확실성을 고려하여 정시에 만날 수 있는 프레임워크를 해결하고자 한다.

## 해결 방법과 핵심 아이디어
혼합 정수 선형 계획(MILP) 기반 랑데부 계획과 미지 환경 랑데부 추적(RTUS) 정책을 제안한다 (원문 1~6쪽 Section III~V).
1. MILP 기반 최적 랑데부 계획 수립: 탐색 중인 로봇들이 지정된 시간 예산 내에서 탐색을 수행하고 약속된 랑데부 지점에서 지도를 공유하도록 랑데부 스케줄을 최적화한다 (Section IV).
2. 여유 시간 마진(Slack Time Margin) 기반 복귀 판단: 개별 로봇은 프론티어를 탐색하면서 다음 랑데부 시간 $T_{rendezvous}$까지 남은 윈도우 $\Delta T_{window} = T_{rendezvous} - T_{current}$와 랑데부 지점 복귀 경로 소요 시간 $T_{path}$를 지속적으로 계산한다. 여유 마진 $H = \Delta T_{window} - T_{path} \le 0$이 되는 순간 탐색을 즉시 중단하고 랑데부 지점으로 복귀한다 (Section V-E, Algorithm 1, 6쪽).
3. 랑데부 지점 동적 갱신: 로봇들이 랑데부 지점에서 조우하면 수집된 지도를 병합하고, 새롭게 확장된 탐색 영역을 바탕으로 차기 동적 랑데부 위치를 재할당한다 (Algorithm 1, 6쪽).

## 성능 기여
ROS/Gazebo 기반 대규모 실외 환경($65,000\text{ m}^2$, Pioneer 로봇 3대, 100m 라이다, 미션 제한 시간 30분)에서 기존 랑데부 방식(Silva2024)과 비교 평가했다 (원문 6~8쪽 Section VI).
1. 랑데부 정시 달성률(원문 7쪽 Fig. 6): 총 5회의 계획된 랑데부 이벤트에서, 기존 방식(Silva2024)은 내비게이션 불확실성으로 인해 4회차 및 5회차 랑데부에서 타임아웃(Timeout)이 발생해 미팅에 실패한 반면, 제안한 RTUS 기법은 5회의 랑데부 모두 약속된 시간 내에 오차 수 초 이내로 완벽히 정시 조우에 성공했다.
2. 평균 대기 시간 절감(원문 7쪽 Fig. 7): 로봇들이 랑데부 지점에 도착한 후 동료 로봇을 기다리는 대기 시간이 대폭 단축되어 랑데부 대기 낭비를 줄이고 실질 탐색 시간을 극대화했다.
3. 탐색 면적(원문 8쪽 Fig. 8, 9): 탐색 시간 내내 지속적인 면적 확장을 유지하며 3대의 로봇이 분산 수집한 지도를 성공적으로 단일 전역 지도로 스티칭(stitching) 완료했다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계(원문 8쪽 Section VI): MILP 수식화의 계산 복잡도로 인해 로봇 대수가 많아지면 스케줄 생성이 불가능해지는 확장성 한계가 있다. 또한 에너지/배터리 제약과 주행 오도메트리 누적 오차에 대한 정밀 보정은 향후 과제다.
원문 검토 기반 한계: 정상 작동(controller failure 등 돌발 결함 부재)을 전제하며, 로봇 간 무선 패킷의 전송 속도 저하, 큐잉 지연, 패킷 손실률 열화 등 하위 통신 계층의 동적 변화는 모델링하지 않는다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절의 열린 질문 3번(간헐적 통신 하 다중 로봇 탐색 및 정보 공유 설계)과 직결된다.
(a) 통신 모형 수준: 전파 반경이 극히 제한되어 기지국이나 로봇 간 상시 통신이 불가능한 간헐 연결(Intermittent Connectivity) 모형이다. 패킷 계층 프로토콜은 없으며 물리적 랑데부 접촉 시에만 지도 교환이 성립한다.
(b) 강건성 획득 계층: 상위 계획 및 일정 계층이다. MILP 스케줄링과 여유 시간 마진($H \le 0$) 기반 귀환 규칙을 통해 통신 단절 환경에서의 정보 교환을 보장한다.
(c) 링크 속도·손실의 단계적 열화 평가 여부: 통신 속도나 손실률의 단계적 열화 평가는 수행하지 않았다. 대규모 공간에서 랑데부 정시 조우 성공 여부와 분산 지도 결합 달성도를 측정했다.
본 연구와의 차별점: Silva & Chaimowicz는 통신 단절을 물리적 랑데부로 극복하는 고전 계획 기반 접근인 반면, 본 연구는 이동 중 동일 연결 성분(connected component) 내에서 무선 패킷(단편화, 큐, ACK, 재전송)으로 지도를 교환하고 학습 정책으로 목표를 선택한다. 본 연구의 연결 성분 기반 통신에서 정보의 유효 시간 관리 논리에 참고할 수 있다.